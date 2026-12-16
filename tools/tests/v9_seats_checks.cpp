// Run from the worktree root. No graphics device or character bank required.
#include "../../MyPlanetEngine/V9Seats.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

using V9Cabin::Deck;
using V9Cabin::SeatY;
static const Vec3d Up{0,0,1},Forward{0,-1,0};

static void Check(bool ok,const char* why) {
    if(ok)return;
    std::fprintf(stderr,"V9 seats: %s\n",why);
    std::exit(1);
}

struct Triangle {
    Vec3d a,u,v;
    unsigned material;
    double Hit(Vec3d origin,Vec3d direction) const {
        const auto h=Cross(direction,v);
        const double det=Dot(u,h);
        if(std::abs(det)<1.e-12)return 1.e9;
        const auto d=origin-a,q=Cross(d,u);
        const double s=Dot(d,h)/det,t=Dot(direction,q)/det;
        if(s< -1.e-7 || t< -1.e-7 || s+t>1.0000001)return 1.e9;
        return Dot(v,q)/det;
    }
};

// Read the same VSX4 vertex, index and draw ranges that carry the upholstery,
// armrests and shell. A missing or changed pack must not look like a pass.
static std::vector<Triangle> ReadCabin() {
    std::ifstream in("assets/vaisseau/navette/vaisseau.vsx",std::ios::binary);
    uint32_t h[7]={};
    in.read((char*)h,sizeof(h));
    Check(in.good() && h[0]==0x31585356 && h[1]==4,"expected the packed VSX4 navette");
    struct Vertex { float values[15]; };
    struct Draw { uint32_t start,count,material; };
    std::vector<Vertex> vertices(h[2]);
    std::vector<uint32_t> indices(h[3]);
    std::vector<Draw> draws(h[4]);
    auto read=[&](auto& v){
        in.read((char*)v.data(),v.size()*sizeof(v[0]));
        Check(in.good(),"truncated mesh");
    };
    read(vertices);read(indices);read(draws);
    auto point=[&](uint32_t i){
        Check(indices[i]<vertices.size(),"bad vertex index");
        const auto v=vertices[indices[i]].values;
        return Vec3d{v[0],v[1],v[2]};
    };
    std::vector<Triangle> result;
    for(const auto& d:draws){
        Check(d.count%3==0 && size_t(d.start)+d.count<=indices.size(),"bad draw range");
        for(uint32_t i=d.start;i<d.start+d.count;i+=3){
            const auto a=point(i),b=point(i+1),c=point(i+2);
            if(std::min({a.y,b.y,c.y})>-.35 || std::max({a.y,b.y,c.y})< -3.95 ||
               std::min({a.x,b.x,c.x})>1. || std::max({a.x,b.x,c.x})< -1.)continue;
            result.push_back({a,b-a,c-a,d.material});
        }
    }
    return result;
}

static void Manifest() {
    std::ifstream in("assets/banks/personnages/sequences/shuttle_boarding.txt");
    std::string line;
    unsigned mask=0;
    while(std::getline(in,line)){
        if(line.find("ACTOR ")!=0)continue;
        std::istringstream finalPoint(line.substr(line.rfind(';')+1));
        Vec3d p{};
        Check(bool(finalPoint>>p.x>>p.y>>p.z),"invalid seat waypoint");
        const auto bit=V9Seats::MaskAt(p);
        if(std::abs(p.x)<.1)Check(!bit,"pilot reserved a passenger place");
        else Check(bit && !(bit&mask),"unknown or duplicate passenger place");
        mask|=bit;
    }
    Check(mask==V9Seats::All,"expected a full passenger manifest");
}

