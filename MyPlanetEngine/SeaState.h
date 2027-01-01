// SeaState.h - the sea a place gets from its weather: the depressions' wind on top of the climate's, then the waves that
// wind raises over the open water upwind, and the swell sent by the ocean and by distant depressions. CPU only, no
// Direct3D: tools/tests/check_sea_state.cpp runs it alone.
#pragma once
#include <algorithm>
#include <cmath>
#include <vector>
#include "FlightFrame.h"

namespace SeaState
{
    const double Pi = 3.14159265358979323846, Gravity = 9.81;
    const double WindSpread = 5.0;       // m/s, the day's winds around the mean: ORBITAL_WIND_SPREAD, OceanGlint.hlsli
    const double StormWind = 24.0;       // m/s, a mature depression's strongest mean wind
    const double StormCore = 0.3;        // that wind's radius, a share of the depression's
    const double FetchMax = 4.0e5;       // m, the longest a wind blows straight in a depression
    const double SwellReach = 4.0e6;     // m, the distance over which a depression's swell loses 1/e of its height
    const double OpenSwell = 1.8;        // m, the swell of an ocean open on every side

    struct Depression { Vec3d centre; double radius, stage; }; // unit vector, m, 0 a wave to 1 occluded

    struct Waves
    {
        Vec3d wind = {};                 // m/s, the way the wind sea runs
        double speed = 0, fetch = 0;     // m/s, the day's winds included; m
        Vec3d swell = {};                // unit tangent, the way the swell runs
        double swellHeight = 0, swellPeriod = 8; // significant, m; s
    };

    inline double Smooth(double a, double b, double x) { x = std::min(std::max((x - a) / (b - a), 0.0), 1.0); return x * x * (3 - 2 * x); }
    inline Vec3d East(const Vec3d& up)
    {
        const Vec3d e = Cross(up, { 0, 1, 0 });
        return Normalize(Length(e) > 1e-6 ? e : Cross(up, { 1, 0, 0 }));
    }
    // The point `distance` along the great circle leaving the unit vector `up` by the unit tangent `along`.
    inline Vec3d Travel(const Vec3d& up, const Vec3d& along, double distance, double radius)
    {
        return up * std::cos(distance / radius) + along * std::sin(distance / radius);
    }

    // The depressions listed by Climate::Weather, turned with the clouds.
    inline std::vector<Depression> Turned(const std::vector<float>& listed, double angle)
    {
        std::vector<Depression> out;
        for (size_t k = 0; k + 3 < listed.size(); k += 4) {
            const double lat = listed[k] * Pi / 180, lon = listed[k + 1] * Pi / 180 + angle;
            out.push_back({ { std::cos(lat) * std::cos(lon), std::sin(lat), std::cos(lat) * std::sin(lon) }, listed[k + 2] * 1000.0, listed[k + 3] });
        }
        return out;
    }

    // One depression's wind: round its centre as its hemisphere turns it, 20 degrees inwards. Calm in the eye, strongest at
    // the core's radius, gone at its edge.
    inline Vec3d WindOf(const Depression& q, const Vec3d& up, double radius)
    {
        const double distance = radius * std::acos(std::min(std::max(Dot(up, q.centre), -1.0), 1.0)), r = distance / q.radius;
        if (r >= 1 || r < 1e-6) return {};
        const double x = r / StormCore, profile = x < 1 ? x * (2 - x) : std::pow(x, -0.5) * (1 - Smooth(0.6, 1, r));
        const double strength = StormWind * (0.5 + 0.5 * Smooth(0, 0.6, q.stage));
        const Vec3d outward = Normalize(up * Dot(up, q.centre) - q.centre);
        const Vec3d round = Cross(outward, up) * (q.centre.y >= 0 ? 1.0 : -1.0); // east and west as in East: a left-handed frame
        return (round * std::cos(20 * Pi / 180) - outward * std::sin(20 * Pi / 180)) * (strength * profile);
    }
    inline Vec3d StormWindAt(const std::vector<Depression>& storms, const Vec3d& up, double radius)
    {
        Vec3d wind = {};
        for (const Depression& q : storms) wind = wind + WindOf(q, up, radius);
        return wind;
    }

