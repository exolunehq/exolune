#include "VisorRainLayout.h"
#include "WeatherVisuals.hlsli"
#include "WindGust.hlsli"

cbuffer VisorRainStep : register(b2) { float stepSeconds; uint stepNumber, clearPane; float filmRetention; }
#define WATER_SIZE uint2(VISOR_ATLAS_WIDTH,VISOR_ATLAS_HEIGHT)
#define WATER_TEXEL VISOR_TEXEL_METRES
#define WATER_ORIGIN (-0.5*float2(WATER_SIZE)*WATER_TEXEL)
#define WATER_GROUPS VISOR_WATER_GROUPS

static const float2 IMPACT_RATES = float2(2300,480);
static const float2 RAIN_RADII = float2(0.00040,0.00205), MIST_RADII = float2(0.00032,0.00105);
static const float LEE_CATCH = 0.055, EXTRA_DRYING = 0.00009;
bool WaterReset() { return clearPane != 0; }
float FilmRetention() { return filmRetention; }
bool OnCanopy(float2 p, float margin) {
    return all(abs(p)+margin < -WATER_ORIGIN);
}
void CanopyFrame(float2 p, out float3 normal, out float3 chartX, out float3 chartY) {
    float sx,cx,sy,cy;
    sincos(p.x/(VISOR_INNER_RADIUS+VISOR_WALL_METRES),sx,cx);
    sincos(p.y/(VISOR_INNER_RADIUS+VISOR_WALL_METRES),sy,cy);
    normal = float3(sx*cy,-sy,cx*cy);
    chartX = float3(cx,0,-sx)/max(cy,0.15);
    chartY = float3(-sx*sy,-cy,-cx*sy);
}
float3 ToWearer(float3 direction) {
    return float3(dot(direction,camRight.xyz),dot(direction,camUp.xyz),dot(direction,camForward.xyz));
}
PaneWeather PaneInput() {
    PaneWeather w;
    const float3 air = 0.72*foliageWind.xyz*WindGust(foliageWind.w)*(1.0-.95*wearer.w) - observerMotion.xyz;
    w.dt = stepSeconds; w.air = length(air); w.frameKey = stepNumber;
    w.up = ToWearer(camVertical.xyz); w.airflow = ToWearer(air)/max(w.air,0.001);
    w.rain = airborne.x*wearer.z; w.cloud = visor.w*wearer.z; w.catching = w.cloud; w.vacuum = 0;
    return w;
}
