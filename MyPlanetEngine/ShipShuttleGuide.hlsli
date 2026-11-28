// ShipShuttleGuide.hlsli - the shuttle's mission computer on the NAV glass (ShipShuttleScreens.hlsli): a dot-matrix
// page for checklists and reports, the route scope and the pad plan. Mission.h decides what they show and writes every
// word; nothing here knows a mission, a site or a key. Drawn in the glass's 640 by 512 coordinates, y down.
#ifndef SHIP_SHUTTLE_GUIDE_HLSLI
#define SHIP_SHUTTLE_GUIDE_HLSLI

// Dot-matrix glyphs, 5 by 7: rows from the top, five bits each, the left dot the high bit. Codes (Mission::Glyph):
// 0 blank, 1 to 26 A to Z, 27 to 36 the digits, then . - / : % > < + ' and the return key, the tick and the degree.
#define DOTS(a, b, c, d, e, f, g) uint2((a) | ((b) << 5) | ((c) << 10) | ((d) << 15) | ((e) << 20) | ((f) << 25), (g))
static const uint DOT_GLYPHS = 49;
static const uint2 DOT_FONT[49] = {
    DOTS(0x00,0x00,0x00,0x00,0x00,0x00,0x00),
    DOTS(0x0E,0x11,0x11,0x1F,0x11,0x11,0x11), DOTS(0x1E,0x11,0x11,0x1E,0x11,0x11,0x1E), // A B
    DOTS(0x0E,0x11,0x10,0x10,0x10,0x11,0x0E), DOTS(0x1E,0x11,0x11,0x11,0x11,0x11,0x1E), // C D
    DOTS(0x1F,0x10,0x10,0x1E,0x10,0x10,0x1F), DOTS(0x1F,0x10,0x10,0x1E,0x10,0x10,0x10), // E F
    DOTS(0x0E,0x11,0x10,0x17,0x11,0x11,0x0F), DOTS(0x11,0x11,0x11,0x1F,0x11,0x11,0x11), // G H
    DOTS(0x0E,0x04,0x04,0x04,0x04,0x04,0x0E), DOTS(0x07,0x02,0x02,0x02,0x02,0x12,0x0C), // I J
    DOTS(0x11,0x12,0x14,0x18,0x14,0x12,0x11), DOTS(0x10,0x10,0x10,0x10,0x10,0x10,0x1F), // K L
    DOTS(0x11,0x1B,0x15,0x15,0x11,0x11,0x11), DOTS(0x11,0x11,0x19,0x15,0x13,0x11,0x11), // M N
    DOTS(0x0E,0x11,0x11,0x11,0x11,0x11,0x0E), DOTS(0x1E,0x11,0x11,0x1E,0x10,0x10,0x10), // O P
    DOTS(0x0E,0x11,0x11,0x11,0x15,0x12,0x0D), DOTS(0x1E,0x11,0x11,0x1E,0x14,0x12,0x11), // Q R
    DOTS(0x0F,0x10,0x10,0x0E,0x01,0x01,0x1E), DOTS(0x1F,0x04,0x04,0x04,0x04,0x04,0x04), // S T
    DOTS(0x11,0x11,0x11,0x11,0x11,0x11,0x0E), DOTS(0x11,0x11,0x11,0x11,0x11,0x0A,0x04), // U V
    DOTS(0x11,0x11,0x11,0x15,0x15,0x15,0x0A), DOTS(0x11,0x11,0x0A,0x04,0x0A,0x11,0x11), // W X
    DOTS(0x11,0x11,0x11,0x0A,0x04,0x04,0x04), DOTS(0x1F,0x01,0x02,0x04,0x08,0x10,0x1F), // Y Z
    DOTS(0x0E,0x11,0x13,0x15,0x19,0x11,0x0E), DOTS(0x04,0x0C,0x04,0x04,0x04,0x04,0x0E), // 0 1
    DOTS(0x0E,0x11,0x01,0x02,0x04,0x08,0x1F), DOTS(0x1F,0x02,0x04,0x02,0x01,0x11,0x0E), // 2 3
    DOTS(0x02,0x06,0x0A,0x12,0x1F,0x02,0x02), DOTS(0x1F,0x10,0x1E,0x01,0x01,0x11,0x0E), // 4 5
    DOTS(0x06,0x08,0x10,0x1E,0x11,0x11,0x0E), DOTS(0x1F,0x01,0x02,0x04,0x08,0x08,0x08), // 6 7
    DOTS(0x0E,0x11,0x11,0x0E,0x11,0x11,0x0E), DOTS(0x0E,0x11,0x11,0x0F,0x01,0x02,0x0C), // 8 9
    DOTS(0x00,0x00,0x00,0x00,0x00,0x0C,0x0C), DOTS(0x00,0x00,0x00,0x1F,0x00,0x00,0x00), // . -
    DOTS(0x00,0x01,0x02,0x04,0x08,0x10,0x00), DOTS(0x00,0x0C,0x0C,0x00,0x0C,0x0C,0x00), // / :
    DOTS(0x18,0x19,0x02,0x04,0x08,0x13,0x03), DOTS(0x08,0x04,0x02,0x01,0x02,0x04,0x08), // % >
    DOTS(0x02,0x04,0x08,0x10,0x08,0x04,0x02), DOTS(0x00,0x04,0x04,0x1F,0x04,0x04,0x00), // < +
    DOTS(0x0C,0x04,0x08,0x00,0x00,0x00,0x00), DOTS(0x01,0x01,0x05,0x09,0x1F,0x08,0x04), // ' return
    DOTS(0x00,0x01,0x02,0x14,0x08,0x00,0x00), DOTS(0x06,0x09,0x09,0x06,0x00,0x00,0x00)  // tick degree
};

