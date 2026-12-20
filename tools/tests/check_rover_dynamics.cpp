// Standalone driving checks. Compile alongside MyPlanetEngine/AirlessTerrain.cpp.
#include "../../MyPlanetEngine/RoverDynamics.h"
#include "../../MyPlanetEngine/RoverTrail.h"
#include "../../MyPlanetEngine/AirlessTerrain.h"
#include <cstdio>
#include <cstdlib>
#include <limits>

namespace {
using Rover = RoverDynamics;
constexpr double gravity = Celestial::Moons[0].gravity;
double Flat(double, double) { return 0.; }
bool Open(const Rover&) { return false; }
void Require(bool valid, const char* text) {
    if (!valid) {
        std::fprintf(stderr, "FAIL: %s\n", text);
        std::exit(1);
    }
}

template<class Ground>
void CheckContact(const Rover& pose, Ground ground, double tolerance) {
    for (size_t i = 0; i < pose.wheels.size(); ++i) {
        if(!pose.HasAxle(i/2))continue;
        const auto& wheel = pose.wheels[i];
        Require(std::abs(wheel.travel)<=Rover::Travel, "suspension stops");
        const auto p = pose.Transform(pose.Axle(i/2), i%2 ? -Rover::HalfTrack : Rover::HalfTrack, wheel.travel);
        const double gap = p.z - ground(p.x, p.y);
        Require(gap >= -tolerance, "tyre penetration");
        if (wheel.travel > -Rover::Travel) Require(gap < tolerance, "unsupported wheel above droop stop");
    }
}

void Grade(bool scout) {
    Rover rover;
    rover.scout=scout;
    auto plane = [](double x, double y) { return .23*x - .14*y + 7.; };
    for (double yaw : {0., .83, 1.57, -2.95}) {
        Require(rover.Reset(10., -4., yaw, plane), "place on slope");
        CheckContact(rover, plane, 1.e-8);
        for (const auto& wheel : rover.wheels) Require(std::abs(wheel.travel)<1.e-8, "level suspension on planar slope");
        for (int i = 0; i < 160; ++i) {
            rover.Step(1./60., {1., .35}, gravity, plane, Open);
            CheckContact(rover, plane, 1.e-7);
        }
        rover.Park();
        CheckContact(rover, plane, 1.e-7);
    }

    auto bump = [](double x, double y) { return x>1. && y>0. ? .15 : 0.; };
    Require(rover.Reset(0., 0., 0., bump), "place across bump");
    Require(rover.wheels[0].travel>rover.wheels[1].travel, "independent left spring");
    CheckContact(rover, bump, .001);
    auto broken = [](double, double){ return std::numeric_limits<double>::quiet_NaN(); };
    Require(!rover.Reset(85., 85., 1., broken) && rover.x==0., "invalid reset preserves vehicle");
    rover.Step(.05, {1.}, gravity, broken, Open);
    Require(rover.x==0. && rover.speed==0., "invalid support blocks travel");
}

void Drive(bool scout) {
    Rover rover;
    rover.scout=scout;
    for (const auto& moon : Celestial::Moons) {
        Require(rover.Reset(0., 0., 0., Flat), "vehicle reset");
        for (int i=0; i<60; ++i) rover.Step(1./60., {1.}, moon.gravity, Flat, Open);
        const double pull=rover.speed/moon.gravity;
        Require(pull>(scout?3.1:2.4) && pull<(scout?3.3:2.6), "launch uses local gravity");
        Require(std::abs(std::sin(rover.x/Rover::WheelRadius)-std::sin(rover.wheels[scout?5:3].spin))<1.e-8, "tyre rolls over accepted distance");
        const double before = rover.speed;
        rover.Step(.08, {}, moon.gravity, Flat, Open);
        Require(rover.speed>before*.9 && rover.speed<before, "coasting inertia");
        for (int i=0; i<180; ++i) rover.Step(1./60., {1., 0., true}, moon.gravity, Flat, Open);
        Require(rover.speed==0., "brake overrides accelerator");
        rover.Step(.1, {-1.}, moon.gravity, Flat, Open);
        Require(rover.speed<0., "reverse drive");
        rover.Park();
        int calls = 0;
        rover.Step(.1, {}, moon.gravity, [&](double, double){ ++calls; return 0.; }, Open);
        Require(calls==0, "parked rover reuses valid support");
    }

    Require(rover.Reset(0., 0., 0., Flat), "turn setup");
    for (int i=0; i<60; ++i) rover.Step(1./60., {1., 1.}, gravity, Flat, Open);
    const auto& w = rover.wheels;
    Require(rover.Transform(rover.Centre(),0.,0.).y>0. && rover.yaw>0., "left turn in ENU");
    Require(w[0].steer>w[1].steer && w[1].steer>0. && w[4].steer<0., "Ackermann and rear counter-steering");
    Require(w[0].steer<=(scout?.57596:Rover::MaxSteer) && w[0].spin<w[1].spin, "angle stop and shorter inner path");
}

void Steering(bool scout) {
    // Measure both rack angle and actual course. The old gravity/speed²
    // limiter retained full parking lock but lost almost all steering at speed.
    for(double speed:{20./3.6,10.,scout?14.5:12.5,Rover::MaxForward(scout)}) for(double side:{-1.,1.}) {
        Rover r;
        r.scout=scout;
        Require(r.Reset(0.,0.,0.,Flat),"moving steering setup");
        r.speed=speed;
        auto run=[&](int ticks,double command){
            for(int i=0;i<ticks;++i) {
                r.Step(1./120.,{1.,command},gravity,Flat,Open);
                Require(std::abs(r.roll)<.11 && std::abs(r.lateral)<.14*r.speed,
                        "controlled roll and drift on level ground");
            }
        };
        run(24,side);
        const double inner=std::abs(r.wheels[side>0?0:1].steer);
        Require(inner>(speed<6.?.29:speed<=10.?.14:speed<15.?.076:.046),"visible steering response at speed");
        Require(r.yawRate*side>.45,"moving turn starts within 200 ms");
        run(96,side);
        const double heading=r.yaw*side;
        Require(heading>(scout?.63:.54) && heading<1.12,"heading response in one second");
        Require(side*r.Transform(r.Centre(),0.,0.).y>1.3,"course follows the wheels");
        if(side>0)std::printf("%s %.1f km/h: rack %.1f deg in 200 ms, heading %.1f deg in 1 s\n",
                             r.Name(),speed*3.6,inner*57.29578,heading*57.29578);
        run(30,-side);
        Require(r.yawRate*side<-.23,"counter-steer within 250 ms");
        run(90,-side);
        run(60,0.);
        Require(std::abs(r.yawRate)<.04 && std::abs(r.steer)<.001,"re-centre at speed");
    }
}

void Response(bool scout) {
    Rover r;
    r.scout=scout;
    constexpr double dt=1./120.;
    Require(r.Reset(0.,0.,0.,Flat), "launch setup");
    double toTwenty=0, toFifty=0, stop=0;
    double previous=0;
    auto verifyStep=[&](const Rover& next){
        Require(next.x>=previous && next.x-previous<=.125, "cruise contact spacing");
        previous=next.x;
        return false;
    };
    for(int tick=1;tick<=1200;++tick) {
        r.Step(dt,{1.},gravity,Flat,verifyStep);
        Require(r.wheels[0].load>0. && r.wheels[4].load>0., "loaded axles during launch");
        if(!toTwenty && r.speed*3.6>=20.)toTwenty=dt*tick;
        if(!toFifty && r.speed*3.6>=50.)toFifty=dt*tick;
    }
    const double cruise=r.speed;
    const double start=r.x;
    for(int tick=1;tick<=1200 && r.speed>0;++tick) {
        r.Step(dt,{0.,0.,true},gravity,Flat,Open);
        Require(r.wheels[0].load>0. && r.wheels[4].load>0., "loaded axles during braking");
        stop=dt*tick;
    }
    const double distance=r.x-start;
    Require(r.CanExit(),"stop from maximum speed");
    Require(r.Reset(0.,0.,0.,Flat),"rack setup");
    for(int tick=0;tick<120;++tick)r.Step(dt,{1.,1.},gravity,Flat,Open);
    const double angle=r.wheels[0].steer;
    const double radius=(r.Axle(0)-r.Centre())/std::tan(angle)+r.HalfTrack;
    std::printf("%s: 0-20 %.3f s, 0-50 %.3f s, max %.2f km/h, brake %.2f m in %.2f s, lock %.2f deg, radius %.2f m\n",
        r.Name(),toTwenty,toFifty,cruise*3.6,distance,stop,angle*57.29578,radius);
    Require(toTwenty>0 && toTwenty<(scout?1.12:1.42),"0-20 response");
    Require(toFifty>toTwenty && toFifty<(scout?2.9:3.75),"0-50 response");
    Require(std::abs(cruise*3.6-(scout?90.:72.))<.01,"maximum level speed");
    Require(distance>0 && distance<(scout?43.:33.) && stop<3.5,"brake from maximum speed");
    Require(radius>3. && radius<(scout?3.7:5.1),"minimum turning radius");
}

void Controls(bool scout) {
    Rover r;
    r.scout=scout;
    auto run=[&](int steps,Rover::Input input){
        for(int i=0;i<steps;++i) r.Step(1./120.,input,gravity,Flat,Open);
    };
    Require(r.Reset(0.,0.,0.,Flat), "speed response setup");
    run(60,{.2});
    Require(r.speed>.05 && r.speed<.25,"partial torque for parking");
    run(120,{});
    Require(r.speed==0. && r.CanExit(),"lift off at parking speed");
    run(444,{1.});
    Require(r.speed*3.6>50., "reach 50 km/h within 3.7 s");
    run(636,{1.});
    Require(std::abs(r.speed-Rover::MaxForward(scout))<.01,"governed cruise");
    // Compare both throttle releases from the same 45 km/h.
    r.speed=45./3.6;
    const double position=r.x;
    run(120,{});
    Require(r.speed>11. && r.speed<12. && r.x-position>11.,"release preserves momentum");
    const double released=r.x;
    run(840,{1.,0.,true});
    Require(r.x-released<40. && r.CanExit(),"regeneration stops from cruise");
    run(600,{-1.});
    Require(std::abs(r.speed+Rover::MaxReverse)<.01,"reverse governor");
    run(420,{1.});
    Require(r.speed>1., "direction change brakes through zero");
    for(double gear:{1.,-1.})for(double side:{1.,-1.}){
        Require(r.Reset(0.,0.,0.,Flat),"steering response setup");
        run(24,{gear,side});
        Require(side*r.steer>.85,"rack responds in 200 ms");
        run(216,{gear,side});
        Require(gear*side*r.yaw>.42 && side*r.Transform(r.Centre(),0.,0.).y>.35,"tight turn in either gear");
        run(120,{gear,-side});
        Require(gear*side*r.yawRate<-.1,"reverse the turn under power");
        run(120,{gear});
        Require(std::abs(r.steer)<.001 && std::abs(r.yawRate)<.04,"wheel recentres");
    }
    auto barrier=[](const Rover& pose){return pose.HitBox(9.,0.,0.,1.,15.);};
    Require(r.Reset(0.,0.,0.,Flat),"cruise impact setup");
    r.speed=Rover::MaxForward(scout);
    for(int i=0;i<120 && !r.shock;++i)r.Step(1./120.,{1.},gravity,Flat,barrier);
    Require(!barrier(r) && r.shock>.9 && r.speed<0. && r.speed>-1.5,"cruise impact rebounds safely");
}

void Obstacles(bool scout) {
    Rover rover;
    rover.scout=scout;
    Require(rover.Reset(0., 0., 0., Flat), "wall setup");
    auto wall = [](const Rover& pose){ return pose.x + pose.Front() >= 24.; };
    for (int i=0; i<90; ++i) rover.Step(.1, {1.}, gravity, Flat, wall);
    Require(rover.x>20.5 && !wall(rover) && rover.speed==0., "stop at the wall");
    const double contact = rover.x;
    const double phase = rover.wheels[0].spin;
    rover.Step(.1, {1.}, gravity, Flat, wall);
    Require(rover.x==contact && rover.wheels[0].spin==phase, "rejected step cannot advance wheels");
    rover.Step(.1, {-1.}, gravity, Flat, wall);
    Require(rover.x<contact, "retreat after contact");

    auto ridge = [](double x, double){ return x>5. ? 1. : 0.; };
    Require(rover.Reset(0., 0., 0., ridge), "ridge setup");
    for (int i=0; i<120; ++i) rover.Step(.05, {1.}, gravity, ridge, Open);
    Require(rover.x<3. && rover.x>2.7 && rover.speed==0., "square ledge stops ascent");
}

void Impacts(bool scout) {
    // Run the same SAT and moment arms as a building in the lunar bank.
    Rover side;
    side.scout=scout;
    const auto port=side.HitBox(0.,2.55,0.,10.,1.);
    const auto starboard=side.HitBox(0.,-2.55,0.,10.,1.);
    Require(port && starboard && std::abs(port.arm+starboard.arm)<1.e-9,"mirrored broadside levers");
    auto barrier=[](const Rover& p){return p.HitBox(9.,0.,0.,1.,15.);};
    for(double angle:{0.,.39,-.39,.66,-.66}){
        Rover r;
        r.scout=scout;
        Require(r.Reset(0.,0.,angle,Flat),"approach wall");
        r.speed=6.;
        int steps=0;
        while(r.shock<.05 && ++steps<250)r.Step(1./120.,{.1},gravity,Flat,barrier);
        Require(!barrier(r) && r.shock>.4 && !r.CanExit(),"impact at safe position");
        const double before=6.*std::abs(std::sin(angle));
        const double normal=r.speed*std::cos(r.yaw)-r.lateral*std::sin(r.yaw);
        const double along=r.speed*std::sin(r.yaw)+r.lateral*std::cos(r.yaw);
        const double energy=r.speed*r.speed+r.lateral*r.lateral+r.YawMoment()*r.yawRate*r.yawRate;
        Require(energy<36. && r.pitch<0.,"dissipative impact pitches nose down");
        if(angle==0.) Require(normal<-.2 && normal>-.9 && std::abs(r.yawRate)<1.e-6,"small centred rebound");
        else {
            // A wall pushing west turns the body according to the north
            // offset of the leading corner, which changes sign with incidence.
            const double lever=(r.Front()-r.Centre())*std::sin(angle)-
                               std::copysign(r.HalfWidth*std::cos(angle),angle);
            Require(std::abs(along)>before*.85 && r.yawRate*lever>0.,
                    "glancing impulse preserves tangent and turns about the contact");
        }
        double peak=0.;
        for(int i=0;i<600;++i){
            r.Step(1./120.,{0.,0.,true},gravity,Flat,barrier);
            Require(!barrier(r),"no wall penetration after impact");
            peak=std::max(peak,r.wheels[0].load);
        }
        Require(peak>1.1 && r.shock<.001 && r.CanExit(),"front load and damped recovery after braking");
    }
    for(double sign:{-1.,1.}) for(double angle:{.07,.17,.33}) for(double speed:{12.,20.}){
        Rover r;
        r.scout=scout;
        Require(r.Reset(0.,0.,sign*angle,Flat),"approach side wall");
        r.speed=speed;
        auto wall=[&](const Rover& pose){return pose.HitBox(50.,sign*3.85,0.,120.,1.);};
        for(int tick=0;tick<240;tick++){
            r.Step(1./120.,{1.},gravity,Flat,wall);
            Require(!wall(r),"no side-wall penetration");
        }
        Require(r.x>1.8*speed && sign*r.yaw<.05,"slide along the wall and release under power");
    }
}

void Suspension(bool scout) {
    Rover r;
    r.scout=scout;
    Require(r.Reset(0.,0.,0.,Flat),"load setup");
    for(int i=0;i<60;++i) r.Step(1./120.,{1.},gravity,Flat,Open);
    Require(r.wheels[4].load>r.wheels[0].load && r.pitch>0.,"acceleration transfers load rearward");
    for(int i=0;i<30;++i) r.Step(1./120.,{0.,0.,true},gravity,Flat,Open);
    Require(r.wheels[0].load>r.wheels[4].load && r.pitch<0.,"braking transfers load forward");
    auto ridge=[](double x,double y){
        const double d=x-3.;
        return y>0. && std::abs(d)<.8 ? .055*(1.+std::cos(3.92699081699*d)) : 0.;
    };
    Require(r.Reset(0.,0.,0.,ridge),"one-sided ridge setup");
    r.speed=3.;
    double roll=0., split=0.;
    for(int i=0;i<480;++i){
        r.Step(1./120.,{.12},gravity,ridge,Open);
        roll=std::max(roll,std::abs(r.roll));
        split=std::max(split,r.wheels[0].load-r.wheels[1].load);
        for(const auto& w:r.wheels)Require(w.load>=0.,"ground never pulls a tyre down");
    }
    Require(split>.5 && roll>.002 && std::abs(r.roll)<.0005,"independent damper response settles");
    Rover slow,fast;
    slow.scout=fast.scout=scout;
    for(int i=0;i<90;++i) slow.Step(1./30.,{1.,.46},gravity,ridge,Open);
    for(int i=0;i<360;++i) fast.Step(1./120.,{1.,.46},gravity,ridge,Open);
    Require(std::hypot(slow.x-fast.x,slow.y-fast.y)<.001 && std::abs(slow.z-fast.z)<.001,"30 and 120 Hz agree");
}

void Boulders(bool scout) {
    Rover rover;
    rover.scout=scout;
    Rover::Boulder rock = {{0.,0.,0.}, .55, .50};
    auto hit = [&](const Rover& trial){ return trial.EntersBoulder(rover,rock); };
    for (double direction : {-1.,1.}) {
        Require(rover.Reset(0.,0.,.86,Flat), "rock setup");
        rock.base = rover.Transform(6.*direction,0.,0.);
        for (int i=0; i<70; ++i) rover.Step(.1,{direction},gravity,Flat,hit);
        const double stop = std::hypot(rover.x,rover.y);
        const double reach=(direction<0?rover.Rear():rover.Front())+rock.radius;
        Require(rover.speed==0. && stop>6.-reach-.08 && stop<=6.-reach, "blocked on approach");
        rover.Step(.1,{-direction},gravity,Flat,hit);
        Require(std::hypot(rover.x,rover.y)<stop, "retreat from boulder");
        // An asynchronous update may place an obstacle inside the chassis.
        rock.base = rover.Transform(0.,0.,0.);
        auto range=[&](){return std::hypot(rover.x-rock.base.x,rover.y-rock.base.y);};
        for (int i=0; i<45 && range()<12.; ++i) rover.Step(.1,{-direction},gravity,Flat,hit);
        Require(range()>=12., "clear late rock in either gear");
        for (int i=0; i<180; ++i) rover.Step(.1,{direction},gravity,Flat,hit);
        Require(rover.speed==0. && std::abs(range()-reach)<.01, "re-entry after clearing rock");
    }
    Require(rover.Reset(0.,0.,0.,Flat), "rock pass setup");
    rock.base = {rover.Front()+.60,0.,0.};
    auto trial = rover;
    trial.x = .25;
    Require(hit(trial), "nose approaches boulder");
    trial.z = 1.;
    Require(!hit(trial), "clear boulder in free flight");
    trial.z = 0.;
    rock.height = .20;
    Require(!hit(trial), "ignore low scree");
}

void Drop(bool scout) {
    // All wheels unload after leaving a ledge. Braking and steering cannot
    // change the trajectory until a tyre reaches the lower surface.
    auto ledge = [](double x, double){ return x < 14. ? 0. : -2.; };
    constexpr double dt=1./120.;
    // A tilted hull can clear steep ground without the surface acting as
    // a wall. Droop stops alone cannot supply an impulse to the chassis.
    Rover jump;
    jump.scout=scout;
    jump.speed=7.;
    jump.z=12.;
    jump.pitch=-.62;
    jump.roll=.54;
    for(auto& wheel:jump.wheels)wheel.travel=-Rover::Travel;
    const auto start=jump.Transform(jump.Centre(),0.,0.);
    for(int tick=0;tick<60;++tick)jump.Step(dt,{0.,1.,true},gravity,
        [](double x,double y){return 1.1*x+.4*y;},Open);
    const auto end=jump.Transform(jump.Centre(),0.,0.);
    Require(!jump.Grounded() && jump.shock==0. && std::abs(end.x-start.x-3.5)<1.e-8 &&
            std::abs(end.z-start.z+.125*gravity)<1.e-8,"airborne chassis clears steep relief");
    for (const auto& moon : Celestial::Moons) {
        Rover rover;
        rover.scout=scout;
        Require(rover.Reset(0., 0., 0., ledge), "ledge setup");
        rover.speed = 6.;
        int airborne = 0;
        for (int i=0; i<1200; ++i) {
            if (rover.Grounded()) {
                rover.Step(dt, {.21}, moon.gravity, ledge, Open);
                continue;
            }
            const auto before = rover;
            rover.Step(dt, {0., 1., true}, moon.gravity, ledge, Open);
            if (!rover.Grounded()) {
                // The two models share the access datum. During a jump the
                // mass centre follows a parabola while the sill pitches.
                auto height=[](const Rover& r){return r.Transform(r.Centre(),0.,0.).z;};
                const double change = height(rover) - height(before);
                rover.Step(dt, {1., 1.}, moon.gravity, ledge, Open);
                if (rover.Grounded()) continue;
                const double accel = (height(rover) - height(before) - 2*change)/(dt*dt);
                Require(std::abs(accel+moon.gravity)<1.e-7, "ballistic descent follows local gravity");
                Require(rover.speed==before.speed && rover.yaw==before.yaw, "traction lost in flight");
                ++airborne;
            }
        }
        Require(airborne>2 && rover.Grounded() && std::abs(rover.z+2.)<.003, "landing recovers support");
    }
}

void Trails(bool scout) {
    RoverTrail marks;
    RoverTrail::Last contact;
    RoverTrail::Grid grid;
    Rover r;
    r.scout=scout;
    Require(r.Reset(0.,0.,0.,Flat), "trail start");
    marks.Upload(grid,0,0);
    Require(!grid.enabled, "parked wheels leave no path");
    r.speed=1;
    marks.Sample(contact,r);
    r.x=.48;
    marks.Sample(contact,r);
    marks.Upload(grid,0,0);
    Require(grid.enabled && marks.cursor==2, "one print per tyre lane");
    for(unsigned i=0;i<2;++i){
        const auto& s=grid.strips[i];
        const int col=int((s.x-grid.x)/grid.cell),row=int((s.y-grid.y)/grid.cell);
        Require(grid.mask[row*32+col]==1u && s.x<0 && s.u>s.x, "last axle covers grid boundary");
    }
    r.speed=-1;
    marks.Sample(contact,r);
    Require(marks.cursor==2, "no line across chassis on reversal");
    r.x=0;
    marks.Sample(contact,r);
    Require(marks.strips[2].x>0 && marks.strips[2].u<marks.strips[2].x, "reverse stamps front axle");
    for(int i=1;i<=200;++i){r.x=-.5*i;marks.Sample(contact,r);}
    marks.Upload(grid,0,0);
    for(auto word:grid.mask)Require(!word,"bounded history discards old tracks");
}

void Moons(bool scout) {
    for (unsigned i=0; i<Celestial::Moons.size(); ++i) {
        const auto surface = Airless::MoonSurface(i);
        auto ground = [&](double x, double y) { return surface.Height({surface.radius, x, y}); };
        Rover rover;
        rover.scout=scout;
        Require(rover.Reset(0., 0., 0., ground), "natural lunar field");
        const double g = Celestial::Moons[i].gravity;
        for (int j=0; j<480; ++j) {
            rover.Step(1./60., {1., .25}, g, ground, Open);
            CheckContact(rover, ground, .025);
        }
        Require(std::hypot(rover.x, rover.y)>2., "drive on the natural field");
        Require(rover.Reset(0.,0.,0.,ground), "rough course setup");
        for(int j=0;j<6000;++j) {
            rover.Step(1./60.,{j<5800?1.:0.,.75*std::sin(.015*j),j>=5800},g,ground,Open);
            Require(std::abs(rover.roll)<std::atan(Rover::HalfTrack/Rover::CentreHeight) &&
                    std::abs(rover.pitch)<std::atan((Rover::Axles.front()-Rover::CentreX)/Rover::CentreHeight),
                    "rough course stays inside the upright contact model");
            Require(std::isfinite(rover.z) && std::isfinite(rover.yawRate),"finite landing state");
        }
    }
}
}

int main() {
    for(bool scout:{false,true}){
        Response(scout);
        Steering(scout);
        Grade(scout);
        Drive(scout);
        Controls(scout);
        Obstacles(scout);
        Impacts(scout);
        Suspension(scout);
        Boulders(scout);
        Drop(scout);
        Trails(scout);
        Moons(scout);
    }
    std::puts("Both rovers passed on three moons.");
}
