// Weights of black sand and wave-rounded shingle in the existing marine sediment.
#ifndef EXOLUNE_BEACH_SEDIMENT_HLSLI
#define EXOLUNE_BEACH_SEDIMENT_HLSLI
#include "HabitatReview.hlsli"

float2 BeachSedimentSupply(float geology, float volcanic)
{
    const float rock = LithologyPosition(geology);
    const float basalt = max(saturate(volcanic), 1.0 - smoothstep(0.35, 1.30, rock));
    const float hardSupply = 1.0 - smoothstep(0.42, 1.12, abs(rock - 1.35));
    return float2(basalt, (1.0 - basalt) * hardSupply);
}

float2 BeachSedimentMix(float geology, float volcanic, float localExposure, float marine, float shoreSlope)
{
    if (((uint)taa.z & BEACH_MATERIAL_FLAG) == 0u) return 0.0;
    const float2 supply = BeachSedimentSupply(geology, volcanic);
    const float exposure = saturate(0.5 + 2.4 * localExposure) * lerp(0.55, 1.0, marine);
    const float winnowing = smoothstep(0.20, 0.75, exposure + 0.28 * smoothstep(0.025, 0.16, shoreSlope));
    return float2(supply.x, supply.y * winnowing);
}

static const float3 SHINGLE_ALBEDO = float3(0.202, 0.195, 0.177);

// Coarse fraction within an existing shingle deposit. Project onto sea level so the same patch
// continues through the swash. The 8–32 m bands disappear at the footprint of the receiver.
float ShingleCoarseShare(float3 seaLevelPoint, float elevation, float wash, float berm, float pixel)
{
    const float upperBeach = smoothstep(max(0.10, 0.45 * wash), max(0.65, berm), elevation);
    const float patch = Fbm3(seaLevelPoint, 5.0, 3.0, pixel, 0.5, 0x5C71u).x;
    return lerp(0.14, 0.94, smoothstep(0.08, 0.91, 0.40 + 0.24 * upperBeach + 1.42 * patch));
}

// Negative share selects the original uniform cobble bed for the native comparison.
float2 ShingleSizeRange(float coarse)
{
    return coarse < 0.0 ? float2(1.0, 1.0) : lerp(float2(0.41, 0.77), float2(0.84, 1.45), coarse);
}

float ShingleStoneDetail(float coarse, float3 dx, float3 dy)
{
    if (coarse < 0.0) return 1.0;
    const float footprint = max(sqrt(length(cross(dx, dy))), 0.35 * max(length(dx), length(dy)));
    const float diameter = lerp(0.065, 0.20, coarse);
    return 1.0 - smoothstep(0.27 * diameter, 1.50 * diameter, footprint);
}

float ShingleFillHeight(float coarse)
{
    return lerp(0.013, -0.024, coarse);
}

float ShingleSurfaceHeight(float height, float coarse)
{
    if (coarse < 0.0) return height;
    const float fill = ShingleFillHeight(coarse);
    // The finer matrix buries most of a trough but retains shallow grain relief.
    const float filled = max(height, fill) - max(fill, 0.0);
    return lerp(height, filled, 0.86);
}

// Interstitial gravel inherits some of the local mineral colour. Resolved caps cover the
// matrix according to the same scanned height used by the mesh. Subpixel stones tend to their area mean.
float3 ShingleMatrixFactor(float3 localSand)
{
    return lerp(1.0, 0.65 * localSand / SHINGLE_ALBEDO, 0.40);
}

// Gravel aggregates remain visible between the scale of a single stone and the 8–32 m deposit.
float3 ShingleGravelTone(float3 seaLevelPoint, float pixel, float coarse)
{
    const float3 mineral = Fbm3(seaLevelPoint, 1.0, -2.0, pixel, 0.68, 0x7E25u);
    return 1.0 + lerp(0.40, 0.24, coarse) * mineral.x + float3(0.045, 0.01, -0.045) * mineral.y;
}

void GradeShingle(inout Texture stones, float coarse, float resolved, float3 matrix, float3 sandGrain)
{
    const float fill = ShingleFillHeight(coarse);
    const float caps = smoothstep(fill - 0.008, fill + 0.008, stones.relief);
    const float exposed = lerp(coarse, caps, resolved);
    const float close = smoothstep(0.72, 1.0, resolved);
    // At walking distance the photographed chips still show through the fine gravel between caps.
    const float3 gravelGrain = lerp(sandGrain, stones.color, 0.72 * close);
    const float3 gravel = matrix * lerp(1.0, gravelGrain, resolved * (0.38 + 0.52 * close));
    stones.color = lerp(gravel, lerp(1.0, stones.color, resolved), exposed);
    stones.slope *= resolved * lerp(0.14, 1.0, exposed);
    stones.roughness = lerp(0.06, resolved * stones.roughness, exposed);
}

float3 BeachSedimentColor(float3 localSand, float2 mix, float3 grain, float3 pebbles)
{
    const float3 sand = localSand * (1.0 - mix.x - mix.y);
    return (sand + float3(0.047, 0.046, 0.044) * mix.x) * grain
         + SHINGLE_ALBEDO * pebbles * mix.y;
}
#endif