// Coverage of a line of twenty glyphs from `at`, its top left, `pitch` texels a dot: a glyph every six dots.
float DotLine(float2 p, float2 at, float pitch, uint4 text)
{
    const float2 q = (p - at) / pitch;
    if (q.x < 0.0 || q.y < 0.0 || q.x >= 120.0 || q.y >= 7.0)
        return 0.0;
    const uint cell = (uint)(q.x / 6.0), column = (uint)q.x - cell * 6u, row = (uint)q.y;
    if (column >= 5u)
        return 0.0;
    const uint code = (text[cell / 5u] >> (6u * (cell % 5u))) & 63u;
    const uint2 glyph = DOT_FONT[code < DOT_GLYPHS ? code : 0u];
    const uint bits = row < 6u ? (glyph.x >> (5u * row)) & 31u : glyph.y;
    if (((bits >> (4u - column)) & 1u) == 0u)
        return 0.0;
    const float2 d = abs(frac(q) - 0.5) - 0.43; // square dots, a thin gap between them
    return Fill(max(d.x, d.y) * pitch);
}

// A lamp: a box lit in `colour` with its legend dark on it, or its outline and legend dim when off.
void GuideLamp(inout float3 c, float2 p, float4 box, float pitch, uint4 text, float3 colour, float lit)
{
    if (!In(p, box))
        return;
    const float2 e = abs(p - 0.5 * (box.xy + box.zw)) - 0.5 * (box.zw - box.xy);
    const float edge = max(e.x, e.y); // negative inside
    const float legend = DotLine(p, float2(box.x + 9.0, 0.5 * (box.y + box.w) - 3.5 * pitch), pitch, text);
    c = ShuttlePaper(p.y);
    Paint(c, lerp(SRGB(60, 78, 80), colour, lit), max(Stroke(edge + 2.0, 2.0), lit * Fill(edge + 2.0)));
    Paint(c, lerp(SRGB(60, 78, 80), SRGB(10, 22, 28), lit), legend);
}

