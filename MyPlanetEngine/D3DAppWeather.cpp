#include "D3DApp.h"
#include "GpuHelpers.h"
#include "PlanetYear.h"
#include "VisorRainLayout.h"
#include "CanopyWaterActivity.hlsli"
#include "FlightStreaks.hlsli"
#include <algorithm>
#include <cmath>

namespace {
    unsigned StormHash(unsigned x) {
        x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu;
        return x ^ (x >> 16);
    }

    constexpr UINT RainSlots = 8192, LeafSlots = 576, SnowSlots = 18432;

    double Frac(double x) { return x - std::floor(x); }
    double WindWave3(double px, double py, double pz) {
        constexpr double Tau = 6.283185307179586;
        const double ax = px * Tau, ay = py * Tau, az = pz * Tau;
        const double w0 = std::sin(ax + 0.55 * std::sin(az + 0.4) + 0.35 * std::cos(ay));
        const double w1 = std::sin(ax - az + 0.65 * std::cos(ax + ay * 0.5));
        return 0.62 * w0 + 0.38 * w1;
    }

    // 1:1 CPU mirror of WindGust.hlsli EvaluateWindField at the observer (facePos = 0) so audio surges with visual waves.
    double SpatialWindGustAtObserver(const Vec3d& q, const Vec3d& up, const Vec3d& wind, double t) {
        using FlightDynamics::Clamp;
        using FlightDynamics::Smooth;
        const double baseGust = 0.94 + 0.24 * std::sin(t * 0.78539816) + 0.14 * std::sin(t * 0.19634954);
        const double speed = Length(wind);
        if (speed <= 0.1) return baseGust;
        Vec3d dir = wind - up * Dot(up, wind);
        const double dLen = Length(dir);
        if (dLen > 1e-6) dir = dir * (1.0 / dLen);
        else return baseGust;
        const Vec3d crossDir = Normalize(Cross(up, dir));
        constexpr double T = 16.0, Pi = 3.141592653589793, Tau = 6.283185307179586;
        const double phiA = Frac(t / T), phiB = Frac(t / T + 0.5);
        const double wA = std::sin(Pi * phiA), wB = std::sin(Pi * phiB);
        const double vMacro = Clamp(speed * 1.45, 1.6, 13.5);
        auto waveAt = [&](double scale, double fwdMul, double crossMul, double ox, double oy, double oz) {
            const Vec3d a = q - dir * (vMacro * fwdMul * phiA * T) + crossDir * (crossMul * phiA * T);
            const Vec3d b = q - dir * (vMacro * fwdMul * phiB * T) + crossDir * (crossMul * phiB * T);
            return wA * WindWave3(Frac(a.x / scale) + ox, Frac(a.y / scale) + oy, Frac(a.z / scale) + oz)
                 + wB * WindWave3(Frac(b.x / scale) + ox, Frac(b.y / scale) + oy, Frac(b.z / scale) + oz);
        };
        const double macroWave = waveAt(32.0, 1.0, 0.0, 0.0, 0.0, 0.0);
        const double ripple = waveAt(16.0, 1.45, 1.8, 0.31, 0.17, 0.53);
        const double shortWave = waveAt(8.0, 1.75, -1.2, 0.73, 0.29, 0.11);
        const double qDrift = (Frac(q.x / 64.0) * 1.1 + Frac(q.y / 64.0) * 0.5 + Frac(q.z / 64.0) * 0.9) * Tau;
        const double slowA = 0.5 + 0.5 * std::sin(t * (Tau * 64.0 / 4096.0) + 0.2 + 0.35 * std::sin(qDrift));
        const double slowB = 0.5 + 0.5 * std::sin(t * (Tau * 107.0 / 4096.0) - 0.6 + 0.25 * std::cos(qDrift));
        const double rawLull = std::pow(Clamp(0.55 * slowA + 0.45 * slowB, 0.0, 1.0), 1.55);
        const double steady = 0.06 + (0.58 - 0.06) * Smooth(2.2, 6.8, speed);
        const double env = steady + (1.0 - steady) * rawLull;
        const double rawCrest = Clamp(0.48 + 0.36 * macroWave + 0.24 * ripple + 0.18 * shortWave, 0.0, 1.0);
        const double sharpCrest = std::pow(rawCrest, 1.45);
        const double factor = steady * 0.75 + (1.32 - steady * 0.75) * env * (0.35 + 0.65 * sharpCrest);
        return Clamp(baseGust * factor, 0.45, 1.55);
    }
}

