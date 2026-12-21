// Standalone functional tests. Build in C++14, no game window or GPU.
#include "../../MyPlanetEngine/V9Recall.h"
#include "../../MyPlanetEngine/TransportLanding.h"
#include "../../MyPlanetEngine/CelestialSystem.h"
#include <cstdio>
#include <cstdlib>

namespace {
using namespace V9Recall;
constexpr double Depth=TransportEquipment::PadDepth;
constexpr Vec3d X={1.,0.,0.},Y={0.,1.,0.},Z={0.,0.,1.};
void Check(bool ok,const char* why){
    if(!ok){std::fprintf(stderr,"FAIL: %s\n",why);std::exit(1);}
}
Mission::World System(double t){
    Mission::World world;
    world.Add({},6378000.,100000.);
    const auto bodies=Celestial::System(t,{1,0,0});
    for(unsigned i=0;i<Celestial::MoonCount;++i){
        const auto p=bodies[i].position;
        world.Add({p.x*1000,p.y*1000,p.z*1000},Celestial::Moons[i].radius,0.);
    }
    return world;
}
Pose Stand(const Mission::Sphere& body,Vec3d normal,double slope,double height=0.){
    const auto ahead=Mission::Detail::Level(Z,normal,Y);
    const auto axis=Cross(normal,ahead);
    const auto up=Rotate(normal,axis,slope);
    return {body.centre+normal*(body.radius+height)+up*Depth,Rotate(ahead,axis,slope),up};
}
void Run(int from,int to,Vec3d normal,Vec3d end,bool abort=false,double altitude=0.,Vec3d initial={},double dt=.04){
    const auto start=System(0.);
    const auto& a=start.bodies[from+1];
    const auto& b=start.bodies[to+1];
    const auto p=Stand(a,normal,0.,altitude);
    auto q=Stand(b,end,.18);
    q.forward=q.forward*(-1.);
    Flight flight;
    Check(flight.Begin(start,from,p,to,q,initial),"plan rejected");
    const auto eta=flight.Remaining();
    const double gap=flight.distance;
    Check(!flight.Advance(0,start,true) && Length(flight.pose.position-p.position)<1e-6,"departure moved");
    Check(Length(flight.velocity-initial)<1e-6,"lost initial velocity");
    Check(eta>10. && eta<70.,"duration out of range");
    if(gap<1200.)Check(eta<21.,"short flight took too long");
    bool lifted=false,crossed=false,approached=false,final=false,hover=false;
    double t=0.,stall=0.,minimum=1.e10;
    auto old=start;
    for(int k=0;k<12;++k){
        t+=dt;
        old=System(t);
        Check(!flight.Advance(0.,old,true) && flight.Remaining()==eta,"preparation advanced flight");
        Check(Length(flight.pose.position-old.bodies[from+1].centre-(p.position-a.centre))<1e-6,"preparation drift");
    }
    const double launch=t;
    for(int k=0;k<int(100./dt);++k){
        const auto prior=flight.pose;
        const auto speed=flight.velocity;
        const double before=flight.distance;
        t+=dt;
        const auto world=System(t);
        const auto& target=world.bodies[to+1];
        const auto site=target.centre+(q.position-b.centre);
        if(abort && !hover && before<7. && flight.stage==Stage::Final)stall=7.;
        const bool done=flight.Advance(dt,world,stall<=0.);
        stall-=dt;
        const auto& here=flight.pose;
        Check(Detail::Valid(here) && Detail::Valid(flight.velocity),"non-finite flight");
        Check(std::abs(Dot(here.forward,here.up))<1e-7,"nonorthogonal frame");
        Check(Length(here.forward-prior.forward)<3.2*dt && Length(here.up-prior.up)<2.*dt,"instantaneous rotation");
        Check(std::abs(flight.distance-Length(here.position-site))<1e-5,"range ignores moving target");
        if(before<100. && (flight.stage==Stage::Approach || flight.stage==Stage::Final || flight.stage==Stage::Hover)){
            const auto displacement=(here.position-target.centre)-(prior.position-old.bodies[to+1].centre);
            Check(Length(displacement)<120.*dt,"jump at arrival");
        }
        if(flight.stage==Stage::Final || flight.stage==Stage::Hover)
            Check(Length(flight.velocity-speed)<19.*dt,"abrupt reversal during descent");
        // Check the whole chord in each moving body's reference frame.
        for(unsigned j=0;j<world.count;++j){
            bool between;
            const auto& body=world.bodies[j];
            const auto clearance=Mission::Detail::Passage(prior.position-old.bodies[j].centre,
                here.position-body.centre,{},between)-body.radius;
            minimum=std::min(minimum,clearance);
            Check(clearance>2.45,"swept through body");
        }
        old=world;
        lifted|=flight.stage==Stage::Lift;
        crossed|=flight.stage==Stage::Transit;
        approached|=flight.stage==Stage::Approach;
        final|=flight.stage==Stage::Final;
        if(flight.stage==Stage::Hover && flight.distance>12.99 && Length(flight.velocity)<.01)hover=true;
        if(done){
            Check(flight.stage==Stage::Parked && flight.body==to && flight.Remaining()==0.,"unfinished flight");
            Check(lifted && crossed && approached && final && (!abort || hover),"missing stage");
            Check(Length(flight.velocity)==0. && flight.distance<1e-6,"landing residual");
            for(unsigned j=0;j<3;++j){
                const auto foot=TransportLanding::Foot(j,here.position,here.forward,here.up);
                Check(std::abs(Dot(foot-site,q.up)+Depth)<1e-6,"foot not on plane");
            }
            Check(Length(here.forward-q.forward)<1e-8,"wrong ramp orientation");
            Check(abort || std::abs((t-launch)-eta)<dt+1e-6,"arrival does not match ETA");
            std::printf("%d to %d: %.0f m, %.2f s, min %.2f m%s\n",from,to,gap,t-launch,minimum,abort?" (interrupted)":"");
            return;
        }
    }
    Check(false,"did not arrive");
}
void Blocked(){
    Mission::World w;
    w.Add({},6378000.,100000.);
    w.Add(X*(-120e6),1.8e6,0.);
    w.Add(X*120e6,.7e6,0.);
    w.Add(X*45e6,.26e6,0.);
    Flight f;
    Check(f.Begin(w,0,Stand(w.bodies[1],X,0.),1,Stand(w.bodies[2],X*(-1.),0.)),"occluded plan");
    for(int i=0;i<800;++i){
        const auto prev=f.pose.position;
        const bool done=f.Advance(.1,w,true);
        for(unsigned j=0;j<w.count;++j){
            bool between;
            const auto& s=w.bodies[j];
            Check(Mission::Detail::Passage(prev,f.pose.position,s.centre,between)>s.radius,"cut occluding body");
        }
        if(done)return;
    }
    Check(false,"occluded plan timed out");
}
}

int main(){
    for(double metres:{10.,100.,1000.,100000.,6378000.*Mission::Pi})
        Run(-1,-1,X,Rotate(X,Y,metres/6378000.));
    Run(-1,-1,X,X);
    Run(0,0,Z,Rotate(Z,X,.0005),true);
    Run(-1,-1,X,Z,false,3200.,{-80.,80.,910.});
    Run(-1,-1,Z,X,false,125e6,{0.,0.,-43000.});
    Run(-1,1,Z,X,false,130e6,{1000.,0.,-3000.});
    for(int i=-1;i<3;++i)for(int j=-1;j<3;++j)if(i!=j)
        Run(i,j,Mission::Direction(31.,-77.),Mission::Direction(-61.,95.),false,0.,{},.1);
    Blocked();
    std::puts("PASS: departure, mobile interception, occlusion, hover and V9 support.");
}
