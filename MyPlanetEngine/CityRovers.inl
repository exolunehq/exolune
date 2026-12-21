#include "RoverMesh.h"
#include "RoverBoarding.h"
#include <map>

// The bank owns the parking positions. Mobile vehicles participate in the
// existing city batches, glass, depth, contact queries and shadow cascades.
void City::BuildRovers(std::vector<Vertex>& vertices,std::vector<UINT>& indices,
                       std::vector<XMFLOAT4>& materials) {
    auto entry=std::find_if(mModels.begin(),mModels.end(),[](const Model& m){return m.name=="lunar_rover";});
    if(entry==mModels.end())return;
    const UINT id=UINT(entry-mModels.begin());
    for(UINT i=0;i<mPlacements.size();++i) {
        auto& p=mPlacements[i];
        if(p.model!=id)continue;
        if(mRovers.size()==MaxRovers)throw std::runtime_error("Too many mobile rovers in this spaceport.");
        const auto q=p.instance.originYaw;
        RoverDynamics pose;
        // Alternate the fleet in the authored bay order. Keep the two
        // wheelbases distinct in rendering, collision and support queries.
        pose.scout=mRovers.size()%2==0;
        if(pose.scout)p.model=UINT(mModels.size());
        pose.x=q.x;pose.y=q.y;pose.z=q.z;pose.yaw=q.w;
        mRovers.push_back({i,pose,q});
        p.instance.detail.w=float(mRovers.size());
    }
    if(mRovers.empty())return;
    // Replace static render and collision proxies together, before the
    // furniture index and the walk surface cache are built.
    std::map<std::array<float,7>,UINT> palette;
    auto build=[&](Model& vehicle,bool scout){
        RoverDynamics bounds;
        bounds.scout=scout;
        vehicle.vehicle=true;
        const float width=float(RoverDynamics::HalfWidth);
        vehicle.lo={-float(bounds.Rear()),-width,0};
        vehicle.hi={float(bounds.Front()),width,float(RoverDynamics::Height)};
        vehicle.levels.clear();vehicle.props.clear();
        vehicle.walkTris.clear();vehicle.wallTris.clear();vehicle.contacts.clear();
        for(unsigned lod=0;lod<4;++lod){
            auto mesh=RoverMesh::Build(lod,scout);
            const UINT base=UINT(vertices.size()),first=UINT(indices.size());
            for(const auto& v:mesh.vertices){
                const std::array<float,7> finish={v.color[0],v.color[1],v.color[2],
                    v.roughness,v.metallic,v.emission,float(v.role)};
                auto material=palette.emplace(finish,UINT(materials.size()/3));
                if(material.second){
                    materials.emplace_back(v.color[0],v.color[1],v.color[2],1.f);
                    materials.emplace_back(v.roughness,v.metallic,v.emission,40.f+float(v.role));
                    materials.emplace_back(0.f,0.f,0.f,0.f);
                }
                if(v.part>=RoverParts)throw std::runtime_error("Invalid articulated rover part.");
                Vertex dst={};
                std::copy_n(v.pos,3,dst.p);std::copy_n(v.normal,3,dst.n);
                std::copy_n(v.uv,2,dst.uv);dst.uv2[0]=float(v.part);
                dst.material=float(material.first->second);dst.ambient=1;
                vertices.push_back(dst);
            }
            for(auto index:mesh.indices)indices.push_back(base+index);
            const UINT opaque=mesh.opaqueCount;
            vehicle.levels.push_back({first,opaque,first+opaque,UINT(mesh.indices.size())-opaque});
            mHasGlass|=opaque<mesh.indices.size();
        }
    };
    build(mModels[id],false);
    Model compact;
    compact.name="lunar_rover_scout";
    build(compact,true);
    mModels.push_back(std::move(compact));
    mFloorFinishes.resize(mModels.size());
}

void City::RestoreParking(){
    mTrail={};
    for(size_t i=0;i<mRovers.size();++i){
        auto& r=mRovers[i];
        r.contact={};r.door=0;
        RoverDynamics pose;
        pose.scout=r.pose.scout;
        pose.x=r.parking.x;pose.y=r.parking.y;pose.z=r.parking.z;pose.yaw=r.parking.w;
        SetRover(i,pose);
    }
}

void City::SetRover(size_t index,const RoverDynamics& state){
    auto& r=mRovers.at(index);
    if(state.speed!=0)mTrail.Sample(r.contact,state);
    r.pose=state;
    auto& inst=mPlacements[r.placement].instance;
    inst.originYaw={float(state.x),float(state.y),float(state.z),float(state.yaw)};
    inst.propLight={float(state.speed),float(state.steer),float(state.pitch),0};
}

