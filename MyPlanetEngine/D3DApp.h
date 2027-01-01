// D3DApp.h
#pragma once

#define NOMINMAX
#include <windows.h>
#include <wrl.h>
#include <d3d12.h>
#include <dxgi1_6.h>
#include <d3dcompiler.h>
#include <DirectXMath.h>
#include <cmath>
#include <memory>
#include <string>
#include <vector>
#include <array>
#include "Ship.h"
#include "Dome.h"
#include "Trail.h"
#include "City.h"
#include "Characters.h"
#include "Weapon.h"
#include "EmBallistics.h"
#include "EmVfx.h"
#include "Gameplay.h"
#include "Mission.h"
#include "ShuttleEncounter.h"
#include "../gameplay/Story.h"
#include "Audio.h"
#include "Glare.h"
#include "Adaptation.h"
#include "Settings.h"
#include "Tectonics.h"
#include "CineVideo.h"
#include "FlightTake.h"
#include "FlightComputer.h"
#include "ComputerSurface.h"
#include <iosfwd>
#include "Climate.h"
#include "SeaState.h"
#include "WalkController.h"
#include "V9Transfer.h"
#include "V9Pickup.h"
#include "V9Recall.h"
#include "FlightContact.h"
#include "TerrainFoldGrid.h"
#include "AirlessTerrain.h"
#include "FlightFrame.h"
#include "FlightDynamics.h"
#include "TransportLanding.h"
#include "DownwashSim.h"
#include "Surf.h"
#include "GroundMaterialPalette.h"
#include "GroundObjectLayout.h"
#include "Meadow.hlsli"
#include "ShoreVegetation.hlsli"
#include "HabitatReview.hlsli"
#include "DrylandCrowns.hlsli"
class Ocean;
namespace Tectonics { struct Map; }

using namespace Microsoft::WRL;
using namespace DirectX;

const Vec3d kNorth = { 0.0, 1.0, 0.0 };
// Latitude and longitude to a unit direction, y towards the north: (cos lat cos lon, sin lat, cos lat sin lon).
inline Vec3d LatLonToDir(double latitude, double longitude)
{
    const double lat = latitude * XM_PI / 180.0, lon = longitude * XM_PI / 180.0;
    return { std::cos(lat) * std::cos(lon), std::sin(lat), std::cos(lat) * std::sin(lon) };
}
const double kWeatherWindSpeed = 12.0; // m/s at the equator: a shared eastward rotation, not one speed per cloud

#include "PlanetFoliage.h"
#include "FoliageHiZ.h"
#include "PlanetPlantPlacement.h"
#include "ForestTiles.h"

class D3DApp {
public:
    D3DApp(HINSTANCE hInstance, double startAltitude, double latitude, double longitude, double pitchDown, double heading, bool direct);
    virtual ~D3DApp();

    bool Initialize();
    int Run();

protected:
    bool InitWindow();
    void ToggleFullscreen();
    bool InitDirect3D();
    void MainLoop();
    void UpdateCamera(float dt);
    void Draw();
    void UpdateTitle(float dt, double clearance, double halfWidth, UINT ringCount);
    void ReadGpuTimes(UINT slot);
    void SelectFrameSlot(UINT slot);
    void WaitForSlot(UINT slot);
    void RetireSlot(UINT slot);

