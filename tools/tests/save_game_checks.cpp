// No engine, no profile access. Only the authored script and in-memory records.
#include "../../gameplay/SaveGame.h"
#include <fstream>
#include <iostream>

using namespace SaveGame;

namespace {
constexpr uint32_t world=3391916365u;
constexpr unsigned moons=3;
#define Check(value) do { if(!(value)){ std::cerr<<"Line "<<__LINE__<<" failed: " #value "\n"; return 1; } } while(false)

std::string Record(const std::string& data){
    return data+"\n"+std::to_string(Checksum(data))+"\n";
}
}

int wmain(int argc,wchar_t** argv){
    Check(argc==2);
    std::ifstream story(argv[1],std::ios::binary);
    Check(story.good());
    const auto script=Story::Read(story,{"transport_ready","departed","beyond_atmosphere","salute_seen","routes_split","landed","delivered"},
                                        {"accept","defer","decline"});
    Story::Run mission;
    mission.Begin(script);
    Check(mission.Decide("releve",mission.revision,"accept"));
    Check(mission.Observe("transport_ready") && mission.Observe("departed"));
    Snapshot day,result;
    day.checkpoint=mission.Save();
    const auto bookmark=Write(day,world,moons);
    Check(Read(bookmark,world,moons,result));
    mission.Begin(script,result.checkpoint);
    Check(mission.stage=="quai" && mission.Save()==day.checkpoint);
    day.checkpoint="releve 1 fin_souvenir";
    Check(Read(Write(day,world,moons),world,moons,result));
    Check(mission.Begin(script,result.checkpoint) && mission.Save()=="releve 1 fin");
    Check(!mission.Begin(script,"releve 1 passage"));
    day.checkpoint="releve 1 quai extra";
    Check(Write(day,world,moons).empty());
    day.checkpoint="releve 1\nquai";
    Check(Write(day,world,moons).empty());

    Snapshot g;
    g.ship={-1,{7028000.123456789,12.987654321,.000013}};
    g.forward={0,.6,.8};g.up={1,0,0};g.sun={0,0,1};
    g.speed={-134.456789012345,1560.535,300.2};
    g.gear={.25,1};g.wings={.75,0};g.throttle=13.625;g.camera=1;g.rate=5;
    g.day=364.9993;g.weather=23141.332;g.wind=402.006;
    g.fixedDate=true;g.orbitalSun=true;g.weatherPaused=true;
    const auto flight=Write(g,world,moons);
    Check(Read(flight,world,moons,result));
    Check(result.checkpoint.empty() && !result.walking && !result.parked && result.camera==1);
    Check(result.ship.offset.x==g.ship.offset.x && result.ship.offset.z==g.ship.offset.z);
    Check(result.speed.x==g.speed.x && result.gear.position==.25 && result.throttle==g.throttle);
    Check(result.gear.manual==1 && result.wings.manual==0 && result.rate==5);
    Check(result.orbitalSun && result.fixedDate && result.weatherPaused && result.day==g.day);
    Check(Write(result,world,moons)==flight);

    g.holding=g.precisionHover=true;g.speed={};
    Check(Read(Write(g,world,moons),world,moons,result) && result.holding && result.precisionHover);
    g.parked=true;g.speed={50,0,0};g.gear={1,-1};
    Check(Write(g,world,moons).empty());
    g.speed={};g.hatch={1,-1};g.throttle=0;g.camera=0;g.holding=g.precisionHover=false;
    g.ship.offset={6378563.123456789,.3,-.2};
    Check(Read(Write(g,world,moons),world,moons,result));
    Check(result.parked && !result.walking && result.hatch.position==1 && result.speed.squared()==0);
    g.walking=g.helmet=true;g.foot={0,{.375,1800001.111222333,-.064}};g.look={0,0,-1};
    const auto walk=Write(g,world,moons);
    Check(Read(walk,world,moons,result));
    Check(result.walking && result.helmet && result.ship.body==-1 && result.foot.body==0);
    Check(result.foot.offset.y==g.foot.offset.y && result.look.z==-1 && Write(result,world,moons)==walk);

    // Every failed load leaves the current session intact.
    Check(!Read(walk,world+1,moons,result));
    Check(!Read(walk,world,0,result));
    for(size_t n=0;n<walk.size();++n)Check(!Read(walk.substr(0,n),world,moons,result));
    std::string damaged=walk;
    damaged[damaged.find("6378563")]='5';
    Check(!Read(damaged,world,moons,result));
    Check(!Read(std::string(MaxBytes,' ')+bookmark,world,moons,result));
    const auto seed=std::to_string(world);
    Check(!Read(Record("EXOLUNE 2 "+seed+" day releve 1 quai"),world,moons,result));
    Check(!Read(Record("EXOLUNE 1 "+seed+" day releve 1 ../"),world,moons,result));
    Check(!Read(Record("EXOLUNE 1 "+seed+" free 1 1 1"),world,moons,result));
    Check(Write(result,world,moons)==walk);
    g.parked=false;
    Check(Write(g,world,moons).empty());
    g=result;g.camera=3;
    Check(Write(g,world,moons).empty());
    g=result;g.gear.manual=2;
    Check(Write(g,world,moons).empty());
    g=result;g.gear.position=0;
    Check(Write(g,world,moons).empty());
    g=result;g.sun.x=std::numeric_limits<double>::quiet_NaN();
    Check(Write(g,world,moons).empty());
    g=result;g.ship.offset.x=std::numeric_limits<double>::infinity();
    Check(Write(g,world,moons).empty());
    g=result;g.up=g.forward;
    Check(Write(g,world,moons).empty());
    std::cout<<"Save game checks passed: La releve, V9 in flight and parked, walking, corruption, compatibility.\n";
    return 0;
}
