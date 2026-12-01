// Close-up materials (docs/spec-textures-generees.md), generated once at startup. For each material, a
// seamless square tile in two textures: colour and cavity, slope and height. Mip 0 is drawn from the recipe;
// each further mip averages 2 x 2 texels of the previous one.
//
// Colour: rgb, the colour factor halved (mean about 0.5, so factors up to 2 fit); a, the cavity (1: open,
// 0: fully occluded). Surface: xy, the height slope along the tile's axes (m per m) * 0.25 + 0.5, which
// averages correctly into the mips; z, the height around 0.5, over each material's HEIGHT_RANGE; w, roughness relative to its mean, centred at 0.5.
// Every recipe starts from one height field: colour and cavity follow it.

RWTexture2DArray<unorm float4> outColor : register(u0);
RWTexture2DArray<unorm float4> outSurface : register(u1);
RWTexture2DArray<unorm float4> inColor : register(u2);   // the previous mip
RWTexture2DArray<unorm float4> inSurface : register(u3);
cbuffer Pass : register(b0)
{
    uint mip;  // 0: draw the recipe; above: average the previous mip
    uint size; // texels per side at this mip
};

#include "GroundMaterialPalette.h"
static const float PI = 3.14159265;

uint Hash(uint3 v) // pcg3d, Jarzynski & Olano 2020, first component
{
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    return v.x;
}

float Random(int2 cell, uint seed) // in [-1, 1]
{
    return float(Hash(uint3(cell, seed)) >> 8) * (2.0 / 16777215.0) - 1.0;
}

int2 Wrap(int2 cell, int2 period)
{
    return (cell % period + period) % period;
}

// 2D gradient noise of period `period` lattice cells along each axis, at p in lattice units. Value in about
// [-0.7, 0.7].
float PeriodicNoise(float2 p, int2 period, uint seed)
{
    const int2 c = (int2)floor(p);
    const float2 f = p - c;
    const float2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    float corners[4];
    [unroll]
    for (int k = 0; k < 4; ++k)
    {
        const int2 o = int2(k & 1, k >> 1);
        const float angle = PI * Random(Wrap(c + o, period), seed);
        corners[k] = dot(float2(cos(angle), sin(angle)), f - o);
    }
    return lerp(lerp(corners[0], corners[1], u.x), lerp(corners[2], corners[3], u.x), u.y);
}

// Periodic Voronoi on a lattice of `period` cells per tile, at p in lattice units: the nearest random point
// (one per cell, jittered within it) and its cell, the second nearest, and the distance to the border between
// them (Quilez: along their bisector, a true distance). The lattice is warped by a periodic noise of half and an
// eighth of a cell, so that the borders wander: straight from corner to corner, the cracks, crystals and stones drawn
// on them read as polygons, a drawing (docs/principes.md, no structure drawn at one stroke).
void Voronoi(float2 p, int period, uint seed, out float2 nearest, out int2 nearestCell, out float border, out int2 nextCell)
{
    p += 0.6 * float2(PeriodicNoise(p * 2.0, period * 2, seed + 11u), PeriodicNoise(p * 2.0, period * 2, seed + 12u))
       + 0.15 * float2(PeriodicNoise(p * 8.0, period * 8, seed + 13u), PeriodicNoise(p * 8.0, period * 8, seed + 14u));
    const int2 c = (int2)floor(p);
    float best = 1e9, second = 1e9;
    float2 next = 0.0;
    nearest = 0.0;
    nearestCell = 0;
    nextCell = 0;
    for (int y = -2; y <= 2; ++y)
        for (int x = -2; x <= 2; ++x)
        {
            const int2 cell = c + int2(x, y), wrapped = Wrap(cell, period);
            const float2 site = cell + 0.5 + 0.4 * float2(Random(wrapped, seed), Random(wrapped, seed + 1u));
            const float d2 = dot(site - p, site - p);
            if (d2 < best)
            {
                second = best; next = nearest; nextCell = nearestCell;
                best = d2; nearest = site; nearestCell = wrapped;
            }
            else if (d2 < second)
            {
                second = d2; next = site; nextCell = wrapped;
            }
        }
    border = dot(0.5 * (nearest + next) - p, normalize(next - nearest));
}