// The text page: eight lines down the glass. States: 0 hidden, 1 waiting, 2 current, 3 running, 4 done, 5 plain,
// 6 emphasis. A current line carries a block that blinks, and flashes when a command was refused.
float3 GuidePage(float2 p, float3 c)
{
    if (!In(p, float4(19, 72, 621, 420)))
        return c;
    c = ShuttlePaper(p.y);
    const int row = clamp((int)floor((p.y - 80.0) / 42.0), 0, 7);
    const float state = row < 4 ? shipTextState[0][row] : shipTextState[1][row - 4];
    if (state < 0.5)
        return c;
    const float top = 85.0 + 42.0 * row, clock = shipAir.z;
    const bool current = state > 1.5 && state < 3.5, done = state > 3.5 && state < 4.5;
    float3 ink = state < 1.5 ? SHUTTLE_MINOR : done ? SCREEN_CYAN : state > 4.5 && state < 5.5 ? SHUTTLE_IVORY : SHUTTLE_GOLD;
    if (state > 1.5 && state < 2.5)
        ink = lerp(ink, SHUTTLE_IVORY, shipGuideCue.y * step(0.5, frac(clock * 6.0)));
    Paint(c, ink, DotLine(p, float2(48.0, top), 4.4, shipText[row]));
    if (current || done)
    {
        const float2 e = abs(p - float2(32.0, top + 15.4)) - float2(6.0, done ? 6.0 : 15.4);
        const float beat = state > 2.5 ? 0.35 + 0.65 * abs(sin(clock * 6.0)) : step(0.35, frac(clock * 1.4));
        Paint(c, ink, Fill(max(e.x, e.y)) * (done ? 1.0 : beat));
    }
    return c;
}

// The route scope puts every direction around the ship on one disc: the centre is the nose, the rim dead astern. The
// radius grows as the square root of the angle off the nose: fine at the centre, the whole sphere still in view.
static const float GUIDE_RADIUS = 150.0, GUIDE_PI = 3.14159265;
float2 GuidePoint(float3 d) // a direction in ship axes: x the pilot's left, y aft, z up
{
    const float2 side = float2(-d.x, -d.z); // right and down on the glass
    const float span = length(side), off = acos(clamp(-d.y, -1.0, 1.0));
    return span > 1e-5 ? side * (GUIDE_RADIUS * sqrt(off / GUIDE_PI) / span) : float2(0.0, 0.0);
}
float3 GuideRay(float2 q) // the direction a point of the disc stands for
{
    const float r = length(q), off = GUIDE_PI * (r / GUIDE_RADIUS) * (r / GUIDE_RADIUS);
    const float2 side = r > 1e-4 ? q * (sin(off) / r) : float2(0.0, 0.0);
    return float3(-side.x, -cos(off), -side.y);
}
float GuideDiamond(float2 q, float size) { return (abs(q.x) + abs(q.y) - size) * 0.7071; }

// How far outside the nearest body's limb the disc's point q looks (rad), negative on the body.
float GuideLimb(float2 q)
{
    return acos(clamp(dot(GuideRay(q), normalize(shipGuideBody.xyz)), -1.0, 1.0)) - shipGuideBody.w;
}

