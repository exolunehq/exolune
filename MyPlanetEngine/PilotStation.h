// Pilot station in metric ship coordinates (+X left, -Y towards nose, +Z up).
// Animated targets stay in the ship until the final camera-relative transform.
#pragma once
#include "FlightFrame.h"

namespace V9Station {
struct Posture {
    // Actor axes (+X left, +Y up, +Z forward). The eye is relative to the
    // seated hip centre. The rotation vector bends the spine above the hips.
    Vec3d eye{}, bend{};
};
}

struct PilotContact {
    Vec3d centre{}, reach{}, inward{}; // actor axes, relative to the hip centre
};
struct PilotControls {
    bool active=false;
    double grasp=1.;
    V9Station::Posture posture;
    PilotContact hands[2],feet[2]; // left, right
};

namespace V9Station {
constexpr Vec3d Pelvis={0,-4.205,-.819};
constexpr double HandsPitch=-1.30;
constexpr Vec3d StickPivot={-.292,-4.440,-.702};
constexpr Vec3d LeverPivot={.292,-4.440,-.732};
constexpr Vec3d StickGrip={-.292,-4.4568,-.592};
constexpr Vec3d LeverGrip={.292,-4.440,-.620};
constexpr Vec3d StickReach={0,-.956,-.293};
constexpr Vec3d StickInward={1,0,0};
constexpr Vec3d LeverReach={0,-1,0};
constexpr Vec3d LeverInward={0,0,-1};
constexpr Vec3d PedalLeft={.210,-4.9025,-1.1212};
constexpr Vec3d PedalRight={-.210,-4.9025,-1.1212};
constexpr Vec3d PedalTangent={0,-.743145,.669131};
constexpr Vec3d PedalNormal={0,.669131,.743145};
constexpr double GripDepth=.090, PalmClearance=.043;
constexpr Vec3d ElbowPole={.9,-.72,-1};
constexpr Vec3d KneePole={.048,0,1};
// A reversible seated gesture. Its clock belongs to the occupied station,
// independent of view switches, character culling and temporal history.
inline double Ease(double x) {
    x=std::max(0.,std::min(1.,x));
    return x*x*(3.-2.*x);
}
// The transfer clock already eases out of standing. Bend and take weight
// on the port edge before turning the seated pelvis towards the pedals.
constexpr double OnCushion=.50;
inline double SitWeight(double load) {
    const double remaining=1.-std::max(0.,std::min(1.,load/OnCushion));
    return 1.-remaining*remaining;
}
inline double Swivel(double load) {
    return Ease((load-OnCushion)/(1.-OnCushion));
}
// Load eases to a stop quadratically. Recover time remaining so that the
// shoulder, elbow and wrist can settle in sequence as the pod comes down.
inline double CarrierClearance(double load,double span) {
    return Ease(std::sqrt(std::max(0.,1.-load))/span);
}
// The arms already reach as the pelvis settles. The seated controller
// takes over mid-arc, with the fingers still clear of both controls.
constexpr double Handoff=.20, ReachSeconds=1.25, ReleaseSeconds=1.08;
struct GripCycle {
    double progress=1.;
    bool leaving=false, glance=false;
    void Sit() {
        progress=Handoff;
        leaving=false;
        glance=true;
    }
    void ToggleExit(bool guide) {
        leaving=!leaving;
        glance=guide && (glance || progress>=1.);
    }
    bool Advance(double dt,bool exitClear) {
        if(!exitClear)leaving=false;
        progress=std::max(Handoff,std::min(1.,progress+std::max(0.,dt)*(leaving?-1./ReleaseSeconds:1./ReachSeconds)));
        if(progress>=1.)glance=false;
        if(!leaving || progress>Handoff)return false;
        leaving=false;
        return true;
    }
    double Pitch(double level) const {
        // The leaning chest brings the eye forward. Keep both approaching
        // hands in the lower field until the wrists reach their targets.
        return level+(HandsPitch-level)*(1.-Ease((progress-.49)/.51));
    }
    double Lift() const {
        // The last centimetres of sitting down, reversed after releasing.
        return .028*(1.-Ease((progress-Handoff)/.34));
    }
};

// The right hand leads to the stick, then the left finds the lever.
// Reversing the same parameter opens the fingers before lifting the palm.
inline double HandTime(double grasp,int hand) {
    return std::max(0.,std::min(1.,(grasp-(hand?0.:.109))/.80));
}

inline Vec3d ActorAxes(const Vec3d& ship){return {ship.x,ship.z,-ship.y};}

inline PilotContact Contact(const Vec3d& centre,const Vec3d& forward,const Vec3d& normal){
    const auto along=Normalize(forward);
    return {ActorAxes(centre-Pelvis),ActorAxes(along),ActorAxes(Normalize(normal-along*Dot(normal,along)))};
}

inline bool Matches(const Vec3d& stick,const Vec3d& lever,double eyeAhead,double eyeUp){
    return Length(stick-StickPivot)<.001 && Length(lever-LeverPivot)<.001 &&
           std::abs(eyeAhead-4.05)<.001 && std::abs(eyeUp+.20)<.001;
}

// Bound the view around the station, keeping the state itself inside the
// envelope so reversing the mouse at a limit produces an immediate response.
inline void LimitLook(double& yaw,double& pitch) {
    yaw=std::max(-1.72,std::min(1.72,yaw));
    const double t=std::max(0.,std::min(1.,(std::abs(yaw)-.58)/1.14));
    const double shoulder=t*t*(3.-2.*t);
    pitch=std::max(-1.415+.58*shoulder,std::min(1.12-.26*shoulder,pitch));
}

// Distribute one bend across the seated Spine, Spine1 and Spine2 chain.
// The effective pivot is the weighted mean of their crew_lead positions.
constexpr double SpineWeight[]={.46,.32,.22};
constexpr Vec3d SpinePivot={0,.188,-.029}, Neck={0,.484,-.015};

inline Posture ResolvePosture(double yaw,double pitch,const Vec3d& sway,double tilt,double lift) {
    // The flight spring is in right/up/forward metres. The seat restrains
    // large impulses. Most of the eye travel comes from the chest itself.
    const double lateral=.045*std::tanh(sway.x/.045);
    const double vertical=.035*std::tanh(sway.y/.035);
    const double surge=.080*std::tanh(sway.z/.080);
    const double lean=Ease((-pitch-.30)/1.05);
    const double side=std::sin(yaw);
    const double turn=std::copysign(Ease((std::abs(yaw)-.58)/1.14),yaw);
    Posture pose;
    pose.bend={.075*lean+2.15*surge, -.245*turn, .045*side+2.*lateral-.30*tilt};
    const double angle=Length(pose.bend);
    const auto arm=Neck-SpinePivot;
    const auto travel=angle>1.e-8 ? Rotate(arm,pose.bend*(1./angle),angle)-arm : Vec3d{};
    // Follow the moving collar, then add the neck arc and residual head
    // motion. A lateral glance clears the raised shoulder on the same side.
    pose.eye=travel+Vec3d{-.151*side-.18*lateral, .626-.014*lean+.37*vertical+lift,
                         .088+.169*lean+.022*(1.-std::cos(yaw))+.18*surge};
    return pose;
}

inline Vec3d EyePosition(const Posture& pose,const Vec3d& position,const Vec3d& forward,const Vec3d& up) {
    const auto eye=ActorAxes(Pelvis)+pose.eye;
    return position+Cross(forward,up)*eye.x+up*eye.y+forward*eye.z;
}
}
