#include "PlanetFoliageMeshPixel.hlsl"

// Dedicated depth-only pass for near foliage meshes: identical alpha/dither rejection to PSMain,
// with zero bark noise, zero normal/mask texture fetches, and zero lighting.
void PSDepthOnly(VOut i) {
    const float2 duvdx = ddx(i.uv), duvdy = ddy(i.uv);
    const ObjectInstance o = plants[i.instance];
    if (i.lodCoverage.x > 0.0 || i.lodCoverage.y < 1.0) {
        const float r = FoliageCoverageSample(i.position.xy, o.seed, 1u);
        if (r < i.lodCoverage.x || r >= i.lodCoverage.y) discard;
    }
    const uint material = min((uint)i.material, materialCount - 1);
    const float3 uv = float3(i.uv, material);
    const float alpha = meshColour.SampleGrad(meshAnisotropicWrap, uv, duvdx, duvdy).a * i.tint.a;
    const float alphaWidth = max(fwidth(alpha), 1e-3);
    if ((flags & GROUND_FLOWER_FLAG) != 0u && FlowerClosed(o.axisY.y) && FlowerOrganHidden(i.uv.x, i.uv.y)) discard;
    ClipCrownAdmission(i.position.xy, o);
    Transition(i.position.xy, o, true);
    ClipFoliageCoverage(i.position.xy, saturate((alpha - 0.5) / alphaWidth + 0.5), o);
    if (taa.y > 0.5 && taa.y <= 24.5 && abs(taa.y - 13.0) >= 0.5 && abs(taa.y - 18.0) >= 0.5) discard;
}
