// Read-only spherical queries over the game's terrain, climate and moving cloud map.
#include "D3DApp.h"
#include "PlanetMap.h"
#include "PlanetYear.h"
#include <algorithm>
#include <array>
#include <iomanip>
#include <limits>
#include <sstream>

namespace {
constexpr double Pi = Mission::Pi;
constexpr double Degrees = 180.0 / Pi;
constexpr double HotGroundC = 25.0;

double Unit(double x) { return std::max(-1.0, std::min(1.0, x)); }

Vec3d CellDirection(uint32_t cell) {
    double d[3];
    PlanetMap::CellDirection(cell, d);
    return {d[0], d[1], d[2]};
}

// A B-spline on the four-by-four texel footprint, equivalent to CloudSampleWeather's four bilinear reads.
std::array<double, 4> Cubic(double t) {
    const double s = 1 - t;
    return {s*s*s/6, (3*t*t*t-6*t*t+4)/6, (-3*t*t*t+3*t*t+3*t+1)/6, t*t*t/6};
}

struct Clouds { double low = 0, family = 0, high = 0; };

Clouds CloudMapAt(const std::vector<uint8_t>& map, Vec3d up, double windAngle) {
    constexpr int width = Climate::WeatherWidth, height = Climate::WeatherHeight;
    // CloudWeatherBackDP rotates longitude west into the weather frame. U wraps and V clamps at the poles.
    const double x = (.5 + (std::atan2(up.z, up.x) - windAngle)/(2*Pi))*width - .5;
    const double y = std::acos(Unit(up.y))/Pi*height - .5;
    const int ix = int(std::floor(x)), iy = int(std::floor(y));
    const auto wx = Cubic(x-ix), wy = Cubic(y-iy);
    Clouds result;
    for (int j = 0; j < 4; ++j) {
        const int row = std::max(0, std::min(height-1, iy+j-1));
        for (int i = 0; i < 4; ++i) {
            const int col = ((ix+i-1)%width + width)%width;
            const auto* rgb = &map[4*(row*width+col)];
            const double weight = wx[i]*wy[j]/255;
            result.low += weight*rgb[0];
            result.family += weight*rgb[1];
            result.high += weight*rgb[2];
        }
    }
    return result;
}

struct Reading {
    Vec3d up = {};
    PlanetMap::Surface terrain = {};
    double annualC = 0;
    float climate[Climate::Channels] = {};
    Clouds clouds;
    bool land() const { return terrain.elevation >= 0; }
    bool mountains() const { return terrain.elevation >= 1200 && terrain.relief >= 500; }
    double cloudIndex() const { return std::max(clouds.low, clouds.high); }
};

struct Chart {
    const std::vector<float>& elevation;
    const Climate::Map& climate;
    const std::vector<uint8_t>& weather;
    double windAngle;

