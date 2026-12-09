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

float3 TransportOverlay(float3 scene, int2 pixel) {
    const uint4 rect=transportPanel.Load4(0);
    if (rect.z==0) return scene;
    const uint4 image=transportPanel.Load4(16);
    const int2 p=pixel-int2(rect.xy);
    if (any(p<0) || any(p>=int2(rect.zw))) return image.z ? scene*.35 : scene;
    const uint2 uv=uint2(p)*image.xy/rect.zw;
    const uint bgra=transportPanel.Load(32+4*(uv.y*image.x+uv.x));
    return pow(float3((bgra>>16)&255,(bgra>>8)&255,bgra&255)/255.0,2.2);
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
    screen = ActionOverlay(screen,pixel,size);
    return float4(TransportOverlay(screen,pixel),1);
}
#endif
