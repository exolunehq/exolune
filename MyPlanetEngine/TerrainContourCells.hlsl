// Classifies every visible face cell into four indirect draw lists for terrain shading (D3DApp::Draw):
//   List 0 (shadePso):  cells where a pixel may refine its water/coast contour or mobile riverbank
//   List 1 (screenPso): non-contour wet/coastal face cells within mid range
//   List 2 (farPso):    non-contour face cells far away (minDist >= 10 km and minDist * taa.w >= 44 m -> PixelShaderFar)
//   List 3 (midPso):    non-contour face cells at mid distance (minDist >= 2 km and minDist * taa.w >= 8.5 m -> PixelShaderMid)
//   List 4 (dryScreen): non-contour dry inland face cells within mid range (PixelShaderDryNear / PixelShaderDryScreen)
// Rings stay in contiguous mIndexBufferView order so vertex-cache and L1/L2 locality are preserved.
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "HabitatReview.hlsli"
#include "RiverBank.hlsli"
#include "Mesh.hlsli"

StructuredBuffer<FaceVertex> verts : register(t0);  // the mesh as drawn
StructuredBuffer<FineSample> fine : register(t1);   // the fine grid as the pixels read it (FineNormals.hlsl)
RWByteAddressBuffer lists : register(u0);           // five contiguous index lists, each of stride 6 * n * n
RWByteAddressBuffer args : register(u1);            // five indexed draws' arguments, 20 bytes each

// ElevationSpread of SlopeSpread (Materials.hlsli) per roughness and metre of cell, at most: 0.37 x OCTAVE_SLOPE.
static const float SPREAD_SLOPE = 0.37 * 0.16;

bool IsCulledPos(float x)
{
    return (asuint(x) & 0x7fffffffu) > 0x7f800000u;
}

// Cooperative 8x8-cell tile cache for FineSample fields (e, inland.w, inland.x, barMobility; NaN .x when invalid).
static const uint FINE_TILE_MAX = 34u;
groupshared float4 gFineTile[FINE_TILE_MAX * FINE_TILE_MAX];
groupshared uint gTileNeedFine;

