#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "Mesh.hlsli"
#include "Materials.hlsli"
#include "OceanSurface.hlsli"
#include "ShingleRelief.hlsli"

StructuredBuffer<FaceVertex> verts : register(t0);

float MeshCellSizeAtVertex(uint id)
{
    const uint n = (uint)faceParams.w;
    const uint faceCount = (n + 1u) * (n + 1u);
    if (id < faceCount)
        return 2.0 * faceParams.x / n;
    const uint ring = (id - faceCount) / (4u * n) + 1u;
    return 2.0 * faceParams.x * exp2(ring * log2(ringParams.y)) / n;
}

float3 NeighbourPosition(uint id, float3 self)
{
    const float3 p = verts[id].pos;
    return (asuint(p.x) & 0x7fffffffu) > 0x7f800000u ? self : p;
}

bool MeshSurface(float2 xy, out float3 p)
{
    uint4 ids;
    float2 t;
    p = 0.0;
    if (!MeshCell(xy, ids, t))
        return false;
    const float3 a = verts[ids.x].pos, b = verts[ids.y].pos, c = verts[ids.z].pos, d = verts[ids.w].pos;
    if ((asuint(a.x) & 0x7fffffffu) > 0x7f800000u || (asuint(b.x) & 0x7fffffffu) > 0x7f800000u
        || (asuint(c.x) & 0x7fffffffu) > 0x7f800000u || (asuint(d.x) & 0x7fffffffu) > 0x7f800000u)
        return false;
    p = lerp(lerp(a, b, t.x), lerp(c, d, t.x), t.y);
    return true;
}

// Lean depth-only terrain vertex shader: bit-exact SV_POSITION matching VertexShader.hlsl while skipping
// MeshNeighbours, MeshSurface, Geology, and 17 PSInput outputs on >99.9% of vertices.
float4 VSMain(uint id : SV_VertexID) : SV_POSITION
{
    const float3 pos = verts[id].pos;
    if ((asuint(pos.x) & 0x7fffffffu) > 0x7f800000u)
        return float4(pos, 1.0);
    precise float3 renderPos = pos;
    if (erosionMode.w == 0u)
    {
        const float elevation = verts[id].elevation;
        const float waterStage = verts[id].water.w;
        if (elevation < 0.0 && waterStage <= 0.0)
        {
            const float3 dir = verts[id].dir;
            const float cellSize = MeshCellSizeAtVertex(id);
            const precise float2 rest = float2(dot(pos, waveAxisX.xyz), dot(pos, waveAxisY.xyz));
            const precise float3 displacement = OceanGeometry(rest, cellSize, elevation);
            precise float3 horizontal = waveAxisX.xyz * displacement.x + waveAxisY.xyz * displacement.z;
            horizontal -= dot(horizontal, dir) * dir;
            renderPos = pos + dir * displacement.y + horizontal;
        }
        else if (elevation > 0.0 && elevation < BEACH_ROOT_LIMIT
                 && ((uint)detailAnchor.w & SHINGLE_RELIEF_FLAG) != 0u
                 && ((uint)taa.z & BEACH_MATERIAL_FLAG) != 0u && TEXTURE_DETAIL > 0.0)
        {
            const float cellSize = MeshCellSizeAtVertex(id);
            [branch] if (cellSize < 0.24)
            {
                const FaceVertex v = verts[id];
                const float inlandWater = InlandSample(v.water.w, v.waterDepth, v.waterCoverage).x;
                [branch] if (inlandWater < 1.0)
                {
                    const float3 q = detailOrigin.xyz + v.pos.x * faceX.xyz + v.pos.y * faceY.xyz + v.pos.z * faceZ.xyz;
                    float3 geology = Geology(q, cellSize);
                    geology.x = lerp(geology.x, -0.6, v.volcanic);
                    [branch] if (BeachSedimentSupply(geology.x, v.volcanic).y > 0.001)
                    {
                        float dummyCell;
                        const uint4 nb = MeshNeighbours(id, dummyCell);
                        const float3 normal = cross(NeighbourPosition(nb.y, v.pos) - NeighbourPosition(nb.x, v.pos),
                                                    NeighbourPosition(nb.w, v.pos) - NeighbourPosition(nb.z, v.pos));
                        const float length2 = dot(normal, normal);
                        float3 unit = length2 > 0.0 ? normal * rsqrt(length2) : v.dir;
                        if (dot(unit, v.dir) < 0.0)
                            unit = -unit;
                        const uint n = (uint)faceParams.w;
                        const uint faceCount = (n + 1u) * (n + 1u);
                        const float2 xy = MeshPlanePoint(id < faceCount
                            ? (float2(id % (n + 1u), id / (n + 1u)) / n * 2.0 - 1.0) * faceParams.x
                            : BorderPoint((id - faceCount) % (4u * n), n) * faceParams.x * pow(ringParams.y, (float)((id - faceCount) / (4u * n) + 1u)));
                        {
                            float3 px, mx, py, my;
                            if (MeshSurface(xy + float2(0.50, 0.0), px) && MeshSurface(xy - float2(0.50, 0.0), mx)
                                && MeshSurface(xy + float2(0.0, 0.50), py) && MeshSurface(xy - float2(0.0, 0.50), my))
                            {
                                const float3 across = cross(px - mx, py - my);
                                const float aLen2 = dot(across, across);
                                if (aLen2 > 0.0)
                                {
                                    const float3 smoothUnit = across * rsqrt(aLen2) * (dot(across, v.dir) < 0.0 ? -1.0 : 1.0);
                                    unit = normalize(lerp(unit, smoothUnit, smoothstep(0.50, 0.20, cellSize)));
                                }
                            }
                        }
                        float3 decision = unit;
                        {
                            float3 px, mx, py, my;
                            if (MeshSurface(xy + float2(DECISION_BASELINE, 0.0), px) && MeshSurface(xy - float2(DECISION_BASELINE, 0.0), mx)
                                && MeshSurface(xy + float2(0.0, DECISION_BASELINE), py) && MeshSurface(xy - float2(0.0, DECISION_BASELINE), my))
                            {
                                const float3 across = cross(px - mx, py - my);
                                const float dLen2 = dot(across, across);
                                if (dLen2 > 0.0)
                                    decision = across * rsqrt(dLen2) * (dot(across, v.dir) < 0.0 ? -1.0 : 1.0);
                            }
                        }
                        float3 shore = unit;
                        {
                            float3 px, mx, py, my;
                            if (MeshSurface(xy + float2(SHORE_BASELINE, 0.0), px) && MeshSurface(xy - float2(SHORE_BASELINE, 0.0), mx)
                                && MeshSurface(xy + float2(0.0, SHORE_BASELINE), py) && MeshSurface(xy - float2(0.0, SHORE_BASELINE), my))
                            {
                                const float3 across = cross(px - mx, py - my);
                                const float sLen2 = dot(across, across);
                                if (sLen2 > 0.0)
                                    shore = across * rsqrt(sLen2) * (dot(across, v.dir) < 0.0 ? -1.0 : 1.0);
                            }
                        }
                        renderPos += v.dir * ShingleMeshHeight(q, v.elevation, v.dir, decision, shore,
                                                               float2(geology.x, v.volcanic), inlandWater, cellSize);
                    }
                }
            }
        }
    }
    precise float4 clipPos = mul(float4(renderPos, 1.0), viewProj);
    return clipPos;
}
