#include "Dome.hlsli"

static const float2 corners[6] = { {0,0}, {1,0}, {1,1}, {0,0}, {1,1}, {0,1} };
static const float2 turned[6]  = { {0,0}, {1,0}, {0,1}, {1,0}, {1,1}, {0,1} }; // alternating geodesic diagonal

// Emit one oriented box quad from 6 box faces (0:+X, 1:-X, 2:+Y, 3:-Y, 4:+Z, 5:-Z) in an orthonormal frame.
void EmitBoxQuad(uint face, float2 q, float3 origin, float3 bx, float3 by, float3 bz, float3 halfExt,
                 out float3 p, out float3 n, out float2 uv)
{
    const float u = q.x * 2.0 - 1.0, v = q.y * 2.0 - 1.0;
    float3 local = 0.0;
    if (face == 0u)      { local = float3( 1.0, u, v); n =  bx; }
    else if (face == 1u) { local = float3(-1.0, u, v); n = -bx; }
    else if (face == 2u) { local = float3( u,  1.0, v); n =  by; }
    else if (face == 3u) { local = float3( u, -1.0, v); n = -by; }
    else if (face == 4u) { local = float3( u, v,  1.0); n =  bz; }
    else                 { local = float3( u, v, -1.0); n = -bz; }
    local *= halfExt;
    p = origin + bx * local.x + by * local.y + bz * local.z;
    uv = q;
}

