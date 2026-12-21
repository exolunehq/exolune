"""100% AAA Lunar Spaceport & Base (Moon 1, Direction B) native DX12 audit, CPU walk verification,
BEFORE/AFTER comparison contact sheets, and F1-F12 Moon 1 review route generator.

Audits the cooked AAA lunar bank (0 errors: 13/13 models x 5 LODs, bounds, collar continuity,
shuttle-on-pad seating, level Moon 1 grading, props, collision, CITYDOR1 interactive airlock doors,
zero missing textures), runs production C++ CPU walking & door verification on Moon 1 (g=1.62 m/s^2),
and captures pixel-aligned Moon 1 BEFORE (assets/banks/spatioport) vs AFTER DX12 contact sheets
serialized via G:\\ExoluneAssets\\gpu_shared.lock.

Usage:
  python tools/city/review_lunar_native.py --bank assets/banks/spatioport --out G:\\ExoluneAssets\\lune-aaa-2026-12-19\\revue --before-only
  python tools/city/review_lunar_native.py --bank G:\\ExoluneAssets\\lune-aaa-2026-12-19\\livraison\\bank --before-dir G:\\ExoluneAssets\\lune-aaa-2026-12-19\\revue\\before --out G:\\ExoluneAssets\\lune-aaa-2026-12-19\\revue --route-out tools/tests/2026-12-19-spatioport-lunaire.txt --cmd-out G:\\ExoluneAssets\\lune-aaa-2026-12-19\\Visiter-lune-aaa.cmd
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
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from check_batch_walk import compile_probe, parse_output
from deliver_lunar_aaa import (
    ALL_MODELS,
    CARGO_GANTRIES,
    COLLAR,
    COMM_MAST,
    CORE_MODELS,
    DECK_FRACTION,
    DEFAULT_GPU_LOCK,
    DOME_AXIS_DEG,
    DOME_FOOT_ABOVE_DECK_M,
    DOME_RADIUS_M,
    HANGAR,
    LANDING,
    LUNAR_REACTOR,
    LUNAR_ROVERS,
    MOON1_BODY,
    MOON1_SEED,
    PAD_COLLAR_DEPTH,
    PRESS_M,
    PROPELLANT_DEPOT,
    RADIATOR_BANKS,
    REGOLITH_PLANT,
    SEAT_M,
    SOLAR_TOWERS,
    SOUTH_PIER_TUBES,
    STREET_Y,
    TERMINAL_SOUTH_COLLAR_X,
    TERMINAL_SOUTH_MATING_Y,
    TERMINAL_X,
    TUBE_OVERLAP_M,
    TUBES_PER_GAP,
    ensure_g_tmp,
    gpu_lock,
)
from grading import distance, envelope, pad, soft_clamp
from review_batch_native import resolve_exe, resolve_scans


MOON1_RADIUS = 1800000.0

# Authentic Moon 1 lighting regimes verified in tools/tests/2026-11-14-spatioport-lunaire.txt
SUN_DAY = (-59.7664, 51.5299)           # Crisp lunar daylight, ~22 deg elevation
SUN_TERMINATOR = (11.4422, -3.3753)     # Harsh low-angle lunar terminator, dramatic shadows & beacons
SUN_GRAZING = (14.6717, -0.9522)        # Ultra-grazing dusk terminator
SUN_EXOLUNE = (-60.3977, 149.7088)      # Lit Exolune high in the lunar sky

# Strict per-model AAA contracts for Moon 1 Direction B.
MODEL_CONTRACTS = {
    "lunar_terminal": {
        "max_tris": 56000,
        "dx": (35.5, 36.1),
        "dy": (22.6, 23.2),
        "lo_z": (-0.05, 0.05),
        "hi_z": (10.6, 11.0),
        "need_walk": True,
        "need_wall": True,
        "need_props": True,
        "min_instances": 1,
    },
    "lunar_habitat": {
        "max_tris": 56000,
        "dx": (30.3, 30.9),
        "dy": (14.2, 14.8),
        "lo_z": (-0.05, 0.05),
        "hi_z": (8.4, 8.8),
        "need_walk": True,
        "need_wall": True,
        "need_props": True,
        "min_instances": 2,
    },
    "lunar_hangar": {
        "max_tris": 56000,
        "dx": (26.8, 27.5),
        "dy": (24.4, 25.0),
        "lo_z": (-0.05, 0.05),
        "hi_z": (11.5, 12.0),
        "need_walk": True,
        "need_wall": True,
        "need_props": True,
        "min_instances": 1,
    },
    "lunar_tube": {
        "max_tris": 36000,
        "dx": (13.95, 14.05),
        "dy": (3.85, 4.10),
        "lo_z": (-0.05, 0.05),
        "hi_z": (4.45, 4.70),
        "need_walk": True,
        "need_wall": True,
        "need_props": False,
        "min_instances": 13,
    },
    "lunar_landing_pad": {
        "max_tris": 40000,
        "dx": (39.7, 40.3),
        "dy": (37.5, 38.2),
        "lo_z": (-0.05, 0.05),
        "hi_z": (4.50, 4.62),
        "need_walk": True,
        "need_wall": True,
        "need_props": False,
        "min_instances": 3,
    },
    "civil_shuttle": {
        "max_tris": 60000,
        "dx": (15.5, 16.5),
        "dy": (7.0, 7.8),
        "lo_z": (-0.05, 0.05),
        "hi_z": (6.4, 7.0),
        "need_walk": False,  # City.cpp derives LOD0 contacts automatically for civil_shuttle
        "need_wall": False,
        "need_props": False,
        "min_instances": 3,
    },
    "lunar_greenhouse": {
        "max_tris": 56000,
        "dx": (29.5, 30.5),
        "dy": (13.5, 14.5),
        "lo_z": (-0.05, 0.05),
        "hi_z": (7.2, 8.0),
        "need_walk": True,
        "need_wall": True,
        "need_props": True,
        "min_instances": 1,
    },
    "lunar_biodome": {
        "max_tris": 58000,
        "dx": (27.4, 28.6),
        "dy": (27.4, 28.6),
        "lo_z": (-0.05, 0.05),
        "hi_z": (16.4, 17.6),
        "need_walk": True,
        "need_wall": True,
        "need_props": True,
        "min_instances": 1,
    },
    "lunar_hab_tower": {
        "max_tris": 56000,
        "dx": (22.4, 23.6),
        "dy": (17.4, 18.6),
        "lo_z": (-0.05, 0.05),
        "hi_z": (18.9, 20.1),
        "need_walk": True,
        "need_wall": True,
        "need_props": True,
        "min_instances": 2,
    },
    "lunar_control_tower": {
        "max_tris": 56000,
        "dx": (15.4, 16.6),
        "dy": (15.4, 16.6),
        "lo_z": (-0.05, 0.05),
        "hi_z": (27.4, 28.6),
        "need_walk": True,
        "need_wall": True,
        "need_props": True,
        "min_instances": 1,
    },
    "lunar_reactor": {
        "max_tris": 24000,
        "dx": (13.8, 15.2),
        "dy": (13.8, 15.2),
        "lo_z": (-0.05, 0.05),
        "hi_z": (14.4, 15.6),
        "need_walk": False,
        "need_wall": True,
        "need_props": False,
        "min_instances": 1,
    },
    "lunar_cargo_gantry": {
        "max_tris": 24000,
        "dx": (17.4, 18.6),
        "dy": (11.4, 12.6),
        "lo_z": (-0.05, 0.05),
        "hi_z": (14.9, 16.1),
        "need_walk": False,
        "need_wall": True,
        "need_props": False,
        "min_instances": 2,
    },
    "lunar_rover": {
        "max_tris": 18000,
        "dx": (6.2, 7.4),
        "dy": (2.7, 3.7),
        "lo_z": (-0.05, 0.05),
        "hi_z": (2.6, 3.4),
        "need_walk": False,
        "need_wall": True,
        "need_props": False,
        "min_instances": 4,
    },
    "solar_tower": {
        "max_tris": 14000,
        "dx": (3.5, 8.5),
        "dy": (3.5, 8.5),
        "lo_z": (-0.05, 0.05),
        "hi_z": (15.0, 21.0),
        "need_walk": False,
        "need_wall": True,
        "need_props": False,
        "min_instances": 8,
    },
    "radiator_array": {
        "max_tris": 12000,
        "dx": (9.5, 14.5),
        "dy": (2.0, 5.0),
        "lo_z": (-0.05, 0.05),
        "hi_z": (5.0, 8.0),
        "need_walk": False,
        "need_wall": True,
        "need_props": False,
        "min_instances": 6,
    },
    "comm_mast": {
        "max_tris": 18000,
        "dx": (6.0, 12.0),
        "dy": (6.0, 12.0),
        "lo_z": (-0.05, 0.05),
        "hi_z": (20.0, 28.0),
        "need_walk": False,
        "need_wall": True,
        "need_props": False,
        "min_instances": 1,
    },
    "propellant_depot": {
        "max_tris": 22000,
        "dx": (15.0, 21.0),
        "dy": (11.5, 17.0),
        "lo_z": (-0.05, 0.05),
        "hi_z": (7.5, 11.5),
        "need_walk": False,
        "need_wall": True,
        "need_props": False,
        "min_instances": 1,
    },
    "regolith_plant": {
        "max_tris": 24000,
        "dx": (17.0, 23.0),
        "dy": (9.5, 15.0),
        "lo_z": (-0.05, 0.05),
        "hi_z": (6.5, 10.5),
        "need_walk": False,
        "need_wall": True,
        "need_props": False,
        "min_instances": 1,
    },
    "lunar_beacon": {
        "max_tris": 3500,
        "dx": (0.7, 1.8),
        "dy": (0.7, 1.8),
        "lo_z": (-0.05, 0.05),
        "hi_z": (2.2, 3.6),
        "need_walk": False,
        "need_wall": True,
        "need_props": False,
        "min_instances": 16,
    },
}


def moon1_geographical(lat: float, lon: float, x: float, y: float) -> tuple[float, float]:
    """Convert local Moon 1 site metres (east x, north y) around (lat, lon) to Moon 1 (lat, lon) degrees."""
    a, b = math.radians(lat), math.radians(lon)
    up = np.array([math.cos(a) * math.cos(b), math.sin(a), math.cos(a) * math.sin(b)], dtype="f8")
    east = np.array([-math.sin(b), 0.0, math.cos(b)], dtype="f8")
    north = np.array([-math.sin(a) * math.cos(b), math.cos(a), -math.sin(a) * math.sin(b)], dtype="f8")
    p = up * MOON1_RADIUS + east * x + north * y
    p /= np.linalg.norm(p)
    return math.degrees(math.asin(float(np.clip(p[1], -1.0, 1.0)))), math.degrees(math.atan2(float(p[2]), float(p[0])))


class LunarBankContext:
    """Moon 1 terrain heightfield, CITYPAD2 earthworks, and layout context (supports BEFORE & AFTER banks)."""

    def __init__(self, bank: Path):
        self.bank = Path(bank).resolve()
        self.layout = json.loads((self.bank / "layout.json").read_text(encoding="utf8"))
        self.library = json.loads((self.bank / "library.json").read_text(encoding="utf8"))
        self.materials = json.loads((self.bank / "materials.json").read_text(encoding="utf8"))
        body = self.layout.get("body") or MOON1_BODY
        self.anchor = self.layout.get("anchor") or [float(body["latitude"]), float(body["longitude"])]
        terrain_path = Path(self.layout["terrain_source"])
        data = terrain_path.read_bytes()
        if self.layout.get("terrain_sha256") and hashlib.sha256(data).hexdigest() != self.layout["terrain_sha256"]:
            raise ValueError(f"Terrain hash mismatch for {terrain_path}")
        magic, side, seed, lat, lon, step = struct.unpack_from("<8s2I3d", data)
        if magic != b"CITYGRD1" or seed != MOON1_SEED or not np.allclose([lat, lon], self.anchor, atol=1e-5):
            raise ValueError(f"Incompatible Moon 1 terrain export: {terrain_path}")
        self.terrain_path = terrain_path
        self.cell = step
        self.heights = np.frombuffer(data, "<f4", offset=40).reshape(side, side)

        raw = (self.bank / "grading.bin").read_bytes()
        tag, count, _, _, knee, rounding, *_ = struct.unpack_from("<8s2I6f", raw)
        if tag != b"CITYPAD2" or abs(knee - 1.5) > 1e-4 or abs(rounding - 2.0) > 1e-4:
            raise ValueError(f"Incompatible grading.bin in {self.bank}")
        self.pads = [
            pad(cx, cy, yaw, a, b, h, r, talus)
            for cx, cy, yaw, talus, a, b, r, h in np.frombuffer(
                raw, "<f4", count * 8, 40
            ).reshape(-1, 8).astype(float)
        ]

    def instances_of(self, model_id: str) -> list[dict]:
        return [p for p in self.layout["instances"] if p["id"] == model_id]

    def ground_world(self, x: float, y: float) -> float:
        gx = x / self.cell + len(self.heights) // 2
        gy = y / self.cell + len(self.heights) // 2
        i, j = int(math.floor(gx)), int(math.floor(gy))
        if i < 0 or j < 0 or max(i, j) >= len(self.heights) - 1:
            raise ValueError(f"Point ({x:.1f}, {y:.1f}) outside Moon 1 terrain export")
        u, v = gx - i, gy - j
        h = (
            self.heights[j, i] * (1 - u) * (1 - v)
            + self.heights[j, i + 1] * u * (1 - v)
            + self.heights[j + 1, i] * (1 - u) * v
            + self.heights[j + 1, i + 1] * u * v
        )
        for p in self.pads:
            cx, cy, _, _, a, b, _, level, talus = p
            r = math.hypot(a, b) + 60.0
            if cx - r <= x <= cx + r and cy - r <= y <= cy + r:
                h = level + float(soft_clamp(h - level, envelope(distance(p, x, y), talus)))
        return float(h)


def local_to_world(inst: dict, lx: float, ly: float, lz: float) -> tuple[float, float, float]:
    x, y, z = inst["position"]
    yaw = float(inst["yaw"])
    c, s = math.cos(yaw), math.sin(yaw)
    return (x + lx * c - ly * s, y + lx * s + ly * c, z + lz)


def _concourse(layout: dict) -> tuple[list[dict], set[int]]:
    """Resolve scene indices before the runtime splits tees and bends from straight tubes."""
    instances = layout["instances"]
    campus = {i for i, p in enumerate(instances) if p.get("district") == "campus"}
    network = layout.get("concourse", {})
    routes = network.get("routes", [])
    joints = set()
    for joint in network.get("joints", []):
        i = joint["index"]
        if (type(i) is not int or not 0 <= i < len(instances)
                or instances[i]["id"] != "lunar_tube" or i in joints
                or joint["kind"] not in ("tee", "bend") or not math.isfinite(joint["angle"])):
            raise ValueError(f"Invalid concourse joint: {joint}")
        joints.add(i)

    names = set()
    neighbours: dict[int, set[int]] = {}
    for route in routes:
        name, nodes = route["name"], route["nodes"]
        if not name or not name.isascii() or not name.isprintable() or name in names:
            raise ValueError(f"Invalid or duplicate concourse route name: {name!r}")
        names.add(name)
        if len(nodes) < 2 or any(type(i) is not int or not 0 <= i < len(instances) for i in nodes):
            raise ValueError(f"{name}: invalid concourse scene indices {nodes}")
        for a, b in zip(nodes, nodes[1:]):
            if a == b:
                raise ValueError(f"{name}: zero length link at instance {a}")
            neighbours.setdefault(a, set()).add(b)
            neighbours.setdefault(b, set()).add(a)
    missing = campus.difference(neighbours)
    if missing:
        raise ValueError(f"Campus instances without a walking route: {sorted(missing)}")
    # Reachability is independent of route order. A detached loop is not a connection.
    reached = set(neighbours).difference(campus)
    pending = list(reached)
    while pending:
        for i in neighbours[pending.pop()] - reached:
            reached.add(i)
            pending.append(i)
    if campus - reached:
        raise ValueError(f"Campus disconnected from the original street: {sorted(campus - reached)}")
    return routes, joints


def audit_lunar_bank(bank: Path, reduced: bool = False) -> dict:
    """Strictly verify all models, 5 LODs, bounds, collar continuity, shuttle seating, ground level, doors & textures."""
    ctx = LunarBankContext(bank)
    library = ctx.library
    materials = ctx.materials
    layout = ctx.layout
    by_id = {m["id"]: m for m in library["models"]}
    inst_counts: dict[str, int] = {}
    for inst in layout["instances"]:
        inst_counts[inst["id"]] = inst_counts.get(inst["id"], 0) + 1

    errors: list[str] = []
    expected_ids = CORE_MODELS if reduced else ALL_MODELS
    report = {
        "bank": str(bank),
        "reduced": reduced,
        "body": layout.get("body"),
        "total_instances": len(layout["instances"]),
        "earthwork_pads": len(ctx.pads),
        "models": {},
        "collar_seams": [],
        "shuttle_seating": [],
        "textures": {},
        "doors_count": library.get("doors_count", 0),
        "errors": errors,
    }

    # 1. Anchor & body check
    body = layout.get("body") or {}
    if (
        body.get("id") != "moon-1"
        or abs(float(body.get("latitude", 0)) - MOON1_BODY["latitude"]) > 1e-6
        or abs(float(body.get("longitude", 0)) - MOON1_BODY["longitude"]) > 1e-6
    ):
        errors.append(f"Moon 1 anchor mismatch: {body}")

    # 2. Binary texture & atlas integrity (zero missing textures or out-of-range layer indices)
    tex_layers = int(materials.get("layers", 0))
    atlas_layers = int((materials.get("atlases") or {}).get("layers", 0))
    for k in range(3):
        tbin = bank / f"texture{k}.bin"
        abin = bank / f"atlas{k}.bin"
        if not tbin.is_file() or tbin.read_bytes()[:8] != b"CITYTEX1":
            errors.append(f"Missing or invalid {tbin.name}")
        if not abin.is_file() or abin.read_bytes()[:8] != b"CITYATL1":
            errors.append(f"Missing or invalid {abin.name}")
    for idx, mat in enumerate(materials.get("materials", [])):
        layer = int(round(mat["texture"][0]))
        lm_layer = int(round(mat["texture"][2]))
        flag = mat["texture"][3]
        if flag < -0.5:
            if not (0 <= layer < atlas_layers):
                errors.append(f"Material[{idx}] {mat['name']}: atlas layer {layer} out of [0, {atlas_layers})")
        else:
            if not (0 <= layer < tex_layers):
                errors.append(f"Material[{idx}] {mat['name']}: texture layer {layer} out of [0, {tex_layers})")
        if lm_layer and not (0 <= lm_layer < tex_layers):
            errors.append(f"Material[{idx}] {mat['name']}: lightmap layer {lm_layer} out of [0, {tex_layers})")
    report["textures"] = {
        "texture_layers": tex_layers,
        "atlas_layers": atlas_layers,
        "material_slots": len(materials.get("materials", [])),
    }

    # 3. Interactive CITYDOR1 doors check
    doors_bin = bank / "doors.bin"
    if not doors_bin.is_file():
        errors.append("Missing doors.bin (CITYDOR1 interactive airlock doors)")
    else:
        raw_d = doors_bin.read_bytes()
        magic, ver, count = struct.unpack_from("<8s2I", raw_d)
        if magic != b"CITYDOR1" or ver != 1 or count != report["doors_count"]:
            errors.append(f"Invalid doors.bin header: magic={magic!r} ver={ver} count={count} vs {report['doors_count']}")
        expected_min_doors = 12 if reduced else 22
        if count < expected_min_doors:
            errors.append(f"Expected >= {expected_min_doors} CITYDOR1 interactive doors, got {count}")

    # 3b. domes.json manifest verification (Pad 0 pressurized boarding pad + Pads 1 & 2)
    domes_path = bank / "domes.json"
    pads = ctx.instances_of("lunar_landing_pad")
    if not domes_path.is_file():
        errors.append("Missing domes.json (automated clamshell pad domes manifest)")
    else:
        domes_doc = json.loads(domes_path.read_text(encoding="utf8"))
        if not isinstance(domes_doc, list) or len(domes_doc) != len(pads) or len(domes_doc) > 4:
            errors.append(f"Invalid domes.json count: {len(domes_doc) if isinstance(domes_doc, list) else type(domes_doc).__name__} vs {len(pads)} pads (max 4)")
        else:
            plo_d, phi_d = by_id["lunar_landing_pad"]["bounds_z_up"]
            report["domes"] = domes_doc
            for di, dm in enumerate(domes_doc):
                pd = min(pads, key=lambda p: math.hypot(p["position"][0] - float(dm["x"]), p["position"][1] - float(dm["y"])))
                dxy = math.hypot(pd["position"][0] - float(dm["x"]), pd["position"][1] - float(dm["y"]))
                deck_exp = pd["position"][2] + plo_d[2] + (phi_d[2] - plo_d[2]) * DECK_FRACTION
                dz = abs(float(dm["deck_z"]) - deck_exp)
                if dxy > 0.02 or dz > 0.02:
                    errors.append(f"domes.json[{di}] ({dm.get('name')}): pad mismatch dxy={dxy:.3f}m dz={dz:.3f}m")
                if abs(float(dm.get("radius", 0)) - DOME_RADIUS_M) > 0.02:
                    errors.append(f"domes.json[{di}]: radius {dm.get('radius')} != {DOME_RADIUS_M}")
                if abs(float(dm.get("foot_above_deck", DOME_FOOT_ABOVE_DECK_M)) - DOME_FOOT_ABOVE_DECK_M) > 0.02:
                    errors.append(f"domes.json[{di}]: foot_above_deck {dm.get('foot_above_deck')} != {DOME_FOOT_ABOVE_DECK_M}")
                yaw = math.degrees(pd["yaw"])
                if (abs(float(dm.get("axis_deg", 0)) - (DOME_AXIS_DEG + yaw - 90)) > 0.1 or
                        abs(float(dm.get("pad_yaw_deg", 90)) - yaw) > 0.1):
                    errors.append(f"domes.json[{di}]: hinge or console does not follow deck yaw {yaw}")
                if int(dm.get("initial_open", -1)) not in (0, 1):
                    errors.append(f"domes.json[{di}]: initial_open must be 0 or 1, got {dm.get('initial_open')}")

    # 4. Per-model LODs, budgets, bounds, collision, props, instance counts
    for mid in expected_ids:
        contract = MODEL_CONTRACTS[mid]
        m = by_id.get(mid)
        if not m:
            errors.append(f"Missing model in library.json: {mid}")
            continue
        lo, hi = m["bounds_z_up"]
        dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
        tris = [lvl["triangles"] for lvl in m["levels"]]
        if len(tris) != 5:
            errors.append(f"{mid}: expected 5 LODs, got {len(tris)}")
        if tris and tris[0] > contract["max_tris"]:
            errors.append(f"{mid}: LOD0={tris[0]} exceeds {contract['max_tris']} budget")
        if not (contract["dx"][0] <= dx <= contract["dx"][1]):
            errors.append(f"{mid}: width dx={dx:.3f} m outside {contract['dx']}")
        if not (contract["dy"][0] <= dy <= contract["dy"][1]):
            errors.append(f"{mid}: depth dy={dy:.3f} m outside {contract['dy']}")
        if not (contract["lo_z"][0] <= lo[2] <= contract["lo_z"][1]):
            errors.append(f"{mid}: lo[2]={lo[2]:.3f} m outside {contract['lo_z']}")
        if not (contract["hi_z"][0] <= hi[2] <= contract["hi_z"][1]):
            errors.append(f"{mid}: hi[2]={hi[2]:.3f} m outside {contract['hi_z']}")
        if contract["need_walk"] and m.get("walk_triangles", 0) <= 0:
            errors.append(f"{mid}: missing walk_triangles collision mesh")
        if contract["need_wall"] and m.get("wall_triangles", 0) <= 0:
            errors.append(f"{mid}: missing wall_triangles collision mesh")
        if contract["need_props"] and m.get("prop_instances", 0) <= 0:
            errors.append(f"{mid}: expected furnished prop_instances > 0")
        min_inst = contract["min_instances"]
        if mid == "lunar_tube" and not reduced:
            min_inst = 19  # 7 E-W gaps x 2 tubes + 5 South Boarding Pier tubes
        if inst_counts.get(mid, 0) < min_inst:
            errors.append(f"{mid}: expected >= {min_inst} instances, got {inst_counts.get(mid, 0)}")

        report["models"][mid] = {
            "instances": inst_counts.get(mid, 0),
            "levels": tris,
            "size_m": [round(dx, 3), round(dy, 3), round(dz, 3)],
            "bounds_z_up": [[round(v, 4) for v in lo], [round(v, 4) for v in hi]],
            "walk_triangles": m.get("walk_triangles", 0),
            "wall_triangles": m.get("wall_triangles", 0),
            "prop_instances": m.get("prop_instances", 0),
            "source_sha256": m["source_sha256"],
        }

    try:
        routes, joints = _concourse(layout)
        report["concourse"] = {
            "routes": [r["name"] for r in routes],
            "links": sum(len(r["nodes"]) - 1 for r in routes),
            "junctions": len(joints),
        }
    except ValueError as exc:
        errors.append(str(exc))

    # 5. Only the original street and pier follow the two fixed compass axes.
    original = [p for p in layout["instances"] if p.get("district") != "campus"]
    street_blds = sorted(
        [p for p in original if p["id"] in COLLAR],
        key=lambda p: p["position"][0],
    )
    all_tubes = [p for p in original if p["id"] == "lunar_tube"]
    ew_tubes = sorted([t for t in all_tubes if abs(float(t["yaw"])) < 0.2], key=lambda p: p["position"][0])
    ns_tubes = sorted([t for t in all_tubes if abs(abs(float(t["yaw"])) - math.pi / 2.0) < 0.2], key=lambda p: -p["position"][1])
    if street_blds and ew_tubes and "lunar_tube" in by_id:
        tlo, thi = by_id["lunar_tube"]["bounds_z_up"]
        base_z_ref = street_blds[0]["position"][2] + by_id[street_blds[0]["id"]]["bounds_z_up"][0][2]
        for b in street_blds:
            cy, _ = COLLAR[b["id"]]
            if abs(b["position"][1] + cy - STREET_Y) > 0.015:
                errors.append(f"Collar Y misaligned for {b['id']} at x={b['position'][0]:.2f}: {b['position'][1] + cy:.3f} != {STREET_Y}")
            bz = b["position"][2] + by_id[b["id"]]["bounds_z_up"][0][2]
            if abs(bz - base_z_ref) > 0.015:
                errors.append(f"Street Z mismatch for {b['id']}: {bz:.3f} vs {base_z_ref:.3f}")
        for ti, tb in enumerate(ew_tubes):
            if abs(tb["position"][1] - STREET_Y) > 0.015:
                errors.append(f"E-W Tube[{ti}] Y misaligned: {tb['position'][1]:.3f} != {STREET_Y}")
            tz = tb["position"][2] + tlo[2]
            if abs(tz - base_z_ref) > 0.015:
                errors.append(f"E-W Tube[{ti}] Z mismatch: {tz:.3f} vs {base_z_ref:.3f}")
        expected_gaps = len(street_blds) - 1
        if len(ew_tubes) != expected_gaps * TUBES_PER_GAP:
            errors.append(f"Expected {expected_gaps * TUBES_PER_GAP} E-W tubes for {len(street_blds)} street buildings, got {len(ew_tubes)}")
        else:
            for g in range(expected_gaps):
                left, right = street_blds[g], street_blds[g + 1]
                t0, t1 = ew_tubes[2 * g], ew_tubes[2 * g + 1]
                llo, lhi = by_id[left["id"]]["bounds_z_up"]
                rlo, rhi = by_id[right["id"]]["bounds_z_up"]
                left_collar_x = left["position"][0] + lhi[0] - COLLAR[left["id"]][1]
                right_collar_x = right["position"][0] + rlo[0] + COLLAR[right["id"]][1]
                t0_west = t0["position"][0] + tlo[0]
                t0_east = t0["position"][0] + thi[0]
                t1_west = t1["position"][0] + tlo[0]
                t1_east = t1["position"][0] + thi[0]
                pen_l = left_collar_x - t0_west
                pen_r = t1_east - right_collar_x
                ov = t0_east - t1_west
                seam_ok = (
                    abs(pen_l - PRESS_M) <= 0.02
                    and abs(pen_r - PRESS_M) <= 0.02
                    and abs(ov - TUBE_OVERLAP_M) <= 0.02
                )
                report["collar_seams"].append(
                    {
                        "gap": f"{left['id']} -> {right['id']}",
                        "left_penetration_m": round(pen_l, 4),
                        "tube_overlap_m": round(ov, 4),
                        "right_penetration_m": round(pen_r, 4),
                        "passed": seam_ok,
                    }
                )
                if not seam_ok:
                    errors.append(
                        f"Collar seam mismatch {left['id']}->{right['id']}: pen_l={pen_l:.3f} ov={ov:.3f} pen_r={pen_r:.3f}"
                    )

        # 5b. South Covered Boarding Pier: lunar_terminal -Y collar -> SOUTH_PIER_TUBES rotated tubes -> Pad 0 +X collar
        terms = ctx.instances_of("lunar_terminal")
        if terms and pads and ns_tubes:
            term = terms[0]
            pier_x_exp = term["position"][0] + TERMINAL_SOUTH_COLLAR_X
            pad0 = min(pads, key=lambda p: math.hypot(p["position"][0] - pier_x_exp, p["position"][1] - (term["position"][1] - 95.0)))
            plo_p, phi_p = by_id["lunar_landing_pad"]["bounds_z_up"]
            gates = layout.get("concourse", {}).get("gates")
            expected = len(gates[0]) - 1 if gates else SOUTH_PIER_TUBES
            if len(ns_tubes) != expected:
                errors.append(f"Expected {expected} South Boarding Pier tubes, got {len(ns_tubes)}")
            if gates:
                if len(gates) != len(pads):
                    errors.append("Missing boarding gate")
                for gate, landing in zip(gates, pads):
                    run = layout["instances"][gate[-2]]
                    a = landing["yaw"]
                    seat = phi_p[0] - PAD_COLLAR_DEPTH - PRESS_M + thi[0]
                    target = local_to_world(landing, seat, 0., 0.)
                    if (layout["instances"][gate[-1]] != landing or run["id"] != "lunar_tube"
                            or math.dist(target, run["position"]) > .01 or math.cos(run["yaw"] - a) < .99999):
                        errors.append(f"Invalid deck connection at {gate[-1]}")
            for ti, tb in enumerate(ns_tubes):
                if abs(tb["position"][0] - pier_x_exp) > 0.015:
                    errors.append(f"South Pier Tube[{ti}] X misaligned: {tb['position'][0]:.3f} != {pier_x_exp:.3f}")
                tz = tb["position"][2] + tlo[2]
                if abs(tz - base_z_ref) > 0.015:
                    errors.append(f"South Pier Tube[{ti}] Z mismatch: {tz:.3f} vs {base_z_ref:.3f}")
            pad0_z = pad0["position"][2] + plo_p[2]
            if abs(pad0_z - base_z_ref) > 0.015:
                errors.append(f"Pad 0 base Z mismatch with street_level: {pad0_z:.3f} vs {base_z_ref:.3f}")
            term_south_collar_y = term["position"][1] + TERMINAL_SOUTH_MATING_Y
            pad0_north_collar_y = pad0["position"][1] + phi_p[0] - PAD_COLLAR_DEPTH
            t_first_north = ns_tubes[0]["position"][1] + thi[0]
            t_last_south = ns_tubes[-1]["position"][1] + tlo[0]
            pen_term = t_first_north - term_south_collar_y
            pen_pad0 = pad0_north_collar_y - t_last_south
            pier_overlaps = [
                round((ns_tubes[k + 1]["position"][1] + thi[0]) - (ns_tubes[k]["position"][1] + tlo[0]), 4)
                for k in range(len(ns_tubes) - 1)
            ]
            pier_ok = (
                abs(pen_term - PRESS_M) <= 0.02
                and abs(pen_pad0 - PRESS_M) <= 0.02
                and all(abs(ov - TUBE_OVERLAP_M) <= 0.02 for ov in pier_overlaps)
                and abs(pad0_z - base_z_ref) <= 0.015
            )
            report["collar_seams"].append(
                {
                    "gap": "lunar_terminal (-Y) -> Pad 0 (+X) South Boarding Pier",
                    "terminal_penetration_m": round(pen_term, 4),
                    "pier_overlaps_m": pier_overlaps,
                    "pad0_penetration_m": round(pen_pad0, 4),
                    "passed": pier_ok,
                }
            )
            if not pier_ok:
                errors.append(
                    f"South Boarding Pier seam mismatch: pen_term={pen_term:.3f} pen_pad0={pen_pad0:.3f} overlaps={pier_overlaps}"
                )
        elif not ns_tubes:
            errors.append("Missing South Covered Boarding Pier tubes connecting lunar_terminal to Domed Pad 0")

    # 6. Exact civil_shuttle seating on lunar_landing_pad
    pads = ctx.instances_of("lunar_landing_pad")
    shuttles = ctx.instances_of("civil_shuttle")
    if pads and shuttles and "lunar_landing_pad" in by_id and "civil_shuttle" in by_id:
        plo, phi = by_id["lunar_landing_pad"]["bounds_z_up"]
        slo, _ = by_id["civil_shuttle"]["bounds_z_up"]
        for pi, pd in enumerate(pads):
            sh = min(shuttles, key=lambda s: math.hypot(s["position"][0] - pd["position"][0], s["position"][1] - pd["position"][1]))
            dxy = math.hypot(sh["position"][0] - pd["position"][0], sh["position"][1] - pd["position"][1])
            deck_z = pd["position"][2] + plo[2] + (phi[2] - plo[2]) * DECK_FRACTION
            sh_bot = sh["position"][2] + slo[2]
            dz_err = sh_bot - deck_z
            ok = dxy <= 0.02 and abs(dz_err) <= 0.015
            report["shuttle_seating"].append(
                {
                    "pad_index": pi,
                    "pad_xy": [round(pd["position"][0], 2), round(pd["position"][1], 2)],
                    "deck_local_z_m": round((phi[2] - plo[2]) * DECK_FRACTION, 4),
                    "xy_offset_m": round(dxy, 4),
                    "z_error_m": round(dz_err, 4),
                    "passed": ok,
                }
            )
            if not ok:
                errors.append(f"Pad {pi} shuttle seating error: dxy={dxy:.3f} m, dz={dz_err:+.4f} m")

    # 7. Ground level check for EVERY placed instance on Moon 1 (zero floating structures!)
    max_ground_err = 0.0
    for inst in layout["instances"]:
        mid = inst["id"]
        if mid in ("civil_shuttle", "lunar_tube") or mid not in by_id:
            continue
        lo, hi = by_id[mid]["bounds_z_up"]
        c, s = math.cos(inst["yaw"]), math.sin(inst["yaw"])
        base = inst["position"][2] + lo[2] - SEAT_M
        for u in (lo[0], 0.0, hi[0]):
            for v in (lo[1], 0.0, hi[1]):
                if mid in ("lunar_landing_pad", "solar_tower", "comm_mast", "lunar_beacon") and (u and v):
                    continue
                wx = inst["position"][0] + u * c - v * s
                wy = inst["position"][1] + u * s + v * c
                err = abs(ctx.ground_world(wx, wy) - base)
                max_ground_err = max(max_ground_err, err)
                if err > 0.06:
                    errors.append(f"Floating/buried {mid} at ({wx:.1f}, {wy:.1f}): ground delta={err:.3f} m")
    report["max_ground_error_m"] = round(max_ground_err, 4)

    report["passed"] = len(errors) == 0
    return report


def _sample_walk_points(points: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    walk = [points[0]]
    for a, b in zip(points, points[1:]):
        n = max(1, math.ceil(math.dist(a, b) / 3.5))
        for k in range(1, n + 1):
            walk.append(tuple(x + (y - x) * k / n for x, y in zip(a, b)))
    return walk


def _in_frame(source: dict, target: dict, pt: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = pt
    c, s = math.cos(source["yaw"]), math.sin(source["yaw"])
    dx, dy, dz = (a - b for a, b in zip(source["position"], target["position"]))
    u, v = dx + c * x - s * y, dy + s * x + c * y
    c, s = math.cos(target["yaw"]), math.sin(target["yaw"])
    return c * u + s * v, c * v - s * u, dz + z


def _campus_walks(layout: dict, routes: list[dict], terminal: dict):
    """Turn each link into one SITE route. The native walker probes both directions."""
    stations = layout["instances"]
    # Walk inside both single-ended modules without crossing the garden pond or tower core.
    stops = {"lunar_biodome": 10.5, "lunar_control_tower": -3.8}
    for route in routes:
        name = route["name"].replace(" ", "_")
        nodes = route["nodes"]
        points = []
        for i in nodes:
            p = stations[i]
            local = (stops.get(p["id"], 0.0), 0.0, 0.76)
            # Use each placement's own yaw and elevation, including at a change of heading.
            points.append(_in_frame(p, terminal, local))
        for j, (a, b) in enumerate(zip(nodes, nodes[1:])):
            yield f"campus_{name}_{a}_{b}", _sample_walk_points(points[j:j + 2])


def run_lunar_walk_audit(bank: Path, out_path: Path | None = None, reduced: bool = False) -> dict:
    """Run production C++ CPU walking & interactive CITYDOR1 door checks on Moon 1 (g=1.62 m/s^2)."""
    ctx = LunarBankContext(bank)
    layout = ctx.layout
    concourse_routes, joints = _concourse(layout)
    overrides = json.loads((bank / "overrides.json").read_text(encoding="utf8"))
    pads = ctx.instances_of("lunar_landing_pad")
    if len(pads) > 1 and not layout.get("concourse", {}).get("gates"):
        # ConnectPadPiers also replaces the second tube from the terminal
        # with the junction for the remote pads, independently of the campus.
        pier = sorted(
            (i for i, p in enumerate(layout["instances"])
             if p["id"] == "lunar_tube" and p.get("district") != "campus"
             and abs(p["yaw"] - pads[0]["yaw"]) < 0.01),
            key=lambda i: -layout["instances"][i]["position"][1],
        )
        if len(pier) >= 3:
            joints.add(pier[1])

    # Stage A: Per-model authored walk_spec.json (collision byte-match + barriers + door_checks + routes)
    model_lines = []
    col_hashes: dict[str, str] = {}
    authored_models: list[str] = []
    for mid, mpath_str in overrides.items():
        mdir = Path(mpath_str).parent
        ws_path = mdir / "walk_spec.json"
        smeta_path = mdir / "source.json"
        if not ws_path.is_file() or not smeta_path.is_file():
            continue
        smeta = json.loads(smeta_path.read_text(encoding="utf8"))
        if not smeta.get("collision"):
            continue
        col_path = Path(smeta["collision"])
        col_raw = col_path.read_bytes()
        col_sha = hashlib.sha256(col_raw).hexdigest()
        if smeta.get("collision_sha256") and col_sha != smeta["collision_sha256"]:
            raise ValueError(f"{mid}: collision hash mismatch at {col_path}")
        col_hashes[mid] = col_sha
        col = json.loads(col_raw.decode("utf8"))
        spec = json.loads(ws_path.read_text(encoding="utf8"))
        if "instances" in spec:
            raise ValueError(f"{mid}: walk_spec.json must omit 'instances'")

        # The probe numbers placements per runtime model. Converted junctions have
        # open side walls and are exercised in SITE, not as closed straight tubes.
        insts = [p for i, p in enumerate(layout["instances"]) if p["id"] == mid and i not in joints]
        if not insts:
            continue
        authored_models.append(mid)
        model_lines.append(f"MODEL {mid}")
        for key in ("walk_triangles", "wall_triangles"):
            tris = col.get(key, [])
            model_lines.append(str(len(tris)))
            for tri in tris:
                model_lines.append(" ".join(str(c) for pt in tri for c in pt))

        barriers = spec.get("barriers", [])
        model_lines.append(f"BARRIERS {len(barriers)}")
        for i, b in enumerate(barriers):
            bname = (b.get("name") or f"barrier_{i}").replace(" ", "_")
            f_pt, t_pt = b["from"], b["to"]
            model_lines.append(f"{bname} {f_pt[0]} {f_pt[1]} {f_pt[2]} {t_pt[0]} {t_pt[1]} {t_pt[2]}")

        door_checks = spec.get("door_checks", [])
        model_lines.append(f"DOORS {len(door_checks)}")
        for i, dc in enumerate(door_checks):
            dname = (dc.get("name") or f"door_{i}").replace(" ", "_")
            f_pt, t_pt = dc["from"], dc["to"]
            model_lines.append(f"{dname} {f_pt[0]} {f_pt[1]} {f_pt[2]} {t_pt[0]} {t_pt[1]} {t_pt[2]}")

        routes = spec.get("routes", [])
        if mid == "lunar_landing_pad":
            # Keep exact authored SAS + boarding ramp points, nudging only deck points inside R<9.5m around parked civil_shuttle.
            adjusted = []
            for rt in routes:
                pts = []
                for pt in rt["points"]:
                    r_xy = math.hypot(pt[0], pt[1])
                    if r_xy < 9.5 and pt[2] > 2.0:
                        if r_xy > 1e-3:
                            scale = 10.6 / r_xy
                            pts.append([round(pt[0] * scale, 3), round(pt[1] * scale, 3), round(pt[2], 3)])
                        elif pts:
                            ang = math.atan2(pts[-1][1], pts[-1][0])
                            pts.append([round(10.6 * math.cos(ang), 3), round(10.6 * math.sin(ang), 3), round(pt[2], 3)])
                        continue
                    pts.append(pt)
                adjusted.append({**rt, "points": pts})
            routes = adjusted
        model_lines.append(f"ROUTES {len(routes)}")
        for i, rt in enumerate(routes):
            rname = (rt.get("name") or f"route_{i}").replace(" ", "_")
            pts = _sample_walk_points([tuple(pt) for pt in rt["points"]])
            closed = rt.get("closed_doors", [])
            # Moon 1 has no Exolune access_lines, so prepend_access is always 0.
            model_lines.append(" ".join(map(str, [rname, len(pts), 0, len(closed), *closed])))
            for pt in pts:
                model_lines.append(f"{pt[0]} {pt[1]} {pt[2]}")

        # Include every occurrence of each authored model, even on repeated branches.
        model_lines.append(f"INSTANCES {len(insts)}")
        for idx in range(len(insts)):
            model_lines.append(f"{idx} 0.0 0.0 0")

    # Stage B: Cross-building SITE checks (E-W pressurized street + South Boarding Pier -> Domed Pad 0 deck)
    site_lines = []
    street_blds = sorted(
        [p for p in layout["instances"] if p["id"] in COLLAR and p.get("district") != "campus"],
        key=lambda p: p["position"][0],
    )
    if len(street_blds) >= 2:
        anchor_inst = street_blds[0]
        anchor_id = anchor_inst["id"]
        # Continuous E-W spine straight through every docking collar along Y = STREET_Y at Z = 0.76 m
        spine_pts = []
        for idx_b, b in enumerate(street_blds):
            bx_local_y = STREET_Y - b["position"][1]
            bid = b["id"]
            if bid == "lunar_terminal":
                pts_local = [(-15.5, bx_local_y, 0.76), (-13.0, bx_local_y, 0.64), (0.0, bx_local_y, 0.64), (13.0, bx_local_y, 0.64), (15.5, bx_local_y, 0.76)]
            elif bid == "lunar_biodome":
                pts_local = [(10.5, bx_local_y, 0.76), (12.8, bx_local_y, 0.76)]
            elif bid == "lunar_control_tower":
                pts_local = [(-6.8, bx_local_y, 0.76), (-3.8, bx_local_y, 0.76)]
            elif bid == "lunar_hab_tower":
                pts_local = [(-10.0, bx_local_y, 0.76), (0.0, bx_local_y, 0.76), (10.0, bx_local_y, 0.76)]
            elif idx_b == 0:
                pts_local = [(0.0, bx_local_y, 0.76), (11.5, bx_local_y, 0.76)]
            elif idx_b == len(street_blds) - 1:
                pts_local = [(-11.5, bx_local_y, 0.76), (0.0, bx_local_y, 0.76)]
            else:
                pts_local = [(-11.5, bx_local_y, 0.76), (0.0, bx_local_y, 0.76), (11.5, bx_local_y, 0.76)]
            for pt_l in pts_local:
                spine_pts.append(_in_frame(b, anchor_inst, pt_l))
        sampled_spine = _sample_walk_points(spine_pts)
        site_lines.extend(
            [
                f"SITE {anchor_id}",
                "BARRIERS 0",
                "DOORS 0",
                "ROUTES 1",
                f"pressurized_street_end_to_end {len(sampled_spine)} 0 0",
                *(" ".join(f"{v:.4f}" for v in pt) for pt in sampled_spine),
                "INSTANCES 1",
                f"{ctx.instances_of(anchor_id).index(anchor_inst)} 0 0 0",
            ]
        )

    # Route B2: Continuous shirtsleeve boarding walk from lunar_terminal concourse -> South Boarding Pier -> Pad 0 2-door SAS -> Domed Deck!
    terms = ctx.instances_of("lunar_terminal")
    if concourse_routes and (len(terms) != 1 or not pads):
        raise ValueError("Campus walk audit requires the original terminal and landing pier")
    if terms and pads:
        term = terms[0]
        pier_x_exp = term["position"][0] + TERMINAL_SOUTH_COLLAR_X
        pad0 = min(pads, key=lambda p: math.hypot(p["position"][0] - pier_x_exp, p["position"][1] - (term["position"][1] - 95.0)))
        pier_pts = [
            (0.2, 0.0, 0.64),
            (0.2, -4.58, 0.64),
            (0.2, -5.65, 0.64),
            (0.2, -6.40, 0.70),
            (0.2, -7.15, 0.76),
            (0.2, -7.55, 0.76),
            (0.2, -10.5, 0.76),
        ]
        # Pull Pad 0's exact authored +X collar -> 2-door SAS -> ramp -> deck waypoints from lunar_landing_pad/walk_spec.json
        pad_local_pts = None
        if "lunar_landing_pad" in overrides:
            pws_path = Path(overrides["lunar_landing_pad"]).parent / "walk_spec.json"
            if pws_path.is_file():
                pws = json.loads(pws_path.read_text(encoding="utf8"))
                for rt in pws.get("routes", []):
                    rpts = rt.get("points", [])
                    if rpts and any(p[0] > 18.0 and abs(p[1]) < 1.0 and abs(p[2] - 0.76) < 0.25 for p in rpts):
                        cleaned = []
                        for pt in rpts:
                            r_xy = math.hypot(pt[0], pt[1])
                            if r_xy < 9.5 and pt[2] > 2.0:
                                scale = 10.6 / max(r_xy, 1e-3)
                                cleaned.append((round(pt[0] * scale, 3), round(pt[1] * scale, 3), round(pt[2], 3)))
                            else:
                                cleaned.append(tuple(pt))
                        pad_local_pts = cleaned
                        break
        if pad_local_pts is None:
            pad_local_pts = [(19.4, 0.0, 0.76), (17.0, 0.0, 0.76), (14.5, 0.0, 0.76)]
        for pl in pad_local_pts:
            pier_pts.append(_in_frame(pad0, term, pl))
        # Use the terminal as a stable reference for all branches. In particular,
        # a tee's index in scene.bin is not its index among runtime tube models.
        walks = [("terminal_pier_to_pad0_dome_deck", _sample_walk_points(pier_pts))]
        walks.extend(_campus_walks(layout, concourse_routes, term))
        site_lines.extend(
            [
                "SITE lunar_terminal",
                "BARRIERS 0",
                "DOORS 0",
                f"ROUTES {len(walks)}",
            ]
        )
        for name, points in walks:
            site_lines.append(f"{name} {len(points)} 0 0")
            site_lines.extend(" ".join(f"{v:.4f}" for v in pt) for pt in points)
        site_lines.extend(["INSTANCES 1", "0 0 0 0"])

        # Pad deck barrier check across ALL pads (civil_shuttle hull & blast berm block movement)
        site_lines.extend(
            [
                "SITE lunar_landing_pad",
                "BARRIERS 2",
                "shuttle_hull 0.0 9.8 2.482 0.0 0.0 2.482",
                "berm_wall -11.5 0.0 2.482 -15.2 0.0 2.482",
                "DOORS 0",
                "ROUTES 0",
                f"INSTANCES {len(pads)}",
                *(f"{i} 0 0 0" for i in range(len(pads))),
            ]
        )

    tmp_dir = ensure_g_tmp()
    with tempfile.TemporaryDirectory(dir=str(tmp_dir)) as work:
        probe = compile_probe(Path(work))
        stage_a_report = {"passed": True, "models": []}
        if model_lines:
            res_a = subprocess.run(
                [str(probe), str(bank), str(ctx.terrain_path), "0"],
                input="\n".join(model_lines) + "\n",
                capture_output=True,
                text=True,
            )
            print("--- CPU Walk Stage A (authored walk_spec + CITYDOR1 doors) ---", flush=True)
            print(res_a.stdout, end="", flush=True)
            if res_a.stderr:
                print(res_a.stderr, end="", file=sys.stderr, flush=True)
            stage_a_report = parse_output(res_a.stdout, col_hashes)
            if res_a.returncode != 0:
                stage_a_report["passed"] = False

        stage_b_report = {"passed": True, "models": []}
        if site_lines:
            res_b = subprocess.run(
                [str(probe), str(bank), str(ctx.terrain_path), "0"],
                input="\n".join(site_lines) + "\n",
                capture_output=True,
                text=True,
            )
            print("--- CPU Walk Stage B (cross-building Moon 1 collars & pad ramps) ---", flush=True)
            print(res_b.stdout, end="", flush=True)
            if res_b.stderr:
                print(res_b.stderr, end="", file=sys.stderr, flush=True)
            stage_b_report = parse_output(res_b.stdout, {})
            if res_b.returncode != 0:
                stage_b_report["passed"] = False

    combined = {
        "bank": str(bank),
        "body": "moon-1",
        "authored_models": authored_models,
        "stage_a_models": stage_a_report,
        "stage_b_site": stage_b_report,
        "passed": bool(stage_a_report["passed"] and stage_b_report["passed"]),
    }
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(combined, indent=2) + "\n", encoding="utf8", newline="\n")
    return combined


def lunar_views(ctx: LunarBankContext) -> list[dict]:
    """Build 26 Moon 1 AAA v2 DX12 views (vertical skyline, 4-frame animated dome, 2-door EVA SAS, botanical flora & landmarks)."""
    term = ctx.instances_of("lunar_terminal")[0]
    street_z = float(term["position"][2])
    hab_list = sorted(ctx.instances_of("lunar_habitat"), key=lambda p: p["position"][0])
    hab_hero = hab_list[0]
    hangar = ctx.instances_of("lunar_hangar")[0]
    pad_list = sorted(ctx.instances_of("lunar_landing_pad"), key=lambda p: -p["position"][1])
    pad0 = pad_list[0]  # Domed pressurized passenger boarding pad docked to South Pier (highest Y, ~-179.5)
    gh_list = ctx.instances_of("lunar_greenhouse")
    bio_list = ctx.instances_of("lunar_biodome")
    habt_list = sorted(ctx.instances_of("lunar_hab_tower"), key=lambda p: p["position"][0])
    ctrl_list = ctx.instances_of("lunar_control_tower")
    reac_list = ctx.instances_of("lunar_reactor")
    gantry_list = sorted(ctx.instances_of("lunar_cargo_gantry"), key=lambda p: p["position"][0])

    views: list[dict] = []

    def add_look(name: str, cam_xyz, aim_xyz, sun, label: str, walk: bool = False, dome_open: float | None = None):
        cx, cy, cz = [float(v) for v in cam_xyz]
        tx, ty, tz = [float(v) for v in aim_xyz]
        g = ctx.ground_world(cx, cy)
        clearance = max(0.35, cz - g)
        horiz = max(0.25, math.hypot(tx - cx, ty - cy))
        pitch = math.degrees(math.atan2(cz - tz, horiz))
        heading = math.degrees(math.atan2(tx - cx, ty - cy))
        lat, lon = moon1_geographical(ctx.anchor[0], ctx.anchor[1], cx, cy)
        views.append(
            {
                "name": name,
                "label": label,
                "cam_xyz": [round(cx, 3), round(cy, 3), round(cz, 3)],
                "clearance": clearance,
                "lat": lat,
                "lon": lon,
                "pitch": pitch,
                "heading": heading,
                "sun": sun,
                "walk": walk,
                "dome_open": dome_open,
            }
        )

    # Sheet 1: Vertical Colony Skyline Overview (Day & Terminator, BEFORE vs AFTER — native domes.json: Pad 0 & 1 closed, Pad 2 open!)
    add_look(
        "01_overview_day",
        (150.0, -555.0, street_z + 78.0),
        (155.0, -175.0, street_z + 6.0),
        SUN_DAY,
        "Colonie lunaire AAA v2 · Skyline verticale (jour)",
    )
    add_look(
        "02_overview_terminator",
        (-85.0, -345.0, street_z + 42.0),
        (185.0, -135.0, street_z + 8.0),
        SUN_TERMINATOR,
        "Colonie lunaire AAA v2 · Terminateur rasant & balises",
    )
    add_look(
        "03_street_aerial",
        (125.0, -350.0, street_z + 135.0),
        (125.0, -90.0, street_z + 4.0),
        SUN_DAY,
        "Reseau pressurise · Epine E-O 388 m & jetee Pad 0",
    )
    add_look(
        "04_street_vertical_hero",
        (190.0, -295.0, street_z + 20.0),
        (140.0, -92.0, street_z + 10.0),
        SUN_DAY,
        "Skyline · Tour de controle 28 m, tours hab 19.5 m & Pad 0",
    )

    # Sheet 2: Automated Clamshell Pad Dome 4-Frame Animation Sequence + Pressurized Deck & Pier Seam
    p0x, p0y, p0z = [float(v) for v in pad0["position"]]
    dome_cam = (p0x - 28.0, p0y - 30.0, p0z + 15.5)
    dome_aim = (p0x, p0y + 4.0, p0z + 8.5)
    add_look("05_dome_00_closed", dome_cam, dome_aim, SUN_DAY, "Verriere Pad 0 · 0% fermee & pressurisee", dome_open=0.00)
    add_look("06_dome_35_venting", dome_cam, dome_aim, SUN_DAY, "Verriere Pad 0 · 35% depressurisation & ouverture", dome_open=0.35)
    add_look("07_dome_70_folding", dome_cam, dome_aim, SUN_DAY, "Verriere Pad 0 · 70% repliement des coques", dome_open=0.70)
    add_look("08_dome_100_open", dome_cam, dome_aim, SUN_DAY, "Verriere Pad 0 · 100% ouverte prete au decollage", dome_open=1.00)
    add_look(
        "09_dome_interior_deck",
        (p0x - 9.8, p0y - 6.8, p0z + 2.482 + 1.80),
        (p0x + 2.5, p0y + 4.5, p0z + 2.482 + 4.20),
        SUN_DAY,
        "Sous la verriere Pad 0 · Pont pressurise & navette AAA",
        dome_open=0.00,
    )
    add_look(
        "10_dome_pier_seam",
        (p0x + 15.5, p0y + 27.5, p0z + 7.2),
        (p0x, p0y + 14.0, p0z + 4.0),
        SUN_DAY,
        "Pad 0 · Jonction jetee couverte, parapet & pied de verriere",
        dome_open=0.00,
    )

    # Sheet 3: True 2-Door Pressurized EVA SAS Showcase across Colony
    add_look(
        "11_sas_terminal_ext",
        local_to_world(term, -10.5, 24.5, 4.8),
        local_to_world(term, 0.2, 8.5, 2.8),
        SUN_DAY,
        "Terminal · Sas EVA 2 portes nord (+Y) & rover",
        dome_open=0.0,
    )
    add_look(
        "12_sas_terminal_chamber",
        local_to_world(term, 1.05, 7.18, 0.64 + 1.55),
        local_to_world(term, -0.55, 9.25, 0.64 + 1.28),
        SUN_DAY,
        "Terminal · Interieur du sas EVA 2 portes (combinaisons)",
        dome_open=0.0,
    )
    add_look(
        "13_sas_habitat_chamber",
        local_to_world(hab_hero, -1.10, -2.85, 0.76 + 1.55),
        local_to_world(hab_hero, 1.15, -4.35, 0.76 + 1.25),
        SUN_DAY,
        "Habitat · Interieur du sas EVA 2 portes & bouteilles O2",
        dome_open=0.0,
    )
    add_look(
        "14_sas_hangar_control",
        local_to_world(hangar, 12.5, -1.5, 0.31 + 2.60),
        local_to_world(hangar, -7.5, 0.5, 0.31 + 3.20),
        SUN_TERMINATOR,
        "Hangar · Baie propre & salle de controle SAS 2 portes",
        dome_open=0.0,
    )
    ctrl_x = ctrl_list[0]["position"][0] if ctrl_list else 303.0
    ctrl_y = ctrl_list[0]["position"][1] if ctrl_list else STREET_Y
    ctrl_z = ctrl_list[0]["position"][2] if ctrl_list else street_z
    add_look(
        "15_sas_control_tower_ext",
        (ctrl_x - 24.0, ctrl_y - 34.0, ctrl_z + 14.5),
        (ctrl_x, ctrl_y, ctrl_z + 13.5),
        SUN_DAY,
        "Tour de controle 28 m · Silhouette, sas -Y & collier -X",
        dome_open=0.0,
    )
    add_look(
        "16_sas_pad_boarding",
        (p0x, p0y + 18.4, p0z + 0.76 + 1.58),
        (p0x, p0y + 13.8, p0z + 0.76 + 1.65),
        SUN_TERMINATOR,
        "Pad 0 · Sas d'embarquement 2 portes depuis la jetee",
        dome_open=0.0,
    )

    # Sheet 4: True AAA Botanical Flora Close-Ups (Biodome 17 m + Greenhouse Real 2K Flora)
    bio_x = bio_list[0]["position"][0] if bio_list else -63.5
    bio_y = bio_list[0]["position"][1] if bio_list else STREET_Y
    bio_z = bio_list[0]["position"][2] if bio_list else street_z
    add_look(
        "17_biodome_ext",
        (bio_x + 18.0, bio_y - 34.0, bio_z + 11.5),
        (bio_x, bio_y, bio_z + 7.5),
        SUN_DAY,
        "Grand Biodome 17 m · Coupole geodesique, sas -Y & rover",
        dome_open=0.0,
    )
    add_look(
        "18_biodome_l1_forest",
        (bio_x + 8.2, bio_y - 4.8, bio_z + 0.76 + 1.65),
        (bio_x - 2.5, bio_y + 2.5, bio_z + 0.76 + 2.40),
        SUN_DAY,
        "Biodome Niveau 1 · Foret multi-strates, bassin & flore 2K",
        dome_open=0.0,
    )
    add_look(
        "19_biodome_l2_skywalk",
        (bio_x - 8.2, bio_y - 4.5, bio_z + 4.90 + 1.65),
        (bio_x + 4.0, bio_y + 3.5, bio_z + 4.90 + 1.10),
        SUN_DAY,
        "Biodome Niveau 2 · Passerelle canopee sous la coupole",
        dome_open=0.0,
    )
    gh_x = gh_list[0]["position"][0] if gh_list else -9.9
    gh_y = gh_list[0]["position"][1] if gh_list else STREET_Y
    gh_z = gh_list[0]["position"][2] if gh_list else street_z
    add_look(
        "20_greenhouse_flora_close",
        (gh_x - 7.5, gh_y - 0.3, gh_z + 0.76 + 1.55),
        (gh_x + 8.5, gh_y + 0.5, gh_z + 0.76 + 1.25),
        SUN_DAY,
        "Serre lunaire v2 · Bacs hydroponiques vraie flore CC0 2K",
        dome_open=0.0,
    )

    # Sheet 5: Vertical Interiors & Colony Landmarks (Control Tower Cab, Hab Tower, Terminal v2, Reactor, Gantries/Rovers)
    add_look(
        "21_control_tower_cab",
        (ctrl_x + 2.2, ctrl_y + 2.0, ctrl_z + 18.00 + 1.72),
        (p0x, p0y, p0z + 6.0),
        SUN_DAY,
        "Tour de controle Niveau 4 (Z=18 m) · Vue 360 sur Pad 0 & hangar",
        dome_open=0.0,
    )
    ht_inst = habt_list[1] if len(habt_list) >= 2 else (habt_list[0] if habt_list else None)
    ht_x = ht_inst["position"][0] if ht_inst else 203.5
    ht_y = ht_inst["position"][1] if ht_inst else STREET_Y
    ht_z = ht_inst["position"][2] if ht_inst else street_z
    add_look(
        "22_hab_tower_ext",
        (ht_x + 15.0, ht_y - 30.0, ht_z + 10.5),
        (ht_x, ht_y, ht_z + 9.5),
        SUN_DAY,
        "Tour d'habitation 19.5 m · 3 niveaux & colliers de rue",
        dome_open=0.0,
    )
    add_look(
        "23_hab_tower_l3_lounge",
        (ht_x - 5.2, ht_y + 2.5, ht_z + 10.20 + 1.65),
        (ht_x + 4.5, ht_y - 2.8, ht_z + 10.20 + 1.40),
        SUN_DAY,
        "Tour d'habitation Niveau 3 · Sky-Lounge panoramique",
        dome_open=0.0,
    )
    add_look(
        "24_terminal_int_v2",
        local_to_world(term, 0.2, 4.5, 0.64 + 1.70),
        local_to_world(term, 0.2, -8.5, 0.64 + 1.85),
        SUN_TERMINATOR,
        "Terminal v2 · Hall, flore 2K & porte jetee Pad 0",
        dome_open=0.0,
    )
    re_x = reac_list[0]["position"][0] if reac_list else LUNAR_REACTOR[0]
    re_y = reac_list[0]["position"][1] if reac_list else LUNAR_REACTOR[1]
    re_z = reac_list[0]["position"][2] if reac_list else ctx.ground_world(re_x, re_y)
    add_look(
        "25_reactor_power_district",
        (re_x - 32.0, re_y - 36.0, re_z + 14.0),
        (re_x + 10.0, re_y + 2.0, re_z + 7.5),
        SUN_DAY,
        "Quartier energie · Reacteur 15 m, radiateurs & 8 tours solaires",
        dome_open=0.0,
    )
    ga_x = gantry_list[0]["position"][0] if gantry_list else CARGO_GANTRIES[0][0]
    ga_y = gantry_list[0]["position"][1] if gantry_list else CARGO_GANTRIES[0][1]
    ga_z = gantry_list[0]["position"][2] if gantry_list else ctx.ground_world(ga_x, ga_y)
    add_look(
        "26_gantries_rovers_apron",
        (ga_x - 24.0, ga_y - 28.0, ga_z + 10.5),
        (ga_x + 28.0, ga_y + 26.0, ga_z + 5.5),
        SUN_TERMINATOR,
        "Aire logistique · Portiques 15.5 m, rovers & hangar",
        dome_open=0.0,
    )

    return views


def format_route_line(v: dict) -> str:
    walk_tok = " marche" if v.get("walk") else ""
    slat, slon = v["sun"]
    return (
        f"{v['label']} | {v['clearance']:.3f} {v['lat']:.7f} {v['lon']:.7f} "
        f"{v['pitch']:.3f} {v['heading']:.3f} lune1{walk_tok} | {slat:.4f} {slon:.4f}"
    )


def capture_lunar_dx12(
    bank: Path,
    views: list[dict],
    out_dir: Path,
    exe: Path,
    size: str,
    lock_path: Path | None,
    owner: str,
    capture_frame: int = 24,
) -> dict[str, Path]:
    """Capture Moon 1 DX12 views silently via MYPLANETENGINE_CITY_MOON_ASSETS + MYPLANETENGINE_CAPTURE."""
    tmp_dir = ensure_g_tmp()
    out_dir.mkdir(parents=True, exist_ok=True)
    scans_dir = resolve_scans(None)
    route_lines = [format_route_line(v) for v in views]
    route_file = out_dir / "lunar-views.txt"
    route_file.write_text("\n".join(route_lines) + "\n", encoding="utf8", newline="\n")

    pngs: dict[str, Path] = {}
    for idx, v in enumerate(views, start=1):
        name = v["name"]
        bmp = out_dir / f"{name}.bmp"
        if bmp.exists():
            bmp.unlink()

        env = {k: val for k, val in os.environ.items() if not k.startswith("MYPLANETENGINE_")}
        env["TEMP"] = str(tmp_dir)
        env["TMP"] = str(tmp_dir)
        env.update(
            MYPLANETENGINE_CITY_MOON_ASSETS=str(bank),
            MYPLANETENGINE_SEED="99999",
            MYPLANETENGINE_FOLIAGE_ASSETS="__none__",
            MYPLANETENGINE_TESTS=str(route_file),
            MYPLANETENGINE_FIRST_TEST=str(idx),
            MYPLANETENGINE_CAPTURE=str(bmp),
            MYPLANETENGINE_CAPTURE_FRAME=str(capture_frame),
            MYPLANETENGINE_RESOLUTION=size,
            MYPLANETENGINE_FULLSCREEN="0",
            MYPLANETENGINE_VSYNC="0",
            MYPLANETENGINE_TAA="1",
            MYPLANETENGINE_VAISSEAU="libre",
            MYPLANETENGINE_NO_PLANTS="1",
            MYPLANETENGINE_SCANS=str(scans_dir),
            MYPLANETENGINE_TIME="0 0",
        )
        if v.get("dome_open") is not None:
            env["MYPLANETENGINE_DOME_OPEN"] = f"{float(v['dome_open']):.2f}"

        with gpu_lock(lock_path, owner=f"{owner}:{name}"):
            with (out_dir / f"{name}.log").open("w", encoding="utf8") as log:
                res = subprocess.run(
                    [str(exe)],
                    cwd=exe.parent,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    timeout=180,
                )
        if res.returncode != 0 or not bmp.is_file():
            raise RuntimeError(f"Moon 1 DX12 capture failed for {name} (rc={res.returncode}); inspect {out_dir / (name + '.log')}")

        im = Image.open(bmp).convert("RGB")
        arr = np.asarray(im, dtype="f4")
        if arr.std() < 0.8:
            raise ValueError(f"Blank/flat Moon 1 capture for {name} (std={arr.std():.3f})")
        png = bmp.with_suffix(".png")
        im.save(png)
        pngs[name] = png
        print(f"  [{idx:02d}/{len(views):02d}] captured {name} (mean={arr.mean():.1f}, std={arr.std():.1f})", flush=True)

    return pngs


def build_contact_sheets(
    before_pngs: dict[str, Path],
    after_pngs: dict[str, Path],
    views: list[dict],
    out_dir: Path,
) -> list[Path]:
    """Assemble crisp DX12 QA contact sheets (BEFORE/AFTER pairs where matched, 2-column showcase grids for v2 features)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    by_name = {v["name"]: v for v in views}
    groups = [
        ("sheet_01_v2_skyline_overview.png", ["01_overview_day", "02_overview_terminator", "03_street_aerial", "04_street_vertical_hero"], True),
        ("sheet_02_v2_dome_animation.png", ["05_dome_00_closed", "06_dome_35_venting", "07_dome_70_folding", "08_dome_100_open", "09_dome_interior_deck", "10_dome_pier_seam"], False),
        ("sheet_03_v2_eva_sas_showcase.png", ["11_sas_terminal_ext", "12_sas_terminal_chamber", "13_sas_habitat_chamber", "14_sas_hangar_control", "15_sas_control_tower_ext", "16_sas_pad_boarding"], False),
        ("sheet_04_v2_botanical_flora.png", ["17_biodome_ext", "18_biodome_l1_forest", "19_biodome_l2_skywalk", "20_greenhouse_flora_close"], False),
        ("sheet_05_v2_vertical_landmarks.png", ["21_control_tower_cab", "22_hab_tower_ext", "23_hab_tower_l3_lounge", "24_terminal_int_v2", "25_reactor_power_district", "26_gantries_rovers_apron"], False),
    ]
    tw, th = 640, 360
    pad_px = 12
    bar_h = 28
    written: list[Path] = []
    for fname, names, allow_before in groups:
        active = [by_name[n] for n in names if n in after_pngs]
        if not active:
            continue
        has_before = allow_before and all(v["name"] in before_pngs for v in active[:3]) and any(v["name"] in before_pngs for v in active)
        if has_before:
            cols = 2
            rows = len(active)
            canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad_px, rows * (th + bar_h) + (rows + 1) * pad_px), (14, 17, 22))
            draw = ImageDraw.Draw(canvas)
            for r, v in enumerate(active):
                name, label = v["name"], v["label"]
                y0 = pad_px + r * (th + bar_h + pad_px)
                if name in before_pngs:
                    im_b = Image.open(before_pngs[name]).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
                    canvas.paste(im_b, (pad_px, y0 + bar_h))
                    draw.text((pad_px + 8, y0 + 6), f"AVANT · {label}", fill=(225, 195, 155))
                else:
                    draw.text((pad_px + 8, y0 + 6), f"NOUVEAU v2 · {label}", fill=(160, 175, 200))
                im_a = Image.open(after_pngs[name]).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
                canvas.paste(im_a, (2 * pad_px + tw, y0 + bar_h))
                draw.text((2 * pad_px + tw + 8, y0 + 6), f"APRES AAA v2 · {label}", fill=(155, 235, 195))
        else:
            cols = 2
            rows = math.ceil(len(active) / cols)
            canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad_px, rows * (th + bar_h) + (rows + 1) * pad_px), (14, 17, 22))
            draw = ImageDraw.Draw(canvas)
            for idx_v, v in enumerate(active):
                r, c = divmod(idx_v, cols)
                x0 = pad_px + c * (tw + pad_px)
                y0 = pad_px + r * (th + bar_h + pad_px)
                im_a = Image.open(after_pngs[v["name"]]).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
                canvas.paste(im_a, (x0, y0 + bar_h))
                draw.text((x0 + 8, y0 + 6), v["label"], fill=(165, 235, 205))
        dest = out_dir / fname
        canvas.save(dest)
        written.append(dest)
    return written


