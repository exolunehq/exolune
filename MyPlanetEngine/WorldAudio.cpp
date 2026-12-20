#include "WorldAudio.h"
#include "RoverDynamics.h"
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <stdexcept>

namespace {
    constexpr float Pi = 3.14159265358979323846f;
    float Clamp(float x) { return std::min(std::max(x,0.0f),1.0f); }
    float Coefficient(float hz) { return 1.0f - std::exp(-2.0f*Pi*hz/48000.0f); }
    std::vector<float> LoadWave(const std::wstring& file,unsigned channels=1) {
        FILE* f = nullptr;
        if (_wfopen_s(&f,file.c_str(),L"rb") || !f) throw std::runtime_error("Missing recording in assets/audio.");
        char header[12];
        if (fread(header,1,12,f)!=12 || std::memcmp(header,"RIFF",4) || std::memcmp(header+8,"WAVE",4)) {
            fclose(f); throw std::runtime_error("Invalid audio RIFF header.");
        }
        bool format = false;
        std::vector<float> samples;
        for (char id[4]; fread(id,1,4,f)==4;) {
            uint32_t size = 0;
            if (fread(&size,4,1,f)!=1 || size > 8*1024*1024) break;
            if (!std::memcmp(id,"fmt ",4)) {
                struct Format { uint16_t kind,channels; uint32_t rate,bytes; uint16_t align,bits; } fmt = {};
                if (size < sizeof(fmt) || fread(&fmt,sizeof(fmt),1,f)!=1) break;
                format = fmt.kind==1 && fmt.channels==channels && fmt.rate==48000 && fmt.bits==16 && fmt.align==2*channels;
                fseek(f,long(size-sizeof(fmt)),SEEK_CUR);
            } else if (!std::memcmp(id,"data",4)) {
                if (!format || size % (2*channels)) break;
                std::vector<int16_t> pcm(size/2);
                if (fread(pcm.data(),1,size,f)!=size) break;
                samples.resize(pcm.size());
                for (size_t i=0;i<pcm.size();++i) samples[i]=pcm[i]/32768.0f;
            } else fseek(f,size,SEEK_CUR);
            if (size & 1) fseek(f,1,SEEK_CUR);
        }
        fclose(f);
        if (samples.size()<64) throw std::runtime_error("Expected PCM16 at 48 kHz with the bank's channel count.");
        return samples;
    }

    // At load time excite a small bank of damped floor modes with each real
    // shoe recording. Keep its heel/toe timing and shorten loose stone scuff.
    // Frequencies in Hz, amplitude decay times in ms. The dry gain is RMS
    // referred to a 100 ms contact, so a resonant deck cannot dominate the mix.
    std::vector<float> DeckStep(const std::vector<float>& shoe,unsigned deck) {
        struct Tone { float cutoff,scuffMs,level; struct Mode { float hz,ms,gain; } modes[3]; };
        static constexpr Tone tones[]={
            {4340,106,.116f, {{ 93, 7,.62f},{309, 5,.67f},{ 839,4,.26f}}}, // paving
            {1240, 67,.111f, {{147, 9,1.25f},{348,7,1.12f},{798,5,.24f}}}, // wood
            {6500, 78,.117f, {{217,13,.85f},{716,11,.42f},{1429,7,.25f}}}, // metal
            {6250, 41,.112f, {{139, 7,.74f},{445, 5,.33f},{1360,3,.18f}}}, // tile
            { 485,143,.071f, {{ 94, 7,1.2f},{171, 6,.69f},{ 365,4,.15f}}}  // soft
        };
        static_assert(sizeof(tones)/sizeof(tones[0])+1==unsigned(FootDeck::Count),"Missing floor response");
        const auto& tone=tones[deck-1];
        struct Pole { float a,b,drive,last,prev; } poles[3]={};
        for(unsigned j=0;j<3;++j) {
            const auto mode=tone.modes[j];
            const float r=std::exp(-1000.f/(mode.ms*WorldAudio::Rate)), w=2*Pi*mode.hz/WorldAudio::Rate;
            poles[j]={2*r*std::cos(w),-r*r,.235f*mode.gain*std::sin(w)*std::sqrt(2*(1-r*r))};
        }
        std::vector<float> pcm(shoe.size()+WorldAudio::Rate/8);
        const float k=Coefficient(tone.cutoff), decay=std::exp(-1000.f/(tone.scuffMs*WorldAudio::Rate));
        const size_t toe=shoe.size()/6; // low-frequency weight transfer, 49-57 ms after the heel
        float scuff=1,sole=0,energy=0,peak=0,roll=0,heel=0;
        for(size_t i=0;i<pcm.size();++i) {
            const float input=i<shoe.size()?shoe[i]:0.f;
            sole+=k*(input-sole);
            heel+=.021f*(sole-heel);
            roll+=.040f*((i>=toe && i<shoe.size()+toe?shoe[i-toe]:0.f)-roll);
            float value=(.11f+.89f*scuff)*sole+.75f*roll+.50f*heel;
            for(auto& pole:poles) {
                const float y=pole.a*pole.last+pole.b*pole.prev+pole.drive*input;
                pole.prev=pole.last; pole.last=y;
                value+=y;
            }
            scuff*=decay;
            pcm[i]=value;
            energy+=value*value;
            peak=std::max(peak,std::abs(value));
        }
        const float gain=std::min(.72f/std::max(peak,1.e-6f),tone.level*std::sqrt(.1f*WorldAudio::Rate/std::max(energy,1.e-6f)));
        for(float& value:pcm)value*=gain;
        return pcm;
    }
}

float WorldAudio::Random() {
    mGameSeed ^= mGameSeed<<13; mGameSeed ^= mGameSeed>>17; mGameSeed ^= mGameSeed<<5;
    return float(mGameSeed>>8)*(1.0f/16777216.0f);
}
float WorldAudio::Noise() {
    mAudioSeed ^= mAudioSeed<<13; mAudioSeed ^= mAudioSeed>>17; mAudioSeed ^= mAudioSeed<<5;
    return float(int32_t(mAudioSeed))*(1.0f/2147483648.0f);
}

