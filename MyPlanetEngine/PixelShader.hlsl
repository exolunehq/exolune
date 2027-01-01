// The channel rung's queries list their rivers' nodes by wave (Erosion.hlsli); the whole relief's do not, its helper
// lanes feeding the ocean's derivatives.
#define EROSION_WAVE_LIST
#define SURF_ZONE
#define TERRAIN_BELOW_ATMOSPHERE
#include "Planet.hlsli"
#include "EmLight.hlsli"
#include "PlanetSettings.hlsli"
#include "Atmosphere.hlsli"
#include "SurfaceLighting.hlsli"
#define PIXEL_SLOPE_LUT
#include "Materials.hlsli"
#include "BeachSediment.hlsli"
#ifdef PIXEL_NEAR_DETAIL
#include "ShingleRelief.hlsli"
#endif
#include "Shadows.hlsli"
#include "Objects.hlsli"
#include "WoodlandTerrainHandoff.hlsli"
#include "TreeCanopySeason.hlsli"
#include "FilteredVegetation.hlsli"
#include "Meadow.hlsli"
#include "HabitatReview.hlsli"
#include "ForestColumns.hlsli"
#include "Sea.hlsli"
static const float SHORE_VEIL_DEPTH = 0.12; // the water whose bed still shows through as wet ground (m)
#include "Moss.hlsli"
#define RELIEF_PIXEL
#include "Relief.hlsli"

#ifdef PIXEL_DIAGNOSTIC
// The colours below are reflectances written in sRGB, as picked on screen: converted to linear light.
float3 SrgbToLinear(float3 c)
{
    return c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4);
}

#include "Tectonics.hlsli"
#endif

// ---------------------------------------------------------------------------------------------
// Spline normals (docs/spec-normales-spline.md): the cubic B-spline surface through the vertices, from the
// positions of the 4 x 4 nearest ones. It does not depend on where the sliding vertices fall.
// ---------------------------------------------------------------------------------------------

#include "TerrainNormals.hlsli"

// Reconstruct stage relative to the local water level before interpolation.
// Absolute kilometre-scale heights lose the millimetre differences between neighbouring screen pixels.
float3 BedSlopeMoment(uint id, float stageOrigin)
{
    const FaceVertex v = splineVertices[id];
    const float wet = v.water.w > 0.0 && v.waterDepth > 0.0 ? saturate(v.waterCoverage) : 0.0;
    return float3(wet, wet * (v.water.w - stageOrigin), wet > 0.0 ? v.waterDepth : 0.0);
}

float3 BedSlopeSample(float2 xy, float stageOrigin, float centreDepth)
{
    uint4 ids;
    float2 t;
    if (!MeshCell(xy, ids, t)) return float3(1.0, 0.0, centreDepth);
    const float3 m = lerp(lerp(BedSlopeMoment(ids.x, stageOrigin), BedSlopeMoment(ids.y, stageOrigin), t.x),
                          lerp(BedSlopeMoment(ids.z, stageOrigin), BedSlopeMoment(ids.w, stageOrigin), t.x), t.y);
    return m.x > 0.01 ? float3(1.0, m.yz / m.x) : 0.0;
}

void InlandOpticalSlopes(float3 up, float cell, float level, float depth, float footprint, float3 dx, float3 dy,
                         inout float2 depthStep, inout float2 levelStep)
{
    const float weight = 1.0 - smoothstep(0.25, 1.0, footprint);
    [branch] if (weight <= 0.0 || up.z <= 0.0) return;
    const float2 xy = up.xy * (faceParams.y / up.z);
    const float span = max(0.75, cell);
    const float3 east = BedSlopeSample(xy + float2(span, 0), level, depth);
    const float3 west = BedSlopeSample(xy - float2(span, 0), level, depth);
    const float3 north = BedSlopeSample(xy + float2(0, span), level, depth);
    const float3 south = BedSlopeSample(xy - float2(0, span), level, depth);
    // A dry neighbour has zero water depth. Only wet samples participate in the stage gradient.
    const float2 bed = float2(east.z - west.z, north.z - south.z) / (2.0 * span);
    const float2 stage = float2((east.y - west.y) / max(east.x + west.x, 1.0),
                                (north.y - south.y) / max(north.x + south.x, 1.0)) / span;
    const float2 u = float2(dot(dx, faceX.xyz), dot(dx, faceY.xyz));
    const float2 v = float2(dot(dy, faceX.xyz), dot(dy, faceY.xyz));
    depthStep = lerp(depthStep, float2(dot(bed, u), dot(bed, v)), weight);
    levelStep = lerp(levelStep, float2(dot(stage, u), dot(stage, v)), weight);
}

bool FineCoverHeight(float2 index, int cells, out float height)
{
    const int2 c = (int2)floor(index);
    const float2 t = index - c;
    const int row = cells + 1, at = c.y * row + c.x;
    const float4 a = fineNormals[at].terrain, b = fineNormals[at + 1].terrain;
    const float4 d = fineNormals[at + row].terrain, e = fineNormals[at + row + 1].terrain;
    height = lerp(lerp(a.w, b.w, t.x), lerp(d.w, e.w, t.x), t.y);
    return dot(a.xyz, a.xyz) > 0.0 && dot(b.xyz, b.xyz) > 0.0 && dot(d.xyz, d.xyz) > 0.0 && dot(e.xyz, e.xyz) > 0.0;
}

// Read the same physical slope support as the shore, from the existing fine heights.
// Fade out before the support touches the fine window's edge.
float FineCoverNormal(float3 up, float elevation, float cellSize, out float3 normal)
{
    normal = up;
    const int cells = (int)(faceParams.w * ringParams.w);
    const float2 xy = up.xy * (faceParams.y / up.z);
    const float2 index = FineGridIndex(xy - MeshOffset());
    const float span = SHORE_BASELINE / cellSize;
    const float2 edge = min(index, cells - index);
    const float weight = smoothstep(span + 1.0, span + 3.0, min(edge.x, edge.y));
    if (weight <= 0.0)
        return 0.0;
    float px, mx, py, my;
    const bool east = FineCoverHeight(index + float2(span, 0.0), cells, px);
    const bool west = FineCoverHeight(index - float2(span, 0.0), cells, mx);
    const bool north = FineCoverHeight(index + float2(0.0, span), cells, py);
    const bool south = FineCoverHeight(index - float2(0.0, span), cells, my);
    if (!(east && west && north && south))
        return 0.0;
    const float2 slope = float2(px - mx, py - my) / (2.0 * SHORE_BASELINE);
    const float stretch = up.z * (1.0 + elevation / faceParams.y);
    const float3 du = stretch * (float3(1.0, 0.0, 0.0) - up.x * up) + slope.x * up;
    const float3 dv = stretch * (float3(0.0, 1.0, 0.0) - up.y * up) + slope.y * up;
    normal = normalize(cross(du, dv));
    return weight;
}

// ---------------------------------------------------------------------------------------------
// Materials (docs/log/spec-rendu.md, step C): a simple climate picks the ground, noises break every border.
// ---------------------------------------------------------------------------------------------

struct Ground
{
    float3 albedo;      // linear reflectance
    float  detailScale; // lighting grain softened by snow and sand
    float3 slope;       // the close-up textures' slope, face-local, in the plane of the surface
    float  cavity;      // factor on the sky's light
    float  diagnostic;  // the weight the diagnostic view shows (MYPLANETENGINE_VIEW), 0 to 1
    float  under;       // the share of the ground under the plants' crowns: their shade on it
    float  canopy;      // the share of the pixel the canopy beyond the objects covers, seen from the camera
    float  nearer;      // how much nearer the camera than the ground the canopy is met, on average over the pixel (m)
    float3 canopyAlbedo, canopySkyAlbedo;
    float4 surface;     // x: base roughness [0.08..0.95], y: wetness [0..1], z: snow [0..1], w: macro exposure [-1..1]
    float  treesDrawn;  // fraction of local canopy represented by drawn casters (for unbiased Komorebi shadow blend)
    float  tileWeight;  // review channel for the optical handover
    float2 snowState;   // x: wind-slab/melt-freeze crust [0..1], y: clean snow [0..1]
};

// The view of the pixel, for the plants the objects draw (Vegetation.hlsli): its distance (m), its angle (rad), the
// cosine of its ray to the vertical. Set by PSMain.
static float3 gPlantView = float3(0.0, 1.0, 1.0);
static float3 gRay = float3(0.0, 0.0, -1.0); // the view ray, face-local

static const float3 ALBEDO_LUMINANCE = float3(0.2126, 0.7152, 0.0722);

float3 WithAlbedoChroma(float3 albedo, float chroma)
{
    const float luminance = dot(albedo, ALBEDO_LUMINANCE);
    return lerp(luminance.xxx, albedo, chroma);
}

#ifdef PIXEL_NEAR_DETAIL
// Below the mesh bandwidth a visible pebble still shifts along the view ray.
// Reproject only the height left after rasterization. Limit grazing offsets and use the original pixel footprint.
float3 ShingleGrainPoint(float3 q, float3 up, float3 normal, float angle, float cell, float footprint,
                         float cover, float meshHeight, float coarse)
{
    const float incidence = -dot(gRay, normal);
    const float visible = smoothstep(0.030, 0.11, cell) * (1.0 - smoothstep(0.035, 0.095, footprint))
                        * smoothstep(0.06, 0.26, incidence);
    [branch] if (((uint)detailAnchor.w & SHINGLE_RELIEF_FLAG) == 0u || cover * visible <= 0.001) return q;

    const float3 ray = PlanetDirection(gRay);
    const float3 n = PlanetDirection(normal), u = PlanetDirection(up);
    const float vertical = dot(u, n);
    float3 tangent = -(ray + incidence * n) * vertical / max(incidence, 0.28) - (u - vertical * n);
    const float length2 = dot(tangent, tangent);
    [branch] if (length2 < 0.01) return q;
    tangent *= rsqrt(max(1.0, length2 * 0.25)); // at most two metres sideways per metre of height
    const float tile = TILES[MATERIAL_COBBLE];
    const float lod = clamp(MATERIAL_LAST_MIP + log2(max(footprint, 1e-5) / tile), 0.0, MATERIAL_LAST_MIP);
    const float height = GeneratedTextureOriented(MATERIAL_COBBLE, tile, MATERIAL_FINE + MATERIAL_SCREE,
        q, 0.0, 0.0, n, u, angle, false, false, lod, ShingleSizeRange(coarse)).relief;
    return q + tangent * (visible * (cover * ShingleSurfaceHeight(height, coarse) - meshHeight));
}
#endif

