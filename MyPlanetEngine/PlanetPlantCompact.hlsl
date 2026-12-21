#include "Planet.hlsli"
#include "Objects.hlsli"
#ifdef PLANET_PLANT_SCATTER
RWStructuredBuffer<uint2> masks : register(u0);
RWStructuredBuffer<PlantScratchEntry> scratch : register(u1);
RWStructuredBuffer<ObjectInstance> instances : register(u2);
RWStructuredBuffer<uint2> offsets : register(u3);
RWStructuredBuffer<uint2> totals : register(u4);
RWByteAddressBuffer counters : register(u5);
RWStructuredBuffer<uint2> blockOffsets : register(u6);
#elif defined(PLANET_PLANT_CLEAR)
RWStructuredBuffer<uint2> values : register(u1);
RWByteAddressBuffer counters : register(u6);
RWStructuredBuffer<uint2> masks : register(u7);
#else
RWStructuredBuffer<uint4> records : register(u0);
RWStructuredBuffer<uint2> values : register(u1);
RWStructuredBuffer<uint2> offsets : register(u2);
RWStructuredBuffer<uint2> totals : register(u3);
RWStructuredBuffer<uint4> tiles : register(u4);
RWByteAddressBuffer tileDispatch : register(u5);
RWByteAddressBuffer counters : register(u6);
RWStructuredBuffer<uint2> blockOffsets : register(u7);
#endif
cbuffer CompactSettings : register(b1) { uint length; uint capacity; };

#if !defined(PLANET_PLANT_SCATTER) && !defined(PLANET_PLANT_CLEAR)
[numthreads(256,1,1)]
void CompactTiles(uint id : SV_DispatchThreadID) {
    if (id==0) {
        uint count=min(totals[0].x,capacity);
        tileDispatch.Store(0,(count+63)/64); tileDispatch.Store(4,1); tileDispatch.Store(8,1); tileDispatch.Store(12,count);
        counters.Store(37*4,totals[0].x-count);
    }
    if (id>=length || values[id].x==0) return;
    const uint slot=blockOffsets[id/256u].x+offsets[id].x;
    if (slot<capacity) tiles[slot]=records[id];
}
#elif defined(PLANET_PLANT_CLEAR)
[numthreads(256,1,1)]
void ClearPlants(uint id : SV_DispatchThreadID) {
    if (id==0) counters.Store(PLANT_SCRATCH_COUNT*4u, 0u);
    if (id<length) { values[id]=uint2(0,0); masks[id]=uint2(0,0); }
}
#else
[numthreads(256,1,1)]
void ScatterPlants(uint id : SV_DispatchThreadID) {
    if (id==0) {
        const uint2 total=totals[0];
        counters.Store(21*4,total.x); counters.Store(29*4,total.y);
        counters.Store(23*4,min(total.x,capacity)); counters.Store(31*4,min(total.y,capacity));
        const uint live = min(total.x,capacity) + min(total.y,capacity);
        counters.Store3(PLANT_CLASSIFY_DISPATCH*4, uint3((live+63u)/64u,1,1));
        counters.Store(38*4,total.x-min(total.x,capacity)); counters.Store(39*4,total.y-min(total.y,capacity));
    }
    const uint count = min(counters.Load(PLANT_SCRATCH_COUNT*4u), length);
    if (id>=count) return;
    const PlantScratchEntry e = scratch[id];
    const uint tileId = e.meta & 0x7FFFFu;
    const uint subCell = (e.meta >> 19u) & 15u;
    const bool coarse = ((e.meta >> 23u) & 1u) != 0u;
    const bool fromPass2 = ((e.meta >> 24u) & 1u) != 0u;
    const uint2 maskRaw = masks[tileId];
    const bool tileUsedPass2 = (maskRaw.x & 0x10000u) != 0u;
    if (fromPass2 != tileUsedPass2) return;
    const uint m = coarse ? (maskRaw.y & 0xFFFFu) : (maskRaw.x & 0xFFFFu);
    const uint bit = 1u << subCell;
    if ((m & bit) == 0u) return;
    const uint before = bit - 1u;
    const uint2 base = blockOffsets[tileId/256u]+offsets[tileId];
    const uint slot = (coarse ? base.y : base.x) + countbits(m & before);
    if (slot < capacity) instances[(coarse ? 3u : 2u) * capacity + slot] = e.inst;
}
#endif
