// D3DAppMission.cpp - D3DApp's transport mission (Mission.h): its pads on their bodies, the pilot's commands for its
// departure checklist, what the game tells it each frame and what it changes in the game. The mission computer's
// picture is the shuttle's navigation glass (ShipShuttleGuide.hlsli): no overlay leads the pilot.
#include "D3DApp.h"
#include "CelestialSystem.h"
#include "V9Seats.h"
#include <algorithm>

namespace {
constexpr double BoardingReach = 14; // on foot, the shuttle is boarded from this close to its centre (m)
constexpr double EngineIdle = .16;   // the engines' cue once started on the pad, of full power

Mission::Inputs ReadShuttle(const TransportEquipment& rig, int body, Vec3d ship, Vec3d velocity) {
    Mission::Inputs in;
    in.ship = ship;
    in.velocity = velocity;
    in.body = body;
    in.gearDepth = TransportEquipment::PadDepth;
    in.grounded = rig.GroundLocked();
    in.parked = rig.phase == TransportEquipment::Phase::Parked && rig.position[TransportEquipment::Gear] == 1;
    in.lifting = rig.phase == TransportEquipment::Phase::Takeoff;
    in.hatch = rig.position[TransportEquipment::Hatch];
    return in;
}

void ArmPassengers(Gameplay& gameplay, Characters& characters, bool air) {
    const auto boarding = Gameplay::SequenceId::ShuttleBoarding;
    if (!air || !characters.HasSequence(boarding)) return;
    gameplay.Stop(Gameplay::SequenceId::ShuttleDisembark);
    gameplay.Trigger(boarding, true);
    characters.ResetSequence(boarding);
}
}

// A site on its body. An airless ground is known everywhere: the three feet find their plane there, as a landing
// does. On Exolune the bank's parking anchor gives the apron's exact pose; elsewhere the site's own altitude stands.
D3DApp::MissionPad D3DApp::ResolveMissionPad(const Mission::Site& requested) const {
    const auto site = ResolveBankSite(requested);
    MissionPad pad;
    pad.body = site.body;
    pad.air = site.air;
    const double lat = site.latitude * XM_PI / 180, lon = site.longitude * XM_PI / 180, cap = site.heading * XM_PI / 180;
    const Vec3d up = LatLonToDir(site.latitude, site.longitude);
    const Vec3d north = {-std::sin(lat) * std::cos(lon), std::cos(lat), -std::sin(lat) * std::sin(lon)};
    const Vec3d east = {-std::sin(lon), 0.0, std::cos(lon)};
    pad.up = pad.normal = up;
    pad.forward = north * std::cos(cap) + east * std::sin(cap);
    if (site.body >= 0) {
        const auto surface = Airless::MoonSurface(unsigned(site.body));
        auto ground = [&](Vec3d d) {
            d = Normalize(d);
            return d * (surface.radius + surface.Height({d.x, d.y, d.z}));
        };
        Vec3d origin = ground(up) + up * TransportEquipment::PadDepth;
        const Vec3d feet[3] = {ground(TransportPad(0, origin, pad.forward, up)), ground(TransportPad(1, origin, pad.forward, up)),
                               ground(TransportPad(2, origin, pad.forward, up))};
        const LandingSite fit = SiteFromPads(feet, true, up);
        if (fit.sampled && Dot(fit.normal, up) >= std::cos(TransportLanding::MaxSlope)) {
            pad.normal = fit.normal;
            origin = origin - fit.normal * (Dot(origin - fit.point, fit.normal) - TransportEquipment::PadDepth);
        }
        pad.point = origin - pad.normal * TransportEquipment::PadDepth;
    } else if (site.cityPark && (mCity.Ready() || mCharacters.SequenceOrigin(Gameplay::SequenceId::ShuttleBoarding).valid)) {
        SpaceportPark(pad.point, pad.forward, pad.surface);
        pad.up = pad.normal = Normalize(pad.point);
    } else {
        pad.point = up * (PlanetRadius + site.altitude);
        pad.surface = site.altitude;
    }
    pad.forward = Normalize(pad.forward - pad.normal * Dot(pad.forward, pad.normal));
    return pad;
}

