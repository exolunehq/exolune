// Compact, original 5 x 7 bitmap glyphs for the screenshot coordinates. No font texture or OS overlay.
// Low bit: top-left pixel, rows follow. The final pass draws this after tone mapping, outside temporal history.
#ifndef COORDINATES_HLSLI
#define COORDINATES_HLSLI
static const uint2 COORDINATE_GLYPHS[39] = {
    uint2(0xa33ae62eu, 0x3u), // 0
    uint2(0x884210c4u, 0x3u), // 1
    uint2(0xc444422eu, 0x7u), // 2
    uint2(0xe107420fu, 0x3u), // 3
    uint2(0x11f4a988u, 0x2u), // 4
    uint2(0xe107843fu, 0x3u), // 5
    uint2(0xa317842eu, 0x3u), // 6
    uint2(0x8422221fu, 0x0u), // 7
    uint2(0xa317462eu, 0x3u), // 8
    uint2(0xa10f462eu, 0x3u), // 9
    uint2(0x631fc62eu, 0x4u), // A
    uint2(0xe317c62fu, 0x3u), // B
    uint2(0x8210843eu, 0x7u), // C
    uint2(0xe318c62fu, 0x3u), // D
    uint2(0xc217843fu, 0x7u), // E
    uint2(0x4217843fu, 0x0u), // F
    uint2(0xa31e843eu, 0x7u), // G
    uint2(0x631fc631u, 0x4u), // H
    uint2(0x8842108eu, 0x3u), // I
    uint2(0x9284211cu, 0x1u), // J
    uint2(0x52519531u, 0x4u), // K
    uint2(0xc2108421u, 0x7u), // L
    uint2(0x631ad771u, 0x4u), // M
    uint2(0x631cd671u, 0x4u), // N
    uint2(0xa318c62eu, 0x3u), // O
    uint2(0x4217c62fu, 0x0u), // P
    uint2(0x9358c62eu, 0x5u), // Q
    uint2(0x5257c62fu, 0x4u), // R
    uint2(0xe107043eu, 0x3u), // S
    uint2(0x0842109fu, 0x1u), // T
    uint2(0xa318c631u, 0x3u), // U
    uint2(0x1518c631u, 0x1u), // V
    uint2(0xab5ac631u, 0x2u), // W
    uint2(0x62a22a31u, 0x4u), // X
    uint2(0x08422a31u, 0x1u), // Y
    uint2(0xc222221fu, 0x7u), // Z
    uint2(0x08000000u, 0x1u), // .
    uint2(0x000f8000u, 0x0u), // -
    uint2(0x00000000u, 0x0u), // space
};

float3 CoordinateOverlay(float3 color, int2 pixel, int2 size)
{
    [branch] if (coordinateInfo.x == 0u) return color;
    const int scale = clamp(size.x / 640, 1, 3), padding = 6 * scale;
    const int length = int(max(coordinateInfo.x, coordinateInfo.y));
    const int columns = max(1, min(length, (size.x - 2 * padding) / (6 * scale)));
    const int wraps = (length + columns - 1) / columns, lineHeight = 10 * scale;
    const int2 extent = int2(columns * 6 * scale + 2 * padding, 2 * wraps * lineHeight + 2 * padding);
    const int2 origin = int2(0, size.y - extent.y);
    const int2 local = pixel - origin;
    [branch] if (any(local < 0) || any(local >= extent)) return color;
    const float3 background = color * 0.12;
    const int2 q = local - padding;
    if (any(q < 0) || q.x >= columns * 6 * scale || q.y >= 2 * wraps * lineHeight) return background;
    const int row = q.y / lineHeight, sourceRow = row / wraps;
    const int column = (row % wraps) * columns + q.x / (6 * scale);
    if (column >= int(coordinateInfo[sourceRow])) return background;
    const int index = sourceRow * 64 + column;
    const uint packed = coordinateText[index / 16][(index / 4) % 4];
    const uint character = (packed >> ((index % 4) * 8)) & 255u;
    const uint glyph = character >= 48u && character <= 57u ? character - 48u
                     : character >= 65u && character <= 90u ? character - 65u + 10u
                     : character == 46u ? 36u : character == 45u ? 37u : 38u;
    const int2 cell = int2((q.x / scale) % 6, (q.y % lineHeight) / scale);
    if (cell.x >= 5 || cell.y >= 7) return background;
    const uint bit = uint(cell.y * 5 + cell.x);
    const uint ink = (COORDINATE_GLYPHS[glyph][bit / 32u] >> (bit % 32u)) & 1u;
    return ink != 0u ? float3(0.9, 0.95, 1.0) : background;
}

