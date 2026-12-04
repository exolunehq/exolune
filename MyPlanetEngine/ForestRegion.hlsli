// Regional woody associations for the installed FOLBIO03 bank. The existing regional field
// spans 262–2097 km. Its two associations meet gradually, with local companions in each stand.
#ifndef FOREST_REGION_HLSLI
#define FOREST_REGION_HLSLI
#include "HabitatReview.hlsli"

bool RegionalForestsEnabled()
{
    return GeneratedVegetationBank() && ((uint)detailAnchor.w & BIOME_DIVERSITY_FLAG) != 0u;
}

float ForestRegionRecruitment(float aridity)
{
    return 0.88 * smoothstep(0.90, 1.30, aridity);
}

float ForestRegionMix(float regional, float stand)
{
    return smoothstep(-0.19, 0.19, regional + 0.16 * stand);
}

// Change only the canopy contribution of unresolved plants. Coefficients are (B-A)/(B+A)
// of the two region mixtures, measured in linear RGB over covered texels of the installed impostors.
// Explicit plants retain the materials of their meshes and their own impostors.
float3 ForestRegionCanopy(Materials m, float3 species, float aridity)
{
    if (!RegionalForestsEnabled()) return 1.0;
    const float warm = smoothstep(16.0, 24.0, m.temperature) * smoothstep(0.55, 1.05, aridity);
    const float3 broad = lerp(float3(-0.1440, -0.1750, -0.1509), float3(0.0298, 0.0066, -0.0246), warm);
    const float3 under = lerp(float3(0.0864, 0.0096, 0.0803), float3(-0.0413, -0.0419, 0.0483), warm);
    const float3 response = species.x * float3(-0.1339, -0.1374, -0.3458) + species.y * broad
                          + species.z * smoothstep(5.0, 9.0, m.temperature) * under;
    return 1.0 + ForestRegionRecruitment(aridity) * (2.0 * ForestRegionMix(m.regional.z, 0.0) - 1.0) * response;
}
#endif
