// EmLight.hlsli - shared dynamic point-light helper for EM weapon muzzle & impact flashes.
// Reads emLightPos[2] and emLightColor[2] from FrameConstants (b0, Planet.hlsli):
//   emLightPos[i].xyz   : light position in face-local camera-relative metres
//   emLightPos[i].w     : inverse squared range (1 / (range * range)), 0.0 when disabled
//   emLightColor[i].rgb : linear HDR luminous intensity (scene units at 1 m, exposure-scaled on CPU)
//   emLightColor[i].w   : softening core radius squared (m^2, e.g. 0.06..0.16) to bound near-muzzle peaks
// Add to radiance only (never sunPart) so cloud shadows never attenuate local weapon flashes.
#ifndef EM_LIGHT_HLSLI
#define EM_LIGHT_HLSLI
#include "Planet.hlsli"

float3 EmDynamicLight(float3 worldPos, float3 normal, float3 viewDir, float3 albedo, float roughness, float metalness)
{
    float3 total = float3(0.0, 0.0, 0.0);
    [branch]
    if (emLightPos[0].w > 0.0 || emLightPos[1].w > 0.0)
    {
        const float EM_PI = 3.14159265;
        const float r = clamp(roughness, 0.06, 0.98);
        const float a = r * r;
        const float a2 = a * a;
        const float nv = max(dot(normal, viewDir), 0.001);
        const float k = (r + 1.0) * (r + 1.0) * 0.125;
        const float m = saturate(metalness);
        const float3 f0 = lerp(float3(0.04, 0.04, 0.04), albedo, m);
        const float3 diffAlbedo = albedo * ((1.0 - m) / EM_PI);

        [unroll]
        for (int i = 0; i < 2; ++i)
        {
            const float invR2 = emLightPos[i].w;
            if (invR2 <= 0.0)
                continue;
            const float3 delta = emLightPos[i].xyz - worldPos;
            const float d2 = dot(delta, delta);
            const float ratio = d2 * invR2;
            if (ratio >= 1.0)
                continue;
            const float win = 1.0 - ratio * ratio;
            const float softR2 = max(emLightColor[i].w, 0.04);
            const float atten = (win * win) / (d2 + softR2);
            const float3 l = delta * rsqrt(max(d2, 1e-6));
            const float rawNl = dot(normal, l);
            const float nl = saturate(rawNl);
            // Subtle wrap catches hand knuckles, pistol bevels, and recessed rails just behind the muzzle.
            const float wrapNl = saturate((rawNl + 0.18) / 1.18);
            const float3 h = normalize(l + viewDir);
            const float nh = saturate(dot(normal, h));
            const float vh = saturate(dot(viewDir, h));
            const float denom = nh * nh * (a2 - 1.0) + 1.0;
            const float d = a2 / (EM_PI * max(denom * denom, 1e-6));
            const float vis = 1.0 / max(4.0 * (nl * (1.0 - k) + k) * (nv * (1.0 - k) + k), 1e-4);
            const float3 fresnel = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);
            const float3 spec = d * vis * fresnel * nl;
            total += (diffAlbedo * wrapNl + spec) * (emLightColor[i].rgb * atten);
        }
    }
    return total;
}

#endif
