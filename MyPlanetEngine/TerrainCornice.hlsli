// The physical profile of a dry rock bed. Both contact probes and the drawn terrain
// sample the planet's gradient lattice in metres. The cell is the sampling pitch.
#ifndef TERRAIN_CORNICE_HLSLI
#define TERRAIN_CORNICE_HLSLI
#include "TerrainBedProfile.hlsli"

float CorniceBand(float period, float pitch)
{
    return 1.0 - smoothstep(period / 12.0, period / 8.0, pitch);
}

// Split the unit direction before converting the fractional coordinates to float.
// This also works for the flight and walking shaders, which have no camera anchor.
float CorniceNoise(double3 direction, float metres, uint seed)
{
    const double3 p = direction * ((double)(1000.0 * PLANET_RADIUS_KM) / (double)metres);
    const int3 nearCell = (int3)p;
    const float3 remainder = (float3)(p - (double3)nearCell);
    const int3 offset = (int3)floor(remainder);
    return RlGradientNoise(nearCell + offset, remainder - (float3)offset, seed, true);
}

// Where the beds lie and where they show, shared by every pass that draws or probes them.
// Beds dip and bend regionally (about 5 degrees over kilometres, a few metres over 200 m),
// and appear in lenses of varied length within patchy outcrops, not on every steep slope.
struct CorniceBed { float shift, lens; };
CorniceBed CorniceBedAt(double3 direction)
{
    const uint seed = (uint)PLANET_SEED * 4096u + 8u * 64u;
    const float fold = CorniceNoise(direction, 32.0, seed);
    const float joint = 0.35 * CorniceNoise(direction, 12.0, seed + 1u) + 0.75 * CorniceNoise(direction, 60.0, seed + 2u);
    CorniceBed bed;
    bed.shift = 2.4 * fold + 6.0 * CorniceNoise(direction, 190.0, seed + 3u) + 80.0 * CorniceNoise(direction, 1800.0, seed + 4u);
    bed.lens = CorniceBedLens(fold, joint) * smoothstep(-0.2, 0.3, CorniceNoise(direction, 420.0, seed + 5u));
    return bed;
}

float CorniceHeight(double3 direction, float elevation, float slope, float cell)
{
    // Along a steep face, one horizontal cell can cross several vertical beds.
    const float pitch = cell * max(1.0, slope + 0.35);
    const float band = CorniceBand(8.0, pitch);
    [branch] if (band <= 0.0) return 0.0;
    const CorniceBed bed = CorniceBedAt(direction);
    float unused;
    // The radial stand-in for the fold: the same recess, in phase with it, about a
    // near-zero mean so it adds no band of its own. -0.32 m <= height <= 0.13 m.
    return bed.lens * band * 0.45 * (0.3 - CorniceBedSoft(elevation - bed.shift, unused));
}

#endif