// The pad in this frame's world: a moon carries its pads along its orbit.
Mission::Place D3DApp::MissionPlace(const MissionPad& pad) const {
    Mission::Place place;
    place.body = pad.body;
    place.radius = PlanetRadius;
    if (pad.body >= 0) {
        const auto& centre = mMoonCentres[size_t(pad.body)];
        place.centre = {centre.x, centre.y, centre.z};
        place.radius = Celestial::Moons[size_t(pad.body)].radius;
    }
    place.point = place.centre + pad.point;
    place.up = pad.up;
    return place;
}

// The bodies a route keeps clear of: Exolune and its air, then the moons (Mission::World's order).
Mission::World D3DApp::MissionWorld() const {
    Mission::World world;
    world.Add({}, PlanetRadius, FlightDynamics::EntrySpace);
    for (size_t i = 0; i < mMoonCentres.size(); ++i)
        world.Add({mMoonCentres[i].x, mMoonCentres[i].y, mMoonCentres[i].z}, Celestial::Moons[i].radius, 0);
    return world;
}

// Test the physical V9, including when the player is still walking to the spaceport.
bool D3DApp::AtTransportPad(const Mission::Site& site) const {
    if (!mMoonFrameValid || !mShip.Ready() || !mShip.HasTransportRig() || mShip.Profile().model != ShipModel::Navette ||
        site.body < -1 || site.body >= int(mMoonCentres.size()) || MoonAt(mShipPos) != site.body) return false;
    if (site.cityPark && (!mCity.Ready() || !mCharacters.SequenceOrigin(Gameplay::SequenceId::ShuttleBoarding).valid))
        return false; // no approximate catalogue coordinates for an assigned parking stand
    const auto in = ReadShuttle(mTransport, site.body, mShipPos, mShipVelocity);
    if (!in.Settled()) return false;
    return in.AtPad(MissionPlace(ResolveMissionPad(site)), site.cityPark ? Mission::BoardingRadius : site.deckRadius);
}

// Hand a live, occupied shuttle to the checklist. All refusals leave the world and cast intact.
bool D3DApp::TryStartTransport(const Mission::Definition& route) {
    if (mMission.Active() || !mCine.empty() || mPauseOpen || V9RecallActive() ||
        mComputerPilot.mode != FlightComputer::Mode::Manual || mComputerLandingHandoff || mComputerServo ||
        route.destination.body < -1 || route.destination.body >= int(mMoonCentres.size())) return false;
    if ((mView != View::Cockpit && mView != View::Chase) || !V9PilotAvailable() || mTransfer.active ||
        mPilotGrip.leaving || mPilotGrip.progress < 1 || mStartWalking) return false;
    if (!mTransport.CanWalk() || mTransport.manual[TransportEquipment::Hatch] == 0 ||
        !AtTransportPad(route.origin)) return false;
    if (route.origin.air && !mCharacters.HasSequence(Gameplay::SequenceId::ShuttleBoarding)) return false;

    mMissionPads[0] = ResolveMissionPad(route.origin);
    mMissionPads[1] = ResolveMissionPad(route.destination);
    mMission.Start(route, false);
    ArmPassengers(mGameplay, mCharacters, mMissionPads[0].air);
    AdvanceMission(0); // the pilot is already seated when the first checklist query arrives
    ++mUiRevision;
    return true;
}

