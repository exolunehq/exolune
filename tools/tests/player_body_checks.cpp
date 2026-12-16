// Contact and camera invariants without a character bank or GPU.
#include "../../MyPlanetEngine/PlayerBody.h"
#include "../../MyPlanetEngine/SeatMotion.h"
#include <cstdio>
#include <cstdlib>

static void Check(bool ok,const char* why) {
    if(ok)return;
    std::fprintf(stderr,"player body: %s\n",why);
    std::exit(1);
}

static void Look(const Vec3d& up,const Vec3d& forward) {
    PlayerBodyFrame f;
    f.up=up;
    f.look=forward;
    f.foot=up*6378000.;
    f.grounded=true;
    PlayerMotion m;
    m.Advance(f,.016,false);
    Check(Length(m.heading-forward)<1e-8,"stationary alignment");
    f.look=Rotate(forward,up,.25);
    m.Advance(f,.1,true);
    Check(Length(m.heading-forward)<1e-8,"glances do not swivel the boots");
    for(int i=0;i<60;++i){
        f.foot=f.foot+forward*.025;
        m.Advance(f,1./60.,true);
    }
    Check(m.walking>.99 && Dot(m.travel,forward)>.999,"walking follows accepted travel");
    const Vec3d orbit={45.,-8.,12.};
    m.feet[0]={true,f.foot};
    m.Carry(orbit);
    f.foot=f.foot+orbit;
    Check(Length(m.feet[0].point-f.foot)<1.e-7,"planted boot follows the moving body");
    f.foot=f.foot+forward*.025;
    m.Advance(f,1./60.,true);
    Check(m.walking>.99 && Dot(m.travel,forward)>.999,"orbital motion does not reset the gait");
    for(int i=0;i<45;++i)m.Advance(f,1./60.,true);
    Check(m.walking<.001,"blocked walker settles");
    f.seat=1;
    f.seatForward=forward;
    for(int deg=-180;deg<=180;deg+=5){
        const auto side=Rotate(forward,up,deg*3.141592653589793/180.);
        f.look=Normalize(side-up*7.);
        m.Advance(f,1./60.,true);
        const auto lean=PlayerBodyFrame::Lean(f.look,up,forward,1.);
        Check(Dot(lean,forward)>.13 && Length(lean)<=.206,"seated eye clears collar");
        Check(Length(m.heading-forward)<1.e-8,"seated legs stay with the cushion");
        Check(std::abs(Dot(up,lean))<1.e-8,"look does not change seated height");
    }
    m.feet[0].fixed=true;
    f.seat=0;
    f.foot=f.foot+forward*600.;
    f.look=forward*(-1.);
    m.Advance(f,.01,true);
    Check(!m.feet[0].fixed && m.walking==0 && Dot(m.heading,forward)<-.999,"teleport resets contacts");
    Check(Length(PlayerBodyFrame::Lean(f.look,up,{},0))<1.e-8,"horizontal eye stays centred");
    const auto lean=PlayerBodyFrame::Lean(Normalize(forward-up*6.),up,{},0);
    Check(Length(lean)<Walker::Radius && Dot(forward,lean)>.14,"downward lean stays inside capsule");
}

