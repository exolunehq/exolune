#pragma once
#include "FlightDynamics.h"
#include "FlightContact.h"
#include "Mission.h"

namespace FlightComputer {
// Cruise values are preferences. The last two limits below bound only the
// automatic controller, never a manually piloted burn.
constexpr double RouteHeight=650, ArrivalHeight=65;
constexpr double RouteCruise=400, HeadingCruise=5000, TransferCruise=2e6, MaxGuidedSpeed=4e6;

struct TerrainScan {
    struct Sample { Vec3d up={}; double distance=0, elevation=0; };
    Sample points[FlightContact::AheadCount]{};
    bool valid=false;

    // Five seconds of track, with closer samples near the ship. Follow the
    // actual velocity into a turn, then progressively lead the new course.
    void Aim(Vec3d up, double radius, Vec3d velocity, Vec3d demand, double remaining) {
        valid=false;
        const Vec3d current=velocity-up*Dot(velocity,up);
        const Vec3d next=demand-up*Dot(demand,up);
        const double reach=std::min(remaining,5.*std::max(Length(current),Length(next)));
        points[0].distance=0;
        if(reach<10.)return;
        for(unsigned i=0;i<FlightContact::AheadCount;i++){
            const double t=double(i+1)/FlightContact::AheadCount;
            const double weight=1.-std::exp(-4.*t);
            const Vec3d direction=Mission::Detail::Level(current*(1.-weight)+next*weight,up,current);
            const double d=reach*t*(.65+.35*t);
            points[i]={Normalize(up+direction*(d/radius)),d,0};
        }
    }
};

struct Plan {
    double height=0, speed=0; // zero selects automatic route planning
    bool unlocked=false, final=true, land=false;
};
struct Guidance {
    Vec3d velocity={};
    double range=0;
    bool reached=false;
    double clearance=0, speedLimit=0, physicalLimit=0, trackRemaining=1.e9;
    const char* limiting="none";
};

inline double TrackSpeed(Guidance& guide,double request,double comfort,bool unlocked,
                         double terrain,double braking) {
    guide.physicalLimit=std::min({MaxGuidedSpeed,terrain,braking});
    guide.speedLimit=std::min(guide.physicalLimit,unlocked?MaxGuidedSpeed:comfort);
    if(request>guide.speedLimit)
        guide.limiting=guide.speedLimit<guide.physicalLimit?"comfort":
                       guide.physicalLimit==braking?"arrival":guide.physicalLimit==terrain?"terrain":"physical";
    return std::min(request,guide.speedLimit);
}

// The scan contains absolute elevations. Convert to a rise from the local
// datum, never the height of the landing site on another part of the body.
struct Protection { double required,safe; };
inline Protection Relief(double clearance,double ground,double margin,double selected,
                         bool unlocked,const TerrainScan& scan) {
    double required=margin;
    double safe=MaxGuidedSpeed;
    if(scan.valid)for(const auto& sample:scan.points){
        const double rise=sample.elevation-ground;
        if(rise<=0.)continue;
        // Start climbing before a ridge reaches the nose. A steep face
        // also consumes horizontal stopping room while the ship climbs.
        const double lead=sample.distance/std::max(selected,1.);
        required=std::max(required,rise+margin-std::max(0.,lead-2.)*20.);
        // Avoid braking on every ripple when the low-pass request is exact.
        const double deficit=rise+std::min(unlocked?.6*margin:margin,120.)-clearance;
        if(deficit>0.)
            safe=std::min(safe,sample.distance/(1.8+deficit/90.));
    }
    return {required,safe};
}

inline Guidance Track(Vec3d axis,Vec3d up,double clearance,double ground,double height,double request,
                      double comfort,bool unlocked,double braking,const TerrainScan& scan) {
    Guidance guide;
    const double selected=std::min({request,unlocked?MaxGuidedSpeed:comfort,braking});
    // Comfort rules are reversible. The measured ridge and the arrival
    // brake are independent of them, including on an explicit low pass.
    const double margin=unlocked?height:std::max(height,std::min(5000.,.85*selected));
    auto protection=Relief(clearance,ground,margin,selected,unlocked,scan);
    const double lowPass=std::max(18.,1.4*clearance);
    if(!scan.valid && clearance<FlightContact::MaximumHeight)protection.safe=std::min(protection.safe,lowPass);
    const double speed=TrackSpeed(guide,request,std::min(comfort,lowPass),unlocked,protection.safe,braking);
    const double error=protection.required-clearance;
    const double vertical=FlightDynamics::Clamp(.48*error,-std::max(95.,.25*clearance),
                                                std::max(160.,.25*std::abs(error)));
    guide.velocity=axis*speed+up*vertical;
    guide.clearance=protection.required;
    return guide;
}

inline Guidance FlyLeg(const Mission::World& world, const Mission::Place& target, int body,
                       Vec3d position, Vec3d velocity, Vec3d forward, Vec3d right, Vec3d up, double clearance,
                       Plan plan={},const TerrainScan& scan={}) {
    const Vec3d radial=Normalize(position-target.centre);
    const double arc=std::atan2(Length(Cross(radial,target.up)),Dot(radial,target.up))*target.radius;
    const Vec3d delta=target.point-position;
    const double height=plan.height>0?plan.height:RouteHeight;
    if (body==target.body && arc<Mission::TerminalReach && clearance<std::max(16000.,height+1000.)) {
        const double ground=Length(position-target.centre)-target.radius-clearance;
        // Intermediate fixes keep the cruise height. Only the final leg
        // descends, and an explicit hover altitude survives arrival.
        const double end=plan.final && (plan.land || plan.height==0)?ArrivalHeight:height;
        const double goal=end+(height-end)*FlightDynamics::Smooth(60.,3000.,arc);
        const double braking=std::min(.55*arc,12.+.22*arc);
        const Vec3d axis=Mission::Detail::Level(delta,up,forward);
        auto guide=Track(axis,up,clearance,ground,goal,plan.speed>0?plan.speed:MaxGuidedSpeed,
                         RouteCruise,plan.unlocked,braking,scan);
        guide.trackRemaining=arc;
        guide.range=std::hypot(arc,goal-clearance);
        guide.reached=arc<12. && std::abs(goal-clearance)<6. && Length(velocity)<8.;
        return guide;
    }
    // Keep the mission's planetary escape, occultation and braking model.
    // Avoid a low, fast transit on the first or last stretch of a transfer.
    const auto transfer=Mission::Route(world,target,position,velocity,forward,right);
    Guidance guide;
    guide.range=transfer.distance;
    const double braking=std::min(std::max(40.,.22*transfer.distance),.8*transfer.allowedSpeed);
    const double cruise=TrackSpeed(guide,plan.speed>0?plan.speed:MaxGuidedSpeed,
                                   TransferCruise,plan.unlocked,MaxGuidedSpeed,braking);
    guide.velocity=transfer.aim*cruise;
    const auto& home=world.bodies[body+1];
    const double ground=Length(position-home.centre)-home.radius-clearance;
    const double margin=std::min(4500.,plan.unlocked?height:std::max(height,.85*cruise));
    const auto protection=Relief(clearance,ground,margin,cruise,plan.unlocked,scan);
    guide.clearance=protection.required;
    if(clearance<guide.clearance){
        const double climb=std::max(Dot(guide.velocity,up),std::min(.55*(guide.clearance-clearance),cruise));
        double safe=protection.safe;
        if(!plan.unlocked || !scan.valid)safe=std::min(safe,std::max(18.,1.4*clearance));
        const auto horizontal=guide.velocity-up*Dot(guide.velocity,up);
        const double lateral=std::min(safe,std::sqrt(std::max(0.,cruise*cruise-climb*climb)));
        guide.velocity=FlightDynamics::Limited(horizontal,lateral)+up*climb;
        if(Length(horizontal)>safe){
            guide.limiting="terrain";
            guide.speedLimit=std::hypot(lateral,climb);
            guide.physicalLimit=std::min(guide.physicalLimit,guide.speedLimit);
        }
    }
    return guide;
}

inline Guidance HeadingTrack(double heading,double height,double speed,Vec3d up,double clearance,
                             double ground,bool unlocked,const TerrainScan& scan) {
    const auto north=Mission::Detail::Level({0,1,0},up,{1,0,0});
    const double angle=heading*Mission::Pi/180;
    const Vec3d level=north*std::cos(angle)+Cross(up,north)*std::sin(angle);
    return Track(level,up,clearance,ground,height,speed,HeadingCruise,unlocked,MaxGuidedSpeed,scan);
}
inline Vec3d FlyHeading(double heading,double height,double speed,Vec3d up,double clearance) {
    return HeadingTrack(heading,height,speed,up,clearance,0,false,{}).velocity;
}
}
