// CloudBindings.hlsli - shared cloud resource declarations and cheap boundary-layer cloud shaft transmittance
// included before Atmosphere.hlsli in AtmospherePass.hlsl so IntegrateScattering can modulate sunlit air shafts.
#ifndef CLOUD_BINDINGS_HLSLI
#define CLOUD_BINDINGS_HLSLI

Texture2D<float4> sunPart : register(t17); // the surface's direct sunlight (D3DApp's sunlit part): what the shadow takes off
SamplerState cloudWrap : register(s2);     // the noise volumes, wrapping

cbuffer CloudFrame : register(b1)
{
    double4 cloudCameraKm; // w: 1 with the clouds (key N)
    double4 cloudForward;
    double4 cloudRightTan;
    double4 cloudUpTan;
    double4 cloudWind;     // xy: wind sine/cosine; z: reference quality (C); w: share fresh tile rays with quads
    double4 cloudSun;
    // The cloud temporal pass (CloudsTemporal.hlsli): the previous camera's right, up and forward rows, w its
    // offset, applied to a current camera-relative offset (km); for a point carried by the weather, then fixed to the ground.
    float4 cloudPrevQ[3];
    float4 cloudPrevGround[3];
    float4 cloudTemporal; // xy: fresh 4x4 pixel; z: valid history; w: quad tracing off (0), near (1) or fast (2)
};

Texture3D<float4> cloudShape : register(t24);    // R: low shape; G: cirrus fibres; B: twice the shape's subtexel sigma, computed at upload
Texture3D<float4> cloudDetail : register(t25);   // R: erosion; B: twice its subtexel sigma, computed at upload
Texture3D<float4> cloudProfiles : register(t26); // the vertical profiles, by kind and height
Texture2D<float4> cloudWeather : register(t27);  // R coverage, G kind, B cirrus, mip-0 A packed empty radii
SamplerState cloudWeatherSampler : register(s3);

float2 CloudWeatherUv(float3 up)
{
    return float2(atan2(up.z, up.x) * (1.0 / 6.28318530718) + 0.5,
                  acos(clamp(up.y, -1.0, 1.0)) * (1.0 / 3.14159265359));
}

// Band-limited cloud-deck transmittance toward the sun for crepuscular sun shafts in boundary-layer haze & valley mist.
// Projects the air sample onto the representative low-cloud mid-deck (3.2 km) in the exact weather-rotated frame.
float CloudAirShaftT(float3 pointQKm, float3 sunQ, float hKm, float muS, float dtKm)
{
    const float deckKm = max(hKm + 0.6, 3.2);
    const float distToDeck = max(deckKm - hKm, 0.35) / max(muS, 0.14);
    const float3 hitQKm = pointQKm + sunQ * distToDeck;
    const float4 weather = cloudWeather.SampleLevel(cloudWeatherSampler, CloudWeatherUv(normalize(hitQKm)), 0.0);
    const float cov = weather.r;
    if (cov <= 0.05)
        return 1.0;

    // Band-limited shape mips (mip 1..4) keep air shafts broad, coherent and free of step-to-step aliasing.
    const float lod = clamp(log2(max(dtKm * 4.0, 1.0)), 1.0, 4.0);
    const float shapeR = cloudShape.SampleLevel(cloudWrap, frac(hitQKm / 32.0), lod).r;
    const float shapeBigR = cloudShape.SampleLevel(cloudWrap, frac(hitQKm / 128.0).zxy, max(lod - 1.0, 1.0)).r;
    const float cloudPresence = smoothstep(0.0, 0.28, shapeR + (shapeBigR - 0.889) - (1.0 - cov));
    const float tau = cloudPresence * lerp(0.55, 3.2, saturate((cov - 0.15) / 0.70)) / max(muS, 0.22);
    const float weight = smoothstep(3.8, 2.2, hKm) * smoothstep(0.02, 0.12, muS);
    return lerp(1.0, exp(-tau), weight);
}

#endif // CLOUD_BINDINGS_HLSLI
