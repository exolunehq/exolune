#ifndef EXOLUNE_FILTERED_VEGETATION
#define EXOLUNE_FILTERED_VEGETATION
#include "DrylandCrowns.hlsli"
Texture3D<float4> vegetationOptics : register(t61);
struct OpticalLayer { float4 sun,sky; };
struct FilteredStand { OpticalLayer trees,shrubs,herbs; };

// Premultiplied linear transfer and projected area. All three axes interpolate inside a pool.
OpticalLayer SamplePlantPoolAt(uint pool,float row,float phase,float elevation,bool needSun=true) {
    const float z=((2u*pool)*OPTICS_ELEVATIONS+0.5+elevation*(OPTICS_ELEVATIONS-1))/OPTICS_DEPTH;
    const float3 uv=float3((0.5+(0.5+0.5*phase)*(OPTICS_PHASES-1))/OPTICS_PHASES,(row+0.5)/3.0,z);
    const float3 skyStep=float3(0,0,float(OPTICS_ELEVATIONS)/OPTICS_DEPTH);
    OpticalLayer o;
    o.sun=needSun?vegetationOptics.SampleLevel(linearClamp,uv,0):0.0;
    o.sky=vegetationOptics.SampleLevel(linearClamp,uv+skyStep,0);
    return o;
}
void AccumulatePool(inout OpticalLayer layer,uint pool,float row,float2 season,float angle,float weight,bool needSun=true) {
    [branch] if (weight>0.0001) {
        OpticalLayer contribution=SamplePlantPoolAt(pool,row,season.x>0.0?season.x:-season.y,angle,needSun);
        // Each source follows one habit. In a mixed pool both seasonal departures add to the annual mean.
        [branch] if (min(season.x,season.y)>0.0) {
            const OpticalLayer dry=SamplePlantPoolAt(pool,row,-season.y,angle,needSun);
            const OpticalLayer annual=SamplePlantPoolAt(pool,row,0.0,angle,needSun);
            contribution.sun+=dry.sun-annual.sun; contribution.sky+=dry.sky-annual.sky;
        }
        layer.sun+=weight*contribution.sun; layer.sky+=weight*contribution.sky;
    }
}
FilteredStand FilterStand(Materials m,Vegetation v,float3 up,float elevation,float footprint,float down,
                          bool needTrees = true, bool needShrubs = true, bool needTreeSun = true, bool needShrubSun = true) {
    FilteredStand o=(FilteredStand)0;
    if (VegetationAbsent() || v.able<=0.0) return o;
    const float angle=asin(saturate(down))*(2.0/3.14159265);
    const bool trees=needTrees && v.trees*v.cold>0.0, shrubs=needShrubs && v.shrubs*v.shrubCold>0.0;
    const bool hasHerbs=HerbCover(v)>0.0;
    if (!trees && !shrubs && !hasHerbs) return o;
    float2 season=0.0;
    [branch] if (planetSeason.z>0.0 && (trees || shrubs)) {
        season=TreeDormancy(m.climateTemp-0.005*max(elevation,0.0),m.amplitude,m.climateRain,m.warmHalfRain,up.y);
    }
    const ShrubWeights habitat=ShrubClimate(v,m.temperature);
    const float family[6]={habitat.first.x,habitat.first.y,habitat.first.z,habitat.second.x,habitat.second.y,habitat.second.z};
    const float conifer=v.conifer, highPine=v.exposure>0.35?1.0:habitat.second.x;
    const float2 dry=GeneratedVegetationBank() && SeasonalCrownsEnabled()?DrylandCrownHabitat(m,v):0.0;
    const float recruitDry=max(dry.x,dry.y);
    const float recruitment=RegionalForestsEnabled()?ForestRegionRecruitment(v.aridity):0.0;
    const float region=1.0+ForestRegionMix(m.regional.z,0.0);
    const float broad=1.0-conifer;
    const float treeWeight[6]={conifer*(1.0-highPine),broad*family[1]*(1.0-recruitDry),broad*family[2]*(1.0-recruitDry),
        conifer*highPine,broad*(family[0]+family[3]+family[4]),broad*family[5]};
    [branch] if (trees || shrubs) {
        [loop] for (uint i=0u;i<OPTICS_FAMILIES;++i) {
            // Dryland baseline roles are identical in all regional rows.
            const float regional=(i==1u || i==2u)?0.0:recruitment;
            if (trees && treeWeight[i]>0.0001) {
                AccumulatePool(o.trees,i,0,season,angle,treeWeight[i]*(1.0-regional),needTreeSun);
                if (regional>0.0001) AccumulatePool(o.trees,i,region,season,angle,treeWeight[i]*regional,needTreeSun);
            }
            if (shrubs && family[i]>0.0001) {
                AccumulatePool(o.shrubs,i+OPTICS_FAMILIES,0,season,angle,family[i]*(1.0-regional),needShrubSun);
                if (regional>0.0001) AccumulatePool(o.shrubs,i+OPTICS_FAMILIES,region,season,angle,family[i]*regional,needShrubSun);
            }
        }
        if (trees) {
            const float dryW=broad*(family[1]+family[2])*recruitDry;
            if (dryW>0.0001) AccumulatePool(o.trees,dry.x>dry.y?OPTICS_MAQUIS:OPTICS_MONSOON,
                1.0+smoothstep(-0.18,0.18,m.regional.x),season,angle,dryW,needTreeSun);
            const float treeArea = ColdProjectedArea(ColdWoodyShape(m.coldCover, false), down);
            o.trees.sun *= treeArea; o.trees.sky *= treeArea;
        }
        if (shrubs) {
            const float shrubArea = ColdProjectedArea(ColdWoodyShape(m.coldCover, true), down);
            o.shrubs.sun *= shrubArea; o.shrubs.sky *= shrubArea;
        }
    }
    [branch] if (hasHerbs) {
        const float shade=smoothstep(0.15,0.55,TreesHere(v))*smoothstep(8.0,12.0,v.season)*smoothstep(0.55,0.85,v.aridity);
        AccumulatePool(o.herbs,OPTICS_HERBS,shade,0.0,angle,1.0);
    }
    return o;
}

