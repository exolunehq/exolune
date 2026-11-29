// WaterSsr.hlsli - Half-res water screen-space reflections + full-res ripple-warped anisotropic resolve.
// Runs right after ApplyLocalContacts() and before AtmospherePass, reading mHdrTarget + mSunPart.
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "WaterGuardProjection.h"

static const float SSR_MAX_DISTANCE = WaterReflectionDistance;

// Store the selected water sample's distance and ray parallax in one normal FP16.
// The resolve can then filter that exact sample without reading neighbouring HDR pixels during their UAV writes.
float SsrWaterInfo(float depth, float parallax)
{
    const uint d = (uint)round(511.0 * saturate(log2(1.0 + depth) / log2(1.0 + SSR_MAX_DISTANCE)));
    const uint p = (uint)round(55.0 * sqrt(saturate(parallax)));
    return f16tof32(0x0400u + 56u * d + p);
}

float2 SsrReadWaterInfo(float value)
{
    if (value <= 0.0) return 0.0;
    const uint bits = f32tof16(value) - 0x0400u;
    const float s = float(bits % 56u) / 55.0;
    return float2(exp2(float(bits / 56u) * (log2(1.0 + SSR_MAX_DISTANCE) / 511.0)) - 1.0, s * s);
}

bool IsWaterSsrPixel(float sunAlpha)
{
    return sunAlpha < -1e-5;
}

bool UnpackWaterSsr(float sunAlpha, out float reflectivity, out float roughness, out float2 slope)
{
    reflectivity = 0.0;
    roughness = 0.0;
    slope = 0.0;
    if (sunAlpha >= -1e-5) return false;
    const uint raw = f32tof16(-sunAlpha) & 0x7FFFu;
    if (raw < 0x0400u || raw > 0x747Fu) return false;
    uint code = raw - 0x0400u;
    const uint shQ = code % 15u; code /= 15u;
    const uint svQ = code % 15u; code /= 15u;
    const uint reflQ = code & 15u;
    const uint roughQ = (code >> 4u) & 7u;
    const float rSqrt = float(reflQ) / 15.0;
    reflectivity = rSqrt * rSqrt;
    roughness = (float(roughQ) / 7.0) * 0.30;
    const float2 sSigned = (float2(float(svQ), float(shQ)) / 14.0) * 2.0 - 1.0;
    slope = sign(sSigned) * (sSigned * sSigned) * 0.28;
    return reflectivity > 1e-4;
}

float3 SsrViewRay(float2 pixel, float2 dims)
{
    const float2 ndc = (pixel + 0.5) / dims * float2(2.0, -2.0) + float2(-1.0, 1.0);
    return normalize(camForward.xyz + camRight.xyz * (ndc.x * camRight.w) + camUp.xyz * (ndc.y * camUp.w));
}

#ifndef WATER_SSR_RESOLVE
#define ATMOSPHERE_TABLE 1
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli" // t1..t3 (LutSrv) + s0 (linearClamp); shadow.on==false folds out t9/t29

Texture2D<float4> ssrScene : register(t0);  // mHdrTarget (HdrSrv, contiguous with t1..t3)
Texture2D<float4> ssrGuard : register(t56); // Off-screen terrain and foliage, same camera and radial depth.
Texture2D<float4> ssrSun   : register(t17); // mSunPart (SunSrv)
Texture2D<float4> ssrHistory : register(t4);
ByteAddressBuffer ssrPreviousWet : register(t57);
cbuffer WaterHistoryView : register(b1) { float2 previousTanFov; };
RWTexture2D<float4> ssrOut : register(u0);  // Half-resolution colour correction and packed water depth/parallax.

bool SsrProject(float3 p, out float2 uv, out float z)
{
    z = dot(p, camForward.xyz);
    uv = float2(dot(p, camRight.xyz) / camRight.w, -dot(p, camUp.xyz) / camUp.w) / max(z, 0.001) * 0.5 + 0.5;
    const float2 extent = camForward.w > 0.5 ? float2(WaterGuardScaleX, WaterGuardScaleY) : 1.0;
    return z > 0.05 && all(abs(2.0 * uv - 1.0) < extent);
}

