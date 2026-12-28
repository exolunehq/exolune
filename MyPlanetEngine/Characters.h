// Characters.h - rigged, textured, animated characters driven by ozz-animation and DX12 compute skinning.
// Loads a cooked CHR1 bank (tools/characters/cook.py), evaluates skeletal clips on CPU, runs GPU compute
// skinning once per frame, renders a local 0-35 m dynamic shadow map, and shades into Exolune's shared
// Forward HDR + sunPart + TAA velocity buffers.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl.h>
#include <array>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include "FlightFrame.h"
#include "PlayerBody.h"
#include "V9Deck.h"
#include "Gameplay.h"

class City;

namespace ozz {
namespace animation {
class Skeleton;
class Animation;
struct SamplingJob;
}
}

class Characters {
public:
    static constexpr UINT MaxTextures = 96;
    static constexpr UINT DescriptorCount = 1 + MaxTextures; // shadow SRV + 96 material texture SRVs
    static constexpr UINT ShadowSize = 2048;
    static constexpr float ShadowSpanM = 48.0f;
    static constexpr float ShadowCentreLimitM = 18.0f, ShadowEyeM = 60.0f, ShadowFarM = 140.0f;
    static constexpr double PlanetRadiusM = 6378000.0;
    static constexpr int ClipCount = 6; // 0 idle, 1 walk, 2 talk, 3 sit_idle, 4 sit_talk, 5 interact

    struct SequenceFrame {
        Gameplay::SequencePhase phase = Gameplay::SequencePhase::Dormant;
        double clock = 0.0;
        bool shuttleValid = false;
        bool cockpitCamera = false;
        bool playerPilot = false;
        // Seconds since the passengers were released to leave; negative while they stay aboard.
        double leaveClock = -1.0;
        Vec3d pos = {}, left = {}, back = {}, up = {};
    };
    struct SequenceAnchor {
        bool valid = false;
        double x = 0.0, y = 0.0, z = 0.0, yaw = 0.0;
    };
    struct SequenceProgress {
        uint32_t done = 0, total = 0; // Every role participates in the sequence's completion gate.
        uint32_t passengersSeated = 0, passengers = 0;
    };

    Characters();
    ~Characters();

    bool Ready() const { return mReady; }
    bool Visible() const { return mReady && mVisible; }
    bool HasShadow() const { return Visible() && mFramePtr && mFramePtr->shadowBox.w > 0.5f; }
    bool HasPlayerBody() const { return mReady && mLocalCount!=0; }
    bool HasPilotBody() const { return HasPlayerBody() && mPilotFit; }
    bool HasWeaponBody() const { return HasPlayerBody() && mWeaponFit; }
    bool PlayerWeaponActive() const { return mPlayerVisible && mPlayerWeaponValid; }
    const EmPistol::Mat4f& PlayerWeaponWorld() const { return mPlayerWeaponWorld; }
    D3D12_GPU_VIRTUAL_ADDRESS OwnerFrameCbv() const {
        return mConstants ? mConstants->GetGPUVirtualAddress() + UINT64(mFrameSlot) * FrameSlotBytes : 0;
    }
    void CarryWalker(Vec3d translation) { mMotion.Carry(translation); }
    void CarryWalker(const V9Deck::Frame& from,const V9Deck::Frame& to) { V9Deck::Carry(mMotion,from,to); }
    UINT ActorCount() const { return UINT(mActors.size()); }
    bool HasSequence(Gameplay::SequenceId id) const;
    SequenceAnchor SequenceOrigin(Gameplay::SequenceId id) const;
    SequenceProgress SequenceState(Gameplay::SequenceId id) const;
    unsigned ReservedPassengerSeats() const;
    void ResetSequence(Gameplay::SequenceId id, bool alreadyAboard = false);
    DirectX::XMMATRIX Shadow() const;
    DirectX::XMFLOAT4 ShadowInfo() const;
    // LocalContacts b1. Each pose has a hip, chest and two knee/heel/ball chains.
    static constexpr int MaxContacts=12;
    struct ContactFrame {
        DirectX::XMUINT4 info{};
        DirectX::XMFLOAT4 joints[MaxContacts][8]{};
    };
    const ContactFrame& Contacts() const { return mContacts; }
    D3D12_GPU_DESCRIPTOR_HANDLE ShadowSrv() const { return mShadowSrv; }

