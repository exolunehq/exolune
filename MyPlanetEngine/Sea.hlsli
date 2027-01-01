// FFT ocean spike: shared displacement derivatives, LEAN slope moments and persistent foam.
// The atmospheric reflection and shallow-water optics remain the engine's common water functions.
// Foam material adapted from Noniv/web-ocean (MIT); see third_party/web-ocean/LICENSE.
#ifndef SEA_HLSLI
#define SEA_HLSLI
#include "OceanSurface.hlsli"
#include "OceanGlint.hlsli"
float Whitecaps(float u) { return min(3.84e-6*pow(u,3.41),0.5); }
// The normal law's tail beyond z, times e^(z^2 / 2), for z >= 0: erfcx, Abramowitz and Stegun 7.1.26, within 1.5e-7.
float3 ScaledTail(float3 z)
{
    const float3 t = 1.0 / (1.0 + 0.3275911 * 0.70710678 * z);
    return 0.5 * t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429))));
}

// log of the normal law's tail beyond z, for any z, and that log plus z^2 / 2 where z >= 0, without overflow.
float3 LogTail(float3 z)
{
    const float3 t = ScaledTail(abs(z));
    return z >= 0.0 ? log(t) - 0.5 * z * z : log(1.0 - t * exp(-0.5 * z * z));
}

// Depth-limited breaking of the incident FFT crests. H/d ~= 0.78 gives a crest threshold of 0.39 d.
// Unresolved heights retain their exceedance probability, rather than deleting the surf with the wave mips.
// This is a local foam source, not a simulation of refraction, sediment or swash on dry ground.
float CoastalFoam(OceanSurfaceData surface, float elevation, float spread)
{
    const float rms = sqrt(max(surface.heightWhole, 0.0));
    const float depth = -elevation, s = max(spread, 0.01), height = surface.incidentHeight;
    const float sigma = sqrt(max(surface.heightLost, 0.0) + 0.0004);
    // Deep ocean early-out: skip LogTail/exp and 6-point Gauss quadrature far from shore (< 1e-8 exact).
    [branch] if (depth > 5.0 * s + max(height + 5.0 * sigma, 0.0) / 0.39)
        return 0.0;
    const float threshold = (0.39 * depth - height) / sqrt(sigma * sigma + 0.1521 * s * s);
    float probability = exp(LogTail(threshold.xxx).x);
    [branch] if (depth <= 5.0 * s)
    {
        // A mixed footprint includes dry columns. Their apparent exceedance is not foam on water.
        const float wet = max(exp(LogTail((-depth / s).xxx).x), 1e-8);
        if (height > 5.0 * sigma)
            probability = max(probability - exp(LogTail((depth / s).xxx).x), 0.0) / wet;
        else if (height < -5.0 * sigma) probability = 0.0;
        else
        {
            // Only the mixed shore needs quadrature. Integrate the two independent distributions on d >= 0.
            const float lo = max(0.0, depth - 5.0 * s);
            const float hi = min(max(depth, 0.0) + 5.0 * s, max(height + 5.0 * sigma, 0.0) / 0.39);
            const float half = max(0.5 * (hi - lo), 0.0), centre = 0.5 * (lo + hi);
            static const float2 gauss[6] = {
                float2(0.125233409, 0.249147046), float2(0.367831499, 0.233492537),
                float2(0.587317954, 0.203167427), float2(0.769902674, 0.160078329),
                float2(0.904117256, 0.106939326), float2(0.981560634, 0.047175336)
            };
            float sum = 0.0;
            [loop] for (uint i = 0u; i < 6u; ++i)
            {
                const float2 d = centre + float2(-half, half) * gauss[i].x;
                const float2 z = (d - depth) / s;
                const float2 tail = exp(LogTail(float3((0.39 * d - height) / sigma, 0.0)).xy);
                sum += gauss[i].y * dot(exp(-0.5 * z * z), tail);
            }
            probability = half * sum / (2.506628275 * s * wet);
        }
    }
    return 0.75 * smoothstep(0.02, 0.08, rms) * saturate(probability);
}

// Seam-free biplanar sample on planet-anchored q (tile must divide 64 m detailAnchor).
float4 WaterBiplanarSample(Texture2DArray<float4> tex, SamplerState samp, uint slice,
                           float3 q, float3 dqdx, float3 dqdy, float3 upP, float tile)
{
    const float3 a = abs(upP);
    float2 u0, dx0, dy0, u1, dx1, dy1;
    float p0, p1;
    if (a.y >= a.x && a.y >= a.z)
    {
        u0 = q.xz; dx0 = dqdx.xz; dy0 = dqdy.xz; p0 = a.y;
        if (a.x >= a.z) { u1 = q.yz; dx1 = dqdx.yz; dy1 = dqdy.yz; p1 = a.x; }
        else            { u1 = q.xy; dx1 = dqdx.xy; dy1 = dqdy.xy; p1 = a.z; }
    }
    else if (a.x >= a.z)
    {
        u0 = q.yz; dx0 = dqdx.yz; dy0 = dqdy.yz; p0 = a.x;
        if (a.y >= a.z) { u1 = q.xz; dx1 = dqdx.xz; dy1 = dqdy.xz; p1 = a.y; }
        else            { u1 = q.xy; dx1 = dqdx.xy; dy1 = dqdy.xy; p1 = a.z; }
    }
    else
    {
        u0 = q.xy; dx0 = dqdx.xy; dy0 = dqdy.xy; p0 = a.z;
        if (a.y >= a.x) { u1 = q.xz; dx1 = dqdx.xz; dy1 = dqdy.xz; p1 = a.y; }
        else            { u1 = q.yz; dx1 = dqdx.yz; dy1 = dqdy.yz; p1 = a.x; }
    }
    const float invT = 1.0 / tile;
    const float4 s0 = tex.SampleGrad(samp, float3(u0 * invT, slice), dx0 * invT, dy0 * invT);
    const float w1 = smoothstep(0.65, 1.0, p1 / max(p0, 1e-4));
    const float blend = 0.5 * w1 * w1;
    [branch] if (blend <= 0.001) return s0;
    const float4 s1 = tex.SampleGrad(samp, float3(u1 * invT, slice), dx1 * invT, dy1 * invT);
    return lerp(s0, s1, blend);
}

float3 DeepWaterAlbedo(float type)
{
    return lerp(float3(0.0015, 0.0049, 0.033), float3(0.003, 0.012, 0.012), type);
}

float3 WaterAttenuation(float type)
{
    return lerp(float3(0.36, 0.07, 0.022), float3(0.5, 0.2, 0.3), type); // diffuse attenuation (1/m)
}

// Maritorena, Morel and Gentili 1994 shallow-water optics with custom bottom reflectance and bottom visibility output.
float3 WaterAlbedoEx(float elevation, float spread, float type, float3 bottom, out float3 bottomSeen)
{
    const float3 deep = DeepWaterAlbedo(type);
    const float3 k = WaterAttenuation(type);
    const float s = max(spread, 0.01), z0 = elevation / s;
    const float3 z1 = (elevation + 2.0 * k * s * s) / s;
    const float3 logNumerator = z1 >= 0.0 ? -0.5 * z0 * z0 + log(ScaledTail(abs(z1)))
                                          : 2.0 * k * (elevation + k * s * s) + LogTail(z1);
    bottomSeen = exp(min(logNumerator - LogTail(z0).x, 0.0));
    return deep + (bottom - deep) * bottomSeen;
}