// In both images alpha is radial distance in metres here. Zero is sky and -1 excludes reflective water.
float4 SsrOpaque(float2 uv, int2 dims)
{
    if (all(uv >= 0.0) && all(uv < 1.0))
    {
        const int2 px = int2(uv * dims);
        if (IsWaterSsrPixel(ssrSun.Load(int3(px, 0)).a)) return float4(0, 0, 0, -1);
        const float4 texel = ssrScene.Load(int3(px, 0));
        return float4(texel.rgb, abs(texel.a) * 1000.0);
    }
    const float2 wide = 0.5 + (uv - 0.5) / float2(WaterGuardScaleX, WaterGuardScaleY);
    if (camForward.w <= 0.5 || any(wide < 0.0) || any(wide >= 1.0)) return 0.0;
    uint w, h;
    ssrGuard.GetDimensions(w, h);
    const float4 texel = ssrGuard.Load(int3(int2(wide * float2(w, h)), 0));
    return float4(texel.rgb, texel.a * 1000.0);
}

float SsrSceneDist(float2 uv, int2 dims)
{
    return SsrOpaque(uv, dims).a;
}

// Optical reflection cone filter: prevents closer foreground/water bleed, while linearly blending background sky into
// rough/rippled water silhouettes so treetops and cliffs feather naturally instead of forming hard jagged cutouts.
float3 SsrFilterHit(float2 uv, float hitDist, float travel, float roughness, float3 skyRefl, float2 dims)
{
    const float coneRad = min(22.0, (0.016 + roughness * 2.35) * travel / max(hitDist * taa.w, 0.45));
    const float2 stepPx = float2(max(coneRad * 0.30, 0.85), max(coneRad * 1.45, 1.5));
    const int2 iDims = int2(dims);
    float3 sum = SsrOpaque(uv, iDims).rgb * 2.0;
    float wSum = 2.0;
    static const float2 offsets[8] = {
        float2( 0.0, -1.0), float2( 0.0,  1.0), float2(-1.0,  0.0), float2( 1.0,  0.0),
        float2( 0.0, -2.0), float2( 0.0,  2.0), float2(-0.6, -1.3), float2( 0.6,  1.3)
    };
    const float depthTol = max(2.2, 0.07 * hitDist);
    const float skyLeak = smoothstep(0.025, 0.11, roughness) * 0.70;
    [unroll] for (uint i = 0u; i < 8u; ++i)
    {
        const float4 s = SsrOpaque(uv + offsets[i] * stepPx / dims, iDims);
        const float d = s.a;
        if (d < 0.0) continue;
        const float baseW = i < 4u ? 1.0 : 0.65;
        if (d > 0.1 && d < hitDist - depthTol) continue; // never bleed closer foreground occluders
        if (d <= 0.1 || d > hitDist + depthTol)
        {
            const float w = baseW * skyLeak;
            sum += skyRefl * w;
            wSum += w;
        }
        else
        {
            const float w = baseW * saturate(1.0 - abs(d - hitDist) / depthTol);
            sum += s.rgb * w;
            wSum += w;
        }
    }
    return sum / wSum;
}

// Foliage coverage is sampled over successive frames. Integrate the planar reflector before moving
// ripples sample it. A sky miss is a zero contribution to the same integral at a leaf silhouette.
float4 SsrPlanarHistory(uint2 id, float2 pixel, float2 dims, float3 p, float depth, float3 delta, float parallax)
{
    float4 reflected = float4(delta, parallax);
    if (previousTanFov.x > 0.0 && taa.x < 1.0 && ssrPreviousWet.Load(0) != 0u)
    {
        const float4 clip = mul(float4(p, 1.0), reproject);
        const float2 ndc = clip.xy / max(clip.w, 0.001);
        const float2 previousUv = ndc * float2(0.5, -0.5) + 0.5;
        const float2 motion = previousUv * dims - (pixel + 0.5);
        const float retention = 0.90 * (1.0 - smoothstep(0.5, 6.0, length(motion)));
        if (clip.w > 0.05 && all(abs(ndc) < 1.0) && retention > 0.0)
        {
            const float previousDepth = clip.w * length(float3(ndc * previousTanFov, 1.0));
            const float tolerance = max(0.25, 0.027 * previousDepth);
            // Preserve the quad's centre at rest even when only one of its four pixels is wet.
            const float2 at = float2(id) + 0.5 * motion;
            const int2 base = int2(floor(at));
            const float2 t = frac(at);
            const int2 size = (int2(dims) + 1) / 2;
            float4 sum = 0.0;
            float weight = 0.0;
            [unroll] for (int y = 0; y <= 1; ++y)
            [unroll] for (int x = 0; x <= 1; ++x)
            {
                const int2 q = base + int2(x, y);
                if (any(q < 0) || any(q >= size)) continue;
                const float4 tap = ssrHistory.Load(int3(q, 0));
                if (tap.a <= 0.0) continue;
                const float2 info = SsrReadWaterInfo(tap.a);
                const float w = (x ? t.x : 1.0 - t.x) * (y ? t.y : 1.0 - t.y)
                              * (1.0 - smoothstep(tolerance, 2.0 * tolerance, abs(info.x - previousDepth)));
                sum += w * float4(tap.rgb, info.y);
                weight += w;
            }
            // Rejected history leaves its weight to this frame's radiance.
            reflected += retention * (sum - weight * reflected);
        }
    }
    return float4(reflected.rgb, SsrWaterInfo(depth, reflected.a));
}

