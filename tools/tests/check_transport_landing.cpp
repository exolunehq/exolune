// Standalone V9 pad and approach checks. Uses the production integrator.
#include "../../MyPlanetEngine/TransportLanding.h"
#include "../../MyPlanetEngine/FlightDynamics.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace {
using namespace TransportLanding;
using Rig=TransportEquipment;
constexpr double Radius=6378000.;
constexpr Vec3d Vertical={0,1,0}, Forward={0,0,1};
void Check(bool ok,const char* why) {
    if (!ok) {std::fprintf(stderr,"FAIL: %s\n",why); std::exit(1);}
}
struct Plane {
    Vec3d origin={0,Radius+4,0}, normal;
    explicit Plane(double degrees,double heading) {
        const double a=degrees*Degree;
        normal=Vertical*std::cos(a)+Vec3d{std::cos(heading),0,std::sin(heading)}*std::sin(a);
    }
    Site Sample(Vec3d p, Vec3d front, Vec3d up) const {
        Vec3d foot[3];
        for(unsigned i=0;i<3;++i) {
            Vec3d q=Foot(i,p,front,up);
            foot[i]=q-Vertical*(Dot(q-origin,normal)/Dot(Vertical,normal));
        }
        return Fit(foot,true,Vertical);
    }
};
void Descent(double slope,double aspect,bool guided,int hz) {
    const Plane plane(slope,aspect);
    const FlightDynamics::Field field={Radius,{3.,0.,-2.}};
    FlightDynamics::Cues cues;
    FlightDynamics::Pilot pilot;
    Rig rig;
    if(guided)rig.SetPhase(Rig::Phase::Approach);
    rig.position[Rig::Gear]=1;
    Vec3d p=plane.origin+Vertical*(Rig::PadDepth+.60),velocity={};
    const auto normal=plane.normal;
    const auto front=Normalize(Forward-normal*Dot(normal,Forward));
    FlightDynamics::Controls controls={front,Cross(normal,front),normal,0,0,guided?0.:-1.,false,false};
    controls.transport=&rig;
    controls.localUp=Vertical;
    for(int tick=0;tick<5*hz;++tick) {
        const auto fit=plane.Sample(p,front,normal);
        const double speed=Length(velocity);
        const double agl=Dot(p-plane.origin,normal)/Dot(Vertical,normal);
        Check(Dot(fit.normal,normal)>.99999999,"support plane orientation");
        Check(Final(fit,p,normal,Vertical,speed,agl,1),"dry final envelope");
        const auto report=Measure(fit,p,front,normal,Vertical,speed,1,false);
        if (Touching(report.gap,CentreGap(fit,p),Dot(normal,fit.normal),speed)){
            Check(std::strcmp(report.status,"contact")==0,"measured touchdown");
            const auto parked=p-fit.normal*CentreGap(fit,p);
            for(unsigned i=0;i<3;++i)
                Check(std::abs(Dot(Foot(i,parked,front,normal)-plane.origin,normal))<1e-6,
                      "all three feet rest on the terrain");
            return;
        }
        controls.terrainClearance=agl;
        controls.landingSite=Supported(fit,p,Vertical);
        FlightDynamics::Advance(1./hz,p,velocity,cues,controls,pilot,field);
        Check(Lowest(fit,p,front,normal)>-.01,"no foot penetration");
    }
    Check(false,"descent completed within five seconds");
}
void Limits() {
    const Plane plane(14.,.3);
    const auto p=plane.origin+Vertical*4.;
    const auto site=plane.Sample(p,Forward,Vertical);
    const auto axis=site.normal;
    Check(!Supported(Plane(21.,1.).Sample(p,Forward,Vertical),p,Vertical),"reject steep slope");
    Site wet=site;
    wet.dry=false;
    Check(!Final(wet,p,axis,Vertical,.3,4.,1),"reject water");
    Check(!Final(site,p+Forward*9.,axis,Vertical,.3,4.,1),"reject stale sample");
    Check(!Final(site,p,axis,Vertical,7.,4.,1) && !Final(site,p,axis,Vertical,.3,20.,1),
          "keep the normal envelope outside landing speeds and heights");
    Check(!Final(site,p,axis,Vertical,.3,4.,.99),"gear interlock");
    Check(!Touching(.6,.6,1.,0.),"no elevated snap");
    Check(!Touching(0.,0.,1.,3.),"no high speed lock");
    Check(!Touching(0.,.5,.98,0.),"no snap from a single leg");
    Check(!std::strcmp(Measure(site,p,Forward,axis,Vertical,0.,1.,true).status,"obstacle"),
          "report blocked descent");
    const Vec3d bad[3]={};
    Check(!Fit(bad,true,Vertical).sampled,"reject malformed sample");
}
}
int main() {
    for(double slope:{0.,10.5,14.,17.8})for(double angle:{0.,.75,1.57,-1.1})
        for(bool automatic:{false,true})for(int hz:{30,60,144})Descent(slope,angle,automatic,hz);
    Limits();
    std::puts("V9 landing: 96 descents and support interlocks passed.");
}
