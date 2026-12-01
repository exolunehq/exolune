// Gnomonic coordinates in metres on one of the planet's six cube faces.
#pragma once
#define TERRAIN_FOLD_GRID_CELLS 128
#define TERRAIN_FOLD_GRID_LEVELS 9
#ifdef __cplusplus
#include "FlightFrame.h"
namespace TerrainFoldGrid {
struct BodyChart { int axis, sign; };
inline BodyChart Chart(Vec3d direction) {
    const double a[3] = {direction.x,direction.y,direction.z};
    int k = std::abs(a[1]) > std::abs(a[0]) ? 1 : 0;
    if (std::abs(a[2]) > std::abs(a[k])) k=2;
    return {k, a[k]<0 ? -1 : 1};
}
inline void Project(BodyChart chart,Vec3d direction,double radius,double& x,double& y) {
    const double a[3]={direction.x,direction.y,direction.z};
    const double factor=radius/(chart.sign*a[chart.axis]);
    x=a[(chart.axis+1)%3]*factor;
    y=a[(chart.axis+2)%3]*factor;
}
inline Vec3d Direction(BodyChart chart,double x,double y,double radius) {
    double a[3]={};
    a[chart.axis]=chart.sign*radius;
    a[(chart.axis+1)%3]=x;
    a[(chart.axis+2)%3]=y;
    return Normalize({a[0],a[1],a[2]});
}
inline double Pitch(unsigned level) { return std::ldexp(.0625, int(level)); }
inline int Origin(double coordinate,unsigned level) {
    return int(std::floor(coordinate/Pitch(level))) - TERRAIN_FOLD_GRID_CELLS/2;
}
struct LocalFrame { Vec3d up={},east={},north={}; double phaseX=0,phaseY=0; };
inline double Snap(double metres,double phase) { return phase+.25*std::round((metres-phase)*4.0); }
inline void Plane(const LocalFrame& frame,Vec3d direction,double radius,double& x,double& y) {
    const double scale=radius/Dot(direction,frame.up);
    x=scale*Dot(direction,frame.east); y=scale*Dot(direction,frame.north);
}
inline LocalFrame Rebase(const LocalFrame& old,Vec3d anchor,Vec3d tracker,double radius) {
    LocalFrame next;
    next.up=anchor;
    const bool local=Dot(old.up,tracker)>.99 && Dot(old.up,anchor)>.99;
    next.east=local?old.east-anchor*Dot(old.east,anchor):Cross(Vec3d{0,1,0},anchor);
    if(Length(next.east)<1e-6) next.east=Cross(Vec3d{1,0,0},anchor);
    next.east=Normalize(next.east); next.north=Cross(anchor,next.east);
    if (local) {
        double x,y;
        Plane(old,tracker,radius,x,y);
        const Vec3d kept=Normalize(old.up*radius+old.east*Snap(x,old.phaseX)+old.north*Snap(y,old.phaseY));
        Plane(next,kept,radius,x,y);
        next.phaseX=std::remainder(x,.25); next.phaseY=std::remainder(y,.25);
    }
    return next;
}
}
#endif
