// Weapon.h - articulated first-person electromagnetic weapon renderer (WPN1 v1).
// Loads assets/weapons/pistol_em.wpn (tools/weapons/cook_em_pistol.py), renders depth into
// Characters' local 2048^2 shadow map, and shades into Exolune's shared Forward HDR + sunPart +
// TAA velocity targets with live finger contact AO and dynamic EM muzzle-flash lighting.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl.h>
#include <array>
#include <cstdint>
#include <string>
#include <vector>
#include "EmPistolState.h"

class Weapon {
public:
    static constexpr UINT MaxTextures = 4;
    static constexpr UINT DescriptorCount = MaxTextures; // 4 SRVs (albedo, normal BC5, ORM, emissive)
    static constexpr UINT PartCount = EmPistol::PartCount;

    struct Anchor {
        std::string name;
        DirectX::XMFLOAT3 pos = {};
        DirectX::XMFLOAT3 fwd = {};
        DirectX::XMFLOAT3 up = {};
        float extra = 0.0f;
    };

    Weapon() = default;
    ~Weapon() = default;

    bool Ready() const { return mReady; }
    bool Visible() const { return mReady && mVisible; }

    const Anchor* FindAnchor(const char* name) const;
    void ApplyAnchors(EmPistol::EmPistolAnchors& dst) const;

    void Initialize(ID3D12Device* device, ID3D12GraphicsCommandList* cmd,
                    ID3D12DescriptorHeap* heap, UINT baseDescriptor,
                    const std::wstring& wpnPath,
                    DXGI_FORMAT hdrFormat, DXGI_FORMAT sunFormat, DXGI_FORMAT velocityFormat);
    void ReleaseUploads() { mUploads.clear(); }
    void SetFrameSlot(UINT slot);

    void Update(const EmPistol::WeaponRenderState& state, bool historyValid,
                DirectX::FXMMATRIX viewProj, UINT screenWidth, UINT screenHeight,
                UINT charShadowSize = 2048, bool hasCharFingers = true);

    // Draws into the currently bound character local shadow map DSV/viewport (e.g. Characters::DrawShadows extra callback).
    void DrawShadow(ID3D12GraphicsCommandList* cmd, DirectX::FXMMATRIX shadowViewProj);

    // Draws into the shared 3-RTV Forward HDR + sunPart + TAA velocity pass (reversed-Z GREATER depth).
    void Draw(ID3D12GraphicsCommandList* cmd,
              D3D12_GPU_VIRTUAL_ADDRESS frameCbv,
              D3D12_GPU_VIRTUAL_ADDRESS charFrameCbv,
              D3D12_GPU_DESCRIPTOR_HANDLE luts,
              D3D12_GPU_DESCRIPTOR_HANDLE planetMap,
              D3D12_GPU_DESCRIPTOR_HANDLE charShadow,
              D3D12_GPU_DESCRIPTOR_HANDLE cityShadow,
              D3D12_GPU_DESCRIPTOR_HANDLE shipShadow);

private:
    using Resource = Microsoft::WRL::ComPtr<ID3D12Resource>;

    struct VertexGpu {
        float pos[3];
        float normal[3];
        float tangent[4];
        float uv[2];
        uint32_t partId;
    };
    static_assert(sizeof(VertexGpu) == 52, "Weapon::VertexGpu must match Weapon.hlsli and WPN1 v1.");

    struct MaterialGpu {
        float baseColor[4];
        float emissive[3];
        float roughness;
        float metallic;
        float normalScale;
        float aoStrength;
        uint32_t role;
        int32_t tex[4];
    };
    static_assert(sizeof(MaterialGpu) == 64, "Weapon::MaterialGpu must match Weapon.hlsli and WPN1 v1.");

    struct DrawRange {
        uint32_t firstIndex = 0;
        uint32_t indexCount = 0;
        uint32_t materialId = 0;
    };

    struct FrameConstants {
        DirectX::XMFLOAT4X4 currWorld[PartCount];
        DirectX::XMFLOAT4X4 prevClip[PartCount];
        DirectX::XMFLOAT4 emissive; // x: coilHeat, y: chargeLedLevel, z: muzzleFlash, w: hasCharFingers
        DirectX::XMFLOAT4 ledColor; // rgb: linear LED tint, w: historyValid
        DirectX::XMFLOAT4 screen;   // xy: target dimensions, z: 1/charShadowSize, w: pad
    };
    static constexpr size_t FrameSlotBytes = (sizeof(FrameConstants) + 255u) & ~size_t(255u);
    static constexpr size_t NullCharFrameBytes = 1024u; // >= sizeof(CharFrame) in Characters.hlsli

    bool mReady = false;
    bool mVisible = false;
    bool mHasPrev = false;
    UINT mFrameSlot = 0;

    DirectX::XMFLOAT3 mBoundsLo = {}, mBoundsHi = {};
    std::vector<DrawRange> mDraws;
    std::vector<Anchor> mAnchors;
    std::array<DirectX::XMFLOAT4X4, PartCount> mPrevClip = {};

    Resource mVertices, mIndices, mMaterials;
    Resource mConstants, mNullCharFrame, mFallbackTex;
    std::vector<Resource> mTextures;
    std::vector<Resource> mUploads;

    char* mFrameBase = nullptr;
    FrameConstants* mFramePtr = nullptr;

    D3D12_INDEX_BUFFER_VIEW mIndexView = {};
    D3D12_GPU_DESCRIPTOR_HANDLE mTextureTable = {};
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mRootSignature;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mDrawPso, mShadowPso;
};
