#include "Trail.hlsli"

TrailPoint VSMain(uint v : SV_VertexID)
{
    static const float2 corners[6] = { {0,-1}, {1,-1}, {1,1}, {0,-1}, {1,1}, {0,1} };
    const uint count = (uint)up.w, i = min(v / 6 + (uint)corners[v % 6].x, count - 1);
    const float across = corners[v % 6].y;
    // Neighbouring segments share their ends: one tangent and one width per point, no seam.
    const float3 here = point4[i].xyz, before = point4[max(i, 1u) - 1].xyz, after = point4[min(i + 1, count - 1)].xyz;
    const float3 tangent = normalize(after - before + float3(1e-4, 0, 0));
    float3 side = cross(tangent, normalize(here));
    side = length(side) > 1e-3 ? normalize(side) : normalize(cross(tangent, up.xyz));
    TrailPoint o;
    o.pos = here + side * (across * 2.0 * point4[i].w);
    o.side = side;
    o.uv = float4(across * 2.0, state[i].y, state[i].x, point4[i].w);
    o.position = mul(float4(o.pos, 1.0), viewProj);
    return o;
}
