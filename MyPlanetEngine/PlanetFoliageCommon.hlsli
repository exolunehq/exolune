#include "Planet.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "SurfaceLighting.hlsli"
#include "Objects.hlsli"
#include "PlanetFoliageLod.hlsli"
#include "CanopyLighting.hlsli"
#include "FoliageLighting.hlsli"
#include "FoliageSequence.hlsli"
#include "TreeLeafSeason.hlsli"
#include "CrownAdmission.hlsli"
#include "FoliageShadow.hlsli"
StructuredBuffer<ObjectInstance> plants : register(t0);
cbuffer PlanetFoliageSettings : register(b1) { // PlanetFoliage::Settings
    uint width, height, viewsX, viewsY;
    float3 boundsMin; float radius;
    float3 boundsMax; float crown;
    uint species, reserved, materialCount, flags; // flags : 1 matériaux, 8 lumière précalculée, 16 masqué par le HiZ
    float4 volumeParams; // force, variation de couleur par plante, réservés
    float4 depthBounds;  // imposteurs : profondeur reconstruite min, max, validité, erreur (PlanetFoliageDepth.hlsli)
    float4 rootForm;
    float4 lodForm; // current mesh level, level count, reserved
};
float3 PlantUp(ObjectInstance o) { return normalize(o.pos + float3(camPlane.xy, faceParams.y + faceParams.z)); }
float3 Scale(ObjectInstance o) {
    float2 own = PlanetFoliageOwn(o);
    float sourceWidth = rootForm.w>0.0 ? rootForm.w : max(max(boundsMax.x-boundsMin.x, boundsMax.z-boundsMin.z), 1e-5);
    float spread=species==2 ? 1.0 : o.axisY.y;
    const float height=GameVegetation() && species<SHRUB ? 1.0 : o.albedo.y>0.0 ? o.albedo.y : volumeParams.z;
    return o.size * float3(crown * spread * own.x / sourceWidth, own.y*height, crown * spread * own.x / sourceWidth);
}
float3 ToWorld(float3 p, ObjectInstance o) {
    float3 up = PlantUp(o), side = o.axisX, axisZ = cross(side, up), s = Scale(o);
    return o.pos + side*p.x*s.x + up*p.y*s.y + axisZ*p.z*s.z;
}
float3 ToLocalVector(float3 p, ObjectInstance o) {
    float3 up = PlantUp(o), s = Scale(o);
    return float3(dot(p,o.axisX),dot(p,up),dot(p,cross(o.axisX,up))) / s;
}
float3 DirectionWorld(float3 n, ObjectInstance o) {
    const float3 up=PlantUp(o), s=Scale(o);
    float3 v = o.axisX*(n.x/s.x) + up*(n.y/s.y) + cross(o.axisX,up)*(n.z/s.z);
    return dot(v,v)>1e-12 ? normalize(v) : up;
}
float3 FoliageCrownNormal(float3 position, ObjectInstance o) {
    const float3 localP = ToLocalVector(position - o.pos, o);
    const float3 bSize = max(boundsMax - boundsMin, 0.05);
    const float yFrac = species < SHRUB ? 0.56 : (GroundPlant(o) ? 0.34 : 0.44);
    const float yRad = species < SHRUB ? 0.44 : 0.56;
    const float3 center = float3(0.5 * (boundsMin.x + boundsMax.x),
        boundsMin.y + bSize.y * yFrac, 0.5 * (boundsMin.z + boundsMax.z));
    const float3 radii = max(bSize * float3(0.50, yRad, 0.50), 0.05);
    return DirectionWorld((localP - center) / (radii * radii), o);
}
float3 FoliageCrownNormalLocal(float3 localP, float3 side, float3 up, float3 axisZ, float3 invScale, ObjectInstance o) {
    const float3 bSize = max(boundsMax - boundsMin, 0.05);
    const float yFrac = species < SHRUB ? 0.56 : (GroundPlant(o) ? 0.34 : 0.44);
    const float yRad = species < SHRUB ? 0.44 : 0.56;
    const float3 center = float3(0.5 * (boundsMin.x + boundsMax.x),
        boundsMin.y + bSize.y * yFrac, 0.5 * (boundsMin.z + boundsMax.z));
    const float3 radii = max(bSize * float3(0.50, yRad, 0.50), 0.05);
    const float3 n = (localP - center) / (radii * radii);
    const float3 v = side * (n.x * invScale.x) + up * (n.y * invScale.y) + axisZ * (n.z * invScale.z);
    return dot(v, v) > 1e-12 ? normalize(v) : up;
}
uint FoliagePixelHash(float2 pixel, uint seed, uint salt) {
    uint2 p=uint2(pixel); uint h=p.x*0x8da6b343u ^ p.y*0xd8163841u ^ seed ^ salt;
    h^=h>>16; h*=0x7feb352du; h^=h>>15; h*=0x846ca68bu; h^=h>>16;
    return h;
}
float RandomPixel(float2 pixel,uint seed,uint salt) {
    return ((FoliagePixelHash(pixel,seed,salt)&0x00ffffffu)+0.5)/16777216.0;
}
float FoliageCoverageSample(float2 pixel,uint seed,uint dimension) {
    const uint salts[4]={0x2f6b1c3du,0xa3c59ac3u,0x86e6b841u,0x6ab42d1bu};
    if((((uint)(taa.z+0.5))&8192u)!=0u)
        return RandomPixel(pixel,seed^(FoliageFadeFrame()*0x9e3779b9u),salts[dimension]);
    return FoliageSequence(FoliageFadeFrame(),dimension,FoliagePixelHash(pixel,seed,salts[dimension]));
}
void ClipFoliageCoverage(float2 pixel,float coverage,ObjectInstance o) {
    if(coverage>=1.0) return;
    if(coverage<=0.0) discard;
    const float threshold=FoliageTemporalEnabled()
        ? FoliageCoverageSample(pixel,o.seed,2u) : 0.5;
    clip(coverage-threshold);
}
void ClipCrownAdmission(float2 pixel,ObjectInstance o) {
    if (o.burial>=0.0) return;
    const float rank=FoliageTemporalEnabled() ? FoliageCoverageSample(pixel,o.seed,3u)
                                               : CrownScreenRank((uint2)pixel,o.seed);
    clip(CrownPresence(o.burial)-rank);
}
void Transition(float2 pixel, ObjectInstance o, bool mesh) {
    // Une seule représentation par plante, sauf dans la bande du fondu (touche H).
    // Le tramage change à chaque image : l'œil le fond, et l'antialiasing temporel quand il est actif (touche T).
    if (!FoliageFadeEnabled()) return;
    float share=PlanetFoliageStoredMeshShare(o);
    if (share>=1.0) { if (!mesh) discard;return; }
    if (share<=0.0) { if (mesh) discard;return; }
    float r=FoliageCoverageSample(pixel,o.seed,0u);
    if (mesh ? r>=share : r<share) discard;
}
float3 Light(float3 colour, float3 normal, float3 position, ObjectInstance o, float localHeight, float dispersion, out float3 sunRadiance) {
    const float3 up=PlantUp(o), sunDir=lightDir.xyz;
    const float muS=dot(up,sunDir), h=max(o.elevation,0.0)/1000.0;
    const float haze=RegionalGround(PlanetDirection(up));
    const float valleyVis=1.0-0.18*saturate((haze-h)/0.30);
    const CanopyTransport canopyLight=CanopyLight(DrawTreeCover(o.axisY.z),localHeight,muS);
    normal=normalize(normal); if(dot(normal,position)>0.0) normal=-normal;
    const float2 fShadow=SampleFoliageShadow(position,normal,sunDir,true);
    const float2 sunVisibility=FoliageSunAtHeight(o.axisY.x,localHeight);
    const float directVis=min(ComposeCanopyDirect(canopyLight.direct,fShadow.x,fShadow.y,1.0),sunVisibility.y);
    const float3 sunTrans=SunTransmittance(h,muS,haze);
    const float3 sunBeam=SUN_ILLUMINANCE*sunTrans*sunVisibility.x;
    const float3 sun=sunBeam*directVis, sunStat=sunBeam*canopyLight.direct;
    const float3 sky=SkyIrradiance(h,muS,haze)*ForestSkyTransmission(canopyLight), ground=sunStat*saturate(muS)+sky;
    const float3 canopyBounce=sunBeam*canopyLight.sunScatter*float3(0.45,0.65,0.32);
    const float k=1.0-saturate(dispersion);
#if defined(PLANET_FOLIAGE_IMPOSTOR)
    // L'imposteur sans visibilités précalculées : la même espérance que dans OutputVolume, k = 1 - dispersion.
    const float nl=dot(normal,sunDir), lit=0.5*k*nl+0.5*lerp(0.5,abs(nl),k);
#else
    const float lit=lerp(saturate(dot(normal,sunDir)),0.25,saturate(dispersion));
#endif
    const float normalUp=dot(normal,up)*k;
    const float skyHemi=SkyHemisphere(normalUp), groundView=saturate(1.0-skyHemi*valleyVis);
    const float3 skyDir=DirectionalSkyIrradianceCoherent(sky,sunTrans,normal,up,sunDir,muS,valleyVis,k);
    sunRadiance=colour/PI*(sun*lit+sunStat*GROUND_ALBEDO*saturate(muS)*groundView+canopyBounce*skyHemi);
    return colour/PI*(sun*lit+skyDir+canopyBounce*skyHemi+GROUND_ALBEDO*ground*groundView);
}
// Matériaux étendus du maillage : le modèle atmosphérique reste celui des proxies.
float3 LightMaterial(float3 colour, float3 normal, float3 position, ObjectInstance o,
                     float localHeight, float ao, float roughness, float transmission, out float3 sunRadiance) {
    const float3 up=PlantUp(o), sunDir=lightDir.xyz;
    const float muS=dot(up,sunDir), h=max(o.elevation,0.0)/1000.0;
    const float haze=RegionalGround(PlanetDirection(up));
    const float valleyVis=1.0-0.18*saturate((haze-h)/0.30);
    const CanopyTransport canopyLight=CanopyLight(DrawTreeCover(o.axisY.z),localHeight,muS);
    normal=normalize(normal); if(dot(normal,position)>0.0) normal=-normal;
    const float leaf=saturate(transmission);
    const float2 fShadow=SampleFoliageShadow(position,normal,sunDir,leaf>0.25);
    const float2 sunVisibility=FoliageSunAtHeight(o.axisY.x,localHeight);
    const float directVis=min(ComposeCanopyDirect(canopyLight.direct,fShadow.x,fShadow.y,1.0),sunVisibility.y);
    const float3 sunTrans=SunTransmittance(h,muS,haze);
    const float3 sunBeam=SUN_ILLUMINANCE*sunTrans*sunVisibility.x;
    const float3 sun=sunBeam*directVis, sunStat=sunBeam*canopyLight.direct;
    const float3 sky=SkyIrradiance(h,muS,haze)*ForestSkyTransmission(canopyLight), ground=sunStat*saturate(muS)+sky;
    const float3 view=normalize(-position);
    const float normalUp=dot(normal,up), nl=dot(normal,sunDir);
    const float ambient=lerp(0.45,1.0,saturate(ao));
    const float lit=lerp(saturate(nl),FoliageWrappedDiffuse(nl),leaf);
    const float back=FoliageWrappedDiffuse(-nl)*lerp(0.55,1.0,pow(saturate(dot(-sunDir,view)),4.0));
    const float3 bounce=sunBeam*canopyLight.sunScatter*float3(0.45,0.65,0.32);
    const float skyHemi=SkyHemisphere(normalUp), groundView=saturate(1.0-skyHemi*valleyVis);
    const float3 skyDir=DirectionalSkyIrradiance(sky,sunTrans,normal,up,sunDir,muS,valleyVis);
    const float3 diffuse=colour/PI*(sun*(lit+0.70*leaf*back*lerp(float3(1,1,1),float3(1.22,1.38,0.56),leaf))
        +ambient*(skyDir+bounce*skyHemi+GROUND_ALBEDO*ground*groundView));
    const float specular=FoliageSpecular(normal,view,sunDir,lerp(saturate(roughness),0.62,0.55*leaf));
    sunRadiance=colour/PI*(sun*(lit+0.70*leaf*back*lerp(float3(1,1,1),float3(1.22,1.38,0.56),leaf))+ambient*(sunStat*GROUND_ALBEDO*saturate(muS)*groundView
        +bounce*skyHemi))+sun*specular;
    return diffuse+sun*specular;
}
// The direct solar attachment must be overwritten at the same depth and alpha
// coverage as colour, otherwise cloud shadows reuse the ground behind the plant.
struct Result { float4 colour : SV_TARGET0; float4 solar : SV_TARGET1; float depth : SV_DEPTH; };
Result Output(float3 colour,float3 normal,float3 position,ObjectInstance o,float localHeight,float dispersion) {
    Result result=(Result)0;
    if (taa.y > 24.5) {
        float value = taa.y > 25.5 ? saturate(length(position)/4000.0) : saturate(localHeight*Scale(o).y/64.0);
        result.colour=float4(value.xxx,1e-3);
    } else if (abs(taa.y-13.0)<0.5 || abs(taa.y-18.0)<0.5) {
        result.colour=float4(1,1,1,1e-3);
    } else if (taa.y > 0.5) {
        discard;
        result.colour=0;
    } else {
        float3 solar;
        result.colour=float4(Light(colour,normal,position,o,localHeight,dispersion,solar),length(position)/1000.0);
        result.solar=float4(solar,0.0);
    }
    float4 c=mul(float4(position,1),viewProj); result.depth=c.z/c.w; return result;
}
Result OutputMaterial(float3 colour,float3 normal,float3 position,ObjectInstance o,float localHeight,
                      float ao,float roughness,float transmission) {
    Result result=(Result)0;
    if (taa.y > 0.5) result=Output(colour,normal,position,o,localHeight,0.0);
    else {
        float3 solar;
        result.colour=float4(LightMaterial(colour,normal,position,o,localHeight,ao,roughness,transmission,solar),length(position)/1000.0);
        result.solar=float4(solar,0.0);
        float4 c=mul(float4(position,1),viewProj); result.depth=c.z/c.w;
    }
    return result;
}

