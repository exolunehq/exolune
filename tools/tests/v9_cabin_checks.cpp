// Standalone C++14 checks for the V9 walking profile. No GPU or game required.
#include "../../MyPlanetEngine/V9Cabin.h"
#include "../../MyPlanetEngine/V9Footsteps.h"
#include "../../MyPlanetEngine/WalkController.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace {
using namespace V9Cabin;
static_assert(Radius==Walker::Radius,"V9 and walking capsule disagree");

void Check(bool ok,const char* message) {
    if(!ok){
        std::fprintf(stderr,"V9 cabin: %s\n",message);
        std::exit(1);
    }
}

void Footsteps(bool down) {
    using namespace V9Footsteps;
    for(int level=0;level<=Risers;++level){
        const auto planted=Plant(level);
        const auto column=Sample(0,planted.y,Ground,true,1.);
        Check(std::abs(planted.z-(Ground+level*StairRise))<1.e-6,"missed a tread");
        Check(std::abs(planted.z-column.floor)<1.e-6,"walker and passenger disagree");
        const int beat=down?-level:level;
        const int side=level%2;
        for(int tick=0;tick<200;++tick){
            const double clock=beat+tick/200.;
            const auto still=Step(clock,side,down),moving=Step(clock,1-side,down);
            Check(still.y==planted.y && still.z==planted.z,"stance drift");
            Check(moving.z+.0001>=V9Footsteps::Floor(moving.y),"swing intersects the next riser");
        }
        for(int foot=0;foot<2;++foot){
            const auto before=Step(std::nextafter(double(beat),double(beat)-1),foot,down);
            const auto after=Step(double(beat),foot,down);
            Check(std::hypot(before.y-after.y,before.z-after.z)<1.e-8,"pop at double support");
        }
    }
}

void Route(double x,double from,double to,double ground) {
    const double sign=from<to?1.:-1.;
    Column previous=Sample(x,from,ground,true,1.);
    int risers=0;
    for(double y=from;sign*(to-y)>0.;y+=sign*.012){
        const auto c=Sample(x,y,ground,true,1.);
        Check(!c.blocked,"open route obstructed");
        Check(std::max(c.floor,previous.floor)+Walker::Eye<=std::min(c.ceiling,previous.ceiling),
              "standing eye crosses a ceiling on a step");
        Check(std::abs(c.floor-previous.floor)<=Walker::MaxStep,"disconnected support");
        if(std::abs(c.floor-previous.floor)>.10)++risers;
        if(y<=StairEnd)Check(c.support,"unsupported step or hinge");
        if(y<=HingeY)Check(c.inside,"unclassified cabin floor");
        previous=c;
    }
    Check(risers==8,"expected eight deployed risers");
}

// Rebase the walking patch at every frame. The grid heading is independent
// of the landing stand, and controls and contact normals must agree in both.
void Approach(double x,double steer,double angle,int hz,bool sprint) {
    const double co=std::cos(angle),si=std::sin(angle);
    double y=StairEnd+1.6;
    Walker w;
    w.waterFloor=-1.e6;
    WalkTerrain terrain;
    terrain.fixture=[&](double u,double v,double h){
        const auto c=Sample(x+co*u-si*v,y+si*u+co*v,Ground+h,true,1.);
        WalkTerrain::Fixture hit;
        hit.blocked=c.blocked; hit.support=c.support;
        hit.floor=c.floor-Ground; hit.ceiling=c.ceiling-Ground;
        hit.nx=co*c.normal.x+si*c.normal.y; hit.ny=-si*c.normal.x+co*c.normal.y;
        hit.penetration=c.penetration;
        return hit;
    };
    for(int frame=0;frame<10*hz && y>PilotStandY;++frame){
        w.x=w.y=0.;
        w.Advance(1./hz,{co*steer-si,-si*steer-co,sprint,false,false},terrain);
        x+=co*w.x-si*w.y;
        y+=si*w.x+co*w.y;
        const auto c=Sample(x,y,Ground,true,1.);
        Check(!c.blocked && w.grounded && std::abs(w.elevation+Ground-c.floor)<1.e-6,
              "walker lost the supported interval");
    }
    Check(y<=PilotStandY && y>=PilotBack+Radius,"off-centre approach stuck or crossed the pilot seat");
}

