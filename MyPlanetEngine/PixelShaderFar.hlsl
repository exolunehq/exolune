// Far terrain pixel shader permutation (footprint >= 43 m and distance >= 10 km):
// omits close-range material textures, near-field plants/meadow/moss/shadows while preserving
// full planetary atmosphere, climate, vegetation optics, strata columns, GRASS_BANDS, aerial detail, and sea.
#define PIXEL_SCREEN_RELIEF
#define PIXEL_FAR_TERRAIN
#include "PixelShader.hlsl"