// Les visibilités sont précalculées dans le repère de la plante et interpolées
// avec ses sommets ou les vues d'imposteur. Aucun assombrissement d'albédo.
Result OutputVolume(float3 colour,float3 normal,float3 position,ObjectInstance o,float localHeight,
                    bool material,float ao,float roughness,float transmission,float4 visibility0,float4 visibility1
#if defined(PLANET_FOLIAGE_IMPOSTOR)
                    ,float coherence,float4 sunTransVis,float4 skyIrrMu,float3 colourVarMul,float3 preLocalSun,float3 prePlantUp
                    ,float3 preHitLocal,float3 prePlantZ,float3 preInvScale
#else
                    ,float3 prePlantUp,float3 prePlantZ,float3 preInvScale
#endif
                    ) {
    Result result=(Result)0;
    if (abs(taa.y-44.0)<0.5 || abs(taa.y-45.0)<0.5) {
        float3 shown=colour;
        if (abs(taa.y-45.0)<0.5) {
#if defined(PLANET_FOLIAGE_IMPOSTOR)
            shown=float3(0.8,0.05,0.8);
#else
            const float3 levels[7]={float3(1,0.05,0.02),float3(1,0.4,0.02),float3(0.8,0.8,0.03),float3(0.05,0.8,0.1),float3(0.03,0.7,0.8),float3(0.03,0.2,1),float3(0.5,0.1,1)};
            shown=levels[min((uint)lodForm.x,6u)];
#endif
        }
        result.colour=float4(shown,1e-3);float4 projected=mul(float4(position,1),viewProj);result.depth=projected.z/projected.w;return result;
    }
    if ((flags&8u)==0 || volumeParams.x<=0.0 || taa.y>0.5) {
        if (material) result=OutputMaterial(colour,normal,position,o,localHeight,ao,roughness,transmission);
#if defined(PLANET_FOLIAGE_IMPOSTOR)
        else result=Output(colour,normal,position,o,localHeight,1.0-saturate(coherence));
#else
        else result=Output(colour,normal,position,o,localHeight,0.0);
#endif
    } else {
    float strength=saturate(volumeParams.x);
#if defined(PLANET_FOLIAGE_IMPOSTOR)
    float3 localSun=preLocalSun;
#else
    float3 localSun=normalize(float3(dot(lightDir.xyz,o.axisX),dot(lightDir.xyz,prePlantUp),dot(lightDir.xyz,prePlantZ))*preInvScale);
#endif
    float3 axisWeight=abs(localSun);
    axisWeight/=max(axisWeight.x+axisWeight.y+axisWeight.z,1e-6);
    float3 sunByAxis=float3(localSun.x>=0 ? visibility0.y : visibility0.z,
                            localSun.y>=0 ? visibility0.w : visibility1.x,
                            localSun.z>=0 ? visibility1.y : visibility1.z);
    // Remove the acquisition floors before applying the renderer's porous
    // transport. Ground herbs use a softer occlusion floor so sunlit tussocks never crush to black.
    const bool isGroundHerb = GameVegetation() && GroundPlant(o);
    float sunVisibility=lerp(1.0,0.025+0.975*saturate((dot(axisWeight,sunByAxis)-0.20)/0.80),strength);
    if (isGroundHerb) sunVisibility = lerp(sunVisibility, 0.44 + 0.56 * sunVisibility, 0.68);
    float skyVisibility=lerp(1.0,0.17+0.83*saturate((visibility0.x-0.28)/0.72),strength);
    if (isGroundHerb) skyVisibility = lerp(skyVisibility, 0.65 + 0.35 * skyVisibility, 0.58);
    else if (species >= SHRUB) {
        // Ground-contact skirt occlusion anchors shrubs solidly into sand and soil instead of floating.
        const float skirtAO = lerp(0.56, 1.0, smoothstep(0.0, 0.28, localHeight));
        skyVisibility *= skirtAO;
        sunVisibility *= lerp(0.76, 1.0, smoothstep(0.0, 0.22, localHeight));
    } else {
        // Gentle root-collar ambient grounding on trees.
        skyVisibility *= lerp(0.68, 1.0, smoothstep(0.0, 0.16, localHeight));
    }
    float leaf=saturate(visibility1.w);
#if defined(PLANET_FOLIAGE_IMPOSTOR)
    const float3 seasonalColour=colour;
    const float measuredUp=dot(normal,prePlantUp)*coherence;
    colour*=colourVarMul;
    const float3 up=prePlantUp, sunDir=lightDir.xyz;
    const float muS=skyIrrMu.w;
    const float valleyVis=sunTransVis.w;
#else
    uint hash=o.seed ^ 0xd32a9b5du; hash^=hash>>16; hash*=0x7feb352du; hash^=hash>>15;
    float variation=(((hash&65535u)/65535.0)*2.0-1.0)*min(max(volumeParams.y,0.09),0.11)*strength;
    float valVar=((((hash>>16)&65535u)/65535.0)*2.0-1.0)*0.08*strength;
    colour*=float3(1.0+variation,1.0+0.35*variation,1.0-0.55*variation)*(1.0+valVar);
    const float3 up=prePlantUp, sunDir=lightDir.xyz;
    const float muS=dot(up,sunDir), h=max(o.elevation,0.0)/1000.0;
    const float haze=RegionalGround(PlanetDirection(up));
    const float valleyVis=1.0-0.18*saturate((haze-h)/0.30);
#endif
    const CanopyTransport canopyLight=CanopyLight(DrawTreeCover(o.axisY.z),localHeight,muS);
    normal=normalize(normal);
#if defined(PLANET_FOLIAGE_IMPOSTOR)
    if (leaf > 0.25) {
        normal = normalize(lerp(normal, FoliageCrownNormalLocal(preHitLocal, o.axisX, prePlantUp, prePlantZ, preInvScale, o), 0.36 * leaf));
    } else if (dot(normal, position) > 0.0) {
        normal = -normal;
    }
#else
    // Preserve smooth outward volumetric crown normals on leaves (never flip them toward the camera),
    // preventing adjacent front/back leaf quads from shattering canopy volume into flat-card noise.
    if (leaf <= 0.25 && dot(normal, position) > 0.0) normal = -normal;
#endif
    float nl=dot(normal,sunDir), normalUp=dot(normal,up);
    // Botanical gamut moderation & AAA volumetric colour temperature gradient:
    // cooler sky-lit shadow pockets in the interior -> warm sunlit golden-emerald outer crown.
    if (leaf > 0.25) {
        const float lum = dot(colour, float3(0.2126, 0.7152, 0.0722));
        const float excessGreen = saturate((colour.g - max(colour.r, colour.b)) / max(lum + 0.04, 0.08) - 0.26);
        const float excessTeal  = saturate((min(colour.g, colour.b) - colour.r) / max(lum + 0.04, 0.08) - 0.12);
        const float3 naturalChloro = float3(lum * 0.90, lum * 1.07, lum * 0.62);
        colour = lerp(colour, naturalChloro, saturate(excessGreen * 0.48 + excessTeal * 0.56) * leaf);
        const float crownWarm = saturate(localHeight * 0.62 + 0.38 * saturate(normalUp * 0.5 + 0.5)) * saturate(sunVisibility * 0.80 + 0.20);
        colour *= lerp(float3(0.87, 0.95, 1.07), float3(1.09, 1.05, 0.88), crownWarm);
    }
    const float2 fShadow=SampleFoliageShadow(position,normal,sunDir,leaf>0.25);
    const float2 standSun=FoliageSunAtHeight(o.axisY.x,localHeight);
    const float directVis=min(ComposeCanopyDirect(canopyLight.direct,fShadow.x,fShadow.y,1.0),standSun.y);
    // Soften baked coarse intra-plant sun occlusion where real branch/canopy shadow map is active.
    sunVisibility=lerp(sunVisibility,sqrt(max(sunVisibility,0.0)),fShadow.y*0.5);
#if defined(PLANET_FOLIAGE_IMPOSTOR)
    const float3 sunTrans=sunTransVis.xyz;
    const float3 skyIrr=skyIrrMu.xyz;
#else
    const float3 sunTrans=SunTransmittance(h,muS,haze);
    const float3 skyIrr=SkyIrradiance(h,muS,haze);
#endif
    const float3 sunBeam=SUN_ILLUMINANCE*sunTrans*standSun.x;
    const float3 sun=sunBeam*directVis, sunStat=sunBeam*canopyLight.direct;
    const float3 sky=skyIrr*ForestSkyTransmission(canopyLight), ground=sunStat*saturate(muS)+sky;
    float3 view=normalize(-position);
#if defined(PLANET_FOLIAGE_IMPOSTOR)
    // L'imposteur : sa normale est la moyenne des feuilles qu'il couvre, de longueur k. Renormalisée, elle tourne vers la
    // caméra, et l'imposteur s'éclairait comme une carte face à l'œil : sombre en contre-jour et sous un soleil haut,
    // clair soleil dans le dos. On prend l'espérance sur ces feuilles : E[max(0,x)] = E[x]/2 + E|x|/2, E[x] linéaire en
    // la moyenne, E|x| entre 1/2, feuilles dispersées, et |x|, une seule feuille (docs/vegetation-planetaire.md).
    const float k=saturate(coherence), spread=0.5*lerp(0.5,abs(nl),k);
    const float lit=lerp(0.5*k*nl+spread,lerp(0.25,FoliageWrappedDiffuse(nl),k),leaf);
    normalUp*=k;
    float back=lerp(spread-0.5*k*nl,lerp(0.25,FoliageWrappedDiffuse(-nl),k),leaf)*lerp(0.55,1.0,pow(saturate(dot(-sunDir,view)),3.0));
#else
    const float k=1.0;
    const float lit=lerp(saturate(nl),FoliageWrappedDiffuse(nl),leaf);
    float back=FoliageWrappedDiffuse(-nl)*lerp(0.55,1.0,pow(saturate(dot(-sunDir,view)),3.0));
#endif
    float transmitted=material ? saturate(transmission)*leaf : leaf;
    float ambient=material ? lerp(0.42,1.0,saturate(ao)) : 1.0;
    const float skyHemi=SkyHemisphere(normalUp), groundView=saturate(1.0-skyHemi*valleyVis);
    const float3 skyDir=DirectionalSkyIrradianceCoherent(sky,sunTrans,normal,up,sunDir,muS,valleyVis,k);
    // Warm chlorophyll subsurface transmission tint gives backlit canopies authentic luminous emerald-gold glow.
    const float3 chloroTrans = lerp(float3(1.0, 1.0, 1.0), float3(1.28, 1.46, 0.50), leaf) * (0.84 * transmitted * back);
    float3 radiance=colour/PI*(sun*sunVisibility*(lit+chloroTrans)
        +ambient*skyVisibility*(skyDir+GROUND_ALBEDO*ground*groundView));
    float3 solar=colour/PI*(sun*sunVisibility*(lit+chloroTrans)
        +ambient*skyVisibility*sunStat*GROUND_ALBEDO*saturate(muS)*groundView);
    if (material) {
        const float3 specNormal = (leaf > 0.25 && dot(normal, view) < 0.0) ? -normal : normal;
        float rough=lerp(saturate(roughness),0.46,0.52*leaf);
        float specular=FoliageSpecular(specNormal,view,sunDir,rough);
        radiance+=sun*sunVisibility*specular;
        solar+=sun*sunVisibility*specular;
        if (leaf > 0.25) {
            // Subtle close-range waxy leaf cuticle sky-Fresnel sheen (physically divided by PI); fades before impostor range.
            const float distFade = 1.0 - smoothstep(22.0, 58.0, length(position));
            const float nvLeaf = saturate(dot(specNormal, view));
            const float cuticleRim = pow(1.0 - nvLeaf, 4.6) * (0.022 + 0.032 * saturate(normalUp * 0.5 + 0.5));
            const float rimScale = cuticleRim * skyVisibility * ambient * leaf * distFade / PI;
            radiance += (skyDir + 0.12 * sun * sunVisibility) * rimScale;
            solar += (0.12 * sun * sunVisibility) * rimScale;
        }
    }
    const float3 canopyBounce=sunBeam*canopyLight.sunScatter*float3(0.45,0.65,0.32);
    const float3 scattered=colour/PI*ambient*skyVisibility*canopyBounce*skyHemi;
    radiance+=scattered;solar+=scattered;
#if defined(PLANET_FOLIAGE_IMPOSTOR)
    const float crownPixels=o.size*crown*(species==BROADLEAF?o.axisY.y:1.0)*PlanetFoliageOwn(o).x/max(length(position)*taa.w,1e-5);
    [branch] if (CanopyHandoffEnabled() && crownPixels<18.0) {
        const float meanVis=(visibility0.y+visibility0.z+2.0*visibility0.w+visibility1.y+visibility1.z)/6.0;
        const float meanBeam=lerp(1.0,0.025+0.975*saturate((meanVis-0.20)/0.80),strength);
        const float meanSky=lerp(1.0,0.17+0.83*saturate((visibility0.x-0.28)/0.72),strength);
        const float3 response=float3(CrownBeamGain(leaf,0),CrownBeamGain(leaf,1),CrownBeamGain(leaf,2));
        const float3 smallSun=seasonalColour/PI*sunBeam*standSun.y*meanBeam*response;
        const float3 smallSky=seasonalColour/PI*skyIrr*meanSky*CrownSkyGain(clamp(measuredUp,-1.0,1.0));
        const float small=1.0-smoothstep(4.0,18.0,crownPixels);
        solar=lerp(solar,smallSun,small); radiance=lerp(radiance,smallSun+smallSky,small);
    }
#endif
    result.colour=float4(radiance,length(position)/1000.0);
    result.solar=float4(solar,0.0);
    float4 c=mul(float4(position,1),viewProj); result.depth=c.z/c.w;
    }
    return result;
}
