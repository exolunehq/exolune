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

// Lean cell geometry for plant tile culling: skips k.looks, k.accept, k.size, k.chance and noise.
bool MakePlantCellPoint(uint slice, uint plane, int2 index, float d, out double3 p, out float3 up)
{
    const int4 pl = planes[plane];
    const int axis = pl.x, b = (pl.x + 1) % 3, c = (pl.x + 2) % 3;
    const float cell = 0.25 * d;
    const uint seedSlice = 8u + (uint)(SliceOctave(slice) - PLANT_OCTAVES.x);
    const uint seed = (seedSlice + 16u) * 8u + (uint)pl.x * 2u + (pl.y > 0 ? 1u : 0u);
    const uint3 h = Hash(uint3((uint)index.x, (uint)index.y, seed * 0x9E3779B9u));
    const float2 jitter = float2(h.xy >> 8) / 16777216.0;
    const double3 foot = Double3(footX, footY, footZ);
    const float dB = (float)(((double)index.x + (double)jitter.x) * (double)cell - Component(foot, b));
    const float dC = (float)(((double)index.y + (double)jitter.y) * (double)cell - Component(foot, c));
    const float footB = (float)Component(foot, b), footC = (float)Component(foot, c), footA = (float)Component(foot, axis);
    const float lift = -(2.0 * footB + dB) * dB - (2.0 * footC + dC) * dC;
    float dA = lift / (2.0 * footA);
    dA = lift / (2.0 * footA + dA);
    p = foot + (double3)(Axis(axis) * dA + Axis(b) * dB + Axis(c) * dC);
    up = (float3)(p * INV_R);
    const float upA = dot(up, Axis(axis));
    return !(abs(upA) < abs(dot(up, Axis(b))) || abs(upA) < abs(dot(up, Axis(c))) || upA * pl.y <= 0.0);
}

// Cheap climate-gated woodland transport sweep for tile-block and per-tile frustum culling.
void EstimateWoodlandSweep(double3 p, float3 up, out float3 sweepFace, out float pad)
{
    sweepFace = 0.0;
    pad = 0.0;
    if (!GeneratedVegetationBank() || ((uint)detailAnchor.w & WOODLAND_LAYOUT_FLAG) == 0u)
        return;
    const float3 unitUp = normalize(up);
    const float4 cl = ClimateAt(erosionClimateSampler, unitUp, 0.0);
    const float warmMeanMax = cl.y + 4.0 + (2.0 / 3.14159265) * cl.z;
    const float coolMeanMax = cl.y + 4.0 - (2.0 / 3.14159265) * cl.z;
    if (warmMeanMax <= 13.0 || coolMeanMax <= 0.0)
        return;
    const float hMaquis = 1.0 - smoothstep(0.15, 0.43, cl.w);
    const float hGrove = smoothstep(0.58, 0.88, cl.w);
    if (hMaquis <= 0.0 && hGrove <= 0.0)
        return;
    const float estStrength = hMaquis >= hGrove ? (hMaquis * 1.24) : -(hGrove * 0.94);
    const float3 seaQ = (float3)(p - (double3)detailAnchor.xyz * (double)detailOrigin.w);
    float unusedDensity;
    const float3 delta = WoodlandTransport(seaQ, unitUp, estStrength, -16.0, false, unusedDensity);
    sweepFace = FaceLocal(delta);
    const float len = length(sweepFace);
    if (len > 64.0)
        sweepFace *= 64.0 / len;
    pad = min(0.35 * min(len, 64.0) + 6.0, 24.0);
}

// Persistent 8x8 tile-block pre-cull: rejects off-frustum/out-of-reach 8x8 blocks before per-tile setup.
uint PlantBlockVisible(uint2 groupXY, uint slice, uint plane, out float3 woodlandSweep, out float woodlandPad)
{
    woodlandSweep = 0.0;
    woodlandPad = 0.0;
    const int window = Window(PLANTS);
    if (groupXY.x * 8u >= (uint)window || groupXY.y * 8u >= (uint)window || PlantsDisabled() || (flags & 2u) != 0)
        return 0u;
    const int octave = SliceOctave(slice);
    const float d = exp2((float)octave);
    const float2 pixels = PlantPixelRange();
    const int4 pl = planes[plane];
    const int shift = octave - (OBJECT_OCTAVES.x + 2);
    const int2 baseTile = pl.zw >> shift;
    const float2 relCenter = float2(groupXY * 8u) - (float)(window / 2) + 4.0;
    const int axis = pl.x, b = (pl.x + 1) % 3, c = (pl.x + 2) % 3;
    const double3 foot = Double3(footX, footY, footZ);
    const float footB = (float)Component(foot, b), footC = (float)Component(foot, c), footA = (float)Component(foot, axis);
    const float baseOffsetB = (float)((double)baseTile.x * (double)d - Component(foot, b));
    const float baseOffsetC = (float)((double)baseTile.y * (double)d - Component(foot, c));
    const float dB = baseOffsetB + relCenter.x * d;
    const float dC = baseOffsetC + relCenter.y * d;
    const float lift = -(2.0 * footB + dB) * dB - (2.0 * footC + dC) * dC;
    float dA = lift * rcp(2.0 * footA);
    dA = lift * rcp(2.0 * footA + dA);
    const float3 delta = Axis(axis) * dA + Axis(b) * dB + Axis(c) * dC;
    const float3 footMinusCam = (float3)(foot - Double3(camX, camY, camZ));
    const float3 middle = FaceLocal(footMinusCam + delta);
    const float3 tileUp = (float3)(foot * INV_R) + delta * (float)INV_R;
    const float3 vertical = FaceLocal(tileUp);
    const float blockRadius = 10.0 * d; // covers sphere-projected 8x8 tile half-diagonal near cube-face corners
    const float horizDist = length(middle - dot(middle, vertical) * vertical);
    const float3 treeShadowSweep = (foliageShadowInfo.x > 0.5 && d >= 1.0 && horizDist < 180.0 + 0.5 * d + blockRadius)
        ? -lightDir.xyz * min(2.0 * d / max(dot(vertical, lightDir.xyz), 0.18), 115.0) : 0.0;
    if (horizDist > 2.0 * d / (pixels.x * pixelAngle) + 3.5 * d + blockRadius + 0.002 * horizDist)
        return 0u;
    EstimateWoodlandSweep(foot + (double3)delta, tileUp, woodlandSweep, woodlandPad);
    const float3 colHigh = middle + vertical * (MAX_TERRAIN_HEIGHT + 2.0 * d);
    const bool vis = MaybeVisible(middle, colHigh, treeShadowSweep, 5.0 * d + blockRadius)
        || (woodlandPad > 0.0 && MaybeVisible(middle, colHigh, woodlandSweep, 5.0 * d + blockRadius + woodlandPad));
    if (!vis)
        return 0u;
    return 1u;
}

