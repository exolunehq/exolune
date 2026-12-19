// Shared surface impact material classification for City raycasts, EM ballistics, VFX, and WorldAudio.
#pragma once
#include <cstdint>

enum class EmImpactMaterial : uint8_t {
    Stone = 0, // concrete, paving, tile, rock, masonry
    Metal,     // shuttle hull, steel/titanium/bronze frames, beams
    Wood,      // timber, slats, furniture
    Glass,     // architectural glazing, pressurized dome panes
    Dirt,      // soil, gravel, loose earth
    Grass,     // turf, meadow, vegetated soil
    Sand,      // desert or beach sand
    Snow,      // snowpack or alpine crust
    Water,     // ocean, rivers, lakes, garden water
    Regolith,  // airless lunar rock & regolith
    Count
};
