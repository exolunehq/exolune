// Reversible access to the port seat. Every target is expressed in the
// parked chassis (+X forward, +Y port, +Z up), never in a stored world pose.
#pragma once
#include "FlightFrame.h"
#include "RoverMeshLayout.h"
#include <algorithm>
#include <cmath>

namespace RoverBoarding {
constexpr double Duration=5.8;
constexpr double SideLook=1.5707963267948966;
inline double Ease(double t,double a,double b){
    t=std::max(0.,std::min(1.,(t-a)/(b-a)));
    return t*t*(3.-2.*t);
}
inline Vec3d Mix(Vec3d a,Vec3d b,double t){ return a+(b-a)*t; }
inline double Door(double t){
    return Ease(t,.018,.219)*(1.-Ease(t,.786,.982));
}
// Unseal first. The lower lip must clear the wheel arch before sliding.
inline double StepsOffset(double travel){
    return RoverMesh::StepOut*Ease(travel,.04,.62);
}
// Two folding links tuck the treads into a stack below the sill.
// The outer link swings free before the upper link lowers. Both
// footplates stay level, also when the pilot reverses the sequence.
struct StairPose {
    Vec3d top,middle,bottom;
    double upperAngle,lowerAngle;
};
inline Vec3d Pivot(unsigned k){
    return {RoverMesh::EntryX,RoverMesh::StepY[k]-RoverMesh::StepOut,RoverMesh::StepTop[k]-.063};
}
inline Vec3d RotateLink(Vec3d v,double angle){
    const double c=std::cos(angle),s=std::sin(angle);
    return {v.x,c*v.y-s*v.z,s*v.y+c*v.z};
}
inline StairPose Ladder(double travel){
    StairPose p;
    p.top=Pivot(2)+Vec3d{0,StepsOffset(travel),0};
    p.upperAngle=.485*(1.-Ease(travel,.57,.98));
    p.lowerAngle=-1.945*(1.-Ease(travel,.21,.78));
    p.middle=p.top+RotateLink(Pivot(1)-Pivot(2),p.upperAngle);
    p.bottom=p.middle+RotateLink(Pivot(0)-Pivot(1),p.lowerAngle);
    return p;
}
inline Vec3d DoorOffset(double travel){
    return {-RoverMesh::DoorSlide*Ease(travel,.45,1.),
             RoverMesh::DoorOut*Ease(travel,0.,.20),
             RoverMesh::DoorLift*Ease(travel,.085,.45)};
}
struct Pose {
    bool active=false;
    Vec3d hip{},eye{},sole[2]{};
    double t=0,heading=0,yaw=0,pitch=0,seat=0,lean=0;
    double guide=0,pedal[2]{},reach[2]{},grasp[2]{},rail=0;
};
struct Stop {
    Vec3d foot{1.13,2.4,0},eye{1.13,2.4,1.68};
    double yaw=SideLook, pitch=-.235;
    double landing=0; // measured under the bottom step, relative to the chassis
};
struct Knot { double time; Vec3d p; };
// Cubic through the weight shifts. The end tangents vanish where the
// walker takes over and where the pelvis comes to rest on the cushion.
template<size_t N> inline Vec3d Path(double time,const Knot (&k)[N]){
    if(time<=k[0].time)return k[0].p;
    if(time>=k[N-1].time)return k[N-1].p;
    size_t i=0;
    while(time>k[i+1].time)++i;
    const auto tangent=[&](size_t j){
        if(!j || j+1==N)return Vec3d{};
        return (k[j+1].p-k[j-1].p)*(1./(k[j+1].time-k[j-1].time));
    };
    const double h=k[i+1].time-k[i].time,r=(time-k[i].time)/h;
    return Mix(k[i].p,k[i+1].p,r*r*(3.-2.*r))+
           (tangent(i)*(1.-r)-tangent(i+1)*r)*(h*r*(1.-r));
}
inline Vec3d Step(Vec3d from,Vec3d to,double t,double begin,double end,double clearance){
    const double k=Ease(t,begin,end);
    // Raise the boot before advancing the toe over a riser. Reverse the
    // same trajectory on descent so the heel clears the edge first.
    const double height=std::max(from.z,to.z)+clearance;
    Vec3d p=Mix(from,to,Ease(k,.14,.94));
    p.z=from.z+(height-from.z)*Ease(k,0.,.53)+(to.z-height)*Ease(k,.53,1.);
    return p;
}
inline Pose Sample(double t,const Stop& origin,double yaw,double pitch){
    using namespace RoverMesh;
    const Vec3d seated{SeatBase[0],SeatBase[1],DriverSeat[2]+.105};
    const double ground=origin.landing;
    const Vec3d inward{std::cos(origin.yaw),-std::sin(origin.yaw),0};
    const Vec3d start=origin.foot-inward*.135+Vec3d{0,0,.979};
    // Left boot leads, right boot bears the load while the left clears
    // the sill. Lower the head before crossing the seal, then pivot in.
    const Knot hips[]={
        {0.,start},{.19,{1.14,2.315,.958+ground}},
        {.28,{1.068,2.169,.918+ground}},
        {.337,{1.164,1.972,1.034+ground*.55}},
        {.409,{1.247,1.732,1.228+ground*.16}},
        {.465,{1.141,1.589,1.336}},
        {.538,{1.110,1.397,1.531}},
        {.596,{1.292,1.182,1.656}},
        {.658,{1.533,.916,1.694}},
        {.711,{1.581,.645,1.543}},
        {.757,seated}
    };
    Pose p;
    p.active=true; p.t=t; p.hip=Path(t,hips);
    p.guide=Ease(t,.105,.23);
    p.seat=.37*Ease(t,.44,.60)+.63*Ease(t,.60,.766);
    p.lean=Ease(t,.236,.51)*(1.-Ease(t,.65,.82));
    p.heading=SideLook+(origin.yaw-SideLook)*(1.-Ease(t,0.,.186))-SideLook*Ease(t,.468,.74);
    const double face=SideLook*(1.-Ease(t,.397,.74));
    const double aim=Ease(t,.75,.98);
    const double glance=Ease(t,.32,.459)*(1.-Ease(t,.46,.599));
    p.yaw=face+(origin.yaw-SideLook)*(1.-Ease(t,0.,.20))+yaw*aim+.32*glance;
    p.pitch=origin.pitch+(-.89-origin.pitch)*Ease(t,0.,.303)+.48*Ease(t,.34,.526)
                        -.32*Ease(t,.542,.686)+(pitch+.73)*Ease(t,.71,.972);
    const auto ahead=Vec3d{std::cos(p.heading),-std::sin(p.heading),0};
    const auto head=p.hip+ahead*(.145+.107*p.lean)+Vec3d{0,0,.701-.123*p.lean};
    p.eye=Mix(Mix(origin.eye,head,Ease(t,0.,.18)),{PilotEye[0],PilotEye[1],PilotEye[2]},Ease(t,.68,.827));
    const Vec3d tread0{1.287,StepY[0],StepTop[0]},tread1{1.036,StepY[1],StepTop[1]};
    const Vec3d sill{1.30,StepY[2],StepTop[2]};
    const Vec3d left{1.29,2.163,ground},right{1.035,2.155,ground};
    p.sole[0]=t<.32?Step(left,tread0,t,.216,.32,.068):Step(tread0,sill,t,.443,.57,.066);
    p.sole[1]=t<.44?Step(right,tread1,t,.313,.44,.072):
        Step(tread1,{1.341,.918,FloorHeight},t,.556,.66,.095);
    for(int i=0;i<2;++i){
        // Lead into the footwell with the inside boot. The outside boot
        // stays planted until the seat carries the driver's weight.
        p.pedal[i]=i?Ease(t,.633,.776):Ease(t,.732,.85);
        p.reach[i]=i?Ease(t,.687,.848):Ease(t,.745,.898);
        p.grasp[i]=i?Ease(t,.833,.90):Ease(t,.88,.954);
    }
    p.rail=Ease(t,.29,.465)*(1.-Ease(t,.525,.615));
    return p;
}
}
