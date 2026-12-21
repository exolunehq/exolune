// Remote ferry. Keep the one playable rig and leave the listener and camera with the walker.
#include "D3DApp.h"
#include "V9Cabin.h"
#include <iomanip>
#include <sstream>

namespace {
using Stage=V9Recall::Stage;
using Phase=TransportEquipment::Phase;
using Rig=TransportEquipment;
double Azimuth(Vec3d vector,Vec3d up){
    const auto north=Mission::Detail::Level(kNorth,up,{1,0,0});
    return std::fmod(360.+180./Mission::Pi*std::atan2(Dot(vector,Cross(up,north)),Dot(vector,north)),360.);
}
}

const char* D3DApp::V9RecallState() const {
    if(!mRecall.active)return mTransport.GroundLocked()?"parked":"idle";
    if(mRecall.closing)return "departure";
    switch(mRecall.flight.stage){
    case Stage::Lift:return "climb";
    case Stage::Transit:return "transit";
    case Stage::Approach:return "approach";
    case Stage::Final:return "descent";
    case Stage::Hover:return "hover";
    default:return "opening";
    }
}

void D3DApp::WriteV9Recall(std::ostream& out) const {
    out<<",\"recall\":\""<<V9RecallState()<<"\",\"target_body\":"<<(mRecall.active?mRecall.body:MoonAt(mShipPos))
       <<",\"off_pad\":"<<(mRecall.offPad?"true":"false")
       <<",\"gear\":"<<mTransport.position[Rig::Gear]<<",\"hatch\":"<<mTransport.position[Rig::Hatch];
    if(mRecall.active){
        out<<",\"remaining_m\":"<<mRecall.flight.distance;
        if(mRecall.flight.stage!=Stage::Hover)
            out<<",\"eta_touchdown_s\":"<<mRecall.flight.Remaining()+(mRecall.closing?3.*mTransport.position[Rig::Hatch]:0.);
    }
}

std::string D3DApp::V9RecallReply() const {
    std::ostringstream s;
    const auto delta=mShipPos-mWalkFoot;
    s<<std::setprecision(12)<<"ok\t{\"vehicle\":\"V9\",\"status\":\""
     <<(mRecall.active?"en_route":mRecall.offPad?"parked_off_pad":"parked_at_pad")
     <<"\",\"distance_m\":"<<Length(delta)<<",\"bearing_deg\":"<<Azimuth(delta,SurfaceUp(mWalkFoot))
     <<",\"ramp_open\":"<<(mTransport.CanWalk()?"true":"false");
    WriteV9Recall(s);
    if(mRecall.active)s<<",\"confirmation\":\"Rappel en cours. Annoncez le départ ou l'approche. Attendez ramp_open=true avant de proposer l'embarquement.\"";
    if(mRecall.offPad)s<<",\"warning\":\"Site hors aire aménagée.\"";
    return s.str()+"}";
}

std::string D3DApp::RequestV9Recall(int body, Vec3d deck, Vec3d up, Vec3d forward, bool offPad) {
    // A cold start on foot has no previous pilot pose. The normal home berth
    // is the only fallback, and only after the destination has passed its checks.
    if(Length(mShipPos)<1.){
        const auto ground=mGroundHeight;
        ParkTransportAtSpaceport(false);
        mGroundHeight=ground;
    }
    if(mTransport.CanWalk() && offPad && Length(mShipPos-mWalkFoot)<14. && mRecall.offPad){
        NotifyComputer(L"V9 déjà sur place. Passerelle ouverte.");
        return V9RecallReply();
    }
    const auto world=MissionWorld();
    Recall next;
    const auto finish=deck+up*Rig::PadDepth;
    if(!next.flight.Begin(world,MoonAt(mShipPos),{mShipPos,mShipForward,mShipUp},
                         body,{finish,forward,up},mShipVelocity))
        return "error\tTrajet de rappel indisponible.";
    next.body=body;
    next.offPad=offPad;
    next.deck=deck-world.bodies[body+1].centre;
    next.up=up;
    next.forward=forward;
    if(mTransport.CanWalk() && Length(finish-mShipPos)<.5){
        mRecall=next;
        NotifyComputer(L"V9 déjà sur place. Passerelle ouverte.");
        return V9RecallReply();
    }
    next.active=true;
    next.closing=mTransport.GroundLocked();
    mRecall=next;
    mTransport.Automatic();
    if(mRecall.closing)mTransport.SetPhase(Phase::Closing);
    mComputerSettled=false;
    mLandingSite={};
    mRecall.notice=mClock+2.;
    NotifyComputer(offPad?L"V9 rappelée · destination hors aire.":L"V9 rappelée vers l'aire la plus proche.");
    return V9RecallReply();
}

