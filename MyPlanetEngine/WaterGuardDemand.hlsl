#include "WaterGuardProjection.h"
Texture2D<float4> scene : register(t0);
Texture2D<float4> solar : register(t17);
RWByteAddressBuffer demand : register(u1);
groupshared uint wet;

[numthreads(16, 16, 1)]
void CSMain(uint2 pixel : SV_DispatchThreadID, uint index : SV_GroupIndex)
{
    if (index == 0) wet = 0;
    GroupMemoryBarrierWithGroupSync();
    uint w, h;
    solar.GetDimensions(w, h);
    if (pixel.x < w && pixel.y < h && solar.Load(int3(pixel, 0)).a < -1e-5) {
        const float km = abs(scene.Load(int3(pixel, 0)).a);
        if (km > 0.0001 && km < WaterReflectionDistance * 0.001) InterlockedOr(wet, 1u);
    }
    GroupMemoryBarrierWithGroupSync();
    if (index == 0 && wet) {
        uint previous;
        demand.InterlockedOr(0, 1u, previous);
    }
}
