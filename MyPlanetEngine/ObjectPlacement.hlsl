// Objects near the camera (docs/spec-objets-proximite.md): each frame, the lattice cells around the camera, one octave
// of sizes per lattice level and class, stones then tufts, decide their object afresh, the same every frame. An
// object's place, size and shape come from its cell of the planet's lattice alone, never from the mesh nor the camera; the camera only decides whether it
// is seen, and its fade. Its foot lies on the exact ground, the relief without any filtering, which the sliding
// mesh draws more or less closely: the gap between the two is measured here.
//
// Two passes: a light one over every cell keeps the candidates that may be seen (CullMain, compiled from
// ObjectCandidates.hlsl), a heavy one evaluates them (CSMain).
//
// The lattice: the planet frame's Cartesian grid. The ground where the vertical's largest component is along axis a
// takes its objects from the grid of the two other axes, projected along a onto the sphere: no seam, nothing that
// moves, each cell of s x s covering s^2 / |up.a| of the ground.
#define NO_MATERIAL_TEXTURES
#define EROSION_WAVE_LIST // neighbouring candidates list their rivers' nodes together (Erosion.hlsli)
#include "Planet.hlsli"
#include "CityLand.hlsli"
#include "PlanetSettings.hlsli"
#include "SurfaceStack.hlsli"
#include "Terrain.hlsli"
#include "Mesh.hlsli"
#include "Materials.hlsli"
#include "Objects.hlsli"
#include "Vegetation.hlsli"
#include "Meadow.hlsli"
#include "Shadows.hlsli"
#include "Moss.hlsli"
#if TERRAIN_FOLD_REVIEW && !defined(AIRLESS_SURFACE)
#include "TerrainFoldAtlas.hlsli"
#endif

StructuredBuffer<FaceVertex> mesh : register(t0);         // the mesh as drawn
StructuredBuffer<float4> facePlacement : register(t3);   // compact 16-byte (clampedElev, horizon, waterLevel, 0)
RWStructuredBuffer<ObjectInstance> instances : register(u0);
RWByteAddressBuffer counters : register(u1);              // the indirect draw's arguments, then the measures

cbuffer Placement : register(b1)
{
    uint2 camX, camY, camZ;    // the camera, planet frame (m), doubles
    uint2 footX, footY, footZ; // its foot on the sphere of radius R
    float pixelAngle;          // one pixel's angle on screen (rad)
    uint  flags;               // 1: objects pop at their size instead of growing (the pop measure's reference);
                               // 2: the census, every cell recorded, kept or not, the camera's say left out (tools/banc_objets.py)
    uint  planeCount;
    uint  sliceBase;           // the first pass: this dispatch's first slice, stones and tufts, then the plants' apart
    int4  planes[3];           // x: axis, y: its sign, zw: the camera's cell of FINEST_CELL m
};

// Counters, in uints: the stones' draw's arguments (instance count at 1), the measures (D3DApp::ObjectStat), then the
// tufts' draw's arguments from TUFT_ARGUMENTS; the plants' measures.
static const uint COUNT_PLACED = 5, COUNT_MEASURED = 6, GAP_SUM = 7, GAP_BELOW = 8, GAP_ABOVE = 9, FLOAT_RATIO = 10,
                  COUNT_FLOATING = 11, COUNT_EVALUATED = 12, SINK_RATIO = 13, GAP_PIXELS = 14, COUNT_TUFTS = 15,
                  TUFT_ARGUMENTS = 16, PLANT_FLOATING = 27, PLANT_GAP = 28;
// D3DApp::ObjectCandidates; the census writes one record per candidate, from the start.
static const uint CANDIDATES = 262144;
static const int WINDOW = GROUND_OBJECT_WINDOW;
// The plants' windows, in tiles of the octave's smallest height: trees keep their volume down to 5 pixels.
// D3DApp::PlanetPlantWindow.
static const int PLANET_PLANT_WINDOW = 512;

// Keep the same nearby blocks in both passes when the driver looks away.
// Allow for the chase camera arm, the full chassis and in-flight frames.
bool RoverBoulder(float distanceM, float size)
{
    return (flags & ROVER_ROCK_FLAG) != 0 && distanceM < 20.0 && size >= 0.70;
}

#ifdef AIRLESS_SURFACE
#define INV_R (1.0L / (double)faceParams.y)

// Keep the full clearance mask. On its wild side, taper the existing stone
// population by distance to the union of reserved cells, including corners.
// Only already accepted stones near a lunar bank need this neighbourhood.
float AirlessStoneShare(float3 pos,float3 q,float size)
{
    const float2 xy=mul(float4(pos,1),cityFromFace).xy;
    const float2 uv=(xy-cityLandGrid.xy)/cityLandGrid.z;
    if(any(uv < -2) || any(uv >= 258)) return 1;
    const int2 base=(int2)floor(uv);
    float dist2=4;
    [loop] for(int y=max(base.y-2,0);y<=min(base.y+2,255);++y)
    {
        [loop] for(int x=max(base.x-2,0);x<=min(base.x+2,255);++x)
        {
            const uint bit=uint(y*256+x),word=bit/32;
            if((cityLandBits[word/4][word%4] & (1u<<(bit%32)))==0u) continue;
            const float2 delta=max(abs(uv-float2(x,y)-.5)-.5,0);
            dist2=min(dist2,dot(delta,delta));
        }
    }
    if(dist2>=4) return 1;
    // Vary the width over 4–16 m patches in the body frame. Gravel returns
    // first while the footprint of a boulder stays clear of the entire mask.
    const float patch=Fbm1(q,4,2,-16,.6,uint(nadir.w)+0x7863u);
    const float width=cityLandGrid.z*lerp(1,2,smoothstep(-.22,.22,patch));
    const float radius=.15+.85*size;
    return smoothstep(radius,max(radius+.5,width),cityLandGrid.z*sqrt(dist2));
}
#else
static const double INV_R = 1.0L / 6378000.0L;
#endif // 1 / D3DApp::PlanetRadius, folded by the compiler

double3 Double3(uint2 x, uint2 y, uint2 z)
{
    return double3(asdouble(x.x, x.y), asdouble(y.x, y.y), asdouble(z.x, z.y));
}

double Component(double3 v, int i)
{
    return i == 0 ? v.x : i == 1 ? v.y : v.z;
}

float3 FaceLocal(float3 v)
{
    return float3(dot(v, faceX.xyz), dot(v, faceY.xyz), dot(v, faceZ.xyz));
}

// The mesh's cell at the face-plane point xy (m): the face's, or the ring's there, as wide as it is deep.
float MeshCell(float2 xy)
{
    return 2.0 * max(SquareRadius(MeshChartPoint(xy)), faceParams.x) / faceParams.w;
}

// The elevation the mesh draws at the face-plane point xy: the triangle over it, as the index buffer splits the cells
// (D3DApp.cpp), interpolated; max(e, 0) as its vertices are placed. False off the mesh, or by a culled vertex.
bool MeshElevationAt(float2 xy, out float elevation, out float horizon, out float3 normal, out float waterLevel,
                     bool grassRoot = false, bool needNormal = false)
{
    elevation = 0.0;
    waterLevel = 0.0;
    float stageWeight = 0.0;
    horizon = 0.0;
    normal = float3(0.0, 0.0, 1.0);
    xy = MeshChartPoint(xy);
    const uint n = (uint)faceParams.w;
    const float halfWidth = faceParams.x, side = SquareRadius(xy);
    uint3 ids;
    float3 bary;
    if (side <= halfWidth)
    {
        const float2 g = (xy / halfWidth * 0.5 + 0.5) * n;
        const uint2 c = min((uint2)max(floor(g), 0.0), n - 1);
        const float2 t = g - c;
        const uint v0 = c.y * (n + 1) + c.x;
        if (t.x + t.y <= 1.0) // v0, v2, v1
        {
            ids = uint3(v0, v0 + 1, v0 + n + 1);
            bary = float3(1.0 - t.x - t.y, t.x, t.y);
        }
        else // v2, v3, v1
        {
            ids = uint3(v0 + n + 2, v0 + n + 1, v0 + 1);
            bary = float3(t.x + t.y - 1.0, 1.0 - t.x, 1.0 - t.y);
        }
    }
    else
    {
        // Between rings `ring` and `ring` + 1, the face's border being ring 0; along the border as BorderPoint goes.
        const uint ring = (uint)floor(log(side / halfWidth) / log(ringParams.y));
        if (ring + 1 > (uint)ringParams.x)
            return false;
        const float2 u = xy / side;
        const float b = abs(u.y) >= abs(u.x) ? (u.y < 0.0 ? 0.5 * (u.x + 1.0) : 2.0 + 0.5 * (1.0 - u.x))
                                             : (u.x > 0.0 ? 1.0 + 0.5 * (u.y + 1.0) : 3.0 + 0.5 * (1.0 - u.y));
        const uint b0 = min((uint)floor(b * n), 4 * n - 1), b1 = (b0 + 1) % (4 * n);
        const float inner = halfWidth * pow(ringParams.y, (float)ring), outer = halfWidth * pow(ringParams.y, (float)(ring + 1));
        const float2 i0 = BorderPoint(b0, n) * inner, i1 = BorderPoint(b1, n) * inner;
        const float2 o0 = BorderPoint(b0, n) * outer, o1 = BorderPoint(b1, n) * outer;
        // Triangles (inner0, outer0, outer1) and (inner0, outer1, inner1), as D3DApp.cpp joins the rings.
        float2 a = i0, e1 = o0 - i0, e2 = o1 - i0;
        ids = uint3(RingVertex(ring, b0, n), RingVertex(ring + 1, b0, n), RingVertex(ring + 1, b1, n));
        float det = e1.x * e2.y - e1.y * e2.x;
        float2 p = xy - a;
        bary.yz = float2(p.x * e2.y - p.y * e2.x, e1.x * p.y - e1.y * p.x) / det;
        if (bary.y < -1e-4 || bary.z < -1e-4 || bary.y + bary.z > 1.0 + 1e-4)
        {
            e1 = o1 - i0;
            e2 = i1 - i0;
            ids = uint3(RingVertex(ring, b0, n), RingVertex(ring + 1, b1, n), RingVertex(ring, b1, n));
            det = e1.x * e2.y - e1.y * e2.x;
            bary.yz = float2(p.x * e2.y - p.y * e2.x, e1.x * p.y - e1.y * p.x) / det;
        }
        bary.x = 1.0 - bary.y - bary.z;
    }
    if (!grassRoot && !needNormal)
    {
        [unroll]
        for (int k = 0; k < 3; ++k)
        {
            const float4 p = facePlacement[ids[k]];
            if ((asuint(p.x) & 0x7fffffffu) > 0x7f800000u) // culled: NaN
                return false;
            elevation += bary[k] * p.x;
            horizon += bary[k] * p.y;
            waterLevel += bary[k] * p.z;
        }
        return true;
    }
    float3 corners[3];
    [unroll]
    for (int k = 0; k < 3; ++k)
    {
        const FaceVertex v = mesh[ids[k]];
        if ((asuint(v.pos.x) & 0x7fffffffu) > 0x7f800000u) // culled: NaN
            return false;
#if TERRAIN_FOLD_REVIEW && !defined(AIRLESS_SURFACE)
        // A horizontally displaced rock face has no unique root on this radial line.
        if (grassRoot && (v.corniceSite & 0x80000000u) != 0u && bary[k] > 0.0)
            return false;
        // Reconstruct the undeformed substrate elevation; callers apply the 3D fold directly.
        const float vElev = (v.corniceSite >> 31) != 0u ? v.corniceOffset : v.elevation;
#else
        const float vElev = v.elevation;
#endif
        elevation += bary[k] * max(vElev, TERRAIN_MIN_HEIGHT);
        // Dry floodplain vertices can carry a nominal channel stage. Interpolate the stage over wet corners only.
        const float waterWeight = grassRoot && v.waterCoverage <= 0.0 && v.waterDepth <= 0.0 ? 0.0 : bary[k];
        waterLevel += waterWeight * v.water.w;
        stageWeight += waterWeight;
        horizon += bary[k] * v.horizon;
        corners[k] = v.pos;
    }
    if (grassRoot && stageWeight > 0.0)
        waterLevel /= stageWeight;
    normal = normalize(cross(corners[1] - corners[0], corners[2] - corners[0]));
    normal *= normal.z < 0.0 ? -1.0 : 1.0; // up, roughly: the face's z
    return true;
}

