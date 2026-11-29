// TerrainCellDispatch.hlsl - unified per-frame terrain quad classifier over the face + inner near rings:
//   1. Frustum-culled (NaN) quads -> skipped completely before VS.
//   2. Steep dry rock/cliff quads (cellSize < AMP_MAX_CELL) -> routed to ampQuads for watertight 8x8 micro-geometry!
//   3. Water/shore contour quads -> routed to coarse list 0 (whole pixel shader).
//   4. Dry non-amplified face + near-ring quads -> routed to coarse list 1 (fast PixelShaderScreenNear!).
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "CityLand.hlsli"
#include "Mesh.hlsli"
#include "Materials.hlsli"
#define TERRAIN_AMP_MESH_HELPERS
#include "TerrainAmpCommon.hlsli"

StructuredBuffer<FaceVertex> verts : register(t0);
StructuredBuffer<FineSample> fine : register(t1);
RWByteAddressBuffer lists : register(u0);            // coarse contour indices [0..listHalf), coarse fast dry [listHalf..)
RWByteAddressBuffer args : register(u1);             // [0]: whole DrawIndexed, [20]: fast DrawIndexed, [40]: amp DrawIndexed
RWStructuredBuffer<uint4> ampQuads : register(u2);   // 4 corner vertex IDs (q00, q10, q01, q11) per amplified quad

cbuffer CellDispatch : register(b1)
{
    uint4 cellDispatch; // x: activeAmpRings (0..256), y: maxAmpQuads, z: totalQuads, w: listHalfStride (uints)
};

static const float SPREAD_SLOPE = 0.37 * 0.16;

