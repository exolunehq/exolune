#ifndef MEADOW_HLSLI
#define MEADOW_HLSLI
// Frame taa.z. The older flight controls select their original shapes and materials.
static const unsigned int MEADOW_SURFACE_FLAG = 16384u;
static const unsigned int MEADOW_PALETTE_SHIFT = 15u;
static const unsigned int BIOME_SEASON_FLAG = 1u << 19;
static const unsigned int MEADOW_PIGMENT_PALETTE = 2u, MEADOW_LIGHT_PALETTE = 3u;
#ifdef __cplusplus
enum class BiomeReview { Off, Original, Season };
enum class MeadowPalette : unsigned int { Off, Original, Pigment = MEADOW_PIGMENT_PALETTE, Light = MEADOW_LIGHT_PALETTE };
#else
bool MeadowSurfaceEnabled() { return ((uint)(taa.z + 0.5) & MEADOW_SURFACE_FLAG) != 0u; }
uint MeadowPaletteIndex() { return ((uint)(taa.z + 0.5) >> MEADOW_PALETTE_SHIFT) & 3u; }

#ifdef MATERIALS_HLSLI
#include "CityLand.hlsli"
#ifdef VEGETATION_HLSLI
// The same thinning applies to resolved plants, distant canopy and light.
// Only existing climate-admitted species are invited into planted pockets.
void GardenCover(float4 site, inout Vegetation v) {
    [branch] if(cityLandGrid.w>1.5) {
        const float free=smoothstep(.72,1.65,site.x);
        const float scrub=(1.-site.y)*free;
        v.wood*=site.w;
        v.stand*=site.w;
        v.lightTrees*=site.w;
        v.shrub=max(v.shrub*scrub,site.z*free);
        v.lightShrubs=max(v.lightShrubs*scrub,site.z*free*v.shrubCold*v.able*v.shrubs);
        v.herbs*=max(scrub,site.z);
    }
}
#endif
float MeadowHabitat(Materials m, float soils, float trees, float slope)
{
    float habitat = smoothstep(0.30, 0.57, m.humidity) * smoothstep(0.25, 0.65, m.grassAmount)
        * smoothstep(0.24, 0.68, soils) * (1.0 - smoothstep(0.32, 0.78, trees))
        * (1.0 - smoothstep(0.30, 0.66, slope));
    [branch] if (((uint)(taa.z + 0.5) & BIOME_SEASON_FLAG) != 0u)
    {
        // Mean of the warm half of the same annual sine used by VegetationAt.
        const float warmMean = m.temperature + (2.0 / 3.14159265) * m.amplitude;
        const float heat = SpreadStep(14.0, 20.0, warmMean, m.coldSigma);
        const float summerDrought = (1.0 - smoothstep(0.15, 0.40, m.warmHalfRain))
                                  * (1.0 - smoothstep(0.65, 0.84, m.humidity));
        // The same accepted tufts retain more clustered shoots on warm, summer-dry ground.
        habitat *= 1.0 - 0.75 * heat * summerDrought;
    }
    return habitat;
}

// Leaf reflectance in linear RGB. One planet-fixed 16 m noise octave varies green and cured leaves together
// on the ribbons and the terrain. OctaveFade integrates that variation out of larger pixel footprints.
float3 MeadowLeafAlbedo(Materials m, float3 q, float pixel)
{
    float patch = 0.0;
    const float fade = OctaveFade(4.0, pixel);
    [branch] if (fade > 0.0)
    {
        uint3 cell;
        float3 w;
        LatticePoint(q, (int)round(log2(detailOrigin.w)) - 4, cell, w);
        patch = fade * Noise1(cell + 0x4ad5u, w);
    }
    const float green = saturate(0.20 + 0.66 * smoothstep(0.28, 0.66, m.humidity)
                               + 0.16 * smoothstep(3.0, 15.0, m.temperature) + 0.18 * patch);
    float3 pigment = lerp(float3(0.201, 0.181, 0.079), float3(0.084, 0.150, 0.059), green);
    if (MeadowPaletteIndex() >= MEADOW_PIGMENT_PALETTE)
    {
        // Mature grass contains both green tissue and pale cuticle. Mix at equal linear luminance.
        const float y = dot(pigment, float3(0.2126, 0.7152, 0.0722));
        pigment = lerp(y.xxx, pigment, lerp(0.84, 0.68, green));
    }
    pigment = ColdPigment(SeasonalGrassReflectance(pigment, m.grassSeason), m.coldCover, m.grassSeason, m.local.z);
    return pigment * clamp(1.0 + 0.085 * patch + 0.105 * m.local.z, 0.86, 1.14);
}

