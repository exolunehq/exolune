// Weapon.hlsli - shared structs and constant buffers for articulated first-person weapons (WPN1 v1).
// Must match Weapon.h / Weapon.cpp and tools/weapons/cook_em_pistol.py.
#ifndef WEAPON_HLSLI
#define WEAPON_HLSLI

cbuffer WeaponFrame : register(b1)
{
    float4x4 wpnCurrWorld[4]; // part-local -> current face-local camera-relative (transposed)
    float4x4 wpnPrevClip[4];  // part-local -> previous frame clip space (transposed)
    float4   wpnEmissive;     // x: coilHeat [0..1], y: chargeLedLevel [0..1], z: muzzleFlash [0..1], w: hasCharFingers (0 or 1)
    float4   wpnLedColor;     // rgb: linear LED tint, w: historyValid (0 or 1)
    float4   wpnScreen;       // xy: render target dimensions, z: 1/charShadowSize, w: pad
};

cbuffer WeaponDraw : register(b4)
{
    float4x4 wpnShadowMat;    // used by WeaponShadow.hlsl (transposed shadow view-proj); in color pass row0.x = asfloat(materialId)
};

struct WeaponVertex
{
    float3 pos;     // weapon-local metres (+X left, +Y up, +Z forward)
    float3 normal;
    float4 tangent; // xyz tangent, w glTF handedness sign
    float2 uv;
    uint   partId;  // 0=frame, 1=slide, 2=trigger, 3=magazine
};

struct WeaponMaterial
{
    float4 baseColor;
    float3 emissive;
    float  roughness;
    float  metallic;
    float  normalScale;
    float  aoStrength;
    uint   role;    // 0=PBR_Chassis, 1=EM_Coil_Rails, 2=EM_Charge_LED, 3=EM_Sight_Tritium
    int4   tex;     // x=albedo, y=normal, z=orm, w=emissive
};

struct WeaponPixel
{
    float4 position : SV_POSITION;
    float3 pos      : POSITION;   // face-local camera-relative metres
    float3 normal   : NORMAL;
    float4 tangent  : TANGENT;
    float4 prevClip : TEXCOORD0;
    float2 uv       : TEXCOORD1;
    nointerpolation uint partId : TEXCOORD2;
};

#endif