    void Initialize(ID3D12Device* device, ID3D12GraphicsCommandList* cmd, ID3D12DescriptorHeap* heap, UINT baseDescriptor,
                    const std::wstring& folder, DXGI_FORMAT hdrFormat, DXGI_FORMAT sunFormat, DXGI_FORMAT velocityFormat, City& city);
    void ReleaseUploads() { mUploads.clear(); }
    void SetFrameSlot(UINT slot);

    void Update(double dt, bool historyValid, const Vec3d& camPos, const Vec3d& faceX, const Vec3d& faceY,
                const Vec3d& faceZ, DirectX::FXMMATRIX viewProj, const DirectX::XMFLOAT3& sunFace,
                UINT screenWidth, UINT screenHeight, const City& city, const SequenceFrame& sequence, const PlayerBodyFrame& player);
    void Skin(ID3D12GraphicsCommandList* cmd);
    void DrawShadows(ID3D12GraphicsCommandList* cmd,
                     const std::function<void(ID3D12GraphicsCommandList*, DirectX::FXMMATRIX)>& extra = {});
    void Draw(ID3D12GraphicsCommandList* cmd, D3D12_GPU_VIRTUAL_ADDRESS frameCbv,
              D3D12_GPU_DESCRIPTOR_HANDLE luts, D3D12_GPU_DESCRIPTOR_HANDLE planetMap,
              D3D12_GPU_DESCRIPTOR_HANDLE cityShadow, D3D12_GPU_DESCRIPTOR_HANDLE shipShadow);

private:
    using Resource = Microsoft::WRL::ComPtr<ID3D12Resource>;

    struct BoneMatrix {
        float c[16]; // column-major matching ozz::math::Float4x4
    };
    struct BonePose {
        DirectX::XMFLOAT4 real, dual;
    };
    static_assert(sizeof(BonePose) == 32, "BonePose must match CharDualQuat.");
    struct RestVertex {
        float pos[3], normal[3], tangent[4], uv[2];
        uint16_t joints[4];
        float weights[4];
        uint32_t material, pad;
    };
    static_assert(sizeof(RestVertex) == 80, "RestVertex must match Characters.hlsli.");

    struct MaterialGpu {
        DirectX::XMFLOAT4 baseColor, pbr;
        DirectX::XMINT4 textures;
        DirectX::XMFLOAT4 extra;
    };
    struct InstanceGpu {
        DirectX::XMFLOAT4X4 currModel;
        DirectX::XMFLOAT4X4 prevClipModel;
        DirectX::XMFLOAT4 tint;
        DirectX::XMUINT4 meta; // restFirstVertex, vertexCount, dstVertexOffset, boneBaseOffset
    };
    struct FrameConstants {
        DirectX::XMFLOAT4X4 shadow;
        DirectX::XMFLOAT4 screen;    // w, h, 1/shadowSize, actorCount
        DirectX::XMFLOAT4 shadowBox; // xyz centre, w enabled
        DirectX::XMFLOAT4 pilotPanel; // xyz display centre in face space, w enabled
        DirectX::XMFLOAT4 fingers[2][5][4]; // joint or tip xyz, occlusion radius in metres
        DirectX::XMFLOAT4 grips[2][2];      // two capsule endpoints per occupied control
    };
    static constexpr size_t FrameSlotBytes=(sizeof(FrameConstants)+255)&~size_t(255);

    struct IkJoints {
        int root = -1, pelvis = -1, neck = -1, head = -1;
        int thighL = -1, calfL = -1, footL = -1;
        int thighR = -1, calfR = -1, footR = -1;
        int eyelidL = -1, eyelidR = -1;
    };

