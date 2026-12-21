// CharacterSkin.hlsl - compute skinning pass executed once per frame before shadows and opaque shading.
// Computes current-frame face-local geometry and exact previous-frame clip position for TAA velocity.
#include "Characters.hlsli"

StructuredBuffer<CharRestVertex>   restVertices : register(t0);
StructuredBuffer<CharDualQuat>     bonesCurr    : register(t1);
StructuredBuffer<CharDualQuat>     bonesPrev    : register(t2);
StructuredBuffer<CharInstance>     instances    : register(t3);
RWStructuredBuffer<CharSkinnedVertex> skinnedOut : register(u0);

cbuffer SkinDispatch : register(b0)
{
    uint actorIndex;
    uint vertexCount;
    uint positionOnly;
    uint pad1;
};

[numthreads(64, 1, 1)]
void CSMain(uint3 id : SV_DispatchThreadID)
{
    const uint localIdx = id.x;
    if (localIdx >= vertexCount)
        return;

    const CharInstance inst = instances[actorIndex];
    const CharRestVertex v = restVertices[inst.meta.x + localIdx];

    const uint j0 = v.joints.x & 0xffffu;
    const uint j1 = v.joints.x >> 16;
    const uint j2 = v.joints.y & 0xffffu;
    const uint j3 = v.joints.y >> 16;
    const uint bBase = inst.meta.w;
    const float4 w = v.weights;

    // Volume-preserving Dual Quaternion Skinning (Kavan et al. 2008) prevents shoulder/wrist/elbow candy-wrapper collapse.
    const CharDualQuat dqCurr = CharBlendDualQuats(bonesCurr[bBase+j0], bonesCurr[bBase+j1],
                                                 bonesCurr[bBase+j2], bonesCurr[bBase+j3], w);
    const float3 pCurr  = CharDQTransformPos(dqCurr, v.pos);
    const float3 worldPos = mul(float4(pCurr, 1.0), inst.currModel).xyz;
    // Uniform per dispatch. Only CharacterShadow reads these vertices, and it consumes position alone.
    [branch] if (positionOnly != 0u) {
        skinnedOut[inst.meta.z + localIdx].pos = worldPos;
        return;
    }
    const float3 nCurr  = normalize(CharDQTransformDir(dqCurr, v.normal) + 1e-6);
    const float3 tCurr  = normalize(CharDQTransformDir(dqCurr, v.tangent.xyz) + 1e-6);
    const float3 sxCurr = normalize(CharDQTransformDir(dqCurr, float3(1.0, 0.0, 0.0)) + 1e-6);
    const float3 syCurr = normalize(CharDQTransformDir(dqCurr, float3(0.0, 1.0, 0.0)) + 1e-6);
    const float3 szCurr = normalize(CharDQTransformDir(dqCurr, float3(0.0, 0.0, 1.0)) + 1e-6);

    const CharDualQuat dqPrev = CharBlendDualQuats(bonesPrev[bBase+j0], bonesPrev[bBase+j1],
                                                 bonesPrev[bBase+j2], bonesPrev[bBase+j3], w);
    const float3 pPrev = CharDQTransformPos(dqPrev, v.pos);

    const float3 worldN   = normalize(mul(float4(nCurr, 0.0), inst.currModel).xyz + 1e-6);
    const float3 worldT   = normalize(mul(float4(tCurr, 0.0), inst.currModel).xyz + 1e-6);
    const float3 skinX    = normalize(mul(float4(sxCurr, 0.0), inst.currModel).xyz + 1e-6);
    const float3 skinY    = normalize(mul(float4(syCurr, 0.0), inst.currModel).xyz + 1e-6);
    const float3 skinZ    = normalize(mul(float4(szCurr, 0.0), inst.currModel).xyz + 1e-6);

    CharSkinnedVertex o;
    o.pos        = worldPos;
    o.localY     = pCurr.y;
    o.normal     = worldN;
    o.material   = v.material;
    o.tangent    = float4(worldT, v.tangent.w);
    o.prevClip   = mul(float4(pPrev, 1.0), inst.prevClipModel);
    o.uv         = v.uv;
    o.actorIdx   = actorIndex;
    o.pad1       = v.pad; // private hand and nail masks in the owner's rest range
    o.restPos    = v.pos;
    o.skinZx     = skinZ.x;
    o.restNormal = v.normal;
    o.skinZy     = skinZ.y;
    o.skinX      = skinX;
    o.skinZz     = skinZ.z;
    o.skinY      = skinY;
    o.pad2       = 0.0;
    skinnedOut[inst.meta.z + localIdx] = o;
}