float3 WaterAlbedo(float elevation, float spread, float type)
{
    float3 bottomSeen;
    return WaterAlbedoEx(elevation, spread, type, 0.54 * float3(0.30, 0.25, 0.18), bottomSeen);
}

// Moving irradiance from the point where sunlight crosses the water surface.
float ShallowCausticGain(float3 sunEntry, float3 upP, float pixel, float depth, float waterType,
                         float3 driftP, float muS, float sunShare, float foamDamp)
{
    const float causticFade = OctaveFade(-1.5, pixel);
    [branch] if (causticFade > 0.0 && depth > 0.01 && depth < 2.2 && muS > 0.02 && sunShare > 0.01 && foamDamp < 0.95)
    {
        const float3 shiftA = sunEntry - (driftP * 0.65 + upP * 0.18) * oceanTime.x;
        const int unitLog = (int)round(log2(detailOrigin.w));
        uint3 c; float3 f;
        LatticePoint(shiftA, unitLog + 2, c, f);
        const float3 nA = Noise3(c + 0x2C9Du, f);
        float web = max(saturate(1.0 - 2.2 * abs(nA.x)), saturate(1.0 - 2.2 * abs(nA.y)));
        web *= web; web *= web; // spatial mean = 0.297
        const float fineCaustic = OctaveFade(-2.5, pixel);
        if (fineCaustic > 0.0)
        {
            const float3 shiftB = sunEntry + (cross(upP, driftP) * 0.35 - driftP * 0.35) * oceanTime.x;
            LatticePoint(shiftB, unitLog + 3, c, f);
            const float3 nB = Noise3(c + 0x7A3Fu, f);
            float webB = max(saturate(1.0 - 2.2 * abs(nB.x)), saturate(1.0 - 2.2 * abs(nB.y)));
            webB *= webB; webB *= webB;
            web = lerp(web, 0.65 * web + 0.35 * webB, fineCaustic);
        }
        const float depthEnv = smoothstep(0.02, 0.20, depth) * exp(-depth * lerp(1.05, 2.1, waterType));
        return causticFade * depthEnv * (1.0 - foamDamp) * 1.15 * (web - 0.297);
    }
    return 0.0;
}

// Textured submerged pebble/sand bed + strictly zero-mean animated direct-sun caustics in clear shallow water.
void ShallowBedAndCaustics(float3 q, float3 dqdx, float3 dqdy, float3 upP, float pixel, float depth,
                           float cobbleShare, float sortedShare, float coarse, float3 bedPoint, float waterType, float3 driftP, float3 sunP, float muS,
                           float sunShare, float foamDamp, out float3 bottomAlbedo, out float causticGain)
{
    const float3 meanBed = 0.54 * lerp(float3(0.30, 0.25, 0.18), float3(0.24, 0.22, 0.19), cobbleShare);
    bottomAlbedo = meanBed;
    causticGain = 0.0;

    [branch] if (depth < 3.5 && pixel < 0.5)
    {
        const float4 sandMean = materialColor.SampleLevel(materialSampler, float3(0.5, 0.5, MATERIAL_SAND), MATERIAL_LAST_MIP);
        const float4 sandTap = WaterBiplanarSample(materialColor, materialSampler, MATERIAL_SAND, q, dqdx, dqdy, upP, SAND_TILE);
        float3 bedMod = sandTap.rgb / max(sandMean.rgb, 1e-4);
        if (cobbleShare > 0.02)
        {
            float3 pebbleMod = 1.0;
            [branch] if (sortedShare < 0.999) {
                const float4 cobbleMean = materialColor.SampleLevel(materialSampler, float3(0.5, 0.5, MATERIAL_COBBLE), MATERIAL_LAST_MIP);
                const float4 cobbleTap = WaterBiplanarSample(materialColor, materialSampler, MATERIAL_COBBLE, q, dqdx, dqdy, upP, TILES[MATERIAL_COBBLE]);
                pebbleMod = cobbleTap.rgb / max(cobbleMean.rgb, 1e-4);
                const float fineWeight = 1.0 - smoothstep(-4.5, -2.5, pixel);
                if (fineWeight > 0.01) {
                    const float4 fineMean = materialColor.SampleLevel(materialSampler, float3(0.5, 0.5, MATERIAL_FINE + MATERIAL_SCREE), MATERIAL_LAST_MIP);
                    const float4 fineTap = WaterBiplanarSample(materialColor, materialSampler, MATERIAL_FINE + MATERIAL_SCREE, q, dqdx, dqdy, upP, FINE_TILE);
                    pebbleMod = lerp(pebbleMod, pebbleMod * (fineTap.rgb / max(fineMean.rgb, 1e-4)), fineWeight * 0.75);
                }
            }
            [branch] if (sortedShare > 0.0) {
                const float resolved = ShingleStoneDetail(coarse, dqdx, dqdy);
                Texture stones = FlatTexture();
                [branch] if (resolved > 0.0)
                    stones = GeneratedTextureOriented(MATERIAL_COBBLE, TILES[MATERIAL_COBBLE], MATERIAL_FINE + MATERIAL_SCREE,
                        bedPoint, dqdx, dqdy, upP, upP, 0.0, false, false, -1.0, ShingleSizeRange(coarse));
                const float3 matrix = ShingleMatrixFactor(float3(0.50, 0.42, 0.30));
                GradeShingle(stones, coarse, resolved, matrix, bedMod);
                pebbleMod = lerp(pebbleMod, stones.color / lerp(matrix, 1.0, coarse), sortedShare);
            }
            bedMod = lerp(bedMod, pebbleMod, cobbleShare);
        }
        const float shoalFade = OctaveFade(1.0, pixel);
        if (shoalFade > 0.0)
        {
            uint3 c; float3 f;
            LatticePoint(q, (int)round(log2(detailOrigin.w)) - 1, c, f);
            const float3 n = Noise3(c + 0x4B71u, f);
            bedMod *= 1.0 + shoalFade * (0.18 * n.x + float3(0.05, 0.02, -0.05) * n.y);
        }
        const float contrastFade = (1.0 - smoothstep(-1.0, 0.5, pixel)) * exp(-0.35 * max(depth, 0.0));
        bottomAlbedo = meanBed * max(lerp(1.0.xxx, bedMod, 0.65 + 0.55 * contrastFade), 0.15);
    }

    const float3 sunTan = sunP - dot(sunP, upP) * upP;
    const float3 sunEntry = q - sunTan * (depth * 0.35 / max(muS, 0.25));
    causticGain = ShallowCausticGain(sunEntry, upP, pixel, depth, waterType, driftP, muS, sunShare, foamDamp);
}

// What a water surface reflects (docs/recherche-mer.md, section 4), the sea's as a wet shore's film: the sun's glint after
// Cox and Munk, the sky after Bruneton 2010. Its facets' slopes spread normally around those of `normal`, the surface the
// pixel shows, by `lost` along and across `along`; `whole`, the whole surface's spread, masks them at grazing angles.
// view, sun: towards the eye and the sun; height: the water's altitude (km); sunLight: the sun's light there.
struct WaterReflection
{
    float3 radiance; // the glint and the sky, reflected
    float3 sunRadiance; // only the direct solar glint, for cloud shadows
    float  fresnel;  // the share of the sky's light reflected: the rest enters the water
    float  glint;    // the glint as a reflectance, pi L / (E mu_s), without the air: the diagnostic view
};

