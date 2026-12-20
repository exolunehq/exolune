#ifndef AIRLESS_ROCK_SHADOW_HLSLI
#define AIRLESS_ROCK_SHADOW_HLSLI

// Only the inner cascade covers impact debris. Use its exact footprint for
// both the lunar receiver and the hand-off from long to short contact rays.
float AirlessRockWeight(float3 pos,float distanceFromEye,out float4 clip) {
    clip=0;
    if(erosionMode.w==0u || foliageShadowInfo.x<.5) return 0;
    clip=mul(float4(pos,1),foliageSunShadow[0]);
    if(clip.z<=0 || clip.z>=1) return 0;
    const float edge=max(abs(clip.x),abs(clip.y));
    return (1-smoothstep(.82,.97,edge))*(1-smoothstep(30,43,distanceFromEye));
}

#endif
