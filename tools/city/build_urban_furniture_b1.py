"""AAA Lot B1 Urban Furniture Generator (6 highest-instance solarpunk pieces).

Generates museum-grade, Class-A manufactured architectural furniture matching the
approved `*-clean.png` concepts and preserving legacy cooked orientation & bounds
within +/-5%, with Z=0.000 grounding (`settlement.py` subtracts `bounds_z_up[0][2]`),
strictly <= 12,000 triangles at LOD0, authored metric UVs, real 2K Poly Haven PBR
`material_profiles` (no Tripo atlas), and Exolune 3D ground flora via `props.json`:

  1. growing_bed         (6.43 x 1.82 x 1.90 m, kind=growing_bed, 314 inst.)
  2. planted_bench       (3.47 x 1.31 x 1.30 m, kind=bench,        89 inst.)
  3. agri_canopy         (13.54 x 7.77 x 6.00 m, kind=canopy,      76 inst.)
  4. planted_bench_wild  (3.65 x 1.12 x 1.30 m, kind=bench,        74 inst.)
  5. insect_hotel        (1.76 x 1.04 x 2.60 m, kind=insect_hotel, 61 inst.)
  6. rain_garden         (3.35 x 1.54 x 0.89 m, kind=planter,      60 inst.)

Usage (Blender 5.2 CLI):
  blender --background --factory-startup -t 4 --python tools/city/build_urban_furniture_b1.py --
      --out G:/ExoluneAssets/vague1-aaa-2026-12-13/b1 [--only growing_bed] [--proof]
"""
from pathlib import Path
import argparse
from contextlib import contextmanager
import ctypes
import hashlib
import json
import math
import os
import random
import subprocess
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import hero_shell_tripo as v10

try:
    import review_batch_native as _rbn
except ImportError:
    _rbn = None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    kernel32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SYNCHRONIZE = 0x00100000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, int(pid))
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == 0x00000102
    finally:
        kernel32.CloseHandle(handle)


@contextmanager
def acquire_gpu_lock(lock_path: Path, owner: str = "furniture-b1"):
    if _rbn is not None:
        with _rbn.gpu_lock(lock_path, owner=owner):
            yield
        return
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    waited = False
    while not acquired:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"{os.getpid()} {time.time():.1f} {owner}\n".encode("utf8"))
            finally:
                os.close(fd)
            acquired = True
        except FileExistsError:
            stale = False
            try:
                parts = lock_path.read_text(encoding="utf8", errors="replace").strip().split()
                holder_pid = int(parts[0]) if parts else -1
                if holder_pid > 0 and not _pid_alive(holder_pid):
                    stale = True
                    print(f"[gpu_lock] Clearing stale lock held by dead PID {holder_pid}", flush=True)
                    lock_path.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass
            if not stale:
                if not waited:
                    print(f"[gpu_lock] Waiting for GPU lock {lock_path} ...", flush=True)
                    waited = True
                time.sleep(3.0)
    print(f"[gpu_lock] Acquired by {owner} (pid={os.getpid()})", flush=True)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
            print(f"[gpu_lock] Released by {owner} (pid={os.getpid()})", flush=True)
        except OSError:
            pass

SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
PROP_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
OUT_DEFAULT = Path(r"G:/ExoluneAssets/vague1-aaa-2026-12-13/b1")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

TRI_BUDGET = 12000