uint ContactCharacter(uint surface,uint column) {
    const uint soil[18]={84,69,82,82,69,32,45,32,65,76,84,32,83,79,85,82,73,83};
    const uint grass[18]={72,69,82,66,69,32,45,32,65,76,84,32,83,79,85,82,73,83};
    const uint gravel[18]={71,82,65,86,73,69,82,32,65,76,84,32,83,79,85,82,73,83};
    const uint rock[18]={82,79,67,72,69,32,45,32,65,76,84,32,83,79,85,82,73,83};
    const uint sand[18]={83,65,66,76,69,32,45,32,65,76,84,32,83,79,85,82,73,83};
    const uint snow[18]={78,69,73,71,69,32,45,32,65,76,84,32,83,79,85,82,73,83};
    // Built surfaces follow FootDeck after the six terrain channels.
    const uint paving[18]={80,65,86,69,83,32,45,32,65,76,84,32,83,79,85,82,73,83};
    const uint wood[18]={66,79,73,83,32,32,45,32,65,76,84,32,83,79,85,82,73,83};
    const uint metal[18]={77,69,84,65,76,32,45,32,65,76,84,32,83,79,85,82,73,83};
    const uint tile[18]={68,65,76,76,69,32,45,32,65,76,84,32,83,79,85,82,73,83};
    const uint soft[18]={84,65,80,73,83,32,45,32,65,76,84,32,83,79,85,82,73,83};
    const uint wait[18]={83,79,76,32,69,78,32,65,84,84,69,78,84,69,32,32,32,32};
    return surface==1?soil[column]:surface==2?grass[column]:surface==3?gravel[column]:surface==4?rock[column]
        :surface==5?sand[column]:surface==6?snow[column]:surface==7?paving[column]:surface==8?wood[column]
        :surface==9?metal[column]:surface==10?tile[column]:surface==11?soft[column]:wait[column];
}

