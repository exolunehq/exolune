#pragma once
#include "Ocean.h"

// The surf zone (Surf.hlsli, docs/spec-rivages.md): shallow water in a window that follows the camera along the shores.
class Surf {
public:
    static constexpr UINT N = 512, Drops = 262144; // cells of 1 m; shares of thrown water, as SurfDrop.hlsli
    void Initialize(ID3D12Device*, UINT width, UINT height, D3D12_CPU_DESCRIPTOR_HANDLE srv, D3D12_CPU_DESCRIPTOR_HANDLE uav, D3D12_GPU_DESCRIPTOR_HANDLE uavTable);
    // Where the window goes this frame. coastal: a shore can lie within it; reset: the waves' plane starts afresh.
    void Plan(double x, double y, double dt, bool coastal, bool reset);
    float Share() const { return mShare; } // 0 to 1, in the picture
    DirectX::XMFLOAT4 Origin() const;      // for the ocean's constants
    void Record(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS frame, D3D12_GPU_VIRTUAL_ADDRESS ocean,
        D3D12_GPU_DESCRIPTOR_HANDLE tectonics, D3D12_GPU_DESCRIPTOR_HANDLE waves);
    // After the objects' placement: the blocks at the sea's edge join the bed, for the next frame's steps (SurfRocks.hlsl).
    void Rocks(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS frame, D3D12_GPU_VIRTUAL_ADDRESS ocean, D3D12_GPU_VIRTUAL_ADDRESS stones,
        D3D12_GPU_VIRTUAL_ADDRESS stoneShapes, D3D12_GPU_VIRTUAL_ADDRESS outcrops, D3D12_GPU_VIRTUAL_ADDRESS outcropShapes, D3D12_GPU_VIRTUAL_ADDRESS counters);
    // The thrown water, summed on the screen once the scene's depth can be read; SurfSprayPS.hlsl reads it at the address returned.
    D3D12_GPU_VIRTUAL_ADDRESS Splat(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS frame, D3D12_GPU_DESCRIPTOR_HANDLE depth);
private:
    using Resource = Microsoft::WRL::ComPtr<ID3D12Resource>;
    struct Pass { int corner[2]; float rest[2]; int first[2]; float dt; UINT frame; float move[2]; UINT start; float blend; };
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mRoot;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mBedPass, mStep, mStepSecond, mSurfacePass, mSprayPass, mSplatPass, mRocksPass, mRocksBedPass;
    Resource mState[2], mDrift[2], mHalf, mBed, mRock, mWet, mHits, mDrops, mSums, mSurface;
    D3D12_GPU_DESCRIPTOR_HANDLE mSurfaceUav = {};
    double mOrigin[2] = {}, mTime = 0.0;
    int mCorner[2] = {}, mLast[2] = {};
    UINT mWidth = 0, mHeight = 0, mFilled = 0, mNow = 0, mFrame = 0, mSteps = 0;
    float mShare = 0.0f, mDt = 0.0f, mMove[2] = {};
    bool mActive = false, mStart = false, mSurfaceRead = false, mSumsRead = false;
};
