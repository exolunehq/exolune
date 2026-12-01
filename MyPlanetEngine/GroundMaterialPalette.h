// Shared by the GPU tile generator, surface shaders and the CPU scan loader.
// Each tile spans an integer fraction of the 64 m planetary texture anchor.
#ifndef GROUND_MATERIAL_PALETTE_H
#define GROUND_MATERIAL_PALETTE_H
static const unsigned int MATERIAL_SAND = 0, MATERIAL_ROCK = 1, MATERIAL_SCREE = 2, MATERIAL_FINE = 3;
static const unsigned int MATERIAL_ROCK_TOP = 6, MATERIAL_BASALT = 7, MATERIAL_GRANITE = 8, MATERIAL_SANDSTONE = 9;
static const unsigned int MATERIAL_LITTER = 10, MATERIAL_COBBLE = 11, MATERIAL_SOIL = 12, MATERIAL_SNOW = 13;
static const unsigned int MATERIAL_SNOW_CLEAN = 14, MATERIAL_FINE_SNOW = 15;
static const unsigned int GROUND_MATERIAL_COUNT = 16;
static const float SAND_TILE = 64.0f / 24.0f, ROCK_TILE = 64.0f / 5.0f, SCREE_TILE = 4.0f;
static const float FINE_TILE = 1.0f, ROCK_TOP_TILE = 64.0f / 3.0f;
static const float TILES[GROUND_MATERIAL_COUNT] = {
    SAND_TILE, ROCK_TILE, SCREE_TILE, FINE_TILE, FINE_TILE, FINE_TILE, ROCK_TOP_TILE,
    4.0f, 8.0f, 4.0f, 2.0f, SAND_TILE, SAND_TILE, 4.0f, 4.0f, FINE_TILE
};
static const float HEIGHT_RANGE[GROUND_MATERIAL_COUNT] = {
    0.06f, 0.60f, 0.30f, 0.01f, 0.01f, 0.02f, 0.60f,
    0.40f, 0.55f, 0.42f, 0.05f, 0.16f, 0.08f, 0.12f, 0.14f, 0.012f
};
#endif
