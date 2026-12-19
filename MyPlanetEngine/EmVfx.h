// EmVfx.h - Grounded electromagnetic coilgun VFX + 2-slot dynamic flash lights.
// Split cleanly into:
//   - DrawComposite: soft-depth impact dust/snow/mist puffs, muzzle ozone vapor wisps, and compact
//     emissive glare cores rendered into mComposite before mGlare.Draw (reading sceneDepthTex).
//   - DrawOverlay: crisp post-TAA muzzle EM micro-arc wedges, traveling kinetic tungsten tracer streaks,
//     incandescent velocity-stretched spark needles, water impact ripple rings, and ballistic debris
//     rendered into mShip.OverlayTarget() against hardware reversed-Z depth.
// Zero draw calls and zero per-shot GPU heap allocations when idle.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl.h>
#include <array>
#include <cstdint>
#include <vector>
#include "FlightDynamics.h"
#include "EmBallistics.h"

class EmVfx {
public:
    static constexpr UINT InFlightCount = 2;
    static constexpr UINT MaxOverlayPrims = 512;
    static constexpr UINT MaxCompositePrims = 256;

    EmVfx() = default;
    ~EmVfx();
    EmVfx(const EmVfx&) = delete;
    EmVfx& operator=(const EmVfx&) = delete;

    void Initialize(ID3D12Device* device,
                    DXGI_FORMAT compositeFormat,
                    DXGI_FORMAT overlayFormat,
                    DXGI_FORMAT depthFormat = DXGI_FORMAT_D32_FLOAT);
    void SetFrameSlot(UINT slot) { mFrameSlot = slot & 1u; }
    void Reset();

    // Trigger muzzle EM micro-arc, lateral rail-vent sparks, ozone vapor wisp, bloom core & muzzle light.
    void OnShotFired(const Vec3d& muzzleWorld, const Vec3d& muzzleDirWorld,
                     const Vec3d& bodyCentre, bool airless);

    // Trigger material-specific impact VFX (sparks, debris, water ripples/geyser, soft dust, impact light).
    void OnImpact(const EmImpactEvent& ev, const Vec3d& bodyCentre);

    // Advance ballistic sparks, debris, water ripples, puffs, and dynamic light decay timers.
    void Update(double dt, const Vec3d& localWind, double gravity, bool airless);

    // Pack active VFX + traveling ballistic tracers into the current frame slot's GPU upload buffers.
    void PrepareUpload(const Vec3d& camPos,
                       const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ,
                       const Vec3d& sunDirWorld, float sunElev, bool airless,
                       const std::vector<EmSlugTracer>& tracers);

    // Populate FrameConstants::emLightPos[2] and emLightColor[2] (zeroed cleanly when idle).
    void FillDynamicLights(const Vec3d& camPos,
                           const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ,
                           float sunElev, bool airless,
                           DirectX::XMFLOAT4 outPos[2], DirectX::XMFLOAT4 outColor[2]) const;

    bool HasCompositeWork() const { return mCompositeCount > 0; }
    bool HasOverlayWork() const { return mOverlayCount > 0; }

    // Draw into mComposite (while mDepthStencilBuffer is in PIXEL_SHADER_RESOURCE, before mGlare.Draw).
    void DrawComposite(ID3D12GraphicsCommandList* cmd,
                       D3D12_GPU_VIRTUAL_ADDRESS frameCbv,
                       D3D12_GPU_DESCRIPTOR_HANDLE sceneDepthSrv) const;

    // Draw into mShip.OverlayTarget() (post-TAA, hardware reversed-Z GREATER depth test, DepthWrite=0).
    void DrawOverlay(ID3D12GraphicsCommandList* cmd,
                     D3D12_GPU_VIRTUAL_ADDRESS frameCbv) const;

private:
    struct PrimGpu {
        DirectX::XMFLOAT4 p0;
        DirectX::XMFLOAT4 p1;
        DirectX::XMFLOAT4 color;
        DirectX::XMFLOAT4 params;
    };
    static_assert(sizeof(PrimGpu) == 64, "EmVfx::PrimGpu must match EmVfx.hlsli");

    struct FrameConstantsGpu {
        DirectX::XMFLOAT4 emSunColor;
        DirectX::XMFLOAT4 emSkyColor;
        DirectX::XMFLOAT4 emSunDirFace;
        DirectX::XMFLOAT4 emExtra;
    };
    static_assert(sizeof(FrameConstantsGpu) == 64, "EmVfx::FrameConstantsGpu must match EmVfx.hlsli");

    struct ArcFlash {
        bool active = false;
        Vec3d start = {};
        Vec3d end = {};
        float halfWidth = 0.03f;
        float age = 0.0f;
        float maxLife = 0.044f;
        float intensity = 1.0f;
        float seed = 0.0f;
        DirectX::XMFLOAT3 color = { 0.48f, 0.84f, 1.0f };
    };

    struct Spark {
        bool active = false;
        Vec3d pos = {};
        Vec3d birthPos = {};
        Vec3d vel = {};
        Vec3d up = {};
        float age = 0.0f;
        float maxLife = 0.25f;
        float halfWidth = 0.003f;
        float maxStretch = 0.08f;
        float drag = 1.6f;
        float intensity = 1.0f;
        float seed = 0.0f;
        DirectX::XMFLOAT3 tint = { 1.0f, 1.0f, 1.0f };
    };

