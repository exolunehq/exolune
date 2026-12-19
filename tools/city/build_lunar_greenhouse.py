r"""AAA v2 Lunar Base Pressurized Greenhouse (`lunar_greenhouse`, Direction B "steel and armour")
geometry, true 2-door pressurized EVA SAS, symmetric `-X`/`+X` docking collars, 4 interactive
`CITYDOR1` pressure doors, architectural micro-detail, collision, walk spec, and 128-spp Cycles
OPTIX GI lightmap builder for Moon 1.

Pressurized Botanical West Spine (`#233` & `#236` Atmospheric Coherence Contract):
  - Exact envelope: X [-15.000, +15.000] (30.0 m), Y [-7.000, +7.000] (14.0 m),
    Z [0.000, 7.600] (7.6 m, lo[2] = 0.000 exact, 1 storey, z_floor = 0.760 m).
  - Symmetric West (-X) & East (+X) pressurized docking collars (`COLLAR = (0.0, 1.04)`):
    * Links `lunar_biodome` (`-X`) <-> `lunar_greenhouse` <-> `lunar_hab_tower` (`+X`) seamlessly!
    * Centered at Y = 0.000 m, Z_center = 2.500 m, Z_floor = 0.760 m, mating faces at x = ±13.960 m
      (lunar_tube tips enter to ±13.910 m), receiving dark-steel shrouds R_recv = 2.04 m /
      R_sleeve = 2.13 m / R_flange = 2.28 m reaching exact x = ±15.000 m, clear walk bore
      R = 1.66 m (deck width 2.24 m), proud segmented amber LED docking rings, grounded saddles,
      and recessed interactive CITYDOR1 sliding blast doors (`collar_west_door`, `collar_east_door`).
  - TRUE 2-DOOR PRESSURIZED EVA AIRLOCK CHAMBER (SAS) ON `-Y` (X = 0.0):
    * Exterior walkable armored EVA ramp (Y = -7.000 -> -5.050 m, Z = 0.020 -> 0.760 m) framed by
      Direction B yellow/black chevron hazard arches, vertical amber bars & rotating beacon ->
    * `airlock_outer` (`CITYDOR1` hinged spoked-wheel vacuum blast hatch at Y = -4.750 m) ->
    * Enclosed 2.55 m deep pressurized EVA & Botanical Decon SAS vestibule (recessed steel dust-trap
      floor grating, twin EVA suit lockers, stainless O2/N2 buffer cylinders, brass valves, glowing
      cyan pressure cycle display, overhead octagonal air-shower mist ring with cyan/amber interlock
      LEDs, clear glazed sidelights into the hydroponic gallery) ->
    * `airlock_inner` (`CITYDOR1` glazed sliding pressure door at Y = -2.200 m) opening straight onto
      the 2.56 m central inspection aisle!
  - ZERO geometric triangle/sphere plants! All 20 recessed-soil hydroponic troughs are fitted with
    stainless misting arches, brass fogger nozzles, drip irrigation headers & recessed aisle floor
    drainage grates, populated exclusively with photorealistic 2K-textured CC0 botanical flora in
    `assemble_lunar_greenhouse.py` (`props.json`).
  - DX12-verified closed inward-facing white vault ceiling/bulkhead liner (`metal = 0.04`), low-metal
    slate-titanium deck floor (`metal = 0.08`), 1.8 m short-range Cycles OPTIX architectural AO +
    bright full-spectrum botanical LampGI (`R_med >= 0.75, B_med >= 0.90`).

Usage (Blender 5.2 CLI):
  blender -b -t 8 --python-exit-code 1 -P tools/city/build_lunar_greenhouse.py -- \
    --out G:/ExoluneAssets/lune-aaa-2026-12-19/models/lunar_greenhouse --bake --bake-samples 128 --bake-device GPU
"""
import argparse
import contextlib
import ctypes
import gc
import json
import math
import os
import sys
import time
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import hero_shell_tripo as hst
import interactive_doors
import shell_finish
import shell_joinery as sj

# ---------------------------------------------------------------------------
# Strict Envelope, Twin-Collar, 2-Door SAS & Architectural Datums (metres, +Z up)
# ---------------------------------------------------------------------------
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/gpu_shared.lock")
REF_IMAGE_B = Path(r"G:/ExoluneAssets/spatioport-lunaire-2026-11-14/inputs-b/b_greenhouse-clean.png")
REF_IMAGE_V2 = Path(r"G:/ExoluneAssets/spatioport-lunaire-2026-11-14/inputs/lunar_greenhouse-v2-clean.png")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact target bounds
TARGET_X_MIN = -15.000
TARGET_X_MAX = +15.000       # 30.000 m length
TARGET_Y_MIN = -7.000
TARGET_Y_MAX = +7.000        # 14.000 m width
TARGET_Z_MIN = 0.000         # Exact flat lunar ground datum (NO buried skirt)
TARGET_Z_MAX = 7.600         # Top of bolted external dark-titanium arch ribs

# Pressurized barrel vault cross-section (running along X)
VAULT_X_MIN = -13.650
VAULT_X_MAX = +13.650
VAULT_RY = 6.240             # Outer shell half-width at springline
VAULT_Z_SPRING = 0.760       # Matches z_floor exactly
VAULT_H_ARCH = 6.220         # Outer armor vault crown = 6.98 m (regolith + ribs -> 7.60 m)
VAULT_WALL_T = 0.420         # Thick radiation-rated pressure hull wall
VAULT_IN_RY = VAULT_RY - VAULT_WALL_T      # 5.820 m
VAULT_IN_H = VAULT_H_ARCH - VAULT_WALL_T   # 5.800 m -> inner crown = 6.560 m

# Walkable pressurized floor & human-scale datums (1:1 human scale)
FLOOR_Z = 0.760              # Exact match with lunar_habitat, lunar_tube & lunar_biodome!
DOOR_HEIGHT_M = 2.300        # Clear pressurized doorway height (within [2.15, 2.40] m)
DOOR_HANDLE_H = 1.050

# Symmetric West (-X) & East (+X) pressurized docking collar contract (COLLAR = (0.0, 1.04))
COLLAR_Y = 0.000
COLLAR_Z_CENTER = 2.500
COLLAR_RING_FACE_X = TARGET_X_MAX - 1.040  # +-13.960 m (tube tips enter 5 cm past to +-13.910 m)
COLLAR_DOOR_X = 13.250                     # +-13.250 m recessed cleanly inboard of tube tip
COLLAR_R_BORE = 1.660                      # Inner clear pressure bore (matches #193 <= 1.76 m)
COLLAR_R_RECV = 2.040                      # Receiving outer sleeve inner radius (clears tube R_ext=1.985 m)
COLLAR_R_SLEEVE = 2.130                    # Outer cylindrical sleeve radius
COLLAR_R_FLANGE = 2.280                    # Heavy bolted exterior flange radius
COLLAR_WALK_HALF_W = 1.120                 # 2.24 m clear floor width across both collars

# Front (-Y) TRUE 2-Door Pressurized EVA Airlock Chamber (SAS) & Walkable Ramp
SAS_OUTER_DOOR_Y = -4.750                  # Outer vacuum blast hatch (hinged spoked vault door)
SAS_INNER_DOOR_Y = -2.200                  # Inner glazed sliding pressure door (2.55 m deep SAS!)
SAS_DOOR_HALF_W = 0.950                    # 1.90 m clear doorway width on both SAS doors
SAS_HALF_W_IN = 1.800                      # 3.60 m wide enclosed SAS interior
SAS_CEIL_Z = 3.720                         # 2.96 m interior SAS ceiling height
SAS_LANDING_Y0 = -5.050                    # Top of exterior EVA ramp at Z = 0.760 m
SAS_RAMP_Y0 = TARGET_Y_MIN                 # -7.000 m exact at Z = 0.000 m (run = 1.95 m)
PRIMARY_ENTRY_XY = (0.000, -7.000)

# Side viewport bay centers along X (6 bays on -Y, 6 symmetric bays on +Y)
SIDE_BAY_CENTERS_X = [-10.80, -7.25, -3.70, +3.70, +7.25, +10.80]
SIDE_BAY_HALF_W = 1.30                     # 2.60 m wide recessed viewport bay
ARCH_RIB_XS = [-13.45, -9.02, -5.47, -1.92, +1.92, +5.47, +9.02, +13.45]

# Shared tiered lunar hydroponic trough specs (cleanly clear of SAS chamber & both collar doors!):
# (bay_id, x0, x1, y0, y1, z_top, has_mist_arch)
TRAY_LOW_TOP_Z = FLOOR_Z + 0.740           # 1.500 m waist-high outer viewport trough
TRAY_LOW_SOIL_Z = TRAY_LOW_TOP_Z - 0.055   # 1.445 m dark moist farm_soil substrate
TRAY_HIGH_TOP_Z = FLOOR_Z + 0.980          # 1.740 m stepped inner bench trough
TRAY_HIGH_SOIL_Z = TRAY_HIGH_TOP_Z - 0.055 # 1.685 m stepped farm_soil substrate

HYDROPONIC_BAYS = [
    # --- South-West Outer Viewport Bays (3 troughs aligned with 3 SW armored viewports!) ---
    ("sw_out_1", -11.55, -8.85, -5.05, -3.45, TRAY_LOW_TOP_Z,  False),
    ("sw_out_2",  -8.45, -5.75, -5.05, -3.45, TRAY_LOW_TOP_Z,  False),
    ("sw_out_3",  -5.35, -2.75, -5.05, -3.45, TRAY_LOW_TOP_Z,  False),
    # --- South-West Inner Stepped Bays (with stainless misting arches & hanging flora!) ---
    ("sw_in_1",  -11.20, -7.25, -3.05, -1.72, TRAY_HIGH_TOP_Z, True),
    ("sw_in_2",   -6.80, -2.95, -3.05, -1.72, TRAY_HIGH_TOP_Z, True),
    # --- South-East Outer Viewport Bays (3 troughs aligned with 3 SE armored viewports!) ---
    ("se_out_1",  +2.75, +5.35, -5.05, -3.45, TRAY_LOW_TOP_Z,  False),
    ("se_out_2",  +5.75, +8.45, -5.05, -3.45, TRAY_LOW_TOP_Z,  False),
    ("se_out_3",  +8.85, +11.55, -5.05, -3.45, TRAY_LOW_TOP_Z, False),
    # --- South-East Inner Stepped Bays (starts at X=+2.95 cleanly clear of airlock_inner pocket!) ---
    ("se_in_1",   +2.95, +6.80, -3.05, -1.72, TRAY_HIGH_TOP_Z, True),
    ("se_in_2",   +7.25, +11.20, -3.05, -1.72, TRAY_HIGH_TOP_Z, True),
    # --- North-West Outer Viewport Bays ---
    ("nw_out_1", -11.55, -8.85, +3.45, +5.05, TRAY_LOW_TOP_Z,  False),
    ("nw_out_2",  -8.45, -5.75, +3.45, +5.05, TRAY_LOW_TOP_Z,  False),
    ("nw_out_3",  -5.35, -2.75, +3.45, +5.05, TRAY_LOW_TOP_Z,  False),
    # --- North-West Inner Stepped Bays ---
    ("nw_in_1",  -11.20, -7.25, +1.72, +3.05, TRAY_HIGH_TOP_Z, True),
    ("nw_in_2",   -6.80, -2.95, +1.72, +3.05, TRAY_HIGH_TOP_Z, True),
    # --- North-East Outer Viewport Bays ---
    ("ne_out_1",  +2.75, +5.35, +3.45, +5.05, TRAY_LOW_TOP_Z,  False),
    ("ne_out_2",  +5.75, +8.45, +3.45, +5.05, TRAY_LOW_TOP_Z,  False),
    ("ne_out_3",  +8.85, +11.55, +3.45, +5.05, TRAY_LOW_TOP_Z, False),
    # --- North-East Inner Stepped Bays ---
    ("ne_in_1",   +2.95, +6.80, +1.72, +3.05, TRAY_HIGH_TOP_Z, True),
    ("ne_in_2",   +7.25, +11.20, +1.72, +3.05, TRAY_HIGH_TOP_Z, True),
]

SDF_VOXEL_M = 0.088
SHELL_TRI_TARGET = 15200


# ---------------------------------------------------------------------------
# Blocking GPU Lock Helper (`G:\ExoluneAssets\gpu_shared.lock`)
# ---------------------------------------------------------------------------
def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        handle = ctypes.windll.kernel32.OpenProcess(0x1000 | 0x00100000, False, int(pid))
        if not handle:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x00000102
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    return True


@contextlib.contextmanager
def gpu_lock(lock_path: Path = None, owner: str = "lunar-greenhouse", poll_s: float = 3.0):
    target = Path(lock_path or GPU_LOCK_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    while not acquired:
        try:
            fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"{os.getpid()} {time.time():.1f} {owner}\n".encode("utf8"))
            finally:
                os.close(fd)
            acquired = True
        except FileExistsError:
            stale = False
            try:
                parts = target.read_text(encoding="utf8", errors="replace").strip().split()
                if parts and parts[0].isdigit() and not _pid_alive(int(parts[0])):
                    stale = True
                    target.unlink(missing_ok=True)
            except OSError:
                pass
            if not stale:
                print(f"[gpu_lock] Waiting for {target}...", flush=True)
                time.sleep(poll_s)
    print(f"[gpu_lock] Acquired by {owner} (pid={os.getpid()})", flush=True)
    try:
        yield
    finally:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        print(f"[gpu_lock] Released by {owner}", flush=True)


# ---------------------------------------------------------------------------
# Geometry & Mesh Primitives
# ---------------------------------------------------------------------------
def bmesh_to_obj(name: str, bm: bmesh.types.BMesh) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_cylinder(bm: bmesh.types.BMesh, center, r1: float, r2: float, depth: float, segs: int = 16, rot=None):
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r1, radius2=r2, depth=depth,
    )
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_tube_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, radius: float, segs: int = 8):
    d = p1 - p0
    ln = d.length
    if ln < 1e-5:
        return
    q = d.normalized().to_track_quat("Z", "X").to_matrix().to_4x4()
    add_cylinder(bm, 0.5 * (p0 + p1), radius, radius, ln, segs=segs, rot=q)


