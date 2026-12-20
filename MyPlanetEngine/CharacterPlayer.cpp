// First-person character. Share the authored skeleton, skinning, lighting,
// motion vectors and shadow with the crowd. The walker owns the camera.
#include "CharactersInternal.h"
#include "RoverMeshLayout.h"
#include <algorithm>
#include <cmath>

using namespace DirectX;
using namespace CharactersDetail;

namespace {
// Vehicle forward / left / up become the seated actor's left / up / forward.
Vec3d RoverAxes(const float (&v)[3]) {
    return {v[1],v[2],v[0]};
}

PilotContact RoverContact(int side, double steering, double pelvis, bool pedal) {
    using namespace RoverMesh;
    const Vec3d hip=RoverAxes(SeatBase)+Vec3d{0,pelvis,0};
    const double sign=side?-1.:1.;
    if(pedal){
        const auto tread=RoverAxes(PedalCentre)+Vec3d{sign*PedalSpacing,0,0};
        // Register the lowest skinned tread, including the asymmetric heel.
        const auto normal=RoverAxes(PedalNormal);
        return {tread-hip+normal*(side?.0024:0.),RoverAxes(PedalUp),normal};
    }
    const auto axis=Normalize(RoverAxes(SteeringAxis));
    const auto port=Rotate({1,0,0},axis,steering*SteeringTurn);
    const auto top=Cross(port,axis);
    const auto handle=RoverAxes(SteeringCentre)+port*(sign*SteeringRadius)+top*GripOffset;
    // The right thumb rests on the rounded rocker. The left opposes the index on the shaft.
    const auto gripAxis=Rotate(axis,port,-GripPitch);
    const auto gripUp=Cross(port,gripAxis);
    const auto contact=handle + gripAxis*(side?.010:.0132)
        + gripUp*(side?.0161:.012) + port*(side?.001:.0003);
    return {contact-hip,gripAxis*(-1.),port*(-sign)};
}

// Keep roll from the grip fit while the open hand follows the solved
// forearm. The middle and ring roots are children of the wrist. Measuring
// their midpoint in wrist space is independent of finger curl or arm IK.
void GuideWrist(BodyChain& arm,const ozz::vector<ozz::math::Float4x4>& models,
                int middle,int ring,float freedom) {
    using namespace ozz::math;
    if(freedom<=0.f || middle<0 || ring<0)return;
    const auto& wrist=models[arm.end];
    const auto centre=XMVectorLerp(models[middle].cols[3],models[ring].cols[3],.5f);
    const auto local=TransformVector(Invert(wrist),XMVectorSubtract(centre,wrist.cols[3]));
    const auto desired=XMVector3Rotate(local,arm.original.xyzw);
    const auto forearm=XMVectorSubtract(wrist.cols[3],models[arm.mid].cols[3]);
    const auto swing=SimdQuaternion::FromVectors(desired,forearm);
    arm.original.xyzw=XMQuaternionMultiply(arm.original.xyzw,
        XMQuaternionSlerp(XMQuaternionIdentity(),swing.xyzw,freedom*.86f));
}
}