    Reading at(Vec3d up) const {
        const double dir[] = {up.x, up.y, up.z};
        Reading r;
        r.up = up;
        r.terrain = PlanetMap::SurfaceAt(elevation, dir);
        Climate::At(climate, dir, r.climate);
        r.annualC = r.climate[Climate::Temperature] - .0065*std::max(0.0, r.terrain.elevation);
        r.clouds = CloudMapAt(weather, up, windAngle);
        return r;
    }
};

struct Frame {
    Vec3d up, north, east;
    double radiusKm;
    Vec3d point(double arc, double bearing) const {
        const Vec3d along = north*std::cos(bearing) + east*std::sin(bearing);
        return up*std::cos(arc) + along*std::sin(arc);
    }
    double range(Vec3d d) const { return radiusKm*std::atan2(Length(Cross(up,d)), Dot(up,d)); }
    double bearing(Vec3d d) const {
        return std::fmod(std::atan2(Dot(d,east),Dot(d,north)) + 2*Pi,2*Pi);
    }
    void location(std::ostream& out, Vec3d d) const {
        const double km = range(d);
        out << "\"lat\":" << Degrees*std::asin(Unit(d.y)) << ",\"lon\":" << Degrees*std::atan2(d.z,d.x)
            << ",\"distance_km\":" << km << ",\"bearing_deg\":";
        if (km < .001 || Pi*radiusKm-km < .001) out << "null";
        else {
            const char* const points[]={"N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW"};
            const double degrees=Degrees*bearing(d);
            out << degrees << ",\"compass_16\":\"" << points[int(degrees/22.5+.5)%16] << '"';
        }
    }
};

// The perpendicular foot is on the minor arc only when both endpoint tangents point towards it.
Vec3d NearestShore(const std::vector<Vec3d>& segments, Vec3d origin) {
    double best = -2;
    Vec3d nearest = {};
    for (size_t i = 0; i < segments.size(); i += 2) {
        const Vec3d a = segments[i], b = segments[i+1];
        const double ab = Dot(a,b), pa = Dot(origin,a), pb = Dot(origin,b);
        Vec3d candidate = pa >= pb ? a : b;
        if (pb > pa*ab && pa > pb*ab) {
            const Vec3d normal = Cross(a,b);
            const double square = Dot(normal,normal);
            if (square > 1e-20) {
                const Vec3d foot = origin - normal*(Dot(origin,normal)/square);
                if (Length(foot) > 1e-10) candidate = Normalize(foot);
            }
        }
        const double score = Dot(origin,candidate);
        if (score > best) { best = score; nearest = candidate; }
    }
    return nearest;
}

struct Sector {
    int samples = 0, land = 0, hot = 0, mountains = 0;
    double lowCloud = 0, highCloud = 0;
    double highest = -1e20, warmest = -1e20, landTemperatureSum = 0;
    void add(const Reading& r) {
        ++samples;
        land += r.land(); hot += r.land() && r.annualC >= HotGroundC; mountains += r.mountains();
        highest = std::max(highest, r.terrain.elevation);
        if (r.land()) {
            warmest = std::max(warmest, r.annualC);
            landTemperatureSum += r.annualC;
        }
        lowCloud += r.clouds.low;
        highCloud += r.clouds.high;
    }
};

struct Match {
    double score = -std::numeric_limits<double>::infinity();
    Reading value;
    void consider(double rank, const Reading& r) {
        if (rank > score) { score = rank; value = r; }
    }
    void write(std::ostream& out, const Frame& frame) const {
        if (!std::isfinite(score)) { out << "null"; return; }
        out << '{';
        frame.location(out,value.up);
        out << ",\"map_elevation_m\":" << value.terrain.elevation << ",\"regional_relief_m\":" << value.terrain.relief
            << ",\"annual_surface_air_c\":" << value.annualC << ",\"low_cloud_index\":" << value.clouds.low
            << ",\"high_cloud_index\":" << value.clouds.high << '}';
    }
};

void WriteRegion(std::ostream& out, const Chart& chart, const Frame& frame, const Reading& here,
                 const std::string& layer, double km) {
    const bool terrain = layer == "overview" || layer == "mountains";
    const bool heat = layer == "overview" || layer == "temperature";
    const bool sky = layer == "overview" || layer == "weather";
    const bool global = km >= Pi*frame.radiusKm;
    std::array<Sector,4> sectors = {};
    std::array<Sector,6> latitudeBands = {};
    Match highest, warmest, thickest, clearest, nearMountain, nearHot;
    auto nearMatch = [&](const Reading& r, double range) {
        if (r.mountains()) nearMountain.consider(-range,r);
        if (r.land() && r.annualC >= HotGroundC) nearHot.consider(-range,r);
    };
    auto extremes = [&](const Reading& r) {
        highest.consider(r.terrain.elevation,r);
        if (r.land()) warmest.consider(r.annualC,r);
        thickest.consider(r.cloudIndex(),r);
        clearest.consider(-r.cloudIndex(),r);
    };
    extremes(here);
    nearMatch(here,0);
    // Equal-area annuli and equally spaced bearings give each sample the same area on the sphere.
    constexpr int rings = 24, rays = 64;
    const double cap = 2*std::pow(std::sin(.5*km/frame.radiusKm),2);
    for (int ring = 0; ring < rings; ++ring) {
        const double arc = 2*std::asin(std::sqrt(.5*cap*(ring+.5)/rings));
        for (int ray = 0; ray < rays; ++ray) {
            const double bearing = (ray + (ring%2 ? .75 : .25))*2*Pi/rays;
            // A whole-planet survey uses a fixed geographic grid, wherever the pilot is.
            const Vec3d spot = global ? Vec3d{std::sin(arc)*std::cos(bearing), std::cos(arc),
                                               std::sin(arc)*std::sin(bearing)} : frame.point(arc,bearing);
            const auto r = chart.at(spot);
            const double localBearing = global ? frame.bearing(spot) : bearing;
            sectors[int((localBearing+Pi/4)/(Pi/2))%4].add(r);
            if (global && heat) {
                const int band = int((90+Degrees*std::asin(Unit(spot.y)))/30);
                latitudeBands[std::min(band,5)].add(r);
            }
            extremes(r);
            nearMatch(r,global ? frame.range(spot) : arc*frame.radiusKm);
        }
    }
    // A planetary overview also needs close directions. These extra samples do not enter area fractions.
    if (terrain || heat) {
        for (double range = 6; range < km; range *= 1.4) {
            for (int ray = 0; ray < 32; ++ray) {
                const auto r = chart.at(frame.point(range/frame.radiusKm,ray*2*Pi/32));
                nearMatch(r,range);
            }
        }
    }
    const char* names[] = {"north","east","south","west"};
    out << ",\"sampled_sectors\":{";
    for (int i = 0; i < 4; ++i) {
        const auto& s = sectors[i];
        if (i) out << ',';
        out << '"' << names[i] << "\":";
        if (!s.samples) { out << "null"; continue; }
        out << "{\"land_pct\":" << 100.0*s.land/s.samples;
        if (terrain) out << ",\"mountain_area_pct\":" << 100.0*s.mountains/s.samples << ",\"highest_m\":" << s.highest;
        if (heat) {
            out << ",\"hot_land_pct_of_area\":" << 100.0*s.hot/s.samples << ",\"warmest_land_c\":";
            if (s.land) out << s.warmest; else out << "null";
        }
        if (sky) out << ",\"mean_low_cloud_index\":" << s.lowCloud/s.samples << ",\"mean_high_cloud_index\":" << s.highCloud/s.samples;
        out << '}';
    }
    out << "},\"area_samples\":" << rings*rays;
    if (terrain) {
        out << ",\"nearest_sampled_mountains\":"; nearMountain.write(out,frame);
        out << ",\"highest_sample\":"; highest.write(out,frame);
    }
    if (heat) {
        out << ",\"hot_land_annual_threshold_c\":" << HotGroundC << ",\"nearest_sampled_hot_land\":";
        nearHot.write(out,frame);
        out << ",\"warmest_land_sample\":"; warmest.write(out,frame);
        if (global) {
            out << ",\"latitude_bands\":[";
            for (int i = 0; i < int(latitudeBands.size()); ++i) {
                const auto& band = latitudeBands[i];
                if (i) out << ',';
                out << "{\"south_deg\":" << 30*i-90 << ",\"north_deg\":" << 30*i-60
                    << ",\"land_samples\":" << band.land << ",\"mean_land_air_c\":";
                if (band.land) out << band.landTemperatureSum/band.land; else out << "null";
                out << ",\"pct_of_land_at_least_25c\":";
                if (band.land) out << 100.0*band.hot/band.land; else out << "null";
                out << '}';
            }
            out << ']';
        }
    }
    if (sky) {
        out << ",\"clearest_sample\":"; clearest.write(out,frame);
        out << ",\"cloudiest_sample\":"; thickest.write(out,frame);
    }
}
}

