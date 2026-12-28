// Mission.h - Pure C++ state for a transport mission: its sites, its departure checklist, its phases, the route
// guidance and what the shuttle's mission computer shows (ShipShuttleGuide.hlsli). No renderer and no GPU:
// tools/tests/mission_checks.cpp flies it. D3DAppMission.cpp feeds it the game's state and applies its answers.
#pragma once
#include "FlightFrame.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <string>

namespace Mission {
constexpr double Pi = 3.141592653589793;
inline double Clamp(double x, double lo, double hi) { return x < lo ? lo : x > hi ? hi : x; }

// A pad on a body. Exolune is body -1, a moon its index. The altitude stands in until the game knows the ground.
struct Site {
    const char* name; // the instrument's legend, at most nine glyphs
    int body;
    double latitude, longitude, altitude; // degrees, then metres above the body's radius
    double heading;                       // the parked nose, degrees east of north
    bool cityPark;                        // the city bank's parking anchor gives the exact pose when it is loaded
    bool air;                             // the passengers walk to the ramp: open air, or a pressurised dome
    double deckRadius = 0;                // known deck in metres, zero for an unmarked landing zone
    int deckIndex = -1;                   // physical deck in the loaded bank, independent of parked ships
};
struct Definition {
    const wchar_t* id;    // the route token: mission=<id>
    const wchar_t* alias;
    const char* title;
    Site origin, destination;
};
// Two pads of the banks (tools/city/lunar_spaceport.py, the hill city's parking anchor): the missions' data, never
// conditions. A route row replaces either one (D3DAppTests.cpp: depart=, vers=). On the Moon the nose faces Exolune.
constexpr Site LunarPad = {"AIRE 1", 0, -50.266596, -69.153419, 0, 16, false, false, 12.4, 1};
constexpr Site HillPad = {"AIRE 43", -1, -11.003365, 63.679099, 561.0, 45, true, true, 14};
constexpr Definition Catalogue[] = {
    {L"premier_vol", L"first_run", "PREMIER VOL", LunarPad, HillPad},
    {L"retour_lune", L"moon_return", "RETOUR LUNE", HillPad, LunarPad},
};
inline const Definition* Find(const std::wstring& token) {
    for (const Definition& d : Catalogue)
        if (token == d.id || token == d.alias) return &d;
    return nullptr;
}

// A site in world axes this frame: moons move, and a bank or the terrain refines a pad's ground.
struct Place {
    Vec3d point = {}, up = {0, 1, 0}; // the pad's ground and its vertical
    Vec3d centre = {};                // its body's centre
    double radius = 1;                // its body's radius (m)
    int body = -1;
};
inline Vec3d Direction(double latitude, double longitude) {
    const double a = latitude * Pi / 180, b = longitude * Pi / 180;
    return {std::cos(a) * std::cos(b), std::sin(a), std::cos(a) * std::sin(b)};
}
inline Place Resolve(const Site& site, Vec3d centre, double radius, double altitude) {
    Place place;
    place.up = Direction(site.latitude, site.longitude);
    place.centre = centre;
    place.radius = radius;
    place.body = site.body;
    place.point = centre + place.up * (radius + altitude);
    return place;
}

// The bodies a route keeps clear of. Going around one, the route holds its shell: above the air, or 2 % of the radius.
struct Sphere {
    Vec3d centre = {};
    double radius = 1, shell = 0;
};
struct World {
    std::array<Sphere, 4> bodies{}; // Exolune, then the moons: a site's body + 1
    unsigned count = 0;
    void Add(Vec3d centre, double radius, double atmosphere) {
        if (count < bodies.size()) bodies[count++] = {centre, radius, std::max(1.5 * atmosphere, .02 * radius)};
    }
};

constexpr double GateHeight = 1500;     // the approach gate above the pad (m), inside the automatic landing's envelope
constexpr double DescentSlope = 10 * Pi / 180; // a direct descent stays in the cone this far above the gate's horizon
constexpr double TerminalReach = 50000; // within this ground distance (m) a low approach aims straight at the gate
constexpr double PlanReach = 5000;      // the pad plan takes over within this ground distance (m)...
constexpr double PlanCeiling = 4000;    // ...and under this height above the pad (m), where the automatic landing answers
constexpr double CaptureReach = 400;    // the automatic approach centres on the pad from this ground distance (m)...
constexpr double CaptureSpeed = 300;    // ...and under this speed (m/s): the automatic landing refuses 1 200 km/h
constexpr double ArrivalRadius = 45;    // tolerance (m) for an unmarked landing zone
constexpr double BoardingRadius = 8;    // keep the cast at its assigned stand, within one V9 footprint of PARK
constexpr double StopSeconds = 1.6;     // the transport's brake sheds three quarters of its speed a second
                                        // (FlightDynamics.h): its stopping distance is this many seconds of travel
constexpr double ArcTurn = .05;         // around a body, the speed that turns the course .05 rad/s is advised
// The speed a distance to the pad allows (m/s): three seconds of travel near it, the brake's own reach beyond.
inline double Allowed(double distance) {
    return 20 + std::min(distance, PlanReach) / 3 + std::max(0.0, distance - PlanReach) / StopSeconds;
}

// What the navigation screen needs to lead the pilot to a pad.
struct Guide {
    bool active = false;
    Vec3d aim = {0, 0, 1};    // where to point the nose, a world direction
    Vec3d body = {0, -1, 0};  // the nearest body's centre, a world direction from the ship
    double bodyAngle = 0;     // its angular radius (rad)
    double distance = 0;      // to the pad (m)
    double timeToGo = -1;     // at the measured closing speed (s); negative while the pad gets no closer
    double brake = 0;         // 0 to 1: how far the speed exceeds what the remaining room allows
    double allowedSpeed = 0;  // the same limit, in m/s, for a coupled autopilot
    bool direct = false;      // the aim is the gate or the pad itself, not a way around a body
    bool plan = false;        // close enough for the pad plan
    double padRight = 0, padAhead = 0; // the plan: the pad from the ship, in its level frame (m)
    double range = 5000;      // the plan's outer ring (m)
    double height = 0;        // above the pad's level (m)
    bool capture = false;     // the automatic approach would centre on the pad
};

namespace Detail {
inline double Elevation(Vec3d direction, Vec3d up) { return std::asin(Clamp(Dot(Normalize(direction), up), -1.0, 1.0)); }
// The horizontal direction at `up` towards `towards`, or `fallback`'s when the target stands on the vertical.
inline Vec3d Level(Vec3d towards, Vec3d up, Vec3d fallback) {
    Vec3d flat = towards - up * Dot(towards, up);
    if (Length(flat) < 1e-9 * std::max(1.0, Length(towards))) flat = fallback - up * Dot(fallback, up);
    if (Length(flat) < 1e-9) flat = Cross(up, std::abs(up.y) < .9 ? Vec3d{0, 1, 0} : Vec3d{1, 0, 0});
    return Normalize(flat);
}
// The closest approach to `centre` of the segment from `from` to `to`, and whether it lies strictly between them.
inline double Passage(Vec3d from, Vec3d to, Vec3d centre, bool& between) {
    const Vec3d way = to - from;
    const double t = Dot(centre - from, way) / std::max(Dot(way, way), 1e-12);
    between = t > 0 && t < 1;
    return Length(from + way * Clamp(t, 0.0, 1.0) - centre);
}
// A route's step ahead while it holds a body's shell: far enough to curve smoothly, short enough to settle at
// three quarters of the shell's height.
inline double Stride(const Sphere& s) { return std::sqrt(.5 * s.shell * (s.radius + s.shell)); }
struct Way {
    Vec3d point;   // where to aim
    bool around;   // not the target itself
    double room;   // the travel before the course must curve (m)
    double arc;    // the radius of that curve (m)
};
// Past a body that is not the destination's: the target when the way is clear, the body's limb when the line would
// cut its shell, and from inside the shell a climb along it towards the target's side.
inline Way Around(const Sphere& s, Vec3d ship, Vec3d target, Vec3d right) {
    const Vec3d out = ship - s.centre;
    const double r = Length(out), cruise = s.radius + s.shell;
    const Vec3d up = out * (1 / r), flat = Level(target - ship, up, right);
    if (r > cruise) {
        bool between;
        if (Passage(ship, target, s.centre, between) >= cruise || !between) return {target, false, 0, 0};
        const double sine = cruise / r, reach = std::sqrt(r * r - cruise * cruise);
        return {ship + (flat * sine - up * std::sqrt(1 - sine * sine)) * reach, true, reach, cruise};
    }
    const double step = Stride(s) / cruise;
    const Vec3d ahead = s.centre + (up * std::cos(step) + flat * std::sin(step)) * cruise;
    if (Elevation(target - ship, up) >= Elevation(ahead - ship, up)) return {target, false, 0, 0};
    return {ahead, true, 0, cruise};
}
}

// Where to point from `ship` to reach the pad `to`. One rule for every body and every pad: aim at the gate above the
// pad when the ship stands in the cone over it or flies low nearby; otherwise go around the body on its shell and
// come down the cone; and never aim through another body. `forward` and `right` orient the pad plan.
inline Guide Route(const World& world, const Place& to, Vec3d ship, Vec3d velocity, Vec3d forward, Vec3d right) {
    using namespace Detail;
    Guide g;
    g.active = true;
    const Vec3d offset = ship - to.point;
    g.height = Dot(offset, to.up);
    const Vec3d under = offset - to.up * g.height; // from the pad to the point under the ship
    const double ground = Length(under), speed = Length(velocity);
    g.distance = Length(offset);
    double nearest = 1e300;
    for (unsigned i = 0; i < world.count; ++i) {
        const Vec3d to_body = world.bodies[i].centre - ship;
        const double d = Length(to_body);
        if (d - world.bodies[i].radius >= nearest || d < 1e-6) continue;
        nearest = d - world.bodies[i].radius;
        g.body = to_body * (1 / d);
        g.bodyAngle = d > world.bodies[i].radius ? std::asin(world.bodies[i].radius / d) : Pi / 2;
    }
    auto cue = [&](double allowed) {
        g.allowedSpeed = allowed;
        return Clamp((speed - allowed) / (.25 * allowed), 0.0, 1.0);
    };

    if (ground < PlanReach && g.height < PlanCeiling && g.height > -500) {
        g.plan = g.direct = true;
        const Vec3d ahead = Level(forward, to.up, Cross(right, to.up)), side = Cross(to.up, ahead); // a level view, nose up
        g.padRight = -Dot(under, side);
        g.padAhead = -Dot(under, ahead);
        g.range = ground < 80 ? 100 : ground < 240 ? 300 : ground < 800 ? 1000 : ground < 2000 ? 2500 : 5000;
        g.capture = ground < CaptureReach;
        const Vec3d over = to.point + to.up * std::max(g.height, 30.0) - ship;
        g.aim = Length(over) > 1 ? Normalize(over) : Normalize(forward);
        g.brake = cue(std::min(Allowed(g.distance), CaptureSpeed + std::max(0.0, ground - CaptureReach) / 3));
        return g;
    }

    const Vec3d gate = to.point + to.up * GateHeight;
    const unsigned home = unsigned(to.body + 1);
    Way way = {gate, false, Length(gate - ship), 0};
    if (home < world.count) {
        const Sphere& s = world.bodies[home];
        const Vec3d out = ship - s.centre;
        const double r = Length(out), cruise = s.radius + s.shell;
        const Vec3d up = out * (1 / r), flat = Level(gate - ship, up, right);
        const double angle = std::atan2(Length(Cross(up, to.up)), Dot(up, to.up)), travel = angle * s.radius;
        const bool low = travel < TerminalReach && r < cruise;
        if (!low && Elevation(ship - gate, to.up) < DescentSlope) {
            if (r > cruise) { // to the limb of the shell, on the gate's side
                const double sine = cruise / r, reach = std::sqrt(r * r - cruise * cruise);
                way = {ship + (flat * sine - up * std::sqrt(1 - sine * sine)) * reach, true, reach, cruise};
            } else {          // along the shell, then down the cone: a step ahead on that profile
                const double step = std::min(.25 * travel, Stride(s)), next = (travel - step) / s.radius;
                const double level = std::min(s.shell, GateHeight + std::max(0.0, travel - step - TerminalReach) * std::tan(DescentSlope));
                const Vec3d axis = Level(up, to.up, right); // from the pad's vertical towards the ship's
                way = {s.centre + (to.up * std::cos(next) + axis * std::sin(next)) * (s.radius + level), true, 0, cruise};
            }
        }
    }
    for (unsigned i = 0; i < world.count; ++i) {
        if (i == home) continue;
        const Way past = Around(world.bodies[i], ship, way.point, right);
        if (past.around) { way = past; break; }
    }
    g.aim = Normalize(way.point - ship);
    g.direct = !way.around;
    g.brake = cue(way.around ? std::min(ArcTurn * way.arc + way.room / StopSeconds, Allowed(g.distance)) : Allowed(g.distance));
    return g;
}

// The departure checklist, in order. Each step is a key and a line on the mission computer.
enum class Step : uint8_t { Board, Passengers, Hatch, Cabin, Engines, Clearance, Takeoff, Count };
enum class Mark : uint8_t { Waiting, Current, Running, Done };
enum class Phase : uint8_t { Inactive, Departure, Enroute, Arrived, Complete };
constexpr size_t Steps = size_t(Step::Count);
constexpr double CabinSeconds = 4, EngineSeconds = 5, ClearanceSeconds = 4.5, StandInBoarding = 9, WakeSeconds = 2.5;

// One frame of the game, as the mission reads it.
struct Inputs {
    double dt = 0;
    bool seated = false;   // the player is at the controls or aboard with guidance engaged
    bool grounded = false; // the gear carries the ship: parked, or closing before its lift
    bool parked = false;   // locked down on extended gear, outside the take-off sequence
    int body = -2;         // body under the shuttle, independent of the camera
    double gearDepth = 0;  // height of the shuttle origin over its support plane (m)
    bool lifting = false;  // the automatic take-off climbs to its hover
    double hatch = 0;      // the ramp: 0 closed, 1 open
    bool cast = false;     // a boarding sequence is loaded
    bool boarded = false;  // it has run to its end
    uint32_t aboard = 0, seats = 0; // Passengers only. The vehicle supplies capacity for a simulated boarding.
    bool landable = true;  // the automatic landing would take its command now
    Vec3d ship = {}, velocity = {}, forward = {0, 0, 1}, right = {1, 0, 0};
    Place origin, destination;

