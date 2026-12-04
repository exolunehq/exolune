#ifndef EXOLUNE_CROWN_ADMISSION
#define EXOLUNE_CROWN_ADMISSION
#include "CanopyOpticsLayout.hlsli"
// The original rank still admits the same roots. A newly admitted plant acquires optical area over part of that band.
float CrownAdmission(float fade,float rank) {
    return smoothstep(0.0,max(min(0.32,1.0-fade),1e-5),fade-rank);
}
float MeanCrownAdmission(float fade) {
    const float width=min(0.32,1.0-fade);
    const float t=saturate(fade/max(width,1e-5));
    // Integral of smoothstep((fade-rank)/width) over the uniformly distributed admission ranks.
    return max(0.0,fade-width)+width*t*t*t*(1.0-0.5*t);
}
// Below half a reference-model tag, exact even for the last role in FOLBIO03.
float StoreCrownAdmission(float model,float visibility) {
    return model+round((1.0-visibility)*255.0)/65536.0;
}
uint CrownAdmissionByte(float model) { return 255u-(uint)round(frac(model*128.0)*512.0); }
// Only partially admitted draw copies pack the legacy trunk burial and optical coverage.
float PackCrownBurial(float burial,uint amount) {
    return amount==255u ? burial : -float((f32tof16(burial)<<8u)|amount);
}
float CrownBurial(float v) { return v>=0.0 ? v : f16tof32(((uint)(-v))>>8u); }
float CrownPresence(float v) { return v>=0.0 ? 1.0 : float(((uint)(-v))&255u)/255.0; }
float CrownScreenRank(uint2 p,uint seed) {
    p+=uint2(seed,seed>>4);
    const uint x=p.x^p.y;
    uint order=((x&1u)<<5u)|((p.y&1u)<<4u)|((x&2u)<<2u)|((p.y&2u)<<1u)|((x&4u)>>1u)|((p.y&4u)>>2u);
    return (float(order)+0.5)/64.0;
}
#endif