static void SeatChecks(const Vec3d& up,const Vec3d& front,int hz) {
    const Vec3d base=up*6378000.;
    const Vec3d side=Cross(up,front);
    const Vec3d start=base+front*.12+side*.78;
    Vec3d corner,approach;
    auto clear=[&](Vec3d a,Vec3d b) {
        // The direct path from one side would cross an armrest.
        for(int i=0;i<=100;++i){
            const auto v=(a+(b-a)*(.01*i))-base;
            if(Dot(v,front)<.65 && std::abs(Dot(v,side))<.46)return false;
        }
        return true;
    };
    Check(SeatMotion::Fit(start,base,front,clear,corner,approach),"pass the armrest from the front");
    Check(!clear(start,approach)&&clear(start,corner)&&clear(corner,approach),"do not cut through the armrest");
    const double yaw=2.15,pitch=-.68;
    Vec3d gaze=Rotate(front,up,-yaw)*std::cos(pitch)+up*std::sin(pitch);
    const Vec3d seatEye=base+front*.12+up*1.245;
    const SeatMotion::Path path(start,corner,approach,yaw);
    double phase=0;
    Vec3d eye=start+up*Walker::Eye;
    int frames=0;
    for(bool entering:{true,false}){
        do {
            const auto old=path.Sample(phase);
            phase=path.Advance(phase,1./hz,entering);
            const auto next=path.Sample(phase);
            const auto current=SeatMotion::Eye(next,up,front,seatEye,Walker::Eye);
            Check(Length(current-eye)<2.9/hz,"continuous eye through bending and standing");
            Check(clear(old.feet,next.feet),"swept armrest clearance");
            if(next.load>0)Check(next.turn>.999 && Length(next.feet-approach)<1.e-7,"turn before descent");
            if(next.turn<.99)Check(std::abs(Dot(current-base,up)-Walker::Eye)<1.e-7,"remain tall until aligned");
            if(entering||old.load>0)gaze=SeatMotion::Look(gaze,up,front,yaw,pitch,old,next,entering,0,0);
            eye=current;
            Check(++frames<hz*5,"bounded seat transition time");
        }while(phase!=(entering?1.:0.));
        if(entering){
            Check(Length(eye-seatEye)<1.e-7,"settle to the actual seat height");
            Check(Dot(front,gaze)>.98,"natural gaze after the turn");
            const auto seated=path.Sample(1.);
            for(double sign:{-1.,1.}){
                for(int i=0;i<60;++i){
                    gaze=SeatMotion::Look(gaze,up,front,yaw,pitch,seated,seated,true,sign*1.2,.12);
                    Check(Dot(gaze,front)>.06,"never rotate back into collar");
                }
                Check(std::abs(SeatMotion::Pitch(gaze,up)+1.39)<.001,"downward reach");
                gaze=SeatMotion::Look(gaze,up,front,yaw,pitch,seated,seated,true,sign*1.e3,-1.e3);
                Check(std::abs(SeatMotion::Pitch(gaze,up)-1.10)<.001,"upward reach");
                const auto flat=Normalize(gaze-up*Dot(gaze,up));
                Check(std::abs(Dot(flat,front)-std::cos(1.48))<1.e-7,"large mouse input cannot wrap");
                const auto back=SeatMotion::Look(gaze,up,front,yaw,pitch,seated,seated,true,-.1*sign,0);
                Check(Dot(back,front)>Dot(gaze,front),"immediate return from yaw stop");
            }
        }
    }
    Check(Length(eye-start-up*Walker::Eye)<1.e-7,"stand at the original clear position");
    for(double interruption:{.24,.43,.59,.78,.96}){
        phase=interruption;
        auto at=path.Sample(phase);
        for(int i=0;i<3*hz && phase>0;++i){
            phase=path.Advance(phase,1./hz,false);
            const auto back=path.Sample(phase);
            Check(clear(at.feet,back.feet)&&back.load<=at.load,"interrupted entry follows the swept route");
            at=back;
        }
        Check(phase==0&&Length(at.feet-start)<1.e-7,"interrupted entry restores standing support");
    }
    Check(!SeatMotion::Fit(start,base,front,[](Vec3d,Vec3d){return false;},corner,approach),"blocked approach rejected");
}

static void GripChecks(int hz) {
    using namespace V9Station;
    const double dt=1./hz;
    GripCycle cycle;
    Check(cycle.progress==1. && !cycle.leaving,"start in flight with both hands secured");
    cycle.Sit();
    Check(cycle.glance && cycle.progress==Handoff && cycle.Lift()>.02 && cycle.Lift()<.04,"cushion compression");
    Check(HandTime(cycle.progress,0)>0 && HandTime(cycle.progress,1)<.5,"reaching with both hands clear");
    Check(std::abs(cycle.Pitch(-.265)-HandsPitch)<1.e-9 && HandsPitch>-1.415,"guide looks down within the free look limits");
    int frames=0;
    while(cycle.progress<1. && frames<2*hz){
        const double before=cycle.progress, pitch=cycle.Pitch(-.265);
        Check(!cycle.Advance(dt,true),"seating cannot trigger an exit");
        Check(cycle.progress>before && cycle.progress<=1.,"monotone reach");
        Check(HandTime(cycle.progress,1)>=HandTime(cycle.progress,0),"stick leads to the controls");
        Check(std::abs(cycle.Pitch(-.265)-pitch)<3.5*dt,"smooth eye recovery");
        ++frames;
    }
    Check(std::abs(frames*dt-(1.-Handoff)*ReachSeconds)<=dt+1.e-8 && !cycle.glance && cycle.Lift()==0,"settled in the seat");
    cycle.ToggleExit(true);
    for(int i=0;i<hz/2;++i)Check(!cycle.Advance(dt,true),"hands release before disembarkation");
    double interrupted=cycle.progress;
    cycle.ToggleExit(false);
    Check(!cycle.leaving && !cycle.glance && cycle.progress==interrupted,"J reverses at the current pose");
    Check(!cycle.Advance(dt,true) && cycle.progress>interrupted,"resume towards the controls");
    cycle.ToggleExit(true);
    interrupted=cycle.progress;
    Check(!cycle.Advance(dt,false) && cycle.progress>interrupted && !cycle.leaving,"closing hatch cancels exit");
    for(int i=0;i<2*hz;i++)cycle.Advance(dt,true);
    cycle.ToggleExit(false);
    int transfers=0;
    frames=0;
    while(frames<2*hz){
        ++frames;
        if(!cycle.Advance(dt,true))continue;
        ++transfers;
        Check(cycle.progress==Handoff && std::abs(frames*dt-(1.-Handoff)*ReleaseSeconds)<=dt+1.e-8,"exit only with hands clear");
    }
    Check(transfers==1,"one transfer, including when a blocked stand restores the grip");
}

