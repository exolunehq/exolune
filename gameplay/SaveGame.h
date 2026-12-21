// A manual save holds either an authored checkpoint or a free-play snapshot.
// Positions are body-relative metres. Directions and speed use the inertial axes.
#pragma once
#include "Story.h"
#include <cmath>
#include <iomanip>
#include <limits>
#include <locale>

namespace SaveGame {
constexpr size_t MaxBytes=4096;
struct Vector {
    double x=0,y=0,z=0;
    double squared() const { return x*x+y*y+z*z; }
    bool unit() const { return std::abs(squared()-1.)<1e-5; }
};
inline std::ostream& operator<<(std::ostream& out,const Vector& v){
    return out<<v.x<<' '<<v.y<<' '<<v.z;
}
inline std::istream& operator>>(std::istream& in,Vector& v){
    return in>>v.x>>v.y>>v.z;
}
struct Location {
    int body=-1;
    Vector offset;
    bool valid(unsigned moons) const {
        return body>=-1 && body<int(moons) && offset.squared()>1e8 && offset.squared()<1e28;
    }
};
struct Actuator {
    double position=0;
    int manual=-1;
    bool valid() const { return position>=0 && position<=1 && manual>=-1 && manual<=1; }
};
inline std::ostream& operator<<(std::ostream& out,const Actuator& a){
    return out<<a.position<<' '<<a.manual;
}
inline std::istream& operator>>(std::istream& in,Actuator& a){
    return in>>a.position>>a.manual;
}
struct Snapshot {
    std::string checkpoint; // Exclusive with the rest of the record.
    bool walking=false,parked=false,helmet=false;
    int camera=0; // 0 cockpit, 1 chase, 2 bare
    Location ship,foot;
    Vector forward,up,speed,look,sun;
    double throttle=0;
    bool holding=false,precisionHover=false;
    Actuator hatch,gear,wings,brake;
    bool orbitalSun=false,fixedDate=false,weatherPaused=false;
    double day=0,weather=0,wind=0,rate=1;

    bool valid(unsigned moons) const {
        if(!checkpoint.empty()){
            std::istringstream input(checkpoint);
            std::string id,version,scene,extra;
            return (input>>id>>version>>scene) && !(input>>extra) &&
                Story::Identifier(id) && Story::Identifier(version) && Story::Identifier(scene) &&
                checkpoint==id+" "+version+" "+scene;
        }
        return ship.valid(moons) && camera>=0 && camera<=2 && forward.unit() && up.unit() &&
            std::abs(forward.x*up.x+forward.y*up.y+forward.z*up.z)<1e-5 &&
            speed.squared()<1e18 && (!parked || speed.squared()<.04) && throttle>=0 && throttle<=30 &&
            hatch.valid() && gear.valid() && wings.valid() && brake.valid() &&
            (!parked || gear.position==1) && rate>0 && rate<=100 &&
            (!walking || (parked && foot.valid(moons) && look.unit())) &&
            sun.unit() && day>=0 && day<365 && std::abs(weather)<1e12 && std::abs(wind)<1e12;
    }
};

// Detect accidental file damage, including a changed digit in a valid position.
inline uint32_t Checksum(const std::string& data){
    uint32_t value=2166136261u;
    for(unsigned char c:data)value=(value^c)*16777619u;
    return value;
}
inline std::string Write(const Snapshot& g,uint32_t seed,unsigned moons){
    if(!g.valid(moons))return {};
    std::ostringstream s;
    s.imbue(std::locale::classic());
    s<<std::setprecision(std::numeric_limits<double>::max_digits10)<<"EXOLUNE 1 "<<seed<<' ';
    if(!g.checkpoint.empty())s<<"day "<<g.checkpoint;
    else {
        s<<"free "<<g.walking<<' '<<g.parked<<' '<<g.helmet<<' '<<g.camera<<'\n'
         <<g.ship.body<<' '<<g.ship.offset<<' '<<g.forward<<' '<<g.up<<' '<<g.speed<<'\n'
         <<g.throttle<<' '<<g.holding<<' '<<g.precisionHover<<' '
         <<g.hatch<<' '<<g.gear<<' '<<g.wings<<' '<<g.brake<<'\n';
        if(g.walking)s<<g.foot.body<<' '<<g.foot.offset<<' '<<g.look<<'\n';
        s<<g.sun<<' '<<g.day<<' '<<g.weather<<' '<<g.wind<<' '<<g.rate<<' '
         <<g.orbitalSun<<' '<<g.fixedDate<<' '<<g.weatherPaused;
    }
    const auto data=s.str();
    return data+"\n"+std::to_string(Checksum(data))+"\n";
}
inline bool Read(const std::string& text,uint32_t seed,unsigned moons,Snapshot& result){
    if(text.empty() || text.size()>MaxBytes || text.back()!='\n')return false;
    const auto sep=text.rfind('\n',text.size()-2);
    if(sep==std::string::npos)return false;
    const auto data=text.substr(0,sep);
    if(text.substr(sep+1)!=std::to_string(Checksum(data))+"\n")return false;
    std::istringstream in(data);
    in.imbue(std::locale::classic());
    std::string magic,version,kind,extra;
    uint32_t world=0;
    if(!(in>>magic>>version>>world>>kind) || magic!="EXOLUNE" || version!="1" || world!=seed)return false;
    Snapshot g;
    if(kind=="day"){
        if(!std::getline(in>>std::ws,g.checkpoint) || g.checkpoint.empty())return false;
    }else if(kind=="free"){
        if(!(in>>g.walking>>g.parked>>g.helmet>>g.camera
               >>g.ship.body>>g.ship.offset>>g.forward>>g.up>>g.speed
               >>g.throttle>>g.holding>>g.precisionHover>>g.hatch>>g.gear>>g.wings>>g.brake))return false;
        if(g.walking && !(in>>g.foot.body>>g.foot.offset>>g.look))return false;
        if(!(in>>g.sun>>g.day>>g.weather>>g.wind>>g.rate>>g.orbitalSun>>g.fixedDate>>g.weatherPaused))return false;
    }else return false;
    if(in>>extra || !g.valid(moons))return false;
    result=std::move(g);
    return true;
}
}