bool MeshElevationAt(float2 xy, out float elevation, out float horizon, out float3 normal)
{
    float waterLevel;
    return MeshElevationAt(xy, elevation, horizon, normal, waterLevel);
}

// The exact ground, the mesh's own function as its cells shrink under 2 m: every octave, the creases as rounded as at
// CREASE_MIN_CELL, the lattice in double precision.
float ExactRawElevation(double3 u)
{
    gMaxFrequency = NO_LIMIT;
    gCreaseMaxFrequency = faceParams.y / (MESH_BAND_LIMIT * CREASE_MIN_CELL);
    gExactLattice = true;
    return ReliefElevation(u);
}
float ExactElevation(double3 u)
{
    return max(ExactRawElevation(u), TERRAIN_MIN_HEIGHT);
}

#ifndef AIRLESS_SURFACE
// Fixed planetary transects use band-limited signed beds and distinguish salt water from a river stage.
// A maximum land height also tests whether a low sandy profile can accommodate a short, steep scarp.
float BeachSeaAccess(double3 u, float3 axis1, float3 axis2, float radius, float maxLand)
{
    const double3 x = (double3)axis1 * ((double)radius * INV_R);
    const double3 y = (double3)axis2 * ((double)radius * INV_R);
    const double3 offsets[4] = { x, -x, y, -y };
    float sea = 0.0;
    const float maxFrequency = gMaxFrequency, creaseFrequency = gCreaseMaxFrequency;
    const bool exactLattice = gExactLattice;
    gMaxFrequency = faceParams.y / 12.0;
    gCreaseMaxFrequency = gMaxFrequency;
    gExactLattice = true;
    [loop] for (uint i = 0u; i < 4u; ++i)
    {
        const float bed = ReliefElevation(u + offsets[i]);
        if (bed > maxLand) { sea = 0.0; break; }
        if (gWaterLevel <= 0.0)
            sea = max(sea, smoothstep(0.01, 0.22, -bed));
        if (maxLand >= 1e8 && sea >= 1.0) break;
    }
    gMaxFrequency = maxFrequency;
    gCreaseMaxFrequency = creaseFrequency;
    gExactLattice = exactLattice;
    return sea;
}

float BeachSeaAccess(double3 u, float3 axis1, float3 axis2)
{
    return BeachSeaAccess(u, axis1, axis2, BEACH.z, 1e9);
}

// Only a surviving low root needs this test. The dry side must stay low across the same
// 60 m footprint used by the rendered beach, and an opposing transect must reach sea water.
bool OnActiveBeachScarp(Materials m, float height, float stage, double3 u, float3 axis1, float3 axis2)
{
    [branch] if (ActiveBeachEnabled() && stage <= 0.0 && height >= 0.0 && height <= ActiveBeachTop(m)
                 && m.temperature > 0.0)
        return BeachSeaAccess(u, axis1, axis2, SHORE_BASELINE, height + SHORE_BASELINE * BEACH_SLOPE.y) >= 0.5;
    return false;
}

float4 WoodyShoreSupport(Materials m, float localSea, float slope)
{
    const float warmSand = smoothstep(0.0, 3.0, m.temperature) * (1.0 - smoothstep(BEACH_SLOPE.x, BEACH_SLOPE.y, slope));
    return max(m.sandyShore, float4(0.85 * localSea, 2.25 * localSea, warmSand * localSea, localSea));
}
#endif

// The lattice's slices: one per class and octave, stones (OBJECT_OCTAVES), tufts (TUFT_OCTAVES), deadwood (DEADWOOD_OCTAVES),
// geological outcrops (OUTCROP_OCTAVES), then plants (PLANT_OCTAVES).
static const uint STONES = 0, TUFTS = 1, DEADWOOD = 2, OUTCROPS = 3, PLANTS = 4;
static const uint STONE_SLICES = (uint)(OBJECT_OCTAVES.y - OBJECT_OCTAVES.x + 1);
static const uint TUFT_SLICES = (uint)(TUFT_OCTAVES.y - TUFT_OCTAVES.x + 1);
static const uint DEADWOOD_SLICES = (uint)(DEADWOOD_OCTAVES.y - DEADWOOD_OCTAVES.x + 1);
static const uint OUTCROP_SLICES = (uint)(OUTCROP_OCTAVES.y - OUTCROP_OCTAVES.x + 1);
static const uint DEADWOOD_SLICE = STONE_SLICES + TUFT_SLICES;
static const uint OUTCROP_SLICE = DEADWOOD_SLICE + DEADWOOD_SLICES;
static const uint PLANT_SLICE = OUTCROP_SLICE + OUTCROP_SLICES; // D3DApp::ObjectSlices must match
static const float FINEST_CELL = 4.0 * exp2((float)OBJECT_OCTAVES.x); // the stones' finest cell (m); D3DApp::ObjectFinestCell

uint SliceClass(uint slice)
{
    return slice < STONE_SLICES ? STONES
         : slice < DEADWOOD_SLICE ? TUFTS
         : slice < OUTCROP_SLICE ? DEADWOOD
         : slice < PLANT_SLICE ? OUTCROPS : PLANTS;
}
int SliceOctave(uint slice)
{
    return slice < STONE_SLICES ? OBJECT_OCTAVES.x + (int)slice
         : slice < DEADWOOD_SLICE ? TUFT_OCTAVES.x + (int)(slice - STONE_SLICES)
         : slice < OUTCROP_SLICE ? DEADWOOD_OCTAVES.x + (int)(slice - DEADWOOD_SLICE)
         : slice < PLANT_SLICE ? OUTCROP_OCTAVES.x + (int)(slice - OUTCROP_SLICE)
         : PLANT_OCTAVES.x + (int)(slice - PLANT_SLICE);
}
float CellsPerSize(uint kind) { return (kind == STONES || kind == DEADWOOD) ? 4.0 : (kind == TUFTS || kind == OUTCROPS) ? 2.0 : 0.25; }
int Window(uint kind) { return (kind == STONES || kind == DEADWOOD || kind == OUTCROPS) ? WINDOW / 2 : kind == TUFTS ? WINDOW : PLANET_PLANT_WINDOW; } // cells per side

// A cell's candidate: its place in the cell, its size within the octave, its draw, its looks; its point on the sphere.
struct Candidate
{
    uint kind;                // STONES or TUFTS
    int octave, axis, b, c;   // its octave; the plane's axis and the two others
    float d, cell, size;      // the octave's smallest object, its lattice cell, its own width (m)
    float2 cellJitter;        // the accepted foot's coordinates inside its planet-fixed cell
    float accept;             // its draw, in [0, 1)
    uint3 looks;              // random bits for its turn, shape and colour
    double3 p;                // its point on the sphere of radius R, planet frame (m)
    float3 up;                // the vertical there, planet frame
    float chance;             // the probability to keep it per unit share of ground covered
    float patches, clumps;    // the patches and clumps there (OBJECT_PATCHES, OBJECT_CLUMPS), their mean over the ground 1
    float stony;              // a stone's: the stoniness field there (OBJECT_STONY)
};

// Where debris lies at all (OBJECT_STONY): the stoniness field, raised by `drive`, what strips the ground of its fines.
float Stoniness(float field, float drive)
{
    return SpreadStep(OBJECT_STONY.x, OBJECT_STONY.y, field + OBJECT_STONY.z * drive, 0.0);
}

float WoodlandBoulderBound(Candidate k)
{
    return 0.007*k.patches*smoothstep(0.32,0.62,k.size)*(1.0-smoothstep(1.4,1.95,k.size));
}

// Cliff-foot talus, coastal boulders and alpine outcrops: peaks in 0.5-4 m boulders.
float TalusBoulderShare(float d)
{
    return 0.075 * smoothstep(0.20, 0.50, d) * exp(-0.38 * d);
}

// Riverbank cobbles and small stream stones: 6 cm - 0.5 m.
float RiverCobbleShare(float d)
{
    return 0.015 * smoothstep(0.05, 0.16, d) * exp(-2.0 * d);
}

// Golombek and Rapp's law: the share of the ground covered by rocks of width d to 2d, for the abundance k.
float GolombekShare(float k, float d)
{
    const float q = 1.79 + 0.152 / max(k, 1e-4);
    return k * (exp(-q * d) - exp(-2.0 * q * d));
}

// The pebbles of sand and bare soil (PEBBLES): the same share in each octave, fading past PEBBLES.y m.
float PebbleShare(float d)
{
    return PEBBLES.x * exp(-d / PEBBLES.y);
}

// Two existing size classes, 3 to 12 cm. The light pass must admit these even
// where the region has very few natural stones.
float VergePebbles(Candidate k)
{
    return k.d < .125 ? .018 * k.clumps : 0.;
}

// The candidate of cell `index` of the plane planes[plane] in `slice`. False outside the plane's own ground, where the
// vertical's largest component is along its axis, or when nothing can be kept there, whatever the ground.
// Geometric lattice half of MakeCandidate: pure hashes + sphere point, zero Fbm noise.
bool MakeCandidateGeom(uint slice, uint plane, int2 index, out Candidate k)
{
    const int4 pl = planes[plane];
    k.kind = SliceClass(slice);
#ifdef AIRLESS_SURFACE
    if(k.kind!=STONES)return false;
#endif
    k.octave = SliceOctave(slice);
    k.axis = pl.x;
    k.b = (pl.x + 1) % 3;
    k.c = (pl.x + 2) % 3;
    k.d = exp2((float)k.octave);
    k.cell = CellsPerSize(k.kind) * k.d;
    // Class-stable seed slice: adding boulder octave +1, tuft octave -1, deadwood or outcrops never shifts existing objects or trees.
    uint seedSlice;
    if (k.kind == PLANTS)
        seedSlice = 8u + (uint)(k.octave - PLANT_OCTAVES.x);
    else if (k.kind == STONES)
        seedSlice = k.octave <= 0 ? (uint)(k.octave - OBJECT_OCTAVES.x) : 20u + (uint)(k.octave - 1);
    else if (k.kind == DEADWOOD)
        seedSlice = 28u + (uint)(k.octave - DEADWOOD_OCTAVES.x);
    else if (k.kind == OUTCROPS)
        seedSlice = 34u + (uint)(k.octave - OUTCROP_OCTAVES.x);
    else
        seedSlice = k.octave <= -2 ? 6u + (uint)(k.octave - TUFT_OCTAVES.x) : 24u + (uint)(k.octave + 1);
    const uint seed = (seedSlice + 16u) * 8u + (uint)pl.x * 2u + (pl.y > 0 ? 1u : 0u);
    const uint3 h = Hash(uint3((uint)index.x, (uint)index.y, seed * 0x9E3779B9u));
    k.looks = Hash(h ^ 0x5BD1E995u);
    const float2 jitter = float2(h.xy >> 8) / 16777216.0;
    k.cellJitter = jitter;
    k.accept = float(h.z >> 8) / 16777216.0;
    k.size = k.d * exp2(float(k.looks.x >> 8) / 16777216.0);

    // From the camera's foot: the in-plane steps, then the step along the axis, solved without subtracting large
    // numbers. Doubles only for sums and products: no double division on the GPU.
    const double3 foot = Double3(footX, footY, footZ);
    const float dB = (float)(((double)index.x + (double)jitter.x) * (double)k.cell - Component(foot, k.b));
    const float dC = (float)(((double)index.y + (double)jitter.y) * (double)k.cell - Component(foot, k.c));
    const float footB = (float)Component(foot, k.b), footC = (float)Component(foot, k.c), footA = (float)Component(foot, k.axis);
    const float lift = -(2.0 * footB + dB) * dB - (2.0 * footC + dC) * dC; // X^2 - X0^2
    float dA = lift / (2.0 * footA);
    dA = lift / (2.0 * footA + dA);
    k.p = foot + (double3)(Axis(k.axis) * dA + Axis(k.b) * dB + Axis(k.c) * dC); // one term per component: exact
    k.up = (float3)(k.p * INV_R);
    const float upA = dot(k.up, Axis(k.axis));
    // Kept with the probability that gives the share it covers: a cell covers (cell / d)^2 d^2 / |up.a| of the ground, an
    // object 1.47 d^2 on average (its width log-uniform over the octave, its footprint 0.68 of the square of its width).
    k.chance = (k.cell / k.d) * (k.cell / k.d) / (1.47 * abs(upA));
    k.patches = 1.0;
    k.clumps = 1.0;
    k.stony = 0.0;
    return !(abs(upA) < abs(dot(k.up, Axis(k.b))) || abs(upA) < abs(dot(k.up, Axis(k.c))) || upA * pl.y <= 0.0);
}

