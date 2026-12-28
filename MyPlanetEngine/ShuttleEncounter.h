// A close pass in a translating formation frame. The camera can observe the
// manoeuvre but cannot steer either craft or delay their separation.
#pragma once
#include "FlightFrame.h"

struct ShuttleEncounter {
    struct Pose { Vec3d position, forward, up, left; };
    static constexpr double Pi = 3.141592653589793;
    static constexpr double Split = 29.;
    static constexpr double End = Split + 14.;
    double age = 0, wave = -1, watched = 0;
    Vec3d forward = {}, up = {}, left = {}, outbound = {};
    bool active = false;

    void Begin(Vec3d nose, Vec3d roof, Vec3d destination) {
        *this = {};
        FlightFrame::Orthonormalize(nose, roof);
        forward = nose;
        up = roof;
        left = Cross(nose, roof);
        outbound = Length(destination) > 0 ? Normalize(destination) : nose;
        active = true;
    }

    static double Ease(double t) {
        t = std::max(0., std::min(1., t));
        return t * t * (3 - 2 * t);
    }

    Pose At(Vec3d ship) const {
        // Match speed just off the port bow, then clear the formation before
        // turning onto the other moon's bearing. All distances are metres.
        const double approach = std::max(0., 1 - age / 9.);
        const double glide = Ease(age / Split);
        Vec3d offset = left * (21 + 5 * approach * approach) + forward * (19 + 8 * glide - 46 * approach * approach)
                     + up * (1.4 + 1.8 * glide);
        Pose p = {ship + offset, forward, up, left};
        const double w = wave < 0 ? 0 : (age - wave) / 4.;
        if (w > 0 && w < 1)
            p.up = Rotate(up, forward, .55 * std::sin(2 * Pi * w) * std::sin(Pi * w));
        if (age > Split) {
            // Fly an expanding arc. Even a destination behind the lead ship
            // must never send the second shuttle back across its hull.
            const double t = age - Split, turn = Ease(t / 3.);
            const Vec3d radial = Normalize(offset);
            const Vec3d axis = Cross(radial, outbound);
            const double arc = std::atan2(Length(axis), Dot(radial, outbound)) * Ease((t - 2.) / 8.);
            const Vec3d normal = Length(axis) > 1e-8 ? Normalize(axis) : Normalize(Cross(radial, up));
            p.position = ship + Rotate(radial, normal, arc) * (Length(offset) + 4 * t * t * (1 + t));
            p.forward = Rotate(Normalize(forward * (1 - turn) + radial * turn), normal, arc);
            p.up = Rotate(up, normal, arc);
            FlightFrame::Orthonormalize(p.forward, p.up);
            p.up = Rotate(p.up, p.forward, .42 * std::sin(Pi * turn));
        }
        p.left = Cross(p.forward, p.up);
        return p;
    }

    // Test the centre of the actual projection, leaving room for the wings
    // and excluding a glimpse at the edge of a wide or zoomed view.
    static bool InFrame(Vec3d delta, Vec3d gaze, Vec3d vertical, double tanY, double aspect) {
        const double half = Dot(delta, gaze) * tanY;
        const Vec3d right = Cross(vertical, gaze);
        return std::abs(Dot(delta, right)) < half * std::min(1.15, .75 * aspect)
            && std::abs(Dot(delta, vertical)) < half * .82;
    }

    // Wait for a good view if possible. Even an unobserved flight salutes.
    // Only credit time looking at the moving wings, after the first call.
    void Advance(double dt, bool looking) {
        if (!active) return;
        age += std::max(0., dt);
        if (wave < 0 && ((age >= 6 && looking) || age >= Split - 8)) wave = age;
        if (wave >= 0 && age - wave < 4. && looking) watched += std::max(0., dt);
        if (age >= End) active = false;
    }
    bool SawWave() const { return watched >= 1.4; }
};