void WorldAudio::Initialize(const std::wstring& directory) {
    const wchar_t* names[] = {L"soil",L"grass",L"gravel",L"rock",L"sand",L"snow"};
    static_assert(sizeof(names)/sizeof(names[0])==FootContact::Count,"Footstep banks must match the contact contract.");
    for (unsigned surface=0;surface<FootContact::Count;++surface)
        for (unsigned take=0;take<FootVariants;++take)
            mClips[surface*FootVariants+take].samples=LoadWave(directory+L"\\step-"+names[surface]+L"-"+std::to_wstring(take)+L".wav");
    for(unsigned deck=1;deck<unsigned(FootDeck::Count);++deck)
        for(unsigned take=0;take<FootVariants;++take)
            mClips[(FootContact::Count+deck-1)*FootVariants+take].samples=
                DeckStep(mClips[unsigned(FootSurface::Rock)*FootVariants+take].samples,deck);
    mLastFoot.fill(FootVariants);
    for (unsigned i=0;i<BirdCount;++i) mClips[Bird0+i].samples=LoadWave(directory+L"\\bird"+std::to_wstring(i)+L".wav");
    const auto folder=directory+L"\\immersion\\", bank=folder+L"bank.ini";
    const wchar_t* roles[]={L"reactor",L"cabin",L"airflow",L"entry",L"foliage",L"breath",L"radio"};
    static_assert(sizeof(roles)/sizeof(roles[0])==LayerCount,"Each layer needs a bank role.");
    if(GetPrivateProfileIntW(L"bank",L"format",0,bank.c_str())!=1 ||
       GetPrivateProfileIntW(L"bank",L"sample_rate",0,bank.c_str())!=Rate)
        throw std::runtime_error("Invalid immersion audio manifest.");
    for(unsigned i=0;i<LayerCount;++i) {
        Stem& stem=mStem[i];
        stem.channels=GetPrivateProfileIntW(roles[i],L"channels",0,bank.c_str());
        const unsigned gain=GetPrivateProfileIntW(roles[i],L"gain_percent",999,bank.c_str());
        if((stem.channels!=1 && stem.channels!=2) || gain>200)
            throw std::runtime_error("Invalid immersion audio layer.");
        stem.nominal=gain*.01f;
        const std::wstring file=folder+roles[i]+L".wav";
        if(GetFileAttributesW(file.c_str())==INVALID_FILE_ATTRIBUTES && GetLastError()==ERROR_FILE_NOT_FOUND)
            SynthesizeLayer(Layer(i),stem);
        else
            stem.pcm=LoadWave(file,stem.channels);
        stem.frames=unsigned(stem.pcm.size()/stem.channels);
    }
    // A missing cue take stays silent: source-only checkouts keep every continuous layer.
    const wchar_t* cues[]={L"hatch_open",L"hatch_close",L"gear_down",L"gear_up",L"wings",L"ignition",L"touchdown",L"boom"};
    static_assert(sizeof(cues)/sizeof(cues[0])==unsigned(ShipCue::Count),"Each ship cue needs a bank role.");
    for(unsigned i=0;i<unsigned(ShipCue::Count);++i) {
        const unsigned gain=GetPrivateProfileIntW(cues[i],L"gain_percent",999,bank.c_str());
        const unsigned reach=GetPrivateProfileIntW(cues[i],L"reach_m",0,bank.c_str());
        if(gain>200 || reach<1) throw std::runtime_error("Invalid ship cue in the immersion audio manifest.");
        mCueGain[i]=gain*.01f; mCueReach[i]=float(reach);
        const std::wstring file=folder+cues[i]+L".wav";
        if(GetFileAttributesW(file.c_str())!=INVALID_FILE_ATTRIBUTES) mClips[Cue0+i].samples=LoadWave(file);
    }
    // A small resonant wetland call; procedural, not a recording of a species absent from the simulation.
    auto& frog=mClips[Frog].samples; frog.resize(Rate);
    double phase=0;
    for (unsigned i=0;i<frog.size();++i) {
        const double t=double(i)/Rate, pulse=std::pow(std::max(std::sin(2*Pi*6*t),0.0),3.0);
        phase+=2*Pi*(270+70*std::exp(-t*6))/Rate;
        frog[i]=float(0.3*pulse*std::sin(Pi*t)*std::sin(phase+1.7*std::sin(phase*2)));
    }
    auto& thunder=mClips[Thunder].samples; thunder.resize(Rate*6);
    float low=0, high=0;
    const float kl=Coefficient(110), kh=Coefficient(600);
    for (unsigned i=0;i<thunder.size();++i) {
        const float t=float(i)/Rate, n=Noise(); low+=(n-low)*kl; high+=(n-high)*kh;
        const float envelope=(1-std::exp(-t*3))*std::exp(-t*0.8f)*std::min((6-t)*2,1.0f);
        thunder[i]=(low*7+high)*envelope*0.6f;
    }
    // Crisp architectural latch click + gentle wood/track glide for interactive city doors.
    uint32_t initSeed = 0x61b2c3d4u;
    auto initNoise = [&]() {
        initSeed ^= initSeed << 13; initSeed ^= initSeed >> 17; initSeed ^= initSeed << 5;
        return float(int32_t(initSeed)) * (1.0f / 2147483648.0f);
    };
    auto synthDoor=[&](std::vector<float>& buf,bool closing){
        const float dur=closing?0.62f:0.48f;
        buf.resize(unsigned(Rate*dur));
        float gLow=0, gAir=0;
        const float kGL=Coefficient(380), kGA=Coefficient(2600);
        for(unsigned i=0;i<buf.size();++i){
            const float t=float(i)/Rate, n=initNoise();
            gLow+=(n-gLow)*kGL; gAir+=(n-gAir)*kGA;
            const float glideEnv=std::sin(Pi*Clamp(t/(closing?0.52f:0.46f)))*0.16f;
            float s=(gLow*1.4f+(gAir-gLow)*0.45f)*glideEnv;
            if(!closing){
                // Crisp handle latch click at t=0..0.03s
                const float cEnv=std::exp(-t*110.0f);
                s+=(0.42f*std::sin(2*Pi*1350*t)+0.35f*std::sin(2*Pi*440*t)+0.30f*gAir)*cEnv*0.55f;
            } else if(t>=0.44f){
                // Warm solid timber latch thud at t=0.44..0.60s
                const float dt=t-0.44f;
                const float tEnv=std::exp(-dt*42.0f), kEnv=std::exp(-dt*140.0f);
                s+=(0.55f*std::sin(2*Pi*165*dt)*tEnv+(0.38f*std::sin(2*Pi*960*dt)+0.25f*gAir)*kEnv)*0.65f;
            }
            buf[i]=s;
        }
    };
    synthDoor(mClips[DoorOpen].samples,false);
    synthDoor(mClips[DoorClose].samples,true);

    // Grounded EM sidearm bank (assets/audio/weapon/*.wav). Missing files fall back to minimal procedural transients.
    const std::wstring weaponDir = directory + L"\\weapon\\";
    auto loadOrFallback = [&](unsigned slot, const wchar_t* name, float fallbackSec, float f0, float f1) {
        const std::wstring path = weaponDir + name;
        if (GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES) {
            mClips[slot].samples = LoadWave(path);
            return;
        }
        auto& buf = mClips[slot].samples;
        buf.resize(unsigned(Rate * fallbackSec));
        float lp = 0.0f;
        const float k = Coefficient(3200.0f);
        double ph = 0.0;
        for (unsigned i = 0; i < buf.size(); ++i) {
            const float t = float(i) / Rate;
            const float n = initNoise();
            lp += (n - lp) * k;
            const float f = f1 + (f0 - f1) * std::exp(-t * 28.0f);
            ph += 2.0 * Pi * f / Rate;
            buf[i] = (0.45f * float(std::sin(ph)) + 0.55f * (n - lp)) * std::exp(-t / (fallbackSec * 0.28f)) * 0.5f;
        }
    };
    for (unsigned i = 0; i < ShotVariants; ++i) {
        loadOrFallback(ShotAir0 + i, (L"em_shot_air_" + std::to_wstring(i) + L".wav").c_str(), 0.35f, 180.0f, 60.0f);
        loadOrFallback(ShotMech0 + i, (L"em_shot_mech_" + std::to_wstring(i) + L".wav").c_str(), 0.25f, 1600.0f, 3200.0f);
    }
    const wchar_t* foleyNames[] = { L"em_equip.wav", L"em_stow.wav", L"em_dryfire.wav", L"em_reload.wav", L"em_ads.wav" };
    static_assert(sizeof(foleyNames) / sizeof(foleyNames[0]) == unsigned(WeaponFoleyKind::Count), "Missing weapon foley name.");
    for (unsigned i = 0; i < unsigned(WeaponFoleyKind::Count); ++i)
        loadOrFallback(Foley0 + i, foleyNames[i], 0.20f, 1800.0f, 1100.0f);
    loadOrFallback(HitMetal0, L"em_hit_metal_0.wav", 0.28f, 2400.0f, 1600.0f);
    loadOrFallback(HitMetal0 + 1, L"em_hit_metal_1.wav", 0.28f, 2800.0f, 1850.0f);
    loadOrFallback(HitStone0, L"em_hit_stone_0.wav", 0.24f, 1200.0f, 400.0f);
    loadOrFallback(HitStone0 + 1, L"em_hit_stone_1.wav", 0.24f, 1400.0f, 480.0f);
    loadOrFallback(HitDirt, L"em_hit_dirt.wav", 0.20f, 160.0f, 55.0f);
    loadOrFallback(HitWood, L"em_hit_wood.wav", 0.20f, 580.0f, 240.0f);
    loadOrFallback(HitWater, L"em_hit_water.wav", 0.34f, 320.0f, 620.0f);
    loadOrFallback(HitRicochet, L"em_ricochet.wav", 0.28f, 4100.0f, 1200.0f);

    // Automated lunar pad clamshell dome spatialized mechanical & pneumatic cues (assets/audio/dome/*.wav).
    const std::wstring domeDir = directory + L"\\dome\\";
    auto loadDomeClip = [&](unsigned slot, const wchar_t* name, float fallbackSec, float f0, float f1) {
        const std::wstring path = domeDir + name;
        if (GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES) {
            mClips[slot].samples = LoadWave(path);
            return;
        }
        auto& buf = mClips[slot].samples;
        buf.resize(unsigned(Rate * fallbackSec));
        float lp = 0.0f;
        const float k = Coefficient(1600.0f);
        double ph = 0.0;
        for (unsigned i = 0; i < buf.size(); ++i) {
            const float t = float(i) / Rate, n = initNoise();
            lp += (n - lp) * k;
            const float f = f1 + (f0 - f1) * std::exp(-t * 4.0f);
            ph += 2.0 * Pi * f / Rate;
            buf[i] = (0.45f * float(std::sin(ph)) + 0.45f * lp) * std::exp(-t / (fallbackSec * 0.45f)) * 0.45f;
        }
    };
    loadDomeClip(Dome0 + unsigned(DomeCueKind::Warning), L"dome_warning.wav", 1.05f, 1175.0f, 784.0f);
    loadDomeClip(Dome0 + unsigned(DomeCueKind::Vent),    L"dome_vent.wav",    1.20f, 2200.0f, 650.0f);
    loadDomeClip(Dome0 + unsigned(DomeCueKind::Seal),    L"dome_seal.wav",    0.65f, 160.0f,  58.0f);

    mDomeDrive.channels = 1;
    mDomeDrive.nominal = 0.62f;
    const std::wstring drivePath = domeDir + L"dome_drive_loop.wav";
    if (GetFileAttributesW(drivePath.c_str()) != INVALID_FILE_ATTRIBUTES) {
        mDomeDrive.pcm = LoadWave(drivePath, 1);
    } else {
        const unsigned frames = unsigned(Rate * 1.6f);
        mDomeDrive.pcm.resize(frames);
        float lp = 0.0f;
        const float k = Coefficient(140.0f);
        for (unsigned i = 0; i < frames; ++i) {
            const float t = float(i) / Rate, n = initNoise();
            lp += (n - lp) * k;
            mDomeDrive.pcm[i] = 0.35f * lp + 0.14f * float(std::sin(2.0 * Pi * 45.0 * t)) + 0.08f * float(std::sin(2.0 * Pi * 90.0 * t));
        }
    }
    mDomeDrive.frames = unsigned(mDomeDrive.pcm.size());

    // The pawl releases before the carriage moves. On closing, the stop
    // excites the heavier frame first and the catch engages a moment later.
    for(unsigned clip:{RoverUnlock,RoverLock}) {
        auto& pcm=mClips[clip].samples;
        pcm.assign(Rate/5,0.f);
        const bool latch=clip==RoverLock;
        float grit=0;
        const float k=Coefficient(2400);
        for(unsigned i=0;i<pcm.size();++i) {
            const float t=float(i)/Rate;
            const float stop=t-(latch?0.f:.026f), pawl=t-(latch?.047f:0.f);
            grit+=k*(initNoise()-grit);
            if(stop>=0) pcm[i]=(latch?.31f:.14f)*std::exp(-36*stop)*
                (std::sin(2*Pi*104*stop)+.46f*std::sin(2*Pi*291*stop)+.56f*grit);
            if(pawl>=0) pcm[i]+=.23f*std::exp(-99*pawl)*
                (std::sin(2*Pi*519*pawl)+.42f*std::sin(2*Pi*1381*pawl)+.90f*grit);
        }
    }
}

