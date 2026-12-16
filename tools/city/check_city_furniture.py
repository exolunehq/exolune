"""Check grounded seating, approach clearance and contact on a cooked bank."""
import argparse
from pathlib import Path
import subprocess
import tempfile
from check_batch_walk import PREFIX, ROOT, compile_cpu_probe

CHECK = r"""
#include "SeatMotion.h"

int wmain(int argc, wchar_t** argv) {
    if(argc!=2&&argc!=3)return 2;
    const std::wstring folder=argv[1];
    Reader scene(folder+L"\\scene.bin");
    scene.magic("CITYSCN1");scene.read<UINT>();
    City city;
    city.Initialize(nullptr,nullptr,nullptr,0,folder,scene.read<UINT>(),DXGI_FORMAT_UNKNOWN,DXGI_FORMAT_UNKNOWN);
    std::vector<float> roof(2*City::RoofCount);
    city.mMappedRoof=roof.data();
    for(UINT k=0;k<city.mContactShapes.size();++k)for(const auto& seat:city.mContactShapes[k].seats){
        for(const auto& p:city.mModels[k].props){
            if(city.mModels[p.model].name.rfind("prop_garden_",0)==0&&
               std::hypot(p.pos.x-seat.x,p.pos.y-seat.y)<.30f){
                std::cerr<<"Seat overlaps a planter on "<<city.mModels[k].name<<"\n";
                return 9;
            }
        }
    }
    if(argc==3){
        Reader crowd(argv[2]);
        crowd.magic("CHRPLC1\0");
        const auto version=crowd.read<UINT>();
        if(version!=1&&version!=2)return 11;
        if(fabs(crowd.read<double>()-city.Latitude())>1e-7||
           fabs(crowd.read<double>()-city.Longitude())>1e-7)return 12;
        crowd.read<float>();
        const UINT records=crowd.read<UINT>();
        if(version==2)for(UINT n=crowd.read<UINT>();n;--n)crowd.read<float>();
        std::vector<XMFLOAT3> occupied;
        std::vector<std::vector<XMFLOAT3>> paths;
        UINT requested=0;
        for(UINT n=0;n<records;++n){
            crowd.read<UINT>();
            const auto clip=crowd.read<UINT>();
            for(int i=0;i<6;++i)crowd.read<float>();
            const auto count=crowd.read<UINT>();
            crowd.read<float>();
            if(clip!=3&&clip!=4){
                auto& path=paths.emplace_back();
                for(UINT i=0;i<count;++i)path.push_back(crowd.read<XMFLOAT3>());
                continue;
            }
            if(count!=1)return 17;
            {
                const auto hint=crowd.read<XMFLOAT3>();
                ++requested;
                const auto pose=city.ReserveBench(hint);
                if(!pose.found)continue;
                const auto& p=pose.contact;
                if(fabs(p.z-pose.ground-.46)>.002||fabs(pose.ground-hint.z)>1)return 13;
                for(const auto& q:occupied)if(std::hypot(p.x-q.x,p.y-q.y)<.56)return 14;
                occupied.push_back(p);
                printf("NPC %u at %.3f %.3f %.3f facing %.3f %.3f\n",n,p.x,p.y,p.z,pose.forward.x,pose.forward.y);
                auto q=city.FindSeat(p.x+pose.forward.x,p.y+pose.forward.y,pose.ground,
                                     {-pose.forward.x,-pose.forward.y,0});
                if(q.found&&std::hypot(q.eye.x-p.x,q.eye.y-p.y)<.1)return 15;
            }
        }
        bool clear=true;
        for(auto& path:paths){
            const auto start=path.front();
            if(!city.FitCrowdPath(path)){
                std::cerr<<"Blocked crowd path "<<start.x<<" "<<start.y<<" size "<<path.size()<<"\n";
                clear=false;continue;
            }
            if(path.front().x!=start.x||path.front().y!=start.y)
                printf("Moved crowd %.2f %.2f -> %.2f %.2f\n",start.x,start.y,path.front().x,path.front().y);
            for(size_t i=0;i<path.size();++i){
                const auto& a=path[i];
                const auto& b=path[(i+1)%path.size()];
                double x=b.x,y=b.y;
                if(city.ResolveMovement(a.x,a.y,x,y,a.z))return 18;
                for(UINT index:city.FurnitureAt(a.x,a.y))
                    if(city.FurnitureDistance(city.mSolids[index],a.x,a.y,a.z)<.21*.21)return 19;
            }
        }
        if(!clear)return 20;
        std::cout<<paths.size()<<" clear standing positions and walking loops.\n";
        if(city.ReserveBench({1e7f,1e7f,0}).found||occupied.empty())return 16;
        std::cout<<occupied.size()<<" real seats for "<<requested<<" requests, no duplicate poses.\n";
    }
    std::vector<int> seen(city.mModels.size());
    UINT found=0;
    for(UINT i=0;i<city.mSolids.size();++i){
        const auto& a=city.mSolids[i];const auto& model=city.mModels[a.model];
        const auto& shape=city.mContactShapes[a.model];
        if(shape.seats.empty()||seen[a.model]>=4)continue;
        for(const auto& seat:shape.seats){
            const double x=a.x+a.scale*(seat.x*a.c-seat.y*a.s),y=a.y+a.scale*(seat.x*a.s+seat.y*a.c);
            const auto pose=city.SeatAt(a,seat);
            const double fx=pose.forward.x,fy=pose.forward.y;
            if(fabs(std::hypot(fx,fy)-1.)>1e-5)return 21;
            bool ok=false;
            for(double angle:{0.,.67,-.67,1.35,-1.35}){
                const double dx=fx*cos(angle)-fy*sin(angle),dy=fy*cos(angle)+fx*sin(angle);
                const double u=x+dx*1.13,v=y+dy*1.13;
                double z=0;
                if(!city.Surface(u,v,a.z,z,.27)||fabs(z-a.z)>.26)continue;
                double tx=u,ty=v;
                if(city.ResolveMovement(u,v,tx,ty,z))continue;
                const XMFLOAT3 look={float(-dx),float(-dy),0};
                const auto q=city.FindSeat(u,v,z,look);
                if(!q.found||std::hypot(q.eye.x-x,q.eye.y-y)>.025)continue;
                if(fabs(q.eye.z-a.z-seat.z*a.scale-.785)>.002||fabs(q.eye.z-q.contact.z-.785)>.002)return 10;
                // The walker's head is above the cushion, never on a different floor.
                if(q.eye.z<z+.84||q.eye.z>z+1.55||city.FindSeat(u,v,z,{0,0,1}).found)return 3;
                tx=x;ty=y;
                if(!city.ResolveMovement(u,v,tx,ty,z)||std::hypot(tx-x,ty-y)<.15)return 4;
                if(city.FurnitureDistance(a,x,y,a.z+2.6)<.28*.28)return 5;
                FootContact contact;
                if(!city.Footing(u,v,z,contact))return 6;
                printf("%s %.4f %.4f %.4f -> %.4f %.4f %.4f\n",model.name.c_str(),u,v,z,q.eye.x,q.eye.y,q.eye.z);
                ++seen[a.model];++found;ok=true;break;
            }
            if(ok)break;
        }
    }
    for(UINT k=0;k<city.mModels.size();++k)if(!city.mContactShapes[k].seats.empty()&&!seen[k]){
        std::cerr<<"No usable seat for "<<city.mModels[k].name<<"\n";
        return 7;
    }
    std::cout<<found<<" seated approaches with collision, support and return space. "<<city.mSolids.size()<<" solids.\n";
    int id,action,weather;
    double x,y,z,fx,fy;
    bool valid=true;
    while(std::cin>>id>>x>>y>>z>>fx>>fy>>action>>weather){
        double floor=z-1.68;
        const bool support=city.Surface(x,y,floor,floor,.6);
        const XMFLOAT3 look={float(fx),float(fy),0};
        const auto seat=city.FindSeat(x,y,floor,look);
        const double bend=(x*x+y*y)/(2*city.Radius());
        const auto door=city.FindDoor({float(x),float(y),float(floor+1.68-bend)},look);
        const int actual=door.found?2:seat.found?1:0;
        const auto cover=city.UpdateWeather({float(x),float(y),float(floor+1.68)},1.f);
        printf("F%d city support %d floor %.3f action %d target %.3f %.3f roof %.2f room %.2f\n",
               id,support,floor,actual,seat.eye.x,seat.eye.y,cover.x,cover.y);
        if(weather&&((id==8&&cover.x>.15f)||(id>=9&&cover.x<.85f)||(id>=10&&cover.y<.5f)))valid=false;
        if(action!=0&&(!support||action!=actual))valid=false;
        if(!weather && action==1 && seat.found){
            // Exercise the same front approach and optional armrest turn
            // as the live interaction, with the original chair solid.
            auto clear=[&](Vec3d a,Vec3d b){
                double tx=b.x,ty=b.y;
                if(city.ResolveMovement(a.x,a.y,tx,ty,floor))return false;
                const int count=std::max(1,int(std::ceil(Length(b-a)/.20)));
                for(int i=1;i<=count;++i){
                    const Vec3d p=a+(b-a)*(double(i)/count);
                    double z;
                    if(!city.Surface(p.x,p.y,floor,z,.27)||std::abs(z-floor)>.26)return false;
                }
                return true;
            };
            Vec3d corner,front;
            if(!SeatMotion::Fit({x,y,0},{seat.contact.x,seat.contact.y,0},
                                {seat.forward.x,seat.forward.y,0},clear,corner,front) ||
               !clear(front,corner)||!clear(corner,{x,y,0})){
                std::cerr<<"F"<<id<<" no clear seated round trip\n";
                valid=false;
            }
            for(float side:{-.15f,.15f}){
                const double bx=seat.contact.x+.60*seat.forward.x-side*seat.forward.y;
                const double by=seat.contact.y+.60*seat.forward.y+side*seat.forward.x;
                for(UINT i:city.FurnitureAt(bx,by)){
                    const auto& item=city.mSolids[i];
                    if(city.FurnitureDistance(item,bx,by,floor)<.065*.065){
                        std::cerr<<"F"<<id<<" shin in "<<city.mModels[item.model].name<<"\n";
                        valid=false;
                    }
                }
            }
        }
        for(UINT index:city.FurnitureAt(x,y)){
            const auto& item=city.mSolids[index];
            if(city.FurnitureDistance(item,x,y,floor)<.21*.21){
                std::cerr<<"F"<<id<<" starts inside "<<city.mModels[item.model].name<<"\n";
                valid=false;
            }
        }
        double tx=x,ty=y;
        if(city.ResolveMovement(x,y,tx,ty,floor)){
            std::cerr<<"F"<<id<<" starts in a collision volume\n";
            valid=false;
        }
    }
    return valid&&found?0:8;
}
"""


