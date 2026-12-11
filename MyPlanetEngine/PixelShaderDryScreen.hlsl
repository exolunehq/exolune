// Dry inland screen-relief terrain (sea == 0, inland == 0, elevation > 50 m, !nearDetail):
// keeps fine normals, foliage/char shadows, snow glints; strips ocean/river/beach/wet-film work.
#define PIXEL_SCREEN_RELIEF
#define PIXEL_DRY_SURFACE
#include "PixelShader.hlsl"
