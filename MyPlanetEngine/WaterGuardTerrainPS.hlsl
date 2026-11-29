#include "WaterGuardTerrain.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "Materials.hlsli"
#include "Shadows.hlsli"
#include "Objects.hlsli"
#include "Vegetation.hlsli"
#include "SurfaceLighting.hlsli"

struct GuardRadiance
{
    float4 scene : SV_TARGET0;
    float4 sun : SV_TARGET1;
};

[earlydepthstencil]
GuardRadiance PSMain(WaterGuardVertex input)
{
    GuardRadiance result = (GuardRadiance)0;
    const float3 p = input.relativePosition;
    const float distance2 = dot(p, p);
    const float bed = input.surface.x;
    const float3 dx = ddx(p), dy = ddy(p);
    const float footprint = sqrt(max(dot(dx, dx), dot(dy, dy)));
    const float elevationSpread = length(float2(ddx(bed), ddy(bed))) * 0.2886751;
    const float horizonSpread = length(float2(ddx(input.surface.z), ddy(input.surface.z))) * 0.2886751;
    if (distance2 > WaterGuardReach * WaterGuardReach)
        return result;

    // Compare the premultiplied stage with the interpolated bed at mixed river/lake edges.
    // Water writes the mesh's Z so rock and trees behind it remain occluded from the eye.
    if (bed < 0.0 || (input.inland.x >= 0.5 && input.inland.y >= bed * input.inland.x && input.inland.z > 0.0))
    {
        result.sun.a = -1.0;
        return result;
    }

    const float3 up = normalize(input.up), normal = normalize(input.normal);
    const float3 planetUp = PlanetDirection(up);
    const float3 north = float3(faceX.y, faceY.y, faceZ.y);
    const float sinLat = dot(up, north);
    const float3 tangentNorth = north - sinLat * up;
    const float3 poleward = (sinLat < 0.0 ? -1.0 : 1.0) * tangentNorth * rsqrt(max(dot(tangentNorth, tangentNorth), 1e-12));
    const float3 q = detailOrigin.xyz + p.x * faceX.xyz + p.y * faceY.xyz + p.z * faceZ.xyz;

    // Resolve the diffuse cover at the bandwidth of this mesh and reflection target.
    // The terrain placement pass uses these same switches to evaluate cover without its photo textures.
    gMaterialTextures = 0.0;
    gHeightBlend = 0.0;
    gCellSize = input.meshScale.x;
    const float pixel = log2(max(max(footprint, gCellSize), 1.0));
    const Materials m = GroundMaterials(q, bed, up, normal, normal, sinLat, poleward, pixel, 0.0, 0.0,
                                        input.meshScale.y, elevationSpread, 0.0, input.geology.x);
    Vegetation vegetation = VegetationAt(m.temperature, m.humidity, m.coldSigma, m.amplitude, Exposure(planetUp, bed));
    vegetation.able = PlantGround(m);
    [branch] if (!VegetationAbsent() && vegetation.able > 0.0 && (vegetation.trees > 0.0 || vegetation.shrubs * vegetation.shrubCold > 0.0))
        WoodsAt(q, pixel, vegetation);

    const float volcano = input.surface.y;
    const float3 rock = RockColor(input.geology, m.humidity) * (1.0 + 0.7 * m.local.z);
    float3 albedo = lerp(VegetatedGroundColor(m, vegetation), VOLCANIC_ASH, VOLCANIC_COVER * volcano);
    albedo = lerp(albedo, rock, lerp(0.40 * m.screeWeight, 1.0, m.rock));
    albedo = lerp(albedo, lerp(float3(0.50, 0.42, 0.30), VOLCANIC_ASH, volcano), m.beach);
    const float wet = max(m.shoreBands.x, 1.0 - smoothstep(0.05, 0.72, abs(input.inland.w)));
    albedo *= 1.0 - 0.58 * lerp(0.85, 0.55, m.rock) * wet;
    albedo = lerp(albedo, float3(0.85, 0.86, 0.90), m.snow);

    const float h = bed * 0.001, haze = RegionalGround(planetUp);
    const float3 sun = lightDir.xyz;
    const float muS = dot(up, sun);
    const float3 transmittance = SunTransmittance(h, muS, haze);
    const float lit = SunAboveHorizon(muS, input.surface.z, horizonSpread);
    const CanopyTransport canopy = CanopyLight(GroundLightCover(vegetation), 0.0, muS);
    const float3 direct = SUN_ILLUMINANCE * transmittance * lit * (saturate(dot(normal, sun)) * canopy.direct + canopy.sunScatter);
    const float3 diffuseSky = DirectionalSkyIrradiance(SkyIrradiance(h, muS, haze), transmittance, normal, up, sun,
                                                       muS, clamp(input.surface.w, 0.25, 1.0)) * canopy.sky;
    result.sun = float4(direct * albedo / PI, 0.0);
    result.scene = float4((direct + diffuseSky) * albedo / PI, sqrt(distance2) * 0.001);
    return result;
}
