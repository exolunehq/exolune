// WeaponPixel.hlsl - Forward HDR GGX PBR shading for articulated first-person EM weapons.
// Writes radiance (+distance km in alpha), direct sunlight (for cloud shadows in AtmospherePass)
// and screen-space TAA velocity (delta prevUv - currUv, or -4 when disoccluded).
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#include "Atmosphere.hlsli"
#include "SceneExposure.hlsli"
#include "PlanetMap.hlsli"
#include "Characters.hlsli"
#include "EmLight.hlsli"
#include "Weapon.hlsli"

StructuredBuffer<WeaponMaterial> wpnMaterials : register(t32);
Texture2D<float>  wpnCharShadowMap : register(t33);
Texture2D<float>  wpnCityShadowMap : register(t34);
Texture2D<float>  wpnShipShadowMap : register(t35);
Texture2D<float4> wpnTextures[4]   : register(t0, space1);

SamplerComparisonState wpnShadowSampler : register(s4);
SamplerState           wpnSampler       : register(s5);

struct Output
{
    float4 radiance : SV_TARGET0;
    float4 sunPart  : SV_TARGET1;
    float2 velocity : SV_TARGET2;
};

float WpnSampleShadowPcf(Texture2D<float> map, float4x4 mat, float3 p, float3 n,
                         float biasOffset, float depthBias, float invSize)
{
    float4 c = mul(float4(p + n * biasOffset, 1.0), mat);
    c.xyz /= max(c.w, 1e-6);
    const float2 uv = c.xy * float2(0.5, -0.5) + 0.5;
    float result = 1.0;
    if (all(uv >= 0.0) && all(uv <= 1.0) && c.z >= 0.0 && c.z <= 1.0)
    {
        float lit = 0.0;
        [unroll] for (int y = -1; y <= 1; ++y)
        [unroll] for (int x = -1; x <= 1; ++x)
            lit += map.SampleCmpLevelZero(wpnShadowSampler, uv + float2(x, y) * invSize, c.z - depthBias);
        const float edge = min(min(uv.x, uv.y), min(1.0 - uv.x, 1.0 - uv.y));
        result = lerp(1.0, lit / 9.0, smoothstep(0.0, 0.045, edge));
    }
    return result;
}

