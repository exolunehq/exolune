// Sweep the physical source triangles or reduce a placement column. Each source vertex
// belongs to the current flight request and is shared between neighbouring tiles.
#include "FlightProbe.hlsli"
#include "FlightColumn.hlsli"
StructuredBuffer<float4> vertices : register(t0);
RWStructuredBuffer<float4> contacts : register(u0); // fraction, outward normal in the probe's local frame
groupshared float3 patch[33*33];
groupshared float4 candidates[64];
groupshared FlightAirProbe recovery[64];
groupshared uint invalid;

FlightAirProbe RecoveryFace(float3 a,float3 b,float3 c,float radius,float anchor) {
    const float3 lo=min(a,min(b,c)),hi=max(a,max(b,c));
    if (lo.x>radius || lo.y>radius || hi.x < -radius || hi.y < -radius) return FlightAirEmpty();
    const FlightColumnBand band=FlightColumnTriangle(a,b,c,float3(0,0,1),lo.z-radius-1,hi.z+radius+1,radius);
    return FlightAirBand(band,anchor);
}

[numthreads(64,1,1)]
void CSMain(uint lane : SV_GroupIndex,uint3 group : SV_GroupID) {
    // Keep XY in the original bounded corridor. For the last metres of a
    // landing, measure Z along the sole plane's normal instead of gravity.
    // No landing probe and all placement columns retain the vertical axis.
    const float3 axis=padDirections[0].w>0 ?
        float3((float)padDirections[1].w,(float)padDirections[2].w,(float)padDirections[0].w) : float3(0,0,1);
    if (lane==0) invalid=0;
    GroupMemoryBarrierWithGroupSync();
    const uint first=group.x*32, left=group.y*32;
    const uint rows=min(32,probeCount.y-first), columns=min(33,probeCount.x-left);
    const uint groupIndex=group.y*((probeCount.y+31)/32)+group.x;
    for (uint index=lane;index<(rows+1)*columns;index+=64) {
        const uint sourceIndex=(first+index/columns)*probeCount.x+left+index%columns;
        const float3 vertex=vertices[sourceIndex].xyz;
        patch[index]=float3(vertex.xy,dot(axis,vertex));
        if (!all(isfinite(patch[index]))) InterlockedOr(invalid,1);
    }
    GroupMemoryBarrierWithGroupSync();
    FlightHit best=FlightNoHit();
    FlightAirProbe air=FlightAirEmpty();
    const float depth=(float)probeAcross.w;
    const float3 metric=float3(1,1,movement.w/depth);
    const float3 sweep=float3(movement.xy,dot(axis,movement.xyz))*metric;
    const bool recover=probeCount.z!=0;
    const float anchor=(float)probeAlong.w*metric.z;
    const uint cells=rows*(columns-1);
    for (uint i=lane;i<cells;i+=64) {
        const uint a=(i/(columns-1))*columns+i%(columns-1);
        const float3 p=patch[a]*metric,q=patch[a+1]*metric,r=patch[a+columns]*metric,s=patch[a+columns+1]*metric;
        [branch] if (recover) {
            // Recovery initializes a stationary pose. Every tile contributes its triangles once.
            air=FlightAirMerge(air,RecoveryFace(p,q,s,movement.w,anchor));
            air=FlightAirMerge(air,RecoveryFace(p,s,r,movement.w,anchor));
        } else {
            FlightHit h=FlightTriangle(p,q,s,sweep,movement.w);
            if (h.fraction<best.fraction) best=h;
            h=FlightTriangle(p,s,r,sweep,movement.w);
            if (h.fraction<best.fraction) best=h;
        }
    }
    // Transform contact covectors by the transpose of the same map.
    if (best.fraction<=1) best.normal=normalize(float3(best.normal.xy,0)+axis*(best.normal.z*metric.z));
    candidates[lane]=float4(best.fraction,best.normal);
    if (recover) recovery[lane]=air;
    GroupMemoryBarrierWithGroupSync();
    for (uint stride=32;stride>0;stride>>=1) {
        if (lane<stride && candidates[lane+stride].x<candidates[lane].x) candidates[lane]=candidates[lane+stride];
        if (recover && lane<stride) recovery[lane]=FlightAirMerge(recovery[lane],recovery[lane+stride]);
        GroupMemoryBarrierWithGroupSync();
    }
    if (lane==0) {
        if (recover) {
            const FlightAirProbe p=recovery[0];
            const int code=2*p.winding+(int)p.overlap;
            contacts[groupIndex]=float4(p.floor/metric.z,p.ceiling/metric.z,p.exterior/metric.z,invalid!=0 ? 1e20f : (float)code);
        } else contacts[groupIndex]=invalid!=0 ? float4(-1,0,0,0) : candidates[0];
    }
    const uint gridCount=probeCount.x*(probeCount.y+1);
    if (groupIndex==0 && lane<(aheadDirections[0].w>0 ? 15u : 3u))
        contacts[257+lane]=vertices[gridCount+1+lane];
    if (groupIndex==0 && lane==0) {
        const uint origin=(uint)probeShape.w*probeCount.x+(uint)probeShape.z;
        contacts[256]=float4(0,vertices[origin].w,vertices[gridCount].w,0);
    }
}
