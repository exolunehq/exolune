#ifndef EXOLUNE_COLD_HABITAT
#define EXOLUNE_COLD_HABITAT
#include "HabitatReview.hlsli"

// Fractions of wet sedge ground, sheltered dwarf scrub and wind-scoured ground.
// Climate wind is transport towards geographic east and north. The outward normal
// tilts downhill, so a positive projection is the descending, lee side of a ridge.
float3 ColdHabitat(float3 up, float3 normal, float elevation, float grade, float pixel,
                   float temperature, float amplitude, float humidity, float snow, float beach,
                   float3 terrainNoise, float3 local)
{
    if (((uint)detailAnchor.w & COLD_HABITAT_FLAG) == 0u) return 0.0;
    const float warmHalf = temperature + 0.63661977 * amplitude;
    const float grow = smoothstep(-1.5, 3.5, warmHalf) * (1.0 - smoothstep(9.0, 15.0, warmHalf))
                     * (1.0 - smoothstep(6.0, 12.0, temperature)) * smoothstep(0.20, 0.52, humidity)
                     * (1.0 - snow) * (1.0 - beach) * smoothstep(2.0, 16.0, elevation);
    if (grow <= 0.0) return 0.0;
    const float footprint = exp2(pixel);
    const float4 basin = planetMap.SampleLevel(materialSampler, up, MapLevel(up, max(16000.0, footprint)));
    const float above = elevation - basin.x;
    const float pattern = 0.72 * terrainNoise.z + 0.28 * local.x;
    const float damp = smoothstep(0.36, 0.73, humidity) * (1.0 - smoothstep(0.045, 0.20, grade))
                     * (1.0 - smoothstep(20.0, 185.0, above)) * (1.0 - smoothstep(5.5, 10.3, warmHalf));
    // A drained basin can sustain a fen. Small hummocks break the mat at fixed world positions.
    const float hummocks = smoothstep(-0.15, 0.15, pattern + 0.12 * smoothstep(6.0, 12.0, basin.z)
                                     - 0.00055 * clamp(above, -100.0, 100.0));
    const float wet = damp * (0.25 + 0.75 * hummocks);
    const float2 wind = ClimateAt(materialSampler, up, max(4000.0, footprint), 1).xy;
    const float speed = length(wind);
    const float3 east = float3(-up.z, 0.0, up.x) / max(length(up.xz), 1e-5);
    const float3 north = cross(east, up);
    const float aspect = dot(normal, wind.x * east + wind.y * north) / max(speed * dot(normal, up), 0.05);
    const float flank = smoothstep(0.045, 0.22, grade) * smoothstep(0.5, 2.8, speed)
                      * (1.0 - smoothstep(0.60, 1.05, grade));
    const float lee = flank * smoothstep(0.025, 0.22, aspect) * (0.80 + 0.20 * hummocks);
    const float exposed = flank * smoothstep(0.025, 0.22, -aspect) * (1.0 - 0.18 * hummocks);
    return grow * float3(wet, (1.0-wet)*lee, (1.0-wet)*exposed);
}

float3 ColdPigment(float3 ordinary, float3 cover, float season, float variation)
{
    const float3 sedge = lerp(float3(0.110, 0.135, 0.073), float3(0.153, 0.120, 0.063), saturate(-season));
    const float3 scrub = lerp(float3(0.068, 0.106, 0.063), float3(0.106, 0.092, 0.058), saturate(-season));
    const float3 heath = float3(0.182, 0.159, 0.122);
    return ordinary * (1.0 - dot(cover, 1.0)) + (cover.x*sedge + cover.y*scrub + cover.z*heath)
         * clamp(1.0 + 0.6*variation, 0.82, 1.18);
}

// Width and height of an existing shoot or crown. Admission and the LOD budget use its source dimensions.
float2 ColdTuftShape(float3 cover)
{
    return 1.0 + float2(dot(cover, float3(0.30, 0.10, -0.26)), dot(cover, float3(-0.27, 0.04, -0.55)));
}
float2 ColdWoodyShape(float3 cover, bool shrub)
{
    return 1.0 - (shrub ? float2(0.13*cover.x + 0.33*cover.z, 0.24*cover.x + 0.56*cover.z)
                        : float2(0.09*cover.x + 0.21*cover.z, 0.14*cover.x + 0.39*cover.z));
}
float ColdProjectedArea(float2 shape, float down)
{
    return shape.x * sqrt(lerp(shape.y*shape.y, shape.x*shape.x, saturate(down*down)));
}
#endif
