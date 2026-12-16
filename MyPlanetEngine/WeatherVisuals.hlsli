#ifndef EXOLUNE_WEATHER_VISUALS_HLSLI
#define EXOLUNE_WEATHER_VISUALS_HLSLI
cbuffer WeatherVisualFrame : register(b1) {
    float4 visor;          // suit, condensed breath on the inner pane, exterior wetness, airborne cloud droplets
    float4 airborne;       // liquid rain, lofted leaves, flight streak strength, local seconds
    float4 observerMotion; // observer velocity in face axes (m/s), height over the surface (m)
    float4 lightning;      // camera to discharge in face axes (m), instantaneous brightness
    uint weatherSeed, weatherKind;
    float leafCeiling, cloudExtinction;
    float4 snowState;      // falling snow, snow dryness [0 wet..1 dry powder], synchronized wind gust, reserved
    float4 roofGrid;       // lower left in city coordinates, samples per metre, side
    float4 wearer;         // xy apparent tangential acceleration (m/s²), z precipitation exposure, w enclosure
};
struct WeatherParticle {
    float4 position : SV_Position;
    float2 uv : TEXCOORD0;
    nointerpolation float4 material : TEXCOORD1; // opacity, seed, facing/light, projected footprint coverage
};
static const float3 STROKE_TINT = float3(0.69, 0.79, 1.0);
#endif