// The light pass uses drawn terrain for the view bounds and fixed terrain for habitat.
uint3 TileGroundKey(uint slice, uint plane, int2 tile, uint first);
bool TileCacheLookupSlot(uint3 key, out float4 e, out uint flag, out uint outSlot, bool pinSlot = false);
void EmitPlantProbeJob(uint4 a, uint4 b);
void CullPlantTile(uint3 id, uint slice, uint plane, float3 woodlandSweep, float woodlandPad)
{
    const int window = Window(PLANTS);
    if (id.x >= (uint)window || id.y >= (uint)window || PlantsDisabled() || (flags & 2u) != 0) // the census: stones and tufts only
        return;
    const int octave = SliceOctave(slice);
    const float d = exp2((float)octave);
    const float2 pixels = PlantPixelRange();
    const int4 pl = planes[plane];
    const int shift = octave - (OBJECT_OCTAVES.x + 2);
    const int2 baseTile = pl.zw >> shift;
    const int2 rel = (int2)id.xy - window / 2;
    const int2 tile = baseTile + rel;
    // Hash-free FP32 tile-centre frustum & reach pre-cull: avoids 2x Hash + exp2 + per-thread FP64 on ~85% of tiles.
    // Tile centre (tile + 0.5) * d lies within 0.36 * d of cell 5; conservative +0.5*d pad preserves every surviving tile.
    const int axis = pl.x, b = (pl.x + 1) % 3, c = (pl.x + 2) % 3;
    const double3 foot = Double3(footX, footY, footZ);
    const float footB = (float)Component(foot, b), footC = (float)Component(foot, c), footA = (float)Component(foot, axis);
    const float baseOffsetB = (float)((double)baseTile.x * (double)d - Component(foot, b));
    const float baseOffsetC = (float)((double)baseTile.y * (double)d - Component(foot, c));
    const float dB = baseOffsetB + ((float)rel.x + 0.5) * d;
    const float dC = baseOffsetC + ((float)rel.y + 0.5) * d;
    const float lift = -(2.0 * footB + dB) * dB - (2.0 * footC + dC) * dC;
    float dA = lift * rcp(2.0 * footA);
    dA = lift * rcp(2.0 * footA + dA);
    const float3 delta = Axis(axis) * dA + Axis(b) * dB + Axis(c) * dC;
    const float3 footMinusCam = (float3)(foot - Double3(camX, camY, camZ));
    const float3 middle = FaceLocal(footMinusCam + delta);
    const float3 tileUp = (float3)(foot * INV_R) + delta * (float)INV_R;
    const float3 vertical = FaceLocal(tileUp);
    const float horizDist = length(middle - dot(middle, vertical) * vertical);
    const float3 treeShadowSweep = (foliageShadowInfo.x > 0.5 && d >= 1.0 && horizDist < 180.0 + 0.5 * d)
        ? -lightDir.xyz * min(2.0 * d / max(dot(vertical, lightDir.xyz), 0.18), 115.0) : 0.0;
    const float3 colHigh = middle + vertical * (MAX_TERRAIN_HEIGHT + 2.0 * d);
    if (horizDist > 2.0 * d / (pixels.x * pixelAngle) + 3.5 * d
        || (!MaybeVisible(middle, colHigh, treeShadowSweep, 5.0 * d)
            && !(woodlandPad > 0.0 && MaybeVisible(middle, colHigh, woodlandSweep, 5.0 * d + woodlandPad))))
        return;
    // Its sixteen cells in the plane's ground: unless the plane's axis leads the vertical at the tile centre by more
    // than the tile can turn it (2.65 * d margin covers all 16 cells plus the 0.36 * d centre offset).
    const float upA = dot(tileUp, Axis(axis)), lead = abs(upA) - max(abs(dot(tileUp, Axis(b))), abs(dot(tileUp, Axis(c))));
    uint inside = 0, first = 16;
    if (upA * pl.y > 0.0 && lead > 2.0 * 2.65 * d * (float)INV_R + 1e-5)
    {
        inside = 0xFFFFu;
        first = 0;
    }
    else
    {
        double3 tmpP;
        float3 tmpUp;
        for (uint i = 0; i < 16; ++i)
            if (MakePlantCellPoint(slice, plane, TileCell(tile, i), d, tmpP, tmpUp))
            {
                inside |= 1u << i;
                first = min(first, i);
            }
    }
    if (inside == 0)
        return;
    double3 pFirst;
    float3 upFirst;
    MakePlantCellPoint(slice, plane, TileCell(tile, first), d, pFirst, upFirst);
    const float R = faceParams.y;
    const float3 sea = FaceLocal((float3)(pFirst - Double3(camX, camY, camZ))), upFace = FaceLocal(upFirst);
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
    const float3 lowP = sea + low * upFace, highP = sea + (high + 2.0 * d) * upFace;
    if (length(sea + along * upFace) > reach
        || (!MaybeVisible(lowP, highP, exactSweep, 3.5 * d)
            && !(woodlandPad > 0.0 && MaybeVisible(lowP, highP, woodlandSweep, 3.5 * d + woodlandPad))))
        return;
    const uint3 groundKey = TileGroundKey(slice, plane, tile, first);
    float4 cachedE;
    uint cachedFlag, cachedSlot;
    const bool tileCached = TileCacheLookupSlot(groundKey, cachedE, cachedFlag, cachedSlot, true);
    if (tileCached && (cachedFlag & 1u) != 0u)
        return;
    const uint activePlantSlices = 7u - ((sliceBase & 0xFFu) - PLANT_SLICE);
    const uint tileIndex = ((((activePlantSlices - 1u) - id.z / planeCount) * planeCount + plane) * 512u + id.y) * 512u + id.x;
    const uint4 record = uint4(slice * 4 + plane | first << 8 | f32tof16(horizon) << 16, (uint)tile.x, (uint)tile.y, 0u);
    stableTileRecords[tileIndex] = record;
    stableValues[tileIndex] = uint2(1, 0);
    if (!tileCached)
        EmitPlantProbeJob(uint4(record.x & 0x00FFFFFFu, record.y, record.z, 0u), 0u);
}

// Persistent split caches (PlanetPlantPlacement): full-FP32 tile ground + habitat (128K * 8 slots * 14 uint4s)
// and per-plant/transport exact ground (256K * 8 slots * 2 uint4s) with atomic per-frame pinning & LRU eviction.
static const uint TILE_BUCKETS = 1u << 17;
static const uint PLANT_BUCKETS = 1u << 18;
static const uint CACHE_SLOTS = 8u;
static const uint TILE_PROBE_BUCKETS = 4u;
static const uint PLANT_PROBE_BUCKETS = 4u;
static const uint TILE_SLOTS = TILE_BUCKETS * CACHE_SLOTS;
static const uint TILE_STRIDE_U4 = 14u;
static const uint PLANT_STRIDE_U4 = 2u;
static const uint NO_GROUND_SLOT = 0xffffffffu;
static const uint PLANT_TILE_CAPACITY = 524288u; // PlanetPlantPlacement::TileCapacity
static const uint PLANT_MISS_CAPACITY = 524288u; // PlanetPlantPlacement::MissCapacity
static const uint PLANT_SCRATCH_CAPACITY = 524288u; // PlanetPlantPlacement::ScratchCapacity (2 * SourceCapacity)
static const float PLANT_ACCEPTANCE_MARGIN = 0.002;

uint CacheFrame()
{
    return sliceBase >> 8u;
}

uint CacheTag(bool active)
{
    return (CacheFrame() << 1u) | (active ? 1u : 0u);
}

