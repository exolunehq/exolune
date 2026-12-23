"""Check rain audio, roof cover and door transitions in a cooked city, without a GPU or speakers.

python tools/city/check_city_weather.py BANK
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

from check_batch_walk import PREFIX, ROOT, compile_cpu_probe


CHECK = r"""
#include "WorldAudio.cpp"

void checkRainAudio() {
    // The rain bus is procedural. Render it in memory without a sound device or unrelated clips.
    auto energy=[](float roof,float room,SoundListener listener) {
        WorldAudio audio;
        WorldSound state;
        state.listener=listener; state.overhead=roof; state.enclosure=room;
        state.presence=state.rain=1.f;
        std::vector<float> pcm(2*WorldAudio::Rate);
        audio.Update(state,1.f/60);
        audio.Render(pcm.data(),WorldAudio::Rate);
        double sum=0;
        for(size_t i=pcm.size()/2;i<pcm.size();++i)sum+=pcm[i]*pcm[i];
        return sum;
    };
    const auto bare=SoundListener::Observer;
    const double outside=energy(0,0,bare),porch=energy(1,0,bare);
    const double open=energy(1,.32f,bare),inside=energy(1,1,bare),helmet=energy(0,0,SoundListener::Helmet);
    if(!(outside>porch && porch>open && open>inside && inside>0 && outside>helmet && helmet>0))
        throw std::runtime_error("Rain bus ignores cover, enclosure or helmet");
    std::cout<<"Rain audio relative to open air (dB): porch "<<10*std::log10(porch/outside)
             <<", door open "<<10*std::log10(open/outside)<<", door closed "<<10*std::log10(inside/outside)
             <<", helmet outside "<<10*std::log10(helmet/outside)<<'\n';
}

void checkCanopy() {
    // Test a glass roof with an open centre. No walls means no muffling.
    City city;
    city.mReady=true;
    city.mBoundsLo={-40,-40,0};
    city.mBoundsHi={40,40,8};
    city.mModels.resize(1);
    auto& m=city.mModels[0];
    m.lo={-4,-4,0}; m.hi={4,4,3};
    std::vector<City::Vertex> v;
    std::vector<UINT> idx;
    auto roof=[&](float x,float y,float a,float b) {
        const auto i=UINT(v.size());
        v.insert(v.end(),{{{x,y,3}},{{a,y,3}},{{a,b,3}},{{x,b,3}}});
        idx.insert(idx.end(),{i,i+1,i+2,i,i+2,i+3});
    };
    roof(-4,-4,-1,4); roof(1,-4,4,4); roof(-1,-4,1,-1); roof(-1,1,1,4);
    m.levels.push_back({0,0,0,UINT(idx.size())});
    city.mPlacements.push_back({0,{{7,-5,2,.61f}}});
    city.mByModel={{0}};
    city.BuildCover(v,idx);
    std::vector<float> upload(2*City::RoofCount);
    city.mMappedRoof=upload.data();
    const auto covered=city.UpdateWeather({9,-5,3.6f},1.f);
    if(covered.x!=1 || covered.y!=0)throw std::runtime_error("Canopy must shelter without enclosing");
    if(city.UpdateWeather({7,-5,3.6f},1.f).x!=0)throw std::runtime_error("Roof hole filled");
    if(city.UpdateWeather({9,-5,5.6f},1.f).x!=0)throw std::runtime_error("Rain blocked above roof");
    city.SetFrameSlot(1);
    city.UpdateWeather({9,-5,3.6f},1.f);
    if(!std::equal(upload.begin(),upload.begin()+City::RoofCount,upload.begin()+City::RoofCount))
        throw std::runtime_error("Two frames see different roofs");
    std::cout<<"Glass canopy, open centre and frame slots passed\n";
}