def emit_f12_route_and_cmd(ctx: LunarBankContext, views: list[dict], bank: Path, route_out: Path | None, cmd_out: Path | None):
    """Write 12-stop F1-F12 Moon 1 AAA v2 review route and one-click Visiter-lune-aaa.cmd launcher."""
    by_name = {v["name"]: v for v in views}
    f12_names = [
        "01_overview_day",
        "02_overview_terminator",
        "05_dome_00_closed",
        "09_dome_interior_deck",
        "21_control_tower_cab",
        "17_biodome_ext",
        "18_biodome_l1_forest",
        "20_greenhouse_flora_close",
        "22_hab_tower_ext",
        "14_sas_hangar_control",
        "25_reactor_power_district",
    ]
    lines = [
        "# 100% AAA Lunar Colony v2 (Moon 1, site D, Direction B): Animated Clamshell Pad Domes (press K), 2-Door EVA SAS, Real 2K Flora & Verticality.",
        f"# Launch: powershell -NoProfile -ExecutionPolicy Bypass -File tools\\lance.ps1 -VilleLune \"{bank}\" -Parcours tools\\tests\\2026-12-19-spatioport-lunaire.txt -DepartTest 1 -Camera libre -Resolution fenetre",
    ]
    for name in f12_names:
        if name in by_name:
            lines.append(format_route_line(by_name[name]))

    # F12: Walking spawn right outside lunar_terminal North (+Y) 2-door EVA SAS -> walk through Terminal -> South Pier -> Domed Pad 0 (press K)!
    term = ctx.instances_of("lunar_terminal")[0]
    wx, wy, _ = local_to_world(term, 0.2, 13.8, 0.0)
    wlat, wlon = moon1_geographical(ctx.anchor[0], ctx.anchor[1], wx, wy)
    lines.append(
        f"Marche · Sas EVA 2 portes Terminal -> Jetee -> Verriere Pad 0 | 0.000 {wlat:.7f} {wlon:.7f} 0.000 180.000 lune1 marche | {SUN_DAY[0]:.4f} {SUN_DAY[1]:.4f}"
    )

    if route_out:
        route_out.parent.mkdir(parents=True, exist_ok=True)
        route_out.write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")
        print(f"F1-F12 Moon 1 route written: {route_out} ({len(lines) - 2} stops)", flush=True)

    if cmd_out:
        rel_route = route_out.relative_to(ROOT) if route_out and route_out.is_relative_to(ROOT) else route_out
        cmd_text = (
            "@echo off\n"
            f'cd /d "{ROOT}"\n'
            "powershell -NoProfile -ExecutionPolicy Bypass -File tools\\lance.ps1 "
            f'-VilleLune "{bank}" '
            f"-Parcours {rel_route} -DepartTest 1 -Camera libre -Resolution fenetre\n"
        )
        cmd_out.parent.mkdir(parents=True, exist_ok=True)
        cmd_out.write_text(cmd_text, encoding="utf8", newline="\n")
        print(f"Quick-launch CMD written: {cmd_out}", flush=True)