    static LRESULT CALLBACK WindowProc(HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam);
    LRESULT MsgProc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam);

    // Test views, to judge a change in flight (D3DAppTests.cpp): with MYPLANETENGINE_TESTS set to a UTF-8 text file,
    // one test per line, "label | altitude latitude longitude pitchDown heading [view] [| sunLatitude sunLongitude]" (#
    // starts a comment; view is a diagnostic name or "marche" for grounded walking), a "Tests" palette beside the render
    // window has a button for each, and F1 to F12 do the same: the camera goes there, in the test's view or the game's,
    // the temporal smoothing starts afresh, the test's label shows in the title, and the focus comes back to fly.
    enum class GrassReview { Off, Tufts, Meadow, Surface };
    GrassReview mGrassReview = GrassReview::Off;
    MeadowPalette mGrassPalette = MeadowPalette::Off;
    ShoreReview mShoreReview = ShoreReview::Off;
    BiomeReview mBiomeReview = BiomeReview::Off;
    HabitatTrial mHabitatTrial = HabitatTrial::Off;
    bool mHabitatAfter = true;
    double mYearDay = 0.0, mStartYearDay = 0.0;
    bool mOrbitalSun = true, mFixedDate = false;
    void UpdateSeasonSun();
    bool mGrassReviewRoute = false;
    bool mGrassSurfaceRoute = false;
    XMFLOAT4 mTuftProjection[2]{}; // summed ribbon areas per unit tuft, overhead and horizontal
    struct TestView { std::wstring label; double altitude, latitude, longitude, pitchDown, heading, sunLatitude, sunLongitude; bool sun; float windSpeed,windDirection,swellHeight;bool wind; float view; bool walk; bool seated=false; int moon=-1; double initialSpeed=0; bool incoming=false; bool hasSequence=false; Gameplay::SequenceId sequence=Gameplay::SequenceId::ShuttleBoarding; bool keepShip=false; bool cockpit=false;
        ShoreReview shore = ShoreReview::Off;
        BiomeReview biome = BiomeReview::Off;
        HabitatTrial habitat = HabitatTrial::Off;
        bool habitatAfter = true;
        int month = 0;
        bool orbitalSun = false;
        GrassReview grass = GrassReview::Off;
        MeadowPalette grassPalette = MeadowPalette::Off;
        bool fixedLocation=false; // sol-fixe pins a terrain landmark to its longitude as weather advances
        bool shower=false; // averse exercises local precipitation at this test stop
        double domeOpen = -1.0; // dome=<0..1> pins lunar pad domes deterministically for review captures
        // mission=<id> starts a transport mission (D3DAppMission.cpp): with v= in flight, otherwise on its departure pad.
        // depart= and vers= replace a pad: latitude,longitude[,heading[,altitude]].
        std::string programme, storyScene, checkpoint;
        bool storyResume=false;
        const Mission::Definition* mission=nullptr; bool airborne=false; int missionPadValues[2]={0,0}; double missionPad[2][4]={}; };
    std::vector<TestView> mTests;
    std::vector<TestView> mStarts;
    void ReadViews(const std::wstring& path,std::vector<TestView>& rows);
    const TestView* GameStart(const wchar_t* name) const;
    HWND mTestsWnd = nullptr;
    std::wstring mTestLabel;
    bool mTestShower=false;
    Vec3d mTestShowerOrigin={};
    void ReadTests();
    void CreateTestsWindow();
    void GoToTest(size_t index);
    void ApplyView(const TestView& row);
    void EnterWorld(const TestView& row);
    void StartDay(const std::string& checkpoint);
    Story::Script ReadProgramme(const std::string& id) const;
    struct SaveEntry {
        bool available=false, occupied=false;
        std::wstring title, detail, date;
        unsigned long long stamp=0;
    };
    SaveEntry mSaveSlots[4]{};
    void ScanSaves();
    bool StoreGame(int index,std::wstring& message);
    bool LoadGame(int index,std::wstring& message);
    std::wstring SaveHint() const;
    void ParkTransportAtSpaceport(bool resetHatch);
    void SpaceportPark(Vec3d& ground, Vec3d& forward, double& surface) const;
    void ParkTransport(Vec3d ground, Vec3d up, Vec3d forward, bool resetHatch);
    void TriggerSequence(Gameplay::SequenceId id);
    static LRESULT CALLBACK TestsProc(HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam);

    Airless::Surface mMoonSurface;
    Vec3d mMoonCentre={};
    std::array<Airless::Vec,Celestial::Moons.size()> mMoonCentres={};
    int mActiveMoon=-1,mMoonMesh=-1;
    bool mMoonFrameValid=false;
    void UpdateCelestialFrame();
    int MoonAt(Vec3d position) const;
    void SelectMoon(int moon);
    bool NearMoon(Vec3d position) const;
    Vec3d SurfaceCentre(Vec3d position) const;
    Vec3d SurfaceUp(Vec3d position) const;
    double SurfaceRadius(Vec3d position) const;
    double SurfaceAltitude(Vec3d position) const;
    void PlaceMoonCamera(double latitude,double longitude,double pitchDown,double heading,double clearance,unsigned moon=0);
    struct FlightPose;
    void MoonFlightContact(const FlightPose& before);
    bool CelestialRect(Vec3d centre,double radius,D3D12_RECT& rectangle) const;

    std::unique_ptr<Ocean> mOcean;
    float mOceanSpeed=12.0f,mOceanDirection=70.0f,mOceanSwell=1.8f,mOceanElevation=-1000.0f;
    Surf mSurf;                   // the shores around the camera (Surf.h)
    float mSeaAngle=0.0f;         // the way the waves travel, in their plane (radians)
    float mSeaHeight=2.6f;         // the waves' significant height, wind sea and swell (m)
    bool mOceanSet=false;          // a sea set by hand, MYPLANETENGINE_OCEAN_WIND or a test row's
    std::vector<uint8_t> mSeaCells; // 1 over the sea, by cell of the planet map: the open water upwind
    std::vector<float> mCyclones;  // the depressions listed by Climate::Weather
    SeaState::Waves mSeaTarget, mSeaNow; // the place's sea, and the one shown, a few seconds behind
    Vec3d mSeaAt = {};
    double mSeaNext = 0.0;
    void UpdateSeaState(double dt, bool jumped);
    // Their plane rides tangent at the camera, carried along without turning; its origin keeps the distance flown. The
    // time runs with the clock, or 1/60 s per frame for the captures and benches; MYPLANETENGINE_TIME="start [rate]".
    Vec3d mWaveX = {}, mWaveY = {}, mWaveCamera = {};
    double mWaveOrigin[2] = {};
    double mSeaTime = 0.0, mSeaTimeRate = 1.0;
    bool mWaveReset = true; // a jump of the camera starts the plane afresh
    void UpdateOceanPlane(double dt, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ);

    void WaitForPreviousFrame();
    D3D12_GPU_DESCRIPTOR_HANDLE GpuDescriptor(UINT index) const; // in mSrvHeap

    // The city's earthworks (CityGrade.hlsli, City::Grade): anchor direction, frame, pads and their cell index. The same
    // bytes end the frame constants and follow the flight contact's probe (FlightGround.hlsl).
    struct CityGradeConstants
    {
        double up[4];       // w: edge rounding (m)
        XMFLOAT4 east;      // w: talus knee (m)
        XMFLOAT4 north;     // w: pad count, 0 without earthworks
        XMFLOAT4 grid;      // xy: index origin (m), z: cell size (m), w: talus slope
        XMFLOAT4 pads[1800];  // 900 pads (grading.MAX_PADS)
        XMUINT4 cells[256];
        XMUINT4 index[768];   // 6,144 entries (grading.MAX_INDEX)
    };

    // Shared by the three shaders: must match Planet.hlsli.
    struct FrameConstants
    {
        XMFLOAT4X4 viewProj;
        XMFLOAT4 faceX; // axes in xyz, mesh offset components in x.w and y.w
        XMFLOAT4 faceY;
        XMFLOAT4 faceZ; // w: inverse distance from face edge to the unshifted outer envelope
        XMFLOAT4 faceParams; // half-width, planet radius, camera altitude, cells per face side
        XMFLOAT4 lightDir;
        double nadir[4];     // nadir direction in double precision, for the noise
        XMFLOAT4 ringParams; // ring count, half-width growth from one ring to the next
        XMFLOAT4 camRight;   // camera axes, face-local; .w of right and up: tangents of the half fields of view
        XMFLOAT4 camUp;
        XMFLOAT4 camForward;
        XMFLOAT4 camPlane;   // xy: position on the face plane; z: frozen; w: observer canopy cover
        XMFLOAT4 detailOrigin; // camera minus the detail anchor, planet frame; .w: anchor unit
        XMINT4 detailAnchor;   // the detail anchor, in anchor units
        XMFLOAT4 camVertical;  // the camera's vertical, face-local; .w: camera altitude above sea level (km)
        XMFLOAT4X4 reproject;  // face-local point or direction -> previous frame's clip space
        XMFLOAT4 taa;          // .x: weight of the new frame in the temporal smoothing, 1 when off
        XMFLOAT4 waveAxisX;    // the sea's waves: their plane, face-local (UpdateOceanPlane)
        XMFLOAT4 waveAxisY;
        XMFLOAT4X4 reprojectShip; // the ship's pixels: face-local point -> previous frame's clip space, following the ship
        XMFLOAT4 shipSphere;      // xyz: the ship's centre, face-local from the camera (m); w: its radius, 0 without the ship
        XMFLOAT4X4 shipSunShadow; // face-local point -> the ship's map towards the sun, for its shadow on the ground
        XMUINT4 coordinateInfo;   // two diagnostic line lengths, voice state, animation time in ms
        XMUINT4 coordinateText[8]; // two rows of 64 bytes, packed little-endian
        XMFLOAT4 reliefGradients[256]; // immutable table, shared with Noise.hlsli
        XMFLOAT4 screenRelief;         // the screen relief's texels across, its weight, pixels per texel side
        XMUINT4 erosionMode;           // x: the erosion shown (key 1): 2 full, 1 ravines only, 0 none; y: 1 when the
                                       // screen relief covers every pixel at full weight (FineTerrain.hlsl); z: 1 once
                                       // the rivers' map for wide footprints is computed (Erosion.hlsli)
        XMFLOAT4 foliageWind; // climate wind, face-local; shared weather clock
        XMFLOAT4 celestialPosition[7], celestialSurface[7], celestialLight[7], celestialFlux[7];
        XMFLOAT4X4 cityFromFace,citySunShadow;
        XMFLOAT4 cityLandGrid;
        XMUINT4 cityLandBits[512];
        CityGradeConstants cityGrade;
        XMFLOAT4 cityCorridorInfo;      // the guideway's tree-free corridor (CityLand.hlsli)
        XMFLOAT4 cityCorridorBoxes[24];
        XMFLOAT4 cityCorridor[192];
        XMFLOAT4X4 charSunShadow;
        XMFLOAT4 charShadowInfo;
        XMFLOAT4X4 twinSunShadow;
        XMFLOAT4 twinShadowInfo;
        XMFLOAT4X4 foliageSunShadow[2];
        XMFLOAT4 foliageShadowInfo;
        XMFLOAT4 foliageShadowBias;
        ForestTiles::Frame forest;
        XMFLOAT4 tuftProjection[2];
        XMFLOAT4 planetSeason; // northern temperature and rain-response phases, seasonal trees enabled, ground season (zero off, otherwise 2 + northern late-spring wave)
        XMFLOAT4 emLightPos[2];
        XMFLOAT4 emLightColor[2];
    };
    static constexpr size_t ContactOffset=(sizeof(FrameConstants)+255)&~size_t(255);
    static_assert(sizeof(FrameConstants) <= 65536, "The frame constants must fit one constant buffer view.");

    // The clouds' frame, b1 (Clouds.hlsli): the camera and the view in the planet frame (km), in double precision.
    struct CloudFrame
    {
        double cameraKm[4];  // w: 1 with the clouds (key N)
        double forward[4];
        double rightTan[4];  // w: the tangent of the half field of view
        double upTan[4];
        double wind[4];      // xy: wind sine/cosine; z: reference quality (C); w: share fresh tile rays with quads
        double sun[4];
        // The cloud temporal pass (CloudsTemporal.hlsli): to the previous camera, then this frame's tile pixel.
        float prevQ[3][4];
        float prevGround[3][4];
        float temporal[4];
    };
    static_assert(sizeof(CloudFrame) == 304, "The clouds' frame must match Clouds.hlsli.");

    struct FaceVertex
    {
        XMFLOAT3 pos;
        float elevation;
        XMFLOAT3 dir;
        float roughness;
        float volcanic; // the fresh volcanic ground (Planet.hlsli)
        float horizon; // toward the sun, for the terrain's cast shadow (Horizon.hlsl)
        float shadow;  // the column's shadow height, for the air (Horizon.hlsl)
        float skyVis;  // relief sky visibility above local tangent plane [0..1] (Horizon.hlsl)
        XMFLOAT4 water; // downstream velocity (planet frame), water stage (m)
        float waterDistance; // Planet.hlsli: contour candidate distance
        float waterDepth, waterCoverage; // footprint mean depth and physical wet fraction
        uint32_t corniceSite;
        float corniceOffset;
        float barMobility;
    };
    static_assert(sizeof(FaceVertex) == 88, "FaceVertex layout mismatch with Planet.hlsli.");

    static constexpr double PlanetRadius = 6378000.0;
    // The mesh: a face of FaceCells x FaceCells cells, then up to MaxRings square rings of 4 x FaceCells
    // vertices each. A separate sample tracks the terrain under the camera.
    static const UINT FaceCells = 192;
    static const UINT MaxRings = 2048; // enough for 256 cells per side down to the ground
    // Each ring is wider than the previous by this factor, so that cells stay square: a cell spans about
    // 2 / FaceCells of its logical distance to the face centre, whatever the face size.
    static constexpr double RingGrowth = 1.0 + 2.0 / FaceCells;
    static const UINT FaceVertexCount = (FaceCells + 1) * (FaceCells + 1);
    static const UINT RingVertexCount = 4 * FaceCells;
    static const UINT MaxVertexCount = FaceVertexCount + MaxRings * RingVertexCount;
    // The fine grid (docs/spec-rendu-lointain.md, step 2): the face cut FineSubdivision times finer, for the
    // materials' decisions, on from face cells of FineMinCell (m), fully at twice that: until the mesh carries the
    // relief's finest octave, 13.5 m (DETAIL_MIN_WAVELENGTH), over the 4 cells of MESH_BAND_LIMIT. It lights the ground
    // from larger cells only, FINE_LIGHT_MIN_CELL (PlanetSettings.hlsli).
    // Off from 20 m, the decisions lost the octaves of 13.5 to 100 m from 2 km down to 160 m: the shapes they make in
    // snow and rock came and went on the way down (docs/journal-planete.md, 2026-10-24).
    static const UINT FineSubdivision = 4;
    static const UINT FineVertexCount = (FaceCells * FineSubdivision + 1) * (FaceCells * FineSubdivision + 1);
    static const UINT FineSampleBytes = 13 * sizeof(float); // FineSample in Planet.hlsli, including mobile gravel cover
    static constexpr double FineMinCell = 13.5 / 4.0;

    HINSTANCE mhAppInst = nullptr;
    const Settings mSettings; // read once, at startup
    const bool mStartAtTitle;
    HWND mhMainWnd = nullptr;
    UINT mClientWidth = 1280;
    UINT mClientHeight = 720;
    bool mFullscreen = false, mAllowTearing = false;
    RECT mWindowedRect = {};
    std::wstring mGpuName;
    std::wstring mMainWndCaption = L"MyPlanetEngine";

    static const UINT FrameCount = 3;
    static const UINT InFlightCount = 2;

    ComPtr<ID3D12Device> md3dDevice;
    ComPtr<IDXGISwapChain3> mSwapChain;
    ComPtr<ID3D12CommandQueue> mCommandQueue;
    ComPtr<ID3D12DescriptorHeap> mRtvHeap;
    ComPtr<ID3D12Resource> mRenderTargets[FrameCount];
    ComPtr<ID3D12CommandAllocator> mCommandAllocators[InFlightCount];
    ComPtr<ID3D12CommandAllocator> mCommandAllocator;
    ComPtr<ID3D12GraphicsCommandList> mCommandList;
    ComPtr<ID3D12Fence> mFence;
    ComPtr<ID3D12Resource> mDepthStencilBuffer;
    ComPtr<ID3D12DescriptorHeap> mDsvHeap;

    ComPtr<ID3D12RootSignature> mRootSignature;
    ComPtr<ID3D12RootSignature> mComputeRootSignature;
    ComPtr<ID3D12PipelineState> mWirePSO;
    ComPtr<ID3D12PipelineState> mTerrainDepthPSO; // the terrain's depth alone, before the plants (docs/optimisation.md, round 2)
    ComPtr<ID3D12PipelineState> mTerrainShadePSO; // then its colour, on the pixels it shows only
    ComPtr<ID3D12PipelineState> mAirlessComputePSO,mAirlessFinePSO,mAirlessHorizonPSO,mAirlessScreenPSO;
    ComPtr<ID3D12PipelineState> mAirlessDepthPSO,mAirlessShadePSO,mAirlessWirePSO;
    ComPtr<ID3D12PipelineState> mAirlessObjectCandidatesPSO,mAirlessObjectPlacementPSO,mAirlessObjectPSO;
    ComPtr<ID3D12PipelineState> mTerrainShadeScreenPSO; // the same under a full screen relief, without its contour
    ComPtr<ID3D12PipelineState> mTerrainShadeFarPSO;    // far terrain (>= 44 m footprint, >= 10 km): no close-up textures/near flora
    ComPtr<ID3D12PipelineState> mTerrainShadeMidPSO;    // mid terrain (>= 8.5 m footprint, >= 2 km): keeps RockSurface/water/crowns
    ComPtr<ID3D12PipelineState> mTerrainShadeDryPSO;    // dry inland rings (fineWeight=0, sea=0, outside foliage/char shadows)
    ComPtr<ID3D12PipelineState> mTerrainShadeDryNearPSO, mTerrainShadeDryScreenPSO; // dry inland near/screen terrain (sea=0, inland=0)
    // Both near the ground, with the rock's near detail (PixelShaderNear.hlsl): under NearDetailClearance (m) above it,
    // where its pixels come under 25 cm; higher up its code, never run, cost up to 0.1 ms.
    ComPtr<ID3D12PipelineState> mTerrainShadeNearPSO, mTerrainShadeScreenNearPSO;
    ComPtr<ID3D12PipelineState> mTerrainDiagnosticPSO;
    ComPtr<ID3D12PipelineState> mCorniceDepthPSO, mCorniceWirePSO;
    ComPtr<ID3D12PipelineState> mCorniceShadePSO, mCorniceScreenPSO, mCorniceNearPSO, mCorniceScreenNearPSO;
    ID3D12PipelineState* EnsureDiagnosticTerrainPSO();
    static constexpr double NearDetailClearance = 1000.0;
    ComPtr<ID3D12PipelineState> mComputePSO;
    ComPtr<ID3D12PipelineState> mTerrainFoldPSO, mTerrainFoldSourcePSO;
    ComPtr<ID3D12RootSignature> mTerrainProbeRoot, mFoldGraphicsRoot;
    struct FoldFrame {
        XMINT4 chart, origin[TERRAIN_FOLD_GRID_LEVELS];
        double eye[4];
    };
    ComPtr<ID3D12Resource> mFoldAtlas, mFoldGridBuffers[InFlightCount], mFoldGridBuffer;
    FoldFrame* mFoldGridSlots[InFlightCount] = {};
    FoldFrame* mFoldGrid = nullptr;
    FoldFrame mLastFoldGrid = {};
    ComPtr<ID3D12PipelineState> mComputePairsPSO; // the same, in a flight: the lattice in pairs of floats (round 8)

    // High dynamic range: the scene renders in linear light into mHdrTarget, then the tone map pass
    // writes it to the back buffer through an sRGB view. 32-bit floats: alpha carries the terrain's distance (km) to
    // the atmosphere, which needs it to the metre at any distance; in half floats, its steps reached 16 km from
    // orbit, cutting off the densest air in rings (docs/spec-rendu-lointain.md).
    static const DXGI_FORMAT HdrFormat = DXGI_FORMAT_R32G32B32A32_FLOAT;
    ComPtr<ID3D12Resource> mHdrTarget;
    ComPtr<ID3D12Resource> mSkyTransport, mCelestialTarget;
    std::array<ComPtr<ID3D12Resource>,Celestial::AirlessAtlasSlots> mAirlessMaterial;
    ComPtr<ID3D12RootSignature> mCelestialRoot;
    ComPtr<ID3D12PipelineState> mGalaxyPSO, mStarsPSO, mCelestialBodiesPSO, mEarthProxyBlendPSO;
    ComPtr<ID3D12Resource> mGalaxyCube;
    ComPtr<ID3D12DescriptorHeap> mSrvHeap; // shader visible, see the Descriptor enum in D3DApp.cpp
    ComPtr<ID3D12RootSignature> mPostRootSignature;
    ComPtr<ID3D12PipelineState> mAtmospherePSO; // the clouds and the air over the scene in one pass, into mComposite
    // The terrain's sunlit part, a second render target of the scene: what the clouds' shadow takes off (Clouds.hlsli, t17).
    static const DXGI_FORMAT SunFormat = DXGI_FORMAT_R16G16B16A16_FLOAT;
    static const DXGI_FORMAT VelocityFormat = DXGI_FORMAT_R16G16_FLOAT;
    ComPtr<ID3D12Resource> mSunPart;
    ComPtr<ID3D12Resource> mVelocity;
    ComPtr<ID3D12Resource> mLocalContacts;
    ComPtr<ID3D12RootSignature> mLocalContactRoot;
    ComPtr<ID3D12PipelineState> mLocalContactPso,mLocalContactResolvePso;
    bool mLocalContactsEnabled=true;
    void ApplyLocalContacts();
    // Half-res water screen-space reflections (WaterSsr.hlsli): runs right after ApplyLocalContacts.
    ComPtr<ID3D12Resource> mWaterSsr[2];
    UINT mWaterSsrWrite = 0;
    XMFLOAT2 mWaterSsrPreviousFov = {}; // tangents of the last traced view, zero after a skipped view
    ComPtr<ID3D12RootSignature> mWaterSsrRoot;
    ComPtr<ID3D12PipelineState> mWaterSsrTracePso, mWaterSsrResolvePso;
    bool mWaterSsrEnabled = true;
    ComPtr<ID3D12Resource> mWaterGuardColor, mWaterGuardSun, mWaterGuardDepth, mWaterGuardFrames[InFlightCount], mWaterGuardFrame, mWaterGuardIndices;
    ComPtr<ID3D12PipelineState> mWaterGuardTerrainPso, mWaterGuardDemandPso;
    ComPtr<ID3D12Resource> mWaterGuardDemand, mWaterGuardZero;
    FrameConstants* mWaterGuardConstantSlots[InFlightCount] = {};
    FrameConstants* mWaterGuardConstants = nullptr;
    D3D12_INDEX_BUFFER_VIEW mWaterGuardIndexView = {};
    UINT mWaterGuardWidth = 0, mWaterGuardHeight = 0;
    void DrawWaterGuard(UINT ringCount);
    void ApplyWaterSsr(UINT ringCount);
    // 2-cascade planet-locked local foliage & rock shadow map (0..120 m, Komorebi).
    static const UINT FoliageShadowSize = 1024;
    ComPtr<ID3D12Resource> mFoliageShadowMap;
    ComPtr<ID3D12Resource> mForestColumns;
    ComPtr<ID3D12PipelineState> mForestBuildPSO;
    ForestTiles::Cache mForestCache;
    unsigned mForestErosionMode=~0u;
    bool mForestCityActive=false;
    ComPtr<ID3D12DescriptorHeap> mFoliageShadowDsvHeap;
    ComPtr<ID3D12PipelineState> mObjectShadowPSO;
    // Ambient micro-life (soaring bird flocks, aeolian surface transport, Lagrangian thruster downwash, vortices).
    ComPtr<ID3D12RootSignature> mAmbientRoot;
    ComPtr<ID3D12PipelineState> mAmbientBirdsPSO, mAmbientParticlesPSO, mSurfSprayPSO;
    ComPtr<ID3D12Resource> mDownwashBuffers[InFlightCount], mDownwashBuffer;
    DownwashParticleGpu* mDownwashGpuSlots[InFlightCount] = {};
    DownwashParticleGpu* mDownwashGpu = nullptr;

    // Temporal smoothing (key T, MYPLANETENGINE_TAA at startup): the tone map pass blends the composite image with the
    // previous result, reprojected, and writes the new result into the other history image.
    ComPtr<ID3D12Resource> mComposite;
    ComPtr<ID3D12Resource> mHistory[2];
    UINT mHistoryIndex = 0;     // the one holding the previous result
    bool mHistoryValid = false;
    bool mTaa = false;
    bool TemporalAA() const { return mTaa && mDiagnosticView == 0.0f; }
    void PlaceCamera(double latitude, double longitude, double pitchDown, double heading, double altitude);
    float mDiagnosticView = 0.0f; // MYPLANETENGINE_VIEW: a material's weight or a field, unlit and without smoothing
    ComPtr<ID3D12RootSignature> mResolveRootSignature;
    ComPtr<ID3D12PipelineState> mToneMapPSO, mAdaptSeedPSO;
    XMMATRIX mPrevViewProj = XMMatrixIdentity();
    Vec3d mPrevCamPos = {}, mPrevFaceX = {}, mPrevFaceY = {}, mPrevFaceZ = {};
    // The terrain's inputs, the frame constants its compute passes read (docs/optimisation.md, round 4): the mesh's,
    // which decide each vertex's terrain, then the view's and the sun's, which decide the vertices needed and the
    // horizon. The same as the previous frame's, what the passes wrote then is kept: their buffers are single, which holds
    // with one frame in flight.
    struct TerrainInputs
    {
        XMFLOAT4 faceX, faceY, faceZ, faceParams;
        double nadir[4];
        XMFLOAT4 ringParams, camPlane; // the mesh's, up to here
        XMFLOAT4 lightDir, camRight, camUp, camForward;
        XMFLOAT4 waveCull; // only .w is read by terrain compute; wave directions belong to vertex/sea rendering
    };
    TerrainInputs mTerrainInputs = {};
    bool mTerrainKept = false; // the terrain's buffers hold what its passes computed from mTerrainInputs
    bool mTerrainSlid = false;  // the previous frame's mesh had slid
    bool mTerrainPairs = false; // the terrain's buffers come from the lattice in pairs of floats (round 8)
    struct ObjectPlacementInputs {
        double cam[3], foot[3];
        float pixelAngle;
        UINT flags, planeCount;
        INT32 planes[3][4];
        XMFLOAT4 detailOrigin, planetSeason, foliageShadowInfo, cityLandGrid;
        INT32 detailAnchor[4];
        UINT erosionMode[4], taaBits, plantEpoch, activeMoon, stateMask;
    };
    ObjectPlacementInputs mObjectInputs = {};
    bool mObjectPlacementKept = false;
    bool mObjectPlacementRanPlants = false;
    // Persistent 2-table exact-ground & rejected-cell cache for ObjectCandidates/ObjectPlacement (ObjectPlacement.hlsl).
    static const UINT ObjGroundSlots = 1u << 18; // OBJ_GROUND_BUCKETS (1<<15) * 8 slots/bucket
    struct ObjGroundKey {
        UINT plantEpoch, activeMoon, surfaceFlags, taaBits, flags;
        UINT erosionMode[4];
        XMFLOAT4 planetSeason, cityLandGrid;
    };
    ComPtr<ID3D12Resource> mObjGround, mObjGroundClaims, mObjGroundZero;
    ObjGroundKey mObjGroundKey = {};
    UINT mObjGroundParity = 0;
    bool mObjGroundReset = true;
    struct PlantCacheKey {
        float seasonX, seasonY, seasonZ, seasonW, cityEnabled;
        UINT surfaceFlags, taaBits, activeMoon;
        UINT erosionMode[3];
    };
    PlantCacheKey mPlantCacheKey = {};
    bool mPlantCacheKeyValid = false;

    Glare mGlare; // the lens's glare over the composite image, with MYPLANETENGINE_GLARE
    Adaptation mAdaptation; // the eye's local adaptation, a pyramid of the image's light read by the tone map

    // Close-up materials, generated once at startup (docs/spec-textures-generees.md): two texture arrays,
    // colour and cavity, then slope and height, one slice per material, with their mips. Must match
    // MaterialGenerator.hlsl and PixelShader.hlsl.
    static const UINT MaterialCount = GROUND_MATERIAL_COUNT;
    static const UINT MaterialSize = 1024;
    static const UINT MaterialMips = 11;  // 1024 down to 1
    ComPtr<ID3D12Resource> mMaterials[2];
    ComPtr<ID3D12Resource> mCityGardens; // Optional sparse land-use field of the terrestrial city.

    // Atmosphere tables, computed once at startup: transmittance, multiple scattering, sky irradiance.
    ComPtr<ID3D12Resource> mAtmosphereLuts[3];
    ComPtr<ID3D12Resource> mSlopeLut;
    // The clouds (Clouds.hlsli): their weather turns east with the wind on one shared clock, independent of the camera
    // and of the render count; paused at startup at MYPLANETENGINE_WEATHER_TIME, 0 by default (Space, V: x5).
    double mWeatherTime = 0.0, mWeatherRate = 1.0, mWindTime = 0.0;
    bool mWeatherPaused = true;
    bool mCloudsOn = true;         // key N; MYPLANETENGINE_NO_CLOUDS for the benches that want none
    UINT mErosionMode = 2;         // key 1: the erosion shown, 2 full, 1 ravines only, 0 none, to compare in flight
    bool mCloudsReference = false; // key C: finer integration steps
    // Their four textures (assets/clouds): the shape and the cirrus' fibres, the erosion, the vertical profiles, the
    // planet's weather map.
    ComPtr<ID3D12Resource> mCloudShape, mCloudDetail, mCloudProfiles, mCloudWeather;
    // The cloud temporal pass (docs/optimisation.md): one pixel per 4x4 tile traced per frame into the fresh images, then
    // resolved at full resolution with the history, reprojected. MYPLANETENGINE_CLOUD_FULL keeps the single full pass.
    static const UINT CloudTileX = 4, CloudTileY = 4; // CloudsTemporal.hlsli, CLOUD_TEMPORAL_TILE
    // The clouds' diagnostic views that the single pass alone draws (Clouds.hlsli): the weather map, their shadow.
    static constexpr float CloudWeatherView = 33.0f, CloudShadowView = 34.0f;
    // The fresh light and data, one texel per 4x4 tile, then per 2x2 quad for the drifted pixels (PSCloudTraceHalf).
    ComPtr<ID3D12Resource> mCloudFresh[4], mCloudHistory[2][3]; // [the history read this frame][light, data, spread]
    ComPtr<ID3D12PipelineState> mCloudTracePSO, mCloudHalfPSO, mCloudResolvePSO, mCloudResolveFullPSO, mCloudFallbackPSO;
    ComPtr<ID3D12Resource> mCloudFallbackList, mCloudFallbackArgs, mCloudFallbackArgsStart;
    ComPtr<ID3D12CommandSignature> mCloudFallbackSignature;
    static const UINT CloudFallbackCapacity = 1048576u;
    UINT mCloudHistoryIndex = 0, mCloudFrame = 0;
    bool mCloudHistoryValid = false;
    Vec3d mCloudPrevCam = {}, mCloudPrevAxes[3] = {}, mCloudPrevSun = {};
    double mCloudPrevWind = 0.0;
    bool mCloudPrevReference = false, mCloudPrevEnabled = false;
    ComPtr<ID3D12Resource> mCloudConstantBuffers[InFlightCount], mCloudConstantBuffer;
    CloudFrame* mCloudConstantSlots[InFlightCount] = {};
    CloudFrame mCpuCloudConstants = {};
    CloudFrame* mCloudConstants = &mCpuCloudConstants;
    ComPtr<ID3D12Resource> mShipCloudConstantBuffers[InFlightCount], mShipCloudConstantBuffer;
    CloudFrame* mShipCloudConstantSlots[InFlightCount] = {};
    CloudFrame* mShipCloudConstants = nullptr; // same weather, evaluated at the ship, independent of the camera
    Vec3d mSunDir = {}; // keys O and P turn it around the planet's axis
    Vec3d mStartSunDir = {}; // the sun at startup, for the test views that give none

    ComPtr<ID3D12Resource> mConstantBuffers[InFlightCount], mConstantBuffer;
    FrameConstants* mConstantSlots[InFlightCount] = {};
    FrameConstants mCpuConstants = {};
    FrameConstants* mConstants = &mCpuConstants;
    ComPtr<ID3D12Resource> mNadirConstantBuffers[InFlightCount], mNadirConstantBuffer; // the frame's constants, the mesh kept for the exact samples
    FrameConstants* mNadirConstantSlots[InFlightCount] = {};
    FrameConstants* mNadirConstants = nullptr;   // in a flight (round 8)
    ComPtr<ID3D12Resource> mFaceVertexBuffer; // written by the compute shader, then its horizon and shadow height
    ComPtr<ID3D12Resource> mFaceHeightBuffer; // compact 4-byte clamped elevation sidecar for Horizon.hlsl (NaN when culled)
    ComPtr<ID3D12Resource> mFaceShadowBuffer; // compact 8-byte (shadow, half elev, half waterCov) for AtmospherePass
    ComPtr<ID3D12Resource> mFaceSplinePos;    // compact 16-byte (pos, elevation) for SplineNormal
    ComPtr<ID3D12Resource> mFacePlacement;    // compact 16-byte (clampedElev, horizon, waterLevel, 0) for placement
    ComPtr<ID3D12Resource> mFaceCacheState;   // per-vertex horizon/skyVis cache flags (bit0=shadow, bit1=horizon, bit2=skyVis)
    ComPtr<ID3D12PipelineState> mHorizonPSO; // the march toward the sun: horizon and shadow height (Horizon.hlsl)
    ComPtr<ID3D12Resource> mFinePositions; // the fine grid: positions and elevations
    ComPtr<ID3D12Resource> mFineNormals;   // its normals, read by the pixel shader
    ComPtr<ID3D12RootSignature> mFineRootSignature;
    ComPtr<ID3D12PipelineState> mFineTerrainPSO;
    ComPtr<ID3D12PipelineState> mFineNormalsPSO;
    // The face's cells sorted by the pixel shader they need (TerrainContourCells.hlsl): their indices, the whole shader's,
    // then from 6 n^2 the others'; their two indexed draws' arguments, and those arguments' starting values.
    ComPtr<ID3D12RootSignature> mContourCellsRootSignature, mRingChunksRoot;
    ComPtr<ID3D12PipelineState> mContourCellsPSO, mRingChunksPSO;
    ComPtr<ID3D12Resource> mContourCellLists, mContourCellArgs, mContourCellArgsStart;
    static const UINT RingChunksPerRing = RingVertexCount / 64; // max disjoint same-bucket runs per ring (768/32/2 = 12)
    static const UINT MaxRingChunks = MaxRings * RingChunksPerRing;
    static const UINT RingChunkBuckets = 11;
    ComPtr<ID3D12Resource> mRingChunkArgs, mRingChunkCounts, mRingChunkCountsZero;
    D3D12_INDEX_BUFFER_VIEW mContourCellView = {};
    // Temporal 2x2-quad-aligned terrain reuse (TerrainTemporalReproject.hlsl).
    ComPtr<ID3D12RootSignature> mTerrainTemporalRoot;
    ComPtr<ID3D12PipelineState> mTerrainTemporalPSO;
    ComPtr<ID3D12Resource> mTerrainDepthCopy[2], mPrevVisibleDepth, mTerrainShadeDepth;
    ComPtr<ID3D12Resource> mTerrainHistoryHdr, mTerrainHistorySun, mTerrainHistoryMeta[2];
    UINT mTerrainHistoryIndex = 0, mTerrainTemporalFrame = 0;
    bool mTerrainHistoryValid = false, mTerrainFullMode = false;
    Vec3d mPrevTerrainSunDir = {};
    XMFLOAT4X4 mPrevTerrainShipShadow = {};
    XMFLOAT4X4 mTerrainShipPose[SHIP_POSE_COUNT] = {};
    float mTerrainShipWing = 0.f;
    bool mPrevTerrainHasShip = false;
    bool mPrevTerrainHasActors = false;
    // The screen relief (ScreenRelief.hlsl): the relief under each texel of ScreenReliefScale pixels.
    ComPtr<ID3D12Resource> mScreenPositions;
    ComPtr<ID3D12PipelineState> mScreenReliefPSO, mScreenRiversPSO, mScreenRiverTexelPSO;
    ComPtr<ID3D12PipelineState> mScreenRiverArgsPSO;
    ComPtr<ID3D12RootSignature> mScreenRootSignature;
    ComPtr<ID3D12Resource> mScreenWork;
    ComPtr<ID3D12Resource> mScreenRiverCounter, mScreenRiverDispatch;
    ComPtr<ID3D12Resource> mScreenRiverFallback;
    static const UINT ScreenTimestampCount = 81;
    UINT mScreenWorkTexels = 0;
    static const UINT ScreenWorkBytes = (4 + 41) * sizeof(float); // ScreenReliefWork.hlsli
    struct ScreenInputs {
        XMFLOAT4 faceX, faceY, faceZ;
        double nadir[4];
        XMFLOAT4 camera, camRight, camUp, camForward, footprint, layout;
        XMUINT4 erosion;
    };
    ScreenInputs mScreenInputs = {};
    bool mScreenKept = false; // exact reuse only; no reprojection or temporal approximation
    static const UINT ScreenReliefScale = 2, ScreenReliefMaxTexels = (3840 / 2) * (2160 / 2);
    static const UINT ScreenSampleBytes = 16 * sizeof(float); // Planet.hlsli: ScreenSample
    static constexpr double ScreenReliefLow = 150e3, ScreenReliefHigh = 200e3; // its weight's rise, camera altitude (m)
    ComPtr<ID3D12Resource> mIndexBuffer;
    D3D12_INDEX_BUFFER_VIEW mIndexBufferView = {};
    ComPtr<ID3D12Resource> mReadbackBuffers[InFlightCount], mReadbackBuffer;   // the dedicated nadir sample, to know the ground height
    // The planet map (PlanetMap.h): the relief on a cube fixed on the planet, drained, once at startup.
    ComPtr<ID3D12Resource> mPlanetMap;
    void CreatePlanetMap(const Tectonics::Map& tectonics);
    void CreateComputerAtlas(const Tectonics::Map& tectonics, ID3DBlob* planetShader, D3D12_GPU_DESCRIPTOR_HANDLE terrain);
    std::string SurveyTerrain(const std::string& request);
    ComPtr<ID3D12PipelineState> mComputerSurvey;
    D3D12_GPU_DESCRIPTOR_HANDLE mSurveyTerrain{};
    std::vector<Tectonics::Volcano> mSurveyVolcanoes;
    uint64_t mComputerTerrainKey = 0;
    std::string mComputerChart;
    std::vector<float> mComputerElevation;
    std::vector<uint8_t> mComputerWeather;
    std::vector<Vec3d> mComputerCoast;
    void IndexComputerCoast();
    std::string ReadComputerMap(const std::string& request) const;
    // The tectonic map (Tectonics.h): the planet's plates and their fields, once at startup; its time (ms) and size (MB).
    ComPtr<ID3D12Resource> mTectonicMap, mTectonicViews;
    // The volcanoes (docs/spec-volcanisme.md) and their index, two structured buffers beside the map; their count.
    ComPtr<ID3D12Resource> mVolcanoes, mVolcanoIndex;
    UINT mVolcanoCount = 0;
    double mVolcanoMs = 0.0;
    double mTectonicMs = 0.0, mTectonicMb = 0.0;
    Tectonics::Map CreateTectonicMap();
    void ExportCityGround(D3D12_GPU_DESCRIPTOR_HANDLE tectonics);
    // The climate map (Climate.h): the planet's rain, temperatures and winds from its large forms, once at startup, after the
    // tectonic map; its time (ms) and size (MB).
    ComPtr<ID3D12Resource> mClimateMap;
    Climate::Map mClimateCpu; // retained from CreateClimateMap: the erosion level 0 and its cache key, environmental wind and temperature
    double mClimateMs = 0.0, mClimateMb = 0.0, mWeatherMapMs = 0.0; // and the clouds' weather map's time (ms)
    void CreateClimateMap(const Tectonics::Map& tectonics, uint32_t seed, const std::wstring& cache);
    // The erosion's level 0 (Erosion.h): the network of the rivers and the glaciers, once at startup, from the tectonic
    // map; its time (ms), the network's alone, and its size (MB).
    ComPtr<ID3D12Resource> mErosionMap;
    ComPtr<ID3D12Resource> mErosionCourses; // the courses built at startup (ErosionCourseBuild.hlsl), t60
    static const UINT ErosionCourseBytes = 176; // Erosion.hlsli, ErosionCourseRecord
    uint32_t mErosionCourseCount = 0;
    UINT mErosionSize = 0; // the erosion map's side, its cells per face edge (CreateErosionMap)
    double mErosionMs = 0.0, mErosionBuildMs = 0.0, mErosionCoursesMs = 0.0, mErosionRiverMapMs = 0.0, mErosionMb = 0.0;
    bool mErosionRiverMap = false; // the rivers' map for wide footprints is computed (erosionMode.z, Erosion.hlsli)
    void CreateErosionMap(const Tectonics::Map& tectonics, ID3D12PipelineState* formPass);

    // Objects near the camera (docs/spec-objets-proximite.md): stones and grass tufts on the planet's lattice, placed
    // afresh every frame by a compute pass, drawn by one indirect draw per class. Must match Objects.hlsli and
    // ObjectPlacement.hlsl.
    struct ObjectInstance { XMFLOAT3 pos; float size; XMFLOAT3 axisX; float burial; XMFLOAT3 axisY; float elevation; XMFLOAT3 albedo; UINT seed; };
    struct ShapeVertex { XMFLOAT3 pos; float height; XMFLOAT3 normal; float shade; };
    static void BuildRocks(std::vector<ShapeVertex>& vertices, std::vector<UINT>& indices);
    static void BuildTufts(std::vector<ShapeVertex>& vertices, std::vector<UINT>& indices);
    static void BuildMeadowShoots(std::vector<ShapeVertex>& vertices);
    static void BuildDeadwood(std::vector<ShapeVertex>& vertices, std::vector<UINT>& indices);
    static void BuildOutcrops(std::vector<ShapeVertex>& vertices, std::vector<UINT>& indices);
    static const UINT RockVariants = ROCK_VARIANTS, RockVertices = ROCK_VERTICES;
    static const UINT TuftVariants = TUFT_VARIANTS, TuftBlades = TUFT_BLADES, TuftVertices = TUFT_VERTICES;
    static const UINT DeadwoodVariants = DEADWOOD_VARIANTS, DeadwoodVertices = DEADWOOD_VERTICES;
    static const UINT OutcropVariants = OUTCROP_VARIANTS, OutcropVertices = OUTCROP_VERTICES;
    // The stones' instances, then the tufts' from ObjectClassCapacity, the plants' from twice it, the far ones' from three
    // times it (PlanetPlantPlacement), deadwood from four times it, then geological outcrops; the census writes one record per candidate.
    static const UINT ObjectClassCapacity = CLASS_CAPACITY, ObjectCandidates = 262144;
    static const UINT DeadwoodBase = 4 * ObjectClassCapacity, DeadwoodCapacity = DEADWOOD_CAPACITY;
    static const UINT OutcropBase = DeadwoodBase + DeadwoodCapacity, OutcropCapacity = OUTCROP_CAPACITY;
    static const UINT ObjectCapacity = OutcropBase + OutcropCapacity;
    static const UINT RockSlices = STONE_LAST_OCTAVE - STONE_FIRST_OCTAVE + 1;
    static const UINT TuftSlices = TUFT_LAST_OCTAVE - TUFT_FIRST_OCTAVE + 1;
    static const UINT DeadwoodSlices = WOOD_LAST_OCTAVE - WOOD_FIRST_OCTAVE + 1;
    static const UINT OutcropSlices = OUTCROP_LAST_OCTAVE - OUTCROP_FIRST_OCTAVE + 1;
    static const UINT ObjectSlices = RockSlices + TuftSlices + DeadwoodSlices + OutcropSlices;
    static constexpr double ObjectFinestCell = 0.125; // the finest lattice cell, the stones' at OBJECT_OCTAVES.x
    static const UINT ObjectWindow = GROUND_OBJECT_WINDOW;
    static const UINT PlanetPlantWindow = 512; // the plants' tiles per side: trees keep their volume down to 5 pixels
    // The counters: the stones' indirect draw's arguments, then the measures of the gap between their feet and the
    // ground the mesh draws: placed, measured, sum of |gap| (0.01 mm), largest drop of the ground under a foot and rise
    // over it (0.01 mm), largest drop over the burial depth (per mille), objects floating; candidates whose ground was
    // evaluated; largest rise over the visible height (per mille), largest gap on screen (0.01 px); tufts placed; then
    // the tufts' indirect draw's arguments. The plants' (PlanetPlantPlacement): placed and kept, floating, largest gap on
    // screen (0.01 px), the far ones placed and kept; at 37 to 39, the tiles and plants over the capacities.
    enum ObjectStat : UINT { DrawInstances = 1, Placed = 5, Measured, GapSum, GapBelow, GapAbove, FloatRatio, Floating, Evaluated,
                             SinkRatio, GapPixels, TuftsPlaced, TuftArguments, TuftInstances, PlantsPlaced = 21, PlantInstances = 23,
                             PlantFloating = 27, PlantGap, PlantsCoarse, PlantCoarseInstances = 31,
                             DeadwoodPlaced = COUNT_DEADWOOD, DeadwoodArguments = DEADWOOD_ARGUMENTS,
                             OutcropsPlaced = COUNT_OUTCROPS, OutcropArguments = OUTCROP_ARGUMENTS, ObjectCounters = PLANT_SCRATCH_COUNT + 1 };
    static constexpr float ObjectsView = 13.0f; // the objects' diagnostic view, MYPLANETENGINE_VIEW=objects
    static constexpr float HeightView = 25.0f;  // the height seen over the ground, then the distance: every object drawn
    ComPtr<ID3D12RootSignature> mObjectRootSignature, mTuftPrepRoot;
    ComPtr<ID3D12PipelineState> mObjectCandidatesPSO; // the first pass, light: the candidates that may be seen
    ComPtr<ID3D12PipelineState> mObjectPlacementPSO;  // the second, heavy: their ground, kept or not
    ComPtr<ID3D12PipelineState> mTuftPrepPSO;
    ComPtr<ID3D12CommandSignature> mObjectDispatchSignature;
    ComPtr<ID3D12PipelineState> mObjectPSO;
    ComPtr<ID3D12PipelineState> mTuftPSO;
    ComPtr<ID3D12PipelineState> mDeadwoodPSO, mDeadwoodShadowPSO;
    ComPtr<ID3D12PipelineState> mOutcropPSO, mOutcropShadowPSO;
    ComPtr<ID3D12CommandSignature> mObjectCommandSignature;
    ComPtr<ID3D12Resource> mObjectInstances;
    ComPtr<ID3D12Resource> mTuftPrepBuffer, mTuftLodIds, mTuftLodArgs, mTuftLodArgsReset;
    ComPtr<ID3D12Resource> mObjectCounters;
    ComPtr<ID3D12Resource> mObjectCandidates;    // the first pass's list
    ComPtr<ID3D12Resource> mObjectDispatch;      // the second pass's dispatch, then the candidates' count
    ComPtr<ID3D12Resource> mObjectCountersReset; // upload: the arguments with no instance, the measures at 0; the dispatch
    ComPtr<ID3D12Resource> mObjectReadbacks[InFlightCount], mObjectReadback;
    ComPtr<ID3D12Resource> mObjectInstancesReadback; // in batch mode, with MYPLANETENGINE_OBJECT_LIST or _CENSUS
    ComPtr<ID3D12Resource> mShapeVertices; // the rocks', then the tufts' from mTuftShapeOffset bytes
    ComPtr<ID3D12Resource> mShapeIndices;  // the same, one index list per class
    D3D12_INDEX_BUFFER_VIEW mShapeIndexView = {};
    UINT64 mTuftShapeOffset = 0, mDeadwoodShapeOffset = 0, mOutcropShapeOffset = 0;
    bool mFoliageFade = true; // key H: impostor-mesh fade of the plants (PlanetFoliageLod.hlsli)
    UINT mFoliageFadeFrame = 0;
    // The plants (docs/vegetation-planetaire.md): placed on the planet's lattice, sorted by model and representation,
    // the near ones' meshes drawn first, then the far ones' impostors, those the meshes hide rejected (FoliageHiZ).
    PlanetFoliage mPlanetFoliage;
    FoliageHiZ mFoliageHiZ;
    PlanetPlantPlacement mPlanetPlantPlacement;
    double mFoliagePlaceMs = 0, mFoliageDrawMs = 0, mFrameGpuMs = 0, mPlantPlacementMs = 0, mHiZBuildMs = 0, mHiZCullMs = 0;
    std::vector<PlanetFoliage::Sample> mPlanetFoliageSamples;
    UINT mObjectStats[ObjectCounters] = {}; // the last frame's counters
    std::wstring ObjectStatsText() const;
    std::wstring mTitle;

    // GPU timestamps: frame start, after terrain compute, frame end, object placement/draw, then the atmosphere pass and its clouds.
    ComPtr<ID3D12QueryHeap> mTimestampHeap;
    ComPtr<ID3D12Resource> mTimestampBuffers[InFlightCount], mTimestampBuffer;
    UINT64 mTimestampFrequency = 0;
    double mComputeMs = 0.0; // summed over the title period
    double mScreenReliefMs = 0.0; // the screen-space relief, separated from reusable mesh/fine terrain
    double mDrawMs = 0.0;
    double mObjectMs = 0.0;     // their placement
    double mObjectDrawMs = 0.0; // their draw
    double mCloudPassLastMs = 0.0;
    double mGpuFrameLastMs = 0.0;
    double mCloudPassMs = 0.0; // summed over the title period
    double mOceanMs = 0.0;
    // The performance bench (tools/banc_perf.py): each pass's time, the last frame's and summed over a batch job's samples.
    // The GPU passes first, then the CPU's frame (ms): preparation, recording, submission and present, the wait for the
    // GPU, the cadence (from one present to the next), and the GPU idle between two frames.
    static const UINT PerfGpu = 14, PerfPasses = PerfGpu + 6, SubperfCount = 55;
    double mPerfLast[PerfPasses] = {}, mPerfSum[PerfPasses] = {};
    double mSubperfLast[SubperfCount] = {}, mSubperfSum[SubperfCount] = {};
    double mPerfScreenLast = 0.0;
    double mPerfScreenParts[6] = {};
    double mPerfTerrainParts[4] = {}; // mesh, horizon, fine positions, fine normals
    bool mScreenUpdated = false;
    bool mGpuBreadcrumbs = false;
    std::vector<std::array<double, PerfPasses + 11>> mPerfSamples;
    LARGE_INTEGER mPerfPresent = {};
    UINT64 mPerfGpuEnd = 0;
    UINT mPerfFrames = 0;
    double mDrawMinMs = 1e9; // the fastest frame: the GPU is shared, and other programs' work lengthens the others

    // The benches (D3DAppBench.cpp, Settings.h). Capture for testing: with MYPLANETENGINE_CAPTURE set to a .bmp path,
    // the app renders MYPLANETENGINE_CAPTURE_FRAME frames, 200 by default, saves the last one there and quits.
    UINT mFrameNumber = 0;

    // Tremble test for testing: with MYPLANETENGINE_TREMBLE set to a path prefix, the camera stays still
    // after TrembleWarmup frames while the mesh is placed as if it flew forward, at MYPLANETENGINE_TREMBLE_SPEED
    // (1 by default: speed x1, one 60 fps frame per frame). The next frames, 24 or MYPLANETENGINE_TREMBLE_FRAMES, are
    // saved as prefix_001.bmp, prefix_002.bmp... then the app quits. The terrain is fixed on the planet: any change
    // between these frames is the mesh resampling it, the trembling, or its detail growing as its cells shrink, the
    // mutation (docs/log/spec-stabilite.md).
    static const UINT TrembleWarmup = 60;
    // Batch capture for the quality bench (tools/banc_qualite.py): with MYPLANETENGINE_BATCH set to a list of jobs, one
    // per line, "out.bmp view height latitude longitude pitchDown heading [faceFactor [weatherTime | sunLatitude sunLongitude | weatherTime sunLatitude sunLongitude]]",
    // the app places the camera
    // `height` m above the ground there, re-placed as that ground settles for BatchSettle frames, in the diagnostic view
    // `view` ("-" for none), its mesh sized by faceFactor if given (half of the default: cells twice finer, the same
    // view); after BatchWarm more frames for the temporal smoothing, it saves the frame and goes on; then it quits.
    struct BatchJob {
        UINT route = 0; // one-based test palette row, with the live ship or walker
        bool simulate = false;
        // Paired profiling only. Preserve the flight, pilot, contacts and camera.
        bool hullPair = false, chase = false, hideHull = false, hideParked = false;
        std::wstring path;
        float view;
        double height, latitude, longitude, pitchDown, heading, faceFactor;
        double weatherTime = -1.0; // optional snapshot; otherwise the environment's fixed time
        int month = 0; // optional snapshot month after the explicit sun coordinates
        double sunLatitude = 0, sunLongitude = 0;
        bool sun = false;
    };
    static const UINT BatchSettle = 12, BatchWarm = 40;
    std::vector<BatchJob> mBatch;
    size_t mBatchIndex = 0;
    bool SimulatedRoute() const { return mBatchIndex < mBatch.size() && mBatch[mBatchIndex].simulate; }
    Vec3d mBatchOrigin = {};
    UINT mBatchFrame = 0;
    std::wstring mLabel; // MYPLANETENGINE_LABEL, then what is missing at startup: shown in the title
    ComPtr<ID3D12Resource> mCaptureBuffer;
    ComPtr<ID3D12Resource> mScreenCaptureBuffer; // optional raw field verification with native captures
    D3D12_PLACED_SUBRESOURCE_FOOTPRINT mCaptureFootprint = {};
    struct SlotMeta {
        UINT64 fence = 0;
        bool pending = false;
        bool ranFoliage = false;
        bool usePlantHiZ = false;
        bool screenUpdated = false;
        bool ranSurface = false;
        bool ranOcean = false;
        bool worldPending = false;
        bool readNadir = false;
        bool isBatch = false;
        bool batchReset = false;
        bool batchSample = false;
        UINT teleportGen = 0;
        UINT64 plantSeq = 0;
        bool readBoulders = false;
        Vec3d boulderCamera = {}; // moon-centred origin for this slot's contacts
        Vec3d worldProbePos = {};
        double worldProbeWeatherTime = 0.0;
        LARGE_INTEGER cpuMarks[5] = {};
    };
    SlotMeta mSlots[InFlightCount] = {};
    UINT mFrameSlot = 0;
    UINT mTeleportGen = 0;
    bool mRanPlantPlacement = false;
    UINT64 mNextPlantSeq = 0, mPlantPlacementSeq = 0, mRetiredPlantSeq = 0;
    void ReadBatch();
    UINT BatchCaptureFrame() const;
    bool BeginBatchFrame();
    void SumBatchTimes(const SlotMeta& meta);
    void SaveCapture(bool batchCapture, UINT trembleIndex);

    // Offline film: independent ship and camera poses, fixed clock, global frame numbers.
    struct CineFrame {
        bool cockpit, pilot, bare, cabin, coast;
        double nav[6], cam[6], fov, weather, thrust = -1.0;
    };
    FlightTake mFlightTake;
    FlightComputer::Link mComputerLink;
    FlightComputer::Pilot mComputerPilot;
    bool mComputerOpen = false, mComputerRecording = false, mComputerStarted = false;
    UINT mVoiceActivity = 0;
    ULONGLONG mVoiceActivityUntil = 0;
    bool mComputerSettled = false, mComputerLandingHandoff = false, mComputerServo = false;
    unsigned long long mComputerEpoch = 1;
    double mComputerContactTime = 0, mComputerRetry = 0, mComputerApproachTime = 0;
    Vec3d mComputerVelocity = {}, mComputerGroundOrigin = {};
    std::wstring mComputerInput, mComputerStatus;
    ComputerSurface::Station mComputerStation=ComputerSurface::Station::Outside;
    bool mComputerInShip=false;
    void FinishRecording(bool submit);
    ComputerSurface::Fleet mSurfaceFleet;
    std::string ComputerFleet() const;
    double mComputerNoticeUntil=0;
    std::wstring mComputerNotice;
    void NotifyComputer(const std::wstring& line);
    std::string ComputerObserver() const;
    std::string ComputerVehicle(std::istringstream& args,const std::string& verb);
    void ComputerQuickAction(int button);
    void AdvanceCompanion(double dt);
    bool SurfaceTarget(Vec3d position,double& x,double& y) const;
    void AdvanceSurfaceRover(size_t i,RoverDynamics& pose,double dt,RoverDynamics::Input input);
    RoverDynamics::Input ComputerRoverInput(double dt,RoverDynamics::Input controls);
    std::deque<std::pair<std::wstring,std::wstring>> mComputerLines;
    std::deque<std::string> mComputerInbox;
    std::deque<FlightComputer::Touchdown> mComputerLandings;
    void OpenComputer(bool open);
    void StartComputer(bool ambient);
    bool mComputerAmbient=false;
    bool ComputerInput(UINT msg, WPARAM key, LPARAM flags);
    void ComputerLine(const std::wstring& who, const std::wstring& line);
    bool SendComputerTurn(const std::wstring& text);
    std::string ComputerRequest(const std::string& line);
    std::string ComputerInstruments() const;
    FlightComputer::Waypoint ComputerSite() const;
    void CancelComputer(const char* reason, bool discardVoice = false);
    void AdvanceComputer(double dt);
    void ComputerTouchdown();
    void ComputerDeparture();
    Mission::Place ComputerTarget() const;
    FlightComputer::Guidance ComputerGuidance() const;
    std::vector<CineFrame> mCine;
    double mCineFps = 60.0, mCineFov = 60.0, mCineShipGround = 0.0;
    double mFlightFovOffset = 0.0;
    double mWeaponFovOffset = 0.0;
    double ViewFov() const { return mCineFov + mFlightFovOffset + mWeaponFovOffset; }
    UINT mCineIndex = 0, mCineEnd = 0, mCineLead = 0;
    bool mCineClamped = false;
    double mCineGpuMs = 0, mCineWallMs = 0; UINT mCineTimed = 0; LARGE_INTEGER mCineMark = {}; // ms per frame, in cine.log
    std::unique_ptr<CineVideo> mCineVideo; // MYPLANETENGINE_CINE_VIDEO: frames to ffmpeg, not to BMP files
    std::unique_ptr<FlightAudio> mFlightAudio; // MYPLANETENGINE_FLIGHT_AUDIO: 48 kHz stereo WAV locked to 60 fps flight takes
    ComPtr<ID3D12PipelineState> mCineGroundPSO;
    ComPtr<ID3D12Resource> mCinePoints, mCineGround, mCineGroundReadback;
    D3D12_GPU_DESCRIPTOR_HANDLE mCineTectonics = {};
    void ReadCine();
    void InitCine(D3D12_GPU_DESCRIPTOR_HANDLE tectonics);
    bool BeginCineFrame();
    void SampleCineMotion(UINT index);
    void ClampCine();
    void EndCineFrame();
    void LogCine(const char* message) const;

    UINT mRtvDescriptorSize = 0;
    UINT mFrameIndex = 0;
    UINT64 mFenceValue = 0;
    HANDLE mFenceEvent = nullptr;

    // Camera, in planet coordinates (planet centre at the origin).
    Vec3d mCamPos = {};
    Vec3d mCamForward = {};
    using CameraMode = FlightFrame::CameraMode;
    CameraMode mCameraMode = CameraMode::Free;
    int mCameraBody = -1;      // reacquire on entry or placement
    Vec3d mCameraCentre = {};
    double mCameraRadius = PlanetRadius;
    FlightFrame::Orbit mOrbitFrame;
    double mGroundHeight = 0.0; // terrain height under the camera, read back from the GPU
    double mFaceFactor = 2.0;   // face half-width = factor x height above the ground
