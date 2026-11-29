#include "Dome.hlsli"

static const float2 corners[6] = { {0,0}, {1,0}, {1,1}, {0,0}, {1,1}, {0,1} };
static const float2 turned[6]  = { {0,0}, {1,0}, {0,1}, {1,0}, {1,1}, {0,1} }; // the other diagonal

DomePoint VSMain(uint v : SV_VertexID)
{
    DomePoint o;
    o.uv = 0.0;
    o.id = 0;
    o.normal = up.xyz;
    float3 p = centre.xyz;
    const float3 side = cross(up.xyz, axis.xyz);
    if (domePart == DOME_GLASS)
    {
        const uint per = DOME_ALONG * DOME_ACROSS * 6, shell = v / per, cell = (v % per) / 6;
        const uint i = cell % DOME_ALONG, j = cell / DOME_ALONG;
        const float2 q = float2(i, j) + (((i + j) & 1) ? turned[v % 6] : corners[v % 6]);
        const float reach = lerp(-DOME_REACH, DOME_REACH, q.x / DOME_ALONG);
        const DomeSurface s = DomeShell(shell, q.y / DOME_ACROSS, reach);
        p = s.pos;
        o.normal = s.radial;
        o.uv = float4(q, reach, 0.0);
        o.id.x = shell;
    }
    else if (domePart == DOME_BEAMS)
    {
        // A box along each long edge of a shell, inside the panes: its inner face and its two sides.
        const uint per = DOME_ALONG * 18, shell = v / (2 * per), edge = (v / per) % 2, r = v % per;
        const uint face = (r % 18) / 6;
        const float2 q = corners[r % 6];
        const float reach = lerp(-DOME_REACH, DOME_REACH, (r / 18 + q.x) / DOME_ALONG);
        const DomeSurface s = DomeShell(shell, edge, reach);
        const float inward = edge ? -1.0 : 1.0;
        const float t = face == 0 ? q.y * DOME_BEAM : face == 1 ? 0.0 : DOME_BEAM;
        const float d = face == 0 ? DOME_BEAM_DEPTH : lerp(0.03, DOME_BEAM_DEPTH, q.y);
        p = s.pos + s.across * (inward * t) - s.radial * d;
        o.normal = face == 0 ? -s.radial : s.across * (face == 1 ? -inward : inward);
        o.uv = float4(reach * centre.w, t, d, edge);
        o.id = uint3(shell, face, edge);
    }
    else if (domePart == DOME_RIBS)
    {
        // A rib across the shell at every second row of panes, and one at each end.
        const uint perRib = DOME_ACROSS * 18, shell = v / (perRib * DOME_RIB_COUNT), rib = (v / perRib) % DOME_RIB_COUNT, r = v % perRib;
        const uint face = (r % 18) / 6;
        const float2 q = corners[r % 6];
        const float across = (r / 18 + q.x) / DOME_ACROSS;
        const DomeSurface s = DomeShell(shell, across, lerp(-DOME_REACH, DOME_REACH, rib * 2.0 / DOME_ALONG));
        const bool end = rib == 0 || rib == DOME_RIB_COUNT - 1;
        const float w = end ? 2.0 * DOME_RIB : DOME_RIB, shift = rib == 0 ? 0.5 * w : rib == DOME_RIB_COUNT - 1 ? -0.5 * w : 0.0;
        const float t = (face == 0 ? q.y - 0.5 : face == 1 ? -0.5 : 0.5) * w + shift;
        const float d = face == 0 ? DOME_RIB_DEPTH : lerp(0.03, DOME_RIB_DEPTH, q.y);
        p = s.pos + s.along * t - s.radial * d;
        o.normal = face == 0 ? -s.radial : s.along * (face == 1 ? -1.0 : 1.0);
        o.uv = float4(across, t, d, end ? 1.0 : 0.0);
        o.id = uint3(shell, face, rib);
    }
    else if (domePart == DOME_RING)
    {
        // The foot ring on the blast wall: its inner wall, its top and its outer wall.
        const uint step = v / 18, face = (v % 18) / 6;
        const float2 q = corners[v % 6];
        const float turn = (step + q.x) / 96.0 * 2.0 * DOME_PI;
        const float3 out3 = cos(turn) * axis.xyz + sin(turn) * side;
        const float inner = centre.w - 0.45, outer = centre.w + DOME_NEST * DOME_SHELLS + 0.1, low = -1.2, top = 0.14;
        const float radius = face == 0 ? inner : face == 1 ? lerp(inner, outer, q.y) : outer;
        const float height = face == 0 ? lerp(low, top, q.y) : face == 1 ? top : lerp(top, low, q.y);
        p = centre.xyz + out3 * radius + up.xyz * height;
        o.normal = face == 0 ? -out3 : face == 1 ? up.xyz : out3;
        o.uv = float4(turn, height, radius - inner, 0.0);
        o.id.y = face;
    }
    else if (domePart == DOME_DRUMS)
    {
        // A bearing drum at each end of the axis: its side, the cap towards the pad and the cap outside.
        const uint end = v / 288, r = v % 288, step = r / 12, piece = r % 12;
        const float3 a = axis.xyz * (end ? -1.0 : 1.0);
        const float near = centre.w * sin(DOME_REACH) - 0.7, far = centre.w + 1.15, radius = 3.35;
        float turn = step / 24.0 * 2.0 * DOME_PI, along = near, rho = radius;
        uint face = 0;
        if (piece < 6) { const float2 q = corners[piece]; turn += q.x / 24.0 * 2.0 * DOME_PI; along = lerp(near, far, q.y); }
        else
        {
            face = piece < 9 ? 1 : 2;
            const uint c = piece % 3;
            turn += (c == 1 ? 1.0 : 0.0) / 24.0 * 2.0 * DOME_PI;
            rho = c == 2 ? 0.0 : radius;
            along = face == 1 ? near : far;
        }
        const float3 out3 = cos(turn) * up.xyz + sin(turn) * side;
        p = centre.xyz + a * along + out3 * rho;
        o.normal = face == 0 ? out3 : face == 1 ? -a : a;
        o.uv = float4(turn, face == 0 ? along - near : rho, 0.0, 0.0);
        o.id = uint3(end, face, 0);
    }
    else
    {
        // The deck inside the blast wall, to carry the frame's shadow.
        const uint step = v / 3, c = v % 3;
        const float turn = (step + (c == 1 ? 1.0 : 0.0)) / 48.0 * 2.0 * DOME_PI;
        p = centre.xyz - up.xyz * (sun.w - 0.06) + (c == 2 ? 0.0 : DOME_DECK_RADIUS) * (cos(turn) * axis.xyz + sin(turn) * side);
    }
    o.pos = p;
    o.position = mul(float4(p, 1.0), viewProj);
    return o;
}
