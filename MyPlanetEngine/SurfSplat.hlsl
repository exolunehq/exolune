// The thrown water gathered on the screen: each drop adds the share of the pixels it covers. No sprite, no order:
// thick where drops crowd, single drops at the rim, mist far off, all from the same sum (docs/spec-rivages.md).
#include "Planet.hlsli"
#include "SurfDrop.hlsli"
cbuffer SplatPass : register(b2) { uint2 size; uint clearing; float shown; };
RWStructuredBuffer<SurfDrop> drops : register(u7);
RWStructuredBuffer<uint> sums : register(u8);
Texture2D<float> sceneDepthTex : register(t53);
void Fine(int2 p, float cover, float z, float depth) {
    if (any(p < 0) || any(p >= (int2)size) || cover <= 0.0 || depth <= sceneDepthTex[p]) return;
    const uint a = 2 * (p.y * size.x + p.x);
    InterlockedAdd(sums[a], (uint)(cover * SURF_COVER + 0.5));
    InterlockedAdd(sums[a + 1], (uint)(cover * z * SURF_FAR + 0.5));
}
void Coarse(int2 p, float cover, float z, float depth, bool mist, uint level) {
    const uint2 n = SurfBlocks(size, level);
    if (any(p < 0) || any(p >= (int2)n) || cover <= 0.0) return;
    // A wide block holds near and far ground: there the picture compares the distances, pixel by pixel.
    if (level == 0 && depth <= sceneDepthTex[min((uint2)p * 4 + 2, size - 1)]) return;
    const uint a = SurfFirst(size, level) + 3 * (p.y * n.x + p.x);
    if (mist) { InterlockedAdd(sums[a], (uint)(cover * SURF_COVER + 0.5)); InterlockedAdd(sums[a + 1], (uint)(cover * z * SURF_FAR + 0.5)); }
    InterlockedAdd(sums[a + 2], (uint)(cover * SURF_COVER + 0.5));
}
// Shared between the four nearest: a drop finer than a pixel slides from one to the next.
void Spread(float2 at, float cover, float z, float depth, uint kind, uint level) { // 0 a drop's pixels, 1 its block, 2 mist's block
    const float2 q = at - 0.5, b = floor(q), f = q - b;
    [unroll] for (int j = 0; j < 2; ++j) [unroll] for (int i = 0; i < 2; ++i) {
        const float w = cover * (i ? f.x : 1.0 - f.x) * (j ? f.y : 1.0 - f.y);
        if (kind == 0) Fine((int2)b + int2(i, j), w, z, depth); else Coarse((int2)b + int2(i, j), w, z, depth, kind == 2, level);
    }
}
[numthreads(256,1,1)]
void CSMain(uint3 id : SV_DispatchThreadID) {
    [branch] if (clearing != 0) { sums[id.x] = 0; return; }
    const SurfDrop p = drops[id.x];
    if (p.life <= 0.0) return;
    const float3 up = camVertical.xyz;
    const float3 at = waveAxisX.xyz * p.pos.x + waveAxisY.xyz * p.pos.y + up * (p.pos.z - 1000.0 * camVertical.w);
    const float3 vel = waveAxisX.xyz * p.vel.x + waveAxisY.xyz * p.vel.y + up * p.vel.z;
    const float far = dot(at, camForward.xyz), dist = length(at);
    if (far < 0.5) return;
    const float fade = shown * smoothstep(1.0, 3.0, dist) * (1.0 - smoothstep(190.0, 250.0, dist))
                     * smoothstep(0.0, 0.04, p.age) * smoothstep(1.0, 0.7, p.age / p.life);
    const float pixel = far * taa.w; // m
    const float4 mid = mul(float4(at, 1.0), viewProj);
    if (any(abs(mid.xy) > mid.w * 1.1)) return;
    uint s = p.seed;
    // Near, the share parts into its drops; far, they are one. They drift apart as they fly.
    const bool mist = p.role == 1;
    const uint n = mist ? clamp((uint)(0.15 / pixel), 1u, 6u) : clamp((uint)(0.20 / pixel), 1u, 16u);
    const float apart = mist ? 0.15 + 0.55 * p.age : 0.05 + 0.12 * p.age;
    const float area = p.area * (mist ? 1.0 + 1.5 * p.age : 1.0) / n;
    // Water in the air parts into drops of some millimetres. Wider, they would look like snow.
    const float wide1 = min(sqrt(area / 3.1416), 0.006), radius = wide1 / pixel;
    const float level = clamp(0.5 * log2(0.8 * apart / (4.0 * pixel)), 0.0, SURF_LEVELS - 1.0);
    for (uint k = 0; k < n; ++k) {
        const float3 r = float3(SurfRand(s), SurfRand(s), SurfRand(s)) - 0.5;
        const float3 c = at + 2.0 * apart * r * (0.4 + SurfRand(s));
        const float4 clip = mul(float4(c, 1.0), viewProj), past = mul(float4(c - vel / 60.0, 1.0), viewProj);
        if (clip.w < 0.3 || past.w < 0.3) continue;
        const float2 now = (clip.xy / clip.w * float2(0.5, -0.5) + 0.5) * size, then = (past.xy / past.w * float2(0.5, -0.5) + 0.5) * size;
        const float depth = clip.z / clip.w;
        [branch] if (mist) {
            const uint l = min((uint)(level + SurfRand(s)), SURF_LEVELS - 1); const float side = 4u << (2u * l);
            Spread(now / side, fade * area / (pixel * pixel * side * side), clip.w, depth, 2, l);
            continue;
        }
        const float cover = fade * 3.1416 * radius * radius;
        Spread(now / 4.0, cover / 16.0, clip.w, depth, 1, 0);
        // The shutter draws a drop along its path.
        const uint steps = clamp((uint)(length(now - then) / max(1.5 * radius, 1.5)), 1u, 5u);
        for (uint t = 0; t < steps; ++t) {
            const float2 q = lerp(then, now, (t + 0.5) / steps);
            [branch] if (radius < 0.9) { Spread(q, cover / steps, clip.w, depth, 0, 0); continue; }
            const float wide = min(radius, 5.0);
            const int2 lo = (int2)floor(q - wide - 0.5), hi = (int2)floor(q + wide + 0.5);
            for (int y = lo.y; y <= hi.y; ++y) for (int x = lo.x; x <= hi.x; ++x)
                Fine(int2(x, y), fade * saturate(wide + 0.5 - length(float2(x, y) + 0.5 - q)) / steps, clip.w, depth);
        }
    }
}