// The scope: the nearest body where it stands, rings at 30 and 90 degrees off the nose, the flight path's winged
// ring and the gold diamond to bring to the centre. Filled, the aim is ahead; hollow on a dashed leash, it is behind.
float3 GuideScope(float2 q, float y)
{
    const float r = length(q);
    float3 c = ShuttlePaper(y);
    if (r < GUIDE_RADIUS && shipGuideBody.w > 0.0)
    {
        // The disc stretches directions unevenly: measure the limb's distance in texels from its own slope.
        const float away = GuideLimb(q);
        const float2 slope = float2(GuideLimb(q + float2(1.0, 0.0)), GuideLimb(q + float2(0.0, 1.0))) - away;
        const float edge = away / max(length(slope), 1e-4);
        Paint(c, SRGB(33, 77, 96), Fill(edge));
        Paint(c, SRGB(96, 168, 180), Stroke(edge, 2.6));
    }
    const float ring30 = GUIDE_RADIUS * sqrt(30.0 / 180.0), ring90 = GUIDE_RADIUS * sqrt(0.5);
    Paint(c, SRGB(118, 118, 92), Stroke(min(abs(r - ring30), abs(r - ring90)), 1.6));
    Paint(c, SRGB(176, 129, 72), Stroke(r - GUIDE_RADIUS - 6.0, 3.0));

    const float3 aim = normalize(shipGuide.xyz);
    const float2 mark = GuidePoint(aim);
    const float reach = length(mark), off = acos(clamp(-aim.y, -1.0, 1.0));
    const bool ahead = aim.y < 0.0, aligned = off < radians(3.0);
    if (reach > 34.0)
    {
        const float2 along = mark / reach, start = along * 26.0;
        const float dash = ahead ? 1.0 : step(0.5, frac(dot(q - start, along) / 16.0));
        Paint(c, SHUTTLE_GOLD, Stroke(Segment(q, start, mark - along * 15.0), 2.6) * dash * 0.9);
    }
    if (shipGuideFlow.w > 0.5)
    {
        // Where the ship is going: a ring with wings and a fin, as on an attitude display.
        const float2 path = q - GuidePoint(normalize(shipGuideFlow.xyz)), wing = float2(abs(path.x), path.y);
        float going = abs(length(path) - 7.5);
        going = min(going, min(Segment(wing, float2(7.5, 0.0), float2(17.0, 0.0)), Segment(path, float2(0.0, -7.5), float2(0.0, -14.0))));
        Paint(c, SCREEN_CYAN, Stroke(going, 2.6));
    }
    const float diamond = GuideDiamond(q - mark, 17.0);
    Paint(c, SRGB(10, 22, 28), Fill(diamond - 3.0));
    Paint(c, SHUTTLE_GOLD, ahead ? Fill(diamond) : Stroke(diamond + 2.0, 4.0));

    // The nose: a cross, and the ring the diamond must enter, bright once it has.
    const float2 arm = abs(q);
    Paint(c, SHUTTLE_IVORY, Stroke(min(Segment(arm, float2(27.0, 0.0), float2(40.0, 0.0)),
                                       Segment(arm, float2(0.0, 27.0), float2(0.0, 40.0))), 3.0));
    Paint(c, aligned ? SCREEN_CYAN : SHUTTLE_IVORY, Stroke(r - 21.0, aligned ? 4.5 : 2.2));
    return c;
}