    bool Settled() const { return parked && grounded && !lifting && Length(velocity) < .14; }
    double Offset(const Place& pad) const {
        const Vec3d delta = ship - pad.point;
        return Length(delta - pad.up * Dot(delta, pad.up));
    }
    bool AtPad(const Place& pad, double deckRadius) const {
        // The tangent projection alone also hits the antipode. A surveyed deck additionally
        // rules out stacked surfaces. Allow a metre for sloped gear and deck grading.
        if (!Settled() || body != pad.body || !(Dot(ship - pad.centre, pad.up) > 0)) return false;
        if (deckRadius <= 0) return Offset(pad) <= ArrivalRadius;
        const double gap = Dot(ship - pad.point, pad.up) - gearDepth;
        return std::abs(gap) <= 1 && Offset(pad) <= deckRadius;
    }
};
// What a frame changed, for one-shot sounds and notices.
enum Event : uint32_t {
    Boarded = 1, CabinReady = 2, EnginesRunning = 4, Cleared = 8, Departed = 16, Landed = 32, Completed = 64,
    Missed = 128 // a touchdown en route, away from the pad
};

struct State {
    const Definition* definition = nullptr;
    Phase phase = Phase::Inactive;
    std::array<Mark, Steps> marks{};
    bool called = false;     // the pilot has called the passengers aboard
    double standIn = -1;     // without a cast the cabin fills on this clock (s)
    double cabin = -1, engines = -1, clearance = -1; // seconds since each command, negative before it
    double wake = 0;         // the screens' start-up, 0 to 1
    double refused = 0;      // a refused command's flash, 1 to 0
    double clock = 0;        // the flight's time (s), from leaving the pad to the touchdown
    double offset = 0;       // the touchdown's distance from the pad's centre (m)
    double deckRadius = 0;   // destination's physical deck, if known
    double range = -1, closing = 0; // the last distance to the pad (m) and its smoothed rate (m/s): moons move
    uint32_t aboard = 0, seats = 0;
    bool grounded = false;   // last frame's stable contact, to see a touchdown
    Guide guide;