bool WorldAudio::Push(const Event& e) {
    const unsigned write=mWrite.load(std::memory_order_relaxed), next=(write+1)%Queue;
    if (next==mRead.load(std::memory_order_acquire)) return false;
    mQueue[write]=e;
    mWrite.store(next,std::memory_order_release);
    return true;
}

void WorldAudio::Reset() {
    mLastUpdate=0;
    mAccess={};
    mSeated=false;
    mSlideRate=0;
    mEpoch.fetch_add(1);
    mBirdWait=2; mFrogWait=4;
}
void WorldAudio::SetMix(float steps,float ambience,float ship) {
    mFootMix=Clamp(steps); mAmbienceMix=Clamp(ambience); mShipMix=Clamp(ship);
}
void WorldAudio::Cue(ShipCue cue,const double position[3],float gain,float pitch) {
    const unsigned i=unsigned(cue);
    Event e; e.clip=Cue0+i; e.epoch=mEpoch.load(); e.ship=true;
    e.gain=gain*mCueGain[i]; e.pitch=pitch; e.reach=mCueReach[i];
    for(int j=0;j<3;++j) e.position[j]=position[j];
    Push(e);
}
void WorldAudio::Door(bool opening,bool sliding,const double position[3]) {
    Event e; e.clip=opening?DoorOpen:DoorClose; e.epoch=mEpoch.load();
    e.gain=sliding?0.42f:0.55f; e.pitch=sliding?1.22f:0.96f+0.08f*Random();
    e.cutoff=sliding?11000.0f:8500.0f; e.reach=12.0f;
    for(int j=0;j<3;++j) e.position[j]=position[j];
    Push(e);
}
void WorldAudio::FireWeapon(const double position[3], float overhead, float enclosure, float gain) {
    unsigned take = unsigned(Random() * (mLastShot < ShotVariants ? ShotVariants - 1 : ShotVariants));
    if (mLastShot < ShotVariants && take >= mLastShot) ++take;
    mLastShot = take;
    const float clampedGain = std::min(std::max(gain, 0.0f), 1.6f);
    const unsigned ep = mEpoch.load();
    // 1. Structure-borne rail kick + titanium slide cycle + subtle capacitor recharge (direct, audible in vacuum).
    Event mech;
    mech.clip = ShotMech0 + take;
    mech.epoch = ep;
    mech.weapon = true;
    mech.directOnly = true;
    mech.gain = 0.68f * clampedGain;
    mech.pitch = 0.985f + 0.03f * Random();
    mech.pan = 0.08f;
    mech.cutoff = 16000.0f;
    Push(mech);
    // 2. Exterior coil-discharge snap + Mach 2.8 supersonic crack (air-coupled, silent in vacuum, feeds shelter room).
    Event air;
    air.clip = ShotAir0 + take;
    air.epoch = ep;
    air.weapon = true;
    air.weaponAir = true;
    air.gain = 0.92f * clampedGain;
    air.pitch = 0.98f + 0.04f * Random();
    air.cutoff = 17500.0f;
    air.reach = 20.0f;
    air.shelterSend = Clamp(0.18f * Clamp(overhead) + 0.82f * Clamp(enclosure));
    for (int j = 0; j < 3; ++j) air.position[j] = position[j];
    Push(air);
}
void WorldAudio::WeaponFoley(WeaponFoleyKind kind, float gain) {
    const unsigned idx = unsigned(kind);
    if (idx >= unsigned(WeaponFoleyKind::Count)) return;
    Event e;
    e.clip = Foley0 + idx;
    e.epoch = mEpoch.load();
    e.weapon = true;
    e.directOnly = true;
    e.gain = (kind == WeaponFoleyKind::Ads ? 0.34f : 0.62f) * std::min(std::max(gain, 0.0f), 1.5f);
    e.pitch = 0.985f + 0.03f * Random();
    e.pan = 0.10f;
    e.cutoff = 15500.0f;
    Push(e);
}
void WorldAudio::WeaponImpact(const double position[3], EmImpactMaterial material, bool ricochet, float gain) {
    const float clampedGain = std::min(std::max(gain, 0.0f), 1.6f);
    const unsigned ep = mEpoch.load();
    mLastHit = (mLastHit + 1u) & 1u;
    Event e;
    e.epoch = ep;
    e.weapon = true;
    e.weaponAir = true;
    e.reach = 22.0f;
    e.gain = 0.78f * clampedGain;
    e.pitch = 0.95f + 0.10f * Random();
    e.cutoff = 16000.0f;
    switch (material) {
    case EmImpactMaterial::Metal:
        e.clip = HitMetal0 + mLastHit;
        e.gain = 0.84f * clampedGain;
        break;
    case EmImpactMaterial::Glass:
        e.clip = HitStone0 + mLastHit;
        e.pitch *= 1.24f;
        e.gain = 0.74f * clampedGain;
        break;
    case EmImpactMaterial::Wood:
        e.clip = HitWood;
        break;
    case EmImpactMaterial::Water:
        e.clip = HitWater;
        e.gain = 0.80f * clampedGain;
        break;
    case EmImpactMaterial::Dirt:
    case EmImpactMaterial::Grass:
        e.clip = HitDirt;
        break;
    case EmImpactMaterial::Sand:
    case EmImpactMaterial::Snow:
        e.clip = HitDirt;
        e.pitch *= 1.12f;
        e.gain = 0.66f * clampedGain;
        break;
    case EmImpactMaterial::Regolith:
    case EmImpactMaterial::Stone:
    default:
        e.clip = HitStone0 + mLastHit;
        break;
    }
    for (int j = 0; j < 3; ++j) e.position[j] = position[j];
    Push(e);
    if (ricochet) {
        Event r;
        r.clip = HitRicochet;
        r.epoch = ep;
        r.weapon = true;
        r.weaponAir = true;
        r.reach = 26.0f;
        r.gain = 0.68f * clampedGain;
        r.pitch = 0.94f + 0.14f * Random();
        r.cutoff = 16500.0f;
        for (int j = 0; j < 3; ++j) r.position[j] = position[j];
        Push(r);
    }
}
void WorldAudio::DomeCue(DomeCueKind kind, const double position[3], float airCoupling, float structureCoupling, float gain) {
    const unsigned idx = unsigned(kind);
    if (idx >= unsigned(DomeCueKind::Count)) return;
    Event e;
    e.clip = Dome0 + idx;
    e.epoch = mEpoch.load();
    e.dome = true;
    e.domeAir = Clamp(airCoupling);
    e.domeStruct = Clamp(structureCoupling);
    e.gain = std::min(std::max(gain, 0.0f), 1.6f) * (kind == DomeCueKind::Warning ? 0.62f : kind == DomeCueKind::Vent ? 0.78f : 0.85f);
    e.pitch = 0.985f + 0.03f * Random();
    e.cutoff = kind == DomeCueKind::Vent ? 15000.0f : 12000.0f;
    e.reach = kind == DomeCueKind::Warning ? 42.0f : 32.0f;
    for (int j = 0; j < 3; ++j) e.position[j] = position[j];
    Push(e);
}
void WorldAudio::RequestRadio() { mRadioRequest.store(mEpoch.load()+1); }

