// The thrown water in the picture: SurfSplat.hlsl's sums, lit as white water that shades itself.
#include "AmbientParticles.hlsli"
#include "SurfDrop.hlsli"
StructuredBuffer<uint> sums : register(t54);
static uint2 surfSize;
float3 Block(int2 p, uint level) { // mist, its distance times it, all the water: in pixels covered
    const uint2 n = SurfBlocks(surfSize, level);
    const uint a = SurfFirst(surfSize, level) + 3 * (clamp(p.y, 0, (int)n.y - 1) * n.x + clamp(p.x, 0, (int)n.x - 1));
    return float3(sums[a] / SURF_COVER, sums[a + 1] / SURF_FAR, sums[a + 2] / SURF_COVER);
}
float3 Blocks(float2 at, uint level) { // a cubic B-spline: no block shows
    const float2 q = at - 0.5, b = floor(q), f = q - b;
    const float2 w0 = (1.0 - f) * (1.0 - f) * (1.0 - f) / 6.0, w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0,
                 w3 = f * f * f / 6.0, w2 = 1.0 - w0 - w1 - w3;
    const float2 w[4] = { w0, w1, w2, w3 };
    float3 sum = 0.0;
    [unroll] for (int j = 0; j < 4; ++j) [unroll] for (int i = 0; i < 4; ++i) sum += w[i].x * w[j].y * Block((int2)b + int2(i - 1, j - 1), level);
    return sum;
}
float All(float2 pixel) { // at every level
    float sum = 0.0;
    [unroll] for (uint l = 0; l < SURF_LEVELS; ++l) {
        const float2 q = pixel / (4u << (2u * l)) - 0.5, b = floor(q), f = q - b; const int2 i = (int2)b;
        sum += lerp(lerp(Block(i, l).z, Block(i + int2(1, 0), l).z, f.x), lerp(Block(i + int2(0, 1), l).z, Block(i + int2(1, 1), l).z, f.x), f.y);
    }
    return sum;
}
float4 SprayPS(float4 position : SV_POSITION) : SV_TARGET0 {
    sceneDepthTex.GetDimensions(surfSize.x, surfSize.y);
    const uint2 p = (uint2)position.xy;
    const uint a = 2 * (p.y * surfSize.x + p.x);
    const float2 fine = float2(sums[a] / SURF_COVER, sums[a + 1] / SURF_FAR);
    // Most of the picture holds no water: the blocks around say so.
    float any1 = fine.x + All(position.xy);
    [unroll] for (uint k = 0; k < SURF_LEVELS; ++k) {
        const int2 c = (int2)floor(position.xy / (4u << (2u * k)) - 0.5);
        any1 += Block(c - 1, k).z + Block(c + 2, k).z + Block(c + int2(2, -1), k).z + Block(c + int2(-1, 2), k).z;
    }
    [branch] if (any1 <= 0.0) discard;
    const float sceneZ = 0.05 / max(sceneDepthTex.Load(int3(p, 0)), 1e-7);
    float3 block = 0.0; // the mist before the ground, its distance times it, all the water
    [unroll] for (uint l = 0; l < SURF_LEVELS; ++l) {
        const float3 b = Blocks(position.xy / (4u << (2u * l)), l);
        const float seen = smoothstep(-0.3, 0.8, sceneZ - b.y / max(b.x, 1e-6));
        block += float3(b.xy * seen, b.z);
    }
    if (fine.x + block.x < 0.003) discard;
    const float mistZ = block.y / max(block.x, 1e-5);
    const float mist = block.x;
    const float cover = fine.x + mist;
    const float alpha = 1.0 - exp(-cover);
    if (alpha < 0.003) discard;
    const float z = (fine.y + mist * mistZ) / cover;
    const float2 ndc = float2(position.x / surfSize.x * 2.0 - 1.0, 1.0 - position.y / surfSize.y * 2.0);
    const float3 centre = z * (camForward.xyz + ndc.x * camRight.w * camRight.xyz + ndc.y * camUp.w * camUp.xyz);

    const float3 toCentre = centre + float3(camPlane.xy, faceParams.y + faceParams.z);
    const float3 up = normalize(toCentre), sun = lightDir.xyz, view = normalize(centre);
    const float3 planetUp = normalize(up.x * faceX.xyz + up.y * faceY.xyz + up.z * faceZ.xyz);
    const float above = max(length(toCentre) - faceParams.y, 0.0), muS = dot(up, sun), ground = RegionalGround(planetUp);
    GroundSample g;
    const bool land = SampleParticleGround(centre, up, g);
    const float cloudSun = saturate(ambientWeather.w), precipitation = max(ambientWeather.x, ambientWeather.y);
    const float2 shadow = SampleFoliageShadow(centre, up, sun, true);
    const float sunSeen = (land ? smoothstep(-8.0, -0.5, above - g.shadowHeight) : 1.0) * lerp(1.0, shadow.x, shadow.y)
                        * cloudSun * (1.0 - 0.78 * precipitation);
    const float3 beam = SUN_ILLUMINANCE * SunTransmittance(above / 1000.0, muS, ground) * smoothstep(-0.02, 0.08, muS) * sunSeen;
    const float3 sky = SkyIrradiance(above / 1000.0, muS, ground) * lerp(0.55, 1.0, land ? g.skyVis : 1.0);

    // Water between this and the sun, read on the screen: a burst has a lit side, a dark side and folds.
    const float2 toSun = float2(dot(sun, camRight.xyz), -dot(sun, camUp.xyz));
    const float metre = 1.0 / (z * taa.w); // pixels
    float between = 0.0;
    [unroll] for (int i = 0; i < 4; ++i) between += All(position.xy + toSun * metre * (0.25 * exp2((float)i))) * (0.4 / exp2((float)i) + 0.1);
    const float cosine = saturate(dot(view, sun));
    // Light goes through thin water towards the eye, and wanders inside the thick.
    const float through = (0.18 + 0.92 / (1.0 + 0.45 * between)) * (1.0 + (1.2 * pow(cosine, 3.0) + 1.5 * pow(cosine, 9.0)) * exp(-0.5 * cover));
    const float open = lerp(1.0, 0.55, 1.0 - exp(-0.3 * block.z));
    const float3 radiance = float3(0.87, 0.93, 0.97) / PI * (beam * through * 0.80 + sky * open);
    return float4(radiance, alpha);
}
