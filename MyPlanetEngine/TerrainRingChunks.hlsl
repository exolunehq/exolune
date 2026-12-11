// Classifies 32-quad chunks of every terrain ring (1 threadgroup per ring) and coalesces contiguous
// same-bucket runs into Multi-Draw-Indirect commands referencing mIndexBufferView directly
// (zero index copying, full vertex-cache locality, ~8x fewer indirect draws):
//   Bucket 0: contour && near && !cornice  -> mTerrainShadeNearPSO
//   Bucket 1: contour && !near && !cornice -> mTerrainShadePSO
//   Bucket 2: !contour && near && !cornice -> mTerrainShadeScreenNearPSO
//   Bucket 3: !contour && !near && !mid && !far && !dry && !cornice -> mTerrainShadeScreenPSO
//   Bucket 4: !contour && far && !cornice  -> mTerrainShadeFarPSO
//   Bucket 5: contour && cornice           -> corniceShade (PATCHLIST, ONLY chunks with active cliff cornice/fold!)
//   Bucket 6: !contour && cornice          -> corniceScreen (PATCHLIST, ONLY chunks with active cliff cornice/fold!)
//   Bucket 7: !contour && dry && !mid && !far && !cornice -> mTerrainShadeDryPSO
//   Bucket 8: !contour && mid && !far && !cornice         -> mTerrainShadeMidPSO
//   Bucket 9: !contour && drySurface && near && !cornice  -> mTerrainShadeDryNearPSO
//   Bucket 10: !contour && drySurface && !near && !mid && !far && !dry && !cornice -> mTerrainShadeDryScreenPSO
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "HabitatReview.hlsli"
#include "RiverBank.hlsli"
#include "Mesh.hlsli"

cbuffer RingChunkSettings : register(b1)
{
    uint  ringCount;
    uint  corniceStart;
    uint  corniceEnd;
    float nearDistLimit;
};

StructuredBuffer<FaceVertex> verts : register(t0);
RWByteAddressBuffer ringArgs : register(u0);   // 9 buckets * MAX_RING_CHUNKS * 20 bytes
RWByteAddressBuffer ringCounts : register(u1); // 9 uints

static const uint  CHUNKS_PER_RING = 24u; // 768 quads / 32 quads per chunk
static const uint  MAX_RING_CHUNKS = 2048u * 12u; // max disjoint same-bucket runs per ring = 12
static const uint  BUCKET_STRIDE_BYTES = MAX_RING_CHUNKS * 20u;
static const float SPREAD_SLOPE = 0.37 * 0.16;

bool IsCulledPos(float x)
{
    return (asuint(x) & 0x7fffffffu) > 0x7f800000u;
}

uint RingVertexIndex(uint ring, uint b, uint n, uint faceVerts, uint ringVerts)
{
    if (b >= ringVerts) b -= ringVerts;
    return ring == 0u ? FaceBorderVertex(b, n) : faceVerts + (ring - 1u) * ringVerts + b;
}

groupshared float4 gInnerPosE[129];
groupshared float4 gInnerMeta[129];
groupshared float4 gOuterPosE[129];
groupshared float4 gOuterMeta[129];
groupshared uint   gInnerCornice[129];
groupshared uint   gOuterCornice[129];
groupshared uint   gChunkFlags[CHUNKS_PER_RING];   // bit 0: anyVisible, bit 1: anyContour, bit 2: anyCornice, bit 3: anyNotDry
groupshared uint   gChunkMinDist[CHUNKS_PER_RING]; // IEEE-754 bits of min non-negative distance

void EmitRun(uint bucket, uint startIndex, uint indexCount)
{
    uint slot;
    ringCounts.InterlockedAdd(bucket * 4u, 1u, slot);
    if (slot < MAX_RING_CHUNKS)
    {
        const uint addr = bucket * BUCKET_STRIDE_BYTES + slot * 20u;
        ringArgs.Store4(addr, uint4(indexCount, 1u, startIndex, 0u));
        ringArgs.Store(addr + 16u, 0u);
    }
}