void D3DApp::UpdateLocalWeather(double dt, bool airless, double clearance, const Vec3d& wind,
                                const Vec3d& faceX, const Vec3d& faceY, const Vec3d& faceZ) {
    using FlightDynamics::Smooth;
    auto face = [&](Vec3d v, double w) {
        return XMFLOAT4(float(Dot(v, faceX)), float(Dot(v, faceY)), float(Dot(v, faceZ)), float(w));
    };
    auto& frame = mWeatherVisuals;
    const double probeDist = Length(mCamPos - mWorldProbePos);
    const bool habitat = !airless && mWorldValid && probeDist < 250.0;
    // Macro cloud weather varies over kilometres, not 250 m: keep it valid across flight steps and filter smoothly
    // so flying forward never strobes the precipitation veil on/off and stopping never pops it in instantaneously.
    const bool weather = !airless && mWorldWeatherValid && mCloudsOn && SurfaceAltitude(mCamPos) < 8200 && probeDist < 6000.0;
    // A test row can request a local shower without changing the planet's weather map, clock or cloud lighting.
    // Fade back into the live field when leaving the test stop. Both sound and drawing read the filtered value.
    const float shower=mTestShower && !airless && mCloudsOn
        ? float(1.0-Smooth(180.0,250.0,Length(mCamPos-mTestShowerOrigin))) : 0.0f;
    const float rawRain = std::max(.85f*shower,weather ? mHabitat[2].x : 0.0f);
    const float rawSnow = weather ? mHabitat[5].w*(1-shower) : 0.0f;
    const float rawCloud = weather ? mHabitat[2].y : 0.0f;
    const float rawCloudExt = weather ? mHabitat[2].z : 0.0f;
    const float rawCloudSunT = weather ? std::max(0.0f, std::min(1.0f, mHabitat[4].w)) : 1.0f;
    const Vec3d camJump = mCamPos - mPrevCamPos;
    const bool snapWeather = mSettings.Automated() || !mWeatherFilterValid || !mHistoryValid || Length(camJump) > 4000.0;
    if (snapWeather) {
        mSmoothRain = rawRain;
        mSmoothSnow = rawSnow;
        mSmoothCloud = rawCloud;
        mSmoothCloudExt = rawCloudExt;
        mSmoothCloudSunT = rawCloudSunT;
        mWeatherFilterValid = weather || airless || !mCloudsOn || SurfaceAltitude(mCamPos) >= 8200;
    } else {
        const float alpha = 1.0f - std::exp(-float(dt) / 0.45f);
        mSmoothRain += (rawRain - mSmoothRain) * alpha;
        mSmoothSnow += (rawSnow - mSmoothSnow) * alpha;
        mSmoothCloud += (rawCloud - mSmoothCloud) * alpha;
        mSmoothCloudExt += (rawCloudExt - mSmoothCloudExt) * alpha;
        mSmoothCloudSunT += (rawCloudSunT - mSmoothCloudSunT) * alpha;
    }
    const double rain = mSmoothRain;
    const double snow = mSmoothSnow;
    const double cloud = mSmoothCloud;
    // Keep atmospheric precipitation intact for the view through doors and windows.
    // Only the local detector and the water on a particular surface are sheltered.
    mGlassWetness += (mSmoothRain-mGlassWetness) * (snapWeather ? 1.f :
        -std::expm1(-float(dt)/(mSmoothRain>mGlassWetness?1.6f:25.f)));
    const auto shelter=UpdateCityShelter(mGlassWetness);
    mCityShelter.x=shelter.x;
    mCityShelter.y+=(shelter.y-mCityShelter.y)*(snapWeather?1.f:-std::expm1(-float(dt)/.18f));
    const double charge = weather ? mHabitat[5].z : 0.0;
    const double clock = mSettings.Automated() && mCine.empty() ? double(mFrameNumber)/60.0 : mClock;
    const double phase = clock - 4096.0 * std::floor(clock / 4096.0);
    const double windClock = mSettings.Automated() ? mWeatherTime : mWindTime;
    const double windPhase = windClock - 4096.0 * std::floor(windClock / 4096.0);
    // Exact WindGust.hlsli spatial wave at observer so airborne/surface visuals and wind audio surge together.
    const Vec3d qDetail = mConstants
        ? Vec3d{ mConstants->detailOrigin.x, mConstants->detailOrigin.y, mConstants->detailOrigin.z }
        : Vec3d{};
    const double windGust = airless ? 1.0 : SpatialWindGustAtObserver(qDetail, Normalize(mCamPos), wind, windPhase);
    double airTempC = habitat ? double(mHabitat[1].z) : 15.0;
    if (!airless && !mClimateCpu.cells.empty()) {
        const Vec3d up = Normalize(mCamPos);
        const double dir[] = { up.x, up.y, up.z };
        float climate[Climate::Channels] = {};
        Climate::At(mClimateCpu, dir, climate);
        const double hemisphere = FlightDynamics::Clamp(up.y / 0.07, -1.0, 1.0);
        const bool seasonActive = mConstants && mConstants->planetSeason.z > 0.0f;
        const double seasonal = seasonActive ? double(climate[Climate::Amplitude]) * hemisphere * PlanetYear::NorthWave(mYearDay - 18.0) : 0.0;
        airTempC = double(climate[Climate::Temperature]) + seasonal - 6.5 * std::max(SurfaceAltitude(mCamPos), 0.0) * 0.001;
    }
    const double snowDryness = Smooth(0.5, -6.0, airTempC);
    const bool piloting = mView == View::Cockpit || mView == View::Bare || mView == View::Chase;
    const bool freeFlight = mView == View::Free && !mSettings.Automated();
    const bool cinePilot = !mCine.empty() && (mView == View::Cockpit || mView == View::Bare);
    const bool attached = mCine.empty() ? piloting : mCine[mCineIndex].cockpit;
    // The pilot carries velocity through a head turn and a coasting interval. A detached eye
    // follows its own path. A cut has no exposure interval, even at orbital speeds.
    const Vec3d motion = mCamPos - mPrevCamPos;
    const double maxStep = 500.0 + (cinePilot ? Length(mShipVelocity)*dt : 0.0);
    Vec3d velocity = dt > 0 && mHistoryValid && (freeFlight || Length(motion) < maxStep) ? motion*(1.0/dt) : Vec3d{};
    if (attached) velocity = mShipVelocity;
    const double speed = attached || freeFlight || cinePilot ? Length(velocity) : 0.0;
    const double streaks = 0.50*Smooth(2.5,26.0,speed) + 0.36*Smooth(25.0,160.0,speed) + 0.14*Smooth(160.0,620.0,speed);
    frame.observerMotion = face(velocity,clearance);
    frame.leafCeiling = habitat ? float(FlightDynamics::Clamp(mHabitat[5].y + 3.0, 4.0, 34.0)) : 4.0f;
    const double leaves = habitat && !mSettings.noPlants && mPlanetFoliage.Enabled()
        ? std::sqrt(FlightDynamics::Clamp(mHabitat[1].x, 0.0, 1.0)) * Smooth(0.8, 7.0, Length(wind))
          * (1.0 - Smooth(frame.leafCeiling, frame.leafCeiling + 12, clearance)) * (1.0 - mHabitat[0].w) : 0.0;
    const double wetSnow = snow * (1.0 - snowDryness) * 0.30;
    const bool worn=mView==View::Walk && mHelmetWorn;
    const float exposure=worn?1.f-mCityShelter.x:0.f;
    const double moisture = std::max({rain, cloud, wetSnow}) * exposure;
    // The change in gaze velocity accelerates the dome tangentially. Filter the mouse impulses,
    // bound cuts and hitch frames, and leave the water attached to the visor when the head stops.
    const Vec3d gaze=worn?Normalize(mCamForward):Vec3d{};
    Vec3d kick={};
    if(worn && mHistoryValid && dt>.0001 && dt<.15 && Dot(gaze,mLastGaze)>.75) {
        const Vec3d target=(gaze-mLastGaze)*(1./dt);
        const Vec3d change=(target-mGazeRate)*-std::expm1(-dt/.055);
        mGazeRate=mGazeRate+change;
        const double strength=std::min(double(VISOR_INNER_RADIUS)/dt,5.5/std::max(Length(change),1e-6));
        kick=change*(-strength);
    } else mGazeRate={};
    mLastGaze=gaze;
    const Vec3d lateral=Cross(mCamUp,gaze);
    const Vec3d right=Length(lateral)>1e-6?Normalize(lateral):Vec3d{};
    frame.wearer={float(Dot(kick,right)),float(Dot(kick,Cross(gaze,right))),exposure,mCityShelter.y};
    if (mView != View::Walk || airless) mVisorWater = 0;
    else mVisorWater += float((moisture - mVisorWater) * -std::expm1(-dt / (moisture > mVisorWater ? 0.65 : 9.0)));
    if (worn) {
        const double effort = mWalker.exertion;
        mVisorBreathPhase = std::fmod(mVisorBreathPhase + dt*(1.0+0.32*effort)/4.4,1.0);
        const double exhale = Smooth(-0.15,0.85,std::sin(2.0*XM_PI*mVisorBreathPhase));
        const double chill = !airless ? 1.0-Smooth(-8.0,22.0,airTempC) : 0.35;
        const double coldBreath = std::max(Smooth(0.16,0.90,effort), 0.14*snow*chill);
        const double demand = coldBreath*(0.20+0.80*exhale)*(0.73+0.27*chill);
        mVisorCondensation += float((demand-mVisorCondensation)*-std::expm1(-dt/(demand>mVisorCondensation?0.38:1.75)));
    } else mVisorCondensation*=float(std::exp(-dt/1.2));
    const double surfaceNear = std::exp(-std::max(clearance, 0.0) / 36.0);
    const double localWindSpeed = Length(wind) * (0.76 + 0.80 * FlightDynamics::Clamp(windGust - 0.5, 0.0, 1.0));
    const double dryFactor = habitat && mHabitat[1].w > 0.3f ? (1.0 - Smooth(0.04, 0.28, rain)) : 0.0;
    const double sandDustShare = habitat
        ? mHabitat[4].x + (mHabitat[3].x + 0.45 * mHabitat[3].z) * (1.0 - Smooth(0.28, 0.64, double(mHabitat[1].y))) * 0.85
        : 0.0;
    const double snowDriftShare = habitat ? std::max(double(mHabitat[4].y) * Smooth(2.0, -3.0, airTempC), snow * 0.65) : 0.0;
    const double surfaceDrift = habitat
        ? std::max(sandDustShare * dryFactor * Smooth(2.3, 6.8, localWindSpeed),
                   snowDriftShare * Smooth(2.4, 7.2, localWindSpeed)) * surfaceNear
        : 0.0;
    frame.visor = {worn ? 1.0f : 0.0f, mVisorCondensation, mVisorWater, float(cloud)};
    frame.airborne = {float(rain), float(leaves), float(streaks), float(phase)};
    frame.snowState = {float(snow), float(snowDryness), float(windGust), float(FlightDynamics::Clamp(surfaceDrift, 0.0, 1.0))};
    frame.cloudExtinction = mSmoothCloudExt;
    if (airless || !mCloudsOn || SurfaceAltitude(mCamPos) > 16000 || Length(motion) > 12000) mStorm = {};
    mStorm.thunder = false;
    frame.lightning = {};
    if (mStorm.age >= 0) mStorm.age += dt;
    if (charge > 0) mStorm.chargeNeeded -= charge * dt;
    if (mStorm.chargeNeeded <= 0 && !mStorm.echoPending) {
        const auto cell = [](double x) { return unsigned(int(std::floor(x / 8192.0))); };
        mStorm.seed = StormHash(cell(mCamPos.x) ^ StormHash(cell(mCamPos.y)) ^ StormHash(cell(mCamPos.z))
                               ^ (++mStorm.sequence * 0x9e3779b9u));
        const double azimuth = (mStorm.seed & 65535u) * (2.0 * XM_PI / 65536.0);
        const double range = 1350.0 + ((mStorm.seed >> 16) & 2047u);
        const Vec3d up = Normalize(mCamPos);
        Vec3d east = Cross(up, kNorth);
        if (Length(east) < 1.e-6) east = Cross(up, {1,0,0});
        east = Normalize(east);
        const Vec3d horizontal = east * std::sin(azimuth) + Cross(east, up) * std::cos(azimuth);
        const double altitude = std::max({2250.0, mGroundHeight + 780.0, SurfaceAltitude(mCamPos) + 360.0});
        mStorm.source = Normalize(mCamPos + horizontal * range) * (PlanetRadius + altitude);
        mStorm.age = 0; mStorm.echoPending = true;
        mStorm.chargeNeeded = 16.0 + ((mStorm.seed >> 27) & 31u) * 0.52;
    }
    if (mStorm.age < 0) return;
    const Vec3d strike = mStorm.source - mCamPos;
    const double range = Length(strike);
    if (mStorm.age < 0.85) {
        const double t = mStorm.age;
        const double afterglow = std::max(t - 0.115, 0.0);
        const double pulse = std::exp(-t/0.115) + 0.36 * (1-std::exp(-afterglow/0.025)) * std::exp(-afterglow/0.16);
        frame.lightning = face(strike, pulse * (1.0 - Smooth(3800, 8500, range)));
        frame.seed = mStorm.seed;
    }
    if (mStorm.echoPending && 343.0 * mStorm.age >= range) {
        mStorm.thunder = range < 12000;
        mStorm.echoPending = false;
    }
    if (mStorm.age > 36 || (!mStorm.echoPending && mStorm.age > 0.85)) {
        mStorm.age = -1; mStorm.echoPending = false;
    }
}