// Public source-only builds use original procedural textures in the same layer slots as the local production takes.
// Generate them once. The receiver acknowledges the link with a squelch and two tones.
void WorldAudio::SynthesizeLayer(Layer id,Stem& stem) {
    const float seconds=id==Breath?4.4f:id==Radio?.72f:3.0f;
    const unsigned frames=unsigned(Rate*seconds);
    stem.pcm.resize(frames*stem.channels);
    uint32_t seed=0x93e38bc1u+unsigned(id);
    float low[2]={}, body[2]={}, air[2]={}, soft[2]={}, peak=0;
    const float kLow=Coefficient(92), kBody=Coefficient(580), kAir=Coefficient(3350), kSoft=Coefficient(8200);
    double energy=0;
    for(unsigned i=0;i<frames;++i) {
        const float t=float(i)/Rate, cycle=t/seconds;
        const float gust=.77f+.13f*std::sin(2*Pi*cycle)+.1f*std::sin(6*Pi*cycle);
        const float edge=std::min(1.0f,float(std::min(i,frames-1-i))/(Rate*.025f));
        const float breathing=std::sin(2*Pi*cycle);
        for(unsigned c=0;c<stem.channels;++c) {
            seed^=seed<<13; seed^=seed>>17; seed^=seed<<5;
            const float n=float(int32_t(seed))*(1.0f/2147483648.0f);
            low[c]+=(n-low[c])*kLow; body[c]+=(n-body[c])*kBody;
            air[c]+=(n-air[c])*kAir; soft[c]+=(n-soft[c])*kSoft;
            float sample=0;
            switch(id) {
            case Reactor: sample=4*low[c]+.14f*std::sin(2*Pi*69*t); break;
            case Cabin: sample=body[c]+.018f*std::sin(2*Pi*117*t); break;
            case Airflow: sample=(3*low[c]+air[c]-body[c])*gust; break;
            case Entry: sample=(4*low[c]+body[c])*(.7f+.3f*std::sin(2*Pi*17*t)); break;
            case Foliage: sample=(soft[c]-body[c])*(.3f+2*std::abs(body[c]))*gust; break;
            case Breath: sample=(air[c]-.5f*body[c])*std::pow(std::abs(breathing),2.0f)*(breathing>0?.72f:1.0f); break;
            case Radio: {
                const float tones=std::sin(2*Pi*(t<.31f?760:990)*t);
                const float pulse=std::max(0.0f,1-std::abs(t-.23f)/.065f)+std::max(0.0f,1-std::abs(t-.43f)/.065f);
                sample=(air[c]-body[c])*(.12f+.6f*std::exp(-t*18))+.22f*tones*pulse;
                break;
            }
            default: break;
            }
            sample*=edge;
            stem.pcm[i*stem.channels+c]=sample;
            peak=std::max(peak,std::abs(sample)); energy+=sample*sample;
        }
    }
    const float gain=std::min(.8f/std::max(peak,.001f),.14f/float(std::sqrt(energy/stem.pcm.size())));
    for(float& sample:stem.pcm) sample*=gain;
}

// Game thread. Follow actual door travel in both directions. The pilot's
// progress crosses each support once, independently of the render cadence.
void WorldSound::SetRover(const RoverDynamics& rover,float effort,bool chase) {
    // Both views retain the seat feed. There is no wheel-to-air path in vacuum.
    roverSeat=chase?.48f:1.f;
    roverScout=rover.scout;
    roverLoad=std::max(-1.f,std::min(1.f,effort));
    roverShock=Clamp(float(rover.shock));
    roverSpeed=0;
    roverContact[0]=roverContact[1]=roverScrub[0]=roverScrub[1]=0;
    roverTravel={};
    const float weight=2.f/rover.WheelCount();
    for(unsigned i=0;i<rover.wheels.size();++i) {
        if(!rover.HasAxle(i/2))continue;
        const auto& w=rover.wheels[i];
        const float support=w.travel<=-RoverDynamics::Travel?0.f:weight*Clamp(float(w.load));
        roverTravel[i]=float(w.travel);
        roverSpeed+=.5f*weight*float(std::abs(w.angularSpeed)*RoverDynamics::WheelRadius);
        roverContact[i%2]+=support;
        roverScrub[i%2]+=support*Clamp(float(std::abs(w.slip))/.72f);
    }
}

void WorldAudio::UpdateRoverAccess(const WorldSound& s,float dt) {
    const float door=Clamp(s.roverDoor), board=Clamp(s.roverBoard);
    float rate=0;
    if(s.roverAccess && mAccess.active && dt>0) {
        rate=Clamp(.44f*std::abs(door-mAccess.door)/dt);
        auto latch=[&](unsigned clip,float gain,float pitch){
            Event e;
            e.clip=clip; e.epoch=mEpoch.load(); e.ship=e.directOnly=true;
            e.pan=-.08f-.20f*board; e.gain=gain*(.73f+.27f*board);
            e.cutoff=1600+1400*board; e.pitch=pitch;
            Push(e);
        };
        if(mAccess.door<=.002f && door>.002f) latch(RoverUnlock,.62f,1.f);
        if(mAccess.door<.995f && door>=.995f) latch(RoverLock,.23f,.84f);
        if(mAccess.door>.002f && door<=.002f) latch(RoverLock,.65f,1.f);
        auto crossed=[&](float at){ return (mAccess.board<at)!=(board<at); };
        for(float at:{.32f,.44f,.57f})
            if(crossed(at)) Step(FootContact(FootDeck::Metal,.89f),.80f);
        if(crossed(.74f)) Step(FootContact(FootDeck::Soft,.94f),board>mAccess.board?.68f:.31f);
        if(crossed(.88f)) latch(RoverUnlock,.14f,.78f);
    }
    mAccess={door,board,s.roverAccess};
    mSlideRate.store(rate,std::memory_order_relaxed);

    // Damper travel is measured independently on each side. Suppress the
    // first sample after boarding, a teleport or a change of focus.
    const bool seated=s.roverSeat>0 && !s.roverAccess;
    for(unsigned side=0;side<2;++side){
        float velocity=0;
        if(seated && mSeated && dt>0)
            for(unsigned i=side;i<s.roverTravel.size();i+=2)
                velocity=std::max(velocity,std::abs(s.roverTravel[i]-mLastTravel[i])/dt);
        mSide[side].stroke.store(Clamp((velocity-.035f)/.92f),std::memory_order_relaxed);
        mSide[side].contact.store(s.roverContact[side],std::memory_order_relaxed);
        mSide[side].scrub.store(s.roverScrub[side],std::memory_order_relaxed);
    }
    mSeated=seated;
    mLastTravel=s.roverTravel;
}

