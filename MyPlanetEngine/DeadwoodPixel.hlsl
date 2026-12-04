// DeadwoodPixel.hlsl - procedural forest floor fallen nurse logs, hollow stumps, branches and driftwood.
// Multi-scale domain-warped fissured bark, concentric splintered heartwood, deep interior decay,
// and crevice-hugging multi-octave velvety woodland moss (zero extra textures).
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "SurfaceLighting.hlsli"
#include "Materials.hlsli"
#include "BarkDetail.hlsli"
#include "Objects.hlsli"
#include "CanopyLighting.hlsli"
#include "Mesh.hlsli"
#include "FoliageShadow.hlsli"
#include "Moss.hlsli"

StructuredBuffer<FaceVertex> objectGround : register(t4);

float3 GradNoise3(float3 p, uint seed)
{
    const float3 cell = floor(p);
    return Noise3(uint3(int3(cell)) + seed, p - cell);
}

float GradNoise1(float3 p, uint seed)
{
    const float3 cell = floor(p);
    return Noise1(uint3(int3(cell)) + seed, p - cell);
}

float4 PSMain(ObjectPixel input, out float4 sunOut : SV_TARGET1) : SV_TARGET0
{
    sunOut = 0.0;
    if (taa.y > 24.5)
        return float4((taa.y > 25.5 ? saturate(length(input.pos) / 4000.0) : 0.0).xxx, 1e-3);
    if (taa.y > 0.5)
        return float4(1.0, 1.0, 1.0, 1e-3);

    const float3 up = normalize(input.up), sun = lightDir.xyz, view = normalize(-input.pos);
    const float3 axisZ = cross(input.axisX, input.axisY);
    const float3 dpdx = ddx(input.pos), dpdy = ddy(input.pos);
    const float3 dx = ddx(input.local), dy = ddy(input.local);
    const float footprint = max(length(dx), length(dy));

    // Elongate bark ridges along the trunk axis (input.local.x for fallen logs/branches, input.local.y for stumps).
    const bool upright = input.variant == 3u || input.variant == 4u;
    const float3 barkCoord = upright ? input.local : input.local.yxz;
    const float3 baseNorm = normalize(input.normal);
    const float upDot = dot(baseNorm, up);

    // Material tags from BuildDeadwood: bark (<= 1.5), splintered heartwood (~2.0), dark rotted hollow (>= 2.5 or <= 0.35).
    const float isHeartwood = smoothstep(1.65, 1.95, input.shade);
    const float isHollow = max(smoothstep(2.30, 2.75, input.shade), 1.0 - smoothstep(0.28, 0.45, input.shade));
    const float isForestLog = smoothstep(0.02, 0.18, input.moss);

    // --- 1. Multi-scale domain-warped fissured oak/conifer bark (band-limited, zero tiling/shimmer) ---
    const float3 warpNoise = GradNoise3(barkCoord * float3(4.2, 1.35, 4.2), 0x13A7u);
    const float3 warpedBark = barkCoord + float3(0.052 * warpNoise.x, 0.036 * warpNoise.y, 0.052 * warpNoise.z);

    // Macro anastomosing bark plates & deep V-shaped fissures (~8-10 cm across, ~45 cm along trunk).
    const float wMacro = 1.0 - smoothstep(0.26, 0.72, footprint * 11.5);
    const float3 nMacro = GradNoise3(warpedBark * float3(11.5, 2.1, 11.5), 0x29F1u);
    const float crackMacro = pow(saturate(1.0 - abs(nMacro.x) * 1.18), 3.0) * wMacro;
    const float ridgeMacro = 1.0 - crackMacro;

    // Secondary bark scale splits & transverse plate cross-cracks (~3.5 cm across).
    const float wMid = 1.0 - smoothstep(0.26, 0.70, footprint * 27.0);
    const float3 nMid = GradNoise3(warpedBark * float3(27.0, 7.8, 27.0), 0x4C3Bu);
    const float crackMid = pow(saturate(1.0 - abs(nMid.x) * 1.12), 2.5) * wMid;
    const float crossCrack = pow(saturate(1.0 - abs(nMid.y) * 1.35), 3.2) * smoothstep(0.25, 0.72, ridgeMacro) * wMid;

    // Subtle sloughed / peeling outer bark patches on damp decaying forest logs (~10-14% coverage).
    const float peelField = warpNoise.y + 0.34 * nMacro.y + 0.16 * nMid.z;
    const float peelMask = smoothstep(0.46, 0.56, peelField) * isForestLog * wMacro;

    // Fine millimetre bark grain from BarkDetail.hlsli.
    const float2 barkMicro = BarkBands(barkCoord, footprint);

    const float fissure = saturate(crackMacro * 0.88 + crackMid * 0.44 + crossCrack * 0.26) * (1.0 - 0.78 * peelMask);
    const float barkHeight = (0.024 * ridgeMacro * wMacro * (1.0 - 0.65 * peelMask))
                           - (0.0085 * crackMid * (1.0 - 0.60 * peelMask))
                           - (0.0036 * crossCrack)
                           - (0.0090 * peelMask)
                           + barkMicro.x * 1.65;

    // --- 2. Concentric splintered end-grain heartwood & radial wood-checking cracks ---
    // input.localNormal carries pith-centered metric coordinates (m) from DeadwoodVertex/ObjectVertex.
    const float3 pCenter = input.localNormal;
    const float2 pith2 = upright ? pCenter.xz : pCenter.yz;
    const float rPith = length(pith2);
    const float2 dirPith = rPith > 1e-5 ? (pith2 / rPith) : float2(1.0, 0.0);
    const float ringFade = 1.0 - smoothstep(0.004, 0.018, footprint);
    const float rWarped = rPith + 0.007 * warpNoise.x + 0.003 * nMacro.z;
    const float ringWave = 0.5 + 0.5 * sin(rWarped * 360.0 + 1.3 * nMacro.z);
    const float latewood = pow(ringWave, 3.0) * ringFade;

    const float checkFade = 1.0 - smoothstep(0.008, 0.036, footprint);
    const float rayNoise = GradNoise1(float3(dirPith * 4.5, rPith * 10.0 + pCenter.x * 3.0), 0x71E3u);
    const float checkCrack = pow(saturate(1.0 - abs(rayNoise) * 1.45), 4.0) * checkFade;
    const float woodFiber = GradNoise1(barkCoord * float3(58.0, 5.5, 58.0), 0x5B19u) * (1.0 - smoothstep(0.25, 0.65, footprint * 58.0));
    const float heartHeight = -0.0065 * checkCrack - 0.0014 * latewood + 0.0018 * woodFiber + 0.55 * barkMicro.x;

    // Unconditional height derivatives before any branching for crisp, artifact-free surface normals.
    const float surfaceHeight = lerp(barkHeight, heartHeight, isHeartwood) * (1.0 - isHollow);
    const float2 surfGrad = float2(ddx(surfaceHeight), ddy(surfaceHeight));
    const float3 woodNormal = BarkSurfaceNormal(baseNorm, dpdx, dpdy, surfGrad);

    // --- 3. Multi-octave crevice-hugging velvety woodland moss (ZERO single-octave polka dots!) ---
    const float topRidge = smoothstep(0.16, 0.78, upDot);
    const float dampBase = (1.0 - smoothstep(0.02, 0.34, input.rise)) * smoothstep(-0.22, 0.32, upDot);
    const float mossMask = (1.0 - isHeartwood) * (1.0 - isHollow);
    const float mossHabitat = input.moss * MossShelter(input.canopy) * max(topRidge * 1.12, 0.58 * dampBase) * mossMask;
    const float mossFade = 1.0 - smoothstep(0.06, 0.22, footprint);

    float mossWeight = 0.0;
    float3 mossAlbedo = float3(0.055, 0.082, 0.020);
    float3 mossSlope = 0.0;
    if (mossHabitat * mossFade > 0.002)
    {
        // 3 octaves (2.6, 7.8, 22.0 cycles/m) + bark-fissure bias: moss creeps along deep grooves then blankets top crests.
        const float3 m1 = GradNoise3(barkCoord * float3(2.8, 1.7, 2.8), 0x68CDu);
        const float w2 = 1.0 - smoothstep(0.26, 0.66, footprint * 7.8);
        const float3 m2 = w2 > 0.0 ? GradNoise3(input.local * 7.8, 0x3A91u) * w2 : 0.0;
        const float w3 = 1.0 - smoothstep(0.26, 0.64, footprint * 22.0);
        const float m3 = w3 > 0.0 ? GradNoise1(input.local * 22.0, 0x5E2Bu) * w3 : 0.0;

        const float mossSignal = 0.54 * m1.x + 0.30 * m2.x + 0.16 * m3
                               + 0.28 * fissure + 0.18 * dampBase + 0.44 * (mossHabitat - 0.52);
        mossWeight = saturate(mossHabitat * 1.45) * mossFade * smoothstep(0.02, 0.21, mossSignal);

        if (mossWeight > 0.002)
        {
            const float fineW = 1.0 - smoothstep(0.22, 0.52, footprint * 54.0);
            float mossFine = 0.0;
            if (fineW > 0.0)
            {
                const float3 grainP = input.local * 54.0;
                const float3 gCell = floor(grainP);
                const float4 vg = NoiseValueGradient(uint3(int3(gCell)) + 0x257Fu, grainP - gCell);
                mossFine = vg.w * fineW;
                mossSlope = 0.34 * fineW * vg.xyz;
            }
            // Authentic deep forest-olive woodland moss matching GroundMoss & mossy forest floor (never neon lime).
            const float tone = saturate(0.46 + 0.38 * m1.y + 0.24 * m2.y + 0.26 * mossFine);
            const float3 deepMoss = float3(0.030, 0.050, 0.013);
            const float3 midMoss  = float3(0.062, 0.092, 0.022);
            const float3 tipMoss  = float3(0.098, 0.126, 0.029);
            mossAlbedo = tone < 0.55 ? lerp(deepMoss, midMoss, tone / 0.55)
                                     : lerp(midMoss, tipMoss, (tone - 0.55) / 0.45);
            // Deeper plush shadow where moss nests inside bark furrows.
            mossAlbedo *= lerp(0.76, 1.08, saturate(0.45 + 0.55 * ridgeMacro));
        }
    }

    // Thick velvet moss cushions soften sharp underlying bark edges while adding plush micro-tuft normal detail.
    const float3 mossFace = mossSlope.x * input.axisX + mossSlope.y * input.axisY + mossSlope.z * axisZ;
    const float3 cushionBase = normalize(lerp(woodNormal, baseNorm, 0.58 * mossWeight));
    const float3 normal = normalize(cushionBase - mossWeight * (mossFace - dot(mossFace, cushionBase) * cushionBase));

    // --- 4. Rich bark, splintered heartwood & dark rotted hollow albedos ---
    const float plateHighlight = saturate(ridgeMacro) * (1.0 - 0.45 * crackMid);
    const float weatherPatina = smoothstep(0.10, 0.72, upDot) * saturate(0.5 + 0.5 * warpNoise.z) * plateHighlight;
    const float3 baseBark = input.albedo * lerp(1.0, 0.34, fissure)
                          * saturate(0.95 + 0.36 * plateHighlight + 1.35 * barkMicro.y);
    // Subtle sun/rain-weathered warm taupe-grey bark ridge crests & sparse pale-sage lichen flecks on damp logs.
    const float3 weatheredCrest = baseBark * float3(1.16, 1.18, 1.14) + float3(0.010, 0.009, 0.007) * weatherPatina;
    float3 barkAlbedo = lerp(baseBark, weatheredCrest, 0.55 * weatherPatina);
    const float lichenMask = smoothstep(0.42, 0.68, nMacro.z + 0.35 * nMid.z) * plateHighlight * smoothstep(0.05, 0.65, upDot) * isForestLog * wMid;
    barkAlbedo = lerp(barkAlbedo, float3(0.115, 0.128, 0.095), 0.22 * lichenMask);

    // Warmer chestnut-umber inner cambium/sapwood exposed where outer bark has sloughed off.
    const float3 innerWood = float3(0.082, 0.044, 0.020) * saturate(0.84 + 0.32 * woodFiber + 0.85 * barkMicro.y);
    barkAlbedo = lerp(barkAlbedo, innerWood, peelMask);

    // Crisp splintered golden-tan/ochre heartwood with concentric annual rings, radial drying checks & weathered rim.
    const float3 heartEarly = lerp(float3(0.245, 0.168, 0.090), float3(0.225, 0.195, 0.150), (1.0 - isForestLog) * 0.65);
    const float3 heartLate  = float3(0.135, 0.084, 0.042);
    const float3 heartCrack = float3(0.052, 0.032, 0.016);
    float3 heartAlbedo = lerp(heartEarly, heartLate, saturate(0.62 * latewood + 0.30 * saturate(0.45 - woodFiber)));
    const float pithDark = 1.0 - smoothstep(0.0, 0.05, rPith);
    heartAlbedo = lerp(heartAlbedo, heartCrack, saturate(checkCrack * 0.80 + 0.38 * pithDark));
    heartAlbedo *= saturate(0.92 + 0.24 * nMacro.y + 0.75 * barkMicro.y);

    // Deep damp charcoal-humus interior decay inside hollow stumps & rotted log cores.
    const float3 hollowAlbedo = float3(0.022, 0.015, 0.010) * saturate(0.76 + 0.48 * (0.5 + 0.5 * nMacro.y));

    float3 woodAlbedo = lerp(barkAlbedo, heartAlbedo, isHeartwood);
    woodAlbedo = lerp(woodAlbedo, hollowAlbedo, isHollow);
    float3 albedo = saturate(lerp(woodAlbedo, mossAlbedo, mossWeight));

    // Damp soil-wicking darkening right where the fallen trunk sits embedded in forest duff.
    const float soilWick = lerp(0.82, 1.0, smoothstep(-0.02, 0.16, input.rise));
    albedo *= lerp(1.0, soilWick, 1.0 - 0.5 * mossWeight);

    // --- 5. Ground contact AO, fissure cavity AO & matte physical woodland lighting (zero plastic glare) ---
    const float h = max(input.elevation, 0.0) / 1000.0, muS = dot(up, sun), haze = RegionalGround(PlanetDirection(up));
    const float barkFissure = fissure * (1.0 - isHeartwood) * (1.0 - 0.80 * mossWeight);
    const float groundAO = lerp(0.46, 1.0, smoothstep(-0.02, 0.30, input.rise));
    const float undersideAO = lerp(0.68, 1.0, smoothstep(-0.52, 0.15, upDot));
    const float cavityAO = lerp(1.0, 0.58, barkFissure);
    const float foot = groundAO * undersideAO * cavityAO * lerp(1.0, 0.28, isHollow);

    float skyVis = 1.0;
    uint4 groundIds; float2 groundWeights;
    if (up.z > 0.05 && MeshCell(up.xy * (faceParams.y / up.z), groundIds, groundWeights))
        skyVis = clamp(Bilinear(float4(objectGround[groundIds.x].skyVis, objectGround[groundIds.y].skyVis,
                                       objectGround[groundIds.z].skyVis, objectGround[groundIds.w].skyVis), groundWeights), 0.25, 1.0);
    const CanopyTransport transport = CanopyLight(input.canopy, 0.0, muS);
    const float2 fShadow = SampleFoliageShadow(input.pos, normal, sun, false);
    const float directVis = ComposeCanopyDirect(transport.direct, fShadow.x, fShadow.y, 1.0);
    const float3 sunTrans = SunTransmittance(h, muS, haze);
    const float3 beam = SUN_ILLUMINANCE * sunTrans;
    const float3 canopyBounce = beam * transport.sunScatter * float3(0.45, 0.65, 0.32);
    const float3 sky = SkyIrradiance(h, muS, haze) * ForestSkyTransmission(transport);

    const float nl = saturate(dot(normal, sun)), nv = max(dot(normal, view), 1e-3), lv = dot(sun, view);
    const float3 halfVec = normalize(view + sun);
    const float nh = saturate(dot(normal, halfVec)), vh = saturate(dot(view, halfVec));
    // Matte natural wood & plush moss roughness (0.88..0.96): eliminates plastic cylinder sky-specular glare.
    const float barkRough = lerp(0.90, 0.96, fissure);
    const float woodRough = lerp(lerp(lerp(barkRough, 0.87, isHeartwood), 0.97, isHollow), 0.95, mossWeight);
    const float3 dndx = ddx(normal), dndy = ddy(normal);
    const float alpha = FilterTerrainAlpha(woodRough, min(max(dot(dndx, dndx), dot(dndy, dndy)), 1.0), 0.0);
    const float f0 = lerp(lerp(0.022, 0.026, isHeartwood), 0.015, mossWeight);
    const float fDir = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);
    const float fSky = f0 + (max(1.0 - sqrt(alpha), f0) - f0) * pow(1.0 - nv, 5.0);
    const float roughDiff = RoughDiffuseFactor(nl, nv, lv, woodRough);

    const float3 skyDir = DirectionalSkyIrradiance(sky, sunTrans, normal, up, sun, muS, skyVis);
    const TerrainBounce tBounce = TerrainBounceIrradiance(GROUND_ALBEDO.xxx, beam * transport.direct, sky,
                                                          normal, up, sun, muS, skyVis, 1.0);
    const float skyHemi = SkyHemisphere(dot(normal, up));
    float3 refl = reflect(-view, normal);
    refl = normalize(refl + max(0.02 - dot(refl, up), 0.0) * up);
    const float specMask = (1.0 - 0.55 * mossWeight) * (1.0 - 0.70 * isHollow);
    const float3 skySpec = DirectionalSkyRadiance(sky, sunTrans, refl, up, sun, muS) * (fSky * skyVis * foot * specMask);
    const float3 sunSpec = beam * directVis * min(TerrainGGX(nl, nv, nh, vh, alpha, f0), 6.0) * (cavityAO * specMask);

    const float3 sunRad = (albedo / PI) * (beam * directVis * (nl * roughDiff * (1.0 - fDir) * lerp(1.0, 0.55, barkFissure))
                                         + (canopyBounce * skyHemi + tBounce.sun) * foot) + sunSpec;
    const float3 skyRad = (albedo / PI) * ((skyDir * (1.0 - fSky) + tBounce.sky) * foot) + skySpec;
    sunOut = float4(sunRad, 0.0);
    return float4(sunRad + skyRad, length(input.pos) / 1000.0);
}
