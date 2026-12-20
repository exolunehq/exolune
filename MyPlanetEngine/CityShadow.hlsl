#include "City.hlsli"
float4 VSMain(uint id:SV_VertexID,uint instanceId:SV_InstanceID):SV_POSITION {
    CityVertex v=cityVertices[id];
    CityInstance inst=cityInstances[instanceId];
    CityArticulate(v,inst);
    return mul(float4(CityPoint(v,inst),1),cityShadow);
}