void City::UpdateRoverParts(){
    // The usual placement applies heading and translation after articulation.
    for(size_t i=0;i<mRovers.size();++i){
        const auto& s=mRovers[i].pose;
        auto& matrices=mFrame->roverParts[i];
        const auto body=XMMatrixRotationX(float(s.roll))*XMMatrixRotationY(float(-s.pitch));
        XMStoreFloat4x4(&matrices[0],XMMatrixTranspose(body));
        for(size_t j=0;j<s.wheels.size();++j){
            const auto& wheel=s.wheels[j];
            const float x=float(s.Axle(j/2)),y=float(j%2?-s.HalfTrack:s.HalfTrack),z=float(s.WheelRadius);
            const auto rotate=XMMatrixRotationY(float(wheel.spin))*XMMatrixRotationZ(float(wheel.steer));
            const auto suspension=XMMatrixTranslation(0,0,float(wheel.travel))*body;
            const auto rolling=XMMatrixTranslation(-x,-y,-z)*rotate*XMMatrixTranslation(x,y,z);
            XMStoreFloat4x4(&matrices[1+j],XMMatrixTranspose(rolling*suspension));
            XMStoreFloat4x4(&matrices[7+j],XMMatrixTranspose(suspension));
            const auto pitch=XMMatrixRotationY(float(RoverMesh::ShockAngle(wheel.travel)-RoverMesh::ShockAngle(0.)));
            auto pin=[&](size_t k,float px,float pz,FXMMATRIX root){
                auto local=XMMatrixTranslation(-px,0,-pz)*pitch*XMMatrixTranslation(px,0,pz);
                XMStoreFloat4x4(&matrices[k+j],XMMatrixTranspose(local*root));
            };
            pin(RoverMesh::FirstRod,x+float(RoverMesh::ShockLower),z,suspension);
            pin(RoverMesh::FirstBarrel,x+float(RoverMesh::ShockUpper),float(RoverMesh::ShockTop),body);
        }
        const auto& c=RoverMesh::SteeringCentre;
        const auto& a=RoverMesh::SteeringAxis;
        const auto turn=XMMatrixRotationAxis(XMVectorSet(a[0],a[1],a[2],0),float(s.steer*RoverMesh::SteeringTurn));
        const auto steering=XMMatrixTranslation(-c[0],-c[1],-c[2])*turn*XMMatrixTranslation(c[0],c[1],c[2]);
        XMStoreFloat4x4(&matrices[RoverMesh::Steering],XMMatrixTranspose(steering*body));
        static_assert(RoverMesh::PartCount==RoverParts,"Update the shared city transform layout");
        const auto d=RoverBoarding::DoorOffset(mRovers[i].door);
        const auto hatch=XMMatrixTranslation(float(d.x),float(d.y),float(d.z));
        XMStoreFloat4x4(&matrices[RoverMesh::Door],XMMatrixTranspose(hatch*body));
        const auto ladder=RoverBoarding::Ladder(mRovers[i].door);
        auto hinge=[&](unsigned part,unsigned k,Vec3d to,double angle){
            const auto from=RoverBoarding::Pivot(k);
            const auto pivot=XMMatrixTranslation(0,-float(from.y),-float(from.z));
            const auto move=XMMatrixTranslation(0,float(to.y),float(to.z));
            XMStoreFloat4x4(&matrices[part],XMMatrixTranspose(pivot*XMMatrixRotationX(float(angle))*move*body));
        };
        hinge(RoverMesh::Steps,2,ladder.top,0);
        hinge(RoverMesh::MidStep,1,ladder.middle,0);
        hinge(RoverMesh::LowStep,0,ladder.bottom,0);
        hinge(RoverMesh::UpperArm,2,ladder.top,ladder.upperAngle);
        hinge(RoverMesh::LowerArm,1,ladder.middle,ladder.lowerAngle);
    }
}

// Keep a summoned ship and the walking path to its stairs clear of the
// complete footprint of every active prop, including moving vehicles.
bool City::PickupOccupied(double x,double y,double radius) const {
    for(const auto& p:mPlacements){
        if(p.replaced)continue;
        const auto& model=mModels[p.model];
        if(Ground(model.name))continue;
        const auto& q=p.instance.originYaw;
        const double a=std::cos(q.w),b=std::sin(q.w);
        const double u=a*(x-q.x)+b*(y-q.y),v=a*(y-q.y)-b*(x-q.x);
        const double dx=u-std::max(double(model.lo.x),std::min(u,double(model.hi.x)));
        const double dy=v-std::max(double(model.lo.y),std::min(v,double(model.hi.y)));
        if(dx*dx+dy*dy<radius*radius)return true;
    }
    return false;
}

// Separating axes of the two oriented footprints. Use the complete swept
// vehicle at every physics step, including when turning beside a tall wall.
RoverDynamics::Contact City::RoverBlocked(size_t index,const RoverDynamics& pose) const {
    const auto own=mRovers.at(index).placement;
    for(UINT i=0;i<mPlacements.size();++i){
        if(i==own)continue;
        const auto& p=mPlacements[i];
        if(p.replaced)continue;
        const auto& model=mModels[p.model];
        const auto& q=p.instance.originYaw;
        if(Ground(model.name)||q.z+model.hi.z<pose.z+.23||q.z+model.lo.z>pose.z+pose.Height)continue;
        const double a=(model.hi.x-model.lo.x)*.5,b=(model.hi.y-model.lo.y)*.5;
        if(std::abs(q.x-pose.x)>a+b+4 || std::abs(q.y-pose.y)>a+b+4)continue;
        const double u=std::cos(q.w),v=std::sin(q.w);
        const double x=q.x+u*(model.lo.x+a)-v*(model.lo.y+b);
        const double y=q.y+v*(model.lo.x+a)+u*(model.lo.y+b);
        const auto contact=pose.HitBox(x,y,q.w,a,b);
        if(contact)return contact;
    }
    return false;
}
