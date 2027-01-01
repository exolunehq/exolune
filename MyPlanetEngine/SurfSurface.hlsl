// What the renderer reads: the surface's height, its share against the ocean's waves, the foam, the wet film.
// And the cells where the sea strikes rock.
#include "Surf.hlsli"
RWTexture2DArray<float4> surfOut : register(u6);
// The picture falls between two steps: at any frame rate the water moves on every frame.
float4 State(uint t) { return lerp(surfNext[t], surfNow[t], surfBlend); }
[numthreads(8,8,1)]
void CSMain(uint3 id : SV_DispatchThreadID) {
    const int2 cell = surfCorner + (int2)id.xy;
    const uint t = SurfTexel(cell);
    const float4 q = State(t);
    const float bed = surfBed[t], open = SurfOpen(bed);
    const bool inner = all(id.xy > 0) && all(id.xy < SURF_N - 1);
    float eta = q.x + bed;
    [branch] if (q.x < 0.06) {
        // Past its edge the water's surface runs on, level with the wet cells near, so that the ground itself draws the edge.
        float level = 0.0, sum = 0.0;
        [branch] if (all(id.xy > 1) && all(id.xy < SURF_N - 2))
            for (int y = -2; y <= 2; ++y) for (int x = -2; x <= 2; ++x) {
                const uint n = SurfTexel(cell + int2(x, y));
                const float h = State(n).x, w = saturate((h - 0.01) / 0.05) * exp(-0.5 * (x * x + y * y));
                level += w * (h + surfBed[n]); sum += w;
            }
        const float beyond = min(sum > 1e-3 ? level / sum : 0.0, bed - 0.02);
        eta = lerp(beyond, eta, smoothstep(0.01, 0.06, q.x));
    }
    const float wet = q.x > 0.01 ? 1.0 : surfWet[t] * exp(-surfDt / 45.0);
    surfWet[t] = wet;
    // The film dries towards its edge over some metres; the picture breaks that slope into tongues.
    float film = 0.0, near2 = 0.0;
    [branch] if (inner && bed > -1.0 && bed < SURF_TOP)
        for (int j = -4; j <= 4; j += 2) for (int i = -4; i <= 4; i += 2) {
            const int2 at = (int2)id.xy + int2(i, j);
            const float w = all(at >= 0) && all(at < SURF_N) ? exp(-0.12 * (i * i + j * j)) : 0.0;
            film += w * surfWet[SurfTexel(cell + int2(i, j))]; near2 += w;
        }
    film = near2 > 0.0 ? film / near2 : wet;
    const uint2 texel = (uint2)cell & (SURF_N - 1);
    surfOut[uint3(texel, 0)] = float4(eta, 1.0 - open, q.w, film);
    surfOut[uint3(texel, 1)] = lerp(surfDriftNext[t], surfDrift[t], surfBlend);
    [branch] if (inner && q.x > 0.1 && open < 1.0) {
        // Rock is a bed no sand holds. What drives into it, or rises against it, is thrown up.
        const int2 ex = int2(1, 0), ey = int2(0, 1);
        const uint r = SurfTexel(cell + ex), l = SurfTexel(cell - ex), u = SurfTexel(cell + ey), d = SurfTexel(cell - ey);
        const float2 g = float2(max(surfBed[r] - bed, bed - surfBed[l]), max(surfBed[u] - bed, bed - surfBed[d]));
        const float2 grad = 0.5 * float2(surfBed[r] - surfBed[l], surfBed[u] - surfBed[d]);
        const float steep = saturate((max(abs(g.x), abs(g.y)) - 0.35) / 0.6);
        const float into = max(dot(q.yz / q.x, grad / max(length(grad), 1e-3)), 0.0);
        const float rise = -0.5 * (surfNow[r].y - surfNow[l].y + surfNow[u].z - surfNow[d].z);
        const float jet = steep * max(into, rise) * (1.0 - open);
        [branch] if (jet > 0.8) {
            uint n;
            InterlockedAdd(surfHits[surfFrame & 3].x, 1, n);
            surfHits[4 + (n & 4095)] = uint2(t, asuint(jet));
        }
    }
}
