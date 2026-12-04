// The grass tufts (docs/spec-objets-proximite.md): seamless ground-matched swards with golden seedhead plumes,
// restrained meadow wildflowers, sunlit chlorophyll translucency, and rolling wind-gust shimmer.
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "SurfaceLighting.hlsli"
#include "Objects.hlsli"
#include "Meadow.hlsli"
#include "CanopyOpticsLayout.hlsli"
#include "CanopyLighting.hlsli"
#include "Mesh.hlsli"
#include "Materials.hlsli"
#include "Shadows.hlsli"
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
    const float dist = length(input.pos);
    const float3 up = normalize(input.up), sun = lightDir.xyz, view = normalize(-input.pos);
    const float3 bentUp = normalize(input.axisY);
    float3 bladeN = normalize(input.normal);
    if (dot(bladeN, input.pos) > 0.0)
        bladeN = -bladeN;
    const float rise = saturate(input.rise);
    const float windCrest = saturate(input.localNormal.x);
    const float bladeCrossU = input.localNormal.y;
    const float bladeDry = saturate(input.localNormal.z);
    // Distance anti-shimmer & horizon convergence: crisp botanical micro-contrast up close (0..14 m),
    // smoothly converging to ground-matched sward tone & soft AO beyond 16..55 m (eliminates mid-range grain & cutoff bands).
    const bool meadow = input.variant >= TUFT_VARIANTS;
    const uint family = input.variant % TUFT_VARIANTS;
    const bool leafOptics = MeadowPaletteIndex() == MEADOW_LIGHT_PALETTE && (family < 8u || family == 12u || family == 13u);
    const float farBlend = smoothstep(14.0, 50.0, dist);
    const float turfBlend = meadow ? max(farBlend, 1.0 - saturate(input.moss)) : CanopyHandoffEnabled()?farBlend:0.0;
    float3 normal = normalize(lerp(up, normalize(bladeN + 1.25 * bentUp), lerp(0.0, lerp(0.94, 0.58, farBlend), pow(rise, 0.72))));
    if (CanopyHandoffEnabled()) normal=normalize(lerp(normal,bentUp,farBlend));

    // Multi-stop botanical chlorophyll gradient: dark soil-welded base -> lush emerald mid-blade -> sunlit golden-chartreuse tip.
    const float midRib = lerp(1.0 - 0.14 * exp(-bladeCrossU * bladeCrossU * 14.0), 1.0, farBlend);
    const float3 closeGrad = lerp(float3(0.74, 0.80, 0.68), float3(1.36, 1.38, 0.96), 0.52 * rise + 0.48 * rise * rise);
    const float3 farGrad   = lerp(float3(0.94, 0.96, 0.92), float3(1.12, 1.12, 0.98), rise);
    float3 gradient = lerp(closeGrad, farGrad, farBlend);
    if (leafOptics)
        gradient = lerp(dot(gradient, SURFACE_LIGHTING_LUMA).xxx, gradient, 0.40);
    float3 albedo = input.albedo * gradient * midRib;
    // Natural scattered golden-straw blades & tips break monochrome green carpets (tamed in distance to prevent salt-and-pepper).
    if (bladeDry > 0.01)
    {
        const float3 straw = float3(0.42, 0.34, 0.16) * lerp(0.80, 1.28, rise);
        albedo = lerp(albedo, straw, bladeDry * lerp(0.30, 0.82, rise) * lerp(1.0, 0.35, farBlend) * (meadow ? 0.38 : 1.0));
    }
    // Subtle botanical tip accents packed in v.shade: 2.x golden fescue/oat seedheads, 3.x delicate meadow buds.
    if (input.shade > 2.75)
    {
        const float h = frac(sin(dot(floor(input.local.xz * 2.5), float2(12.9898, 78.233))) * 43758.5453);
        const float3 blossom = h < 0.48 ? float3(0.56, 0.53, 0.42)   // soft meadow white/cream
                             : h < 0.80 ? float3(0.58, 0.46, 0.12)   // warm buttercup gold
                                        : float3(0.40, 0.30, 0.48);  // subtle wild clover/lavender
        albedo = lerp(albedo, blossom, smoothstep(0.68, 0.94, rise) * (1.0 - 0.75 * farBlend));
    }
    else if (input.shade > 1.75)
    {
        const float3 seedTint = float3(0.44, 0.36, 0.18); // golden oat/fescue panicle
        albedo = lerp(albedo, seedTint, smoothstep(0.62, 0.94, rise) * (meadow ? 0.35 : 0.74) * (1.0 - 0.60 * farBlend));
    }
    if (CanopyHandoffEnabled()) albedo=lerp(albedo,input.albedo,farBlend);
    albedo = saturate(albedo);

    const float h = max(input.elevation, 0.0) / 1000.0, muS = dot(up, sun), haze = RegionalGround(PlanetDirection(up));
    // Deep soft root ambient occlusion up close; rises smoothly with distance so far grass merges seamlessly with terrain tone.
    const float shade = lerp(lerp((meadow || leafOptics) ? 0.76 : 0.50, 1.0, pow(rise, 0.62)), lerp(0.88, 1.0, rise), farBlend);
    float skyVis = 1.0, terrainSun = 1.0;
    uint4 groundIds; float2 groundWeights;
    if (up.z > 0.05 && MeshCell(up.xy * (faceParams.y / up.z), groundIds, groundWeights))
    {
        skyVis = clamp(Bilinear(float4(objectGround[groundIds.x].skyVis, objectGround[groundIds.y].skyVis,
                                       objectGround[groundIds.z].skyVis, objectGround[groundIds.w].skyVis), groundWeights), 0.25, 1.0);
        const float horizon = Bilinear(float4(objectGround[groundIds.x].horizon, objectGround[groundIds.y].horizon,
                                              objectGround[groundIds.z].horizon, objectGround[groundIds.w].horizon), groundWeights);
        terrainSun = SunAboveHorizon(muS, horizon, 0.0);
    }
    const CanopyTransport transport = CanopyLight(input.canopy, 0.0, muS);
    const float2 fShadow = SampleFoliageShadow(input.pos, bentUp, sun, false);
    const float directVis = ComposeCanopyDirect(transport.direct, fShadow.x, fShadow.y, 1.0);
    const float3 sunTrans = SunTransmittance(h, muS, haze);
    const float3 beam = SUN_ILLUMINANCE * sunTrans * terrainSun;
    const float3 canopyBounce = beam * transport.sunScatter * float3(0.45, 0.65, 0.32);
    const float3 sunColour = beam * directVis;
    const float3 sky = SkyIrradiance(h, muS, haze) * ForestSkyTransmission(transport);

    const float nl = dot(normal, sun);
    const float wrapLit = lerp(max(nl + 0.30, 0.0) / 1.69, saturate(muS), turfBlend);
    const float back = pow(saturate(dot(view, -sun)), 2.4);
    // Vivid backlit chlorophyll subsurface translucency: thin margins & rolling wind-wave crests glow brightly in sunlight.
    const float edgeGlow = lerp(0.86 + 0.28 * abs(bladeCrossU), 1.0, farBlend);
    const float waveShimmer = 1.0 + 0.34 * windCrest * rise;
    const float lowBacklight = (1.0 - smoothstep(0.10, 0.46, muS)) * back * rise * (1.0 - farBlend);
    float3 trans = (float3(1.30, 1.42, 0.44) + lowBacklight * float3(1.40, 0.52, 0.04))
                       * ((0.20 + 0.90 * back) * saturate(muS * 3.0 + 0.15) * lerp(0.22, 1.0, rise)
                        * (0.38 + 0.62 * saturate(-nl * 0.5 + 0.5)) * edgeGlow * waveShimmer * lerp(1.0, 0.55, farBlend));
    if (leafOptics)
    {
        const float3 sheet = float3(0.96, 1.0, 0.84) * saturate(dot(-bladeN, sun)) * (0.12 + 0.32 * back)
                           * lerp(0.22, 1.0, rise) * edgeGlow * waveShimmer;
        // Bent leaves scatter low, grazing sunlight towards the eye. Retain its intensity while the
        // solar transmittance and the leaf pigment supply its colour.
        const float grazingBack = (1.0 - smoothstep(0.22, 0.58, muS)) * back;
        trans = lerp(sheet, dot(trans, SURFACE_LIGHTING_LUMA).xxx, grazingBack);
    }
    // Distance-filtered waxy cuticle sheen: soft grazing highlights close up (0..18 m), zero sparkle noise beyond 26 m.
    const float3 halfVec = normalize(view + sun);
    const float fresnel = 0.025 + 0.975 * pow(1.0 - saturate(dot(view, halfVec)), 5.0);
    const float specDistFade = 1.0 - smoothstep(8.0, 26.0, dist);
    const float sheen = fresnel * pow(saturate(dot(normal, halfVec)), 22.0) * saturate(dot(bentUp, sun) + 0.28)
                      * rise * (0.26 + 0.24 * windCrest) * specDistFade;

    float3 skyDir = DirectionalSkyIrradiance(sky, sunTrans, normal, up, sun, muS, skyVis);
    if (leafOptics)
        skyDir += sky * (skyVis * SkyHemisphere(-dot(normal, up)) * 0.16 * rise * (1.0 - turfBlend));
    const float skyHemi = SkyHemisphere(dot(normal, up));
    const TerrainBounce tBounce = TerrainBounceIrradiance(GROUND_ALBEDO.xxx, beam * transport.direct, sky,
                                                          normal, up, sun, muS, skyVis, 1.0);
    const float3 sunRad = (albedo / PI) * (sunColour * (wrapLit + trans * (1.0 - 0.85 * turfBlend)) * shade
                        + (canopyBounce * skyHemi + tBounce.sun) * shade)
                        + sunColour * min(sheen, 3.0) * (meadow ? 0.35 : 1.0);
    const float3 skyRad = (albedo / PI) * ((skyDir + tBounce.sky) * shade);
    sunOut = float4(sunRad, 0.0);
    return float4(sunRad + skyRad, dist / 1000.0);
}
