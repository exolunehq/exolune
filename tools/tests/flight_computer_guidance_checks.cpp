#include "../../MyPlanetEngine/FlightComputerGuidance.h"
#include <cstdio>
#include <cstdlib>

namespace {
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
    Fly(-1,-1,12.01,40.02,6000);
    Fly(-1,-1,-12,-140,0);
    Fly(-1,0,25,-155,0);
    Fly(0,-1,-48,163,0);
    const auto course=FlightComputer::FlyHeading(90,250,85,{1,0,0},250);
    if (Length(course-Vec3d{0,0,85})>.001) std::exit(1);
    std::puts("PASS: terrain clearance, antipodal guidance, two-way lunar transfers and compass track.");
}
