// OutcropPixel.hlsl - world-space planetary rock shading for 3D geological formations (OUTCROPS, Stage C v2.0).
// Uses smooth 2,562-vertex sculpted normals (zero low-poly flat faceting), shares PixelShader.hlsl's exact
// RockSurface scans, StrataColumn sin-warp, FACE_BANDS, roughness, cavity and bounce GI, and samples the
// underlying terrain mesh (objectGround + fineNormals) per pixel to weld normals and surface cover seamlessly
// across the terrain-rock contact zone.
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "SurfaceLighting.hlsli"
#include "Materials.hlsli"
#include "Shadows.hlsli"
#include "Objects.hlsli"
#include "CanopyLighting.hlsli"
#include "Mesh.hlsli"
#include "FoliageShadow.hlsli"
#include "Moss.hlsli"

StructuredBuffer<FaceVertex> objectGround       : register(t4);
StructuredBuffer<FineSample> outcropFineNormals : register(t7);

// Exact underlying rendered terrain height, normal, skyVis and sun horizon right under/behind this pixel.
bool SampleTerrainContact(float3 pixDir, out float terrainElev, out float3 terrainNorm, out float skyVis, out float horizon)
{
    terrainElev = 0.0;
    terrainNorm = pixDir;
    skyVis = 1.0;
    horizon = -1.5707964;
    if (pixDir.z <= 0.05)
        return false;
    const float2 pixXY = pixDir.xy * (faceParams.y / pixDir.z);
    uint4 ids;
    float2 t;
    if (!MeshCell(pixXY, ids, t))
        return false;
    const FaceVertex va = objectGround[ids.x], vb = objectGround[ids.y], vc = objectGround[ids.z], vd = objectGround[ids.w];
    if ((asuint(va.pos.x) & 0x7fffffffu) > 0x7f800000u || (asuint(vb.pos.x) & 0x7fffffffu) > 0x7f800000u
        || (asuint(vc.pos.x) & 0x7fffffffu) > 0x7f800000u || (asuint(vd.pos.x) & 0x7fffffffu) > 0x7f800000u)
        return false;

    terrainElev = Bilinear(float4(va.elevation, vb.elevation, vc.elevation, vd.elevation), t);
    skyVis = clamp(Bilinear(float4(va.skyVis, vb.skyVis, vc.skyVis, vd.skyVis), t), 0.25, 1.0);
    horizon = Bilinear(float4(va.horizon, vb.horizon, vc.horizon, vd.horizon), t);

    const float3 du = lerp(vb.pos - va.pos, vd.pos - vc.pos, t.y);
    const float3 dv = lerp(vc.pos - va.pos, vd.pos - vb.pos, t.x);
    const float3 cn = cross(du, dv);
    const float cLen2 = dot(cn, cn);
    float3 mNorm = cLen2 > 1e-16 ? cn * rsqrt(cLen2) : pixDir;
    if (dot(mNorm, pixDir) < 0.0)
        mNorm = -mNorm;
    terrainNorm = mNorm;

    // Refine with the fine normal grid where active (exact parity with PixelShader.hlsl).
    if (ringParams.z > 0.0)
    {
        const float2 local = pixXY - MeshOffset();
        const float share = FineGridShare(local);
        if (share > 0.001)
        {
            const int fineCells = (int)(faceParams.w * ringParams.w);
            const float2 f = FineGridIndex(local);
            const int2 c = clamp((int2)floor(f), 0, fineCells - 1);
            const float2 ft = saturate(f - c);
            const uint i = (uint)c.y * (uint)(fineCells + 1) + (uint)c.x;
            const float4 fa = outcropFineNormals[i].terrain;
            const float4 fb = outcropFineNormals[i + 1].terrain;
            const float4 fd = outcropFineNormals[i + (uint)(fineCells + 1)].terrain;
            const float4 fe = outcropFineNormals[i + (uint)(fineCells + 2)].terrain;
            if (dot(fa.xyz, fa.xyz) * dot(fb.xyz, fb.xyz) * dot(fd.xyz, fd.xyz) * dot(fe.xyz, fe.xyz) > 0.0)
            {
                const float fineElev = Bilinear(float4(fa.w, fb.w, fd.w, fe.w), ft);
                const float3 fnRaw = lerp(lerp(fa.xyz, fb.xyz, ft.x), lerp(fd.xyz, fe.xyz, ft.x), ft.y);
                const float fnLen2 = dot(fnRaw, fnRaw);
                const float3 fineNorm = fnLen2 > 1e-12 ? fnRaw * rsqrt(fnLen2) : mNorm;
                terrainElev = lerp(terrainElev, fineElev, share);
                terrainNorm = normalize(lerp(terrainNorm, fineNorm, share));
            }
        }
    }
    return true;
}

