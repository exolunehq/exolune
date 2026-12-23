"""Walk all furnished houses in a unified native city bank on the CPU using MSVC.

Generalizes tools/tests/check_furnished_walk.py by compiling the exact production
City.cpp + D3DAppCity.cpp walking and barrier resolution code into a single data-driven
CPU probe, verifying byte-for-byte collision triangles, barriers, and bidirectional
walking across 3 representative city placements per furnished house.

python tools/city/check_batch_walk.py BANK [--spec patio_house=path/walk_spec.json ...] [--out walk-batch.json]
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import numpy as np


ROOT = Path(__file__).resolve().parents[2]

PRIMARY_FURNITURE = {
    "custom_curved_sofa",
    "custom_dining_table",
    "custom_dining_chair",
    "custom_platform_bed",
    "modern_arm_chair_01",
    "mid_century_lounge_chair",
    "coffee_table_round_01",
    "modern_coffee_table_01",
    "wooden_display_shelves_01",
}

TABLE_PROPS = {
    "custom_dining_table",
    "coffee_table_round_01",
    "modern_coffee_table_01",
    "custom_terrace_set",
    "outdoor_bistro_set",
    "side_table_01",
}


def compile_cpu_probe(folder: Path, source: str) -> Path:
    src_root = ROOT / "MyPlanetEngine"
    compiler = max(Path(os.environ["ProgramFiles"]).glob(
        "Microsoft Visual Studio/2022/*/VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe"
    ))
    vc = compiler.parents[3]
    kit = max(Path(os.environ["ProgramFiles(x86)"]).glob(
        "Windows Kits/10/Include/*/um/windows.h"
    )).parents[1]
    lib = kit.parents[1] / "Lib" / kit.name
    env = dict(
        os.environ,
        INCLUDE=os.pathsep.join(map(str, [vc / "include", kit / "ucrt", kit / "shared", kit / "um", kit / "winrt"])),
        LIB=os.pathsep.join(map(str, [vc / "lib/x64", lib / "ucrt/x64", lib / "um/x64"])),
    )
    (folder / "probe.cpp").write_text(source, encoding="utf-8")
    subprocess.run(
        [str(compiler), "/nologo", "/std:c++17", "/O2", "/EHsc", "/W3", "/utf-8", "/I", str(src_root), "probe.cpp"],
        env=env,
        cwd=folder,
        check=True,
    )
    return folder / "probe.exe"


def capture_authored_walls(city: str) -> str:
    """Compare the source wall records before fitting. Walk the final moving geometry."""
    marker = "    FitHomeJoinery(vertices,indices,materialData);"
    if marker not in city:
        raise ValueError("Missing city joinery pass")
    return city.replace("using namespace DirectX;", """
        using namespace DirectX;
        static std::vector<City::Tri> authoredHouseWalls;
    """, 1).replace(marker, """
        for (const auto& model:mModels)
            if (model.name=="shell_house") authoredHouseWalls=model.wallTris;
    """ + marker, 1)


def compile_probe(folder: Path) -> Path:
    src_root = ROOT / "MyPlanetEngine"
    city = capture_authored_walls((src_root / "City.cpp").read_text(encoding="utf-8-sig"))
    app = (src_root / "D3DAppCity.cpp").read_text(encoding="utf-8-sig")
    source = (
        PREFIX
        + city[city.index("using namespace DirectX;"):city.index("    if(rv&&ri){")]
        + city[city.index("    mPads.clear()"):city.index("    mCorridorInfo=")]
        + city[city.index("    mRoadCells.resize("):city.index("void City::Update(")]
        + city[city.index("double City::Grade("):city.index("void City::SaveStats(")]
        + app[app.index("namespace {"):app.index("void D3DApp::GradeMoonSurface(")]
        + FIXTURE
        + app[app.index("void D3DApp::ApplyCityWalking("):app.index("void D3DApp::ExportCityGround(")]
        + CHECK
    )
    return compile_cpu_probe(folder, source)


PREFIX = r"""
#define NOMINMAX
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl.h>
#include <string>
#include <vector>
#include <array>
#include <iostream>
#include <cstdio>
#include <fstream>
#include <cstring>
#include "FlightFrame.h"
#include "WalkController.h"
#define private public
#include "City.h"
#undef private
"""

FIXTURE = r"""
#include "CelestialManifest.h"
struct D3DApp {
    City mCity;
    City* active=&mCity;
    City* CityAt(const Vec3d&,Vec3d& centre){centre={};return active;}
    bool mWalkPatchValid=true;
    Vec3d mWalkPatchCentre,mWalkFoot,mWalkPatchX,mWalkPatchY,mCamPos{};
    Walker mWalker;
    WalkTerrain mWalkTerrain;
    enum class View{Walk,Free};
    View mView=View::Walk;
    void ApplyCityWalking();
    void ConstrainCityWalking(Vec3d& next);
};
"""

CHECK = r"""
struct BarrierSpec {
    std::string name;
    Vec3d from, to;
};

struct RouteSpec {
    std::string name;
    bool prepend_access = true;
    std::vector<UINT> closedDoors;
    std::vector<Vec3d> points;
};

struct InstanceSpec {
    int id;
    double sx, sy;
    int need_street;
};

