// Support for animated pedestrians and passengers. glTF +X left, +Y up, +Z forward.
#include "CharactersInternal.h"
#include "V9Footsteps.h"

using namespace CharactersDetail;
using namespace DirectX;
using namespace ozz::math;

void Characters::PrepareSoles(Model& m,const std::vector<RestVertex>& vertices) {
    // A heel can be weighted mostly to the shin. Keep the four influences
    // of the lowest vertex of each sole cell, including the toe box.
    for(int side=0;side<2;++side){
        auto& sole=m.soles[side];
        const int foot=side?m.legs.footR:m.legs.footL;
        const auto joint=std::find(m.meshToOzz.begin(),m.meshToOzz.end(),foot);
        if(foot<0 || joint==m.meshToOzz.end())continue;
        sole.foot=int(joint-m.meshToOzz.begin());
        const auto bind=Invert(LoadColumnMajor(m.invBind[sole.foot].c));
        SimdFloat4 pos,rot,scale;
        if(!ToAffine(bind,&pos,&rot,&scale))continue;
        XMStoreFloat4(&sole.bind,rot);
        const auto toe=std::find(mJointNames.begin(),mJointNames.end(),side?"mixamorig:RightToeBase":"mixamorig:LeftToeBase");
        if(toe!=mJointNames.end()){
            const int k=int(toe-mJointNames.begin());
            const auto local=LoadColumnMajor(m.invBind[sole.foot].c)*Invert(LoadColumnMajor(m.invBind[k].c));
            if(m.skeleton->joint_parents()[m.meshToOzz[k]]==foot && ToAffine(local,&pos,&rot,&scale)){
                sole.toe=k;
                XMStoreFloat4(&sole.toeLocal,rot);
            }
        }
        auto boot=[&](const RestVertex& v){return v.pos[1]<m.lo.y+.055f && (v.pos[0]<0)==bool(side);};
        float minX=1e6f,minZ=1e6f,maxX=-1e6f,maxZ=-1e6f;
        for(uint32_t j=0;j<m.vertexCount;++j){
            const auto& v=vertices[m.firstVertex+j];
            if(!boot(v))continue;
            minX=std::min(minX,v.pos[0]);maxX=std::max(maxX,v.pos[0]);
            minZ=std::min(minZ,v.pos[2]);maxZ=std::max(maxZ,v.pos[2]);
        }
        sole.middle=minZ+.44f*(maxZ-minZ);
        constexpr int columns=8,rows=16;
        const RestVertex* bins[columns*rows]={};
        for(uint32_t j=0;j<m.vertexCount;++j){
            const auto& v=vertices[m.firstVertex+j];
            if(!boot(v))continue;
            const int x=std::min(columns-1,int(columns*(v.pos[0]-minX)/std::max(maxX-minX,.001f)));
            const int z=std::min(rows-1,int(rows*(v.pos[2]-minZ)/std::max(maxZ-minZ,.001f)));
            auto& bin=bins[columns*z+x];
            if(!bin||v.pos[1]<bin->pos[1])bin=&v;
        }
        for(const auto* v:bins)if(v)sole.samples.push_back(*v);
    }
}

