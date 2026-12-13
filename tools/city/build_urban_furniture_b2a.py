"""AAA Lot B2a Urban Furniture Generator (6 high-impact solarpunk urban pieces).

Generates museum-grade, Class-A manufactured architectural furniture matching the
approved `*-clean.png` concepts and preserving legacy cooked orientation & bounds
within +/-5%, with Z=0.000 grounding (`settlement.py` subtracts `bounds_z_up[0][2]`),
strictly <= 12,000 triangles at LOD0, authored metric UVs, real 2K Poly Haven PBR
`material_profiles` (no Tripo atlas), and Exolune 3D ground flora & bicycles via
`props.json`:

  1. play_sculpture    (6.50 x 4.73 x 3.08 m, kind=play,     37 inst.)
  2. pergola           (7.20 x 3.48 x 2.84 m, kind=pergola,  29 inst.)
  3. drinking_fountain (0.69 x 0.67 x 1.50 m, kind=fountain, 28 inst.)
  4. petal_lamp        (2.84 x 1.39 x 4.20 m, kind=lamp,     27 inst.)
  5. bike_shelter      (6.99 x 6.16 x 3.07 m, kind=shelter,  21 inst.)
  6. sorting_station   (3.19 x 1.01 x 1.89 m, kind=sorting,  20 inst.)

Usage (Blender 5.2 CLI):
  blender --background --factory-startup -t 4 --python tools/city/build_urban_furniture_b2a.py --
      --out G:/ExoluneAssets/vague2-aaa-2026-12-13/b2 [--only play_sculpture] [--proof]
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
def acquire_gpu_lock(lock_path: Path, owner: str = "furniture-b2-a"):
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
OUT_DEFAULT = Path(r"G:/ExoluneAssets/vague2-aaa-2026-12-13/b2")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

TRI_BUDGET = 12000

ASSET_SPECS = {
    "play_sculpture": {
        "kind": "play",
        "legacy_bounds": [[-3.249, -2.365, 0.000], [3.248, 2.363, 3.081]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\play_sculpture\tripo-out\play-sculpture-f6635213\model.glb",
        "tripo_sha": "1bd66ee5ef8ce3e033906c0496fa35b8087d152971caf7737815a4579e2eae84",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-07\models\play_sculpture\master.glb",
    },
    "pergola": {
        "kind": "pergola",
        "legacy_bounds": [[-3.600, -1.740, 0.000], [3.599, 1.742, 2.843]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\pergola\tripo-out\pergola-5dfd733d\model.glb",
        "tripo_sha": "d3d6e7fe5a98617ba05c7a7bc5de328a25050aace1d0690941b5b8a3e617b4e2",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-07\models\pergola\master.glb",
    },
    "drinking_fountain": {
        "kind": "fountain",
        "legacy_bounds": [[-0.342, -0.337, 0.000], [0.342, 0.337, 1.500]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\drinking_fountain\tripo-out\drinking-fountain-83b7dcec\model.glb",
        "tripo_sha": "e9f0f93c2857b279d4e143076946579757a311a9ae608139248b6f5534354a09",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\drinking_fountain\master.glb",
    },
    "petal_lamp": {
        "kind": "lamp",
        "legacy_bounds": [[-1.418, -0.693, 0.000], [1.418, 0.694, 4.200]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\petal_lamp\tripo-out\petal-lamp-f1861bcf\model.glb",
        "tripo_sha": "3291db3aced2e280d8233915e67c87e37871fd74455f7c756a8a64ad235f703a",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\petal_lamp\master.glb",
    },
    "bike_shelter": {
        "kind": "shelter",
        "legacy_bounds": [[-3.498, -3.080, 0.000], [3.495, 3.083, 3.065]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\bike_shelter\tripo-out\bike-shelter-d91bf374\model.glb",
        "tripo_sha": "6a17540f152ced588bf1ffc5adfd30f1e2ea8893d192ace496a07255955b59ac",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-07\models\bike_shelter\master.glb",
    },
    "sorting_station": {
        "kind": "sorting",
        "legacy_bounds": [[-1.594, -0.506, 0.000], [1.597, 0.504, 1.888]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\sorting_station\tripo-out\sorting-station-e9aa0057\model.glb",
        "tripo_sha": "b3d8e9bc7aa57f6a26254dbad7e994b391fdd195a2020b914778098d0a81ba67",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-07\models\sorting_station\master.glb",
    },
}

ASSET_ORDER = [
    "play_sculpture",
    "pergola",
    "drinking_fountain",
    "petal_lamp",
    "bike_shelter",
    "sorting_station",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Shared AAA Solarpunk PBR Material Palette (2K Poly Haven CC0 Scans)
# ---------------------------------------------------------------------------
def build_b2a_materials(scans: Path):
    """Physically calibrated LINEAR-RGB 2K PBR material profiles shared across Lot B2a."""
    mk = v10.make_pbr_material
    has_soil = (scans / "farm_soil").is_dir()
    has_gravel = (scans / "gravel_floor").is_dir()
    has_linen = (scans / "rough_linen").is_dir()

    mats = {
        "ceramic": mk(
            "b2a_ceramic", "ceramic", tint=(0.82, 0.77, 0.70), rough=0.38, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.05, tex_mix=0.16),
        "ceramic_seam": mk(
            "b2a_ceramic_seam", "ceramic", tint=(0.56, 0.51, 0.45), rough=0.54, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.09, tex_mix=0.28),
        "teal": mk(
            "b2a_teal", "teal", tint=(0.022, 0.155, 0.165), rough=0.30, metal=0.18,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.09, tex_mix=0.20),
        "oak": mk(
            "b2a_timber_oak", "timber", tint=(0.76, 0.46, 0.19), rough=0.42, metal=0.0,
            scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.72),
        "cedar": mk(
            "b2a_timber_cedar", "slatted_timber", tint=(0.70, 0.39, 0.16), rough=0.46, metal=0.0,
            scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.80),
        "rope": mk(
            "b2a_rope_hemp", "linen", tint=(0.64, 0.53, 0.37), rough=0.86, metal=0.0,
            scan_dir=scans, scan_prefix="rough_linen" if has_linen else "white_plaster_02",
            normal_strength=0.45, tex_mix=0.70),
        "play_mat": mk(
            "b2a_play_mat", "rubber", tint=(0.13, 0.27, 0.11), rough=0.86, metal=0.0,
            scan_dir=scans, scan_prefix="gravel_floor" if has_gravel else "smooth_concrete_floor",
            normal_strength=0.22, tex_mix=0.40),
        "hold_stone": mk(
            "b2a_climb_hold", "ceramic", tint=(0.74, 0.69, 0.61), rough=0.62, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.24, tex_mix=0.35),
        "steel": mk(
            "b2a_steel", "satin_metal", tint=(0.70, 0.73, 0.76), rough=0.20, metal=0.95,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.32),
        "bronze": mk(
            "b2a_bronze", "bronze", tint=(0.080, 0.086, 0.092), rough=0.30, metal=0.88,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.40),
        "solar": mk(
            "b2a_solar", "solar", tint=(0.014, 0.068, 0.195), rough=0.18, metal=0.38),
        "led": mk(
            "b2a_led_amber", "light", tint=(1.0, 0.80, 0.42), rough=0.22, metal=0.0,
            emission=(1.0, 0.54, 0.12), emission_strength=14.0),
        "water": mk(
            "b2a_water", "arch_water", tint=(0.065, 0.28, 0.34), rough=0.02, metal=0.0,
            alpha=0.58, ior=1.333),
        "soil": mk(
            "b2a_soil", "soil",
            tint=(0.72, 0.68, 0.62) if has_soil else (0.09, 0.065, 0.042),
            rough=0.92, metal=0.0,
            scan_dir=scans, scan_prefix="farm_soil" if has_soil else "smooth_concrete_floor",
            normal_strength=0.46, tex_mix=0.95 if has_soil else 0.75),
        "moss": mk(
            "b2a_moss", "leaf", tint=(0.11, 0.24, 0.042), rough=0.82, metal=0.0,
            scan_dir=scans, scan_prefix="farm_soil" if has_soil else "smooth_concrete_floor",
            normal_strength=0.38, tex_mix=0.50),
        "leaf": mk(
            "b2a_foliage_leaf", "leaf", tint=(0.080, 0.230, 0.035), rough=0.66, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.20, tex_mix=0.30),
        "leaf_bright": mk(
            "b2a_foliage_bright", "leaf", tint=(0.180, 0.370, 0.048), rough=0.64, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.18, tex_mix=0.26),
        "flower_purple": mk(
            "b2a_flower_purple", "flower", tint=(0.28, 0.09, 0.52), rough=0.58, metal=0.0),
        "flower_gold": mk(
            "b2a_flower_gold", "flower", tint=(0.78, 0.48, 0.03), rough=0.58, metal=0.0),
        "bin_yellow": mk(
            "b2a_bin_yellow", "rubber", tint=(0.88, 0.58, 0.015), rough=0.32, metal=0.04,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.04, tex_mix=0.08),
        "bin_blue": mk(
            "b2a_bin_blue", "rubber", tint=(0.018, 0.24, 0.72), rough=0.32, metal=0.04,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.04, tex_mix=0.08),
        "bin_green": mk(
            "b2a_bin_green", "rubber", tint=(0.11, 0.48, 0.035), rough=0.32, metal=0.04,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.04, tex_mix=0.08),
        "bin_grey": mk(
            "b2a_bin_grey", "rubber", tint=(0.18, 0.19, 0.21), rough=0.36, metal=0.10,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.16),
        "bin_cavity": mk(
            "b2a_bin_cavity", "rubber", tint=(0.018, 0.020, 0.022), rough=0.92, metal=0.0),
        # Native D3D12 CityPixel.hlsl roles 20/21/22 compute their own screen emission from role & UV!
        # Keep material_profiles emission_strength=0.0 so m.color.rgb stays dark slate in D3D12,
        # and add Cycles-only BSDF emission below so proof renders match native D3D12 screens!
        "screen_ui": mk(
            "b2a_charge_screen", "control_screen", tint=(0.05, 0.14, 0.15), rough=0.18, metal=0.12,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.04, tex_mix=0.12),
        "service_plate": mk(
            "b2a_service_panel", "service_panel", tint=(0.48, 0.51, 0.54), rough=0.34, metal=0.84,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.40),
        "ctrl_panel": mk(
            "b2a_control_panel", "control_panel", tint=(0.09, 0.14, 0.15), rough=0.24, metal=0.45,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.22),
    }

    # Cycles-only subtle cyan display glow matching CityPixel.hlsl roles 20 & 22
    for key, emit_col, emit_str in (
        ("screen_ui", (0.14, 0.68, 0.60, 1.0), 3.0),
        ("ctrl_panel", (0.12, 0.58, 0.52, 1.0), 1.8),
    ):
        bsdf = next(n for n in mats[key].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Emission Color"].default_value = emit_col
        bsdf.inputs["Emission Strength"].default_value = emit_str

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

    # Cycles-only subtle capillary ripple normal on water (matches CityGlass.hlsl role=29!)
    wnt = mats["water"].node_tree
    wbsdf = next(n for n in wnt.nodes if n.type == "BSDF_PRINCIPLED")
    wn = wnt.nodes.new("ShaderNodeTexNoise")
    wn.inputs["Scale"].default_value = 34.0
    wn.inputs["Detail"].default_value = 4.0
    wbump = wnt.nodes.new("ShaderNodeBump")
    wbump.inputs["Strength"].default_value = 0.16
    wbump.inputs["Distance"].default_value = 0.008
    wnt.links.new(wn.outputs["Fac"], wbump.inputs["Height"])
    wnt.links.new(wbump.outputs["Normal"], wbsdf.inputs["Normal"])
    wbsdf.inputs["Transmission Weight"].default_value = 0.74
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
                  subsurf=0, detail=0, planar_uv=False, uv_rot_deg=0.0,
                  unit_face_uv=False):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    degen = [f for f in bm.faces if f.calc_area() < 1e-8]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")
    obj = v10.link_mesh(
        name, bm, mat, smooth=smooth, sharp_deg=sharp_deg,
        uv_scale=uv_scale, subsurf=subsurf, auto_uv=not (planar_uv or unit_face_uv),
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
    elif unit_face_uv:
        # Map local bounding box of each quad cleanly into [0,1]x[0,1] (ideal for role 20/22 UI screens!)
        mesh = obj.data
        uv_layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
        pts = np.array([v.co for v in mesh.vertices])
        lo, hi = pts.min(0), pts.max(0)
        span = np.maximum(hi - lo, 1e-4)
        for poly in mesh.polygons:
            n = poly.normal
            ax = max(range(3), key=lambda k: abs(n[k]))
            for li in poly.loop_indices:
                p = mesh.vertices[mesh.loops[li].vertex_index].co
                if ax == 1:
                    u = (p.x - lo[0]) / span[0]
                    v = (p.z - lo[2]) / span[2]
                elif ax == 0:
                    u = (p.y - lo[1]) / span[1]
                    v = (p.z - lo[2]) / span[2]
                else:
                    u = (p.x - lo[0]) / span[0]
                    v = (p.y - lo[1]) / span[1]
                uv_layer.data[li].uv = (float(u), float(v))
    return obj


def rotate_objects_z(objs, deg: float):
    """Apply an exact rigid Z rotation directly to mesh vertex coordinates (keeps identity world matrix)."""
    if abs(deg) < 1e-6:
        return
    R = Matrix.Rotation(math.radians(deg), 4, "Z")
    for o in objs:
        o.data.transform(R)
        o.data.update()


def rotate_xy(x: float, y: float, deg: float):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return x * c - y * s, x * s + y * c


def bezier3(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (Vector(p0) * (u ** 3) + Vector(p1) * (3 * u * u * t)
            + Vector(p2) * (3 * u * t * t) + Vector(p3) * (t ** 3))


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


def add_tube_along_path(bm, pts, radii, segs=10, cap_start=True, cap_end=True, closed=False):
    """Sweep a smooth circular tube along a 3D polyline using parallel transport frames."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    assert n >= 2
    if isinstance(radii, (int, float)):
        radii = [float(radii)] * n
    tangents = []
    for i in range(n):
        if closed:
            t = pts[(i + 1) % n] - pts[(i - 1) % n]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tangents.append(t.normalized() if t.length > 1e-6 else Vector((1, 0, 0)))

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
    for p, r, (ux, vx) in zip(pts, radii, frames):
        ring = [bm.verts.new(p + (ux * math.cos(math.tau * k / segs) + vx * math.sin(math.tau * k / segs)) * r)
                for k in range(segs)]
        rings.append(ring)

    pairs = list(zip(rings, rings[1:]))
    if closed:
        pairs.append((rings[-1], rings[0]))
    for r0, r1 in pairs:
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    if not closed:
        if cap_start:
            bm.faces.new(list(reversed(rings[0])))
        if cap_end:
            bm.faces.new(rings[-1])
    return rings


def add_ellipse_loop(cx, cy, rx, ry, segs=36):
    return [(cx + rx * math.cos(math.tau * k / segs), cy + ry * math.sin(math.tau * k / segs))
            for k in range(segs)]


def add_rounded_rect_loop(cx, cy, hx, hy, r, corner_segs=4):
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


def add_extruded_profile_loop(bm, xy_pts, profile_dn_z, close_bottom=True, close_top=False):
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
        n1 = Vector((t1.y, -t1.x, 0.0))
        n2 = Vector((t2.y, -t2.x, 0.0))
        nm = n1 + n2
        if nm.length < 1e-6:
            nm = n1
        else:
            nm.normalize()
            nm /= max(0.55, nm.dot(n1))
        normals.append(nm)

    rings = []
    for dn, z in profile_dn_z:
        ring = [bm.verts.new((x + normals[i].x * dn, y + normals[i].y * dn, z))
                for i, (x, y) in enumerate(xy_pts)]
        rings.append(ring)

    for r0, r1 in zip(rings, rings[1:]):
        for i in range(n):
            inext = (i + 1) % n
            bm.faces.new((r0[i], r0[inext], r1[inext], r1[i]))
    if close_bottom:
        bm.faces.new(list(reversed(rings[0])))
    if close_top:
        bm.faces.new(rings[-1])
    return rings


def add_moss_pillow(bm, center, rx, ry, rz, seed=1):
    """Smooth organic moss / sedum cushion hugging a soil bed (zero faceted blocks!)."""
    rng = random.Random(seed)
    res = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    cx, cy, cz = center
    p1, p2 = rng.uniform(0, math.tau), rng.uniform(0, math.tau)
    for v in res["verts"]:
        x, y, z = v.co.x, v.co.y, v.co.z
        bump = 1.0 + 0.12 * math.sin(2.8 * x + p1) * math.cos(2.6 * y + p2)
        zf = max(-0.22, z) * (1.0 if z >= 0 else 0.45)
        v.co = Vector((cx + x * rx * bump, cy + y * ry * bump, cz + zf * rz * bump))


def add_grass_tuft(bm, center, radius, height, blades=7, yaw=0.0, lean=0.45):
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


def add_wisteria_raceme(bm, top_pt, length=0.42, radius=0.055, segs=6):
    """Graceful pendant wisteria blossom cluster tapering gently downward."""
    tx, ty, tz = top_pt
    zs = [0.0, 0.20, 0.48, 0.78, 1.00]
    rs = [0.35, 1.00, 0.86, 0.46, 0.08]
    rings = []
    for zf, rf in zip(zs, rs):
        zz = tz - length * zf
        sway = 0.025 * math.sin(math.pi * zf)
        ring = [bm.verts.new((tx + sway + radius * rf * math.cos(math.tau * k / segs),
                              ty + radius * rf * math.sin(math.tau * k / segs), zz))
                for k in range(segs)]
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bm.faces.new(rings[0])
    bm.faces.new(list(reversed(rings[-1])))


