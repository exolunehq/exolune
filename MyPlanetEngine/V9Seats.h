// Passenger seats in the V9's VSX frame (+X left, +Y aft, +Z up).
#pragma once
#include "V9Cabin.h"
#include "SeatMotion.h"
#include "PlayerBody.h"

namespace V9Seats {
// Row order runs from the cockpit to the door. Even indices are on the left.
constexpr int Count=2*int(sizeof(V9Cabin::SeatY)/sizeof(V9Cabin::SeatY[0]));
constexpr unsigned All=(1u<<Count)-1;

struct Seat {
    Vec3d base,eye,corner,approach;
    double cushion;
};

inline Seat Get(int id) {
    using namespace V9Cabin;
    const int row=id/2;
    const double x=id%2?-SeatX:SeatX, y=SeatY[row];
    // The cushion is tilted. The packed central pad lies 42-43 cm above
    // the deck under the pelvis. Use the extra depth of the pad when the
    // pitch between chairs is short, leaving the knees behind the next shell.
    const double pitch=row?y-SeatY[row-1]:.77;
    const double inset=.064+std::max(0.,.77-pitch);
    const Vec3d base{x,y+inset,Deck};
    // Measured eye at nose depth for crew_lead's seated idle clip.
    const Vec3d eye=base+Vec3d{0,-.178,1.222};
    // Align in the aisle, then sidestep ahead of the arm ends (y - .229).
    // Only the animation enters the row. The recoverable capsule stays put.
    return {base,eye,{0,y-.31,Deck},{x,y-.31,Deck},.426};
}

// The scripted actors' last waypoints use the deck, not the top of the
// cushion. Match the physical chair, independent of manifest ordering.
inline unsigned MaskAt(Vec3d point) {
    for(int id=0;id<Count;++id){
        const auto d=point-Get(id).base;
        if(std::abs(d.x)<.245 && std::abs(d.y)<.22 && std::abs(d.z)<.10)return 1u<<id;
    }
    return 0;
}

inline int Find(Vec3d foot,Vec3d look,unsigned occupied=0) {
    const double horizon=std::hypot(look.x,look.y);
    // Require a recoverable point on the aisle and a glance across it.
    // Looking along it leaves the pilot station and the door available.
    if(!(std::abs(foot.z-V9Cabin::Deck)<.08 && std::abs(foot.x)<.13 &&
         horizon>.05 && std::abs(look.x)>.59*horizon && look.z<.55))return -1;
    // Keep the entire exit clear even if the door closes during the sit.
    const auto aisle=V9Cabin::Sample(foot.x,foot.y,V9Cabin::Ground,false,0.);
    if(!aisle.inside || aisle.blocked || !aisle.support)return -1;
    int best=-1;
    double score=1.e9;
    for(int id=0;id<Count;++id){
        const double dx=Get(id).base.x-foot.x, dy=V9Cabin::SeatY[id/2]-foot.y;
        const double dist=std::hypot(dx,dy);
        const double facing=(dx*look.x+dy*look.y)/(dist*horizon);
        const double cost=dist+2.*(1.-facing);
        if(dist>1.02 || std::abs(dy)>.66 || facing<.75 || cost>=score)continue;
        best=id;score=cost;
    }
    // Never redirect E to an adjacent row when the targeted place is taken.
    return best>=0 && !(occupied&(1u<<best))?best:-1;
}

// Same world-space entry and exit clock as furniture. Reduce the transient
// forward lean in the narrow footwell before the hips land on the cushion.
// Keep the full seated glance and the unmodified standing eye in the aisle.
inline Vec3d Eye(SeatMotion::Pose p,Vec3d up,Vec3d forward,Vec3d seatedEye,
                 double height,Vec3d look,bool body) {
    const double side=std::abs(Dot(p.feet-seatedEye,Cross(up,forward)));
    const double aisle=SeatMotion::Ease((side-.10)/.36);
    p.lean*=.16;
    Vec3d eye=SeatMotion::Eye(p,up,forward,seatedEye,height);
    if(body)eye=eye+PlayerBodyFrame::Lean(look,up,forward,p.load)*
                     (1.-.86*(1.-aisle)*(1.-p.load));
    return eye;
}

inline void Body(PlayerBodyFrame& f,const SeatMotion::Pose& p) {
    f.foot=p.feet; f.seat=p.load;
    f.gait=std::fmod(f.gait+p.travel/f.stride,2.);
    f.patch=nullptr; // Both boots rest on the same flat deck.
    // Face along the cabin before crossing the inner arm. Tuck the shins
    // under the knees and keep the waist back during the weight transfer.
    f.sideStep=true; f.bootReach=0.;
    const double lateral=Dot(p.feet-f.seatBase,Cross(f.seatForward,f.up));
    const double transfer=SeatMotion::Ease((.62-std::abs(lateral))/.19);
    // Keep both boots ahead of the pan, then clear the arm one leg at a
    // time. The short row also needs the hips back until the knees clear.
    f.stanceBack=(.111+.109*p.load)*transfer;
    const double pan=.88*SeatMotion::Ease((.63-std::abs(lateral))/.17);
    for(int i=0;i<2;++i){
        const double d=std::abs(lateral*(1.-p.load)+(i?-.143:.143));
        const double arm=transfer*SeatMotion::Ease((d-.10)/.115)*SeatMotion::Ease((.48-d)/.125);
        f.passArm[i]=(1.-p.load)*std::max(pan,arm);
    }
    if(p.load>0)f.look=f.seatForward;
}
} // namespace V9Seats
