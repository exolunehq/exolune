// Compile as a console program with MyPlanetEngine/CanopyOptics.cpp.
#include "../../MyPlanetEngine/CanopyOptics.h"
#include "../../MyPlanetEngine/TreeLeafSeason.hlsli"
#include "../../MyPlanetEngine/FoliageSequence.hlsli"
#include <cassert>
#include <cmath>

using namespace CanopyOptics;
static Source Plant(float r,float g,float b,unsigned habit,bool leaves) {
    // One azimuth and three elevations. The overhead view covers half a texel.
    float pixels[24]={};
    float light[24];
    for (unsigned i=0;i<3;++i) {
        const float a=i==2?0.5f:1.0f;
        float* v=pixels+8*i;
        v[0]=r*a; v[1]=g*a; v[2]=b*a; v[3]=a; v[5]=a;
        for (unsigned c=0;c<8;++c) light[i*8+c]=a;
        light[i*8+7]=leaves?a:0.0f;
    }
    return Measure(pixels,light,1,3,1,1,0.5f,1.0f,0.65f,habit);
}
int main() {
    bool strata[64]={};
    for (unsigned f=0;f<64;++f) {
        const unsigned k=unsigned(64.0f*FoliageSequence(f,3,0xa63b1e2du));
        assert(k<64 && !strata[k]);
        strata[k]=true;
    }
    using TreeKernel::WoodyLeafHabit;
    for (const auto* name : {L"temperate_shrub_hazel",L"temperate_shrub_hazel_spreading",L"temperate_shrub_dogwood",
             L"boreal_dwarf_birch",L"boreal_bilberry_shrub",L"steppe_caragana",L"montane_willow"})
        assert(WoodyLeafHabit(name)==WOODY_COLD_DECIDUOUS);
    for (const auto* name : {L"montane_juniper",L"steppe_sagebrush",L"tropical_shrub_piper",L"fern_wood_arching",
             L"grass_wood_arching",L"montane_willowherb"})
        assert(WoodyLeafHabit(name)==0u);
    std::vector<Source> bank(91);
    const auto at=[](const std::vector<Texel>& table,unsigned pool,unsigned row,unsigned phase,unsigned view,bool sky) {
        return table[((((2*pool+unsigned(sky))*OPTICS_ELEVATIONS+view)*3+row)*OPTICS_PHASES)+phase];
    };
    constexpr unsigned annual=(OPTICS_PHASES-1)/2,cold=OPTICS_PHASES-1;
    const auto initial=Build(bank,true);
    assert(at(initial,4,0,annual,2,false)[3]==0);
    for (unsigned i=71;i<76;++i) bank[i]=Plant(0.10f,0.30f,0.07f,WOODY_COLD_DECIDUOUS,true);
    const auto a=Build(bank,true);
    const auto crown=at(a,4,0,annual,2,false),side=at(a,4,0,annual,0,false);
    assert(std::abs(side[3]-2.0f*crown[3])<1e-5f);
    assert(std::abs(at(a,4,0,annual,0,true)[3]-crown[3])<1e-5f);
    assert(std::abs(crown[1]/crown[3]-0.30f*CrownKernel::CrownBeamGain(1,1))<1e-5f);
    assert(at(a,4,0,cold,2,false)[3]<0.11f*crown[3]);
    assert(at(a,4,0,0,2,false)==crown); // a birch responds to cold
    // An update to the source albedo, with the same role and area, reaches the distant material.
    bank[71]=Plant(0.40f,0.03f,0.07f,WOODY_COLD_DECIDUOUS,true);
    const auto updated=Build(bank,true);
    assert(at(updated,4,1,annual,2,true)[0]>at(a,4,1,annual,2,true)[0]);
    assert(at(updated,4,1,annual,2,true)[1]<at(a,4,1,annual,2,true)[1]);
    assert(at(updated,4,1,annual,2,true)[3]==at(a,4,1,annual,2,true)[3]);
    for (unsigned i=41;i<46;++i) bank[i]=Plant(0.22f,0.24f,0.12f,0,true);
    for (unsigned i=51;i<56;++i) bank[i]=Plant(0.31f,0.22f,0.08f,TREE_BUSHWILLOW,true);
    bank[71]=Plant(0.40f,0.03f,0.07f,WOODY_COLD_DECIDUOUS,false); // woody pixels survive winter
    // A montane pool contains both willow foliage and evergreen juniper. Test each optical component.
    const auto willow=Plant(0.10f,0.30f,0.07f,WoodyLeafHabit(L"montane_willow"),true);
    const auto juniper=Plant(0.08f,0.19f,0.12f,WoodyLeafHabit(L"montane_juniper"),true);
    const unsigned montane=OPTICS_FAMILIES+3;
    bank[66]=willow; bank[68]=willow; bank[70]=willow;
    const auto justWillows=Build(bank,true);
    bank[67]=juniper; bank[69]=juniper;
    const auto last=Build(bank,true);
    for(unsigned row=0;row<3;++row) for(bool sky : {false,true}) {
        const auto bare=at(justWillows,montane,row,cold,2,sky);
        const auto leafy=at(justWillows,montane,row,annual,2,sky);
        assert(bare[3]>0.0f && bare[3]<0.11f*leafy[3]);
        assert(at(justWillows,montane,row,0,2,sky)==leafy);
        const auto winter=at(last,montane,row,cold,2,sky), summer=at(last,montane,row,annual,2,sky);
        assert(winter[3]>bare[3] && winter[3]<summer[3]);
        for(unsigned c=0;c<4;++c)
            assert(std::abs((winter[c]-bare[c])-(summer[c]-leafy[c]))<1e-5f);
    }
    assert(at(last,OPTICS_MAQUIS,1,cold,2,false)==at(last,OPTICS_MAQUIS,1,0,2,false));
    assert(at(last,OPTICS_MONSOON,1,0,2,false)[3]<at(last,OPTICS_MONSOON,1,annual,2,false)[3]);
    assert(at(last,4,1,cold,2,false)[3]>at(updated,4,1,cold,2,false)[3]);
}
