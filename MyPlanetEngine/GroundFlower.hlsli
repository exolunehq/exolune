#ifndef EXOLUNE_GROUND_FLOWER
#define EXOLUNE_GROUND_FLOWER
#define GROUND_FLOWER_FLAG 128u
#define GROUND_FLOWER_LEVEL_BIT 0x80000000u
// UV bands in the authored woodland flower: stems, basal leaves, petals, centre.
#define FLOWER_HEAD_U 0.5f
#ifdef __cplusplus
#include <algorithm>
#include <cmath>
namespace GroundFlower {
inline float FlowerStep(float a,float b,float x) {
    const float t=std::max(0.0f,std::min(1.0f,(x-a)/(b-a)));
    return t*t*(3.0f-2.0f*t);
}
#else
#define FlowerStep smoothstep
#endif

// The stem band runs vertically from .08 at the root to .92 at the flower.
// Retain the section within the basal leaves when the upper flower stalk recedes.
inline bool FlowerOrganHidden(float u,float v) {
    return u>=FLOWER_HEAD_U || (u<0.25f && v>0.46f);
}

// The northern late-spring wave peaks 55 days after the equinox. Local warmth can delay opening.
inline float FloweringShare(float annualC,float amplitude,float sinLat,float northWarmth,float northSpring) {
    const float hemisphere=2.0f*FlowerStep(-0.12f,0.12f,sinLat)-1.0f;
    const float temperature=annualC+amplitude*hemisphere*northWarmth;
    const float suitable=FlowerStep(3.0f,10.0f,temperature)*(1.0f-FlowerStep(24.0f,32.0f,temperature));
    const float seasonal=FlowerStep(0.03f,0.25f,abs(sinLat))*FlowerStep(1.0f,4.0f,amplitude);
    const float spring=FlowerStep(0.22f,0.80f,hemisphere*northSpring);
    return suitable*(0.6f+seasonal*(spring-0.6f));
}
#ifdef __cplusplus
}
#else
#undef FlowerStep
// Shrubs carry an integer climate family. Only the scattered copy of a closed violet adds half a unit.
bool FlowerClosed(float family) { return frac(family)>0.25f; }
#endif
#endif
