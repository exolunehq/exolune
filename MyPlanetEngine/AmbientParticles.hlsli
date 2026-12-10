// AmbientParticles.hlsli - stateless planet-anchored soft-depth aeolian micro-phenomena & woodland micro-life:
//   1) Pass A (0..6143): Sparse, gust-driven 3D turbulent eddy clusters (1,536 emitters x 4 overlapping billowing soft
//      puffs). Puffs lift OFF the ground or detach off real dune/ridge crests into 3D air, decelerate, swirl, expand,
//      and dissolve smoothly with pure Gaussian-feathered fBm + soft-depth fade (never flat cards sliding on ground!).
//   2) Pass B (6456..14647): 8,192 dense near-field saltation sand grains, swirling diamond-dust snow crystals, dry
//      soil motes & coastal spray on an anisotropic ground-straddling 3D grid, tightly gated by aperiodic 3D gusts.
//   3) Pass C (14648..16375): Preserved Komorebi sunlit woodland pollen motes & drifting forest leaves (4 m cells).
// Rendered into mComposite with exact reversed-Z depth test + linear soft-particle depth fade from sceneDepthTex (t53).
#ifndef AMBIENT_PARTICLES_HLSLI
#define AMBIENT_PARTICLES_HLSLI

#include "Planet.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "Climate.hlsli"
#include "BiomePalette.hlsli"
#include "WindGust.hlsli"
#include "FoliageShadow.hlsli"

StructuredBuffer<FaceVertex> ambientMesh : register(t0);
Texture2D<float> sceneDepthTex : register(t53);

cbuffer AmbientWeather : register(b1)
{
    float4 ambientWeather; // x: liquid rain [0..1], y: falling snow [0..1], z: camera clearance (m), w: cloudSunT [0..1]
};