// Evaluate just the sole cells with the same dual quaternion blend as CharacterSkin.
// Cache each contributing joint once per pose. A shoe usually touches three.
Characters::Footprint Characters::MeasureSole(const Model& m,int side,double yaw,const Support* deck) const {
    const auto& sole=m.soles[side];
    struct Joint { XMVECTOR r,d; };
    Joint skin[256];
    bool ready[256]={};
    auto bone=[&](int k)->const Joint&{
        if(!ready[k]){
            const auto mat=mImpl->models[m.meshToOzz[k]]*LoadColumnMajor(m.invBind[k].c);
            float c[16];
            StoreColumnMajor(mat,c);
            auto& j=skin[k];
            j.r=BoneRotation(c);
            j.d=XMVectorScale(XMQuaternionMultiply(j.r,XMVectorSetW(mat.cols[3],0)),.5f);
            ready[k]=true;
        }
        return skin[k];
    };
    Footprint patch;
    patch.heel.y=patch.ball.y=patch.edge=1.e6f;
    const float ca=float(std::cos(yaw)),sa=float(std::sin(yaw));
    for(const auto& v:sole.samples){
        const int lead=int(std::max_element(v.weights,v.weights+4)-v.weights);
        const auto ref=bone(v.joints[lead]).r;
        auto r=XMVectorZero(),d=XMVectorZero();
        for(int i=0;i<4;++i){
            if(v.weights[i]<=0)continue;
            const auto& joint=bone(v.joints[i]);
            const float w=XMVectorGetX(XMVector4Dot(ref,joint.r))<0?-v.weights[i]:v.weights[i];
            r=XMVectorAdd(r,XMVectorScale(joint.r,w));
            d=XMVectorAdd(d,XMVectorScale(joint.d,w));
        }
        const auto scale=XMVector4ReciprocalLength(r);
        r=XMVectorMultiply(r,scale);
        // The parallel component of d contributes only to the discarded w.
        const auto move=XMQuaternionMultiply(XMQuaternionConjugate(r),XMVectorMultiply(d,scale));
        const auto point=XMVector3Rotate(XMVectorSet(v.pos[0],v.pos[1],v.pos[2],0),r);
        XMFLOAT3 p;
        XMStoreFloat3(&p,XMVectorAdd(point,XMVectorScale(move,2)));
        auto& contact=v.pos[2]<sole.middle?patch.heel:patch.ball;
        if(p.y<contact.y)contact=p;
        const float aft=p.x*ca+p.z*sa;
        patch.edge=std::min(patch.edge,aft);
        if(deck)patch.deckLimit=std::max(patch.deckLimit,V9Footsteps::Floor(deck->aft+aft)-p.y);
    }
    patch.bottom=std::min(patch.heel.y,patch.ball.y);
    return patch;
}

// Rebuild the foot from its own bind axes. Retargeted ankle and toe tracks
// can otherwise cancel each other only at the toe box.
void Characters::Impl::LevelBoot(const Model& m,int side,float heading,float pitch,float weight) {
    const auto& sole=m.soles[side];
    if(sole.samples.empty())return;
    if(sole.toe>=0){
        SimdQuaternion local;
        local.xyzw=XMLoadFloat4(&sole.toeLocal);
        MultiplySoaQuaternion(locals,m.meshToOzz[sole.toe],local,true,weight);
    }
    const int foot=m.meshToOzz[sole.foot];
    SimdFloat4 translation,prior,s;
    if(!ToAffine(models[foot],&translation,&prior,&s))return;
    const auto flat=XMQuaternionMultiply(XMLoadFloat4(&sole.bind),XMQuaternionRotationRollPitchYaw(pitch,heading,0));
    SimdQuaternion correction;
    correction.xyzw=XMQuaternionMultiply(flat,XMQuaternionConjugate(prior));
    MultiplySoaQuaternion(locals,foot,correction,false,weight);
}

