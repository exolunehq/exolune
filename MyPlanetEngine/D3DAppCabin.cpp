// The parked shuttle uses the same VSX basis as its skin, passengers and pilot.
#include "D3DApp.h"
#include "V9Cabin.h"
#include "V9Seats.h"

Vec3d D3DApp::CabinLocal(Vec3d v) const {
    return {Dot(v,Cross(mShipForward,mShipUp)), -Dot(v,mShipForward), Dot(v,mShipUp)};
}

Vec3d D3DApp::CabinPoint(Vec3d p) const {
    return mShipPos+Cross(mShipForward,mShipUp)*p.x-mShipForward*p.y+mShipUp*p.z;
}

void D3DApp::BindCabinFloor(Vec3d centre,double radius) {
    mWalkTerrain.fixture={};
    if (!mShip.Ready() || !mShip.HasTransportRig() || !mTransport.GroundLocked()) return;
    // The unraised patch centre may be hundreds of metres below the apron.
    if (Length(SurfaceUp(mShipPos)-SurfaceUp(mWalkFoot))*radius>12. || Length(SurfaceCentre(mShipPos)-centre)>1.) return;
    // Both origins must follow the same moon between probing and walking.
    // Freeze their body-relative offsets, never an old inertial centre.
    const Vec3d patch=mWalkPatchCentre-centre, ship=mShipPos-centre;
    mWalkTerrain.fixture=[this,patch,ship,radius](double x,double y,double ground) {
        WalkTerrain::Fixture hit;
        const Vec3d ray=Normalize(patch+mWalkPatchX*x+mWalkPatchY*y);
        const Vec3d p=CabinLocal(ray*(radius+ground)-ship);
        const double vertical=Dot(ray,mShipUp);
        if (vertical<.8 || std::abs(p.z-V9Cabin::Ground)>3.) return hit;
        auto c=V9Cabin::Sample(p.x,p.y,p.z,mTransport.CanWalk(),mCabin.Open());
        // On a sloped landing, intersect the radial walking column with the
        // raised deck before deciding which side of a jamb the foot lies on.
        if (c.support && vertical<.999999) {
            const Vec3d q=p+CabinLocal(ray)*((c.floor-p.z)/vertical);
            c=V9Cabin::Sample(q.x,q.y,p.z,mTransport.CanWalk(),mCabin.Open());
        }
        hit.blocked=c.blocked;
        if (c.blocked) {
            const Vec3d n=Cross(mShipForward,mShipUp)*c.normal.x-mShipForward*c.normal.y;
            hit.nx=Dot(n,mWalkPatchX);
            hit.ny=Dot(n,mWalkPatchY);
            hit.penetration=c.penetration;
        }
        hit.support=c.support;
        if (c.support) hit.floor=ground+(c.floor-p.z)/vertical;
        if (c.ceiling<1.e19) hit.ceiling=ground+(c.ceiling-p.z)/vertical;
        return hit;
    };
}

bool D3DApp::OnShuttle(bool* inside) const {
    if (!mWalkTerrain.fixture || mView!=View::Walk || !mTransport.GroundLocked()) return false;
    const Vec3d p=CabinLocal(mWalkFoot-mShipPos);
    const auto c=V9Cabin::Sample(p.x,p.y,V9Cabin::Ground,mTransport.CanWalk(),mCabin.Open());
    if (inside) *inside=c.inside;
    return c.support && p.z>=c.floor-Walker::MaxStep && p.z<c.ceiling;
}

bool D3DApp::UpdateCabin(float dt) {
    mCabin.door=mCabin.pilot=false;
    const bool usingSeat=mSeated || mSeatBlend>0;
    if (!usingSeat) mCabin.seat=-1;
    if (!mShip.Ready() || !mShip.HasTransportRig()) return false;
    using Id=Gameplay::SequenceId;
    using Phase=Gameplay::SequencePhase;
    const auto boarding=mGameplay.State(Id::ShuttleBoarding).phase;
    const auto leaving=mGameplay.State(Id::ShuttleDisembark).phase;
    const bool cast=boarding==Phase::Running || boarding==Phase::Completed;
    const bool moving=boarding==Phase::Running || (leaving==Phase::Running && mCharacters.ReservedPassengerSeats()!=0);
    const bool walking=mView==View::Walk && mTransport.CanWalk() && mWalkTerrain.fixture;
    const Vec3d foot=walking ? CabinLocal(mWalkFoot-mShipPos) : Vec3d{};
    const double gap=foot.y-V9Cabin::DoorY;
    const bool inDoor=walking && mCabin.travel>0 && std::abs(gap)<Walker::Radius+.12 && std::abs(foot.x)<V9Cabin::DoorHalf
                      && foot.z>=V9Cabin::Deck-.1;
    if (!mTransport.CanWalk()) mCabin.requested=false;
    mCabin.automatic=mTransport.CanWalk() && (moving || inDoor);
    const bool open=mCabin.requested || mCabin.automatic;
    mCabin.travel=std::max(0.,std::min(1.,mCabin.travel+(open?1.:-1.)*dt/.72));
    if (mTransfer.active) return true;
    bool inside=false;
    if (!walking || !OnShuttle(&inside)) return false;
    if (usingSeat || !inside || !mWalker.grounded) return true;
    const Vec3d look=CabinLocal(mCamForward);
    // Door reach is bilateral. Never advertise closing on a body in the throat.
    const bool axial=std::abs(look.y)>std::abs(look.x);
    if (!mCabin.automatic && axial && std::abs(gap)<1.45 && std::abs(foot.x)<.72
        && (gap>0 ? -look.y : look.y)>.38) {
        mCabin.door=true;
        mDoorTargetOpen=mCabin.requested;
        return true;
    }
    // Both transfers start standing, with the feet planted in the aisle.
    if (gap>=0 || mWalker.eye<Walker::Eye-.05) return true;
    if (axial && foot.y<V9Cabin::PilotBack+1.12 && look.y<-.35 && std::abs(foot.x)<.55) {
        mCabin.pilot=true;
        return true;
    }
    const int id=V9Seats::Find(foot,look,cast ? mCharacters.ReservedPassengerSeats() : 0u);
    if (id>=0) {
        const auto s=V9Seats::Get(id);
        mCabin.seat=id;
        mSeatBase=CabinPoint(s.base);
        mSeatEye=CabinPoint(s.eye);
        mSeatCorner=CabinPoint(s.corner);
        mSeatApproach=CabinPoint(s.approach);
        mSeatCushion=s.cushion;
        mSeatForward=mShipForward;
        mSeatAvailable=true;
    }
    return true;
}

