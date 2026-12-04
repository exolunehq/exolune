#ifndef WOODLAND_LAYOUT_HLSLI
#define WOODLAND_LAYOUT_HLSLI
#include "HabitatReview.hlsli"

// The dryland material and the tree bank use the same half-year rainfall response.
float2 DrylandCrownHabitat(Materials m, Vegetation v)
{
    const float warmMean = m.temperature + (2.0 / 3.14159265) * m.amplitude;
    const float coolMean = m.temperature - (2.0 / 3.14159265) * m.amplitude;
    const float warm = smoothstep(13.0, 19.0, warmMean) * smoothstep(0.0, 6.0, coolMean);
    const float wood = smoothstep(0.14, 0.40, v.aridity) * (1.0 - smoothstep(0.95, 1.50, v.aridity));
    return warm * wood * float2(1.0 - smoothstep(0.15, 0.43, m.warmHalfRain),
                                smoothstep(0.58, 0.88, m.warmHalfRain));
}

float WoodlandLayoutStrength(float2 habitat, Materials m, Vegetation v, float grade)
{
    const float exposed = saturate(0.42 + 0.8 * v.exposure + 0.9 * max(m.rock, m.screeWeight));
    const float sheltered = saturate(0.67 - 0.8 * v.exposure - 0.75 * grade);
    return habitat.x * lerp(0.9, 1.24, exposed) - habitat.y * lerp(0.72, 0.94, sheltered);
}

// Each control point is a displacement, in intervals. Neighbours share it on both
// sides of a knot. Three transverse rows give the curve a continuous sideways slope.
float WoodlandKnot(int column, int row, uint seed, float3 weights)
{
    uint3 h = (uint)column * 0x9e3779b9u + ((uint)row + uint3(0,1,2)) * 0x85ebca77u + seed;
    h = (h ^ (h >> 16u)) * 0x7feb352du;
    h = (h ^ (h >> 15u)) * 0x846ca68bu;
    h ^= h >> 16u;
    const float3 signedValue = float3(h >> 8u) * (2.0 / 16777215.0) - 1.0;
    return dot(weights, clamp(1.7 * signedValue, -1.0, 1.0));
}

// Cubic B-spline through four control displacements, added to the identity map.
// With knots in [-0.56,0.56], the longitudinal stretch stays above 0.16 everywhere.
float4 WoodlandCurve(float4 p)
{
    return float4((p.x + 4.0*p.y + p.z) / 6.0,
                  1.0 + 0.5*(p.z - p.x),
                  0.5*(p.x - 2.0*p.y + p.z),
                  (p.w - p.x + 3.0*(p.y - p.z)) / 6.0);
}

float2 WoodlandValueSlope(float4 curve, float t)
{
    return float2(curve.x + t*(curve.y + t*(curve.z + t*curve.w)),
                  curve.y + t*(2.0*curve.z + 3.0*t*curve.w));
}

// Move along one oblique direction. The transverse coordinate stays fixed, so the
// longitudinal derivative is the full area Jacobian even where the strip bends.
float2 WoodlandBand(int2 baseCell, float2 position, int2 along, int shift, uint seed,
                    float gain, bool undo, out float stretch)
{
    const int2 across = int2(-along.y, along.x);
    const int2 chart = int2(baseCell.x*along.x + baseCell.y*along.y,
                            baseCell.x*across.x + baseCell.y*across.y);
    const int divisor = int(1u << shift);
    const float2 local = (float2(chart & (divisor - 1)) + float2(dot(position,(float2)along),
                                                                  dot(position,(float2)across))) / float(divisor);
    const int2 whole = chart >> shift;
    const float rowPart = frac(local.y);
    const int row = whole.y + (int)floor(local.y) - 1;
    const float3 weights = float3(0.5*(1.0-rowPart)*(1.0-rowPart), 0.5+rowPart*(1.0-rowPart), 0.5*rowPart*rowPart);
    const float bend = 0.30 * WoodlandKnot(0, row, seed ^ 0x3c6ef372u, weights);
    const float at = local.x + bend;
    const int column = whole.x + (int)floor(at);
    float t = frac(at);
    float4 knots;
    [unroll] for (int i=0; i<4; ++i)
        knots[i] = gain * WoodlandKnot(column+i-1, row, seed, weights);
    if (undo) {
        // The inverse can land at most one interval away. Reuse its three common controls.
        if (t < dot(knots.xyz, float3(1,4,1)/6.0)) {
            knots = float4(gain*WoodlandKnot(column-2,row,seed,weights), knots.xyz);
            t += 1.0;
        } else if (t > 1.0 + dot(knots.yzw, float3(1,4,1)/6.0)) {
            knots = float4(knots.yzw, gain*WoodlandKnot(column+3,row,seed,weights));
            t -= 1.0;
        }
    }
    const float4 curve = WoodlandCurve(knots);
    float source = saturate(t);
    if (undo) {
        [unroll] for (int n=0; n<4; ++n) {
            const float2 mapped = WoodlandValueSlope(curve,source);
            source = saturate(source - (mapped.x-t)/mapped.y);
        }
    }
    const float2 mapped = WoodlandValueSlope(curve,source);
    stretch = mapped.y;
    const float delta = undo ? source-t : mapped.x-source;
    return (float2)along * (float(divisor)/dot((float2)along,(float2)along) * delta);
}