    struct InfluenceGroup {
        std::array<uint16_t,4> joints; // dominant first, then other nonzero influences
        DirectX::XMFLOAT3 centre;
        float radius, blendRatio;
    };
    struct Model {
        std::string name;
        DirectX::XMFLOAT3 lo = {}, hi = {};
        float restRadius = 0.f;
        std::vector<InfluenceGroup> groups;
        uint32_t firstVertex = 0, vertexCount = 0, firstIndex = 0, indexCount = 0;
        float strideMeters = 1.45f;
        std::vector<BoneMatrix> invBind;
        std::unique_ptr<ozz::animation::Skeleton> skeleton;
        std::array<std::unique_ptr<ozz::animation::Animation>, ClipCount> clips; // 0 idle, 1 walk, 2 talk, 3 sit_idle, 4 sit_talk, 5 interact
        std::vector<int> meshToOzz; // maps canonical joint index -> ozz skeleton joint index
        IkJoints ik, legs;
        int spine=-1, neck=-1;
        struct Sole {
            std::vector<RestVertex> samples;
            int foot=-1, toe=-1; // canonical palette indices
            float middle=0;
            DirectX::XMFLOAT4 bind{}, toeLocal{};
        } soles[2];
    };

    struct Actor {
        uint32_t model = 0, clip = 0;
        float speed = 0.0f, phase = 0.0f, yaw = 0.0f;
        DirectX::XMFLOAT4 tint = { 1, 1, 1, 1 };
        std::vector<DirectX::XMFLOAT3> waypoints;
        double pathLength = 0.0, pathDist = 0.0, clipTime = 0.0;
        double walkCycle = 0.0, idleTime = 0.0;
        float walkWeight = 1.0f, curSpeed = 0.0f, pauseTimer = 0.0f;
        int lastWaypoint = -1;
        uint32_t dstVertexOffset = 0, boneBaseOffset = 0;
        int partnerIndex = -1;
        float cushionHeight = 0.0f;
        DirectX::XMFLOAT3 smoothAimLocal = { 0.0f, 1.58f, 3.0f };
        float aimBlend = 0.0f;
        float blinkTimer = 2.0f, blinkPhase = -1.0f;
        DirectX::XMFLOAT4X4 prevClipModel = {};
        DirectX::XMFLOAT4X4 modelToFace = {};
        float poseRadius = 0.f;
        bool hasPrev = false;
        bool isSequence = false, isPilot = false, pilotClaimed = false;
        Gameplay::SequenceId sequenceId = Gameplay::SequenceId::ShuttleBoarding;
        uint32_t waitClip = 0, seatClip = 3;
        float startDelay = 0.0f, seatYaw = -1.5707963f, sitBlend = 0.0f;
        double boardDist = 0.0;
        int boardPhase = 0; // 0=Wait, 1=Walk, 2=Turn, 3=Sit/Seated, 4=Stand, 5=Walk out, 6=Arrived
        std::vector<BonePose> prevBones;
    };

    void PrepareSoles(Model& m,const std::vector<RestVertex>& vertices);
    // Offsets are in local metres. The caller supplies the actual surface under each boot.
    struct Support {
        double base=0, yaw=0;
        std::function<double(double,double)> floor;
        double aft=0, stairs=0;
        bool descending=false;
    };
    struct Footprint {
        DirectX::XMFLOAT3 heel{},ball{};
        float bottom=0, edge=0;
        double deckLimit=-1.e6;
    };
    Footprint MeasureSole(const Model& m,int side,double yaw,const Support* deck=nullptr) const;
    double PlaceFeet(const Actor& actor,const Support& support);

    void LoadSequences(const std::wstring& folder, uint32_t modelCount);
    void UpdateSequenceActor(size_t i, double dt, bool historyValid, const Vec3d& camPos,
                             const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ,
                             DirectX::FXMMATRIX viewProj, const SequenceFrame& seq,
                             double& minDist2, DirectX::XMFLOAT3& clusterSum, UINT& nearCount);

    ContactFrame mContacts{};
    float mContactDistance[MaxContacts]{};
    void AddContacts(const Model& m,DirectX::FXMMATRIX model);

    struct Impl;
    std::unique_ptr<Impl> mImpl;

    double mAnchorLat = 0.0, mAnchorLon = 0.0;
    float mStrideMeters = 1.30f;
    uint32_t mJointCount = 0;
    uint32_t mTotalSkinnedVerts = 0;
    uint32_t mTotalBones = 0;
    bool mReady = false, mVisible = false, mShadowReadable = false, mSkinnedReadable = false;
    SequenceAnchor mBoardingOrigin;
    std::vector<size_t> mBoardingActors; // Manifest indices into mActors, excluding city bystanders.
    float mBoardingLastDelay = 0.0f; // the last boarder leaves first

