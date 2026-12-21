#include "Planet.hlsli"
#include "Objects.hlsli"
#include "PlanetFoliageLod.hlsli"
#include "PlanetFoliageVisibility.hlsli"
#include "PlanetFoliageDepth.hlsli"
#include "PlanetFoliageReflection.hlsli"


StructuredBuffer<ObjectInstance> queues : register(t0);
ByteAddressBuffer arguments : register(t1);
Texture2D<float> hiZ : register(t2);
StructuredBuffer<CullModel> models : register(t3);
RWByteAddressBuffer visibility : register(u0);
RWByteAddressBuffer stats : register(u1);
cbuffer Dimensions : register(b1) { uint hiZWidth, hiZHeight, hiZMips, viewportWidth, viewportHeight; };
static const uint CAPACITY=PROXY_QUEUE_CAPACITY, AGGREGATE=FOLIAGE_AGGREGATE_COUNTS;

bool Hidden(float depth, float2 lo, float2 hi) {
    if (!hiZWidth || !hiZHeight || !hiZMips || !viewportWidth || !viewportHeight) return false;
    float2 padding=float2(taa.w/camRight.w,taa.w/camUp.w);
    lo-=padding; hi+=padding;
    float2 pixelLo=float2((lo.x*0.5+0.5)*viewportWidth,(0.5-hi.y*0.5)*viewportHeight)-2.0;
    float2 pixelHi=float2((hi.x*0.5+0.5)*viewportWidth,(0.5-lo.y*0.5)*viewportHeight)+2.0;
    if (!Finite2(pixelLo) || !Finite2(pixelHi) || any(pixelHi<pixelLo)) return false;
    const float2 viewport=float2(viewportWidth,viewportHeight);
    if (any(pixelHi<0.0) || any(pixelLo>=viewport)) return true;
    // Clip only the conservative, padded rectangle. Select the finest mip
    // whose four samples cover every pixel of the in-viewport footprint.
    uint2 p0=uint2(max(pixelLo,0.0)), p1=uint2(min(pixelHi,viewport-1.0));
    const uint2 span=p1-p0;
    uint mip=firstbithigh(max(1u,max(span.x,span.y)));
    p0>>=mip; p1>>=mip;
    if (any(p1-p0>1u)) { ++mip; p0>>=1; p1>>=1; }
    if (mip>=hiZMips) return false;
    uint2 dimensions=max(uint2(hiZWidth,hiZHeight)>>mip,1u);
    if (any(p1>=dimensions) || any(p1-p0>1)) return false;
    float d0=hiZ.Load(int3(p0,mip)), d1=hiZ.Load(int3(uint2(p1.x,p0.y),mip));
    float d2=hiZ.Load(int3(uint2(p0.x,p1.y),mip)), d3=hiZ.Load(int3(p1,mip));
    return AllFinite4(float4(d0,d1,d2,d3)) && min(min(d0,d1),min(d2,d3))>depth;
}

groupshared uint groupRejected;
// Each species starts on a group boundary so masked lanes still reach both barriers.
uint ProxyIndex(uint group, uint lane, out uint species) {
    const uint2 ends = arguments.Load2(FOLIAGE_HIZ_GROUP_ENDS);
    species = group < ends.x ? 0u : (group < ends.y ? 1u : 2u);
    const uint first = species == 0 ? 0u : (species == 1 ? ends.x : ends.y);
    return (group-first)*64u+lane;
}
[numthreads(64,1,1)]
void Cull(uint lane : SV_GroupIndex, uint3 group : SV_GroupID) {
    uint species;
    const uint index = ProxyIndex(group.x,lane,species);
    uint count=min(arguments.Load(AGGREGATE+(species*2+1)*4),CAPACITY);
    if (lane==0) groupRejected=0;
    GroupMemoryBarrierWithGroupSync();
    if (index<count) {
        ObjectInstance plant=queues[(species*2+1)*CAPACITY+index];
        uint model=FoliageModel(plant);
        float depth; float2 lo,hi;
        if (!ImpostorDepthBound(plant,models[model],depth,lo,hi)) depth=1.0;
        else if (Hidden(depth,lo,hi)) {
            depth=0.0;
            uint ignored; InterlockedAdd(groupRejected,1,ignored);
        }
        visibility.Store(ProxyDepthAddress(species,index),asuint(depth));
    }
    GroupMemoryBarrierWithGroupSync();
    if (lane==0 && index<count) {
        uint ignored;
        stats.InterlockedAdd(0,min(64u,count-index),ignored);
        if (groupRejected) stats.InterlockedAdd(4,groupRejected,ignored);
    }
}
