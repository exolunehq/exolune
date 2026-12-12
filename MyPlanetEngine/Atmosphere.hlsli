// Atmosphere.hlsli - the Earth's atmosphere after Hillaire 2020 (A Scalable and Production Ready Sky and
// Atmosphere Rendering Technique): Rayleigh and Mie scattering, ozone absorption, multiple scattering.
// Three small tables, computed once at startup (AtmosphereTransmittance.hlsl, AtmosphereMultiScattering.hlsl,
// AtmosphereSkyIrradiance.hlsl); the sky and the aerial perspective are ray marched per pixel. See
// docs/log/spec-rendu.md, step B.
//
// Everything works from the altitude h above sea level (km) and cosines measured against the local
// vertical: the radius r = R + h never gets subtracted from R, which would cost float its precision. The haze alone
// rises with the regional ground under it, the planet map's (PlanetMap.hlsli).
#ifndef ATMOSPHERE_HLSLI
#define ATMOSPHERE_HLSLI
#include "PlanetSettings.hlsli"
#include "Planet.hlsli"
#include "Mesh.hlsli"
#include "PlanetMap.hlsli"
#include "Celestial.hlsli"

// The tables: (altitude, angle, the haze's ground), the third axis a slice per ground (GroundCoordinate).
Texture3D<float4> transmittanceLut   : register(t1); // transmittance to the top of the atmosphere
Texture3D<float4> multiScatteringLut : register(t2); // multiple scattering, per unit sun illuminance
Texture3D<float4> skyIrradianceLut   : register(t3); // sky light on a horizontal ground, sun included
#ifdef ATMOSPHERE_COMPACT_SHADOW
StructuredBuffer<uint2> shadowMeshCompact : register(t9); // compact 8-byte (shadow, half elev, half waterCov)
#else
StructuredBuffer<FaceVertex> shadowMesh : register(t9); // the mesh, with its shadow heights (Horizon.hlsl)
#endif
SamplerState linearClamp : register(s0);

static const float BOTTOM = PLANET_RADIUS_KM;
static const float TOP = PLANET_RADIUS_KM + ATMOSPHERE_HEIGHT_KM;
static const float PI = 3.14159265;
static const uint2 TRANSMITTANCE_SIZE = uint2(256, 64);
static const uint2 MULTI_SCATTERING_SIZE = uint2(32, 32);
static const uint2 SKY_IRRADIANCE_SIZE = uint2(64, 16);
static const float SKY_IRRADIANCE_MAX_HEIGHT = 10.0; // km: only the terrain needs it
// The tables hold an air that is the same everywhere, its haze on a ground of GROUND_SLICES heights, every 0.25 km from
// the sea to GROUND_MAX_KM, above the highest regional ground, 5.2 km (tools/banc_carte.py); linear in between (must
// match D3DApp.cpp).
static const uint GROUND_SLICES = 25;
static const float GROUND_MAX_KM = 6.0;

struct Medium
{
    float3 rayleigh;   // scattering
    float3 mie;        // scattering
    float3 extinction;
};

// The mean of exp(-h / H) over altitudes going linearly from h1 to h2 (km): exact; its series for a small difference.
float MeanDensity(float h1, float h2, float H)
{
    const float a = max(min(h1, h2), 0.0) / H, d = abs(h2 - h1) / H;
    return exp(-a) * (d < 1e-3 ? 1.0 - d * (0.5 - d / 6.0) : (1.0 - exp(-d)) / d);
}

// The haze's density at the height h above its ground (km), 1 in the boundary layer, falling off over HAZE_TOP_WIDTH_KM
// at its top: a logistic, whose integral is HAZE_TOP_KM - w softplus((HAZE_TOP_KM - h) / w). Its mean between two
// heights, exact. Below its ground, in a valley under the regional ground, the layer is as dense.
float HazeIntegral(float h)
{
    const float x = (HAZE_TOP_KM - h) / HAZE_TOP_WIDTH_KM;
    return HAZE_TOP_KM - HAZE_TOP_WIDTH_KM * (max(x, 0.0) + log(1.0 + exp(-abs(x))));
}

float MeanHaze(float h1, float h2)
{
    return abs(h2 - h1) < 1e-3 ? 1.0 / (1.0 + exp((0.5 * (h1 + h2) - HAZE_TOP_KM) / HAZE_TOP_WIDTH_KM))
                               : (HazeIntegral(h2) - HazeIntegral(h1)) / (h2 - h1);
}

// The mean of the medium along a step whose altitudes are hA, hM and hB at its start, middle and end: a step shows
// the mean of the air it crosses (docs/principes.md, the pixel's rule along the ray). Taken at its middle, a step of
// 8 km from orbit read the haze at 4 km for the mean of 0 to 8 km, 4.6 times too little, which a denser haze would turn
// into a change on the way down. Two halves, for a step that holds the ray's lowest point. ground: the haze's ground under
// the step's start, middle and end (km); the haze takes the heights above it, the rest of the air those above the sea.
Medium MediumAlong(float hA, float hM, float hB, float3 ground)
{
    const float rayleigh = 0.5 * (MeanDensity(hA, hM, RAYLEIGH_SCALE_HEIGHT) + MeanDensity(hM, hB, RAYLEIGH_SCALE_HEIGHT));
    const float mie = 0.5 * (MeanHaze(hA - ground.x, hM - ground.y) + MeanHaze(hM - ground.y, hB - ground.z));
    const float ozone = max(0.0, 1.0 - abs(max(hM, 0.0) - OZONE_CENTRE_KM) / OZONE_HALF_WIDTH_KM); // 30 km wide
    Medium m;
    m.rayleigh = RAYLEIGH_SCATTERING * rayleigh;
    m.mie = MIE_SCATTERING * mie;
    m.extinction = m.rayleigh + MIE_EXTINCTION * mie + OZONE_ABSORPTION * ozone;
    return m;
}


float RayleighPhase(float nu)
{
    return 3.0 / (16.0 * PI) * (1.0 + nu * nu);
}

float MiePhase(float nu) // Cornette-Shanks
{
    const float g = MIE_ASYMMETRY;
    return 3.0 / (8.0 * PI) * (1.0 - g * g) * (1.0 + nu * nu) / ((2.0 + g * g) * pow(abs(1.0 + g * g - 2.0 * g * nu), 1.5));
}

