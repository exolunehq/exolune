#ifndef PORT_LIGHTING_HLSLI
#define PORT_LIGHTING_HLSLI
#include "Celestial.hlsli"
#include "AirlessPhotometry.hlsli"

// The bank owns the vertical even when observed from space. Use the same
// visible solar disc, eclipse and reflected planet as the airless terrain.
void PortLighting(uint host,float3 vertical,float3 normal,inout float3 beam,inout float3 sky,out float3 ground){
    if(host==0){
        ground=(sky+beam*saturate(dot(vertical,lightDir.xyz)))*.16;
        return;
    }
    const uint body=host-1;
    const float mu=dot(vertical,celestialLight[body].xyz);
    const float cut=clamp(-mu/SUN_ANGULAR_RADIUS,-1,1);
    const float disc=(acos(cut)-cut*sqrt(saturate(1-cut*cut)))/PI;
    beam=SUN_ILLUMINANCE*celestialLight[body].w*disc;
    const float3 planet=-camVertical.xyz*(PLANET_RADIUS_KM+camVertical.w)-celestialPosition[body].xyz;
    sky=SUN_ILLUMINANCE*PlanetShine(planet,normal);
    // Mean outgoing regolith radiance sampled at the diffuse hemisphere's
    // cosine-weighted mean. Occlusion is applied separately at the receiver.
    ground=celestialSurface[body].rgb*(beam*AirlessDiffuse(mu,2./3.)+SUN_ILLUMINANCE*PlanetShine(planet,vertical));
}
#endif