int wmain(int argc, wchar_t** argv) {
    if (argc != 2) return 2;
    checkRainAudio();
    checkCanopy();
    City city;
    Reader scene(std::wstring(argv[1])+L"\\scene.bin");
    scene.magic("CITYSCN1");
    scene.read<UINT>();
    city.Initialize(nullptr,nullptr,nullptr,0,argv[1],scene.read<UINT>(),DXGI_FORMAT_UNKNOWN,DXGI_FORMAT_UNKNOWN);
    std::vector<float> upload(2*City::RoofCount);
    city.mMappedRoof=upload.data();
    unsigned covered=0,rooms=0,thresholds=0,interiors=0,withDoors=0,structures=0;
    city.SetAllDoorsOpen(false,true);
    for(UINT k=0;k<city.mModels.size();++k) {
        const auto& m=city.mModels[k];
        if(city.mByModel[k].empty() || m.walkTris.empty())continue;
        const auto& p=city.mPlacements[city.mByModel[k][0]];
        const auto q=p.instance.originYaw;
        auto at=[&](float x,float y,float z) {
            XMFLOAT3 point={q.x+cosf(q.w)*x-sinf(q.w)*y,q.y+sinf(q.w)*x+cosf(q.w)*y,q.z+z};
            return city.UpdateWeather(point,1.f);
        };
        // Open infrastructure now has mesh-derived walk surfaces too. Its
        // local top may carry another structure, e.g. a parked shuttle.
        // A parked craft exposes only a roof contact in City. The occupied
        // cabin uses OnShuttle inside D3DApp::UpdateCityShelter.
        if(m.parkedShuttle) {
            ++structures;
            const auto roof=at(0,0,m.hi.z+1.68f);
            if(roof.x>.05f || roof.y>.05f)throw std::runtime_error("Parked roof sounds indoors");
            continue;
        }
        if(!m.contacts.empty()) {
            ++structures;
            const auto sky=at(0,0,city.mBoundsHi.z-q.z+2);
            if(sky.x>0 || sky.y>0)throw std::runtime_error(m.name+" blocked above scene");
            if(m.name=="landing_pad") {
                const auto stair=at(13.62f,0,1.02074f+1.6f);
                if(stair.x>.05f || stair.y>.05f)throw std::runtime_error("Open stair sounds indoors");
            }
            continue;
        }
        ++interiors;
        if(p.doorCount)++withDoors;
        // A point above this roof must see the sky. Each placement uses a different yaw and elevation.
        const auto sky=at(0,0,m.hi.z+2);
        if(sky.x>0 || sky.y>0)throw std::runtime_error(m.name+" blocked from above");
        float rainCover=0,inside=0,doorDifference=0;
        for(const auto& tri:m.walkTris) {
            const auto eye=at((tri.a.x+tri.b.x+tri.c.x)/3,(tri.a.y+tri.b.y+tri.c.y)/3,
                              (tri.a.z+tri.b.z+tri.c.z)/3+1.6f);
            rainCover=std::max(rainCover,eye.x);
            inside=std::max(inside,eye.y);
            if(rainCover>.99f && inside>.99f)break;
        }
        for(UINT d=0;d<p.doorCount;++d) {
            const auto& door=m.doors[d];
            const float dx=door.bx-door.ax,dy=door.by-door.ay;
            for(float side:{-1.f,1.f}) {
                const float f=side/std::max(.01f,std::hypot(dx,dy));
                const float x=(door.ax+door.bx)/2+f*dy,y=(door.ay+door.by)/2-f*dx;
                const auto closed=at(x,y,door.zMin+1.6f);
                city.SetDoorOpen(p.firstDoor+d,true,true);
                const auto opened=at(x,y,door.zMin+1.6f);
                city.SetDoorOpen(p.firstDoor+d,false,true);
                if(opened.x!=closed.x || opened.y>closed.y+.001f)
                    throw std::runtime_error(m.name+" door changed cover or increased enclosure");
                doorDifference=std::max(doorDifference,closed.y-opened.y);
            }
        }
        covered+=rainCover>.95f;
        rooms+=inside>.8f;
        thresholds+=doorDifference>.25f;
        std::cout<<m.name<<" cover="<<rainCover<<" room="<<inside<<" door="<<doorDifference<<'\n';
    }
    std::cout<<"Covered models "<<covered<<", enclosed models "<<rooms<<", responsive thresholds "<<thresholds
             <<", outdoor structures "<<structures<<'\n';
    return !(interiors && withDoors && covered==interiors && rooms==interiors && thresholds==withDoors);
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    args = parser.parse_args()
    city = (ROOT / "MyPlanetEngine/City.cpp").read_text(encoding="utf-8-sig")
    # Keep the native readers, placement transform, shelter and door code. Skip GPU and street draws.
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
        subprocess.run([probe, args.bank.resolve()], check=True)


if __name__ == "__main__":
    main()
