// Shared water-facet distribution for the FFT surface and the distant planetary disc.
#ifndef OCEAN_GLINT_HLSLI
#define OCEAN_GLINT_HLSLI
#include "PlanetSettings.hlsli"

float2 CoxMunk(float speed)
{
    return float2(0.00316 * speed, 0.003 + 0.00192 * speed);
}

// Unit vector on the planet along the climate map's east/north wind components.
float3 OceanWindAxis(float3 up, float2 wind)
{
    const float3 east = abs(up.y) < 0.999999 ? normalize(float3(-up.z, 0, up.x)) : float3(1, 0, 0);
    const float3 north = normalize(cross(east, up));
    return dot(wind, wind) > 1e-6 ? normalize(east * wind.x + north * wind.y) : east;
}

float2 OrbitalWaveVariance(float speed, float footprint)
{
    const float angle = footprint / (1000.0 * PLANET_RADIUS_KM);
    const float angularVariance = 0.25 * SUN_ANGULAR_RADIUS * SUN_ANGULAR_RADIUS + angle * angle / 12.0;
    return max(CoxMunk(speed), 0.00015) + angularVariance;
}
float WaterSourceGlint(float3 up,float3 normal,float3 view,float3 sun,float3 along,float2 lost,float2 whole)
{
    if (dot(up, sun) <= 0.0 || dot(up, view) <= 0.0) return 0.0;
    const float3 across = cross(up, along), slope3 = up - normal / max(dot(normal, up), 0.05); // the shown slope
    const float muV = max(dot(up, view), 1e-3);

    // The sun's glint, Cox and Munk: the facets' slopes, normal around the shown slope with the lost variance, the share
    // that turns the sun towards the eye; Fresnel at the facet, Schlick's with water's 0.0204; Smith's masking of the whole
    // surface's slopes towards the sun and the eye (Beckmann, Walter 2007).
    const float3 halfway = normalize(view + sun);
    const float hUp = max(dot(halfway, up), 1e-3);
    const float2 facet = -float2(dot(halfway, along), dot(halfway, across)) / hUp - float2(dot(slope3, along), dot(slope3, across));
    const float density = exp(-0.5 * (facet.x * facet.x / lost.x + facet.y * facet.y / lost.y)) / (6.2831853 * sqrt(lost.x * lost.y));
    const float fresnel = 0.0204 + 0.9796 * pow(1.0 - saturate(dot(view, halfway)), 5.0);
    float masking = 1.0;
    {
        const float3 directions[2] = { view, sun };
        [unroll]
        for (int i = 0; i < 2; ++i)
        {
            const float mu = dot(directions[i], up);
            const float3 flat = directions[i] - mu * up;
            const float c2 = dot(flat, along) * dot(flat, along) / max(dot(flat, flat), 1e-9);
            const float sigma2 = whole.x * c2 + whole.y * (1.0 - c2);
            const float m = max(mu, 1e-5) / sqrt(max(2.0 * sigma2 * (1.0 - mu * mu), 1e-9));
            masking += m < 1.6 ? (1.0 - 1.259 * m + 0.396 * m * m) / (3.535 * m + 2.181 * m * m) : 0.0;
        }
        masking = 1.0 / masking;
    }
    const float glint = fresnel * density * masking / (4.0 * muV * hUp * hUp * hUp * hUp);
    return glint;
}

#endif
