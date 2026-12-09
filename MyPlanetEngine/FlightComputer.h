#pragma once
#include "Mission.h"
#include <deque>
#include <string>
#include <vector>
#include <windows.h>

namespace FlightComputer {
struct Waypoint {
    int body = -1;
    double latitude = 0, longitude = 0, ground = 0;
};
enum class Mode { Manual, Hold, Departure, Route, Landing, Heading };
struct Pilot {
    Mode mode = Mode::Manual;
    std::vector<Waypoint> route;
    size_t leg = 0;
    bool land = false;
    double range = 0;
    double heading = 0, height = 0, speed = 0;
    std::string outcome = "idle";
    void End(const char* result, Mode next = Mode::Manual) {
        mode = next;
        outcome = result;
        route.clear();
        leg = 0;
        range = 0;
    }
};

// All model I/O runs in the companion process. One bounded local RPC is handled on the game thread.
// The return length is committed only after the full response is in the per-launch mapping.
class Link {
public:
    ~Link();
    bool Start(HWND game, const std::wstring& bootstrap);
    bool Running() const;
    bool Request(const COPYDATASTRUCT& packet, std::string& command) const;
    LRESULT Reply(const std::string& line) const;
    static constexpr ULONG_PTR Protocol = 0x45584331; // EXC1
private:
    void Close();
    HANDLE process = nullptr, job = nullptr, mapping = nullptr;
    char* reply = nullptr;
    std::string ticket;
};

struct Touchdown {
    unsigned seed;
    Waypoint site;
    double altitude;
    long long utc;
};
bool RecordTouchdown(const Touchdown& landing, int busyTimeoutMs = 0);
struct ChartSite {
    std::string id, kind;
    double latitude, longitude, ground, seaTemperature, annualRain, relief, slope;
};
bool ChartExists(const std::string& chart);
bool StoreChart(const std::string& chart, const std::vector<ChartSite>& sites);
std::string Utf8(const std::wstring& value);
std::wstring Wide(const std::string& value);
}