DomePoint VSMain(uint v : SV_VertexID)
{
    DomePoint o;
    o.uv = 0.0;
    o.id = 0;
    o.normal = up.xyz;
    float3 p = centre.xyz;
    const float3 side = cross(up.xyz, axis.xyz);
    const float3 pivot = DomePivot();

    if (domePart == DOME_GLASS)
    {
        const uint per = DOME_ALONG * DOME_ACROSS * 6u, shell = v / per, cell = (v % per) / 6u;
        const uint i = cell % DOME_ALONG, j = cell / DOME_ALONG;
        const float2 q = float2(i, j) + ((((i + j) & 1u) != 0u) ? turned[v % 6u] : corners[v % 6u]);
        const float reach = lerp(-DOME_REACH, DOME_REACH, q.x / float(DOME_ALONG));
        const DomeSurface s = DomeShell(shell, q.y / float(DOME_ACROSS), reach);
        p = s.pos;
        o.normal = s.radial;
        o.uv = float4(q, reach, 0.0);
        o.id = uint3(shell, 0u, 0u);
    }
    else if (domePart == DOME_BEAMS)
    {
        // Solid 4-sided titanium box-girder along each long edge of a shell (inner, 2 flanks, outer armor spine).
        const uint per = DOME_ALONG * 24u, shell = v / (2u * per), edge = (v / per) % 2u, r = v % per;
        const uint face = (r % 24u) / 6u;
        const uint k = shell % DOME_SHELLS;
        const float2 q = corners[r % 6u];
        const float reach = lerp(-DOME_REACH, DOME_REACH, (float(r / 24u) + q.x) / float(DOME_ALONG));
        const DomeSurface s = DomeShell(shell, float(edge), reach);
        const float inward = edge != 0u ? -1.0 : 1.0;
        const float depth = DomeBeamDepth(k);
        const float capOut = -0.036; // crisp exterior titanium spine proud of glass by 3.6 cm
        const float tNorm = (face == 0u || face == 3u) ? q.y : (face == 1u ? 0.0 : 1.0);
        const float d = face == 0u ? depth : face == 3u ? capOut : lerp(capOut, depth, q.y);
        p = s.pos + s.across * (inward * tNorm * DOME_BEAM) - s.radial * d;
        o.normal = face == 0u ? -s.radial : face == 3u ? s.radial : s.across * (face == 1u ? -inward : inward);
        o.uv = float4(reach * DomeShellRadius(k), tNorm, (d - capOut) / max(depth - capOut, 1e-4), float(edge));
        o.id = uint3(shell, face, edge);
    }
    else if (domePart == DOME_RIBS)
    {
        // Solid 4-sided titanium cross-rib at every second pane column, plus heavy armored end-frames at the drums.
        const uint perRib = DOME_ACROSS * 24u;
        const uint shell = v / (perRib * DOME_RIB_COUNT), rib = (v / perRib) % DOME_RIB_COUNT, r = v % perRib;
        const uint face = (r % 24u) / 6u;
        const uint k = shell % DOME_SHELLS;
        const float2 q = corners[r % 6u];
        const float across = (float(r / 24u) + q.x) / float(DOME_ACROSS);
        const DomeSurface s = DomeShell(shell, across, lerp(-DOME_REACH, DOME_REACH, float(rib) * 2.0 / float(DOME_ALONG)));
        const bool end = (rib == 0u) || (rib == DOME_RIB_COUNT - 1u);
        const float w = end ? 2.15 * DOME_RIB : DOME_RIB;
        const float shift = rib == 0u ? 0.5 * w : rib == DOME_RIB_COUNT - 1u ? -0.5 * w : 0.0;
        const float depth = DomeRibDepth(k) + (end ? 0.025 : 0.0);
        const float capOut = end ? -0.042 : -0.028;
        const float uW = (face == 0u || face == 3u) ? q.y : (face == 1u ? 0.0 : 1.0);
        const float t = (uW - 0.5) * w + shift;
        const float d = face == 0u ? depth : face == 3u ? capOut : lerp(capOut, depth, q.y);
        p = s.pos + s.along * t - s.radial * d;
        o.normal = face == 0u ? -s.radial : face == 3u ? s.radial : s.along * (face == 1u ? -1.0 : 1.0);
        o.uv = float4(across, uW, (d - capOut) / max(depth - capOut, 1e-4), end ? 1.0 : 0.0);
        o.id = uint3(shell, face, rib);
    }
    else if (domePart == DOME_RING)
    {
        // 7-profile armored foot ring seated dead-flush on lunar_landing_pad's Z = 4.563 m circular parapet crown.
        // R_inner = 13.90 m, R_outer = 15.50 m (+ 9 cm flared anchor flange to 15.59 m); Z in [-0.08 .. +0.58 m].
        const uint step = v / 42u, face = (v % 42u) / 6u;
        const float2 q = corners[v % 6u];
        const float turn = (float(step) + q.x) / 96.0 * 2.0 * DOME_PI;
        const float3 out3 = cos(turn) * axis.xyz + sin(turn) * side;
        const float inner = centre.w - 0.45;
        const float outer = centre.w + DOME_NEST * float(DOME_SHELLS) + 0.11;

        float r0 = inner, z0 = -0.08, r1 = inner, z1 = 0.10;
        float2 n2 = float2(-1.0, 0.0);
        if (face == 0u)      { r0 = inner;        z0 = -0.08; r1 = inner;        z1 = 0.10; n2 = float2(-1.0,  0.0); }
        else if (face == 1u) { r0 = inner;        z0 =  0.10; r1 = inner + 0.08; z1 = 0.44; n2 = normalize(float2(-0.97, -0.24)); }
        else if (face == 2u) { r0 = inner + 0.08; z0 =  0.44; r1 = inner + 0.20; z1 = 0.58; n2 = normalize(float2(-0.71,  0.71)); }
        else if (face == 3u) { r0 = inner + 0.20; z0 =  0.58; r1 = outer - 0.12; z1 = 0.58; n2 = float2( 0.0,  1.0); }
        else if (face == 4u) { r0 = outer - 0.12; z0 =  0.58; r1 = outer;        z1 = 0.46; n2 = normalize(float2( 0.71,  0.71)); }
        else if (face == 5u) { r0 = outer;        z0 =  0.46; r1 = outer;        z1 = 0.04; n2 = float2( 1.0,  0.0); }
        else                 { r0 = outer;        z0 =  0.04; r1 = outer + 0.09; z1 = -0.08; n2 = normalize(float2( 0.80,  0.60)); }

        const float rad = lerp(r0, r1, q.y);
        const float hgt = lerp(z0, z1, q.y);
        p = centre.xyz + out3 * rad + up.xyz * hgt;
        o.normal = normalize(out3 * n2.x + up.xyz * n2.y);
        o.uv = float4(turn, hgt, rad - inner, q.y);
        o.id = uint3(0u, face, step);
    }
    else if (domePart == DOME_DRUMS)
    {
        // Multi-stage armored semicircular hydraulic trunnion housings seated flush on pad +-Y flanks (2112 verts/drum).
        const uint perDrum = 2112u;
        const uint end = v / perDrum, r = v % perDrum;
        const float3 a = axis.xyz * (end != 0u ? -1.0 : 1.0);
        const float drumR = DomeDrumRadius();
        const float nearA = centre.w * sin(DOME_REACH) - 0.68;
        const float farA  = centre.w + 1.30;

        if (r < 1152u)
        {
            // Sub-part 0: 8-stage stepped semicircular barrel (24 arch steps x 8 profile rings x 6 verts).
            const uint ring = r / 144u, step = (r % 144u) / 6u;
            const float2 q = corners[r % 6u];
            const float turn = lerp(-0.5 * DOME_PI, 0.5 * DOME_PI, (float(step) + q.x) / 24.0);
            const float3 out3 = cos(turn) * up.xyz + sin(turn) * side;

            float a0 = nearA, a1 = nearA + 0.42, rho0 = 0.89 * drumR, rho1 = 0.89 * drumR;
            if (ring == 0u)      { a0 = nearA;        a1 = nearA + 0.42; rho0 = 0.89 * drumR; rho1 = 0.89 * drumR; }
            else if (ring == 1u) { a0 = nearA + 0.42; a1 = nearA + 0.54; rho0 = 0.89 * drumR; rho1 = 0.99 * drumR; }
            else if (ring == 2u) { a0 = nearA + 0.54; a1 = nearA + 0.88; rho0 = 0.99 * drumR; rho1 = 0.99 * drumR; }
            else if (ring == 3u) { a0 = nearA + 0.88; a1 = farA - 0.56;  rho0 = 1.02 * drumR; rho1 = 1.02 * drumR; }
            else if (ring == 4u) { a0 = farA - 0.56;  a1 = farA - 0.42;  rho0 = 1.02 * drumR; rho1 = 0.95 * drumR; }
            else if (ring == 5u) { a0 = farA - 0.42;  a1 = farA - 0.08;  rho0 = 0.95 * drumR; rho1 = 0.95 * drumR; }
            else if (ring == 6u) { a0 = farA - 0.08;  a1 = farA;         rho0 = 0.95 * drumR; rho1 = 0.88 * drumR; }
            else                 { a0 = nearA;        a1 = nearA + 0.14; rho0 = 0.89 * drumR; rho1 = 0.78 * drumR; }

            const float along = lerp(a0, a1, q.y);
            const float rho = lerp(rho0, rho1, q.y);
            const float da = a1 - a0, dr = rho1 - rho0;
            const float len2 = max(length(float2(da, dr)), 1e-4);
            const float3 nrm = ring == 7u ? normalize(-a * 0.7 - out3 * 0.7)
                                          : normalize(out3 * (da / len2) - a * (dr / len2));
            p = pivot + a * along + out3 * rho;
            o.normal = nrm;
            o.uv = float4(turn, along - nearA, q.y, rho / drumR);
            o.id = uint3(end, 0u, ring);
        }
        else if (r < 1440u)
        {
            // Sub-part 1: Inner & outer semicircular bolted end-caps (24 steps x 2 caps x 6 verts).
            const uint k = r - 1152u;
            const uint cap = k / 144u, step = (k % 144u) / 6u;
            const float2 q = corners[k % 6u];
            const float turn = lerp(-0.5 * DOME_PI, 0.5 * DOME_PI, (float(step) + q.x) / 24.0);
            const float3 out3 = cos(turn) * up.xyz + sin(turn) * side;
            const float maxRho = cap == 0u ? 0.78 * drumR : 0.88 * drumR;
            const float along = cap == 0u ? nearA + 0.14 : farA;
            const float rho = q.y * maxRho;
            p = pivot + a * along + out3 * rho;
            o.normal = cap == 0u ? -a : a;
            o.uv = float4(turn, rho, rho / maxRho, float(cap));
            o.id = uint3(end, 1u, cap);
        }
        else if (r < 1860u)
        {
            // Sub-part 2: 7 radial armored stiffening gusset fins (7 fins x 2 tiers x 5 exposed faces = 70 quads = 420 verts).
            const uint k = r - 1440u;
            const uint fin = k / 60u, seg = (k % 60u) / 30u, face = (k % 30u) / 6u;
            const float2 q = corners[k % 6u];
            const float finDeg = -72.0 + float(fin) * 24.0;
            const float turn = finDeg * DOME_PI / 180.0;
            const float3 radDir = cos(turn) * up.xyz + sin(turn) * side;
            const float3 tanDir = -sin(turn) * up.xyz + cos(turn) * side;
            const float aMid = seg == 0u ? lerp(nearA + 0.52, farA - 0.12, 0.50) : lerp(nearA + 0.88, farA - 0.44, 0.50);
            const float aHalf = seg == 0u ? (farA - nearA - 0.64) * 0.50 : (farA - nearA - 1.32) * 0.50;
            const float rBase = seg == 0u ? drumR * 0.99 : drumR * 1.07;
            const float rHalf = seg == 0u ? 0.11 : 0.08;
            const float tHalf = seg == 0u ? 0.11 : 0.065;
            const uint boxFace = face < 4u ? face : 4u; // 0:+a, 1:-a, 2:+tan, 3:-tan, 4:+rad
            float3 fp, fn; float2 fuv;
            EmitBoxQuad(boxFace, q, pivot + a * aMid + radDir * (rBase + rHalf), a, tanDir, radDir,
                        float3(aHalf, tHalf, rHalf), fp, fn, fuv);
            p = fp;
            o.normal = fn;
            o.uv = float4(fuv, float(seg), float(fin));
            o.id = uint3(end, 2u, fin);
        }
        else if (r < 1932u)
        {
            // Sub-part 3: 2-tier armored trunnion base saddle seated dead-flush on Z = 4.46 m (-0.10 m below parapet).
            const uint k = r - 1860u;
            const uint tier = k / 36u, face = (k % 36u) / 6u;
            const float2 q = corners[k % 6u];
            const float aMid = 0.5 * (nearA + farA);
            const float aHalf = 0.5 * (farA - nearA) + (tier == 1u ? 0.04 : 0.0);
            const float zLow = -0.10;
            const float zHigh = tier == 0u ? DOME_PIVOT_Z + 0.04 : 0.16;
            const float tHalf = tier == 0u ? drumR * 0.995 : drumR + 0.055;
            float3 bp, bn; float2 buv;
            EmitBoxQuad(face, q, centre.xyz + a * aMid + up.xyz * (0.5 * (zLow + zHigh)), a, side, up.xyz,
                        float3(aHalf, tHalf, 0.5 * (zHigh - zLow)), bp, bn, buv);
            p = bp;
            o.normal = bn;
            o.uv = float4(buv, float(tier), 0.0);
            o.id = uint3(end, 3u, tier);
        }
        else
        {
            // Sub-part 4: Dual armored amber strobe beacon turrets on drum crown (2 turrets x 15 quads x 6 verts = 180).
            const uint k = r - 1932u;
            const uint beacon = k / 90u, quad = (k % 90u) / 6u;
            const float2 q = corners[k % 6u];
            const float bTurn = (beacon == 0u ? -16.0 : 16.0) * DOME_PI / 180.0;
            const float3 bUp = cos(bTurn) * up.xyz + sin(bTurn) * side;
            const float3 bTan = -sin(bTurn) * up.xyz + cos(bTurn) * side;
            const float3 bBase = pivot + a * lerp(nearA, farA, 0.56) + bUp * (drumR * 1.01);

            if (quad < 12u)
            {
                const bool isLens = quad >= 6u;
                const uint sideIdx = quad % 6u;
                const float ph0 = float(sideIdx) / 6.0 * 2.0 * DOME_PI;
                const float ph1 = float(sideIdx + 1u) / 6.0 * 2.0 * DOME_PI;
                const float ph = lerp(ph0, ph1, q.x);
                const float h0 = isLens ? 0.14 : -0.04;
                const float h1 = isLens ? 0.36 : 0.14;
                const float r0 = isLens ? 0.19 : 0.25;
                const float r1 = isLens ? 0.16 : 0.22;
                const float3 radialB = cos(ph) * a + sin(ph) * bTan;
                p = bBase + bUp * lerp(h0, h1, q.y) + radialB * lerp(r0, r1, q.y);
                o.normal = radialB;
                o.uv = float4(ph, q.y, isLens ? 1.0 : 0.0, float(beacon));
                o.id = uint3(end, isLens ? 5u : 4u, beacon);
            }
            else
            {
                // Exact 6-sided hexagonal conical weather cap atop strobe lens (6 triangles = 18 verts).
                const uint capLocal = (k % 90u) - 72u;
                const uint tri = capLocal / 3u, c = capLocal % 3u;
                const float ph = float(tri + (c == 2u ? 1u : 0u)) / 6.0 * 2.0 * DOME_PI;
                const float rad = c == 0u ? 0.0 : 0.21;
                const float3 radialB = cos(ph) * a + sin(ph) * bTan;
                p = bBase + bUp * (c == 0u ? 0.43 : 0.36) + radialB * rad;
                o.normal = normalize(bUp * 0.85 + radialB * (c == 0u ? 0.0 : 0.52));
                o.uv = float4(ph, c == 0u ? 0.0 : 1.0, 0.0, float(beacon));
                o.id = uint3(end, 4u, beacon);
            }
        }
    }
    else if (domePart == DOME_SHADE)
    {
        // The pad deck inside the blast wall, carrying the diagrid frame's shadow.
        const uint step = v / 3u, c = v % 3u;
        const float turn = (float(step) + (c == 1u ? 1.0 : 0.0)) / 48.0 * 2.0 * DOME_PI;
        p = centre.xyz - up.xyz * (sun.w - 0.06) + (c == 2u ? 0.0 : DOME_DECK_RADIUS) * (cos(turn) * axis.xyz + sin(turn) * side);
    }
    else // DOME_PLUME
    {
        // Animated translucent depressurisation vapor/shimmer plume venting along the opening apex seam.
        // 4 ribbons (2 crossed sheets x 2 top shell lips) x DOME_ALONG segments x 6 verts.
        if (state.w <= 0.002)
        {
            p = centre.xyz;
            o.normal = up.xyz;
            o.uv = 0.0;
            o.id = uint3(0u, 0u, 0u);
        }
        else
        {
            const uint perRibbon = DOME_ALONG * 6u;
            const uint ribbon = v / perRibbon, seg = (v % perRibbon) / 6u;
            const float2 q = corners[v % 6u];
            const uint shell = (ribbon & 1u) == 0u ? (DOME_SHELLS - 1u) : (2u * DOME_SHELLS - 1u);
            const float reachU = (float(seg) + q.x) / float(DOME_ALONG);
            const float reach = lerp(-DOME_REACH * 0.96, DOME_REACH * 0.96, reachU);
            const DomeSurface s = DomeShell(shell, 1.0, reach);
            const float sheetTilt = (ribbon >= 2u) ? 0.42 : -0.22;
            const float plumeHeight = lerp(1.6, 3.9, state.w) * (0.70 + 0.30 * sin(reachU * DOME_PI));
            const float3 jetDir = normalize(s.radial + s.across * (0.35 + sheetTilt) + up.xyz * 0.35);
            const float lateralSpread = q.y * (0.45 + 1.35 * q.y) * ((ribbon >= 2u) ? 0.65 : -0.65);
            p = s.pos + jetDir * (q.y * plumeHeight) + s.across * lateralSpread * 0.45;
            o.normal = normalize(cross(s.along, jetDir));
            o.uv = float4(reachU, q.y, reach, float(ribbon));
            o.id = uint3(shell, ribbon, 0u);
        }
    }

    o.pos = p;
    o.position = mul(float4(p, 1.0), viewProj);
    return o;
}
