#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl.h>
#include <array>
#include <cmath>
#include <string>

// Experimental local ocean. Kept independent of the terrain and of the former analytic ocean.
class Ocean {
public:
    static constexpr UINT DescriptorCount = 256;
    static constexpr UINT N = 256, Cascades = 4, Mips = 9, FoamN = 512, FoamMips = 10;
    void Initialize(ID3D12Device*, ID3D12DescriptorHeap*, UINT descriptorBase);
    void SetFrameSlot(UINT slot) { mFrameSlot = slot & 1u; }
    void RetireSlot(UINT slot);
    void Update(ID3D12GraphicsCommandList*, double originX, double originY, double time, float dt, bool reset, float elevation);
    // The surf window (Surf.h) and the sea it receives: significant height (m) and the angle it travels to.
    void SetSurf(const DirectX::XMFLOAT4& origin, float height, float angle) {
        mCpuConstants.surfOrigin = origin;
        mCpuConstants.surfSea = { height, height < 1.5625f ? 2.5f : height > 7.5f ? 12.0f : 1.6f * height, std::cos(angle), std::sin(angle) };
    }
    static constexpr UINT SurfDescriptor = 252; // the group's spare ones: the surf's surface, read then written
    float SurfaceHeight() const;
    void SetWind(float speed, float directionDegrees, float swellHs); // a set sea: 90 km of fetch, a 120 m swell
    // The weather's sea (SeaState.h): speeds in m/s, angles in the waves' plane (radians), fetch and heights in m, period in s.
    // The waves keep their phases, so that the sea grows and turns without a jump.
    void SetSea(float speed, float angle, float fetch, float swellHs, float swellAngle, float swellPeriod);
    D3D12_GPU_VIRTUAL_ADDRESS ConstantsAddress() const { return mConstantsBuffer->GetGPUVirtualAddress() + UINT64(mFrameSlot) * 512; }
private:
    using Resource = Microsoft::WRL::ComPtr<ID3D12Resource>;
    struct Constants {
        DirectX::XMFLOAT4 lengths, kmin, kmax, wind, swell, settings, time;
        DirectX::XMFLOAT4 origin[4], foamOrigin[2], foamGrid[2];
        DirectX::XMINT4 foamSnap[2];
        DirectX::XMFLOAT4 foamParams, render, poreOrigin, streakOrigin, surfOrigin, surfSea;
    };
    struct Image { Resource resource; UINT size, layers, mips; };
    ID3D12Device* mDevice = nullptr;
    ID3D12DescriptorHeap* mHeap = nullptr;
    UINT mBase = 0, mStride = 0, mActive = 0, mFrameSlot = 0;
    Resource mConstantsBuffer, mH0, mSpectrum[2], mRows[2], mHeight, mHeightReadback;
    DirectX::XMFLOAT4* mHeightValues=nullptr;
    char* mConstantsBase = nullptr;
    Constants mCpuConstants = {};
    float mLastSurfaceHeight = 0.0f;
    bool mHeightValid = false;
    Image mImages[6]; // displacement, derivatives, slope moments, pores, foam ping 0 and 1
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mRoot;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mInit, mEvolve, mFftRows, mFftColumns,
        mMipWaves, mPores, mFoamUpdate, mMipSingle, mCameraHeight;
    bool mFirst = true, mSpectrumDirty = true;
    DirectX::XMINT2 mSnap[2] = {};
    D3D12_CPU_DESCRIPTOR_HANDLE Cpu(UINT) const;
    D3D12_GPU_DESCRIPTOR_HANDLE Gpu(UINT) const;
    UINT SrvMip(UINT group, UINT mip) const { return 6 + 60 * group + 3 * mip; }
    UINT UavMip(UINT group, UINT mip) const { return 36 + 60 * group + 3 * mip; }
    void Mipmaps(ID3D12GraphicsCommandList*, UINT group);
    void TransitionMip(ID3D12GraphicsCommandList*, UINT image, UINT mip,
        D3D12_RESOURCE_STATES before, D3D12_RESOURCE_STATES after);
};
