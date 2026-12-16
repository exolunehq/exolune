// Fit a player skeleton to a moving grip and two boot supports. All bone
// orientations here are read from the inverse bind palette, never from a
// previously corrected frame. DirectX rows match the Ozz column storage.
#include "CharactersInternal.h"
#include <cstring>

using namespace DirectX;
using namespace CharactersDetail;

namespace {
XMVECTOR Direction(const Vec3d& v) {
    return XMVectorSet(float(v.x),float(v.y),float(v.z),0);
}
XMMATRIX Basis(FXMVECTOR reach,FXMVECTOR inward) {
    const auto x=XMVector3Normalize(reach);
    const auto z=XMVector3Normalize(XMVector3Cross(x,inward));
    return XMMATRIX(x,XMVector3Cross(z,x),z,XMVectorSet(0,0,0,1));
}
XMMATRIX Axes(CXMMATRIX m) {
    return XMMATRIX(m.r[0],m.r[1],m.r[2],XMVectorSet(0,0,0,1));
}
}

void Characters::Impl::ContactFit::Place(const PilotContact& contact,const XMFLOAT3& hip,
                                          XMFLOAT3& target,ozz::math::SimdQuaternion& orientationOut) const {
    const auto live=Basis(Direction(contact.reach),Direction(contact.inward));
    const auto delta=XMVector3TransformNormal(XMLoadFloat3(&offset),live);
    XMStoreFloat3(&target,XMVectorAdd(XMLoadFloat3(&hip),XMVectorAdd(Direction(contact.centre),delta)));
    orientationOut.xyzw=XMQuaternionNormalize(XMQuaternionRotationMatrix(XMLoadFloat4x4(&orientation)*live));
}

void Characters::Impl::ContactFit::Reach(const PilotContact& contact,const XMFLOAT3& hip,int hand,double grasp,
                                          XMFLOAT3& target,ozz::math::SimdQuaternion& rotation) const {
    // The anchor keeps following the rendered control even during approach.
    Place(contact,hip,target,rotation);
    const double t=V9Station::HandTime(grasp,hand);
    if(t>=.74)return;
    const bool stick=hand==1;
    const double side=stick?-1.:1.;
    // Continue the swing from the waist. The left forearm stays outside
    // the lever as it comes down, then rolls in over the grip.
    const Vec3d ready=stick ? Vec3d{-.156,.279,.192} : Vec3d{.359,.345,.142};
    const Vec3d end={target.x-hip.x,target.y-hip.y,target.z-hip.z};
    const double reach=V9Station::Ease(t/.74);
    const double across=V9Station::Ease(stick?(t-.145)/.485:t/.63);
    const double arc=4.*reach*(1.-reach);
    // Sweep around the stick and over the throttle. Rotate the palm
    // before contact, then let the fingers close around the live grip.
    const Vec3d wrist={ready.x+(end.x-ready.x)*across+side*arc*reach*(stick?.054:.009),
        ready.y+(end.y-ready.y)*reach+arc*(stick?.139:.057),
        ready.z+(end.z-ready.z)*reach+arc*(stick?-.010:.012)};
    target={hip.x+float(wrist.x),hip.y+float(wrist.y),hip.z+float(wrist.z)};
    const auto down=Basis(XMVectorSet(float(-side*.115),stick?.13f:-.12f,1,0),XMVectorSet(float(-side*.22),-1,0,0));
    const auto loose=XMQuaternionRotationMatrix(XMLoadFloat4x4(&orientation)*down);
    const float turn=float(V9Station::Ease((t-.11)/.505));
    rotation.xyzw=XMQuaternionSlerp(loose,rotation.xyzw,turn);
}

