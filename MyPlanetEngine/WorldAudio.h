// Bounded environmental mixer: resident recordings, procedural air/water, and a single-producer event queue.
#pragma once
#include <array>
#include <atomic>
#include <cstdint>
#include <string>
#include <vector>
#include "FootContact.h"
#include "EmImpactMaterial.h"
#include "V9Arrival.h"

enum class SoundListener { Observer, Chase, Cockpit, Helmet };
inline bool HasRadio(SoundListener listener) {
    return listener == SoundListener::Cockpit || listener == SoundListener::Helmet;
}

// One-shot vehicle events. Their recordings are the cue sections of immersion/bank.ini.
enum class ShipCue { HatchOpen, HatchClose, GearDown, GearUp, Wings, Ignition, Touchdown, Boom, Count };
// Grounded EM sidearm mechanical handling foley.
enum class WeaponFoleyKind { Equip, Stow, DryFire, Reload, Ads, Count };
// Automated lunar pad clamshell dome spatialized mechanical & pneumatic cues.
enum class DomeCueKind { Warning, Vent, Seal, Count };

struct WorldSound {
    float wind = 0, leaves = 0, rain = 0, snow = 0, surf = 0, birds = 0, insects = 0, frogs = 0;
    float snowDryness = 0.5f, snowCover = 0, windGust = 1.0f;
    float surfaceSand = 0, surfaceSnow = 0, downwash = 0; // wind-driven sand/dust, drifting snow, thruster ground downwash
    float presence = 0;
    SoundListener listener = SoundListener::Observer;
    float engine = 0, flightDensity = 0, equivalentAirspeed = 0, heat = 0, exertion = 0;
    float rollJet = 0, sideJet = 0, liftJet = 0;
    bool navigator = false;
    V9Arrival::Sound arrival; // external vessel, independent of cockpit and driver audio
    bool thunder = false; // wavefront of the visible discharge just reached this listener
    double strike[3] = {};
    double position[3] = {};
    float right[3] = {1,0,0}, forward[3] = {0,0,1};
    float overhead = 0, enclosure = 0; // direct precipitation cover and acoustic closure, independently
    // The local driver hears the frame through the seat.
    // Signed effort distinguishes traction from regenerative braking.
    void SetRover(const struct RoverDynamics&, float effort, bool chase);
    float roverSpeed = 0, roverLoad = 0, roverShock = 0, roverSeat = 0;
    bool roverScout = false;
    float roverContact[2] = {}, roverScrub[2] = {};
    std::array<float,6> roverTravel = {};
    float roverDoor = 0, roverBoard = 0; // aperture and outside-to-seat travel, both 0..1
    bool roverAccess = false;           // first-person boarding or dismount in progress
    // Spatialized lunar pad drive with air and structure coupling.
    float domeDrive = 0, domeAir = 0, domeStructure = 0;
    double domePosition[3] = {};
};

