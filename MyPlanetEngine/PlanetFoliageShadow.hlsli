// PlanetFoliageShadow.hlsli - depth-only shadow-map caster for near foliage meshes (2 cascades, alpha cutout leaves).
// Intentionally omits Atmosphere.hlsli / FoliageShadow.hlsli so unbound SRVs and the active depth target are never read.
#ifndef PLANET_FOLIAGE_SHADOW_HLSLI
#define PLANET_FOLIAGE_SHADOW_HLSLI

#include "Planet.hlsli"
#include "Objects.hlsli"
#include "GroundFlower.hlsli"
#include "PlanetFoliageLod.hlsli"
#include "DrylandCrowns.hlsli"
#include "RootContact.hlsli"
#include "TreeLeafSeason.hlsli"
#include "CrownAdmission.hlsli"

StructuredBuffer<ObjectInstance> plants : register(t0);
cbuffer PlanetFoliageSettings : register(b1) {
    uint width, height, viewsX, viewsY;
    float3 boundsMin; float radius;
    float3 boundsMax; float crown;
    uint species, reserved, materialCount, flags;
    float4 volumeParams;
    float4 depthBounds;
    float4 rootForm;
    float4 lodForm;
};
cbuffer ShadowCascade : register(b2) {
    uint4 shadowCascade;
};

float3 PlantUp(ObjectInstance o) { return normalize(o.pos + float3(camPlane.xy, faceParams.y + faceParams.z)); }
float3 Scale(ObjectInstance o) {
    float2 own = PlanetFoliageOwn(o);
    float sourceWidth = rootForm.w > 0.0 ? rootForm.w : max(max(boundsMax.x - boundsMin.x, boundsMax.z - boundsMin.z), 1e-5);
    float spread = species == 2u ? 1.0 : o.axisY.y;
    const float height = GameVegetation() && species < SHRUB ? 1.0 : o.albedo.y > 0.0 ? o.albedo.y : volumeParams.z;
    return o.size * float3(crown * spread * own.x / sourceWidth, own.y * height, crown * spread * own.x / sourceWidth);
}
float3 ToWorld(float3 p, ObjectInstance o) {
    float3 up = PlantUp(o), side = o.axisX, axisZ = cross(side, up), s = Scale(o);
    return o.pos + side * p.x * s.x + up * p.y * s.y + axisZ * p.z * s.z;
}
float3 DirectionWorld(float3 n, ObjectInstance o) {
    const float3 up = PlantUp(o), s = Scale(o);
    float3 v = o.axisX * (n.x / s.x) + up * (n.y / s.y) + cross(o.axisX, up) * (n.z / s.z);
    return dot(v, v) > 1e-12 ? normalize(v) : up;
}

#include "FoliageWind.hlsli"

StructuredBuffer<FoliageMeshWind> meshWind : register(t41);
StructuredBuffer<uint> meshOrder : register(t42);
struct ExtraVertex { float4 colour; float4 shoot; float4 leaf; float4 info; };
StructuredBuffer<ExtraVertex> vertexExtra : register(t43);
struct Vertex { float3 pos; float3 normal; float2 uv; float material; };
StructuredBuffer<Vertex> mesh : register(t30);

Texture2DArray<float4> meshColour : register(t34);
SamplerState meshAnisotropicWrap : register(s1);

struct ShadowVOut {
    float4 position : SV_POSITION;
    float2 uv       : TEXCOORD0;
    nointerpolation uint material : TEXCOORD1;
    nointerpolation uint surfaceFlags : TEXCOORD2;
    nointerpolation float alphaTint : TEXCOORD3;
    nointerpolation float meshShare : TEXCOORD4;
    nointerpolation float presence : TEXCOORD5;
};

