// CPU behavioural fixtures for the exact contact algebra compiled by FlightGround.hlsl. No renderer or benchmark.
#include "../../MyPlanetEngine/FlightContact.h"
#include "../../MyPlanetEngine/TerrainFoldGrid.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <limits>
#include <utility>
#include <vector>

namespace Sweep {
using uint=unsigned;
struct float3 {
    float x,y,z;
    float3(float a,float b,float c):x(a),y(b),z(c) {}
    float3():x(0),y(0),z(0) {}
    float3 operator+(float3 v) const { return {x+v.x,y+v.y,z+v.z}; }
    float3 operator-(float3 v) const { return {x-v.x,y-v.y,z-v.z}; }
    float3 operator-() const { return {-x,-y,-z}; }
    float3 operator+(float s) const { return {x+s,y+s,z+s}; }
    float3 operator-(float s) const { return {x-s,y-s,z-s}; }
    float3 operator*(float s) const { return {x*s,y*s,z*s}; }
    float3 operator/(float s) const { return {x/s,y/s,z/s}; }
    float3& operator*=(float s) { x*=s;y*=s;z*=s;return *this; }
};
inline float dot(float3 a,float3 b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
inline float3 cross(float3 a,float3 b) { return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x}; }
using std::min; using std::max; using std::sqrt; using std::abs;
inline float3 min(float3 a,float3 b) { return {min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)}; }
inline float3 max(float3 a,float3 b) { return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)}; }
inline float frac(float a) { return a-std::floor(a); }
inline float smoothstep(float a,float b,float v) {
    const float t=max(0.f,min(1.f,(v-a)/(b-a))); return t*t*(3.f-2.f*t);
}
#include "../../MyPlanetEngine/TerrainBedProfile.hlsli"
#include "../../MyPlanetEngine/FlightColumn.hlsli"
}

static void Require(bool condition,const char* description) {
    if (!condition) { std::fprintf(stderr,"FAIL: %s\n",description);std::exit(1); }
}
static void Near(double actual,double expected,double tolerance,const char* description) {
    if (std::abs(actual-expected)>tolerance) {
        std::fprintf(stderr,"FAIL: %s: %.12g vs %.12g\n",description,actual,expected);std::exit(1);
    }
}

struct Triangle { Sweep::float3 a, b, c; };

