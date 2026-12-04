#ifndef SHORE_VEGETATION_HLSLI
#define SHORE_VEGETATION_HLSLI
static const unsigned int SHORE_VEGETATION_FLAG = 1u << 17;
static const unsigned int ACTIVE_BEACH_FLAG = 1u << 18;
#ifdef __cplusplus
enum class ShoreReview { Off, Original, Habitat, PreviousBeach, ActiveBeach };
inline unsigned int ShoreFlags(ShoreReview mode)
{
    if (mode == ShoreReview::Original) return 0;
    if (mode == ShoreReview::PreviousBeach) return SHORE_VEGETATION_FLAG;
    return SHORE_VEGETATION_FLAG | ACTIVE_BEACH_FLAG;
}
#else
#include "RiverBank.hlsli"

bool ShoreVegetationEnabled() { return ((uint)(taa.z + 0.5) & SHORE_VEGETATION_FLAG) != 0u; }
bool ActiveBeachEnabled() { return ((uint)(taa.z + 0.5) & ACTIVE_BEACH_FLAG) != 0u; }

// Heights above mean sea level in metres. Only sites with marine support use this range.
static const float BEACH_BERM_FLOOR = 2.25;
static const float BEACH_ROOT_LIMIT = 7.5;
float ActiveBeachTop(Materials m)
{
    return min(1.45 * max(m.sandyShore.y, BEACH_BERM_FLOOR), 4.5);
}

struct ShoreHabitat
{
    float wash, dune, bar, active;
};

float RiverBarSupport(Materials m, float slope)
{
    return (1.0 - smoothstep(0.22, 0.65, slope)) * (1.0 - m.rock);
}

// Fraction of the dry surface below a marine height band. The sea covers the remaining part of a mixed pixel.
float BeachBelow(float lo, float hi, float elevation, float sigma)
{
    if (sigma <= 0.0) return hi > lo ? 1.0 - smoothstep(lo, hi, elevation) : (elevation < hi ? 1.0 : 0.0);
    return saturate(1.0 - SpreadStep(lo, hi, elevation, sigma) / max(LandShare(elevation, sigma), 1e-5));
}

ShoreHabitat ShoreAt(Materials m, float elevation, float slope, float barMobility, float3 upPlanet, float sigma)
{
    ShoreHabitat s = (ShoreHabitat)0;
    [branch] if (ShoreVegetationEnabled())
    {
        const float berm = max(m.sandyShore.y, 0.01);
        const float coast = m.sandyShore.z * smoothstep(0.01, 0.10, berm);
        s.wash = coast * BeachBelow(m.sandyShore.x, max(0.85 * berm, m.sandyShore.x + 0.01), elevation, sigma);
        s.dune = coast * BeachBelow(1.15 * berm, 2.7 * berm, elevation, sigma);
        s.bar = smoothstep(RIVER_BAR_LIMITS.x, RIVER_BAR_LIMITS.y, barMobility) * RiverBarSupport(m, slope);
        const float beachReach = BeachBelow(BEACH_ROOT_LIMIT, BEACH_ROOT_LIMIT, elevation, sigma);
        [branch] if (ActiveBeachEnabled() && beachReach > 0.0 && m.temperature > 0.0)
        {
            // The bay can be on either side of a spit. The local marine map cell supplies
            // regional context even where a one-metre ripple points the fetch inland.
            float marine = max(m.sandyShore.w, coast);
            [branch] if (marine < 0.95)
            {
                const float mapGround = planetMap.SampleLevel(materialSampler, upPlanet, MapLevel(upPlanet, 3000.0)).x;
                marine = max(marine, 1.0 - smoothstep(0.0, 10.0, mapGround));
            }
            const float sediment = smoothstep(0.0, 3.0, m.temperature)
                * (1.0 - smoothstep(0.42, 0.72, slope)) * (1.0 - smoothstep(0.22, 0.68, m.rock));
            const float beach = max(m.beach, m.shoreBands.x * sediment);
            const float shore = smoothstep(0.12, 0.48, max(beach, marine * sediment));
            // The upper dry beach remains mobile above the reach of individual waves.
            // Pioneer patches start on stabilising sand above the crest.
            const float dryTop = ActiveBeachTop(m);
            const float mobile = BeachBelow(dryTop, min(dryTop + 1.35, BEACH_ROOT_LIMIT), elevation, sigma);
            s.active = max(beachReach * smoothstep(0.16, 0.50, beach), shore * mobile);
            const float dune = shore * BeachBelow(dryTop + 1.0, BEACH_ROOT_LIMIT, elevation, sigma);
            s.dune = max(s.dune, max(s.active, dune));
        }
    }
    return s;
}

ShoreHabitat ShoreAt(Materials m, float elevation, float slope, float barMobility, float3 upPlanet)
{
    return ShoreAt(m, elevation, slope, barMobility, upPlanet, 0.0);
}

float MarineSedimentCover(Materials m, ShoreHabitat shore)
{
    return max(m.beach, max(shore.active, 0.75 * shore.dune));
}

float EstablishedShoreCover(ShoreHabitat s)
{
    return (1.0 - s.dune) * (1.0 - s.bar);
}

float ShoreTuftShare(ShoreHabitat s, float patch)
{
    const float pioneers = 0.07 + 0.29 * smoothstep(-0.15, 0.20, patch);
    return (1.0 - max(s.wash, s.active)) * lerp(1.0, pioneers, s.dune) * (1.0 - s.bar);
}

float3 ShoreSubstrate(float3 soil, float3 sand, float3 gravel, ShoreHabitat s)
{
    return lerp(lerp(soil, sand, max(s.active, 0.75 * s.dune)), gravel, s.bar);
}
#endif
#endif