// h (r - R) of the radius r, without subtracting two large numbers: r^2 - R^2 = rSquaredMinusR2.
float HeightFrom(float rSquaredMinusR2, float r)
{
    return rSquaredMinusR2 / (r + BOTTOM);
}

// The altitude (km) at distance t along a ray from altitude h0, of cosine mu with the vertical there.
float HeightAlong(float h0, float mu, float t)
{
    const float r0 = BOTTOM + h0, h0Term = h0 * (2.0 * BOTTOM + h0);
    const float r = sqrt(max(0.0, r0 * r0 + t * (2.0 * r0 * mu + t)));
    return HeightFrom(h0Term + t * (2.0 * r0 * mu + t), r);
}

// Distance to the top of the atmosphere from altitude h, along a direction of cosine mu.
float DistanceToTop(float h, float mu)
{
    const float r = BOTTOM + h;
    return max(0.0, -r * mu + sqrt(max(0.0, r * r * (mu * mu - 1.0) + TOP * TOP)));
}

// Cosine of the horizon seen from altitude h: below it, rays hit the ground.
float HorizonCosine(float h)
{
    return -sqrt(max(0.0, h * (2.0 * BOTTOM + h))) / (BOTTOM + h);
}

// Texel centres at the ends of [0, 1].
float ToTexture(float x, uint size) { return 0.5 / size + x * (1.0 - 1.0 / size); }
float FromTexture(float u, uint size) { return (u - 0.5 / size) / (1.0 - 1.0 / size); }

// The tables' third coordinate, from the haze's ground (km); and the ground of a slice.
float GroundCoordinate(float ground) { return ToTexture(saturate(ground / GROUND_MAX_KM), GROUND_SLICES); }
float SliceGround(uint slice) { return slice * GROUND_MAX_KM / (GROUND_SLICES - 1); }

// Transmittance table, Bruneton 2017 mapping: x from the distance to the top, y from the altitude.
float2 TransmittanceUv(float h, float mu)
{
    const float H = sqrt(TOP * TOP - BOTTOM * BOTTOM);
    const float rho = sqrt(max(0.0, h * (2.0 * BOTTOM + h)));
    const float dMin = TOP - (BOTTOM + h), dMax = rho + H;
    return float2(ToTexture((DistanceToTop(h, mu) - dMin) / (dMax - dMin), TRANSMITTANCE_SIZE.x),
                  ToTexture(rho / H, TRANSMITTANCE_SIZE.y));
}

void TransmittanceFromUv(float2 uv, out float h, out float mu)
{
    const float H = sqrt(TOP * TOP - BOTTOM * BOTTOM);
    const float rho = H * FromTexture(uv.y, TRANSMITTANCE_SIZE.y);
    h = rho * rho / (sqrt(rho * rho + BOTTOM * BOTTOM) + BOTTOM);
    const float r = BOTTOM + h;
    const float dMin = TOP - r, dMax = rho + H;
    const float d = dMin + FromTexture(uv.x, TRANSMITTANCE_SIZE.x) * (dMax - dMin);
    mu = d == 0.0 ? 1.0 : clamp((H * H - rho * rho - d * d) / (2.0 * r * d), -1.0, 1.0);
}

// Above the air: the visible part of the solar disc, its upper crescent included once the centre ray is hidden, each of
// eight strips through the air its rays cross from where they enter the outer sphere; rays missing it cross vacuum.
// The table's top row is not the light at any distance.
float3 SunDiscAboveAir(float h, float muS, float ground)
{
    const float radius = BOTTOM + h, elevation = asin(clamp(muS, -1.0, 1.0)), dip = acos(saturate(BOTTOM / radius));
    if (elevation - SUN_ANGULAR_RADIUS >= -acos(saturate(TOP / radius))) return 1.0;
    if (elevation + SUN_ANGULAR_RADIUS <= -dip) return 0.0;
    const float lower = max(-1.0, (-dip - elevation) / SUN_ANGULAR_RADIUS);
    const float visible = (acos(lower) - lower * sqrt(saturate(1.0 - lower * lower))) / PI;
    float3 transmitted = 0.0; float weights = 0.0;
    [loop] for (uint i = 0; i < 8; ++i)
    {
        const float y = lerp(lower, 1.0, (float(i) + 0.5) / 8.0), weight = sqrt(saturate(1.0 - y * y));
        const float c = sin(elevation + y * SUN_ANGULAR_RADIUS), impact = radius * sqrt(saturate(1.0 - c * c));
        float3 ray = 1.0;
        if (c < 0.0 && impact < TOP)
            ray = transmittanceLut.SampleLevel(linearClamp, float3(TransmittanceUv(ATMOSPHERE_HEIGHT_KM,
                -sqrt(saturate(1.0 - impact * impact / (TOP * TOP)))), GroundCoordinate(ground)), 0.0).rgb;
        transmitted += weight * ray; weights += weight;
    }
    return visible * transmitted / max(weights, 1e-12);
}

// Sunlight reaching altitude h when the sun is at cosine muS, the haze on `ground` (km): the table, times the sun's
// visible part above the horizon (it sets over the width of its disc). Above the air, the exposure meter's own disc
// (SunDiscAboveAir): a lit hull and the meter agree to the frame, by a moon or through an orbital sunset.
float3 SunTransmittance(float h, float muS, float ground)
{
#ifndef TERRAIN_BELOW_ATMOSPHERE
    if (h > ATMOSPHERE_HEIGHT_KM) return SunDiscAboveAir(h, muS, ground);
#endif
    const float3 t = transmittanceLut.SampleLevel(linearClamp, float3(TransmittanceUv(h, muS), GroundCoordinate(ground)), 0.0).rgb;
    return t * smoothstep(-SUN_ANGULAR_RADIUS, SUN_ANGULAR_RADIUS, muS - HorizonCosine(h));
}

// Legacy cloud models predate the regional-ground axis; keep their sea-level atmosphere lookup.
float3 SunTransmittance(float h, float muS)
{
    return SunTransmittance(h, muS, 0.0);
}

float2 AltitudeSunUv(float h, float muS, float maxHeight, uint2 size)
{
    return float2(ToTexture(0.5 + 0.5 * sign(muS)*sqrt(abs(muS)), size.x), ToTexture(saturate(h / maxHeight), size.y));
}

float SunCosineFromUv(float u,uint size) { const float x=2.0*FromTexture(u,size)-1.0; return x*abs(x); }

