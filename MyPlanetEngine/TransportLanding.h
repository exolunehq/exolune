// Landing measurements for the V9. The dry foot plane and the remaining
// hull have different support functions. Distances are in metres.
#pragma once
#include "FlightFrame.h"
#include "TransportEquipment.h"

namespace TransportLanding {
constexpr double Degree=3.14159265358979323846/180.;
constexpr double MaxSlope=18*Degree;
constexpr double FinalHeight=10., FinalSpeed=6.;
constexpr double CaptureSpeed=1.6;
constexpr double SearchLimit=35.;
struct Site {
    Vec3d point={}, normal={};
    bool sampled=false, dry=false;
};
struct Report {
    const char* status="pending";
    double gap=0, slope=0;
    bool sampled=false;
};

inline Vec3d Foot(unsigned i, Vec3d origin, Vec3d forward, Vec3d up) {
    return origin+Cross(forward,up)*(i==0 ? -1.64 : i==1 ? 1.64 : 0.)
           +forward*(i==2 ? 3.37 : -1.18)-up*TransportEquipment::PadDepth;
}
inline Site Fit(const Vec3d (&p)[3], bool dry, Vec3d vertical) {
    const Vec3d n=Cross(p[1]-p[0],p[2]-p[0]);
    const double r=Length(n);
    if (!std::isfinite(r) || r<1e-5) return {};
    return {(p[0]+p[1]+p[2])*(1./3),n*((Dot(n,vertical)<0 ? -1. : 1.)/r),true,dry};
}
inline bool Fresh(const Site& site, Vec3d origin, Vec3d vertical) {
    const Vec3d d=origin-site.point;
    // The projected foot centroid sits forward of the rig origin.
    return site.sampled && Length(d-vertical*Dot(d,vertical))<2.;
}
inline bool Supported(const Site& site, Vec3d origin, Vec3d vertical) {
    return site.dry && Fresh(site,origin,vertical) && Dot(site.normal,vertical)>=std::cos(MaxSlope);
}
inline double Lowest(const Site& site, Vec3d origin, Vec3d forward, Vec3d up) {
    double gap=1e9;
    for (unsigned i=0;i<3;++i)
        gap=std::min(gap,Dot(Foot(i,origin,forward,up)-site.point,site.normal));
    return gap;
}
inline double CentreGap(const Site& site, Vec3d origin) {
    return Dot(origin-site.point,site.normal)-TransportEquipment::PadDepth;
}
inline bool Final(const Site& site, Vec3d origin, Vec3d up, Vec3d vertical,
                  double speed, double clearance, double gear) {
    return gear==1 && speed<FinalSpeed && clearance<FinalHeight && Supported(site,origin,vertical)
           && Dot(site.normal,up)>=std::cos(6*Degree);
}
inline bool Touching(double lowest, double centre, double alignment, double speed) {
    // Limit settling displacement, including pitch about the rear shoes.
    return speed<=CaptureSpeed && alignment>=std::cos(4*Degree)
        && lowest>=-.22 && lowest<=.12 && std::abs(centre)<=.18;
}
inline Report Measure(const Site& site, Vec3d origin, Vec3d forward, Vec3d up, Vec3d vertical,
                      double speed, double gear, bool blocked) {
    if (!site.sampled) return {};
    if (!Fresh(site,origin,vertical)) return {"stale"};
    const double cosine=Dot(site.normal,vertical), alignment=Dot(site.normal,up);
    const double gap=Lowest(site,origin,forward,up);
    const double slope=std::acos(std::max(-1.,std::min(1.,cosine)))/Degree;
    const char* reason=!site.dry ? "water" : cosine<std::cos(MaxSlope) ? "slope" :
        gear<1 ? "gear" : speed>CaptureSpeed ? "braking" : blocked ? "obstacle" :
        alignment<std::cos(4*Degree) ? "aligning" :
        Touching(gap,CentreGap(site,origin),alignment,speed) ? "contact" : "clear";
    return {reason,gap,slope,true};
}
}
