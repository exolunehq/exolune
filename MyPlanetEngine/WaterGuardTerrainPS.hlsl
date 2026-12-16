#define NO_MATERIAL_TEXTURES
#include "WaterGuardTerrain.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "Materials.hlsli"
#include "BeachSediment.hlsli"
#include "Shadows.hlsli"
#include "Objects.hlsli"
#include "WoodlandTerrainHandoff.hlsli"
#include "TreeCanopySeason.hlsli"
#include "FilteredVegetation.hlsli"
#include "Meadow.hlsli"
#include "SurfaceLighting.hlsli"
#include "ForestColumns.hlsli"

struct GuardRadiance
{
    float4 scene : SV_TARGET0;
    float4 sun : SV_TARGET1;
};

[earlydepthstencil]
GuardRadiance PSMain(WaterGuardVertex input)
{
    GuardRadiance result = (GuardRadiance)0;
    const float3 p = input.relativePosition;
    const float distance2 = dot(p, p);
    const float bed = input.surface.x;
    const float3 dx = ddx(p), dy = ddy(p);
    const float footprint = sqrt(max(dot(dx, dx), dot(dy, dy)));
    const float elevationSpread = length(float2(ddx(bed), ddy(bed))) * 0.2886751;
    const float horizonSpread = length(float2(ddx(input.surface.z), ddy(input.surface.z))) * 0.2886751;
    if (distance2 > WaterGuardReach * WaterGuardReach)
        return result;

    // Compare the premultiplied stage with the interpolated bed at mixed river/lake edges.
    // Water writes the mesh's Z so rock and trees behind it remain occluded from the eye.
    if (bed < 0.0 || (input.inland.x >= 0.5 && input.inland.y >= bed * input.inland.x && input.inland.z > 0.0))
    {
        result.sun.a = -1.0;
        return result;
    }

    const float3 up = normalize(input.up), normal = normalize(input.normal);
    const float3 planetUp = PlanetDirection(up);
    const float3 north = float3(faceX.y, faceY.y, faceZ.y);
    const float sinLat = dot(up, north);
    const float3 tangentNorth = north - sinLat * up;
    const float3 poleward = (sinLat < 0.0 ? -1.0 : 1.0) * tangentNorth * rsqrt(max(dot(tangentNorth, tangentNorth), 1e-12));
    const float3 q = detailOrigin.xyz + p.x * faceX.xyz + p.y * faceY.xyz + p.z * faceZ.xyz;

    // Resolve the diffuse cover at the bandwidth of this mesh and reflection target.
    // The terrain placement pass uses these same switches to evaluate cover without its photo textures.
    gMaterialTextures = 0.0;
    gHeightBlend = 0.0;
    gCellSize = input.meshScale.x;
    const float pixel = log2(max(max(footprint, gCellSize), 1.0));
    const Materials m = GroundMaterials(q, bed, up, normal, normal, sinLat, poleward, pixel, 0.0, 0.0,
                                        input.meshScale.y, elevationSpread, 0.0, input.geology.x);
    Vegetation vegetation = VegetationAt(m.temperature, m.humidity, m.coldSigma, m.amplitude, Exposure(planetUp, bed));
    const float grade = SlopeOf(dot(normal, up));
    const float shoreSigma = ((uint)taa.z & SHORE_FILTER_FLAG) != 0u ? elevationSpread : 0.0;
    const ShoreHabitat shore = ShoreAt(m, bed, grade, input.meshScale.z, planetUp, shoreSigma);
    vegetation.able = PlantGround(m) * EstablishedShoreCover(shore);
    vegetation.herbs *= (GameVegetation()?0.3+0.7*m.grassAmount:m.grassAmount)*(1.0-m.snow);
    const float distance=sqrt(distance2), down=saturate(-dot(p,up)/max(distance,1e-4));
    float3 sourceView=float3(distance,down,0.0);
    [branch] if (!VegetationAbsent() && vegetation.able > 0.0 && (vegetation.trees > 0.0 || vegetation.shrubs * vegetation.shrubCold > 0.0))
        WoodlandTerrainHandoff(q,pixel,m,bed,grade,p,up,vegetation,sourceView);
    const float4 gardenSite=MeadowSite(p);
    GardenCover(gardenSite,vegetation);

    const bool filtered=CanopyHandoffEnabled();
    FilteredStand stand=(FilteredStand)0;
    float3 leafPhase=0.0;
    [branch] if (filtered) stand=FilterStand(m,vegetation,planetUp,bed,footprint,down);
    else leafPhase=UnresolvedTreeSeason(m,vegetation,planetUp,bed,exp2(pixel));
    const float trees=TreesHere(vegetation);
    const float scale=ForestPixelScale(sourceView.z,sourceView.x,sourceView.y);
    float drawn=0.0;
    [branch] if (filtered || scale>1.0 || vegetation.layoutDensity!=1.0)
        drawn=PlantsDrawnOnly(vegetation.height,sourceView.x,taa.w*scale/WaterGuardStride,input.meshScale.x);
    const float floorTrees=WoodlandFloorCover(vegetation,sourceView.z,trees,drawn);
    const float volcano = input.surface.y;
    const float3 rock = RockColor(input.geology, m.humidity) * (1.0 + 0.7 * m.local.z);
    float3 albedo = lerp(GardenSubstrate(VegetatedGroundColor(m, vegetation),m,gardenSite), VOLCANIC_ASH, VOLCANIC_COVER * volcano);
    albedo = lerp(albedo, rock, lerp(0.40 * m.screeWeight, 1.0, m.rock));
    const float2 sediment = BeachSedimentMix(input.geology.x, volcano, m.local.y, m.sandyShore.w, grade);
    const float3 localSand = lerp(float3(0.50, 0.42, 0.30), VOLCANIC_ASH, volcano);
    float3 shingle = 1.0;
    [branch] if (((uint)detailAnchor.w & SHINGLE_SORTING_FLAG) != 0u && sediment.y * MarineSedimentCover(m, shore) > 0.001) {
        const float3 seaLevelPoint = q - planetUp * bed;
        const float coarse = ShingleCoarseShare(seaLevelPoint, bed, m.sandyShore.x, m.sandyShore.y, pixel);
        shingle = lerp(ShingleMatrixFactor(localSand), 1.0, coarse) * ShingleGravelTone(seaLevelPoint, pixel, coarse);
    }
    const float3 sand = BeachSedimentColor(localSand, sediment, 1.0, shingle);
    albedo = ShoreSubstrate(albedo, sand, lerp(0.72 * rock, float3(0.17, 0.16, 0.14), 0.62), shore);
    albedo = lerp(albedo, sand, m.beach);
    const float wet = max(m.shoreBands.x, 1.0 - smoothstep(0.05, 0.72, abs(input.inland.w)));
    albedo *= 1.0 - 0.58 * lerp(0.85, 0.55, m.rock) * wet;
    albedo = lerp(albedo, float3(0.85, 0.86, 0.90), m.snow);
    [branch] if (MeadowSurfaceEnabled() || filtered)
    {
        const float habitat = MeadowSurfaceEnabled()?MeadowGroundHabitat(m, floorTrees, SlopeOf(dot(normal, up)), bed, input.inland.x, gardenSite) * EstablishedShoreCover(shore):0.0;
        float turf=0.0;
        [branch] if (habitat > 0.0) turf=ApplyMeadowTurf(albedo,m,q,pixel,habitat,0.0);
        if (filtered) {
            const float4 shares=MeanTuftHabitatShares(m,floorTrees,grade,wet);
            const float ribbons=ApplyUnresolvedTufts(albedo,m,q,pixel,shares,down,0.0,turf,
                EstablishedShoreCover(shore)*(1.0-input.inland.x)*smoothstep(0.025,0.40,bed),gardenSite);
            albedo*=lerp(1.0,TuftIllumination(shares,down,dot(up,lightDir.xyz)),turf*(1.0-ribbons)+ribbons);
        }
    }

    const float h = bed * 0.001, haze = RegionalGround(planetUp);
    const float3 sun = lightDir.xyz;
    const float muS = dot(up, sun);
    const float3 transmittance = SunTransmittance(h, muS, haze);
    const float lit = SunAboveHorizon(muS, input.surface.z, horizonSpread);
    const CanopyTransport canopy = CanopyLight(filtered?FilteredShelter(vegetation,stand):GroundLightCover(vegetation)*(1.0-leafPhase.x), 0.0, muS);
    const float forestSun=min(canopy.direct,ForestEdgeVisibility(distance,bed,up,sun,muS));
    const float nl=saturate(dot(normal,sun));
    const float3 beam=SUN_ILLUMINANCE*transmittance*lit;
    const float3 sky=DirectionalSkyIrradiance(SkyIrradiance(h,muS,haze),transmittance,normal,up,sun,
                                               muS,clamp(input.surface.w,0.25,1.0));
    float3 solar=albedo*(beam*(nl*forestSun+canopy.sunScatter));
    float3 diffuse=albedo*sky*ForestSkyTransmission(canopy);
    [branch] if (filtered) {
        const float shrubDrawn=PlantsDrawnOnly(SHRUB_HEIGHT,sourceView.x,taa.w/WaterGuardStride,input.meshScale.x);
        const float3 through=float3(OpticalThrough(1.0-trees,stand.trees.sun.a*(1.0-drawn)/max(0.2,down)),
            OpticalThrough(1.0-ShrubsHere(vegetation),stand.shrubs.sun.a*(1.0-shrubDrawn)/max(0.2,down)),
            HerbThrough(vegetation,stand,sourceView.x,taa.w/WaterGuardStride,input.meshScale.x,down));
        float3 sunTransfer,skyTransfer;
        StandReflectance(stand,through,sunTransfer,skyTransfer);
        const float cover=1.0-through.x*through.y*through.z;
        solar=lerp(solar,sunTransfer*beam*CrownSlopeLight(nl,muS),cover);
        diffuse=lerp(diffuse,skyTransfer*CrownSkyIrradiance(SkyIrradiance(h,muS,haze),sky),cover);
    } else if (scale>1.0) {
        const float cover=(1.0-leafPhase.x)*smoothstep(1.0,1.3,scale)*(1.0-pow(1.0-trees,(1.0-drawn)/max(down,0.2)));
        const float3 colour=UnresolvedLeafPigment(CanopyColor(m,float3(vegetation.conifer,1.0-vegetation.conifer,0),vegetation.aridity),leafPhase,1.0);
        solar=lerp(solar,colour*beam*nl,cover);
        diffuse=lerp(diffuse,colour*sky,cover);
    }
    result.sun=float4(solar/PI,0.0);
    result.scene=float4((solar+diffuse)/PI,distance*0.001);
    return result;
}