float3 MultiScattering(float h, float muS, float ground)
{
    return multiScatteringLut.SampleLevel(linearClamp, float3(AltitudeSunUv(h, muS, ATMOSPHERE_HEIGHT_KM, MULTI_SCATTERING_SIZE),
                                                              GroundCoordinate(ground)), 0.0).rgb;
}

float3 MultiScattering(float h, float muS)
{
    return MultiScattering(h, muS, 0.0);
}

// The sky's light on a horizontal ground whose vertical is `vertical`, at altitude h; the moons' as Moonlight gives it.
float3 SkyIrradianceAt(float h, float muS, float ground, float3 vertical)
{
    float3 sky=skyIrradianceLut.SampleLevel(linearClamp, float3(AltitudeSunUv(h, muS, SKY_IRRADIANCE_MAX_HEIGHT, SKY_IRRADIANCE_SIZE),
                                                            GroundCoordinate(ground)), 0.0).rgb;
#ifndef ATMOSPHERE_TABLE
    sky+=NIGHT_IRRADIANCE;
    const float dayRef = muS > 0.05 ? SUN_ILLUMINANCE.y * muS : 0.0;
    [unroll] for(uint i=0;i<3;++i) {
        const float3 moon = Moonlight(i);
        if (all(moon <= 0.0) || (dayRef > 0.0 && dot(moon, 1.0) < 1e-6 * dayRef)) continue;
        const float mu=dot(MoonDirectionFrom(i,vertical*(PLANET_RADIUS_KM+h)),vertical);
        if (mu < -0.15) continue;
        const float3 beam=SunTransmittance(h,mu,ground);
        const float3 scattered=skyIrradianceLut.SampleLevel(linearClamp,
            float3(AltitudeSunUv(h,mu,SKY_IRRADIANCE_MAX_HEIGHT,SKY_IRRADIANCE_SIZE),GroundCoordinate(ground)),0).rgb/PI;
        sky+=moon*(beam*saturate(mu)+scattered);
    }
#endif
    return sky;
}

// Under the camera: the moons' elevations are those of the camera's vertical.
float3 SkyIrradiance(float h, float muS, float ground)
{
#ifndef ATMOSPHERE_TABLE
    return SkyIrradianceAt(h, muS, ground, camVertical.xyz);
#else
    return SkyIrradianceAt(h, muS, ground, float3(0.0, 1.0, 0.0));
#endif
}

float3 SkyIrradiance(float h, float muS)
{
    return SkyIrradiance(h, muS, 0.0);
}

// The haze's ground under the unit direction d, in the planet's frame (km): the planet map's ground, the sea's surface
// over the sea, smoothed over HAZE_GROUND_SCALE_KM. The mip whose texels span twice that, read linearly: a box and a tent
// of that width, a deviation of HAZE_GROUND_SCALE_KM.
float RegionalGround(float3 d)
{
    return planetMap.SampleLevel(linearClamp, d, MapLevel(d, 2000.0 * HAZE_GROUND_SCALE_KM)).x / 1000.0;
}

// A direction of the face's frame, in the planet's: where the planet map is read.
float3 PlanetDirection(float3 p)
{
    return normalize(p.x * faceX.xyz + p.y * faceY.xyz + p.z * faceZ.xyz);
}

#ifdef ATMOSPHERE_LOCAL_MIST
#include "Climate.hlsli"

// Aperiodic 3D integer-lattice value noise for macro wind-blown dust/spindrift billows (zero tiling at any scale).
float AeoHash3i(int3 c, uint seed)
{
    uint h = (uint)(c.x + 0x40000000) * 0x9e3779b1u
           ^ (uint)(c.y + 0x40000000) * 0x85ebca77u
           ^ (uint)(c.z + 0x40000000) * 0xc2b2ae3du ^ seed;
    h ^= h >> 16;
    h *= 0x7feb352du;
    h ^= h >> 15;
    h *= 0x846ca68bu;
    h ^= h >> 16;
    return (float)(h & 0xffffu) * (1.0 / 65535.0);
}

float AeoNoise3i(float3 p, uint seed)
{
    const float3 fl = floor(p);
    const int3 i = (int3)fl;
    const float3 f = p - fl;
    const float3 u = f * f * (3.0 - 2.0 * f);
    const float n000 = AeoHash3i(i + int3(0, 0, 0), seed);
    const float n100 = AeoHash3i(i + int3(1, 0, 0), seed);
    const float n010 = AeoHash3i(i + int3(0, 1, 0), seed);
    const float n110 = AeoHash3i(i + int3(1, 1, 0), seed);
    const float n001 = AeoHash3i(i + int3(0, 0, 1), seed);
    const float n101 = AeoHash3i(i + int3(1, 0, 1), seed);
    const float n011 = AeoHash3i(i + int3(0, 1, 1), seed);
    const float n111 = AeoHash3i(i + int3(1, 1, 1), seed);
    return lerp(lerp(lerp(n000, n100, u.x), lerp(n010, n110, u.x), u.y),
                lerp(lerp(n001, n101, u.x), lerp(n011, n111, u.x), u.y), u.z);
}
#endif

float MiePhaseG(float nu, float g)
{
    const float g2 = g * g;
    return (3.0 / (8.0 * PI)) * ((1.0 - g2) * (1.0 + nu * nu))
         / ((2.0 + g2) * pow(max(1.0 + g2 - 2.0 * g * nu, 1e-4), 1.5));
}

// A ray over the relief, through its shadow (the mesh's shadow heights, Horizon.hlsl) and over the haze's ground
// (PlanetMap.hlsli): its origin, from the planet's centre, and its direction, in the face's frame (km). The tables,
// without relief, leave it off.
struct ShadowRay
{
    float3 origin;
    float3 direction;
    bool on;
    float rayStartKm; // camera distance at piece start (km) so CloudComposite ray splits stay seamless
#ifdef ATMOSPHERE_CLOUD_SHAFTS
    float3 weatherOriginKm;
    float3 weatherViewQ;
    float3 weatherSunQ;
    bool   cloudsOn;
#endif
};

