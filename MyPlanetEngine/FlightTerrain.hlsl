// Source vertices for one bounded flight query. A lane evaluates one physical
// terrain tap. The same vertex is reused by both triangles and by adjacent tiles.
#include "FlightProbe.hlsli"
#define CITY_GRADE_FIELDS
#define CITY_GRADE_RADIUS (PLANET_RADIUS_KM*1000.0)
#include "TerrainFoldSettings.h"
#if TERRAIN_FOLD_REVIEW
#include "TerrainFold.hlsli"
groupshared float heights[64];
#else
#include "Relief.hlsli"
#include "SurfaceProbe.hlsli"
#endif
RWStructuredBuffer<float4> vertices : register(u0);

[numthreads(64,1,1)]
void CSMain(uint3 group : SV_GroupID,uint lane : SV_GroupIndex) {
    LoadGradients(lane,64);
#if TERRAIN_FOLD_REVIEW
    const uint id=group.x*8+lane/8, tap=lane%8;
#else
    const uint id=group.x*64+lane;
#endif
    const uint gridCount=probeCount.x*(probeCount.y+1);
    const bool grid=id<gridCount, end=id==gridCount;
    const uint pad=min(id-gridCount-1,2u);
    const bool samplePad=id>gridCount && id<gridCount+4 && padDirections[0].w>0;
    const uint entries=gridCount+4+(aheadDirections[0].w>0 ? 12 : 0);
    const bool ahead=id>=gridCount+4 && id<entries;
    const bool samplePoint=samplePad||ahead;
    const double radius=probeShape.x;
    double3 local=double3(0,0,1), direction=probeUp.xyz;
    if (grid || end) {
        const double x=grid ? probeGrid.x+(double)(id%probeCount.x)*probeGrid.z : (double)movement.x;
        const double y=grid ? probeGrid.y+(double)(id/probeCount.x)*probeGrid.w : (double)movement.y;
        const double z=grid ? radius : radius+probeUp.w+(double)movement.z;
        local=SurfaceProbeDirection(double3(x,y,z));
        direction=probeAcross.xyz*local.x+probeAlong.xyz*local.y+probeUp.xyz*local.z;
    } else if (samplePad) direction=padDirections[pad].xyz;
    else if (ahead) direction=aheadDirections[min(id-gridCount-4,11u)].xyz;
    float elevation=0,stage=0;
    float3 shift=0;
#if TERRAIN_FOLD_REVIEW
    TerrainFoldTap value=(TerrainFoldTap)0;
    [branch] if (grid || ((end || samplePoint) && tap==0)) value=TerrainFoldRead(direction,tap);
    heights[lane]=value.height;
    GroupMemoryBarrierWithGroupSync();
    if (tap!=0 || id>=entries) return;
    elevation=value.height; stage=value.waterLevel;
    if (grid && value.grade>0 && value.layer>0) {
        const TerrainFoldSample folded=TerrainFoldFinish(direction,value,heights[lane+1],
            float2(heights[lane+2],heights[lane+3]),float2(heights[lane+4],heights[lane+5]),
            float2(heights[lane+6],heights[lane+7]));
        shift=folded.offset;
    }
#else
    if (id>=entries) return;
    gExactLattice=true; gMaxFrequency=NO_LIMIT;
    gCreaseMaxFrequency=PLANET_RADIUS_KM*1000.0/(MESH_BAND_LIMIT*CREASE_MIN_CELL);
    if (grid || end || samplePoint) {
        elevation=ReliefElevation(direction); stage=gWaterLevel;
    }
#endif
    const float level=max(max(elevation,stage),0.0f);
    if (grid) {
        const double r=radius+(double)level;
        float3 p=float3((float)(local.x*r),(float)(local.y*r),(float)(local.z*r-radius-probeUp.w));
        if (elevation>=level) p+=float3(dot(shift,(float3)probeAcross.xyz),dot(shift,(float3)probeAlong.xyz),dot(shift,(float3)probeUp.xyz));
        vertices[id]=float4(p,level);
    } else if (end) vertices[id]=float4(0,0,0,level);
    else vertices[id]=samplePoint ? float4(elevation,max(stage,0),0,0) : 0;
}