void D3DApp::CreateVisorRain(D3D12_CPU_DESCRIPTOR_HANDLE read, D3D12_CPU_DESCRIPTOR_HANDLE write) {
    const UINT stride = md3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
    const CD3DX12_HEAP_PROPERTIES heap(D3D12_HEAP_TYPE_DEFAULT);
    const DXGI_FORMAT formats[] = {DXGI_FORMAT_R32_UINT,DXGI_FORMAT_R32_FLOAT};
    constexpr auto uav = D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
    for (UINT i=0; i<2; ++i) {
        const auto desc = CD3DX12_RESOURCE_DESC::Tex2D(formats[i],VISOR_ATLAS_WIDTH,VISOR_ATLAS_HEIGHT,1,1,1,0,uav);
        Check(md3dDevice->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&desc,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,
            nullptr,IID_PPV_ARGS(&mVisorWaterMap[i])),"Visor water atlas allocation failed.");
        md3dDevice->CreateShaderResourceView(mVisorWaterMap[i].Get(),nullptr,CD3DX12_CPU_DESCRIPTOR_HANDLE(read,i,stride));
        md3dDevice->CreateUnorderedAccessView(mVisorWaterMap[i].Get(),nullptr,nullptr,CD3DX12_CPU_DESCRIPTOR_HANDLE(write,i,stride));
    }
    constexpr UINT count = VISOR_WATER_GROUPS*64;
    mVisorDrops = CreateBuffer(md3dDevice.Get(),count*32,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,uav);
    mVisorMerges = CreateBuffer(md3dDevice.Get(),(count+1)*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,uav);
    CD3DX12_DESCRIPTOR_RANGE maps(D3D12_DESCRIPTOR_RANGE_TYPE_UAV,2,2);
    CD3DX12_ROOT_PARAMETER params[6];
    params[0].InitAsConstantBufferView(0);
    params[1].InitAsConstants(sizeof(WeatherVisualFrame)/4,1);
    params[2].InitAsConstants(4,2);
    params[3].InitAsUnorderedAccessView(1);
    params[4].InitAsDescriptorTable(1,&maps);
    params[5].InitAsUnorderedAccessView(4);
    mVisorRainRoot = CreateRootSignature(md3dDevice.Get(),CD3DX12_ROOT_SIGNATURE_DESC(_countof(params),params));
    const wchar_t* names[] = {L"VisorRainMove.cso",L"VisorRainClear.cso",L"VisorRainSplat.cso"};
    D3D12_COMPUTE_PIPELINE_STATE_DESC pipeline = {};
    pipeline.pRootSignature = mVisorRainRoot.Get();
    for (UINT i=0; i<_countof(names); ++i) {
        const auto shader = LoadShader(names[i]);
        pipeline.CS = CD3DX12_SHADER_BYTECODE(shader.Get());
        Check(md3dDevice->CreateComputePipelineState(&pipeline,IID_PPV_ARGS(&mVisorRainPSO[i])),"Visor rain pipeline failed.");
    }
}