static void SeatChecks(const std::vector<Triangle>& cabin,int id) {
    const auto seat=V9Seats::Get(id);
    const double y=SeatY[id/2];
    const Vec3d start{0,y,Deck};
    const Vec3d across{seat.base.x,0,0};
    Check(V9Seats::Find(start,across)==id,"select by row and side");
    Check(V9Seats::Find(start,across,1u<<id)<0,"do not redirect a reserved seat");
    Check(V9Seats::Find(start,across,V9Seats::All^(1u<<id))==id,"last free seat");
    Check(V9Seats::Find(start,Forward)<0 && V9Seats::Find(start,Up)<0,"require a glance at a chair");
    Check(V9Seats::Find(seat.base,across)<0 && V9Seats::Find(start-Up,across)<0,"aisle and floor only");
    Check(V9Seats::MaskAt(seat.base)==(1u<<id),"chair identity");
    const auto corner=V9Cabin::Sample(seat.corner.x,seat.corner.y,V9Cabin::Ground,false,0.);
    Check(corner.support && !corner.blocked && corner.inside,"standing turn in the aisle");

    double pad=0.,arm=1.e9;
    std::vector<Triangle> shell;
    for(const auto& t:cabin){
        if(t.material==33){
            const double h=t.Hit(seat.base,Up);
            if(h>.3 && h<.53)pad=std::max(pad,h);
        }
        if(t.material==34 && std::abs(t.a.y-y)<.34 && t.a.x*seat.base.x>0)
            arm=std::min({arm,t.a.y,t.a.y+t.u.y,t.a.y+t.v.y});
        if(std::max({t.a.z,t.a.z+t.u.z,t.a.z+t.v.z})<-.22 ||
           std::min({t.a.z,t.a.z+t.u.z,t.a.z+t.v.z})>.52 ||
           std::min({t.a.y,t.a.y+t.u.y,t.a.y+t.v.y})>y+.38 ||
           std::max({t.a.y,t.a.y+t.u.y,t.a.y+t.v.y})<y-.60)continue;
        shell.push_back(t);
    }
    Check(std::abs(pad-seat.cushion)<.005,"contact within 5 mm of the actual pad");
    Check(arm<y && seat.approach.y<arm-.07 && seat.corner.y==seat.approach.y,
          "sidestep ahead of the arm");
    for(double offset:{-.25,.23}){
        const auto origin=start+Vec3d{-.08,offset,0};
        const auto aim=Normalize(start+across-origin-Up*.8);
        Check(V9Seats::Find(origin,aim)==id,"diagonal selection");
        const auto yaw=std::atan2(Dot(Cross(aim,Forward),Up),Dot(aim,Forward));
        const SeatMotion::Path path(origin,seat.corner,seat.approach,yaw);
        const auto pitch=SeatMotion::Pitch(aim,Up);
        auto look=aim;
        double phase=0.;
        int count=0;
        for(bool enter:{true,false}){
            do {
                const auto before=path.Sample(phase);
                phase=path.Advance(phase,1./60.,enter);
                const auto after=path.Sample(phase);
                if(enter || before.load>0)
                    look=SeatMotion::Look(look,Up,Forward,yaw,pitch,before,after,enter,0.,0.);
                PlayerBodyFrame f;
                f.up=Up;f.look=look;f.seatBase=seat.base;
                f.seatForward=Forward;f.cushion=seat.cushion;
                V9Seats::Body(f,after);
                Check(f.seat==after.load && Length(f.foot-after.feet)<1.e-7,"camera and body share the path");
                if(f.seat>0)Check(Dot(f.look,Forward)>.999 && f.bootReach<.03,"knees and boots face forward");
                for(auto gaze:{look,Normalize(Forward-Up*5.)}){
                    const auto eye=V9Seats::Eye(after,Up,Forward,seat.eye,Walker::Eye,gaze,true);
                    for(const auto& t:shell)Check(std::abs(t.Hit(eye,Forward))>.025,"camera intersects the next row");
                }
                Check(++count<360,"bounded entry and exit");
            }while(phase!=(enter?1.:0.));
            const auto p=path.Sample(phase);
            const auto eye=V9Seats::Eye(p,Up,Forward,seat.eye,Walker::Eye,look,true);
            if(enter){
                Check(Length(eye-seat.eye)<1.e-7 && std::abs(eye.z-Deck-1.222)<.001,
                      "settle at seated eye height");
                for(double sign:{-1.,1.}){
                    const auto limit=SeatMotion::Look(look,Up,Forward,yaw,pitch,p,p,true,sign*12.,10.);
                    Check(Dot(limit,Forward)>0. && Dot(limit,Up)>-.985,"neck stops at extreme inputs");
                }
            }else{
                Check(Length(p.feet-origin)<1.e-7 && Length(eye-origin-Up*Walker::Eye)<1.e-7,
                      "recover the original capsule in the aisle");
            }
        }
        auto partial=path.Advance(.64,.02,false);
        for(int i=0;i<180 && partial>0;++i)partial=path.Advance(partial,1./60.,false);
        Check(partial==0. && Length(path.Sample(partial).feet-origin)<1.e-7,"cancel safely");
    }
}

int main() {
    const auto cabin=ReadCabin();
    Manifest();
    for(int i=0;i<V9Seats::Count;++i)SeatChecks(cabin,i);
    std::puts("V9 passenger seats passed (VSX, manifest, aisle, camera and body).");
}
