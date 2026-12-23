// Generated architecture. A bounded, instanced review district uses the same
// planetary frame, atmosphere, depth and solar-share buffers as the landscape.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl.h>
#include <string>
#include <memory>
#include <vector>
#include <array>
#include "FootContact.h"
#include "LandingDeck.h"
#include "EmImpactMaterial.h"
#include "RoverTrail.h"
#include "RoverSlots.h"

struct ParkedV9;
class City {
private:
    struct Placement;
public:
    static constexpr UINT DescriptorCount=8, ShadowSize=4096, NearShadowSize=2048, MaskSide=256;
    static constexpr float PlanetRadiusM=6378000.0f; // D3DApp::PlanetRadius
    bool Ready() const { return mReady; }
    double Latitude() const { return mLatitude; }
    double Longitude() const { return mLongitude; }
    // The body the bank stands on: Exolune's radius, or a moon's for a bank drawn in that moon's frame.
    float Radius() const { return mRadius; }
    const DirectX::XMFLOAT4& LandGrid() const { return mLandGrid; }
    const std::array<DirectX::XMUINT4,512>& LandBits() const { return mLandBits; }
    // Earthworks (grading.bin): pads graded into the relief. The shaders apply them in CityGrade.hlsli;
    // Grade applies the same function to a natural height, for walking.
    const std::vector<DirectX::XMFLOAT4>& Pads() const { return mPads; }
    const std::array<UINT,1024>& GradeCells() const { return mGradeCells; }
    const std::vector<UINT16>& GradeIndex() const { return mGradeIndex; }
    const DirectX::XMFLOAT4& GradeGrid() const { return mGradeGrid; }
    // The guideway's tree-free corridor (corridor.bin, CITYCOR1): info (count, half width, boxes), boxes, segments.
    const DirectX::XMFLOAT4& CorridorInfo() const { return mCorridorInfo; }
    const std::vector<DirectX::XMFLOAT4>& CorridorBoxes() const { return mCorridorBoxes; }
    const std::vector<DirectX::XMFLOAT4>& Corridor() const { return mCorridor; }
    float Knee() const { return mKnee; }
    float Round() const { return mRound; }
    double Grade(double x,double y,double height) const;
    DirectX::XMMATRIX Shadow() const;
    void Initialize(ID3D12Device*,ID3D12GraphicsCommandList*,ID3D12DescriptorHeap*,UINT,const std::wstring&,UINT worldSeed,DXGI_FORMAT,DXGI_FORMAT,
                    float radius=PlanetRadiusM,bool optionalForOtherSeeds=false,void (*flushUploads)(void*)=nullptr,void* flushCtx=nullptr,
                    const ParkedV9* fleet=nullptr);
    void ReleaseUploads() { mUploads.clear(); }
    void SetFrameSlot(UINT slot) {
        mFrameSlot = slot & 1u;
        if (mInstanceBase) mInstanceData = mInstanceBase + size_t(mFrameSlot) * mCapacity;
    }
    void Update(DirectX::FXMMATRIX model,DirectX::FXMMATRIX viewProj,const DirectX::XMFLOAT3& camera,
                const DirectX::XMFLOAT3& sun,UINT screenHeight,UINT moon=0,bool hideParked=false);
    D3D12_GPU_DESCRIPTOR_HANDLE NearShadowSrv() const { return mNearShadowTable; }
    D3D12_GPU_VIRTUAL_ADDRESS FrameAddress() const {
        return mConstants->GetGPUVirtualAddress()+UINT64(mFrameSlot)*SlotBytes;
    }
    bool Visible() const { return mVisible; }
    // Bank-local deck centres in metres. The fourth component is yaw in radians.
    const std::vector<DirectX::XMFLOAT4>& ShuttleBerths() const { return mShuttleBerths; }
    const std::vector<LandingDeck>& LandingDecks() const { return mLandingDecks; }
    bool ShuttleVisible(size_t i) const { return !mPlacements[mShuttlePlacements.at(i)].replaced; }
    void UpdateShuttleBerths(const DirectX::XMFLOAT3& camera,const DirectX::XMFLOAT3* ship,
                             const DirectX::XMFLOAT3* traffic,const DirectX::XMFLOAT3* reserved=nullptr);
    size_t RoverCount() const { return mRovers.size(); }
    const RoverDynamics& Rover(size_t i) const { return mRovers.at(i).pose; }
    DirectX::XMFLOAT4 RoverParking(size_t i) const { return mRovers.at(i).parking; }
    void SetRover(size_t index,const RoverDynamics& state);
    void SetRoverDoor(size_t index, double opening){mRovers.at(index).door=opening;}
    void RestoreParking();
    RoverDynamics::Contact RoverBlocked(size_t index,const RoverDynamics& pose) const;
    bool PickupOccupied(double x,double y,double radius) const;
    void DrawShadows(ID3D12GraphicsCommandList*,D3D12_GPU_VIRTUAL_ADDRESS);
    void Draw(ID3D12GraphicsCommandList*,D3D12_GPU_VIRTUAL_ADDRESS,D3D12_GPU_DESCRIPTOR_HANDLE,D3D12_GPU_DESCRIPTOR_HANDLE,D3D12_GPU_DESCRIPTOR_HANDLE);
    void DrawOccluded(ID3D12GraphicsCommandList*,D3D12_GPU_VIRTUAL_ADDRESS,
                      D3D12_GPU_DESCRIPTOR_HANDLE luts,D3D12_GPU_DESCRIPTOR_HANDLE planet,D3D12_GPU_DESCRIPTOR_HANDLE charShadow,
                      D3D12_GPU_DESCRIPTOR_HANDLE hiZ,UINT width,UINT height,UINT mips,UINT viewportWidth,UINT viewportHeight);
    void DrawGlass(ID3D12GraphicsCommandList*,D3D12_GPU_VIRTUAL_ADDRESS,D3D12_GPU_DESCRIPTOR_HANDLE,D3D12_GPU_DESCRIPTOR_HANDLE,D3D12_GPU_DESCRIPTOR_HANDLE,D3D12_GPU_DESCRIPTOR_HANDLE);
    D3D12_GPU_DESCRIPTOR_HANDLE ShadowSrv() const { return mTable; }
    // Walkable street meshes plus optional per-model walkable interior floors & wall collision hulls (CITYLIB1 v4).
    bool StreetSurface(double x,double y,double& height,FootContact* contact=nullptr) const;
    bool Footing(double x,double y,double elevation,FootContact& contact) const;
    bool BuildingSurface(double x,double y,double ceiling,double& height,const Placement** source=nullptr) const;
    bool Surface(double x,double y,double current,double& height,double maxRise=1.15) const;
    bool ResolveMovement(double fromX,double fromY,double& x,double& y,double elevation,UINT seat=UINT(-1)) const;
    struct RayHit {
        bool hit = false;
        float distance = 0.0f;
        DirectX::XMFLOAT3 point{};
        DirectX::XMFLOAT3 normal{};
        EmImpactMaterial material = EmImpactMaterial::Stone;
    };
    // Exact CPU raycast in unbent city metres (+X east, +Y north, +Z elevation) against streets,
    // building walk/wall meshes, live animated doors, furniture solids, and unproxied hulls.
    bool Raycast(const DirectX::XMFLOAT3& origin, const DirectX::XMFLOAT3& dir, float maxDist, RayHit& out) const;
    struct SeatQuery {
        bool found=false;
        DirectX::XMFLOAT3 eye{},forward{},contact{};
        float ground=0;
    };
    SeatQuery ReserveBench(const DirectX::XMFLOAT3& hint);
    bool FitCrowdPath(std::vector<DirectX::XMFLOAT3>& path) const;
    bool InReachOfFurniture(const DirectX::XMFLOAT3& point,float yaw) const;
    SeatQuery FindSeat(double x,double y,double floor,const DirectX::XMFLOAT3& forward) const;
    // Cover above the observer and lateral enclosure at ear height. Positions are unbent city metres.
    DirectX::XMFLOAT2 Shelter(const DirectX::XMFLOAT3& eye);
    DirectX::XMFLOAT2 UpdateWeather(const DirectX::XMFLOAT3& eye,float wetness);
    const DirectX::XMFLOAT4& RoofGrid() const { return mRoofGrid; }
    D3D12_GPU_VIRTUAL_ADDRESS RoofAddress() const {
        return mRoofUpload->GetGPUVirtualAddress()+UINT64(mFrameSlot)*RoofCount*sizeof(float);
    }
    struct DoorQuery {
        bool found=false,targetOpen=false,sliding=false;
        UINT stateIndex=UINT(-1);
        DirectX::XMFLOAT3 pos{};
        bool reverse=false;
    };
    void AdvanceDoors(float dt);
    DoorQuery FindDoor(const DirectX::XMFLOAT3& camera,const DirectX::XMFLOAT3& forward) const;
    bool ToggleDoor(UINT stateIndex,bool reverse=false);
    void SetDoorOpen(UINT stateIndex,bool open,bool instant=false);
    void SetAllDoorsOpen(bool open,bool instant=false);
    void SaveStats(const std::wstring&) const;
private:
    using Resource=Microsoft::WRL::ComPtr<ID3D12Resource>;
    struct Vertex { float p[3],n[3],uv[2],material,ambient,uv2[2]; };
    struct Instance { DirectX::XMFLOAT4 originYaw,detail,propLight; };
    struct Level { UINT first,count,glassFirst,glassCount; };
    struct Tri { DirectX::XMFLOAT3 a,b,c; };
    struct PropRef { UINT model; DirectX::XMFLOAT3 pos; float yaw,scale,skyVis,warmLamp,ao; };
    struct DoorDef {
        UINT leafModel=0,flags=0; // bit 0: 0=hinged, 1=sliding; bit 1: initialOpen; bit 2: slidingLabel
        DirectX::XMFLOAT3 pivot{};
        float closedYaw=0,swingRad=0;
        bool doubleAction=false;
        DirectX::XMFLOAT3 slide{};
        float ax=0,ay=0,bx=0,by=0,zMin=0,zMax=0,interactRadius=2.5f;
        float skyVis=0.72f,warmLamp=0.28f,ao=0.88f;
    };
    struct DoorState {
        float open=0.0f;
        bool targetOpen=false,reverse=false;
        float Swing(const DoorDef& door) const { return reverse?-door.swingRad:door.swingRad; }
    };
    struct ContactCell { std::vector<UINT> walk,wall; };
    struct Clip;
    struct Bounds { DirectX::XMFLOAT3 centre,extent; };
    struct Model {
        std::string name;
        Bounds geometry={}; // union of the actual opaque and glass vertices across levels
        DirectX::XMFLOAT3 lo,hi;
        std::vector<Level> levels;
        std::vector<Tri> walkTris,wallTris;
        std::vector<PropRef> props;
        std::vector<DoorDef> doors;
        std::vector<ContactCell> contacts;
        bool vehicle=false,parkedShuttle=false;
        bool FurnitureSize() const { return !vehicle && hi.x-lo.x<=16 && hi.y-lo.y<=16 && hi.z<=6; }
        const ContactCell* ContactsAt(double x,double y) const {
            if(contacts.empty())return nullptr;
            return &contacts[FinishGrid::Cell(y,lo.y,hi.y)*FinishGrid::Side+FinishGrid::Cell(x,lo.x,hi.x)];
        }
    };
    Bounds WorldBounds(const Model&,const Instance&) const;
    struct Placement {
        UINT model; Instance instance;
        UINT firstDoor=0,doorCount=0,walkEntry=UINT(-1);
        bool replaced=false;
    };
    struct Cushion { float x,y,z=0,frontX=0,frontY=-1; };
    struct ContactShape {
        static constexpr float Cell=.07f;
        int width=0,height=0;
        std::vector<DirectX::XMFLOAT2> spans;
        std::vector<Cushion> seats;
        bool publicBench=false;
    };
    struct Solid { UINT model; float x,y,z,c,s,scale; UINT occupied=0; };
    static SeatQuery SeatAt(const Solid&,const Cushion&);
    std::vector<ContactShape> mContactShapes;
    std::vector<Solid> mSolids;
    std::vector<std::vector<UINT>> mSolidCells;
    void FitHomeJoinery(std::vector<Vertex>&,std::vector<UINT>&,const std::vector<DirectX::XMFLOAT4>&);
    void BuildFurniture(const std::vector<Vertex>&,const std::vector<UINT>&);
    const std::vector<UINT>& FurnitureAt(double x,double y) const;
    double FurnitureDistance(const Solid&,double x,double y,double elevation) const;
    struct Batch { UINT model,level,first,count; bool fading=false; };
    struct RoverPlacement { UINT placement; RoverDynamics pose; DirectX::XMFLOAT4 parking; RoverTrail::Last contact{}; double door=0; };
    std::vector<RoverPlacement> mRovers;
    RoverTrail mTrail;
    static constexpr unsigned MaxRovers=CITY_ROVER_COUNT, RoverParts=CITY_ROVER_PARTS;
    void BuildRovers(std::vector<Vertex>&,std::vector<UINT>&,std::vector<DirectX::XMFLOAT4>&);
    void BuildParkedShuttle(const ParkedV9*,std::vector<Vertex>&,std::vector<UINT>&,std::vector<DirectX::XMFLOAT4>&);
    struct PierJoint {
        enum : UINT { Elbow=1,Tee=2 };
        UINT placement,kind;
        float angle;
    };
    void ConnectPadPiers(std::vector<Vertex>&,std::vector<UINT>&,const std::vector<PierJoint>&);
    void ConnectOpenCollars(const std::vector<Vertex>&,const std::vector<UINT>&);
    void UpdateRoverParts();
    struct Frame {
        DirectX::XMFLOAT4X4 model,shadow,nearShadow;
        DirectX::XMFLOAT4 sun,camera,shadowInfo,roofGrid;
        DirectX::XMFLOAT4X4 roverParts[MaxRovers][RoverParts];
        RoverTrail::Grid tracks;
    };
    // Fixed world samples in a sliding patch, uploaded only as the viewer crosses a patch boundary.
    static constexpr int RoofSide=320, RoofCount=RoofSide*RoofSide;
    static constexpr float RoofCell=.25f;
    struct Cover { int width=0, height=0; std::vector<float> z; };
    std::vector<Cover> mCover;
    std::vector<UINT> mCoverPlacements;
    void BuildCover(const std::vector<Vertex>&,const std::vector<UINT>&);
    void RecenterCover(float x,float y);
    std::vector<float> mRoof;
    Resource mRoofUpload;
    float* mMappedRoof=nullptr;
    bool mRoofDirty[2]={};
    DirectX::XMFLOAT4 mRoofGrid={}; // lower corner, samples per metre, side
    float mWetGlass=0;
    // A separate aligned constant buffer for each shadow pass in each in-flight frame.
    static constexpr UINT FrameStride = (sizeof(Frame)+255u)&~255u;
    static constexpr UINT SlotBytes = 2*FrameStride;
    std::vector<Model> mModels;
    std::vector<Placement> mPlacements, mWalkPlacements;
    std::vector<DirectX::XMFLOAT4> mShuttleBerths;
    std::vector<LandingDeck> mLandingDecks;
    std::vector<UINT> mShuttlePlacements;
    std::vector<DoorState> mDoorStates;
    std::vector<Batch> mBatches;
    // Each workgroup emits one ordered draw of up to 32 surviving instances.
    struct CullPacket {
        DirectX::XMFLOAT3 centre;UINT first;
        DirectX::XMFLOAT3 extent;UINT count;
        UINT startIndex,indexCount;D3D12_GPU_VIRTUAL_ADDRESS destination;
    };
    struct CullRun {UINT first,count;bool fading;};
    static constexpr UINT CullCapacity=4096,CullStride=32;
    Resource mCullUpload,mCullInstances,mCullCommands;
    Resource mIllumination;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mLightingPso;
    CullPacket* mCullMapped=nullptr;
    UINT mCullCount=0;
    std::vector<CullRun> mCullRuns;
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mCullRoot;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mCullPso;
    Microsoft::WRL::ComPtr<ID3D12CommandSignature> mCullSignature;
    void InitializeCulling(ID3D12Device*);
    void BindOpaque(ID3D12GraphicsCommandList*,D3D12_GPU_VIRTUAL_ADDRESS,
                    D3D12_GPU_DESCRIPTOR_HANDLE,D3D12_GPU_DESCRIPTOR_HANDLE,D3D12_GPU_DESCRIPTOR_HANDLE);
    std::vector<Batch> mShadowBatches;
    std::vector<Batch> mNearShadowBatches;
    std::vector<Bounds> mPlacementBounds;
    std::array<std::vector<Instance>,7> mVisibleLevels;
    // Keep CPU comparisons away from write-combined D3D12 uploads.
    std::vector<Instance> mShadowInstances;
    // Depth only. An absent range falls back to the original model indices.
    struct ShadowRange { UINT first=0,base=0; DXGI_FORMAT format=DXGI_FORMAT_UNKNOWN; };
    std::vector<std::array<ShadowRange,3>> mShadowRanges;
    std::vector<UINT> BuildShadowIndices(const std::vector<Vertex>&,const std::vector<UINT>&);
    Resource mShadowIndices;
    UINT mShadowIndexBytes=0;
    UINT mFarCount=0,mNearCount=0;
    struct ShadowCache {
        DirectX::XMFLOAT4X4 matrix={};
        float radius=0;
        std::vector<Instance> instances;
        std::vector<Batch> batches;
        std::vector<DirectX::XMFLOAT4X4> roverParts;
        bool Reuse(const DirectX::XMFLOAT4X4&,const std::vector<Batch>&,const Instance*,UINT,
                   const Frame&,size_t);
    };
    ShadowCache mFarCache,mNearCache;
    bool mFarReused=false,mNearReused=false;
    std::vector<Vertex> mRoadVertices;
    struct Finish { Tri face; UINT material; };
    struct FinishGrid {
        static constexpr int Side=12;
        std::vector<Finish> faces;
        std::array<std::vector<UINT>,Side*Side> cells;
        static int Cell(double x,float lo,float hi) {
            return std::min(Side-1,std::max(0,int(Side*(x-lo)/std::max(.01f,hi-lo))));
        }
    };
    std::vector<FinishGrid> mFloorFinishes;
    std::vector<FootContact> mFootMaterials;
    std::vector<EmImpactMaterial> mImpactMaterials;
    std::vector<UINT> mRoadIndices;
    UINT mWalkIndices=0; // the walkable prefix of mRoadIndices
    std::vector<DirectX::XMFLOAT4> mPads; // two per pad: centre xy, yaw, bank slope; half extents, radius, height
    std::array<UINT,1024> mGradeCells={};
    std::vector<UINT16> mGradeIndex;
    DirectX::XMFLOAT4 mGradeGrid={};
    DirectX::XMFLOAT4 mCorridorInfo={};
    std::vector<DirectX::XMFLOAT4> mCorridorBoxes,mCorridor;
    std::vector<std::vector<UINT>> mByModel; // placement indices per model
    float mKnee=0,mRound=0,mRadius=PlanetRadiusM;
    std::vector<std::vector<UINT>> mRoadCells, mRoadWallCells;
    std::array<DirectX::XMUINT4,512> mLandBits={};
    DirectX::XMFLOAT4 mLandGrid={};
    DirectX::XMFLOAT3 mBoundsLo={},mBoundsHi={};
    DirectX::XMFLOAT3 mSiteShadow={}; // static footprint centre (xy) and full span (z)
    double mLatitude=0,mLongitude=0;
    bool mReady=false,mVisible=false,mHasGlass=false;
    void SetBankPriority(bool active) const;
    UINT mCapacity=0,mVisibleCount=0,mDsvStride=0;UINT64 mTriangles=0,mShadowTriangles=0,mBytes=0;
    Resource mVertices,mIndices,mMaterials,mInstances,mShadow,mNearShadow,mConstants,mTextures[3],mAtlases[3];
    std::vector<Resource> mUploads;
    Instance* mInstanceBase=nullptr,*mInstanceData=nullptr;
    char* mFrameBase=nullptr;
    std::unique_ptr<Frame> mFrame;
    UINT mFrameSlot=0;
    D3D12_INDEX_BUFFER_VIEW mIndexView={};
    D3D12_GPU_DESCRIPTOR_HANDLE mTable={},mImageTable={},mNearShadowTable={};
    Microsoft::WRL::ComPtr<ID3D12DescriptorHeap> mDsv;
    Microsoft::WRL::ComPtr<ID3D12RootSignature> mRoot;
    Microsoft::WRL::ComPtr<ID3D12PipelineState> mDrawPso,mSolidPso,mShadowPso,mGlassPso;
    void Bind(ID3D12GraphicsCommandList*,D3D12_GPU_VIRTUAL_ADDRESS);
};
