// Same tangent frame, source frequencies and water datum as walking and flight.
#include "WalkPatch.hlsli"
#include "V9Pickup.h"
#include "Relief.hlsli"
#include "SurfaceProbe.hlsli"
RWStructuredBuffer<float2> pickup : register(u0);

[numthreads(64,1,1)]
void CSMain(uint3 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    LoadGradients(lane,64);
    if(id.x>=V9_PICKUP_SIDE*V9_PICKUP_SIDE)return;
    const int2 cell=int2(id.x%V9_PICKUP_SIDE,id.x/V9_PICKUP_SIDE)-V9_PICKUP_SIDE/2;
    const double2 xy=double2(cell)*V9_PICKUP_CELL;
    const double3 d=SurfaceProbeDirection(centre.xyz+axisX.xyz*xy.x+axisY.xyz*xy.y);
    gExactLattice=true;
    gMaxFrequency=NO_LIMIT;
    gCreaseMaxFrequency=PLANET_RADIUS_KM*1000.0/(MESH_BAND_LIMIT*CREASE_MIN_CELL);
    const float ground=ReliefElevation(d);
    pickup[id.x]=float2(ground,max(0.0f,gWaterLevel));
}
