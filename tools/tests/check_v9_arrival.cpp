// MSVC /std:c++14 /EHsc /I MyPlanetEngine tools/tests/check_v9_arrival.cpp
#include "V9Arrival.h"
#include <cassert>
#include <cstdio>

int main(){
    using namespace V9Arrival;
    const Vec3d forward{0,0,1},right{1,0,0};
    const double fov=1.2;
    for(double d:{249.,251.,1000.,4000.}){
        assert(Visible(forward*d,forward,7.3,fov,1920,1080));
        assert(Fade(d,7.3,fov,1080)==0);
    }
    assert(!Visible(forward*(-4000.),forward,7.3,fov,1920,1080));
    assert(!Visible(forward*5.e6,forward,7.3,fov,1920,1080));
    const auto mid=Fade(12000.,7.3,fov,1080);
    assert(mid>0 && mid<1 && Fade(18000.,7.3,fov,1080)>mid);
    TransportExhaust jets;
    auto hear=[&](double x,double dx=0.,bool vacuum=false,bool contact=true,
                  double gap=.2,double room=0.,bool helmet=false){
        return AtListener(right*x,right*dx,right,jets,1.,room,helmet,vacuum,contact,gap);
    };
    assert(!hear(10).gain);
    jets.Advance(1.,0.,.75,0.,false,.15);
    assert(jets.Deflection()>1.55 && jets.MainPower()>.7);
    const auto nearSound=hear(15),distant=hear(500);
    assert(nearSound.gain>distant.gain && distant.gain>0 && !hear(1801).gain);
    assert(nearSound.cutoff>distant.cutoff && nearSound.pan>0 && hear(-15).pan<0);
    assert(hear(15,-60).pitch>1 && hear(15,60).pitch<1);
    assert(hear(15,0,false,true,0,1).gain<nearSound.gain);
    assert(hear(15,0,false,true,0,0,true).cutoff<nearSound.cutoff);
    assert(hear(15,0,true).gain>0 && hear(15,0,true).cutoff<=150);
    assert(!hear(15,0,true,false).gain && !hear(15,0,true,true,15).gain && !hear(50,0,true).gain);
    jets.Advance(1.,0.,0.,0.,true);
    assert(!hear(10).gain);
    std::puts("V9 arrival visibility and exterior sound pass.");
}
