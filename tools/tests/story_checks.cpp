// From the repository root, build as a plain C++14 program. No engine linkage.
#include "../../gameplay/Story.h"
#include "../../MyPlanetEngine/ShuttleEncounter.h"
#include <cassert>
#include <fstream>
#include <iostream>
#include <iterator>

static Story::Script parse(const std::string& data){
    std::istringstream input(data);
    return Story::Read(input,{"transport_ready","departed","beyond_atmosphere","salute_seen","routes_split","landed","delivered"},
                             {"accept","defer","decline"});
}

int main(){
    std::ifstream in("gameplay/stories/releve.story");
    assert(in);
    std::string data((std::istreambuf_iterator<char>(in)),{});
    const auto story=parse(data);
    assert(story.route=="retour_lune");
    Story::Run r;
    r.Begin(story);
    const auto initial=r.revision;
    auto answer=[&](const std::string& choice){return r.Decide(story.id,r.revision,choice);};
    assert(!r.Decide("other",initial,"accept") && !r.Observe("transport_ready"));
    assert(answer("defer") && !r.Decide(story.id,initial,"accept"));
    r.Begin(story,r.Save());
    assert(r.stage=="plus_tard" && !answer("defer") && answer("decline"));
    assert(r.Current().terminal && !answer("accept") && !r.Observe("departed"));
    r.Begin(story,r.Save());
    assert(r.stage=="libre");
    for(const std::string& bad:{"other 1 quai","releve 2 quai","releve 1 demande","releve 1 libre extra","releve"}){
        assert(!r.Begin(story,bad));
        assert(r.stage=="matin");
    }
    assert(r.Begin(story,"releve 1 fin_souvenir"));
    assert(r.stage=="fin" && r.Current().terminal && r.Save()=="releve 1 fin");
    for(int branch=0;branch<5;++branch){
        r.Begin(story);
        assert(answer("accept") && !answer("decline") && !r.Observe("departed"));
        assert(r.Observe("transport_ready") && !r.Observe("transport_ready"));
        assert(!r.Observe("delivered") && r.Observe("departed"));
        assert(!r.Observe("salute_seen") && !r.Observe("routes_split"));
        if(branch){
            assert(r.Observe("beyond_atmosphere") && r.stage=="passage");
            assert(r.Current().choices.empty() && !answer("share") && !answer("continue"));
            if(branch>=3)assert(r.Observe("salute_seen") && r.stage=="salut" && !r.Observe("salute_seen"));
            if(branch==2 || branch==4)assert(r.Observe("routes_split") && r.stage=="traversee" && !r.Observe("salute_seen"));
        }
        Story::Run resumed;
        resumed.Begin(story,r.Save());
        assert(resumed.stage=="quai");
        auto quick=r;
        assert(quick.Observe("delivered") && quick.Current().terminal);
        assert(r.Observe("landed") && !r.Current().terminal);
        assert(r.Observe("departed") && r.Observe("landed") && r.Observe("delivered"));
        assert(r.stage=="fin");
        assert(!r.Observe("delivered") && r.Current().terminal);
        resumed.Begin(story,r.Save());
        assert(resumed.stage==r.stage);
    }
    auto rejects=[&](std::string old,std::string replacement){
        auto bad=data;
        bad.replace(bad.find(old),old.size(),replacement);
        try{parse(bad);assert(false);}catch(const std::runtime_error&){}
    };
    rejects("choice accept quai","choice accept missing");
    rejects("on departed","on invented");
    rejects("choice defer","choice accept");
    rejects("resume quai","resume embarquement");
    rejects("\nend\n","\non delivered libre\n");
    rejects("title","title extra\nversion 1\ntitle");
    rejects("migrate fin_souvenir fin","migrate fin_souvenir salut");
    rejects("migrate fin_souvenir fin","migrate matin fin");
    rejects("story releve","story ../releve");
    const Vec3d ahead={0,0,1},roof={0,1,0};
    assert(ShuttleEncounter::InFrame({-2,4,10},ahead,roof,.57,1.77));
    assert(!ShuttleEncounter::InFrame({-8,0,10},ahead,roof,.57,1.77));
    assert(!ShuttleEncounter::InFrame({0,0,-10},ahead,roof,.57,1.77));
    assert(!ShuttleEncounter::InFrame({-2,4,10},ahead,roof,.10,1.77));
    for(bool looking:{false,true}){
        ShuttleEncounter e;
        e.Begin(ahead,roof,looking ? Vec3d{.4,.7,-.3} : Vec3d{21,-3.2,-27});
        Vec3d ship={3e7,0,1e7};
        assert(e.At(ship).position.z<ship.z);
        double lo=0,hi=0;
        for(int i=0;i<45*60;++i){
            e.Advance(1./60,looking && e.age>8);
            ship=ship+Vec3d{0,0,500};
            const auto pose=e.At(ship);
            const auto delta=pose.position-ship;
            assert(Length(delta)>20);
            assert(std::abs(Dot(pose.up,pose.forward))<1e-8 && std::abs(Length(pose.left)-1)<1e-8);
            if(e.age<e.Split){
                assert(delta.x<0 && Length(delta)<50);
                if(e.age>9)assert(delta.z>0);
                lo=std::min(lo,pose.up.x);
                hi=std::max(hi,pose.up.x);
            }
        }
        assert(lo<-.3 && hi>.3 && e.SawWave()==looking && !e.active);
        assert(Length(e.At(ship).position-ship)>10000);
        assert(Dot(e.At(ship).forward,e.outbound)>.999);
    }
    std::cout<<"PASS: programme graph, visible and missed salute, landing, checkpoints and invalid scripts\n";
}