// March the signed regional elevation grid through zero. The one-cell halo covers both sides of
// every cubemap seam. Duplicate seam segments have the same location and distance.
void D3DApp::IndexComputerCoast() {
    mComputerCoast.clear();
    for (uint32_t face = 0; face < 6; ++face) {
        const uint32_t first = face*PlanetMap::Size*PlanetMap::Size;
        for (int y = -1; y < int(PlanetMap::Size); ++y) {
            for (int x = -1; x < int(PlanetMap::Size); ++x) {
                const uint32_t cell[] = {PlanetMap::OffsetCell(first,x,y), PlanetMap::OffsetCell(first,x+1,y),
                    PlanetMap::OffsetCell(first,x+1,y+1), PlanetMap::OffsetCell(first,x,y+1)};
                const float h[] = {mComputerElevation[cell[0]],mComputerElevation[cell[1]],
                                   mComputerElevation[cell[2]],mComputerElevation[cell[3]]};
                if ((h[0]<0)==(h[1]<0) && (h[1]<0)==(h[2]<0) && (h[2]<0)==(h[3]<0)) continue;
                Vec3d crossing[4];
                int count = 0;
                for (int i = 0; i < 4; ++i) {
                    const int j = (i+1)%4;
                    if ((h[i]<0)==(h[j]<0)) continue;
                    const double t = double(h[i])/(double(h[i])-h[j]);
                    crossing[count++] = Normalize(CellDirection(cell[i])*(1-t) + CellDirection(cell[j])*t);
                }
                if (count==4 && ((h[0]+h[1]+h[2]+h[3]<0)!=(h[0]<0))) std::swap(crossing[1],crossing[3]);
                mComputerCoast.insert(mComputerCoast.end(),crossing,crossing+count);
            }
        }
    }
}