// The pilot passes the chair from the lever side. The right hand leads.
// The left elbow stays wide to clear the swinging carrier.
void Characters::Impl::ContactFit::Transfer(const XMFLOAT3& hip,int hand,double load,
                                           XMFLOAT3& target,ozz::math::SimdQuaternion& rotation) const {
    const bool right=hand!=0;
    const double t=V9Station::Ease(right?(load-.04)/.96:(load-.03)/.75);
    const double arc=4.*t*(1.-t);
    const Vec3d rest=right?Vec3d{-.106,.233,.251}:Vec3d{.243,.167,-.018};
    const Vec3d approaching={target.x-hip.x,target.y-hip.y,target.z-hip.z};
    const Vec3d sweep=right?Vec3d{.001,.044,-.049}:Vec3d{.025,.075,.120};
    const double clear=right?0.:V9Station::Ease((load-.35)/.32)*V9Station::CarrierClearance(load,.40);
    const auto wrist=rest*(1.-t)+approaching*t+sweep*arc+Vec3d{.036,.052,.109}*clear;
    target={hip.x+float(wrist.x),hip.y+float(wrist.y),hip.z+float(wrist.z)};
    // Keep the loose hand in line with the forearm over the entering knee.
    const auto reach=right?Vec3d{.48,.02,.88}:Vec3d{.11,-.54,.84};
    const auto palm=right?Vec3d{.42,-.75,-.47}:Vec3d{-.97,-.25,-.14};
    const auto down=Basis(Direction(reach),Direction(palm));
    const auto loose=XMQuaternionRotationMatrix(XMLoadFloat4x4(&orientation)*down);
    // Turn the fingertips above the lever before moving the wrist inwards.
    const double roll=right?t:V9Station::Ease((load-.35)/.56);
    rotation.xyzw=XMQuaternionSlerp(loose,rotation.xyzw,float(roll));
}

ozz::math::SimdQuaternion Characters::Impl::FingerPose::Sample(double grasp) const {
    ozz::math::SimdQuaternion pose;
    const auto full=XMLoadFloat4(&closed);
    pose.xyzw=full;
    if(finger<0 || grasp>=1.)return pose;
    const double t=V9Station::HandTime(grasp,hand);
    // The left thumb must round the end of the bar before the index
    // curls underneath. The right thumb rests on the cap last.
    const float spread=float(V9Station::Ease((t-.18)/.27));
    const double start=finger==4 ? .07*hand : .012*(3-finger);
    const double lag=start+.018*segment;
    const float curl=float(V9Station::Ease((t-.645-lag)/.245));
    const auto loose=XMQuaternionSlerp(XMLoadFloat4(&relaxed),XMLoadFloat4(&open),spread);
    pose.xyzw=XMQuaternionSlerp(loose,full,curl);
    return pose;
}

