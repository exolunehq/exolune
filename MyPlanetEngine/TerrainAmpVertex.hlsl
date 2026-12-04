// TerrainAmpVertex.hlsl - bit-exact watertight 8x8 instanced sub-grid vertex shader for steep cliffs & rocky slopes.
// Binds mAmpQuadList on t8 (free vertex root SRV slot in mRootSignature) and evaluates shared EvalCliffMicro(q).
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "CityLand.hlsli"
#include "Mesh.hlsli"
#include "Materials.hlsli"
#define TERRAIN_AMP_MESH_HELPERS
#include "TerrainAmpCommon.hlsli"

StructuredBuffer<FaceVertex> verts : register(t0);
StructuredBuffer<uint4> ampQuads : register(t8);

float3 CornerBasisNormal(uint id, float3 unitNormal, float cellSize, float baseline)
{
    if (cellSize >= baseline)
        return unitNormal;
    const float2 xy = AmpVertexPlaneXY(id);
    float3 px, mx, py, my;
    if (AmpMeshSurface(verts, xy + float2(baseline, 0.0), px) && AmpMeshSurface(verts, xy - float2(baseline, 0.0), mx)
        && AmpMeshSurface(verts, xy + float2(0.0, baseline), py) && AmpMeshSurface(verts, xy - float2(0.0, baseline), my))
    {
        const float3 across = cross(px - mx, py - my);
        const float l2 = dot(across, across);
        if (l2 > 0.0)
            return across * rsqrt(l2) * (dot(across, verts[id].dir) < 0.0 ? -1.0 : 1.0);
    }
    return unitNormal;
}