void D3DApp::UpdateVisorRain(float dt, D3D12_GPU_DESCRIPTOR_HANDLE maps) {
    D3D12_RESOURCE_BARRIER states[2];
    for (UINT i=0; i<2; ++i) states[i] = CD3DX12_RESOURCE_BARRIER::Transition(mVisorWaterMap[i].Get(),
        D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    mCommandList->ResourceBarrier(2,states);
    mCommandList->SetComputeRootSignature(mVisorRainRoot.Get());
    mCommandList->SetComputeRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRoot32BitConstants(1,sizeof(WeatherVisualFrame)/4,&mWeatherVisuals,0);
    mCommandList->SetComputeRootUnorderedAccessView(3,mVisorDrops->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(4,maps);
    mCommandList->SetComputeRootUnorderedAccessView(5,mVisorMerges->GetGPUVirtualAddress());
    const auto finished = CD3DX12_RESOURCE_BARRIER::UAV(nullptr);
    const UINT steps = std::min(4u,std::max(1u,UINT(std::ceil(dt*45.0f))));
    struct Step { float seconds; UINT frameKey, reset; float retention; };
    const float h = dt/steps;
    const float wet = std::max(mWeatherVisuals.airborne.x,mWeatherVisuals.visor.w)*mWeatherVisuals.wearer.z;
    for (UINT i=0; i<steps; ++i) {
        const Step step = {h,mFrameNumber*4+i,UINT(mVisorRainReset),CanopyFilmRetention(h,0,wet,0)};
        mCommandList->SetComputeRoot32BitConstants(2,4,&step,0);
        for (UINT pass=0; pass<3; ++pass) {
            mCommandList->SetPipelineState(mVisorRainPSO[pass].Get());
            if (pass==1) mCommandList->Dispatch((VISOR_ATLAS_WIDTH+7)/8,(VISOR_ATLAS_HEIGHT+7)/8,1);
            else mCommandList->Dispatch(VISOR_WATER_GROUPS,1,1);
            mCommandList->ResourceBarrier(1,&finished);
        }
        mVisorRainReset = false;
    }
    for (auto& barrier : states) std::swap(barrier.Transition.StateBefore,barrier.Transition.StateAfter);
    mCommandList->ResourceBarrier(2,states);
}

void D3DApp::CreateWeatherPipelines(const D3D12_GRAPHICS_PIPELINE_STATE_DESC& fullscreen) {
    auto desc = fullscreen;
    const auto flash = LoadShader(L"WeatherFlash.cso");
    desc.PS = CD3DX12_SHADER_BYTECODE(flash.Get());
    desc.NumRenderTargets = 1; desc.RTVFormats[0] = Ship::OverlayFormat; desc.RTVFormats[1] = DXGI_FORMAT_UNKNOWN;
    desc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
    auto& blend = desc.BlendState.RenderTarget[0];
    blend.BlendEnable = TRUE;
    blend.SrcBlend = D3D12_BLEND_ONE; blend.DestBlend = D3D12_BLEND_SRC_ALPHA;
    blend.SrcBlendAlpha = D3D12_BLEND_ZERO; blend.DestBlendAlpha = D3D12_BLEND_SRC_ALPHA;
    Check(md3dDevice->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mWeatherFlashPSO)), "Cloud flash pipeline failed.");
    const auto vs = LoadShader(L"WeatherParticleVertex.cso"), ps = LoadShader(L"WeatherParticlePixel.cso");
    desc.VS = CD3DX12_SHADER_BYTECODE(vs.Get()); desc.PS = CD3DX12_SHADER_BYTECODE(ps.Get());
    desc.DepthStencilState = CD3DX12_DEPTH_STENCIL_DESC(D3D12_DEFAULT);
    desc.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_GREATER;
    desc.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ZERO;
    desc.DSVFormat = DXGI_FORMAT_D32_FLOAT;
    Check(md3dDevice->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&mWeatherParticlePSO)), "Airborne weather pipeline failed.");
}

