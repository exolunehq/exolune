// Foot contacts in the moving V9 frame. Station numbers increase into the ship.
#pragma once
#include "V9Cabin.h"

namespace V9Footsteps {
using namespace V9Cabin;

inline double Ease(double x) {
    x=std::max(0.,std::min(x,1.));
    return x*x*(3.-2.*x);
}

// Both approaches blend on level ground, beyond a full planted stride.
inline double Weight(double y) {
    return Ease((StairEnd+3.5*StairGoing-y)/(2.*StairGoing))
          *Ease((y-LandingY+3.5*StairGoing)/(2.*StairGoing));
}
inline double Clock(double y,bool descending) {
    const double station=(StairEnd-y)/StairGoing+.5;
    // When climbing, lead the hips by half a tread. Otherwise the loaded
    // shin can meet the next riser before the trailing foot lifts.
    return .5+(descending?-station:station+.5);
}
inline double Phase(double clock,int side) {
    return clock+side-2.*std::floor((clock+side)*.5);
}
inline double Floor(double y) {
    return y>StairEnd?Ground:Detail::Floor(y);
}

// The rear foot is still one riser below its partner at double support.
// Carry the body continuously between those exchanges instead of following
// the line through the nosings or pulling the hips up with the swing foot.
inline double Root(double y,bool descending) {
    const double clock=Clock(y,descending);
    const double level=std::max(0.,std::min(double(Risers),descending?-clock:clock-1.));
    return Ground+level*StairRise;
}

struct Contact {
    double y,z; // Aft coordinate of the boot's uphill edge and height of its sole.
};
inline Contact Plant(int level) {
    // Let long boots overhang the downhill edge. Keep the uphill extremity
    // (toe going up, heel coming down) shy of the following riser.
    const double y=StairEnd-level*StairGoing+.047;
    return {y,Floor(y)};
}
inline Contact Step(double clock,int side,bool descending) {
    // Both feet must use the identical floor, even one ULP before a lip.
    const int beat=int(std::floor(clock));
    const int stance=beat*(descending?-1:1);
    if((beat+side)%2==0)return Plant(stance);
    // Sweep the same clear path backwards on descent. Clear each lip before
    // translating over it, including the first riser and the upper landing.
    const auto a=Plant(stance-1),b=Plant(stance),c=Plant(stance+1);
    const double t=descending?1.-(clock-beat):clock-beat;
    const double slide=Ease((t-.155)/.84);
    const double rise=(b.z-a.z)*Ease(t/.27)+(c.z-b.z)*Ease((t-.30)/.30);
    return {a.y+(c.y-a.y)*slide,a.z+rise+.061*16.*t*t*(1.-t)*(1.-t)};
}
} // namespace V9Footsteps