// Noise-field half of MakeCandidate: run after geometric/frustum culling in CullMain.
// Ground near the sea, by the mesh: a stepped shore has its blocks everywhere, the rest of the land in patches.
static bool gNearSea = false;
static const float SHORE_BLOCK_PATCHES = 2.4;
bool MakeCandidateNoise(inout Candidate k)
{
    const bool census = (flags & 2u) != 0;
    if (k.kind == PLANTS) // the plants: their light pass bounds them by the climate, CullMain
        return true;
    const float3 q = (float3)(k.p - (double3)detailAnchor.xyz * (double)detailOrigin.w);
    if (k.kind == TUFTS)
    {
        const float3 tuftField = Fbm3(q, log2(64.0), log2(4.0), -16.0, 0.58, 73u);
        k.clumps = OBJECT_CLUMPS.z + (2.0 - 2.0 * OBJECT_CLUMPS.z) * smoothstep(OBJECT_CLUMPS.x, OBJECT_CLUMPS.y, tuftField.x);
        k.patches = tuftField.z; // carries patch warm/emerald micro-variation to Pass 2
        k.size *= lerp(0.80, TUFT_MAX_WIDTH_SCALE, smoothstep(-0.6, 0.6, tuftField.y));
        const float octaveWeight = k.octave == -1 ? 0.88 : 1.0;
        const float most = k.clumps * octaveWeight * 0.52;
        return census || k.accept < most * k.chance;
    }
    if (k.kind == DEADWOOD)
    {
#ifdef AIRLESS_SURFACE
        return false;
#else
        const float fieldD = Fbm1(q, log2(48.0), log2(6.0), -16.0, 0.58, 79u);
        k.patches = smoothstep(-0.10, 0.35, fieldD) * 2.2 + 0.25;
        k.clumps = 0.5 + 0.5 * fieldD;
        const float mostD = 0.022 * k.patches; // rejects >95% of open/forest cells before Pass 2
        return !census && k.accept < mostD * k.chance;
#endif
    }
    if (k.kind == OUTCROPS)
    {
#ifdef AIRLESS_SURFACE
        return false;
#else
        if (OUTCROP_STRENGTH <= 0.0 || census)
            return false;
        const float3 fieldO = Fbm3(q, log2(420.0), log2(36.0), -16.0, 0.58, 97u);
        // Tight geological clustering: leaves open snowfields & grassy hills serene while grouping dense rocky spurs & headlands.
        k.patches = smoothstep(0.02, 0.32, fieldO.x) * 2.4;
        k.clumps = 0.5 + 0.5 * fieldO.y;
        const float mostO = OUTCROP_STRENGTH * 0.40 * max(k.patches, 0.75);
        return k.accept < mostO * k.chance;
#endif
    }
    const float field = Fbm1(q, log2(64.0), log2(8.0), -16.0, 0.6, 71u);
    k.patches = smoothstep(OBJECT_PATCHES.x, OBJECT_PATCHES.y, field) / OBJECT_PATCHES.z;
    k.clumps = OBJECT_CLUMPS.z + (2.0 - 2.0 * OBJECT_CLUMPS.z) * smoothstep(OBJECT_CLUMPS.x, OBJECT_CLUMPS.y, field);
    // The most any ground gives this octave.
    const float most = k.patches * (GolombekShare(DEBRIS_ABUNDANCE.x, k.d) + GolombekShare(DEBRIS_ABUNDANCE.y, k.d)
                                    + GolombekShare(GRASS_ROCKS, k.d)) + k.clumps * PebbleShare(k.d);
#ifdef AIRLESS_SURFACE
    const float extraStones = WoodlandBoulderBound(k);
#else
    // Habitat boulders (cliff talus, coastal sea-boulders, alpine outcrops, riverbank cobbles) bypass regional stoniness.
    float extraStones = WoodlandBoulderBound(k)
                            + max(1.45 * k.patches, gNearSea ? 2.9 * max(k.patches, SHORE_BLOCK_PATCHES) : 0.0) * TalusBoulderShare(k.d)
                            + k.clumps * RiverCobbleShare(k.d);
    [branch] if (cityLandGrid.w > 1.5 && k.d < .125)
    {
        const float3 sea = FaceLocal((float3)(k.p - Double3(camX, camY, camZ)));
        const float4 site = CityGarden(sea);
        if (site.x < 1.4 && site.y > 0.) extraStones += VergePebbles(k);
    }
#endif
    if (!census && k.accept >= (most + extraStones) * k.chance)
        return false;
    // A stone, then, only where its region is stony, at the most its ground's drivers give (4: scree on a slope near
    // repose). Regions of 0.5 to 32 km, the same for every camera.
    k.stony = Fbm1(q, log2(32000.0), log2(500.0), -16.0, 0.5, 83u);
    return census || k.accept < (most * Stoniness(k.stony, 4.0) + extraStones) * k.chance;
}

bool MakeCandidate(uint slice, uint plane, int2 index, out Candidate k)
{
    if (!MakeCandidateGeom(slice, plane, index, k))
        return false;
    return MakeCandidateNoise(k);
}

// First pass, light: every cell of every slice's window, on each plane. The candidates that may be seen go to a list,
// for the second pass, where each thread gets one: the few that are seen, scattered among the many cells, would
// otherwise leave most of their waves' threads idle through the exact ground, ten times slower.
RWByteAddressBuffer candidateList : register(u2); // uint4 per candidate: slice and plane, its cell, the mesh's elevation
RWByteAddressBuffer dispatch : register(u3);      // the second pass's group count, 1, 1, then the candidates' count
#ifdef PLANET_STABLE_PLANTS
// The plants' variant (PlanetPlantCandidates.hlsl, PlanetPlantPlacement.hlsl): their tiles and plants, each in its own
// slot, compacted in order afterwards (PlanetPlantPlacement).
RWStructuredBuffer<uint4> stableTileRecords : register(u4);
RWStructuredBuffer<uint2> stableValues : register(u5);
RWStructuredBuffer<PlantScratchEntry> stablePlantScratch : register(u6);
RWStructuredBuffer<uint2> stableMasks : register(u7);
RWStructuredBuffer<uint4> tileCache : register(u8);     // persistent tile ground + habitat (128K * 8 slots * 14 uint4s)
RWStructuredBuffer<uint4> plantCache : register(u9);    // persistent plant/transport exact ground (256K * 8 slots * 2 uint4s)
globallycoherent RWByteAddressBuffer cacheFrames : register(u10); // per-slot last-used frame (0..TILE_SLOTS-1 tiles, TILE_SLOTS.. plants)
#include "PlantPlacement.hlsli"
#elif !defined(AIRLESS_SURFACE)
RWByteAddressBuffer meadowRoots : register(u4); // review-only tail of the object buffer
RWStructuredBuffer<uint4> objGroundRead : register(u8);   // tufts/deadwood exact ground + rejected flags (last frame)
RWStructuredBuffer<uint4> objGroundWrite : register(u9);  // this frame's table
RWByteAddressBuffer objGroundClaims : register(u10);
static const uint OBJ_GROUND_BUCKETS = 1u << 15; // 32768 buckets * 8 slots = 262144 slots (D3DApp::ObjGroundSlots)
static const uint OBJ_GROUND_SLOTS = 8u;

uint3 ObjGroundKey(uint slice, uint plane, int2 index)
{
    const int4 pl = planes[plane];
    return uint3((uint)index.x, (uint)index.y,
                 0x80000000u | (slice & 0x3Fu) | ((uint)pl.x << 6u) | (pl.y > 0 ? (1u << 8u) : 0u));
}

void ObjKeepGroundRaw(uint4 a, uint4 b)
{
    const uint bucket = Hash(a.xyz).x & (OBJ_GROUND_BUCKETS - 1u);
    [loop] for (uint s = 0u; s < OBJ_GROUND_SLOTS; ++s)
    {
        const uint slot = OBJ_GROUND_SLOTS * bucket + s;
        uint taken;
        objGroundClaims.InterlockedCompareExchange(4u * slot, 0u, 1u, taken);
        if (taken == 0u)
        {
            objGroundWrite[2u * slot] = a;
            objGroundWrite[2u * slot + 1u] = b;
            return;
        }
    }
}

void ObjKeepGround(uint3 key, float rawE0, float e1, float e2, float waterLevel,
                   float riverBank, float mobileBank, bool hasSlope, bool rejected)
{
    const uint packed = (f32tof16(max(riverBank, 0.0)) & 0x7FFFu)
                      | (hasSlope ? 0x8000u : 0u)
                      | ((f32tof16(mobileBank < 0.0 ? 2.0 - mobileBank : mobileBank) & 0x7FFFu) << 16u) // 2 and over: a shore's slope
                      | (rejected ? 0x80000000u : 0u);
    ObjKeepGroundRaw(uint4(key, asuint(rawE0)), uint4(asuint(e1), asuint(e2), asuint(waterLevel), packed));
}

bool ObjGroundKeepIfRejected(uint3 key)
{
    const uint bucket = Hash(key).x & (OBJ_GROUND_BUCKETS - 1u);
    [loop] for (uint s = 0u; s < OBJ_GROUND_SLOTS; ++s)
    {
        const uint slot = OBJ_GROUND_SLOTS * bucket + s;
        const uint4 a = objGroundRead[2u * slot];
        if (a.z == 0u)
            break;
        if (all(a.xyz == key))
        {
            const uint4 b = objGroundRead[2u * slot + 1u];
            if ((b.w & 0x80000000u) != 0u)
            {
                ObjKeepGroundRaw(a, b);
                return true;
            }
            return false;
        }
    }
    return false;
}

bool ObjGroundCached(uint3 key, out float rawE0, out float e1, out float e2, out float waterLevel,
                     out float riverBank, out float mobileBank, out bool hasSlope, out bool rejected)
{
    rawE0 = e1 = e2 = waterLevel = riverBank = mobileBank = 0.0;
    hasSlope = rejected = false;
    const uint bucket = Hash(key).x & (OBJ_GROUND_BUCKETS - 1u);
    [loop] for (uint s = 0u; s < OBJ_GROUND_SLOTS; ++s)
    {
        const uint slot = OBJ_GROUND_SLOTS * bucket + s;
        const uint4 a = objGroundRead[2u * slot];
        if (a.z == 0u)
            break;
        if (all(a.xyz == key))
        {
            const uint4 b = objGroundRead[2u * slot + 1u];
            rawE0 = asfloat(a.w);
            e1 = asfloat(b.x);
            e2 = asfloat(b.y);
            waterLevel = asfloat(b.z);
            riverBank = f16tof32(b.w & 0x7FFFu);
            hasSlope = (b.w & 0x8000u) != 0u;
            mobileBank = f16tof32((b.w >> 16u) & 0x7FFFu);
            mobileBank = mobileBank >= 2.0 ? 2.0 - mobileBank : mobileBank;
            rejected = (b.w & 0x80000000u) != 0u;
            return true;
        }
    }
    return false;
}

