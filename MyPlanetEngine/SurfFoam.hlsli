// Foam torn by the surf (docs/spec-rivages.md): a web of white threads round dark holes, as real surf leaves it.
// Its lattices are fixed in the waves' plane and repeat with the window, 512 m, never within it.
#ifndef SURF_FOAM_HLSLI
#define SURF_FOAM_HLSLI
static const float SURF_TOP = 16.0; // no swash reaches higher (m)
static const float SURF_DRIFT_PERIOD = 4.0; // the water carries the web this long, then a fresh one takes over (s)
uint3 SurfHash(uint3 v) {
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    return v;
}
float2 SurfRandom(int2 c, uint period, uint seed) { return (SurfHash(uint3((uint2)c & (period - 1), seed)).xy >> 8) / 16777216.0; }
// Two smooth noises, -1 to 1, on a lattice that repeats after period cells, a power of two.
float2 SurfNoise(float2 p, uint period, uint seed) {
    const float2 i = floor(p), f = p - i, s = f * f * (3.0 - 2.0 * f);
    const int2 c = (int2)i;
    return 2.0 * lerp(lerp(SurfRandom(c, period, seed), SurfRandom(c + int2(1, 0), period, seed), s.x),
                      lerp(SurfRandom(c + int2(0, 1), period, seed), SurfRandom(c + int2(1, 1), period, seed), s.x), s.y) - 1.0;
}
// How far a point is from the threads between holes: 0 on a thread, about 1 in a hole.
float SurfCells(float2 p, uint period, uint seed) {
    const float2 i = floor(p), f = p - i;
    float2 near2 = 8.0;
    [unroll] for (int y = -1; y <= 1; ++y) [unroll] for (int x = -1; x <= 1; ++x) {
        const float2 r = float2(x, y) + SurfRandom((int2)i + int2(x, y), period, seed) - f;
        const float d = dot(r, r);
        near2 = d < near2.x ? float2(d, near2.x) : float2(near2.x, min(near2.y, d));
    }
    return sqrt(near2.y) - sqrt(near2.x);
}
// The foam's relief for a web, over the water it is carried by: holes of every size, their threads torn. Foam lies
// where it is under SurfLevel. What the pixel cannot show of it leaves its mean, and its spread in lost,
// with how much the web that is left varies across that pixel: a sharper edge draws threads as dots.
float SurfWeb(float2 m, uint k, float footprint, out float lost) {
    const float3 seen = 1.0 - smoothstep(float3(1.0, 0.25, 0.12), float3(3.0, 0.8, 0.4), footprint); // cells of 4, 1 and 0.5 m
    float2 p = m + 1.6 * SurfNoise(m / 8.0, SURF_N / 8, 3u + k) + 0.8 * SurfNoise(m / 2.0, SURF_N / 2, 5u + k);
    [branch] if (seen.y > 0.0) p += 0.32 * SurfNoise(m * 2.0, SURF_N * 2, 7u + k) + 0.12 * SurfNoise(m * 4.0, SURF_N * 4, 9u + k);
    float3 h = float3(0.114, 0.087, 0.054);
    [branch] if (seen.x > 0.0) h.x = lerp(h.x, 0.42 * SurfCells(p / 4.0, SURF_N / 4, 11u + k), seen.x);
    [branch] if (seen.y > 0.0) h.y = lerp(h.y, 0.32 * SurfCells(p, SURF_N, 13u + k), seen.y);
    [branch] if (seen.z > 0.0) h.z = lerp(h.z, 0.20 * SurfCells(p * 2.0, SURF_N * 2, 15u + k), seen.z);
    lost = length((1.0 - seen) * float3(0.087, 0.065, 0.040)) + 0.35 * footprint * dot(seen, float3(0.2, 0.64, 0.8));
    return h.x + h.y + h.z + 0.13 * SurfNoise(m / 2.0, SURF_N / 2, 17u + k).x * seen.x;
}
// The level that covers this share of the water (tools/tests/check_surf_foam.py fits and checks it).
float SurfLevel(float cover) {
    const float c3 = cover * cover * cover, b2 = (1.0 - cover) * (1.0 - cover), b4 = b2 * b2;
    return 0.103 + 0.287 * cover - 0.013 * c3 + 0.196 * c3 * c3 * c3 - 0.085 * b4 * b4;
}
// The weights of the two carried webs, each unseen while it starts afresh.
float2 SurfDriftWeights(float time) {
    const float phase = frac(time / SURF_DRIFT_PERIOD), a = smoothstep(0.1, 0.9, 1.0 - abs(2.0 * phase - 1.0));
    return float2(a, 1.0 - a);
}
#endif