void Characters::PreparePlayer(const std::vector<RestVertex>& vertices,std::vector<uint32_t>& indices) {
    // Measured three-clip profile. A legacy bank without this skeleton remains
    // usable. Never take an arbitrary actor or a shuttle passenger as the owner.
    auto it=std::find_if(mModels.begin(),mModels.end(),[](const Model& m){return m.name=="crew_lead";});
    if(it==mModels.end()||!it->clips[3]||it->indexCount%3!=0)return;
    const auto& m=*it;
    const auto& legs=m.seatedLegs;
    if(legs.pelvis<0||legs.thighL<0||legs.thighR<0||legs.calfL<0||legs.calfR<0||
       legs.footL<0||legs.footR<0)return;

    // Build a local index range at load time. Test the dominant joint of
    // every corner in bind space. The full head remains in the shadow pass.
    std::vector<bool> hidden(m.vertexCount);
    for(uint32_t i=0;i<m.vertexCount;++i){
        const auto& v=vertices[m.firstVertex+i];
        const int lane=int(std::max_element(v.weights,v.weights+4)-v.weights);
        for(auto j:v.joints)if(j>=mJointNames.size())return;
        const auto& name=mJointNames[v.joints[lane]];
        hidden[i]=name=="mixamorig:Head"||name=="mixamorig:Neck";
    }
    const auto first=uint32_t(indices.size());
    indices.reserve(indices.size()+m.indexCount);
    for(uint32_t i=m.firstIndex;i<m.firstIndex+m.indexCount;i+=3){
        const uint32_t a=indices[i],b=indices[i+1],c=indices[i+2];
        if(!hidden[a]&&!hidden[b]&&!hidden[c])indices.insert(indices.end(),{a,b,c});
    }
    const auto count=uint32_t(indices.size())-first;
    if(!count||count==m.indexCount){
        indices.resize(first);
        return;
    }
    mLocalFirst=first; mLocalCount=count;
    mPlayer.model=uint32_t(it-mModels.begin());
    mPlayer.dstVertexOffset=mTotalSkinnedVerts;
    mPlayer.boneBaseOffset=mTotalBones;
    mPlayer.prevBones.resize(mJointCount);
    mTotalSkinnedVerts+=m.vertexCount;
    mTotalBones+=mJointCount;
    const int n=m.skeleton->num_joints();
    using Context=ozz::animation::SamplingJob::Context;
    mImpl->playerIdle=std::make_unique<Context>(n);
    mImpl->playerWalk=std::make_unique<Context>(n);
    mImpl->playerSit=std::make_unique<Context>(n);
    mImpl->playerSeated.resize(m.skeleton->num_soa_joints());
    // The heel of one boot is skinned mainly to the shin. Sampling only
    // vertices assigned to the Foot joint misses it. Keep the lowest skinned
    // vertex of each sole cell and the actual four skin influences.
    for(int side=0;side<2;++side){
        const std::string prefix=side?"mixamorig:Right":"mixamorig:Left";
        auto joint=[&](const std::string& part){
            auto j=std::find(mJointNames.begin(),mJointNames.end(),prefix+part);
            return j==mJointNames.end()?-1:m.meshToOzz[j-mJointNames.begin()];
        };
        mImpl->playerArms[side]={joint("Arm"),joint("ForeArm"),joint("Hand")};
        auto boot=[&](const RestVertex& v){return v.pos[1]<m.lo.y+.055f && (v.pos[0]<0)==bool(side);};
        float minX=1e6f,minZ=1e6f,maxX=-1e6f,maxZ=-1e6f;
        for(uint32_t j=0;j<m.vertexCount;++j){
            const auto& v=vertices[m.firstVertex+j];
            if(!boot(v))continue;
            minX=std::min(minX,v.pos[0]);maxX=std::max(maxX,v.pos[0]);
            minZ=std::min(minZ,v.pos[2]);maxZ=std::max(maxZ,v.pos[2]);
        }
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
        for(const auto* v:bins)if(v)mImpl->playerSoles[side].push_back(*v);
    }
    const char* spine[]={"mixamorig:Spine","mixamorig:Spine1","mixamorig:Spine2"};
    for(int i=0;i<3;++i){
        const auto j=std::find(mJointNames.begin(),mJointNames.end(),spine[i]);
        if(j==mJointNames.end())return;
        mImpl->pilotSpine[i]=m.meshToOzz[j-mJointNames.begin()];
    }
    mPilotFit=FitPilot(m);
    mWeaponFit=FitWeapon(m);
}