uint ClaimPersistentSlot(uint frameTableOffset, uint startBucket, uint bucketMask, uint maxBuckets, uint tag, uint tieSeed)
{
    const uint totalSlots = maxBuckets * CACHE_SLOTS;
    uint bestSlot = NO_GROUND_SLOT;
    uint bestTag = tag;
    uint bestTie = 0xffffffffu;
    [loop] for (uint p = 0u; p < maxBuckets; ++p)
    {
        const uint bucketBase = CACHE_SLOTS * ((startBucket + p) & bucketMask);
        [loop] for (uint s = 0u; s < CACHE_SLOTS; ++s)
        {
            const uint slot = bucketBase + s;
            uint prev;
            cacheFrames.InterlockedCompareExchange(4u * (frameTableOffset + slot), 0u, tag, prev);
            if (prev == 0u)
                return slot;
            const uint tie = (p * CACHE_SLOTS + s + tieSeed) % totalSlots;
            if (prev < tag && (prev < bestTag || (prev == bestTag && tie < bestTie)))
            {
                bestTag = prev;
                bestSlot = slot;
                bestTie = tie;
            }
        }
    }
    [loop] for (uint attempt = 0u; attempt < totalSlots; ++attempt)
    {
        if (bestSlot == NO_GROUND_SLOT)
            return NO_GROUND_SLOT;
        uint prev;
        cacheFrames.InterlockedCompareExchange(4u * (frameTableOffset + bestSlot), bestTag, tag, prev);
        if (prev == bestTag)
            return bestSlot;
        bestSlot = NO_GROUND_SLOT;
        bestTag = tag;
        bestTie = 0xffffffffu;
        const uint startIdx = (attempt + 1u + tieSeed) % totalSlots;
        [loop] for (uint k = 0u; k < totalSlots; ++k)
        {
            const uint idx = (startIdx + k) % totalSlots;
            const uint p = idx / CACHE_SLOTS;
            const uint s = idx - p * CACHE_SLOTS;
            const uint slot = CACHE_SLOTS * ((startBucket + p) & bucketMask) + s;
            uint cur;
            cacheFrames.InterlockedOr(4u * (frameTableOffset + slot), 0u, cur);
            const uint tie = (idx + attempt + 1u) % totalSlots;
            if (cur < tag && (cur < bestTag || (cur == bestTag && tie < bestTie)))
            {
                bestTag = cur;
                bestSlot = slot;
                bestTie = tie;
            }
        }
    }
    return NO_GROUND_SLOT;
}

bool TileCacheLookupSlot(uint3 key, out float4 e, out uint flag, out uint outSlot, bool pinSlot)
{
    e = 0.0;
    flag = 0u;
    outSlot = NO_GROUND_SLOT;
    const uint startBucket = Hash(key).x & (TILE_BUCKETS - 1u);
    [loop] for (uint p = 0u; p < TILE_PROBE_BUCKETS; ++p)
    {
        const uint bucketBase = CACHE_SLOTS * ((startBucket + p) & (TILE_BUCKETS - 1u));
        [loop] for (uint s = 0u; s < CACHE_SLOTS; ++s)
        {
            const uint slot = bucketBase + s;
            const uint base = TILE_STRIDE_U4 * slot;
            const uint4 w0 = tileCache[base];
            if (w0.z == 0u)
                return false;
            if (all(w0.xyz == key))
            {
                const uint4 w1 = tileCache[base + 1u];
                flag = w1.z;
                if (pinSlot)
                {
                    uint ignored;
                    cacheFrames.InterlockedMax(4u * slot, CacheTag((flag & 1u) == 0u), ignored);
                }
                e = float4(asfloat(w0.w), asfloat(w1.xyw));
                outSlot = slot;
                return true;
            }
        }
    }
    return false;
}
bool TileCacheLookup(uint3 key, out float4 e)
{
    uint flag, slot;
    return TileCacheLookupSlot(key, e, flag, slot, false);
}
bool KnownEmptyPlantTile(uint3 key)
{
    float4 e;
    uint flag, slot;
    return TileCacheLookupSlot(key, e, flag, slot, false) && (flag & 1u) != 0u;
}
uint TileCacheInsertBase(uint3 key, float4 e)
{
    const uint3 h = Hash(key);
    const uint bucket = h.x & (TILE_BUCKETS - 1u);
    const uint slot = ClaimPersistentSlot(0u, bucket, TILE_BUCKETS - 1u, TILE_PROBE_BUCKETS, CacheTag(true), h.y);
    if (slot == NO_GROUND_SLOT)
        return NO_GROUND_SLOT;
    const uint base = TILE_STRIDE_U4 * slot;
    tileCache[base + 1u] = uint4(asuint(e.yz), 0u, asuint(e.w));
    tileCache[base] = uint4(key, asuint(e.x));
    return slot;
}

bool PlantCacheLookup(uint3 key, out float4 e, bool pinSlot = false)
{
    e = 0.0;
    const uint startBucket = Hash(key).x & (PLANT_BUCKETS - 1u);
    [loop] for (uint p = 0u; p < PLANT_PROBE_BUCKETS; ++p)
    {
        const uint bucketBase = CACHE_SLOTS * ((startBucket + p) & (PLANT_BUCKETS - 1u));
        [loop] for (uint s = 0u; s < CACHE_SLOTS; ++s)
        {
            const uint slot = bucketBase + s;
            const uint base = PLANT_STRIDE_U4 * slot;
            const uint4 a = plantCache[base];
            if (a.z == 0u)
                return false;
            if (all(a.xyz == key))
            {
                if (pinSlot)
                {
                    uint ignored;
                    cacheFrames.InterlockedMax(4u * (TILE_SLOTS + slot), CacheTag(true), ignored);
                }
                const uint4 b = plantCache[base + 1u];
                e = float4(asfloat(a.w), asfloat(b.xyw));
                return true;
            }
        }
    }
    return false;
}
void PlantCacheInsert(uint3 key, float4 e)
{
    const uint3 h = Hash(key);
    const uint bucket = h.x & (PLANT_BUCKETS - 1u);
    const uint slot = ClaimPersistentSlot(TILE_SLOTS, bucket, PLANT_BUCKETS - 1u, PLANT_PROBE_BUCKETS, CacheTag(true), h.y);
    if (slot == NO_GROUND_SLOT)
        return;
    const uint base = PLANT_STRIDE_U4 * slot;
    plantCache[base + 1u] = uint4(asuint(e.yz), 0u, asuint(e.w));
    plantCache[base] = uint4(key, asuint(e.x));
}

// A tile's key and its three exact grounds: at its first cell and half a tile away along its two axes.
uint3 TileGroundKey(uint slice, uint plane, int2 tile, uint first)
{
    return uint3((uint)tile.x, (uint)tile.y, 0x80000000u | ((slice - PLANT_SLICE) & 0xFu) | first << 4 | (uint)planes[plane].x << 8 | (planes[plane].y > 0 ? 1u << 10 : 0u));
}

// Appends a 32-byte probe job for PlanetPlantGround (offset 0 of dispatch).
void EmitPlantProbeJob(uint4 a, uint4 b)
{
    uint slot;
    dispatch.InterlockedAdd(12, 1u, slot);
    if (slot >= PLANT_MISS_CAPACITY)
        return;
    if (slot % 64u == 0u)
        dispatch.InterlockedAdd(0, 1u);
    candidateList.Store4(32u * slot, a);
    candidateList.Store4(32u * slot + 16u, b);
}

// The light pass's survivors whose ground the last frame did not keep, for PlanetPlantGround: their rivers computed by
// full waves of them, not by a lone lane of each heavy wave, the others idle.
void ListGroundMiss(uint4 record)
{
    const uint slice = (record.x & 0xFFu) / 4, plane = record.x % 4, first = (record.x >> 8) & 0xFFu;
    float4 e;
    if (TileCacheLookup(TileGroundKey(slice, plane, int2(record.yz), first), e))
        return;
    EmitPlantProbeJob(uint4(record.x & 0x00FFFFFFu, record.y, record.z, 0u), 0u);
}

#ifdef PLANT_DEFER_EXACT_GROUND
// Appends a deferred tile record for Pass 2 of PlanetPlantPlacement into stableTileRecords (offset 256 of dispatch).
void DeferPlantTile(uint4 record, uint tileIndex)
{
    uint slot;
    dispatch.InterlockedAdd(256u + 12u, 1u, slot);
    if (slot >= PLANT_TILE_CAPACITY)
        return;
    if (slot % 64u == 0u)
        dispatch.InterlockedAdd(256u, 1u);
    stableTileRecords[slot] = uint4(record.x, record.y, record.z, tileIndex + 1u);
}
#endif

