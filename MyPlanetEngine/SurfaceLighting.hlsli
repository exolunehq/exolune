// SurfaceLighting.hlsli - shared physical surface lighting helpers for terrain, rocks, tufts and foliage.
// Compiles under both SM 5.0 (FXC: ObjectPixel, TuftPixel, PlanetFoliage*) and SM 6.0 -HV 2018 (DXC: PixelShader*).
#ifndef SURFACE_LIGHTING_HLSLI
#define SURFACE_LIGHTING_HLSLI

static const float  SURFACE_LIGHTING_PI   = 3.14159265;
static const float3 SURFACE_LIGHTING_LUMA = float3(0.2126, 0.7152, 0.0722);

// Luma-normalized solar chromaticity from atmospheric transmittance, clamped to keep low-sun tints bounded.
float3 SunChroma(float3 sunTrans)
{
    const float luma = dot(max(sunTrans, 0.0), SURFACE_LIGHTING_LUMA);
    const float3 chroma = clamp(max(sunTrans, 0.0) / max(luma, 1e-5), 0.45, 2.2);
    return lerp(float3(1.0, 1.0, 1.0), chroma, smoothstep(1e-5, 1e-3, luma));
}

// Cosine-weighted sky hemisphere factor with a gentle zenith concentration: 1.0 upward, 0.44 vertical, 0.0 downward.
float SkyHemisphere(float nUp)
{
    const float hemi = saturate(0.5 + 0.5 * nUp);
    return lerp(hemi, hemi * hemi, 0.24);
}

// Directional sky irradiance on a surface of normal `normal`: warmer and brighter toward the circumsolar Mie hemisphere,
// cooler and deeper toward the Rayleigh anti-solar hemisphere. Singularity-free at normal == up and sun == up; equals
// sky * skyVis identically when normal == up. `coherence` in [0, 1] attenuates directional anisotropy on decohered geometry.
float3 DirectionalSkyIrradianceCoherent(float3 sky, float3 sunTrans, float3 normal, float3 up,
                                        float3 sun, float muS, float skyVis, float coherence)
{
    const float rawNUp = dot(normal, up);
    const float hemi = SkyHemisphere(rawNUp);
    const float horizAlign = clamp(dot(normal, sun) - rawNUp * muS, -1.0, 1.0) * coherence;
    const float dayWeight = smoothstep(-0.12, 0.08, muS);
    const float lowSun = 1.0 - smoothstep(0.05, 0.60, max(muS, 0.0));
    const float anisoMask = dayWeight * lerp(0.35, 1.0, saturate(skyVis));
    const float pos = max(horizAlign, 0.0);
    const float neg = max(-horizAlign, 0.0);
    const float3 sunChroma = SunChroma(sunTrans);
    const float warmGain = 1.0 + anisoMask * lerp(0.18, 0.34, lowSun) * pos;
    const float3 warmTint = lerp(float3(1.0, 1.0, 1.0), sunChroma, anisoMask * lerp(0.22, 0.45, lowSun) * pos);
    const float coolGain = 1.0 - anisoMask * lerp(0.14, 0.22, lowSun) * neg;
    const float3 coolTint = lerp(float3(1.0, 1.0, 1.0), float3(0.80, 0.96, 1.38), anisoMask * lerp(0.24, 0.42, lowSun) * neg);
    return sky * (hemi * skyVis) * (warmGain * coolGain) * (warmTint * coolTint);
}

float3 DirectionalSkyIrradiance(float3 sky, float3 sunTrans, float3 normal, float3 up,
                                float3 sun, float muS, float skyVis)
{
    return DirectionalSkyIrradianceCoherent(sky, sunTrans, normal, up, sun, muS, skyVis, 1.0);
}

// Analytical directional sky radiance in E / PI scale for glossy and wet-film reflections:
// energy-normalized upper-hemisphere luminance gradient (1.45 - 0.675 * rUp), zenith-blue / horizon-warm tint,
// and forward-scattered circumsolar Mie aureole.
float3 DirectionalSkyRadiance(float3 sky, float3 sunTrans, float3 refl, float3 up, float3 sun, float muS)
{
    const float rawRUp = dot(refl, up);
    const float rUp = saturate(rawRUp);
    const float dayWeight = smoothstep(-0.12, 0.08, muS);
    const float lowSun = 1.0 - smoothstep(0.05, 0.60, max(muS, 0.0));
    const float3 sunChroma = SunChroma(sunTrans);
    const float grad = 1.45 - 0.675 * rUp;
    const float3 horizonTint = lerp(float3(1.18, 1.04, 0.78), sunChroma, 0.25 * dayWeight * lowSun);
    const float3 zenithTint = float3(0.89, 0.98, 1.13);
    const float3 domeTint = lerp(float3(1.0, 1.0, 1.0), lerp(horizonTint, zenithTint, rUp), lerp(0.35, 1.0, dayWeight));
    const float cosRS = saturate(dot(refl, sun));
    const float c2 = cosRS * cosRS;
    const float c4 = c2 * c2;
    const float aureole = c4 * c4;
    const float3 mie = sunChroma * (dayWeight * (0.28 + 0.44 * lowSun) * aureole);
    const float horizonMask = lerp(0.35, 1.0, smoothstep(-0.25, 0.05, rawRUp));
    return (sky / SURFACE_LIGHTING_PI) * (grad * domeTint + mie) * horizonMask;
}

