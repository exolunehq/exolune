// WeaponShadow.hlsl - depth-only shadow pass rendering articulated WPN1 weapons into Characters' local shadow map.
#include "Weapon.hlsli"

StructuredBuffer<WeaponVertex> wpnVertices : register(t30);

float4 VSMain(uint id : SV_VertexID) : SV_POSITION
{
    const WeaponVertex v = wpnVertices[id];
    const uint part = min(v.partId, 3u);
    const float3 facePos = mul(float4(v.pos, 1.0), wpnCurrWorld[part]).xyz;
    return mul(float4(facePos, 1.0), wpnShadowMat);
}
