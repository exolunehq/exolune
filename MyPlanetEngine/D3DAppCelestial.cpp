#include "D3DApp.h"
#include "CelestialSystem.h"
#include <algorithm>
namespace {
Airless::Vec MoonVec(Vec3d p) {return {p.x,p.y,p.z};}
Vec3d WorldVec(Airless::Vec p) {return {p.x,p.y,p.z};}
}
int D3DApp::MoonAt(Vec3d position) const {
    return mMoonFrameValid?Airless::NearbyMoon(mMoonCentres,MoonVec(position)):-1;
}
bool D3DApp::NearMoon(Vec3d position) const {return MoonAt(position)>=0;}
void D3DApp::SelectMoon(int moon) {
    if(mActiveMoon!=moon) {
        mTerrainKept=mScreenKept=mHistoryValid=mCloudHistoryValid=false;mMeshFrozen=false;
        mWalkPatchValid=mWalkProbePending=false;mWorldValid=mWorldWeatherValid=mWeatherFilterValid=mWorldPending=false;
        mGroundHeight=0;mOceanElevation=-1000;mWaveReset=true;
        mPlanetPlantPlacement.Reset();mAudio.ResetWorld();ResetFlightContact();
    }
    mActiveMoon=moon;
    if(moon>=0){mMoonSurface=Airless::MoonSurface(unsigned(moon));mMoonCentre=WorldVec(mMoonCentres[moon]);}
}
Vec3d D3DApp::SurfaceCentre(Vec3d position) const {
    const int moon=MoonAt(position);return moon>=0?WorldVec(mMoonCentres[moon]):Vec3d{};
}
Vec3d D3DApp::SurfaceUp(Vec3d position) const {
    const Vec3d earth=Normalize(position);
    const int moon=MoonAt(position);if(moon<0)return earth;
    const Vec3d relative=position-WorldVec(mMoonCentres[moon]);
    const double radius=Celestial::Moons[moon].radius;
    const double blend=Celestial::MoonFrameWeight(Length(relative),radius);
    const Vec3d lunar=Normalize(relative);
    const double cosine=std::min(std::max(Dot(earth,lunar),-1.0),1.0);
    Vec3d axis=Cross(earth,lunar);
    if(Length(axis)<1e-8) {
        if(cosine>0)return earth;
        axis=Cross(std::abs(earth.y)<.9?Vec3d{0,1,0}:Vec3d{1,0,0},earth);
    }
    // A straight approach from Exolune has opposite verticals. Normalized linear interpolation
    // would vanish halfway through the handover and abruptly turn the observer upside down.
    return Normalize(Rotate(earth,Normalize(axis),std::acos(cosine)*blend));
}
double D3DApp::SurfaceRadius(Vec3d position) const {
    const int moon=MoonAt(position);return moon>=0?Celestial::Moons[moon].radius:PlanetRadius;
}
double D3DApp::SurfaceAltitude(Vec3d position) const {return Length(position-SurfaceCentre(position))-SurfaceRadius(position);}
bool D3DApp::CelestialRect(Vec3d centre,double radius,D3D12_RECT& rectangle) const {
    const Vec3d forward=Normalize(mCamForward),vertical=mCamUp;
    const Vec3d right=Normalize(Cross(vertical,forward)),up=Cross(forward,right),delta=centre-mCamPos;
    const double z=Dot(delta,forward);
    if(z+radius<=0)return false;
    rectangle={0,0,LONG(mClientWidth),LONG(mClientHeight)};
    if(z<=radius+.05)return true;
    const double tanY=std::tan(ViewFov()*XM_PI/360),tanX=tanY*double(mClientWidth)/mClientHeight;
    auto bounds=[&](double v,double tangent,double size,bool invert) {
        double lo=1e30,hi=-1e30;
        for(double a:{v-radius,v+radius})for(double b:{z-radius,z+radius}) {
            const double p=(.5+(invert?-.5:.5)*a/(b*tangent))*size;
            lo=std::min(lo,p);hi=std::max(hi,p);
        }
        return std::array<LONG,2>{LONG(std::min(std::max(std::floor(lo)-2,0.0),size)),LONG(std::min(std::max(std::ceil(hi)+2,0.0),size))};
    };
    const auto x=bounds(Dot(delta,right),tanX,mClientWidth,false),y=bounds(Dot(delta,up),tanY,mClientHeight,true);
    rectangle={x[0],y[0],x[1],y[1]};return rectangle.right>rectangle.left && rectangle.bottom>rectangle.top;
}
void D3DApp::UpdateCelestialFrame() {
    const auto bodies=Celestial::System(mWeatherTime,{mSunDir.x,mSunDir.y,mSunDir.z});
    const bool levelCamera = mView == View::Free && mCameraMode != CameraMode::Free;
    const bool orbitLocked = levelCamera && mCameraBody >= 0;
    // Each observer follows its own nearby body; a free camera cannot tow a ship on another moon.
    // Distant spacecraft keep their inertial position. Cine supplies an explicit pose each frame.
    if(mMoonFrameValid && mCine.empty()) {
        auto transport=[&](Vec3d& position,Vec3d* previous=nullptr,bool shipFrame=false) {
            const int moon=MoonAt(position);if(moon<0)return;
            const auto& p=bodies[moon].position;
            const Vec3d centre=WorldVec(mMoonCentres[moon]);
            const double carried=shipFrame?Celestial::MoonFrameWeight(Length(position-centre),Celestial::Moons[moon].radius):1;
            const Vec3d motion=(Vec3d{p.x*1000,p.y*1000,p.z*1000}-centre)*carried;
            position=position+motion;if(previous)*previous=*previous+motion;
        };
        if (!orbitLocked) transport(mCamPos,&mPrevCamPos,mView!=View::Free && mView!=View::Walk);
        transport(mShipPos,&mPrevShipPos,true);
        if (mFlightSlideBody==1 && Dot(mFlightSlideNormal,mFlightSlideNormal)>.5)
            transport(mFlightSlideOrigin,nullptr,true);
        const Vec3d previousFoot=mWalkFoot;
        transport(mWalkFoot);transport(mWalkReturnPos);transport(mWalkPatchCentre);
        if (mView==View::Walk) mCharacters.CarryWalker(mWalkFoot-previousFoot);
        transport(mWalkSafeFoot);
        // A live input may accept the previous frame's offer just after the
        // body moves. Carry the offered approach as well as an occupied one.
        if (mSeatAvailable || mSeated || mSeatBlend>0) {
            transport(mSeatCorner); transport(mSeatApproach);
            transport(mSeatBase); transport(mSeatEye);
        }
    }
    if (mView == View::Free) {
        if (!orbitLocked)
            mCameraBody = Celestial::NearestOrbitBody(bodies, {mCamPos.x*.001, mCamPos.y*.001, mCamPos.z*.001});
        Vec3d centre = {};
        mCameraRadius = PlanetRadius;
        if (mCameraBody != Celestial::Exolune) {
            const auto& body = bodies[mCameraBody];
            centre = {body.position.x*1000, body.position.y*1000, body.position.z*1000};
            mCameraRadius = body.radius * 1000;
        }
        if (orbitLocked) {
            const Vec3d motion = centre - mCameraCentre;
            mCamPos = mCamPos + motion;
            mPrevCamPos = mPrevCamPos + motion;
        } else if (levelCamera) {
            mOrbitFrame.Align(mCamPos - centre, mCamForward, mCamUp);
        }
        mCameraCentre = centre;
    }
    for(unsigned i=0;i<Celestial::MoonCount;++i) {
        const auto& p=bodies[i].position;mMoonCentres[i]={p.x*1000,p.y*1000,p.z*1000};
    }
    mMoonFrameValid=true;SelectMoon(MoonAt(mCamPos));
    if(mActiveMoon>=0)mGroundHeight=mMoonSurface.Height(MoonVec(mCamPos-mMoonCentre));
}
void D3DApp::PlaceMoonCamera(double latitude,double longitude,double pitchDown,double heading,double clearance,unsigned moon) {
    UpdateCelestialFrame();
    PlaceCamera(latitude,longitude,pitchDown,heading,0);
    SelectMoon(int(moon));
    const Vec3d up=LatLonToDir(latitude,longitude);
    const double ground=mMoonSurface.Height(MoonVec(up));
    mCamPos=mMoonCentre+up*(mMoonSurface.radius+ground+clearance);
    mGroundHeight=ground;mOceanElevation=-1000;
    mHistoryValid=mCloudHistoryValid=false;mTerrainKept=false;mWaveReset=true;++mTeleportGen;
    ResetFlightContact();
}
void D3DApp::MoonFlightContact(const FlightPose& before) {
    const bool ship=mView!=View::Free && mView!=View::Walk && !(mShip.HasTransportRig() && mTransport.GroundLocked());
    if(mView==View::Walk || !mCine.empty())return;
    const Vec3d from=ship?before.ship:before.camera;
    double hull=ship?double(Ship::Radius)+std::hypot(double(mShip.Profile().centreY),double(mShip.Profile().centreZ)):.25;
    unsigned samples=Airless::ContactSamples;
    for(unsigned i=0;i<Celestial::MoonCount;++i) {
        const Vec3d centre=WorldVec(mMoonCentres[i]),to=ship?mShipPos:mCamPos;
        const Vec3d relative=from-centre,delta=to-from;
        const double t=std::min(std::max(-Dot(relative,delta)/std::max(Dot(delta,delta),1e-12),0.0),1.0);
        const auto surface=Airless::MoonSurface(i);
        if(Length(relative+delta*t)>surface.radius+20000)continue;
        if (ship && mShip.HasTransportRig()) {
            const Vec3d normal=WorldVec(surface.Normal(MoonVec(relative)));
            // Sweep multiplies a generic sphere radius by HullPadding. The articulated hull
            // already supplies its physical support depth along the terrain normal.
            const double depth=std::max(TransportDepth(before.shipForward,before.shipUp,normal),
                                        TransportDepth(mShipForward,mShipUp,normal));
            const Vec3d vertical=Normalize(to-centre);
            hull=depth/(Airless::HullPadding*std::max(.2,Dot(vertical,normal)));
            const double clearance=Length(to-centre)-surface.radius-surface.Height(MoonVec(to-centre));
            if (clearance<12 && Length(mShipVelocity)<8 && mTransport.position[TransportEquipment::Gear]==1) {
                const auto site=CurrentLandingSite();
                if (Landable(site) && Dot(site.normal,mShipUp)>.95) {
                    // A crater under the keel can have a different slope from the three feet.
                    // Use their measured plane for the legs and keep the belly's own clearance.
                    TransportEquipment belly=mTransport;
                    belly.position[TransportEquipment::Gear]=0;
                    const double bellyDepth=mShip.TransportDepth({float(Dot(Cross(mShipForward,mShipUp),vertical)),
                        -float(Dot(mShipForward,vertical)),float(Dot(mShipUp,vertical))},belly);
                    const double footDepth=clearance-PadGap(site,to,mShipForward,mShipUp)/Dot(site.normal,vertical);
                    hull=std::max(bellyDepth,footDepth)/Airless::HullPadding;
                }
            }
        }
        const Vec3d accepted=centre+WorldVec(surface.Sweep(MoonVec(relative),MoonVec(to-centre),hull,&samples));
        const Vec3d correction=accepted-to;
        mCamPos=mCamPos+correction;if(ship)mShipPos=accepted;
        if(Length(correction)>.001 && ship) {
            const Vec3d normal=WorldVec(surface.Normal(MoonVec(accepted-centre)));
            const double into=Dot(mShipVelocity,normal);
            if(into<0) {
                mShipVelocity=mShipVelocity-normal*into;
                mShipContactImpulse=mShipContactImpulse-normal*into;
                mFlightSlideNormal=normal;mFlightSlideOrigin=accepted;mFlightSlideBody=1;
            }
        }
        if(mView==View::Chase) mCamPos=centre+WorldVec(surface.Sweep(MoonVec(before.camera-centre),MoonVec(mCamPos-centre),.25,&samples));
    }
    SelectMoon(MoonAt(mCamPos));
    if(mActiveMoon>=0)mGroundHeight=mMoonSurface.Height(MoonVec(mCamPos-mMoonCentre));
}
