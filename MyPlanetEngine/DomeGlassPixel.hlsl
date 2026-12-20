#include "Dome.hlsli"

// Sapphire multi-coated geodesic aerospace glazing, dark anodized mullions with machined node gussets,
// crisp diagrid deck shadow projection (DOME_SHADE), and animated apex depressurisation vapor plume (DOME_PLUME).
// Premultiplied overlay output: rgb adds to scene, alpha is scene transmittance (1 = transparent, 0 = opaque).

float Bar(float metres, float halfWidth, float spread)
{
    return saturate((halfWidth - metres) / max(spread, 1e-4) + 0.5) * min(1.0, 2.0 * halfWidth / max(spread, 1e-4));
}

// How much of the Sun the dome frame hides at a point on the pad deck (blurred by the Sun's 0.53 deg angular disc).
float FrameShadow(float3 fromPivot, float3 toSun, out float glazed)
{
    glazed = 0.0;
    const float b = dot(fromPivot, toSun), c = dot(fromPivot, fromPivot) - centre.w * centre.w;
    const float disc = b * b - c;
    if (disc < 0.0) return 0.0;
    const float t = -b + sqrt(disc);
    if (t <= 0.0) return 0.0;
    const float3 hit = normalize(fromPivot + toSun * t);
    const float3 side = cross(up.xyz, axis.xyz);
    if (dot(hit, up.xyz) <= 0.0) return 0.0;
    const float reach = asin(clamp(dot(hit, axis.xyz), -1.0, 1.0)), spread = 0.0093 * t;
    const float turn = atan2(dot(hit, up.xyz), dot(hit, side));
    float shade = 0.0;
    if (abs(reach) > DOME_REACH) return 1.0; // bearing drum shadow
    for (uint shell = 0u; shell < 2u * DOME_SHELLS; ++shell)
    {
        const uint k = shell % DOME_SHELLS;
        const float phi = shell < DOME_SHELLS ? turn : DOME_PI - turn;
        const float low = float(k) * DOME_STEP - (k > 0u ? DOME_LAP : 0.0) - DomeTurn(k);
        const float high = float(k + 1u) * DOME_STEP - DomeTurn(k);
        if (phi < low || phi > high) continue;
        glazed = 1.0;
        const float across = (phi - low) / max(high - low, 1e-4);
        const float width = DomeShellRadius(k) * cos(reach) * (high - low);
        const float2 q = float2((reach + DOME_REACH) / (2.0 * DOME_REACH) * float(DOME_ALONG), across * float(DOME_ACROSS));
        float pane, nodeDist;
        const float bar = DomeBarDistance(q, reach, k, pane, nodeDist);
        const float row = DomeShellRadius(k) * 2.0 * DOME_REACH / float(DOME_ALONG);
        const float rib = abs(frac(q.x * 0.5 + 0.5) - 0.5) * 2.0 * row;
        const float beam = min(across, 1.0 - across) * width - 0.5 * DOME_BEAM;
        const float gusset = Bar(nodeDist, 0.14, spread);
        shade = max(shade, max(gusset, max(Bar(beam, 0.5 * DOME_BEAM, spread),
                                           max(Bar(rib, 0.5 * DOME_RIB, spread), Bar(bar, 0.5 * DOME_BAR, spread)))));
    }
    return shade;
}

