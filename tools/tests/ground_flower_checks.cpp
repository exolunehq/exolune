// Compile as a console program with MyPlanetEngine/FlowerRosette.cpp.
#include "../../MyPlanetEngine/GroundFlower.hlsli"
#include "../../MyPlanetEngine/FlowerRosette.h"
#include "../../MyPlanetEngine/PlanetYear.h"
#include <cassert>
#include <cmath>

int main() {
    auto share=[](int month,float latitude,float annual=10.0f,float amplitude=9.0f) {
        const double day=PlanetYear::MidMonth(month);
        return GroundFlower::FloweringShare(annual,amplitude,latitude,float(PlanetYear::NorthWave(day-18)),
            float(PlanetYear::NorthWave(day+PlanetYear::Days*0.25-55.0)));
    };
    assert(share(6,.55f)>.99f && share(12,.55f)==0);
    assert(share(6,-.55f)==0 && share(12,-.55f)>.99f);
    assert(share(10,.55f)==0 && share(4,.55f)>0);
    assert(share(6,.55f,-10.0f,2.0f)==0);
    assert(share(5,0.0f,15.0f,1.0f)==share(11,0.0f,15.0f,1.0f));
    assert(!GroundFlower::FlowerOrganHidden(.125f,.2f) && GroundFlower::FlowerOrganHidden(.125f,.7f));
    assert(!GroundFlower::FlowerOrganHidden(.375f,.9f) && GroundFlower::FlowerOrganHidden(.875f,.2f));

    // The purple surface hides an entire green leaf in the summer atlas. Their geometry coincides in the top projection.
    const float vertices[][9]={
        {-.4f,.3f,-.4f,0,1,0,.35f,.2f,0},{.4f,.3f,-.4f,0,1,0,.35f,.2f,0},{0,.3f,.4f,0,1,0,.35f,.2f,0},
        {-.4f,.8f,-.4f,0,1,0,.65f,.2f,0},{.4f,.8f,-.4f,0,1,0,.65f,.2f,0},{0,.8f,.4f,0,1,0,.65f,.2f,0}
    };
    const unsigned indices[]={0,1,2,3,4,5};
    const unsigned char atlas[]={0,0,0,255,0,255,0,255,255,0,255,255,255,192,0,255};
    float light[6][8];for(auto& row:light) for(auto& c:row) c=.75f;
    const auto asBytes=[](const void* p){return static_cast<const unsigned char*>(p);};
    const auto winter=BakeFlowerRosette(asBytes(vertices),6,asBytes(indices),6,atlas,4,1,1,asBytes(light),1,2,16,16,1.0f);
    const auto i=(16*16+8*16+8)*8;
    assert(winter.surface[i+3]==1 && winter.surface[i+1]==1 && winter.surface[i]==0 && winter.surface[i+2]==0);
    assert(std::abs(winter.surface[i+7]+.2f)<1e-5f && winter.surface[i+5]>.99f);
    assert(std::abs(winter.light[i+7]-.75f)<1e-6f);
}
