// Final pass: temporal smoothing, then the scene's light to the screen: the exposure, the film curve. The render target
// view is sRGB: the hardware encodes the output. See docs/recherche-tons-exposition.md and docs/log/spec-rendu.md.
#include "Planet.hlsli"
#include "Atmosphere.hlsli" // the atmosphere tables, t1 to t3, and the sampler
#include "SceneExposure.hlsli"
#include "DisplayResponse.hlsli"

Texture2D<float4> composite : register(t0); // the scene under its atmosphere; alpha: distance (km), 0 for the sky,
                                            // negative on the waves the sea shows, which move by themselves
Texture2D<float4> history : register(t4);   // previous linear colour and opaque ship coverage
Texture2D<float4> glass : register(t5);     // glass: screen = smoothed * alpha + rgb; negative alpha: opaque hull distance
Texture2D<float4> celestial : register(t7); // physical stellar and galactic radiance, without temporal history
Texture2D<float4> glareLight : register(t8); // the lens's glare summed over its levels (Glare.h); alpha: their count
Texture2D<float4> adaptation : register(t9); // the image's light by region (Adaptation.h): weighted stops, weight
Texture2D<float2> velocity   : register(t10); // dynamic deforming geometry velocity (prevUv - currUv), -10 untouched, -4 disoccluded
Texture2D<float4> surfaceSun : register(t17); // alpha identifies a visible opaque ship surface in the scene pass
#include "WeatherVisuals.hlsli"

static const float3 LUMINANCE = float3(0.2126, 0.7152, 0.0722); // Rec. 709

// The cubic B-spline's weight at a distance of d texels: smooth as the regions move, without a bilinear's diamonds.
float BSpline(float d)
{
    d = abs(d);
    return d < 1.0 ? (4.0 - 6.0 * d * d + 3.0 * d * d * d) / 6.0 : (d < 2.0 ? (2.0 - d) * (2.0 - d) * (2.0 - d) / 6.0 : 0.0);
}

// Zero below zero, x above one, rounded between: a knee without a corner.
float SoftRamp(float x)
{
    return x >= 1.0 ? x - 0.5 : 0.5 * x * saturate(x);
}

// The eye's local adaptation (Adaptation.h; docs/recherche-tons-exposition.md): the stops by which this pixel's region
// moves the global exposure. Its region: the pyramid's texels around it, weighted by distance and by how close their
// light is to its own, a joint bilateral upsampling (Kopf et al. 2007). Across the terminator or a crescent's edge, a
// pixel keeps to its own side: no halo, no dark band; a thin bright line keeps its own light.
float LocalAdaptation(float2 uv, float pixelStops)
{
    const uint level = (uint)LOCAL_ADAPTATION_LEVEL;
    float width, height, levels;
    adaptation.GetDimensions(level, width, height, levels);
    const float2 p = uv * float2(width, height) - 0.5, base = floor(p), f = p - base;
    // The pixel's own light counts a little, for a thin line that no texel matches.
    float weightSum = 0.05, stopsSum = 0.05 * pixelStops;
    [unroll] for (int y = -1; y <= 2; ++y)
    [unroll] for (int x = -1; x <= 2; ++x)
    {
        const int2 texel = clamp(int2(base) + int2(x, y), int2(0, 0), int2(width, height) - 1);
        const float2 region = adaptation.Load(int3(texel, level)).rg; // the weighted stops, the weight
        const float stops = region.x / max(region.y, 1.0e-6);
        const float w = BSpline(x - f.x) * BSpline(y - f.y) * saturate(region.y * 20.0)
            * exp(-(stops - pixelStops) * (stops - pixelStops) / (2.0 * LOCAL_ADAPTATION_SIGMA * LOCAL_ADAPTATION_SIGMA));
        weightSum += w;
        stopsSum += w * stops;
    }
    const float stops = stopsSum / weightSum;
    return min((1.0 - LOCAL_SHADOW_SLOPE) * SoftRamp(-stops - LOCAL_SHADOW_KNEE), LOCAL_SHADOW_RANGE)
        - min(SoftRamp(stops - LOCAL_HIGHLIGHT_KNEE), LOCAL_HIGHLIGHT_RANGE);
}

