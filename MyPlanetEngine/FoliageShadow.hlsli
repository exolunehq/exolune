// FoliageShadow.hlsli - 2-cascade planet-locked foliage & boulder sunlight shadow sampling (Komorebi dappled light)
// and anti-double-darkening Beer-Lambert composition with statistical CanopyLight.
// Compiles under both SM 5.0 (FXC) and SM 6.0 -HV 2018 (DXC).
#ifndef FOLIAGE_SHADOW_HLSLI
#define FOLIAGE_SHADOW_HLSLI

Texture2DArray<float> foliageSunMap : register(t55);
SamplerComparisonState foliageShadowCmp : register(s5);

// 9-tap Vogel disk PCF on a single cascade slice of the 2-cascade shadow map.
float SampleFoliageCascade(float3 pos, float3 normal, float3 sunDir, bool isLeaf, uint cascade)
{
    const float texel = cascade == 0u ? foliageShadowBias.x : foliageShadowBias.y;
    const float spanZ = cascade == 0u ? foliageShadowBias.z : foliageShadowBias.w;
    const float nl = saturate(dot(normal, sunDir));
    const float3 biasedPos = pos + (isLeaf
        ? sunDir * (1.8 * texel)
        : normal * ((1.2 + 2.4 * (1.0 - nl)) * texel) + sunDir * (0.65 * texel));

    const float4 clip = mul(float4(biasedPos, 1.0), foliageSunShadow[cascade]);
    const float2 uv = clip.xy * float2(0.5, -0.5) + 0.5;
    const float z = clip.z - (isLeaf ? 2.2 : 1.0) * (texel / max(spanZ, 1.0));
    if (any(uv <= 0.002) || any(uv >= 0.998) || z <= 0.0 || z >= 1.0)
        return 1.0;

    const float radius = (cascade == 0u ? 1.75 : 1.50) * foliageShadowInfo.y;
    // Fixed taps in the texel-snapped light grid stay registered through changes of terrain anchor.
    if (cascade == 1u) {
        const float2 d = 0.55 * radius;
        return 0.25 * (foliageSunMap.SampleCmpLevelZero(foliageShadowCmp, float3(uv + d, 1), z) +
                       foliageSunMap.SampleCmpLevelZero(foliageShadowCmp, float3(uv - d, 1), z) +
                       foliageSunMap.SampleCmpLevelZero(foliageShadowCmp, float3(uv + float2(d.x, -d.y), 1), z) +
                       foliageSunMap.SampleCmpLevelZero(foliageShadowCmp, float3(uv + float2(-d.x, d.y), 1), z));
    }

    // Precomputed 9-tap Vogel spiral offsets (golden angle = 2.399963 rad).
    static const float2 vogel[9] = {
        float2( 0.2357,  0.0000),
        float2(-0.3016,  0.2757),
        float2( 0.0446, -0.5251),
        float2( 0.4368,  0.4450),
        float2(-0.6929, -0.1419),
        float2( 0.6184, -0.4783),
        float2(-0.2072,  0.8240),
        float2(-0.3863, -0.8213),
        float2( 0.8586,  0.4535)
    };

    float sum = 0.0;
    [unroll]
    for (uint i = 0u; i < 9u; ++i)
    {
        const float2 off = vogel[i] * radius;
        sum += foliageSunMap.SampleCmpLevelZero(foliageShadowCmp, float3(uv + off, (float)cascade), z);
    }
    return sum * (1.0 / 9.0);
}

// Returns float2(shadowT, shadowWeight) for face-local camera-relative `pos`.
float2 SampleFoliageShadow(float3 pos, float3 normal, float3 sunDir, bool isLeaf)
{
    if (foliageShadowInfo.x < 0.5)
        return float2(1.0, 0.0);
    const float dist = length(pos);
    const float distFade = 1.0 - smoothstep(foliageShadowInfo.z, foliageShadowInfo.w, dist);
    if (distFade <= 0.0)
        return float2(1.0, 0.0);

    const float4 c0 = mul(float4(pos, 1.0), foliageSunShadow[0]);
    const float edge0 = max(abs(c0.x), abs(c0.y));
    const float4 c1 = mul(float4(pos, 1.0), foliageSunShadow[1]);
    const float edge1 = max(abs(c1.x), abs(c1.y));
    if (edge1 >= 0.98 || c1.z <= 0.0 || c1.z >= 1.0)
        return float2(1.0, 0.0);

    const float borderFade = smoothstep(0.98, 0.84, edge1);
    const float weight = distFade * borderFade;

    float shadowT;
    if (edge0 < 0.84 && c0.z > 0.0 && c0.z < 1.0)
    {
        shadowT = SampleFoliageCascade(pos, normal, sunDir, isLeaf, 0u);
    }
    else if (edge0 < 0.96 && c0.z > 0.0 && c0.z < 1.0)
    {
        const float t0 = SampleFoliageCascade(pos, normal, sunDir, isLeaf, 0u);
        const float t1 = SampleFoliageCascade(pos, normal, sunDir, isLeaf, 1u);
        shadowT = lerp(t0, t1, smoothstep(0.84, 0.96, edge0));
    }
    else
    {
        shadowT = SampleFoliageCascade(pos, normal, sunDir, isLeaf, 1u);
    }
    return float2(shadowT, weight);
}

// Anti-double-darkening composition with statistical CanopyLight:
// Replaces only the drawn-tree statistical attenuation d^drawnShare with geometric shadowT inside the shadow cascades,
// preserving 100% sunlit komorebi gaps, deep canopy shadows, and exact mean-luminance continuity across the fade.
float ComposeCanopyDirect(float canopyDirect, float shadowT, float shadowWeight, float drawnShare)
{
    const float d = clamp(canopyDirect, 1e-4, 1.0);
    const float s = saturate(drawnShare);
    const float w = saturate(shadowWeight);
    const float tUndrawn = pow(d, 1.0 - s);
    const float tDrawnStat = pow(d, s);
    return tUndrawn * lerp(tDrawnStat, shadowT, w);
}

#endif // FOLIAGE_SHADOW_HLSLI
