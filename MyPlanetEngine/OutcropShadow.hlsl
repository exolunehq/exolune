// OutcropShadow.hlsl - depth-only shadow caster for 3D geological rock formations across BOTH cascades (0..120 m).
#include "Planet.hlsli"
#include "Objects.hlsli"

StructuredBuffer<ObjectInstance> instances : register(t0);
StructuredBuffer<ShapeVertex> shapes : register(t8);

cbuffer ShadowCascade : register(b2)
{
    uint4 shadowCascade;
};

float4 VSMain(uint vertexId : SV_VertexID, uint instanceId : SV_InstanceID) : SV_POSITION
{
    const ObjectInstance o = instances[instanceId];
    const uint cas = shadowCascade.x & 1u;
    const float fade = smoothstep(0.0, 1.0, saturate(o.albedo.r));
    if (fade < 0.05)
        return float4(0.0, 0.0, 2.0, 1.0);

    const float4 cCenter = mul(float4(o.pos, 1.0), foliageSunShadow[cas]);
    const float halfSpan = cas == 0u ? 21.0 : 110.0;
    const float pad = (o.size * 1.65) / halfSpan;
    if (abs(cCenter.x) > 1.0 + pad || abs(cCenter.y) > 1.0 + pad || cCenter.z < -pad || cCenter.z > 1.0 + pad)
        return float4(0.0, 0.0, 2.0, 1.0);

    const uint variant = o.seed % OUTCROP_VARIANTS;
    const ShapeVertex v = shapes[variant * OUTCROP_VERTICES + vertexId];
    const float3 stretch = 1.0 + float3(0.22, 0.18, 0.22) * (float3((o.seed >> uint3(8, 16, 24)) & 0xFFu) / 127.5 - 1.0);
    const float3 axisZ = cross(o.axisX, o.axisY);
    const float effHeight = v.height * stretch.y;

    float3 local = v.pos * stretch;
    local.xz *= lerp(0.84, 1.0, fade);
    if (local.y > 0.0)
        local.y *= lerp(0.35, 1.0, fade);
    local.y -= (o.burial + (1.0 - fade) * 0.65) * effHeight;

    const float3 offset = o.size * local;
    const float3 pos = o.pos + offset.x * o.axisX + offset.y * o.axisY + offset.z * axisZ;
    return mul(float4(pos, 1.0), foliageSunShadow[cas]);
}
