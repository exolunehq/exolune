"""Walk the native furnished house bank on the CPU, using MSVC and the exported terrain.

python tools/tests/check_furnished_walk.py path/to/bank path/to/collision.json
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "city"))
from check_batch_walk import capture_authored_walls, pick_instances


def compile_probe(folder):
    root = Path(__file__).resolve().parents[2] / "MyPlanetEngine"
    compiler = max(Path(os.environ["ProgramFiles"]).glob(
        "Microsoft Visual Studio/2022/*/VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe"))
    vc = compiler.parents[3]
    kit = max(Path(os.environ["ProgramFiles(x86)"]).glob(
        "Windows Kits/10/Include/*/um/windows.h")).parents[1]
    lib = kit.parents[1] / "Lib" / kit.name
    env = dict(os.environ,
               INCLUDE=os.pathsep.join(map(str, [vc/"include", kit/"ucrt", kit/"shared", kit/"um", kit/"winrt"])),
               LIB=os.pathsep.join(map(str, [vc/"lib/x64", lib/"ucrt/x64", lib/"um/x64"])))
    city = capture_authored_walls((root / "City.cpp").read_text(encoding="utf-8-sig"))
    app = (root / "D3DAppCity.cpp").read_text(encoding="utf-8-sig")
    # Reuse the production bank reader and motion methods. Omit render chunks,
    # GPU initialization and unrelated city code in this temporary translation unit.
    source = (PREFIX
              + city[city.index("using namespace DirectX;"):city.index("    if(rv&&ri){")]
              + city[city.index("    mPads.clear()"):city.index("    mCorridorInfo=")]
              + city[city.index("    mRoadCells.resize("):city.index("void City::Update(")]
              + city[city.index("double City::Grade("):city.index("void City::SaveStats(")]
              + app[app.index("namespace {"):app.index("void D3DApp::GradeMoonSurface(")]
              + FIXTURE
              + app[app.index("void D3DApp::ApplyCityWalking("):app.index("void D3DApp::ExportCityGround(")]
              + CHECK)
    (folder/"probe.cpp").write_text(source, encoding="utf-8")
    subprocess.run([compiler, "/nologo", "/std:c++17", "/O2", "/EHsc", "/W3", "/utf-8",
                    "/I", root, "probe.cpp"], env=env, cwd=folder, check=True)
    return folder/"probe.exe"


PREFIX = r"""
#define NOMINMAX
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl.h>
#include <string>
#include <vector>
#include <array>
#include <iostream>
#include <cstdio>
#include <fstream>
#include <cstring>
#include "FlightFrame.h"
#include "WalkController.h"
#define private public
#include "City.h"
#undef private
"""

FIXTURE = r"""
struct D3DApp {
    City mCity;
    City* CityAt(const Vec3d&,Vec3d& centre){centre={};return &mCity;}
    bool mWalkPatchValid=true;
    Vec3d mWalkPatchCentre,mWalkFoot,mWalkPatchX,mWalkPatchY,mCamPos{};
    Walker mWalker;
    WalkTerrain mWalkTerrain;
    enum class View{Walk,Free};
    View mView=View::Walk;
    void ApplyCityWalking();
    void ConstrainCityWalking(Vec3d& next);
};
"""

CHECK = r"""
std::vector<Vec3d> Route(Vec3d start,double r){
    // Access path, porch, open sliding bay, lounge, staircase, landing, foot of bed.
    std::vector<Vec3d> pts={start,{1.45,-7.2,.15},{1.,-7.0,.15},{1.,-6.64,.182},
        {1.,-6.,.322},{1.,-5.3,.462},{.9,-4.55,.602},{.1,-3.3,.60},{-1.6,-2.36,.60},
        {-2.55,-1.7,.60},{-2.55,-.58,.60},{-2.28,-.35,.60},{-1.85,-.303,.60},
        {-1.45,-.17,.60},{-.84,.045,.60},{-.54,.122,.60},{-.25,.214,.60},
        {.08,.38,.60},{.23,.52,.60},{.36,.86,.60},{.43,1.05,.60},{.41,1.52,.60}};
    for(int angle=232;angle>=-93;angle-=5){
        const double t=angle*3.141592653589793/180.0;
        pts.push_back({.95+r*cos(t),2.40+r*sin(t),.60+3.335*std::clamp((202-angle)/270.,0.,1.)});
    }
    pts.insert(pts.end(),{{.95,1.03,3.935},{.95,-.22,3.935},{1.18,-1.30,3.935},
                          {1.55,-1.85,3.935},{2.65,-2.05,3.935}});
    return pts;
}

