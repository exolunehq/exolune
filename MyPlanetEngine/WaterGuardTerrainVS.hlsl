#include "WaterGuardTerrain.hlsli"
#include "PlanetSettings.hlsli"
#include "Mesh.hlsli"
#include "ShingleRelief.hlsli"

StructuredBuffer<FaceVertex> guardTerrain : register(t0);

float3 GuardNeighbour(uint id, float3 fallback)
{
    const float3 p = guardTerrain[id].pos;
    return (asuint(p.x) & 0x7fffffffu) > 0x7f800000u ? fallback : p;
}

WaterGuardVertex VSMain(uint id : SV_VertexID)
{
    const FaceVertex v = guardTerrain[id];
    WaterGuardVertex output = (WaterGuardVertex)0;
    output.position = mul(float4(v.pos, 1.0), viewProj);
    output.clipRange = WaterGuardReach - output.position.w;
    output.relativePosition = v.pos;
    output.up = v.dir;
    output.normal = v.dir;
    output.surface = float4(v.elevation, v.volcanic, v.horizon, v.skyVis);
    output.inland = float4(InlandSample(v.water.w, v.waterDepth, v.waterCoverage), v.waterDistance);

    float cellSize;
    const uint4 neighbours = MeshNeighbours(id, cellSize);
    const float guardCell = WaterGuardStride * cellSize;
    output.meshScale = float3(guardCell, SlopeSpread(v.roughness, guardCell), v.barMobility);
    // Leave attributes available on both ends of triangles crossing the far plane or shoreline.
    if (!(output.clipRange >= -guardCell) || v.elevation < -guardCell)
        return output;

    const float3 across = GuardNeighbour(neighbours.y, v.pos) - GuardNeighbour(neighbours.x, v.pos);
    const float3 along = GuardNeighbour(neighbours.w, v.pos) - GuardNeighbour(neighbours.z, v.pos);
    const float3 normal = cross(across, along);
    const float squared = dot(normal, normal);
    if (squared > 0.0)
        output.normal = normal * rsqrt(squared) * (dot(normal, v.dir) < 0.0 ? -1.0 : 1.0);

    const float3 q = detailOrigin.xyz + v.pos.x * faceX.xyz + v.pos.y * faceY.xyz + v.pos.z * faceZ.xyz;
    output.geology = Geology(q, max(guardCell, 1.0));
    output.geology.x = lerp(output.geology.x, -0.6, v.volcanic);
    const float lift = ShingleMeshHeight(q, v.elevation, v.dir, output.normal, output.normal,
                                         float2(output.geology.x, v.volcanic), output.inland.x, guardCell);
    output.relativePosition += v.dir * lift;
    output.position = mul(float4(output.relativePosition, 1.0), viewProj);
    output.clipRange = WaterGuardReach - output.position.w;
    return output;
}
