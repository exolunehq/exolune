// One stage of Heun's step: MUSCL slopes, hydrostatic reconstruction, HLL fluxes. Still water stays still on any bed.
#include "Surf.hlsli"
struct Side { float h, eta, n, t; };           // depth, surface, velocities across and along the face
struct Cell { float h, eta, u, v; };
Cell Load(int2 c) {
    const uint t = SurfTexel(c);
#ifdef SURF_SECOND
    const float4 q = surfHalf[t];
#else
    const float4 q = surfNow[t];
#endif
    Cell r; r.h = q.x; r.eta = q.x + surfBed[t];
    const float2 v = q.x > SURF_DRY ? q.yz / q.x : 0.0;
    r.u = v.x; r.v = v.y;
    return r;
}
float MinMod(float a, float b) { return a * b > 0.0 ? sign(a) * min(abs(a), abs(b)) : 0.0; }
Side Edge(Cell a, Cell b, Cell c, float side, bool y) { // cell b, reconstructed at its edge on the given side
    Side s;
    s.h = b.h + side * 0.5 * MinMod(b.h - a.h, c.h - b.h);
    s.eta = b.eta + side * 0.5 * MinMod(b.eta - a.eta, c.eta - b.eta);
    const float u = b.u + side * 0.5 * MinMod(b.u - a.u, c.u - b.u), v = b.v + side * 0.5 * MinMod(b.v - a.v, c.v - b.v);
    s.n = y ? v : u; s.t = y ? u : v;
    return s;
}
// Mass, then momentum across as each side's cell sees it, then along.
float4 Flux(Side l, Side r) {
    const float bed = max(l.eta - l.h, r.eta - r.h);
    const float a = max(l.eta - bed, 0.0), c = max(r.eta - bed, 0.0);
    const float ca = sqrt(SURF_G * a), cc = sqrt(SURF_G * c);
    const float sl = min(min(l.n - ca, r.n - cc), 0.0), sr = max(max(l.n + ca, r.n + cc), 0.0), w = max(sr - sl, 1e-6);
    const float mass = (sr * a * l.n - sl * c * r.n + sl * sr * (c - a)) / w;
    const float push = (sr * (a * l.n * l.n + 0.5 * SURF_G * a * a) - sl * (c * r.n * r.n + 0.5 * SURF_G * c * c)
                      + sl * sr * (c * r.n - a * l.n)) / w;
    return float4(mass, push + 0.5 * SURF_G * (l.h * l.h - a * a), push + 0.5 * SURF_G * (r.h * r.h - c * c),
                  mass * (mass > 0.0 ? l.t : r.t));
}
void Axis(int2 cell, bool y, inout float3 rate) {
    const int2 e = y ? int2(0, 1) : int2(1, 0);
    const Cell a = Load(cell - 2 * e), b = Load(cell - e), c = Load(cell), d = Load(cell + e), f = Load(cell + 2 * e);
    const Side west = Edge(b, c, d, -1.0, y), east = Edge(b, c, d, 1.0, y);
    const float4 lo = Flux(Edge(a, b, c, 1.0, y), west), hi = Flux(east, Edge(c, d, f, -1.0, y));
    const float across = lo.z - hi.y - 0.5 * SURF_G * (east.h + west.h) * ((east.eta - east.h) - (west.eta - west.h));
    const float along = lo.w - hi.w;
    rate += float3(lo.x - hi.x, y ? along : across, y ? across : along);
}
[numthreads(8,8,1)]
void CSMain(uint3 id : SV_DispatchThreadID) {
    const int2 cell = surfCorner + (int2)id.xy;
    const uint t = SurfTexel(cell);
    const float bed = surfBed[t], still = max(-bed, 0.0);
    const float4 q = surfNow[t];
    const uint2 border2 = min(id.xy, SURF_N - 1 - id.xy);
    const uint border = min(border2.x, border2.y);
    float4 o = q;
    [branch] if (border >= 2) {
        float3 rate = 0.0;
        Axis(cell, false, rate); Axis(cell, true, rate);
#ifdef SURF_SECOND
        o.xyz = 0.5 * (q.xyz + surfHalf[t].xyz + surfDt * rate);
#else
        o.xyz = q.xyz + surfDt * rate;
#endif
        o.x = max(o.x, 0.0);
    }
#ifdef SURF_SECOND
    const float rise = (o.x - q.x) / surfDt;
    // Manning's friction, then the ocean's waves where they rule and along the window's border.
    const float speed = length(o.yz) / max(o.x, 0.02);
    const float2 place = float2((uint2)cell & (SURF_N - 1)) + 0.5;
    // The bed is rougher here than there: the swash climbs in tongues, not as a straight line.
    const float rough = 0.000625 * exp2(2.4 * SurfNoise(place / 16.0, SURF_N / 16, 21u).x + 1.6 * SurfNoise(place / 4.0, SURF_N / 4, 22u).x);
    o.yz *= o.x > SURF_DRY ? min(1.0, 15.0 / max(speed, 1e-3))
        / (1.0 + surfDt * SURF_G * rough * length(o.yz) / pow(max(o.x, 0.02), 7.0 / 3.0)) : 0.0;
    const float open = SurfOpen(bed);
    const float pull = border < 2 || surfStart != 0 ? 1.0 : max(open, saturate(1.0 - (border - 2.0) / 14.0)) * min(1.0, 2.5 * surfDt);
    [branch] if (pull > 0.0) {
        const float eta = SurfIncident(surfRest + (float2)id.xy, bed);
        o.xyz = lerp(o.xyz, float3(bed < 0.0 ? max(still + eta, 0.0) : 0.0, eta * sqrt(SURF_G * still) * surfSea.zw), pull);
    }
    // A front rising faster than its own speed allows breaks: air, carried by the water, then released.
    // Eddies as wide as the breaker is high stir it, so that the trail behind a crest curls and tears.
    float2 flow = o.x > 0.05 ? o.yz / o.x : 0.0;
    [branch] if (q.w > 0.02 && o.x > 0.05) {
        const float turn = 0.5 * oceanTime.x;
        const uint now = 31u + ((uint)turn % 300u), then = 31u + (((uint)turn + 1u) % 300u);
        const float mix = smoothstep(0.0, 1.0, frac(turn));
        const float2 stir = lerp(SurfNoise(place / 8.0, SURF_N / 8, now), SurfNoise(place / 8.0, SURF_N / 8, then), mix)
                          + 0.6 * lerp(SurfNoise(place / 4.0, SURF_N / 4, now + 400u), SurfNoise(place / 4.0, SURF_N / 4, then + 400u), mix);
        flow += stir * (0.35 + 0.9 * q.w);
    }
    const float2 back = (float2)cell - flow * surfDt, f = back - floor(back);
    const int2 b = (int2)floor(back);
    float foam = q.w;
    [branch] if (border >= 2)
        foam = lerp(lerp(surfNow[SurfTexel(b)].w, surfNow[SurfTexel(b + int2(1, 0))].w, f.x),
                    lerp(surfNow[SurfTexel(b + int2(0, 1))].w, surfNow[SurfTexel(b + int2(1, 1))].w, f.x), f.y);
    float breaking = saturate((rise / sqrt(SURF_G * max(o.x, 0.05)) - 0.15) / 0.25) * (o.x > 0.03) * (1.0 - open);
    // The swash pushes a rim of foam before it.
    [branch] if (q.x < 0.03 && o.x >= 0.03 && bed > -0.5) breaking = max(breaking, 0.7 * saturate(speed));
    // The front's air leaves within a second; the lace behind it lasts.
    o.w = max(foam * exp(-surfDt / lerp(9.0, 0.9, smoothstep(0.35, 0.85, foam))), breaking);
    surfNext[t] = o;
    // Where the water came from, for the web drawn on it. Each web starts afresh in turn, while the other shows.
    float4 drift = 0.0;
    [branch] if (border >= 2) {
        drift = lerp(lerp(surfDrift[SurfTexel(b)], surfDrift[SurfTexel(b + int2(1, 0))], f.x),
                     lerp(surfDrift[SurfTexel(b + int2(0, 1))], surfDrift[SurfTexel(b + int2(1, 1))], f.x), f.y) + flow.xyxy * surfDt;
        // Smoothed, or a strong shear draws the web out into straight lines; bare ground and thin water take their neighbours'.
        const float4 near4 = 0.25 * (surfDrift[SurfTexel(cell + int2(1, 0))] + surfDrift[SurfTexel(cell - int2(1, 0))]
                                   + surfDrift[SurfTexel(cell + int2(0, 1))] + surfDrift[SurfTexel(cell - int2(0, 1))]);
        drift = lerp(near4, drift, o.x > 0.05 ? 0.92 : 0.0);
    }
    const float phase = frac(oceanTime.x / SURF_DRIFT_PERIOD);
    surfDriftNext[t] = float4(phase < 0.04 ? 0.0 : drift.xy, phase >= 0.5 && phase < 0.54 ? 0.0 : drift.zw);
#else
    surfHalf[t] = o;
#endif
}