ASSET_SPECS = {
    "growing_bed": {
        "kind": "growing_bed",
        "legacy_bounds": [[-3.225, -0.918, 0.001], [3.207, 0.899, 1.901]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\growing_bed\tripo-out\growing-bed-6488c889\model.glb",
        "tripo_sha": "1d08fc2b5a8cdc539a4a1985531782ec708d860ed33f457bc4d3f5296ac7ce77",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\growing_bed\master.glb",
    },
    "planted_bench": {
        "kind": "bench",
        "legacy_bounds": [[-1.734, -0.654, 0.000], [1.732, 0.655, 1.298]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\planted_bench\tripo-out\planted-bench-02ebad6a\model.glb",
        "tripo_sha": "65cd1ab16ed2996de5e76ca85a4853cd075ab7b611e3db554fc12c1e386b9aac",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\planted_bench\master.glb",
    },
    "agri_canopy": {
        "kind": "canopy",
        "legacy_bounds": [[-6.768, -3.880, 0.001], [6.773, 3.886, 6.002]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\agri_canopy\tripo-out\agri-canopy-69b34ce1\model.glb",
        "tripo_sha": "f6236ab24141259aa1bcdfce489693dbea11db7e8ac167397cfe8c2cc3214e84",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\agri_canopy\master.glb",
    },
    "planted_bench_wild": {
        "kind": "bench",
        "legacy_bounds": [[-1.824, -0.561, 0.000], [1.822, 0.558, 1.300]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\planted_bench_wild\tripo-out\planted-bench-wild-22b15a80\model.glb",
        "tripo_sha": "e5bf10bee8a268ccb7eab0f963108a7fa59a4be6d1575ad6457735d815de92a0",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\planted_bench_wild\master.glb",
    },
    "insect_hotel": {
        "kind": "insect_hotel",
        "legacy_bounds": [[-0.881, -0.516, 0.000], [0.876, 0.523, 2.602]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\insect_hotel\tripo-out\insect-hotel-8b235ba0\model.glb",
        "tripo_sha": "26144b245cbec8c499681b1941a1295535dbf9cd08ea451a4e8ddfb0cf7f8f1a",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-07\models\insect_hotel\master.glb",
    },
    "rain_garden": {
        "kind": "planter",
        "legacy_bounds": [[-1.678, -0.770, 0.000], [1.677, 0.773, 0.886]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\rain_garden\tripo-out\rain-garden-7e4ea99b\model.glb",
        "tripo_sha": "f5986c194ed1fe472ab6d713300fcc7b5ed8d88b20739d870c156f582fca4c47",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\rain_garden\master.glb",
    },
}

ASSET_ORDER = [
    "growing_bed",
    "planted_bench",
    "agri_canopy",
    "planted_bench_wild",
    "insect_hotel",
    "rain_garden",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Shared AAA Solarpunk PBR Material Palette (2K Poly Haven CC0 Scans)
# ---------------------------------------------------------------------------
def build_b1_materials(scans: Path):
    """Consistent, physically calibrated LINEAR-RGB 2K PBR material profiles shared across all 6 Lot B1 models."""
    mk = v10.make_pbr_material
    has_soil = (scans / "farm_soil").is_dir()
    has_gravel = (scans / "gravel_floor").is_dir()
    has_rock = (scans / "rustic_stone_wall_02").is_dir()
    mats = {
        "ceramic": mk(
            "b1_ceramic", "ceramic", tint=(0.82, 0.77, 0.70), rough=0.40, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.05, tex_mix=0.18),
        "ceramic_seam": mk(
            "b1_ceramic_seam", "ceramic", tint=(0.56, 0.51, 0.45), rough=0.54, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.09, tex_mix=0.28),
        "teal": mk(
            "b1_teal", "teal", tint=(0.022, 0.155, 0.165), rough=0.32, metal=0.16,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.22),
        "oak": mk(
            "b1_timber_oak", "timber", tint=(0.76, 0.46, 0.19), rough=0.42, metal=0.0,
            scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.72),
        "cedar": mk(
            "b1_timber_cedar", "slatted_timber", tint=(0.70, 0.39, 0.16), rough=0.46, metal=0.0,
            scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.80),
        "bamboo": mk(
            "b1_bamboo", "timber", tint=(0.74, 0.56, 0.28), rough=0.54, metal=0.0,
            scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.28, tex_mix=0.65),
        "terracotta": mk(
            "b1_terracotta", "stone", tint=(0.56, 0.21, 0.085), rough=0.72, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.34, tex_mix=0.45),
        "steel": mk(
            "b1_steel", "satin_metal", tint=(0.68, 0.71, 0.74), rough=0.22, metal=0.94,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.07, tex_mix=0.35),
        "bronze": mk(
            "b1_bronze", "bronze", tint=(0.075, 0.082, 0.088), rough=0.30, metal=0.88,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.42),
        "tray_green": mk(
            "b1_tray_green", "teal", tint=(0.055, 0.185, 0.095), rough=0.46, metal=0.08,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.28),
        "solar": mk(
            "b1_solar", "solar", tint=(0.014, 0.068, 0.195), rough=0.19, metal=0.36),
        "led": mk(
            "b1_led_amber", "light", tint=(1.0, 0.80, 0.42), rough=0.22, metal=0.0,
            emission=(1.0, 0.54, 0.12), emission_strength=14.0),
        "soil": mk(
            "b1_soil", "soil",
            tint=(0.72, 0.68, 0.62) if has_soil else (0.09, 0.065, 0.042),
            rough=0.92, metal=0.0,
            scan_dir=scans,
            scan_prefix="farm_soil" if has_soil else "smooth_concrete_floor",
            normal_strength=0.46,
            tex_mix=0.95 if has_soil else 0.75),
        "pebble_bed": mk(
            "b1_pebble_bed", "stone",
            tint=(0.28, 0.34, 0.36) if has_gravel else (0.14, 0.18, 0.20),
            rough=0.36, metal=0.0,
            scan_dir=scans,
            scan_prefix="gravel_floor" if has_gravel else "smooth_concrete_floor",
            normal_strength=0.45,
            tex_mix=0.90 if has_gravel else 0.70),
        "stone": mk(
            "b1_stone", "stone",
            tint=(0.48, 0.45, 0.41) if has_rock else (0.24, 0.22, 0.20),
            rough=0.64, metal=0.0,
            scan_dir=scans,
            scan_prefix="rustic_stone_wall_02" if has_rock else "smooth_concrete_floor",
            normal_strength=0.45,
            tex_mix=0.82 if has_rock else 0.70),
        "water": mk(
            "b1_water", "arch_water", tint=(0.055, 0.26, 0.32), rough=0.025, metal=0.0,
            alpha=0.58, ior=1.333),
        "leaf": mk(
            "b1_foliage_leaf", "leaf", tint=(0.075, 0.225, 0.032), rough=0.66, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.22, tex_mix=0.32),
        "leaf_bright": mk(
            "b1_foliage_bright", "leaf", tint=(0.175, 0.365, 0.045), rough=0.64, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.18, tex_mix=0.28),
        "moss": mk(
            "b1_moss", "leaf", tint=(0.11, 0.24, 0.042), rough=0.82, metal=0.0,
            scan_dir=scans,
            scan_prefix="farm_soil" if has_soil else "smooth_concrete_floor",
            normal_strength=0.38, tex_mix=0.50),
        "flower_purple": mk(
            "b1_flower_purple", "flower", tint=(0.24, 0.07, 0.44), rough=0.62, metal=0.0),
        "flower_gold": mk(
            "b1_flower_gold", "flower", tint=(0.76, 0.46, 0.03), rough=0.60, metal=0.0),
        "tomato": mk(
            "b1_tomato", "flower", tint=(0.64, 0.055, 0.015), rough=0.22, metal=0.0),
    }
    # Cycles-only photorealistic PV cell grid (matches CityPixel.hlsl role=3!)
    try:
        import review_furnished as _rf
        snt = mats["solar"].node_tree
        sbsdf = next(n for n in snt.nodes if n.type == "BSDF_PRINCIPLED")
        tex = snt.nodes.new("ShaderNodeTexImage")
        tex.image = _rf.pv_cells()
        snt.links.new(tex.outputs["Color"], sbsdf.inputs["Base Color"])
        sbsdf.inputs["Coat Weight"].default_value = 0.28
        sbsdf.inputs["Coat Roughness"].default_value = 0.10
    except Exception:
        pass
    # Cycles-only subtle capillary ripple normal on water (`b1_water`, matches CityGlass.hlsl role=29!)
    wnt = mats["water"].node_tree
    wbsdf = next(n for n in wnt.nodes if n.type == "BSDF_PRINCIPLED")
    wn = wnt.nodes.new("ShaderNodeTexNoise")
    wn.inputs["Scale"].default_value = 26.0
    wn.inputs["Detail"].default_value = 4.0
    wbump = wnt.nodes.new("ShaderNodeBump")
    wbump.inputs["Strength"].default_value = 0.14
    wbump.inputs["Distance"].default_value = 0.008
    wnt.links.new(wn.outputs["Fac"], wbump.inputs["Height"])
    wnt.links.new(wbump.outputs["Normal"], wbsdf.inputs["Normal"])
    wbsdf.inputs["Transmission Weight"].default_value = 0.72
    wbsdf.inputs["Alpha"].default_value = 0.76
    return mats


def collect_material_profiles(objs):
    """Extract `materials.py`-compatible `material_profiles` for materials used by `objs`."""
    used = set()
    for o in objs:
        for m in o.data.materials:
            if m is not None:
                used.add(m.name)
    profiles = {}
    for m in bpy.data.materials:
        if m.name in used and "city_material" in m:
            profiles[m.name] = {
                "city_material": str(m["city_material"]),
                "scan": str(m.get("city_scan", "")),
                "tint": [round(float(c), 4) for c in m.get("city_tint", [1.0, 1.0, 1.0])],
                "rough": round(float(m.get("city_rough", 0.5)), 4),
                "metal": round(float(m.get("city_metal", 0.0)), 4),
                "normal_scale": round(float(m.get("city_normal_scale", 0.3)), 4),
                "tex_mix": round(float(m.get("city_tex_mix", 1.0)), 4),
                "emission": [round(float(c), 4) for c in m.get("city_emission", [0.0, 0.0, 0.0])],
                "emission_strength": round(float(m.get("city_emission_strength", 0.0)), 4),
            }
    return profiles


# ---------------------------------------------------------------------------
# Clean BMesh Geometry Primitives & Sculptural Helpers
# ---------------------------------------------------------------------------
def finalize_part(name, bm, mat, smooth=True, sharp_deg=40.0, uv_scale=0.5,
                  subsurf=0, detail=0, planar_uv=False, uv_rot_deg=0.0):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Remove any zero-area degenerate faces before creating mesh
    degen = [f for f in bm.faces if f.calc_area() < 1e-8]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")
    obj = v10.link_mesh(
        name, bm, mat, smooth=smooth, sharp_deg=sharp_deg,
        uv_scale=uv_scale, subsurf=subsurf, auto_uv=not planar_uv,
        tags={"detail": int(detail)} if detail > 0 else None,
    )
    if planar_uv:
        mesh = obj.data
        uv_layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
        c, s = math.cos(math.radians(uv_rot_deg)), math.sin(math.radians(uv_rot_deg))
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                p = mesh.vertices[mesh.loops[li].vertex_index].co
                u = (p.x * c - p.y * s) * uv_scale
                v = (p.x * s + p.y * c) * uv_scale
                uv_layer.data[li].uv = (u, v)
    return obj


def add_box(bm, center, size, rot=None, bevel=0.0, bevel_segs=2):
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=verts)
    if bevel > 0.0:
        vset = set(verts)
        edges = [e for e in bm.edges if e.verts[0] in vset and e.verts[1] in vset]
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=bevel_segs,
                        affect="EDGES", clamp_overlap=True)
    return verts


def add_cylinder(bm, p0, p1, r0, r1=None, segs=12, cap_ends=True):
    if r1 is None:
        r1 = r0
    p0, p1 = Vector(p0), Vector(p1)
    dv = p1 - p0
    length = dv.length
    if length < 1e-6:
        return []
    z_ax = dv / length
    ref = Vector((0, 0, 1)) if abs(z_ax.z) < 0.92 else Vector((1, 0, 0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    ring0 = [bm.verts.new(p0 + (x_ax * math.cos(math.tau * k / segs) + y_ax * math.sin(math.tau * k / segs)) * r0)
             for k in range(segs)]
    ring1 = [bm.verts.new(p1 + (x_ax * math.cos(math.tau * k / segs) + y_ax * math.sin(math.tau * k / segs)) * r1)
             for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))
    if cap_ends:
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)
    return ring0 + ring1


def add_tube_along_path(bm, pts, radii, segs=10, cap_start=True, cap_end=True):
    """Sweep a smooth circular tube along a 3D polyline with minimal twist."""
    pts = [Vector(p) for p in pts]
    if isinstance(radii, (int, float)):
        radii = [float(radii)] * len(pts)
    n = len(pts)
    assert n >= 2
    tangents = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tangents.append(t.normalized())

    # Parallel transport frame (Bishop frame) to avoid twists
    t0 = tangents[0]
    ref = Vector((0, 0, 1)) if abs(t0.z) < 0.9 else Vector((1, 0, 0))
    u = ref.cross(t0).normalized()
    v = t0.cross(u).normalized()
    frames = [(u, v)]
    for i in range(1, n):
        ti = tangents[i]
        rot_axis = tangents[i - 1].cross(ti)
        if rot_axis.length > 1e-6:
            ang = math.acos(max(-1.0, min(1.0, tangents[i - 1].dot(ti))))
            R = Matrix.Rotation(ang, 3, rot_axis.normalized())
            u = (R @ u).normalized()
            v = ti.cross(u).normalized()
        frames.append((u, v))

    rings = []
    for i, (p, r, (ux, vx)) in enumerate(zip(pts, radii, frames)):
        ring = [bm.verts.new(p + (ux * math.cos(math.tau * k / segs) + vx * math.sin(math.tau * k / segs)) * r)
                for k in range(segs)]
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    if cap_start:
        bm.faces.new(list(reversed(rings[0])))
    if cap_end:
        bm.faces.new(rings[-1])
    return rings


def add_rounded_rect_loop(cx, cy, hx, hy, r, corner_segs=4):
    """CCW 2D points of a rounded rectangle centered at (cx, cy)."""
    r = min(r, hx - 1e-3, hy - 1e-3)
    pts = []
    corners = [
        (cx + hx - r, cy + hy - r, 0.0),
        (cx - hx + r, cy + hy - r, math.pi * 0.5),
        (cx - hx + r, cy - hy + r, math.pi),
        (cx + hx - r, cy - hy + r, math.pi * 1.5),
    ]
    for ccx, ccy, a0 in corners:
        for k in range(corner_segs + 1):
            a = a0 + (math.pi * 0.5) * k / corner_segs
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    return pts


def add_capsule_loop(cx, cy, hx, hy, segs_end=10):
    """CCW 2D points of a stadium/capsule loop with total half-extents hx >= hy."""
    straight = max(0.0, hx - hy)
    pts = []
    for k in range(segs_end + 1):
        a = -math.pi * 0.5 + math.pi * k / segs_end
        pts.append((cx + straight + hy * math.cos(a), cy + hy * math.sin(a)))
    for k in range(segs_end + 1):
        a = math.pi * 0.5 + math.pi * k / segs_end
        pts.append((cx - straight + hy * math.cos(a), cy + hy * math.sin(a)))
    return pts


def add_extruded_profile_loop(bm, xy_pts, profile_dn_z, close_bottom=True, close_top=False):
    """Sweep a 2D (outward_offset, z) cross-section along a closed CCW 2D loop."""
    n = len(xy_pts)
    normals = []
    for i in range(n):
        p_prev = Vector((xy_pts[(i - 1) % n][0], xy_pts[(i - 1) % n][1], 0.0))
        p_curr = Vector((xy_pts[i][0], xy_pts[i][1], 0.0))
        p_next = Vector((xy_pts[(i + 1) % n][0], xy_pts[(i + 1) % n][1], 0.0))
        t1 = (p_curr - p_prev)
        t2 = (p_next - p_curr)
        t1 = t1.normalized() if t1.length > 1e-6 else Vector((1, 0, 0))
        t2 = t2.normalized() if t2.length > 1e-6 else t1
        # Outward normal for CCW loop is (ty, -tx)
        n1 = Vector((t1.y, -t1.x, 0.0))
        n2 = Vector((t2.y, -t2.x, 0.0))
        nm = n1 + n2
        if nm.length < 1e-6:
            nm = n1
        else:
            nm.normalize()
            miter = max(0.55, nm.dot(n1))
            nm /= miter
        normals.append(nm)

    rings = []
    for dn, z in profile_dn_z:
        ring = []
        for i, (x, y) in enumerate(xy_pts):
            nm = normals[i]
            ring.append(bm.verts.new((x + nm.x * dn, y + nm.y * dn, z)))
        rings.append(ring)

    m = len(rings)
    for j in range(m - 1):
        r0, r1 = rings[j], rings[j + 1]
        for i in range(n):
            inext = (i + 1) % n
            bm.faces.new((r0[i], r0[inext], r1[inext], r1[i]))
    if close_bottom:
        bm.faces.new(list(reversed(rings[0])))
    if close_top:
        bm.faces.new(rings[-1])
    return rings


def add_foliage_rosette(bm, center, radius, height, leaves=6, yaw=0.0, droop=0.28):
    """Softly curved organic spoon-leaf crown (lettuce / vine leaf cluster)."""
    cx, cy, cz = center
    for k in range(leaves):
        ang = yaw + math.tau * k / leaves + (k % 2) * 0.18
        c, s = math.cos(ang), math.sin(ang)
        tx, ty = -s, c
        r_pts = [0.02, 0.36, 0.74, 1.00]
        w_pts = [0.06, 0.34, 0.36, 0.14]
        z_pts = [0.00, 0.52, 0.92, 0.92 - droop]
        rows = []
        for rf, wf, zf in zip(r_pts, w_pts, z_pts):
            rr = radius * rf
            ww = radius * wf
            zz = cz + height * zf
            cup = 0.12 * height * math.sin(math.pi * rf)
            pL = (cx + c * rr - tx * ww, cy + s * rr - ty * ww, zz + cup)
            pM = (cx + c * rr,           cy + s * rr,           zz)
            pR = (cx + c * rr + tx * ww, cy + s * rr + ty * ww, zz + cup)
            rows.append((bm.verts.new(pL), bm.verts.new(pM), bm.verts.new(pR)))
        for a, b in zip(rows, rows[1:]):
            bm.faces.new((a[0], a[1], b[1], b[0]))
            bm.faces.new((a[1], a[2], b[2], b[1]))


def add_moss_pillow(bm, center, rx, ry, rz, seed=1):
    """Smooth organic moss / sedum cushion hugging a soil bed (subdivs=2, zero faceted edges!)."""
    rng = random.Random(seed)
    res = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    cx, cy, cz = center
    p1, p2 = rng.uniform(0, math.tau), rng.uniform(0, math.tau)
    for v in res["verts"]:
        x, y, z = v.co.x, v.co.y, v.co.z
        bump = 1.0 + 0.12 * math.sin(2.8 * x + p1) * math.cos(2.6 * y + p2)
        zf = max(-0.25, z) * (1.0 if z >= 0 else 0.5)
        v.co = Vector((cx + x * rx * bump, cy + y * ry * bump, cz + zf * rz * bump))


def add_grass_tuft(bm, center, radius, height, blades=7, yaw=0.0, lean=0.45):
    """Slender graceful arching wetland sedge / reed blades (thin botanical ribbons)."""
    cx, cy, cz = center
    for k in range(blades):
        ang = yaw + math.tau * k / blades + (k % 2) * 0.25
        c, s = math.cos(ang), math.sin(ang)
        tx, ty = -s, c
        h = height * (0.76 + 0.28 * ((k * 37) % 10) / 10.0)
        r = radius * (0.72 + 0.34 * ((k * 53) % 10) / 10.0)
        bw = max(0.010, min(0.018, radius * 0.055))
        pts = [
            (0.0, 0.0, bw),
            (r * 0.22 * lean, h * 0.44, bw * 0.82),
            (r * 0.65 * lean, h * 0.84, bw * 0.45),
            (r * 1.08 * lean, h * 0.94, bw * 0.08),
        ]
        rows = []
        for dr, dz, w in pts:
            pL = (cx + c * dr - tx * w, cy + s * dr - ty * w, cz + dz)
            pR = (cx + c * dr + tx * w, cy + s * dr + ty * w, cz + dz)
            rows.append((bm.verts.new(pL), bm.verts.new(pR)))
        for a, b in zip(rows, rows[1:]):
            bm.faces.new((a[0], a[1], b[1], b[0]))


def add_flower_spike(bm, base, height, radius, segs=5, lean=(0.0, 0.0)):
    """Low-poly organic flower spire / blossom cluster (salvia / lupin / daisy crown)."""
    bx, by, bz = base
    lx, ly = lean
    # 3-tier spindle cluster (20 tris)
    zs = [0.0, 0.28, 0.62, 0.88, 1.0]
    rs = [0.22, 0.95, 1.00, 0.62, 0.08]
    rings = []
    for zf, rf in zip(zs, rs):
        cx = bx + lx * zf
        cy = by + ly * zf
        cz = bz + height * zf
        ring = [bm.verts.new((cx + radius * rf * math.cos(math.tau * k / segs),
                              cy + radius * rf * math.sin(math.tau * k / segs), cz))
                for k in range(segs)]
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def add_organic_boulder(bm, center, radii, seed=1, subdivs=1):
    """Smooth organic river boulder / cobble using displaced icosphere."""
    rng = random.Random(seed)
    res = bmesh.ops.create_icosphere(bm, subdivisions=subdivs, radius=1.0)
    verts = res["verts"]
    cx, cy, cz = center
    rx, ry, rz = radii
    p1 = rng.uniform(0, math.tau)
    p2 = rng.uniform(0, math.tau)
    for v in verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        bump = (1.0
                + 0.13 * math.sin(2.4 * x + p1) * math.cos(2.1 * y + p2)
                + 0.08 * math.cos(3.3 * z + p1 - p2))
        # Flatten bottom slightly so boulder rests naturally
        zf = z * 0.72 if z < 0 else z
        v.co = Vector((cx + x * rx * bump, cy + y * ry * bump, cz + zf * rz * bump))
    return verts


def make_props_manifest(prop_bank: Path, placements: list):
    """Build exact `props.json` document with verified SHA-256 hashes from prepared prop bank."""
    models = {}
    for item in placements:
        pid = item["prop"]
        if pid not in models:
            pdir = prop_bank / pid
            glb = pdir / "master.glb"
            src = pdir / "source.json"
            if not glb.is_file() or not src.is_file():
                raise FileNotFoundError(f"Missing prepared flora prop: {pdir}")
            models[pid] = {
                "master_sha256": sha256_file(glb),
                "source_sha256": sha256_file(src),
            }
    return {
        "schema": 1,
        "prop_bank": str(prop_bank),
        "count": len(placements),
        "models": dict(sorted(models.items())),
        "placements": placements,
    }


def flora_item(prop, x, y, z, scale, yaw_deg, sky_vis=0.88, warm_lamp=0.0, ao=0.88):
    return {
        "prop": prop,
        "pos": [round(float(x), 4), round(float(y), 4), round(float(z), 4)],
        "yaw_deg": round(float(yaw_deg), 2),
        "scale": round(float(scale), 4),
        "sky_vis": round(float(sky_vis), 3),
        "warm_lamp": round(float(warm_lamp), 3),
        "ao": round(float(ao), 3),
    }


# ===========================================================================
# 1. GROWING_BED  (6.43 x 1.82 x 1.90 m, kind=growing_bed, 314 inst.)
# ===========================================================================
def build_growing_bed(mats):
    """Raised solarpunk modular hydroponic table with twin plumbing manifold,
    recessed amber LED fascia strips, green grow trays, and brushed steel vine trellis."""
    objs = []

    # 1. Monolithic sculpted rounded-belly ceramic trough (X=[-2.54, +3.18], Y=[-0.90, +0.90], Z=[0.36, 0.88])
    bm = bmesh.new()
    cx, hx, hy = 0.32, 2.86, 0.90
    loop = add_rounded_rect_loop(cx, 0.0, hx, hy, r=0.22, corner_segs=4)
    profile = [
        (-0.24, 0.36),   # flat underside belly
        (-0.14, 0.37),   # rounded belly transition
        (-0.04, 0.44),   # lower curve fillet
        ( 0.00, 0.56),   # lower vertical wall
        ( 0.00, 0.85),   # upper vertical wall
        (-0.03, 0.88),   # beveled top outer rim
        (-0.10, 0.88),   # flat top rim coping
        (-0.12, 0.84),   # inner lip drop
        (-0.12, 0.72),   # recessed interior tray deck
    ]
    add_extruded_profile_loop(bm, loop, profile, close_bottom=True, close_top=True)
    objs.append(finalize_part("trough_ceramic_shell", bm, mats["ceramic"], smooth=True, sharp_deg=38.0, uv_scale=0.55))

    # Subtle architectural vertical panel seam trim strips around trough body
    bm = bmesh.new()
    for sx in (-1.80, -0.95, -0.10, 0.75, 1.60, 2.45):
        add_box(bm, (sx, -0.902, 0.66), (0.014, 0.008, 0.40))
        add_box(bm, (sx,  0.902, 0.66), (0.014, 0.008, 0.40))
    objs.append(finalize_part("trough_seam_trim", bm, mats["ceramic_seam"], smooth=False, uv_scale=1.0, detail=3))

    # 2. 3 pairs of heavy chamfered support legs with stepped plinth feet resting flush at Z=0.000
    bm_legs = bmesh.new()
    bm_feet = bmesh.new()
    for lx in (-2.04, 0.32, 2.68):
        for ly in (-0.64, 0.64):
            # Stepped ground foot plinth (Z=0.000..0.065)
            add_box(bm_feet, (lx, ly, 0.0325), (0.31, 0.31, 0.065), bevel=0.014, bevel_segs=1)
            # Column shaft (Z=0.060..0.420)
            add_box(bm_legs, (lx, ly, 0.240), (0.22, 0.22, 0.360), bevel=0.018, bevel_segs=1)
        # Transverse tie beam under belly connecting pair
        add_box(bm_legs, (lx, 0.0, 0.355), (0.18, 1.18, 0.09), bevel=0.012, bevel_segs=1)
    objs.append(finalize_part("legs_ceramic", bm_legs, mats["ceramic"], smooth=True, sharp_deg=36.0, uv_scale=0.7))
    objs.append(finalize_part("plinth_feet", bm_feet, mats["ceramic_seam"], smooth=True, sharp_deg=36.0, uv_scale=0.8))

    # 3. Recessed warm-amber horizontal LED fascia light bars along BOTH -Y and +Y sides
    bm_bezel = bmesh.new()
    bm_led = bmesh.new()
    for side in (-1.0, 1.0):
        for x0, x1 in ((-1.78, 0.08), (0.56, 2.42)):
            xm = 0.5 * (x0 + x1)
            xl = x1 - x0
            add_box(bm_bezel, (xm, side * 0.900, 0.575), (xl + 0.05, 0.024, 0.072), bevel=0.010, bevel_segs=1)
            add_box(bm_led,   (xm, side * 0.908, 0.575), (xl,        0.022, 0.044), bevel=0.012, bevel_segs=1)
    objs.append(finalize_part("led_bezels", bm_bezel, mats["bronze"], smooth=True, sharp_deg=35.0, detail=2))
    objs.append(finalize_part("led_fascia_bars", bm_led, mats["led"], smooth=True, sharp_deg=45.0))

    # 4. Twin sculpted intake/drain plumbing manifold on -X end (extending cleanly to X=-3.21, Z=0.000)
    bm_teal_pipe = bmesh.new()
    bm_steel_pipe = bmesh.new()
    bm_collars = bmesh.new()
    # Port 1 (+Y side, y=+0.20): dark teal intake pipe
    p1 = [
        (-2.50, 0.20, 0.64),
        (-2.68, 0.20, 0.64),
        (-2.75, 0.20, 0.58),
        (-2.76, 0.20, 0.16),
        (-2.82, 0.20, 0.10),
        (-3.21, 0.20, 0.10),
    ]
    add_tube_along_path(bm_teal_pipe, p1, 0.046, segs=10)
    # Wall bulkhead collar + mid collar + ground saddle foot at Z=0.000
    add_cylinder(bm_collars, (-2.55, 0.20, 0.64), (-2.49, 0.20, 0.64), 0.088, 0.088, segs=12)
    add_cylinder(bm_collars, (-2.76, 0.20, 0.42), (-2.76, 0.20, 0.36), 0.058, 0.058, segs=10)
    add_cylinder(bm_collars, (-3.10, 0.20, 0.10), (-3.04, 0.20, 0.10), 0.056, 0.056, segs=10)
    add_box(bm_collars, (-2.94, 0.20, 0.045), (0.14, 0.14, 0.09), bevel=0.01, bevel_segs=1)

    # Port 2 (-Y side, y=-0.20): teal elbow + brushed stainless steel drain pipe
    p2_elbow = [
        (-2.50, -0.20, 0.64),
        (-2.62, -0.20, 0.64),
        (-2.68, -0.20, 0.59),
        (-2.68, -0.20, 0.50),
    ]
    p2_steel = [
        (-2.68, -0.20, 0.52),
        (-2.68, -0.20, 0.12),
        (-2.74, -0.20, 0.065),
        (-3.22, -0.20, 0.065),
    ]
    add_tube_along_path(bm_teal_pipe, p2_elbow, 0.046, segs=10)
    add_tube_along_path(bm_steel_pipe, p2_steel, 0.042, segs=10)
    add_cylinder(bm_collars, (-2.55, -0.20, 0.64), (-2.49, -0.20, 0.64), 0.088, 0.088, segs=12)
    add_cylinder(bm_collars, (-2.68, -0.20, 0.52), (-2.68, -0.20, 0.47), 0.055, 0.055, segs=10)
    add_cylinder(bm_collars, (-3.06, -0.20, 0.065), (-3.00, -0.20, 0.065), 0.052, 0.052, segs=10)
    add_box(bm_collars, (-2.90, -0.20, 0.032), (0.14, 0.14, 0.064), bevel=0.008, bevel_segs=1)

    objs.append(finalize_part("plumbing_teal", bm_teal_pipe, mats["teal"], smooth=True, sharp_deg=45.0, uv_scale=1.0))
    objs.append(finalize_part("plumbing_steel", bm_steel_pipe, mats["steel"], smooth=True, sharp_deg=45.0, uv_scale=1.0))
    objs.append(finalize_part("plumbing_collars", bm_collars, mats["bronze"], smooth=True, sharp_deg=35.0, detail=2))

    # 5. Modular recessed hydroponic trays (front leafy row -Y, back vine row +Y) + dark compost beds
    bm_trays = bmesh.new()
    bm_soil = bmesh.new()
    n_bays = 7
    x_start, x_end = -2.36, 3.00
    bay_w = (x_end - x_start) / n_bays
    for i in range(n_bays):
        bx = x_start + (i + 0.5) * bay_w
        # Front green modular tray (-Y)
        add_box(bm_trays, (bx, -0.35, 0.855), (bay_w - 0.04, 0.74, 0.14), bevel=0.015, bevel_segs=1)
        add_box(bm_soil,  (bx, -0.35, 0.905), (bay_w - 0.10, 0.66, 0.055), bevel=0.01, bevel_segs=1)
        # Back vine module (+Y)
        add_box(bm_trays, (bx,  0.41, 0.845), (bay_w - 0.04, 0.60, 0.12), bevel=0.012, bevel_segs=1)
        add_box(bm_soil,  (bx,  0.41, 0.890), (bay_w - 0.10, 0.52, 0.050), bevel=0.01, bevel_segs=1)
    objs.append(finalize_part("hydroponic_trays", bm_trays, mats["tray_green"], smooth=True, sharp_deg=35.0, uv_scale=0.9))
    objs.append(finalize_part("substrate_soil", bm_soil, mats["soil"], smooth=True, sharp_deg=42.0, uv_scale=1.2))

    # 6. Brushed stainless steel tubular vine trellis along back row (+Y, Z=0.86..1.900)
    bm_trellis = bmesh.new()
    bm_clamps = bmesh.new()
    post_xs = [-1.42, -0.28, 0.86, 2.00, 3.02]
    ty_mid = 0.42
    for px in post_xs:
        add_cylinder(bm_trellis, (px, ty_mid, 0.85), (px, ty_mid, 1.900), 0.025, 0.025, segs=8)
        # Base flange & horizontal T-clamps
        add_cylinder(bm_clamps, (px, ty_mid, 0.88), (px, ty_mid, 0.93), 0.042, 0.042, segs=8)
        for hz in (1.20, 1.54, 1.84):
            add_cylinder(bm_clamps, (px, ty_mid - 0.17, hz), (px, ty_mid + 0.17, hz), 0.016, 0.016, segs=6)
            add_box(bm_clamps, (px, ty_mid, hz), (0.068, 0.068, 0.055), bevel=0.006, bevel_segs=1)
    # Dual horizontal rails at 3 heights
    for hz in (1.20, 1.54, 1.84):
        for dy in (-0.15, 0.15):
            add_cylinder(bm_trellis, (post_xs[0] - 0.12, ty_mid + dy, hz),
                         (post_xs[-1] + 0.08, ty_mid + dy, hz), 0.014, 0.014, segs=8)
    # Vertical vine support rods hanging from top rails
    vine_xs = np.linspace(-1.20, 2.86, 10)
    for vx in vine_xs:
        add_cylinder(bm_trellis, (float(vx), ty_mid, 0.90), (float(vx), ty_mid, 1.84), 0.008, 0.008, segs=5)
    objs.append(finalize_part("vine_trellis_steel", bm_trellis, mats["steel"], smooth=True, sharp_deg=42.0, uv_scale=1.2))
    objs.append(finalize_part("trellis_clamps", bm_clamps, mats["bronze"], smooth=True, sharp_deg=35.0, detail=2))

    # 7. Built-in sculpted crops (lush butterhead lettuce crowns front -Y + vine foliage & red tomatoes on +Y trellis)
    bm_bright = bmesh.new()
    bm_leaf = bmesh.new()
    bm_tomato = bmesh.new()
    rng = random.Random(101)
    # 14 compact multi-layered butterhead lettuce heads (front row) + 2 wrap-around heads on the -X back tray!
    for i in range(n_bays):
        bx = x_start + (i + 0.5) * bay_w
        for dy_off, dx_off in ((-0.16, -0.15), (0.14, 0.15)):
            lx = bx + dx_off
            ly = -0.35 + dy_off
            ang0 = rng.uniform(0, math.tau)
            add_foliage_rosette(bm_leaf, (lx, ly, 0.910), radius=0.23 + rng.uniform(-0.02, 0.02),
                                height=0.19 + rng.uniform(-0.02, 0.03), leaves=6, yaw=ang0, droop=0.40)
            add_foliage_rosette(bm_bright, (lx, ly, 0.925), radius=0.14, height=0.16,
                                leaves=5, yaw=ang0 + 0.6, droop=0.18)
    # Plant the -X back-left tray (ahead of the vine trellis) with lush herbs/lettuce too!
    for lx, ly in ((-2.12, 0.36), (-1.82, 0.44)):
        ang0 = rng.uniform(0, math.tau)
        add_foliage_rosette(bm_leaf, (lx, ly, 0.900), radius=0.22, height=0.18, leaves=6, yaw=ang0, droop=0.38)
        add_foliage_rosette(bm_bright, (lx, ly, 0.915), radius=0.13, height=0.15, leaves=5, yaw=ang0 + 0.7, droop=0.18)
    # 10 climbing tomato vines along the trellis (+Y)
    for idx, vx in enumerate(vine_xs):
        vx = float(vx)
        # Main vertical green tomato stem
        add_cylinder(bm_leaf, (vx, ty_mid, 0.90), (vx, ty_mid, 1.80), 0.012, 0.008, segs=5)
        for tier_z in (1.06, 1.32, 1.56, 1.74):
            add_foliage_rosette(bm_leaf, (vx + rng.uniform(-0.03, 0.03), ty_mid + rng.uniform(-0.05, 0.05), tier_z),
                                radius=0.17 + rng.uniform(-0.02, 0.02), height=0.13,
                                leaves=4, yaw=rng.uniform(0, math.tau), droop=0.52)
        # 4 glossy crimson heirloom tomatoes hanging visibly on BOTH front and back of the vine
        for k_t, tz_base in enumerate((1.14, 1.36, 1.54, 1.68)):
            side_y = -0.11 if (k_t + idx) % 2 == 0 else 0.11
            tx = vx + rng.uniform(-0.08, 0.08)
            ty = ty_mid + side_y + rng.uniform(-0.03, 0.03)
            res = bmesh.ops.create_icosphere(bm_tomato, subdivisions=1, radius=0.052 + rng.uniform(-0.006, 0.008))
            bmesh.ops.transform(bm_tomato, matrix=Matrix.Translation((tx, ty, tz_base)), verts=res["verts"])

    objs.append(finalize_part("crops_lettuce", bm_bright, mats["leaf_bright"], smooth=True, sharp_deg=55.0, uv_scale=1.5))
    objs.append(finalize_part("crops_vine_foliage", bm_leaf, mats["leaf"], smooth=True, sharp_deg=55.0, uv_scale=1.5))
    objs.append(finalize_part("crops_tomatoes", bm_tomato, mats["tomato"], smooth=True, sharp_deg=60.0, detail=2))

    # 8. Lean Exolune 3D ground flora props nestled richly across the grow trays (13 placements incl. -X back bay)
    placements = []
    prop_cycle = ["garden_sorrel_wood_round", "garden_fern_wood_arching", "garden_sorrel_wood_round",
                  "garden_sorrel_wood_round", "garden_fern_wood_arching", "garden_grass_meadow_upright"]
    for i in range(12):
        px = -2.20 + i * 0.46 + rng.uniform(-0.04, 0.04)
        py = -0.35 + (0.13 if i % 2 else -0.14)
        pid = prop_cycle[i % len(prop_cycle)]
        sc = 0.28 if "sorrel" in pid else (0.30 if "fern" in pid else 0.32)
        placements.append(flora_item(pid, px, py, 0.90, sc, rng.uniform(-180, 180), sky_vis=0.90, warm_lamp=0.0, ao=0.88))
    placements.append(flora_item("garden_sorrel_wood_round", -1.96, 0.40, 0.89, 0.30, 42.0, sky_vis=0.90, warm_lamp=0.0, ao=0.88))

    return objs, placements


# ===========================================================================
# 2 & 4. PLANTED_BENCH & PLANTED_BENCH_WILD  (Sculpted Ribbon-Loop Benches)
# ===========================================================================
def _build_ribbon_bench(mats, half_x, half_y, max_z, seat_segs, mirror_x=False, wild=False):
    """Build the iconic monolithic sculpted ribbon-loop bench with continuous
    oval planter shoulder, dark-teal inner shell liner, curved honey-oak backrest,
    curved amber LED cove strip, and beveled warm timber cushion seat blocks.

    Canonical orientation (`mirror_x=False`, `planted_bench`):
      - Planter pocket on -X (left), hooded seat cavity on +X (right), open toward -Y.
    Mirrored orientation (`mirror_x=True`, `planted_bench_wild`):
      - Hooded seat cavity on -X (left), wildflower planter on +X (right), open toward -Y.
    """
    objs = []
    sx = -1.0 if mirror_x else 1.0

    # --- A. Continuous Monolithic Ceramic Ribbon Shell (Parametric Loop + Subsurf) ---
    # We construct the bench shell around the XZ teardrop seat cavity (`N_u = 44`),
    # widening the upper-left shoulder smoothly into the rounded oval planter lobe,
    # and recessing the top of that planter shoulder cleanly into a bowl!
    #
    # First define the outer silhouette and inner seat-cavity silhouette in canonical XZ
    # (planter left x < 0, seat hood right x > 0), then mirror X cleanly if mirror_x=True.
    N_u = 44
    outer_xz = []
    inner_xz = []

    # Outer XZ contour (CCW starting from right nose u=0):
    # Right hood nose (+half_x, 0.56) -> tall ergonomic top hood crest (+0.42*half_x, 1.24) ->
    # diagonal planter bridge (-0.52*half_x, 0.72) -> left nose (-half_x, 0.34) ->
    # left ground foot (-0.64*half_x, 0.00) -> central slight arch (+0.05*half_x, 0.12) ->
    # right ground foot (+0.62*half_x, 0.00) -> back to right nose.
    out_ctrl = [
        ( 1.00, 0.58),
        ( 0.94, 0.90),
        ( 0.72, 1.13),
        ( 0.42, 1.25),
        ( 0.08, 1.17),
        (-0.24, 0.96),
        (-0.56, 0.74),
        (-0.86, 0.54),
        (-0.99, 0.36),
        (-0.98, 0.16),
        (-0.82, 0.02),
        (-0.56, 0.00),
        (-0.28, 0.03),
        ( 0.04, 0.12),
        ( 0.36, 0.06),
        ( 0.60, 0.00),
        ( 0.84, 0.04),
        ( 0.97, 0.26),
    ]
    # Inner seat cavity teardrop contour (generous open hood arch showcasing curved oak backrest & LED cove!)
    in_ctrl = [
        ( 0.89, 0.56),
        ( 0.83, 0.82),
        ( 0.65, 1.02),
        ( 0.39, 1.11),
        ( 0.11, 1.01),
        (-0.13, 0.79),
        (-0.29, 0.57),
        (-0.37, 0.41),
        (-0.40, 0.30),
        (-0.36, 0.20),
        (-0.24, 0.17),
        (-0.08, 0.18),
        ( 0.12, 0.21),
        ( 0.34, 0.23),
        ( 0.56, 0.24),
        ( 0.74, 0.25),
        ( 0.85, 0.31),
        ( 0.89, 0.43),
    ]

    def sample_closed_catmull(ctrl, n_out):
        m = len(ctrl)
        pts = []
        for k in range(n_out):
            ft = (k / n_out) * m
            i = int(math.floor(ft)) % m
            t = ft - math.floor(ft)
            p0 = Vector(ctrl[(i - 1) % m])
            p1 = Vector(ctrl[i])
            p2 = Vector(ctrl[(i + 1) % m])
            p3 = Vector(ctrl[(i + 2) % m])
            t2, t3 = t * t, t * t * t
            p = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
            pts.append((p.x, p.y))
        return pts

    raw_out = sample_closed_catmull(out_ctrl, N_u)
    raw_in = sample_closed_catmull(in_ctrl, N_u)

    hood_scale_z = 1.01 if not wild else 1.00
    for (ox, oz), (ix, iz) in zip(raw_out, raw_in):
        outer_xz.append((ox * half_x, max(0.0, oz * hood_scale_z)))
        inner_xz.append((ix * half_x, max(0.14, iz * hood_scale_z)))

    # Build continuous thick sculpted C-loop ceramic shell:
    bm_shell = bmesh.new()
    rings = []
    for i in range(N_u):
        ox, oz = outer_xz[i]
        ix, iz = inner_xz[i]
        x_norm = min(1.0, abs(ox) / (half_x * 1.02))
        y_cap = half_y * math.sqrt(max(0.28, 1.0 - 0.46 * (x_norm ** 3.2)))
        y_in_front = -y_cap * 0.86
        y_in_back = y_cap * 0.64

        planter_u = 0.0
        if ox < -0.04 * half_x and oz > 0.34:
            u_x = (ox - (-0.92 * half_x)) / (0.82 * half_x)
            if 0.0 < u_x < 1.0:
                planter_u = math.sin(math.pi * u_x) ** 1.15
                planter_u *= min(1.0, max(0.0, (oz - 0.36) / 0.16))

        def pt(f, y, dz=0.0):
            px = ix + (ox - ix) * f
            pz = max(0.0, iz + (oz - iz) * f + dz)
            return bm_shell.verts.new((px * sx, y, pz))

        drop = -0.24 * planter_u
        v0 = pt(0.00, y_in_back)                       # inner cavity back edge
        v1 = pt(0.00, -0.05 * y_cap)                   # inner cavity mid
        v2 = pt(0.02, y_in_front)                      # inner front aperture lip
        v3 = pt(0.26, -y_cap * 0.96)                   # front rounded bevel lip
        v4 = pt(0.76, -y_cap * 1.00)                   # front outer cheek
        v5 = pt(1.00, -y_cap * 0.72)                   # outer front-top rim
        v6 = pt(1.00, -y_cap * 0.36, dz=drop * 0.88)   # outer planter pocket front slope
        v7 = pt(1.00,  0.00,         dz=drop * 1.00)   # outer planter pocket center trough
        v8 = pt(1.00,  y_cap * 0.36, dz=drop * 0.88)   # outer planter pocket back slope
        v9 = pt(1.00,  y_cap * 0.74)                   # outer back-top rim
        v10 = pt(0.72, y_cap * 1.02)                   # back outer cheek (generous solid rear thickness!)
        v11 = pt(0.24, y_cap * 0.96)                   # back rounding into rear dome
        rings.append([v0, v1, v2, v3, v4, v5, v6, v7, v8, v9, v10, v11])

    m_sec = len(rings[0])
    for i in range(N_u):
        inext = (i + 1) % N_u
        r0, r1 = rings[i], rings[inext]
        for j in range(m_sec):
            jnext = (j + 1) % m_sec
            bm_shell.faces.new((r0[j], r1[j], r1[jnext], r0[jnext]))

    # Close the back (+Y) of the seat cavity smoothly with a domed monolithic rear panel (solidly behind backrest!)
    cx_in = sum(p[0] for p in inner_xz) / N_u
    cz_in = sum(p[1] for p in inner_xz) / N_u
    mid_ring = []
    for i in range(N_u):
        ix, iz = inner_xz[i]
        mx = 0.5 * (ix + cx_in)
        mz = 0.5 * (iz + cz_in)
        mid_ring.append(bm_shell.verts.new((mx * sx, half_y * 0.84, mz)))
    center_back = bm_shell.verts.new((cx_in * sx, half_y * 0.90, cz_in))
    for i in range(N_u):
        inext = (i + 1) % N_u
        bm_shell.faces.new((rings[i][0], mid_ring[i], mid_ring[inext], rings[inext][0]))
        bm_shell.faces.new((mid_ring[i], center_back, mid_ring[inext]))

    # Ensure exact grounding Z_min == 0.000
    min_z_shell = min(v.co.z for v in bm_shell.verts)
    for v in bm_shell.verts:
        v.co.z -= min_z_shell
    if mirror_x:
        bmesh.ops.reverse_faces(bm_shell, faces=bm_shell.faces)
    objs.append(finalize_part("bench_ceramic_ribbon", bm_shell, mats["ceramic"],
                              smooth=True, sharp_deg=48.0, uv_scale=0.55, subsurf=1))

    # --- B. Deep Anodized Dark-Teal Recessed Inner Shell Liner (Strictly inside ceramic lip & rear dome!) ---
    bm_teal = bmesh.new()
    teal_rings = []
    for i in range(N_u):
        ix, iz = inner_xz[i]
        dx = ix - cx_in
        dz = iz - cz_in
        # Strictly tucked INSIDE the inner ceramic cavity (zero outer/rear bleed!)
        p_out = (ix - dx * 0.015, iz - dz * 0.015)
        p_in = (ix - dx * 0.085, iz - dz * 0.085)
        x_norm = min(1.0, abs(ix) / (half_x * 1.02))
        y_cap = half_y * math.sqrt(max(0.28, 1.0 - 0.46 * (x_norm ** 3.2)))
        # Start cleanly recessed behind front lip (-0.68) and stop well clear of rear ceramic dome (+0.48)
        yf = -y_cap * 0.68
        yb = y_cap * 0.48
        v0 = bm_teal.verts.new((p_out[0] * sx, yb, p_out[1]))
        v1 = bm_teal.verts.new((p_out[0] * sx, yf, p_out[1]))
        v2 = bm_teal.verts.new((p_in[0] * sx,  yf + 0.025, p_in[1]))
        v3 = bm_teal.verts.new((p_in[0] * sx,  yb, p_in[1]))
        teal_rings.append([v0, v1, v2, v3])
    for i in range(N_u):
        inext = (i + 1) % N_u
        r0, r1 = teal_rings[i], teal_rings[inext]
        for j in range(4):
            jnext = (j + 1) % 4
            bm_teal.faces.new((r0[j], r1[j], r1[jnext], r0[jnext]))

    # Teal under-seat support plinth beam spanning cleanly beneath the seat cushions
    seat_x0 = -0.34 * half_x
    seat_x1 = 0.83 * half_x
    seat_xc = 0.5 * (seat_x0 + seat_x1)
    seat_len = seat_x1 - seat_x0
    add_box(bm_teal, (seat_xc * sx, -0.06, 0.285), (seat_len * 0.94, half_y * 1.04, 0.115), bevel=0.02, bevel_segs=1)
    if mirror_x:
        bmesh.ops.reverse_faces(bm_teal, faces=bm_teal.faces)
    objs.append(finalize_part("bench_teal_liner", bm_teal, mats["teal"], smooth=True, sharp_deg=44.0, uv_scale=0.65))

    # --- C. Curved Warm Honey-Oak Backrest Wall inside the Hood (Zero gaps & zero rear pokethrough!) ---
    bm_back = bmesh.new()
    n_bk = 24
    bk_xs = np.linspace(-0.28 * half_x, 0.81 * half_x, n_bk)
    front_bot, front_top, back_bot, back_top = [], [], [], []
    for k, bx in enumerate(bk_xs):
        t = k / (n_bk - 1)
        # Upper arch z hugging right up into the teal inner arch so zero gap peeks behind the backrest!
        z_top = (0.48 + 0.56 * math.sin(math.pi * (0.10 + 0.82 * t))) * hood_scale_z
        # Ergonomic concave timber backrest strictly well inside the ceramic back wall (y <= +0.44*half_y!)
        y_f = half_y * (0.28 + 0.11 * (2 * t - 1) ** 2)
        y_b = y_f + 0.055
        z_b = 0.30
        front_bot.append(bm_back.verts.new((float(bx) * sx, y_f, z_b)))
        front_top.append(bm_back.verts.new((float(bx) * sx, y_f + 0.04, z_top)))
        back_bot.append(bm_back.verts.new((float(bx) * sx, y_b, z_b)))
        back_top.append(bm_back.verts.new((float(bx) * sx, y_b + 0.03, z_top)))
    for k in range(n_bk - 1):
        bm_back.faces.new((front_bot[k], front_bot[k + 1], front_top[k + 1], front_top[k]))
        bm_back.faces.new((back_bot[k + 1], back_bot[k], back_top[k], back_top[k + 1]))
        bm_back.faces.new((front_top[k], front_top[k + 1], back_top[k + 1], back_top[k]))
        bm_back.faces.new((back_bot[k], back_bot[k + 1], front_bot[k + 1], front_bot[k]))
    bm_back.faces.new((back_bot[0], front_bot[0], front_top[0], back_top[0]))
    bm_back.faces.new((front_bot[-1], back_bot[-1], back_top[-1], front_top[-1]))
    if mirror_x:
        bmesh.ops.reverse_faces(bm_back, faces=bm_back.faces)
    objs.append(finalize_part("bench_oak_backrest", bm_back, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6))

    # --- D. Glowing Curved Warm-Amber LED Cove Strip along Upper Hood Arch (Dramatically visible!) ---
    bm_led = bmesh.new()
    led_pts = []
    for k in range(20):
        t = k / 19.0
        lx = (-0.06 + 0.84 * t) * half_x
        lz = (0.52 + 0.52 * math.sin(math.pi * (0.18 + 0.74 * t))) * hood_scale_z + 0.015
        ly = half_y * (0.24 + 0.10 * (2 * t - 1) ** 2)
        led_pts.append((lx * sx, ly, lz))
    add_tube_along_path(bm_led, led_pts, 0.020, segs=6)
    objs.append(finalize_part("bench_led_cove", bm_led, mats["led"], smooth=True, sharp_deg=50.0))

    # --- E. Segmented Beveled Warm Timber Cushion Bench Seat Blocks (Z_top = 0.455 m) ---
    bm_seat = bmesh.new()
    gap = 0.015
    seg_w = (seat_len - gap * (seat_segs - 1)) / seat_segs
    seat_depth = half_y * 1.06
    for i in range(seat_segs):
        cx_s = seat_x0 + (i + 0.5) * seg_w + i * gap
        d_scale = 0.90 if (i == 0 or i == seat_segs - 1) else 1.0
        add_box(bm_seat, (cx_s * sx, -0.09, 0.395),
                (seg_w, seat_depth * d_scale, 0.125), bevel=0.024, bevel_segs=2)
    objs.append(finalize_part("bench_timber_seat", bm_seat, mats["cedar"] if wild else mats["oak"],
                              smooth=True, sharp_deg=38.0, uv_scale=0.85))

    # --- F. Recessed Planter Dark Farm-Soil Mound & Subtle Organic Moss Cushion (ZERO origami!) ---
    bm_soil = bmesh.new()
    n_rad, n_ang = 4, 20
    px_c = -0.52 * half_x
    rx_p = 0.39 * half_x
    ry_p = 0.42 * half_y
    soil_rings = []
    for ir in range(1, n_rad + 1):
        rf = ir / n_rad
        ring = []
        for ia in range(n_ang):
            a = math.tau * ia / n_ang
            px = px_c + rx_p * rf * math.cos(a)
            py = ry_p * rf * math.sin(a)
            slope_z = (0.44 + 0.42 * ((px - (-0.92 * half_x)) / (0.82 * half_x))) * hood_scale_z
            dome = 0.07 * (1.0 - rf * rf)
            ring.append(bm_soil.verts.new((px * sx, py, slope_z - 0.06 + dome)))
        soil_rings.append(ring)
    center_s = bm_soil.verts.new((px_c * sx, 0.0, (0.44 + 0.42 * 0.48) * hood_scale_z + 0.01))
    for ia in range(n_ang):
        ian = (ia + 1) % n_ang
        bm_soil.faces.new((center_s, soil_rings[0][ia], soil_rings[0][ian]))
    for r0, r1 in zip(soil_rings, soil_rings[1:]):
        for ia in range(n_ang):
            ian = (ia + 1) % n_ang
            bm_soil.faces.new((r0[ia], r1[ia], r1[ian], r0[ian]))
    bm_soil.faces.new(list(reversed(soil_rings[-1])))
    if mirror_x:
        bmesh.ops.reverse_faces(bm_soil, faces=bm_soil.faces)
    objs.append(finalize_part("bench_planter_soil", bm_soil, mats["soil"], smooth=True, sharp_deg=50.0, uv_scale=1.2))

    # Subtle low organic moss groundcover pillows hugging the dark soil bed (for >56 m lush read!)
    bm_moss = bmesh.new()
    rng = random.Random(202 if not wild else 404)

    def planter_z(px_canon):
        u = max(0.0, min(1.0, (px_canon - (-0.92 * half_x)) / (0.82 * half_x)))
        return (0.44 + 0.42 * u) * hood_scale_z - 0.03

    for idx_m, (fx, py, rxm, rym, rzm) in enumerate([
        (-0.34,  0.04, 0.24, 0.20, 0.09),
        (-0.54, -0.04, 0.28, 0.22, 0.10),
        (-0.74,  0.03, 0.22, 0.18, 0.08),
        (-0.46,  0.12, 0.20, 0.16, 0.08),
        (-0.66, -0.10, 0.20, 0.16, 0.08),
    ]):
        px_c = fx * half_x
        add_moss_pillow(bm_moss, (px_c * sx, py, planter_z(px_c) - 0.01), rxm, rym, rzm, seed=30 + idx_m)
    objs.append(finalize_part("bench_planter_moss", bm_moss, mats["moss"], smooth=True, sharp_deg=55.0, uv_scale=1.5))

    # --- G. Lush Overlapping Exolune 3D Flora Props (`props.json`) ---
    placements = []
    if not wild:
        spec_props = [
            ("garden_fern_wood_arching",   -0.36,  0.08, 0.54),
            ("garden_sorrel_wood_round",   -0.52,  0.08, 0.46),
            ("garden_fern_wood_arching",   -0.26, -0.04, 0.48),
            ("garden_fern_wood_arching",   -0.60,  0.00, 0.44),
            ("garden_flower_wood_violet",  -0.74, -0.10, 0.46),
            ("garden_flower_wood_violet",  -0.62, -0.14, 0.48),
            ("garden_flower_wood_anemone", -0.82,  0.00, 0.36),
            ("garden_grass_wood_arching",  -0.46, -0.14, 0.44),
            ("garden_sorrel_wood_round",   -0.72,  0.10, 0.38),
            ("garden_flower_wood_violet",  -0.42, -0.10, 0.44),
            ("garden_sorrel_wood_round",   -0.84, -0.06, 0.30),
        ]
    else:
        spec_props = [
            ("garden_grass_meadow_upright", -0.56,  0.04, 0.66),
            ("garden_grass_wood_arching",   -0.42,  0.08, 0.60),
            ("garden_grass_meadow_upright", -0.72,  0.02, 0.58),
            ("garden_grass_meadow_upright", -0.30,  0.02, 0.54),
            ("garden_flower_wood_violet",   -0.78, -0.08, 0.46),
            ("garden_flower_wood_anemone",  -0.64, -0.10, 0.48),
            ("garden_flower_wood_anemone",  -0.48, -0.10, 0.50),
            ("garden_grass_wood_arching",   -0.28,  0.06, 0.52),
            ("garden_flower_wood_violet",   -0.38, -0.08, 0.48),
            ("garden_sorrel_wood_round",    -0.84,  0.04, 0.34),
            ("garden_grass_meadow_upright", -0.20, -0.02, 0.46),
            ("garden_flower_wood_anemone",  -0.52,  0.10, 0.44),
        ]
    for pid, fx, py, sc in spec_props:
        px_c = fx * half_x
        pz = planter_z(px_c)
        placements.append(flora_item(pid, px_c * sx, py, pz, sc, rng.uniform(-180, 180),
                                     sky_vis=0.88, warm_lamp=0.0, ao=0.88))

    return objs, placements


def build_planted_bench(mats):
    return _build_ribbon_bench(mats, half_x=1.74, half_y=0.675, max_z=1.29,
                               seat_segs=9, mirror_x=False, wild=False)


def build_planted_bench_wild(mats):
    return _build_ribbon_bench(mats, half_x=1.83, half_y=0.580, max_z=1.29,
                               seat_segs=11, mirror_x=True, wild=True)


# ===========================================================================
# 3. AGRI_CANOPY  (13.54 x 7.77 x 6.00 m, kind=canopy, 76 inst.)
# ===========================================================================
def build_agri_canopy(mats):
    """Sculptural cantilevered solarpunk solar-tree canopy with monolithic stone-ivory
    planter bed, twin-ribbed ceramic & anodized teal sweeping trunk, and 3 overlapping
    winged photovoltaic canopy petals with glowing golden ribbed soffits."""
    objs = []

    # 1. Chamfered Monolithic Stone-Ivory Planter Curb Bed (X=[-6.45, +3.75], Y=[-2.55, +2.55], Z=[0.000, 0.44])
    bm_curb = bmesh.new()
    bed_cx, bed_hx, bed_hy = -1.35, 5.10, 2.55
    bed_loop = add_rounded_rect_loop(bed_cx, 0.0, bed_hx, bed_hy, r=0.42, corner_segs=4)
    curb_prof = [
        (-0.34, 0.000),
        ( 0.00, 0.000),
        ( 0.00, 0.40),
        (-0.04, 0.44),
        (-0.32, 0.44),
        (-0.36, 0.40),
        (-0.36, 0.24),
    ]
    add_extruded_profile_loop(bm_curb, bed_loop, curb_prof, close_bottom=True, close_top=True)
    objs.append(finalize_part("planter_curb_ceramic", bm_curb, mats["ceramic"], smooth=True, sharp_deg=36.0, uv_scale=0.45))

    # Recessed architectural stone panel joints on planter curb
    bm_seam = bmesh.new()
    for sx in np.linspace(-5.6, 3.0, 9):
        add_box(bm_seam, (float(sx), -bed_hy - 0.003, 0.22), (0.018, 0.008, 0.39))
        add_box(bm_seam, (float(sx),  bed_hy + 0.003, 0.22), (0.018, 0.008, 0.39))
    objs.append(finalize_part("planter_curb_seams", bm_seam, mats["ceramic_seam"], smooth=False, detail=3))

    # Contoured dark garden soil bed inside the planter curb
    bm_soil = bmesh.new()
    nx, ny = 14, 7
    grid = []
    for ix in range(nx):
        u = ix / (nx - 1)
        px = (bed_cx - bed_hx + 0.30) + u * (2 * bed_hx - 0.60)
        row = []
        for iy in range(ny):
            v = iy / (ny - 1)
            py = (-bed_hy + 0.30) + v * (2 * bed_hy - 0.60)
            edge = min(u, 1 - u, v, 1 - v)
            dome = 0.12 * math.sin(math.pi * min(1.0, edge * 3.0)) + 0.03 * math.sin(px * 0.9) * math.cos(py * 1.1)
            row.append(bm_soil.verts.new((px, py, 0.30 + dome)))
        grid.append(row)
    for ix in range(nx - 1):
        for iy in range(ny - 1):
            bm_soil.faces.new((grid[ix][iy], grid[ix + 1][iy], grid[ix + 1][iy + 1], grid[ix][iy + 1]))
    objs.append(finalize_part("planter_soil_bed", bm_soil, mats["soil"], smooth=True, sharp_deg=50.0, uv_scale=0.75))

    # 2. Sweeping Cantilevered Twin-Ribbed Solar-Tree Trunk (Ceramic Outer Ribs + Recessed Teal Core/Fins)
    # Cubic Bezier spine sweeping from X=-4.65 (Z=0.0) curving back to -5.1, then sweeping powerfully forward to (-0.6, 0, 4.55)
    def bezier3(p0, p1, p2, p3, t):
        u = 1.0 - t
        return (Vector(p0) * (u**3) + Vector(p1) * (3 * u**2 * t)
                + Vector(p2) * (3 * u * t**2) + Vector(p3) * (t**3))

    def build_ribbed_beam(bm_cer, bm_tl, p0, p1, p2, p3, w_start, w_end, h_start, h_end, steps=18, add_rear_fin=False):
        pts = [bezier3(p0, p1, p2, p3, i / (steps - 1)) for i in range(steps)]
        cer_rings = []
        teal_rings = []
        for i, p in enumerate(pts):
            t = i / (steps - 1)
            tang = (pts[min(steps - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
            # Keep horizontal lateral axis cleanly aligned with world Y
            side = Vector((0, 1, 0))
            norm = side.cross(tang).normalized()  # points roughly toward +X / -Z (concave inner arch)
            w = w_start * (1 - t) + w_end * t
            h = h_start * (1 - t) + h_end * t
            # Flared architectural foot at base
            flare = 1.0 + 0.42 * ((1.0 - t) ** 3.0) if add_rear_fin else 1.0
            wh = w * 0.5 * flare
            hh = h * 0.5 * flare

            # Outer sculptural chamfered octagonal ceramic casing (8 pts)
            prof_cer = [
                (-wh * 0.72, -hh),
                ( wh * 0.72, -hh),
                ( wh * 1.00, -hh * 0.48),
                ( wh * 1.00,  hh * 0.48),
                ( wh * 0.72,  hh),
                (-wh * 0.72,  hh),
                (-wh * 1.00,  hh * 0.48),
                (-wh * 1.00, -hh * 0.48),
            ]
            cer_rings.append([bm_cer.verts.new(p + side * sy + norm * sn) for sy, sn in prof_cer])

            # Recessed anodized dark-teal inner arch web (hugging the concave underside + sides!)
            # Sits slightly proud laterally inside a step, and sweeps smoothly along inner & outer arch
            fin_ext = (0.48 * (1.0 - t) ** 1.4 + 0.14) if add_rear_fin else 0.16
            prof_tl = [
                (-wh * 0.84, -hh * 0.35),
                ( wh * 0.84, -hh * 0.35),
                ( wh * 0.84,  hh * (1.0 + fin_ext)),
                (-wh * 0.84,  hh * (1.0 + fin_ext)),
            ]
            teal_rings.append([bm_tl.verts.new(p + side * sy + norm * sn) for sy, sn in prof_tl])

        for rings, bm_target in ((cer_rings, bm_cer), (teal_rings, bm_tl)):
            m = len(rings[0])
            for r0, r1 in zip(rings, rings[1:]):
                for k in range(m):
                    kn = (k + 1) % m
                    bm_target.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            bm_target.faces.new(list(reversed(rings[0])))
            bm_target.faces.new(rings[-1])

    bm_trunk_cer = bmesh.new()
    bm_trunk_teal = bmesh.new()
    # Main sweeping C-arch trunk anchored solidly at Z=0.0 inside planter bed (graceful subsurf-faired arch!)
    build_ribbed_beam(
        bm_trunk_cer, bm_trunk_teal,
        p0=(-4.55, 0.0, 0.00), p1=(-5.45, 0.0, 1.80), p2=(-3.80, 0.0, 4.15), p3=(-1.25, 0.0, 4.82),
        w_start=2.10, w_end=1.30, h_start=1.30, h_end=0.64, steps=16, add_rear_fin=True,
    )
    # Sleek tapered dark-teal dorsal buttress fin curving cleanly along back (-X) of trunk base (tucked cleanly inside ceramic ribs!)
    fin_steps = 12
    fin_rings = []
    for i in range(fin_steps):
        t = i / (fin_steps - 1)
        p = bezier3((-5.08, 0.0, 0.00), (-5.58, 0.0, 1.55), (-4.22, 0.0, 3.65), (-2.15, 0.0, 4.68), t)
        w = 0.56 * (1 - 0.58 * t)
        d = 0.52 * ((1 - t) ** 1.35) + 0.08
        fin_rings.append([
            bm_trunk_teal.verts.new((p.x - d, -w * 0.25, p.z)),
            bm_trunk_teal.verts.new((p.x - d,  w * 0.25, p.z)),
            bm_trunk_teal.verts.new((p.x + 0.36,  w * 0.62, p.z)),
            bm_trunk_teal.verts.new((p.x + 0.36, -w * 0.62, p.z)),
        ])
    for r0, r1 in zip(fin_rings, fin_rings[1:]):
        for k in range(4):
            kn = (k + 1) % 4
            bm_trunk_teal.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_trunk_teal.faces.new(list(reversed(fin_rings[0])))
    bm_trunk_teal.faces.new(fin_rings[-1])

    # 3 sculpted branch arms radiating cleanly from upper trunk into the 3 winged canopy petals
    build_ribbed_beam(
        bm_trunk_cer, bm_trunk_teal,
        p0=(-2.10, 0.0, 4.45), p1=(-1.98, 0.12, 4.82), p2=(-1.88, 0.18, 5.06), p3=(-1.80, 0.22, 5.22),
        w_start=1.10, w_end=1.32, h_start=0.50, h_end=0.30, steps=8,
    )
    build_ribbed_beam(
        bm_trunk_cer, bm_trunk_teal,
        p0=(-1.45, -0.18, 4.68), p1=(0.05, -0.45, 4.80), p2=(1.40, -0.68, 4.92), p3=(2.75, -0.82, 5.05),
        w_start=0.90, w_end=0.58, h_start=0.40, h_end=0.20, steps=10,
    )
    build_ribbed_beam(
        bm_trunk_cer, bm_trunk_teal,
        p0=(-1.60, 0.22, 4.25), p1=(-0.45, 0.65, 4.18), p2=(0.60, 0.96, 4.14), p3=(1.60, 1.18, 4.16),
        w_start=0.86, w_end=0.54, h_start=0.38, h_end=0.18, steps=10,
    )
    for bm_t in (bm_trunk_cer, bm_trunk_teal):
        for v in bm_t.verts:
            if v.co.z < 0.0:
                v.co.z = 0.0
    objs.append(finalize_part("trunk_ceramic_ribs", bm_trunk_cer, mats["ceramic"], smooth=True, sharp_deg=44.0, uv_scale=0.40))
    objs.append(finalize_part("trunk_teal_webs", bm_trunk_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.50))

    # 3. Three Overlapping Aerodynamic Winged Photovoltaic Canopy Petals (clean layered stagger, ZERO rim clips!)
    bm_wing_cer = bmesh.new()
    bm_wing_pv = bmesh.new()
    bm_wing_frame = bmesh.new()
    bm_wing_led = bmesh.new()
    bm_wing_ribs = bmesh.new()

    petals = [
        # (center_xyz, rx, ry, pitch_deg, roll_deg, dome_h, thick_hub, yaw_deg)
        # Main broad crown petal (highest upper-left dome: X=-6.75..+2.7, Z~5.96)
        ((-2.02,  0.22, 5.26), 4.74, 3.56,  3.5, -2.5, 0.72, 0.30,  4.0),
        # Soaring right-front wing petal (cleanly staggered BELOW/FORWARD of main crown, sweeping UP to X=+6.77, Z=5.82!)
        (( 3.05, -0.82, 4.92), 3.74, 3.00, -8.5,  3.5, 0.56, 0.24, -7.0),
        # Lower nested right-back wing petal (cleanly staggered beneath at Z=4.14)
        (( 1.65,  1.25, 4.10), 3.22, 2.60, -2.0, -4.0, 0.42, 0.22, 12.0),
    ]

    for (pcx, pcy, pcz), rx, ry, pitch_d, roll_d, dome_h, thick_h, yaw_d in petals:
        R_mat = (Euler((math.radians(roll_d), math.radians(pitch_d), math.radians(yaw_d)), "XYZ").to_matrix().to_4x4())
        T_mat = Matrix.Translation((pcx, pcy, pcz)) @ R_mat
        n_ang = 32

        def wing_pt(rf, ang, surface="top", dz_off=0.0):
            # Subtle organic leaf-wing teardrop taper along +X
            ca, sa = math.cos(ang), math.sin(ang)
            y_taper = 1.0 - 0.14 * ca * (rf ** 1.2)
            lx = rx * rf * ca
            ly = ry * rf * sa * y_taper
            camber = dome_h * (1.0 - rf * rf)
            if surface == "top":
                lz = camber + dz_off
            elif surface == "rim":
                lz = camber - 0.04 + dz_off
            else:
                # Concave underside pocket
                pocket = thick_h * (1.0 - 0.68 * rf * rf)
                lz = camber - pocket + dz_off
            return T_mat @ Vector((lx, ly, lz))

        # Sculpted monolithic ceramic wing shell (closed solid airfoil with recessed underside pocket)
        r_top = [0.001, 0.46, 0.82, 0.94, 1.00]
        r_bot = [1.00, 0.94, 0.80, 0.44, 0.001]
        # Top rings from hub outward -> rim -> bottom rings back to hub
        ring_verts = []
        for rf in r_top[1:-1]:
            ring_verts.append([bm_wing_cer.verts.new(wing_pt(rf, math.tau * k / n_ang, "top")) for k in range(n_ang)])
        # Crisp rounded aerodynamic wing leading/trailing rim (2 rings)
        ring_verts.append([bm_wing_cer.verts.new(wing_pt(1.00, math.tau * k / n_ang, "top", -0.02)) for k in range(n_ang)])
        ring_verts.append([bm_wing_cer.verts.new(wing_pt(1.00, math.tau * k / n_ang, "rim", -0.055)) for k in range(n_ang)])
        for rf in r_bot[1:-1]:
            ring_verts.append([bm_wing_cer.verts.new(wing_pt(rf, math.tau * k / n_ang, "bot")) for k in range(n_ang)])

        top_hub = bm_wing_cer.verts.new(wing_pt(0.0, 0.0, "top"))
        bot_hub = bm_wing_cer.verts.new(wing_pt(0.0, 0.0, "bot"))
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_wing_cer.faces.new((top_hub, ring_verts[0][k], ring_verts[0][kn]))
            bm_wing_cer.faces.new((bot_hub, ring_verts[-1][kn], ring_verts[-1][k]))
        for r0, r1 in zip(ring_verts, ring_verts[1:]):
            for k in range(n_ang):
                kn = (k + 1) % n_ang
                bm_wing_cer.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

        # Conforming Top Photovoltaic Solar Array (`b1_solar`, role=3) sitting cleanly +16mm above wing top
        pv_rings = []
        for rf in (0.30, 0.60, 0.84):
            pv_rings.append([bm_wing_pv.verts.new(wing_pt(rf, math.tau * k / n_ang, "top", 0.018)) for k in range(n_ang)])
        pv_hub = bm_wing_pv.verts.new(wing_pt(0.0, 0.0, "top", 0.018))
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_wing_pv.faces.new((pv_hub, pv_rings[0][k], pv_rings[0][kn]))
        for r0, r1 in zip(pv_rings, pv_rings[1:]):
            for k in range(n_ang):
                kn = (k + 1) % n_ang
                bm_wing_pv.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

        # Brushed steel perimeter frame collar hugging the PV laminate edge (rf = 0.835..0.895)
        f_in_t = [bm_wing_frame.verts.new(wing_pt(0.835, math.tau * k / n_ang, "top", 0.024)) for k in range(n_ang)]
        f_out_t = [bm_wing_frame.verts.new(wing_pt(0.895, math.tau * k / n_ang, "top", 0.020)) for k in range(n_ang)]
        f_out_b = [bm_wing_frame.verts.new(wing_pt(0.900, math.tau * k / n_ang, "top", -0.002)) for k in range(n_ang)]
        f_in_b = [bm_wing_frame.verts.new(wing_pt(0.830, math.tau * k / n_ang, "top", -0.002)) for k in range(n_ang)]
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_wing_frame.faces.new((f_in_t[k], f_out_t[k], f_out_t[kn], f_in_t[kn]))
            bm_wing_frame.faces.new((f_out_t[k], f_out_b[k], f_out_b[kn], f_out_t[kn]))
            bm_wing_frame.faces.new((f_in_b[k], f_in_t[k], f_in_t[kn], f_in_b[kn]))

        # Glowing warm-amber recessed concave soffit panel on underside (rf <= 0.76, offset -10mm below bot)
        led_rings = []
        for rf in (0.36, 0.74):
            led_rings.append([bm_wing_led.verts.new(wing_pt(rf, math.tau * k / n_ang, "bot", -0.012)) for k in range(n_ang)])
        led_hub = bm_wing_led.verts.new(wing_pt(0.0, 0.0, "bot", -0.012))
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            # Face downward
            bm_wing_led.faces.new((led_hub, led_rings[0][kn], led_rings[0][k]))
        for r0, r1 in zip(led_rings, led_rings[1:]):
            for k in range(n_ang):
                kn = (k + 1) % n_ang
                bm_wing_led.faces.new((r0[kn], r1[kn], r1[k], r0[k]))

        # Sculpted concentric warm wave diffuser ribs across the golden underside soffit!
        for rf_rib in (0.32, 0.54, 0.75):
            rib_pts = [wing_pt(rf_rib, math.tau * k / 24, "bot", -0.028) for k in range(25)]
            add_tube_along_path(bm_wing_ribs, rib_pts, 0.026, segs=5, cap_start=False, cap_end=False)

    # Clamp peak Z cleanly to 6.000 m if tiny overshoot
    max_z_wing = max(v.co.z for bm_w in (bm_wing_cer, bm_wing_pv, bm_wing_frame) for v in bm_w.verts)
    if max_z_wing > 6.02:
        dz = 6.00 - max_z_wing
        for bm_w in (bm_wing_cer, bm_wing_pv, bm_wing_frame, bm_wing_led, bm_wing_ribs):
            for v in bm_w.verts:
                v.co.z += dz

    objs.append(finalize_part("canopy_wings_ceramic", bm_wing_cer, mats["ceramic"], smooth=True, sharp_deg=44.0, uv_scale=0.35))
    objs.append(finalize_part("canopy_wings_solar", bm_wing_pv, mats["solar"], smooth=True, sharp_deg=45.0,
                              uv_scale=0.35, planar_uv=True))
    objs.append(finalize_part("canopy_wings_pv_frame", bm_wing_frame, mats["steel"], smooth=True, sharp_deg=36.0, uv_scale=0.8))
    objs.append(finalize_part("canopy_soffit_led", bm_wing_led, mats["led"], smooth=True, sharp_deg=50.0))
    objs.append(finalize_part("canopy_soffit_ribs", bm_wing_ribs, mats["ceramic_seam"], smooth=True, sharp_deg=45.0, detail=2))

    # 4. Lush Overlapping Exolune 3D Flora Props (`props.json`, 18 rich clusters directly in dark `farm_soil` — ZERO faceted pads!)
    rng = random.Random(303)
    prop_specs = [
        ("garden_fern_wood_arching",    -5.70, -1.45, 0.78),
        ("garden_flower_wood_violet",   -5.65,  1.45, 0.66),
        ("garden_sorrel_wood_round",    -2.95, -1.50, 0.72),
        ("garden_fern_wood_arching",    -2.75,  1.40, 0.84),
        ("garden_flower_wood_violet",   -2.10, -0.25, 0.68),
        ("garden_flower_wood_violet",   -1.85, -1.35, 0.68),
        ("garden_fern_wood_arching",    -1.15,  0.35, 0.86),
        ("garden_grass_wood_arching",   -1.10,  1.45, 0.76),
        ("garden_flower_wood_anemone",  -0.30, -1.45, 0.64),
        ("garden_sorrel_wood_round",     0.15, -0.35, 0.74),
        ("garden_flower_wood_violet",    0.35,  1.25, 0.72),
        ("garden_fern_wood_arching",     1.05, -1.30, 0.84),
        ("garden_fern_wood_arching",     1.35,  1.25, 0.82),
        ("garden_flower_wood_violet",    1.65, -0.10, 0.70),
        ("garden_grass_meadow_upright",  2.40,  1.15, 0.78),
        ("garden_flower_wood_anemone",   2.55, -1.20, 0.64),
        ("garden_sorrel_wood_round",     2.85,  0.15, 0.68),
        ("garden_grass_wood_arching",   -0.45,  0.90, 0.72),
    ]
    placements = [flora_item(pid, gx, gy, 0.38, sc, rng.uniform(-180, 180), sky_vis=0.84, warm_lamp=0.05, ao=0.86)
                  for pid, gx, gy, sc in prop_specs]

    return objs, placements


# ===========================================================================
# 5. INSECT_HOTEL  (1.76 x 1.04 x 2.60 m, kind=insect_hotel, 61 inst.)
# ===========================================================================
def build_insect_hotel(mats):
    """Tall sweeping S-curved monolithic ivory ceramic biodiversity stele with
    curved shelf compartments, twin pitched oak birdhouses, hollow bamboo reeds,
    perforated terracotta clay brick, drilled wood logs, terracotta pipes,
    recessed dark-teal & warm-amber LED accents, and base + green-roof plantings."""
    objs = []

    # Helper functions for the sweeping S-curved stele edges (Z from 0.32 to 2.52)
    def stele_xL(z):
        s = max(0.0, min(1.0, (z - 0.32) / 1.84))
        return -0.76 + 0.16 * math.sin(math.pi * s) - 0.08 * (s ** 2.2)

    def stele_xR(z):
        s = max(0.0, min(1.0, (z - 0.32) / 2.20))
        return 0.68 - 0.04 * math.sin(math.pi * s) + 0.20 * (s ** 2.6)

    def crown_z(x):
        # Slanted green-roof crown rising gracefully from (-0.84, 2.14) to (+0.88, 2.52)
        t = max(0.0, min(1.0, (x + 0.84) / 1.72))
        return 2.14 + 0.38 * (t ** 0.88)

    def stele_half_y(z):
        # Body depth 0.35 m flaring gracefully at crown overhang to 0.51 m
        s = max(0.0, min(1.0, (z - 1.65) / 0.85))
        return 0.34 + 0.17 * (s ** 2.1)

    # 1. Sculpted Capsule-Oval Monolithic Base Planter Plinth (Z=0.000..0.38)
    bm_base = bmesh.new()
    base_loop = add_capsule_loop(0.0, 0.0, hx=0.88, hy=0.41, segs_end=10)
    base_prof = [
        (-0.14, 0.000),
        ( 0.00, 0.000),
        ( 0.00, 0.34),
        (-0.03, 0.38),
        (-0.11, 0.38),
        (-0.13, 0.34),
        (-0.13, 0.24),
    ]
    add_extruded_profile_loop(bm_base, base_loop, base_prof, close_bottom=True, close_top=True)
    objs.append(finalize_part("hotel_base_ceramic", bm_base, mats["ceramic"], smooth=True, sharp_deg=38.0, uv_scale=0.7))

    # Sweeping curved dark-teal base accent recess & warm-amber LED strip on BOTH -Y and +Y base faces
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    for side in (-1.0, 1.0):
        # Curved crescent teal fascia inlay on front & back of plinth
        n_b = 14
        top_v, bot_v, top_i, bot_i = [], [], [], []
        for k in range(n_b):
            u = -1.0 + 2.0 * k / (n_b - 1)
            px = u * 0.54
            py = side * (0.412 - 0.015 * u * u)
            z_arc = 0.22 - 0.14 * u * u
            z_lo = 0.015
            top_v.append(bm_teal.verts.new((px, py + side * 0.014, z_arc)))
            bot_v.append(bm_teal.verts.new((px, py + side * 0.014, z_lo)))
            top_i.append(bm_teal.verts.new((px, py - side * 0.010, z_arc)))
            bot_i.append(bm_teal.verts.new((px, py - side * 0.010, z_lo)))
        for k in range(n_b - 1):
            if side < 0:
                bm_teal.faces.new((bot_v[k], bot_v[k + 1], top_v[k + 1], top_v[k]))
                bm_teal.faces.new((top_v[k], top_v[k + 1], top_i[k + 1], top_i[k]))
            else:
                bm_teal.faces.new((bot_v[k + 1], bot_v[k], top_v[k], top_v[k + 1]))
                bm_teal.faces.new((top_v[k + 1], top_v[k], top_i[k], top_i[k + 1]))
        # Glowing warm-amber arc inside the teal plinth band
        led_arc = [(-0.44 + 0.88 * k / 11.0,
                    side * (0.428 - 0.016 * (-1 + 2 * k / 11.0) ** 2),
                    0.155 - 0.095 * (-1 + 2 * k / 11.0) ** 2) for k in range(12)]
        add_tube_along_path(bm_led, led_arc, 0.013, segs=6)

    # Base planter soil mound
    bm_soil = bmesh.new()
    soil_loop = add_capsule_loop(0.0, -0.04, hx=0.73, hy=0.26, segs_end=8)
    add_extruded_profile_loop(bm_soil, soil_loop, [(0.0, 0.24), (0.0, 0.34), (-0.08, 0.365)],
                              close_bottom=False, close_top=True)

    # 2. Sweeping S-Curved Ceramic Outer Stele Frame (Left Wall, Right Wall, Crown Cap, Curved Shelves)
    bm_stele = bmesh.new()
    wall_t = 0.125

    def sweep_wall_strip(z_vals, x_fn, side_sign):
        """Swept sculpted side pillar curving smoothly along Z."""
        rings = []
        for z in z_vals:
            x_out = x_fn(z)
            x_in = x_out - side_sign * wall_t
            hy = stele_half_y(z)
            # Rounded front & rear edges (6-pt cross section)
            sec = [
                (x_out, -hy * 0.72),
                (x_out,  hy * 0.72),
                (x_in + side_sign * 0.03,  hy * 0.96),
                (x_in,  hy * 0.82),
                (x_in, -hy * 0.82),
                (x_in + side_sign * 0.03, -hy * 0.96),
            ]
            rings.append([bm_stele.verts.new((px, py, z)) for px, py in sec])
        for r0, r1 in zip(rings, rings[1:]):
            for k in range(6):
                kn = (k + 1) % 6
                if side_sign > 0:
                    bm_stele.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
                else:
                    bm_stele.faces.new((r0[kn], r0[k], r1[k], r1[kn]))
        bm_stele.faces.new(list(reversed(rings[0])) if side_sign > 0 else rings[0])
        bm_stele.faces.new(rings[-1] if side_sign > 0 else list(reversed(rings[-1])))

    sweep_wall_strip(np.linspace(0.30, 2.16, 16), stele_xL, side_sign=-1.0)
    sweep_wall_strip(np.linspace(0.30, 2.52, 18), stele_xR, side_sign=+1.0)

    # Slanted overhanging green-roof ceramic crown trough (X=[-0.86, +0.88], Y=[-0.51, +0.51], slanted Z!)
    crown_xs = np.linspace(-0.85, 0.88, 18)
    crown_rings = []
    for cx in crown_xs:
        zc = crown_z(cx)
        hy = 0.495 - 0.04 * ((cx / 0.88) ** 4)
        # Crown U-trough section with overhanging beveled brow
        sec = [
            (-hy,        zc - 0.03),
            (-hy * 0.82, zc - 0.14),
            ( hy * 0.82, zc - 0.14),
            ( hy,        zc - 0.03),
            ( hy * 0.92, zc + 0.05),
            ( hy * 0.72, zc + 0.05),
            ( hy * 0.66, zc - 0.04),
            (-hy * 0.66, zc - 0.04),
            (-hy * 0.72, zc + 0.05),
            (-hy * 0.92, zc + 0.05),
        ]
        crown_rings.append([bm_stele.verts.new((float(cx), py, pz)) for py, pz in sec])
    for r0, r1 in zip(crown_rings, crown_rings[1:]):
        for k in range(len(r0)):
            kn = (k + 1) % len(r0)
            bm_stele.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bm_stele.faces.new(list(reversed(crown_rings[0])))
    bm_stele.faces.new(crown_rings[-1])

    # Dark-teal recessed brow under the crown overhang + curved upper LED brow strip!
    brow_xs = np.linspace(-0.56, 0.76, 14)
    brow_rings = []
    for bx in brow_xs:
        zc = crown_z(bx) - 0.135
        brow_rings.append([
            bm_teal.verts.new((float(bx), -0.42, zc)),
            bm_teal.verts.new((float(bx), -0.32, zc - 0.045)),
            bm_teal.verts.new((float(bx),  0.32, zc - 0.045)),
            bm_teal.verts.new((float(bx),  0.42, zc)),
        ])
    for r0, r1 in zip(brow_rings, brow_rings[1:]):
        for k in range(4):
            kn = (k + 1) % 4
            bm_teal.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    # Upper curved warm-amber LED strip tucked under overhanging brow
    brow_led = [(float(bx), -0.38, crown_z(bx) - 0.155) for bx in np.linspace(-0.34, 0.68, 12)]
    add_tube_along_path(bm_led, brow_led, 0.015, segs=6)
    # Flush recessed dark-teal architectural bevel inlays along left ceramic spine (matching insect_hotel-clean.png!)
    for z0, z1 in ((0.46, 0.78), (1.46, 1.92)):
        zs_t = np.linspace(z0, z1, 6)
        inlay_rings = []
        for idx_z, z in enumerate(zs_t):
            u = idx_z / (len(zs_t) - 1)
            taper = math.sin(math.pi * u) ** 0.55
            xl = stele_xL(z) + 0.085
            hy = stele_half_y(z)
            w_t = 0.012 + 0.035 * taper
            inlay_rings.append([
                bm_teal.verts.new((xl - 0.015, -hy * 0.90, float(z))),
                bm_teal.verts.new((xl + w_t,   -hy * 0.91, float(z))),
                bm_teal.verts.new((xl + w_t,   -hy * 0.78, float(z))),
                bm_teal.verts.new((xl - 0.015, -hy * 0.78, float(z))),
            ])
        for r0, r1 in zip(inlay_rings, inlay_rings[1:]):
            for k in range(4):
                kn = (k + 1) % 4
                bm_teal.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_teal.faces.new(list(reversed(inlay_rings[0])))
        bm_teal.faces.new(inlay_rings[-1])

    # 3 Sweeping Curved Horizontal Ceramic Shelf Dividers (matching the organic arcs in insect_hotel-clean.png!)
    shelf_defs = [
        # (z_left, z_right, arch_bow)
        (0.84, 0.80,  0.07),   # Tier 1 -> Tier 2 (gentle downward-right arc)
        (1.26, 1.24, -0.06),   # Tier 2 -> Tier 3 (gentle upward scoop)
        (1.48, 1.84,  0.06),   # Tier 3 -> Tier 4 (sweeping diagonal arc below birdhouses!)
    ]

    def shelf_z(idx, x):
        zl, zr, bow = shelf_defs[idx]
        xl = stele_xL(zl) + 0.08
        xr = stele_xR(zr) - 0.08
        t = max(0.0, min(1.0, (x - xl) / max(0.1, xr - xl)))
        return zl * (1 - t) + zr * t + bow * math.sin(math.pi * t)

    for idx, (zl, zr, _) in enumerate(shelf_defs):
        xl = stele_xL(zl) + 0.07
        xr = stele_xR(zr) - 0.07
        xs_s = np.linspace(xl, xr, 14)
        s_rings = []
        for x in xs_s:
            zs = shelf_z(idx, float(x))
            s_rings.append([
                bm_stele.verts.new((float(x), -0.31, zs - 0.024)),
                bm_stele.verts.new((float(x), -0.31, zs + 0.024)),
                bm_stele.verts.new((float(x),  0.29, zs + 0.024)),
                bm_stele.verts.new((float(x),  0.29, zs - 0.024)),
            ])
        for r0, r1 in zip(s_rings, s_rings[1:]):
            for k in range(4):
                kn = (k + 1) % 4
                bm_stele.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
        bm_stele.faces.new(list(reversed(s_rings[0])))
        bm_stele.faces.new(s_rings[-1])

    # Vertical cedar center divider / architectural back-wall slats (visible cleanly from BOTH front and rear!)
    bm_cedar = bmesh.new()
    bm_oak = bmesh.new()
    bm_bamboo = bmesh.new()
    bm_terra = bmesh.new()
    bm_dark = bmesh.new()

    n_slats = 12
    for i in range(n_slats):
        sx = -0.56 + i * (1.16 / (n_slats - 1))
        z_top = crown_z(sx) - 0.14
        z_bot = 0.36
        # Vertical slatted backing board at y = +0.10..+0.26 (recessed cleanly inside the stele frame for 360 deg beauty!)
        add_box(bm_cedar, (sx, 0.16, 0.5 * (z_top + z_bot)), (0.082, 0.11, z_top - z_bot), bevel=0.008, bevel_segs=1)

    # Vertical wooden chamber dividers inside Tiers 1, 2, 3
    add_box(bm_oak, ( 0.24, -0.06, 1.48), (0.032, 0.34, 0.44))   # Tier 3 bamboo | brick divider
    add_box(bm_oak, (-0.08, -0.06, 1.04), (0.032, 0.34, 0.42))   # Tier 2 logs | straw divider
    add_box(bm_oak, ( 0.28, -0.06, 1.04), (0.032, 0.34, 0.42))   # Tier 2 straw | nest divider
    add_box(bm_oak, ( 0.46, -0.06, 1.02), (0.34,  0.34, 0.026))  # Tier 2 mid nest shelf
    add_box(bm_oak, (-0.18, -0.06, 0.60), (0.032, 0.34, 0.44))   # Tier 1 pipes | stakes divider

    # --- TIER 4 (Top): Twin Pitched-Roof Oak Birdhouses (Crisp A-Frame Gable Eaves!) ---
    def add_birdhouse(cx, cz, w, h, d):
        # Main birdhouse box
        add_box(bm_oak, (cx, -0.10, cz), (w, d, h), bevel=0.008, bevel_segs=1)
        # Triangular gable filler peak
        peak_h = h * 0.36
        g_pts = [
            (cx - w * 0.48, -0.10 - d * 0.48, cz + h * 0.48),
            (cx + w * 0.48, -0.10 - d * 0.48, cz + h * 0.48),
            (cx,            -0.10 - d * 0.48, cz + h * 0.48 + peak_h),
            (cx - w * 0.48, -0.10 + d * 0.48, cz + h * 0.48),
            (cx + w * 0.48, -0.10 + d * 0.48, cz + h * 0.48),
            (cx,            -0.10 + d * 0.48, cz + h * 0.48 + peak_h),
        ]
        gv = [bm_oak.verts.new(p) for p in g_pts]
        bm_oak.faces.new((gv[0], gv[1], gv[2]))
        bm_oak.faces.new((gv[4], gv[3], gv[5]))
        bm_oak.faces.new((gv[0], gv[2], gv[5], gv[3]))
        bm_oak.faces.new((gv[1], gv[4], gv[5], gv[2]))
        # Pitched overhanging A-frame roof eaves (left rises toward peak -> -ang around Y; right slopes down -> +ang!)
        roof_len = math.hypot(w * 0.64, peak_h * 1.15)
        ang = math.atan2(peak_h * 1.15, w * 0.64)
        rz = cz + h * 0.5 + peak_h * 0.52
        add_box(bm_oak, (cx - w * 0.27, -0.11, rz), (roof_len, d + 0.09, 0.026),
                rot=Matrix.Rotation(-ang, 4, "Y"), bevel=0.005, bevel_segs=1)
        add_box(bm_oak, (cx + w * 0.27, -0.11, rz), (roof_len, d + 0.09, 0.026),
                rot=Matrix.Rotation(+ang, 4, "Y"), bevel=0.005, bevel_segs=1)
        # Recessed dark circular entry hole + tiny perch peg
        add_cylinder(bm_dark, (cx, -0.10 - d * 0.505, cz + h * 0.08),
                     (cx, -0.10 - d * 0.44, cz + h * 0.08), w * 0.14, w * 0.14, segs=8)
        add_cylinder(bm_oak, (cx, -0.10 - d * 0.50, cz - h * 0.18),
                     (cx, -0.10 - d * 0.50 - 0.055, cz - h * 0.18), 0.011, 0.011, segs=6)

    add_birdhouse(cx=-0.22, cz=1.78, w=0.22, h=0.24, d=0.22)
    add_birdhouse(cx= 0.30, cz=2.01, w=0.28, h=0.30, d=0.25)

    # --- TIER 3: Hollow Bamboo Reed Bundle (Left) + Perforated Terracotta Clay Brick (Right) ---
    # 22 hexagonal bamboo reed tubes neatly fitted beneath the curved Shelf 2 arch!
    rng = random.Random(505)
    for row_z in np.linspace(1.30, 1.66, 6):
        for col_x in np.linspace(-0.48, 0.18, 8):
            jx = float(col_x) + rng.uniform(-0.012, 0.012)
            jz = float(row_z) + rng.uniform(-0.010, 0.010)
            z_lo = shelf_z(1, jx) + 0.045
            z_hi = shelf_z(2, jx) - 0.045
            if z_lo <= jz <= z_hi and jx > stele_xL(jz) + 0.15:
                rad = rng.uniform(0.022, 0.032)
                add_cylinder(bm_bamboo, (jx, -0.28, jz), (jx, 0.08, jz), rad, rad, segs=6)
                add_cylinder(bm_dark, (jx, -0.284, jz), (jx, -0.25, jz), rad * 0.56, rad * 0.56, segs=6)

    # Perforated Terracotta Clay Brick Block (Right bay of Tier 3)
    add_box(bm_terra, (0.45, -0.09, 1.50), (0.32, 0.32, 0.42), bevel=0.012, bevel_segs=1)
    for hz in (1.36, 1.45, 1.54, 1.63):
        for hx in (0.35, 0.45, 0.55):
            add_cylinder(bm_dark, (hx, -0.255, hz), (hx, -0.20, hz), 0.024, 0.024, segs=6)

    # --- TIER 2: Drilled Wood Log Rounds (Left) + Golden Straw (Center) + Coiled Grass Nests (Right) ---
    log_specs = [
        (-0.48, 0.94, 0.068), (-0.33, 0.94, 0.066), (-0.19, 0.95, 0.062),
        (-0.44, 1.07, 0.064), (-0.28, 1.08, 0.068), (-0.18, 1.15, 0.052),
        (-0.38, 1.19, 0.056),
    ]
    for lx, lz, lr in log_specs:
        add_cylinder(bm_cedar, (lx, -0.26, lz), (lx, 0.08, lz), lr, lr, segs=8)
        # Lighter cut end-grain face + drilled dark bee holes
        add_cylinder(bm_bamboo, (lx, -0.266, lz), (lx, -0.255, lz), lr * 0.86, lr * 0.86, segs=8)
        for dhx, dhz in ((0.0, 0.0), (lr * 0.42, lr * 0.25), (-lr * 0.38, -lr * 0.28)):
            add_cylinder(bm_dark, (lx + dhx, -0.270, lz + dhz), (lx + dhx, -0.24, lz + dhz), 0.010, 0.010, segs=5)

    # Packed Golden Straw Slats (Center bay of Tier 2)
    for k in range(10):
        ang = rng.uniform(-0.35, 0.35)
        sx_s = -0.02 + (k % 5) * 0.064
        sz_s = 0.92 + (k // 5) * 0.16
        add_box(bm_bamboo, (sx_s, -0.10, sz_s), (0.042, 0.26, 0.20),
                rot=Matrix.Rotation(ang, 4, "Y"), bevel=0.005, bevel_segs=1)

    # Twin Coiled Dry-Grass Nests (Right bay of Tier 2)
    for nz in (0.91, 1.12):
        add_cylinder(bm_bamboo, (0.45, -0.22, nz), (0.45, 0.06, nz), 0.115, 0.105, segs=8)
        add_cylinder(bm_dark, (0.45, -0.226, nz), (0.45, -0.16, nz), 0.048, 0.048, segs=6)

    # --- TIER 1 (Lower): Stacked Hollow Terracotta Pipes (Left) + Vertical Bark Stakes (Center/Right) ---
    for rz in (0.48, 0.60, 0.72):
        for cx in (-0.49, -0.37, -0.26):
            add_cylinder(bm_terra, (cx, -0.27, rz), (cx, 0.08, rz), 0.052, 0.052, segs=8)
            add_cylinder(bm_dark, (cx, -0.275, rz), (cx, -0.22, rz), 0.032, 0.032, segs=6)
    for k, sx_b in enumerate(np.linspace(-0.08, 0.36, 6)):
        h_stake = 0.38 - 0.02 * k
        add_cylinder(bm_cedar, (float(sx_b), -0.14, 0.40), (float(sx_b), -0.14, 0.40 + h_stake), 0.036, 0.033, segs=7)

    # Top slanted green-roof dark soil bed + smooth continuous sculpted sedum turf reaching Z = 2.600 m!
    bm_moss = bmesh.new()
    nx_r, ny_r = 14, 6
    rgrid = []
    for ix in range(nx_r):
        u = ix / (nx_r - 1)
        tx = -0.74 + u * 1.50
        zc = crown_z(tx)
        row = []
        for iy in range(ny_r):
            v = -1.0 + 2.0 * iy / (ny_r - 1)
            ty = v * 0.30
            mound = (1.0 - v * v) * (0.045 + 0.025 * math.sin(tx * 5.2 + ty * 6.0))
            row.append(bm_moss.verts.new((tx, ty, zc + 0.005 + mound)))
        rgrid.append(row)
    for ix in range(nx_r - 1):
        for iy in range(ny_r - 1):
            bm_moss.faces.new((rgrid[ix][iy], rgrid[ix + 1][iy], rgrid[ix + 1][iy + 1], rgrid[ix][iy + 1]))
    for tx in np.linspace(-0.68, 0.72, 8):
        zc = crown_z(float(tx))
        add_box(bm_soil, (float(tx), 0.0, zc - 0.02), (0.21, 0.64, 0.06),
                rot=Matrix.Rotation(-0.21, 4, "Y"))

    objs.append(finalize_part("hotel_stele_ceramic", bm_stele, mats["ceramic"], smooth=True, sharp_deg=42.0, uv_scale=0.65))
    objs.append(finalize_part("hotel_teal_accents", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.8))
    objs.append(finalize_part("hotel_led_accents", bm_led, mats["led"], smooth=True, sharp_deg=50.0))
    objs.append(finalize_part("hotel_soil", bm_soil, mats["soil"], smooth=True, sharp_deg=50.0, uv_scale=1.2))
    objs.append(finalize_part("hotel_cedar_slats_logs", bm_cedar, mats["cedar"], smooth=True, sharp_deg=36.0, uv_scale=1.0))
    objs.append(finalize_part("hotel_oak_birdhouses", bm_oak, mats["oak"], smooth=True, sharp_deg=34.0, uv_scale=1.1))
    objs.append(finalize_part("hotel_bamboo_straw", bm_bamboo, mats["bamboo"], smooth=True, sharp_deg=40.0, uv_scale=1.4))
    objs.append(finalize_part("hotel_terracotta", bm_terra, mats["terracotta"], smooth=True, sharp_deg=38.0, uv_scale=1.2))
    objs.append(finalize_part("hotel_cavity_holes", bm_dark, mats["bronze"], smooth=True, sharp_deg=40.0, detail=2))
    objs.append(finalize_part("hotel_sedum_turf", bm_moss, mats["moss"], smooth=True, sharp_deg=55.0, uv_scale=1.5))

    # 8 lean Exolune 3D flora props: 4 in base planter trough + 4 lush alpine clusters crowning the slanted green roof!
    placements = [
        flora_item("garden_sorrel_wood_round",    -0.54, -0.25, 0.34, 0.28,  25.0, sky_vis=0.88, warm_lamp=0.0, ao=0.88),
        flora_item("garden_flower_wood_anemone",  -0.24, -0.25, 0.34, 0.34, -40.0, sky_vis=0.88, warm_lamp=0.0, ao=0.88),
        flora_item("garden_flower_wood_violet",    0.10, -0.25, 0.34, 0.38,  65.0, sky_vis=0.88, warm_lamp=0.0, ao=0.88),
        flora_item("garden_flower_wood_anemone",   0.46, -0.24, 0.34, 0.32, 120.0, sky_vis=0.88, warm_lamp=0.0, ao=0.88),
        flora_item("garden_sorrel_wood_round",    -0.48,  0.02, crown_z(-0.48) + 0.01, 0.22,  45.0, sky_vis=0.95, warm_lamp=0.0, ao=0.92),
        flora_item("garden_flower_wood_violet",   -0.12, -0.04, crown_z(-0.12) + 0.01, 0.24,  15.0, sky_vis=0.95, warm_lamp=0.0, ao=0.92),
        flora_item("garden_flower_wood_anemone",   0.22,  0.04, crown_z( 0.22) + 0.01, 0.22, -55.0, sky_vis=0.95, warm_lamp=0.0, ao=0.92),
        flora_item("garden_sorrel_wood_round",     0.52, -0.02, crown_z( 0.52) + 0.01, 0.20, 110.0, sky_vis=0.95, warm_lamp=0.0, ao=0.92),
    ]
    return objs, placements


# ===========================================================================
# 6. RAIN_GARDEN  (3.35 x 1.54 x 0.89 m, kind=planter, 60 inst.)
# ===========================================================================
def build_rain_garden(mats):
    """Sinuous S-curved monolithic ivory ceramic bio-retention basin with recessed
    dark-teal & amber LED fascia, central shimmering water pool (`arch_water`),
    sculpted river boulders & pebbles, and raised wetland planted soil ends."""
    objs = []

    # Analytic smooth S-curved centerline matching legacy GLB Row 6 Top View:
    # -X lobe curves toward +Y, +X lobe curves toward -Y!
    half_len = 1.665

    def center_y(x):
        u = max(-1.0, min(1.0, x / half_len))
        return -0.275 * math.sin(math.pi * u)

    def half_w(x):
        u = max(-1.0, min(1.0, x / half_len))
        return 0.455 + 0.065 * math.cos(math.pi * u)

    def rim_z(x):
        u = max(-1.0, min(1.0, x / half_len))
        # Dips gently in the central stream viewing bay (0.34 m), rises softly at ends (0.41 m)
        return 0.34 + 0.07 * (u * u)

    # Build CCW outer perimeter loop around the S-curved ribbon with smooth semi-circular ends
    n_side = 22
    n_end = 8
    xs_fwd = np.linspace(-half_len + 0.42, half_len - 0.42, n_side)
    loop_pts = []
    # Bottom (-Y) edge left -> right
    for x in xs_fwd:
        loop_pts.append((float(x), center_y(x) - half_w(x)))
    # Right (+X) rounded end cap
    xr_c, yr_c, rr = half_len - 0.42, center_y(half_len - 0.42), half_w(half_len - 0.42)
    for k in range(1, n_end):
        a = -math.pi * 0.5 + math.pi * k / n_end
        loop_pts.append((xr_c + rr * math.cos(a), yr_c + rr * math.sin(a)))
    # Top (+Y) edge right -> left
    for x in reversed(xs_fwd):
        loop_pts.append((float(x), center_y(x) + half_w(x)))
    # Left (-X) rounded end cap
    xl_c, yl_c, rl = -half_len + 0.42, center_y(-half_len + 0.42), half_w(-half_len + 0.42)
    for k in range(1, n_end):
        a = math.pi * 0.5 + math.pi * k / n_end
        loop_pts.append((xl_c + rl * math.cos(a), yl_c + rl * math.sin(a)))

    # 1. Monolithic S-Curved Ceramic Basin Walls (grounded flat at Z=0.000, smooth rounded coping!)
    bm_basin = bmesh.new()
    n = len(loop_pts)
    normals = []
    for i in range(n):
        p0 = Vector((loop_pts[(i - 1) % n][0], loop_pts[(i - 1) % n][1], 0.0))
        p1 = Vector((loop_pts[i][0], loop_pts[i][1], 0.0))
        p2 = Vector((loop_pts[(i + 1) % n][0], loop_pts[(i + 1) % n][1], 0.0))
        t1 = (p1 - p0).normalized()
        t2 = (p2 - p1).normalized()
        n1, n2 = Vector((t1.y, -t1.x, 0.0)), Vector((t2.y, -t2.x, 0.0))
        nm = (n1 + n2).normalized()
        nm /= max(0.6, nm.dot(n1))
        normals.append(nm)

    # Profile with variable Z height along X!
    prof_spec = [
        (-0.14, 0.000, 0.0),   # bottom inner edge
        ( 0.00, 0.000, 0.0),   # bottom outer edge
        ( 0.00, -0.04, 1.0),   # outer vertical wall up to rim bevel
        (-0.03,  0.00, 1.0),   # rounded top outer coping
        (-0.11,  0.00, 1.0),   # rounded top inner coping
        (-0.14, -0.04, 1.0),   # inner wall bevel
        (-0.14,  0.11, 0.0),   # inner basin floor edge
    ]
    rings = []
    for dn, z_off, use_rim in prof_spec:
        ring = []
        for i, (x, y) in enumerate(loop_pts):
            nm = normals[i]
            z = (rim_z(x) + z_off) if use_rim > 0.5 else z_off
            ring.append(bm_basin.verts.new((x + nm.x * dn, y + nm.y * dn, z)))
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(n):
            inext = (i + 1) % n
            bm_basin.faces.new((r0[i], r0[inext], r1[inext], r1[i]))
    bm_basin.faces.new(list(reversed(rings[0])))
    bm_basin.faces.new(rings[-1])
    objs.append(finalize_part("rain_basin_ceramic", bm_basin, mats["ceramic"], smooth=True, sharp_deg=42.0, uv_scale=0.6))

    # 2. Sleek Conforming Dark-Teal Side Fascia Inlays + Glowing Warm-Amber Curved LED Line (-Y & +Y)
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    for side in (-1.0, 1.0):
        n_f = 16
        xs_f = np.linspace(-0.88, 0.88, n_f)
        outer_top, outer_bot, inner_top, inner_bot = [], [], [], []
        led_pts = []
        for k, fx in enumerate(xs_f):
            u = -1.0 + 2.0 * k / (n_f - 1)
            # Tangent & outward normal of S-edge
            eps = 0.02
            y0 = center_y(fx - eps) + side * half_w(fx - eps)
            y1 = center_y(fx + eps) + side * half_w(fx + eps)
            tang = Vector((2 * eps, y1 - y0, 0.0)).normalized()
            out_n = Vector((tang.y, -tang.x, 0.0)) if side < 0 else Vector((-tang.y, tang.x, 0.0))
            base_p = Vector((float(fx), center_y(fx) + side * half_w(fx), 0.0))
            h_top = 0.05 + 0.21 * (1.0 - u * u * 0.88)
            h_bot = 0.025
            p_out_t = base_p + out_n * 0.014 + Vector((0, 0, h_top))
            p_out_b = base_p + out_n * 0.014 + Vector((0, 0, h_bot))
            p_in_t = base_p - out_n * 0.010 + Vector((0, 0, h_top))
            p_in_b = base_p - out_n * 0.010 + Vector((0, 0, h_bot))
            outer_top.append(bm_teal.verts.new(p_out_t))
            outer_bot.append(bm_teal.verts.new(p_out_b))
            inner_top.append(bm_teal.verts.new(p_in_t))
            inner_bot.append(bm_teal.verts.new(p_in_b))
            if abs(u) <= 0.82:
                led_p = base_p + out_n * 0.022 + Vector((0, 0, 0.145 + 0.045 * math.cos(math.pi * u * 0.6)))
                led_pts.append(led_p)
        for k in range(n_f - 1):
            if side < 0:
                bm_teal.faces.new((outer_bot[k], outer_bot[k + 1], outer_top[k + 1], outer_top[k]))
                bm_teal.faces.new((outer_top[k], outer_top[k + 1], inner_top[k + 1], inner_top[k]))
            else:
                bm_teal.faces.new((outer_bot[k + 1], outer_bot[k], outer_top[k], outer_top[k + 1]))
                bm_teal.faces.new((outer_top[k + 1], outer_top[k], inner_top[k], inner_top[k + 1]))
        add_tube_along_path(bm_led, led_pts, 0.012, segs=6)
    objs.append(finalize_part("rain_teal_inlays", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.8))
    objs.append(finalize_part("rain_led_bars", bm_led, mats["led"], smooth=True, sharp_deg=50.0))

    # 3. Contoured Interior Bed (Central Depressed Cobble Streambed + Raised Left/Right Wetland Soil Mounds)
    bm_soil = bmesh.new()
    nx, ny = 24, 9
    grid = []
    for ix in range(nx):
        u = -1.0 + 2.0 * ix / (nx - 1)
        px = u * (half_len - 0.15)
        cy = center_y(px)
        # Taper inner half-width smoothly at the two rounded ends!
        end_taper = math.sqrt(max(0.08, 1.0 - max(0.0, (abs(px) - (half_len - 0.44)) / 0.34) ** 2))
        hw = max(0.08, (half_w(px) - 0.12) * end_taper)
        row = []
        for iy in range(ny):
            v = -1.0 + 2.0 * iy / (ny - 1)
            py = cy + v * hw
            # Central stream channel depressed down to z=0.14; ends rise smoothly to z=0.35!
            end_rise = 0.0 if abs(px) < 0.52 else min(1.0, (abs(px) - 0.52) / 0.36)
            end_rise = end_rise * end_rise * (3.0 - 2.0 * end_rise)
            z_bed = 0.14 + 0.20 * end_rise + 0.035 * (1.0 - v * v) * end_rise + 0.015 * (v * v) * (1.0 - end_rise)
            row.append(bm_soil.verts.new((px, py, z_bed)))
        grid.append(row)
    for ix in range(nx - 1):
        for iy in range(ny - 1):
            bm_soil.faces.new((grid[ix][iy], grid[ix + 1][iy], grid[ix + 1][iy + 1], grid[ix][iy + 1]))
    objs.append(finalize_part("rain_basin_bed", bm_soil, mats["soil"], smooth=True, sharp_deg=50.0, uv_scale=1.1))

    # 4. Crystal-Clear Shimmering Water Surface (`b1_water`, arch_water role=29) in Central Pool (Z = 0.255 m)
    # Plus submerged wet pebble/gravel streambed lining directly beneath the water
    bm_pbed = bmesh.new()
    bm_water = bmesh.new()
    wx_vals = np.linspace(-0.74, 0.74, 14)
    wy_n = 7
    wgrid = []
    pgrid = []
    for wx in wx_vals:
        cy = center_y(float(wx))
        hw = half_w(float(wx)) - 0.125
        wrow, prow = [], []
        for j in range(wy_n):
            v = -1.0 + 2.0 * j / (wy_n - 1)
            py = cy + v * hw
            wrow.append(bm_water.verts.new((float(wx), py, 0.255)))
            prow.append(bm_pbed.verts.new((float(wx), py, 0.155 + 0.025 * (v * v))))
        wgrid.append(wrow)
        pgrid.append(prow)
    for i in range(len(wx_vals) - 1):
        for j in range(wy_n - 1):
            bm_water.faces.new((wgrid[i][j], wgrid[i + 1][j], wgrid[i + 1][j + 1], wgrid[i][j + 1]))
            bm_pbed.faces.new((pgrid[i][j], pgrid[i + 1][j], pgrid[i + 1][j + 1], pgrid[i][j + 1]))
    objs.append(finalize_part("rain_pebble_streambed", bm_pbed, mats["pebble_bed"], smooth=True, sharp_deg=50.0, uv_scale=1.2))
    objs.append(finalize_part("rain_pool_water", bm_water, mats["water"], smooth=True, sharp_deg=60.0,
                              uv_scale=1.0, planar_uv=True))

    # 5. Sculpted Organic River Boulders & Stream Cobbles (`b1_stone`, real 2K rock texture!)
    bm_stone = bmesh.new()
    boulders = [
        (-0.34, center_y(-0.34) + 0.15, 0.26, (0.21, 0.16, 0.14), 11),
        (-0.02, center_y(-0.02) + 0.17, 0.25, (0.19, 0.14, 0.13), 12),
        ( 0.28, center_y( 0.28) - 0.14, 0.24, (0.20, 0.15, 0.12), 13),
        (-0.56, center_y(-0.56) - 0.14, 0.23, (0.16, 0.13, 0.11), 14),
        ( 0.50, center_y( 0.50) + 0.13, 0.24, (0.16, 0.13, 0.12), 15),
        (-0.18, center_y(-0.18) - 0.18, 0.22, (0.14, 0.11, 0.09), 16),
    ]
    for bx, by, bz, rads, sd in boulders:
        add_organic_boulder(bm_stone, (bx, by, bz), rads, seed=sd, subdivs=2)
    # 18 varied river cobbles lining the submerged bed & water margins
    rng = random.Random(606)
    for k in range(18):
        cx = rng.uniform(-0.64, 0.64)
        cy = center_y(cx) + rng.uniform(-0.28, 0.28)
        cz = 0.16 + rng.uniform(0.0, 0.06)
        r = rng.uniform(0.048, 0.088)
        add_organic_boulder(bm_stone, (cx, cy, cz), (r * 1.25, r * 0.90, r * 0.52), seed=100 + k, subdivs=1)
    objs.append(finalize_part("rain_river_boulders", bm_stone, mats["stone"], smooth=True, sharp_deg=48.0, uv_scale=1.4))

    # 6. Delicate Slender Wetland Sedge Grasses & Organic Moss Groundcover on Planted Ends (ZERO origami cones!)
    bm_leaf = bmesh.new()
    bm_bright = bmesh.new()
    bm_moss = bmesh.new()

    # Left (-X) wetland soil bed: subtle mossy bed + slender graceful arching sedge reeds
    for idx_m, (mx, my) in enumerate(((-1.35, 0.02), (-1.12, -0.06), (-0.88, 0.04), (0.86, 0.04), (1.14, -0.04), (1.36, 0.02))):
        add_moss_pillow(bm_moss, (mx, center_y(mx) + my, 0.33), rx=0.22, ry=0.18, rz=0.07, seed=700 + idx_m)
    add_grass_tuft(bm_leaf, (-0.82, center_y(-0.82) + 0.04, 0.31), radius=0.34, height=0.56, blades=10, yaw=0.2, lean=0.48)
    add_grass_tuft(bm_bright, (-1.10, center_y(-1.10) - 0.04, 0.34), radius=0.28, height=0.45, blades=8, yaw=1.1, lean=0.42)
    add_grass_tuft(bm_bright, (0.64, center_y(0.64) - 0.08, 0.30), radius=0.30, height=0.54, blades=9, yaw=0.7, lean=0.44)
    add_grass_tuft(bm_leaf, (0.98, center_y(0.98) + 0.06, 0.34), radius=0.30, height=0.50, blades=9, yaw=2.1, lean=0.46)

    objs.append(finalize_part("rain_wetland_moss", bm_moss, mats["moss"], smooth=True, sharp_deg=55.0, uv_scale=1.4))
    objs.append(finalize_part("rain_wetland_grass", bm_leaf, mats["leaf"], smooth=True, sharp_deg=55.0))
    objs.append(finalize_part("rain_wetland_bright", bm_bright, mats["leaf_bright"], smooth=True, sharp_deg=55.0))

    # 7. Lush Overlapping Exolune 3D Flora Props (`props.json`, 14 wetland placements on both ends)
    prop_specs = [
        ("garden_grass_meadow_upright", -0.80,  0.04, 0.56),
        ("garden_grass_wood_arching",   -1.04,  0.10, 0.50),
        ("garden_flower_wood_anemone",  -1.36, -0.06, 0.44),
        ("garden_sorrel_wood_round",    -1.26,  0.08, 0.38),
        ("garden_flower_wood_anemone",  -1.16, -0.12, 0.42),
        ("garden_fern_wood_arching",    -0.94, -0.08, 0.42),
        ("garden_flower_wood_violet",   -1.32,  0.08, 0.36),
        ("garden_grass_meadow_upright",  0.66, -0.08, 0.52),
        ("garden_flower_wood_violet",    0.80,  0.08, 0.54),
        ("garden_flower_wood_violet",    0.96,  0.02, 0.52),
        ("garden_flower_wood_violet",    0.88, -0.08, 0.46),
        ("garden_grass_wood_arching",    1.12, -0.06, 0.48),
        ("garden_fern_wood_arching",     1.32,  0.04, 0.46),
        ("garden_sorrel_wood_round",     1.40, -0.04, 0.38),
    ]
    placements = [flora_item(pid, px, center_y(px) + dy, 0.34, sc, rng.uniform(-180, 180),
                             sky_vis=0.90, warm_lamp=0.0, ao=0.88)
                  for pid, px, dy, sc in prop_specs]

    return objs, placements


BUILDERS = {
    "growing_bed": build_growing_bed,
    "planted_bench": build_planted_bench,
    "agri_canopy": build_agri_canopy,
    "planted_bench_wild": build_planted_bench_wild,
    "insect_hotel": build_insect_hotel,
    "rain_garden": build_rain_garden,
}


# ---------------------------------------------------------------------------
# Self-Audit & Export Pipeline
# ---------------------------------------------------------------------------
def audit_exported_glb(asset_id: str, glb_path: Path, expected_profiles: dict):
    """Re-import exported GLB in fresh scene and verify geometry, bounds, normals & budget."""
    v10.clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs:
        raise ValueError(f"{asset_id}: exported GLB contains no meshes")

    total_tris = 0
    degen_count = 0
    all_pts = []
    missing_mats = []
    max_norm_err = 0.0

    for o in objs:
        mesh = o.data
        mesh.calc_loop_triangles()
        M = np.array(o.matrix_world)
        verts = np.empty((len(mesh.vertices), 3), dtype="f4")
        mesh.vertices.foreach_get("co", verts.ravel())
        if not np.isfinite(verts).all():
            raise ValueError(f"{asset_id}/{o.name}: non-finite vertex positions")
        wverts = verts @ M[:3, :3].T + M[:3, 3]
        all_pts.append(wverts)

        loops_v = np.empty(len(mesh.loops), dtype="i4")
        mesh.loops.foreach_get("vertex_index", loops_v)
        tris_l = np.empty((len(mesh.loop_triangles), 3), dtype="i4")
        mesh.loop_triangles.foreach_get("loops", tris_l.ravel())
        total_tris += len(tris_l)

        p = wverts[loops_v[tris_l]]
        cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        areas = 0.5 * np.linalg.norm(cross, axis=1)
        degen_count += int((areas < 1e-8).sum())

        cn = np.empty((len(mesh.loops), 3), dtype="f4")
        mesh.corner_normals.foreach_get("vector", cn.ravel())
        nlen = np.linalg.norm(cn, axis=1)
        max_norm_err = max(max_norm_err, float(np.max(np.abs(nlen - 1.0))))

        for m in mesh.materials:
            if m is None:
                continue
            bname = m.name.split(".")[0]
            if m.name not in expected_profiles and bname not in expected_profiles:
                missing_mats.append(m.name)

    pts = np.vstack(all_pts)
    lo, hi = pts.min(0), pts.max(0)
    size = hi - lo
    leg_lo, leg_hi = np.array(ASSET_SPECS[asset_id]["legacy_bounds"], dtype="f8")
    leg_size = leg_hi - leg_lo
    rel_err = np.abs(size - leg_size) / np.maximum(leg_size, 1e-3)

    errors = []
    if total_tris > TRI_BUDGET:
        errors.append(f"triangles {total_tris} > budget {TRI_BUDGET}")
    if degen_count > 0:
        errors.append(f"degenerate tris = {degen_count}")
    if max_norm_err > 1e-3:
        errors.append(f"invalid normal length err = {max_norm_err:.5f}")
    if abs(float(lo[2])) > 0.005:
        errors.append(f"z_min={lo[2]:.4f} != 0.000")
    if float(rel_err.max()) > 0.055:
        errors.append(f"bounds size drift {np.round(rel_err * 100, 2).tolist()}% > 5% (got {np.round(size, 3).tolist()} vs legacy {np.round(leg_size, 3).tolist()})")
    if missing_mats:
        errors.append(f"unprofiled materials: {missing_mats}")

    report = {
        "triangles": int(total_tris),
        "degenerate": int(degen_count),
        "max_normal_err": round(float(max_norm_err), 6),
        "bounds_z_up": [np.round(lo, 4).tolist(), np.round(hi, 4).tolist()],
        "size_m": np.round(size, 4).tolist(),
        "legacy_size_m": np.round(leg_size, 4).tolist(),
        "size_drift_pct": np.round(rel_err * 100.0, 2).tolist(),
        "errors": errors,
    }
    if errors:
        raise ValueError(f"AUDIT FAILED for {asset_id}: " + "; ".join(errors))
    return report


def build_asset(asset_id: str, out_root: Path, scans: Path, prop_bank: Path):
    spec = ASSET_SPECS[asset_id]
    tripo_path = Path(spec["tripo_source"])
    if not tripo_path.is_file():
        raise FileNotFoundError(f"Missing Tripo draft for {asset_id}: {tripo_path}")
    actual_tripo_sha = sha256_file(tripo_path)
    if actual_tripo_sha != spec["tripo_sha"]:
        raise ValueError(f"Tripo SHA mismatch for {asset_id}: {actual_tripo_sha} != {spec['tripo_sha']}")

    v10.clear_scene()
    mats = build_b1_materials(scans)
    objs, prop_placements = BUILDERS[asset_id](mats)

    total_tris = 0
    for o in objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = asset_id
    pts = np.array([o.matrix_world @ v.co for o in objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)

    out_dir = out_root / asset_id
    out_dir.mkdir(parents=True, exist_ok=True)
    blend_path = out_dir / "model.blend"
    glb_path = out_dir / "master.glb"

    mat_profiles = collect_material_profiles(objs)

    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_extras=True,
        export_animations=False,
        export_tangents=False,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_image_format="NONE",
    )

    props_path = None
    props_sha = None
    if prop_placements:
        props_path = out_dir / "props.json"
        pdoc = make_props_manifest(prop_bank, prop_placements)
        props_path.write_text(json.dumps(pdoc, indent=2) + "\n", encoding="utf8")
        props_sha = sha256_file(props_path)

    # Re-import exported GLB to verify exact shipped artifact!
    audit_report = audit_exported_glb(asset_id, glb_path, mat_profiles)

    source = {
        "id": asset_id,
        "kind": spec["kind"],
        "aaa_exterior": True,
        "backend": "AAA Class-A parametric Blender 5.2 sculpture + 2K Poly Haven PBR + Exolune 3D ground flora",
        "neural_mesh": False,
        "tripo_source": str(tripo_path),
        "tripo_source_sha256": actual_tripo_sha,
        "master_sha256": sha256_file(glb_path),
        "blend_sha256": sha256_file(blend_path),
        "scans_dir": str(scans).replace("\\", "/"),
        "material_profiles": mat_profiles,
        "bounds_z_up": audit_report["bounds_z_up"],
        "triangles": audit_report["triangles"],
        "tools": {
            "build_urban_furniture_b1.py": sha256_file(Path(__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    if props_path is not None:
        source["props"] = str(props_path)
        source["props_sha256"] = props_sha

    (out_dir / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(
        f"[OK] {asset_id:20s} tris={audit_report['triangles']:5d}/{TRI_BUDGET} "
        f"props={len(prop_placements):2d} size={audit_report['size_m']} "
        f"drift={audit_report['size_drift_pct']}% z0={audit_report['bounds_z_up'][0][2]:.4f}",
        flush=True,
    )
    return audit_report


# ---------------------------------------------------------------------------
# Cycles OPTIX BEFORE vs AFTER Proof Contact Sheet (with GPU Lock!)
# ---------------------------------------------------------------------------
def setup_proof_studio(scene, target_center, radius, span_z, scans: Path, samples=64):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "OPTIX")
    scene.cycles.device = "GPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 7
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 5
    scene.cycles.transparent_max_bounces = 8
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -1.35

    # Calibrated late-afternoon warm architectural sunlight (matching Exolune review_furnished.py!)
    world = bpy.data.worlds.new("ProofWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(24.0)
    sky.sun_rotation = math.radians(-136.0)
    sky.air_density = 1.0
    bg.inputs["Strength"].default_value = 0.22
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Clean warm mid-tone stone paving ground disc at Z=0.000 (prevents white bounce washout!)
    bm_g = bmesh.new()
    bmesh.ops.create_circle(bm_g, cap_ends=True, radius=max(16.0, radius * 5.0), segments=48)
    g_mesh = bpy.data.meshes.new("ProofGround")
    bm_g.to_mesh(g_mesh)
    bm_g.free()
    g_obj = bpy.data.objects.new("ProofGround", g_mesh)
    g_obj.location = (target_center.x, target_center.y, -0.002)
    bpy.context.collection.objects.link(g_obj)
    v10.box_project_uv(g_obj, scale=0.35)
    g_scan = "sandstone_blocks_08" if (scans / "sandstone_blocks_08").is_dir() else "smooth_concrete_floor"
    g_mat = v10.make_pbr_material(
        "ProofGroundMat", "stone", tint=(0.48, 0.45, 0.41), rough=0.80, metal=0.0,
        scan_dir=scans, scan_prefix=g_scan, normal_strength=0.22, tex_mix=0.55)
    g_mesh.materials.append(g_mat)

    # Framing camera: 3/4 hero angle facing -Y front, fully framing both wide & tall pieces!
    cam_data = bpy.data.cameras.new("ProofCam")
    cam_data.lens = 50.0
    cam = bpy.data.objects.new("ProofCam", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    dist = max(radius * 2.55, span_z * 2.40)
    az = math.radians(-128.0)   # front-left 3/4 view looking toward +Y/+X
    el = math.radians(17.5)
    cam_pos = Vector((
        target_center.x + dist * math.cos(el) * math.cos(az),
        target_center.y + dist * math.cos(el) * math.sin(az),
        target_center.z + dist * math.sin(el) + span_z * 0.06,
    ))
    cam.location = cam_pos
    direction = target_center - cam_pos
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return cam, dist


def render_proof_sheet(asset_ids: list, out_root: Path, scans: Path, prop_bank: Path,
                       samples: int = 64, extra_copy: Path | None = None):
    """Render BEFORE (legacy cooked Tripo GLB) vs AFTER (AAA GLB + 3D flora props) contact sheet."""
    proof_dir = out_root / "_proof"
    proof_dir.mkdir(parents=True, exist_ok=True)
    tile_w, tile_h = 840, 560

    with acquire_gpu_lock(GPU_LOCK_PATH, owner="furniture-b1"):
        tiles = []
        for aid in asset_ids:
            spec = ASSET_SPECS[aid]
            leg_lo, leg_hi = np.array(spec["legacy_bounds"])
            center = Vector(0.5 * (leg_lo + leg_hi))
            radius = float(np.linalg.norm(leg_hi - leg_lo)) * 0.52
            span_z = float(leg_hi[2] - leg_lo[2])

            # --- BEFORE: Legacy cooked GLB ---
            v10.clear_scene()
            bpy.ops.import_scene.gltf(filepath=spec["legacy_glb"])
            scene = bpy.context.scene
            scene.render.resolution_x = tile_w
            scene.render.resolution_y = tile_h
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "PNG"
            setup_proof_studio(scene, center, radius, span_z, scans, samples=samples)
            before_p = proof_dir / f"{aid}_before.png"
            scene.render.filepath = str(before_p)
            bpy.ops.render.render(write_still=True)

            # --- AFTER: Exported AAA master.glb + real 2K PBR profiles + 3D flora props.json ---
            v10.clear_scene()
            # Build 2K PBR shader trees FIRST (before GLB import!) so Blender keeps exact base names!
            fresh_mats = build_b1_materials(scans)
            by_name = {m.name.split(".")[0]: m for m in fresh_mats.values()}

            after_dir = out_root / aid
            bpy.ops.import_scene.gltf(filepath=str(after_dir / "master.glb"))
            for o in bpy.context.scene.objects:
                if o.type == "MESH":
                    for i, m in enumerate(o.data.materials):
                        if m is not None:
                            base = m.name.split(".")[0]
                            if base in by_name:
                                o.data.materials[i] = by_name[base]

            # Load instanced 3D Exolune ground flora from props.json!
            pjson = after_dir / "props.json"
            if pjson.is_file():
                pdoc = json.loads(pjson.read_text(encoding="utf8"))
                pbank = Path(pdoc["prop_bank"])
                proto_cache = {}
                for idx, item in enumerate(pdoc.get("placements", [])):
                    pid = item["prop"]
                    if pid not in proto_cache:
                        before_objs = set(bpy.context.scene.objects)
                        bpy.ops.import_scene.gltf(filepath=str(pbank / pid / "master.glb"))
                        imported = [o for o in bpy.context.scene.objects if o not in before_objs and o.type == "MESH"]
                        proto_cache[pid] = imported
                        for po in imported:
                            po.hide_render = True
                            po.hide_viewport = True
                    px, py, pz = item["pos"]
                    yaw_rad = math.radians(float(item["yaw_deg"]))
                    sc = float(item["scale"])
                    for po in proto_cache[pid]:
                        inst = po.copy()
                        inst.data = po.data
                        inst.hide_render = False
                        inst.hide_viewport = False
                        inst.location = (px, py, pz)
                        inst.rotation_euler = (0.0, 0.0, yaw_rad)
                        inst.scale = (sc, sc, sc)
                        bpy.context.collection.objects.link(inst)

            scene = bpy.context.scene
            scene.render.resolution_x = tile_w
            scene.render.resolution_y = tile_h
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "PNG"
            cam, dist = setup_proof_studio(scene, center, radius, span_z, scans, samples=samples)
            after_p = proof_dir / f"{aid}_after.png"
            scene.render.filepath = str(after_p)
            bpy.ops.render.render(write_still=True)

            # Also render rear/opposite 3/4 view for 360-degree audit
            az = math.radians(48.0)
            el = math.radians(20.0)
            cam_pos = Vector((
                center.x + dist * math.cos(el) * math.cos(az),
                center.y + dist * math.cos(el) * math.sin(az),
                center.z + dist * math.sin(el) + span_z * 0.06,
            ))
            cam.location = cam_pos
            cam.rotation_euler = (center - cam_pos).to_track_quat("-Z", "Y").to_euler()
            rear_p = proof_dir / f"{aid}_after_rear.png"
            scene.render.filepath = str(rear_p)
            bpy.ops.render.render(write_still=True)

            smeta = json.loads((after_dir / "source.json").read_text(encoding="utf8"))
            pcount = 0
            if smeta.get("props") and Path(smeta["props"]).is_file():
                pcount = json.loads(Path(smeta["props"]).read_text(encoding="utf8"))["count"]
            sz = (np.array(smeta["bounds_z_up"][1]) - np.array(smeta["bounds_z_up"][0])).tolist()
            tiles.append({
                "id": aid, "before": str(before_p), "after": str(after_p), "rear": str(rear_p),
                "triangles": smeta["triangles"], "props": pcount, "size": sz,
            })

    # Stitch crisp labeled contact sheet via system Python 3.13 + Pillow
    sheet_path = proof_dir / "lot_b1_before_after_proof.png"
    manifest_p = proof_dir / "_tiles.json"
    manifest_p.write_text(json.dumps({"tile_w": tile_w, "tile_h": tile_h, "tiles": tiles,
                                      "sheet": str(sheet_path),
                                      "extra": str(extra_copy) if extra_copy else None}, indent=2), encoding="utf8")
    stitch_code = (
        "import json, sys; from pathlib import Path; from PIL import Image, ImageDraw\n"
        "cfg = json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))\n"
        "W, H, hdr = cfg['tile_w'], cfg['tile_h'], 36\n"
        "rows = cfg['tiles']\n"
        "sheet = Image.new('RGB', (W * 3, (H + hdr) * len(rows)), (24, 27, 31))\n"
        "draw = ImageDraw.Draw(sheet)\n"
        "for r, t in enumerate(rows):\n"
        "    y0 = r * (H + hdr)\n"
        "    sz = t['size']\n"
        "    lbls = [\n"
        "        f\"BEFORE (Legacy Tripo): {t['id']}\",\n"
        "        f\"AFTER AAA Front 3/4: {t['id']} | {t['triangles']} tris | {t['props']} 3D flora | {sz[0]:.2f}x{sz[1]:.2f}x{sz[2]:.2f}m\",\n"
        "        f\"AFTER AAA Rear 3/4: {t['id']} (360-deg audit)\",\n"
        "    ]\n"
        "    for c, (k, lbl) in enumerate(zip(('before', 'after', 'rear'), lbls)):\n"
        "        im = Image.open(t[k]).convert('RGB')\n"
        "        sheet.paste(im, (c * W, y0 + hdr))\n"
        "        draw.rectangle([c * W, y0, (c + 1) * W - 1, y0 + hdr - 1], fill=(32, 37, 43))\n"
        "        draw.text((c * W + 12, y0 + 11), lbl, fill=(235, 238, 240))\n"
        "sheet.save(cfg['sheet'])\n"
        "if cfg['extra']:\n"
        "    Path(cfg['extra']).parent.mkdir(parents=True, exist_ok=True)\n"
        "    sheet.save(cfg['extra'])\n"
        "print('[PROOF] Stitched contact sheet:', cfg['sheet'], flush=True)\n"
    )
    py_exe = Path(r"C:\Python313\python.exe")
    subprocess.run([str(py_exe), "-c", stitch_code, str(manifest_p)], check=True)
    return sheet_path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--prop-bank", type=Path, default=PROP_BANK_DEFAULT)
    p.add_argument("--only", type=str, default=None, help="Comma-separated asset IDs to build")
    p.add_argument("--proof", action="store_true", help="Render Cycles BEFORE vs AFTER proof contact sheet")
    p.add_argument("--proof-only", action="store_true", help="Skip building and only render proof contact sheet")
    p.add_argument("--proof-out", type=Path, default=None, help="Optional extra path for contact sheet copy")
    p.add_argument("--samples", type=int, default=64, help="Cycles OPTIX samples for proof renders")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = p.parse_args(argv)

    ids = ASSET_ORDER if not a.only else [x.strip() for x in a.only.split(",") if x.strip()]
    for aid in ids:
        if aid not in ASSET_SPECS:
            raise ValueError(f"Unknown Lot B1 asset: {aid}. Expected one of {ASSET_ORDER}")

    reports = {}
    if not a.proof_only:
        for aid in ids:
            reports[aid] = build_asset(aid, a.out, a.scans, a.prop_bank)
        summary_path = a.out / "b1_audit.json"
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf8")
        print(f"[DONE] Built & audited {len(reports)} Lot B1 assets -> {summary_path}", flush=True)

    if a.proof or a.proof_only:
        render_proof_sheet(ids, a.out, a.scans, a.prop_bank, samples=a.samples, extra_copy=a.proof_out)


if __name__ == "__main__":
    main()