bool Characters::FitPilot(const Model& m) {
    auto& p=*mImpl;
    auto joint=[&](const std::string& name){
        auto it=std::find(mJointNames.begin(),mJointNames.end(),"mixamorig:"+name);
        return it==mJointNames.end()?-1:int(it-mJointNames.begin());
    };
    auto bind=[&](int j){
        XMFLOAT4X4 v;
        std::memcpy(&v,m.invBind[j].c,sizeof(v));
        return XMMatrixInverse(nullptr,XMLoadFloat4x4(&v));
    };
    auto local=[&](int child,int parent,FXMMATRIX flex){
        // Keep authored local translations, including asymmetric finger lengths.
        const auto rotation=Axes(bind(child))*flex*XMMatrixTranspose(Axes(bind(parent)));
        XMFLOAT4 q;
        XMStoreFloat4(&q,XMQuaternionNormalize(XMQuaternionRotationMatrix(rotation)));
        return q;
    };
    for(int i=0;i<2;++i){
        const std::string side=i?"Right":"Left",hand=side+"Hand";
        const int wrist=joint(hand),index=joint(hand+"Index1"),little=joint(hand+"Pinky1");
        const int foot=joint(side+"Foot"),toe=joint(side+"ToeBase");
        if(wrist<0||index<0||little<0||foot<0||toe<0||p.playerArms[i].upper<0||p.playerArms[i].forearm<0)return false;

        const auto a=bind(index).r[3], b=bind(little).r[3];
        const auto w=bind(wrist);
        const auto reach=XMVector3Normalize(XMVectorSubtract(XMVectorScale(XMVectorAdd(a,b),.5f),w.r[3]));
        const auto across=XMVectorSubtract(a,b);
        const auto inward=XMVectorScale(XMVector3Normalize(XMVector3Cross(reach,across)),i?-1.f:1.f);
        const auto palm=Basis(reach,inward);
        if(XMVectorGetX(XMVector3LengthSq(palm.r[2]))<.99f)return false;
        auto& grip=p.grips[i];
        grip.offset={-float(V9Station::GripDepth),-float(V9Station::PalmClearance),0};
        XMStoreFloat4x4(&grip.orientation,Axes(w)*XMMatrixTranspose(palm));

        // A cylindrical grip. Flex the three phalanges around the bar in
        // the palm frame. The thumb opposes the other fingers independently.
        const char* names[]={"Index","Middle","Ring","Pinky","Thumb"};
        // Flexion in degrees, fitted to the regenerated pads in CharacterHands.inl.
        const float lever[5][3]={{48,70,45},{44,60,36},{40,57,43},{57,63,38},{15,56,55}};
        const float stick[5][3]={{37,49,37},{55,51,41},{59,45,36},{50,44,37},{-51,43,43}};
        const auto& flexion=i?stick:lever;
        // A loose cascade in transit, opening to clear the grip before
        // contact. Preserve a little flexion even on the extended fingertip.
        const float relaxed[5][3]={{7,11,6},{7,15,7},{10,18,8},{15,21,10},{0,8,7}};
        const float open[5][3]={{3,6,3},{4,7,3},{5,9,4},{7,12,6},{0,4,5}};
        for(int finger=0;finger<5;++finger){
            int parent=wrist;
            const auto axis=finger==4?(i?inward:reach):palm.r[2];
            auto closeAxis=axis;
            for(int j=0;j<3;++j){
                const int child=joint(hand+names[finger]+std::to_string(j+1));
                if(child<0||m.skeleton->joint_parents()[m.meshToOzz[child]]!=m.meshToOzz[parent])return false;
                const auto angle=[&](float degrees) {
                    return local(child,parent,XMMatrixRotationAxis(axis,XMConvertToRadians(degrees)));
                };
                // The left thumb wraps around the lever end. Its two outer
                // joints flex across its metacarpal towards the other pads.
                if(!i && finger==4 && j==1){
                    const auto thumb=XMVectorSubtract(bind(child).r[3],bind(parent).r[3]);
                    closeAxis=XMVector3Normalize(XMVector3Cross(thumb,palm.r[2]));
                }
                auto close=XMMatrixRotationAxis(closeAxis,XMConvertToRadians(flexion[finger][j]));
                if(finger==4 && j==0){
                    if(!i)close*=XMMatrixRotationAxis(inward,XMConvertToRadians(17.f));
                    close*=XMMatrixRotationAxis(palm.r[2],XMConvertToRadians(i?-11.f:28.f));
                }
                // Angle the little finger onto the tapered end of each grip.
                if(finger==3 && j==0)
                    close=XMMatrixRotationAxis(inward,XMConvertToRadians(i?7.f:8.f))*close;
                const bool oppose=i==1 && finger==4 && j==0;
                p.pilotFingers.push_back({m.meshToOzz[child],i,finger,j,
                    angle(oppose?-12.f:relaxed[finger][j]),angle(oppose?-49.f:open[finger][j]),
                    local(child,parent,close)});
                parent=child;
            }
        }

        // Register each ankle to the middle of the measured sole, rather
        // than placing the ankle pivot itself on the pedal surface.
        auto& pedal=p.pedals[i];
        const auto footBind=bind(foot);
        // A small part of the left tread is weighted to the shin. Account
        // for its measured offset on the inclined pedal with this knee pose.
        const auto centre=XMVectorSet(i?-.166f:.166f,i?0.f:-.0009f,-.006f,1);
        const auto toSole=XMMatrixTranspose(Basis(XMVectorSet(0,0,1,0),XMVectorSet(0,1,0,0)));
        XMStoreFloat3(&pedal.offset,XMVector3TransformNormal(XMVectorSubtract(footBind.r[3],centre),toSole));
        XMStoreFloat4x4(&pedal.orientation,Axes(footBind)*toSole);
        const auto flat=local(toe,foot,XMMatrixIdentity());
        p.pilotFingers.push_back({m.meshToOzz[toe],i,-1,0,flat,flat,flat});
    }
    return true;
}
