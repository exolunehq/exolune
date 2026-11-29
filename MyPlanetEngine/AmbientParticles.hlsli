// AmbientParticles.hlsli - stateless planet-anchored atmospheric micro-particles (Komorebi sunlit pollen motes,
// drifting forest leaves, coastal sea spray, and cold alpine spindrift). 16 x 6 x 16 = 1536 4 m cells around camera.
// Rendered into mComposite (alpha blended, depth tested GREATER, depth write OFF) after AtmospherePass / CloudResolve.
#ifndef AMBIENT_PARTICLES_HLSLI
#define AMBIENT_PARTICLES_HLSLI

#include "Planet.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "Climate.hlsli"
#include "FoliageShadow.hlsli"

StructuredBuffer<FaceVertex> ambientMesh : register(t0);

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

bool SampleParticleGround(float3 facePos, out float3 groundPos, out float elevation, out float waterCov)
{
    groundPos = 0.0;
    elevation = 0.0;
    waterCov = 0.0;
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
    groundPos = lerp(lerp(va.pos, vb.pos, f.x), lerp(vc.pos, vd.pos, f.x), f.y);
    elevation = Bilinear(float4(va.elevation, vb.elevation, vc.elevation, vd.elevation), f);
    waterCov = Bilinear(float4(va.waterCoverage, vb.waterCoverage, vc.waterCoverage, vd.waterCoverage), f);
    return true;
}

struct ParticleVOut
{
    float4 position : SV_POSITION;
    float2 quadUv   : TEXCOORD0;
    float4 color    : TEXCOORD1;
    nointerpolation float shape : TEXCOORD2; // 0: soft mote/spray, 1: tumbling leaf
};

