// A walking capsule in the connected air interval around its last position. Metres and seconds.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <functional>

struct WalkTerrain {
    static constexpr int Side = 9, Count = Side * Side;
    static constexpr double Cell = 0.5;
    static constexpr float OpenSky = 1e20f;
    std::array<float, Count> heights = {};
    // Explicit walk meshes can overlap in plan. Query them at the foot point,
    // after interpolating only the continuous ground underneath.
    std::function<bool(double,double,double&)> support;

    std::array<float, Count> ceilings;
    std::array<bool, Count> inflated = {};

    WalkTerrain() { ceilings.fill(OpenSky); }

    // One oriented contribution per source tile, in absolute metres. Layout matches WalkGround.hlsl.
    struct Column {
        float floor = -OpenSky, ceiling = OpenSky, exterior = -OpenSky, radial = -OpenSky;
        int winding = 0;
        unsigned overlap = 0, folded = 0;

        bool Accessible() const { return !winding && !overlap && floor>-OpenSky; }

        void Merge(const Column& b) {
            floor=std::max(floor,b.floor); ceiling=std::min(ceiling,b.ceiling);
            exterior=std::max(exterior,b.exterior); radial=std::max(radial,b.radial);
            winding+=b.winding; overlap|=b.overlap; folded|=b.folded;
        }
    };
    enum { Tiles = 5, SourceSide = 73 }; // 72 cells at 0.125 m, in tiles of 16
    static_assert(sizeof(Column)==7*sizeof(float),"walking column GPU layout");

    void Resolve(int i, const Column& air, double radius, bool recoverExterior) {
        heights[i]=air.radial;
        ceilings[i]=OpenSky;
        inflated[i]=air.folded!=0;
        if (!air.folded) return;
        if (recoverExterior && air.exterior>-OpenSky) {
            // A first entry inside rock can drop onto the exposed sheet; an established walker cannot change layer here.
            heights[i]=float(air.exterior-radius);
        } else if (air.Accessible()) {
            heights[i]=float(air.floor-radius);
            ceilings[i]=air.ceiling;
        } else {
            ceilings[i]=-OpenSky;
        }
    }

    bool Sample(double x,double y,double& h,double& sx,double& sy,double& ceiling,bool* capsule=nullptr,bool* onDeck=nullptr) const {
        const double gx = x / Cell + Side / 2, gy = y / Cell + Side / 2;
        if (gx < 0 || gy < 0 || gx >= Side - 1 || gy >= Side - 1) return false;
        const int ix = int(gx), iy = int(gy);
        const double u = gx - ix, v = gy - iy;
        const double a = heights[iy * Side + ix], b = heights[iy * Side + ix + 1];
        const double c = heights[(iy + 1) * Side + ix], d = heights[(iy + 1) * Side + ix + 1];
        const int first=iy*Side+ix;
        if (capsule) *capsule=inflated[first] || (u>0 && inflated[first+1]) || (v>0 && inflated[first+Side])
            || (u>0 && v>0 && inflated[first+Side+1]);
        ceiling=ceilings[first];
        double highest=a;
        if (u>0) { ceiling=std::min(ceiling,double(ceilings[first+1])); highest=std::max(highest,b); }
        if (v>0) { ceiling=std::min(ceiling,double(ceilings[first+Side])); highest=std::max(highest,c); }
        if (u>0 && v>0) { ceiling=std::min(ceiling,double(ceilings[first+Side+1])); highest=std::max(highest,d); }
        h = (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v;
        sx = ((b - a) * (1 - v) + (d - c) * v) / Cell;
        sy = ((c - a) * (1 - u) + (d - b) * u) / Cell;
        const bool deck = support && support(x, y, h);
        if (deck) sx = sy = 0;
        if (onDeck) *onDeck = deck;
        return std::isfinite(h) && std::isfinite(sx) && std::isfinite(sy) && highest<ceiling && h<ceiling;
    }

    bool Sample(double x, double y, double& h, double& sx, double& sy) const {
        double ceiling;
        return Sample(x,y,h,sx,sy,ceiling);
    }
};

struct Walker {
    static constexpr double Eye = 1.68, CrouchEye = 1.05, Radius = 0.25, MaxSlope = 1.0;
    static constexpr double RunSpeed = 3.6, MaxStep = 0.30, Settling = 0.04;
    struct Input { double x = 0, y = 0; bool sprint = false, crouch = false, jump = false; };
    double x = 0, y = 0, elevation = 0, vx = 0, vy = 0, vertical = 0, eye = Eye;
    double stride = 0, distance = 0;
    bool grounded = true;
    unsigned steps = 0;
    float landing = 0;
    float exertion = 0; // shared by the helmet glass and the regulator sound
    double gravity=9.81,waterFloor=.15;

    // A patch's new centre may expose a wall between the previous half-metre grid samples.
    // Keep only a pose already verified on this layer; reject a whole-body jump across its floor or roof.
    bool Fits(double floor,double ceiling) const {
        return elevation+Settling>=floor && elevation+eye<=ceiling+Settling && ceiling-floor>=CrouchEye;
    }

