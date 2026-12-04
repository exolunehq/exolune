// PlantPlacement.hlsli - the plants' share of the objects' placement (ObjectPlacement.hlsl, docs/recherche-vegetation.md):
// a candidate in each cell of a quarter of its octave's height, a species drawn by the vegetation there, kept with the
// probability that gives the crowns' footprint. The cells go by tiles of 4 x 4, the octave's height square: the climate,
// the ground's materials and its exposure are decided once per tile, on its first cell's exact ground; where the woods and
// the shrubs are, once per plant, at its place on the tile's plane; its foot on the exact ground near the camera, on the
// ground the mesh draws far away. Needs ObjectPlacement.hlsl's helpers and buffers (PLANET_STABLE_PLANTS) and
// Vegetation.hlsli.
#ifndef PLANT_PLACEMENT_HLSLI
#define PLANT_PLACEMENT_HLSLI
#include "PlantCommunity.hlsli"
#include "RootContact.hlsli"
#include "CityLand.hlsli"

// A crown's ground, on average over its octave, per d^2 of the octave's smallest height d: pi / 4 (crown spread)^2 E[h^2],
// its height h log-uniform over the octave, E[h^2] = 2.164 d^2.
float CrownArea(uint species, float spread)
{
    const float crown = PLANT_CROWN[species] * (species == BROADLEAF ? spread : 1.0);
    return 0.785398 * 2.164 * crown * crown;
}

// The footprints of the plants of octave k per unit of ground: x conifers, y broadleaves, z shrubs. Crowns placed at random
// cover 1 - exp(-footprint) of the ground (a Boolean canopy): the footprint that covers the share v gives.
float3 PlantFootprints(Vegetation v, int k)
{
    const float trees = -log(1.0 - TreesHere(v)) * OctaveShare(k, v.height);
    const float shrubs = -log(1.0 - ShrubsHere(v)) * OctaveShare(k, SHRUB_HEIGHT);
    return float3(trees * v.conifer, trees * (1.0 - v.conifer), shrubs+HerbFootprint(v,k));
}

// The species the candidate draws among the footprints, and its probability to be kept.
float PlantChance(Candidate k, float3 footprints, float spread, out uint species)
{
    const float total = footprints.x + footprints.y + footprints.z;
    const float pick = (float(k.looks.x & 0xFFu) + 0.5) / 256.0 * total;
    species = pick < footprints.x ? CONIFER : pick < footprints.x + footprints.y ? BROADLEAF : SHRUB;
    return total * OPTICS_STEM_DENSITY * k.chance / CrownArea(species, spread);
}

// The placement bound with every habitat present on the exact tile and the narrowest crown.
float PlantBound(Candidate k, Vegetation v)
{
    v.wood = v.stand = v.shrub = 1.0;
    float3 f = PlantFootprints(v, k.octave);
    if (DiverseVegetation()) {
        // Maximum woody cover and maximum meadow cover occur in different parts of a tile.
        f.z=-log(1.0-ShrubsHere(v))*OctaveShare(k.octave,SHRUB_HEIGHT)
            -log(max(1.0-HerbCeiling()*v.herbs*v.able,1e-4))*OctaveShare(k.octave,0.65);
    }
    const float area = f.x > 0.0 ? CrownArea(CONIFER, 1.0) : f.y > 0.0 ? CrownArea(BROADLEAF, v.spread) : CrownArea(SHRUB, 1.0);
    return (f.x + f.y + f.z) * OPTICS_STEM_DENSITY * k.chance / area;
}

// The tile's cell i, 0 to 15.
int2 TileCell(int2 tile, uint i)
{
    return tile * 4 + int2(i % 4, i / 4);
}

