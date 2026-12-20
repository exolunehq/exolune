// The objects near the camera (docs/spec-objets-proximite.md): the ground's rock colour at their place, the rock's photo
// and its fine tile laid on them in their own frame, lit like the ground, through the atmosphere.
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "SurfaceLighting.hlsli"
#include "Materials.hlsli"
#include "Objects.hlsli"
#include "CanopyLighting.hlsli"
#include "Mesh.hlsli"
StructuredBuffer<FaceVertex> objectGround : register(t4);
#ifdef AIRLESS_SURFACE
#include "AirlessMaterial.hlsli"
#include "EmLight.hlsli"
#include "Shadows.hlsli"
#include "TerrainCityShadow.hlsli"
#include "TerrainShipShadow.hlsli"
#else
#include "FoliageShadow.hlsli"
#endif
#include "Moss.hlsli"

float4 PSMain(ObjectPixel input, out float4 sunOut : SV_TARGET1) : SV_TARGET0
{
    sunOut=0.0;
    if (taa.y > 24.5) // the height and distance views (PixelShader.hlsl): on the ground, as is
        return float4((taa.y > 25.5 ? saturate(length(input.pos) / 4000.0) : 0.0).xxx, 1e-3);
    if (taa.y > 0.5) // the objects' diagnostic view: white on the black ground
        return float4(1.0, 1.0, 1.0, 1e-3);

    // The rock's photo taken from above and its fine tile, on the planes of the object's own frame, as the ground's
    // materials lie on the planet's (GeneratedTexture): colour factors of mean 1, and the slopes of their relief.
    const float3 localNormal = normalize(input.localNormal);
    float3 weights = max(abs(localNormal) - 0.3, 0.0);
    weights *= weights;
    weights /= weights.x + weights.y + weights.z;
    const uint fineSlice = MATERIAL_FINE + MATERIAL_ROCK;
    const float4 mean = materialColor.SampleLevel(materialSampler, float3(0.5, 0.5, MATERIAL_ROCK_TOP), MATERIAL_LAST_MIP);
    const float4 fineMean = materialColor.SampleLevel(materialSampler, float3(0.5, 0.5, fineSlice), MATERIAL_LAST_MIP);
    float3 colour = 0.0, bump = 0.0;
    [unroll]
    for (int k = 0; k < 3; ++k)
    {
        const float3 b = Axis(k == 2 ? 0 : k + 1), c = Axis(k == 0 ? 2 : k - 1);
        const float2 uv = float2(dot(input.local, b), dot(input.local, c));
        const float4 photo = materialColor.Sample(materialSampler, float3(uv / ROCK_TOP_TILE, MATERIAL_ROCK_TOP));
        const float4 fine = materialColor.Sample(materialSampler, float3(uv / FINE_TILE, fineSlice));
        const float2 slope = (materialSurface.Sample(materialSampler, float3(uv / ROCK_TOP_TILE, MATERIAL_ROCK_TOP)).xy - 0.5) * 4.0
                           + (materialSurface.Sample(materialSampler, float3(uv / FINE_TILE, fineSlice)).xy - 0.5) * 4.0;
        colour += weights[k] * photo.rgb / mean.rgb * fine.rgb / fineMean.rgb;
        bump += weights[k] * (slope.x * b + slope.y * c);
    }
    const float3 axisZ = cross(input.axisX, input.axisY);
    const float3 up = normalize(input.up), sun = lightDir.xyz;
    const float footprint=max(length(ddx(input.local)),length(ddy(input.local)));
    const float ledge=smoothstep(-0.15,0.75,dot(normalize(input.normal),up));
    const float footMoss=1.0-smoothstep(0.05,0.44,input.rise);
    const float habitat=input.moss*MossShelter(input.canopy)*max(ledge,0.57*footMoss);
    const MossMaterial moss=LocalMoss(input.local,footprint,habitat,0.15*footMoss);
    bump=lerp(bump,moss.slope,moss.weight);
    const float3 bumpFace = bump.x * input.axisX + bump.y * input.axisY + bump.z * axisZ;
    // Its facets: the triangles' own normal, half of it, so that the planes' cuts read as faces and edges.
    float3 facet = normalize(cross(ddy(input.pos), ddx(input.pos)));
    if (dot(facet, input.normal) < 0.0)
        facet = -facet;
    float3 normal = normalize(normalize(input.normal) + facet);
    normal = normalize(normal - (bumpFace - dot(bumpFace, normal) * normal));
    const float3 albedo = saturate(lerp(input.albedo*colour,moss.albedo,moss.weight));

#ifdef AIRLESS_SURFACE
    const float3 radial=normalize(input.up);
    uint4 groundIds; float2 groundWeights; float horizon=0;
    if(MeshCell(radial.xy*(faceParams.y/radial.z),groundIds,groundWeights))
        horizon=Bilinear(float4(objectGround[groundIds.x].horizon,objectGround[groundIds.y].horizon,
            objectGround[groundIds.z].horizon,objectGround[groundIds.w].horizon),groundWeights);
    const float sunlight=SunAboveHorizon(dot(radial,sun),horizon,0)*ShipShadowOn(input.pos)
        *CityShadowOn(input.pos)*CharShadowOn(input.pos)*AirlessRockVisibility(input.pos,normalize(input.normal),true);
    const float3 view=-normalize(input.pos);
    const float cavity=lerp(.5,1,smoothstep(0,.3,input.rise));
    float direct;
    float3 radiance=albedo*AirlessIrradiance(normal,radial,view,sunlight,cavity,direct);
    sunOut=float4(albedo*direct,0);
    radiance+=EmDynamicLight(input.pos,normal,view,albedo,.90,0);
    return float4(radiance,length(input.pos)*.001);
#else
    // Lit like the ground (PixelShader.hlsl): PBR rough rock/moss BRDF, directional sky, relief skyVis,
    // warm 1-bounce terrain GI, and local foliage/rock cast shadows (Komorebi).
    const float h = max(input.elevation, 0.0) / 1000.0, muS = dot(up, sun), haze = RegionalGround(PlanetDirection(up));
    const float foot = lerp(0.5, 1.0, smoothstep(0.0, 0.3, input.rise));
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

    const float3 view = normalize(-input.pos);
    const float nl = saturate(dot(normal, sun)), nv = max(dot(normal, view), 1e-3), lv = dot(sun, view);
    const float3 halfVec = normalize(view + sun);
    const float nh = saturate(dot(normal, halfVec)), vh = saturate(dot(view, halfVec));
    const float rockRough = lerp(0.76, 0.90, moss.weight);
    const float3 dndx = ddx(normal), dndy = ddy(normal);
    const float alpha = FilterTerrainAlpha(rockRough, min(max(dot(dndx, dndx), dot(dndy, dndy)), 1.0), 0.0);
    const float f0 = lerp(0.038, 0.020, moss.weight);
    const float fDir = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);
    const float fSky = f0 + (max(1.0 - sqrt(alpha), f0) - f0) * pow(1.0 - nv, 5.0);
    const float roughDiff = RoughDiffuseFactor(nl, nv, lv, rockRough);

    const float3 skyDir = DirectionalSkyIrradiance(sky, sunTrans, normal, up, sun, muS, skyVis);
    const TerrainBounce tBounce = TerrainBounceIrradiance(GROUND_ALBEDO.xxx, beam * transport.direct, sky,
                                                          normal, up, sun, muS, skyVis, 1.0);
    const float skyHemi = SkyHemisphere(dot(normal, up));
    float3 refl = reflect(-view, normal);
    refl = normalize(refl + max(0.02 - dot(refl, up), 0.0) * up);
    const float3 skySpec = DirectionalSkyRadiance(sky, sunTrans, refl, up, sun, muS) * (fSky * skyVis * foot);
    const float3 sunSpec = beam * directVis * min(TerrainGGX(nl, nv, nh, vh, alpha, f0), 16.0);

    const float3 sunRad = (albedo / PI) * (beam * directVis * (nl * roughDiff * (1.0 - fDir))
                                         + (canopyBounce * skyHemi + tBounce.sun) * foot) + sunSpec;
    const float3 skyRad = (albedo / PI) * ((skyDir * (1.0 - fSky) + tBounce.sky) * foot) + skySpec;
    sunOut = float4(sunRad, 0.0);
    return float4(sunRad + skyRad, length(input.pos) / 1000.0);
#endif
}