[numthreads(8, 8, 1)]
void CSMain(uint2 id : SV_DispatchThreadID)
{
    uint w, h;
    ssrScene.GetDimensions(w, h);
    const uint2 dims = uint2(w, h);
    if (any(id >= (dims + 1u) / 2u)) return;

    // Fresnel reflectance varies with every ripple. Locate the receiver using only its wet footprint and depth.
    float samples = 0.0, anchorDepth = 0.0, depthSum = 0.0, roughSum = 0.0;
    float2 pixelSum = 0.0;
    [unroll] for (int oy = 0; oy < 2; ++oy)
    [unroll] for (int ox = 0; ox < 2; ++ox)
    {
        const int2 q = int2(id * 2u) + int2(ox, oy);
        if (any(q >= int2(dims))) continue;
        float r, rg; float2 sl;
        if (!UnpackWaterSsr(ssrSun.Load(int3(q, 0)).a, r, rg, sl)) continue;
        const float d = abs(ssrScene.Load(int3(q, 0)).a) * 1000.0;
        if (d <= 0.1 || d >= SSR_MAX_DISTANCE) continue;
        if (samples == 0.0) anchorDepth = d;
        if (abs(d - anchorDepth) > max(0.6, 0.055 * anchorDepth)) continue;
        samples += 1.0;
        pixelSum += float2(q);
        depthSum += d;
        roughSum += rg;
    }

    if (samples == 0.0)
    {
        ssrOut[id] = float4(0.0, 0.0, 0.0, -1.0); // non-water sentinel
        return;
    }

    const float depth = depthSum / samples, bestRough = roughSum / samples;
    const float2 receiverPx = pixelSum / samples;
    const float2 fDims = float2(dims);
    const float3 viewRay = SsrViewRay(receiverPx, fDims);
    const float3 p = viewRay * depth;
    const float3 view = -viewRay;

    // Exact local vertical & altitude (km) at water point p (cancellation-free).
    const float r0 = BOTTOM + camVertical.w;
    const float3 dKm = p * 0.001;
    const float delta2 = 2.0 * r0 * dot(camVertical.xyz, dKm) + dot(dKm, dKm);
    const float rP = sqrt(max(r0 * r0 + delta2, 1.0));
    const float3 up = normalize(camVertical.xyz * r0 + dKm);
    const float heightKm = max(camVertical.w + delta2 / (rP + r0), 0.0);

    // Trace the clean planar reflection ray (hole-free & temporally rock-solid); wave-slope distortion is applied
    // per full-res pixel in WaterSsrResolve using the exact encoded wave normal.
    float3 reflected = reflect(-view, up);
    reflected = normalize(reflected + max(0.002 - dot(reflected, up), 0.0) * up);

    const float backFade = 1.0 - smoothstep(0.65, 0.92, dot(reflected, view));
    const float distFade = 1.0 - smoothstep(1100.0, SSR_MAX_DISTANCE, depth);
    const float roughFade = 1.0 - smoothstep(0.24, 0.32, bestRough);
    const float baseWeight = backFade * distFade * roughFade;
    if (baseWeight <= 1e-3)
    {
        ssrOut[id] = float4(0.0, 0.0, 0.0, SsrWaterInfo(depth, 0.0));
        return;
    }

    // Exponential world-space march + 5-step binary refinement against point-loaded hdr.a.
    const float3 origin = p + up * max(0.014, 0.0007 * depth);
    const float stepAdd = max(0.03, 0.0010 * depth);
    const float maxTravel = min(WaterReflectionTravel, 2.8 * depth + 360.0);
    float last = 0.0, travel = max(0.04, 0.0015 * depth);
    bool found = false;
    float2 hitUv = 0.0;
    float hitDepth = 0.0, hitTravel = 0.0;

    [loop] for (uint step = 0u; step < 52u && travel < maxTravel; ++step)
    {
        const float3 rayPt = origin + reflected * travel;
        float2 uv; float z;
        if (!SsrProject(rayPt, uv, z)) break;
        const float sceneDist = SsrSceneDist(uv, int2(dims));
        const float rayDist = length(rayPt);
        const float stepLen = travel - last;
        const float delta = rayDist - sceneDist;
        const float coarseThick = max(2.6 * stepLen, 0.95 + 0.030 * sceneDist);
        if (sceneDist > 0.1 && delta > 0.0 && delta < coarseThick)
        {
            float lo = last, hi = travel;
            [unroll] for (uint ref = 0u; ref < 5u; ++ref)
            {
                const float mid = 0.5 * (lo + hi);
                const float3 mp = origin + reflected * mid;
                float2 muv; float mz;
                if (!SsrProject(mp, muv, mz)) { hi = mid; continue; }
                const float md = SsrSceneDist(muv, int2(dims));
                if (md > 0.1 && length(mp) > md) hi = mid; else lo = mid;
            }
            const float3 hitPt = origin + reflected * hi;
            float hz;
            if (SsrProject(hitPt, hitUv, hz))
            {
                hitDepth = SsrSceneDist(hitUv, int2(dims));
                const float err = abs(length(hitPt) - hitDepth);
                const float fineThick = max(1.1, 0.72 * stepLen + 0.022 * hitDepth);
                const float aboveWater = dot(hitPt - p, up);
                const float minAbove = max(-0.08, 0.0020 * hi - 0.14); // prevent grazing horizon smears on flat lakes
                if (hitDepth > 0.1 && err < fineThick && aboveWater > minAbove)
                {
                    hitTravel = hi;
                    found = true;
                    break;
                }
            }
        }
        last = travel;
        travel = travel * 1.135 + stepAdd;
    }

    if (!found)
    {
        ssrOut[id] = SsrPlanarHistory(id, receiverPx, fDims, p, depth, 0.0, 0.0);
        return;
    }

    const float3 skyDir = normalize(reflected + max(0.02 - dot(reflected, up), 0.0) * up);
    ShadowRay noShadow = (ShadowRay)0;
    noShadow.on = false;
    float3 skyTrans; bool skyGround;
    const float3 skyRefl = IntegrateScattering(heightKm, dot(skyDir, up), dot(up, lightDir.xyz),
                                               dot(skyDir, lightDir.xyz), 1e9, 3u, true, noShadow,
                                               skyTrans, skyGround);

    const float3 hitRgb = SsrFilterHit(hitUv, hitDepth, hitTravel, bestRough, skyRefl, fDims);

    // Two-leg aerial perspective along the reflected ray (reflector -> water) so distant trees/hills match real haze.
    float3 legTrans; bool legGround;
    const float3 legInscatter = IntegrateScattering(heightKm, dot(skyDir, up), dot(up, lightDir.xyz),
                                                    dot(skyDir, lightDir.xyz), hitTravel * 0.001, 2u, true, noShadow,
                                                    legTrans, legGround);
    const float3 hitFogged = hitRgb * legTrans + legInscatter;

    const float parallax = clamp(hitTravel / max(depth + hitTravel, 1.0), 0.006, 1.0);
    ssrOut[id] = SsrPlanarHistory(id, receiverPx, fDims, p, depth, (hitFogged - skyRefl) * baseWeight, parallax);
}

