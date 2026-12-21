// Autonomous ferry flight. Positions are ship origins in world metres. The two
// end poses are stored relative to moving centres, in the engine's world axes.
#pragma once
#include "Mission.h"
#include "CelestialManifest.h"

namespace V9Recall {
enum class Stage { Lift, Transit, Approach, Hover, Final, Parked };
struct Pose {
    Vec3d position={},forward={0,0,1},up={0,1,0};
};

namespace Detail {
inline bool Valid(Vec3d v){return std::isfinite(Dot(v,v));}
inline bool Valid(const Pose& p){
    return Valid(p.position) && Valid(p.forward) && Valid(p.up) && Length(Cross(p.forward,p.up))>.01;
}
inline double Unit(double x){return Mission::Clamp(x,0.,1.);}
inline double Ease(double x){x=Unit(x);return x*x*x*(10+x*(6*x-15));}
inline double Angle(Vec3d a,Vec3d b){return std::atan2(Length(Cross(a,b)),Dot(a,b));}

// Great-circle path, including an exact antipode, with the original heading
// selecting the meridian if there is no unique shortest route.
inline Vec3d Arc(Vec3d a,Vec3d b,Vec3d fallback,double u){
    if(u<=0.)return a;
    if(u>=1.)return b;
    const auto tangent=Mission::Detail::Level(b,a,fallback);
    const double theta=u*Angle(a,b);
    return a*std::cos(theta)+tangent*std::sin(theta);
}

// First carry the heading with the local vertical. Then turn about that
// vertical. A 180 degree turn never passes through a zero length vector.
inline void Face(Pose& p,Vec3d up,Vec3d forward,double dt){
    const auto normal=Cross(p.up,up);
    const Vec3d axis=Length(normal)>1e-10?Normalize(normal):p.forward;
    const double tilt=std::min(Angle(p.up,up),dt*1.6);
    p.up=Normalize(Rotate(p.up,axis,tilt));
    p.forward=Rotate(p.forward,axis,tilt);
    const auto aim=Mission::Detail::Level(forward,p.up,p.forward);
    const double yaw=std::atan2(Dot(Cross(p.forward,aim),p.up),Dot(p.forward,aim));
    p.forward=Rotate(p.forward,p.up,Mission::Clamp(yaw,-1.45*dt,1.45*dt));
    FlightFrame::Orthonormalize(p.forward,p.up);
}

inline int Frame(const Mission::World& world,Vec3d p){
    int current=-1;
    double reach=Celestial::MoonFrameOuterRadii;
    for(unsigned i=1;i<world.count;++i){
        const auto& s=world.bodies[i];
        const double r=Length(p-s.centre)/s.radius;
        if(r<reach){current=int(i)-1;reach=r;}
    }
    return current;
}

// A bridge between the facing sides of two shells. Deflect the entire
// parabola to one side of any intervening body. The minimum weight over
// each body's projected diameter certifies both limbs, not just the centre.
inline Vec3d Bypass(const Mission::World& world,int from,int to,Vec3d a,Vec3d b,Vec3d fallback){
    const auto line=b-a;
    const double length=Length(line);
    if(length<1.)return {};
    const auto axis=Normalize(line);
    const auto side=Mission::Detail::Level(fallback,axis,{0,1,0});
    double bend=0.;
    for(unsigned pass=0;pass<world.count;++pass){
        const double before=bend;
        for(unsigned i=0;i<world.count;++i){
            if(int(i)==from+1 || int(i)==to+1)continue;
            const auto& sphere=world.bodies[i];
            bool between;
            const double gap=Mission::Detail::Passage(a,b,sphere.centre,between);
            // Reserve motion of the intervening moons during the transfer.
            const double radius=sphere.radius+std::max(sphere.shell,300000.);
            if(!between || gap>=radius+bend)continue;
            const auto centre=sphere.centre-a;
            const double t=Dot(centre,axis)/length;
            const double edge=std::min(t,1.-t)-radius/length;
            const double weight=4.*edge*(1.-edge);
            if(weight>0.)bend=std::max(bend,(radius+Dot(side,centre))/weight);
        }
        if(bend==before)break;
    }
    return side*bend;
}
}

struct Flight {
    Pose pose;
    Vec3d velocity={}; // derivative in the moving frame, excluding orbital carriage
    int body=-1;
    Stage stage=Stage::Parked;
    double distance=0.;