bool FaceMayRefine(uint i, uint j, uint n)
{
    const uint sub = (uint)ringParams.w, cells = n * sub;
    const float faceCell = 2.0 * faceParams.x / n, fineCell = FineGridCell();
    const float2 lo = (float2(i, j) / n * 2.0 - 1.0) * faceParams.x;
    const float2 hi = lo + faceCell;
    float wLo = 1e30, wHi = -1e30, xLo = 1e30, xHi = -1e30, eLo = 1e30, eHi = -1e30, rough = 0.0, step = 0.0, bend = 0.0;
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
                const uint2 at = (uint2)clamp(start + int2(x, y), 0, (int)cells);
                const uint id = at.y * (cells + 1) + at.x;
                const float4 terrain = fine[id].terrain;
                float e = asfloat(0x7fc00000u);
                [branch] if (dot(terrain.xyz, terrain.xyz) > 0.0)
                {
                    const float4 inland = fine[id].inland;
                    e = terrain.w;
                    wLo = min(wLo, inland.w), wHi = max(wHi, inland.w);
                    xLo = min(xLo, inland.x), xHi = max(xHi, inland.x);
                    eLo = min(eLo, e), eHi = max(eHi, e);
                    if (!isnan(left)) step = max(step, abs(e - left));
                    if (!isnan(above[x])) step = max(step, abs(e - above[x]));
                    if (!isnan(left) && !isnan(left2)) bend = max(bend, abs(e - 2.0 * left + left2));
                    if (!isnan(above[x]) && !isnan(above2[x])) bend = max(bend, abs(e - 2.0 * above[x] + above2[x]));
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
    if (!(wLo >= band) && !(wHi <= -band))
        return true;
    if (xHi > 0.0 && xLo < 1.0)
        return true;
    const float spread = SPREAD_SLOPE * rough * faceCell;
    const float slopeBand = 2.0 * step * sampleCell / fineCell, placed = 2.0 * bend;
    const float band2 = fineOnly ? placed : max(slopeBand, placed);
    const float heightBand = max(spread, band2) + 0.02 * sampleCell + 2.0;
    return eLo < 3.0 * heightBand && eHi > -3.0 * heightBand;
}

// Conservative dry/contour test for ring quads (no fine grid on outer rings): routes dry inland hills to fast ScreenNear!
bool RingMayRefine(uint4 qIds, float ringCell)
{
    float wLo = 1e30, wHi = -1e30, xLo = 1e30, xHi = -1e30, eLo = 1e30, eHi = -1e30, rough = 0.0;
    [unroll] for (uint c = 0; c < 4; ++c)
    {
        const FaceVertex v = verts[qIds[c]];
        rough = max(rough, v.roughness);
        const float x = InlandSample(v.water.w, v.waterDepth, v.waterCoverage).x;
        wLo = min(wLo, v.waterDistance), wHi = max(wHi, v.waterDistance);
        xLo = min(xLo, x), xHi = max(xHi, x);
        eLo = min(eLo, v.elevation), eHi = max(eHi, v.elevation);
    }
    const bool rivers = EROSION_RAVINES && EROSION_RIVERS && erosionMode.x >= 2u;
    const float band = 3.5 * (rivers ? lerp(CONTOUR_CHANNEL_BAND.x, CONTOUR_CHANNEL_BAND.z,
                                            smoothstep(CONTOUR_CHANNEL_BAND.y, CONTOUR_CHANNEL_BAND.w, ringCell)) : 1.0) * ringCell;
    if (!(wLo >= band) && !(wHi <= -band))
        return true;
    if (xHi > 0.0 && xLo < 1.0)
        return true;
    const float heightBand = SPREAD_SLOPE * rough * ringCell + 0.05 * ringCell + 4.0;
    return eLo < 3.0 * heightBand && eHi > -3.0 * heightBand;
}

bool VertexCulled(uint id)
{
    return (asuint(verts[id].pos.x) & 0x7fffffffu) > 0x7f800000u;
}

[numthreads(64, 1, 1)]
void CSMain(uint3 id : SV_DispatchThreadID)
{
    const uint n = (uint)faceParams.w;
    const uint faceQuads = n * n;
    const uint ringWidth = 4u * n;
    const uint totalQuads = cellDispatch.z;
    const bool inRange = id.x < totalQuads;

    uint4 qIds = 0;
    bool isFace = false;
    uint fi = 0, fj = 0;
    float approxCell = 0.0;
    bool visible = false;

    if (inRange)
    {
        isFace = id.x < faceQuads;
        if (isFace)
        {
            fi = id.x % n; fj = id.x / n;
            const uint v0 = fj * (n + 1u) + fi;
            qIds = uint4(v0, v0 + 1u, v0 + n + 1u, v0 + n + 2u);
            approxCell = 2.0 * faceParams.x / (float)n;
        }
        else
        {
            const uint rIdx = id.x - faceQuads;
            const uint ring = rIdx / ringWidth + 1u; // 1 .. activeAmpRings
            const uint b = rIdx % ringWidth;
            qIds = uint4(RingVertex(ring - 1u, b, n), RingVertex(ring - 1u, b + 1u, n),
                         RingVertex(ring, b, n), RingVertex(ring, b + 1u, n));
            approxCell = 2.0 * faceParams.x * pow(ringParams.y, (float)ring) / (float)n;
        }
        visible = !VertexCulled(qIds.x) && !VertexCulled(qIds.y) && !VertexCulled(qIds.z) && !VertexCulled(qIds.w);
    }

    bool wantAmp = false;
    bool wantWhole = false;
    bool wantFast = false;

    if (visible)
    {
        // Check if any corner qualifies for 8x8 cliff/ledge micro-geometry amplification.
        if (screenRelief.z <= 0.0 && erosionMode.w == 0u && approxCell < AMP_MAX_CELL * 1.05 && cellDispatch.y > 0u)
        {
            float c0, c1, c2, c3;
            float3 n0, n1, n2, n3;
            const float w0 = VertexAmpData(verts, qIds.x, c0, n0).w;
            const float w1 = VertexAmpData(verts, qIds.y, c1, n1).w;
            const float w2 = VertexAmpData(verts, qIds.z, c2, n2).w;
            const float w3 = VertexAmpData(verts, qIds.w, c3, n3).w;
            if (max(max(w0, w1), max(w2, w3)) > 0.0)
                wantAmp = true;
        }

        if (!wantAmp)
        {
            if (screenRelief.z > 0.0)
                wantWhole = true;
            else if (isFace)
                wantWhole = FaceMayRefine(fi, fj, n);
            else
                wantWhole = RingMayRefine(qIds, approxCell);
            wantFast = !wantWhole;
        }
    }

    // Reserve amp slots first; if amp capacity ever fills, gracefully demote overflow quads to coarse fast dry!
    const uint ampCount = WaveActiveCountBits(wantAmp);
    const uint ampRank  = WavePrefixCountBits(wantAmp);
    uint ampBase = 0u;
    if (WaveIsFirstLane() && ampCount > 0u)
        args.InterlockedAdd(44u, ampCount, ampBase); // D3D12_DRAW_INDEXED_ARGUMENTS[2].InstanceCount
    ampBase = WaveReadLaneFirst(ampBase);

    if (wantAmp)
    {
        const uint slot = ampBase + ampRank;
        if (slot < cellDispatch.y)
        {
            ampQuads[slot] = qIds;
        }
        else
        {
            // Overflow fallback: clamp InstanceCount later via min or demote to fast coarse list.
            wantAmp = false;
            wantFast = true;
        }
    }

    const uint wholeCount = WaveActiveCountBits(wantWhole);
    const uint fastCount  = WaveActiveCountBits(wantFast);
    const uint wholeRank  = WavePrefixCountBits(wantWhole);
    const uint fastRank   = WavePrefixCountBits(wantFast);
    uint wholeBase = 0u, fastBase = 0u;
    if (WaveIsFirstLane())
    {
        if (wholeCount > 0u) args.InterlockedAdd(0u, 6u * wholeCount, wholeBase);
        if (fastCount > 0u)  args.InterlockedAdd(20u, 6u * fastCount, fastBase);
    }
    wholeBase = WaveReadLaneFirst(wholeBase);
    fastBase  = WaveReadLaneFirst(fastBase);

    if (wantWhole || wantFast)
    {
        const uint at = wantWhole ? (wholeBase + 6u * wholeRank) : (cellDispatch.w + fastBase + 6u * fastRank);
        if (isFace)
        {
            lists.Store3(4u * at, uint3(qIds.x, qIds.z, qIds.y));
            lists.Store3(4u * (at + 3u), uint3(qIds.z, qIds.w, qIds.y));
        }
        else
        {
            lists.Store3(4u * at, uint3(qIds.x, qIds.z, qIds.w));
            lists.Store3(4u * (at + 3u), uint3(qIds.x, qIds.w, qIds.y));
        }
    }
}