// A route row's mission, after the row's own placement (GoToTest). With v= the mission is armed in flight, where the
// row put the ship. Otherwise the shuttle is parked on the departure pad, ramp down, and the pilot stands at the
// ramp's foot ("cockpit": sits at the controls). Any row without a mission ends the one in progress.
void D3DApp::StartMission(const TestView& row) {
    mMission.Stop();
    if (!row.mission || !mShip.Ready() || !mShip.HasTransportRig() || !mCine.empty()) return;
    Mission::Site sites[2] = {row.mission->origin, row.mission->destination};
    for (int i = 0; i < 2; ++i) {
        const int values = row.missionPadValues[i];
        if (values < 2) continue;
        sites[i].latitude = row.missionPad[i][0];
        sites[i].longitude = row.missionPad[i][1];
        if (values > 2) sites[i].heading = row.missionPad[i][2];
        if (values > 3) sites[i].altitude = row.missionPad[i][3];
        sites[i].cityPark = false;
        sites[i].deckIndex = -1;
    }
    const auto boarding = Gameplay::SequenceId::ShuttleBoarding;
    mGameplay.Stop(boarding);
    for (int i = 0; i < 2; ++i) mMissionPads[i] = ResolveMissionPad(sites[i]);
    if (row.airborne) {
        if (mView == View::Free) { // the ship comes to the row's camera, at the row's speed
            SetView(View::Cockpit);
            mShipVelocity = mShipForward * row.initialSpeed;
        }
        mStartWalking = false;
        mMission.Start(*row.mission, true, row.missionPadValues[1] >= 2);
        // Restoring an airborne departure includes the actual seated cast.
        if (mMissionPads[0].air && mCharacters.HasSequence(boarding)) {
            mGameplay.Stop(Gameplay::SequenceId::ShuttleDisembark);
            mCharacters.ResetSequence(boarding, true);
            mGameplay.Trigger(boarding);
            mGameplay.Advance(boarding, 0, true);
            const auto manifest = mCharacters.SequenceState(boarding);
            mGameplay.SyncProgress(boarding, manifest.done, manifest.total);
            mMission.called = true;
            mMission.seats = manifest.passengers;
            mMission.aboard = manifest.passengersSeated;
        }
        return;
    }
    // The pad's own place for the camera first: it selects the body, places its centre and starts its ground afresh.
    const auto from = ResolveBankSite(sites[0]);
    if (from.body >= 0) PlaceMoonCamera(from.latitude, from.longitude, 0, from.heading, 3, unsigned(from.body));
    else PlaceCamera(from.latitude, from.longitude, 0, from.heading, from.altitude + 3);
    const MissionPad& pad = mMissionPads[0];
    if (mView == View::Free) SetView(View::Cockpit);
    ParkTransport(MissionPlace(pad).point, pad.normal, pad.forward, false);
    mTransportGroundKnown = pad.body < 0;
    if (pad.body < 0) mTransportGround = mGroundHeight = pad.surface;
    mLandingSite = {};
    mSearchTime = mPadStallTime = 0;
    UpdateShip(0); // the eye to the seat: the walk starts from the ship
    mStartWalking = !row.cockpit;
    mMission.Start(*row.mission, false, row.missionPadValues[1] >= 2);
    ArmPassengers(mGameplay, mCharacters, pad.air);
    ++mUiRevision;
}

// The automatic landing would take its command now, or flies already.
bool D3DApp::MissionLandable() const {
    using Phase = TransportEquipment::Phase;
    if (mTransport.phase == Phase::Approach) return true;
    return mTransport.phase == Phase::Flight &&
        TransportClearance() - TransportEquipment::PadDepth <= TransportEquipment::MaxApproachHeight &&
        Length(mShipVelocity) * 3.6 <= TransportEquipment::MaxApproachKmh;
}