// Round grains on a lattice of `period` cells per tile, at p in lattice units: one in a cell with probability
// `density`, its centre jittered by a quarter cell, its radius (cells) between radius.x and radius.y, at most
// half a cell. Each is a sphere sunk to 40% of its radius; where two meet, the higher wins. Returns the
// height (cells) and the grain's cell, (-1, -1) for none.
float Grains(float2 p, int period, uint seed, float density, float2 radius, out int2 grain)
{
    const int2 c = (int2)floor(p);
    float best = 0.0;
    grain = int2(-1, -1);
    for (int y = -1; y <= 1; ++y)
        for (int x = -1; x <= 1; ++x)
        {
            const int2 cell = c + int2(x, y), wrapped = Wrap(cell, period);
            if (0.5 + 0.5 * Random(wrapped, seed) > density)
                continue;
            const float2 centre = cell + 0.5 + 0.25 * float2(Random(wrapped, seed + 1u), Random(wrapped, seed + 2u));
            const float r = lerp(radius.x, radius.y, 0.5 + 0.5 * Random(wrapped, seed + 3u));
            const float h = r * max(sqrt(saturate(1.0 - dot(p - centre, p - centre) / (r * r))) - 0.4, 0.0);
            if (h > best)
            {
                best = h;
                grain = wrapped;
            }
        }
    return best;
}

// The colour factor of a mineral grain: mostly the sand's own, some light quartz, some dark, some red.
float3 GrainColor(int2 grain, uint seed)
{
    const float kind = 0.5 + 0.5 * Random(grain, seed), shade = 1.0 + 0.15 * Random(grain, seed + 1u);
    if (kind < 0.2)
        return shade * float3(0.45, 0.42, 0.40);
    if (kind < 0.45)
        return shade * float3(1.45, 1.42, 1.36);
    if (kind < 0.6)
        return shade * float3(1.15, 0.85, 0.70);
    return shade * float3(1.0, 0.97, 0.93);
}

// What a recipe gives at a point: the height (m), colour factor, cavity, and roughness offset around the material mean.
struct Sample
{
    float height;
    float3 color;
    float cavity;
    float roughness;
};

// Sand, on an 8 m tile: its mottling and gentle bumps; the grain is in the fine tile. The ripples are drawn
// per pixel by Materials.hlsli (SandRipples): a periodic pattern does not survive the tiling's blends.
Sample Sand(float2 p)
{
    const float mottle = PeriodicNoise(p, 8, 16u) + 0.5 * PeriodicNoise(p * 4.0, 32, 17u);
    Sample s;
    s.height = 0.02 * PeriodicNoise(p * 0.5, 4, 15u);
    s.color = (1.0 + 0.06 * mottle) * float3(1.0, 0.99, 0.97);
    s.cavity = 1.0;
    s.roughness = 0.0;
    return s;
}

// Fine sand, on a 1 m tile: a dense spread of mineral grains of 1.5 to 3 mm, some gravel of 5 to 9 mm, the
// finest grain at the texel, and micro-bumps of 3 cm and 8 mm.
Sample FineSand(float2 p)
{
    const float speck = Random(Wrap((int2)floor(p * 1024.0), 1024), 60u);
    int2 grain, pebble;
    const float grainHeight = Grains(p * 256.0, 256, 61u, 0.7, float2(0.2, 0.4), grain) / 256.0;
    const float pebbleHeight = Grains(p * 64.0, 64, 65u, 0.12, float2(0.15, 0.3), pebble) / 64.0;
    Sample s;
    s.height = 0.0006 * PeriodicNoise(p * 32.0, 32, 69u) + 0.0003 * PeriodicNoise(p * 128.0, 128, 70u)
             + 0.00015 * speck + max(grainHeight, pebbleHeight);
    s.color = (1.0 + 0.12 * speck) * (1.0 + 0.04 * PeriodicNoise(p * 32.0, 32, 71u));
    if (pebbleHeight > grainHeight)
        s.color *= GrainColor(pebble, 66u);
    else if (grainHeight > 0.0)
        s.color *= GrainColor(grain, 62u);
    s.cavity = 1.0;
    s.roughness = 0.0;
    return s;
}