def add_beam(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, thick_w: float, thick_h: float, ref_axis=None):
    d = p1 - p0
    ln = d.length
    if ln < 1e-5:
        return
    u = d / ln
    if ref_axis is not None:
        ref = Vector(ref_axis).normalized()
    else:
        ref = Vector((0.0, 0.0, 1.0)) if abs(u.z) < 0.90 else Vector((1.0, 0.0, 0.0))
    v = u.cross(ref)
    if v.length < 1e-5:
        ref = Vector((1.0, 0.0, 0.0)) if abs(u.x) < 0.90 else Vector((0.0, 1.0, 0.0))
        v = u.cross(ref)
    v.normalize()
    w = v.cross(u).normalized()
    rot = Matrix((
        (u.x, v.x, w.x, 0.0),
        (u.y, v.y, w.y, 0.0),
        (u.z, v.z, w.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    add_box(bm, 0.5 * (p0 + p1), (ln, thick_w, thick_h), rot=rot)


def add_pipe_polyline(bm: bmesh.types.BMesh, pts: list[Vector], radius: float, segs: int = 10, elbow_r: float = 0.24):
    if len(pts) < 2:
        return
    smooth = [Vector(pts[0])]
    for i in range(1, len(pts) - 1):
        p_prev, p_cur, p_next = Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[i + 1])
        d0, d1 = p_cur - p_prev, p_next - p_cur
        l0, l1 = d0.length, d1.length
        if l0 < 1e-4 or l1 < 1e-4:
            continue
        r = min(elbow_r, 0.42 * l0, 0.42 * l1)
        a = p_cur - (d0 / l0) * r
        b = p_cur + (d1 / l1) * r
        for t in (0.0, 0.33, 0.67, 1.0):
            smooth.append((1 - t) * (1 - t) * a + 2 * (1 - t) * t * p_cur + t * t * b)
    smooth.append(Vector(pts[-1]))

    secs = []
    n = len(smooth)
    prev_u = None
    for i, p in enumerate(smooth):
        if i == 0:
            tang = (smooth[1] - smooth[0]).normalized()
        elif i == n - 1:
            tang = (smooth[-1] - smooth[-2]).normalized()
        else:
            tang = (smooth[i + 1] - smooth[i - 1]).normalized()
        if prev_u is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.90 else Vector((1.0, 0.0, 0.0))
            u = tang.cross(ref).normalized()
        else:
            u = prev_u - tang * prev_u.dot(tang)
            if u.length < 1e-5:
                ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.90 else Vector((1.0, 0.0, 0.0))
                u = tang.cross(ref).normalized()
            else:
                u.normalize()
        v = tang.cross(u).normalized()
        prev_u = u
        secs.append([
            p + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * radius
            for k in range(segs)
        ])
    sj.sweep(bm, secs, loop=False, closed=True, cap=True)


def add_dished_tank(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, radius: float, segs: int = 18):
    dome_h = min(radius * 0.36, 0.24 * (z1 - z0))
    zc0, zc1 = z0 + dome_h, z1 - dome_h
    z_rings = [
        (z0 + dome_h * 0.08, radius * 0.32),
        (z0 + dome_h * 0.40, radius * 0.74),
        (z0 + dome_h * 0.76, radius * 0.94),
        (zc0, radius),
        (zc1, radius),
        (z1 - dome_h * 0.76, radius * 0.94),
        (z1 - dome_h * 0.40, radius * 0.74),
        (z1 - dome_h * 0.08, radius * 0.32),
    ]
    secs = []
    for zv, rv in z_rings:
        secs.append([
            Vector((cx + rv * math.cos(math.tau * k / segs), cy + rv * math.sin(math.tau * k / segs), zv))
            for k in range(segs)
        ])
    sj.sweep(bm, secs, loop=False, closed=True, cap=True)


def floor_slab(bm: bmesh.types.BMesh, perimeter, z_top: float, z_bot: float):
    loops = [[Vector((p[0], p[1], z_top)) for p in perimeter]]
    verts_top = [bm.verts.new(p) for p in loops[0]]
    verts_bot = [bm.verts.new(Vector((p[0], p[1], z_bot))) for p in perimeter]
    for tri in tessellate_polygon(loops):
        face = bm.faces.new([verts_top[i] for i in tri])
        face.normal_update()
        if face.normal.z < 0:
            face.normal_flip()
    for tri in tessellate_polygon(loops):
        face = bm.faces.new([verts_bot[i] for i in reversed(tri)])
        face.normal_update()
        if face.normal.z > 0:
            face.normal_flip()
    sj.connect(bm, verts_bot, verts_top, loop=True)


def add_uv_quad(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, p2: Vector, p3: Vector):
    layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    vs = [bm.verts.new(p) for p in (p0, p1, p2, p3)]
    f = bm.faces.new(vs)
    for lp, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        lp[layer].uv = uv
    return f


def vault_outer_yz(theta: float, inset: float = 0.0) -> tuple[float, float]:
    ry = max(0.5, VAULT_RY - inset)
    h = max(0.5, VAULT_H_ARCH - inset)
    return ry * math.cos(theta), VAULT_Z_SPRING + h * math.sin(theta)


def vault_inner_yz(theta: float) -> tuple[float, float]:
    return vault_outer_yz(theta, inset=VAULT_WALL_T)


def vault_y_at_z(z: float, inset: float = 0.0) -> float:
    ry = max(0.5, VAULT_RY - inset)
    h = max(0.5, VAULT_H_ARCH - inset)
    s = max(0.0, min(1.0, (z - VAULT_Z_SPRING) / h))
    return ry * math.sqrt(max(0.0, 1.0 - s * s))


def vault_z_at_y(y: float, inset: float = 0.0) -> float:
    ry = max(0.5, VAULT_RY - inset)
    h = max(0.5, VAULT_H_ARCH - inset)
    u = min(0.999, abs(y) / ry)
    return VAULT_Z_SPRING + h * math.sqrt(max(0.0, 1.0 - u * u))


# ---------------------------------------------------------------------------
# Calibrated 2K Poly Haven PBR Materials (Direction B "steel and armour")
# ---------------------------------------------------------------------------
def build_lunar_materials(scans: Path):
    mats = {}
    # 1. Dark brushed titanium armored pressure hull
    mats["armor_hull"] = hst.make_pbr_material(
        "lunar_armor_hull", "satin_metal", tint=(0.30, 0.32, 0.35), rough=0.40, metal=0.78,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.42,
    )
    # 2. Heavy gunmetal structural arch ribs, visor frames & bolted collar flanges
    mats["armor_dark"] = hst.make_pbr_material(
        "lunar_armor_dark", "satin_metal", tint=(0.17, 0.19, 0.21), rough=0.34, metal=0.86,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.16, tex_mix=0.45,
    )
    # 3. Machined brushed titanium/stainless accents (pipes, mist arches, tanks, handles, floor grates)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.68, 0.71, 0.74), rough=0.25, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.32,
    )
    # 4. Warm aerospace brass / gold-MLI thermal blanket & valve fittings
    mats["brass"] = hst.make_pbr_material(
        "arch_brass", "bronze", tint=(0.86, 0.62, 0.20), rough=0.22, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.30,
    )
    # 5. Sintered lunar basalt/regolith radiation shield crown blanket (cool Moon 1 slate-grey)
    mats["regolith"] = hst.make_pbr_material(
        "lunar_regolith", "stone", tint=(0.19, 0.21, 0.25), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.72, tex_mix=0.52,
    )
    # 6. Clean light aerospace composite interior vault liner & hydroponic troughs (metal = 0.04 for bright DX12 GI!)
    mats["interior_white"] = hst.make_pbr_material(
        "lunar_interior_white", "teal", tint=(0.86, 0.88, 0.90), rough=0.38, metal=0.04,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.05, tex_mix=0.14,
    )
    # 7. Precision slate-grey industrial non-slip deck floor tiles (`stone` role=7, metal = 0.08)
    mats["deck_floor"] = hst.make_pbr_material(
        "lunar_deck_floor", "stone", tint=(0.48, 0.51, 0.54), rough=0.44, metal=0.08,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.22, tex_mix=0.52,
    )
    # 8. Direction B safety yellow & charcoal matte hazard stripes (airlock frame)
    mats["hazard_yellow"] = hst.make_pbr_material(
        "hazard_yellow", "teal", tint=(0.88, 0.62, 0.04), rough=0.42, metal=0.05,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.18,
    )
    mats["hazard_black"] = hst.make_pbr_material(
        "hazard_black", "bronze", tint=(0.05, 0.055, 0.06), rough=0.44, metal=0.18,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.20,
    )
    # 9. Rich dark moist organic hydroponic substrate (`soil` role=9 + `farm_soil` 2K scan!)
    mats["soil"] = hst.make_pbr_material(
        "hydro_soil", "soil", tint=(0.24, 0.17, 0.12), rough=0.92, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.58, tex_mix=0.88,
    )
    # 10. Warm golden-amber exterior safety/collar/visor LED strips (`light` role=6)
    mats["led_amber"] = hst.make_pbr_material(
        "light_amber", "light", tint=(1.0, 0.72, 0.24), rough=0.18, metal=0.0,
        emission=(1.0, 0.56, 0.12), emission_strength=15.0,
    )
    # 11. Warm-white daylight interior ceiling & hydroponic grow bars (`light` role=6)
    mats["led_grow_warm"] = hst.make_pbr_material(
        "light_grow_warm", "light", tint=(1.0, 0.94, 0.80), rough=0.16, metal=0.0,
        emission=(1.0, 0.90, 0.70), emission_strength=14.0,
    )
    # 12. Full-spectrum magenta-rose horticultural LED grow bars (`light` role=6)
    mats["led_grow_magenta"] = hst.make_pbr_material(
        "light_grow_magenta", "light", tint=(1.0, 0.48, 0.78), rough=0.16, metal=0.0,
        emission=(1.0, 0.34, 0.70), emission_strength=12.0,
    )
    # 13. Cyan airlock interlock / decon ring LED & telemetry displays (`control_screen` role=20)
    mats["led_cyan"] = hst.make_pbr_material(
        "light_cyan", "light", tint=(0.25, 0.90, 1.00), rough=0.16, metal=0.0,
        emission=(0.16, 0.85, 1.00), emission_strength=12.0,
    )
    mats["screen"] = hst.make_pbr_material(
        "control_screen", "control_screen", tint=(0.04, 0.26, 0.38), rough=0.14, metal=0.05,
        emission=(0.14, 0.82, 1.00), emission_strength=5.2,
    )
    mats["service"] = hst.make_pbr_material(
        "service_panel", "service_panel", tint=(0.48, 0.52, 0.56), rough=0.34, metal=0.76,
    )
    # 14. Strictly planar thick pressurized viewport glazing (`arch_glass` role=28)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.82, 0.93, 0.92), rough=0.025, metal=0.0,
        alpha=0.14, ior=1.52,
    )
    return mats


def fair_shell_skin(mesh):
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype="i4")
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype="i4")
    p = np.array([v.co[:] for v in mesh.vertices], dtype="f8")
    base = np.array([v.normal[:] for v in mesh.vertices], dtype="f8")
    repaired = shell_finish.fair_isolated_tips(p, base, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1.0e-6))
    mesh.vertices.foreach_set("co", repaired.astype("f4").ravel())
    mesh.update()
    current = np.array([v.normal[:] for v in mesh.vertices], dtype="f8")
    fitted_n = shell_finish.fit_normals(repaired, current, edges, faces)
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    return dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current - fitted_n, axis=1) > 0.0001).sum()),
        max_normal_change_deg=float(
            np.degrees(np.arccos(np.clip((current * fitted_n).sum(axis=1), -1.0, 1.0))).max()
        ),
    )


# ---------------------------------------------------------------------------
# Stage 1: Monolithic OpenVDB Armored Pressure Vault (`Tripo_Carved_Shell`)
# ---------------------------------------------------------------------------
def build_vault_solid(name: str, x0: float, x1: float, nx: int = 44, nt: int = 48,
                      inset: float = 0.0, z_bot: float = -0.15):
    bm = bmesh.new()
    xs = np.linspace(x0, x1, nx)
    ry = max(0.5, VAULT_RY - inset)
    h = max(0.5, VAULT_H_ARCH - inset)
    secs = []
    for xv in xs:
        ring = [Vector((float(xv), +ry, z_bot))]
        for k in range(nt + 1):
            th = math.pi * k / nt
            y = ry * math.cos(th)
            z = VAULT_Z_SPRING + h * math.sin(th)
            ring.append(Vector((float(xv), y, z)))
        ring.append(Vector((float(xv), -ry, z_bot)))
        secs.append(ring)
    sj.sweep(bm, secs, loop=False, closed=True, cap=True)
    return bmesh_to_obj(name, bm)


def build_rounded_rect_cutter_y(name: str, x_c: float, half_w: float, z0: float, z1: float,
                                y0: float, y1: float, corner_r: float = 0.34, n_corner: int = 5):
    r = min(corner_r, half_w * 0.45, (z1 - z0) * 0.45)
    pts_xz = []
    corners = [
        (x_c + half_w - r, z0 + r, -0.5 * math.pi, 0.0),
        (x_c + half_w - r, z1 - r,  0.0,           0.5 * math.pi),
        (x_c - half_w + r, z1 - r,  0.5 * math.pi, math.pi),
        (x_c - half_w + r, z0 + r,  math.pi,       1.5 * math.pi),
    ]
    for cx, cz, a0, a1 in corners:
        for k in range(n_corner + 1):
            a = a0 + (a1 - a0) * (k / n_corner)
            pts_xz.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    bm = bmesh.new()
    front = [bm.verts.new((float(x), float(y0), float(z))) for x, z in pts_xz]
    back = [bm.verts.new((float(x), float(y1), float(z))) for x, z in pts_xz]
    n = len(pts_xz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((front[i], front[j], back[j], back[i]))
    bm.faces.new(list(reversed(front)))
    bm.faces.new(back)
    return bmesh_to_obj(name, bm)


def build_end_transom_cutter(name: str, side_x: float):
    """Build upper curved arched panoramic skylight cutout cleanly above the -X/+X docking collar."""
    bm = bmesh.new()
    x0 = side_x * (VAULT_X_MAX - 1.2)
    x1 = side_x * (VAULT_X_MAX + 1.2)
    xa, xb = min(x0, x1), max(x0, x1)
    z_sill = 4.92
    y_lim = 3.18
    pts_yz = [(+y_lim, z_sill)]
    n_arc = 22
    for k in range(n_arc + 1):
        yv = y_lim - 2.0 * y_lim * (k / n_arc)
        zv = min(6.22, vault_z_at_y(yv, inset=VAULT_WALL_T + 0.16))
        pts_yz.append((yv, max(z_sill + 0.08, zv)))
    pts_yz.append((-y_lim, z_sill))
    v0 = [bm.verts.new((xa, y, z)) for y, z in pts_yz]
    v1 = [bm.verts.new((xb, y, z)) for y, z in pts_yz]
    n = len(pts_yz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v0[i], v0[j], v1[j], v1[i]))
    bm.faces.new(list(reversed(v0)))
    bm.faces.new(v1)
    return bmesh_to_obj(name, bm)


def build_collar_bore_cutter(name: str, side_x: float):
    """Build circular walk-through pressurized bore cutter matching lunar_tube #193 on -X or +X."""
    bm = bmesh.new()
    x_in = side_x * (VAULT_X_MAX - 1.4)
    x_out = side_x * (TARGET_X_MAX + 0.5)
    xa, xb = min(x_in, x_out), max(x_in, x_out)
    pts_yz = []
    z_cut_bot = FLOOR_Z - 0.04
    dy_floor = math.sqrt(max(0.1, COLLAR_R_BORE ** 2 - (COLLAR_Z_CENTER - z_cut_bot) ** 2))
    ang_start = math.atan2(z_cut_bot - COLLAR_Z_CENTER, dy_floor)
    ang_end = math.pi - ang_start
    n_arc = 32
    for k in range(n_arc + 1):
        a = ang_start + (ang_end - ang_start) * (k / n_arc)
        pts_yz.append((COLLAR_R_BORE * math.cos(a), COLLAR_Z_CENTER + COLLAR_R_BORE * math.sin(a)))
    v0 = [bm.verts.new((xa, y, z)) for y, z in pts_yz]
    v1 = [bm.verts.new((xb, y, z)) for y, z in pts_yz]
    n = len(pts_yz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v0[i], v0[j], v1[j], v1[i]))
    bm.faces.new(list(reversed(v0)))
    bm.faces.new(v1)
    return bmesh_to_obj(name, bm)


