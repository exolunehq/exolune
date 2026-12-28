// Companion state shared by the UI and the flight computer.
// Angles in radians, distances in the rover bank's east/north metre chart.
#pragma once
#include "PlanetYear.h"
#include "RoverDynamics.h"
#include <map>

namespace ComputerSurface {
enum class Station { Outside, Transfer, Rover, Ship };

inline int Quarter(double yearDay, double latitude) {
    const double day=PlanetYear::Wrap(yearDay-PlanetYear::Equinox);
    return (int(4*day/PlanetYear::Days)+(latitude<0?2:0))%4;
}

struct Guidance {
    enum class Task { Idle, Pickup, Navigate, Stop, Direct };
    Task task=Task::Idle;
    size_t index=0;
    double x=0, y=0, speed=0, range=0;
    double stalled=0, elapsed=0, nearest=0, deadline=0;
    bool reverse=false, blocked=false, remote=false;
    RoverDynamics::Input input={};

    bool Active() const { return task!=Task::Idle; }
    bool Uncrewed() const { return remote || task==Task::Pickup; }
    const char* Mode() const {
        switch(task){
            case Task::Navigate:return "navigate";
            case Task::Pickup:return "pickup";
            case Task::Direct:return "direct";
            case Task::Stop:return "braking";
            default:return "idle";
        }
    }
    // Sample every tick. A key may already be down when a delayed order arrives.
    bool DriverOverride(size_t driver,const RoverDynamics::Input& held) const {
        return driver!=index || held.throttle!=0. || held.steer!=0. || held.brake;
    }
    void Begin(Task t, size_t i, const RoverDynamics& r, double east, double north, double cruise, bool uncrewed=false) {
        *this={};
        remote=uncrewed;
        task=t; index=i; x=east; y=north; speed=cruise;
        range=nearest=std::hypot(x-r.x,y-r.y);
        deadline=45.+range/.5;
        reverse=std::cos(std::atan2(y-r.y,x-r.x)-r.yaw)<-.35;
    }
    void Drive(size_t i,const RoverDynamics& r,bool uncrewed,RoverDynamics::Input axes,double seconds){
        Begin(Task::Direct,i,r,r.x,r.y,0.,uncrewed);
        input=axes;
        deadline=seconds;
    }
    RoverDynamics::Input Advance(double dt, const RoverDynamics& r, double observerDistance) {
        if(!Active())return {};
        elapsed+=dt;
        const bool tooClose=Uncrewed() && observerDistance<7.;
        if(task==Task::Direct){
            blocked=tooClose || r.shock>.16;
            if(!blocked && elapsed<=deadline)return input;
            task=Task::Stop;
        }
        if(task==Task::Stop){
            if(r.CanExit())task=Task::Idle;
            return {0.,0.,true};
        }
        range=std::hypot(x-r.x,y-r.y);
        const double stop=task==Task::Pickup?8.:2.8;
        if(range<nearest-.22){ nearest=range; stalled=0; }
        else stalled+=dt;
        const double velocity=std::hypot(r.speed,r.lateral);
        const bool reached=range<=stop;
        blocked=blocked || stalled>9. || elapsed>deadline || r.shock>.16;
        if(blocked || reached || tooClose){
            if(r.CanExit())task=Task::Idle;
            return {0.,0.,true};
        }
        // Steer on the same rack and brake through the same contact patch
        // as a driver. Reverse out of parking when the goal is behind.
        double heading=std::atan2(y-r.y,x-r.x)-r.yaw;
        const double along=std::cos(heading);
        if(reverse && along>.15)reverse=false;
        if(reverse)heading+=3.141592653589793;
        const double angle=std::atan2(std::sin(heading),std::cos(heading));
        const double sign=reverse?-1.:1.;
        const double steer=sign*std::max(-1.,std::min(1.,1.85*angle));
        const double turnSpeed=std::max(1.35,speed/(1.+4.*std::abs(angle)));
        double remaining=range-stop+.45;
        if(Uncrewed())remaining=std::min(remaining,observerDistance-6.);
        const double demand=std::min(std::min(turnSpeed,reverse?3.:speed),std::sqrt(1.55*std::max(0.,remaining)));
        const bool brake=velocity>demand+.16 || sign*r.speed<-.15;
        return {brake?0.:sign*std::max(0.,std::min(1.,1.16*(demand-sign*r.speed)+.12)),steer,brake};
    }
};

// Each rover owns its command until completion, replacement or manual takeover.
struct Fleet {
    std::map<size_t,Guidance> orders;
    bool Active() const {return !orders.empty();}
    const Guidance* Find(size_t i) const {
        const auto it=orders.find(i);
        return it==orders.end()?nullptr:&it->second;
    }
    const Guidance* Pickup() const {
        for(const auto& item:orders)if(item.second.task==Guidance::Task::Pickup)return &item.second;
        return nullptr;
    }
    bool Uncrewed() const {
        for(const auto& item:orders)if(item.second.Uncrewed())return true;
        return false;
    }
    bool Uncrewed(size_t i) const {
        const auto* pilot=Find(i);
        return pilot && pilot->Uncrewed();
    }
};
}
