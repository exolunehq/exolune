// The grass tufts (docs/spec-objets-proximite.md): seamless ground-matched swards with golden seedhead plumes,
// restrained meadow wildflowers, sunlit chlorophyll translucency, and rolling wind-gust shimmer.
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "SurfaceLighting.hlsli"
#include "Objects.hlsli"
#include "CanopyLighting.hlsli"
#include "Mesh.hlsli"
#include "FoliageShadow.hlsli"

StructuredBuffer<FaceVertex> objectGround : register(t4);

float4 PSMain(ObjectPixel input, out float4 sunOut : SV_TARGET1) : SV_TARGET0
{
    sunOut = 0.0;
    if (taa.y > 24.5) // the height and distance views (PixelShader.hlsl): on the ground, as is
        return float4((taa.y > 25.5 ? saturate(length(input.pos) / 4000.0) : 0.0).xxx, 1e-3);
    if (taa.y > 0.5) // the objects' diagnostic view: white on the black ground
        return float4(1.0, 1.0, 1.0, 1e-3);

    // Blend blade normal from 100% terrain up at rise == 0 (roots vanish seamlessly into the soil/grass floor)
    // to curved V-fold blade normal + wind-tilted macro vertical on upper tips.
    const float3 up = normalize(input.up), sun = lightDir.xyz, view = normalize(-input.pos);
    const float3 bentUp = normalize(input.axisY);
    float3 bladeN = normalize(input.normal);
    if (dot(bladeN, input.pos) > 0.0)
        bladeN = -bladeN;
    const float rise = saturate(input.rise);
    const float3 normal = normalize(lerp(up, normalize(bladeN + 1.35 * bentUp), lerp(0.0, 0.92, pow(rise, 0.72))));

    float3 albedo = input.albedo * lerp(float3(0.84, 0.88, 0.80), float3(1.46, 1.44, 1.12), 0.58 * rise + 0.42 * rise * rise);
    // Decode special botanical tip accents packed in v.shade: 2.x golden grass seedheads, 3.x meadow wildflowers.
    if (input.shade > 2.75)
    {
        const float h = frac(sin(dot(floor(input.local.xz * 2.5), float2(12.9898, 78.233))) * 43758.5453);
        const float3 blossom = h < 0.45 ? float3(0.58, 0.55, 0.44)   // warm meadow white/cream
                             : h < 0.78 ? float3(0.62, 0.48, 0.10)   // buttercup gold
                                        : float3(0.42, 0.32, 0.52);  // wild clover/lavender
        albedo = lerp(albedo, blossom, smoothstep(0.58, 0.88, rise));
    }
    else if (input.shade > 1.75)
    {
        const float3 seedTint = float3(0.42, 0.35, 0.17); // golden grass plume / dry seedhead
        albedo = lerp(albedo, seedTint, smoothstep(0.55, 0.92, rise) * 0.72);
    }
    albedo = saturate(albedo);

    const float h = max(input.elevation, 0.0) / 1000.0, muS = dot(up, sun), haze = RegionalGround(PlanetDirection(up));
    const float shade = lerp(0.78, 1.0, rise); // subtle root self-occlusion without dark polka-dot roots
    float skyVis = 1.0;
    uint4 groundIds; float2 groundWeights;
    if (up.z > 0.05 && MeshCell(up.xy * (faceParams.y / up.z), groundIds, groundWeights))
        skyVis = clamp(Bilinear(float4(objectGround[groundIds.x].skyVis, objectGround[groundIds.y].skyVis,
                                       objectGround[groundIds.z].skyVis, objectGround[groundIds.w].skyVis), groundWeights), 0.25, 1.0);
    const CanopyTransport transport = CanopyLight(input.canopy, 0.0, muS);
    const float2 fShadow = SampleFoliageShadow(input.pos, bentUp, sun, false);
    const float directVis = ComposeCanopyDirect(transport.direct, fShadow.x, fShadow.y, 1.0);
    const float3 sunTrans = SunTransmittance(h, muS, haze);
    const float3 beam = SUN_ILLUMINANCE * sunTrans;
    const float3 canopyBounce = beam * transport.sunScatter * float3(0.45, 0.65, 0.32);
    const float3 sunColour = beam * directVis;
    const float3 sky = SkyIrradiance(h, muS, haze) * transport.sky;

    const float nl = dot(normal, sun);
    const float wrapLit = max(nl + 0.28, 0.0) / 1.6384;
    const float back = pow(saturate(dot(view, -sun)), 2.6);
    const float3 trans = float3(1.28, 1.34, 0.44)
                       * ((0.20 + 0.85 * back) * saturate(muS * 3.0 + 0.15) * lerp(0.25, 1.0, rise)
                        * (0.35 + 0.65 * saturate(-nl * 0.5 + 0.5)));
    const float3 halfVec = normalize(view + sun);
    const float fresnel = 0.03 + 0.97 * pow(1.0 - saturate(dot(view, halfVec)), 5.0);
    const float sheen = fresnel * pow(saturate(dot(normal, halfVec)), 18.0) * saturate(dot(bentUp, sun) + 0.25) * rise * 0.32;

    const float3 skyDir = DirectionalSkyIrradiance(sky, sunTrans, normal, up, sun, muS, skyVis);
    const float skyHemi = SkyHemisphere(dot(normal, up));
    const TerrainBounce tBounce = TerrainBounceIrradiance(GROUND_ALBEDO.xxx, beam * transport.direct, sky,
                                                          normal, up, sun, muS, skyVis, 1.0);
    const float3 sunRad = (albedo / PI) * (sunColour * (wrapLit + trans) * shade + (canopyBounce * skyHemi + tBounce.sun) * shade)
                        + sunColour * min(sheen, 4.0);
    const float3 skyRad = (albedo / PI) * ((skyDir + tBounce.sky) * shade);
    sunOut = float4(sunRad, 0.0);
    return float4(sunRad + skyRad, length(input.pos) / 1000.0);
}
