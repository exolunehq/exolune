// Eight lanes share the physical relief stencil of one terrain vertex.
#include "WalkPatch.hlsli"
#if TERRAIN_FOLD_REVIEW
#define CITY_GRADE_FIELDS
#define CITY_GRADE_RADIUS (PLANET_RADIUS_KM*1000.0)
#include "TerrainFold.hlsli"
RWStructuredBuffer<WalkVertex> source : register(u0);
groupshared float heightTap[64];

[numthreads(64,1,1)]
void CSMain(uint lane : SV_GroupIndex,uint3 group : SV_GroupID) {
    LoadGradients(lane,64);
    const uint tap=lane%8, index=group.x*8+lane/8;
    const float2 xy=(float2)uint2(index%sourceSide,index/sourceSide)*sourceStep-sheetHalf;
    const double planet=(double)PLANET_RADIUS_KM*1000.0l;
    const double3 local=SurfaceProbeDirection(double3((double2)xy,planet)),up=SurfaceProbeDirection(centre.xyz);
    const double3 d=axisX.xyz*local.x+axisY.xyz*local.y+up*local.z;
    const TerrainFoldTap sample=TerrainFoldRead(d,tap);
    heightTap[lane]=sample.height;
    GroupMemoryBarrierWithGroupSync();
    if (tap!=0 || index>=sourceSide*sourceSide) return;
    const TerrainFoldSample ground=TerrainFoldFinish(d,sample,heightTap[lane+1],
        float2(heightTap[lane+2],heightTap[lane+3]),float2(heightTap[lane+4],heightTap[lane+5]),
        float2(heightTap[lane+6],heightTap[lane+7]));
    const float3 offset=float3(dot(ground.offset,(float3)axisX.xyz),dot(ground.offset,(float3)axisY.xyz),
        dot(ground.offset,(float3)up));
    const double r=planet+(double)ground.height;
    WalkVertex v;
    v.position=float3((float)(local.x*r),(float)(local.y*r),(float)(local.z*r-planet))+offset;
    v.height=ground.height;
    // ApplyCityWalking grades the undisturbed rock once and fits its roads and decks.
    [branch] if (cityNorth.w>.5f) v.height+=ground.natural-CityGrade(d,ground.natural);
    v.shifted=any(offset!=0) ? 1u : 0u;
    source[index]=v;
}
#else
[numthreads(1,1,1)] void CSMain() {}
#endif
