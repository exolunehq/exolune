// First-person walk around the V9 chair, in the same metric frame as the VSX.
#pragma once
#include "V9Cabin.h"
#include "PlayerBody.h"
#include "SeatMotion.h"

namespace V9Transfer {
constexpr Vec3d Aisle={0,V9Cabin::PilotStandY,V9Cabin::Deck};
constexpr double Duration=10./3., Aft=3.141592653589793, Stride=.46;
constexpr double Bias=.29, LowerStart=.80, LowerEnd=1.;
inline double Phase(double q) { return q+Bias*q*(1.-q); }
inline double Clock(double t) {
    constexpr double b=1.+Bias;
    return 2.*t/(b+std::sqrt(b*b-4.*Bias*t));
}
struct Pose {
    Vec3d eye{}, foot{};
    double yaw=0, pitch=0, roll=0, heading=0, load=0, height=Walker::Eye, travel=0;
    double open=0, reach=0, progress=0;
    bool departing=false;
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

// Contact targets on the V9 deck, relative to the cushion. X goes
// to port, Z to the nose and Y is the height under the sole. Each
// swing belongs to the reversible approach clock, including on exit.
inline Vec3d Step(Vec3d from,Vec3d to,double q,double start,double finish,double lift) {
    const double t=V9Station::Ease((q-start)/(finish-start));
    return from+(to-from)*t+Vec3d{0,lift*4.*t*(1.-t),0};
}

inline void Footfalls(PlayerBodyFrame& f,const Pose& p) {
    const double q=p.progress;
    // Keep the hips high through the approach. Reserve the final
    // descent for the double support phase at the chair.
    f.standingHip=.979-.072*V9Station::Ease(q/.13)
        -.087*V9Station::Ease((q-.25)/.118)
        -.037*V9Station::Ease((q-.43)/.105);
    // Carry the shoulders over the advancing boot before passing the hinge.
    f.stepLean=.225*V9Station::Ease(q/.235)*(1.-V9Station::Ease((q-.315)/.123));
    auto& l=f.deckSteps[0];
    auto& r=f.deckSteps[1];
    if(p.departing){
        // The walking pose faces aft on exit. Step across with the
        // opposite foot and turn on the deck clear of the seat base.
        r=Step({.148,0,-.537},{.578,0,-.594},q,.005,.089,.043);
        l=Step({-.148,0,-.607},{.664,0,-.217},q,.089,.231,.054);
        r=Step(r,{.464,0,-.374},q,.231,.291,.042);
        l=Step(l,{.563,0,.248},q,.291,.380,.050);
    }else{
        l=Step({.148,0,-.653},{.480,0,-.668},q,.005,.094,.043);
        r=Step({-.148,0,-.723},{.409,0,-.368},q,.094,.218,.050);
        // Arc the shin behind the lifting carrier as this foot crosses.
        r.z-=.8*r.y;
        l=Step(l,{.563,0,.248},q,.218,.380,.061);
    }
    // Clear the front of the base before bringing the right heel
    // inboard. Plant it on the deck short of the pedal, never on a control.
    const double first=.380;
    const double t=V9Station::Ease((q-first)/(.532-first));
    const double forward=V9Station::Ease((q-first)/(.517-first));
    const double across=V9Station::Ease((q-.458)/.074);
    r={r.x+(.083-r.x)*across,r.y+.080*4.*t*(1.-t),r.z+(.490-r.z)*forward};
    f.toeLift=.110*t;
    f.deckGuide=V9Station::Ease(q/.077);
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
    Footfalls(f,p);
}

inline Pose Sample(double t,bool departing=false) {
    static const auto seated=AtRest(0,V9Station::HandsPitch);
    static const Vec3d end=V9Station::Pelvis+Vec3d{seated.eye.x,-seated.eye.z,seated.eye.y};
    // Clear the last passenger row before stepping left. Round the lifted
    // carrier, duck under the canopy and settle into the cushion.
    static const Key k[]={
        {0,    0,Aisle.y,Aisle.z+Walker::Eye, 0,Aisle.y,Walker::Eye, 0,-.29,0, Aft,-.16,Aft, 0},
        {.13,  .158,-3.597,.418, .132,-3.579,1.644, -.23,-.38,-.34, 2.96,-.24,2.77,.135},
        {.26,  .427,-3.700,.370, .423,-3.635,1.580, .18,-.49,-.44, 2.54,-.41,2.29,.435},
        {.36,  .500,-3.866,.305, .518,-3.827,1.525, .67,-.62,-.13, 2.03,-.52,1.57,.650},
        {.48,  .528,-4.161,.202, .528,-4.185,1.433, .95,-.75,.27, 1.41,-.67,.82,1.009},
        {.57,  .482,-4.348,.142, .500,-4.535,1.377, .97,-.90,.51, .91,-.81,.50,1.360},
        {.67,  .356,-4.442,.045, .500,-4.535,1.377, .41,-1.04,.04, .32,-.98,.04,1.360},
        {.810, .168,-4.457,-.150,.500,-4.535,1.377, -.08,-1.17,-.46, -.09,-1.15,-.46,1.360},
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
    p.load=V9Station::Ease((t-.62)/.38);
    if(p.load>=V9Station::OnCushion)
        p.heading=k[last-1].heading*(1.-V9Station::Swivel(p.load));
    // Swing the lever console up before the first leg reaches the side
    // of the chair. Lower it through the gap between elbow and knee.
    p.open=V9Station::Ease((t-.025)/.292)*(1.-V9Station::Ease((p.load-LowerStart)/(LowerEnd-LowerStart)));
    // Match hand speed across the controller change.
    const double q=Clock(t);
    p.progress=q;
    p.departing=departing;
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
