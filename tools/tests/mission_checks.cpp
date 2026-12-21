// The transport mission's pure logic (Mission.h) without a renderer: a pilot who only follows the navigation glass
// reaches every pad from anywhere without crossing a body, and the departure checklist holds its order.
#include "../../MyPlanetEngine/Mission.h"
#include "../../MyPlanetEngine/CelestialManifest.h"
#include "../../MyPlanetEngine/FlightComputerGuidance.h"
#include "../../MyPlanetEngine/TransportLanding.h"
#include <cstdio>
#include <cstdlib>
#include <string>

namespace {
using namespace Mission;
constexpr double PlanetRadius = 6378000, Atmosphere = 100000;

bool verbose = false; // -v prints every simulated flight
void require(bool valid, const char* message, const char* context = "") {
    if (valid && verbose && *context) std::printf("ok: %s %s\n", message, context);
    if (valid) return;
    std::fprintf(stderr, "FAIL: %s %s\n", message, context);
    std::exit(1);
}

// The moons on circular orbits at CelestialSystem.h's distances: enough to move the pads as the game does.
struct Sky {
    World world;
    Vec3d moons[3];
};
Sky SkyAt(double seconds) {
    const double distance[3] = {280000e3, 110000e3, 42000e3}, phase[3] = {2.52, 2.82, 3.19};
    Sky sky;
    sky.world.Add({}, PlanetRadius, Atmosphere);
    for (int i = 0; i < 3; ++i) {
        const double a = phase[i] + seconds * std::sqrt(Celestial::ExoluneGM * 1e9 / (distance[i] * distance[i] * distance[i]));
        sky.moons[i] = Vec3d{std::cos(a), .2 * std::sin(a), std::sin(a)} * distance[i];
        sky.world.Add(sky.moons[i], Celestial::Moons[i].radius, 0);
    }
    return sky;
}
Place PlaceAt(const Site& site, const Sky& sky) {
    return site.body < 0 ? Resolve(site, {}, PlanetRadius, site.altitude)
                         : Resolve(site, sky.moons[site.body], Celestial::Moons[site.body].radius, site.altitude);
}

// The transport's flight as FlightDynamics.h gives it to a pilot in a hurry: the course follows the nose, a burn
// gains half its speed a second, the brake sheds three quarters of it.
double BrakeLimit(double speed) {
    auto smooth = [](double lo, double hi, double x) { const double t = Clamp((x - lo) / (hi - lo), 0.0, 1.0); return t * t * (3 - 2 * t); };
    return 19 + 31 * smooth(20, 190, speed) + 64 * smooth(200, 1700, speed) + .42 * speed * smooth(2600, 45000, speed);
}
struct Pilot {
    Vec3d ship, nose, up;
    double speed = 0;
};
struct Flown {
    bool arrived = false;
    double seconds = 0, speed = 0, clearance = 1e300; // the closest any step came to a surface (m)
    bool around = false;                              // the route went around a body at some point
    Guide last;
};
// Flies until the pad plan takes over, or until the automatic approach's capture when `toCapture`.
Flown Fly(const Site& site, Pilot pilot, double start, bool toCapture, double limit = 3600) {
    Flown flown;
    const double dt = 1.0 / 30;
    Sky sky = SkyAt(start);
    for (double t = 0; t < limit; t += dt) {
        const Sky next = SkyAt(start + t + dt);
        for (int i = 0; i < 3; ++i) { // a ship near a moon is carried with it (D3DApp::UpdateCelestialFrame)
            const double weight = Celestial::MoonFrameWeight(Length(pilot.ship - sky.moons[i]), Celestial::Moons[i].radius);
            pilot.ship = pilot.ship + (next.moons[i] - sky.moons[i]) * weight;
        }
        sky = next;
        const Place pad = PlaceAt(site, sky);
        FlightFrame::Orthonormalize(pilot.nose, pilot.up);
        const Guide g = Route(sky.world, pad, pilot.ship, pilot.nose * pilot.speed, pilot.nose, Cross(pilot.up, pilot.nose));
        flown.last = g;
        flown.seconds = t;
        flown.speed = pilot.speed;
        flown.around = flown.around || !g.direct;
        if (toCapture ? g.capture && pilot.speed < CaptureSpeed : g.plan) { flown.arrived = true; break; }
        // The pilot brings the diamond to the centre, burns while it is there and brakes while the lamp is lit.
        const double off = std::acos(Clamp(Dot(pilot.nose, g.aim), -1.0, 1.0));
        if (off > 1e-9) {
            const Vec3d axis = Normalize(Length(Cross(pilot.nose, g.aim)) > 1e-12 ? Cross(pilot.nose, g.aim) : pilot.up);
            const double turn = std::min(off, std::min(1.2, off / .25) * dt);
            pilot.nose = Rotate(pilot.nose, axis, turn);
            pilot.up = Rotate(pilot.up, axis, turn);
        }
        if (g.brake > 0) pilot.speed = std::max(0.0, pilot.speed - std::max(1.8 * BrakeLimit(pilot.speed), .75 * pilot.speed) * dt);
        else if (off < .3) pilot.speed += std::max(40.0, .5 * pilot.speed / (1 + pilot.speed / 5e6)) * dt;
        const Vec3d from = pilot.ship;
        pilot.ship = pilot.ship + pilot.nose * (pilot.speed * dt);
        for (unsigned i = 0; i < sky.world.count; ++i) {
            bool between;
            const Sphere& body = sky.world.bodies[i];
            flown.clearance = std::min(flown.clearance, Detail::Passage(from, pilot.ship, body.centre, between) - body.radius);
        }
    }
    return flown;
}
Pilot Above(const Place& place, double height, Vec3d aside = {}) {
    Pilot pilot;
    pilot.ship = place.point + place.up * height + aside;
    pilot.up = place.up;
    pilot.nose = Detail::Level({.3, .2, .9}, place.up, {1, 0, 0}); // an arbitrary heading
    return pilot;
}

void checkRoutes() {
    char context[160];
    for (double start : {0.0, 40000.0, 250000.0, 900000.0}) // the moons elsewhere on their orbits
        for (const Definition& mission : Catalogue) {
            const Sky sky = SkyAt(start);
            const Place from = PlaceAt(mission.origin, sky), to = PlaceAt(mission.destination, sky);
            // From the hover the automatic take-off leaves the ship in, eight metres over its pad.
            const Flown flown = Fly(mission.destination, Above(from, 8), start, false);
            std::snprintf(context, sizeof(context), "(%s at %.0f s: %.0f s flown, %.0f m clear, %.0f m/s, %.0f m left%s)",
                          mission.title, start, flown.seconds, flown.clearance, flown.speed, flown.last.distance,
                          flown.around ? ", around" : "");
            require(flown.arrived, "the route reaches the pad plan from the other pad", context);
            require(flown.clearance > 5, "the route never meets a surface", context);
            require(flown.speed <= 1.3 * Allowed(flown.last.distance), "the brake lamp brings a speed the plan can stop", context);
            require(flown.seconds < 1500, "a transfer takes minutes, not hours", context);
            const Flown landed = Fly(mission.destination, Above(from, 8), start, true);
            std::snprintf(context, sizeof(context), "(%s at %.0f s: %.0f s flown, %.0f m/s, %.0f m up, %.0f m left)",
                          mission.title, start, landed.seconds, landed.speed, landed.last.height, landed.last.distance);
            require(landed.arrived, "the plan leads into the automatic approach's capture", context);
            require(landed.last.height > 20 && landed.last.height < PlanCeiling, "the capture stands over the pad, inside the landing's envelope", context);
            (void)to;
        }
    // From anywhere around the destination: low on the far side, high overhead, deep space, skimming the far limb.
    const Sky sky = SkyAt(0);
    for (const Definition& mission : Catalogue) {
        const Place to = PlaceAt(mission.destination, sky);
        const double radius = to.radius;
        const Vec3d east = Detail::Level({0, 0, 1}, to.up, {1, 0, 0});
        struct Start { const char* name; Vec3d up; double height; double speed; };
        const Vec3d far = to.up * -1, side = east, oblique = Normalize(to.up * -.8 + east * .6);
        const Start starts[] = {
            {"far side, on the ground", far, 10, 0}, {"far side, in the shell", far, .01 * radius, 3000},
            {"far side, high", far, 2 * radius, 20000}, {"quarter way, low", side, 2000, 200},
            {"quarter way, high", side, radius, 0}, {"oblique, on the ground", oblique, 10, 0},
            {"overhead, high", to.up, 3 * radius, 0}, {"overhead, low", to.up, 30000, 0},
            {"near, low", Normalize(to.up + east * .004), 900, 60}, {"near, below the gate", Normalize(to.up + east * .02), 300, 0},
            {"deep space", Normalize(to.up * .2 + east), 40 * radius, 500000},
        };
        for (const Start& s : starts) {
            Pilot pilot;
            pilot.ship = to.centre + s.up * (radius + to.radius * 0 + s.height + (s.height < 5000 ? 600.0 : 0.0));
            pilot.up = s.up;
            pilot.nose = Detail::Level({.3, .2, .9}, s.up, {1, 0, 0});
            pilot.speed = s.speed;
            const Flown flown = Fly(mission.destination, pilot, 0, true);
            std::snprintf(context, sizeof(context), "(%s to %s: %.0f s flown, %.0f m clear, %.0f m/s, %.0f m left%s)",
                          s.name, mission.destination.name, flown.seconds, flown.clearance, flown.speed, flown.last.distance,
                          flown.around ? ", around" : "");
            require(flown.arrived, "the route reaches the capture from anywhere", context);
            require(flown.clearance > 5, "the route never meets a surface from anywhere", context);
        }
    }
}

void checkPlan() {
    const Sky sky = SkyAt(0);
    const Place pad = PlaceAt(HillPad, sky);
    const Vec3d east = Normalize(Cross(pad.up, {0, 1, 0})), north = Cross(east, pad.up);
    // Heading north, 600 m south of the pad and 200 m west of it: the pad lies ahead on the right.
    const Vec3d ship = pad.point + pad.up * 300 - north * 600 - east * 200, right = Cross(pad.up, north);
    require(Length(right - east) < 1e-9, "the planet's frame: facing north, east is on the right");
    Guide g = Route(sky.world, pad, ship, north * 50, north, right);
    require(g.plan && g.direct, "the plan takes over near the pad");
    require(std::abs(g.padAhead - 600) < 1e-6 && std::abs(g.padRight - 200) < 1e-6, "the plan places the pad in the ship's level frame");
    require(std::abs(g.height - 300) < 1e-6 && g.range == 1000 && !g.capture, "the plan's height, ring and capture");
    // The same place, banked and nose down: the plan stays a level view.
    Vec3d nose = Normalize(north - pad.up * .5), up = Normalize(pad.up + east * .4);
    FlightFrame::Orthonormalize(nose, up);
    g = Route(sky.world, pad, ship, north * 50, nose, Cross(up, nose));
    require(std::abs(g.padAhead - 600) < 1e-6 && std::abs(g.padRight - 200) < 1e-6, "a banked ship reads the same plan");
    g = Route(sky.world, pad, pad.point + pad.up * 80 + east * 120, {}, north, right);
    require(g.capture && g.range == 300 && std::abs(g.padRight + 120) < 1e-6, "inside the capture the pad lies to the left");
    g = Route(sky.world, pad, pad.point + pad.up * (PlanCeiling + 500), {}, north, right);
    require(!g.plan && g.direct && Dot(g.aim, pad.up) < -.99, "high overhead the scope points down at the gate");
    g = Route(sky.world, pad, pad.point + pad.up * 2000 + north * 30000, north * -40000.0, north * -1, right * -1);
    require(g.brake > 0, "the brake lamp lights when the room is short");
    g = Route(sky.world, pad, pad.point + pad.up * 2000 + north * 30000, north * -4000.0, north * -1, right * -1);
    require(g.brake == 0, "and stays dark at a speed the room allows");
}

std::string Read(const Line& line) { // a packed line back to text, trailing blanks dropped
    const char* glyphs = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-/:%><+'#*^";
    std::string text;
    for (unsigned i = 0; i < 20; ++i) text += glyphs[(line[i / 5] >> (6 * (i % 5))) & 63];
    while (!text.empty() && text.back() == ' ') text.pop_back();
    return text;
}

void checkChecklist() {
    const Sky sky = SkyAt(0);
    const Definition& mission = Catalogue[0];
    Inputs in;
    in.dt = .1;
    in.seats = 8; // This vehicle has four passenger rows of two, plus the pilot.
    in.origin = PlaceAt(mission.origin, sky);
    in.destination = PlaceAt(mission.destination, sky);
    in.ship = in.origin.point;
    in.grounded = true;
    in.hatch = 1;
    State s;
    require(!s.Active() && Show(s).mode == 0, "without a mission the glass keeps its compass");
    s.Start(mission, false);
    auto run = [&](double seconds) { uint32_t events = 0; for (double t = 0; t < seconds - 1e-9; t += in.dt) events |= s.Advance(in, sky.world); return events; };
    run(.5);
    require(s.phase == Phase::Departure && s.Current() == Step::Board && s.wake == 0, "armed on the pad: board first, screens dark");
    require(Show(s).standby == 1, "the screens wait for the pilot");
    require(!s.Request(Step::Passengers) && s.refused == 1, "a command out of order is refused, and flashes");
    in.seated = true;
    run(WakeSeconds + .2);
    require(s.Current() == Step::Passengers && s.wake == 1 && s.refused == 0, "seated: the screens wake, the passengers are next");
    require(!s.MayMoveHatch(true), "the ramp stays open until everyone is aboard");
    require(s.MayMoveHatch(false), "the ramp may always open");
    require(s.Request(Step::Passengers) && !s.Request(Step::Passengers), "the passengers are called once");
    uint32_t events = run(StandInBoarding * .5);
    require(s.At(Step::Passengers) == Mark::Running && s.aboard > 0 && s.aboard < s.seats && !(events & Boarded), "the cabin fills");
    Display d = Show(s);
    require(d.mode == 3 && Read(d.text[0]) == "PREMIER VOL  AIRE 43", "the page's title names the mission and its pad");
    require(Read(d.text[2]).rfind("7 PASSAGERS", 0) == 0 && Read(d.text[2]).find("/8") != std::string::npos && d.state[2] == 3,
            "the passengers' line excludes the pilot");
    require(d.state[1] == 4 && d.state[3] == 1, "done above, waiting below");
    events = run(StandInBoarding * .5 + .2);
    require((events & Boarded) && s.Current() == Step::Hatch && s.aboard == s.seats, "everyone aboard: the ramp is next");
    require(s.MayMoveHatch(true), "the ramp may close now");
    require(!s.Request(Step::Cabin), "the cabin waits for the ramp");
    in.hatch = 0;
    run(.2);
    require(s.Current() == Step::Cabin && s.Request(Step::Cabin), "ramp closed: the cabin is told");
    events = run(CabinSeconds + .2);
    require((events & CabinReady) && s.Current() == Step::Engines, "the cabin answers ready");
    // The ramp reopened: the cabin must be told again, and nothing later is kept.
    in.hatch = .6;
    run(.2);
    require(s.Current() == Step::Hatch && s.cabin < 0, "a reopened ramp takes the cabin's answer back");
    in.hatch = 0;
    run(.2);
    require(s.Current() == Step::Cabin && s.At(Step::Cabin) == Mark::Current, "and the cabin is asked again");
    s.Request(Step::Cabin);
    run(CabinSeconds + .2);
    require(!s.MayTakeOff() && s.refused == 1, "no take-off before the engines and the clearance");
    require(s.Request(Step::Engines), "engines start");
    events = run(EngineSeconds + .2);
    require((events & EnginesRunning) && s.Current() == Step::Clearance, "engines running: ask the tower");
    require(s.Request(Step::Clearance), "the clearance is asked");
    events = run(ClearanceSeconds + .2);
    require((events & Cleared) && s.Current() == Step::Takeoff && s.MayTakeOff(), "cleared: the take-off is free");
    // Leaving the seat stops nothing that was done, but the list waits for the pilot.
    in.seated = false;
    run(.2);
    require(s.Current() == Step::Board, "the list waits for the pilot");
    in.seated = true;
    run(.2);
    require(s.Current() == Step::Takeoff, "and resumes where the ship stands");
    // The lift: closing, then the automatic climb to its hover, then the pilot flies away.
    in.grounded = false;
    in.lifting = true;
    in.ship = in.origin.point + in.origin.up * 6;
    events = run(1);
    require(s.phase == Phase::Departure && s.At(Step::Takeoff) == Mark::Running, "the lift is not yet the departure");
    in.lifting = false;
    in.ship = in.origin.point + in.origin.up * 8;
    events = run(1);
    require(s.phase == Phase::Departure, "the hover over the pad is not yet the departure");
    in.ship = in.origin.point + in.origin.up * 40;
    in.velocity = in.origin.up * 30.0;
    events = run(.1);
    require((events & Departed) && s.phase == Phase::Enroute && s.guide.active, "thirty metres up: departed, the route shows");
    d = Show(s, {}, in.velocity);
    require(d.mode == 1 && Read(d.text[0]) == "AIRE 43" && Read(d.text[1]) == "DIST KM", "the scope names the pad and its distance");
    require(!s.Request(Step::Cabin) && s.MayTakeOff() && s.MayMoveHatch(true), "en route the checklist no longer answers or refuses");

    // The arrival: a touchdown elsewhere is not the mission's, one on the pad is, and the ramp ends it.
    in.velocity = {};
    in.body = in.destination.body;
    in.grounded = in.parked = true;
    in.ship = in.destination.point + Detail::Level({1, 0, 0}, in.destination.up, {0, 0, 1}) * 300;
    events = run(.5);
    require(s.phase == Phase::Enroute && s.guide.plan && (events & Missed), "landed beside the pad: the plan still leads to it");
    require(!(run(.5) & Missed), "and the miss is told once");
    in.ship = in.destination.point + Detail::Level({1, 0, 0}, in.destination.up, {0, 0, 1}) * 12;
    events = run(.2);
    require((events & Landed) && s.phase == Phase::Arrived && std::abs(s.offset - 12) < 1e-6, "landed on the pad");
    d = Show(s);
    require(d.mode == 3 && Read(d.text[1]) == "POSE AIRE 43" && d.state[2] == 2, "the page asks for the ramp");
    in.hatch = 1;
    events = run(.2);
    require((events & Completed) && s.phase == Phase::Complete, "ramp open: mission complete");
    d = Show(s);
    require(Read(d.text[3]) == "MISSION ACCOMPLIE" && Read(d.text[6]) == "ECART AU CENTRE 12 M", "the report");
    const double clock = s.clock;
    run(2);
    require(s.clock == clock, "the flight's clock stops at the touchdown");

    // With a cast the sequence itself tells who is aboard.
    State cast;
    cast.Start(mission, false);
    Inputs with = in;
    with = Inputs{};
    with.dt = .1; with.origin = in.origin; with.destination = in.destination; with.ship = in.origin.point;
    with.grounded = with.seated = true; with.hatch = 1; with.cast = true; with.seats = 6;
    cast.Advance(with, sky.world);
    require(cast.Request(Step::Passengers), "the cast is called");
    cast.Advance(with, sky.world);
    require(cast.seats == 6 && cast.aboard == 0, "the seated pilot does not fill a passenger seat");
    with.aboard = 4;
    for (int i = 0; i < 300; ++i) cast.Advance(with, sky.world);
    require(cast.Current() == Step::Passengers && cast.aboard == 4, "the cast boards at its own pace");
    with.aboard = with.seats;
    require(!(cast.Advance(with, sky.world) & Boarded) && !cast.MayMoveHatch(true),
            "the passenger count cannot bypass the sequence's completion gate");
    with.boarded = true;
    require((cast.Advance(with, sky.world) & Boarded) != 0, "the sequence's end is the boarding's");

    // Armed in flight, the mission starts en route with its screens on.
    State airborne;
    airborne.Start(Catalogue[1], true);
    require(airborne.phase == Phase::Enroute && airborne.wake == 1, "armed in flight: en route at once");
    require(Find(L"premier_vol") == &Catalogue[0] && Find(L"moon_return") == &Catalogue[1] && !Find(L"nulle_part"), "missions by token");
}

void checkLiveContact() {
    const Sky sky = SkyAt(0);
    const Definition& route = *Find(L"retour_lune");
    Inputs in;
    in.dt = .1;
    in.origin = PlaceAt(route.origin, sky);
    in.destination = PlaceAt(route.destination, sky);
    in.gearDepth = TransportEquipment::PadDepth;
    in.ship = in.origin.point + in.origin.up * in.gearDepth;
    in.body = in.origin.body;
    in.grounded = in.parked = true;
    require(in.AtPad(in.origin, BoardingRadius), "the V9 is on its stand before boarding");
    in.ship = in.ship + Detail::Level({1, 0, 0}, in.origin.up, {0, 0, 1}) * (BoardingRadius + 1);
    require(!in.AtPad(in.origin, BoardingRadius), "a neighbouring stand cannot receive the cast");

    State mission;
    mission.Start(route, true);
    const auto step = [&]() { return mission.Advance(in, sky.world); };
    const Place& pad = in.destination;
    const Vec3d centre = pad.point + pad.up * in.gearDepth;
    const Vec3d side = Detail::Level({1, 0, 0}, pad.up, {0, 0, 1});
    const auto enroute = [&](const char* reason) {
        require(!(step() & (Landed | Completed)) && mission.phase == Phase::Enroute && mission.guide.active, reason);
    };
    in.ship = centre;
    in.hatch = 1;
    enroute("the shuttle's body must match the named destination");
    in.body = pad.body;
    in.ship = pad.centre - (centre - pad.centre);
    enroute("the opposite side of the moon misses the pad");
    in.ship = centre + pad.up * 8;
    enroute("a higher surface above the deck misses the pad");
    in.ship = centre + side * (route.destination.deckRadius + 2);
    enroute("regolith just outside the lunar deck misses the pad");
    State custom;
    custom.Start(route, true, true);
    require(custom.Advance(in, sky.world) & Completed, "a custom landing zone retains the ordinary arrival tolerance");
    in.ship = centre;
    in.parked = false;
    enroute("closing for take-off is not parked");
    in.parked = true;
    in.velocity = side * 2;
    enroute("moving across the deck is not a stable landing");
    in.velocity = {};
    in.hatch = 0;
    require((step() & Landed) && mission.phase == Phase::Arrived, "stable lunar touchdown");
    in.hatch = .99;
    require(!step() && mission.phase == Phase::Arrived, "wait for a fully walkable ramp");
    in.parked = false;
    in.hatch = 0;
    enroute("a new take-off cancels the arrival and restores navigation");
    in.grounded = false;
    in.lifting = true;
    in.ship = centre + pad.up * 10;
    enroute("the lift is still en route");
    in.lifting = false;
    in.grounded = in.parked = true;
    in.ship = centre + side * 100;
    in.hatch = 1;
    require((step() & Missed) && mission.phase == Phase::Enroute, "opening elsewhere cannot cash in a past touchdown");
    in.ship = centre;
    in.hatch = 0;
    require(step() & Landed, "a fresh landing on the correct deck is accepted");
    in.hatch = 1;
    require((step() & Completed) && !step(), "completion fires once, even with the pilot away from the helm");
}

// Run the normal terminal controller, then the V9's approach and gear on a level lunar deck.
// The moon is frozen in its local frame. Scene obstacles and the dome motor need a native pass.
void checkLunarApproach(double dt) {
    const Sky sky = SkyAt(0);
    const Place pad = Resolve(LunarPad, sky.moons[0], Celestial::Moons[0].radius, 358.);
    FlightDynamics::Field field{};
    field.planetRadius = PlanetRadius;
    field.moonsPlaced = true;
    std::copy(std::begin(sky.moons), std::end(sky.moons), field.moons.begin());
    TransportEquipment rig;
    FlightDynamics::Controls controls{};
    FlightDynamics::Pilot pilot;
    FlightDynamics::Cues cues;
    FlightComputer::Plan plan;
    plan.land = true;
    controls.transport = &rig;
    controls.forward = Detail::Level({1, 0, 0}, pad.up, {0, 0, 1});
    controls.right = Cross(pad.up, controls.forward);
    Vec3d ship = pad.point + pad.up * 150 - controls.forward * 800 + controls.right * 90;
    Vec3d velocity = controls.forward * 80;
    for (double t = 0; t < 120; t += dt) {
        const auto up = Normalize(ship - pad.centre);
        const double clearance = Dot(ship - pad.point, pad.up);
        controls.up = controls.localUp = up;
        controls.terrainClearance = clearance;
        controls.descentRate = -Dot(velocity, up);
        if (!rig.Guided()) {
            const auto leg = FlightComputer::FlyLeg(sky.world, pad, pad.body, ship, velocity,
                controls.forward, controls.right, up, clearance, plan);
            controls.wantedVelocity = leg.velocity;
            if (leg.reached) {
                require(clearance < 85 && Length(velocity) < 18, "the route hands off inside the landing envelope");
                rig.SetPhase(TransportEquipment::Phase::Approach);
            }
        }
        controls.velocityCommand = !rig.Guided();
        if (rig.Guided()) {
            const Vec3d to = pad.point - ship;
            controls.landingDrift = FlightDynamics::Limited((to - up * Dot(to, up)) * .5, 12);
            controls.landingSite = true;
            const TransportLanding::Site site = {ship - pad.up * clearance, pad.up, true, true};
            const double lowest = TransportLanding::Lowest(site, ship, controls.forward, up);
            if (rig.position[TransportEquipment::Gear] == 1 &&
                TransportLanding::Touching(lowest, TransportLanding::CentreGap(site, ship), Dot(up, pad.up), Length(velocity))) {
                Inputs in;
                in.body = pad.body;
                in.parked = in.grounded = true;
                in.gearDepth = TransportEquipment::PadDepth;
                in.ship = ship;
                if (verbose) std::printf("AIRE 1 at %.0f Hz: offset %.3f m\n", 1 / dt, in.Offset(pad));
                require(in.AtPad(pad, LunarPad.deckRadius), "the autopilot lands inside the lunar deck");
                for (unsigned i = 0; i < 3; ++i) {
                    in.ship = TransportLanding::Foot(i, ship, controls.forward, up);
                    require(in.Offset(pad) < LunarPad.deckRadius, "each landing shoe rests on the deck");
                }
                return;
            }
        }
        FlightDynamics::Advance(dt, ship, velocity, cues, controls, pilot, field);
    }
    require(false, "the automatic approach reaches lunar touchdown");
}

void checkDisplay() {
    for (const Definition& mission : Catalogue)
        for (const char* text : {mission.title, mission.origin.name, mission.destination.name})
            for (const char* c = text; *c; ++c) require(*c == ' ' || Glyph(*c) != 0, "every character of a mission has a glyph", text);
    require(Read(Pack("L DECOLLAGE 9/9 #*^")) == "L DECOLLAGE 9/9 #*^" && Read(Pack("abc")) == "ABC", "lines pack and read back");
    require(Read(Pack("0123456789012345678901234")) == "01234567890123456789", "a line holds twenty glyphs");
    // The ship's axes: an aim on the pilot's right has a negative x, ahead a negative y, above a positive z.
    const Sky sky = SkyAt(0);
    State s;
    s.Start(Catalogue[0], true);
    Inputs in;
    in.dt = .1;
    in.destination = PlaceAt(Catalogue[0].destination, sky);
    in.ship = in.destination.point + in.destination.up * 2e7;
    const Vec3d to = Normalize(in.destination.point - in.ship);
    Vec3d nose = Detail::Level({0, 0, 1}, to, {1, 0, 0}), up = to * -1; // the pad straight below the belly
    in.forward = nose;
    in.right = Cross(up, nose);
    in.velocity = nose * 1000.0;
    s.Advance(in, sky.world);
    Axes axes;
    axes.back = nose * -1; axes.up = up; axes.left = Cross(nose, up);
    Display d = Show(s, axes, in.velocity);
    require(d.mode == 1 && d.aim[2] < -.99 && std::abs(d.aim[0]) < .02, "a pad below the belly reads straight down");
    require(d.flow[1] < -.99 && d.flow[3] == 1, "the flight path reads on the nose");
    require(d.body[2] < -.99 && d.body[3] > 0 && d.body[3] < 1.6, "the planet stands below, with its size");
    axes.back = to * -1; axes.left = in.right * -1; axes.up = nose; // now nose on the pad
    d = Show(s, axes, in.velocity);
    require(d.aim[1] < -.99, "nose on the pad: the aim reads dead ahead");
    axes.left = to * -1; axes.back = nose * -1; axes.up = Cross(axes.left, axes.back) * -1; // the pad on the right wing
    d = Show(s, axes, in.velocity);
    require(d.aim[0] < -.99, "a pad off the right wing reads on the right");
    require(d.aim[3] > 19000 && d.aim[3] < 21000 && Read(d.text[1]) == "DIST KM", "far away the distance reads in kilometres");
}
}

int main(int argc, char** argv) {
    verbose = argc > 1 && std::string(argv[1]) == "-v";
    checkPlan();
    checkChecklist();
    checkLiveContact();
    checkLunarApproach(1. / 30.);
    checkLunarApproach(1. / 60.);
    checkDisplay();
    checkRoutes();
    std::puts("mission checks: ok");
    return 0;
}