// The light pass uses drawn terrain for the view bounds and fixed terrain for habitat.
uint3 TileGroundKey(uint slice, uint plane, int2 tile, uint first);
bool KnownEmptyPlantTile(uint3 key);
void ListGroundMiss(uint4 record);
void CullPlantTile(uint3 id, uint slice, uint plane)
{
    const int octave = SliceOctave(slice);
    const float d = exp2((float)octave);
    const int window = Window(PLANTS);
    const float2 pixels = PlantPixelRange();
    const int2 tile = (planes[plane].zw >> (int)round(log2(d / FINEST_CELL))) + (int2)id.xy - window / 2;
    if (id.x >= (uint)window || id.y >= (uint)window || PlantsDisabled() || (flags & 2u) != 0) // the census: stones and tufts only
        return;
    // The tile's middle, in its plane's ground or not: too far or out of view for any of its plants, whatever the ground's
    // height, the tile is left before its sixteen cells.
    Candidate k;
    MakeCandidate(slice, plane, TileCell(tile, 5), k);
    const float3 middle = FaceLocal((float3)(k.p - Double3(camX, camY, camZ))), vertical = FaceLocal(k.up);
    const float3 treeShadowSweep = (foliageShadowInfo.x > 0.5 && d >= 1.0 && length(middle) < 180.0)
        ? -lightDir.xyz * min(2.0 * d / max(dot(vertical, lightDir.xyz), 0.18), 115.0) : 0.0;
    if (length(middle - dot(middle, vertical) * vertical) > 2.0 * d / (pixels.x * pixelAngle) + 3.0 * d
        || !MaybeVisible(middle, middle + vertical * (MAX_TERRAIN_HEIGHT + 2.0 * d), treeShadowSweep, 4.5 * d))
        return;
    // Its sixteen cells in the plane's ground, each with its point on the sphere in doubles, the light pass's dearest
    // step (docs/optimisation.md, round 3). Unless the plane's axis leads the vertical at the middle by more than the tile
    // can turn it: no candidate is farther than 4 cells, d sqrt 2, from the middle's on the plane, sqrt 3 times that on
    // the sphere at most (the axis leads: |up.a| > 1 / sqrt 3); each component of the vertical turns by as much over R.
    // Twice that, and the float's rounding, and every cell is in.
    const float upA = dot(k.up, Axis(k.axis)), lead = abs(upA) - max(abs(dot(k.up, Axis(k.b))), abs(dot(k.up, Axis(k.c))));
    uint inside = 0, first = 16;
    if (upA * planes[plane].y > 0.0 && lead > 2.0 * 2.45 * d * (float)INV_R + 1e-5)
    {
        inside = 0xFFFFu;
        first = 0;
    }
    else
        for (uint i = 0; i < 16; ++i)
            if (MakeCandidate(slice, plane, TileCell(tile, i), k))
            {
                inside |= 1u << i;
                first = min(first, i);
            }
    if (inside == 0)
        return;
    if (KnownEmptyPlantTile(TileGroundKey(slice, plane, tile, first)))
        return;
    MakeCandidate(slice, plane, TileCell(tile, first), k);
    const float R = faceParams.y;
    const float3 sea = FaceLocal((float3)(k.p - Double3(camX, camY, camZ))), upFace = FaceLocal(k.up);
    const float3 centred = sea + float3(camPlane.xy, R + faceParams.z);
    const float2 xy = R * centred.xy / centred.z;
    if (MeshCell(xy) > OBJECT_CELLS.y * 2.0 * d) // the mesh cannot carry the tallest's foot
        return;
    float meshElevation, horizon, waterLevel;
    float3 meshNormal;
    if (!MeshElevationAt(xy, meshElevation, horizon, meshNormal, waterLevel)
        || meshElevation <= 0.0
        || (waterLevel > 0.0 && meshElevation + max(2.0 * d, 4.0) < waterLevel - 0.02))
        return;
    const float margin = 1.0 + 0.05 * length(sea + upFace * meshElevation);
    const float low = max(meshElevation - margin, 0.0), high = meshElevation + margin;
    const float reach = 2.0 * d / (pixels.x * pixelAngle) + 1.5 * d;
    const float along = clamp(-dot(sea, upFace), low, high);
    const float3 exactSweep = (foliageShadowInfo.x > 0.5 && d >= 1.0 && length(sea + along * upFace) < 180.0)
        ? -lightDir.xyz * min(2.0 * d / max(dot(upFace, lightDir.xyz), 0.18), 115.0) : 0.0;
    if (length(sea + along * upFace) > reach || !MaybeVisible(sea + low * upFace, sea + (high + 2.0 * d) * upFace, exactSweep, 3.5 * d))
        return;
    const uint activePlantSlices = 7u - (sliceBase - PLANT_SLICE);
    const uint tileIndex = ((((activePlantSlices - 1u) - id.z / planeCount) * planeCount + plane) * 512u + id.y) * 512u + id.x;
    const uint4 record = uint4(slice * 4 + plane | first << 8 | f32tof16(horizon) << 16, (uint)tile.x, (uint)tile.y, 0u);
    stableTileRecords[tileIndex] = record;
    stableValues[tileIndex] = uint2(1, 0);
    ListGroundMiss(record);
}