// Rock, on an 8 m tile, strata along y (the pixel shader turns y towards the local vertical, so y climbs
// the cliffs), as a cliff is built (docs/spec-textures-generees.md): layers of about 0.5 m, one in three soft
// and receding a little, grouped into beds of 0.5 to 2 m; each bed cut by joints across the layers, 0.8 to
// 4 m apart, wavy, shifted from one bed to the next. Each block a plane tilted and raised a little. One
// joint or bedding plane in four is an open crack, one in thirteen a crevice of a few centimetres, chamfered;
// the others only a slight step. Lumps of 1 m and 25 cm, roughness down to the texel. Colour: each block its own
// shade, each layer its own tint from pale to rust; red iron stains; dark varnish in streaks running down the
// cliff, lighter weathered crusts; lichen crusts in colonies; cracks, crevices and recesses dark and occluded.
bool BedBottom(int layer, int layers, uint seed) // whether a bed starts at this layer (wrapped): at least every fourth
{
    const int wrapped = (layer % layers + layers) % layers;
    return wrapped % 4 == 0 || Random(int2(wrapped, 5), seed) > 0.0;
}

// The joints of a bed along u, in joint spacings (n per tile): joint k at k plus a jitter of up to 0.35. The
// block u lies in, between joints left and right, and the nearest joint.
void Joints(float u, int n, int bed, uint seed, out int k, out int joint, out float left, out float right)
{
    const int k0 = (int)floor(u);
    left = k0 + 0.35 * Random(int2(Wrap(int2(k0, 0), int2(n, 1)).x, bed), seed);
    const float nextLeft = k0 + 1 + 0.35 * Random(int2(Wrap(int2(k0 + 1, 0), int2(n, 1)).x, bed), seed);
    k = k0;
    right = nextLeft;
    if (u < left)
    {
        k = k0 - 1;
        right = left;
        left = k0 - 1 + 0.35 * Random(int2(Wrap(int2(k0 - 1, 0), int2(n, 1)).x, bed), seed);
    }
    else if (u >= nextLeft)
    {
        k = k0 + 1;
        left = nextLeft;
        right = k0 + 2 + 0.35 * Random(int2(Wrap(int2(k0 + 2, 0), int2(n, 1)).x, bed), seed);
    }
    joint = Wrap(int2(u - left < right - u ? k : k + 1, 0), int2(n, 1)).x;
}

