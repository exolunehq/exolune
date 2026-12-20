// Emit the exact high-detail buffers and the game's boarding trajectory.
// No runtime dependency on Blender or on the review files.
#include "../../MyPlanetEngine/RoverMesh.h"
#include "../../MyPlanetEngine/RoverBoarding.h"
#include <fstream>
#include <string>

int main(int argc,char** argv){
    if(argc!=2) return 2;
    for(bool scout:{true,false}) {
        RoverDynamics model;
        model.scout=scout;
        auto mesh=RoverMesh::Build(0,scout);
        std::ofstream out(std::string(argv[1])+"/"+model.Name()+".raw",std::ios::binary);
        auto write=[&](const void* src,size_t size){
            out.write(static_cast<const char*>(src),size);
        };
        uint32_t header[]={uint32_t(mesh.vertices.size()),uint32_t(mesh.indices.size())};
        write(header,sizeof(header));
        write(mesh.vertices.data(),mesh.vertices.size()*sizeof(RoverMesh::Vertex));
        write(mesh.indices.data(),mesh.indices.size()*sizeof(uint32_t));
        for(int i=0;i<=48;i++) {
            double t=i/48.;
            auto d=RoverBoarding::DoorOffset(t);
            auto l=RoverBoarding::Ladder(t);
            auto link=[&](unsigned j,Vec3d dest,double angle){
                auto p=RoverBoarding::Pivot(j);
                auto q=dest-RoverBoarding::RotateLink(p,angle);
                double transform[]={q.x,q.y,q.z,angle};
                write(transform,sizeof(transform));
            };
            double door[]={d.x,d.y,d.z,0};
            write(door,sizeof(door));
            link(2,l.top,0);link(1,l.middle,0);link(0,l.bottom,0);
            link(2,l.top,l.upperAngle);link(1,l.middle,l.lowerAngle);
        }
        if(!out) return 1;
    }
}
