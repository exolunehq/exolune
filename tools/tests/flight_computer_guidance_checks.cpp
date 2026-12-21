#include "../../MyPlanetEngine/FlightComputerGuidance.h"
#include <cstdio>
#include <cstdlib>

namespace {
void Require(bool condition,const char* why) {
    if(!condition){std::fprintf(stderr,"FAIL: %s\n",why);std::exit(1);}
}

void TestTerrainFlight() {
    using namespace FlightComputer;
    constexpr double r=6378000, dt=.05;
    const Vec3d up{1.,0.,0.};
    auto east=[](double cap,double speed,bool overrideLimit,double agl) {
        return HeadingTrack(90.,cap,speed,{1.,0.,0.},agl,0.,overrideLimit,{});
    };
    const auto normal=east(20000.,8000.,false,20000.);
    const auto fast=east(20000.,8000.,true,20000.);
    const auto low=east(60.,8000.,true,60.);
    Require(normal.speedLimit==HeadingCruise && fast.velocity.z>7999. && low.velocity.z<100.,
            "explicit comfort override stays subject to terrain");
    const auto floor=east(60.,200.,false,60.);
    Require(floor.clearance>150. && floor.velocity.x>0. && floor.velocity.z<200.,"low fast pass climbs first");
    TerrainScan coastal;
    coastal.Aim(up,r,{0.,0.,200.},{0.,0.,200.},1e9);
    coastal.valid=true;
    const auto pass=HeadingTrack(90.,60.,200.,up,60.,0.,true,coastal);
    Require(pass.clearance==60. && pass.velocity.z>199. && pass.speedLimit>200.,
            "explicit low pass at full speed on a surveyed flat");
    const auto normalPass=HeadingTrack(90.,60.,200.,up,60.,0.,false,coastal);
    Require(normalPass.speedLimit==84. && normalPass.physicalLimit>200. && normalPass.clearance==170.,
            "comfort limit can be distinguished from measured terrain");
    coastal.points[0].elevation=.12;
    Require(HeadingTrack(90.,60.,200.,up,60.,0.,true,coastal).velocity.z>199.,"no braking on small ripples");
    coastal.points[3].elevation=150.;
    const auto cliff=HeadingTrack(90.,60.,200.,up,60.,0.,true,coastal);
    Require(cliff.clearance>180. && cliff.velocity.z<150. && cliff.velocity.x>0.,
            "override retains measured obstacle clearance");
    for(bool unlock:{false,true}){
        const double targetAgl=unlock?60.:170.;
        const auto ground=[=](Vec3d direction) {
            const double x=std::atan2(direction.z,direction.x)*r;
            return 1400.+320.*FlightDynamics::Smooth(1800.,2180.,x);
        };
        Vec3d position=up*(r+ground(up)+targetAgl), velocity={0.,0.,200.};
        FlightDynamics::Controls controls={};
        controls.forward={0,0,1}; controls.up=up; controls.right={0,-1,0};
        controls.velocityCommand=true;
        FlightDynamics::Cues cues;
        FlightDynamics::Pilot pilot;
        FlightDynamics::Field field={}; field.planetRadius=r;
        TerrainScan scan;
        double lowest=1e9,lead=0.,last=0.;
        for(unsigned tick=0;tick<650;tick++){
            const auto axis=Normalize(position);
            const double altitude=Length(position)-r;
            const double agl=altitude-ground(axis);
            lowest=std::min(lowest,agl);
            last=agl;
            if(ground(axis)==1400.)lead=std::max(lead,agl-targetAgl);
            const auto g=HeadingTrack(90.,60.,200.,axis,agl,ground(axis),unlock,scan);
            scan.Aim(axis,r,velocity,g.velocity,g.trackRemaining);
            for(auto& q:scan.points)q.elevation=ground(q.up);
            scan.valid=scan.points[0].distance>0.;
            controls.wantedVelocity=g.velocity;
            controls.localUp=axis;
            FlightDynamics::Advance(dt,position,velocity,cues,controls,pilot,field);
        }
        std::printf("Ridge target %.0f m, gain before slope %.1f m, minimum AGL %.1f m, final AGL %.1f m, distance %.0f m\n",
                    targetAgl,lead,lowest,last,position.z);
        Require(lead>70. && lowest>targetAgl*.7 && std::abs(last-targetAgl)<2. && position.z>3800.,
                "fly over a ridge and recover commanded speed");
    }
    const Vec3d forward={0,0,1},right={0,-1,0};
    const Mission::Site target={"",-1,0.,0.,0.,0,false,false};
    Mission::World world;world.Add({},r,FlightDynamics::EntrySpace);
    const auto point=Mission::Resolve(target,{},r,0.);
    auto leg=[&](Plan plan,double metres,double clearance){
        const auto here=Normalize(up+Vec3d{0.,0.,-metres/r});
        return FlyLeg(world,point,-1,here*(r+1400.+clearance),{},forward,right,here,clearance,plan);
    };
    Require(leg({0.,0.,false,false,false},0.,RouteHeight).reached,"intermediate fix keeps cruise clearance");
    Require(leg({2000.,200.,false,true,false},0.,2000.).reached,"explicit hover altitude over unknown ground");
    Require(leg({2000.,200.,false,true,true},0.,65.).reached,"descend only at final landing fix");
    const auto normalRoute=leg({2000.,800.,false,true,false},15000.,2000.);
    const auto unlockedRoute=leg({2000.,800.,true,true,false},15000.,2000.);
    Require(normalRoute.speedLimit==RouteCruise && unlockedRoute.velocity.z>799.,
            "route can lift comfort limit without losing target");
    Require(leg({2000.,800.,true,true,false},100.,2000.).speedLimit<40.,"brake even with comfort limit lifted");
    // In unobstructed space the override must work with just an unlock,
    // even on a route with no user-entered cruise speed.
    auto transfer=[&](Plan plan){
        return FlyLeg(world,point,-1,up*(r+4e7),{},forward,right,up,4e7,plan);
    };
    Require(Length(transfer({}).velocity)==TransferCruise,"normal transfer uses its cruise setting");
    Require(Length(transfer({0.,0.,true}).velocity)==MaxGuidedSpeed,"transfer override without an explicit speed");
    Require(Length(transfer({0.,3e6,true}).velocity)==3e6,"transfer override respects explicitly selected speed");
}

void Fly(int from, int to, double latitude, double longitude, double terrain) {
    constexpr double radius=6378000, dt=.1;
    const Vec3d moon={385000000,0,0};
    Mission::World world;
    world.Add({},radius,FlightDynamics::EntrySpace);
    world.Add(moon,Celestial::Moons[0].radius,0);
    FlightDynamics::Field field={};
    field.planetRadius=radius;
    field.moonsPlaced=true;
    field.moons={moon,Vec3d{0,6e8,0},Vec3d{0,-4e8,0}};
    const Mission::Site target={"",to,latitude,longitude,0,0,false,false};
    const auto& home=world.bodies[to+1];
    // Chart elevation may be unknown on Exolune. Use live radar clearance in the terminal area.
    const auto pad=Mission::Resolve(target,home.centre,home.radius,0);
    const auto& start=world.bodies[from+1];
    Vec3d position=start.centre+Mission::Direction(12,40)*(start.radius+terrain+65);
    Vec3d velocity={};
    FlightDynamics::Controls controls={};
    controls.forward={0,0,1}; controls.up={0,1,0}; controls.right={1,0,0};
    controls.velocityCommand=true;
    FlightDynamics::Cues cues;
    FlightDynamics::Pilot pilot;
    for (unsigned tick=0;tick<60000;++tick) {
        const int body=Length(position-moon)<Celestial::Moons[0].radius*Celestial::MoonFrameOuterRadii?0:-1;
        const auto& surface=world.bodies[body+1];
        const Vec3d relative=position-surface.centre, up=Normalize(relative);
        const double clearance=Length(relative)-surface.radius-terrain;
        const auto leg=FlightComputer::FlyLeg(world,pad,body,position,velocity,controls.forward,controls.right,up,clearance);
        if (!(clearance>0) || !std::isfinite(Length(leg.velocity))) {
            std::fprintf(stderr,"FAIL: route %d -> %d, clearance %.2f m, time %.1f s\n",from,to,clearance,tick*dt);
            std::exit(1);
        }
        if (leg.reached) return;
        controls.wantedVelocity=leg.velocity;
        controls.localUp=up;
        FlightDynamics::Advance(dt,position,velocity,cues,controls,pilot,field);
    }
    std::fprintf(stderr,"FAIL: route %d -> %d did not arrive, remaining %.0f m\n",from,to,Length(position-pad.point));
    std::exit(1);
}
}

void CheckFlightComputer() {
    TestTerrainFlight();
    Fly(-1,-1,12.01,40.02,6000);
    Fly(-1,-1,-12,-140,0);
    Fly(-1,0,25,-155,0);
    Fly(0,-1,-48,163,0);
    const auto course=FlightComputer::FlyHeading(90,250,85,{1,0,0},250);
    if (Length(course-Vec3d{0,0,85})>.001) std::exit(1);
    std::puts("PASS: terrain clearance, antipodal guidance, two-way lunar transfers and compass track.");
}
