// Per-tuft precomputation (lighting + travelling wind field): runs once per surviving grass tuft
// instead of 576x in TuftVertex and millions of times in TuftPixel.
#include "Planet.hlsli"
#include "PlanetSettings.hlsli"
#define TERRAIN_BELOW_ATMOSPHERE
#include "Atmosphere.hlsli"
#include "Objects.hlsli"
#include "CanopyLighting.hlsli"
#include "Mesh.hlsli"
#include "WindGust.hlsli"

ByteAddressBuffer tuftData : register(t0);
StructuredBuffer<FaceVertex> objectGround : register(t4);
ByteAddressBuffer objectCounters : register(t5);
RWStructuredBuffer<TuftPrepData> outTuftPrep : register(u0);
RWStructuredBuffer<uint> outTuftIds : register(u1);
RWByteAddressBuffer outTuftLodArgs : register(u2);

static const uint TUFT_INSTANCES_OFFSET = 17u * 4u; // TUFT_ARGUMENTS + 1u in ObjectPlacement.hlsl

ObjectInstance LoadTuft(uint instanceId)
{
    const uint start = instanceId * 64u;
    const float4 p = asfloat(tuftData.Load4(start)), x = asfloat(tuftData.Load4(start + 16u));
    const float4 y = asfloat(tuftData.Load4(start + 32u));
    const uint4 colourSeed = tuftData.Load4(start + 48u);
    ObjectInstance o;
    o.pos = p.xyz; o.size = p.w;
    o.axisX = x.xyz; o.burial = x.w;
    o.axisY = y.xyz; o.elevation = y.w;
    o.albedo = asfloat(colourSeed.xyz); o.seed = colourSeed.w;
    return o;
}

[numthreads(64, 1, 1)]
void CSMain(uint id : SV_DispatchThreadID)
{
    const uint count = min(objectCounters.Load(TUFT_INSTANCES_OFFSET), CLASS_CAPACITY);
    if (id >= count)
        return;

    const ObjectInstance o = LoadTuft(id);
    const float3 up = normalize(o.pos + float3(camPlane.xy, faceParams.y + faceParams.z));
    const float3 sun = lightDir.xyz;
    const float canopy = ObjectCanopy(o.albedo.b);
    const float h = max(o.elevation, 0.0) / 1000.0;
    const float muS = dot(up, sun);
    const float haze = RegionalGround(PlanetDirection(up));

    float skyVis = 1.0, terrainSun = 1.0;
    uint4 groundIds; float2 groundWeights;
    if (up.z > 0.05 && MeshCell(up.xy * (faceParams.y / up.z), groundIds, groundWeights))
    {
        skyVis = clamp(Bilinear(float4(objectGround[groundIds.x].skyVis, objectGround[groundIds.y].skyVis,
                                       objectGround[groundIds.z].skyVis, objectGround[groundIds.w].skyVis), groundWeights), 0.25, 1.0);
        const float horizon = Bilinear(float4(objectGround[groundIds.x].horizon, objectGround[groundIds.y].horizon,
                                              objectGround[groundIds.z].horizon, objectGround[groundIds.w].horizon), groundWeights);
        terrainSun = smoothstep(-SUN_ANGULAR_RADIUS, SUN_ANGULAR_RADIUS, asin(clamp(muS, -1.0, 1.0)) - horizon);
    }

    const CanopyTransport transport = CanopyLight(canopy, 0.0, muS);
    const float3 sunTrans = SunTransmittance(h, muS, haze);
    const float3 beam = SUN_ILLUMINANCE * sunTrans * terrainSun;
    const float3 sky = SkyIrradiance(h, muS, haze) * ForestSkyTransmission(transport);

    TuftPrepData prep;
    prep.beamSkyVis = float4(beam, skyVis);
    prep.skyDirect = float4(sky, transport.direct);
    prep.sunTransScat = float4(sunTrans, transport.sunScatter);

    const float dist = length(o.pos);
    const bool farLod = (dist >= 42.0) && (o.burial >= 0.0);
    uint lodSlot;
    outTuftLodArgs.InterlockedAdd(farLod ? 24u : 4u, 1u, lodSlot);
    if (lodSlot < CLASS_CAPACITY)
        outTuftIds[(farLod ? CLASS_CAPACITY : 0u) + lodSlot] = id;
    const float distFade = 1.0 - smoothstep(48.0, 82.0, dist);
    if (distFade > 0.0)
    {
        const WindField wf = EvaluateWindField(o.pos, up, foliageWind.w);
        const float shelter = lerp(1.0, 0.22, saturate(canopy));
        const float effForce = wf.force * shelter * distFade;
        const float basePush = 0.30 * wf.gust + 0.15 * wf.ripple + 0.11 * wf.shortWave;
        const float windCrest = saturate(wf.crest * min(effForce * 1.15, 1.35));
        prep.windDirForce = float4(wf.dir, effForce);
        prep.windCrossTf = float4(wf.crossDir, foliageWind.w * wf.freq);
        prep.windScalars = float4(wf.gust, basePush, wf.curl, windCrest);
    }
    else
    {
        prep.windDirForce = 0.0;
        prep.windCrossTf = 0.0;
        prep.windScalars = 0.0;
    }

    outTuftPrep[id] = prep;
}
