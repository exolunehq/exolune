// Focused behavioural checks. No renderer, GPU, audio device, or performance/quality benchmark.
#include "../../MyPlanetEngine/WalkController.h"
#include "../../MyPlanetEngine/WorldAudio.h"
#include "../../MyPlanetEngine/Audio.h"
#include "../../MyPlanetEngine/CelestialManifest.h"
#include "../../MyPlanetEngine/DownwashSim.h"
#include <cstdio>
#include <cstdlib>
#include <cwchar>
#include <functional>
#include <fstream>
#include <sstream>
#include <memory>
#include <limits>

static void Require(bool ok,const char* message) { if (!ok) { std::fprintf(stderr,"FAIL: %s\n",message); std::exit(1); } }
static void ContactChecks() {
    auto bare=GroundContactWeights(0.6f,0.3f,0.1f,0,0,0,0);
    Require(FootContact(bare).Primary()==unsigned(FootSurface::Soil),"residual soil wins over a weaker grass share");
    auto rock=GroundContactWeights(0,1,0,1,1,0,0);
    Require(rock.rock==1&&rock.gravel==0&&rock.grass==0,"exposed rock covers scree and grass");
    auto gravel=GroundContactWeights(0,1,0,1,0,0,0);
    Require(gravel.gravel==1&&gravel.rock==0,"scree has a distinct loose contact");
    auto beach=GroundContactWeights(0,1,0,1,1,1,0);
    Require(beach.sand==1&&beach.rock==0&&beach.gravel==0,"beach sand covers the hard substrate");
    auto snow=GroundContactWeights(0,1,0,1,1,1,1);
    Require(snow.snow==1&&snow.sand==0&&snow.rock==0,"snow covers beach and rock");
    auto blend=GroundContactWeights(1,0,0,0,1,0,0.7f);
    Require(std::abs(blend.snow-0.7f)<1e-6&&std::abs(blend.rock-0.3f)<1e-6,"partial snow keeps the uncovered rock share");
    for(float snowPart:{0.0f,0.3f,1.0f}) for(float beachPart:{0.0f,0.6f,1.0f})
        for(float rockPart:{0.0f,0.4f,1.0f}) for(float screePart:{0.0f,0.7f,1.0f}) {
            FootContact c(GroundContactWeights(0.8f,0.5f,0.1f,screePart,rockPart,beachPart,snowPart));
            float sum=0; for(float share:c.shares) { Require(share>=0&&share<=1,"contact shares are bounded"); sum+=share; }
            Require(std::abs(sum-1)<1e-6,"coatings conserve the contact area");
        }
    FootContact invalid; invalid.shares[1]=std::numeric_limits<float>::quiet_NaN();
    Require(invalid.Primary()==FootContact::Count,"missing or invalid probes never invent soil");
    std::printf("Contacts: residual soil, rock/scree separation, sand/snow coverage and normalized transitions pass.\n");
}