float4 PSMain(OutcropPixel input, out float4 sunOut : SV_TARGET1) : SV_TARGET0
{
    sunOut = 0.0;
    if (taa.y > 24.5)
        return float4((taa.y > 25.5 ? saturate(length(input.pos) / 4000.0) : 0.0).xxx, 1e-3);
    if (taa.y > 0.5)
        return float4(1.0, 1.0, 1.0, 1e-3);

    const float3 up = normalize(input.upSize.xyz);
    const float formationSize = max(input.upSize.w, 1.0);
    const float3 sun = lightDir.xyz;
    const float3 view = normalize(-input.pos);

    // Exact world-space coordinates matching PixelShader.hlsl so rock scans & strata flow continuously across terrain and 3D rock.
    const float3 q = detailOrigin.xyz + input.pos.x * faceX.xyz + input.pos.y * faceY.xyz + input.pos.z * faceZ.xyz;
    const float3 dqdx = ddx(q), dqdy = ddy(q);
    const float footprint = max(length(dqdx), length(dqdy));
    const float pixel = log2(max(footprint, 1e-4));

    // High-resolution 2,562-vertex sculpted smooth normal (zero low-poly flat triangle faceting).
    const float3 rawNorm = normalize(input.normal);
    const float3 pixDir = normalize(input.pos + float3(camPlane.xy, faceParams.y + faceParams.z));

    // Exact underlying terrain contact query (normal, elevation, skyVis, horizon) for invisible seam welding.
    float terrainElev = input.elevation - 10.0;
    float3 terrainNorm = up;
    float skyVis = 1.0;
    float sunHorizonAngle = -1.5707964;
    const bool hasTerrain = SampleTerrainContact(pixDir, terrainElev, terrainNorm, skyVis, sunHorizonAngle);
    const float muS = dot(up, sun);
    const float sunHorizon = hasTerrain ? SunAboveHorizon(muS, sunHorizonAngle, 0.0) : 1.0;

    const float3 regional = ClimateNoise(q, pixel);
    const float3 local = Fbm3(q, log2(8000.0), 0.0, pixel, 0.62, 23u);
    const float3 detailNoise = Fbm3(q, log2(2000.0), 0.0, pixel, 0.62, 31u);
    const float3 upPlanet = up.x * faceX.xyz + up.y * faceY.xyz + up.z * faceZ.xyz;
    const float4 climate = ClimateAt(materialSampler, upPlanet, footprint);
    const float humidity = ClimateHumidity(climate.x, LocalRain(q, pixel).x);

    // Exact planetary lithology (geology.x carries volcanic basalt override from placement).
    float3 geology = Geology(q, max(footprint, 1.0));
    geology.x = 2.0 * input.meta.x - 1.0;

    // Pre-sample world-space RockSurface with rawNorm first so stone.relief can organically fracture the seam contour.
    const float3 rawNormPlanet = rawNorm.x * faceX.xyz + rawNorm.y * faceY.xyz + rawNorm.z * faceZ.xyz;
    const float rawFace = smoothstep(0.45, 0.85, SlopeOf(max(dot(rawNorm, up), 0.05)));
    Texture stone = RockSurface(geology.x, rawFace, q, 0.0, dqdx, dqdy, rawNormPlanet, upPlanet, 8.0 * regional.y);
    const Texture faceBands = DetailBands(q, pixel, FACE_BANDS.x, FACE_BANDS.y, FACE_BANDS.z, FACE_BANDS.w, 0x3E7Bu);
    stone.color *= lerp(1.0, faceBands.color, rawFace);
    stone = WithBands(stone, DetailBands(q, pixel, ROCK_BANDS.x, ROCK_BANDS.y, ROCK_BANDS.z, ROCK_BANDS.w, 0x3E71u));

    // Perpendicular distance (m) from the underlying rendered terrain surface along its local normal:
    // vanishes identically right on the rock-terrain intersection contour on flat hills, 45 deg slopes AND 80 deg cliffs!
    const float isStack = input.meta.w;
    const float deltaH = input.elevation - terrainElev;
    const float terrainCos = max(dot(terrainNorm, up), 0.22);
    const float perpDist = deltaH * terrainCos;
    const float seamWidth = clamp(0.18 * formationSize, 0.70, 2.80);
    const float seamWarp = (0.36 * detailNoise.z + 0.28 * stone.relief) * seamWidth;
    // Keep crisp shadowed underside ceilings under true overhangs while seamlessly welding sides, bases & uphill joins.
    const float overhangKeep = smoothstep(-0.32, 0.18, dot(rawNorm, terrainNorm));
    const float seam = (1.0 - isStack) * (hasTerrain ? 1.0 : 0.0) * overhangKeep
                     * (1.0 - smoothstep(-0.10 * seamWidth, seamWidth, perpDist + seamWarp));

    // Smooth normal weld right along the contact skirt so lighting transitions continuously with zero hard seam line.
    const float3 baseNorm = normalize(lerp(rawNorm, terrainNorm, 0.88 * seam));
    const float upDot = dot(baseNorm, up);

    const float3 north = float3(faceX.y, faceY.y, faceZ.y);
    const float sinLat = dot(up, north);
    const float3 tangentNorth = north - sinLat * up;
    const float3 poleward = (sinLat < 0.0 ? -1.0 : 1.0) * tangentNorth * rsqrt(max(dot(tangentNorth, tangentNorth), 1e-12));
    const float temperature = Temperature(climate.y, input.elevation, dot(baseNorm, poleward), detailNoise.x);

    // Shared stratigraphic column matching Materials.hlsli:1244-1251 (including sinusoidal bed warp!).
    float4 strata = StrataShift(q, max(footprint, 0.5));
    const float sCoord = input.elevation - strata.w;
    const float ds = max(footprint, 0.14);
    if (ds < 0.25 * 23.0)
    {
        const float3 phase = 21.5 * Fbm3(q, log2(256.0), log2(32.0), pixel, 0.6, 61u);
        strata.w -= 1.65 * (1.0 - smoothstep(0.1, 0.2, ds / 23.0)) * sin(6.2831853 * sCoord / 23.0 + phase.x)
                  + 0.52 * (1.0 - smoothstep(0.1, 0.2, ds / 7.3)) * sin(6.2831853 * sCoord / 7.3 + phase.y);
    }
    gBedLens = BedLenses(q, max(footprint, 1.0)) + 3.0 * Fbm3(q, log2(128.0), log2(16.0), pixel, 0.6, 47u).y;
    gBedLensSigma = 3.0 * 0.146 * sqrt(FbmLostShare(log2(128.0), log2(16.0), pixel, 0.6));
    const float3 bedColor = StrataColumn(input.elevation - strata.w, ds);

    // Exact PixelShader.hlsl rock albedo, cavity and roughness parity (no double-darkening against host cliff wall!).
    const float3 rockColor = RockColor(geology, humidity) * (1.0 + 0.7 * local.z);
    const float weathering = smoothstep(0.24, 0.70, humidity);
    const float3 lumaWeights = float3(0.2126, 0.7152, 0.0722);
    const float3 bedrock = lerp(dot(rockColor, lumaWeights).xxx, rockColor, 1.0 - lerp(0.20, 0.37, weathering));
    float3 albedo = bedrock * stone.color * bedColor;
    float cavity = stone.cavity;
    float3 surfSlope = TangentSlope(stone.slope, baseNorm);
    float roughness = saturate(lerp(0.74, 0.82, weathering) + stone.roughness + 0.10 * (1.0 - stone.cavity));
    float f0 = 0.034;

    // 1. Seamless terrain-cover & clifftop turf/soil/scree weld across the contact collar and flush headland crowns.
    const float skirtStrength = input.baseGround.w;
    if (skirtStrength > 0.01 && input.elevation > 2.5)
    {
        const float seamCover = seam * smoothstep(0.10, 0.55, dot(terrainNorm, up));
        const float crownBlend = (input.variant < 4u ? 0.86 : 0.26)
                               * smoothstep(0.62, 0.88, upDot + 0.10 * detailNoise.z + 0.12 * stone.relief)
                               * smoothstep(3.0, 8.0, input.elevation);
        const float skirtMask = saturate(skirtStrength * max(seamCover, crownBlend));
        const float3 skirtCol = input.baseGround.rgb * lerp(float3(0.92, 0.92, 0.92), stone.color, 0.22);
        albedo = lerp(albedo, skirtCol, skirtMask);
        surfSlope *= 1.0 - 0.62 * skirtMask;
        roughness = lerp(roughness, 0.86, skirtMask);
        cavity = lerp(cavity, 1.0, 0.70 * skirtMask);
    }

    // 2. Humid sheltered moss on damp ledges & bases (above maritime salt spray).
    const float mossWet = input.meta.z;
    const float canopy = input.meta.y;
    if (mossWet > 0.02 && input.elevation > 3.0)
    {
        const float ledge = smoothstep(0.08, 0.74, upDot);
        const float footMoss = max(seam * 0.75, 1.0 - smoothstep(0.02, 0.34, input.rise));
        const float habitat = mossWet * MossShelter(canopy) * max(ledge, 0.45 * footMoss);
        const MossMaterial moss = LocalMoss(q, footprint, habitat, 0.12 * footMoss);
        const float3 mossFace = TangentSlope(moss.slope, baseNorm);
        albedo = lerp(albedo, moss.albedo, moss.weight);
        surfSlope = lerp(surfSlope, mossFace, moss.weight);
        roughness = lerp(roughness, 0.90, moss.weight);
        f0 = lerp(f0, 0.020, moss.weight);
    }

    // 3. Coastal intertidal splash wetness, dark marine algae & coastal lichen belt (< 6.5 m).
    const float exposure = clamp(CoastExposure(local.y, pixel).x, 0.45, 1.85);
    float splashZone = 0.0;
    if (input.elevation < 6.5 * exposure)
    {
        splashZone = 1.0 - smoothstep(0.55 * exposure, 2.35 * exposure, input.elevation);
        const float wetRock = 1.0 - smoothstep(0.30 * exposure, 1.85 * exposure, input.elevation);
        const float warmCoast = smoothstep(-2.0, 2.0, temperature);

        const float rockLuma = dot(stone.color, lumaWeights);
        const float algae = (1.0 - smoothstep(0.35 * exposure, 1.15 * exposure, input.elevation)) * warmCoast * 0.72;
        albedo = lerp(albedo, float3(0.045, 0.058, 0.022) * lerp(0.8, 1.2, rockLuma), algae);
        roughness = lerp(roughness, 0.26, 0.78 * algae);

        const float lichenBand = smoothstep(1.4 * exposure, 2.3 * exposure, input.elevation)
                               * (1.0 - smoothstep(3.8 * exposure, 5.8 * exposure, input.elevation));
        const float lichenPatch = lichenBand * warmCoast * smoothstep(-0.04, 0.18, detailNoise.z) * smoothstep(-0.15, 0.55, upDot);
        albedo = lerp(albedo, float3(0.038, 0.040, 0.036) * lerp(0.75, 1.25, rockLuma), 0.65 * lichenPatch);
        roughness = lerp(roughness, 0.88, 0.70 * lichenPatch);

        // Wet splash porosity darkening & thin glossy water film matching PixelShader.hlsl
        albedo *= lerp(1.0, 0.68, wetRock);
        roughness = lerp(roughness, 0.70, wetRock * 0.85); // a film broken by the grain: smoother, the grazing sky rims the rock in white
        f0 = lerp(f0, 0.022, wetRock * 0.5);
        surfSlope *= 1.0 - 0.35 * wetRock;
    }

    // 4. Organic feathered snow ledges + wind-drifted snow collar ONLY on genuinely flat upward shelves (no glowing white pillows).
    const float cold = 1.0 - smoothstep(-3.0, -0.5, temperature);
    const float snowLedge = smoothstep(0.68, 0.94, upDot + 0.14 * detailNoise.y + 0.14 * stone.relief);
    const float snowCollar = seam * smoothstep(0.62, 0.88, dot(terrainNorm, up));
    const float snowW = cold * saturate(max(snowLedge, snowCollar)) * (1.0 - smoothstep(0.05, 0.65, splashZone));
    if (snowW > 0.005)
    {
        const Texture snowBands = DetailBands(q, pixel, 0.0, SNOW_BANDS.y, SNOW_BANDS.z, SNOW_BANDS.w, 0x5A0Bu);
        const float3 snowCol = float3(0.84, 0.86, 0.89) * lerp(1.0, snowBands.color, 0.55);
        const float3 snowSlope = TangentSlope(snowBands.slope * 1.4, baseNorm);
        albedo = lerp(albedo, snowCol, snowW);
        surfSlope = lerp(surfSlope, snowSlope, snowW);
        roughness = lerp(roughness, 0.72, snowW);
        cavity = lerp(cavity, 1.0, snowW);
        f0 = lerp(f0, 0.022, snowW);
    }

    // Apply SDF-raytraced interior crevice/overhang AO, lifting cleanly to 1.0 along the outer terrain seam so
    // contact edges NEVER show a dark artificial outline ring against the host cliff or slope.
    const float rawAO = lerp(input.shade, lerp(0.88, 1.0, saturate(input.shade)), snowW);
    const float aoFactor = lerp(rawAO, 1.0, 0.88 * seam);
    albedo = saturate(albedo * lerp(1.0, aoFactor, 0.52));
    cavity = saturate(cavity * lerp(1.0, aoFactor, 0.45));

    // Soft-clamped detail normal perturbation (exact matteSlope = 0.40 parity with PixelShader.hlsl).
    surfSlope -= dot(surfSlope, baseNorm) * baseNorm;
    const float matteSlope = 0.40;
    const float3 normal = normalize(baseNorm - surfSlope * rsqrt(1.0 + dot(surfSlope, surfSlope) / (matteSlope * matteSlope)));

    // Lighting: exact PixelShader.hlsl PBR BRDF, micro-shadow, directional sky, bounce GI & 2-cascade shadow map.
    const float h = max(input.elevation, 0.0) / 1000.0;
    const float haze = RegionalGround(upPlanet);

    const CanopyTransport transport = CanopyLight(canopy, 0.0, muS);
    // Sample shadow map using smooth geometric normal (rawNorm) with a gentle outward margin past any shallow
    // overlapping neighbor back-face, keeping crisp cast shadows from true overhangs & boulders with zero stripe bleed.
    const float3 shadowPos = input.pos + rawNorm * min(0.014 * formationSize, 0.22);
    const float2 fShadow = SampleFoliageShadow(shadowPos, rawNorm, sun, false);
    const float directCanopy = ComposeCanopyDirect(transport.direct, fShadow.x, fShadow.y, 1.0);
    const float3 sunTrans = SunTransmittance(h, muS, haze);
    const float3 beam = SUN_ILLUMINANCE * sunTrans;
    const float3 canopyBounce = beam * sunHorizon * transport.sunScatter * float3(0.45, 0.65, 0.32);
    const float3 skyTransmission = ForestSkyTransmission(transport);
    const float3 sky = SkyIrradiance(h, muS, haze);

    const float nlRaw = dot(normal, sun), nl = saturate(nlRaw);
    const float nv = max(dot(normal, view), 1e-3);
    const float lv = dot(sun, view);
    const float lit = abs(nlRaw), occlusion = saturate(0.85 * lerp(cavity, 1.0, snowW));
    const float microShadow = saturate(saturate(lit + 2.0 * occlusion * occlusion - 1.0)
                                     / max(saturate(lit + 2.0 * 0.85 * 0.85 - 1.0), 1e-3));
    const float3 directVis = beam * sunHorizon * microShadow * directCanopy;

    const float3 halfVec = normalize(view + sun);
    const float nh = saturate(dot(normal, halfVec));
    const float vh = saturate(dot(view, halfVec));
    const float3 dndx = ddx(normal), dndy = ddy(normal);
    const float alpha = FilterTerrainAlpha(roughness, min(max(dot(dndx, dndx), dot(dndy, dndy)), 1.0), 0.0);
    const float fDir = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);
    const float fSky = f0 + (max(1.0 - sqrt(alpha), f0) - f0) * pow(1.0 - nv, 5.0);
    const float roughDiff = RoughDiffuseFactor(nl, nv, lv, roughness);

    const float3 skyDir = DirectionalSkyIrradiance(sky, sunTrans, normal, up, sun, muS, skyVis);
    const float3 bounceAlbedo = lerp(float3(0.22, 0.19, 0.15), albedo, 0.55);
    const TerrainBounce tBounce = TerrainBounceIrradiance(bounceAlbedo, beam, sky, normal, up, sun, muS, skyVis, sunHorizon);
    float3 refl = reflect(-view, normal);
    refl = normalize(refl + max(0.02 - dot(refl, up), 0.0) * up);
    const float3 skySpec = DirectionalSkyRadiance(sky, sunTrans, refl, up, sun, muS) * (fSky * skyVis * cavity * skyTransmission);
    const float3 sunSpec = directVis * min(TerrainGGX(nl, nv, nh, vh, alpha, f0), 16.0);

    float3 sunRad = (albedo / PI) * (directVis * (nl * roughDiff * (1.0 - fDir))
                                   + (canopyBounce + tBounce.sun * transport.sky) * cavity) + sunSpec;
    if (snowW > 0.005 && sunHorizon > 0.001)
    {
        const float snowWrap = saturate((nlRaw + 0.30) / 1.30) - nl;
        sunRad += (snowW * snowWrap) * float3(0.10, 0.16, 0.24) * (beam * sunHorizon * directCanopy) / PI;
    }
    const float3 skyRad = (albedo / PI) * ((skyDir * (1.0 - fSky) + tBounce.sky) * cavity * skyTransmission) + skySpec;
    sunOut = float4(sunRad, 0.0);
    return float4(sunRad + skyRad, length(input.pos) / 1000.0);
}
