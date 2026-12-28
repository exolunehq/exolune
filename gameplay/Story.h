// An authored graph of facts and player decisions. No platform, simulation,
// wall clock, provider, rendering or filesystem dependencies.
#pragma once
#include <algorithm>
#include <cstdint>
#include <istream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace Story {
inline bool Identifier(const std::string& value) {
    return !value.empty() && value.size()<=48 && value.find_first_not_of("abcdefghijklmnopqrstuvwxyz_0123456789")==std::string::npos;
}
struct Choice { std::string id, target, label; };
struct Scene {
    std::string line, objective, notice, resume;
    std::vector<Choice> choices;
    std::map<std::string,std::string> facts;
    bool terminal=false;
};
struct Script {
    std::string id, version, title, route, start;
    std::map<std::string,Scene> scenes;
    std::map<std::string,std::string> checkpoints;
};

// The host supplies the vocabulary. A story may select a known route and
// listen to facts. It cannot execute engine commands or write world state.
inline Script Read(std::istream& input,const std::set<std::string>& facts,const std::set<std::string>& choices) {
    Script out;
    Scene* scene=nullptr;
    unsigned number=0;
    auto require=[&](bool ok,const char* why) {
        if(!ok)throw std::runtime_error("story line "+std::to_string(number)+" - "+why);
    };
    for(std::string line;std::getline(input,line);) {
        ++number;
        require(number<=1024 && line.size()<=1024,"size limit");
        if(number==1 && line.compare(0,3,"\xef\xbb\xbf")==0)line.erase(0,3);
        if(!line.empty() && line.back()=='\r')line.pop_back();
        require(std::none_of(line.begin(),line.end(),[](unsigned char c){return c<32;}),"control character");
        std::istringstream row(line);
        std::string key;
        if(!(row>>key) || key.front()=='#')continue;
        auto token=[&]() {
            std::string name;
            row>>name;
            require(Identifier(name),"identifier");
            return name;
        };
        auto text=[&]() {
            std::string value;
            std::getline(row>>std::ws,value);
            require(!value.empty(),"empty text");
            return value;
        };
        auto put=[&](std::string& field,bool prose=false) {
            require(field.empty(),"duplicate field");
            field=prose?text():token();
        };
        if(key=="scene") {
            const auto name=token();
            require(!out.scenes.count(name),"duplicate scene");
            scene=&out.scenes[name];
        } else if(!scene) {
            if(key=="story")put(out.id);
            else if(key=="version")put(out.version);
            else if(key=="title")put(out.title,true);
            else if(key=="route")put(out.route);
            else if(key=="start")put(out.start);
            else if(key=="migrate"){
                const auto old=token();
                require(out.checkpoints.emplace(old,token()).second,"duplicate checkpoint migration");
            }
            else require(false,"unknown field");
        } else if(key=="say")put(scene->line,true);
        else if(key=="goal")put(scene->objective,true);
        else if(key=="notice")put(scene->notice,true);
        else if(key=="resume")put(scene->resume);
        else if(key=="end") {
            require(!scene->terminal,"duplicate end");
            scene->terminal=true;
        } else if(key=="choice") {
            const auto id=token();
            require(choices.count(id) && scene->choices.size()<3,"unsupported choice");
            for(const auto& item:scene->choices)require(item.id!=id,"duplicate choice");
            const auto target=token();
            scene->choices.push_back({id,target,text()});
        } else if(key=="on") {
            const auto fact=token();
            require(facts.count(fact) && !scene->facts.count(fact),"unknown or duplicate fact");
            scene->facts.emplace(fact,token());
        } else require(false,"unknown scene field");
        row>>std::ws;
        require(row.eof(),"unexpected extra token");
    }
    require(!input.bad() && !out.id.empty() && !out.version.empty() && !out.title.empty() &&
            !out.route.empty() && out.scenes.count(out.start),"incomplete story");
    std::set<std::string> reached;
    std::vector<std::string> todo={out.start};
    while(!todo.empty()){
        const auto id=todo.back();todo.pop_back();
        if(!reached.insert(id).second)continue;
        require(out.scenes.count(id)!=0,"missing destination");
        const auto& s=out.scenes.at(id);
        require(!s.line.empty() && !s.notice.empty() && !s.objective.empty(),"missing text");
        require(s.terminal==(s.choices.empty() && s.facts.empty()),"end or exit required");
        require(s.resume.empty() || (out.scenes.count(s.resume) && out.scenes.at(s.resume).resume.empty()),"bad checkpoint");
        for(const auto& c:s.choices)todo.push_back(c.target);
        for(const auto& f:s.facts)todo.push_back(f.second);
    }
    require(out.scenes.size()==reached.size(),"unreachable scene");
    for(const auto& item:out.checkpoints)
        require(!out.scenes.count(item.first) && out.scenes.count(item.second) &&
                out.scenes.at(item.second).resume.empty(),"invalid checkpoint migration");
    // Cycles (e.g. another landing attempt) must still have a way out.
    std::set<std::string> finishes;
    size_t before;
    do{
        before=finishes.size();
        for(const auto& item:out.scenes){
            const auto& s=item.second;
            if(s.terminal ||
               std::any_of(s.choices.begin(),s.choices.end(),[&](const Choice& c){return finishes.count(c.target);}) ||
               std::any_of(s.facts.begin(),s.facts.end(),[&](const auto& f){return finishes.count(f.second);}))
                finishes.insert(item.first);
        }
    }while(finishes.size()>before);
    require(finishes.size()==reached.size(),"no route to an ending");
    return out;
}

struct Run {
    Script script;
    std::string stage;
    uint64_t revision=0;
    bool Active() const { return !stage.empty(); }
    const Scene& Current() const { return script.scenes.at(stage); }
    // A named slot needs to distinguish a valid (possibly migrated) record
    // from starting a fresh day after an absent or invalid checkpoint.
    bool Begin(Script next, const std::string& saved="") {
        script=std::move(next);
        stage=script.start;
        ++revision;
        std::istringstream record(saved);
        std::string id,version,checkpoint;
        if(!(record>>id>>version>>checkpoint) || saved!=script.id+" "+script.version+" "+checkpoint)return false;
        const auto old=script.checkpoints.find(checkpoint);
        if(old!=script.checkpoints.end())checkpoint=old->second;
        if(!script.scenes.count(checkpoint) || !script.scenes.at(checkpoint).resume.empty())return false;
        stage=checkpoint;
        return true;
    }
    std::string Save() const {
        return script.id+" "+script.version+" "+(Current().resume.empty()?stage:Current().resume);
    }
    bool Listens(const std::string& fact) const {
        return Active() && Current().facts.count(fact)!=0;
    }
    bool Observe(const std::string& fact) {
        if(!Listens(fact))return false;
        stage=Current().facts.at(fact);
        ++revision;
        return true;
    }
    bool Decide(const std::string& id,uint64_t expected,const std::string& choice) {
        if(!Active() || script.id!=id || expected!=revision)return false;
        for(const auto& reply:Current().choices)if(reply.id==choice) {
            stage=reply.target;
            ++revision;
            return true;
        }
        return false;
    }
};
}
