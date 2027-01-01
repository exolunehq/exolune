#include "Surf.h"
#include "GpuHelpers.h"
#include "GroundObjectLayout.h"
#include <algorithm>
#include <cmath>
using namespace DirectX;

// SurfDrop.hlsli: two a pixel, three a block of 4, 16 and 64 pixels.
static UINT64 SumCount(UINT w, UINT h) {
    UINT64 n = 2 * UINT64(w) * h;
    for (UINT side : { 4u, 16u, 64u }) n += 3 * UINT64((w + side - 1) / side) * ((h + side - 1) / side);
    return n;
}

void Surf::Initialize(ID3D12Device* device, UINT width, UINT height, D3D12_CPU_DESCRIPTOR_HANDLE srv, D3D12_CPU_DESCRIPTOR_HANDLE uav,
    D3D12_GPU_DESCRIPTOR_HANDLE uavTable) {
    mSurfaceUav = uavTable; mWidth = width; mHeight = height;
    const UINT64 cells = UINT64(N) * N;
    auto buffer = [&](UINT64 bytes) { return CreateBuffer(device, bytes, D3D12_HEAP_TYPE_DEFAULT,
        D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS); };
    mState[0] = buffer(cells * 16); mState[1] = buffer(cells * 16); mHalf = buffer(cells * 16);
    mDrift[0] = buffer(cells * 16); mDrift[1] = buffer(cells * 16);
    mBed = buffer(cells * 4); mRock = buffer(cells * 4); mWet = buffer(cells * 4); mHits = buffer((4 + 4096) * 8);
    mDrops = buffer(UINT64(Drops) * 48); mSums = buffer(SumCount(width, height) * 4);
    const auto desc = CD3DX12_RESOURCE_DESC::Tex2D(DXGI_FORMAT_R16G16B16A16_FLOAT, N, N, 2, 1, 1, 0, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    const CD3DX12_HEAP_PROPERTIES heap(D3D12_HEAP_TYPE_DEFAULT);
    Check(device->CreateCommittedResource(&heap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_UNORDERED_ACCESS, nullptr,
        IID_PPV_ARGS(&mSurface)), "Surf texture creation failed.");
    device->CreateShaderResourceView(mSurface.Get(), nullptr, srv);
    device->CreateUnorderedAccessView(mSurface.Get(), nullptr, nullptr, uav);
    const CD3DX12_DESCRIPTOR_RANGE tectonics[2] = { CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 6, 18),
        CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 2, 60) };
    const CD3DX12_DESCRIPTOR_RANGE waves(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 6, 11), out(D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 1, 6),
        depth(D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 53);
    CD3DX12_ROOT_PARAMETER params[21];
    params[0].InitAsConstantBufferView(0);
    params[1].InitAsConstantBufferView(1);
    params[2].InitAsConstants(sizeof(Pass) / 4, 2);
    params[3].InitAsDescriptorTable(2, tectonics);
    params[4].InitAsDescriptorTable(1, &waves);
    params[5].InitAsDescriptorTable(1, &out);
    for (UINT i = 0; i < 6; ++i) params[6 + i].InitAsUnorderedAccessView(i); // Surf.hlsli
    params[12].InitAsUnorderedAccessView(7);
    params[13].InitAsUnorderedAccessView(8);
    params[14].InitAsUnorderedAccessView(9);
    params[15].InitAsUnorderedAccessView(10);
    params[16].InitAsDescriptorTable(1, &depth);
    params[17].InitAsUnorderedAccessView(11);
    for (UINT i = 0; i < 3; ++i) params[18 + i].InitAsShaderResourceView(i); // SurfRocks.hlsl
    const CD3DX12_STATIC_SAMPLER_DESC samplers[2] = { CD3DX12_STATIC_SAMPLER_DESC(2, D3D12_FILTER_MIN_MAG_MIP_LINEAR),
        CD3DX12_STATIC_SAMPLER_DESC(4, D3D12_FILTER_MIN_MAG_MIP_LINEAR, D3D12_TEXTURE_ADDRESS_MODE_CLAMP,
            D3D12_TEXTURE_ADDRESS_MODE_CLAMP, D3D12_TEXTURE_ADDRESS_MODE_CLAMP) };
    mRoot = CreateRootSignature(device, CD3DX12_ROOT_SIGNATURE_DESC(_countof(params), params, 2, samplers));
    auto pipeline = [&](const wchar_t* path, Microsoft::WRL::ComPtr<ID3D12PipelineState>& target) {
        const auto code = LoadShader(path);
        D3D12_COMPUTE_PIPELINE_STATE_DESC d = {};
        d.pRootSignature = mRoot.Get(); d.CS = CD3DX12_SHADER_BYTECODE(code.Get());
        Check(device->CreateComputePipelineState(&d, IID_PPV_ARGS(&target)), "Surf pipeline creation failed.");
    };
    pipeline(L"SurfBed.cso", mBedPass); pipeline(L"SurfStep.cso", mStep); pipeline(L"SurfStepSecond.cso", mStepSecond);
    pipeline(L"SurfSurface.cso", mSurfacePass); pipeline(L"SurfSpray.cso", mSprayPass); pipeline(L"SurfSplat.cso", mSplatPass);
    pipeline(L"SurfRocks.cso", mRocksPass); pipeline(L"SurfRocksBed.cso", mRocksBedPass);
}