// Recover one physical sample through two overlapping windows and through its parent.
// The projected coordinates can be millions of metres from the chart origin.
static void CheckFoldGrid() {
    using namespace TerrainFoldGrid;
    constexpr double radius = 6378000.0;
    const Vec3d directions[] = {{1,.31,-.27}, {-1,-.28,.97}, {.19,1,-.04},
        {0,-1,0}, {-.37,.82,1}, {.71,.68,-1}, {1,1,1}, {-.999999,1,0}};
    for (Vec3d point : directions) {
        const Vec3d up = Normalize(point);
        const BodyChart chart = Chart(up);
        double x, y;
        Project(chart, up, radius, x, y);
        const Vec3d self = Direction(chart, x, y, radius);
        Require(Length(self - up) * radius < 1e-6, "fold grid returns the same body point, including poles and chart edges");
        const Vec3d first = Direction(chart, x-128.0, y, radius);
        const Vec3d second = Direction(chart, x+128.0, y, radius);
        const LocalFrame previous = Rebase({}, first, up, radius);
        const LocalFrame current = Rebase(previous, second, up, radius);
        const auto node = [&](const LocalFrame& frame, Vec3d tracker, double eastOffset) {
            double planeX, planeY;
            Plane(frame, tracker, radius, planeX, planeY);
            return Normalize(frame.up*radius + frame.east*(Snap(planeX, frame.phaseX)+eastOffset)
                                             + frame.north*Snap(planeY, frame.phaseY));
        };
        const Vec3d shared = node(previous, up, 0.0);
        Require(Length(node(current, shared, 0.0)-shared)*radius < 1e-6, "a tangent change preserves the nearest rock vertex");
        Require(Length(node(current, shared, 12.5)-node(previous, up, 12.5))*radius < .001,
                "reanchoring at the pole or a cliff displaces neighbouring rock by less than one millimetre");
        for (unsigned level = 0; level+1 < TERRAIN_FOLD_GRID_LEVELS; ++level) {
            const double pitch = Pitch(level);
            Require(pitch > 0 && Pitch(level+1) == 2*pitch, "parent samples belong to the child lattice");
            const auto left = Origin(x, level), next = Origin(x + 2.5*pitch, level);
            const auto row = Origin(y, level);
            Require(next-left == 2 || next-left == 3, "the grid rolls by whole cells when crossing two or three columns");
            const double centreCell = x/pitch - left;
            Require(centreCell >= TERRAIN_FOLD_GRID_CELLS/2 && centreCell < TERRAIN_FOLD_GRID_CELLS/2 + 1,
                    "the same centred window rule works at negative and positive coordinates");
            const auto index = static_cast<long long>(std::llround(x / (2*pitch))) * 2;
            const auto other = static_cast<long long>(std::llround(y / (2*pitch))) * 2;
            Require(index >= next && index <= left+TERRAIN_FOLD_GRID_CELLS, "the sample belongs to both windows");
            const Vec3d before = Direction(chart, left*pitch + (index-left)*pitch,
                                          row*pitch + (other-row)*pitch, radius);
            const Vec3d after = Direction(chart, next*pitch + (index-next)*pitch,
                                         row*pitch + (other-row)*pitch, radius);
            const Vec3d parent = Direction(chart, (index/2)*Pitch(level+1), (other/2)*Pitch(level+1), radius);
            Require(Length(after - before) * radius < 1e-6, "panning does not translate an overlapping bed sample");
            Require(Length(parent - before) * radius < 1e-6, "refining does not translate a parent bed sample");
        }
    }
    // Both charts adjoining the +X/-Z cube edge contain these exact lattice nodes.
    const BodyChart xFace = Chart({1,0,-.999}), zFace = Chart({.999,0,-1});
    Require(xFace.axis != zFace.axis, "the seam fixture spans two body charts");
    for (double along : {-radius, -6.0, 0.0, 6.0, radius}) {
        const Vec3d seam = Normalize({radius,along,-radius});
        for (BodyChart chart : {xFace,zFace}) {
            double x,y;
            Project(chart,seam,radius,x,y);
            const double pitch = Pitch(0);
            Vec3d snapped = Direction(chart,std::round(x/pitch)*pitch,std::round(y/pitch)*pitch,radius);
            Require(Length(snapped-seam)*radius < 1e-6, "adjacent charts share the same world direction at their edge");
        }
    }
}

static bool ReadVector(Sweep::float3& v) { return bool(std::cin >> v.x >> v.y >> v.z); }

