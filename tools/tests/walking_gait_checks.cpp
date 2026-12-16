// Standalone C++17 checks. Compile this file alone, without the renderer or an audio device.
#include "../../MyPlanetEngine/WalkController.h"
#include <cstdio>
#include <cstdlib>

static void Require(bool ok, const char* message) {
    if (!ok) { std::fprintf(stderr, "FAIL: %s\n", message); std::exit(1); }
}

static bool Near(double a, double b) { return std::abs(a - b) < 1e-9; }

static void Cadence(const WalkTerrain& terrain, int hz) {
    Walker w;
    w.elevation = 10;
    double metres = 0, contacts = 0;
    Require(w.Gait() == 0, "initial contact");
    for (int i = 0; i < 6 * hz; ++i) {
        w.x = w.y = 0; // Rebase like the live terrain patch.
        const bool sprint = i >= hz && i < 2 * hz;
        const bool crouch = i >= 2 * hz && i < 4 * hz;
        w.Advance(1.0 / hz, {1, 0, sprint, crouch}, terrain);
        const double next = contacts + w.x / (crouch ? 0.60 : sprint ? 1.10 : 0.78);
        metres += w.x;
        Require(Near(w.distance, metres), "distance remains in metres");
        Require(w.Gait() >= 0 && w.Gait() < 2 && Near(w.Gait(), std::fmod(next, 2.0)), "continuous gait");
        Require(w.steps == unsigned(next) - unsigned(contacts), "one sound per alternating contact");
        contacts = next;
    }
}

static void Blocking(const WalkTerrain& terrain) {
    Walker w;
    w.elevation = 10;
    w.vx = 1.5;
    for (int i = 0; i < 5; ++i) w.Advance(.1, {1, 0}, terrain);
    Require(Near(w.distance, .75), "approach first contact");
    const double phase = w.Gait(), start = w.x;
    const float effort = w.exertion;
    for (int i = 0; i < 240; ++i) {
        w.Advance(.1, {1, 0, false, i > 0}, terrain, [&] {
            Require(w.steps == 0 && w.Gait() == phase && w.x > start, "resolve before committing");
            w.x = start;
            w.vx = 0;
        });
        Require(w.steps == 0 && w.Gait() == phase && Near(w.distance, .75), "wall and stance change");
    }
    Require(w.exertion < effort, "effort decays while blocked");
    w.Advance(.1, {1, 0}, terrain, [&] { w.x = start + .01; });
    Require(w.steps == 0 && Near(w.distance, .76), "clipped contact stays pending");
    w.Advance(.1, {1, 1}, terrain, [&] { w.x = start + .01; });
    Require(w.steps == 1 && Near(w.distance, .76 + w.y) && Near(w.Gait(), w.distance / .78), "wall slide");
}

static void VerticalMotion(WalkTerrain terrain) {
    Walker w;
    w.elevation = 10;
    w.vx = 1.5;
    terrain.support = [](double x, double, double& h) { h = x >= .02 ? 10.17 : 10; return true; };
    w.Advance(.1, {1, 0}, terrain);
    Require(Near(w.distance, .15 - .0125 + std::hypot(.0125, .17)), "tread retains its full 3D length");
    const double phase = w.Gait();
    for (int i = 0; i < 60; ++i) {
        w.Advance(1.0 / 120, {1, 0, false, false, i == 0}, terrain);
        Require(!w.grounded && w.steps == 0 && w.Gait() == phase, "no airborne contacts");
    }
}

int main() {
    WalkTerrain flat;
    flat.heights.fill(10);
    for (int hz : {30, 60, 144}) Cadence(flat, hz);
    Blocking(flat);
    VerticalMotion(flat);
    std::puts("Walking gait checks passed.");
}