Output PSMain(WeaponPixel input)
{
    const uint matId = asuint(wpnShadowMat._11);
    const WeaponMaterial m = wpnMaterials[matId];

    // 1. Sample 2K PBR atlas maps (albedo sRGB, linear ORM, BC5 tangent normal).
    float3 albedo = m.baseColor.rgb;
    if (m.tex.x >= 0)
        albedo *= wpnTextures[NonUniformResourceIndex(m.tex.x)].Sample(wpnSampler, input.uv).rgb;

    float ao = 1.0;
    float rough = clamp(m.roughness, 0.05, 0.98);
    float metal = saturate(m.metallic);
    if (m.tex.z >= 0)
    {
        const float3 orm = wpnTextures[NonUniformResourceIndex(m.tex.z)].Sample(wpnSampler, input.uv).rgb;
        ao    = lerp(1.0, orm.r, saturate(m.aoStrength));
        rough = clamp(orm.g * m.roughness, 0.05, 0.98);
        metal = saturate(orm.b * m.metallic);
    }

    const float3 v = normalize(-input.pos);
    float3 nGeom = normalize(input.normal);
    const bool front = dot(nGeom, v) >= 0.0;
    if (!front) nGeom = -nGeom;

    float3 n = nGeom;
    if (m.tex.y >= 0 && m.normalScale > 0.001)
    {
        const float3 t = normalize(input.tangent.xyz - n * dot(n, input.tangent.xyz) + 1e-6);
        // glTF OpenGL tangent-space normal map in left-handed Exolune face frame (matches CharacterPixel & ShipPixel).
        const float3 b = cross(n, t) * input.tangent.w * (front ? -1.0 : 1.0);
        const float2 rawRg = wpnTextures[NonUniformResourceIndex(m.tex.y)].Sample(wpnSampler, input.uv).rg * 2.0 - 1.0;
        const float2 rg = rawRg * m.normalScale;
        const float3 bump = float3(rg, sqrt(saturate(1.0 - dot(rg, rg))));
        n = normalize(bump.x * t + bump.y * b + bump.z * n);
    }

    // Normal-map variance anti-aliasing widens grazing micro-highlights on grip stippling & CNC bevels.
    rough = saturate(sqrt(rough * rough + 0.25 * max(dot(ddx(n), ddx(n)), dot(ddy(n), ddy(n)))));

    // 2. Exolune physical atmosphere & sun irradiance.
    const float3 sun = lightDir.xyz;
    const float3 up = camVertical.xyz;
    const float altitude = max(camVertical.w, 0.0);
    const float mu = dot(up, sun);
    const float haze = RegionalGround(PlanetDirection(up));
    const float3 beam = SUN_ILLUMINANCE * SunTransmittance(altitude, mu, haze);
    const float3 sky = SkyIrradiance(altitude, mu, haze);

    // 3. Direct sunlight GGX microfacet BRDF + 3x3 PCF shadows (character hands/body, city, ship).
    const float nl = saturate(dot(n, sun));
    const float nv = max(dot(n, v), 0.001);
    const float3 hv = normalize(sun + v);
    const float nh = saturate(dot(n, hv));
    const float vh = saturate(dot(v, hv));

    float shadow = 1.0;
    if (charShadowBox.w > 0.5)
        shadow *= WpnSampleShadowPcf(wpnCharShadowMap, charShadow, input.pos, nGeom, 0.006, 0.00045, max(wpnScreen.z, 1.0 / 2048.0));
    if (cityLandGrid.w > 0.5)
        shadow *= WpnSampleShadowPcf(wpnCityShadowMap, citySunShadow, input.pos, nGeom, 0.035, 0.00004, 1.0 / 4096.0);
    if (shipSphere.w > 0.0)
        shadow *= WpnSampleShadowPcf(wpnShipShadowMap, shipSunShadow, input.pos, nGeom, 0.025, 0.0004, 1.0 / 2048.0);

    const float alpha = rough * rough;
    const float a2 = alpha * alpha;
    const float denom = nh * nh * (a2 - 1.0) + 1.0;
    const float d = a2 / (PI * max(denom * denom, 1e-6));
    const float k = (rough + 1.0) * (rough + 1.0) * 0.125;
    const float vis = 1.0 / max(4.0 * (nl * (1.0 - k) + k) * (nv * (1.0 - k) + k), 1e-5);
    const float3 f0 = lerp(float3(0.04, 0.04, 0.04), albedo, metal);
    const float3 fresnel = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);

    const float3 diffBrdf = albedo * ((1.0 - metal) / PI);
    const float3 direct = (diffBrdf + d * vis * fresnel) * beam * nl * shadow;

    // 4. Analytical finger contact AO from crew_lead's live posed hands + sky/ground IBL + EM dynamic flash light.
    float handAo = 1.0;
    if (wpnEmissive.w > 0.5)
        handAo = CharWeaponFingerOcclusion(input.pos, nGeom);
    const float totalAo = ao * handAo;

    const float nu = dot(n, up);
    const float3 ground = (sky + beam * max(mu, 0.0)) * 0.17;
    const float3 hemiLight = sky * (0.5 + 0.5 * nu) + ground * (0.5 - 0.5 * nu);
    float3 ambient = diffBrdf * hemiLight * totalAo;

    const float3 refl = reflect(-v, n);
    const float ru = dot(refl, up);
    const float3 envSky = lerp(ground / PI, sky / PI * (1.42 - 0.68 * saturate(ru)), smoothstep(-0.08, 0.08, ru));
    const float3 envDiff = hemiLight / PI;
    const float3 envSample = lerp(envSky, envDiff, sqrt(rough));
    const float3 envFresnel = f0 + (max(1.0 - rough, f0) - f0) * pow(saturate(1.0 - nv), 5.0);
    const float specAo = saturate(totalAo + 0.18);
    ambient += envSample * envFresnel * (1.0 - 0.42 * rough) * specAo;

    // Dynamic EM muzzle/impact flash light (radiance only, never sunPart).
    ambient += EmDynamicLight(input.pos, n, v, albedo, rough, metal) * totalAo;

    // 5. Grounded diegetic emissive roles (scaled by NightInstrumentGain so crisp day and night).
    float3 emission = float3(0.0, 0.0, 0.0);
    const float instGain = NightInstrumentGain();
    if (m.role == 1u)
    {
        // Recessed copper EM induction rails: pure unlit copper at rest, crisp electric cyan flash on discharge.
        const float heat = saturate(wpnEmissive.x);
        if (heat > 0.001)
        {
            const float3 pulse = float3(0.24, 0.84, 1.00) * (pow(heat, 1.35) * 4.2)
                               + float3(0.92, 0.97, 1.00) * (pow(heat, 3.0) * 3.0);
            emission = pulse * instGain;
        }
    }
    else if (m.role == 2u)
    {
        // Understated 6-bar rear slide capacitor micro-LED gauge.
        float mask = 1.0;
        if (m.tex.w >= 0)
            mask = wpnTextures[NonUniformResourceIndex(m.tex.w)].Sample(wpnSampler, input.uv).r;
        const float seg = min(floor(saturate(input.uv.x) * 6.0), 5.0);
        const float level = saturate(wpnEmissive.y);
        const float lit = step((seg + 0.5) / 6.0, level + 0.001);
        const float3 litCol = wpnLedColor.rgb * (1.85 * instGain);
        const float3 unlitCol = m.emissive * (0.03 * instGain);
        emission = lerp(unlitCol, litCol, lit) * mask;
    }
    else if (m.role == 3u)
    {
        // Warm amber/tritium 3-dot combat iron sights.
        emission = m.emissive * (1.15 * instGain);
    }

    // 6. Exact screen-space TAA velocity (matches CharacterPixel.hlsl & ToneMap.hlsl).
    float2 vel = float2(-4.0, -4.0);
    if (wpnLedColor.w > 0.5 && input.prevClip.w > 1e-4)
    {
        const float2 prevUv = input.prevClip.xy / input.prevClip.w * float2(0.5, -0.5) + 0.5;
        if (all(prevUv >= 0.0) && all(prevUv <= 1.0))
        {
            const float2 currUv = input.position.xy / max(wpnScreen.xy, float2(1.0, 1.0));
            vel = clamp(prevUv - currUv, float2(-2.0, -2.0), float2(2.0, 2.0));
        }
    }

    Output o;
    o.radiance = float4(direct + ambient + emission, length(input.pos) / 1000.0);
    o.sunPart  = float4(direct, 0.0);
    o.velocity = vel;
    return o;
}