#ifndef PLANT_DEFER_EXACT_GROUND
// Unified PlanetPlantGround job executor: handles Mode 0 (TileGround), Mode 1 (PlantExact + beach/roots),
// and Mode 2 (TransportExact + beach/roots) through ONE ReliefElevation call and ONE GroundMaterials call!
void PlantGroundJob(uint4 a, uint4 b)
{
    const uint mode = (a.x >> 24u) & 3u;
    const uint slice = (a.x & 0xFFu) / 4u, plane = a.x & 3u, first = (a.x >> 8u) & 0xFFu;
    const int2 tile = int2(a.yz);
    const uint cellI = (a.x >> 16u) & 15u;
    const bool needRoots = ((a.x >> 20u) & 1u) != 0u;
    const bool beachTile = mode == 1u && (((a.x >> 21u) & 1u) != 0u);
    const bool hasBase = mode == 1u ? (((a.x >> 22u) & 1u) != 0u) : (mode == 2u && (((a.x >> 21u) & 1u) != 0u));
    const float rootRadius = asfloat(a.w);
    const uint3 groundKey = TileGroundKey(slice, plane, tile, first);
    const uint3 outKey = mode == 0u ? groundKey
                       : mode == 1u ? (groundKey | uint3(0u, 0u, (1u << 11u) | (cellI << 12u) | (needRoots ? (1u << 18u) : 0u)))
                                    : (groundKey | uint3(0u, 0u, (1u << 11u) | (cellI << 12u) | (1u << 17u) | (needRoots ? (1u << 18u) : 0u)));

    Candidate k;
    MakeCandidate(slice, plane, TileCell(tile, mode == 0u ? first : cellI), k);
    const float3 t1 = normalize(Axis(k.b) - k.up * dot(k.up, Axis(k.b)));
    const float3 t2 = cross(k.up, t1);

    double3 baseU = k.p * INV_R;
    float3 evalUp = k.up;
    float3 deltaT = 0.0;
    float3 transNormal = 0.0;
    float transGrade = 0.0;
    if (mode == 2u)
    {
        const float3 seaQ = (float3)(k.p - (double3)detailAnchor.xyz * (double)detailOrigin.w);
        float density;
        deltaT = WoodlandTransport(seaQ, k.up, asfloat(b.x), -16.0, false, density);
        baseU = (k.p + (double3)deltaT) * INV_R;
        evalUp = normalize((float3)baseU);
        transNormal = asfloat(b.yzw);
        transGrade = SlopeOf(dot(transNormal, FaceLocal(evalUp)));
    }
    float3 rootEast = cross(evalUp, float3(0, 1, 0));
    if (dot(rootEast, rootEast) < 1e-10) rootEast = cross(evalUp, float3(1, 0, 0));
    rootEast = normalize(rootEast);
    const float3 rootNorth = cross(rootEast, evalUp);
    const float3 shoreEast = mode == 2u ? normalize(cross(evalUp, abs(evalUp.y) < 0.95 ? float3(0, 1, 0) : float3(1, 0, 0))) : rootEast;
    const float3 shoreNorth = mode == 2u ? cross(shoreEast, evalUp) : rootNorth;

    float4 outVal = 0.0;
    float e[3] = { 0.0, 0.0, 0.0 };
    float nearestChannel = 1e9, seaAcc = 0.0, maxLand = 1e9;
    float rc[4] = { 0.0, 0.0, 0.0, 0.0 };
    float savedCover = 0.0, savedBar = 0.0;
    Materials savedMat = (Materials)0;

    uint state = mode == 0u ? 0u : 1u, stepIdx = 0u;

    const float exactCrease = faceParams.y / (MESH_BAND_LIMIT * CREASE_MIN_CELL);
    const float beachFreq = faceParams.y / 12.0;
    const double tileStep = (double)(0.5 * k.d) * INV_R;
    const double seaRadius = (double)BEACH.z * INV_R;
    const double scarpRadius = (double)SHORE_BASELINE * INV_R;
    const double rootStep = (double)rootRadius * INV_R;

    [loop] while (state < 5u)
    {
        double3 probeU = baseU;
        if (state == 0u)
        {
            if (stepIdx == 1u) probeU += (double3)t1 * tileStep;
            else if (stepIdx == 2u) probeU += (double3)t2 * tileStep;
            gMaxFrequency = NO_LIMIT;
            gCreaseMaxFrequency = exactCrease;
        }
        else if (state == 1u)
        {
            gMaxFrequency = NO_LIMIT;
            gCreaseMaxFrequency = exactCrease;
        }
        else if (state == 2u || state == 3u)
        {
            const float3 ax1 = mode == 0u ? t1 : shoreEast;
            const float3 ax2 = mode == 0u ? t2 : shoreNorth;
            const double rad = state == 2u ? seaRadius : scarpRadius;
            const float3 dir = stepIdx == 0u ? ax1 : stepIdx == 1u ? -ax1 : stepIdx == 2u ? ax2 : -ax2;
            probeU += (double3)dir * rad;
            gMaxFrequency = beachFreq;
            gCreaseMaxFrequency = beachFreq;
        }
        else // state == 4u (4 root contacts)
        {
            const float3 dir = stepIdx == 0u ? rootEast : stepIdx == 1u ? -rootEast : stepIdx == 2u ? rootNorth : -rootNorth;
            probeU += (double3)dir * rootStep;
            gMaxFrequency = NO_LIMIT;
            gCreaseMaxFrequency = exactCrease;
        }
        gExactLattice = true;
        const float bed = ReliefElevation(probeU);

        if (state == 0u)
        {
            e[stepIdx] = max(bed, TERRAIN_MIN_HEIGHT);
            nearestChannel = min(nearestChannel, gChannelDistance);
            ++stepIdx;
            if (stepIdx >= 3u)
            {
                const float high = max(e[0], max(e[1], e[2])), low = min(e[0], min(e[1], e[2]));
                const float slope = length(float2(e[1] - e[0], e[2] - e[0])) / (0.5 * k.d);
                outVal = float4(e[0], e[1], e[2], nearestChannel < 40.0 + 2.0 * k.d ? 2.0 : 0.0);
                if (ShoreVegetationEnabled() && k.d >= 1.0 && high > 0.0 && low < 6.1 + k.d * slope && slope < BEACH_SLOPE.y)
                {
                    state = 2u; stepIdx = 0u; seaAcc = 0.0; maxLand = 1e9;
                }
                else
                    state = 5u;
            }
        }
        else if (state == 1u)
        {
            const float height = max(bed, TERRAIN_MIN_HEIGHT);
            const float bar = max(gBarMobility, 0.0); // negative: a rocky shore's slope
            // Salt and waves keep every root off a stepped shore's foreshore, as if it were under water.
            const float wet = -gBarMobility > 0.5 * (SHORE_STEP_SLOPE.x + SHORE_STEP_SLOPE.y) && height < 2.0
                ? height + 1.0 : gWaterLevel;
            savedBar = bar;
            outVal = float4(height, wet, 0.0, mode == 1u ? bar : 0.0);
            const bool evalBeach1 = mode == 1u && beachTile && height < BEACH_ROOT_LIMIT;
            const bool evalTrans2 = mode == 2u && height > 0.0 && height >= wet - 0.02;
            state = needRoots ? 4u : 5u;
            stepIdx = 0u;
            if (evalBeach1 || evalTrans2)
            {
                // Shared single GroundMaterials evaluation for Mode 1 coastal root and Mode 2 transport target.
                float3 matNormal = transNormal, matT1 = t1, matT2 = t2;
                float tileSlopeLen = transGrade, localSea = 0.0;
                if (evalBeach1)
                {
                    Candidate kf;
                    MakeCandidate(slice, plane, TileCell(tile, first), kf);
                    matT1 = normalize(Axis(kf.b) - kf.up * dot(kf.up, Axis(kf.b)));
                    matT2 = cross(kf.up, matT1);
                    float4 te;
                    TileCacheLookup(groundKey, te);
                    const float2 sl = float2(te.y - te.x, te.z - te.x) / (0.5 * kf.d);
                    tileSlopeLen = length(sl);
                    localSea = te.w - (te.w >= 2.0 ? 2.0 : 0.0);
                    const float R = faceParams.y;
                    matNormal = FaceLocal(normalize(cross(matT1 * (1.0 + te.y / R) + kf.up * sl.x,
                                                          matT2 * (1.0 + te.z / R) + kf.up * sl.y)));
                }
                else
                {
                    Candidate kf;
                    MakeCandidate(slice, plane, TileCell(tile, first), kf);
                    matT1 = normalize(Axis(kf.b) - kf.up * dot(kf.up, Axis(kf.b)));
                    matT2 = cross(kf.up, matT1);
                }
                const float3 localEvalUp = FaceLocal(evalUp);
                const float3 north = float3(faceX.y, faceY.y, faceZ.y);
                const float sinLat = evalUp.y;
                const float3 pole = north - sinLat * localEvalUp;
                const float3 poleward = (sinLat < 0.0 ? -1.0 : 1.0) * pole * rsqrt(max(dot(pole, pole), 1e-12));
                const float3 matQ = (float3)(k.p + (double3)deltaT + (double3)(evalUp * height) - (double3)detailAnchor.xyz * (double)detailOrigin.w);
                gHeightBlend = 0.0; gMaterialTextures = 0.0; gBedLens = 0.0; gCellSize = k.d;
                savedMat = GroundMaterials(matQ, height, localEvalUp, matNormal, matNormal, sinLat, poleward,
                                           log2(k.d), matT1 * k.d, matT2 * k.d, 0.0, 0.0, 0.0);
                if (evalBeach1)
                {
                    savedMat.sandyShore = WoodyShoreSupport(savedMat, localSea, tileSlopeLen);
                    savedCover = EstablishedShoreCover(ShoreAt(savedMat, height, tileSlopeLen, bar, evalUp));
                    outVal.w = -1.0 - savedCover;
                    if (savedCover > 0.0 && ActiveBeachEnabled() && wet <= 0.0 && height >= 0.0
                        && height <= ActiveBeachTop(savedMat) && savedMat.temperature > 0.0)
                    {
                        state = 3u; stepIdx = 0u; seaAcc = 0.0; maxLand = height + SHORE_BASELINE * BEACH_SLOPE.y;
                    }
                }
                else // evalTrans2
                {
                    savedCover = PlantGround(savedMat);
                    if (ShoreVegetationEnabled())
                    {
                        if (height < BEACH_ROOT_LIMIT && transGrade < BEACH_SLOPE.y)
                        {
                            state = 2u; stepIdx = 0u; seaAcc = 0.0; maxLand = 1e9;
                        }
                        else
                        {
                            savedCover *= EstablishedShoreCover(ShoreAt(savedMat, height, transGrade, bar, evalUp));
                            outVal.w = savedCover;
                            if (height < BEACH_ROOT_LIMIT && ActiveBeachEnabled() && wet <= 0.0 && height >= 0.0
                                && height <= ActiveBeachTop(savedMat) && savedMat.temperature > 0.0)
                            {
                                state = 3u; stepIdx = 0u; seaAcc = 0.0; maxLand = height + SHORE_BASELINE * BEACH_SLOPE.y;
                            }
                        }
                    }
                    else
                        outVal.w = savedCover;
                }
            }
        }
        else if (state == 2u || state == 3u)
        {
            bool stopTransect = false;
            if (bed > maxLand) { seaAcc = 0.0; stopTransect = true; }
            else
            {
                if (gWaterLevel <= 0.0)
                    seaAcc = max(seaAcc, smoothstep(0.01, 0.22, -bed));
                if (maxLand >= 1e8 && seaAcc >= 1.0)
                    stopTransect = true;
            }
            ++stepIdx;
            if (stopTransect || stepIdx >= 4u)
            {
                if (mode == 0u)
                {
                    outVal.w += seaAcc;
                    state = 5u;
                }
                else if (state == 2u) // mode 2 BeachSeaAccess finished
                {
                    savedMat.sandyShore = WoodyShoreSupport(savedMat, seaAcc, transGrade);
                    savedCover *= EstablishedShoreCover(ShoreAt(savedMat, outVal.x, transGrade, savedBar, evalUp));
                    outVal.w = savedCover;
                    if (outVal.x < BEACH_ROOT_LIMIT && ActiveBeachEnabled() && outVal.y <= 0.0 && outVal.x >= 0.0
                        && outVal.x <= ActiveBeachTop(savedMat) && savedMat.temperature > 0.0)
                    {
                        state = 3u; stepIdx = 0u; seaAcc = 0.0; maxLand = outVal.x + SHORE_BASELINE * BEACH_SLOPE.y;
                    }
                    else
                    {
                        state = needRoots ? 4u : 5u; stepIdx = 0u;
                    }
                }
                else // state == 3u (ActiveBeachScarp finished)
                {
                    if (seaAcc >= 0.5) savedCover = 0.0;
                    outVal.w = mode == 1u ? (-1.0 - savedCover) : savedCover;
                    state = needRoots ? 4u : 5u; stepIdx = 0u;
                }
            }
        }
        else // state == 4u (4 root contacts)
        {
            rc[stepIdx] = max(bed, TERRAIN_MIN_HEIGHT) - outVal.x;
            ++stepIdx;
            if (stepIdx >= 4u)
            {
                outVal.z = asfloat(PackRootContacts(rc[0], rc[1], rc[2], rc[3], rootRadius));
                state = 5u;
            }
        }
    }
    if (mode == 0u)
        TileCacheInsertBase(outKey, outVal);
    else
        PlantCacheInsert(outKey, outVal);
}
#endif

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