// The sky's integration steps for the reflection: six for the sea, three for inland water, the same image within 1/255.
static uint gReflectionSteps = 6u;
WaterReflection ReflectOnWater(float3 up, float3 normal, float3 view, float3 sun, float3 along, float2 lost, float2 whole,
                               float height, float3 sunLight)
{
    WaterReflection r;
    const float muS=dot(up,sun);
    const float glint=WaterSourceGlint(up,normal,view,sun,along,lost,whole);
    r.glint = muS > 0.0 ? PI * glint / muS : 0.0;

    // The sky's reflection, along the mirror of the view about the shown normal, kept above the horizon; Fresnel averaged
    // over the lost slopes seen along the view (Bruneton 2010). The sky is the atmosphere's, marched from the water.
    float3 reflected = reflect(-view, normal);
    reflected = normalize(reflected + max(0.02 - dot(reflected, up), 0.0) * up);
    const float3 viewFlat = view - dot(view, up) * up;
    const float alongV = dot(viewFlat, along) * dot(viewFlat, along) / max(dot(viewFlat, viewFlat), 1e-9);
    const float sigmaV = sqrt(lost.x * alongV + lost.y * (1.0 - alongV));
    const float cosV = saturate(dot(view, normal));
    r.fresnel = 0.0204 + 0.9796 * pow(1.0 - cosV, 5.0 * exp(-2.69 * sigmaV)) / (1.0 + 22.7 * pow(sigmaV, 1.5));
    ShadowRay noShadow;
    noShadow.origin = 0.0;
    noShadow.direction = 0.0;
    noShadow.on = false;
    float3 skyTransmittance;
    bool hitsGround;
    const float3 sky = IntegrateScattering(height, dot(reflected, up), muS, dot(reflected, sun), 1e9, gReflectionSteps, true, noShadow,
                                           skyTransmittance, hitsGround);
    r.sunRadiance = sunLight * glint;
    r.radiance = r.fresnel * sky + r.sunRadiance;
    // Finite moons use the same facet distribution and Fresnel response as the Sun; skipped in daylight.
    const float daySunRef = muS > 0.05 ? dot(sunLight, 1.0) : 0.0;
    [unroll] for(uint moon=0;moon<3;++moon) {
        const float3 mFlux = Moonlight(moon);
        if (all(mFlux <= 0.0) || (daySunRef > 0.0 && dot(mFlux, 1.0) < 1e-6 * daySunRef)) continue;
        const float3 source=normalize(celestialPosition[moon].xyz);
        const float mu=dot(up,source);
        if (mu <= 0.0) continue;
        r.radiance+=mFlux*SunTransmittance(height,mu)
            *WaterSourceGlint(up,normal,view,source,along,lost,whole);
    }
    return r;
}


struct SeaSurface {
    float3 radiance;float3 sunRadiance;float foam;float glint;float2 wind;float moving;
    float foamFresh;float foamOld;float crest;
    float ssrReflectivity;float ssrRoughness;float2 ssrSlope;
};

// Camera-aligned 2D wave facet slope relative to local vertical: x tilts toward camera (vertical reflection shift),
// y tilts across view plane (horizontal ripple wiggle).
float2 WaterSsrSlope(float3 up, float3 normal, float3 view)
{
    const float3 nTan = normal - dot(normal, up) * up;
    const float3 vfRaw = view - dot(view, up) * up;
    const float vfLen2 = dot(vfRaw, vfRaw);
    if (vfLen2 < 1e-8) return 0.0;
    const float3 viewFlat = vfRaw * rsqrt(vfLen2);
    const float3 sideFlat = cross(up, viewFlat);
    return float2(dot(nTan, viewFlat), dot(nTan, sideFlat));
}
// A refracted ray intersects the local bed plane through the measured vertical depth.
// All positions and derivatives are in planet space, in metres relative to the detail anchor.
struct InlandBedHit
{
    float3 position, dx, dy;
    float path, depth;
};

static const float AIR_TO_WATER = 1.0 / 1.333;

InlandBedHit InlandBedAt(float3 q, float3 dx, float3 dy, float3 upP, float2 depthStep, float depth,
                         float3 incident, float eyeDistance, float3 waveNormal, float subpixelSlopeVariance, float attenuation)
{
    const float3 transmitted = refract(incident, waveNormal, AIR_TO_WATER);
    const float down = max(-dot(transmitted, upP), 0.05);
    float3 bedNormal = cross(dx - depthStep.x * upP, dy - depthStep.y * upP);
    bedNormal *= dot(bedNormal, upP) >= 0.0 ? 1.0 : -1.0;
    float3 tilt = bedNormal - dot(bedNormal, upP) * upP;
    // A near-tangent bank plane is a poor extrapolation across a channel. Bound its slope and reach.
    tilt /= max(max(dot(bedNormal, upP), length(tilt) / 0.75), 1e-10);
    bedNormal = upP + tilt * min(1.0, 0.55 * down / max(dot(transmitted, tilt), 1e-5));
    const float incidence = max(-dot(transmitted, bedNormal), 0.02);

    InlandBedHit hit;
    hit.path = max(depth, 0.0) / incidence;
    hit.depth = hit.path * down;
    hit.position = q + hit.path * transmitted;

    [branch] if (max(dot(dx, dx), dot(dy, dy)) > 256.0 || hit.depth > 40.0)
    {
        hit.dx = dx;
        hit.dy = dy;
        return hit; // only the spatial mean survives at this scale or optical thickness
    }

    // Differentiate Snell's law with respect to the eye ray, then intersect both ray differentials with the bed.
    const float muWater = max(-dot(waveNormal, transmitted), 0.05);
    const float bend = 1.0 + AIR_TO_WATER * dot(waveNormal, incident) / muWater;
    const float3 iDx = (dx - incident * dot(incident, dx)) / max(eyeDistance, 0.05);
    const float3 iDy = (dy - incident * dot(incident, dy)) / max(eyeDistance, 0.05);
    const float3 x = dx + hit.path * AIR_TO_WATER * (iDx - waveNormal * bend * dot(waveNormal, iDx));
    const float3 y = dy + hit.path * AIR_TO_WATER * (iDy - waveNormal * bend * dot(waveNormal, iDy));
    const float3 bedDx = x + transmitted * (dot(bedNormal, x) / incidence);
    const float3 bedDy = y + transmitted * (dot(bedNormal, y) / incidence);

    // Add the unresolved facets' angular spread to both axes of the projected pixel ellipse.
    const float xx = dot(bedDx, bedDx), yy = dot(bedDy, bedDy), xy = dot(bedDx, bedDy);
    const float split = length(float2(xx - yy, 2.0 * xy));
    const float major2 = 0.5 * (xx + yy + split);
    const float2 axis = xx >= yy ? float2(0.5 * (split + xx - yy), xy) : float2(xy, 0.5 * (split + yy - xx));
    float3 major = split > 1e-5 * (xx + yy) ? bedDx * axis.x + bedDy * axis.y : bedDx;
    major *= rsqrt(max(dot(major, major), 1e-30));
    const float3 minor = cross(normalize(bedNormal), major);
    const float3 area = cross(bedDx, bedDy);
    const float minor2 = dot(area, area) / max(major2, 1e-15);
    // A facet coherently tilted across this pixel bends the ray. Only subpixel variation spreads it.
    // Forward-scattered light contributes a broader halo as the optically thin, ballistic core gives way.
    const float facetDiameter = 2.0 * hit.path * muWater * bend;
    const float scattered = 1.0 - exp(-attenuation * hit.path);
    const float haloDiameter = 0.20 * hit.path * scattered;
    const float blur2 = facetDiameter * facetDiameter * subpixelSlopeVariance + haloDiameter * haloDiameter;
    hit.dx = major * sqrt(major2 + blur2);
    hit.dy = minor * sqrt(minor2 + blur2);
    return hit;
}