    bool Begin(const Mission::World& world,int source,Pose start,int target,Pose finish,Vec3d motion={}){
        using namespace Detail;
        if(!Valid(start) || !Valid(finish) || !Valid(motion) || source< -1 || target< -1 ||
           source+1>=int(world.count) || target+1>=int(world.count))return false;
        const auto& a=world.bodies[source+1];
        const auto& b=world.bodies[target+1];
        const auto origin=start.position-a.centre,goal=finish.position-b.centre;
        if(!(a.radius>0. && b.radius>0. && Length(origin)>.5*a.radius && Length(goal)>.5*b.radius))return false;
        *this=Flight{};
        FlightFrame::Orthonormalize(start.forward,start.up);
        FlightFrame::Orthonormalize(finish.forward,finish.up);
        pose=start; body=from=source; to=target;
        departure=start; departure.position=origin;
        arrival=finish; arrival.position=goal;
        velocity=initial=motion;
        stage=Stage::Lift;
        distance=Length(finish.position-start.position);
        north=Normalize(origin);
        vertical=Normalize(goal);
        // A ship already in deep space can intercept the destination
        // directly, without first orbiting all the way around its primary.
        const bool coast=Length(origin)>a.radius+std::max(.4*a.radius,3.*a.shell);
        bridge=from!=to || coast;
        const double arc=Angle(north,vertical)*b.radius;
        const double range=bridge?distance:std::max(arc,distance);
        const double scale=Unit(std::log1p(range/60.)/9.);
        lift=2.2+3.4*scale;
        approach=4.2+6.6*scale;
        // Approach from the side the ship is actually coming from. The
        // final yaw places the stairs towards the walker at the fitted site.
        const auto offset=start.position-finish.position;
        const auto inbound=Mission::Detail::Level(offset,vertical,finish.forward*(-1.));
        const double lead=bridge?190.:std::min(190.,.38*arc);
        const auto staging=goal+inbound*lead;
        gate=Normalize(staging);
        finalApproach=staging-goal;
        const double high=std::max(Length(origin),Length(goal));
        const double loft=18.+std::min(.34*range,std::max(a.shell,36000.));
        launchRadius=bridge?std::max(Length(origin),a.radius+std::max(a.shell,45000.)):high+loft;
        gateRadius=bridge?b.radius+std::max(b.shell,45000.):std::min(high,Length(goal)+36000.)+loft;
        if(bridge){
            const auto direction=Normalize(b.centre-(coast?start.position:a.centre));
            exitAxis=coast?north:direction;
            entryAxis=direction*(-1.);
            exitTime=1.6*Angle(north,exitAxis);
            entryTime=1.6*Angle(entryAxis,gate);
            const auto p=a.centre+exitAxis*launchRadius,q=b.centre+entryAxis*gateRadius;
            bend=Bypass(world,coast?-2:from,to,p,q,departure.forward);
            // Off-screen travel is compressed. Do not accelerate the
            // player's clock, the orbit or the visible landing sequence.
            cruise=14.+19.*Unit(Length(q-p)/360e6);
        }else cruise=1.4+1.02*std::log1p(range/50.);
        return true;
    }

    double Remaining() const {
        if(stage==Stage::Parked)return 0.;
        return std::max(0.,GateTime()+approach-clock)+finalTime*(1.-descent);
    }

    // clear is the current destination occupancy. The caller owns gear,
    // doors and the environment. A zero step only carries the current pose.
    bool Advance(double seconds,const Mission::World& world,bool clear){
        if(!started())return false;
        const double dt=std::max(0.,seconds);
        const double atHover=GateTime()+approach;
        double rest=dt;
        if(clock<atHover){
            const double step=std::min(atHover-clock,dt);
            clock+=step;rest-=step;
        }
        if(clock>=atHover && stage!=Stage::Parked){
            // Brake before reversing even if a pedestrian walks under
            // the ramp halfway down. Stop short of the contact plane.
            const double wanted=clear?1.:-1.;
            if(descent==0.)rate=wanted;
            const double acceleration=std::max(3.,rate*rate/std::max(.001,(1.-descent)*finalTime));
            const double rateChange=Mission::Clamp(wanted-rate,-rest*acceleration,rest*acceleration);
            const double changeTime=std::abs(rateChange)/acceleration;
            rate+=rateChange;
            descent=Detail::Unit(descent+(rest*rate-.5*rateChange*changeTime)/finalTime);
            stage=!clear?Stage::Hover:descent>=1.?Stage::Parked:Stage::Final;
        }
        const auto& destination=world.bodies[to+1];
        const auto finish=destination.centre+arrival.position;
        if(clock>=atHover){
            const double h=hover*(1.-Detail::Ease(descent));
            pose.position=finish+vertical*h;
            const double u=descent*(1.-descent);
            velocity=vertical*(-rate*30.*u*u*hover/finalTime);
            Detail::Face(pose,arrival.up,arrival.forward,dt);
            if(stage==Stage::Parked){pose=arrival;pose.position=finish;velocity={};}
        }else{
            stage=clock<lift?Stage::Lift:clock<GateTime()?Stage::Transit:Stage::Approach;
            pose.position=At(world,clock);
            const double a=std::max(0.,clock-.001),b=std::min(atHover,clock+.001);
            velocity=clock==0.?initial:(At(world,b)-At(world,a))*(1./(b-a));
            Attitude(world,dt);
        }
        body=Detail::Frame(world,pose.position);
        distance=Length(pose.position-finish);
        return stage==Stage::Parked;
    }

private:
    static constexpr double hover=13.,finalTime=5.;
    bool bridge=false;
    double rate=1.;
    int from=-2,to=-2;
    Pose departure,arrival;
    Vec3d north={},vertical={},gate={},exitAxis={},entryAxis={},bend={},finalApproach={},initial={};
    double clock=0.,descent=0.,lift=0.,cruise=0.,approach=0.,exitTime=0.,entryTime=0.;
    double launchRadius=0.,gateRadius=0.;
    bool started() const{return from>=-1;}
    double GateTime() const{return lift+exitTime+cruise+entryTime;}

