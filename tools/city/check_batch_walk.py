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
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]


def compile_probe(folder: Path) -> Path:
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
    city = (src_root / "City.cpp").read_text(encoding="utf-8-sig")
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
    (folder / "probe.cpp").write_text(source, encoding="utf-8")
    subprocess.run(
        [str(compiler), "/nologo", "/std:c++17", "/O2", "/EHsc", "/W3", "/utf-8", "/I", str(src_root), "probe.cpp"],
        env=env,
        cwd=folder,
        check=True,
    )
    return folder / "probe.exe"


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
struct D3DApp {
    City mCity;
    City* CityAt(const Vec3d&,Vec3d& centre){centre={};return &mCity;}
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
    std::vector<Vec3d> points;
};

struct InstanceSpec {
    int id;
    double sx, sy;
};

int wmain(int argc, wchar_t** argv) {
    if (argc != 3) return 2;
    D3DApp app;
    City& city = app.mCity;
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
        return float(((1 - u) * a[0] + u * a[1]) * (1 - v) + ((1 - u) * a[side] + u * a[side + 1]) * v);
    };
    city.Initialize(nullptr, nullptr, nullptr, 0, argv[1], seed, DXGI_FORMAT_UNKNOWN, DXGI_FORMAT_UNKNOWN);
    if (city.Latitude() != lat || city.Longitude() != lon) throw std::runtime_error("Different terrain anchor");

    const auto all = city.mPlacements;
    const double radius = city.Radius();
    const Anchor k = AnchorOf(city);

    bool all_ok = true;
    std::string tag;
    while (std::cin >> tag) {
        if (tag != "MODEL") throw std::runtime_error("Protocol error: expected MODEL");
        std::string model_name;
        std::cin >> model_name;

        std::vector<City::Placement> houses;
        for (const auto& p : all) {
            if (city.mModels[p.model].name == model_name) houses.push_back(p);
        }
        if (houses.empty()) throw std::runtime_error("Model absent from city placements: " + model_name);
        const auto& m = city.mModels[houses.at(0).model];
        for (auto* mesh : {&m.walkTris, &m.wallTris}) {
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

        std::string rtag;
        int nr = 0;
        std::cin >> rtag >> nr;
        if (rtag != "ROUTES") throw std::runtime_error("Expected ROUTES");
        std::vector<RouteSpec> routes(nr);
        for (int i = 0; i < nr; ++i) {
            int npts = 0, prep = 1;
            std::cin >> routes[i].name >> npts >> prep;
            routes[i].prepend_access = (prep != 0);
            routes[i].points.resize(npts);
            for (int j = 0; j < npts; ++j)
                std::cin >> routes[i].points[j].x >> routes[i].points[j].y >> routes[i].points[j].z;
        }

        std::string itag;
        int ni = 0;
        std::cin >> itag >> ni;
        if (itag != "INSTANCES") throw std::runtime_error("Expected INSTANCES");
        std::vector<InstanceSpec> instances(ni);
        for (int i = 0; i < ni; ++i) std::cin >> instances[i].id >> instances[i].sx >> instances[i].sy;

        bool model_ok = true;
        for (const auto& inst : instances) {
            const auto pos = houses.at(inst.id).instance.originYaw;
            const double base = pos.z, c = cos(pos.w), s = sin(pos.w);
            auto at = [&](Vec3d p) { return Vec3d{pos.x + p.x * c - p.y * s, pos.y + p.x * s + p.y * c, p.z + base}; };
            city.mPlacements.clear();
            for (const auto& p : all) {
                const auto& b = city.mModels[p.model];
                const auto& q = p.instance.originYaw;
                if (hypot(q.x - pos.x, q.y - pos.y) < 22 + 1.5 * std::max({fabs(b.lo.x), fabs(b.lo.y), fabs(b.hi.x), fabs(b.hi.y)}))
                    city.mPlacements.push_back(p);
            }
            Vec3d start = {inst.sx, inst.sy, 0}, a = at(start);
            bool has_street = city.StreetSurface(a.x, a.y, a.z);
            if (!has_street) {
                printf("INSTANCE_FAIL %s %d missing_access_path\n", model_name.c_str(), inst.id);
                model_ok = false;
                continue;
            }
            start.z = a.z - base;
            auto blocked = [&](Vec3d from, Vec3d to) {
                const auto f = at(from);
                auto t = at(to);
                return city.ResolveMovement(f.x, f.y, t.x, t.y, f.z) && Length(t - at(to)) > 0.25;
            };
            bool barriers_ok = true;
            for (const auto& b : barriers) {
                const bool hit = blocked(b.from, b.to);
                if (!hit) {
                    printf("BARRIER_FAIL %s %d %s\n", model_name.c_str(), inst.id, b.name.c_str());
                    barriers_ok = false;
                    model_ok = false;
                }
            }
            printf("INSTANCE %s %d %.3f %.3f %.3f barriers=%s\n",
                   model_name.c_str(), inst.id, base, pos.w, start.z, barriers_ok ? "pass" : "FAIL");

            for (const auto& rt : routes) {
                for (bool up : {true, false}) {
                    std::vector<Vec3d> pts;
                    if (rt.prepend_access) pts.push_back(start);
                    pts.insert(pts.end(), rt.points.begin(), rt.points.end());
                    if (!up) std::reverse(pts.begin(), pts.end());
                    auto& w = app.mWalker;
                    w = {};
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
                    const bool pass = (target == int(pts.size()) && change <= 0.195 && err <= 0.22 && air == 0 && hits == 0);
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


def pick_instances(layout: dict, model_id: str, requested: list[int] | None = None) -> list[tuple[int, float, float]]:
    houses = [p for p in layout["instances"] if p["id"] == model_id]
    if not houses:
        raise ValueError(f"{model_id} has zero placements in layout.json")

    def access_start(h):
        p, q, *_ = min(layout["access_lines"], key=lambda a: math.dist(a[0], h["entrance"]))
        seg_len = max(math.dist(p, q), 1e-6)
        step = min(2.0, seg_len * 0.5)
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
        pool = valid if len(valid) >= 3 else list(range(len(houses)))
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

        routes = spec.get("routes", [])
        if not routes:
            raise ValueError(f"{mid}: walk spec has no routes")
        lines.append(f"ROUTES {len(routes)}")
        for i, rt in enumerate(routes):
            rname = (rt.get("name") or f"route_{i}").replace(" ", "_")
            pts = rt["points"]
            prep = 1 if rt.get("prepend_access", True) else 0
            lines.append(f"{rname} {len(pts)} {prep}")
            for pt in pts:
                lines.append(f"{pt[0]} {pt[1]} {pt[2]}")

        insts = pick_instances(layout, mid, spec.get("instances"))
        lines.append(f"INSTANCES {len(insts)}")
        for idx, sx, sy in insts:
            lines.append(f"{idx} {sx:.6f} {sy:.6f}")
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
            ))
        elif kind == "INSTANCE_FAIL":
            mid = parts[1]
            models[mid]["instances"].append(dict(index=int(parts[2]), error=parts[3]))
        elif kind == "BARRIER_FAIL":
            mid = parts[1]
            models[mid]["barrier_failures"].append(dict(index=int(parts[2]), barrier=parts[3]))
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--overrides", type=Path, help="Defaults to BANK/overrides.json")
    parser.add_argument("--spec", action="append", default=[], help="Per-model walk spec JSON: model_id=path/to/walk_spec.json")
    parser.add_argument("--manifest", type=Path, help="Combined JSON mapping model_id -> walk spec")
    parser.add_argument("--models", default="", help="Optional comma-separated subset of models to probe")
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
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print(f"Batch CPU walk audit: {'PASS' if summary['passed'] else 'FAIL'}", flush=True)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
