// The planet's annual clock. Day zero is January 1 in a repeating 365-day year.
#pragma once
#include <algorithm>
#include <cmath>

namespace PlanetYear {
constexpr double Days = 365.0;
constexpr double Equinox = 79.0;
constexpr double Tilt = 23.44;
constexpr double Radians = 0.017453292519943295;
constexpr int Start[13] = {0,31,59,90,120,151,181,212,243,273,304,334,365};

inline double Wrap(double day) { return day - Days * std::floor(day / Days); }
inline double NorthWave(double day) { return std::sin((Wrap(day) - Equinox) * (360.0 / Days) * Radians); }
inline double Declination(double day) { return std::asin(std::sin(Tilt * Radians) * NorthWave(day)) / Radians; }
inline double InitialDay(double latitude) {
    // The rising branch preserves the authored startup sun on the first frame.
    const double ratio = std::sin(latitude * Radians) / std::sin(Tilt * Radians);
    return Wrap(Equinox + std::asin(std::max(-1.0, std::min(ratio, 1.0))) * Days / (360.0 * Radians));
}
inline int Month(double day) {
    return static_cast<int>(std::upper_bound(Start + 1, Start + 13, static_cast<int>(Wrap(day))) - Start);
}
inline double MidMonth(int month) { return 0.5 * (Start[month-1] + Start[month] - 1); }
inline int DayOfMonth(double day) { return static_cast<int>(Wrap(day)) - Start[Month(day)-1] + 1; }
inline double StepMonth(double day, int step) {
    const int month = (Month(day) - 1 + step + 12) % 12 + 1;
    return Start[month-1] + std::min(DayOfMonth(day), Start[month]-Start[month-1]) - 1;
}
}