float3 InlandSediment(InlandBedHit hit, float3 upP, float cobbleShare, float bottomVisibility,
                      float3 submergedSun, out float skyCavity, out float sunIncidence)
{
    skyCavity = 1.0;
    sunIncidence = 1.0;
    const float footprint = max(length(hit.dx), length(hit.dy));
    const float bars = OctaveFade(3.0, log2(max(footprint, 1e-5)));
    [branch] if (bars > 0.0 && bottomVisibility > 0.015)
    {
        uint3 cell; float3 f;
        LatticePoint(hit.position, (int)round(log2(detailOrigin.w)) - 3, cell, f);
        cobbleShare = saturate(cobbleShare + 0.36 * bars * smoothstep(0.015, 0.10, bottomVisibility)
                               * Noise1(cell + 0x4B71u, f));
    }
    float3 sand = 0.54 * float3(0.30, 0.25, 0.18);
    float3 cobbles = 0.54 * float3(0.24, 0.22, 0.19);
    const float detail = (1.0 - smoothstep(0.25, 0.85, footprint)) * smoothstep(0.025, 0.16, bottomVisibility);
    [branch] if (detail > 0.001)
    {
        // The native pebble scan spans 2 m. Both photos use the terrain's planet-fixed stochastic tiling.
        const Texture sediment = GeneratedTexture(MATERIAL_SAND, SAND_TILE, MATERIAL_FINE + MATERIAL_SAND,
                                                hit.position, hit.dx, hit.dy, upP, upP, 0.0, false);
        const Texture stones = GeneratedTexture(MATERIAL_COBBLE, 2.0, MATERIAL_FINE + MATERIAL_SCREE,
                                                hit.position, hit.dx, hit.dy, upP, upP, 0.0, false);
        // Resolve whole stones where 14 cm spans several bed pixels and both light paths still transmit.
        const float resolved = OctaveFade(log2(0.14), log2(max(footprint, 1e-5)))
                             * smoothstep(0.72, 0.92, bottomVisibility);
        sand *= max(0.20, 1.0 + lerp(0.55, 0.85, resolved) * detail * (sediment.color - 1.0));
        cobbles *= max(0.16, 1.0 + lerp(0.68, 1.0, resolved) * detail * (stones.color - 1.0));
        [branch] if (resolved > 0.001)
        {
            // The central 80% of the calibrated scan's elevations span 4 cm. Exposed tops emerge from
            // the sandy matrix, while the area-mean mixture takes over when the rims become unresolved.
            const float fill = lerp(0.020, -0.020, cobbleShare);
            const float edge = max(0.003, 0.18 * footprint);
            const float exposed = smoothstep(fill - edge, fill + edge, stones.relief);
            const float stonyPatch = smoothstep(0.06, 0.48, cobbleShare);
            const float3 slope = stones.slope - upP * dot(upP, stones.slope);
            const float3 stoneNormal = normalize(upP - slope);
            const float directRatio = dot(stoneNormal, submergedSun) / max(dot(upP, submergedSun), 0.5);
            // Albedo and cavity in the bank are relative to their area means. Only the bottom receives this relief.
            skyCavity = lerp(1.0, clamp(stones.cavity, 0.27, 1.28), resolved * stonyPatch);
            sunIncidence = lerp(1.0, clamp(directRatio, 0.30, 1.50), resolved * exposed);
            cobbleShare = lerp(cobbleShare, exposed, resolved);
        }
    }
    return lerp(sand, cobbles, cobbleShare);
}