PSInput VSMain(uint vertexId : SV_VertexID, uint instanceId : SV_InstanceID)
{
    const uint4 qIds = ampQuads[instanceId];
    const uint ix = vertexId % 9u, iy = vertexId / 9u;
    const float u = (float)ix * 0.125; // exact binary power of 2 -> bit-identical along shared edges!
    const float v = (float)iy * 0.125;

    const FaceVertex v00 = verts[qIds.x], v10 = verts[qIds.y], v01 = verts[qIds.z], v11 = verts[qIds.w];
    float c00, c10, c01, c11;
    float3 u00, u10, u01, u11;
    const float4 a00 = VertexAmpData(verts, qIds.x, c00, u00);
    const float4 a10 = VertexAmpData(verts, qIds.y, c10, u10);
    const float4 a01 = VertexAmpData(verts, qIds.z, c01, u01);
    const float4 a11 = VertexAmpData(verts, qIds.w, c11, u11);

    // Bilinear interpolation across the quad (exact symmetry along every boundary edge!).
    const float w00 = (1.0 - u) * (1.0 - v), w10 = u * (1.0 - v), w01 = (1.0 - u) * v, w11 = u * v;

    const float3 basePos   = v00.pos * w00 + v10.pos * w10 + v01.pos * w01 + v11.pos * w11;
    const float3 dir       = normalize(v00.dir * w00 + v10.dir * w10 + v01.dir * w01 + v11.dir * w11);
    const float  elevation = v00.elevation * w00 + v10.elevation * w10 + v01.elevation * w01 + v11.elevation * w11;
    const float  roughness = v00.roughness * w00 + v10.roughness * w10 + v01.roughness * w01 + v11.roughness * w11;
    const float  volcanic  = v00.volcanic  * w00 + v10.volcanic  * w10 + v01.volcanic  * w01 + v11.volcanic  * w11;
    const float  horizon   = v00.horizon   * w00 + v10.horizon   * w10 + v01.horizon   * w01 + v11.horizon   * w11;
    const float  skyVis    = v00.skyVis    * w00 + v10.skyVis    * w10 + v01.skyVis    * w01 + v11.skyVis    * w11;
    const float  cellSize  = c00 * w00 + c10 * w10 + c01 * w01 + c11 * w11;
    const float3 baseNorm  = normalize(u00 * w00 + u10 * w10 + u01 * w01 + u11 * w11);
    const float3 wallN     = normalize(a00.xyz * w00 + a10.xyz * w10 + a01.xyz * w01 + a11.xyz * w11);
    const float  ampW      = a00.w * w00 + a10.w * w10 + a01.w * w01 + a11.w * w11;

    // Undisplaced material decision & shore normals (principes.md: never make material decisions on micro-displacement!).
    const float3 d00 = CornerBasisNormal(qIds.x, u00, c00, DECISION_BASELINE);
    const float3 d10 = CornerBasisNormal(qIds.y, u10, c10, DECISION_BASELINE);
    const float3 d01 = CornerBasisNormal(qIds.z, u01, c01, DECISION_BASELINE);
    const float3 d11 = CornerBasisNormal(qIds.w, u11, c11, DECISION_BASELINE);
    const float3 decision = normalize(d00 * w00 + d10 * w10 + d01 * w01 + d11 * w11);

    const float3 s00 = CornerBasisNormal(qIds.x, u00, c00, SHORE_BASELINE);
    const float3 s10 = CornerBasisNormal(qIds.y, u10, c10, SHORE_BASELINE);
    const float3 s01 = CornerBasisNormal(qIds.z, u01, c01, SHORE_BASELINE);
    const float3 s11 = CornerBasisNormal(qIds.w, u11, c11, SHORE_BASELINE);
    const float3 shore = normalize(s00 * w00 + s10 * w10 + s01 * w01 + s11 * w11);

    // Geology from base position q, matching VertexShader.hlsl.
    const float3 qBase = detailOrigin.xyz + basePos.x * faceX.xyz + basePos.y * faceY.xyz + basePos.z * faceZ.xyz;
    float4 geology = float4(Geology(qBase, cellSize), volcanic);
    geology.x = lerp(geology.x, -0.6, volcanic);

    // Evaluate watertight zero-mean geological micro-relief at sub-cell resolution (cellSize / 8).
    const float3 upPlanet = dir.x * faceX.xyz + dir.y * faceY.xyz + dir.z * faceZ.xyz;
    const float subCell = cellSize * 0.125;
    float3 renderPos = basePos;
    float3 litNormal = baseNorm;
    if (ampW > 1e-4)
    {
        const CliffMicro cm = EvalCliffMicro(qBase, elevation, upPlanet, geology.x, subCell, 0.0, false);
        const float3 dWall = normalize(lerp(dir, wallN, 0.78)); // outward cliff face + slight upward bench lift
        renderPos = basePos + dWall * (ampW * cm.displacement);
        // Analytical displaced lighting normal (tangent projection of planet-frame gradient into face frame).
        const float3 gradFace = float3(dot(cm.gradPlanet, faceX.xyz), dot(cm.gradPlanet, faceY.xyz), dot(cm.gradPlanet, faceZ.xyz));
        const float3 tanGrad = gradFace - dot(gradFace, baseNorm) * baseNorm;
        litNormal = normalize(baseNorm - (ampW * 0.85) * tanGrad);
    }

    PSInput output;
    output.position    = mul(float4(renderPos, 1.0), viewProj);
    output.pos         = renderPos;
    output.seaParam    = float2(dot(renderPos, waveAxisX.xyz), dot(renderPos, waveAxisY.xyz));
    output.seaHeight   = 0.0;
    output.shingleHeight = 0.0;
    output.dir         = dir;
    output.elevation   = elevation;
    output.water       = float4(0, 0, 0, v00.barMobility * w00 + v10.barMobility * w10 + v01.barMobility * w01 + v11.barMobility * w11);
    output.inland      = float4(0.0, 0.0, 0.0, 1e6);
    output.normal      = litNormal;
    output.decision    = decision;
    output.shore       = shore;
    output.cellSize    = cellSize;
    output.chart       = float3(0.0, 0.0, 2.0); // z == 2.0 signals amplified sub-grid to PixelShader
    output.corner      = 0.0;
    output.slopeSpread = SlopeSpread(roughness, cellSize);
    output.geology     = geology;
    output.horizon     = float2(horizon, skyVis);
#if TERRAIN_FOLD_REVIEW
    output.folded      = 0.0;
    output.foldParent  = float4(0,0,0,elevation);
#endif
    return output;
}
