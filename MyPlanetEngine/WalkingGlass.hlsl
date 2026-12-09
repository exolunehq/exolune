// The world and near geometry have already been exposed and resolved. The HUD is drawn after the glass.
#include "Planet.hlsli"
#include "SceneExposure.hlsli"
#include "DisplayResponse.hlsli"
#include "WeatherVisuals.hlsli"
#include "OpticalSurface.hlsli"
Texture2D<float4> visorScene : register(t0);
#include "HelmetVisor.hlsli"

float4 PSMain(float4 position : SV_Position) : SV_Target
{
    uint width,height;
    visorScene.GetDimensions(width,height);
    const int2 pixel = int2(position.xy);
    const float distanceMetres = abs(visorScene.Load(int3(pixel,0)).a)*1000.0;
    const float3 light = HelmetOptics(position.xy/float2(width,height),distanceMetres,Exposure());
    return DisplayPixel(light,pixel,int2(width,height),false);
}
