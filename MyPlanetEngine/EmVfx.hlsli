// EmVfx.hlsli - Grounded electromagnetic coilgun VFX (muzzle micro-arc, traveling kinetic
// tungsten tracer streaks, incandescent rail/impact spark needles, water ripple rings,
// ballistic debris/regolith ejecta, soft-depth impact dust & ozone wisps, glare cores).
#ifndef EM_VFX_HLSLI
#define EM_VFX_HLSLI

#include "Planet.hlsli"

struct EmVfxPrimGpu
{
    float4 p0;      // xyz: start/center in camera-relative face-space (m), w: kind (0..6)
    float4 p1;      // xyz: end pos (0,1,2,4-streak) or plane normal (3), w: half-width / radius (m)
    float4 color;   // rgb: linear radiance or base albedo, a: intensity / opacity
    float4 params;  // x: ageNorm [0..1], y: seed [0..1], z: softDepth (m) or subtype, w: spin / extra
};

cbuffer EmVfxFrame : register(b1)
{
    float4 emSunColor;    // xyz: direct sun irradiance (linear), w: airless flag (0 or 1)
    float4 emSkyColor;    // xyz: sky ambient irradiance (linear), w: emissiveScale (perceptual->linear)
    float4 emSunDirFace;  // xyz: unit sun dir in face frame, w: clock (s)
    float4 emExtra;       // x: nightBoost [1..2.2], yzw: reserved
};

StructuredBuffer<EmVfxPrimGpu> emVfxPrims : register(t0);

#if defined(EM_VFX_COMPOSITE)
Texture2D<float> emSceneDepthTex : register(t1);
#endif

struct EmVfxVOut
{
    float4 position : SV_POSITION;
    float2 uv       : TEXCOORD0;
    float4 color    : COLOR0;
    float4 params   : TEXCOORD1; // x: ageNorm, y: seed, z: softDepth / subtype, w: kind
    float4 extra    : TEXCOORD2; // xy: sun2D (Kind 5), z: aaScale, w: aux
};