// q: planet point from the anchor; up, normal, shoreNormal: face-local; sinLat: sine of the latitude; poleward: the
// tangent direction towards the nearer pole, face-local; pixel: log2 of the pixel size (m).
Ground GroundAt(float3 q, float elevation, float3 up, float3 normal, float3 shoreNormal, float sinLat, float3 poleward, float pixel,
               float3 dqdx, float3 dqdy, float3 geology, float volcanic, float slopeSpread, float elevationSpread,
               float cellSize, float footprint, float inlandWet, float waterCoverage, float3 mobileBank, float2 shoreHeight, float shingleHeight)
{
    const Materials m = GroundMaterials(q, elevation, up, normal, shoreNormal, sinLat, poleward, pixel, dqdx, dqdy, slopeSpread,
                                        elevationSpread, 0.0, geology.x); // gMesh* and gStrata* set by PSMain

    // Vegetation (docs/recherche-vegetation.md): the plants' canopy over the open land, below.
    Vegetation v = VegetationAt(m.temperature, m.humidity, m.coldSigma, m.amplitude, Exposure(PlanetDirection(up), elevation, elevationSpread));
    const float grade = SlopeOf(dot(shoreNormal, up));
    ShoreHabitat shore = ShoreAt(m, shoreHeight.x, grade, mobileBank.x, PlanetDirection(up), shoreHeight.y);
    shore.bar = shore.bar * (1.0 - mobileBank.z) + mobileBank.y * RiverBarSupport(m, grade);
    v.able = PlantGround(m) * EstablishedShoreCover(shore);
    v.herbs *= (GameVegetation()?0.3+0.7*m.grassAmount:m.grassAmount)*(1.0-m.snow);
    float3 sourceView=float3(gPlantView.x,gPlantView.z,0.0);
    float woodlandLayoutStrength = 0.0;
    // Where neither trees nor shrubs can grow, nor root, their fields change nothing (TreesHere, ShrubsHere): not computed.
    [branch]
    if (v.able > 0.0 && (v.trees > 0.0 || v.shrubs * v.shrubCold > 0.0))
        WoodlandTerrainHandoff(q,pixel,m,elevation,grade,gRay*gPlantView.x,up,v,sourceView,woodlandLayoutStrength);
    const float4 gardenSite=MeadowSite(gRay*gPlantView.x);
    GardenCover(gardenSite,v);
    const float trees = TreesHere(v), shrubs = ShrubsHere(v);
    const bool wooded = v.trees * v.cold * v.able > 0.0;
    float3 slabs = 0.0, depth = 0.0;
    const float treePixelAngle = gPlantView.y * ForestPixelScale(sourceView.z,sourceView.x,sourceView.y);
    const float treesDrawn = wooded ? PlantsDrawn(v.height, sourceView.x, treePixelAngle, cellSize, slabs, depth) : 0.0;
    slabs = TropicalSlabHeights(v,slabs);
    const float floorTrees = WoodlandFloorCover(v,sourceView.z,trees,treesDrawn);
    // Compute unresolved tree/shrub cover before FilterStand so zero-cover layers skip Texture3D fetches.
#ifdef PIXEL_DIAGNOSTIC
    float3 shrubSlabs = SHRUB_HEIGHT, shrubDepth;
    const float shrubsDrawn = shrubs > 0.0 ? PlantsDrawn(SHRUB_HEIGHT, sourceView.x, gPlantView.y, cellSize, shrubSlabs, shrubDepth) : 0.0;
    shrubSlabs *= ShrubClimateMeanHeight(ShrubClimate(v, m.temperature));
#else
    const float shrubsDrawn = shrubs > 0.0 ? PlantsDrawnOnly(SHRUB_HEIGHT, sourceView.x, gPlantView.y, cellSize) : 0.0;
#endif
    float shrubsFar = 1.0 - pow(saturate(1.0 - shrubs), 1.0 - shrubsDrawn);
    const float seenAngle = max(gPlantView.z, 0.2), rayAngle = max(gPlantView.z, 0.05);
    const float3 ray = gRay.x * faceX.xyz + gRay.y * faceY.xyz + gRay.z * faceZ.xyz; // planet frame, as q
    const float3 level = (ray + gPlantView.z * (up.x * faceX.xyz + up.y * faceY.xyz + up.z * faceZ.xyz)) / rayAngle; // per m of height
    float treesFar = 0.0, treesThrough = 1.0, hit = 0.0, hitHeight = 0.0;
    float3 hitAt = 0.0;
    ForestRay tileRay=(ForestRay)0;
    float tileWeight=0.0;
#if !defined(PIXEL_FAR_TERRAIN) && !defined(PIXEL_MID_TERRAIN)
    if (forestChart.y!=0 && wooded && treesDrawn<0.7 && trees>0.35 && gPlantView.z>0.05 &&
        gPlantView.x>320.0 && gPlantView.x<1350.0) {
        float confidence;
        const float2 foot=ForestAxes(PlanetDirection(up))*faceParams.y;
        tileRay=IntegrateForestTiles(q,foot,elevation,level,seenAngle,1.0-treesDrawn,confidence);
        tileWeight=confidence*smoothstep(320.0,520.0,gPlantView.x)*(1.0-smoothstep(1100.0,1350.0,gPlantView.x))
                  *smoothstep(0.35,0.65,trees)*smoothstep(0.05,0.23,gPlantView.z)*(1.0-smoothstep(0.35,0.70,treesDrawn));
    }
#endif
    if (wooded && treesDrawn < 1.0 && tileWeight<1.0)
    {
        // The woods at the middle slab's foot, seen at its distance from q; the top slab's the same, the low one's between
        // it and q's. Where the slabs' feet lie within the pixel, q's for all.
        const float shift = slabs.y / rayAngle;
        float middle = trees;
        if (shift > footprint)
        {
            Vegetation slab = v;
            slab.shrubs = 0.0;
            PlacedTreesOnlyAt(q - level * slabs.y, max(pixel, log2(shift)), m, elevation, grade, slab, woodlandLayoutStrength);
            middle = TreesHere(slab)*gardenSite.w;
        }
        const float3 woods = float3(middle, middle, lerp(trees, middle, slabs.z / max(slabs.y, 1e-3)));
        [unroll]
        for (int i = 0; i < 3; ++i)
        {
            const float z = slabs[i];
            const float3 at = q - level * z;
            const float far = 1.0 - pow(saturate(1.0 - woods[i]), 1.0 - treesDrawn);
            const float through = pow(saturate(1.0 - far), depth[i] / seenAngle);
            const float w = treesThrough * (1.0 - through);
            hit += w;
            hitHeight += w * z;
            hitAt += w * at;
            treesThrough *= through;
            treesFar += far * depth[i];
        }
    }
    if (tileWeight>0.0) {
        treesThrough=lerp(treesThrough,tileRay.through,tileWeight);
        treesFar=lerp(treesFar,tileRay.cover,tileWeight);
        hit=1.0-treesThrough;
        hitHeight=lerp(hitHeight,tileRay.height,tileWeight);
        hitAt=lerp(hitAt,tileRay.moment,tileWeight);
    }
    float3 color = GardenSubstrate(VegetatedGroundColor(m,v), m, gardenSite);
    const float litterCover = TEXTURE_DETAIL * ForestLitterCover(v);
#if defined(PIXEL_FAR_TERRAIN) || defined(PIXEL_MID_TERRAIN)
    const float litterDetail = 0.0;
    Texture litter = FlatTexture();
#else
    const float litterDetail = litterCover * (1.0 - smoothstep(TILES[MATERIAL_LITTER], 2.0 * TILES[MATERIAL_LITTER], footprint));
    Texture litter = FlatTexture();
    [branch] if (litterDetail > 0.0 && m.snow < 1.0)
        litter = GeneratedTexture(MATERIAL_LITTER, TILES[MATERIAL_LITTER], MATERIAL_FINE + MATERIAL_SAND,
            q, dqdx, dqdy, PlanetDirection(normal), PlanetDirection(up), 8.0 * m.regional.z, false);
#endif
    const float3 soilDetail = lerp(1.0, m.grass.color, m.grassAmount) * lerp(1.0, m.sand.color, m.sandAmount)
                            * lerp(1.0, m.soil.color, m.soilAmount);
    color *= lerp(soilDetail, litter.color, litterDetail);
    // On fresh volcanic ground (Volcanoes.hlsli), the soil gives way to ash and scoria, dark grey, under their textures.
    const float3 ash = VOLCANIC_ASH * lerp(1.0, m.sand.color, m.sandAmount) * lerp(1.0, m.soil.color, m.soilAmount);
    color = lerp(color, ash, VOLCANIC_COVER * volcanic);

    // The diffuse colours belong to the cover. Pixel size filters their detail and coverage.
    const float paletteWeight = TEXTURE_DETAIL;
    const float3 rockColor = RockColor(geology, m.humidity) * (1.0 + 0.7 * m.local.z);
    const float mineralCover = saturate(lerp(m.screeWeight, 1.0, m.rock));
    const float mixedCover = 4.0 * mineralCover * (1.0 - mineralCover);
    const float weathering = smoothstep(0.24, 0.70, m.humidity);
    const float dryness = 1.0 - smoothstep(0.25, 1.1, v.aridity);
    const bool filtered=CanopyHandoffEnabled();
    FilteredStand stand=(FilteredStand)0;
    float3 leafPhase=0.0;
    const bool needTreeSun = treesFar > 0.0 || treesThrough < 1.0;
    const bool needShrubSun = shrubsFar > 0.0;
    const bool needStandTrees = needTreeSun || v.lightTrees > 0.0;
    const bool needStandShrubs = needShrubSun || v.lightShrubs > 0.0;
    [branch] if (filtered) stand=FilterStand(m,v,PlanetDirection(up),elevation,footprint,gPlantView.z,needStandTrees,needStandShrubs,needTreeSun,needShrubSun);
    else leafPhase=UnresolvedTreeSeason(m,v,PlanetDirection(up),elevation,exp2(pixel));
    const float under=filtered?FilteredShelter(v,stand):GroundLightCover(v)*(1.0-leafPhase.x);
    const float3 bedrock = WithAlbedoChroma(rockColor, 1.0 - paletteWeight * lerp(0.20, 0.37, weathering));
    const float3 dust = WithAlbedoChroma(rockColor, 1.0 - 0.50 * paletteWeight);
    const float openDust = (0.08 + 0.14 * dryness) * (1.0 - under);
    color = lerp(color, 0.58 * dust, paletteWeight * openDust);
    const float rockTexture = paletteWeight * smoothstep(0.02, 0.14, m.rockAll);
    const float3 rockAlbedo = bedrock * lerp(1.0, m.stone.color, rockTexture);
    // Coastal rock belts (docs/recherche-cotes.md step 2): dark maritime lichen & intertidal algae.
    const float rockLuma = dot(m.stone.color, ALBEDO_LUMINANCE);
    const float3 algaeAlbedo = float3(0.045, 0.058, 0.022) * lerp(0.8, 1.2, rockLuma);
    const float3 lichenAlbedo = float3(0.038, 0.040, 0.036) * lerp(0.75, 1.25, rockLuma);
    float3 coastRockAlbedo = lerp(rockAlbedo, lichenAlbedo, 0.72 * m.shoreBands.w);
    coastRockAlbedo = lerp(coastRockAlbedo, algaeAlbedo, 0.78 * m.shoreBands.z);
    // Where soil blankets the bedrock, it also dilutes the loose fragments.
    // The scree texture varies the mix within the luminance of its constituents.
    const float3 fragments = WithAlbedoChroma(rockAlbedo, 1.0 - 0.25 * paletteWeight);
    const float baseFragmentShare = lerp(0.28, 0.58, smoothstep(0.0, 0.25, m.rock));
    const float fragmentShare = saturate(baseFragmentShare + 0.40 * paletteWeight * (dot(m.scree.color, ALBEDO_LUMINANCE) - 1.0));
    const float3 screeAlbedo = lerp(color, fragments, fragmentShare);
    color = lerp(lerp(color, screeAlbedo, m.screeWeight), coastRockAlbedo, m.rock);

#if defined(PIXEL_DRY_RING) || defined(PIXEL_DRY_SURFACE)
    const float beachCover = 0.0;
    const float2 sediment = 0.0;
    Texture pebbles = FlatTexture();
#else
    const float beachCover = MarineSedimentCover(m, shore);
    const float3 localSand = lerp(float3(0.50, 0.42, 0.30), VOLCANIC_ASH, volcanic);
    const float3 sandGrain = lerp(1.0, m.sand.color, m.sandAmount);
    float2 sediment = 0.0;
    Texture pebbles = FlatTexture();
    [branch] if (beachCover > 0.0) {
        sediment = BeachSedimentMix(geology.x, volcanic, m.local.y, m.sandyShore.w, grade);
        [branch] if (sediment.y * beachCover > 0.001) {
            const float3 planetUp = PlanetDirection(up);
            const float3 seaLevelPoint = q - planetUp * elevation;
            const float coarse = ((uint)detailAnchor.w & SHINGLE_SORTING_FLAG) != 0u ?
                ShingleCoarseShare(seaLevelPoint, elevation, m.sandyShore.x, m.sandyShore.y, pixel) : -1.0;
            const float resolved = ShingleStoneDetail(coarse, dqdx, dqdy);
#if !defined(PIXEL_FAR_TERRAIN) && !defined(PIXEL_MID_TERRAIN)
            [branch] if (TEXTURE_DETAIL > 0.0 && resolved > 0.0 && footprint < 2.0 * TILES[MATERIAL_COBBLE]) {
                const float angle = coarse < 0.0 ? 8.0 * m.regional.x : 0.0;
                float3 grainPoint = q;
#ifdef PIXEL_NEAR_DETAIL
                const float exposed = ExposedShingle(sediment.y * beachCover, m.snow, waterCoverage, elevation);
                grainPoint = ShingleGrainPoint(q, up, normal, angle, cellSize, footprint, exposed, shingleHeight, coarse);
#endif
                pebbles = GeneratedTextureOriented(MATERIAL_COBBLE, TILES[MATERIAL_COBBLE], MATERIAL_FINE + MATERIAL_SCREE,
                    grainPoint, dqdx, dqdy, PlanetDirection(normal), planetUp, angle, false, false, -1.0, ShingleSizeRange(coarse));
            }
#endif
            if (coarse >= 0.0) {
                GradeShingle(pebbles, coarse, resolved * saturate(TEXTURE_DETAIL), ShingleMatrixFactor(localSand), sandGrain);
                pebbles.color *= ShingleGravelTone(seaLevelPoint, pixel, coarse);
            }
        }
    }
    const float3 sand = BeachSedimentColor(localSand, sediment, sandGrain, pebbles.color);
    [branch] if (shore.dune + shore.bar > 0.0)
    {
        float3 grain = 1.0;
#if !defined(PIXEL_FAR_TERRAIN) && !defined(PIXEL_MID_TERRAIN)
        [branch] if (shore.bar > 0.01 && TEXTURE_DETAIL > 0.0 && footprint < 2.0 * SCREE_TILE)
            grain = GeneratedTexture(MATERIAL_SCREE, SCREE_TILE, MATERIAL_FINE + MATERIAL_SCREE,
                q, dqdx, dqdy, PlanetDirection(normal), PlanetDirection(up), 8.0 * m.regional.x, false).color;
#endif
        color = ShoreSubstrate(color, sand, lerp(0.72 * dust, float3(0.17, 0.16, 0.14), 0.62) * grain, shore);
    }
    color = lerp(color, sand, m.beach);
    const float3 wrackAlbedo = float3(0.065, 0.055, 0.036) * lerp(0.7, 1.3, dot(m.sand.color, ALBEDO_LUMINANCE));
    color = lerp(color, wrackAlbedo, 0.82 * m.shoreBands.y);
#endif
    color = lerp(color, float3(0.85, 0.86, 0.90) * m.snowColor, m.snow);
    if (filtered) {
        const float previous=1.0-treesThrough;
        treesThrough=OpticalThrough(treesThrough,stand.trees.sun.a);
        treesFar=1.0-OpticalThrough(1.0-treesFar,stand.trees.sun.a);
        const float scaleHit=(1.0-treesThrough)/max(previous,1e-8);
        hit*=scaleHit; hitAt*=scaleHit; hitHeight*=scaleHit;
        shrubsFar=1.0-OpticalThrough(1.0-shrubsFar,stand.shrubs.sun.a);
    } else if (leafPhase.x>0.0) {
        const float retention=1.0-leafPhase.x;
        treesThrough=1.0-(1.0-treesThrough)*retention;
        treesFar*=retention;
        hit*=retention; hitAt*=retention; hitHeight*=retention;
    }
    const float shrubsThrough = pow(saturate(1.0 - shrubsFar), 1.0 / seenAngle);
    const float canopy = 1.0 - (1.0 - treesFar) * (1.0 - shrubsFar);
    const float herbThrough=filtered?HerbThrough(v,stand,sourceView.x,gPlantView.y,cellSize,seenAngle):1.0;
    const float canopySeen = 1.0 - treesThrough * shrubsThrough * herbThrough;
#ifdef PIXEL_DIAGNOSTIC
    const float canopyHeight = hitHeight + treesThrough * (1.0 - shrubsThrough) * shrubSlabs.y; // seen over the ground
#endif
    // The relief is the trees' crowns', 2 to 16 m, where the ray meets them: a thicket of shrubs, low and fine, reads
    // smooth beside a forest.
    Texture crowns = FlatTexture();
    const float tall = treesFar / max(canopy, 1e-6);
#ifndef PIXEL_FAR_TERRAIN
    if (canopySeen > 0.0)
        crowns = DetailBands(hit > 1e-4 ? hitAt / hit : q, pixel, 1.0, 4.0, CANOPY_RELIEF.x * tall, CANOPY_RELIEF.y * tall, 0x51C3u);
#endif
    const float3 species = float3(treesFar * v.conifer, treesFar * (1.0 - v.conifer), shrubsFar) / max(treesFar + shrubsFar, 1e-6);

    Ground g;
    g.under = under;
    g.canopy = canopySeen;
    g.nearer = hitHeight / rayAngle;
    const float canopyChroma = 1.0 - paletteWeight * (0.10 + 0.10 * mixedCover + 0.12 * dryness);
    g.canopySkyAlbedo=0.0;
    [branch] if (filtered) {
        StandReflectance(stand,float3(treesThrough,shrubsThrough,herbThrough),g.canopyAlbedo,g.canopySkyAlbedo);
        g.canopyAlbedo*=crowns.color; g.canopySkyAlbedo*=crowns.color;
    } else g.canopyAlbedo = saturate(WithAlbedoChroma(UnresolvedLeafPigment(CanopyColor(m, species, v.aridity),leafPhase,tall) * crowns.color, canopyChroma));
#if defined(PIXEL_FAR_TERRAIN) || defined(PIXEL_MID_TERRAIN)
    MossMaterial moss = (MossMaterial)0;
#else
    const float mossSite=MossClimate(v.aridity,v.season)*MossShelter(g.under)*
                         (1.0-max(m.snow,max(m.beach,m.rock)))*saturate(dot(up,normal))*v.able;
    const MossMaterial moss=GroundMoss(q,pixel,mossSite);
    color=lerp(color,moss.albedo,moss.weight);
#endif

    // Per-material base roughness, combined coastal + riverbank wetness, and Lagarde porosity darkening.
    float soilRough = lerp(0.80, 0.88, m.grassAmount);
    soilRough = lerp(soilRough, 0.82, m.sandAmount) + m.grassAmount * m.grass.roughness
             + m.sandAmount * m.sand.roughness + m.soilAmount * m.soil.roughness;
    soilRough = lerp(soilRough, 0.85 + litter.roughness, litterCover);
    soilRough = lerp(soilRough, 0.86, VOLCANIC_COVER * volcanic);
    const float rockCavityRough = saturate(lerp(0.74, 0.82, weathering) + m.stone.roughness + 0.10 * (1.0 - m.stone.cavity));
    float coastRockRough = lerp(rockCavityRough, 0.88, 0.72 * m.shoreBands.w);
    coastRockRough = lerp(coastRockRough, 0.26, 0.78 * m.shoreBands.z);
    float rough = lerp(lerp(soilRough, 0.78 + m.scree.roughness, m.screeWeight), coastRockRough, m.rock);
    rough = lerp(rough, 0.80 + m.sand.roughness, m.beach);
    rough = lerp(rough, 0.68 + pebbles.roughness, sediment.y * beachCover);
    rough = lerp(rough, 0.88, 0.82 * m.shoreBands.y);
    rough = lerp(rough, 0.90, moss.weight);
    // Snow roughness varies spatially: loose cold powder stays matte (0.86-0.90), while wind-packed slabs and
    // melt-freeze crusts gleam softly in patches (0.48-0.60). Transfer unresolved micro-slope variance into
    // roughness smoothly from close range (Toksvig/LEAN) so grazing specular never shimmers on camera motion
    // while keeping 3 km midday snow completely matte and subtle close gleams intact.
    const float farSnowRough = 0.08 * smoothstep(0.004, 0.05, footprint) + 0.18 * smoothstep(0.08, 2.5, footprint);
    const float powderRough = lerp(0.90, 0.80, smoothstep(SNOW_CRUST.x, SNOW_CRUST.y, m.temperature));
    const float crustRough = lerp(0.60, 0.48, smoothstep(SNOW_CRUST.x, SNOW_CRUST.y, m.temperature));
    const float snowRough = min(lerp(powderRough, crustRough, m.snowCrust) + farSnowRough, 0.92);
    rough = clamp(lerp(rough, max(snowRough + m.snowRoughness, 0.48), m.snow), 0.16, 0.95);

    float wet = saturate(max(m.shoreBands.x, inlandWet)) * (1.0 - m.snow);
#if !defined(PIXEL_DRY_RING) && !defined(PIXEL_DRY_SURFACE)
    if (wet > 0.001)
    {
        float porosity = lerp(lerp(0.85, 0.55, m.rock), 0.85, m.beach);
        porosity = lerp(porosity, 0.45, m.grassAmount * (1.0 - m.rock) * (1.0 - m.beach));
        color *= lerp(1.0, 1.0 - 0.58 * porosity, wet);
        color = lerp(color, color * color * 1.35, 0.25 * wet * porosity);
        rough = lerp(rough, lerp(0.10, 0.18, m.rock), smoothstep(0.15, 0.95, wet));
    }
#endif

    float meadowCover = 0.0;
    [branch] if (MeadowSurfaceEnabled() || filtered)
    {
        const float habitat = MeadowSurfaceEnabled()?MeadowGroundHabitat(m, floorTrees, SlopeOf(dot(normal, up)), elevation, waterCoverage,
                                                  gardenSite) * EstablishedShoreCover(shore):0.0;
#if defined(PIXEL_FAR_TERRAIN) || defined(PIXEL_MID_TERRAIN) || defined(PIXEL_DRY_RING)
        const float resolved = 0.0;
#else
        const float resolved = MeadowResolved(gPlantView.x, gPlantView.y, cellSize);
#endif
        float3 meadowLeaf = 0.0;
        bool hasMeadowLeaf = false;
        [branch] if (habitat > 0.0)
        {
            meadowCover = ApplyMeadowTurfLeaf(color, m, q, pixel, habitat, resolved, meadowLeaf);
            hasMeadowLeaf = true;
            rough = lerp(rough, 0.88, meadowCover);
            wet *= 1.0 - 0.80 * meadowCover; // the leaf mat covers part of the reflective soil film
        }
        [branch] if (filtered && resolved<1.0) {
            // The slope that decides the rock, not the shore's smoothed one: rock tussocks do not hold on a cliff face.
            const float4 shares=MeanTuftHabitatShares(m,floorTrees,SlopeOf(dot(normal, up)),inlandWet);
            const float ribbons=ApplyUnresolvedTuftsLeaf(color,m,q,pixel,shares,gPlantView.z,resolved,meadowCover,
                EstablishedShoreCover(shore)*(1.0-waterCoverage)*smoothstep(0.025,0.40,elevation)
                // As the tufts themselves (ObjectPlacement.hlsl): none on a stepped shore's foreshore.
                *(1.0-smoothstep(SHORE_STEP_SLOPE.x,SHORE_STEP_SLOPE.y,gShoreSteep)*(1.0-smoothstep(1.5,4.0,elevation))),gardenSite,
                hasMeadowLeaf,meadowLeaf);
            const float unresolved=meadowCover*(1.0-resolved)*(1.0-ribbons)+ribbons;
            color*=lerp(1.0,TuftIllumination(shares,gPlantView.z,dot(up,lightDir.xyz)),unresolved);
            meadowCover+=ribbons;
        }
    }
    g.detailScale = lerp(1.0, 0.5, max(m.snow, m.beach)) * lerp(1.0, 0.40, wet);
    const float wetFlat = lerp(1.0, 0.35, wet * (1.0 - 0.60 * m.rock));
    const float3 beachSlope = lerp(m.textureSlope, TangentSlope(pebbles.slope, normal), sediment.y * beachCover);
    const float3 substrateSlope = lerp(beachSlope, TangentSlope(litter.slope, normal), litterDetail * v.able);
    const float3 soilSlope=lerp(lerp(substrateSlope,m.snowSlope,m.snow)*wetFlat,
                                TangentSlope(moss.slope,normal),moss.weight);
    g.slope = lerp(soilSlope * (1.0 - 0.38 * meadowCover), TangentSlope(crowns.slope, normal), canopySeen);
    g.surface = float4(rough, wet, m.snow, v.exposure);
    g.treesDrawn = treesDrawn;
    g.tileWeight = tileWeight;
    g.snowState = float2(m.snowCrust, m.snowClean);
    const float aerial = TEXTURE_DETAIL * smoothstep(2.0, 5.0, pixel);
    [branch] if (aerial > 0.0 && pixel < 10.0)
    {
        // One world-fixed coating field for the aerial wavelengths. Sampling at the radial foot
        // keeps its colour and slope attached while the triangles and their interpolated heights slide.
        const float3 foot = faceParams.y * PlanetDirection(up) - (float3)detailAnchor.xyz * detailOrigin.w;
        const Texture bands = DetailBands(foot, pixel, 7.0, 11.0, 1.0, 0.36, 0x5719u);
        const float variation = aerial * (bands.color.x - 1.0);
        const float bareRock = lerp(m.rock, 1.0, 0.45 * m.screeWeight) * (1.0 - m.beach);
        const float3 groundTint = lerp(float3(0.57, 0.84, 0.66), float3(0.88, 0.75, 0.57), max(m.sandAmount, m.beach));
        const float3 mineralTint = lerp(groundTint, float3(1.0, 0.90, 0.82), bareRock);
        const float3 tint = lerp(mineralTint, float3(0.34, 0.44, 0.58), m.snow);
        const float mineralSlope = lerp(0.16, 0.125, mixedCover);
        const float roughness = lerp(lerp(0.085, mineralSlope, bareRock), 0.07, m.snow);
        const float canopySlope = lerp(0.13, 0.10, dryness);
        color *= 1.0 + tint * variation;
        if (filtered) {
            // Patch exposure affects both transfers around their measured mean.
            const float shelter=1.0+0.85*variation;
            g.canopyAlbedo*=shelter;
            g.canopySkyAlbedo*=shelter;
        } else g.canopyAlbedo = saturate(g.canopyAlbedo * (1.0 + float3(1.13, 1.24, 0.95) * variation));
        g.slope += TangentSlope(bands.slope * (aerial * lerp(roughness, canopySlope, canopySeen)), normal);
    }
    g.albedo = saturate(color);
    const float soilCavity = lerp(lerp(1.0, m.sand.cavity, m.sandAmount) * lerp(1.0, m.soil.cavity, m.soilAmount), litter.cavity, litterDetail);
    const float cavity = lerp(lerp(soilCavity, lerp(1.0, m.scree.cavity, TEXTURE_DETAIL), m.screeWeight),
                              lerp(1.0, m.stone.cavity, TEXTURE_DETAIL), m.rock);
    g.cavity = lerp(lerp(cavity, m.snowCavity, m.snow), 0.94, meadowCover);
#ifdef PIXEL_DIAGNOSTIC
    // The diagnostic views, in the order of D3DApp's names: the decisions' weights, before the layers cover
    // each other, and the fields they are made of.
    const float view = taa.y;
    g.diagnostic = abs(view - 52.0) < 0.5 ? sediment.x * beachCover * (1.0 - waterCoverage)
                 : abs(view - 51.0) < 0.5 ? sediment.y * beachCover * (1.0 - waterCoverage)
                 : abs(view - 50.0) < 0.5 ? shore.active * (1.0 - waterCoverage) : abs(view - 49.0) < 0.5 ? max(shore.bar, shore.dune) * (1.0 - waterCoverage) : view < 1.5 ? m.snow : view < 2.5 ? m.rock : view < 3.5 ? saturate(elevation / 6000.0)
                 : view < 4.5 ? saturate(slopeSpread) : view < 5.5 ? m.screeWeight : view < 6.5 ? m.grassAmount
                 : view < 7.5 ? m.sandAmount : view < 8.5 ? m.beach : view < 9.5 ? smoothstep(0.30, 0.55, m.humidity)
                 : view < 11.5 ? m.rockAll : view > 25.5 ? saturate(gPlantView.x / 4000.0) : view > 24.5 ? saturate(canopyHeight / 64.0)
                 : view > 23.5 ? saturate(elevation / 6000.0) : view > 22.5 ? saturate((v.season + 30.0) / 70.0)
                 : view > 21.5 ? saturate(m.humidity) : view > 20.5 ? saturate((m.temperature + 30.0) / 70.0) : view > 19.5 ? treesFar
                 : view > 18.5 ? BiomeClass(v, m.temperature) / 8.0 : view > 17.5 ? canopy
                 : 0.0; // the objects' view: black ground; the forest's, the canopy; the biome's, its class; the climate's
                        // temperature and growing season, -30 to 40 C, and humidity; the elevation, 0 to 6 km; the height
                        // of the surface seen over the ground, 0 to 64 m, the canopy's; the distance, 0 to 4 km, as is
#else
    g.diagnostic = 0.0;
#endif
    return g;
}