class WorldAudio {
public:
    static constexpr unsigned Rate = 48000;
    void Initialize(const std::wstring& directory);
    void Update(const WorldSound&, float dt); // game thread; also schedules sparse, world-anchored animal calls
    void Step(FootSurface surface, float strength = 1.0f);
    void Step(const FootContact&, float strength = 1.0f);
    // World-anchored on the ship bus. From the cockpit, the own ship's events arrive through the structure.
    void Cue(ShipCue, const double position[3], float gain = 1.0f, float pitch = 1.0f);
    void Door(bool opening, bool sliding, const double position[3]);
    void FireWeapon(const double position[3], float overhead, float enclosure, float gain = 1.0f);
    void WeaponFoley(WeaponFoleyKind kind, float gain = 1.0f);
    void WeaponImpact(const double position[3], EmImpactMaterial material, bool ricochet = false, float gain = 1.0f);
    void DomeCue(DomeCueKind kind, const double position[3], float airCoupling, float structureCoupling, float gain = 1.0f);
    void Reset(); // discard old-location calls after a teleport
    void SetMix(float footsteps, float ambience, float ship = 1.0f);
    float RadioLevel() const { return mRadioLevel.load(std::memory_order_relaxed); }
    void RequestRadio(); // edge-triggered headset reply, at most one transmission
    void Render(float* stereo, unsigned frames); // adds to existing PCM; audio thread, no locks/allocations/I/O

private:
    static constexpr unsigned FootVariants=6, FootBanks=FootContact::Count+unsigned(FootDeck::Count)-1,
        BirdCount=6, Bird0=FootBanks*FootVariants,
        Frog=Bird0+BirdCount, Thunder=Frog+1, Cue0=Thunder+1, DoorOpen=Cue0+unsigned(ShipCue::Count),
        DoorClose=DoorOpen+1,
        ShotVariants=4, ShotAir0=DoorClose+1, ShotMech0=ShotAir0+ShotVariants,
        Foley0=ShotMech0+ShotVariants,
        HitMetal0=Foley0+unsigned(WeaponFoleyKind::Count), HitStone0=HitMetal0+2,
        HitDirt=HitStone0+2, HitWood=HitDirt+1, HitWater=HitWood+1, HitRicochet=HitWater+1,
        Dome0=HitRicochet+1,
        RoverUnlock=Dome0+unsigned(DomeCueKind::Count), RoverLock=RoverUnlock+1,
        ClipCount=RoverLock+1;
    enum { Wind, Rain, Snow, SnowDry, SnowCover, Gust, SurfaceSand, SurfaceSnow, Downwash, Surf, Insects, Presence, Insulation, Overhead, Enclosure, TargetCount };
    struct Clip { std::vector<float> samples; };
    std::array<Clip,ClipCount> mClips;
    std::array<float,unsigned(ShipCue::Count)> mCueGain = {}, mCueReach = {};
    struct Event {
        unsigned clip = 0, epoch = 0;
        float gain = 0, pitch = 1, pan = 0, cutoff = 16000;
        bool foot = false, ship = false, weapon = false, weaponAir = false, directOnly = false, dome = false;
        float reach = 12, shelterSend = 0, domeAir = 0, domeStruct = 0;
        double position[3] = {};
    };
    struct Voice { Event event; double cursor = 0; float gain[2] = {}, filter = 0, coefficient = 1; bool active = false, direct = false, placed = false; };
    static constexpr unsigned Queue = 64, Voices = 24;
    std::array<Event,Queue> mQueue = {};
    std::array<Voice,Voices> mVoices = {};
    std::atomic<unsigned> mRead{0}, mWrite{0}, mEpoch{0};
    std::array<std::atomic<float>,TargetCount> mTarget = {};
    std::array<float,TargetCount> mLevel = {};
    std::array<std::atomic<double>,3> mPosition = {};
    std::array<std::atomic<float>,3> mRight = {}, mForward = {};
    std::atomic<float> mFootMix{1}, mAmbienceMix{1}, mShipMix{1};
    std::atomic<uint64_t> mLastUpdate{0};
    uint32_t mGameSeed = 0xd5c87b91u, mAudioSeed = 0xa3fb1927u;
    float Random();
    float Noise();
    bool Push(const Event&);
    double mBirdWait = 2.0, mFrogWait = 4.0;
    unsigned mLastBird = Bird0, mLastShot = ShotVariants, mLastHit = 0;
    std::array<unsigned,FootBanks> mLastFoot = {};
    bool mLeftFoot = false;
    struct StepRoom {
        std::array<float,2048> delay={};
        unsigned cursor=0,tail=0;
        float low=0;
        void Add(float send,float* out);
    } mStepRoom;
    struct WeaponRoom {
        std::array<float,4096> delay={}; // 85.3 ms @ 48 kHz: 4-tap early reflections + damped slapback
        unsigned cursor=0,tail=0;
        float low=0, damp=0;
        void Add(float send,float closure,float* out);
    } mWeaponRoom;
    float mLow[2] = {}, mAir[2] = {}, mWater[2] = {}, mHull[2] = {};
    float mSnowLow[2] = {}, mSnowHigh[2] = {}, mHowlBp[2] = {}, mHowlLp[2] = {}, mDamp[2] = {};
    float mSandLow[2] = {}, mSandHigh[2] = {}, mDriftLow[2] = {}, mDriftHigh[2] = {}, mWashLow[2] = {}, mWashMid[2] = {};
    float mGust = 0, mGustTarget = 0, mSurf = 0, mSurfTarget = 0;
    unsigned mControl = 0;
    double mInsectPhase = 0, mInsectPulse = 0, mWashPhase = 0;

    // The manifest owns each channel count, nominal gain and source take. Only targets cross threads.
    enum Layer { Reactor, Cabin, Airflow, Entry, Foliage, Breath, Radio, LayerCount };
    struct Stem {
        std::vector<float> pcm;
        unsigned channels = 1, frames = 0;
        float nominal = 0, level = 0, rate = 1, cutoff = 1, low[2] = {};
        double cursor = 0;
        std::atomic<float> gainTarget{0}, rateTarget{1}, filterTarget{1};
    };
    std::array<Stem,LayerCount> mStem;
    struct AccessState { float door = 0, board = 0; bool active = false; } mAccess;
    void UpdateRoverAccess(const WorldSound&, float dt);
    std::array<float,6> mLastTravel = {};
    bool mSeated = false;
    std::atomic<float> mAxleSpeed{0}, mMotorLoad{0}, mImpact{0}, mSlideRate{0}, mSeat{0};
    std::atomic<bool> mScout{false};
    struct SideTarget {
        std::atomic<float> contact{0}, scrub{0}, stroke{0};
    } mSide[2];
    struct DriveSound {
        float speed = 0, load = 0, seat = 0, shock = 0, ring = 0;
        float motor = 0, gear = 0, tread = 0;
        float slide = 0, rotor = 0;
        struct Side {
            float contact = 0, scrub = 0, stroke = 0;
            float frame = 0, tyre = 0, grit = 0, pebble = 0;
        } side[2];
        unsigned seed = 6353;
    } mDrive;
    void RenderRover(float* stereo,unsigned frames,bool alive,float ship);
    Stem mDomeDrive;
    std::atomic<float> mDomeDriveTarget{0}, mDomeAirTarget{0}, mDomeStructTarget{0};
    std::array<std::atomic<double>,3> mDomePos = {};
    float mDomePanL = 0.7071f, mDomePanR = 0.7071f;
    std::atomic<SoundListener> mListener{SoundListener::Observer};
    std::atomic<unsigned> mRadioRequest{0};
    std::atomic<float> mRadioLevel{-1.0f};
    unsigned mMixEpoch = 0, mRadioFrame = 0;
    bool mRadioPlaying = false;
    float mRadioDuck = 0;
    void UpdateImmersion(const WorldSound&);
    void RenderImmersion(float* stereo, unsigned frames, bool alive, unsigned epoch);
    static void SynthesizeLayer(Layer, Stem&);
};