def check_parent(parent, bank):
    """Compare every byte except the per-model prop lists, including proxies and all five levels."""
    import hashlib
    import json
    import struct

    def geometry(path):
        result = hashlib.sha256()
        with (path / "library.bin").open("rb") as stream:
            def keep(count):
                data = stream.read(count)
                if len(data)!=count:
                    raise ValueError("Incomplete city library")
                result.update(data)
                return data
            magic, version, count, materials, vertices, indices = struct.unpack("<8s5I",keep(28))
            if magic!=b"CITYLIB1" or version!=5:
                raise ValueError("Expected CITYLIB1 version 5")
            for _ in range(count):
                levels = struct.unpack("<6fI",keep(92)[64:])[-1]
                keep(16*levels)
                walk,walls = struct.unpack("<2I",keep(8))
                keep(36*(walk+walls))
                props, = struct.unpack("<I",stream.read(4))
                stream.seek(36*props,1)
            remaining = 48*(materials+vertices)+4*indices
            while remaining:
                remaining -= len(keep(min(remaining,4*1024*1024)))
            if stream.read(1):
                raise ValueError("Unexpected trailing city data")
        return result.hexdigest()

    def sha(path):
        with path.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()
    library = json.loads((bank/"library.json").read_text(encoding="utf-8"))
    layout = json.loads((bank/"layout.json").read_text(encoding="utf-8"))
    if (sha(parent/"library.bin")!=library["seating"]["parent_sha256"] or
            sha(bank/"library.bin")!=library["library_sha256"] or
            library["library_sha256"]!=layout["library_sha256"] or
            sha(Path(__file__).with_name("seat_groups.py"))!=library["seating"]["pass_sha256"]):
        raise ValueError("Broken parent, recipe or layout provenance")
    if geometry(parent)!=geometry(bank) or sha(parent/"doors.bin")!=sha(bank/"doors.bin"):
        raise ValueError("Geometry, contacts, materials or door data changed")
    print("Parent geometry, LODs, contacts, materials and doors preserved.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--route", type=Path, help="Check walking spawns on the immersion route")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--body-route", action="store_true", help="Check free and seated player views without the weather sequence")
    mode.add_argument("--seating-route", action="store_true", help="Require a reachable seat on every walking or seated row")
    parser.add_argument("--actors", type=Path, help="Check static sit requests against CHRPLC1 placements.bin")
    parser.add_argument("--parent", type=Path, help="Compare the original furnished library")
    args = parser.parse_args()
    if args.parent:
        check_parent(args.parent, args.bank)
    checks = []
    if args.route:
        import json
        import math
        lat,lon = json.loads((args.bank / "layout.json").read_text(encoding="utf-8"))["anchor"]
        for n,row in enumerate(args.route.read_text(encoding="utf-8-sig").splitlines(),1):
            values = row.split("|")[1].split()
            if "marche" not in values and "assis" not in values:
                continue
            z,a,b,_,heading = map(float,values[:5])
            x = math.radians(b-lon)*6378000*math.cos(math.radians(lat))
            y = math.radians(a-lat)*6378000
            heading = math.radians(heading)
            if args.body_route or args.seating_route:
                action = int(args.seating_route or "assis" in values)
            else:
                action = {5:1,6:1,7:1,9:2,11:1}.get(n,0)
            checks.append(f"{n} {x} {y} {z} {math.sin(heading)} {math.cos(heading)} {action} {int(not (args.body_route or args.seating_route))}")
    city = (ROOT / "MyPlanetEngine/City.cpp").read_text(encoding="utf-8-sig")
    source = (
        PREFIX + "#include <algorithm>\n"
        + city[city.index("using namespace DirectX;"):city.index("    if(rv&&ri){")]
        + city[city.index("    mPads.clear()"):city.index("    mCorridorInfo=")]
        + city[city.index("    mBoundsLo={"):city.index("    mCapacity=")]
        + city[city.index("    mRoadCells.resize("):city.index("void City::Update(")]
        + city[city.index("double City::Grade("):city.index("void City::SaveStats(")]
        + CHECK
    )
    with tempfile.TemporaryDirectory() as work:
        probe = compile_cpu_probe(Path(work), source)
        command = [probe, args.bank.resolve()]
        if args.actors:
            command.append(args.actors.resolve())
        subprocess.run(command, input="\n".join(checks), text=True, check=True)


if __name__ == "__main__":
    main()