// Rod vision at night: the colour fades towards NIGHT_TINT at its own luminance as the adaptation deepens, from deep
// twilight (exposure 2^6) to moonlight (2^14). A display grade; the scene's light is unchanged.
float3 RodVision(float3 color, float adaptedExposure)
{
    const float rods = NIGHT_TINT_SHARE * smoothstep(6.0, 14.0, log2(max(adaptedExposure, 1e-6)));
    return lerp(color, dot(color, LUMINANCE) * NIGHT_TINT / dot(NIGHT_TINT, LUMINANCE), rods);
}

// The summed glare spread over the full image by the upsampling tent of GlareUp.hlsl; alpha: the share it moved.
float4 GlareAt(float2 position)
{
    float2 size;
    glareLight.GetDimensions(size.x, size.y);
    if (size.x <= 0.0)
        return 0.0;
    float2 screen;
    composite.GetDimensions(screen.x, screen.y);
    const float2 uv = position / screen;
    float4 c = 0.0;
    [unroll] for (int y = -1; y <= 1; ++y)
    [unroll] for (int x = -1; x <= 1; ++x)
        c += (2 - abs(x)) * (2 - abs(y)) / 16.0 * glareLight.SampleLevel(linearClamp, uv + float2(x, y) / size, 0.0);
    return GLARE_OCTAVE * c;
}

struct Output
{
    float4 screen  : SV_Target0;
    float4 history : SV_Target1;
};