void Walls(double side) {
    for(double y=-6.40;y<5.70;y+=.045){
        bool stopped=false;
        for(double x=2.85;x>0;x-=.03){
            const auto c=Sample(side*x,y,Ground,true,1.);
            Check(!c.support,"side entry through hull");
            if(!c.blocked)continue;
            Check(side*c.normal.x<=0. && std::abs(std::hypot(c.normal.x,c.normal.y)-1.)<1.e-6,
                  "exterior slide normal");
            stopped=true;
            break;
        }
        Check(stopped,"no side collision");
    }
    for(double row:SeatY){
        const auto c=Sample(side*.13,row,Ground,true,1.);
        Check(c.blocked && c.normal.x*side>.99,"seat armrest");
        Check(!Sample(side*.09,row,Ground,true,1.).blocked,"walkable aisle");
    }
    const auto jamb=Sample(side*.22,DoorY+.16,Ground,true,1.);
    Check(jamb.blocked && jamb.normal.x*side>0. && jamb.normal.y<0.,"rounded jamb contact");
    const auto rail=Sample(side*.14,4.90,Ground,true,1.);
    Check(rail.blocked && rail.normal.x*side>.99,"stair stringer");
    Check(Sample(side*.24,1.30,Ground,true,1.).blocked,"airlock kick panel");
    Check(!Sample(side*2.85,1.30,Ground,true,1.).blocked,"exterior keeps the apron");
}
}

int main() {
    using namespace V9Cabin;
    Footsteps(false);
    Footsteps(true);
    for(double side:{-1.,1.}){
        Walls(side);
        Route(side*.09,7.20,PilotStandY,Ground);
        Route(side*.09,PilotStandY,7.20,Ground);
    }
    Route(0.,7.20,PilotStandY,Ground-.05);
    Route(0.,PilotStandY,7.20,Ground+.05);
    const auto apron=Sample(0,6.20,Ground+.012,true,0.);
    Check(!apron.blocked && !apron.support && apron.floor==Ground+.012,"exterior terrain replaced");
    Check(apron.ceiling<1.e19 && apron.ceiling-apron.floor>=Walker::Eye,"aft overhang height");
    for(int i=0;i<8;++i){
        const auto step=Sample(0.,5.60-i*.2375,Ground,true,1.);
        Check(std::abs(step.floor-(-2.4526+i*.1862))<.001,"deployed tread height");
    }
    Check(std::abs(Sample(0,3.50,Ground,true,1.).floor+1.1492)<.001,"hinge support");
    Check(Sample(0,2.45,Ground,true,1.).floor==Deck,"airlock bridge");
    const auto pilot=Sample(0,PilotStandY,Ground,true,1.);
    Check(!pilot.blocked && pilot.inside && pilot.floor==Deck,"pilot transfer");
    const auto back=Sample(0,-3.66,Ground,true,1.);
    Check(back.blocked && back.normal.y<0.,"pilot backrest");
    for(double open:{0.,.25,.5,.60}){
        const auto door=Sample(0,DoorY+.045,Ground,true,open);
        Check(door.blocked && door.normal.y<0.,"early passage through moving door");
    }
    Check(!Sample(0,DoorY,Ground,true,.70).blocked,"usable door opening");
    Check(Sample(0,5.6,Ground,false,1.).blocked,"no stairs on closed hatch");
    Check(Sample(0,3.4,Ground,false,1.).blocked,"no unsupported exit at the hinge");
    Check(!Sample(0,1.0,Ground,false,1.).blocked,"closed hatch keeps the cabin usable");
    for(double x:{-.16,-.13,.13,.16})for(double drift:{-.04,0.,.04})
        for(double angle:{0.,.73})for(int hz:{30,60,144})for(bool sprint:{false,true})
            Approach(x,drift,angle,hz,sprint);
    std::puts("V9 cabin checks passed.");
}
