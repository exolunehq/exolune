// Standalone CPU checks. No simulator instance or terrain readback.
#include "../../MyPlanetEngine/V9Deck.h"
#include "../../MyPlanetEngine/V9Seats.h"
#include "../../MyPlanetEngine/V9Transfer.h"
#include "../../MyPlanetEngine/TransportEquipment.h"
#include <cassert>
#include <cstdio>

int main() {
    Vec3d foot=V9Transfer::Aisle;
    WalkTerrain patch;
    Walker walker;
    V9Deck::Start(patch,walker,foot);
    V9Deck::Frame last{{0,0,0},{0,1,0},{0,0,1}};
    PlayerMotion body;
    body.valid=true;
    body.heading=body.travel=last.forward;
    body.previousFoot=last.Point(foot);
    const Vec3d boot={.10,V9Cabin::PilotStandY,V9Cabin::Deck};
    body.feet[0]={true,last.Point(boot)};
    int tick=0;
    auto walk=[&](Walker::Input input,double open,int frames) {
        while(frames--) {
            ++tick;
            const double yaw=.03*tick;
            const Vec3d forward={std::sin(yaw),std::cos(yaw),0};
            const Vec3d up=Rotate({0,0,1},forward,.8*std::sin(.015*tick));
            const V9Deck::Frame frame{{2.7e8+2500*tick,-1.7e8,-5.7e6},forward,up};
            V9Deck::Carry(body,last,frame);
            assert(Length(body.heading-forward)<1e-8);
            assert(Length(body.feet[0].point-frame.Point(boot))<1e-5);
            assert(Length(body.previousFoot-frame.Point(foot))<1e-6);
            last=frame;
            V9Deck::Bind(patch,walker,foot,open);
            walker.Advance(1./60.,input,patch);
            foot={foot.x+walker.x,foot.y+walker.y,walker.elevation};
            body.previousFoot=frame.Point(foot);
            const auto c=V9Cabin::Sample(foot.x,foot.y,V9Cabin::Ground,false,open);
            assert(c.inside && c.support && !c.blocked && std::abs(c.floor-foot.z)<1e-6);
            const auto decoded=frame.Local(frame.Point(foot)-frame.origin);
            assert(Length(foot-decoded)<1e-6);
            const auto gaze=frame.Local(frame.Vector({0,1,0}));
            assert(Length(gaze-Vec3d{0,1,0})<1e-9);
            for (int id=0;id<V9Seats::Count;++id) {
                const auto seat=V9Seats::Get(id);
                const auto path=SeatMotion::Path(frame.Point(foot),frame.Point(seat.corner),frame.Point(seat.approach),0);
                const auto eye=V9Seats::Eye(path.Sample(1.),up,forward,frame.Point(seat.eye),Walker::Eye,forward,false);
                assert(Length(frame.Local(eye-frame.origin)-seat.eye)<1e-6);
            }
        }
    };
    walk({0,1},0,24);
    walk({},0,45);
    assert(V9Seats::Find(foot,{1,0,0})==0);
    assert(V9Seats::Find(foot,{-1,0,0})==1);
    assert(V9Seats::Find(foot,{1,0,0},1u)==-1);
    walk({0,1,true},0,160);
    assert(foot.y<V9Cabin::DoorY && foot.y>V9Cabin::DoorY-.35);
    walk({0,1,true},1,160);
    assert(foot.y>V9Cabin::HingeY-.29 && foot.y<=V9Cabin::HingeY-Walker::Radius+1e-6);
    walk({0,-1,true},1,220);
    assert(foot.y<V9Cabin::PilotStandY);
    assert(walker.distance>13.);
    TransportEquipment rig;
    auto run=[&]{for(int i=0;i<420;++i)rig.Advance(1./60.,10.,0.,0.,0.,0.,0.,0.,0.,false);};
    run();
    assert(!rig.CanWalk() && !rig.Toggle(TransportEquipment::Hatch));
    rig.SetPhase(TransportEquipment::Phase::Parked);
    assert(!rig.CanWalk());
    run();
    assert(rig.CanWalk());
    std::puts("V9 moving deck, seats, return, door and hatch OK");
}
