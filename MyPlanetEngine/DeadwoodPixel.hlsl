// DeadwoodPixel.hlsl - procedural forest floor fallen nurse logs, hollow stumps, branches and driftwood.
// Reuses BarkDetail.hlsli + Moss.hlsli + SurfaceLighting.hlsli + FoliageShadow.hlsli (zero new textures!).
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

float4 PSMain(ObjectPixel input, out float4 sunOut : SV_TARGET1) : SV_TARGET0
{
    sunOut = 0.0;
    if (taa.y > 24.5)
        return float4((taa.y > 25.5 ? saturate(length(input.pos) / 4000.0) : 0.0).xxx, 1e-3);
    if (taa.y > 0.5)
        return float4(1.0, 1.0, 1.0, 1e-3);

    const float3 up = normalize(input.up), sun = lightDir.xyz, view = normalize(-input.pos);
    const float3 axisZ = cross(input.axisX, input.axisY);
    const float3 dx = ddx(input.local), dy = ddy(input.local);
    const float footprint = max(length(dx), length(dy));

    // Elongate bark ridges along the log axis (input.local.x) for fallen logs/branches, vertically for stumps.
    const bool upright = input.variant == 3u || input.variant == 4u;
    const float3 barkCoord = upright ? input.local : input.local.yxz;
    const float2 bark = BarkBands(barkCoord, footprint);
    const float2 barkGrad = float2(ddx(bark.x), ddy(bark.x));

    // Material tag from BuildDeadwood: >= 1.8 exposed splintered heartwood, <= 0.38 rotted stump hollow, else bark.
    const float isHeartwood = smoothstep(1.65, 1.95, input.shade);
    const float isHollow = 1.0 - smoothstep(0.28, 0.48, input.shade);

    const float3 baseNorm = normalize(input.normal);
    float3 normal = BarkSurfaceNormal(baseNorm, ddx(input.pos), ddy(input.pos), barkGrad * lerp(1.3, 0.55, isHeartwood));

    // Velvety emerald moss blanket on upper surfaces of damp nurse logs & decaying stumps (zero moss on split wood/hollow).
    const float ledge = smoothstep(0.12, 0.72, dot(baseNorm, up));
    const float footMoss = 1.0 - smoothstep(0.04, 0.40, input.rise);
    const float mossMask = (1.0 - isHeartwood) * (1.0 - isHollow);
    const float habitat = input.moss * MossShelter(input.canopy) * max(ledge * 1.15, 0.60 * footMoss) * mossMask;
    const MossMaterial moss = LocalMoss(input.local, footprint, habitat, 0.22 * footMoss * mossMask);
    const float3 mossFace = moss.slope.x * input.axisX + moss.slope.y * input.axisY + moss.slope.z * axisZ;
    normal = normalize(normal - moss.weight * (mossFace - dot(mossFace, normal) * normal));

    const float3 barkAlbedo = input.albedo * saturate(1.0 + bark.y * 1.35);
    const float3 heartAlbedo = float3(0.38, 0.27, 0.15) * (0.88 + 0.24 * saturate(0.5 + bark.y));
    const float3 hollowAlbedo = float3(0.035, 0.026, 0.018);
    float3 woodAlbedo = lerp(barkAlbedo, heartAlbedo, isHeartwood);
    woodAlbedo = lerp(woodAlbedo, hollowAlbedo, isHollow);
    const float3 albedo = saturate(lerp(woodAlbedo, moss.albedo, moss.weight));

    const float h = max(input.elevation, 0.0) / 1000.0, muS = dot(up, sun), haze = RegionalGround(PlanetDirection(up));
    const float foot = lerp(0.52, 1.0, smoothstep(0.0, 0.28, input.rise)) * lerp(1.0, 0.45, isHollow);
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
    const float3 sky = SkyIrradiance(h, muS, haze) * transport.sky;

    const float nl = saturate(dot(normal, sun)), nv = max(dot(normal, view), 1e-3), lv = dot(sun, view);
    const float3 halfVec = normalize(view + sun);
    const float nh = saturate(dot(normal, halfVec)), vh = saturate(dot(view, halfVec));
    const float woodRough = lerp(lerp(0.84, 0.78, isHeartwood), 0.92, moss.weight);
    const float3 dndx = ddx(normal), dndy = ddy(normal);
    const float alpha = FilterTerrainAlpha(woodRough, min(max(dot(dndx, dndx), dot(dndy, dndy)), 1.0), 0.0);
    const float f0 = lerp(0.032, 0.020, moss.weight);
    const float fDir = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);
    const float fSky = f0 + (max(1.0 - sqrt(alpha), f0) - f0) * pow(1.0 - nv, 5.0);
    const float roughDiff = RoughDiffuseFactor(nl, nv, lv, woodRough);

    const float3 skyDir = DirectionalSkyIrradiance(sky, sunTrans, normal, up, sun, muS, skyVis);
    const TerrainBounce tBounce = TerrainBounceIrradiance(GROUND_ALBEDO.xxx, beam * transport.direct, sky,
                                                          normal, up, sun, muS, skyVis, 1.0);
    const float skyHemi = SkyHemisphere(dot(normal, up));
    float3 refl = reflect(-view, normal);
    refl = normalize(refl + max(0.02 - dot(refl, up), 0.0) * up);
    const float3 skySpec = DirectionalSkyRadiance(sky, sunTrans, refl, up, sun, muS) * (fSky * skyVis * foot);
    const float3 sunSpec = beam * directVis * min(TerrainGGX(nl, nv, nh, vh, alpha, f0), 8.0);

    const float3 sunRad = (albedo / PI) * (beam * directVis * (nl * roughDiff * (1.0 - fDir))
                                         + (canopyBounce * skyHemi + tBounce.sun) * foot) + sunSpec;
    const float3 skyRad = (albedo / PI) * ((skyDir * (1.0 - fSky) + tBounce.sky) * foot) + skySpec;
    sunOut = float4(sunRad, 0.0);
    return float4(sunRad + skyRad, length(input.pos) / 1000.0);
}