def main():
    ensure_g_tmp()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bank", type=Path, required=True)
    p.add_argument("--before-bank", type=Path, default=ROOT / "assets/banks/spatioport")
    p.add_argument("--before-dir", type=Path, help="Reuse already-captured BEFORE PNG directory")
    p.add_argument("--before-only", action="store_true", help="Capture ONLY Moon 1 BEFORE baseline from --bank into --out/before")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--exe", type=Path)
    p.add_argument("--size", default="1280 720")
    p.add_argument("--capture-frame", type=int, default=16)
    p.add_argument("--only", default="", help="Optional comma-separated view names to capture")
    p.add_argument("--reduced", action="store_true", help="Audit 6 core spaceport models only")
    p.add_argument("--audit-only", action="store_true")
    p.add_argument("--walk-only", action="store_true")
    p.add_argument("--skip-walk", action="store_true")
    p.add_argument("--route-out", type=Path)
    p.add_argument("--cmd-out", type=Path)
    p.add_argument("--lock", type=Path, default=DEFAULT_GPU_LOCK)
    a = p.parse_args()

    a.out.mkdir(parents=True, exist_ok=True)
    bank = a.bank.resolve()
    only_set = {x.strip() for x in a.only.split(",") if x.strip()}

    if a.before_only:
        exe = resolve_exe(a.exe)
        ctx = LunarBankContext(bank)
        views = lunar_views(ctx)
        if only_set:
            views = [v for v in views if v["name"] in only_set]
        print(f"Capturing Moon 1 BEFORE baseline ({len(views)} views) from {bank} ...", flush=True)
        capture_lunar_dx12(bank, views, a.out / "before", exe, a.size, a.lock, "lunar-before", a.capture_frame)
        print(f"BEFORE baseline complete in {a.out / 'before'}", flush=True)
        return

    report = audit_lunar_bank(bank, reduced=a.reduced)
    (a.out / "audit-lunar.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8", newline="\n")
    print(f"Lunar bank audit: {'PASS' if report['passed'] else 'FAIL'} ({len(report['errors'])} error(s))", flush=True)
    for err in report["errors"]:
        print("  ERROR:", err, flush=True)
    if not report["passed"]:
        raise SystemExit(1)
    if a.audit_only:
        return

    if not a.skip_walk:
        walk_report = run_lunar_walk_audit(bank, a.out / "walk-lunar.json", reduced=a.reduced)
        print(f"Lunar CPU walk & door audit: {'PASS' if walk_report['passed'] else 'FAIL'}", flush=True)
        if not walk_report["passed"]:
            raise SystemExit(1)
        if a.walk_only:
            return

    exe = resolve_exe(a.exe)
    after_ctx = LunarBankContext(bank)
    all_views = lunar_views(after_ctx)
    active_views = [v for v in all_views if v["name"] in only_set] if only_set else all_views

    before_pngs: dict[str, Path] = {}
    if a.before_dir and a.before_dir.is_dir():
        for v in active_views:
            png = a.before_dir / f"{v['name']}.png"
            if png.is_file():
                before_pngs[v["name"]] = png
        print(f"Reused {len(before_pngs)}/{len(active_views)} BEFORE PNGs from {a.before_dir}", flush=True)
    elif a.before_bank and a.before_bank.is_dir():
        before_ctx = LunarBankContext(a.before_bank)
        b_views = lunar_views(before_ctx)
        if only_set:
            b_views = [v for v in b_views if v["name"] in only_set]
        print(f"Capturing Moon 1 BEFORE baseline ({len(b_views)} views) from {a.before_bank} ...", flush=True)
        before_pngs = capture_lunar_dx12(a.before_bank.resolve(), b_views, a.out / "before", exe, a.size, a.lock, "lunar-before", a.capture_frame)

    print(f"Capturing Moon 1 AFTER AAA ({len(active_views)} views) from {bank} ...", flush=True)
    captured_after = capture_lunar_dx12(bank, active_views, a.out / "after", exe, a.size, a.lock, "lunar-after", a.capture_frame)
    after_pngs = {v["name"]: a.out / "after" / f"{v['name']}.png" for v in all_views if (a.out / "after" / f"{v['name']}.png").is_file()}
    after_pngs.update(captured_after)
    if a.before_dir and a.before_dir.is_dir():
        for v in all_views:
            png = a.before_dir / f"{v['name']}.png"
            if png.is_file():
                before_pngs[v["name"]] = png
    sheets = build_contact_sheets(before_pngs, after_pngs, all_views, a.out / "compare")
    print("Contact sheets written:", [str(s) for s in sheets], flush=True)

    emit_f12_route_and_cmd(after_ctx, all_views, bank, a.route_out, a.cmd_out)


if __name__ == "__main__":
    main()
