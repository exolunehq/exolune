// Persistent particles on an optical surface, then a height map and a drying film. The canopy and walking visor
// supply their own surface coordinates, exposure to rain and relative air velocity.
// WATER_PASS 0 moves the drops, 1 clears the map and dries the film, 2 draws the drops into the map.
#include "Planet.hlsli"
#include "CanopyWaterActivity.hlsli"

struct PaneWeather {
    float dt, air, rain, cloud, catching, vacuum;
    float3 up, airflow;
    uint frameKey;
};
#ifdef VISOR_RAIN
#include "VisorRainSurface.hlsli"
#else
#include "Ship.hlsli"
#define WATER_GROUPS shipDropGroups
bool WaterReset() { return shipWeather[2].w > 0.5; }
float FilmRetention() { return shipWeather[4].w; }
PaneWeather PaneInput() {
    PaneWeather w;
    w.dt = shipAir.y; w.air = shipAir.x; w.frameKey = asuint(shipAir.z);
    w.rain = shipWeather[0].y; w.cloud = shipWeather[1].x; w.catching = shipWeather[2].x;
    w.vacuum = ShipVacuum(); w.up = shipUp.xyz; w.airflow = shipAirflow.xyz;
    return w;
}
static const float2 IMPACT_RATES = float2(250,3000);
static const float2 RAIN_RADII = float2(0.001,0.003), MIST_RADII = float2(0.001,0.0024);
static const float LEE_CATCH = 0.24, EXTRA_DRYING = 0.0;
#endif

// A drop: where (the ship's plan, m), how fast (m/s), its radius (m), whether it lives, its seed, and its heading: the
// angle (rad) it runs off the force that drives it, since it last met a flaw in the glass.
struct Drop
{
    float2 p;
    float2 v;
    float r;
    uint alive;
    uint seed;
    float heading;
};

RWStructuredBuffer<Drop> drops : register(u1);
RWTexture2D<uint> waterMap : register(u2);
RWTexture2D<float> waterFilm : register(u3);
RWStructuredBuffer<uint> gathered : register(u4); // merged volume per drop, then the live-particle flag

uint WaterHash(uint x)
{
    x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16;
    return x;
}
float WaterRandom(inout uint state) { state = WaterHash(state); return float(state & 0xFFFFFF) / 16777216.0; }

int2 WaterTexel(float2 p) { return int2(floor((p - WATER_ORIGIN) / WATER_TEXEL)); }
bool InMap(int2 t) { return all(t >= 0) && all(t < int2(WATER_SIZE)); }

// A drop's volume, as a spherical cap twice as wide as high: about 0.785 r^3.
float DropVolume(float r) { return 0.785 * r * r * r; }

