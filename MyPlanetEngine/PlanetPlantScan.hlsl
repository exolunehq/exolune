RWStructuredBuffer<uint2> inputValues : register(u0);
RWStructuredBuffer<uint2> offsets : register(u1);
RWStructuredBuffer<uint2> blockSums : register(u2);
cbuffer ScanSettings : register(b0) { uint length; };
groupshared uint2 sharedValues[512];

[numthreads(256,1,1)]
void ScanMain(uint3 group : SV_GroupID, uint lane : SV_GroupIndex) {
    uint index=group.x*256+lane;
    uint2 value=index<length ? inputValues[index] : uint2(0,0);
    // At stride s, each lane holds the sum of the s entries ending there.
    // Concatenate four adjacent ranges in integer arithmetic. Alternating
    // banks keep each stage immutable while the whole group reads it.
    uint2 sum=value;
    uint bank=0;
    [unroll] for (uint step=1; step<256; step*=4) {
        sharedValues[bank+lane]=sum;
        GroupMemoryBarrierWithGroupSync();
        if (lane>=step)   sum+=sharedValues[bank+lane-step];
        if (lane>=2*step) sum+=sharedValues[bank+lane-2*step];
        if (lane>=3*step) sum+=sharedValues[bank+lane-3*step];
        bank^=256u;
    }
    if (index<length) offsets[index]=sum-value;
    if (lane==255) blockSums[group.x]=sum;
}
[numthreads(256,1,1)]
void AddMain(uint id : SV_DispatchThreadID) {
    if (id<length) offsets[id]+=inputValues[id/256];
}
