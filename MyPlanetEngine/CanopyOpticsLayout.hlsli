#ifndef EXOLUNE_CANOPY_OPTICS_LAYOUT
#define EXOLUNE_CANOPY_OPTICS_LAYOUT
// Three elevation bands from horizontal to overhead for each catalogue pool and illumination component.
// The phase axis runs from full drought through annual foliage to full cold dormancy.
#define OPTICS_PHASES 33
#define OPTICS_ELEVATIONS 3
#define OPTICS_FAMILIES 6
#define OPTICS_MAQUIS 12
#define OPTICS_MONSOON 13
#define OPTICS_HERBS 14
#define OPTICS_POOLS 15
#define OPTICS_DEPTH (OPTICS_POOLS*2*OPTICS_ELEVATIONS)
#define OPTICS_STEM_DENSITY 1.47f
#define CANOPY_HANDOFF_FLAG 16u
#ifdef __cplusplus
namespace CrownKernel {
#endif
// A dispersed set of Lambertian leaf normals has a mean cosine of one quarter.
// The back hemisphere transmits through leaves with the same pigment filter as the individual crowns.
inline float CrownBeamGain(float leaf,unsigned int c) {
    const float transmission = c==0 ? 1.28f : c==1 ? 1.46f : 0.50f;
    return 0.25f*(1.0f+0.84f*0.65f*leaf*transmission);
}
inline float CrownSkyGain(float normalUp) { return 0.5f+0.5f*normalUp; }
#ifdef __cplusplus
}
#else
bool CanopyHandoffEnabled() { return ((uint)detailAnchor.w & CANOPY_HANDOFF_FLAG)!=0u; }
#endif
#endif