#if WATER_PASS == 0
[numthreads(64, 1, 1)]
void CSMain(uint3 id : SV_DispatchThreadID)
{
    const uint i = id.x;
    if (WaterReset()) {
        drops[i] = (Drop)0;
        gathered[i] = 0;
        return;
    }
    Drop d = drops[i];
    const PaneWeather w = PaneInput();
    const float dt = w.dt, air = w.air;
    uint state = WaterHash(i * 9781u + w.frameKey * 6271u);

    if (d.alive == 0)
    {
        // Rain lands as drops of 1 to 3 mm, more of them the faster the ship meets it; a cloud's water gathers on the
        // glass into drops of 1 to 2.4 mm, which then grow as more is caught. Each free slot is taken with the share of
        // the rate it stands for.
        const float rain = w.rain * IMPACT_RATES.x * (1.0 + air / 30.0), cloud = w.catching * IMPACT_RATES.y;
        const float chance = (rain + cloud) * dt / float(WATER_GROUPS * 64u);
        if (WaterRandom(state) >= chance)
            return;
        float2 p;
        [loop] for (int k = 0; k < 4; ++k) // a point of the teardrop's rectangle, kept when on the bubble
        {
            const float x = WaterRandom(state), y = WaterRandom(state);
            p = WATER_ORIGIN + float2(x, y) * float2(WATER_SIZE) * WATER_TEXEL;
            if (OnCanopy(p, 0.004)) break;
        }
        if (!OnCanopy(p, 0.004))
            return;
        const bool fromRain = WaterRandom(state) * (rain + cloud) < rain;
        if (fromRain) {
            float3 normal, axisX, axisY;
            CanopyFrame(p, normal, axisX, axisY);
            // Still rain loads the crown. At speed the windward pane intercepts most of the drops.
            const float3 incoming = 7.8*w.up - air*w.airflow;
            const float incidence = saturate(dot(normal,incoming)*rsqrt(max(dot(incoming,incoming),1.e-6)));
            if (WaterRandom(state) > LEE_CATCH + (1.0-LEE_CATCH)*incidence) return;
        }
        d.p = p;
        d.v = 0.0;
        d.r = fromRain ? lerp(RAIN_RADII.x, RAIN_RADII.y, pow(WaterRandom(state), 2.0))
                       : lerp(MIST_RADII.x, MIST_RADII.y, pow(WaterRandom(state), 1.5));
        d.alive = 1;
        d.seed = WaterHash(state);
        d.heading = 0.0;
        gathered[i] = 0;
        drops[i] = d;
        return;
    }

    // What merged into it last frame, and the water it gathers from the cloud or the rain around it: in a cloud a drop
    // grows by about half a millimetre a second, until it is heavy enough to run.
    uint more;
    InterlockedExchange(gathered[i], 0, more);
#ifdef VISOR_RAIN
    // Growth slows before a bead starts to run. The larger drops come from coalescence.
    const float grown = dt * (0.22e-3 * w.catching + 0.13e-3 * w.rain) * saturate((2.55e-3 - d.r) / .95e-3);
#else
    const float grown = dt * (0.5e-3 * w.catching + 0.3e-3 * w.rain) * saturate((4.0e-3 - d.r) / 1e-3);
#endif
    d.r = pow((DropVolume(d.r) + float(more) * 1e-12) / 0.785, 1.0 / 3.0) + grown;

    // Touching a bigger drop (the map's last frame: the highest drop there), it joins it.
    const int2 here = WaterTexel(d.p);
    if (InMap(here))
    {
        const uint top = waterMap[here], other = top & 0xFFFF;
        if (top != 0 && other != i && drops[other].alive != 0
            && (drops[other].r > d.r || (drops[other].r == d.r && other > i)))
        {
            InterlockedAdd(gathered[other], uint(DropVolume(d.r) * 1e12));
            d.alive = 0;
            drops[i] = d;
            return;
        }
    }

    // The forces in the pane's plane, per unit of mass: gravity and a bounded aerodynamic load proportional to the
    // drop's section over its mass (1/r). Against them, the contact line holds the drop until they pass a threshold that
    // grows as it shrinks (r^-2): on glass, a 2.6 mm drop just starts to slide down a 35 degree slope. A wet track holds
    // less.
    float3 n, chartX, chartY;
    CanopyFrame(d.p, n, chartX, chartY);
    float3 g = -w.up * 9.81;
#ifdef VISOR_RAIN
    g += float3(wearer.xy,0);
#endif
    const float3 alongAir = w.airflow - n * dot(w.airflow, n);
    const float flow = saturate(air / 27.8) + 0.78*smoothstep(27.8,155.0,air);
    const float3 a3 = g - n * dot(g, n) + alongAir * (0.08 * flow / d.r);
    float2 a = float2(dot(a3, chartX), dot(a3, chartY));
    const float film = InMap(here) ? waterFilm[here] : 0.0;
    const float hold = 5.7 * pow(2.6e-3 / d.r, 2.0) * lerp(1.0, 0.5, saturate(film / 60.0));
    const float speed = length(d.v), push = length(a);
    if (speed < 1e-3 && push < hold)
    {
        d.v = 0.0;
    }
    else
    {
        // Moving, it runs straight, along the force turned by its heading, and leans a little towards a wet track.
        const float c = cos(d.heading), s = sin(d.heading);
        a = float2(a.x * c - a.y * s, a.x * s + a.y * c);
        const float2 ahead = speed > 1e-3 ? d.v / speed : a / max(push, 1e-6), side = float2(-ahead.y, ahead.x);
        const int2 left = WaterTexel(d.p + side * 0.003), right = WaterTexel(d.p - side * 0.003);
        const float wetLeft = InMap(left) ? waterFilm[left] : 0.0, wetRight = InMap(right) ? waterFilm[right] : 0.0;
        a += side * push * 0.3 * clamp((wetLeft - wetRight) / 30.0, -1.0, 1.0);
        // Sliding friction, and the water's own drag on the glass, stronger as it runs faster: a 3 mm drop creeps down
        // at a few centimetres a second; from 100 km/h the air drives the runners at 30 to 50 cm/s, the small ones
        // quickest.
        d.v += (a - ahead * hold * 0.8) * dt;
        d.v *= exp(-dt * (30.0 + 50.0 * length(d.v)));
        if (dot(d.v, ahead) < 0.0) d.v = 0.0;
    }

    // Along its way it leaves a trail as wide as itself, a film (um) thicker under a bigger drop, which then dries
    // (pass 1). It loses that water: small drops thin out and stop.
    const float2 step = d.v * dt;
    const float travel = length(step);
    const uint steps = min(uint(ceil(travel / WATER_TEXEL)), 64u);
    const int half = int(ceil(0.95 * d.r / WATER_TEXEL));
    const float laid = lerp(40.0, CANOPY_MAX_TRACK_UM, saturate(d.r / 3e-3));
    for (uint k = 0; k < steps; ++k)
    {
        const float2 at = d.p + step * (k + 0.5) / steps;
        const int2 c = WaterTexel(at);
        for (int y = -half; y <= half; ++y)
        for (int x = -half; x <= half; ++x)
        {
            const int2 t = c + int2(x, y);
            const float2 o = WATER_ORIGIN + (float2(t) + 0.5) * WATER_TEXEL - at;
            const float u = dot(o, o) / (0.9 * d.r * d.r); // (0.95 r)^2
            if (u < 1.0 && InMap(t))
                waterFilm[t] = max(waterFilm[t], laid * (1.0 - u * u));
        }
    }
    // The glass has flaws, about one 5 mm cell in twelve: running into one, the drop catches, slows, and sets off on a
    // new heading, up to 45 degrees off; its heading then eases back towards the force over some 5 cm.
    const int2 cellBefore = int2(floor(d.p / 0.005)), cellAfter = int2(floor((d.p + step) / 0.005));
    if (any(cellBefore != cellAfter))
    {
        uint flaw = WaterHash(uint(cellAfter.x) * 73856093u ^ uint(cellAfter.y) * 19349663u);
        if ((flaw & 255u) < 21u)
        {
            uint turn = flaw ^ d.seed;
            d.heading = clamp(0.3 * d.heading + (WaterRandom(turn) * 2.0 - 1.0) * 0.8, -0.8, 0.8);
            d.v *= 0.3;
        }
    }
    d.heading *= exp(-travel / 0.05);
    d.p += step;
    const float left = DropVolume(d.r) - d.r * 0.3e-6 * travel; // a 1 mm drop runs some 2.6 m, bigger ones across
    // Drying, none in the rain or a cloud: the drops the air cannot move (under 0.5 mm) go in a minute or so in still air,
    // in some seven seconds in fast air; in the thin air of space they boil off in two or three.
    const float dry = (5e-6 + EXTRA_DRYING + 55e-6 * saturate(air / 100.0)) * (1.0 - saturate(max(w.rain, w.cloud) * 3.0))
                    + 1e-3 * w.vacuum;
    d.r = pow(max(left, 0.0) / 0.785, 1.0 / 3.0) - dry * dt;
    if (d.r < 0.15e-3 || !OnCanopy(d.p, 0.0))
        d.alive = 0;
    drops[i] = d;
}
#elif WATER_PASS == 1
[numthreads(8, 8, 1)]
void CSMain(uint3 id : SV_DispatchThreadID)
{
    if (any(id.xy >= WATER_SIZE))
        return;
    waterMap[id.xy] = 0;
    if (WaterReset()) { waterFilm[id.xy] = 0.0; return; }
    // The trails dry in some five seconds, faster in fast air, slower in rain or a cloud, at once in space: thinning, they
    // break up (ShipGlass.hlsl).
    waterFilm[id.xy] *= FilmRetention();
}
#else
groupshared uint groupHasDrops;
[numthreads(64, 1, 1)]
void CSMain(uint3 id : SV_DispatchThreadID, uint lane : SV_GroupIndex)
{
    const uint i = id.x;
    const Drop d = drops[i];
    // At most one global atomic per occupied group. The weather pass consumes it on the next frame.
    if (lane == 0) groupHasDrops = 0u;
    GroupMemoryBarrierWithGroupSync();
    if (d.alive != 0) InterlockedOr(groupHasDrops, 1u);
    GroupMemoryBarrierWithGroupSync();
    if (lane == 0 && groupHasDrops != 0u) InterlockedOr(gathered[WATER_GROUPS * 64u], 1u);
    if (d.alive == 0)
        return;
    // A drop sits on glass with steep sides, rounded, its outline never quite a circle; running, a tear, its head round
    // and full, its tail drawn out, narrower and lower towards its end. Each texel keeps the highest drop and its number.
    const float speed = length(d.v);
    const float2 ahead = speed > 1e-4 ? d.v / speed : float2(0.0, 1.0);
    const float stretch = 1.0 + min(speed / (d.r * 40.0), 3.0);
    const int reach = int(ceil(d.r * stretch / WATER_TEXEL)) + 1;
    const int2 centre = WaterTexel(d.p);
    for (int y = -reach; y <= reach; ++y)
    for (int x = -reach; x <= reach; ++x)
    {
        const int2 t = centre + int2(x, y);
        if (!InMap(t))
            continue;
        const float2 o = WATER_ORIGIN + (float2(t) + 0.5) * WATER_TEXEL - d.p;
        float along = dot(o, ahead), across = dot(o, float2(-ahead.y, ahead.x));
        const float tail = along < 0.0 ? saturate(-along / (d.r * stretch)) : 0.0;
        if (along < 0.0) along /= stretch;
        across /= 1.0 - 0.15 * tail * saturate(stretch - 1.0);
        const float angle = atan2(across, along);
        const float outline = 1.0 + 0.1 * sin(2.0 * angle + float(d.seed & 63)) + 0.06 * sin(3.0 * angle + float(d.seed >> 6 & 63));
        const float q = (along * along + across * across) / (d.r * d.r * outline * outline);
        if (q >= 1.0)
            continue;
        // Running, the drop spreads into its trail: flatter, no fatter than the track it leaves.
        const uint h = uint(0.5 * d.r * sqrt(1.0 - q) * (1.0 - 0.4 * tail) * lerp(1.0, 0.55, saturate(stretch - 1.0)) * 1e6); // um
        InterlockedMax(waterMap[t], (min(h, 65535u) << 16) | i);
    }
}
#endif