static void PilotChecks() {
    using namespace V9Station;
    Check(Matches(StickPivot,LeverPivot,4.05,-.2),"V9 station signature");
    Check(!Matches(StickPivot,LeverPivot,3.47,-.84),"do not fit a legacy cockpit");
    const auto rest=ResolvePosture(0,-.265,{},0,0);
    Check(Length(rest.bend)==0 && rest.eye.x==0 && rest.eye.z>Neck.z,
          "resting gaze leaves the authored seated spine untouched");
    Check(std::abs(SpineWeight[0]+SpineWeight[1]+SpineWeight[2]-1.)<1.e-9,"one distributed spine rotation");
    const Vec3d ship={3.e8,-2.e7,9.e6}, up=Normalize({1.,2.,3.}), forward=Normalize({2.,-1.,0.});
    const auto delta=EyePosition(rest,ship,forward,up)-ship;
    Check(std::abs(Dot(delta,forward)-(rest.eye.z-Pelvis.y))<1.e-6 &&
          std::abs(Dot(delta,up)-(rest.eye.y+Pelvis.z))<1.e-6,
          "eye and pelvis share a ship-relative origin at orbital distances");
    for(double side:{-1.,1.}){
        const auto thrust=ResolvePosture(0,-.265,{0,0,.06*side},0,0);
        const auto bank=ResolvePosture(0,-.265,{.03*side,0,0},0,0);
        Check(thrust.bend.x*side>0 && (thrust.eye.z-rest.eye.z)*side>0,"chest follows surge and braking");
        Check(bank.bend.z*side>0 && bank.eye.x*side<0,"lateral load moves the torso and eye together");
        double yaw=side*20.,pitch=-10.;
        LimitLook(yaw,pitch);
        Check(std::abs(yaw)<=1.73 && pitch>-.92,"no wrap into the shoulder");
        const auto glance=ResolvePosture(yaw,pitch,{},0,0);
        Check(glance.eye.x*side<0 && glance.bend.y*side<0,"look around the collar with the shoulders");
        yaw-=side*.02;
        LimitLook(yaw,pitch);
        Check(std::abs(yaw)<1.71,"no accumulated mouse at stop");
        yaw=0;pitch=-3.;
        LimitLook(yaw,pitch);
        Check(pitch<-1.30 && pitch>-1.46,"pedal sightline");
        auto down=ResolvePosture(yaw,pitch,{},0,0);
        Check(down.eye.z>rest.eye.z && down.bend.x>0,"lean over the controls when looking down");
    }
    const auto contact=Contact(StickGrip,StickReach,StickInward);
    Check(std::abs(Length(contact.reach)-1)<1.e-6 &&
          std::abs(Dot(contact.reach,contact.inward))<1.e-6,"orthogonal grip axes");
    PlayerMotion m;
    PlayerBodyFrame f;
    f.pilot.active=f.active=true;
    f.up={0,1,0}; f.seatForward={0,0,1}; f.seat=1;
    f.foot={-300000000.,6000.,0.};
    m.Advance(f,.02,false);
    for(int i=0;i<50;++i){
        f.foot=f.foot+f.seatForward*400.;
        f.look=Rotate(f.seatForward,f.up,i*.021);
        m.Advance(f,.02,true);
    }
    Check(std::abs(m.clock-1)<.00001 && !m.walking && Dot(m.heading,f.seatForward)>.999,
          "orbital displacement and gaze never advance a seated gait or reset breathing");
    f.pilot.active=false; f.seat=0;
    m.Advance(f,.02,true);
    Check(!m.piloting && m.clock==0 && Dot(m.heading,f.look)>.999,"release on disembarkation");
}

int main() {
    PilotChecks();
    for(int hz:{30,60,144}){
        GripChecks(hz);
        SeatChecks({0,1,0},{1,0,0},hz);
        SeatChecks(Normalize({1,1,1}),Normalize({0,1,-1}),hz);
    }
    Look({0,1,0},{1,0,0});
    Look({0,0,-1},{0,1,0});
    Look(Normalize({1,1,1}),Normalize({0,1,-1}));
    WalkTerrain terrain;
    terrain.heights.fill(14);
    terrain.support=[](double x,double y,double& height) {
        height=x<0?14.:y<.5?14.16:17.;
        return true;
    };
    PlayerBodyFrame f;
    f.foot={-250000000.,400000.,6000000.};
    f.patchX={1,0,0}; f.patchY={0,1,0};
    f.patch=&terrain; f.grounded=true; f.elevation=14;
    const Vec3d low=f.foot-f.patchX*.1, high=f.foot+f.patchX*.1;
    Check(f.HeightAt(low)==0 && std::abs(f.HeightAt(high)-.16)<1.e-7,"two feet on separate treads");
    Check(f.HeightAt(high+f.patchY)==0,"ignore the floor above");
    Check(f.HeightAt(high+f.patchX*5.)==0,"ignore missing patch");
    f.grounded=false;
    Check(f.HeightAt(high)==0,"airborne feet never plant");
    std::puts("Player body checks passed.");
}