    std::vector<std::string> mJointNames;
    std::vector<Model> mModels;
    std::vector<Actor> mActors;
    struct SkinJob { uint32_t actor, positionOnly; };
    std::vector<SkinJob> mSkinActors;
    std::vector<uint32_t> mCameraActors, mShadowActors;
    void PoseBounds(const Actor& actor, DirectX::XMVECTOR& lo, DirectX::XMVECTOR& hi) const;
    void SelectActors(DirectX::FXMMATRIX viewProj);

    // A separate GPU slot keeps the player out of crowd placement, dialogue,
    // sequence indices and NPC visibility bounds. Only the eye pass hides the head.
    Actor mPlayer;
    PlayerMotion mMotion;
    bool mCrowdVisible=false, mPlayerVisible=false, mPilotFit=false, mWeaponFit=false, mPlayerWeaponValid=false;
    EmPistol::Mat4f mPlayerWeaponWorld = EmPistol::Mat4f::Identity();
    bool mExteriorCamera=false;
    uint32_t mLocalFirst=0, mLocalCount=0, mLocalShadowCount=0;
    uint32_t mLocalVertex=0, mLocalVertices=0;
    // The local cloth, hardware and helmet share one palette. Only the
    // selected pieces enter the owner and shadow index ranges.
    struct GearRange { uint32_t first=0, count=0; };
    GearRange mSleeves, mPressureGear, mHelmet;
    bool mEva=false, mHelmetOn=false;
    void DressPlayer(std::vector<RestVertex>& vertices,std::vector<uint32_t>& indices);
    void TailorPlayer(std::vector<RestVertex>& vertices, std::vector<uint32_t>& indices);
    uint32_t DrawBegin() const { return mCrowdVisible ? 0u : uint32_t(mActors.size()); }
    uint32_t DrawEnd() const { return uint32_t(mActors.size()) + uint32_t(mPlayerVisible); }
    const Actor& RenderActor(uint32_t i) const { return i==mActors.size()?mPlayer:mActors[i]; }
    void PreparePlayer(const std::vector<RestVertex>& vertices,std::vector<uint32_t>& indices);
    bool FitPilot(const Model& model);
    bool FitWeapon(const Model& model);
    void ApplyWeaponUpperBody(const PlayerBodyFrame& f,const Vec3d& ahead,const Vec3d& left);
    void ApplyWeaponArmsAndFingers(const PlayerBodyFrame& f,const Vec3d& camera,const Vec3d& origin,
                                   const Vec3d& ahead,const Vec3d& left,const DirectX::XMFLOAT3& hip,
                                   DirectX::XMFLOAT4X4& weaponActorOut);
    bool PosePlayer(const PlayerBodyFrame&,double dt,bool historyValid,const Vec3d& camera,
                    const Vec3d& faceX,const Vec3d& faceY,const Vec3d& faceZ,DirectX::FXMMATRIX viewProj);
    void UploadPose(Actor&,size_t slot,bool historyValid,DirectX::FXMMATRIX model,DirectX::CXMMATRIX viewProj);

    Resource mRestVertices, mIndices, mMaterials, mSkinnedVertices;
    Resource mBonesCurr, mBonesPrev, mInstances, mConstants, mShadow, mFallbackTex;
    std::vector<Resource> mTextures;
    std::vector<Resource> mUploads;

    char* mBonesCurrBase = nullptr;
    char* mBonesPrevBase = nullptr;
    char* mInstanceBase = nullptr;
    char* mFrameBase = nullptr;
    BonePose* mBonesCurrPtr = nullptr;
    BonePose* mBonesPrevPtr = nullptr;
    InstanceGpu* mInstancePtr = nullptr;
    FrameConstants* mFramePtr = nullptr;
    UINT64 mBoneSlotBytes = 0, mInstanceSlotBytes = 0;
    UINT mFrameSlot = 0;

    D3D12_INDEX_BUFFER_VIEW mIndexView = {};
    D3D12_GPU_DESCRIPTOR_HANDLE mShadowSrv = {}, mTextureTable = {};
    Microsoft::WRL::ComPtr<ID3D12DescriptorHeap> mDsvHeap;
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mSkinRoot, mDrawRoot;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mSkinPso, mShadowPso, mDrawPso;
};
