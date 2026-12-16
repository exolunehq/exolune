#include "D3DApp.h"
#include "GpuHelpers.h"
#include <fstream>
#include <cstring>

namespace {
// A bank's anchor on its body: the direction of its latitude and longitude from the body's centre, and its tangent
// frame. A moon's surface does not rotate (D3DAppCelestial.cpp), so its frame keeps the world's axes, as Exolune's.
struct Anchor { Vec3d up,east,north; };
Anchor AnchorOf(const City& city) {
    const double a=city.Latitude()*XM_PI/180.0,b=city.Longitude()*XM_PI/180.0;
    return {{cos(a)*cos(b),sin(a),cos(a)*sin(b)},{-sin(b),0,cos(b)},{-sin(a)*cos(b),cos(a),-sin(a)*sin(b)}};
}
}

void D3DApp::GradeMoonSurface() {
    if(!mMoonCity.Ready())return;
    // The terrain shaders grade the moon's relief with this bank's pads (CityGrade.hlsli in AirlessRelief.hlsli); the
    // CPU field does the same for contact, walking and the camera's ground, in the same tangent coordinates.
    const City* city=&mMoonCity;const Anchor k=AnchorOf(mMoonCity);const double radius=mMoonCity.Radius();
    Airless::MoonGrades()[MoonCityBody]=[city,k,radius](const Airless::Vec& p,double natural){
        const Airless::Vec u=Airless::Unit(p);const Vec3d d={u.x-k.up.x,u.y-k.up.y,u.z-k.up.z};
        return city->Grade(radius*Dot(d,k.east),radius*Dot(d,k.north),natural);
    };
}

bool D3DApp::CityPoint(int moon, double x, double y, double z, Vec3d& point, Vec3d& east, Vec3d& north, Vec3d& up) const {
    const City& city=moon<0?mCity:mMoonCity;
    if(!city.Ready() || (moon>=0 && (moon!=int(MoonCityBody) || !mMoonFrameValid)))return false;
    const Anchor k=AnchorOf(city);
    Vec3d centre={};
    if(moon>=0){const auto& c=mMoonCentres[moon];centre={c.x,c.y,c.z};}
    // The bank bends with its body (CityBend, City.hlsli).
    const double radius=city.Radius();
    point=centre+k.up*(radius+z-(x*x+y*y)/(2*radius))+k.east*x+k.north*y;
    east=k.east;north=k.north;up=k.up;
    return true;
}

City* D3DApp::CityAt(const Vec3d& position,Vec3d& centre) {
    const int moon=MoonAt(position);
    centre=SurfaceCentre(position);
    City* city=moon<0?&mCity:moon==int(MoonCityBody)?&mMoonCity:nullptr;
    return city&&city->Ready()?city:nullptr;
}

void D3DApp::UpdateCityFrame(const Vec3d& faceX,const Vec3d& faceY,const Vec3d& faceZ,FXMMATRIX viewProj) {
    mConstants->cityLandGrid={};mConstants->cityCorridorInfo={};
    // No earthworks unless a city is loaded here: the frame and the flight contact read the pad count first.
    mCityGrade.north.w=mConstants->cityGrade.north.w=0;
    auto local=[&](const Vec3d& p){return XMVectorSet(float(Dot(p,faceX)),float(Dot(p,faceY)),float(Dot(p,faceZ)),0);};
    // Each bank draws in its body's frame; the one on the body under the camera also owns the relief's earthworks, the
    // land mask and the terrain's shadow map (D3DApp.cpp binds that bank's).
    const City* owner=nullptr;Anchor here={};XMMATRIX ownerModel=XMMatrixIdentity();
    auto frame=[&](City& city,const Vec3d& centre,bool owns){
        if(!city.Ready())return;
        const Anchor k=AnchorOf(city);const Vec3d origin=centre+k.up*double(city.Radius());
        const XMMATRIX model(local(k.east),local(k.north),local(k.up),XMVectorSetW(local(origin-mCamPos),1));
        const Vec3d offset=mCamPos-origin;
        const XMFLOAT3 camera={float(Dot(offset,k.east)),float(Dot(offset,k.north)),float(Dot(offset,k.up))};
        const XMFLOAT3 sun={float(Dot(mSunDir,k.east)),float(Dot(mSunDir,k.north)),float(Dot(mSunDir,k.up))};
        city.Update(model,viewProj,camera,sun,mClientHeight);
        if(owns){owner=&city;here=k;ownerModel=model;}
    };
    frame(mCity,{},!NearMoon(mCamPos));
    if(mMoonFrameValid){
        const auto& c=mMoonCentres[MoonCityBody];
        frame(mMoonCity,{c.x,c.y,c.z},mActiveMoon==int(MoonCityBody));
    }
    if(!owner)return;
    const City& city=*owner;const Vec3d up=here.up,east=here.east,north=here.north;const XMMATRIX model=ownerModel;
    const XMMATRIX inverse=XMMatrixInverse(nullptr,model);
    XMStoreFloat4x4(&mConstants->cityFromFace,XMMatrixTranspose(inverse));
    XMStoreFloat4x4(&mConstants->citySunShadow,XMMatrixTranspose(inverse*city.Shadow()));
    mConstants->cityLandGrid=city.LandGrid();
    if(owner==&mCity && mCityGardens) mConstants->cityLandGrid.w=2.0f;
    memcpy(mConstants->cityLandBits,city.LandBits().data(),sizeof(mConstants->cityLandBits));
    mConstants->cityCorridorInfo=city.CorridorInfo();
    if(!city.Corridor().empty()){
        memcpy(mConstants->cityCorridorBoxes,city.CorridorBoxes().data(),city.CorridorBoxes().size()*sizeof(XMFLOAT4));
        memcpy(mConstants->cityCorridor,city.Corridor().data(),city.Corridor().size()*sizeof(XMFLOAT4));
    }
    // Earthworks: the relief shaders grade the ground under the city (CityGrade.hlsli).
    const auto& pads=city.Pads();
    if(pads.empty())return;
    auto& g=mCityGrade;
    g.up[0]=up.x;g.up[1]=up.y;g.up[2]=up.z;g.up[3]=city.Round();
    g.east={float(east.x),float(east.y),float(east.z),city.Knee()};
    g.north={float(north.x),float(north.y),float(north.z),float(pads.size()/2)};
    g.grid=city.GradeGrid();
    memcpy(g.pads,pads.data(),pads.size()*sizeof(XMFLOAT4));
    memcpy(g.cells,city.GradeCells().data(),sizeof(g.cells));
    memcpy(g.index,city.GradeIndex().data(),city.GradeIndex().size()*sizeof(UINT16));
    memcpy(&mConstants->cityGrade,&g,sizeof(g));
}

