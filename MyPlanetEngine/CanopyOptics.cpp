#include "CanopyOptics.h"
#include "TreeSeasonKernels.hlsli"
#include "ForestAssociation.hlsli"
#include <algorithm>
#include <cmath>

namespace CanopyOptics {
namespace {
float unit(float x) { return std::max(0.0f,std::min(1.0f,x)); }
float visibility(float measured,float floor,float minimum,float strength) {
    return 1.0f-strength*(1.0f-minimum)*(1.0f-unit((measured-floor)/(1.0f-floor)));
}
void accumulate(Surface& surface,float share,const float* rgb,float alpha,float sunVis,float skyVis,
                float up,bool leaf) {
    if (share<=0.0f) return;
    surface.weight+=alpha*share;
    for (unsigned c=0;c<3;++c) {
        const float beam=share*sunVis*CrownKernel::CrownBeamGain(leaf?1.0f:0.0f,c);
        const float sky=share*skyVis*CrownKernel::CrownSkyGain(up);
        const float grey=0.2126f*rgb[0]+0.7152f*rgb[1]+0.0722f*rgb[2];
        surface.sun[c]+=rgb[c]*beam; surface.sky[c]+=rgb[c]*sky;
        surface.greySun[c]+=grey*beam; surface.greySky[c]+=grey*sky;
    }
}
Texel sample(const Source& source,unsigned band,float phase,bool sky) {
    const Band& b=source.bands[band];
    const double area=b.leaf.weight+b.wood.weight;
    if (area<=0.0 || b.footprint<=0.0f) return {};
    const float state=TreeKernel::TreeHabitState(source.habit,std::max(phase,0.0f),std::max(-phase,0.0f));
    const float keep=1.0f-TreeKernel::TreeLeafLoss(state), pigment=TreeKernel::TreePigmentAmount(state);
    const double* leaf=sky?b.leaf.sky:b.leaf.sun;
    const double* wood=sky?b.wood.sky:b.wood.sun;
    const double* grey=sky?b.leaf.greySky:b.leaf.greySun;
    Texel out{};
    for (unsigned c=0;c<3;++c) {
        const double changed=leaf[c]+pigment*(TreeKernel::TreePigmentRatio(state,c)*grey[c]-leaf[c]);
        out[c]=float((wood[c]+keep*changed)*b.footprint/area);
    }
    out[3]=float((b.wood.weight+keep*b.leaf.weight)*b.footprint/area);
    return out;
}
using Weights=std::vector<float>;
Weights mixture(unsigned pool,unsigned row,unsigned count,bool generated) {
    Weights w(count);
    auto add=[&](unsigned role,float share) { if (role<count) w[role]+=share; };
    const bool shrubs=pool>=OPTICS_FAMILIES && pool<2*OPTICS_FAMILIES;
    const unsigned family=pool%OPTICS_FAMILIES;
    const float region=row==2?1.0f:0.0f;
    if (pool==OPTICS_HERBS) {
        // Open ground, woodland and flowers occupy the three rows of this pool.
        const unsigned first=row==0?25u:row==1?29u:27u;
        if (count>first+1) { add(first,0.5f); add(first+1,0.5f); }
        else if (count>24) { add(23,0.5f); add(24,0.5f); }
        return w;
    }
    if (!generated) {
        if (shrubs) { add(2+2*family,0.5f);add(3+2*family,0.5f); }
        else if (pool==0 || pool==3) {
            if (count>15) {add(0,1.0f/3);add(14,1.0f/3);add(15,1.0f/3);} else add(0,1);
        } else if (count>19) {add(1,0.2f);for(unsigned i=16;i<20;++i)add(i,0.2f);}
        else add(1,1);
        return w;
    }
    if (pool==OPTICS_MAQUIS) {
        const float compact=Association::OliveShare(region);
        add(42,compact);add(41,1.0f-compact);return w;
    }
    if (pool==OPTICS_MONSOON) {
        const float acacia=Association::AcaciaShare(region);
        add(51,acacia);add(53,(1.0f-acacia)*0.725f);add(54,(1.0f-acacia)*0.275f);return w;
    }
    const unsigned base=31+10*family+(shrubs?5:0);
    if (!row || family==1 || family==2) {
        for(unsigned i=0;i<5;++i)add(base+i,0.2f);
    } else if (!shrubs && (family==0 || family==3)) {
        const float pine=Association::PineShare(region);
        add(base+4,0.20f);add(base+3,0.80f*pine);
        for(unsigned i=0;i<3;++i)add(base+i,0.80f*(1.0f-pine)/3.0f);
    } else if (!shrubs && family==4) {
        const float birch=Association::BirchShare(region);
        add(base,birch);for(unsigned i=1;i<4;++i)add(base+i,(1.0f-birch)/3.0f);
    } else if (!shrubs) {
        const float palm=Association::PalmShare(region);add(base+3,palm);add(base,1.0f-palm);
    } else if (family==0 || family==3) {
        const float first=family==0?Association::DwarfBirchShare(region):Association::WillowShare(region);
        add(base,first);add(base+1,1.0f-first);
    } else if (family==4) {
        const float dogwood=Association::DogwoodShare(region);
        add(base+2,dogwood);add(base,(1.0f-dogwood)*0.5f);add(base+1,(1.0f-dogwood)*0.5f);
    } else {
        const float piper=Association::PiperFernShare(region);
        add(base+1,piper*0.667f);add(base+3,piper*0.333f);
        add(base,(1.0f-piper)*0.5f);add(base+2,(1.0f-piper)*0.5f);
    }
    return w;
}
}

Source Measure(const float* pixels,const float* premultipliedLight,unsigned viewsX,unsigned viewsY,
               unsigned width,unsigned height,float radius,float crownWidth,float volume,unsigned habit) {
    Source out{};out.habit=habit;
    const size_t count=size_t(width)*height;
    unsigned elevations[OPTICS_ELEVATIONS]={};
    for(unsigned e=0;e<viewsY;++e) {
        const unsigned band=viewsY>1?unsigned(std::lround(float(e)*(OPTICS_ELEVATIONS-1)/(viewsY-1))):0;
        ++elevations[band];
        for(unsigned a=0;a<viewsX;++a) for(size_t p=0;p<count;++p) {
            const size_t i=(size_t(e)*viewsX+a)*count+p;
            const float* v=pixels+i*8;
            const float alpha=v[3];
            if (alpha<=0) continue;
            // Reuse the renderer's decoded light channels. On disk these are two separate RGBA planes.
            const float* vis=premultipliedLight?premultipliedLight+i*8:nullptr;
            const float leaf=vis?unit(vis[7]/alpha):unit(0.5f+8.0f*(v[1]-v[0])/alpha);
            const float meanSun=vis?(vis[1]+vis[2]+2.0f*vis[3]+vis[5]+vis[6])/(6.0f*alpha):1.0f;
            const float beam=visibility(meanSun,0.20f,0.025f,volume);
            const float sky=visibility(vis?vis[0]/alpha:1.0f,0.28f,0.17f,volume);
            const float up=std::max(-1.0f,std::min(1.0f,v[5]/alpha));
            accumulate(out.bands[band].leaf,leaf,v,alpha,beam,sky,up,true);
            accumulate(out.bands[band].wood,1.0f-leaf,v,alpha,beam,sky,up,false);
        }
    }
    // A placed stem owns one disc of crownWidth diameter. Its atlas includes transparent gutters.
    const float widthRatio=2.0f*radius/std::max(crownWidth,1.0e-5f);
    for (unsigned k=0;k<OPTICS_ELEVATIONS;++k) if (elevations[k]) {
        auto& b=out.bands[k];
        b.footprint=float((b.wood.weight+b.leaf.weight)/(count*viewsX*elevations[k]))*widthRatio*widthRatio*(4.0f/3.14159265f);
    }
    // Some compatible banks provide only side or top views. Reuse the nearest measured band.
    for(unsigned b=0;b<OPTICS_ELEVATIONS;++b) {
        if(out.bands[b].wood.weight+out.bands[b].leaf.weight>0) continue;
        for(unsigned d=1;d<OPTICS_ELEVATIONS;++d){
            unsigned k=b>=d?b-d:b;
            if(out.bands[k].wood.weight+out.bands[k].leaf.weight<=0 && b+d<OPTICS_ELEVATIONS) k=b+d;
            if(out.bands[k].wood.weight+out.bands[k].leaf.weight>0){out.bands[b]=out.bands[k];break;}
        }
    }
    return out;
}
std::vector<Texel> Build(const std::vector<Source>& roles,bool generated) {
    std::vector<Texel> out(OPTICS_PHASES*3*OPTICS_DEPTH);
    for(unsigned pool=0;pool<OPTICS_POOLS;++pool) for(unsigned row=0;row<3;++row) {
        const auto weights=mixture(pool,row,unsigned(roles.size()),generated);
        for(unsigned band=0;band<OPTICS_ELEVATIONS;++band) for(unsigned light=0;light<2;++light) {
            const unsigned layer=(pool*2+light)*OPTICS_ELEVATIONS+band;
            for(unsigned x=0;x<OPTICS_PHASES;++x) {
                auto& texel=out[(layer*3+row)*OPTICS_PHASES+x];
                for(size_t role=0;role<roles.size();++role) if(weights[role]>0) {
                    const float phase=2.0f*x/(OPTICS_PHASES-1)-1.0f;
                    auto v=sample(roles[role],band,phase,light!=0);
                    // Skylight alpha also carries camera-independent overhead cover for the floor.
                    if (light && band+1!=OPTICS_ELEVATIONS) v[3]=sample(roles[role],OPTICS_ELEVATIONS-1,phase,true)[3];
                    for(unsigned c=0;c<4;++c)texel[c]+=weights[role]*v[c];
                }
            }
        }
    }
    return out;
}
}
