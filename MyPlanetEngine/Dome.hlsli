// The lunar pad's pressurised clamshell dome (Dome.h), generated from the vertex index: eight glazed
// Direction B titanium-framed shells, four a side, telescoping about one horizontal axis onto a bolted
// foot ring seated dead-flush on the pad's parapet crown. Two multi-stage armored hydraulic trunnion
// drums with dual amber warning strobes close the ends of the axis.
#include "IncidentMeter.hlsli"
cbuffer DomeFrame : register(b0)
{
    float4x4 viewProj; // face-local frame, camera at the origin, as the scene's
    float4   centre;   // xyz: foot-plane centre on pad parapet crown, face-local from camera (m); w: radius (m)
    float4   up;       // xyz: pad vertical, face-local; w: eased opening, 0 closed, 1 nested
    float4   axis;     // xyz: shells' horizontal axis, face-local; w: clock (s)
    float4   sun;      // xyz: direction to the Sun, face-local; w: deck depth under foot plane (m)
    float4   irradiance; // x visible solar flux, y planetshine
    float4   state;    // x: signed motion dir (-1..+1), y: pressurised [0..1], z: raw open [0..1], w: vapor plume [0..1]
};
cbuffer DomeDraw : register(b1) { uint domePart; };

#define DOME_GLASS 0
#define DOME_BEAMS 1
#define DOME_RIBS  2
#define DOME_RING  3
#define DOME_DRUMS 4
#define DOME_SHADE 5 // the frame's shadow on the deck
#define DOME_PLUME 6 // animated apex depressurisation vapor plume

static const uint DOME_SHELLS = 4;                  // per side
static const uint DOME_ALONG = 28, DOME_ACROSS = 4; // panes along a shell and across it
static const uint DOME_RIB_COUNT = DOME_ALONG / 2 + 1;
static const float DOME_PI = 3.14159265;
static const float DOME_STEP = 0.5 * DOME_PI / DOME_SHELLS; // a shell's share of the quarter turn (22.5 deg)
static const float DOME_REACH = 80.0 * DOME_PI / 180.0;     // shells terminate at the trunnion drums
static const float DOME_LAP = 1.2 * DOME_PI / 180.0;        // upper shell weather-lap over lower shell
static const float DOME_NEST = 0.26;                        // radial tier step between telescoping shells (m)
static const float DOME_PIVOT_Z = 0.52;                     // hinge axis height above parapet seat plane (m)
static const float DOME_BEAM = 0.26, DOME_RIB = 0.16, DOME_BAR = 0.074;
static const float DOME_DECK_RADIUS = 12.6;
static const float3 DOME_REGOLITH = float3(0.145, 0.139, 0.132);

struct DomePoint
{
    float4 position : SV_POSITION;
    float3 pos      : POSITION0; // face-local from the camera (m)
    float3 normal   : NORMAL0;
    float4 uv       : TEXCOORD0; // by part
    nointerpolation uint3 id : TEXCOORD1; // shell/end, face/subpart, piece
};

// Pivot centre of the clamshell sphere & bearing drums, raised onto the foot ring's track deck so no
// shell or bearing housing ever protrudes below the pad parapet crown (Z_foot - 0.10 m).
float PadGain(){return PracticalGain(IncidentExposure(DOME_PI*(irradiance.x+irradiance.y)));}
float3 DomePivot() { return centre.xyz + up.xyz * DOME_PIVOT_Z; }

// Scale drum outer radius cleanly with dome radius so all 4 tiers nest inside the armored housing.
float DomeDrumRadius() { return centre.w * cos(DOME_REACH) + 0.46; }

// Shell inner beam/rib depths fit strictly inside DOME_NEST = 0.26 m on tiers k >= 1 (zero nesting clip).
float DomeBeamDepth(uint k) { return k == 0u ? 0.34 : 0.215; }
float DomeRibDepth(uint k)  { return k == 0u ? 0.24 : 0.190; }

// How far shell k has turned down: the top tier turns first and carries each tier below, clamping its
// lower edge dead-flush at phi = 0 on the foot ring's track deck (never dipping below Z_pivot).
float DomeTurn(uint k)
{
    const float maxTurn = max(0.0, float(k) * DOME_STEP - (k > 0u ? DOME_LAP : 0.0));
    const float travel = up.w * (float(DOME_SHELLS - 1u) * DOME_STEP);
    return clamp(travel - float(DOME_SHELLS - 1u - k) * DOME_STEP, 0.0, maxTurn);
}

float DomeShellRadius(uint k) { return centre.w + DOME_NEST * float(k); }

struct DomeSurface { float3 pos, radial, along, across; };

// A point on shell `shell`: `across` from lower edge (0) to upper edge (1), `reach` along axis (rad).
DomeSurface DomeShell(uint shell, float across, float reach)
{
    const uint k = shell % DOME_SHELLS;
    const float phi = lerp(float(k) * DOME_STEP - (k > 0u ? DOME_LAP : 0.0), float(k + 1u) * DOME_STEP, across) - DomeTurn(k);
    const float3 side = cross(up.xyz, axis.xyz) * (shell < DOME_SHELLS ? 1.0 : -1.0);
    const float3 ring = cos(phi) * side + sin(phi) * up.xyz;
    DomeSurface s;
    s.radial = sin(reach) * axis.xyz + cos(reach) * ring;
    s.along = cos(reach) * axis.xyz - sin(reach) * ring;
    s.across = -sin(phi) * side + cos(phi) * up.xyz;
    s.pos = DomePivot() + DomeShellRadius(k) * s.radial;
    return s;
}

float DomeHash(float3 p)
{
    p = frac(p * float3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yzx + 33.33);
    return frac((p.x + p.y) * p.z);
}

float DomeNoise2(float2 p)
{
    const float2 i = floor(p), f = frac(p);
    const float2 u = f * f * (3.0 - 2.0 * f);
    const float a = DomeHash(float3(i, 1.3));
    const float b = DomeHash(float3(i + float2(1.0, 0.0), 1.3));
    const float c = DomeHash(float3(i + float2(0.0, 1.0), 1.3));
    const float d = DomeHash(float3(i + float2(1.0, 1.0), 1.3));
    return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
}

// Distance to nearest glazing bar (m) AND nearest geodesic node vertex (m) at pane coordinates q.
float DomeBarDistance(float2 q, float reach, uint k, out float pane, out float nodeDist)
{
    const float2 cell = min(floor(q), float2(DOME_ALONG - 1, DOME_ACROSS - 1)), f = q - cell;
    const bool flip = ((uint(cell.x) + uint(cell.y)) & 1u) != 0u;
    const float2 size = DomeShellRadius(k) * float2(2.0 * DOME_REACH / float(DOME_ALONG), cos(reach) * DOME_STEP / float(DOME_ACROSS));
    const float dx = min(f.x, 1.0 - f.x) * size.x;
    const float dy = min(f.y, 1.0 - f.y) * size.y;
    const float edge = min(dx, dy);
    const float split = flip ? f.x + f.y - 1.0 : f.x - f.y;
    pane = cell.x * 2.0 + cell.y * 131.0 + (split > 0.0 ? 1.0 : 0.0);
    nodeDist = length(float2(dx, dy));
    return min(edge, abs(split) * size.x * size.y / max(length(size), 1e-4));
}