// Each draw instance owns its original 64 blades. Place sixteen four-blade groups independently on the
// actual terrain triangles. The lattice and jitter are planet-fixed even when the camera face changes.
uint WriteMeadowRoots(Candidate k, float3 pos, float3 upLocal, float elevation, uint slot)
{
    const float3 a = Axis(k.axis), b = Axis(k.b), c = Axis(k.c);
    const float3 radial = a / dot(k.up, a);
    const float3 stepB = k.cell * FaceLocal(b - radial * dot(k.up, b));
    const float3 stepC = k.cell * FaceLocal(c - radial * dot(k.up, c));
    uint supported = 0u;
    [loop] for (uint row = 0u; row < 4u; ++row)
    {
        uint4 offsets = 0u;
        [unroll] for (uint column = 0u; column < 4u; ++column)
        {
            const uint group = 4u * row + column;
            const uint3 h = Hash(k.looks ^ ((group + 1u) * 0x9e3779b9u));
            const float2 jitter = 0.06 + 0.88 * float2(h.xy >> 8) / 16777216.0;
            const float2 uv = (float2(column, row) + jitter) * 0.25;
            const float2 delta = 0.5 - k.cellJitter + 1.50 * (uv - 0.5);
            float3 offset = delta.x * stepB + delta.y * stepC;
            const float3 centred = pos + offset + float3(camPlane.xy, faceParams.y + faceParams.z);
            float height, horizon, water;
            float3 normal;
            if (MeshElevationAt(faceParams.y * centred.xy / centred.z, height, horizon, normal, water, true, true)
                && height > max(0.0, water) + 0.025 && dot(normal, upLocal) > 0.84)
            {
                offset += upLocal * (height - elevation);
                const float3 packed = offset / (4.0 * k.size);
                if (all(abs(packed) <= 1.0) && !CityOccupied(pos + offset))
                {
                    // Three signed components, following the face frame. Zero means keep the original blade bases.
                    const uint3 q = (uint3)(round(511.0 * packed) + 511.0);
                    offsets[column] = (1u << 30) | q.x | (q.y << 10) | (q.z << 20);
                    ++supported;
                }
            }
        }
        meadowRoots.Store4((slot * MEADOW_GROUPS + row * 4u) * 4u, offsets);
    }
    return supported;
}
#endif

#ifdef PLANET_STABLE_PLANTS
groupshared uint gPlantBlockVisible;
groupshared float3 gPlantWoodlandSweep;
groupshared float gPlantWoodlandPad;
#endif

[numthreads(8, 8, 1)]
void CullMain(uint3 id : SV_DispatchThreadID, uint3 groupId : SV_GroupID, uint threadInGroup : SV_GroupIndex)
{
    const uint sliceBaseId = sliceBase & 0xFFu;
    const uint plane = id.z % planeCount, slice = sliceBaseId + id.z / planeCount;
#ifdef PLANET_STABLE_PLANTS
    // All threads in this variant are plant tiles; larger octaves precede smaller ones within activeSlices.
    const uint activePlantSlices = 7u - (sliceBaseId - PLANT_SLICE);
    const uint tileIndex = ((((activePlantSlices - 1u) - id.z / planeCount) * planeCount + plane) * 512u + id.y) * 512u + id.x;
    stableValues[tileIndex] = uint2(0, 0);
    if (threadInGroup == 0u)
    {
        float3 blockSweep = 0.0;
        float blockPad = 0.0;
        gPlantBlockVisible = PlantBlockVisible(groupId.xy, slice, plane, blockSweep, blockPad);
        gPlantWoodlandSweep = blockSweep;
        gPlantWoodlandPad = blockPad;
    }
    GroupMemoryBarrierWithGroupSync();
    if (gPlantBlockVisible == 0u)
        return;
    CullPlantTile(id, slice, plane, gPlantWoodlandSweep, gPlantWoodlandPad);
    return;
#endif
    const uint kind = SliceClass(slice);
    const int window = Window(kind);
    const int cellsExp = (kind == STONES || kind == DEADWOOD) ? 2 : (kind == TUFTS || kind == OUTCROPS) ? 1 : -2;
    const int shift = SliceOctave(slice) + cellsExp - (OBJECT_OCTAVES.x + 2);
    const int2 index = (planes[plane].zw >> shift) + (int2)id.xy - window / 2;
    Candidate k;
    if (id.x >= (uint)window || id.y >= (uint)window || !MakeCandidateGeom(slice, plane, index, k))
        return;

    // Geometric/frustum/underwater cull BEFORE evaluating Fbm3/Fbm1 patch noise in MakeCandidateNoise!
    const float R = faceParams.y;
    const float3 sea = FaceLocal((float3)(k.p - Double3(camX, camY, camZ))), upFace = FaceLocal(k.up);
    const float3 centred = sea + float3(camPlane.xy, R + faceParams.z);
    const float2 xy = R * centred.xy / centred.z;
    const bool census = (flags & 2u) != 0;
    const float2 pix = k.kind == TUFTS ? TUFT_PIXELS : k.kind == OUTCROPS ? OUTCROP_PIXELS : OBJECT_PIXELS;
    const float2 cellLim = k.kind == TUFTS ? TUFT_CELLS : k.kind == OUTCROPS ? OUTCROP_CELLS : OBJECT_CELLS;
    const float maxSize = k.kind == TUFTS ? k.size * TUFT_MAX_WIDTH_SCALE : k.size;
    const float meshCellSize = MeshCell(xy);
    if (meshCellSize > cellLim.y * maxSize && !census) // the mesh cannot carry its foot
        return;
    const float minElevCull = k.kind == OUTCROPS ? -6.0 : TERRAIN_MIN_HEIGHT;
    float low = minElevCull, high = TERRAIN_MAX_HEIGHT, meshElevation, horizon, meshWater;
    float3 meshNormal;
    const bool onMesh = MeshElevationAt(xy, meshElevation, horizon, meshNormal, meshWater);
    if (onMesh)
    {
#if TERRAIN_FOLD_REVIEW && !defined(AIRLESS_SURFACE)
        const float margin = 1.0 + TERRAIN_FOLD_REACH + 0.05 * length(sea + upFace * meshElevation);
#else
        const float margin = 1.0 + 0.05 * length(sea + upFace * meshElevation);
#endif
        low = max(meshElevation - margin, minElevCull);
        high = meshElevation + margin;
        // Conservative Pass-1 water rejection: skip deeply submerged ocean/lake/river cells before expensive Pass-2 ExactElevation!
        if (!census && (meshElevation + margin <= minElevCull || (meshWater > 0.0 && meshElevation + margin < meshWater - 0.05)))
            return;
    }
    float reach = min(maxSize / (pix.x * pixelAngle), (window / 2 - 1) * k.cell);
    if (k.kind == TUFTS)
        reach = min(reach, 80.0);
    else if (k.kind == DEADWOOD)
        reach = min(reach, 95.0);
    const float along = clamp(-dot(sea, upFace), low, high);
    const float dist = length(sea + along * upFace);
    const float3 shadowSweep = k.kind == OUTCROPS && foliageShadowInfo.x > 0.5 && dist < 130.0
        ? -lightDir.xyz * min(2.0 * k.size / max(dot(upFace, lightDir.xyz), 0.18), 64.0)
        : ((k.kind == STONES && k.d >= 0.25) || (k.kind == DEADWOOD && k.d >= 0.5))
          && foliageShadowInfo.x > 0.5 && dist < 44.0
        ? -lightDir.xyz * min(1.8 * k.size / max(dot(upFace, lightDir.xyz), 0.18), 28.0) : 0.0;
    const float cullPad = k.kind == OUTCROPS ? 1.8 * k.size : 2.0 * k.d;
    if ((dist > reach || !MaybeVisible(sea + low * upFace, sea + (high + cullPad) * upFace, shadowSweep, cullPad))
        && !census && !((k.kind == STONES || k.kind == DEADWOOD || k.kind == OUTCROPS) && RoverBoulder(dist, k.size)))
        return;
    gNearSea = onMesh && meshElevation < 6.0;
    if (!MakeCandidateNoise(k))
        return;
    if (k.kind == TUFTS && !census)
    {
        const float exactReach = min(min(k.size / (pix.x * pixelAngle), (window / 2 - 1) * k.cell), 80.0);
        if (meshCellSize > cellLim.y * k.size || dist > exactReach)
            return;
    }
#if !defined(AIRLESS_SURFACE) && !defined(PLANET_STABLE_PLANTS)
    if (!census && ObjGroundKeepIfRejected(ObjGroundKey(slice, plane, index)))
        return;
#endif
    uint slot;
    dispatch.InterlockedAdd(12, 1u, slot);
    if (slot >= CANDIDATES)
        return;
    if (slot % 64 == 0)
        dispatch.InterlockedAdd(0, 1u);
    candidateList.Store4(16 * slot, uint4(slice * 4 + plane | f32tof16(horizon) << 16, (uint)index.x, (uint)index.y,
                                          asuint(onMesh ? meshElevation : -1.0)));
}

// Second pass, heavy: one candidate per thread, its exact ground, the materials there, its fade; kept or not.
ByteAddressBuffer candidates : register(t1);
ByteAddressBuffer candidateCount : register(t2);

#if defined(PLANET_STABLE_PLANTS) && !defined(PLANT_DEFER_EXACT_GROUND)
// PlanetPlantGround.hlsl: resolves tile, plant, and woodland-transport exact ground misses in full 64-lane waves.
[numthreads(64, 1, 1)]
void GroundMain(uint3 id : SV_DispatchThreadID, uint threadInGroup : SV_GroupIndex)
{
    LoadGradients(threadInGroup, 64); // before any return: every thread must reach the barrier
    if (id.x >= min(candidateCount.Load(12), PLANT_MISS_CAPACITY))
        return;
    PlantGroundJob(candidates.Load4(32u * id.x), candidates.Load4(32u * id.x + 16u));
}
#endif