Sample Rock(float2 p)
{
    const float tile = 8.0;
    const float layers = 16.0; // per tile
    const float strata = p.y * (layers / tile) + 0.6 * PeriodicNoise(p * 0.25, 2, 25u) + 0.15 * PeriodicNoise(p, 8, 26u);
    const int rawLayer = (int)floor(strata);
    const int layer = (rawLayer % (int)layers + (int)layers) % (int)layers;
    const float within = frac(strata);
    const float hardness = Random(int2(layer, 0), 27u) > 0.35 ? 1.0 : 0.5 + 0.25 * Random(int2(layer, 2), 34u);
    const float recess = (1.0 - hardness) * smoothstep(0.0, 0.12, within) * smoothstep(1.0, 0.88, within);

    // The bed: from the bed bottom at or below this layer to the next one above.
    int bottom = rawLayer, top = rawLayer + 1;
    [unroll] for (int b = 0; b < 3 && !BedBottom(bottom, 16, 36u); ++b) bottom -= 1;
    [unroll] for (int t = 0; t < 3 && !BedBottom(top, 16, 36u); ++t) top += 1;
    const int bed = (bottom % (int)layers + (int)layers) % (int)layers;
    const float bedThickness = (top - bottom) * (tile / layers); // m
    const float bedV = (strata - bottom) / (top - bottom);

    // The joints of this bed: n per tile, each jittered and wavy, the bed's pattern shifted.
    const int n = 2 + (int)(4.5 + 4.49 * Random(int2(bed, 6), 37u)); // 2 to 10
    const float u = p.x * (n / tile) + n * (0.5 + 0.5 * Random(int2(bed, 7), 38u))
                  + 0.25 * PeriodicNoise(float2(p.x * 0.5, p.y * 2.0), int2(4, 16), 58u);
    int k, joint;
    float left, right;
    Joints(u, n, bed, 59u, k, joint, left, right);
    const float jointDistance = min(u - left, right - u) * (tile / n); // m
    const float bedDistance = min(bedV, 1.0 - bedV) * bedThickness;
    const bool onJoint = jointDistance < bedDistance;
    const float border = min(jointDistance, bedDistance);
    const int2 block = int2(Wrap(int2(k, 0), int2(n, 1)).x, bed);

    const float2 tilt = 0.10 * float2(Random(block, 22u), Random(block, 23u));
    const float facet = 0.04 * Random(block, 24u) + tilt.x * ((u - 0.5 * (left + right)) * (tile / n)) + tilt.y * (bedV - 0.5) * bedThickness;
    // A joint or bedding plane is open, a crevice or closed; its width varies along it.
    const float kind = onJoint ? Random(int2(joint, bed), 39u) : Random(int2(bedV < 0.5 ? bed : (top % (int)layers + (int)layers) % (int)layers, 8), 39u);
    const float along = 0.5 + 0.5 * PeriodicNoise(p * 2.0, 16, 40u) / 0.7;
    const float width = kind > 0.85 ? 0.02 + 0.03 * along : (kind > 0.5 ? 0.006 + 0.012 * along : 0.0);
    const float crack = width > 0.0 ? 1.0 - smoothstep(0.3 * width, width, border) : 0.0;
    const float crevice = kind > 0.85 ? crack : 0.0;
    const float chamfer = width > 0.0 ? 1.0 - smoothstep(0.0, 0.10, border) : 0.0;

    const float rough = 0.07 * PeriodicNoise(p, 8, 50u) + 0.035 * PeriodicNoise(p * 4.0, 32, 28u)
                      + 0.010 * PeriodicNoise(p * 16.0, 128, 29u) + 0.004 * PeriodicNoise(p * 64.0, 512, 30u);
    // Streaks: a noise stretched down the cliff. Crusts: patches of about 1 m.
    const float streak = smoothstep(0.05, 0.45, PeriodicNoise(float2(p.x * 2.0, p.y * 0.25), int2(16, 2), 46u)
                                               + 0.4 * PeriodicNoise(float2(p.x * 8.0, p.y * 0.5), int2(64, 4), 47u));
    const float crust = smoothstep(0.1, 0.4, PeriodicNoise(p, 8, 48u) + 0.5 * PeriodicNoise(p * 4.0, 32, 49u));
    // Iron stains: patches of 30 to 60 cm. Lichens: crusts of 2 to 4 cm in colonies of about a metre, grey green
    // or orange from one colony to the next.
    const float stain = smoothstep(0.25, 0.45, PeriodicNoise(p * 2.0, 16, 51u) + 0.5 * PeriodicNoise(p * 8.0, 64, 52u));
    const float colony = smoothstep(0.0, 0.2, PeriodicNoise(p, 8, 53u) + 0.5 * PeriodicNoise(p * 4.0, 32, 54u));
    const float lichen = colony * smoothstep(0.15, 0.22, PeriodicNoise(p * 24.0, 192, 55u) + 0.5 * PeriodicNoise(p * 64.0, 512, 56u));
    const float3 lichenColor = lerp(float3(1.35, 1.4, 1.2), float3(1.6, 1.05, 0.45), smoothstep(-0.1, 0.1, PeriodicNoise(p * 0.5, 4, 57u)));
    Sample s;
    s.height = 0.6 * facet - 0.03 * chamfer * chamfer - 0.05 * crack - 0.08 * crevice - 0.06 * recess + rough;
    s.color = (1.0 + 0.10 * Random(block, 31u)) * (1.0 + float3(0.05, 0.0, -0.05) * Random(block, 33u))
            * (1.0 + 0.15 * Random(int2(layer, 1), 32u))
            * lerp(float3(1.08, 1.05, 1.0), float3(1.12, 0.88, 0.7), 0.5 + 0.5 * Random(int2(layer, 3), 35u))
            * lerp(1.0, float3(1.15, 0.7, 0.5), 0.8 * stain) * lerp(1.0, float3(0.6, 0.55, 0.5), streak)
            * (1.0 + 0.30 * crust) * (1.0 - 0.35 * crack) * (1.0 - 0.15 * recess);
    s.color = lerp(s.color, lichenColor, lichen);
    s.cavity = 1.0 - 0.35 * crack - 0.2 * crevice - 0.08 * chamfer * chamfer - 0.15 * recess;
    s.roughness = 0.0;
    return s;
}