#else // WATER_SSR_RESOLVE

Texture2D<float4> ssrInput  : register(t4);  // Negative alpha marks a quad without reflecting water.
Texture2D<float4> ssrSun    : register(t17); // mSunPart (SunSrv, read-only)
RWTexture2D<float4> ssrHdr  : register(u0);  // mHdrTarget (ContactHdrUav, R/W)

// The alpha channel is packed. Decode each neighbour before filtering radiance and ray travel.
float4 SampleSsrWater(float2 at, int2 hDims, float depth, out float weight)
{
    const int2 base = int2(floor(at));
    const float2 t = frac(at);
    float4 sum = 0.0;
    weight = 0.0;
    [unroll] for (int y = 0; y <= 1; ++y)
    [unroll] for (int x = 0; x <= 1; ++x)
    {
        const int2 q = clamp(base + int2(x, y), int2(0, 0), hDims - 1);
        const float4 tap = ssrInput.Load(int3(q, 0));
        if (tap.a <= 0.0) continue;
        const float2 info = SsrReadWaterInfo(tap.a);
        const float w = (x ? t.x : 1.0 - t.x) * (y ? t.y : 1.0 - t.y)
                      * exp2(-abs(info.x - depth) / max(0.55, 0.065 * depth));
        sum += w * float4(tap.rgb, info.y);
        weight += w;
    }
    return sum;
}

