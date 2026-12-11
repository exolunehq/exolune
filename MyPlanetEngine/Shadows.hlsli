// Shadows.hlsli - the sun's shadow cast by the relief (docs/recherche-ombres-relief.md). One march toward the sun over
// the mesh's heights, at each vertex: the terrain's horizon, for the ground, and the shadow height, for the air; the
// sun's share above the horizon, as the pixel's mean.
// Needs Planet.hlsli, PlanetSettings.hlsli and Materials.hlsli (SpreadStep); the march, for the passes that have the
// terrain, Mesh.hlsli and Terrain.hlsli before it.
#ifndef SHADOWS_HLSLI
#define SHADOWS_HLSLI

#ifdef TERRAIN_HLSLI

// The mesh the march reads; the horizon pass uses a compact 4-byte height sidecar (22x less bandwidth than FaceVertex).
#ifndef SHADOW_MESH
#define SHADOW_MESH StructuredBuffer<FaceVertex>
#endif

#ifdef SHADOW_HEIGHTS
bool MeshHeight(SHADOW_HEIGHTS heights, float2 xy, out float height)
{
    uint4 ids;
    float2 t;
    height = 0.0;
    if (!MeshChartCell(xy, ids, t))
        return false;
    const float h0 = heights[ids.x], h1 = heights[ids.y], h2 = heights[ids.z], h3 = heights[ids.w];
    const float fallback = max(0.0, TERRAIN_MIN_HEIGHT);
    const float4 hs = float4(
        (asuint(h0) & 0x7fffffffu) > 0x7f800000u ? fallback : h0,
        (asuint(h1) & 0x7fffffffu) > 0x7f800000u ? fallback : h1,
        (asuint(h2) & 0x7fffffffu) > 0x7f800000u ? fallback : h2,
        (asuint(h3) & 0x7fffffffu) > 0x7f800000u ? fallback : h3);
    height = Bilinear(hs, t);
    return true;
}

float SunHorizon(SHADOW_HEIGHTS heights, float2 xy, float3 p, float3 up, float h, out float shadow, bool needHorizon = true)
{
    const float R = faceParams.y, camAltitude = faceParams.z, n = faceParams.w;
    const float3 sun = lightDir.xyz;
    const float sinSun = clamp(dot(sun, up), -1.0, 1.0);
    const float lowerLimb = sin(asin(sinSun) - SUN_ANGULAR_RADIUS);
    const float3 across = up - sinSun * sun;
    const float aboveFloor = max(h - TERRAIN_MIN_HEIGHT, 0.0);
    float horizon = -sqrt(aboveFloor * (2.0 * (R + TERRAIN_MIN_HEIGHT) + aboveFloor)) / (R + h), rise = 0.0;
    shadow = h;
    float2 way = R * sun.xy - sun.z * xy;
    if (dot(way, way) < 1e-12 * R * R)
        return needHorizon ? asin(horizon) : -1.5707964;
    way = normalize(way);
    const float minU = max(0.50, abs(h) * 2.5e-4);
    const float invN2 = 2.0 / n;
    float u = max(invN2 * max(faceParams.x, SquareRadius(MeshChartPoint(xy))), minU);
    if (needHorizon)
    {
        [loop]
        for (uint k = 0; k < 1024; ++k)
        {
            const float2 at = xy + u * way;
            const float2 chart = MeshChartPoint(at);
            float e;
            if (!MeshHeight(heights, chart, e))
                break;
            float3 d;
            float r2, L;
            PlanePoint(at, R, d, r2, L);
            const float3 q = RelativePosition(d, r2, L, R, camAltitude, e) - p;
            const float3 top = q + d * (TERRAIN_MAX_HEIGHT - e);
            horizon = max(horizon, dot(q, up) * rsqrt(dot(q, q)));
            rise = max(rise, dot(q, across));
            if (dot(top, up) * rsqrt(dot(top, top)) < max(horizon, lowerLimb) && dot(top, across) < rise)
                break;
            u += max(max(invN2 * max(faceParams.x, SquareRadius(chart)), 0.25 * minU), HORIZON_STEP * u);
        }
        shadow = h + rise / max(1.0 - sinSun * sinSun, 1e-6);
        return asin(horizon);
    }
    [loop]
    for (uint k = 0; k < 1024; ++k)
    {
        const float2 at = xy + u * way;
        const float2 chart = MeshChartPoint(at);
        float e;
        if (!MeshHeight(heights, chart, e))
            break;
        float3 d;
        float r2, L;
        PlanePoint(at, R, d, r2, L);
        const float3 q = RelativePosition(d, r2, L, R, camAltitude, e) - p;
        const float3 top = q + d * (TERRAIN_MAX_HEIGHT - e);
        rise = max(rise, dot(q, across));
        if (dot(top, across) < rise)
            break;
        u += max(max(invN2 * max(faceParams.x, SquareRadius(chart)), 0.25 * minU), HORIZON_STEP * u);
    }
    shadow = h + rise / max(1.0 - sinSun * sinSun, 1e-6);
    return -1.5707964;
}

