// The atmospheric light and the incident meter depend on the observer,
// not on a building's individual material or the surface normal.
#include "Planet.hlsli"
#include "Atmosphere.hlsli"
#include "PlanetMap.hlsli"
#include "City.hlsli"
#include "SceneExposure.hlsli"

RWStructuredBuffer<float4> illumination : register(u0);

[numthreads(1,1,1)]
void main()
{
    const float altitude=max(camVertical.w,0);
    const float mu=dot(camVertical.xyz,lightDir.xyz);
    float3 beam=0,sky=0;
    if(citySun.w<.5){
        const float haze=RegionalGround(PlanetDirection(camVertical.xyz));
        beam=SUN_ILLUMINANCE*SunTransmittance(altitude,mu,haze);
        sky=SkyIrradiance(altitude,mu,haze);
    }
    illumination[0]=float4(beam,Exposure());
    illumination[1]=float4(sky,mu);
}
