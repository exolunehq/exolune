// The lunar pad's pressurised dome (Dome.h), generated from the vertex index: a clamshell of eight glazed shells, four a
// side, turning about one horizontal axis and nesting down onto a foot ring that stands on the pad's blast wall. Each
// shell is a rigid lune of a sphere: two edge beams, cross ribs, a diagrid of flat panes. Two bearing drums close the
// ends of the axis. The shells come down once the shuttle is sealed, before it lifts.
cbuffer DomeFrame : register(b0)
{
    float4x4 viewProj; // face-local frame, camera at the origin, as the scene's
    float4   centre;   // xyz: the sphere's centre on the foot plane, face-local from the camera (m); w: radius (m)
    float4   up;       // xyz: the pad's vertical, face-local; w: opening, 0 closed, 1 nested
    float4   axis;     // xyz: the shells' axis, horizontal, face-local; w: clock (s)
    float4   sun;      // xyz: direction to the Sun, face-local; w: the deck under the foot plane (m)
};
cbuffer DomeDraw : register(b1) { uint domePart; };

#define DOME_GLASS 0
#define DOME_BEAMS 1
#define DOME_RIBS  2
#define DOME_RING  3
#define DOME_DRUMS 4
#define DOME_SHADE 5 // the frame's shadow on the deck

static const uint DOME_SHELLS = 4;                  // a side
static const uint DOME_ALONG = 28, DOME_ACROSS = 4; // panes along a shell and across it
static const uint DOME_RIB_COUNT = DOME_ALONG / 2 + 1;
static const float DOME_PI = 3.14159265;
static const float DOME_STEP = 0.5 * DOME_PI / DOME_SHELLS; // a shell's share of the quarter turn
static const float DOME_REACH = 80.0 * DOME_PI / 180.0;     // the shells stop this far along the axis, at the drums
static const float DOME_LAP = 1.2 * DOME_PI / 180.0;        // an upper shell covers the top of the one below
static const float DOME_NEST = 0.26;                        // an upper shell passes outside the one below (m)
static const float DOME_BEAM = 0.24, DOME_BEAM_DEPTH = 0.5, DOME_RIB = 0.16, DOME_RIB_DEPTH = 0.32, DOME_BAR = 0.07;
static const float DOME_DECK_RADIUS = 12.3;
static const float3 DOME_REGOLITH = float3(0.145, 0.139, 0.132);

struct DomePoint
{
    float4 position : SV_POSITION;
    float3 pos      : POSITION0; // face-local from the camera (m)
    float3 normal   : NORMAL0;
    float4 uv       : TEXCOORD0; // by part
    nointerpolation uint3 id : TEXCOORD1; // shell, face, piece
};

// How far a shell has turned down: the top one first, then each carries the next.
float DomeTurn(uint k)
{
    const float travel = up.w * (DOME_SHELLS - 1) * DOME_STEP;
    return clamp(travel - (DOME_SHELLS - 1 - k) * DOME_STEP, 0.0, k * DOME_STEP);
}

float DomeShellRadius(uint k) { return centre.w + DOME_NEST * k; }

struct DomeSurface { float3 pos, radial, along, across; };

// A point of a shell: `across` from its lower edge (0) to its upper edge (1), `reach` along the axis (rad).
DomeSurface DomeShell(uint shell, float across, float reach)
{
    const uint k = shell % DOME_SHELLS;
    const float phi = lerp(k * DOME_STEP - (k ? DOME_LAP : 0.0), (k + 1) * DOME_STEP, across) - DomeTurn(k);
    const float3 side = cross(up.xyz, axis.xyz) * (shell < DOME_SHELLS ? 1.0 : -1.0);
    const float3 ring = cos(phi) * side + sin(phi) * up.xyz;
    DomeSurface s;
    s.radial = sin(reach) * axis.xyz + cos(reach) * ring;
    s.along = cos(reach) * axis.xyz - sin(reach) * ring;
    s.across = -sin(phi) * side + cos(phi) * up.xyz;
    s.pos = centre.xyz + DomeShellRadius(k) * s.radial;
    return s;
}

float DomeHash(float3 p)
{
    p = frac(p * float3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yzx + 33.33);
    return frac((p.x + p.y) * p.z);
}

// Distance to the nearest glazing bar of a shell's diagrid (m), at pane coordinates q.
float DomeBarDistance(float2 q, float reach, uint k, out float pane)
{
    const float2 cell = min(floor(q), float2(DOME_ALONG - 1, DOME_ACROSS - 1)), f = q - cell;
    const bool flip = (uint(cell.x) + uint(cell.y)) & 1;
    const float2 size = DomeShellRadius(k) * float2(2.0 * DOME_REACH / DOME_ALONG, cos(reach) * DOME_STEP / DOME_ACROSS);
    const float edge = min(min(f.x, 1.0 - f.x) * size.x, min(f.y, 1.0 - f.y) * size.y);
    const float split = flip ? f.x + f.y - 1.0 : f.x - f.y;
    pane = cell.x * 2.0 + cell.y * 131.0 + (split > 0.0 ? 1.0 : 0.0);
    return min(edge, abs(split) * size.x * size.y / length(size));
}
