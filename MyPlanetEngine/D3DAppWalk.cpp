// Walking and the environmental listener. No terrain modification and no per-frame GPU wait.
#include "D3DApp.h"
#include "GpuHelpers.h"
#include "Ocean.h"
#include "SeatMotion.h"
#include "V9Seats.h"
#include "RoverMeshLayout.h"
#include "TerrainFoldSettings.h"
#include <algorithm>
#include <cstring>
#include <fstream>
#include <iomanip>

namespace {
    float Smooth(float a,float b,float value) {
        const float t=std::min(std::max((value-a)/(b-a),0.0f),1.0f); return t*t*(3-2*t);
    }
}

void D3DApp::InitializeWalkGround() {
    if (mWalkGroundPSO) return;
    D3D12_COMPUTE_PIPELINE_STATE_DESC desc={};
    desc.pRootSignature=mComputeRootSignature.Get();
#if TERRAIN_FOLD_REVIEW
    constexpr UINT pointBytes=(3*4*sizeof(double)+sizeof(CityGradeConstants)+255)&~255u;
    constexpr UINT bytes=WalkTerrain::Count*WalkTerrain::Tiles*WalkTerrain::Tiles*sizeof(WalkTerrain::Column);
    const auto sampling=LoadShader(L"WalkGroundSource.cso");
    desc.CS=CD3DX12_SHADER_BYTECODE(sampling.Get());
    Check(md3dDevice->CreateComputePipelineState(&desc,IID_PPV_ARGS(&mWalkSourcePSO)),"Walking source PSO failed.");
    static_assert(.125*(WalkTerrain::SourceSide-1)/2>=WalkTerrain::Cell*(WalkTerrain::Side/2)+TERRAIN_FOLD_REACH+Walker::Radius,
        "Walking source grid must cover every cell, the physical displacement and the body radius.");
    mWalkSource=CreateBuffer(md3dDevice.Get(),WalkTerrain::SourceSide*WalkTerrain::SourceSide*5*sizeof(float),
        D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    CD3DX12_ROOT_PARAMETER roots[3];
    roots[0].InitAsConstantBufferView(0); roots[1].InitAsUnorderedAccessView(0); roots[2].InitAsShaderResourceView(0);
    mWalkColumnRoot=CreateRootSignature(md3dDevice.Get(),CD3DX12_ROOT_SIGNATURE_DESC(3,roots));
    desc.pRootSignature=mWalkColumnRoot.Get();
#else
    constexpr UINT pointBytes=256;
    constexpr UINT bytes=WalkTerrain::Count*sizeof(float);
#endif
    const auto shader=LoadShader(L"WalkGround.cso");
    desc.CS=CD3DX12_SHADER_BYTECODE(shader.Get());
    Check(md3dDevice->CreateComputePipelineState(&desc,IID_PPV_ARGS(&mWalkGroundPSO)),"Walking ground PSO failed.");
    mWalkPoints=CreateBuffer(md3dDevice.Get(),pointBytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    mWalkGround=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mWalkReadback=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    desc.pRootSignature=mComputeRootSignature.Get();
    const auto pickup=LoadShader(L"V9PickupGround.cso");
    desc.CS=CD3DX12_SHADER_BYTECODE(pickup.Get());
    Check(md3dDevice->CreateComputePipelineState(&desc,IID_PPV_ARGS(&mPickupPSO)),"V9 pickup survey PSO failed.");
    constexpr UINT pickupBytes=V9Pickup::Count*sizeof(V9Pickup::Sample);
    mPickupGround=CreateBuffer(md3dDevice.Get(),pickupBytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
        D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    mPickupReadback=CreateBuffer(md3dDevice.Get(),pickupBytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
}

void D3DApp::InitializeWorld(D3D12_GPU_DESCRIPTOR_HANDLE tectonics,D3D12_GPU_DESCRIPTOR_HANDLE planet,
    D3D12_GPU_DESCRIPTOR_HANDLE clouds,D3D12_GPU_DESCRIPTOR_HANDLE materials,UINT gardenOffset) {
    // The same world probe supplies observer lighting in hidden captures.
    mWorldTectonics=tectonics; mWorldPlanet=planet; mWorldClouds=clouds; mWorldMaterials=materials;
    const CD3DX12_DESCRIPTOR_RANGE tectonicRanges[2]={CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,6,18),
        CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,60)}; // and the erosion's built courses (Erosion.hlsli)
    CD3DX12_DESCRIPTOR_RANGE planetRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,29),
        cloudRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,4,24);
    const CD3DX12_DESCRIPTOR_RANGE materialRanges[] = {
        CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,2,5),
        CD3DX12_DESCRIPTOR_RANGE(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,97,0,gardenOffset) };
    CD3DX12_ROOT_PARAMETER params[7];
    params[0].InitAsConstantBufferView(0); params[1].InitAsConstantBufferView(1); params[2].InitAsUnorderedAccessView(0);
    params[3].InitAsDescriptorTable(2,tectonicRanges); params[4].InitAsDescriptorTable(1,&planetRange);
    params[5].InitAsDescriptorTable(1,&cloudRange); params[6].InitAsDescriptorTable(2,materialRanges);
    const CD3DX12_STATIC_SAMPLER_DESC samplers[] = {
        CD3DX12_STATIC_SAMPLER_DESC(0,D3D12_FILTER_MIN_MAG_MIP_LINEAR,D3D12_TEXTURE_ADDRESS_MODE_CLAMP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP),
        CD3DX12_STATIC_SAMPLER_DESC(1,D3D12_FILTER_ANISOTROPIC), CD3DX12_STATIC_SAMPLER_DESC(2,D3D12_FILTER_MIN_MAG_MIP_LINEAR),
        CD3DX12_STATIC_SAMPLER_DESC(3,D3D12_FILTER_MIN_MAG_MIP_LINEAR,D3D12_TEXTURE_ADDRESS_MODE_WRAP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP),
        CD3DX12_STATIC_SAMPLER_DESC(4,D3D12_FILTER_MIN_MAG_MIP_LINEAR,D3D12_TEXTURE_ADDRESS_MODE_CLAMP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP,D3D12_TEXTURE_ADDRESS_MODE_CLAMP) };
    mWorldSoundRoot=CreateRootSignature(md3dDevice.Get(),CD3DX12_ROOT_SIGNATURE_DESC(7,params,5,samplers));
    const auto shader=LoadShader(L"WorldSound.cso");
    D3D12_COMPUTE_PIPELINE_STATE_DESC desc={};
    desc.pRootSignature=mWorldSoundRoot.Get(); desc.CS=CD3DX12_SHADER_BYTECODE(shader.Get());
    Check(md3dDevice->CreateComputePipelineState(&desc,IID_PPV_ARGS(&mWorldSoundPSO)),"World sound PSO failed.");
    mWorldSound=CreateBuffer(md3dDevice.Get(),sizeof(mHabitat),D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    for (UINT s = 0; s < InFlightCount; ++s)
        mWorldReadbacks[s]=CreateBuffer(md3dDevice.Get(),sizeof(mHabitat),D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    mWorldReadback = mWorldReadbacks[mFrameSlot];
}

void D3DApp::QueueWalkGround() {
    if(Driving())return;
    const Vec3d up=SurfaceUp(mWalkFoot);
    const Vec3d centre=SurfaceCentre(mWalkFoot);
    const double radius=SurfaceRadius(mWalkFoot);
    const Vec3d newCentre=centre+up*radius;
#if TERRAIN_FOLD_REVIEW
    const double anchor=mView==View::Walk ? mWalker.elevation+.5*(Walker::Radius+mWalker.eye) : Length(mCamPos-centre)-radius;
    // Reuse an air interval while the capsule remains inside this measured square and near its certified height.
    if (mView==View::Walk && mWalkPatchValid && !NearMoon(mWalkFoot) && Length(newCentre-mWalkPatchCentre)<.45
        && std::abs(anchor-mWalkPatchAnchor)<.35) return;
    mWalkPatchAnchor=anchor;
#else
    // Reuse the 4 m x 4 m (9x9 @ 0.5 m) walking patch while the walker stays inside its central 0.9 m square.
    if (mView==View::Walk && mWalkPatchValid && !NearMoon(mWalkFoot) && Length(newCentre-mWalkPatchCentre)<.45) return;
#endif
    mWalkPatchCentre=newCentre;
    Vec3d east=Cross(kNorth,up);
    mWalkPatchX=Normalize(Length(east)>1e-6?east:Cross(Vec3d{1,0,0},up));
    mWalkPatchY=Cross(up,mWalkPatchX);
    BindCabinFloor(centre,radius);
    if(NearMoon(mWalkFoot)) {
        mWalkTerrain.ceilings.fill(WalkTerrain::OpenSky);
        mWalkTerrain.inflated.fill(false);
        mWalkTerrain.support={};
        const auto surface=Airless::MoonSurface(unsigned(MoonAt(mWalkFoot)));
        for(int y=0;y<WalkTerrain::Side;++y)for(int x=0;x<WalkTerrain::Side;++x) {
            const Vec3d p=mWalkPatchCentre-centre+mWalkPatchX*((x-WalkTerrain::Side/2)*WalkTerrain::Cell)
                +mWalkPatchY*((y-WalkTerrain::Side/2)*WalkTerrain::Cell);
            mWalkTerrain.heights[y*WalkTerrain::Side+x]=float(surface.Height({p.x,p.y,p.z}));
        }
        mWalkPatchValid=true;mWalkProbePending=false;
        if(mMoonCity.Ready() && MoonAt(mWalkFoot)==int(MoonCityBody))ApplyCityWalking();
        return;
    }
    const Vec3d axes[]={mWalkPatchCentre,mWalkPatchX,mWalkPatchY};
    InitializeWalkGround();
    double* points=nullptr; CD3DX12_RANGE noRead(0,0);
    Check(mWalkPoints->Map(0,&noRead,reinterpret_cast<void**>(&points)),"Walking points map failed.");
    for (int i=0;i<3;++i) { points[4*i]=axes[i].x; points[4*i+1]=axes[i].y; points[4*i+2]=axes[i].z; points[4*i+3]=0; }
#if TERRAIN_FOLD_REVIEW
    points[3]=anchor; points[7]=Walker::Radius;
    std::memcpy(points+12,&mCityGrade,mCityGrade.north.w>.5f ? sizeof(mCityGrade) : offsetof(CityGradeConstants,pads));
#endif
    mWalkPoints->Unmap(0,nullptr);
    ID3D12DescriptorHeap* heaps[]={mSrvHeap.Get()}; mCommandList->SetDescriptorHeaps(1,heaps);
    mCommandList->SetComputeRootSignature(mComputeRootSignature.Get());
    mCommandList->SetComputeRootConstantBufferView(0,mWalkPoints->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(2,mWorldTectonics);
    // The wider aircraft support grid is only needed for a field pickup.
#if TERRAIN_FOLD_REVIEW
    auto sourceWrite=CD3DX12_RESOURCE_BARRIER::Transition(mWalkSource.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,
        D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    mCommandList->ResourceBarrier(1,&sourceWrite);
    mCommandList->SetPipelineState(mWalkSourcePSO.Get());
    mCommandList->SetComputeRootUnorderedAccessView(1,mWalkSource->GetGPUVirtualAddress());
    mCommandList->Dispatch((WalkTerrain::SourceSide*WalkTerrain::SourceSide+7)/8,1,1);
    auto sourceRead=CD3DX12_RESOURCE_BARRIER::Transition(mWalkSource.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
        D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    mCommandList->ResourceBarrier(1,&sourceRead);
    mCommandList->SetComputeRootSignature(mWalkColumnRoot.Get());
    mCommandList->SetPipelineState(mWalkGroundPSO.Get());
    mCommandList->SetComputeRootConstantBufferView(0,mWalkPoints->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(1,mWalkGround->GetGPUVirtualAddress());
    mCommandList->SetComputeRootShaderResourceView(2,mWalkSource->GetGPUVirtualAddress());
    mCommandList->Dispatch(WalkTerrain::Tiles,WalkTerrain::Tiles,1);
#else
    mCommandList->SetPipelineState(mWalkGroundPSO.Get());
    mCommandList->SetComputeRootUnorderedAccessView(1,mWalkGround->GetGPUVirtualAddress());
    mCommandList->Dispatch((WalkTerrain::Count+63)/64,1,1);
#endif
    auto barrier=CD3DX12_RESOURCE_BARRIER::Transition(mWalkGround.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    mCommandList->ResourceBarrier(1,&barrier);
    mCommandList->CopyResource(mWalkReadback.Get(),mWalkGround.Get());
    barrier=CD3DX12_RESOURCE_BARRIER::Transition(mWalkGround.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    mCommandList->ResourceBarrier(1,&barrier); mWalkProbePending=true;
}

// The terrain is static. Sample the larger landing footprint only on request
// using the walker's last validated tangent frame. The RPC runs between frames.
bool D3DApp::SurveyPickupGround(){
    if(!mWalkPatchValid || !mWalkPoints || !mPickupPSO)return false;
    if(mPickupSurvey.samples.size()==V9Pickup::Count && Length(mPickupSurvey.centre-mWalkPatchCentre)<1.)return true;
    ComPtr<ID3D12CommandAllocator> allocator;
    ComPtr<ID3D12GraphicsCommandList> list;
    Check(md3dDevice->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&allocator)),"Pickup allocator");
    Check(md3dDevice->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocator.Get(),mPickupPSO.Get(),
        IID_PPV_ARGS(&list)),"Pickup list");
    ID3D12DescriptorHeap* heaps[]={mSrvHeap.Get()};
    list->SetDescriptorHeaps(1,heaps);
    list->SetComputeRootSignature(mComputeRootSignature.Get());
    list->SetComputeRootConstantBufferView(0,mWalkPoints->GetGPUVirtualAddress());
    list->SetComputeRootDescriptorTable(2,mWorldTectonics);
    list->SetComputeRootUnorderedAccessView(1,mPickupGround->GetGPUVirtualAddress());
    list->Dispatch((V9Pickup::Count+63)/64,1,1);
    D3D12_RESOURCE_BARRIER copy=CD3DX12_RESOURCE_BARRIER::Transition(mPickupGround.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
        D3D12_RESOURCE_STATE_COPY_SOURCE);
    list->ResourceBarrier(1,&copy);
    list->CopyResource(mPickupReadback.Get(),mPickupGround.Get());
    std::swap(copy.Transition.StateBefore,copy.Transition.StateAfter);
    list->ResourceBarrier(1,&copy);
    Check(list->Close(),"Pickup command close");
    ID3D12CommandList* lists[]={list.Get()};
    mCommandQueue->ExecuteCommandLists(1,lists);
    WaitForPreviousFrame();
    V9Pickup::Sample* samples=nullptr;
    CD3DX12_RANGE read(0,V9Pickup::Count*sizeof(*samples)),noWrite(0,0);
    Check(mPickupReadback->Map(0,&read,reinterpret_cast<void**>(&samples)),"V9 pickup survey read failed.");
    mPickupSurvey.centre=mWalkPatchCentre;
    mPickupSurvey.east=mWalkPatchX;
    mPickupSurvey.north=mWalkPatchY;
    mPickupSurvey.samples.assign(samples,samples+V9Pickup::Count);
    mPickupReadback->Unmap(0,&noWrite);
    return true;
}

void D3DApp::ReadWalkGround() {
    if (!mWalkProbePending) return;
    mWalkProbePending=false; mWalkPatchValid=true;
    CD3DX12_RANGE noWrite(0,0);
    // This readback covers the walking capsule alone.
#if TERRAIN_FOLD_REVIEW
    constexpr UINT tiles=WalkTerrain::Tiles*WalkTerrain::Tiles;
    WalkTerrain::Column* parts=nullptr;
    CD3DX12_RANGE read(0,tiles*WalkTerrain::Count*sizeof(*parts));
    Check(mWalkReadback->Map(0,&read,reinterpret_cast<void**>(&parts)),"Walking column read failed.");
    std::array<WalkTerrain::Column,WalkTerrain::Count> combined;
    for (UINT t=0;t<tiles;++t) for (int i=0;i<WalkTerrain::Count;++i)
        combined[i].Merge(parts[t*WalkTerrain::Count+i]);
    const auto& centre=combined[WalkTerrain::Count/2];
    const bool exterior=mView!=View::Walk && centre.folded && !centre.Accessible();
    for (int i=0;i<WalkTerrain::Count;++i) {
        if (!(combined[i].radial>-WalkTerrain::OpenSky) || !std::isfinite(combined[i].radial)) mWalkPatchValid=false;
        mWalkTerrain.Resolve(i,combined[i],Walker::Radius,exterior);
    }
#else
    float* heights=nullptr; CD3DX12_RANGE read(0,WalkTerrain::Count*sizeof(float));
    Check(mWalkReadback->Map(0,&read,reinterpret_cast<void**>(&heights)),"Walking ground read failed.");
    std::memcpy(mWalkTerrain.heights.data(),heights,read.End);
#endif
    mWalkReadback->Unmap(0,&noWrite);
    for (float h:mWalkTerrain.heights) if (!std::isfinite(h)) { mWalkPatchValid=false; break; }
    ApplyCityWalking();
#if TERRAIN_FOLD_REVIEW
    if (mView==View::Walk) {
        double floor=0,sx=0,sy=0,ceiling=WalkTerrain::OpenSky;
        const bool valid=mWalkPatchValid && mWalkTerrain.Sample(0,0,floor,sx,sy,ceiling);
        if (valid && (!centre.folded || mWalker.Fits(floor,ceiling))) {
            mWalkSafeFoot=mWalkFoot; mWalkSafeEye=mWalker.eye; mWalkSafeGrounded=mWalker.grounded;
        } else {
            // A stricter sample at the new centre can invalidate the old interpolation.
            // Restore a nearby certified pose, including while airborne. Teleports cannot reuse a distant witness.
            if (Length(mWalkSafeFoot-mWalkFoot)<WalkTerrain::Side*WalkTerrain::Cell) {
                mWalkFoot=mWalkSafeFoot;
                mWalker.elevation=Length(mWalkFoot-SurfaceCentre(mWalkFoot))-SurfaceRadius(mWalkFoot);
                mWalker.eye=mWalkSafeEye; mWalker.grounded=mWalkSafeGrounded;
            }
            mWalkVelocity={}; mWalker.vx=mWalker.vy=mWalker.vertical=0;
            // Query the restored pose again before the next movement.
            mWalkPatchValid=false;
        }
    }
#endif
}

// Optional field readback on the initialized game planet. The normal flight and walking queues
// provide the measurements, including the two actual vertical flight sweeps.
bool D3DApp::ExportContactColumns() {
    wchar_t file[MAX_PATH]={};
    if (!GetEnvironmentVariableW(L"MYPLANETENGINE_CONTACT_PROBE",file,MAX_PATH)) return false;
    if (!mFlightPoints[0]) throw std::runtime_error("Contact probes require live gameplay initialization.");
    std::ifstream request(file);
    std::ofstream walking((std::wstring(file)+L".walk.csv").c_str());
    std::ofstream flight((std::wstring(file)+L".flight.csv").c_str());
    if (!request || !walking || !flight) throw std::runtime_error("Cannot open contact request or its result files.");
    walking<<std::setprecision(12)<<"site,anchor,x,y,latitude,longitude,foot_floor,head_ceiling,radial,folded,air,standing,crouching,head_below_fits,head_above_fits,jump_peak_head\n";
    flight<<std::setprecision(12)<<"site,latitude,longitude,anchor,raw_floor,raw_ceiling,exterior,winding,overlap,initial,up_target,up_accepted,down_target,down_accepted\n";
    constexpr double degrees=3.14159265358979323846/180.;
    auto begin=[&] {
        Check(mCommandAllocator->Reset(),"Contact sample allocator reset failed.");
        Check(mCommandList->Reset(mCommandAllocator.Get(),nullptr),"Contact sample command reset failed.");
    };
    auto finish=[&] {
        Check(mCommandList->Close(),"Contact sample close failed.");
        ID3D12CommandList* lists[]={mCommandList.Get()};
        mCommandQueue->ExecuteCommandLists(1,lists); WaitForPreviousFrame();
    };
    mView=View::Free;
    auto fly=[&](const std::string& name,Vec3d up,double anchor) {
        mCamPos=up*(PlanetRadius+anchor);
        ResetFlightContact(); mFlightSafeRadius[0]=mFlightSafeRadius[1]=0;
        PrepareFlightContact(FlightPoseNow());
        begin(); QueueFlightContact(); finish();
        if (!mFlightPending || !mFlightActive[0]) throw std::runtime_error("The live free camera did not queue its contact.");
        XMFLOAT4* values=nullptr; CD3DX12_RANGE read(0,mFlightProbes[0].Groups()*sizeof(XMFLOAT4)),none(0,0);
        Check(mFlightReadback[0]->Map(0,&read,reinterpret_cast<void**>(&values)),"Contact sample read failed.");
        FlightContact::ColumnReduction col;
        for (unsigned g=0;g<mFlightProbes[0].Groups();++g)
            if (!col.Add(values[g].x,values[g].y,values[g].z,values[g].w)) throw std::runtime_error("Invalid flight column.");
        mFlightReadback[0]->Unmap(0,&none);
        ReadFlightContact();
        const double initial=SurfaceAltitude(mCamPos);
        FlightContact::AirInterval interval;
        if (!col.Interval(false,interval)) throw std::runtime_error("Flight column lacks an exterior.");
        const double upper=interval.ceiling<1e18 ? anchor+interval.ceiling+.30 : initial+.5;
        const double lower=anchor+interval.floor-.30;
        auto sweep=[&](double target) {
            const auto before=FlightPoseNow();
            mCamPos=up*(PlanetRadius+target); PrepareFlightContact(before);
            begin(); QueueFlightContact(); finish(); ReadFlightContact();
            return SurfaceAltitude(mCamPos);
        };
        const double high=sweep(upper),low=sweep(lower);
        flight<<name<<','<<asin(up.y)/degrees<<','<<atan2(up.z,up.x)/degrees<<','<<anchor<<','
              <<anchor+col.floor<<','<<anchor+col.ceiling<<','<<anchor+col.exterior<<','<<col.winding<<','<<col.overlap<<','
              <<initial<<','<<upper<<','<<high<<','<<lower<<','<<low<<'\n';
    };
    std::string name; double lat,lon,anchor;
    while (request>>name>>lat>>lon>>anchor) {
        if (!std::isfinite(lat+lon+anchor) || std::abs(lat)>90 || std::abs(lon)>180)
            throw std::runtime_error("Invalid contact probe coordinate.");
        const double a=lat*degrees,b=lon*degrees;
        const Vec3d up={cos(a)*cos(b),sin(a),cos(a)*sin(b)};
        mCamPos=mWalkFoot=up*(PlanetRadius+anchor); mWalkPatchValid=false;
        begin(); QueueWalkGround(); finish(); ReadWalkGround();
        WalkTerrain measured=mWalkTerrain;
        std::array<WalkTerrain::Column,WalkTerrain::Count> raw{};
#if TERRAIN_FOLD_REVIEW
        WalkTerrain::Column* values=nullptr;
        constexpr unsigned tiles=WalkTerrain::Tiles*WalkTerrain::Tiles;
        CD3DX12_RANGE read(0,tiles*WalkTerrain::Count*sizeof(*values)),none(0,0);
        Check(mWalkReadback->Map(0,&read,reinterpret_cast<void**>(&values)),"Walking sample read failed.");
        for (unsigned t=0;t<tiles;++t) for (int i=0;i<WalkTerrain::Count;++i) raw[i].Merge(values[t*WalkTerrain::Count+i]);
        mWalkReadback->Unmap(0,&none);
        for (int i=0;i<WalkTerrain::Count;++i) measured.Resolve(i,raw[i],Walker::Radius,false);
#else
        for (int i=0;i<WalkTerrain::Count;++i) raw[i].radial=measured.heights[i];
#endif
        double closest=1e20; Vec3d nearColumn=up;
        for (int i=0;i<WalkTerrain::Count;++i) {
            const double x=(i%WalkTerrain::Side-WalkTerrain::Side/2)*WalkTerrain::Cell;
            const double y=(i/WalkTerrain::Side-WalkTerrain::Side/2)*WalkTerrain::Cell;
            const Vec3d direction=Normalize(mWalkPatchCentre+mWalkPatchX*x+mWalkPatchY*y);
            const double lo=measured.heights[i],hi=measured.ceilings[i];
            const bool air=lo<hi,roof=hi<1e18 && air,stand=air && hi-lo>=Walker::Eye,crouch=air && hi-lo>=Walker::CrouchEye;
            bool below=false,above=false; double peak=-WalkTerrain::OpenSky;
            if (roof && crouch) {
                Walker w; w.x=x; w.y=y; w.grounded=false; w.eye=stand?Walker::Eye:Walker::CrouchEye;
                w.elevation=hi-w.eye+.08; above=w.Fits(lo,hi);
                w.elevation=hi-w.eye-.08; below=w.Fits(lo,hi); w.vertical=2.0;
                // Actual controller, with its bilinear patch and half-metre boundaries.
                if (x<2 && y<2 && below) for (int n=0;n<20;++n) {
                    w.Advance(1./120,{0,0,false,!stand,false},measured); peak=std::max(peak,w.elevation+w.eye);
                }
            }
            if (roof && x*x+y*y<closest) { closest=x*x+y*y; nearColumn=direction; }
            walking<<name<<','<<anchor<<','<<x<<','<<y<<','<<asin(direction.y)/degrees<<','<<atan2(direction.z,direction.x)/degrees
                   <<','<<lo<<','<<hi<<','<<raw[i].radial<<','<<measured.inflated[i]<<','<<air<<','<<stand<<','<<crouch
                   <<','<<below<<','<<above<<','<<peak<<'\n';
        }
        fly(name,up,anchor);
        if (closest>0 && closest<1e18) fly(name+"_near",nearColumn,anchor);
    }
    if (!request.eof()) throw std::runtime_error("Expected contact rows: name latitude longitude centre_altitude_m.");
    return true;
}

void D3DApp::ToggleWalking(bool immediate) {
    if(Driving()){ToggleRover();return;}
    if(V9RecallActive() && mView==View::Walk){
        NotifyComputer(L"V9 en man\u0153uvre. Attendez l'ouverture de la passerelle.");
        return;
    }
    if (!mWorldSoundPSO) return;
    if (mTransfer.active && !immediate) {
        mTransfer.toPilot=!mTransfer.toPilot;
        return;
    }
    if (mView==View::Walk) {
        if (immediate && CabinFlight()) {
            SetView(View::Cockpit,true);
            UpdateShipCamera(0);
            return;
        }
        if (!immediate && (mSeated || mSeatBlend>0 || (OnShuttle() && !mCabin.pilot))) return;
        if (!MissionMayBoard()) return;
        if (mCabin.pilot) {
            mWalkReturnView=View::Cockpit;
            if (!immediate && V9PilotAvailable() && (mTransport.CanWalk() || CabinFlight())) {
                BeginTransfer(true);
                return;
            }
        }
        HolsterWeapon(true);
        mEmBallistics.Reset(); mEmVfx.Reset(); mPendingWeaponImpacts.clear();
        SetView(mWalkReturnView);
        if (mView==View::Free) { mCamPos=mWalkReturnPos; mCamForward=mWalkReturnForward; mCamUp=mWalkReturnUp; }
        else UpdateShip(0);
        mWaveReset=true; ++mTeleportGen; mGroundHeight=0; mWorldValid=mWorldWeatherValid=mWeatherFilterValid=mWorldPending=false; mAudio.ResetWorld();
        return;
    }
    const bool pilot=!immediate && mView==View::Cockpit && V9PilotAvailable();
    if (TransportInView() && !mTransport.CanWalk() && !(pilot && CanLeavePilot())) {
        TransportNotice(pilot && !mTransport.GroundLocked() ?
            L"En vol, activez le pilote automatique avant de vous lever." :
            L"Sortie \u00e0 pied disponible au sol, escalier enti\u00e8rement d\u00e9ploy\u00e9.");
        return;
    }
    if (pilot) {
        // A second E reverses the current movement without snapping a wrist.
        const bool atRest=std::abs(mHeadYaw)+std::abs(mHeadPitch-RestingHeadPitch())<.005;
        mPilotGrip.ToggleExit(!mHeadKept && !mHeadFree && !mLooking && (atRest || mPilotGrip.glance));
        return;
    }
    const Vec3d centre=SurfaceCentre(mCamPos);
    const double radius=SurfaceRadius(mCamPos);
    const bool moon=NearMoon(mCamPos);
    if(mView==View::Free && mShip.HasTransportRig() && Length(mShipPos)<1.){
        const auto ground=mGroundHeight;
        ParkTransportAtSpaceport(false);
        mGroundHeight=ground;
    }
    mWalkFoot=centre+SurfaceUp(mCamPos)*radius;
    if (mView!=View::Free) {
        const Vec3d up=SurfaceUp(mShipPos), right=Normalize(Cross(mShipUp,mShipForward));
        const Vec3d exit=TransportInView() ? mShipForward*(-V9Cabin::StairEnd-1.6) : right*8.0;
        mWalkFoot=centre+Normalize(up*radius+exit)*radius;
    }
    // One query on disembarkation prevents a frame underground after a descent from orbit.
    WaitForPreviousFrame();
    Check(mCommandAllocator->Reset(),"Walking allocator reset failed.");
    Check(mCommandList->Reset(mCommandAllocator.Get(),nullptr),"Walking list reset failed.");
    QueueWalkGround();
    Check(mCommandList->Close(),"Walking ground list close failed.");
    ID3D12CommandList* lists[]={mCommandList.Get()}; mCommandQueue->ExecuteCommandLists(1,lists); WaitForPreviousFrame();
    ReadWalkGround();
    double h=0,sx=0,sy=0,ceiling=WalkTerrain::OpenSky;
    if (!mWalkPatchValid || !mWalkTerrain.Sample(0,0,h,sx,sy,ceiling) || ceiling-h<Walker::CrouchEye
        || (!moon && h<0.15) || std::hypot(sx,sy)>Walker::MaxSlope) {
        mWalkNoticeUntil=mClock+5.0; mWalkPatchValid=false; return;
    }
    mWalkFoot=centre+Normalize(mWalkFoot-centre)*(radius+h);
    PrepareWalker(h,std::min(Walker::Eye,ceiling-h));
    const Vec3d up=SurfaceUp(mWalkFoot);
    Vec3d forward=mCamForward-up*Dot(mCamForward,up);
    if (TransportInView()) {
        forward=mShipForward-up*Dot(mShipForward,up)-up*.26;
    }
    if (Length(forward)<1e-6) forward=mWalkPatchY;
    mCamForward=Normalize(forward);
    SetView(View::Walk); mCamUp=up; mCamPos=mWalkFoot+up*mWalker.eye;
    mWalkPatchValid=true; mWalkJump=false; mWaveReset=true; ++mTeleportGen;
    mWorldPending=mWorldValid=mWorldWeatherValid=mWeatherFilterValid=false; mAudio.ResetWorld();
    mHistoryValid=mTerrainHistoryValid=mCloudHistoryValid=false; mPlanetPlantPlacement.Reset();
}

void D3DApp::PrepareWalker(double floor,double eye) {
    mWalkReturnView=mView; mWalkReturnPos=mCamPos; mWalkReturnForward=mCamForward; mWalkReturnUp=mCamUp;
    mShipVelocity=mShipRate={}; mThrottle=mPlume=0; for (double& jet:mJets) jet=0;
    mTransportExhaust = {};
    mShipContactImpulse = {};
    mHeadSway = mHeadSwayRate = mEyeSpin = {};
    mHeadTilt = mHeadTiltRate = 0;
    mFlightCues = {};
    mFlightPilot = {};
    mFlightLoads = {};
    MeasureShipAir(mShipPos, {}, Length(mShipPos) - PlanetRadius, 0);
    mWalker={}; mWalker.elevation=floor; mWalker.eye=eye; mWalkVelocity={};
    mCabin.stepOffset=0;
    if(NearMoon(mWalkFoot)){mWalker.gravity=Celestial::Moons[MoonAt(mWalkFoot)].gravity;mWalker.waterFloor=-1e10;}
    mWalkSafeFoot=mWalkFoot; mWalkSafeEye=eye; mWalkSafeGrounded=true;
    mGroundHeight=floor; mOceanElevation=float(floor);
}

FootContact D3DApp::CurrentFootContact() const {
    FootContact contact;
    bool inside=false;
    if(OnShuttle(&inside)){
        contact=FootContact(FootDeck::Metal,inside?.2f:.72f);
        if(!inside && mWorldValid && !NearMoon(mWalkFoot))contact.wetness=mHabitat[4].z;
        return contact;
    }
    if(CityFootContact(contact)){
        if(mWorldValid && !NearMoon(mWalkFoot)) contact.wetness=mHabitat[4].z*(1-mCityShelter.x);
        return contact;
    }
    if(NearMoon(mWalkFoot))return FootContact(FootSurface::Gravel);
    if (mWorldValid) {
        contact.shares={{mHabitat[3].x,mHabitat[3].y,mHabitat[3].z,mHabitat[3].w,mHabitat[4].x,mHabitat[4].y}};
        contact.wetness=mHabitat[4].z*(1-mCityShelter.x);
    }
    return contact;
}

void D3DApp::EmitFootstep(float strength) {
    mAudio.Footstep(CurrentFootContact(),strength);
}

PlayerBodyFrame D3DApp::PlayerFrame() const {
    const auto appearance=[this](PlayerBodyFrame& body){
        body.eva=NearMoon(mCamPos);
        body.helmetWorn=mHelmetWorn;
    };
    if(mView==View::Cockpit){
        auto f=PilotFrame();
        appearance(f);
        return f;
    }
    if(mTransfer.active){
        const auto p=mTransfer.Current();
        auto f=PilotFrame();
        V9Transfer::Body(f,p,CabinPoint(p.foot),mWalker.Gait());
        appearance(f);
        return f;
    }
    PlayerBodyFrame f;
    if(mView!=View::Walk || !mCharacters.HasPlayerBody())return f;
    appearance(f);
    if(Driving()){
        f.active=f.grounded=f.rover=true;
        f.exteriorCamera=mDriver.chase && (!mDriver.direction || mDriver.progress>.064);
        f.roverSteer=mMoonCity.Rover(mDriver.vehicle).steer;
        f.look=mDriver.chase?mDriver.forward:mCamForward;
        f.up=mDriver.up; f.seatForward=mDriver.forward;
        f.foot=f.seatBase=mDriver.floor;
        f.cushion=RoverMesh::DriverSeat[2]-RoverMesh::SeatBase[2];
        f.eye=RoverMesh::PilotEye[2]-RoverMesh::SeatBase[2]; f.seat=1;
        if(mDriver.direction){
            const auto& p=mDriver.access;
            f.access=p;
            f.seat=p.seat;
            const auto left=Cross(f.seatForward,f.up);
            f.transferForward=f.seatForward*std::cos(p.heading)-left*std::sin(p.heading);
            const auto& base=RoverMesh::SeatBase;
            f.foot=f.seatBase+f.seatForward*(p.hip.x-base[0])+left*(p.hip.y-base[1])
                    +f.up*(p.hip.z-base[2]);
            f.eye=p.eye.z-p.hip.z;
        }
        return f;
    }
    f.active=true;
    f.up=CabinFlight()?mShipUp:SurfaceUp(mWalkFoot); f.foot=mWalkFoot; f.look=mCamForward;
    f.gait=mWalker.Gait(); f.grounded=mWalker.grounded; f.eye=mWalker.eye;
    f.eye+=mCabin.stepOffset;
    f.stride=mWalker.Stride();
    f.seatBase=mSeatBase; f.seatForward=mSeatForward; f.cushion=mSeatCushion;
    f.x=mWalker.x; f.y=mWalker.y; f.elevation=mWalker.elevation;
    f.patchX=mWalkPatchX; f.patchY=mWalkPatchY;
    if(mSeatBlend>0){
        const auto p=SeatMotion::Path(mWalkFoot,mSeatCorner,mSeatApproach,mSeatYaw).Sample(mSeatBlend);
        if(mCabin.seat>=0) { f.up=mShipUp; V9Seats::Body(f,p); return f; }
        f.foot=p.feet; f.seat=p.load;
        // Rebase the walking patch without moving the recoverable capsule.
        const Vec3d delta=p.feet-mWalkFoot;
        f.x+=Dot(delta,f.patchX); f.y+=Dot(delta,f.patchY);
        f.elevation+=Dot(delta,f.up);
        f.gait=std::fmod(f.gait+p.travel/f.stride,2.);
        if(p.load>0)f.look=mSeatForward;
    }
    f.weapon=mWeaponPose;
    if(mWalkPatchValid)f.patch=&mWalkTerrain;
    return f;
}

void D3DApp::UpdateWalking(float dt) {
    const bool aboard=CabinFlight();
    const Vec3d up=aboard?mShipUp:SurfaceUp(mWalkFoot);
    // A live take walks with the pilot's controls: mouse turns, burn and brake step, roll strafes, boost runs.
    const auto& take=mFlightTake.input; const bool piped=mFlightTake.Connected();
    if (piped) {
        mRawDx=take[FlightTake::MouseX]; mRawDy=take[FlightTake::MouseY];
        if(mTransfer.active && take[FlightTake::CentreHead]!=0)mTransfer.targetYaw=mTransfer.targetPitch=0;
        if(Driving() && take[FlightTake::CentreHead]!=0)ToggleRoverCamera();
        // One Look pulse in a walking take exercises the regular E action.
        if(take[FlightTake::Look]!=0 && UseWalkAction() && mView!=View::Walk)return;
    }
    if(mTransfer.active){ UpdateTransfer(dt); return; }
    const bool focused=!mComputerOpen && GetForegroundWindow()==mhMainWnd && mMouseHeld;
    auto held=[&](UINT key) {
        if (!piped) return focused && (GetAsyncKeyState(key)&0x8000)?1.0:0.0;
        if (key==mMoveKeys[0]) return take[FlightTake::Burn]!=0?1.0:0.0;
        if (key==mMoveKeys[1]) return take[FlightTake::Brake]!=0?1.0:0.0;
        if (key==mMoveKeys[3]) return take[FlightTake::Roll]>0?1.0:0.0;
        if (key==mMoveKeys[2]) return take[FlightTake::Roll]<0?1.0:0.0;
        return key==VK_SHIFT && take[FlightTake::Boost]!=0?1.0:0.0; };
    const double forward=held(mMoveKeys[0])+held(VK_UP)-held(mMoveKeys[1])-held(VK_DOWN);
    const double strafe=held(mMoveKeys[3])+held(VK_RIGHT)-held(mMoveKeys[2])-held(VK_LEFT);
    if(Driving()){
        const auto controls=ComputerRoverInput(dt,{forward,-strafe,held(VK_SPACE)>0 || mWalkJump || (piped && take[FlightTake::Boost]!=0)});
        DriveRover(dt,controls.throttle,controls.steer,controls.brake);
        mWalkJump=false;
        return;
    }
    if(mSeated&&(mWalkJump||(mSeatBlend>=1 && (forward!=0||strafe!=0))))mSeated=false;
    const bool usingSeat=mSeatBlend>0||mSeated;
    const double dx=mRawDx*.002,dy=mRawDy*.002;
    mWeaponMouseDx=mRawDx; mWeaponMouseDy=mRawDy;
    mRawDx=mRawDy=0;
    SeatMotion::Pose pose;
    bool limited=false;
    if(usingSeat){
        const SeatMotion::Path path(mWalkFoot,mSeatCorner,mSeatApproach,mSeatYaw);
        const auto before=path.Sample(mSeatBlend);
        mSeatBlend=path.Advance(mSeatBlend,dt,mSeated);
        pose=path.Sample(mSeatBlend);
        limited=mSeated||before.load>0;
        if(limited)mCamForward=SeatMotion::Look(mCamForward,up,mSeatForward,mSeatYaw,mSeatPitch,
                                               before,pose,mSeated,dx,dy);
    }
    if(!limited){
        mCamForward=Normalize(Rotate(mCamForward,up,dx));
        const double pitch=SeatMotion::Pitch(mCamForward,up);
        const double wanted=SeatMotion::Clamp(pitch-dy,-1.45,1.45);
        mCamForward=Normalize(Rotate(mCamForward,Normalize(Cross(up,mCamForward)),pitch-wanted));
    }
    const Vec3d right=Normalize(Cross(up,mCamForward));
    const Vec3d ahead=Normalize(mCamForward-up*Dot(mCamForward,up)), move=ahead*forward+right*strafe;
    if (mWalkPatchValid && !usingSeat) {
        const double previousHeight=mWalker.elevation;
        const bool supported=mWalker.grounded, wasAboard=OnShuttle();
        const Walker::Input input={Dot(move,mWalkPatchX),Dot(move,mWalkPatchY),held(VK_SHIFT)>0,held(VK_CONTROL)>0,mWalkJump&&focused};
        Vec3d next=up;
        if (aboard) {
            mWalker.Advance(dt,input,mWalkTerrain);
            mCabin.foot={mCabin.foot.x+mWalker.x,mCabin.foot.y+mWalker.y,mWalker.elevation};
            mWalkFoot=CabinPoint(mCabin.foot);
        } else {
            const Vec3d centre=SurfaceCentre(mWalkFoot);
            const double radius=SurfaceRadius(mWalkFoot);
            const Vec3d foot=centre+up*radius-mWalkPatchCentre;
            mWalker.x=Dot(foot,mWalkPatchX); mWalker.y=Dot(foot,mWalkPatchY);
            mWalker.vx=Dot(mWalkVelocity,mWalkPatchX); mWalker.vy=Dot(mWalkVelocity,mWalkPatchY);
            mWalker.Advance(dt,input,mWalkTerrain,[&] {
                next=Normalize(mWalkPatchCentre-centre+mWalkPatchX*mWalker.x+mWalkPatchY*mWalker.y);
                ConstrainCityWalking(next);
            });
            mWalkFoot=centre+next*(radius+mWalker.elevation);
        }
        // The feet use each actual tread. Let the eye catch up over a few
        // frames, without softening jumps or changing the collision height.
        const double rise=mWalker.elevation-previousHeight;
        if (supported && mWalker.grounded && (wasAboard || OnShuttle()) && std::abs(rise)<=Walker::MaxStep)
            mCabin.stepOffset-=rise;
        mCabin.stepOffset=SeatMotion::Clamp(mCabin.stepOffset*std::exp(-dt/.065),-.17,.17);
        mWalkVelocity=mWalkPatchX*mWalker.vx+mWalkPatchY*mWalker.vy;
        mWalkVelocity=mWalkVelocity-next*Dot(mWalkVelocity,next);
        const Vec3d axis=Cross(up,next); const double sine=Length(axis);
        if (sine>1e-12) mCamForward=Normalize(Rotate(mCamForward,axis*(1.0/sine),std::asin(std::min(sine,1.0))));
        const float strength=held(VK_CONTROL)>0?0.5f:held(VK_SHIFT)>0?1.3f:0.85f;
        for (unsigned i=0;i<mWalker.steps;++i) EmitFootstep(strength);
        if (mWalker.landing>0.25f) EmitFootstep(mWalker.landing);
    }
    mWalkJump=false;
    const Vec3d vertical=aboard?mShipUp:SurfaceUp(mWalkFoot);
    const double bob=mWalkBob&&mWalker.grounded?0.009*std::sin(mWalker.Gait()*2*XM_PI)*std::min(Length(mWalkVelocity)/1.5,1.0):0;
    double floor=mWalker.elevation,sx=0,sy=0,ceiling=WalkTerrain::OpenSky;
    if (mWalkPatchValid && !mWalkTerrain.Sample(mWalker.x,mWalker.y,floor,sx,sy,ceiling)) {
        floor=mWalker.elevation; ceiling=mWalker.elevation+mWalker.eye;
    }
    const double height=std::min(mWalker.eye+mCabin.stepOffset+bob,ceiling-mWalker.elevation);
    mCamUp=vertical;
    if(usingSeat && mCabin.seat>=0) {
        mCamPos=V9Seats::Eye(pose,mShipUp,mSeatForward,mSeatEye,height,mCamForward,mCharacters.HasPlayerBody());
    } else {
        mCamPos=usingSeat?SeatMotion::Eye(pose,vertical,mSeatForward,mSeatEye,height):mWalkFoot+vertical*height;
        if(mCharacters.HasPlayerBody())mCamPos=mCamPos+PlayerBodyFrame::Lean(mCamForward,vertical,mSeatForward,pose.load);
    }
    if (!aboard) { mGroundHeight=floor; mOceanElevation=float(floor); }
    mSunDir=Rotate(mSunDir,kNorth,(held('P')-held('O'))*0.2*dt);
}

void D3DApp::QueueWorldSound() {
    if(NearMoon(mCamPos))return;
    if (!mWorldSoundPSO) return;
    if(mSettings.Automated()) {
        const double altitude = Length(mCamPos) - PlanetRadius;
        if(mDiagnosticView>0.5f || (altitude-mGroundHeight>96 && (!mCloudsOn || altitude>8000))) return;
        if(mWorldValid && mFrameNumber%6u!=0u && Length(mCamPos-mWorldProbePos)<0.01) return;
    } else if(mWorldValid && mClock<mWorldNextProbe && Length(mCamPos-mWorldProbePos)<(mView==View::Walk?0.35:120.0)) return;
    ID3D12DescriptorHeap* heaps[]={mSrvHeap.Get()}; mCommandList->SetDescriptorHeaps(1,heaps);
    mCommandList->SetComputeRootSignature(mWorldSoundRoot.Get()); mCommandList->SetPipelineState(mWorldSoundPSO.Get());
    mCommandList->SetComputeRootConstantBufferView(0,mConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootConstantBufferView(1,mCloudConstantBuffer->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(2,mWorldSound->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(3,mWorldTectonics); mCommandList->SetComputeRootDescriptorTable(4,mWorldPlanet);
    mCommandList->SetComputeRootDescriptorTable(5,mWorldClouds); mCommandList->SetComputeRootDescriptorTable(6,mWorldMaterials);
    mCommandList->Dispatch(1,1,1);
    auto barrier=CD3DX12_RESOURCE_BARRIER::Transition(mWorldSound.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    mCommandList->ResourceBarrier(1,&barrier); mCommandList->CopyResource(mWorldReadback.Get(),mWorldSound.Get());
    barrier=CD3DX12_RESOURCE_BARRIER::Transition(mWorldSound.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    mCommandList->ResourceBarrier(1,&barrier); mWorldPending=true; mWorldProbePos=mCamPos;
    mWorldProbeWeatherTime = mWeatherTime;
    mWorldNextProbe=mClock+0.1; // 10 Hz idle refresh; walking probes immediately every 0.35 m
}

void D3DApp::ReadWorldSound(UINT slot) {
    slot &= 1u;
    const SlotMeta& meta = mSlots[slot];
    mWorldValid=false; mWorldWeatherValid=false;
    XMFLOAT4* values=nullptr; CD3DX12_RANGE read(0,sizeof(mHabitat)), noWrite(0,0);
    Check(mWorldReadbacks[slot]->Map(0,&read,reinterpret_cast<void**>(&values)),"World habitat read failed.");
    std::memcpy(mHabitat,values,sizeof(mHabitat)); mWorldReadbacks[slot]->Unmap(0,&noWrite);
    for (const auto& v:mHabitat) for (float f:{v.x,v.y,v.z,v.w}) if (!std::isfinite(f)) return;
    const double probeDist = Length(mCamPos-meta.worldProbePos);
    mWorldValid = probeDist < 250.0;
    mWorldWeatherValid = probeDist < 6000.0;
    mWorldMeasuredPos = meta.worldProbePos;
    mWorldMeasuredWeatherTime = meta.worldProbeWeatherTime;
}

void D3DApp::ToggleAudio() {
    mAudioMuted=!mAudioMuted;
    mAudio.SetMix(mAudioMuted?0:mSettings.audioMaster,mSettings.audioFootsteps,mSettings.audioAmbience,mSettings.audioShip);
}

SoundListener D3DApp::AudioListener() const {
    if (CabinFlight()) return SoundListener::Cockpit;
    switch(mView) {
    case View::Walk: return mHelmetWorn?SoundListener::Helmet:SoundListener::Observer;
    case View::Cockpit: case View::Bare: return SoundListener::Cockpit;
    case View::Chase: return SoundListener::Chase;
    default: return SoundListener::Observer;
    }
}
bool D3DApp::RadioAvailable() const {
    return mAudioReady && !mAudioMuted && HasRadio(AudioListener());
}
void D3DApp::RequestRadio() {
    if(RadioAvailable()) mAudio.RequestRadio();
}

void D3DApp::ShipSound(ShipCue cue, float gain, float pitch) {
    const double at[]={mShipPos.x,mShipPos.y,mShipPos.z};
    if (mAudioReady && !mSettings.Automated()) mAudio.Cue(cue,at,gain,pitch);
}

// Equipment motion starts and the sound barrier are edges of the shared state, whoever drives it.
void D3DApp::UpdateShipSounds() {
    using Part=TransportEquipment::Part;
    if (!mShip.HasTransportRig()) { mSoundPartsKnown=false; return; }
    for (unsigned i=0; i<TransportEquipment::Count; ++i) {
        const double step=mTransport.position[i]-mSoundPart[i];
        const int motion=step>0 ? 1 : step<0 ? -1 : 0;
        // A placement jumps the parts; only a continuous actuation sounds.
        if (mSoundPartsKnown && motion && motion!=mSoundMotion[i] && std::abs(step)<.2) {
            switch (Part(i)) {
            case Part::Hatch: ShipSound(motion>0 ? ShipCue::HatchOpen : ShipCue::HatchClose); break;
            case Part::Gear: ShipSound(motion>0 ? ShipCue::GearDown : ShipCue::GearUp); break;
            case Part::Wings: ShipSound(ShipCue::Wings); break;
            case Part::Brake: ShipSound(ShipCue::Wings,.6f,1.35f); break;
            default: break;
            }
        }
        mSoundMotion[i]=motion; mSoundPart[i]=mTransport.position[i];
    }
    const bool supersonic=mFlightCues.density>.05 && Length(mShipVelocity)>340;
    if (mSoundPartsKnown && supersonic && !mSoundSupersonic && AudioListener()!=SoundListener::Cockpit) ShipSound(ShipCue::Boom);
    mSoundSupersonic=supersonic; mSoundPartsKnown=true;
}

void D3DApp::UpdateWorldSound(float dt) {
    if (mSettings.Automated()) return;
    UpdateShipSounds();
    if(NearMoon(mCamPos)) mWorldValid=mWorldWeatherValid=mWeatherFilterValid=mWorldPending=false;
    const bool focused = GetForegroundWindow() == mhMainWnd || !mSettings.flightAudio.empty();
    const Vec3d up=CabinFlight()?mShipUp:SurfaceUp(mCamPos);
    Vec3d horizontal=mCamForward-up*Dot(mCamForward,up);
    if (Length(horizontal)<1e-6) horizontal=Cross(up,Vec3d{0,0,1});
    if (Length(horizontal)<1e-6) horizontal=Cross(up,Vec3d{1,0,0});
    const Vec3d ahead=Normalize(horizontal), right=Normalize(Cross(up,ahead));
    WorldSound sound;
    sound.position[0]=mCamPos.x; sound.position[1]=mCamPos.y; sound.position[2]=mCamPos.z;
    sound.right[0]=float(right.x); sound.right[1]=float(right.y); sound.right[2]=float(right.z);
    sound.forward[0]=float(ahead.x); sound.forward[1]=float(ahead.y); sound.forward[2]=float(ahead.z);
    sound.listener=focused?AudioListener():SoundListener::Observer;
    sound.overhead=mCityShelter.x;
    sound.enclosure=mCityShelter.y;
    sound.engine=float(mFlightCues.engine);
    sound.flightDensity=float(mFlightCues.density);
    sound.equivalentAirspeed=float(mFlightCues.equivalentAirspeed);
    sound.heat=float(mFlightCues.heat);
    sound.rollJet=float(mJets[2]); sound.sideJet=float(mJets[0]); sound.liftJet=float(mJets[1]);
    sound.navigator=mShip.Profile().model==ShipModel::Navigateur;
    if(focused && V9RecallActive() && mView==View::Walk){
        const bool vacuum=NearMoon(mCamPos);
        const double gap=mTransportGroundKnown?
            SurfaceAltitude(mShipPos)-mTransportGround-TransportEquipment::PadDepth:1.e6;
        sound.arrival=V9Arrival::AtListener(mShipPos-mCamPos,mShipVelocity-mWalkVelocity,right,
            mTransportExhaust,vacuum?0.:FlightDynamics::DensityAtAltitude(SurfaceAltitude(mShipPos)),
            sound.enclosure,mHelmetWorn,vacuum,mWalker.grounded,gap);
    }
    sound.exertion=mWalker.exertion;
    if (focused && !NearMoon(mCamPos))
        sound.presence=float(FlightDynamics::DensityAtAltitude(Length(mCamPos)-PlanetRadius));
    if ((mWorldValid || mWorldWeatherValid) && focused) {
        const double direction[]={up.x,up.y,up.z}; float climate[Climate::Channels]={}; Climate::At(mClimateCpu,direction,climate);
        const float wind=std::hypot(climate[Climate::WindEast],climate[Climate::WindNorth]);
        sound.snow=mWeatherVisuals.snowState.x;
        sound.snowDryness=mWeatherVisuals.snowState.y;
        sound.windGust=mWeatherVisuals.snowState.z;
        sound.rain=mWeatherVisuals.airborne.x;
        sound.downwash=mShipWashAudio;
        if (mWorldValid) {
            const float altitude=float(std::max(Length(mCamPos)-PlanetRadius,0.0)), ground=mHabitat[1].w;
            const float clearance=std::max(altitude-std::max(ground,0.0f),0.0f), nearGround=std::exp(-clearance/120.0f);
            const float cover=mHabitat[1].x, temperature=mHabitat[1].z;
            const float day=Smooth(-0.08f,0.18f,float(Dot(up,mSunDir)));
            const float shore=(1-Smooth(2,40,std::max(ground,0.0f)))*std::max(mHabitat[2].w,ground<=0?1.0f:0.0f);
            sound.snowCover=mHabitat[0].w*nearGround;
            const float nearSurface=std::exp(-clearance/18.0f);
            const float shelter=1.0f-cover*0.65f;
            const float effWind=wind*shelter*(0.76f+0.80f*std::min(std::max(sound.windGust-0.5f,0.0f),1.0f));
            const float dryLand=(ground>0.3f?1.0f:0.0f)*(1.0f-Smooth(0.04f,0.28f,mWeatherVisuals.airborne.x));
            const float sandDustShare=mHabitat[4].x+(mHabitat[3].x+0.45f*mHabitat[3].z)*(1.0f-Smooth(0.28f,0.64f,mHabitat[1].y))*0.85f;
            const float wash=mShipWashAudio;
            const float washWater=(ground<=0.35f?1.0f:0.0f)*wash;
            const float coldSnow=std::max(mHabitat[4].y*Smooth(0.05f,0.65f,sound.snowDryness+0.25f),sound.snow*0.65f);
            sound.downwash=wash;
            sound.surfaceSand=std::min(std::min(sandDustShare,1.0f)*dryLand*nearSurface*Smooth(2.3f,6.8f,effWind) + wash*dryLand*std::min(sandDustShare+0.22f,1.0f)*(1.0f-coldSnow)*0.85f, 1.0f);
            sound.surfaceSnow=std::min(std::min(coldSnow,1.0f)*(ground>0.3f?1.0f:0.0f)*nearSurface*Smooth(2.4f,7.2f,effWind) + wash*(ground>0.3f?1.0f:0.0f)*coldSnow*0.90f, 1.0f);
            sound.wind=std::min((wind*(1-cover*0.55f)*(1.0f+0.25f*sound.snow+0.15f*std::max(sound.surfaceSand,sound.surfaceSnow))+shore*mOceanSpeed*0.4f)/18.0f,1.0f);
            sound.leaves=cover*nearGround*Smooth(0,10,wind)*(1.0f-mHabitat[0].w);
            sound.surf=std::min(shore*nearGround*std::min(0.4f+mOceanSpeed/20,1.0f) + washWater*0.75f, 1.0f);
            const float precip=std::max(sound.rain,sound.snow);
            const float life=nearGround*Smooth(-2,10,temperature)*(1-Smooth(0.25f,0.9f,precip));
            sound.birds=day*life*std::min(cover+0.25f*mHabitat[0].x,1.0f);
            sound.insects=(1-day)*life*Smooth(8,22,temperature)*mHabitat[1].y*std::max(cover,mHabitat[0].x);
            sound.frogs=(1-day)*life*Smooth(0.65f,0.95f,mHabitat[1].y)*cover;
        } else {
            sound.wind=std::min((wind*(1.0f+0.25f*sound.snow))/18.0f,1.0f);
        }
    }
    if (focused && mStorm.thunder && !NearMoon(mCamPos)) {
        sound.thunder = true;
        sound.strike[0] = mStorm.source.x; sound.strike[1] = mStorm.source.y; sound.strike[2] = mStorm.source.z;
    }
    if(focused && Driving()){
        const auto& rover=mMoonCity.Rover(mDriver.vehicle);
        sound.roverAccess=mDriver.direction!=0;
        sound.roverBoard=float(mDriver.progress);
        sound.roverDoor=float(RoverBoarding::Door(mDriver.progress));
        sound.SetRover(rover,float(mDriver.effort),mDriver.chase);
    }
    if (focused) FillDomeAudio(sound);
    mAudio.Update(sound,dt);
}

void D3DApp::HolsterWeapon(bool immediate) {
    mWeaponAdsHeld = false;
    mWeaponFireHeld = false;
    mWeaponFireQueued = false;
    mWeaponToggleQueued = false;
    mWeaponReloadQueued = false;
    if (immediate) {
        mWeaponForceHolster = true;
        mWeaponHolsterQueued = false;
        mWeaponState.ResetToHolstered();
        mWeaponPose = {};
        mWeaponPose.anchors = mWeaponState.anchors;
        mWeaponPose.ammo = mWeaponState.ammo;
        mWeaponRender.visible = false;
        mWeaponEvents = {};
        mWeaponFovOffset = 0.0;
    } else if (mWeaponState.IsEquipped()) {
        mWeaponHolsterQueued = true;
    }
}

EmBallistics::FireContext D3DApp::MakeWeaponFireContext(const Vec3d& muzzleWorld, const Vec3d& aimDir) const {
    EmBallistics::FireContext ctx = {};
    ctx.muzzleWorld = muzzleWorld;
    ctx.aimOriginWorld = mCamPos;
    ctx.aimDirWorld = Normalize(aimDir);
    const bool airless = NearMoon(mCamPos);
    ctx.activeMoon = airless ? MoonAt(mCamPos) : -1;
    ctx.bodyCentre = SurfaceCentre(mCamPos);
    ctx.bodyRadius = SurfaceRadius(mCamPos);
    ctx.gravity = airless ? Celestial::Moons[ctx.activeMoon].gravity : 9.81;
    ctx.airDensity = airless ? 0.0 : FlightDynamics::DensityAtAltitude(Length(mCamPos) - PlanetRadius);
    ctx.city = ctx.activeMoon < 0 ? (mCity.Ready() ? &mCity : nullptr)
             : (ctx.activeMoon == int(MoonCityBody) && mMoonCity.Ready() ? &mMoonCity : nullptr);
    ctx.cityCentre = ctx.bodyCentre;
    ctx.walkTerrain = &mWalkTerrain;
    ctx.walkPatchCentre = mWalkPatchCentre;
    ctx.walkPatchX = mWalkPatchX;
    ctx.walkPatchY = mWalkPatchY;
    // The local deck is already tested by the hull collision. It is not a
    // radial terrain height field and must not be sampled as one.
    ctx.walkPatchValid = mWalkPatchValid && !CabinFlight();
    ctx.shipValid = mShip.Ready() && Length(mShipPos - mCamPos) < 500.0;
    ctx.shipHasTransportRig = mShip.HasTransportRig();
    ctx.shipStairsOpen = mTransport.CanWalk();
    ctx.shipEnvelopeRadius = mShip.EnvelopeRadius();
    ctx.shipCabinDoorOpen = mCabin.Open();
    ctx.shipPos = mShipPos;
    ctx.shipForward = mShipForward;
    ctx.shipUp = mShipUp;
    ctx.twinValid = mTwinDrawn;
    ctx.twinPos = mTwinPos;
    ctx.twinRadius = mShip.Ready() ? mShip.EnvelopeRadius() : 7.3;
    ctx.domes = mWeaponDomeTargets.empty() ? nullptr : mWeaponDomeTargets.data();
    ctx.domeCount = uint32_t(mWeaponDomeTargets.size());
    return ctx;
}

void D3DApp::UpdateWeaponState(float dt) {
    mWeaponClock += double(dt);
    // Optional automated capture harness (MYPLANETENGINE_WEAPON_TEST); inactive in normal gameplay.
    if (mWeaponTestMode > 0 && mView == View::Walk && mWeapon.Ready() && !mSeated && mSeatBlend == 0.0 && !mTransfer.active) {
        if (!mWeaponState.IsEquipped()) mWeaponToggleQueued = true;
        mWeaponAdsHeld = (mWeaponTestMode == 2);
        if (mWeaponTestReloadLead >= 0 && mSettings.captureFrame > UINT(mWeaponTestReloadLead + 20)) {
            const UINT reloadFrame = mSettings.captureFrame - UINT(mWeaponTestReloadLead);
            const UINT preShotFrame = reloadFrame - 18u;
            if (!mWeaponTestPreShot && mFrameNumber >= preShotFrame && mWeaponState.CanFire()) {
                mWeaponFireQueued = true;
                mWeaponTestPreShot = true;
            }
            if (!mWeaponTestReloaded && mFrameNumber >= reloadFrame && mWeaponState.ammo < EmPistol::MaxAmmo) {
                mWeaponReloadQueued = true;
                mWeaponTestReloaded = true;
            }
        }
        if (mWeaponTestFireLead >= 0 && mSettings.captureFrame > UINT(mWeaponTestFireLead)) {
            const UINT fireFrame = mSettings.captureFrame - UINT(mWeaponTestFireLead);
            if (!mWeaponTestFired && mFrameNumber >= fireFrame && mWeaponState.CanFire()) {
                mWeaponFireQueued = true;
                mWeaponFireHeld = true;
                mWeaponTestFired = true;
            } else if (mWeaponTestFired) {
                mWeaponFireHeld = false;
            }
        }
    }

    EmPistol::EmPistolInput in = {};
    in.clock = mWeaponClock;
    const bool walkAllowed = (mView == View::Walk) && !Driving() && mWeapon.Ready() && !mSeated && mSeatBlend == 0.0
        && !mTransfer.active && mCine.empty();
    if (!walkAllowed) {
        in.forceHolsterNow = true;
    } else if (mTransportMenu || mComputerOpen) {
        if (mWeaponState.IsEquipped()) in.requestHolster = true;
    } else {
        in.toggleEquip = mWeaponToggleQueued;
        in.requestHolster = mWeaponHolsterQueued;
        in.forceHolsterNow = mWeaponForceHolster;
        in.firePressed = mWeaponFireQueued;
        in.fireHeld = mWeaponFireHeld;
        in.adsHeld = mWeaponAdsHeld;
        in.reloadPressed = mWeaponReloadQueued;
        in.grounded = mWalker.grounded;
        in.crouching = mWalker.eye < Walker::Eye - 0.12;
        in.walkSpeed = Length(mWalkVelocity);
        in.sprinting = mWalker.grounded && in.walkSpeed > 2.25;
        in.gaitPhase = mWalker.Gait();
        in.mouseDx = mWeaponMouseDx;
        in.mouseDy = mWeaponMouseDy;
        if (mWeaponState.IsEquipped() || in.toggleEquip) {
            const auto probeCtx = MakeWeaponFireContext(mCamPos, mCamForward);
            in.wallObstruction = mEmBallistics.WallObstruction(probeCtx, 0.62);
        }
    }

    mWeaponToggleQueued = false;
    mWeaponHolsterQueued = false;
    mWeaponForceHolster = false;
    mWeaponFireQueued = false;
    mWeaponReloadQueued = false;
    mWeaponMouseDx = mWeaponMouseDy = 0.0;

    mWeaponPose = mWeaponState.Advance(dt, in, mWeaponEvents);
    mWeaponFovOffset = mWeaponPose.active ? double(mWeaponPose.fovOffsetDeg) : 0.0;

    // Apply bounded camera micro-recoil impulse/recovery to sightline without moving collision or horizon up.
    if (walkAllowed && (std::abs(mWeaponPose.cameraPitchDeltaRad) > 1e-9 || std::abs(mWeaponPose.cameraYawDeltaRad) > 1e-9)) {
        const Vec3d wUp = CabinFlight()?mShipUp:SurfaceUp(mWalkFoot);
        if (std::abs(mWeaponPose.cameraYawDeltaRad) > 1e-9)
            mCamForward = Normalize(Rotate(mCamForward, wUp, mWeaponPose.cameraYawDeltaRad));
        if (std::abs(mWeaponPose.cameraPitchDeltaRad) > 1e-9) {
            const double pitch = SeatMotion::Pitch(mCamForward, wUp);
            const double wanted = SeatMotion::Clamp(pitch + mWeaponPose.cameraPitchDeltaRad, -1.45, 1.45);
            mCamForward = Normalize(Rotate(mCamForward, Normalize(Cross(wUp, mCamForward)), pitch - wanted));
        }
        if (CabinFlight()) mCabin.look=CabinLocal(mCamForward);
    }

    if (mAudioReady && (!mSettings.Automated() || mFlightAudio)) {
        if (mWeaponEvents.equipped) mAudio.WeaponFoley(WeaponFoleyKind::Equip);
        if (mWeaponEvents.stowed) mAudio.WeaponFoley(WeaponFoleyKind::Stow);
        if (mWeaponEvents.dryFired) mAudio.WeaponFoley(WeaponFoleyKind::DryFire);
        if (mWeaponEvents.reloadStarted) mAudio.WeaponFoley(WeaponFoleyKind::Reload);
        if (mWeaponEvents.adsEntered) mAudio.WeaponFoley(WeaponFoleyKind::Ads, 0.72f);
    }
}
