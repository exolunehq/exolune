// Standalone MSVC test, /std:c++14 /EHsc. Reads the same local indexed
// geometry used for the vehicle's opaque, glazed and shadow passes.
#include "../../MyPlanetEngine/RoverMesh.h"
#include <cstdio>
#include <cstdlib>

namespace {
using namespace RoverMesh;
using Detail::V;
using Detail::point;
using Detail::norm;
using Detail::cross;

void require(bool valid, const char* message) {
    if (!valid) {
        std::fprintf(stderr, "Rover mesh: %s\n", message);
        std::exit(1);
    }
}

double dot(V a, V b) { return a.x*b.x+a.y*b.y+a.z*b.z; }

// Nearest surface, double-sided like the city renderer.
uint32_t firstHit(const Mesh& mesh, V ray, V eye=point(PilotEye), double nearHit=20., bool fixed=false) {
    uint32_t hit = ~0u;
    for (size_t i=0; i<mesh.indices.size(); i+=3) {
        const auto& face = mesh.vertices[mesh.indices[i]];
        if (fixed && face.part!=Body) continue;
        V a = point(face.pos);
        V ab = point(mesh.vertices[mesh.indices[i+1]].pos)-a;
        V ac = point(mesh.vertices[mesh.indices[i+2]].pos)-a;
        V p = cross(ray,ac);
        double det = dot(ab,p);
        if (std::abs(det)<1.e-10) continue;
        V offset = eye-a;
        double u = dot(offset,p)/det;
        if (u<0 || u>1) continue;
        V q = cross(offset,ab);
        double v = dot(ray,q)/det;
        if (v<0 || u+v>1) continue;
        double d = dot(ac,q)/det;
        if (d>0 && d<nearHit) {
            nearHit = d;
            hit = face.role;
        }
    }
    return hit;
}

void checkPilot(const Mesh& mesh,bool scout) {
    const V eye = point(PilotEye);
    for (double offset : {-.31, 0., .31})
        require(firstHit(mesh,{1,offset,0})==Glass, "pillar blocks forward view");
    for (V direction : {V{0,0,1}, V{.3,0,1}, V{0,1,0}, V{-.34,1,-1.}, V{.2,-1,0}})
        require(firstHit(mesh,direction)==Glass, "panoramic canopy obscured");
    // Sightlines to a flat deck through the lower pane on either side
    // of the console. The scout also sees under the centre of its yoke.
    for (double y:{-.50,-.25})
        require(firstHit(mesh,{1,y,-.78})==Glass, "chin glazing obstructed");
    if(scout) {
        require(firstHit(mesh,{1,0,-.98})==Glass, "scout cannot see between pedals");
        require(firstHit(mesh,{1,.8,-.81})==Glass, "scout cannot see port shoulder");
    }
    for (uint32_t role : {Speed, Navigation, Attitude}) {
        V centre{};
        unsigned count=0;
        for (const auto& v : mesh.vertices) if (v.role==role) {
            centre = centre+point(v.pos);
            ++count;
        }
        require(count==4, "missing or split instrument quad");
        centre = centre*.25;
        require(firstHit(mesh,centre-eye)==role, "yoke hides instrument centre");
        V baseline{};
        for (const auto& v : mesh.vertices) if (v.role==role) {
            V target=point(v.pos)*.98+centre*.02;
            require(firstHit(mesh,target-eye)==role, "instrument edge obscured");
            if (v.uv[1]>.5f) baseline=baseline+target*.5;
            require((v.uv[0]>.5f)==(v.pos[1]<centre.y) && (v.uv[1]>.5f)==(v.pos[2]<centre.z),
                    "instrument UVs are mirrored");
        }
        require(firstHit(mesh,baseline-eye)==role, "steering column hides instrument bottom");
    }
}

// The front lower sill once clipped the inboard shoulder only when the
// wheel was fully steered and also fully compressed. Probe the swept edge,
// not just the vertices of the fixed panels.
void checkShoulders(const Mesh& mesh, const RoverDynamics& model) {
    using BodyFrame = RoverDynamics;
    for (unsigned axle=0;axle<3;axle++) {
        if(!model.HasAxle(axle)) continue;
        for (double side : {-1.,1.}) {
            V hub{model.Axle(axle),side*BodyFrame::HalfTrack,
                  BodyFrame::WheelRadius+BodyFrame::Travel};
            for (double steer : {-model.SteeringLock(),0.,model.SteeringLock()}) {
                if (axle==1 && steer!=0.) continue;
                V forward{std::cos(steer),std::sin(steer),0};
                V inward{side*forward.y,-side*forward.x,0};
                // Two cross sections of the carcass at the crown and shoulder.
                for (auto band : {V{.11,.546,0},V{.19,.516,0}}) {
                    V origin=hub+inward*band.x;
                    for (int i=0;i<=18;i++) {
                        const double angle=Detail::Tau*i/36;
                        V spoke=forward*std::cos(angle)+Detail::Z*std::sin(angle);
                        require(firstHit(mesh,spoke,origin,band.y,true)==~0u, "tyre clips chassis");
                    }
                }
            }
        }
    }
}

void checkEntry(Mesh open) {
    // Both plugs and the tread islands use nominal chassis coordinates.
    // Exercise the same displacements as the renderer, at all four LODs.
    const V closed{1.13,1.35,1.835};
    require(firstHit(open,-Detail::Y,closed,.6)==Glass, "missing port glazing");
    for(auto& v:open.vertices) {
        if(v.part==Door) {
            v.pos[0]-=DoorSlide;
            v.pos[1]+=DoorOut;
            v.pos[2]+=DoorLift;
            require(v.pos[0]<.731 && v.pos[2]>1.464, "door misses its stow envelope");
        } else if(v.part>=Steps && v.part<=LowerArm) {
            v.pos[1]+=StepOut;
        }
    }
    for(double x:{.81,1.04,1.36,1.45}) for(double z:{1.08,1.235,1.785,2.31})
        require(firstHit(open,-Detail::Y,{x,1.36,z},.544)==~0u, "blocked boarding aperture");
    require(firstHit(open,Detail::Y,{1.13,-1.35,1.835},.6)==Glass,
            "passenger side opens with driver door");
    for(double x:{1.04,1.36}) for(int i=0;i<3;i++) {
        V ankle{x,StepY[i],StepTop[i]+.024};
        require(firstHit(open,-Detail::Z,ankle,.021)==~0u, "tread projects through sole");
        require(firstHit(open,-Detail::Z,ankle,.027)!=~0u, "tread missing at foot contact");
        require(firstHit(open,Detail::Z,ankle,.31)==~0u, "step overhang obstructs shin");
    }
}

void checkMesh(const Mesh& mesh, unsigned lod, const RoverDynamics& model) {
    require(mesh.indices.size()%3==0 && mesh.opaqueCount%3==0, "bad triangle range");
    require(mesh.opaqueCount<mesh.indices.size(), "missing transparent pass");
    std::array<double,6> bottom{{1,1,1,1,1,1}};
    std::array<bool,PartCount> present{};
    for (const auto& v : mesh.vertices) {
        const V p=point(v.pos);
        require(p.x>=-model.Rear()-.0001 && p.x<=model.Front()+.0001 &&
                std::abs(p.y)<=RoverDynamics::HalfWidth+.0001 &&
                p.z>=-.0001 && p.z<=RoverDynamics::Height+.0001, "outside parked hull");
        if(model.scout && v.part==Body)
            require(p.z>=.5199,"scout belly intrudes below the skid plane");
        require(std::abs(norm(point(v.normal))-1.)<.0001, "normal length");
        require(v.part<PartCount, "invalid transform");
        present[v.part]=true;
        if (v.part<FirstWheel || v.part>=FirstHub) continue;
        const unsigned wheel=v.part-FirstWheel;
        const double x=p.x-model.Axle(wheel/2), z=p.z-RoverDynamics::WheelRadius;
        require(std::hypot(x,z)<=RoverDynamics::WheelRadius+.0001, "tread beyond roll radius");
        require(std::abs(p.y-(wheel%2?-1:1)*RoverDynamics::HalfTrack)<.241, "axle order");
        bottom[wheel]=(std::min)(bottom[wheel],p.z);
    }
    for (unsigned i=0; i<PartCount; ++i) {
        bool expected=true;
        if(i>=FirstWheel && i<FirstHub) expected=model.HasAxle((i-FirstWheel)/2);
        if(i>=FirstHub && i<Steering) expected=model.HasAxle((i-FirstHub)/2);
        if(i>=FirstBarrel) expected=model.HasAxle((i-FirstBarrel)%6/2);
        if(i==Steering && lod>=2) expected=false;
        require(present[i]==expected, "missing or unexpected rigid part");
    }
    for(unsigned i=0;i<bottom.size();i++) if(model.HasAxle(i/2))
        require(bottom[i]<.001, "wheel above floor");
    for (size_t i=0; i<mesh.indices.size(); i+=3) {
        for (unsigned j=0; j<3; ++j) require(mesh.indices[i+j]<mesh.vertices.size(), "index range");
        const auto& a = mesh.vertices[mesh.indices[i]];
        const auto& b = mesh.vertices[mesh.indices[i+1]];
        const auto& c = mesh.vertices[mesh.indices[i+2]];
        require(a.part==b.part && b.part==c.part && a.role==b.role && b.role==c.role,
                "triangle crosses parts or materials");
        require((i>=mesh.opaqueCount)==(a.role==Glass), "glass outside transparent pass");
        const V n=cross(point(b.pos)-point(a.pos),point(c.pos)-point(a.pos));
        require(dot(n,point(a.normal)+point(b.normal)+point(c.normal))>0, "degenerate or reversed face");
    }
    checkShoulders(mesh,model);
    checkEntry(mesh);
    if (!lod) checkPilot(mesh,model.scout);
}
}

void checkModel(bool scout) {
    RoverDynamics model;
    model.scout=scout;
    size_t previous=0;
    for (unsigned lod=0; lod<4; ++lod) {
        auto mesh=RoverMesh::Build(lod,scout);
        checkMesh(mesh,lod,model);
        require(!lod || mesh.indices.size()<previous, "LOD does not reduce geometry");
        previous=mesh.indices.size();
        std::printf("%s LOD %u: %zu triangles\n",model.Name(),lod,previous/3);
    }
}

int main() {
    // The pinned damper must retain engagement on rebound, without
    // bottoming out on either clevis during a full bump.
    for(int frame=-90;frame<=90;++frame) {
        double travel=RoverDynamics::Travel*frame/90.;
        double x=ShockUpper-ShockLower,z=ShockTop-RoverDynamics::WheelRadius-travel;
        double angle=ShockAngle(travel),length=std::hypot(x,z);
        require(std::abs(x*std::cos(angle)-z*std::sin(angle))<1.e-8,"damper axis");
        require(ShockTube+ShockRod-length>.04,"rod leaves sleeve");
        require(length-ShockRod>.065 && length-ShockTube>.068,"damper bottoms out");
    }
    checkModel(false);
    checkModel(true);
}
