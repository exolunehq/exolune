// First-person walk around the V9 chair, in the same metric frame as the VSX.
#pragma once
#include "V9Cabin.h"
#include "PlayerBody.h"
#include "SeatMotion.h"

namespace V9Transfer {
constexpr Vec3d Aisle={0,V9Cabin::PilotStandY,V9Cabin::Deck};
constexpr double Duration=10./3., Aft=3.141592653589793, Stride=.46;
constexpr double Bias=.29, LowerStart=.55, LowerEnd=.92;
inline double Phase(double q) { return q+Bias*q*(1.-q); }
inline double Clock(double t) {
    constexpr double b=1.+Bias;
    return 2.*t/(b+std::sqrt(b*b-4.*Bias*t));
}
struct Pose {
    Vec3d eye{}, foot{};
    double yaw=0, pitch=0, roll=0, heading=0, load=0, height=Walker::Eye, travel=0;
    double open=0, reach=0;
};

// One clock for footfalls, pelvis and gaze. Zero slopes at extrema keep
// interpolated points inside the measured clearance at each end of a span.
struct Key {
    double t, x,y,z, stepX,stepY, height, yaw,pitch,heading, backYaw,backPitch,backHeading, travel;
};
inline V9Station::Posture AtRest(double yaw,double pitch) {
    V9Station::GripCycle hands;
    hands.Sit();
    return V9Station::ResolvePosture(yaw,pitch,{},0,hands.Lift());
}

// Start with the live station contacts. Keep the pelvis anchor fixed in
// the ship and move the walking stance independently of the gaze.
inline void Body(PlayerBodyFrame& f,const Pose& p,Vec3d foot,double gait) {
    f.pilot.grasp=p.reach;
    f.pilot.posture=AtRest(p.yaw,p.pitch);
    f.foot=foot;
    f.grounded=true;
    f.eye=p.height;
    f.seat=p.load;
    f.stride=Stride;
    f.gait=std::fmod(gait+p.travel/Stride,2.);
    f.transferForward=Rotate(f.seatForward,f.up,p.heading);
}

inline Pose Sample(double t,bool departing=false) {
    static const auto seated=AtRest(0,V9Station::HandsPitch);
    static const Vec3d end=V9Station::Pelvis+Vec3d{seated.eye.x,-seated.eye.z,seated.eye.y};
    // Clear the last passenger row before stepping left. Round the lifted
    // carrier, duck under the canopy and settle into the cushion.
    static const Key k[]={
        {0,    0,Aisle.y,Aisle.z+Walker::Eye, 0,Aisle.y,Walker::Eye, 0,-.29,0, Aft,-.16,Aft, 0},
        {.13,  .158,-3.597,.404, .132,-3.579,1.644, -.23,-.60,-.34, 2.96,-.24,2.77,.135},
        {.26,  .427,-3.700,.340, .423,-3.635,1.580, .18,-.77,-.44, 2.54,-.41,2.29,.435},
        {.36,  .500,-3.866,.285, .518,-3.827,1.525, .67,-.96,-.13, 2.03,-.52,1.57,.650},
        {.48,  .508,-4.148,.193, .528,-4.185,1.433, .95,-1.11,.27, 1.41,-.67,.82,1.009},
        {.57,  .462,-4.324,.137, .500,-4.535,1.377, .97,-1.14,.51, .91,-.81,.50,1.360},
        {.67,  .354,-4.405,.088, .500,-4.535,1.377, .65,-1.10,.42, .52,-.96,.29,1.360},
        {.81,  .112,-4.469,-.063,.500,-4.535,1.377, .19,-1.18,.09, .12,-1.16,.09,1.360},
        {1,    end.x,end.y,end.z, .500,-4.535,1.377, 0,V9Station::HandsPitch,0, 0,V9Station::HandsPitch,0,1.360}
    };
    constexpr unsigned last=sizeof(k)/sizeof(k[0])-1;
    t=std::max(0.,std::min(t,1.));
    unsigned i=0;
    while(i+1<last && t>k[i+1].t)++i;
    const double span=k[i+1].t-k[i].t, u=(t-k[i].t)/span;
    auto curve=[&](double Key::*field){
        auto slope=[&](unsigned j){
            if(j==0 || j==last)return 0.;
            const double a=(k[j].*field-k[j-1].*field)/(k[j].t-k[j-1].t);
            const double b=(k[j+1].*field-k[j].*field)/(k[j+1].t-k[j].t);
            return a*b>0 ? 2.*a*b/(a+b) : 0.;
        };
        const double a=k[i].*field,b=k[i+1].*field;
        return a+(b-a)*V9Station::Ease(u)+span*u*(1-u)*((1-u)*slope(i)-u*slope(i+1));
    };
    Pose p;
    p.eye={curve(&Key::x),curve(&Key::y),curve(&Key::z)};
    p.foot={curve(&Key::stepX),curve(&Key::stepY),Aisle.z};
    p.height=curve(&Key::height);
    p.yaw=curve(departing ? &Key::backYaw : &Key::yaw);
    p.pitch=curve(departing ? &Key::backPitch : &Key::pitch);
    p.heading=curve(departing ? &Key::backHeading : &Key::heading);
    p.travel=curve(&Key::travel);
    p.load=V9Station::Ease((t-.57)/.43);
    // Swing the lever console up before the first leg reaches the side
    // of the chair. Lower it through the gap between elbow and knee.
    p.open=V9Station::Ease((t-.025)/.292)*(1.-V9Station::Ease((p.load-LowerStart)/(LowerEnd-LowerStart)));
    // Match hand speed across the controller change.
    const double q=Clock(t);
    const double spanSeconds=2.*V9Station::Handoff*(departing?V9Station::ReleaseSeconds:V9Station::ReachSeconds);
    const double lead=std::max(0.,1.-(1.-q)*Duration/spanSeconds);
    p.reach=V9Station::Handoff*lead*lead;
    return p;
}

// Keep both endpoints in the parked hull, including any glance already in
// progress. Reversing time never changes the chosen path or the gaze curve.
struct Cycle {
    bool active=false, departing=false, toPilot=false;
    double elapsed=0, lead=0, rate=0, yaw=0, pitch=0, targetYaw=0, targetPitch=0;
    Pose aisle{}, pilot{};

