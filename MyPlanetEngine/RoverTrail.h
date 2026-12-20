// Rolling history in the bank chart. Each bit selects four left/right
// segments, so a pixel need only visit tracks that cross its 2 m cell.
#pragma once
#include "RoverDynamics.h"
#include <cstdint>
#include <cstring>

struct RoverTrail {
    struct Strip { float x,y,u,v; };
    static constexpr int Count=256, Side=32;
    struct Grid {
        float x,y,cell,enabled;
        uint32_t mask[Side*Side];
        Strip strips[Count];
    };
    struct Last {
        RoverDynamics::Point left{},right{};
        int direction=0;
    };
    Strip strips[Count]={};
    unsigned cursor=0;

    void Sample(Last& old,const RoverDynamics& r){
        // The last axle in contact leaves the visible print, also in reverse.
        const int dir=r.speed<0?-1:1;
        const int i=dir<0?0:4;
        const auto a=r.Transform(r.Axle(i/2), r.HalfTrack,r.wheels[i].travel);
        const auto b=r.Transform(r.Axle(i/2),-r.HalfTrack,r.wheels[i+1].travel);
        if(old.direction==dir){
            const double arc=.5*std::hypot(a.x+b.x-old.left.x-old.right.x,a.y+b.y-old.left.y-old.right.y);
            if(arc<.43)return;
            if(arc<1.6){
                auto stamp=[&](int wheel,const RoverDynamics::Point& from,const RoverDynamics::Point& to){
                    strips[cursor++%Count]=r.wheels[wheel].travel<=-r.Travel ? Strip{} :
                        Strip{float(from.x),float(from.y),float(to.x),float(to.y)};
                };
                stamp(i,old.left,a);
                stamp(i+1,old.right,b);
            }
        }
        old={a,b,dir};
    }

    void Upload(Grid& dst,float x,float y) const {
        dst.enabled=0;
        if(!cursor)return;
        Grid local={};
        local.cell=2;
        local.x=(std::floor(x/local.cell)-Side/2)*local.cell;
        local.y=(std::floor(y/local.cell)-Side/2)*local.cell;
        // The upload heap is write-combined. Accumulate masks in RAM.
        auto& mask=local.mask;
        for(unsigned i=0;i<Count;++i){
            const auto& s=strips[i];
            if(s.x==s.u && s.y==s.v)continue;
            auto cell=[](float d){return int(std::floor(d*.5f));};
            const int x0=cell(std::min(s.x,s.u)-local.x-.26f),x1=cell(std::max(s.x,s.u)-local.x+.26f);
            const int y0=cell(std::min(s.y,s.v)-local.y-.26f),y1=cell(std::max(s.y,s.v)-local.y+.26f);
            for(int j=std::max(0,y0);j<=std::min(Side-1,y1);++j)
                for(int k=std::max(0,x0);k<=std::min(Side-1,x1);++k)
                    mask[j*Side+k]|=1u<<(i/8);
        }
        std::memcpy(local.strips,strips,sizeof(strips));
        local.enabled=1;
        std::memcpy(&dst,&local,sizeof(local));
    }
};
static_assert(sizeof(RoverTrail::Grid)==16+4096+4096, "LocalPort trace layout");