// Fine rock, on a 1 m tile: crystals of about 2.5 mm, each its own shade, a few dark and a few light ones;
// roughness of 4 mm and 2 mm; pits of 3 to 8 mm.
Sample FineRock(float2 p)
{
    float2 nearest;
    int2 crystal, unused;
    float border;
    Voronoi(p * 400.0, 400, 80u, nearest, crystal, border, unused);
    const float kind = 0.5 + 0.5 * Random(crystal, 81u);
    const float shade = (kind < 0.1 ? 0.6 : (kind > 0.9 ? 1.25 : 1.0)) * (1.0 + 0.10 * Random(crystal, 82u));
    int2 pit;
    const float pitDepth = 0.6 * Grains(p * 64.0, 64, 84u, 0.1, float2(0.1, 0.25), pit) / 64.0;
    const float pitted = saturate(pitDepth / 0.001);
    Sample s;
    s.height = 0.0015 * PeriodicNoise(p * 256.0, 256, 85u) + 0.0006 * PeriodicNoise(p * 512.0, 512, 86u)
             + 0.0001 * Random(crystal, 83u) - pitDepth;
    s.color = shade * (1.0 - 0.3 * pitted);
    s.cavity = 1.0 - 0.4 * pitted;
    s.roughness = 0.0;
    return s;
}

// Angular stones on dust, `period` per tile of `tile` m: each its Voronoi cell shrunk by a wide gap,
// bevelled, with its own tilt, height and shade; four cells in ten empty. Stones never cross their cell, so
// none is cut. Darker dust at their feet.
void Stones(float2 p, float tile, float period, uint seed, inout Sample s)
{
    const float cell = tile / period;
    float2 nearest;
    int2 stone, unused;
    float border;
    Voronoi(p / cell, (int)period, seed, nearest, stone, border, unused);
    border *= cell; // m
    const float gap = cell * (0.22 + 0.16 * (0.5 + 0.5 * Random(stone, seed + 1u)));
    const float bevel = 0.10 * cell;
    const bool present = Random(stone, seed + 4u) > -0.2;
    const float2 tilt = 0.45 * float2(Random(stone, seed + 5u), Random(stone, seed + 6u));
    const float top = cell * (0.25 + 0.15 * Random(stone, seed + 7u)) + dot(tilt, p - nearest * cell);
    const float rise = present ? saturate((border - gap) / bevel) : 0.0;
    const float height = top * rise * rise * (3.0 - 2.0 * rise);
    if (height > s.height)
    {
        s.height = height;
        s.color = 0.85 + 0.25 * Random(stone, seed + 2u) + float3(0.04, 0.0, -0.04) * Random(stone, seed + 3u);
    }
    if (present) // the stone's foot, in the dust around it
        s.cavity = min(s.cavity, 1.0 - 0.45 * (1.0 - smoothstep(0.0, gap, border)) * (border < gap ? 1.0 : 0.0));
}