// Each frame: what the mission reads of the game, then what its events change in it.
void D3DApp::AdvanceMission(double dt) {
    if (!mMission.Active()) return;
    if (!mShip.HasTransportRig() || !mMoonFrameValid) { mMission.Stop(); return; }
    const auto boarding = Gameplay::SequenceId::ShuttleBoarding;
    const auto& cast = mGameplay.State(boarding);
    Mission::Inputs in = ReadShuttle(mTransport, MoonAt(mShipPos), mShipPos, mShipVelocity);
    in.dt = dt;
    in.seated = TransportInView() || (CabinFlight() && mComputerPilot.mode!=FlightComputer::Mode::Manual);
    in.cast = mMissionPads[0].air && mCharacters.HasSequence(boarding);
    in.boarded = cast.phase == Gameplay::SequencePhase::Completed;
    if (in.cast && mMission.phase == Mission::Phase::Departure) {
        const auto manifest = mCharacters.SequenceState(boarding);
        in.aboard = manifest.passengersSeated;
        in.seats = manifest.passengers;
    } else if (!in.cast) {
        in.seats = V9Seats::Count;
    }
    in.landable = MissionLandable();
    in.forward = mShipForward;
    in.right = Cross(mShipUp, mShipForward);
    in.origin = MissionPlace(mMissionPads[0]);
    in.destination = MissionPlace(mMissionPads[1]);
    const uint32_t events = mMission.Advance(in, MissionWorld());

    // Started on the pad, the engines idle: heard in the cabin, read on the systems glass. The take-off then takes them.
    if (mMission.phase == Mission::Phase::Departure && mTransport.GroundLocked()) {
        const double idle = mMission.engines < 0 ? 0 : EngineIdle * std::min(1.0, mMission.engines / Mission::EngineSeconds);
        mFlightCues.engine += (idle - mFlightCues.engine) * -std::expm1(-dt / .8);
    }
    if ((events & Mission::Landed) && !(events & Mission::Completed)) // hold the ramp for the pilot's command
        mTransport.manual[TransportEquipment::Hatch] = 0;
    if (!events) return;
    if (events & Mission::Boarded) TransportNotice(L"Passagers \u00e0 bord.");
    if (events & Mission::CabinReady) TransportNotice(L"Cabine pr\u00eate.");
    if (events & Mission::EnginesRunning) TransportNotice(L"Moteurs stabilis\u00e9s.");
    if (events & Mission::Cleared) TransportNotice(L"D\u00e9collage autoris\u00e9.");
    if (events & Mission::Departed) TransportNotice(L"En route. La destination est sur l\u2019\u00e9cran de navigation.");
    if (events & Mission::Missed) TransportNotice(L"Pos\u00e9 hors de l\u2019aire. L red\u00e9colle : l\u2019\u00e9cran de navigation y ram\u00e8ne.");
    if (events & Mission::Landed) TransportNotice(L"Pos\u00e9 \u00e0 destination.");
    if (events & Mission::Completed) TransportNotice(L"Mission accomplie.");
    ++mUiRevision;
}

// The departure checklist's commands, before the ship's own keys. True when the mission answered the key.
// Keyboard, agent and automatic departure all use the same physical checklist.
bool D3DApp::RequestMissionStep(Mission::Step step) {
    using Step = Mission::Step;
    ++mUiRevision;
    if (!mMission.Request(step)) {
        if (mMission.refused >= 1 && MissionHint()) TransportNotice(MissionHint());
        return false;
    }
    switch (step) {
    case Step::Passengers:
        TransportNotice(L"Passagers appel\u00e9s \u00e0 l\u2019embarquement.");
        break;
    case Step::Cabin:
        TransportNotice(L"Cabine : ceintures attach\u00e9es, annonce aux passagers.");
        break;
    case Step::Engines:
        ShipSound(ShipCue::Ignition);
        TransportNotice(L"D\u00e9marrage des moteurs.");
        break;
    case Step::Clearance:
        RequestRadio();
        TransportNotice(L"Autorisation de d\u00e9collage demand\u00e9e.");
        break;
    default: return false;
    }
    return true;
}

bool D3DApp::MissionKey(WPARAM key) {
    if (!mMission.Active() || !mShip.HasTransportRig()) return false;
    if (key >= VK_NUMPAD0 && key <= VK_NUMPAD9) key = key - VK_NUMPAD0 + '0';
    using Step = Mission::Step;
    const bool departure = mMission.phase == Mission::Phase::Departure;
    if (key == '5' && TransportInView() && mTransport.phase == TransportEquipment::Phase::Parked) {
        const int manual = mTransport.manual[TransportEquipment::Hatch];
        const bool lowered = manual >= 0 ? manual != 0 : mTransport.target[TransportEquipment::Hatch];
        if (mMission.MayMoveHatch(lowered)) return false; // the ship's own switch
        if (MissionHint()) TransportNotice(MissionHint());
        return true;
    }
    if (key == '7') {
        if (departure) RequestMissionStep(Step::Passengers);
        return true;
    }
    if (!departure) return false;
    switch (key) {
    case '8': RequestMissionStep(Step::Cabin); return true;
    case '9': RequestMissionStep(Step::Engines); return true;
    case VK_RETURN: RequestMissionStep(Step::Clearance); return true;
    default: return false;
    }
}

