// The objects near the camera (docs/spec-objets-proximite.md): one shape per instance, a rock's, a tuft's
// (TuftVertex.hlsl), or deadwood's (DeadwoodVertex.hlsl), set on its foot, stretched a little, buried along its up.
#include "Planet.hlsli"
#include "Objects.hlsli"
#include "CanopyLighting.hlsli"
#ifdef OBJECT_IS_TUFT
#include "FoliageWind.hlsli"
#endif

#ifndef SHAPE_VARIANTS
#define SHAPE_VARIANTS ROCK_VARIANTS
#define SHAPE_VERTICES ROCK_VERTICES
#endif

StructuredBuffer<ObjectInstance> instances : register(t0); // ObjectPlacement.hlsl's output, the class's
StructuredBuffer<ShapeVertex> shapes : register(t8);       // the class's shapes, D3DApp.cpp

ObjectPixel VSMain(uint vertexId : SV_VertexID, uint instanceId : SV_InstanceID)
{
    const ObjectInstance o = instances[instanceId];
    const uint variant = o.seed % SHAPE_VARIANTS;
    const ShapeVertex v = shapes[variant * SHAPE_VERTICES + vertexId];
    const float3 stretch = 1.0 + float3(0.25, 0.2, 0.25) * (float3((o.seed >> uint3(8, 16, 24)) & 0xFFu) / 127.5 - 1.0);
    const float3 axisZ = cross(o.axisX, o.axisY);
    float3 local = v.pos * stretch;
    float effHeight = v.height * stretch.y;

    const float packedR = ObjectCanopy(o.albedo.r);
#ifdef OBJECT_IS_TUFT
    // Sub-linear sward height across octaves keeps octave -1 (0.5..1 m wide) at lush 24..38 cm height instead of
    // towering straps, while reeds (4..5) keep tall silhouette. Anisotropic distance fade lowers blades smoothly into
    // terrain without shrinking horizontal spread into confetti dots, and distance anti-thinning keeps mid-range plush.
    const bool isReed = (variant == 4u || variant == 5u);
    const float heightCap = isReed ? 1.0 : min(1.0, (0.20 + 0.36 * o.size) / max(o.size, 0.05));
    const float tuftFade = saturate(packedR);
    const float dist = length(o.pos);
    const float xzFill = lerp(0.76, 1.0, tuftFade) * lerp(1.0, 1.32, smoothstep(14.0, 56.0, dist));
    local.xz *= xzFill;
    local.y *= heightCap * smoothstep(0.0, 1.0, tuftFade);
    effHeight *= max(heightCap * smoothstep(0.0, 1.0, tuftFade), 1e-4);
#endif

    local.y -= o.burial * effHeight;
    const float3 offset = o.size * local;
    const float3 normal = v.normal / stretch;

    ObjectPixel output;
    output.pos = o.pos + offset.x * o.axisX + offset.y * o.axisY + offset.z * axisZ;
    output.normal = normalize(normal.x * o.axisX + normal.y * o.axisY + normal.z * axisZ);
    output.local = offset + 37.0 * float3((o.seed >> uint3(3, 11, 19)) & 0xFFu) / 255.0;
    output.localNormal = normal;
    const float shadeMul = v.shade <= 1.5 ? v.shade : 1.0;
    output.albedo = float3(ObjectBlue(o.albedo.r), o.albedo.g, ObjectBlue(o.albedo.b)) * shadeMul;
    output.canopy = ObjectCanopy(o.albedo.b);
    output.moss = packedR;
    output.shade = v.shade;
    output.variant = variant;
    output.up = normalize(o.pos + float3(camPlane.xy, faceParams.y + faceParams.z));
    output.elevation = o.elevation;
    output.rise = local.y / max(effHeight, 1e-4);
    output.axisX = o.axisX;
    output.axisY = o.axisY;
#ifdef OBJECT_IS_TUFT
    AnimateGrassTuft(o.pos, output.up, output.canopy, o.seed, saturate(output.rise),
                     max(o.size * effHeight, 0.04), v.pos,
                     output.pos, output.normal, output.axisY);
#endif
    output.position = mul(float4(output.pos, 1.0), viewProj);
    return output;
}