[numthreads(128, 1, 1)]
void CSMain(uint3 gid : SV_GroupID, uint tid : SV_GroupIndex)
{
    const uint r = gid.x;
    if (r >= ringCount)
        return;

    const uint n = (uint)faceParams.w;
    const uint faceVerts = (n + 1u) * (n + 1u);
    const uint ringVerts = 4u * n;
    const uint faceIndices = 6u * n * n;
    const uint ringBaseIndex = faceIndices + r * ringVerts * 6u;
    const bool ringInCorniceRange = corniceStart < corniceEnd && ringBaseIndex >= corniceStart && ringBaseIndex < corniceEnd;
    const float ringCell = (2.0 * faceParams.x / (float)n) * pow(ringParams.y, (float)(r + 1u));
    const bool filterBank = ((uint)(taa.z + 0.5) & SHORE_FILTER_FLAG) != 0u;
    const bool rivers = EROSION_RAVINES && EROSION_RIVERS && erosionMode.x >= 2u;
    const bool mayUnresolve = ringCell > CREASE_MIN_CELL;
    const float ringInnerHalfWidth = faceParams.x * pow(ringParams.y, (float)r);
    const bool ringBeyondFine = ringInnerHalfWidth > 1.22 * faceParams.x;
    const float dryDistLimit = max(nearDistLimit, max(250.0, foliageShadowInfo.w + 20.0));
    const float bankReach = 40.0 + 2.5 * ringCell;
    const float band = 3.0 * (rivers ? lerp(CONTOUR_CHANNEL_BAND.x, CONTOUR_CHANNEL_BAND.z,
                                            smoothstep(CONTOUR_CHANNEL_BAND.y, CONTOUR_CHANNEL_BAND.w, ringCell)) : 1.0) * ringCell;

    if (tid < CHUNKS_PER_RING)
    {
        gChunkFlags[tid] = 0u;
        gChunkMinDist[tid] = asuint(1.0e30);
    }

    const uint passes = ringVerts >> 7u; // 768 / 128 = 6 passes (4 chunks of 32 quads per pass)
    for (uint pass = 0u; pass < passes; ++pass)
    {
        const uint b = (pass << 7u) + tid;
        const FaceVertex vi = verts[RingVertexIndex(r, b, n, faceVerts, ringVerts)];
        const FaceVertex vo = verts[RingVertexIndex(r + 1u, b, n, faceVerts, ringVerts)];
        gInnerPosE[tid] = float4(vi.pos, vi.elevation);
        gInnerMeta[tid] = float4(vi.waterDistance, InlandSample(vi.water.w, vi.waterDepth, vi.waterCoverage).x, vi.roughness, vi.barMobility);
        gInnerCornice[tid] = vi.corniceSite & 0x80007FFFu;
        gOuterPosE[tid] = float4(vo.pos, vo.elevation);
        gOuterMeta[tid] = float4(vo.waterDistance, InlandSample(vo.water.w, vo.waterDepth, vo.waterCoverage).x, vo.roughness, vo.barMobility);
        gOuterCornice[tid] = vo.corniceSite & 0x80007FFFu;

        if (tid == 127u)
        {
            const FaceVertex vi1 = verts[RingVertexIndex(r, b + 1u, n, faceVerts, ringVerts)];
            const FaceVertex vo1 = verts[RingVertexIndex(r + 1u, b + 1u, n, faceVerts, ringVerts)];
            gInnerPosE[128] = float4(vi1.pos, vi1.elevation);
            gInnerMeta[128] = float4(vi1.waterDistance, InlandSample(vi1.water.w, vi1.waterDepth, vi1.waterCoverage).x, vi1.roughness, vi1.barMobility);
            gInnerCornice[128] = vi1.corniceSite & 0x80007FFFu;
            gOuterPosE[128] = float4(vo1.pos, vo1.elevation);
            gOuterMeta[128] = float4(vo1.waterDistance, InlandSample(vo1.water.w, vo1.waterDepth, vo1.waterCoverage).x, vo1.roughness, vo1.barMobility);
            gOuterCornice[128] = vo1.corniceSite & 0x80007FFFu;
        }
        GroupMemoryBarrierWithGroupSync();

        const float4 i0 = gInnerPosE[tid], i1 = gInnerPosE[tid + 1u];
        const float4 o0 = gOuterPosE[tid], o1 = gOuterPosE[tid + 1u];
        const bool nanI0 = IsCulledPos(i0.x), nanI1 = IsCulledPos(i1.x);
        const bool nanO0 = IsCulledPos(o0.x), nanO1 = IsCulledPos(o1.x);
        // Triangles are {i0, o0, o1} and {i0, o1, i1}; shared diagonal is i0-o1.
        const bool vis = !(nanI0 || nanO1 || (nanO0 && nanI1));

        bool contour = false;
        bool hasCornice = false;
        bool notDry = true;
        bool notDrySurface = true;
        float qMinDist = 1.0e30;
        if (vis)
        {
            const float4 mi0 = gInnerMeta[tid], mi1 = gInnerMeta[tid + 1u];
            const float4 mo0 = gOuterMeta[tid], mo1 = gOuterMeta[tid + 1u];

            const float dI0 = length(i0.xyz), dO1 = length(o1.xyz);
            float minCorner = min(dI0, dO1), maxCorner = max(dI0, dO1);
            float eLo = min(i0.w, o1.w), eHi = max(i0.w, o1.w);
            float wLo = min(mi0.x, mo1.x), wHi = max(mi0.x, mo1.x);
            float xLo = min(mi0.y, mo1.y), xHi = max(mi0.y, mo1.y);
            float rough = max(mi0.z, mo1.z), mobile = max(mi0.w, mo1.w);
            uint cBits = gInnerCornice[tid] | gOuterCornice[tid + 1u];
            if (!nanO0)
            {
                const float dO0 = length(o0.xyz);
                minCorner = min(minCorner, dO0); maxCorner = max(maxCorner, dO0);
                eLo = min(eLo, o0.w); eHi = max(eHi, o0.w);
                wLo = min(wLo, mo0.x); wHi = max(wHi, mo0.x);
                xLo = min(xLo, mo0.y); xHi = max(xHi, mo0.y);
                rough = max(rough, mo0.z); mobile = max(mobile, mo0.w);
                cBits |= gOuterCornice[tid];
            }
            if (!nanI1)
            {
                const float dI1 = length(i1.xyz);
                minCorner = min(minCorner, dI1); maxCorner = max(maxCorner, dI1);
                eLo = min(eLo, i1.w); eHi = max(eHi, i1.w);
                wLo = min(wLo, mi1.x); wHi = max(wHi, mi1.x);
                xLo = min(xLo, mi1.y); xHi = max(xHi, mi1.y);
                rough = max(rough, mi1.z); mobile = max(mobile, mi1.w);
                cBits |= gInnerCornice[tid + 1u];
            }
            qMinDist = max(minCorner - 0.75 * ringCell, 0.0);
            hasCornice = ringInCorniceRange && (cBits != 0u);

            // Match PixelShader.hlsl exactly: refine == 0 when ringCell <= CREASE_MIN_CELL (2 m),
            // and filterShare == 0 when max(0.5 * footprint, ringCell) <= 2 * CREASE_MIN_CELL (4 m).
            const bool mayFilterBank = filterBank && rivers && (ringCell > 2.0 * CREASE_MIN_CELL || (maxCorner + ringCell) * taa.w > 4.0 * CREASE_MIN_CELL);
            const float spread = SPREAD_SLOPE * rough * ringCell;
            const float heightBand = max(spread, 1.25 * (eHi - eLo)) + 0.02 * ringCell + 2.0;

            contour = (mayFilterBank && (mobile > 0.0 || (wLo < bankReach && wHi > -bankReach)))
                   || (mayUnresolve && ((!(wLo >= band) && !(wHi <= -band))
                                     || (xHi > 0.0 && xLo < 1.0)
                                     || (eLo < 3.0 * heightBand && eHi > -3.0 * heightBand)));
            const float shoreLimit = max(50.0, 4.0 * heightBand + 20.0);
            notDrySurface = contour || hasCornice
                         || eLo <= shoreLimit || xHi > 0.0 || wLo < max(bankReach, band) || mobile > 0.0;
            notDry = notDrySurface || !ringBeyondFine
                  || qMinDist < dryDistLimit || (qMinDist * taa.w < 0.05);
        }

        const uint chunk = (pass << 2u) + (tid >> 5u);
        if (WaveGetLaneCount() == 32u)
        {
            const uint wf = (WaveActiveAnyTrue(vis) ? 1u : 0u)
                          | (WaveActiveAnyTrue(contour) ? 2u : 0u)
                          | (WaveActiveAnyTrue(hasCornice) ? 4u : 0u)
                          | (WaveActiveAnyTrue(vis && notDry) ? 8u : 0u)
                          | (WaveActiveAnyTrue(vis && notDrySurface) ? 16u : 0u);
            const float wm = WaveActiveMin(qMinDist);
            if (WaveIsFirstLane())
            {
                gChunkFlags[chunk] = wf;
                gChunkMinDist[chunk] = asuint(wm);
            }
        }
        else
        {
            if (vis)
            {
                InterlockedOr(gChunkFlags[chunk], 1u | (contour ? 2u : 0u) | (hasCornice ? 4u : 0u) | (notDry ? 8u : 0u) | (notDrySurface ? 16u : 0u));
                InterlockedMin(gChunkMinDist[chunk], asuint(qMinDist));
            }
        }
        GroupMemoryBarrierWithGroupSync();
    }

    // Thread 0 coalesces contiguous visible chunks of the same bucket within this ring into single DrawIndexed calls.
    if (tid == 0u)
    {
        uint runBucket = 0xffffffffu;
        uint runStart = 0u;
        uint runCount = 0u;

        [unroll]
        for (uint c = 0u; c < CHUNKS_PER_RING; ++c)
        {
            const uint flags = gChunkFlags[c];
            uint bkt = 0xffffffffu;
            if ((flags & 1u) != 0u)
            {
                const bool anyContour = (flags & 2u) != 0u;
                const bool anyCornice = (flags & 4u) != 0u;
                const float minDist = asfloat(gChunkMinDist[c]);
                if (anyCornice)
                    bkt = anyContour ? 5u : 6u;
                else if (anyContour)
                    bkt = (minDist < nearDistLimit) ? 0u : 1u;
                else if (minDist < nearDistLimit)
                    bkt = ((flags & 16u) == 0u) ? 9u : 2u;
                else if (minDist >= 10000.0 && minDist * taa.w >= 44.0)
                    bkt = 4u;
                else if (minDist >= 2000.0 && minDist * taa.w >= 8.5)
                    bkt = 8u;
                else if ((flags & 8u) == 0u)
                    bkt = 7u;
                else if ((flags & 16u) == 0u)
                    bkt = 10u;
                else
                    bkt = 3u;
            }

            if (bkt == runBucket)
            {
                runCount += 192u;
            }
            else
            {
                if (runBucket != 0xffffffffu)
                    EmitRun(runBucket, runStart, runCount);
                runBucket = bkt;
                runStart = ringBaseIndex + c * 192u;
                runCount = 192u;
            }
        }
        if (runBucket != 0xffffffffu)
            EmitRun(runBucket, runStart, runCount);
    }
}
