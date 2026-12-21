"""Deliver the 100% AAA Lunar Spaceport & Base bank on Moon 1 (Direction B: steel and armour).

Ingests the rebuilt AAA lunar models under G:\\ExoluneAssets\\lune-aaa-2026-12-19\\models\\*
plus our Wave 1 AAA civil_shuttle (G:\\ExoluneAssets\\vague1-aaa-2026-12-13\\e1\\civil_shuttle),
verifies every SHA-256 source/tool/collision/prop/door hash, packs deduplicated 2K PBR
atlases (materials.py), cooks 5 LODs + interior props + CITYDOR1 interactive airlock doors
(cook.py under the shared GPU lock), runs Moon 1 earthwork grading & cohesive base placement
on siteD-2km-2m.bin, and writes livraison/bank + provenance.json.

Usage:
  python tools/city/deliver_lunar_aaa.py
  python tools/city/deliver_lunar_aaa.py --reduced   # 6 core spaceport models only
  python tools/city/deliver_lunar_aaa.py --place-only
"""
from contextlib import contextmanager
import argparse
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.insert(0, "E:/ExoluneTools/city-python")
from shapely.geometry import Point  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from grading import Grading, bank as grade_bank, pad, polygon  # noqa: E402
from layout import Terrain, write_plan  # noqa: E402
import lunar_districts as planning  # noqa: E402


DEFAULT_MODELS_DIR = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\models")
DEFAULT_SHUTTLE_DIR = Path(r"G:\ExoluneAssets\vague1-aaa-2026-12-13\e1\civil_shuttle")
DEFAULT_TERRAIN = Path(r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\site\siteD-2km-2m.bin")
DEFAULT_OUT = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\livraison")
DEFAULT_ATLAS_CACHE = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\cache")
DEFAULT_ATLAS_SEED = Path(r"E:\ExoluneAssets\maison-aaa-2026-12-12\cache")
DEFAULT_PROP_BANK = Path(r"E:\ExoluneAssets\maison-aaa-2026-12-12\prepared")
DEFAULT_TMP_DIR = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\tmp")
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
DEFAULT_GPU_LOCK = Path(r"G:\ExoluneAssets\gpu_shared.lock")

MOON1_BODY = {"id": "moon-1", "latitude": -50.2545, "longitude": -69.1579}
MOON1_SEED = 9173

CORE_MODELS = [
    "lunar_terminal",
    "lunar_landing_pad",
    "lunar_hangar",
    "lunar_habitat",
    "lunar_tube",
    "civil_shuttle",
]
EXPANSION_MODELS = [
    "lunar_greenhouse",
    "lunar_biodome",
    "lunar_hab_tower",
    "lunar_control_tower",
    "lunar_reactor",
    "lunar_cargo_gantry",
    "lunar_rover",
    "solar_tower",
    "radiator_array",
    "comm_mast",
    "propellant_depot",
    "regolith_plant",
    "lunar_beacon",
]
ALL_MODELS = CORE_MODELS + EXPANSION_MODELS

DEFAULT_KINDS = {
    "lunar_terminal": "terminal",
    "lunar_landing_pad": "landing_pad",
    "lunar_hangar": "hangar",
    "lunar_habitat": "habitat",
    "lunar_tube": "tube",
    "civil_shuttle": "shuttle",
    "lunar_greenhouse": "greenhouse",
    "lunar_biodome": "biodome",
    "lunar_hab_tower": "hab_tower",
    "lunar_control_tower": "control_tower",
    "lunar_reactor": "power",
    "lunar_cargo_gantry": "industrial",
    "lunar_rover": "vehicle",
    "solar_tower": "power",
    "radiator_array": "thermal",
    "comm_mast": "comms",
    "propellant_depot": "industrial",
    "regolith_plant": "industrial",
    "lunar_beacon": "beacon",
}

# Exact lunar_spaceport.py & AAA v2 airtight colony network geometric contracts (moon-1 site D, in site metres).
SEAT_M, MARGIN_M, ROUND_M = 0.01, 2.5, 3.0
STREET_Y, TERMINAL_X, TUBES_PER_GAP = -90.0, 150.0, 2
LANDING = [(90.0, -380.0), (310.0, -330.0)]
HANGAR = (270.0, -200.0, math.radians(-23.0))
DECK_FRACTION = 0.544
DECK_RADIUS_M, DECK_SEAT_M = 12.4, 0.03
COLLAR = {
    "lunar_biodome": (0.0, 1.04),
    "lunar_greenhouse": (0.0, 1.04),
    "lunar_hab_tower": (0.0, 1.04),
    "lunar_habitat": (0.0, 1.04),
    "lunar_terminal": (-4.58, 1.64),
    "lunar_control_tower": (0.0, 1.04),
}
PRESS_M, TUBE_OVERLAP_M = 0.05, 1.16

# South covered boarding pier: lunar_terminal -Y collar -> 5x lunar_tube (yaw=90 deg) -> Domed Pressurized Pad 0.
SOUTH_PIER_TUBES = 5
TERMINAL_SOUTH_COLLAR_X = 0.200
TERMINAL_SOUTH_MATING_Y = -9.820
PAD_COLLAR_DEPTH = 1.040
DOME_RADIUS_M = 14.35
DOME_FOOT_ABOVE_DECK_M = 2.08
DOME_AXIS_DEG = 0.0
PAD_CONSOLE_LOCAL: tuple[float, float, float] | None = (16.60, -4.20, 1.45)

# Cohesive expanded Moon 1 AAA v2 base coordinates (pre-verified flat & crater-free on siteD-2km-2m.bin).
SOLAR_TOWERS = [
    (-115.0, 0.0),
    (-60.0, 0.0),
    (-5.0, 0.0),
    (50.0, 0.0),
    (105.0, 0.0),
    (160.0, 0.0),
    (215.0, 0.0),
    (270.0, 0.0),
]
SOLAR_YAW = math.radians(65.0)
LUNAR_REACTOR = (335.0, 10.0, 0.0)
RADIATOR_BANKS = [
    # West twin thermal bank south of lunar_greenhouse (span=0.57 m, ultra-flat)
    {"center": (-15.0, -148.0), "yaw": 0.0, "units": [(-15.0, -143.0), (-15.0, -153.0)]},
    # NE nuclear reactor coolant bank directly off lunar_reactor's +X pipe headers
    {"center": (365.0, 10.0), "yaw": 0.0, "units": [(365.0, 5.0), (365.0, 15.0)]},
    # East spine thermal bank cleanly east of lunar_control_tower (span=1.24 m)
    {"center": (348.0, -100.0), "yaw": 0.0, "units": [(348.0, -95.0), (348.0, -105.0)]},
]
COMM_MAST = (-205.0, 30.0, math.radians(-16.0))
PROPELLANT_DEPOT = (345.0, -265.0, math.radians(-23.0))
REGOLITH_PLANT = (405.0, -285.0, math.radians(-15.0))
CARGO_GANTRIES = [
    # Central launch/boarding apron straddle crane between Pad 0, Pad 1 and Launch Hangar
    (215.0, -245.0, math.radians(-23.0)),
    # Industrial / Pad 2 straddle crane between Launch Hangar, Propellant Depot and Pad 2
    (308.0, -242.0, math.radians(-23.0)),
]
LUNAR_ROVERS = [
    # Rover 1: Terminal North EVA Plaza (right outside Terminal's +Y 2-door EVA SAS)
    (134.0, -56.0, math.radians(-25.0)),
    # Rover 2: Biodome South EVA Plaza (outside lunar_biodome's -Y 2-door EVA SAS)
    (-52.0, -122.0, math.radians(25.0)),
    # Rover 3: Launch Hangar West Apron
    (236.0, -214.0, math.radians(15.0)),
    # Rover 4: ISRU / Propellant Operations Apron
    (380.0, -278.0, math.radians(-15.0)),
]

# Rover track guidance beacons connecting Pad 0 <-> Pad 1 <-> Pad 2 <-> Hangar <-> Control Tower <-> Biodome <-> ISRU.
BEACON_WAYPOINTS = [
    # Track 1: West Boarding Plaza -> Landing Pad 1 north ramp (90, -350)
    (120.0, -135.0),
    (114.0, -184.0),
    (112.0, -232.0),
    (104.0, -278.0),
    (95.0, -318.0),
    (80.0, -348.0),
    # Track 2: East Boarding Plaza -> Launch Hangar apron -> Landing Pad 2 north ramp (310, -300)
    (184.0, -135.0),
    (210.0, -172.0),
    (234.0, -200.0),
    (266.0, -248.0),
    (286.0, -278.0),
    (302.0, -298.0),
    # Track 3: Launch Hangar apron <-> Gantry 2 <-> Propellant Depot <-> Regolith Plant
    (326.0, -252.0),
    (368.0, -272.0),
    (388.0, -284.0),
    # Track 4: Pad 0 south apron <-> Gantry 1 <-> Pad 2
    (182.0, -216.0),
    (248.0, -272.0),
    (276.0, -304.0),
    # Track 5: Control Tower <-> Launch Hangar & East Spine approach
    (294.0, -126.0),
    (282.0, -162.0),
    (326.0, -298.0),
    # Track 6: Biodome & Greenhouse south EVA track
    (-64.0, -132.0),
    (-36.0, -126.0),
    (18.0, -122.0),
    (68.0, -122.0),
    (116.0, -120.0),
]


def ensure_g_tmp(tmp_dir: Path = DEFAULT_TMP_DIR) -> Path:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = str(tmp_dir)
    os.environ["TMP"] = str(tmp_dir)
    return tmp_dir


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8", newline="\n")


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_hash(path: Path, expected: str):
    if not path.is_file():
        raise FileNotFoundError(f"Missing required file: {path}")
    actual = digest(path)
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch at {path}: expected {expected}, got {actual}")


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        SYNCHRONIZE = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, int(pid)
        )
        if not handle:
            return False
        try:
            WAIT_TIMEOUT = 0x00000102
            return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextmanager
def gpu_lock(lock_path: Path | None, owner: str = "lunar-integrator", poll_s: float = 3.0):
    """Acquire blocking exclusive lock file G:\\ExoluneAssets\\gpu_shared.lock."""
    if lock_path is None:
        yield
        return
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    waited = False
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"{os.getpid()} {time.time():.1f} {owner}\n".encode("utf8"))
            finally:
                os.close(fd)
            break
        except FileExistsError:
            stale = False
            try:
                text = lock_path.read_text(encoding="utf8", errors="replace").strip()
                parts = text.split()
                holder_pid = int(parts[0]) if parts else -1
                if holder_pid > 0 and not pid_alive(holder_pid):
                    stale = True
                    print(f"Removing stale GPU lock held by dead PID {holder_pid} ({text})", flush=True)
                    lock_path.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass
            if not stale:
                if not waited:
                    print(f"Waiting for GPU lock {lock_path} ({owner}) ...", flush=True)
                    waited = True
                time.sleep(poll_s)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass


def seed_directory(src: Path | None, dst: Path, pattern: str) -> int:
    if not src or not src.is_dir():
        return 0
    dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    for item in src.glob(pattern):
        target = dst / item.name
        if target.exists():
            continue
        try:
            shutil.copy2(item, target)
            copied += 1
        except OSError as exc:
            print(f"Warning: could not seed {item.name}: {exc}", flush=True)
    return copied


def run_cmd(*args, cwd: Path | None = None):
    ensure_g_tmp()
    print("Running:", *[str(a) for a in args], flush=True)
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def discover_tool_dirs(extra: list[Path]) -> list[Path]:
    dirs = [p.resolve() for p in extra] + [HERE]
    wt_root = HERE.parents[2]
    if wt_root.is_dir():
        for sibling in sorted(wt_root.iterdir()):
            cand = sibling / "tools" / "city"
            if cand.is_dir() and cand.resolve() not in dirs:
                dirs.append(cand.resolve())
    return dirs


def verify_blend(model_dir: Path, meta: dict):
    """Verify blend file hash(es) from furnished_contacts.blend_sha256 and/or top-level blend_sha256."""
    verified = []
    fc = meta.get("furnished_contacts")
    if isinstance(fc, dict) and fc.get("blend_sha256"):
        bpath = model_dir / "maison.blend"
        if not bpath.is_file() and (model_dir / "master.blend").is_file():
            bpath = model_dir / "master.blend"
        check_hash(bpath, fc["blend_sha256"])
        verified.append(str(bpath))
    if meta.get("blend_sha256"):
        for cand_name in ("master.blend", "model.blend", "maison.blend"):
            bpath = model_dir / cand_name
            if bpath.is_file():
                check_hash(bpath, meta["blend_sha256"])
                if str(bpath) not in verified:
                    verified.append(str(bpath))
                break
        else:
            raise FileNotFoundError(f"blend_sha256 declared in {model_dir / 'source.json'} but no .blend file found")
    return verified[0] if len(verified) == 1 else (verified or None)