static void WriteAudition(const std::wstring& path,const std::vector<float>& pcm) {
    FILE* file=nullptr; Require(_wfopen_s(&file,path.c_str(),L"wb")==0&&file,"audition file opens");
    const uint32_t bytes=uint32_t(pcm.size()*2), riff=36+bytes, format=16, rate=48000, byteRate=rate*4;
    const uint16_t kind=1,channels=2,align=4,bits=16;
    fwrite("RIFF",1,4,file); fwrite(&riff,4,1,file); fwrite("WAVEfmt ",1,8,file); fwrite(&format,4,1,file);
    fwrite(&kind,2,1,file); fwrite(&channels,2,1,file); fwrite(&rate,4,1,file); fwrite(&byteRate,4,1,file);
    fwrite(&align,2,1,file); fwrite(&bits,2,1,file); fwrite("data",1,4,file); fwrite(&bytes,4,1,file);
    for(float sample:pcm) { const int16_t value=int16_t(std::lround(std::min(std::max(sample,-1.0f),1.0f)*32767)); fwrite(&value,2,1,file); }
    fclose(file);
}
static void WeaponAudioChecks(const std::wstring& directory, const wchar_t* output) {
    WorldAudio outdoor, indoor, vacuum, impact;
    outdoor.Initialize(directory);
    indoor.Initialize(directory);
    vacuum.Initialize(directory);
    impact.Initialize(directory);

    auto measureShot = [](WorldAudio& wa, float presence, float overhead, float enclosure, SoundListener listener,
                          double& headRms, double& tailRms, std::vector<float>* record) {
        WorldSound s;
        s.listener = listener;
        s.presence = presence;
        s.overhead = overhead;
        s.enclosure = enclosure;
        s.position[0] = 0; s.position[1] = 0; s.position[2] = 0;
        const double muzzle[3] = { 0.12, 0.0, 0.55 };
        float buf[960] = {}; // 10 ms stereo
        for (int w = 0; w < 45; ++w) { wa.Update(s, 0.01f); wa.Render(buf, 480); }
        wa.FireWeapon(muzzle, overhead, enclosure, 1.0f);
        double headE = 0.0, tailE = 0.0;
        for (int b = 0; b < 55; ++b) {
            std::fill(std::begin(buf), std::end(buf), 0.0f);
            wa.Update(s, 0.01f);
            wa.Render(buf, 480);
            for (float v : buf) {
                Require(std::isfinite(v) && std::abs(v) <= 2.0f, "weapon audio stays finite and bounded");
                if (b < 6) headE += v * v;
                if (b >= 8 && b < 32) tailE += v * v;
            }
            if (record) record->insert(record->end(), std::begin(buf), std::end(buf));
        }
        headRms = std::sqrt(headE / (6.0 * 960.0));
        tailRms = std::sqrt(tailE / (24.0 * 960.0));
    };

    double outHead = 0, outTail = 0, inHead = 0, inTail = 0, vacHead = 0, vacTail = 0;
    measureShot(outdoor, 1.0f, 0.0f, 0.0f, SoundListener::Observer, outHead, outTail, nullptr);
    measureShot(indoor,  1.0f, 1.0f, 0.90f, SoundListener::Observer, inHead,  inTail,  nullptr);
    measureShot(vacuum,  0.0f, 0.0f, 0.0f, SoundListener::Helmet,   vacHead, vacTail, nullptr);
    std::printf("EM Pistol Audio levels: outdoor(%.4f/%.4f), indoor(%.4f/%.4f), vacuum(%.4f/%.4f)\n",
                outHead, outTail, inHead, inTail, vacHead, vacTail);

    Require(outHead > 0.10, "outdoor EM shot has strong transient punch");
    Require(inTail > outTail * 1.18, "indoor shelter adds audible early-reflection tail via mWeaponRoom");
    Require(vacHead > 0.035 && vacHead < outHead * 0.85,
            "lunar vacuum silences exterior supersonic crack while preserving structure-borne mech kick");

    // Verify 343 m/s speed-of-sound delay on a distant 171.5 m metal impact (arrives at ~0.50 s).
    {
        WorldSound s;
        s.listener = SoundListener::Observer;
        s.presence = 1.0f;
        float buf[960] = {};
        for (int w = 0; w < 45; ++w) { impact.Update(s, 0.01f); impact.Render(buf, 480); }
        const double farHit[3] = { 0.0, 0.0, 171.5 };
        impact.WeaponImpact(farHit, EmImpactMaterial::Metal, true, 1.0f);
        double earlyE = 0.0, lateE = 0.0;
        for (int b = 0; b < 80; ++b) {
            std::fill(std::begin(buf), std::end(buf), 0.0f);
            impact.Update(s, 0.01f);
            impact.Render(buf, 480);
            for (float v : buf) {
                Require(std::isfinite(v), "distant impact audio stays finite");
                if (b < 45) earlyE += v * v;
                if (b >= 50 && b < 70) lateE += v * v;
            }
        }
        Require(earlyE < 1e-8, "distant 171.5 m impact waits for speed-of-sound wavefront");
        Require(std::sqrt(lateE / (20.0 * 960.0)) > 0.005, "distant 171.5 m metal+ricochet impact arrives on time");
    }

    // Offline audition reel: equip -> 3 outdoor shots -> indoor shot -> vacuum shot -> dryfire -> reload -> impacts -> stow.
    if (output) {
        auto engine = std::make_unique<Audio>();
        Require(engine->Initialize(false), "weapon audition opens device-free Audio mixer");
        engine->SetMix(1.0f, 1.0f, 0.25f, 1.0f);
        std::vector<float> reel;
        float buf[960] = {};
        WorldSound s;
        s.listener = SoundListener::Observer;
        s.presence = 1.0f;
        const double muzzle[3] = { 0.12, 0.0, 0.55 };
        const double nearHit[3] = { 4.0, 0.0, 14.0 };
        auto step = [&](int blocks) {
            for (int b = 0; b < blocks; ++b) {
                engine->Update(s, 0.01f);
                engine->Render(buf, 480);
                for (float v : buf) Require(std::isfinite(v) && std::abs(v) <= 1.0f, "audition bounded");
                reel.insert(reel.end(), std::begin(buf), std::end(buf));
            }
        };
        engine->WeaponFoley(WeaponFoleyKind::Equip); step(55);
        for (int k = 0; k < 3; ++k) {
            engine->FireWeapon(muzzle, 0.0f, 0.0f);
            step(30);
        }
        step(25);
        s.overhead = 1.0f; s.enclosure = 0.90f; step(15);
        engine->FireWeapon(muzzle, 1.0f, 0.90f); step(65);
        s.overhead = 0.0f; s.enclosure = 0.0f; s.presence = 0.0f; s.listener = SoundListener::Helmet; step(20);
        engine->FireWeapon(muzzle, 0.0f, 0.0f); step(55);
        s.presence = 1.0f; s.listener = SoundListener::Observer; step(15);
        engine->WeaponFoley(WeaponFoleyKind::DryFire); step(30);
        engine->WeaponFoley(WeaponFoleyKind::Reload); step(135);
        engine->WeaponImpact(nearHit, EmImpactMaterial::Metal, true); step(45);
        engine->WeaponImpact(nearHit, EmImpactMaterial::Stone, false); step(40);
        engine->WeaponImpact(nearHit, EmImpactMaterial::Water, false); step(50);
        engine->WeaponImpact(nearHit, EmImpactMaterial::Dirt, false); step(35);
        engine->WeaponFoley(WeaponFoleyKind::Stow); step(45);
        WriteAudition(std::wstring(output) + L"\\pistolet-em.wav", reel);
    }
    std::printf("EM Pistol Audio: outdoor(%.3f/%.4f), indoor(%.3f/%.4f), vacuum(%.3f), 343 m/s impact delay pass.\n",
                outHead, outTail, inHead, inTail, vacHead);
}