void WorldAudio::UpdateImmersion(const WorldSound& s) {
    const bool cabin=s.listener==SoundListener::Cockpit, helmet=s.listener==SoundListener::Helmet;
    const bool flying=cabin || s.listener==SoundListener::Chase;
    const float engine=flying?Clamp(s.engine):0.0f;
    const float coupling=cabin?1.0f:Clamp(s.flightDensity);
    // Equivalent airspeed already includes density. A stationary ship and an airless body have no pressure wash.
    const float flow=flying && s.flightDensity>0 ? Clamp((s.equivalentAirspeed-4.0f)/165.0f) : 0.0f;
    const float heat=Clamp(s.heat)*std::min(3.0f*flow,1.0f);
    const float exertion=Clamp(s.exertion);
    auto drive=[&](Layer which,float gain,float pitch,float hz) {
        Stem& stem=mStem[which];
        stem.gainTarget.store(gain,std::memory_order_relaxed);
        stem.rateTarget.store(pitch,std::memory_order_relaxed);
        stem.filterTarget.store(Coefficient(hz),std::memory_order_relaxed);
    };
    // The Navigator retains its resonant drive. Every cockpit has the same airflow, entry and cabin vocabulary.
    const float seat=s.roverSeat*(s.roverAccess?Clamp(4.f*(s.roverBoard-.65f)):1.f);
    if(seat>0){
        // Magnetic turbulence and circulation use the resident recordings.
        // The small sealed cab has a faster, quieter fan than the shuttle.
        const float run=Clamp(s.roverSpeed/float(RoverDynamics::MaxForward(s.roverScout)));
        const float power=Clamp(s.roverLoad);
        drive(Cabin,.46f*seat,s.roverScout?1.16f:1.04f,2100.f);
        drive(Reactor,seat*(.36f*power+.12f*run),.62f+.67f*run+(s.roverScout?.13f:0.f),640.f+450.f*run);
    }else{
        drive(Reactor,(s.navigator?0.0f:engine)*coupling,0.86f+0.23f*engine,cabin?1300.0f:14000.0f);
        drive(Cabin,cabin?1.0f:0.0f,1.0f,10500.0f);
    }
    drive(Airflow,flow*(cabin?.50f:1.0f),.89f+.16f*flow,cabin?2100.0f:14000.0f);
    drive(Entry,heat*(cabin?.73f:1.0f),.94f+.11f*heat,cabin?3100.0f:13000.0f);
    const float room=Clamp(s.enclosure);
    drive(Foliage,Clamp(s.leaves)*Clamp(s.presence)*(cabin?.23f:helmet?.70f:1.0f)*(1-.86f*room),1.0f,
        1100.f+((cabin?1800.0f:helmet?5900.0f:14500.0f)-1100.f)*(1-room));
    drive(Breath,helmet?.48f+.52f*exertion:0.0f,1.0f+.32f*exertion,9000.0f);
    mAxleSpeed.store(s.roverSpeed,std::memory_order_relaxed);
    mImpact.store(Clamp(s.roverShock),std::memory_order_relaxed);
    mMotorLoad.store(s.roverLoad,std::memory_order_relaxed);
    mSeat.store(seat,std::memory_order_relaxed);
    mScout.store(s.roverScout,std::memory_order_relaxed);
    mDomeDriveTarget.store(Clamp(s.domeDrive),std::memory_order_relaxed);
    mDomeAirTarget.store(Clamp(s.domeAir),std::memory_order_relaxed);
    mDomeStructTarget.store(Clamp(s.domeStructure),std::memory_order_relaxed);
    for (int j=0;j<3;++j) mDomePos[j].store(s.domePosition[j],std::memory_order_relaxed);
    mListener.store(s.listener);
}

// The audio thread interpolates physical targets over the block. The LVR-04
// has a shorter final drive and a lighter, brighter frame. The 36 tread shoes
// per revolution stay tied to measured hub spin on both chassis.
void WorldAudio::RenderRover(float* stereo,unsigned frames,bool alive,float ship) {
    auto& a=mDrive;
    const float seat=alive?mSeat.load():0, slide=alive?mSlideRate.load():0;
    if(!seat && !slide && a.seat<.0001f && a.slide<.0001f)return;
    const bool scout=mScout.load();
    const float speed=alive?mAxleSpeed.load():0, load=alive?mMotorLoad.load():0;
    const float impact=alive?mImpact.load():0;
    const float tyre=Coefficient(scout?440.f:345.f), frame=Coefficient(52), grit=Coefficient(1680);
    const float motorPoles=scout?87.f:69.f, meshTeeth=scout?223.f:172.f;
    const float ratedSpeed=float(RoverDynamics::MaxForward(scout));
    float support[2], scrub[2], stroke[2];
    for(unsigned c=0;c<2;++c){
        support[c]=mSide[c].contact.load();
        scrub[c]=mSide[c].scrub.load();
        stroke[c]=mSide[c].stroke.load();
    }
    auto random=[&](){
        a.seed=1664525u*a.seed+1013904223u;
        return float(a.seed>>8)/16777216.f;
    };
    auto wave=[](float& phase,float step){
        phase+=step;
        if(phase>2*Pi)phase-=2*Pi;
        return std::sin(phase);
    };
    for(unsigned i=0;i<frames;++i){
        a.speed+=(speed-a.speed)*.00072f;
        a.load+=(load-a.load)*.00047f;
        a.seat+=(seat-a.seat)*.00095f;
        a.shock+=(impact-a.shock)*.009f;
        const float run=Clamp(a.speed/ratedSpeed), motion=Clamp(a.speed*1.35f);
        const float power=Clamp(a.load), regen=Clamp(-a.load);
        const float step=a.speed/(float(RoverDynamics::WheelRadius)*Rate);
        const float tread=wave(a.tread,step*36);
        const float motor=wave(a.motor,step*motorPoles);
        const float gear=wave(a.gear,step*meshTeeth);
        const float ring=wave(a.ring,2*Pi*((scout?73.f:56.f)+18.f*a.shock)/Rate);
        const float drive=motion*(motor*(.009f+.027f*power+.016f*regen)
                        +gear*(.004f+.009f*power+.016f*regen)*(1.f+.17f*motor));
        float wheels[2], rumble=0;
        for(unsigned c=0;c<2;++c){
            auto& w=a.side[c];
            w.contact+=(support[c]-w.contact)*.0015f;
            w.scrub+=(scrub[c]-w.scrub)*.0008f;
            w.stroke+=(stroke[c]-w.stroke)*(stroke[c]>w.stroke?.006f:.00032f);
            const float noise=2*random()-1.f;
            w.grit+=(noise-w.grit)*grit;
            w.tyre+=(w.grit-w.tyre)*tyre;
            w.frame+=(w.tyre-w.frame)*frame;
            const float road=w.tyre-w.frame, fine=w.grit-w.tyre;
            rumble+=.5f*road;
            // Small grains strike at uneven distances. Loss of wheel load
            // removes the regolith path but preserves motor spin in flight.
            w.pebble*=.997f;
            if(random()<a.speed*w.contact*3.2f/Rate)w.pebble=.18f+.53f*random();
            wheels[c]=w.contact*motion*(.42f+.57f*run)*((.67f+.11f*tread)*road+.061f*fine)
                     +(.19f*w.scrub+w.pebble)*fine
                     +w.stroke*(.39f*road+.10f*fine+.031f*ring);
        }
        const float common=drive+a.shock*(.14f*ring+.80f*rumble);
        const float gain=ship*a.seat;
        stereo[2*i]+=gain*(common+.83f*wheels[0]+.28f*wheels[1]);
        stereo[2*i+1]+=gain*(common+.83f*wheels[1]+.28f*wheels[0]);
        // Port door carriage. It can be moving before the pilot takes a seat.
        if(slide>0 || a.slide>.0001f) {
            a.slide+=(slide-a.slide)*.00091f;
            const float servo=wave(a.rotor,2*Pi*(73.f+115.f*a.slide)/Rate);
            const float track=ship*a.slide*(.012f*servo+.005f*std::sin(4*a.rotor)+.21f*rumble);
            stereo[2*i]+=track;
            stereo[2*i+1]+=.79f*track;
        }
    }
}

void WorldAudio::RenderImmersion(float* stereo,unsigned frames,bool alive,unsigned epoch) {
    if(epoch!=mMixEpoch) {
        mMixEpoch=epoch;
        mRadioPlaying=false;
        mRadioDuck=0;
        for(auto& stem:mStem) { stem.level=0; stem.low[0]=stem.low[1]=0; stem.cursor=0; }
        mDrive={};
        mDomeDrive.level=0; mDomeDrive.low[0]=mDomeDrive.low[1]=0; mDomeDrive.cursor=0;
    }
    const float ship=mShipMix.load(), ambience=mAmbienceMix.load();
    const float fade=1.0f-std::exp(-1.0f/(Rate*.085f));
    for(unsigned id=0;id<Radio;++id) {
        Stem& stem=mStem[id];
        const float bus=(id==Foliage || id==Breath)?ambience:ship;
        const float target=alive?stem.gainTarget.load()*stem.nominal*bus:0.0f;
        if(!stem.frames || (target==0 && stem.level<1e-6f)) continue;
        const float rate=stem.rateTarget.load(), filter=stem.filterTarget.load();
        for(unsigned i=0;i<frames;++i) {
            stem.level+=(target-stem.level)*fade;
            stem.rate+=(rate-stem.rate)*fade;
            stem.cutoff+=(filter-stem.cutoff)*fade;
            const unsigned frame=unsigned(stem.cursor), next=frame+1==stem.frames?0:frame+1;
            const float fraction=float(stem.cursor-frame);
            for(unsigned c=0;c<2;++c) {
                const unsigned channel=stem.channels==1?0:c;
                const float a=stem.pcm[frame*stem.channels+channel], b=stem.pcm[next*stem.channels+channel];
                stem.low[c]+=(a+(b-a)*fraction-stem.low[c])*stem.cutoff;
                stereo[2*i+c]+=stem.low[c]*stem.level;
            }
            stem.cursor+=stem.rate;
            if(stem.cursor>=stem.frames) stem.cursor-=stem.frames;
        }
    }
    RenderRover(stereo,frames,alive,ship);
    const SoundListener listener=mListener.load();
    const unsigned request=mRadioRequest.exchange(0);
    const bool receiver=alive && HasRadio(listener);
    if(!receiver) mRadioPlaying=false;
    const auto& radio=mStem[Radio];
    if(receiver && !mRadioPlaying && request==epoch+1 && radio.frames) {
        mRadioFrame=0; mRadioPlaying=true;
    }
    const float radioGain=radio.nominal*(listener==SoundListener::Helmet?ambience:ship);
    const bool opened=mRadioPlaying;
    if(!opened) mRadioLevel.store(-1.0f,std::memory_order_relaxed);
    if(!opened && mRadioDuck<1e-6f) return;
    float energy=0.0f;
    const float attack=1.0f-std::exp(-1.0f/(Rate*.018f)), release=1.0f-std::exp(-1.0f/(Rate*.16f));
    for(unsigned i=0;i<frames;++i) {
        const float duck=mRadioPlaying ? .44f*std::min(radioGain,1.0f) : 0.0f;
        mRadioDuck+=(duck-mRadioDuck)*(duck>mRadioDuck?attack:release);
        const float sample=mRadioPlaying?radio.pcm[mRadioFrame*radio.channels]*radioGain:0.0f;
        energy += sample * sample;
        stereo[2*i]=stereo[2*i]*(1-mRadioDuck)+sample;
        stereo[2*i+1]=stereo[2*i+1]*(1-mRadioDuck)+sample;
        if(mRadioPlaying && ++mRadioFrame==radio.frames) mRadioPlaying=false;
    }
    if(opened && frames) mRadioLevel.store(Clamp(5.0f*std::sqrt(energy/frames)),std::memory_order_relaxed);
}