XMFLOAT4 Surf::Origin() const {
    auto part = [](double v) { return float(v / N - std::floor(v / N)); };
    return { part(mOrigin[0]), part(mOrigin[1]), 1.0f / N, mShare };
}

void Surf::Plan(double x, double y, double dt, bool coastal, bool reset) {
    const double dx = x - mOrigin[0], dy = y - mOrigin[1];
    mOrigin[0] = x; mOrigin[1] = y; ++mFrame;
    mMove[0] = float(dx); mMove[1] = float(dy);
    const int corner[2] = { int(std::floor(x)) - int(N / 2), int(std::floor(y)) - int(N / 2) };
    // Faster than 16 cells a frame, the surf is a blur the window cannot follow.
    if (!coastal || reset || std::max(std::abs(dx), std::abs(dy)) > 16.0) { mActive = false; mShare = 0.0f; mFilled = 0; mSteps = 0; }
    if (!coastal) return;
    if (!mActive) { // a fresh window, held in place while its bed is read
        mActive = true; mStart = true; mFilled = 0; mTime = 0.0;
        for (int i = 0; i < 2; ++i) mCorner[i] = mLast[i] = corner[i];
    }
    if (mFilled < N) return;
    for (int i = 0; i < 2; ++i) mCorner[i] = corner[i];
    mTime += dt;
    mSteps = std::min(3u, UINT((mTime + 1e-6) * 60.0)); // a slower picture slows the surf rather than the game
    mTime = std::min(std::max(0.0, mTime - mSteps / 60.0), 1.0 / 60.0);
    mDt = float(dt);
    mShare = std::min(1.0f, mShare + float(dt));
}