bool MeshHeightValid(SHADOW_HEIGHTS heights, float2 xy, out float height)
{
    uint4 ids;
    float2 t;
    height = 0.0;
    if (!MeshChartCell(xy, ids, t))
        return false;
    const float h0 = heights[ids.x], h1 = heights[ids.y], h2 = heights[ids.z], h3 = heights[ids.w];
    if ((asuint(h0) & 0x7fffffffu) > 0x7f800000u || (asuint(h1) & 0x7fffffffu) > 0x7f800000u
        || (asuint(h2) & 0x7fffffffu) > 0x7f800000u || (asuint(h3) & 0x7fffffffu) > 0x7f800000u)
        return false;
    height = Bilinear(float4(h0, h1, h2, h3), t);
    return true;
}

float3 HorizonNeighbourPos(SHADOW_MESH verts, uint id, float3 self)
{
    const float3 p = verts[id].pos;
    return (asuint(p.x) & 0x7fffffffu) > 0x7f800000u ? self : p;
}

float SkyVisibility(SHADOW_MESH verts, SHADOW_HEIGHTS heights, float2 xy, float3 pos, float3 up, float h, uint4 nb, float cellSize)
{
    float3 unit = up;
    if (cellSize < 0.50)
    {
        float exP, exM, eyP, eyM;
        if (MeshHeightValid(heights, MeshChartPoint(xy + float2(0.50, 0.0)), exP)
            && MeshHeightValid(heights, MeshChartPoint(xy - float2(0.50, 0.0)), exM)
            && MeshHeightValid(heights, MeshChartPoint(xy + float2(0.0, 0.50)), eyP)
            && MeshHeightValid(heights, MeshChartPoint(xy - float2(0.0, 0.50)), eyM))
        {
            const float3 s = float3(exP - exM, eyP - eyM, 0.0);
            unit = normalize(up - (s - dot(s, up) * up));
        }
    }
    else
    {
        const float3 crossN = cross(HorizonNeighbourPos(verts, nb.y, pos) - HorizonNeighbourPos(verts, nb.x, pos),
                                    HorizonNeighbourPos(verts, nb.w, pos) - HorizonNeighbourPos(verts, nb.z, pos));
        const float len2 = dot(crossN, crossN);
        unit = len2 > 0.0 ? crossN * rsqrt(len2) : up;
        if (dot(unit, up) < 0.0) unit = -unit;
    }
    const float invUp = rcp(max(dot(unit, up), 0.15));

    const float inv2R = 0.5 / faceParams.y;
    const float planeStretch = rcp(max(up.z, 0.35));
    static const float2 dirs[4] = { float2(1.0, 0.0), float2(-1.0, 0.0), float2(0.0, 1.0), float2(0.0, -1.0) };
    static const float radii[8] = { 8.0, 22.0, 60.0, 165.0, 450.0, 1200.0, 3200.0, 8500.0 };

    const float3 dxRaw = float3(1.0, 0.0, 0.0) - up.x * up;
    const float3 dyRaw = float3(0.0, 1.0, 0.0) - up.y * up;
    const float slopeX = -dot(unit, normalize(dxRaw)) * invUp;
    const float slopeY = -dot(unit, normalize(dyRaw)) * invUp;
    const float slopes[4] = { slopeX, -slopeX, slopeY, -slopeY };

    float visSum = 0.0;
    [unroll]
    for (uint d = 0u; d < 4u; ++d)
    {
        const float base = max(slopes[d], 0.0);
        float tMax = base;
        [unroll]
        for (uint k = 0u; k < 8u; ++k)
        {
            const float u = radii[k];
            const float w = smoothstep(0.75 * cellSize, 1.5 * cellSize, u);
            if (w <= 0.0)
                continue;
            float e;
            if (!MeshHeightValid(heights, MeshChartPoint(xy + (u * planeStretch) * dirs[d]), e))
                break;
            const float dh = (e - h) - inv2R * u * u;
            tMax = max(tMax, w * (dh / u));
        }
        visSum += (1.0 + base * base) / (1.0 + tMax * tMax);
    }
    return clamp(0.25 * visSum, 0.20, 1.0);
}
#else
// The mesh's height at the chart point xy, bilinear between the four vertices around it (MeshChartCell).
// False beyond the outermost ring. A culled vertex counts as the sea: its terrain was not needed
// (Terrain.hlsli, MaybeVisible).
bool MeshHeight(SHADOW_MESH verts, float2 xy, out float height)
{
    uint4 ids;
    float2 t;
    height = 0.0;
    if (!MeshChartCell(xy, ids, t))
        return false;
    height = Bilinear(max(float4(verts[ids.x].elevation, verts[ids.y].elevation, verts[ids.z].elevation, verts[ids.w].elevation), TERRAIN_MIN_HEIGHT), t);
    return true;
}