void WorldAudio::Step(FootSurface surface,float strength) {
    Step(FootContact(surface),strength);
}

void WorldAudio::Step(const FootContact& contact,float strength) {
    const unsigned primary=contact.Primary();
    if (primary==FootContact::Count) return;
    unsigned secondary=FootContact::Count; float other=0;
    for (unsigned i=0;i<FootContact::Count;++i)
        if (i!=primary && std::isfinite(contact.shares[i]) && contact.shares[i]>other) { secondary=i; other=contact.shares[i]; }
    const float first=contact.shares[primary];
    // Preserve one clear contact on uniform ground. Blend only a substantial second coating, aligned at its onset.
    if (other/(first+other)<0.15f) { secondary=FootContact::Count; other=0; }
    mLeftFoot=!mLeftFoot;
    const float gain=(0.43f+0.04f*Random())*std::min(std::max(strength,0.0f),1.8f);
    for (unsigned layer=0;layer<2;++layer) {
        const unsigned surface=layer==0?primary:secondary;
        if (surface==FootContact::Count) continue;
        const bool built=surface==unsigned(FootSurface::Rock) && contact.deck>FootDeck::Natural && contact.deck<FootDeck::Count;
        const unsigned bank=built?FootContact::Count+unsigned(contact.deck)-1:surface;
        const unsigned previous=mLastFoot[bank];
        unsigned take=unsigned(Random()*(previous<FootVariants?FootVariants-1:FootVariants));
        if (previous<FootVariants && take>=previous) ++take;
        mLastFoot[bank]=take;
        Event e; e.epoch=mEpoch.load(); e.foot=true; e.clip=bank*FootVariants+take;
        e.pitch=0.985f+0.03f*Random(); e.pan=mLeftFoot?-0.08f:0.08f;
        e.gain=gain*std::sqrt((layer==0?first:other)/(first+other));
        // Damp a wet sole gently; rain does not imply a puddle or change the material into mud.
        e.cutoff=18000.0f-6000.0f*Clamp(contact.wetness);
        if(built){
            const float rough=Clamp(contact.roughness);
            e.cutoff*=std::exp(-2.6f*rough);
            e.pitch*=1.08f-.20f*rough;
        }
        Push(e);
    }
}

void WorldAudio::Update(const WorldSound& s,float dt) {
    const float insulation=s.listener==SoundListener::Cockpit?1.0f:s.listener==SoundListener::Helmet?.48f:0.0f;
    const float gustNorm=Clamp(s.windGust-0.5f);
    const float fields[TargetCount]={s.wind,s.rain,s.snow,s.snowDryness,s.snowCover,gustNorm,s.surfaceSand,s.surfaceSnow,s.downwash,s.surf,s.insects,s.presence,insulation,s.overhead,s.enclosure};
    for (unsigned i=0;i<TargetCount;++i) mTarget[i]=Clamp(fields[i]);
    UpdateRoverAccess(s,dt);
    UpdateImmersion(s);
    for (int i=0;i<3;++i) { mPosition[i]=s.position[i]; mRight[i]=s.right[i]; mForward[i]=s.forward[i]; }
    mLastUpdate=GetTickCount64();
    if (s.presence<0.01f || dt<=0) return;
    auto animal=[&](unsigned clip,float level,float minDistance,float range) {
        const float angle=Random()*2*Pi, d=minDistance+range*Random();
        Event e; e.clip=clip; e.epoch=mEpoch.load(); e.gain=level; e.pitch=0.94f+Random()*0.12f;
        for (int i=0;i<3;++i) e.position[i]=s.position[i]+d*(std::cos(angle)*s.right[i]+std::sin(angle)*s.forward[i]);
        Push(e);
    };
    // Variable intervals include silence. A voice stays at its world position when the listener moves or turns.
    mBirdWait-=dt*s.birds;
    if (mBirdWait<=0) {
        unsigned clip=Bird0+unsigned(Random()*(BirdCount-1)); if (clip>=mLastBird) ++clip;
        mLastBird=clip; animal(clip,0.22f,12,28); mBirdWait=3+Random()*9;
    }
    mFrogWait-=dt*s.frogs;
    if (mFrogWait<=0) { animal(Frog,0.18f,8,18); mFrogWait=4+Random()*10; }
    if (s.thunder) {
        Event e; e.clip=Thunder; e.epoch=mEpoch.load(); e.gain=0.65f;
        std::copy_n(s.strike, 3, e.position);
        Push(e);
    }
}

// A quiet, short stereo return, only for local footfalls. Two non-coincident
// reflections feed a damped tail. The send follows lateral enclosure, so an
// open canopy shelters the visor without sounding like a room.
void WorldAudio::StepRoom::Add(float send,float* out) {
    if(std::abs(send)>1.e-7f)tail=Rate/3;
    if(!tail)return;
    const unsigned mask=unsigned(delay.size())-1;
    auto tap=[&](unsigned lag){return delay[(cursor-lag)&mask];};
    const float a=tap(1559),b=tap(1973);
    low+=.35f*(send+.25f*a-.15f*b-low);
    delay[cursor]=low;
    out[0]+=.060f*tap(533)+.040f*tap(1187)-.033f*b;
    out[1]+=.058f*tap(719)-.038f*tap(1291)+.035f*a;
    cursor=(cursor+1)&mask;
    if(!--tail){low=0;delay.fill(0);}
}

// 85 ms 4-tap early-reflection & damped slapback tank for indoor / overhang EM weapon shots.
void WorldAudio::WeaponRoom::Add(float send, float closure, float* out) {
    if (std::abs(send) > 1.e-6f) tail = unsigned(Rate * 0.72f);
    if (!tail) return;
    const unsigned mask = unsigned(delay.size()) - 1;
    auto tap = [&](unsigned lag) { return delay[(cursor - lag) & mask]; };
    const float c = Clamp(closure);
    const float fbA = tap(2909), fbB = tap(3797);
    const float feedback = 0.28f + 0.48f * c; // unconditional stability: max RMS loop gain ~0.55 < 1
    const float input = send + feedback * (0.60f * fbA - 0.44f * fbB);
    low += 0.55f * (input - low);
    damp += 0.24f * (low - damp);
    delay[cursor] = 0.72f * low + 0.28f * damp;
    const float gain = 0.38f + 0.54f * c;
    out[0] += gain * (0.42f * tap(431) + 0.36f * tap(919) - 0.30f * tap(1777) + 0.26f * fbA);
    out[1] += gain * (0.40f * tap(563) - 0.34f * tap(1123) + 0.31f * tap(2113) - 0.26f * fbB);
    cursor = (cursor + 1) & mask;
    if (!--tail) { low = 0; damp = 0; delay.fill(0); }
}

