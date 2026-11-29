#include "Trail.hlsli"

// Over the ship's optical overlay: rgb is added to the scene, alpha is what the scene keeps. Light is in the scene's
// units: a white face square to the full Sun has radiance 1.

float Hash(float2 p)
{
    p = frac(p * float2(0.1031, 0.1030));
    p += dot(p, p.yx + 33.33);
    return frac((p.x + p.y) * p.x);
}

float Noise(float2 p)
{
    const float2 i = floor(p), f = p - i, w = f * f * (3.0 - 2.0 * f);
    return lerp(lerp(Hash(i), Hash(i + float2(1, 0)), w.x), lerp(Hash(i + float2(0, 1)), Hash(i + float2(1, 1)), w.x), w.y);
}

float4 PSMain(TrailPoint input) : SV_TARGET
{
    const float across = input.uv.x, born = input.uv.y;
    // Billows follow the emission time: they swell the edge and the depth, and stay with their parcel.
    const float billow = Noise(float2(born * 0.7, across * 0.8 + 3.0)) * 0.55 + Noise(float2(born * 1.9, across * 1.7)) * 0.3 + Noise(float2(born * 4.3, across * 3.1)) * 0.15;
    const float r = abs(across) / (0.55 + 0.95 * billow);
    const float depth = input.uv.z * exp(-r * r * r * r) * (0.75 + 0.5 * billow) * smoothstep(2.0, 1.3, abs(across)); // nothing left at the ribbon's edge
    const float cover = 1.0 - exp(-depth);
    if (cover < 0.002) discard;

    // Lit where it hangs: the low Sun through the air, the sky around it. Its side towards the Sun is brighter, its
    // shaded side keeps 35 %; towards the Sun its thin veil shines.
    const float3 toSun = normalize(sun.xyz), v = normalize(-input.pos);
    // The film's low Sun reaches the trail through a long path of air: well under a full Sun's white.
    const float height = saturate(sun.w * 4.0);
    const float3 beam = lerp(float3(0.90, 0.42, 0.18), float3(1.0, 0.90, 0.78), saturate(sun.w * 2.2)) * 0.30 * height;
    const float3 sky = lerp(float3(0.05, 0.06, 0.085), float3(0.15, 0.18, 0.23), saturate(sun.w * 3.0));
    const float facing = dot(normalize(input.side), toSun) * across * 0.5;
    const float shade = lerp(0.35, 1.0, saturate(0.5 + facing + 0.25 * (billow - 0.5)));
    const float forward = pow(saturate(dot(-v, toSun)), 8.0) * depth * exp(-depth) * 1.2;
    const float3 light = 0.85 * (beam * (shade + forward) + sky);
    return float4(light * cover, 1.0 - cover);
}