def add_flower_cluster(bm, base, height, radius, segs=5, lean=(0.0, 0.0)):
    bx, by, bz = base
    lx, ly = lean
    zs = [0.0, 0.30, 0.65, 0.90, 1.0]
    rs = [0.22, 0.96, 1.00, 0.58, 0.08]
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
                raise FileNotFoundError(f"Missing prepared prop: {pdir}")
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
# 1. PLAY_SCULPTURE  (6.50 x 4.73 x 3.08 m, kind=play, 37 inst.)
# ===========================================================================
def build_play_sculpture(mats):
    """Organic solarpunk sculptural climbing & slide playground on an oval sage-green
    safety mat with rounded ivory curb, sweeping overhanging glowing canopy arch,
    warm timber-slatted play tunnels, knotted rope climbing net, timber hold wall,
    elevated oak platform with curved safety balustrade, and brushed steel wave slide."""
    objs = []

    # 1. Oval Soft Rubber Safety Mat + Smooth Rounded Ivory Perimeter Curb (6.48 x 4.72 m, Z=0.000..0.065)
    bm_curb = bmesh.new()
    bm_mat = bmesh.new()
    pad_loop = add_ellipse_loop(0.0, 0.0, rx=3.24, ry=2.36, segs=44)
    curb_prof = [
        (-0.14, 0.000),
        ( 0.00, 0.000),
        ( 0.00, 0.042),
        (-0.025, 0.068),
        (-0.105, 0.068),
        (-0.135, 0.044),
    ]
    add_extruded_profile_loop(bm_curb, pad_loop, curb_prof, close_bottom=True, close_top=False)
    # Recessed sage-green rubber safety mat disc flush inside curb (Z = 0.046 m)
    mat_loop = add_ellipse_loop(0.0, 0.0, rx=3.12, ry=2.24, segs=44)
    mat_bot = [bm_mat.verts.new((x, y, 0.002)) for x, y in mat_loop]
    mat_top = [bm_mat.verts.new((x, y, 0.046)) for x, y in mat_loop]
    n_m = len(mat_loop)
    for i in range(n_m):
        inext = (i + 1) % n_m
        bm_mat.faces.new((mat_bot[i], mat_bot[inext], mat_top[inext], mat_top[i]))
    bm_mat.faces.new(mat_top)
    objs.append(finalize_part("play_curb_ceramic", bm_curb, mats["ceramic"], smooth=True, sharp_deg=44.0, uv_scale=0.45))
    objs.append(finalize_part("play_safety_mat", bm_mat, mats["play_mat"], smooth=True, sharp_deg=55.0, uv_scale=0.65, planar_uv=True))

    # 2. Sweeping Monolithic White Ceramic Overhanging Wave Canopy (Left Foot -> Arched Crest -> Right Petal Tip)
    # Spine sweeps smoothly from (-2.55, -0.05, 0.04) up around (-1.15, 0.12, 2.38) over the deck to (+1.32, 0.22, 2.94)
    bm_wave = bmesh.new()
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    bm_slats = bmesh.new()

    wave_ctrl = [
        # Graceful sensual S-curve wave matching play_sculpture-clean.png:
        # low rounded left cove arch -> steep organic C-hook waist -> horizontal aerodynamic canopy petal!
        ((-2.62, -0.02, 0.04), 1.36, 0.24, 0.0),
        ((-2.36,  0.00, 0.68), 1.42, 0.24, 0.0),
        ((-1.88,  0.04, 1.18), 1.50, 0.25, 0.0),
        ((-1.36,  0.10, 1.56), 1.62, 0.27, 0.0),
        ((-1.08,  0.14, 2.12), 1.68, 0.27, 0.0),
        ((-0.78,  0.17, 2.64), 1.74, 0.26, 0.0),
        ((-0.18,  0.19, 2.90), 1.78, 0.25, 0.0),
        (( 0.48,  0.19, 2.98), 1.68, 0.23, 0.0),
        (( 1.06,  0.19, 2.95), 1.36, 0.19, 0.0),
        (( 1.44,  0.19, 2.84), 0.78, 0.12, 0.0),
    ]

    def sample_catmull_3d(pts, n_out):
        m = len(pts)
        out = []
        for k in range(n_out):
            ft = (k / (n_out - 1)) * (m - 1)
            i = min(m - 2, int(math.floor(ft)))
            t = ft - i
            p0 = Vector(pts[max(0, i - 1)])
            p1 = Vector(pts[i])
            p2 = Vector(pts[min(m - 1, i + 1)])
            p3 = Vector(pts[min(m - 1, i + 2)])
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
        return out

    n_w = 30
    w_pts = sample_catmull_3d([c[0] for c in wave_ctrl], n_w)
    w_widths = np.interp(np.linspace(0, 1, n_w), np.linspace(0, 1, len(wave_ctrl)), [c[1] for c in wave_ctrl])
    w_thicks = np.interp(np.linspace(0, 1, n_w), np.linspace(0, 1, len(wave_ctrl)), [c[2] for c in wave_ctrl])

    w_rings = []
    for i in range(n_w):
        p = w_pts[i]
        t_vec = (w_pts[min(n_w - 1, i + 1)] - w_pts[max(0, i - 1)]).normalized()
        side = Vector((0.0, 1.0, 0.0))
        norm = t_vec.cross(side).normalized()  # points roughly UP/LEFT (outer back of wave)
        if norm.z < 0 and i > n_w // 2:
            norm = -norm
        hw = float(w_widths[i]) * 0.5
        ht = float(w_thicks[i]) * 0.5
        # Smooth aerodynamic 10-point section (domed outer back, recessed flat/concave inner soffit)
        sec = [
            (-hw * 0.68,  ht * 1.00),
            ( hw * 0.68,  ht * 1.00),
            ( hw * 0.96,  ht * 0.42),
            ( hw * 1.00, -ht * 0.25),
            ( hw * 0.80, -ht * 0.90),
            ( hw * 0.35, -ht * 0.72),
            (-hw * 0.35, -ht * 0.72),
            (-hw * 0.80, -ht * 0.90),
            (-hw * 1.00, -ht * 0.25),
            (-hw * 0.96,  ht * 0.42),
        ]
        ring = []
        for sy, sn in sec:
            q = p + side * sy + norm * sn
            if q.z < 0.042:
                q.z = 0.042
            ring.append(bm_wave.verts.new(q))
        w_rings.append(ring)

    m_s = len(w_rings[0])
    for r0, r1 in zip(w_rings, w_rings[1:]):
        for k in range(m_s):
            kn = (k + 1) % m_s
            bm_wave.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_wave.faces.new(list(reversed(w_rings[0])))
    bm_wave.faces.new(w_rings[-1])

    # Recessed dark-teal inner arch soffit lining & large oval glowing warm-amber canopy diffuser!
    # Plus continuous warm-amber glowing inner C-curve edge strip tracing the canopy brow!
    t_rings = []
    l_rings = []
    brow_led_pts = []
    for i in range(13, n_w - 1):
        p = w_pts[i]
        t_vec = (w_pts[min(n_w - 1, i + 1)] - w_pts[max(0, i - 1)]).normalized()
        side = Vector((0.0, 1.0, 0.0))
        norm = t_vec.cross(side).normalized()
        hw = float(w_widths[i]) * 0.5
        ht = float(w_thicks[i]) * 0.5
        u_can = (i - 13) / max(1, (n_w - 15))
        s_scale = math.sin(math.pi * (0.08 + 0.84 * u_can)) ** 0.45
        hw_t = hw * 0.82 * s_scale
        t_rings.append([
            bm_teal.verts.new(p + side * (-hw_t) - norm * (ht * 0.78)),
            bm_teal.verts.new(p + side * ( hw_t) - norm * (ht * 0.78)),
            bm_teal.verts.new(p + side * ( hw_t * 0.92) - norm * (ht * 1.02)),
            bm_teal.verts.new(p + side * (-hw_t * 0.92) - norm * (ht * 1.02)),
        ])
        hw_l = hw * 0.62 * math.sin(math.pi * max(0.05, min(0.95, u_can))) ** 0.50
        l_rings.append([
            bm_led.verts.new(p + side * (-hw_l) - norm * (ht * 0.98)),
            bm_led.verts.new(p + side * ( hw_l) - norm * (ht * 0.98)),
            bm_led.verts.new(p + side * ( hw_l * 0.92) - norm * (ht * 1.14)),
            bm_led.verts.new(p + side * (-hw_l * 0.92) - norm * (ht * 1.14)),
        ])
        if 14 <= i <= n_w - 3:
            brow_led_pts.append(p + side * (-hw * 0.72) - norm * (ht * 0.98))
    for rings_cur, bm_cur in ((t_rings, bm_teal), (l_rings, bm_led)):
        for r0, r1 in zip(rings_cur, rings_cur[1:]):
            for k in range(4):
                kn = (k + 1) % 4
                bm_cur.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_cur.faces.new(list(reversed(rings_cur[0])))
        bm_cur.faces.new(rings_cur[-1])
    add_tube_along_path(bm_led, brow_led_pts, 0.024, segs=6)

    # Silky-smooth continuous dark-teal crescent arch spandrel under the left wave belly (ZERO jagged steps!)
    for side_y in (-1.0, 1.0):
        n_c = 16
        arch_top, arch_bot, arch_in_t, arch_in_b = [], [], [], []
        for k in range(n_c):
            u = k / (n_c - 1)
            ax = -2.36 + u * 1.38
            # Smooth wave underside curve -> single clean parabolic arch opening!
            z_out = 0.42 + 1.18 * (u ** 0.85) + 0.22 * math.sin(math.pi * u)
            z_in = 0.14 + 1.02 * (math.sin(math.pi * u) ** 0.85)
            z_in = min(z_in, z_out - 0.10)
            yw = side_y * (0.64 + 0.08 * u)
            yi = side_y * (0.50 + 0.06 * u)
            arch_top.append(bm_teal.verts.new((ax, yw, z_out)))
            arch_bot.append(bm_teal.verts.new((ax, yw, z_in)))
            arch_in_t.append(bm_teal.verts.new((ax, yi, z_out)))
            arch_in_b.append(bm_teal.verts.new((ax, yi, z_in)))
        for k in range(n_c - 1):
            if side_y < 0:
                bm_teal.faces.new((arch_bot[k], arch_bot[k + 1], arch_top[k + 1], arch_top[k]))
                bm_teal.faces.new((arch_in_b[k], arch_bot[k], arch_bot[k + 1], arch_in_b[k + 1]))
            else:
                bm_teal.faces.new((arch_bot[k + 1], arch_bot[k], arch_top[k], arch_top[k + 1]))
                bm_teal.faces.new((arch_bot[k], arch_in_b[k], arch_in_b[k + 1], arch_bot[k + 1]))

    # Left lower curved timber-slatted play cove (-2.42..-1.66) + subtle glowing cove LED arc
    for k in range(11):
        ang = math.radians(15.0 + 150.0 * k / 10.0)
        sx = -2.04 - 0.42 * math.cos(ang)
        sz = 0.04 + 0.76 * math.sin(ang)
        add_box(bm_slats, (sx, 0.02, sz * 0.5 + 0.04), (0.045, 1.02, max(0.10, sz - 0.04)),
                bevel=0.008, bevel_segs=1)
    left_led = [(-2.04 - 0.40 * math.cos(math.radians(20 + 140 * k / 10.0)),
                 -0.55, 0.06 + 0.76 * math.sin(math.radians(20 + 140 * k / 10.0))) for k in range(11)]
    add_tube_along_path(bm_led, left_led, 0.018, segs=6)

    # Rear sweeping structural support pillar anchoring platform & wave back (+Y side, 360-deg integrity!)
    rear_pts = [bezier3((-0.78, 1.05, 0.04), (-0.82, 0.96, 0.85), (-0.82, 0.78, 1.75), (-0.64, 0.56, 2.55), i / 10.0)
                for i in range(11)]
    add_tube_along_path(bm_wave, rear_pts, [0.34, 0.30, 0.27, 0.25, 0.24, 0.24, 0.25, 0.27, 0.30, 0.32, 0.30], segs=10)
    # Secondary rear arch pier on +X/+Y side supporting the right tunnel & slide deck
    rear_pts2 = [bezier3((0.92, 1.04, 0.04), (0.86, 0.92, 0.65), (0.76, 0.76, 1.15), (0.64, 0.62, 1.48), i / 8.0)
                 for i in range(9)]
    add_tube_along_path(bm_wave, rear_pts2, [0.30, 0.26, 0.24, 0.23, 0.24, 0.25, 0.26, 0.28, 0.28], segs=10)

    # 3. Central Elevated Platform Deck + Tunnel Bridge Arch + Slide Portal Hoop Arch
    bm_oak = bmesh.new()
    # Sculpted curved ceramic deck chassis (oval platform at z = 1.32..1.48)
    deck_loop = add_ellipse_loop(0.08, 0.20, rx=1.02, ry=0.84, segs=28)
    deck_prof = [
        (-0.22, 1.24),
        (-0.04, 1.30),
        ( 0.00, 1.38),
        ( 0.00, 1.47),
        (-0.04, 1.49),
        (-0.14, 1.49),
        (-0.16, 1.45),
    ]
    add_extruded_profile_loop(bm_wave, deck_loop, deck_prof, close_bottom=True, close_top=True)
    # Warm honey-oak plank deck top recessed cleanly at Z = 1.475 m
    oak_loop = add_ellipse_loop(0.08, 0.20, rx=0.89, ry=0.72, segs=28)
    add_extruded_profile_loop(bm_oak, oak_loop, [(0.0, 1.44), (0.0, 1.485)], close_bottom=False, close_top=True)

    # Central under-deck pass-through tunnel arch & right sculptural ceramic bridge pier (x = -0.35 .. +1.28)
    # Swept curved arch spanning from left pier (-0.36, -0.30, 0.04) over tunnel crest (0.42, -0.15, 1.36) to right pier (1.22, -0.18, 0.04)
    tun_pts = [
        Vector((-0.38, -0.26, 0.04)),
        Vector((-0.26, -0.24, 0.62)),
        Vector(( 0.02, -0.18, 1.12)),
        Vector(( 0.42, -0.10, 1.34)),
        Vector(( 0.84, -0.10, 1.18)),
        Vector(( 1.14, -0.16, 0.68)),
        Vector(( 1.26, -0.22, 0.04)),
    ]
    tun_rings = []
    for i, p in enumerate(tun_pts):
        t_v = (tun_pts[min(len(tun_pts) - 1, i + 1)] - tun_pts[max(0, i - 1)]).normalized()
        s_v = Vector((0, 1, 0))
        n_v = t_v.cross(s_v).normalized()
        hw, ht = 0.56, 0.22
        sec = [
            (-hw * 0.85,  ht), ( hw * 0.85,  ht), ( hw,  0.0),
            ( hw * 0.85, -ht), (-hw * 0.85, -ht), (-hw,  0.0),
        ]
        tun_rings.append([bm_wave.verts.new(p + s_v * sy + n_v * sn) for sy, sn in sec])
    for r0, r1 in zip(tun_rings, tun_rings[1:]):
        for k in range(6):
            kn = (k + 1) % 6
            bm_wave.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_wave.faces.new(list(reversed(tun_rings[0])))
    bm_wave.faces.new(tun_rings[-1])

    # Curved vertical cedar slats lining the central tunnel arch + glowing amber LED arch strip!
    for k in range(13):
        ang = math.radians(15.0 + 150.0 * k / 12.0)
        sx = 0.42 - 0.64 * math.cos(ang)
        sz = 0.04 + 1.06 * math.sin(ang)
        if k < 4 or k > 8:
            add_box(bm_slats, (sx, -0.02, sz * 0.5 + 0.04), (0.046, 0.92, max(0.12, sz - 0.04)), bevel=0.008, bevel_segs=1)
    tun_led = [(0.42 - 0.56 * math.cos(math.radians(28 + 124 * k / 12.0)),
                -0.62, 0.06 + 1.08 * math.sin(math.radians(28 + 124 * k / 12.0))) for k in range(13)]
    add_tube_along_path(bm_led, tun_led, 0.020, segs=6)

    # Iconic Sculpted Ceramic Slide Entry Hoop Arch cresting at (+1.02, +0.08, 2.24 m)
    hoop_pts = []
    for k in range(15):
        ang = math.radians(-10.0 + 200.0 * k / 14.0)
        # Hoop oriented slightly angled along the slide launch axis (~-28 deg in XY)
        u_h = 0.56 * math.cos(ang)
        z_h = 1.42 + 0.84 * math.sin(ang)
        ca, sa = math.cos(math.radians(-28.0)), math.sin(math.radians(-28.0))
        # Lateral axis perpendicular to slide launch direction
        hx = 0.98 - u_h * sa
        hy = 0.08 + u_h * ca
        hoop_pts.append((hx, hy, max(1.25, z_h)))
    add_tube_along_path(bm_wave, hoop_pts, 0.135, segs=10)
    # Warm timber slats lining the inside of the slide-entry hoop arch!
    for k in range(7):
        ang = math.radians(22.0 + 136.0 * k / 6.0)
        u_h = 0.42 * math.cos(ang)
        z_h = 1.46 + 0.68 * math.sin(ang)
        ca, sa = math.cos(math.radians(-28.0)), math.sin(math.radians(-28.0))
        add_box(bm_slats, (0.98 - u_h * sa, 0.08 + u_h * ca, 0.5 * (1.46 + z_h)),
                (0.24, 0.042, max(0.10, z_h - 1.44)),
                rot=Matrix.Rotation(math.radians(-28.0), 4, "Z"), bevel=0.006, bevel_segs=1)

    # 4. Elevated Platform Curved Safety Balustrade (Oak Top Handrail + Brushed Steel Stanchions & Cable Net)
    bm_steel = bmesh.new()
    # Arc from slide-left (+10 deg) around the back (+90 deg) and front-left (-150 deg), open at climbing wall & slide entry!
    rail_arcs = [
        (math.radians(38.0), math.radians(218.0), 14),   # Back + left curved railing
        (math.radians(-115.0), math.radians(-42.0), 6),  # Front guard rail beside climbing ramp
    ]
    for a0, a1, n_r in rail_arcs:
        top_pts = []
        mid_pts = []
        low_pts = []
        for k in range(n_r + 1):
            a = a0 + (a1 - a0) * k / n_r
            rx, ry = 0.90 * math.cos(a) + 0.08, 0.74 * math.sin(a) + 0.20
            top_pts.append((rx, ry, 2.22))
            mid_pts.append((rx, ry, 1.84))
            low_pts.append((rx, ry, 1.54))
            if k % 2 == 0 or k == n_r:
                add_cylinder(bm_steel, (rx, ry, 1.47), (rx, ry, 2.22), 0.018, 0.018, segs=6)
        add_tube_along_path(bm_oak, top_pts, 0.028, segs=8)
        add_tube_along_path(bm_steel, mid_pts, 0.010, segs=6)
        add_tube_along_path(bm_steel, low_pts, 0.010, segs=6)
        # Diagonal safety wire-mesh cables between stanchions
        for k in range(0, n_r, 2):
            k2 = min(n_r, k + 2)
            add_cylinder(bm_steel, low_pts[k], top_pts[k2], 0.006, 0.006, segs=4, cap_ends=False)
            add_cylinder(bm_steel, top_pts[k], low_pts[k2], 0.006, 0.006, segs=4, cap_ends=False)

    # 5. Sweeping Brushed Stainless-Steel Wave Slide with Rounded Ceramic & Teal Side Bolsters
    # Descends smoothly along direction ~-28 deg from (+0.96, +0.06, 1.46) to (+2.50, -0.82, 0.20)
    n_sl = 18
    slide_ang = math.radians(-29.0)
    s_fwd = Vector((math.cos(slide_ang), math.sin(slide_ang), 0.0))
    s_lat = Vector((-math.sin(slide_ang), math.cos(slide_ang), 0.0))
    s_origin = Vector((0.94, 0.08, 0.0))
    s_len = 1.92
    chute_hw = 0.34

    def slide_z(t):
        # Smooth cosine S-curve wave with gentle level run-out at landing!
        return 0.22 + 1.24 * (0.5 * (1.0 + math.cos(math.pi * (t ** 0.92))))

    # Brushed stainless-steel concave chute trough (swept U-profile)
    chute_rings = []
    bolster_L_rings, bolster_R_rings = [], []
    teal_L_rings, teal_R_rings = [], []
    for i in range(n_sl):
        t = i / (n_sl - 1)
        s = t * s_len
        zc = slide_z(t)
        base_p = s_origin + s_fwd * s
        # Concave stainless bed + rolled side lips (8 pts)
        u_sec = [
            (-chute_hw - 0.04, 0.16), (-chute_hw, 0.14), (-chute_hw * 0.82, 0.02),
            (-chute_hw * 0.40, 0.00), ( chute_hw * 0.40, 0.00), ( chute_hw * 0.82, 0.02),
            ( chute_hw, 0.14), ( chute_hw + 0.04, 0.16),
            ( chute_hw, 0.06), ( 0.0, -0.05), (-chute_hw, 0.06),
        ]
        chute_rings.append([bm_steel.verts.new(base_p + s_lat * ly + Vector((0, 0, zc + lz))) for ly, lz in u_sec])

        # Rounded ceramic side cheek walls grounded all the way down to the mat (Z=0.045)
        h_wall = 0.24 + 0.10 * (1.0 - t)
        for sign_l, target_b, target_t in ((-1.0, bolster_L_rings, teal_L_rings), (+1.0, bolster_R_rings, teal_R_rings)):
            yc_in = sign_l * (chute_hw + 0.01)
            yc_out = sign_l * (chute_hw + 0.15)
            z_top = zc + h_wall
            z_bot = 0.044
            # 6-pt solid cheek wall down to ground
            b_sec = [
                (yc_in, z_bot), (yc_out, z_bot), (yc_out, z_top - 0.05),
                (sign_l * (chute_hw + 0.08), z_top), (yc_in, z_top - 0.03), (yc_in, zc - 0.04),
            ]
            target_b.append([bm_wave.verts.new(base_p + s_lat * ly + Vector((0, 0, lz))) for ly, lz in b_sec])
            # Sweeping dark-teal accent band hugging outer side of slide cheek
            z_tl_hi = min(z_top - 0.06, zc + 0.14)
            z_tl_lo = max(0.06, zc - 0.26)
            yt_out = sign_l * (chute_hw + 0.164)
            yt_in = sign_l * (chute_hw + 0.125)
            target_t.append([
                bm_teal.verts.new(base_p + s_lat * yt_in + Vector((0, 0, z_tl_lo))),
                bm_teal.verts.new(base_p + s_lat * yt_out + Vector((0, 0, z_tl_lo))),
                bm_teal.verts.new(base_p + s_lat * yt_out + Vector((0, 0, z_tl_hi))),
                bm_teal.verts.new(base_p + s_lat * yt_in + Vector((0, 0, z_tl_hi))),
            ])

    for rings_c, bm_c in ((chute_rings, bm_steel), (bolster_L_rings, bm_wave), (bolster_R_rings, bm_wave),
                          (teal_L_rings, bm_teal), (teal_R_rings, bm_teal)):
        m_k = len(rings_c[0])
        for r0, r1 in zip(rings_c, rings_c[1:]):
            for k in range(m_k):
                kn = (k + 1) % m_k
                bm_c.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_c.faces.new(list(reversed(rings_c[0])))
        bm_c.faces.new(rings_c[-1])

    # Solid landing step cap under slide foot
    end_p = s_origin + s_fwd * s_len
    add_box(bm_steel, (end_p.x, end_p.y, 0.12), (0.14, chute_hw * 2.04, 0.18),
            rot=Matrix.Rotation(slide_ang, 4, "Z"), bevel=0.015, bevel_segs=1)

    # 6. Sloped Timber Climbing Ramp with Rounded Ceramic Side Cheeks & Ergonomic Climbing Holds
    bm_holds = bmesh.new()
    # Ramp rises from (-0.64, -1.24, 0.04) up to (-0.34, -0.44, 1.46)
    ramp_bot = Vector((-0.62, -1.24, 0.04))
    ramp_top = Vector((-0.34, -0.44, 1.45))
    ramp_dir = (ramp_top - ramp_bot)
    ramp_len = ramp_dir.length
    ramp_u = ramp_dir / ramp_len
    ramp_lat = Vector((0, 0, 1)).cross(ramp_u).normalized()  # roughly +X
    ramp_n = ramp_u.cross(ramp_lat).normalized()            # outward toward -Y/+Z
    if ramp_n.y > 0:
        ramp_n = -ramp_n

    # 9 beveled horizontal oak climbing boards forming curved climbing ramp face
    n_boards = 9
    for i in range(n_boards):
        t0 = i / n_boards
        t1 = (i + 1) / n_boards
        tm = 0.5 * (t0 + t1)
        # Slight organic outward curve
        bow = 0.06 * math.sin(math.pi * tm)
        pc = ramp_bot.lerp(ramp_top, tm) + ramp_n * bow
        w_b = 0.72 - 0.10 * tm
        # Build oriented board box
        rot_m = Matrix((ramp_lat, ramp_u, ramp_n)).transposed().to_4x4()
        add_box(bm_oak, pc - ramp_n * 0.05, (w_b, ramp_len / n_boards - 0.010, 0.095),
                rot=rot_m, bevel=0.010, bevel_segs=1)

    # Twin smooth rounded ceramic side cheek bolsters framing the climbing ramp
    for sgn in (-1.0, 1.0):
        cheek_pts = []
        for k in range(10):
            t = k / 9.0
            bow = 0.06 * math.sin(math.pi * t)
            w_b = 0.39 - 0.05 * t
            p = ramp_bot.lerp(ramp_top, t) + ramp_n * (bow - 0.03) + ramp_lat * (sgn * w_b)
            cheek_pts.append(p)
        add_tube_along_path(bm_wave, cheek_pts, 0.085, segs=8)

    # 12 ergonomic rounded climbing holds staggered cleanly across the timber ramp face
    hold_coords = [
        (0.14, -0.18), (0.22,  0.14), (0.31, -0.06), (0.39,  0.18),
        (0.47, -0.17), (0.54,  0.04), (0.62,  0.16), (0.69, -0.14),
        (0.76,  0.08), (0.83, -0.08), (0.89,  0.11), (0.26, -0.18),
    ]
    rng = random.Random(71)
    for t_h, lat_h in hold_coords:
        bow = 0.06 * math.sin(math.pi * t_h)
        hp = ramp_bot.lerp(ramp_top, t_h) + ramp_n * (bow + 0.025) + ramp_lat * lat_h
        res = bmesh.ops.create_icosphere(bm_holds, subdivisions=1, radius=0.052 + rng.uniform(-0.006, 0.010))
        M_h = Matrix.Translation(hp) @ Matrix.Diagonal((1.15, 0.90, 0.65, 1.0))
        bmesh.ops.transform(bm_holds, matrix=M_h, verts=res["verts"])

    # 7. Sloped Knotted Climbing Rope Net (Left-Front Bay, with Brushed Steel Ground Anchor Discs!)
    bm_rope = bmesh.new()
    n_cols, n_rows = 5, 6
    net_grid = []
    for ic in range(n_cols):
        uc = ic / (n_cols - 1)
        # Bottom line anchored on rubber mat (-1.94, -1.26) -> (-1.12, -1.32)
        p_bot = Vector((-1.94 + uc * 0.82, -1.24 - 0.08 * math.sin(math.pi * uc), 0.06))
        # Top line tied cleanly into left ceramic arch opening (tucked inside arch brow!)
        p_top = Vector((-1.52 + uc * 0.62, -0.44, 1.06 + 0.16 * math.sin(math.pi * uc)))
        # Steel anchor plate on safety mat
        add_cylinder(bm_steel, (p_bot.x, p_bot.y, 0.044), (p_bot.x, p_bot.y, 0.066), 0.055, 0.045, segs=8)
        col_pts = []
        for ir in range(n_rows):
            vr = ir / (n_rows - 1)
            sag = -0.04 * math.sin(math.pi * vr)
            col_pts.append(p_bot.lerp(p_top, vr) + Vector((0.0, 0.0, sag)))
        net_grid.append(col_pts)
        add_tube_along_path(bm_rope, col_pts, 0.017, segs=6)
    for ir in range(1, n_rows):
        row_pts = [net_grid[ic][ir] for ic in range(n_cols)]
        add_tube_along_path(bm_rope, row_pts, 0.015, segs=6)
        # Rope knot collars at intersections
        for pt in row_pts:
            res = bmesh.ops.create_icosphere(bm_rope, subdivisions=1, radius=0.025)
            bmesh.ops.transform(bm_rope, matrix=Matrix.Translation(pt), verts=res["verts"])

    for bm_above in (bm_wave, bm_teal, bm_led, bm_slats, bm_oak, bm_steel, bm_holds, bm_rope):
        for v in bm_above.verts:
            if v.co.z < 0.042:
                v.co.z = 0.042

    objs.append(finalize_part("play_ceramic_sculpture", bm_wave, mats["ceramic"], smooth=True, sharp_deg=48.0, uv_scale=0.45))
    objs.append(finalize_part("play_teal_accents", bm_teal, mats["teal"], smooth=True, sharp_deg=44.0, uv_scale=0.60))
    objs.append(finalize_part("play_led_canopy", bm_led, mats["led"], smooth=True, sharp_deg=55.0))
    objs.append(finalize_part("play_timber_slats", bm_slats, mats["cedar"], smooth=True, sharp_deg=36.0, uv_scale=0.90))
    objs.append(finalize_part("play_oak_deck_ramp", bm_oak, mats["oak"], smooth=True, sharp_deg=38.0, uv_scale=0.80))
    objs.append(finalize_part("play_slide_railing_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=42.0, uv_scale=0.85))
    objs.append(finalize_part("play_climbing_holds", bm_holds, mats["hold_stone"], smooth=True, sharp_deg=55.0, detail=2))
    objs.append(finalize_part("play_climbing_rope_net", bm_rope, mats["rope"], smooth=True, sharp_deg=50.0, uv_scale=1.6))

    return objs, []


# ===========================================================================
# 2. PERGOLA  (7.20 x 3.48 x 2.84 m, kind=pergola, 29 inst.)
# ===========================================================================
def build_pergola(mats):
    """Sweeping organic solarpunk ribbon-arch pergola with spaced warm cedar shade
    louvers, glowing LED arch coves, integrated sculptural curved bench & rear planter
    trough, rooftop planter rim, and lush Exolune 3D flora + draping hanging vines."""
    objs = []

    def roof_z(x):
        # Bold graceful undulating wave arch matching pergola-clean.png (crests at 2.60 m + moss -> exact 2.84 m!)
        u = max(-1.0, min(1.0, x / 3.55))
        return 2.26 + 0.34 * math.cos(math.pi * (u + 0.20) * 0.76) - 0.12 * (u * u)

    bm_cer = bmesh.new()
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    bm_cedar = bmesh.new()
    bm_oak = bmesh.new()
    bm_soil = bmesh.new()
    bm_moss = bmesh.new()
    bm_wisteria = bmesh.new()

    # 1. Twin Sculptural Sweeping End Arch Piers (Left -X and Right +X, grounded flat at Z=0.000)
    # Each pier rises from rear-offset ground foot (y = +0.55..+1.30) and arches boldly forward to canopy front (-1.68)
    for side_x in (-1.0, 1.0):
        x_base = side_x * 3.38
        z_top = roof_z(side_x * 3.12) - 0.16
        # Spine sweeps from ground foot upward and inward to fuse cleanly UNDER the overhead canopy ring!
        spine = [
            bezier3(
                (x_base,                 0.72, 0.000),
                (x_base + side_x * 0.24, 0.90, 0.88),
                (x_base + side_x * 0.14, 0.32, 1.88),
                (side_x * 3.10,         -0.22, z_top),
                i / 14.0,
            )
            for i in range(15)
        ]
        cer_rings = []
        tl_rings = []
        led_pts = []
        for i, p in enumerate(spine):
            t = i / 14.0
            tang = (spine[min(14, i + 1)] - spine[max(0, i - 1)]).normalized()
            # Local lateral axis runs roughly along Y (depth of arch pier!)
            lat_y = Vector((0, 1, 0))
            in_n = tang.cross(lat_y).normalized()
            if in_n.x * side_x > 0:
                in_n = -in_n  # points inward toward X=0
            # Pier widens dramatically in Y near top so it spans from canopy front (-1.58) to rear (+1.18)!
            hy = 0.60 + 0.80 * (t ** 1.45)
            ht = 0.26 - 0.08 * math.sin(math.pi * t)
            # Rounded architectural 8-point pier section
            sec = [
                (-hy * 0.78, -ht), ( hy * 0.78, -ht), ( hy, -ht * 0.35), ( hy, ht * 0.40),
                ( hy * 0.78,  ht), (-hy * 0.78,  ht), (-hy,  ht * 0.40), (-hy, -ht * 0.35),
            ]
            ring = []
            for sy, sn in sec:
                q = p + lat_y * sy + in_n * sn
                if i == 0:
                    q.z = 0.000
                elif q.z < 0.0:
                    q.z = 0.0
                ring.append(bm_cer.verts.new(q))
            cer_rings.append(ring)

            # Deep anodized dark-teal inner arch soffit recessed along inward face (+in_n)
            if i >= 1:
                hy_t = hy * 0.80
                tl_rings.append([
                    bm_teal.verts.new(p + lat_y * (-hy_t) + in_n * (ht * 0.88)),
                    bm_teal.verts.new(p + lat_y * ( hy_t) + in_n * (ht * 0.88)),
                    bm_teal.verts.new(p + lat_y * ( hy_t * 0.90) + in_n * (ht * 1.12)),
                    bm_teal.verts.new(p + lat_y * (-hy_t * 0.90) + in_n * (ht * 1.12)),
                ])
                # Glowing curved warm-amber LED strip tracing the front inner edge of both arches!
                if 2 <= i <= 13:
                    led_pts.append(p + lat_y * (-hy * 0.84) + in_n * (ht * 1.05))

        for r0, r1 in zip(cer_rings, cer_rings[1:]):
            for k in range(8):
                kn = (k + 1) % 8
                bm_cer.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_cer.faces.new(list(reversed(cer_rings[0])))
        bm_cer.faces.new(cer_rings[-1])
        for r0, r1 in zip(tl_rings, tl_rings[1:]):
            for k in range(4):
                kn = (k + 1) % 4
                bm_teal.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_teal.faces.new(list(reversed(tl_rings[0])))
        bm_teal.faces.new(tl_rings[-1])
        add_tube_along_path(bm_led, led_pts, 0.020, segs=6)

    # 2. Sweeping Cantilevered Overhead Ceramic Canopy Perimeter Ring (Subdivided along X so it arches cleanly!)
    # Subdivide long +Y and -Y straight edges into 18 stations so rim follows roof_z(x) seamlessly!
    raw_can = add_rounded_rect_loop(0.0, -0.22, hx=3.58, hy=1.50, r=0.58, corner_segs=5)
    outer_can = []
    for i in range(len(raw_can)):
        p0 = raw_can[i]
        p1 = raw_can[(i + 1) % len(raw_can)]
        seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        n_sub = max(1, int(round(seg_len / 0.34)))
        for s in range(n_sub):
            f = s / n_sub
            outer_can.append((p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f))
    n_c = len(outer_can)
    can_norms = []
    for i in range(n_c):
        p0 = Vector((*outer_can[(i - 1) % n_c], 0.0))
        p1 = Vector((*outer_can[i], 0.0))
        p2 = Vector((*outer_can[(i + 1) % n_c], 0.0))
        t1 = (p1 - p0).normalized()
        t2 = (p2 - p1).normalized()
        n1, n2 = Vector((t1.y, -t1.x, 0.0)), Vector((t2.y, -t2.x, 0.0))
        nm = (n1 + n2).normalized()
        nm /= max(0.60, nm.dot(n1))
        can_norms.append(nm)

    # Hollow closed torus-frame cross-section around the open louver ceiling, with recessed top planter channel!
    rim_prof = [
        ( 0.00, -0.02),   # outer bullnose lip
        (-0.08, -0.14),   # outer lower chamfer
        (-0.46, -0.16),   # inner soffit underside
        (-0.56, -0.04),   # inner skylight lip bottom
        (-0.56,  0.07),   # inner skylight lip top
        (-0.46,  0.11),   # inner planter rim top
        (-0.42,  0.02),   # recessed soil trough inner wall
        (-0.14,  0.02),   # recessed soil trough outer wall
        (-0.08,  0.11),   # outer planter rim top
        (-0.01,  0.06),   # outer upper bullnose
    ]
    c_rings = []
    for dn, dz in rim_prof:
        ring = []
        for i, (px, py) in enumerate(outer_can):
            nm = can_norms[i]
            nx, ny = px + nm.x * dn, py + nm.y * dn
            # Slight downward cant toward front (-Y) for rain runoff & dynamic profile
            slope_y = 0.05 * ((ny + 0.22) / 1.50)
            ring.append(bm_cer.verts.new((nx, ny, roof_z(nx) + dz + slope_y)))
        c_rings.append(ring)
    m_p = len(c_rings)
    for j in range(m_p):
        jn = (j + 1) % m_p
        r0, r1 = c_rings[j], c_rings[jn]
        for i in range(n_c):
            inext = (i + 1) % n_c
            bm_cer.faces.new((r0[i], r0[inext], r1[inext], r1[i]))

    # Recessed dark soil ribbon & organic moss pillows crowning the canopy perimeter rim (reaches Z~2.83 m!)
    soil_rings = []
    for dn, dz in ((-0.41, 0.04), (-0.28, 0.085), (-0.15, 0.04)):
        ring = []
        for i, (px, py) in enumerate(outer_can):
            nm = can_norms[i]
            nx, ny = px + nm.x * dn, py + nm.y * dn
            slope_y = 0.05 * ((ny + 0.22) / 1.50)
            ring.append(bm_soil.verts.new((nx, ny, roof_z(nx) + dz + slope_y)))
        soil_rings.append(ring)
    for r0, r1 in zip(soil_rings, soil_rings[1:]):
        for i in range(n_c):
            inext = (i + 1) % n_c
            bm_soil.faces.new((r0[i], r0[inext], r1[inext], r1[i]))

    # Continuous lush contoured moss/vine foliage ribbon wrapping the ENTIRE canopy planter rim (zero isolated dots!)
    moss_in = []
    moss_mid = []
    moss_out = []
    rng = random.Random(202)
    for i, (px, py) in enumerate(outer_can):
        nm = can_norms[i]
        wave_m = 0.035 * math.sin(i * 1.7) + 0.020 * math.cos(i * 3.1)
        for dn, dz, target in ((-0.46, 0.08, moss_in), (-0.26, 0.17 + wave_m, moss_mid), (-0.06, 0.09, moss_out)):
            nx, ny = px + nm.x * dn, py + nm.y * dn
            slope_y = 0.05 * ((ny + 0.22) / 1.50)
            target.append(bm_moss.verts.new((nx, ny, roof_z(nx) + dz + slope_y)))
    for i in range(n_c):
        inext = (i + 1) % n_c
        bm_moss.faces.new((moss_in[i], moss_in[inext], moss_mid[inext], moss_mid[i]))
        bm_moss.faces.new((moss_mid[i], moss_mid[inext], moss_out[inext], moss_out[i]))
        bm_moss.faces.new((moss_out[i], moss_out[inext], moss_in[inext], moss_in[i]))

    # 3. Overhead Spaced Warm Cedar Shade Louvers (Longitudinal Slats + Transverse Structural Rafters!)
    # 7 longitudinal warm cedar beams following the gentle roof wave curve
    for iy in range(7):
        vy = -1.16 + iy * (1.84 / 6.0)
        slope_y = 0.05 * ((vy + 0.22) / 1.50)
        pts_slat = []
        for ix in range(11):
            ux = -3.02 + ix * (6.04 / 10.0)
            pts_slat.append(Vector((ux, vy, roof_z(ux) - 0.04 + slope_y)))
        # Swept crisp rectangular cedar louver (w=0.075, h=0.11)
        b_rings = []
        for p in pts_slat:
            b_rings.append([
                bm_cedar.verts.new((p.x, p.y - 0.036, p.z - 0.055)),
                bm_cedar.verts.new((p.x, p.y + 0.036, p.z - 0.055)),
                bm_cedar.verts.new((p.x, p.y + 0.036, p.z + 0.055)),
                bm_cedar.verts.new((p.x, p.y - 0.036, p.z + 0.055)),
            ])
        for r0, r1 in zip(b_rings, b_rings[1:]):
            for k in range(4):
                kn = (k + 1) % 4
                bm_cedar.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_cedar.faces.new(list(reversed(b_rings[0])))
        bm_cedar.faces.new(b_rings[-1])

    # 6 transverse cedar cross-rafters tying the longitudinal louvers cleanly into the front & back canopy rims
    for rx in np.linspace(-2.45, 2.45, 6):
        rz = roof_z(float(rx)) - 0.06
        add_box(bm_cedar, (float(rx), -0.22, rz), (0.085, 2.18, 0.095),
                rot=Matrix.Rotation(math.radians(1.8), 4, "X"), bevel=0.009, bevel_segs=1)

    # 18 graceful hanging purple wisteria racemes draping visibly beneath the cedar slats & front brow!
    wist_coords = [
        (-2.85, -1.25), (-2.35, -0.85), (-1.95, -1.30), (-1.45, -0.45),
        (-1.10, -1.15), (-0.65, -0.80), (-0.20, -1.30), ( 0.20, -0.45),
        ( 0.60, -1.05), ( 1.05, -0.70), ( 1.50, -1.28), ( 1.95, -0.55),
        ( 2.40, -1.10), ( 2.85, -0.75), (-1.80,  0.22), (-0.40,  0.18),
        ( 0.85,  0.22), ( 2.05,  0.24),
    ]
    for wx, wy in wist_coords:
        slope_y = 0.05 * ((wy + 0.22) / 1.50)
        add_wisteria_raceme(bm_wisteria, (wx, wy, roof_z(wx) - 0.04 + slope_y),
                            length=rng.uniform(0.36, 0.64), radius=rng.uniform(0.052, 0.074), segs=6)

    # 4. Integrated Sculptural Closed-Loop Ribbon Bench & Behind-Bench Planter Trough (Grounded flush at Z=0.000!)
    n_bx = 28
    bx_vals = np.linspace(-2.90, 2.90, n_bx)
    bench_rings = []
    back_rings = []
    b_led_pts = []

    for i, bx in enumerate(bx_vals):
        u = -1.0 + 2.0 * i / (n_bx - 1)
        # Smooth organic tapering end loops curving cleanly into rounded closed noses!
        end_w = math.sqrt(max(0.04, 1.0 - (u ** 4)))
        z_crest = 0.56 + 0.62 * (0.45 + 0.55 * math.sin(math.pi * (u * 0.56 + 0.14))) * (end_w ** 0.72)
        z_bot = 0.000 if abs(u) > 0.34 else 0.075 * math.cos(math.pi * u / 0.68) ** 2
        y_front = -0.44 * (0.48 + 0.52 * end_w)
        y_back = 1.66 * (0.58 + 0.42 * end_w)
        # At both ends (|u| > 0.84), lift the front bench seat shelf into the rounded ceramic end-wrap cheek!
        wrap_lift = 0.0 if abs(u) < 0.80 else ((abs(u) - 0.80) / 0.20) ** 1.4
        z_seat_bed = 0.41 + wrap_lift * (z_crest - 0.46)

        sec_yz = [
            (y_front + 0.18, z_bot),
            (y_front,        z_bot + 0.14),
            (y_front - 0.05, 0.34 + wrap_lift * 0.14),
            (y_front + 0.08, z_seat_bed + 0.03),
            ( 0.42,          z_seat_bed),
            ( 0.48,          z_crest - 0.04),
            ( 0.56,          z_crest + 0.04),
            ( 0.72,          z_crest + 0.04),
            ( 0.76,          z_crest - 0.14),
            (y_back - 0.24,  z_crest - 0.14),
            (y_back - 0.18,  z_crest + 0.03),
            (y_back - 0.04,  z_crest + 0.02),
            (y_back,         z_crest * 0.55),
            (y_back - 0.10,  z_bot + 0.08),
            (y_back - 0.26,  z_bot),
        ]
        bench_rings.append([bm_cer.verts.new((float(bx), py, pz)) for py, pz in sec_yz])

        if abs(u) <= 0.82:
            z_btop = z_crest - 0.03
            back_rings.append([
                bm_oak.verts.new((float(bx), 0.30, 0.41)),
                bm_oak.verts.new((float(bx), 0.38, 0.41)),
                bm_oak.verts.new((float(bx), 0.48, z_btop)),
                bm_oak.verts.new((float(bx), 0.40, z_btop)),
            ])
            b_led_pts.append((float(bx), 0.40, z_btop + 0.018))

    m_b = len(bench_rings[0])
    for r0, r1 in zip(bench_rings, bench_rings[1:]):
        for k in range(m_b):
            kn = (k + 1) % m_b
            bm_cer.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bm_cer.faces.new(bench_rings[0])
    bm_cer.faces.new(list(reversed(bench_rings[-1])))

    for r0, r1 in zip(back_rings, back_rings[1:]):
        for k in range(4):
            kn = (k + 1) % 4
            bm_oak.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bm_oak.faces.new(back_rings[0])
    bm_oak.faces.new(list(reversed(back_rings[-1])))
    add_tube_along_path(bm_led, b_led_pts, 0.022, segs=6)

    # Recessed dark-teal front bench base cove & segmented beveled warm oak seat cushion blocks!
    add_box(bm_teal, (0.0, -0.04, 0.29), (4.65, 0.72, 0.22), bevel=0.06, bevel_segs=2)
    n_seat = 12
    sx0, sx1 = -2.30, 2.30
    gap = 0.014
    sw = (sx1 - sx0 - gap * (n_seat - 1)) / n_seat
    for i in range(n_seat):
        cx_s = sx0 + (i + 0.5) * sw + i * gap
        add_box(bm_oak, (cx_s, -0.03, 0.455), (sw, 0.70, 0.13), bevel=0.026, bevel_segs=2)

    # Behind-bench planter soil bed & organic moss cushions (Y in [0.74, 1.42])
    p_xs = np.linspace(-2.55, 2.55, 16)
    p_grid = []
    for px in p_xs:
        u = float(px) / 2.86
        end_w = math.sqrt(max(0.08, 1.0 - (u ** 4)))
        z_crest = 0.78 + 0.38 * (0.5 + 0.5 * math.sin(math.pi * (u * 0.62 + 0.15))) * end_w
        y_back = 1.66 * (0.72 + 0.28 * end_w) - 0.20
        row = []
        for iy in range(4):
            vf = iy / 3.0
            py = 0.74 + vf * max(0.20, y_back - 0.74)
            dome = 0.055 * math.sin(math.pi * vf)
            row.append(bm_soil.verts.new((float(px), py, z_crest - 0.07 + dome)))
        p_grid.append(row)
    for ix in range(len(p_xs) - 1):
        for iy in range(3):
            bm_soil.faces.new((p_grid[ix][iy], p_grid[ix + 1][iy], p_grid[ix + 1][iy + 1], p_grid[ix][iy + 1]))

    def planter_z_at(px):
        u = max(-0.92, min(0.92, px / 2.86))
        end_w = math.sqrt(max(0.08, 1.0 - (u ** 4)))
        return 0.78 + 0.38 * (0.5 + 0.5 * math.sin(math.pi * (u * 0.62 + 0.15))) * end_w - 0.02

    for px_m in np.linspace(-2.25, 2.25, 9):
        add_moss_pillow(bm_moss, (float(px_m), 1.05, planter_z_at(float(px_m))), 0.34, 0.24, 0.08, seed=int(abs(px_m * 100) + 17))

    objs.append(finalize_part("pergola_ceramic_arch", bm_cer, mats["ceramic"], smooth=True, sharp_deg=44.0, uv_scale=0.42))
    objs.append(finalize_part("pergola_teal_soffits", bm_teal, mats["teal"], smooth=True, sharp_deg=44.0, uv_scale=0.55))
    objs.append(finalize_part("pergola_led_coves", bm_led, mats["led"], smooth=True, sharp_deg=55.0))
    objs.append(finalize_part("pergola_cedar_louvers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.75))
    objs.append(finalize_part("pergola_oak_bench", bm_oak, mats["oak"], smooth=True, sharp_deg=38.0, uv_scale=0.75))
    objs.append(finalize_part("pergola_planter_soil", bm_soil, mats["soil"], smooth=True, sharp_deg=50.0, uv_scale=1.0))
    objs.append(finalize_part("pergola_planter_moss", bm_moss, mats["moss"], smooth=True, sharp_deg=55.0, uv_scale=1.3))
    objs.append(finalize_part("pergola_wisteria_racemes", bm_wisteria, mats["flower_purple"], smooth=True, sharp_deg=55.0, detail=2))

    # 5. Lush Exolune 3D Ground Flora + Trailing Hanging Vines (`props.json`, 24 placements!)
    placements = []
    # Behind-bench planter bed (10 lush overlapping perennials & purple blossoms)
    bench_flora = [
        ("garden_fern_wood_arching",    -2.25, 0.98, 0.46),
        ("garden_flower_wood_violet",   -1.75, 1.04, 0.56),
        ("garden_flower_wood_anemone",  -1.25, 0.96, 0.48),
        ("garden_sorrel_wood_round",    -0.70, 1.08, 0.50),
        ("garden_fern_wood_arching",    -0.12, 1.02, 0.54),
        ("garden_flower_wood_violet",    0.48, 1.04, 0.58),
        ("garden_flower_wood_anemone",   1.02, 0.96, 0.48),
        ("garden_fern_wood_arching",     1.55, 1.06, 0.50),
        ("garden_flower_wood_violet",    2.05, 1.00, 0.50),
        ("garden_sorrel_wood_round",     2.45, 0.94, 0.38),
    ]
    for pid, fx, fy, sc in bench_flora:
        placements.append(flora_item(pid, fx, fy, planter_z_at(fx), sc, rng.uniform(-180, 180),
                                     sky_vis=0.88, warm_lamp=0.0, ao=0.88))

    # Rooftop perimeter green crown (14 lush overlapping clusters crowning the sunlit canopy brow!)
    roof_flora = [
        ("garden_fern_wood_arching",    -3.10, -0.90, 0.62),
        ("garden_flower_wood_violet",   -2.55, -1.36, 0.64),
        ("garden_sorrel_wood_round",    -1.95, -1.42, 0.58),
        ("garden_flower_wood_anemone",  -1.30, -1.44, 0.62),
        ("garden_fern_wood_arching",    -0.65, -1.44, 0.68),
        ("garden_flower_wood_violet",    0.05, -1.44, 0.66),
        ("garden_sorrel_wood_round",     0.72, -1.42, 0.60),
        ("garden_flower_wood_violet",    1.40, -1.40, 0.64),
        ("garden_fern_wood_arching",     2.08, -1.36, 0.64),
        ("garden_flower_wood_anemone",   2.75, -1.16, 0.60),
        ("garden_fern_wood_arching",    -2.20,  0.96, 0.62),
        ("garden_flower_wood_violet",   -0.80,  0.98, 0.64),
        ("garden_sorrel_wood_round",     0.65,  0.98, 0.58),
        ("garden_flower_wood_anemone",   2.10,  0.94, 0.60),
    ]
    for pid, fx, fy, sc in roof_flora:
        slope_y = 0.05 * ((fy + 0.22) / 1.50)
        placements.append(flora_item(pid, fx, fy, roof_z(fx) + 0.05 + slope_y, sc, rng.uniform(-180, 180),
                                     sky_vis=0.92, warm_lamp=0.0, ao=0.88))

    # 12 lush trailing `garden_hanging` vines cascading from canopy brow & down through cedar slats!
    hang_specs = [
        (-3.00, -1.18, 1.05, 195.0),
        (-2.25, -1.42, 1.15, 180.0),
        (-1.50, -1.46, 1.18, 174.0),
        (-0.70, -1.46, 1.22, 184.0),
        ( 0.15, -1.46, 1.18, 178.0),
        ( 0.95, -1.44, 1.16, 186.0),
        ( 1.80, -1.42, 1.14, 175.0),
        ( 2.65, -1.24, 1.08, 162.0),
        (-1.45, -0.35, 0.98,  90.0),
        ( 0.30, -0.30, 1.02, -90.0),
        (-1.20,  0.92, 0.96,   0.0),
        ( 1.35,  0.92, 0.96,   0.0),
    ]
    for hx, hy, sc, ydeg in hang_specs:
        slope_y = 0.05 * ((hy + 0.22) / 1.50)
        placements.append(flora_item("garden_hanging", hx, hy, roof_z(hx) - 0.01 + slope_y, sc, ydeg,
                                     sky_vis=0.88, warm_lamp=0.0, ao=0.88))

    return objs, placements


# ===========================================================================
# 3. DRINKING_FOUNTAIN  (0.69 x 0.67 x 1.50 m, kind=fountain, 28 inst.)
# ===========================================================================
def build_drinking_fountain(mats):
    """Monolithic solarpunk ceramic & anodized-teal drinking fountain column with
    seamless diagonal wrap joint, smooth cantilevered domed hood, warm LED brow arc,
    brushed-steel gooseneck spout & recessed circular basin, shimmering water stream
    & pool (`arch_water` role 29), water-drop emblem, push-button, and carved lower
    recessed pet drinking bowl alcove."""
    objs = []

    R_OUT = 0.334   # exact match to legacy 0.68 x 0.67 m circular footprint
    R_TEAL = 0.312
    bm_cer = bmesh.new()
    bm_seam = bmesh.new()
    bm_teal = bmesh.new()
    bm_steel = bmesh.new()
    bm_bronze = bmesh.new()
    bm_led = bmesh.new()
    bm_water = bmesh.new()

    # 1. Dark-Bronze Recessed Ground Plinth Shadow Collar (Z = 0.000..0.026)
    add_cylinder(bm_bronze, (0, 0, 0.000), (0, 0, 0.026), R_OUT * 0.95, R_OUT * 0.96, segs=36)

    # 2. Inner Solid Smooth Dark-Teal Cylinder Drum (Z = 0.16..0.860, notched cleanly behind lower pet-bowl alcove!)
    pet_ang = 1.5 * math.pi + 0.95   # visible right-front lower skirt!
    n_td = 48
    td_zs = [0.155, 0.255, 0.48, 0.70, 0.860]
    td_rings = []
    for tz in td_zs:
        ring = []
        for k in range(n_td):
            a = math.tau * k / n_td
            da = ((a - pet_ang + math.pi) % math.tau) - math.pi
            # Pull inner teal drum cleanly inward behind the lower pet-bowl cove so ZERO teal bleeds out!
            rt = R_TEAL
            if tz < 0.26 and abs(da) < 0.45:
                rt = 0.205
            ring.append(bm_teal.verts.new((rt * math.cos(a), rt * math.sin(a), tz)))
        td_rings.append(ring)
    for r0, r1 in zip(td_rings, td_rings[1:]):
        for k in range(n_td):
            kn = (k + 1) % n_td
            bm_teal.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_teal.faces.new(list(reversed(td_rings[0])))
    bm_teal.faces.new(td_rings[-1])

    # 3. Outer Ivory Ceramic Lower Column with RAZOR-SMOOTH Continuous Parametric Diagonal Wrap!
    n_ang = 56
    angs = [math.tau * k / n_ang for k in range(n_ang)]

    def lower_ceramic_ztop(a):
        da = ((a - 1.5 * math.pi + math.pi) % math.tau) - math.pi
        if -0.95 <= da <= 0.88:
            t = (da - (-0.95)) / (0.88 - (-0.95))
            s = t * t * (3.0 - 2.0 * t)
            return 0.168 + 0.698 * (0.35 * t + 0.65 * s)
        return 0.866

    def lower_radius(a, z):
        da = ((a - pet_ang + math.pi) % math.tau) - math.pi
        if abs(da) < 0.34 and z < 0.235:
            u_a = math.cos(math.pi * 0.5 * da / 0.34)
            u_z = math.sin(math.pi * max(0.0, min(1.0, (z - 0.02) / 0.215))) ** 0.55
            return R_OUT - 0.095 * u_a * u_z
        return R_OUT

    # 6 smooth vertical bands stretching cleanly from z=0.022 up to exact smooth z_top(a) + inward beveled return lip!
    v_fracs = [0.0, 0.18, 0.42, 0.70, 0.94, 1.0]
    wrap_rings = []
    for f in v_fracs:
        ring = []
        for a in angs:
            zt = lower_ceramic_ztop(a)
            z = 0.022 + (zt - 0.022) * f
            r = lower_radius(a, z) * (0.975 if f == 0.0 else 1.0)
            ring.append(bm_cer.verts.new((r * math.cos(a), r * math.sin(a), z)))
        wrap_rings.append(ring)
    # Beveled inner lip returning cleanly to meet the dark-teal drum (ZERO gap, crisp rounded diagonal edge!)
    lip_ring = [bm_cer.verts.new(((R_TEAL - 0.004) * math.cos(a), (R_TEAL - 0.004) * math.sin(a),
                                  lower_ceramic_ztop(a) - 0.008)) for a in angs]
    wrap_rings.append(lip_ring)
    for r0, r1 in zip(wrap_rings, wrap_rings[1:]):
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_cer.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_cer.faces.new(list(reversed(wrap_rings[0])))

    # Crisp subtle lower architectural panel seam ring (Z = 0.165 m, interrupted cleanly at pet-bowl alcove)
    seam_pts = []
    for k in range(n_ang):
        a = angs[k]
        da = ((a - pet_ang + math.pi) % math.tau) - math.pi
        if abs(da) > 0.38:
            seam_pts.append((R_OUT * 1.002 * math.cos(a), R_OUT * 1.002 * math.sin(a), 0.166))
    if len(seam_pts) > 4:
        add_tube_along_path(bm_seam, seam_pts, 0.004, segs=4)

    # 4. Seamless Sculpted Upper C-Shell (Z = 0.858..1.28) + Closed Seamless Domed Canopy Crown (Z = 1.24..1.500)!
    # Separating the open cylindrical C-alcove (z=0.858..1.30) from the closed 360-deg smooth domed hood cap
    # guarantees ZERO V-notch on the forehead and ZERO pinch dimples on the rear!
    n_u = 32
    u_angs = [math.radians(-40.0 + 260.0 * k / (n_u - 1)) for k in range(n_u)]
    z_cyl = [0.858, 0.98, 1.12, 1.24, 1.31]
    out_g, in_g = [], []
    for iz, z in enumerate(z_cyl):
        # Gently narrow the front alcove arch opening as we approach the dome brow (z=1.24..1.31)
        phi_c = max(0.0, (z - 1.12) / 0.19)
        r_s = math.sqrt(max(0.76, 1.0 - 0.16 * phi_c * phi_c))
        ro = R_OUT * r_s
        ri = (R_OUT - 0.086) * r_s
        out_g.append([bm_cer.verts.new((ro * math.cos(a), ro * math.sin(a), z)) for a in u_angs])
        in_g.append([bm_cer.verts.new((ri * math.cos(a), ri * math.sin(a), z)) for a in u_angs])
    for iz in range(len(z_cyl) - 1):
        for k in range(n_u - 1):
            bm_cer.faces.new((out_g[iz][k], out_g[iz][k + 1], out_g[iz + 1][k + 1], out_g[iz + 1][k]))
            bm_cer.faces.new((in_g[iz][k + 1], in_g[iz][k], in_g[iz + 1][k], in_g[iz + 1][k + 1]))
        bm_cer.faces.new((in_g[iz][0], out_g[iz][0], out_g[iz + 1][0], in_g[iz + 1][0]))
        bm_cer.faces.new((out_g[iz][-1], in_g[iz][-1], in_g[iz + 1][-1], out_g[iz + 1][-1]))
    for k in range(n_u - 1):
        bm_cer.faces.new((out_g[0][k + 1], out_g[0][k], in_g[0][k], in_g[0][k + 1]))
        bm_cer.faces.new((out_g[-1][k], out_g[-1][k + 1], in_g[-1][k + 1], in_g[-1][k]))

    # Seamless closed 360-deg smooth spherical dome hood crowning Z = 1.24..1.500 (ZERO forehead V-notch!)
    n_dm = 40
    dm_rings = []
    # Base ring dips cleanly over the front brow & hugs back cylinder smoothly
    dm_phis = [0.0, 0.18, 0.38, 0.58, 0.76, 0.90]
    for phi in dm_phis:
        r_d = R_OUT * math.sqrt(max(0.04, 1.0 - phi * phi))
        z_d = 1.22 + 0.280 * phi
        ring = []
        for k in range(n_dm):
            a = math.tau * k / n_dm
            # Sculpted subtle front-brow arch cutout lift on the bottom ring so the arched front alcove opens cleanly!
            front_w = max(0.0, -math.sin(a))
            brow_lift = 0.135 * (front_w ** 1.6) * ((1.0 - phi) ** 1.8)
            ring.append(bm_cer.verts.new((r_d * math.cos(a), r_d * math.sin(a), z_d + brow_lift)))
        dm_rings.append(ring)
    dm_apex = bm_cer.verts.new((0.0, 0.0, 1.500))
    for r0, r1 in zip(dm_rings, dm_rings[1:]):
        for k in range(n_dm):
            kn = (k + 1) % n_dm
            bm_cer.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    for k in range(n_dm):
        kn = (k + 1) % n_dm
        bm_cer.faces.new((dm_rings[-1][k], dm_rings[-1][kn], dm_apex))
    # Close dome underside soffit smoothly
    dm_bot = bm_cer.verts.new((0.0, 0.0, 1.28))
    for k in range(n_dm):
        kn = (k + 1) % n_dm
        bm_cer.faces.new((dm_rings[0][kn], dm_rings[0][k], dm_bot))

    # Rich Anodized Dark-Teal Smooth Curved Alcove Back Liner (ra=0.228 clearly proud INSIDE white wall ri=0.248!)
    alc_rings = []
    for z, ra in ((0.855, 0.232), (1.00, 0.232), (1.14, 0.228), (1.26, 0.214), (1.35, 0.170)):
        ring = []
        for k in range(25):
            a = math.radians(-38.0 + 256.0 * k / 24.0)
            ring.append(bm_teal.verts.new((ra * math.cos(a), ra * math.sin(a) + 0.008, z)))
        alc_rings.append(ring)
    for r0, r1 in zip(alc_rings, alc_rings[1:]):
        for k in range(len(r0) - 1):
            bm_teal.faces.new((r0[k + 1], r0[k], r1[k], r1[k + 1]))
    # Cap top of teal alcove cleanly beneath dome soffit
    t_top = bm_teal.verts.new((0.0, 0.02, 1.36))
    for k in range(len(alc_rings[-1]) - 1):
        bm_teal.faces.new((alc_rings[-1][k + 1], alc_rings[-1][k], t_top))

    # 5. Prominent Glowing Curved Warm-Amber LED Hood Brow Arc (`role=6`, nestled right under the curved hood brow!)
    led_arc = []
    for k in range(17):
        u = -1.0 + 2.0 * k / 16.0
        a = math.radians(270.0 + 48.0 * u)
        led_arc.append((0.232 * math.cos(a), 0.262 * math.sin(a), 1.300 + 0.058 * (1.0 - u * u)))
    add_tube_along_path(bm_led, led_arc, 0.017, segs=8)

    # 6. Brushed Stainless-Steel Gooseneck Drinking Spout + Wall Rosette + Flush Push-Button
    add_cylinder(bm_bronze, (0.0, 0.04, 1.19), (0.0, 0.005, 1.19), 0.058, 0.055, segs=16)
    add_cylinder(bm_steel,  (0.0, 0.02, 1.19), (0.0, -0.022, 1.19), 0.050, 0.044, segs=16)
    spout_pts = [
        (0.0,  0.00, 1.19),
        (0.0, -0.075, 1.19),
        (0.0, -0.118, 1.180),
        (0.0, -0.138, 1.152),
        (0.0, -0.142, 1.110),
    ]
    add_tube_along_path(bm_steel, spout_pts, [0.022, 0.020, 0.019, 0.018, 0.017], segs=12)
    # Recessed push-button actuator cleanly on right-front ceramic shoulder (flush within R_OUT!)
    add_cylinder(bm_bronze, (0.212, -0.212, 0.80), (0.232, -0.232, 0.80), 0.027, 0.027, segs=12)
    add_cylinder(bm_steel,  (0.224, -0.224, 0.80), (0.239, -0.239, 0.80), 0.019, 0.017, segs=12)

    # 7. Wide Gleaming Brushed Stainless-Steel Circular Drinking Basin + Central Drain Grate (Z = 0.78..0.882)
    basin_c = Vector((0.0, -0.065, 0.0))
    b_segs = 32
    b_prof = [
        (0.252, 0.850),
        (0.252, 0.878),
        (0.230, 0.884),
        (0.208, 0.866),
        (0.198, 0.805),
        (0.142, 0.782),
        (0.042, 0.776),
    ]
    b_rings = []
    for br, bz in b_prof:
        b_rings.append([bm_steel.verts.new((basin_c.x + br * math.cos(math.tau * k / b_segs),
                                            basin_c.y + br * math.sin(math.tau * k / b_segs), bz))
                        for k in range(b_segs)])
    for r0, r1 in zip(b_rings, b_rings[1:]):
        for k in range(b_segs):
            kn = (k + 1) % b_segs
            bm_steel.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_steel.faces.new(b_rings[-1])
    add_cylinder(bm_bronze, (basin_c.x, basin_c.y, 0.774), (basin_c.x, basin_c.y, 0.782), 0.044, 0.044, segs=12)

    # 8. Crisp Raised Brushed-Steel Water-Drop Emblem Proud on the Smooth Dark-Teal Front Drum!
    drop_pts = []
    for k in range(18):
        t = math.tau * k / 18
        dx = 0.046 * math.sin(t) * (0.72 - 0.34 * math.cos(t))
        dz = 0.072 * math.cos(t)
        ang_d = 1.5 * math.pi - 0.14 + dx / R_TEAL
        drop_pts.append((ang_d, 0.56 + dz))
    r_em_in = R_TEAL - 0.002
    r_em_out = R_TEAL + 0.009
    v_in = [bm_steel.verts.new((r_em_in * math.cos(a), r_em_in * math.sin(a), z)) for a, z in drop_pts]
    v_out = [bm_steel.verts.new((r_em_out * math.cos(a), r_em_out * math.sin(a), z)) for a, z in drop_pts]
    for k in range(len(drop_pts)):
        kn = (k + 1) % len(drop_pts)
        bm_steel.faces.new((v_in[k], v_in[kn], v_out[kn], v_out[k]))
    bm_steel.faces.new(v_out)

    # 9. Clearly Visible Recessed Lower Pet Drinking Bowl in its Carved Right-Front Alcove (strictly inside R_OUT!)
    pet_c = Vector((0.232 * math.cos(pet_ang), 0.232 * math.sin(pet_ang), 0.0))
    p_segs = 18
    p_prof = [
        (0.094, 0.026), (0.094, 0.122), (0.082, 0.128),
        (0.072, 0.114), (0.068, 0.068), (0.032, 0.062),
    ]
    p_rings = []
    for pr, pz in p_prof:
        p_rings.append([bm_steel.verts.new((pet_c.x + pr * math.cos(math.tau * k / p_segs),
                                            pet_c.y + pr * math.sin(math.tau * k / p_segs), pz))
                        for k in range(p_segs)])
    for r0, r1 in zip(p_rings, p_rings[1:]):
        for k in range(p_segs):
            kn = (k + 1) % p_segs
            bm_steel.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_steel.faces.new(p_rings[-1])
    # Tiny chrome pet-bowl filler spout nib above pet bowl
    add_cylinder(bm_steel, (pet_c.x * 0.72, pet_c.y * 0.72, 0.185), (pet_c.x * 0.96, pet_c.y * 0.96, 0.165), 0.011, 0.008, segs=8)

    # 10. Real Shimmering Water Stream + Basin Water Pool + Pet Bowl Pool (`arch_water` role=29!)
    stream_pts = [
        (0.0, -0.142, 1.114),
        (0.0, -0.138, 1.035),
        (0.0, -0.132, 0.955),
        (0.0, -0.126, 0.885),
        (0.0, -0.124, 0.836),
    ]
    add_tube_along_path(bm_water, stream_pts, [0.015, 0.013, 0.012, 0.013, 0.020], segs=12, cap_start=False, cap_end=False)
    w_r_rings = []
    for rf in (0.22, 0.54, 0.84, 1.00):
        dz_rip = 0.005 * math.cos(rf * math.tau * 1.5) * (1.0 - 0.6 * rf)
        w_r_rings.append([bm_water.verts.new((basin_c.x + 0.204 * rf * math.cos(math.tau * k / 24),
                                              basin_c.y + 0.204 * rf * math.sin(math.tau * k / 24),
                                              0.842 + dz_rip)) for k in range(24)])
    w_ctr = bm_water.verts.new((basin_c.x, basin_c.y, 0.848))
    for k in range(24):
        kn = (k + 1) % 24
        bm_water.faces.new((w_ctr, w_r_rings[0][k], w_r_rings[0][kn]))
    for r0, r1 in zip(w_r_rings, w_r_rings[1:]):
        for k in range(24):
            kn = (k + 1) % 24
            bm_water.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    pw_ring = [bm_water.verts.new((pet_c.x + 0.072 * math.cos(math.tau * k / 16),
                                   pet_c.y + 0.072 * math.sin(math.tau * k / 16), 0.104)) for k in range(16)]
    bm_water.faces.new(pw_ring)

    objs.append(finalize_part("fountain_ceramic_column", bm_cer, mats["ceramic"], smooth=True, sharp_deg=44.0, uv_scale=1.1))
    objs.append(finalize_part("fountain_ceramic_seam", bm_seam, mats["ceramic_seam"], smooth=True, sharp_deg=45.0, detail=3))
    objs.append(finalize_part("fountain_teal_alcove", bm_teal, mats["teal"], smooth=True, sharp_deg=44.0, uv_scale=1.2))
    objs.append(finalize_part("fountain_steel_fittings", bm_steel, mats["steel"], smooth=True, sharp_deg=38.0, uv_scale=1.4))
    objs.append(finalize_part("fountain_bronze_trim", bm_bronze, mats["bronze"], smooth=True, sharp_deg=36.0, detail=2))
    objs.append(finalize_part("fountain_led_brow", bm_led, mats["led"], smooth=True, sharp_deg=55.0))
    objs.append(finalize_part("fountain_water_stream", bm_water, mats["water"], smooth=True, sharp_deg=60.0, uv_scale=2.0, planar_uv=True))

    rotate_objects_z(objs, -45.0)
    return objs, []


# ===========================================================================
# 4. PETAL_LAMP  (2.84 x 1.39 x 4.20 m, kind=lamp, 27 inst.)
# ===========================================================================
def build_petal_lamp(mats):
    """Single-piece continuous Class-A cantilevered solarpunk leaf-petal streetlight:
    monolithic G2 loft from flared pedestal base through S-curved neck seamlessly into
    the aerodynamic leaf-petal luminaire head (zero intersecting seams!), with recessed
    dark-teal flute channels, glowing curved vertical neck accent slit (`role=6`),
    recessed warm-amber underside oval diffuser (`role=6`), and flush conforming top
    PV solar cell array (`role=3`)."""
    objs = []

    bm_cer = bmesh.new()
    bm_seam = bmesh.new()
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    bm_pv = bmesh.new()
    bm_steel = bmesh.new()
    bm_bronze = bmesh.new()

    # 1. Dark-Bronze Recessed Ground Base Shadow Collar (Z = 0.000..0.036, centered at x=-0.68)
    add_cylinder(bm_bronze, (-0.68, 0.0, 0.000), (-0.68, 0.0, 0.038), 0.54, 0.53, segs=32)

    # 2. ONE SINGLE CONTINUOUS CLASS-A LOFT from Ground Foot to Leaf-Petal Nose Tip!
    # Control table: (x, z, r_thick_n, r_width_y)
    # Note: along vertical base, norm_n = (+1,0,0) and -norm_n = (-1,0,0).
    # As spine curves forward into horizontal petal, norm_n rotates smoothly to (0,0,-1) [underside]
    # and -norm_n rotates smoothly to (0,0,+1) [sunlit top]! ZERO intersecting parts!
    loft_ctrl = [
        (-0.68, 0.025, 0.54, 0.58),   # 0: Flared pedestal base (Z=0.025)
        (-0.70, 0.48,  0.43, 0.45),   # 1
        (-0.78, 1.05,  0.33, 0.34),   # 2
        (-0.92, 1.68,  0.25, 0.26),   # 3: Slender sculptural waist curving back to -X
        (-1.08, 2.32,  0.22, 0.24),   # 4
        (-1.16, 2.92,  0.22, 0.26),   # 5: Deepest concave C-neck curve
        (-1.06, 3.44,  0.21, 0.32),   # 6: Sweeping neck shoulder
        (-0.72, 3.80,  0.19, 0.46),   # 7: Transition into leaf-petal wing
        (-0.22, 3.98,  0.17, 0.67),   # 8: Broad cantilevered leaf-petal body
        ( 0.34, 4.06,  0.15, 0.75),   # 9: Peak petal chord width (smooths to Y = +-0.69 m!)
        ( 0.88, 4.09,  0.12, 0.61),   # 10: Aerodynamic forward taper
        ( 1.24, 4.08,  0.075, 0.32),  # 11: Slender nose taper
        ( 1.41, 4.05,  0.028, 0.09),  # 12: Rounded leaf-petal tip
    ]

    n_st = 44
    ts_in = np.linspace(0, 1, len(loft_ctrl))
    ts_out = np.linspace(0, 1, n_st)
    sx = np.interp(ts_out, ts_in, [c[0] for c in loft_ctrl])
    sz = np.interp(ts_out, ts_in, [c[1] for c in loft_ctrl])
    srn = np.interp(ts_out, ts_in, [c[2] for c in loft_ctrl])
    sry = np.interp(ts_out, ts_in, [c[3] for c in loft_ctrl])
    for _ in range(5):
        sx[1:-1] = 0.25 * sx[:-2] + 0.50 * sx[1:-1] + 0.25 * sx[2:]
        sz[1:-1] = 0.25 * sz[:-2] + 0.50 * sz[1:-1] + 0.25 * sz[2:]
        srn[1:-1] = 0.25 * srn[:-2] + 0.50 * srn[1:-1] + 0.25 * srn[2:]
        sry[1:-1] = 0.25 * sry[:-2] + 0.50 * sry[1:-1] + 0.25 * sry[2:]

    # Precompute smooth frame (pos, norm_n, side_y) at every station
    frames = []
    for i in range(n_st):
        p = Vector((float(sx[i]), 0.0, float(sz[i])))
        p0 = Vector((float(sx[max(0, i - 1)]), 0.0, float(sz[max(0, i - 1)])))
        p1 = Vector((float(sx[min(n_st - 1, i + 1)]), 0.0, float(sz[min(n_st - 1, i + 1)])))
        tang = (p1 - p0).normalized()
        side_y = Vector((0.0, 1.0, 0.0))
        norm_n = side_y.cross(tang).normalized()  # (+X at base -> -Z on petal underside!)
        if i == 0:
            norm_n = Vector((1.0, 0.0, 0.0))
        frames.append((p, norm_n, side_y, float(srn[i]), float(sry[i])))

    n_sec = 28
    loft_rings = []
    for i, (p, norm_n, side_y, rn, ry) in enumerate(frames):
        t = i / (n_st - 1)
        ring = []
        for k in range(n_sec):
            a = math.tau * k / n_sec
            ca, sa = math.cos(a), math.sin(a)
            # Subtle airfoil flattening on cantilevered petal (t > 0.55) + recessed underside diffuser cavity!
            rn_mod = rn
            if ca > 0.0 and t > 0.58 and t < 0.96:
                # Underside luminaire pocket smoothly recessed inward to house dark-teal bezel & glowing amber lens
                u_p = math.sin(math.pi * (t - 0.58) / 0.38) ** 0.7
                rn_mod = rn * (1.0 - 0.42 * u_p * (ca ** 1.3))
            elif ca < -0.35 and t < 0.34:
                # Recessed flute pocket on lower pedestal outer curve (-X)
                u_l = math.sin(math.pi * max(0.0, min(1.0, (t - 0.02) / 0.32)))
                rn_mod = rn * (1.0 - 0.22 * u_l * ((-ca - 0.35) / 0.65) ** 1.3)
            elif ca > 0.35 and 0.28 < t < 0.62:
                # Recessed flute pocket on concave inner neck curve (+norm_n)
                u_n = math.sin(math.pi * (t - 0.28) / 0.34)
                rn_mod = rn * (1.0 - 0.26 * u_n * ((ca - 0.35) / 0.65) ** 1.3)
            q = p + norm_n * (ca * rn_mod) + side_y * (sa * ry)
            if i == 0:
                q.z = 0.024
            ring.append(bm_cer.verts.new(q))
        loft_rings.append(ring)

    for r0, r1 in zip(loft_rings, loft_rings[1:]):
        for k in range(n_sec):
            kn = (k + 1) % n_sec
            bm_cer.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_cer.faces.new(list(reversed(loft_rings[0])))
    # Smooth rounded nose cap at leaf-petal tip!
    tip_p = frames[-1][0] + Vector((0.035, 0.0, -0.004))
    tip_v = bm_cer.verts.new(tip_p)
    for k in range(n_sec):
        kn = (k + 1) % n_sec
        bm_cer.faces.new((loft_rings[-1][k], loft_rings[-1][kn], tip_v))

    # 3. Lower Pedestal Sculpted Dark-Teal Teardrop Inlay (silky rounded tips tucked cleanly inside flute!)
    tl_low = []
    for i in range(1, 15):
        p, norm_n, side_y, rn, ry = frames[i]
        u = (i - 1) / 13.0
        env = math.sin(math.pi * u) ** 0.72
        wy = max(0.008, ry * 0.42 * env)
        depth_out = rn * (0.76 + 0.19 * env)
        tl_low.append([
            bm_teal.verts.new(p - norm_n * (rn * 0.74) + side_y * (-wy)),
            bm_teal.verts.new(p - norm_n * depth_out + side_y * (-wy * 0.80)),
            bm_teal.verts.new(p - norm_n * depth_out + side_y * ( wy * 0.80)),
            bm_teal.verts.new(p - norm_n * (rn * 0.74) + side_y * ( wy)),
        ])
    for r0, r1 in zip(tl_low, tl_low[1:]):
        for k in range(4):
            kn = (k + 1) % 4
            bm_teal.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bm_teal.faces.new(tl_low[0])
    bm_teal.faces.new(list(reversed(tl_low[-1])))

    # 4. Concave Inner Neck Dark-Teal Channel & Glowing Warm-Amber Vertical Accent Slit (`role=6`)
    tl_neck = []
    led_neck = []
    for i in range(12, 29):
        p, norm_n, side_y, rn, ry = frames[i]
        u = (i - 12) / 16.0
        wy = ry * 0.48 * math.sin(math.pi * max(0.06, min(0.94, u))) ** 0.5
        tl_neck.append([
            bm_teal.verts.new(p + norm_n * (rn * 0.72) + side_y * (-wy)),
            bm_teal.verts.new(p + norm_n * (rn * 0.90) + side_y * (-wy * 0.84)),
            bm_teal.verts.new(p + norm_n * (rn * 0.90) + side_y * ( wy * 0.84)),
            bm_teal.verts.new(p + norm_n * (rn * 0.72) + side_y * ( wy)),
        ])
        if 14 <= i <= 26:
            led_neck.append(p + norm_n * (rn * 0.88))
    for r0, r1 in zip(tl_neck, tl_neck[1:]):
        for k in range(4):
            kn = (k + 1) % 4
            bm_teal.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_teal.faces.new(list(reversed(tl_neck[0])))
    bm_teal.faces.new(tl_neck[-1])
    add_tube_along_path(bm_led, led_neck, 0.030, segs=8)

    # 5. Recessed Underside Dark-Teal Luminaire Rim & Large Glowing Warm-Amber Oval Diffuser Lens (`role=6`)!
    # Conforms seamlessly to the exact underside of loft stations i = 26..42!
    tl_rim_L, tl_rim_R = [], []
    diff_rows = []
    for i in range(26, 42):
        p, norm_n, side_y, rn, ry = frames[i]
        u = (i - 26) / 15.0
        env = math.sin(math.pi * max(0.05, min(0.95, u))) ** 0.52
        # Underside recessed dark-teal trim rim framing the glowing diffuser
        w_out = ry * 0.90 * env
        w_in = ry * 0.72 * env
        # Depth of diffuser slightly proud of recessed pocket (norm_n points downward!)
        dn_rim = rn * 0.84
        dn_led = rn * 0.74
        tl_rim_L.append((
            bm_teal.verts.new(p + norm_n * (dn_rim - 0.025) + side_y * (-w_out)),
            bm_teal.verts.new(p + norm_n * (dn_rim + 0.022) + side_y * (-w_out * 0.94)),
            bm_teal.verts.new(p + norm_n * (dn_rim + 0.022) + side_y * (-w_in)),
            bm_teal.verts.new(p + norm_n * (dn_rim - 0.025) + side_y * (-w_in)),
        ))
        tl_rim_R.append((
            bm_teal.verts.new(p + norm_n * (dn_rim - 0.025) + side_y * ( w_in)),
            bm_teal.verts.new(p + norm_n * (dn_rim + 0.022) + side_y * ( w_in)),
            bm_teal.verts.new(p + norm_n * (dn_rim + 0.022) + side_y * ( w_out * 0.94)),
            bm_teal.verts.new(p + norm_n * (dn_rim - 0.025) + side_y * ( w_out)),
        ))
        # Curved glowing warm-amber diffuser surface across Y (-w_in .. +w_in)
        row = []
        for vy_f in (-1.0, -0.5, 0.0, 0.5, 1.0):
            bulge = 0.022 * (1.0 - vy_f * vy_f)
            row.append(bm_led.verts.new(p + norm_n * (dn_led + bulge) + side_y * (vy_f * w_in)))
        diff_rows.append(row)

    for rim_list in (tl_rim_L, tl_rim_R):
        for r0, r1 in zip(rim_list, rim_list[1:]):
            for k in range(4):
                kn = (k + 1) % 4
                bm_teal.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    for r0, r1 in zip(diff_rows, diff_rows[1:]):
        for k in range(4):
            bm_led.faces.new((r0[k], r1[k], r1[k + 1], r0[k + 1]))

    # 6. Flush Conforming Top Photovoltaic Solar Cell Laminate (`role=3`) + Brushed Steel Perimeter Bezel!
    # Conforms mathematically +11 mm proud along the exact sunlit upper spine (-norm_n) of stations i = 26..40!
    pv_rows = []
    bezel_pts_L, bezel_pts_R = [], []
    for i in range(26, 41):
        p, norm_n, side_y, rn, ry = frames[i]
        u = (i - 26) / 14.0
        env = math.sin(math.pi * max(0.06, min(0.94, u))) ** 0.52
        w_pv = ry * 0.72 * env
        row = []
        for vy_f in (-1.0, -0.5, 0.0, 0.5, 1.0):
            # Follow elliptical upper airfoil cross-section exact height: rn * sqrt(1 - (y/ry)^2)
            y_val = vy_f * w_pv
            h_surf = rn * math.sqrt(max(0.08, 1.0 - (y_val / max(0.05, ry)) ** 2))
            row.append(bm_pv.verts.new(p - norm_n * (h_surf + 0.012) + side_y * y_val))
        pv_rows.append(row)
        y_edge = w_pv
        h_e = rn * math.sqrt(max(0.08, 1.0 - (y_edge / max(0.05, ry)) ** 2))
        bezel_pts_L.append(p - norm_n * (h_e + 0.014) + side_y * (-y_edge))
        bezel_pts_R.append(p - norm_n * (h_e + 0.014) + side_y * ( y_edge))
    for r0, r1 in zip(pv_rows, pv_rows[1:]):
        for k in range(4):
            bm_pv.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
    # Continuous slender brushed-steel oval bezel loop around the PV laminate!
    bezel_loop = bezel_pts_L + list(reversed(bezel_pts_R))
    add_tube_along_path(bm_steel, bezel_loop, 0.015, segs=6, closed=True)

    # Subtle vertical architectural panel seam line along lower pedestal sides
    for side_s in (-1.0, 1.0):
        s_pts = [frames[i][0] + frames[i][2] * (side_s * frames[i][4] * 0.995) for i in range(0, 14)]
        add_tube_along_path(bm_seam, s_pts, 0.007, segs=4)

    # Normalize peak Z cleanly to exact 4.200 m (preserving 0.0% Z drift!)
    max_z_all = max(v.co.z for bm_x in (bm_cer, bm_pv, bm_steel) for v in bm_x.verts)
    if abs(max_z_all - 4.200) > 0.003:
        s_z = 4.200 / max_z_all
        for bm_x in (bm_cer, bm_seam, bm_teal, bm_led, bm_pv, bm_steel, bm_bronze):
            for v in bm_x.verts:
                v.co.z *= s_z

    objs.append(finalize_part("lamp_ceramic_sculpture", bm_cer, mats["ceramic"], smooth=True, sharp_deg=48.0, uv_scale=0.55))
    objs.append(finalize_part("lamp_ceramic_seams", bm_seam, mats["ceramic_seam"], smooth=True, sharp_deg=45.0, detail=3))
    objs.append(finalize_part("lamp_teal_flutes", bm_teal, mats["teal"], smooth=True, sharp_deg=44.0, uv_scale=0.80))
    objs.append(finalize_part("lamp_led_diffusers", bm_led, mats["led"], smooth=True, sharp_deg=55.0))
    objs.append(finalize_part("lamp_top_solar_pv", bm_pv, mats["solar"], smooth=True, sharp_deg=45.0, uv_scale=0.55, planar_uv=True))
    objs.append(finalize_part("lamp_pv_steel_bezel", bm_steel, mats["steel"], smooth=True, sharp_deg=38.0, detail=2))
    objs.append(finalize_part("lamp_base_collar", bm_bronze, mats["bronze"], smooth=True, sharp_deg=38.0, detail=2))

    return objs, []


# ===========================================================================
# 5. BIKE_SHELTER  (6.99 x 6.16 x 3.07 m, kind=shelter, 21 inst.)
# ===========================================================================
def build_bike_shelter(mats):
    """Soaring cantilevered solarpunk solar-and-green-roof bicycle shelter with twin
    sculptural ceramic & dark-teal arch legs, warm cedar slatted windbreak wall &
    soffit with concentric glowing amber LED rings (`role=6`), crisp roof PV array
    (`role=3`) framed in brushed steel, sculpted ceramic + brushed-steel U-rack bike
    stands, wooden e-bike charging/repair post (`role=20`/`21`), green-roof Exolune
    3D flora, and instanced solarpunk bicycles (`props.json`)."""
    objs = []

    YAW_LEGACY = 35.0  # Exact match to legacy bike_shelter leg span angle (+34.8 deg) & 6.99 x 6.16 m bounds!

    bm_cer = bmesh.new()
    bm_teal = bmesh.new()
    bm_cedar = bmesh.new()
    bm_oak = bmesh.new()
    bm_pv = bmesh.new()
    bm_steel = bmesh.new()
    bm_bronze = bmesh.new()
    bm_led = bmesh.new()
    bm_soil = bmesh.new()
    bm_moss = bmesh.new()
    bm_screen = bmesh.new()
    bm_service = bmesh.new()

    def canopy_z(u, v):
        # Sweeping organic tilted wing canopy rising gracefully from left (-u, 2.24 m) to right (+u, 2.94 m)
        t_u = max(-1.0, min(1.0, u / 3.90))
        t_v = max(-1.0, min(1.0, v / 2.25))
        slope = 2.58 + 0.34 * t_u
        arch = 0.14 * (1.0 - 0.85 * t_u * t_u) + 0.08 * (1.0 - t_v * t_v)
        return slope + arch

    # 1. Twin Sculptural Sweeping Hourglass-Arch Ceramic End Piers (u = -2.85 and +2.85, grounded at Z=0.000!)
    for side_u in (-1.0, 1.0):
        u_foot = side_u * 2.86
        z_top = canopy_z(u_foot, 0.0) - 0.14
        spine = [
            bezier3(
                (u_foot,                 -0.12, 0.000),
                (u_foot - side_u * 0.35, -0.05, 0.85),
                (u_foot - side_u * 0.20,  0.00, 1.65),
                (u_foot + side_u * 0.02, -0.04, z_top - 0.04),
                i / 14.0,
            )
            for i in range(15)
        ]
        leg_rings = []
        tl_rings = []
        for i, p in enumerate(spine):
            t = i / 14.0
            tang = (spine[min(14, i + 1)] - spine[max(0, i - 1)]).normalized()
            lat_v = Vector((0, 1, 0))
            in_n = tang.cross(lat_v).normalized()
            if in_n.x * side_u > 0:
                in_n = -in_n
            # Sculpted flared foot -> slender cinched waist -> smooth tapered capital tucked cleanly inside soffit!
            waist = 1.0 - 0.42 * math.sin(math.pi * t) ** 0.85 + 0.48 * (t ** 2.4) * (1.0 - 0.16 * (t ** 5))
            hv = 0.86 * waist
            ht = 0.28 * (1.0 - 0.28 * math.sin(math.pi * t) + 0.30 * (t ** 2.6))
            sec = [
                (-hv * 0.72, -ht), ( hv * 0.72, -ht), ( hv, -ht * 0.38), ( hv, ht * 0.38),
                ( hv * 0.72,  ht), (-hv * 0.72,  ht), (-hv,  ht * 0.38), (-hv, -ht * 0.38),
            ]
            ring = []
            for sv, sn in sec:
                q = p + lat_v * sv + in_n * sn
                if i == 0:
                    q.z = 0.000
                elif q.z < 0.0:
                    q.z = 0.0
                ring.append(bm_cer.verts.new(q))
            leg_rings.append(ring)

            # Deep recessed dark-teal inner leg cove hugging inner arch curve
            if 1 <= i <= 13:
                hv_t = hv * 0.74
                tl_rings.append([
                    bm_teal.verts.new(p + lat_v * (-hv_t) + in_n * (ht * 0.82)),
                    bm_teal.verts.new(p + lat_v * ( hv_t) + in_n * (ht * 0.82)),
                    bm_teal.verts.new(p + lat_v * ( hv_t * 0.90) + in_n * (ht * 1.08)),
                    bm_teal.verts.new(p + lat_v * (-hv_t * 0.90) + in_n * (ht * 1.08)),
                ])

        for r0, r1 in zip(leg_rings, leg_rings[1:]):
            for k in range(8):
                kn = (k + 1) % 8
                bm_cer.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_cer.faces.new(list(reversed(leg_rings[0])))
        bm_cer.faces.new(leg_rings[-1])
        for r0, r1 in zip(tl_rings, tl_rings[1:]):
            for k in range(4):
                kn = (k + 1) % 4
                bm_teal.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_teal.faces.new(list(reversed(tl_rings[0])))
        bm_teal.faces.new(tl_rings[-1])

        # Subtle glowing warm-amber shoulder accent pocket under each leg's upper flare (iconic in bike_shelter-clean.png!)
        sh_p = spine[11]
        add_box(bm_led, (sh_p.x - side_u * 0.16, -0.58, sh_p.z - 0.04), (0.34, 0.14, 0.06), bevel=0.025, bevel_segs=2)

    # 2. Soaring Sweeping Cantilevered Ceramic Airfoil Canopy (Organic Elliptical Wing: rx=3.86, ry=2.26!)
    # When rotated +35 deg, bounding box is ~6.94 x 6.08 m -> <1.5% drift from legacy 6.99 x 6.16 m!
    rx_c, ry_c = 3.92, 2.38
    n_ca = 36

    def wing_pt(rf, ang, surf="top", dz=0.0):
        ca, sa = math.cos(ang), math.sin(ang)
        # Subtle organic teardrop sweep widening slightly toward the high +u end!
        y_sweep = 1.0 + 0.10 * ca * (rf ** 1.1)
        u = rx_c * rf * ca
        v = ry_c * rf * sa * y_sweep
        zc = canopy_z(u, v)
        if surf == "top":
            lip = 0.038 * (max(0.0, rf - 0.84) / 0.16) ** 1.3 if rf > 0.84 else 0.0
            return Vector((u, v, zc + lip + dz))
        elif surf == "rim":
            return Vector((u, v, zc - 0.036 + dz))
        else:
            thick = 0.19 * (1.0 - 0.62 * rf * rf)
            return Vector((u, v, zc - thick + dz))

    c_rings = []
    for rf in (0.35, 0.68, 0.86, 0.96):
        c_rings.append([bm_cer.verts.new(wing_pt(rf, math.tau * k / n_ca, "top")) for k in range(n_ca)])
    c_rings.append([bm_cer.verts.new(wing_pt(1.00, math.tau * k / n_ca, "top", -0.02)) for k in range(n_ca)])
    c_rings.append([bm_cer.verts.new(wing_pt(1.00, math.tau * k / n_ca, "rim", -0.04)) for k in range(n_ca)])
    for rf in (0.94, 0.72, 0.36):
        c_rings.append([bm_cer.verts.new(wing_pt(rf, math.tau * k / n_ca, "bot")) for k in range(n_ca)])
    t_hub = bm_cer.verts.new(wing_pt(0.0, 0.0, "top"))
    b_hub = bm_cer.verts.new(wing_pt(0.0, 0.0, "bot"))
    for k in range(n_ca):
        kn = (k + 1) % n_ca
        bm_cer.faces.new((t_hub, c_rings[0][k], c_rings[0][kn]))
        bm_cer.faces.new((b_hub, c_rings[-1][kn], c_rings[-1][k]))
    for r0, r1 in zip(c_rings, c_rings[1:]):
        for k in range(n_ca):
            kn = (k + 1) % n_ca
            bm_cer.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    # 3. Warm Cedar Soffit Ceiling + Iconic Concentric Oval Glowing Warm-Amber LED Rings (`role=6`)
    sof_rings = []
    for rf in (0.36, 0.70, 0.88):
        sof_rings.append([bm_cedar.verts.new(wing_pt(rf, math.tau * k / n_ca, "bot", -0.012)) for k in range(n_ca)])
    s_hub = bm_cedar.verts.new(wing_pt(0.0, 0.0, "bot", -0.012))
    for k in range(n_ca):
        kn = (k + 1) % n_ca
        bm_cedar.faces.new((s_hub, sof_rings[0][kn], sof_rings[0][k]))
    for r0, r1 in zip(sof_rings, sof_rings[1:]):
        for k in range(n_ca):
            kn = (k + 1) % n_ca
            bm_cedar.faces.new((r0[kn], r1[kn], r1[k], r0[k]))

    # Two concentric glowing oval amber LED light loops recessed cleanly into the warm cedar soffit!
    for rf_led, u_shift in ((0.46, 0.10), (0.72, 0.15)):
        pts_l = []
        for k in range(30):
            a = math.tau * k / 30
            p = wing_pt(rf_led, a, "bot", -0.024)
            p.x = p.x * 0.88 + u_shift
            pts_l.append(p)
        add_tube_along_path(bm_led, pts_l, 0.028, segs=6, closed=True)
    # Hidden linear wall-wash LED strip running along top of cedar windbreak wall!
    wash_pts = [(float(ux), 1.10, canopy_z(float(ux), 1.10) - 0.22) for ux in np.linspace(-2.35, 2.35, 10)]
    add_tube_along_path(bm_led, wash_pts, 0.022, segs=6)

    # 4. Crisp Conforming Top PV Solar Array (`role=3`) + Brushed Steel Module Frames & Green-Roof Rim!
    nu_pv, nv_pv = 9, 5
    pv_u0, pv_u1 = -2.45, 2.65
    pv_v0, pv_v1 = -1.12, 1.02
    pv_grid = []
    for iu in range(nu_pv):
        uu = pv_u0 + (pv_u1 - pv_u0) * iu / (nu_pv - 1)
        row = []
        for iv in range(nv_pv):
            vv = pv_v0 + (pv_v1 - pv_v0) * iv / (nv_pv - 1)
            row.append(bm_pv.verts.new((uu, vv, canopy_z(uu, vv) + 0.022)))
        pv_grid.append(row)
    for iu in range(nu_pv - 1):
        for iv in range(nv_pv - 1):
            bm_pv.faces.new((pv_grid[iu][iv], pv_grid[iu + 1][iv], pv_grid[iu + 1][iv + 1], pv_grid[iu][iv + 1]))

    # Brushed stainless-steel PV perimeter frame & cross-mullions (4x2 crisp module array)
    for vv_bar in (pv_v0, 0.5 * (pv_v0 + pv_v1), pv_v1):
        bar_pts = [(float(ux), vv_bar, canopy_z(float(ux), vv_bar) + 0.032) for ux in np.linspace(pv_u0, pv_u1, 9)]
        add_tube_along_path(bm_steel, bar_pts, 0.024, segs=6)
    for uu_bar in np.linspace(pv_u0, pv_u1, 5):
        bar_pts = [(float(uu_bar), float(vy), canopy_z(float(uu_bar), float(vy)) + 0.032)
                   for vy in np.linspace(pv_v0, pv_v1, 5)]
        add_tube_along_path(bm_steel, bar_pts, 0.024, segs=6)

    # Continuous lush green-roof sedum/moss border wrapping seamlessly around the PV solar array!
    soil_in = [bm_soil.verts.new(wing_pt(0.71, math.tau * k / n_ca, "top", 0.008)) for k in range(n_ca)]
    soil_out = [bm_soil.verts.new(wing_pt(0.92, math.tau * k / n_ca, "top", 0.004)) for k in range(n_ca)]
    for k in range(n_ca):
        kn = (k + 1) % n_ca
        bm_soil.faces.new((soil_in[k], soil_out[k], soil_out[kn], soil_in[kn]))
    rng = random.Random(505)
    m_in = [bm_moss.verts.new(wing_pt(0.73, math.tau * k / n_ca, "top", 0.018)) for k in range(n_ca)]
    m_mid = [bm_moss.verts.new(wing_pt(0.83, math.tau * k / n_ca, "top",
                                       0.095 + 0.028 * math.sin(k * 1.9))) for k in range(n_ca)]
    m_out = [bm_moss.verts.new(wing_pt(0.91, math.tau * k / n_ca, "top", 0.016)) for k in range(n_ca)]
    for k in range(n_ca):
        kn = (k + 1) % n_ca
        bm_moss.faces.new((m_in[k], m_mid[k], m_mid[kn], m_in[kn]))
        bm_moss.faces.new((m_mid[k], m_out[k], m_out[kn], m_mid[kn]))
        bm_moss.faces.new((m_out[k], m_in[k], m_in[kn], m_out[kn]))

    # 5. Full-Height Warm Slatted Cedar Windbreak Back Wall (`v = +1.18 m`, 360-deg architectural finish!)
    n_wall_slats = 26
    for i in range(n_wall_slats):
        sx = -2.38 + i * (4.76 / (n_wall_slats - 1))
        z_hi = canopy_z(sx, 1.18) - 0.16
        z_lo = 0.06
        add_box(bm_cedar, (sx, 1.18, 0.5 * (z_hi + z_lo)), (0.125, 0.068, z_hi - z_lo), bevel=0.009, bevel_segs=1)
    # Dark-bronze horizontal back tie rails & base footing plinth channel (Z=0.000..0.065)
    add_box(bm_bronze, (0.0, 1.18, 0.032), (4.86, 0.12, 0.064), bevel=0.008, bevel_segs=1)
    for rz in (0.72, 1.54):
        add_box(bm_bronze, (0.0, 1.225, rz), (4.80, 0.038, 0.052), bevel=0.006, bevel_segs=1)

    # 6. Four Sculpted Ceramic/Teal Docking Arches + Brushed Stainless-Steel U-Rack Bike Stands!
    rack_us = [-1.62, -0.52, 0.58, 1.68]
    for ru in rack_us:
        # Sweeping sculpted ceramic/teal wheel-bay arch grounded cleanly at Z=0.000 (matching bike_shelter-clean.png!)
        arch_pts = []
        for k in range(11):
            a = math.radians(180.0 * k / 10.0)
            vy = -0.34 + 0.42 * math.cos(a)
            vz = 0.78 * math.sin(a)
            arch_pts.append((ru, vy, max(0.0, vz)))
        # Sculpted tapered arch loop
        a_rads = [0.095, 0.078, 0.068, 0.062, 0.060, 0.060, 0.060, 0.062, 0.068, 0.078, 0.095]
        add_tube_along_path(bm_cer, arch_pts, a_rads, segs=8)
        # Recessed dark-teal inner accent foot fins on the front & back legs of each arch
        add_box(bm_teal, (ru, -0.72, 0.24), (0.095, 0.12, 0.48), bevel=0.016, bevel_segs=1)
        add_box(bm_teal, (ru,  0.04, 0.24), (0.095, 0.12, 0.48), bevel=0.016, bevel_segs=1)
        # Crisp brushed stainless-steel tubular U-rack locking bar paired cleanly beside each arch!
        u_pts = [
            (ru - 0.15, -0.56, 0.000),
            (ru - 0.15, -0.56, 0.62),
            (ru - 0.15, -0.46, 0.74),
            (ru - 0.15, -0.10, 0.74),
            (ru - 0.15,  0.00, 0.62),
            (ru - 0.15,  0.00, 0.000),
        ]
        add_tube_along_path(bm_steel, u_pts, 0.022, segs=8)
        # Ground flange plates for steel U-rack
        add_cylinder(bm_bronze, (ru - 0.15, -0.56, 0.000), (ru - 0.15, -0.56, 0.018), 0.052, 0.048, segs=8)
        add_cylinder(bm_bronze, (ru - 0.15,  0.00, 0.000), (ru - 0.15,  0.00, 0.018), 0.052, 0.048, segs=8)

    # 7. Wooden & Brushed-Steel E-Bike Charging & Repair Totem Post (u = -2.28, v = -0.35, role=20 & role=21!)
    px_t, py_t = -2.26, -0.44
    # Ground base plinth (Z=0.000..0.07)
    add_box(bm_bronze, (px_t, py_t, 0.035), (0.30, 0.24, 0.07), bevel=0.012, bevel_segs=1)
    # Warm oak vertical totem body (Z=0.06..1.38 m)
    add_box(bm_oak, (px_t, py_t, 0.72), (0.24, 0.18, 1.32), bevel=0.024, bevel_segs=2)
    # Dark-bronze top cap collar & warm-amber status rim
    add_box(bm_bronze, (px_t, py_t, 1.385), (0.25, 0.19, 0.035), bevel=0.010, bevel_segs=1)
    add_box(bm_led,    (px_t, py_t - 0.088, 1.33), (0.15, 0.016, 0.022), bevel=0.005, bevel_segs=1)
    # Crisp Glowing E-Bike Charging UI Screen (`control_screen` role=20, dedicated object with [0,1] UV!)
    add_box(bm_bronze, (px_t, py_t - 0.090, 1.12), (0.17, 0.018, 0.24), bevel=0.006, bevel_segs=1)
    add_box(bm_screen, (px_t, py_t - 0.097, 1.12), (0.14, 0.008, 0.20))
    # Brushed-Metal Repair Tools & Air-Pump Service Access Plate (`service_panel` role=21)
    add_box(bm_service, (px_t, py_t - 0.092, 0.56), (0.17, 0.014, 0.42), bevel=0.005, bevel_segs=1)
    # Stainless bike-pump nozzle hook on side of post
    add_cylinder(bm_steel, (px_t + 0.12, py_t, 0.96), (px_t + 0.18, py_t, 0.96), 0.012, 0.012, segs=6)

    for bm_g in (bm_cer, bm_teal, bm_cedar, bm_oak, bm_steel, bm_bronze):
        for v in bm_g.verts:
            if v.co.z < 0.0:
                v.co.z = 0.0

    objs.append(finalize_part("shelter_ceramic_canopy", bm_cer, mats["ceramic"], smooth=True, sharp_deg=44.0, uv_scale=0.38))
    objs.append(finalize_part("shelter_teal_coves", bm_teal, mats["teal"], smooth=True, sharp_deg=44.0, uv_scale=0.55))
    objs.append(finalize_part("shelter_cedar_wall_soffit", bm_cedar, mats["cedar"], smooth=True, sharp_deg=36.0, uv_scale=0.65))
    objs.append(finalize_part("shelter_oak_charge_post", bm_oak, mats["oak"], smooth=True, sharp_deg=36.0, uv_scale=0.90))
    objs.append(finalize_part("shelter_roof_solar_pv", bm_pv, mats["solar"], smooth=True, sharp_deg=45.0, uv_scale=0.35, planar_uv=True))
    objs.append(finalize_part("shelter_steel_racks_mullions", bm_steel, mats["steel"], smooth=True, sharp_deg=40.0, uv_scale=0.90))
    objs.append(finalize_part("shelter_bronze_hardware", bm_bronze, mats["bronze"], smooth=True, sharp_deg=36.0, detail=2))
    objs.append(finalize_part("shelter_led_rings", bm_led, mats["led"], smooth=True, sharp_deg=55.0))
    objs.append(finalize_part("shelter_roof_soil", bm_soil, mats["soil"], smooth=True, sharp_deg=50.0, uv_scale=0.90))
    objs.append(finalize_part("shelter_roof_moss", bm_moss, mats["moss"], smooth=True, sharp_deg=55.0, uv_scale=1.2))
    objs.append(finalize_part("shelter_charge_screen", bm_screen, mats["screen_ui"], smooth=False, unit_face_uv=True))
    objs.append(finalize_part("shelter_repair_service", bm_service, mats["service_plate"], smooth=True, sharp_deg=35.0, unit_face_uv=True))

    # Apply exact legacy +35.0 deg Z-rotation to all shelter geometry!
    rotate_objects_z(objs, YAW_LEGACY)

    # 8. Props (`props.json`): 3 Parked Solarpunk Bicycles + 14 Green-Roof Exolune 3D Grass/Flower Clusters!
    placements = []
    # Park 3 `custom_solarpunk_bicycle` instances cleanly alongside bays 0, 1, 3 (bay 2 open to showcase steel U-rack!)
    # In local space: bike sits at u = ru - 0.34, v = -0.10, facing front-outward (-v, yaw = -90 deg -> world -90+35 = -55 deg)
    for ru in (rack_us[0], rack_us[1], rack_us[3]):
        bu, bv = ru - 0.35, -0.12
        wx, wy = rotate_xy(bu, bv, YAW_LEGACY)
        placements.append(flora_item("custom_solarpunk_bicycle", wx, wy, 0.000, 1.0,
                                     -90.0 + YAW_LEGACY, sky_vis=0.72, warm_lamp=0.0, ao=0.84))

    # 16 Lush Green-Roof Sedum / Feather-Grass / Wildflower clusters ringing the canopy solar panels!
    roof_prop_angles = [
        ("garden_grass_meadow_upright", 0.85,  12.0, 0.56),
        ("garden_grass_wood_arching",   0.85,  36.0, 0.58),
        ("garden_flower_wood_anemone",  0.84,  62.0, 0.46),
        ("garden_grass_meadow_upright", 0.84,  88.0, 0.60),
        ("garden_grass_wood_arching",   0.85, 114.0, 0.56),
        ("garden_sorrel_wood_round",    0.84, 140.0, 0.48),
        ("garden_grass_meadow_upright", 0.85, 166.0, 0.54),
        ("garden_grass_wood_arching",   0.84, 192.0, 0.58),
        ("garden_flower_wood_anemone",  0.84, 218.0, 0.46),
        ("garden_grass_meadow_upright", 0.84, 244.0, 0.58),
        ("garden_sorrel_wood_round",    0.84, 270.0, 0.48),
        ("garden_grass_wood_arching",   0.85, 296.0, 0.56),
        ("garden_grass_meadow_upright", 0.86, 322.0, 0.58),
        ("garden_flower_wood_anemone",  0.84, 346.0, 0.46),
        ("garden_grass_wood_arching",   0.83,  76.0, 0.52),
        ("garden_grass_meadow_upright", 0.83, 258.0, 0.52),
    ]
    for pid, rf_p, ang_d, sc in roof_prop_angles:
        lp = wing_pt(rf_p, math.radians(ang_d), "top", 0.025)
        wx, wy = rotate_xy(lp.x, lp.y, YAW_LEGACY)
        placements.append(flora_item(pid, wx, wy, lp.z, sc, rng.uniform(-180, 180),
                                     sky_vis=0.94, warm_lamp=0.0, ao=0.88))

    return objs, placements


# ===========================================================================
# 6. SORTING_STATION  (3.19 x 1.01 x 1.89 m, kind=sorting, 20 inst.)
# ===========================================================================
def build_sorting_station(mats):
    """Curved solarpunk multi-stream recycling & organics sorting kiosk with rounded
    ivory C-frame canopy chassis, dark-teal inner wrap, glowing amber under-canopy &
    side LED strips (`role=6`), 4 color-coded intake bins (Yellow, Blue, Green, Grey)
    with recessed apertures & bolted service doors, warm oak roll-top organics bin,
    pictogram status display (`control_panel` role=22), and blooming green roof."""
    objs = []

    bm_cer = bmesh.new()
    bm_seam = bmesh.new()
    bm_teal = bmesh.new()
    bm_oak = bmesh.new()
    bm_cedar = bmesh.new()
    bm_steel = bmesh.new()
    bm_bronze = bmesh.new()
    bm_led = bmesh.new()
    bm_cav = bmesh.new()
    bm_ctrl = bmesh.new()
    bm_soil = bmesh.new()
    bm_moss = bmesh.new()
    bm_leaf = bmesh.new()
    bm_fl_gold = bmesh.new()
    bm_fl_purp = bmesh.new()
    bm_bins = {
        "yellow": bmesh.new(),
        "blue": bmesh.new(),
        "green": bmesh.new(),
        "grey": bmesh.new(),
    }

    # 1. Four Sturdy Ground Plinth Feet resting flush at Z = 0.000..0.095 m
    for fx in (-1.42, -0.46, 0.50, 1.42):
        add_box(bm_ceramic_or_seam := bm_seam, (fx, -0.28, 0.046), (0.20, 0.22, 0.092), bevel=0.014, bevel_segs=1)
        add_box(bm_ceramic_or_seam,            (fx,  0.34, 0.046), (0.20, 0.22, 0.092), bevel=0.014, bevel_segs=1)

    # 2. Monolithic Curved-Corner Ivory C-Frame Canopy & Back-Wall Chassis (X=[-1.59, +1.59], Y=[-0.49, +0.50], Z=[0.08, 1.66])
    # Swept continuous C-arch from bottom-left base -> up left cheek -> across top overhanging roof canopy!
    # Plus solid rear enclosure wall & lower chassis plinth deck.
    add_box(bm_cer, (0.00, 0.05, 0.12), (3.16, 0.88, 0.09), bevel=0.020, bevel_segs=2)  # lower deck plinth
    # Solid architectural back enclosure wall (Y = +0.34..+0.50, Z = 0.12..1.58)
    add_box(bm_cer, (0.00, 0.42, 0.85), (3.16, 0.16, 1.46), bevel=0.025, bevel_segs=2)

    # Sculpted Left Side Cheek Wall + Rounded Top-Left Shoulder + Overhanging Roof Canopy (Swept in XZ!)
    c_path = [
        (-1.49, 0.12),
        (-1.51, 0.46),
        (-1.51, 1.18),
        (-1.46, 1.42),
        (-1.32, 1.56),
        (-1.08, 1.61),
        ( 0.00, 1.61),
        ( 1.24, 1.61),
        ( 1.48, 1.59),
        ( 1.58, 1.53),
    ]
    c_rings = []
    for i, (cx, cz) in enumerate(c_path):
        p = Vector((cx, 0.0, cz))
        p0 = Vector((c_path[max(0, i - 1)][0], 0.0, c_path[max(0, i - 1)][1]))
        p1 = Vector((c_path[min(len(c_path) - 1, i + 1)][0], 0.0, c_path[min(len(c_path) - 1, i + 1)][1]))
        tang = (p1 - p0).normalized()
        lat_y = Vector((0, 1, 0))
        norm = lat_y.cross(tang).normalized()  # inward toward bay center
        ht = 0.085 if i < 9 else 0.055
        # Roof depth spans Y = [-0.49, +0.50]; left lower cheek spans [-0.40, +0.50]
        yf = -0.49 if cz > 1.35 else -0.40
        yb = 0.50
        sec = [
            (yf + 0.04, -ht), (yb - 0.04, -ht), (yb, -ht * 0.4), (yb, ht * 0.4),
            (yb - 0.04,  ht), (yf + 0.04,  ht), (yf,  ht * 0.4), (yf, -ht * 0.4),
        ]
        c_rings.append([bm_cer.verts.new(p + lat_y * sy + norm * sn) for sy, sn in sec])
    for r0, r1 in zip(c_rings, c_rings[1:]):
        for k in range(8):
            kn = (k + 1) % 8
            bm_cer.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_cer.faces.new(list(reversed(c_rings[0])))
    bm_cer.faces.new(c_rings[-1])

    # Crisp modular top canopy panel seam joints & left-side recessed ventilation louver grille!
    for sx in (-0.98, -0.34, 0.30, 0.94):
        add_box(bm_seam, (sx, -0.492, 1.61), (0.014, 0.010, 0.14))
        add_box(bm_seam, (sx,  0.502, 0.86), (0.014, 0.010, 1.44))  # clean rear modular joints too!
    # Left cheek louvered ventilation grille (matching sorting_station-clean.png!)
    add_box(bm_bronze, (-1.592, -0.06, 0.38), (0.016, 0.32, 0.34), bevel=0.004, bevel_segs=1)
    for lz in np.linspace(0.25, 0.51, 8):
        add_box(bm_steel, (-1.598, -0.06, float(lz)), (0.014, 0.27, 0.016))

    # 3. Recessed Anodized Dark-Teal Inner Wrap Lining + Glowing Amber LED Strips (`role=6`)
    add_box(bm_teal, ( 0.02, 0.325, 0.90), (2.88, 0.04, 1.24), bevel=0.010, bevel_segs=1)  # inner back panel
    add_box(bm_teal, (-1.40, 0.02,  0.90), (0.06, 0.72, 1.22), bevel=0.016, bevel_segs=1)  # left inner cheek liner
    add_box(bm_teal, ( 0.02, -0.04, 1.51), (2.86, 0.78, 0.05), bevel=0.010, bevel_segs=1)  # under-canopy ceiling
    # Left cheek vertical warm-amber LED accent bar + twin overhead warm-amber illumination bars!
    add_box(bm_bronze, (-1.385, -0.34, 0.92), (0.042, 0.072, 0.56), bevel=0.010, bevel_segs=1)
    add_box(bm_led,    (-1.380, -0.345, 0.92), (0.036, 0.048, 0.50), bevel=0.014, bevel_segs=2)
    for lx in (-0.64, 0.68):
        add_box(bm_bronze, (lx, -0.24, 1.488), (0.92, 0.088, 0.030), bevel=0.008, bevel_segs=1)
        add_box(bm_led,    (lx, -0.24, 1.476), (0.86, 0.056, 0.026), bevel=0.010, bevel_segs=2)

    # 4. Subtle Interactive Pictogram / Recycling Guide Display (`control_panel` role=22) on Back Fascia!
    add_box(bm_steel, (0.00, 0.302, 1.32), (0.64, 0.022, 0.19), bevel=0.006, bevel_segs=1)
    add_box(bm_ctrl,  (0.00, 0.292, 1.32), (0.58, 0.010, 0.15))

    # 5. Four Color-Coded Modular Recycling Bins (Left -> Right: Yellow, Blue, Green, Grey)
    bin_specs = [
        ("yellow", -1.11),
        ("blue",   -0.63),
        ("green",  -0.15),
        ("grey",    0.33),
    ]
    bin_w = 0.445
    for col_key, bx in bin_specs:
        # Rounded brushed-ivory bin body pedestal (Z = 0.14..0.88, Y = -0.40..+0.26)
        add_box(bm_cer, (bx, -0.07, 0.51), (bin_w, 0.64, 0.74), bevel=0.026, bevel_segs=2)
        # Sloped upper ceramic housing backing the bold forward-tilted color-coded intake hood!
        add_box(bm_cer, (bx, 0.06, 0.94), (bin_w - 0.01, 0.38, 0.24), bevel=0.022, bevel_segs=1)

        # Bold Forward-Tilted (+34 deg around +X slopes front -Y DOWN toward user!) Color-Coded Intake Hood!
        rot_hood = Matrix.Rotation(math.radians(+34.0), 4, "X")
        hc = Vector((bx, -0.15, 0.99))
        bm_c = bm_bins[col_key]
        w_h, d_h, t_h = bin_w - 0.025, 0.50, 0.082
        rim_w = 0.072
        for off_local, sz_local in (
            (Vector((0.0, -(d_h - rim_w) * 0.5, 0.0)), (w_h, rim_w, t_h)),
            (Vector((0.0, +(d_h - rim_w) * 0.5, 0.0)), (w_h, rim_w + 0.02, t_h)),
            (Vector((-(w_h - rim_w) * 0.5, 0.0, 0.0)), (rim_w, d_h - rim_w, t_h)),
            (Vector((+(w_h - rim_w) * 0.5, 0.0, 0.0)), (rim_w, d_h - rim_w, t_h)),
        ):
            add_box(bm_c, hc + (rot_hood @ off_local), sz_local, rot=rot_hood, bevel=0.016, bevel_segs=1)
        # Crisp top hinge knuckle on rear of colored hood
        add_box(bm_c, hc + (rot_hood @ Vector((0.0, d_h * 0.44, 0.044))), (0.16, 0.060, 0.034),
                rot=rot_hood, bevel=0.008, bevel_segs=1)
        # Deep dark recessed disposal chute cavity inside colored intake ring!
        add_box(bm_cav, hc + (rot_hood @ Vector((0.0, 0.0, -0.055))), (w_h - rim_w * 2.05, d_h - rim_w * 2.05, 0.12),
                rot=rot_hood)

        # Glowing horizontal warm-amber fill-level status LED bar (`role=6`) on upper front face
        add_box(bm_bronze, (bx, -0.392, 0.74), (0.18, 0.016, 0.046), bevel=0.006, bevel_segs=1)
        add_box(bm_led,    (bx, -0.399, 0.74), (0.15, 0.016, 0.028), bevel=0.008, bevel_segs=1)

        # Recessed dark-teal rounded lower service access door + 4 brushed-steel corner bolts!
        add_box(bm_steel, (bx, -0.388, 0.41), (0.34, 0.016, 0.40), bevel=0.016, bevel_segs=1)
        add_box(bm_teal,  (bx, -0.396, 0.41), (0.31, 0.018, 0.37), bevel=0.016, bevel_segs=1)
        for dx_b in (-0.118, 0.118):
            for dz_b in (-0.150, 0.150):
                add_cylinder(bm_steel, (bx + dx_b, -0.404, 0.41 + dz_b), (bx + dx_b, -0.412, 0.41 + dz_b),
                             0.009, 0.008, segs=6)

    # 6. Wider Curved Warm-Oak Slatted Organics / Compost Bin on Right (+X, X = +0.60..+1.52)
    ox = 1.07
    ow = 0.86
    # Brushed-ivory rounded outer casing with curved side cheek walls cleanly framing the roll-top hood!
    add_box(bm_cer, (ox, -0.06, 0.50), (ow, 0.68, 0.72), bevel=0.032, bevel_segs=2)
    # Sculpted curved ivory side cheek walls wrapping smoothly around the quarter-cylinder oak roll-top!
    for side_cx in (-1.0, 1.0):
        x_in = ox + side_cx * (ow * 0.5 - 0.065)
        x_out = ox + side_cx * (ow * 0.5)
        n_ck = 10
        ck_in, ck_out = [], []
        for k in range(n_ck):
            ang = math.radians(0.0 + 95.0 * k / (n_ck - 1))
            ly = -0.02 - 0.375 * math.cos(ang)
            lz = 0.82 + 0.375 * math.sin(ang)
            ck_in.append(bm_cer.verts.new((x_in, ly, lz)))
            ck_out.append(bm_cer.verts.new((x_out, ly, lz)))
        ck_bi = bm_cer.verts.new((x_in, 0.26, 0.82))
        ck_bo = bm_cer.verts.new((x_out, 0.26, 0.82))
        for k in range(n_ck - 1):
            if side_cx > 0:
                bm_cer.faces.new((ck_in[k], ck_out[k], ck_out[k + 1], ck_in[k + 1]))
                bm_cer.faces.new((ck_bo, ck_out[k + 1], ck_out[k]))
                bm_cer.faces.new((ck_bi, ck_in[k], ck_in[k + 1]))
            else:
                bm_cer.faces.new((ck_out[k], ck_in[k], ck_in[k + 1], ck_out[k + 1]))
                bm_cer.faces.new((ck_bo, ck_out[k], ck_out[k + 1]))
                bm_cer.faces.new((ck_bi, ck_in[k + 1], ck_in[k]))
    # Continuous smooth quarter-cylinder curved warm-oak roll-top drum + tangent horizontal oak plank battens!
    n_rt = 12
    rt_L, rt_R = [], []
    for k in range(n_rt):
        ang = math.radians(-2.0 + 96.0 * k / (n_rt - 1))
        ly = -0.02 - 0.345 * math.cos(ang)
        lz = 0.82 + 0.345 * math.sin(ang)
        rt_L.append(bm_oak.verts.new((ox - (ow - 0.12) * 0.5, ly, lz)))
        rt_R.append(bm_oak.verts.new((ox + (ow - 0.12) * 0.5, ly, lz)))
    pivot_L = bm_oak.verts.new((ox - (ow - 0.12) * 0.5, 0.25, 0.82))
    pivot_R = bm_oak.verts.new((ox + (ow - 0.12) * 0.5, 0.25, 0.82))
    for k in range(n_rt - 1):
        bm_oak.faces.new((rt_L[k], rt_R[k], rt_R[k + 1], rt_L[k + 1]))
        bm_oak.faces.new((pivot_L, rt_L[k + 1], rt_L[k]))
        bm_oak.faces.new((pivot_R, rt_R[k], rt_R[k + 1]))
    # 7 crisp tangent horizontal beveled warm-oak slats wrapping flush along the curved roll-top!
    for k in range(7):
        ang = math.radians(6.0 + 84.0 * k / 6.0)
        ly = -0.02 - 0.354 * math.cos(ang)
        lz = 0.82 + 0.354 * math.sin(ang)
        # Positive +X rotation by +ang aligns local -Y outward along (-cos(ang), +sin(ang))!
        add_box(bm_oak, (ox, ly, lz), (ow - 0.135, 0.024, 0.068),
                rot=Matrix.Rotation(ang, 4, "X"), bevel=0.006, bevel_segs=1)
    # Brushed stainless-steel tubular roll-top pull handle!
    add_cylinder(bm_steel, (ox - 0.18, -0.415, 0.87), (ox + 0.18, -0.415, 0.87), 0.016, 0.016, segs=8)
    for hx in (-0.14, 0.14):
        add_cylinder(bm_steel, (ox + hx, -0.360, 0.87), (ox + hx, -0.415, 0.87), 0.011, 0.011, segs=6)
    # Glowing amber status LED strip on organics bin
    add_box(bm_bronze, (ox, -0.402, 0.74), (0.20, 0.016, 0.044), bevel=0.006, bevel_segs=1)
    add_box(bm_led,    (ox, -0.409, 0.74), (0.17, 0.016, 0.026), bevel=0.008, bevel_segs=1)
    # Recessed lower vertical warm-oak slatted service door (7 crisp vertical slats!)
    add_box(bm_bronze, (ox, -0.394, 0.41), (0.68, 0.020, 0.48), bevel=0.016, bevel_segs=1)
    for k in range(7):
        sx = ox - 0.27 + k * 0.09
        add_box(bm_cedar, (sx, -0.406, 0.41), (0.076, 0.024, 0.44), bevel=0.007, bevel_segs=1)

    # 7. Recessed Top Green-Roof Planter Bed (Continuous Lush Moss Cushion + Wildflower Grasses reaching Z = 1.88 m!)
    add_box(bm_soil, (0.04, 0.02, 1.665), (2.78, 0.72, 0.07), bevel=0.015, bevel_segs=1)
    rng = random.Random(606)
    # Continuous smooth sculpted organic moss turf bed (zero separated blobs!)
    nx_m, ny_m = 16, 5
    m_grid = []
    for ix in range(nx_m):
        u = ix / (nx_m - 1)
        mx = -1.32 + u * 2.72
        row = []
        for iy in range(ny_m):
            v = -1.0 + 2.0 * iy / (ny_m - 1)
            my = 0.02 + v * 0.34
            mound = (1.0 - v * v) * (0.055 + 0.022 * math.sin(mx * 3.8 + my * 4.5))
            row.append(bm_moss.verts.new((mx, my, 1.685 + mound)))
        m_grid.append(row)
    for ix in range(nx_m - 1):
        for iy in range(ny_m - 1):
            bm_moss.faces.new((m_grid[ix][iy], m_grid[ix + 1][iy], m_grid[ix + 1][iy + 1], m_grid[ix][iy + 1]))
    # Delicate slender grass tufts & wildflower clusters directly on the green roof (guarantees rich silhouette >56 m & exact Z~1.88 m!)
    for gx, gy, gh in (
        (-1.12, -0.06, 0.20), (-0.70, 0.10, 0.21), (-0.18, -0.04, 0.22),
        ( 0.28,  0.08, 0.21), ( 0.80, -0.06, 0.20), ( 1.24,  0.04, 0.19),
    ):
        add_grass_tuft(bm_leaf, (gx, gy, 1.69), radius=0.18, height=gh, blades=7, yaw=rng.uniform(0, math.tau), lean=0.40)
    for fx, fy, is_p in (
        (-1.05, 0.04, False), (-0.52, -0.06, True), (-0.36, 0.08, True),
        ( 0.12, 0.02, False), ( 0.64,  0.06, True), ( 1.08, -0.04, False),
    ):
        bm_f = bm_fl_purp if is_p else bm_fl_gold
        add_flower_cluster(bm_f, (fx, fy, 1.71), height=0.16, radius=0.048, segs=5,
                           lean=(rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03)))

    objs.append(finalize_part("sorting_ceramic_chassis", bm_cer, mats["ceramic"], smooth=True, sharp_deg=42.0, uv_scale=0.65))
    objs.append(finalize_part("sorting_feet_seams", bm_seam, mats["ceramic_seam"], smooth=True, sharp_deg=36.0, uv_scale=0.90))
    objs.append(finalize_part("sorting_teal_liners", bm_teal, mats["teal"], smooth=True, sharp_deg=40.0, uv_scale=0.80))
    objs.append(finalize_part("sorting_oak_lid", bm_oak, mats["oak"], smooth=True, sharp_deg=36.0, uv_scale=1.0))
    objs.append(finalize_part("sorting_cedar_door", bm_cedar, mats["cedar"], smooth=True, sharp_deg=36.0, uv_scale=1.0))
    objs.append(finalize_part("sorting_steel_trim", bm_steel, mats["steel"], smooth=True, sharp_deg=38.0, detail=2))
    objs.append(finalize_part("sorting_bronze_hardware", bm_bronze, mats["bronze"], smooth=True, sharp_deg=36.0, detail=2))
    objs.append(finalize_part("sorting_led_bars", bm_led, mats["led"], smooth=True, sharp_deg=55.0))
    objs.append(finalize_part("sorting_bin_cavities", bm_cav, mats["bin_cavity"], smooth=False))
    objs.append(finalize_part("sorting_pictogram_panel", bm_ctrl, mats["ctrl_panel"], smooth=False, unit_face_uv=True))
    for col_key, bm_c in bm_bins.items():
        objs.append(finalize_part(f"sorting_hood_{col_key}", bm_c, mats[f"bin_{col_key}"], smooth=True, sharp_deg=38.0, uv_scale=1.2))
    objs.append(finalize_part("sorting_roof_soil", bm_soil, mats["soil"], smooth=True, sharp_deg=50.0, uv_scale=1.2))
    objs.append(finalize_part("sorting_roof_moss", bm_moss, mats["moss"], smooth=True, sharp_deg=55.0, uv_scale=1.5))
    objs.append(finalize_part("sorting_roof_grass", bm_leaf, mats["leaf_bright"], smooth=True, sharp_deg=55.0))
    objs.append(finalize_part("sorting_roof_flowers_gold", bm_fl_gold, mats["flower_gold"], smooth=True, sharp_deg=55.0, detail=2))
    objs.append(finalize_part("sorting_roof_flowers_purple", bm_fl_purp, mats["flower_purple"], smooth=True, sharp_deg=55.0, detail=2))

    # 8. Lush Overlapping Exolune 3D Wildflower Green-Roof Props (`props.json`, 14 placements!)
    roof_props = [
        ("garden_flower_wood_anemone",  -1.22, -0.06, 0.36),
        ("garden_grass_meadow_upright", -1.00,  0.08, 0.40),
        ("garden_flower_wood_violet",   -0.74, -0.04, 0.44),
        ("garden_sorrel_wood_round",    -0.46,  0.08, 0.34),
        ("garden_flower_wood_violet",   -0.20, -0.08, 0.42),
        ("garden_grass_meadow_upright",  0.06,  0.04, 0.44),
        ("garden_flower_wood_anemone",   0.34, -0.06, 0.38),
        ("garden_sorrel_wood_round",     0.58,  0.08, 0.34),
        ("garden_flower_wood_violet",    0.82, -0.04, 0.42),
        ("garden_flower_wood_anemone",   1.04,  0.06, 0.38),
        ("garden_grass_wood_arching",    1.24, -0.04, 0.40),
        ("garden_fern_wood_arching",    -0.58,  0.10, 0.36),
        ("garden_flower_wood_anemone",  -0.04,  0.08, 0.36),
        ("garden_flower_wood_violet",    0.48, -0.06, 0.38),
    ]
    placements = [flora_item(pid, px, py, 1.69, sc, rng.uniform(-180, 180),
                             sky_vis=0.92, warm_lamp=0.0, ao=0.88)
                  for pid, px, py, sc in roof_props]

    return objs, placements


BUILDERS = {
    "play_sculpture": build_play_sculpture,
    "pergola": build_pergola,
    "drinking_fountain": build_drinking_fountain,
    "petal_lamp": build_petal_lamp,
    "bike_shelter": build_bike_shelter,
    "sorting_station": build_sorting_station,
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
    if float(rel_err.max()) > 0.050:
        errors.append(
            f"bounds size drift {np.round(rel_err * 100, 2).tolist()}% > 5% "
            f"(got {np.round(size, 3).tolist()} vs legacy {np.round(leg_size, 3).tolist()})"
        )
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
    mats = build_b2a_materials(scans)
    objs, prop_placements = BUILDERS[asset_id](mats)

    total_tris = 0
    for o in objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)
        o["asset_id"] = asset_id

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

    audit_report = audit_exported_glb(asset_id, glb_path, mat_profiles)

    source = {
        "id": asset_id,
        "kind": spec["kind"],
        "aaa_exterior": True,
        "backend": "AAA Class-A parametric Blender 5.2 sculpture + 2K Poly Haven PBR + Exolune 3D props",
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
            "build_urban_furniture_b2a.py": sha256_file(Path(__file__)),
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
def setup_proof_studio(scene, target_center, radius, span_z, scans: Path, samples=64, az_deg=-128.0, el_deg=17.5):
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

    cam_data = bpy.data.cameras.new("ProofCam")
    cam_data.lens = 50.0
    cam = bpy.data.objects.new("ProofCam", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    dist = max(radius * 2.55, span_z * 2.40)
    az = math.radians(az_deg)
    el = math.radians(el_deg)
    cam_pos = Vector((
        target_center.x + dist * math.cos(el) * math.cos(az),
        target_center.y + dist * math.cos(el) * math.sin(az),
        target_center.z + dist * math.sin(el) + span_z * 0.06,
    ))
    cam.location = cam_pos
    cam.rotation_euler = (target_center - cam_pos).to_track_quat("-Z", "Y").to_euler()
    return cam, dist


def render_proof_sheet(asset_ids: list, out_root: Path, scans: Path, prop_bank: Path,
                       samples: int = 64, extra_copy: Path | None = None):
    """Render BEFORE (legacy cooked Tripo GLB) vs AFTER (AAA GLB + 3D props) contact sheet."""
    proof_dir = out_root / "_proof"
    proof_dir.mkdir(parents=True, exist_ok=True)
    tile_w, tile_h = 840, 560

    # Per-asset hero front azimuth so bike_shelter (-80 deg front-open bay) & drinking_fountain (-135 deg) read best!
    hero_az = {
        "bike_shelter": -78.0,
    }

    with acquire_gpu_lock(GPU_LOCK_PATH, owner="furniture-b2-a"):
        tiles = []
        for aid in asset_ids:
            spec = ASSET_SPECS[aid]
            leg_lo, leg_hi = np.array(spec["legacy_bounds"])
            center = Vector(0.5 * (leg_lo + leg_hi))
            radius = float(np.linalg.norm(leg_hi - leg_lo)) * 0.52
            span_z = float(leg_hi[2] - leg_lo[2])
            front_az = hero_az.get(aid, -128.0)
            rear_az = front_az + 176.0

            # --- BEFORE: Legacy cooked GLB ---
            v10.clear_scene()
            bpy.ops.import_scene.gltf(filepath=spec["legacy_glb"])
            scene = bpy.context.scene
            scene.render.resolution_x = tile_w
            scene.render.resolution_y = tile_h
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "PNG"
            setup_proof_studio(scene, center, radius, span_z, scans, samples=samples, az_deg=front_az)
            before_p = proof_dir / f"{aid}_before.png"
            scene.render.filepath = str(before_p)
            bpy.ops.render.render(write_still=True)

            # --- AFTER: Exported AAA master.glb + real 2K PBR profiles + 3D props.json ---
            v10.clear_scene()
            fresh_mats = build_b2a_materials(scans)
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

            pjson = after_dir / "props.json"
            if pjson.is_file():
                pdoc = json.loads(pjson.read_text(encoding="utf8"))
                pbank = Path(pdoc["prop_bank"])
                proto_cache = {}
                for item in pdoc.get("placements", []):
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
            cam, dist = setup_proof_studio(scene, center, radius, span_z, scans, samples=samples, az_deg=front_az)
            after_p = proof_dir / f"{aid}_after.png"
            scene.render.filepath = str(after_p)
            bpy.ops.render.render(write_still=True)

            # Rear/opposite 3/4 view for 360-degree audit
            az = math.radians(rear_az)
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

    sheet_path = proof_dir / "lot_b2a_before_after_proof.png"
    manifest_p = proof_dir / "_tiles.json"
    manifest_p.write_text(json.dumps({
        "tile_w": tile_w, "tile_h": tile_h, "tiles": tiles,
        "sheet": str(sheet_path),
        "extra": str(extra_copy) if extra_copy else None,
    }, indent=2), encoding="utf8")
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
        "        f\"AFTER AAA Front 3/4: {t['id']} | {t['triangles']} tris | {t['props']} 3D props | {sz[0]:.2f}x{sz[1]:.2f}x{sz[2]:.2f}m\",\n"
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
            raise ValueError(f"Unknown Lot B2a asset: {aid}. Expected one of {ASSET_ORDER}")

    reports = {}
    if not a.proof_only:
        for aid in ids:
            reports[aid] = build_asset(aid, a.out, a.scans, a.prop_bank)
        summary_path = a.out / "b2a_audit.json"
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf8")
        print(f"[DONE] Built & audited {len(reports)} Lot B2a assets -> {summary_path}", flush=True)

    if a.proof or a.proof_only:
        render_proof_sheet(ids, a.out, a.scans, a.prop_bank, samples=a.samples, extra_copy=a.proof_out)


if __name__ == "__main__":
    main()
