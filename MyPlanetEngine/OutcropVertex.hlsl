// OutcropVertex.hlsl - GPU-instanced geological rock formations (buttresses, overhanging ledges, alpine crags, sea stacks).
// Planet-fixed instances emerge smoothly upward out of bedrock at 4..13 px (1..4 km away) without horizontal shrinking or pop-in.
#include "Planet.hlsli"
#include "Objects.hlsli"

StructuredBuffer<ObjectInstance> instances : register(t0);
StructuredBuffer<ShapeVertex> shapes : register(t8);

OutcropPixel VSMain(uint vertexId : SV_VertexID, uint instanceId : SV_InstanceID)
{
    const ObjectInstance o = instances[instanceId];
    const uint variant = o.seed % OUTCROP_VARIANTS;
    const ShapeVertex v = shapes[variant * OUTCROP_VERTICES + vertexId];
    const float3 stretch = 1.0 + float3(0.22, 0.18, 0.22) * (float3((o.seed >> uint3(8, 16, 24)) & 0xFFu) / 127.5 - 1.0);
    const float3 axisZ = cross(o.axisX, o.axisY);

    const float fade = smoothstep(0.0, 1.0, saturate(o.albedo.r));
    const float effHeight = v.height * stretch.y;

    float3 local = v.pos * stretch;
    // Imperceptible vertical emergence at long range: keep full horizontal mass while rising out of terrain depth.
    local.xz *= lerp(0.84, 1.0, fade);
    if (local.y > 0.0)
        local.y *= lerp(0.35, 1.0, fade);
    local.y -= (o.burial + (1.0 - fade) * 0.65) * effHeight;

    const float3 offset = o.size * local;
    const float3 normalObj = v.normal / stretch;

    OutcropPixel output;
    output.pos = o.pos + offset.x * o.axisX + offset.y * o.axisY + offset.z * axisZ;
    output.normal = normalize(normalObj.x * o.axisX + normalObj.y * o.axisY + normalObj.z * axisZ);
    const float3 localUp = normalize(o.pos + float3(camPlane.xy, faceParams.y + faceParams.z));
    output.upSize = float4(localUp, o.size);
    output.elevation = o.elevation + dot(output.pos - o.pos, localUp);
    output.rise = (v.pos.y * stretch.y - o.burial * effHeight) / max(effHeight, 1e-4);
    output.shade = v.shade;
    output.axisX = o.axisX;
    output.axisY = o.axisY;
    output.baseGround = UnpackOutcropGround(o.albedo.g);
    output.meta = UnpackOutcropMeta(o.albedo.b);
    output.variant = variant;
    output.position = mul(float4(output.pos, 1.0), viewProj);
    return output;
}