// Cross two independent fields at different scales. Openings and groves emerge from
// local area change. No cell has an assigned centre, boundary or number of plants.
float3 WoodlandTransport(float3 seaQ, float3 up, float strength, float pixel, bool inverse, out float density)
{
    density = 1.0;
    const float3 a = abs(up);
    const uint axis = a.x >= a.y && a.x >= a.z ? 0u : a.y >= a.z ? 1u : 2u;
    const float lead = axis==0u ? a.x-max(a.y,a.z) : axis==1u ? a.y-max(a.z,a.x) : a.z-max(a.x,a.y);
    const bool grove = strength < 0.0;
    const int logSpan = grove ? 8 : 7;
    const float span = exp2(float(logSpan));
    const float gain = min(0.56, abs(strength)*(grove ? 0.60 : 0.46))
                     * smoothstep(0.0, 2.0*span, lead*faceParams.y);
    if (gain < 0.001 || pixel >= logSpan-0.65) return 0.0;

    uint3 globalCell; float3 w;
    LatticePoint(seaQ, (int)round(log2(detailOrigin.w))-logSpan, globalCell, w);
    const int2 cell = (int2)(axis==0u ? globalCell.yz : axis==1u ? globalCell.zx : globalCell.xy);
    const float2 uv = axis==0u ? w.yz : axis==1u ? w.zx : w.xy;
    const uint seed = 0x3271c8bdu + axis*0x27d4eb2du + (up[axis]<0.0 ? 0x165667b1u : 0u);
    // Forward compression concentrates the groves. Its inverse opens the deeper gaps in maquis.
    const bool undo = grove ? inverse : !inverse;
    float2 drift = 0.0;
    [loop] for (int bandIndex=0; bandIndex<2; ++bandIndex) {
        const bool fine = (bandIndex==1) != undo;
        const int2 along = fine ? int2(3,1) : int2(-2,3);
        // Physical wavelengths are 2/sqrt(10) and 4/sqrt(13) times the base span.
        const float wavelength = float(logSpan) + (fine ? -0.660964 : 0.149780);
        const float visible = 1.0-smoothstep(wavelength-3.0,wavelength-0.8,pixel);
        if (visible > 0.0) {
            float stretch;
            drift += WoodlandBand(cell,uv+drift,along,fine ? 1 : 2,seed ^ (fine ? 0xd1b54a35u : 0u),
                                  gain*visible,undo,stretch);
            density *= grove ? rcp(stretch) : stretch;
        }
    }
    drift *= span;
    const float3 step = axis==0u ? float3(0,drift.x,drift.y)
                      : axis==1u ? float3(drift.y,0,drift.x) : float3(drift.x,drift.y,0);
    const float3 missing = axis==0u ? float3(1,0,0) : axis==1u ? float3(0,1,0) : float3(0,0,1);
    return step - missing*(dot(step,up)/dot(missing,up));
}

// The terrain integrates optical depth rather than multiplying a cover that already saturates.
float WoodlandCover(float cover, float density)
{
    if (density == 1.0) return cover;
    return 1.0 - pow(max(1.0-saturate(cover),0.0001), density);
}
#endif
