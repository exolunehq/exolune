// Shared photo tiles, anchored grain and filtering; no water, wind ripples or biological cover.
#ifndef AIRLESS_MATERIAL_HLSLI
#define AIRLESS_MATERIAL_HLSLI
#include "Materials.hlsli"
#include "Celestial.hlsli"
#include "AirlessPhotometry.hlsli"
#include "Shadows.hlsli"
#include "FoliageShadow.hlsli"
#include "AirlessRockShadow.hlsli"
struct AirlessMaterial {float3 albedo,normal;float cavity,sunVisibility;};

// The fine scree tile carries mineral specks and two sizes of fractured grains.
// Change their scale per donor, never with the eye. Dust covers the low fragments
// first. Bright ejecta expose more of them, steep ground sheds them.
void RegolithFragments(inout Texture fines, float3 q, float3 dx, float3 dy, float3 worldNormal,
                       float3 worldUp, float pixel, float slope, float albedo) {
    const float loose=OctaveFade(-5,pixel)*(1-smoothstep(.45,.85,slope));
    [branch] if(loose<=0) return;

    const float patch=Fbm1(q,2,0,pixel,.6,uint(nadir.w)+0x73c1u);
    const float ejecta=smoothstep(.15,.19,albedo);
    const float exposure=smoothstep(-.30,.42,patch+.26*ejecta+.20*slope);
    const Texture chips=GeneratedTextureOriented(MATERIAL_FINE+MATERIAL_SCREE,2.0,MATERIAL_FINE+MATERIAL_SAND,
        q,dx,dy,worldNormal,worldUp,0,false,false,-1,float2(.70,1.55));
    // Measure burial in metres on the source tile. A soft reveal follows its
    // filtered height, so small stones settle into the powder across mip levels.
    const float cover=lerp(.0035,-.001,exposure);
    const float revealed=smoothstep(cover-.0015,cover+.0015,chips.relief);
    const float grain=loose*lerp(.14,.72,revealed);
    fines.color*=lerp(1,chips.color,grain);
    fines.cavity*=lerp(1,chips.cavity,grain);
    fines.slope=lerp(fines.slope,chips.slope,grain);
}

AirlessMaterial SampleAirlessMaterial(float3 q,float3 dx,float3 dy,float3 normal,float3 up,float albedo,float resolvedCell) {
    const float3 worldNormal=CelestialWorld(normal),worldUp=CelestialWorld(up);
    const float pixel=log2(max(max(length(dx),length(dy)),.0001));
    const float flatness=saturate(dot(normal,up));
    const float rock=smoothstep(.18,.65,1-flatness);
    Texture fines=GeneratedTexture(MATERIAL_SAND,SAND_TILE,MATERIAL_FINE+MATERIAL_SAND,q,dx,dy,worldNormal,worldUp,0,false);
    RegolithFragments(fines,q,dx,dy,worldNormal,worldUp,pixel,SlopeOf(flatness),albedo);
    // AirlessRelief filters the impact field at a minimum footprint of 25 cm.
    // Keep the unresolved half-metre band when the rendering grid gets finer.
    const float widest=min(13.0,log2(2*max(resolvedCell,.25)));
    const float whole=floor(widest);
    Texture bands=DetailBands(q,pixel,-5,whole,.065,.10,0x5a91u);
    if(whole<13) {
        const Texture next=DetailBands(q,pixel,whole+1,whole+1,.065,.10,0x5a91u);
        const float blend=smoothstep(0,1,widest-whole);
        bands.slope+=blend*next.slope;bands.color*=lerp(1,next.color,blend);
    }
    fines=WithBands(fines,bands);
    Texture stones=FlatTexture();
    [branch] if(rock>0) {
        stones=GeneratedTexture(MATERIAL_ROCK_TOP,ROCK_TOP_TILE,MATERIAL_FINE+MATERIAL_ROCK,q,dx,dy,worldNormal,worldUp,0,false);
        stones=WithBands(stones,DetailBands(q,pixel,ROCK_BANDS.x,ROCK_BANDS.y,ROCK_BANDS.z,ROCK_BANDS.w,0x3e71u));
    }
    const float factor=lerp(dot(fines.color,CELESTIAL_LUMA),dot(stones.color,CELESTIAL_LUMA),rock);
    const float3 slope=CelestialLocal(lerp(fines.slope,stones.slope,rock));
    AirlessMaterial m;m.albedo=saturate(albedo*factor)*(celestialSurface[erosionMode.w-1].rgb/.145);
    m.normal=normalize(normal-(slope-dot(slope,normal)*normal));
    m.cavity=lerp(fines.cavity,stones.cavity,rock);
    // At low sun the mesh horizon misses mutual shadowing between grains.
    // Use the supporting slope for masking, the perturbed one for scattering.
    const float sigma=.10*OctaveFade(-1,pixel)*(1-rock);
    m.sunVisibility=FinerReliefLit(dot(normal,lightDir.xyz),sigma);
    return m;
}

// Only the inner cascade contains airless boulders. Smaller fragments use
// the common contact pass on the separately exported beam.
float AirlessRockVisibility(float3 pos,float3 normal,bool onRock=false) {
    float4 clip;
    const float weight=AirlessRockWeight(pos,length(pos),clip);
    if(weight<=0) return 1;
    if(onRock)
        return lerp(1,SampleFoliageCascade(pos,normal,lightDir.xyz,false,0u),weight);
    // Soil never casts into this map. A normal offset here would move the
    // shadow away from the foot of the stone as the sun approaches the horizon.
    const float2 uv=clip.xy*float2(.5,-.5)+.5;
    const float z=clip.z-.25*foliageShadowBias.x/foliageShadowBias.z;
    const float2 d=float2(.5*foliageShadowInfo.y,0);
    const float lit=.25*(foliageSunMap.SampleCmpLevelZero(foliageShadowCmp,float3(uv+d.xy,0),z)
                        +foliageSunMap.SampleCmpLevelZero(foliageShadowCmp,float3(uv-d.xy,0),z)
                        +foliageSunMap.SampleCmpLevelZero(foliageShadowCmp,float3(uv+d.yx,0),z)
                        +foliageSunMap.SampleCmpLevelZero(foliageShadowCmp,float3(uv-d.yx,0),z));
    return lerp(1,lit,weight);
}

float3 AirlessIrradiance(float3 normal,float3 up,float3 view,float sunlight,float cavity,out float direct) {
    const uint body=erosionMode.w-1;
    const float3 sun=celestialLight[body].xyz;
    const float3 earth=-camVertical.xyz*(PLANET_RADIUS_KM+camVertical.w)-celestialPosition[body].xyz;
    const float earthshine=PlanetShine(earth,normal);
    const float beam=celestialLight[body].w*sunlight;
    const float bounce=.025*beam*saturate(dot(up,sun))*(.5-.5*dot(normal,up))*cavity;
    direct=beam*AirlessDiffuse(dot(normal,sun),dot(normal,view));
    return (direct+earthshine*cavity+bounce).xxx;
}
#endif
