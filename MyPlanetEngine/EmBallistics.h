// EmBallistics.h - Grounded 960 m/s kinetic EM micro-slug ballistics with hybrid zero-stall
// CPU (City, Ship/V9Cabin, Lunar Domes, Airless Moons, WalkTerrain, Ocean) + 1-frame async
// GPU compute raycast (EmBallisticRay.hlsl over Exolune relief, CityGrade, water & SceneDepth).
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
#include "EmImpactMaterial.h"

class City;
struct WalkTerrain;

struct EmImpactEvent {
    Vec3d posWorld = {};
    Vec3d normalWorld = {};
    Vec3d incomingDir = {};
    double speed = 960.0;
    EmImpactMaterial material = EmImpactMaterial::Stone;
    bool ricochet = false;
    bool airless = false;
};

struct EmSlugTracer {
    Vec3d headWorld = {};
    Vec3d tailWorld = {};
    Vec3d velWorld = {};
    float age = 0.0f;
    float maxLife = 0.5f;
    bool ricochet = false;
};

class EmBallistics {
public:
    static constexpr UINT MaxSlugs = 16;
    static constexpr UINT MaxGpuRaysPerFrame = 4;
    static constexpr UINT InFlightCount = 2;
    static constexpr double DefaultMuzzleSpeed = 960.0; // m/s (Mach ~2.8 sea level)
    static constexpr double MaxRange = 450.0;           // m

    struct DomeTarget {
        Vec3d center = {};
        double radius = 0.0;
        double open = 0.0;
    };

    struct FireContext {
        Vec3d muzzleWorld = {};
        Vec3d aimOriginWorld = {};
        Vec3d aimDirWorld = {};
        Vec3d bodyCentre = {};
        double bodyRadius = 6378000.0;
        double gravity = 9.81;
        double airDensity = 1.0; // 0 in vacuum
        int activeMoon = -1;     // -1 for Exolune, >=0 for Airless::MoonSurface(activeMoon)

        // Optional CPU world collision surfaces.
        const City* city = nullptr;
        Vec3d cityCentre = {};
        const WalkTerrain* walkTerrain = nullptr;
        Vec3d walkPatchCentre = {}, walkPatchX = {}, walkPatchY = {};
        bool walkPatchValid = false;

        // Optional player ship & twin shuttle.
        bool shipValid = false;
        bool shipHasTransportRig = false;
        bool shipStairsOpen = false;
        double shipEnvelopeRadius = 6.7;
        double shipCabinDoorOpen = 0.0;
        Vec3d shipPos = {}, shipForward = {}, shipUp = {};

        bool twinValid = false;
        Vec3d twinPos = {};
        double twinRadius = 7.3;

        const DomeTarget* domes = nullptr;
        uint32_t domeCount = 0;
    };

    void Initialize(ID3D12Device* device);
    void SetFrameSlot(UINT slot) { mFrameSlot = slot & 1u; }
    void Reset();

    // Instant CPU obstruction probe from eye along look dir for smooth near-wall weapon pullback [0..1].
    double WallObstruction(const FireContext& ctx, double probeLength = 0.62) const;

    // Fires one kinetic EM micro-slug, running immediate CPU collision + queuing GPU Exolune ray.
    // Returns the resolved launch direction (converged onto aim point so iron sights stay true).
    Vec3d Fire(const FireContext& ctx, double muzzleSpeed = DefaultMuzzleSpeed);

    // Returns true if GPU rays are queued to dispatch on this frame (lets D3DApp skip barriers when idle).
    bool HasPendingGpuRays() const { return !mQueuedRays.empty(); }

    // Dispatches queued Exolune terrain/depth rays.
    // Call while SceneDepthSrv is in NON_PIXEL_SHADER_RESOURCE | PIXEL_SHADER_RESOURCE (or NON_PIXEL_SHADER_RESOURCE).
    void QueueGpuRays(ID3D12GraphicsCommandList* cmd,
                      D3D12_GPU_VIRTUAL_ADDRESS frameCbv,
                      D3D12_GPU_DESCRIPTOR_HANDLE tectonicsSrv,
                      D3D12_GPU_DESCRIPTOR_HANDLE sceneDepthSrv,
                      UINT screenWidth, UINT screenHeight);