float4 PSMain(DomePoint input) : SV_TARGET
{
    const float3 v = normalize(-input.pos);
    const float3 toSun = normalize(sun.xyz);
    const float3 u = up.xyz;
    const float3 pivot = DomePivot();

    if (domePart == DOME_SHADE)
    {
        float glazed;
        const float shade = FrameShadow(input.pos - pivot, toSun, glazed);
        return float4(0.0, 0.0, 0.0, lerp(1, (1.0 - 0.90 * shade) * (1.0 - 0.07 * glazed), saturate(irradiance.x)));
    }

    if (domePart == DOME_PLUME)
    {
        // Translucent sunlit ice-crystal depressurisation vapor venting along the opening apex seam.
        const float plumeStrength = state.w;
        if (plumeStrength <= 0.002) discard;
        const float uAlong = input.uv.x; // [0..1] along seam
        const float uOut = input.uv.y;   // [0..1] radially outward from seam lip
        const float clk = axis.w;
        const float ribSeed = input.uv.w * 7.13;

        // Multi-octave swirling turbulent mist advecting outward into vacuum.
        const float2 flow1 = float2(uAlong * 14.0 + ribSeed, uOut * 3.8 - clk * 2.4);
        const float2 flow2 = float2(uAlong * 29.0 - clk * 0.7 + ribSeed, uOut * 8.2 - clk * 4.8);
        const float2 flow3 = float2(uAlong * 54.0 + clk * 0.4, uOut * 14.0 - clk * 7.2);
        const float fbm = 0.52 * DomeNoise2(flow1) + 0.32 * DomeNoise2(flow2) + 0.16 * DomeNoise2(flow3);

        // Soft volumetric envelope: dense jet right at the seam crack, billowing and evaporating into space.
        const float endFade = smoothstep(0.0, 0.12, uAlong) * smoothstep(1.0, 0.88, uAlong);
        const float outFade = smoothstep(0.0, 0.08, uOut) * pow(saturate(1.0 - uOut), 1.45);
        const float wisp = smoothstep(0.24, 0.82, fbm + 0.25 * (1.0 - uOut));
        const float density = saturate(plumeStrength * endFade * outFade * wisp * 0.78);
        if (density <= 0.002) discard;

        // Forward Mie solar scatter + crisp sunlit ice-crystal rim + cool backlit cabin mist.
        const float muS = saturate(dot(u, toSun));
        const float forwardScatter = pow(saturate(dot(-v, toSun)), 4.0);
        const float sideScatter = 0.35 + 0.65 * muS;
        const float3 vaporLight = float3(0.76, 0.88, 1.00) * (0.28 + 0.85 * sideScatter)
                                + float3(1.00, 0.97, 0.92) * (1.65 * forwardScatter);
        // Subtle warm pad-light glow right near the seam lip.
        const float3 lipGlow = float3(0.95, 0.82, 0.62) * 0.14 * (1.0 - uOut);
        return float4((vaporLight * irradiance.x + lipGlow * PadGain()) * density, 1.0 - density);
    }

    // DOME_GLASS: multi-coated sapphire aerospace glazing + dark anodized geodesic diagrid mullions & node gussets.
    const uint shell = input.id.x, k = shell % DOME_SHELLS;
    float pane, nodeDist;
    const float bar = DomeBarDistance(input.uv.xy, input.uv.z, k, pane, nodeDist);
    const float pixel = max(0.7 * length(fwidth(input.pos)), 1e-4);
    const float mullion = Bar(bar, 0.5 * DOME_BAR, pixel);
    const float gusset = saturate((0.145 - nodeDist) / max(pixel, 1e-4) + 0.5);
    const float gussetBolt = saturate((0.036 - nodeDist) / max(pixel, 1e-4) + 0.5);
    const float frameMask = max(mullion, gusset);

    // Subtle per-pane micro-tilt so each flat triangular facet catches its own reflection of Moon & Sun.
    const float2 jitter = float2(DomeHash(float3(pane, float(shell), 1.0)), DomeHash(float3(pane, float(shell), 7.0))) - 0.5;
    float3 n = normalize(cross(ddx(input.pos), ddy(input.pos)));
    if (dot(n, input.normal) < 0.0) n = -n;
    const float3 across = normalize(cross(n, u) + float3(1e-5, 0.0, 0.0));
    n = normalize(n + 0.012 * (jitter.x * across + jitter.y * cross(n, across)));
    const float3 facing = dot(n, v) > 0.0 ? n : -n;
    const float nv = saturate(dot(facing, v));

    // Dual-surface physical Schlick Fresnel with sapphire/cyan anti-reflective aerospace multi-coating!
    const float single = 0.045 + 0.955 * pow(1.0 - nv, 5.0);
    const float fresnel = 2.0 * single / (1.0 + single);
    const float3 sapphireAR = lerp(float3(0.68, 0.87, 1.08), float3(0.88, 0.95, 1.04), pow(1.0 - nv, 2.0));

    const float3 r = reflect(-v, facing);
    const float muS = saturate(dot(u, toSun));
    const float rs = saturate(dot(r, toSun));
    const float3 ground = DOME_REGOLITH * (irradiance.x * 1.23 * muS);

    // Horizon reflection: sunlit regolith below, deep space + subtle starlight/pad glow above.
    const float height = dot(input.pos - centre.xyz, u);
    const float groundMask = smoothstep(0.04, -0.14, dot(r, u));
    const float3 spaceTint = float3(0.016, 0.028, 0.046) * (0.6 + 0.4 * saturate(dot(r, u)));
    const float3 interiorSheen = float3(1.00, 0.78, 0.48) * 0.042 * smoothstep(8.5, 0.6, height) * (0.55 + 0.45 * state.y);
    const float3 mirrored = ground * groundMask + spaceTint * irradiance.x + interiorSheen * PadGain();

    // Crisp multi-lobe solar glint + sapphire AR halo.
    const float3 glint = float3(1.00, 0.98, 0.94) * (pow(rs, 2800.0) * 460.0)
                       + sapphireAR * (pow(rs, 190.0) * 3.0 + pow(rs, 22.0) * 0.48);

    // Subtle regolith micro-dust rim near the foot ring + transient cold frost shimmer near the apex while venting!
    const float dust = (0.022 + 0.145 * smoothstep(2.8, 0.3, height)) * (1.0 + 0.5 * jitter.x);
    const float apexFrost = state.w * smoothstep(centre.w * 0.62, centre.w * 1.02, height)
                          * (0.35 + 0.65 * DomeNoise2(input.uv.xy * 2.4 + float2(0.0, axis.w * 0.35)));
    const float sunward = saturate(dot(n, toSun));
    const float behind = pow(saturate(dot(-v, toSun)), 5.0);
    const float3 film = DOME_REGOLITH * 2.0 * dust * (0.22 * muS + 0.58 * sunward + 1.5 * behind * sunward)
                      + float3(0.72, 0.88, 1.02) * apexFrost * (0.18 + 0.55 * sunward + 0.9 * behind);

    const float3 glass = fresnel * (mirrored * sapphireAR + glint * irradiance.x) + film * irradiance.x;
    const float through = 0.94 * (1.0 - fresnel * 0.92) * (1.0 - 0.55 * dust) * (1.0 - 0.32 * apexFrost);

    // Dark anodized titanium geodesic mullions + machined steel node gusset plates + central bolt highlight.
    const float3 h = normalize(toSun + v);
    const float nl = saturate(dot(facing, toSun)) * irradiance.x;
    const float spec = pow(saturate(dot(facing, h)), 56.0) * 0.55;
    float3 barAlbedo = lerp(float3(0.11, 0.125, 0.145), float3(0.24, 0.265, 0.295), gusset);
    barAlbedo = lerp(barAlbedo, float3(0.55, 0.58, 0.62), gussetBolt);
    const float3 metalLit = barAlbedo * (0.06 * irradiance.x * muS + 0.55 * nl) + (barAlbedo * 0.6 + 0.12) * spec * nl
                          + float3(1.0, 0.80, 0.54) * 0.014 * smoothstep(10.0, 0.5, height) * PadGain();

    return float4(lerp(glass, metalLit, frameMask), lerp(through, 0.0, frameMask));
}