// The exact ground, kept from frame to frame (docs/optimisation.md, round 3): a tile's, at its first cell and half a tile
// away along its two axes, and a near plant's. Functions of their cells on the planet's lattice, but for the last bits
// of the camera's rounding; three exact grounds per tile were three quarters of the placement. Read from the last
// frame's table, written to this frame's, each slot claimed by one writer: no thread reads a record another is
// writing. Four slots per bucket; a key without a slot is computed again.
static const uint GROUND_BUCKETS = 1u << 18;
static const uint NO_GROUND_SLOT = 0xffffffffu;
static const float PLANT_ACCEPTANCE_MARGIN = 0.002;

// Both tables are read-only during the light pass. An empty result depends on the fixed tile.
// Keeping it in either table avoids reevaluating a tile every other frame after it is culled.
bool KnownEmptyPlantTile(uint3 key)
{
    const uint bucket = Hash(key).x & (GROUND_BUCKETS - 1u);
    [unroll] for (uint s = 0; s < 4; ++s)
    {
        const uint base = 2u * (4u * bucket + s);
        if (all(groundRead[base].xyz == key) && groundRead[base + 1u].z != 0u)
            return true;
        if (all(groundWrite[base].xyz == key) && groundWrite[base + 1u].z != 0u)
            return true;
    }
    return false;
}

bool GroundCached(uint3 key, out float4 e)
{
    e = 0.0;
    const uint bucket = Hash(key).x & (GROUND_BUCKETS - 1u);
    [unroll] for (uint s = 0; s < 4; ++s)
    {
        const uint slot = 4u * bucket + s;
        const uint4 a = groundRead[2u * slot];
        if (all(a.xyz == key))
        {
            e = float4(asfloat(a.w), asfloat(groundRead[2u * slot + 1u].xyw));
            return true;
        }
    }
    return false;
}
uint KeepGround(uint3 key, float4 e)
{
    const uint bucket = Hash(key).x & (GROUND_BUCKETS - 1u);
    [loop] for (uint s = 0; s < 4; ++s)
    {
        const uint slot = 4u * bucket + s;
        uint taken;
        groundClaims.InterlockedExchange(4u * slot, 1u, taken);
        if (taken == 0u)
        {
            groundWrite[2u * slot] = uint4(key, asuint(e.x));
            groundWrite[2u * slot + 1u] = uint4(asuint(e.yz), 0u, asuint(e.w));
            return slot;
        }
    }
    return NO_GROUND_SLOT;
}

void MarkEmptyPlantTile(uint slot)
{
    if (slot != NO_GROUND_SLOT)
        groundWrite[2u * slot + 1u].z = 1u;
}
// This frame's, kept by PlanetPlantGround before the heavy pass: no thread of the heavy pass writes its key.
bool GroundKept(uint3 key, out float4 e)
{
    e = 0.0;
    const uint bucket = Hash(key).x & (GROUND_BUCKETS - 1u);
    [unroll] for (uint s = 0; s < 4; ++s)
    {
        const uint slot = 4u * bucket + s;
        const uint4 a = groundWrite[2u * slot];
        if (all(a.xyz == key))
        {
            e = float4(asfloat(a.w), asfloat(groundWrite[2u * slot + 1u].xyw));
            return true;
        }
    }
    return false;
}

// A tile's key and its three exact grounds: at its first cell and half a tile away along its two axes.
uint3 TileGroundKey(uint slice, uint plane, int2 tile, uint first)
{
    return uint3((uint)tile.x, (uint)tile.y, 0x80000000u | ((slice - PLANT_SLICE) & 0xFu) | first << 4 | (uint)planes[plane].x << 8 | (planes[plane].y > 0 ? 1u << 10 : 0u));
}
float4 TileGround(Candidate k)
{
    const float3 up = k.up, t1 = normalize(Axis(k.b) - up * dot(up, Axis(k.b))), t2 = cross(up, t1);
    const double3 u = k.p * INV_R;
    const double step = (double)(0.5 * k.d) * INV_R;
    const double3 offsets[3] = { double3(0.0L, 0.0L, 0.0L), (double3)t1 * step, (double3)t2 * step };
    float e[3], nearestChannel = 1e9;
    [loop]
    for (uint s = 0u; s < 3u; ++s)
    {
        e[s] = ExactElevation(u + offsets[s]);
        nearestChannel = min(nearestChannel, gChannelDistance);
    }
    const float high = max(e[0], max(e[1], e[2])), low = min(e[0], min(e[1], e[2]));
    const float slope = length(float2(e[1] - e[0], e[2] - e[0])) / (0.5 * k.d);
    float sea = 0.0;
    [branch] if (ShoreVegetationEnabled() && k.d >= 1.0 && high > 0.0 && low < 6.1 + k.d * slope && slope < BEACH_SLOPE.y)
        sea = BeachSeaAccess(u, t1, t2);
    return float4(e[0], e[1], e[2], (nearestChannel < 40.0 + 2.0 * k.d ? 2.0 : 0.0) + sea);
}