    void Start(bool entering,const Pose& standing,const Pose& sitting) {
        active=true;
        toPilot=entering;
        departing=!entering;
        aisle=standing;
        pilot=sitting;
        const double approach=Length(aisle.foot-Aisle);
        lead=std::max(0.,approach-.12)/1.25;
        elapsed=entering ? 0. : lead+Duration;
        rate=entering ? 1. : -1.;
        yaw=pitch=targetYaw=targetPitch=0;
    }

    void Advance(double dt,double dx,double dy) {
        dt=std::max(0.,dt);
        rate+=SeatMotion::Clamp((toPilot?1.:-1.)-rate,-dt*12.,dt*12.);
        elapsed=SeatMotion::Clamp(elapsed+rate*dt,0.,lead+Duration);
        targetYaw=SeatMotion::Clamp(targetYaw+dx,-.38,.38);
        targetPitch=SeatMotion::Clamp(targetPitch-dy,-.29,.29);
        const double follow=1.-std::exp(-dt/.066);
        yaw+=SeatMotion::Clamp((targetYaw-yaw)*follow,-dt*2.,dt*2.);
        pitch+=SeatMotion::Clamp((targetPitch-pitch)*follow,-dt*2.,dt*2.);
        active=toPilot ? elapsed<lead+Duration : elapsed>0;
    }

    Pose Current() const {
        // Give the feet more time to turn under the cushion than in the aisle.
        const double q=SeatMotion::Clamp((elapsed-lead)/Duration,0.,1.);
        const double t=Phase(q);
        Pose p=Sample(t,departing);
        const auto start=Sample(0,departing), end=Sample(1,departing);
        const double align=1.-V9Station::Ease(elapsed/(lead+.50));
        const double face=1.-V9Station::Ease(elapsed/(lead+.92));
        const double settle=V9Station::Ease((t-.54)/.46);
        p.foot=p.foot+(aisle.foot-start.foot)*align;
        p.height+=(aisle.height-start.height)*align;
        p.travel+=Length(aisle.foot-start.foot)*(1.-align);
        p.eye=p.eye+(aisle.eye-start.eye)*align+(pilot.eye-end.eye)*settle;
        p.heading+=std::remainder(aisle.heading-start.heading,2.*Aft)*face;
        p.roll=aisle.roll*face+pilot.roll*settle;
        // Small glances remain possible. Ease out the offset before handing
        // the eye to the next controller, even on a mid-step reversal.
        const double freeLook=(1.-face)*(1.-settle);
        double glance=yaw, dip=pitch;
        // While the right shoulder crosses the armrest, a downward
        // glance over it also draws the head clear of the collar.
        const double crossing=V9Station::Ease((t-.225)/.103)*(1.-V9Station::Ease((t-.61)/.12));
        const double effort=std::max(0.,yaw/.38)+std::max(0.,-pitch/.29);
        if(effort>1.e-6){
            const double ratio=.60*std::tanh(effort/.60)/effort;
            const double limit=1.-crossing*(1.-ratio);
            if(glance>0)glance*=limit;
            if(dip<0)dip*=limit;
            p.eye.y-=.060*crossing*freeLook*V9Station::Ease(effort/.80);
        }
        p.yaw+=std::remainder(aisle.yaw-start.yaw,2.*Aft)*face+pilot.yaw*settle+glance*freeLook;
        p.pitch=SeatMotion::Clamp(p.pitch+(aisle.pitch-start.pitch)*face+(pilot.pitch-end.pitch)*settle
                              +dip*freeLook,-1.50,1.50);
        return p;
    }
};
}
