// Shared review switches packed into Frame.taa.z. Keep the bit mask exactly representable in FP32.
#ifndef EXOLUNE_HABITAT_REVIEW_HLSLI
#define EXOLUNE_HABITAT_REVIEW_HLSLI
static const unsigned int SHORE_FILTER_FLAG = 1u << 21;
static const unsigned int BEACH_MATERIAL_FLAG = 1u << 22;
// Integer flags in Frame.detailAnchor.w, separate from the floating-point review word above.
static const unsigned int SHINGLE_RELIEF_FLAG = 1u;
static const unsigned int WOODLAND_LAYOUT_FLAG = 2u;
static const unsigned int SHINGLE_SORTING_FLAG = 4u;
static const unsigned int BIOME_DIVERSITY_FLAG = 8u;
static const unsigned int COLD_HABITAT_FLAG = 32u;
#ifdef __cplusplus
#include "CanopyOpticsLayout.hlsli"
enum class HabitatTrial { Off, Crowns, BankFilter, BeachMaterial, ShingleRelief, WoodlandLayout, ShingleSorting, Formations, AnnualCycle, TreeCycle, CanopyHandoff, ColdLandscape };
#endif
#endif