uint ParticleHash(uint x)
{
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

float4 ParticleHash4(uint3 p)
{
    uint h0 = ParticleHash(p.x * 0x9e3779b1u ^ ParticleHash(p.y * 0x85ebca77u ^ ParticleHash(p.z * 0xc2b2ae3du)));
    uint h1 = ParticleHash(h0 ^ 0x27d4eb2fu);
    uint h2 = ParticleHash(h1 ^ 0x165667b1u);
    uint h3 = ParticleHash(h2 ^ 0x94d049bbu);
    return float4(h0 & 0xffffu, h1 & 0xffffu, h2 & 0xffffu, h3 & 0xffffu) * (1.0 / 65535.0);
}

// Exact integer-grid 2D & 3D value noise (zero float-frac FMA seam discontinuities, zero periodic tiling).
float Hash2i(int2 c, uint seed)
{
    const uint hx = (uint)(c.x + 0x40000000);
    const uint hy = (uint)(c.y + 0x40000000);
    const uint h = ParticleHash(hx * 0x9e3779b1u ^ ParticleHash(hy * 0x85ebca77u ^ seed));
    return (float)(h & 0xffffu) * (1.0 / 65535.0);
}

float ValueNoise2i(float2 p, uint seed)
{
    const float2 fl = floor(p);
    const int2 i = (int2)fl;
    const float2 f = p - fl;
    const float2 u = f * f * (3.0 - 2.0 * f);
    const float a = Hash2i(i, seed);
    const float b = Hash2i(i + int2(1, 0), seed);
    const float c = Hash2i(i + int2(0, 1), seed);
    const float d = Hash2i(i + int2(1, 1), seed);
    return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
}

float Hash3i(int3 c, uint seed)
{
    const uint hx = (uint)(c.x + 0x40000000);
    const uint hy = (uint)(c.y + 0x40000000);
    const uint hz = (uint)(c.z + 0x40000000);
    const uint h = ParticleHash(hx * 0x9e3779b1u ^ ParticleHash(hy * 0x85ebca77u ^ ParticleHash(hz * 0xc2b2ae3du ^ seed)));
    return (float)(h & 0xffffu) * (1.0 / 65535.0);
}

float ValueNoise3iFromCell(int3 i, float3 f, uint seed)
{
    const float3 u = f * f * (3.0 - 2.0 * f);
    const float n000 = Hash3i(i + int3(0, 0, 0), seed);
    const float n100 = Hash3i(i + int3(1, 0, 0), seed);
    const float n010 = Hash3i(i + int3(0, 1, 0), seed);
    const float n110 = Hash3i(i + int3(1, 1, 0), seed);
    const float n001 = Hash3i(i + int3(0, 0, 1), seed);
    const float n101 = Hash3i(i + int3(1, 0, 1), seed);
    const float n011 = Hash3i(i + int3(0, 1, 1), seed);
    const float n111 = Hash3i(i + int3(1, 1, 1), seed);
    return lerp(lerp(lerp(n000, n100, u.x), lerp(n010, n110, u.x), u.y),
                lerp(lerp(n001, n101, u.x), lerp(n011, n111, u.x), u.y), u.z);
}

// 3-octave domain-warped rotated turbulent fBm for wispy, organic billowing puffs (zero linear stripes).
float TurbulentWispFbm(float2 p, uint seed)
{
    const float2x2 rot = float2x2(0.80, -0.60, 0.60, 0.80);
    const float w0 = ValueNoise2i(p * 0.90, seed ^ 0x13579bdfu);
    const float w1 = ValueNoise2i(p * 0.90 + float2(3.7, -2.1), seed ^ 0x2468ace1u);
    float2 q = p + float2(w0 - 0.5, w1 - 0.5) * 1.25;
    float sum = 0.54 * ValueNoise2i(q, seed);
    q = mul(rot, q) * 2.05 + float2(1.7, 3.1);
    sum += 0.30 * ValueNoise2i(q, seed ^ 0x517cc1b7u);
    q = mul(rot, q) * 2.10 + float2(-2.3, 1.9);
    sum += 0.16 * ValueNoise2i(q, seed ^ 0x9e3779b1u);
    return sum;
}

// Aperiodic, anchor-invariant 3D travelling gust-episode mask [0..1]:
// In moderate wind (4.5..6.5 m/s), ~75% of space and time remains completely quiet and clean; irregular
// 64..128 m gust pockets sweep across patches for a few seconds and fade back out. Stronger wind (> 8 m/s)
// widens gust frequency naturally. Coupled gently to WindGust(t) so foreground bursts swell with gust audio.
float EvaluateAeolianGust(float3 relP, float3 dirP, float windSpeed, float t)
{
    const float gustSpeed = clamp(windSpeed * 1.15, 2.5, 11.5);
    const float3 qAdv = (detailOrigin.xyz + relP) - dirP * (gustSpeed * t);
    const float3 scaled64 = qAdv * (1.0 / 64.0);
    const float3 fl64 = floor(scaled64);
    const int3 c64 = (int3)fl64 + detailAnchor.xyz;
    const float3 f64 = scaled64 - fl64;
    const int3 c128 = c64 >> 1;
    const float3 f128 = 0.5 * ((float3)(c64 & 1) + f64);
    const float n128 = ValueNoise3iFromCell(c128, f128, 0x2468ace1u);
    const float n64  = ValueNoise3iFromCell(c64,  f64,  0x9e3779b1u);
    const float clockBias = 0.07 * (WindGust(t) - 0.94);
    // 2-octave 3D trilinear value noise has mean 0.50, std ~0.113: calibrate thresholds to its real quantiles
    // and to Exolune's planetary wind distribution (p80 = 4.3 m/s, p95 = 5.5 m/s, p99 = 6.1 m/s).
    const float raw = saturate(0.60 * n128 + 0.40 * n64 + clockBias);
    const float gale = smoothstep(4.2, 7.2, windSpeed);
    const float lo = lerp(0.58, 0.46, gale);
    const float hi = lerp(0.71, 0.62, gale);
    return smoothstep(lo, hi, raw);
}

struct GroundSample
{
    float3 pos;
    float3 normal;
    float  elevation;
    float  waterCov;
    float  volcanic;
    float  barMobility;
    float  shadowHeight;
    float  skyVis;
};

bool SampleParticleGround(float3 facePos, float3 upFace, out GroundSample g)
{
    g = (GroundSample)0;
    const float R = faceParams.y;
    const float3 c = facePos + float3(camPlane.xy, R + faceParams.z);
    if (c.z <= 1.0)
        return false;
    const float2 xy = R * c.xy / c.z;
    uint4 ids;
    float2 f;
    if (!MeshCell(xy, ids, f))
        return false;
    const FaceVertex va = ambientMesh[ids.x], vb = ambientMesh[ids.y], vc = ambientMesh[ids.z], vd = ambientMesh[ids.w];
    if (isnan(va.pos.x) || isnan(vb.pos.x) || isnan(vc.pos.x) || isnan(vd.pos.x))
        return false;
    g.pos = lerp(lerp(va.pos, vb.pos, f.x), lerp(vc.pos, vd.pos, f.x), f.y);
    g.elevation = Bilinear(float4(va.elevation, vb.elevation, vc.elevation, vd.elevation), f);
    g.waterCov = Bilinear(float4(va.waterCoverage, vb.waterCoverage, vc.waterCoverage, vd.waterCoverage), f);
    g.volcanic = Bilinear(float4(va.volcanic, vb.volcanic, vc.volcanic, vd.volcanic), f);
    g.barMobility = Bilinear(float4(va.barMobility, vb.barMobility, vc.barMobility, vd.barMobility), f);
    g.shadowHeight = Bilinear(float4(va.shadow, vb.shadow, vc.shadow, vd.shadow), f);
    g.skyVis = Bilinear(float4(va.skyVis, vb.skyVis, vc.skyVis, vd.skyVis), f);
    float3 n = cross(vb.pos - va.pos, vc.pos - va.pos);
    const float n2 = dot(n, n);
    if (n2 > 1e-8)
    {
        n *= rsqrt(n2);
        g.normal = dot(n, upFace) < 0.0 ? -n : n;
    }
    else
    {
        g.normal = upFace;
    }
    return true;
}

float3 SampleBiomeAlbedo(float temperatureC, float humidity)
{
    const float h = saturate(humidity) * (BIOME_H_BINS - 1);
    const int h0 = min((int)h, BIOME_H_BINS - 2);
    const float t = saturate((temperatureC - BIOME_T_MIN) / (BIOME_T_MAX - BIOME_T_MIN)) * (BIOME_T_BINS - 1);
    const int t0 = min((int)t, BIOME_T_BINS - 2);
    const float3 low = lerp(BIOME_PALETTE[t0 * BIOME_H_BINS + h0].rgb,
                            BIOME_PALETTE[t0 * BIOME_H_BINS + h0 + 1].rgb, h - h0);
    const float3 high = lerp(BIOME_PALETTE[(t0 + 1) * BIOME_H_BINS + h0].rgb,
                             BIOME_PALETTE[(t0 + 1) * BIOME_H_BINS + h0 + 1].rgb, h - h0);
    return lerp(low, high, t - t0);
}

struct SurfaceTransport
{
    uint   kind;        // 0: none, 1: snow spindrift, 2: desert/beach sand, 3: dry soil/steppe/ash dust, 4: sea spray
    float  strength;    // [0..1] emission & opacity weight driven by material + wind + gust + ridge exposure
    float  localSpeed;  // effective local wind speed (m/s)
    float  ridgeFactor; // topographic speed-up factor [0.78..1.42]
    float  maxHeight;   // characteristic turbulent lift height above ground (m)
    float3 albedo;      // linear single-scattering reflectance inherited from the actual ground
};

SurfaceTransport ClassifySurfaceTransport(GroundSample g, float3 upFace, float3 planetUp,
                                          float4 clim0, float4 clim1, float regGroundKm,
                                          float gustEpisode, float windSpeed)
{
    SurfaceTransport st = (SurfaceTransport)0;
    const float humidity = ClimateHumidity(clim0.x);
    const float tempGroundC = clim0.y - 5.0 * max(g.elevation, 0.0) / 1000.0;
    const float hemisphere = clamp(planetUp.y / 0.07, -1.0, 1.0);
    const float seasonal = planetSeason.z > 0.0 ? clim0.z * hemisphere * planetSeason.x : 0.0;
    const float airTempC = clim0.y + seasonal - 6.5 * max(g.elevation, 0.0) / 1000.0;
    const float continentality = clim1.z;
    const float upDot = max(dot(g.normal, upFace), 0.05);
    const float slope = sqrt(max(1.0 - upDot * upDot, 0.0)) / upDot;

    const float ridgeFactor = WindRidgeExposure(g.elevation, regGroundKm * 1000.0);
    const float gustSurge = lerp(0.76, 1.52, gustEpisode);
    const float localSpeed = windSpeed * ridgeFactor * gustSurge;
    st.localSpeed = localSpeed;
    st.ridgeFactor = ridgeFactor;
    if (localSpeed < 2.6)
        return st;

    const float precipSuppress = (1.0 - smoothstep(0.04, 0.28, ambientWeather.x))
                               * (1.0 - smoothstep(0.06, 0.30, ambientWeather.y));
    const float dryLand = (1.0 - smoothstep(0.04, 0.24, g.waterCov)) * smoothstep(0.30, 1.20, g.elevation) * precipSuppress;

    // Snow cover + cold dry air -> blowing/drifting snow even under clear blue sky.
    const float snowCover = (1.0 - smoothstep(-3.0, -1.0, tempGroundC)) * (1.0 - smoothstep(0.95, 1.65, slope))
                          * (1.0 - smoothstep(0.05, 0.25, g.waterCov));
    const float coldDrySnow = smoothstep(2.0, -3.0, airTempC);
    const float snowLoose = max(snowCover * coldDrySnow, ambientWeather.y * 0.70 * smoothstep(0.30, 1.0, g.elevation));
    const float snowWeight = snowLoose * smoothstep(3.0, 6.2, localSpeed);

    // Sand: deserts, dry coastal beaches (strictly where grass does not cover the ground), and mobile river bars.
    const float grassCover = smoothstep(0.20, 0.45, humidity) * smoothstep(-2.0, 6.0, tempGroundC);
    const float desertSand = (1.0 - smoothstep(0.08, 0.30, humidity)) * smoothstep(-0.5, 4.0, tempGroundC);
    const float beachDry = smoothstep(1.20, 2.20, g.elevation) * (1.0 - smoothstep(3.2, 5.5, g.elevation))
                         * (1.0 - smoothstep(0.22, 0.48, continentality)) * (1.0 - smoothstep(0.32, 0.62, slope))
                         * (1.0 - 0.85 * grassCover);
    const float barDry = smoothstep(0.22, 0.65, g.barMobility);
    const float sandCover = dryLand * (1.0 - snowCover) * (1.0 - smoothstep(0.52, 0.88, slope))
                          * max(desertSand, max(beachDry * 0.85, barDry * 0.75));
    const float sandWeight = sandCover * smoothstep(2.9, 6.0, localSpeed);

    // Bare dry soil, semi-arid steppe, dry-season savanna soil, and fresh volcanic ash/scoria.
    const float seasonDry = planetSeason.w > 0.0
        ? smoothstep(0.15, 0.75, -hemisphere * planetSeason.y) * smoothstep(0.18, 0.52, humidity) * 0.38
        : 0.0;
    const float bareEarth = saturate(1.0 - grassCover * (0.86 - seasonDry) - desertSand * 0.65)
                          * (1.0 - smoothstep(0.28, 0.64, humidity));
    const float volcanicAsh = smoothstep(0.18, 0.62, g.volcanic);
    const float soilCover = dryLand * (1.0 - snowCover) * (1.0 - smoothstep(0.55, 0.95, slope))
                          * max(bareEarth, volcanicAsh * 0.88);
    const float soilWeight = soilCover * smoothstep(3.2, 6.4, localSpeed) * 0.88;

    // Coastal sea spray & surf mist along the actual breaking surf zone (-0.8..3.2 m above sea level).
    const float sprayCover = smoothstep(3.4, 0.25, g.elevation) * smoothstep(-1.0, 0.05, g.elevation)
                           * (1.0 - smoothstep(0.22, 0.50, continentality)) * smoothstep(-2.0, 1.5, tempGroundC);
    const float sprayWeight = sprayCover * smoothstep(2.8, 6.2, localSpeed) * 0.96;

    const float bestW = max(max(snowWeight, sandWeight), max(soilWeight, sprayWeight));
    if (bestW < 0.035)
        return st;

    const float3 biomeRgb = SampleBiomeAlbedo(tempGroundC, humidity);
    const float3 biomeHue = biomeRgb / max(max(biomeRgb.r, max(biomeRgb.g, biomeRgb.b)), 0.08);
    const float ridgeLift = smoothstep(1.05, 1.38, ridgeFactor);
    if (snowWeight >= sandWeight && snowWeight >= soilWeight && snowWeight >= sprayWeight)
    {
        st.kind = 1u;
        st.strength = saturate(snowWeight);
        st.maxHeight = lerp(1.30, 3.20, ridgeLift * 0.60 + saturate((localSpeed - 3.8) / 7.5) * 0.40);
        st.albedo = float3(0.95, 0.97, 1.00);
    }
    else if (sandWeight >= soilWeight && sandWeight >= sprayWeight)
    {
        st.kind = 2u;
        st.strength = saturate(sandWeight);
        st.maxHeight = lerp(0.95, 2.15, saturate((localSpeed - 3.2) / 7.0));
        st.albedo = lerp(biomeHue * 0.88, float3(0.94, 0.81, 0.58), 0.50);
    }
    else if (soilWeight >= sprayWeight)
    {
        st.kind = 3u;
        st.strength = saturate(soilWeight);
        st.maxHeight = lerp(1.50, 3.20, saturate((localSpeed - 3.4) / 7.2));
        const float3 earthDust = lerp(biomeHue * 0.76, float3(0.78, 0.67, 0.53), 0.44);
        st.albedo = lerp(earthDust, float3(0.28, 0.26, 0.25), volcanicAsh * 0.78);
    }
    else
    {
        st.kind = 4u;
        st.strength = saturate(sprayWeight);
        st.maxHeight = lerp(1.30, 3.10, saturate((localSpeed - 3.2) / 7.5));
        st.albedo = float3(0.88, 0.93, 0.98);
    }
    return st;
}

struct ParticleVOut
{
    float4 position : SV_POSITION;
    float2 quadUv   : TEXCOORD0;
    float4 color    : TEXCOORD1;
    nointerpolation float4 meta    : TEXCOORD2; // x: mode (0 dot, 1 leaf, 2 soft puff, 3 micro-grain), y: seed, z: flowPhase, w: softDepthM
    nointerpolation float2 ageInfo : TEXCOORD3; // x: age [0..1], y: kind
};

ParticleVOut VSMain(uint vertexId : SV_VertexID, uint instanceId : SV_InstanceID)
{
    ParticleVOut o = (ParticleVOut)0;
    o.position = float4(0.0, 0.0, 0.0, 0.0);
    if (erosionMode.w != 0u || taa.y > 0.5 || instanceId >= 16376u)
        return o;

    static const float2 corners[6] = {
        float2(-1.0, -1.0), float2( 1.0, -1.0), float2( 1.0,  1.0),
        float2(-1.0, -1.0), float2( 1.0,  1.0), float2(-1.0,  1.0)
    };
    const float2 q = corners[vertexId % 6u];
    const float t = foliageWind.w;
    const float3 camP = detailOrigin.xyz;
    const float3 windP = foliageWind.x * faceX.xyz + foliageWind.y * faceY.xyz + foliageWind.z * faceZ.xyz;
    const float windSpeed = length(foliageWind.xyz);
    const float cloudSunT = saturate(ambientWeather.w);
    const float precipMax = max(ambientWeather.x, ambientWeather.y);
    const float overcast = saturate(max(1.0 - cloudSunT, precipMax));
    const float cloudDirect = cloudSunT * (1.0 - 0.78 * precipMax);
    const float stormSnow = smoothstep(0.05, 0.35, ambientWeather.y);
    const float clearanceFade = 1.0 - smoothstep(90.0, 180.0, ambientWeather.z);
    if (clearanceFade <= 0.004)
        return o;

    // -----------------------------------------------------------------------------------------
    // PASS A (0..6399): Sparse 3D billowing turbulent eddy clusters (1,600 emitters x 4 soft puffs).
    //   - Tier 0 (0..4095):    1,024 emitters (16x16x4 tangent-centered 16 m cells, 6..96 m) -> sporadic
    //                          peak-gust rising puffs & local dune-lip detachments.
    //   - Tier 1 (4096..6399):   576 emitters (12x12x4 tangent-centered 32 m cells, 32..210 m) -> exclusively
    //                          dramatic dune-lip & alpine ridge-crest snow/sand banners!
    // Puffs detach into 3D air, decelerate, lift upward, curl, expand ~2.4x, and dissolve cleanly.
    // -----------------------------------------------------------------------------------------
    if (instanceId < 6456u)
    {
        if (instanceId >= 6400u || windSpeed < 2.8)
            return o;

        const uint emitterId = instanceId >> 2u; // 0..1599
        const uint puffIdx   = instanceId & 3u;  // 0..3
        const bool isCrestTier = (emitterId >= 1024u);
        const float cellSize = isCrestTier ? 32.0 : 16.0;
        const int anchorMul = isCrestTier ? 2 : 4; // 64 / cellSize
        int ou, ov, ow;
        if (isCrestTier)
        {
            const uint relEm = emitterId - 1024u; // 0..575 (12 x 12 x 4)
            ou = int(relEm % 12u) - 6;
            ov = int((relEm / 12u) % 12u) - 6;
            ow = int(relEm / 144u) - 2;
        }
        else
        {
            ou = int(emitterId & 15u) - 8;
            ov = int((emitterId >> 4u) & 15u) - 8;
            ow = int(emitterId >> 8u) - 2;
        }

        // Center the 4 vertical integer cells along the local planet tangent plane (dot(delta, faceZ) = 0)
        // so horizontal offsets never drift into sky/underground at tilted mid-latitudes!
        const float3 fz = faceZ.xyz;
        const float3 absUp = abs(fz);
        const int3 baseCell = (int3)floor(camP / cellSize);
        int3 cell;
        float domUp;
        if (absUp.x >= absUp.y && absUp.x >= absUp.z)
        {
            const int cy = baseCell.y + ou;
            const int cz = baseCell.z + ov;
            const float dy = ((float)cy + 0.5) * cellSize - camP.y;
            const float dz = ((float)cz + 0.5) * cellSize - camP.z;
            const float dxTan = -(dy * fz.y + dz * fz.z) / (fz.x >= 0.0 ? max(fz.x, 0.25) : min(fz.x, -0.25));
            const int cx = (int)floor((camP.x + dxTan) / cellSize) + ow;
            cell = int3(cx, cy, cz);
            domUp = absUp.x;
        }
        else if (absUp.y >= absUp.z)
        {
            const int cx = baseCell.x + ou;
            const int cz = baseCell.z + ov;
            const float dx = ((float)cx + 0.5) * cellSize - camP.x;
            const float dz = ((float)cz + 0.5) * cellSize - camP.z;
            const float dyTan = -(dx * fz.x + dz * fz.z) / (fz.y >= 0.0 ? max(fz.y, 0.25) : min(fz.y, -0.25));
            const int cy = (int)floor((camP.y + dyTan) / cellSize) + ow;
            cell = int3(cx, cy, cz);
            domUp = absUp.y;
        }
        else
        {
            const int cx = baseCell.x + ou;
            const int cy = baseCell.y + ov;
            const float dx = ((float)cx + 0.5) * cellSize - camP.x;
            const float dy = ((float)cy + 0.5) * cellSize - camP.y;
            const float dzTan = -(dx * fz.x + dy * fz.y) / (fz.z >= 0.0 ? max(fz.z, 0.25) : min(fz.z, -0.25));
            const int cz = (int)floor((camP.z + dzTan) / cellSize) + ow;
            cell = int3(cx, cy, cz);
            domUp = absUp.z;
        }
        const int3 worldKey = cell + detailAnchor.xyz * anchorMul;
        const uint tierSalt = isCrestTier ? 0x4f1bbcdcu : 0x13579bdfu;
        const float4 eRnd = ParticleHash4(uint3((uint)worldKey.x ^ tierSalt, (uint)worldKey.y, (uint)worldKey.z));

        const float3 spawnP = ((float3)cell + eRnd.xyz) * cellSize - camP;
        const float3 spawnFace = float3(dot(spawnP, faceX.xyz), dot(spawnP, faceY.xyz), dot(spawnP, faceZ.xyz));
        const float3 spawnUp = normalize(spawnFace + float3(camPlane.xy, faceParams.y + faceParams.z));
        GroundSample spawnG;
        if (!SampleParticleGround(spawnFace, spawnUp, spawnG))
            return o;

        // Exact single-layer vertical band so each horizontal cell spawns at most one ground emitter.
        const float vStep = cellSize * max(domUp, 0.55);
        const float spawnAbove = dot(spawnFace - spawnG.pos, spawnUp);
        if (spawnAbove < -0.35 * vStep || spawnAbove >= 0.65 * vStep)
            return o;

        // Compute horizontal wind direction at emitter.
        float3 wDir = foliageWind.xyz - spawnUp * dot(spawnUp, foliageWind.xyz);
        const float wd2 = dot(wDir, wDir);
        if (wd2 <= 1e-8)
            return o;
        wDir *= rsqrt(wd2);
        const float3 wCross = normalize(cross(spawnUp, wDir));
        const float3 dirP = wDir.x * faceX.xyz + wDir.y * faceY.xyz + wDir.z * faceZ.xyz;

        // Aperiodic 3D gust episode at emitter (mostly calm in moderate wind!).
        const float gustEpisode = EvaluateAeolianGust(spawnP, dirP, windSpeed, t);

        // Probe downwind ground to detect true topographic dune lips & alpine ridge crests.
        const float probeDist = isCrestTier ? 20.0 : 10.0;
        const float3 aheadP = spawnP + dirP * probeDist;
        const float3 aheadFace = float3(dot(aheadP, faceX.xyz), dot(aheadP, faceY.xyz), dot(aheadP, faceZ.xyz));
        const float3 aheadUp = normalize(aheadFace + float3(camPlane.xy, faceParams.y + faceParams.z));
        GroundSample aheadG;
        float crestDrop = 0.0;
        if (SampleParticleGround(aheadFace, aheadUp, aheadG))
            crestDrop = max(spawnG.elevation - aheadG.elevation, 0.0);

        const float3 spawnPlanetUp = normalize(spawnUp.x * faceX.xyz + spawnUp.y * faceY.xyz + spawnUp.z * faceZ.xyz);
        const float4 clim0 = ClimateAt(linearClamp, spawnPlanetUp, 4000.0, 0);
        const float4 clim1 = ClimateAt(linearClamp, spawnPlanetUp, 4000.0, 1);
        const float regGround = RegionalGround(spawnPlanetUp);
        const SurfaceTransport st = ClassifySurfaceTransport(spawnG, spawnUp, spawnPlanetUp, clim0, clim1, regGround, gustEpisode, windSpeed);
        if (st.kind == 0u || st.strength <= 0.04)
            return o;

        const float crestSignal = saturate(smoothstep(0.32, 2.2, crestDrop)
                                         + smoothstep(1.10, 1.38, st.ridgeFactor) * 0.70);

        // Strict non-systematic gating (single clean threshold, never double-thresholded):
        //  - Tier 1 (distant 24..210 m): EXCLUSIVELY true sharp ridge/dune crests during gusts.
        //  - Tier 0 (near 6..96 m): sparse stochastic bursts ONLY inside active gust pockets or at dune lips.
        // Under active bad-weather snowfall, suppress clear-sky isolated sunny crest banners and shift into
        // low, wide, storm-lit blizzard squall veils instead.
        const float snowStormMode = (st.kind == 1u) ? stormSnow : 0.0;
        float emitterGate;
        float keepProb;
        if (isCrestTier)
        {
            emitterGate = crestSignal * saturate(gustEpisode + 0.58 * crestSignal) * (1.0 - 0.90 * snowStormMode);
            keepProb = lerp(0.28, 0.76, crestSignal);
        }
        else
        {
            const float crestBurst = crestSignal * saturate(gustEpisode + 0.52 * crestSignal) * (1.0 - 0.80 * snowStormMode);
            const float stormSquall = snowStormMode * gustEpisode * smoothstep(3.2, 6.2, st.localSpeed);
            emitterGate = max(max(gustEpisode * 0.92 * (1.0 - 0.55 * snowStormMode), crestBurst), stormSquall * 0.85);
            keepProb = max(max(0.30 * gustEpisode, 0.68 * crestSignal * (1.0 - 0.70 * snowStormMode)), 0.28 * stormSquall);
        }
        if (emitterGate <= 0.04 || eRnd.w > keepProb)
            return o;

        // Per-puff unique hash inside the 4-puff billowing cluster.
        const float4 pRnd = ParticleHash4(uint3((uint)worldKey.x ^ (puffIdx * 0x517cc1b7u + 0x9e3779b1u),
                                                (uint)worldKey.y ^ (puffIdx * 0x85ebca77u),
                                                (uint)worldKey.z ^ tierSalt));
        const float life = isCrestTier ? lerp(3.4, 5.2, eRnd.y) : lerp(2.2, 3.6, eRnd.y);
        const float age = frac(t / life + eRnd.z + float(puffIdx) * 0.15 + (pRnd.w - 0.5) * 0.05);
        // Quick organic bloom at lift-off, sustained billowing rise, then silky dissipation tail into thin air.
        const float lifeFade = smoothstep(0.0, 0.15, age) * pow(1.0 - age, 1.35);
        if (lifeFade <= 0.01)
            return o;

        // True 3D turbulent detachment (NOT glued flat to the ground!):
        // Starts at spawnG.pos, accelerates off the lip/gust, decelerates exponentially into turbulent air,
        // lifts upward and curls laterally, only clamped above uphill slopes so it never clips underground.
        const float travelSpeed = clamp(st.localSpeed * lerp(0.72, 1.15, pRnd.x), 2.2, 11.5);
        const float decel = (1.0 - exp(-2.3 * age)) * (1.0 / 2.3);
        const float downwindDist = travelSpeed * life * decel * (isCrestTier ? 1.15 : 0.90);
        const float baseLift = st.maxHeight * pow(age, 0.72) * lerp(0.65, 1.35, pRnd.y);
        // Crest plumes stream cleanly off the lip with gentle turbulent loft; flat gusts billow upward and disperse.
        // In active snowstorms, keep blizzard squall veils lower and broader near the snowpack.
        const float lift = (lerp(baseLift, baseLift * 0.45 + 0.55 * sin(age * 4.2 + pRnd.z * 6.2831853), crestSignal * 0.72)
                          + 0.22) * lerp(1.0, 0.48, snowStormMode);
        const float lateral = (pRnd.z - 0.5) * (0.95 + 2.4 * age) * (isCrestTier ? 1.8 : 1.0)
                            + sin(age * 3.8 + pRnd.x * 6.2831853) * (0.35 + 0.95 * age);

        // Mild aerodynamic slope launch clamped strictly so steep slopes never fire straight up.
        float3 slopeDir = wDir - spawnG.normal * dot(wDir, spawnG.normal);
        const float ss2 = dot(slopeDir, slopeDir);
        slopeDir = ss2 > 1e-6 ? slopeDir * rsqrt(ss2) : wDir;
        const float launchPitch = clamp(dot(slopeDir, spawnUp), -0.06, lerp(0.10, 0.02, crestSignal));
        const float3 launchDir = normalize(wDir + spawnUp * launchPitch);

        float3 centre = spawnG.pos + launchDir * downwindDist + wCross * lateral + spawnUp * lift;
        const float3 upFace = normalize(centre + float3(camPlane.xy, faceParams.y + faceParams.z));

        // Expand ~2.4x as the turbulent eddy mixes into air and dissolves; snowstorm squalls are wider, softer veils.
        const float baseR = isCrestTier ? lerp(2.8, 5.4, pRnd.x) : lerp(1.15, 2.30, pRnd.x);
        const float radius = baseR * lerp(0.56, 1.88, pow(age, 0.68)) * (st.kind == 3u ? 1.18 : 1.0)
                           * lerp(1.0, 1.85, snowStormMode);
        const float aspect = lerp(1.18, 1.68, pRnd.y) * lerp(1.0, 1.25, snowStormMode);

        // Prevent clipping below rising terrain without ever pulling airborne puffs back down onto lee slopes.
        GroundSample curG;
        float curElev = spawnG.elevation + lift;
        float curShadow = spawnG.shadowHeight;
        float curSkyVis = spawnG.skyVis;
        float3 curNormal = spawnG.normal;
        if (SampleParticleGround(centre, upFace, curG))
        {
            const float aboveCur = dot(centre - curG.pos, upFace);
            const float minAbove = 0.22 * radius;
            if (aboveCur < minAbove)
                centre += upFace * (minAbove - aboveCur);
            curElev = curG.elevation + max(aboveCur, minAbove);
            curShadow = curG.shadowHeight;
            curSkyVis = curG.skyVis;
            curNormal = curG.normal;
        }

        const float camDist = length(centre);
        const float z = dot(centre, camForward.xyz);
        if (z < 1.2)
            return o;
        const float distFade = isCrestTier
            ? smoothstep(24.0, 48.0, camDist) * (1.0 - smoothstep(160.0, 220.0, camDist))
            : smoothstep(5.5, 13.0, camDist) * (1.0 - smoothstep(65.0, 96.0, camDist));
        if (distFade <= 0.01)
            return o;

        float shipFade = 1.0;
        if (shipSphere.w > 0.0)
            shipFade = smoothstep(shipSphere.w + 0.8, shipSphere.w + 4.0, length(centre - shipSphere.xyz));

        // Camera-facing soft billowing billboard with continuous organic turbulent rotation (zero parallel lines!).
        const float3 viewDir = centre / max(camDist, 1e-4);
        float3 bbRight = cross(viewDir, upFace);
        const float br2 = dot(bbRight, bbRight);
        bbRight = br2 > 1e-4 ? bbRight * rsqrt(br2) : camRight.xyz;
        const float3 bbUp = normalize(cross(bbRight, viewDir));
        const float roll = pRnd.z * 6.2831853 + (pRnd.w - 0.5) * 1.45 * age;
        float sR, cR;
        sincos(roll, sR, cR);
        const float3 axisX = bbRight * cR + bbUp * sR;
        const float3 axisY = bbUp * cR - bbRight * sR;

        // Physical lighting matching CloudComposite's exact cloud shadow transmittance (cloudDirect) + overcast sky dim,
        // so snow/dust plumes NEVER glow like sunlit spotlights inside a dark overcast storm!
        const float3 sun = lightDir.xyz;
        const float muS = dot(upFace, sun);
        const float hKm = max(curElev, 0.0) / 1000.0;
        const float3 sunBeam = SUN_ILLUMINANCE * SunTransmittance(hKm, muS, regGround) * smoothstep(-0.02, 0.08, muS);
        const float3 skyIrr = SkyIrradiance(hKm, muS, regGround) * lerp(0.55, 1.0, curSkyVis);
        const float localSlopeSun = lerp(smoothstep(-0.14, 0.08, dot(curNormal, sun)), 1.0, smoothstep(0.9, 3.2, lift));
        const float rawTerrainSun = smoothstep(-8.0, -0.5, curElev - curShadow) * localSlopeSun;
        const float terrainSunVis = st.kind == 1u ? max(rawTerrainSun, 0.36 * cloudDirect) : rawTerrainSun;
        const float2 fShadow = SampleFoliageShadow(centre, upFace, sun, true);
        const float sunVis = terrainSunVis * lerp(1.0, fShadow.x, fShadow.y) * cloudDirect;
        const float cosTheta = saturate(dot(viewDir, sun));
        const float fwdScatter = pow(cosTheta, 2.5) * 0.90 + pow(cosTheta, 7.0) * 0.80;
        const float skyMul = lerp(st.kind == 1u ? 1.15 : 1.00, 0.50, overcast);
        const float snowBoost = (st.kind == 1u ? 0.28 : 0.0) * cloudDirect;
        const float3 effAlbedo = lerp(st.albedo, st.albedo * float3(0.84, 0.88, 0.94), overcast * 0.70);
        const float3 lit = (effAlbedo / PI) * (sunBeam * sunVis * (0.90 + fwdScatter + snowBoost) + skyIrr * skyMul);

        // Soft per-puff alpha: Gaussian radial * wispy fBm averages ~0.40 and lifeFade ~0.65 -> ~15..22% per puff
        // in clear sunlight; much more diffused & low-contrast (blizzard squall veil) during bad-weather snowstorms.
        const float baseAlpha = (st.kind == 1u ? (isCrestTier ? 0.62 : 0.54)
                               : st.kind == 2u ? (isCrestTier ? 0.56 : 0.48)
                               : st.kind == 3u ? 0.44
                               : 0.34) * lerp(1.0, 0.38, snowStormMode);
        const float alpha = baseAlpha * st.strength * emitterGate * lifeFade * distFade * clearanceFade * shipFade;
        if (alpha <= 0.003)
            return o;

        const float3 worldPos = centre + axisX * (q.x * radius * aspect) + axisY * (q.y * radius);
        o.position = mul(float4(worldPos, 1.0), viewProj);
        o.quadUv = q;
        o.color = float4(lit, alpha);
        const float softThickness = clamp(radius * 0.55, 0.35, 1.60);
        o.meta = float4(2.0, pRnd.x, age * 1.35 + pRnd.y * 4.0, softThickness);
        o.ageInfo = float2(age, float(st.kind));
        return o;
    }

    // -----------------------------------------------------------------------------------------
    // PASS B (6456..14647): 8,192 dense near-field saltation grains, diamond-dust snow crystals,
    //   dry soil motes & coastal spray on an anisotropic ground-straddling 3D planet grid,
    //   tightly gated by aperiodic 3D gusts and curved 3D eddy turbulence (no linear rain rows!).
    // -----------------------------------------------------------------------------------------
    if (instanceId < 14648u)
    {
        if (windSpeed < 2.6 || ambientWeather.z > 36.0)
            return o;

        const uint grainIdx = instanceId - 6456u; // 0..8191
        const uint gLayer = grainIdx >> 12u;      // 0..1
        const uint gCellIdx = grainIdx & 4095u;   // 0..4095 (32 x 32 x 4)
        const int ou = int(gCellIdx & 31u) - 16;
        const int ov = int((gCellIdx >> 5u) & 31u) - 16;
        const int ow = int(gCellIdx >> 10u) - 2;
        const float3 fz = faceZ.xyz;
        const float3 absUp = abs(fz);
        float3 cellSizeVec;
        int3 anchorMulVec;
        int3 cell;
        float domUp;
        if (absUp.x >= absUp.y && absUp.x >= absUp.z)
        {
            cellSizeVec  = float3(4.0, 1.0, 1.0);
            anchorMulVec = int3(16, 64, 64);
            const int3 b = (int3)floor(camP / cellSizeVec);
            const int cy = b.y + ou;
            const int cz = b.z + ov;
            const float dy = ((float)cy + 0.5) - camP.y;
            const float dz = ((float)cz + 0.5) - camP.z;
            const float dxTan = -(dy * fz.y + dz * fz.z) / (fz.x >= 0.0 ? max(fz.x, 0.25) : min(fz.x, -0.25));
            const int cx = (int)floor((camP.x + dxTan) * 0.25) + ow;
            cell = int3(cx, cy, cz);
            domUp = absUp.x;
        }
        else if (absUp.y >= absUp.z)
        {
            cellSizeVec  = float3(1.0, 4.0, 1.0);
            anchorMulVec = int3(64, 16, 64);
            const int3 b = (int3)floor(camP / cellSizeVec);
            const int cx = b.x + ou;
            const int cz = b.z + ov;
            const float dx = ((float)cx + 0.5) - camP.x;
            const float dz = ((float)cz + 0.5) - camP.z;
            const float dyTan = -(dx * fz.x + dz * fz.z) / (fz.y >= 0.0 ? max(fz.y, 0.25) : min(fz.y, -0.25));
            const int cy = (int)floor((camP.y + dyTan) * 0.25) + ow;
            cell = int3(cx, cy, cz);
            domUp = absUp.y;
        }
        else
        {
            cellSizeVec  = float3(1.0, 1.0, 4.0);
            anchorMulVec = int3(64, 64, 16);
            const int3 b = (int3)floor(camP / cellSizeVec);
            const int cx = b.x + ou;
            const int cy = b.y + ov;
            const float dx = ((float)cx + 0.5) - camP.x;
            const float dy = ((float)cy + 0.5) - camP.y;
            const float dzTan = -(dx * fz.x + dy * fz.y) / (fz.z >= 0.0 ? max(fz.z, 0.25) : min(fz.z, -0.25));
            const int cz = (int)floor((camP.z + dzTan) * 0.25) + ow;
            cell = int3(cx, cy, cz);
            domUp = absUp.z;
        }
        const int3 worldKey = cell + detailAnchor.xyz * anchorMulVec;
        const float4 rnd = ParticleHash4(uint3((uint)worldKey.x ^ (gLayer * 0x517cc1b7u + 0x9e3779b1u), (uint)worldKey.y, (uint)worldKey.z));

        // Swirling horizontal advection with organic micro-eddy curl.
        const float3 drift = windP * (0.68 * t)
                           + 0.34 * float3(sin(t * 2.7 + rnd.x * 6.2831853),
                                           cos(t * 2.3 + rnd.y * 6.2831853),
                                           sin(t * 2.9 + rnd.z * 6.2831853));
        const float3 localFrac = frac(rnd.xyz + drift / cellSizeVec);
        const float3 edgeDist = min(localFrac, 1.0 - localFrac);
        const float cellFade = smoothstep(0.0, 0.14, min(edgeDist.x, min(edgeDist.y, edgeDist.z)));
        if (cellFade <= 0.01)
            return o;

        const float3 rawP = ((float3)cell + localFrac) * cellSizeVec - camP;
        const float3 rawFace = float3(dot(rawP, faceX.xyz), dot(rawP, faceY.xyz), dot(rawP, faceZ.xyz));
        const float rawDist = length(rawFace);
        if (rawDist < 0.35 || rawDist > 16.0)
            return o;
        if (dot(rawFace, camForward.xyz) < 0.28)
            return o;

        const float3 upFace = normalize(rawFace + float3(camPlane.xy, faceParams.y + faceParams.z));
        GroundSample g;
        if (!SampleParticleGround(rawFace, upFace, g))
            return o;
        const float vStep = 4.0 * max(domUp, 0.55);
        const float cellAbove = dot(rawFace - g.pos, upFace);
        const float vLow = -0.25 * vStep;
        const float vHigh = 0.75 * vStep;
        if (cellAbove < vLow || cellAbove >= vHigh)
            return o;
        const float vBandFade = smoothstep(vLow, vLow + 0.14 * vStep, cellAbove)
                              * (1.0 - smoothstep(vHigh - 0.14 * vStep, vHigh, cellAbove));
        if (vBandFade <= 0.01)
            return o;

        float3 wDir = foliageWind.xyz - upFace * dot(upFace, foliageWind.xyz);
        const float wd2 = dot(wDir, wDir);
        if (wd2 <= 1e-8)
            return o;
        wDir *= rsqrt(wd2);
        const float3 wCross = normalize(cross(upFace, wDir));
        const float3 dirP = wDir.x * faceX.xyz + wDir.y * faceY.xyz + wDir.z * faceZ.xyz;

        // Gust-burst gating: mostly quiet between gusts in moderate wind, sudden lively burst when a gust hits!
        const float gustEpisode = EvaluateAeolianGust(rawP, dirP, windSpeed, t);
        const float3 planetUp = normalize(upFace.x * faceX.xyz + upFace.y * faceY.xyz + upFace.z * faceZ.xyz);
        const float4 clim0 = ClimateAt(linearClamp, planetUp, 4000.0, 0);
        const float4 clim1 = ClimateAt(linearClamp, planetUp, 4000.0, 1);
        const float regGround = RegionalGround(planetUp);
        const SurfaceTransport st = ClassifySurfaceTransport(g, upFace, planetUp, clim0, clim1, regGround, gustEpisode, windSpeed);
        if (st.kind == 0u || st.strength <= 0.04)
            return o;

        // Exposed snowy ridges & windy surf zones retain faint sparse mist/sparkle; flat deserts/steppes burst on gusts.
        const float snowRidgeFloor = (st.kind == 1u) ? smoothstep(1.06, 1.32, st.ridgeFactor) * 0.22
                                   : (st.kind == 4u) ? 0.26 : 0.0;
        const float gustBurst = max(smoothstep(0.06, 0.72, gustEpisode), snowRidgeFloor);
        if (gustBurst <= 0.02 || rnd.w > lerp(0.18, 1.0, gustBurst))
            return o;

        // Physically grounded airborne trajectories:
        //  - Sand: brief ballistic saltation hops (0.02..0.52 m off the sand, lofting slightly higher on peak gusts).
        //  - Snow: swirling 3D diamond-dust eddies (0.04..2.20 m).
        //  - Dry soil: subtle suspended micro-motes (0.06..2.20 m).
        //  - Sea spray: breezy fine droplets (0.08..2.30 m).
        float heightAboveGround;
        if (st.kind == 2u)
        {
            const float hopFreq = lerp(3.4, 6.4, rnd.w);
            const float hopArc = abs(sin(t * hopFreq + rnd.x * 18.0 + rnd.y * 9.0));
            const float hopPeak = lerp(0.05, 0.48, rnd.z * rnd.z) * lerp(0.65, 1.45, gustBurst);
            heightAboveGround = 0.02 + hopPeak * (1.0 - (1.0 - hopArc) * (1.0 - hopArc));
        }
        else if (st.kind == 1u)
        {
            const float hSpan = lerp(0.04, 2.15, rnd.z * rnd.z);
            heightAboveGround = max(0.04, hSpan + 0.24 * sin(t * 3.3 + rnd.x * 15.0));
        }
        else if (st.kind == 3u)
        {
            heightAboveGround = max(0.06, lerp(0.08, 2.20, rnd.z) + 0.18 * cos(t * 2.4 + rnd.y * 12.0));
        }
        else
        {
            heightAboveGround = max(0.08, lerp(0.10, 2.30, rnd.z));
        }

        const float3 pos = g.pos + upFace * heightAboveGround;
        const float camDist = length(pos);
        const float z = dot(pos, camForward.xyz);
        if (z < 0.35)
            return o;
        const float distFade = smoothstep(0.45, 1.35, camDist) * (1.0 - smoothstep(9.5, 15.5, camDist));
        if (distFade <= 0.01)
            return o;

        float shipFade = 1.0;
        if (shipSphere.w > 0.0)
            shipFade = smoothstep(shipSphere.w, shipSphere.w + 1.0, length(pos - shipSphere.xyz));

        const float snowStormMode = (st.kind == 1u) ? stormSnow : 0.0;
        const float3 viewDir = pos / max(camDist, 1e-4);
        const float3 sun = lightDir.xyz;
        const float muS = dot(upFace, sun);
        const float hKm = max(g.elevation + heightAboveGround, 0.0) / 1000.0;
        const float3 sunBeam = SUN_ILLUMINANCE * SunTransmittance(hKm, muS, regGround) * smoothstep(-0.02, 0.08, muS);
        const float3 skyIrr = SkyIrradiance(hKm, muS, regGround) * lerp(0.55, 1.0, g.skyVis);
        const float localSlopeSun = lerp(smoothstep(-0.14, 0.08, dot(g.normal, sun)), 1.0, smoothstep(0.8, 3.0, heightAboveGround));
        const float terrainSunVis = smoothstep(-8.0, -0.5, (g.elevation + heightAboveGround) - g.shadowHeight)
                                  * (st.kind == 1u ? max(localSlopeSun, 0.22 * cloudDirect) : localSlopeSun);
        const float2 fShadow = SampleFoliageShadow(pos, upFace, sun, true);
        const float sunVis = terrainSunVis * lerp(1.0, fShadow.x, fShadow.y) * cloudDirect;
        const float forwardScatter = pow(saturate(dot(viewDir, sun)), 4.0);

        // Crisp micro-grains in clear sun; morph smoothly into soft storm-lit wind-whipped snow flurries during blizzards.
        const float pixel = z * taa.w;
        const float physR = (st.kind == 1u ? lerp(0.0019, 0.0040, rnd.x) * lerp(1.0, 1.60, snowStormMode)
                           : st.kind == 2u ? lerp(0.0017, 0.0035, rnd.x)
                           : st.kind == 3u ? lerp(0.0016, 0.0032, rnd.x)
                           : lerp(0.0042, 0.0095, rnd.x));
        const float width = max(physR, 0.92 * pixel);

        float3 windSlope = wDir - g.normal * dot(wDir, g.normal);
        const float ws2 = dot(windSlope, windSlope);
        windSlope = ws2 > 1e-6 ? windSlope * rsqrt(ws2) : wDir;
        const float3 eddyVel = windSlope * (st.localSpeed * lerp(0.68, 1.25, rnd.w))
                             + wCross * (sin(t * 3.7 + rnd.x * 19.0) * st.localSpeed * 0.34)
                             + upFace * (cos(t * 4.5 + rnd.y * 17.0) * (st.kind == 2u ? 1.35 : 1.85));
        const float3 projected = eddyVel - viewDir * dot(viewDir, eddyVel);
        const float pLen = length(projected);
        const float3 along = pLen > 1e-4 ? projected / pLen : camRight.xyz;
        const float3 across = normalize(cross(along, viewDir) + 1e-7);
        const float streak = st.kind == 4u ? 0.0 : min(pLen * 0.0040, width * 3.0);
        const float span = width + streak;
        const float cov = pow(saturate(physR / width), 0.36) * pow(saturate(width / span), 0.25);

        // Crisp crystalline / quartz micro-glint ONLY in direct sun (vanishes under overcast storm clouds).
        const float glint = st.kind <= 2u
            ? pow(saturate(dot(viewDir, sun)), 4.0) * smoothstep(0.45, 0.99, sin(t * 11.0 + rnd.w * 53.0)) * cloudDirect
            : 0.0;
        const float skyMulB = lerp(1.10, 0.64, overcast);
        const float3 radiance = (st.albedo / PI) * (sunBeam * sunVis * (1.25 + 1.80 * forwardScatter + 3.5 * glint) + skyIrr * skyMulB);
        const float baseA = (st.kind == 1u ? 0.86 * lerp(1.0, 0.72, snowStormMode) : st.kind == 2u ? 0.82 : st.kind == 3u ? 0.44 : 0.30);
        const float alpha = baseA * st.strength * gustBurst * cov * cellFade * vBandFade * distFade * clearanceFade * shipFade;
        if (alpha <= 0.004)
            return o;

        const float3 worldPos = pos + along * (q.x * span) + across * (q.y * width);
        o.position = mul(float4(worldPos, 1.0), viewProj);
        o.quadUv = q;
        o.color = float4(radiance, alpha);
        o.meta = float4(3.0, rnd.x, 0.0, 0.0);
        o.ageInfo = float2(0.0, float(st.kind));
        return o;
    }

    // -----------------------------------------------------------------------------------------
    // PASS C (14648..16375): Woodland Komorebi sunlit pollen motes & drifting forest leaves (4 m cells).
    // -----------------------------------------------------------------------------------------
    const uint leafIdx = instanceId - 14648u; // 0..1727 (12^3)
    const float cellSize = 4.0;
    const int3 lOffset = int3(int(leafIdx % 12u) - 6, int((leafIdx / 12u) % 12u) - 6, int(leafIdx / 144u) - 6);
    const int3 baseCell = (int3)floor(camP / cellSize);
    const int3 cell = baseCell + lOffset;
    const int3 worldKey = cell + detailAnchor.xyz * 16; // 64 / 4
    const float4 rnd = ParticleHash4(uint3((uint)worldKey.x ^ 0x3c6ef372u, (uint)worldKey.y, (uint)worldKey.z));
    if (rnd.w > 0.38 || ambientWeather.x > 0.25)
        return o;

    const float3 drift = (windP * 0.42 + float3(0.0, -0.06, 0.0)) * t
                       + 0.30 * float3(sin(t * 1.1 + rnd.x * 6.2831853),
                                       cos(t * 0.8 + rnd.y * 6.2831853),
                                       sin(t * 0.9 + rnd.z * 6.2831853));
    const float3 localFrac = frac(rnd.xyz + drift / cellSize);
    const float3 edgeDist = min(localFrac, 1.0 - localFrac);
    const float cellFade = smoothstep(0.0, 0.16, min(edgeDist.x, min(edgeDist.y, edgeDist.z)));
    if (cellFade <= 0.01)
        return o;

    const float3 particleP = ((float3)cell + localFrac) * cellSize - camP;
    const float3 pos = float3(dot(particleP, faceX.xyz), dot(particleP, faceY.xyz), dot(particleP, faceZ.xyz));
    const float camDist = length(pos);
    const float z = dot(pos, camForward.xyz);
    if (z < 0.45)
        return o;
    const float distFade = smoothstep(0.85, 2.4, camDist) * (1.0 - smoothstep(15.0, 23.5, camDist));
    if (distFade <= 0.01)
        return o;

    const float3 upFace = normalize(pos + float3(camPlane.xy, faceParams.y + faceParams.z));
    const float3 sun = lightDir.xyz;
    const float muS = dot(upFace, sun);
    if (muS < -0.02)
        return o;
    GroundSample g;
    if (!SampleParticleGround(pos, upFace, g))
        return o;
    const float heightAboveGround = dot(pos - g.pos, upFace);
    if (heightAboveGround < 0.25 || heightAboveGround > 14.0 || g.elevation < 1.0)
        return o;

    const float3 planetUp = normalize(upFace.x * faceX.xyz + upFace.y * faceY.xyz + upFace.z * faceZ.xyz);
    const float4 clim0 = ClimateAt(linearClamp, planetUp, 4000.0, 0);
    const float humidity = ClimateHumidity(clim0.x);
    const float tempGroundC = clim0.y - 5.0 * max(g.elevation, 0.0) / 1000.0;
    if (humidity <= 0.20 || tempGroundC <= 0.5)
        return o;

    const float regGround = RegionalGround(planetUp);
    const float hKm = max(g.elevation + heightAboveGround, 0.0) / 1000.0;
    const float3 sunBeam = SUN_ILLUMINANCE * SunTransmittance(hKm, muS, regGround) * smoothstep(-0.02, 0.08, muS);
    const float3 skyIrr = SkyIrradiance(hKm, muS, regGround) * lerp(0.55, 1.0, g.skyVis);
    const float3 viewDir = pos / max(camDist, 1e-4);
    const float forwardScatter = pow(saturate(dot(viewDir, sun)), 4.0);
    const float terrainSunVis = smoothstep(-8.0, -0.5, (g.elevation + heightAboveGround) - g.shadowHeight);
    const float2 fShadow = SampleFoliageShadow(pos, upFace, sun, true);
    const float sunVis = terrainSunVis * lerp(1.0, fShadow.x, fShadow.y) * cloudDirect;

    float shipFade = 1.0;
    if (shipSphere.w > 0.0)
        shipFade = smoothstep(shipSphere.w, shipSphere.w + 1.2, length(pos - shipSphere.xyz));

    const float altFade = smoothstep(0.25, 1.0, heightAboveGround) * (1.0 - smoothstep(10.0, 14.0, heightAboveGround));
    const bool isLeaf = (humidity > 0.34 && tempGroundC > 1.5 && rnd.w < 0.065);
    float radius, alpha, mode;
    float3 radiance;
    if (isLeaf)
    {
        radius = lerp(0.028, 0.046, rnd.x);
        alpha = 0.76;
        mode = 1.0;
        const float3 leafAlbedo = lerp(float3(0.16, 0.19, 0.06), float3(0.26, 0.15, 0.04), rnd.y);
        radiance = (leafAlbedo / PI) * (sunBeam * (0.40 + 0.55 * forwardScatter) * sunVis + skyIrr * 0.65);
    }
    else
    {
        radius = lerp(0.010, 0.018, rnd.x);
        alpha = lerp(0.04, 0.34, sunVis) * (0.45 + 0.55 * forwardScatter);
        mode = 0.0;
        radiance = float3(1.0, 0.94, 0.76) * (sunBeam * (0.35 + 1.45 * forwardScatter) * sunVis + skyIrr * 0.18) / PI;
    }
    alpha *= cellFade * distFade * altFade * clearanceFade * shipFade * smoothstep(-0.02, 0.12, muS);
    if (alpha <= 0.004)
        return o;

    float2 qr = q;
    if (mode > 0.5)
    {
        const float spin = t * (1.8 + 1.5 * rnd.z) + rnd.x * 6.2831853;
        float sR, cR;
        sincos(spin, sR, cR);
        qr = float2(q.x * cR - q.y * sR, q.x * sR + q.y * cR);
    }
    const float3 worldPos = pos + (camRight.xyz * qr.x + camUp.xyz * qr.y) * radius;
    o.position = mul(float4(worldPos, 1.0), viewProj);
    o.quadUv = q;
    o.color = float4(radiance, alpha);
    o.meta = float4(mode, rnd.x, 0.0, 0.0);
    o.ageInfo = float2(0.0, 0.0);
    return o;
}

float4 PSMain(ParticleVOut i) : SV_TARGET0
{
    // Exact reversed-Z depth test against the scene depth buffer + linear soft-particle fade on terrain/objects.
    const float sceneDepth = sceneDepthTex.Load(int3(int2(i.position.xy), 0));
    if (i.position.z <= sceneDepth)
        discard;

    float softFade = 1.0;
    if (sceneDepth > 1e-7 && i.meta.w > 0.01)
    {
        const float sceneZ = 0.05 / sceneDepth;
        const float partZ  = 0.05 / max(i.position.z, 1e-7);
        softFade = smoothstep(0.0, i.meta.w, sceneZ - partZ);
        if (softFade <= 0.004)
            discard;
    }

    const float2 uv = i.quadUv;
    const float mode = i.meta.x;
    float mask;
    if (mode > 2.5)
    {
        // Crisp micro-grain / diamond-dust crystal speck.
        const float d2 = dot(uv, uv);
        if (d2 > 1.0)
            discard;
        mask = exp2(-5.2 * d2) * (1.0 - smoothstep(0.55, 1.0, d2));
    }
    else if (mode > 1.5)
    {
        // Pure Gaussian-feathered, ragged, billowing fBm puff (ZERO hard elliptical boundaries, ZERO linear streaks!).
        const float r2 = dot(uv, uv);
        if (r2 > 1.0)
            discard;
        const float radial = exp(-3.0 * r2) * smoothstep(1.0, 0.16, r2);
        const uint seed = ParticleHash((uint)(i.meta.y * 65535.0) + 911u);
        const float flow = i.meta.z;
        const float2 p = uv * 1.85 + float2(-flow * 0.45, flow * 0.18);
        const float fbm = TurbulentWispFbm(p, seed);
        const float fHi = ValueNoise2i(p * 3.1, seed ^ 0x6c8e9cf5u);
        // Stretch 2D fBm across its true [0.24..0.78] range so wispy cores read clearly while edges feather to zero.
        const float billow = smoothstep(0.22, 0.78, 0.72 * fbm + 0.28 * fHi);
        const float dissolve = lerp(0.18, 0.68, i.ageInfo.x);
        mask = radial * lerp(billow, billow * billow, dissolve);
    }
    else if (mode > 0.5)
    {
        // Elongated organic leaf silhouette.
        const float2 e = float2(uv.x * 1.15, uv.y * 2.1);
        const float d2 = dot(e, e);
        if (d2 > 1.0)
            discard;
        mask = smoothstep(1.0, 0.55, d2);
    }
    else
    {
        // Soft circular Komorebi pollen mote.
        const float d2 = dot(uv, uv);
        if (d2 > 1.0)
            discard;
        mask = (1.0 - d2) * (1.0 - d2);
    }
    const float finalAlpha = saturate(i.color.a * mask * softFade);
    if (finalAlpha <= 0.002)
        discard;
    return float4(i.color.rgb, finalAlpha);
}

#endif // AMBIENT_PARTICLES_HLSLI
