// TerrainTemporalReproject.hlsl - 2x2 hardware-quad-aligned temporal terrain reuse.
// Reprojects static dry terrain pixels from the previous frame's linear HDR + sunPart using exact
// depth reconstruction and Frame::reproject, clearing mTerrainShadeDepth to 0 on accepted pixels so
// hardware Early-Z skips PixelShader completely. Every 4x4 tile refreshes one full 2x2 quad per
// frame (100% active lanes, exact ddx/ddy derivatives); water, coasts, disocclusions, high parallax,
// and drifted pixels always shade fresh.
#include "Planet.hlsli"
#define SHIP_SHADOW_REGION_ONLY
#include "TerrainShipShadow.hlsli"

cbuffer TerrainTemporalConstants : register(b1)
{
    float3 camMoveFace;    // mCamPos - mPrevCamPos in current face frame (m)
    uint   temporalFrame;  // monotonic frame index for 2x2 quad Bayer cycle
    float  maxDrift;       // accumulated resampling + parallax budget before forcing fresh shade
    float  turnLimit;      // max single-frame transverse view-angle turn (rad)
    float  zoomLimit;      // max single-frame log-distance change
    uint   previousCasters; // bit 0: ship, bit 1: actor mask in prevMeta, bit 2: unchanged ship shadow
    float4x4 previousShadow; // current camera frame to previous ship sunlight map
};

Texture2D<float>  currVisibleDepth : register(t0); // mDepthStencilBuffer (terrain + objects + foliage)
Texture2D<float>  currTerrainDepth : register(t1); // mTerrainDepthCopy[write] (terrain-only depth)
Texture2D<float>  prevVisibleDepth : register(t2); // mPrevVisibleDepth (prev frame terrain + objects + foliage)
Texture2D<float>  prevTerrainDepth : register(t3); // mTerrainDepthCopy[read] (prev frame terrain-only depth)
Texture2D<float4> prevHdr          : register(t4); // mTerrainHistoryHdr (linear RGB + dist km)
Texture2D<float4> prevSun          : register(t5); // mTerrainHistorySun (linear solar RGB + waterMeta/ship)
Texture2D<float>  prevMeta         : register(t6); // drift, or -1 for an untrusted pixel
Texture2D<float>  actorDepth       : register(t7); // current actor shadow map
SamplerState      linearClamp      : register(s0);

struct Output
{
    float4 hdr   : SV_TARGET0;
    float4 sun   : SV_TARGET1;
    float  meta  : SV_TARGET2;
    float  depth : SV_Depth;
};

static const float DEPTH_NEAR_Z = 0.05;

// Four gathers at +/-1 cover texels floor(uv * side) + [-1,+1] on both
// axes, plus the nearest outer row and column. The guard is at least half
// a texel at either edge. Count any caster, regardless of receiver depth,
// bias or PCF weight. This also covers long shadows at grazing incidence.
bool ActorShadowFootprint(float3 pos)
{
    const float4 c = mul(float4(pos, 1.0), charSunShadow);
    if (!all(isfinite(c)) || c.w <= 0.0 || !all(isfinite(charShadowInfo.zw)))
        return true;
    const float3 q = c.xyz / c.w;
    [branch] if (any(abs(q.xy) > 1.0 + charShadowInfo.z)
                 || q.z < -charShadowInfo.w || q.z > 1.0 + charShadowInfo.w)
        return false;
    const float2 uv = saturate(q.xy * float2(0.5,-0.5) + 0.5);
    const float4 a = actorDepth.GatherRed(linearClamp, uv, int2(-1,-1));
    const float4 b = actorDepth.GatherRed(linearClamp, uv, int2( 1,-1));
    const float4 d = actorDepth.GatherRed(linearClamp, uv, int2(-1, 1));
    const float4 e = actorDepth.GatherRed(linearClamp, uv, int2( 1, 1));
    return any(min(min(a,b), min(d,e)) < 1.0);
}

// A discard leaves the clear value (-1) and the original depth intact. With
// an active actor map, distinguish clean, freshly shaded pixels from shadows,
// occluders and unclassified pixels. Preserve the exact D32 depth so EQUAL
// overwrites both colour targets and the clean history starts at zero drift.
Output FreshTerrain(float td)
{
    if (charShadowInfo.x < 0.5)
        discard;
    Output fresh = (Output)0;
    fresh.depth = td;
    return fresh;
}