void WorldAudio::Render(float* stereo,unsigned frames) {
    const bool alive=GetTickCount64()-mLastUpdate.load()<250;
    float target[TargetCount];
    for (unsigned i=0;i<TargetCount;++i) target[i]=alive?mTarget[i].load():0.0f;
    const float stepMix=mFootMix.load(), ambienceMix=mAmbienceMix.load();
    const float shipMix=mShipMix.load();
    const float weaponMix=std::max(stepMix,shipMix);
    const unsigned epoch=mEpoch.load();
    if(mStepRoom.tail && (!alive || epoch!=mMixEpoch || stepMix==0))mStepRoom={};
    if(mWeaponRoom.tail && (!alive || epoch!=mMixEpoch || weaponMix==0))mWeaponRoom={};
    for (auto& v:mVoices) if (v.active && (v.event.epoch!=epoch || !alive)) v.active=false;
    unsigned read=mRead.load(std::memory_order_relaxed);
    while (read!=mWrite.load(std::memory_order_acquire)) {
        const Event e=mQueue[read]; read=(read+1)%Queue;
        if (!alive || e.epoch!=epoch) continue;
        // Keep foot contacts and weapon audio audible under fauna; never steal a footstep or ship cue for ambient calls.
        Voice* slot=nullptr;
        for (auto& v:mVoices) if (!v.active) { slot=&v; break; }
        if (!slot && (e.foot || e.ship || e.weapon || e.dome))
            for (auto& v:mVoices) if (!v.event.foot && !v.event.ship && !v.event.weapon && !v.event.dome) { slot=&v; break; }
        if (!slot && e.weapon)
            for (auto& v:mVoices) if (v.event.weapon && !v.event.directOnly) { slot=&v; break; }
        if (slot) { *slot={}; slot->event=e; slot->active=true; }
    }
    mRead.store(read,std::memory_order_release);
    double pos[3]; float right[3],forward[3];
    for (int j=0;j<3;++j) { pos[j]=mPosition[j].load(); right[j]=mRight[j].load(); forward[j]=mForward[j].load(); }
    const SoundListener listener=mListener.load();
    const bool cockpit=listener==SoundListener::Cockpit, helmet=listener==SoundListener::Helmet;
    for (auto& v:mVoices) if (v.active) {
        float pan=v.event.pan, distance=1, front=1;
        if (!v.event.foot && !v.event.directOnly) {
            double d2=0; float side=0,ahead=0;
            for (int j=0;j<3;++j) { const double d=v.event.position[j]-pos[j]; d2+=d*d; side+=float(d)*right[j]; ahead+=float(d)*forward[j]; }
            distance=float(std::sqrt(d2)); pan=std::min(std::max(side/std::max(distance,1.0f),-0.92f),0.92f);
            front=ahead/std::max(distance,1.0f);
        }
        // Sound reaches the listener after its flight time; a new voice waits for its first wavefront.
        if (!v.placed) {
            v.placed=true;
            v.cursor=(!v.event.directOnly && (v.event.ship || v.event.weaponAir)) ? -double(distance)/343.0*Rate : 0;
        }
        const bool thunder=v.event.clip==Thunder;
        const float reference=thunder?1500.0f:12.0f;
        const float absorption=thunder?0.0015f:0.015f;
        float gain=v.event.gain*(v.event.foot?stepMix:ambienceMix*reference/std::max(distance,reference)*mLevel[Presence]);
        float cutoff=v.event.foot?v.event.cutoff:std::min(v.event.cutoff,12000.0f/(1+distance*absorption))*(front<0?0.65f:1.0f);
        if (v.event.ship && !v.event.directOnly) {
            // The pilot hears the own ship through its frame, in vacuum too. Outside, air carries and darkens it.
            v.direct=cockpit && distance<40;
            if (v.direct) { v.cursor=std::max(v.cursor,0.0); pan*=0.25f; gain=v.event.gain*shipMix; cutoff=4200; }
            else {
                gain=v.event.gain*shipMix*v.event.reach/std::max(distance,v.event.reach)*mLevel[Presence];
                cutoff=16000.0f/(1+distance*0.0025f)*(front<0?0.7f:1.0f);
            }
        } else if (v.event.directOnly) {
            // Mechanical events travel through the hands or suit even in vacuum.
            v.direct=true;
            v.cursor=std::max(v.cursor,0.0);
            gain=v.event.gain*(v.event.ship?shipMix:weaponMix);
            cutoff=helmet ? std::min(v.event.cutoff, 8400.0f) : v.event.cutoff;
        } else if (v.event.weaponAir) {
            // Exterior EM discharge snap, supersonic crack & distant impacts travel in air and vanish in vacuum.
            if (distance < 3.0f) pan *= 0.30f;
            gain=v.event.gain*weaponMix*v.event.reach/std::max(distance,v.event.reach)*mLevel[Presence];
            cutoff=std::min(v.event.cutoff, 17500.0f/(1+distance*0.0045f))*(front<0?0.72f:1.0f);
        } else if (v.event.dome) {
            // Spatialized lunar pad dome cues: crisp air-borne transmission inside pressurised dome/cockpit,
            // deep muffled structure-borne rumble/chime through pad steel & boots in lunar vacuum.
            const float bus = std::max(ambienceMix, shipMix);
            const float airGain = v.event.domeAir * v.event.reach / std::max(distance, v.event.reach);
            const float structGain = v.event.domeStruct * 0.48f * 26.0f / std::max(distance, 26.0f);
            const bool isWarning = v.event.clip == Dome0 + unsigned(DomeCueKind::Warning);
            const float airCut = std::min(v.event.cutoff, 14500.0f / (1.0f + distance * 0.0045f)) * (front < 0 ? 0.72f : 1.0f);
            const float structCut = isWarning ? 2100.0f : 380.0f;
            const float total = std::max(airGain, structGain);
            const float airShare = total > 1e-5f ? Clamp(airGain / total) : 0.0f;
            gain = v.event.gain * bus * total;
            cutoff = structCut + (airCut - structCut) * airShare;
            v.direct = (cockpit && distance < 40.0f) || (v.event.domeAir > 0.05f || v.event.domeStruct > 0.02f);
            if (distance < 10.0f) pan *= 0.35f;
        }
        if (!v.direct && !v.event.foot && !v.event.weapon && !v.event.dome && v.event.clip!=DoorOpen && v.event.clip!=DoorClose) {
            const float room=mLevel[Enclosure];
            gain*=1-(thunder?.50f:.82f)*room;
            cutoff*=1-.76f*room;
        }
        v.gain[0]=gain*std::sqrt(0.5f*(1-pan)); v.gain[1]=gain*std::sqrt(0.5f*(1+pan));
        v.coefficient=Coefficient(cutoff);
    }
    constexpr double Tau=6.283185307179586;
    const float smooth=1-std::exp(-1.0f/(Rate*0.6f)), presenceSmooth=1-std::exp(-1.0f/(Rate*0.1f));
    const float kl=Coefficient(140),ka=Coefficient(1400),kwater=Coefficient(800),kSnowLow=Coefficient(420);
    const float kSandLow=Coefficient(2200),kSandHigh=Coefficient(7200),kDriftLow=Coefficient(1400),kDriftHigh=Coefficient(4800);
    const float kWashLow=Coefficient(85),kWashMid=Coefficient(460);
    const float hull=Coefficient(1800+14000*(1-target[Insulation]));
    for (unsigned i=0;i<frames;++i) {
        for (unsigned j=0;j<TargetCount;++j) mLevel[j]+=(target[j]-mLevel[j])*((j==Presence || j>=Overhead)?presenceSmooth:smooth);
        if (++mControl>=4800) { mControl=0; mGustTarget=Noise(); mSurfTarget=Noise(); }
        mGust+=(mGustTarget-mGust)*0.000025f; mSurf+=(mSurfTarget-mSurf)*0.000006f;
        const float syncGust=0.5f+mLevel[Gust];
        const float wind=mLevel[Wind]*(0.82f*syncGust+0.20f*mGust);
        const float gustDrive=Clamp((syncGust-0.65f)/0.75f);
        const float howlDrive=Clamp((wind-0.22f)/0.78f);
        const float howlGain=howlDrive*howlDrive*(0.042f+0.028f*mLevel[Snow]+0.024f*mLevel[SurfaceSnow]);
        const float kSnowHigh=Coefficient(1450.0f+1050.0f*mLevel[SnowDry]);
        const float snowHush=Clamp(0.55f*mLevel[SnowCover]+0.65f*mLevel[Snow]-0.20f*mLevel[SurfaceSnow]);
        const float room=mLevel[Enclosure],roof=mLevel[Overhead];
        const float kDamp=Coefficient(1100.f+(14900.0f-9500.0f*snowHush)*(1-room));
        const float sandLevel=mLevel[SurfaceSand]*(0.55f+0.55f*gustDrive);
        const float driftLevel=mLevel[SurfaceSnow]*(0.55f+0.55f*gustDrive);
        mInsectPhase=std::fmod(mInsectPhase+Tau*4100.0/Rate,Tau);
        mInsectPulse=std::fmod(mInsectPulse+Tau*27.3/Rate,Tau);
        mWashPhase=std::fmod(mWashPhase+Tau*6.4/Rate,Tau);
        const float insects=float(std::sin(mInsectPhase))*std::max(0.0f,float(std::sin(mInsectPulse)))*0.007f*mLevel[Insects];
        float out[2]={}, direct[2]={}, foot=0, weaponSend=0;
        for (int c=0;c<2;++c) {
            const float n=Noise(); mLow[c]+=(n-mLow[c])*kl; mAir[c]+=(n-mAir[c])*ka;
            mWater[c]+=(n-mWater[c])*kwater;
            mSnowLow[c]+=(n-mSnowLow[c])*kSnowLow; mSnowHigh[c]+=(n-mSnowHigh[c])*kSnowHigh;
            mSandLow[c]+=(n-mSandLow[c])*kSandLow; mSandHigh[c]+=(n-mSandHigh[c])*kSandHigh;
            mDriftLow[c]+=(n-mDriftLow[c])*kDriftLow; mDriftHigh[c]+=(n-mDriftHigh[c])*kDriftHigh;
            mWashLow[c]+=(n-mWashLow[c])*kWashLow; mWashMid[c]+=(n-mWashMid[c])*kWashMid;
            // Stereo-detuned 2-pole resonant band-pass gives rushing gusts a soft aerodynamic howl.
            const float fc=(c==0 ? 250.0f+290.0f*gustDrive+45.0f*mGust : 295.0f+330.0f*gustDrive-40.0f*mGust);
            const float f=2.0f*Pi*fc/float(Rate);
            const float hp=n-mHowlLp[c]-0.24f*mHowlBp[c];
            mHowlBp[c]+=f*hp; mHowlLp[c]+=f*mHowlBp[c];
            const float air=(mLow[c]*0.35f+mAir[c]*0.10f)*wind + mHowlBp[c]*howlGain;
            // Drops striking the roof replace part of the direct hiss. Doors, steps, breath and radio
            // bypass this exterior bus, so entering a room preserves the sounds at the listener.
            const float rain=((n-mAir[c])*.045f*(1-.83f*roof)+mWater[c]*(.09f-.035f*roof))*mLevel[Rain];
            const float patter=(mAir[c]-mLow[c])*mLevel[Rain]*roof*.037f;
            // Falling snow has no harsh rain splash: soft mid-band whisper plus faint dry crystalline shimmer in wind.
            const float snowBand=mSnowHigh[c]-mSnowLow[c];
            const float dryCrystal=(mAir[c]-mSnowHigh[c])*mLevel[SnowDry]*(0.15f+0.85f*Clamp(wind))*0.008f;
            const float snow=(snowBand*(0.016f+0.030f*Clamp(wind))+dryCrystal)*mLevel[Snow];
            // Blowing sand/dust: crisp dry saltation grain sizzle (2.2-7.2 kHz) with rapid micro-grain shimmer + warm dry rush.
            const float sandGrains=(mSandHigh[c]-mSandLow[c])*(0.60f+0.40f*std::min(1.0f,3.4f*std::abs(mWater[c])));
            const float sandAir=(sandGrains*0.042f + (mAir[c]-mLow[c])*0.024f)*sandLevel;
            // Drifting ground snow (spindrift): silky cooler icy whisper (1.4-4.8 kHz) rising cleanly with blue-sky gusts.
            const float driftCrystals=(mDriftHigh[c]-mDriftLow[c])*(0.68f+0.32f*std::min(1.0f,2.6f*std::abs(mSnowLow[c])));
            const float driftAir=(driftCrystals*0.036f + mSnowLow[c]*0.022f)*driftLevel;
            // Thruster ground downwash: deep turbulent ground-reflection buffet (85-460 Hz) with slow pressure throb.
            const float washThrob=0.76f+0.24f*float(std::sin(mWashPhase+c*1.1));
            const float downwash=((mWashMid[c]-mWashLow[c])*0.15f + mWashLow[c]*0.26f)*washThrob*mLevel[Downwash];
            const float surf=mWater[c]*mLevel[Surf]*(0.35f+0.18f*mSurf);
            const float raw=((air+rain+snow+sandAir+driftAir+downwash+surf+insects)*(1-.82f*room)
                +patter*(1-.46f*room))*mLevel[Presence]*ambienceMix;
            mDamp[c]+=(raw-mDamp[c])*kDamp;
            out[c]=mDamp[c];
        }
        for (auto& v:mVoices) if (v.active) {
            if (v.cursor<0) { v.cursor=std::min(v.cursor+1.0,0.0); continue; }
            const auto& pcm=mClips[v.event.clip].samples;
            const size_t index=size_t(v.cursor);
            if (index+1>=pcm.size()) { v.active=false; continue; }
            const float sample=pcm[index]+(pcm[index+1]-pcm[index])*float(v.cursor-index);
            v.filter+=(sample-v.filter)*v.coefficient;
            float* bus=v.direct?direct:out;
            bus[0]+=v.filter*v.gain[0]; bus[1]+=v.filter*v.gain[1];
            if(v.event.foot)foot+=v.filter*(v.gain[0]+v.gain[1])*.5f;
            if(v.event.weaponAir && v.event.shelterSend>0.001f)
                weaponSend+=v.filter*(v.gain[0]+v.gain[1])*0.5f*v.event.shelterSend;
            v.cursor+=v.event.pitch;
        }
        mStepRoom.Add(room*foot,out);
        mWeaponRoom.Add(weaponSend,std::max(room,roof*0.35f),out);
        for (int c=0;c<2;++c) {
            mHull[c]+=(out[c]-mHull[c])*hull;
            stereo[2*i+c]+=mHull[c]*(1.0f-0.75f*mLevel[Insulation])+direct[c];
        }
    }
    RenderImmersion(stereo,frames,alive,epoch);
    // Spatialized continuous hydraulic trunnion drive loop for the nearest moving lunar pad dome.
    if (mDomeDrive.frames) {
        const float driveIn = alive ? mDomeDriveTarget.load(std::memory_order_relaxed) : 0.0f;
        const float airC = mDomeAirTarget.load(std::memory_order_relaxed);
        const float structC = mDomeStructTarget.load(std::memory_order_relaxed);
        double d2 = 0.0; float side = 0.0f, ahead = 0.0f;
        for (int j = 0; j < 3; ++j) {
            const double d = mDomePos[j].load(std::memory_order_relaxed) - pos[j];
            d2 += d * d; side += float(d) * right[j]; ahead += float(d) * forward[j];
        }
        const float dist = float(std::sqrt(d2));
        float pan = std::min(std::max(side / std::max(dist, 1.0f), -0.88f), 0.88f);
        if (dist < 12.0f) pan *= 0.35f;
        const float front = ahead / std::max(dist, 1.0f);
        const float airGain = airC * 28.0f / std::max(dist, 28.0f);
        const float structGain = structC * 0.45f * 24.0f / std::max(dist, 24.0f);
        const float coupling = std::max(airGain, structGain);
        const float airShare = coupling > 1e-5f ? Clamp(airGain / coupling) : 0.0f;
        const float targetGain = driveIn * mDomeDrive.nominal * std::max(ambienceMix, shipMix) * coupling;
        const float targetCutHz = (240.0f + (5200.0f / (1.0f + dist * 0.005f) - 240.0f) * airShare) * (front < 0 ? 0.78f : 1.0f);
        const float targetCut = Coefficient(std::max(targetCutHz, 120.0f));
        const float targetPanL = std::sqrt(0.5f * (1.0f - pan)), targetPanR = std::sqrt(0.5f * (1.0f + pan));
        if (targetGain > 1e-6f || mDomeDrive.level > 1e-6f) {
            const float fade = 1.0f - std::exp(-1.0f / (Rate * 0.14f));
            for (unsigned i = 0; i < frames; ++i) {
                mDomeDrive.level += (targetGain - mDomeDrive.level) * fade;
                mDomeDrive.cutoff += (targetCut - mDomeDrive.cutoff) * fade;
                mDomePanL += (targetPanL - mDomePanL) * fade;
                mDomePanR += (targetPanR - mDomePanR) * fade;
                const unsigned frame = unsigned(mDomeDrive.cursor), next = frame + 1u == mDomeDrive.frames ? 0u : frame + 1u;
                const float frac = float(mDomeDrive.cursor - frame);
                const float s = mDomeDrive.pcm[frame] + (mDomeDrive.pcm[next] - mDomeDrive.pcm[frame]) * frac;
                mDomeDrive.low[0] += (s - mDomeDrive.low[0]) * mDomeDrive.cutoff;
                const float filtered = mDomeDrive.low[0] * mDomeDrive.level;
                stereo[2 * i] += filtered * mDomePanL;
                stereo[2 * i + 1] += filtered * mDomePanR;
                mDomeDrive.cursor += 1.0;
                if (mDomeDrive.cursor >= mDomeDrive.frames) mDomeDrive.cursor -= mDomeDrive.frames;
            }
        }
    }
}