// Conservative contour test for a face cell (i, j), reading FineSample data from tile-shared cache when available.
bool MayRefineFace(uint i, uint j, uint n, int2 tileStart, int2 tileSize, bool cachedFine, out bool dryCell)
{
    dryCell = false;
    const uint sub = (uint)ringParams.w, cells = n * sub;
    const float faceCell = 2.0 * faceParams.x / n, fineCell = FineGridCell();
    const float2 lo = (float2(i, j) / n * 2.0 - 1.0) * faceParams.x;
    const float2 hi = lo + faceCell;
    float wLo = 1e30, wHi = -1e30, xLo = 1e30, xHi = -1e30, eLo = 1e30, eHi = -1e30, rough = 0.0, step = 0.0, bend = 0.0;
    const bool filterBank = ((uint)(taa.z + 0.5) & SHORE_FILTER_FLAG) != 0u;
    float mobile = 0.0;
    bool complete = ringParams.z > 0.0;
    [branch] if (ringParams.z > 0.0)
    {
        const int2 start = (int2)floor(FineGridIndex(lo)) - 1;
        const int2 count = (int2)floor(FineGridIndex(hi)) + 3 - start;
        float above[8], above2[8];
        [unroll] for (int k = 0; k < 8; ++k)
            above[k] = above2[k] = asfloat(0x7fc00000u);
        [loop] for (int y = 0; y < count.y; ++y)
        {
            float left = asfloat(0x7fc00000u), left2 = asfloat(0x7fc00000u);
            [unroll] for (int x = 0; x < 8; ++x)
            {
                if (x >= count.x) continue;
                const int2 at = clamp(start + int2(x, y), 0, (int)cells);
                float4 s;
                if (cachedFine)
                {
                    const int2 loc = at - tileStart;
                    s = gFineTile[loc.y * tileSize.x + loc.x];
                }
                else
                {
                    const uint id = (uint)at.y * (cells + 1u) + (uint)at.x;
                    const float4 terrain = fine[id].terrain;
                    if (dot(terrain.xyz, terrain.xyz) > 0.0)
                    {
                        const float4 inland = fine[id].inland;
                        s = float4(terrain.w, inland.w, inland.x, fine[id].barMobility);
                    }
                    else
                        s = float4(asfloat(0x7fc00000u), 0.0, 0.0, 0.0);
                }
                float e = s.x;
                if ((asuint(e) & 0x7fffffffu) <= 0x7f800000u)
                {
                    if (filterBank) mobile = max(mobile, s.w);
                    wLo = min(wLo, s.y), wHi = max(wHi, s.y);
                    xLo = min(xLo, s.z), xHi = max(xHi, s.z);
                    eLo = min(eLo, e), eHi = max(eHi, e);
                    if ((asuint(left) & 0x7fffffffu) <= 0x7f800000u) step = max(step, abs(e - left));
                    if ((asuint(above[x]) & 0x7fffffffu) <= 0x7f800000u) step = max(step, abs(e - above[x]));
                    if ((asuint(left) & 0x7fffffffu) <= 0x7f800000u && (asuint(left2) & 0x7fffffffu) <= 0x7f800000u)
                        bend = max(bend, abs(e - 2.0 * left + left2));
                    if ((asuint(above[x]) & 0x7fffffffu) <= 0x7f800000u && (asuint(above2[x]) & 0x7fffffffu) <= 0x7f800000u)
                        bend = max(bend, abs(e - 2.0 * above[x] + above2[x]));
                }
                else
                    complete = false;
                left2 = left, left = e;
                above2[x] = above[x], above[x] = e;
            }
        }
    }
    const float weight = complete ? ringParams.z * FineGridShare(max(abs(lo), abs(hi))) : 0.0;
    const bool fineOnly = weight >= 1.0;
    [unroll] for (uint c = 0; c < 4; ++c)
    {
        const FaceVertex v = verts[(j + c / 2) * (n + 1) + i + c % 2];
        rough = max(rough, v.roughness);
        [branch] if (!fineOnly)
        {
            const float x = InlandSample(v.water.w, v.waterDepth, v.waterCoverage).x;
            if (filterBank) mobile = max(mobile, v.barMobility);
            wLo = min(wLo, v.waterDistance), wHi = max(wHi, v.waterDistance);
            xLo = min(xLo, x), xHi = max(xHi, x);
        }
    }
    const float sampleCell = rcp(lerp(rcp(faceCell), rcp(fineCell), weight));
    const bool rivers = EROSION_RAVINES && EROSION_RIVERS && erosionMode.x >= 2u;
    const float band = 3.0 * (rivers ? lerp(CONTOUR_CHANNEL_BAND.x, CONTOUR_CHANNEL_BAND.z,
                                            smoothstep(CONTOUR_CHANNEL_BAND.y, CONTOUR_CHANNEL_BAND.w, sampleCell)) : 1.0) * sampleCell;
    [branch] if (!fineOnly)
        [unroll] for (int b = -1; b <= 2; ++b)
            [unroll] for (int a = -1; a <= 2; ++a)
            {
                const uint2 at = (uint2)clamp(int2(i, j) + int2(a, b), 0, (int)n);
                const float e = verts[at.y * (n + 1) + at.x].elevation;
                const float ex = verts[at.y * (n + 1) + min(at.x + 1, n)].elevation;
                const float ey = verts[min(at.y + 1, n) * (n + 1) + at.x].elevation;
                eLo = min(eLo, e), eHi = max(eHi, e);
                step = max(step, max(abs(ex - e), abs(ey - e)) * (fineCell / faceCell));
            }
    const float bankReach = RiverBarSearchRadius(sampleCell, faceCell, faceCell);
    if (filterBank && rivers && (mobile > 0.0 || (wLo < bankReach && wHi > -bankReach)))
        return true;
    if (!(wLo >= band) && !(wHi <= -band))
        return true;
    if (xHi > 0.0 && xLo < 1.0)
        return true;
    const float spread = SPREAD_SLOPE * rough * faceCell;
    const float slopeBand = 2.0 * step * sampleCell / fineCell, placed = 2.0 * bend;
    const float band2 = fineOnly ? placed : max(slopeBand, placed);
    const float heightBand = max(spread, band2) + 0.02 * sampleCell + 2.0;
    const float shoreLimit = max(50.0, 4.0 * heightBand + 20.0);
    dryCell = (eLo > shoreLimit) && (xHi <= 0.0) && (wLo >= max(bankReach, band)) && (mobile <= 0.0);
    return eLo < 3.0 * heightBand && eHi > -3.0 * heightBand;
}