float OpticalThrough(float through,float area) {
    return area>0.0 ? pow(saturate(through),area) : 1.0;
}
float FilteredShelter(Vegetation v,FilteredStand stand) {
    return 1.0-OpticalThrough(1.0-v.lightTrees,stand.trees.sky.a)*OpticalThrough(1.0-v.lightShrubs,stand.shrubs.sky.a);
}
float HerbThrough(Vegetation v,FilteredStand stand,float distance,float pixelAngle,float cell,float down) {
    const float cover=HerbCover(v);
    if (cover<=0.0 || stand.herbs.sun.a<=0.0) return 1.0;
    // Account only for the size octaves the placement lattice actually submits.
    const float total=NormalBelow(PLANT_OCTAVES.y+1,log2(0.7*0.65),PLANT_HEIGHT_SPREAD)
                     -NormalBelow(PLANT_OCTAVES.x,log2(0.7*0.65),PLANT_HEIGHT_SPREAD);
    float drawn=0.0;
#ifndef PIXEL_FAR_TERRAIN
    [branch] if (!PlantsDisabled() && distance*pixelAngle*PlantPixelRange().x<4.0) {
        [unroll] for (int k=PLANT_OCTAVES.x;k<=1;++k) {
            const float weight=0.25*OctaveShare(k,0.65);
            [unroll] for (int i=0;i<4;++i)
                drawn+=weight*MeanCrownAdmission(PlantFade(exp2(k+(i+0.5)/4.0),distance,pixelAngle,cell));
        }
    }
#endif
    return OpticalThrough(1.0-cover,stand.herbs.sun.a*max(0.0,total-drawn)/max(0.2,down));
}
// Use the measured top and side projected areas to estimate the inclination of the visible ribbon families.
// Upright blades intercept less high sunlight than a horizontal terrain pixel of the same pigment.
float TuftIllumination(float4 shares,float down,float sunUp) {
    const float4 top=tuftProjection[0], side=tuftProjection[1];
    const float4 vertical=top*rsqrt(max(top*top+2.46740*side*side,1e-8)); // azimuth-mean side contains 2/pi
    const float tangent=sqrt(saturate(1.0-down*down))/max(0.22,down);
    const float4 projected=shares*sqrt(top*top+tangent*tangent*side*side);
    const float meanUp=dot(projected,vertical)/max(dot(projected,1.0),1e-6);
    const float sky=0.5+0.5*meanUp;
    const float direct=lerp(1.0,meanUp,smoothstep(0.08,0.72,sunUp));
    return lerp(sky,direct,0.65);
}

// The table integrates normals inside a crown. The landscape still exposes its sunward and sheltered slopes.
float CrownSlopeLight(float normalSun,float verticalSun) {
    return (0.30+0.70*saturate(normalSun))/(0.30+0.70*saturate(verticalSun));
}
float3 CrownSkyIrradiance(float3 openSky,float3 directional) {
    return lerp(openSky,directional,0.65);
}
void StandReflectance(FilteredStand stand,float3 through,out float3 solar,out float3 ambient) {
    const float3 hit=float3(1.0-through.x,through.x*(1.0-through.y),through.x*through.y*(1.0-through.z));
    const float3 area=float3(stand.trees.sun.a,stand.shrubs.sun.a,stand.herbs.sun.a);
    const float3 weight=hit/(max(area,1e-6)*max(dot(hit,1.0),1e-6));
    solar=weight.x*stand.trees.sun.rgb+weight.y*stand.shrubs.sun.rgb+weight.z*stand.herbs.sun.rgb;
    ambient=weight.x*stand.trees.sky.rgb+weight.y*stand.shrubs.sky.rgb+weight.z*stand.herbs.sky.rgb;
}
#endif
