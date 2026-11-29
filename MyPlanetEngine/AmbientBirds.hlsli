// AmbientBirds.hlsli - stateless planet-anchored flocks of soaring seabirds, woodland birds and thermal raptors.
// Zero CPU simulation or compute pass: 121 planet-grid cells x 8 birds x 2 swept wing triangles (DrawInstanced(6, 968)).
#ifndef AMBIENT_BIRDS_HLSLI
#define AMBIENT_BIRDS_HLSLI

#include "Planet.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "Climate.hlsli"

StructuredBuffer<FaceVertex> ambientMesh : register(t0);

uint BirdHash(uint x)
{
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

float3 BirdHash3(uint3 p)
{
    uint h = BirdHash(p.x * 0x9e3779b1u ^ BirdHash(p.y * 0x85ebca77u ^ BirdHash(p.z * 0xc2b2ae3du)));
    uint h2 = BirdHash(h ^ 0x27d4eb2fu);
    uint h3 = BirdHash(h2 ^ 0x165667b1u);
    return float3(h & 0xffffu, h2 & 0xffffu, h3 & 0xffffu) * (1.0 / 65535.0);
}

bool SampleAmbientGround(float3 facePos, out float3 groundPos, out float elevation, out float waterCov)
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

struct BirdVOut
{
    float4 position : SV_POSITION;
    float3 pos      : POSITION;
    float3 normal   : NORMAL;
    float3 albedo   : TEXCOORD0;
    float  elev     : TEXCOORD1;
    float  wingTip  : TEXCOORD2;
};

struct BirdPSOut
{
    float4 hdr : SV_TARGET0;
    float4 sun : SV_TARGET1;
};

BirdVOut VSMain(uint vertexId : SV_VertexID, uint instanceId : SV_InstanceID)
{
    BirdVOut o = (BirdVOut)0;
    o.position = float4(0.0, 0.0, 0.0, 0.0); // degenerates cleanly if culled
    if (erosionMode.w != 0u || taa.y > 0.5)
        return o;

    const uint flockIdx = instanceId >> 3u;
    const uint birdIdx = instanceId & 7u;
    if (flockIdx >= 121u)
        return o;

    const int gx = (int)(flockIdx % 11u) - 5;
    const int gy = (int)(flockIdx / 11u) - 5;

    // Planet-anchored 80 m cell grid aligned to the dominant planet cube axis (zero pop on camera motion/rotation).
    const float3 camUpP = normalize(camVertical.x * faceX.xyz + camVertical.y * faceY.xyz + camVertical.z * faceZ.xyz);
    const float3 absUp = abs(camUpP);
    int axis = (absUp.x >= absUp.y && absUp.x >= absUp.z) ? 0 : (absUp.y >= absUp.z ? 1 : 2);
    const float3 axA = axis == 0 ? float3(1, 0, 0) : axis == 1 ? float3(0, 1, 0) : float3(0, 0, 1);
    const float3 axB = axis == 0 ? float3(0, 1, 0) : axis == 1 ? float3(0, 0, 1) : float3(1, 0, 0);
    const float3 axC = axis == 0 ? float3(0, 0, 1) : axis == 1 ? float3(1, 0, 0) : float3(0, 1, 0);

    const float cellMeters = 64.0; // exact match to kDetailUnit (64 m) -> bit-exact invariance on anchor shifts
    const float camB = dot(detailOrigin.xyz, axB);
    const float camC = dot(detailOrigin.xyz, axC);
    const int baseB = (int)floor(camB / cellMeters);
    const int baseC = (int)floor(camC / cellMeters);
    const int cellB = baseB + gx;
    const int cellC = baseC + gy;

    // Include integer detailAnchor in hash so cells stay 100% invariant across anchor crossings.
    const int anchorB = (int)round(dot((float3)detailAnchor.xyz, axB));
    const int anchorC = (int)round(dot((float3)detailAnchor.xyz, axC));
    const uint3 flockKey = uint3((uint)(cellB + anchorB), (uint)(cellC + anchorC), (uint)(axis + (dot(camUpP, axA) > 0.0 ? 4 : 0)));
    const float3 fRand = BirdHash3(flockKey);

    // Sparse natural occupancy (~24% of 80 m cells host a flock so skies stay calm and believable).
    if (fRand.x > 0.24)
        return o;

    const float dB = ((float)cellB + 0.15 + 0.70 * fRand.y) * cellMeters - camB;
    const float dC = ((float)cellC + 0.15 + 0.70 * fRand.z) * cellMeters - camC;
    // Project horizontal displacement onto the tangent plane perpendicular to camUpP, then into face-local space.
    float3 deltaP = axB * dB + axC * dC;
    deltaP -= camUpP * dot(deltaP, camUpP);
    const float3 cellFace = float3(dot(deltaP, faceX.xyz), dot(deltaP, faceY.xyz), dot(deltaP, faceZ.xyz));

    float3 groundPos;
    float groundElev, waterCov;
    if (!SampleAmbientGround(cellFace, groundPos, groundElev, waterCov))
        return o;

    const float3 upFace = normalize(groundPos + float3(camPlane.xy, faceParams.y + faceParams.z));
    const float muSun = dot(upFace, lightDir.xyz);
    if (muSun < 0.02)
        return o; // diurnal birds roost at night

    // Biome query from climateMap: seabirds near coasts, woodland/meadow birds in green climates, rare raptors in arid zones.
    const float3 planetUp = normalize(upFace.x * faceX.xyz + upFace.y * faceY.xyz + upFace.z * faceZ.xyz);
    const float4 clim0 = ClimateAt(linearClamp, planetUp, 10000.0, 0);
    const float4 clim1 = ClimateAt(linearClamp, planetUp, 10000.0, 1);
    const float humidity = ClimateHumidity(clim0.x);
    const float tempC = clim0.y - 6.5 * max(groundElev, 0.0) / 1000.0;
    const float continentality = clim1.z;
    if (tempC < -10.0)
        return o; // frozen polar/high-alpine summits stay quiet

    const bool isSeabird = (groundElev < 30.0 && continentality < 0.42);
    const bool isWoodland = (!isSeabird && humidity > 0.26);
    const float habitatKeep = isSeabird ? 0.90 : isWoodland ? 0.72 : 0.22;
    if (frac(fRand.x * 17.3) > habitatKeep)
        return o;

    // Flock size varies organically from 2 (raptors) to 8 (seabirds/swifts).
    const uint flockCount = isSeabird ? (3u + (uint)(fRand.y * 6.0)) : isWoodland ? (3u + (uint)(fRand.y * 5.0)) : (1u + (uint)(fRand.y * 2.0));
    if (birdIdx >= flockCount)
        return o;

    const float3 bRand = BirdHash3(flockKey + uint3(birdIdx * 13u + 7u, birdIdx * 29u, 91u));

    // Smooth circular / figure-8 soaring orbit around the flock's thermal center.
    const float t = foliageWind.w;
    const float orbitR = lerp(16.0, 38.0, fRand.y) + (bRand.x - 0.5) * 6.0;
    const float speed = isSeabird ? 11.0 : isWoodland ? 13.0 : 12.0;
    const float dirSign = fRand.z > 0.5 ? 1.0 : -1.0;
    const float omega = dirSign * (speed / max(orbitR, 8.0));
    const float baseAngle = fRand.z * 6.2831853 + t * omega;
    // Loose V / staggered echelon spacing inside the flock.
    const float angleLag = -dirSign * (float)birdIdx * (0.09 + 0.04 * bRand.y);
    const float angle = baseAngle + angleLag;
    const float radialJitter = ((float)(birdIdx & 1u) * 2.0 - 1.0) * (1.2 + 0.8 * (float)(birdIdx >> 1u)) + (bRand.y - 0.5) * 1.6;
    const float altBase = lerp(18.0, isSeabird ? 58.0 : 52.0, fRand.y);
    const float altBob = 2.2 * sin(t * 0.45 + bRand.z * 6.2831853) + (bRand.z - 0.5) * 3.5;

    float3 east = abs(upFace.z) < 0.9 ? float3(0.0, 0.0, 1.0) : float3(1.0, 0.0, 0.0);
    east = normalize(east - upFace * dot(east, upFace));
    const float3 north = normalize(cross(upFace, east));

    float sA, cA;
    sincos(angle, sA, cA);
    const float rNow = orbitR + radialJitter;
    const float3 birdPos = groundPos + upFace * (altBase + altBob) + (east * cA + north * sA) * rNow;

    // Fade smoothly between 30 m (never buzz directly into the lens) and 380 m (far horizon fade).
    const float camDist = length(birdPos);
    const float distScale = smoothstep(14.0, 26.0, camDist) * (1.0 - smoothstep(260.0, 380.0, camDist));
    if (distScale <= 0.01)
        return o;

    const float3 forward = normalize((-east * sA + north * cA) * dirSign);
    const float bankAngle = dirSign * 0.24; // natural inward banking turn
    const float3 right0 = normalize(cross(forward, upFace));
    float sB, cB;
    sincos(bankAngle, sB, cB);
    const float3 right = right0 * cB + upFace * sB;
    const float3 birdUp = normalize(cross(right, forward));

    // Natural flap-and-glide rhythm: gulls & raptors glide ~55% of the cycle; songbirds flap more frequently.
    const float glideCycle = sin(t * 0.55 + bRand.x * 6.2831853);
    const float flapAmp = smoothstep(isSeabird ? 0.10 : -0.25, 0.65, glideCycle);
    const float flapFreq = isSeabird ? 18.0 : isWoodland ? 30.0 : 15.0;
    const float flap = sin(t * flapFreq + bRand.y * 6.2831853) * flapAmp;

    const float halfSpan = (isSeabird ? lerp(0.45, 0.62, bRand.z) : isWoodland ? lerp(0.24, 0.42, bRand.z) : lerp(0.55, 0.78, bRand.z)) * distScale;
    const float chord = halfSpan * 0.34;
    const float wingLift = halfSpan * (0.14 + 0.44 * flap);

    // 2 swept wing triangles (6 vertices): left wing (0,1,2) + right wing (3,4,5) hinged along the spine.
    const bool isRight = vertexId >= 3u;
    const uint vLocal = vertexId % 3u;
    const float sideSign = isRight ? 1.0 : -1.0;

    float3 localOffset = 0.0;
    float wingTip = 0.0;
    if (vLocal == 0u) // beak / leading shoulder
    {
        localOffset = forward * (chord * 1.15);
    }
    else if (vLocal == 1u) // tail / trailing spine
    {
        localOffset = -forward * (chord * 1.05);
    }
    else // swept wingtip
    {
        localOffset = right * (sideSign * halfSpan) - forward * (chord * 0.45) + birdUp * wingLift;
        wingTip = 1.0;
    }

    const float3 worldPos = birdPos + localOffset;
    const float3 wingNormal = normalize(birdUp - right * (sideSign * (0.14 + 0.44 * flap)));

    // Natural plumage: bright white/slate gull wings, dark warm-brown woodland birds, dark charcoal raptors.
    float3 plumage = isSeabird
        ? lerp(float3(0.68, 0.70, 0.72), float3(0.14, 0.15, 0.17), wingTip * 0.75)
        : isWoodland
            ? lerp(float3(0.11, 0.09, 0.08), float3(0.05, 0.05, 0.06), wingTip)
            : lerp(float3(0.10, 0.08, 0.06), float3(0.04, 0.04, 0.04), wingTip);

    o.position = mul(float4(worldPos, 1.0), viewProj);
    o.pos = worldPos;
    o.normal = wingNormal;
    o.albedo = plumage;
    o.elev = max(groundElev + altBase + altBob, 0.0);
    o.wingTip = wingTip;
    return o;
}

BirdPSOut PSMain(BirdVOut i)
{
    const float3 up = normalize(i.pos + float3(camPlane.xy, faceParams.y + faceParams.z));
    const float3 sun = lightDir.xyz;
    float3 n = normalize(i.normal);
    if (dot(n, i.pos) > 0.0)
        n = -n;
    const float muS = dot(up, sun);
    const float h = i.elev / 1000.0;
    const float regGround = RegionalGround(PlanetDirection(up));
    const float3 sunBeam = SUN_ILLUMINANCE * SunTransmittance(h, muS, regGround);
    const float3 skyIrr = SkyIrradiance(h, muS, regGround);

    const float nl = 0.25 + 0.75 * saturate(dot(n, sun));
    const float skyHemi = saturate(0.5 + 0.5 * dot(n, up));
    const float3 direct = (i.albedo / PI) * sunBeam * nl;
    const float3 indirect = (i.albedo / PI) * (skyIrr * (0.55 + 0.45 * skyHemi));

    BirdPSOut outColor;
    outColor.hdr = float4(direct + indirect, length(i.pos) / 1000.0);
    outColor.sun = float4(direct, 0.0);
    return outColor;
}

#endif // AMBIENT_BIRDS_HLSLI