static void ImmersionChecks(const std::wstring& directory,const wchar_t* output) {
    WorldAudio baseline, repeated;
    baseline.Initialize(directory); repeated.Initialize(directory);
    WorldSound s;
    s.listener=SoundListener::Helmet;
    float a[960]={},b[960]={};
    double energy=0;
    float peakMeter=0, quietMeter=1;
    for(unsigned block=0;block<290;++block) {
        baseline.Update(s,.01f); repeated.Update(s,.01f);
        if(block==10) { baseline.RequestRadio(); repeated.RequestRadio(); }
        if(block==35 || block==80) repeated.RequestRadio();
        std::fill(std::begin(a),std::end(a),0.0f); std::fill(std::begin(b),std::end(b),0.0f);
        baseline.Render(a,480); repeated.Render(b,480);
        Require(std::equal(std::begin(a),std::end(a),std::begin(b)),"a repeated radio command cannot restart or overlap speech");
        const float rx=baseline.RadioLevel();
        Require(rx==repeated.RadioLevel(),"radio retrigger preserves the same displayed syllable");
        if(block<10) Require(rx<0,"the receiver stays idle before the first transmission");
        if(rx>=0) { peakMeter=std::max(peakMeter,rx); quietMeter=std::min(quietMeter,rx); }
        for(float v:a) energy+=v*v;
    }
    Require(std::sqrt(energy/(290*960))>.025,"a lunar headset plays the recorded breath and radio");
    Require(peakMeter-quietMeter>.12f,"real radio audio moves the receive meter through pauses and syllables");
    baseline.Reset();
    baseline.Update(s,.01f); baseline.Render(a,480);
    Require(baseline.RadioLevel()<0,"reset releases the receiver after a location change");
    auto engine=std::make_unique<Audio>(); // the XAudio2 output ring also exists when rendering offline
    Require(engine->Initialize(false),"production audio bank opens in the device-free mixer");
    std::vector<float> preview;
    float peak=0; double quiet=0,entry=0,forest=0;
    for(int block=0;block<2100;++block) {
        const float t=block*.01f;
        WorldSound scene;
        if(t<8) {
            scene.listener=SoundListener::Cockpit;
            scene.engine=.08f+.76f*std::min(t/4,1.0f);
            scene.flightDensity=std::min(1.0f,std::max(0.0f,(t-2)*.24f));
            scene.equivalentAirspeed=std::max(0.0f,(t-2)*66);
            scene.heat=std::min(1.0f,std::max(0.0f,(t-4)*.45f));
        } else if(t<11) {
            scene.listener=SoundListener::Chase;
            scene.engine=.85f; // no airborne transport outside the hull in vacuum
        } else {
            scene.listener=SoundListener::Helmet; scene.presence=1; scene.wind=.30f; scene.leaves=.74f;
            scene.exertion=t<16?.8f:.22f;
            if(block>=1120 && block<1600 && block%64==0) engine->Footstep(FootSurface::Grass);
            if(block==1550) engine->RequestRadio();
        }
        engine->SetMix(std::min(std::max(21-t,0.0f),1.0f),1,1,1);
        engine->Update(scene,.01f);
        engine->Render(a,480);
        for(float v:a) {
            Require(std::isfinite(v) && std::abs(v)<=1,"production immersion mix stays finite and bounded");
            peak=std::max(peak,std::abs(v));
            if(block>=660 && block<760) entry+=v*v;
            if(block>=1070 && block<1100) quiet+=v*v;
            if(block>=1400 && block<1500) forest+=v*v;
        }
        if(output) preview.insert(preview.end(),std::begin(a),std::end(a));
    }
    Require(std::sqrt(quiet/(30*960))<.0008,"chase vacuum silences a working reactor and entry air");
    Require(std::sqrt(entry/(100*960))>.025 && std::sqrt(forest/(100*960))>.004,"entry and a walking helmet yield audible mixes");
    if(output) WriteAudition(std::wstring(output)+L"\\immersion-vol-casque.wav",preview);
    std::printf("Immersion: radio retrigger, airless chase, cockpit entry, helmet foliage and complete mixer pass (peak %.3f).\n",peak);
}

struct Trial {
    Walker walker; double x=0,y=0,apex=0; unsigned steps=0; bool fell=false;
    std::function<double(double,double)> ground=[](double,double){return 10.0;};
    Trial() { walker.elevation=10; }
    void Frame(double dt,Walker::Input input) {
        WalkTerrain terrain;
        for(int j=0;j<WalkTerrain::Side;++j) for(int i=0;i<WalkTerrain::Side;++i)
            terrain.heights[j*WalkTerrain::Side+i]=float(ground(x+(i-4)*0.5,y+(j-4)*0.5));
        walker.x=walker.y=0; walker.Advance(dt,input,terrain);
        x+=walker.x; y+=walker.y; steps+=walker.steps;
        apex=std::max(apex,walker.elevation-10); fell|=!walker.grounded;
    }
    void Run(double seconds,int hz,Walker::Input input) { for(int i=0;i<int(seconds*hz);++i) Frame(1.0/hz,input); }
};

static void FoldWalkingChecks() {
    using Column=WalkTerrain::Column;
    WalkTerrain terrain;
    terrain.heights.fill(10);
    terrain.ceilings.fill(11.90f); // already excludes the radius of the head sphere
    Walker jump; jump.elevation=10;
    double highest=10;
    for (int frame=0;frame<120;++frame) {
        jump.Advance(1.0/60,{0,0,false,false,frame==0},terrain);
        highest=std::max(highest,jump.elevation);
        Require(jump.elevation+jump.eye<=11.90001,"a jumping head cannot cross a ledge from below");
    }
    Require(highest>10.20 && highest<10.23 && jump.grounded && jump.elevation==10,
        "the underside arrests ascent and the capsule lands on its original floor");

    terrain.ceilings.fill(WalkTerrain::OpenSky);
    for (int y=0;y<WalkTerrain::Side;++y) for (int x=5;x<WalkTerrain::Side;++x)
        terrain.ceilings[y*WalkTerrain::Side+x]=11.30f;
    Walker enter; enter.x=-.5; enter.elevation=10;
    for (int i=0;i<60;++i) enter.Advance(1.0/60,{1,0},terrain);
    Require(enter.x<=.001 && enter.grounded,"standing cannot enter an adjacent low passage");
    for (int i=0;i<90;++i) enter.Advance(1.0/60,{1,0,false,true},terrain);
    Require(enter.x>.6 && enter.eye<1.07,"a crouched capsule enters the same air interval");
    for (int i=0;i<60;++i) enter.Advance(1.0/60,{},terrain);
    Require(enter.eye<=1.30001 && enter.eye>1.29,"release under a low ceiling extends only into free air");
    for (int i=0;i<110;++i) enter.Advance(1.0/60,{-1,0},terrain);
    Require(enter.x<-.45 && enter.eye>1.65,"standing height returns on leaving the underside");

    Column base; base.floor=10.25f; base.radial=13; base.folded=1;
    Column roof; roof.ceiling=12; roof.exterior=13.25f; roof.winding=1;
    Column underside; underside.winding=-1;
    base.Merge(roof); base.Merge(underside);
    for (int i=0;i<WalkTerrain::Count;++i) terrain.Resolve(i,base,Walker::Radius,false);
    double h,sx,sy,ceiling;
    Require(terrain.Sample(0,0,h,sx,sy,ceiling) && h==10 && ceiling==12,
        "opposed sheets in different source tiles leave the lower walkable interval");
    terrain.Resolve(4*WalkTerrain::Side+5,base,Walker::Radius,true);
    Require(terrain.heights[4*WalkTerrain::Side+5]==13,"explicit exterior initialization uses one layer throughout the patch");
    terrain.Resolve(4*WalkTerrain::Side+5,base,Walker::Radius,false);
    Walker recover; recover.elevation=9.96; recover.grounded=false;
    recover.Advance(1.0/60,{},terrain);
    Require(recover.elevation==10 && recover.grounded,"a slightly embedded foot recovers onto its accessible lower floor");
    Require(recover.Fits(10.03,12) && !recover.Fits(10.35,12) && !recover.Fits(10,11.20),
        "a recentered patch tolerates settling and rejects a body intersecting its new floor or ceiling");
    base.winding=1; base.overlap=1;
    for (int i=0;i<WalkTerrain::Count;++i) terrain.Resolve(i,base,Walker::Radius,false);
    recover.Advance(1.0/60,{1,0,false,false,true},terrain);
    Require(recover.elevation==10 && recover.x==0 && recover.grounded && recover.vertical==0
        && !terrain.Sample(0,0,h,sx,sy,ceiling),
        "invalidating an occupied layer never promotes its walker onto the roof");
    for (int i=0;i<WalkTerrain::Count;++i) terrain.Resolve(i,base,Walker::Radius,true);
    Require(terrain.Sample(0,0,h,sx,sy,ceiling) && h==13 && ceiling==WalkTerrain::OpenSky,
        "first entry inside solid recovers only into the certified exterior");
    terrain.ceilings.fill(11.4f);
    terrain.heights.fill(10);
    terrain.heights[4*WalkTerrain::Side+5]=13;
    Require(!terrain.Sample(.25,0,h,sx,sy,ceiling),
        "bilinear interpolation cannot connect an upper floor to an incompatible lower ceiling");
    terrain.heights.fill(10);
    terrain.ceilings.fill(WalkTerrain::OpenSky);
    terrain.inflated.fill(true);
    for (int y=0;y<WalkTerrain::Side;++y) terrain.ceilings[y*WalkTerrain::Side+5]=-WalkTerrain::OpenSky;
    Walker beside; beside.elevation=10; beside.x=-.05;
    for (int i=0;i<45;++i) beside.Advance(1.0/60,{0,1},terrain);
    Require(beside.y>.8 && std::abs(beside.x+.05)<1e-6,"a sphere-tested wall permits tangential movement without adding a second radius");
    std::printf("Walking folds: lower and upper air intervals, jump, crouch, standing clearance and recovery pass.\n");
}

