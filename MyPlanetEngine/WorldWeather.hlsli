// The shared cloud-water query for the canopy and the listener. Requires Clouds.hlsli.
#ifndef WORLD_WEATHER_HLSLI
#define WORLD_WEATHER_HLSLI
float4 WorldWeather(double3 positionKm) // precipitation, cloud droplets, extinction per km, deep convection
{
    if (cloudCameraKm.w < 0.5l) return 0.0;
    const double3 originQ = CloudWeatherBackDP(positionKm, cloudWind.xy);
    const double3 upQ = CloudNormalizeDP(originQ);
    const CloudContext context = CloudPrepareContext(originQ, upQ, upQ);
    const float h = CloudAltitude(context.entryOffsetKm, context);
    float altitude, depth = 0.0;
    float4 weather;
    bool cirrus;
    const float density = CloudMeanDensity(context.entryOffsetKm, context, 0.0, 0.0, false, altitude, weather, cirrus);
    [loop] for (int i = 0; i < 8; ++i) {
        const float above = max(CLOUD_LOW_BOTTOM_KM - h, 0.0) + (i + 0.5) * 0.75;
        depth += 80.0 * 0.75 * CloudMeanDensity(context.entryOffsetKm + context.viewQ * above, context, 2.0, 2.0,
                                              false, altitude, weather, cirrus);
    }
    const float extinction = 80.0 * density;
    const float cumulus = CloudSampleWeather(context.entryOffsetKm, context).g;
    // Convective showers (deep cumulus) plus stratiform/frontal/orographic precipitation (cyclone arms, shields, fronts).
    const float convShower = smoothstep(0.60, 0.90, cumulus) * smoothstep(15.0, 60.0, depth);
    const float frontal = smoothstep(0.32, 0.55, cumulus) * smoothstep(26.0, 72.0, depth) * 0.85;
    const float shower = max(convShower, frontal);
    const float charge = smoothstep(0.72, 0.94, cumulus) * smoothstep(42.0, 96.0, depth);
    const float belowBase = 1.0 - smoothstep(CLOUD_LOW_BOTTOM_KM - 0.2, CLOUD_LOW_BOTTOM_KM + 0.2, h);
    return float4(shower * lerp(0.6, 1.0, belowBase), saturate(extinction / 20.0), extinction, charge);
}

float SeasonalAirTemperatureC(float annualSeaLevelC, float amplitudeC, float sinLat, float altitudeKm)
{
    const float hemisphere = clamp(sinLat / 0.07, -1.0, 1.0);
    const float seasonal = planetSeason.z > 0.0 ? amplitudeC * hemisphere * planetSeason.x : 0.0;
    return annualSeaLevelC + seasonal - 6.5 * max(altitudeKm, 0.0);
}

float LiquidPrecipitation(float precipitation, float temperatureC)
{
    return precipitation * smoothstep(-1.5, 1.5, temperatureC);
}

float SolidPrecipitation(float precipitation, float temperatureC)
{
    return precipitation * (1.0 - smoothstep(-1.5, 1.5, temperatureC));
}
#endif