    Vec3d At(const Mission::World& world,double t) const {
        using namespace Detail;
        const auto& a=world.bodies[from+1];
        const auto& b=world.bodies[to+1];
        if(t<=0.)return a.centre+departure.position;
        if(t<lift){
            // Preserve incoming momentum at the instant of takeover. A
            // braking burn limits the displacement before the shell climb.
            const double x=t/lift,brake=(1.-x)*(1.-x)*(1.-x);
            const double speed=Length(initial);
            const double reserve=std::max(0.,Length(departure.position)-a.radius);
            const double drift=t*brake/(1.+speed*t/(3.+.15*reserve));
            return a.centre+departure.position+initial*drift+
                north*((launchRadius-Length(departure.position))*Ease(x));
        }
        t-=lift;
        if(t<exitTime)return a.centre+Arc(north,exitAxis,departure.forward,Ease(t/exitTime))*launchRadius;
        t-=exitTime;
        if(t<cruise){
            const double s=Ease(t/cruise);
            if(!bridge)return a.centre+Arc(north,gate,departure.forward,s)*
                (launchRadius+(gateRadius-launchRadius)*s);
            const auto p=a.centre+exitAxis*launchRadius,q=b.centre+entryAxis*gateRadius;
            return p+(q-p)*s+bend*(4.*s*(1.-s));
        }
        t-=cruise;
        if(t<entryTime)return b.centre+Arc(entryAxis,gate,arrival.forward,Ease(t/entryTime))*gateRadius;
        t-=entryTime;
        // Lose the orbital altitude early. Leave a low, visible deceleration
        // in front of the observer before yawing over the parking point.
        const double u=Unit(t/approach);
        const auto rise=gate*gateRadius-arrival.position-finalApproach-vertical*hover;
        const double power=std::max(3.,1.55*std::log1p(Length(rise)/15.));
        const double high=std::pow(1.-u,power)*(1.+power*u);
        const double low=(1.-u)*(1.-u)*(1.+2.*u);
        return b.centre+arrival.position+vertical*hover+rise*high+finalApproach*low;
    }

    void Attitude(const Mission::World& world,double dt){
        if(dt<=0.)return;
        if(stage==Stage::Approach && clock>GateTime()+approach*.55){
            Detail::Face(pose,arrival.up,arrival.forward,dt);
            return;
        }
        const auto& s=world.bodies[(clock<lift+exitTime?from:to)+1];
        const auto radial=Normalize(pose.position-s.centre);
        const auto delta=At(world,std::min(clock+.22,GateTime()+approach))-pose.position;
        if(bridge && clock>=lift+exitTime && clock<lift+exitTime+cruise && Length(delta)>1.){
            const auto aim=Normalize(delta);
            Detail::Face(pose,Mission::Detail::Level(pose.up,aim,radial),aim,dt);
            return;
        }
        const auto travel=stage==Stage::Lift?At(world,lift+.22)-pose.position:delta;
        const auto heading=Mission::Detail::Level(travel,radial,pose.forward);
        const double pitch=stage==Stage::Approach?.13:stage==Stage::Lift?0.:-.08;
        Vec3d ahead,up;
        FlightFrame::FromHeading(radial,heading,-pitch,ahead,up);
        Detail::Face(pose,up,ahead,dt);
    }
};
}
