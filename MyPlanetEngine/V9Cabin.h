// V9 pedestrian clearances in metres, in the VSX frame (+X left, +Y aft, +Z up).
#pragma once
#include <algorithm>
#include <cmath>

namespace V9Cabin {
constexpr double Ground=-2.6388, Deck=-1.240;
constexpr double SeatX=.660, SeatY[]={-3.15,-2.38,-1.61,-.90};
constexpr double PilotStandY=-3.575, PilotBack=-3.8922;
constexpr double DoorY=-.280, DoorTravel=.412, DoorHalf=.400;
constexpr double StairEnd=5.730, StairGoing=.2375, StairRise=.1862;
constexpr int Risers=8;
constexpr double Landing=Ground+Risers*StairRise, LandingY=StairEnd-(Risers-1)*StairGoing;
constexpr double HingeY=3.539, Radius=.250;

struct Normal { double x=0.,y=0.; };
struct Column {
    bool blocked=false, support=false, inside=false;
    double floor=Ground, ceiling=1.e20, penetration=0.;
    Normal normal{}; // Unit vector towards the obstacle, like a positive terrain gradient.
};

namespace Detail {
constexpr double TreadHalf=.350, KickHalf=.458, Head=.110;

inline double Clamp(double x,double low,double high) {
    return std::max(low,std::min(high,x));
}

// The measured clear roof over the walking strip, including the edge of
// the canopy frame. The bulkhead lintel is handled separately.
inline double Roof(double y) {
    struct Station { double y,z; };
    constexpr Station roof[]={{-3.90,.602},{-3.58,.602},{-3.20,.720},{-2.75,.788},
        {-1.60,.850},{-.53,.840},{.35,.810},{1.30,.790},{2.40,.752},{3.38,.708},
        {4.07,.660},{4.50,.630},{5.50,.540},{5.90,.455}};
    Station prev=roof[0];
    for(unsigned i=1;i<sizeof(roof)/sizeof(*roof);++i){
        const auto next=roof[i];
        if(y<=next.y)return prev.z+(next.z-prev.z)*(y-prev.y)/(next.y-prev.y);
        prev=next;
    }
    return prev.z;
}

inline double Floor(double y) {
    if(y>LandingY){
        const int level=1+int((StairEnd-y)/StairGoing);
        return Ground+level*StairRise;
    }
    // Both lips of the 49 mm hinge gap support a boot. Continue the
    // landing over the joint and use the cooker's smooth deck rise.
    const double t=Clamp((y-2.45)/(3.36-2.45),0.,1.);
    return Deck+(Landing-Deck)*t*t*(3.-2.*t);
}

// Hull sections at standing height above the pads. The low outline
// includes the lowered gear. The higher, wider shell limits jumps.
struct Section { double y,low,span; };
constexpr Section hull[]={{-6.471,0.,0.},{-6.39,.22,.22},{-6.18,.37,.37},{-5.50,.68,.68},
    {-4.25,1.17,1.17},{-3.50,1.48,1.48},{-2.,1.54,1.54},{-1.,1.60,1.62},
    {-.50,1.64,1.71},{.0,1.75,1.89},{.55,1.97,2.10},{1.,2.09,2.22},
    {1.75,2.22,2.36},{2.25,2.23,2.39},{2.60,2.08,2.38},{2.85,1.94,2.33},
    {3.25,1.66,2.24},{3.60,1.27,2.18},{4.,.80,2.12},{4.5,.62,2.05},
    {5.25,.50,1.92},{StairEnd,.45,1.81},{StairEnd,0.,1.81}};

inline void Exterior(Column& c,double side,double u,double y) {
    double best=1.e20;
    bool solid=false;
    auto a=hull[0];
    for(unsigned i=1;i<sizeof(hull)/sizeof(*hull);++i){
        const auto b=hull[i];
        const double dx=b.low-a.low,dy=b.y-a.y;
        if(y>=a.y && y<=b.y && dy>0.){
            const double t=(y-a.y)/dy;
            const double width=a.low+t*dx;
            solid=u<width;
            if(u<=a.span+t*(b.span-a.span)+Radius)
                c.ceiling=-.85-Head+.34*std::max(0.,u-width-Radius);
        }
        // Distance to the nearest point of the silhouette, including
        // rounded capsule contacts at the nose and the outboard corners.
        const double f=Clamp(((u-a.low)*dx+(y-a.y)*dy)/(dx*dx+dy*dy),0.,1.);
        const double ex=a.low+f*dx-u,ey=a.y+f*dy-y,d2=ex*ex+ey*ey;
        if(d2<best){
            best=d2;
            c.normal={side*ex,ey};
        }
        a=b;
    }
    c.blocked=solid || best<Radius*Radius;
    if(c.blocked)c.penetration=Radius+(solid?1.:-1.)*std::sqrt(best);
    if(!c.blocked)c.normal={};
    else if(best<1.e-14)c.normal={-side,0.};
    else {
        const double scale=(solid?-1.:1.)/std::sqrt(best);
        c.normal.x*=scale; c.normal.y*=scale;
    }
}
}

// groundZ is the existing terrain or apron in the ship's local frame.
// The origin of the capsule stays in a connected lane. The two sides of
// the hull never share a walkable column except through the aft opening.
inline Column Sample(double x,double y,double groundZ,bool stairsOpen,double doorOpen) {
    using namespace Detail;
    Column c;
    c.floor=groundZ;
    const double u=std::abs(x),side=x<0.?-1.:1.;
    if(u>2.65 || y<-6.75 || y>7.065)return c;
    if(y>StairEnd && u<2.1){
        // The underside of the aft return is 30 cm behind the lowest
        // nosing. Leave the first upward step clear of the return.
        c.ceiling=(y<5.78 && u<TreadHalf ? .455 : -.750+.50*std::max(0.,y-6.08))-Head;
    }
    if(u>KickHalf || y<PilotBack || y>(stairsOpen?StairEnd+Radius:HingeY)){
        Exterior(c,side,u,y);
        return c;
    }
    c.support=y<=StairEnd;
    c.inside=y<=HingeY;
    if(c.support){
        c.floor=Floor(y);
        c.ceiling=Roof(y)-Head;
    }
    if(y<PilotBack+Radius){
        c.blocked=true;
        c.normal={0.,-1.};
        c.penetration=PilotBack+Radius-y;
        return c;
    }
    // Mirror each solid from its inner edge. The capsule rounds the ends
    // of seat shells, jambs and stringers, so a diagonal step can slide.
    auto edge=[&](double half,double front,double rear){
        const double dx=std::max(0.,half-u),dy=Clamp(y,front,rear)-y;
        const double d2=dx*dx+dy*dy;
        if(d2>=Radius*Radius-1.e-12 || c.blocked)return;
        c.blocked=true;
        const double d=std::sqrt(d2);
        c.penetration=Radius-d;
        c.normal=d<1.e-7 ? Normal{side,0.} : Normal{side*dx/d,dy/d};
    };
    for(double row:SeatY)edge(SeatX-.311,row-.260,row+.357);
    if(std::abs(y-DoorY)<Radius+.020){
        const double gap=Clamp(doorOpen*DoorTravel,0.,DoorHalf);
        edge(gap,DoorY-.020,DoorY+.020);
        c.ceiling=std::min(c.ceiling,.590-Head);
    }
    edge(KickHalf,DoorY,HingeY);
    if(stairsOpen)edge(TreadHalf,HingeY,StairEnd);
    else if(y>HingeY-Radius){
        c.blocked=true;
        c.normal={0.,1.};
        c.penetration=y-HingeY+Radius;
    }
    return c;
}
}
