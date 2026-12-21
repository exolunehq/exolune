// From the repository root, build as a plain C++14 program. No engine linkage.
#include "../../gameplay/Story.h"
#include <cassert>
#include <fstream>
#include <iostream>
#include <iterator>

static Story::Script parse(const std::string& data){
    std::istringstream input(data);
    return Story::Read(input,{"transport_ready","departed","beyond_atmosphere","home_in_view","landed","delivered"},
                             {"accept","defer","decline","share","continue"});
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
        r.Begin(story,bad);
        assert(r.stage=="matin");
    }
    for(int branch=0;branch<6;++branch){
        r.Begin(story);
        assert(answer("accept") && !answer("decline") && !r.Observe("departed"));
        assert(r.Observe("transport_ready") && !r.Observe("transport_ready"));
        assert(!r.Observe("delivered") && r.Observe("departed"));
        if(branch){
            assert(r.Observe("beyond_atmosphere"));
            assert(!r.Observe("home_in_view"));
            if(branch==2)assert(answer("continue"));
            if(branch>=3)assert(answer("share"));
            if(branch==4)assert(answer("continue") && !r.Observe("home_in_view"));
            if(branch==5)assert(r.Observe("home_in_view") && !r.Observe("home_in_view"));
        }
        Story::Run resumed;
        resumed.Begin(story,r.Save());
        assert(resumed.stage=="quai");
        auto quick=r;
        assert(quick.Observe("delivered") && quick.Current().terminal);
        assert(r.Observe("landed") && !r.Current().terminal);
        assert(r.Observe("departed") && r.Observe("landed") && r.Observe("delivered"));
        assert(r.stage==(branch==5?"fin_souvenir":"fin"));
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
    rejects("story releve","story ../releve");
    std::cout<<"PASS: programme graph, six routes, stale choices, checkpoints and invalid scripts\n";
}
