#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <d3d12.h>
#include <d3dcompiler.h>
#include <wrl.h>

// Deterministic admission of planetary plant tiles and their fine/coarse instances.
class PlanetPlantPlacement {
public:
    void Initialize(ID3D12Device*, ID3D12RootSignature* objectRoot);
    void Run(ID3D12GraphicsCommandList*, ID3D12RootSignature* objectRoot, ID3D12CommandSignature* dispatchSignature,
             D3D12_GPU_VIRTUAL_ADDRESS frame, ID3D12Resource* mesh, ID3D12Resource* facePlacement, ID3D12Resource* instances, ID3D12Resource* counters,
              D3D12_GPU_DESCRIPTOR_HANDLE materials, D3D12_GPU_DESCRIPTOR_HANDLE planetMap, D3D12_GPU_DESCRIPTOR_HANDLE tectonics,
             const void* placementConstants, UINT constantWords, UINT planes, UINT activeSlices = 7,
             D3D12_GPU_DESCRIPTOR_HANDLE foldTable = {}, ID3D12QueryHeap* tsHeap = nullptr, UINT tsBase = 0);
    // A jump of the camera: the kept ground starts again, its tables cleared at the next Run, so that a place's plants do
    // not depend on the places seen before it, to the last bit.
    void Reset() { mGroundReset = true; ++mResetEpoch; }
    UINT Epoch() const { return mResetEpoch; }
    UINT CacheFrame() const { return mCacheFrame; }
private:
    using Resource = Microsoft::WRL::ComPtr<ID3D12Resource>;
    using Pso = Microsoft::WRL::ComPtr<ID3D12PipelineState>;
    static const UINT TileCapacity = 524288, SourceCapacity = 262144, ScratchCapacity = 2 * SourceCapacity, ScratchEntryBytes = 80, MaxTiles = 512*512*7*3, ScanGroup = 256;
    Resource mRecords, mValues, mOffsets, mBlockSums, mBlockOffsets, mSuperSums, mSuperOffsets, mTotals;
    Resource mTiles, mTileDispatch, mMasks, mScratch;
    // Persistent split caches: fixed tile ground + habitat (128K * 8 slots * 224 B, full FP32) and per-plant/transport
    // exact ground (256K * 8 slots * 32 B), indexed via per-slot last-used frame for atomic pinning & LRU eviction.
    static const UINT TileBuckets = 1u << 17, PlantBuckets = 1u << 18, SlotsPerBucket = 8u;
    static const UINT TileSlots = TileBuckets * SlotsPerBucket;
    static const UINT PlantSlots = PlantBuckets * SlotsPerBucket;
    static const UINT TileStrideU4 = 14u, PlantStrideU4 = 2u;
    static const UINT64 ZeroChunkBytes = 16ull << 20;
    Resource mTileCache, mPlantCache, mCacheFrames, mCacheZero;
    // The light pass's tiles without a kept ground, and their dispatch (groups, 1, 1, count), reset from an upload buffer.
    static const UINT MissCapacity = 524288; // PlantPlacement.hlsli, PLANT_MISS_CAPACITY
    Resource mMisses, mMissArgs, mMissArgsReset;
    UINT mResetEpoch = 0, mCacheFrame = 1;
    bool mGroundReset = true;
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mScanRoot, mCompactRoot;
    Pso mCull, mGroundPass, mPlacement, mScan, mAdd, mCompact, mClear, mScatter;
    void Scan(ID3D12GraphicsCommandList*, UINT length);
};
