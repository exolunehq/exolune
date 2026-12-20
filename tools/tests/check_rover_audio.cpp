// Link with WorldAudio.cpp. Pass the absolute assets/audio folder.
// Only the ship bus is active. No device, renderer or external service.
#include "../../MyPlanetEngine/RoverDynamics.h"
#include "../../MyPlanetEngine/WorldAudio.h"
#include <cstdio>
#include <cstdlib>

namespace {
void require(bool condition,const char* message) {
    if(condition)return;
    std::fprintf(stderr,"Lunar audio: %s\n",message);
    std::exit(1);
}

struct Result {
    double rms=0, peak=0, stereo=0;
};

Result play(WorldAudio& mixer,const WorldSound& sound) {
    Result r;
    constexpr int frames=WorldAudio::Rate/60;
    for(int tick=0;tick<60;++tick) {
        float block[frames*2]={};
        mixer.Update(sound,1.f/60.f);
        mixer.Render(block,frames);
        for(int i=0;i<frames;++i) {
            const double l=block[i*2],right=block[i*2+1];
            require(std::isfinite(l+right),"finite output");
            r.peak=std::max(r.peak,std::max(std::abs(l),std::abs(right)));
            if(tick<30)continue;
            r.rms+=l*l+right*right;
            r.stereo+=(l-right)*(l-right);
        }
    }
    r.rms=std::sqrt(r.rms/WorldAudio::Rate);
    return r;
}
}

int wmain(int argc,wchar_t** argv) {
    require(argc==2,"pass absolute assets/audio folder");
    WorldAudio mixer;
    mixer.Initialize(argv[1]);
    mixer.SetMix(0,0,1);
    require(play(mixer,{}).peak==0,"vacuum outside");
    for(bool scout:{false,true}) {
        RoverDynamics rover;
        rover.scout=scout;
        auto seated=[&](float effort,bool chase=false){
            WorldSound sound;
            sound.SetRover(rover,effort,chase);
            return sound;
        };
        auto idle=play(mixer,seated(0));
        for(auto& wheel:rover.wheels)wheel.angularSpeed=7./rover.WheelRadius;
        if(scout)rover.wheels[2].angularSpeed=rover.wheels[3].angularSpeed=0;
        require(std::abs(seated(0).roverSpeed-7.f)<.001f,"active hubs");
        auto drive=play(mixer,seated(1));
        auto coast=play(mixer,seated(0));
        auto brake=play(mixer,seated(-1));
        auto chase=play(mixer,seated(1,true));
        require(idle.rms>.002 && drive.rms>idle.rms*1.6,"cabin and motor");
        require(drive.rms>coast.rms && brake.rms>coast.rms,"traction and regeneration");
        require(drive.stereo>1 && chase.rms>.01 && chase.rms<drive.rms*.7,"seat and chase mix");
        for(auto& wheel:rover.wheels)wheel.travel=-rover.Travel;
        auto free=play(mixer,seated(0));
        require(free.rms<coast.rms*.85,"tyres unload in flight");
        const double cruise=rover.MaxForward(scout);
        for(auto& wheel:rover.wheels){
            wheel.travel=.10;
            wheel.angularSpeed=cruise/rover.WheelRadius;
        }
        require(std::abs(seated(1).roverSpeed-cruise)<.001,"motor follows full hub speed");
        auto fast=play(mixer,seated(1));
        require(fast.peak<1. && fast.rms>coast.rms,"full-speed headroom");
        rover.shock=1;
        auto impact=play(mixer,seated(1));
        require(impact.peak>drive.peak && impact.peak<1,"impact headroom");
        mixer.Reset();
        mixer.SetMix(0,0,0);
        require(play(mixer,seated(1)).peak==0,"muted ship bus");
        mixer.SetMix(0,0,1);
        require(play(mixer,{}).rms<1.e-6,"silent exterior after exit");
        std::printf("LVR-%s OK. RMS idle %.3f power %.3f coast %.3f regen %.3f chase %.3f airborne %.3f peak hit %.3f\n",
            scout?"04":"06",idle.rms,drive.rms,coast.rms,brake.rms,chase.rms,free.rms,impact.peak);
    }
}
