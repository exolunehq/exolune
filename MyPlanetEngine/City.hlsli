#ifndef CITY_HLSLI
#define CITY_HLSLI
#include "PlanetSettings.hlsli"
#include "RoverSlots.h"
cbuffer CityFrame : register(b2) {
    float4x4 cityModel;
    float4x4 cityShadow;
    float4x4 cityNearShadow;
    float4 citySun;
    float4 cityCamera;
    float4 cityShadowInfo; // x: nearActive, y: nearHalfSpan, z: 1/NearShadowSize, w: wet glass
    float4 cityRoofGrid; // lower corner in city metres, sample density, side
    float4x4 roverParts[CITY_ROVER_COUNT*CITY_ROVER_PARTS]; // City::Frame. Shared by primary, glass and both shadow passes.
};
struct CityVertex { float3 pos;float3 normal;float2 uv;float material;float ambient;float2 uv2; };
struct CityInstance { float4 originYaw;float4 detail;float4 propLight; };
struct CityMaterial { float4 color;float4 properties;float4 texture; };
StructuredBuffer<CityVertex> cityVertices:register(t30);
StructuredBuffer<CityInstance> cityInstances:register(t31);
StructuredBuffer<CityMaterial> cityMaterials:register(t32);
Texture2D<float> cityShadowMap:register(t33);
SamplerComparisonState cityShadowSampler:register(s4);
Texture2DArray<float4> cityColor:register(t34);
Texture2DArray<float4> cityNormal:register(t35);
Texture2DArray<float4> cityOrm:register(t36);
// Displayed draft atlases & 2K PBR scans, block compressed (material texture.w = -1): BC1 colour, BC5 normal, BC1 metal-roughness.
Texture2DArray<float4> cityAtlasColor:register(t37);
Texture2DArray<float2> cityAtlasNormal:register(t38);
Texture2DArray<float4> cityAtlasOrm:register(t39);
Texture2D<float> cityCharShadowMap:register(t40);
Texture2D<float> cityNearShadowMap:register(t41);
SamplerState citySampler:register(s5);
struct CityPixel {
    float4 position:SV_POSITION;float3 pos:POSITION;float3 normal:NORMAL;
    float3 local:TEXCOORD0;float2 uv:TEXCOORD1;nointerpolation uint material:TEXCOORD2;
    nointerpolation float3 detail:TEXCOORD3;
    float ambient:TEXCOORD4;
    // Model space: metric detail, glazing and rooms follow the building, not its placement.
    float3 model:TEXCOORD5;float3 modelNormal:TEXCOORD6;
    nointerpolation float4 eye:TEXCOORD7;   // xyz: camera in model space; w: instance yaw
    float2 uv2:TEXCOORD8;                   // UV1 lightmap coordinates
    nointerpolation float4 propLight:TEXCOORD9; // x: skyVis, y: warmLamp, z: ao, w: propScale (>0 for instanced props)
};
float3 CityRotate(float3 p,float a){float s,c;sincos(a,s,c);return float3(c*p.x-s*p.y,s*p.x+c*p.y,p.z);}
// The city's frame is the tangent plane at its anchor, but its points stand on the planet: x and y give the ground's
// direction and z the height above sea level, as the terrain export samples them (CityGround.hlsl). A flat frame would
// lift everything by r^2/2R: 18 cm at 1.5 km from the anchor, 5 m at 8 km. R is the body's radius (cityCamera.w): Exolune's,
// or the moon's for a lunar bank, where the same 1.5 km bends 62 cm.
float3 CityBend(float3 p){
    const float R=cityCamera.w,u=dot(p.xy,p.xy)/(R*R);
    return float3(p.xy*(1.0+p.z/R-0.5*u),p.z-0.5*u*(R+p.z));
}
void CityArticulate(inout CityVertex v,CityInstance instance){
    [branch] if(instance.detail.w>0){
        const uint part=((uint)instance.detail.w-1)*CITY_ROVER_PARTS+(uint)v.uv2.x;
        v.pos=mul(float4(v.pos,1),roverParts[part]).xyz;
        v.normal=mul(float4(v.normal,0),roverParts[part]).xyz;
    }
}
float3 CityPoint(CityVertex v,CityInstance instance){
    const float sc=instance.propLight.w>0.0?instance.propLight.w:1.0;
    return CityBend(CityRotate(v.pos*sc,instance.originYaw.w)+instance.originYaw.xyz);
}
float CitySunVisibility(float3 local,float3 normal,bool furnished){
    float farVis=1;
    {
        float4 p=mul(float4(local+normal*.045,1),cityShadow);p.xyz/=p.w;
        float2 uv=p.xy*float2(.5,-.5)+.5;
        if(all(uv>=0)&&all(uv<=1)&&p.z>=0&&p.z<=1){
            float lit=0;
            [unroll]for(int y=-1;y<=1;++y)[unroll]for(int x=-1;x<=1;++x)
                lit+=cityShadowMap.SampleCmpLevelZero(cityShadowSampler,uv+float2(x,y)/4096,p.z-.000035);
            float edge=min(min(uv.x,uv.y),min(1-uv.x,1-uv.y));
            farVis=lerp(1,lit/9,smoothstep(0,.045,edge));
        }
    }
    [branch]if(cityShadowInfo.x>.5){
        // The near map already applies a slope-scaled rasterizer bias.
        // Keep small fittings grounded with a fraction of a world texel at
        // normal incidence, increasing towards grazing angles. The coarse
        // library retains its offset for differing LOD caster silhouettes.
        const float texel=2*cityShadowInfo.y*cityShadowInfo.z;
        const float grazing=1-saturate(dot(normal,citySun.xyz));
        const float offset=furnished?texel*(.14+.52*grazing):.022;
        const float bias=furnished?.000009:.00011;
        float4 np=mul(float4(local+normal*offset,1),cityNearShadow);np.xyz/=np.w;
        float2 nuv=np.xy*float2(.5,-.5)+.5;
        if(all(nuv>=0)&&all(nuv<=1)&&np.z>=0&&np.z<=1){
            float lit=0;
            const float step=cityShadowInfo.z;
            [unroll]for(int y=-1;y<=1;++y)[unroll]for(int x=-1;x<=1;++x)
                lit+=cityNearShadowMap.SampleCmpLevelZero(cityShadowSampler,nuv+float2(x,y)*step,np.z-bias);
            float edge=min(min(nuv.x,nuv.y),min(1-nuv.x,1-nuv.y));
            return lerp(farVis,lit/9,smoothstep(0,.10,edge));
        }
    }
    return farVis;
}
#endif
