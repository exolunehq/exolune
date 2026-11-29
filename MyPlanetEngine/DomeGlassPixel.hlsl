#include "Dome.hlsli"

// The dome's panes and the frame's shadow on the deck, over the ship's optical overlay: rgb is added to the scene,
// alpha is what the scene keeps. Light is in the scene's units: a white face square to the Sun has radiance 1.

float Bar(float metres, float half, float spread) { return saturate((half - metres) / max(spread, 1e-4) + 0.5) * min(1.0, 2.0 * half / max(spread, 1e-4)); }

// How much of the Sun the frame hides at a point of the deck: the ray to the Sun meets the sphere, each shell is asked
// for its beams, ribs and glazing bars there, blurred by the Sun's half degree.
float FrameShadow(float3 fromCentre, float3 toSun, out float glazed)
{
    glazed = 0.0;
    const float b = dot(fromCentre, toSun), c = dot(fromCentre, fromCentre) - centre.w * centre.w;
    const float t = -b + sqrt(max(b * b - c, 0.0));
    const float3 hit = normalize(fromCentre + toSun * t);
    const float3 side = cross(up.xyz, axis.xyz);
    if (dot(hit, up.xyz) <= 0.0) return 0.0;
    const float reach = asin(clamp(dot(hit, axis.xyz), -1.0, 1.0)), spread = 0.0093 * t;
    float turn = atan2(dot(hit, up.xyz), dot(hit, side)); // 0 at the foot on one side, pi on the other
    float shade = 0.0;
    if (abs(reach) > DOME_REACH) return 1.0; // a drum
    for (uint shell = 0; shell < 2 * DOME_SHELLS; ++shell)
    {
        const uint k = shell % DOME_SHELLS;
        const float phi = shell < DOME_SHELLS ? turn : DOME_PI - turn;
        const float low = k * DOME_STEP - (k ? DOME_LAP : 0.0) - DomeTurn(k), high = (k + 1) * DOME_STEP - DomeTurn(k);
        if (phi < low || phi > high) continue;
        glazed = 1.0;
        const float across = (phi - low) / (high - low), width = DomeShellRadius(k) * cos(reach) * (high - low);
        const float2 q = float2((reach + DOME_REACH) / (2.0 * DOME_REACH) * DOME_ALONG, across * DOME_ACROSS);
        float pane;
        const float bar = DomeBarDistance(q, reach, k, pane);
        const float row = DomeShellRadius(k) * 2.0 * DOME_REACH / DOME_ALONG;
        const float rib = abs(frac(q.x * 0.5 + 0.5) - 0.5) * 2.0 * row;
        const float beam = min(across, 1.0 - across) * width - 0.5 * DOME_BEAM;
        shade = max(shade, max(Bar(beam, 0.5 * DOME_BEAM, spread), max(Bar(rib, 0.5 * DOME_RIB, spread), Bar(bar, 0.5 * DOME_BAR, spread))));
    }
    return shade;
}

float4 PSMain(DomePoint input) : SV_TARGET
{
    const float3 v = normalize(-input.pos), toSun = normalize(sun.xyz), u = up.xyz;
    if (domePart == DOME_SHADE)
    {
        float glazed;
        const float shade = FrameShadow(input.pos - centre.xyz, toSun, glazed);
        return float4(0.0, 0.0, 0.0, (1.0 - 0.9 * shade) * (1.0 - 0.06 * glazed));
    }

    const uint shell = input.id.x, k = shell % DOME_SHELLS;
    float pane;
    const float bar = DomeBarDistance(input.uv.xy, input.uv.z, k, pane);
    const float pixel = max(0.7 * length(fwidth(input.pos)), 1e-4);
    const float mullion = Bar(bar, 0.5 * DOME_BAR, pixel);

    // Each pane is flat and sits a little differently in its frame: it mirrors the Sun and the ground on its own.
    const float2 jitter = float2(DomeHash(float3(pane, shell, 1.0)), DomeHash(float3(pane, shell, 7.0))) - 0.5;
    float3 n = normalize(cross(ddx(input.pos), ddy(input.pos)));
    if (dot(n, input.normal) < 0.0) n = -n;
    const float3 across = normalize(cross(n, u));
    n = normalize(n + 0.014 * (jitter.x * across + jitter.y * cross(n, across)));
    const float3 facing = dot(n, v) > 0.0 ? n : -n;
    const float nv = saturate(dot(facing, v)), single = 0.04 + 0.96 * pow(1.0 - nv, 5.0), fresnel = 2.0 * single / (1.0 + single);
    const float3 r = reflect(-v, facing);
    const float muS = saturate(dot(u, toSun)), rs = saturate(dot(r, toSun));
    const float3 ground = DOME_REGOLITH * muS;
    // Below the horizon the pane mirrors the lit regolith; above it, a black sky and the frame's own floodlit steel.
    const float3 mirrored = ground * smoothstep(0.03, -0.12, dot(r, u)) + float3(0.030, 0.027, 0.022);
    const float glint = pow(rs, 2600.0) * 420.0 + pow(rs, 180.0) * 2.5 + pow(rs, 20.0) * 0.45; // the disc, its halo, the dusty pane's glare
    // Dust: a thin film everywhere, thicker towards the foot, scattering the Sun forwards and lit from its own side.
    const float height = dot(input.pos - centre.xyz, u);
    const float dust = (0.035 + 0.16 * smoothstep(3.2, 0.1, height)) * (1.0 + 0.6 * jitter.x);
    const float sunward = saturate(dot(n, toSun)), behind = pow(saturate(dot(-v, toSun)), 6.0);
    const float3 film = DOME_REGOLITH * 2.2 * dust * (0.25 * muS + 0.55 * sunward + 1.6 * behind * sunward);
    const float3 glass = fresnel * (mirrored + glint) + film * float3(0.97, 1.0, 1.04);
    const float through = 0.95 * (1.0 - fresnel) * (1.0 - 0.6 * dust);

    // Glazing bars: dark anodised, lit where their face sees the Sun.
    const float3 metal = float3(0.20, 0.21, 0.22) * (0.06 + saturate(dot(facing, toSun))) + float3(1.0, 0.8, 0.56) * 0.008;
    return float4(lerp(glass, metal, mullion), lerp(through, 0.0, mullion));
}
