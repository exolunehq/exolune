// Flight contact uses the existing end-of-frame fence. No synchronous query, terrain modification or spatial patch.
#include "D3DApp.h"
#include "GpuHelpers.h"
#include <algorithm>
#include <cstddef>
#include <cstring>

namespace {
    constexpr UINT ContactBytes=(FlightContact::MaxGroups+4+FlightContact::AheadCount)*sizeof(XMFLOAT4);
    FlightContact::Vec ContactVec(Vec3d p) { return {p.x,p.y,p.z}; }
}

D3DApp::FlightPose D3DApp::FlightPoseNow() const {
    return {mCamPos,mCamForward,mCamUp,mShipPos,mShipForward,mShipUp};
}
void D3DApp::SetFlightPose(const FlightPose& p) {
    mCamPos=p.camera;
    // A spherical free-camera contact constrains position, never the user's current look.
    if(mView!=View::Free) {mCamForward=p.forward;mCamUp=p.up;}
    mShipPos=p.ship; mShipForward=p.shipForward; mShipUp=p.shipUp;
}
void D3DApp::ResetFlightContact() {
    mFlightPending=mFlightQueued=false; mFlightRecovery=true; mFlightSlideNormal={};
}
void D3DApp::InitializeFlightContact() {
    if (mSettings.Automated() && std::none_of(mBatch.begin(),mBatch.end(),[](const BatchJob& job){return job.simulate;})) return;
    for (unsigned i=0;i<2;++i) {
        // The probe, then the city's earthworks: the contact meets the graded ground the terrain draws.
        mFlightPoints[i]=CreateBuffer(md3dDevice.Get(),(sizeof(FlightContact::Probe)+sizeof(CityGradeConstants)+255)&~size_t(255),
                                      D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
        mFlightContacts[i]=CreateBuffer(md3dDevice.Get(),ContactBytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
        mFlightReadback[i]=CreateBuffer(md3dDevice.Get(),ContactBytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    }
}

void D3DApp::PrepareFlightContact(const FlightPose& before) {
    MoonFlightContact(before);
    if(NearMoon(mCamPos) || NearMoon(before.camera)) {mFlightPending=mFlightQueued=false;return;}
    if (!mFlightPoints[0] || (mSettings.Automated() && !SimulatedRoute()) ||
        (mView==View::Walk && !CabinFlight()) || !mCine.empty()) return;
    mFlightBefore=before; mFlightAfter=FlightPoseNow(); mFlightView=mView;
    const bool ship=mView!=View::Free && !(mShip.HasTransportRig() && mTransport.GroundLocked());
    // The last contact's tangent carries sliding. Its influence ends after separation or a short tangential move;
    // the new corridor always tests the resulting movement against terrain again.
    const Vec3d at=mFlightSlideBody==1?before.ship:before.camera;
    if ((ship || mFlightSlideBody==0) && Length(mFlightSlideNormal)>0.5 && Dot(at-mFlightSlideOrigin,mFlightSlideNormal)<0.02
        && Length(at-mFlightSlideOrigin)<1.0) {
        Vec3d travel=(mFlightSlideBody==1?mFlightAfter.ship:mFlightAfter.camera)-at;
        const double into=Dot(travel,mFlightSlideNormal);
        if (into<0) {
            const Vec3d correction=mFlightSlideNormal*(-into);
            mFlightAfter.camera=mFlightAfter.camera+correction;
            if (ship) {
                mFlightAfter.ship=mFlightAfter.ship+correction;
                const double inward = Dot(mShipVelocity,mFlightSlideNormal);
                if (inward < 0) mShipVelocity=mShipVelocity-mFlightSlideNormal*inward;
            }
        }
    } else mFlightSlideNormal={};
    if (mFlightRecovery) mFlightAfter=before; // initialize the current location before accepting its first movement
    const Vec3d starts[2]={before.camera,before.ship};
    const Vec3d ends[2]={mFlightAfter.camera,mFlightAfter.ship};
    // A fixed sphere about the ship origin contains its offset model sphere at every intermediate attitude.
    // An endpoint centre displacement alone would not bound a curved or returning rotational path.
    const bool transport=ship && mShip.HasTransportRig();
    const double radii[2]={FlightContact::CameraRadius,double(mShip.EnvelopeRadius())+std::hypot(double(mShip.Profile().centreY),double(mShip.Profile().centreZ))};
    mFlightQueued=false;
    for (unsigned i=0;i<2;++i) {
        // The cockpit eye is inside the fixed hull envelope at every attitude. Chase and free eyes move outside it.
        const bool needed=i==0?(mView==View::Free || mView==View::Chase):ship;
        if (!needed) { mFlightActive[i]=false; continue; }
        // An accepted stationary sphere stays safe on the fixed terrain; looking around does not require new probes.
        // Chase still checks the eye if it moves around an otherwise stationary hull.
        const Vec3d travel=ends[i]-starts[i];
        const bool samplePads=i==1 && transport && TransportClearance()<600;
        const bool fitChanged=samplePads && (!mLandingSite.sampled ||
            Dot(before.shipUp,mFlightAfter.shipUp)<1.-1.e-10 ||
            Dot(before.shipForward,mFlightAfter.shipForward)<1.-1.e-10);
        if (!mFlightRecovery && Dot(travel,travel)==0.0 && !fitChanged) { mFlightActive[i]=false; continue; }
        double depth=radii[i];
        if (i==1 && transport && Length(starts[i])-PlanetRadius<FlightContact::MaximumHeight+100) {
            const Vec3d vertical=Normalize(starts[i]);
            depth=std::max(TransportDepth(before.shipForward,before.shipUp,vertical),
                           TransportDepth(mFlightAfter.shipForward,mFlightAfter.shipUp,vertical));
        }
        mFlightSpans[i]=FlightContact::Clip(ContactVec(starts[i]),ContactVec(ends[i]),radii[i],depth);
        mFlightActive[i]=mFlightSpans[i].active;
        if (mFlightActive[i]) {
            mFlightProbes[i]=FlightContact::PreparedCorridor(mFlightSpans[i],radii[i],depth);
            if (mFlightRecovery) {
                auto& probe=mFlightProbes[i];
                probe.count[2]=1;
                double offset=0.0;
                if (mFlightAcceptedView==mView && std::abs(mFlightSafeRadius[i]-radii[i])<1e-5 &&
                    std::abs(mFlightSafeDepth[i]-depth)<1e-5 &&
                    FlightContact::SameColumnAnchor(ContactVec(mFlightSafeCentre[i]),ContactVec(starts[i]),radii[i],offset)) {
                    probe.count[2]=2;
                    probe.along[3]=offset;
                }
            }
            if (samplePads && mFlightSpans[i].last==1) {
                for (unsigned pad=0; pad<3; ++pad) {
                    const Vec3d d=Normalize(TransportPad(pad, ends[i], mFlightAfter.shipForward, mFlightAfter.shipUp));
                    auto& out=mFlightProbes[i].padDirections[pad];
                    out[0]=d.x; out[1]=d.y; out[2]=d.z;
                }
                auto& probe=mFlightProbes[i];
                probe.padDirections[0][3]=1.;
                if (!mFlightRecovery && TransportLanding::Final(mLandingSite,before.ship,mFlightAfter.shipUp,
                        Normalize(before.ship),Length(mShipVelocity),TransportClearance(),
                        mTransport.position[TransportEquipment::Gear])) {
                    // The soles have their own measured stops. Sweep the
                    // articulated belly against the full triangle corridor
                    // in the foot plane, retaining its original plan width.
                    const auto n=mLandingSite.normal;
                    TransportEquipment belly=mTransport;
                    belly.position[TransportEquipment::Gear]=0.;
                    auto depthAt=[&](const FlightPose& pose){
                        return mShip.TransportDepth({float(Dot(Cross(pose.shipForward,pose.shipUp),n)),
                            -float(Dot(pose.shipForward,n)),float(Dot(pose.shipUp,n))},belly);
                    };
                    probe.across[3]=std::max(depthAt(before),depthAt(mFlightAfter));
                    const auto component=[&](const double* axis){return Dot(n,{axis[0],axis[1],axis[2]});};
                    probe.padDirections[0][3]=component(probe.up);
                    probe.padDirections[1][3]=component(probe.across);
                    probe.padDirections[2][3]=component(probe.along);
                }
            }
            // Reuse the terrain dispatch and the normal flight fence. The
            // look-ahead does not change the collision corridor or its hits.
            if(i==1 && !mFlightRecovery && mComputerPilot.requestedScan.points[0].distance>0.) {
                for(unsigned j=0;j<FlightContact::AheadCount;j++){
                    const auto& sample=mComputerPilot.requestedScan.points[j];
                    auto& out=mFlightProbes[i].aheadDirections[j];
                    out[0]=sample.up.x; out[1]=sample.up.y; out[2]=sample.up.z; out[3]=sample.distance;
                }
            }
            mFlightQueued=true;
        }
    }
    if (!mFlightQueued) { SetFlightPose(mFlightAfter); mFlightRecovery=false; return; }
    SetFlightPose(before);
}

void D3DApp::QueueFlightContact() {
    if (!mFlightQueued) return;
    mFlightQueued=false;
    if (!mFlightContactPSO) {
        const auto shader=LoadShader(L"FlightGround.cso");
        const auto terrain=LoadShader(L"FlightTerrain.cso");
        D3D12_COMPUTE_PIPELINE_STATE_DESC desc={}; desc.pRootSignature=mComputeRootSignature.Get();
        desc.CS=CD3DX12_SHADER_BYTECODE(terrain.Get());
        Check(md3dDevice->CreateComputePipelineState(&desc,IID_PPV_ARGS(&mFlightTerrainPSO)),"Flight terrain PSO failed.");
        CD3DX12_ROOT_PARAMETER params[3];
        params[0].InitAsConstantBufferView(0);
        params[1].InitAsUnorderedAccessView(0);
        params[2].InitAsShaderResourceView(0);
        mFlightContactRoot=CreateRootSignature(md3dDevice.Get(),CD3DX12_ROOT_SIGNATURE_DESC(3,params));
        desc.pRootSignature=mFlightContactRoot.Get();
        desc.CS=CD3DX12_SHADER_BYTECODE(shader.Get());
        Check(md3dDevice->CreateComputePipelineState(&desc,IID_PPV_ARGS(&mFlightContactPSO)),"Flight contact PSO failed.");
        mFlightSource=CreateBuffer(md3dDevice.Get(),FlightContact::MaxSourceEntries*sizeof(XMFLOAT4),D3D12_HEAP_TYPE_DEFAULT,
            D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    }
    ID3D12DescriptorHeap* heaps[]={mSrvHeap.Get()}; mCommandList->SetDescriptorHeaps(1,heaps);
    for (unsigned i=0;i<2;++i) if (mFlightActive[i]) {
        void* upload=nullptr; CD3DX12_RANGE noRead(0,0);
        Check(mFlightPoints[i]->Map(0,&noRead,&upload),"Flight contact points map failed.");
        std::memcpy(upload,&mFlightProbes[i],sizeof(mFlightProbes[i]));
        std::memcpy(static_cast<char*>(upload)+sizeof(mFlightProbes[i]),&mCityGrade,
                    mCityGrade.north.w>0.5f?sizeof(mCityGrade):offsetof(CityGradeConstants,pads));
        mFlightPoints[i]->Unmap(0,nullptr);
        mCommandList->SetComputeRootSignature(mComputeRootSignature.Get()); mCommandList->SetPipelineState(mFlightTerrainPSO.Get());
        mCommandList->SetComputeRootConstantBufferView(0,mFlightPoints[i]->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(1,mFlightSource->GetGPUVirtualAddress());
        mCommandList->SetComputeRootDescriptorTable(2,mWorldTectonics);
        mCommandList->Dispatch(mFlightProbes[i].SourceGroups(),1,1);
        auto sourceBarrier=CD3DX12_RESOURCE_BARRIER::Transition(mFlightSource.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        mCommandList->ResourceBarrier(1,&sourceBarrier);
        mCommandList->SetComputeRootSignature(mFlightContactRoot.Get()); mCommandList->SetPipelineState(mFlightContactPSO.Get());
        mCommandList->SetComputeRootConstantBufferView(0,mFlightPoints[i]->GetGPUVirtualAddress());
        mCommandList->SetComputeRootUnorderedAccessView(1,mFlightContacts[i]->GetGPUVirtualAddress());
        mCommandList->SetComputeRootShaderResourceView(2,mFlightSource->GetGPUVirtualAddress());
        mCommandList->Dispatch(mFlightProbes[i].RowGroups(),mFlightProbes[i].ColumnGroups(),1);
        sourceBarrier=CD3DX12_RESOURCE_BARRIER::Transition(mFlightSource.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        mCommandList->ResourceBarrier(1,&sourceBarrier);
        auto barrier=CD3DX12_RESOURCE_BARRIER::Transition(mFlightContacts[i].Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
        mCommandList->ResourceBarrier(1,&barrier); mCommandList->CopyResource(mFlightReadback[i].Get(),mFlightContacts[i].Get());
        barrier=CD3DX12_RESOURCE_BARRIER::Transition(mFlightContacts[i].Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        mCommandList->ResourceBarrier(1,&barrier);
    }
    mFlightPending=true;
}

void D3DApp::ReadFlightContact() {
    // Missing or discarded frames must not certify the old route.
    if(mComputerPilot.requestedScan.points[0].distance>0.)mComputerPilot.scan.valid=false;
    if (!mFlightPending) return;
    mFlightPending=false;
    if (mView!=mFlightView || (mView==View::Walk && !CabinFlight())) return;
    double fraction=1.0,certified=1.0,cameraGround=mGroundHeight;
    FlightContact::AirInterval recovery={-1e20,1e20};
    double exterior=-1e20;
    bool retainedLayer=false,restoreAccepted=false;
    Vec3d normal={}; unsigned body=0; bool valid=true;
    for (unsigned i=0;i<2;++i) if (mFlightActive[i]) {
        const auto& span=mFlightSpans[i];
        certified=std::min(certified,span.certified);
        if (span.sea<fraction) {
            fraction=span.sea; normal={span.seaNormal.x,span.seaNormal.y,span.seaNormal.z}; body=i;
        }
        XMFLOAT4* values=nullptr; CD3DX12_RANGE read(0,ContactBytes),noWrite(0,0);
        Check(mFlightReadback[i]->Map(0,&read,reinterpret_cast<void**>(&values)),"Flight contact read failed.");
        FlightContact::ColumnReduction column;
        for (unsigned group=0;group<mFlightProbes[i].Groups();++group) {
            const XMFLOAT4 hit=values[group];
            if (mFlightRecovery) {
                if (!column.Add(hit.x,hit.y,hit.z,hit.w)) valid=false;
                continue;
            }
            if (!std::isfinite(hit.x) || hit.x<0) { valid=false; continue; }
            if (hit.x<=1 && span.Fraction(hit.x)<fraction) {
                fraction=span.Fraction(hit.x); const auto n=mFlightProbes[i].WorldNormal(hit.y,hit.z,hit.w);
                normal={n.x,n.y,n.z}; body=i;
            }
        }
        const XMFLOAT4 support=values[FlightContact::MaxGroups];
        if(i==1 && mFlightProbes[i].aheadDirections[0][3]>0. && mComputerPilot.requestedScan.points[0].distance>0.) {
            auto& scan=mComputerPilot.scan;
            scan.valid=true;
            for(unsigned j=0;j<FlightContact::AheadCount;j++){
                const auto h=values[FlightContact::MaxGroups+4+j];
                const auto& d=mFlightProbes[i].aheadDirections[j];
                if(!std::isfinite(h.x) || !std::isfinite(h.y)){scan.valid=false; break;}
                scan.points[j]={{d[0],d[1],d[2]},d[3],std::max(h.x,h.y)};
            }
        }
        valid=valid&&std::isfinite(support.x)&&std::isfinite(support.y)&&std::isfinite(support.z)&&std::isfinite(support.w);
        if (mFlightRecovery) {
            FlightContact::AirInterval layer={0};
            const bool anchored=mFlightProbes[i].count[2]==2;
            retainedLayer=retainedLayer || anchored;
            if (!column.Interval(anchored,layer)) {
                if (anchored) restoreAccepted=true;
                valid=false;
            }
            recovery.floor=std::max(recovery.floor,layer.floor);
            recovery.ceiling=std::min(recovery.ceiling,layer.ceiling);
            exterior=std::max(exterior,column.exterior);
        }
        if (i==0 && (mFlightRecovery || span.last==1)) cameraGround=mFlightRecovery?support.y:support.z;
        if (i==1 && mShip.HasTransportRig() && valid && (mFlightRecovery || span.last==1)) {
            mTransportGround=std::max(0.0f,mFlightRecovery ? support.y : support.z);
            mTransportGroundKnown=true;
            if (mFlightProbes[i].padDirections[0][3]>0) {
                Vec3d points[3];
                bool dry=true;
                for (unsigned pad=0; pad<3; ++pad) {
                    const auto h=values[FlightContact::MaxGroups+1+pad];
                    const auto& d=mFlightProbes[i].padDirections[pad];
                    dry = dry && std::isfinite(h.x) && h.x > h.y+.02f;
                    points[pad]=Vec3d{d[0],d[1],d[2]}*(PlanetRadius+h.x);
                }
                mLandingSite=SiteFromPads(points,dry,Normalize(mFlightAfter.ship));
            }
            if (mView!=View::Chase) cameraGround=mTransportGround;
        }
        mFlightReadback[i]->Unmap(0,&noWrite);
    }
    if (restoreAccepted) { SetFlightPose(mFlightLastAccepted); mFlightRecovery=false; return; }
    if (!valid) { SetFlightPose(mFlightBefore); mFlightRecovery=true; return; }
    auto remember=[&](const FlightPose& accepted) {
        mFlightLastAccepted=accepted; mFlightAcceptedView=mView;
        for (unsigned i=0;i<2;++i) if (mFlightActive[i]) {
            mFlightSafeCentre[i]=i==0 ? accepted.camera : accepted.ship;
            mFlightSafeRadius[i]=mFlightProbes[i].shape[1];
            mFlightSafeDepth[i]=mFlightProbes[i].across[3];
        }
    };
    if (mFlightRecovery) {
        FlightPose pose=mFlightBefore;
        // Camera and attached hull must accept the same shift. On a fresh
        // teleport with disjoint layers the common exterior is always reachable.
        if (recovery.floor>recovery.ceiling) {
            if (retainedLayer && mFlightAcceptedView==mView) {
                SetFlightPose(mFlightLastAccepted);
                mFlightRecovery=false;
                return;
            }
            recovery={exterior};
        }
        const double offset=recovery.Recover(0.0);
        if (offset!=0.0) {
            const Vec3d lift=Normalize(pose.camera)*offset;
            pose.camera=pose.camera+lift;
            if (mView!=View::Free && !(mShip.HasTransportRig() && mTransport.GroundLocked())) pose.ship=pose.ship+lift;
        }
        SetFlightPose(pose);
        remember(pose);
        mFlightRecovery=false; mGroundHeight=std::max(cameraGround,0.0); return;
    }
    FlightPose accepted=mFlightAfter;
    if (fraction<1.0 && fraction<=certified) {
        const Vec3d travel=(body==1?mFlightAfter.ship-mFlightBefore.ship:mFlightAfter.camera-mFlightBefore.camera);
        fraction=std::max(0.0,fraction-0.002/std::max(Length(travel),0.002));
        accepted.camera=mFlightBefore.camera+(mFlightAfter.camera-mFlightBefore.camera)*fraction;
        if (!(mShip.HasTransportRig() && mTransport.GroundLocked()))
            accepted.ship=mFlightBefore.ship+(mFlightAfter.ship-mFlightBefore.ship)*fraction;
        const double into=Dot(mShipVelocity,normal);
        if (into<0 && mView!=View::Free && !(mShip.HasTransportRig() && mTransport.GroundLocked())) {
            mShipVelocity=mShipVelocity-normal*into;
            if (body==1) mShipContactImpulse=mShipContactImpulse-normal*into;
        }
        mFlightSlideNormal=normal; mFlightSlideOrigin=body==1?accepted.ship:accepted.camera; mFlightSlideBody=body;
    } else if (certified<1.0) {
        accepted.camera=mFlightBefore.camera+(mFlightAfter.camera-mFlightBefore.camera)*certified;
        if (!(mShip.HasTransportRig() && mTransport.GroundLocked()))
            accepted.ship=mFlightBefore.ship+(mFlightAfter.ship-mFlightBefore.ship)*certified;
    } else mGroundHeight=std::max(cameraGround,0.0);
    // Keep the eye attached to the cockpit when translation stops; the fixed hull envelope already bounds its arc.
    if (mView==View::Cockpit || mView==View::Bare)
        accepted.camera=accepted.ship+(mFlightAfter.camera-mFlightAfter.ship);
    SetFlightPose(accepted);
    remember(accepted);
    if (mView==View::Chase) {
        mChaseOffset=mCamPos-mShipPos;
        mCamForward=Normalize(mShipPos+mShipForward*2.0-mCamPos);
    }
}
