// At subpixel relief scale, read the existing world maps instead of running a local terrain stack.
#include "PlanetMap.hlsli"
#include "Climate.hlsli"
#include "BiomePalette.hlsli"
float3 DistantPlanetAlbedo(float3 direction,float footprint,out float elevation) {
    const float4 heights = planetMap.SampleLevel(lunarSampler, direction, MapLevel(direction, footprint));
    elevation = heights.x;
    const float4 climate=ClimateAt(lunarSampler,direction,footprint);
    const float temperature=climate.y-.005*elevation;
    const float t=saturate((temperature-BIOME_T_MIN)/(BIOME_T_MAX-BIOME_T_MIN))*(BIOME_T_BINS-1);
    const float h=saturate(ClimateHumidity(climate.x))*(BIOME_H_BINS-1);
    const uint ti=min((uint)t,BIOME_T_BINS-2),hi=min((uint)h,BIOME_H_BINS-2);
    const float3 a=lerp(BIOME_PALETTE[ti*BIOME_H_BINS+hi].rgb,BIOME_PALETTE[ti*BIOME_H_BINS+hi+1].rgb,frac(h));
    const float3 b=lerp(BIOME_PALETTE[(ti+1)*BIOME_H_BINS+hi].rgb,BIOME_PALETTE[(ti+1)*BIOME_H_BINS+hi+1].rgb,frac(h));
    const float delta = 1.73205 * 0.005 * sqrt(MapElevationVariance(heights));
    const float snow = 1.0 - (4.0 * smoothstep(-3.0,-1.0,temperature) + smoothstep(-3.0,-1.0,temperature-delta)
                              + smoothstep(-3.0,-1.0,temperature+delta)) / 6.0;
    const float3 land=lerp(lerp(a,b,frac(t)),float3(.85,.86,.90),snow);
    const float cold = 1.0 - smoothstep(6.0,20.0,climate.y);
    const float3 ocean = lerp(float3(.0015,.0049,.033),float3(.003,.012,.012),0.6*cold);
    return lerp(ocean,land,smoothstep(0,20,elevation));
}
