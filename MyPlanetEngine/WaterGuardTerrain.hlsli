#ifndef WATER_GUARD_TERRAIN_HLSLI
#define WATER_GUARD_TERRAIN_HLSLI
#include "Planet.hlsli"
#include "WaterGuardProjection.h"

struct WaterGuardVertex
{
    float4 position : SV_POSITION;
    float clipRange : SV_ClipDistance0;
    float3 relativePosition : TEXCOORD0;
    float3 up : TEXCOORD1;
    float3 normal : TEXCOORD2;
    float4 surface : TEXCOORD3; // bed elevation, volcanic cover, sun horizon, sky visibility
    float4 inland : TEXCOORD4;  // wet fraction, premultiplied stage, mean depth, bank distance
    float3 geology : TEXCOORD5;
    float3 meshScale : TEXCOORD6; // cell size, unresolved slope, mobile river sediment
};
#endif