// The one march toward the sun, from p (camera-relative, face-local, m), at height h above the sea over the face-plane
// point xy, of vertical up.
float SunHorizon(SHADOW_MESH verts, float2 xy, float3 p, float3 up, float h, out float shadow)
{
    const float R = faceParams.y, camAltitude = faceParams.z, n = faceParams.w;
    const float3 sun = lightDir.xyz;
    const float sinSun = clamp(dot(sun, up), -1.0, 1.0);
    const float lowerLimb = sin(asin(sinSun) - SUN_ANGULAR_RADIUS);
    const float3 across = up - sinSun * sun;
    const float aboveFloor=max(h-TERRAIN_MIN_HEIGHT,0.0);
    float horizon = -sqrt(aboveFloor * (2.0 * (R+TERRAIN_MIN_HEIGHT) + aboveFloor)) / (R + h), rise = 0.0;
    shadow = h;
    float2 way = R * sun.xy - sun.z * xy;
    if (dot(way, way) < 1e-12 * R * R)
        return asin(horizon);
    way = normalize(way);
    const float minU = max(0.50, abs(h) * 2.5e-4);
    float u = max(2.0 * max(faceParams.x, SquareRadius(MeshChartPoint(xy))) / n, minU);
    [loop]
    for (uint k = 0; k < 1024; ++k)
    {
        const float2 at = xy + u * way;
        const float2 chart = MeshChartPoint(at);
        float e;
        if (!MeshHeight(verts, chart, e))
            break;
        float3 d;
        float r2, L;
        PlanePoint(at, R, d, r2, L);
        const float3 q = RelativePosition(d, r2, L, R, camAltitude, e) - p;
        const float3 top = q + d * (TERRAIN_MAX_HEIGHT - e);
        horizon = max(horizon, dot(q, up) * rsqrt(dot(q, q)));
        rise = max(rise, dot(q, across));
        if (dot(top, up) * rsqrt(dot(top, top)) < max(horizon, lowerLimb) && dot(top, across) < rise)
            break;
        u += max(max(2.0 * max(faceParams.x, SquareRadius(chart)) / n, 0.25 * minU), HORIZON_STEP * u);
    }
    shadow = h + rise / max(1.0 - sinSun * sinSun, 1e-6);
    return asin(horizon);
}
#endif
#endif

// The share of the sun's disc above the horizon (rad), its mean over the pixel: sigma, the horizon's spread within it.
float SunAboveHorizon(float sinSun, float horizon, float sigma)
{
    return SpreadStep(-SUN_ANGULAR_RADIUS, SUN_ANGULAR_RADIUS, asin(clamp(sinSun, -1.0, 1.0)) - horizon, sigma);
}

// The share of the relief finer than the mesh that its own relief leaves in the sun: Smith's shadowing for slopes of
// deviation sigma along each axis (Beckmann's rational fit, Walter et al. 2007), the sun at cosine `cosine` from the
// mesh's surface. The mesh's march cannot see this relief; the light of a pixel is its mean over it.
float FinerReliefLit(float cosine, float sigma)
{
    const float a = max(cosine, 1e-4) / (1.41421356 * max(sigma, 1e-6) * sqrt(max(1.0 - cosine * cosine, 1e-8)));
    const float lambda = a < 1.6 ? (1.0 - 1.259 * a + 0.396 * a * a) / (3.535 * a + 2.181 * a * a) : 0.0;
    return 1.0 / (1.0 + lambda);
}

#endif
