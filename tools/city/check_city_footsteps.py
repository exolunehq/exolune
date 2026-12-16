"""Verify floor contacts, garden layers and the local step mix without a GPU or audio device."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from check_batch_walk import PREFIX, ROOT, compile_cpu_probe


CHECK = r"""
#include "WorldAudio.cpp"

void check(bool valid,const char* why) {
    if(!valid)throw std::runtime_error(why);
}

void checkGarden() {
    const auto bare=GroundContactWeights(1,0,0,0,0,0,0);
    check(GardenContactWeights(bare,.91f,1,0,0).grass>.90f,"Mown grass unavailable");
    check(GardenContactWeights(bare,.91f,1,0,1).gravel>.99f,"Gravel shoulder unavailable");
    check(GardenContactWeights(bare,.91f,1,1,0).soil>.99f,"Bed soil unavailable");
    const auto base=GroundContactWeights(.2f,.7f,.1f,.14f,.22f,.13f,.61f);
    const auto w=GardenContactWeights(base,.83f,.7f,.4f,.3f);
    check(w.snow==base.snow && w.sand==base.sand && w.rock==base.rock &&
          fabs(w.soil+w.grass+w.sand+w.snow+w.rock+w.gravel-1)<.00001,"Garden lost ground cover");
}

void checkBank(const std::wstring& folder) {
    Reader scene(folder+L"\\scene.bin");
    scene.magic("CITYSCN1"); scene.read<UINT>();
    City city;
    city.Initialize(nullptr,nullptr,nullptr,0,folder,scene.read<UINT>(),DXGI_FORMAT_UNKNOWN,DXGI_FORMAT_UNKNOWN);
    // Local contact witnesses in the city series. Check all yaws and elevations.
    auto verify=[&](const char* model,double u,double v,double z,FootDeck expected){
        unsigned count=0;
        for(const auto& p:city.mWalkPlacements){
            if(city.mModels[p.model].name!=model)continue;
            const auto& q=p.instance.originYaw;
            const double x=q.x+cos(q.w)*u-sin(q.w)*v,y=q.y+sin(q.w)*u+cos(q.w)*v;
            FootContact contact;
            if(!city.Footing(x,y,q.z+z,contact) || contact.deck!=expected){
                std::cerr<<model<<" at "<<u<<","<<v<<","<<z<<" got deck "<<int(contact.deck)<<"\n";
                throw std::runtime_error("Wrong finish at support");
            }
            ++count;
        }
        check(count>0,model);
        std::cout<<model<<" z="<<z<<" deck="<<int(expected)<<" placements="<<count<<"\n";
    };
    verify("shell_house",.65,2.69,.60,FootDeck::Wood);
    verify("ribbon_garden_steps",11.72,3.43,.34,FootDeck::Wood); // oak above a stone proxy
    verify("space_terminal",6.53,1.85,.24,FootDeck::Tile);
    verify("space_terminal",6.53,1.85,4.65,FootDeck::Wood);
    verify("space_terminal",1,-6,4.65,FootDeck::Wood); // upper gallery on the test route
    verify("landing_pad",13.62,0,1.02074,FootDeck::Tile);
    verify("landing_pad",9,0,2.2116,FootDeck::Tile);
    bool gravel=false,paving=false;
    for(unsigned t=0;t<city.mWalkIndices && !(gravel&&paving);t+=3){
        double x=0,y=0,z=0;
        for(unsigned j=0;j<3;++j){
            const auto& a=city.mRoadVertices[city.mRoadIndices[t+j]];
            x+=a.p[0]/3.; y+=a.p[1]/3.; z+=a.p[2]/3.;
        }
        FootContact contact;
        if(!city.Footing(x,y,z,contact))continue;
        gravel|=contact.Primary()==unsigned(FootSurface::Gravel);
        paving|=contact.deck==FootDeck::Paving;
    }
    check(gravel&&paving,"Missing gravel or paving");
}

using Samples=std::vector<float>;
Samples step(const std::wstring& bank,FootContact floor,float room,float roof,bool reset=false) {
    WorldAudio audio;
    audio.Initialize(bank); audio.SetMix(1,0,0);
    WorldSound s; s.overhead=roof; s.enclosure=room;
    Samples pcm(2*WorldAudio::Rate);
    auto render=[&](float* dest){audio.Update(s,.02f);audio.Render(dest,960);};
    for(unsigned i=0;i<32;++i){float warm[1920]={}; render(warm);}
    audio.Step(floor);
    for(unsigned i=0;i<50;++i){
        if(reset && i==6)audio.Reset();
        render(pcm.data()+i*1920);
    }
    for(float sample:pcm)check(std::isfinite(sample) && std::abs(sample)<1,"Invalid step PCM");
    return pcm;
}

double dot(const Samples& a,const Samples& b,size_t start=0){
    double sum=0;
    for(size_t i=start;i<a.size();++i)sum+=a[i]*b[i];
    return sum;
}

void checkMix(const std::wstring& bank) {
    std::vector<Samples> dry;
    for(unsigned j=0;j<unsigned(FootDeck::Count);++j){
        const auto pcm=step(bank,FootContact(FootDeck(j)),0,0);
        const double energy=dot(pcm,pcm);
        check(energy>.1 && energy<40,"Missing or overpowering step bank");
        for(const auto& other:dry)
            check(dot(pcm,other)/sqrt(energy*dot(other,other))<.96,"Duplicate floor response");
        dry.push_back(pcm);
    }
    const FootContact oak(FootDeck::Wood);
    const auto& outside=dry[unsigned(FootDeck::Wood)];
    check(outside==step(bank,oak,0,1),"Open shelter generated a room echo");
    const auto reset=step(bank,oak,1,1,true);
    check(dot(reset,reset,7*1920)<1.e-10,"Old step tail after teleport");
    double previous=0;
    for(float room:{.32f,1.f}){
        auto wet=step(bank,oak,room,1);
        for(size_t i=0;i<wet.size();++i)wet[i]-=outside[i];
        const double ratio=dot(wet,wet)/dot(outside,outside);
        std::cout<<"Step return at enclosure "<<room<<" = "<<10*log10(ratio)<<" dB\n";
        check(ratio>previous && ratio<.025 && (room<1 || ratio>.001),"Wrong step return level");
        check(dot(wet,wet,0)==dot(wet,wet,960),"Room changed direct attack");
        check(dot(wet,wet,2*38400)<1.e-9,"Step return too long");
        previous=ratio;
    }
}

int wmain(int argc,wchar_t** argv){
    if(argc!=3)return 2;
    checkGarden();
    checkBank(argv[1]);
    checkMix(argv[2]);
    return 0;
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    args = parser.parse_args()
    city = (ROOT / "MyPlanetEngine/City.cpp").read_text(encoding="utf-8-sig")
    source = (
        PREFIX + "#include <algorithm>\n"
        + city[city.index("using namespace DirectX;"):city.index("    if(rv&&ri){")]
        + city[city.index("    mPads.clear()"):city.index("    mCorridorInfo=")]
        + city[city.index("    mBoundsLo={"):city.index("    mCapacity=")]
        + city[city.index("    mRoadCells.resize("):city.index("void City::Update(")]
        + city[city.index("double City::Grade("):city.index("void City::SaveStats(")]
        + CHECK
    )
    with tempfile.TemporaryDirectory() as work:
        probe = compile_cpu_probe(Path(work), source)
        subprocess.run([probe, args.bank.resolve(), ROOT / "assets/audio"], check=True)


if __name__ == "__main__":
    main()