std::string D3DApp::ReadComputerMap(const std::string& request) const {
    std::istringstream args(request);
    std::string layer, origin, extra;
    double lat, lon, km;
    if (!(args >> layer >> origin) || (layer!="overview" && layer!="coasts" && layer!="mountains" &&
        layer!="temperature" && layer!="weather")) return "error\tCouche cartographique inconnue.";
    const bool local = origin=="here";
    if (local) {
        if (!(args >> km)) return "error\tRayon cartographique manquant.";
        lat=lon=0;
    } else if (origin!="point" || !(args >> lat >> lon >> km)) {
        return "error\tCoordonnées cartographiques invalides.";
    }
    if (args >> extra || !std::isfinite(km) || km<0 || km>20050 || !(lat>=-90 && lat<=90 && lon>=-180 && lon<=180))
        return "error\tCoordonnées ou rayon cartographique hors domaine.";
    if (mComputerElevation.empty() || mComputerWeather.empty()) return "error\tLes couches planétaires sont indisponibles.";
    const double radiusKm = PlanetRadius/1000;
    km = std::min(km,Pi*radiusKm);
    const Vec3d position = mView==View::Walk ? mWalkFoot : mView==View::Free ? mCamPos : mShipPos;
    const bool planetReference = local && MoonAt(position)>=0;
    if (planetReference && km < Pi*radiusKm) return "error\tLa carte couvre Exolune. Précisez un lieu sur la planète.";
    if (local && !planetReference) {
        if (Length(position)<1) return "error\tPosition de bord indisponible.";
        const Vec3d up = Normalize(position);
        lat=Degrees*std::asin(Unit(up.y)); lon=Degrees*std::atan2(up.z,up.x);
    }
    const double cosLat=std::abs(lat)==90 ? 0 : std::cos(lat/Degrees);
    const Vec3d east={-std::sin(lon/Degrees),0,std::cos(lon/Degrees)};
    const Vec3d up={cosLat*east.z,std::sin(lat/Degrees),-cosLat*east.x};
    const Frame frame={up,Normalize(Cross(east,up)),east,radiusKm};
    const Chart chart={mComputerElevation,mClimateCpu,mComputerWeather,std::fmod(mWeatherTime*kWeatherWindSpeed/PlanetRadius,2*Pi)};
    const auto r=chart.at(up);
    std::ostringstream s;
    s << std::setprecision(8) << std::boolalpha << "ok\t{\"body\":\"Exolune\",\"seed\":" << mSettings.seed
      << ",\"origin\":\"" << (planetReference?"planet_reference":local?"observer":"coordinates")
      << "\",\"lat\":" << lat << ",\"lon\":" << lon << ",\"radius_km\":" << km << ",\"map_cell_km\":"
      << 2*radiusKm/PlanetMap::Size*std::pow(std::max({std::abs(up.x),std::abs(up.y),std::abs(up.z)}),1.5)
      << ",\"surface\":\"" << (r.land()?"land":"sea") << "\",\"map_elevation_m\":" << r.terrain.elevation
      << ",\"regional_relief_m\":" << r.terrain.relief << ",\"mountainous\":" << r.mountains();
    if (layer=="overview" || layer=="coasts") {
        s << ",\"nearest_mapped_coast\":";
        if (mComputerCoast.empty()) s << "null";
        else {
            const auto coast=NearestShore(mComputerCoast,up);
            s << '{'; frame.location(s,coast);
            s << ",\"within_radius\":" << (frame.range(coast)<=km) << '}';
        }
    }
    if (layer=="overview" || layer=="temperature" || layer=="weather") {
        s << ",\"climate\":{\"annual_surface_air_c\":" << r.annualC << ",\"seasonal_amplitude_c\":" << r.climate[Climate::Amplitude]
          << ",\"annual_precipitation_mm\":" << r.climate[Climate::Precipitation] << '}';
    }
    if (layer=="overview" || layer=="weather") {
        const double we=r.climate[Climate::WindEast], wn=r.climate[Climate::WindNorth];
        const double windSpeed=std::hypot(we,wn);
        s << ",\"synoptic_weather\":{\"simulation_seconds\":" << mWeatherTime << ",\"month\":" << PlanetYear::Month(mYearDay)
          << ",\"day\":" << PlanetYear::DayOfMonth(mYearDay) << ",\"low_cloud_index\":" << r.clouds.low
          << ",\"high_cloud_index\":" << r.clouds.high << ",\"cloud_family_sheet_to_cumulus\":" << r.clouds.family
          << ",\"prevailing_wind_speed_mps\":" << windSpeed << ",\"prevailing_wind_from_deg\":";
        if (windSpeed>.01) s << std::fmod(540+Degrees*std::atan2(we,wn),360); else s << "null";
        const bool atObserver=MoonAt(position)<0 && Length(position)>1 &&
            (local || frame.range(Normalize(position))<.25);
        const bool measured=atObserver && mCloudsOn && mWorldValid && Length(position-mWorldMeasuredPos)<250;
        const char* status=measured ? "measured" : !atObserver ? "away_from_observer" :
            !mCloudsOn ? "clouds_disabled" : "reading_unavailable";
        s << "},\"local_observation_status\":\"" << status << "\",\"local_observation\":";
        if (measured) {
            s << "{\"simulation_seconds\":" << mWorldMeasuredWeatherTime << ",\"altitude_m\":" << Length(mWorldMeasuredPos)-PlanetRadius
              << ",\"rain_intensity_0_1\":" << mHabitat[2].x << ",\"snow_intensity_0_1\":" << mHabitat[5].w
              << ",\"cloud_droplets_0_1\":" << mHabitat[2].y
              << ",\"extinction_per_km\":" << mHabitat[2].z << '}';
        } else s << "null";
    }
    if (km>0) WriteRegion(s,chart,frame,r,layer,km);
    s << '}';
    return s.str();
}
