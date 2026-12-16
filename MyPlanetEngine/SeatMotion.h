// Furniture entry in the local tangent frame. The walker's capsule keeps
// its verified exit. The eye and character follow the same approach and load.
#pragma once
#include "FlightFrame.h"

namespace SeatMotion {
inline double Clamp(double x,double low,double high) {
    return std::max(low,std::min(high,x));
}
inline double Ease(double x) {
    x=Clamp(x,0.,1.);
    return x*x*(3.-2.*x);
}

// Start in city metres. Sweep to a standing point in front of the fitted
// cushion with the chair itself solid. Detour around an armrest if necessary.
template<class Clear>
bool Fit(Vec3d start,Vec3d seat,Vec3d forward,const Clear& clear,Vec3d& corner,Vec3d& approach) {
    const double depth=Dot(start-seat,forward);
    for(double d:{.75,.85,.67,.95}){
        approach=seat+forward*d;
        if(clear(start,approach)){
            corner=start;
            return true;
        }
        // Keep the side offset until the entire standing body clears the arm.
        corner=start+forward*(d-depth);
        if(d>depth && clear(start,corner) && clear(corner,approach))return true;
    }
    return false;
}

struct Pose {
    Vec3d feet{};
    double travel=0,turn=0,load=0,lean=0,settle=0;
};

struct Path {
    Vec3d start,corner,front;
    static constexpr double ApproachSpeed=1.50;
    double first,second,walk,shift,aligned,total;
    Path(Vec3d a,Vec3d b,Vec3d c,double yaw) : start(a),corner(b),front(c) {
        first=Length(b-a); second=Length(c-b);
        walk=(first+second)/ApproachSpeed;
        shift=.42*walk;
        aligned=std::max(walk,shift+.17+.18*std::abs(yaw));
        total=aligned+.67;
    }
    double Advance(double phase,double dt,bool entering) const {
        double t=phase*total;
        if(entering)t+=dt;
        else{
            // The player stands facing out. Skip the stationary turn interval
            // on exit, including if E interrupts the turn itself.
            const double stationary=Clamp(t-walk,0.,aligned-walk);
            t-=dt*1.12;
            if(t<aligned)t-=stationary;
        }
        return Clamp(t/total,0.,1.);
    }
    Pose Sample(double phase) const {
        Pose p;
        const double t=phase*total;
        // Ease each segment separately. Slow down before changing direction
        // at an armrest and stay on the two swept segments in both directions.
        const double progress=t*ApproachSpeed;
        const double a=first>1.e-6?Ease(progress/first):1.;
        const double b=second>1.e-6?Ease((progress-first)/second):0.;
        p.feet=start+(corner-start)*a+(front-corner)*b;
        p.travel=first*a+second*b;
        p.turn=Ease((t-shift)/(aligned-shift));
        // Transfer weight over the boots, bend, then settle on the cushion.
        const double bend=(t-aligned)/.67;
        p.load=Ease((bend-.055)/.80);
        p.lean=Ease(bend/.40)*(1.-Ease((bend-.40)/.60));
        p.settle=Ease((bend-.65)/.20)*(1.-Ease((bend-.85)/.15));
        return p;
    }
};

inline Vec3d Eye(const Pose& p,Vec3d up,Vec3d forward,Vec3d seatedEye,double height) {
    const Vec3d standing=p.feet+up*height;
    // Keep a stable horizon through the vertical drop. The eye moves forward
    // with the torso as the hips travel back, then settles by two centimetres.
    return standing+(seatedEye-standing)*p.load+forward*(.136*p.lean)-up*(.020*p.settle);
}

inline double Pitch(Vec3d look,Vec3d up) {
    return std::asin(Clamp(Dot(look,up),-1.,1.));
}
inline double Limit(double angle,double delta,double low,double high) {
    // Resistance near the stop affects outward input only. Moving back to
    // centre always has the ordinary mouse response.
    const double margin=delta<0?angle-low:high-angle;
    return Clamp(angle+delta*(.25+.75*Ease(margin/.21)),low,high);
}

inline Vec3d Look(Vec3d look,Vec3d up,Vec3d front,double turnYaw,double startPitch,
                  const Pose& before,const Pose& after,bool entering,double dx,double dy) {
    front=Normalize(front-up*Dot(front,up));
    const auto restPitch=[&](const Pose& p){return startPitch*(1.-p.turn)-.14*p.turn-.055*p.lean;};
    const double bias=entering?restPitch(after)-restPitch(before):0.;
    const double pitch=Limit(Pitch(look,up)+bias,-dy,-1.39,1.10);
    // Measure yaw before applying mouse input. Even a single very large
    // event cannot wrap across the back of the neck.
    const Vec3d neutral=entering?Rotate(front,up,turnYaw*(before.turn-1.)):front;
    const double yaw=std::atan2(Dot(Cross(neutral,look),up),Dot(neutral,look));
    const double reach=1.48-.34*Ease((-pitch-.75)/.61);
    const double wanted=Limit(yaw,dx,-reach,reach)+(entering?turnYaw*(after.turn-1.):0.);
    return Rotate(front,up,wanted)*std::cos(pitch)+up*std::sin(pitch);
}
} // namespace SeatMotion
