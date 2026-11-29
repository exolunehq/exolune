#include "Dome.hlsli"

// The dome's steel, into the scene's targets like the city's: radiance with the distance (km), then the Sun's share.
// Light is in the scene's units: the Sun's illuminance is pi, so a white face square to it has radiance 1.
struct Output { float4 radiance : SV_TARGET0; float4 sunPart : SV_TARGET1; };

static const float3 PAINT = float3(0.60, 0.61, 0.60), STEEL = float3(0.27, 0.28, 0.30), GUNMETAL = float3(0.17, 0.18, 0.20);
static const float3 HAZARD = float3(0.78, 0.56, 0.05), RUBBER = float3(0.035, 0.035, 0.04), LAMP = float3(1.0, 0.80, 0.56);
static const float3 AMBER = float3(1.0, 0.48, 0.06);

float Band(float x, float half, float pixel) { return saturate((half - abs(x)) / max(pixel, 1e-4) + 0.5); }

Output PSMain(DomePoint input)
{
    const float3 n = normalize(input.normal), v = normalize(-input.pos), toSun = normalize(sun.xyz), u = up.xyz;
    const float pixel = 0.7 * length(fwidth(input.pos));
    const uint shell = input.id.x, face = input.id.y, k = shell % DOME_SHELLS;
    const bool moving = up.w > 0.001 && up.w < 0.999;
    float3 albedo = PAINT, emission = 0.0;
    float gloss = 0.25;
    if (domePart == DOME_BEAMS)
    {
        const float along = input.uv.x, joint = DomeShellRadius(k) * 2.0 * DOME_REACH / DOME_ALONG;
        // A bolted splice at every row of panes; the seam at the top is striped, the lower edges carry the seal.
        albedo = lerp(PAINT, STEEL, 0.55 * Band(frac(along / joint + 0.5) - 0.5, 0.09 / joint, pixel / joint));
        if (k == DOME_SHELLS - 1 && input.id.z == 1)
            albedo = frac(along / 1.3) < 0.5 ? HAZARD : RUBBER;
        else if (input.id.z == 0 && k > 0 && face != 0)
            albedo = lerp(albedo, RUBBER, smoothstep(0.30, 0.38, input.uv.z));
    }
    else if (domePart == DOME_RIBS)
    {
        // Node plates where a rib meets the edge beams and the middle of the shell.
        const float across = input.uv.x, nodes = min(min(across, 1.0 - across), abs(across - 0.5));
        albedo = lerp(PAINT, STEEL, 0.5 * step(nodes, 0.022));
        if (input.uv.w > 0.5) albedo = STEEL; // the end frames at the drums
    }
    else if (domePart == DOME_RING)
    {
        const float arc = input.uv.x * centre.w, height = input.uv.y;
        albedo = STEEL;
        gloss = 0.35;
        if (face == 0)
        {
            // Inside: a striped coping, a row of floodlights under it, plating joints.
            const float stripe = frac(arc / 0.9);
            if (height > -0.16) albedo = stripe < 0.5 ? HAZARD : RUBBER;
            const float lampArc = (frac(input.uv.x / (2.0 * DOME_PI) * 48.0) - 0.5) * (2.0 * DOME_PI * centre.w / 48.0);
            const float lamp = Band(lampArc, 0.34, pixel) * Band(height + 0.42, 0.075, pixel);
            const float housing = Band(lampArc, 0.42, pixel) * Band(height + 0.42, 0.13, pixel);
            albedo = lerp(albedo, GUNMETAL, housing);
            emission = LAMP * 3.2 * lamp;
            albedo = lerp(albedo, albedo * 0.6, Band(frac(input.uv.x / (2.0 * DOME_PI) * 24.0 + 0.5) - 0.5, 0.004, pixel / 4.0) * step(height, -0.6));
        }
        else if (face == 1)
        {
            // The top: a track for each shell and the bolts' radial joints.
            const float track = frac(input.uv.z / DOME_NEST + 0.2);
            albedo = lerp(STEEL, GUNMETAL, step(track, 0.3));
            albedo *= 1.0 - 0.35 * Band(frac(input.uv.x / (2.0 * DOME_PI) * 48.0 + 0.5) - 0.5, 0.006, pixel / 2.0);
        }
        else
        {
            // Outside: stiffeners and a regolith skirt of dust.
            const float rib = Band(frac(input.uv.x / (2.0 * DOME_PI) * 96.0 + 0.5) - 0.5, 0.06, pixel / 1.1);
            albedo = lerp(STEEL, PAINT * 0.7, rib);
            albedo = lerp(albedo, DOME_REGOLITH * 1.6, smoothstep(-0.5, -1.2, height) * 0.7);
        }
    }
    else
    {
        // Bearing drums: gunmetal, two lighter hoops, a bolted and striped cap, an amber beacon on top.
        albedo = GUNMETAL;
        gloss = 0.4;
        if (face == 0)
        {
            const float along = input.uv.y;
            albedo = lerp(albedo, PAINT * 0.75, max(Band(along - 0.35, 0.12, pixel), Band(along - 1.5, 0.12, pixel)));
            const float turn = input.uv.x > DOME_PI ? input.uv.x - 2.0 * DOME_PI : input.uv.x; // 0 on top
            const float lens = saturate((0.24 - length(float2(turn * 3.35, along - 0.95))) / max(pixel, 1e-4) + 0.5);
            const float blink = moving ? step(0.5, frac(axis.w * 1.6 + input.id.x * 0.5)) : 0.12;
            albedo = lerp(albedo, AMBER * 0.5, lens);
            emission = AMBER * 6.0 * lens * blink;
        }
        else
        {
            const float rho = input.uv.y, turn = input.uv.x;
            albedo = rho > 2.95 ? (frac(turn / (2.0 * DOME_PI) * 16.0) < 0.5 ? HAZARD : RUBBER) : rho < 0.9 ? STEEL : GUNMETAL;
            const float2 bolt = float2((frac(turn / (2.0 * DOME_PI) * 16.0) - 0.5) * (2.0 * DOME_PI * 2.45 / 16.0), rho - 2.45);
            albedo = lerp(albedo, PAINT * 0.8, saturate((0.085 - length(bolt)) / max(pixel, 1e-4) + 0.5));
            albedo *= 1.0 - 0.4 * max(Band(rho - 0.9, 0.02, pixel), Band(rho - 1.9, 0.02, pixel));
        }
    }

    // The Sun, the lit regolith below and the ring's floodlights; no sky on an airless moon.
    const float nl = saturate(dot(n, toSun)), muS = saturate(dot(u, toSun)), nu = dot(n, u);
    const float3 h = normalize(toSun + v);
    const float3 direct = (albedo + gloss * pow(saturate(dot(n, h)), 48.0)) * nl;
    const float3 fill = albedo * (DOME_REGOLITH * muS * (0.5 - 0.5 * nu) + LAMP * 0.045 * saturate(0.6 - 0.4 * nu));
    Output o;
    o.radiance = float4(direct + fill + emission, length(input.pos) / 1000.0);
    o.sunPart = float4(direct, 0.0);
    return o;
}