// Interactive actions use existing frame metadata; no font, texture, or extra render pass.
// Pixel rectangles match D3DApp::MsgProc, including at the smallest supported resolution.
float3 ActionOverlay(float3 color, int2 pixel, int2 size)
{
    const uint flags = coordinateInfo.z;
    [branch] if ((flags & 1u) == 0u) return color;
    const int scale = clamp(size.x / 640,1,3);
    const int2 p = pixel / scale;
    const int2 vp = size / scale;
    if ((flags & (512u | 8192u | 32768u | 131072u | 262144u | 524288u)) != 0u) {
        const int pw = 124, ph = 21;
        const int px0 = (vp.x - pw) / 2, py0 = vp.y - 44;
        if (p.x >= px0 && p.x < px0 + pw && p.y >= py0 && p.y < py0 + ph) {
            const float3 bg = color * 0.14 + float3(0.015, 0.022, 0.028);
            if (p.x == px0 || p.x == px0 + pw - 1 || p.y == py0 || p.y == py0 + ph - 1)
                return float3(0.38, 0.70, 0.72);
            const bool keyBox = p.x >= px0 + 5 && p.x < px0 + 16 && p.y >= py0 + 4 && p.y < py0 + 17;
            const bool keyBorder = keyBox && (p.x == px0 + 5 || p.x == px0 + 15 || p.y == py0 + 4 || p.y == py0 + 16);
            const float3 cellBg = keyBorder ? float3(0.50, 0.87, 0.83) : keyBox ? (bg + float3(0.03, 0.07, 0.08)) : bg;
            const int2 dq = p - int2(px0 + 8, py0 + 7);
            if (any(dq < 0) || dq.y >= 7) return cellBg;
            const uint dc = uint(dq.x) / 6u;
            if (dc >= 18u || uint(dq.x) % 6u >= 5u) return cellBg;
            const uint openDoor[18]  = {69,32,32,79,85,86,82,73,82,32,76,65,32,80,79,82,84,69}; // E  OUVRIR LA PORTE
            const uint closeDoor[18] = {69,32,32,70,69,82,77,69,82,32,76,65,32,80,79,82,84,69}; // E  FERMER LA PORTE
            const uint openBay[18]   = {69,32,32,79,85,86,82,73,82,32,76,65,32,66,65,73,69,32}; // E  OUVRIR LA BAIE
            const uint closeBay[18]  = {69,32,32,70,69,82,77,69,82,32,76,65,32,66,65,73,69,32}; // E  FERMER LA BAIE
            const bool isOpen = (flags & 1024u) != 0u;
            const bool isSlide = (flags & 2048u) != 0u;
            const uint sit[18] = {69,32,32,80,82,69,78,68,82,69,32,80,76,65,67,69,32,32}; // E  PRENDRE PLACE
            const uint rise[18] = {69,32,32,83,69,32,82,69,76,69,86,69,82,32,32,32,32,32}; // E  SE RELEVER
            const uint pilot[18] = {69,32,32,65,85,88,32,67,79,77,77,65,78,68,69,83,32,32}; // E  AUX COMMANDES
            const uint drive[18]={69,32,32,80,73,76,79,84,69,82,32,82,79,86,69,82,32,32};
            const uint dismount[18]={69,32,32,68,69,83,67,69,78,68,82,69,32,32,32,32,32,32};
            const uint stop[18]={69,32,32,65,82,82,69,84,32,82,69,81,85,73,83,32,32,32};
            const uint blocked[18]={69,32,32,83,79,82,84,73,69,32,66,76,79,81,85,69,69,32};
            uint ch = (flags & 32768u) ? pilot[dc] : (flags & 8192u) ? ((flags & 16384u) ? rise[dc] : sit[dc]) : isSlide ? (isOpen ? closeBay[dc] : openBay[dc]) : (isOpen ? closeDoor[dc] : openDoor[dc]);
            if(flags&131072u)ch=drive[dc];
            if(flags&262144u)ch=dismount[dc];
            if(flags&524288u)ch=(flags&262144u)?blocked[dc]:stop[dc];
            const uint glyph = ch >= 65u && ch <= 90u ? ch - 65u + 10u : 38u;
            const uint bit = uint(dq.y * 5 + dq.x % 6);
            const float3 ink = dc == 0u ? float3(0.55, 0.94, 0.90) : float3(0.92, 0.96, 1.0);
            return ((COORDINATE_GLYPHS[glyph][bit / 32u] >> (bit % 32u)) & 1u) != 0u ? ink : cellBg;
        }
    }
    const bool button0 = p.x >= 12 && p.x < 114 && p.y >= 12 && p.y < 33;
    const bool button1 = p.x >= 118 && p.x < 220 && p.y >= 12 && p.y < 33;
    const bool button2 = (flags & 64u) && p.x >= 224 && p.x < 326 && p.y >= 12 && p.y < 33;
    const bool button3 = (flags & 2u) && p.x >= 330 && p.x < 432 && p.y >= 12 && p.y < 33;
    const bool hint = p.x >= 12 && p.x < 220 && p.y >= 35 && p.y < 47;
    const bool computer = p.x >= 224 && p.x < 326 && p.y >= 35 && p.y < 56;
    if (!button0 && !button1 && !button2 && !button3 && !hint && !computer) return color;
    const int left = button0 ? 12 : button1 ? 118 : (button2 || computer) ? 224 : 330;
    const int top = computer ? 35 : 12;
    const int2 origin = hint ? int2(16,38) : int2(left+6,top+7);
    const int2 q = p-origin;
    const float3 background = color*0.15 + float3(0.015,0.02,0.025);
    if (!hint && (p.y==top || p.y==top+20 || p.x==left || p.x==left+101))
        return float3(0.3,0.42,0.45);
    if (any(q<0) || q.y>=7) return background;
    const uint debug[12] = {74,32,32,68,69,66,85,71,32,32,32,32}; // J  DEBUG
    const uint stand[12] = {69,32,32,83,69,32,76,69,86,69,82,32}; // E  SE LEVER
    const uint interact[12] = {69,32,32,65,67,84,73,79,78,32,32,32}; // E  ACTION
    const uint turnBack[12] = {69,32,32,73,78,86,69,82,83,69,82,32}; // E  INVERSER
    const uint sound[12] = {89,32,32,83,79,78,32,65,67,84,73,70};
    const uint mute[12] = {89,32,32,83,79,78,32,67,79,85,80,69};
    const uint radio[12] = {69,78,84,82,69,69,32,82,65,68,73,79};
    const uint assistant[12] = {73,78,83,69,82,32,32,73,65,32,32,32}; // INSER  IA
    const uint helmetOn[12] = {48,32,67,65,83,81,85,69,32,79,85,73}; // 0 CASQUE OUI
    const uint helmetOff[12] = {48,32,67,65,83,81,85,69,32,78,79,78}; // 0 CASQUE NON
    const uint cursor[18] = {65,76,84,32,67,85,82,83,69,85,82,32,32,32,32,32,32,32};
    const uint blocked[18] = {83,79,76,32,73,77,80,82,65,84,73,67,65,66,76,69,32,32};
    const uint distant[18] = {78,65,86,69,84,84,69,32,84,82,79,80,32,76,79,73,78,32}; // NAVETTE TROP LOIN
    const uint freeCam[18] = {67,65,77,32,76,73,66,82,69,32,45,32,68,69,66,85,84,32}; // CAM LIBRE - DEBUT
    const uint horizonCam[18] = {72,79,82,73,90,79,78,32,45,32,68,69,66,85,84,32,32,32}; // HORIZON - DEBUT
    const uint fixedCam[18] = {65,76,84,32,70,73,88,69,32,45,32,68,69,66,85,84,32,32}; // ALT FIXE - DEBUT
    const uint cameraMode = (flags >> 4) & 3u;
    const uint c = q.x/6;
    if (c >= (hint?18u:12u) || q.x%6>=5) return background;
    const uint ch = hint ? ((flags&8u)!=0u?blocked[c]:(flags&256u)!=0u?distant[c]:(flags&2u)!=0u?ContactCharacter(coordinateInfo.w,c):
                            cameraMode==3u?fixedCam[c]:cameraMode==2u?horizonCam[c]:cameraMode==1u?freeCam[c]:cursor[c])
        : button0 ? ((flags&65536u)!=0u?turnBack[c]:(flags&1048576u)==0u?debug[c]:(flags&2u)!=0u?interact[c]:stand[c]) : button2 ? radio[c]
        : button3 ? ((flags&4096u)!=0u ? helmetOn[c]:helmetOff[c]) : computer ? assistant[c] : ((flags&4u)!=0u?mute[c]:sound[c]);
    const uint glyph = ch>=65u && ch<=90u ? ch-65u+10u : ch==45u ? 37u : ch==48u ? 0u : 38u;
    const uint bit = uint(q.y*5+q.x%6);
    const float3 ink=button0 && (flags&128u)!=0u ? float3(.30,.35,.36) : computer ? float3(.55,.94,.90) : float3(.9,.95,1);
    return ((COORDINATE_GLYPHS[glyph][bit/32u]>>(bit%32u))&1u)!=0u ? ink : background;
}
#endif