// The verifier can retain all contributions. A live implementation must bound
// their number and reject an incomplete column instead of inferring free air.
static int MeshColumn(const std::vector<Triangle>& mesh,size_t queries) {
    using namespace Sweep;
    float3 up;
    float radius;
    if (!ReadVector(up) || !(std::cin >> radius) || radius<=0 || abs(dot(up,up)-1)>1e-5 || mesh.empty()) return 2;
    float bottom=std::numeric_limits<float>::infinity(),top=-bottom;
    for (const auto& t : mesh) for (float3 v : {t.a,t.b,t.c}) {
        const float z=dot(v,up);
        bottom=min(bottom,z-radius-1.f); top=max(top,z+radius+1.f);
    }
    std::vector<std::pair<float,float>> bands, crossings;
    std::vector<FlightColumnBand> faces;
    for (const auto& t : mesh) {
        const auto b=FlightColumnTriangle(t.a,t.b,t.c,up,bottom,top,radius);
        faces.push_back(b);
        if (b.lower<=b.upper) bands.emplace_back(b.lower,b.upper);
        if (b.orientation!=0) crossings.emplace_back(b.crossing,b.orientation);
    }
    if (bands.empty() || crossings.empty()) return 3;
    std::sort(bands.begin(),bands.end()); std::sort(crossings.begin(),crossings.end());
    std::vector<std::pair<float,float>> solid;
    for (const auto& b : bands) {
        if (solid.empty() || b.first>solid.back().second+1e-5f) solid.push_back(b);
        else solid.back().second=max(solid.back().second,b.second);
    }
    // Inflated faces exclude touching the sheet. Its oriented winding also
    // excludes the solid interior between separated face bands.
    auto inside=[&](float z) {
        int winding=0;
        for (size_t i=0;i<crossings.size();) {
            const float height=crossings[i].first;
            int orientation=0;
            do { orientation+=int(crossings[i++].second); }
            while (i<crossings.size() && crossings[i].first<=height+1e-5f);
            if (height>z) winding+=(orientation>0)-(orientation<0);
        }
        return winding!=0;
    };
    std::vector<FlightContact::AirInterval> air;
    for (size_t i=1;i<solid.size();++i) {
        const float lo=solid[i-1].second,hi=solid[i].first;
        if (!inside(.5f*(lo+hi))) air.push_back({lo,hi});
    }
    air.push_back({solid.back().second});
    std::printf("%zu\n",air.size());
    for (const auto& interval : air) std::printf("%.9g %.9g\n",interval.floor,interval.ceiling);
    for (size_t k=0;k<queries;++k) {
        int accepted;
        double previous,requested,result=0.;
        if (!(std::cin >> accepted >> previous >> requested)) return 2;
        const bool valid=FlightContact::RecoverLayer(air.data(),unsigned(air.size()),accepted?&previous:nullptr,requested,result);
        // Compare the actual associative shader reduction and live CPU decoder
        // against the sorted, full-column reference, including interior solid.
        FlightContact::ColumnReduction live;
        for (size_t i=0;i<faces.size();) {
            FlightAirProbe group=FlightAirEmpty();
            const size_t end=min(faces.size(),i+137);
            while (i<end) group=FlightAirMerge(group,FlightAirBand(faces[i++],float(accepted?previous:requested)));
            Require(live.Add(group.floor,group.ceiling,group.exterior,float(2*group.winding+int(group.overlap))),"valid GPU column wire format");
        }
        FlightContact::AirInterval layer={0};
        Require(live.Interval(accepted!=0,layer)==valid,"live reduction finds the same accessible layer as exact sorted intervals");
        if (valid) Near(layer.Recover(requested),result,4e-5,"native readback recovers onto the same side");
        std::printf("%d %.9g\n",int(valid),result);
    }
    return 0;
}

// Accept the actual triangles of a terrain experiment on stdin. Each sweep returns
// the first fraction, contact normal and source triangle from the engine's solver.
static int MeshQueries(bool column) {
    using namespace Sweep;
    size_t triangles, sweeps;
    if (!(std::cin >> triangles >> sweeps)) return 2;
    std::vector<Triangle> mesh(triangles);
    for (auto& t : mesh)
        if (!ReadVector(t.a) || !ReadVector(t.b) || !ReadVector(t.c)) return 2;
    if (column) return MeshColumn(mesh,sweeps);
    for (size_t k = 0; k < sweeps; ++k) {
        float3 start, move;
        float radius;
        if (!ReadVector(start) || !ReadVector(move) || !(std::cin >> radius) || radius <= 0) return 2;
        FlightHit best = FlightNoHit();
        int first = -1;
        for (size_t i = 0; i < mesh.size(); ++i) {
            const Triangle& t = mesh[i];
            const FlightHit hit = FlightTriangle(t.a-start, t.b-start, t.c-start, move, radius);
            if (hit.fraction < best.fraction) { best = hit; first = int(i); }
        }
        std::printf("%.9g %.9g %.9g %.9g %d\n",best.fraction,best.normal.x,best.normal.y,best.normal.z,first);
    }
    return 0;
}

