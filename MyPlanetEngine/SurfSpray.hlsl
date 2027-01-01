// Water thrown up by the rocks: drops on ballistic paths, then mist the wind carries off. SurfSplat.hlsl gathers them.
#include "Planet.hlsli"
#include "Surf.hlsli"
#include "SurfDrop.hlsli"
RWStructuredBuffer<SurfDrop> drops : register(u7);
// Noise of the shore's plane that lives about a fifth of a second. Neighbouring drops leave alike: their paths fold into
// sheets and threads by themselves, as thrown water does.
float2 Gush(float2 m, uint perMetre4, uint seed) { // cells of 4 m / perMetre4
    const float t = 5.0 * foliageWind.w; const uint k = (uint)t % 4093u;
    const float2 p = m * perMetre4 / 4.0; const uint n = SURF_N * perMetre4 / 4;
    return lerp(SurfNoise(p, n, seed + 7u * k), SurfNoise(p, n, seed + 7u * (k + 1u)), smoothstep(0.0, 1.0, frac(t)));
}
float Bed(float2 cell) { // the ground between the cells' centres
    const float2 b = floor(cell), f = cell - b;
    return lerp(lerp(surfBed[SurfTexel((int2)b)], surfBed[SurfTexel((int2)b + int2(1, 0))], f.x),
                lerp(surfBed[SurfTexel((int2)b + int2(0, 1))], surfBed[SurfTexel((int2)b + int2(1, 1))], f.x), f.y);
}
[numthreads(256,1,1)]
void CSMain(uint3 id : SV_DispatchThreadID) {
    if (id.x == 0) surfHits[(surfFrame + 1) & 3] = 0;
    SurfDrop p = drops[id.x];
    p.pos.xy -= surfMove;
    p.age += surfDt;
    [branch] if (p.life <= 0.0 || p.age >= p.life) {
        p.life = 0.0;
        uint s = SurfHash(id.x * 7919u + surfFrame);
        const uint hits = surfHits[surfFrame & 3].x;
        [branch] if (hits > 0 && surfDt > 0.0 && SurfRand(s) < hits * surfDt * (SURF_THROWN / SURF_DROPS)) {
            const uint2 hit = surfHits[4 + (SurfHash(s) % min(hits, 4096u))];
            const uint2 at = (uint2(hit.x % SURF_N, hit.x / SURF_N) - (uint2)surfCorner) & (SURF_N - 1);
            const int2 cell = surfCorner + (int2)at;
            const float jet = min(asfloat(hit.y), 9.0);
            [branch] if (SurfRand(s) < saturate(jet / 4.0)) {
                const float2 in1 = float2(SurfRand(s), SurfRand(s)) - 0.5;
                const float2 m = float2((uint2)cell & (SURF_N - 1)) + 0.5 + in1;
                const float2 a = Gush(m, 1, 51u), b = Gush(m, 4, 52u), c = Gush(m, 16, 53u);
                const float2 grad = 0.5 * float2(surfBed[SurfTexel(cell + int2(1, 0))] - surfBed[SurfTexel(cell - int2(1, 0))],
                                                 surfBed[SurfTexel(cell + int2(0, 1))] - surfBed[SurfTexel(cell - int2(0, 1))]);
                const float2 off = -grad / max(length(grad), 1e-3);
                // A sea throws its water a few times its own height, no more, whatever a cell's jet says.
                const float top = min(SURF_JET * jet, sqrt(2.0 * SURF_G * 1.7 * max(surfSea.x, 0.3)));
                const float gush = saturate(0.55 + 0.45 * a.x + 0.35 * b.x + 0.22 * c.x);
                const float up = top * lerp(0.25, 1.25, gush * gush) * lerp(0.35, 1.0, sqrt(SurfRand(s)));
                p.pos = float3(surfRest + (float2)at + in1, surfNow[hit.x].x + surfBed[hit.x] + 0.1);
                p.vel = float3(off * top * lerp(0.05, 0.35, saturate(0.5 + 0.8 * a.y)) + top * (0.16 * b + 0.10 * c + 0.03 * in1), up);
                p.role = SurfRand(s) < 0.4 ? 1 : 0;
                p.area = 0.006 * lerp(0.4, 1.8, SurfRand(s));
                p.life = 2.0 * up / SURF_G + (p.role == 1 ? lerp(1.0, 3.5, SurfRand(s)) : 0.8);
                p.age = 0.0; p.seed = SurfHash(s); p.pad = 0.0;
            }
        }
    } else {
        // The finer the water has torn, the more the air holds it.
        const float3 wind = float3(dot(foliageWind.xyz, waveAxisX.xyz), dot(foliageWind.xyz, waveAxisY.xyz), 0.0);
        const float torn = smoothstep(0.2, 1.6, p.age), hold = p.role == 1 ? lerp(0.25, 2.6, torn) : 0.12;
        p.vel += (hold * (wind - p.vel) - float3(0.0, 0.0, SURF_G * (p.role == 1 ? lerp(1.0, 0.35, torn) : 1.0))) * surfDt;
        const float3 was = p.pos;
        p.pos += p.vel * surfDt;
        const float2 cell = p.pos.xy - surfRest + (float2)surfCorner;
        const float bed = Bed(cell);
        // Rock stops a drop where it strikes: it never enters, and it is never set on top. It falls back down the face.
        [branch] if (p.pos.z < bed) {
            p.pos.xy = was.xy; p.vel.xy *= -0.15; p.vel.z *= p.vel.z > 0.0 ? exp(-3.0 * surfDt) : 1.0;
            if (was.z < Bed(was.xy - surfRest + (float2)surfCorner) - 0.3) p.life = 0.0;
        }
        const uint t = SurfTexel((int2)floor(cell + 0.5));
        if (p.vel.z < 0.0 && p.pos.z < surfBed[t] + surfNow[t].x - 0.05) p.life = 0.0;
        if (any(abs(p.pos.xy) > 0.5 * SURF_N - 2.0)) p.life = 0.0;
    }
    drops[id.x] = p;
}