uint EmVfxHash(uint x)
{
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

float EmHash2i(int2 c, uint seed)
{
    const uint hx = (uint)(c.x + 0x40000000);
    const uint hy = (uint)(c.y + 0x40000000);
    const uint h = EmVfxHash(hx * 0x9e3779b1u ^ EmVfxHash(hy * 0x85ebca77u ^ seed));
    return (float)(h & 0xffffu) * (1.0 / 65535.0);
}

float EmNoise2(float2 p, uint seed)
{
    const float2 fl = floor(p);
    const int2 i = (int2)fl;
    const float2 f = p - fl;
    const float2 u = f * f * (3.0 - 2.0 * f);
    const float a = EmHash2i(i, seed);
    const float b = EmHash2i(i + int2(1, 0), seed);
    const float c = EmHash2i(i + int2(0, 1), seed);
    const float d = EmHash2i(i + int2(1, 1), seed);
    return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
}

float EmWispFbm(float2 p, uint seed, out float baseN, out float2 warpedP)
{
    const float2x2 rot = float2x2(0.80, -0.60, 0.60, 0.80);
    const float w0 = EmNoise2(p * 0.92, seed ^ 0x13579bdfu);
    const float w1 = EmNoise2(p * 0.92 + float2(3.7, -2.1), seed ^ 0x2468ace1u);
    float2 q = p + float2(w0 - 0.5, w1 - 0.5) * 1.18;
    warpedP = q;
    baseN = EmNoise2(q, seed);
    float sum = 0.54 * baseN;
    q = mul(rot, q) * 2.04 + float2(1.7, 3.1);
    sum += 0.30 * EmNoise2(q, seed ^ 0x517cc1b7u);
    q = mul(rot, q) * 2.06 + float2(-2.9, 1.3);
    sum += 0.16 * EmNoise2(q, seed ^ 0x3c6ef372u);
    return sum;
}

#if defined(EM_VFX_VS)
EmVfxVOut VSMain(uint vid : SV_VertexID, uint iid : SV_InstanceID)
{
    EmVfxVOut o = (EmVfxVOut)0;
    o.position = float4(-3.0, -3.0, 0.0, 1.0);

    const float2 corners[4] = {
        float2(-1.0, -1.0),
        float2( 1.0, -1.0),
        float2(-1.0,  1.0),
        float2( 1.0,  1.0)
    };
    const float2 uv = corners[vid & 3u];
    const EmVfxPrimGpu p = emVfxPrims[iid];
    const float kindF = p.p0.w;
    const int kind = (int)(kindF + 0.5);

    const bool isRibbon = (kind == 0 || kind == 1 || kind == 2 || (kind == 4 && p.params.z > 0.5));
    float3 posFace = p.p0.xyz;
    float2 sun2D = float2(0.0, 0.0);
    float aaScale = 1.0;

    if (isRibbon)
    {
        const float3 a = p.p0.xyz;
        const float3 b = p.p1.xyz;
        const float3 mid = 0.5 * (a + b);
        const float3 axis = b - a;
        const float segLen2 = dot(axis, axis);
        if (segLen2 < 1e-10)
            return o;
        const float zMid = dot(mid, camForward.xyz);
        if (zMid < -0.5 * sqrt(segLen2) - 0.15)
            return o;

        float3 across = cross(axis, mid);
        float cr2 = dot(across, across);
        if (cr2 < 1e-10)
        {
            across = cross(axis, camUp.xyz);
            cr2 = dot(across, across);
            if (cr2 < 1e-10)
                across = camRight.xyz;
            else
                across *= rsqrt(cr2);
        }
        else
        {
            across *= rsqrt(cr2);
        }

        const float zSafe = max(zMid, 0.10);
        const float minPixW = zSafe * max(taa.w, 1e-5) * (kind == 1 ? 2.35 : (kind == 2 ? 1.05 : 0.85));
        const float physW = max(p.p1.w, 1e-4);
        const float halfW = max(physW, minPixW);
        const float aaFloor = (kind == 1) ? 0.78 : 0.50;
        aaScale = lerp(aaFloor, 1.0, saturate(physW / halfW));

        posFace = lerp(a, b, uv.x * 0.5 + 0.5) + across * (uv.y * halfW);
    }
    else if (kind == 3)
    {
        // Flat surface-aligned ripple ring in plane perpendicular to p1.xyz.
        const float3 center = p.p0.xyz;
        const float r = max(p.p1.w, 0.01);
        if (dot(center, camForward.xyz) < -r - 0.25)
            return o;
        const float3 n = normalize(p.p1.xyz);
        const float3 ref = abs(n.y) < 0.85 ? float3(0.0, 1.0, 0.0) : float3(1.0, 0.0, 0.0);
        const float3 tX = normalize(cross(n, ref));
        const float3 tY = cross(n, tX);
        posFace = center + (tX * uv.x + tY * uv.y) * r;
    }
    else
    {
        // Camera-facing billboard (Kind 4 solid debris chip, Kind 5 soft puff/ozone wisp, Kind 6 bloom core).
        const float3 center = p.p0.xyz;
        const float zCenter = dot(center, camForward.xyz);
        float r = max(p.p1.w, 1e-4);
        if (zCenter < -r - 0.15)
            return o;
        if (kind == 4)
        {
            const float minPixR = max(zCenter, 0.12) * max(taa.w, 1e-5) * 0.90;
            const float physR = r;
            r = max(physR, minPixR);
            aaScale = lerp(0.55, 1.0, saturate(physR / r));
        }
        float s, c;
        sincos(p.params.w, s, c);
        const float3 right = camRight.xyz * c + camUp.xyz * s;
        const float3 up = -camRight.xyz * s + camUp.xyz * c;
        posFace = center + (right * uv.x + up * uv.y) * r;
        sun2D = float2(dot(right, emSunDirFace.xyz), dot(up, emSunDirFace.xyz));
    }

    o.position = mul(float4(posFace, 1.0), viewProj);
    o.uv = uv;
    o.color = p.color;
    o.params = float4(p.params.xyz, kindF);
    o.extra = float4(sun2D, aaScale, p.params.w);
    return o;
}
#endif

#if defined(EM_VFX_OVERLAY)
// Overlay pass into mShip.OverlayTarget() (post-TAA, hardware reversed-Z GREATER, DepthWrite=0).
// Blend state: Src=ONE, Dst=SRC_ALPHA; Alpha: Src=ZERO, Dst=SRC_ALPHA.
//   Additive emissive: float4(emissiveRgb, 1.0)
//   Premultiplied alpha: float4(litRgb * alpha, 1.0 - alpha)
float4 PSMain(EmVfxVOut i) : SV_TARGET0
{
    const float2 uv = i.uv;
    const float age = saturate(i.params.x);
    const uint seed = EmVfxHash((uint)(i.params.y * 65535.0) + 1733u);
    const int kind = (int)(i.params.w + 0.5);
    const float aaScale = i.extra.z;
    const float airless = emSunColor.w;

    if (kind == 0)
    {
        // Kind 0: Grounded muzzle EM rail micro-arc wedge (35-48 ms, blue-white core + jagged cyan filament).
        const float u = uv.x * 0.5 + 0.5;
        const float v = uv.y;
        const float envelope = lerp(0.45, 1.0, smoothstep(0.0, 0.22, u)) * pow(max(1.0 - u, 0.0), 0.72);
        const float wNorm = v / max(envelope, 0.05);

        // High-frequency ionized arc filament + subtle secondary micro-arc inside the rail discharge needle.
        const float kink = (EmNoise2(float2(u * 9.5 + i.params.y * 19.0, age * 7.0), seed) - 0.5)
                         * 0.52 * smoothstep(0.0, 0.22, u) * (1.0 - 0.40 * u);
        const float kink2 = (EmNoise2(float2(u * 13.0 - i.params.y * 11.0, age * 9.0 + 3.1), seed ^ 0x517cc1b7u) - 0.5)
                          * 0.78 * smoothstep(0.05, 0.35, u);
        const float core = exp2(-34.0 * (wNorm - kink) * (wNorm - kink)) * smoothstep(0.0, 0.05, u) * smoothstep(1.0, 0.12, u);
        const float branch = 0.48 * exp2(-42.0 * (wNorm - kink2) * (wNorm - kink2)) * smoothstep(0.10, 0.30, u) * smoothstep(0.95, 0.35, u);
        const float sheath = exp2(-9.5 * wNorm * wNorm) * smoothstep(0.0, 0.08, u) * pow(max(1.0 - u, 0.0), 1.15);
        const float crownFlash = exp2(-26.0 * (u * u * 7.5 + v * v * 3.5));
        const float fade = pow(max(1.0 - age, 0.0), 1.35) * i.color.a * aaScale;

        const float3 coreTint = float3(0.95, 0.98, 1.00);
        const float3 sheathTint = lerp(i.color.rgb, float3(0.26, 0.58, 1.00), age * 0.65);
        const float sheathWeight = lerp(0.32, 0.12, airless);
        const float3 rad = (coreTint * ((core + branch) * 1.75 + crownFlash * 0.95) + sheathTint * (sheath * sheathWeight))
                         * fade * emSkyColor.w;
        if (max(rad.r, max(rad.g, rad.b)) <= 1e-6)
            discard;
        return float4(rad, 1.0);
    }

    if (kind == 1)
    {
        // Kind 1: Moving kinetic tungsten micro-slug tracer streak (NEVER static laser beam).
        const float u = uv.x * 0.5 + 0.5; // 0 = trailing tail, 1 = slug nose
        const float v = uv.y;
        const float core = exp2(-10.5 * v * v);
        const float halo = exp2(-3.0 * v * v);

        // Hot incandescent tungsten slug nose + rapid Mach wake decay behind it.
        const float nose = exp2(-32.0 * (1.0 - u) * (1.0 - u)) * smoothstep(1.0, 0.96, u);
        const float tail = pow(saturate(u), 1.65) * smoothstep(1.0, 0.92, u) * smoothstep(0.0, 0.15, u);
        const float flicker = 0.90 + 0.10 * EmNoise2(float2(u * 14.0, i.params.y * 29.0 + emSunDirFace.w * 20.0), seed);

        const float3 tungstenHead = float3(1.00, 0.96, 0.85);
        const float3 ionizedWake = lerp(i.color.rgb, float3(0.56, 0.86, 1.00), (1.0 - u) * (1.0 - airless) * 0.72);
        const float intensity = i.color.a * aaScale * flicker;
        const float3 rad = (tungstenHead * (nose * core * 2.25) + ionizedWake * (tail * (core * 0.95 + halo * 0.28)))
                         * intensity * emSkyColor.w;
        if (max(rad.r, max(rad.g, rad.b)) <= 1e-6)
            discard;
        return float4(rad, 1.0);
    }

    if (kind == 2)
    {
        // Kind 2: Velocity-stretched incandescent metal/tungsten spark needle.
        const float u = uv.x * 0.5 + 0.5; // 0 = tail, 1 = hot leading spark
        const float v = uv.y;
        const float width = lerp(0.42, 1.0, u);
        const float crossProf = exp2(-14.0 * (v * v) / max(width * width, 0.08));
        const float alongProf = pow(saturate(u), 1.15) * smoothstep(1.0, 0.88, u) * smoothstep(0.0, 0.14, u);
        const float twinkle = 0.76 + 0.24 * sin(age * 38.0 + i.params.y * 62.83);
        const float coolFade = pow(max(1.0 - age, 0.0), 1.25) * i.color.a * aaScale * twinkle;

        // Blackbody cooling: white-gold -> bright amber -> deep molten orange ember.
        const float3 hot = float3(1.00, 0.97, 0.88);
        const float3 mid = float3(1.00, 0.72, 0.28);
        const float3 ember = float3(0.95, 0.28, 0.05);
        const float3 blackbody = age < 0.35
            ? lerp(hot, mid, age / 0.35)
            : lerp(mid, ember, (age - 0.35) / 0.65);

        const float3 rad = (blackbody * i.color.rgb) * (crossProf * alongProf * coolFade * 1.95 * emSkyColor.w);
        if (max(rad.r, max(rad.g, rad.b)) <= 1e-6)
            discard;
        return float4(rad, 1.0);
    }

    if (kind == 3)
    {
        // Kind 3: Water impact expanding concentric foam ripple ring.
        const float r = length(uv);
        if (r > 1.0)
            discard;
        const float ang = atan2(uv.y, uv.x);
        const float azNoise = EmNoise2(float2(cos(ang) * 2.6 + i.params.y * 11.0, sin(ang) * 2.6 + age * 2.0), seed);
        const float rWarp = r + (azNoise - 0.5) * 0.085;

        // Primary outer foam crest + delicate secondary capillary ring.
        const float ring1 = exp2(-85.0 * (rWarp - 0.78) * (rWarp - 0.78));
        const float ring2 = 0.52 * exp2(-110.0 * (rWarp - 0.48) * (rWarp - 0.48)) * (1.0 - age * 0.65);
        const float foamBreakup = smoothstep(0.24, 0.82, azNoise * 0.75 + 0.35 * (1.0 - age));
        const float fade = smoothstep(0.0, 0.04, age) * pow(max(1.0 - age, 0.0), 1.30);
        const float alpha = saturate((ring1 + ring2) * foamBreakup * fade * i.color.a);
        if (alpha <= 0.004)
            discard;

        const float3 lit = i.color.rgb * (emSunColor.rgb * 0.58 + emSkyColor.rgb * 0.95);
        return float4(lit * alpha, 1.0 - alpha);
    }

    // Kind 4: Ballistic debris (stone chips, wood splinters, glass shards, snow clumps, regolith, water droplets).
    if (i.params.z > 0.5)
    {
        // Velocity-stretched translucent water splash geyser droplet streak.
        const float u = uv.x * 0.5 + 0.5;
        const float v = uv.y;
        const float prof = exp2(-5.5 * v * v) * smoothstep(0.0, 0.18, u) * smoothstep(1.0, 0.75, u);
        const float fade = smoothstep(0.0, 0.03, age) * (1.0 - smoothstep(0.55, 1.0, age));
        const float alpha = saturate(prof * fade * i.color.a * aaScale);
        if (alpha <= 0.004)
            discard;
        const float glint = exp2(-18.0 * (u - 0.76) * (u - 0.76) - 10.0 * v * v);
        const float3 lit = i.color.rgb * (emSunColor.rgb * (0.45 + 0.85 * glint) + emSkyColor.rgb * 0.90);
        return float4(lit * alpha, 1.0 - alpha);
    }
    else
    {
        // Faceted angular solid debris shard (stone, wood, glass, dirt, sand, snow, lunar regolith).
        const float ang = atan2(uv.y, uv.x);
        const float facet = 0.76 + 0.24 * sin(ang * 3.0 + i.params.y * 25.0) * cos(ang * 2.0 - i.params.y * 13.0);
        const float r = length(uv) / max(facet, 0.35);
        if (r > 1.0)
            discard;
        const float mask = 1.0 - smoothstep(0.70, 1.0, r);
        const float fade = 1.0 - smoothstep(0.75, 1.0, age);
        const float alpha = saturate(mask * fade * i.color.a * aaScale);
        if (alpha <= 0.004)
            discard;

        // Tumbling directional glint (dramatic specular flash on glass shards when params.z < -0.5).
        const float tumble = 0.5 + 0.5 * sin(i.extra.w * 2.0 + i.params.y * 31.0);
        const float glassSpec = (i.params.z < -0.5) ? pow(tumble, 6.0) * 2.8 : tumble * 0.35;
        const float3 lit = i.color.rgb * (emSunColor.rgb * (0.38 + 0.62 * tumble) + emSkyColor.rgb * 0.85)
                         + emSunColor.rgb * glassSpec * 0.55;
        return float4(lit * alpha, 1.0 - alpha);
    }
}
#endif

#if defined(EM_VFX_COMPOSITE)
// Composite pass into mComposite (HdrFormat, before mGlare.Draw, reading sceneDepthTex at t1).
// Blend state: Premultiplied alpha (Src=ONE, Dst=INV_SRC_ALPHA; Alpha: Src=ZERO, Dst=ONE, RGB write).
//   Soft translucent puff: float4(litRgb * alpha, alpha)
//   Additive glare core:   float4(emissiveRgb, 0.0)
float4 PSMain(EmVfxVOut i) : SV_TARGET0
{
    const float sceneDepth = emSceneDepthTex.Load(int3(int2(i.position.xy), 0));
    if (i.position.z <= sceneDepth)
        discard;

    float softFade = 1.0;
    if (sceneDepth > 1e-7 && i.params.z > 0.005)
    {
        const float sceneZ = 0.05 / sceneDepth;
        const float partZ  = 0.05 / max(i.position.z, 1e-7);
        softFade = smoothstep(0.0, i.params.z, sceneZ - partZ);
        if (softFade <= 0.004)
            discard;
    }

    const float2 uv = i.uv;
    const float age = saturate(i.params.x);
    const int kind = (int)(i.params.w + 0.5);

    if (kind == 6)
    {
        // Kind 6: Compact hot muzzle/impact emissive bloom core feeding Exolune's physical mGlare.
        const float r2 = dot(uv, uv);
        if (r2 > 1.0)
            discard;
        const float core = exp2(-12.0 * r2) + 0.24 * exp2(-3.2 * r2) * (1.0 - smoothstep(0.55, 1.0, r2));
        const float fade = pow(max(1.0 - age, 0.0), 1.65) * i.color.a * softFade;
        const float3 rad = i.color.rgb * (core * fade * emSkyColor.w);
        if (max(rad.r, max(rad.g, rad.b)) <= 1e-6)
            discard;
        return float4(rad, 0.0); // pure additive into mComposite
    }

    // Kind 5: Domain-warped soft-depth impact dust / soil / snow / water mist / muzzle ozone wisp.
    const uint seed = EmVfxHash((uint)(i.params.y * 65535.0) + 911u);
    const float flow = age * 1.45;
    const float2 warpP = uv * 1.35 + float2(flow * 0.20, -flow * 0.14);
    const float2 silWarp = float2(
        EmNoise2(warpP, seed ^ 0x3c6ef372u),
        EmNoise2(warpP + float2(4.1, -2.7), seed ^ 0x517cc1b7u)) - 0.5;
    const float2 uvW = uv + silWarp * 0.44;
    const float r2 = dot(uvW, uvW);
    if (r2 > 1.0)
        discard;

    const float radial = exp(-2.6 * r2) * smoothstep(1.0, 0.14, r2);
    const float2 p = uv * 1.80 + silWarp * 0.35 + float2(-flow * 0.35, flow * 0.18);
    float baseN;
    float2 warpedP;
    const float fbm = EmWispFbm(p, seed, baseN, warpedP);

    // Age-driven edge erosion: wisps break up organically as they dissipate.
    const float erodeLo = lerp(0.18, 0.58, age * age);
    const float erodeHi = lerp(0.74, 0.90, age);
    const float mask = radial * smoothstep(erodeLo, erodeHi, fbm);
    const float lifeFade = smoothstep(0.0, 0.035, age) * (1.0 - smoothstep(0.58, 1.0, age));
    const float alpha = saturate(i.color.a * mask * lifeFade * softFade);
    if (alpha <= 0.003)
        discard;

    // 1-tap directional sun relief for 3D billowing depth.
    float3 lit = i.color.rgb * (emSunColor.rgb * 0.55 + emSkyColor.rgb * 0.92);
    const float2 sun2D = i.extra.xy;
    const float sunMag = length(sun2D);
    if (sunMag > 0.05)
    {
        const float2 sStep = (sun2D / sunMag) * 0.30;
        const float dTowardSun = EmNoise2(warpedP + sStep, seed);
        const float relief = clamp((baseN - dTowardSun) * 1.85 - dot(uv, sun2D) * 0.28, -0.45, 0.45);
        const float3 shadeTint = relief >= 0.0
            ? lerp(float3(1.0, 1.0, 1.0), float3(1.28, 1.25, 1.20), relief * 2.0)
            : lerp(float3(1.0, 1.0, 1.0), float3(0.58, 0.68, 0.84), (-relief) * 2.0);
        lit *= shadeTint;
    }

    return float4(lit * alpha, alpha);
}
#endif

#endif // EM_VFX_HLSLI
