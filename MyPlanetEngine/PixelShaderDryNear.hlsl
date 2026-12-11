// Dry inland near terrain (sea == 0, inland == 0, elevation > 50 m, near detail):
// keeps full near detail, fine normals, foliage/char shadows, snow glints; strips ocean/river/beach/wet-film work.
#define PIXEL_SCREEN_RELIEF
#define PIXEL_NEAR_DETAIL
#define PIXEL_DRY_SURFACE
#include "PixelShader.hlsl"
