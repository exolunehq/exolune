// The camera and the walker own motion. This packet describes the accepted
// pose in planetary metres for one render frame. No reference to a city actor.
#pragma once
#include "FlightFrame.h"
#include "WalkController.h"
#include "PilotStation.h"
#include "RoverBoarding.h"
#include "EmPistolState.h"

struct PlayerBodyFrame {
    bool active=false, grounded=false;
    PilotControls pilot;
    bool rover=false, exteriorCamera=false;
    bool eva=false, helmetWorn=false;
    RoverBoarding::Pose access{};
    double roverSteer=0; // filtered rack demand, positive left
    EmPistol::WeaponPose weapon;
    Vec3d up{}, foot{}, look{};
    Vec3d seatBase{}, seatForward{};
    Vec3d transferForward{}; // Guided heading on the walk around the pilot chair.
    Vec3d deckSteps[2]{}; // Port, sole clearance, forward in the station frame.
    double deckGuide=0, standingHip=0, stepLean=0, toeLift=0;
    double eye=Walker::Eye, gait=0, stride=.78, seat=0, cushion=0;
    // Tight rows call for a short sideways step, hands and knees held in.
    bool sideStep=false;
    double bootReach=.183,stanceBack=0.,passArm[2]={};
    const WalkTerrain* patch=nullptr;
    Vec3d patchX{},patchY{};
    double x=0,y=0,elevation=0;

    bool PilotTransfer() const { return pilot.active && seat<1. && Length(transferForward)>.5; }

    static double Ease(double t) {
        t=std::max(0.,std::min(t,1.));
        return t*t*(3.-2.*t);
    }

    // Lean a few centimetres within the existing capsule when looking down.
    // The animation never drives view rotation, FOV or the collision centre.
    static Vec3d Lean(const Vec3d& look,const Vec3d& up,const Vec3d& seatForward,double seat) {
        const double pitch=Dot(look,up);
        const Vec3d flat=look-up*pitch;
        const Vec3d gaze=flat*(1./std::max(.01,Length(flat)));
        // A seated look over the shoulder still bends from the hips.
        // Keep the eye ahead of the collar even at maximum pitch and yaw.
        const Vec3d front=seatForward-up*Dot(seatForward,up);
        const Vec3d lean=gaze*(1.-.84*seat)+front*(.84*seat);
        return lean*((.17+.035*seat)*Ease((-pitch-.35)/.60));
    }

    double HeightAt(const Vec3d& point) const {
        if(!grounded||!patch)return 0;
        const Vec3d d=point-foot;
        double h,sx,sy;
        if(!patch->Sample(x+Dot(d,patchX),y+Dot(d,patchY),h,sx,sy))return 0;
        // Never pull a foot across a void onto another floor.
        return std::abs(h-elevation)<=Walker::MaxStep+Walker::Settling ? h-elevation : 0.;
    }
};

struct PlayerMotion {
    Vec3d heading{}, previousFoot{}, travel{};
    struct Contact { bool fixed=false; Vec3d point{}; } feet[2];
    double walking=0, clock=0, stride=.78;
    bool valid=false, piloting=false;

    void Carry(Vec3d translation) {
        if(!valid || piloting)return;
        previousFoot=previousFoot+translation;
        for(auto& contact:feet)if(contact.fixed)contact.point=contact.point+translation;
    }

    void Advance(const PlayerBodyFrame& f,double dt,bool continuous) {
        // The hull can travel kilometres between frames. The pilot has no
        // motion relative to this seat and keeps a continuous breathing clock.
        if(f.access.active || f.rover){
            clock=valid&&continuous?clock+std::max(0.,std::min(dt,.1)):0.;
            heading=travel=f.access.active?f.transferForward:f.seatForward;
            previousFoot=f.foot;
            walking=0; feet[0]=feet[1]={};
            valid=piloting=true;
            return;
        }
        const bool mounting=f.PilotTransfer();
        if(f.pilot.active && !mounting){
            clock=valid&&continuous ? clock+std::max(0.,std::min(dt,.1)) : 0.;
            heading=travel=f.seatForward; previousFoot=f.foot;
            walking=0; feet[0]=feet[1]={};
            valid=piloting=true;
            return;
        }
        if(piloting){
            // Dismount onto the same breath. The next foot is the standing
            // anchor in front of the chair, not a step taken from the pelvis.
            if(mounting)previousFoot=f.foot;
            else valid=false;
            piloting=false;
        }
        const Vec3d look=mounting?f.transferForward:f.look;
        Vec3d flatLook=look-f.up*Dot(f.up,look);
        if(Length(flatLook)<1.e-6)flatLook=heading-f.up*Dot(heading,f.up);
        if(Length(flatLook)<1.e-6)flatLook=Cross(f.up,std::abs(f.up.y)<.9?Vec3d{0,1,0}:Vec3d{1,0,0});
        const Vec3d ahead=Normalize(flatLook);
        dt=std::max(0.,std::min(dt,.1));
        const double distance=Length(f.foot-previousFoot);
        if(!valid || !continuous || distance>1.) {
            heading=travel=ahead; walking=clock=0;stride=f.stride;valid=true;
            feet[0]=feet[1]={};
        } else {
            const Vec3d delta=f.foot-previousFoot;
            const Vec3d flat=delta-f.up*Dot(delta,f.up);
            const double moved=Length(flat);
            const double speed=dt>0?moved/dt:0;
            const double pace=mounting?.40:f.sideStep?.25:1.;
            const double target=f.grounded&&f.seat==0?PlayerBodyFrame::Ease(speed/1.05)*pace:0.;
            walking+=(target-walking)*(1.-std::exp(-dt*(target>walking?16.:12.)));
            if(f.grounded && moved>.00001 && f.seat==0)travel=flat*(1./moved);
            stride+=(f.stride-stride)*(1.-std::exp(-dt*12.));
            clock+=dt;
        }
        previousFoot=f.foot;
        if(f.seat>=.9999) {
            heading=Normalize(f.seatForward-f.up*Dot(f.seatForward,f.up));
            return;
        }
        // The feet can remain still for small glances. Turn into a strafe or
        // a larger look with a bounded angular speed, including at a pole.
        auto angle=[&](const Vec3d& a,const Vec3d& b) {
            return std::atan2(Dot(Cross(a,b),f.up),Dot(a,b));
        };
        Vec3d goal=ahead;
        if(f.sideStep)goal=f.seatForward;
        else if(!mounting && walking>.01) {
            const Vec3d along=Dot(travel,ahead)<-.1?travel*(-1.):travel;
            goal=Rotate(ahead,f.up,std::max(-.78,std::min(angle(ahead,along),.78))*walking);
        }
        // The V9 step owns the direction through contact and the seated
        // pivot. A second alignment here would turn the knees mid-air.
        if(!mounting && f.seat>0)goal=Rotate(goal,f.up,angle(goal,f.seatForward)*PlayerBodyFrame::Ease(f.seat*1.6));
        if(std::abs(Dot(heading,f.up))>.999)heading=ahead;
        const double yaw=angle(heading,goal);
        const double dead=(mounting||f.sideStep)?0.:.42*(1-walking)*(1-PlayerBodyFrame::Ease(f.seat*4))*(1.-.85*double(f.weapon.equipWeight));
        const double turn=yaw-std::max(-dead,std::min(yaw,dead));
        const double limit=dt*(f.seat>0?13.:(f.weapon.active?11.:7.));
        heading=Normalize(Rotate(heading-f.up*Dot(heading,f.up),f.up,std::max(-limit,std::min(turn,limit))));
    }
};