int main(int argc, char** argv) {
    if (argc == 2 && (!std::strcmp(argv[1],"--rock-bed") || !std::strcmp(argv[1],"--rock-bed-envelope"))) {
        const bool envelope=!std::strcmp(argv[1],"--rock-bed-envelope");
        float h,stage,bank,slope,curvature,fold,joint;
        while (std::cin >> h >> stage >> bank >> slope >> curvature >> fold >> joint)
            std::printf("%.9g\n",envelope?Sweep::CorniceBedTravel(h,stage,bank,slope,curvature,Sweep::CorniceBedLens(fold,joint))
                                     // The CPU port supplies only the 32 m warp and the 12 m joint;
                                     // the regional dip and outcrop terms are GPU-only (CorniceBedAt).
                                     :Sweep::CorniceBedRetreat(h,stage,bank,slope,curvature,2.4f*fold,Sweep::CorniceBedLens(fold,joint)));
        return std::cin.eof() ? 0 : 2;
    }
    if (argc == 2 && std::strcmp(argv[1],"--mesh-sweeps") == 0) return MeshQueries(false);
    if (argc == 2 && std::strcmp(argv[1],"--mesh-column") == 0) return MeshQueries(true);
    CheckFoldGrid();
    std::puts("Fold grid: body charts, moving windows, parent samples and shared seam nodes pass.");
    using namespace Sweep;
    const float3 a(5,-10,-10),b(5,10,-10),c(5,0,10);
    for (float radius:{.25f,2.5f,6.7f}) {
        const float distance=radius+3;
        auto h=FlightTriangle(a+float3(distance-5,0,0),b+float3(distance-5,0,0),c+float3(distance-5,0,0),{12,0,0},radius);
        Near(h.fraction,.25,1e-6,"face contact stops at the body's surface");
        Near(h.normal.x,-1,1e-6,"wall normal opposes travel");
    }
    auto wall=FlightTriangle(a,b,c,{10,0,0},.25);
    Near(wall.fraction,.475,1e-6,"a sweep catches a wall with both endpoints outside its contact band");
    auto back=FlightTriangle(a,b,c,{-10,0,0},.25);
    Require(back.fraction>1,"moving away does not collide");
    auto graze=FlightTriangle({.25f,-10,-10},{.25f,10,-10},{.25f,0,10},{0,5,0},.25);
    Require(graze.fraction>1,"tangent motion on a plane remains free");
    auto retreat=FlightTriangle({.24f,-10,-10},{.24f,10,-10},{.24f,0,10},{-1,0,0},.25);
    Require(retreat.fraction>1,"a shallow initial overlap can retreat");
    auto edge=FlightTriangle({5,.5f,-5},{5,.5f,5},{10,.5f,0},{10,0,0},1);
    Near(edge.fraction,(5-std::sqrt(.75))/10,2e-6,"edge capsule contact");
    auto vertex=FlightTriangle({5,.6f,.8f},{7,2,3},{7,3,2},{10,0,0},1.25);
    Near(vertex.fraction,(5-.75)/10,2e-6,"vertex sphere contact");
    auto narrow=FlightTriangle({5000,-.1f,-50},{5000,.1f,-50},{5000,0,50},{10000,0,0},.25);
    Near(narrow.fraction,(5000-.25)/10000,1e-6,"long sweep retains a narrow encountered triangle");
    auto degenerate=FlightTriangle({5,0,0},{5,0,0},{5,0,0},{10,0,0},.25);
    Near(degenerate.fraction,.475,1e-6,"a collapsed triangle still has vertex contact");

    using FlightContact::Vec;
    const double outer=FlightContact::PlanetRadius+FlightContact::MaximumHeight;
    Require(FlightContact::Clip({outer+100,0,0},{-outer-100,0,0},.25).active,"clear endpoints do not prove the chord clear");
    Require(!FlightContact::Clip({outer+100,0,0},{outer+100,1000,0},6.7).active,"a high tangent segment misses the whole terrain envelope");
    Require(FlightContact::Clip({outer+1,0,0},{outer+1,1000,0},2.5).active,"the envelope includes body radius");
    const auto through=FlightContact::Clip({outer+100,0,0},{-outer-100,0,0},.25);
    Require(through.active && through.first>0 && through.last<.5,"a planet-spanning chord is probed only on its near side");
    Near(FlightContact::Length(through.begin),outer+.25,1e-8,"clipped chord enters the terrain envelope");
    Near(FlightContact::Length(through.end),FlightContact::PlanetRadius+.25,1e-8,"sea contact terminates a planet-spanning chord");
    Near(through.sea,through.last,1e-15,"analytic sea contact retains the full movement fraction");
    Near(through.Fraction(.5),.5*(through.first+through.last),1e-15,"local terrain contact maps back to the original chord");
    const auto voidPath=FlightContact::Clip({outer+100,0,0},{outer+100,1000,0},8.9);
    Require(!voidPath.active,"a wholly exterior path needs no terrain probe");
    const auto grazeSea=FlightContact::Clip({FlightContact::PlanetRadius+.25,-10000,0},
        {FlightContact::PlanetRadius+.25,10000,0},.25);
    Require(grazeSea.active && grazeSea.sea>1,"analytic sea tangency does not create an obstacle");
    const auto beneath=FlightContact::Clip({FlightContact::PlanetRadius-1,0,0},
        {FlightContact::PlanetRadius+5,0,0},.25);
    Require(beneath.active && beneath.last==1 && beneath.sea>1,"an initial sea overlap can retreat outward");
    const auto deeper=FlightContact::Clip({FlightContact::PlanetRadius-1,0,0},
        {FlightContact::PlanetRadius-5,0,0},.25);
    Require(deeper.active && deeper.last==0 && deeper.sea==0,"an initial sea overlap blocks inward movement");
    const auto underTangent=FlightContact::Clip({FlightContact::PlanetRadius-1,0,0},
        {FlightContact::PlanetRadius-1,100,0},.25);
    Require(underTangent.active && underTangent.sea>1,"an initial sea overlap permits tangential escape");
    unsigned maxVertices=0;
    for (double radius:{.25,2.5,6.7,7.3,12.}) for (double distance:{0.,.01,1.,100.,4096.,10000.,1000000.}) {
        const Vec begin={FlightContact::PlanetRadius+100,0,0},end=begin+Vec{0,distance,-10};
        const auto span=FlightContact::Clip(begin,end,radius);
        const auto p=FlightContact::Corridor(span,radius,0,false);
        Require(p.count[0]<=FlightContact::MaxColumns && p.count[1]<=FlightContact::MaxRows,"probe dimensions stay bounded");
        Require(p.Groups()<=FlightContact::MaxGroups,"contact reduction stays bounded");
        Require(-p.grid[0]>radius && -p.grid[1]>radius,"corridor covers the starting sphere");
        const Vec up=FlightContact::Unit(span.begin),along={p.along[0],p.along[1],p.along[2]};
        const double projected=FlightContact::PlanetRadius*FlightContact::Dot(span.end,along)/FlightContact::Dot(span.end,up);
        Require(p.grid[1]+p.count[1]*p.grid[3]>=projected+radius,"the full clipped corridor remains covered at long range");
        Require(p.shape[3]<=FlightContact::RowsPerGroup/2,"the first group contains the initial recovery footprint");
        maxVertices=std::max(maxVertices,p.count[0]*(p.count[1]+1));
    }
    // Oblique chords, including both clear endpoints and a grazing shell. No point before a possible first contact
    // may escape the tangent chart or its projected transverse/longitudinal bounds.
    unsigned shellCases=0;
    for (double radius:{.25,8.850581}) for (double altitude:{-100.,0.,1.,100.,5000.,9999.,10001.,10000000.})
        for (double spanLength:{100.,10000.,1000000.,40000000.}) {
        const Vec begin={FlightContact::PlanetRadius+altitude,-spanLength*.5,0};
        const Vec end={FlightContact::PlanetRadius+altitude,spanLength*.5,0};
        const auto span=FlightContact::Clip(begin,end,radius);
        if (!span.active) continue;
        const auto p=FlightContact::Corridor(span,radius,0,false);
        const Vec up={p.up[0],p.up[1],p.up[2]},along={p.along[0],p.along[1],p.along[2]},across={p.across[0],p.across[1],p.across[2]};
        Require(FlightContact::Dot(span.end,up)>FlightContact::PlanetRadius*.99,"clipped trajectory stays in its tangent hemisphere");
        Require(p.count[0]<=FlightContact::MaxColumns && p.count[1]<=FlightContact::MaxRows,"oblique corridor dimensions stay bounded");
        for (unsigned i=0;i<=16;++i) {
            const Vec centre=span.begin+(span.end-span.begin)*(i/16.);
            for (double x:{-radius,radius}) for (double y:{-radius,radius}) for (double z:{-radius,radius}) {
                const Vec corner=centre+across*x+along*y+up*z;
                const double factor=FlightContact::PlanetRadius/FlightContact::Dot(corner,up);
                const double px=FlightContact::Dot(corner,across)*factor,py=FlightContact::Dot(corner,along)*factor;
                Require(px>=p.grid[0] && px<=p.grid[0]+(p.count[0]-1)*p.grid[2],"projected capsule width is covered");
                Require(py>=p.grid[1] && py<=p.grid[1]+p.count[1]*p.grid[3],"projected capsule length is covered");
            }
        }
        ++shellCases;
    }
    std::printf("Flight contact: faces, edges, vertices, tangency, retreat, narrow crossing and global chord clipping pass (%u shell cases). Max vertices: %u.\n",shellCases,maxVertices);
    for (double radius:{.25,2.5,6.7,8.85,12.}) for (double distance:{0.,4.,200.,10000.,1000000.}) {
        const Vec begin={FlightContact::PlanetRadius+100,0,0},end=begin+Vec{0,distance,0};
        auto span=FlightContact::Clip(begin,end,radius);
        const auto p=FlightContact::PreparedCorridor(span,radius,radius,true);
        Require(p.Groups()<=FlightContact::MaxGroups && p.grid[2]<=.1250001 && p.grid[3]<=.1250001,"folded probe preserves pitch and group budget");
        const unsigned entries=p.count[0]*(p.count[1]+1)+4;
        Require(entries<=FlightContact::MaxSourceEntries && p.SourceGroups()<=65535,"one shared source buffer and one dispatch cover all vertices and metadata");
        Require(-p.grid[0]>=radius+TERRAIN_FOLD_REACH && -p.grid[1]>=radius+TERRAIN_FOLD_REACH,"source halo contains the body and the full lateral retreat");
        Require(double(p.count[0]-1)*p.grid[2]+p.grid[0]>=radius+TERRAIN_FOLD_REACH,"other transverse edge includes inward sources");
        if (distance>=10000.) Require(span.certified<1 && span.last==span.certified,"long travel stops at the verified prefix without a fake contact");
    }
    // Half-open winding on a shared diagonal produces exactly one crossing.
    const float3 up(0,0,1),aa(-1,-1,0),bb(1,-1,0),cc(1,1,0),dd(-1,1,0);
    const auto left=FlightColumnTriangle(aa,bb,cc,up,-2,2,.25f),right=FlightColumnTriangle(aa,cc,dd,up,-2,2,.25f);
    Near(left.orientation+right.orientation,1.,0.,"a ray on a shared diagonal has one oriented crossing");
    auto band=FlightAirMerge(FlightAirBand(left,-1),FlightAirBand(right,-1));
    Require(band.winding==1 && !FlightAirAccessible(band),"a centre deep inside constant radial terrain remains solid");
    std::puts("Folded flight: bounded tiled source footprints, continuous travel prefix and half-open winding pass.");
}