[numthreads(8, 8, 1)]
void CSMain(uint2 pixel : SV_DispatchThreadID)
{
    uint w, h;
    ssrHdr.GetDimensions(w, h);
    if (pixel.x >= w || pixel.y >= h) return;

    const float4 solar = ssrSun.Load(int3(pixel, 0));
    float refl, rough;
    float2 slope;
    if (!UnpackWaterSsr(solar.a, refl, rough, slope)) return;

    const float4 scene = ssrHdr[pixel];
    const float depth = abs(scene.a) * 1000.0;
    if (depth <= 0.1 || depth >= SSR_MAX_DISTANCE) return;

    uint hw, hh;
    ssrInput.GetDimensions(hw, hh);
    const int2 hDims = int2(hw, hh);
    const float2 halfCoord = (float2(pixel) + 0.5) * 0.5 - 0.5;
    float localSupport;
    const float4 localSum = SampleSsrWater(halfCoord, hDims, depth, localSupport);
    const float4 local = localSum / max(localSupport, 1e-5);
    const float parallax = local.a;

    // Exact per-pixel wave-slope reflection warp: zero at the shoreline contact (anchored to trunks/rocks), growing
    // into horizontal ripple ribbons and vertical shimmer columns away from the bank.
    const float3 view = -SsrViewRay(float2(pixel), float2(w, h));
    const float viewElev = saturate(dot(view, camVertical.xyz));
    const float vertScale  = (float(hh) / max(camUp.w, 0.25)) * parallax * 0.90;
    const float horizScale = (float(hw) / max(camRight.w, 0.25)) * parallax * (0.18 + 0.42 * viewElev);
    float2 rippleOff = float2(
        clamp(slope.y * horizScale, -10.0, 10.0),
        clamp(-slope.x * vertScale, -22.0, 22.0)
    );

    const float2 warpedCoord = halfCoord + rippleOff;
    const float vSpread = clamp(0.85 + (0.55 + rough * 14.0) * parallax, 0.85, 4.6);
    const float hSpread = clamp(0.75 + rough * 3.2 * parallax, 0.75, 1.8);
    static const float2 offsets[4] = {
        float2(0.0, -1.45), float2(0.0, 1.45), float2(-1.2, 0.0), float2(1.2, 0.0)
    };
    float warpSupport;
    float3 deltaSum = 2.0 * SampleSsrWater(warpedCoord, hDims, depth, warpSupport).rgb;
    float totalWeight = 2.0 * warpSupport;
    [unroll] for (uint i = 0u; i < 4u; ++i)
    {
        float support;
        const float w = i < 2 ? 1.25 : 0.70;
        deltaSum += w * SampleSsrWater(warpedCoord + offsets[i] * float2(hSpread, vSpread), hDims, depth, support).rgb;
        totalWeight += w * support;
    }
    // As the displaced footprint reaches dry land, return continuously to the same receiving water.
    const float3 delta = lerp(local.rgb, deltaSum / max(totalWeight, 1e-5), smoothstep(0.0, 0.85, warpSupport));
    if (all(abs(delta) <= 1e-6)) return;

    // Calibrate reflection coherence & dark floor by physical surface roughness:
    // calm lake -> poised crisp reflection; rippled river -> softer wavy blend; choppy sea -> broad color wash.
    const float roughT = smoothstep(0.02, 0.18, rough);
    const float coherence = lerp(0.92, 0.50, roughT);
    const float darkFloor = lerp(0.28, 0.44, roughT);
    const float tiltMod = clamp(1.0 + slope.x * 1.35, 0.68, 1.16);

    // Replace sky reflection ONLY within the indirect (non-solar) component so direct sun glint stays intact.
    const float3 direct = min(max(solar.rgb, 0.0), max(scene.rgb, 0.0));
    const float3 indirect = max(scene.rgb - direct, 0.0);
    const float3 newIndirect = max(indirect + (refl * coherence * tiltMod) * delta, indirect * darkFloor);
    ssrHdr[pixel] = float4(direct + newIndirect, scene.a);
}
#endif