int wmain(int argc, wchar_t** argv) {
    try {
    if (argc != 3 && argc != 4) return 2;
    D3DApp app;
    City lunar;
    auto* moon = argc == 4 ? &Celestial::Moons.at(std::stoul(argv[3])) : nullptr;
    if (moon) app.active=&lunar;
    City& city = *app.active;
    Reader terrain(argv[2]);
    terrain.magic("CITYGRD1");
    const int side = terrain.read<int>();
    const unsigned seed = terrain.read<UINT>();
    const double lat = terrain.read<double>(), lon = terrain.read<double>(), cell = terrain.read<double>();
    std::vector<float> grid(side * side);
    terrain.bytes(grid.data(), grid.size() * sizeof(float));
    auto natural = [&](double x, double y) {
        const double gx = x / cell + side / 2, gy = y / cell + side / 2;
        const int i = int(gx), j = int(gy);
        if (i < 0 || j < 0 || i >= side - 1 || j >= side - 1) throw std::runtime_error("Outside terrain");
        const auto* a = &grid[j * side + i];
        const double u = gx - i, v = gy - j;
        const double h=((1 - u) * a[0] + u * a[1]) * (1 - v) + ((1 - u) * a[side] + u * a[side + 1]) * v;
        // Airless::MoonSurface already includes the current bank's grading.
        return float(moon ? city.Grade(x,y,h) : h);
    };
    if (moon && moon->seed!=seed) throw std::runtime_error("Different moon seed");
    city.Initialize(nullptr, nullptr, nullptr, 0, argv[1], seed, DXGI_FORMAT_UNKNOWN, DXGI_FORMAT_UNKNOWN,
                    moon ? float(moon->radius) : City::PlanetRadiusM);
    if (city.Latitude() != lat || city.Longitude() != lon) throw std::runtime_error("Different terrain anchor");

    const auto all = city.mPlacements;
    const double radius = city.Radius();
    const Anchor k = AnchorOf(city);

    bool all_ok = true;
    std::string tag;
    while (std::cin >> tag) {
        // SITE checks an entire layout, including contacts generated from LOD0
        // at load time. MODEL keeps the source comparison for authored proxies.
        const bool site=tag=="SITE";
        if (!site && tag != "MODEL") throw std::runtime_error("Protocol error: expected MODEL or SITE");
        std::string model_name;
        std::cin >> model_name;

        std::vector<City::Placement> houses;
        for (const auto& p : all) {
            if (city.mModels[p.model].name == model_name) houses.push_back(p);
        }
        if (houses.empty()) throw std::runtime_error("Model absent from city placements: " + model_name);
        const auto& m = city.mModels[houses.at(0).model];
        if (site && (m.walkTris.empty() || m.wallTris.empty()))
            throw std::runtime_error("No native support or barriers for " + model_name);
        const auto& walls = model_name=="shell_house" ? authoredHouseWalls : m.wallTris;
        if (!site) for (auto* mesh : {&m.walkTris, &walls}) {
            unsigned n;
            std::cin >> n;
            std::vector<City::Tri> reference(n);
            for (auto& t : reference) for (auto* p : {&t.a, &t.b, &t.c}) std::cin >> p->x >> p->y >> p->z;
            if (!std::cin || n != mesh->size() || memcmp(reference.data(), mesh->data(), n * sizeof(City::Tri)))
                throw std::runtime_error("Collision differs from native bank for " + model_name);
        }
        printf("MODEL_BEGIN %s %zu %zu\n", model_name.c_str(), m.walkTris.size(), m.wallTris.size());

        std::string btag;
        int nb = 0;
        std::cin >> btag >> nb;
        if (btag != "BARRIERS") throw std::runtime_error("Expected BARRIERS");
        std::vector<BarrierSpec> barriers(nb);
        for (int i = 0; i < nb; ++i) {
            auto& b = barriers[i];
            std::cin >> b.name >> b.from.x >> b.from.y >> b.from.z >> b.to.x >> b.to.y >> b.to.z;
        }

        std::string dtag;
        int nd = 0;
        std::cin >> dtag >> nd;
        if (dtag != "DOORS") throw std::runtime_error("Expected DOORS");
        std::vector<BarrierSpec> door_checks(nd);
        for (int i = 0; i < nd; ++i) {
            auto& dc = door_checks[i];
            std::cin >> dc.name >> dc.from.x >> dc.from.y >> dc.from.z >> dc.to.x >> dc.to.y >> dc.to.z;
        }

        std::string rtag;
        int nr = 0;
        std::cin >> rtag >> nr;
        if (rtag != "ROUTES") throw std::runtime_error("Expected ROUTES");
        std::vector<RouteSpec> routes(nr);
        for (int i = 0; i < nr; ++i) {
            int npts = 0, prep = 1;
            std::cin >> routes[i].name >> npts >> prep;
            routes[i].prepend_access = (prep != 0);
            unsigned closed;
            std::cin >> closed;
            routes[i].closedDoors.resize(closed);
            for (auto& index : routes[i].closedDoors) std::cin >> index;
            routes[i].points.resize(npts);
            for (int j = 0; j < npts; ++j)
                std::cin >> routes[i].points[j].x >> routes[i].points[j].y >> routes[i].points[j].z;
        }

        std::string itag;
        int ni = 0;
        std::cin >> itag >> ni;
        if (itag != "INSTANCES") throw std::runtime_error("Expected INSTANCES");
        std::vector<InstanceSpec> instances(ni);
        for (int i = 0; i < ni; ++i) std::cin >> instances[i].id >> instances[i].sx >> instances[i].sy >> instances[i].need_street;

        bool model_ok = true;
        for (const auto& inst : instances) {
            const auto pos = houses.at(inst.id).instance.originYaw;
            const double base = pos.z, c = cos(pos.w), s = sin(pos.w);
            auto at = [&](Vec3d p) { return Vec3d{pos.x + p.x * c - p.y * s, pos.y + p.x * s + p.y * c, p.z + base}; };
            city.mPlacements.clear();
            for (const auto& p : all) {
                const auto& b = city.mModels[p.model];
                const auto& q = p.instance.originYaw;
                if (site || hypot(q.x - pos.x, q.y - pos.y) < 22 + 1.5 * std::max({fabs(b.lo.x), fabs(b.lo.y), fabs(b.hi.x), fabs(b.hi.y)}))
                    city.mPlacements.push_back(p);
            }
            Vec3d start = {inst.sx, inst.sy, 0}, a = at(start);
            if (inst.need_street) {
                bool has_street = city.StreetSurface(a.x, a.y, a.z);
                if (!has_street) {
                    printf("INSTANCE_FAIL %s %d missing_access_path\n", model_name.c_str(), inst.id);
                    model_ok = false;
                    continue;
                }
                start.z = a.z - base;
            }
            auto blocked = [&](Vec3d from, Vec3d to) {
                const auto f = at(from);
                auto t = at(to);
                return city.ResolveMovement(f.x, f.y, t.x, t.y, f.z) && Length(t - at(to)) > 0.25;
            };
            city.SetAllDoorsOpen(false, true);
            bool barriers_ok = true;
            for (const auto& b : barriers) {
                const bool hit = blocked(b.from, b.to);
                if (!hit) {
                    printf("BARRIER_FAIL %s %d %s\n", model_name.c_str(), inst.id, b.name.c_str());
                    barriers_ok = false;
                    model_ok = false;
                }
            }
            bool doors_ok = true;
            for (const auto& dc : door_checks) {
                city.SetAllDoorsOpen(false, true);
                const bool closed_hit = blocked(dc.from, dc.to);
                const auto f = at(dc.from), t = at(dc.to);
                const DirectX::XMFLOAT3 cam = {float(f.x), float(f.y), float(f.z + Walker::Eye)};
                const DirectX::XMFLOAT3 fwd = {float(t.x - f.x), float(t.y - f.y), 0.0f};
                const auto q = city.FindDoor(cam, fwd);
                bool toggled_open = false, open_clear = false;
                if (q.found) {
                    toggled_open = city.ToggleDoor(q.stateIndex, q.reverse);
                    for (int s = 0; s < 60; ++s) city.AdvanceDoors(1.0f / 60.0f);
                    open_clear = !blocked(dc.from, dc.to);
                }
                bool reclosed = false;
                if (open_clear) {
                    const DirectX::XMFLOAT3 other = {float(t.x), float(t.y), float(t.z + Walker::Eye)};
                    const auto back = city.FindDoor(other, {-fwd.x, -fwd.y, 0});
                    if (back.found && back.stateIndex == q.stateIndex) {
                        city.ToggleDoor(back.stateIndex, back.reverse);
                        for (int s = 0; s < 60; ++s) city.AdvanceDoors(1.0f / 60.0f);
                        reclosed = blocked(dc.to, dc.from);
                    }
                }
                if (!closed_hit || !q.found || !toggled_open || !open_clear || !reclosed) {
                    printf("DOOR_FAIL %s %d %s closed_hit=%d found=%d toggled=%d open_clear=%d reclosed=%d\n",
                           model_name.c_str(), inst.id, dc.name.c_str(),
                           int(closed_hit), int(q.found), int(toggled_open), int(open_clear), int(reclosed));
                    doors_ok = false;
                    model_ok = false;
                }
            }
            printf("INSTANCE %s %d %.3f %.3f %.3f barriers=%s doors=%s\n",
                   model_name.c_str(), inst.id, base, pos.w, start.z,
                   barriers_ok ? "pass" : "FAIL", doors_ok ? "pass" : "FAIL");
            // Park unused leaves in their specified pose. Swinging leaves have
            // physical thickness and an open one can close off a second passage.
            for (const auto& rt : routes) {
                city.SetAllDoorsOpen(true, true);
                for (auto index : rt.closedDoors) {
                    const auto& house = houses.at(inst.id);
                    if (index >= house.doorCount) throw std::runtime_error("Door absent from walk fixture");
                    city.SetDoorOpen(house.firstDoor + index, false, true);
                }
                for (bool up : {true, false}) {
                    std::vector<Vec3d> pts;
                    if (rt.prepend_access) pts.push_back(start);
                    pts.insert(pts.end(), rt.points.begin(), rt.points.end());
                    if (!up) std::reverse(pts.begin(), pts.end());
                    auto& w = app.mWalker;
                    w = {};
                    if (moon) { w.gravity=moon->gravity; w.waterFloor=-1e10; }
                    Vec3d p = at(pts[0]);
                    w.elevation = p.z;
                    double change = 0, err = 0;
                    int air = 0, hits = 0, target = 1, frames = 0;
                    while (target < int(pts.size())) {
                        const Vec3d goal = at(pts[target]), d = goal - p;
                        const double dist = hypot(d.x, d.y);
                        if (dist < 0.10) {
                            err = std::max(err, fabs(goal.z - p.z));
                            target++;
                            frames = 0;
                            continue;
                        }
                        if (++frames > 240) break;
                        app.mWalkPatchCentre = k.up * sqrt(radius * radius - p.x * p.x - p.y * p.y) + k.east * p.x + k.north * p.y;
                        const Vec3d vertical = Normalize(app.mWalkPatchCentre);
                        app.mWalkFoot = vertical * (radius + w.elevation);
                        app.mWalkPatchX = Normalize(Cross({0, 1, 0}, vertical));
                        app.mWalkPatchY = Cross(vertical, app.mWalkPatchX);
                        constexpr int n = WalkTerrain::Side;
                        for (int j = 0; j < n; ++j) for (int i = 0; i < n; ++i) {
                            const auto q = app.mWalkPatchCentre + app.mWalkPatchX * ((i - n / 2) * WalkTerrain::Cell)
                                         + app.mWalkPatchY * ((j - n / 2) * WalkTerrain::Cell);
                            app.mWalkTerrain.heights[j * n + i] = natural(Dot(q, k.east), Dot(q, k.north));
                        }
                        app.ApplyCityWalking();
                        w.x = w.y = 0;
                        const auto move = (k.east * d.x + k.north * d.y) * (1 / dist);
                        w.Advance(1. / 60, {Dot(move, app.mWalkPatchX), Dot(move, app.mWalkPatchY)}, app.mWalkTerrain);
                        Vec3d next = Normalize(app.mWalkPatchCentre + app.mWalkPatchX * w.x + app.mWalkPatchY * w.y);
                        const Vec3d wanted = next;
                        app.ConstrainCityWalking(next);
                        hits += Length(next - wanted) * radius > 1e-6;
                        change = std::max(change, fabs(w.elevation - p.z));
                        air += !w.grounded;
                        p = {Dot(next, k.east) * radius, Dot(next, k.north) * radius, w.elevation};
                    }
                    const double stepLimit=site ? Walker::MaxStep : 0.195;
                    const bool pass = (target == int(pts.size()) && change <= stepLimit && err <= 0.22 && air == 0 && hits == 0);
                    if (!pass) model_ok = false;
                    printf("ROUTE %s %d %s %s %d %zu %.3f %.3f %.3f %d %d %s\n",
                           model_name.c_str(), inst.id, rt.name.c_str(), up ? "up" : "down",
                           target, pts.size(), p.z - base, change, err, air, hits, pass ? "pass" : "FAIL");
                }
            }
        }
        printf("MODEL_END %s %s\n", model_name.c_str(), model_ok ? "pass" : "FAIL");
        if (!model_ok) all_ok = false;
    }
    return all_ok ? 0 : 1;
    } catch (const std::exception& e) {
        fprintf(stderr, "PROBE_EXCEPTION: %s\n", e.what());
        return 3;
    }
}
"""


def shell_house_default_spec() -> dict:
    """Exact V10 shell_house routes and barriers matching tools/tests/check_furnished_walk.py."""
    base_pts = [
        [1.45, -7.2, 0.15], [1.0, -7.0, 0.15], [1.0, -6.64, 0.182],
        [1.0, -6.0, 0.322], [1.0, -5.3, 0.462], [0.9, -4.55, 0.602],
        [0.1, -3.3, 0.60], [-1.6, -2.36, 0.60], [-2.55, -1.7, 0.60],
        [-2.55, -0.58, 0.60], [-2.28, -0.35, 0.60], [-1.85, -0.303, 0.60],
        [-1.45, -0.17, 0.60], [-0.84, 0.045, 0.60], [-0.54, 0.122, 0.60],
        [-0.25, 0.214, 0.60], [0.08, 0.38, 0.60], [0.23, 0.52, 0.60],
        [0.36, 0.86, 0.60], [0.43, 1.05, 0.60], [0.41, 1.52, 0.60],
    ]
    tail = [
        [0.95, 1.03, 3.935], [0.95, -0.22, 3.935], [1.18, -1.30, 3.935],
        [1.55, -1.85, 3.935], [2.65, -2.05, 3.935],
    ]
    routes = []
    for r in (0.62, 0.68, 0.73):
        pts = list(base_pts)
        for angle in range(232, -94, -5):
            t = math.radians(angle)
            u = max(0.0, min(1.0, (202.0 - angle) / 270.0))
            pts.append([0.95 + r * math.cos(t), 2.40 + r * math.sin(t), 0.60 + 3.335 * u])
        pts.extend(tail)
        routes.append(dict(name=f"v10_r{int(round(r * 100)):02d}", prepend_access=True, points=pts))
    return dict(
        instances=[0, 10, -1],
        barriers=[
            dict(name="closed_glazing", **{"from": [-5.2, -2.4, 0.60], "to": [-5.2, -0.8, 0.60]}),
            dict(name="kitchen_island", **{"from": [-1.55, 3.0, 0.60], "to": [-1.55, 4.0, 0.60]}),
            dict(name="landing_guard", **{"from": [0.95, 4.35, 3.935], "to": [0.95, 2.4, 3.935]}),
        ],
        routes=routes,
    )


def pick_instances(layout: dict, model_id: str, requested: list[int] | None = None, need_street: bool = True) -> list[tuple[int, float, float]]:
    houses = [p for p in layout["instances"] if p["id"] == model_id]
    if not houses:
        raise ValueError(f"{model_id} has zero placements in layout.json")

    if not need_street:
        raw_idx = requested if requested else [0, len(houses) // 2, len(houses) - 1]
        seen = []
        for i in raw_idx:
            idx = i if i >= 0 else len(houses) + i
            idx = max(0, min(len(houses) - 1, idx))
            if idx not in seen:
                seen.append(idx)
        return [(idx, 0.0, 0.0) for idx in seen]

    def access_start(h):
        entrance = h.get("landside", h["entrance"])
        index, line = min(enumerate(layout["access_lines"]), key=lambda it: math.dist(it[1][0], entrance))
        p, q = line[:2]
        seg_len = max(math.dist(p, q), 1e-6)
        # A modeled stair or porch may extend beyond the old two-metre start.
        # Probe the public pavement outside the first tread, then walk the entire approach.
        apron = 0.0
        if "access_docks" in layout:
            dock = layout["access_docks"][index]
            mouth = dock["mouth"]
            tip = mouth[len(mouth) // 2]
            apron = max(0.0, sum((t - a) * n for t, a, n in zip(tip, p, dock["normal"])))
            if apron >= seg_len:
                raise ValueError(f"{model_id} has no pavement outside the first tread")
        step = apron + min(2.0, (seg_len - apron) * 0.5)
        x, y = [a + (b - a) * step / seg_len - d for a, b, d in zip(p, q, h["position"])]
        ex, ey = p[0] - h["position"][0], p[1] - h["position"][1]
        c, s = math.cos(h["yaw"]), math.sin(h["yaw"])
        lx, ly = x * c + y * s, -x * s + y * c
        ley = -ex * s + ey * c
        return lx, ly, ley

    if requested:
        raw_idx = requested
    else:
        # Prefer placements whose access path approaches from the front (-Y) rather than cutting
        # backward through the building footprint on a cliff-top lot.
        valid = [i for i, h in enumerate(houses) if access_start(h)[1] <= access_start(h)[2] + 0.15]
        pool = valid if valid else list(range(len(houses)))
        raw_idx = [pool[0], pool[len(pool) // 2], pool[-1]]

    seen = []
    for i in raw_idx:
        idx = i if i >= 0 else len(houses) + i
        idx = max(0, min(len(houses) - 1, idx))
        if idx not in seen:
            seen.append(idx)
    out = []
    for idx in seen:
        lx, ly, _ = access_start(houses[idx])
        out.append((idx, lx, ly))
    return out


def format_stdin(bank: Path, layout: dict, overrides: dict, specs: dict[str, dict]) -> tuple[str, dict]:
    lines = []
    col_hashes = {}
    for mid, spec in specs.items():
        master = Path(overrides[mid])
        smeta = json.loads((master.parent / "source.json").read_text(encoding="utf8"))
        col_path = Path(smeta["collision"])
        raw = col_path.read_bytes()
        col_sha = hashlib.sha256(raw).hexdigest()
        if smeta.get("collision_sha256") and col_sha != smeta["collision_sha256"]:
            raise ValueError(f"{mid}: collision hash mismatch at {col_path}")
        col_hashes[mid] = col_sha
        col = json.loads(raw.decode("utf8"))

        lines.append(f"MODEL {mid}")
        for key in ("walk_triangles", "wall_triangles"):
            tris = col.get(key, [])
            lines.append(str(len(tris)))
            for tri in tris:
                lines.append(" ".join(str(c) for pt in tri for c in pt))

        barriers = spec.get("barriers", [])
        lines.append(f"BARRIERS {len(barriers)}")
        for i, b in enumerate(barriers):
            bname = (b.get("name") or f"barrier_{i}").replace(" ", "_")
            f_pt, t_pt = b["from"], b["to"]
            lines.append(f"{bname} {f_pt[0]} {f_pt[1]} {f_pt[2]} {t_pt[0]} {t_pt[1]} {t_pt[2]}")

        door_checks = spec.get("door_checks", [])
        lines.append(f"DOORS {len(door_checks)}")
        for i, dc in enumerate(door_checks):
            dname = (dc.get("name") or f"door_{i}").replace(" ", "_")
            f_pt, t_pt = dc["from"], dc["to"]
            lines.append(f"{dname} {f_pt[0]} {f_pt[1]} {f_pt[2]} {t_pt[0]} {t_pt[1]} {t_pt[2]}")

        routes = spec.get("routes", [])
        if not routes:
            raise ValueError(f"{mid}: walk spec has no routes")
        lines.append(f"ROUTES {len(routes)}")
        for i, rt in enumerate(routes):
            rname = (rt.get("name") or f"route_{i}").replace(" ", "_")
            pts = rt["points"]
            prep = 1 if rt.get("prepend_access", True) else 0
            closed = rt.get("closed_doors", [])
            lines.append(" ".join(map(str, [rname, len(pts), prep, len(closed), *closed])))
            for pt in pts:
                lines.append(f"{pt[0]} {pt[1]} {pt[2]}")

        need_street = any(rt.get("prepend_access", True) for rt in routes)
        insts = pick_instances(layout, mid, spec.get("instances"), need_street=need_street)
        lines.append(f"INSTANCES {len(insts)}")
        for idx, sx, sy in insts:
            lines.append(f"{idx} {sx:.6f} {sy:.6f} {1 if need_street else 0}")
    return "\n".join(lines) + "\n", col_hashes


def parse_output(stdout: str, col_hashes: dict[str, str]) -> dict:
    models = {}
    for line in stdout.splitlines():
        parts = line.strip().split()
        if not parts:
            continue
        kind = parts[0]
        if kind == "MODEL_BEGIN":
            mid, walk_n, wall_n = parts[1], int(parts[2]), int(parts[3])
            models[mid] = dict(
                id=mid,
                collision_sha256=col_hashes.get(mid),
                walk_triangles=walk_n,
                wall_triangles=wall_n,
                instances=[],
                barrier_failures=[],
                door_failures=[],
                routes=[],
                routes_passed=0,
                routes_total=0,
                passed=False,
            )
        elif kind == "INSTANCE":
            mid = parts[1]
            models[mid]["instances"].append(dict(
                index=int(parts[2]), base_z=float(parts[3]), yaw=float(parts[4]),
                access_z=float(parts[5]), barriers=parts[6].split("=")[-1],
                doors=parts[7].split("=")[-1] if len(parts) > 7 else "pass",
            ))
        elif kind == "INSTANCE_FAIL":
            mid = parts[1]
            models[mid]["instances"].append(dict(index=int(parts[2]), error=parts[3]))
        elif kind == "BARRIER_FAIL":
            mid = parts[1]
            models[mid]["barrier_failures"].append(dict(index=int(parts[2]), barrier=parts[3]))
        elif kind == "DOOR_FAIL":
            mid = parts[1]
            models[mid]["door_failures"].append(dict(index=int(parts[2]), door=parts[3], detail=" ".join(parts[4:])))
        elif kind == "ROUTE":
            mid = parts[1]
            passed = parts[12] == "pass"
            rec = dict(
                instance=int(parts[2]), route=parts[3], direction=parts[4],
                reached=int(parts[5]), total_points=int(parts[6]),
                end_z=float(parts[7]), max_step_m=float(parts[8]),
                max_z_err_m=float(parts[9]), air_frames=int(parts[10]),
                wall_hits=int(parts[11]), passed=passed,
            )
            models[mid]["routes"].append(rec)
            models[mid]["routes_total"] += 1
            if passed:
                models[mid]["routes_passed"] += 1
        elif kind == "MODEL_END":
            mid = parts[1]
            models[mid]["passed"] = (parts[2] == "pass")
    return dict(
        passed=bool(models) and all(m["passed"] for m in models.values()),
        models=list(models.values()),
    )


def _vertical_ray_hits(tris: np.ndarray, rx: float, ry: float) -> list[tuple[float, float]]:
    """Intersect a vertical line at (rx, ry) with (T, 3, 3) triangles -> sorted [(z, nz), ...]."""
    if not len(tris):
        return []
    xmin = tris[:, :, 0].min(axis=1)
    xmax = tris[:, :, 0].max(axis=1)
    ymin = tris[:, :, 1].min(axis=1)
    ymax = tris[:, :, 1].max(axis=1)
    cand = tris[(xmin <= rx) & (rx <= xmax) & (ymin <= ry) & (ry <= ymax)]
    hits = []
    for t in cand:
        ax, ay, az = t[0]
        bx, by, bz = t[1]
        cx, cy, cz = t[2]
        v0x, v0y = bx - ax, by - ay
        v1x, v1y = cx - ax, cy - ay
        det = v0x * v1y - v1x * v0y
        if abs(det) < 1e-8:
            continue
        dx, dy = rx - ax, ry - ay
        u = (dx * v1y - v1x * dy) / det
        v = (v0x * dy - dx * v0y) / det
        w = 1.0 - u - v
        if u >= -1e-5 and v >= -1e-5 and w >= -1e-5:
            z = w * az + u * bz + v * cz
            n = np.cross(t[1] - t[0], t[2] - t[0])
            nl = float(np.linalg.norm(n))
            nz = float(n[2] / nl) if nl > 1e-12 else 0.0
            hits.append((float(z), nz))
    return sorted(hits, key=lambda h: h[0])


def _point_in_prop_xy(px: float, py: float, placement: dict, bounds_z_up: list[list[float]], margin: float = 0.08) -> bool:
    """Return True if (px, py) falls inside the rotated 2D XY bounding box of a prop placement."""
    tx, ty = placement["pos"][:2]
    sc = float(placement.get("scale", 1.0))
    rad = math.radians(-float(placement.get("yaw_deg", 0.0)))
    c, s = math.cos(rad), math.sin(rad)
    dx, dy = px - tx, py - ty
    lx = dx * c - dy * s
    ly = dx * s + dy * c
    lo, hi = bounds_z_up
    return (lo[0] * sc - margin <= lx <= hi[0] * sc + margin) and (lo[1] * sc - margin <= ly <= hi[1] * sc + margin)


def audit_human_scale(
    bank: Path,
    overrides: dict[str, str],
    model_ids: list[str],
    walk_summary: dict | None = None,
    max_step_rescaled: float = 0.175,
    min_furniture_scale: float = 0.94,
    min_lamp_table_m: float = 2.05,
    min_lamp_circ_m: float = 2.20,
    min_cavity_margin_m: float = 0.02,
) -> dict:
    """Cross-building 1:1 human-scale audit (chandeliers, cavity containment, primary furniture, max_step)."""
    bank = Path(bank).resolve()
    lib = json.loads((bank / "library.json").read_text(encoding="utf8"))
    lib_by_id = {m["id"]: m for m in lib["models"]}
    lib_path = bank / "library.bin"
    with lib_path.open("rb") as f:
        tag, version, _, _, nv, ni = struct.unpack("<8s5I", f.read(28))
        if tag != b"CITYLIB1" or version != 5:
            raise ValueError("Incompatible library.bin for human-scale audit")
    offset = lib_path.stat().st_size - ni * 4 - nv * 48
    vertices = np.memmap(lib_path, dtype="<f4", mode="r", offset=offset, shape=(nv, 12))
    indices = np.memmap(lib_path, dtype="<u4", mode="r", offset=offset + nv * 48, shape=(ni,))

    walk_by_id = {m["id"]: m for m in (walk_summary or {}).get("models", [])}
    prop_bounds_cache: dict[str, list[list[float]]] = {}

    def get_prop_bounds(pbank: Path, prop_name: str) -> list[list[float]] | None:
        key = f"{pbank}|{prop_name}"
        if key not in prop_bounds_cache:
            sp = pbank / prop_name / "source.json"
            if sp.is_file():
                prop_bounds_cache[key] = json.loads(sp.read_text(encoding="utf8")).get("bounds_z_up")
            else:
                prop_bounds_cache[key] = None
        return prop_bounds_cache[key]

    results = []
    all_passed = True

    for mid in model_ids:
        if mid not in overrides or mid not in lib_by_id:
            continue
        master = Path(overrides[mid])
        smeta = json.loads((master.parent / "source.json").read_text(encoding="utf8"))
        if smeta.get("aaa_exterior") or not smeta.get("props") or not smeta.get("collision"):
            continue
        props_doc = json.loads(Path(smeta["props"]).read_text(encoding="utf8"))
        col_doc = json.loads(Path(smeta["collision"]).read_text(encoding="utf8"))
        pbank = Path(props_doc["prop_bank"])
        wtris = np.asarray(col_doc.get("walk_triangles", []), dtype="f8")

        lod0 = lib_by_id[mid]["levels"][0]
        tri_idx = indices[lod0["first_index"]:lod0["first_index"] + lod0["indices"]].reshape(-1, 3)
        mtris = vertices[tri_idx, :3].astype("f8")

        # 1. Primary furniture scale check (>= 0.94)
        prim_scales = []
        prim_failures = []
        for idx, pl in enumerate(props_doc.get("placements", [])):
            pname = pl["prop"]
            sc = float(pl.get("scale", 1.0))
            if pname in PRIMARY_FURNITURE:
                prim_scales.append(sc)
                if sc < min_furniture_scale - 1e-6:
                    prim_failures.append(dict(index=idx, prop=pname, scale=round(sc, 4), pos=pl["pos"]))

        # 2. Chandelier clearance & upper-cavity/roof containment check
        lamp_bounds = get_prop_bounds(pbank, "modern_ceiling_lamp_01") or [[-0.22, -0.22, -0.9515515], [0.22, 0.22, 0.0]]
        lamp_lo_z = float(lamp_bounds[0][2])
        lamp_hi_z = float(lamp_bounds[1][2])
        table_placements = [pl for pl in props_doc.get("placements", []) if pl["prop"] in TABLE_PROPS]

        lamp_reports = []
        lamp_failures = []
        for li, pl in enumerate(p for p in props_doc.get("placements", []) if p["prop"] == "modern_ceiling_lamp_01"):
            x, y, z_top = [float(v) for v in pl["pos"]]
            sc = float(pl.get("scale", 1.0))
            z_bot = z_top + lamp_lo_z * sc
            z_cap = z_top + lamp_hi_z * sc

            # Floor below pendant (walk_triangles first, then radial fallback, then LOD0 upward hits)
            whits = [z for z, _ in _vertical_ray_hits(wtris, x, y) if z < z_cap - 1.0]
            if not whits:
                for r_off in (0.55, 1.05):
                    for ox, oy in ((r_off, 0.0), (-r_off, 0.0), (0.0, r_off), (0.0, -r_off)):
                        whits.extend(z for z, _ in _vertical_ray_hits(wtris, x + ox, y + oy) if z < z_cap - 1.0)
                    if whits:
                        break
            mhits = _vertical_ray_hits(mtris, x, y)
            if whits:
                floor_z = max(whits)
            else:
                floor_z = max((z for z, nz in mhits if nz > 0.5 and z < z_cap - 1.0), default=0.0)

            clearance_m = z_bot - floor_z

            # Detect whether pendant is strictly over a table prop or solid architectural counter on this storey
            over_table = False
            for tp in table_placements:
                if abs(float(tp["pos"][2]) - floor_z) > 0.30:
                    continue
                tb = get_prop_bounds(pbank, tp["prop"])
                if tb and _point_in_prop_xy(x, y, tp, tb):
                    over_table = True
                    break
            if not over_table:
                # Built-in architectural counter / island (e.g. kitchen island in shell_duplex)
                if any(floor_z + 0.55 <= z <= floor_z + 1.15 and nz > 0.5 for z, nz in mhits):
                    over_table = True

            req_clear = min_lamp_table_m if over_table else min_lamp_circ_m

            # Ceiling soffit & cavity upper limit across center + 4 rose-rim offsets (r=0.08 m)
            above_head = [z for z, _ in mhits if z > floor_z + 1.80]
            ceil_z = min(above_head) if above_head else None

            roof_samples = []
            upper_floor_samples = []
            for ox, oy in ((0.0, 0.0), (0.08, 0.0), (-0.08, 0.0), (0.0, 0.08), (0.0, -0.08)):
                px, py = x + ox, y + oy
                phits = _vertical_ray_hits(mtris, px, py)
                ref_c = ceil_z if ceil_z is not None else (z_cap - 0.10)
                up_skins = sorted([z for z, nz in phits if z > ref_c + 0.05 and nz > 0.2], reverse=True)
                if up_skins:
                    # Exclude solar PV laminate sitting < 90 mm above outer ceramic roof skin
                    roof_z = up_skins[1] if len(up_skins) >= 2 and (up_skins[0] - up_skins[1]) < 0.09 else up_skins[0]
                    roof_samples.append(roof_z)
                wf_above = [z for z, _ in _vertical_ray_hits(wtris, px, py) if z > ref_c + 0.05]
                if wf_above:
                    upper_floor_samples.append(min(wf_above))

            roof_limit_z = min(roof_samples) if roof_samples else None
            upper_floor_z = min(upper_floor_samples) if upper_floor_samples else None
            limits = [v for v in (roof_limit_z, upper_floor_z) if v is not None]
            cavity_upper_z = min(limits) if limits else None
            top_margin_m = (cavity_upper_z - z_cap) if cavity_upper_z is not None else None
            attached_ok = (ceil_z is None) or (z_cap >= ceil_z - 0.05)

            clear_ok = clearance_m >= req_clear - 1e-4
            cavity_ok = (top_margin_m is not None) and (top_margin_m >= min_cavity_margin_m - 1e-4) and attached_ok
            lp_ok = clear_ok and cavity_ok
            rec = dict(
                index=li,
                pos=[round(x, 3), round(y, 3), round(z_top, 3)],
                scale=round(sc, 3),
                floor_z=round(floor_z, 3),
                bottom_z=round(z_bot, 3),
                clearance_m=round(clearance_m, 3),
                over_table=over_table,
                required_clearance_m=req_clear,
                ceil_z=round(ceil_z, 3) if ceil_z is not None else None,
                roof_limit_z=round(roof_limit_z, 3) if roof_limit_z is not None else None,
                upper_floor_z=round(upper_floor_z, 3) if upper_floor_z is not None else None,
                top_margin_m=round(top_margin_m, 3) if top_margin_m is not None else None,
                attached_ok=attached_ok,
                passed=lp_ok,
            )
            lamp_reports.append(rec)
            if not lp_ok:
                lamp_failures.append(rec)

        # 3. Walk max_step check (<= 0.175 m) if walk_summary provided
        max_step_observed = None
        step_ok = True
        wm = walk_by_id.get(mid)
        if wm and wm.get("routes"):
            max_step_observed = max(r["max_step_m"] for r in wm["routes"])
            step_ok = max_step_observed <= max_step_rescaled + 1e-6

        lo, hi = lib_by_id[mid]["bounds_z_up"]
        model_ok = (not prim_failures) and (not lamp_failures) and step_ok
        if not model_ok:
            all_passed = False

        results.append(dict(
            id=mid,
            width_m=round(hi[0] - lo[0], 3),
            depth_m=round(hi[1] - lo[1], 3),
            height_m=round(hi[2], 3),
            primary_furniture_count=len(prim_scales),
            primary_furniture_min_scale=round(min(prim_scales), 4) if prim_scales else None,
            primary_furniture_failures=prim_failures,
            chandelier_count=len(lamp_reports),
            chandelier_min_clearance_m=round(min(r["clearance_m"] for r in lamp_reports), 3) if lamp_reports else None,
            chandelier_min_top_margin_m=round(min(r["top_margin_m"] for r in lamp_reports if r["top_margin_m"] is not None), 3) if any(r["top_margin_m"] is not None for r in lamp_reports) else None,
            chandeliers=lamp_reports,
            chandelier_failures=lamp_failures,
            walk_max_step_m=round(max_step_observed, 4) if max_step_observed is not None else None,
            walk_max_step_limit_m=max_step_rescaled,
            walk_step_ok=step_ok,
            passed=model_ok,
        ))

    return dict(
        passed=all_passed,
        thresholds=dict(
            min_furniture_scale=min_furniture_scale,
            min_lamp_table_m=min_lamp_table_m,
            min_lamp_circ_m=min_lamp_circ_m,
            min_cavity_margin_m=min_cavity_margin_m,
            max_step_rescaled_m=max_step_rescaled,
        ),
        models=results,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--overrides", type=Path, help="Defaults to BANK/overrides.json")
    parser.add_argument("--spec", action="append", default=[], help="Per-model walk spec JSON: model_id=path/to/walk_spec.json")
    parser.add_argument("--manifest", type=Path, help="Combined JSON mapping model_id -> walk spec")
    parser.add_argument("--models", default="", help="Optional comma-separated subset of models to probe")
    parser.add_argument("--check-scale", action="store_true", help="Run cross-building 1:1 human-scale audit (chandeliers, primary furniture >= 0.94, max_step <= 0.175 m)")
    parser.add_argument("--scale-models", default="patio_house,shell_duplex,shell_tall", help="Comma-separated rescaled models for --check-scale")
    parser.add_argument("--max-step-rescaled", type=float, default=0.175, help="Max allowed MSVC walk step (m) for --check-scale models")
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    bank = args.bank.resolve()
    overrides = json.loads((args.overrides or (bank / "overrides.json")).read_text(encoding="utf8"))
    layout = json.loads((bank / "layout.json").read_text(encoding="utf8"))
    terrain = Path(layout["terrain_source"])
    if hashlib.sha256(terrain.read_bytes()).hexdigest() != layout["terrain_sha256"]:
        raise ValueError("Terrain source hash mismatch")

    filter_ids = {m.strip() for m in args.models.split(",") if m.strip()}
    explicit_specs = {}
    if args.manifest and args.manifest.is_file():
        explicit_specs.update(json.loads(args.manifest.read_text(encoding="utf8")))
    for item in args.spec:
        if "=" not in item:
            raise ValueError(f"Expected model_id=path for --spec, got {item!r}")
        mid, sp = item.split("=", 1)
        explicit_specs[mid.strip()] = json.loads(Path(sp).read_text(encoding="utf8"))

    # Discover all furnished models with collision in the bank
    specs = {}
    for mid, master_str in overrides.items():
        if filter_ids and mid not in filter_ids:
            continue
        master = Path(master_str)
        smeta_path = master.parent / "source.json"
        if not smeta_path.is_file():
            continue
        smeta = json.loads(smeta_path.read_text(encoding="utf8"))
        if not smeta.get("collision"):
            continue
        if mid in explicit_specs:
            specs[mid] = explicit_specs[mid]
        elif (master.parent / "walk_spec.json").is_file():
            specs[mid] = json.loads((master.parent / "walk_spec.json").read_text(encoding="utf8"))
        elif mid == "shell_house":
            specs[mid] = shell_house_default_spec()
        else:
            raise FileNotFoundError(
                f"No walk_spec.json found for furnished model {mid} (expected {master.parent / 'walk_spec.json'} or --spec {mid}=...)"
            )

    if not specs:
        raise ValueError("No furnished models with collision found to probe")

    stdin_payload, col_hashes = format_stdin(bank, layout, overrides, specs)
    print(f"Probing {len(specs)} furnished models on CPU: {list(specs)}", flush=True)
    with tempfile.TemporaryDirectory(dir=args.scratch) as tmp:
        exe = compile_probe(Path(tmp))
        proc = subprocess.run(
            [str(exe), str(bank), str(terrain)],
            input=stdin_payload,
            capture_output=True,
            text=True,
        )
        print(proc.stdout, end="")
        if proc.stderr:
            print(proc.stderr, end="", file=sys.stderr)

    summary = parse_output(proc.stdout, col_hashes)
    summary["bank"] = str(bank)
    summary["returncode"] = proc.returncode
    summary["passed"] = summary["passed"] and (proc.returncode == 0)

    if args.check_scale:
        if args.scale_models.strip().lower() == "all":
            scale_targets = list(specs)
        else:
            scale_targets = [m.strip() for m in args.scale_models.split(",") if m.strip() and m.strip() in specs]
        hs = audit_human_scale(
            bank, overrides, scale_targets,
            walk_summary=summary,
            max_step_rescaled=args.max_step_rescaled,
        )
        summary["human_scale"] = hs
        print("\n=== Cross-Building 1:1 Human-Scale Audit ===", flush=True)
        for m in hs["models"]:
            print(
                f"  {m['id']}: {m['width_m']}x{m['depth_m']}x{m['height_m']}m | "
                f"prim_scale_min={m['primary_furniture_min_scale']} (fail={len(m['primary_furniture_failures'])}) | "
                f"lamps={m['chandelier_count']} min_clear={m['chandelier_min_clearance_m']}m "
                f"min_top_margin={m['chandelier_min_top_margin_m']}m (fail={len(m['chandelier_failures'])}) | "
                f"max_step={m['walk_max_step_m']}m/{m['walk_max_step_limit_m']}m | "
                f"{'PASS' if m['passed'] else 'FAIL'}",
                flush=True,
            )
            for lf in m["chandelier_failures"]:
                print(
                    f"    LAMP FAIL [{lf['index']}] pos={lf['pos']} clear={lf['clearance_m']}m "
                    f"(req {lf['required_clearance_m']}m, table={lf['over_table']}) "
                    f"top_margin={lf['top_margin_m']}m attached={lf['attached_ok']}",
                    flush=True,
                )
            for pf in m["primary_furniture_failures"][:5]:
                print(f"    FURNITURE FAIL [{pf['index']}] {pf['prop']} scale={pf['scale']} < 0.94", flush=True)
        if not hs["passed"]:
            summary["passed"] = False

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print(f"Batch CPU walk audit: {'PASS' if summary['passed'] else 'FAIL'}", flush=True)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