void D3DApp::AdvanceV9Recall(double dt){
    auto& r=mRecall;
    auto& flight=r.flight;
    const auto world=MissionWorld();
    const auto deck=world.bodies[r.body+1].centre+r.deck;
    const auto equipment=[&](double clearance){
        const double speed=Length(mShipVelocity);
        const double density=FlightDynamics::DensityAtAltitude(Length(mShipPos)-PlanetRadius);
        mTransport.Advance(dt,clearance,-Dot(mShipVelocity,SurfaceUp(mShipPos)),speed,density,
            speed*std::sqrt(std::max(0.,density)/1.225),.5*density*speed*speed,0.,0.,false);
    };
    if(flight.stage==Stage::Parked){
        equipment(0.);
        if(mTransport.CanWalk()){
            r.active=false;
            if(mWalkPatchValid)BindCabinFloor(SurfaceCentre(mWalkFoot),SurfaceRadius(mWalkFoot));
            NotifyComputer(L"V9 posée · passerelle ouverte à "+
                std::to_wstring(std::lround(Length(CabinPoint({0,V9Cabin::StairEnd+1.,V9Cabin::Ground})-mWalkFoot)))+L" m.");
        }
        return;
    }
    if(r.closing){
        flight.Advance(0.,world,true);
        mShipPos=flight.pose.position;
        equipment(0.);
        if(mTransport.position[Rig::Hatch]>0. || DomeBlockingTakeoff())return;
        r.closing=false;
        mTransport.SetPhase(Phase::Takeoff);
        ShipSound(ShipCue::Ignition);
        if(mWalkPatchValid)BindCabinFloor(SurfaceCentre(mWalkFoot),SurfaceRadius(mWalkFoot));
        return;
    }

    // Recheck dynamic obstructions even if the player walked away from the original call site.
    bool clear=mTransport.position[Rig::Gear]>=.9999 && (!mTwinDrawn || Length(mTwinPos-deck)>=20.);
    const auto delta=mWalkFoot-deck;
    if(Length(delta)<12.){
        const auto sample=V9Cabin::Sample(Dot(delta,Cross(r.forward,r.up)),-Dot(delta,r.forward),
            V9Cabin::Ground+Dot(delta,r.up),true,0.);
        if(Length(delta)<6. || sample.blocked || sample.support || sample.ceiling<V9Cabin::Ground+Walker::Eye)clear=false;
    }
    if(r.body==int(MoonCityBody)){
        Vec3d point,e,n,u;
        for(size_t i=0;i<mMoonCity.RoverCount();++i){
            const auto& rover=mMoonCity.Rover(i);
            if(CityPoint(r.body,rover.x,rover.y,rover.z,point,e,n,u) && Length(point-deck)<12.)clear=false;
        }
        for(const auto& pad:mDomes)
            if(CityPoint(r.body,pad.spec[0],pad.spec[1],pad.spec[2],point,e,n,u)
               && Length(point-deck)<pad.spec[3] && pad.open<.99)clear=false;
    }
    const auto previous=flight.stage;
    const auto velocity=mShipVelocity;
    if(flight.Advance(dt,world,clear)){
        // Begin opening only at rest on the verified three-foot plane.
        ParkTransport(deck,r.up,r.forward,true);
        ShipSound(ShipCue::Touchdown,.65f);
        mTransportGroundKnown=mComputerSettled=true;
        mTransportGround=SurfaceAltitude(deck);
        mComputerGroundOrigin=mShipPos-SurfaceCentre(mShipPos);
        if(mWalkPatchValid)BindCabinFloor(SurfaceCentre(mWalkFoot),SurfaceRadius(mWalkFoot));
        NotifyComputer(L"V9 posée · déploiement de la passerelle.");
        return;
    }
    mShipPos=flight.pose.position;
    mShipForward=flight.pose.forward;
    mShipUp=flight.pose.up;
    mShipVelocity=flight.velocity;
    const auto phase=flight.stage==Stage::Lift?Phase::Takeoff:flight.stage==Stage::Transit?Phase::Flight:Phase::Approach;
    if(mTransport.phase!=phase)mTransport.SetPhase(phase);
    if(phase==Phase::Approach){
        mTransportGroundKnown=true;
        mTransportGround=SurfaceAltitude(deck);
    }else if(phase==Phase::Flight)mTransportGroundKnown=false;
    equipment(mTransportGroundKnown?SurfaceAltitude(mShipPos)-mTransportGround:1000.);
    const auto accel=(mShipVelocity-velocity)*(1./std::max(.001,dt));
    const auto jet=[](double x){return FlightDynamics::Clamp(x,-1.,1.);};
    const double lift=std::max(.12,jet(.51+Dot(accel,mShipUp)*.039));
    mTransportExhaust.Advance(dt,jet(Dot(accel,mShipForward)*.035),lift,
        jet(Dot(accel,Cross(mShipUp,mShipForward))*.04),false,lift*TransportExhaust::TrimShare);
    if(previous!=flight.stage || mClock>=r.notice){
        const auto range=Length(mShipPos-mWalkFoot);
        const auto bearing=std::lround(Azimuth(mShipPos-mWalkFoot,SurfaceUp(mWalkFoot)))%360;
        const wchar_t* phaseText=flight.stage==Stage::Hover?L"Stationnaire · libérez la zone de pose":
            flight.stage==Stage::Final?L"Descente":flight.stage==Stage::Approach?L"Approche":
            flight.stage==Stage::Lift?L"Décollage":L"En route";
        mComputerNotice=std::wstring(L"V9 · ")+phaseText+L" · "+std::to_wstring(bearing)+L"° · "+
            (range>2000.?std::to_wstring(std::llround(range*.001))+L" km":std::to_wstring(std::lround(range))+L" m");
        mComputerNoticeUntil=mClock+1.5;
        r.notice=mClock+.4;
    }
}