// The light pass's survivors whose ground the last frame did not keep, for PlanetPlantGround: their rivers computed by
// full waves of them, not by a lone lane of each heavy wave, the others idle (candidateList, dispatch: the objects' own).
void ListGroundMiss(uint4 record)
{
    const uint slice = (record.x & 0xFFu) / 4, plane = record.x % 4, first = (record.x >> 8) & 0xFFu;
    float4 e;
    if (GroundCached(TileGroundKey(slice, plane, int2(record.yz), first), e))
        return;
    uint slot;
    dispatch.InterlockedAdd(12, 1u, slot);
    if (slot >= CANDIDATES)
        return;
    if (slot % 64 == 0)
        dispatch.InterlockedAdd(0, 1u);
    candidateList.Store4(16 * slot, record);
}

// PlanetPlantGround: a listed tile's exact ground, kept for this frame's heavy pass and the next frame.
void PlantTileGround(uint4 record)
{
    const uint slice = (record.x & 0xFFu) / 4, plane = record.x % 4, first = (record.x >> 8) & 0xFFu;
    Candidate k;
    MakeCandidate(slice, plane, TileCell(int2(record.yz), first), k);
    KeepGround(TileGroundKey(slice, plane, int2(record.yz), first), TileGround(k));
}

#include "WoodlandPlantSupport.hlsli"

// Keep the admitted root's model, projected LOD extents and azimuth. Meshes, proxies
// and shadows then draw the same reshaped tree. The four original ground probes define
// the quadratic surface at the smaller root collar as well.
void ShapeWoodyPlant(Candidate k, uint species, float width, float height, inout ObjectInstance o)
{
    if (width==1.0 && height==1.0) return;
    if (o.axisX.x<2.0) {
        const float pixels=PlanetFoliagePixels(o,species), geometry=PlanetFoliageGeometryPixels(o,species);
        o.axisX=float3(asfloat(0x40000000u|(k.looks.y>>8u)),pixels,geometry);
    }
    if (species==SHRUB) {
        o.size *= width;
        o.albedo.y *= height/width;
        return;
    }
    if (width<1.0 && GameVegetation()) {
        const float oldRadius=PlantRootRadius(o.size,o.axisY.y,o.seed);
        const float newRadius=PlantRootRadius(o.size,width*o.axisY.y,o.seed);
        const uint bits=asuint(o.albedo.z);
        o.albedo.z=asfloat(PackRootContacts(
            RootContactHeight(bits,newRadius,0.0,oldRadius),RootContactHeight(bits,-newRadius,0.0,oldRadius),
            RootContactHeight(bits,0.0,newRadius,oldRadius),RootContactHeight(bits,0.0,-newRadius,oldRadius),newRadius));
    }
    o.size *= height;
    o.axisY.y *= width/height;
}

