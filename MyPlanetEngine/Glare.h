// Glare.h - the lens's glare (GlareDown.hlsl, GlareUp.hlsl; docs/recherche-halo.md): the composite image halved level
// after level, then summed back up; the tone map spreads the finest level over the image (ToneMap.hlsl). The composite
// itself is left untouched, so stellar visibility reads the sky without the veil. Its own descriptor heaps: an SRV and an
// RTV per level, the composite's SRV last. Normal rendering; MYPLANETENGINE_GLARE=0 disables it for inspection.
#pragma once

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <wrl.h>
#include <d3d12.h>

class Glare {
public:
    static const UINT MaxLevels = 14; // up to 16384 px screen side
    // One level per octave of angle, from half the screen down to a pixel or two.
    // Places per-level SRVs directly in the caller's shader-visible descriptor heap at [srvCpu, srvGpu].
    void Initialize(ID3D12Device* device, UINT width, UINT height, DXGI_FORMAT format,
                    D3D12_CPU_DESCRIPTOR_HANDLE srvCpu, D3D12_GPU_DESCRIPTOR_HANDLE srvGpu, UINT srvStep);
    // Reads compositeSrv (already in PIXEL_SHADER_RESOURCE) using the already-bound main descriptor heap.
    // The levels are left readable for the tone map; Release returns them to render targets after it.
    void Draw(ID3D12GraphicsCommandList* list, D3D12_GPU_DESCRIPTOR_HANDLE compositeSrv);
    void Release(ID3D12GraphicsCommandList* list);
    // The finest level, summed with all coarser ones, as a shader resource in another heap (the tone map's t8).
    void CreateSummedSrv(ID3D12Device* device, D3D12_CPU_DESCRIPTOR_HANDLE destination) const;
private:
    Microsoft::WRL::ComPtr<ID3D12Resource> mGlare;
    Microsoft::WRL::ComPtr<ID3D12DescriptorHeap> mRtvHeap;
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mRootSignature;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mDownPSO, mUpPSO;
    D3D12_GPU_DESCRIPTOR_HANDLE mSrvGpuBase = {};
    UINT mLevels = 0, mWidth = 0, mHeight = 0, mSrvSize = 0, mRtvSize = 0;
    DXGI_FORMAT mFormat = DXGI_FORMAT_UNKNOWN;
};
