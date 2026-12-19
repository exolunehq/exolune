// WeaponVertex.hlsl - rigid per-part forward vertex pass for articulated WPN1 weapons.
#include "Planet.hlsli"
#include "Weapon.hlsli"

StructuredBuffer<WeaponVertex> wpnVertices : register(t30);

WeaponPixel VSMain(uint id : SV_VertexID)
{
    const WeaponVertex v = wpnVertices[id];
    const uint part = min(v.partId, 3u);
    const float4x4 mWorld = wpnCurrWorld[part];
    const float3x3 mRot = (float3x3)mWorld;

    const float3 facePos = mul(float4(v.pos, 1.0), mWorld).xyz;

    WeaponPixel o;
    o.pos      = facePos;
    o.normal   = normalize(mul(v.normal, mRot));
    o.tangent  = float4(normalize(mul(v.tangent.xyz, mRot)), v.tangent.w);
    o.prevClip = mul(float4(v.pos, 1.0), wpnPrevClip[part]);
    o.uv       = v.uv;
    o.partId   = part;
    o.position = mul(float4(facePos, 1.0), viewProj);
    return o;
}
