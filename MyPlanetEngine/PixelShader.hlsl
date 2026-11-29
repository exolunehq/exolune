// The channel rung's queries list their rivers' nodes by wave (Erosion.hlsli); the whole relief's do not, its helper
// lanes feeding the ocean's derivatives.
#define EROSION_WAVE_LIST
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "Atmosphere.hlsli"
#include "Materials.hlsli"
#include "Shadows.hlsli"
#include "Objects.hlsli"
#include "Vegetation.hlsli"
#include "Sea.hlsli"
#include "Moss.hlsli"
#define RELIEF_PIXEL
#include "Relief.hlsli"

// The colours below are reflectances written in sRGB, as picked on screen: converted to linear light.
float3 SrgbToLinear(float3 c)
{
    return c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4);
}

#include "Tectonics.hlsli"

// ---------------------------------------------------------------------------------------------
// Spline normals (docs/spec-normales-spline.md): the cubic B-spline surface through the vertices, from the
// positions of the 4 x 4 nearest ones. It does not depend on where the sliding vertices fall.
// ---------------------------------------------------------------------------------------------

#include "TerrainNormals.hlsli"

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
    float3 canopyAlbedo;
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

// q: planet point from the anchor; up, normal, shoreNormal: face-local; sinLat: sine of the latitude; poleward: the
// tangent direction towards the nearer pole, face-local; pixel: log2 of the pixel size (m).
Ground GroundAt(float3 q, float elevation, float3 up, float3 normal, float3 shoreNormal, float sinLat, float3 poleward, float pixel,
               float3 dqdx, float3 dqdy, float3 geology, float volcanic, float slopeSpread, float elevationSpread,
               float cellSize, float footprint)
{
    const Materials m = GroundMaterials(q, elevation, up, normal, shoreNormal, sinLat, poleward, pixel, dqdx, dqdy, slopeSpread,
                                        elevationSpread, 0.0); // gMesh* and gStrata* set by PSMain

    // Vegetation (docs/recherche-vegetation.md): the plants' canopy over the open land, below.
    Vegetation v = VegetationAt(m.temperature, m.humidity, m.coldSigma, m.amplitude, Exposure(PlanetDirection(up), elevation, elevationSpread));
    v.able = PlantGround(m);
    // Where neither trees nor shrubs can grow, nor root, their fields change nothing (TreesHere, ShrubsHere): not computed.
    [branch]
    if (v.able > 0.0 && (v.trees > 0.0 || v.shrubs * v.shrubCold > 0.0))
        WoodsAt(q, pixel, v);
    float3 color = VegetatedGroundColor(m,v);
    color *= lerp(1.0, m.grass.color, m.grassAmount) * lerp(1.0, m.sand.color, m.sandAmount) * lerp(1.0, m.soil.color, m.soilAmount);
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
    const float under = GroundLightCover(v);
    const float3 bedrock = WithAlbedoChroma(rockColor, 1.0 - paletteWeight * lerp(0.20, 0.37, weathering));
    const float3 dust = WithAlbedoChroma(rockColor, 1.0 - 0.50 * paletteWeight);
    const float openDust = (0.08 + 0.14 * dryness) * (1.0 - under);
    color = lerp(color, 0.58 * dust, paletteWeight * openDust);
    const float rockTexture = paletteWeight * smoothstep(0.02, 0.14, m.rockAll);
    const float3 rockAlbedo = bedrock * lerp(1.0, m.stone.color, rockTexture);
    // Where soil blankets the bedrock, it also dilutes the loose fragments.
    // The scree texture varies the mix within the luminance of its constituents.
    const float3 fragments = WithAlbedoChroma(rockAlbedo, 1.0 - 0.25 * paletteWeight);
    const float baseFragmentShare = lerp(0.28, 0.58, smoothstep(0.0, 0.25, m.rock));
    const float fragmentShare = saturate(baseFragmentShare + 0.40 * paletteWeight * (dot(m.scree.color, ALBEDO_LUMINANCE) - 1.0));
    const float3 screeAlbedo = lerp(color, fragments, fragmentShare);
    color = lerp(lerp(color, screeAlbedo, m.screeWeight), rockAlbedo, m.rock);

    color = lerp(color, lerp(float3(0.50, 0.42, 0.30), VOLCANIC_ASH, volcanic) * lerp(1.0, m.sand.color, m.sandAmount), m.beach); // beach, black on lava
    color = lerp(color, float3(0.85, 0.86, 0.90) * m.snowColor, m.snow);
    // The canopy the objects do not draw, the trees' in their stands and the shrubs' in the open, a Boolean canopy: of the
    // footprint -log(1 - cover), the share not drawn; the ground under a drawn crown is hidden by it anyway; seen from the
    // side, more crowns hide the ground. The trees stand at their height (docs/recherche-vegetation.md, v3): the crowns of
    // those not drawn, as high as they are (PlantsDrawn), which the view ray crosses before it meets the ground at q. Three
    // slabs of crowns, each with the share of the woods near its own foot, seen at its distance from q (the universal rule):
    // a forest's edge stands as a wall, hides the clearing behind it, and the crowns move with the parallax of their
    // height, as the plants that take over from them, whole, do. The shrubs, low, at q.
    const float trees = TreesHere(v), shrubs = ShrubsHere(v);
    float3 slabs = 0.0, depth = 0.0, shrubSlabs = SHRUB_HEIGHT, shrubDepth;
    const bool wooded = v.trees * v.cold * v.able > 0.0;
    const float treesDrawn = wooded ? PlantsDrawn(v.height, gPlantView.x, gPlantView.y, cellSize, slabs, depth) : 0.0;
    const float shrubsDrawn = shrubs > 0.0 ? PlantsDrawn(SHRUB_HEIGHT, gPlantView.x, gPlantView.y, cellSize, shrubSlabs, shrubDepth) : 0.0;
    shrubSlabs *= ShrubClimateMeanHeight(ShrubClimate(v, m.temperature));
    const float shrubsFar = 1.0 - pow(saturate(1.0 - shrubs), 1.0 - shrubsDrawn);
    const float seenAngle = max(gPlantView.z, 0.2), rayAngle = max(gPlantView.z, 0.05);
    const float3 ray = gRay.x * faceX.xyz + gRay.y * faceY.xyz + gRay.z * faceZ.xyz; // planet frame, as q
    const float3 level = (ray + gPlantView.z * (up.x * faceX.xyz + up.y * faceY.xyz + up.z * faceZ.xyz)) / rayAngle; // per m of height
    float treesFar = 0.0, treesThrough = 1.0, hit = 0.0, hitHeight = 0.0;
    float3 hitAt = 0.0;
    if (wooded && treesDrawn < 1.0)
    {
        // The woods at the middle slab's foot, seen at its distance from q; the top slab's the same, the low one's between
        // it and q's. Where the slabs' feet lie within the pixel, q's for all.
        const float shift = slabs.y / rayAngle;
        float middle = trees;
        if (shift > footprint)
        {
            Vegetation slab = v;
            slab.shrubs = 0.0; // the woods only
            WoodsAt(q - level * slabs.y, max(pixel, log2(shift)), slab);
            middle = TreesHere(slab);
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
    const float shrubsThrough = pow(saturate(1.0 - shrubsFar), 1.0 / seenAngle);
    const float canopy = 1.0 - (1.0 - treesFar) * (1.0 - shrubsFar);
    const float canopySeen = 1.0 - treesThrough * shrubsThrough;
    const float canopyHeight = hitHeight + treesThrough * (1.0 - shrubsThrough) * shrubSlabs.y; // seen over the ground
    // The relief is the trees' crowns', 2 to 16 m, where the ray meets them: a thicket of shrubs, low and fine, reads
    // smooth beside a forest.
    Texture crowns = FlatTexture();
    const float tall = treesFar / max(canopy, 1e-6);
    if (canopySeen > 0.0)
        crowns = DetailBands(hit > 1e-4 ? hitAt / hit : q, pixel, 1.0, 4.0, CANOPY_RELIEF.x * tall, CANOPY_RELIEF.y * tall, 0x51C3u);
    const float3 species = float3(treesFar * v.conifer, treesFar * (1.0 - v.conifer), shrubsFar) / max(treesFar + shrubsFar, 1e-6);

    Ground g;
    g.under = under;
    g.canopy = canopySeen;
    g.nearer = hitHeight / rayAngle;
    const float canopyChroma = 1.0 - paletteWeight * (0.10 + 0.10 * mixedCover + 0.12 * dryness);
    g.canopyAlbedo = saturate(WithAlbedoChroma(CanopyColor(m, species, v.aridity) * crowns.color, canopyChroma));
    const float mossSite=MossClimate(v.aridity,v.season)*MossShelter(g.under)*
                         (1.0-max(m.snow,max(m.beach,m.rock)))*saturate(dot(up,normal))*v.able;
    const MossMaterial moss=GroundMoss(q,pixel,mossSite);
    color=lerp(color,moss.albedo,moss.weight);
    g.detailScale = lerp(1.0, 0.5, max(m.snow, m.beach));
    const float3 soilSlope=lerp(m.textureSlope*(1.0-m.snow)+m.snow*m.snowSlope,
                                TangentSlope(moss.slope,normal),moss.weight);
    g.slope = lerp(soilSlope, TangentSlope(crowns.slope, normal), canopySeen);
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
        g.canopyAlbedo = saturate(g.canopyAlbedo * (1.0 + float3(1.13, 1.24, 0.95) * variation));
        g.slope += TangentSlope(bands.slope * (aerial * lerp(roughness, canopySlope, canopySeen)), normal);
    }
    g.albedo = saturate(color);
    const float cavity = lerp(lerp(lerp(1.0, m.sand.cavity, m.sandAmount) * lerp(1.0, m.soil.cavity, m.soilAmount), lerp(1.0, m.scree.cavity, TEXTURE_DETAIL), m.screeWeight),
                              lerp(1.0, m.stone.cavity, TEXTURE_DETAIL), m.rock);
    g.cavity = lerp(1.0, cavity, 1.0 - m.snow);
    // The diagnostic views, in the order of D3DApp's names: the decisions' weights, before the layers cover
    // each other, and the fields they are made of.
    const float view = taa.y;
    g.diagnostic = view < 1.5 ? m.snow : view < 2.5 ? m.rock : view < 3.5 ? saturate(elevation / 6000.0)
                 : view < 4.5 ? saturate(slopeSpread) : view < 5.5 ? m.screeWeight : view < 6.5 ? m.grassAmount
                 : view < 7.5 ? m.sandAmount : view < 8.5 ? m.beach : view < 9.5 ? smoothstep(0.30, 0.55, m.humidity)
                 : view < 11.5 ? m.rockAll : view > 25.5 ? saturate(gPlantView.x / 4000.0) : view > 24.5 ? saturate(canopyHeight / 64.0)
                 : view > 23.5 ? saturate(elevation / 6000.0) : view > 22.5 ? saturate((v.season + 30.0) / 70.0)
                 : view > 21.5 ? saturate(m.humidity) : view > 20.5 ? saturate((m.temperature + 30.0) / 70.0) : view > 19.5 ? treesFar
                 : view > 18.5 ? BiomeClass(v, m.temperature) / 8.0 : view > 17.5 ? canopy
                 : 0.0; // the objects' view: black ground; the forest's, the canopy; the biome's, its class; the climate's
                        // temperature and growing season, -30 to 40 C, and humidity; the elevation, 0 to 6 km; the height
                        // of the surface seen over the ground, 0 to 64 m, the canopy's; the distance, 0 to 4 km, as is
    return g;
}

#include "TerrainShipShadow.hlsli"
Texture2D<float> citySunMap : register(t53);
Texture2D<float> charSunMap : register(t54);
float CityShadowOn(float3 p){
    if(cityLandGrid.w<.5)return 1;
    float4 c=mul(float4(p,1),citySunShadow);float3 q=c.xyz/c.w;
    float2 uv=q.xy*float2(.5,-.5)+.5;
    if(any(uv<0)||any(uv>1)||q.z<0||q.z>1)return 1;
    float lit=0;
    [unroll]for(int y=-1;y<=1;++y)[unroll]for(int x=-1;x<=1;++x){
        int2 t=int2(uv*4096)+int2(x,y);
        float d=all(t>=0)&&all(t<4096)?citySunMap.Load(int3(t,0)):1;
        lit+=smoothstep(q.z-.00012,q.z-.00002,d);
    }
    float edge=min(min(uv.x,uv.y),min(1-uv.x,1-uv.y));
    return lerp(1,lit/9,smoothstep(0,.045,edge));
}
float CharShadowOn(float3 p){
    if(charShadowInfo.x<.5)return 1;
    float4 c=mul(float4(p,1),charSunShadow);float3 q=c.xyz/max(c.w,1e-6);
    float2 uv=q.xy*float2(.5,-.5)+.5;
    if(any(uv<0)||any(uv>1)||q.z<0||q.z>1)return 1;
    const int side=int(round(1.0/max(charShadowInfo.y,1e-5)));
    float lit=0;
    [unroll]for(int y=-1;y<=1;++y)[unroll]for(int x=-1;x<=1;++x){
        int2 t=int2(uv*side)+int2(x,y);
        float d=all(t>=0)&&all(t<side)?charSunMap.Load(int3(t,0)):1;
        lit+=smoothstep(q.z-.00065,q.z-.00025,d);
    }
    float edge=min(min(uv.x,uv.y),min(1-uv.x,1-uv.y));
    return lerp(1,lit/9,smoothstep(0,.045,edge));
}


// sunOut: the light the sun alone gives, for the clouds' shade in the atmosphere pass (Clouds.hlsli, CloudShadeAt).
float4 PSMain(PSInput input, out float4 sunOut : SV_TARGET1) : SV_TARGET
{
    sunOut = 0.0;
    if (lightDir.w > 1.5) // wireframe: bright lines, unlit (screen-space derivatives mean nothing on lines)
        return float4(SrgbToLinear(input.elevation < 0.0 ? float3(0.3, 0.6, 1.0) : float3(0.6, 1.0, 0.5)), 1e-3);

    // Smooth shading from the vertices' normals, plus the fine detail. The triangle normal also
    // supplies the inclination of a resolved wall and the faceted comparison (key R).
    const float3 up = normalize(input.dir);
    const float3 dpdx = ddx(input.pos), dpdy = ddy(input.pos);
    const float3 faceCross = cross(dpdy, dpdx);
    const float faceArea2 = dot(faceCross, faceCross);
    const float3 faceNormal = faceArea2 > 1e-20 ? faceCross * rsqrt(max(faceArea2, 1e-20)) : up;
    const float faceUp = dot(faceNormal, up);
    const float3 outwardFace = faceUp < 0.0 ? -faceNormal : faceNormal;
    const float2 seaDx=ddx(input.seaParam),seaDy=ddy(input.seaParam);
    const float footprint = sqrt(max(dot(dpdx, dpdx), dot(dpdy, dpdy))); // pixel size (m)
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
    // The sun's share the relief leaves lit (Shadows.hlsli): its disc above the mesh's horizon, interpolated between the
    // vertices, its mean over the horizons the pixel spans; times what the relief finer than the mesh leaves lit.
    const float horizonSpread = sqrt((ddx(input.horizon) * ddx(input.horizon) + ddy(input.horizon) * ddy(input.horizon)) / 12.0);
    float3 splineSurface;
    float splineElevation, splineWeight;
    const float3 splineNormal = SplineNormal(input.chart, input.corner, up, splineSurface, splineElevation, splineWeight);
    float fineWeight, fineElevation, fineUncertainty;
    float4 fineInland;
    float3 fineFlow;
    uint4 fineNear;
    const float3 fineNormal = FineNormal(up, fineWeight, fineElevation, fineInland, fineFlow, fineUncertainty, fineNear);
    const float fineCell = FineGridCell();
    // The fine grid lights the ground from face cells of FINE_LIGHT_MIN_CELL; the materials are decided on it further down.
    const float lightWeight = fineWeight * smoothstep(FINE_LIGHT_MIN_CELL, 2.0 * FINE_LIGHT_MIN_CELL, 2.0 * faceParams.x / faceParams.w);
    // The screen relief, where on, takes over from both: the true relief down to its texels, whatever the grid's cells.
    float screenWeight, screenElevation;
    float4 screenInland;
    float3 screenPosition;
    float4 screenGround;
    float3 screenFlow;
    const float3 screenNormal = ScreenNormal(input.position.xy, up, screenWeight, screenElevation, screenInland, screenPosition,
                                             screenGround, screenFlow);
    const float3 vertexNormal = normalize(lerp(normalize(lerp(normalize(lerp(normalize(input.normal), splineNormal, splineWeight)),
                                                              fineNormal, lightWeight)), screenNormal, screenWeight));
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
    const float sunShare = SunAboveHorizon(dot(up, lightDir.xyz), input.horizon, horizonSpread)
                         * FinerReliefLit(dot(normalize(lerp(normalize(input.normal), screenNormal, screenWeight)), lightDir.xyz),
                                          lerp(input.slopeSpread, slopeSpread, screenWeight))
                         * ShipShadowOn(input.pos) * CityShadowOn(input.pos) * CharShadowOn(input.pos);
    float elevation = lerp(lerp(lerp(input.elevation, splineElevation, splineWeight), fineElevation, fineWeight), screenElevation,
                           screenWeight);
    const float4 inlandSample = lerp(lerp(input.inland, fineInland, fineWeight), screenInland, screenWeight);
    float waterLevel = inlandSample.y / max(inlandSample.x, 1e-8);
    float waterDepth = inlandSample.z / max(inlandSample.x, 1e-8);
    float3 waterFlow = lerp(lerp(input.water.xyz, fineFlow, fineWeight), screenFlow, screenWeight) / max(inlandSample.x, 1e-8);
    // Independent water coverages: a dry positive vertex cannot reclassify a whole coastal triangle as a lake.
    // Premultiplication excludes dry heights from the water stage; the fine grid supplies its own wetness.
    const float elevationSpread = ElevationSpread(slopeSpread, cellSize);
    // The limits drawn on the heights (tree line, snow, the shore's bands) widen also by what the grid cannot place
    // between its samples: drawn sharp on its interpolation, they followed its cells, diamonds and steps that shift as
    // the grid slides (docs/principes.md). The coast keeps its own per-pixel contour.
    const float gridUncertainty = (1.0 - screenWeight) * fineWeight * fineUncertainty;
    const float materialSpread = sqrt(elevationSpread * elevationSpread + gridUncertainty * gridUncertainty);
    float oceanCoverage = 1.0 - SpreadStep(-1.0, 1.0, elevation, elevationSpread);
    // On the screen relief the sea's edge is its contour at the texels, antialiased across the pixel: spread over the
    // heights of a whole cell, the coast blurred into a band where the shelf is flat.
    const float screenOceanAA = max(abs(ddx(elevation)) + abs(ddy(elevation)), 0.02);
    oceanCoverage = lerp(oceanCoverage, 1.0 - smoothstep(-0.5 * screenOceanAA, 0.5 * screenOceanAA, elevation), screenWeight);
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
    const float coastSupport = 1.0 - smoothstep(2.0 * heightBand, 3.0 * heightBand, abs(elevation));
    // A channel's band: its edge's distance on the grid, within 0.8 to 1.2 samples. Interpolated across a channel
    // narrower than the samples, that distance stays under half a sample. Partly wet samples mark a lake's shore;
    // along a river they spread its filtered wetness over the band already kept (spec-eaux-interieures.md).
    const bool lakeBands = !ErosionRivers();
    const float bandScale = lakeBands ? 1.0 : lerp(CONTOUR_CHANNEL_BAND.x, CONTOUR_CHANNEL_BAND.z,
                                                   smoothstep(CONTOUR_CHANNEL_BAND.y, CONTOUR_CHANNEL_BAND.w, sampleCell));
    const float riverSupport = 1.0 - smoothstep(2.0 * bandScale * sampleCell, 3.0 * bandScale * sampleCell, abs(inlandSample.w));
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
    // At the limb a screen stencil may miss the sphere. Its fallback is the filtered mesh/fine-grid water,
    // not an unbounded second terrain evaluation inside the pixel shader. Both use the same wet moments.
#ifdef PIXEL_SCREEN_RELIEF
    // The screen relief at full weight (PixelShaderScreen.hlsl, D3DApp::Draw): never refined; known to the compiler.
    const float refine = 0.0;
#else
    const float refine = (1.0 - screenRelief.z) * unresolved * max(coastSupport, max(riverSupport, mixedShore));
#endif
    const float dryBound = max(2.0 * footprint, 20.0);
    float preciseElevation = elevation, preciseClearance = -dryBound;
    float preciseLevel = waterLevel, preciseDepth = waterDepth;
    float preciseRiverCoverage = 0.0, preciseLakeClearance = -dryBound;
    float3 preciseFlow = waterFlow;
    // Two fine-derivative reductions broadcast any candidate across its 2x2 quad, without requiring wave ops.
    const float candidate = refine > 0.0 ? 1.0 : 0.0;
    const float rowCandidate = saturate(candidate + abs(ddx_fine(candidate)));
    const float evaluateContour = rowCandidate + abs(ddy_fine(rowCandidate));
    // The contour's rung by what it places (docs/spec-eaux-interieures.md). A shore is the terrain's own level line: near
    // the sea's level or a lake's, the whole relief at the pixel. A channel is narrower than the grid's samples, its
    // valley is not: the grid's ground, and the channels alone at the pixel (gErosionWater), the same wet fraction.
    // A channel's candidate takes the whole relief only within two height bands of a shore's level, where that shore is
    // a full candidate itself: in the band's fade the grid's height lies past any shore, and the steep walls of a valley
    // the grid cannot resolve widen that band along every river. Decided per wave, so that its lanes never run both.
    float shore = 0.0;
    [branch] if (refine > 0.0)
    {
        const bool channels = ErosionRivers() && max(riverSupport, mixedShore) > 0.0;
        shore = !channels || coastSupport >= 1.0 ? 1.0 : 0.0;
        [branch] if (shore <= 0.0)
            shore = lakeHere > 0.0 && abs(elevation - lakeHere) < 2.0 * heightBand ? 1.0 : 0.0;
    }
    const bool wholeRelief = WaveActiveAnyTrue(shore > 0.0);
    [branch] if (evaluateContour > 0.0)
    {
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
            preciseLakeClearance = max(gLakeClearance, -dryBound);
            preciseFlow = gWaterFlow;
        }
        else
        {
            gErosionWater = true;
            const ErosionRiver river = ErosionRiversNear(at, max(ReliefCellKm(), gRiverCellKm), elevation, elevation, 0.0,
                                                         fineWeight > 0.0 ? fineNear : (uint4)EROSION_NEAR_UNKNOWN);
            gErosionWater = false;
            // The channels' water as ReliefFinishGround draws it, without the terrain's clamps: their wet fraction and
            // mean cut at the pixel; the terminal lake's clearance from the grid's height, off the lake's level here.
            preciseRiverCoverage = river.stage > 0.0 ? river.coverage : 0.0;
            preciseLakeClearance = river.lakeLevel > 0.0 ? max(river.lakeLevel - elevation, -dryBound) : -dryBound;
            const float depth = max(river.stage > 0.0 ? river.cut : 0.0, max(preciseLakeClearance, 0.0));
            preciseLevel = max(0.0, max(river.stage, river.lakeLevel));
            preciseDepth = depth / max(max(preciseRiverCoverage, preciseLakeClearance > 0.0 ? 1.0 : 0.0), 1e-8);
            preciseFlow = preciseLevel > 0.0 ? river.flow * saturate(river.cut / max(depth, 1e-3)) : 0.0;
        }
    }
    // Every lane of a derivative quad evaluates together, including a mixed lake shore at the end of a candidate
    // band. A dry fallback must never participate in a derivative of the freshly evaluated water field.
    const float oceanAA = max(abs(ddx(preciseElevation)) + abs(ddy(preciseElevation)), 0.02);
    const float liquidAA = max(abs(ddx(preciseClearance)) + abs(ddy(preciseClearance)), 0.02);
    const float preciseOcean = 1.0 - smoothstep(-0.5 * oceanAA, 0.5 * oceanAA, preciseElevation);
    // A dry plane can coincide exactly with its drainage stage. Zero clearance is dry, never half water;
    // centre-symmetric AA would flood every such floor with a 50% reflective ribbon in distant views.
    const float lakeAA = max(abs(ddx(preciseLakeClearance)) + abs(ddy(preciseLakeClearance)), 0.02);
    const float preciseInland = ErosionRivers() ? max(preciseRiverCoverage, smoothstep(0.0, 0.5 * lakeAA, preciseLakeClearance))
                                              : smoothstep(0.0, 0.5 * liquidAA, preciseClearance);
    oceanCoverage = lerp(oceanCoverage, preciseOcean, refine);
    // Only a mesh that resolves the shore can occlude its water. A mixed, coarse triangle is lifted by
    // its dry vertices over the sea and otherwise cuts the pixel's coastline back to a moving mesh edge.
    const float shoreMeshReach = (1.0 - screenWeight)
                                * (1.0 - smoothstep(0.5 * SHORE_BASELINE, SHORE_BASELINE, max(input.cellSize, footprint)));
    // Expand the sphere equation about its sea-level radius to keep metre-scale heights precise.
    const float3 seaOffset = input.pos + float3(camPlane.xy, faceParams.z);
    const float rasterHeight = seaOffset.z + 0.5 * dot(seaOffset, seaOffset) / faceParams.y - input.seaHeight;
    const float rasterAA = max(abs(ddx(rasterHeight)) + abs(ddy(rasterHeight)), 0.10);
    const float rasterWet = 1.0 - smoothstep(0.5 * rasterAA, rasterAA, rasterHeight);
    // The lifted surface occludes the sea only where the view sees it apart from the sea beneath: its parallax over
    // the sea level exceeds what the mesh can place, its cell. Seen from above, a coarse coastal triangle hides
    // nothing, and its zero crossing drew the cells' saw teeth along the coast.
    const float cosView = max(abs(dot(normalize(input.pos), up)), 0.05);
    const float parallax = max(rasterHeight, 0.0) * sqrt(1.0 - cosView * cosView) / cosView;
    const float shoreMeshWeight = shoreMeshReach * smoothstep(0.5 * input.cellSize, input.cellSize, parallax);
    oceanCoverage = lerp(oceanCoverage, min(oceanCoverage, rasterWet), shoreMeshWeight);
    // Blend wet moments before decoding. Interpolating conditional depths/stages with dry values changed the water
    // colour and current as the fine grid, pixel contour and screen samples exchanged their weights on approach.
    const float3 waterMoments = lerp(float3(inlandCoverage, inlandCoverage * waterLevel, inlandCoverage * waterDepth),
                                     float3(preciseInland, preciseInland * preciseLevel, preciseInland * preciseDepth), refine);
    const float3 flowMoment = lerp(inlandCoverage * waterFlow, preciseInland * preciseFlow, refine);
    inlandCoverage = waterMoments.x >= INLAND_MIN_COVERAGE ? waterMoments.x : 0.0;
    // The contour query decides water, not the bandwidth of land materials or their existing fine normals.
    // Feeding its finer height to coarse snow/material decisions introduces a new high-frequency pattern in orbit.
    const float waterBedElevation = lerp(elevation, preciseElevation, refine);
    waterLevel = waterMoments.y / max(inlandCoverage, 1e-8);
    waterDepth = waterMoments.z / max(inlandCoverage, 1e-8);
    waterFlow = flowMoment / max(inlandCoverage, 1e-8);
    const float sea = inlandCoverage + (1.0 - inlandCoverage) * oceanCoverage;
    // The point the materials and the fine detail are looked up at: on the spline surface, where the view ray
    // meets it, one Newton step from the triangle; on the triangle where the spline does not apply.
    float3 surfacePos = input.pos;
    const float3 ray = normalize(input.pos);
    const float along = dot(ray, splineNormal);
    if (SPLINE_SURFACE > 0.0 && splineWeight > 0.0 && abs(along) > 0.05)
        surfacePos += ray * (SPLINE_SURFACE * splineWeight * dot(splineSurface - input.pos, splineNormal) / along);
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
    float cavity = 1.0, under = 0.0, canopy = 0.0, nearer = 0.0;
    float3 canopyAlbedo = 0.0;
    gPlantView = float3(length(input.pos), taa.w, saturate(-dot(ray, up))); // the placement's pixel angle
    gRay = ray;
    float diagnostic = 0.0; // the diagnostic view's weight
    if (sea < 1.0)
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
        const float3 shoreNormal = normalize(lerp(normalize(lerp(coarseCover, fineNormal,
                                                            fineWeight * smoothstep(0.5 * SHORE_BASELINE, SHORE_BASELINE, fineCell))),
                                                  screenNormal, screenWeight));
        // Prefer the fine height field when the mesh filters wavelengths admitted by the cover support.
        const float fineCover = fineWeight * smoothstep(0.5 * SHORE_BASELINE, SHORE_BASELINE, MESH_BAND_LIMIT * input.cellSize);
        float wideCover = fineCover * (1.0 - smoothstep(0.75 * SHORE_BASELINE, SHORE_BASELINE, fineCell));
        const float coarseFineCover = fineCover - wideCover;
        float3 wideNormal = up;
        [branch] if (wideCover > 0.0 && screenWeight < 1.0)
            wideCover *= FineCoverNormal(up, fineElevation, fineCell, wideNormal);
        const float coverWeight = coarseFineCover + wideCover;
        const float3 broadCover = normalize(coarseCover * (1.0 - coverWeight) + fineNormal * coarseFineCover + wideNormal * wideCover);
        // The wide baseline spans cliffs and terraces. On a resolved wall, even the centred local normal
        // can average over the cliff edge. Use the rendered slope where the fine field cannot resolve it.
        const float3 localCover = normalize(lerp(input.decision, fineNormal, fineWeight));
        const float localUp = dot(localCover, up), faceCosine = abs(faceUp);
        const float faceSupport = smoothstep(2.0 * DECISION_BASELINE, 6.0 * DECISION_BASELINE, sampleCell)
                                * (1.0 - smoothstep(0.5 * SHORE_BASELINE, SHORE_BASELINE, max(sampleCell, footprint)));
        const float lostSlope = smoothstep(0.03, 0.12, localUp - faceCosine);
        const float faceWeight = (1.0 - fineWeight) * faceSupport * lostSlope * (1.0 - smoothstep(0.58, 0.76, faceCosine));
        const float wallWeight = max(1.0 - smoothstep(0.57, 0.72, localUp), faceWeight);
        const float3 wallNormal = normalize(lerp(localCover, outwardFace, faceWeight));
        const float3 meshCover = normalize(lerp(broadCover, wallNormal, wallWeight));
        const float3 coverNormal = normalize(lerp(meshCover, screenNormal, screenWeight));
        const float coarseOctaves = max(log2(input.cellSize / SHORE_BASELINE), 0.0);
        const float fineOctaves = max(log2(fineCell / SHORE_BASELINE), 0.0);
        const float wideOctaves = lerp(coarseOctaves, fineOctaves, coverWeight);
        const float wallOctaves = max(log2(sampleCell / DETAIL_MIN_WAVELENGTH), 0.0);
        const float decisionSpread = lerp(slopePerOctave * sqrt(lerp(wideOctaves, wallOctaves, wallWeight)), screenSpread, screenWeight);
        const Ground ground = GroundAt(q, elevation, up, coverNormal, shoreNormal, sinLat, poleward, log2(footprint),
                                       dqdx, dqdy, geology, lerp(input.geology.w, screenGround.y, screenWeight), decisionSpread,
                                       materialSpread, input.cellSize, footprint);
        albedo = ground.albedo;
        cavity = ground.cavity;
        under = ground.under * (1.0 - sea);
        canopy = ground.canopy * (1.0 - sea);
        nearer = ground.nearer * (1.0 - sea);
        canopyAlbedo = ground.canopyAlbedo;
        diagnostic = ground.diagnostic * (1.0 - sea);
        if (lightDir.w < 0.5)
        {
            // Small-scale grain modulates diffuse light on the tangent plane.
            // Combine it before rolloff so coincident peaks cannot turn a thin border into a bright facet.
            float3 grain = ground.detailScale * detail + ground.slope;
            grain -= dot(grain, vertexNormal) * vertexNormal;
            const float matteSlope = 0.40;
            normal = normalize(vertexNormal - grain * rsqrt(1.0 + dot(grain, grain) / (matteSlope * matteSlope)));
        }
    }

    // The sea's surface (Sea.hlsli): the water's own normal, its waves on the vertical, never the coast's.
    SeaSurface water = (SeaSurface)0;
    if (oceanCoverage > 0.0 && inlandCoverage < 1.0)
        water = SeaSurfaceAt(input.pos, dpdx, dpdy, q, log2(footprint), up, ClimateAt(materialSampler, PlanetDirection(up), footprint).y,
                             0.0, waterBedElevation, elevationSpread, sunShare,input.seaParam,seaDx,seaDy,input.seaHeight);
    if (inlandCoverage > 0.0)
    {
        const SeaSurface river = InlandWaterAt(input.pos, q, log2(footprint), up, waterLevel, waterDepth, waterFlow, sunShare);
        const float blend = inlandCoverage / max(sea, 1e-8);
        water.radiance = lerp(water.radiance, river.radiance, blend);
        water.sunRadiance = lerp(water.sunRadiance, river.sunRadiance, blend);
        water.foam = lerp(water.foam, river.foam, blend);
        water.glint = lerp(water.glint, river.glint, blend);
        water.wind = lerp(water.wind, river.wind, blend);
        water.moving = lerp(water.moving, river.moving, blend);
        water.foamFresh = lerp(water.foamFresh, river.foamFresh, blend);
        water.foamOld = lerp(water.foamOld, river.foamOld, blend);
        water.crest = lerp(water.crest, river.crest, blend);
    }

    // Continuous validation channels distinguish a dark material, cavity and
    // canopy transport without painting an exposure correction over the scene.
    if(abs(taa.y-46.0)<0.5) return float4(under,cavity,CanopyLight(under,0.0,dot(up,lightDir.xyz)).sky,1e-3);
    if(abs(taa.y-47.0)<0.5) return float4(albedo,1e-3);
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
    const float3 planetUp = PlanetDirection(up); // for the planet map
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

    // Lighting through the atmosphere (docs/log/spec-rendu.md, step B): the sun, filtered by the air above the
    // point, plus the light of the whole sky, less on slopes that face away from it.
    const float3 sun = lightDir.xyz;
    const float h = max(input.elevation, 0.0) / 1000.0, muS = dot(up, sun), ground = RegionalGround(planetUp);
    // Micro-shadows: the cavity closes a cone around the normal that also cuts the sun's light (after Naughty
    // Dog, Uncharted 4), relative to the cavity's mean so that far ground, where textures fade, keeps its light.
    const float lit = abs(dot(normal, sun)), occlusion = saturate(0.85 * cavity);
    const float microShadow = saturate(saturate(lit + 2.0 * occlusion * occlusion - 1.0) / max(saturate(lit + 2.0 * 0.85 * 0.85 - 1.0), 1e-3));
    const float3 sunLight = SUN_ILLUMINANCE * SunTransmittance(h, muS, ground) * saturate(dot(normal, sun)) * sunShare;
    const float3 skyLight = SkyIrradiance(h, muS, ground) * (0.5 + 0.5 * dot(normal, up));
    // Under the plants' crowns, drawn or not, which cast no shadow: the ground's light through their gaps, toward the sun
    // and the sky, as a Boolean canopy lets it through; the canopy beyond the objects over it (docs/recherche-vegetation.md).
    const CanopyTransport canopyLight=CanopyLight(under,0.0,muS);
    const float3 canopyBounce=SUN_ILLUMINANCE*SunTransmittance(h,muS,ground)*sunShare*canopyLight.sunScatter*float3(0.45,0.65,0.32);
    const float3 floorLight = sunLight * microShadow * canopyLight.direct + skyLight * cavity * canopyLight.sky + canopyBounce*cavity;
    const float sideLight = 1.0 - CANOPY_SIDE_LIGHT.x * pow(1.0 - gPlantView.z, CANOPY_SIDE_LIGHT.y); // as the drawn plants seen from there
    const float3 groundRadiance = lerp(albedo * floorLight, canopyAlbedo * (sunLight + skyLight) * sideLight, canopy) / PI;

    // The direct solar share is kept separately for cloud shadows (AtmospherePass.hlsl). For water, include its
    // specular sun glint; the reflected sky remains in the non-solar part and is not darkened by the cloud.
    const float3 groundSunLight = sunLight * microShadow * canopyLight.direct + canopyBounce*cavity;
    const float3 groundSunRadiance = lerp(albedo * groundSunLight,
        canopyAlbedo * sunLight * sideLight, canopy) / PI;
    sunOut = float4(lerp(groundSunRadiance, water.sunRadiance, sea), 0.0);

    const float3 radiance = lerp(groundRadiance, water.radiance, sea);
    return float4(radiance, (sea > 0.5 && water.moving > 0.02 ? -1.0 : 1.0) * (length(input.pos) - nearer) / 1000.0);
}
