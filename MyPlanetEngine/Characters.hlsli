// Characters.hlsli - shared structs, buffers and shadow helpers for skinned characters.
// Must match Characters.h and tools/characters/cook.py (CHR1).
#ifndef CHARACTERS_HLSLI
#define CHARACTERS_HLSLI

cbuffer CharFrame : register(b2)
{
    float4x4 charShadow;    // face-local camera-relative -> character local shadow clip space (transposed)
    float4   charScreen;    // xy: render target dimensions, z: 1/shadowSize, w: actorCount
    float4   charShadowBox; // xyz: shadow volume centre in face-local, w: enabled (0 or 1)
    float4   charPilotPanel; // xyz: display centre in face-local, w: enabled
    float4   charFingers[40]; // two hands, five fingers, four points per finger
    float4   charGrips[4];
};

cbuffer CharDraw : register(b3)
{
    uint charBaseVertex;
    uint charActorIndex;
    uint charLocalView; // owner colour draw only
    uint charDrawPad1;
};

struct CharRestVertex
{
    float3 pos;
    float3 normal;
    float4 tangent;
    float2 uv;
    uint2  joints;   // 4 x uint16 packed: (j0 | (j1<<16)), (j2 | (j3<<16))
    float4 weights;
    uint   material;
    uint   pad;
};

struct CharInstance
{
    float4x4 currModel;     // glTF local -> current face-local camera-relative (transposed)
    float4x4 prevClipModel; // glTF local -> previous frame clip space (transposed)
    float4   tint;          // rgb: per-instance wardrobe tint, w: scale
    uint4    meta;          // x: restFirstVertex, y: vertexCount, z: dstVertexOffset, w: boneBaseOffset
};

struct CharSkinnedVertex
{
    float3 pos;
    float  localY;   // glTF-local height above feet (m) for ground-contact ambient occlusion
    float3 normal;
    uint   material;
    float4 tangent;
    float4 prevClip;
    float2 uv;
    uint   actorIdx;
    uint   pad1;
    float3 restPos;
    float  skinZx;
    float3 restNormal;
    float  skinZy;
    float3 skinX;
    float  skinZz;
    float3 skinY;
    float  pad2;
};

struct CharMaterial
{
    float4 baseColor; // linear rgba factor
    float4 pbr;       // x: roughness, y: metallic, z: normalScale, w: role (0 cloth, 1 skin, 2 hair, 3 eye, 4 leather, 5 Tripo painterly)
    int4   textures;  // x: colorTex, y: normalTex, z: ormTex, w: alphaMode (0 opaque, 1 dithered)
    float4 extra;     // x: sssStrength (or hs for role 5), y: sheenStrength (or eyeY for role 5), z: tintMask (or noseZ for role 5), w: oilBrushTexIdx+1 (role 5)
};

struct CharPixel
{
    float4 position   : SV_POSITION;
    float3 pos        : POSITION;
    float3 normal     : NORMAL;
    float4 tangent    : TANGENT;
    float4 prevClip   : TEXCOORD0;
    float2 uv         : TEXCOORD1;
    nointerpolation uint   material : TEXCOORD2;
    nointerpolation float4 tint     : TEXCOORD3;
    float  localY     : TEXCOORD4;
    float3 restPos    : TEXCOORD5;
    float3 restNormal : TEXCOORD6;
    float3 skinX      : TEXCOORD7;
    float3 skinY      : TEXCOORD8;
    float3 skinZ      : TEXCOORD9;
    float4 handFinish : TEXCOORD10; // skin, nail bed, knuckles, tendon or free nail edge
};

struct CharDualQuat
{
    float4 r; // unit rotation quaternion (x, y, z, w)
    float4 d; // dual translation quaternion
};

CharDualQuat CharBlendDualQuats(CharDualQuat dq0, CharDualQuat dq1, CharDualQuat dq2, CharDualQuat dq3, float4 w)
{
    float4 ref = dq0.r;
    if (w.y > w.x && w.y >= w.z && w.y >= w.w) ref = dq1.r;
    else if (w.z > w.x && w.z >= w.w) ref = dq2.r;
    else if (w.w > w.x) ref = dq3.r;

    const float s0 = dot(dq0.r, ref) < 0.0 ? -w.x : w.x;
    const float s1 = dot(dq1.r, ref) < 0.0 ? -w.y : w.y;
    const float s2 = dot(dq2.r, ref) < 0.0 ? -w.z : w.z;
    const float s3 = dot(dq3.r, ref) < 0.0 ? -w.w : w.w;

    float4 qr = dq0.r * s0 + dq1.r * s1 + dq2.r * s2 + dq3.r * s3;
    float4 qd = dq0.d * s0 + dq1.d * s1 + dq2.d * s2 + dq3.d * s3;
    const float invLen = rsqrt(max(dot(qr, qr), 1e-12));
    qr *= invLen;
    qd *= invLen;
    qd -= qr * dot(qr, qd);

    CharDualQuat outDq;
    outDq.r = qr;
    outDq.d = qd;
    return outDq;
}

float3 CharDQTransformDir(CharDualQuat dq, float3 v)
{
    return v + 2.0 * cross(dq.r.xyz, cross(dq.r.xyz, v) + dq.r.w * v);
}

float3 CharDQTransformPos(CharDualQuat dq, float3 p)
{
    const float3 t = 2.0 * (dq.r.w * dq.d.xyz - dq.d.w * dq.r.xyz + cross(dq.r.xyz, dq.d.xyz));
    return CharDQTransformDir(dq, p) + t;
}

// Analytical capsule horizon occlusion shared between hand skin (CharacterPixel.hlsl)
// and held first-person weapons (WeaponPixel.hlsl) using live charFingers[40].
float CharCapsuleOcclusion(float3 p, float3 n, float4 a, float4 b)
{
    const float3 axis = b.xyz - a.xyz;
    const float t = saturate(dot(p - a.xyz, axis) / max(1e-8, dot(axis, axis)));
    const float3 d = a.xyz + t * axis - p;
    const float r = lerp(a.w, b.w, t);
    const float d2 = max(1.e-6, dot(d, d));
    const float horizon = saturate((dot(d, n) + 0.30 * r) * rsqrt(d2));
    return horizon * saturate(r * r / d2) * saturate(1.0 - d2 * 260.0);
}

// Soft contact AO cast by all 10 articulated player fingers onto a held weapon surface.
float CharWeaponFingerOcclusion(float3 p, float3 n)
{
    float blocked = 0.0;
    [loop] for (uint side = 0; side < 2; ++side) {
        [loop] for (uint i = 0; i < 5; ++i) {
            const uint b = 20 * side + 4 * i;
            if (charFingers[b].w <= 0.0) continue;
            float shade = 0.0;
            [unroll] for (uint k = 0; k < 3; ++k)
                shade = max(shade, CharCapsuleOcclusion(p, n, charFingers[b + k], charFingers[b + k + 1]));
            blocked += shade;
        }
    }
    return max(0.32, rcp(1.0 + 1.35 * blocked));
}

#endif
