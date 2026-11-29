// ObjectShadow.hlsl - depth-only shadow-map caster for boulders and deadwood into the foliage shadow map.
// Tiny pebbles (< 0.25 m) and out-of-cascade instances collapse cleanly before rasterization.
#include "Planet.hlsli"
#include "Objects.hlsli"

#ifndef SHAPE_VARIANTS
#define SHAPE_VARIANTS ROCK_VARIANTS
#define SHAPE_VERTICES ROCK_VERTICES
#endif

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
#ifdef OBJECT_IS_DEADWOOD
    if (o.size < 0.35 || cas > 0u)
        return float4(0.0, 0.0, 2.0, 1.0);
#else
    if (o.size < 0.25 || cas > 0u)
        return float4(0.0, 0.0, 2.0, 1.0);
#endif
    const float4 cCenter = mul(float4(o.pos, 1.0), foliageSunShadow[cas]);
    const float pad = (o.size * 1.4) / 21.0;
    if (abs(cCenter.x) > 1.0 + pad || abs(cCenter.y) > 1.0 + pad || cCenter.z < -pad || cCenter.z > 1.0 + pad)
        return float4(0.0, 0.0, 2.0, 1.0);

    const ShapeVertex v = shapes[(o.seed % SHAPE_VARIANTS) * SHAPE_VERTICES + vertexId];
    const float3 stretch = 1.0 + float3(0.25, 0.2, 0.25) * (float3((o.seed >> uint3(8, 16, 24)) & 0xFFu) / 127.5 - 1.0);
    const float3 axisZ = cross(o.axisX, o.axisY);
    float3 local = v.pos * stretch;
    local.y -= o.burial * v.height * stretch.y;
    const float3 offset = o.size * local;
    const float3 pos = o.pos + offset.x * o.axisX + offset.y * o.axisY + offset.z * axisZ;
    return mul(float4(pos, 1.0), foliageSunShadow[cas]);
}