// Replay the shipped controller against the 81 columns actually returned by WalkGround.cso.
static int NativeFoldReplay(const wchar_t* path) {
    std::ifstream input(path);
    Require(input.good(),"native walking CSV opens");
    std::array<WalkTerrain,3> terrain;
    std::array<unsigned,3> count={};
    std::string line;
    std::getline(input,line);
    while (std::getline(input,line)) {
        std::istringstream row(line);
        std::string field;
        std::getline(row,field,',');
        const int site=field=="coast_0"?0:field=="inland_0"?1:field=="flat_0"?2:-1;
        if (site<0) continue;
        std::array<double,9> value;
        for (auto& v:value) { Require(bool(std::getline(row,field,',')),"native walking row has its columns"); v=std::stod(field); }
        const int i=int(std::lround(value[1]/WalkTerrain::Cell))+4+(int(std::lround(value[2]/WalkTerrain::Cell))+4)*WalkTerrain::Side;
        Require(i>=0 && i<WalkTerrain::Count,"native walking grid index is in range");
        terrain[site].heights[i]=float(value[5]); terrain[site].ceilings[i]=float(value[6]);
        terrain[site].inflated[i]=value[8]!=0; ++count[site];
    }
    for (auto n:count) Require(n==WalkTerrain::Count,"native walking site has its complete grid");
    auto jump=[&](int site,double& peak,double& floor,double& ceiling) {
        double sx,sy; Require(terrain[site].Sample(0,0,floor,sx,sy,ceiling),"native centre is walkable");
        Walker w; w.elevation=floor; peak=floor+w.eye;
        for (unsigned n=0;n<240;++n) {
            w.Advance(1./120,{0,0,false,false,n==0},terrain[site]);
            peak=std::max(peak,w.elevation+w.eye);
            Require(w.elevation+w.eye<=ceiling+.0001,"normal jump remains under the measured ceiling");
        }
        Require(w.grounded && std::abs(w.elevation-floor)<.001,"normal jump lands on its original measured floor");
    };
    double coastPeak,coastFloor,coastCeiling,flatPeak,flatFloor,flatCeiling;
    jump(0,coastPeak,coastFloor,coastCeiling); jump(2,flatPeak,flatFloor,flatCeiling);
    const double coastLift=coastPeak-coastFloor-Walker::Eye,flatLift=flatPeak-flatFloor-Walker::Eye;
    Require(std::abs(coastPeak-coastCeiling)<.001 && flatLift>coastLift+.05 && flatLift>.75,
        "the coastal native ceiling truncates the normal jump and the flat control remains ballistic");
    double floor,sx,sy,ceiling;
    Require(terrain[1].Sample(0,.5,floor,sx,sy,ceiling) && ceiling-floor>=Walker::CrouchEye && ceiling-floor<Walker::Eye,
        "measured inland neighbour accepts crouching");
    Walker crouch; crouch.y=.5; crouch.eye=Walker::CrouchEye; crouch.elevation=floor;
    for (int n=0;n<120;++n) crouch.Advance(1./120,{0,0,false,n<4,n==0},terrain[1]);
    Require(crouch.grounded && std::abs(crouch.elevation-floor)<.001 && std::abs(crouch.elevation+crouch.eye-ceiling)<.001,
        "a crouch jump stays grounded and standing under the measured inland bed stops at its ceiling");
    std::printf("{\"coast_jump_foot_rise_m\":%.6f,\"coast_jump_peak_head_m\":%.6f,\"coast_ceiling_m\":%.6f,"
                "\"inland_extended_eye_m\":%.6f,\"inland_clearance_m\":%.6f,\"flat_jump_foot_rise_m\":%.6f}\n",
                coastLift,coastPeak,coastCeiling,crouch.eye,ceiling-floor,flatLift);
    return 0;
}