#if TERRAIN_FOLD_REVIEW
    float mFoldRoughness = 0;
    TerrainFoldGrid::LocalFrame mFoldLocalFrame;
    bool mFoldAtlasValid = false;
    UINT mFoldErosion = ~0u;
    CityGradeConstants mFoldGrade = {};
#endif
    double mCameraSpeed = 100.0; // detached-camera travel speed in metres per second
    bool mWireframe = false;

    // Mesh placement: the face's frame, size and ring count. Key G freezes it (diagnostic): the camera
    // keeps moving, the mesh stays where it was, so any trembling left is not the mesh sliding.
    bool mMeshFrozen = false;
    bool mFaceted = false;      // key R: faceted shading, from the triangles, to compare
    Vec3d mMeshX = {}, mMeshY = {}, mMeshZ = {};
    Vec3d mMeshOffset = {};
    double mMeshOuterSpan = 0.0;
    double mMeshHalfWidth = 0.0;
    UINT mMeshRingCount = 0;
    bool mMeshAnchorValid = false;
    bool mMeshAnchorFullScreen = false;
    UINT mMeshAnchorTeleportGen = 0;
    UINT mMeshAnchorErosionMode = 0;
    UINT mConsecutiveMeshRebuilds = 0;
    float mMeshAnchorFineWeight = 0.0f;
    float mMeshAnchorWave = 0.0f;
    float mMeshAnchorCityPads = 0.0f;
    double mPrevMeshCamPlaneX = 0.0, mPrevMeshCamPlaneY = 0.0, mPrevMeshCamHeight = 0.0;
    XMFLOAT3 mPrevMeshSunDir = { 0.0f, 0.0f, 0.0f };
    bool mLooking = false;
    POINT mLastMouse = {};

    // The player's ship (Ship.h, assets/vaisseau; D3DAppShip.cpp): flown with keyboard and mouse, seen from its cockpit
    // or from behind. Tab cycles ship views. Backspace detaches the camera.
    // MYPLANETENGINE_VAISSEAU selects the initial view (the benches start free);
    // MYPLANETENGINE_VERRIERE=pluie, nuage or givre forces the glass's weather, for the captures. See UpdateShip.
    enum class View { Free, Cockpit, Chase, Bare, Walk }; // Walk leaves the stationary ship at its saved pose
    View mView = View::Free;
    Ship mShip;
    // The lunar pad's pressurised dome: set where the shuttle first parks on a moon, opened once it is sealed to leave.
    Dome mDome;
    // MYPLANETENGINE_SHUTTLE_TRAFFIC: a file of written flights for a second shuttle, the player's own model drawn twice
    // (Ship.h, the twin). One flight a block: `flight <bank: -1 Exolune's, 0 moon 1's> <start: seconds, or key>
    // <ground: the pad's height in the bank's frame> <stay|leave>`, then `at` rows: seconds, x, y (bank metres), height
    // of the gear over that ground, heading (degrees from east), pitch (degrees), forward and lift thrust (0 to 1).
    // Key 9 starts the flights that wait for it. Before its start a flight stands at its first row; after its last
    // it stays there or has left.
    struct TrafficPoint { double t, x, y, h, heading, pitch, ahead, lift; };
    struct TrafficFlight { int bank = -1; bool keyed = false, leaves = false; double start = 0, ground = 0, begun = -1; std::vector<TrafficPoint> path; };
    std::vector<TrafficFlight> mTraffic;
    double mTrafficClock = 0.0;
    bool mTwinDrawn = false, mTwinFlying = false, mTwinPlumes = false, mTrailDrawn = false;
    Vec3d mTwinPos = {};
    ShuttleTrail mTrail;
    void LoadShuttleTraffic();
    void UpdateShuttleTwin(float dt, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ);
    // MYPLANETENGINE_DOME: optional explicit override; otherwise auto-loaded from <moonBankDir>/domes.json
    // with fallback to lunar_landing_pad instances in <moonBankDir>/layout.json.
    struct PadDome {
        double spec[6] = {}; // x, y, deck_z, radius, axis_deg, initial_open
        double footAboveDeck = DomeFootAboveDeck;
        double padYawDeg = 90.0;
        double console[3] = {};
        bool hasConsole = false;
        std::wstring name;
        double open = 0.0, target = 0.0, velocity = 0.0;
        bool held = false, manualOverride = false, approachOpened = false, drawn = false;
        bool soundMoving = false, soundVented = false;
        Vec3d worldCentre = {}, worldConsole = {};
    };
    std::vector<PadDome> mDomes;
    double mDomeEnvOverride = -1.0;
    double mDomeEnvValues[Dome::Count] = { -1.0, -1.0, -1.0, -1.0 };
    double mDomeTestOverride = -1.0;
    int mDomeConsoleIndex = -1;
    std::wstring mDomeNotice;
    double mDomeNoticeUntil = 0.0;
    static constexpr double DomeFootAboveDeck = 2.08; // the lunar pad's blast wall over its deck (m)
    void LoadMoonDomes(const std::wstring& moonBankFolder);
    void UpdateMoonDomes(float dt, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ, const Vec3d& sun, double flux);
    void FillDomeAudio(WorldSound& sound) const;
    void ShowDomeNotice(const wchar_t* notice);
    bool TogglePadDome(size_t index);
    bool ToggleNearestPadDome();
    bool TriggerDomeForTakeoff();
    bool DomeBlockingTakeoff();
    City mCity;
    Characters mCharacters;
    Weapon mWeapon;
    EmPistol::EmPistolState mWeaponState;
    EmPistol::WeaponPose mWeaponPose;
    EmPistol::WeaponRenderState mWeaponRender;
    EmPistol::WeaponShotEvent mWeaponEvents;
    EmBallistics mEmBallistics;
    EmVfx mEmVfx;
    std::vector<EmImpactEvent> mPendingWeaponImpacts;
    std::vector<EmSlugTracer> mWeaponTracers;
    std::vector<EmBallistics::DomeTarget> mWeaponDomeTargets;
    bool mWeaponAdsHeld = false, mWeaponFireHeld = false;
    bool mWeaponFireQueued = false, mWeaponToggleQueued = false, mWeaponHolsterQueued = false;
    bool mWeaponReloadQueued = false, mWeaponForceHolster = false;
    double mWeaponMouseDx = 0.0, mWeaponMouseDy = 0.0, mWeaponClock = 0.0;
    ULONGLONG mMouseHoldTick = 0;
    int mWeaponTestMode = 0, mWeaponTestFireLead = -1, mWeaponTestReloadLead = -1;
    bool mWeaponTestFired = false, mWeaponTestReloaded = false, mWeaponTestPreShot = false;
    void HolsterWeapon(bool immediate = false);
    EmBallistics::FireContext MakeWeaponFireContext(const Vec3d& muzzleWorld, const Vec3d& aimDir) const;
    void UpdateWeaponState(float dt);
    // A second bank standing on moon 1 (the lunar spaceport, MYPLANETENGINE_CITY_MOON_ASSETS), drawn in that moon's frame;
    // near moon 1 it owns the grading, land mask and shadows that Exolune's bank owns elsewhere (D3DAppCity.cpp).
    City mMoonCity;
    struct RoverDriver {
        int vehicle=-1,nearby=-1;
        int direction=0; // +1 boarding, -1 dismounting
        double progress=0, lookX=0, lookY=0;
        RoverBoarding::Stop outside{};
        RoverBoarding::Pose access{};
        Vec3d chaseEye{},chaseLook{};
        double yaw=0,pitch=-.255;
        bool chase=false;
        double exitWarning=0,effort=0;
        Vec3d floor{},forward{},up{};
        std::vector<RoverDynamics::Boulder> boulders;
    } mDriver;
    float mRockHeight[RockVariants] = {};
    void ReadRoverBoulders(const UINT* counters,Vec3d camera);
    bool Driving() const { return mDriver.vehicle>=0; }
    double RoverGround(double x,double y) const;
    void GroundRovers();
    bool RoverLanding(const RoverDynamics&,RoverBoarding::Stop&) const;
    void UpdateRoverAccess(double dt);
    int NearbyRover() const;
    bool ToggleRover();
    void ParkRover();
    void ToggleRoverCamera();
    void DriveRover(double dt,double throttle,double steer,bool brake);
    void RoverCamera(const RoverDynamics& state);
    static constexpr unsigned MoonCityBody = 0;
    // The bank that stands on the body holding `position`, with its body's centre; nullptr where none does.
    City* CityAt(const Vec3d& position, Vec3d& centre);
    void GradeMoonSurface(); // moon 1's CPU field meets its bank's earthworks (Airless::MoonGrades)
    // A point of a bank's frame (metres east, north, above the body's radius) in the world, with that frame's axes;
    // moon < 0 is Exolune's bank. False without that bank.
    bool CityPoint(int moon, double x, double y, double z, Vec3d& point, Vec3d& east, Vec3d& north, Vec3d& up) const;
    void UpdateCityFrame(const Vec3d&,const Vec3d&,const Vec3d&,DirectX::FXMMATRIX);
    void ApplyCityWalking();
    void ConstrainCityWalking(Vec3d& next);
    void UpdateCityDoors(float dt);
    XMFLOAT2 UpdateCityShelter(float wetness);
    bool ToggleNearbyDoor();
    bool ToggleSeat();
    bool mSeatAvailable=false,mSeated=false;
    Vec3d mSeatEye={},mSeatForward={},mSeatBase={};
    double mSeatCushion=0;
    Vec3d mSeatCorner={},mSeatApproach={};
    double mSeatBlend=0,mSeatYaw=0,mSeatPitch=0;
    City* mDoorCity = nullptr;
    UINT mDoorState = UINT(-1);
    bool mDoorTargetOpen = false, mDoorSliding = false, mDoorReverse = false;
    Vec3d mDoorWorldPos = {};
    Audio mAudio; // ship, habitat and headset share one listener
    Vec3d mShipPos = {}, mShipForward = {}, mShipUp = {}, mShipVelocity = {}; // planet frame; velocity in m/s
    FlightDynamics::Cues mFlightCues;
    FlightDynamics::Pilot mFlightPilot;
    FlightDynamics::Loads mFlightLoads;
    TransportEquipment mTransport;
    using LandingSite = TransportLanding::Site;
    using LandingReport = TransportLanding::Report;
    LandingSite mLandingSite;
    LandingReport TransportLandingReport() const;
    Vec3d mSearchOrigin = {};
    double mSearchTime = 0, mPadStallTime = 0;
    Vec3d TransportPad(unsigned i, Vec3d origin, Vec3d forward, Vec3d up) const;
    LandingSite SiteFromPads(const Vec3d (&points)[3], bool dry, Vec3d vertical) const;
    LandingSite CurrentLandingSite() const;
    bool Landable(const LandingSite& site) const;
    double PadGap(const LandingSite& site, Vec3d origin, Vec3d forward, Vec3d up) const;
    void GroundTransport(const LandingSite& site);
    void TransportLandingCommand();
    void TransportToggle(TransportEquipment::Part part);
    bool TransportInView() const;
    void TransportNotice(const wchar_t* notice);
    bool mPauseOpen = false, mAtTitle = false;
    enum class MenuScreen { Home, Pause, Free, Load, Save, Controls, Confirm };
    enum class MenuAction { Back, Continue, NewDay, Free, Load, Save, Controls, Exit, Home, Resume,
                            Walk, Port, Orbit, ChooseSlot, Cancel, Confirm };
    struct MenuChoice {
        MenuAction action;
        std::wstring title, sub, label, headline, description;
        int slot=-1;
    };
    MenuScreen mScreen=MenuScreen::Home, mPreviousScreen=MenuScreen::Home;
    MenuChoice mPendingChoice{};
    std::vector<MenuChoice> mMenuChoices;
    std::wstring mMenuMessage;
    int mMenuIndex=0, mPreviousIndex=0, mRootIndex=0;
    void OpenTitle();
    void ShowMenu(MenuScreen screen,int preferred=0);
    void ChooseMenu(MenuChoice choice,bool confirmed=false);
    void BackMenu();
    bool FrontInput(UINT msg,WPARAM key,LPARAM flags);
    void TitleCamera();
    int mMenuPage = 0, mMenuHover = -1, mMenuFocus = -1, mMenuPressed = -1;
    std::wstring mTransportNotice;
    double mTransportNoticeUntil = 0;
    void SetPauseMenu(bool open);
    bool PauseInput(UINT msg, WPARAM key, LPARAM flags);
    void DrawInterface();
    // The GPU may still be reading the previous frame when a click changes a page.
    struct UiUpload {
        ComPtr<ID3D12Resource> buffer;
        UINT64 revision = 0;
        UINT kind = 0, width = 0, height = 0, fps = 0;
    } mUiUpload[InFlightCount];
    UINT64 mUiRevision = 1;
    RECT mPanelRect = {};
    double TransportClearance() const;
    double TransportDepth(Vec3d forward, Vec3d up, Vec3d vertical) const;
    double mTransportGround = 0;
    bool mTransportGroundKnown = false;
    float mThrottleLever = 0.0f;
    Vec3d mShipContactImpulse = {}; // accepted change in velocity for the pilot's head at impact
    Vec3d mShipRate = {};          // pitch up, yaw right, roll right (rad/s)
    double mStickX = 0.0, mStickY = 0.0; // the mouse's virtual stick, -1 to 1, recentring
    double mThrottle = 0.0;        // wheel notches from coasting to continuous full thrust
    V9Station::GripCycle mPilotGrip;
    V9Station::Posture mPilotPose{};
    double mHeadYaw = 0.0, mHeadPitch = 0.0; // free look with the right button (rad): the pilot's head, the chase's orbit
    bool mHud = false;      // U: the head-up display on the canopy, off at start
    bool mCoordinates = false; // I opts into a diagnostic screenshot readout
    bool mShowFps = true; // Shift+I in either window mode
    double mFpsSeconds = 0.0;
    UINT mFpsIntervals = 0, mVisibleFps = 0;
    bool mHeadFree = false; // H: the mouse turns the head until H again; the head then stays where it was left
    bool mHeadKept = false; // the head stays put while the mouse flies, after H or the right button; R brings it back to rest
    Vec3d mHeadSway = {}, mHeadSwayRate = {}; // the eye pushed by the accelerations, ship axes (right, up, forward), m
    Vec3d mEyeSpin = {};                      // the eye's velocity from the ship's turns, last frame (m/s)
    double mHeadTilt = 0.0, mHeadTiltRate = 0.0; // the head's roll behind the ship's, towards the left (rad)
    double mPlume = 0.0;    // smoothed positive axial thrust at the rear nozzles, 0 to 1
    TransportExhaust mTransportExhaust;
    double mJets[5] = {};   // the attitude jets' commands, -1 to 1: slide right, lift, roll right, pitch up, yaw right
    Vec3d mCamUp = {};             // screen up supplied by the current controller
    Vec3d mChaseOffset = {};       // the chase camera from the ship, lagging behind its turns
    double mChaseAim = 2.;         // along the hull, aft for a requested boarding view
    Vec3d mPrevShipPos = {}, mPrevShipForward = {}, mPrevShipUp = {};
    double mRawDx = 0.0, mRawDy = 0.0; // raw mouse motion, the ship's views
    bool mMouseHeld = false;       // cursor hidden and kept in the window
    bool mMouseFree = false;       // M: the cursor left to Windows in the ship's views, the window still in front
    double mClock = 0.0, mEntryFlowPhase = 0.0;
    float mRadioLamp = 0, mRadioEnvelope = 0;
    View mWalkReturnView = View::Cockpit;
    Walker mWalker;
    WalkTerrain mWalkTerrain;
    double mWalkPatchAnchor=0;
    Vec3d mWalkSafeFoot={};
    double mWalkSafeEye=Walker::Eye;
    bool mWalkSafeGrounded=false;
    Vec3d mWalkFoot = {}, mWalkVelocity = {}, mWalkPatchCentre = {}, mWalkPatchX = {}, mWalkPatchY = {};
    Vec3d mWalkReturnPos = {}, mWalkReturnForward = {}, mWalkReturnUp = {};
    bool mWalkProbePending = false, mWalkPatchValid = false, mStartWalking = false, mStartSeated = false;
    bool mWalkJump = false, mWalkBob = true, mAudioMuted = false, mAudioReady = false;
    double mWalkNoticeUntil = 0.0;
    ComPtr<ID3D12PipelineState> mWalkGroundPSO, mWalkSourcePSO, mWorldSoundPSO;
    ComPtr<ID3D12PipelineState> mPickupPSO;
    ComPtr<ID3D12Resource> mPickupGround,mPickupReadback;
    V9Pickup::Survey mPickupSurvey;
    std::vector<V9Pickup::Obstacle> mPickupRocks;
    bool SurveyPickupGround();
    bool FindV9Pickup(int body,V9Pickup::Pose& pose);
    struct Recall {
        V9Recall::Flight flight;
        Vec3d deck={}, up={}, forward={}; // destination in its body's frame
        int body=-1;
        bool active=false, closing=false, offPad=false;
        double notice=0.;
    } mRecall;
    bool V9RecallActive() const { return mRecall.active; }
    const char* V9RecallState() const;
    void WriteV9Recall(std::ostream& out) const;
    std::string V9RecallReply() const;
    std::string RequestV9Recall(int body, Vec3d deck, Vec3d up, Vec3d forward, bool offPad);
    void AdvanceV9Recall(double dt);
    ComPtr<ID3D12RootSignature> mWalkColumnRoot, mWorldSoundRoot;
    ComPtr<ID3D12Resource> mWalkPoints, mWalkSource, mWalkGround, mWalkReadback, mWorldSound, mWorldReadbacks[InFlightCount], mWorldReadback;
    XMFLOAT4 mHabitat[6] = {}; // habitat/weather, foot contacts, then observer canopy/height
    // b1 of the resolve root, shared by airborne particles, the lightning and the suit.
    struct WeatherVisualFrame {
        XMFLOAT4 visor, airborne, observerMotion, lightning;
        UINT seed, kind;
        float leafCeiling, cloudExtinction;
        XMFLOAT4 snowState; // falling snow, snow dryness [0..1], synchronized wind gust, reserved
        XMFLOAT4 roofGrid, wearer; // city roof sampling, head acceleration xy, visor exposure, enclosure
    } mWeatherVisuals = {};
    static_assert(sizeof(WeatherVisualFrame) == 32 * sizeof(float));
    XMFLOAT2 mCityShelter={};
    bool mHelmetWorn=true;
    Vec3d mLastGaze={},mGazeRate={};
    float mGlassWetness=0;
    struct Storm {
        Vec3d source = {};
        double chargeNeeded = 2.4, age = -1;
        unsigned sequence = 0, seed = 0;
        bool echoPending = false, thunder = false;
    } mStorm;
    float mVisorWater = 0.0f, mVisorCondensation = 0.0f;
    double mVisorBreathPhase = 0.0;
    bool mVisorRainReset = true;
    ComPtr<ID3D12Resource> mVisorWaterMap[2], mVisorDrops, mVisorMerges;
    ComPtr<ID3D12RootSignature> mVisorRainRoot;
    ComPtr<ID3D12PipelineState> mVisorRainPSO[3];
    void CreateVisorRain(D3D12_CPU_DESCRIPTOR_HANDLE read, D3D12_CPU_DESCRIPTOR_HANDLE write);
    void UpdateVisorRain(float dt, D3D12_GPU_DESCRIPTOR_HANDLE maps);
    static constexpr UINT VisorEnvWidth = 98, VisorEnvHeight = 48; // 96 longitude bins and two wrap gutters
    static constexpr DXGI_FORMAT VisorEnvFormat = DXGI_FORMAT_R16G16B16A16_FLOAT;
    ComPtr<ID3D12Resource> mVisorEnvironment[2];
    ComPtr<ID3D12Resource> mVisorScatter;
    ComPtr<ID3D12PipelineState> mVisorScatterPSO;
    UINT mVisorScatterWidth = 0, mVisorScatterHeight = 0;
    ComPtr<ID3D12PipelineState> mVisorEnvironmentPSO, mVisorResolvePSO, mVisorGlassPSO;
    UINT mVisorEnvIndex = 0;
    bool mVisorEnvValid = false;
    Vec3d mVisorEnvPosition = {}, mVisorEnvSun = {};
    ComPtr<ID3D12PipelineState> mWeatherParticlePSO, mWeatherFlashPSO;
    void CreateWeatherPipelines(const D3D12_GRAPHICS_PIPELINE_STATE_DESC& fullscreen);
    void UpdateLocalWeather(double dt, bool airless, double clearance, const Vec3d& wind,
                            const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ);
    void DrawLocalWeather(D3D12_CPU_DESCRIPTOR_HANDLE depth, const Ship::Tables& tables);
    float mObserverCanopy=0;
    float mSmoothRain = 0.0f, mSmoothSnow = 0.0f, mSmoothCloud = 0.0f, mSmoothCloudExt = 0.0f, mSmoothCloudSunT = 1.0f;
    float mShipWashAudio = 0.0f;
    DownwashSim mDownwashSim;
    uint32_t mDownwashUploaded = 0;
    bool mWeatherFilterValid = false;
    FootContact CurrentFootContact() const;
    bool CityFootContact(FootContact& contact) const;
    bool mWorldPending = false, mWorldValid = false, mWorldWeatherValid = false;
    D3D12_GPU_DESCRIPTOR_HANDLE mWorldTectonics = {}, mWorldPlanet = {}, mWorldClouds = {}, mWorldMaterials = {};
    Vec3d mWorldProbePos = {};
    Vec3d mWorldMeasuredPos = {};
    double mWorldProbeWeatherTime = 0.0, mWorldMeasuredWeatherTime = 0.0;
    double mWorldNextProbe = 0.0;
    void InitializeWorld(D3D12_GPU_DESCRIPTOR_HANDLE tectonics, D3D12_GPU_DESCRIPTOR_HANDLE planet,
        D3D12_GPU_DESCRIPTOR_HANDLE clouds, D3D12_GPU_DESCRIPTOR_HANDLE materials, UINT gardenOffset);
    void QueueWalkGround();
    void InitializeWalkGround();
    void ReadWalkGround();
    bool ExportContactColumns();
    void ToggleWalking(bool immediate=false);
    void PrepareWalker(double floor,double eye);
    V9Transfer::Cycle mTransfer;
    void BeginTransfer(bool entering);
    void UpdateTransfer(double dt);
    struct Cabin {
        // In transit the deck owns both motion and gaze, even between bodies.
        bool attached=false;
        Vec3d foot={}, look={};
        double travel=0, stepOffset=0;
        bool requested=false, automatic=false, door=false, pilot=false;
        int seat=-1;
        double Open() const { return travel*travel*(3-2*travel); }
    } mCabin;
    bool CabinFlight() const { return mView==View::Walk && mCabin.attached; }
    bool CanDelegateFromCabin() const;
    void AttachCabinWalker(Vec3d foot);
    bool CanLeavePilot() const;
    void PlaceCabinWalker();
    void PlaceCabinSeat();
    void ReleaseCabinWalker();
    Vec3d CabinLocal(Vec3d v) const;
    Vec3d CabinPoint(Vec3d p) const;
    void BindCabinFloor(Vec3d centre,double radius);
    bool OnShuttle(bool* inside=nullptr) const;
    bool UpdateCabin(float dt);
    bool UseWalkAction();
    void UpdateWalking(float dt);
    PlayerBodyFrame PlayerFrame() const;
    bool V9PilotAvailable() const;
    PlayerBodyFrame PilotFrame() const;
    void QueueWorldSound();
    void ReadWorldSound(UINT slot);
    void UpdateWorldSound(float dt);
    void ShipSound(ShipCue cue, float gain = 1.0f, float pitch = 1.0f);
    void UpdateShipSounds();
    std::array<double, TransportEquipment::Count> mSoundPart{};
    std::array<int, TransportEquipment::Count> mSoundMotion{};
    bool mSoundPartsKnown = false, mSoundSupersonic = false;
    void ToggleAudio();
    SoundListener AudioListener() const;
    bool RadioAvailable() const;
    void RequestRadio();
    void EmitFootstep(float strength);
    // Flight movement is accepted only after its terrain corridor has passed through the normal frame fence.
    struct FlightPose { Vec3d camera,forward,up,ship,shipForward,shipUp; };
    FlightPose FlightPoseNow() const;
    void SetFlightPose(const FlightPose& pose);
    void InitializeFlightContact();
    void ResetFlightContact();
    void ReadFlightContact();
    void PrepareFlightContact(const FlightPose& before);
    void QueueFlightContact();
    ComPtr<ID3D12PipelineState> mFlightContactPSO,mFlightTerrainPSO;
    ComPtr<ID3D12RootSignature> mFlightContactRoot;
    ComPtr<ID3D12Resource> mFlightSource;
    ComPtr<ID3D12Resource> mFlightPoints[2],mFlightContacts[2],mFlightReadback[2];
    CityGradeConstants mCityGrade={}; // this frame's earthworks, for the frame and the flight contact
    FlightContact::Probe mFlightProbes[2];
    FlightContact::Span mFlightSpans[2];
    FlightPose mFlightBefore,mFlightAfter,mFlightLastAccepted;
    Vec3d mFlightSafeCentre[2]={};
    double mFlightSafeRadius[2]={},mFlightSafeDepth[2]={};
    View mFlightAcceptedView=View::Free;
    View mFlightView=View::Free;
    bool mFlightActive[2]={false,false},mFlightPending=false,mFlightQueued=false,mFlightRecovery=true;
    Vec3d mFlightSlideNormal={},mFlightSlideOrigin={};
    unsigned mFlightSlideBody=0;
    void UpdateShip(float dt);
    double RestingHeadPitch() const;
    void MoveShipThrottle(double detents);
    void UpdateShipCamera(float dt);
    FlightDynamics::Field ShipField() const;
    Vec3d ClimateWindAt(Vec3d position) const; // the climate's mean and the depressions' (SeaState.h)
    void AdvanceEntryFlow(double dt);
    void MeasureShipAir(Vec3d position, Vec3d velocity, double altitude, double dt);
    void UpdateShipFrame(float dt, const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ);
    void PlaceShipAtCamera();
    void HoldMouse(bool hold);
    void SetView(View view,bool continuous=false);
    Gameplay mGameplay;
    // A transport mission (Mission.h, D3DAppMission.cpp): its two pads on their bodies, its checklist on the keys, its
    // guidance on the shuttle's navigation glass. Without a mission, every key, screen and automatism is as before.
    Mission::State mMission;
    struct MissionPad {
        Vec3d point = {}, up = {0, 1, 0};              // the ground under the parked shuttle, from its body's centre; the vertical
        Vec3d normal = {0, 1, 0}, forward = {0, 0, 1}; // the parked attitude
        double surface = 0;                            // on Exolune, that ground above the sea (m)
        int body = -1;                                 // Exolune -1, else the moon
        bool air = false;                              // the cast may walk to the ramp
    } mMissionPads[2];                                 // departure, arrival
    double mMissionFarUntil = 0;                       // on foot, the shuttle was out of reach: the action overlay says so
    Mission::Site ResolveBankSite(Mission::Site site) const;
    MissionPad ResolveMissionPad(const Mission::Site& site) const;
    Mission::Place MissionPlace(const MissionPad& pad) const;
    Mission::World MissionWorld() const;
    void StartMission(const TestView& row);
    bool TryStartTransport(const Mission::Definition& route);
    bool AtTransportPad(const Mission::Site& site) const;
    Story::Run mStory;
    const Mission::Definition* mStoryRoute=nullptr;
    std::wstring mStorySave;
    std::string mStorySaved;
    ShuttleEncounter mEncounter;
    double mStoryAt=0;
    bool mStoryPending=false;
    void BeginProgramme(const TestView& row);
    void AdvanceProgramme(double dt);
    void ProgrammeEntered(bool speak);
    std::string ProgrammeSnapshot() const;
    std::string ProgrammeObjective() const;
    void ProgrammeButton(size_t index);
    bool ProgrammeAutopilotAvailable() const;
    void AdvanceMission(double dt);
    bool RequestMissionStep(Mission::Step step);
    bool MissionKey(WPARAM key);
    bool MissionMayBoard();
    bool MissionMayTakeOff();
    bool MissionBoardingCalled() const { return !mMission.Active() || mMission.called; }
    bool ProgrammeQueue() const;
    bool MissionEnginesRunning() const { return mMission.phase == Mission::Phase::Departure && mMission.engines >= 0; }
    bool MissionLandable() const;
    Vec3d MissionPadDrift(Vec3d vertical) const;
    const wchar_t* MissionHint() const;
    void WriteMissionGlass(Ship::Constants& ship, const Vec3d& left, const Vec3d& back) const;
    double mMouseDx = 0.0;
    double mMouseDy = 0.0;
    UINT mMoveKeys[6] = {};     // physical W S A D Q E, whatever the keyboard layout

    LARGE_INTEGER mFrequency = {};
    LARGE_INTEGER mLastTime = {};
    float mTitleTimer = 0.0f;
    UINT mTitleFrames = 0;
    UINT mTitleGpuFrames = 0;
    struct RenderPaths {
        UINT terrain=0, shipMask=0, rings=0, hiZ=0, clouds=0, contactSync=0;
    } mRenderPaths;
};