    // Open water met from `up` towards the unit tangent `along` before the land (m). `sea` gives a direction's share of sea,
    // 0 to 1. The first cells of land are crossed, for an observer on the beach.
    template <class Sea> double OpenWater(const Sea& sea, const Vec3d& up, const Vec3d& along, double limit, double radius)
    {
        double open = 1, fetch = 0, step = 8000;
        for (double at = 0; at < limit && open > 0.02; at += step, step *= 1.12) {
            const double share = sea(Travel(up, along, at + 0.5 * step, radius));
            if (at > 16000) open *= share;
            fetch += std::min(step, limit - at) * open * (at > 16000 ? 1.0 : share);
        }
        return fetch;
    }

    // Significant height of a wind sea (m): JONSWAP's growth with the fetch, up to the fully developed sea.
    inline double WindSea(double speed, double fetch)
    {
        return std::min(0.0016 * speed * std::sqrt(fetch / Gravity), 0.0246 * speed * speed);
    }

    template <class Sea> Waves At(const Sea& sea, const std::vector<Depression>& storms, const Vec3d& up, const Vec3d& mean, double radius)
    {
        Waves w;
        const Vec3d blown = mean + StormWindAt(storms, up, radius), east = East(up), north = Cross(east, up);
        w.wind = blown;
        w.speed = std::sqrt(Dot(blown, blown) + WindSpread * WindSpread);
        const double heading = std::atan2(Dot(blown, north), Dot(blown, east));
        auto tangent = [&](double angle) { return east * std::cos(angle) + north * std::sin(angle); };
        // Upwind, over the 90 degrees that feed the waves.
        double sum = 0, weights = 0;
        for (int i = -3; i <= 3; ++i) {
            const double a = i * Pi / 12, weight = std::cos(a) * std::cos(a);
            sum += weight * OpenWater(sea, up, tangent(heading + Pi + a), FetchMax, radius);
            weights += weight;
        }
        w.fetch = std::max(sum / weights, 1000.0);
        // The swell: the open ocean's, from each side according to its water, then the depressions'. Energies add.
        Vec3d along = {};
        double energy = 0;
        for (int i = 0; i < 8; ++i) {
            const Vec3d from = tangent(i * Pi / 4);
            const double height = OpenSwell * OpenWater(sea, up, from, FetchMax, radius) / FetchMax, e = height * height / 8;
            energy += e;
            along = along - from * (e * (1 - 0.7 * Dot(from, Normalize(blown + east * 1e-3)))); // rather the way of the wind
        }
        for (const Depression& q : storms) {
            const double distance = radius * std::acos(std::min(std::max(Dot(up, q.centre), -1.0), 1.0));
            if (distance < 1000 || distance > 3 * SwellReach) continue;
            const Vec3d from = Normalize(q.centre - up * Dot(up, q.centre));
            const double open = OpenWater(sea, up, from, distance, radius) / distance;
            const double strongest = StormWind * (0.5 + 0.5 * Smooth(0, 0.6, q.stage));
            const double height = 0.25 * WindSea(strongest, StormCore * q.radius) * Smooth(0, StormCore * q.radius, distance)
                * std::exp(-std::max(distance - q.radius, 0.0) / SwellReach) * Smooth(0.5, 1, open);
            energy += height * height;
            along = along - from * (height * height);
        }
        w.swellHeight = std::sqrt(energy);
        w.swell = Length(along) > 1e-9 ? Normalize(along) : tangent(heading);
        w.swellPeriod = std::min(8 + 1.2 * w.swellHeight, 15.0);
        return w;
    }
}