// Scree and gravel, on a 4 m tile: stones of about 25 cm and 10 cm scattered on lighter dust.
Sample Scree(float2 p)
{
    Sample s;
    s.height = 0.0;
    s.color = 1.35; // dust
    s.cavity = 1.0;
    s.roughness = 0.0;
    Stones(p, TILES[MATERIAL_SCREE], 10.0, 41u, s);
    Stones(p, TILES[MATERIAL_SCREE], 24.0, 48u, s);
    return s;
}

// Fine scree, on a 1 m tile: grit of about 2 cm and 8 mm, and mineral grains, on dust speckled at the texel.
Sample FineScree(float2 p)
{
    const float speck = Random(Wrap((int2)floor(p * 1024.0), 1024), 90u);
    Sample s;
    s.height = 0.00015 * speck;
    s.color = 1.0 + 0.08 * speck;
    s.cavity = 1.0;
    s.roughness = 0.0;
    int2 grain;
    const float grainHeight = Grains(p * 256.0, 256, 91u, 0.3, float2(0.2, 0.4), grain) / 256.0;
    if (grainHeight > 0.0)
    {
        s.height += grainHeight;
        s.color *= GrainColor(grain, 95u);
    }
    Stones(p, 1.0, 50.0, 100u, s);
    Stones(p, 1.0, 120.0, 108u, s);
    return s;
}

// Clean wind-sculpted snow on a 4 m tile (y axis aligned with prevailing wind in Materials.hlsli):
// streamlined sastrugi drifts and carved flutes (0.4-2.5 m), scalloped wind ripples (12-40 cm), and soft
// granular snow clusters (1.5-12 cm). Relief comes primarily from 3D sculpted slopes; troughs keep only a
// delicate glacial-blue micro-cavity and never read as dark smudges or debris.
Sample CleanSnow(float2 p)
{
    const float2 uv = p / TILES[MATERIAL_SNOW_CLEAN];
    const float2 w1 = float2(PeriodicNoise(uv * 2.0, int2(2, 2), 110u), PeriodicNoise(uv * 2.0, int2(2, 2), 111u));
    const float2 w2 = float2(PeriodicNoise(uv * 4.0, int2(4, 4), 112u), PeriodicNoise(uv * 4.0, int2(4, 4), 113u));
    const float2 q = uv + 0.11 * w1 + 0.035 * w2;

    // Sweeping streamlined sastrugi elongated along y (prevailing wind) across mixed scales to avoid regular rhythm.
    const float s0 = PeriodicNoise(q * float2(4.0, 2.0), int2(4, 2), 114u);
    const float s0Shift = PeriodicNoise((q + float2(0.028, 0.050)) * float2(4.0, 2.0), int2(4, 2), 114u);
    const float ridge0 = 0.255 - sqrt(s0 * s0 + 0.016);
    const float s1 = PeriodicNoise((q + float2(0.035 * s0, 0.025 * ridge0)) * float2(8.0, 3.0), int2(8, 3), 115u);
    const float ridge1 = 0.255 - sqrt(s1 * s1 + 0.018);
    const float s2 = PeriodicNoise((q + float2(0.025 * s1, 0.020 * s0)) * float2(14.0, 5.0), int2(14, 5), 123u);
    const float driftPatch = 0.62 + 0.62 * smoothstep(-0.35, 0.35, PeriodicNoise(uv * 2.0, int2(2, 2), 116u));

    // Transverse wind ripples and scalloped erosion scoops (12-45 cm), heavily warped so they stay organic.
    const float2 qRip = uv + 0.075 * w1 + 0.032 * w2 + float2(0.022 * s1, 0.042 * s0);
    const float rip1 = PeriodicNoise(qRip * float2(7.0, 16.0), int2(7, 16), 117u);
    const float scoop = PeriodicNoise(qRip * float2(18.0, 9.0), int2(18, 9), 118u);
    const float ripProfile = 0.56 * rip1 + 0.44 * (0.255 - sqrt(scoop * scoop + 0.020));

    // Soft pillowing and sintered granular snow clusters (3-12 cm); drop exact-Nyquist c4=256 to avoid grazing normal boil.
    const float c1 = PeriodicNoise(uv * 32.0, int2(32, 32), 119u);
    const float c2 = PeriodicNoise(uv * 64.0, int2(64, 64), 120u);
    const float c3 = PeriodicNoise(uv * 128.0, int2(128, 128), 121u);

    const float asymLip = 0.48 * (s0 - s0Shift) * smoothstep(-0.16, 0.28, s0);
    const float hSastrugi = 0.052 * driftPatch * (0.48 * s0 + 0.36 * ridge0 + asymLip + 0.38 * s1 + 0.22 * ridge1 + 0.20 * s2);
    const float hRipples = 0.018 * (0.65 + 0.50 * driftPatch) * ripProfile;
    const float hClumps = 0.0058 * c1 + 0.0020 * c2 + 0.00055 * c3;

    // Put delicate glacial-blue cavity inside crisp carved wind flutes and granular pores, not broad bruised blotches.
    const float hn = clamp((hSastrugi + hRipples) / 0.032, -1.0, 1.0);
    const float flute = clamp((0.35 * (ridge0 + ridge1) + 0.50 * ripProfile) * driftPatch, -1.0, 1.0);
    const float hm = clamp(hClumps / 0.0042, -1.0, 1.0);
    const float recess = saturate(-0.45 * flute - 0.50 * hm - 0.18 * hn);

    Sample s;
    s.height = hSastrugi + hRipples + hClumps;
    s.color = (1.0 + 0.016 * hn + 0.022 * flute + 0.020 * hm) * lerp(float3(1.0, 1.0, 1.0), float3(0.942, 0.976, 1.034), recess);
    s.cavity = saturate(0.968 + 0.028 * hn + 0.032 * flute + 0.020 * hm);
    // Wind-scoured crests pack into a subtly smoother sintered skin; sheltered troughs stay powdery matte.
    s.roughness = clamp(-0.12 * hn - 0.030 * hm + 0.018 * c2, -0.18, 0.16);
    return s;
}

