#include "PlanetFoliageVisibility.hlsli"

ByteAddressBuffer arguments : register(t1);
RWByteAddressBuffer visibility : register(u0);
RWByteAddressBuffer stats : register(u1);

// Finalize has already established the per-model offsets. Cull overwrites
// every active slot, so there is no need to clear unused capacity.
[numthreads(64,1,1)]
void Clear(uint id : SV_DispatchThreadID) {
    if (id >= FOLIAGE_MAX_MODELS) return;
    const uint command = id * FOLIAGE_REPRESENTATIONS + FOLIAGE_MESH_LODS;
    const uint first = arguments.Load(command * 28u + 24u);
    visibility.Store(id * 4u, ProxyDepthAddress(FoliageModelSpecies(id), first));
    if (id == 0) stats.Store2(0, uint2(0,0));
}
