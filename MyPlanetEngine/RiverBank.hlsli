#ifndef RIVER_BANK_HLSLI
#define RIVER_BANK_HLSLI

// Disturbance needed to expose sediment. The same response is integrated for an unresolved dry bank.
static const float2 RIVER_BAR_LIMITS = float2(0.14, 0.76);

// The exact query is relevant beside the 40 m maximum belt plus the uncertainty of the grid and the
// visible terrain cell. The compute classifier takes the maximum pixel half-width (its face cell).
float RiverBarSearchRadius(float sampleCell, float pixelCell, float meshCell)
{
    return 40.0 + 1.5 * sampleCell + min(pixelCell, meshCell);
}

float2 RiverBarSection(float2 t, float2 low)
{
    return smoothstep(RIVER_BAR_LIMITS.x, RIVER_BAR_LIMITS.y, low * (1.0 - t * t * (3.0 - 2.0 * t)));
}

// Fraction of a transverse footprint occupied by exposed, dry sediment. Clip each bank first so even
// a two-metre belt contributes its area to a large footprint. Three-point Gauss integration samples
// the same smooth disturbance threshold as the local habitat. The water interval is integrated separately.
float RiverDryBarCoverage(float signedDistance, float width, float bankHeight, float rise, float bend, float radius)
{
    const float2 side = float2(1.0, -1.0);
    const float2 belt = clamp((0.55 + 0.38 * bend * side) * width, 2.0, 40.0);
    const float2 floodRise = clamp((1.65 + 0.72 * bend * side) * bankHeight, 0.45, 4.0);
    const float2 low = 1.0 - smoothstep(0.32 * floodRise, floodRise, rise);
    const float2 d = side * signedDistance - width;
    const float2 lo = saturate((d - radius) / belt), hi = saturate((d + radius) / belt);
    const float2 halfWidth = 0.5 * (hi - lo), centre = 0.5 * (lo + hi);
    const float2 node = 0.77459667 * halfWidth;
    const float2 mean = (5.0 * (RiverBarSection(centre - node, low) + RiverBarSection(centre + node, low))
                       + 8.0 * RiverBarSection(centre, low)) / 18.0;
    return dot(mean, halfWidth * belt) / radius;
}

#endif