// How far the point at distance t along the ray, at altitude h, stands above the shadow height (km): negative in shadow.
// Also extracts local mesh elevation (km) and inland wetness from the same 4 bilinear vertices for local valley mist.
void ShadowAndGroundAt(ShadowRay ray, float t, float h, out float margin, out float meshElevKm, out float meshWet)
{
    meshElevKm = 0.0;
    meshWet = 0.0;
    if (!ray.on || erosionMode.w != 0u) { margin = 1.0; return; }
    if (h > MAX_TERRAIN_HEIGHT / 1000.0) { margin = h; return; }
    const float3 p = ray.origin + t * ray.direction;
    uint4 ids;
    float2 f;
    if (!MeshCell(p.xy * (1000.0 * BOTTOM / p.z), ids, f)) { margin = h + 1.0; return; }
#ifdef ATMOSPHERE_COMPACT_SHADOW
    const uint2 sa = shadowMeshCompact[ids.x], sb = shadowMeshCompact[ids.y];
    const uint2 sc = shadowMeshCompact[ids.z], sd = shadowMeshCompact[ids.w];
    margin = h - Bilinear(float4(asfloat(sa.x), asfloat(sb.x), asfloat(sc.x), asfloat(sd.x)), f) / 1000.0;
    meshElevKm = Bilinear(float4(f16tof32(sa.y & 0xFFFFu), f16tof32(sb.y & 0xFFFFu),
                                 f16tof32(sc.y & 0xFFFFu), f16tof32(sd.y & 0xFFFFu)), f) / 1000.0;
    meshWet = Bilinear(float4(f16tof32(sa.y >> 16u), f16tof32(sb.y >> 16u),
                              f16tof32(sc.y >> 16u), f16tof32(sd.y >> 16u)), f);
#else
    const FaceVertex va = shadowMesh[ids.x], vb = shadowMesh[ids.y], vc = shadowMesh[ids.z], vd = shadowMesh[ids.w];
    margin = h - Bilinear(float4(va.shadow, vb.shadow, vc.shadow, vd.shadow), f) / 1000.0;
    meshElevKm = Bilinear(max(float4(va.elevation, vb.elevation, vc.elevation, vd.elevation), 0.0), f) / 1000.0;
    meshWet = Bilinear(float4(va.waterCoverage, vb.waterCoverage, vc.waterCoverage, vd.waterCoverage), f);
#endif
}

float ShadowMargin(ShadowRay ray, float t, float h)
{
#ifdef ATMOSPHERE_COMPACT_SHADOW
    if (!ray.on || erosionMode.w != 0u) return 1.0;
    if (h > MAX_TERRAIN_HEIGHT / 1000.0) return h;
    const float3 p = ray.origin + t * ray.direction;
    uint4 ids;
    float2 f;
    if (!MeshCell(p.xy * (1000.0 * BOTTOM / p.z), ids, f)) return h + 1.0;
    return h - Bilinear(float4(asfloat(shadowMeshCompact[ids.x].x), asfloat(shadowMeshCompact[ids.y].x),
                               asfloat(shadowMeshCompact[ids.z].x), asfloat(shadowMeshCompact[ids.w].x)), f) / 1000.0;
#else
    float margin, elevKm, wet;
    ShadowAndGroundAt(ray, t, h, margin, elevKm, wet);
    return margin;
#endif
}

// The tables' air is the same everywhere: the haze's ground of the slice being computed (km).
static float gTableGround = 0.0;

// The haze's ground under the point at distance t along the ray (km): the planet map's; the tables', without relief.
float GroundAlong(ShadowRay ray, float t)
{
    if (!ray.on)
        return gTableGround;
    const float3 p = ray.origin + t * ray.direction;
    return RegionalGround(PlanetDirection(p));
}

// The lit part of a segment whose margins above the shadow are a and b at its ends, linear between: a step shows
// the mean of its light, and a shaft's edge glides across it as the camera moves.
float LitPart(float a, float b)
{
    return saturate(max(a, b) / max(abs(a - b), 1e-9));
}

