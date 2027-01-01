// cl /nologo /EHsc /std:c++14 /I MyPlanetEngine tools\tests\check_sea_state.cpp && check_sea_state.exe
#include "SeaState.h"
#include <cstdio>
static int failures = 0;
static void Expect(bool ok, const char* what) { std::printf("%s %s\n", ok ? "PASS" : "FAIL", what); failures += !ok; }
int main()
{
    using namespace SeaState;
    const double R = 6371000;
    auto at = [](double lat, double lon) { lat *= Pi / 180; lon *= Pi / 180; return Vec3d{ std::cos(lat) * std::cos(lon), std::sin(lat), std::cos(lat) * std::sin(lon) }; };
    auto open = [](const Vec3d&) { return 1.0; };
    const Vec3d here = at(45, 0), east = East(here);
    Expect(Dot(east, at(45, 1)) > 0, "east is towards the larger longitudes");
    // Cyclonic turn: westerlies on the equator's side of a depression, in both hemispheres; the clouds' turn moves it.
    const auto turned = Turned({ 50, -10, 2000, 1, -50, 100, 2000, 1 }, 10 * Pi / 180);
    Expect(Length(turned[0].centre - at(50, 0)) < 1e-6, "a depression follows the clouds eastwards");
    Expect(Dot(WindOf(turned[0], here, R), east) > 10, "north: westerly south of the centre");
    Expect(Dot(WindOf(turned[1], at(-45, 110), R), East(at(-45, 110))) > 10, "south: westerly north of the centre");
    Expect(Length(WindOf(turned[0], at(50 - 18.1, 0), R)) == 0, "calm past its edge");
    double strongest = 0;
    for (double lat = 30; lat < 50; lat += .1) strongest = std::max(strongest, Length(WindOf(turned[0], at(lat, 0), R)));
    Expect(strongest > 23 && strongest < 24.5, "its strongest wind");
    // Land to the west, coast at the observer: a westerly blows offshore.
    auto coast = [&](const Vec3d& d) { return Dot(d, east) > -1e-4 ? 1.0 : 0.0; };
    const Vec3d strong = east * 15;
    const Waves windward = At(coast, {}, here, strong * -1, R), lee = At(coast, {}, here, strong, R), ocean = At(open, {}, here, strong, R);
    Expect(lee.fetch < 0.1 * windward.fetch, "sheltered under the wind of the land");
    Expect(std::abs(ocean.fetch - FetchMax) < 1, "full fetch on the open ocean");
    Expect(ocean.swellHeight > 1.75 && ocean.swellHeight < 1.85, "the open ocean's swell");
    Expect(windward.swellHeight < ocean.swellHeight && Dot(windward.swell, east) < 0, "the swell reaches the shore from the sea");
    const Waves storm = At(open, turned, here, east * 5, R), far = At(open, turned, at(20, 0), {}, R);
    Expect(WindSea(storm.speed, storm.fetch) > 6, "a storm's sea");
    Expect(far.swellHeight > ocean.swellHeight && far.swell.y < 0, "a depression's swell runs away from it");
    std::printf("storm %.1f m/s Hs %.1f swell %.1f m %.1f s; far swell %.1f m; lee fetch %.0f km\n", storm.speed,
        WindSea(storm.speed, storm.fetch), storm.swellHeight, storm.swellPeriod, far.swellHeight, lee.fetch / 1000);
    return failures;
}