// Open ribbons, reeds, dry tussocks and woodland fronds share their material at both scales.
float3 TuftPigment(float3 leaf, uint group, float season) {
    if (group==2u) return lerp(leaf,SeasonalGrassReflectance(float3(0.175,0.155,0.091),season),0.60);
    return group==3u ? leaf*float3(0.77,0.83,0.88) : leaf;
}
float4 TuftHabitatShares(Materials m,float trees,float slope,float river,float cluster,out float bareTufts) {
    const float loose=(1.0-m.snow)*(1.0-m.beach)*(1.0-m.rock);
    const float soils=loose*(1.0-m.screeWeight);
    const float sand=soils*m.sandAmount+(1.0-m.snow)*m.beach;
    bareTufts=TUFT_COVER.y*(sand+soils*m.soilAmount)*(1.0-0.7*trees);
    return float4(TUFT_COVER.x*soils*m.grassAmount*(1.0-0.72*trees),
        TUFT_HABITAT_COVER.z*loose*river*(1.0-0.40*trees)*(1.0-smoothstep(0.55,1.0,slope)),
        TUFT_HABITAT_COVER.y*(1.0-m.snow)*(1.0-m.beach)*smoothstep(0.25,0.70,m.rock)*smoothstep(0.12,0.40,m.humidity)
            *(1.0-smoothstep(0.50,0.95,slope)),
        TUFT_HABITAT_COVER.x*cluster*soils*trees*smoothstep(0.12,0.44,m.humidity)*(1.0-smoothstep(0.48,0.88,slope)));
}

float4 MeanTuftHabitatShares(Materials m,float trees,float slope,float river) {
    float bare;
    float4 shares=TuftHabitatShares(m,trees,slope,river,0.82,bare);
    shares.z+=bare;
    return shares;
}

// Mean visible fraction of the existing three tuft octaves. The material takes over the projected,
// mesh-supported and distance fade of each size. At close range short leaves already cover part of the soil.
float MeadowResolved(float distance, float pixelAngle, float meshCell)
{
    const float3 size = float3(0.17678, 0.35355, 0.70711); // geometric means of octaves -3..-1
    const float3 safeRadius = min(84.0, (GROUND_OBJECT_WINDOW * 0.5 - 2.5) * float3(0.25, 0.5, 1.0));
    const float3 projected = size / max(distance * pixelAngle, 1e-5);
    const float3 visible = smoothstep(TUFT_PIXELS.x, TUFT_PIXELS.y, projected)
        * (1.0 - smoothstep(TUFT_CELLS.x, TUFT_CELLS.y, meshCell / size))
        * (1.0 - smoothstep(safeRadius * 0.36, safeRadius, distance));
    return dot(visible, float3(0.36, 0.34, 0.30));
}