// Fine pristine snow on a 1 m tile (1 mm/texel): soft powdery micro-clumps (2-4 cm) and gentle sugar-like
// snow granules (6-12 mm), band-limited well below Nyquist so grazing sunset snow never shimmers.
Sample FineSnow(float2 p)
{
    const float n24 = PeriodicNoise(p * 24.0, int2(24, 24), 131u);
    const float n48 = PeriodicNoise(p * 48.0, int2(48, 48), 132u);
    const float n128 = PeriodicNoise(p * 128.0, int2(128, 128), 133u);
    const float n256 = PeriodicNoise(p * 256.0, int2(256, 256), 134u);
    int2 grain;
    const float grainH = Grains(p * 128.0, 128, 130u, 0.65, float2(0.26, 0.48), grain) / 128.0;
    const float h = 0.0024 * n24 + 0.0012 * n48 + 0.00024 * n128 + 0.00005 * n256
                  + 0.18 * (grainH - 0.00030);
    const float micro = clamp(h / 0.0020, -1.0, 1.0);
    const float pore = saturate(-micro);

    Sample s;
    s.height = h;
    s.color = (1.0 + 0.028 * micro) * lerp(float3(1.0, 1.0, 1.0), float3(0.955, 0.982, 1.030), pore);
    s.cavity = saturate(0.978 + 0.022 * micro);
    s.roughness = clamp(-0.045 * micro, -0.07, 0.07);
    return s;
}

