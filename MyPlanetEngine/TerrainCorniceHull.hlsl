#include "Planet.hlsli"
#include "TerrainCorniceTess.hlsli"

CorniceFactors CorniceEdges(InputPatch<PSInput, 3> patch)
{
    CorniceFactors f = (CorniceFactors)0;
    // Match the rasterizer's NaN vertex rejection. Test the expanded clip bounds
    // as well: the terrain compute keeps a wider stencil for horizons and normals.
    [unroll] for (uint i = 0; i < 3; ++i)
        if ((asuint(patch[i].pos.x) & 0x7fffffffu) > 0x7f800000u) return f;
    const float4 a = patch[0].position, b = patch[1].position, c = patch[2].position;
    // A maximum difference of 0.96 m between the interpolated and new bed at
    // 60 degrees FOV. Convert the radial bound to x/y clip units plus clip w.
    const float2 margin = 0.96 * (1.0 + rcp(float2(camRight.w, camUp.w)));
    if (any(min(min(a.xy-a.w, b.xy-b.w), c.xy-c.w) > margin)
     || any(min(min(-a.xy-a.w, -b.xy-b.w), -c.xy-c.w) > margin)) return f;
    const float3 demand = 1.0 + 4.0 * float3(CorniceRefinement(patch[0]),
        CorniceRefinement(patch[1]), CorniceRefinement(patch[2]));
    f.edge[0] = max(demand.y, demand.z);
    f.edge[1] = max(demand.z, demand.x);
    f.edge[2] = max(demand.x, demand.y);
    f.inside = max(f.edge[0], f.edge[1]);
    return f;
}

[domain("tri")]
[partitioning("fractional_odd")]
[outputtopology("triangle_cw")]
[outputcontrolpoints(3)]
[patchconstantfunc("CorniceEdges")]
[maxtessfactor(5.0)]
PSInput HSMain(InputPatch<PSInput, 3> patch, uint i : SV_OutputControlPointID)
{
    return patch[i];
}