    struct Ripple {
        bool active = false;
        Vec3d pos = {};
        Vec3d normal = {};
        float r0 = 0.12f;
        float r1 = 1.45f;
        float age = 0.0f;
        float maxLife = 0.55f;
        float opacity = 0.72f;
        float seed = 0.0f;
    };

    struct Debris {
        bool active = false;
        Vec3d pos = {};
        Vec3d vel = {};
        Vec3d up = {};
        float age = 0.0f;
        float maxLife = 0.70f;
        float radius = 0.016f;
        float drag = 0.45f;
        float spin = 0.0f;
        float spinRate = 0.0f;
        float opacity = 0.90f;
        float seed = 0.0f;
        float subtype = 0.0f; // 0 = solid chip, 1 = water streak, -1 = glass glint shard
        DirectX::XMFLOAT3 color = { 0.35f, 0.34f, 0.32f };
    };

    struct Puff {
        bool active = false;
        Vec3d pos = {};
        Vec3d vel = {};
        Vec3d up = {};
        float age = 0.0f;
        float maxLife = 0.65f;
        float r0 = 0.08f;
        float r1 = 0.48f;
        float drag = 2.8f;
        float lift = 0.35f;
        float spin = 0.0f;
        float spinRate = 0.0f;
        float opacity = 0.45f;
        float softDepth = 0.30f;
        float seed = 0.0f;
        bool ballisticVacuum = false;
        DirectX::XMFLOAT3 color = { 0.45f, 0.43f, 0.40f };
    };

    struct BloomCore {
        bool active = false;
        Vec3d pos = {};
        float r0 = 0.04f;
        float r1 = 0.09f;
        float age = 0.0f;
        float maxLife = 0.040f;
        float intensity = 2.5f;
        float softDepth = 0.06f;
        DirectX::XMFLOAT3 color = { 0.75f, 0.94f, 1.0f };
    };

    struct FlashLight {
        bool active = false;
        Vec3d posWorld = {};
        float age = 0.0f;
        float maxLife = 0.048f;
        float range = 8.5f;
        float softR2 = 0.065f;
        float peakPower = 2.8f;
        DirectX::XMFLOAT3 color = { 0.66f, 0.88f, 1.0f };
    };

    float NextRand();
    float RandRange(float lo, float hi);
    Vec3d RandomConeDir(const Vec3d& axis, double halfAngleRad);

    void SpawnArc(const Vec3d& a, const Vec3d& b, float halfW, float life,
                  const DirectX::XMFLOAT3& color, float intensity);
    void SpawnSpark(const Vec3d& pos, const Vec3d& birthPos, const Vec3d& vel, const Vec3d& up,
                    float life, float halfW, float maxStretch, float drag,
                    const DirectX::XMFLOAT3& tint, float intensity);
    void SpawnRipple(const Vec3d& pos, const Vec3d& normal, float r0, float r1, float life, float opacity);
    void SpawnDebris(const Vec3d& pos, const Vec3d& vel, const Vec3d& up,
                     float life, float radius, float drag, float opacity,
                     float subtype, const DirectX::XMFLOAT3& color);
    void SpawnPuff(const Vec3d& pos, const Vec3d& vel, const Vec3d& up,
                   float life, float r0, float r1, float drag, float lift,
                   float opacity, float softDepth, bool ballisticVacuum,
                   const DirectX::XMFLOAT3& color);
    void SpawnCore(const Vec3d& pos, float r0, float r1, float life,
                   const DirectX::XMFLOAT3& color, float intensity, float softDepth);

    bool mInitialized = false;
    UINT mFrameSlot = 0;
    uint32_t mRng = 0x5EEDBEEFu;
    float mClock = 0.0f;

    std::array<ArcFlash, 16> mArcs = {};
    std::array<Spark, 192> mSparks = {};
    std::array<Ripple, 24> mRipples = {};
    std::array<Debris, 160> mDebris = {};
    std::array<Puff, 128> mPuffs = {};
    std::array<BloomCore, 24> mCores = {};
    FlashLight mLights[2] = {};

    UINT mArcCursor = 0;
    UINT mSparkCursor = 0;
    UINT mRippleCursor = 0;
    UINT mDebrisCursor = 0;
    UINT mPuffCursor = 0;
    UINT mCoreCursor = 0;

    FrameConstantsGpu mFrameConstants = {};
    UINT mOverlayCount = 0;
    UINT mCompositeCount = 0;

    Microsoft::WRL::ComPtr<ID3D12RootSignature> mOverlayRoot;
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mCompositeRoot;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mOverlayPso;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mCompositePso;
    Microsoft::WRL::ComPtr<ID3D12Resource> mOverlayUpload[InFlightCount];
    Microsoft::WRL::ComPtr<ID3D12Resource> mCompositeUpload[InFlightCount];
    PrimGpu* mOverlayMapped[InFlightCount] = { nullptr, nullptr };
    PrimGpu* mCompositeMapped[InFlightCount] = { nullptr, nullptr };
};
