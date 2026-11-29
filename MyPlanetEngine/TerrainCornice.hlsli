// The physical profile of a dry rock bed. Both contact probes and the drawn terrain
// sample the planet's gradient lattice in metres. The cell is the sampling pitch.
#ifndef TERRAIN_CORNICE_HLSLI
#define TERRAIN_CORNICE_HLSLI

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

float CorniceHeight(double3 direction, float elevation, float slope, float cell)
{
    // Along a steep face, one horizontal cell can cross several vertical beds.
    const float pitch = cell * max(1.0, slope + 0.35);
    const float bed = CorniceBand(8.0, pitch);
    [branch] if (bed <= 0.0) return 0.0;

    const uint seed = (uint)PLANET_SEED * 4096u + 8u * 64u;
    const float fold = CorniceNoise(direction, 32.0, seed);
    const float joint = CorniceNoise(direction, 12.0, seed + 1u);
    const float lens = smoothstep(-0.32, 0.42, joint + 0.35 * fold);
    const float phase = 6.283185307 * frac((elevation - 2.4 * fold) / 8.0);
    // A hard lip and a softer recess with zero mean through a bed. Its shorter
    // harmonic leaves the geometry first as the cell grows. |height| <= 0.48 m.
    return lens * (0.38 * bed * sin(phase) - 0.10 * CorniceBand(4.0, pitch) * sin(2.0 * phase));
}

#endif