// Inland water: 10-band curl-free capillary gradient ladder (32 m down to 6.25 cm), equal-power flow advection,
// wind cat's-paws on sheltered lakes, Froude/slope rapids whitewater, textured shallow bed & direct-sun caustics.
SeaSurface InlandWaterAt(float3 pos, float3 q, float3 dqdx, float3 dqdy, float pixel, float3 up,
                         float3 bedNormal, float level, float depth, float2 depthStep, float2 levelStep, float3 flow, float sunShare)
{
    SeaSurface water = (SeaSurface)0;
    const float3 upP = PlanetDirection(up);
    const float3 sun = lightDir.xyz, sunP = PlanetDirection(sun);
    const float3 flowT = flow - dot(flow, upP) * upP;
    const float flowSpeed = length(flowT);
    const float riverShare = smoothstep(0.08, 0.55, flowSpeed);

    const float3 windP = foliageWind.x * faceX.xyz + foliageWind.y * faceY.xyz + foliageWind.z * faceZ.xyz;
    const float3 windT = windP - dot(windP, upP) * upP;
    const float windSpeed = length(windT);
    const float3 fallbackP = normalize(PlanetDirection(waveAxisX.xyz) - dot(PlanetDirection(waveAxisX.xyz), upP) * upP);
    const float3 windDirP = windSpeed > 0.05 ? windT / windSpeed : fallbackP;
    const float3 dirP = riverShare > 0.001
        ? normalize(lerp(windDirP, flowT / max(flowSpeed, 1e-4), riverShare))
        : windDirP;
    const float3 sideP = normalize(cross(upP, dirP));

    // Longitudinal river plunge slope + Froude number for physical rapids/whitewater.
    const float3 dirFace = normalize(float3(dot(dirP, faceX.xyz), dot(dirP, faceY.xyz), dot(dirP, faceZ.xyz)));
    const float plungeSlope = riverShare * max(dot(bedNormal, dirFace) / max(dot(bedNormal, up), 0.25), 0.0);
    const float bankSpeed = flowSpeed * smoothstep(0.05, 0.65, depth);
    const float froude = bankSpeed * rsqrt(9.81 * max(depth, 0.15));
    const float speedRapids = smoothstep(0.62, 1.35, froude) * smoothstep(0.75, 1.85, bankSpeed);
    const float slopeRapids = smoothstep(0.025, 0.12, plungeSlope) * smoothstep(0.35, 1.25, bankSpeed);
    const float bankRiffle  = smoothstep(0.09, 0.22, plungeSlope) * smoothstep(2.0, 3.6, bankSpeed)
                            * smoothstep(0.55, 1.05, froude) * (1.0 - smoothstep(0.05, 0.45, depth)) * 0.35;
    const float rapidsMean  = saturate(max(max(speedRapids * 0.72, slopeRapids * 0.85), bankRiffle));
    // Whitewater needs a loss of hydraulic head. Flow across a level shoal can have strong ripples and little aeration.
    const float area = dot(cross(dqdx, dqdy), upP);
    const float2 along = float2(dot(cross(dqdy, upP), dirP), dot(cross(upP, dqdx), dirP));
    const float stageDrop = abs(area) > 1e-10 ? max(-dot(levelStep, along) / area, 0.0) : 0.0;
    const float breaking = smoothstep(0.008, 0.065, stageDrop);
    const float foamCover = riverShare * (0.016 * speedRapids + breaking
                          * (0.46 * speedRapids + 0.24 * slopeRapids + 0.12 * bankRiffle));

    // Sheltered lake wind cat's-paws (16-32 m): alternates calm mirror & rippled patches; fades to 1.0 afar.
    float gustMod = 1.0;
    const float gustFade = (1.0 - riverShare) * OctaveFade(4.0, pixel);
    if (gustFade > 0.0)
    {
        uint3 gc; float3 gf;
        LatticePoint(q - windDirP * (0.25 * oceanTime.x), (int)round(log2(detailOrigin.w)) - 4, gc, gf);
        const float gn = Noise1(gc + 0x91B3u, gf);
        gustMod = lerp(1.0, lerp(0.38, 1.32, smoothstep(-0.40, 0.40, gn)), gustFade);
    }

    const float lakeActivity = lerp(0.55, 1.15, saturate(windSpeed / 12.0)) * gustMod;
    const float riverActivity = lerp(0.95, 1.65, saturate(flowSpeed / 3.5)) + 0.75 * rapidsMean;
    const float activity = lerp(lakeActivity, riverActivity, riverShare);
    const float2 aniso = lerp(float2(1.25, 0.70), float2(0.85, 1.30), riverShare);

    // Each advected field has zero weight when its coordinates wrap. The squared weights sum to one.
    const float pCoarse = frac(oceanTime.x / 32.0), oCoarse = frac(pCoarse + 0.5);
    const float bCoarse = 0.5 - 0.5 * cos(6.2831853 * pCoarse);
    const float wCA = sin(0.5 * PI * bCoarse), wCB = cos(0.5 * PI * bCoarse);
    const float3 driftCoarse = lerp(windDirP * (0.14 + 0.03 * min(windSpeed, 12.0)), flowT * 0.85, riverShare);
    const float3 qCA = q - driftCoarse * (pCoarse * 32.0), qCB = q - driftCoarse * (oCoarse * 32.0);

    const float pFine = frac(oceanTime.x / 6.0), oFine = frac(pFine + 0.5);
    const float bFine = 0.5 - 0.5 * cos(6.2831853 * pFine);
    const float wFA = sin(0.5 * PI * bFine), wFB = cos(0.5 * PI * bFine);
    const float3 driftFine = lerp(windDirP * (0.28 + 0.06 * min(windSpeed, 12.0)), flowT * 1.15, riverShare);
    const float3 driftCross = 0.906 * driftFine + 0.423 * cross(upP, driftFine);
    const float3 qFA = q - driftFine * (pFine * 6.0), qFB = q - driftFine * (oFine * 6.0);
    const float3 qXA = q - driftCross * (pFine * 6.0), qXB = q - driftCross * (oFine * 6.0);

    static const float baseSlopes[7] = {
        0.015, 0.024, 0.034, 0.042, // 8 m .. 1 m
        0.046, 0.042, 0.034         // 50 cm .. 12.5 cm capillaries
    };
    const float wholeBasePower = 0.008501;
    const float wholePower = activity * activity * wholeBasePower;
    const int first = (int)round(log2(detailOrigin.w)) - 3;

    float2 slopeLocal = 0.0;
    float crestSignal = 0.0;
    float resolvedPower = 0.0, curvaturePower = 0.0;
    [loop] for (int band = 0; band < 7; ++band)
    {
        const float fade = smoothstep(1.0, 3.0, (3.0 - band) - pixel);
        if (fade <= 0.0) break;
        const float amp = fade * activity * baseSlopes[band];
        const int octave = first + band;
        const uint seed = (uint)octave * 0x9E3779B9u + 731u;
        const bool fine = band >= 4;
        const bool crossed = (band == 5);
        const float3 pA = fine ? (crossed ? qXA : qFA) : qCA;
        const float3 pB = fine ? (crossed ? qXB : qFB) : qCB;
        const float wA = fine ? wFA : wCA;
        const float wB = fine ? wFB : wCB;
        float4 g = 0.0;
        if (wA > 1e-4)
        {
            uint3 cell; float3 fracPt;
            LatticePoint(pA, octave, cell, fracPt);
            g += wA * NoiseValueGradient(cell + seed, fracPt);
        }
        if (wB > 1e-4)
        {
            uint3 cell; float3 fracPt;
            LatticePoint(pB, octave, cell, fracPt);
            g += wB * NoiseValueGradient(cell + seed, fracPt);
        }
        slopeLocal += amp * float2(dot(g.xyz, dirP), dot(g.xyz, sideP)) * aniso;
        if (band >= 2) crestSignal += fade * g.w;
        resolvedPower += amp * amp;
        curvaturePower += amp * amp * exp2(2.0 * ((float)band - 3.0)); // (slope change per metre)^2
    }

    const float3 slopeP = slopeLocal.x * dirP + slopeLocal.y * sideP;
    float3 slope = float3(dot(slopeP, faceX.xyz), dot(slopeP, faceY.xyz), dot(slopeP, faceZ.xyz));
    slope -= dot(slope, up) * up;
    const float3 normal = normalize(up - slope);
    const float height = level / 1000.0, muS = dot(up, sun);
    const float3 sunLight = SUN_ILLUMINANCE * SunTransmittance(height, muS, 0.0) * sunShare;
    const float3 direct = sunLight * max(muS, 0.0), sky = SkyIrradiance(height, muS, 0.0);

    const float gradVar = 0.25;
    const float2 baseRough = float2(0.0012, 0.0018) + 0.0004 * min(flowSpeed, 4.0) + 0.006 * rapidsMean;
    const float2 wholeVar = gradVar * wholePower * (aniso * aniso);
    const float2 lostVar  = gradVar * max(wholePower - resolvedPower, 0.0) * (aniso * aniso);

    gReflectionSteps = 3u;
    const WaterReflection reflection = ReflectOnWater(up, normal, -normalize(pos), sun, dirFace,
                                                      baseRough + lostVar, baseRough + wholeVar, height, sunLight);
    gReflectionSteps = 6u;

    const float uplandClarity = smoothstep(50.0, 900.0, level);
    const float waterType = lerp(lerp(0.60, 0.30, uplandClarity), lerp(0.74, 0.40, uplandClarity), riverShare);
    // Moving water winnows fine sediment. Slack margins and lake beds retain a mineral matrix.
    const float cobbleShare = lerp(0.12 + 0.10 * uplandClarity,
                                  0.30 + 0.32 * smoothstep(0.35, 2.2, bankSpeed) + 0.10 * uplandClarity, riverShare);
    const float3 deep = DeepWaterAlbedo(waterType), k = WaterAttenuation(waterType);
    const float surfacePixel2 = max(dot(dqdx, dqdx), dot(dqdy, dqdy));
    const float lensVariance = min(gradVar * resolvedPower, curvaturePower * surfacePixel2) * max(aniso.x * aniso.x, aniso.y * aniso.y);
    const InlandBedHit bed = InlandBedAt(q, dqdx, dqdy, upP, depthStep, depth, PlanetDirection(normalize(pos)),
                                         length(pos), normalize(upP - slopeP), max(lostVar.x, lostVar.y) + lensVariance, k.g);
    const float muSunWater = sqrt(1.0 - AIR_TO_WATER * AIR_TO_WATER * (1.0 - saturate(muS) * saturate(muS)));
    // Separate travel to the bed from travel to the eye. Diffuse skylight averages directions in Snell's window.
    const float3 skyThrough = exp(-k * (bed.path + 1.18 * bed.depth));
    const float3 sunThrough = exp(-k * (bed.path + bed.depth / muSunWater));
    const float visibility = max(skyThrough.g, sunThrough.g);
    const float3 submergedSun = muSunWater * upP + AIR_TO_WATER * (sunP - muS * upP);
    float skyCavity, sunIncidence;
    const float3 bottom = InlandSediment(bed, upP, cobbleShare, visibility, submergedSun, skyCavity, sunIncidence);
    // Trace sunlight back from the same bed point to its entry on the wave surface.
    const float3 sunEntry = bed.position + bed.depth * (upP + (AIR_TO_WATER / muSunWater) * (sunP - muS * upP));
    const float bedPixel = log2(max(max(length(bed.dx), length(bed.dy)), 1e-5));
    const float causticGain = lerp(0.55, 0.30, waterType) * ShallowCausticGain(sunEntry, upP, bedPixel, bed.depth,
                                                                                waterType, driftFine, muS, sunShare, rapidsMean);
    float3 bodySun = direct / PI * lerp(deep, bottom * (sunIncidence * (1.0 + causticGain)), sunThrough);
    float3 body = bodySun + sky / PI * lerp(deep, bottom * skyCavity, skyThrough);

    float rapidsFoam = foamCover;
    [branch] if (foamCover > 0.003 && pixel < 1.5)
    {
        const float4 p4A = WaterBiplanarSample(oceanPores, oceanSampler, 0, qFA, dqdx, dqdy, upP, 4.0);
        const float4 p4B = WaterBiplanarSample(oceanPores, oceanSampler, 0, qFB, dqdx, dqdy, upP, 4.0);
        const float4 p1A = WaterBiplanarSample(oceanPores, oceanSampler, 0, qFA, dqdx, dqdy, upP, 1.0);
        const float4 p1B = WaterBiplanarSample(oceanPores, oceanSampler, 0, qFB, dqdx, dqdy, upP, 1.0);
        const float lace = lerp(0.65 * p4B.x + 0.35 * p1B.y, 0.65 * p4A.x + 0.35 * p1A.y, bFine);
        const float2 meanPores = oceanPores.SampleLevel(oceanSampler, float3(0.5, 0.5, 0), 16).xy;
        const float structure = 1.6 * (lace - dot(meanPores, float2(0.65, 0.35))) + 0.22 * clamp(crestSignal, -1.0, 1.0);
        const float detailFade = 1.0 - smoothstep(0.0, 1.5, pixel);
        rapidsFoam = saturate(foamCover * (1.0 + detailFade * structure));
    }

    body    += float3(0.035, 0.12, 0.085) / PI * (sunLight * 0.08 + sky * 0.38) * foamCover;
    bodySun += float3(0.035, 0.12, 0.085) / PI * (sunLight * 0.08) * foamCover;
    const float3 clear = reflection.radiance + (1.0 - reflection.fresnel) * body;
    const float3 clearSun = reflection.sunRadiance + (1.0 - reflection.fresnel) * bodySun;
    const float3 foamAlbedo = float3(0.84, 0.88, 0.92);
    const float3 foamSunLit = foamAlbedo / PI * (sunLight * max(dot(normal, sun), 0.0) * 0.65);
    const float3 foamLit = foamSunLit + foamAlbedo / PI * (sky * (0.75 + 0.25 * saturate(dot(normal, up))));

    water.radiance = lerp(clear, foamLit, rapidsFoam * 0.92);
    water.sunRadiance = lerp(clearSun, foamSunLit, rapidsFoam * 0.92);
    water.foam = rapidsFoam;
    water.foamFresh = rapidsFoam;
    water.glint = reflection.glint;
    water.moving = sqrt(saturate(resolvedPower / max(wholePower, 1e-8)));
    water.ssrReflectivity = (1.0 - rapidsFoam * 0.92) * reflection.fresnel;
    water.ssrRoughness = sqrt(0.5 * (wholeVar.x + wholeVar.y + baseRough.x + baseRough.y));
    water.ssrSlope = WaterSsrSlope(up, normal, -normalize(pos));
    return water;
}

