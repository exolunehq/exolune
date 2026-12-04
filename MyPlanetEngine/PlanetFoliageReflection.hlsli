#ifndef PLANET_FOLIAGE_REFLECTION_HLSLI
#define PLANET_FOLIAGE_REFLECTION_HLSLI
#include "FoliageCatalog.hlsli"

// Three uints select the two spans of the existing species proxy queue:
// ordinary impostors, followed by plants represented only by a mesh on screen.
// One DRAW_INDEXED follows those constants. Its instance count is at byte 16.
#define FOLIAGE_REFLECTION_STRIDE 32u
#define FOLIAGE_REFLECTION_ARGS FOLIAGE_COUNTER_BYTES
#define FOLIAGE_REFLECTION_CURSORS (FOLIAGE_REFLECTION_ARGS + FOLIAGE_MAX_MODELS * FOLIAGE_REFLECTION_STRIDE)
#define FOLIAGE_REFLECTION_BYTES (FOLIAGE_REFLECTION_CURSORS + FOLIAGE_MAX_MODELS * 4u)
#define FOLIAGE_HIZ_DISPATCH FOLIAGE_REFLECTION_BYTES
#define FOLIAGE_HIZ_GROUP_ENDS (FOLIAGE_HIZ_DISPATCH + 12u)
#define FOLIAGE_ARGUMENT_BYTES (FOLIAGE_HIZ_GROUP_ENDS + 8u)
#endif