Sample Recipe(uint material, float2 p)
{
    if (material == MATERIAL_SAND)
        return Sand(p);
    if (material == MATERIAL_ROCK)
        return Rock(p);
    if (material == MATERIAL_SCREE)
        return Scree(p);
    if (material == MATERIAL_FINE + MATERIAL_SAND)
        return FineSand(p);
    if (material == MATERIAL_FINE + MATERIAL_ROCK)
        return FineRock(p);
    if (material == MATERIAL_FINE + MATERIAL_SCREE)
        return FineScree(p);
    if (material == MATERIAL_SNOW_CLEAN || material == MATERIAL_SNOW)
        return CleanSnow(p);
    if (material == MATERIAL_FINE_SNOW)
        return FineSnow(p);

    // A missing photo falls back to the same physical tile and material class.
    // Every noise here repeats at the tile boundary, including the slope samples
    // taken one texel outside it. Clay and litter have centimetric relief.
    const float2 uv = p / TILES[material];
    const uint seed = material * 13u + 137u;
    const float body = PeriodicNoise(uv * 4, 4, seed);
    const float grain = PeriodicNoise(uv * 32, 32, seed + 1u);
    float relief = 0.33 * body + 0.055 * grain;
    if (material == MATERIAL_BASALT || material == MATERIAL_ROCK_TOP)
        relief += 0.18 * (abs(PeriodicNoise(uv * 8, 8, seed + 2u)) - 0.18);
    else if (material == MATERIAL_GRANITE)
        relief += 0.12 * abs(PeriodicNoise(uv * 20, 20, seed + 3u));
    else if (material == MATERIAL_SANDSTONE)
        relief += 0.075 * sin(2.0 * PI * (uv.y * 6.0 + uv.x + 0.65 * body));
    else if (material == MATERIAL_LITTER)
        relief += 0.16 * PeriodicNoise(uv * float2(12, 40), int2(12, 40), seed + 4u);
    else if (material == MATERIAL_COBBLE)
    {
        int2 pebble;
        relief += Grains(uv * 18.0, 18, seed + 5u, 0.85, float2(0.26, 0.49), pebble) - 0.07;
    }
    Sample s;
    s.height = HEIGHT_RANGE[material] * relief;
    s.color = 1.0 + 0.55 * relief + 0.19 * grain;
    s.cavity = saturate(0.96 + 0.32 * relief);
    s.roughness = 0.0;
    return s;
}

[numthreads(8, 8, 1)]
void CSMain(uint3 id : SV_DispatchThreadID)
{
    if (id.x >= size || id.y >= size)
        return;
    if (mip > 0)
    {
        float4 color = 0.0, surface = 0.0;
        [unroll]
        for (uint k = 0; k < 4; ++k)
        {
            const uint3 source = uint3(id.xy * 2 + uint2(k & 1, k >> 1), id.z);
            color += inColor[source];
            surface += inSurface[source];
        }
        outColor[id] = 0.25 * color;
        outSurface[id] = 0.25 * surface;
        return;
    }

    // Material id.z at mip 0. Slope by centred differences over one texel, wrapping around the tile.
    const float tile = TILES[id.z], texel = tile / size;
    const float2 p = (id.xy + 0.5) * texel;
    // The legacy sand and limestone recipes were authored on periodic 8 m tiles.
    const float recipeScale = (id.z == MATERIAL_SAND || id.z == MATERIAL_ROCK) ? 8.0 / tile : 1.0;
    const Sample s = Recipe(id.z, p * recipeScale);
    const float2 slope = float2(Recipe(id.z, (p + float2(texel, 0.0)) * recipeScale).height - Recipe(id.z, (p - float2(texel, 0.0)) * recipeScale).height,
                                Recipe(id.z, (p + float2(0.0, texel)) * recipeScale).height - Recipe(id.z, (p - float2(0.0, texel)) * recipeScale).height)
                       / (2.0 * texel);
    outColor[id] = float4(saturate(0.5 * s.color), saturate(s.cavity));
    outSurface[id] = float4(saturate(slope * 0.25 + 0.5), saturate(s.height / HEIGHT_RANGE[id.z] + 0.5), saturate(s.roughness + 0.5));
}