    // The caller rebases x/y and vx/vy into each new patch before advancing. No motion beyond sampled ground.
    void Advance(double dt, Input in, const WalkTerrain& terrain) {
        steps = 0; landing = 0;
        dt = std::min(std::max(dt, 0.0), 0.1);
        const double magnitude = std::hypot(in.x, in.y);
        if (magnitude > 1.0) { in.x /= magnitude; in.y /= magnitude; }
        const double speed = in.crouch ? 0.75 : in.sprint ? RunSpeed : 1.5;
        const double previousDistance = distance;
        const double strideLength = in.crouch ? 0.6 : in.sprint ? 1.1 : 0.78;
        for (double remaining = dt; remaining > 1e-8;) {
            const double step = std::min(remaining, 1.0 / 120.0); remaining -= step;
            double h=0,sx=0,sy=0,ceiling=WalkTerrain::OpenSky;
            bool fromDeck=false;
            if (!terrain.Sample(x,y,h,sx,sy,ceiling,nullptr,&fromDeck) || ceiling-h<CrouchEye) { vx=vy=vertical=0; break; }
            const double wantedEye=std::min(in.crouch ? CrouchEye : Eye,ceiling-elevation);
            eye+= (std::max(CrouchEye,wantedEye)-eye) * (1.0-std::exp(-step/0.12));
            // A changed patch can move either boundary slightly. Recover within its certified interval.
            eye=std::min(eye,ceiling-h);
            if (elevation+eye>ceiling) { elevation=ceiling-eye; vertical=std::min(vertical,0.0); }
            if (elevation<h) { elevation=h; vertical=0; grounded=true; }
            if (in.jump && grounded && !in.crouch && elevation+eye<ceiling-1e-5) { vertical=4.0; grounded=false; }
            in.jump=false;
            const double previousCeiling=ceiling;
            const double response = 1.0 - std::exp(-step / (grounded ? 0.1 : 0.6));
            vx += (in.x * speed - vx) * response; vy += (in.y * speed - vy) * response;
            const double oldX = x, oldY = y, oldElevation = elevation;
            auto allowed = [&](double nx, double ny) {
                bool padded=false;
                if (!terrain.Sample(nx,ny,h,sx,sy,ceiling,&padded) || h<waterFloor
                    || std::max(elevation,h)+eye>std::min(previousCeiling,ceiling)) return false;
                if (!padded) {
                    double edge,dx,dy,cap;
                    for (const auto& p : std::array<std::array<double, 2>, 4>{{{{Radius,0}},{{-Radius,0}},{{0,Radius}},{{0,-Radius}}}}) {
                        bool edgePadded=false;
                        const bool valid=terrain.Sample(nx+p[0],ny+p[1],edge,dx,dy,cap,&edgePadded);
                        if (!edgePadded && (!valid || edge>std::max(elevation,h)+MaxStep)) return false;
                    }
                }
                // A steep face blocks ascent; downhill motion and motion along the face remain possible.
                return !(std::hypot(sx, sy) > MaxSlope && sx * (nx - x) + sy * (ny - y) > 1e-6
                         && h > elevation - 0.02);
            };
            double nx = x + vx * step, ny = y + vy * step;
            if (!allowed(nx, ny)) {
                // Remove the uphill component, so contact slides along a wall rather than sticking to it.
                const double norm = sx * sx + sy * sy, into = vx * sx + vy * sy;
                if (norm > 1e-8 && into > 0) { vx -= sx * into / norm; vy -= sy * into / norm; }
                nx = x + vx * step; ny = y + vy * step;
                if (!allowed(nx, ny)) { nx = x; ny = y; vx = vy = 0; }
            }
            x = nx; y = ny;
            bool onDeck=false;
            if (!terrain.Sample(x,y,h,sx,sy,ceiling,nullptr,&onDeck)) { x=oldX; y=oldY; vx=vy=0; break; }
            const double travel = std::hypot(x - oldX, y - oldY);
            // A legal step down includes the last tread onto the ground.
            // Keep the continuous terrain's slope and ledge rule elsewhere.
            if (grounded && h >= elevation - ((fromDeck || onDeck) ? MaxStep : Settling + 1.2 * travel)) {
                elevation = h; vertical = 0;
            } else {
                grounded = false;
                vertical -= gravity * step;
                elevation += vertical * step;
                if (elevation+eye>ceiling && vertical>0) { elevation=ceiling-eye; vertical=0; }
                if (elevation <= h && vertical <= 0) {
                    landing = std::max(landing, float(std::min(-vertical / 5.0, 1.5)));
                    elevation = h; vertical = 0; grounded = true;
                }
            }
            if (grounded && travel > 1e-7) {
                const double length = std::hypot(travel, elevation - oldElevation);
                distance += length; stride += length;
                if (stride >= strideLength) { stride = std::fmod(stride, strideLength); ++steps; }
            }
        }
        if (dt > 0) {
            const double demand = std::min((distance - previousDistance) / (dt * RunSpeed), 1.0);
            exertion += float((demand - exertion) * (1.0 - std::exp(-dt / (demand > exertion ? 1.8 : 4.0))));
        }
    }
};