    bool Active() const { return phase != Phase::Inactive; }
    void Stop() { *this = {}; }
    // Armed on the pad, the mission starts at its checklist. Armed in flight, it starts en route, screens on.
    void Start(const Definition& mission, bool airborne, bool customDestination = false) {
        *this = {};
        definition = &mission;
        deckRadius = customDestination ? 0 : mission.destination.deckRadius;
        phase = airborne ? Phase::Enroute : Phase::Departure;
        if (airborne) {
            wake = 1;
            marks.fill(Mark::Done);
        }
    }
    Step Current() const {
        for (size_t i = 0; i < Steps; ++i)
            if (marks[i] != Mark::Done) return Step(i);
        return Step::Count;
    }
    Mark At(Step step) const { return marks[size_t(step)]; }
    void Refuse() { refused = 1; }
    // The pilot's command for a step. True when the step starts now: the caller then acts in the world.
    bool Request(Step step) {
        if (phase != Phase::Departure) return false;
        if (step != Current()) { Refuse(); return false; }
        auto begin = [](double& timer) { return timer < 0 ? (timer = 0, true) : false; }; // a command already given stands
        switch (step) {
        case Step::Passengers: called = true; return begin(standIn);
        case Step::Cabin: return begin(cabin);
        case Step::Engines: return begin(engines);
        case Step::Clearance: return begin(clearance);
        default: Refuse(); return false;
        }
    }
    // The ramp closes once everyone is aboard. It may always open again: the steps after it then start over.
    bool MayMoveHatch(bool closingRamp) {
        if (phase != Phase::Departure || !closingRamp || Current() >= Step::Hatch) return true;
        Refuse();
        return false;
    }
    bool MayTakeOff() {
        if (phase != Phase::Departure || Current() == Step::Takeoff) return true;
        Refuse();
        return false;
    }