SeaSurface SeaSurfaceAt(float3 pos,float3 dpdx,float3 dpdy,float3 q,float3 dqdx,float3 dqdy,float pixel,float3 up,float temperature,float height,
    float elevation,float spread,float sunShare,float2 rest,float2 dx,float2 dy,float waveHeight,float2 geology,float bedGrade) {
    SeaSurface sea=(SeaSurface)0;
    float3 view=-normalize(pos),sun=lightDir.xyz;
    float3 axisX=normalize(waveAxisX.xyz-dot(waveAxisX.xyz,up)*up);
    float3 axisY=normalize(waveAxisY.xyz-dot(waveAxisY.xyz,up)*up);
    float2 wind=float2(cos(oceanWind.y),sin(oceanWind.y));
    float2 crossWind=float2(-wind.y,wind.x);
    OceanSurfaceData waterSurface=OceanRead(rest,dx,dy,elevation);
    float3 j=waterSurface.jacobian;float jxx=max(1.0+j.x,0.15),jyy=max(1.0+j.z,0.15);
    float determinant=(1.0+j.x)*(1.0+j.z)-j.y*j.y;
    float safeDet=max(jxx*jyy-j.y*j.y,0.08);
    float3 inverseJ=float3(jyy,-j.y,jxx)/safeDet;
    float2 slope=float2(dot(inverseJ.xy,waterSurface.slope),dot(inverseJ.yz,waterSurface.slope));
    float len=length(slope);slope*=min(1.0,4.0/max(len,1e-6));
    // Unrepresented capillaries retain the wind's measured roughness; the resolved spectrum keeps its own moments.
    float2 cox=CoxMunk(oceanWind.x);
    float alongVar=dot(wind*wind,waterSurface.whole.xy)+2.0*wind.x*wind.y*waterSurface.whole.z;
    float acrossVar=dot(crossWind*crossWind,waterSurface.whole.xy)+2.0*crossWind.x*crossWind.y*waterSurface.whole.z;
    float2 missing=max(cox-float2(alongVar,acrossVar),0.00015);
    float3 capillary=float3(missing.x*wind.x*wind.x+missing.y*wind.y*wind.y,
        missing.x*wind.y*wind.y+missing.y*wind.x*wind.x,(missing.x-missing.y)*wind.x*wind.y);
    float3 covariance=TransformCovariance(waterSurface.lost,inverseJ)+capillary;
    float3 whole=waterSurface.whole+capillary;
    // Once the footprint integrates the waves, the wind belongs to this part of
    // the ocean. Blend slope covariance tensors so opposite directions cannot cancel.
    const float orbit = smoothstep(2.0, 6.0, pixel);
    const float3 acrossX = normalize(cross(up,axisX));
    const float3 orbitAxisY = dot(acrossX,axisY) >= 0.0 ? acrossX : -acrossX;
    float windSpeed = oceanWind.x, currentCooling = 0.0;
    [branch] if (orbit > 0.0)
    {
        const float3 planetUp = PlanetDirection(up);
        const float4 climate = ClimateAt(materialSampler, planetUp, exp2(pixel), 1);
        const float3 along = OceanWindAxis(planetUp, climate.xy);
        const float2 dir = float2(dot(along, PlanetDirection(axisX)), dot(along, PlanetDirection(orbitAxisY)));
        const float speed = OrbitalWindSpeed(climate.xy);
        const float2 variance = OrbitalWaveVariance(climate.xy, exp2(pixel));
        const float3 climatology = float3(dot(variance, dir * dir), dot(variance, dir.yx * dir.yx),
                                           (variance.x - variance.y) * dir.x * dir.y);
        covariance = lerp(covariance, climatology, orbit);
        whole = lerp(whole, climatology, orbit);
        windSpeed = lerp(windSpeed, speed, orbit);
        currentCooling = orbit * climate.w;
    }
    // Diagonalize the unresolved covariance for the common anisotropic reflection function.
    float angle=0.5*atan2(2.0*covariance.z,covariance.x-covariance.y);
    float2 principal=float2(cos(angle),sin(angle));
    float delta=sqrt(0.25*(covariance.x-covariance.y)*(covariance.x-covariance.y)+covariance.z*covariance.z);
    float2 lost=max(float2(0.5*(covariance.x+covariance.y)+delta,0.5*(covariance.x+covariance.y)-delta),1e-5);
    float2 wholePrincipal=float2(dot(principal*principal,whole.xy)+2*principal.x*principal.y*whole.z,
        principal.y*principal.y*whole.x+principal.x*principal.x*whole.y-2*principal.x*principal.y*whole.z);
    wholePrincipal=max(wholePrincipal,lost);
    float3 normal=normalize(up-slope.x*axisX-slope.y*axisY);
    float3 principalAxis=normalize(principal.x*axisX+principal.y*lerp(axisY,orbitAxisY,orbit));
    float muS=dot(up,sun);
    float3 sunLight=SUN_ILLUMINANCE*SunTransmittance(height,muS,0.0)*sunShare;
    float3 skyIrradiance=SkyIrradiance(height,muS,0.0);
    float3 irradiance=sunLight*max(muS,0.0)+skyIrradiance;
    WaterReflection reflection=ReflectOnWater(up,normal,view,sun,principalAxis,lost,wholePrincipal,height,sunLight);
    sea.glint=reflection.glint;
    const float shelf = SpreadStep(-200.0,-50.0,elevation,spread);
    const float productive = max(1.0 - smoothstep(6.0,20.0,temperature), smoothstep(0.5,3.5,currentCooling));
    float type = productive * (0.6 + 0.4 * shelf);
    float2 sedimentMix = 0.0;
    float coarse = -1.0;
    const float3 seaLevelPoint = q - PlanetDirection(up) * waveHeight;
    float3 bedTint = 1.0;
    // Carry the mobile sediment under the swash, fading into the offshore bottom within 15 m of depth.
    [branch] if (((uint)taa.z & BEACH_MATERIAL_FLAG) != 0u && elevation > -15.0) {
        const float localExposure = Fbm3(q, log2(8000.0), 0.0, pixel, 0.62, 23u).y;
        sedimentMix = BeachSedimentMix(geology.x, geology.y, localExposure, 1.0, bedGrade)
                    * smoothstep(-15.0, -3.0, elevation);
        const float3 sandMean = float3(0.50, 0.42, 0.30);
        float3 pebbleMean = 1.0;
        [branch] if (((uint)detailAnchor.w & SHINGLE_SORTING_FLAG) != 0u && sedimentMix.y > 0.001) {
            coarse = ShingleCoarseShare(seaLevelPoint, min(0.0, elevation), 0.0, 0.65, pixel);
            pebbleMean = lerp(ShingleMatrixFactor(sandMean), 1.0, coarse) * ShingleGravelTone(seaLevelPoint, pixel, coarse);
        }
        bedTint = BeachSedimentColor(sandMean, sedimentMix, 1.0, pebbleMean) / sandMean;
    }
    float3 bedVisibility;
    float3 waterAlbedo = WaterAlbedoEx(elevation, spread, type, 0.54 * float3(0.30, 0.25, 0.18) * bedTint, bedVisibility);
    float3 body = waterAlbedo / PI * irradiance;
    float3 bodySun = waterAlbedo / PI * (sunLight * max(muS, 0.0));
    [branch] if (elevation > -3.5 && pixel < 0.5)
    {
        const float3 upP = PlanetDirection(up), sunP = PlanetDirection(sun);
        const float3 driftP = PlanetDirection(wind.x * axisX + wind.y * axisY) * 0.35;
        float3 bottomAlbedo; float causticGain;
        const float cobbleShare = lerp(0.12, 1.0, sedimentMix.y);
        const float sortedShare = coarse >= 0.0 ? sedimentMix.y / cobbleShare : 0.0;
        ShallowBedAndCaustics(q, dqdx, dqdy, upP, pixel, max(-elevation, 0.0), cobbleShare, sortedShare, coarse,
                              seaLevelPoint + upP * min(elevation, 0.0), type,
                              driftP, sunP, muS, sunShare, 0.0, bottomAlbedo, causticGain);
        float3 bottomSeen;
        bottomAlbedo *= bedTint;
        waterAlbedo = WaterAlbedoEx(elevation, spread, type, bottomAlbedo, bottomSeen);
        const float3 directSea = sunLight * max(muS, 0.0) * (1.0 + causticGain * (bottomSeen / max(waterAlbedo, 1e-4) * bottomAlbedo));
        body = waterAlbedo / PI * (skyIrradiance + max(directSea, 0.0));
        bodySun = waterAlbedo / PI * max(directSea, 0.0);
    }
    float crest=saturate((waveHeight-0.05)/0.9),toSun=max(dot(sun,-view),0.0);
    float thin=pow(saturate(0.5-0.5*dot(sun,normal)),3.0);
    float transmission=2.0*crest*crest*pow(toSun,4.0)*thin*exp(-length(pos)/600.0);
    body+=float3(0.035,0.12,0.085)/PI*sunLight*transmission;
    bodySun+=float3(0.035,0.12,0.085)/PI*sunLight*transmission;

    const float footprint = exp2(pixel);
    const float farShare = smoothstep(0.5, 2.0, footprint);
    float surf = CoastalFoam(waterSurface, elevation, spread), broken = 0.0;
#ifdef SURF_ZONE
    // The surf's own breakers, where it runs.
    broken = SurfWindow(rest);
    [branch] if (broken > 0.0) surf = lerp(surf, SurfSmooth(rest).z, broken);
#endif
    float foam = 0.0, freshK = 0.0, surfFine = surf;
    float3 nearby = 0.0, nearbySun = 0.0;
    [branch] if (farShare < 1.0)
    {
        float cheb=max(abs(rest.x),abs(rest.y));
        float w0=1.0-smoothstep(0.3*oceanFoamOrigin[0].w,0.45*oceanFoamOrigin[0].w,cheb);
        float w1=1.0-smoothstep(0.3*oceanFoamOrigin[1].w,0.45*oceanFoamOrigin[1].w,cheb);
        float4 stored=lerp(OceanStoredFoam(rest,dx,dy,1),OceanStoredFoam(rest,dx,dy,0),w0)*w1;
        float fresh=saturate((oceanFoamParams.x-determinant)*oceanFoamParams.y);
        float cover=clamp((max(stored.x,fresh*(1.0-w1*0.7))+0.6*stored.y)*oceanRender.y,0.0,1.5);
        float2 wd=float2(dot(rest,wind),dot(rest,crossWind));
        float2 sdx=float2(dot(dx,wind),dot(dx,crossWind))*OCEAN_STREAK;
        float2 sdy=float2(dot(dy,wind),dot(dy,crossWind))*OCEAN_STREAK;
        // The rows wander and break: straight and unbroken, they drew a comb. Whole multiples keep the origin's wrap unseen.
        float2 row=wd*OCEAN_STREAK+oceanStreakOrigin.xy;
        const float2 wander=oceanPores.SampleGrad(oceanSampler,float3(row*float2(5,1),0),sdx*float2(5,1),sdy*float2(5,1)).xw-0.5;
        const float2 bend=oceanPores.SampleGrad(oceanSampler,float3(row.yx*float2(3,16),0),sdx.yx*float2(3,16),sdy.yx*float2(3,16)).xw-0.5;
        row.y+=0.16*wander.x+0.07*bend.x;
        float streak=oceanPores.SampleGrad(oceanSampler,float3(row,0),sdx,sdy).w+0.35*wander.y+0.25*bend.y;
        freshK=saturate(stored.y*2.0+fresh);
        cover*=lerp(lerp(0.2,1.4,smoothstep(0.2,0.8,streak)),1.0,freshK);
        float a=oceanPores.SampleGrad(oceanSampler,float3(rest*0.23+oceanPoreOrigin.xy,0),dx*0.23,dy*0.23).x;
        float b=oceanPores.SampleGrad(oceanSampler,float3(rest*0.71+oceanPoreOrigin.zw,0),dx*0.71,dy*0.71).y;
        float pat=0.78*a+0.22*b;
        float aa=0.03+0.12*saturate(footprint/0.5);
        float soft=0.04+0.14*(1.0-saturate(cover));
        float fm=smoothstep(1.0-cover-aa-soft,1.0-cover+aa+soft,pat);
        foam=saturate(fm*smoothstep(0.0,0.5,cover))*(0.68+0.32*smoothstep(0.3,0.9,cover));
        foam=max(foam,smoothstep(0.35,0.9,stored.y)*smoothstep(0.25,0.6,pat+0.25)*0.95);
        foam*=smoothstep(0.0,3.0,max(-elevation,0.0));
        float surfFineTex = b, tumble = 1.0;
        [branch] if (surf > 0.002 && footprint < 1.2)
        {
            const float d = max(-elevation, 0.0);
            const float shoreWarp = (oceanPores.SampleGrad(oceanSampler, float3(rest * 0.045 + oceanPoreOrigin.xy * 0.2, 0),
                                                           dx * 0.045, dy * 0.045).z - 0.5) * 1.4
                                  + waterSurface.incidentHeight * 0.65;
            const float shoalPhase = 3.2 * sqrt(d + 0.08) + shoreWarp + oceanTime.x * 0.42;
            const float saw1 = frac(shoalPhase), saw2 = frac(shoalPhase * 1.85 + 0.37);
            const float line1 = smoothstep(0.0, 0.14, saw1) * (1.0 - smoothstep(0.16, 0.68, saw1));
            const float line2 = smoothstep(0.0, 0.18, saw2) * (1.0 - smoothstep(0.20, 0.62, saw2));
            const float waveBands = 0.65 * line1 + 0.35 * line2;
            const float swashEdge = 1.0 - smoothstep(0.03, 0.22, d);
            const float bandMod = lerp(0.18 + 0.95 * waveBands, 0.85, 0.45 * swashEdge);
            const float surfDrive = min(surf * bandMod, 0.80);

            const float c = oceanPores.SampleGrad(oceanSampler, float3(rest * 1.9 + oceanPoreOrigin.zw * 1.7, 0),
                                                  dx * 1.9, dy * 1.9).y;
            const float laceCoarse = saturate((a - 0.12) / 0.78);
            const float laceMed    = saturate((b - 0.42) / 0.54);
            const float laceFine   = saturate((c - 0.42) / 0.54);
            const float surfWeb    = saturate(0.50 * laceCoarse + 0.30 * laceMed + 0.20 * laceFine);

            const float surfAA = 0.025 + 0.14 * saturate(footprint / 0.40);
            const float surfSoft = 0.03 + 0.09 * (1.0 - surfDrive);
            const float surfLace = smoothstep(1.0 - surfDrive - surfAA - surfSoft,
                                              1.0 - surfDrive + surfAA + surfSoft, surfWeb);
            const float surfCore = smoothstep(0.55, 0.92, surfDrive) * (0.65 + 0.35 * laceFine);
            const float surfNear = max(surfLace * (0.72 + 0.28 * laceMed), surfCore) * smoothstep(0.0, 0.06, surf);
            const float detailFade = 1.0 - smoothstep(0.25, 1.20, footprint);
            surfFine = lerp(surf, saturate(surfNear), detailFade);
            surfFineTex = lerp(b, 0.55 * b + 0.45 * c, detailFade);
        }
#ifdef SURF_ZONE
        [branch] if (broken > 0.0 && surf > 0.002)
        {
            float lumps;
            // A pixel spans most along its slant: on a grazed sheet or one that stands up, its width alone drew dots.
            const float slant = max(footprint, 0.6 * max(length(dx), length(dy)));
            const float lace = SurfLace(rest, saturate(surf), slant, oceanTime.x, lumps);
            surfFine = lerp(surfFine, lace, broken);
            tumble = lerp(1.0, lumps, broken);
        }
#endif
        foam = 1.0 - (1.0 - foam) * (1.0 - surfFine);
        float3 foamAlbedo=float3(0.82,0.87,0.92)*(0.76+0.32*surfFineTex)*tumble;
        float3 foamLight=foamAlbedo/PI*(sunLight*max(dot(normal,sun),0.0)*0.5
            +skyIrradiance*(0.75+0.25*saturate(dot(normal,up))));
        const float aerated = saturate(cover + surf * 0.85);
        body+=float3(0.035,0.12,0.085)/PI*(sunLight*0.05+skyIrradiance*0.35)*aerated;
        bodySun+=float3(0.035,0.12,0.085)/PI*(sunLight*0.05)*aerated;
        float3 clearNear=(reflection.radiance+(1.0-reflection.fresnel)*body);
        nearby=lerp(clearNear,foamLight,foam*0.95);
        float3 clearNearSun=reflection.sunRadiance+(1.0-reflection.fresnel)*bodySun;
        float3 foamSun=foamAlbedo/PI*(sunLight*max(dot(normal,sun),0.0)*0.5);
        nearbySun=lerp(clearNearSun,foamSun,foam*0.95);
    }
    float3 clear=(reflection.radiance+(1.0-reflection.fresnel)*body);
    float3 clearSun=reflection.sunRadiance+(1.0-reflection.fresnel)*bodySun;
    // The spike's far field uses the same wind and the unresolved whitecap coverage.
    float mean=1.0-(1.0-Whitecaps(windSpeed))*(1.0-surf);
    float3 statistical=(1.0-mean)*clear+mean*FOAM_ALBEDO/PI*irradiance;
    float3 statisticalSun=(1.0-mean)*clearSun+mean*FOAM_ALBEDO/PI*(sunLight*max(muS,0.0));
    sea.radiance=lerp(nearby,statistical,farShare);
    sea.sunRadiance=lerp(nearbySun,statisticalSun,farShare);
    sea.foam=lerp(foam,mean,farShare);
    sea.foamFresh=lerp(max(foam*freshK,surfFine),surf,farShare);sea.foamOld=sea.foam-sea.foamFresh;
    sea.crest=saturate(1.0-determinant);
    float3 pole=float3(faceX.y,faceY.y,faceZ.y),east=cross(up,pole);
    east=dot(east,east)>1e-12?normalize(east):axisX;
    float3 north=normalize(cross(east,up));
    float3 windWorld=normalize(wind.x*axisX+wind.y*axisY);
    sea.wind=float2(oceanWind.x,atan2(dot(windWorld,north),dot(windWorld,east)));
    sea.moving=saturate(1.0-(waterSurface.lost.x+waterSurface.lost.y)/max(waterSurface.whole.x+waterSurface.whole.y,1e-6));
    const float effectiveFoam = lerp(foam * 0.95, mean, farShare);
    sea.ssrReflectivity = (1.0 - effectiveFoam) * reflection.fresnel;
    sea.ssrRoughness = sqrt(0.5 * (wholePrincipal.x + wholePrincipal.y));
    sea.ssrSlope = WaterSsrSlope(up, normal, view);
    return sea;
}
#endif
