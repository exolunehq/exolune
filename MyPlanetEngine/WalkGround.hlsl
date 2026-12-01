// Metres in the walker's tangent frame. Ordinary ground returns the original radial samples.
#include "WalkPatch.hlsli"
#if TERRAIN_FOLD_REVIEW
#include "FlightColumn.hlsli"

// All 81 columns share one displaced 9 m square. The outside vertices are at least 2.2 + 0.25 m
// from the extreme columns, so the edge of the sampled sheet cannot enter a walking capsule.
struct WalkColumn { float floor,ceiling,exterior,radial; int winding; uint overlap,folded; };
RWStructuredBuffer<WalkColumn> columns : register(u0);
StructuredBuffer<WalkVertex> source : register(t0);
groupshared WalkVertex sheet[17*17];
groupshared uint shiftedTile;

FlightAirProbe WalkFace(float3 a,float3 b,float3 c,float2 xy,float radius,float anchor) {
    const float3 lo=min(a,min(b,c)), hi=max(a,max(b,c));
    if (any(lo.xy>xy+radius) || any(hi.xy<xy-radius)) return FlightAirEmpty();
    // Drop the absolute relief before taking cross products or sweeping against a small triangle.
    const float3 origin=float3(xy,lo.z);
    const FlightColumnBand band=FlightColumnTriangle(a-origin,b-origin,c-origin,float3(0,0,1),
        -radius-1,hi.z-lo.z+radius+1,radius);
    FlightAirProbe p=FlightAirBand(band,anchor-lo.z);
    p.floor+=lo.z; p.ceiling+=lo.z; p.exterior+=lo.z;
    return p;
}

[numthreads(64,1,1)]
void CSMain(uint lane : SV_GroupIndex,uint3 group : SV_GroupID) {
    if (lane==0) shiftedTile=0;
    GroupMemoryBarrierWithGroupSync();
    const uint2 base=group.xy*tileSide;
    const uint2 cells=min((uint2)tileSide,meshCells-base);
    const uint pitch=cells.x+1;
    for (uint i=lane;i<pitch*(cells.y+1);i+=64) {
        const uint2 node=base+uint2(i%pitch,i/pitch);
        const WalkVertex v=source[node.y*sourceSide+node.x];
        sheet[i]=v;
        if (v.shifted!=0) InterlockedOr(shiftedTile,1u);
    }
    GroupMemoryBarrierWithGroupSync();
    const float radius=(float)axisX.w, anchor=(float)centre.w;
    for (uint i=lane;i<walkSide*walkSide;i+=64) {
        const uint2 centreNode=uint2(i%walkSide,i/walkSide)*4+20;
        const float2 xy=(float2)centreNode*sourceStep-sheetHalf;
        const int2 cell=(int2)centreNode-(int2)base;
        WalkColumn outCol;
        outCol.radial=-1e20f; outCol.folded=0;
        if (all(cell>=0) && all(cell<=(int2)cells)) outCol.radial=sheet[cell.y*pitch+cell.x].height;
        // Source-grid cells and walking axes differ by elevation/radius on a sphere. The extra cell
        // also covers triangles sharing the bound in both neighbouring tiles.
        const int reach=1+(int)ceil((radius+(shiftedTile!=0 ? TERRAIN_FOLD_REACH : 0))/sourceStep);
        const int2 first=max(cell-reach,0), last=min(cell+reach,(int2)cells-1);
        FlightAirProbe air=FlightAirEmpty();
        [loop] for (int y=first.y;y<=last.y;++y) {
            [loop] for (int x=first.x;x<=last.x;++x) {
                const uint j=(uint)y*pitch+(uint)x;
                const WalkVertex p=sheet[j],q=sheet[j+1],r=sheet[j+pitch],s=sheet[j+pitch+1];
                const float2 rawLo=(float2)(base+uint2(x,y))*sourceStep-sheetHalf;
                const float2 lo=min(rawLo,min(min(p.position.xy,q.position.xy),min(r.position.xy,s.position.xy)));
                const float2 hi=max(rawLo+sourceStep,max(max(p.position.xy,q.position.xy),max(r.position.xy,s.position.xy)));
                if (any(lo>xy+radius) || any(hi<xy-radius)) continue;
                outCol.folded|=p.shifted|q.shifted|r.shifted|s.shifted;
                air=FlightAirMerge(air,WalkFace(p.position,q.position,s.position,xy,radius,anchor));
                air=FlightAirMerge(air,WalkFace(p.position,s.position,r.position,xy,radius,anchor));
            }
        }
        outCol.floor=air.floor; outCol.ceiling=air.ceiling; outCol.exterior=air.exterior;
        outCol.winding=air.winding; outCol.overlap=air.overlap;
        columns[(group.y*5+group.x)*walkSide*walkSide+i]=outCol;
    }
}
#else
#include "Relief.hlsli"
#include "SurfaceProbe.hlsli"
RWStructuredBuffer<float> heights : register(u0);
[numthreads(64,1,1)]
void CSMain(uint3 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    LoadGradients(lane,64);
    if (id.x>=81) return;
    const double2 xy=double2(int(id.x%9)-4,int(id.x/9)-4)*0.5l;
    const double3 d=SurfaceProbeDirection(centre.xyz+axisX.xyz*xy.x+axisY.xyz*xy.y);
    gExactLattice=true;
    gMaxFrequency=NO_LIMIT;
    gCreaseMaxFrequency=PLANET_RADIUS_KM*1000.0/(MESH_BAND_LIMIT*CREASE_MIN_CELL);
    heights[id.x]=ReliefElevation(d);
}
#endif