void D3DApp::DrawLocalWeather(D3D12_CPU_DESCRIPTOR_HANDLE depth, const Ship::Tables& tables) {
    const auto& f = mWeatherVisuals;
    if (mDiagnosticView != 0 || (std::max({f.airborne.x, f.airborne.y, f.airborne.z, f.lightning.w, f.snowState.x}) <= 0.001f)) return;
    const auto target = mShip.OverlayTarget();
    mCommandList->SetGraphicsRootSignature(mResolveRootSignature.Get());
    mCommandList->SetGraphicsRootConstantBufferView(0, mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetGraphicsRootDescriptorTable(1, tables.composite);
    mCommandList->SetGraphicsRootDescriptorTable(3, tables.luts);
    mCommandList->SetGraphicsRoot32BitConstants(8, sizeof(f)/sizeof(float), &f, 0);
    mCommandList->SetGraphicsRootShaderResourceView(15,mCity.Ready()?mCity.RoofAddress():mConstantBuffer->GetGPUVirtualAddress());
    if (f.airborne.x > 0.015f || f.snowState.x > 0.015f || f.lightning.w > 0.001f) {
        mCommandList->OMSetRenderTargets(1, &target, FALSE, nullptr);
        mCommandList->SetPipelineState(mWeatherFlashPSO.Get());
        mCommandList->DrawInstanced(3, 1, 0, 0);
    }
    mCommandList->OMSetRenderTargets(1, &target, FALSE, &depth);
    mCommandList->SetPipelineState(mWeatherParticlePSO.Get());
    const auto& v = f.observerMotion;
    const UINT layers = v.x*v.x+v.y*v.y+v.z*v.z > FLIGHT_LAYER_SPEED*FLIGHT_LAYER_SPEED ? 2u : 1u;
    const UINT counts[] = {UINT(std::ceil(RainSlots*f.airborne.x)), UINT(std::ceil(LeafSlots*f.airborne.y)),
                           f.airborne.z > 0.001f ? layers*FLIGHT_GRID_COUNT : 0u, f.lightning.w > 0.001f ? 72u : 0u,
                           UINT(std::ceil(SnowSlots*f.snowState.x))};
    for (UINT kind=0; kind<5; ++kind) if (counts[kind]) {
        mCommandList->SetGraphicsRoot32BitConstant(8, kind, offsetof(WeatherVisualFrame, kind)/sizeof(float));
        mCommandList->DrawInstanced(6, counts[kind], 0, 0);
    }
}
