#include "Planet.hlsli"
#include "EmLight.hlsli"
#include "PlanetSettings.hlsli"
#include "AirlessMaterial.hlsli"
#include "Shadows.hlsli"
#include "TerrainNormals.hlsli"
#include "TerrainShipShadow.hlsli"
#include "TerrainCityShadow.hlsli"
#include "RoverSlots.h"
// Prefix of City::Frame. The near map follows the camera and uses the
// actual wheels, airlocks and fine trusses rather than their distant LODs.
cbuffer LocalPort : register(b6) {
    float4x4 portModel,portShadow,portNearShadow;
    float4 portSun,portCamera,portShadowInfo,portRoofGrid;
    float4x4 portParts[CITY_ROVER_COUNT*CITY_ROVER_PARTS];
    float4 tyreGrid;
    uint4 tyreCells[256];
    float4 tyreStrips[256];
};
// Invert CityBend in the local patch. Compaction affects only the exposed
// regolith, so the marks follow relief without a second depth surface.
float TyreAlbedo(float3 surface,float footprint){
    [branch] if(cityLandGrid.w<.5 || footprint>.08)return 1;
    [branch] if(tyreGrid.w<.5)return 1;
    const float3 p=mul(float4(surface,1),cityFromFace).xyz;
    const float2 pointOnChart=p.xy/(1+p.z/portCamera.w);
    const int2 cell=int2(floor((pointOnChart-tyreGrid.xy)/tyreGrid.z));
    if(any(cell<0) || any(cell>=32))return 1;
    uint mask=tyreCells[cell.y*8+cell.x/4][cell.x%4];
    if(!mask)return 1;
    float nearest=1, phase=0;
    [loop] while(mask){
        const uint base=firstbitlow(mask)*8;
        mask&=mask-1;
        [unroll] for(uint j=0;j<8;++j){
            float4 stroke=tyreStrips[base+j];
            float2 d=stroke.zw-stroke.xy;
            float2 q=pointOnChart-stroke.xy;
            float len2=dot(d,d);
            float t=saturate(dot(q,d)/max(len2,.00001));
            float2 off=q-t*d;
            float r2=dot(off,off);
            if(len2>0 && r2<nearest){nearest=r2;phase=t;}
        }
    }
    const float r=sqrt(nearest);
    const float aa=clamp(footprint,.012,.08);
    const float lane=1-smoothstep(.18-aa,.18+aa,r);
    const float lip=1-smoothstep(.008,.015+aa,abs(r-.192));
    const float bars=cos(6*CELESTIAL_PI*phase-22*r)*(1-smoothstep(.008,.043,footprint));
    const float2 delta=abs(p.xy-portCamera.xy);
    const float fade=(1-smoothstep(22,29,max(delta.x,delta.y)))*(1-smoothstep(.04,.08,footprint));
    return 1+fade*(.085*lip-lane*(.24+.102*bars));
}
Texture2D<float> portNearMap : register(t62);
float PortVisibility(float3 p){
    [branch] if(cityLandGrid.w<.5)return 1;
    const float farVisibility=CityShadowOn(p);
    [branch] if(portShadowInfo.x<.5)return farVisibility;
    const float3 q=mul(mul(float4(p,1),cityFromFace),portNearShadow).xyz;
    const float2 uv=q.xy*float2(.5,-.5)+.5;
    const float edge=min(min(uv.x,uv.y),min(1-uv.x,1-uv.y));
    if(edge<.002 || q.z<0 || q.z>1)return farVisibility;
    const float2 texel=uv/portShadowInfo.z-.5;
    const int2 at=int2(texel);
    const float2 f=frac(texel);
    float lit=0;
    [unroll] for(int y=0;y<2;++y)[unroll] for(int x=0;x<2;++x){
        const float d=portNearMap.Load(int3(at+int2(x,y),0));
        lit+=(x?f.x:1-f.x)*(y?f.y:1-f.y)*smoothstep(q.z-.00003,q.z-.000005,d);
    }
    return lerp(farVisibility,lit,smoothstep(.002,.10,edge));
}
// The common terrain's map slot holds this body's cooked field when its profile is airless.
// Materials.hlsli's terrestrial cube is unused by this entry point and is removed by the compiler.
Texture2D<float4> airlessOrbitalMap:register(t29);
float4 PSMain(PSInput input,out float4 solar:SV_TARGET1):SV_TARGET0 {
    solar=0;
    const float3 up=normalize(input.dir),dx=ddx(input.pos),dy=ddy(input.pos);
    float3 splinePosition;float splineHeight,splineWeight;
    const float3 spline=SplineNormal(input.chart,input.corner,up,splinePosition,splineHeight,splineWeight);
    float fineWeight,fineHeight,uncertainty,unusedBar;float4 inland;float3 flow;uint4 near;
    const float3 fine=FineNormal(up,fineWeight,fineHeight,inland,flow,uncertainty,near,unusedBar);
    const float lightWeight=fineWeight*smoothstep(FINE_LIGHT_MIN_CELL,2*FINE_LIGHT_MIN_CELL,2*faceParams.x/faceParams.w);
    float screenWeight,screenHeight;float4 screenInland,screenGround;float3 screenPosition,screenFlow;
    const float3 screen=ScreenNormal(input.position.xy,up,screenWeight,screenHeight,screenInland,screenPosition,screenGround,screenFlow);
    float3 normal=normalize(lerp(normalize(lerp(normalize(lerp(normalize(input.normal),spline,splineWeight)),fine,lightWeight)),screen,screenWeight));
    if(lightDir.w>.5) {normal=normalize(cross(dy,dx));normal*=dot(normal,up)<0?-1:1;}
    float3 surface=input.pos;
    const float3 ray=normalize(input.pos);
    const float along=dot(ray,spline);
    if(SPLINE_SURFACE>0 && splineWeight>0 && abs(along)>.05)
        surface+=ray*(SPLINE_SURFACE*splineWeight*dot(splinePosition-input.pos,spline)/along);
    surface=lerp(surface,screenPosition,screenWeight);
    const float3 q=detailOrigin.xyz+CelestialWorld(surface);
    float albedo=lerp(lerp(input.geology.x,inland.w,lightWeight),screenGround.y,screenWeight);
    const float3 qx=ddx(q),qy=ddy(q);
    const float resolved=lerp(lerp(input.cellSize,FineGridCell(),lightWeight),
        max(length(qx),length(qy))*screenRelief.w,screenWeight);
    const float atlasCell=faceParams.y*CELESTIAL_PI/1024;
    [branch] if(resolved>atlasCell) {
        const float3 worldUp=CelestialWorld(up);
        const float latitudeScale=max(length(worldUp.xz),.05);
        const float2 uv=float2(atan2(worldUp.z,worldUp.x)/(2*CELESTIAL_PI)+.5,
            acos(clamp(worldUp.y,-1.0,1.0))/CELESTIAL_PI);
        const float pixelFootprint=max(length(qx),length(qy));
        const float fineLevel=max(0,log2(max(pixelFootprint/(atlasCell*latitudeScale),1)));
        const float coarseLevel=max(fineLevel,log2(resolved/(atlasCell*latitudeScale)));
        const float4 detail=airlessOrbitalMap.SampleLevel(materialSampler,uv,fineLevel);
        const float4 coarse=airlessOrbitalMap.SampleLevel(materialSampler,uv,coarseLevel);
        const float weight=smoothstep(atlasCell,2*atlasCell,resolved);
        const float2 residual=(detail.gb-coarse.gb)*(255.0/127.0);
        const float3 east=float3(-worldUp.z,0,worldUp.x)/max(length(worldUp.xz),1e-5);
        normal=normalize(normal-weight*CelestialLocal(east*residual.x+cross(east,worldUp)*residual.y));
        albedo=lerp(albedo,.32*detail.r,weight);
    }
    const AirlessMaterial material=SampleAirlessMaterial(q,qx,qy,normal,up,albedo,resolved);
    const float spread=sqrt((ddx(input.horizon.x)*ddx(input.horizon.x)+ddy(input.horizon.x)*ddy(input.horizon.x))/12);
    const float horizon=SunAboveHorizon(dot(up,lightDir.xyz),input.horizon.x,spread);
    const float port=PortVisibility(surface);
    const float visible=horizon*ShipShadowOn(input.pos)*port*CharShadowOn(surface)
        *AirlessRockVisibility(input.pos,normal)*material.sunVisibility;
    float direct;
    const float3 powder=material.albedo*TyreAlbedo(surface,max(length(dx),length(dy)));
    float3 radiance=powder*AirlessIrradiance(material.normal,up,-ray,visible,material.cavity,direct);
    // Weak secondary reflection off sunlit hardware and the surrounding apron.
    // Eclipses and the terrain horizon remove this path as well.
    radiance+=powder*(.014*(1-port)*material.cavity*horizon*celestialLight[erosionMode.w-1].w*saturate(dot(up,lightDir.xyz)));
    solar=float4(powder*direct,0);
    radiance+=EmDynamicLight(input.pos,material.normal,-ray,powder,0.90,0.0);
    return float4(radiance,length(input.pos)*.001);
}