int wmain(int argc,wchar_t** argv) try {
    if(argc!=3)return 2;
    D3DApp app;
    City& city=app.mCity;
    Reader terrain(argv[2]);terrain.magic("CITYGRD1");
    const int side=terrain.read<int>();
    const unsigned seed=terrain.read<UINT>();
    const double lat=terrain.read<double>(),lon=terrain.read<double>(),cell=terrain.read<double>();
    std::vector<float> grid(side*side); terrain.bytes(grid.data(),grid.size()*sizeof(float));
    auto natural=[&](double x,double y){
        const double gx=x/cell+side/2,gy=y/cell+side/2;
        const int i=int(gx),j=int(gy);
        if(i<0||j<0||i>=side-1||j>=side-1)throw std::runtime_error("Outside terrain");
        const auto* a=&grid[j*side+i];
        const double u=gx-i,v=gy-j;
        return float(((1-u)*a[0]+u*a[1])*(1-v)+((1-u)*a[side]+u*a[side+1])*v);
    };
    city.Initialize(nullptr,nullptr,nullptr,0,argv[1],seed,DXGI_FORMAT_UNKNOWN,DXGI_FORMAT_UNKNOWN);
    if(city.Latitude()!=lat||city.Longitude()!=lon)throw std::runtime_error("Different terrain anchor");
    std::vector<City::Placement> houses;
    for(const auto& p:city.mPlacements)if(city.mModels[p.model].name=="shell_house")houses.push_back(p);
    const auto& m=city.mModels[houses.at(0).model];
    const auto& walls=authoredHouseWalls;
    for(auto* mesh : {&m.walkTris,&walls}){
        unsigned n; std::cin>>n;
        std::vector<City::Tri> reference(n);
        for(auto& t : reference)for(auto* p:{&t.a,&t.b,&t.c})std::cin>>p->x>>p->y>>p->z;
        if(!std::cin||n!=mesh->size()||memcmp(reference.data(),mesh->data(),n*sizeof(City::Tri)))
            throw std::runtime_error("Collision differs from the native bank");
    }
    printf("Verified %zu floor and %zu wall triangles.\n",m.walkTris.size(),walls.size());
    const auto all=city.mPlacements;
    const double radius=city.Radius();
    const Anchor k=AnchorOf(city);
    bool ok=true;
    int id;
    double x,y;
    while(std::cin>>id>>x>>y){
        const auto pos=houses.at(id).instance.originYaw;
        const double base=pos.z,c=cos(pos.w),s=sin(pos.w);
        auto at=[&](Vec3d p){return Vec3d{pos.x+p.x*c-p.y*s,pos.y+p.x*s+p.y*c,p.z+base};};
        // Keep all models whose rotated bounds can reach the route.
        city.mPlacements.clear();
        for(const auto& p:all){
            const auto& b=city.mModels[p.model];
            const auto& q=p.instance.originYaw;
            if(hypot(q.x-pos.x,q.y-pos.y)<20+1.5*std::max({fabs(b.lo.x),fabs(b.lo.y),fabs(b.hi.x),fabs(b.hi.y)}))
                city.mPlacements.push_back(p);
        }
        Vec3d start={x,y,0},a=at(start);
        if(!city.StreetSurface(a.x,a.y,a.z))throw std::runtime_error("Missing access path");
        start.z=a.z-base;
        auto blocked=[&](Vec3d from,Vec3d to){
            const auto f=at(from);auto t=at(to);
            return city.ResolveMovement(f.x,f.y,t.x,t.y,f.z)&&Length(t-at(to))>.25;
        };
        if(!blocked({-5.2,-2.4,.60},{-5.2,-.8,.60}) ||
           !blocked({-1.55,3.,.60},{-1.55,4.,.60}) ||
           !blocked({.95,4.35,3.935},{.95,2.4,3.935}))
            throw std::runtime_error("Missing closed glazing, island or landing guard");
        printf("House %d at %.3f m, yaw %.3f, access %.3f m. Barrier checks passed.\n",id,base,pos.w,start.z);
        for(double r:{.62,.68,.73})for(bool up:{true,false}){
            auto pts=Route(start,r);
            if(!up)std::reverse(pts.begin(),pts.end());
            auto& w=app.mWalker;w={};
            Vec3d p=at(pts[0]);w.elevation=p.z;
            double change=0,err=0;
            int air=0,hits=0,target=1,frames=0;
            while(target<int(pts.size())){
                const Vec3d goal=at(pts[target]),d=goal-p;
                const double dist=hypot(d.x,d.y);
                if(dist<.10){
                    err=std::max(err,fabs(goal.z-p.z));
                    target++;frames=0;continue;
                }
                if(++frames>240)break;
                app.mWalkPatchCentre=k.up*sqrt(radius*radius-p.x*p.x-p.y*p.y)+k.east*p.x+k.north*p.y;
                const Vec3d vertical=Normalize(app.mWalkPatchCentre);
                app.mWalkFoot=vertical*(radius+w.elevation);
                app.mWalkPatchX=Normalize(Cross({0,1,0},vertical));
                app.mWalkPatchY=Cross(vertical,app.mWalkPatchX);
                constexpr int n=WalkTerrain::Side;
                for(int j=0;j<n;++j)for(int i=0;i<n;++i){
                    const auto q=app.mWalkPatchCentre+app.mWalkPatchX*((i-n/2)*WalkTerrain::Cell)
                               +app.mWalkPatchY*((j-n/2)*WalkTerrain::Cell);
                    app.mWalkTerrain.heights[j*n+i]=natural(Dot(q,k.east),Dot(q,k.north));
                }
                app.ApplyCityWalking();
                w.x=w.y=0;
                const auto move=(k.east*d.x+k.north*d.y)*(1/dist);
                w.Advance(1./60,{Dot(move,app.mWalkPatchX),Dot(move,app.mWalkPatchY)},app.mWalkTerrain);
                Vec3d next=Normalize(app.mWalkPatchCentre+app.mWalkPatchX*w.x+app.mWalkPatchY*w.y);
                const Vec3d wanted=next;
                app.ConstrainCityWalking(next);
                hits+=Length(next-wanted)*radius>1e-6;
                change=std::max(change,fabs(w.elevation-p.z)); air+=!w.grounded;
                p={Dot(next,k.east)*radius,Dot(next,k.north)*radius,w.elevation};
            }
            printf("  r=%.2f %s %d/%zu z=%.3f max-step=%.3f error=%.3f air=%d hits=%d\n",
                   r,up?"up":"down",target,pts.size(),p.z-base,change,err,air,hits);
            if(target!=int(pts.size())||change>.195||err>.22||air||hits)ok=false;
        }
    }
    return ok?0:1;
} catch(const std::exception& e) {
    fprintf(stderr,"Walk probe: %s\n",e.what());
    return 3;
}
"""


def inputs(data, layout):
    for key in ("walk_triangles", "wall_triangles"):
        yield str(len(data[key]))
        for tri in data[key]:
            yield " ".join(str(c) for p in tri for c in p)
    for i, x, y in pick_instances(layout, "shell_house", [0, 10, -1]):
        yield f"{i} {x} {y}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("collision", type=Path)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--layout", type=Path, help="Exact layout of the installed scene")
    args = parser.parse_args()
    mesh = args.collision.read_bytes()
    print("Collision SHA-256", hashlib.sha256(mesh).hexdigest(), flush=True)
    layout = json.loads((args.layout or args.bank/"layout.json").read_text(encoding="utf-8"))
    if hashlib.sha256((args.bank/"scene.bin").read_bytes()).hexdigest() != layout["scene_sha256"]:
        raise ValueError("Mismatched placement file. Pass --layout for this scene.bin.")
    terrain = Path(layout["terrain_source"])
    if hashlib.sha256(terrain.read_bytes()).hexdigest() != layout["terrain_sha256"]:
        raise ValueError("Different terrain")
    with tempfile.TemporaryDirectory(dir=args.scratch) as root:
        exe = compile_probe(Path(root))
        probe = subprocess.run([exe, args.bank, terrain], input="\n".join(inputs(json.loads(mesh), layout)), text=True)
        raise SystemExit(probe.returncode)