// The five bilinear Catmull-Rom samples fit in the 4x4 square centred
// on base + 1. Never pull an old silhouette through the outer taps.
bool CleanCubicFootprint(int2 base, float2 size)
{
    const float2 corner = float2(base) / size;
    const float4 a = prevMeta.GatherRed(linearClamp, corner);
    const float4 b = prevMeta.GatherRed(linearClamp, corner, int2(2, 0));
    const float4 c = prevMeta.GatherRed(linearClamp, corner, int2(0, 2));
    const float4 d = prevMeta.GatherRed(linearClamp, corner, int2(2, 2));
    return all(min(min(a,b), min(c,d)) >= 0.0);
}

Output PSMain(float4 position : SV_POSITION)
{
    const int2 pixel = int2(position.xy);
    const float td = currTerrainDepth.Load(int3(pixel, 0));
    const float vd = currVisibleDepth.Load(int3(pixel, 0));
    // Skip sky and any pixel occluded by objects, foliage, ship, city or domes.
    if (td <= 0.0 || vd != td)
        discard;

    // 4x4 Bayer cycle over 8x8 coarse-HiZ blocks (32x32 tiles -> 1/16 = 6.25% periodic refresh/frame):
    // every refreshed pixel belongs to a full 8x8 block (100% active lanes, exact ddx/ddy, coarse Hi-Z on 15/16 blocks).
    static const uint kBayer4x4[16] = {
         0u,  8u,  2u, 10u,
        12u,  4u, 14u,  6u,
         3u, 11u,  1u,  9u,
        15u,  7u, 13u,  5u
    };
    const uint2 blk = (uint2(pixel) >> 3u) & 3u;
    const uint bayerId = kBayer4x4[(blk.y << 2u) | blk.x];

    float2 size;
    currTerrainDepth.GetDimensions(size.x, size.y);
    const float2 ndc = float2(2.0 * position.x / size.x - 1.0, 1.0 - 2.0 * position.y / size.y);
    const float3 ray = camForward.xyz + ndc.x * camRight.w * camRight.xyz + ndc.y * camUp.w * camUp.xyz;
    const float3 pos = (DEPTH_NEAR_Z / td) * ray;
    const float currDist = length(pos);
    if (!all(isfinite(pos)) || !(currDist > 0.0 && currDist < 1e9))
        discard;

    // Classify before Bayer rejection so even periodic refreshes have a mask.
    [branch] if (charShadowInfo.x > 0.5)
    {
        if (ActorShadowFootprint(pos))
            discard;
    }
    if (bayerId == (temporalFrame & 15u))
        return FreshTerrain(td);
    const bool previousActors = (previousCasters & 2u) != 0u;
    const float4 prevClip = mul(float4(pos, 1.0), reproject);
    if (!(prevClip.w > DEPTH_NEAR_Z))
        return FreshTerrain(td);
    const float2 prevUv = (prevClip.xy / prevClip.w) * float2(0.5, -0.5) + 0.5;
    const float2 prevPixel = prevUv * size;
    if (!all(isfinite(prevPixel)) || any(prevPixel < 1.5) || any(prevPixel >= size - 1.5))
        return FreshTerrain(td);
    const float expectedPrevDepth = prevClip.z / prevClip.w;

    const float3 vDir = pos / max(currDist, 1e-4);
    const float turn = length(camMoveFace - dot(camMoveFace, vDir) * vDir) / max(currDist, 0.1);
    const float prevDist = length(pos + camMoveFace);
    // Respect both ends of a moving shadow, including the first frame after
    // the hull leaves the view. Refresh the penumbra and a two-pixel border.
    const float pixelSlope = max(abs(camRight.w) / size.x, abs(camUp.w) / size.y);
    const float margin = 0.10 + 4.0 * pixelSlope * max(currDist, prevDist);
    if ((previousCasters & 4u) == 0u) {
        if (shipSphere.w > 0.0 && ShipShadowRegion(mul(float4(pos, 1.0), shipSunShadow), margin))
            return FreshTerrain(td);
        if ((previousCasters & 1u) != 0u && ShipShadowRegion(mul(float4(pos, 1.0), previousShadow), margin))
            return FreshTerrain(td);
    }
    const float zoom = abs(log(max(prevDist, 0.1) / max(currDist, 0.1)));
    if (!(turn <= turnLimit) || !(zoom <= zoomLimit))
        return FreshTerrain(td);

    const bool ssrActive = camForward.w > 0.5;
    const bool still = all(abs(prevPixel - position.xy) < 0.01);
    float4 outHdr, outSun;
    float outDrift;

    if (still)
    {
        const float pvd = prevVisibleDepth.Load(int3(pixel, 0));
        const float ptd = prevTerrainDepth.Load(int3(pixel, 0));
        if (ptd <= 0.0 || pvd != ptd)
            return FreshTerrain(td);
        if (abs(ptd - expectedPrevDepth) > 0.015 * expectedPrevDepth)
            return FreshTerrain(td);
        const float meta = prevMeta.Load(int3(pixel, 0));
        if (previousActors && meta < 0.0)
            return FreshTerrain(td);
        outHdr = prevHdr.Load(int3(pixel, 0));
        outSun = prevSun.Load(int3(pixel, 0));
        // Reject moving ocean (hdr.a <= 0), close water SSR (sun.a < 0 when SSR active), ship (sun.a > 0.5), or non-finite FP16 glint.
        if (outHdr.a <= 0.0 || (ssrActive && outSun.a < 0.0) || outSun.a > 0.5
            || !all(isfinite(outHdr)) || !all(isfinite(outSun)))
            return FreshTerrain(td);
        outDrift = max(meta, 0.0) + turn * 5.0 + zoom * 3.5;
        if (outDrift > maxDrift)
            return FreshTerrain(td);
    }
    else
    {
        // Local smooth-slope depth gradient from current terrain depth to avoid false horizon rejection.
        const int2 maxPx = int2(size) - 1;
        const float tdR = currTerrainDepth.Load(int3(min(pixel + int2(1, 0), maxPx), 0));
        const float tdL = currTerrainDepth.Load(int3(max(pixel - int2(1, 0), int2(0, 0)), 0));
        const float tdD = currTerrainDepth.Load(int3(min(pixel + int2(0, 1), maxPx), 0));
        const float tdU = currTerrainDepth.Load(int3(max(pixel - int2(0, 1), int2(0, 0)), 0));
        const float gradX = min(tdR > 0.0 ? abs(td - tdR) : 1e30, tdL > 0.0 ? abs(td - tdL) : 1e30);
        const float gradY = min(tdD > 0.0 ? abs(td - tdD) : 1e30, tdU > 0.0 ? abs(td - tdU) : 1e30);
        const float gradD = ((gradX < 1e20 ? gradX : 0.0) + (gradY < 1e20 ? gradY : 0.0)) * (expectedPrevDepth / td);

        const float2 p = prevPixel - 0.5;
        const int2 base = int2(floor(p));
        const float2 f = p - float2(base);
        const float4 w = float4((1.0 - f.x) * (1.0 - f.y), f.x * (1.0 - f.y), (1.0 - f.x) * f.y, f.x * f.y);

        const float tapDepthTol = max(0.015 * expectedPrevDepth, 2.0 * gradD);
        float4 loHdr = 1e30, hiHdr = -1e30;
        float4 loSun = 1e30, hiSun = -1e30;
        float4 hdrBilin = 0.0, sunBilin = 0.0;
        float depthBilin = 0.0, dMin = 1e30, dMax = -1e30;
        float driftBilin = 0.0;
        float validWeight = 0.0;
        uint validCount = 0u;

        [unroll] for (int k = 0; k < 4; ++k)
        {
            const int2 t = base + int2(k & 1, k >> 1);
            const float pvd = prevVisibleDepth.Load(int3(t, 0));
            const float ptd = prevTerrainDepth.Load(int3(t, 0));
            if (ptd <= 0.0 || pvd != ptd)
                continue;
            if (abs(ptd - expectedPrevDepth) > tapDepthTol)
                continue;
            const float4 h = prevHdr.Load(int3(t, 0));
            const float4 s = prevSun.Load(int3(t, 0));
            // Reject moving waves, close SSR water, ship, or non-finite values.
            const float wk = w[k];
            if (wk <= 0.0 || h.a <= 0.0 || (ssrActive && s.a < 0.0) || s.a > 0.5
                || !all(isfinite(h)) || !all(isfinite(s)))
                continue;
            validWeight += wk;
            ++validCount;
            depthBilin += wk * ptd;
            dMin = min(dMin, ptd);
            dMax = max(dMax, ptd);
            hdrBilin += wk * h;
            sunBilin += wk * s;
            loHdr = min(loHdr, h);
            hiHdr = max(hiHdr, h);
            loSun = min(loSun, s);
            hiSun = max(hiSun, s);
            const float meta = prevMeta.Load(int3(t, 0));
            if (previousActors && meta < 0.0)
                return FreshTerrain(td);
            driftBilin += wk * max(meta, 0.0);
        }

        if (validWeight < 0.35)
            return FreshTerrain(td);
        const float invValid = rcp(validWeight);
        depthBilin *= invValid;
        hdrBilin *= invValid;
        sunBilin *= invValid;
        driftBilin *= invValid;

        if (abs(depthBilin - expectedPrevDepth) > max(0.014 * expectedPrevDepth, 1.5 * gradD))
            return FreshTerrain(td);
        if (validCount > 1u && dMax - dMin > max(0.030 * expectedPrevDepth, 3.0 * gradD))
            return FreshTerrain(td);

        const float2 nearestCenter = round(prevPixel - 0.5) + 0.5;
        const float fracShift = length(prevPixel - nearestCenter);
        const float oceanTurnDrift = loSun.a < 0.0 ? turn * 10.0 : 0.0;
        outDrift = driftBilin + fracShift * 0.18 + turn * 4.0 + zoom * 3.0 + oceanTurnDrift
                 + (validCount < 4u ? 0.30 : 0.0);
        // Align periodic & drift refreshes to solid 8x8 coarse-HiZ blocks (100% warp occupancy):
        //   outDrift < 1.0 : 1/16 (every 16 frames, checked above)
        //   outDrift >= 1.0: 1/8  (every 8 frames, solid 8x8 block)
        //   outDrift >= 1.8: 1/4  (every 4 frames, solid 8x8 block)
        //   outDrift >= 3.2: immediate fallback on extreme parallax
        if (outDrift >= 3.2)
            return FreshTerrain(td);
        if (outDrift >= 1.8 && (bayerId & 3u) == (temporalFrame & 3u))
            return FreshTerrain(td);
        if (outDrift >= 1.0 && (bayerId & 7u) == (temporalFrame & 7u))
            return FreshTerrain(td);

        bool cubic = validCount == 4u;
        [branch] if (cubic && previousActors)
            cubic = CleanCubicFootprint(base, size);
        [branch] if (cubic)
        {
            // 5-tap Catmull-Rom clamped to the verified 2x2 terrain neighborhood (crisp detail, zero bleed/ringing).
            const float2 texPos1 = float2(base) + 0.5;
            const float2 w0 = f * (-0.5 + f * (1.0 - 0.5 * f));
            const float2 w1 = 1.0 + f * f * (-2.5 + 1.5 * f);
            const float2 w2 = f * (0.5 + f * (2.0 - 1.5 * f));
            const float2 w3 = f * f * (-0.5 + 0.5 * f);
            const float2 w12 = w1 + w2;
            const float2 p0 = (texPos1 - 1.0) / size;
            const float2 p3 = (texPos1 + 2.0) / size;
            const float2 p12 = (texPos1 + w2 / w12) / size;
            const float c0 = w0.x * w12.y, c1 = w12.x * w0.y, c2 = w12.x * w12.y, c3 = w3.x * w12.y, c4 = w12.x * w3.y;
            const float invNorm = rcp(c0 + c1 + c2 + c3 + c4);

            const float3 crHdr = (prevHdr.SampleLevel(linearClamp, float2(p0.x, p12.y), 0.0).rgb * c0
                                + prevHdr.SampleLevel(linearClamp, float2(p12.x, p0.y), 0.0).rgb * c1
                                + prevHdr.SampleLevel(linearClamp, p12, 0.0).rgb * c2
                                + prevHdr.SampleLevel(linearClamp, float2(p3.x, p12.y), 0.0).rgb * c3
                                + prevHdr.SampleLevel(linearClamp, float2(p12.x, p3.y), 0.0).rgb * c4) * invNorm;
            const float3 crSun = (prevSun.SampleLevel(linearClamp, float2(p0.x, p12.y), 0.0).rgb * c0
                                + prevSun.SampleLevel(linearClamp, float2(p12.x, p0.y), 0.0).rgb * c1
                                + prevSun.SampleLevel(linearClamp, p12, 0.0).rgb * c2
                                + prevSun.SampleLevel(linearClamp, float2(p3.x, p12.y), 0.0).rgb * c3
                                + prevSun.SampleLevel(linearClamp, float2(p12.x, p3.y), 0.0).rgb * c4) * invNorm;

            outHdr.rgb = all(isfinite(crHdr)) ? clamp(crHdr, loHdr.rgb, hiHdr.rgb) : hdrBilin.rgb;
            outSun.rgb = all(isfinite(crSun)) ? clamp(crSun, loSun.rgb, hiSun.rgb) : sunBilin.rgb;
        }
        else
        {
            outHdr.rgb = hdrBilin.rgb;
            outSun.rgb = sunBilin.rgb;
        }
        // Update stored surface distance (km) accurately for camera motion along the view ray.
        outHdr.a = max(hdrBilin.a + (currDist - prevDist) * 0.001, 1e-4);
        outSun.a = loSun.a < 0.0 ? -1.0 : 0.0;
    }

    Output o;
    o.hdr = outHdr;
    o.sun = outSun;
    o.meta = outDrift;
    o.depth = 0.0; // clear mTerrainShadeDepth to sky so TERRAIN_SHADE Early-Z skips this pixel
    return o;
}
