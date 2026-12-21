// Opaque city draw packets against the current frame's reversed-Z pyramid.
// A level stores the minimum over the entire tile. An empty pixel keeps
// the whole tile from hiding a building.
#include "Planet.hlsli"
#include "City.hlsli"

struct Packet {
    float3 centre; uint first;
    float3 extent; uint count;
    uint startIndex, indexCount;
    uint2 destination;
};
StructuredBuffer<Packet> packets : register(t0);
Texture2D<float> depthPyramid : register(t1);
RWStructuredBuffer<CityInstance> survivors : register(u0);
RWByteAddressBuffer commands : register(u1);
cbuffer Dimensions : register(b1) {
    uint pyramidWidth, pyramidHeight, pyramidMips, screenWidth, screenHeight;
};

bool CityFinite(float4 v) {
    return all((asuint(v) & 0x7f800000u) != 0x7f800000u);
}

bool CityHidden(Packet p, CityInstance inst) {
    // Joint transforms can reach outside the static envelope.
    if (inst.detail.w > 0) return false;
    const float scale = inst.propLight.w > 0 ? inst.propLight.w : 1;
    float s,c;
    sincos(inst.originYaw.w,s,c);
    const float3 centre = CityRotate(p.centre*scale,inst.originYaw.w)+inst.originYaw.xyz;
    float3 extent = scale * float3(abs(c)*p.extent.xy+abs(s)*p.extent.yx,p.extent.z);

    // As in City::WorldBounds, expand by the largest possible displacement
    // of CityBend over the whole box. The bent corners alone are insufficient.
    const float3 reach = abs(centre)+extent;
    const float radius = cityCamera.w;
    const float curve = dot(reach.xy,reach.xy)/(2*radius*radius);
    extent.xy += .10+reach.xy*(reach.z/radius+curve);
    extent.z += .10+(radius+reach.z)*curve;

    float2 lo = 1e20, hi = -1e20;
    float nearest = 0;
    [unroll] for (uint k=0; k<8; ++k) {
        const float3 side = float3((k&1u)?1:-1,(k&2u)?1:-1,(k&4u)?1:-1);
        const float3 pos = mul(float4(centre+extent*side,1),cityModel).xyz;
        const float4 clipPos = mul(float4(pos,1),viewProj);
        // Keep the entire object if the box touches or crosses the near plane.
        if (!CityFinite(clipPos) || clipPos.w<=0 || clipPos.z>=clipPos.w || clipPos.z<=0) return false;
        const float3 ndc = clipPos.xyz/clipPos.w;
        lo = min(lo,ndc.xy);
        hi = max(hi,ndc.xy);
        nearest = max(nearest,ndc.z);
    }
    const float2 screen = float2(screenWidth,screenHeight);
    const float2 lower = floor((float2(lo.x,-hi.y)*.5+.5)*screen)-2;
    const float2 upper = floor((float2(hi.x,-lo.y)*.5+.5)*screen)+2;
    if (!CityFinite(float4(lower,upper)) || any(lower>upper) || any(lower>=screen) || any(upper<0)) return false;
    const uint2 first = uint2(max(lower,0));
    const uint2 last = uint2(min(upper,screen-1));
    const uint2 span = last-first+1u;
    // Cover every overlapped tile. A finer level than the usual 2x2 test
    // keeps sloping terrain from being lost to empty neighbouring blocks.
    const uint mip = uint(max(0.,ceil(log2(float(max(span.x,span.y))))-2.));
    if (mip>=pyramidMips) return false;
    const uint2 a = first>>mip, b = last>>mip;
    if (any(b>=max(uint2(pyramidWidth,pyramidHeight)>>mip,1u)) || any(b-a>4u)) return false;
    const float limit = nearest*1.0001;
    [loop] for (uint y=a.y; y<=b.y; ++y)
        [loop] for (uint x=a.x; x<=b.x; ++x) {
            float depth = depthPyramid.Load(int3(x,y,mip));
            if ((asuint(depth)&0x7f800000u)==0x7f800000u || depth<=limit) return false;
        }
    return true;
}

groupshared uint live;
[numthreads(32,1,1)]
void main(uint lane:SV_GroupIndex,uint3 group:SV_GroupID) {
    Packet packet=packets[group.x];
    if (lane==0) live=0;
    GroupMemoryBarrierWithGroupSync();
    uint bit=1u<<lane;
    CityInstance inst=(CityInstance)0;
    if (lane<packet.count) {
        inst=cityInstances[packet.first+lane];
        if (!CityHidden(packet,inst)) InterlockedOr(live,bit);
    }
    GroupMemoryBarrierWithGroupSync();
    // Stable prefix, independent of wave size. One packet never writes
    // another's instances. Transparent draws keep the original input.
    if (live&bit) survivors[packet.first+countbits(live&(bit-1u))]=inst;
    if (lane==0) {
        // Root parameter 3 (64-bit GPU VA), DrawIndexed, one pad word.
        commands.Store4(group.x*32,uint4(packet.destination,packet.indexCount,countbits(live)));
        commands.Store4(group.x*32+16,uint4(packet.startIndex,0,0,0));
    }
}
