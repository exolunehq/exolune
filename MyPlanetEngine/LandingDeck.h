// Static ship support from the centre fan of a manufactured landing pad.
// The same walk triangles are used when the pilot steps off the ramp.
#pragma once
#include <algorithm>
#include <cmath>

struct LandingDeck {
    double x = 0, y = 0, z = 0, radius = 0;

    template<class Faces>
    static LandingDeck Fit(double x, double y, double base, const Faces& walk) {
        LandingDeck deck;
        double covered = 0;
        for (const auto& face : walk) {
            const decltype(face.a) corners[] = {face.a, face.b, face.c};
            for (int i = 0; i < 3; ++i) {
                const auto& a = corners[i];
                if (std::abs(a.x) > .001 || std::abs(a.y) > .001) continue;
                const auto& b = corners[(i+1)%3];
                const auto& c = corners[(i+2)%3];
                if (std::abs(b.z-a.z) > .001 || std::abs(c.z-a.z) > .001) continue;
                const double area = std::abs(double(b.x)*c.y - double(b.y)*c.x);
                if (area < 1e-8) continue;
                // Distance from the centre to the outer edge, inside every sector.
                const double r = area / std::hypot(double(b.x)-c.x, double(b.y)-c.y);
                if (!deck.radius) deck = {x, y, base + a.z, r};
                if (std::abs(base + a.z - deck.z) > .001) return {};
                deck.radius = std::min(deck.radius, r);
                covered += std::atan2(area, double(b.x)*c.x + double(b.y)*c.y);
                break;
            }
        }
        return std::abs(covered - 2*std::acos(-1.)) < .001 ? deck : LandingDeck{};
    }

    double Support(double east, double north, double ground) const {
        const double dx = east-x, dy = north-y;
        const double rr = dx*dx + dy*dy;
        if (rr >= radius*radius || ground >= z) return ground;
        // Join the level apron under the rim, inside the deck. Stay within
        // the slope envelope of Airless::Surface::Sweep and clear of stairs.
        return std::min(z, ground + 3*(radius-std::sqrt(rr)));
    }
};
