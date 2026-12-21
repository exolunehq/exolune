// Compile as C++14 with MyPlanetEngine/AirlessTerrain.cpp.
#include "../../MyPlanetEngine/V9Pickup.h"
#include "../../MyPlanetEngine/AirlessTerrain.h"
#include <cstdio>
#include <cstdlib>

namespace {
void Require(bool ok,const char* why){
    if(!ok){std::fprintf(stderr,"FAIL: %s\n",why);std::exit(1);}
}
constexpr Vec3d Up={0,0,1},Ahead={1,0,0};
bool Empty(Vec3d,double){return false;}

void Survey(){
    V9Pickup::Survey s;
    s.east=Ahead;s.north={0,1,0};
    double h=0.;
    Require(!s.Read({},h),"no parking on missing terrain");
    s.samples.resize(V9Pickup::Count);
    for(int y=0;y<V9Pickup::Side;++y)for(int x=0;x<V9Pickup::Side;++x){
        s.samples[y*V9Pickup::Side+x]={100.f+.25f*(x-V9Pickup::Side/2),0.f};
    }
    Require(s.Read({.25,0.,0.},h) && h==100.125,"subcell height at shoe");
    Require(!s.Read({23,0,0},h) && !s.Read({0,0,-1.e7},h),"reject stale patch");
    s.samples[V9Pickup::Count/2].water=104;
    Require(!s.Read({.25,0.,0.},h),"reject shore clipping shoe");
}
void Pickup(){
    auto slope=[](Vec3d& p){p.z=.21*p.x;return true;};
    auto flat=[](Vec3d& p){p.z=0;return true;};
    auto blocked=[](Vec3d,double){return true;};
    V9Pickup::Pose p;
    Require(V9Pickup::Find(p,{},Up,Ahead,.6,slope,Empty),"fit sloping ground");
    Require(Length(p.deck)>8 && Dot(p.up,Normalize({-.21,0,1}))>.999999,"out of pedestrian and tilted");
    const auto ramp=p.deck-p.forward*V9Cabin::StairEnd;
    Require(Length(ramp)<5. && std::abs(ramp.z-.21*ramp.x)<.001,"accessible ramp on slope");
    const auto previous=p.deck;
    Require(!V9Pickup::Find(p,{},Up,Ahead,.6,flat,blocked) && Length(p.deck-previous)==0,"blocked, retain previous pose");
    auto steep=[](Vec3d& p){p.z=.5*p.x;return true;};
    auto wet=[](Vec3d& p){return false;};
    Require(!V9Pickup::Find(p,{},Up,Ahead,.6,steep,Empty),"steep surface rejected");
    Require(!V9Pickup::Find(p,{},Up,Ahead,.6,wet,Empty),"flooded surface rejected");
    auto wall=[](Vec3d q,double r){return q.x+r>5;};
    Require(V9Pickup::Find(p,{},Up,Ahead,.6,flat,wall) && p.deck.x<0,"search alternate orientation");
    auto ring=[](Vec3d q,double r){return r>7 && Length(q)<11.;};
    Require(V9Pickup::Find(p,{},Up,Ahead,.6,flat,ring) && Length(p.deck)>11,"search second ring");
    auto rock=[](Vec3d& q){q.z=Length(q-Vec3d{13.5,2.,0.})<.4?1.:0.;return true;};
    auto step=[](Vec3d& q){q.z=q.x<=4.2?-1.:0.;return true;};
    p={{9.5,0,0},Ahead,Up};
    Require(!V9Pickup::Accessible(p,{},Up,.6,rock),"clear entire hull");
    Require(!V9Pickup::Accessible(p,{},Up,.6,step),"bottom tread must meet ground");
}
void AirlessPickup(unsigned body,double latitude,double longitude,double heading){
    const auto surface=Airless::MoonSurface(body);
    const Vec3d centre={3e8,-5e7,2e8};
    auto probe=[&](Vec3d& p){
        const auto n=Normalize(p-centre);
        p=centre+n*(surface.radius+surface.Height({n.x,n.y,n.z}));
        return true;
    };
    const double a=latitude*TransportLanding::Degree,b=longitude*TransportLanding::Degree;
    const Vec3d up={std::cos(a)*std::cos(b),std::sin(a),std::cos(a)*std::sin(b)};
    const Vec3d north=Normalize(Vec3d{0.,1.,0.}-up*up.y);
    const Vec3d ahead=Rotate(north,up,heading*TransportLanding::Degree);
    Vec3d walker=centre+up*surface.radius;
    probe(walker);
    V9Pickup::Pose p;
    Require(V9Pickup::Find(p,walker,up,ahead,.65,probe,Empty),"ungraded lunar terrain");
    const auto origin=p.deck+p.up*TransportEquipment::PadDepth;
    double gap=0.;
    for(int k=0;k<3;++k){
        const auto foot=TransportLanding::Foot(k,origin,p.forward,p.up);
        auto q=foot;probe(q);
        gap=std::max(gap,Length(q-foot));
    }
    std::printf("Moon %u, distance %.2f m, maximum shoe gap %.4f m\n",body+1,Length(p.deck-walker),gap);
    Require(gap<.045,"reproject all feet after pose");
}
}
int main(){
    Survey();Pickup();
    AirlessPickup(0,-49.4,-69.12,16);
    AirlessPickup(0,-49.398,-69.12,180);
    AirlessPickup(1,-10.,14.,0.);
    for(unsigned i=0;i<Celestial::Moons.size();++i)AirlessPickup(i,0.,90.,90.);
    std::puts("PASS: terrain pickup, dry support, obstruction, access and lunar frames.");
}