double Characters::PlaceFeet(const Actor& actor,const Support& support) {
    const auto& m=mModels[actor.model];
    const auto& rig=m.legs;
    const double scale=actor.tint.w;
    const double weight=1.-V9Footsteps::Ease(actor.sitBlend);
    if(weight<=0 || scale<.1 || rig.pelvis<0 || rig.thighL<0 || rig.calfL<0 || rig.thighR<0 || rig.calfR<0
       || m.soles[0].samples.empty() || m.soles[1].samples.empty())return support.base;

    auto& p=*mImpl;
    auto update=[&](){
        ozz::animation::LocalToModelJob job;
        job.skeleton=m.skeleton.get();
        job.input=ozz::make_span(p.locals);
        job.output=ozz::make_span(p.models);
        job.Run();
    };
    const double ca=std::cos(support.yaw),sa=std::sin(support.yaw);
    const double stairs=support.stairs;
    const double reference=support.base+stairs*(V9Footsteps::Root(support.aft,support.descending)-support.base);
    const double clock=V9Footsteps::Clock(support.aft,support.descending);
    auto mix=[](double a,double b,double t){return a+(b-a)*t;};
    // Retargeted upper bodies can lean behind both heels. Bring the shoulder
    // line over the hips, with a forward bias on ascent. Let the neck retain
    // most of the clip's gaze and keep the original gesture and lateral sway.
    if(m.spine>=0 && m.neck>=0){
        const auto hip=JointPoint(p.models[rig.pelvis]),neck=JointPoint(p.models[m.neck]);
        const double pitch=std::atan2(neck.z-hip.z,neck.y-hip.y);
        const double target=.025+.035*actor.walkWeight+stairs*(support.descending?.015:.15);
        const double bend=weight*ClampD((target-pitch)*.84,-.12,.42);
        auto lean=[&](int joint,double angle){
            const auto local=Normalize3(TransformVector(Invert(p.models[joint]),simd_float4::x_axis()));
            MultiplySoaQuaternion(p.locals,joint,SimdQuaternion::FromAxisAngle(local,simd_float4::Load1(float(angle))));
        };
        lean(m.spine,bend);
        lean(m.neck,-.72*bend);
    }
    BodyChain legs[2]={{rig.thighL,rig.calfL,rig.footL},{rig.thighR,rig.calfR,rig.footR}};
    struct Goal {
        double heading=0, lift=0, roll=0, reach=0;
        XMFLOAT3 ankle{}, hip{};
    } goals[2];
    for(int i=0;i<2;++i){
        auto& goal=goals[i];
        const auto& leg=legs[i];
        const auto& sole=m.soles[i];
        goal.ankle=JointPoint(p.models[leg.end]);
        goal.hip=JointPoint(p.models[leg.start]);
        const auto knee=JointPoint(p.models[leg.mid]);
        auto distance=[](const XMFLOAT3& a,const XMFLOAT3& b){
            return XMVectorGetX(XMVector3Length(XMVectorSubtract(XMLoadFloat3(&a),XMLoadFloat3(&b))));
        };
        goal.reach=distance(goal.hip,knee)+distance(knee,goal.ankle)-.004;
        const auto skin=p.models[leg.end]*LoadColumnMajor(m.invBind[sole.foot].c);
        goal.heading=std::atan2(-GetZ(skin.cols[0]),GetX(skin.cols[0]))*(1.-stairs);
        // Retain the authored swing and take-off roll on level ground.
        const double swing=std::max(0.,V9Footsteps::Phase(2.*(actor.walkCycle-.17),i)-1.);
        const double walking=V9Footsteps::Ease(actor.walkWeight)*(1.-stairs);
        goal.lift=walking*(.085*std::sin(XM_PI*swing)+std::max(0.,double(goal.ankle.y)-.10)*.35);
        goal.roll=walking*std::sin(XM_PI*swing)*(.55-.8*swing);
        p.LevelBoot(m,i,float(goal.heading),0,float(weight));
    }
    update();

    // A continuous surface may rise under the heel or the ball. Compare the
    // two soles in the receiver frame. A discrete riser belongs to Step.
    auto sample=[&](const XMFLOAT3& v){
        return support.floor(scale*(v.z*ca-v.x*sa),scale*(v.x*ca+v.z*sa));
    };
    // Fit heel and ball to one support, then solve the ankle and re-measure
    // after the shin moves. A planted foot must never average adjacent steps.
    double base=0;
    for(int pass=0;pass<2;++pass){
        for(int i=0;i<2;++i){
            const auto patch=MeasureSole(m,i,support.yaw);
            const auto& g=goals[i];
            const auto& a=patch.heel;
            const auto& b=patch.ball;
            const double span=(b.z-a.z)*std::cos(g.heading)+(b.x-a.x)*std::sin(g.heading);
            if(span<.035 || span>.45)continue;
            const double rise=stairs>=1.?0.:(sample(b)-sample(a))/scale;
            const double slope=std::abs(rise)<.075?std::atan2(rise,span):0.;
            const double error=std::atan2(b.y-a.y,span)+g.roll-(1.-stairs)*slope;
            const auto axis=simd_float4::Load(float(std::cos(g.heading)),0,float(-std::sin(g.heading)),0);
            const auto local=Normalize3(TransformVector(Invert(p.models[legs[i].end]),axis));
            const auto angle=simd_float4::Load1(float(ClampD(error,-.32,.32)*weight));
            MultiplySoaQuaternion(p.locals,legs[i].end,SimdQuaternion::FromAxisAngle(local,angle));
        }
        update();
        double ceiling=1.e6;
        for(int i=0;i<2;++i){
            auto& leg=legs[i];
            auto& g=goals[i];
            // Across the rounded hinge, any part of the boot can touch the
            // deck before the ankle does. Test its envelope after the solve.
            const bool hinge=actor.isSequence && support.aft>1.8 && support.aft<3.95 && stairs<1.;
            const auto patch=MeasureSole(m,i,support.yaw,hinge?&support:nullptr);
            const auto current=JointPoint(p.models[leg.end]);
            const auto& ankle=g.ankle;
            const double x=scale*(ankle.z*ca-ankle.x*sa),y=scale*(ankle.x*ca+ankle.z*sa);
            const auto step=V9Footsteps::Step(clock,i,support.descending);
            const double edgeToAnkle=current.x*ca+current.z*sa-patch.edge;
            const double aft=(step.y-support.aft)/scale+edgeToAnkle;
            const double lateral=(i?-.099:.099)/scale;
            const double forward=(aft-lateral*ca)/(std::abs(sa)>.8?sa:1.);
            leg.target.x=float(mix(ankle.x,lateral,stairs));
            leg.target.z=float(mix(ankle.z,forward,stairs));
            double surface=step.z;
            if(stairs<1.){
                const double heel=sample(patch.heel),ball=sample(patch.ball);
                surface=std::abs(heel-ball)<.075 ?
                    std::max(heel-(patch.heel.y-patch.bottom)*scale,ball-(patch.ball.y-patch.bottom)*scale):
                    support.floor(x,mix(y,step.y-support.aft,stairs));
            }
            const double floor=std::max(patch.deckLimit+scale*patch.bottom,
                                        mix(surface+scale*g.lift,step.z+.002,stairs));
            leg.target.y=float(mix(ankle.y,(floor-reference)/scale+current.y-patch.bottom,weight));
            // Lower the hips only as far as the longer reach requires.
            const double dx=leg.target.x-g.hip.x,dz=leg.target.z-g.hip.z;
            const double dy=std::sqrt(std::max(0.,g.reach*g.reach-dx*dx-dz*dz));
            ceiling=std::min(ceiling,leg.target.y-g.hip.y+dy);
        }
        base=std::min(0.,ceiling)*weight;
        for(int i=0;i<2;++i){
            auto& leg=legs[i];
            leg.target.y-=float(base);
            const float out=float(mix(.16,.06,stairs));
            leg.Solve(p.locals,p.models,{i?-out:out,0,1},1.f,false,1.f);
        }
        update();
        for(auto& leg:legs)leg.Orient(p.locals,p.models[leg.end]);
        update();
    }
    return reference+scale*base;
}

