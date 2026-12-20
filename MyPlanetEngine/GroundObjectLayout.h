// Shared shape strides, placement ranges and indirect offsets for CPU uploads and GPU draws.
#ifndef GROUND_OBJECT_LAYOUT_H
#define GROUND_OBJECT_LAYOUT_H
static const unsigned int ROCK_VARIANTS = 8, ROCK_VERTICES = 642;
static const unsigned int TUFT_VARIANTS = 16, TUFT_BLADES = 64, TUFT_BLADE_VERTS = 9, TUFT_VERTICES = TUFT_BLADES * TUFT_BLADE_VERTS;
static const unsigned int DEADWOOD_VARIANTS = 8, DEADWOOD_VERTICES = 960;
static const unsigned int OUTCROP_VARIANTS = 16, OUTCROP_BLOCKS = 1, OUTCROP_VERTICES = 14400;
static const unsigned int CLASS_CAPACITY = 262144, DEADWOOD_CAPACITY = 16384, OUTCROP_CAPACITY = 16384;
static const unsigned int COUNT_DEADWOOD = 40, DEADWOOD_ARGUMENTS = 41;
static const unsigned int COUNT_OUTCROPS = 46, OUTCROP_ARGUMENTS = 47;
static const unsigned int PLANT_CLASSIFY_DISPATCH = OUTCROP_ARGUMENTS + 5;
static const unsigned int MEADOW_GROUPS_DRAWN = PLANT_CLASSIFY_DISPATCH + 3;
static const unsigned int TUFT_PREP_DISPATCH = MEADOW_GROUPS_DRAWN + 1;
static const unsigned int PLANT_SCRATCH_COUNT = TUFT_PREP_DISPATCH + 3;
// Driving on a moon appends a count and up to 256 camera-relative rocks
// (xyz, size, seed) to the same asynchronous readback. Offsets in uints.
static const unsigned int ROVER_ROCK_FLAG = 8, ROVER_ROCK_COUNT = PLANT_SCRATCH_COUNT + 1;
static const unsigned int ROVER_ROCK_CAPACITY = 256, ROVER_ROCK_STRIDE = 5;
static const unsigned int ROVER_ROCK_END = ROVER_ROCK_COUNT + 1 + ROVER_ROCK_STRIDE * ROVER_ROCK_CAPACITY;
static const float AIRLESS_ROCK_BURIAL = .18f;
static const unsigned int MEADOW_GROUP_BLADES = 4, MEADOW_GROUPS = TUFT_BLADES / MEADOW_GROUP_BLADES;
static const unsigned int MEADOW_SHAPES = 4;
static const unsigned int MEADOW_SUPPORT_BASE = 4 * CLASS_CAPACITY + DEADWOOD_CAPACITY + OUTCROP_CAPACITY;
static const unsigned int GROUND_OBJECT_WINDOW = 256;
static const int STONE_FIRST_OCTAVE = -5, STONE_LAST_OCTAVE = 1;
static const int TUFT_FIRST_OCTAVE = -3, TUFT_LAST_OCTAVE = -1;
static const int WOOD_FIRST_OCTAVE = -1, WOOD_LAST_OCTAVE = 1;
static const int OUTCROP_FIRST_OCTAVE = 2, OUTCROP_LAST_OCTAVE = 4;
static const float ROCK_MAX_CELLS = 1.5f, TUFT_MAX_CELLS = 4.5f, TUFT_MAX_WIDTH_SCALE = 1.24f, OUTCROP_MAX_CELLS = 4.0f;
#endif
