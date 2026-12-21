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

// A fixed-width, right-aligned value keeps "FPS" still when the number of digits changes.
float3 FrameRateOverlay(float3 scene, int2 pixel, int2 size, uint fps, uint4 panel)
{
    const int scale = clamp((size.y + 480) / 600, 1, 4);
    const int2 extent = int2(47,13) * scale;
    const int left = size.x - 8 - extent.x;
    int top = left < 440 ? 62 : 10; // clear the action buttons on narrow displays
    if (panel.z && panel.y < uint(top + extent.y)) top = int(panel.y + panel.w) + 6;
    const int2 local = pixel - int2(left,top);
    [branch] if (any(local < 0) || any(local >= extent)) return scene;

    const float3 background = scene * 0.12 + float3(0.01,0.015,0.02);
    const int2 q = local / scale - 3;
    if (any(q < 0) || q.x >= 41 || q.y >= 7 || q.x % 6 >= 5) return background;
    const int column = q.x / 6;
    const uint glyph = column == 0 ? (fps >= 100u ? fps / 100u : 38u)
                     : column == 1 ? (fps >= 10u ? fps / 10u % 10u : 38u)
                     : column == 2 ? fps % 10u : column == 3 ? 38u
                     : column == 4 ? 15u : column == 5 ? 25u : 28u; // F P S
    const uint bit = uint(q.y * 5 + q.x % 6);
    const float3 ink = column < 3 ? float3(0.92,0.96,1.0) : float3(0.50,0.83,0.82);
    return ((COORDINATE_GLYPHS[glyph][bit / 32u] >> (bit % 32u)) & 1u) ? ink : background;
}

float3 TransportOverlay(float3 scene, int2 pixel, int2 size) {
    const uint4 rect=transportPanel.Load4(0);
    const uint fps = coordinateInfo.z >> 22u;
    [branch] if (fps != 0u && pixel.x >= size.x - (47 * 4 + 8))
        scene = FrameRateOverlay(scene,pixel,size,fps,rect);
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
    return float4(TransportOverlay(screen,pixel,size),1);
}
#endif
