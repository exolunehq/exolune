// Dry inland ring pixel shader permutation (fineWeight == 0, sea == 0, outside foliage/char shadow, footprint >= 0.05 m):
// skips fine normal/water sampling, ocean/river/beach/wet-film work, foliage/char shadow PCF, meadow resolved, and snow glints
// while preserving full surface detail, RockSurface, IntegrateForestTiles, FilterStand, StrataColumn, ForestEdgeVisibility, city/ship shadows.
#define PIXEL_SCREEN_RELIEF
#define PIXEL_DRY_RING
#define PIXEL_DRY_SURFACE
#include "PixelShader.hlsl"
