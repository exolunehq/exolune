// Rock beds. The renderer and the contact research fixture use the same stratigraphy.
// A bed coordinate counts strata along height minus a regional shift (TerrainCornice.hlsli).
#ifndef TERRAIN_BED_PROFILE_HLSLI
#define TERRAIN_BED_PROFILE_HLSLI
#include "TerrainFoldSettings.h"
#ifdef __cplusplus
#define CORNICE_OUT(type) type&
typedef unsigned uint;
#else
#define CORNICE_OUT(type) out type
#endif

float CorniceBedLens(float fold, float joint)
{
    return smoothstep(-0.32f, 0.42f, joint + 0.35f * fold);
}

// Monotonic: beds are 5 to 16 m thick instead of a fixed 8 m period. rate = d coordinate / d height.
float CorniceBedCoordinate(float relative, CORNICE_OUT(float) rate)
{
    const float u = relative / 8.0f;
    const float a = 2.576106f * u + 1.3f, b = 1.445133f * u + 4.1f; // 2pi*0.41, 2pi*0.23
    rate = (1.0f + 0.334894f * cos(a) + 0.130062f * cos(b)) / 8.0f;
    return u + 0.13f * sin(a) + 0.09f * sin(b);
}

float CorniceBedHash(float bed, uint salt)
{
    uint h = (uint)(int)bed * 747796405u + salt * 2891336453u;
    h ^= h >> 16; h *= 0x7feb352du; h ^= h >> 15; h *= 0x846ca68bu; h ^= h >> 16;
    return (float)(h & 0xffffffu) / 16777216.0f;
}

// The soft share of one bed: about two beds in five are hard and keep no recess,
// the others recess by 50 to 100 % from a top that varies by bed. slope = d soft / d height.
float CorniceBedSoft(float relative, CORNICE_OUT(float) slope)
{
    float rate;
    const float coordinate = CorniceBedCoordinate(relative, rate);
    const float bed = floor(coordinate), phase = coordinate - bed;
    const float strength = smoothstep(0.38f, 0.55f, CorniceBedHash(bed, 1u)) * (0.5f + 0.5f * CorniceBedHash(bed, 2u));
    const float top = 0.06f + 0.16f * CorniceBedHash(bed, 3u);
    const float t = min(max((phase - top) / 0.27f, 0.0f), 1.0f);
    const float s = min(max((phase - 0.58f) / 0.14f, 0.0f), 1.0f);
    const float rise = t * t * (3.0f - 2.0f * t), fall = 1.0f - s * s * (3.0f - 2.0f * s);
    slope = strength * rate * (6.0f * t * (1.0f - t) / 0.27f * fall - rise * 6.0f * s * (1.0f - s) / 0.14f);
    return strength * rise * fall;
}

// Inward travel share for the near mesh and both contact probes.
float CorniceSoftLayer(float relative, float lens)
{
    float unused;
    return CorniceBedSoft(relative, unused) * lens;
}

float CorniceBedTravel(float elevation, float waterLevel, float bank, float slope,
                       float curvature, float layer)
{
    const float dry = smoothstep(2.0f, 7.0f, elevation - max(0.0f, waterLevel)) * (1.0f - bank);
    const float weight = dry * smoothstep(0.65f, 1.20f, slope);
    // A radius-of-curvature bound protects tightly curved parts of the parent surface.
    return min(TERRAIN_FOLD_REACH, 0.35f / max(curvature, 1e-9f)) * weight * layer;
}

float CorniceBedRetreat(float elevation, float waterLevel, float bank, float slope,
                        float curvature, float shift, float lens)
{
    return CorniceBedTravel(elevation, waterLevel, bank, slope, curvature, CorniceSoftLayer(elevation - shift, lens));
}
#endif
