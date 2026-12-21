// Shared visual and acoustic envelope for a V9 seen from the ground.
#pragma once
#include "FlightFrame.h"
#include "TransportEquipment.h"

namespace V9Arrival {
inline double Smooth(double a,double b,double x){
    const double t=std::min(1.,std::max(0.,(x-a)/(b-a)));
    return t*t*(3.-2.*t);
}

// Use projected diameter instead of cutting the ship off at a world distance.
// Keep the original close range even off-screen for deck shadows and boarding.
inline float Fade(double distance,double radius,double verticalFov,int height){
    if(distance<=250.)return 0;
    const double pixels=height*radius/(distance*std::tan(verticalFov*.5));
    return float(1.-Smooth(.45,2.1,pixels));
}
inline bool Visible(Vec3d delta,Vec3d forward,double radius,double verticalFov,int width,int height){
    const double d=Length(delta);
    if(d<=250.)return true;
    if(height<=0 || Fade(d,radius,verticalFov,height)>=1)return false;
    const double edge=std::tan(verticalFov*.5)*std::hypot(double(width)/height,1.);
    return Dot(delta,forward)+2*radius>d/std::sqrt(1.+edge*edge);
}

struct Sound {
    float power=0, gain=0, pan=0, pitch=1, cutoff=16000;
};
inline Sound AtListener(Vec3d delta,Vec3d relativeVelocity,Vec3d right,const TransportExhaust& jets,
                        double density,double room,bool helmet,bool airless,bool grounded,double padGap){
    Sound out;
    const double distance=Length(delta);
    if(distance>1800.)return out;
    const double demand=std::max({jets.MainPower(),std::max(0.,-jets.ahead),std::abs(jets.side)});
    if(demand<=.01)return out;
    const Vec3d direction=delta*(1./std::max(1.,distance));
    out.power=float(std::min(1.,demand));
    if(airless){
        // No airborne roar. Only the low vibration of the exhaust striking
        // the ground couples to an observer's boots close to touchdown.
        if(!grounded || jets.lift<=0 || padGap>=6.)return out;
        out.gain=float(.25*Smooth(0.,.35,jets.lift)*(1.-Smooth(.2,6.,padGap))*(1.-Smooth(5.,40.,distance)));
        out.cutoff=125;
        return out;
    }
    const double air=std::min(1.,std::max(0.,density));
    const double closure=std::min(1.,std::max(0.,room));
    const double attenuation=1./std::hypot(1.,distance/31.);
    const double radial=Dot(relativeVelocity,direction);
    out.pan=float(.85*Dot(direction,right)*(1.-.6*closure));
    out.pitch=float(343./(343.+std::min(90.,std::max(-72.,radial))));
    out.gain=float(.78*air*attenuation*(1.-Smooth(1100.,1800.,distance))*
                   (helmet?.74:1.)*(1.-.72*closure));
    out.cutoff=float(480.+(helmet?4200.:11300.)*(1.-.90*closure)/(1.+distance/270.));
    return out;
}
}