// Light scattered towards the eye along a ray, and the transmittance along it. The ray starts at altitude
// h0 (km), its direction has cosine mu with the vertical there; muS0 is the sun's cosine with that
// vertical, nu the cosine between the ray and the sun. It stops at maxDistance, the ground or the top of
// the atmosphere; from space, it starts where it enters the atmosphere. hitsGround tells whether it
// stopped on the ground before maxDistance. The sun's light scattered once is cut where the relief hides the sun
// (shadow); the sky's, scattered more, stays.
float3 IntegrateScattering(float h0, float mu, float muS0, float nu, float maxDistance, uint steps,
                           bool withMultiScattering, ShadowRay shadow, out float3 transmittance, out bool hitsGround,
                           bool hasCloud = false, float cloudKm = 0.0, float3 cloudLight = 0.0, float3 cloudBeyondT = 1.0)
{
    transmittance = 1.0;
    hitsGround = false;
    const float r0 = BOTTOM + h0;
    const float h0Term = h0 * (2.0 * BOTTOM + h0); // r0^2 - R^2
    const float topDisc = r0 * r0 * (mu * mu - 1.0) + TOP * TOP;
    if (topDisc < 0.0)
    {
        if (hasCloud) { transmittance = cloudBeyondT; return cloudLight; }
        return 0.0; // passes beside the atmosphere
    }
    const float start = h0 > ATMOSPHERE_HEIGHT_KM ? max(0.0, -r0 * mu - sqrt(topDisc)) : 0.0;
    float end = min(maxDistance, -r0 * mu + sqrt(topDisc));
    const float groundDisc = r0 * r0 * mu * mu - h0Term;
    if (mu < 0.0 && groundDisc >= 0.0)
    {
        const float ground = -r0 * mu - sqrt(groundDisc);
        hitsGround = ground < end;
        end = min(end, ground);
    }
    if (end <= start)
    {
        if (hasCloud) { transmittance = cloudBeyondT; return cloudLight; }
        return 0.0;
    }

    const float phaseR = RayleighPhase(nu), phaseM = MiePhase(nu);
#ifdef ATMOSPHERE_LOCAL_MIST
    const float phaseMist = MiePhaseG(nu, 0.78);
    // Dual-lobe energy-conserving phase for irregular snow crystals & mineral sand/dust grains:
    // preserves strong forward-scattering backlight while keeping side-lit alpine spindrift luminous white (never grey).
    const float phaseAeo  = 0.52 * MiePhaseG(nu, 0.68) + 0.48 * (1.0 / (4.0 * PI));
    const float phaseRain = 0.68 * MiePhaseG(nu, 0.72) + 0.32 * (1.0 / (4.0 * PI));
    // Hoist regional climate & map lookups ONCE per ray using strictly camera/ray-anchored inputs (never piece-local
    // start/end/h0/tMid) so CloudComposite splitting the ray at clouds.depthKm > 0 never draws a seam around faint clouds.
    float rayHumid = 0.0, rayTempW = 0.0, rayCoastalBase = 0.0, rayMapWater = 0.0;
    float rayClimateHum = 0.5, raySeaTemp = 15.0, raySeasonal = 0.0, rayWind = 0.0, rayCont = 0.5;
    float rayMieScale = 1.0;
    float3 rayMieTint = float3(1.0, 1.0, 1.0);
    float3 rayWindDirP = float3(1.0, 0.0, 0.0);
    const bool rayHasMist = shadow.on && erosionMode.w == 0u && camVertical.w < 12.0 && (shadow.rayStartKm + end > 0.16);
    const bool rayNeedClimate = shadow.on && erosionMode.w == 0u && camVertical.w < 60.0 && (shadow.rayStartKm + end > 0.16 || camVertical.w > 0.5);
    bool rayHasAeolian = false;
    bool rayHasSurfMist = false;
    [branch] if (rayNeedClimate)
    {
        const float3 camCenterKm = camVertical.xyz * (BOTTOM + camVertical.w);
        const float3 dRef = PlanetDirection(camCenterKm + 6.0 * shadow.direction);
        const float refGroundKm = RegionalGround(dRef);
        const float4 clim0 = ClimateAt(linearClamp, dRef, 10000.0, 0);
        const float4 clim1 = ClimateAt(linearClamp, dRef, 10000.0, 1);
        const float humidity = ClimateHumidity(clim0.x);
        const float continentality = clim1.z;
        rayClimateHum = humidity;
        raySeaTemp = clim0.y;
        rayCont = continentality;
        const float hemi = clamp(dRef.y / 0.07, -1.0, 1.0);
        raySeasonal = planetSeason.z > 0.0 ? clim0.z * hemi * planetSeason.x : 0.0;
        const float surfTempC = clim0.y + raySeasonal - 6.5 * max(refGroundKm, 0.0);
        rayWind = length(clim1.xy);
        // C1 — Regional boundary-layer aerosol loading & spectral tilt (desert dust, crystalline polar air, marine salt).
        const float desertAir = (1.0 - smoothstep(0.06, 0.24, humidity)) * smoothstep(8.0, 22.0, clim0.y);
        const float polarAir  = smoothstep(2.0, -14.0, surfTempC);
        const float marineAir = (1.0 - smoothstep(0.18, 0.55, continentality)) * smoothstep(0.32, 0.70, humidity)
                              * smoothstep(2.0, 18.0, clim0.y);
        const float windBoost = smoothstep(2.5, 6.5, rayWind);
        rayMieScale = clamp(1.0 + desertAir * lerp(0.24, 0.56, windBoost)
                                - polarAir * 0.36
                                + marineAir * lerp(0.18, 0.34, windBoost), 0.58, 1.65);
        rayMieTint = lerp(float3(1.0, 1.0, 1.0), float3(1.24, 1.04, 0.78), desertAir * 0.85);
        rayMieTint = lerp(rayMieTint, float3(1.05, 1.03, 0.97), marineAir * 0.65);
        if (rayWind > 0.4)
        {
            const float2 horiz = float2(-dRef.z, dRef.x);
            const float hLen = length(horiz);
            const float3 east = hLen > 1e-4 ? float3(horiz.x / hLen, 0.0, horiz.y / hLen) : float3(1.0, 0.0, 0.0);
            const float3 north = cross(east, dRef);
            rayWindDirP = normalize(clim1.x * east + clim1.y * north);
        }
        if (rayWind > 3.2)
        {
            // Active macro boundary-layer dust/spindrift haze only where wind can loft arid sand, dry soil, or cold snow.
            rayHasAeolian = (humidity < 0.44) || (clim0.y - 5.0 * max(refGroundKm, 0.0) < 4.0) || (surfTempC < 2.0);
            rayHasSurfMist = (continentality < 0.48) && (clim0.y > -2.0) && (camVertical.w < 3.0);
        }
        if (rayHasMist)
        {
            const float4 localMap = planetMap.SampleLevel(linearClamp, dRef, 0.0);
            rayHumid = smoothstep(0.30, 0.75, humidity);
            rayTempW = smoothstep(-10.0, 4.0, surfTempC);
            rayCoastalBase = (1.0 - continentality) * smoothstep(0.22, 0.60, humidity);
            rayMapWater = max(saturate((localMap.z - log2(600.0)) / log2(256.0)) * 0.55,
                              smoothstep(1.0, 10.0, localMap.y) * 0.70);
        }
    }
#if defined(ATMOSPHERE_CLOUD_SHAFTS)
    const float3 rayWindDirQ = CloudWeatherBackF(rayWindDirP);
#endif
#endif
    // Short surface rays (e.g. 10..500 m in forests) span < 0.02 optical depth: fewer steps preserve
    // atmospheric radiance and relief shadow edges while eliminating redundant per-step fetches.
    const float raySpan = end - start;
    if (shadow.on && steps == 12u)
    {
        if (!hasCloud)
        {
            if (raySpan < 0.06) steps = 1u;
            else if (raySpan < 0.25) steps = 2u;
            else if (raySpan < 0.80) steps = 4u;
            else if (raySpan < 2.50) steps = 6u;
            else if (raySpan < 8.00) steps = 8u;
        }
        else
        {
            if (raySpan < 1.50) steps = 6u;
            else if (raySpan < 6.00) steps = 8u;
        }
    }
    const float dt = raySpan / steps;
    uint cloudStepK = 0xffffffffu;
    float cloudSplitF = 0.0;
    if (hasCloud && dt > 0.0)
    {
        const float clampedKm = clamp(cloudKm, start, end);
        cloudStepK = (uint)min(floor((clampedKm - start) / dt), (float)(steps - 1u));
        cloudSplitF = saturate((clampedKm - (start + cloudStepK * dt)) / max(dt, 1.0e-6));
    }
    float3 light = 0.0;
    const bool constGround = shadow.on && raySpan < 4.0;
    const float groundConst = constGround ? GroundAlong(shadow, 0.5 * (start + end)) : 0.0;
    float hA = HeightAlong(h0, mu, start), marginA = ShadowMargin(shadow, start, hA);
    float groundA = constGround ? groundConst : (hA > GROUND_MAX_KM + HAZE_TOP_KM + 12.0 * HAZE_TOP_WIDTH_KM ? 0.0 : GroundAlong(shadow, start));
#ifndef ATMOSPHERE_TABLE
    const float maxMoonFlux = shadow.on ? max(dot(Moonlight(0), 1.0), max(dot(Moonlight(1), 1.0), dot(Moonlight(2), 1.0))) : 0.0;
    const bool anyActiveMoon = shadow.on && maxMoonFlux > 0.0;
#endif
#ifdef ATMOSPHERE_CLOUD_SHAFTS
    float lastShaftT = -1e9;
    float cachedCloudT = 1.0;
    float cachedPrecipShaft = 0.0;
    bool hasCachedPrecip = false;
#endif
    [loop]
    for (uint i = 0; i < steps; ++i)
    {
        const float t = start + (i + 0.5) * dt;
        const float tCam = shadow.rayStartKm + t;
        const float r = sqrt(max(0.0, r0 * r0 + t * (2.0 * r0 * mu + t)));
        const float h = HeightFrom(h0Term + t * (2.0 * r0 * mu + t), r);
        const float muS = clamp((r0 * muS0 + t * nu) / r, -1.0, 1.0);
        const float hB = HeightAlong(h0, mu, t + 0.5 * dt);
        const bool skipHighGround = !constGround && (min(hA, min(h, hB)) > GROUND_MAX_KM + HAZE_TOP_KM + 12.0 * HAZE_TOP_WIDTH_KM) && muS > 0.05;
        const float groundB = constGround ? groundConst : (skipHighGround ? 0.0 : GroundAlong(shadow, t + 0.5 * dt));
        const float groundM = constGround ? groundConst : (skipHighGround ? 0.0 : 0.5 * (groundA + groundB));
        Medium m = MediumAlong(hA, h, hB, float3(groundA, groundM, groundB));
#ifdef ATMOSPHERE_LOCAL_MIST
        if (rayNeedClimate)
        {
            const float3 baseMieExt = m.mie * (1.0 / 0.9);
            const float3 regMie = m.mie * rayMieScale * rayMieTint;
            const float3 regMieExt = baseMieExt * rayMieScale * lerp(float3(1.0, 1.0, 1.0), rayMieTint, 0.65);
            m.mie = regMie;
            m.extinction += (regMieExt - baseMieExt);
        }
#endif
        float marginM, meshElevKm = 0.0, meshWet = 0.0;
        const float marginB = ShadowMargin(shadow, t + 0.5 * dt, hB);
        float lit;
#ifdef ATMOSPHERE_LOCAL_MIST
        if (rayHasMist || rayHasAeolian)
        {
            ShadowAndGroundAt(shadow, t, h, marginM, meshElevKm, meshWet);
            lit = 0.5 * (LitPart(marginA, marginM) + LitPart(marginM, marginB));
        }
        else
#endif
        if (steps <= 2u && raySpan < 0.25)
        {
            lit = LitPart(marginA, marginB);
        }
        else
        {
            marginM = ShadowMargin(shadow, t, h);
            lit = 0.5 * (LitPart(marginA, marginM) + LitPart(marginM, marginB));
        }
        float cloudT = 1.0;
#ifdef ATMOSPHERE_CLOUD_SHAFTS
        // Crepuscular cloud sun shafts through boundary-layer haze & valley mist (skipped in terrain shadow unless aeolian haze is active).
        // Refresh at most every 0.25 km along the ray: the 3.2 km deck shape mip is >= 500 m wide.
        [branch] if (shadow.cloudsOn && h < 3.8 && muS > 0.03 && tCam < 35.0 && camVertical.w < 18.0 && (lit > 0.01
#ifdef ATMOSPHERE_LOCAL_MIST
            || (rayHasAeolian && h < max(meshElevKm, 0.0) + 0.22)
#endif
            ))
        {
            if (t - lastShaftT >= 0.25)
            {
                cachedCloudT = CloudAirShaftT(shadow.weatherOriginKm + shadow.weatherViewQ * t, shadow.weatherSunQ, h, muS, max(tCam * 0.16, 0.25));
                lastShaftT = t;
            }
            cloudT = cachedCloudT;
            lit *= cloudT;
        }
#endif
        float mistScat = 0.0;
        float3 aeoScat = 0.0;
        float3 precipScat = 0.0;
        float precipSnowFrac = 0.0;
#ifdef ATMOSPHERE_LOCAL_MIST
        // Delicate translucent low-lying mist ribbon hugging humid valley floors, rivers & coasts (zero texture fetches).
        if (rayHasMist && rayTempW > 0.01 && min(hA, min(h, hB)) < max(meshElevKm, 0.0) + 0.35 && tCam > 0.15)
        {
            const float mistFloorKm = max(meshElevKm, 0.0);
            const float valleyDepthKm = max(groundM - mistFloorKm, 0.0);
            const float valley = smoothstep(0.06, 0.45, valleyDepthKm);
            const float waterProx = max(smoothstep(0.04, 0.45, meshWet), rayMapWater);
            const float coastal = rayCoastalBase * smoothstep(0.18, 0.01, mistFloorKm);
            const float diurnal = lerp(0.20, 1.0, 1.0 - smoothstep(0.06, 0.42, muS));
            const float nearFade = smoothstep(0.15, 0.95, tCam);
            const float mistStrength = (1.0 - (1.0 - 0.55 * valley * rayHumid)
                                            * (1.0 - 0.65 * waterProx * (0.35 + 0.65 * rayHumid))
                                            * (1.0 - 0.30 * coastal)) * rayTempW * diurnal * nearFade;
            const float mistH = lerp(0.035, 0.095, valley);
            const float aboveA = max(hA - mistFloorKm, 0.0);
            const float aboveM = max(h  - mistFloorKm, 0.0);
            const float aboveB = max(hB - mistFloorKm, 0.0);
            const float mistMean = 0.5 * (MeanDensity(aboveA, aboveM, mistH) + MeanDensity(aboveM, aboveB, mistH))
                                 * (1.0 - smoothstep(mistFloorKm + 0.10, mistFloorKm + 0.32, h));
            const float mistExt = LOCAL_MIST_EXTINCTION * mistStrength * mistMean;
            mistScat = 0.97 * mistExt;
            m.extinction += mistExt;
        }
        // Macro volumetric boundary-layer aeolian veil (suspended desert dust, dry steppe haze, alpine spindrift):
        // smoothly driven by strong wind, orographic ridge speed-up, and aperiodic 400..1000 m billowing air masses.
        if (rayHasAeolian && min(hA, min(h, hB)) < max(meshElevKm, 0.0) + 0.22 && meshElevKm > 0.002 && meshWet < 0.45 && tCam > 0.04)
        {
            const float floorKm = meshElevKm;
            const float promKm = floorKm - groundM;
            const float ridgeSpeedUp = 1.0 + 0.45 * smoothstep(0.025, 0.26, promKm)
                                     - 0.22 * smoothstep(-0.035, -0.25, promKm);
            const float localWind = rayWind * ridgeSpeedUp;
            const float overcastStep = 1.0 - cloudT;
            const float windRamp = pow(smoothstep(4.2, 8.2, localWind), 1.35);
            const float stormWindRamp = overcastStep * smoothstep(2.4, 5.8, localWind) * 0.34;
            const float effWindRamp = max(windRamp, stormWindRamp);
            if (effWindRamp > 0.005)
            {
                const float dryLand = smoothstep(0.002, 0.015, floorKm) * (1.0 - smoothstep(0.08, 0.42, meshWet));
                const float tempG = raySeaTemp - 5.0 * floorKm;
                const float airT = raySeaTemp + raySeasonal - 6.5 * floorKm;
                const float snowW = (1.0 - smoothstep(-3.0, -0.5, tempG)) * smoothstep(2.0, -3.0, airT);
                const float sandW = (1.0 - snowW) * (1.0 - smoothstep(0.08, 0.28, rayClimateHum)) * smoothstep(-0.5, 4.0, tempG);
                const float soilW = (1.0 - snowW) * (1.0 - sandW * 0.72) * (1.0 - smoothstep(0.24, 0.44, rayClimateHum))
                                  * smoothstep(-1.0, 4.0, tempG) * 0.68;
                const float isSnowDom = (snowW >= sandW && snowW >= soilW) ? 1.0 : 0.0;
                const float stormSnowVeil = isSnowDom * overcastStep;
                const float matW = max(snowW, max(sandW, soilW)) * dryLand;
                const float usedWind = lerp(windRamp, effWindRamp, isSnowDom);
                if (matW > 0.01 && usedWind > 0.005)
                {
                    const float3 pFaceKm = shadow.origin + t * shadow.direction;
                    const float3 pPlanetKm = pFaceKm.x * faceX.xyz + pFaceKm.y * faceY.xyz + pFaceKm.z * faceZ.xyz;
                    const float3 pAdvKm = pPlanetKm - rayWindDirP * (localWind * 0.0012 * foliageWind.w);
                    const float bMacro = 0.62 * AeoNoise3i(pAdvKm * (1.0 / 0.95), 0x13579bdfu)
                                       + 0.38 * AeoNoise3i(pAdvKm * (1.0 / 0.38), 0x9e3779b1u);
                    const float macroMod = lerp(0.25, 1.55, smoothstep(0.34, 0.68, bMacro));
                    const float aeoH = lerp(lerp(0.018, 0.055, saturate((localWind - 4.2) / 4.5)), 0.095, stormSnowVeil);
                    const float aboveA = max(hA - floorKm, 0.0);
                    const float aboveM = max(h  - floorKm, 0.0);
                    const float aboveB = max(hB - floorKm, 0.0);
                    const float aeoMean = 0.5 * (MeanDensity(aboveA, aboveM, aeoH) + MeanDensity(aboveM, aboveB, aeoH))
                                        * (1.0 - smoothstep(floorKm + 0.08, floorKm + 0.24, h));
                    const float nearFade = smoothstep(0.04, 0.22, tCam);
                    const float aeoExt = 1.05 * matW * usedWind * lerp(macroMod, lerp(0.65, 1.25, smoothstep(0.34, 0.68, bMacro)), stormSnowVeil) * aeoMean * nearFade;
                    float3 aeoAlb = isSnowDom > 0.5
                        ? float3(0.95, 0.97, 1.00)
                        : (sandW >= soilW ? float3(0.92, 0.76, 0.52) : float3(0.76, 0.65, 0.50));
                    aeoAlb = lerp(aeoAlb, aeoAlb * float3(0.78, 0.82, 0.88), overcastStep * 0.70);
                    aeoScat = aeoAlb * aeoExt;
                    m.extinction += aeoExt;
                }
            }
        }
        // B4 — Luminous wind-driven coastal surf mist ribbon along breaking shorelines (0..45 m above shore).
        if (rayHasSurfMist && min(hA, min(h, hB)) < max(meshElevKm, 0.0) + 0.08 && tCam > 0.03)
        {
            const float floorKm = max(meshElevKm, 0.0);
            const float shoreBand = (1.0 - smoothstep(0.16, 0.46, rayCont))
                                  * smoothstep(0.055, 0.004, floorKm)
                                  * smoothstep(0.0002, 0.007, groundM + floorKm);
            const float surfWind = smoothstep(3.2, 6.8, rayWind);
            if (shoreBand * surfWind > 0.01)
            {
                const float surfH = lerp(0.012, 0.028, surfWind);
                const float aboveA = max(hA - floorKm, 0.0);
                const float aboveM = max(h  - floorKm, 0.0);
                const float aboveB = max(hB - floorKm, 0.0);
                const float surfMean = 0.5 * (MeanDensity(aboveA, aboveM, surfH) + MeanDensity(aboveM, aboveB, surfH))
                                     * (1.0 - smoothstep(floorKm + 0.04, floorKm + 0.10, h));
                const float surfExt = 0.52 * shoreBand * surfWind * surfMean * smoothstep(0.03, 0.18, tCam);
                mistScat += 0.96 * surfExt;
                m.extinction += surfExt;
            }
        }
#ifdef ATMOSPHERE_CLOUD_SHAFTS
        // A3 — Distant volumetric rain & snow precipitation curtains (and arid desert virga) beneath storm clouds.
        // Strictly distant (tCam > 2.2 km) so close-range views never blur, and gently translucent with realistic
        // water-droplet / ice-crystal scattering albedo (never soot-dark horizontal smudges).
        if (shadow.cloudsOn && rayNeedClimate && h < 2.45 && tCam > 2.20 && tCam < 44.0 && camVertical.w < 18.0)
        {
            const float airTStep = raySeaTemp + raySeasonal - 6.5 * max(h, 0.0);
            const float snowFrac = 1.0 - smoothstep(-1.5, 1.5, airTStep);
            const float slantScale = lerp(clamp(rayWind / 7.5, 0.08, 0.55), clamp(rayWind / 2.2, 0.20, 1.25), snowFrac);
            // Band-limited storm cores span 2..6 km: sample every second step when dt < 2.4 km (-50% 3D cloudShape fetches!).
            if (!hasCachedPrecip || (i & 1u) == 0u || dt >= 2.4)
            {
                cachedPrecipShaft = CloudPrecipShaft(shadow.weatherOriginKm + shadow.weatherViewQ * t, rayWindDirQ, h, slantScale, max(tCam * 0.16, 0.45));
                hasCachedPrecip = true;
            }
            const float shaft = cachedPrecipShaft;
            if (shaft > 0.005)
            {
                // Virga: in hot arid desert air, rain curtains evaporate cleanly before touching the dry ground.
                const float virgaArid = (1.0 - smoothstep(0.08, 0.24, rayClimateHum)) * smoothstep(10.0, 22.0, raySeaTemp)
                                      * (1.0 - snowFrac);
                const float groundFloor = max(meshElevKm, 0.0);
                const float virgaFloor = groundFloor + 1.05 * virgaArid;
                const float virgaFade = virgaArid > 0.01 ? smoothstep(virgaFloor - 0.18, virgaFloor + 0.52, h) : 1.0;
                const float handoff = smoothstep(2.20, 6.00, tCam) * (1.0 - smoothstep(28.0, 44.0, tCam));
                const float precipExt = lerp(0.068, 0.092, snowFrac) * shaft * virgaFade * handoff;
                // Water drops & snow crystals have high single-scattering albedo: shadowed shafts read as soft cool
                // silvery-grey veils under cloud bellies and glow warm silver where direct sunlight grazes them.
                const float3 precipAlb = lerp(float3(0.82, 0.87, 0.93), float3(0.93, 0.96, 1.00), snowFrac);
                precipScat = precipAlb * precipExt;
                precipSnowFrac = snowFrac;
                m.extinction += precipExt;
            }
        }
#endif
#endif
        const float prevH = hA;
        hA = hB;
        marginA = marginB;
        groundA = groundB;
        float3 singlePhase = m.rayleigh * phaseR + m.mie * phaseM;
#ifdef ATMOSPHERE_LOCAL_MIST
        singlePhase += mistScat * phaseMist + aeoScat * phaseAeo
                     + precipScat * lerp(phaseRain, phaseAeo, precipSnowFrac);
#endif
        float3 source = SunTransmittance(h, muS, groundM) * lit * singlePhase;
        if (withMultiScattering)
        {
            float3 multiPhase = m.rayleigh + m.mie * (1.0 - MIE_ASYMMETRY);
#ifdef ATMOSPHERE_LOCAL_MIST
            multiPhase += mistScat * (1.0 - 0.78) + aeoScat * lerp(0.24, 0.55, cloudT)
                        + precipScat * lerp(0.56, 0.82, precipSnowFrac) * lerp(0.55, 1.0, cloudT);
#endif
            // Van de Hulst similarity for the isotropic multiple-scattering source.
            source += MultiScattering(h, muS, groundM) * multiPhase;
        }
        source *= SUN_ILLUMINANCE;
#ifndef ATMOSPHERE_TABLE
        // Secondary sources scatter through this same air; skipped in daylight when < 1e-6 of sunlight.
        if (anyActiveMoon && !(muS > 0.05 && maxMoonFlux < 1.0e-6 * SUN_ILLUMINANCE.y * muS)) {
            const float dayRef = muS > 0.05 ? SUN_ILLUMINANCE.y * muS : 0.0;
            const float3 view=normalize(shadow.direction);
            const float3 up=normalize(shadow.origin+view*t);
            [unroll] for(uint moon=0;moon<3;++moon) {
                const float3 mFlux = Moonlight(moon);
                if (all(mFlux <= 0.0) || (dayRef > 0.0 && dot(mFlux, 1.0) < 1e-6 * dayRef)) continue;
                const float3 dir=MoonDirectionFrom(moon,shadow.origin+view*t);
                const float moonMu=dot(up,dir);
                if (moonMu < -0.15) continue;
                const float moonNu=dot(view,dir);
                source+=mFlux*SunTransmittance(h,moonMu,groundM)
                    *(m.rayleigh*RayleighPhase(moonNu)+m.mie*MiePhase(moonNu));
            }
        }
#endif
        // Finite emission layer at 86--98 km; analytic step average prevents a skipped orbital limb.
        if (withMultiScattering) {
            const float lo=min(prevH,hB), hi=max(prevH,hB);
            const float fraction=hi-lo>1e-4?saturate((min(hi,98.0)-max(lo,86.0))/(hi-lo))
                :(h>86.0 && h<98.0?1.0:0.0);
            source+=float3(.65,1.0,.75)*(3.8e-9/12.0)*fraction;
        }
        const float3 stepTransmittance = exp(-m.extinction * dt);
        const float3 stepLight = (source - source * stepTransmittance) / max(m.extinction, 1e-9);
        if (i == cloudStepK)
        {
            // Partition optical path analytically at cloudKm so a faint cloud margin reproduces unsplit air exactly.
            const float3 clampedStepT = max(stepTransmittance, 1.0e-6);
            const float3 frontT = pow(clampedStepT, cloudSplitF);
            const float3 backT = pow(clampedStepT, 1.0 - cloudSplitF);
            const float3 hasTau = step(1.0e-4, 1.0 - stepTransmittance);
            const float3 frontShare = lerp(cloudSplitF.xxx, (1.0 - frontT) / max(1.0 - stepTransmittance, 1.0e-6), hasTau);
            const float3 backShare = lerp((1.0 - cloudSplitF).xxx, (1.0 - backT) / max(1.0 - stepTransmittance, 1.0e-6), hasTau);
            light += transmittance * (stepLight * frontShare);
            transmittance *= frontT;
            light += transmittance * cloudLight;
            transmittance *= cloudBeyondT;
            light += transmittance * (stepLight * backShare);
            transmittance *= backT;
        }
        else
        {
            light += transmittance * stepLight;
            transmittance *= stepTransmittance;
        }
    }
    return light;
}

#endif