bool D3DApp::UseWalkAction() {
    if(Driving() || NearbyRover()>=0)return ToggleRover();
    if (mTransfer.active) { ToggleWalking(); return true; }
    if (ToggleSeat()) return true;
    if (mSeatBlend>0) return false;
    if (mCabin.door) {
        mDoorTargetOpen=mCabin.requested=!mCabin.requested;
        if (mAudioReady && !mSettings.Automated()) {
            const Vec3d p=CabinPoint({0,V9Cabin::DoorY,V9Cabin::Deck+1.});
            const double at[]={p.x,p.y,p.z};
            mAudio.Door(mCabin.requested,true,at);
        }
        return true;
    }
    if (mCabin.pilot) {
        ToggleWalking();
        return true;
    }
    return ToggleNearbyDoor();
}

void D3DApp::BeginTransfer(bool entering) {
    // Both endpoints are measured in ship space. A moving moon can then
    // carry the hull without injecting its orbital velocity into the step.
    auto standing=V9Transfer::Sample(0,!entering);
    auto sitting=V9Transfer::Sample(1,!entering);
    auto capture=[&](V9Transfer::Pose& pose,Vec3d eye,Vec3d forward,Vec3d up) {
        const auto look=CabinLocal(forward);
        pose.eye=CabinLocal(eye-mShipPos);
        pose.yaw=std::atan2(-look.x,-look.y);
        pose.pitch=std::atan2(look.z,std::hypot(look.x,look.y));
        const Vec3d level=mShipUp-forward*look.z;
        pose.roll=std::atan2(Dot(Cross(level,up),forward),Dot(level,up));
    };
    if (entering) {
        capture(standing,mCamPos,mCamForward,mCamUp);
        standing.foot=CabinLocal(mWalkFoot-mShipPos);
        standing.height=mWalker.eye+mCabin.stepOffset;
        standing.heading=standing.yaw;
        mWalkVelocity={};
        mWalker.vx=mWalker.vy=mWalker.vertical=0;
    } else {
        capture(sitting,mCamPos,mCamForward,mCamUp);
        // The aisle is on a known, rigid deck. Refresh the walking patch in
        // the regular asynchronous queue while standing up.
        mWalkFoot=CabinPoint(V9Transfer::Aisle);
        PrepareWalker(SurfaceAltitude(mWalkFoot),Walker::Eye);
        const auto up=SurfaceUp(mWalkFoot);
        const auto aft=Normalize(up*Dot(mShipForward,up)-mShipForward);
        capture(standing,mWalkFoot+up*mWalker.eye,Rotate(aft,Cross(up,aft),-standing.pitch),up);
        mWalkPatchValid=mWalkProbePending=false;
        SetView(View::Walk,true);
    }
    if (mWeaponState.IsEquipped()) {
        if (mAudioReady && (!mSettings.Automated() || mFlightAudio)) mAudio.WeaponFoley(WeaponFoleyKind::Stow);
        HolsterWeapon(true);
    }
    mWalkJump=false;
    mCabin.pilot=mSeatAvailable=false;
    mTransfer.Start(entering,standing,sitting);
}

void D3DApp::UpdateTransfer(double dt) {
    const auto before=mTransfer.Current();
    if (!mTransport.CanWalk()) mTransfer.toPilot=true;
    mTransfer.Advance(dt,mRawDx*.002,mRawDy*.002);
    mRawDx=mRawDy=0;
    const auto p=mTransfer.Current();
    const auto flat=Rotate(mShipForward,mShipUp,p.yaw);
    const auto right=Cross(mShipUp,flat);
    mCamPos=CabinPoint(p.eye);
    mCamForward=Rotate(flat,right,-p.pitch);
    mCamUp=Rotate(Rotate(mShipUp,right,-p.pitch),mCamForward,p.roll);
    // Use the ordinary metal contacts on each change of support.
    auto contact=[&](double travel){return std::floor(mWalker.Gait()+travel/V9Transfer::Stride);};
    if(contact(before.travel)!=contact(p.travel)) EmitFootstep(.52f);
    if (mTransfer.active || !mTransfer.toPilot) return;

    // Change input ownership only when the rendered eye already matches
    // the first frame of the hand gesture. No teleport or history reset.
    const bool preserveLook=mTransfer.departing &&
        std::abs(p.yaw)+std::abs(p.pitch-V9Station::HandsPitch)>.001;
    SetView(View::Cockpit,true);
    mHeadYaw=p.yaw;
    mHeadPitch=p.pitch;
    if (preserveLook) {
        mPilotGrip.glance=false;
        mHeadKept=true;
    }
    if (mTransportGroundKnown) mGroundHeight=mTransportGround;
    UpdateShipCamera(0);
}
