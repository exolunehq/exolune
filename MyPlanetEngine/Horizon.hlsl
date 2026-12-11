// The one march toward the sun at each visible vertex (Shadows.hlsli), into the vertices the terrain pass has just
// written: the terrain's horizon, and its column's shadow height. The pixels interpolate the horizon and take the
// sun's share above it: interpolated as an angle, the shadow's edge falls between the vertices, as sharp as the sun's
// disc and the pixel allow (docs/recherche-ombres-relief.md). The atmosphere reads the shadow height between the
// vertices: the air below it scatters only the sky's light (docs/recherche-rayons.md).
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "SurfaceStack.hlsli" // for Terrain.hlsli, not called
#include "Terrain.hlsli"
#include "Mesh.hlsli"
#include "Materials.hlsli"
#define SHADOW_MESH RWStructuredBuffer<FaceVertex>
#define SHADOW_HEIGHTS RWStructuredBuffer<float>
#include "Shadows.hlsli"

RWStructuredBuffer<FaceVertex> verts : register(u0); // the terrain pass's output
RWStructuredBuffer<float> heights : register(u1);    // compact 4-byte clamped elevation sidecar (NaN when culled)

// 8x8 spatial tile layout matching TerrainCompute.hlsl: all 32 lanes of a warp are compact 2D neighbours,
// maximizing L1 cache locality and minimizing loop-length divergence across SunHorizon and SkyVisibility.
[numthreads(64, 1, 1)]
void CSMain(uint3 groupId : SV_GroupID, uint threadInGroup : SV_GroupIndex)
{
    const uint n = (uint)faceParams.w;
    const uint faceVertexCount = (n + 1u) * (n + 1u);
    const uint ringCount = (uint)ringParams.x;
    const uint across = (n + 8u) / 8u, faceTiles = across * across, group = groupId.x;
    const uint alongTiles = n / 2u;
    uint id;
    float2 xy;
    float cellSize;
    const float halfWidth = faceParams.x;
    if (group < faceTiles)
    {
        const uint2 ij = uint2(group % across, group / across) * 8u + uint2(threadInGroup & 7u, threadInGroup >> 3u);
        if (any(ij > n))
            return;
        id = ij.y * (n + 1u) + ij.x;
        xy = (float2(ij) / (float)n * 2.0 - 1.0) * halfWidth;
        cellSize = 2.0 * halfWidth / (float)n;
    }
    else
    {
        const uint g = group - faceTiles;
        const uint ring = (g / alongTiles) * 8u + (threadInGroup >> 3u);
        const uint along = (g % alongTiles) * 8u + (threadInGroup & 7u);
        if (ring >= ringCount)
            return;
        id = faceVertexCount + ring * 4u * n + along;
        const float ringHalfWidth = halfWidth * pow(ringParams.y, (float)(ring + 1u));
        xy = BorderPoint(along, n) * ringHalfWidth;
        cellSize = 2.0 * ringHalfWidth / (float)n;
    }

    const float hSelf = heights[id];
    if ((asuint(hSelf) & 0x7fffffffu) > 0x7f800000u) // culled (NaN): 4-byte early exit
        return;

    // Test screen visibility BEFORE reading 96-byte FaceVertex or computing MeshNeighbours:
    // shadow-margin-only vertices (~40% of non-culled) exit without touching verts[id].
    xy = MeshPlanePoint(xy);
    const float R = faceParams.y, camAltitude = faceParams.z;
    float3 d;
    float r2, L;
    PlanePoint(xy, R, d, r2, L);
    const float3 low = RelativePosition(d, r2, L, R, camAltitude, TERRAIN_MIN_HEIGHT);
    const float3 high = low + d * (TERRAIN_MAX_HEIGHT - TERRAIN_MIN_HEIGHT);
    if (!MaybeVisible(low, high, 0.0, 6.0 * cellSize))
    {
        if (camPlane.z > 0.0)
        {
            verts[id].horizon = -1.5707964; // as TerrainCompute.hlsl leaves it
            verts[id].shadow = 0.0;
            verts[id].skyVis = 1.0;
        }
        return;
    }

    const float3 vPos = verts[id].pos;
    const float3 vDir = verts[id].dir;
    const float vElev = verts[id].elevation;
    float shadow;
    verts[id].horizon = SunHorizon(heights, xy, vPos, vDir, hSelf, shadow);
    verts[id].shadow = shadow;
#ifdef AIRLESS_SURFACE
    verts[id].skyVis = 1.0;
#else
    if (vElev > -2.0 && cellSize < 11334.0)
    {
        const float skyPad = max(4.0 * cellSize, 8.0);
        bool needSkyVis = MaybeVisible(vPos, vPos, 0.0, skyPad);
        if (!needSkyVis && camForward.w > 0.5)
        {
            const float fwd = dot(vPos, camForward.xyz);
            const float guardDist = 4300.0 + skyPad;
            if (fwd > -skyPad && dot(vPos, vPos) < guardDist * guardDist)
            {
                const float z = max(fwd, 0.0);
                needSkyVis = abs(dot(vPos, camRight.xyz)) <= 1.65 * camRight.w * z + skyPad
                          && abs(dot(vPos, camUp.xyz)) <= 2.25 * camUp.w * z + skyPad;
            }
        }
        if (needSkyVis)
        {
            float unusedCell;
            const uint4 nb = cellSize >= 0.50 ? MeshNeighbours(id, unusedCell) : uint4(0u, 0u, 0u, 0u);
            verts[id].skyVis = SkyVisibility(verts, heights, xy, vPos, vDir, hSelf, nb, cellSize);
        }
        else
            verts[id].skyVis = 1.0;
    }
    else
        verts[id].skyVis = 1.0;
#endif
}