void Surf::Record(ID3D12GraphicsCommandList* cmd, D3D12_GPU_VIRTUAL_ADDRESS frame, D3D12_GPU_VIRTUAL_ADDRESS ocean,
    D3D12_GPU_DESCRIPTOR_HANDLE tectonics, D3D12_GPU_DESCRIPTOR_HANDLE waves) {
    constexpr auto readAll = D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    auto change = [&](ID3D12Resource* r, D3D12_RESOURCE_STATES a, D3D12_RESOURCE_STATES b) {
        const auto barrier = CD3DX12_RESOURCE_BARRIER::Transition(r, a, b); cmd->ResourceBarrier(1, &barrier); };
    if (!mActive) {
        if (!mSurfaceRead) { change(mSurface.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, readAll); mSurfaceRead = true; }
        return;
    }
    Pass pass = { { mCorner[0], mCorner[1] }, { float(mCorner[0] + 0.5 - mOrigin[0]), float(mCorner[1] + 0.5 - mOrigin[1]) },
        { 0, 0 }, 1.0f / 60.0f, mFrame, { mMove[0], mMove[1] }, 0, 1.0f };
    cmd->SetComputeRootSignature(mRoot.Get());
    cmd->SetComputeRootConstantBufferView(0, frame);
    cmd->SetComputeRootConstantBufferView(1, ocean);
    cmd->SetComputeRootDescriptorTable(3, tectonics);
    cmd->SetComputeRootDescriptorTable(4, waves);
    cmd->SetComputeRootDescriptorTable(5, mSurfaceUav);
    auto states = [&] {
        cmd->SetComputeRootUnorderedAccessView(6, mState[mNow]->GetGPUVirtualAddress());
        cmd->SetComputeRootUnorderedAccessView(8, mState[1 - mNow]->GetGPUVirtualAddress());
        cmd->SetComputeRootUnorderedAccessView(14, mDrift[mNow]->GetGPUVirtualAddress());
        cmd->SetComputeRootUnorderedAccessView(15, mDrift[1 - mNow]->GetGPUVirtualAddress());
    };
    states();
    cmd->SetComputeRootUnorderedAccessView(7, mHalf->GetGPUVirtualAddress());
    cmd->SetComputeRootUnorderedAccessView(9, mBed->GetGPUVirtualAddress());
    cmd->SetComputeRootUnorderedAccessView(10, mWet->GetGPUVirtualAddress());
    cmd->SetComputeRootUnorderedAccessView(11, mHits->GetGPUVirtualAddress());
    cmd->SetComputeRootUnorderedAccessView(12, mDrops->GetGPUVirtualAddress());
    auto run = [&](ID3D12PipelineState* pso, UINT x, UINT y) {
        cmd->SetPipelineState(pso);
        cmd->SetComputeRoot32BitConstants(2, sizeof(Pass) / 4, &pass, 0);
        cmd->Dispatch(x, y, 1);
        const auto barrier = CD3DX12_RESOURCE_BARRIER::UAV(nullptr); cmd->ResourceBarrier(1, &barrier);
    };
    auto fill = [&](int x, int y, UINT width, UINT height) {
        pass.first[0] = x; pass.first[1] = y;
        run(mBedPass.Get(), (width + 7) / 8, (height + 7) / 8);
    };
    if (mFilled < N) { // the whole window, over eight frames
        fill(mCorner[0], mCorner[1] + int(mFilled), N, N / 8);
        mFilled += N / 8;
        return;
    }
    // The strips uncovered since the last frame. Corners are filled twice, to the same values.
    const int sx = mCorner[0] - mLast[0], sy = mCorner[1] - mLast[1];
    if (sx) fill(sx > 0 ? mLast[0] + int(N) : mCorner[0], mCorner[1], UINT(std::abs(sx)), N);
    if (sy) fill(mCorner[0], sy > 0 ? mLast[1] + int(N) : mCorner[1], N, UINT(std::abs(sy)));
    mLast[0] = mCorner[0]; mLast[1] = mCorner[1];
    for (UINT i = 0; i < mSteps; ++i) {
        pass.start = mStart; mStart = false;
        run(mStep.Get(), N / 8, N / 8);
        run(mStepSecond.Get(), N / 8, N / 8);
        mNow = 1 - mNow; states();
    }
    pass.dt = mDt; pass.blend = float(mTime * 60.0);
    if (mSurfaceRead) change(mSurface.Get(), readAll, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    run(mSurfacePass.Get(), N / 8, N / 8);
    change(mSurface.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, readAll); mSurfaceRead = true;
    run(mSprayPass.Get(), Drops / 256, 1);
}

D3D12_GPU_VIRTUAL_ADDRESS Surf::Splat(ID3D12GraphicsCommandList* cmd, D3D12_GPU_VIRTUAL_ADDRESS frame, D3D12_GPU_DESCRIPTOR_HANDLE depth) {
    if (mSumsRead) {
        const auto write = CD3DX12_RESOURCE_BARRIER::Transition(mSums.Get(), D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        cmd->ResourceBarrier(1, &write);
    }
    cmd->SetComputeRootSignature(mRoot.Get()); cmd->SetPipelineState(mSplatPass.Get());
    cmd->SetComputeRootConstantBufferView(0, frame);
    cmd->SetComputeRootUnorderedAccessView(12, mDrops->GetGPUVirtualAddress());
    cmd->SetComputeRootUnorderedAccessView(13, mSums->GetGPUVirtualAddress());
    cmd->SetComputeRootDescriptorTable(16, depth);
    struct { UINT width, height, clearing; float shown; } pass = { mWidth, mHeight, 1, mShare };
    cmd->SetComputeRoot32BitConstants(2, 4, &pass, 0);
    cmd->Dispatch(UINT((SumCount(mWidth, mHeight) + 255) / 256), 1, 1);
    const auto cleared = CD3DX12_RESOURCE_BARRIER::UAV(mSums.Get()); cmd->ResourceBarrier(1, &cleared);
    pass.clearing = 0;
    cmd->SetComputeRoot32BitConstants(2, 4, &pass, 0);
    cmd->Dispatch(Drops / 256, 1, 1);
    const auto read = CD3DX12_RESOURCE_BARRIER::Transition(mSums.Get(), D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
    cmd->ResourceBarrier(1, &read); mSumsRead = true;
    return mSums->GetGPUVirtualAddress();
}

void Surf::Rocks(ID3D12GraphicsCommandList* cmd, D3D12_GPU_VIRTUAL_ADDRESS frame, D3D12_GPU_VIRTUAL_ADDRESS ocean, D3D12_GPU_VIRTUAL_ADDRESS stones,
    D3D12_GPU_VIRTUAL_ADDRESS stoneShapes, D3D12_GPU_VIRTUAL_ADDRESS outcrops, D3D12_GPU_VIRTUAL_ADDRESS outcropShapes, D3D12_GPU_VIRTUAL_ADDRESS counters) {
    if (!mActive || mFilled < N) return;
    Pass pass = {};
    pass.frame = mFrame;
    for (int i = 0; i < 2; ++i) { pass.corner[i] = mCorner[i]; pass.rest[i] = float(mCorner[i] + 0.5 - mOrigin[i]); }
    cmd->SetComputeRootSignature(mRoot.Get());
    cmd->SetComputeRootConstantBufferView(0, frame);
    cmd->SetComputeRootConstantBufferView(1, ocean);
    cmd->SetComputeRootUnorderedAccessView(6, mState[mNow]->GetGPUVirtualAddress());
    cmd->SetComputeRootUnorderedAccessView(9, mBed->GetGPUVirtualAddress());
    cmd->SetComputeRootUnorderedAccessView(17, mRock->GetGPUVirtualAddress());
    cmd->SetComputeRootShaderResourceView(20, counters);
    const auto done = CD3DX12_RESOURCE_BARRIER::UAV(nullptr);
    auto mark = [&](D3D12_GPU_VIRTUAL_ADDRESS list, D3D12_GPU_VIRTUAL_ADDRESS shapes, UINT count, UINT capacity, int outcrop) {
        pass.first[0] = int(count); pass.first[1] = outcrop;
        cmd->SetComputeRootShaderResourceView(18, list);
        cmd->SetComputeRootShaderResourceView(19, shapes);
        cmd->SetComputeRoot32BitConstants(2, sizeof(Pass) / 4, &pass, 0);
        cmd->Dispatch(capacity / 64, 1, 1);
    };
    cmd->SetPipelineState(mRocksPass.Get());
    mark(stones, stoneShapes, 5, CLASS_CAPACITY, 0); // COUNT_PLACED, ObjectPlacement.hlsl
    mark(outcrops, outcropShapes, COUNT_OUTCROPS, OUTCROP_CAPACITY, 1);
    cmd->ResourceBarrier(1, &done);
    cmd->SetPipelineState(mRocksBedPass.Get());
    cmd->Dispatch(N / 8, N / 8, 1);
    cmd->ResourceBarrier(1, &done);
}