bool D3DApp::CityFootContact(FootContact& contact) const {
    if(!mCity.Ready())return false;
    const Anchor k=AnchorOf(mCity);
    const Vec3d up=Normalize(mWalkFoot);
    if(Dot(up,k.up)<.9999)return false;
    const Vec3d delta=(up-k.up)*double(mCity.Radius());
    return mCity.Footing(Dot(delta,k.east),Dot(delta,k.north),mWalker.elevation,contact);
}

void D3DApp::ApplyCityWalking() {
    mWalkTerrain.support={};
    Vec3d centre;City* city=mWalkPatchValid?CityAt(mWalkPatchCentre,centre):nullptr;
    // A moon's surface already carries its bank's grading (Airless::MoonGrades): only Exolune's probe is natural.
    if(!city||city!=&mCity)return;
    const Anchor k=AnchorOf(*city);
    if(Dot(Normalize(mWalkPatchCentre-centre),k.up)<0.9999)return;
    const Vec3d origin=centre+k.up*double(city->Radius());
    for(int y=0;y<WalkTerrain::Side;++y)for(int x=0;x<WalkTerrain::Side;++x){
        const Vec3d point=mWalkPatchCentre+mWalkPatchX*((x-WalkTerrain::Side/2)*WalkTerrain::Cell)+mWalkPatchY*((y-WalkTerrain::Side/2)*WalkTerrain::Cell);
        const Vec3d offset=point-origin;const double cx=Dot(offset,k.east),cy=Dot(offset,k.north);
        // Only continuous relief and paths belong on the half-metre terrain grid.
        double height=city->Grade(cx,cy,mWalkTerrain.heights[y*WalkTerrain::Side+x]);
        double surf=height;
        if(city->StreetSurface(cx,cy,surf))height=std::max(height,surf);
        mWalkTerrain.heights[y*WalkTerrain::Side+x]=float(height);
    }
    // A single grid cell can cross a stairwell or two different storeys. Resolve
    // the actual deck at every substep, including on initial disembarkation.
    mWalkTerrain.support=[this,city,centre,origin,k](double x,double y,double& height){
        const Vec3d offset=mWalkPatchCentre-origin+mWalkPatchX*x+mWalkPatchY*y;
        const double ceiling=mView==View::Walk?mWalker.elevation+Walker::MaxStep:
            std::max(height,Length(mCamPos-centre)-city->Radius()-Walker::Eye)+1.15;
        const double cx=Dot(offset,k.east),cy=Dot(offset,k.north);
        double z,path;
        if(!city->BuildingSurface(cx,cy,ceiling,z))return false;
        // A path may overlap the first tread. Keep the higher of both surfaces.
        if(city->StreetSurface(cx,cy,path))z=std::max(z,path);
        if(z<height)return false;
        height=z;
        return true;
    };
}