// The heavy pass for a tile: lean zero-ReliefElevation execution. Any uncached plant/transport exact ground
// emits a full-wave probe job for PlanetPlantGround and defers only this tile to Pass 2.
void PlacePlantTile(uint4 record, uint tileIndex, bool isPass2)
{
    uint fineMask = 0, coarseMask = 0;
    const uint slice = (record.x & 0xFFu) / 4, plane = record.x % 4, first = (record.x >> 8) & 0xFFu;
    const int2 tile = int2(record.yz);
    const float horizon = f16tof32(record.x >> 16);
    const float R = faceParams.y;
    const double3 cam = Double3(camX, camY, camZ);
    Candidate k;
    MakeCandidate(slice, plane, TileCell(tile, first), k);
    // The exact ground at the tile's first cell and half a tile away along its two axes: its slope at the tile's scale,
    // for the decisions.
    const float3 up = k.up, t1 = normalize(Axis(k.b) - up * dot(up, Axis(k.b))), t2 = cross(up, t1);
    const float half = 0.5 * k.d;
    // Lookup tile in persistent tileCache (written by Mode 0 PlanetPlantGround).
    const uint3 groundKey = TileGroundKey(slice, plane, tile, first);
    float4 e;
    uint ownedSlot = NO_GROUND_SLOT;
    uint cachedTileFlag = 0u;
    const bool tileFromCache = TileCacheLookupSlot(groundKey, e, cachedTileFlag, ownedSlot);
    if (!tileFromCache)
    {
#ifdef PLANT_DEFER_EXACT_GROUND
        if (!isPass2)
        {
            EmitPlantProbeJob(uint4(record.x & 0x00FFFFFFu, record.y, record.z, 0u), 0u);
            DeferPlantTile(record, tileIndex);
        }
#endif
        return;
    }
    const float e0 = e.x, e1 = e.y, e2 = e.z;
    if (max(e0, max(e1, e2)) <= 0.0)
    {
        tileCache[TILE_STRIDE_U4 * ownedSlot + 1u].z = 1u;
        uint ignoredFrame;
        cacheFrames.InterlockedMin(4u * ownedSlot, CacheTag(false), ignoredFrame);
        counters.InterlockedAdd(COUNT_EVALUATED * 4, 1u);
        return;
    }
    const float2 slope = float2(e1 - e0, e2 - e0) / half;
    const float3 normal = normalize(cross(t1 * (1.0 + e1 / R) + up * slope.x, t2 * (1.0 + e2 / R) + up * slope.y));
    const float3 upLocal = FaceLocal(up), normalLocal = FaceLocal(normal);
    const float3 q0 = (float3)(k.p + (double3)(up * e0) - (double3)detailAnchor.xyz * (double)detailOrigin.w);
    const bool seasonalCrowns = GeneratedVegetationBank() && SeasonalCrownsEnabled();
    const bool regionalForests = RegionalForestsEnabled();
    const bool layout = GeneratedVegetationBank() && ((uint)detailAnchor.w & WOODLAND_LAYOUT_FLAG) != 0u;
    const bool habitatPacked = (cachedTileFlag & 4u) != 0u;
    const bool appearPacked = habitatPacked && ((cachedTileFlag & 8u) != 0u);

    Materials m = (Materials)0;
    Materials rootSite = (Materials)0;
    Vegetation tileV = (Vegetation)0;
    float bound = 0.0, layoutStrength = 0.0, flowerPatches = 0.0, sunShare = 1.0;
    float2 crownHabitat = 0.0, tropicalClimate = 0.0, community = 0.0;
    bool knownMayGrow = false, beachTile = false, shoreTile = false;
    uint activeMask = 0u;

    if (habitatPacked)
    {
        const uint base = TILE_STRIDE_U4 * ownedSlot;
        const float4 w2 = asfloat(tileCache[base + 2u]);
        const float4 w3 = asfloat(tileCache[base + 3u]);
        const float4 w4 = asfloat(tileCache[base + 4u]);
        const float4 w5 = asfloat(tileCache[base + 5u]);
        const float4 w6 = asfloat(tileCache[base + 6u]);
        const float4 w7 = asfloat(tileCache[base + 7u]);
        const float4 w8 = asfloat(tileCache[base + 8u]);
        const float4 w9 = asfloat(tileCache[base + 9u]);
        const float4 w10 = asfloat(tileCache[base + 10u]);
        const float4 w11 = asfloat(tileCache[base + 11u]);
        const float4 w12 = asfloat(tileCache[base + 12u]);
        const float4 w13 = asfloat(tileCache[base + 13u]);
        tileV.treeless = w2.x; tileV.forest = w2.y; tileV.open = w2.z; tileV.shrubs = w2.w;
        tileV.cold = w3.x; tileV.shrubCold = w3.y; tileV.exposure = w3.z; tileV.able = w3.w;
        tileV.height = w4.x; tileV.conifer = w4.y; tileV.spread = w4.z; tileV.herbs = w4.w;
        tileV.aridity = w5.x; tileV.season = w5.y; tileV.trees = w5.z;
        tileV.layoutDensity = 1.0;
        bound = w5.w;
        rootSite.sandyShore = w6;
        m.temperature = w7.x; m.humidity = w7.y; m.coldSigma = w7.z; m.amplitude = w7.w;
        m.grassAmount = w8.x; m.sandAmount = w8.y; m.soilAmount = w8.z; m.snow = w8.w;
        m.rock = w9.x; m.screeWeight = w9.y; m.beach = w9.z; m.grassSeason = w9.w;
        m.regional = w10.xyz;
        m.local = float3(0.0, 0.0, w10.w);
        m.coldCover = w11.xyz;
        m.shoreBands = float4(w11.w, 0.0, 0.0, 0.0);
        m.sandyShore = rootSite.sandyShore;
        rootSite.temperature = m.temperature; rootSite.rock = m.rock;
        rootSite.beach = m.beach; rootSite.shoreBands = m.shoreBands;
        crownHabitat = w12.xy;
        community = w12.zw;
        tropicalClimate = w13.xy;
        flowerPatches = w13.z;
        layoutStrength = w13.w;
        knownMayGrow = (cachedTileFlag & 2u) != 0u;
        activeMask = knownMayGrow ? (cachedTileFlag >> 16u) : 0u;
        beachTile = (cachedTileFlag & 16u) != 0u;
        shoreTile = (cachedTileFlag & 32u) != 0u;
    }
    else
    {
        const float3 north = float3(faceX.y, faceY.y, faceZ.y);
        const float sinLat = dot(upLocal, north);
        const float3 tangentNorth = north - sinLat * upLocal;
        const float3 poleward = (sinLat < 0.0 ? -1.0 : 1.0) * tangentNorth * rsqrt(max(dot(tangentNorth, tangentNorth), 1e-12));
        gHeightBlend = 0.0;
        gMaterialTextures = 0.0;
        gBedLens = 0.0;
        gCellSize = k.d;
        // No normal across SHORE_BASELINE is available here; the tile's normal is taken at roughly the mesh cell's scale.
        m = GroundMaterials(q0, e0, upLocal, normalLocal, normalLocal, sinLat, poleward, log2(k.d),
                            t1 * k.d, t2 * k.d, 0.0, 0.0, 0.0);
        tileV = VegetationAt(m.temperature, m.humidity, m.coldSigma, m.amplitude, Exposure(up, e0));
        tileV.able = PlantGround(m);
        tileV.herbs *= (GameVegetation()?0.3+0.7*m.grassAmount:m.grassAmount)*(1.0-m.snow);
        bound = PlantBound(k, tileV) * 1.0001;
        const uint plantCellSeed = ((8u + (uint)(SliceOctave(slice) - PLANT_OCTAVES.x) + 16u) * 8u
                                  + (uint)planes[plane].x * 2u + (planes[plane].y > 0 ? 1u : 0u)) * 0x9E3779B9u;
        if (bound > 0.0)
        {
            const float preLimit = bound + PLANT_ACCEPTANCE_MARGIN;
            [unroll] for (uint cIdx = 0u; cIdx < 16u; ++cIdx)
            {
                const int2 cPos = TileCell(tile, cIdx);
                const uint3 preH = Hash(uint3((uint)cPos.x, (uint)cPos.y, plantCellSeed));
                if (float(preH.z >> 8) / 16777216.0 < preLimit)
                    activeMask |= 1u << cIdx;
            }
        }
        if (activeMask == 0u)
        {
            tileCache[TILE_STRIDE_U4 * ownedSlot + 1u].z = 1u;
            uint ignoredFrame;
            cacheFrames.InterlockedMin(4u * ownedSlot, CacheTag(false), ignoredFrame);
            counters.InterlockedAdd(COUNT_EVALUATED * 4, 1u);
            return;
        }
        crownHabitat = seasonalCrowns || layout ? DrylandCrownHabitat(m, tileV) : 0.0;
        layoutStrength = layout ? WoodlandLayoutStrength(crownHabitat,m,tileV,length(slope)) : 0.0;
        // The spare cache word holds river proximity and the tile's local sea access.
        const bool nearChannel = e.w >= 2.0;
        rootSite = m;
        const float localSea = e.w - (nearChannel ? 2.0 : 0.0);
        rootSite.sandyShore = WoodyShoreSupport(m, localSea, length(slope));
        const float low = min(e0, min(e1, e2)) - 2.0 * k.d * max(0.20, length(slope));
        beachTile = ActiveBeachEnabled() && low < BEACH_ROOT_LIMIT;
        shoreTile = ShoreVegetationEnabled() && (nearChannel || beachTile ||
            (rootSite.sandyShore.z > 0.0 && low < 2.7 * rootSite.sandyShore.y));
        if (DiverseVegetation() && GameVegetation())
            tropicalClimate = TropicalFormationClimate(m, tileV);
    }
    // Lazy tile-level appearance fields: evaluated ONCE only when at least one cell survives visibility & fade.
    bool haveAppear = false;

    const double3 p0 = k.p;
    const bool hasWoodland = abs(layoutStrength) >= 0.002;
    float3 tileTransportSweep = 0.0;
    float tileTransportPad = 0.0;
    if (hasWoodland)
    {
        float unusedDensity;
        const float3 tileSeaQ = (float3)(p0 - (double3)detailAnchor.xyz * (double)detailOrigin.w);
        tileTransportSweep = FaceLocal(WoodlandTransport(tileSeaQ, up, layoutStrength, -16.0, false, unusedDensity));
        tileTransportPad = min(0.25 * k.d + 0.15 * length(tileTransportSweep) + 3.0, 24.0);
    }
    bool mayGrow = knownMayGrow;
    uint admittedMask = knownMayGrow ? activeMask : 0u;
    bool deferred = false;
    uint tileMaxGap = 0u, tileFloating = 0u;
    uint scanMask = activeMask;
    [loop] while (scanMask != 0u)
    {
        const uint i = firstbitlow(scanMask);
        scanMask &= scanMask - 1u;
        const int2 cellIdx = TileCell(tile, i);
        if (!MakeCandidate(slice, plane, cellIdx, k))
            continue;
        // On cached non-empty tiles (knownMayGrow), pre-cull off-mesh, city, faded, and frustum-culled cells
        // BEFORE running expensive 3x-PresenceField WoodsAt (100% bit-exact: pixelScale >= 1.0 always).
        const float3 centre = FaceLocal((float3)(k.p - cam)) + float3(camPlane.xy, R + faceParams.z);
        const float2 xy = R * centre.xy / centre.z;
        float drawn = 0.0, unusedHorizon = 0.0, waterLevel = 0.0;
        float3 unusedNormal = 0.0;
        bool meshEvaluated = false;
        if (knownMayGrow)
        {
            if (k.accept >= bound)
                continue;
            if (!MeshElevationAt(xy, drawn, unusedHorizon, unusedNormal, waterLevel))
                continue;
            meshEvaluated = true;
            const float3 prePos = FaceLocal((float3)(k.p + (double3)(k.up * drawn) - cam));
            if (CityPlantBlocked(prePos,k.size) || (k.size > 3.0 && CityCorridor(prePos)))
                continue;
            const float preDist = length(prePos);
            const float preSpanCheck = k.size / (preDist * pixelAngle);
            if (!(preSpanCheck > PLANT_LOD_PIXELS.y || shoreTile))
            {
                const float foldPad = preDist < 700.0 ? 8.0 : 0.0;
                const float preMeshCell = MeshCell(xy);
                const float2 basePixels = PlantPixelRange();
                const float preDistLo = max(preDist - foldPad, 0.1);
                const float preFadeHi = flags & 1u
                    ? step(lerp(basePixels.x, basePixels.y, 0.5), k.size / (preDistLo * pixelAngle)) * step(preMeshCell / k.size, lerp(OBJECT_CELLS.x, OBJECT_CELLS.y, 0.5))
                    : PlantFade(k.size, preDistLo, pixelAngle, preMeshCell);
                const float3 preSweep = (foliageShadowInfo.x > 0.5 && k.size >= 1.0 && preDist < 180.0 + foldPad)
                    ? -lightDir.xyz * min(k.size / max(dot(upLocal, lightDir.xyz), 0.18), 115.0) : 0.0;
                const float preVisRad = 1.25 * k.size + foldPad;
                if (preFadeHi <= (float(k.looks.y & 0xFFu) + 0.5) / 256.0
                    || drawn + foldPad <= 0.0 || drawn + foldPad < waterLevel - 0.02
                    || (!MaybeVisible(prePos - upLocal * foldPad, prePos + upLocal * (k.size + foldPad), preSweep, preVisRad)
                        && !(hasWoodland && MaybeVisible(prePos - upLocal * foldPad, prePos + upLocal * (k.size + foldPad), tileTransportSweep, preVisRad + tileTransportPad))))
                    continue;
            }
        }
        // Where the woods and the shrubs are at its place, on the tile's plane: their fields' finest octave, 8 m, moves by
        // a hundredth of their deviation for the metres the plane strays. Its species, kept or not, before its exact ground.
        Vegetation v = tileV;
        const float3 along = (float3)(k.p - p0);
        const double3 planeFoot = k.p + (double3)(k.up * (e0 + slope.x * dot(along, t1) + slope.y * dot(along, t2)));
        WoodsAt((float3)(planeFoot - (double3)detailAnchor.xyz * (double)detailOrigin.w), log2(k.cell), v);
        GardenCover(CityGarden(FaceLocal((float3)(planeFoot-cam))),v);
        uint species;
        const float chance = min(bound, PlantChance(k, PlantFootprints(v, k.octave), v.spread, species));
        // Record habitat before waterline, distance, mesh support and visibility can affect the draw.
        if (!knownMayGrow && k.accept < chance + PLANT_ACCEPTANCE_MARGIN)
        {
            mayGrow = true;
            admittedMask |= 1u << i;
        }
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
        // mesh, which slides under the near plants by metres on mountains.
        if (!meshEvaluated && !MeshElevationAt(xy, drawn, unusedHorizon, unusedNormal, waterLevel))
            continue;
        float e = drawn;
        float3 pos = FaceLocal((float3)(k.p + (double3)(k.up * e) - cam));
        if(CityPlantBlocked(pos,k.size)||(k.size>3.0&&CityCorridor(pos)))continue;
        float span = k.size / (length(pos) * pixelAngle);
        const float preSpan = span;
        const bool wantRoots = rooted && preSpan > 192.0;
        const uint3 basePlantKey = groundKey | uint3(0u, 0u, (1u << 11u) | (i << 12u));
        const uint3 plantKey = basePlantKey | uint3(0u, 0u, wantRoots ? (1u << 18u) : 0u);
        const bool usedExact = span > PLANT_LOD_PIXELS.y || shoreTile;
        float4 exact = 0.0;
        if (usedExact)
        {
            if (!PlantCacheLookup(plantKey, exact, !isPass2))
            {
#ifdef PLANT_DEFER_EXACT_GROUND
                if (!isPass2)
                {
                    const uint hdr = (slice * 4u + plane) | (first << 8u) | (i << 16u)
                                   | (wantRoots ? (1u << 20u) : 0u)
                                   | (beachTile ? (1u << 21u) : 0u) | (1u << 24u);
                    EmitPlantProbeJob(uint4(hdr, (uint)tile.x, (uint)tile.y, asuint(rootRadius)), 0u);
                    deferred = true;
                    // Also enqueue any missing woodland transport target for this cell so dryland tiles finish in 1 probe round!
                    if (abs(layoutStrength) >= 0.002)
                    {
                        ObjectInstance dummy = (ObjectInstance)0;
                        dummy.size = k.size;
                        dummy.axisY.y = species == BROADLEAF ? v.spread : 1.0;
                        dummy.seed = plantSeed;
                        float dummyGap = 0.0;
                        bool dummyMoved = false;
                        TransportWoodlandPlant(k, species, layoutStrength, k.accept / max(chance, 1e-10),
                            slice, plane, tile, first, i, basePlantKey, t1, t2, false, true, dummy, dummyGap, dummyMoved);
                    }
                    continue; // keep scanning remaining cells of this tile to emit all misses in Pass 1
                }
#endif
                // Ultra-rare Pass 2 hash collision fallback: keep mesh elevation.
                exact = float4(drawn, waterLevel, 0.0, 0.0);
            }
            float cover = 1.0;
            [branch] if (shoreTile)
                cover = exact.w < 0.0 ? -1.0 - exact.w
                    : EstablishedShoreCover(ShoreAt(rootSite, exact.x, length(slope), exact.w, k.up));
            if (shoreTile && k.accept >= chance * cover)
                continue;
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
        const float visRadius = 1.25 * k.size;
        const bool sourceVisible = MaybeVisible(pos, pos + upLocal * k.size, plantShadowSweep, visRadius);
        if (fade <= (float(k.looks.y & 0xFFu) + 0.5) / 256.0 || e <= 0.0 || e < waterLevel - 0.02
            || (!sourceVisible && !(hasWoodland && MaybeVisible(pos, pos + upLocal * k.size, tileTransportSweep, visRadius + tileTransportPad))))
            continue;
        if (usedExact && wantRoots && exact.z != 0.0)
        {
            const uint detailed = asuint(exact.z);
            const float share = smoothstep(192.0, 384.0, preSpan);
            rootContacts = PackRootContacts(lerp(de, RootContactValue(detailed, 0u, rootRadius), share),
                lerp(-de, RootContactValue(detailed, 7u, rootRadius), share),
                lerp(dn, RootContactValue(detailed, 14u, rootRadius), share),
                lerp(-dn, RootContactValue(detailed, 21u, rootRadius), share), rootRadius);
        }
        // Its foot in the ground, 3 % of its height; its trunk goes on below, to 0.15 of its whole height, whatever its
        // fade (PlanetFoliageMeshVertex.hlsl), and to a quarter of the mesh's cell there: deeper than the gap to the ground the mesh
        // draws, which grows with its cells (measured: none floats by half a pixel, tools/banc_vegetation.py tests).
        const float burial = max(0.15 * k.size, 0.25 * meshCell);
        float gap = (undeformedE - drawn - burial - 0.03 * k.size) / (length(pos) * pixelAngle); // px, > 0: floating
        if (!haveAppear)
        {
            haveAppear = true;
            sunShare = SunAboveHorizon(dot(upLocal, lightDir.xyz), horizon, 0.0);
            if (DiverseVegetation() && !appearPacked)
            {
                community = Fbm3(q0, log2(2048.0), log2(512.0), log2(k.d), 0.6, 83u).xy;
                if (k.d < 4.0 && tileV.herbs * tileV.able > 0.0)
                    flowerPatches = Fbm3(q0, 4.0, 2.0, log2(k.d), 0.53, 619u).x;
            }
        }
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
        bool moved = false;
        [branch] if (hasWoodland && !GroundPlant(o)) {
            const uint3 sourceKey = groundKey | uint3(0u,0u,(1u<<11u) | (i<<12u));
            if (TransportWoodlandPlant(k,species,layoutStrength,k.accept/max(chance,1e-10),
                                       slice,plane,tile,first,i,sourceKey,t1,t2,isPass2,sourceVisible,o,gap,moved))
            {
                deferred = true;
                continue;
            }
        }
        if (deferred)
            continue;
        if (hasWoodland)
        {
            if (!moved && !sourceVisible)
                continue;
            if (moved)
            {
                const float3 movedSweep = (foliageShadowInfo.x > 0.5 && k.size >= 1.0 && length(o.pos) < 180.0)
                    ? -lightDir.xyz * min(k.size / max(dot(upLocal, lightDir.xyz), 0.18), 115.0) : 0.0;
                if (!MaybeVisible(o.pos, o.pos + upLocal * k.size, movedSweep, visRadius))
                    continue;
            }
        }
        float2 crownShape = GroundPlant(o) ? 1.0 : ColdWoodyShape(m.coldCover, species==SHRUB);
        if (species==BROADLEAF && any(v.tropical>0.0))
            crownShape *= float2(TropicalCrownWidth(v.tropical), TropicalTreeHeight(v.tropical,o.size/max(v.height,0.01)));
        [branch] if (any(crownShape!=1.0))
            ShapeWoodyPlant(k,species,crownShape.x,crownShape.y,o);
        tileMaxGap = max(tileMaxGap, (uint)(max(gap,0.0)*100.0));
        if (gap>0.5) ++tileFloating;
        if (CanopyHandoffEnabled() && fade<1.0)
            o.albedo.x=StoreCrownAdmission(o.albedo.x,CrownAdmission(fade,(float(k.looks.y&255u)+0.5)/256.0));
        uint scratchSlot = 0u;
        counters.InterlockedAdd(PLANT_SCRATCH_COUNT * 4u, 1u, scratchSlot);
        if (scratchSlot < PLANT_SCRATCH_CAPACITY)
        {
            PlantScratchEntry entry;
            entry.inst = o;
            entry.meta = (tileIndex & 0x7FFFFu) | (i << 19u) | (coarse ? (1u << 23u) : 0u) | (isPass2 ? (1u << 24u) : 0u);
            entry.pad = uint3(0u, 0u, 0u);
            stablePlantScratch[scratchSlot] = entry;
            if (coarse) coarseMask |= 1u << i; else fineMask |= 1u << i;
        }
    }
#ifdef PLANT_DEFER_EXACT_GROUND
    if (deferred)
    {
        DeferPlantTile(record, tileIndex);
        return;
    }
#endif
    const uint finalFlag = (!mayGrow ? 1u : (2u | (admittedMask << 16u)))
                         | 4u | ((appearPacked || haveAppear) ? 8u : 0u)
                         | (beachTile ? 16u : 0u) | (shoreTile ? 32u : 0u);
    const uint base = TILE_STRIDE_U4 * ownedSlot;
    if (!habitatPacked)
    {
        tileCache[base + 2u] = asuint(float4(tileV.treeless, tileV.forest, tileV.open, tileV.shrubs));
        tileCache[base + 3u] = asuint(float4(tileV.cold, tileV.shrubCold, tileV.exposure, tileV.able));
        tileCache[base + 4u] = asuint(float4(tileV.height, tileV.conifer, tileV.spread, tileV.herbs));
        tileCache[base + 5u] = asuint(float4(tileV.aridity, tileV.season, tileV.trees, bound));
        tileCache[base + 6u] = asuint(rootSite.sandyShore);
        tileCache[base + 7u] = asuint(float4(m.temperature, m.humidity, m.coldSigma, m.amplitude));
        tileCache[base + 8u] = asuint(float4(m.grassAmount, m.sandAmount, m.soilAmount, m.snow));
        tileCache[base + 9u] = asuint(float4(m.rock, m.screeWeight, m.beach, m.grassSeason));
        tileCache[base + 10u] = asuint(float4(m.regional.x, m.regional.y, m.regional.z, m.local.z));
        tileCache[base + 11u] = asuint(float4(m.coldCover.x, m.coldCover.y, m.coldCover.z, m.shoreBands.x));
        tileCache[base + 12u] = asuint(float4(crownHabitat.x, crownHabitat.y, community.x, community.y));
        tileCache[base + 13u] = asuint(float4(tropicalClimate.x, tropicalClimate.y, flowerPatches, layoutStrength));
        tileCache[base + 1u].z = finalFlag;
        if ((finalFlag & 1u) != 0u)
        {
            uint ignoredFrame;
            cacheFrames.InterlockedMin(4u * ownedSlot, CacheTag(false), ignoredFrame);
        }
    }
    else if (!appearPacked && haveAppear)
    {
        tileCache[base + 12u].zw = asuint(community);
        tileCache[base + 13u].z = asuint(flowerPatches);
        tileCache[base + 1u].z = finalFlag;
    }
    counters.InterlockedAdd(COUNT_EVALUATED * 4, 1u);
    if (tileMaxGap > 0u) counters.InterlockedMax(PLANT_GAP * 4, tileMaxGap);
    if (tileFloating > 0u) counters.InterlockedAdd(PLANT_FLOATING * 4, tileFloating);
    stableMasks[tileIndex] = uint2(fineMask | (isPass2 ? 0x10000u : 0u), coarseMask);
    stableValues[tileIndex] = uint2(countbits(fineMask), countbits(coarseMask));
}

#endif