// One clearance read per pixel, shared by soil, unresolved ribbons and turf.
float4 MeadowSite(float3 facePoint) {
    if(cityLandGrid.w>1.5) return CityGarden(facePoint);
    return float4(CityLegacyOccupied(facePoint)?0.:25.5,0,0,1);
}
float3 GardenSubstrate(float3 color, Materials m, float4 site) {
    // Warm fines on the gravel shoulders, more organic soil below the beds.
    // Keep the underlying grain, moisture, snow and local light response.
    const float3 fines=lerp(float3(.17,.115,.068),float3(.28,.247,.199),saturate(.51+.84*m.local.z));
    const float variation=.82+.45*m.local.y;
    color=lerp(color,fines*variation,.72*GardenGravel(site));
    return lerp(color,float3(.105,.068,.035)*variation,.68*site.z);
}
float MeadowGroundHabitat(Materials m, float trees, float slope, float elevation, float water, float4 site)
{
    const float soils = (1.0 - m.snow) * (1.0 - m.beach) * (1.0 - m.rock) * (1.0 - m.screeWeight);
    const float cover = MeadowHabitat(m, soils, trees, slope) * smoothstep(0.025, 0.40, elevation) * (1.0 - saturate(water));
    [branch] if(cityLandGrid.w>1.5) {
        const float lawn=.91*soils*(1.-smoothstep(.31,.66,slope))*smoothstep(.025,.40,elevation)*(1.-saturate(water));
        return lerp(cover,lawn*smoothstep(.47,1.15,site.x),GardenCut(site))*(1.-.54*site.z);
    }
    return cover > 0.001 && site.x>0. ? cover : 0.0;
}

float ApplyUnresolvedTuftsLeaf(inout float3 ground,Materials m,float3 q,float pixel,float4 shares,float down,
                               float resolved,float turf,float support,float4 site,bool hasLeaf,float3 cachedLeaf) {
    const float available=(1.0-resolved)*(1.0-turf)*support*(1.-GardenGravel(site));
    if (available<=0.001 || dot(shares,1.0)<0.001 || site.x<.52) return 0.0;
    const float tangent=sqrt(saturate(1.0-down*down))/max(0.22,down);
    // Mean squared size in a log-uniform octave, three density weights (1+1+0.92).
    const float2 shape = ColdTuftShape(m.coldCover);
    const float4 depth=(2.164*2.92/1.47)*shares*sqrt(pow(shape.x, 4.0)*tuftProjection[0]*tuftProjection[0]+
                                     (shape.x*shape.y)*(shape.x*shape.y)*tangent*tangent*tuftProjection[1]*tuftProjection[1]);
    const float total=dot(depth,1.0);
    const float cover=available*(1.0-exp(-total));
    const float3 leaf=hasLeaf?cachedLeaf:MeadowLeafAlbedo(m,q,pixel);
    const float3 pigment=((depth.x+depth.y)*leaf+depth.z*TuftPigment(leaf,2,m.grassSeason)
                         +depth.w*TuftPigment(leaf,3,m.grassSeason))/max(total,1e-6);
    ground=lerp(ground,pigment,cover);
    return cover;
}

float ApplyUnresolvedTufts(inout float3 ground,Materials m,float3 q,float pixel,float4 shares,float down,
                           float resolved,float turf,float support,float4 site) {
    return ApplyUnresolvedTuftsLeaf(ground,m,q,pixel,shares,down,resolved,turf,support,site,false,0.0);
}

float ApplyMeadowTurfLeaf(inout float3 ground, Materials m, float3 q, float pixel, float habitat, float resolved, out float3 leaf)
{
    const float cover = habitat * lerp(0.97, 0.70, resolved);
    const float grassDetail = clamp(dot(m.grass.color, float3(0.21, 0.72, 0.07)), 0.72, 1.28);
    leaf = MeadowLeafAlbedo(m, q, pixel);
    const float3 turf = leaf * lerp(1.0, grassDetail, 0.48) * lerp(0.96, 0.83, resolved);
    ground = lerp(ground, turf, cover);
    return cover;
}

float ApplyMeadowTurf(inout float3 ground, Materials m, float3 q, float pixel, float habitat, float resolved)
{
    float3 leaf;
    return ApplyMeadowTurfLeaf(ground, m, q, pixel, habitat, resolved, leaf);
}
#endif
#endif
#endif