// Temporal smoothing: each pixel blends its colour with the one it had in the previous frame. The terrain
// is fixed on the planet, so the reprojection is exact: the pixel's point, from its direction and its
// distance, goes into the previous frame's camera. The sky, at infinity, only follows the rotation. The
// past colour is clamped to the current colours around the pixel, against trails. The waves the sea shows move by
// themselves, their past is somewhere else: none of it is kept. Each frame shows their mean over the pixel already
// (Sea.hlsli); kept, the past smeared their motion, 30 % of their contrast at 20 m (tools/banc_tremblement_mer.py).
Output PSMain(float4 position : SV_POSITION)
{
    float2 size;
    composite.GetDimensions(size.x, size.y);
    const int2 pixel = int2(position.xy);
    const float4 g = glass.Load(int3(pixel, 0));
    const bool opaqueOverlay = g.a < 0.0;
    const float4 current = opaqueOverlay ? float4(g.rgb, -g.a) : composite.Load(int3(pixel, 0));
    float shipCoverage = opaqueOverlay ? 1.0 : 0.0;
    [branch] if (!opaqueOverlay && shipSphere.w > 0.0)
        shipCoverage = surfaceSun.Load(int3(pixel, 0)).a > 0.5 ? 1.0 : 0.0;
    float3 color = current.rgb;
    [branch] if (taa.x < 1.0 && current.a >= 0.0)
    {
        float3 pastRgb = 0.0;
        bool hasPast = false;
        const float2 vel = velocity.Load(int3(pixel, 0));
        if (vel.x > -5.0)
        {
            // Dynamic skinned character pixel: use exact per-vertex motion vector when history was on-screen.
            if (vel.x > -3.0)
            {
                const float2 uv = position.xy / size + vel;
                if (all(uv >= 0.0) && all(uv <= 1.0)) {
                    pastRgb = history.SampleLevel(linearClamp, uv, 0.0).rgb;
                    hasPast = true;
                }
            }
        }
        else
        {
            const float2 ndc = float2(2.0 * position.x / size.x - 1.0, 1.0 - 2.0 * position.y / size.y);
            const float3 view = normalize(camForward.xyz + ndc.x * camRight.w * camRight.xyz + ndc.y * camUp.w * camUp.xyz);
            const float4 seen = current.a > 0.0 ? float4(view * current.a * 1000.0, 1.0) : float4(view, 0.0);
            const float4 previous = mul(seen, shipCoverage > 0.0 ? reprojectShip : reproject);
            const float2 uv = previous.xy / previous.w * float2(0.5, -0.5) + 0.5;
            if (previous.w > 0.0 && all(uv >= 0.0) && all(uv <= 1.0)) {
                const float4 past = history.SampleLevel(linearClamp, uv, 0.0);
                // Fractional coverage means the bilinear colour spans the old silhouette.
                // Both the newly uncovered world and the moving hull need a clean first sample.
                if (past.a == shipCoverage) {
                    pastRgb = past.rgb;
                    hasPast = true;
                }
            }
        }
        if (hasPast)
        {
            float3 low = current.rgb, high = current.rgb;
            if (opaqueOverlay)
            {
                [unroll] for (int dy = -1; dy <= 1; ++dy)
                [unroll] for (int dx = -1; dx <= 1; ++dx)
                {
                    if (dx == 0 && dy == 0) continue;
                    const int3 q = int3(clamp(pixel + int2(dx, dy), int2(0, 0), int2(size) - 1), 0);
                    const float4 layer = glass.Load(q);
                    const float3 c = layer.a < 0.0 ? layer.rgb : composite.Load(q).rgb;
                    low = min(low, c);
                    high = max(high, c);
                }
            }
            else
            {
                [unroll] for (int dy = -1; dy <= 1; ++dy)
                [unroll] for (int dx = -1; dx <= 1; ++dx)
                {
                    if (dx == 0 && dy == 0) continue;
                    const int3 q = int3(clamp(pixel + int2(dx, dy), int2(0, 0), int2(size) - 1), 0);
                    const float3 c = composite.Load(q).rgb;
                    low = min(low, c);
                    high = max(high, c);
                }
            }
            color = lerp(clamp(pastRgb, low, high), current.rgb, taa.x);
        }
    }

    Output output;
    output.history = float4(color, shipCoverage);
    // The scene's light, linear: a glare or bloom term, in the same units, is added to `color` here. The diagnostic
    // views are measures, not light (tools/banc_qualite.py): their white stays 1, whatever the sun.
    // The glass after the smoothing, kept out of the history: what sticks to it moves with the ship, not the world.
    const float exposure=Exposure();
    // The glare at the observer's exposure, outside any local adaptation; the image keeps the light it did not move.
    const float4 glare=opaqueOverlay || taa.y>0.5?0.0:GlareAt(position.xy);
    // The eye adapts to each region around the global exposure: a backlit night side rises, a bright disc keeps its
    // markings. The region is read on the pixel's own light as the eye sees it, the Sun's veil with it (AdaptSeed.hlsl).
    // The scene's light is unchanged.
    const float pixelStops=log2(max((dot(color,LUMINANCE)+LOCAL_ADAPTATION_GLARE*dot(glare.rgb,LUMINANCE))*exposure/0.18,
        1e-12));
    // The reconstruction must respect the sky weight used to build the meter. Otherwise its
    // fallback sample amplifies the first trace of air at the outer limb by up to 15 stops.
    const float meterW = opaqueOverlay ? 0.0 : LocalMeterWeight(current.a, pixelStops);
    const float sceneExposure = meterW > 0.0 ? exposure * exp2(meterW * LocalAdaptation(position.xy / size, pixelStops)) : exposure;
    const float3 starlight=opaqueOverlay?0.0:celestial.Load(int3(pixel,0)).rgb*clamp(exposure,SKY_EYE_EXPOSURE,2000000.0);
    const float3 foreground=RodVision(color*(1.0-glare.a),sceneExposure)*sceneExposure+glare.rgb*exposure;
    // For a source S on visible foreground B, B + S*S/(B+S) is at least as
    // bright as either input as a transparent limb crosses the star field.
    const float stellarLuma=dot(starlight,LUMINANCE);
    const float contrast=stellarLuma/max(stellarLuma+dot(foreground,LUMINANCE),1.0e-20);
    const float3 shown=opaqueOverlay?color*exposure:(foreground+starlight*contrast)*g.a+g.rgb*exposure;
    const bool diagnostic = taa.y > 0.5;
    if (visor.x > 0.5 && !diagnostic)
        output.screen = float4(shown,current.a); // WalkingGlass refracts the resolved light before display.
    else
        output.screen = DisplayPixel(diagnostic ? (opaqueOverlay ? color : color*g.a+g.rgb) : shown,pixel,int2(size),diagnostic);
    return output;
}