void D3DApp::ConstrainCityWalking(Vec3d& next) {
    Vec3d centre;City* city=CityAt(mWalkFoot,centre);
    if(!city)return;
    const Anchor k=AnchorOf(*city);const double radius=city->Radius();
    const Vec3d footUp=Normalize(mWalkFoot-centre);
    if(Dot(footUp,k.up)<0.9999)return;
    const Vec3d origin=k.up*radius,old=footUp*radius-origin,wanted=next*radius-origin;
    double x=Dot(wanted,k.east),y=Dot(wanted,k.north);
    const bool hit=city->ResolveMovement(Dot(old,k.east),Dot(old,k.north),x,y,mWalker.elevation);
    if(hit){
        next=Normalize(origin+k.east*x+k.north*y);
        const Vec3d foot=next*radius-(mWalkPatchCentre-centre);
        mWalker.x=Dot(foot,mWalkPatchX);mWalker.y=Dot(foot,mWalkPatchY);
        mWalker.vx=mWalker.vy=0;
    }
    // Exact per-step multi-storey floor & stair seating so climbing curved stairs never waits for a walk-patch rebuild.
    double exactZ=mWalker.elevation;
    if(mWalker.grounded&&city->Surface(x,y,mWalker.elevation,exactZ,Walker::MaxStep)&&exactZ>mWalker.elevation-0.65&&exactZ<mWalker.elevation+0.95)
        mWalker.elevation=exactZ;
}

