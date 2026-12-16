// Port armrest and throttle carrier. Metric VSX coordinates, +X to port.
#pragma once
#include "FlightFrame.h"

namespace V9Armrest {
constexpr unsigned Slot=95, Lever=2;
constexpr Vec3d Pivot={.292,-3.974,-.970};
// A 2.5 degree cant towards the nose lifts the pod just outside the
// backrest bolster. The hinge centre stays on the two original bosses.
constexpr Vec3d Axis={.9990482215818578,-.043619387365336,0.};

inline double Angle(double open) {
    return (-63.*3.141592653589793/180.)*std::max(0.,std::min(1.,open));
}

// For the throttle, apply the normal input rotation before this hinge.
inline Vec3d Point(Vec3d v,double open) {
    return open>0. ? Pivot+Rotate(v-Pivot,Axis,Angle(open)) : v;
}
}