def build_armored_vault_shell():
    """Sculpt monolithic Direction B armored pressure vault with symmetric -X/+X collars & -Y SAS hood."""
    solids = []
    cutters = []

    # 1. Main Barrel Vault Armored Hull Solid
    solids.append(build_vault_solid("Solid_VaultHull", VAULT_X_MIN, VAULT_X_MAX, nx=44, nt=48, inset=0.0, z_bot=-0.16))

    # 2. Integrated Armored Front (-Y) EVA Airlock Housing Hood (blended smoothly into central -Y wall)
    bm_hood = bmesh.new()
    add_box(bm_hood, (0.0, -5.58, 2.08), (4.20, 2.15, 4.24))
    solids.append(bmesh_to_obj("Solid_AirlockHood", bm_hood))

    # 3. Integrated Symmetric West (-X) & East (+X) Collar Transition Bosses
    rot_x = Matrix.Rotation(math.radians(90.0), 4, "Y")
    for side_x, tag in ((-1.0, "West"), (+1.0, "East")):
        bm_boss = bmesh.new()
        add_cylinder(bm_boss, (side_x * (VAULT_X_MAX + 0.15), 0.0, COLLAR_Z_CENTER), 2.18, 2.14, 0.90, segs=28, rot=rot_x)
        add_box(bm_boss, (side_x * (VAULT_X_MAX + 0.15), 0.0, 0.72), (0.90, 3.30, 1.60))
        solids.append(bmesh_to_obj(f"Solid_CollarBoss_{tag}", bm_boss))

    # --- CUTTERS ---
    # A. Hollow Pressurized Interior Vault Cavity
    cutters.append(build_vault_solid(
        "Cut_InteriorVault", VAULT_X_MIN + 0.46, VAULT_X_MAX - 0.46,
        nx=40, nt=44, inset=VAULT_WALL_T, z_bot=FLOOR_Z - 0.05,
    ))

    # B. 12 Grand Recessed Side Viewport Bays (6 on -Y, 6 on +Y)
    for idx, xc in enumerate(SIDE_BAY_CENTERS_X):
        cutters.append(build_rounded_rect_cutter_y(
            f"Cut_Win_S_{idx}", xc, SIDE_BAY_HALF_W, 1.32, 4.38, -7.8, -3.2, corner_r=0.38,
        ))
        cutters.append(build_rounded_rect_cutter_y(
            f"Cut_Win_N_{idx}", xc, SIDE_BAY_HALF_W, 1.32, 4.38, +3.2, +7.8, corner_r=0.38,
        ))

    # C. Symmetric West (-X) & East (+X) Upper Arched Panoramic Skylight Transoms above Collars
    cutters.append(build_end_transom_cutter("Cut_WestEndTransom", -1.0))
    cutters.append(build_end_transom_cutter("Cut_EastEndTransom", +1.0))

    # D. Front (-Y) EVA Airlock Exterior Ramp Alcove & Outer Door Passage (into the enclosed 2-door SAS!)
    cutters.append(build_rounded_rect_cutter_y(
        "Cut_AirlockOuterAlcove", 0.0, 1.50, -0.30, 3.46, -7.8, SAS_OUTER_DOOR_Y - 0.12, corner_r=0.34,
    ))
    cutters.append(build_rounded_rect_cutter_y(
        "Cut_AirlockOuterDoorway", 0.0, SAS_DOOR_HALF_W + 0.04, FLOOR_Z - 0.04, FLOOR_Z + DOOR_HEIGHT_M + 0.04,
        -5.30, -3.40, corner_r=0.10,
    ))

    # E. Symmetric West (-X) & East (+X) Pressurized Docking Collar Walk-Through Bores
    cutters.append(build_collar_bore_cutter("Cut_WestCollarBore", -1.0))
    cutters.append(build_collar_bore_cutter("Cut_EastCollarBore", +1.0))

    # F. Flat Ground Datum Cut at Z = 0.000 EXACT (NO buried skirt!)
    cutters.append(hst.make_box_cutter("Cut_GroundDatum", (-16.0, -8.5, -2.5), (16.0, 8.5, 0.000)))

    # --- Blender 5.2 OpenVDB Geometry Nodes SDF Graph ---
    host_mesh = bpy.data.meshes.new("_Host")
    host = bpy.data.objects.new("_Host", host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new("SDFShell", "NODES")
    ng = bpy.data.node_groups.new("LunarGreenhouseV2SDF", "GeometryNodeTree")
    mod.node_group = ng
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    def obj_to_sdf(obj, vox=SDF_VOXEL_M):
        oi = ng.nodes.new("GeometryNodeObjectInfo")
        oi.inputs["Object"].default_value = obj
        oi.transform_space = "RELATIVE"
        m2s = ng.nodes.new("GeometryNodeMeshToSDFGrid")
        m2s.inputs["Voxel Size"].default_value = vox
        m2s.inputs["Band Width"].default_value = 3
        ng.links.new(oi.outputs["Geometry"], m2s.inputs["Mesh"])
        return m2s.outputs["SDF Grid"]

    def sdf_bool(op, g1, g2_list):
        n = ng.nodes.new("GeometryNodeSDFGridBoolean")
        n.operation = op
        items = g2_list if isinstance(g2_list, list) else [g2_list]
        if op in ("UNION", "INTERSECT"):
            ng.links.new(g1, n.inputs[1])
            for g in items:
                ng.links.new(g, n.inputs[1])
        else:
            ng.links.new(g1, n.inputs[0])
            for g in items:
                ng.links.new(g, n.inputs[1])
        return n.outputs["Grid"]

    def sdf_fillet(g, iters):
        n = ng.nodes.new("GeometryNodeSDFGridFillet")
        n.inputs["Iterations"].default_value = iters
        ng.links.new(g, n.inputs["Grid"])
        return n.outputs["Grid"]

    def sdf_mean_curv(g, iters):
        n = ng.nodes.new("GeometryNodeSDFGridMeanCurvature")
        n.inputs["Iterations"].default_value = iters
        ng.links.new(g, n.inputs["Grid"])
        return n.outputs["Grid"]

    print("Running OpenVDB Direction B v2 twin-collar armored greenhouse SDF...", flush=True)
    fused = sdf_bool("UNION", obj_to_sdf(solids[0]), [obj_to_sdf(s) for s in solids[1:]])
    fused = sdf_fillet(fused, 2)
    carved = sdf_bool("DIFFERENCE", fused, [obj_to_sdf(c) for c in cutters])
    carved = sdf_fillet(carved, 1)
    carved = sdf_mean_curv(carved, 1)

    g2m = ng.nodes.new("GeometryNodeGridToMesh")
    g2m.inputs["Threshold"].default_value = 0.0
    g2m.inputs["Adaptivity"].default_value = 0.028
    ng.links.new(carved, g2m.inputs["Grid"])
    out_node = ng.nodes.new("NodeGroupOutput")
    ng.links.new(g2m.outputs["Mesh"], out_node.inputs["Geometry"])

    deps = bpy.context.evaluated_depsgraph_get()
    final_mesh = bpy.data.meshes.new_from_object(host.evaluated_get(deps))
    final_mesh.name = "Tripo_Carved_Shell_Mesh"
    shell_obj = bpy.data.objects.new("Tripo_Carved_Shell", final_mesh)
    bpy.context.collection.objects.link(shell_obj)

    for o in [host, *solids, *cutters]:
        om = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if om is not None and om.users == 0:
            bpy.data.meshes.remove(om)
    bpy.data.node_groups.remove(ng, do_unlink=True)
    gc.collect()

    # Keep ONLY the single largest connected manifold component
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    bm.verts.ensure_lookup_table()
    visited, comps = set(), []
    for v in bm.verts:
        if v.index in visited:
            continue
        stack, comp = [v], []
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    stack.append(ov)
        comps.append(comp)
    if len(comps) > 1:
        comps.sort(key=len, reverse=True)
        print(f"  Removing {len(comps) - 1} stray voxel components", flush=True)
        bmesh.ops.delete(bm, geom=[v for c in comps[1:] for v in c], context="VERTS")
        bm.to_mesh(shell_obj.data)
    bm.free()

    shell_obj.data.calc_loop_triangles()
    cur = len(shell_obj.data.loop_triangles)
    print(f"  Raw SDF shell tris: {cur:,} (target={SHELL_TRI_TARGET:,})", flush=True)
    if cur > SHELL_TRI_TARGET:
        bpy.ops.object.select_all(action="DESELECT")
        shell_obj.select_set(True)
        bpy.context.view_layer.objects.active = shell_obj
        dec = shell_obj.modifiers.new("Dec", "DECIMATE")
        dec.ratio = SHELL_TRI_TARGET / cur
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    p = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    p[:, 2] = np.maximum(p[:, 2], 0.0)
    shell_obj.data.vertices.foreach_set("co", p.ravel())
    shell_obj.data.update()

    shell_obj.data.materials.clear()
    hst.box_project_uv(shell_obj, scale=0.35)
    for poly in shell_obj.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_shell_skin(shell_obj.data)
    shell_obj.data.calc_loop_triangles()
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    print(
        f"Armored Vault Shell: {len(shell_obj.data.loop_triangles):,} tris, "
        f"bounds={np.round(p.min(0), 4).tolist()}..{np.round(p.max(0), 4).tolist()}",
        flush=True,
    )
    return shell_obj, finish


# ---------------------------------------------------------------------------
# Stage 2: Sintered Lunar Regolith Radiation-Shield Crown Blanket
# ---------------------------------------------------------------------------
def build_regolith_crown(mats):
    bm = bmesh.new()
    nx, nt = 38, 18
    x0, x1 = VAULT_X_MIN + 0.25, VAULT_X_MAX - 0.25
    th0, th1 = math.radians(39.0), math.radians(141.0)

    def regolith_bump(x: float, th: float) -> float:
        u = math.sin((th - th0) / (th1 - th0) * math.pi)
        end_fade = math.sin(max(0.0, min(1.0, (x - x0) / (x1 - x0))) * math.pi) ** 0.35
        base = 0.40 * (u ** 0.70) * (0.28 + 0.72 * end_fade)
        n1 = 0.085 * math.sin(x * 1.35 + th * 6.2) * math.cos(x * 0.92 - th * 4.4)
        n2 = 0.052 * math.sin(x * 3.10 - th * 11.5) + 0.036 * math.cos(x * 5.20 + th * 16.0)
        cobble = 0.065 * max(0.0, math.sin(x * 2.4 + 0.7) * math.sin(th * 14.0 - x * 0.8)) ** 3
        return max(0.06, base + (n1 + n2 + cobble) * u)

    outer_grid, inner_grid = [], []
    for ix in range(nx + 1):
        xv = x0 + (x1 - x0) * (ix / nx)
        o_row, i_row = [], []
        for it in range(nt + 1):
            th = th0 + (th1 - th0) * (it / nt)
            yb, zb = vault_outer_yz(th, inset=0.04)
            ny, nz = math.cos(th), math.sin(th)
            thick = regolith_bump(xv, th)
            o_row.append(bm.verts.new((xv, yb + ny * thick, min(TARGET_Z_MAX - 0.14, zb + nz * thick))))
            i_row.append(bm.verts.new((xv, yb - ny * 0.04, zb - nz * 0.04)))
        outer_grid.append(o_row)
        inner_grid.append(i_row)

    for ix in range(nx):
        for it in range(nt):
            bm.faces.new((outer_grid[ix][it], outer_grid[ix + 1][it], outer_grid[ix + 1][it + 1], outer_grid[ix][it + 1]))
            bm.faces.new((inner_grid[ix][it + 1], inner_grid[ix + 1][it + 1], inner_grid[ix + 1][it], inner_grid[ix][it]))
    for ix in range(nx):
        bm.faces.new((inner_grid[ix][0], inner_grid[ix + 1][0], outer_grid[ix + 1][0], outer_grid[ix][0]))
        bm.faces.new((outer_grid[ix][nt], outer_grid[ix + 1][nt], inner_grid[ix + 1][nt], inner_grid[ix][nt]))
    for it in range(nt):
        bm.faces.new((inner_grid[0][it], outer_grid[0][it], outer_grid[0][it + 1], inner_grid[0][it + 1]))
        bm.faces.new((outer_grid[nx][it], inner_grid[nx][it], inner_grid[nx][it + 1], outer_grid[nx][it + 1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return hst.link_mesh("regolith_shield_crown", bm, mats["regolith"], smooth=True, sharp_deg=55.0, uv_scale=0.45)


# ---------------------------------------------------------------------------
# Stage 3: External Bolted Titanium Arch Ribs, Storm Visors, Gold-MLI & Coolant Manifold
# ---------------------------------------------------------------------------
def build_external_armor_and_shutters(mats):
    bm_rib = bmesh.new()
    bm_steel = bmesh.new()
    bm_visor = bmesh.new()
    bm_brass = bmesh.new()
    bm_led = bmesh.new()

    # 1. 8 Heavy External Bolted Dark-Titanium Arch Ribs (crowning at exact TARGET_Z_MAX = 7.600 m!)
    n_arc = 28
    for idx_r, xr in enumerate(ARCH_RIB_XS):
        is_end = (idx_r == 0 or idx_r == len(ARCH_RIB_XS) - 1)
        half_w = 0.34 if is_end else 0.25
        secs = []
        y_foot_out = VAULT_RY + (0.36 if is_end else 0.32)
        y_foot_in = VAULT_RY - 0.14
        secs.append([
            Vector((xr - half_w, y_foot_in, 0.000)),
            Vector((xr + half_w, y_foot_in, 0.000)),
            Vector((xr + half_w * 0.90, y_foot_out, 0.000)),
            Vector((xr - half_w * 0.90, y_foot_out, 0.000)),
        ])
        for k in range(n_arc + 1):
            th = math.pi * k / n_arc
            yb, zb = vault_outer_yz(th, inset=0.08)
            ny, nz = math.cos(th), math.sin(th)
            u_crown = math.sin(th)
            rad_h = 0.32 + 0.30 * (u_crown ** 1.2)
            yo = yb + ny * rad_h
            zo = min(TARGET_Z_MAX, zb + nz * (rad_h + 0.08 * (u_crown ** 2)))
            if k == n_arc // 2:
                zo = TARGET_Z_MAX
            secs.append([
                Vector((xr - half_w, yb, zb)),
                Vector((xr + half_w, yb, zb)),
                Vector((xr + half_w * 0.84, yo, zo)),
                Vector((xr - half_w * 0.84, yo, zo)),
            ])
        secs.append([
            Vector((xr - half_w, -y_foot_in, 0.000)),
            Vector((xr + half_w, -y_foot_in, 0.000)),
            Vector((xr + half_w * 0.90, -y_foot_out, 0.000)),
            Vector((xr - half_w * 0.90, -y_foot_out, 0.000)),
        ])
        sj.sweep(bm_rib, secs, loop=False, closed=True, cap=True)

        # Hex bolt bosses + subtle Direction B gold-MLI thermal splice gussets along rib shoulders
        for deg in (22, 42, 62, 82, 98, 118, 138, 158):
            th = math.radians(deg)
            yb, zb = vault_outer_yz(th, inset=0.08)
            ny, nz = math.cos(th), math.sin(th)
            u_crown = math.sin(th)
            rad_h = 0.32 + 0.30 * (u_crown ** 1.2) + 0.025
            n_vec = Vector((0.0, ny, nz)).normalized()
            q = n_vec.to_track_quat("Z", "X").to_matrix().to_4x4()
            for sgn_x in (-1.0, +1.0):
                bx = xr + sgn_x * (half_w * 0.50)
                by = yb + ny * rad_h
                bz = min(TARGET_Z_MAX - 0.01, zb + nz * (rad_h + 0.08 * (u_crown ** 2)))
                add_cylinder(bm_steel, (bx, by, bz), 0.055, 0.048, 0.05, segs=6, rot=q)
            if deg in (42, 138) and not is_end:
                # Recessed gold-MLI thermal expansion foil pocket on structural rib knee!
                add_box(bm_brass, (xr, yb + ny * (rad_h - 0.02), zb + nz * (rad_h - 0.02)), (half_w * 1.15, 0.16, 0.04), rot=q)

    # 2. Longitudinal Armor Brow Beams framing the regolith crown
    for side in (-1.0, +1.0):
        th_brow = math.radians(39.0) if side > 0 else math.radians(141.0)
        yb, zb = vault_outer_yz(th_brow, inset=0.0)
        add_box(bm_rib, (0.0, yb + side * 0.08, zb + 0.06), (VAULT_X_MAX - VAULT_X_MIN, 0.42, 0.28))

    # 3. 12 Propped-Open Hinged Armored Storm Visor Shutters over every Side Viewport Bay
    for side in (-1.0, +1.0):
        th_hinge = math.radians(38.0) if side > 0 else math.radians(142.0)
        y_h, z_h = vault_outer_yz(th_hinge, inset=-0.10)
        vis_depth = 1.32
        vis_pitch = math.radians(20.0)
        out_dir = Vector((0.0, side * math.cos(vis_pitch), -math.sin(vis_pitch)))
        up_dir = Vector((0.0, side * math.sin(vis_pitch), math.cos(vis_pitch)))
        for xc in SIDE_BAY_CENTERS_X:
            vw = SIDE_BAY_HALF_W * 2.0 + 0.14
            p_hinge = Vector((xc, y_h, z_h))
            p_mid = p_hinge + out_dir * (vis_depth * 0.50) + up_dir * 0.05
            rot_v = Matrix((
                (1.0, 0.0, 0.0, 0.0),
                (0.0, out_dir.y, up_dir.y, 0.0),
                (0.0, out_dir.z, up_dir.z, 0.0),
                (0.0, 0.0, 0.0, 1.0),
            ))
            add_box(bm_visor, p_mid, (vw, vis_depth, 0.095), rot=rot_v)
            add_box(bm_visor, p_mid + up_dir * 0.045, (vw - 0.24, vis_depth - 0.18, 0.045), rot=rot_v)
            add_box(bm_rib, p_hinge + out_dir * (vis_depth - 0.06) + up_dir * 0.04, (vw + 0.04, 0.12, 0.13), rot=rot_v)
            add_box(bm_rib, p_hinge + out_dir * (vis_depth * 0.50) - up_dir * 0.02, (0.09, vis_depth - 0.12, 0.06), rot=rot_v)
            for sgn_x in (-1.0, +1.0):
                px = xc + sgn_x * (vw * 0.46)
                add_box(bm_rib, Vector((px, y_h, z_h)) + out_dir * 0.08, (0.12, 0.22, 0.18), rot=rot_v)
                p_anc = Vector((px, y_h - side * 0.12, z_h + 0.42))
                p_att = Vector((px, y_h, z_h)) + out_dir * 0.72 + up_dir * 0.08
                add_tube_segment(bm_steel, p_anc, p_att, 0.036, segs=8)
                add_cylinder(bm_steel, Vector((px, y_h, z_h)), 0.052, 0.052, 0.18, segs=8,
                             rot=Matrix.Rotation(math.radians(90.0), 4, "Y"))
            add_box(bm_led, p_hinge + out_dir * 0.18 - up_dir * 0.04, (vw - 0.36, 0.08, 0.04), rot=rot_v)

    # 4. Grounded Perimeter Armored Plinth Curbs (exact Y_max = +7.000, cleanly symmetric for -X/+X collars!)
    # North full-length plinth curb (Y in [+6.15, +7.000], Z in [0.000, 0.40])
    add_box(bm_rib, (0.0, +6.575, 0.200), (28.00, 0.850, 0.400))
    # South plinth curb (West wing & East wing flanking the central EVA SAS ramp!)
    add_box(bm_rib, (-8.05, -6.48, 0.200), (11.90, 0.66, 0.400))
    add_box(bm_rib, (+8.05, -6.48, 0.200), (11.90, 0.66, 0.400))
    # Symmetric West (-X) & East (+X) lower bulkhead plinth curbs flanking the twin collar saddles
    for side_x in (-1.0, +1.0):
        add_box(bm_rib, (side_x * 13.78, +4.45, 0.200), (0.68, 4.40, 0.400))
        add_box(bm_rib, (side_x * 13.78, -4.45, 0.200), (0.68, 4.40, 0.400))

    # Heavy cylindrical insulated coolant manifold pipes (R = 0.22 m, Z = 0.62 m)
    # South-West & South-East runs flanking the central EVA SAS hood
    add_pipe_polyline(bm_steel, [
        Vector((-13.45, -5.65, 0.62)),
        Vector((-13.45, -6.54, 0.62)),
        Vector(( -2.18, -6.54, 0.62)),
        Vector(( -2.18, -5.65, 0.62)),
    ], radius=0.22, segs=12, elbow_r=0.36)
    add_pipe_polyline(bm_steel, [
        Vector(( +2.18, -5.65, 0.62)),
        Vector(( +2.18, -6.54, 0.62)),
        Vector((+13.45, -6.54, 0.62)),
        Vector((+13.45, -5.65, 0.62)),
    ], radius=0.22, segs=12, elbow_r=0.36)
    # North full-length coolant run
    add_pipe_polyline(bm_steel, [
        Vector((-13.45, +5.65, 0.62)),
        Vector((-13.45, +6.62, 0.62)),
        Vector((+13.45, +6.62, 0.62)),
        Vector((+13.45, +5.65, 0.62)),
    ], radius=0.22, segs=12, elbow_r=0.36)

    # Bolted pipe flange collars, ground saddle clamps & brass pressure isolation valves at rib piers
    rot_x = Matrix.Rotation(math.radians(90.0), 4, "Y")
    for xr in ARCH_RIB_XS:
        for side, yp in ((-1.0, -6.54), (+1.0, +6.62)):
            if side < 0 and abs(xr) < 2.2:
                continue
            add_cylinder(bm_rib, (xr, yp, 0.62), 0.30, 0.30, 0.36, segs=12, rot=rot_x)
            add_box(bm_rib, (xr, yp, 0.30), (0.38, 0.52, 0.60))
            if abs(xr) in (5.47, 9.02):
                add_cylinder(bm_brass, (xr, yp + side * 0.24, 0.62), 0.08, 0.08, 0.14, segs=8,
                             rot=Matrix.Rotation(math.radians(90.0), 4, "X"))

    # Recessed warm golden-amber linear plinth LED strips along every side bay
    for xc in SIDE_BAY_CENTERS_X:
        add_box(bm_led, (xc, -6.82, 0.22), (2.25, 0.05, 0.11))
        add_box(bm_led, (xc, +7.00 - 0.025, 0.22), (2.25, 0.05, 0.11))

    # Symmetric West (-X) & East (+X) recessed arched amber brow LED strips framing BOTH end arches!
    n_wled = 16
    for side_x in (-1.0, +1.0):
        for k in range(n_wled):
            a0 = math.radians(18.0 + 144.0 * (k / n_wled))
            a1 = math.radians(18.0 + 144.0 * ((k + 1) / n_wled))
            p0 = Vector((side_x * 13.70, 5.42 * math.cos(a0), 1.25 + 5.05 * math.sin(a0)))
            p1 = Vector((side_x * 13.70, 5.42 * math.cos(a1), 1.25 + 5.05 * math.sin(a1)))
            add_beam(bm_led, p0, p1, 0.06, 0.09, ref_axis=(1.0, 0.0, 0.0))

    for bm in (bm_rib, bm_steel, bm_visor, bm_brass, bm_led):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("external_armor_ribs", bm_rib, mats["armor_dark"], smooth=True, sharp_deg=36.0, uv_scale=0.5),
        hst.link_mesh("coolant_manifold_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=38.0, uv_scale=0.6),
        hst.link_mesh("storm_visor_shutters", bm_visor, mats["armor_hull"], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        hst.link_mesh("exterior_gold_mli_trim", bm_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=0.8),
        hst.link_mesh("exterior_amber_leds", bm_led, mats["led_amber"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Symmetric West (-X) & East (+X) Pressurized Docking Collars (#193 / #236)
# ---------------------------------------------------------------------------
def build_twin_docking_collars(mats):
    """Build exact synchronized cylindrical steel pressurized docking collars on BOTH -X and +X
    ends (|X| = 13.25 .. 15.000 m, Y = 0.0, Z_center = 2.500 m, Z_floor = 0.760 m)."""
    bm_dark = bmesh.new()
    bm_steel = bmesh.new()
    bm_led = bmesh.new()
    n_seg = 36

    def add_annular_ring_x(bm, xa: float, xb: float, r_in: float, r_out: float, z_clip_floor: float = None):
        x0, x1 = min(xa, xb), max(xa, xb)
        r0_in, r0_out, r1_in, r1_out = [], [], [], []
        for k in range(n_seg):
            a = math.tau * k / n_seg
            ca, sa = math.cos(a), math.sin(a)
            yi, zi = r_in * ca, COLLAR_Z_CENTER + r_in * sa
            yo, zo = r_out * ca, COLLAR_Z_CENTER + r_out * sa
            if z_clip_floor is not None:
                zi = max(z_clip_floor, zi)
                zo = max(0.0, zo)
            r0_in.append(bm.verts.new((x0, yi, zi)))
            r0_out.append(bm.verts.new((x0, yo, zo)))
            r1_in.append(bm.verts.new((x1, yi, zi)))
            r1_out.append(bm.verts.new((x1, yo, zo)))
        sj.connect(bm, r0_out, r1_out, loop=True)
        sj.connect(bm, r1_in, r0_in, loop=True)
        sj.connect(bm, r0_in, r0_out, loop=True)
        sj.connect(bm, r1_out, r1_in, loop=True)

    rot_x = Matrix.Rotation(math.radians(90.0), 4, "Y")
    dw = COLLAR_WALK_HALF_W * 2.0
    dh = DOOR_HEIGHT_M

    for sgn in (-1.0, +1.0):
        # 1. Inner pressurized walk-through bore liner (|X| = 13.20 .. 13.96 m, R_in = 1.66 m -> R_out = 2.13 m)
        add_annular_ring_x(bm_dark, sgn * (COLLAR_DOOR_X - 0.05), sgn * COLLAR_RING_FACE_X,
                           COLLAR_R_BORE, COLLAR_R_SLEEVE, z_clip_floor=FLOOR_Z)
        # 2. Outer receiving collar shroud (|X| = 13.91 .. 14.88 m, R_in = 2.04 m clears tube R_ext = 1.985 m!)
        add_annular_ring_x(bm_dark, sgn * (COLLAR_RING_FACE_X - 0.05), sgn * (TARGET_X_MAX - 0.12),
                           COLLAR_R_RECV, COLLAR_R_SLEEVE)
        # 3. Heavy bolted outer docking flange ring reaching |X| = 14.960 m (proud amber LEDs hit exact 15.000 m!)
        add_annular_ring_x(bm_dark, sgn * (TARGET_X_MAX - 0.34), sgn * (TARGET_X_MAX - 0.040),
                           COLLAR_R_RECV, COLLAR_R_FLANGE)
        # Mid structural collar clamping band
        add_annular_ring_x(bm_dark, sgn * (COLLAR_RING_FACE_X + 0.02), sgn * (COLLAR_RING_FACE_X + 0.34),
                           COLLAR_R_SLEEVE - 0.02, COLLAR_R_FLANGE - 0.04)

        # 4. 12 radial steel docking clamp lugs & gusset straps around flange perimeter
        for k in range(12):
            a = math.tau * k / 12.0 + math.radians(15.0)
            ca, sa = math.cos(a), math.sin(a)
            if COLLAR_Z_CENTER + (COLLAR_R_FLANGE - 0.08) * sa < 0.45:
                continue
            ly = (COLLAR_R_FLANGE - 0.08) * ca
            lz = COLLAR_Z_CENTER + (COLLAR_R_FLANGE - 0.08) * sa
            add_cylinder(bm_steel, (sgn * (TARGET_X_MAX - 0.036), ly, lz), 0.065, 0.058, 0.068, segs=6, rot=rot_x)
            gy = (COLLAR_R_SLEEVE + 0.05) * ca
            gz = COLLAR_Z_CENTER + (COLLAR_R_SLEEVE + 0.05) * sa
            n_rad = Vector((0.0, ca, sa)).normalized()
            t_tan = Vector((0.0, -sa, ca)).normalized()
            rot_g = Matrix((
                (1.0, 0.0, 0.0, 0.0),
                (0.0, t_tan.y, n_rad.y, 0.0),
                (0.0, t_tan.z, n_rad.z, 0.0),
                (0.0, 0.0, 0.0, 1.0),
            ))
            add_box(bm_steel, (sgn * (TARGET_X_MAX - 0.62), gy, gz), (0.95, 0.12, 0.14), rot=rot_g)

        # 5. Proud segmented warm amber LED docking ring strictly flush to exact |X| = 15.000 m!
        #    Pass ref_axis=(1,0,0) -> v is radial (thick_w=0.105), w is along X (thick_h=0.040 -> 14.980+0.020=15.000!)
        for k in range(10):
            a0 = math.radians(-52.0 + 29.0 * k)
            a1 = a0 + math.radians(20.0)
            if COLLAR_Z_CENTER + 2.15 * math.sin(0.5 * (a0 + a1)) < 0.74:
                continue
            p0 = Vector((sgn * (TARGET_X_MAX - 0.020), 2.15 * math.cos(a0), COLLAR_Z_CENTER + 2.15 * math.sin(a0)))
            p1 = Vector((sgn * (TARGET_X_MAX - 0.020), 2.15 * math.cos(a1), COLLAR_Z_CENTER + 2.15 * math.sin(a1)))
            add_beam(bm_led, p0, p1, 0.105, 0.040, ref_axis=(1.0, 0.0, 0.0))

        # 6. Grounded heavy armored saddle pedestal beneath collar (Z = 0.000 .. 0.760 m -> ZERO floating!)
        add_box(bm_dark, (sgn * 14.22, 0.0, 0.380), (1.42, 3.10, 0.760))
        add_box(bm_dark, (sgn * 14.22, 0.0, 0.110), (1.50, 3.60, 0.220))
        for side_y in (-1.0, +1.0):
            add_box(bm_led, (sgn * 14.22, side_y * 1.56, 0.42), (0.95, 0.05, 0.09))

        # 7. Interior recessed steel doorframe, bulkhead stiffeners & sliding track at X = +-13.250 m
        dx_door = sgn * COLLAR_DOOR_X
        add_box(bm_dark, (dx_door, -COLLAR_WALK_HALF_W - 0.12, FLOOR_Z + 0.5 * dh), (0.28, 0.24, dh + 0.12))
        add_box(bm_dark, (dx_door, +COLLAR_WALK_HALF_W + 0.12, FLOOR_Z + 0.5 * dh), (0.28, 0.24, dh + 0.12))
        add_box(bm_dark, (dx_door, 0.0, FLOOR_Z + dh + 0.12), (0.30, dw + 0.48, 0.24))
        add_box(bm_steel, (dx_door - sgn * 0.11, +1.12, FLOOR_Z + dh + 0.06), (0.09, 4.65, 0.08))
        for side_y in (-1.0, +1.0):
            add_box(bm_dark, (dx_door - sgn * 0.08, side_y * 2.55, 2.85), (0.24, 0.22, 4.20))
        add_box(bm_led, (dx_door - sgn * 0.14, 0.0, FLOOR_Z + dh + 0.26), (0.06, 1.45, 0.09))

    for bm in (bm_dark, bm_steel, bm_led):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("docking_collars_twin", bm_dark, mats["armor_dark"], smooth=True, sharp_deg=36.0, uv_scale=0.6),
        hst.link_mesh("docking_collars_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("docking_collars_leds", bm_led, mats["led_amber"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 5: TRUE 2-Door Pressurized EVA Airlock Chamber (SAS) & Walkable Ramp (-Y)
# ---------------------------------------------------------------------------
def build_front_2door_sas_and_ramp(mats):
    """Build hero Direction B enclosed 2-door pressurized EVA & Botanical Decon SAS chamber:
      - Exterior ramp (Y=-7.000..-5.050) + chevron hazard arch + beacon
      - Outer vacuum portal (`airlock_outer` at Y=-4.750)
      - Enclosed 2.55 m deep SAS vestibule (X in [-1.80, +1.80], Y in [-4.75, -2.20], Z in [0.76, 3.72])
        with grated steel dust-trap floor, twin EVA suit lockers, stainless O2/N2 tanks, brass
        equalization manifold, cyan cycle telemetry screen, overhead octagonal air-shower ring
      - Inner glazed sliding pressure portal (`airlock_inner` at Y=-2.200) + clear sidelights!
    """
    bm_dark = bmesh.new()
    bm_white = bmesh.new()
    bm_yel = bmesh.new()
    bm_blk = bmesh.new()
    bm_led = bmesh.new()
    bm_cyan = bmesh.new()
    bm_steel = bmesh.new()
    bm_brass = bmesh.new()
    bm_scr = bmesh.new()
    bm_srv = bmesh.new()

    y_out = SAS_OUTER_DOOR_Y          # -4.750 m
    y_in = SAS_INNER_DOOR_Y           # -2.200 m
    y_mid = 0.5 * (y_out + y_in)      # -3.475 m
    sas_len = y_in - y_out            # 2.550 m clear SAS depth!
    dw = SAS_DOOR_HALF_W              # 0.950 m -> 1.90 m clear width
    dh = DOOR_HEIGHT_M                # 2.300 m clear height

    # 1. Outer Vacuum Portal Frame, Exterior Alcove Cheek Liners & Hinge Knuckles (Y = -6.62 .. -4.75 m)
    y_face = y_out - 0.16
    add_box(bm_dark, (-dw - 0.22, y_face, FLOOR_Z + 0.5 * dh), (0.44, 0.36, dh + 0.16))
    add_box(bm_dark, (+dw + 0.22, y_face, FLOOR_Z + 0.5 * dh), (0.44, 0.36, dh + 0.16))
    add_box(bm_dark, (0.0, y_face, FLOOR_Z + dh + 0.18), (dw * 2.0 + 0.88, 0.38, 0.36))
    for sgn in (-1.0, +1.0):
        add_box(bm_dark, (sgn * 1.46, -5.68, 1.92), (0.42, 1.92, 3.84))
    add_box(bm_dark, (0.0, -5.68, 3.64), (3.34, 1.92, 0.38))
    # Twin heavy machined titanium external hinge knuckles on left (-X) outer jamb
    for zh in (FLOOR_Z + 0.52, FLOOR_Z + 1.72):
        add_box(bm_steel, (-dw - 0.10, y_face - 0.20, zh), (0.24, 0.14, 0.24))
        add_cylinder(bm_steel, (-dw + 0.01, y_face - 0.22, zh), 0.055, 0.055, 0.28, segs=10)

    # 2. Crisp Direction B Yellow/Black Hazard Chevrons (Outer Hood + Inner Outer-Door Seal!)
    stripe_h = 0.24
    n_side = int(round(dh / stripe_h))
    for k in range(n_side):
        zc = FLOOR_Z + (k + 0.5) * (dh / n_side)
        bm_t = bm_yel if (k % 2 == 0) else bm_blk
        for sgn in (-1.0, +1.0):
            add_box(bm_t, (sgn * (dw + 0.16), y_face - 0.19, zc), (0.24, 0.06, (dh / n_side) - 0.01))
    n_top = 10
    top_span = dw * 2.0 + 0.56
    for k in range(n_top):
        xc = -0.5 * top_span + (k + 0.5) * (top_span / n_top)
        bm_t = bm_yel if (k % 2 == 0) else bm_blk
        add_box(bm_t, (xc, y_face - 0.19, FLOOR_Z + dh + 0.16), ((top_span / n_top) - 0.01, 0.06, 0.24))
    # Bold outer vestibule hazard arch trim at Y = -6.66 m (visible from 100 m!)
    for k in range(11):
        zc = 0.52 + (k + 0.5) * 0.28
        bm_t = bm_yel if (k % 2 == 0) else bm_blk
        for sgn in (-1.0, +1.0):
            add_box(bm_t, (sgn * 1.66, -6.66, zc), (0.22, 0.07, 0.26))
    for k in range(12):
        xc = -1.75 + (k + 0.5) * (3.50 / 12.0)
        bm_t = bm_yel if (k % 2 == 0) else bm_blk
        add_box(bm_t, (xc, -6.66, 3.68), ((3.50 / 12.0) - 0.01, 0.07, 0.22))
    # Flanking Vertical Warm Amber Airlock Status Bars + Proud Top Rotating Beacon Dome!
    for sgn in (-1.0, +1.0):
        add_box(bm_dark, (sgn * 1.94, -6.62, 1.98), (0.22, 0.16, 1.82))
        add_box(bm_led,  (sgn * 1.94, -6.71, 1.98), (0.11, 0.05, 1.62))
    add_cylinder(bm_dark, (0.0, -6.42, 4.24), 0.22, 0.18, 0.16, segs=12)
    add_cylinder(bm_led,  (0.0, -6.42, 4.46), 0.15, 0.12, 0.30, segs=12)
    add_cylinder(bm_dark, (0.0, -6.42, 4.63), 0.13, 0.07, 0.06, segs=12)

    # 3. ENCLOSED PRESSURIZED EVA & BOTANICAL DECON SAS CHAMBER (X in [-1.80, +1.80], Y in [-4.75, -2.20])
    #    Built from closed solid watertight walls & ceiling slab so DX12 normals are 100% inward & bright!
    wall_t = 0.24
    # West & East enclosed SAS pressure walls (white composite interior / dark titanium outer armor)
    for sgn in (-1.0, +1.0):
        add_box(bm_white, (sgn * (SAS_HALF_W_IN + 0.06), y_mid, FLOOR_Z + 0.5 * (SAS_CEIL_Z - FLOOR_Z)),
                (0.12, sas_len + 0.24, SAS_CEIL_Z - FLOOR_Z))
        add_box(bm_dark,  (sgn * (SAS_HALF_W_IN + 0.22), y_mid, FLOOR_Z + 0.5 * (SAS_CEIL_Z - FLOOR_Z) + 0.08),
                (0.20, sas_len + 0.42, SAS_CEIL_Z - FLOOR_Z + 0.18))
    # Enclosed SAS ceiling roof deck (white interior ceiling at Z = SAS_CEIL_Z = 3.72 m + dark armored cap!)
    # The white slab spans EXACTLY the clear interior footprint (X in [-1.80, +1.80], Y in [-4.75, -2.29]) so
    # no ceiling texel is buried inside the walls, bulkhead header or outer hood (clean UV1 AO/LampGI).
    y_ceil0, y_ceil1 = y_out, y_in - 0.09
    add_box(bm_white, (0.0, 0.5 * (y_ceil0 + y_ceil1), SAS_CEIL_Z + 0.08), (SAS_HALF_W_IN * 2.0, y_ceil1 - y_ceil0, 0.16))
    add_box(bm_dark,  (0.0, y_mid, SAS_CEIL_Z + 0.26), (SAS_HALF_W_IN * 2.0 + 0.64, sas_len + 0.50, 0.20))
    # Outer white header closing the SAS above the outer vacuum portal frame (Z = 3.42 .. 3.88 m)
    z_oh0 = FLOOR_Z + dh + 0.36
    add_box(bm_white, (0.0, y_out - 0.05, 0.5 * (z_oh0 + SAS_CEIL_Z + 0.16)), (SAS_HALF_W_IN * 2.0, 0.10, SAS_CEIL_Z + 0.16 - z_oh0))

    # Inner North SAS Partition Bulkhead (Y = SAS_INNER_DOOR_Y = -2.200 m) framing `airlock_inner` + glazed sidelights!
    # Header above `airlock_inner` doorway (Z = FLOOR_Z + dh .. SAS_CEIL_Z)
    add_box(bm_white, (0.0, y_in, 0.5 * (FLOOR_Z + dh + SAS_CEIL_Z + 0.16)), (SAS_HALF_W_IN * 2.0 + 0.24, 0.18, SAS_CEIL_Z + 0.16 - (FLOOR_Z + dh)))
    # Lower knee walls under the two clear observation sidelights (X in [-1.80, -0.95] & [+0.95, +1.80], Z = 0.76..1.66)
    for sgn in (-1.0, +1.0):
        xc_s = sgn * (0.5 * (dw + SAS_HALF_W_IN))
        w_s = SAS_HALF_W_IN - dw
        add_box(bm_white, (xc_s, y_in, FLOOR_Z + 0.45), (w_s, 0.18, 0.90))
        # Dark-steel vertical door jamb & outer frame post around observation sidelight
        add_box(bm_dark, (sgn * (dw + 0.06), y_in, FLOOR_Z + 0.5 * dh), (0.12, 0.24, dh + 0.08))
        add_box(bm_dark, (sgn * (SAS_HALF_W_IN - 0.05), y_in, FLOOR_Z + 0.5 * dh), (0.10, 0.24, dh + 0.08))
        add_box(bm_dark, (xc_s, y_in, FLOOR_Z + 0.92), (w_s, 0.22, 0.08))
        add_box(bm_dark, (xc_s, y_in, FLOOR_Z + dh + 0.04), (w_s, 0.22, 0.10))
    # Overhead steel sliding track rail for `airlock_inner` extending +X cleanly into pocket
    add_box(bm_steel, (+0.95, y_in + 0.11, FLOOR_Z + dh + 0.06), (3.85, 0.08, 0.08))
    # Subtle inner airlock portal cyan/amber interlock strip over `airlock_inner` on BOTH sides
    add_box(bm_cyan, (0.0, y_in - 0.11, FLOOR_Z + dh + 0.24), (1.75, 0.04, 0.07))
    add_box(bm_led,  (0.0, y_in + 0.11, FLOOR_Z + dh + 0.24), (1.75, 0.04, 0.07))

    # 4. SHOWCASE EVA & BOTANICAL DECON SAS INTERIOR EQUIPMENT!
    # (a) Recessed Steel Dust-Trap Floor Grating (`X in [-1.08, +1.08], Y in [-4.35, -2.55]`, Z = 0.764 m flush!)
    add_box(bm_dark, (0.0, y_mid, FLOOR_Z + 0.002), (2.20, 1.84, 0.004))
    for k_g in range(13):
        yg = -4.32 + 1.76 * (k_g / 12.0)
        add_box(bm_steel, (0.0, yg, FLOOR_Z + 0.006), (2.12, 0.045, 0.008))
    for sgn_x in (-1.0, +1.0):
        add_box(bm_steel, (sgn_x * 1.08, y_mid, FLOOR_Z + 0.007), (0.06, 1.84, 0.010))

    # (b) East SAS Wall (`X = +1.36 .. +1.76 m`): Twin Recessed Armored EVA Suit Lockers!
    for y_lk in (-3.92, -3.02):
        add_box(bm_dark,  (+1.56, y_lk, FLOOR_Z + 1.06), (0.42, 0.80, 2.12))
        add_box(bm_white, (+1.38, y_lk, FLOOR_Z + 1.06), (0.04, 0.68, 1.94))  # Recessed locker back/interior contrast
        add_box(bm_steel, (+1.48, y_lk, FLOOR_Z + 1.74), (0.28, 0.68, 0.04))  # Helmet shelf
        add_box(bm_steel, (+1.48, y_lk, FLOOR_Z + 0.36), (0.28, 0.68, 0.04))  # Boot tray
        add_tube_segment(bm_steel, Vector((+1.46, y_lk - 0.28, FLOOR_Z + 1.56)),
                         Vector((+1.46, y_lk + 0.28, FLOOR_Z + 1.56)), 0.016, segs=6)  # Suit hanger bar
        add_box(bm_led,   (+1.46, y_lk, FLOOR_Z + 2.04), (0.06, 0.56, 0.03))  # Warm locker cubby strip

    # (c) West SAS Wall (`X = -1.76 .. -1.36 m`): O2/N2 Pressure Equalization Manifold & Cyan Cycle Telemetry Panel!
    for y_cy in (-4.05, -3.65):
        add_dished_tank(bm_steel, -1.56, y_cy, FLOOR_Z + 0.14, FLOOR_Z + 1.62, 0.14, segs=12)
        add_cylinder(bm_brass, (-1.56, y_cy, FLOOR_Z + 1.68), 0.05, 0.04, 0.10, segs=8)
    add_pipe_polyline(bm_brass, [
        Vector((-1.56, -4.05, FLOOR_Z + 1.70)),
        Vector((-1.56, -4.05, FLOOR_Z + 1.95)),
        Vector((-1.56, -3.65, FLOOR_Z + 1.95)),
        Vector((-1.56, -3.65, FLOOR_Z + 1.70)),
    ], radius=0.026, segs=6, elbow_r=0.06)
    # Recessed Pressure Cycle & Botanical Decon Control Panel (`Y = -3.00 m`, facing `+X` into SAS!)
    add_box(bm_dark, (-1.62, -2.98, FLOOR_Z + 1.32), (0.26, 0.72, 1.04))
    add_uv_quad(
        bm_scr,
        Vector((-1.48, -3.26, FLOOR_Z + 1.34)),
        Vector((-1.48, -2.70, FLOOR_Z + 1.34)),
        Vector((-1.48, -2.70, FLOOR_Z + 1.74)),
        Vector((-1.48, -3.26, FLOOR_Z + 1.74)),
    )
    add_uv_quad(
        bm_srv,
        Vector((-1.48, -3.24, FLOOR_Z + 0.88)),
        Vector((-1.48, -2.72, FLOOR_Z + 0.88)),
        Vector((-1.48, -2.72, FLOOR_Z + 1.28)),
        Vector((-1.48, -3.24, FLOOR_Z + 1.28)),
    )

    # (d) Overhead Octagonal Air-Shower & Botanical Decon Mist Ring (`Z = 3.34 m`, headroom = 2.54 m!)
    r_sh = 1.05
    n_sh = 8
    for k in range(n_sh):
        a0, a1 = math.tau * k / n_sh, math.tau * (k + 1) / n_sh
        p0 = Vector((r_sh * math.cos(a0), y_mid + r_sh * math.sin(a0), 3.42))
        p1 = Vector((r_sh * math.cos(a1), y_mid + r_sh * math.sin(a1), 3.42))
        add_beam(bm_steel, p0, p1, 0.08, 0.08)
        add_beam(bm_cyan,  p0 - Z_AXIS * 0.05, p1 - Z_AXIS * 0.05, 0.05, 0.03)
        add_cylinder(bm_brass, p0 - Z_AXIS * 0.08, 0.025, 0.015, 0.06, segs=6)

    # 5. Grounded Armored Exterior EVA Ramp Side Curbs, Handrails & Traction Cleats (`Y = -7.000 -> -5.050 m`)
    y0, y1 = SAS_RAMP_Y0, SAS_LANDING_Y0
    z0, z1 = 0.000, FLOOR_Z
    for sgn in (-1.0, +1.0):
        x_in, x_out = sgn * 1.22, sgn * 1.46
        pts_yz = [
            (y0, 0.000), (y1 + 0.28, 0.000),
            (y1 + 0.28, z1 + 0.14), (y1, z1 + 0.14), (y0, z0 + 0.14),
        ]
        xa, xb = min(x_in, x_out), max(x_in, x_out)
        v0 = [bm_dark.verts.new((xa, y, z)) for y, z in pts_yz]
        v1 = [bm_dark.verts.new((xb, y, z)) for y, z in pts_yz]
        n = len(pts_yz)
        for i in range(n):
            j = (i + 1) % n
            bm_dark.faces.new((v0[i], v0[j], v1[j], v1[i]))
        bm_dark.faces.new(list(reversed(v0)))
        bm_dark.faces.new(v1)
        add_beam(bm_led, Vector((x_in - sgn * 0.01, y0 + 0.12, z0 + 0.08)),
                 Vector((x_in - sgn * 0.01, y1 - 0.05, z1 + 0.08)), 0.04, 0.05)
        p_r0 = Vector((0.5 * (xa + xb), y0 + 0.10, z0 + 0.94))
        p_r1 = Vector((0.5 * (xa + xb), y1 + 0.10, z1 + 0.94))
        add_tube_segment(bm_steel, p_r0, p_r1, 0.026, segs=8)
        for t_p in (0.08, 0.50, 0.95):
            yp = y0 + (y1 - y0) * t_p
            zp = z0 + (z1 - z0) * t_p
            add_tube_segment(bm_steel, Vector((0.5 * (xa + xb), yp, zp + 0.12)),
                             Vector((0.5 * (xa + xb), yp, zp + 0.94)), 0.022, segs=6)
    for k_t in range(1, 7):
        frac = k_t / 7.0
        yt = y0 + (y1 - y0) * frac
        zt = 0.020 + (FLOOR_Z - 0.020) * frac + 0.008
        add_box(bm_steel, (0.0, yt, zt), (2.24, 0.045, 0.014))

    for bm in (bm_dark, bm_white, bm_yel, bm_blk, bm_led, bm_cyan, bm_steel, bm_brass, bm_scr, bm_srv):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("sas_armor_frame", bm_dark, mats["armor_dark"], smooth=True, sharp_deg=36.0, uv_scale=0.8),
        hst.link_mesh("sas_interior_liner", bm_white, mats["interior_white"], smooth=True, sharp_deg=36.0, uv_scale=0.5),
        hst.link_mesh("airlock_hazard_yellow", bm_yel, mats["hazard_yellow"], smooth=False, uv_scale=1.0),
        hst.link_mesh("airlock_hazard_black", bm_blk, mats["hazard_black"], smooth=False, uv_scale=1.0),
        hst.link_mesh("airlock_beacon_leds", bm_led, mats["led_amber"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_interlock_cyan_leds", bm_cyan, mats["led_cyan"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_equipment_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("sas_manifold_brass", bm_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("sas_telemetry_screen", bm_scr, mats["screen"], smooth=False, uv_scale=1.0, auto_uv=False),
        hst.link_mesh("sas_service_panel", bm_srv, mats["service"], smooth=False, uv_scale=1.0, auto_uv=False),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Strictly Planar Multi-Pane Viewport Glazing & 4 Interactive CITYDOR1 Doors
# ---------------------------------------------------------------------------
def build_armored_door_bms(p0: Vector, p1: Vector, z_bot: float, z_top: float, out_n: Vector,
                           track_offset: float = 0.0, has_wheel: bool = True, glazed_ratio: float = 0.44):
    """Build world-space bmeshes (bm_armor, bm_steel, bm_glass, bm_yellow) for a Direction B
    armored lunar pressure bulkhead door or sleek glazed inner SAS pressure door."""
    bm_ar, bm_st, bm_gl, bm_yl = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()

    chord = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
    width = chord.length
    u = chord.normalized()
    n = Vector((out_n.x, out_n.y, 0.0)).normalized()
    h = z_top - z_bot
    thick = 0.090 if has_wheel else 0.068

    c0 = Vector((p0.x, p0.y, z_bot)) + n * track_offset
    c_mid = c0 + u * (0.5 * width)
    rot_d = Matrix((
        (u.x, n.x, 0.0, 0.0),
        (u.y, n.y, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))

    vp_w = min(width - 0.34, width * glazed_ratio)
    vp_z0 = h * (0.56 if has_wheel else 0.36)
    vp_z1 = h * (0.86 if has_wheel else 0.90)

    add_box(bm_ar, c_mid + Z_AXIS * (0.01 + 0.5 * (vp_z0 - 0.01)), (width - 0.02, thick, vp_z0 - 0.01), rot=rot_d)
    add_box(bm_ar, c_mid + Z_AXIS * (vp_z1 + 0.5 * (h - 0.01 - vp_z1)), (width - 0.02, thick, h - 0.01 - vp_z1), rot=rot_d)
    cheek_w = 0.5 * (width - 0.02 - vp_w)
    for sgn in (-1.0, +1.0):
        add_box(bm_ar, c_mid + u * (sgn * (0.5 * vp_w + 0.5 * cheek_w)) + Z_AXIS * (0.5 * (vp_z0 + vp_z1)),
                (cheek_w, thick, vp_z1 - vp_z0 + 0.01), rot=rot_d)
    for sgn_n in (-1.0, +1.0):
        off = n * (sgn_n * (0.5 * thick + 0.014))
        add_box(bm_st, c_mid + off + Z_AXIS * (vp_z0 - 0.02), (vp_w + 0.08, 0.028, 0.045), rot=rot_d)
        add_box(bm_st, c_mid + off + Z_AXIS * (vp_z1 + 0.02), (vp_w + 0.08, 0.028, 0.045), rot=rot_d)
        for sgn_u in (-1.0, +1.0):
            add_box(bm_st, c_mid + u * (sgn_u * (0.5 * vp_w + 0.02)) + off + Z_AXIS * (0.5 * (vp_z0 + vp_z1)),
                    (0.045, 0.028, vp_z1 - vp_z0 + 0.04), rot=rot_d)
        add_box(bm_yl, c_mid + off + Z_AXIS * 0.22, (width - 0.24, 0.012, 0.085), rot=rot_d)

        if has_wheel:
            wc = c_mid + n * (sgn_n * (0.5 * thick + 0.048)) + Z_AXIS * (h * 0.40)
            q_n = (n * sgn_n).to_track_quat("Z", "X").to_matrix().to_4x4()
            add_cylinder(bm_st, wc - n * (sgn_n * 0.02), 0.065, 0.055, 0.06, segs=10, rot=q_n)
            r_wh = 0.23
            for k in range(12):
                a0, a1 = math.tau * k / 12.0, math.tau * (k + 1) / 12.0
                pa = wc + u * (r_wh * math.cos(a0)) + Z_AXIS * (r_wh * math.sin(a0))
                pb = wc + u * (r_wh * math.cos(a1)) + Z_AXIS * (r_wh * math.sin(a1))
                add_tube_segment(bm_st, pa, pb, 0.018, segs=6)
            for k in range(4):
                a = math.radians(45.0 + 90.0 * k)
                pb = wc + u * (r_wh * math.cos(a)) + Z_AXIS * (r_wh * math.sin(a))
                add_tube_segment(bm_st, wc, pb, 0.014, segs=6)

        hp = c0 + u * 0.24 + n * (sgn_n * (0.5 * thick + 0.048)) + Z_AXIS * DOOR_HANDLE_H
        add_tube_segment(bm_st, hp - Z_AXIS * 0.24, hp + Z_AXIS * 0.24, 0.018, segs=8)
        for dz in (-0.18, +0.18):
            add_tube_segment(bm_st, hp - n * (sgn_n * 0.048) + Z_AXIS * dz, hp + Z_AXIS * dz, 0.013, segs=6)

    # Strictly planar glass pane (`arch_glass`, 0.0000 mm warp!)
    g0 = c_mid - u * (0.5 * vp_w - 0.005)
    g1 = c_mid + u * (0.5 * vp_w - 0.005)
    bm_gl.faces.new((
        bm_gl.verts.new(g0 + Z_AXIS * (vp_z0 - 0.005)),
        bm_gl.verts.new(g1 + Z_AXIS * (vp_z0 - 0.005)),
        bm_gl.verts.new(g1 + Z_AXIS * (vp_z1 + 0.005)),
        bm_gl.verts.new(g0 + Z_AXIS * (vp_z1 + 0.005)),
    ))

    for bm in (bm_ar, bm_st, bm_gl, bm_yl):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm_ar, bm_st, bm_gl, bm_yl


def build_glazing_and_doors(mats, out_dir: Path):
    bm_fr = bmesh.new()
    bm_gl = bmesh.new()
    bm_st = bmesh.new()
    door_records = []

    # 1. 12 Side Recessed Multi-Pane Armored Viewports (6 on -Y, 6 on +Y, strictly planar -> 0.0000 mm warp!)
    z_sill, z_mid, z_top = 1.34, 2.84, 4.34
    for side in (-1.0, +1.0):
        y_sill = side * vault_y_at_z(z_sill, inset=0.22)
        y_mid = side * vault_y_at_z(z_mid, inset=0.22)
        y_top = side * vault_y_at_z(z_top, inset=0.22)
        for xc in SIDE_BAY_CENTERS_X:
            xa, xb = xc - SIDE_BAY_HALF_W + 0.04, xc + SIDE_BAY_HALF_W - 0.04
            xm = xc
            for zv, yv, th_z in ((z_sill, y_sill, 0.14), (z_mid, y_mid, 0.10), (z_top, y_top, 0.14)):
                add_box(bm_fr, (xc, yv, zv), (xb - xa + 0.16, 0.36, th_z))
            for xm_v, w_m in ((xa, 0.14), (xm, 0.09), (xb, 0.14)):
                add_beam(bm_fr, Vector((xm_v, y_sill, z_sill)), Vector((xm_v, y_mid, z_mid)), 0.34, w_m)
                add_beam(bm_fr, Vector((xm_v, y_mid, z_mid)), Vector((xm_v, y_top, z_top)), 0.34, w_m)
            for x0_p, x1_p in ((xa + 0.04, xm - 0.03), (xm + 0.03, xb - 0.04)):
                for (za, ya), (zb, yb) in (((z_sill + 0.05, y_sill), (z_mid - 0.04, y_mid)),
                                           ((z_mid + 0.04, y_mid), (z_top - 0.05, y_top))):
                    p0, p1 = Vector((x0_p, ya, za)), Vector((x1_p, ya, za))
                    p2, p3 = Vector((x1_p, yb, zb)), Vector((x0_p, yb, zb))
                    bm_gl.faces.new([bm_gl.verts.new(p) for p in ((p0, p1, p2, p3) if side < 0 else (p1, p0, p3, p2))])

    # 2. Symmetric West (-X) & East (+X) Upper Arched Panoramic Skylight Transoms above BOTH Collars!
    #    Every pane sits strictly in X = +-13.42 m -> 0.0000 mm warp!
    ty_cols = [-3.12, -1.56, 0.00, +1.56, +3.12]
    z_tr_sill = 4.94
    for side_x in (-1.0, +1.0):
        xe = side_x * (VAULT_X_MAX - 0.23)
        add_box(bm_fr, (xe, 0.0, z_tr_sill), (0.30, 6.40, 0.12))
        for ym in ty_cols:
            z_hi = min(6.22, vault_z_at_y(ym, inset=VAULT_WALL_T + 0.16))
            if z_hi > z_tr_sill + 0.08:
                add_box(bm_fr, (xe, ym, 0.5 * (z_tr_sill + z_hi)), (0.28, 0.10, z_hi - z_tr_sill))
        n_ta = 16
        for k in range(n_ta):
            ya = -3.12 + 6.24 * (k / n_ta)
            yb = -3.12 + 6.24 * ((k + 1) / n_ta)
            za = min(6.22, vault_z_at_y(ya, inset=VAULT_WALL_T + 0.16))
            zb = min(6.22, vault_z_at_y(yb, inset=VAULT_WALL_T + 0.16))
            add_beam(bm_fr, Vector((xe, ya, za)), Vector((xe, yb, zb)), 0.14, 0.30, ref_axis=(1.0, 0.0, 0.0))
        for ya, yb in zip(ty_cols, ty_cols[1:]):
            za = min(6.20, vault_z_at_y(ya + 0.02, inset=VAULT_WALL_T + 0.16)) - 0.02
            zb = min(6.20, vault_z_at_y(yb - 0.02, inset=VAULT_WALL_T + 0.16)) - 0.02
            if za > z_tr_sill + 0.06 and zb > z_tr_sill + 0.06:
                pts = [(xe, ya + 0.02, z_tr_sill + 0.02), (xe, yb - 0.02, z_tr_sill + 0.02),
                       (xe, yb - 0.02, zb), (xe, ya + 0.02, za)]
                bm_gl.faces.new([bm_gl.verts.new(p) for p in (pts if side_x < 0 else reversed(pts))])

    # 3. Clear Planar Observation Sidelights on Inner SAS Bulkhead (`Y = SAS_INNER_DOOR_Y = -2.200 m`)
    for sgn in (-1.0, +1.0):
        xa = sgn * (SAS_DOOR_HALF_W + 0.12)
        xb = sgn * (SAS_HALF_W_IN - 0.10)
        x0_s, x1_s = min(xa, xb), max(xa, xb)
        bm_gl.faces.new((
            bm_gl.verts.new((x0_s, SAS_INNER_DOOR_Y, FLOOR_Z + 0.96)),
            bm_gl.verts.new((x1_s, SAS_INNER_DOOR_Y, FLOOR_Z + 0.96)),
            bm_gl.verts.new((x1_s, SAS_INNER_DOOR_Y, FLOOR_Z + DOOR_HEIGHT_M)),
            bm_gl.verts.new((x0_s, SAS_INNER_DOOR_Y, FLOOR_Z + DOOR_HEIGHT_M)),
        ))

    # 4. Export ALL 4 Interactive CITYDOR1 Pressure Doors via interactive_doors.py!
    def register_door(door_id: str, kind: str, p0: Vector, p1: Vector, out_n: Vector,
                      slide_vec: Vector, swing_deg: float, track_offset: float,
                      has_wheel: bool, glazed_ratio: float, sky_vis: float, warm_lamp: float):
        bm_ar, bm_ds, bm_dg, bm_yl = build_armored_door_bms(
            p0, p1, FLOOR_Z, FLOOR_Z + DOOR_HEIGHT_M - 0.02, out_n,
            track_offset=track_offset, has_wheel=has_wheel, glazed_ratio=glazed_ratio,
        )
        piv = Vector((p0.x, p0.y, FLOOR_Z))
        u_bay = (p1 - p0).normalized()
        yaw_bay = math.atan2(u_bay.y, u_bay.x)
        glb, sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("armor",  bm_ar, mats["armor_hull"],    True,  36.0, 0.8),
                ("steel",  bm_ds, mats["steel"],         True,  35.0, 1.0),
                ("glass",  bm_dg, mats["glass"],         False, 35.0, 0.5),
                ("hazard", bm_yl, mats["hazard_yellow"], False, 35.0, 1.0),
            ],
            pivot=piv, closed_yaw_rad=yaw_bay, link_mesh_fn=hst.link_mesh,
        )
        door_records.append({
            "id": door_id,
            "glb": str(glb),
            "glb_sha256": sha,
            "kind": kind,
            "initial_open": False,
            "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "closed_yaw_deg": round(math.degrees(yaw_bay), 3),
            "swing_deg": round(float(swing_deg), 3),
            "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
            "z_range": [round(FLOOR_Z, 3), round(FLOOR_Z + DOOR_HEIGHT_M - 0.02, 3)],
            "interact_radius": 2.9,
            "sky_vis": sky_vis,
            "warm_lamp": warm_lamp,
            "ao": 0.88,
        })
        mid = 0.5 * (p0 + p1)
        chord_len = (p1 - p0).length
        rot_t = Matrix.Rotation(yaw_bay, 4, "Z")
        add_box(bm_st, Vector((mid.x, mid.y, FLOOR_Z + 0.005)), (chord_len, 0.22, 0.010), rot=rot_t)

    # Door #1: `collar_west_door` (West -X pressurized docking collar sliding blast door to lunar_biodome!)
    cw_p0 = Vector((-COLLAR_DOOR_X, -COLLAR_WALK_HALF_W + 0.02, 0.0))
    cw_p1 = Vector((-COLLAR_DOOR_X, +COLLAR_WALK_HALF_W - 0.02, 0.0))
    register_door(
        "collar_west_door", "sliding", cw_p0, cw_p1,
        out_n=Vector((-1.0, 0.0, 0.0)), slide_vec=Vector((0.0, +2.22, 0.0)), swing_deg=0.0,
        track_offset=-0.10, has_wheel=True, glazed_ratio=0.44, sky_vis=0.35, warm_lamp=1.20,
    )

    # Door #2: `collar_east_door` (East +X pressurized docking collar sliding blast door to lunar_hab_tower!)
    ce_p0 = Vector((+COLLAR_DOOR_X, -COLLAR_WALK_HALF_W + 0.02, 0.0))
    ce_p1 = Vector((+COLLAR_DOOR_X, +COLLAR_WALK_HALF_W - 0.02, 0.0))
    register_door(
        "collar_east_door", "sliding", ce_p0, ce_p1,
        out_n=Vector((+1.0, 0.0, 0.0)), slide_vec=Vector((0.0, +2.22, 0.0)), swing_deg=0.0,
        track_offset=-0.10, has_wheel=True, glazed_ratio=0.44, sky_vis=0.35, warm_lamp=1.20,
    )

    # Door #3: `airlock_outer` (Front -Y exterior vacuum spoked-wheel hatch entering the 2-door SAS!)
    ao_p0 = Vector((-SAS_DOOR_HALF_W, SAS_OUTER_DOOR_Y, 0.0))
    ao_p1 = Vector((+SAS_DOOR_HALF_W, SAS_OUTER_DOOR_Y, 0.0))
    register_door(
        "airlock_outer", "hinged", ao_p0, ao_p1,
        out_n=Vector((0.0, -1.0, 0.0)), slide_vec=Vector((0.0, 0.0, 0.0)), swing_deg=-92.0,
        track_offset=0.0, has_wheel=True, glazed_ratio=0.42, sky_vis=0.72, warm_lamp=1.10,
    )

    # Door #4: `airlock_inner` (Inner SAS glazed sliding pressure door opening into hydroponic hall!)
    ai_p0 = Vector((-SAS_DOOR_HALF_W, SAS_INNER_DOOR_Y, 0.0))
    ai_p1 = Vector((+SAS_DOOR_HALF_W, SAS_INNER_DOOR_Y, 0.0))
    register_door(
        "airlock_inner", "sliding", ai_p0, ai_p1,
        out_n=Vector((0.0, -1.0, 0.0)), slide_vec=Vector((+1.92, 0.0, 0.0)), swing_deg=0.0,
        track_offset=-0.10, has_wheel=False, glazed_ratio=0.74, sky_vis=0.35, warm_lamp=1.35,
    )

    for bm in (bm_fr, bm_gl, bm_st):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("glazing_frames", bm_fr, mats["armor_dark"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_gl, mats["glass"], smooth=False, uv_scale=0.45),
        hst.link_mesh("door_thresholds_steel", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 7: Pressurized Interior Floor, Inward White Vault Liner, Drainage Grates & Grow Bars
# ---------------------------------------------------------------------------
def build_interior_deck_and_lights(mats):
    bm_fl = bmesh.new()
    bm_lin = bmesh.new()
    bm_st = bmesh.new()
    bm_warm = bmesh.new()
    bm_mag = bmesh.new()
    bm_amb = bmesh.new()

    # 1. Full Pressurized Interior Deck Slab (Z = FLOOR_Z = 0.760 m) spanning BOTH -X & +X Collar Walkways
    #    (X = -14.08 .. +14.08 m) and notched cleanly at the front -Y ramp landing (Y = SAS_LANDING_Y0 = -5.050 m)!
    int_poly = [
        (-13.25, -5.85), (-1.52, -5.85), (-1.52, SAS_LANDING_Y0),
        (+1.52, SAS_LANDING_Y0), (+1.52, -5.85), (+13.25, -5.85),
        (+13.25, -1.24), (+14.08, -1.24), (+14.08, +1.24), (+13.25, +1.24),
        (+13.25, +5.85), (-13.25, +5.85),
        (-13.25, +1.24), (-14.08, +1.24), (-14.08, -1.24), (-13.25, -1.24),
    ]
    floor_slab(bm_fl, int_poly, FLOOR_Z, 0.000)

    # 2. Smooth Continuous Walkable Armored EVA Ramp (Y = -7.000 -> -5.050 m, Z = 0.020 -> 0.760 m)
    rx0, rx1 = -1.22, +1.22
    ry0, ry1 = SAS_RAMP_Y0, SAS_LANDING_Y0
    ramp_yz = [(ry0, 0.000), (ry1, 0.000), (ry1, FLOOR_Z), (ry0, 0.020)]
    vl = [bm_fl.verts.new((rx0, y, z)) for y, z in ramp_yz]
    vr = [bm_fl.verts.new((rx1, y, z)) for y, z in ramp_yz]
    nr = len(ramp_yz)
    for i in range(nr):
        j = (i + 1) % nr
        bm_fl.faces.new((vl[i], vl[j], vr[j], vr[i]))
    bm_fl.faces.new(list(reversed(vl)))
    bm_fl.faces.new(vr)

    # 3. Recessed Warm Amber Central Aisle Guide Strips & Flush Stainless Floor Drainage Grates!
    for sgn_y in (-1.0, +1.0):
        add_box(bm_amb, (-7.20, sgn_y * 1.24, FLOOR_Z + 0.004), (11.20, 0.055, 0.008))
        add_box(bm_amb, (+7.20, sgn_y * 1.24, FLOOR_Z + 0.004), (11.20, 0.055, 0.008))
        # Flush recessed stainless floor drainage grate tracks along BOTH aisle edges (Y = +-1.42 m!)
        for x_gr in (-9.6, -5.0, +5.0, +9.6):
            add_box(bm_st, (x_gr, sgn_y * 1.44, FLOOR_Z + 0.003), (3.40, 0.18, 0.006))

    # 4. Closed Watertight Bright White Aerospace Interior Vault Ceiling, Ribs & Twin Arched End Bulkheads!
    #    100% inward-facing normals (nz < 0 on ceiling -> ZERO DX12 backface culling!).
    n_arc = 22
    for xr in ARCH_RIB_XS[1:-1]:
        secs = []
        for k in range(n_arc + 1):
            th = math.radians(14.0 + 152.0 * (k / n_arc))
            yi, zi = vault_inner_yz(th)
            ny, nz = math.cos(th), math.sin(th)
            secs.append([
                Vector((xr - 0.14, yi + ny * 0.02, zi + nz * 0.02)),
                Vector((xr + 0.14, yi + ny * 0.02, zi + nz * 0.02)),
                Vector((xr + 0.11, yi - ny * 0.16, zi - nz * 0.16)),
                Vector((xr - 0.11, yi - ny * 0.16, zi - nz * 0.16)),
            ])
        sj.sweep(bm_lin, secs, loop=False, closed=True, cap=True)

    # Continuous solid 5 cm thick white vaulted ceiling skin (theta in [37°, 143°], inset 6..11 cm inside shell!)
    nx_l, nt_l = 16, 16
    th_a, th_b = math.radians(37.0), math.radians(143.0)
    ceil_secs = []
    for ix in range(nx_l + 1):
        xv = -13.12 + 26.24 * (ix / nx_l)
        in_pts, out_pts = [], []
        for it in range(nt_l + 1):
            th = th_a + (th_b - th_a) * (it / nt_l)
            yi, zi = vault_inner_yz(th)
            ny, nz = math.cos(th), math.sin(th)
            in_pts.append(Vector((xv, yi - ny * 0.11, zi - nz * 0.11)))
            out_pts.append(Vector((xv, yi - ny * 0.06, zi - nz * 0.06)))
        ceil_secs.append(in_pts + list(reversed(out_pts)))
    sj.sweep(bm_lin, ceil_secs, loop=False, closed=True, cap=True)

    # Symmetric West (-X) & East (+X) arched white interior bulkhead liners (notched for BOTH collar doors & upper transoms!)
    for side_x in (-1.0, +1.0):
        xa, xb = min(side_x * 13.06, side_x * 13.12), max(side_x * 13.06, side_x * 13.12)
        for sgn_y in (-1.0, +1.0):
            n_eb = 10
            y_in_d = 1.26
            y_max_e = VAULT_IN_RY - 0.12
            pts_yz = [(sgn_y * y_in_d, FLOOR_Z + 0.02)]
            for k in range(n_eb + 1):
                yv = y_max_e - (y_max_e - y_in_d) * (k / n_eb)
                zv = min(4.88, max(FLOOR_Z + 0.02, vault_z_at_y(yv, inset=VAULT_WALL_T + 0.09)))
                pts_yz.append((sgn_y * yv, zv))
            v0 = [bm_lin.verts.new((xa, y, z)) for y, z in pts_yz]
            v1 = [bm_lin.verts.new((xb, y, z)) for y, z in pts_yz]
            for tri in tessellate_polygon([[Vector((y, z, 0.0)) for y, z in pts_yz]]):
                bm_lin.faces.new([v0[i] for i in tri])
                bm_lin.faces.new([v1[i] for i in reversed(tri)])
            sj.connect(bm_lin, v0, v1, loop=True)
        # Spandrel wall between collar doorway header (Z = 3.20) and upper transom sill (Z = 4.90)
        add_box(bm_lin, (0.5 * (xa + xb), 0.0, 4.05), (0.06, 6.40, 1.72))

    # Curved North-Central solid white backdrop behind water-recycling tanks & console
    nb_secs = []
    for xv in (-2.45, 0.0, +2.45):
        in_p, out_p = [], []
        for k in range(9):
            th = math.radians(2.0 + 36.0 * (k / 8.0))
            yi, zi = vault_inner_yz(th)
            ny, nz = math.cos(th), math.sin(th)
            in_p.append(Vector((xv, yi - ny * 0.11, max(FLOOR_Z, zi - nz * 0.11))))
            out_p.append(Vector((xv, yi - ny * 0.06, max(FLOOR_Z, zi - nz * 0.06))))
        nb_secs.append(in_p + list(reversed(out_p)))
    sj.sweep(bm_lin, nb_secs, loop=False, closed=True, cap=True)

    # Curved interior pier liners between side viewports + lower dado liners below sills
    for xp in (-9.02, -5.47, +5.47, +9.02):
        for side in (-1.0, +1.0):
            p_secs = []
            for xv in (xp - 0.50, xp + 0.50):
                in_p, out_p = [], []
                for k in range(7):
                    th = math.radians(2.0 + 36.0 * (k / 6.0)) if side > 0 else math.radians(178.0 - 36.0 * (k / 6.0))
                    yi, zi = vault_inner_yz(th)
                    ny, nz = math.cos(th), math.sin(th)
                    in_p.append(Vector((xv, yi - ny * 0.10, max(FLOOR_Z, zi - nz * 0.10))))
                    out_p.append(Vector((xv, yi - ny * 0.05, max(FLOOR_Z, zi - nz * 0.05))))
                p_secs.append(in_p + list(reversed(out_p)))
            sj.sweep(bm_lin, p_secs, loop=False, closed=True, cap=True)
    for sgn_y in (-1.0, +1.0):
        y_dado = sgn_y * (VAULT_IN_RY - 0.12)
        if sgn_y > 0:
            add_box(bm_lin, (0.0, y_dado, 1.04), (26.10, 0.08, 0.56))
        else:
            add_box(bm_lin, (-7.65, y_dado, 1.04), (10.80, 0.08, 0.56))
            add_box(bm_lin, (+7.65, y_dado, 1.04), (10.80, 0.08, 0.56))

    # 5. Overhead Full-Spectrum LED Grow Light Bars (Warm-White + Magenta Horticultural Tubes!)
    grow_rows = [
        (-11.40, -2.85, -4.25, 3.48, False),
        (-11.10, -3.05, -2.42, 4.42, True),
        ( +2.85, +11.40, -4.25, 3.48, False),
        ( +3.05, +11.10, -2.42, 4.42, True),
        (-11.40, -2.85, +4.25, 3.48, False),
        (-11.10, -3.05, +2.42, 4.42, True),
        ( +2.85, +11.40, +4.25, 3.48, False),
        ( +3.05, +11.10, +2.42, 4.42, True),
    ]
    for x0, x1, yc, zb, is_mag in grow_rows:
        xc, span = 0.5 * (x0 + x1), x1 - x0
        add_box(bm_st, (xc, yc, zb + 0.06), (span, 0.28, 0.07))
        add_box(bm_mag if is_mag else bm_warm, (xc, yc - 0.065, zb + 0.01), (span - 0.16, 0.065, 0.032))
        add_box(bm_warm if is_mag else bm_mag, (xc, yc + 0.065, zb + 0.01), (span - 0.16, 0.065, 0.032))
        z_ceil = vault_z_at_y(yc, inset=VAULT_WALL_T)
        for frac in (0.12, 0.50, 0.88):
            xr = x0 + span * frac
            add_tube_segment(bm_st, Vector((xr, yc, zb + 0.09)), Vector((xr, yc, z_ceil)), 0.016, segs=6)

    # Central Inspection Aisle Ceiling Ridge Daylight Cove Strips
    for sgn_y in (-1.0, +1.0):
        add_box(bm_st,   (0.0, sgn_y * 0.58, 6.26), (24.40, 0.18, 0.07))
        add_box(bm_warm, (0.0, sgn_y * 0.58, 6.21), (24.00, 0.11, 0.03))

    for bm in (bm_fl, bm_lin, bm_st, bm_warm, bm_mag, bm_amb):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("greenhouse_deck_floor", bm_fl, mats["deck_floor"], smooth=False, uv_scale=0.40),
        hst.link_mesh("interior_vault_liner", bm_lin, mats["interior_white"], smooth=True, sharp_deg=38.0, uv_scale=0.35),
        hst.link_mesh("grow_bar_fixtures", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("grow_leds_warm", bm_warm, mats["led_grow_warm"], smooth=False, uv_scale=1.0),
        hst.link_mesh("grow_leds_magenta", bm_mag, mats["led_grow_magenta"], smooth=False, uv_scale=1.0),
        hst.link_mesh("aisle_guide_leds", bm_amb, mats["led_amber"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 8: Recessed-Soil Hydroponic Troughs, Stainless Misting Arches & Water-Recycling Station
#          (ZERO geometric triangle/ball plants — 100% real 2K CC0 flora placed in assemble_lunar_greenhouse.py!)
# ---------------------------------------------------------------------------
def build_hydroponic_hardware_and_manifold(mats):
    bm_tray = bmesh.new()
    bm_soil = bmesh.new()
    bm_st = bmesh.new()
    bm_br = bmesh.new()
    bm_dk = bmesh.new()
    bm_led = bmesh.new()
    bm_scr = bmesh.new()
    bm_srv = bmesh.new()

    # 1. All 20 Recessed-Soil White/Titanium Lunar Hydroponic Troughs + Stainless Misting Arches + Drip Irrigation!
    for bay_id, x0, x1, y0, y1, z_top, has_mist_arch in HYDROPONIC_BAYS:
        bw, bd = x1 - x0, y1 - y0
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        z_soil = z_top - 0.055
        tray_h = 0.34
        z_tbot = z_top - tray_h
        rim_t = 0.075

        # Proper hollow rimmed white composite trough so moist dark farm_soil is cleanly exposed inside
        add_box(bm_tray, (cx, cy, 0.5 * (z_tbot + z_soil - 0.01)), (bw, bd, (z_soil - 0.01) - z_tbot))
        rim_h = z_top - (z_soil - 0.02)
        rim_zc = (z_soil - 0.02) + 0.5 * rim_h
        add_box(bm_tray, (cx, y0 + 0.5 * rim_t, rim_zc), (bw, rim_t, rim_h))
        add_box(bm_tray, (cx, y1 - 0.5 * rim_t, rim_zc), (bw, rim_t, rim_h))
        add_box(bm_tray, (x0 + 0.5 * rim_t, cy, rim_zc), (rim_t, bd - 2.0 * rim_t, rim_h))
        add_box(bm_tray, (x1 - 0.5 * rim_t, cy, rim_zc), (rim_t, bd - 2.0 * rim_t, rim_h))
        # Exposed moist dark 2K farm_soil substrate
        add_box(bm_soil, (cx, cy, z_soil - 0.015), (bw - 2.0 * rim_t + 0.01, bd - 2.0 * rim_t + 0.01, 0.032))

        # Brushed-titanium frame legs, under-trough nutrient recirculation pipe & twin drip irrigation lines!
        for lx in (x0 + 0.22, x1 - 0.22):
            for ly in (y0 + 0.18, y1 - 0.18):
                add_box(bm_st, (lx, ly, FLOOR_Z + 0.5 * (z_tbot - FLOOR_Z)), (0.065, 0.065, z_tbot - FLOOR_Z))
        add_tube_segment(bm_st, Vector((x0 + 0.16, cy, FLOOR_Z + 0.24)), Vector((x1 - 0.16, cy, FLOOR_Z + 0.24)), 0.036, segs=8)
        for dy_d in (-0.28, +0.28):
            add_tube_segment(bm_st, Vector((x0 + 0.14, cy + dy_d, z_soil + 0.028)),
                             Vector((x1 - 0.14, cy + dy_d, z_soil + 0.028)), 0.012, segs=6)
        add_cylinder(bm_br, (x0 + 0.14, cy, z_soil + 0.05), 0.024, 0.024, 0.09, segs=6)

        # Warm under-tray LED accent strip along aisle/window face
        edge_y = y0 - 0.01 if cy < 0 else y1 + 0.01
        add_box(bm_led, (cx, edge_y, z_tbot + 0.04), (bw - 0.24, 0.025, 0.035))

        # Stainless Misting Arches + Overhead Irrigation Spine + Brass Fogger Nozzles on Inner Stepped Bays!
        # (Also serves as crisp architectural trellis anchoring real 2K `garden_hanging` trailing vines!)
        if has_mist_arch:
            arch_h = 1.08
            z_apex = z_top + arch_h
            arch_xs = [x0 + 0.35, cx, x1 - 0.35]
            for xa in arch_xs:
                pts_a = []
                for k in range(9):
                    t = k / 8.0
                    ya = y0 + 0.06 + (bd - 0.12) * t
                    za = z_top + arch_h * math.sin(math.pi * t) ** 0.72
                    pts_a.append(Vector((xa, ya, za)))
                for pa, pb in zip(pts_a, pts_a[1:]):
                    add_tube_segment(bm_st, pa, pb, 0.016, segs=6)
            # Longitudinal stainless overhead misting bar + brass fogger nozzles!
            add_tube_segment(bm_st, Vector((x0 + 0.28, cy, z_apex)), Vector((x1 - 0.28, cy, z_apex)), 0.018, segs=6)
            for k_n in range(4):
                xn = x0 + 0.55 + (bw - 1.10) * (k_n / 3.0)
                add_cylinder(bm_br, (xn, cy, z_apex - 0.03), 0.016, 0.010, 0.05, segs=6)

    # 2. North-Central Environmental Water-Recycling Manifold & Telemetry Control Terminal
    for tx, ty, rad, zb, zt in [
        (-1.42, +4.48, 0.56, FLOOR_Z + 0.28, FLOOR_Z + 2.65),
        (+1.42, +4.48, 0.56, FLOOR_Z + 0.28, FLOOR_Z + 2.65),
    ]:
        add_dished_tank(bm_st, tx, ty, zb, zt, rad, segs=18)
        for frac in (0.30, 0.70):
            add_cylinder(bm_dk, (tx, ty, zb + (zt - zb) * frac), rad + 0.02, rad + 0.02, 0.055, segs=18)
        add_box(bm_dk, (tx, ty, FLOOR_Z + 0.16), (rad * 1.95, rad * 1.95, 0.32))
    add_pipe_polyline(bm_st, [
        Vector((-1.42, +4.48, FLOOR_Z + 2.62)),
        Vector((-1.42, +4.48, FLOOR_Z + 3.12)),
        Vector((+1.42, +4.48, FLOOR_Z + 3.12)),
        Vector((+1.42, +4.48, FLOOR_Z + 2.62)),
    ], radius=0.068, segs=10, elbow_r=0.20)
    add_pipe_polyline(bm_br, [
        Vector((-0.86, +4.10, FLOOR_Z + 1.55)),
        Vector((-0.45, +4.10, FLOOR_Z + 1.55)),
        Vector((-0.45, +4.65, FLOOR_Z + 2.15)),
        Vector((+0.45, +4.65, FLOOR_Z + 2.15)),
        Vector((+0.45, +4.10, FLOOR_Z + 1.55)),
        Vector((+0.86, +4.10, FLOOR_Z + 1.55)),
    ], radius=0.042, segs=8, elbow_r=0.14)
    add_dished_tank(bm_br, 0.0, +4.58, FLOOR_Z + 0.72, FLOOR_Z + 2.05, 0.24, segs=14)
    add_box(bm_dk, (0.0, +4.58, FLOOR_Z + 0.36), (0.62, 0.62, 0.72))

    # Central Angled Lunar Hydroponic Monitoring Terminal (X = 0.0, Y = +3.18, facing -Y!)
    cx_t, cy_t = 0.0, +3.18
    add_box(bm_dk, (cx_t, cy_t, FLOOR_Z + 0.48), (1.42, 0.64, 0.96))
    add_box(bm_st, (cx_t, cy_t, FLOOR_Z + 0.97), (1.48, 0.68, 0.04))
    add_box(bm_dk, (cx_t, cy_t + 0.14, FLOOR_Z + 1.48), (1.42, 0.24, 0.74))
    for sx in (-0.34, +0.34):
        add_uv_quad(
            bm_scr,
            Vector((cx_t + sx - 0.28, cy_t + 0.01, FLOOR_Z + 1.20)),
            Vector((cx_t + sx + 0.28, cy_t + 0.01, FLOOR_Z + 1.20)),
            Vector((cx_t + sx + 0.28, cy_t + 0.01, FLOOR_Z + 1.72)),
            Vector((cx_t + sx - 0.28, cy_t + 0.01, FLOOR_Z + 1.72)),
        )
    add_uv_quad(
        bm_srv,
        Vector((cx_t - 0.56, cy_t - 0.325, FLOOR_Z + 0.26)),
        Vector((cx_t + 0.56, cy_t - 0.325, FLOOR_Z + 0.26)),
        Vector((cx_t + 0.56, cy_t - 0.325, FLOOR_Z + 0.86)),
        Vector((cx_t - 0.56, cy_t - 0.325, FLOOR_Z + 0.86)),
    )

    for bm in (bm_tray, bm_soil, bm_st, bm_br, bm_dk, bm_led, bm_scr, bm_srv):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    o_dk = hst.link_mesh("hydro_manifold_dark", bm_dk, mats["armor_dark"], smooth=True, sharp_deg=35.0, uv_scale=0.8)
    o_dk["detail"] = 2

    return [
        hst.link_mesh("hydro_planter_trays", bm_tray, mats["interior_white"], smooth=True, sharp_deg=36.0, uv_scale=0.5),
        hst.link_mesh("hydro_soil_beds", bm_soil, mats["soil"], smooth=False, uv_scale=0.55),
        hst.link_mesh("hydro_tanks_and_misters", bm_st, mats["steel"], smooth=True, sharp_deg=36.0, uv_scale=0.8),
        hst.link_mesh("hydro_brass_manifolds", bm_br, mats["brass"], smooth=True, sharp_deg=36.0, uv_scale=1.0),
        o_dk,
        hst.link_mesh("hydro_under_leds", bm_led, mats["led_amber"], smooth=False, uv_scale=1.0),
        hst.link_mesh("telemetry_screens", bm_scr, mats["screen"], smooth=False, uv_scale=1.0, auto_uv=False),
        hst.link_mesh("telemetry_service_panel", bm_srv, mats["service"], smooth=False, uv_scale=1.0, auto_uv=False),
    ]


# ---------------------------------------------------------------------------
# Stage 9: Walkable Collision (`collision.json`) & `walk_spec.json` (NO "instances"!)
# ---------------------------------------------------------------------------
def export_walkable_collision(shell_obj, out_dir: Path):
    walk_tris, wall_tris = [], []

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None, z_max_filter=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            if z_max_filter is not None and min(p.z for p in pts) > z_max_filter:
                continue
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length * 0.5 < 1e-4:
                continue
            n.normalize()
            if nz_min is not None and n.z < nz_min:
                continue
            if nz_max is not None and abs(n.z) > nz_max:
                continue
            target.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    fl = bpy.data.objects.get("greenhouse_deck_floor")
    if fl:
        add_mesh_tris(fl, walk_tris, nz_min=0.72)

    # Seamless ground/collar walk aprons:
    # - South Moon 1 regolith approach pad bridging onto ramp toe (Y = -8.40..-6.92)
    # - Both West (-X) and East (+X) collar docking aprons bridging seamlessly into lunar_tube at Z = 0.760 m!
    apron_quads = [
        ((-2.20, -8.40, 0.005), (+2.20, -8.40, 0.005), (+2.20, -6.92, 0.018), (-2.20, -6.92, 0.018)),
        ((+13.90, -1.12, FLOOR_Z), (+14.45, -1.12, FLOOR_Z), (+14.45, +1.12, FLOOR_Z), (+13.90, +1.12, FLOOR_Z)),
        ((-14.45, -1.12, FLOOR_Z), (-13.90, -1.12, FLOOR_Z), (-13.90, +1.12, FLOOR_Z), (-14.45, +1.12, FLOOR_Z)),
    ]
    for a, b, c, d in apron_quads:
        walk_tris.append([list(a), list(b), list(c)])
        walk_tris.append([list(a), list(c), list(d)])

    # Static wall colliders: glazing, mullions, SAS walls, planter trays, environmental tanks
    for name in ("architectural_glass", "glazing_frames", "sas_interior_liner", "hydro_planter_trays", "hydro_tanks_and_misters"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.48, z_max_filter=3.40)

    # Explicit solid collision boxes for north console, twin tanks, SAS lockers/manifold & ramp guard curbs
    explicit_boxes = [
        (-0.76, +0.76, +2.84, +3.54, FLOOR_Z, FLOOR_Z + 2.00),  # North monitoring terminal
        (-2.05, +2.05, +3.85, +5.15, FLOOR_Z, FLOOR_Z + 2.60),  # North water-recycling tanks
        (+1.36, +1.80, -4.35, -2.58, FLOOR_Z, FLOOR_Z + 2.20),  # SAS East EVA suit lockers
        (-1.80, -1.36, -4.25, -2.62, FLOOR_Z, FLOOR_Z + 2.00),  # SAS West O2/telemetry panel
        (-1.48, -1.22, -7.00, -4.95, 0.000,   1.800),           # West ramp guard curb
        (+1.22, +1.48, -7.00, -4.95, 0.000,   1.800),           # East ramp guard curb
    ]
    for x0, x1, y0, y1, z0, z1 in explicit_boxes:
        for quad in (
            ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)),
            ((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)),
            ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)),
            ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)),
        ):
            wall_tris.append([list(quad[0]), list(quad[1]), list(quad[2])])
            wall_tris.append([list(quad[0]), list(quad[2]), list(quad[3])])

    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.ops.object.select_all(action="DESELECT")
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 2200 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.52, z_max_filter=3.40)
    om = dup.data
    bpy.data.objects.remove(dup, do_unlink=True)
    bpy.data.meshes.remove(om)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    def densify(pts, max_step: float = 2.5):
        out = [list(pts[0])]
        for b in pts[1:]:
            va, vb = Vector(out[-1]), Vector(b)
            n = max(1, int(math.ceil((vb - va).length / max_step)))
            for k in range(1, n + 1):
                p = va.lerp(vb, k / n)
                out.append([round(p.x, 3), round(p.y, 3), round(p.z, 3)])
        return out

    fz = FLOOR_Z
    # Route 1: Exterior Moon 1 -> EVA Ramp -> `airlock_outer` -> Pressurized 2-Door SAS Chamber ->
    #          `airlock_inner` -> Central Botanical Aisle -> Telemetry Bay -> BOTH West & East Collars!
    route_full = densify([
        [  0.00, -7.80, 0.010],   # Lunar regolith approach outside -Y EVA ramp
        [  0.00, -7.00, 0.020],   # Ramp bottom toe
        [  0.00, -6.02, 0.391],   # Mid-ramp smooth ascent
        [  0.00, -5.05, fz],      # Outer airlock threshold landing
        [  0.00, -4.75, fz],      # Straight through `airlock_outer` (CITYDOR1)
        [  0.00, -3.48, fz],      # Center of enclosed 2.55 m deep EVA & Decon SAS Chamber!
        [  0.00, -2.20, fz],      # Straight through `airlock_inner` (CITYDOR1)
        [  0.00,  0.00, fz],      # Central Botanical Aisle junction
        [  0.00, +1.95, fz],      # Inspect North water-recycling & cyan telemetry console
        [  0.00,  0.00, fz],      # Return to central aisle
        [-12.20,  0.00, fz],      # Walk west past lush 2K botanical troughs
        [-13.25,  0.00, fz],      # Straight through `collar_west_door` (CITYDOR1)
        [-14.05,  0.00, fz],      # Seamless handoff into west `lunar_tube` -> `lunar_biodome`!
    ], max_step=2.5)

    # Route 2: Continuous End-to-End Pressurized Street Spine (`-X` collar -> `+X` collar!)
    route_spine = densify([
        [-14.05,  0.00, fz],
        [-13.25,  0.00, fz],
        [  0.00,  0.00, fz],
        [+13.25,  0.00, fz],
        [+14.05,  0.00, fz],
    ], max_step=2.5)

    # CRITICAL: walk_spec.json OMITS "instances"!
    walk_spec = {
        "id": "lunar_greenhouse",
        "routes": [
            {"name": "eva_2door_sas_to_west_collar", "prepend_access": False, "points": route_full},
            {"name": "pressurized_street_west_to_east_collar", "prepend_access": False, "points": route_spine},
        ],
        "door_checks": [
            {"name": "airlock_outer",    "from": [  0.00, -5.15, fz], "to": [  0.00, -3.55, fz]},
            {"name": "airlock_inner",    "from": [  0.00, -3.40, fz], "to": [  0.00, -0.80, fz]},
            {"name": "collar_west_door", "from": [-14.05,  0.00, fz], "to": [-12.10,  0.00, fz]},
            {"name": "collar_east_door", "from": [+12.10,  0.00, fz], "to": [+14.05,  0.00, fz]},
        ],
        "barriers": [
            {"name": "south_viewport_glass", "from": [-7.25, -0.50, fz], "to": [-7.25, -7.20, fz]},
            {"name": "north_viewport_glass", "from": [+7.25, +0.50, fz], "to": [+7.25, +7.20, fz]},
            {"name": "sas_east_wall",        "from": [ 0.00, -3.48, fz], "to": [+2.60, -3.48, fz]},
            {"name": "sas_west_wall",        "from": [ 0.00, -3.48, fz], "to": [-2.60, -3.48, fz]},
            {"name": "sw_hydroponic_tray",   "from": [-5.00,  0.00, fz], "to": [-5.00, -3.50, fz]},
            {"name": "north_telemetry_bay",  "from": [ 0.00, +1.50, fz], "to": [ 0.00, +5.50, fz]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 10: Zero-Conflict UV1 Packing & 128-spp Cycles OPTIX GI Lightmap Bake
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size=1024):
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get("UVMap"):
            hst.box_project_uv(o, scale=0.5, layer_name="UVMap")
        lm_uv = o.data.uv_layers.get("UVLightmap") or o.data.uv_layers.new(name="UVLightmap")
        lm_uv.active = True
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get("city_material", "")) if mat0 else ""
        if cm not in ("arch_glass", "arch_water"):
            bake_objs.append(o)

    from furnished_contacts import receivers
    for angle_deg in (34.0, 28.0, 22.0):
        bpy.ops.object.select_all(action="DESELECT")
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
        bpy.context.view_layer.objects.active = bake_objs[0]
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.context.scene.tool_settings.use_uv_select_sync = True
        bpy.ops.uv.smart_project(
            angle_limit=math.radians(angle_deg), margin_method="FRACTION",
            island_margin=0.0014, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
        )
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")

        for shape, margin in [
            ("CONCAVE", 0.0022), ("CONCAVE", 0.0030),
            ("CONVEX", 0.0030), ("AABB", 0.0036), ("AABB", 0.0052),
        ]:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            gc.collect()
            conflicts = receivers(bake_objs, size)[3]
            print(f"UV1 packing angle={angle_deg:.0f} {shape} margin={margin} -> overlapping texels = {conflicts}", flush=True)
            if not conflicts:
                bpy.context.scene["lighting_pack"] = f"{shape} {margin} (angle={angle_deg:.0f})"
                return bake_objs
        for o in bake_objs:
            oc = receivers([o], size)[3]
            if oc:
                print(f"  Self-overlap in {o.name}: {oc} texels", flush=True)
    raise ValueError("UV1 charts still overlap on the 1024x1024 lighting grid")


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=128, device="GPU"):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    lock_ctx = gpu_lock(GPU_LOCK_PATH, owner="lunar-greenhouse-v2-bake") if device == "GPU" else contextlib.nullcontext()
    with lock_ctx:
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        if device == "GPU":
            prefs = bpy.context.preferences.addons["cycles"].preferences
            try:
                prefs.compute_device_type = "OPTIX"
                prefs.get_devices()
                for d in prefs.devices:
                    d.use = (d.type == "OPTIX")
                scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
            except Exception:
                scene.cycles.device = "CPU"
        else:
            scene.cycles.device = "CPU"
        print(f"Cycles bake device={scene.cycles.device}, samples={samples}", flush=True)
        scene.cycles.samples = samples
        scene.cycles.use_denoising = False
        scene.cycles.max_bounces = 5
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 2
        scene.cycles.transmission_bounces = 2
        scene.cycles.texture_limit_render = "512"
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=90.0)
        bmesh.ops.translate(bm_g, vec=(0.0, 0.0, -0.05), verts=bm_g.verts)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.14, 0.14, 0.15, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.96
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        go = bpy.data.objects.get("architectural_glass")
        if go:
            go.hide_render = True
            hidden.append(go)

        def setup_bake_image(img_name):
            img = bpy.data.images.new(img_name, width=size, height=size, alpha=True, float_buffer=True)
            img.colorspace_settings.name = "Non-Color"
            seen = set()
            for o in bake_objs:
                for slot in o.material_slots:
                    m = slot.material
                    if not m or m in seen:
                        continue
                    seen.add(m)
                    nt = m.node_tree
                    old = nt.nodes.get("_BakeTarget")
                    if old:
                        nt.nodes.remove(old)
                    node = nt.nodes.new("ShaderNodeTexImage")
                    node.name = "_BakeTarget"
                    node.image = img
                    nt.nodes.active = node
            return img

        def read_bake(img):
            arr = np.empty(size * size * 4, dtype=np.float32)
            img.pixels.foreach_get(arr)
            arr = np.flipud(arr.reshape(size, size, 4))
            rgb = arr[:, :, :3]
            luma = np.clip(0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2], 0.0, 10.0)
            return luma, arr[:, :, 3] > 0.5

        def denoise_and_dilate(channel, mask, sigma_r=0.22, smooth_iters=3, dilate_iters=32, fallback=0.5):
            val = channel.copy().astype(np.float32)
            m = mask.copy()
            for _ in range(smooth_iters):
                acc = val * np.where(m, 2.0, 0.0)
                wsum = np.where(m, 2.0, 0.0)
                for dy, dx, sw in ((-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
                                   (-1, -1, 0.5), (-1, 1, 0.5), (1, -1, 0.5), (1, 1, 0.5)):
                    nv = np.roll(np.roll(val, dy, axis=0), dx, axis=1)
                    nm = np.roll(np.roll(m, dy, axis=0), dx, axis=1)
                    diff = nv - val
                    rw = np.exp(-(diff * diff) / (2.0 * sigma_r * sigma_r)) * sw * nm
                    acc += nv * rw
                    wsum += rw
                val = np.where(m & (wsum > 1e-6), acc / np.maximum(wsum, 1e-6), val)
            cur_m = m.copy()
            for _ in range(dilate_iters):
                if cur_m.all():
                    break
                acc = np.zeros_like(val)
                cnt = np.zeros_like(val)
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
                    nm = np.roll(np.roll(cur_m, dy, axis=0), dx, axis=1)
                    nv = np.roll(np.roll(val, dy, axis=0), dx, axis=1)
                    acc += np.where(nm, nv, 0.0)
                    cnt += nm
                grow = (~cur_m) & (cnt > 0)
                val = np.where(grow, acc / np.maximum(cnt, 1.0), val)
                cur_m = cur_m | grow
            return np.clip(np.where(cur_m, val, fallback), 0.0, 1.0)

        bpy.ops.object.select_all(action="DESELECT")
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
        bpy.context.view_layer.objects.active = bake_objs[0]

        world = bpy.data.worlds.new("_BakeWorld")
        scene.world = world
        nt_w = world.node_tree
        nt_w.nodes.clear()
        bg_w = nt_w.nodes.new("ShaderNodeBackground")
        out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
        nt_w.links.new(bg_w.outputs["Background"], out_w.inputs["Surface"])
        bg_w.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        bg_w.inputs["Strength"].default_value = 1.0

        print("BAKE 1/3: Cycles OPTIX Short-Range Architectural AO (1.8 m)...", flush=True)
        ao_saved_links = []
        seen_ao = set()
        for o in bake_objs:
            for slot in o.material_slots:
                m = slot.material
                if not m or m in seen_ao or not m.node_tree:
                    continue
                seen_ao.add(m)
                nt = m.node_tree
                out_m = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if not out_m:
                    continue
                prev_sock = out_m.inputs["Surface"].links[0].from_socket if out_m.inputs["Surface"].links else None
                ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
                ao_n.samples = 16
                ao_n.inputs["Distance"].default_value = 1.80
                em_n = nt.nodes.new("ShaderNodeEmission")
                em_n.inputs["Strength"].default_value = 1.0
                nt.links.new(ao_n.outputs["AO"], em_n.inputs["Color"])
                nt.links.new(em_n.outputs["Emission"], out_m.inputs["Surface"])
                ao_saved_links.append((nt, out_m, prev_sock, ao_n, em_n))

        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="EMIT")
        ao_raw, bake_mask = read_bake(img_ao)
        bpy.data.images.remove(img_ao)
        for nt, out_m, prev_sock, ao_n, em_n in ao_saved_links:
            if prev_sock is not None:
                nt.links.new(prev_sock, out_m.inputs["Surface"])
            nt.nodes.remove(ao_n)
            nt.nodes.remove(em_n)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        print("BAKE 2/3: Cycles OPTIX Sky Hemisphere Visibility GI...", flush=True)
        saved_emit, saved_metal = [], []
        for m in bpy.data.materials:
            if m.node_tree:
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf:
                    if bsdf.inputs["Emission Strength"].default_value > 0:
                        saved_emit.append((bsdf, bsdf.inputs["Emission Strength"].default_value))
                        bsdf.inputs["Emission Strength"].default_value = 0.0
                    if bsdf.inputs["Metallic"].default_value > 0.01:
                        saved_metal.append((bsdf, bsdf.inputs["Metallic"].default_value))
                        bsdf.inputs["Metallic"].default_value = 0.0
        img_sky = setup_bake_image("_BakeSky")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        sky_raw, sky_mask = read_bake(img_sky)
        bpy.data.images.remove(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles OPTIX Hydroponic Grow-Light & 2-Door SAS Practical GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.6

        bake_lights = []
        light_defs = [
            ("_BL_CollarW", (-13.55,  0.00, 3.05), 1100, 0.65, (1.0, 0.78, 0.45)),
            ("_BL_CollarE", (+13.55,  0.00, 3.05), 1100, 0.65, (1.0, 0.78, 0.45)),
            ("_BL_SAS_In",  (  0.00, -3.48, 3.05), 1400, 0.70, (0.94, 0.96, 1.00)),
            ("_BL_SAS_Out", (  0.00, -5.60, 2.85),  850, 0.60, (1.0, 0.76, 0.42)),
            ("_BL_Env",     (  0.00, +2.75, 4.35), 1900, 1.00, (0.98, 0.94, 0.90)),
            ("_BL_WestEnd", (-11.40,  0.00, 4.30), 2100, 1.15, (1.0, 0.90, 0.74)),
            ("_BL_EastEnd", (+11.40,  0.00, 4.30), 2100, 1.15, (1.0, 0.90, 0.74)),
        ]
        for xl in (-9.6, -5.0, 0.0, +5.0, +9.6):
            light_defs.append((f"_BL_Aisle_{int(xl)}", (xl, 0.0, 5.20), 2600, 1.35, (1.0, 0.94, 0.84)))
            light_defs.append((f"_BL_Low_{int(xl)}",   (xl, 0.0, 2.65), 1100, 1.10, (1.0, 0.92, 0.82)))
        for xl in (-9.6, -5.6, -3.2, +3.2, +5.6, +9.6):
            light_defs.append((f"_BL_BayS_{int(xl)}", (xl, -3.65, 3.20), 1750, 1.05, (1.0, 0.84, 0.78)))
            light_defs.append((f"_BL_BayN_{int(xl)}", (xl, +3.65, 3.20), 1750, 1.05, (1.0, 0.84, 0.78)))

        for lname, loc, energy, radius, col in light_defs:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = col
            ld.shadow_soft_size = radius
            lo = bpy.data.objects.new(lname, ld)
            lo.location = loc
            bpy.context.collection.objects.link(lo)
            bake_lights.append(lo)

        img_lamp = setup_bake_image("_BakeLamp")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        lamp_raw, lamp_mask = read_bake(img_lamp)
        bpy.data.images.remove(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.10)

        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val
        for bsdf, val in saved_metal:
            bsdf.inputs["Metallic"].default_value = val
        for m in bpy.data.materials:
            if m.node_tree:
                old = m.node_tree.nodes.get("_BakeTarget")
                if old:
                    m.node_tree.nodes.remove(old)
        for o in [ground, *bake_lights]:
            bpy.data.objects.remove(o, do_unlink=True)
        for go in hidden:
            go.hide_render = False
        for o in all_objs:
            o.data.uv_layers.active = o.data.uv_layers["UVMap"]
            o.data.uv_layers["UVMap"].active_render = True

        rgba = np.zeros((size, size, 4), dtype=np.uint8)
        rgba[:, :, 0] = np.rint(ao_map * 255.0).astype(np.uint8)
        rgba[:, :, 1] = np.rint(sky_map * 255.0).astype(np.uint8)
        rgba[:, :, 2] = np.rint(lamp_map * 255.0).astype(np.uint8)
        rgba[:, :, 3] = 255
        lm_path = out_dir / "lightmap.png"
        hst.write_png(lm_path, rgba)
        r2 = rgba.reshape(size // 2, 2, size // 2, 2, 4).mean(axis=(1, 3)).astype(np.uint8)
        prev_rgb = np.hstack([np.repeat(r2[:, :, k:k + 1], 3, axis=2) for k in range(3)])
        prev = np.concatenate([prev_rgb, np.full((*prev_rgb.shape[:2], 1), 255, dtype=np.uint8)], axis=2)
        hst.write_png(out_dir / "lightmap_preview.png", prev)
        print(f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})", flush=True)
        return lm_path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    p.add_argument("--bake-device", choices=("CPU", "GPU"), default="GPU")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    bpy.context.preferences.edit.use_global_undo = False

    shell, finish = build_armored_vault_shell()
    mats = build_lunar_materials(a.scans)
    shell.data.materials.append(mats["armor_hull"])

    regolith_obj = build_regolith_crown(mats)
    armor_objs = build_external_armor_and_shutters(mats)
    collar_objs = build_twin_docking_collars(mats)
    sas_objs = build_front_2door_sas_and_ramp(mats)
    glaze_objs, door_records = build_glazing_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    deck_objs = build_interior_deck_and_lights(mats)
    hydro_objs = build_hydroponic_hardware_and_manifold(mats)

    all_objs = [shell, regolith_obj, *armor_objs, *collar_objs, *sas_objs, *glaze_objs, *deck_objs, *hydro_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "lunar_greenhouse"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    print(
        f"AAA v2 lunar_greenhouse: {len(all_objs)} parts, {total_tris:,} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"span={np.round(span, 4).tolist()}",
        flush=True,
    )

    if total_tris > 54000:
        raise ValueError(f"Architecture exceeds LOD0 budget ({total_tris} > 54000)")
    if abs(lo[2]) > 0.002:
        raise ValueError(f"Ground datum lo[2] must be 0.000, got {lo[2]:.4f}")
    if not (abs(lo[0] - TARGET_X_MIN) <= 0.04 and abs(hi[0] - TARGET_X_MAX) <= 0.04
            and abs(lo[1] - TARGET_Y_MIN) <= 0.04 and abs(hi[1] - TARGET_Y_MAX) <= 0.04
            and abs(hi[2] - TARGET_Z_MAX) <= 0.04):
        raise ValueError(f"Bounds out of exact target envelope [-15..15, -7..7, 0..7.6]: lo={lo}, hi={hi}")

    col_path = export_walkable_collision(shell, a.out)
    if a.bake:
        lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples, device=a.bake_device)
    else:
        pack_uv_lightmap(all_objs, size=1024)
        lm_path = None

    bpy.ops.wm.save_as_mainfile(filepath=str(a.out / "master.blend"))
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(a.out / "master.glb"),
        export_format="GLB",
        use_selection=True,
        export_extras=True,
        export_tangents=False,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_image_format="NONE",
    )

    mat_profiles = {}
    for m in bpy.data.materials:
        if "city_material" in m and m.users > 0:
            mat_profiles[m.name] = {
                "city_material": str(m["city_material"]),
                "scan": str(m.get("city_scan", "")),
                "tint": list(m.get("city_tint", [1.0, 1.0, 1.0])),
                "rough": float(m.get("city_rough", 0.5)),
                "metal": float(m.get("city_metal", 0.0)),
                "normal_scale": float(m.get("city_normal_scale", 0.3)),
                "tex_mix": float(m.get("city_tex_mix", 1.0)),
                "emission": list(m.get("city_emission", [0.0, 0.0, 0.0])),
                "emission_strength": float(m.get("city_emission_strength", 0.0)),
            }

    source = {
        "id": "lunar_greenhouse",
        "kind": "greenhouse",
        "label": "Serre pressurisée lunaire",
        "floors": 1,
        "z_floor": FLOOR_Z,
        "collars": {
            "west": {"axis_y": COLLAR_Y, "z_center": COLLAR_Z_CENTER, "ring_face_depth_m": 1.04,
                     "ring_face_x": -COLLAR_RING_FACE_X, "r_bore": COLLAR_R_BORE, "r_recv": COLLAR_R_RECV,
                     "r_flange": COLLAR_R_FLANGE, "floor_z": FLOOR_Z},
            "east": {"axis_y": COLLAR_Y, "z_center": COLLAR_Z_CENTER, "ring_face_depth_m": 1.04,
                     "ring_face_x": +COLLAR_RING_FACE_X, "r_bore": COLLAR_R_BORE, "r_recv": COLLAR_R_RECV,
                     "r_flange": COLLAR_R_FLANGE, "floor_z": FLOOR_Z},
        },
        "eva_sas": {
            "outer_door": "airlock_outer",
            "inner_door": "airlock_inner",
            "outer_y": SAS_OUTER_DOOR_Y,
            "inner_y": SAS_INNER_DOOR_Y,
            "depth_m": round(SAS_INNER_DOOR_Y - SAS_OUTER_DOOR_Y, 3),
            "width_m": round(SAS_HALF_W_IN * 2.0, 3),
        },
        "backend": "Direction B v2 OpenVDB twin-collar pressurized lunar greenhouse + true 2-door EVA SAS, misting arches & 100% real 2K CC0 botanical flora",
        "neural_mesh": False,
        "style_reference": str(REF_IMAGE_B),
        "style_reference_sha256": hst.sha256_file(REF_IMAGE_B) if REF_IMAGE_B.is_file() else None,
        "reference_v2": str(REF_IMAGE_V2),
        "reference_v2_sha256": hst.sha256_file(REF_IMAGE_V2) if REF_IMAGE_V2.is_file() else None,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], 0.015]],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": len(door_records), "handle": len(door_records) * 2},
            "assemblies": {"primary_entry": ["door", "threshold", "handle"]},
        },
        "lightmap": str(lm_path) if lm_path else None,
        "lightmap_sha256": hst.sha256_file(lm_path) if lm_path else None,
        "collision": str(col_path),
        "collision_sha256": hst.sha256_file(col_path),
        "doors": str(doors_path),
        "doors_sha256": doors_sha,
        "props": None,
        "props_sha256": None,
        "scans_dir": str(a.scans),
        "material_profiles": mat_profiles,
        "master_sha256": hst.sha256_file(a.out / "master.glb"),
        "shell_finish": finish,
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            "interactive_doors.py": hst.sha256_file(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": hst.sha256_file(Path(hst.__file__)),
            "shell_finish.py": hst.sha256_file(Path(shell_finish.__file__)),
            "shell_joinery.py": hst.sha256_file(Path(sj.__file__)),
            "furnished_contacts.py": hst.sha256_file(HERE / "furnished_contacts.py"),
            "lightmap_seams.py": hst.sha256_file(HERE / "lightmap_seams.py"),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (a.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print("WROTE", a.out / "master.glb", flush=True)


if __name__ == "__main__":
    main()
