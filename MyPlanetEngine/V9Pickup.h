// A field pickup uses the flight gear plane and the walker's actual entrance.
#ifndef V9_PICKUP_H
#define V9_PICKUP_H
#define V9_PICKUP_SIDE 89
#define V9_PICKUP_CELL 0.5
#ifdef __cplusplus
#include "TransportLanding.h"
#include "V9Cabin.h"
#include <vector>

namespace V9Pickup {
constexpr int Side=V9_PICKUP_SIDE, Count=Side*Side;
constexpr double Cell=V9_PICKUP_CELL;
constexpr double AutoPad=90., Footprint=8.;
struct Sample { float ground,water; };
struct Obstacle { Vec3d point; double radius; };
struct Survey {
    Vec3d centre={},east={},north={};
    std::vector<Sample> samples;
    bool Read(Vec3d point,double& elevation) const {
        if(samples.size()!=Count || Length(point-centre)>Side*Cell)return false;
        const Vec3d d=point-centre;
        const double x=Dot(d,east)/Cell+Side/2,y=Dot(d,north)/Cell+Side/2;
        if(!(x>=0. && x<Side-1 && y>=0. && y<Side-1))return false;
        const int i=int(y)*Side+int(x);
        const auto *s=&samples[i];
        for(int j:{0,1,Side,Side+1})
            if(!(s[j].ground>s[j].water+.04f) || !std::isfinite(s[j].ground))return false;
        const double a=x-int(x),b=y-int(y);
        elevation=(1-b)*((1-a)*s[0].ground+a*s[1].ground)+b*((1-a)*s[Side].ground+a*s[Side+1].ground);
        return true;
    }
};

struct Pose { Vec3d deck={},forward={},up={}; };

// Project all three feet again after tilting the rig. The centre of the
// contact triangle is offset both horizontally and vertically from the hull.
template<class Probe>
bool Fit(Pose& p,Vec3d vertical,Probe& probe) {
    const Vec3d heading=p.forward;
    for(int pass=0;pass<3;++pass){
        const auto origin=p.deck+p.up*TransportEquipment::PadDepth;
        Vec3d feet[3];
        for(int i=0;i<3;++i){
            feet[i]=TransportLanding::Foot(i,origin,p.forward,p.up);
            if(!probe(feet[i]))return false;
        }
        const auto site=TransportLanding::Fit(feet,true,vertical);
        if(!TransportLanding::Supported(site,origin,vertical))return false;
        p.up=site.normal;
        p.deck=p.deck+vertical*(Dot(site.point-p.deck,p.up)/Dot(vertical,p.up));
        p.forward=Normalize(heading-p.up*Dot(heading,p.up));
    }
    return true;
}

template<class Probe>
bool Accessible(Pose p,Vec3d walker,Vec3d vertical,double belly,Probe& probe) {
    const auto right=Cross(p.forward,p.up);
    const auto origin=p.deck+p.up*TransportEquipment::PadDepth;
    for(int i=0;i<3;++i){
        const auto foot=TransportLanding::Foot(i,origin,p.forward,p.up);
        for(int j=0;j<5;++j){
            auto q=foot+right*(.26*((j==1)-(j==2)))+p.forward*(.26*((j==3)-(j==4)));
            if(!probe(q) || std::abs(Dot(q-foot,p.up))>(j?.12:.04))return false;
        }
    }
    // Complete rectangle of the folded hull and ramp. Reject spikes above
    // the belly, and smaller steps near the bottom of the staircase.
    for(int y=-12;y<=13;++y)for(int x=-7;x<=7;++x){
        auto q=p.deck+right*(x*.5)+p.forward*(y*.5);
        if(!probe(q))return false;
        const double penetration=Dot(q-p.deck,p.up);
        if(penetration>belly || (std::abs(x)<=1 && penetration>std::max(0.,y*.5+V9Cabin::StairEnd)*.7+.17))return false;
    }
    const auto ramp=p.deck-p.forward*V9Cabin::StairEnd;
    const int steps=int(std::ceil(Length(walker-ramp)/.4));
    for(int width=-1;width<=1;++width){
        Vec3d last=ramp;
        for(int j=0;j<=steps;++j){
            auto q=ramp+(walker-ramp)*(double(j)/steps)+right*(width*.35);
            if(!probe(q))return false;
            if(!j && std::abs(Dot(q-ramp,p.up))>.10)return false;
            if(j && std::abs(Dot(q-last,vertical))>.25)return false;
            last=q;
        }
        if(std::abs(Dot(last-walker,vertical))>.28)return false;
    }
    return true;
}

// The stairs face the pedestrian. Try both sides of their sightline first.
// No camera, craft or mission state is touched before a complete match.
template<class Probe,class Occupied>
bool Find(Pose& result,Vec3d walker,Vec3d vertical,Vec3d ahead,double belly,Probe probe,Occupied occupied) {
    if(!(belly>0.))return false;
    for(double distance:{9.5,12.5})for(int i=0;i<24;++i){
        const int sector=(i%2?(i+1)/2:-i/2);
        const auto direction=Rotate(ahead,vertical,sector*15*TransportLanding::Degree);
        Pose p={walker+direction*distance,direction,vertical};
        if(!probe(p.deck) || occupied(p.deck,Footprint))continue;
        if(!Fit(p,vertical,probe))continue;
        const auto entry=p.deck-p.forward*V9Cabin::StairEnd;
        if(occupied((walker+entry)*.5,.7+.5*Length(walker-entry)))continue;
        if(!Accessible(p,walker,vertical,belly,probe))continue;
        result=p;
        return true;
    }
    return false;
}
}
#endif
#endif
