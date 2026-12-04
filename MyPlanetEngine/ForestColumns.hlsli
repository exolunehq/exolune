#ifndef FOREST_COLUMNS_HLSLI
#define FOREST_COLUMNS_HLSLI
#include "ForestTiles.h"
StructuredBuffer<uint4> forestColumns : register(t56);

// Sample optical density at the ray's absolute elevation in each of the four neighbouring columns
// before horizontal filtering. A cliff must not interpolate a fictitious ground height across its edge.
float2 ReadForestCell(int2 cell,float elevation) {
    const uint4 data=forestColumns[ForestCellIndex(cell)];
    const uint age=forestClock.x-data.w;
    if (data.z!=ForestPageKey(cell) || age>forestClock.x-forestClock.y) return 0.0;
    const float weight=saturate(float(age)/8.0);
    const float h=elevation-asfloat(data.x);
    const float4 above=smoothstep(ForestLayerTop-float4(1,2,3,4),ForestLayerTop+float4(1,2,3,4),h);
    const float4 occupancy=float4(smoothstep(-1.0,1.0,h),above.xyz)-above;
    const float4 optical=(float4)((data.y>>uint4(0,8,16,24))&255u)*(1.0/85.0);
    return float2(dot(optical,occupancy/ForestLayerWidth),1.0)*weight;
}
float2 ForestDensity(float2 metres,float elevation) {
    const float2 grid=metres/FOREST_CELL_METRES-0.5;
    const int2 cell=int2(floor(grid));
    const float2 t=frac(grid);
    const float2 value=lerp(lerp(ReadForestCell(cell,elevation),ReadForestCell(cell+int2(1,0),elevation),t.x),
                            lerp(ReadForestCell(cell+int2(0,1),elevation),ReadForestCell(cell+1,elevation),t.x),t.y);
    return float2(value.x/max(value.y,1e-5),value.y);
}
// Low-sun shadow from two heights along the ray through the neighbouring stand.
// The fine animated shadows cover the near field. The optical field carries no wind or sun state.
float ForestEdgeVisibility(float distance,float elevation,float3 up,float3 sun,float muSun) {
    float visibility=1.0;
    [branch] if (forestChart.y!=0 && distance>85.0 && distance<1350.0 && muSun>0.015 && muSun<0.78) {
        const float2 vertical=ForestAxes(PlanetDirection(up));
        const float2 foot=vertical*faceParams.y;
        const float2 along=ForestAxes(PlanetDirection(sun))-muSun*vertical;
        const float2 travel=min(float2(8.0,22.0)/muSun,float2(90.0,180.0));
        const float2 lower=ForestDensity(foot+along*travel.x,elevation+muSun*travel.x);
        const float2 upper=ForestDensity(foot+along*travel.y,elevation+muSun*travel.y);
        const float weight=smoothstep(85.0,145.0,distance)*(1.0-smoothstep(1100.0,1350.0,distance))
                          *(1.0-smoothstep(0.50,0.78,muSun));
        const float depth=dot(float2(lower.x*lower.y,upper.x*upper.y),float2(travel.x,travel.y-travel.x));
        visibility=lerp(1.0,exp(-depth),0.82*weight);
    }
    return visibility;
}

struct ForestRay {
    float through, cover, height;
    float3 moment;
};
ForestRay IntegrateForestTiles(float3 q,float2 foot,float elevation,float3 level,float angle,float undrawn,out float confidence) {
    ForestRay ray=(ForestRay)0;
    ray.through=1.0;
    confidence=1.0;
    float verticalDepth=0.0;
    [unroll] for (int i=3;i>=0;--i) {
        const float z=ForestLayerTop[i]-0.5*ForestLayerWidth[i];
        const float2 density=ForestDensity(foot-ForestAxes(level)*z,elevation+z);
        confidence=min(confidence,density.y);
        const float depth=density.x*ForestLayerWidth[i]*undrawn;
        verticalDepth+=depth;
        const float transmission=exp(-depth/angle);
        const float hit=ray.through*(1.0-transmission);
        ray.height+=hit*z;
        ray.moment+=hit*(q-level*z);
        ray.through*=transmission;
    }
    ray.cover=1.0-exp(-verticalDepth);
    return ray;
}
#endif
