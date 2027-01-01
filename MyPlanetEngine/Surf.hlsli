// The surf zone (docs/spec-rivages.md): shallow water over the real relief, in a window that follows the camera.
// Its cells are fixed in the waves' plane and stored modulo SURF_N: moving the window only fills the cells it uncovers.
#ifndef SURF_HLSLI
#define SURF_HLSLI
#include "OceanSurface.hlsli"
#include "SurfFoam.hlsli"
cbuffer SurfPass : register(b2) {
    int2 surfCorner;     // the window's first cell
    float2 surfRest;     // that cell's centre from the camera, in the waves' plane (m)
    int2 surfFirst;      // the bed pass: the first cell to fill
    float surfDt; uint surfFrame;
    float2 surfMove;     // the camera's travel since the last frame (m)
    uint surfStart; float surfBlend; // blend: how far the picture is from the previous step to the last; the first step takes the ocean's waves everywhere
};
static const float SURF_G = 9.81, SURF_DRY = 1e-3, SURF_DEEP = 20.0;
static const float SURF_JET = 2.4; // a cell of 1 m averages the jet that a real crest focuses; judged by eye
RWStructuredBuffer<float4> surfNow : register(u0);  // depth, discharge along x and y, foam
RWStructuredBuffer<float4> surfHalf : register(u1); // the first stage
RWStructuredBuffer<float4> surfNext : register(u2);
RWStructuredBuffer<float> surfBed : register(u3);   // never under -SURF_DEEP: deeper, the swell does not feel it
RWStructuredBuffer<float> surfWet : register(u4);   // the film the water leaves
RWStructuredBuffer<float4> surfDrift : register(u9);      // how far the water carried each web of foam (m)
RWStructuredBuffer<float4> surfDriftNext : register(u10);
RWStructuredBuffer<uint2> surfHits : register(u5);  // four counters, one per frame in turn, then the cells struck
uint SurfTexel(int2 cell) { const uint2 t = (uint2)cell & (SURF_N - 1); return t.y * SURF_N + t.x; }
// Open water, where the ocean's waves rule: 1 past the depth they break at.
float SurfOpen(float bed) { return saturate((-bed - surfSea.y) / (0.6 * surfSea.y)); }
// The ocean's waves long enough for the cells.
float SurfIncident(float2 rest, float bed) {
    float h = 0.0;
    [unroll] for (uint c = 0; c < 2; ++c)
        h += OceanDepthFade(c, bed) * oceanDisplacement.SampleLevel(oceanSampler,
            float3(rest / oceanLengths[c] + oceanOrigin[c].xy, c), log2(max(OCEAN_N / oceanLengths[c], 1.0))).y;
    return h;
}
#endif