#include "TerrainShipShadow.hlsli"
#include "FoliageShadow.hlsli"
#include "TerrainCityShadow.hlsli"


// sunOut: the light the sun alone gives, for the clouds' shade in the atmosphere pass (Clouds.hlsli, CloudShadeAt).
float4 PSMain(PSInput input, out float4 sunOut : SV_TARGET1) : SV_TARGET
{
    sunOut = 0.0;
#ifdef PIXEL_DIAGNOSTIC
    if (lightDir.w > 1.5) // wireframe: bright lines, unlit (screen-space derivatives mean nothing on lines)
        return float4(SrgbToLinear(input.elevation < 0.0 ? float3(0.3, 0.6, 1.0) : float3(0.6, 1.0, 0.5)), 1e-3);

    // Smooth shading from the vertices' normals, plus the fine detail. The triangle normal also
    // supplies the inclination of a resolved wall and the faceted comparison (key R).
    // Native audit of the rasterized mesh. Red and blue each encode ten centimetres at full scale.
    if (abs(taa.y - 53.0) < 0.5) {
        const float h = 10.0 * input.shingleHeight;
        return float4(SrgbToLinear(saturate(float3(h, 0.0, -h))), 1e-3);
    }
#endif
    const float3 up = normalize(input.dir);
    const float3 dpdx = ddx(input.pos), dpdy = ddy(input.pos);
    const float3 faceCross = cross(dpdy, dpdx);
    const float faceArea2 = dot(faceCross, faceCross);
    const float3 faceNormal = faceArea2 > 1e-20 ? faceCross * rsqrt(max(faceArea2, 1e-20)) : up;
    const float faceUp = dot(faceNormal, up);
#if TERRAIN_FOLD_REVIEW
    // The undeformed directions retain the material winding through a fold.
    // A ceiling can face inward even when both sides are drawn.
    const float2 chartDx = ddx(input.dir.xy), chartDy = ddy(input.dir.xy);
    const float winding = chartDy.x * chartDx.y - chartDy.y * chartDx.x;
    const bool foldedFace = input.folded > 0.0 && winding != 0.0;
    const float3 outwardFace = (foldedFace ? winding : faceUp) < 0.0 ? -faceNormal : faceNormal;
#else
    const float3 outwardFace = faceUp < 0.0 ? -faceNormal : faceNormal;
#endif
#if !defined(PIXEL_DRY_RING) && !defined(PIXEL_DRY_SURFACE)
    const float2 seaDx=ddx(input.seaParam),seaDy=ddy(input.seaParam);
#endif
    const float footprint = sqrt(max(dot(dpdx, dpdx), dot(dpdy, dpdy))); // pixel size (m)
#ifdef PIXEL_DIAGNOSTIC
    // The relief's view (Tectonics.hlsli): the ground and the sea floor in hypsometric tints, lit by the sun over the relief
    // exaggerated with the pixel's size, the water left out: the large forms from orbit, the ocean floor anywhere.
    if (abs(taa.y - TECTONIC_RELIEF_VIEW) < 0.5)
    {
        const float e = input.elevation, exaggeration = clamp(footprint / 300.0, 1.0, 15.0);
        const float3 px = dpdx + up * (exaggeration * ddx(e) - ddx(max(e, 0.0)));
        const float3 py = dpdy + up * (exaggeration * ddy(e) - ddy(max(e, 0.0)));
        float3 n = normalize(cross(py, px));
        n *= dot(n, up) < 0.0 ? -1.0 : 1.0;
        return float4(SrgbToLinear(saturate(ReliefTint(e) * (0.3 + 0.7 * saturate(dot(n, lightDir.xyz))))), 1e-3);
    }
#endif
    // The sun's share the relief leaves lit (Shadows.hlsli): its disc above the mesh's horizon, interpolated between the
    // vertices, its mean over the horizons the pixel spans; times what the relief finer than the mesh leaves lit.
    const float horizonSpread = sqrt((ddx(input.horizon.x) * ddx(input.horizon.x) + ddy(input.horizon.x) * ddy(input.horizon.x)) / 12.0);
    // Evaluate screen relief first so SplineNormal + FineNormal are skipped when screenWeight == 1.0 (orbit).
    float screenWeight, screenElevation;
    float4 screenInland;
    float3 screenPosition;
    float4 screenGround;
    float3 screenFlow;
    const float3 screenNormal = ScreenNormal(input.position.xy, up, screenWeight, screenElevation, screenInland, screenPosition,
                                             screenGround, screenFlow);
    float3 splineSurface = input.pos, splineNormal = up;
    float splineElevation = input.elevation, splineWeight = 0.0;
    float fineWeight = 0.0, fineElevation = input.elevation, fineUncertainty = 0.0, fineBar = 0.0;
    float4 fineInland = input.inland;
    float3 fineFlow = input.water.xyz, fineNormal = up;
    uint4 fineNear = (uint4)0x80u;
    [branch] if (screenWeight < 1.0)
    {
#ifndef PIXEL_DRY_RING
        fineNormal = FineNormal(up, fineWeight, fineElevation, fineInland, fineFlow, fineUncertainty, fineNear, fineBar);
#endif
        // A radial height spline cannot locate the underside of a folded bed.
        bool useHeightSpline = input.elevation >= -300.0 || input.inland.x > 0.0;
#if TERRAIN_FOLD_REVIEW
        useHeightSpline = useHeightSpline && !foldedFace;
#endif
        if (useHeightSpline && !(fineWeight >= 1.0 && input.cellSize <= 0.20))
            splineNormal = SplineNormal(input.chart, input.corner, up, splineSurface, splineElevation, splineWeight);
    }
    const float fineCell = FineGridCell();
    // The fine grid lights the ground from face cells of FINE_LIGHT_MIN_CELL; the materials are decided on it further down.
    // Below ~0.5 m cells, SplineNormal differentiates float32 elevation across centimetre/millimetre cells (magnifying
    // high-altitude ULP steps into normal boil); hand off smoothly to the 0.5 m-baseline vertex normal from VertexShader.
    const float splineSafe = splineWeight * smoothstep(0.20, 0.50, input.cellSize);
    const float lightWeight = fineWeight * smoothstep(FINE_LIGHT_MIN_CELL, 2.0 * FINE_LIGHT_MIN_CELL, 2.0 * faceParams.x / faceParams.w);
    float3 vertexNormal = normalize(lerp(normalize(lerp(normalize(lerp(normalize(input.normal), splineNormal, splineSafe)),
                                                              fineNormal, lightWeight)), screenNormal, screenWeight));
#ifdef PIXEL_NEAR_DETAIL
    // The spline and fine grid carry the parent terrain. Add only the change of
    // inclination introduced by an actual subdivided triangle.
    const float2 extraSlope = float2(ddx(input.cornice.w), ddy(input.cornice.w));
    [branch] if (any(extraSlope != 0.0))
    {
        const float3 parentFace = cross(dpdy - up * extraSlope.y, dpdx - up * extraSlope.x);
        const float parentArea = dot(parentFace, parentFace);
        if (parentArea > 1e-20)
            vertexNormal = normalize(vertexNormal + outwardFace
                - parentFace * (dot(parentFace, up) < 0.0 ? -rsqrt(parentArea) : rsqrt(parentArea)));
    }
#endif
#if TERRAIN_FOLD_REVIEW
    if (foldedFace)
    {
        // Interpolate the oriented mesh normal across the lip. At a cusp the
        // two sides can cancel; the rasterized triangle resolves that side.
        vertexNormal = dot(input.normal, outwardFace) > 0.0 ? normalize(input.normal) : outwardFace;
    }
#endif
    // By the sea, a wall is rock as it is drawn, at the height it is drawn. From afar its cells step in and out of the
    // smooth field, which is flat just before the foot: wet sand climbed every other cell of the wall, a row of teeth.
    // The height drawn, not the vertices' elevation: a triangle from the sea to a bank counts from the sea bed, and a single
    // vertex ashore made it wet sand almost to its tip. Expanded about the sea's radius, for precise metres.
    const float3 seaOffset = input.pos + float3(camPlane.xy, faceParams.z);
    const float drawnHeight = seaOffset.z + 0.5 * dot(seaOffset, seaOffset) / faceParams.y;
    const float shoreNear = (1.0 - screenWeight) * (1.0 - smoothstep(8.0, 16.0, drawnHeight));
    // A stepped shore is rock from its relief (gShoreSteep): it keeps its smooth normal, not its cells' facets.
    const float shoreWall = shoreNear * (1.0 - smoothstep(0.55, 0.80, abs(faceUp)))
                          * (1.0 - smoothstep(SHORE_STEP_SLOPE.x, SHORE_STEP_SLOPE.y, -input.water.w));
    // Seen from the side, any bank takes its heights as drawn: the sand ends level. From above, the smooth field draws the coast.
    const float shoreDrawn = max(shoreWall, shoreNear * (1.0 - smoothstep(0.10, 0.30, abs(dot(normalize(input.pos), up)))));
    vertexNormal = normalize(lerp(vertexNormal, outwardFace, shoreWall * smoothstep(0.1, 0.4, dot(vertexNormal, up) - abs(faceUp))));
    // The grain starts below the lighting's cells, and fewer slopes hide within them.
    const float cellSize = lerp(rcp(lerp(rcp(input.cellSize), rcp(fineCell), lightWeight)), max(footprint * screenRelief.w, CREASE_MIN_CELL),
                                screenWeight);
    // On the screen relief, the slopes below its texels from its own roughness: the vertices', interpolated on triangles
    // sliding under the view, made the snow's and the rock's limits tremble with them.
    const float slopePerOctave = input.slopeSpread * rsqrt(max(log2(input.cellSize / DETAIL_MIN_WAVELENGTH), 1e-3));
    const float screenSpread = SlopeSpread(screenGround.x, cellSize);
    const float slopeSpread = lerp(slopePerOctave * sqrt(max(log2(cellSize / DETAIL_MIN_WAVELENGTH), 0.0)),
                                   screenSpread, screenWeight);
    // On the screen relief, what the relief finer than its texels leaves lit, about its own normal: the mesh's, its cells
    // sliding under the view, made the light tremble with them.
    // The water's surface is flat over its bed: the bed's finer relief shades the ground, never the water. Under the sea
    // that relief is the bed's, rough along the young ridges: it cut a dark line through the glint seen from orbit.
#ifdef PIXEL_FAR_TERRAIN
    const float waterSunShare = SunAboveHorizon(dot(up, lightDir.xyz), input.horizon.x, horizonSpread)
                              * ShipShadowOn(input.pos);
#elif defined(PIXEL_MID_TERRAIN) || defined(PIXEL_DRY_RING)
    const float waterSunShare = SunAboveHorizon(dot(up, lightDir.xyz), input.horizon.x, horizonSpread)
                              * ShipShadowOn(input.pos) * CityShadowOn(input.pos);
#else
    const float waterSunShare = SunAboveHorizon(dot(up, lightDir.xyz), input.horizon.x, horizonSpread)
                              * ShipShadowOn(input.pos) * CityShadowOn(input.pos) * CharShadowOn(input.pos);
#endif
    const float sunShare = waterSunShare
                         * FinerReliefLit(dot(normalize(lerp(normalize(input.normal), screenNormal, screenWeight)), lightDir.xyz),
                                          lerp(input.slopeSpread, slopeSpread, screenWeight));
    float elevation = lerp(lerp(lerp(input.elevation, splineElevation, splineWeight), fineElevation, fineWeight), screenElevation,
                           screenWeight);
#if !defined(PIXEL_DRY_RING) && !defined(PIXEL_DRY_SURFACE)
    const float4 inlandSample = lerp(lerp(input.inland, fineInland, fineWeight), screenInland, screenWeight);
    float waterLevel = inlandSample.y / max(inlandSample.x, 1e-8);
    float waterDepth = inlandSample.z / max(inlandSample.x, 1e-8);
    float3 waterFlow = lerp(lerp(input.water.xyz, fineFlow, fineWeight), screenFlow, screenWeight) / max(inlandSample.x, 1e-8);
#else
    float waterLevel = 0.0, waterDepth = 0.0;
    float3 waterFlow = 0.0;
#endif
    // Independent water coverages: a dry positive vertex cannot reclassify a whole coastal triangle as a lake.
    // Premultiplication excludes dry heights from the water stage; the fine grid supplies its own wetness.
    const float elevationSpread = ElevationSpread(slopeSpread, cellSize);
    // The limits drawn on the heights (tree line, snow, the shore's bands) widen also by what the grid cannot place
    // between its samples: drawn sharp on its interpolation, they followed its cells, diamonds and steps that shift as
    // the grid slides (docs/principes.md). The coast keeps its own per-pixel contour.
    const float gridUncertainty = (1.0 - screenWeight) * fineWeight * fineUncertainty;
    const float materialSpread = sqrt(elevationSpread * elevationSpread + gridUncertainty * gridUncertainty);
    const float shoreMeshSlope = SlopeOf(dot(vertexNormal, up));
    const float oceanShoreSigma = ShoreSpread(elevationSpread, shoreMeshSlope, log2(max(footprint, 1e-4)));
#if defined(PIXEL_DRY_RING) || defined(PIXEL_DRY_SURFACE)
#ifdef PIXEL_DRY_RING
    const float sampleCell = input.cellSize;
#else
    const float sampleCell = rcp(lerp(rcp(input.cellSize), rcp(fineCell), fineWeight));
#endif
    const float oceanCoverage = 0.0;
    const float inlandCoverage = 0.0;
    const float sea = 0.0;
    const float filterShare = 0.0, refine = 0.0;
    const bool filterShore = false;
    const float localBar = 0.0;
    const float preciseElevation = elevation, preciseLakeClearance = -20.0, preciseBarArea = 0.0;
    const float dryBound = 20.0;
    const float2 coastHeights = float2(elevation, 0.0);
    const float waterBedElevation = elevation;
#else
    // The surf moves the sea's edge: it climbs the shore, then leaves it bare and wet (Surf.hlsli).
    const float surfWindow = SurfWindow(input.seaParam);
    float surfLift = 0.0, surfFilm = 0.0, surfRagged = 0.0;
    [branch] if (surfWindow > 0.0 && elevation < SURF_TOP)
    {
        const float4 surfHere = SurfSmooth(input.seaParam);
        surfLift = surfWindow * surfHere.y * surfHere.x;
        surfFilm = surfWindow * surfHere.w;
        // The bed's centimetres, under the simulation's cells: the edge runs round them in lobes.
        [branch] if (abs(elevation - surfLift) < 1.0)
        {
            const float2 place = (input.seaParam * surfOrigin.z + surfOrigin.xy) * SURF_N;
            surfRagged = SurfNoise(place / 2.0, SURF_N / 2, 31u).x + 0.5 * SurfNoise(place * 2.0, SURF_N * 2, 33u).x;
            surfLift += 0.05 * surfWindow * surfRagged * (1.0 - smoothstep(0.3, 1.0, footprint));
        }
    }
    // A triangle from the sea up a bank hangs over both: the contour drawn on it rose and fell with the cells, a saw.
    // The view ray runs on from it to the water or to the bed, as their planes lie there, and meets the true edge.
    float shoreBehind = 0.0;
    const float shoreGap = drawnHeight - max(input.elevation, surfLift), shoreCells = (1.0 - screenWeight) * (1.0 - smoothstep(8.0, 16.0, input.cellSize));
    const float3 towards = normalize(input.pos);
    const float fall = dot(towards, up);
    const float3 level = towards - fall * up, levelX = dpdx - dot(dpdx, up) * up, levelY = dpdy - dot(dpdy, up) * up;
    const float levelArea = dot(cross(levelX, levelY), up);
    const float2 bedStep = float2(ddx(input.elevation), ddy(input.elevation)), seaStep = float2(ddx(surfLift), ddy(surfLift));
    // Not on a crest folded edge-on, whose planes have no slope to follow; nor where the bed is out of the ray's reach.
    [branch] if (shoreCells > 0.0 && shoreGap > 0.0 && abs(levelArea) > 0.02 * length(levelX) * length(levelY) + 1e-12
                 && input.elevation > surfLift - 4.0 * input.cellSize)
    {
        const float2 along = float2(dot(cross(level, levelY), up), dot(cross(levelX, level), up)) / levelArea; // in pixels
        const float bedSlope = dot(along, bedStep), seaSlope = dot(along, seaStep);
        const float toBed = (drawnHeight - input.elevation) / max(bedSlope - fall, 1e-3);
        const float toSea = (drawnHeight - surfLift) / max(seaSlope - fall, 1e-3);
        shoreBehind = shoreCells * clamp((bedSlope - seaSlope) * clamp(min(toBed, toSea), 0.0, 2.0 * input.cellSize), -4.0 * input.cellSize, 4.0 * input.cellSize);
    }
    float oceanCoverage = 1.0 - LandShare(elevation - surfLift + shoreBehind, oceanShoreSigma);
    // On the screen relief the sea's edge is its contour at the texels, antialiased across the pixel: spread over the
    // heights of a whole cell, the coast blurred into a band where the shelf is flat.
    // The surf's own slope counts: against the ground's alone, a rising sheet's edge was a stipple of whole pixels.
    const float overSea = elevation - surfLift;
    const float screenOceanAA = max(abs(ddx(overSea)) + abs(ddy(overSea)), 0.02);
    oceanCoverage = lerp(oceanCoverage, 1.0 - smoothstep(-0.5 * screenOceanAA, 0.5 * screenOceanAA, overSea), screenWeight);
    const float shoreAA = max(abs(ddx(inlandSample.z)) + abs(ddy(inlandSample.z)), 0.05);
    float inlandCoverage = saturate(inlandSample.x) * (ErosionRivers() ? 1.0 : smoothstep(0.02, 0.02 + shoreAA, waterDepth));
    // Grid wetness is a candidate, never the final contour. In particular a narrow river can pass between every
    // dry sample. Refine its conservative distance band with the SAME terrain rule at pixel scale. This also
    // prevents a moving grid's linear height approximation from drawing polygonal coastlines in orbit.
    const float sampleCell = rcp(lerp(rcp(input.cellSize), rcp(fineCell), fineWeight));
    const float pixelCell = max(0.5 * footprint, CREASE_MIN_CELL);
    const float unresolved = smoothstep(1.0, 2.0, sampleCell / pixelCell);
    // What the grid cannot place of the heights: where the fine grid carries them, its B-spline against its bilinear
    // (FineNormal), which a smooth slope does not raise; elsewhere a sample's step. A sample's step on every slope made
    // its whole steep flanks coasts' candidates, kilometres above the sea, the whole relief evaluated there for nothing.
    const float slopeBand = max(abs(ddx(elevation)), abs(ddy(elevation))) * sampleCell / max(footprint, 1e-3);
    const float heightBand = max(elevationSpread, lerp(slopeBand, 2.0 * fineUncertainty, (1.0 - screenWeight) * fineWeight))
                           + 0.02 * sampleCell + 2.0;
    const float coastSupport = 1.0 - smoothstep(2.0 * heightBand, 3.0 * heightBand, abs(elevation - surfLift));
    // A channel's band: its edge's distance on the grid, within 0.8 to 1.2 samples. Interpolated across a channel
    // narrower than the samples, that distance stays under half a sample. Partly wet samples mark a lake's shore;
    // along a river they spread its filtered wetness over the band already kept (spec-eaux-interieures.md).
    const bool lakeBands = !ErosionRivers();
    const float bandScale = lakeBands ? 1.0 : lerp(CONTOUR_CHANNEL_BAND.x, CONTOUR_CHANNEL_BAND.z,
                                                   smoothstep(CONTOUR_CHANNEL_BAND.y, CONTOUR_CHANNEL_BAND.w, sampleCell));
    // Skip false-positive refinement deep inside open lakes or wide river interiors.
    const bool deepInlandInterior = inlandSample.x >= 0.999
        && (waterDepth > 3.0 * heightBand || inlandSample.w < -3.0 * bandScale * sampleCell);
    const float riverSupport = deepInlandInterior ? 0.0
        : (1.0 - smoothstep(2.0 * bandScale * sampleCell, 3.0 * bandScale * sampleCell, abs(inlandSample.w)));
    float mixedShore = smoothstep(0.0, 0.02, inlandSample.x) * (1.0 - smoothstep(0.98, 1.0, inlandSample.x));
    // Keep the cancellation-free nadir offset used by TerrainAt; no planet-sized float position.
    const float3 offset = up.x * faceX.xyz + up.y * faceY.xyz - (dot(up.xy, up.xy) / max(1.0 + up.z, 1e-6)) * faceZ.xyz;
    const double3 at = nadir.xyz + (double3)offset;
    // Only valid fine samples can certify a dry lake stage. The missing-stencil word also has bit 7 set.
    const bool lakeFree = fineWeight > 0.0 && all((fineNear & 0x80u) != 0u);
    const bool refineInland = !lakeBands && unresolved > 0.0 && screenRelief.z < 1.0;
    const bool riverHalo = inlandCoverage > 0.0 && inlandSample.w > 3.0 * bandScale * sampleCell;
    bool needsLakeStage = riverHalo;
#ifndef PIXEL_SCREEN_RELIEF
    needsLakeStage = needsLakeStage || mixedShore > 0.0 || (riverSupport > 0.0 && coastSupport < 1.0);
#endif
    float lakeHere = 0.0; // the terminal lake's stage
    [branch] if (refineInland && needsLakeStage && !lakeFree)
        lakeHere = ErosionLakeLevelAt((float3)at);
    // Past the band and any lake, the grid's water is a narrow channel's filtered wetness spread by the B-spline, a halo
    // the photographs show no trace of: none, where the pixel would refine a channel.
    [branch] if (refineInland && lakeHere <= 0.0)
    {
        mixedShore = 0.0;
        if (riverHalo) inlandCoverage *= 1.0 - unresolved * (1.0 - screenWeight);
    }
    // The screen relief already holds the contour at its texels: no per-pixel query under it.
    // Truly strip ReliefElevation + ErosionRiversNear in PIXEL_SCREEN_RELIEF (avoiding ddx_fine(0) blocking DXC DCE).
    const float dryBound = max(2.0 * footprint, 20.0);
    float preciseElevation = elevation, preciseClearance = -dryBound;
    float preciseLevel = waterLevel, preciseDepth = waterDepth;
    float preciseRiverCoverage = 0.0, preciseLakeClearance = -dryBound, preciseBarArea = 0.0;
    const bool filterShore = ShoreVegetationEnabled() && (((uint)(taa.z + 0.5) & SHORE_FILTER_FLAG) != 0u);
    const float localBar = lerp(input.water.w, fineBar, fineWeight);
    float3 preciseFlow = waterFlow;
#ifdef PIXEL_SCREEN_RELIEF
    // At a missing screen texel (the limb), or on amplified close rock, only the local samples are available.
    const float filterShare = 0.0, refine = 0.0;
#else
    const float filterShare = filterShore && !lakeBands ? smoothstep(2.0 * CREASE_MIN_CELL, 6.0 * CREASE_MIN_CELL,
                                                                      max(pixelCell, sampleCell)) : 0.0;
    const float refine = (1.0 - screenRelief.z) * unresolved * max(coastSupport, max(riverSupport, mixedShore));
    // Two fine-derivative reductions broadcast any candidate across its 2x2 quad, without requiring wave ops.
    // The dry belt can extend 40 m past the water. Retain the grid stencil's reach and the pixel width
    // around that belt. A missed wet sample can still have contributed a visible bank to the old coarse triangle.
    const float bankReach = RiverBarSearchRadius(sampleCell, pixelCell, input.cellSize);
    const bool bankCandidate = filterShare > 0.0 && !deepInlandInterior && screenRelief.z < 1.0
        && (abs(inlandSample.w) < bankReach || localBar > 0.0);
    const float candidate = refine > 0.0 || bankCandidate ? 1.0 : 0.0;
    const float rowCandidate = saturate(candidate + abs(ddx_fine(candidate)));
    const float evaluateContour = rowCandidate + abs(ddy_fine(rowCandidate));
    float shore = 0.0;
    [branch] if (refine > 0.0)
    {
        const bool channels = ErosionRivers() && max(riverSupport, mixedShore) > 0.0;
        shore = !channels || coastSupport >= 1.0 ? 1.0 : 0.0;
        [branch] if (shore <= 0.0)
            shore = lakeHere > 0.0 && abs(elevation - lakeHere) < 2.0 * heightBand ? 1.0 : 0.0;
    }
    // Agreed by the pixel's quad, for its derivatives. Agreed by the wave, the shore showed the waves' 8-pixel blocks.
    const float rowShore = saturate(shore + abs(ddx_fine(shore)));
    const bool wholeRelief = rowShore + abs(ddy_fine(rowShore)) > 0.0;
    [branch] if (evaluateContour > 0.0)
    {
        gErosionBarArea = filterShore;
        gMaxFrequency = (1000.0 * PLANET_RADIUS_KM) / (MESH_BAND_LIMIT * pixelCell);
        gCreaseMaxFrequency = gMaxFrequency;
        gExactLattice = pixelCell < EXACT_LATTICE_MAX_CELL;
        [branch] if (wholeRelief)
        {
            gErosionWaveList = false;
            preciseElevation = ReliefElevation(at);
            preciseLevel = gWaterLevel;
            preciseDepth = gWaterDepth / max(gWaterCoverage, 1e-8);
            preciseClearance = max(gWaterClearance, -dryBound);
            preciseRiverCoverage = gRiverCoverage;
            preciseBarArea = max(gBarMobility, 0.0);
            preciseLakeClearance = max(gLakeClearance, -dryBound);
            preciseFlow = gWaterFlow;
        }
        else
        {
            gErosionWater = true;
            const ErosionRiver river = ErosionRiversNear(at, max(ReliefCellKm(), gRiverCellKm), elevation, elevation, 0.0,
                                                         fineWeight > 0.0 ? fineNear : (uint4)EROSION_NEAR_UNKNOWN);
            gErosionWater = false;
            preciseRiverCoverage = river.stage > 0.0 ? river.coverage : 0.0;
            preciseBarArea = river.barMobility;
            preciseLakeClearance = river.lakeLevel > 0.0 ? max(river.lakeLevel - elevation, -dryBound) : -dryBound;
            const float depth = max(river.stage > 0.0 ? river.cut : 0.0, max(preciseLakeClearance, 0.0));
            preciseLevel = max(0.0, max(river.stage, river.lakeLevel));
            preciseDepth = depth / max(max(preciseRiverCoverage, preciseLakeClearance > 0.0 ? 1.0 : 0.0), 1e-8);
            preciseFlow = preciseLevel > 0.0 ? river.flow * saturate(river.cut / max(depth, 1e-3)) : 0.0;
        }
        gErosionBarArea = false;
    }
#endif
    // Every lane of a derivative quad evaluates together, including a mixed lake shore at the end of a candidate
    // band. A dry fallback must never participate in a derivative of the freshly evaluated water field.
    const float preciseOverSea = preciseElevation - surfLift + shoreBehind;
    const float oceanAA = max(abs(ddx(preciseOverSea)) + abs(ddy(preciseOverSea)), 0.02);
    const float liquidAA = max(abs(ddx(preciseClearance)) + abs(ddy(preciseClearance)), 0.02);
    const float preciseOcean = 1.0 - smoothstep(-0.5 * oceanAA, 0.5 * oceanAA, preciseOverSea);
    const float coastContour = refine * coastSupport;
    const float2 coastHeights = float2(lerp(elevation, preciseElevation, coastContour),
        lerp(oceanShoreSigma, max(0.001, 0.2886751 * length(float2(ddx(preciseElevation), ddy(preciseElevation)))),
             max(coastContour, screenWeight)));
    const float lakeAA = max(abs(ddx(preciseLakeClearance)) + abs(ddy(preciseLakeClearance)), 0.02);
    const float preciseInland = ErosionRivers() ? max(preciseRiverCoverage, smoothstep(0.0, 0.5 * lakeAA, preciseLakeClearance))
                                              : smoothstep(0.0, 0.5 * liquidAA, preciseClearance);
    oceanCoverage = lerp(oceanCoverage, preciseOcean, refine);
    // Only a mesh that resolves the shore can occlude its water. A mixed, coarse triangle is lifted by
    // its dry vertices over the sea and otherwise cuts the pixel's coastline back to a moving mesh edge.
    const float shoreMeshReach = (1.0 - screenWeight)
                                * (1.0 - smoothstep(0.5 * SHORE_BASELINE, SHORE_BASELINE, max(input.cellSize, footprint)));
    const float rasterHeight = drawnHeight - input.seaHeight;
    const float rasterAA = max(abs(ddx(rasterHeight)) + abs(ddy(rasterHeight)), 0.10);
    const float rasterWet = 1.0 - smoothstep(0.5 * rasterAA, rasterAA, rasterHeight);
    // The lifted surface occludes the sea only where the view sees it apart from the sea beneath: its parallax over
    // the sea level exceeds what the mesh can place, its cell. Seen from above, a coarse coastal triangle hides
    // nothing, and its zero crossing drew the cells' saw teeth along the coast.
    const float cosView = max(abs(dot(normalize(input.pos), up)), 0.05);
    const float parallax = max(rasterHeight, 0.0) * sqrt(1.0 - cosView * cosView) / cosView;
    // A stepped shore rises within one cell: the mesh's zero crossing would draw the cells' saw teeth along its foot.
    const float shoreMeshWeight = shoreMeshReach * smoothstep(0.5 * input.cellSize, input.cellSize, parallax)
                                * (1.0 - smoothstep(SHORE_STEP_SLOPE.x, SHORE_STEP_SLOPE.y, -input.water.w) * smoothstep(0.5, 1.5, input.cellSize))
                                * (1.0 - shoreCells);
    oceanCoverage = lerp(oceanCoverage, min(oceanCoverage, rasterWet), shoreMeshWeight);
    // Blend wet moments before decoding. Interpolating conditional depths/stages with dry values changed the water
    // colour and current as the fine grid, pixel contour and screen samples exchanged their weights on approach.
    const float3 waterMoments = lerp(float3(inlandCoverage, inlandCoverage * waterLevel, inlandCoverage * waterDepth),
                                     float3(preciseInland, preciseInland * preciseLevel, preciseInland * preciseDepth), refine);
    const float3 flowMoment = lerp(inlandCoverage * waterFlow, preciseInland * preciseFlow, refine);
    inlandCoverage = waterMoments.x >= INLAND_MIN_COVERAGE ? waterMoments.x : 0.0;
    // The contour query decides water, not the bandwidth of land materials or their existing fine normals.
    // Feeding its finer height to coarse snow/material decisions introduces a new high-frequency pattern in orbit.
    const float waterBedElevation = lerp(elevation, preciseElevation, refine) - surfLift + shoreBehind; // under the water's own surface
    waterLevel = waterMoments.y / max(inlandCoverage, 1e-8);
    waterDepth = waterMoments.z / max(inlandCoverage, 1e-8);
    waterFlow = flowMoment / max(inlandCoverage, 1e-8);
    const float wholeSea = inlandCoverage + (1.0 - inlandCoverage) * oceanCoverage;
    // The sea thins out over its wet bed: no line parts them. Its foam alone stays opaque there (below, once shaded).
    const float shoreVeil = (1.0 - inlandCoverage) * oceanCoverage * (1.0 - smoothstep(0.5, 2.0, footprint))
                          * saturate(1.02 * exp(-max(-waterBedElevation, 0.0) / SHORE_VEIL_DEPTH) - 0.02);
    float sea = wholeSea - shoreVeil;
    // Wet through under the water and just over it, by the capillaries.
    const float shoreDamp = (1.0 - smoothstep(0.0, 0.30, lerp(waterBedElevation, max(waterBedElevation, drawnHeight - surfLift), shoreDrawn))) * (1.0 - smoothstep(0.5, 2.0, footprint));
#endif
    // The point the materials and the fine detail are looked up at: on the spline surface, where the view ray
    // meets it, one Newton step from the triangle; on the triangle where the spline does not apply.
    float3 surfacePos = input.pos - up * input.shingleHeight;
    const float3 ray = normalize(input.pos);
    const float along = dot(ray, splineNormal);
    if (SPLINE_SURFACE > 0.0 && splineSafe > 0.0 && abs(along) > 0.05)
        surfacePos += ray * (SPLINE_SURFACE * splineSafe * dot(splineSurface - surfacePos, splineNormal) / along);
    // On the screen relief, the ground itself: the triangle's point rose and sank by the mesh's interpolation as it slid,
    // and every 3D noise of the materials read there changed with it.
    surfacePos = lerp(surfacePos, screenPosition, screenWeight);
    const float3 q = detailOrigin.xyz + surfacePos.x * faceX.xyz + surfacePos.y * faceY.xyz + surfacePos.z * faceZ.xyz;
    const float3 dqdx = ddx(q), dqdy = ddy(q); // here, outside any branch
    float3 normal = vertexNormal;
    float3 detail = 0.0; // the fine detail's slope along the surface, face-local
    if (lightDir.w > 0.5)
        normal = outwardFace;
    else if (DETAIL_SLOPE > 0.0 && sea < 1.0 && screenWeight < 1.0) // the dry fraction keeps terrain detail; water has its own ripples; the screen relief has its own
    {
        const float3 planetSlope = (1.0 - screenWeight) * DetailSlope(q, cellSize, footprint); // the screen relief's own
        detail = float3(dot(planetSlope, faceX.xyz), dot(planetSlope, faceY.xyz), dot(planetSlope, faceZ.xyz));
        detail -= dot(detail, vertexNormal) * vertexNormal;
        normal = normalize(vertexNormal - detail);
    }

    // North, the planet's y axis, in the face frame.
    const float3 north = float3(faceX.y, faceY.y, faceZ.y);
    const float sinLat = dot(up, north);
    float3 albedo = 0.0; // the ground's
    float cavity = 1.0, under = 0.0, canopy = 0.0, nearer = 0.0, treesDrawn = 0.0;
    float tileWeight = 0.0;
    float3 canopyAlbedo = 0.0, canopySkyAlbedo = 0.0;
    float4 groundSurface = float4(0.85, 0.0, 0.0, 0.0);
    float2 snowState = float2(0.0, 1.0);
    gPlantView = float3(length(input.pos), taa.w, saturate(-dot(ray, up))); // the placement's pixel angle
    gRay = ray;
    float diagnostic = 0.0; // the diagnostic view's weight
    float inlandWetBank = 0.0;
    [branch] if (sea < 1.0)
    {
        // The tangent direction towards the nearer pole.
        const float3 tangentNorth = north - sinLat * up;
        const float3 poleward = (sinLat < 0.0 ? -1.0 : 1.0) * tangentNorth * rsqrt(max(dot(tangentNorth, tangentNorth), 1e-12));
        gMeshCell = input.cellSize;
        // Borders moved by the textures' heights are sharper than their texels: once a pixel covers more than
        // about 25 cm, they would alias into stripes (rock and snow bed by bed). They fade into plain blends.
        gHeightBlend = 1.0 - smoothstep(-2.0, 1.0, log2(footprint));
        // The strata and lenses, filtered by the pixel rather than by the mesh's cells, 13 pixels wide: their octaves
        // came in plain to see as the cells shrank, and the strata slid on the way down (docs/spec-parois-minerales.md).
        // The geology, regional, the vertices' (VertexShader.hlsl); on the screen relief, the same field at the same scale,
        // the mesh's cell, but the pixel's own: interpolated on triangles sliding under the view, a rock narrower than them
        // changed its colour as they slid.
        float3 geology = input.geology.xyz;
        [branch] if (screenWeight > 0.0)
        {
            float3 own = Geology(q, input.cellSize);
            own.x = lerp(own.x, -0.6, screenGround.y);
            geology = lerp(geology, own, screenWeight);
        }
        // Computed only where the rock needs them (Materials.hlsli, PixelStrataShift). From the vertices' own elevation,
        // not the spline's, which smooths the relief differently: the column's beds would jump from one cell to the next.
        gStrataCell = footprint;
        gStrataRaise = elevation - input.elevation;
        gCellSize = input.cellSize;
        const float3 coarseCover = normalize(input.shore);
        gShoreSteep = max(-input.water.w, 0.0); // from the relief, for the bare rock of the shores (Materials.hlsli)
        const float3 shoreNormal = normalize(lerp(normalize(lerp(coarseCover, fineNormal,
                                                            fineWeight * smoothstep(0.5 * SHORE_BASELINE, SHORE_BASELINE, fineCell))),
                                                  screenNormal, screenWeight));
        // Prefer the fine height field when the mesh filters wavelengths admitted by the cover support.
        const float fineCover = fineWeight * smoothstep(0.5 * SHORE_BASELINE, SHORE_BASELINE, MESH_BAND_LIMIT * input.cellSize);
        float wideCover = fineCover * (1.0 - smoothstep(0.75 * SHORE_BASELINE, SHORE_BASELINE, fineCell));
        const float coarseFineCover = fineCover - wideCover;
        float3 wideNormal = up;
#ifndef PIXEL_DRY_RING
        [branch] if (wideCover > 0.0 && screenWeight < 1.0)
            wideCover *= FineCoverNormal(up, fineElevation, fineCell, wideNormal);
#endif
        const float coverWeight = coarseFineCover + wideCover;
        const float3 broadCover = normalize(coarseCover * (1.0 - coverWeight) + fineNormal * coarseFineCover + wideNormal * wideCover);
        // The wide baseline spans cliffs and terraces. Beyond DECISION_BASELINE, use the C2-continuous B-spline/fine
        // surface normal instead of raw per-triangle flat normals (which drew diagonal sawtooth combs along cliff rims
        // and feet and boiled across sliding quads).
        const float3 smoothLocal = normalize(lerp(input.decision, vertexNormal,
            smoothstep(DECISION_BASELINE, 2.5 * DECISION_BASELINE, sampleCell)));
        const float3 localCover = normalize(lerp(smoothLocal, fineNormal, fineWeight));
        const float localUp = dot(localCover, up);
        const float wallWeight = 1.0 - smoothstep(0.57, 0.72, localUp);
        const float3 meshCover = normalize(lerp(broadCover, localCover, wallWeight));
        float3 coverNormal = normalize(lerp(meshCover, screenNormal, screenWeight));
#if TERRAIN_FOLD_REVIEW
        // An undercut ceiling sheds snow and soil, but a recessed shelf on a steep cliff keeps
        // the field's macro slope so snow or scree stripes do not appear as the fold fades in.
        if (foldedFace && dot(vertexNormal, up) < dot(coverNormal, up)) coverNormal = vertexNormal;
#endif
        coverNormal = normalize(lerp(coverNormal, outwardFace, shoreWall * step(abs(faceUp), dot(coverNormal, up))));
        const float groundElevation = lerp(elevation, drawnHeight, shoreDrawn);
        const float coarseOctaves = max(log2(input.cellSize / SHORE_BASELINE), 0.0);
        const float fineOctaves = max(log2(fineCell / SHORE_BASELINE), 0.0);
        const float wideOctaves = lerp(coarseOctaves, fineOctaves, coverWeight);
        const float wallOctaves = max(log2(sampleCell / DETAIL_MIN_WAVELENGTH), 0.0);
        const float decisionSpread = lerp(slopePerOctave * sqrt(lerp(wideOctaves, wallOctaves, wallWeight)), screenSpread, screenWeight);
#if defined(PIXEL_DRY_RING) || defined(PIXEL_DRY_SURFACE)
        const float inlandWet = 0.0;
#else
        // Scale-filtered wet riverbank & lake margin (strictly footprint-driven: zero mesh mutation).
        const float bankSigma = sqrt(footprint * footprint / 12.0 + 0.04);
        const float bankDist = refine > 0.0 && preciseLakeClearance > -dryBound
                             ? min(inlandSample.w, max(-preciseLakeClearance, 0.0))
                             : inlandSample.w;
        const float dryOfBank = SpreadStep(0.0, 0.0, bankDist, bankSigma);
        const float steepBankFade = lerp(0.40, 1.0, 1.0 - smoothstep(0.6, 1.8, shoreMeshSlope));
        const float distBankWet = saturate(1.0 - SpreadStep(0.05, 0.72, bankDist, bankSigma) / max(dryOfBank, 1e-3))
                                * steepBankFade;
        const float mixedEdgeWet = smoothstep(0.0, 0.35, inlandCoverage) * (1.0 - smoothstep(0.0, 12.0, footprint));
        const float inlandWet = saturate(max(distBankWet, 0.55 * mixedEdgeWet));
#endif
        inlandWetBank = inlandWet;
        // Area is a joint moment of dry ground and sediment. Water is composited afterwards, so unassociate
        // it once. Keep the resolved habitat from the fine grid during the handover to the pixel's own contour.
        const float corrected = filterShore ? lerp(filterShare, 1.0, screenWeight) : 0.0;
        const float dryBarArea = lerp(filterShare * preciseBarArea, screenGround.z, screenWeight);
        const float3 mobileBank = float3(filterShore ? localBar : lerp(input.water.w, screenGround.z, screenWeight),
            min(corrected, dryBarArea / max(1.0 - inlandCoverage, 1e-5)), corrected);
        const Ground ground = GroundAt(q, groundElevation, up, coverNormal, shoreNormal, sinLat, poleward, log2(footprint),
                                       dqdx, dqdy, geology, lerp(input.geology.w, screenGround.y, screenWeight), decisionSpread,
                                       materialSpread, input.cellSize, footprint, inlandWet, inlandCoverage,
                                       mobileBank, filterShore ? lerp(coastHeights, float2(groundElevation, 0.0), shoreDrawn) : float2(groundElevation, 0.0), input.shingleHeight);
        albedo = ground.albedo;
        cavity = ground.cavity;
        // Legacy banks lack a clearance field. Never stamp the rectangular
        // grading pads onto the continuous garden substrate.
        [branch] if (cityNorth.w > 0.5 && cityLandGrid.w < 1.5)
        {
            const float padDist = CityPadProximity(PlanetDirection(up));
            if (padDist < 3.2)
            {
                const float organic = (sin(q.x * 0.72 + q.y * 0.58) * 0.45 + sin(q.x * 1.9 - q.y * 1.6) * 0.25) * 0.85;
                const float apron = 1.0 - smoothstep(-0.35, 2.15, padDist + organic);
                const float contactAo = lerp(0.76, 1.0, smoothstep(-0.5, 1.5, padDist + organic * 0.4));
                albedo = lerp(albedo, albedo * float3(0.70, 0.64, 0.54), apron * 0.42);
                cavity *= contactAo;
            }
        }
        under = ground.under * (1.0 - sea);
        canopy = ground.canopy * (1.0 - sea);
        nearer = ground.nearer * (1.0 - sea);
        canopyAlbedo = ground.canopyAlbedo;
        canopySkyAlbedo = ground.canopySkyAlbedo;
        groundSurface = ground.surface;
#if !defined(PIXEL_DRY_RING) && !defined(PIXEL_DRY_SURFACE)
        // What the last wave left.
        const float2 place = (input.seaParam * surfOrigin.z + surfOrigin.xy) * SURF_N;
        float bays = 0.0;
        [branch] if (surfOrigin.w > 0.0 && elevation < SURF_TOP && footprint < 4.0)
            bays = SurfNoise(place / 16.0, SURF_N / 16, 35u).x + 0.6 * SurfNoise(place / 4.0, SURF_N / 4, 36u).x
                 + 0.35 * SurfNoise(place, SURF_N, 37u).x;
        const float washed = max(smoothstep(0.1, 0.95, surfFilm * (1.0 + 0.45 * bays)), shoreDamp);
        // Where the storm's swash reaches, it eats the snow down to a dark shingle, in bays and tongues.
        float swept = 0.0;
        [branch] if (groundSurface.z > 0.0 && surfOrigin.w > 0.0 && elevation < SURF_TOP)
        {
            const float2 grain = SurfNoise(place * 2.0, SURF_N * 2, 39u);
            bays += 0.2 * grain.x * (1.0 - smoothstep(0.2, 0.8, footprint));
            const float reach = 0.42 * surfSea.x * (1.0 + 0.5 * bays);
            // The band runs on past the window, along the coast in sight. The film is the window's own.
            swept = max(surfOrigin.w * (1.0 - smoothstep(1.0, 4.0, footprint))
                            * (1.0 - smoothstep(-0.05, 0.08, (elevation - reach) / max(surfSea.x, 0.5))),
                        surfWindow * smoothstep(0.2, 0.8, washed));
            const float3 shingle = float3(0.20, 0.185, 0.165) * (1.0 + 0.25 * grain.y * (1.0 - smoothstep(0.2, 0.8, footprint)) + 0.15 * bays);
            swept *= groundSurface.z;
            albedo = lerp(albedo, shingle, swept);
            groundSurface.z -= swept;
            groundSurface.x = lerp(groundSurface.x, 0.75, swept);
        }
        const float film = washed * (1.0 - groundSurface.z) * (1.0 - groundSurface.y);
        albedo *= lerp(1.0, 0.60, film);
        groundSurface.y = max(groundSurface.y, lerp(0.92, 0.40, swept) * washed * (1.0 - groundSurface.z)); // stones hold no mirror
#endif
        snowState = ground.snowState;
        treesDrawn = ground.treesDrawn;
        tileWeight = ground.tileWeight;
        diagnostic = ground.diagnostic * (1.0 - sea);
        if (lightDir.w < 0.5)
        {
            // Small-scale grain modulates diffuse light on the tangent plane.
            // Combine it before rolloff so coincident peaks cannot turn a thin border into a bright facet.
            float3 grain = ground.detailScale * detail + ground.slope;
            grain -= dot(grain, vertexNormal) * vertexNormal;
            const float matteSlope = 0.40;
            normal = normalize(vertexNormal - grain * rsqrt(1.0 + dot(grain, grain) / (matteSlope * matteSlope)));
#if TERRAIN_FOLD_REVIEW && !defined(PIXEL_FAR_TERRAIN) && !defined(PIXEL_MID_TERRAIN)
            // Distant pixel-space rock-bed shading relay (100-1800 m): uses the exact same beds
            // and lenses as the 3D fold, taking over smoothly once tessellated edges widen past
            // the 1.1 m overhang lip and fading out before pixels blur the beds.
            const float farDist = length(input.pos);
            // Like the other limits drawn on heights, a bed fades where the grid cannot place it:
            // drawn on a coarse wall's facets, its contours zigzag with the triangles (docs/principes.md).
            const float wallSpan = 0.25 * input.cellSize * SlopeOf(dot(vertexNormal, up));
            const float bedBlur = sqrt(materialSpread * materialSpread + wallSpan * wallSpan);
            const float farBedGate = smoothstep(100.0, 260.0, farDist)
                                   * (1.0 - smoothstep(1.5, 4.0, bedBlur))
                                   * (1.0 - smoothstep(1.4, 2.8, footprint))
                                   * smoothstep(2.0, 7.0, elevation)
                                   * smoothstep(0.65, 1.20, SlopeOf(dot(coverNormal, up)));
            [branch] if (farBedGate > 0.001)
            {
                const CorniceBed bed = CorniceBedAt(at);
                const float farBed = farBedGate * bed.lens;
                if (farBed > 0.001)
                {
                    float dSoft;
                    const float soft = CorniceBedSoft(elevation - bed.shift, dSoft);
                    cavity *= 1.0 - 0.58 * farBed * soft;
                    float3 upTan = up - dot(up, normal) * normal;
                    const float ut2 = dot(upTan, upTan);
                    if (ut2 > 1e-6)
                    {
                        upTan *= rsqrt(ut2);
                        normal = normalize(normal + upTan * clamp(dSoft * 1.45, -1.5, 0.95) * farBed);
                    }
                }
            }
#endif
        }
    }

    // The sea's surface (Sea.hlsli): the water's own normal, its waves on the vertical, never the coast's.
    // Differentiate the conditional depth before the water branch. At a dry neighbour the two moments cancel.
#if defined(PIXEL_DRY_RING) || defined(PIXEL_DRY_SURFACE)
    SeaSurface water = (SeaSurface)0;
#else
    float2 depthStep = (float2(ddx(waterMoments.z), ddy(waterMoments.z))
                            - waterDepth * float2(ddx(waterMoments.x), ddy(waterMoments.x))) / max(waterMoments.x, 1e-5);
    float2 levelStep = (float2(ddx(waterMoments.y), ddy(waterMoments.y))
                            - waterLevel * float2(ddx(waterMoments.x), ddy(waterMoments.x))) / max(waterMoments.x, 1e-5);
    SeaSurface water = (SeaSurface)0;
    [branch] if (oceanCoverage > 0.0 && inlandCoverage < 1.0)
        water = SeaSurfaceAt(input.pos, dpdx, dpdy, q, dqdx, dqdy, log2(footprint), up, ClimateAt(materialSampler, PlanetDirection(up), footprint).y,
                             0.0, waterBedElevation, oceanShoreSigma, waterSunShare, input.seaParam, seaDx, seaDy, input.seaHeight,
                             input.geology.xw, SlopeOf(dot(vertexNormal, up)));
    [branch] if (inlandCoverage > 0.0)
    {
#ifndef PIXEL_FAR_TERRAIN
        InlandOpticalSlopes(up, input.cellSize, waterLevel, waterDepth, footprint, dqdx, dqdy, depthStep, levelStep);
#endif
        const SeaSurface river = InlandWaterAt(input.pos, q, dqdx, dqdy, log2(footprint), up, vertexNormal, waterLevel,
                                               waterDepth, depthStep, levelStep, waterFlow, waterSunShare);
        const float blend = inlandCoverage / max(wholeSea, 1e-8);
        water.radiance = lerp(water.radiance, river.radiance, blend);
        water.sunRadiance = lerp(water.sunRadiance, river.sunRadiance, blend);
        water.foam = lerp(water.foam, river.foam, blend);
        water.glint = lerp(water.glint, river.glint, blend);
        water.wind = lerp(water.wind, river.wind, blend);
        water.moving = lerp(water.moving, river.moving, blend);
        water.foamFresh = lerp(water.foamFresh, river.foamFresh, blend);
        water.foamOld = lerp(water.foamOld, river.foamOld, blend);
        water.crest = lerp(water.crest, river.crest, blend);
        water.ssrReflectivity = lerp(water.ssrReflectivity, river.ssrReflectivity, blend);
        water.ssrRoughness = lerp(water.ssrRoughness, river.ssrRoughness, blend);
        water.ssrSlope = lerp(water.ssrSlope, river.ssrSlope, blend);
    }
    sea += shoreVeil * water.foam;
#endif

    const float3 planetUp = PlanetDirection(up); // for the planet map
#ifdef PIXEL_DIAGNOSTIC
    // Continuous validation channels distinguish a dark material, cavity and
    // canopy transport without painting an exposure correction over the scene.
    if(abs(taa.y-46.0)<0.5) return float4(under,cavity,CanopyLight(under,0.0,dot(up,lightDir.xyz)).sky,1e-3);
    if(abs(taa.y-47.0)<0.5) return float4(albedo,1e-3);
    if(taa.y>48.5 && taa.y<52.5) return float4(diagnostic.xxx,1e-3);
    if(abs(taa.y-48.0)<0.5) {
        const float distance=gPlantView.x;
        const float available=(forestChart.y!=0 && distance<1350.0) ?
            ForestDensity(ForestAxes(PlanetDirection(up))*faceParams.y,elevation+8.0).y : 0.0;
        const float shadow=1.0-ForestEdgeVisibility(distance,elevation,up,lightDir.xyz,dot(up,lightDir.xyz));
        return float4((1.0-sea)*float3(available,tileWeight,shadow),1e-3);
    }
    // Diagnostic views (tools/banc_descente.py): each pixel white with the probability of the weight shown,
    // unlit, so that the share of white pixels is that weight's mean, at any distance. The sea's views are measures
    // (tools/banc_mer.py), on the sea only: the glint's, its reflectance over 4, the wind's speed over 32 m/s, its direction
    // modulo pi from 0.02; the foam's, the root of the whitecaps' share, in red.
    if(abs(taa.y-31.0)<0.5) return float4(sea>0.5?water.crest.xxx:0.0,1e-3);
    if(abs(taa.y-30.0)<0.5) return float4(sea>0.5?float3(sqrt(water.foamOld),0,0):0.0,1e-3);
    if(abs(taa.y-29.0)<0.5) return float4(sea>0.5?float3(sqrt(water.foamFresh),0,0):0.0,1e-3);
    if (abs(taa.y - 28.0) < 0.5)
        return float4(sea > 0.5 ? float3(0.25 * water.glint, water.wind.x / 32.0, 0.02 + 0.96 * frac(water.wind.y / PI)) : 0.0, 1e-3);
    if (abs(taa.y - 27.0) < 0.5)
        return float4(sea > 0.5 ? float3(sqrt(water.foam), 0.0, 0.0) : 0.0, 1e-3);
    if (taa.y > CLIMATE_VIEW - 0.5) // the climate map's views (Climate.hlsli), unlit, to be seen from orbit
        return float4(SrgbToLinear(saturate(ClimateColour(materialSampler, taa.y, planetUp, footprint, input.elevation < 0.0))), 1e-3);
    if (taa.y > TECTONIC_VIEW - 0.5) // the tectonic map's views (Tectonics.hlsli), unlit, to be seen from orbit
        return float4(SrgbToLinear(saturate(TectonicColour(taa.y, planetUp, footprint / 1000.0))), 1e-3);

    // Diagnostic views (tools/banc_descente.py): each pixel white with the probability of the weight shown,
    // unlit, so that the share of white pixels is that weight's mean, at any distance.
    if (abs(taa.y - 32.0) < 0.5) // cloud coverage is drawn by the atmosphere pass; keep the surface distance for its rays
        return float4(0.0.xxx, length(input.pos) / 1000.0);
    if (abs(taa.y - 19.0) < 0.5 || taa.y > 20.5) // the biomes' and the climate's views: their values, as is (tools/banc_vegetation.py)
        return float4(diagnostic.xxx, 1e-3);
    if (taa.y > 0.5)
    {
        // The planet map's views (PlanetMap.hlsli), the mean of what the pixel covers: its ground and the haze's, up to
        // 6 km; its lakes from 10 m deep; its rivers out of the lakes, from 100 km2 drained up to a million.
        const float4 map = planetMap.SampleLevel(linearClamp, planetUp, MapLevel(planetUp, footprint));
        const float mapView = taa.y < 14.5 ? map.x / 6000.0 : taa.y < 15.5 ? RegionalGround(planetUp) / 6.0
                            : taa.y < 16.5 ? map.y / 10.0 : (map.z - log2(100.0)) / log2(1e4) * saturate(1.0 - map.y);
        const float weight = taa.y > 13.5 && taa.y < 17.5 ? saturate(mapView) : abs(taa.y - 10.0) < 0.5 ? sea
                           : abs(taa.y - 12.0) < 0.5 ? saturate(dot(normal, lightDir.xyz)) * sunShare : diagnostic;
        const float threshold = frac(sin(dot(floor(input.position.xy), float2(12.9898, 78.233))) * 43758.5453);
        return float4((weight > threshold ? 1.0 : 0.0).xxx, 1e-3);
    }
#endif

    // Uniform-flow normal variance for alias-free GGX roughness filtering (must stay outside branches).
    const float3 dndx = ddx(normal), dndy = ddy(normal);
    const float screenVar = min(max(dot(dndx, dndx), dot(dndy, dndy)), 1.0);

    // Terrain PBR BRDF, directional sky + relief skyVis + 1-bounce GI, wet film, snow SSS/glint, and Komorebi shadows.
    // Skipped completely on 100% water pixels (sea >= 1.0).
    float3 groundRadiance = 0.0, groundSunRadiance = 0.0;
    [branch]
    if (sea < 1.0)
    {
        const float3 sun = lightDir.xyz, view = -ray;
        const float h = max(input.elevation, 0.0) / 1000.0, muS = dot(up, sun), regGround = RegionalGround(planetUp);
        const float roughness = groundSurface.x, wetness = groundSurface.y, snow = groundSurface.z;
        const float subCellSkyVis = rcp(1.0 + 0.55 * slopeSpread * slopeSpread);
        const float macroSkyVis = 1.0 - 0.12 * saturate(-groundSurface.w);
        const float skyVis = clamp(input.horizon.y * subCellSkyVis * macroSkyVis, 0.25, 1.0);

        const float3 sunTrans = SunTransmittance(h, muS, regGround);
        const float3 sunBeam = SUN_ILLUMINANCE * sunTrans;
        const float3 skyIrr = SkyIrradiance(h, muS, regGround);

        const float nlRaw = dot(normal, sun), nl = saturate(nlRaw);
        const float nv = max(dot(normal, view), 1e-3), lv = dot(sun, view);
        // Translucent multiple-scattering snow pores keep gentle ambient cavity, never opaque grazing micro-shadows
        // that turn grazing sunset sastrugi into crawling dark-grey pits.
        const float lit = abs(nlRaw), occlusion = saturate(0.85 * lerp(cavity, 1.0, snow));
        const float microShadowDry = saturate(saturate(lit + 2.0 * occlusion * occlusion - 1.0)
                                            / max(saturate(lit + 2.0 * 0.85 * 0.85 - 1.0), 1e-3));
        const float microShadow = lerp(microShadowDry, 1.0, 0.70 * wetness);

        CanopyTransport canopyLight;
        canopyLight.direct = 1.0; canopyLight.sky = 1.0; canopyLight.sunScatter = 0.0;
        if (under > 0.0)
            canopyLight = CanopyLight(under, 0.0, muS);
#if defined(PIXEL_FAR_TERRAIN) || defined(PIXEL_MID_TERRAIN)
        const float directCanopy = canopyLight.direct;
#elif defined(PIXEL_DRY_RING)
        const float directCanopy = min(canopyLight.direct, ForestEdgeVisibility(gPlantView.x,elevation,up,sun,muS));
#else
        const float2 fShadow = SampleFoliageShadow(input.pos, vertexNormal, sun, false);
        const float directCanopy = min(ComposeCanopyDirect(canopyLight.direct, fShadow.x, fShadow.y, treesDrawn),
                                       ForestEdgeVisibility(gPlantView.x,elevation,up,sun,muS));
#endif
        const float3 canopyBounce = sunBeam * sunShare * canopyLight.sunScatter * float3(0.45, 0.65, 0.32);

        const float3 skyDir = DirectionalSkyIrradiance(skyIrr, sunTrans, normal, up, sun, muS, skyVis);
        const float3 bounceAlbedo = lerp(float3(0.22, 0.19, 0.15), albedo, 0.55);
        const TerrainBounce bounce = TerrainBounceIrradiance(bounceAlbedo, sunBeam, skyIrr, normal, up, sun, muS, skyVis, sunShare);

        const float alphaBase = FilterTerrainAlpha(roughness, screenVar * lerp(1.0, 2.2, snow), slopeSpread);
        const float effRough = sqrt(alphaBase);
        const float3 halfVec = normalize(view + sun);
        const float nh = saturate(dot(normal, halfVec)), vh = saturate(dot(view, halfVec));
        const float f0Base = lerp(0.034, 0.022, snow);
        const float roughDiff = RoughDiffuseFactor(nl, nv, lv, roughness * (1.0 - 0.65 * wetness));

        const float fDirBase = f0Base + (1.0 - f0Base) * pow(1.0 - vh, 5.0);
        const float fSkyBase = f0Base + (max(1.0 - effRough, f0Base) - f0Base) * pow(1.0 - nv, 5.0);
        const float directSpecBase = TerrainGGX(nl, nv, nh, vh, alphaBase, f0Base);

        float3 refl = reflect(-view, normal);
        refl = normalize(refl + max(0.02 - dot(refl, up), 0.0) * up);
        const float3 skyReflRad = DirectionalSkyRadiance(skyIrr, sunTrans, refl, up, sun, muS);

        const float3 directVis = sunBeam * sunShare * microShadow * directCanopy;
        float3 floorSunDiff = (albedo / PI) * (directVis * (nl * roughDiff * (1.0 - fDirBase))
                                             + (canopyBounce + bounce.sun * canopyLight.sky) * cavity);
        const float3 skyTransmission = ForestSkyTransmission(canopyLight);
        float3 floorSkyDiff = (albedo / PI) * ((skyDir * (1.0 - fSkyBase) + bounce.sky) * cavity * skyTransmission);
        float3 floorSunSpec = directVis * min(directSpecBase, 16.0);
        float3 floorSkySpec = skyReflRad * (fSkyBase * skyVis * cavity * skyTransmission);

        // Wet coastal & riverbank water film (skipped on dry ~98% of terrain).
        // Damp riverbanks/mud stay rougher than wave-washed coastal sand so shaded banks never glow bright sky-blue.
#if !defined(PIXEL_DRY_RING) && !defined(PIXEL_DRY_SURFACE)
        [branch]
        if (wetness > 0.001)
        {
            const float bankOnly = saturate(inlandWetBank / max(wetness, 1e-4));
            const float wetFilm = smoothstep(0.10, 0.90, wetness) * lerp(1.0, 0.52, bankOnly);
            const float alphaFilm = FilterTerrainAlpha(lerp(0.14, 0.28, bankOnly), screenVar, slopeSpread);
            const float fWetSky = WaterFilmFresnel(nv, alphaFilm) * lerp(1.0, 0.48, bankOnly);
            const float wetSunGlint = TerrainGGX(nl, nv, nh, vh, alphaFilm, 0.0204);
            const float filmTransmit = 1.0 - wetFilm * fWetSky;
            floorSunDiff *= filmTransmit;
            floorSkyDiff *= filmTransmit;
            floorSunSpec = lerp(floorSunSpec, directVis * min(wetSunGlint, 16.0), wetFilm);
            floorSkySpec = lerp(floorSkySpec, skyReflRad * (fWetSky * skyVis * skyTransmission), wetFilm);
        }
#endif

        // Snow cool subsurface terminator wrap, low-sun forward grazing sheen, and pinpoint crystalline micro-glints.
        [branch]
        if (snow > 0.001 && sunShare > 0.001)
        {
            const float snowCrust = snowState.x, snowClean = snowState.y;
            const float snowWrap = saturate((nlRaw + 0.30) / 1.30) - nl;
            floorSunDiff += (snow * snowWrap) * float3(0.10, 0.16, 0.24)
                          * (sunBeam * sunShare * directCanopy) / PI;

            // Broad silky forward-scattering sheen at low sun and grazing view (Hudson 2006 / Dumont 2010):
            // vanishes at high sun (muS > 0.65) so 3 km midday snow never reads as plastic, and rolls off gently
            // at extreme horizon grazing so distant ridges stay velvety snow rather than liquid ice.
            const float lowSun = 1.0 - smoothstep(0.10, 0.65, muS);
            const float grazing = pow(saturate(1.0 - nv), 2.0) * smoothstep(0.03, 0.22, nv);
            const float forwardDir = pow(saturate(-lv), 2.0) * pow(saturate(dot(refl, sun)), 1.8);
            const float sheenCrust = lerp(0.75, 1.25, snowCrust);
            const float smoothNl = saturate(dot(vertexNormal, sun));
            const float forwardSheen = snow * lowSun * grazing * forwardDir * sheenCrust * smoothstep(0.02, 0.16, smoothNl) * SNOW_CRUST.w;
            floorSunSpec += forwardSheen * directVis;

#if !defined(PIXEL_FAR_TERRAIN) && !defined(PIXEL_MID_TERRAIN) && !defined(PIXEL_DRY_RING)
            // Two pixel-filtered planet-fixed crystal tiers (1.56 cm close + 6.25 cm mid-range, zero >25 m flicker).
            // Facet normals anchor on smooth vertexNormal (never bumped micro-normal) with >=1 px filter radius so
            // glints catch the sun organically without sub-pixel strobing or TAA clamping trails.
            const float glintLit = snow * smoothstep(0.03, 0.15, smoothNl);
            [branch]
            if (glintLit > 0.001 && footprint < 0.036)
            {
                const int unitLog = (int)log2(detailOrigin.w);
                const float3 normalP = PlanetDirection(vertexNormal);
                const float cleanBoost = lerp(0.55, 1.25, snowClean);
                float3 glintTotal = 0.0;
                [unroll]
                for (int tier = 0; tier < 2; ++tier)
                {
                    const int oct = tier == 0 ? 6 : 4; // 1.5625 cm and 6.25 cm cells
                    const float cellM = tier == 0 ? 0.015625 : 0.0625;
                    const float tierFade = tier == 0
                        ? (1.0 - smoothstep(0.004, 0.012, footprint))
                        : (smoothstep(0.0025, 0.007, footprint) * (1.0 - smoothstep(0.014, 0.032, footprint)));
                    if (tierFade <= 0.001) continue;
                    uint3 cell;
                    float3 w;
                    LatticePoint(q, unitLog + oct, cell, w);
                    const float3 rnd = LatticeRandom(cell + (tier == 0 ? 0x7E31u : 0x4B95u));
                    if (rnd.z < -0.10) continue; // keep glints naturally sparse
                    const float3 center = 0.5 + 0.28 * rnd;
                    const float3 d = w - center;
                    const float dN = dot(d, normalP);
                    const float3 dT = d - dN * normalP;
                    const float slice = saturate(1.0 - 4.0 * dN * dN);
                    const float rCell = clamp(0.75 * footprint / cellM, 0.055, 0.14);
                    const float spot = slice * saturate(1.0 - dot(dT, dT) / (rCell * rCell));
                    const float3 facetN = normalize(vertexNormal + 0.62 * LatticeRandom(cell + (tier == 0 ? 0x3C9Du : 0x6A1Bu)));
                    const float spec = pow(saturate(dot(facetN, halfVec)), 140.0);
                    const float intensity = (tier == 0 ? 4.2 : 2.4) * tierFade * spot * spot * spec;
                    const float3 tint = 1.0 + 0.08 * float3(rnd.x, 0.2 * rnd.y, -rnd.x);
                    glintTotal += intensity * tint;
                }
                floorSunSpec += (glintLit * cleanBoost) * glintTotal * directVis;
            }
#endif
        }

        const float sideLight = 1.0 - CANOPY_SIDE_LIGHT.x * pow(1.0 - gPlantView.z, CANOPY_SIDE_LIGHT.y);
        const float3 canopySunRad=(canopyAlbedo/PI)*(CanopyHandoffEnabled()?sunBeam*sunShare*CrownSlopeLight(nl,muS)
                                                    :(sunBeam*nl*sunShare+bounce.sun)*sideLight);
        const float3 canopySkyRad=CanopyHandoffEnabled()?(canopySkyAlbedo/PI)*CrownSkyIrradiance(skyIrr,skyDir)
                                                       :(canopyAlbedo/PI)*(skyDir+bounce.sky)*sideLight;

        const float3 floorSunRad = floorSunDiff + floorSunSpec;
        const float3 floorSkyRad = floorSkyDiff + floorSkySpec;
        groundSunRadiance = lerp(floorSunRad, canopySunRad, canopy);
        groundRadiance    = lerp(floorSunRad + floorSkyRad, canopySunRad + canopySkyRad, canopy);
#if !defined(PIXEL_FAR_TERRAIN) && !defined(PIXEL_MID_TERRAIN) && !defined(PIXEL_DIAGNOSTIC)
        groundRadiance   += EmDynamicLight(input.pos, normal, view, albedo, roughness, 0.0);
#endif
    }

    // Pack water SSR reflectivity, roughness and 2D wave facet slope into exact normal negative FP16 in sunOut.a.
    // Mixed-radix code in [0..28799] -> FP16 bit pattern 0x0400..0x747F (exponent 1..29, zero denorms/NaN/Inf).
    float waterMeta = 0.0;
    const float ssrWeight = sea * water.ssrReflectivity;
    if (ssrWeight > 1e-4)
    {
        const uint reflQ  = clamp((uint)round(sqrt(saturate(ssrWeight)) * 15.0), 1u, 15u);
        const uint roughQ = clamp((uint)round(saturate(water.ssrRoughness / 0.30) * 7.0), 0u, 7u);
        const float2 sNorm = sign(water.ssrSlope) * sqrt(saturate(abs(water.ssrSlope) / 0.28));
        const uint svQ = clamp((uint)round((sNorm.x * 0.5 + 0.5) * 14.0), 0u, 14u);
        const uint shQ = clamp((uint)round((sNorm.y * 0.5 + 0.5) * 14.0), 0u, 14u);
        const uint code = (((roughQ * 16u + reflQ) * 15u + svQ) * 15u) + shQ;
        waterMeta = -f16tof32(0x0400u + code);
    }
    sunOut = float4(lerp(groundSunRadiance, water.sunRadiance, sea), waterMeta);

    float3 radiance = lerp(groundRadiance, water.radiance, sea);
#if !defined(PIXEL_FAR_TERRAIN) && !defined(PIXEL_MID_TERRAIN) && !defined(PIXEL_DIAGNOSTIC)
    [branch] if (sea > 0.0)
        radiance += sea * EmDynamicLight(input.pos, up, -ray, float3(0.03, 0.06, 0.08), 0.15, 0.0);
#endif
#if defined(PIXEL_DRY_RING) || defined(PIXEL_DRY_SURFACE)
    const bool swash = false;
#else
    // The water reaches this ground within the sixteen frames that TerrainTemporalReproject would keep it: shade it each
    // frame. Kept, the dry ground stood over the wave in 8-pixel blocks.
    const bool swash = surfWindow > 0.0 && abs(elevation - surfLift) < 0.5 + 0.25 * surfSea.x;
#endif
    return float4(radiance, (swash || (sea > 0.5 && water.moving > 0.02) ? -1.0 : 1.0) * (length(input.pos) - nearer) / 1000.0);
}
