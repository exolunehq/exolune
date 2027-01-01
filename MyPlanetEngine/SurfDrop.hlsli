// A share of the thrown water, a few drops flying together (SurfSpray.hlsl, SurfSplat.hlsl).
#ifndef SURF_DROP_HLSLI
#define SURF_DROP_HLSLI
#define SURF_DROPS 262144.0   // as Surf::Drops
#define SURF_THROWN 4500.0    // a second from a struck cell of 1 m
struct SurfDrop { float3 pos; float age; float3 vel; float life; float area; uint role; uint seed; float pad; }; // waves' plane; z over the sea; area faced (m2); role 1: mist
uint SurfHash(uint x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; return x ^ (x >> 16); }
float SurfRand(inout uint s) { s = SurfHash(s + 0x9e3779b9u); return (s >> 8) / 16777216.0; }
// What is summed: for each pixel the drops' cover and their distance, then the same for the mist, with all the water,
// over blocks of 4, 16 and 64 pixels. Mist goes to the blocks as wide as it is: near or far, no grain of it shows.
#define SURF_COVER 16384.0
#define SURF_FAR 64.0
#define SURF_LEVELS 3
uint2 SurfBlocks(uint2 size, uint level) { const uint side = 4u << (2u * level); return (size + side - 1) / side; }
uint SurfFirst(uint2 size, uint level) { // as SumCount, Surf.cpp
    uint a = 2 * size.x * size.y;
    for (uint l = 0; l < level; ++l) { const uint2 n = SurfBlocks(size, l); a += 3 * n.x * n.y; }
    return a;
}
#endif
