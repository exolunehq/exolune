// The rocks the placement pass has just set (ObjectPlacement.hlsl) are part of the surf's bed: the sea breaks on the very blocks
// that are drawn. First each block's height over its cells, then, SURF_ROCKS_BED, the bed raised to it.
#include "Planet.hlsli"
#include "Objects.hlsli"
#include "Surf.hlsli"
StructuredBuffer<ObjectInstance> blocks : register(t0); // the class's: stones or outcrops
StructuredBuffer<ShapeVertex> blockShapes : register(t1);
ByteAddressBuffer blockCounters : register(t2);
RWStructuredBuffer<uint> surfRock : register(u11);      // mm over -SURF_DEEP; 0: none
#ifdef SURF_ROCKS_BED
[numthreads(8,8,1)]
void CSMain(uint3 id : SV_DispatchThreadID) {
    const uint t = SurfTexel((int2)id.xy);
    const uint rock = surfRock[t];
    [branch] if (rock == 0) return;
    surfRock[t] = 0;
    const float rise = rock * 0.001 - SURF_DEEP - surfBed[t];
    [branch] if (rise < 0.002) return;
    // The block takes the water's place: its surface stays level.
    const float4 q = surfNow[t];
    const float h = max(q.x - rise, 0.0);
    surfBed[t] += rise;
    surfNow[t] = float4(h, q.yz * (h / max(q.x, SURF_DRY)), q.w);
}
#else
static const float ROCK_MIN = 1.0;    // narrower than a cell, a stone does not hold the water
[numthreads(64,1,1)]
void CSMain(uint3 id : SV_DispatchThreadID) {
    const bool outcrop = surfFirst.y != 0;
    [branch] if (id.x >= min(blockCounters.Load(surfFirst.x * 4), outcrop ? OUTCROP_CAPACITY : CLASS_CAPACITY)) return;
    const ObjectInstance o = blocks[id.x];
    [branch] if (o.size < ROCK_MIN || o.elevation > SURF_TOP || o.elevation < -SURF_DEEP) return;
    // The shape as drawn (OutcropVertex.hlsl, ObjectVertex.hlsl): its vertices are closer to each other than the cells are wide.
    // ponytail: one lane walks a whole shape; spread it over a group if many outcrops ever stand in the surf at once.
    const uint vertices = outcrop ? OUTCROP_VERTICES : ROCK_VERTICES, first = (o.seed % (outcrop ? OUTCROP_VARIANTS : ROCK_VARIANTS)) * vertices;
    const float3 stretch = 1.0 + (outcrop ? float3(0.22, 0.18, 0.22) : float3(0.25, 0.2, 0.25))
        * (float3((o.seed >> uint3(8, 16, 24)) & 0xFFu) / 127.5 - 1.0);
    const float3 axisZ = cross(o.axisX, o.axisY), up = normalize(o.pos + float3(camPlane.xy, faceParams.y + faceParams.z));
    const float2 at = float2(dot(o.pos, waveAxisX.xyz), dot(o.pos, waveAxisY.xyz)) - surfRest;
    [branch] if (any(at < -o.size) || any(at > SURF_N + o.size)) return;
    const float sunk = o.burial * blockShapes[first].height * stretch.y;
    // The rocks do not move and the bed keeps their height: an eighth of the vertices a frame.
    const uint stride = outcrop ? 4 : 1;
    [loop] for (uint v = (surfFrame & 7) * stride; v < vertices; v += 8 * stride) {
        float3 p = blockShapes[first + v].pos * stretch;
        p.y -= sunk;
        [branch] if (p.y < 0.0) continue;
        const float3 offset = o.size * (p.x * o.axisX + p.y * o.axisY + p.z * axisZ);
        const int2 cell = (int2)round(at + float2(dot(offset, waveAxisX.xyz), dot(offset, waveAxisY.xyz)));
        [branch] if (any(cell < 0) || any(cell >= SURF_N)) continue;
        InterlockedMax(surfRock[SurfTexel(surfCorner + cell)], (uint)max((o.elevation + dot(offset, up) + SURF_DEEP) * 1000.0, 0.0));
    }
}
#endif
