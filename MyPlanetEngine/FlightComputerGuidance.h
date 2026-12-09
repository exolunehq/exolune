#pragma once
#include "FlightDynamics.h"
#include "Mission.h"

namespace FlightComputer {
struct Guidance {
    Vec3d velocity;
    double range;
    bool reached;
};

inline Guidance FlyLeg(const Mission::World& world, const Mission::Place& target, int body,
                       Vec3d position, Vec3d velocity, Vec3d forward, Vec3d right, Vec3d up, double clearance) {
    const Vec3d radial=Normalize(position-target.centre);
    const double arc=std::atan2(Length(Cross(radial,target.up)),Dot(radial,target.up))*target.radius;
    const Vec3d delta=target.point-position;
    if (body==target.body && arc<Mission::PlanReach && clearance<Mission::PlanCeiling) {
        const Vec3d horizontal=delta-up*Dot(delta,up);
        const double heightError=65-clearance;
        const Vec3d drift=FlightDynamics::Limited(horizontal*.55,std::min(240.0,12+.22*arc));
        return {drift+up*FlightDynamics::Clamp(heightError*.6,-95,70),std::hypot(arc,heightError),
                arc<12 && std::abs(heightError)<6 && Length(velocity)<8};
    }
    const auto guide=Mission::Route(world,target,position,velocity,forward,right);
    const double cruise=std::min({2e6,std::max(40.0,.22*guide.distance),.8*guide.allowedSpeed});
    Vec3d wanted=guide.aim*cruise;
    if (clearance<120)
        wanted=wanted+up*std::max(0.0,(120-clearance)*.65-Dot(wanted,up));
    return {wanted,guide.distance,false};
}

inline Vec3d FlyHeading(double heading, double height, double speed, Vec3d up, double clearance) {
    const auto north=Mission::Detail::Level({0,1,0},up,{1,0,0});
    const double angle=heading*Mission::Pi/180;
    const Vec3d level=north*std::cos(angle)+Cross(up,north)*std::sin(angle);
    return level*speed+up*FlightDynamics::Clamp(.5*(height-clearance),-160,160);
}
}