    uint32_t Advance(const Inputs& in, const World& world) {
        uint32_t events = 0;
        const double dt = std::max(0.0, in.dt);
        refused = std::max(0.0, refused - dt / .9);
        if (phase == Phase::Inactive) return 0;
        if (in.seated || wake >= 1 || phase != Phase::Departure) wake = std::min(1.0, wake + dt / WakeSeconds);
        guide = {};
        if (phase == Phase::Departure) {
            const std::array<Mark, Steps> before = marks;
            if (called && !in.cast) standIn += dt;
            // An open ramp takes the later commands back: closed again, the cabin is told again.
            for (double* timer : {&cabin, &engines, &clearance})
                if (in.hatch > .02) *timer = -1;
                else if (*timer >= 0) *timer += dt;
            seats = in.seats;
            aboard = !called ? 0 : in.cast ? in.aboard : std::min(seats, uint32_t(standIn / StandInBoarding * seats));
            const bool away = !in.grounded && !in.lifting &&
                (Dot(in.ship - in.origin.point, in.origin.up) > 30 || Length(in.ship - in.origin.point) > 60);
            const bool done[Steps] = {in.seated, called && (in.cast ? in.boarded : standIn >= StandInBoarding),
                in.hatch <= .02, cabin >= CabinSeconds, engines >= EngineSeconds, clearance >= ClearanceSeconds, away};
            const bool running[Steps] = {false, called, false, cabin >= 0, engines >= 0, clearance >= 0, !in.grounded};
            size_t current = 0;
            while (current < Steps && done[current]) ++current;
            for (size_t i = 0; i < Steps; ++i)
                marks[i] = i < current ? Mark::Done : i > current ? Mark::Waiting : running[i] ? Mark::Running : Mark::Current;
            auto reached = [&](Step step) { return before[size_t(step)] != Mark::Done && At(step) == Mark::Done; };
            if (reached(Step::Passengers)) events |= Boarded;
            if (reached(Step::Cabin)) events |= CabinReady;
            if (reached(Step::Engines)) events |= EnginesRunning;
            if (reached(Step::Clearance)) events |= Cleared;
            if (current == Steps) {
                phase = Phase::Enroute;
                clock = 0;
                events |= Departed;
            }
        }
        const bool atDestination = definition->destination.body == in.destination.body && in.AtPad(in.destination, deckRadius);
        // A touchdown is provisional until the ramp is walkable. Restore navigation on
        // departure, including a take-off command while the gear still carries the ship.
        if (phase == Phase::Arrived && !atDestination) {
            phase = Phase::Enroute;
            range = -1;
            closing = offset = 0;
        }
        if (phase == Phase::Enroute) {
            clock += dt;
            guide = Route(world, in.destination, in.ship, in.velocity, in.forward, in.right);
            if (range >= 0 && dt > 1e-6) closing += ((range - guide.distance) / dt - closing) * std::min(1.0, dt / .4);
            range = guide.distance;
            guide.timeToGo = closing > .5 ? guide.distance / closing : -1;
            guide.capture = guide.capture && in.landable;
            if (atDestination) {
                phase = Phase::Arrived;
                offset = in.Offset(in.destination);
                events |= Landed;
            } else if (in.Settled() && !grounded) events |= Missed;
        }
        grounded = in.Settled();
        if (phase == Phase::Arrived && in.hatch >= 1) {
            phase = Phase::Complete;
            events |= Completed;
        }
        return events;
    }
};

// The mission computer's glyphs (ShipShuttleGuide.hlsli, DOT_FONT): # is the return key, * the tick, ^ the degree.
inline uint32_t Glyph(char c) {
    if (c >= 'A' && c <= 'Z') return 1 + uint32_t(c - 'A');
    if (c >= 'a' && c <= 'z') return 1 + uint32_t(c - 'a');
    if (c >= '0' && c <= '9') return 27 + uint32_t(c - '0');
    switch (c) {
    case '.': return 37; case '-': return 38; case '/': return 39; case ':': return 40; case '%': return 41;
    case '>': return 42; case '<': return 43; case '+': return 44; case '\'': return 45; case '#': return 46;
    case '*': return 47; case '^': return 48;
    default: return 0;
    }
}
// Twenty glyphs a line, six bits each, five to a word.
using Line = std::array<uint32_t, 4>;
inline Line Pack(const char* text) {
    Line line{};
    for (unsigned i = 0; i < 20 && text[i]; ++i) line[i / 5] |= Glyph(text[i]) << (6 * (i % 5));
    return line;
}

// The ship's axes as its shaders know them, in the world: the pilot's left, aft and up.
struct Axes {
    Vec3d left = {1, 0, 0}, back = {0, 0, -1}, up = {0, 1, 0};
    std::array<float, 4> In(Vec3d v, double w) const { return {float(Dot(v, left)), float(Dot(v, back)), float(Dot(v, up)), float(w)}; }
};

// What the navigation glass shows: ShipFrame's mission computer block (Ship.hlsli), field for field.
// Modes: 0 its own compass, 1 the route scope, 2 the pad plan, 3 the text page.
// Line states: 0 hidden, 1 waiting, 2 current, 3 running, 4 done, 5 plain, 6 emphasis.
struct Display {
    int mode = 0;
    std::array<Line, 8> text{};
    std::array<float, 8> state{};
    float standby = 0, refused = 0;
    std::array<float, 4> aim = {0, -1, 0, 0};  // where to point the nose; w: the distance, in the unit of its legend
    std::array<float, 4> body = {0, 0, -1, 0}; // the nearest body's centre; w: its angular radius (rad)
    std::array<float, 4> flow = {0, -1, 0, 0}; // the direction of travel; w: 1 while the ship moves
    std::array<float, 4> pad = {0, 0, 5000, 0}; // the pad to the right and ahead (m), the outer ring (m), the height (m)
    float timeToGo = -1, brake = 0, capture = 0;
    void Write(unsigned row, float mark, const char* words) {
        text[row] = Pack(words);
        state[row] = mark;
    }
};
inline Display Show(const State& s, const Axes& axes = {}, Vec3d velocity = {}) {
    Display d;
    if (!s.Active() || !s.definition) return d;
    const Definition& m = *s.definition;
    char words[32];
    d.standby = float(1 - s.wake);
    d.refused = float(s.refused);
    if (s.phase == Phase::Departure) {
        d.mode = 3;
        std::snprintf(words, sizeof(words), "%-11.11s %8.8s", m.title, m.destination.name);
        d.Write(0, 5, words);
        const char* lines[Steps] = {"J A BORD", "7 PASSAGERS", "5 RAMPE", "8 CABINE", "9 MOTEURS", "# AUTORISATION", "L DECOLLAGE"};
        for (size_t i = 0; i < Steps; ++i) {
            if (Step(i) == Step::Passengers && s.called)
                std::snprintf(words, sizeof(words), "%-15s %2u/%-2u", lines[i], unsigned(s.aboard), unsigned(s.seats));
            else std::snprintf(words, sizeof(words), "%s", lines[i]);
            d.Write(unsigned(i) + 1, 1 + float(s.marks[i]), words);
        }
    } else if (s.phase == Phase::Enroute) {
        const Guide& g = s.guide;
        const double speed = Length(velocity);
        d.mode = g.plan ? 2 : 1;
        const bool metres = g.plan || g.distance < 10000; // whole numbers only: a decimal point is lost at a glance
        d.aim = axes.In(g.aim, metres ? g.distance : g.distance * .001);
        d.body = axes.In(g.body, g.bodyAngle);
        if (speed > 1) d.flow = axes.In(velocity * (1 / speed), 1);
        d.pad = {float(g.padRight), float(g.padAhead), float(g.range), float(std::max(0.0, g.height))};
        d.timeToGo = g.timeToGo < 99999 ? float(g.timeToGo) : -1;
        d.brake = float(g.brake);
        d.capture = g.capture ? 1.0f : 0.0f;
        d.Write(0, 6, m.destination.name);
        d.Write(1, 1, metres ? "DIST M" : "DIST KM");
        d.Write(2, 1, g.plan ? "HAUT M" : "TEMPS S");
        d.Write(3, 5, "FREIN");
        d.Write(4, 5, "AUTO L");
        d.Write(5, 1, g.plan ? "APPROCHE" : g.direct ? "DIRECT" : "CONTOUR");
    } else {
        d.mode = 3;
        const unsigned seconds = unsigned(s.clock + .5);
        d.Write(0, 5, m.title);
        std::snprintf(words, sizeof(words), "POSE %s", m.destination.name);
        d.Write(1, 4, words);
        if (s.phase == Phase::Complete) d.Write(2, 4, "RAMPE OUVERTE");
        else d.Write(2, 2, "5 OUVRIR LA RAMPE");
        if (s.phase == Phase::Complete) {
            d.Write(3, 6, "MISSION ACCOMPLIE");
            std::snprintf(words, sizeof(words), "TEMPS DE VOL  %2u:%02u", std::min(seconds / 60, 99u), seconds % 60);
            d.Write(5, 5, words);
            std::snprintf(words, sizeof(words), "ECART AU CENTRE %2u M", unsigned(std::min(s.offset + .5, 99.0)));
            d.Write(6, 5, words);
        }
    }
    return d;
}
}
