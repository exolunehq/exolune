// Mid-distance terrain pixel shader permutation (footprint >= 8.5 m and distance >= 2 km):
// omits strictly sub-pixel <= 8 m textures/flora/glints/foliage+char shadows while preserving RockSurface, DetailBands,
// crowns, StrataColumn, crustLocal, FilterStand, city/ship shadows, and full ocean/inland water.
#define PIXEL_SCREEN_RELIEF
#define PIXEL_MID_TERRAIN
#include "PixelShader.hlsl"