int wmain(int argc,wchar_t** argv) {
    if (argc==3 && !std::wcscmp(argv[1],L"--contact-columns")) return NativeFoldReplay(argv[2]);
    FoldWalkingChecks();
    ContactChecks();
    Trial idle; idle.Run(2,60,{}); Require(idle.steps==0&&idle.x==0,"idle has no footsteps or drift");
    Trial walk,diagonal,slow,fast;
    walk.Run(2,60,{1,0}); diagonal.Run(2,60,{1,1}); slow.Run(2,30,{1,0}); fast.Run(2,144,{1,0});
    Require(std::abs(walk.walker.vx-1.5)<0.001,"walking reaches 1.5 m/s");
    Require(std::abs(std::hypot(diagonal.x,diagonal.y)-walk.x)<0.01,"diagonal speed is normalized");
    Require(std::abs(slow.x-fast.x)<0.012,"movement is stable across frame rates");
    Require(walk.steps>=3&&walk.steps<=4,"footsteps follow distance");
    walk.Run(1,60,{}); const double rest=walk.x; walk.Run(1,60,{}); Require(walk.x-rest<0.001,"release brakes to rest");
    Trial run,crouch; run.Run(1,60,{1,0,true}); crouch.Run(1,60,{1,0,false,true});
    Require(idle.walker.exertion==0 && run.walker.exertion>3*crouch.walker.exertion,
        "helmet effort follows actual running and crouching speed");
    Require(std::abs(run.walker.vx-3.6)<0.001,"running reaches 3.6 m/s");
    Require(std::abs(crouch.walker.eye-1.05)<0.001&&crouch.walker.vx<0.751,"crouching lowers the eye and pace");
    Trial jump; jump.Frame(1.0/60,{0,0,false,false,true}); jump.Run(2,60,{});
    Require(jump.apex>0.75&&jump.apex<0.83,"jump follows gravity with an approximately 0.8 m apex");
    Require(jump.walker.grounded&&std::abs(jump.walker.elevation-10)<0.001&&jump.steps==0,"landing settles without airborne footsteps");
    Trial lunarJump;lunarJump.walker.gravity=1.62;
    lunarJump.Frame(1.0/60,{0,0,false,false,true});lunarJump.Run(6,60,{});
    Require(lunarJump.apex>4.85 && lunarJump.apex<5.0 && lunarJump.walker.grounded,"airless gravity gives a longer jump and a stable landing");
    for(const auto& body:Celestial::Moons) {
        Trial bodyJump;bodyJump.walker.gravity=body.gravity;
        bodyJump.Frame(1.0/60,{0,0,false,false,true});bodyJump.Run(2*4.0/body.gravity+1,60,{});
        const double expected=4.0*4.0/(2*body.gravity);
        Require(std::abs(bodyJump.apex-expected)<.08 && bodyJump.walker.grounded,"each manifest's gravity gives the expected ballistic arc and landing");
    }
    Trial lunarCrater;lunarCrater.ground=[](double,double){return -500.0;};lunarCrater.walker.elevation=-500;
    lunarCrater.walker.gravity=1.62;lunarCrater.walker.waterFloor=-1e10;lunarCrater.Run(2,60,{1,0});
    Require(lunarCrater.x>2.7 && lunarCrater.walker.elevation==-500,"an airless crater below the datum is walkable dry ground");
    for(int hz:{30,60,240}) {
        Trial wall; wall.ground=[](double x,double){return 10+3*std::max(x-0.5,0.0);};
        wall.Run(2,hz,{1,0}); Require(wall.x<0.55&&wall.walker.elevation<10.06,"steep ascent blocks at every frame rate");
        const unsigned contacts=wall.steps; const float effort=wall.walker.exertion;
        wall.Run(1,hz,{1,0}); Require(wall.steps==contacts,"pushing a wall emits no footsteps");
        Require(wall.walker.exertion<effort,"effort recovers while held controls are blocked by terrain");
    }
    Trial slope; slope.ground=[](double x,double){return 10+0.5*x;}; slope.Run(1,60,{1,0});
    Require(slope.x>1.2&&std::abs(slope.walker.elevation-slope.ground(slope.x,slope.y))<0.001,"walkable slope remains grounded");
    Trial shore; shore.ground=[](double x,double){return 10-20*std::max(x-0.5,0.0);}; shore.Run(2,60,{1,0});
    Require(shore.x<1.01&&shore.walker.elevation>=0.15,"submerged ground cannot become a walking surface");
    if(argc>1) {
        WorldAudio audio; audio.Initialize(argv[1]); WorldSound sound; sound.presence=1;
        WorldAudio wet; wet.Initialize(argv[1]); wet.SetMix(1,0);
        audio.SetMix(1,0);
        float pcm[960*2]={}, damp[960*2]={};
        const wchar_t* names[]={L"terre",L"herbe",L"gravier",L"roche",L"sable",L"neige"};
        for(unsigned surface=0;surface<FootContact::Count;++surface) {
            double energy=0,wetEnergy=0,cross=0; float peak=0;
            std::vector<float> audition;
            for(int take=0;take<6;++take) {
              audio.Update(sound,0.02f); audio.Step(FootSurface(surface));
              FootContact contact{FootSurface(surface)}; contact.wetness=1;
              wet.Update(sound,0.02f); wet.Step(contact);
              for(int block=0;block<32;++block) {
                std::fill(std::begin(pcm),std::end(pcm),0.0f); audio.Update(sound,0.02f); audio.Render(pcm,960);
                std::fill(std::begin(damp),std::end(damp),0.0f); wet.Update(sound,0.02f); wet.Render(damp,960);
                for(unsigned j=0;j<960*2;++j) {
                    Require(std::isfinite(pcm[j])&&std::isfinite(damp[j]),"audio samples stay finite");
                    energy+=pcm[j]*pcm[j]; wetEnergy+=damp[j]*damp[j]; cross+=pcm[j]*damp[j]; peak=std::max(peak,std::abs(pcm[j]));
                }
                audition.insert(audition.end(),std::begin(pcm),std::end(pcm));
              }
            }
            Require(energy>0.1&&peak<1.0f,"each material produces audible bounded PCM");
            Require(cross/std::sqrt(energy*wetEnergy)>0.95,"rain dampens the same material instead of replacing it with mud");
            if(argc>2) WriteAudition(std::wstring(argv[2])+L"\\pas-"+names[surface]+L".wav",audition);
        }
        audio.Reset(); audio.Update(sound,0.02f); audio.Step(FootContact{});
        std::fill(std::begin(pcm),std::end(pcm),0.0f); audio.Render(pcm,960);
        for(float f:pcm) Require(std::abs(f)<1e-6,"an unavailable contact emits no fallback step");
        FootContact transition(GroundContactWeights(0,1,0,0,1,0,0.6f));
        audio.Step(transition,1.8f);
        double blendedEnergy=0;
        for(int block=0;block<32;++block) {
            std::fill(std::begin(pcm),std::end(pcm),0.0f); audio.Update(sound,0.02f); audio.Render(pcm,960);
            for(float f:pcm) { Require(std::isfinite(f)&&std::abs(f)<1,"mixed coatings remain unclipped"); blendedEnergy+=f*f; }
        }
        Require(blendedEnergy>0.1,"a mixed snow/rock contact remains audible");
        audio.SetMix(1,1);
        audio.Reset(); sound={}; audio.Update(sound,0.02f);
        for(int i=0;i<80;++i) { std::fill(std::begin(pcm),std::end(pcm),0.0f); audio.Update(sound,0.02f); audio.Render(pcm,960); }
        for(float f:pcm) Require(std::abs(f)<1e-6,"teleport to vacuum discards old sounds");
        sound.presence=1; sound.strike[0]=2100;
        double beforeThunder=0, thunderLeft=0, thunderRight=0;
        for(int block=0; block<70; ++block) {
            sound.thunder=block==15;
            std::fill(std::begin(pcm),std::end(pcm),0.0f);
            audio.Update(sound,0.02f); audio.Render(pcm,960);
            for(unsigned frame=0; frame<960; ++frame) {
                if(block<15) beforeThunder+=std::abs(pcm[2*frame])+std::abs(pcm[2*frame+1]);
                else {
                    thunderLeft+=pcm[2*frame]*pcm[2*frame];
                    thunderRight+=pcm[2*frame+1]*pcm[2*frame+1];
                }
            }
        }
        Require(beforeThunder<0.001 && thunderRight>0.1 && thunderRight>4*thunderLeft,
                "thunder starts on wave arrival and pans towards its kilometre-distant discharge");
        audio.Reset();
        sound.presence=1; sound.wind=sound.leaves=sound.rain=sound.surf=sound.birds=sound.insects=sound.frogs=1;
        for(int block=0;block<250;++block) {
            std::fill(std::begin(pcm),std::end(pcm),0.0f); audio.Update(sound,0.02f); audio.Render(pcm,960);
            for(float f:pcm) Require(std::isfinite(f)&&std::abs(f)<1,"combined environmental layers remain finite and unclipped");
        }
        audio.SetMix(0,0); audio.Reset();
        std::fill(std::begin(pcm),std::end(pcm),0.0f); audio.Step(FootSurface::Gravel); audio.Update(sound,0.02f); audio.Render(pcm,960);
        for(int i=0;i<50;++i) { std::fill(std::begin(pcm),std::end(pcm),0.0f); audio.Update(sound,0.02f); audio.Render(pcm,960); }
        for(float f:pcm) Require(std::abs(f)<1e-6,"independent category gains mute the mix");
        {
            // Ship cues: flight time, air propagation and the cockpit's structure path.
            auto run=[&](WorldAudio& a,WorldSound& w,int blocks,std::vector<float>* keep){
                double e=0; for(int b=0;b<blocks;++b){ std::fill(std::begin(pcm),std::end(pcm),0.0f); a.Update(w,0.02f); a.Render(pcm,960);
                    for(float f:pcm){ Require(std::isfinite(f)&&std::abs(f)<1,"ship cues remain finite and unclipped"); e+=f*f; }
                    if(keep) keep->insert(keep->end(),std::begin(pcm),std::end(pcm)); } return e; };
            WorldAudio ship; ship.Initialize(argv[1]); WorldSound outside; outside.presence=1;
            const double distant[]={0,0,343}, beside[]={0,0,5};
            for(int i=0;i<20;++i) run(ship,outside,1,nullptr);
            ship.Cue(ShipCue::Boom,distant);
            Require(run(ship,outside,45,nullptr)<1e-9,"a boom 343 m away is silent for its flight time");
            Require(run(ship,outside,40,nullptr)>1e-3,"the boom then arrives");
            WorldSound vacuum; ship.Reset(); for(int i=0;i<20;++i) run(ship,vacuum,1,nullptr);
            ship.Cue(ShipCue::HatchOpen,beside);
            Require(run(ship,vacuum,60,nullptr)<1e-4,"vacuum carries no exterior ship cue"); // below -90 dB once the air has gone
            WorldSound pilot; pilot.listener=SoundListener::Cockpit; ship.Reset(); ship.Update(pilot,0.02f);
            ship.Cue(ShipCue::GearDown,beside);
            Require(run(ship,pilot,60,nullptr)>1e-3,"the pilot hears the own ship through the frame in vacuum");
            if(argc>2) {
                std::vector<float> audition; ship.Reset();
                for(unsigned c=0;c<unsigned(ShipCue::Count);++c) {
                    const bool boom=c==unsigned(ShipCue::Boom);
                    WorldSound& w=boom?outside:pilot; for(int i=0;i<20;++i) run(ship,w,1,nullptr);
                    const double at[]={0,0,boom?60.0:5.0}; ship.Cue(ShipCue(c),at);
                    run(ship,w,boom?600:300,&audition);
                }
                WriteAudition(std::wstring(argv[2])+L"\\bruitages-navette.wav",audition);
            }
            std::printf("Ship cues: flight time, vacuum, cockpit structure path and level pass.\n");
        }
        std::printf("Audio: six distinct banks, wet/dry contacts, mixed coatings, habitat, teleport reset and independent gains pass.\n");
        {
            WorldAudio weather; weather.Initialize(argv[1]);
            auto measure = [&](const WorldSound& w, int blocks, double& rms, double& hfRatio, std::vector<float>* keep) {
                double energy = 0, diffEnergy = 0;
                float prevL = 0, prevR = 0;
                for (int b = 0; b < blocks; ++b) {
                    std::fill(std::begin(pcm), std::end(pcm), 0.0f);
                    weather.Update(w, 0.02f); weather.Render(pcm, 960);
                    for (unsigned f = 0; f < 960; ++f) {
                        const float l = pcm[2 * f], r = pcm[2 * f + 1];
                        Require(std::isfinite(l) && std::isfinite(r) && std::abs(l) < 1 && std::abs(r) < 1,
                                "snow and wind weather audio stays finite and unclipped");
                        if (b >= blocks / 2) {
                            energy += l * l + r * r;
                            const float dl = l - prevL, dr = r - prevR;
                            diffEnergy += dl * dl + dr * dr;
                        }
                        prevL = l; prevR = r;
                    }
                    if (keep) keep->insert(keep->end(), std::begin(pcm), std::end(pcm));
                }
                const double samples = double(blocks - blocks / 2) * 1920.0;
                rms = std::sqrt(energy / std::max(samples, 1.0));
                hfRatio = diffEnergy / std::max(energy, 1e-12);
            };
            WorldSound rainSound; rainSound.presence = 1; rainSound.rain = 1; rainSound.wind = 0.08f;
            WorldSound calmSnow; calmSnow.presence = 1; calmSnow.snow = 1; calmSnow.snowDryness = 0.85f; calmSnow.snowCover = 1; calmSnow.wind = 0.08f;
            WorldSound gustLow; gustLow.presence = 1; gustLow.snow = 1; gustLow.snowDryness = 1; gustLow.snowCover = 1; gustLow.wind = 0.85f; gustLow.windGust = 0.62f;
            WorldSound gustHigh = gustLow; gustHigh.windGust = 1.32f;
            WorldSound vacuumSnow = gustHigh; vacuumSnow.presence = 0;
            double rainRms = 0, rainHf = 0, snowRms = 0, snowHf = 0, lowRms = 0, lowHf = 0, highRms = 0, highHf = 0, vacRms = 0, vacHf = 0;
            std::vector<float> audition;
            measure(rainSound, 150, rainRms, rainHf, argc > 2 ? &audition : nullptr);
            measure(calmSnow, 150, snowRms, snowHf, argc > 2 ? &audition : nullptr);
            measure(gustLow, 150, lowRms, lowHf, argc > 2 ? &audition : nullptr);
            measure(gustHigh, 150, highRms, highHf, argc > 2 ? &audition : nullptr);
            measure(vacuumSnow, 80, vacRms, vacHf, nullptr);
            Require(snowRms > 0.001 && snowRms < rainRms, "calm snowfall is audible yet quieter than heavy rain");
            Require(snowHf < rainHf * 0.65, "snowfall hush is measurably softer in high frequencies than rain");
            Require(highRms > lowRms * 1.35, "synchronized wind gusts modulate storm audio energy");
            Require(vacRms < 1e-4, "vacuum silences snow and howling wind");
            if (argc > 2) WriteAudition(std::wstring(argv[2]) + L"\\meteo-neige-vent.wav", audition);
            std::printf("Weather audio: snow hush (rms %.4f vs rain %.4f, HF %.3f vs %.3f), gust swell (%.4f -> %.4f) and vacuum pass.\n",
                        snowRms, rainRms, snowHf, rainHf, lowRms, highRms);

            // Surface aeolian transport audio under clear sky (rain=0, snow=0): blowing sand/dust vs drifting ground snow.
            WorldSound calmDry; calmDry.presence = 1; calmDry.wind = 0.25f; calmDry.windGust = 0.85f;
            WorldSound sandDrift = calmDry; sandDrift.wind = 0.45f; sandDrift.windGust = 1.25f; sandDrift.surfaceSand = 0.90f;
            WorldSound snowDrift = calmDry; snowDrift.wind = 0.45f; snowDrift.windGust = 1.25f; snowDrift.snowCover = 1.0f; snowDrift.surfaceSnow = 0.90f;
            WorldSound vacSurface = sandDrift; vacSurface.presence = 0;
            double calmRms = 0, calmHf = 0, sandRms = 0, sandHf = 0, driftRms = 0, driftHf = 0, vacSurfRms = 0, vacSurfHf = 0;
            std::vector<float> surfAudition;
            weather.Reset();
            measure(calmDry, 120, calmRms, calmHf, argc > 2 ? &surfAudition : nullptr);
            measure(sandDrift, 150, sandRms, sandHf, argc > 2 ? &surfAudition : nullptr);
            measure(snowDrift, 150, driftRms, driftHf, argc > 2 ? &surfAudition : nullptr);
            measure(vacSurface, 80, vacSurfRms, vacSurfHf, nullptr);
            Require(sandRms > calmRms * 1.4 && driftRms > calmRms * 1.3, "blowing sand and drifting snow clearly enrich dry wind audio");
            Require(sandHf > driftHf * 1.2, "dry sand saltation carries crisper high-frequency grain texture than hushed drifting snow");
            Require(vacSurfRms < 1e-4, "vacuum silences surface saltation and spindrift audio");
            if (argc > 2) WriteAudition(std::wstring(argv[2]) + L"\\surface-vent-sable-neige.wav", surfAudition);
            std::printf("Surface wind audio: sand (rms %.4f, HF %.3f) vs snow spindrift (rms %.4f, HF %.3f) vs calm (%.4f) pass.\n",
                        sandRms, sandHf, driftRms, driftHf, calmRms);

            // Thruster ground downwash audio: rich low-mid ground buffet outside, hull-damped in cockpit, silent in vacuum.
            WorldSound washOut; washOut.presence = 1; washOut.downwash = 0.85f; washOut.surfaceSand = 0.75f; washOut.listener = SoundListener::Chase;
            WorldSound washCab = washOut; washCab.listener = SoundListener::Cockpit;
            WorldSound washVac = washOut; washVac.presence = 0;
            double washOutRms = 0, washOutHf = 0, washCabRms = 0, washCabHf = 0, washVacRms = 0, washVacHf = 0;
            weather.Reset();
            weather.SetMix(1.0f, 1.0f, 0.0f); // isolate exterior ambience bus from cabin stem
            measure(washOut, 140, washOutRms, washOutHf, nullptr);
            measure(washCab, 140, washCabRms, washCabHf, nullptr);
            measure(washVac, 80, washVacRms, washVacHf, nullptr);
            weather.SetMix(1.0f, 1.0f, 1.0f);
            Require(washOutRms > calmRms * 2.2, "thruster ground downwash generates strong turbulent wash energy");
            Require(washCabRms > 0.002 && washCabRms < washOutRms * 0.45, "cockpit insulation damps exterior thruster downwash cleanly");
            Require(washVacRms < 1e-4, "vacuum silences aerodynamic thruster downwash");
            std::printf("Downwash audio: chase (rms %.4f) vs cockpit (rms %.4f) and vacuum pass.\n", washOutRms, washCabRms);
        }
        {
            // World-space Lagrangian downwash physics: exact nozzle ray-ground placement, pitch gating,
            // gradual buildup (no pop-in), and lingering wind-drifted dissipation after throttle cut.
            DownwashSim sim;
            const double R = 6371000.0;
            const Vec3d up = { 0.0, 1.0, 0.0 };
            const Vec3d fwd = { 0.0, 0.0, 1.0 }; // ship forward (+Z), aft (-Z), crosswind (+X)
            const Vec3d crossWind = { 6.0, 0.0, 0.0 };
            const Vec3d shipPos = { 0.0, R + 10.0, 0.0 };
            const Vec3d camPos = { 0.0, R + 14.0, -18.0 };

            // 1. Nose pitched DOWN 30 deg -> aft engine points UP into sky -> ZERO ground impact or emission!
            DownwashJet skyJet = {};
            skyJet.mouthWorld = { 0.0, R + 10.0, -4.5 };
            skyJet.dirWorld = Normalize(Vec3d{ 0.0, 0.5, -0.8660254 });
            skyJet.radius = 0.31; skyJet.power = 1.0; skyJet.speed = 32.0; skyJet.weight = 1.0;
            DownwashSim::StepInput in = {};
            in.jets = &skyJet; in.jetCount = 1; in.shipPos = shipPos; in.shipForward = fwd;
            in.camPos = camPos; in.localWind = crossWind; in.planetRadius = R; in.groundElevation = 0.0;
            for (int k = 0; k < 30; ++k) sim.Step(1.0 / 30.0, in);
            Require(sim.AliveCount() == 0 && !sim.HasActiveImpact() && sim.AudioIntensity() < 1e-4f,
                    "aft exhaust aimed up into the sky produces zero ground blast");

            // 2. Nose pitched UP 30 deg -> aft engine strikes ground ~17 m BEHIND tail, not beneath ship!
            DownwashJet aftHit = skyJet;
            aftHit.dirWorld = Normalize(Vec3d{ 0.0, -0.5, -0.8660254 });
            in.jets = &aftHit;
            sim.Step(1.0 / 30.0, in);
            Require(sim.HasActiveImpact() && sim.ImpactCenter().z < -16.0,
                    "pitched-up aft exhaust hits terrain far behind the tail nozzle");
            const uint32_t earlyAlive = sim.AliveCount();
            Require(earlyAlive > 0 && earlyAlive < 25, "downwash builds up gradually rather than popping in");

            // 3. Run 1.5 s of steady hover blast -> rich particle cloud, then CUT engines completely!
            for (int k = 0; k < 45; ++k) sim.Step(1.0 / 30.0, in);
            const uint32_t fullAlive = sim.AliveCount();
            Require(fullAlive > 40 && sim.AudioIntensity() > 0.25f, "sustained low blast builds full cloud and audio");

            std::vector<DownwashParticleGpu> gpu(DownwashSim::MaxParticles);
            auto meanX = [&](uint32_t count) {
                double sx = 0.0;
                for (uint32_t i = 0; i < count; ++i) sx += gpu[i].posAge.x;
                return count > 0 ? sx / count : 0.0;
            };
            const uint32_t upCut = sim.Upload(gpu.data(), camPos, { 1,0,0 }, { 0,0,1 }, { 0,1,0 });
            Require(upCut == fullAlive, "compact upload writes exact alive count");
            const double xAtCut = meanX(upCut);

            // Cut engines for 1.2 s: particles must linger independently in world space & drift downwind (+X)!
            in.jetCount = 0; in.allowEmit = false;
            for (int k = 0; k < 36; ++k) sim.Step(1.0 / 30.0, in);
            const uint32_t lingerAlive = sim.AliveCount();
            const uint32_t upDrift = sim.Upload(gpu.data(), camPos, { 1,0,0 }, { 0,0,1 }, { 0,1,0 });
            const double xAfterDrift = meanX(upDrift);
            Require(lingerAlive > fullAlive / 3 && lingerAlive < fullAlive,
                    "particles linger and dissipate non-uniformly after engine cutoff");
            Require(xAfterDrift > xAtCut + 1.5, "lingering world-space cloud drifts downwind after throttle cut");

            // After 7 s total without thrust, every particle finishes dissolving cleanly and Upload writes 0.
            for (int k = 0; k < 210; ++k) sim.Step(1.0 / 30.0, in);
            Require(sim.AliveCount() == 0 && sim.AudioIntensity() < 0.01f
                    && sim.Upload(gpu.data(), camPos, { 1,0,0 }, { 0,0,1 }, { 0,1,0 }) == 0,
                    "lingering downwash cloud and audio eventually clear completely");
            std::printf("Downwash physics: sky-aimed zero, pitched impact z=%.1f m, buildup (%u -> %u), linger (%u, drift +%.1f m) pass.\n",
                        aftHit.mouthWorld.z - 17.3, earlyAlive, fullAlive, lingerAlive, xAfterDrift - xAtCut);
        }
        ImmersionChecks(argv[1],argc>2?argv[2]:nullptr);
        WeaponAudioChecks(argv[1],argc>2?argv[2]:nullptr);
    }
    std::printf("Walking: idle, pace, diagonals, frame rates, steps, crouch, gravity, slopes, wall and water checks pass.\n");
}