ParticleVOut VSMain(uint vertexId : SV_VertexID, uint instanceId : SV_InstanceID)
{
    ParticleVOut o = (ParticleVOut)0;
    o.position = float4(0.0, 0.0, 0.0, 0.0);
    if (erosionMode.w != 0u || taa.y > 0.5 || instanceId >= 1536u)
        return o;

    // 16 x 6 x 16 = 1536 4-metre cells centered around camera in planet coordinates (zero camera-glued motion).
    const int ix = (int)(instanceId & 15u) - 8;
    const int iy = (int)((instanceId >> 4u) % 6u) - 2;
    const int iz = (int)((instanceId >> 4u) / 6u) - 8;

    const float cellSize = 4.0;
    const float3 camP = detailOrigin.xyz;
    const int3 baseCell = (int3)floor(camP / cellSize);
    const int3 cell = baseCell + int3(ix, iy, iz);
    // kDetailUnit = 64 m = 16 * 4 m -> cell + detailAnchor * 16 is bit-exact invariant on anchor shifts.
    const int3 worldKey = cell + detailAnchor.xyz * 16;
    const float4 rnd = ParticleHash4(uint3((uint)worldKey.x, (uint)worldKey.y, (uint)worldKey.z));

    // Keep ~48% of cells active so micro-life feels organic and airy, never noisy.
    if (rnd.w > 0.48)
        return o;

    // Advect smoothly inside each 4 m cell with foliageWind + gentle sinusoidal float; wrap cleanly with edge fade.
    const float t = foliageWind.w;
    const float3 windP = foliageWind.x * faceX.xyz + foliageWind.y * faceY.xyz + foliageWind.z * faceZ.xyz;
    const float windSpeed = length(foliageWind.xyz);
    const float3 drift = (windP * 0.22 + float3(0.0, -0.08, 0.0)) * t
                       + 0.35 * float3(sin(t * 0.9 + rnd.x * 6.2831853),
                                       cos(t * 0.7 + rnd.y * 6.2831853),
                                       sin(t * 0.8 + rnd.z * 6.2831853));
    const float3 localFrac = frac(rnd.xyz + drift / cellSize);
    const float3 edgeDist = min(localFrac, 1.0 - localFrac);
    const float cellFade = smoothstep(0.0, 0.16, min(edgeDist.x, min(edgeDist.y, edgeDist.z)));
    if (cellFade <= 0.01)
        return o;

    const float3 particleP = ((float3)cell + localFrac) * cellSize - camP;
    const float3 pos = float3(dot(particleP, faceX.xyz), dot(particleP, faceY.xyz), dot(particleP, faceZ.xyz));
    const float camDist = length(pos);
    const float distFade = smoothstep(1.2, 3.2, camDist) * (1.0 - smoothstep(20.0, 32.0, camDist));
    if (distFade <= 0.01)
        return o;

    float3 groundPos;
    float groundElev, waterCov;
    if (!SampleParticleGround(pos, groundPos, groundElev, waterCov))
        return o;

    const float3 upFace = normalize(pos + float3(camPlane.xy, faceParams.y + faceParams.z));
    const float heightAboveGround = dot(pos - groundPos, upFace);
    if (heightAboveGround < 0.20 || heightAboveGround > 18.0)
        return o;
    const float altFade = smoothstep(0.20, 0.90, heightAboveGround) * (1.0 - smoothstep(12.0, 18.0, heightAboveGround));

    const float3 sun = lightDir.xyz;
    const float muS = dot(upFace, sun);
    if (muS < -0.02)
        return o;

    const float3 planetUp = normalize(upFace.x * faceX.xyz + upFace.y * faceY.xyz + upFace.z * faceZ.xyz);
    const float4 clim0 = ClimateAt(linearClamp, planetUp, 10000.0, 0);
    const float4 clim1 = ClimateAt(linearClamp, planetUp, 10000.0, 1);
    const float humidity = ClimateHumidity(clim0.x);
    const float tempC = clim0.y - 6.5 * max(groundElev, 0.0) / 1000.0;
    const float continentality = clim1.z;

    const bool isSpray = (groundElev < 4.5 && continentality < 0.42 && heightAboveGround < 6.5);
    const bool isSpindrift = (!isSpray && tempC < -2.0 && windSpeed > 2.2 && heightAboveGround < 5.5);
    const bool isLeaf = (!isSpray && !isSpindrift && humidity > 0.34 && tempC > 1.0 && rnd.w < 0.075);
    const bool isPollen = (!isSpray && !isSpindrift && !isLeaf && humidity > 0.20 && tempC > 0.0);
    if (!isSpray && !isSpindrift && !isLeaf && !isPollen)
        return o;

    const float hKm = max(groundElev + heightAboveGround, 0.0) / 1000.0;
    const float regGround = RegionalGround(PlanetDirection(upFace));
    const float3 sunBeam = SUN_ILLUMINANCE * SunTransmittance(hKm, muS, regGround);
    const float3 skyIrr = SkyIrradiance(hKm, muS, regGround);
    const float3 viewDir = normalize(pos);
    const float forwardScatter = pow(saturate(dot(viewDir, sun)), 4.0);

    // Sample Komorebi foliage shadow so pollen motes light up inside real sunbeams!
    const float2 fShadow = SampleFoliageShadow(pos, upFace, sun, true);
    const float sunVis = lerp(1.0, fShadow.x, fShadow.y);

    float radius = 0.016;
    float alpha = 0.22;
    float3 radiance = 0.0;
    float shape = 0.0;

    if (isSpray)
    {
        radius = lerp(0.035, 0.065, rnd.x);
        alpha = 0.14 * smoothstep(6.5, 0.8, heightAboveGround);
        radiance = (sunBeam * (0.28 + 0.85 * forwardScatter) * sunVis + skyIrr * 0.45) * (0.85 / PI);
    }
    else if (isSpindrift)
    {
        radius = lerp(0.012, 0.022, rnd.x);
        alpha = 0.32 * smoothstep(2.2, 6.0, windSpeed) * smoothstep(5.5, 0.5, heightAboveGround);
        radiance = (sunBeam * (0.45 + 0.70 * forwardScatter) * sunVis + skyIrr * 0.50) * (0.90 / PI);
    }
    else if (isLeaf)
    {
        radius = lerp(0.028, 0.046, rnd.x);
        alpha = 0.78;
        shape = 1.0;
        const float3 leafAlbedo = lerp(float3(0.16, 0.19, 0.06), float3(0.26, 0.15, 0.04), rnd.y);
        radiance = (leafAlbedo / PI) * (sunBeam * (0.40 + 0.55 * forwardScatter) * sunVis + skyIrr * 0.65);
    }
    else // Komorebi sunlit pollen / dust motes
    {
        radius = lerp(0.010, 0.018, rnd.x);
        // Brightest when catching direct sunlight (especially in sunlit gaps under canopy).
        alpha = lerp(0.04, 0.36, sunVis) * (0.45 + 0.55 * forwardScatter);
        const float3 moteTint = float3(1.0, 0.94, 0.76);
        radiance = moteTint * (sunBeam * (0.35 + 1.45 * forwardScatter) * sunVis + skyIrr * 0.18) / PI;
    }

    alpha *= cellFade * distFade * altFade * smoothstep(-0.02, 0.12, muS);
    if (alpha <= 0.004)
        return o;

    // 2 triangles forming a camera-facing quad (rotated gently for tumbling leaves).
    static const float2 corners[6] = {
        float2(-1.0, -1.0), float2( 1.0, -1.0), float2( 1.0,  1.0),
        float2(-1.0, -1.0), float2( 1.0,  1.0), float2(-1.0,  1.0)
    };
    float2 q = corners[vertexId % 6u];
    float2 qr = q;
    if (shape > 0.5)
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
    o.shape = shape;
    return o;
}

float4 PSMain(ParticleVOut i) : SV_TARGET0
{
    const float2 uv = i.quadUv;
    float mask;
    if (i.shape > 0.5)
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
        // Soft circular bokeh / mist mote.
        const float d2 = dot(uv, uv);
        if (d2 > 1.0)
            discard;
        mask = (1.0 - d2) * (1.0 - d2);
    }
    return float4(i.color.rgb, saturate(i.color.a * mask));
}

#endif // AMBIENT_PARTICLES_HLSLI