ShadowVOut VSMain(uint vertex : SV_VertexID, uint id : SV_InstanceID) {
    const uint order = meshOrder[id], instance = order & 0x7ffffu;
    const ObjectInstance o = plants[instance];
    const uint cascade = shadowCascade.x & 1u;
    const float3 scale = Scale(o);
    const float3 sourceCentre = 0.5 * (boundsMin + boundsMax);
    const float radius = length(0.5 * (boundsMax - boundsMin) * scale) + 0.25 * o.size + CrownBurial(o.burial);
    const float halfSpan = 0.5 * foliageShadowBias[cascade] / foliageShadowInfo.y;
    const float4 centre = mul(float4(ToWorld(sourceCentre, o), 1.0), foliageSunShadow[cascade]);
    const float depthRadius = radius / foliageShadowBias[2u + cascade];
    if (any(abs(centre.xy) > 1.0 + radius / halfSpan) || centre.z < -depthRadius || centre.z > 1.0 + depthRadius) {
        ShadowVOut outside = (ShadowVOut)0;
        outside.position = float4(0, 0, 2, 1);
        return outside;
    }
    const Vertex v = mesh[vertex];
    const bool leaf = (reserved & (1u << (uint)v.material)) != 0u;
    const bool trunk = !leaf;
    const bool rooted = species < SHRUB && (flags & 32u) != 0u;
    const float burial = trunk && !rooted ? CrownBurial(o.burial) * (1.0 - smoothstep(0.0, 0.03, v.pos.y)) : 0.0;
    float3 pos = ToWorld(v.pos, o) - PlantUp(o) * burial;
    float3 normal = DirectionWorld(v.normal, o);
    float contactWeight = 0.0;
    if (rooted && trunk) {
        const float3 up = PlantUp(o);
        float3 north = float3(faceX.y, faceY.y, faceZ.y); north -= up * dot(north, up);
        if (dot(north, north) < 1e-10) north = float3(0, 1, 0) - up * up.y;
        north = normalize(north); const float3 east = cross(up, north);
        const float rootRadius = PlantRootRadius(o.size, species == BROADLEAF ? o.axisY.y : 1.0, o.seed);
        const float3 sourceScale = Scale(o);
        const float3 delta = pos - o.pos, horizontal = delta - up * dot(up, delta);
        const float e = dot(horizontal, east), n = dot(horizontal, north);
        const uint contacts = asuint(o.albedo.z);
        const float flare = max(rootForm.y * sourceScale.y, 1.5 * rootForm.x * sourceScale.x);
        const float t = saturate((v.pos.y * sourceScale.y - flare) / max(2.0 * flare, 1e-5));
        const float fade = PlanetFoliageStoredWindShare(o);
        contactWeight = (1.0 - t * t * (3.0 - 2.0 * t)) * fade;
        const float correction = RootContactHeight(contacts, e, n, rootRadius) - min(0.25, 0.025 + 0.025 * rootRadius);
        pos += up * (contactWeight * correction);
    }
    if (contactWeight < 1.0) {
        const float3 anchored = pos;
        const FoliageMeshWind mw = meshWind[instance];
        if ((flags & 64u) != 0u) {
            const ExtraVertex extra = vertexExtra[vertex];
            AnimateFoliageWeightedPrepared(o, mw, v.pos.y, leaf, extra.shoot.xyz, extra.shoot.w, extra.leaf.xyz, extra.leaf.w, extra.info.x, pos, normal);
        } else {
            AnimateFoliagePrepared(o, mw, v.pos.y, leaf, pos, normal);
        }
        pos = lerp(pos, anchored, contactWeight);
    }

    ShadowVOut r;
    r.position = mul(float4(pos, 1.0), foliageSunShadow[cascade]);
    r.uv = v.uv;
    r.material = min((uint)v.material, materialCount - 1u);
    r.presence=CrownPresence(o.burial);
    r.surfaceFlags = (leaf ? 1u : 0u) | (((flags&GROUND_FLOWER_FLAG)!=0u && FlowerClosed(o.axisY.y)) ? 2u : 0u);
    const uint coverage = PlanetFoliageCoverageBits(o);
    r.meshShare = (coverage & CROWN_SHADOW_COVERAGE_BIT) != 0u ? float(coverage & 255u) / 255.0 : 1.0;
    r.alphaTint = (flags & 64u) != 0u ? vertexExtra[vertex].colour.a : 1.0;
    if (leaf && o.axisY.z<0.0) {
        const float3 relative=(v.pos-boundsMin)/max(boundsMax-boundsMin,0.001);
        r.alphaTint*=TreeLeafKeep(relative,o.seed,TreeLeafLoss(DrawTreeSeason(o.axisY.z)));
    }
    return r;
}

void PSMain(ShadowVOut i) {
    // A replacement may reach its own impostor sooner. Fade the near caster
    // across the same interval on the shadow texel grid, including its wood.
    if (i.meshShare < 1.0) {
        const float pattern = frac(52.9829189 * frac(dot(floor(i.position.xy), float2(0.06711056, 0.00583715))));
        if (pattern >= i.meshShare) discard;
    }
    if (i.presence<1.0) clip(i.presence-CrownScreenRank((uint2)i.position.xy,0u));
    if ((i.surfaceFlags&2u)!=0u && FlowerOrganHidden(i.uv.x,i.uv.y)) discard;
    if ((i.surfaceFlags&1u)!=0u) {
        const float alpha = meshColour.Sample(meshAnisotropicWrap, float3(i.uv, i.material)).a * i.alphaTint;
        if (alpha < 0.42)
            discard;
    }
}

#endif // PLANET_FOLIAGE_SHADOW_HLSLI