// The pad plan, seen from above with the nose up: the ship at the centre, the pad where it lies, two range rings
// inside the outer one, north on the rim. Beyond the outer ring the pad waits on the rim, hollow.
float3 GuidePlan(float2 q, float y, float heading)
{
    const float r = length(q), scale = GUIDE_RADIUS / max(shipGuidePad.z, 1.0); // texels a metre
    float3 c = ShuttlePaper(y);
    Paint(c, SRGB(118, 118, 92), Stroke(min(abs(r - GUIDE_RADIUS / 3.0), abs(r - GUIDE_RADIUS / 1.5)), 1.6));
    Paint(c, SRGB(176, 129, 72), Stroke(r - GUIDE_RADIUS - 6.0, 3.0));
    Paint(c, SRGB(70, 96, 98), Stroke(Segment(q, float2(0.0, -30.0), float2(0.0, -GUIDE_RADIUS)), 1.6));

    float2 pad = float2(shipGuidePad.x, -shipGuidePad.y) * scale;
    const float reach = length(pad);
    const bool inside = reach < GUIDE_RADIUS - 8.0;
    if (!inside)
        pad *= (GUIDE_RADIUS - 8.0) / reach;
    if (reach > 30.0)
        Paint(c, SHUTTLE_GOLD, Stroke(Segment(q, pad * (26.0 / reach), pad), 2.0) * 0.6);
    const float disc = length(q - pad) - max(25.0 * scale, 11.0);
    Paint(c, SRGB(10, 22, 28), Fill(disc - 3.0));
    Paint(c, SHUTTLE_GOLD, Fill(disc) * (inside ? 0.4 * shipGuideCue.x : 0.0));
    Paint(c, SHUTTLE_GOLD, Stroke(disc, inside ? 4.0 : 2.4));
    Paint(c, SHUTTLE_GOLD, Fill(length(q - pad) - 3.5));

    const float north = radians(-heading);
    const float2 axis = float2(sin(north), -cos(north));
    Paint(c, SCREEN_CYAN, Stroke(Glyph(q - axis * (GUIDE_RADIUS - 16.0) + float2(4.5, 7.0), float2(9.0, 14.0), GLYPH_N), 2.4));
    Paint(c, SHUTTLE_IVORY, Stroke(Number(q, float2(-22.0, 118.0), 14.0, shipGuidePad.z, 4, 0, false), 2.0) * step(r, GUIDE_RADIUS - 6.0));

    float mark = Segment(q, float2(0.0, -22.0), float2(0.0, 16.0));
    mark = min(mark, Segment(float2(abs(q.x), q.y), float2(0.0, -3.0), float2(15.0, 7.0)));
    Paint(c, SHUTTLE_IVORY, Stroke(mark, 3.2));
    return c;
}

// Beside the disc: the destination, the distance to go and the time or the height, the brake lamp and, on the plan,
// the automatic approach's. Text lines: 0 the destination, 1 and 2 the two legends, 3 and 4 the lamps, 5 the leg.
void GuideMargins(inout float3 c, float2 p)
{
    const bool plan = shipGuideState.x > 1.5;
    const float clock = shipAir.z;
    if (In(p, float4(19, 74, 300, 112)) || In(p, float4(19, 112, 152, 200)) || In(p, float4(19, 300, 176, 340)))
    {
        c = ShuttlePaper(p.y);
        Paint(c, SHUTTLE_GOLD, DotLine(p, float2(26.0, 80.0), 3.4, shipText[0]));
        Paint(c, SHUTTLE_MINOR, DotLine(p, float2(26.0, 124.0), 2.4, shipText[1]));
        const float distance = shipGuide.w; // Mission.h chooses its unit and writes the legend to match
        Paint(c, SHUTTLE_IVORY, Stroke(Number(p, float2(24.0, 152.0), 30.0, min(distance, 999999.0), 6, 0, false), 3.4));
        Paint(c, SHUTTLE_MINOR, DotLine(p, float2(26.0, 312.0), 2.4, shipText[5]));
    }
    if (In(p, float4(488, 118, 621, 200)))
    {
        c = ShuttlePaper(p.y);
        Paint(c, SHUTTLE_MINOR, DotLine(p, float2(498.0, 124.0), 2.4, shipText[2]));
        const float value = plan ? shipGuidePad.w : shipGuideState.y;
        if (value >= 0.0)
            Paint(c, SHUTTLE_IVORY, Stroke(Number(p, float2(498.0, 152.0), 30.0, min(value, 99999.0), 5, 0, false), 3.4));
    }
    const float brake = shipGuideState.z;
    GuideLamp(c, p, float4(494, 76, 616, 112), 3.2, shipText[3], SHUTTLE_GOLD,
              brake <= 0.0 ? 0.0 : brake < 0.5 ? 1.0 : step(0.3, frac(clock * 4.0)));
    if (plan)
        GuideLamp(c, p, float4(494, 300, 616, 336), 3.0, shipText[4], SCREEN_CYAN, shipGuideCue.x);
}
#endif
