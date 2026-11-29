#ifndef WATER_GUARD_PROJECTION_H
#define WATER_GUARD_PROJECTION_H

// The main view and its lower-resolution extension share the same pinhole and radial depth.
static const float WaterGuardScaleX = 1.65f;
static const float WaterGuardScaleY = 2.25f;
static const float WaterReflectionDistance = 2200.0f;
static const float WaterReflectionTravel = 1900.0f;
static const float WaterGuardReach = WaterReflectionDistance + WaterReflectionTravel + 100.0f;
static const unsigned int WaterGuardStride = 4;

#endif