struct TerrainBounce
{
    float3 sun;
    float3 sky;
};

// One-bounce terrain radiosity over the terrain-facing solid angle `terrainView = saturate(1 - SkyHemisphere(nUp) * skyVis)`.
// Zero on flat open plains (nUp = 1, skyVis = 1). Boosts sunlit bounce when a shaded slope faces an opposite sunlit valley wall.
TerrainBounce TerrainBounceIrradiance(float3 bounceAlbedo, float3 sunBeam, float3 sky,
                                      float3 normal, float3 up, float3 sun, float muS,
                                      float skyVis, float sunShare)
{
    TerrainBounce b;
    const float nUp = dot(normal, up);
    const float vis = saturate(skyVis);
    const float terrainView = saturate(1.0 - SkyHemisphere(nUp) * vis);
    const float3 rho = min(max(bounceAlbedo, 0.0), 0.62);
    const float horizAlign = clamp(dot(normal, sun) - nUp * muS, -1.0, 1.0);
    const float oppSun = max(-horizAlign, 0.0);
    const float localSun = saturate(muS) * lerp(0.32, 1.0, saturate(sunShare));
    const float canyonFactor = saturate(1.0 - vis) + 0.55 * saturate(1.0 - max(nUp, 0.0));
    const float oppLit = oppSun * smoothstep(0.0, 0.20, muS) * saturate(0.45 + 0.55 * canyonFactor);
    const float effSun = min(localSun + 0.55 * oppLit, 1.0);
    b.sun = rho * sunBeam * (effSun * terrainView);
    b.sky = rho * sky * ((0.60 + 0.40 * vis) * terrainView);
    return b;
}

// Toksvig / LEAN roughness filtering combining material roughness, screen-space normal variance and sub-cell terrain slope spread.
float FilterTerrainAlpha(float roughness, float screenVar, float slopeSpread)
{
    const float a = roughness * roughness;
    return clamp(sqrt(a * a + 0.35 * max(screenVar, 0.0) + 0.50 * slopeSpread * slopeSpread), 0.015, 0.96);
}

// Fujii 2012 qualitative Oren-Nayar diffuse multiplier relative to Lambertian (1 / PI), energy-conserving with mean ~1.0.
float RoughDiffuseFactor(float nl, float nv, float lv, float roughness)
{
    const float cnl = saturate(nl);
    const float cnv = saturate(nv);
    const float sigma2 = roughness * roughness * 0.45;
    const float A = 1.0 / (1.0 + (0.5 - 2.0 / (3.0 * SURFACE_LIGHTING_PI)) * sigma2);
    const float B = sigma2 * A;
    const float s = lv - cnl * cnv;
    const float t = s > 0.0 ? max(max(cnl, cnv), 0.05) : 1.0;
    return max(A + B * (s / t), 0.0);
}

// Height-correlated Smith-GGX specular BRDF times Fresnel times N.L, in radiance per unit beam irradiance.
float TerrainGGX(float nl, float nv, float nh, float vh, float alpha, float f0)
{
    const float cnl = saturate(nl);
    const float cnv = saturate(nv);
    if (cnl <= 0.0 || cnv <= 0.0)
        return 0.0;
    const float cnh = saturate(nh);
    const float cvh = saturate(vh);
    const float a = max(alpha, 0.005);
    const float a2 = a * a;
    const float denom = cnh * cnh * (a2 - 1.0) + 1.0;
    const float D = a2 / (SURFACE_LIGHTING_PI * max(denom * denom, 1e-7));
    const float visV = cnv * sqrt(a2 + (1.0 - a2) * cnl * cnl);
    const float visL = cnl * sqrt(a2 + (1.0 - a2) * cnv * cnv);
    const float V = 0.5 / max(visV + visL, 1e-6);
    const float f = 1.0 - cvh;
    const float f2 = f * f;
    const float F = f0 + (1.0 - f0) * (f2 * f2 * f);
    return D * V * F * cnl;
}

// Bruneton 2010 rough water Fresnel matching Sea.hlsli:144, converting GGX alphaFilm to 1D RMS slope sigmaV.
float WaterFilmFresnel(float nv, float alphaFilm)
{
    const float sigmaV = max(alphaFilm, 0.0) * 0.70710678;
    const float oneMinusNv = saturate(1.0 - saturate(nv));
    const float grazing = oneMinusNv > 0.0 ? pow(oneMinusNv, 5.0 * exp(-2.69 * sigmaV)) : 0.0;
    return 0.0204 + 0.9796 * grazing / (1.0 + 22.7 * sigmaV * sqrt(sigmaV));
}

#endif
