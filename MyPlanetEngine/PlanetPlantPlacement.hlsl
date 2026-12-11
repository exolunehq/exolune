// Lean plant tile placement pass: zero ReliefElevation copies; cache misses are resolved in full waves by PlanetPlantGround.
#define PLANET_STABLE_PLANTS
#define PLANT_DEFER_EXACT_GROUND
#include "ObjectPlacement.hlsl"