void D3DApp::ExportCityGround(D3D12_GPU_DESCRIPTOR_HANDLE tectonics) {
    std::ifstream input(mSettings.cityProbe);
    double lat=0,lon=0,cell=0;UINT side=0;std::string extra;
    if(!(input>>lat>>lon>>side>>cell) || (input>>extra) || !std::isfinite(lat) || !std::isfinite(lon)
       || !std::isfinite(cell) || std::abs(lat)>89.9 || std::abs(lon)>180 || side<3 || side>1025
       || !(side&1) || cell<.25 || cell>20)
        throw std::runtime_error("City terrain request expects latitude longitude odd-side[3,1025] cell-metres[.25,20].");
    const double a=lat*XM_PI/180.0,b=lon*XM_PI/180.0;
    const Vec3d up={cos(a)*cos(b),sin(a),cos(a)*sin(b)},east={-sin(b),0,cos(b)},north={-sin(a)*cos(b),cos(a),-sin(a)*sin(b)};
    const double values[12]={up.x*PlanetRadius,up.y*PlanetRadius,up.z*PlanetRadius,double(side),
                             east.x,east.y,east.z,cell,north.x,north.y,north.z,0};
    auto points=CreateBuffer(md3dDevice.Get(),256,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    void* mapped=nullptr;CD3DX12_RANGE none(0,0);Check(points->Map(0,&none,&mapped),"City probe map failed.");
    memcpy(mapped,values,sizeof(values));points->Unmap(0,nullptr);
    const UINT bytes=side*side*4;
    auto heights=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    auto readback=CreateBuffer(md3dDevice.Get(),bytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    auto shader=LoadShader(L"CityGround.cso");D3D12_COMPUTE_PIPELINE_STATE_DESC desc={};
    desc.pRootSignature=mComputeRootSignature.Get();desc.CS=CD3DX12_SHADER_BYTECODE(shader.Get());
    ComPtr<ID3D12PipelineState> pso;Check(md3dDevice->CreateComputePipelineState(&desc,IID_PPV_ARGS(&pso)),"City probe PSO failed.");
    Check(mCommandAllocator->Reset(),"City allocator reset failed.");Check(mCommandList->Reset(mCommandAllocator.Get(),pso.Get()),"City command reset failed.");
    ID3D12DescriptorHeap* heaps[]={mSrvHeap.Get()};mCommandList->SetDescriptorHeaps(1,heaps);
    mCommandList->SetComputeRootSignature(mComputeRootSignature.Get());
    mCommandList->SetComputeRootConstantBufferView(0,points->GetGPUVirtualAddress());
    mCommandList->SetComputeRootUnorderedAccessView(1,heights->GetGPUVirtualAddress());
    mCommandList->SetComputeRootDescriptorTable(2,tectonics);mCommandList->Dispatch((side*side+63)/64,1,1);
    auto barrier=CD3DX12_RESOURCE_BARRIER::Transition(heights.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    mCommandList->ResourceBarrier(1,&barrier);mCommandList->CopyResource(readback.Get(),heights.Get());
    Check(mCommandList->Close(),"City probe close failed.");ID3D12CommandList* lists[]={mCommandList.Get()};
    mCommandQueue->ExecuteCommandLists(1,lists);WaitForPreviousFrame();
    CD3DX12_RANGE range(0,bytes);Check(readback->Map(0,&range,&mapped),"City readback map failed.");
    std::ofstream output(mSettings.cityProbe+L".bin",std::ios::binary);
    output.write("CITYGRD1",8);output.write(reinterpret_cast<const char*>(&side),4);
    output.write(reinterpret_cast<const char*>(&mSettings.seed),4);
    for(double v:{lat,lon,cell})output.write(reinterpret_cast<const char*>(&v),8);
    output.write(static_cast<const char*>(mapped),bytes);readback->Unmap(0,&none);
    if(!output)throw std::runtime_error("City terrain output write failed.");
}

XMFLOAT2 D3DApp::UpdateCityShelter(float wetness) {
    mWeatherVisuals.roofGrid={};
    if(!mCity.Ready() || NearMoon(mCamPos))return {};
    const Anchor k=AnchorOf(mCity);
    const Vec3d up=Normalize(mCamPos);
    if(Dot(up,k.up)<.9999)return {};
    const double r=mCity.Radius();
    const XMFLOAT3 eye={float(Dot(up,k.east)*r),float(Dot(up,k.north)*r),float(Length(mCamPos)-r)};
    const auto shelter=mCity.UpdateWeather(eye,wetness);
    mWeatherVisuals.roofGrid=mCity.RoofGrid();
    return shelter;
}

void D3DApp::UpdateCityDoors(float dt) {
    if (mCity.Ready()) mCity.AdvanceDoors(dt);
    if (mMoonCity.Ready()) mMoonCity.AdvanceDoors(dt);
    mSeatAvailable=false;
    mDoorCity = nullptr;
    mDoorState = UINT(-1);
    mDoorTargetOpen = false;
    mDoorSliding = false;
    if (mView != View::Walk) return;
    Vec3d centre;
    City* city = CityAt(mCamPos, centre);
    if (!city) return;
    const Anchor k = AnchorOf(*city);
    if (Dot(Normalize(mCamPos - centre), k.up) < 0.9999) return;
    const double radius = city->Radius();
    const Vec3d origin = centre + k.up * radius;
    const Vec3d offset = mCamPos - origin;
    const XMFLOAT3 camera = { float(Dot(offset, k.east)), float(Dot(offset, k.north)), float(Dot(offset, k.up)) };
    const XMFLOAT3 forward = { float(Dot(mCamForward, k.east)), float(Dot(mCamForward, k.north)), float(Dot(mCamForward, k.up)) };
    if(mSeated||mSeatBlend>0)return;
    const City::DoorQuery q = city->FindDoor(camera, forward);
    if (!q.found) {
        if(city!=&mCity || !mWalker.grounded || !mWalkPatchValid || mWalker.eye<Walker::Eye-.05)return;
        const Vec3d base=(Normalize(mWalkFoot-centre)-k.up)*radius;
        const auto seat=city->FindSeat(Dot(base,k.east),Dot(base,k.north),mWalker.elevation,forward);
        if(!seat.found)return;
        Vec3d east,north,up;
        mSeatAvailable=CityPoint(-1,seat.eye.x,seat.eye.y,seat.eye.z,mSeatEye,east,north,up);
        mSeatForward=east*seat.forward.x+north*seat.forward.y;
        return;
    }
    mDoorCity = city;
    mDoorState = q.stateIndex;
    mDoorTargetOpen = q.targetOpen;
    mDoorSliding = q.sliding;
    const double bend = (double(q.pos.x) * q.pos.x + double(q.pos.y) * q.pos.y) / (2.0 * radius);
    mDoorWorldPos = centre + k.up * (radius + double(q.pos.z) - bend) + k.east * double(q.pos.x) + k.north * double(q.pos.y);
}

bool D3DApp::ToggleSeat() {
    if(mSeated){mSeated=false;return true;}
    if(!mSeatAvailable||!mWalker.grounded||mSeatBlend>0)return false;
    const Vec3d up=SurfaceUp(mWalkFoot);
    mSeatYaw=std::atan2(Dot(Cross(mCamForward,mSeatForward),up),
                        Dot(mCamForward,mSeatForward)-Dot(mCamForward,up)*Dot(mSeatForward,up));
    mSeated=true;mSeatAvailable=mWalkJump=false;
    mWalker.vx=mWalker.vy=mWalker.vertical=0;
    mWalkVelocity={};
    return true;
}

bool D3DApp::ToggleNearbyDoor() {
    if (mView != View::Walk || !mDoorCity || mDoorState == UINT(-1)) return false;
    const bool nowOpen = mDoorCity->ToggleDoor(mDoorState);
    mDoorTargetOpen = nowOpen;
    if (mAudioReady && !mSettings.Automated()) {
        const double at[] = { mDoorWorldPos.x, mDoorWorldPos.y, mDoorWorldPos.z };
        mAudio.Door(nowOpen, mDoorSliding, at);
    }
    return true;
}
