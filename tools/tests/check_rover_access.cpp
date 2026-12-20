// Standalone MSVC test, /std:c++14 /EHsc. Check the real chassis with
// its camera trajectory, moving door and tread surfaces in both directions.
#include "../../MyPlanetEngine/RoverMesh.h"
#include "../../MyPlanetEngine/RoverBoarding.h"
#include <cstdio>
#include <cstdlib>

namespace {
using namespace RoverMesh;
using namespace RoverBoarding;
void check(bool pass,const char* why,double t=0.){
    if(!pass){ std::fprintf(stderr,"Access %.3f: %s\n",t,why); std::exit(1); }
}
Vec3d vertex(const Vertex& v,double open,const StairPose& stairs){
    Vec3d p{v.pos[0],v.pos[1],v.pos[2]};
    if(v.part==RoverMesh::Door)p=p+DoorOffset(open);
    if(v.part==Steps)return p-Pivot(2)+stairs.top;
    if(v.part==MidStep)return p-Pivot(1)+stairs.middle;
    if(v.part==LowStep)return p-Pivot(0)+stairs.bottom;
    if(v.part==UpperArm)return stairs.top+RotateLink(p-Pivot(2),stairs.upperAngle);
    if(v.part==LowerArm)return stairs.middle+RotateLink(p-Pivot(1),stairs.lowerAngle);
    return p;
}
double distance(Vec3d point,Vec3d a,Vec3d b,Vec3d c){
    auto side=[&](Vec3d u,Vec3d v){
        const auto d=v-u;
        const double t=std::min(1.,std::max(0.,Dot(point-u,d)/std::max(1.e-16,Dot(d,d))));
        return Length(u+d*t-point);
    };
    const auto normal=Cross(b-a,c-a);
    if(Length(normal)>1.e-11 && Dot(Cross(b-a,point-a),normal)>=0 &&
        Dot(Cross(c-b,point-b),normal)>=0 && Dot(Cross(a-c,point-c),normal)>=0)
        return std::abs(Dot(normal,point-a))/Length(normal);
    return std::min({side(a,b),side(b,c),side(c,a)});
}
void test(const Mesh& mesh) {
    double minGap=10.,peak=0.;
    Stop stop;
    for(int dir:{1,-1}){
        auto pose=Sample(dir==1?0.:1.,stop,.1,-.28);
        for(int i=0;i<=200;++i){
            const double t=dir==1?i/200.:1.-i/200.;
            const auto open=RoverBoarding::Door(t);
            const auto stair=Ladder(open);
            check(std::abs(Length(stair.top-stair.middle)-Length(Pivot(2)-Pivot(1)))<1.e-6,"upper link",t);
            check(std::abs(Length(stair.middle-stair.bottom)-Length(Pivot(1)-Pivot(0)))<1.e-6,"lower link",t);
            if(open==0.)check(stair.bottom.z>.6 && stair.bottom.y<1.,"unfolded while driving",t);
            if(open==1.)check(std::abs(stair.bottom.y-StepY[0])<1.e-6 && std::abs(stair.bottom.z+.063-StepTop[0])<1.e-6,"bottom tread",t);
            const auto next=Sample(t,stop,.1,-.28);
            const double v=Length(next.eye-pose.eye)*200./Duration;
            peak=std::max(v,peak);
            check(v<2.8,"eye jump",t);
            pose=next;
            if(dir==-1) continue;
            if(t>.24 && t<.767)check(open==1.,"door moved during transfer",t);
            if(t>=.32 && t<=.435)check(std::abs(pose.sole[0].z-StepTop[0])<1.e-6,"first step",t);
            if(t>=.44 && t<=.55)check(std::abs(pose.sole[1].z-StepTop[1])<1.e-6,"second step",t);
            if(t>=.57 && t<=.725)check(std::abs(pose.sole[0].z-StepTop[2])<1.e-6,"sill",t);
            const auto eye=next.eye;
            for(size_t j=0;j<mesh.indices.size();j+=3){
                const auto a=vertex(mesh.vertices[mesh.indices[j]],open,stair);
                const auto b=vertex(mesh.vertices[mesh.indices[j+1]],open,stair);
                const auto c=vertex(mesh.vertices[mesh.indices[j+2]],open,stair);
                if(std::max({a.z,b.z,c.z})<eye.z-.35 || std::min({a.x,b.x,c.x})>eye.x+.35 ||
                   std::max({a.x,b.x,c.x})<eye.x-.35)continue;
                const double gap=distance(eye,a,b,c);
                minGap=std::min(gap,minGap);
                check(gap>.105,"eye crosses frame, seat or door",t);
            }
        }
    }
    const auto begin=Sample(0,stop,.1,-.28),end=Sample(1,stop,.1,-.28);
    check(Length(begin.eye-stop.eye)<1.e-7,"walking seam");
    check(Length(end.eye-Vec3d{PilotEye[0],PilotEye[1],PilotEye[2]})<1.e-7,"seat seam");
    check(end.reach[0]==1.&&end.reach[1]==1.&&end.pedal[0]==1.&&end.pedal[1]==1.,"unloaded controls");
    check(RoverBoarding::Door(0.)==0. && RoverBoarding::Door(1.)==0.,"latch");
    std::printf("Access: minimum eye clearance %.1f mm, peak eye speed %.3f m/s\n",minGap*1000.,peak);
}
}
int main(){test(RoverMesh::Build(0));test(RoverMesh::Build(0,true));}
