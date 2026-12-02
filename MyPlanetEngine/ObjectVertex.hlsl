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
    // Sub-linear sward height across octaves keeps octave -1 (0.5..1 m wide) at lush 26..42 cm height instead of
    // towering straps, while reeds (4..5) keep tall silhouette. Anisotropic distance fade lowers blades smoothly into
    // terrain without shrinking horizontal spread into confetti dots.
    const bool isReed = (variant == 4u || variant == 5u);
    const bool isTussock = (variant == 6u || variant == 7u);
    const float heightCap = isReed ? 1.0 : min(1.0, (0.24 + 0.40 * o.size) / max(o.size, 0.05));
    const float tuftFade = saturate(packedR);
    const float dist = length(o.pos);
    const float xzFill = lerp(0.82, 1.0, tuftFade) * lerp(1.0, 1.24, smoothstep(14.0, 56.0, dist));
    const float yScale = heightCap * smoothstep(0.0, 1.0, tuftFade);

    // Paired left/right edge vertices (lv ^ 1) let us reconstruct exact blade center & width for Ghost-of-Tsushima
    // view-dependent anti-thinning and shear-free per-blade asynchronous wind animation.
    const uint bladeIdx = vertexId / TUFT_BLADE_VERTS;
    const uint lv = vertexId % TUFT_BLADE_VERTS;
    const bool hasMate = lv < (TUFT_BLADE_VERTS - 1u);
    const uint mateId = hasMate ? (bladeIdx * TUFT_BLADE_VERTS + (lv ^ 1u)) : vertexId;
    float3 mateLocal = shapes[variant * SHAPE_VERTICES + mateId].pos * stretch;

    local.xz *= xzFill;
    mateLocal.xz *= xzFill;
    local.y *= yScale;
    mateLocal.y *= yScale;
    effHeight *= max(yScale, 1e-4);

    local.y -= o.burial * effHeight;
    mateLocal.y -= o.burial * effHeight;
    const float3 centerLocal = 0.5 * (local + mateLocal);
    const float3 halfLocal = 0.5 * (local - mateLocal);
    const float3 offset = o.size * local;
    const float3 centerOffset = o.size * centerLocal;
    const float3 halfOffset = o.size * halfLocal;
    const float3 normal = v.normal / stretch;

    // Per-blade hash drives individual stalk flexibility, dry-straw flecks and subtle chlorophyll variation.
    uint bHash = (o.seed ^ (bladeIdx * 0x9e3779b9u)) * 0x85ebca6bu;
    bHash ^= bHash >> 13;
    bHash *= 0xc2b2ae35u;
    bHash ^= bHash >> 16;
    const float bRand0 = (bHash & 255u) / 255.0;
    const float bRand1 = ((bHash >> 8) & 255u) / 255.0;
    const float bRand2 = ((bHash >> 16) & 255u) / 255.0;

    ObjectPixel output;
    float3 centerWorld = o.pos + centerOffset.x * o.axisX + centerOffset.y * o.axisY + centerOffset.z * axisZ;
    const float3 halfWorld = halfOffset.x * o.axisX + halfOffset.y * o.axisY + halfOffset.z * axisZ;
    output.normal = normalize(normal.x * o.axisX + normal.y * o.axisY + normal.z * axisZ);
    output.local = offset + 37.0 * float3((o.seed >> uint3(3, 11, 19)) & 0xFFu) / 255.0;
    const float shadeMul = (v.shade <= 1.5 ? v.shade : 1.0) * lerp(0.86, 1.14, bRand0);
    const float3 bladeHue = lerp(float3(1.06, 0.99, 0.88), float3(0.92, 1.05, 0.94), bRand1);
    output.albedo = float3(ObjectBlue(o.albedo.r), o.albedo.g, ObjectBlue(o.albedo.b)) * shadeMul * bladeHue;
    output.canopy = ObjectCanopy(o.albedo.b);
    output.moss = packedR;
    output.shade = v.shade;
    output.variant = variant;
    output.up = normalize(o.pos + float3(camPlane.xy, faceParams.y + faceParams.z));
    output.elevation = o.elevation;
    output.rise = centerLocal.y / max(effHeight, 1e-4);
    output.axisX = o.axisX;
    output.axisY = o.axisY;

    float windCrest = 0.0;
    AnimateGrassTuft(o.pos, output.up, output.canopy, o.seed, o.seed ^ (bladeIdx * 0x9e3779b9u),
                     saturate(output.rise), max(o.size * effHeight, 0.04), v.pos,
                     centerWorld, output.normal, output.axisY, windCrest);

    // View-dependent blade broadening + gentle distance width floor prevents edge-on disappearance & mid-range shimmer.
    if (hasMate)
    {
        const float rawHalfW = length(halfWorld);
        if (rawHalfW > 1e-6)
        {
            const float3 viewDir = normalize(-centerWorld);
            const float3 rawSideDir = halfWorld / rawHalfW;
            const float viewFacing = abs(dot(output.normal, viewDir));
            const float edgeOn = smoothstep(0.58, 0.05, viewFacing);
            float3 viewSide = cross(viewDir, output.axisY);
            const float vs2 = dot(viewSide, viewSide);
            viewSide = vs2 > 1e-6 ? viewSide * rsqrt(vs2) : rawSideDir;
            if (dot(viewSide, rawSideDir) < 0.0)
                viewSide = -viewSide;
            const float3 broadDir = normalize(lerp(rawSideDir, viewSide, edgeOn * 0.72));
            const float riseW = saturate(output.rise);
            const float minHalfW = min(rawHalfW * 2.25, dist * 0.00056 * smoothstep(0.02, 0.25, riseW));
            const float effHalfW = max(rawHalfW * (1.0 + 0.38 * edgeOn), minHalfW);
            output.pos = centerWorld + broadDir * effHalfW;
        }
        else
        {
            output.pos = centerWorld + halfWorld;
        }
    }
    else
    {
        output.pos = centerWorld;
    }
    const float bladeCrossU = hasMate ? ((lv & 1u) == 0u ? -1.0 : 1.0) : 0.0;
    const float bladeDry = isTussock ? smoothstep(0.25, 0.85, bRand2) : smoothstep(0.78, 0.98, bRand2);
    output.localNormal = float3(windCrest, bladeCrossU, bladeDry);
#else
    local.y -= o.burial * effHeight;
    const float3 offset = o.size * local;
    const float3 normal = v.normal / stretch;

    ObjectPixel output;
    output.pos = o.pos + offset.x * o.axisX + offset.y * o.axisY + offset.z * axisZ;
    output.normal = normalize(normal.x * o.axisX + normal.y * o.axisY + normal.z * axisZ);
    output.local = offset + 37.0 * float3((o.seed >> uint3(3, 11, 19)) & 0xFFu) / 255.0;
#ifdef OBJECT_IS_DEADWOOD
    // Pith-centered metric coordinates (m) for concentric end-grain growth rings and radial wood checking.
    output.localNormal = o.size * float3(v.pos.x * stretch.x, (v.pos.y - 0.45 * v.height) * stretch.y, v.pos.z * stretch.z);
#else
    output.localNormal = normal;
#endif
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
#endif
    output.position = mul(float4(output.pos, 1.0), viewProj);
    return output;
}