[numthreads(8, 8, 1)]
void CSMain(uint3 dtid : SV_DispatchThreadID, uint3 gid : SV_GroupID, uint tid : SV_GroupIndex)
{
    const uint n = (uint)faceParams.w;
    const uint faceCells = n * n;
    const uint i = dtid.x, j = dtid.y;
    const bool inRange = i < n && j < n;

    if (tid == 0u) gTileNeedFine = 0u;
    GroupMemoryBarrierWithGroupSync();

    bool visible = false;
    bool nan0 = true, nan1 = true, nan2 = true, nan3 = true;
    float3 p0 = 0.0, p1 = 0.0, p2 = 0.0, p3 = 0.0;
    uint3 tri0 = 0u, tri1 = 0u;

    if (inRange)
    {
        const uint v0 = j * (n + 1u) + i, v1 = v0 + 1u, v2 = v0 + n + 1u, v3 = v2 + 1u;
        p0 = verts[v0].pos; p1 = verts[v1].pos; p2 = verts[v2].pos; p3 = verts[v3].pos;
        nan0 = IsCulledPos(p0.x); nan1 = IsCulledPos(p1.x);
        nan2 = IsCulledPos(p2.x); nan3 = IsCulledPos(p3.x);
        visible = !(nan1 || nan2 || (nan0 && nan3));
        if (visible)
        {
            tri0 = uint3(v0, v2, v1);
            tri1 = uint3(v2, v3, v1);
            if (ringParams.z > 0.0 && screenRelief.z <= 0.0)
                InterlockedOr(gTileNeedFine, 1u);
        }
    }
    GroupMemoryBarrierWithGroupSync();

    int2 tileStart = 0, tileSize = 0;
    bool cachedFine = false;
    if (gTileNeedFine != 0u)
    {
        const uint sub = (uint)ringParams.w, cells = n * sub;
        const float2 loTile = (float2(gid.xy * 8u) / n * 2.0 - 1.0) * faceParams.x;
        const float2 hiTile = (float2(min(gid.xy * 8u + 8u, n.xx)) / n * 2.0 - 1.0) * faceParams.x;
        tileStart = clamp((int2)floor(FineGridIndex(loTile)) - 1, 0, (int)cells);
        const int2 tileMax = clamp((int2)floor(FineGridIndex(hiTile)) + 3, 0, (int)cells);
        tileSize = tileMax - tileStart + 1;
        cachedFine = tileSize.x <= (int)FINE_TILE_MAX && tileSize.y <= (int)FINE_TILE_MAX;
        if (cachedFine)
        {
            const uint total = (uint)(tileSize.x * tileSize.y);
            for (uint k = tid; k < total; k += 64u)
            {
                const int2 at = tileStart + int2((int)(k % (uint)tileSize.x), (int)(k / (uint)tileSize.x));
                const uint id = (uint)at.y * (cells + 1u) + (uint)at.x;
                const float4 terrain = fine[id].terrain;
                if (dot(terrain.xyz, terrain.xyz) > 0.0)
                {
                    const float4 inland = fine[id].inland;
                    gFineTile[k] = float4(terrain.w, inland.w, inland.x, fine[id].barMobility);
                }
                else
                    gFineTile[k] = float4(asfloat(0x7fc00000u), 0.0, 0.0, 0.0);
            }
        }
    }
    GroupMemoryBarrierWithGroupSync();

    bool whole = false;
    bool farCell = false;
    bool midCell = false;
    bool dryCell = false;
    if (visible)
    {
        whole = true;
        [branch] if (screenRelief.z <= 0.0)
            whole = MayRefineFace(i, j, n, tileStart, tileSize, cachedFine, dryCell);
        if (!whole)
        {
            float minCornerDist = 1e30;
            if (!nan0) minCornerDist = min(minCornerDist, length(p0));
            if (!nan1) minCornerDist = min(minCornerDist, length(p1));
            if (!nan2) minCornerDist = min(minCornerDist, length(p2));
            if (!nan3) minCornerDist = min(minCornerDist, length(p3));
            const float minDist = minCornerDist - 0.75 * (2.0 * faceParams.x / (float)n);
            farCell = minDist >= 10000.0 && minDist * taa.w >= 44.0;
            midCell = !farCell && minDist >= 2000.0 && minDist * taa.w >= 8.5;
        }
    }

    const bool list0 = visible && whole;
    const bool list1 = visible && !whole && !farCell && !midCell && !dryCell;
    const bool list2 = visible && !whole && farCell;
    const bool list3 = visible && !whole && midCell;
    const bool list4 = visible && !whole && !farCell && !midCell && dryCell;

    const uint c0 = WaveActiveCountBits(list0), c1 = WaveActiveCountBits(list1), c2 = WaveActiveCountBits(list2), c3 = WaveActiveCountBits(list3), c4 = WaveActiveCountBits(list4);
    const uint r0 = WavePrefixCountBits(list0), r1 = WavePrefixCountBits(list1), r2 = WavePrefixCountBits(list2), r3 = WavePrefixCountBits(list3), r4 = WavePrefixCountBits(list4);
    uint b0 = 0u, b1 = 0u, b2 = 0u, b3 = 0u, b4 = 0u;
    if (WaveIsFirstLane())
    {
        if (c0 > 0u) args.InterlockedAdd(0,  6u * c0, b0);
        if (c1 > 0u) args.InterlockedAdd(20, 6u * c1, b1);
        if (c2 > 0u) args.InterlockedAdd(40, 6u * c2, b2);
        if (c3 > 0u) args.InterlockedAdd(60, 6u * c3, b3);
        if (c4 > 0u) args.InterlockedAdd(80, 6u * c4, b4);
    }
    b0 = WaveReadLaneFirst(b0);
    b1 = WaveReadLaneFirst(b1);
    b2 = WaveReadLaneFirst(b2);
    b3 = WaveReadLaneFirst(b3);
    b4 = WaveReadLaneFirst(b4);
    if (!visible)
        return;

    const uint listStride = 6u * faceCells;
    const uint localAt = list0 ? (b0 + 6u * r0) : (list1 ? (b1 + 6u * r1) : (list2 ? (b2 + 6u * r2) : (list3 ? (b3 + 6u * r3) : (b4 + 6u * r4))));
    const uint at = (list0 ? 0u : (list1 ? listStride : (list2 ? 2u * listStride : (list3 ? 3u * listStride : 4u * listStride)))) + localAt;
    lists.Store3(4u * at, tri0);
    lists.Store3(4u * (at + 3u), tri1);
}
