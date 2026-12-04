#ifndef EXOLUNE_TREE_SEASON_KERNELS
#define EXOLUNE_TREE_SEASON_KERNELS
#define TREE_ACACIA 1u
#define TREE_BUSHWILLOW 2u
#define TREE_OAK 3u
#define WOODY_COLD_DECIDUOUS 4u
#define TREE_KAPOK 5u
#ifdef __cplusplus
#include <algorithm>
#include <cmath>
namespace TreeKernel {
inline float curve(float a,float b,float x) {
    const float t=std::max(0.0f,std::min(1.0f,(x-a)/(b-a)));
    return t*t*(3.0f-2.0f*t);
}
#else
#define curve smoothstep
#endif
inline float TreeHabitState(unsigned int habit,float cold,float dry) {
    if (habit==WOODY_COLD_DECIDUOUS) return cold;
    if (habit==TREE_OAK) return 0.92f*cold;
    if (habit==TREE_ACACIA) return -0.70f*dry;
    if (habit==TREE_BUSHWILLOW || habit==TREE_KAPOK) return -0.94f*dry;
    return 0.0f;
}
inline float TreeLeafLoss(float state) { return 0.91f*curve(0.12f,1.0f,abs(state)); }
inline float TreePigmentAmount(float state) { return curve(0.02f,0.82f,abs(state)); }
inline float TreePigmentRatio(float state,unsigned int channel) {
    if (state<0.0f) return channel==0 ? 1.26f : channel==1 ? 0.96f : 0.49f;
    return channel==0 ? 1.51f : channel==1 ? 0.83f : 0.36f;
}
#ifdef __cplusplus
}
#else
#undef curve
#endif
#endif