bool Characters::PosePlayer(const PlayerBodyFrame& f,double dt,bool historyValid,const Vec3d& camera,
                            const Vec3d& faceX,const Vec3d& faceY,const Vec3d& faceZ,FXMMATRIX viewProj) {
    mPlayerWeaponValid=false;
    if(!f.active||!mLocalCount){
        mPlayer.hasPrev=mMotion.valid=false;
        return false;
    }
    const auto& m=mModels[mPlayer.model];
    auto& p=*mImpl;
    auto& state=mMotion;
    state.Advance(f,dt,historyValid);
    const auto n=size_t(m.skeleton->num_soa_joints());
    auto sample=[&](int clip,auto& context,double phase,auto& dest){
        ozz::animation::SamplingJob job;
        job.animation=m.clips[clip].get(); job.context=context.get();
        job.ratio=float(std::fmod(phase,1.));
        job.output=ozz::span<ozz::math::SoaTransform>(dest.data(),n);
        return job.Run();
    };
    // Left heel contact is at 19% of this measured walk clip. One cycle
    // spans two *accepted* steps. Camera bob and wall time never advance it.
    if(!sample(0,p.playerIdle,state.clock/m.clips[0]->duration(),p.localsA) ||
       !sample(1,p.playerWalk,.19+.5*f.gait,p.localsB) ||
       !sample(3,p.playerSit,state.clock/m.clips[3]->duration(),p.playerSeated))return false;
    ozz::animation::BlendingJob::Layer layers[3];
    layers[0].transform=ozz::span<const ozz::math::SoaTransform>(p.localsA.data(),n);
    layers[1].transform=ozz::span<const ozz::math::SoaTransform>(p.localsB.data(),n);
    layers[2].transform=ozz::span<const ozz::math::SoaTransform>(p.playerSeated.data(),n);
    layers[0].weight=float((1.-state.walking)*(1.-f.seat));
    layers[1].weight=float(state.walking*(1.-f.seat));
    layers[2].weight=float(f.seat);
    ozz::animation::BlendingJob blend;
    blend.layers=ozz::make_span(layers);
    blend.rest_pose=m.skeleton->joint_rest_poses();
    blend.output=ozz::span<ozz::math::SoaTransform>(p.locals.data(),n);
    if(!blend.Run())return false;
    const bool pilot=f.pilot.active,transfer=f.PilotTransfer();
    const bool driving=f.rover && mPilotFit;
    const bool board=driving && f.access.active;
    // Release the walk clip's toe roll as we duck. The sole and ankle
    // use this same weight, including when backing out of the seat.
    const double bootGuide=transfer?std::max(f.seat,PlayerBodyFrame::Ease((Walker::Eye-f.eye-.015)/.135)):f.seat;
    // Tuck the hands before passing between the bolster and canopy. The
    // fingers open into their relaxed cascade before the wrists settle.
    auto engagement=[&](int hand){
        if(!transfer)return pilot?1.f:0.f;
        const double duck=Walker::Eye-f.eye;
        const double gather=PlayerBodyFrame::Ease(hand?duck/.120:(duck-.008)/.140);
        return float(std::max(gather,PlayerBodyFrame::Ease(f.seat/.75)));
    };
    const float hands[]={engagement(0),engagement(1)};
    int middle[2]={-1,-1},ring[2]={-1,-1};
    if(pilot || driving){
        for(const auto& bone:p.pilotFingers){
            if(board && bone.segment==0){
                if(bone.finger==1)middle[bone.hand]=bone.joint;
                if(bone.finger==2)ring[bone.hand]=bone.joint;
            }
            const float weight=driving?(board?float(f.access.guide):1.f):bone.finger<0?float(bootGuide):hands[bone.hand];
            auto pose=bone.Sample(driving?1.:f.pilot.grasp);
            // The yoke's straight shafts are wider than the tapered V9 controls.
            // Retain distal flexion and open the fingers mainly at the knuckles.
            if(driving && bone.finger>=0){
                // Thumb opposition continues around the cylindrical cap.
                static constexpr float curl[2][5]={{.57f,.801f,.75f,.612f,1.05f},
                                                    {.50f,.72f,.77f,.72f,1.25f}};
                float amount=curl[bone.hand][bone.finger];
                if(bone.hand==1 && bone.finger<4 && bone.segment!=0)amount=.96f;
                if(board){
                    const auto& a=f.access;
                    const double rail=bone.hand?.32*a.rail:0.;
                    double grasp=std::max(rail,a.grasp[bone.hand]);
                    // Oppose the thumb before the other pads close so the
                    // shaft passes between thumb and index on the way in.
                    if(bone.finger==4)grasp+=.85*(1.-grasp)*RoverBoarding::Ease(a.reach[bone.hand],.41,.84);
                    amount*=float(.08+.92*grasp);
                }
                pose.xyzw=XMQuaternionSlerp(XMLoadFloat4(&bone.relaxed),pose.xyzw,amount);
            }
            if(transfer && bone.finger>=0 && bone.finger<4){
                const float curl=float((bone.hand?.19:.36)*(1.-PlayerBodyFrame::Ease((f.seat-.41)/.59)));
                pose.xyzw=XMQuaternionSlerp(pose.xyzw,XMLoadFloat4(&bone.closed),curl);
            }
            MultiplySoaQuaternion(p.locals,bone.joint,pose,true,weight);
        }
    }
    auto forwardKinematics=[&](){
        ozz::animation::LocalToModelJob job;
        job.skeleton=m.skeleton.get();
        job.input=ozz::span<const ozz::math::SoaTransform>(p.locals.data(),n);
        job.output=ozz::span<ozz::math::Float4x4>(p.models.data(),size_t(m.skeleton->num_joints()));
        return job.Run();
    };
    if(!forwardKinematics())return false;
    const auto& rig=m.seatedLegs;
    const auto hip=JointPoint(p.models[rig.pelvis]);
    const Vec3d ahead=state.heading, left=Normalize(Cross(ahead,f.up));
    const bool armed=!pilot && f.seat==0. && f.weapon.active && mWeaponFit;
    if(pilot || board){
        // Express the camera's bend in each local joint frame. All three
        // rotations share one axis, so upstream bends preserve that axis.
        // The leg solve below refreshes the shoulders before arm IK.
        using namespace ozz::math;
        auto bend=f.pilot.posture.bend*f.seat;
        if(board)bend={.43*f.access.lean,-.14*f.access.lean,.048*f.access.rail};
        if(transfer){
            bend.x+=f.stepLean;
            // Look towards the panel before the legs turn in. Shift
            // weight to the right as the left carrier settles into place.
            const double brace=PlayerBodyFrame::Ease((f.seat-.05)/.33);
            bend.y-=.40*brace*(1.-V9Station::Swivel(f.seat));
            const double clear=V9Station::CarrierClearance(f.seat,.35);
            bend.x+=.14*brace*clear;
            bend.z+=.22*PlayerBodyFrame::Ease((f.seat-.35)/.42)*clear;
        }
        const double angle=Length(bend);
        if(angle>1.e-8){
            const auto axis=simd_float4::Load(float(bend.x),float(bend.y),float(bend.z),0);
            for(int i=0;i<3;++i){
                const int joint=p.pilotSpine[i];
                const auto local=Normalize3(TransformVector(Invert(p.models[joint]),axis));
                const auto share=simd_float4::Load1(float(angle*V9Station::SpineWeight[i]));
                MultiplySoaQuaternion(p.locals,joint,SimdQuaternion::FromAxisAngle(local,share));
            }
        }
    } else if(armed) {
        ApplyWeaponUpperBody(f,ahead,left);
    }
    auto mix=[](double a,double b,double t){return a+(b-a)*t;};
    const double crouch=PlayerBodyFrame::Ease((Walker::Eye-f.eye)/(Walker::Eye-Walker::CrouchEye));
    const double walking=state.walking*(1-f.seat);
    const double sinLook=ClampD(Dot(f.look,f.up),-1.,1.);
    const double armDown=EmPistol::SmoothRange(-sinLook,.20,.96);
    const double armDeepDown=EmPistol::SmoothRange(-sinLook,.80,.992);
    const double armUp=EmPistol::SmoothRange(sinLook,.08,.94);
    const double weaponAdvance=armed ? (.055-.030*armDown-.015*armDeepDown+.030*armUp)*double(f.weapon.equipWeight) : 0.;
    const Vec3d stance=f.foot-ahead*(.135+.045*crouch+f.stanceBack-weaponAdvance);
    // Transfer the weight between the last standing footfall and the
    // seat. The raised armrest now lets the hips descend in a single arc.
    const auto across=Cross(f.seatForward,f.up);
    const double advanceToSeat=Dot(f.foot-f.seatBase,f.seatForward);
    const double passage=transfer?PlayerBodyFrame::Ease((advanceToSeat+.12)/.40):0.;
    // Pass outside the raised throttle housing in both directions. Let
    // the stance recenter before we shift weight to the seat.
    const double flank=transfer?PlayerBodyFrame::Ease((Dot(f.foot-f.seatBase,across)-.125)/.25)*
        (1.-PlayerBodyFrame::Ease((advanceToSeat+.34)/.66)):0.;
    // Step clear of the hinge while the trailing arm goes past it.
    const double passWide=transfer?PlayerBodyFrame::Ease((advanceToSeat+.30)/.29)*
        (1.-PlayerBodyFrame::Ease((advanceToSeat-.02)/.28)):0.;
    const Vec3d hips=stance+across*(flank*.060+.080*passWide)-(across*.055+f.seatForward*.193)*passage;
    // Load the cushion while the boots still support the turn. From
    // contact onwards the yaw pivots around the fixed hip joint.
    const double seatLoad=transfer?V9Station::SitWeight(f.seat):f.seat;
    const double turnedOut=transfer?seatLoad*(1.-V9Station::Swivel(f.seat)):0.;
    const double lead=.104*passage*(1.-PlayerBodyFrame::Ease((f.seat-.16)/.21));
    const Vec3d base=board?f.foot:hips+(f.seatBase-hips)*seatLoad+f.seatForward*lead;
    // The pilot anchor includes the hip height. Ordinary furniture gives
    // floor height plus the measured 10.5 cm hip-to-cushion offset.
    const double low=transfer?f.standingHip:mix(.979,.925,walking)-.565*crouch;
    const double pelvis=board?0.:pilot?low*(1.-seatLoad):mix(low,f.cushion+.105,f.seat);
    const double sway=board?0.:(hip.x-.011)*(.14+.58*walking)*(1.-seatLoad);
    double height=pelvis-hip.y;
    BodyChain legs[2]={{rig.thighL,rig.calfL,rig.footL},{rig.thighR,rig.calfR,rig.footR}};
    double drop=0;
    // Read the lowest weighted tread after the knee and ankle turn.
    // The heels belong partly to the lower legs on this skeleton.
    auto soleDepth=[&](int i,const XMFLOAT3& ankle){
        double sole=0;
        for(const auto& v:p.playerSoles[i]){
            const auto rest=ozz::math::simd_float4::Load(v.pos[0],v.pos[1],v.pos[2],1.f);
            double h=0;
            for(int j=0;j<4;++j){
                if(v.weights[j]<=0)continue;
                const int k=v.joints[j];
                const auto transform=p.models[m.meshToOzz[k]]*LoadColumnMajor(m.invBind[k].c);
                h+=v.weights[j]*ozz::math::GetY(ozz::math::TransformPoint(transform,rest));
            }
            sole=std::max(sole,ankle.y-h);
        }
        return sole;
    };
    // Chassis coordinates into the pelvis heading, independent of gaze.
    const auto actor=[&](Vec3d v){
        const auto direction=f.seatForward*v.x+across*v.y;
        return Vec3d{Dot(direction,left),v.z,Dot(direction,ahead)};
    };
    const auto fromSeat=[&](Vec3d v){return actor({v.z,v.x,v.y});};
    double deckWeight[2]={},soleHeight[2]={};
    for(int i=0;i<2;++i){
        auto& leg=legs[i];
        if(board){
            const auto& a=f.access;
            // Flat sole registered on each tread. The pedal frame rotates
            // independently as the knees come round the side of the seat.
            const Vec3d step=actor(a.sole[i]-a.hip);
            auto pedal=RoverContact(i,f.roverSteer,f.cushion+.105,true);
            const auto seat=Vec3d{RoverMesh::SeatBase[0],RoverMesh::SeatBase[1],RoverMesh::DriverSeat[2]+.105};
            pedal.centre=fromSeat(pedal.centre)+actor(seat-a.hip);
            pedal.reach=fromSeat(pedal.reach);
            pedal.inward=fromSeat(pedal.inward);
            XMFLOAT3 end,flat;
            ozz::math::SimdQuaternion upright;
            p.pedals[i].Place(pedal,hip,end,leg.original);
            p.pedals[i].Place({step,{(i?-.09:.09),0.,1.},{0.,1.,0.}},hip,flat,upright);
            const double k=a.pedal[i];
            const double lift=4.*k*(1.-k);
            const float guide=float(a.guide);
            // Move past the bolster before rolling the ankle up. Lift the
            // outer leg enough to clear the sill on the reverse path too.
            const double turn=PlayerBodyFrame::Ease((k-.23)/.77);
            const auto ankle=JointPoint(p.models[leg.end]);
            leg.original.xyzw=XMQuaternionSlerp(upright.xyzw,leg.original.xyzw,float(turn));
            leg.BlendOrientation(p.models[leg.end],guide);
            // Tuck the outer boot inside the door post before swinging
            // the toe forward over the wheel well and into the footwell.
            const double advance=i?k:PlayerBodyFrame::Ease((k-.23)/.77);
            const double acrossFoot=i?k:PlayerBodyFrame::Ease(k/.90);
            leg.target={float(mix(ankle.x,mix(flat.x,end.x,acrossFoot),guide)),
                        float(mix(ankle.y,mix(flat.y+.018,end.y,k)+lift*(i?.084:.11),guide)),
                        float(mix(ankle.z,mix(flat.z,end.z,advance)+lift*(i?.128:.041),guide))};
            deckWeight[i]=guide*(1.-k);
            soleHeight[i]=step.y;
            continue;
        }
        if(driving || (pilot&&!transfer)){
            const auto target=driving?RoverContact(i,f.roverSteer,pelvis,true):f.pilot.feet[i];
            p.pedals[i].Place(target,hip,leg.target,leg.original);
            continue;
        }
        const double side=i==0?1.:-1.;
        const auto ankle=JointPoint(p.models[leg.end]);
        const double phase=std::fmod(f.gait+i,2.);
        const double swing=std::max(0.,phase-1.);
        const double arc=.5-phase+2*PlayerBodyFrame::Ease(swing);
        const Vec3d step=state.travel*(arc*state.stride);
        const double standX=side*(.148+.035*crouch);
        const double stepX=side*std::max(.069,.10+side*Dot(step,left));
        const double x=mix(mix(standX,stepX,walking),ankle.x-hip.x,f.seat);
        // Sit with the boots slightly ahead of the knees. Keep both
        // shins below the hands and leave room for the front of the seat.
        const double restZ=side*.035+.077+.065*crouch;
        const double z=mix(mix(restZ,Dot(step,ahead),walking),ankle.z-hip.z+f.bootReach+.007*side,f.seat);
        // Pass a narrow armrest one knee at a time. Plant the toe beyond
        // the end of the arm instead of sliding through it on a side step.
        Vec3d point=base+left*x+ahead*mix(z,.235,f.passArm[i]);
        // Hold the foot in the planetary tangent frame through stance. Release
        // on take-off, turning beyond reach, changing support or sitting.
        auto& lock=state.feet[i];
        if(f.grounded&&f.seat==0&&phase<.92&&walking>.72){
            if(!lock.fixed){lock.point=point;lock.fixed=true;}
            const Vec3d delta=lock.point-point;
            const Vec3d plane=delta-f.up*Dot(delta,f.up);
            const double release=PlayerBodyFrame::Ease((Length(plane)-.045)/.105);
            point=point+plane*((1.-release)*PlayerBodyFrame::Ease((.92-phase)/.13));
            if(release>=1.)lock.fixed=false;
        }else lock.fixed=false;
        const double floor=f.HeightAt(point)-Dot(base-f.foot,f.up);
        const double lift=walking*.13*std::sin(3.141592653589793*swing);
        const double sole=soleDepth(i,ankle);
        const double y=ClampD(sole,.025,.225)+floor+mix(lift,std::max(0.,.080-sole),f.passArm[i]);
        leg.target={float(hip.x+Dot(point-base,left)-sway),float(y-height),float(hip.z+Dot(point-base,ahead))};
        if(transfer){
            // The station anchors are relative to the final pelvis. Express
            // each in the moving body frame before the feet leave the deck.
            auto axes=[&](Vec3d v){
                const auto world=across*v.x+f.up*v.y+f.seatForward*v.z;
                return Vec3d{Dot(world,left),v.y,Dot(world,ahead)};
            };
            auto pedal=f.pilot.feet[i];
            const auto d=f.seatBase-base;
            pedal.centre=axes(pedal.centre)+Vec3d{Dot(d,left)-sway,Dot(d,f.up)-pelvis,Dot(d,ahead)};
            pedal.reach=axes(pedal.reach);
            pedal.inward=axes(pedal.inward);
            XMFLOAT3 end;
            p.pedals[i].Place(pedal,hip,end,leg.original);
            // Plant the right heel in the footwell before the cushion
            // takes weight. The outside boot remains on the deck until
            // the hip is supported. Both feet then fit the live pedals.
            const double guided=f.deckGuide;
            const double pivot=f.seat-V9Station::OnCushion;
            const double t=PlayerBodyFrame::Ease((pivot-(i?0.:.05))/(i?.345:.445));
            const double advance=i?PlayerBodyFrame::Ease((pivot-.27)/.16):t;
            const auto stepOut=axes(f.deckSteps[i]);
            const double arc=(i?.036:.052)*4.*t*(1.-t)+stepOut.y*(1.-t);
            soleHeight[i]=arc;
            deckWeight[i]=guided*(1.-t);
            const double x0=hip.x+Dot(d,left)-sway+stepOut.x;
            const double z0=hip.z+Dot(d,ahead)+stepOut.z;
            const double dx=end.x-x0,dz=end.z-z0;
            const double along=dx*Dot(f.seatForward,left)+dz*Dot(f.seatForward,ahead);
            const double lead=(advance-t)*along-(i?.009:0.)*4.*t*(1.-t);

            PilotContact deck{};
            deck.reach={side*(i?.12:.094)-(i?.21:.085)*turnedOut,i?f.toeLift:0.,1};
            deck.inward={0,1,0};
            XMFLOAT3 flat;
            ozz::math::SimdQuaternion upright;
            p.pedals[i].Place(deck,hip,flat,upright);
            const double pitch=PlayerBodyFrame::Ease((pivot-(i?.155:.215))/.255);
            leg.original.xyzw=XMQuaternionSlerp(upright.xyzw,leg.original.xyzw,float(pitch));
            leg.BlendOrientation(p.models[leg.end],float(std::max(guided,bootGuide)));

            const double floorHeight=flat.y-hip.y+.022;
            const double startY=Dot(f.foot-base,f.up)+floorHeight-height;
            leg.target={float(mix(leg.target.x,mix(x0,end.x,t)+lead*Dot(f.seatForward,left),guided)),
                        float(mix(leg.target.y,mix(startY,end.y,pitch)+arc,guided)),
                        float(mix(leg.target.z,mix(z0,end.z,t)+lead*Dot(f.seatForward,ahead),guided))};
        }
        const auto thigh=JointPoint(p.models[leg.start]);
        const double dx=leg.target.x-thigh.x,dz=leg.target.z-thigh.z;
        const double vertical=std::sqrt(std::max(.01,.94*.94-dx*dx-dz*dz));
        drop=std::max(drop,thigh.y-leg.target.y-vertical);
    }
    // Preserve the seat constraint. Only the standing pelvis follows uneven
    // support, with a bounded correction before the knee solve.
    drop=std::min(drop,.16)*(1.-seatLoad);
    height-=drop;
    for(auto& leg:legs)leg.target.y+=float(drop);
    auto solveLegs=[&](){
        for(int i=0;i<2;++i){
            const auto k=V9Station::KneePole;
            // Keep the pole in the pelvis frame while turning back to the
            // aisle. A cabin-space pole would twist the knee across the shin.
            // The yoke sweeps over the centre of the footwell. Keep
            // the knees outboard of the handles at both steering stops.
            const double stancePole=driving?.417:transfer?mix(.15,.02,bootGuide):.15;
            const float side=float(mix(stancePole,k.x,pilot?f.seat:0.)+turnedOut*(i?.105:.08));
            const XMFLOAT3 pole={i?-side:side,float(k.y),float(k.z)};
            legs[i].Solve(p.locals,p.models,pole,1.f,pilot||driving);
        }
        if(!forwardKinematics())return false;
        for(auto& leg:legs)leg.Orient(p.locals,p.models[leg.end]);
        return true;
    };
    if(!solveLegs())return false;
    if(transfer || board){
        // Fit the loaded sole to the deck with the actual skin. A second
        // two-bone solve preserves leg lengths while correcting heel roll.
        for(int pass=0;pass<2;++pass){
            if(!forwardKinematics())return false;
            bool adjust=false;
            for(int i=0;i<2;++i){
                auto& leg=legs[i];
                const auto ankle=JointPoint(p.models[leg.end]);
                const double bottom=ankle.y-soleDepth(i,ankle)+height+Dot(base-f.foot,f.up);
                const double error=(soleHeight[i]-bottom)*deckWeight[i];
                if(std::abs(error)>.00025){leg.target.y+=float(error);adjust=true;}
            }
            if(!adjust)break;
            if(!solveLegs())return false;
        }
    }
    // Clear the armrests during the load transfer. In a cockpit the grip
    // frames own the wrists at every deflection, including during free look.
    const float contact=board?float(f.access.guide):pilot?std::max(hands[0],hands[1]):float(PlayerBodyFrame::Ease((f.seat-.12)/.50));
    const Vec3d origin=base+f.up*height+left*(sway-hip.x)-ahead*hip.z;
    XMFLOAT4X4 weaponActor{};
    if(armed){
        if(!forwardKinematics())return false;
        ApplyWeaponArmsAndFingers(f,camera,origin,ahead,left,hip,weaponActor);
    }else if(contact>0){
        BodyChain arms[2]={};
        for(int i=0;i<2;++i){
            const auto& ids=p.playerArms[i];
            if(ids.upper<0||ids.forearm<0||ids.hand<0)continue;
            auto& arm=arms[i];
            arm.start=ids.upper;arm.mid=ids.forearm;arm.end=ids.hand;
            if(driving){
                // The wrist follows the wheel. The elbow hangs below the
                // shoulder, slightly outboard of the ribs and behind the grip.
                const float side=i?-1.f:1.f;
                // Open the lower arm around the thigh as its grip drops.
                const double low=std::max(0.,side*f.roverSteer);
                const Vec3d drivingPole{side*(.42+.08*low*low),-1.,-.20};
                auto solveDriver=[&](Vec3d pole,float weight){
                    arm.Solve(p.locals,p.models,{float(pole.x),float(pole.y),float(pole.z)},weight,true);
                };
                if(board){
                    const auto& a=f.access;
                    auto end=RoverContact(i,f.roverSteer,f.cushion+.105,false);
                    const Vec3d seat{RoverMesh::SeatBase[0],RoverMesh::SeatBase[1],RoverMesh::DriverSeat[2]+.105};
                    end.centre=fromSeat(end.centre)+actor(seat-a.hip);
                    end.reach=fromSeat(end.reach);
                    end.inward=fromSeat(end.inward);
                    p.grips[i].Place(end,hip,arm.target,arm.original);
                    const auto& rail=RoverMesh::EntryGrip;
                    // Lead with the gloved pads against the inboard rail. The
                    // wrist stays outside the cylinder as the elbow opens.
                    const auto brace=actor(Vec3d{rail[0]+.001,rail[1]+.1035,rail[2]+.019}-a.hip);
                    // Keep the forearm in front of the elbow through the hip turn.
                    const double extension=i?0.:.092*RoverBoarding::Ease(a.t,.535,.646)*(1.-RoverBoarding::Ease(a.t,.68,.783));
                    const PilotContact rest{{side*.241,.186+.088*a.lean,.237+extension},{-.12*side,-.24,1.},{-side*.3,-1.,0.}};
                    XMFLOAT3 ready;
                    ozz::math::SimdQuaternion loose;
                    p.grips[i].Place(rest,hip,ready,loose);
                    auto blend=[&](XMFLOAT3 q,ozz::math::SimdQuaternion rotation,double k){
                        arm.target={float(mix(arm.target.x,q.x,k)),float(mix(arm.target.y,q.y,k)),
                                    float(mix(arm.target.z,q.z,k))};
                        arm.original.xyzw=XMQuaternionSlerp(arm.original.xyzw,rotation.xyzw,float(k));
                    };
                    blend(ready,loose,1.-a.reach[i]);
                    if(i){
                        XMFLOAT3 hand;
                        ozz::math::SimdQuaternion close;
                        p.grips[i].Place({brace,actor({0.,-1.,0.}),actor({1.,0.,0.})},hip,hand,close);
                        blend(hand,close,a.rail);
                    }
                    const float arc=float(4.*a.reach[i]*(1.-a.reach[i]));
                    arm.target.y+=arc*.139f;
                    arm.target.x+=side*arc*.105f;
                    // Keep the open glove outside the shaft until the grip
                    // closes. The thumb and index offsets differ per hand.
                    const auto approach=(end.reach*(i?-.010:-.016)+end.inward*(i?-.011:-.007))
                                        *a.reach[i]*(1.-a.grasp[i]);
                    arm.target.x+=float(approach.x);
                    arm.target.y+=float(approach.y);
                    arm.target.z+=float(approach.z);
                    arm.BlendOrientation(p.models[arm.end],contact);
                    // Release the rail, then settle into the same low bend
                    // used in driving, including when reversing the transfer.
                    const double secure=RoverBoarding::Ease(a.t,i?.654:.700,i?.84:.89);
                    const double guide=i?a.rail*a.rail:0.;
                    const auto railPole=actor({-.8,.03,.18});
                    const auto elbow=Vec3d{-.69*side,-1.,-.62}*(1.-secure-guide)+railPole*guide
                                   +drivingPole*secure;
                    solveDriver(elbow,contact);
                    continue;
                }
                const auto control=RoverContact(i,f.roverSteer,pelvis,false);
                p.grips[i].Place(control,hip,arm.target,arm.original);
                solveDriver(drivingPole,1.f);
                continue;
            }
            if(pilot){
                p.grips[i].Reach(f.pilot.hands[i],hip,i,f.pilot.grasp,arm.target,arm.original);
                const auto e=V9Station::ElbowPole;
                // As the far shoulder comes forward, keep that elbow
                // outside the bolster instead of drawing it into the seat.
                const double side=i?-1.:1.;
                const double flare=.8*std::max(0.,-side*f.pilot.posture.bend.y);
                const double tuck=transfer?1.-PlayerBodyFrame::Ease(f.seat/.69):0.;
                float c=1.f,s=0.f;
                double wide=0.;
                if(transfer){
                    p.grips[i].Transfer(hip,i,f.seat,arm.target,arm.original);
                    if(i==1){
                        // Lift the wrist around the moving thigh before
                        // drawing it in to pass the carrier.
                        arm.target.x-=.36f*(1.f-hands[i]*hands[i]);
                    }else{
                        // Carry the free wrist with the leaning chest.
                        arm.target.z+=float(.22*f.stepLean);
                        // Lead the turn with the left arm. Aim the wrist,
                        // palm and elbow towards the same panel direction.
                        const double align=PlayerBodyFrame::Ease((f.seat-.03)/.28);
                        const double angle=align*std::atan2(Dot(f.seatForward,left),Dot(f.seatForward,ahead));
                        c=float(std::cos(angle));s=float(std::sin(angle));
                        const float x=arm.target.x-hip.x,z=arm.target.z-hip.z;
                        arm.target.x=hip.x+c*x+s*z;
                        arm.target.z=hip.z+c*z-s*x;
                        const auto yaw=XMQuaternionRotationNormal(XMVectorSet(0,1,0,0),float(angle));
                        arm.original.xyzw=XMQuaternionMultiply(arm.original.xyzw,yaw);
                        wide=PlayerBodyFrame::Ease((f.seat-.02)/.40)*V9Station::CarrierClearance(f.seat,.38);
                    }
                    arm.BlendOrientation(p.models[arm.end],hands[i]);
                }
                // Bring the right elbow forward while rounding the hinge.
                // The left sleeve clears the lid as the lever comes down.
                const double swing=i?-.57*tuck:-.32*tuck+.42*wide;
                const double px=side*(e.x+flare+swing),pz=e.z+.66*tuck+1.14*wide-(i?.72*turnedOut:0.);
                arm.Solve(p.locals,p.models,{float(c*px+s*pz),float(e.y-.36*tuck+.92*wide),
                          float(c*pz-s*px)},hands[i],true);
                continue;
            }
            const auto knee=JointPoint(p.models[legs[i].mid]);
            arm.target={knee.x+(i==0?.019f:-.011f),knee.y+.092f+.30f*float(f.seat*(1-f.seat)),knee.z-(i==0?.084f:.060f)};
            const auto shoulder=JointPoint(p.models[arm.start]);
            const auto elbow=JointPoint(p.models[arm.mid]);
            const auto wrist=JointPoint(p.models[arm.end]);
            const XMFLOAT3 pole={elbow.x-.5f*(shoulder.x+wrist.x),elbow.y-.5f*(shoulder.y+wrist.y),
                                 elbow.z-.5f*(shoulder.z+wrist.z)};
            arm.Solve(p.locals,p.models,pole,contact);
        }
        if(!forwardKinematics())return false;
        for(int i=0;i<2;++i){
            auto& arm=arms[i];
            if(!arm.changed)continue;
            if(board){
                const double rail=i?RoverBoarding::Ease(f.access.rail,.38,.97):0.;
                const double grip=RoverBoarding::Ease(f.access.reach[i],.08,.97);
                const double freedom=RoverBoarding::Ease(contact,0.,.18)*(1.-rail)*(1.-grip);
                GuideWrist(arm,p.models,middle[i],ring[i],float(freedom));
            }
            arm.Orient(p.locals,p.models[arm.end]);
        }
    }
    if(!forwardKinematics())return false;

    auto toFace=[&](const Vec3d& v){
        return XMVectorSet(float(Dot(v,faceX)),float(Dot(v,faceY)),float(Dot(v,faceZ)),0.f);
    };
    const XMMATRIX model(toFace(left),toFace(f.up),toFace(ahead),XMVectorSetW(toFace(origin-camera),1.f));
    if(armed){
        XMFLOAT4X4 faceWpn;
        XMStoreFloat4x4(&faceWpn,XMLoadFloat4x4(&weaponActor)*model);
        std::memcpy(mPlayerWeaponWorld.m,&faceWpn,sizeof(faceWpn));
        mPlayerWeaponValid=true;
    }
    UploadPose(mPlayer,mActors.size(),historyValid,model,viewProj);
    return true;
}