// On foot during a mission, the pilot boards from beside the shuttle, and takes the seat.
bool D3DApp::MissionMayBoard() {
    if (!mMission.Active() || !mShip.HasTransportRig()) return true;
    if (Length(mWalkFoot - mShipPos) > BoardingReach) {
        mMissionFarUntil = mClock + 4;
        return false;
    }
    mWalkReturnView = mShip.Profile().cockpit ? View::Cockpit : View::Chase;
    return true;
}

bool D3DApp::MissionMayTakeOff() {
    if (mMission.MayTakeOff()) return true;
    if (MissionHint()) TransportNotice(MissionHint());
    return false;
}

// Over the mission's pad the automatic approach slides to the pad's centre before it descends.
Vec3d D3DApp::MissionPadDrift(Vec3d vertical) const {
    if (mMission.phase != Mission::Phase::Enroute || !mMission.guide.capture) return {};
    const Vec3d offset = MissionPlace(mMissionPads[1]).point - mShipPos;
    return FlightDynamics::Limited((offset - vertical * Dot(offset, vertical)) * .5, 30);
}

// The checklist's current line for the transport strip, where the ship's own hint would mislead.
const wchar_t* D3DApp::MissionHint() const {
    using Step = Mission::Step;
    using Mark = Mission::Mark;
    if (mMission.phase == Mission::Phase::Arrived) return L"Check-list  \u00b7  5  Ouvrir la rampe";
    if (mMission.phase != Mission::Phase::Departure) return nullptr;
    const Step step = mMission.Current();
    const bool running = step != Step::Count && mMission.At(step) == Mark::Running;
    switch (step) {
    case Step::Board: return L"Check-list  \u00b7  Monter par la rampe, puis E au poste pilote";
    case Step::Passengers: return running ? L"Check-list  \u00b7  Embarquement des passagers" : L"Check-list  \u00b7  7  Appeler les passagers";
    case Step::Hatch: return L"Check-list  \u00b7  5  Fermer la rampe";
    case Step::Cabin: return running ? L"Check-list  \u00b7  Annonce en cabine" : L"Check-list  \u00b7  8  Pr\u00e9parer la cabine";
    case Step::Engines: return running ? L"Check-list  \u00b7  Moteurs en d\u00e9marrage" : L"Check-list  \u00b7  9  D\u00e9marrer les moteurs";
    case Step::Clearance: return running ? L"Check-list  \u00b7  Autorisation demand\u00e9e" : L"Check-list  \u00b7  Entr\u00e9e  Demander l\u2019autorisation";
    case Step::Takeoff: return running ? nullptr : L"Check-list  \u00b7  L  D\u00e9coller";
    default: return nullptr;
    }
}

// The mission computer's block of the ship's constants, in ship axes (Ship.hlsli). Without a mission: all at rest.
void D3DApp::WriteMissionGlass(Ship::Constants& ship, const Vec3d& left, const Vec3d& back) const {
    Mission::Axes axes;
    axes.left = left;
    axes.back = back;
    axes.up = mShipUp;
    const Mission::Display glass = Mission::Show(mMission, axes, mShipVelocity);
    auto four = [](const std::array<float, 4>& v) { return XMFLOAT4(v[0], v[1], v[2], v[3]); };
    ship.guide = four(glass.aim);
    ship.guideBody = four(glass.body);
    ship.guideFlow = four(glass.flow);
    ship.guidePad = four(glass.pad);
    ship.guideState = {float(glass.mode), glass.timeToGo, glass.brake, glass.standby};
    ship.guideCue = {glass.capture, glass.refused, 0.0f, 0.0f};
    for (size_t i = 0; i < glass.text.size(); ++i) {
        const float state = glass.state[i];
        XMFLOAT4& states = ship.textState[i / 4];
        (i % 4 == 0 ? states.x : i % 4 == 1 ? states.y : i % 4 == 2 ? states.z : states.w) = state;
        ship.text[i] = XMUINT4(glass.text[i][0], glass.text[i][1], glass.text[i][2], glass.text[i][3]);
    }
}