    // Reads back completed GPU rays for `completedSlot` after its fence completes (zero GPU stall).
    void ReadGpuRays(UINT completedSlot, std::vector<EmImpactEvent>& outImmediateImpacts);

    // Advances active slugs & deflected ricochets, emitting impacts as projectiles cross surfaces.
    void Update(double dt, std::vector<EmImpactEvent>& outImpacts);

    // Exports active kinetic streaks for EmVfx::DrawOverlay.
    void CollectTracers(std::vector<EmSlugTracer>& outTracers) const;

    uint32_t ActiveSlugCount() const;

private:
    struct CpuHit {
        bool hit = false;
        double distance = MaxRange;
        Vec3d pos = {};
        Vec3d normal = {};
        EmImpactMaterial material = EmImpactMaterial::Stone;
    };

    struct Slug {
        bool active = false;
        bool ricochet = false;
        bool airless = false;
        bool hasHit = false;
        uint32_t shotId = 0;
        Vec3d origin = {};
        Vec3d pos = {};
        Vec3d prevPos = {};
        Vec3d vel = {};
        Vec3d launchVel = {};
        Vec3d bodyCentre = {};
        Vec3d up0 = {};
        double gravity = 9.81;
        double dragCoeff = 0.00055;
        double speed0 = DefaultMuzzleSpeed;
        double traveled = 0.0;
        double hitDist = MaxRange;
        Vec3d hitPos = {};
        Vec3d hitNormal = {};
        EmImpactMaterial hitMat = EmImpactMaterial::Stone;
        float age = 0.0f;
        float maxLife = 0.55f;
    };

    struct GpuRayRequest {
        double originWorld[4];
        double velWorld[4];
        double camPosWorld[4];
        uint32_t meta[4];
    };
    static_assert(sizeof(GpuRayRequest) == 112, "EmRayRequest must match EmBallisticRay.hlsl.");

    struct GpuRayBatch {
        uint32_t rayBatchInfo[4];
        GpuRayRequest requests[MaxGpuRaysPerFrame];
    };
    static_assert(sizeof(GpuRayBatch) == 464, "EmRayBatch must match EmBallisticRay.hlsl.");

    struct GpuRayResult {
        uint32_t shotId, hit, material, pad;
        float hitDistance;
        float hitNormal[3];
    };
    static_assert(sizeof(GpuRayResult) == 32, "EmRayResult must match EmBallisticRay.hlsl.");

    struct PendingGpuRay {
        uint32_t shotId = 0;
        Vec3d origin = {};
        Vec3d vel = {};
        Vec3d camPos = {};
        Vec3d up0 = {};
        double maxDist = MaxRange;
        double gravity = 9.81;
        double dragCoeff = 0.00055;
    };

    CpuHit RayTestCpu(const FireContext& ctx, const Vec3d& origin, const Vec3d& dir, double maxDist, bool includeOcean) const;
    static Vec3d EvalParabolic(const Vec3d& origin, const Vec3d& vel, const Vec3d& up0,
                               double gravity, double dragCoeff, double dist);
    void EmitImpact(const Slug& s, std::vector<EmImpactEvent>& outImpacts);
    void SpawnRicochet(const Slug& parent, const Vec3d& hitPos, const Vec3d& hitNormal);
    double NextJitter();

    std::array<Slug, MaxSlugs> mSlugs = {};
    uint32_t mNextShotId = 1;
    uint32_t mWriteCursor = 0;
    uint64_t mRng = 0x517cc1b727220a95ULL;

    std::vector<PendingGpuRay> mQueuedRays;
    std::array<std::vector<PendingGpuRay>, InFlightCount> mInFlightRays;
    std::array<bool, InFlightCount> mSlotPending = { false, false };

    Microsoft::WRL::ComPtr<ID3D12RootSignature> mRayRoot;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mRayPso;
    std::array<Microsoft::WRL::ComPtr<ID3D12Resource>, InFlightCount> mRequestBuffers;
    std::array<Microsoft::WRL::ComPtr<ID3D12Resource>, InFlightCount> mResultBuffers;
    std::array<Microsoft::WRL::ComPtr<ID3D12Resource>, InFlightCount> mReadbackBuffers;
    UINT mFrameSlot = 0;
    bool mGpuReady = false;
};
