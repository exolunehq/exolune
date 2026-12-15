#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <d3d12.h>
#include <d3dcompiler.h>
#include <dxgi1_6.h>
#include <wrl.h>
#include <string>
#include <vector>
#include "PlanetFoliageReflection.hlsli"

// The plants placed on the planet (PlanetPlantPlacement), sorted by model and representation on the GPU, and drawn: the
// near ones as meshes, the far ones as impostors (docs/vegetation-planetaire.md). Up to twenty-nine models share the
// same bounded queues; the fourteen-model baseline remains compatible (docs/spec-diversite-vegetale.md).
class PlanetFoliage {
public:
    struct Sample { double placement, draw, total, sourcePlacement = 0, hizBuild = 0, hizCull = 0; bool hizActive = false; };
    static constexpr UINT DescriptorCount = FOLIAGE_MAX_MODELS * FOLIAGE_MESH_LODS * 7;
    bool Enabled() const { return mReady; }
    bool Diverse() const { return mDiverse; }
    bool ArtDirected() const { return mArtDirected; }
    bool GeneratedBank() const { return mGeneratedBank; }
    // Throws when the catalogue at `root` is missing or invalid; the plants then stay off.
    // hdr, sun: the scene's two render targets, its light and the surface's sunlit part (D3DApp::SunFormat).
    void Initialize(ID3D12Device*, ID3D12GraphicsCommandList*, ID3D12CommandSignature* dispatch, const std::wstring& root, DXGI_FORMAT hdr, DXGI_FORMAT sun,
                    DXGI_FORMAT depth, D3D12_CPU_DESCRIPTOR_HANDLE impostorCpu, D3D12_GPU_DESCRIPTOR_HANDLE impostorGpu, D3D12_CPU_DESCRIPTOR_HANDLE opticsCpu, int testLod=-1,
                    void (*flushUploads)(void*)=nullptr, void* flushCtx=nullptr);
    void ReleaseUploads() { mUploads.clear(); }
    void Reset();
    void SetFrameSlot(UINT slot) { mFrameSlot = slot & 1u; }
    void ClearStats();
    void Classify(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS frame,
                  ID3D12Resource* sourceInstances, ID3D12Resource* sourceCounters, D3D12_GPU_VIRTUAL_ADDRESS forestColumns, D3D12_GPU_DESCRIPTOR_HANDLE climate);
    void DrawShadows(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS frame, UINT cascade);
    void DrawWaterReflection(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS guardFrame,
                             D3D12_GPU_DESCRIPTOR_HANDLE atmosphere, D3D12_GPU_DESCRIPTOR_HANDLE planetMap,
                             D3D12_GPU_DESCRIPTOR_HANDLE foliageShadow);
    void Draw(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS frame,
              D3D12_GPU_DESCRIPTOR_HANDLE atmosphere, D3D12_GPU_DESCRIPTOR_HANDLE planetMap,
              D3D12_GPU_DESCRIPTOR_HANDLE foliageShadow);
    void DrawOccluders(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS frame,
                       D3D12_GPU_DESCRIPTOR_HANDLE atmosphere, D3D12_GPU_DESCRIPTOR_HANDLE planetMap,
                       D3D12_GPU_DESCRIPTOR_HANDLE foliageShadow, ID3D12QueryHeap* tsHeap = nullptr, UINT tsDepthEnd = 0);
    void CullOccluded(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS frame,
                      D3D12_GPU_DESCRIPTOR_HANDLE hiZ, UINT width, UINT height, UINT mips,
                      UINT viewportWidth, UINT viewportHeight);
    void DrawRemaining(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS frame,
                       D3D12_GPU_DESCRIPTOR_HANDLE atmosphere, D3D12_GPU_DESCRIPTOR_HANDLE planetMap,
                       D3D12_GPU_DESCRIPTOR_HANDLE foliageShadow);
    void ReadStats(UINT slot = 0); // only after that slot's fence
    std::wstring StatsText() const;
    void SaveStats(const std::wstring& capture, double placement, double draw, double total,
                   const std::vector<Sample>& samples) const;
private:
    using Resource = Microsoft::WRL::ComPtr<ID3D12Resource>;
    Resource mCanopyOptics;
    // Must match PlanetFoliageCommon.hlsli (cbuffer PlanetFoliageSettings) and PlanetFoliageDepth.hlsli (CullModel).
    struct Settings {
        UINT width, height, viewsX, viewsY;
        float boundsMin[3], radius;
        float boundsMax[3], crown;
        UINT species, reserved, materialCount, flags; // flags: 1 material atlas, 8 precomputed light, 16 masked by the HiZ
        float volumeParams[4];
        float depthBounds[4]; // imposteurs : profondeur reconstruite min, max, validité, erreur (PlanetFoliageDepth.hlsli)
        float rootForm[4]; // source base radius, flare height, root reach, crown width before adding roots
        float lodForm[4];
    };
    struct Detail {
        Resource vertices,indices,reversed,lighting,extra;
        Resource maps[3];
        D3D12_INDEX_BUFFER_VIEW view={},reverseView={};
        UINT indexCount=0;
        UINT textureSize=0;
    };
    struct Model {
        Resource meshVertices, meshIndices, impostor[2], meshMaps[3], meshLighting, impostorLighting[2];
        D3D12_INDEX_BUFFER_VIEW meshView = {}, meshReversedView = {};
        Resource meshIndicesReversed;
        Settings meshSettings = {}, proxySettings = {};
        UINT meshIndexCount = 0;
        UINT64 meshBytes = 0, proxyBytes = 0;
        float depthMin = 0, depthMax = 0, depthError = 0; bool depthValid = false;
        Resource extra;
        std::vector<Detail> details;
        UINT levelCount=1;
    };
    static const UINT SourceCapacity = 262144, QueueCapacity = 2 * SourceCapacity, Queues = 6,
        MaxModels = FOLIAGE_MAX_MODELS, ArgStride = 28, CounterBytes = FOLIAGE_ARGUMENT_BYTES;
    bool mReady = false;
    bool mDiverse = false;
    bool mArtDirected = false;
    bool mGeneratedBank = false;
    UINT mModelCount = 14;
    std::vector<std::string> mModelNames;
    bool mHiZFrame = false;
    bool mHiZSlot[2] = {};
    UINT mFrameSlot = 0;
    Model mModel[MaxModels];
    D3D12_GPU_DESCRIPTOR_HANDLE mImpostorTables[MaxModels][FOLIAGE_MESH_LODS] = {};
    Resource mQueues, mArguments, mReset, mReadback[2], mQuadIndices;
    Resource mMeshOrder,mMeshWind,mLevelCounts;
    Resource mVisibility, mCullModels, mCullStats, mCullReadback[2];
    D3D12_INDEX_BUFFER_VIEW mQuadView = {};
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mClassifyRoot, mDrawRoot;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mClassifyPso, mFinalizePso, mScatterPso, mProxyPso;
    // Les maillages en profondeur matérielle : leur profondeur seule, puis leur couleur en profondeur égale.
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mMeshDepthPso, mMeshShadePso, mMeshShadowPso;
    Microsoft::WRL::ComPtr<ID3D12CommandSignature> mIndirect, mDispatch;
    Microsoft::WRL::ComPtr<ID3D12CommandSignature> mMeshIndirect, mReflectionIndirect;
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mCullRoot;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mCullClearPso, mCullPso, mCullCountPso;
    void DrawRepresentation(ID3D12GraphicsCommandList*, D3D12_GPU_VIRTUAL_ADDRESS,
                            D3D12_GPU_DESCRIPTOR_HANDLE, D3D12_GPU_DESCRIPTOR_HANDLE,
                            D3D12_GPU_DESCRIPTOR_HANDLE, UINT rep, bool masked,
                            ID3D12QueryHeap* tsHeap = nullptr, UINT tsDepthEnd = 0);
    std::vector<Resource> mUploads;
    UINT mStats[36] = {}, mModelStats[2 * MaxModels] = {};
    UINT mLevelStats[MaxModels*FOLIAGE_MESH_LODS]={};
    UINT mTested = 0, mRejectedCandidates = 0, mRejected = 0;
};
