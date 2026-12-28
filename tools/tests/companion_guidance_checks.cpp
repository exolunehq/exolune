// Isolated companion controls against the same six-wheel physics as the game.
#include "../../MyPlanetEngine/ComputerSurface.h"
#include <cstdio>

int main() {
    using namespace ComputerSurface;
    using Task=Guidance::Task;
    if(Quarter(79.,1.)!=0 || Quarter(79.,-1.)!=2 || Quarter(365.+78.,1.)!=3 || Quarter(0.,-1.)!=1)
        return 1;
    auto flat=[](double,double){return 0.;};
    Guidance pilot;
    pilot.Begin(Task::Navigate,2,RoverDynamics{},50.,0.,5.);
    for(int tick=0;tick<120;++tick){
        if(!pilot.DriverOverride(2,{1.,0.,false}) || !pilot.DriverOverride(2,{0.,-.5,false}) ||
           !pilot.DriverOverride(2,{0.,0.,true}) || !pilot.DriverOverride(1,{}) ||
           pilot.DriverOverride(2,{}))return 3;
    }
    int failed=0, count=0;
    for(int hz:{30,60,120}) {
        Fleet fleet;
        RoverDynamics a,b;
        a.Reset(0.,0.,0.,flat);
        b.Reset(0.,30.,0.,flat);
        b.scout=true;
        fleet.orders[0].Drive(0,a,true,{.6,0.,false},2.);
        fleet.orders[1].Begin(Task::Navigate,1,b,45.,30.,4.,true);
        if(!fleet.Uncrewed(0) || !fleet.Uncrewed(1) || fleet.Pickup())return 4;
        for(int tick=0;tick<60*hz;++tick){
            for(size_t i=0;i<2;++i){
                auto& r=i?b:a;
                auto& g=fleet.orders[i];
                if(g.Active())r.Step(1./hz,g.Advance(1./hz,r,100.),1.62,flat,[](const RoverDynamics&){return false;});
            }
        }
        if(a.x<=.5 || !a.CanExit() || !b.CanExit() || b.x<41. || fleet.Find(0)->Active() || fleet.Find(1)->Active())
            return 5;
        fleet.orders[0].Drive(0,a,true,{1.,0.,false},1.);
        if(!fleet.orders[0].Advance(1./hz,a,6.).brake)return 6;
        auto check=[&](Task task,double x,double y,bool wall=false) {
            RoverDynamics r;
            r.Reset(0.,0.,0.,flat);
            if(task==Task::Stop)r.speed=5.;
            Guidance g;
            g.Begin(task,0,r,x,y,4.2);
            const auto obstacle=[&](const RoverDynamics& pose){return wall && pose.x>12.;};
            const double dt=1./hz;
            for(int i=0;i<200*hz && g.Active();i++){
                auto input=g.Advance(dt,r,std::hypot(r.x-x,r.y-y));
                r.Step(dt,input,1.62,flat,obstacle);
            }
            const double range=std::hypot(r.x-x,r.y-y);
            const bool arrived=wall ? r.x<=12. && g.blocked :
                               task==Task::Stop ? r.x<20. :
                               task==Task::Pickup ? range>=5.5 && range<=8.1 : range<=2.9;
            ++count;
            if(g.Active() || !r.CanExit() || !arrived || (g.blocked && !wall)){
                std::printf("Failed task %d (%g,%g) at %d Hz, range %.3f, speed %.3f, time %.2f, blocked %d\n",
                            int(task),x,y,hz,range,r.speed,g.elapsed,int(g.blocked));
                ++failed;
            }
        };
        check(Task::Pickup,50.,0.);
        check(Task::Pickup,-32.,0.);
        check(Task::Pickup,1.,42.);
        check(Task::Pickup,-43.,28.);
        check(Task::Navigate,270.,35.);
        check(Task::Navigate,40.,-22.);
        check(Task::Navigate,40.,0.,true);
        check(Task::Stop,50.,0.);
    }
    std::printf("Companion guidance: %d/%d passed\n",count-failed,count);
    return failed?2:0;
}
