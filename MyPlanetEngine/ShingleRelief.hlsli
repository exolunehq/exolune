// Signed height of a resolved marine cobble bed, in metres above its supporting terrain.
#ifndef SHINGLE_RELIEF_HLSLI
#define SHINGLE_RELIEF_HLSLI
#include "Materials.hlsli"
#include "BeachSediment.hlsli"
#include "ShoreVegetation.hlsli"

float ExposedShingle(float deposit, float snow, float inlandWater, float elevation)
{
    return deposit * (1.0 - snow) * (1.0 - inlandWater) * smoothstep(0.015, 0.18, elevation)
         * (1.0 - smoothstep(BEACH_ROOT_LIMIT - 0.6, BEACH_ROOT_LIMIT, elevation));
}

float ShingleMeshHeight(float3 q, float elevation, float3 up, float3 decision, float3 shoreNormal,
                       float2 geology, float inlandWater, float cell)
{
    const float maxCell = 0.24;
    [branch] if (((uint)detailAnchor.w & SHINGLE_RELIEF_FLAG) == 0u || ((uint)taa.z & BEACH_MATERIAL_FLAG) == 0u || TEXTURE_DETAIL <= 0.0 ||
                 cell >= maxCell || elevation <= 0.0 || elevation >= BEACH_ROOT_LIMIT || inlandWater >= 1.0)
        return 0.0;
    [branch] if (BeachSedimentSupply(geology.x, geology.y).y <= 0.001)
        return 0.0;

    // Evaluate the parent beach with its decision normals. Pebble slopes must not reclassify their own bed.
    const float3 planetUp = up.x * faceX.xyz + up.y * faceY.xyz + up.z * faceZ.xyz;
    const float3 north = float3(faceX.y, faceY.y, faceZ.y);
    const float3 pole = north - planetUp.y * up;
    const float3 poleward = (planetUp.y < 0.0 ? -1.0 : 1.0) * pole * rsqrt(max(dot(pole, pole), 1e-12));
    gMaterialTextures = 0.0;
    gHeightBlend = 0.0;
    gCellSize = cell;
    const Materials m = GroundMaterials(q, elevation, up, decision, shoreNormal, planetUp.y, poleward,
                                        log2(cell), 0.0, 0.0, 0.0, 0.0, 0.0, geology.x);
    const float grade = SlopeOf(dot(shoreNormal, up));
    const ShoreHabitat shore = ShoreAt(m, elevation, grade, 0.0, planetUp);
    const float sediment = BeachSedimentMix(geology.x, geology.y, m.local.y, m.sandyShore.w, grade).y;
    const float cover = ExposedShingle(MarineSedimentCover(m, shore) * sediment, m.snow, inlandWater, elevation);
    [branch] if (cover <= 0.001) return 0.0;

    // Sample the colour map's very same tile transform. A two-cell footprint prefilters the moving grid.
    // The finer grit stays in the material. The last mip is its measured mean, i.e. zero net lift.
    const float tile = TILES[MATERIAL_COBBLE];
    const float lod = clamp(MATERIAL_LAST_MIP + log2(2.0 * cell / tile), 0.0, MATERIAL_LAST_MIP);
    const float3 normalP = decision.x * faceX.xyz + decision.y * faceY.xyz + decision.z * faceZ.xyz;
    const float coarse = ((uint)detailAnchor.w & SHINGLE_SORTING_FLAG) != 0u ?
        ShingleCoarseShare(q - planetUp * elevation, elevation, m.sandyShore.x, m.sandyShore.y, log2(cell)) : -1.0;
    const float angle = coarse < 0.0 ? 8.0 * m.regional.x : 0.0;
    const float height = GeneratedTextureOriented(MATERIAL_COBBLE, tile, MATERIAL_FINE + MATERIAL_SCREE,
        q, 0.0, 0.0, normalP, planetUp, angle, false, false, lod, ShingleSizeRange(coarse)).relief;
    const float resolved = 1.0 - smoothstep(0.07, maxCell, cell);
    return ShingleSurfaceHeight(height, coarse) * cover * resolved;
}
#endif
