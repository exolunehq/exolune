#ifndef TROPICAL_FORMATION_HLSLI
#define TROPICAL_FORMATION_HLSLI
#include "HabitatReview.hlsli"

// Warm seasonal grassland and forest share a dry half-year. How much water arrives over the
// whole year separates them. v.aridity already includes local rain and ground temperature.
float2 TropicalFormationClimate(Materials m, Vegetation v)
{
    if (((uint)detailAnchor.w & BIOME_DIVERSITY_FLAG) == 0u || !GeneratedVegetationBank()) return 0.0;
    const float coolHalf = m.temperature - (2.0 / 3.14159265) * m.amplitude;
    const float warm = smoothstep(12.0,18.0,coolHalf) * smoothstep(17.0,21.0,m.temperature);
    const float dryBalance = 2.0 * v.aridity * min(m.warmHalfRain,1.0-m.warmHalfRain);
    // A wet growing season recruits these formations. Summer-dry maquis retains its own crown envelope.
    const float seasonal = warm * smoothstep(0.08,0.27,m.warmHalfRain-0.5)
                         * (1.0-smoothstep(0.64,0.99,dryBalance));
    const float open = smoothstep(0.28,0.50,v.aridity) * (1.0-smoothstep(0.85,1.32,v.aridity));
    return seasonal * float2(open,smoothstep(0.90,1.47,v.aridity));
}

// The existing stand field keeps groves within grassland and gaps within forest.
float2 TropicalStand(float2 climate, float stand)
{
    return climate * float2(1.0-stand,stand);
}

float TropicalCrownWidth(float2 formation)
{
    return 1.0 - 0.20 * formation.x;
}

// Open-grown trees have lower, flatter crowns. Beneath the seasonal overstorey the shorter
// individuals occupy a lower tier. Their original horizontal footprint is retained.
float TropicalTreeHeight(float2 formation, float relativeHeight)
{
    const float understory = 1.0 - smoothstep(0.52,0.98,relativeHeight);
    return 1.0 - 0.38 * formation.x - 0.42 * formation.y * understory;
}

float TropicalTreeArea(Vegetation v)
{
    const float width = TropicalCrownWidth(v.tropical);
    return lerp(width * width,1.0,v.conifer);
}

// Three line-of-sight samples retain their optical weights when their heights are mapped.
float3 TropicalSlabHeights(Vegetation v, float3 slabs)
{
    if (!any(v.tropical > 0.0)) return slabs;
    const float3 relative = slabs / max(v.height,0.01);
    const float2 broadleaf = v.tropical * (1.0-v.conifer);
    return slabs * float3(TropicalTreeHeight(broadleaf,relative.x),TropicalTreeHeight(broadleaf,relative.y),
                          TropicalTreeHeight(broadleaf,relative.z));
}

#endif