def verify_terrain(terrain_path: Path) -> dict:
    raw = terrain_path.read_bytes()
    magic, side, seed, lat, lon, cell = struct.unpack_from("<8s2I3d", raw)
    if magic != b"CITYGRD1":
        raise ValueError(f"Invalid terrain magic in {terrain_path}: {magic!r}")
    if seed != MOON1_SEED:
        raise ValueError(f"Expected moon-1 seed {MOON1_SEED}, got {seed}")
    if abs(lat - MOON1_BODY["latitude"]) > 1e-6 or abs(lon - MOON1_BODY["longitude"]) > 1e-6:
        raise ValueError(f"Terrain anchor mismatch: ({lat}, {lon}) vs {MOON1_BODY}")
    return {
        "path": str(terrain_path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "side": int(side),
        "seed": int(seed),
        "latitude": float(lat),
        "longitude": float(lon),
        "cell_m": float(cell),
    }


def collect_and_verify_sources(
    model_ids: list[str],
    models_dir: Path,
    shuttle_dir: Path,
    default_prop_bank: Path,
    tool_dirs: list[Path],
):
    """Verify every model, tripo draft, lightmap, collision, prop, door, and tool SHA-256."""
    base = read_json(ROOT / "assets/city/solarpunk.json")
    recipe = {
        k: base[k]
        for k in ("schema", "seed", "authoring", "lod_ratios", "source_geometry_budgets", "detail_contract")
    }
    recipe.update(
        name="lunar_spaceport_aaa",
        brief="100% AAA Lunar Spaceport & Base, Direction B (steel and armour), moon-1",
        reference_files=[],
        assets=[],
    )
    overrides: dict[str, str] = {}
    expected: dict[str, str] = {}
    model_specs: dict[str, dict] = {}
    prop_bank: Path | None = None
    total_doors = 0

    for seed, mid in enumerate(model_ids, start=4001):
        mdir = shuttle_dir if mid == "civil_shuttle" else (models_dir / mid)
        source_json = mdir / "source.json"
        master_glb = mdir / "master.glb"
        if not source_json.is_file():
            raise FileNotFoundError(f"Missing source.json for {mid}: {source_json}")
        if not master_glb.is_file():
            raise FileNotFoundError(f"Missing master.glb for {mid}: {master_glb}")

        meta = read_json(source_json)
        if meta.get("id") and meta["id"] != mid:
            raise ValueError(f"{source_json}: id mismatch ({meta['id']} != {mid})")
        if "master_sha256" not in meta:
            raise ValueError(f"{mid}: missing master_sha256 in source.json")
        check_hash(master_glb, meta["master_sha256"])

        # Optional Tripo parent draft hash verification (core 5 + civil_shuttle retain parent hashes)
        if meta.get("tripo_source") and meta.get("tripo_source_sha256"):
            check_hash(Path(meta["tripo_source"]), meta["tripo_source_sha256"])

        blend_path = verify_blend(mdir, meta)

        # Verify tool hashes when declared
        tools_map = meta.get("tools") or {}
        for filename, sha in tools_map.items():
            candidates = [d / filename for d in tool_dirs if (d / filename).is_file()]
            if not candidates:
                raise FileNotFoundError(f"{mid}: tool {filename} not found in {[str(d) for d in tool_dirs]}")
            if not any(digest(c) == sha for c in candidates):
                found = {str(c): digest(c) for c in candidates}
                raise ValueError(f"{mid}: tool hash mismatch for {filename}: expected {sha}, found {found}")

        # Verify lightmap
        has_lightmap = False
        if meta.get("lightmap"):
            lm_path = Path(meta["lightmap"])
            if meta.get("lightmap_sha256"):
                check_hash(lm_path, meta["lightmap_sha256"])
            elif not lm_path.is_file():
                raise FileNotFoundError(f"{mid}: missing lightmap {lm_path}")
            has_lightmap = True

        # Verify collision
        walk_tris = wall_tris = 0
        has_collision = False
        if meta.get("collision"):
            col_path = Path(meta["collision"])
            if meta.get("collision_sha256"):
                check_hash(col_path, meta["collision_sha256"])
            col_doc = read_json(col_path)
            walk_tris = len(col_doc.get("walk_triangles", []))
            wall_tris = len(col_doc.get("wall_triangles", []))
            has_collision = True

        # Verify props (optional or empty placements)
        prop_count = 0
        if meta.get("props"):
            props_path = Path(meta["props"])
            if meta.get("props_sha256"):
                check_hash(props_path, meta["props_sha256"])
            props_doc = read_json(props_path)
            placements = props_doc.get("placements", [])
            if placements:
                pbank = Path(props_doc["prop_bank"])
                if prop_bank is None:
                    prop_bank = pbank
                for item in placements:
                    pname = item["prop"]
                    pid = "prop_" + pname
                    pglb = pbank / pname / "master.glb"
                    record = (props_doc.get("models") or {}).get(pname)
                    if record and record.get("master_sha256"):
                        psha = record["master_sha256"]
                        if pid in expected:
                            if expected[pid] != psha:
                                raise ValueError(f"Conflicting prop hash for {pname} across lunar buildings")
                        else:
                            check_hash(pglb, psha)
                            if record.get("source_sha256"):
                                check_hash(pglb.parent / "source.json", record["source_sha256"])
                            expected[pid] = psha
                    else:
                        if pid not in expected:
                            expected[pid] = digest(pglb)
                prop_count = len(placements)

        # Verify interactive CITYDOR1 doors (optional)
        door_count = 0
        if meta.get("doors"):
            doors_path = Path(meta["doors"])
            if meta.get("doors_sha256"):
                check_hash(doors_path, meta["doors_sha256"])
            doors_doc = read_json(doors_path)
            for ditem in doors_doc.get("doors", []):
                did = f"door_{mid}_{ditem['id']}"
                dglb = Path(ditem["glb"])
                if ditem.get("glb_sha256"):
                    check_hash(dglb, ditem["glb_sha256"])
                    expected[did] = ditem["glb_sha256"]
                else:
                    expected[did] = digest(dglb)
                door_count += 1
            total_doors += door_count

        lo, hi = meta["bounds_z_up"]
        kind = meta.get("kind") or DEFAULT_KINDS.get(mid, "structure")
        recipe["assets"].append(
            {
                "id": mid,
                "kind": kind,
                "seed": seed,
                "width": float(hi[0] - lo[0]),
                "depth": float(hi[1] - lo[1]),
                "height": float(hi[2] - lo[2]),
                "floors": int(meta.get("floors", 1)),
                "generated_source_sha256": meta["master_sha256"],
                "interiors": [],
            }
        )
        overrides[mid] = str(master_glb)
        expected[mid] = meta["master_sha256"]
        model_specs[mid] = {
            "dir": str(mdir),
            "kind": kind,
            "aaa_exterior": bool(meta.get("aaa_exterior", False)),
            "source_sha256": digest(source_json),
            "master_sha256": meta["master_sha256"],
            "blend": blend_path,
            "has_lightmap": has_lightmap,
            "has_collision": has_collision,
            "walk_triangles": walk_tris,
            "wall_triangles": wall_tris,
            "prop_instances": prop_count,
            "doors": door_count,
            "bounds_z_up": [[round(float(v), 4) for v in lo], [round(float(v), 4) for v in hi]],
            "size_m": [round(float(hi[i] - lo[i]), 3) for i in range(3)],
        }

    if prop_bank is None:
        prop_bank = default_prop_bank
    return recipe, overrides, expected, model_specs, prop_bank, total_doors


def place_lunar_base(delivery: Path, terrain_path: Path, shuttles: bool = True,
                     deck_ground: bool = False, districts: bool = False):
    """Grade Moon 1 terrain and place the full cohesive AAA Lunar Spaceport & Base."""
    terrain = Terrain(terrain_path)
    terrain_sha = digest(terrain_path)
    bank_dir = delivery / "bank"
    library = read_json(bank_dir / "library.json")
    models = {m["id"]: (i, m) for i, m in enumerate(library["models"])}
    if districts and not set(ALL_MODELS).issubset(models):
        raise ValueError("The district plan requires the full lunar kit")
    grade = Grading(terrain)
    instances: list[dict] = []
    shapes = []

    def size(name: str):
        lo, hi = models[name][1]["bounds_z_up"]
        return np.array(lo, dtype=float), np.array(hi, dtype=float)

    def level(shape) -> float:
        x0, y0, x1, y1 = shape.bounds
        step = 2.0 if (x1 - x0) > 6.0 or (y1 - y0) > 6.0 else 1.0
        pts = [(x, y) for x in np.arange(x0, x1 + 1e-6, step) for y in np.arange(y0, y1 + 1e-6, step)]
        vals = [terrain.sample(x, y) for x, y in pts if shape.contains(Point(x, y))]
        if not vals:
            cx, cy = shape.centroid.x, shape.centroid.y
            return float(terrain.sample(cx, cy))
        return float(np.median(vals))

    def earthwork(cx: float, cy: float, yaw: float, half_a: float, half_b: float, round_m: float = ROUND_M, clamp_existing: bool = False) -> float:
        rough = pad(cx, cy, yaw, half_a, half_b, 0.0, round_m)
        target_h = level(polygon(rough))
        sl = terrain.slope(cx, cy, max(half_a, half_b, 4.0))
        tal = grade_bank(sl)
        if clamp_existing and grade.pads:
            probe = pad(cx, cy, yaw, half_a, half_b, target_h, round_m, tal)
            lo_b, hi_b = grade.bounds(probe, 2.0)
            if lo_b <= hi_b:
                target_h = float(min(max(target_h, lo_b), hi_b))
            else:
                target_h = float(grade.exact(cx, cy))
        p = pad(cx, cy, yaw, half_a, half_b, target_h, round_m, tal)
        grade.add(p)
        shapes.append(polygon(p))
        return float(p[7])

    def put(name: str, x: float, y: float, z: float, yaw: float, zone: str):
        instances.append(
            {
                "model": models[name][0],
                "id": name,
                "position": [float(x), float(y), float(z)],
                "yaw": float(yaw),
                "tint": 1.0,
                "zone": zone,
            }
        )

    # 1. Pressurized E-W street spine (Y = STREET_Y): up to 8 walkable buildings + 2x tubes per gap.
    if all(m in models for m in ("lunar_biodome", "lunar_greenhouse", "lunar_hab_tower", "lunar_control_tower")):
        order = [
            "lunar_biodome",
            "lunar_greenhouse",
            "lunar_hab_tower",
            "lunar_habitat",
            "lunar_terminal",
            "lunar_hab_tower",
            "lunar_habitat",
            "lunar_control_tower",
        ]
    else:
        order = ["lunar_habitat", "lunar_habitat", "lunar_terminal", "lunar_habitat", "lunar_habitat"]
        if "lunar_greenhouse" in models:
            order = ["lunar_greenhouse"] + order
        if "lunar_biodome" in models:
            order = ["lunar_biodome"] + order
        if "lunar_control_tower" in models:
            order = order + ["lunar_control_tower"]
    lengths = {k: float(size(k)[1][0] - size(k)[0][0]) for k in set(order) | {"lunar_tube"}}
    tube_len = lengths["lunar_tube"]
    run = TUBES_PER_GAP * tube_len - (TUBES_PER_GAP - 1) * TUBE_OVERLAP_M

    x = 0.0
    centres: list[float] = []
    starts: list[float] = []
    for k, name in enumerate(order):
        if k:
            starts.append(x - COLLAR[order[k - 1]][1] - PRESS_M)
            x = starts[-1] + run - COLLAR[name][1] - PRESS_M
        centres.append(x + lengths[name] / 2.0)
        x += lengths[name]
    shift = TERMINAL_X - centres[order.index("lunar_terminal")]
    centres = [c + shift for c in centres]
    starts = [s + shift for s in starts]
    sides = [STREET_Y - COLLAR[name][0] for name in order]

    x_min_street = min(c + float(size(n)[0][0]) for c, n in zip(centres, order))
    x_max_street = max(c + float(size(n)[1][0]) for c, n in zip(centres, order))
    y0 = min(y + float(size(n)[0][1]) for y, n in zip(sides, order))
    y1 = max(y + float(size(n)[1][1]) for y, n in zip(sides, order))
    street_level = earthwork(
        (x_min_street + x_max_street) / 2.0,
        (y0 + y1) / 2.0,
        0.0,
        (x_max_street - x_min_street) / 2.0 + MARGIN_M,
        (y1 - y0) / 2.0 + MARGIN_M,
    )
    zone_map = {
        "lunar_terminal": "arrival",
        "lunar_greenhouse": "food",
        "lunar_biodome": "garden",
        "lunar_hab_tower": "residential",
        "lunar_habitat": "core",
        "lunar_control_tower": "civic",
    }
    for k, name in enumerate(order):
        put(name, centres[k], sides[k], street_level + SEAT_M - float(size(name)[0][2]), 0.0, zone_map.get(name, "core"))
    tube_lo_z = float(size("lunar_tube")[0][2])
    for start in starts:
        for t in range(TUBES_PER_GAP):
            put(
                "lunar_tube",
                start + tube_len / 2.0 + t * (tube_len - TUBE_OVERLAP_M),
                STREET_Y,
                street_level + SEAT_M - tube_lo_z,
                0.0,
                "transport",
            )

    if districts:
        def terrace(cx, cy, yaw, a, b, rounded):
            talus = grade_bank(terrain.slope(cx, cy, max(a, b, 4.0)))
            radius = min(a, b) + MARGIN_M if rounded else ROUND_M
            footprint = pad(cx, cy, yaw, a + MARGIN_M, b + MARGIN_M, street_level, radius, talus)
            grade.add(footprint)
            shapes.append(polygon(footprint))

        concourse = planning.campus(instances, size, put, terrace, zone_map, COLLAR, PRESS_M, TUBE_OVERLAP_M)

    # 1b. South Covered Boarding Pier (lunar_terminal -Y collar -> 5x lunar_tube at yaw=90 deg -> Domed Pressurized Pad 0)
    #     Graded on the EXACT same horizontal street_level terrace so passengers board under the dome in shirtsleeves!
    plo, phi = size("lunar_landing_pad")
    slo, _ = size("civil_shuttle")
    term_idx = order.index("lunar_terminal")
    term_x, term_y = centres[term_idx], sides[term_idx]
    pier_x = term_x + TERMINAL_SOUTH_COLLAR_X
    pier_north_y = term_y + TERMINAL_SOUTH_MATING_Y + PRESS_M
    pier_count = 3 if districts else SOUTH_PIER_TUBES
    pier_run = pier_count * tube_len - (pier_count - 1) * TUBE_OVERLAP_M
    pier_south_y = pier_north_y - pier_run
    pad0_y = pier_south_y - (float(phi[0]) - PAD_COLLAR_DEPTH) + PRESS_M

    # Add flat corridor earthwork for the South Boarding Pier at exact street_level.
    tube_half_w = float(size("lunar_tube")[1][1] - size("lunar_tube")[0][1]) / 2.0
    pier_cy = 0.5 * (pier_north_y + pier_south_y)
    pier_half_y = 0.5 * abs(pier_north_y - pier_south_y) + MARGIN_M
    pier_tal = grade_bank(terrain.slope(pier_x, pier_cy, max(pier_half_y, 8.0)))
    p_pier = pad(pier_x, pier_cy, 0.0, tube_half_w + MARGIN_M, pier_half_y, street_level, ROUND_M, pier_tal)
    grade.add(p_pier)
    shapes.append(polygon(p_pier))

    pier_yaw = math.radians(90.0)
    central_gate = list(range(len(instances), len(instances) + pier_count))
    for t in range(pier_count):
        ty = pier_north_y - tube_len / 2.0 - t * (tube_len - TUBE_OVERLAP_M)
        put("lunar_tube", pier_x, ty, street_level + SEAT_M - tube_lo_z, pier_yaw, "transport")

    # 2. Landing pads: Pressurized Boarding Pad 0 (at exact street_level) + shipped Pads 1 & 2, each with a civil_shuttle & dome!
    pad_half = max(float(phi[0] - plo[0]), float(phi[1] - plo[1])) / 2.0 + MARGIN_M
    pad_specs = [
        {"name": "Pad 0", "xy": (pier_x, pad0_y), "fixed_h": street_level, "initial_open": 0, "shuttle_dyaw": -0.35},
        {"name": "Pad 1", "xy": LANDING[0], "fixed_h": None, "initial_open": 0, "shuttle_dyaw": -0.40},
        {"name": "Pad 2", "xy": LANDING[1], "fixed_h": None, "initial_open": 1, "shuttle_dyaw": 0.60},
    ]
    if districts:
        pad_specs[0]["approach"] = central_gate
        planning.departures(instances, concourse, pad_specs, put, terrace, street_level,
                            float(phi[0]) - PAD_COLLAR_DEPTH - PRESS_M + tube_len / 2)
    decks = []
    domes_manifest = []
    for pspec in pad_specs:
        px, py = pspec["xy"]
        yaw = pspec.get("yaw", math.pi / 2)
        if pspec["fixed_h"] is not None:
            tal = grade_bank(terrain.slope(px, py, pad_half))
            p_pad = pad(px, py, yaw, pad_half, pad_half, float(pspec["fixed_h"]), pad_half, tal)
            grade.add(p_pad)
            shapes.append(polygon(p_pad))
            h = float(p_pad[7])
        else:
            h = earthwork(px, py, yaw, pad_half, pad_half, pad_half)
        if districts:
            pspec["approach"].append(len(instances))
        put("lunar_landing_pad", px, py, h + SEAT_M - float(plo[2]), yaw, "arrival")
        deck = h + SEAT_M + float(phi[2] - plo[2]) * DECK_FRACTION
        if shuttles:
            put("civil_shuttle", px, py, deck - float(slo[2]), yaw + pspec["shuttle_dyaw"], "arrival")
        if deck_ground:
            mesa = pad(px, py, yaw, DECK_RADIUS_M, DECK_RADIUS_M, deck - DECK_SEAT_M, DECK_RADIUS_M, 1.0)
            grade.add(mesa)
        decks.append((px, py, deck))
        dome_entry = {
            "name": pspec["name"],
            "x": round(float(px), 4),
            "y": round(float(py), 4),
            "deck_z": round(float(deck), 4),
            "radius": float(DOME_RADIUS_M),
            "axis_deg": float(DOME_AXIS_DEG + math.degrees(yaw) - 90),
            "initial_open": int(pspec["initial_open"]),
            "pad_yaw_deg": math.degrees(yaw),
            "foot_above_deck": float(DOME_FOOT_ABOVE_DECK_M),
        }
        if PAD_CONSOLE_LOCAL is not None:
            cx_l, cy_l, cz_l = PAD_CONSOLE_LOCAL
            c_y, s_y = math.cos(yaw), math.sin(yaw)
            dome_entry["console_x"] = round(float(px + cx_l * c_y - cy_l * s_y), 4)
            dome_entry["console_y"] = round(float(py + cx_l * s_y + cy_l * c_y), 4)
            dome_entry["console_z"] = round(float(h + SEAT_M - float(plo[2]) + cz_l), 4)
        domes_manifest.append(dome_entry)
    write_json(bank_dir / "domes.json", domes_manifest)

    # 3. Ultra-clean Launch Hangar on its own graded pad (exact shipped coordinates).
    hlo, hhi = size("lunar_hangar")
    hx, hy, hyaw = planning.HANGARS[0] if districts else HANGAR
    def hangar_pad(x, y, yaw):
        a, b = (hhi[:2] - hlo[:2]) / 2
        if districts:
            terrace(x + 8*math.cos(yaw), y + 8*math.sin(yaw), yaw, a + 8, b, False)
            return street_level
        return earthwork(x, y, yaw, a + MARGIN_M, b + MARGIN_M)

    h_hangar = hangar_pad(hx, hy, hyaw)
    put("lunar_hangar", hx, hy, h_hangar + SEAT_M - float(hlo[2]), hyaw, "arrival")

    # 4. Power, Nuclear, Thermal & Deep-Space Comms District (expanded lunar colony).
    if "solar_tower" in models:
        tlo, thi = size("solar_tower")
        half_s = max(float(thi[0] - tlo[0]), float(thi[1] - tlo[1])) / 2.0 + 2.0
        field = SOLAR_TOWERS
        if districts:
            loop = [instances[i]["position"] for i in concourse["routes"][0]["nodes"]]
            field = planning.solar_field((loop[0][0] + loop[-1][0]) / 2, max(p[1] for p in loop))
        for sx, sy in field:
            h_sol = earthwork(sx, sy, SOLAR_YAW, half_s, half_s, half_s, clamp_existing=True)
            put("solar_tower", sx, sy, h_sol + SEAT_M - float(tlo[2]), SOLAR_YAW, "civic")
            if districts:
                instances[-1]["district"] = "solar"

    if "lunar_reactor" in models:
        relo, rehi = size("lunar_reactor")
        rex, rey, reyaw = LUNAR_REACTOR
        h_re = earthwork(
            rex,
            rey,
            reyaw,
            float(rehi[0] - relo[0]) / 2.0 + MARGIN_M,
            float(rehi[1] - relo[1]) / 2.0 + MARGIN_M,
            ROUND_M,
            clamp_existing=True,
        )
        put("lunar_reactor", rex, rey, h_re + SEAT_M - float(relo[2]), reyaw, "civic")

    if "radiator_array" in models:
        rlo, rhi = size("radiator_array")
        rw, rd = float(rhi[0] - rlo[0]), float(rhi[1] - rlo[1])
        thermal = RADIATOR_BANKS
        if districts:
            thermal = [{"center": (-36., -147.), "yaw": 0., "units": [(-36., -142.), (-36., -152.)]},
                       *RADIATOR_BANKS[1:]]
        for bank_cfg in thermal:
            bcx, bcy = bank_cfg["center"]
            byaw = bank_cfg["yaw"]
            units = bank_cfg["units"]
            span_y = max(u[1] for u in units) - min(u[1] for u in units) + rd
            h_rad = earthwork(bcx, bcy, byaw, rw / 2.0 + MARGIN_M, span_y / 2.0 + MARGIN_M, ROUND_M, clamp_existing=True)
            for ux, uy in units:
                put("radiator_array", ux, uy, h_rad + SEAT_M - float(rlo[2]), byaw, "civic")

    if "comm_mast" in models:
        clo, chi = size("comm_mast")
        cmx, cmy, cmyaw = COMM_MAST
        half_c = max(float(chi[0] - clo[0]), float(chi[1] - clo[1])) / 2.0 + MARGIN_M
        h_cm = earthwork(cmx, cmy, cmyaw, half_c, half_c, half_c, clamp_existing=True)
        put("comm_mast", cmx, cmy, h_cm + SEAT_M - float(clo[2]), cmyaw, "civic")

    # 5. Industrial Operations, Apron Logistics & Ground Vehicles: Propellant, Regolith, Gantries, Rovers, Beacons.
    if "propellant_depot" in models:
        dlo, dhi = size("propellant_depot")
        dx, dy, dyaw = planning.SUPPLY if districts else PROPELLANT_DEPOT
        h_pd = earthwork(dx, dy, dyaw, float(dhi[0] - dlo[0]) / 2.0 + MARGIN_M, float(dhi[1] - dlo[1]) / 2.0 + MARGIN_M, ROUND_M, clamp_existing=True)
        put("propellant_depot", dx, dy, h_pd + SEAT_M - float(dlo[2]), dyaw, "public")

    if "regolith_plant" in models:
        plo2, phi2 = size("regolith_plant")
        rx, ry, ryaw = planning.PROCESSING if districts else REGOLITH_PLANT
        h_rp = earthwork(rx, ry, ryaw, float(phi2[0] - plo2[0]) / 2.0 + MARGIN_M, float(phi2[1] - plo2[1]) / 2.0 + MARGIN_M, ROUND_M, clamp_existing=True)
        put("regolith_plant", rx, ry, h_rp + SEAT_M - float(plo2[2]), ryaw, "public")

    if "lunar_cargo_gantry" in models:
        glo, ghi = size("lunar_cargo_gantry")
        gw = float(ghi[0] - glo[0]) / 2.0 + MARGIN_M
        gd = float(ghi[1] - glo[1]) / 2.0 + MARGIN_M
        for gx, gy, gyaw in (planning.GANTRIES if districts else CARGO_GANTRIES):
            if districts:
                terrace(gx, gy, gyaw, gw, gd, False)
                h_g = street_level
            else:
                h_g = earthwork(gx, gy, gyaw, gw, gd, ROUND_M, clamp_existing=True)
            put("lunar_cargo_gantry", gx, gy, h_g + SEAT_M - float(glo[2]), gyaw, "public")

    if "lunar_rover" in models:
        rvlo, rvhi = size("lunar_rover")
        rvw = float(rvhi[0] - rvlo[0]) / 2.0 + 2.0
        rvd = float(rvhi[1] - rvlo[1]) / 2.0 + 2.0
        for rvx, rvy, rvyaw in (LUNAR_ROVERS[:2] + planning.SERVICE_ROVERS if districts else LUNAR_ROVERS):
            h_rv = earthwork(rvx, rvy, rvyaw, rvw, rvd, 2.0, clamp_existing=True)
            put("lunar_rover", rvx, rvy, h_rv + SEAT_M - float(rvlo[2]), rvyaw, "transport")

    if districts:
        for x, y, yaw in planning.HANGARS[1:]:
            h = hangar_pad(x, y, yaw)
            put("lunar_hangar", x, y, h + SEAT_M - float(hlo[2]), yaw, "arrival")
            instances[-1]["district"] = "freight"
        surfaces, access, decks_xy = planning.service_decks(instances, concourse, library, terrace)
    else:
        surfaces, access, decks_xy = [], [], []

    if "lunar_beacon" in models:
        blo, bhi = size("lunar_beacon")
        half_b = max(float(bhi[0] - blo[0]), float(bhi[1] - blo[1])) / 2.0 + 1.2
        major_shapes = list(shapes)
        lights = list(planning.lights(pad_specs)) if districts else BEACON_WAYPOINTS
        for bi, (bx, by) in enumerate(lights):
            # Nudge slightly out of any micro-crater slope while staying clear of major building pads.
            best = None
            for ox in (0.0, -2.0, 2.0, -4.0, 4.0):
                for oy in (0.0, -2.0, 2.0, -4.0, 4.0):
                    cx, cy = bx + ox, by + oy
                    pt = Point(cx, cy)
                    if any(s.distance(pt) < 4.0 for s in major_shapes):
                        continue
                    sl = terrain.slope(cx, cy, 4.0)
                    score = sl + 0.005 * math.hypot(ox, oy)
                    if best is None or score < best[0]:
                        best = (score, cx, cy, sl)
            if best is None:
                # The wider service aprons can consume a historic marker.
                # Keep the approach clear instead of embedding a light in the building.
                if districts and any(s.distance(Point(bx, by)) < 1.0 for s in major_shapes):
                    continue
                cx, cy = bx, by
            else:
                _, cx, cy, _ = best
            # Aim each beacon toward the next waypoint along its track (or toward terminal).
            nx, ny = lights[(bi + 1) % len(lights)]
            byaw = math.atan2(ny - cy, nx - cx)
            h_b = earthwork(cx, cy, 0.0, half_b, half_b, half_b, clamp_existing=True)
            put("lunar_beacon", cx, cy, h_b + SEAT_M - float(blo[2]), byaw, "transport")

    if districts:
        planning.check_clearance(instances, size, concourse)

    # Land mask (256 x 256 cells of 4 m around anchor): clear natural Moon 1 boulders from all graded pads.
    cell, side = 4.0, 256
    origin = -side * cell / 2.0
    land = unary_union(shapes + decks_xy).buffer(6.0)
    from shapely import contains_xy
    axis = origin + (np.arange(side) + 0.5) * cell
    mask = contains_xy(land, axis[None, :], axis[:, None])
    bits = np.packbits(mask, bitorder="little").view("<u4")

    report = {
        "instances": instances,
        "land_grid": [origin, origin, cell, 1.0],
        "foundations": [],
        "foundation_materials": {"wall": 0},
        "cables": [],
        "road_lines": [],
        "access_lines": access,
        "transport": {},
        "earthworks": {"pads": [list(p) for p in grade.pads]},
        "parcels": [list(s.exterior.coords) for s in shapes],
        "body": dict(MOON1_BODY),
        "anchor": [MOON1_BODY["latitude"], MOON1_BODY["longitude"]],
        "terrain_sha256": terrain_sha,
        "art_accepted": False,
        "performance_accepted": False,
    }

    if districts:
        report["concourse"] = concourse
        report["districts_sha256"] = digest(Path(planning.__file__))

    # Verify EVERY grounded structure sits level (<= 5 cm tolerance) on its Moon 1 graded pad.
    for p in instances:
        if p["id"] in ("civil_shuttle", "lunar_tube") and p.get("district") != "campus":
            continue
        lo, hi = size(p["id"])
        c, s = math.cos(p["yaw"]), math.sin(p["yaw"])
        base = p["position"][2] + float(lo[2]) - SEAT_M
        for u in (float(lo[0]), 0.0, float(hi[0])):
            for v in (float(lo[1]), 0.0, float(hi[1])):
                if p["id"] == "lunar_landing_pad" and ((u and v) or (deck_ground and not u and not v)):
                    continue
                if p["id"] in ("solar_tower", "comm_mast", "lunar_beacon") and (u and v):
                    continue  # circular graded pad leaves square bbox corners slightly outside
                x_w = p["position"][0] + u * c - v * s
                y_w = p["position"][1] + u * s + v * c
                err = grade.exact(x_w, y_w) - base
                if abs(err) > 0.05:
                    raise ValueError(
                        f"{p['id']} at ({p['position'][0]:.1f}, {p['position'][1]:.1f}) not level at ({x_w:.1f}, {y_w:.1f}): {err:+.3f} m"
                    )

    write_plan(bank_dir, report, surfaces, bits, terrain, grade)
    counts: dict[str, int] = {}
    for p in instances:
        counts[p["id"]] = counts.get(p["id"], 0) + 1
    summary = {
        "instances": counts,
        "total_instances": len(instances),
        "pads": len(grade.pads),
        "street_level_m": round(street_level, 3),
        "street_order": order,
        "south_pier": {
            "x_m": round(float(pier_x), 3),
            "y_north_m": round(float(pier_north_y), 3),
            "y_south_m": round(float(pier_south_y), 3),
            "tubes": pier_count,
            "pad0_xy": [round(float(pier_x), 3), round(float(pad0_y), 3)],
        },
        "decks_m": [[round(v, 3) for v in d] for d in decks],
        "domes": domes_manifest,
    }
    if districts:
        summary["districts_sha256"] = report["districts_sha256"]
    print(json.dumps(summary, indent=2), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-dir", type=Path, default=DEFAULT_MODELS_DIR)
    parser.add_argument("--shuttle-dir", type=Path, default=DEFAULT_SHUTTLE_DIR)
    parser.add_argument("--terrain", type=Path, default=DEFAULT_TERRAIN)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--atlas-cache", type=Path, default=DEFAULT_ATLAS_CACHE)
    parser.add_argument("--atlas-seed", type=Path, default=DEFAULT_ATLAS_SEED)
    parser.add_argument("--prop-bank", type=Path, default=DEFAULT_PROP_BANK)
    parser.add_argument("--blender", type=Path, default=DEFAULT_BLENDER)
    parser.add_argument("--blender-threads", type=int, default=6)
    parser.add_argument("--lock", type=Path, default=DEFAULT_GPU_LOCK)
    parser.add_argument("--tool-dir", type=Path, action="append", default=[])
    parser.add_argument("--reduced", action="store_true", help="Cook/place only the 6 core lunar spaceport models")
    parser.add_argument("--place-only", action="store_true", help="Skip materials/cook and only re-run Moon 1 placement")
    parser.add_argument("--no-shuttles", action="store_true")
    parser.add_argument("--deck-ground", action="store_true")
    parser.add_argument("--districts", action="store_true", help="Build the Site D housing loop and service districts")
    a = parser.parse_args()
    ensure_g_tmp()

    out = a.out.resolve()
    bank = out / "bank"
    terrain_path = a.terrain.resolve()
    terrain_info = verify_terrain(terrain_path)

    if a.place_only:
        place_summary = place_lunar_base(out, terrain_path, not a.no_shuttles, a.deck_ground, a.districts)
        prov_path = out / "provenance.json"
        if prov_path.is_file():
            prov = read_json(prov_path)
            if a.districts and "districts_sha256" not in prov.get("placement", {}):
                prov["parent_files"] = prov["files"]
            prov["bank"] = str(bank)
            prov["placement"] = place_summary
            prov["files"] = {p.name: digest(p) for p in sorted(list(bank.glob("*.bin")) + ([bank / "domes.json"] if (bank / "domes.json").is_file() else []))}
            prov["runner"] = digest(Path(__file__))
            write_json(prov_path, prov)
        return

    model_ids = list(CORE_MODELS if a.reduced else ALL_MODELS)
    tool_dirs = discover_tool_dirs(a.tool_dir)
    recipe, overrides, expected, model_specs, prop_bank, expected_doors = collect_and_verify_sources(
        model_ids, a.models_dir.resolve(), a.shuttle_dir.resolve(), a.prop_bank.resolve(), tool_dirs
    )

    bank.mkdir(parents=True, exist_ok=True)
    write_json(out / "recipe.json", recipe)
    write_json(out / "overrides.json", overrides)
    write_json(bank / "overrides.json", overrides)

    if a.atlas_cache and a.atlas_seed and a.atlas_seed.is_dir():
        seeded = seed_directory(a.atlas_seed, a.atlas_cache, "*.bc")
        if seeded:
            print(f"Seeded {seeded} BC1/BC5 atlas cache files into {a.atlas_cache}", flush=True)

    shared = ["--recipe", out / "recipe.json", "--sources", prop_bank, "--out", bank]
    cache_args = ["--atlas-cache", a.atlas_cache] if a.atlas_cache else []
    run_cmd(sys.executable, "-u", HERE / "materials.py", *shared, "--overrides", bank / "overrides.json", *cache_args, cwd=ROOT)

    with gpu_lock(a.lock, owner="lunar-integrator-cook"):
        run_cmd(
            a.blender,
            "-b",
            "-t",
            str(a.blender_threads),
            "--factory-startup",
            "--python-exit-code",
            "1",
            "-P",
            HERE / "cook.py",
            "--",
            *shared,
            cwd=ROOT,
        )

    cooked_lib = read_json(bank / "library.json")
    models = cooked_lib["models"]
    actual = {m["id"]: m["source_sha256"] for m in models}
    if expected != actual:
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        diff = [k for k in set(expected) & set(actual) if expected[k] != actual[k]]
        raise ValueError(f"Cooked library mismatch: missing={missing}, extra={extra}, diff={diff}")

    cooked_by_id = {m["id"]: m for m in models}
    cooked_summary = {}
    for mid, spec in model_specs.items():
        m = cooked_by_id[mid]
        if len(m["levels"]) != 5:
            raise ValueError(f"{mid}: expected 5 LODs, got {len(m['levels'])}")
        if m.get("prop_instances", 0) != spec["prop_instances"]:
            raise ValueError(f"{mid}: prop_instances mismatch ({m.get('prop_instances')} vs {spec['prop_instances']})")
        if m.get("walk_triangles", 0) != spec["walk_triangles"] or m.get("wall_triangles", 0) != spec["wall_triangles"]:
            raise ValueError(f"{mid}: collision triangle count mismatch")
        cooked_summary[mid] = {
            **spec,
            "levels": [lvl["triangles"] for lvl in m["levels"]],
        }

    actual_doors = cooked_lib.get("doors_count", 0)
    if actual_doors != expected_doors:
        raise ValueError(f"CITYDOR1 doors mismatch: expected {expected_doors}, got {actual_doors}")

    place_summary = place_lunar_base(out, terrain_path, not a.no_shuttles, a.deck_ground, a.districts)

    write_json(
        out / "provenance.json",
        {
            "bank": str(bank),
            "body": dict(MOON1_BODY),
            "reduced": bool(a.reduced),
            "terrain": terrain_info,
            "models_count": len(model_ids),
            "models": cooked_summary,
            "doors_count": actual_doors,
            "doors_sha256": cooked_lib.get("doors_sha256"),
            "placement": place_summary,
            "masters": actual,
            "files": {p.name: digest(p) for p in sorted(list(bank.glob("*.bin")) + ([bank / "domes.json"] if (bank / "domes.json").is_file() else []))},
            "runner": digest(Path(__file__)),
            "art_accepted": False,
            "performance_accepted": False,
        },
    )
    print(f"AAA Lunar Spaceport delivery complete: {out / 'provenance.json'}", flush=True)


if __name__ == "__main__":
    main()
