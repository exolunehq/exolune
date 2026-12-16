// The continuous part of the transfer can run without a renderer or a rig.
#include "../../MyPlanetEngine/V9Transfer.h"
#include "../../MyPlanetEngine/PlayerBody.h"
#include <cstdio>
#include <cstdlib>

namespace {
using namespace V9Transfer;

void Check(bool ok,const char* why) {
    if(ok)return;
    std::fprintf(stderr,"V9 transfer: %s\n",why);
    std::exit(1);
}

void Same(const Pose& a,const Pose& b) {
    Check(Length(a.eye-b.eye)<1.e-7 && Length(a.foot-b.foot)<1.e-7,"position jump");
    Check(std::abs(std::remainder(a.yaw-b.yaw,2*Aft))+std::abs(a.pitch-b.pitch)
          +std::abs(a.roll-b.roll)<1.e-7,"look jump");
    Check(std::abs(a.load-b.load)<1.e-7 && std::abs(a.height-b.height)<1.e-7,"seat jump");
    Check(std::abs(a.open-b.open)+std::abs(a.reach-b.reach)<1.e-7,"armrest or hand jump");
    Check(std::abs(std::remainder(a.heading-b.heading,2.*Aft))<1.e-7,"hip direction jump");
}

void Sweep(double dt,bool entering,bool manual,double distance,double turn) {
    auto aisle=Sample(0,!entering), pilot=Sample(1,!entering);
    Check(aisle.open==0 && pilot.open==0 && Sample(.62).open==1.,"lever carrier clearance");
    Check(aisle.reach==0 && std::abs(pilot.reach-V9Station::Handoff)<1.e-7,"seated reach handoff");
    const double h=1.e-5/Duration;
    const auto near=Sample(Phase(1.-h),!entering);
    const double seconds=entering?V9Station::ReachSeconds:V9Station::ReleaseSeconds;
    Check(std::abs((pilot.reach-near.reach)/1.e-5-1./seconds)<.001,"hand speed at handoff");
    if(entering){
        const Vec3d shift{turn*.074,distance,0};
        aisle.eye=aisle.eye+shift;
        aisle.foot=aisle.foot+shift;
        aisle.yaw=aisle.heading=turn*.74;
        aisle.pitch=turn*1.12;
        aisle.roll=turn*.022;
    }else if(manual){
        pilot.yaw=turn*1.72;
        pilot.pitch=turn*.85;
        V9Station::LimitLook(pilot.yaw,pilot.pitch);
        auto eye=AtRest(pilot.yaw,pilot.pitch).eye;
        pilot.eye=V9Station::Pelvis+Vec3d{eye.x,-eye.z,eye.y};
    }
    Cycle c;
    c.Start(entering,aisle,pilot);
    Same(c.Current(),entering ? aisle : pilot);
    double clock=0;
    while(c.active){
        auto prev=c.Current();
        c.Advance(dt,manual?turn*dt*.86:0.,manual?turn*dt*.44:0.);
        auto next=c.Current();
        Check(Length(next.eye-prev.eye)<dt*2.9,"eye speed");
        Check(std::abs(next.yaw-prev.yaw)<dt*4.5 && std::abs(next.pitch-prev.pitch)<dt*4.5,"look speed");
        Check(std::abs(next.load-prev.load)<dt*1.3,"load rate");
        Check(next.load>=0 && next.load<=1 && next.pitch>=-1.5 && next.pitch<=1.5,"body range");
        Check(next.open>=0. && next.open<=1. && (next.load<LowerEnd || next.open==0.),"armrest range");
        if(prev.load>0. && next.load>0.)
            Check(entering?next.open<=prev.open:next.open>=prev.open,"armrest direction");
        if(next.load>.01) Check(next.foot.x>.39 && next.foot.y< -4.5,"early sit");
        clock+=dt;
        Check(clock<4.2,"stalled");
    }
    Same(c.Current(),entering ? pilot : aisle);
}

// The camera may turn separately. The accepted feet, breathing phase and
// heading must remain continuous through both changes of view ownership.
void TransferBody(double dt) {
    PlayerBodyFrame f;
    f.active=f.grounded=true;
    f.up={0,1,0}; f.seatForward=f.look={0,0,1};
    Vec3d hull{12345,6378000,-18000};
    auto world=[&](Vec3d p){return hull+Vec3d{-p.x,p.z,-p.y};};
    f.foot=world(Aisle);
    PlayerMotion body;
    body.Advance(f,dt,false);
    auto tick=[&](Vec3d foot) {
        const auto previous=body;
        // A moon can move farther than a body length in a single frame.
        const Vec3d drift{2.,-.3,4.};
        hull=hull+drift;
        body.Carry(drift);
        f.foot=world(foot); f.seatBase=world(V9Station::Pelvis);
        body.Advance(f,dt,true);
        Check(std::abs(body.clock-previous.clock-dt)<1.e-9,"breathing restarted at handoff");
        Check(Length(body.heading-previous.heading)<dt*4.5,"body heading jumped");
        Check(Length(body.previousFoot-f.foot)<1.e-7,"body lost the accepted foot");
    };
    for(bool entering:{true,false}){
        f.pilot.active=true;
        f.pilot.grasp=0.;
        Cycle cycle;
        cycle.Start(entering,Sample(0,!entering),Sample(1,!entering));
        while(cycle.active){
            cycle.Advance(dt,.55*dt,-.14*dt);
            const auto pose=cycle.Current();
            Body(f,pose,world(pose.foot),0.);
            f.look=Rotate(f.seatForward,f.up,pose.yaw)*std::cos(pose.pitch)+f.up*std::sin(pose.pitch);
            tick(pose.foot);
            Check(Dot(body.heading,f.transferForward)>.999,"automatic alignment turned the pelvis early");
            const auto weight=V9Station::SitWeight(pose.load);
            const auto swivel=V9Station::Swivel(pose.load);
            Check(weight==1. || swivel==0.,"legs swung in before sitting");
            const auto left=f.deckSteps[0],right=f.deckSteps[1];
            Check(std::min(left.y,right.y)<1.e-6,"both boots airborne on the approach");
            if(pose.load>0. && swivel==0.){
                Check(std::abs(right.x)<.13 && right.z>.43 && right.y<1.e-6,
                      "right boot must be inside on the deck before loading the seat");
                Check(left.x>.49 && left.z<.30 && left.y<1.e-6,"left foot left the aisle too early");
            }
            if(std::abs(pose.load-V9Station::OnCushion)<.025){
                Check(pose.heading<-.38 && pose.heading>-.56 && pose.open==1.,
                      "hips must face between both planted feet at contact");
                Check(std::abs(pose.eye.z-cycle.pilot.eye.z)<.09,"eye stays high as legs pivot");
            }
        }
        f.transferForward={};
        if(entering){
            Check(body.piloting && !body.walking && Dot(body.heading,f.seatForward)>.999,
                  "pilot did not settle on the chair");
            f.pilot.grasp=1.;
            tick(V9Station::Pelvis);
            Check(body.piloting && !body.walking && !body.feet[0].fixed && !body.feet[1].fixed,
                  "grip advanced the walking gait");
        }else{
            f.pilot.active=false;
            tick(Aisle);
            Check(!body.piloting && Dot(body.heading,f.seatForward)<-.999,
                  "failed to face the aisle after release");
        }
    }
}

void Reverse(bool entering,double phase) {
    auto start=Sample(0,!entering),end=Sample(1,!entering);
    Cycle c;
    c.Start(entering,start,end);
    constexpr double dt=1./120;
    for(double t=0;t<phase*Duration;t+=dt)c.Advance(dt,.002,-.001);
    auto before=c.Current();
    c.toPilot=!c.toPilot;
    Same(c.Current(),before);
    for(int i=0;i<500 && c.active;++i){
        c.Advance(dt,0.,0.);
        const auto now=c.Current();
        Check(Length(now.eye-before.eye)<.012 && std::abs(now.yaw-before.yaw)<.022,"jump at reversal");
        before=now;
    }
    Check(!c.active,"reverse never reached its origin");
    Same(c.Current(),entering ? start : end);
}
}

int main(){
    for(double dt:{1./144,1./60,1./30,1./15}) TransferBody(dt);
    for(bool entering:{true,false}){
        for(double dt:{1./144,1./60,1./30,1./15}){
            for(double turn:{-1.,0.,1.}){
                for(bool manual:{true,false}){
                    Sweep(dt,entering,manual,-.067,turn);
                    Sweep(dt,entering,manual,.80,turn);
                }
            }
        }
        for(double phase:{.02,.16,.34,.47,.59,.78,.92,.99}) Reverse(entering,phase);
    }
    V9Station::GripCycle hands;
    hands.ToggleExit(true);
    hands.Advance(.4,true);
    Check(!hands.Advance(1.,false) && !hands.leaving && hands.progress==1.,"blocked release");
    std::puts("V9 transfer: 96 full paths, 16 reversals, body and blocked release OK");
}