[numthreads(64, 1, 1)]
void CSMain(uint3 id : SV_DispatchThreadID, uint threadInGroup : SV_GroupIndex)
{
    LoadGradients(threadInGroup, 64); // before any return: every thread must reach the barrier
#ifdef PLANET_STABLE_PLANTS
    if (id.x >= min(candidateCount.Load(12), PLANT_TILE_CAPACITY))
        return;
#else
    if (id.x >= min(candidateCount.Load(12), CANDIDATES))
        return;
#endif
    const uint4 record = candidates.Load4(16 * id.x);
#ifdef PLANET_STABLE_PLANTS
    const bool isPass2 = record.w != 0u;
    PlacePlantTile(record, isPass2 ? (record.w - 1u) : id.x, isPass2);
    return;
#endif
    const uint objSlice = (record.x & 0xFFFFu) / 4u, objPlane = record.x % 4u;
    const int2 objIndex = int2(record.yz);
    Candidate k;
    MakeCandidate(objSlice, objPlane, objIndex, k);
    const float meshElevation = asfloat(record.w);
    const float R = faceParams.y;
    const double3 cam = Double3(camX, camY, camZ);
    const bool census = (flags & 2u) != 0, stone = k.kind == STONES, deadwood = k.kind == DEADWOOD, outcrop = k.kind == OUTCROPS;

    // The exact ground at the candidate foot first: reject submerged, out-of-fade, off-screen or city-occupied
    // candidates before running the 2 slope and 4 stone-landform ExactElevation probes.
    counters.InterlockedAdd(COUNT_EVALUATED * 4, 1u);
    const float3 up = k.up, t1 = normalize(Axis(k.b) - up * dot(up, Axis(k.b))), t2 = cross(up, t1);
    const double3 u = k.p * INV_R;
    float rawE0, waterLevel, riverBank, mobileBank;
    float cachedE1 = 0.0, cachedE2 = 0.0;
    bool cachedGround = false, cachedHasSlope = false;
#ifndef AIRLESS_SURFACE
    float volcanic = 0.0;
#endif
#if !defined(AIRLESS_SURFACE) && !defined(PLANET_STABLE_PLANTS)
    const uint3 objKey = ObjGroundKey(objSlice, objPlane, objIndex);
    const bool useObjCache = !census && !stone && !outcrop;
    if (useObjCache)
    {
        bool cachedRejected = false;
        cachedGround = ObjGroundCached(objKey, rawE0, cachedE1, cachedE2, waterLevel, riverBank, mobileBank, cachedHasSlope, cachedRejected);
        if (cachedGround && cachedRejected)
        {
            ObjKeepGround(objKey, rawE0, cachedE1, cachedE2, waterLevel, riverBank, mobileBank, cachedHasSlope, true);
            return;
        }
    }
#endif
    if (!cachedGround)
    {
        rawE0 = ExactRawElevation(u);
        waterLevel = gWaterLevel;
        riverBank = gRiverBank;
        mobileBank = gBarMobility;
#ifndef AIRLESS_SURFACE
        volcanic = gVolcanic;
#endif
    }
    gShoreSteep = max(-mobileBank, 0.0);
    // A stepped shore's blocks also stand in the water, as deep as leaves their top dry.
    const float groundFloor = stone && gShoreSteep > 0.0 ? min(TERRAIN_MIN_HEIGHT, -0.4 * k.size) : TERRAIN_MIN_HEIGHT;
    const float e0 = outcrop ? rawE0 : max(rawE0, groundFloor);
    ObjectInstance r = (ObjectInstance)0; // the census's record: see tools/banc_objets.py
    r.pos.z = k.chance * 1.47 * k.d * k.d; // the cell's ground (m^2)
    r.size = k.size;
    r.burial = (float)objSlice; // the slice
    r.elevation = e0;
    r.axisY = up;
    if ((outcrop ? (e0 <= -4.2 || (waterLevel > 0.0 && e0 < waterLevel - 0.02))
                 : (e0 <= groundFloor || (e0 < waterLevel - 0.02 && (waterLevel > 0.0 || groundFloor == TERRAIN_MIN_HEIGHT))))) // dry floodplains at the drainage stage remain land
    {
        if (census)
            instances[id.x] = r;
#if !defined(AIRLESS_SURFACE) && !defined(PLANET_STABLE_PLANTS)
        else
            ObjKeepGround(objKey, rawE0, 0.0, 0.0, waterLevel, riverBank, mobileBank, false, true);
#endif
        return;
    }

    // Its foot, and the camera's say: how far, how large on screen, whether the mesh carries it, whether in view.
    const double3 footPoint = k.p + (double3)(up * e0);
    float3 pos = FaceLocal((float3)(footPoint - cam));
    float placedE0 = e0;
    const float3 upLocal = FaceLocal(up);
#if TERRAIN_FOLD_REVIEW && !defined(AIRLESS_SURFACE)
    float foldWeight = 0.0;
    float3 foldedNormal = upLocal;
    const float3 foldDelta = FoldDeltaAt(u, upLocal, e0, pos, foldWeight, foldedNormal);
    if (foldWeight > 0.0)
    {
        pos += foldDelta;
        placedE0 = e0 + dot(foldDelta, upLocal);
    }
#endif
    const float dist = length(pos);
    const float span = k.size / (dist * pixelAngle);
    const float3 centred = pos + float3(camPlane.xy, R + faceParams.z);
    const float cells = MeshCell(R * centred.xy / centred.z) / k.size;
    const float2 pix = outcrop ? OUTCROP_PIXELS : (stone || deadwood) ? OBJECT_PIXELS : TUFT_PIXELS;
    const float2 cellLim = outcrop ? OUTCROP_CELLS : (stone || deadwood) ? OBJECT_CELLS : TUFT_CELLS;
    float fade = census ? 1.0
               : flags & 1u ? step(lerp(pix.x, pix.y, 0.5), span) * step(cells, lerp(cellLim.x, cellLim.y, 0.5))
                            : smoothstep(pix.x, pix.y, span) * smoothstep(cellLim.y, cellLim.x, cells);
    if (!stone && !deadwood && !outcrop && !census)
    {
        const float safeR = min((WINDOW * 0.5 - 2.5) * k.cell, 84.0);
        fade *= 1.0 - smoothstep(0.36 * safeR, safeR, dist);
    }
    else if (deadwood && !census)
    {
        const float safeR = min((Window(DEADWOOD) * 0.5 - 2.5) * k.cell, 95.0);
        fade *= 1.0 - smoothstep(0.62 * safeR, safeR, dist);
    }
    else if (outcrop && !census)
    {
        const float safeR = (Window(OUTCROPS) * 0.5 - 2.5) * k.cell;
        fade *= 1.0 - smoothstep(0.55 * safeR, safeR, dist);
    }
    const float3 shadowSweep = outcrop && foliageShadowInfo.x > 0.5 && dist < 130.0
        ? -lightDir.xyz * min(2.0 * k.size / max(dot(upLocal, lightDir.xyz), 0.18), 64.0)
        : ((stone && k.d >= 0.25) || (deadwood && k.d >= 0.5)) && foliageShadowInfo.x > 0.5 && dist < 44.0
        ? -lightDir.xyz * min(1.8 * k.size / max(dot(upLocal, lightDir.xyz), 0.18), 28.0) : 0.0;
    const float visRadius = outcrop ? 1.8 * k.size : k.size;
    if ((fade <= 0.0 || (!MaybeVisible(pos, pos, shadowSweep, visRadius)
                         && !((stone || deadwood || outcrop) && RoverBoulder(dist, k.size)))) && !census)
    {
#if !defined(AIRLESS_SURFACE) && !defined(PLANET_STABLE_PLANTS)
        if (useObjCache)
            ObjKeepGround(objKey, rawE0, cachedE1, cachedE2, waterLevel, riverBank, mobileBank, cachedHasSlope, false);
#endif
        return;
    }
    // Keep roots and horizontal spreads off steps, paving and the structure
    // itself. Only very small stones may reach the gravel at the curb.
    const float4 gardenSite = CityGarden(pos);
    const bool reserved = cityLandGrid.w > 1.5
        ? gardenSite.x < min(21., .32 + (stone ? .65 : .78) * k.size)
        : CityLegacyOccupied(pos);
    if (!census && reserved)
    {
#if !defined(AIRLESS_SURFACE) && !defined(PLANET_STABLE_PLANTS)
        ObjKeepGround(objKey, rawE0, cachedE1, cachedE2, waterLevel, riverBank, mobileBank, cachedHasSlope, true);
#endif
        return;
    }

    // Unified probe loop: 2 slope probes (+ 4 landform probes for stones/outcrops) share ONE inlined ExactRawElevation!
    const float probeDist = outcrop ? max(OBJECT_LANDFORM, 0.75 * k.size) : OBJECT_LANDFORM;
    const uint probeTotal = (stone || outcrop) ? 6u : 2u;
    float2 adjacent = float2(cachedE1, cachedE2);
    float4 heights = 0.0;
    float3 normal = up, normalLocal = upLocal, coverNormalLocal = upLocal;
    float2 gradient = 0.0;
    float steepness = 0.0;
    float3 towards = t1, across = t2;
    if (cachedHasSlope)
    {
        const float e1 = adjacent.x, e2 = adjacent.y;
        normal = normalize(cross(t1 * (1.0 + e1 / R) + up * (e1 - e0), t2 * (1.0 + e2 / R) + up * (e2 - e0)));
        gradient = float2(e1 - e0, e2 - e0);
        steepness = length(gradient);
        normalLocal = FaceLocal(normal);
        coverNormalLocal = normalLocal;
#if TERRAIN_FOLD_REVIEW && !defined(AIRLESS_SURFACE)
        if (foldWeight > 0.0)
        {
            const float3 blended = lerp(normalLocal, foldedNormal, foldWeight);
            if (dot(blended, blended) > 1e-12)
                normalLocal = normalize(blended);
            const float foldedUp = dot(normalLocal, upLocal);
            if (!census && foldedUp < (stone ? 0.35 : 0.50))
                return;
            if (foldedUp < dot(coverNormalLocal, upLocal))
                coverNormalLocal = normalLocal;
            steepness = max(steepness, SlopeOf(foldedUp));
        }
#endif
        towards = steepness > 1e-4 ? (gradient.x * t1 + gradient.y * t2) / steepness : t1;
        across = cross(up, towards);
    }
    else
    {
        [loop] for (uint p = 0u; p < probeTotal; ++p)
        {
            double3 probeOffset;
            if (p < 2u)
                probeOffset = (double3)(p == 0u ? t1 : t2) * INV_R;
            else
            {
                const uint lp = p - 2u;
                const float3 direction = lp < 2u ? towards : across;
                const double reach = ((lp & 1u) ? -probeDist : probeDist) * INV_R;
                probeOffset = (double3)direction * reach;
            }
            const float hRaw = ExactRawElevation(u + probeOffset);
            const float hVal = outcrop || groundFloor < TERRAIN_MIN_HEIGHT ? hRaw : max(hRaw, TERRAIN_MIN_HEIGHT);
            if (p < 2u)
            {
                adjacent[p] = hVal;
                if (p == 1u)
                {
                    const float e1 = adjacent.x, e2 = adjacent.y;
                    normal = normalize(cross(t1 * (1.0 + e1 / R) + up * (e1 - e0), t2 * (1.0 + e2 / R) + up * (e2 - e0)));
                    gradient = float2(e1 - e0, e2 - e0); // m per m
                    steepness = length(gradient);
                    normalLocal = FaceLocal(normal);
                    coverNormalLocal = normalLocal;
#if TERRAIN_FOLD_REVIEW && !defined(AIRLESS_SURFACE)
                    if (foldWeight > 0.0)
                    {
                        const float3 blended = lerp(normalLocal, foldedNormal, foldWeight);
                        if (dot(blended, blended) > 1e-12)
                            normalLocal = normalize(blended);
                        const float foldedUp = dot(normalLocal, upLocal);
                        // Reject tufts, deadwood and stones on overhang ceilings or steep undercut faces.
                        if (!census && foldedUp < (stone ? 0.35 : 0.50))
                            return;
                        if (foldedUp < dot(coverNormalLocal, upLocal))
                            coverNormalLocal = normalLocal;
                        steepness = max(steepness, SlopeOf(foldedUp));
                    }
#endif
                    towards = steepness > 1e-4 ? (gradient.x * t1 + gradient.y * t2) / steepness : t1;
                    across = cross(up, towards);
                }
            }
            else
                heights[p - 2u] = hVal;
        }
    }
    float uphill = 0.0, curvature = 0.0, maxNearElev = e0, minNearElev = e0;
    if (stone || outcrop)
    {
        uphill = (heights.x - e0) / probeDist;
        curvature = (dot(heights, 1.0) - 4.0 * e0) / (probeDist * probeDist);
        maxNearElev = max(max(heights.x, heights.y), max(heights.z, heights.w));
        minNearElev = min(min(heights.x, heights.y), min(heights.z, heights.w));
    }
    r.pos.xy = float2(steepness, uphill);

    // The ground's materials at its place, filtered to its cell: mean albedos without expensive triplanar fetches.
    const float3 q = (float3)(footPoint - (double3)detailAnchor.xyz * (double)detailOrigin.w);
    const float3 north = float3(faceX.y, faceY.y, faceZ.y);
    const float sinLat = dot(upLocal, north);
    const float3 tangentNorth = north - sinLat * upLocal;
    const float3 poleward = (sinLat < 0.0 ? -1.0 : 1.0) * tangentNorth * rsqrt(max(dot(tangentNorth, tangentNorth), 1e-12));
    uint variantBits = k.looks.z & 7u;
    bool isStump = false;
#ifdef AIRLESS_SURFACE
    // Impact ejecta and regolith support the same deterministic size populations as terrestrial debris.
    const float repose=1-smoothstep(.45,.85,steepness);
    // Airless regolith has impact debris even where terrestrial soil would not be stony.
    const float presence=.35+.65*smoothstep(-.3,.3,k.stony+steepness);
    const float scree=saturate(.2+uphill),sand=1-scree,soil=0,grass=0;
    float share=presence*repose*(k.patches*GolombekShare(DEBRIS_ABUNDANCE.x*scree+DEBRIS_ABUNDANCE.y*.25,k.d)+k.clumps*PebbleShare(k.d));
    [branch] if(!census && cityLandGrid.w>.5 && k.accept<share*k.chance)
        share*=AirlessStoneShare(pos,q,k.size);
#else
    gHeightBlend = 0.0;
    gMaterialTextures = 0.0;
    gBedLens = 0.0;
    gCellSize = k.cell;
    // Pass 0.0 for strataShift (gMaterialTextures == 0.0 skips rock strata completely -> saves 88 dead 3D hashes/candidate!).
    const Materials m = GroundMaterials(q, placedE0, upLocal, coverNormalLocal, coverNormalLocal, sinLat, poleward, log2(k.cell),
                                        t1 * k.cell, t2 * k.cell, 0.0, 0.0, 0.0);
    // The ground's shares as the pixels layer them (PixelShader.hlsl, GroundAt): soils, scree, rock, the beach's sand, snow.
    const float loose = (1.0 - m.snow) * (1.0 - m.beach) * (1.0 - m.rock), soils = loose * (1.0 - m.screeWeight);
    // Under the trees' crowns, the floor supports woodland ferns/sedges and deadwood rather than open-meadow grass.
    Vegetation v = VegetationAt(m.temperature, m.humidity, m.coldSigma, m.amplitude, Exposure(up, e0));
    v.able = PlantGround(m);
    if (soils > 0.0)
        WoodsAt(q, log2(k.cell), v);
    GardenCover(gardenSite, v);
    const float treeCover = TreesHere(v);
    const float scree = loose * m.screeWeight, grass = soils * m.grassAmount * (1.0 - treeCover);
    const float sand = soils * m.sandAmount + (1.0 - m.snow) * m.beach, soil = soils * m.soilAmount, bare = sand + soil;
    const float wet=MossClimate(v.aridity,v.season)*(1.0-max(m.snow,m.beach));
    float share, presence = 1.0;
    float tuftHabitatWeight = 0.0; // 0: meadow, 1: woodland fern, 2: riverbank reed, 3: boreal understory
    bool isDriftwood = false;
    if (stone)
    {
        // Classic Golombek debris + pebbles in stony regions, plus 5 natural boulder habitats:
        // cliff-foot talus (bypassing the 33-deg small-pebble repose drop), coastal sea-boulders,
        // alpine snow-emergent outcrops, riverbank cobbles/boulders, and mossy woodland boulders.
        const float2 easing = tan(radians(OBJECT_GATHER));
        const float foot = loose * (1.0 - smoothstep(easing.x, easing.y, steepness)) * smoothstep(0.7, 1.0, uphill);
        const float crest = smoothstep(OBJECT_CREST.x, OBJECT_CREST.y, -curvature);
        const float repose = radians(OBJECT_REPOSE.x - OBJECT_REPOSE.y * min(k.octave - OBJECT_OCTAVES.x, 5));
        const float rest = 1.0 - smoothstep(tan(repose - radians(OBJECT_REPOSE.z)), tan(repose), steepness);
        const float boulderRest = 1.0 - smoothstep(0.62, 1.15, steepness);
        presence = Stoniness(k.stony, max(3.0 * scree + bare * (1.0 - saturate(m.humidity)), 2.5 * riverBank * loose) + steepness);
        const float screePart = presence * rest * k.patches * lerp(1.0, OBJECT_CREST.z, crest)
            * (GolombekShare(DEBRIS_ABUNDANCE.x * scree, k.d) + GolombekShare(DEBRIS_ABUNDANCE.y * foot, k.d));
        const float grassPart = presence * rest * k.patches * GolombekShare(GRASS_ROCKS * grass, k.d);
        const float pebblePart = presence * rest * k.clumps * PebbleShare(k.d) * max(bare, 0.6 * riverBank * loose);

        const float talusMask = (1.0 - 0.7 * m.snow) * (1.0 - smoothstep(0.60, 1.05, steepness))
            * smoothstep(0.38, 0.88, uphill) * lerp(1.0, OBJECT_CREST.z, crest);
        const float talusPart = k.patches * TalusBoulderShare(k.d) * talusMask * 1.15;

        const float coastalMask = (1.0 - m.snow) * smoothstep(14.0, 0.5, e0) * max(m.rock, smoothstep(0.28, 0.65, uphill));
        const float stepped = smoothstep(SHORE_STEP_SLOPE.x, SHORE_STEP_SLOPE.y, max(-mobileBank, 0.0)) * smoothstep(5.0, 1.0, e0);
        const float coastalPart = max(k.patches, SHORE_BLOCK_PATCHES * stepped) * TalusBoulderShare(k.d) * coastalMask * lerp(boulderRest, 1.0, stepped * smoothstep(2.0, 1.0, k.size)) * 1.10 // wedged in the step's broken foot
            // Blocks fallen from the shore's step gather at its foot.
            * (1.0 + 1.6 * stepped);

        const float alpineMask = smoothstep(0.30, 0.75, m.rock) * smoothstep(1200.0, 2600.0, e0) * (1.0 - 0.65 * m.snow);
        const float alpinePart = k.patches * TalusBoulderShare(k.d) * alpineMask * boulderRest * 0.95;

        const float riverCobbleMask = riverBank * (1.0 - m.snow) * (1.0 - smoothstep(0.42, 0.82, steepness));
        const float riverCobblePart = (k.clumps * RiverCobbleShare(k.d) + k.patches * TalusBoulderShare(k.d) * 0.45) * riverCobbleMask;

        const float woodlandPart = WoodlandBoulderBound(k) * rest * soils * wet * MossShelter(GroundLightCover(v));

        share = screePart + grassPart + pebblePart + talusPart + coastalPart + alpinePart + riverCobblePart + woodlandPart;
        share = share * (1. - gardenSite.y) + VergePebbles(k) * GardenGravel(gardenSite) * loose * rest;
        // Variants 0..3: weathered/rounded (coastal, river, woodland, meadow); 4..7: angular/fractured (talus, alpine, scree).
        const bool angular = (talusPart + alpinePart + screePart) > (coastalPart + riverCobblePart + woodlandPart + grassPart);
        variantBits = (angular ? 4u : 0u) + (k.looks.z & 3u);
    }
    else if (deadwood)
    {
        // Forest floor deadwood: fallen mossy nurse logs (0..2), decaying hollow stumps (3..4), branches & driftwood (5..7).
        const float forestMask = soils * smoothstep(0.22, 0.68, treeCover) * (1.0 - smoothstep(0.42, 0.82, steepness)) * (1.0 - m.snow);
        const float driftMask = (1.0 - m.snow) * (1.0 - m.rock) * max(riverBank * 0.85, m.shoreBands.y * 0.95)
                              * (1.0 - smoothstep(0.22, 0.52, steepness));
        const float forestShare = forestMask * (k.octave < 0 ? 0.015 : k.octave == 0 ? 0.014 : 0.010);
        const float driftShare = (k.octave <= 0 ? 0.012 : 0.005) * driftMask;
        share = k.patches * min(forestShare + driftShare, 0.022);
        isDriftwood = driftShare > forestShare;
        if (isDriftwood || k.octave < 0)
        {
            variantBits = 5u + (k.looks.z % 3u); // fallen branches & coastal/river driftwood
        }
        else if ((k.looks.z & 7u) < 2u && k.octave == 0)
        {
            variantBits = 3u + ((k.looks.z >> 3u) & 1u); // decaying hollow stumps
            isStump = true;
        }
        else
        {
            variantBits = k.looks.z % 3u; // mossy fallen nurse logs
        }
    }
    else if (outcrop)
    {
        // Four planet-fixed 3D geological rock formation habitats (Stage C v6 — Surface Nets monoliths):
        //   0..3 : Sweeping coastal headland buttresses & stepped cliff spurs (grounded coastal massifs)
        //   4..7 : Grounded stepped cliff pilasters & canyon escarpment buttresses (tapered upward, zero diving boards)
        //   8..11: Monumental alpine granite buttresses & sweeping mountain ridge ribs (steep bare mountain rock faces)
        //  12..15: Natural coastal sea stacks & wave-washed reef islets (subtle waterline notch)
        float3 geoO = Geology(q, max(k.cell, 1.0));
        geoO.x = lerp(geoO.x, -0.6, volcanic);
        const float wallRelief = max(maxNearElev - minNearElev, e0 < 60.0 ? max(e0, 0.0) : 0.0);
        const float wallFit = smoothstep(0.35 * k.size, 0.85 * k.size, max(wallRelief, steepness * k.size * 1.15));
        const float coastFace = smoothstep(85.0, 16.0, e0) * smoothstep(14.0, -0.5, minNearElev);
        const float convexNose = smoothstep(0.0025, 0.014, -curvature);
        // Coherent regional massif clustering: generous rhythmic headlands on sea cliffs, sharper striated rock bands
        // on inland mountains so 2-4 ribs interlock into continuous geological spines while open flanks stay clean.
        const float3 massifRaw = Fbm3(q, log2(240.0), log2(30.0), 0.0, 0.58, 0x67A9u);
        const float massifField = smoothstep(-0.18, 0.24, massifRaw.x);
        const float coastCluster = lerp(0.55, 1.75, massifField) * max(k.patches, 0.72);
        const float strataBand = smoothstep(-0.12, 0.42, sin(e0 * 0.075 + 2.2 * massifRaw.y + 1.4 * massifRaw.z));
        const float mtnBand = smoothstep(0.18, 0.58, massifField * (0.55 + 0.65 * strataBand) + 0.35 * convexNose);
        const float mtnCluster = lerp(0.0, 2.10, mtnBand) * max(k.patches, 0.72);
        // Strict snow & soil/scree exclusion: NEVER poke brown outcrops through snowy rims or gentle scree slopes!
        const float snowFree = 1.0 - smoothstep(0.04, 0.16, m.snow);
        const float bareRock = m.rock * snowFree;

        // Family 3: Natural faceted pyramidal sea stacks & coastal reef islets off rocky cliffs.
        float stackShare = 0.0;
        if (e0 > -3.8 && e0 < 1.0 && waterLevel <= 0.0 && m.beach < 0.22)
        {
            const float cliffBeside = smoothstep(6.0, 18.0, maxNearElev);
            const float stackSizeFit = (k.octave >= 3 && k.octave <= 4 ? 1.0 : k.octave == 2 ? 0.30 : 0.0)
                                     * (1.0 - smoothstep(0.56 * maxNearElev, 0.86 * maxNearElev, k.size));
            const float stackCluster = smoothstep(0.32, 0.72, k.clumps);
            stackShare = OUTCROP_STRENGTH * 0.16 * coastCluster * stackCluster * cliffBeside * stackSizeFit;
        }

        // Family 0: Heroic flared coastal headland buttresses clothing steep snow-free sea-cliff faces (octaves 3..4).
        const float buttressGate = (e0 >= 0.8 && m.beach < 0.28 && riverBank < 0.30) ? 1.0 : 0.0;
        const float buttressScale = k.octave == 4 ? 1.48 : k.octave == 3 ? 1.25 : 0.08;
        const float buttressShare = buttressGate * OUTCROP_STRENGTH * 0.92 * coastCluster * buttressScale
                                  * smoothstep(0.46, 0.80, steepness) * coastFace * wallFit * snowFree;

        // Family 1: Wide stepped tabular escarpment ribs & basalt pilasters — on genuinely steep bare bedrock faces
        // (>= 39 deg, bare rock m.rock > 0.64, snow-free), forming coherent rock bands along coastal & mountain walls.
        const float ledgeGate = (e0 >= 3.0 && riverBank < 0.25) ? 1.0 : 0.0;
        const float stratAffinity = max(smoothstep(0.0, 0.35, geoO.x), max(smoothstep(-0.05, -0.38, geoO.x), volcanic));
        const float ledgeScale = k.octave == 4 ? 1.38 : k.octave == 3 ? 1.24 : (coastFace > 0.45 ? 0.08 : 0.0);
        const float wallMask = smoothstep(0.80, 1.16, steepness) * smoothstep(0.64, 0.88, bareRock) * wallFit;
        const float ledgeCluster = lerp(mtnCluster, coastCluster, coastFace);
        const float ledgeShare = ledgeGate * OUTCROP_STRENGTH * 0.68 * ledgeCluster * ledgeScale * wallMask * lerp(0.50, 1.25, stratAffinity);

        // Family 2: Monumental slope-hugging alpine granite ribs & mountain ridge spurs — interlocking in coherent
        // striated mountain rock bands & arêtes (steepness >= 39 deg, true bare rock m.rock >= 0.68, octaves 3..4).
        const float cragGate = (e0 >= 5.0 && m.beach < 0.10 && riverBank < 0.20) ? 1.0 : 0.0;
        const float slopeBand = smoothstep(0.80, 1.14, steepness) * (1.0 - smoothstep(1.65, 2.25, steepness));
        const float rockExposure = smoothstep(0.68, 0.90, bareRock);
        const float cragSizeFit = (k.octave == 4 ? 1.40 : k.octave == 3 ? 1.20 : 0.0);
        const float cragShare = cragGate * OUTCROP_STRENGTH * 0.72 * mtnCluster * slopeBand * rockExposure * snowFree
                              * lerp(0.45, 1.75, convexNose) * wallFit * cragSizeFit;

        share = min(stackShare + buttressShare + ledgeShare + cragShare, OUTCROP_STRENGTH * 0.88 * max(coastCluster, mtnCluster));
        if (stackShare > 0.0 && e0 < 1.0)
            variantBits = 12u + (k.looks.z & 3u);
        else if (buttressShare >= ledgeShare && buttressShare >= cragShare)
            variantBits = (ledgeShare > 0.45 * buttressShare && ((k.looks.z >> 2u) & 3u) == 0u)
                        ? (4u + (k.looks.z & 3u)) : (k.looks.z & 3u);
        else if (ledgeShare >= cragShare)
            variantBits = 4u + (k.looks.z & 3u);
        else
            variantBits = 8u + (k.looks.z & 3u);
    }
    else
    {
        // 6 rich botanical tuft habitats across 16 variants:
        // 0..3 interlocking meadow swards, 4..5 riverbank reeds, 6..7 alpine/dry tussock,
        // 8..11 lush woodland ferns & sedge, 12..13 wildflower-flecked warm clearings, 14..15 boreal mossy floor cover.
        const float octaveWeight = k.octave == -1 ? 0.92 : 1.0;
        const float fernCluster = pow(saturate(0.32 + 0.68 * k.clumps * 0.72), 1.15);
        float bareTufts;
        const float4 habitatShares=TuftHabitatShares(m,treeCover,steepness,riverBank,fernCluster,bareTufts);
        const float openGrass=habitatShares.x, bankCover=habitatShares.y, alpineTussock=habitatShares.z, forestUnder=habitatShares.w;
        // Lush humid swards weave into continuous carpets (gentle clumps floor) while dry steppe/alpine stays naturally clumped.
        const float lushFloor = smoothstep(0.28, 0.62, m.humidity) * smoothstep(0.15, 0.55, m.grassAmount);
        const float tuftClump = lerp(k.clumps, lerp(0.72, 1.32, saturate(0.5 * k.clumps)), lushFloor);
        share = tuftClump * octaveWeight * min(openGrass + forestUnder + alpineTussock + bankCover + bareTufts, 0.72);
        if (forestUnder > max(openGrass, max(bankCover, alpineTussock)))
        {
            const bool borealFloor = v.conifer > 0.55 && ((k.looks.z & 3u) < 2u);
            variantBits = borealFloor ? (14u + (k.looks.z & 1u)) : (8u + (k.looks.z & 3u));
            tuftHabitatWeight = borealFloor ? 3.0 : 1.0;
        }
        else if (bankCover > max(openGrass, alpineTussock))
        {
            variantBits = 4u + (k.looks.z & 1u);
            tuftHabitatWeight = 2.0;
        }
        else if (alpineTussock + bareTufts > openGrass || m.humidity < 0.28)
        {
            variantBits = 6u + (k.looks.z & 1u);
        }
        else
        {
            const bool flowers = m.temperature > 6.0 && m.humidity > 0.35 && ((k.looks.z & 7u) == 0u);
            variantBits = flowers ? (12u + ((k.looks.z >> 3u) & 1u)) : (k.looks.z & 3u);
        }
        // Managed verges use the meadow's actual leaf batches. Keep wildflower
        // and understorey diversity in the pockets among the mown areas.
        const float mown = GardenCut(gardenSite);
        const float turf = .42 * k.clumps * octaveWeight * soils * smoothstep(.47, 1.15, gardenSite.x)
            * (1. - smoothstep(.33, .64, steepness));
        share = lerp(share, turf, mown);
        if (mown > .5)
        {
            variantBits = k.looks.z & 3u;
            tuftHabitatWeight = 0.;
        }
        const ShoreHabitat shore = ShoreAt(m, rawE0, steepness, mobileBank, up);
        share *= ShoreTuftShare(shore, k.patches);
        // Salt and waves keep the plants off a stepped shore's foreshore.
        share *= 1.0 - smoothstep(SHORE_STEP_SLOPE.x, SHORE_STEP_SLOPE.y, -mobileBank) * (1.0 - smoothstep(1.5, 4.0, rawE0));
        [branch] if (share > 0.0 && (census || k.accept < share * k.chance))
        {
            if (OnActiveBeachScarp(m, rawE0, waterLevel, u, t1, t2))
                share = 0.0;
        }
        if (shore.dune > 0.45 || shore.active > 0.0)
        {
            variantBits = 6u + (k.looks.z & 1u);
            tuftHabitatWeight = 0.0;
        }
    }
    if (deadwood || outcrop) share *= 1. - gardenSite.y;
#endif
    const float chance = share * k.chance;
    if (census)
    {
        r.axisX = float3(scree, sand, soil);
        r.albedo = float3(grass, k.accept < chance ? chance : -chance, curvature); // kept: its chance, else less it
        r.seed = f32tof16(stone ? k.patches : k.clumps) | f32tof16(presence) << 16;
        instances[id.x] = r;
        return;
    }
    if (k.accept >= chance)
    {
#if !defined(AIRLESS_SURFACE) && !defined(PLANET_STABLE_PLANTS)
        ObjKeepGround(objKey, rawE0, adjacent.x, adjacent.y, waterLevel, riverBank, mobileBank, useObjCache, true);
#endif
        return;
    }
#if !defined(AIRLESS_SURFACE) && !defined(PLANET_STABLE_PLANTS)
    if (useObjCache)
        ObjKeepGround(objKey, rawE0, adjacent.x, adjacent.y, waterLevel, riverBank, mobileBank, true, false);
#endif

    // Its frame: logs rest tangent to slope, outcrops align with cliff contour/strike, stumps and stacks upright.
    float3 axisY = normalize(lerp(upLocal, normalLocal,
                                  stone ? 0.85 : deadwood ? (isStump ? 0.25 : 0.92) : 0.35));
    const float turn = 6.2831853 * float(k.looks.y >> 8) / 16777216.0;
    const float3 side = normalize(cross(axisY, abs(axisY.z) < 0.9 ? float3(0.0, 0.0, 1.0) : float3(1.0, 0.0, 0.0)));
    float3 axisX = cos(turn) * side + sin(turn) * cross(axisY, side);
#ifndef AIRLESS_SURFACE
    if (deadwood && !isStump && steepness > 0.16)
    {
        // Bias fallen logs partly across slope contours so they cradle naturally against hillsides.
        const float3 contour = normalize(cross(upLocal, normalLocal) + 1e-5 * side);
        axisX = normalize(lerp(axisX, (dot(axisX, contour) >= 0.0 ? contour : -contour), smoothstep(0.16, 0.55, steepness) * 0.55));
        axisX = normalize(axisX - dot(axisX, axisY) * axisY);
    }
    else if (outcrop)
    {
        const uint oFamily = variantBits / 4u;
        const float3 downhillPlanet = steepness > 1e-4 ? -(gradient.x * t1 + gradient.y * t2) / steepness : t1;
        const float3 downhillRaw = FaceLocal(downhillPlanet);
        // Coherent regional geological strike & dip field so neighbouring formations align as ONE fractured massif.
        const float3 strikeNoise = Fbm3(q, log2(600.0), log2(75.0), 0.0, 0.55, 0x67B3u);
        if (oFamily == 3u)
        {
            // Sea stack: broad monumental monolith aligned softly with regional tectonic strike.
            const float lean = 0.05 * strikeNoise.y + 0.03 * (float((k.looks.y >> 2u) & 63u) / 31.5 - 1.0);
            axisY = normalize(upLocal + lean * axisX);
            axisX = normalize(axisX - dot(axisX, axisY) * axisY);
        }
        else
        {
            // Match formation spine to host wall: vertical on sea cliffs, slope-hugging on mountain flanks!
            const float isCoastWall = smoothstep(85.0, 16.0, e0) * smoothstep(14.0, -0.5, minNearElev);
            const float tiltW = oFamily == 0u ? 0.16 : oFamily == 1u ? lerp(0.46, 0.16, isCoastWall) : 0.62;
            axisY = normalize(lerp(upLocal, normalLocal, tiltW));
            float3 outDir = downhillRaw - dot(downhillRaw, axisY) * axisY;
            const float outLen2 = dot(outDir, outDir);
            outDir = outLen2 > 1e-8 ? outDir * rsqrt(outLen2) : side;
            const float3 alongDir = normalize(cross(axisY, outDir));
            const float strikeYaw = 0.30 * strikeNoise.x;
            const float localJitter = (oFamily == 2u ? 0.22 : 0.15) * (float(k.looks.y >> 8) / 8388608.0 - 1.0);
            const float yaw = strikeYaw + localJitter;
            const float3 zDir = normalize(cos(yaw) * outDir + sin(yaw) * alongDir);
            axisX = normalize(cross(axisY, zDir));
            // Wall-anchored flared prisms (z in [-0.46, +0.24]): modest 0.04..0.05 embed leaves ~0.19..0.21*size of crisp
            // angular geological relief while ~0.50*size anchors deeply inside bedrock with zero mushroom pinch.
            const float embed = oFamily == 0u ? 0.04 : 0.05;
            pos -= outDir * (embed * k.size);
            if (oFamily == 0u || oFamily == 1u)
            {
                const float uphillHeadroom = max(maxNearElev - e0, 0.0);
                const float rimDrop = max(0.0, 0.16 * k.size - uphillHeadroom);
                pos -= upLocal * rimDrop;
                placedE0 -= rimDrop;
            }
        }
    }
#endif
    float3 albedo;
    float burial;
#ifdef AIRLESS_SURFACE
    burial=max(AIRLESS_ROCK_BURIAL,OBJECT_BURIAL.z/(.6*k.size));
    albedo=AirlessAlbedo(u,faceParams.y,uint(nadir.w))*(celestialSurface[erosionMode.w-1].rgb/.145)*(1+.15*LatticeRandom(k.looks).z);
#else
    ApplyTropicalTreeLight(TropicalFormationClimate(m,v),v);
    if (stone)
    {
        // Partly buried in soft ground, deeply wedged on slopes for boulders > 0.4 m so cliff talus sits naturally.
        burial = max(lerp(OBJECT_BURIAL.x, OBJECT_BURIAL.y, 1.0 - m.rock), OBJECT_BURIAL.z / (0.6 * k.size));
        if (k.size > 0.4)
            burial = max(burial, lerp(0.24, 0.46, saturate(steepness * 1.1)));
        float3 geology = Geology(q, k.cell);
        geology.x = lerp(geology.x, -0.6, volcanic);
        const float3 rockColor = RockColor(geology, m.humidity) * (1.0 + 0.35 * m.local.z);
        albedo = 1.15 * rockColor * m.scree.color * (1.0 + 0.15 * LatticeRandom(k.looks).z);
        // Coastal splash zone (< 2.5 m) and wet river edge (< 0.8 m above water stage) porosity darkening.
        const float seaSplash = 1.0 - smoothstep(0.4, 2.5, e0);
        const float riverSplash = waterLevel > 0.0 ? (1.0 - smoothstep(0.05, 0.8, max(e0 - waterLevel, 0.0))) : 0.0;
        const float rockWet = max(seaSplash, riverSplash) * (1.0 - m.snow);
        albedo *= lerp(1.0, 0.50, rockWet);
    }
    else if (deadwood)
    {
        const float meshDrop = meshElevation >= 0.0 ? clamp((e0 - meshElevation) / max(0.5 * k.size, 0.08), 0.0, 0.30) : 0.0;
        burial = (isStump ? 0.24 : lerp(0.26, 0.40, saturate(steepness * 1.2))) + meshDrop;
        // Rich dark weathered oak/hardwood & russet conifer bark matching standing trunks; silver-tan driftwood on shores.
        const float3 broadleafBark = float3(0.118, 0.088, 0.062);
        const float3 coniferBark   = float3(0.105, 0.068, 0.044);
        const float3 driftBark     = float3(0.185, 0.162, 0.132);
        const float3 baseWood = isDriftwood ? driftBark : lerp(broadleafBark, coniferBark, v.conifer);
        const float3 randW = LatticeRandom(k.looks);
        const float3 ageTint = isDriftwood ? float3(1.0, 1.0, 1.0)
                                           : lerp(float3(1.10, 0.96, 0.84), float3(0.84, 0.89, 0.94), saturate(0.5 + 0.5 * randW.y));
        albedo = baseWood * ageTint * (0.78 + 0.40 * saturate(0.5 + 0.5 * randW.z));
    }
    else if (outcrop)
    {
        const uint oFamily = variantBits / 4u;
        burial = oFamily == 3u ? 0.04
               : oFamily == 2u ? lerp(0.10, 0.22, saturate(steepness * 0.55))
               : oFamily == 0u ? lerp(0.04, 0.10, saturate(steepness * 0.40))
                               : lerp(0.06, 0.14, saturate(steepness * 0.45));
        float3 geoO = Geology(q, max(k.cell, 1.0));
        geoO.x = lerp(geoO.x, -0.6, volcanic);
        const float3 baseGroundCol = lerp(VegetatedGroundColor(m, v), float3(0.84, 0.86, 0.89), m.snow);
        const float skirt = oFamily == 3u ? 0.0
                          : oFamily == 2u ? saturate((1.0 - m.rock) * 0.90)
                          : oFamily == 0u ? saturate((1.0 - m.rock) * 0.85)
                                          : saturate((1.0 - m.rock) * 0.65);
        albedo.r = saturate(fade);
        albedo.g = PackOutcropGround(baseGroundCol, skirt);
        albedo.b = PackOutcropMeta(saturate(0.5 + 0.5 * geoO.x), GroundLightCover(v), e0 > 3.0 ? wet : 0.0, oFamily == 3u);
    }
    else
    {
        // Seated into the mesh ground; seamless VegetatedGroundColor base + rich organic meadow patch tapestry.
        const float meshDrop = meshElevation >= 0.0 ? clamp((e0 - meshElevation) / max(0.8 * k.size, 0.05), 0.0, 0.22) : 0.0;
        burial = max(0.05, OBJECT_BURIAL.z / (0.8 * k.size)) + meshDrop;
        const float3 patchTint = lerp(float3(1.14, 1.00, 0.78), float3(0.82, 1.10, 0.84), smoothstep(-0.55, 0.55, k.patches));
        const float3 groundCol = VegetatedGroundColor(m, v);
        const float3 leaves = SeasonalGrassReflectance(ClimateColor(m), tuftHabitatWeight < 0.5 ? m.grassSeason : 0.0);
        albedo = lerp(leaves, groundCol, 0.58) * patchTint * (1.0 + 0.22 * LatticeRandom(k.looks).z);
        if (tuftHabitatWeight > 2.5)
            albedo *= float3(0.84, 1.08, 0.74); // boreal bilberry / mossy forest floor cover
        else if (tuftHabitatWeight > 1.5)
            albedo *= float3(0.90, 1.02, 0.76); // riverbank reeds & sedge
        else if (tuftHabitatWeight > 0.5)
            albedo *= float3(1.08, 1.24, 0.84); // woodland ferns & forest-floor sedge (rich natural green in shade)
    }
#endif
    // Store cover separately from reflectance; the material pass transports
    // actual sun and sky independently, including under clouds and at night.

    // The gap between a stone's foot and the ground the mesh draws, along the vertical (docs/spec-objets-proximite.md).
    if (meshElevation >= 0.0 && stone)
    {
        const float gap = meshElevation - e0; // > 0: the drawn ground above its foot, it sinks; < 0: it rises
        const float depth = burial * 0.6 * k.size; // its height, about 0.6 of its width
        counters.InterlockedAdd(COUNT_MEASURED * 4, 1u);
        counters.InterlockedAdd(GAP_SUM * 4, (uint)(abs(gap) * 1e5)); // 0.01 mm
        counters.InterlockedMax(GAP_BELOW * 4, (uint)(max(-gap, 0.0) * 1e5));
        counters.InterlockedMax(GAP_ABOVE * 4, (uint)(max(gap, 0.0) * 1e5));
        counters.InterlockedMax(FLOAT_RATIO * 4, (uint)(max(-gap, 0.0) / depth * 1000.0));
        if (-gap > depth)
            counters.InterlockedAdd(COUNT_FLOATING * 4, 1u);
        counters.InterlockedMax(SINK_RATIO * 4, (uint)(max(gap, 0.0) / ((1.0 - burial) * 0.6 * k.size) * 1000.0)); // of its visible height
        counters.InterlockedMax(GAP_PIXELS * 4, (uint)(abs(gap) / (dist * pixelAngle) * 100.0)); // on screen, 0.01 px
    }

    // Stones [0], tufts [CLASS_CAPACITY], deadwood [4 * CLASS_CAPACITY], outcrops [4 * CLASS_CAPACITY + DEADWOOD_CAPACITY].
    uint slot;
    const uint countOff = stone ? COUNT_PLACED : deadwood ? COUNT_DEADWOOD : outcrop ? COUNT_OUTCROPS : COUNT_TUFTS;
    const uint argOff   = stone ? 1u : deadwood ? (DEADWOOD_ARGUMENTS + 1u) : outcrop ? (OUTCROP_ARGUMENTS + 1u) : (TUFT_ARGUMENTS + 1u);
    const uint cap      = deadwood ? DEADWOOD_CAPACITY : outcrop ? OUTCROP_CAPACITY : CLASS_CAPACITY;
    counters.InterlockedAdd(countOff * 4, 1u, slot);
    if (slot >= cap)
        return;
    counters.InterlockedAdd(argOff * 4, 1u); // the draw's instance count
    if (k.kind == TUFTS && (slot & 63u) == 0u)
        counters.InterlockedAdd(TUFT_PREP_DISPATCH * 4, 1u);
    ObjectInstance o;
    o.pos = pos;
    o.size = (stone || deadwood) ? k.size * fade : k.size; // tufts and outcrops carry fade in albedo.r
    o.axisX = axisX;
    o.burial = burial;
    o.axisY = axisY;
    o.elevation = placedE0;
#if !defined(AIRLESS_SURFACE) && !defined(PLANET_STABLE_PLANTS)
    // Scale blade height, never the footprint, the support or the root
    // offsets. All three size octaves taper to the same local cutting height.
    const float cut = GardenCut(gardenSite);
    if (k.kind == TUFTS)
        o.axisY *= lerp(1., clamp(.105 / min(k.size, .24 + .40 * k.size), .13, .85), cut);
    if (((flags & 4u) || CanopyHandoffEnabled()) && k.kind == TUFTS && meshElevation >= 0.0)
    {
        const float2 shape = ColdTuftShape(m.coldCover);
        o.axisX *= shape.x;
        o.axisY *= shape.y;
        const bool openGrass = variantBits < MEADOW_SHAPES || variantBits == 12u || variantBits == 13u;
        const float meadow = ((flags & 4u) && openGrass) ? max(cut, MeadowHabitat(m, soils, treeCover, steepness)) : 0.0;
        if (MeadowSurfaceEnabled() || CanopyHandoffEnabled())
        {
            // Soil/whole-biome reflectance can approach black on a bare or wooded slope. A leaf still has
            // its own pigment there. Keep credible local colours and let the pixel shader apply real shelter.
            float pigmentShare = CanopyHandoffEnabled()?1.0:meadow;
            if (MeadowPaletteIndex() >= MEADOW_PIGMENT_PALETTE)
                pigmentShare = max(pigmentShare, 1.0 - smoothstep(0.028, 0.080, dot(albedo, float3(0.2126, 0.7152, 0.0722))));
            [branch] if (pigmentShare > 0.001)
            {
                float3 leaf = MeadowLeafAlbedo(m, q, log2(k.cell));
                if (CanopyHandoffEnabled()) {
                    const uint group=openGrass?0u:variantBits<6u?1u:variantBits<8u?2u:3u;
                    leaf=TuftPigment(leaf,group,m.grassSeason);
                } else if (variantBits == 6u || variantBits == 7u)
                    leaf = lerp(leaf, float3(0.175, 0.155, 0.091), 0.60); // dry tussock
                else if (!openGrass && variantBits >= 8u)
                    leaf *= float3(0.77, 0.83, 0.88); // sedges and fern fronds below crowns
                albedo = lerp(albedo, leaf, pigmentShare);
            }
        }
        const float habitatSample = float(Hash(k.looks ^ 0x736d19abu).z >> 8) / 16777216.0;
        if ((flags & 4u) && variantBits < MEADOW_SHAPES && habitatSample < meadow)
        {
            const uint groups = WriteMeadowRoots(k, pos, upLocal, placedE0, slot);
            if (groups > 0u)
            {
                o.burial = -burial; // the tuft shader reads support only for these batches
                counters.InterlockedAdd(MEADOW_GROUPS_DRAWN * 4, groups);
            }
        }
    }
#endif
    if (outcrop)
    {
        o.albedo = albedo; // pre-packed: r = fade, g = PackOutcropGround, b = PackOutcropMeta
    }
    else
    {
        o.albedo = saturate(albedo);
#ifdef AIRLESS_SURFACE
        o.albedo.b = PackObjectCanopy(o.albedo.b, 0);
        o.albedo.r = PackObjectCanopy(o.albedo.r, 0);
#else
        o.albedo.b = PackObjectCanopy(o.albedo.b, GroundLightCover(v));
        o.albedo.r = PackObjectCanopy(o.albedo.r,
                                      (stone || deadwood) ? (e0 > 0.0 && !isDriftwood ? wet : 0.0) : saturate(fade));
#endif
    }
    o.seed = (k.looks.z & ~15u) | variantBits;
    const uint baseOff = stone ? 0u
                       : deadwood ? (4u * CLASS_CAPACITY)
                       : outcrop ? (4u * CLASS_CAPACITY + DEADWOOD_CAPACITY)
                                 : CLASS_CAPACITY;
    instances[baseOff + slot] = o;
    // The local pickup and rover probes consume only accepted obstacles.
    // Their frame's camera is restored on the CPU in double precision.
    if ((stone || deadwood || outcrop) && RoverBoulder(dist, o.size))
    {
        uint rock;
        counters.InterlockedAdd(ROVER_ROCK_COUNT * 4u, 1u, rock);
        if (rock < ROVER_ROCK_CAPACITY)
        {
            const uint address = 4u * (ROVER_ROCK_COUNT + 1u + rock * ROVER_ROCK_STRIDE);
            counters.Store4(address, asuint(float4((float3)(footPoint - cam), o.size)));
            counters.Store(address + 16u, o.seed);
        }
    }
}
