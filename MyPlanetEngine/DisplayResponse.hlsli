#ifndef EXOLUNE_DISPLAY_RESPONSE_HLSLI
#define EXOLUNE_DISPLAY_RESPONSE_HLSLI
#include "Coordinates.hlsli"

// Naka-Rushton response through the 18% grey card. Apply the shoulder to the peak to preserve hue.
float3 FilmCurve(float3 color)
{
    const float peak = max(color.r, max(color.g, color.b));
    if (peak <= 0.0)
        return 0.0;
    const float z = pow(peak, FILM_CONTRAST), newPeak = z / (z + pow(0.18, FILM_CONTRAST) * (1.0 / 0.18 - 1.0));
    color *= newPeak / peak;
    const float g = 1.0 - 1.0 / (0.15 * max(peak - newPeak, 0.0) + 1.0);
    return lerp(color, newPeak.xxx, g);
}

ByteAddressBuffer transportPanel : register(t60);

// The corner mark only lives during a local voice turn. One rounded stroke per
// pixel, evaluated inside its tiny footprint. The phase wraps every eight seconds.
float3 VoiceMark(float3 scene, int2 pixel, int2 size)
{
    const uint state=coordinateInfo.z;
    [branch] if (!state || any(pixel < size - int2(168,108))) return scene;
    const float scale=clamp(size.y/900.0,0.9,2.0);
    const float2 p=(float2(pixel-size)+0.5)/scale+float2(43,34);
    [branch] if (any(abs(p)>float2(28,16))) return scene;
    const float beat=coordinateInfo.w*(6.2831853/1000.0);
    const float capsule=length(float2(max(0,abs(p.x)-12),p.y))-14;
    const float3 base=lerp(scene,float3(.006,.013,.019),.72*saturate(.5-capsule*scale));
    const float k=round(p.x/5.0);
    const float wave=sin(beat*2.0-k*1.35)*.5+.5;
    const float envelope=saturate(1.0-abs(k)*.23);
    const float high=state==2u ? 1.0+2.6*pow(wave,3)
        : 1.0+envelope*(2.5+5*wave+1.5*sin(3*beat+k*.85));
    const float lineDistance=length(float2(p.x-5*k,max(0,abs(p.y)-high)))-1.22;
    const float3 tint=state==1u ? float3(.99,.69,.32) :
                      state==2u ? float3(.71,.81,.9) : float3(.21,.91,.77);
    return lerp(base,tint,abs(k)<=3 ? saturate(.5-lineDistance*scale) : 0);
}

float3 InterfaceOverlay(float3 scene, int2 pixel, int2 size)
{
    scene=VoiceMark(scene,pixel,size);
    const uint4 rect=transportPanel.Load4(0);
    [branch] if (rect.z==0) return scene;
    const int2 p=pixel-int2(rect.xy);
    // Closed panels and the FPS counter leave the rest of the world untouched.
    const bool counter=transportPanel.Load(24)==2u;
    [branch] if (any(p<0) || any(p>=int2(rect.zw))) return counter ? scene : scene*.24;
    const uint bgra=transportPanel.Load(32+4*(uint(p.y)*rect.z+uint(p.x)));
    const float3 ink=pow(float3((bgra>>16)&255,(bgra>>8)&255,bgra&255)/255.0,2.2);
    const float2 halfExtent=float2(rect.zw)*.5;
    const float radius=counter ? halfExtent.y : min(14.0,halfExtent.y*.022);
    const float2 edge=abs(float2(p)+.5-halfExtent)-(halfExtent-radius);
    const float mask=saturate(.5+radius-length(max(0,edge)));
    if (counter) return lerp(scene,scene*.24*(1-saturate(ink.g*2))+ink,mask);
    return lerp(scene*.24,ink,mask);
}


float4 DisplayPixel(float3 light, int2 pixel, int2 size, bool diagnostic)
{
    float3 screen = light;
    if (!diagnostic) {
        // Fixed sub-code-value dither in display space keeps dark sky gradients smooth.
        float3 encoded = pow(max(FilmCurve(light),0.0),1.0/2.2);
        encoded += (CelestialRandom(uint(pixel.x)+uint(pixel.y)*65537u)-0.5)/255.0;
        screen = pow(saturate(encoded),2.2);
    }
    screen = CoordinateOverlay(screen,pixel,size);
    return float4(InterfaceOverlay(screen,pixel,size),1);
}
#endif
