#include "Planet.hlsli"
#define RELIEF_PIXEL
#include "Noise.hlsli"
#include "TerrainCornice.hlsli"
#include "TerrainCorniceTess.hlsli"
#if TERRAIN_FOLD_REVIEW
#include "TerrainFoldAtlas.hlsli"
#endif

[domain("tri")]
PSInput DSMain(CorniceFactors factors, float3 b : SV_DomainLocation, const OutputPatch<PSInput, 3> patch)
{
    // For flat or already resolved triangles this preserves the original clip
    // coordinates bit for bit, including at the join with ordinary triangles.
    const float3 refine = float3(CorniceRefinement(patch[0]), CorniceRefinement(patch[1]), CorniceRefinement(patch[2]));
    precise float share = b.x * refine.x + b.y * refine.y + b.z * refine.z;
    if (share == 0.0)
    {
#if TERRAIN_FOLD_REVIEW
        if (b.x == 1.0 && patch[0].folded == 0.0) return patch[0];
        if (b.y == 1.0 && patch[1].folded == 0.0) return patch[1];
        if (b.z == 1.0 && patch[2].folded == 0.0) return patch[2];
#else
        if (b.x == 1.0) return patch[0];
        if (b.y == 1.0) return patch[1];
        if (b.z == 1.0) return patch[2];
#endif
    }

    // Triangular interpolation retains the actual diagonal of the parent cell.
    // Precise sums make the two nonzero terms on a shared edge independent of
    // its orientation in each patch and of multiply-add contraction.
    precise PSInput o;
#define BARY(member) o.member = b.x * patch[0].member + b.y * patch[1].member + b.z * patch[2].member
    BARY(pos);       BARY(position); BARY(dir);     BARY(elevation); BARY(normal);
    BARY(chart);     BARY(corner);   BARY(geology); BARY(slopeSpread);
    BARY(decision);  BARY(shore);    BARY(seaParam); BARY(seaHeight);
    BARY(water);     BARY(inland);   BARY(horizon); BARY(cellSize); BARY(cornice); BARY(shingleHeight);
#if TERRAIN_FOLD_REVIEW
    BARY(folded); BARY(foldParent);
#endif
#undef BARY

#if TERRAIN_FOLD_REVIEW
    if (o.folded>0) {
        const float3 baseline=o.pos-o.foldParent.xyz;
        float weight; float3 oriented;
        const float3 delta=FoldDelta(o.dir,o.foldParent.w,baseline,weight,oriented);
        // A shared edge sees only its two endpoint weights. Preserve both the
        // exact control corners and the untouched side of a dry/wet boundary.
        const float support=smoothstep(0.0,.22,o.folded);
        o.pos+=support*(delta-o.foldParent.xyz);
        o.elevation+=support*(o.foldParent.w+dot(delta,o.dir)-o.elevation);
        const float3 shading=lerp(o.normal,oriented,support*weight);
        if(dot(shading,shading)>1e-12) o.normal=normalize(shading);
        o.position=mul(float4(o.pos,1),viewProj);
        return o;
    }
#endif
    [branch] if (share > 0.0 && o.cornice.x > 0.0)
    {
        // Recover the unit direction just as TerrainAt does. The face basis is
        // relative to the double-precision nadir, not a rounded planet position.
        const float2 xy = (o.pos.xy + camPlane.xy) / (faceParams.y + o.elevation);
        const float r2 = dot(xy, xy);
        const float dz = -r2 / (1.0 + sqrt(max(0.0, 1.0 - r2)));
        const double3 direction = nadir.xyz + (double3)(xy.x * faceX.xyz + xy.y * faceY.xyz + dz * faceZ.xyz);
        const float base = o.elevation - o.cornice.z;
        const float step = o.cellSize / (1.0 + 4.0 * share);
        const float target = o.cornice.x * CorniceHeight(direction, base, o.cornice.y, step);
        // A parent triangle can straddle the waterline although one dry corner
        // carries a bed. Preserve its original raster surface on water.
        const float dry = smoothstep(0.0, 2.0, base) * (1.0 - smoothstep(0.0, 0.01, o.inland.x));
        const float offset = dry * share * (target - o.cornice.z);
        o.cornice.w = offset;
        o.pos += normalize(o.dir) * offset;
        o.elevation += offset;
        o.position = mul(float4(o.pos, 1.0), viewProj);
    }
    return o;
}