// Build a bounded set from the final posed skeleton, including the owner's
// boots. The contact pass can still see an occluder just outside the image.
void Characters::AddContacts(const Model& m,FXMMATRIX model) {
    const auto& rig=m.legs;
    const float scale=XMVectorGetX(XMVector3Length(model.r[1]));
    if(scale<.1f || rig.pelvis<0 || rig.calfL<0 || rig.calfR<0 ||
       m.soles[0].samples.empty() || m.soles[1].samples.empty())return;
    auto joint=[&](int k){return XMVector3TransformCoord(mImpl->models[k].cols[3],model);};
    const auto hip=joint(rig.pelvis);
    const float d=XMVectorGetX(XMVector3LengthSq(hip));
    if(d>=18.f*18.f)return;
    unsigned slot=mContacts.info.x;
    if(slot==MaxContacts){
        slot=unsigned(std::max_element(mContactDistance,mContactDistance+MaxContacts)-mContactDistance);
        if(d>=mContactDistance[slot])return;
    }else ++mContacts.info.x;
    mContactDistance[slot]=d;
    auto& out=mContacts.joints[slot];
    XMStoreFloat4(out,XMVectorSetW(hip,.17f*scale));
    const auto chest=XMVectorAdd(hip,XMVectorScale(model.r[1],.36f));
    XMStoreFloat4(out+1,XMVectorSetW(chest,.18f*scale));
    for(int i=0;i<2;++i){
        auto* limb=out+2+3*i;
        const auto knee=joint(i?rig.calfR:rig.calfL);
        XMStoreFloat4(limb,XMVectorSetW(knee,.082f*scale));
        const auto sole=MeasureSole(m,i,0);
        const auto ankle=mImpl->models[i?rig.footR:rig.footL].cols[3];
        const auto foot=mImpl->models[i?rig.footR:rig.footL]*LoadColumnMajor(m.invBind[m.soles[i].foot].c);
        auto end=[&](float offset,float h){
            const auto v=XMVectorAdd(ankle,XMVectorScale(foot.cols[2],offset));
            const auto centre=XMVector3TransformCoord(XMVectorSetY(v,h+.051f),model);
            return XMVectorSetW(centre,.061f*scale);
        };
        XMStoreFloat4(limb+1,end(-.009f,sole.heel.y));
        XMStoreFloat4(limb+2,end(.121f,sole.ball.y));
    }
}