// The heavy pass for a tile: the exact ground, its slope and materials at its first cell; the climate there; then each
// plant of its cells: where the woods and shrubs are at its place, its species drawn, kept or not, its foot on the ground,
// drawn or not by its fade; its instance, whole, fine or coarse by its height on screen (PLANT_LOD_PIXELS).
void PlacePlantTile(uint4 record, uint tileIndex)
{
    uint fineMask = 0, coarseMask = 0;
    const uint slice = (record.x & 0xFFu) / 4, plane = record.x % 4, first = (record.x >> 8) & 0xFFu;
    const int2 tile = int2(record.yz);
    const float horizon = f16tof32(record.x >> 16);
    const float R = faceParams.y;
    const double3 cam = Double3(camX, camY, camZ);
    Candidate k;
    MakeCandidate(slice, plane, TileCell(tile, first), k);
    counters.InterlockedAdd(COUNT_EVALUATED * 4, 1u);
    // The exact ground at the tile's first cell and half a tile away along its two axes: its slope at the tile's scale,
    // for the decisions.
    const float3 up = k.up, t1 = normalize(Axis(k.b) - up * dot(up, Axis(k.b))), t2 = cross(up, t1);
    const double3 u = k.p * INV_R;
    const float half = 0.5 * k.d;
    // A function of the tile alone, kept from frame to frame (GroundCached); else computed by PlanetPlantGround this frame
    // (GroundKept); else here, past its list's capacity.
    const uint3 groundKey = TileGroundKey(slice, plane, tile, first);
    float4 e;
    uint ownedSlot = NO_GROUND_SLOT;
    if (GroundCached(groundKey, e))
        ownedSlot = KeepGround(groundKey, e);
    else if (!GroundKept(groundKey, e))
    {
        e = TileGround(k);
        ownedSlot = KeepGround(groundKey, e);
    }
    const float e0 = e.x, e1 = e.y, e2 = e.z;
    if (max(e0, max(e1, e2)) <= 0.0)
    {
        MarkEmptyPlantTile(ownedSlot);
        return;
    }
    const float2 slope = float2(e1 - e0, e2 - e0) / half;
    const float3 normal = normalize(cross(t1 * (1.0 + e1 / R) + up * slope.x, t2 * (1.0 + e2 / R) + up * slope.y));
    const float3 upLocal = FaceLocal(up), normalLocal = FaceLocal(normal);
    const float3 q0 = (float3)(k.p + (double3)(up * e0) - (double3)detailAnchor.xyz * (double)detailOrigin.w);
    const float3 north = float3(faceX.y, faceY.y, faceZ.y);
    const float sinLat = dot(upLocal, north);
    const float3 tangentNorth = north - sinLat * upLocal;
    const float3 poleward = (sinLat < 0.0 ? -1.0 : 1.0) * tangentNorth * rsqrt(max(dot(tangentNorth, tangentNorth), 1e-12));
    gHeightBlend = 0.0;
    gMaterialTextures = 0.0;
    gBedLens = 0.0;
    gCellSize = k.d;
    // No normal across SHORE_BASELINE is available here; the tile's normal is taken at roughly the mesh cell's scale.
    const Materials m = GroundMaterials(q0, e0, upLocal, normalLocal, normalLocal, sinLat, poleward, log2(k.d),
                                        t1 * k.d, t2 * k.d, 0.0, 0.0, 0.0);
    Vegetation tileV = VegetationAt(m.temperature, m.humidity, m.coldSigma, m.amplitude, Exposure(up, e0));
    tileV.able = PlantGround(m);
    const float2 tropicalClimate=TropicalFormationClimate(m,tileV);
    tileV.herbs *= (GameVegetation()?0.3+0.7*m.grassAmount:m.grassAmount)*(1.0-m.snow);
    const bool seasonalCrowns = GeneratedVegetationBank() && SeasonalCrownsEnabled();
    const bool regionalForests = RegionalForestsEnabled();
    const bool layout = GeneratedVegetationBank() && ((uint)detailAnchor.w & WOODLAND_LAYOUT_FLAG) != 0u;
    const float2 crownHabitat = seasonalCrowns || layout ? DrylandCrownHabitat(m, tileV) : 0.0;
    const float layoutStrength = layout ? WoodlandLayoutStrength(crownHabitat,m,tileV,length(slope)) : 0.0;
    const float2 community=DiverseVegetation() ? Fbm3(q0,log2(2048.0),log2(512.0),log2(k.d),0.6,83u).xy : 0.0;
    const float flowerPatches=DiverseVegetation() && k.d<4.0 && tileV.herbs*tileV.able>0.0
        ? Fbm3(q0,4.0,2.0,log2(k.d),0.53,619u).x : 0.0;
    // The spare cache word holds river proximity and the tile's local sea access.
    const bool nearChannel = e.w >= 2.0;
    Materials rootSite = m;
    const float localSea = e.w - (nearChannel ? 2.0 : 0.0);
    rootSite.sandyShore = WoodyShoreSupport(m, localSea, length(slope));
    const float low = min(e0, min(e1, e2)) - 2.0 * k.d * max(0.20, length(slope));
    const bool beachTile = ActiveBeachEnabled() && low < BEACH_ROOT_LIMIT;
    const bool shoreTile = ShoreVegetationEnabled() && (nearChannel || beachTile ||
        (rootSite.sandyShore.z > 0.0 && low < 2.7 * rootSite.sandyShore.y));
    const float bound = PlantBound(k, tileV) * 1.0001;
    const float sunShare = SunAboveHorizon(dot(upLocal, lightDir.xyz), horizon, 0.0);

    const double3 p0 = k.p;
    bool mayGrow = false;
    for (uint i = 0; i < 16; ++i)
    {
        if (!MakeCandidate(slice, plane, TileCell(tile, i), k) || k.accept >= bound + PLANT_ACCEPTANCE_MARGIN)
            continue;
        // Where the woods and the shrubs are at its place, on the tile's plane: their fields' finest octave, 8 m, moves by
        // a hundredth of their deviation for the metres the plane strays. Its species, kept or not, before its exact ground.
        Vegetation v = tileV;
        const float3 along = (float3)(k.p - p0);
        const double3 planeFoot = k.p + (double3)(k.up * (e0 + slope.x * dot(along, t1) + slope.y * dot(along, t2)));
        WoodsAt((float3)(planeFoot - (double3)detailAnchor.xyz * (double)detailOrigin.w), log2(k.cell), v);
        uint species;
        const float chance = min(bound, PlantChance(k, PlantFootprints(v, k.octave), v.spread, species));
        // Record habitat before waterline, distance, mesh support and visibility can affect the draw.
        mayGrow = mayGrow || k.accept < chance + PLANT_ACCEPTANCE_MARGIN;
        if (k.accept >= chance)
            continue;
        const uint plantSeed=(k.looks.z & 0xFFFFFFE0u) | species << 3 | (k.looks.z >> 29);
        const bool rooted=GameVegetation() && species<SHRUB;
        const float rootRadius=PlantRootRadius(k.size,species==BROADLEAF?v.spread:1.0,plantSeed);
        float3 rootEast=cross(k.up,float3(0,1,0));
        if (dot(rootEast,rootEast)<1e-10) rootEast=cross(k.up,float3(1,0,0));
        rootEast=normalize(rootEast);
        const float3 rootNorth=cross(rootEast,k.up), slopePlanet=t1*slope.x+t2*slope.y;
        const float de=dot(slopePlanet,rootEast)*rootRadius, dn=dot(slopePlanet,rootNorth)*rootRadius;
        uint rootContacts=PackRootContacts(de,-de,dn,-dn,rootRadius);
        // Its foot on the ground the mesh draws, far away, where the plant is drawn coarse: it stands on the ground seen,
        // and follows it; near the camera, from PLANT_LOD_PIXELS.y to x pixels high, on the exact ground, never on the
        // mesh, which slides under the near plants by metres on mountains. The exact ground, one per plant, is the
        // placement's dearest step: a tenth of the plants need it.
        const float3 centre = FaceLocal((float3)(k.p - cam)) + float3(camPlane.xy, R + faceParams.z);
        const float2 xy = R * centre.xy / centre.z;
        float drawn, unusedHorizon, waterLevel;
        float3 unusedNormal;
        if (!MeshElevationAt(xy, drawn, unusedHorizon, unusedNormal, waterLevel))
            continue;
        float e = drawn;
        float3 pos = FaceLocal((float3)(k.p + (double3)(k.up * e) - cam));
        if(CityOccupied(pos)||(k.size>3.0&&CityCorridor(pos)))continue; // the guideway's corridor: trees and tall shrubs only
        float span = k.size / (length(pos) * pixelAngle);
        if (span > PLANT_LOD_PIXELS.y || shoreTile)
        {
            // Its exact ground, kept as the tile's: its cell's key.
            const uint3 plantKey = groundKey | uint3(0u, 0u, 1u << 11 | i << 12);
            float4 exact;
            if (!GroundCached(plantKey, exact))
            {
                const float height = ExactElevation(k.p * INV_R);
                exact = float4(height, gWaterLevel, 0.0, gBarMobility);
                [branch] if (beachTile && height < BEACH_ROOT_LIMIT)
                {
                    // A large tile can straddle the waterline. Evaluate the sediment bands at this root's
                    // height and position, then retain its cover with the existing ground-cache entry.
                    const float3 rootQ = (float3)(k.p + (double3)k.up * (double)height - (double3)detailAnchor.xyz * (double)detailOrigin.w);
                    Materials root = GroundMaterials(rootQ, height, FaceLocal(k.up), normalLocal, normalLocal, k.up.y,
                        poleward, log2(k.d), t1 * k.d, t2 * k.d, 0.0, 0.0, 0.0);
                    root.sandyShore = WoodyShoreSupport(root, localSea, length(slope));
                    float rootCover = EstablishedShoreCover(ShoreAt(root, height, length(slope), exact.w, k.up));
                    [branch] if (rootCover > 0.0)
                    {
                        if (OnActiveBeachScarp(root, height, exact.y, k.p * INV_R, rootEast, rootNorth))
                            rootCover = 0.0;
                    }
                    exact.w = -1.0 - rootCover;
                }
            }
            float cover = 1.0;
            [branch] if (shoreTile)
                cover = exact.w < 0.0 ? -1.0 - exact.w
                    : EstablishedShoreCover(ShoreAt(rootSite, exact.x, length(slope), exact.w, k.up));
            if (shoreTile && k.accept >= chance * cover)
            {
                KeepGround(plantKey, exact);
                continue;
            }
            if (rooted && span>192.0) {
                if (exact.z==0.0) {
                    const double3 at=k.p*INV_R;
                    const double step=(double)rootRadius*INV_R;
                    const double3 rootOffsets[4]={
                        (double3)rootEast*step, -(double3)rootEast*step,
                        (double3)rootNorth*step, -(double3)rootNorth*step
                    };
                    float rc[4];
                    [loop]
                    for (uint ri=0u;ri<4u;++ri)
                        rc[ri]=ExactElevation(at+rootOffsets[ri])-exact.x;
                    exact.z=asfloat(PackRootContacts(rc[0],rc[1],rc[2],rc[3],rootRadius));
                }
                const uint detailed=asuint(exact.z);
                const float share=smoothstep(192.0,384.0,span);
                rootContacts=PackRootContacts(lerp(de,RootContactValue(detailed,0u,rootRadius),share),
                    lerp(-de,RootContactValue(detailed,7u,rootRadius),share),
                    lerp(dn,RootContactValue(detailed,14u,rootRadius),share),
                    lerp(-dn,RootContactValue(detailed,21u,rootRadius),share),rootRadius);
            }
            KeepGround(plantKey, exact);
            e = lerp(drawn, exact.x, smoothstep(PLANT_LOD_PIXELS.y, PLANT_LOD_PIXELS.x, span));
            waterLevel = lerp(waterLevel, exact.y, smoothstep(PLANT_LOD_PIXELS.y, PLANT_LOD_PIXELS.x, span));
            pos = FaceLocal((float3)(k.p + (double3)(k.up * e) - cam));
            span = k.size / (length(pos) * pixelAngle);
        }
#if TERRAIN_FOLD_REVIEW && !defined(AIRLESS_SURFACE)
        const float undeformedE = e;
        float plantFoldWeight = 0.0;
        float3 plantFoldNormal = upLocal;
        const float3 plantFoldDelta = FoldDeltaAt(k.p * INV_R, upLocal, e, pos, plantFoldWeight, plantFoldNormal);
        if (plantFoldWeight > 0.0)
        {
            const float3 effNormal = normalize(lerp(normalLocal, plantFoldNormal, plantFoldWeight));
            // Trees, shrubs and herbs cannot root on undercut ceilings or vertical folded walls.
            if (dot(effNormal, upLocal) < 0.45)
                continue;
            pos += plantFoldDelta;
            e += dot(plantFoldDelta, upLocal);
            span = k.size / (length(pos) * pixelAngle);
        }
#else
        const float undeformedE = e;
#endif
        const float meshCell = MeshCell(xy);
        const float distance = length(pos);
        const float pixelScale = species < SHRUB ? ForestPixelScale(TreesHere(v), distance,
                                                -dot(pos,upLocal)/max(distance,1e-4)) : 1.0;
        const float2 pixels = PlantPixelRange() * pixelScale;
        const float fade = flags & 1u ? step(lerp(pixels.x, pixels.y, 0.5), span) * step(meshCell / k.size, lerp(OBJECT_CELLS.x, OBJECT_CELLS.y, 0.5))
                                      : PlantFade(k.size, distance, pixelAngle * pixelScale, meshCell);
        // Drawn whole or not at all, never growing: from its own threshold of the fade, so that the plants drawn are the
        // fade's share of them, as the ground's canopy counts them (PlantsDrawn), the rest standing in it at their height.
        const float3 plantShadowSweep = (foliageShadowInfo.x > 0.5 && k.size >= 1.0 && length(pos) < 180.0)
            ? -lightDir.xyz * min(k.size / max(dot(upLocal, lightDir.xyz), 0.18), 115.0) : 0.0;
        if (fade <= (float(k.looks.y & 0xFFu) + 0.5) / 256.0 || e <= 0.0 || e < waterLevel - 0.02
            || !MaybeVisible(pos, pos + upLocal * k.size, plantShadowSweep, k.size))
            continue;
        // Its foot in the ground, 3 % of its height; its trunk goes on below, to 0.15 of its whole height, whatever its
        // fade (PlanetFoliageMeshVertex.hlsl), and to a quarter of the mesh's cell there: deeper than the gap to the ground the mesh
        // draws, which grows with its cells (measured: none floats by half a pixel, tools/banc_vegetation.py tests).
        const float burial = max(0.15 * k.size, 0.25 * meshCell);
        float gap = (undeformedE - drawn - burial - 0.03 * k.size) / (length(pos) * pixelAngle); // px, > 0: floating
        // Fine near the camera, coarse far away.
        const bool coarse = span < PLANT_LOD_PIXELS.y;
        const float turn = 6.2831853 * float(k.looks.y >> 8) / 16777216.0;
        const float3 side = normalize(cross(upLocal, abs(upLocal.z) < 0.9 ? float3(0.0, 0.0, 1.0) : float3(1.0, 0.0, 0.0)));
        ObjectInstance o = (ObjectInstance)0;
        o.pos = pos;
        o.size = k.size;
        o.axisX = cos(turn) * side + sin(turn) * cross(upLocal, side);
        o.burial = burial;
        o.axisY = float3(sunShare, species == BROADLEAF ? v.spread : 1.0, TreeLightCover(v));
        o.elevation = e;
        o.seed = plantSeed;
        if (species == SHRUB)
            o.axisY.y = 1.0 + ShrubClimateFamily(ShrubClimate(v, m.temperature), o.seed);
        if (DiverseVegetation()) {
            const uint family=species==SHRUB?ShrubFamily(o):ShrubClimateFamily(ShrubClimate(v,m.temperature),o.seed);
            const float herbFootprint=HerbFootprint(v,k.octave);
            const float totalFootprint=PlantFootprints(v,k.octave).z;
            const bool herb=species==SHRUB && CommunityRandom(o.seed,0x94da6f71u)*totalFootprint<herbFootprint;
            const uint annualModel=CommunityModel(v,species,family,o.seed,community,flowerPatches,herb);
            const uint seasonalModel = seasonalCrowns && species == BROADLEAF
                ? DrylandCrownModel(annualModel, o.seed, crownHabitat, m.regional.xy, community) : annualModel;
            const uint model = regionalForests ? RegionalForestModel(seasonalModel, o.seed, v, m.regional.z, community.x) : seasonalModel;
            o.albedo=float3(StoreCrownModel(model, annualModel),herb ? ((model==27u || model==28u)?0.7:1.0) : species==SHRUB?ShrubHeight(family):1.0,1.0);
            if (GameVegetation()) {
                ApplyTropicalTreeLight(tropicalClimate,v);
                o.axisY.z=TreeLightCover(v);
                if (species<SHRUB) {
                    o.albedo.y=asfloat(PackPlantGroundColour(VegetatedGroundColor(m,v),MossClimate(v.aridity,v.season)));
                    o.albedo.z=asfloat(rootContacts);
                } else o.albedo.z=1.0-smoothstep(0.30,0.95,v.aridity);
            }
        }
        [branch] if (abs(layoutStrength) >= 0.002 && !GroundPlant(o)) {
            const uint3 sourceKey = groundKey | uint3(0u,0u,(1u<<11u) | (i<<12u));
            TransportWoodlandPlant(k,species,layoutStrength,k.accept/max(chance,1e-10),sourceKey,t1,t2,o,gap);
        }
        float2 crownShape = GroundPlant(o) ? 1.0 : ColdWoodyShape(m.coldCover, species==SHRUB);
        if (species==BROADLEAF && any(v.tropical>0.0))
            crownShape *= float2(TropicalCrownWidth(v.tropical), TropicalTreeHeight(v.tropical,o.size/max(v.height,0.01)));
        [branch] if (any(crownShape!=1.0))
            ShapeWoodyPlant(k,species,crownShape.x,crownShape.y,o);
        counters.InterlockedMax(PLANT_GAP * 4, (uint)(max(gap,0.0)*100.0));
        if (gap>0.5) counters.InterlockedAdd(PLANT_FLOATING * 4,1u);
        if (CanopyHandoffEnabled() && fade<1.0)
            o.albedo.x=StoreCrownAdmission(o.albedo.x,CrownAdmission(fade,(float(k.looks.y&255u)+0.5)/256.0));
        stablePlantScratch[tileIndex * 16u + i] = o;
        if (coarse) coarseMask |= 1u << i; else fineMask |= 1u << i;
    }
    if (!mayGrow)
        MarkEmptyPlantTile(ownedSlot);
    stableMasks[tileIndex] = uint2(fineMask, coarseMask);
    stableValues[tileIndex] = uint2(countbits(fineMask), countbits(coarseMask));
}

#endif
