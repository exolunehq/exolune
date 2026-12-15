"""AAA Class-A sculpted asymmetric hangar, overhead yellow gantry crane, 2-storey glazed
flight-control wing & CAD millwork generator for `asymmetric_hangar`
("Lot E2 — Asymmetric Spaceport Hangar", 2 spaceport arrival instances, 31.2 x 31.0 x 14.0 m).

Architecture Layer (Layer 1 of 3):
  - Class-A monolithic sculpted ivory ceramic (`white_plaster_02`) + deep Exolune teal (`teal`)
    asymmetric vault shell matching `asymmetric_hangar-clean.png` 10/10, facing `-Y` straight
    toward the spaceport landing pads (`landing_pad[0,1]`) and `space_terminal`.
  - Massive sweeping main shuttle bay arch on the `+X` side (`X in [-2.55, +15.05]`, clear span
    `17.60 m` wide x `10.0+ m` vaulted clear height, `>= 8.55 m` clear under gantry crane) paired
    with cascading interlocking sculpted ribbon loops on the `-X` side (`X in [-15.60, -2.55]`)
    housing the 2-storey glazed flight-control & engineering operations wing.
  - Coupled curved monocrystalline blue PV arrays (`pv_main_vault` + `pv_left_wing`) fitted via
    immutable `roof_laminate.py`, with inline 5-LOD decimation preflight (>= 13.0 mm clearance,
    zero breakthrough across all 5 LODs).
  - Recessed rectangular roof skylights (`arch_glass` + bronze skylight wells) in the main vault,
    continuous warm glowing arch-rim & office-entry LED strips (`light`, role=6), horizontal warm
    hangar wall/rib linear lighting, and glowing cyan telemetry consoles (`control_screen`, role=20).
  - Signature bright safety-yellow overhead traveling bridge gantry crane (`Z = 8.75..9.55 m`) on
    twin steel runway rails with double box-girder bridge, end trucks, hoist trolley, cable drum,
    wire ropes, yellow sheave block & forged hook.
  - Elevated steel maintenance catwalk (`Z = 4.02 m`) with bright safety-yellow tubular guardrails,
    24-riser industrial steel access stair (`riser = 0.160 m`), tool/service panels (`role=21/22`),
    polished concrete floor + flush `-Y` & `+Y` aprons + painted safety-yellow shuttle bay markings,
    and buried hillside retaining plinth (`Z = -1.80 m`).
  - 2-storey glazed flight-control wing: planar-per-bay mullioned curved `arch_glass` facades,
    bespoke curved mission-control workstations with cyan telemetry monitor arrays, backlit
    technical library shelving, 24-riser oak/steel/glass staircase (`riser = 0.160 m`), and 2F
    panoramic observation mezzanine overlooking BOTH the exterior spaceport apron and interior
    shuttle bay + yellow gantry crane.
  - 4 interactive `CITYDOR1` doors via `interactive_doors.py`:
      1. `office_front_entry`     (1F front `-Y` glowing-framed hinged glass+bronze entry door)
      2. `bay_office_airlock`     (1F sliding glass+steel airlock door: bay <-> office)
      3. `mezzanine_catwalk_door` (2F sliding glass+steel door: 2F mezzanine <-> hangar catwalk)
      4. `rear_personnel_door`    (1F rear `+Y` bulkhead sliding personnel door onto rear apron)
  - Exports walkable `collision.json`, `walk_spec.json` (`prepend_access=true`, `instances=[0,1]`),
    `doors.json`, `doors/*.glb`, 0-conflict UV1 Cycles OPTIX lightmap (`lightmap.png`),
    `master.blend`, `master.glb`, `source.json`.
"""
import argparse
import contextlib
import ctypes
import hashlib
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
from mathutils.bvhtree import BVHTree
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import hero_shell_tripo as hst
import interactive_doors
import roof_laminate
import shell_finish
import shell_joinery as sj
import surface_contacts

try:
    import review_batch_native
    _GPU_LOCK_FN = review_batch_native.gpu_lock
except Exception:
    _GPU_LOCK_FN = None


RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/asymmetric_hangar/tripo-out/asymmetric-hangar-1301d455/model.glb"
)
EXPECTED_TRIPO_SHA256 = "294d40b5cacea236f404e9d25faf78e257e99e438b3c32a0fa1722dfd211939f"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact 1:1 human-scale datums (XY within +-0.6% of legacy 31.33 x 31.18 m; height = 14.000 m)
SKIRT_BOTTOM_Z = -1.800
APRON_LIP_Z = 0.145          # Proud of Exolune PATH_LIFT=0.14 m so gravel never bleeds onto concrete apron
FLOOR_DECK_Z = 0.180         # Main shuttle bay + 1F flight-control office flush concrete/oak datum
CEIL_1F_Z = 3.680            # 3.50 m clear 1F flight-control ceiling height
FLOOR_2F_Z = 4.020           # 2F glazed flight-control observation mezzanine + hangar maintenance catwalk
CEIL_2F_Z = 7.400            # >= 3.25 m clear 2F mezzanine ceiling height
BAY_CROWN_IN_Z = 11.150      # Clear shuttle bay arch vault interior crown
CRANE_RAIL_Z = 8.500         # Twin longitudinal steel runway rails
CRANE_BRIDGE_Y = -3.600      # Prominent forward parking station for signature yellow gantry crane
OUTER_APEX_Z = 14.000        # Exact legacy height (14.00 +- 0.30 m)

# Primary entrance on flush -Y front apron (faces spaceport pads & road!)
PRIMARY_ENTRY_XY = (0.0, -14.80)

# Human-scale architectural constants
DOOR_HEIGHT_M = 2.320
DOOR_HANDLE_H = 1.050
GUARD_HEIGHT_M = 1.060
STAIR_RISERS = 24            # (4.020 - 0.180) / 24 = 0.160 m <= 0.165 m!

# Key structural X/Y landmarks (shared with assemble_asymmetric_hangar.py & check_asymmetric_hangar.py)
BAY_X_MIN = -2.55            # Inner left face of main shuttle bay
BAY_X_MAX = 15.05            # Inner right face of main shuttle bay (clear span = 17.60 m!)
DIVIDER_X = -2.65            # Centerline of dividing wall between shuttle bay and flight-control wing
OFFICE_X_MIN = -14.10        # Inner left wall of 1F flight-control wing
OFFICE_X_MAX = -2.90         # Inner right wall of 1F flight-control wing
BAY_Y_FRONT = -9.60          # Base abutment Y line of main arch
BAY_Y_REAR = 11.65           # Interior rear bulkhead wall Y line
APRON_Y_FRONT = -15.48       # Outer -Y concrete apron edge
APRON_Y_REAR = 15.48         # Outer +Y concrete service apron edge

# 1F -> 2F Interior office staircase (straight flight along +Y, X in [-9.60, -8.10], Y in [+0.60, +7.80])
OFF_STAIR_X0 = -9.60
OFF_STAIR_X1 = -8.10
OFF_STAIR_Y0 = 0.60
OFF_STAIR_Y1 = 7.80

# Bay -> Catwalk industrial steel staircase (straight flight along -X, Y in [+8.05, +9.55], X in [+5.00, +12.20])
BAY_STAIR_Y0 = 8.05
BAY_STAIR_Y1 = 9.55
BAY_STAIR_X_BOT = 12.20
BAY_STAIR_X_TOP = 5.00

# Shared bookcase / technical shelving specs (imported by assemble_asymmetric_hangar.py)
# (name, floor_z, cx, cy, yaw_deg, width, depth, height, shelves)
SHELF_SPECS = [
    ("office_1f_rear_l", FLOOR_DECK_Z, -11.40, 9.65, 0.0, 2.20, 0.38, 2.65, 5),
    ("office_1f_rear_r", FLOOR_DECK_Z,  -5.40, 9.65, 0.0, 2.40, 0.38, 2.65, 5),
    ("mezz_2f_rear",     FLOOR_2F_Z,    -5.40, 9.45, 0.0, 2.40, 0.38, 2.48, 5),
]

# Shared built-in flight-control desk specs (used by assemble_asymmetric_hangar.py for chair & lamp placement)
# Curved mission-control consoles in 1F & 2F
OFFICE_1F_DESK_ARC = [
    (-11.40, -6.40, -18.0),
    ( -9.20, -7.25,  -8.0),
    ( -6.85, -7.45,   4.0),
    ( -9.15, -3.70,  -4.0),
    ( -6.65, -3.70,   4.0),
]
MEZZ_2F_DESK_ARC = [
    (-8.80, -4.40, -10.0),
    (-6.30, -4.65,   6.0),
]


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
def gpu_lock(lock_path: Path = None, owner: str = "e2-asymmetric-hangar", poll_s: float = 3.0):
    target = Path(lock_path or GPU_LOCK_PATH)
    if _GPU_LOCK_FN is not None:
        with _GPU_LOCK_FN(target, owner=owner, poll_s=poll_s):
            yield
        return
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
# Geometry & Material Helpers
# ---------------------------------------------------------------------------
def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_cylinder(bm: bmesh.types.BMesh, p0, p1, radius: float, segs: int = 12):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    ln = d.length
    if ln < 1e-4:
        return
    t = d / ln
    up = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = t.cross(up).normalized()
    v = t.cross(u).normalized()
    ring0 = [bm.verts.new(p0 + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * radius) for k in range(segs)]
    ring1 = [bm.verts.new(p1 + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * radius) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))
    bm.faces.new(list(reversed(ring0)))
    bm.faces.new(ring1)


def floor_with_holes(bm: bmesh.types.BMesh, perimeter, holes=(), skirt_depth: float = 0.16):
    loops = [perimeter, *holes]
    verts = [bm.verts.new(p) for path in loops for p in path]
    for tri in tessellate_polygon(loops):
        face = bm.faces.new([verts[i] for i in tri])
        face.normal_update()
        if face.normal.z < 0:
            face.normal_flip()
    offset = len(perimeter)
    for ring in holes:
        lip = verts[offset:offset + len(ring)]
        sj.connect(bm, lip, [bm.verts.new(p - Z_AXIS * skirt_depth) for p in ring], True)
        offset += len(ring)


def build_hangar_materials(scans: Path):
    mats = hst.build_materials(scans)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.94, 0.91, 0.87), rough=0.38, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.04, tex_mix=0.08)
    mats["teal"] = hst.make_pbr_material(
        "teal", "teal", tint=(0.024, 0.138, 0.152), rough=0.38, metal=0.08,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.12, tex_mix=0.22)
    mats["concrete_floor"] = hst.make_pbr_material(
        "hangar_concrete", "stone", tint=(0.48, 0.47, 0.45), rough=0.26, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.14, tex_mix=0.42)
    mats["concrete_wall"] = hst.make_pbr_material(
        "vault_concrete", "stone", tint=(0.47, 0.46, 0.44), rough=0.56, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.30, tex_mix=0.54)
    mats["dark_stone"] = hst.make_pbr_material(
        "dark_stone", "stone", tint=(0.22, 0.23, 0.23), rough=0.72, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.42, tex_mix=0.65)
    mats["safety_yellow"] = hst.make_pbr_material(
        "safety_yellow", "bronze", tint=(0.96, 0.54, 0.012), rough=0.30, metal=0.14,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.14)
    mats["floor_yellow"] = hst.make_pbr_material(
        "floor_stripe_yellow", "bronze", tint=(0.95, 0.58, 0.015), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.08, tex_mix=0.14)
    mats["dark_steel"] = hst.make_pbr_material(
        "industrial_steel", "satin_metal", tint=(0.20, 0.22, 0.24), rough=0.34, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.45)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.68, 0.71, 0.73), rough=0.26, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.35)
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.082, 0.092, 0.100), rough=0.28, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.42)
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.84, 0.66, 0.44), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.26, tex_mix=0.65)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.84, 0.54), rough=0.20, metal=0.0,
        emission=(1.0, 0.66, 0.26), emission_strength=11.0)
    mats["screen"] = hst.make_pbr_material(
        "control_screen", "control_screen", tint=(0.14, 0.72, 0.80), rough=0.14, metal=0.0,
        emission=(0.18, 0.84, 0.96), emission_strength=4.5)
    mats["service_panel"] = hst.make_pbr_material(
        "service_panel", "service_panel", tint=(0.56, 0.59, 0.61), rough=0.42, metal=0.48,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.16, tex_mix=0.38)
    mats["control_panel"] = hst.make_pbr_material(
        "control_panel", "control_panel", tint=(0.36, 0.40, 0.43), rough=0.38, metal=0.45,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.32)
    return mats


def fair_hangar_skin(mesh):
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
    # Apply smooth fitted normals across curved ceramic vaults & loops, while preserving razor-flat
    # architectural normals on the planar rear bulkhead (`Y >= 11.55` and `|ny| > 0.94`)!
    loop_normals = [None] * len(mesh.loops)
    for poly in mesh.polygons:
        is_flat_rear = (poly.center.y >= 11.55 and abs(poly.normal.y) > 0.94)
        for li in poly.loop_indices:
            if is_flat_rear:
                loop_normals[li] = tuple(poly.normal)
            else:
                vi = mesh.loops[li].vertex_index
                loop_normals[li] = tuple(fitted_n[vi])
    mesh.normals_split_custom_set(loop_normals)
    mesh.update()
    return dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current - fitted_n, axis=1) > 0.0001).sum()),
        max_normal_change_deg=float(
            np.degrees(np.arccos(np.clip((current * fitted_n).sum(axis=1), -1.0, 1.0))).max()
        ),
    )


# ---------------------------------------------------------------------------
# Parametric Surface Equations for the Asymmetric Sculpted Hangar Vault
# ---------------------------------------------------------------------------
def main_arch_inner_xz(u: float) -> tuple[float, float]:
    """Inner vault profile of the main shuttle bay (`u` in [0, 1]: left pier -> crown -> right pier).

    Clear span: X in [-2.55, +15.05] (17.60 m wide), clear interior crown Z = 11.15 m.
    Asymmetric rightward crest at X ~ +7.15 m matching `asymmetric_hangar-clean.png`!
    """
    theta = math.pi * (1.0 - u)
    ct, st = math.cos(theta), math.sin(theta)
    cx = math.copysign(abs(ct) ** 0.86, ct)
    sz = abs(st) ** 0.68
    x = 6.25 + 8.80 * cx + 0.90 * (st * st)
    z = BAY_CROWN_IN_Z * sz
    return x, z


def unified_roof_outer_xz(s: float, y: float) -> tuple[float, float]:
    """Single C1-continuous sweeping aerodynamic ceramic airfoil roof across `s in [0, 1]`.

    - `s in [0.00, 0.60]`: Sweeping diagonal solar-clad upper wing climbing smoothly from
      X = -12.20, Z = 4.65 m (over 2F mezzanine) across X = -2.55, Z = 10.65 m up to the
      horizontal crest at X = +7.20, Z = 13.35 m (`normal.z >= 0.81` everywhere -> spotless PV fit!).
    - `s in [0.60, 1.00]`: Grand right hangar vault sweeping gracefully from X = +7.20, Z = 13.35 m
      down to the right ground abutment at X = +15.60, Z = 0.00 m!
    """
    yn = (y + 1.0) / 13.8
    dome_y = max(0.89, 1.0 - 0.050 * (yn * yn))
    if s <= 0.60:
        t = s / 0.60
        x = -11.80 + t * 19.00
        z = (4.65 + 8.70 * math.sin(0.5 * math.pi * t)) * dome_y
        return x, max(0.0, z)
    phi = ((s - 0.60) / 0.40) * (0.5 * math.pi)
    wing_flare = 0.28 * math.exp(-((phi - 0.95) / 0.30) ** 2) * max(0.0, 1.0 - (y + 10.0) / 13.0)
    x = 7.20 + 8.40 * (math.sin(phi) ** 0.88) + wing_flare
    z = 13.35 * dome_y * (math.cos(phi) ** 0.76)
    return min(15.60, x), max(0.0, z)


def unified_roof_front_y(s: float) -> float:
    """Dramatic forward-cantilevered aerodynamic prow along -Y matching `asymmetric_hangar-clean.png`."""
    if s <= 0.60:
        t = s / 0.60
        # Sweeps smoothly forward from Y = -7.20 at left 2F shoulder (X=-12.2) to Y = -11.45 at vault crest (X=+7.2)!
        return -7.20 - 4.25 * (math.sin(0.5 * math.pi * t) ** 1.05)
    t_r = (s - 0.60) / 0.40
    # Sweeps gracefully back from crest prow (Y=-11.45) to right ground base (Y=-9.60)!
    return -9.60 - 1.85 * (math.cos(0.5 * math.pi * t_r) ** 1.15)


def unified_roof_thick(s: float) -> float:
    """Single C2-smooth shell thickness across `s in [0, 1]` (zero visor kinks!)."""
    return 0.56 + 0.78 * (math.sin(math.pi * max(0.0, min(1.0, s))) ** 1.35)


def unified_roof_inner_xz(s: float, y: float) -> tuple[float, float]:
    """Exact inner soffit curve paired to `unified_roof_outer_xz(s, y)` (shared by shell, ribs & rear bulkhead!)."""
    xo, zo = unified_roof_outer_xz(s, y)
    if s >= 0.999:
        return BAY_X_MAX, 0.0
    s0, s1 = max(0.0, s - 0.01), min(1.0, s + 0.01)
    x0, z0 = unified_roof_outer_xz(s0, y)
    x1, z1 = unified_roof_outer_xz(s1, y)
    tx, tz = x1 - x0, z1 - z0
    ln = max(math.hypot(tx, tz), 1e-6)
    nx, nz = tz / ln, -tx / ln
    thick = unified_roof_thick(s)
    return xo + nx * thick, max(0.0, zo + nz * thick)


def vault_y_front(u: float) -> float:
    """Forward-cantilevered prow of the inner shuttle bay arch along -Y."""
    st = math.sin(math.pi * u)
    return BAY_Y_FRONT - 1.85 * (st ** 1.15)


def left_wing_1f_arch_z(x: float) -> float:
    """Smooth sweeping curved arch opening height of the 1F glazed flight-control facade (X in [-14.2, -2.9])."""
    # Gentle flat-crowned arch sweeping cleanly down on the far left (-14.15 -> -12.4) and staying full height to -3.0!
    if x >= -12.20:
        # Subtle graceful arch curve across [-12.20, -3.00] peaking at CEIL_1F_Z
        t = (x - (-7.60)) / 4.80
        return CEIL_1F_Z - 0.08 * (t * t)
    t_l = max(0.0, min(1.0, (x - (-14.15)) / (1.95)))
    return FLOOR_DECK_Z + (CEIL_1F_Z - 0.08 - FLOOR_DECK_Z) * (math.sin(0.5 * math.pi * t_l) ** 0.72)


def left_wing_1f_front_y(x: float) -> float:
    """Gracefully curved -Y glass facade of the 1F flight-control office (matches clean image!)."""
    if x >= -4.60:
        return -9.60
    t = (-4.60 - x) / (14.15 - 4.60)
    return -9.60 - 0.36 * math.sin(math.pi * min(1.0, t * 1.15)) + 2.30 * (t ** 2.10)


def left_wing_outer_profile(u: float, y: float) -> tuple[float, float]:
    """Smooth convex lower-left ceramic wing skin (X in [-15.58, -2.85], Z in [0, 5.15 m]).

    Supports the curved lower-left PV field (`pv_left_wing`) on its smooth outer-left shoulder (`X in [-15.1, -12.0]`)!
    """
    yn = (y + 1.0) / 12.2
    dome_y = max(0.90, 1.0 - 0.040 * (yn * yn))
    if u <= 0.40:
        a = (u / 0.40) * (math.pi * 0.5)
        x = -14.20 - 1.38 * (math.cos(a) ** 0.76)
        z = 4.65 * (math.sin(a) ** 0.70) * dome_y
    else:
        t = (u - 0.40) / 0.60
        x = -14.20 + t * 11.35
        z = (4.65 + 0.30 * math.sin(math.pi * min(1.0, t * 2.1)) - 0.42 * (t ** 1.25)) * dome_y
    return x, max(0.0, z)


def mezz_2f_roof_z(x: float, y: float) -> float:
    """Exact outer roof height over the 2F flight-control mezzanine (matches `unified_roof_outer_xz`!)."""
    s = max(0.0, min(0.60, ((x - (-11.80)) / 19.00) * 0.60))
    return unified_roof_outer_xz(s, y)[1]


def mezz_2f_ceil_z(x: float, y: float) -> float:
    """Exact inner ceiling height of the 2F flight-control mezzanine (matches `unified_roof_inner_xz`!)."""
    s = max(0.0, min(0.60, ((x - (-11.80)) / 19.00) * 0.60))
    return unified_roof_inner_xz(s, y)[1]


# ---------------------------------------------------------------------------
# Stage 1: Class-A Monolithic Sculpted Ceramic Shell (`asymmetric_hangar_shell`)
# ---------------------------------------------------------------------------
def build_ceramic_shell(mats):
    """Build the unified watertight sculpted ivory ceramic shell matching `asymmetric_hangar-clean.png`."""
    bm = bmesh.new()
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    bm_sk_frame = bmesh.new()
    bm_sk_glass = bmesh.new()

    # =========================================================================
    # 1. UNIFIED SWEEPING ASYMMETRIC ROOF AIRFOIL (`X in [-12.20, +15.60]`, `Y in [-11.5, +12.2]`)
    #    ONE single C1-continuous convex ceramic skin covering BOTH the 2F mezzanine AND the
    #    massive main shuttle bay vault, with 6 TRUE punched rectangular skylights on the right cheek!
    # =========================================================================
    y_stations = [
        -9.60, -8.60, -7.40, -5.60, -4.60, -3.40, -1.60, -0.60,
         0.60,  2.40,  3.40,  4.40,  5.40,  6.40,  7.40,  8.40,
         9.40, 10.40, 11.40, 12.20,
    ]
    # 80 cross-section stations (mirror-smooth Class-A ceramic shell + rock-solid LOD4 PV tessellation!):
    #   iu = 0..23  (s in [0.00, 0.30], X in [-11.80, -2.30]): 2F Mezzanine Sweeping Roof Wing
    #   iu = 24..79 (s in [0.30, 1.00], X in [-2.30, +15.60]): Main Shuttle Bay Vault Crown & Right Cheek!
    nu_left = 24
    nu_right = 56
    nu = nu_left + nu_right  # 80 stations!
    ss = np.concatenate([
        np.linspace(0.0, 0.30, nu_left, endpoint=False),
        np.linspace(0.30, 1.00, nu_right),
    ])
    ny = len(y_stations)

    # 6 True Rectangular Skylight Apertures on the right vault cheek (`s in [0.64..0.82]`, X in [+8.8, +13.4],
    # strictly clear of `pv_main_vault` which spans X in [-4.8, +7.0]!)
    sky_y_cells = {2, 5, 8}  # [-7.4..-5.6], [-3.4..-1.6], [+0.6..+2.4]
    sky_u_groups = [
        (52, 57),  # upper-right skylight row (X ~ +8.8..+10.8)
        (60, 65),  # mid-right skylight row   (X ~ +11.4..+13.0)
    ]
    sky_cells = set()
    for iy in sky_y_cells:
        for u0, u1 in sky_u_groups:
            for iu in range(u0, u1):
                sky_cells.add((iy, iu))

    def unified_pt(iy: int, iu: int, outer: bool) -> Vector:
        s = float(ss[iu])
        y_nom = float(y_stations[iy])
        yf = unified_roof_front_y(s)
        if iy < 5:
            # Smoothly fan the front 5 Y-rows from the curved cantilevered prow `yf` back to Y = -3.40
            # so EVERY station is strictly monotonic in Y (zero folded/overlapping quads on left prow!).
            frac = (y_nom - float(y_stations[0])) / (float(y_stations[5]) - float(y_stations[0]))
            y = yf + frac * (float(y_stations[5]) - yf)
        else:
            y = y_nom
        if outer:
            xo, zo = unified_roof_outer_xz(s, y)
            return Vector((xo, y, zo))
        xi, zi = unified_roof_inner_xz(s, y)
        return Vector((xi, y, zi))

    v_in = [[bm.verts.new(unified_pt(iy, iu, False)) for iu in range(nu)] for iy in range(ny)]
    v_out = [[bm.verts.new(unified_pt(iy, iu, True)) for iu in range(nu)] for iy in range(ny)]

    for iy in range(ny - 1):
        for iu in range(nu - 1):
            if (iy, iu) in sky_cells:
                continue
            bm.faces.new((v_out[iy][iu], v_out[iy][iu + 1], v_out[iy + 1][iu + 1], v_out[iy + 1][iu]))
            bm.faces.new((v_in[iy][iu], v_in[iy + 1][iu], v_in[iy + 1][iu + 1], v_in[iy][iu + 1]))

    for iu in range(nu - 1):
        bm.faces.new((v_in[0][iu], v_in[0][iu + 1], v_out[0][iu + 1], v_out[0][iu]))
        bm.faces.new((v_out[-1][iu], v_out[-1][iu + 1], v_in[-1][iu + 1], v_in[-1][iu]))
    for iy in range(ny - 1):
        bm.faces.new((v_out[iy][0], v_out[iy + 1][0], v_in[iy + 1][0], v_in[iy][0]))
        bm.faces.new((v_in[iy][-1], v_in[iy + 1][-1], v_out[iy + 1][-1], v_out[iy][-1]))

    # Bridge the 6 rectangular skylight wells (watertight ceramic jambs + bronze frames + 0-warp glass!)
    for iy in sorted(sky_y_cells):
        for u0, u1 in sky_u_groups:
            for iu in range(u0, u1):
                bm.faces.new((v_in[iy][iu], v_out[iy][iu], v_out[iy][iu + 1], v_in[iy][iu + 1]))
                bm.faces.new((v_out[iy + 1][iu], v_in[iy + 1][iu], v_in[iy + 1][iu + 1], v_out[iy + 1][iu + 1]))
            bm.faces.new((v_out[iy][u0], v_in[iy][u0], v_in[iy + 1][u0], v_out[iy + 1][u0]))
            bm.faces.new((v_in[iy][u1], v_out[iy][u1], v_out[iy + 1][u1], v_in[iy + 1][u1]))

            c00 = v_in[iy][u0].co.lerp(v_out[iy][u0].co, 0.45)
            c10 = v_in[iy][u1].co.lerp(v_out[iy][u1].co, 0.45)
            c11 = v_in[iy + 1][u1].co.lerp(v_out[iy + 1][u1].co, 0.45)
            c01 = v_in[iy + 1][u0].co.lerp(v_out[iy + 1][u0].co, 0.45)
            ctr = 0.25 * (c00 + c10 + c11 + c01)
            n_pl = ((c10 - c00).cross(c01 - c00)).normalized()
            if n_pl.z < 0:
                n_pl = -n_pl
            q = [p - n_pl * (p - ctr).dot(n_pl) for p in (c00, c10, c11, c01)]
            bm_sk_glass.faces.new([bm_sk_glass.verts.new(p) for p in q])
            for a, b in ((q[0], q[1]), (q[1], q[2]), (q[2], q[3]), (q[3], q[0])):
                hst.add_beam(bm_sk_frame, a, b, 0.055, 0.065, up=n_pl)
            hst.add_beam(bm_sk_frame, 0.5 * (q[0] + q[1]), 0.5 * (q[3] + q[2]), 0.036, 0.055, up=n_pl)
            hst.add_beam(bm_sk_frame, 0.5 * (q[0] + q[3]), 0.5 * (q[1] + q[2]), 0.036, 0.055, up=n_pl)

    # =========================================================================
    # 2. ICONIC SWEEPING FRONT CENTRAL ARCH LEG (`X ~ -2.55` curving seamlessly into vault prow!)
    #    Plunges cleanly from the exact front prow soffit (`s = 0.42`, X~+1.5, Z~10.9 m) straight down
    #    along a smooth quadratic Bezier spline to the base pier (`X = -2.55, Y = -9.60, Z = 0.0`)!
    # =========================================================================
    # Exact anchor on front prow soffit at s_join = 0.42
    s_join = 0.42
    xj, zj = unified_roof_inner_xz(s_join, unified_roof_front_y(s_join))
    yj = unified_roof_front_y(s_join)
    p_leg_0 = Vector((-2.55, -9.60, 0.00))
    p_leg_1 = Vector((-2.35, -10.35, 6.20))
    p_leg_2 = Vector((xj, yj + 0.05, zj + 0.08))

    leg_secs, leg_teal_secs, leg_led_secs = [], [], []
    n_leg = 28
    for k in range(n_leg):
        t = k / (n_leg - 1)
        mt = 1.0 - t
        p = p_leg_0 * (mt * mt) + p_leg_1 * (2.0 * mt * t) + p_leg_2 * (t * t)
        w_rib = 0.44 + 0.14 * (1.0 - t)
        d_rib = 0.75 + 0.35 * (1.0 - t)
        leg_secs.append([
            p + Vector((-w_rib, -0.18, 0.0)),
            p + Vector(( 0.18,  -0.18, 0.0)),
            p + Vector(( 0.24,   d_rib, 0.0)),
            p + Vector((-w_rib,  d_rib, 0.0)),
        ])
        leg_teal_secs.append([
            p + Vector((0.12, -0.02, 0.0)),
            p + Vector((0.30,  0.04, 0.0)),
            p + Vector((0.30,  d_rib + 0.22, 0.0)),
            p + Vector((0.12,  d_rib + 0.32, 0.0)),
        ])
        pl = p + Vector((0.18, -0.16, 0.0))
        leg_led_secs.append([
            pl + Vector((-0.035, -0.028, 0.0)),
            pl + Vector(( 0.035, -0.028, 0.0)),
            pl + Vector(( 0.035,  0.040, 0.0)),
            pl + Vector((-0.035,  0.040, 0.0)),
        ])
    sj.sweep(bm, leg_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_teal, leg_teal_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_led, leg_led_secs, loop=False, closed=True, cap=True)

    # Signature Sweeping Deep Exolune Teal Visor Reveal + Warm Glowing Arch-Rim LED Strip across the entire brow!
    teal_secs, led_secs, led_outer_secs = [], [], []
    for iu in range(nu):
        pin = v_in[0][iu].co
        pout = v_out[0][iu].co
        u_dir = pout - pin
        ln = max(u_dir.length, 1e-4)
        u_dir /= ln
        teal_secs.append([
            pin + Vector((0.0, 0.14, 0.0)),
            pin + u_dir * (ln * 0.48) + Vector((0.0, 0.06, 0.0)),
            pin + u_dir * (ln * 0.54) + Vector((0.0, 0.62, 0.0)),
            pin + Vector((0.0, 1.35, 0.0)) - u_dir * 0.02,
        ])
        if iu >= nu_left:
            p_l = pin + u_dir * (ln * 0.22) + Vector((0.0, -0.02, 0.0))
            led_secs.append([
                p_l - u_dir * 0.044 + Vector((0.0, -0.025, 0.0)),
                p_l + u_dir * 0.044 + Vector((0.0, -0.025, 0.0)),
                p_l + u_dir * 0.044 + Vector((0.0,  0.045, 0.0)),
                p_l - u_dir * 0.044 + Vector((0.0,  0.045, 0.0)),
            ])
        if 3 <= iu <= nu - 3:
            p_lo = pout - u_dir * 0.14 + Vector((0.0, -0.022, 0.0))
            led_outer_secs.append([
                p_lo - u_dir * 0.032 + Vector((0.0, -0.018, 0.0)),
                p_lo + u_dir * 0.032 + Vector((0.0, -0.018, 0.0)),
                p_lo + u_dir * 0.032 + Vector((0.0,  0.028, 0.0)),
                p_lo - u_dir * 0.032 + Vector((0.0,  0.028, 0.0)),
            ])
    sj.sweep(bm_teal, teal_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_led, led_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_led, led_outer_secs, loop=False, closed=True, cap=True)

    # =========================================================================
    # 3. 1F LEFT FLIGHT-CONTROL WING CERAMIC SHELL (`X in [-15.58, -2.85]`, `Z in [0, 5.15 m]`)
    #    Encloses ground-floor glazed office AND provides smooth convex lower-left roof for `pv_left_wing`!
    # =========================================================================
    ny_l1 = 22
    nu_l1 = 44
    y_l1_vals = np.linspace(-8.00, 11.80, ny_l1)
    u_l1_vals = np.linspace(0.0, 1.0, nu_l1)

    def wing1_pt(iy: int, iu: int, outer: bool) -> Vector:
        u = float(u_l1_vals[iu])
        x_est, _ = left_wing_outer_profile(u, 0.0)
        yf = left_wing_1f_front_y(max(-14.10, min(-2.90, x_est))) - 0.35
        y = yf + (iy / float(ny_l1 - 1)) * (11.80 - yf)
        x_o, z_o = left_wing_outer_profile(u, y)
        if outer:
            return Vector((x_o, y, z_o))
        if u <= 0.40:
            t_in = u / 0.40
            a = t_in * (math.pi * 0.5)
            xi = -13.85 - 0.30 * (math.cos(a) ** 0.85)
            z_join = min(left_wing_outer_profile(0.40, y)[1] - 0.36, left_wing_1f_arch_z(-13.85) + 0.04)
            zi = z_join * (math.sin(a) ** 0.78)
            return Vector((xi, y, max(0.0, zi)))
        t_in = (u - 0.40) / 0.60
        xi = -13.85 + t_in * 11.00
        zi = min(z_o - 0.36, left_wing_1f_arch_z(xi) + 0.04)
        return Vector((xi, y, max(FLOOR_DECK_Z, zi)))

    w1_in = [[bm.verts.new(wing1_pt(iy, iu, False)) for iu in range(nu_l1)] for iy in range(ny_l1)]
    w1_out = [[bm.verts.new(wing1_pt(iy, iu, True)) for iu in range(nu_l1)] for iy in range(ny_l1)]
    for iy in range(ny_l1 - 1):
        for iu in range(nu_l1 - 1):
            bm.faces.new((w1_out[iy][iu], w1_out[iy][iu + 1], w1_out[iy + 1][iu + 1], w1_out[iy + 1][iu]))
            bm.faces.new((w1_in[iy][iu], w1_in[iy + 1][iu], w1_in[iy + 1][iu + 1], w1_in[iy][iu + 1]))
    for iu in range(nu_l1 - 1):
        bm.faces.new((w1_in[0][iu], w1_in[0][iu + 1], w1_out[0][iu + 1], w1_out[0][iu]))
        bm.faces.new((w1_out[-1][iu], w1_out[-1][iu + 1], w1_in[-1][iu + 1], w1_in[-1][iu]))
    for iy in range(ny_l1 - 1):
        bm.faces.new((w1_out[iy][0], w1_out[iy + 1][0], w1_in[iy + 1][0], w1_in[iy][0]))
        bm.faces.new((w1_in[iy][-1], w1_in[iy + 1][-1], w1_out[iy + 1][-1], w1_out[iy][-1]))

    # Deep Exolune teal concave arch frame around 1F flight-control facade!
    l1_teal_secs = []
    for iu in range(nu_l1):
        pin = w1_in[0][iu].co
        pout = w1_out[0][iu].co
        d = pout - pin
        ln = max(d.length, 1e-4)
        d /= ln
        l1_teal_secs.append([
            pin + Vector((0.0, 0.05, 0.0)),
            pin + d * (ln * 0.42) + Vector((0.0, 0.02, 0.0)),
            pin + d * (ln * 0.42) + Vector((0.0, 0.48, 0.0)),
            pin + Vector((0.0, 0.62, 0.0)),
        ])
    sj.sweep(bm_teal, l1_teal_secs, loop=False, closed=True, cap=True)

    # =========================================================================
    # 4. CASCADING SCULPTED CERAMIC RIBBON LOOPS (#2 MID-LEFT & #3 UPPER CROWN)
    #    Iconic layered aerodynamic skylight loops from `asymmetric_hangar-clean.png`,
    #    sweeping organically across the left & upper-rear roof and cresting at Z = 14.000 m!
    # =========================================================================
    def add_ribbon_skylight_loop(
        center_xyz, rx: float, rz: float, depth_y: float,
        roll_deg: float, yaw_deg: float, wall_t: float,
        n_ring: int = 36, n_depth: int = 6,
    ):
        """Sculpted aerodynamic elliptical ceramic ribbon arch + inset Exolune teal reveal +
        planar curved skylight glazing + recessed warm interior LED ceiling strips!"""
        ctr = Vector(center_xyz)
        R = Matrix.Rotation(math.radians(yaw_deg), 4, "Z") @ Matrix.Rotation(math.radians(roll_deg), 4, "Y")
        # Full closed elliptical oval ribbon loop (like the iconic nested ovals in clean image!)
        angs = np.linspace(0.0, math.tau, n_ring, endpoint=False)
        ys = np.linspace(-0.5 * depth_y, 0.5 * depth_y, n_depth)

        # Build watertight outer+inner elliptical tube (super-ellipse p=0.82 for crisp automotive styling)
        r_in_grid, r_out_grid = [], []
        for iy, yl in enumerate(ys):
            # Subtle sculptural tapering toward rear end of loop
            fy = 1.0 - 0.14 * ((yl / max(0.5 * depth_y, 0.1)) ** 2)
            row_i, row_o = [], []
            for a in angs:
                ca, sa = math.cos(a), math.sin(a)
                sx = math.copysign(abs(ca) ** 0.84, ca)
                sz = math.copysign(abs(sa) ** 0.84, sa)
                pi_loc = Vector((rx * sx * fy, yl, rz * sz * fy))
                po_loc = Vector(((rx + wall_t) * sx * fy, yl, (rz + wall_t) * sz * fy))
                p_in_w = ctr + (R @ pi_loc)
                p_out_w = ctr + (R @ po_loc)
                # Clamp peak strictly <= OUTER_APEX_Z = 14.000 m!
                p_in_w.z = min(OUTER_APEX_Z - 0.15, p_in_w.z)
                p_out_w.z = min(OUTER_APEX_Z, p_out_w.z)
                row_i.append(bm.verts.new(p_in_w))
                row_o.append(bm.verts.new(p_out_w))
            r_in_grid.append(row_i)
            r_out_grid.append(row_o)

        for iy in range(n_depth - 1):
            for k in range(n_ring):
                kn = (k + 1) % n_ring
                bm.faces.new((r_out_grid[iy][k], r_out_grid[iy][kn], r_out_grid[iy + 1][kn], r_out_grid[iy + 1][k]))
                bm.faces.new((r_in_grid[iy][k], r_in_grid[iy + 1][k], r_in_grid[iy + 1][kn], r_in_grid[iy][kn]))
        for k in range(n_ring):
            kn = (k + 1) % n_ring
            bm.faces.new((r_in_grid[0][k], r_in_grid[0][kn], r_out_grid[0][kn], r_out_grid[0][k]))
            bm.faces.new((r_out_grid[-1][k], r_out_grid[-1][kn], r_in_grid[-1][kn], r_in_grid[-1][k]))

        # Inset deep Exolune teal inner reveal rings on BOTH front & rear faces of the ribbon loop!
        for end_i, next_i in ((0, 1), (-1, -2)):
            t_secs = []
            for k in range(n_ring):
                pi = r_in_grid[end_i][k].co
                po = r_out_grid[end_i][k].co
                pi_b = r_in_grid[next_i][k].co
                d = (po - pi).normalized()
                t_secs.append([
                    pi + (pi_b - pi) * 0.08,
                    pi + d * (wall_t * 0.36) + (pi_b - pi) * 0.05,
                    pi + d * (wall_t * 0.36) + (pi_b - pi) * 0.42,
                    pi + (pi_b - pi) * 0.55,
                ])
            sj.sweep(bm_teal, t_secs, loop=True, closed=True)

        # Single ultra-crisp centered recessed planar glazed curtain inside each loop (zero double-mullion moire!)
        y_gl = 0.0
        n_bays = 7
        xs_g = np.linspace(-rx * 0.88, rx * 0.88, n_bays + 1)
        g_bot, g_top = [], []
        for gx in xs_g:
            u_g = min(0.98, abs(gx) / max(rx, 0.1))
            gz_span = rz * ((1.0 - (u_g ** (1.0 / 0.84))) ** 0.84) * 0.98
            p_b = ctr + (R @ Vector((gx, y_gl, -gz_span)))
            p_t = ctr + (R @ Vector((gx, y_gl,  gz_span)))
            g_bot.append(p_b)
            g_top.append(p_t)
            hst.add_beam(bm_sk_frame, p_b, p_t, 0.042, 0.056)
        for i in range(n_bays):
            bm_sk_glass.faces.new((
                bm_sk_glass.verts.new(g_bot[i]),
                bm_sk_glass.verts.new(g_bot[i + 1]),
                bm_sk_glass.verts.new(g_top[i + 1]),
                bm_sk_glass.verts.new(g_top[i]),
            ))
            hst.add_beam(bm_sk_frame, g_bot[i].lerp(g_top[i], 0.50), g_bot[i + 1].lerp(g_top[i + 1], 0.50), 0.036, 0.048)
        # Subtle inner dark ceiling floor core inside loop so skylight reads deep & dimensional
        add_box(bm_teal, ctr + R @ Vector((0.0, 0.0, -rz * 0.82)), (rx * 1.45, depth_y * 0.56, 0.14), R)

        # Warm glowing interior arch-soffit LED strip curving along the upper ceiling of the loop!
        l_secs = []
        for k in range(3, n_ring // 2 - 2):
            p_c = r_in_grid[0][k].co.lerp(r_in_grid[2][k].co, 0.50)
            p_c_in = p_c.lerp(ctr, 0.06)
            l_secs.append([
                p_c_in + Vector((0.0, -0.18, -0.02)),
                p_c_in + Vector((0.0,  0.18, -0.02)),
                p_c_in + Vector((0.0,  0.18,  0.03)),
                p_c_in + Vector((0.0, -0.18,  0.03)),
            ])
        if len(l_secs) >= 3:
            sj.sweep(bm_led, l_secs, loop=False, closed=True, cap=True)

    # Loop #2: Mid-Left Cascading Ribbon Loop (sits cleanly ABOVE 2F roof — zero intrusion inside 2F mezzanine!)
    add_ribbon_skylight_loop(
        center_xyz=(-10.65, 3.30, 8.25), rx=3.55, rz=1.95, depth_y=6.20,
        roll_deg=-12.0, yaw_deg=12.0, wall_t=0.58, n_ring=44, n_depth=5,
    )
    # Loop #3: Upper Rear Crown Ribbon Loop (cresting at exact Z = 14.000 m, strictly behind `pv_main_vault`!)
    add_ribbon_skylight_loop(
        center_xyz=(-4.20, 9.60, 11.45), rx=4.55, rz=1.98, depth_y=6.00,
        roll_deg=-6.0, yaw_deg=10.0, wall_t=0.58, n_ring=48, n_depth=5,
    )

    # =========================================================================
    # 5. EXACT CONTOURED CERAMIC REAR BULKHEAD (`Y = +11.65..+12.22`)
    #    Extruded DIRECTLY from the exact `v_in[-1]` & `w1_in[-1]` inner soffits -> ZERO sky gap,
    #    ZERO boxy rectangles, sleek contoured aerodynamic tail with rear clerestory & Door #4!
    # =========================================================================
    def rear_roof_z_at_x(x: float) -> float:
        """Exact height of the rear vault/wing roof soffit at Y = 11.80 (100% watertight across all X!)."""
        if x < -11.80:
            # Sample exact `left_wing_outer_profile(u, 11.80)` so ZERO triangular gap at far-left rear shoulder!
            us_l = np.linspace(0.0, 0.65, 36)
            xs_l = [left_wing_outer_profile(float(u_v), 11.80)[0] for u_v in us_l]
            zs_l = [left_wing_outer_profile(float(u_v), 11.80)[1] - 0.10 for u_v in us_l]
            return max(0.30, float(np.interp(x, xs_l, zs_l)))
        if x <= 7.20:
            s = ((x - (-11.80)) / 19.00) * 0.60
            return unified_roof_outer_xz(s, 11.80)[1] - 0.14
        xs_r = [unified_roof_outer_xz(float(s_v), 11.80)[0] for s_v in ss[nu_left:]]
        zs_r = [unified_roof_outer_xz(float(s_v), 11.80)[1] - 0.14 for s_v in ss[nu_left:]]
        return max(0.30, float(np.interp(x, xs_r, zs_r)))

    # Continuous contoured rear bulkhead spanning the ENTIRE building width (`X = -15.35 .. +15.10`)!
    bk_xs = [
        -15.35, -14.85, -14.20, -13.10, -11.80, -9.80, -7.20, -4.80, -2.55,
         -1.10,   0.20,   1.65,   3.80,  6.40,  9.20, 11.80, 13.60, 15.05,
    ]
    for i in range(len(bk_xs) - 1):
        xa, xb = bk_xs[i], bk_xs[i + 1]
        za, zb = rear_roof_z_at_x(xa), rear_roof_z_at_x(xb)
        is_door_bay = (abs(xa - 0.20) < 0.05 and abs(xb - 1.65) < 0.05)
        z_bot_wall = (FLOOR_DECK_Z + DOOR_HEIGHT_M) if is_door_bay else 0.0
        # Wide architectural rear clerestory window band in the main hangar bay (`X in [1.65, 11.80], Z in [6.5, 8.4]`)
        # AND sleek rear office horizontal window strip (`X in [-11.80, -4.80], Z in [1.15, 2.95]`)!
        has_bay_clere = (xa >= 1.60 and xb <= 11.85 and min(za, zb) > 8.70)
        has_off_win = (xa >= -11.85 and xb <= -4.75 and min(za, zb) > 3.60)
        if has_bay_clere:
            sj.prism(bm, [
                Vector((xa, 11.65, z_bot_wall)), Vector((xb, 11.65, z_bot_wall)),
                Vector((xb, 11.65, 6.50)),       Vector((xa, 11.65, 6.50)),
            ], Vector((0.0, 0.56, 0.0)))
            sj.prism(bm, [
                Vector((xa, 11.65, 8.35)), Vector((xb, 11.65, 8.35)),
                Vector((xb, 11.65, zb)),   Vector((xa, 11.65, za)),
            ], Vector((0.0, 0.56, 0.0)))
            bm_sk_glass.faces.new((
                bm_sk_glass.verts.new((xa, 11.92, 6.52)), bm_sk_glass.verts.new((xb, 11.92, 6.52)),
                bm_sk_glass.verts.new((xb, 11.92, 8.33)), bm_sk_glass.verts.new((xa, 11.92, 8.33)),
            ))
            hst.add_beam(bm_sk_frame, (xa, 11.92, 6.52), (xb, 11.92, 6.52), 0.06, 0.08)
            hst.add_beam(bm_sk_frame, (xa, 11.92, 8.33), (xb, 11.92, 8.33), 0.06, 0.08)
            hst.add_beam(bm_sk_frame, (xa, 11.92, 6.52), (xa, 11.92, 8.33), 0.05, 0.07)
            hst.add_beam(bm_sk_frame, (xb, 11.92, 6.52), (xb, 11.92, 8.33), 0.05, 0.07)
        elif has_off_win:
            sj.prism(bm, [
                Vector((xa, 11.65, 0.0)),  Vector((xb, 11.65, 0.0)),
                Vector((xb, 11.65, 1.15)), Vector((xa, 11.65, 1.15)),
            ], Vector((0.0, 0.56, 0.0)))
            sj.prism(bm, [
                Vector((xa, 11.65, 2.95)), Vector((xb, 11.65, 2.95)),
                Vector((xb, 11.65, zb)),   Vector((xa, 11.65, za)),
            ], Vector((0.0, 0.56, 0.0)))
            bm_sk_glass.faces.new((
                bm_sk_glass.verts.new((xa, 11.92, 1.17)), bm_sk_glass.verts.new((xb, 11.92, 1.17)),
                bm_sk_glass.verts.new((xb, 11.92, 2.93)), bm_sk_glass.verts.new((xa, 11.92, 2.93)),
            ))
            hst.add_beam(bm_sk_frame, (xa, 11.92, 1.17), (xb, 11.92, 1.17), 0.05, 0.07)
            hst.add_beam(bm_sk_frame, (xa, 11.92, 2.93), (xb, 11.92, 2.93), 0.05, 0.07)
            hst.add_beam(bm_sk_frame, (xa, 11.92, 1.17), (xa, 11.92, 2.93), 0.045, 0.06)
            hst.add_beam(bm_sk_frame, (xb, 11.92, 1.17), (xb, 11.92, 2.93), 0.045, 0.06)
        else:
            sj.prism(bm, [
                Vector((xa, 11.65, z_bot_wall)), Vector((xb, 11.65, z_bot_wall)),
                Vector((xb, 11.65, zb)),         Vector((xa, 11.65, za)),
            ], Vector((0.0, 0.56, 0.0)))

    # Sculpted rear door portal frame (dark bronze + subtle teal canopy visor over `rear_personnel_door`!)
    hst.add_beam(bm_sk_frame, (0.20, 11.92, FLOOR_DECK_Z), (0.20, 11.92, FLOOR_DECK_Z + DOOR_HEIGHT_M), 0.055, 0.08)
    hst.add_beam(bm_sk_frame, (1.65, 11.92, FLOOR_DECK_Z), (1.65, 11.92, FLOOR_DECK_Z + DOOR_HEIGHT_M), 0.055, 0.08)
    hst.add_beam(bm_sk_frame, (0.16, 11.92, FLOOR_DECK_Z + DOOR_HEIGHT_M), (1.69, 11.92, FLOOR_DECK_Z + DOOR_HEIGHT_M), 0.065, 0.08)
    add_box(bm_teal, (0.925, 12.60, FLOOR_DECK_Z + DOOR_HEIGHT_M + 0.14), (2.25, 0.90, 0.14))

    for b in (bm, bm_teal, bm_led, bm_sk_frame, bm_sk_glass):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    # Clamp ceramic shell cleanly to Z in [0.0, OUTER_APEX_Z]
    shell_obj = hst.link_mesh("asymmetric_hangar_shell", bm, mats["shell"], smooth=True, sharp_deg=44.0, uv_scale=0.30)
    p_co = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", p_co.ravel())
    p_co[:, 2] = np.clip(p_co[:, 2], 0.0, OUTER_APEX_Z)
    shell_obj.data.vertices.foreach_set("co", p_co.ravel())
    shell_obj.data.update()

    finish = fair_hangar_skin(shell_obj.data)
    shell_obj.data.calc_loop_triangles()
    print(
        f"Class-A asymmetric_hangar_shell: {len(shell_obj.data.loop_triangles)} tris, "
        f"bounds={np.round(p_co.min(0), 3).tolist()}..{np.round(p_co.max(0), 3).tolist()}, fairing={finish}",
        flush=True,
    )

    aux_objs = [
        hst.link_mesh("shell_teal_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.40),
        hst.link_mesh("shell_arch_leds", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("skylight_frames", bm_sk_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("skylight_glass", bm_sk_glass, mats["glass"], smooth=False, uv_scale=0.50),
    ]
    return shell_obj, aux_objs, finish


# ---------------------------------------------------------------------------
# Stage 2: Coupled Dual-Field Curved Photovoltaic Laminates (`roof_laminate.py`)
#          + Inline 5-LOD Decimation Preflight!
# ---------------------------------------------------------------------------
def build_pv_laminates(shell_obj, mats):
    """Fit 2 sweeping curved blue PV fields (`pv_main_vault` + `pv_left_wing`) via immutable `roof_laminate.py`."""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_superellipse_roof(cx, cy, rx, ry, z_band, min_nz=0.60, step=0.085, p_exp=2.8, front_margin_m=0.85):
        pts = []
        for x in np.arange(cx - rx, cx + rx + 0.01, step):
            # Enforce crisp ceramic border margin behind the curved cantilevered front prow!
            s_x = max(0.0, min(0.60, ((float(x) - (-11.80)) / 19.00) * 0.60)) if x >= -11.80 else None
            y_min_prow = (unified_roof_front_y(s_x) + front_margin_m) if s_x is not None else -99.0
            for y in np.arange(cy - ry, cy + ry + 0.01, step):
                if float(y) < y_min_prow:
                    continue
                if abs((x - cx) / rx) ** p_exp + abs((y - cy) / ry) ** p_exp > 1.0:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), z_band[1] + 6.0)), -Z_AXIS, 18.0)
                if p is not None and z_band[0] + 0.15 < p.z < z_band[1] - 0.10 and n.z > min_nz:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    # Field 1: MASSIVE iconic sweeping curved blue solar roof field draping across the front-left-to-crest wing!
    pts_main = sample_superellipse_roof(
        cx=1.05, cy=-2.00, rx=5.95, ry=6.80, z_band=(6.60, 13.85), min_nz=0.72, step=0.085, p_exp=2.8, front_margin_m=1.10,
    )
    # Field 2: Sleek curved secondary blue PV panel on the far-left 1F wing roof shoulder
    pts_left = sample_superellipse_roof(
        cx=-13.50, cy=-3.10, rx=1.32, ry=2.85, z_band=(3.60, 5.40), min_nz=0.68, step=0.080, p_exp=2.4, front_margin_m=0.0,
    )

    field_defs = [
        ("pv_main_vault", pts_main, (6.00, 13.95), 0.24, 72, 11),
        ("pv_left_wing",  pts_left, (3.20,  5.60), 0.16, 48,  7),
    ]

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for key, pts, band, inset, n_seg, rings in field_defs:
        print(f"  PV [{key}]: {len(pts)} sampled roof points", flush=True)
        if len(pts) < 40:
            raise ValueError(f"Insufficient roof points for PV field {key}: {len(pts)}")
        field = roof_laminate.fit(pts, tree, band, inset, n_seg, rings)
        field["name"] = key
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"  ROOF {key} LOD0: {report}", flush=True)
        if report["clearance_guaranteed_m"] < 0.013:
            raise ValueError(f"PV {key} LOD0 clearance < 13 mm: {report['clearance_guaranteed_m']*1000:.2f} mm")
        specs.append(field)

        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.166)
        for bm_p, tris in zip(parts, (glass, rim)):
            layer = bm_p.loops.layers.uv.get("UVMap") or bm_p.loops.layers.uv.new("UVMap")
            verts = {k: bm_p.verts.new(panel[k]) for k in np.unique(tris)}
            for tri in tris:
                face = bm_p.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    # Inline 5-LOD decimation preflight (tests BOTH cook.py standard ratio ladders!)
    for ladder_name, ratios in [
        ("v10", ((1, 0.60), (2, 0.30), (3, 0.12), (4, 0.045))),
        ("v11", ((1, 0.55), (2, 0.30), (3, 0.14), (4, 0.06))),
    ]:
        for level, ratio in ratios:
            dup = shell_obj.copy()
            dup.data = shell_obj.data.copy()
            bpy.context.collection.objects.link(dup)
            bpy.context.view_layer.objects.active = dup
            mod_w = dup.modifiers.new("W", "WELD")
            mod_w.merge_threshold = 1e-6
            bpy.ops.object.modifier_apply(modifier=mod_w.name)
            dec = dup.modifiers.new("D", "DECIMATE")
            dec.ratio = ratio
            dec.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=dec.name)
            dup.data.calc_loop_triangles()
            d_xyz = np.asarray([v.co[:] for v in dup.data.vertices])
            d_faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles])
            raw_lod = d_xyz[d_faces].reshape(-1, 3)
            lod_tree = roof_laminate.roof_surface(raw_lod)
            lod_roof = surface_contacts.upward_triangles(raw_lod)
            for field in specs:
                _, _, _, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
                clr_mm = rep["clearance_guaranteed_m"] * 1000.0
                if clr_mm < 13.0:
                    bpy.data.objects.remove(dup, do_unlink=True)
                    raise ValueError(f"PV {field['name']} {ladder_name} LOD{level} clearance {clr_mm:.2f} mm < 13 mm")
            bpy.data.objects.remove(dup, do_unlink=True)
    print("  ROOF 5-LOD inline preflight: ALL PASS (v10 + v11 ladders, >= 13.0 mm clearance!)", flush=True)

    # CRITICAL: solar_pv_arrays MUST immediately precede solar_pv_frames in all_objs!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects ceramic roof shell!")

    laminate_spec = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)
    return [cells, edging], laminate_spec


# ---------------------------------------------------------------------------
# Stage 3: Main Shuttle Bay Interior (Concrete+Teal Vault Ribs, Wall Lighting,
#          Signature Yellow Overhead Gantry Crane, Elevated Catwalk & Steel Stair)
# ---------------------------------------------------------------------------
def build_shuttle_bay_interior(mats):
    """Build ribbed concrete+teal vault arches, yellow bridge gantry crane, catwalk & steel stair."""
    bm_rib_conc = bmesh.new()
    bm_rib_teal = bmesh.new()
    bm_led = bmesh.new()
    bm_crane_y = bmesh.new()
    bm_crane_st = bmesh.new()
    bm_crane_dk = bmesh.new()
    bm_cat_deck = bmesh.new()
    bm_cat_dk = bmesh.new()
    bm_cat_yel = bmesh.new()
    bm_serv = bmesh.new()
    bm_ctrl = bmesh.new()
    bm_scr = bmesh.new()

    # =========================================================================
    # 1. 6 MASSIVE SCULPTED CONCRETE + TEAL STRUCTURAL PORTAL RIBS & WALL PANEL JOINTS
    #    Conforms 100% FLUSH to `unified_roof_inner_xz(s, ry)` (zero floating ceiling gap!)
    # =========================================================================
    rib_ys = [-8.60, -4.60, -0.60, 3.40, 7.40, 11.40]
    s_arc = np.linspace(0.305, 1.000, 34)

    for ry in rib_ys:
        c_secs, t_secs = [], []
        # Left vertical structural concrete column rising at X = -2.55 up to meet the vault rib cleanly!
        x_top_l, z_top_l = unified_roof_inner_xz(float(s_arc[0]), ry)
        for z_col in np.linspace(FLOOR_DECK_Z, z_top_l - 0.15, 5):
            p = Vector((-2.52, ry, float(z_col)))
            c_secs.append([
                p + Vector((-0.06, -0.28, 0.0)), p + Vector((-0.06,  0.28, 0.0)),
                p + Vector(( 0.36,  0.20, 0.0)), p + Vector(( 0.36, -0.20, 0.0)),
            ])
            t_secs.append([
                p + Vector((0.35, -0.09, 0.0)), p + Vector((0.35,  0.09, 0.0)),
                p + Vector((0.40,  0.07, 0.0)), p + Vector((0.40, -0.07, 0.0)),
            ])
        for s_v in s_arc:
            xi, zi = unified_roof_inner_xz(float(s_v), ry)
            s0, s1 = max(0.0, float(s_v) - 0.01), min(1.0, float(s_v) + 0.01)
            x0, z0 = unified_roof_inner_xz(s0, ry)
            x1, z1 = unified_roof_inner_xz(s1, ry)
            tx, tz = x1 - x0, z1 - z0
            ln = max(math.hypot(tx, tz), 1e-6)
            nx, nz = tz / ln, -tx / ln  # points inward into shuttle bay
            p = Vector((xi, ry, max(FLOOR_DECK_Z, zi)))
            n_in = Vector((nx, 0.0, nz))
            c_secs.append([
                p - n_in * 0.10 + Vector((0.0, -0.28, 0.0)),
                p - n_in * 0.10 + Vector((0.0,  0.28, 0.0)),
                p + n_in * 0.42 + Vector((0.0,  0.20, 0.0)),
                p + n_in * 0.42 + Vector((0.0, -0.20, 0.0)),
            ])
            t_secs.append([
                p + n_in * 0.41 + Vector((0.0, -0.09, 0.0)),
                p + n_in * 0.41 + Vector((0.0,  0.09, 0.0)),
                p + n_in * 0.46 + Vector((0.0,  0.07, 0.0)),
                p + n_in * 0.46 + Vector((0.0, -0.07, 0.0)),
            ])
        sj.sweep(bm_rib_conc, c_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_rib_teal, t_secs, loop=False, closed=True, cap=True)

    # Architectural precast concrete inner panel joints on rear bulkhead (`Y = 11.63`) & right bay wall!
    for hx in (-1.2, 1.8, 4.8, 7.8, 10.8, 13.6):
        add_box(bm_crane_dk, (hx, 11.63, 3.20), (0.04, 0.03, 6.00))
    for hz in (1.55, 3.05, 5.25):
        add_box(bm_crane_dk, (6.00, 11.63, hz), (16.40, 0.03, 0.04))

    # Architectural precast panel joints + warm glowing linear fixtures along right bay wall & upper vault!
    for y0, y1 in zip(rib_ys[:-1], rib_ys[1:]):
        ym = 0.5 * (y0 + y1)
        span_y = (y1 - y0) - 0.64
        x_w_lo, _ = unified_roof_inner_xz(0.955, ym)
        x_w_mid, _ = unified_roof_inner_xz(0.875, ym)
        for hz, xw in ((1.45, x_w_lo - 0.05), (2.95, x_w_lo - 0.22), (4.45, x_w_mid + 0.02)):
            add_box(bm_crane_dk, (xw, ym, hz), (0.04, span_y, 0.028))
        # Iconic warm horizontal linear wall light fixtures (exact match to glowing amber bars in clean image!)
        add_box(bm_crane_dk, (x_w_lo - 0.14, ym, 2.55), (0.07, span_y * 0.68, 0.10))
        add_box(bm_led,      (x_w_lo - 0.18, ym, 2.55), (0.04, span_y * 0.64, 0.06))
        # Upper right-vault linear warm light bars (Z = 6.95 m)
        x_hi_r, z_hi_r = unified_roof_inner_xz(0.835, ym)
        add_box(bm_crane_dk, (x_hi_r - 0.18, ym, z_hi_r - 0.06), (0.08, span_y * 0.72, 0.09))
        add_box(bm_led,      (x_hi_r - 0.22, ym, z_hi_r - 0.09), (0.05, span_y * 0.68, 0.055))
        # Upper left-vault linear warm light bars (Z = 8.85 m on left soffit)
        x_hi_l, z_hi_l = unified_roof_inner_xz(0.36, ym)
        add_box(bm_crane_dk, (x_hi_l + 0.18, ym, z_hi_l - 0.12), (0.08, span_y * 0.70, 0.09))
        add_box(bm_led,      (x_hi_l + 0.22, ym, z_hi_l - 0.16), (0.05, span_y * 0.66, 0.055))

    # =========================================================================
    # 2. SIGNATURE BRIGHT SAFETY-YELLOW OVERHEAD TRAVELING BRIDGE GANTRY CRANE!
    #    Runway rails along Y at X = +0.25 & X = +12.85 (Z = 8.50 m),
    #    double box-girder yellow bridge parked at Y = -3.60 m (clear height >= 8.55 m!),
    #    hoist trolley + cable drum + wire ropes + yellow sheave block + forged hook at X = +8.80 m!
    # =========================================================================
    rail_x_l, rail_x_r = -0.85, 12.85
    rail_y0, rail_y1 = -8.80, 11.45
    rail_len = rail_y1 - rail_y0
    rail_ym = 0.5 * (rail_y0 + rail_y1)

    for rx, side in ((rail_x_l, -1.0), (rail_x_r, 1.0)):
        # Heavy steel I-beam runway rail (bottom flange, web, top flange + steel crane running rail)
        add_box(bm_crane_dk, (rx, rail_ym, CRANE_RAIL_Z - 0.18), (0.34, rail_len, 0.05))
        add_box(bm_crane_dk, (rx, rail_ym, CRANE_RAIL_Z),        (0.08, rail_len, 0.34))
        add_box(bm_crane_dk, (rx, rail_ym, CRANE_RAIL_Z + 0.18), (0.34, rail_len, 0.05))
        add_box(bm_crane_st, (rx, rail_ym, CRANE_RAIL_Z + 0.23), (0.10, rail_len, 0.06))
        # Heavy bolted steel corbel brackets tying runway rail SOLIDLY into all 6 concrete portal columns/ribs!
        for ry in rib_ys:
            if side < 0:
                # Left rail (-0.85) bolts directly back into the left concrete column at X = -2.48!
                anchor_x = -2.48
                corb_cx = 0.5 * (rx + anchor_x)
                corb_w = abs(rx - anchor_x) + 0.28
                add_box(bm_crane_dk, (corb_cx, ry, CRANE_RAIL_Z - 0.28), (corb_w, 0.36, 0.24))
                hst.add_beam(
                    bm_crane_dk,
                    Vector((rx - 0.10, ry, CRANE_RAIL_Z - 0.28)),
                    Vector((anchor_x, ry, CRANE_RAIL_Z - 1.45)),
                    0.11, 0.11,
                )
            else:
                add_box(bm_crane_dk, (rx + 0.55, ry, CRANE_RAIL_Z - 0.28), (1.35, 0.36, 0.24))
                hst.add_beam(
                    bm_crane_dk,
                    Vector((rx, ry, CRANE_RAIL_Z - 0.28)),
                    Vector((rx + 1.15, ry, CRANE_RAIL_Z - 1.25)),
                    0.11, 0.11,
                )

    # Double Box-Girder Bright Safety-Yellow Bridge spanning X in [-0.15, +13.25] at Y = CRANE_BRIDGE_Y (-3.60 m)!
    br_x0, br_x1 = rail_x_l - 0.35, rail_x_r + 0.35
    br_xm, br_span = 0.5 * (br_x0 + br_x1), br_x1 - br_x0
    girder_z = CRANE_RAIL_Z + 0.62  # Center Z = 9.12 m -> bottom = 8.76 m (clear >= 8.58 m above deck!), top = 9.48 m!

    for dy_g in (-0.52, +0.52):
        gy = CRANE_BRIDGE_Y + dy_g
        # Main yellow welded box girder (0.32 m wide x 0.72 m tall!)
        add_box(bm_crane_y, (br_xm, gy, girder_z), (br_span, 0.32, 0.72))
        # Top & bottom steel flange caps
        add_box(bm_crane_y, (br_xm, gy, girder_z + 0.38), (br_span + 0.04, 0.38, 0.05))
        add_box(bm_crane_y, (br_xm, gy, girder_z - 0.38), (br_span + 0.04, 0.38, 0.05))
        # Crisp vertical web stiffener ribs every 1.4 m along the front & back faces (signature industrial craft!)
        for sx in np.linspace(br_x0 + 0.8, br_x1 - 0.8, 10):
            add_box(bm_crane_y, (float(sx), gy, girder_z), (0.05, 0.39, 0.68))
        # Top steel trolley rail
        add_box(bm_crane_st, (br_xm, gy, girder_z + 0.43), (br_span - 0.40, 0.07, 0.06))

    # End-truck bogie carriages riding on both runway rails + steel flanged wheels + drive motors + rubber bumpers!
    for rx in (rail_x_l, rail_x_r):
        add_box(bm_crane_y,  (rx, CRANE_BRIDGE_Y, CRANE_RAIL_Z + 0.44), (0.44, 2.35, 0.34))
        add_box(bm_crane_dk, (rx, CRANE_BRIDGE_Y - 1.24, CRANE_RAIL_Z + 0.44), (0.28, 0.14, 0.24))
        add_box(bm_crane_dk, (rx, CRANE_BRIDGE_Y + 1.24, CRANE_RAIL_Z + 0.44), (0.28, 0.14, 0.24))
        # Drive motor housing + gear box on inner side
        add_cylinder(
            bm_crane_dk,
            (rx + (0.22 if rx < 5 else -0.22), CRANE_BRIDGE_Y + 0.65, CRANE_RAIL_Z + 0.50),
            (rx + (0.72 if rx < 5 else -0.72), CRANE_BRIDGE_Y + 0.65, CRANE_RAIL_Z + 0.50),
            0.16, segs=12,
        )
        # Flanged steel bogie wheels sitting directly on the runway rail top!
        for wy in (CRANE_BRIDGE_Y - 0.85, CRANE_BRIDGE_Y + 0.85):
            add_cylinder(
                bm_crane_st,
                (rx - 0.14, wy, CRANE_RAIL_Z + 0.36),
                (rx + 0.14, wy, CRANE_RAIL_Z + 0.36),
                0.15, segs=14,
            )

    # Overhead maintenance service catwalk strip & yellow safety rail along the rear crane girder
    add_box(bm_crane_dk, (br_xm, CRANE_BRIDGE_Y + 0.92, girder_z + 0.12), (br_span - 0.60, 0.44, 0.05))
    add_box(bm_crane_y,  (br_xm, CRANE_BRIDGE_Y + 1.12, girder_z + 0.85), (br_span - 0.60, 0.04, 0.04))
    for px in np.linspace(br_x0 + 0.8, br_x1 - 0.8, 8):
        add_box(bm_crane_y, (float(px), CRANE_BRIDGE_Y + 1.12, girder_z + 0.50), (0.04, 0.04, 0.72))

    # Hoist Trolley, Geared Winch Drum, Twin Safety Warning Beacons, Wire Ropes, Yellow Sheave Block & Hook!
    trol_x = 8.90
    trol_z = girder_z + 0.62
    add_box(bm_crane_dk, (trol_x, CRANE_BRIDGE_Y, trol_z), (1.65, 1.38, 0.32))
    add_box(bm_crane_y,  (trol_x, CRANE_BRIDGE_Y - 0.72, trol_z + 0.06), (1.58, 0.08, 0.36))
    # Twin glowing amber crane warning beacons on front girder ends + hoist trolley
    for bx in (rail_x_l + 0.45, rail_x_r - 0.45):
        add_cylinder(bm_led, (bx, CRANE_BRIDGE_Y - 0.68, girder_z - 0.44), (bx, CRANE_BRIDGE_Y - 0.68, girder_z - 0.30), 0.075, segs=10)
    # Cross-diaphragm steel stiffener ties linking the twin yellow box girders
    for dx_b in np.linspace(rail_x_l + 1.5, rail_x_r - 1.5, 6):
        add_box(bm_crane_dk, (float(dx_b), CRANE_BRIDGE_Y, girder_z + 0.06), (0.12, 0.90, 0.24))
    # Winch cable drum + electric hoist motor
    add_cylinder(bm_crane_st, (trol_x - 0.48, CRANE_BRIDGE_Y, trol_z + 0.30), (trol_x + 0.36, CRANE_BRIDGE_Y, trol_z + 0.30), 0.24, segs=14)
    add_cylinder(bm_crane_dk, (trol_x + 0.36, CRANE_BRIDGE_Y, trol_z + 0.30), (trol_x + 0.82, CRANE_BRIDGE_Y, trol_z + 0.30), 0.20, segs=12)
    # 4 vertical braided steel hoist wire ropes dropping cleanly to the yellow sheave block at Z = 5.95 m!
    hook_block_z = 5.95
    for rx_o, ry_o in ((-0.16, -0.11), (0.16, -0.11), (-0.16, 0.11), (0.16, 0.11)):
        add_cylinder(
            bm_crane_st,
            (trol_x + rx_o, CRANE_BRIDGE_Y + ry_o, trol_z - 0.10),
            (trol_x + rx_o, CRANE_BRIDGE_Y + ry_o, hook_block_z + 0.28),
            0.014, segs=8,
        )
    # Heavy Bright Safety-Yellow Sheave Hook Block (signature bright yellow focal accent in clean image!)
    add_box(bm_crane_y,  (trol_x, CRANE_BRIDGE_Y, hook_block_z), (0.48, 0.34, 0.56))
    add_box(bm_crane_dk, (trol_x, CRANE_BRIDGE_Y, hook_block_z - 0.16), (0.50, 0.36, 0.08))
    add_box(bm_crane_dk, (trol_x, CRANE_BRIDGE_Y, hook_block_z + 0.16), (0.50, 0.36, 0.08))
    add_cylinder(bm_crane_st, (trol_x, CRANE_BRIDGE_Y - 0.20, hook_block_z), (trol_x, CRANE_BRIDGE_Y + 0.20, hook_block_z), 0.10, segs=12)
    # Swivel shank + sculpted curved forged-steel lifting hook (hanging cleanly at Z = 5.10..5.68 m, > 4.9 m clear!)
    add_cylinder(bm_crane_dk, (trol_x, CRANE_BRIDGE_Y, hook_block_z - 0.28), (trol_x, CRANE_BRIDGE_Y, hook_block_z - 0.46), 0.055, segs=10)
    hook_arc = [
        Vector((trol_x + 0.21 * math.sin(a), CRANE_BRIDGE_Y, hook_block_z - 0.64 + 0.21 * math.cos(a)))
        for a in np.linspace(0.0, math.radians(245.0), 12)
    ]
    for p0, p1 in zip(hook_arc, hook_arc[1:]):
        add_cylinder(bm_crane_dk, p0, p1, 0.042, segs=8)

    # =========================================================================
    # 3. ELEVATED STEEL MAINTENANCE CATWALK (`Z = FLOOR_2F_Z = 4.020 m`)
    #    Wraps along the `-X` side wall (`X in [-2.45, -0.55], Y in [-4.50, +11.55]`)
    #    and across the ENTIRE rear bulkhead (`X in [-2.45, +12.60], Y in [+9.60, +11.55]`),
    #    with bright safety-yellow tubular guardrails (exact match to `asymmetric_hangar-clean.png`!)
    # =========================================================================
    # L-shaped continuous catwalk deck polygon (Z = FLOOR_2F_Z = 4.020 m, slab thick 0.20 m)
    cat_poly = [
        Vector((-2.62, -4.50, 0.0)),
        Vector((-0.55, -4.50, 0.0)),
        Vector((-0.55,  9.60, 0.0)),
        Vector((12.60,  9.60, 0.0)),
        Vector((12.60, 11.58, 0.0)),
        Vector((-2.62, 11.58, 0.0)),
    ]
    sj.top_slab(bm_cat_deck, cat_poly, FLOOR_2F_Z, FLOOR_2F_Z - 0.16, bevel=0.008)

    # Heavy dark steel perimeter fascia C-channels & diagonal wall knee-braces supporting the catwalk!
    add_box(bm_cat_dk, (-0.58,  2.55, FLOOR_2F_Z - 0.14), (0.09, 14.20, 0.26))
    add_box(bm_cat_dk, ( 6.02,  9.62, FLOOR_2F_Z - 0.14), (13.25, 0.09, 0.26))
    add_box(bm_cat_dk, (-1.52, -4.48, FLOOR_2F_Z - 0.14), (1.92, 0.09, 0.26))
    add_box(bm_cat_dk, (12.58, 10.58, FLOOR_2F_Z - 0.14), (0.09, 1.98, 0.26))
    # Side wall knee-braces (along X = -2.48)
    for ky in (-4.20, -0.60, 3.40, 7.40, 10.80):
        hst.add_beam(bm_cat_dk, (-2.48, ky, FLOOR_2F_Z - 1.35), (-0.65, ky, FLOOR_2F_Z - 0.18), 0.07, 0.07)
    # Rear bulkhead knee-braces (along Y = 11.58)
    for kx in (0.0, 2.6, 5.2, 7.8, 10.4, 12.4):
        hst.add_beam(bm_cat_dk, (kx, 11.58, FLOOR_2F_Z - 1.35), (kx, 9.68, FLOOR_2F_Z - 0.18), 0.07, 0.07)

    # Signature Bright Safety-Yellow Tubular Catwalk Guardrails (1.06 m high: top rail, mid rail, kickplate & stanchions!)
    def add_yellow_railing(p0: Vector, p1: Vector, z_base: float):
        d = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
        ln = d.length
        if ln < 0.1:
            return
        u = d / ln
        # Kickplate toe-board (0.12 m tall) + mid rail (0.54 m) + top handrail (1.06 m)
        hst.add_beam(bm_cat_yel, p0 + Z_AXIS * (z_base + 0.07), p1 + Z_AXIS * (z_base + 0.07), 0.016, 0.065)
        hst.add_beam(bm_cat_yel, p0 + Z_AXIS * (z_base + 0.54), p1 + Z_AXIS * (z_base + 0.54), 0.022, 0.022)
        hst.add_beam(bm_cat_yel, p0 + Z_AXIS * (z_base + GUARD_HEIGHT_M), p1 + Z_AXIS * (z_base + GUARD_HEIGHT_M), 0.026, 0.026)
        n_posts = max(2, int(math.ceil(ln / 1.45)) + 1)
        for k in range(n_posts):
            q = p0 + u * (ln * k / (n_posts - 1))
            hst.add_beam(bm_cat_yel, q + Z_AXIS * (z_base - 0.04), q + Z_AXIS * (z_base + GUARD_HEIGHT_M), 0.024, 0.024)

    # Side catwalk front end + side rail + rear rail (with crisp 1.45 m opening at X in [3.55, 5.05] for steel stair top landing!)
    add_yellow_railing(Vector((-2.45, -4.46, 0.0)), Vector((-0.58, -4.46, 0.0)), FLOOR_2F_Z)
    add_yellow_railing(Vector((-0.58, -4.46, 0.0)), Vector((-0.58,  9.64, 0.0)), FLOOR_2F_Z)
    add_yellow_railing(Vector((-0.58,  9.64, 0.0)), Vector(( 3.55,  9.64, 0.0)), FLOOR_2F_Z)
    # Gap from X = 3.55 to X = 5.05 opens cleanly to the steel stair landing!
    add_yellow_railing(Vector(( 5.05,  9.64, 0.0)), Vector((12.56,  9.64, 0.0)), FLOOR_2F_Z)
    add_yellow_railing(Vector((12.56,  9.64, 0.0)), Vector((12.56, 11.55, 0.0)), FLOOR_2F_Z)

    # =========================================================================
    # 4. INDUSTRIAL STEEL ACCESS STAIRCASE (Bay Floor -> Rear Catwalk, 24 risers @ 0.160 m!)
    #    Rises along -X from X = 12.20 (Z = 0.180) up to top landing X = 5.00..3.55 (Z = 4.020),
    #    Y in [8.05, 9.55] (1.50 m wide!), twin steel stringers + yellow safety guardrails!
    # =========================================================================
    dz_step = (FLOOR_2F_Z - FLOOR_DECK_Z) / STAIR_RISERS  # 0.160 m!
    dx_step = (BAY_STAIR_X_BOT - BAY_STAIR_X_TOP) / STAIR_RISERS  # 0.300 m!
    for k in range(STAIR_RISERS):
        xk_hi = BAY_STAIR_X_BOT - k * dx_step
        xk_lo = xk_hi - dx_step - 0.025  # 25 mm nosing overlap
        zk = FLOOR_DECK_Z + (k + 1) * dz_step
        add_box(bm_cat_deck, (0.5 * (xk_hi + xk_lo), 0.5 * (BAY_STAIR_Y0 + BAY_STAIR_Y1), zk - 0.025), (xk_hi - xk_lo, BAY_STAIR_Y1 - BAY_STAIR_Y0 - 0.08, 0.05))
    # Top stair landing platform connecting X in [3.55, 5.05], Y in [8.05, 9.65] cleanly into rear catwalk!
    sj.top_slab(
        bm_cat_deck,
        [Vector((3.55, BAY_STAIR_Y0, 0.0)), Vector((5.05, BAY_STAIR_Y0, 0.0)),
         Vector((5.05, 9.68, 0.0)),         Vector((3.55, 9.68, 0.0))],
        FLOOR_2F_Z, FLOOR_2F_Z - 0.16, bevel=0.008,
    )
    # Twin dark steel diagonal stair stringers & landing support columns
    for sy in (BAY_STAIR_Y0 + 0.04, BAY_STAIR_Y1 - 0.04):
        hst.add_beam(
            bm_cat_dk,
            Vector((BAY_STAIR_X_BOT, sy, FLOOR_DECK_Z - 0.02)),
            Vector((BAY_STAIR_X_TOP, sy, FLOOR_2F_Z - 0.10)),
            0.045, 0.14,
        )
    add_box(bm_cat_dk, (3.62, BAY_STAIR_Y0 + 0.06, 0.5 * (FLOOR_DECK_Z + FLOOR_2F_Z)), (0.14, 0.14, FLOOR_2F_Z - FLOOR_DECK_Z))
    add_box(bm_cat_dk, (5.00, BAY_STAIR_Y0 + 0.06, 0.5 * (FLOOR_DECK_Z + FLOOR_2F_Z)), (0.14, 0.14, FLOOR_2F_Z - FLOOR_DECK_Z))

    # Bright safety-yellow stair handrail & landing guard along open front edge (Y = BAY_STAIR_Y0) & west edge (X = 3.55)
    p_sb = Vector((BAY_STAIR_X_BOT, BAY_STAIR_Y0 + 0.04, FLOOR_DECK_Z))
    p_st = Vector((BAY_STAIR_X_TOP, BAY_STAIR_Y0 + 0.04, FLOOR_2F_Z))
    hst.add_beam(bm_cat_yel, p_sb + Z_AXIS * GUARD_HEIGHT_M, p_st + Z_AXIS * GUARD_HEIGHT_M, 0.026, 0.026)
    hst.add_beam(bm_cat_yel, p_sb + Z_AXIS * 0.54,           p_st + Z_AXIS * 0.54,           0.020, 0.020)
    for k in range(6):
        q = p_sb.lerp(p_st, k / 5.0)
        hst.add_beam(bm_cat_yel, q, q + Z_AXIS * GUARD_HEIGHT_M, 0.024, 0.024)
    add_yellow_railing(Vector((3.58, BAY_STAIR_Y0 + 0.04, 0.0)), Vector((5.02, BAY_STAIR_Y0 + 0.04, 0.0)), FLOOR_2F_Z)
    add_yellow_railing(Vector((3.58, BAY_STAIR_Y0 + 0.04, 0.0)), Vector((3.58, 9.64, 0.0)), FLOOR_2F_Z)

    # =========================================================================
    # 5. INDUSTRIAL UTILITY BOXES (`service_panel` role=21), VERTICAL CONDUITS &
    #    TELEMETRY DIAGNOSTIC TERMINALS (`control_screen` role=20 / `control_panel` role=22)
    #    Directly echoing the industrial wall equipment boxes in `asymmetric_hangar-clean.png`!
    # =========================================================================
    # Utility electrical cabinets & conduit risers along rear bulkhead & catwalk!
    for ux, uy, uz, sx, sy, sz in [
        (-1.25, 11.44, FLOOR_DECK_Z + 1.35, 0.72, 0.28, 1.05),
        ( 2.85, 11.44, FLOOR_DECK_Z + 1.45, 0.90, 0.30, 1.25),
        ( 6.40, 11.44, FLOOR_DECK_Z + 1.30, 0.85, 0.28, 1.00),
        ( 2.40, 11.44, FLOOR_2F_Z + 1.40,   0.95, 0.30, 1.15),
        ( 6.80, 11.44, FLOOR_2F_Z + 1.35,   0.85, 0.28, 1.05),
    ]:
        add_box(bm_serv, (ux, uy, uz), (sx, sy, sz))
        # Twin vertical steel cable conduits running up the bulkhead wall
        add_cylinder(bm_crane_st, (ux - 0.14, uy + 0.08, uz + 0.5 * sz), (ux - 0.14, uy + 0.08, uz + 2.4), 0.032, segs=8)
        add_cylinder(bm_crane_st, (ux + 0.14, uy + 0.08, uz + 0.5 * sz), (ux + 0.14, uy + 0.08, uz + 2.4), 0.032, segs=8)

    # Glowing Cyan Diagnostic Telemetry Terminals (`control_screen` role=20 + `control_panel` role=22) on bay wall & catwalk!
    def add_telemetry_kiosk(cx, cy, fz, yaw_deg):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, fz))
        # Pedestal console body
        add_box(bm_crane_dk, base + rot @ Vector((0.0, 0.0, 0.55)), (0.96, 0.44, 1.10), rot)
        add_box(bm_ctrl,     base + rot @ Vector((0.0, -0.22, 0.88)), (0.84, 0.06, 0.34), rot)
        # Upper angled dual-screen telemetry hood
        add_box(bm_crane_dk, base + rot @ Vector((0.0, 0.06, 1.48)), (1.10, 0.14, 0.68), rot)
        # Glowing cyan screen quad with crisp [0,1]x[0,1] UVs for `CityPixel.hlsl` role=20 text rows!
        uv_layer = bm_scr.loops.layers.uv.get("UVMap") or bm_scr.loops.layers.uv.new("UVMap")
        q_pts = [
            base + rot @ Vector((-0.48, -0.02, 1.22)),
            base + rot @ Vector(( 0.48, -0.02, 1.22)),
            base + rot @ Vector(( 0.48, -0.02, 1.74)),
            base + rot @ Vector((-0.48, -0.02, 1.74)),
        ]
        f = bm_scr.faces.new([bm_scr.verts.new(p) for p in q_pts])
        for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            loop[uv_layer].uv = uv

    # 2 ground-level hangar diagnostic consoles + 2 catwalk diagnostic consoles!
    add_telemetry_kiosk(-2.15,  4.20, FLOOR_DECK_Z,  -90.0)
    add_telemetry_kiosk( 4.40, 11.30, FLOOR_DECK_Z,    0.0)
    add_telemetry_kiosk( 0.80, 11.25, FLOOR_2F_Z,      0.0)
    add_telemetry_kiosk( 8.60, 11.25, FLOOR_2F_Z,      0.0)

    for b in (bm_rib_conc, bm_rib_teal, bm_led, bm_crane_y, bm_crane_st, bm_crane_dk,
              bm_cat_deck, bm_cat_dk, bm_cat_yel, bm_serv, bm_ctrl, bm_scr):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("bay_vault_ribs_concrete", bm_rib_conc, mats["concrete_wall"], smooth=True, sharp_deg=38.0, uv_scale=0.35),
        hst.link_mesh("bay_vault_ribs_teal",     bm_rib_teal, mats["teal"],          smooth=True, sharp_deg=40.0, uv_scale=0.45),
        hst.link_mesh("bay_linear_leds",         bm_led,      mats["led"],           smooth=False, uv_scale=1.0),
        hst.link_mesh("gantry_crane_yellow",     bm_crane_y,  mats["safety_yellow"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("gantry_crane_steel",      bm_crane_st, mats["steel"],         smooth=True, sharp_deg=35.0, uv_scale=0.80),
        hst.link_mesh("gantry_crane_rails_dark", bm_crane_dk, mats["dark_steel"],    smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("catwalk_deck_concrete",   bm_cat_deck, mats["concrete_floor"],smooth=False, uv_scale=0.45),
        hst.link_mesh("catwalk_steel_structure", bm_cat_dk,   mats["dark_steel"],    smooth=True, sharp_deg=35.0, uv_scale=0.65),
        hst.link_mesh("catwalk_yellow_rails",    bm_cat_yel,  mats["safety_yellow"], smooth=True, sharp_deg=35.0, uv_scale=0.80),
        hst.link_mesh("bay_service_panels",      bm_serv,     mats["service_panel"], smooth=False, uv_scale=0.90),
        hst.link_mesh("bay_control_panels",      bm_ctrl,     mats["control_panel"], smooth=False, uv_scale=0.90),
        hst.link_mesh("bay_telemetry_screens",   bm_scr,      mats["screen"],        smooth=False, auto_uv=False),
    ]


# ---------------------------------------------------------------------------
# Stage 4: 2-Storey Glazed Flight-Control Wing, Planar Curtain Walls,
#          4 Interactive `CITYDOR1` Doors, Interior Staircase & Telemetry Consoles
# ---------------------------------------------------------------------------
def build_glazing_office_and_doors(mats, out_dir: Path):
    """Build 1F/2F flight-control glazing, dividing wall, 4 interactive doors, office stair & consoles."""
    bm_div = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_steel = bmesh.new()
    bm_oak = bmesh.new()
    bm_led = bmesh.new()
    bm_scr = bmesh.new()
    bm_teal = bmesh.new()
    door_records = []

    def add_planar_bay(p0_xy, p1_xy, z_lo: float, z_hi_0: float, z_hi_1: float,
                       transom_zs=(), opened: bool = False, door_top_z: float | None = None):
        """Strictly planar glass bay (0.000 mm warp!) + bronze vertical mullions + transoms."""
        p0 = Vector((p0_xy[0], p0_xy[1], 0.0))
        p1 = Vector((p1_xy[0], p1_xy[1], 0.0))
        u = (p1 - p0).normalized()
        n = u.cross(Z_AXIS).normalized()
        # Vertical mullions at p0 & p1
        hst.add_beam(bm_frame, p0 + Z_AXIS * z_lo, p0 + Z_AXIS * z_hi_0, 0.040, 0.055, up=n)
        hst.add_beam(bm_frame, p1 + Z_AXIS * z_lo, p1 + Z_AXIS * z_hi_1, 0.040, 0.055, up=n)
        # Sill & sloping head rail
        hst.add_beam(bm_frame, p0 + Z_AXIS * (z_lo + 0.022), p1 + Z_AXIS * (z_lo + 0.022), 0.044, 0.032, up=n)
        hst.add_beam(bm_frame, p0 + Z_AXIS * (z_hi_0 - 0.025), p1 + Z_AXIS * (z_hi_1 - 0.025), 0.046, 0.038, up=n)

        g0 = p0 + u * 0.024
        g1 = p1 - u * 0.024
        if opened:
            if door_top_z is not None and min(z_hi_0, z_hi_1) > door_top_z + 0.10:
                hst.add_beam(bm_frame, p0 + Z_AXIS * door_top_z, p1 + Z_AXIS * door_top_z, 0.050, 0.044, up=n)
                # Planar transom glass above door
                bm_glass.faces.new((
                    bm_glass.verts.new(g0 + Z_AXIS * (door_top_z + 0.022)),
                    bm_glass.verts.new(g1 + Z_AXIS * (door_top_z + 0.022)),
                    bm_glass.verts.new(g1 + Z_AXIS * (z_hi_1 - 0.022)),
                    bm_glass.verts.new(g0 + Z_AXIS * (z_hi_0 - 0.022)),
                ))
            return

        # Optional horizontal architectural transoms
        for tz in transom_zs:
            if tz < min(z_hi_0, z_hi_1) - 0.25 and tz > z_lo + 0.25:
                hst.add_beam(bm_frame, p0 + Z_AXIS * tz, p1 + Z_AXIS * tz, 0.036, 0.032, up=n)
        # Strictly planar quad: all 4 vertices share vertical plane through p0 -> p1!
        bm_glass.faces.new((
            bm_glass.verts.new(g0 + Z_AXIS * (z_lo + 0.024)),
            bm_glass.verts.new(g1 + Z_AXIS * (z_lo + 0.024)),
            bm_glass.verts.new(g1 + Z_AXIS * (z_hi_1 - 0.024)),
            bm_glass.verts.new(g0 + Z_AXIS * (z_hi_0 - 0.024)),
        ))

    def add_sliding_door(door_id, p0, p1, z_bot, z_top, out_n, slide_vec, track_offset=-0.055):
        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
            p0, p1, z_bot, z_top, out_n, track_offset=track_offset,
            handle_height=DOOR_HANDLE_H, handle_side=0.22,
        )
        piv = Vector((p0.x, p0.y, z_bot))
        u_bay = (p1 - p0).normalized()
        yaw_bay = math.atan2(u_bay.y, u_bay.x)
        s_glb, s_sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
                ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
                ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
            ],
            pivot=piv, closed_yaw_rad=yaw_bay, link_mesh_fn=hst.link_mesh,
        )
        door_records.append({
            "id": door_id, "glb": str(s_glb), "glb_sha256": s_sha,
            "kind": "sliding", "initial_open": False,
            "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "closed_yaw_deg": round(math.degrees(yaw_bay), 3),
            "swing_deg": 0.0,
            "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
            "z_range": [round(z_bot, 3), round(z_top, 3)],
            "interact_radius": 2.6, "sky_vis": 0.72, "warm_lamp": 0.45, "ao": 0.88,
        })
        hst.add_beam(bm_steel, p0 + Z_AXIS * (z_bot + 0.008), p1 + Z_AXIS * (z_bot + 0.008), 0.09, 0.009, up=out_n)

    # =========================================================================
    # 1. 1F CURVED FRONT FLIGHT-CONTROL GLAZING + INTERACTIVE DOOR #1 (`office_front_entry`)
    #    Matches the iconic sweeping curved office glass & glowing-framed entrance door of clean image!
    # =========================================================================
    l1_xs = [-14.05, -12.85, -11.45, -10.05, -8.65, -7.25, -5.85, -4.45, -3.05]
    l1_pts = [(x, left_wing_1f_front_y(x)) for x in l1_xs]
    l1_zs = [min(CEIL_1F_Z, max(FLOOR_DECK_Z + 1.15, left_wing_1f_arch_z(x))) for x in l1_xs]

    for i in range(len(l1_pts) - 1):
        is_entry_bay = (i == len(l1_pts) - 2)  # X in [-4.45, -3.05], Y = -9.60 (width = 1.40 m!)
        add_planar_bay(
            l1_pts[i], l1_pts[i + 1], FLOOR_DECK_Z, l1_zs[i], l1_zs[i + 1],
            transom_zs=(FLOOR_DECK_Z + 2.32,), opened=is_entry_bay,
            door_top_z=FLOOR_DECK_Z + DOOR_HEIGHT_M,
        )

    # Signature Glowing Warm-Amber Arch LED Frame surrounding `office_front_entry` (exact match to clean image!)
    dp0 = Vector((-4.45, -9.60, 0.0))
    dp1 = Vector((-3.05, -9.60, 0.0))
    z_d_top = FLOOR_DECK_Z + DOOR_HEIGHT_M + 0.14
    hst.add_beam(bm_led, (-4.52, -9.67, FLOOR_DECK_Z + 0.04), (-4.52, -9.67, z_d_top), 0.028, 0.022)
    hst.add_beam(bm_led, (-2.98, -9.67, FLOOR_DECK_Z + 0.04), (-2.98, -9.67, z_d_top), 0.028, 0.022)
    hst.add_beam(bm_led, (-4.54, -9.67, z_d_top), (-2.96, -9.67, z_d_top), 0.028, 0.022)
    # Glowing upper transom welcome bar above office door
    hst.add_beam(bm_led, (-4.25, -9.64, CEIL_1F_Z - 0.42), (-3.25, -9.64, CEIL_1F_Z - 0.42), 0.035, 0.025)

    # Interactive Door #1: Hinged Double-Style Bronze + Clear Glass Entry Door (`office_front_entry`)
    d_u = (dp1 - dp0).normalized()
    d_n = d_u.cross(Z_AXIS).normalized()  # faces -Y outward toward apron
    d_mid = 0.5 * (dp0 + dp1)
    d_w = (dp1 - dp0).length - 0.044
    d_h = DOOR_HEIGHT_M - 0.030
    d_yaw = math.atan2(d_u.y, d_u.x)
    d_rot = Matrix.Rotation(d_yaw, 4, "Z")

    bm_df, bm_dg, bm_ds = bmesh.new(), bmesh.new(), bmesh.new()
    stile_w, rail_h, thick = 0.060, 0.078, 0.048
    z0_d = FLOOR_DECK_Z + 0.012
    # Outer stiles, center meeting-stile aesthetic (double-door look!), top & bottom rails
    add_box(bm_df, d_mid - d_u * (0.5 * d_w - 0.5 * stile_w) + Z_AXIS * (z0_d + 0.5 * d_h), (stile_w, thick, d_h), d_rot)
    add_box(bm_df, d_mid + d_u * (0.5 * d_w - 0.5 * stile_w) + Z_AXIS * (z0_d + 0.5 * d_h), (stile_w, thick, d_h), d_rot)
    add_box(bm_df, d_mid + Z_AXIS * (z0_d + 0.5 * d_h), (0.044, thick * 0.90, d_h - 2 * rail_h), d_rot)
    add_box(bm_df, d_mid + Z_AXIS * (z0_d + 0.5 * rail_h), (d_w, thick, rail_h), d_rot)
    add_box(bm_df, d_mid + Z_AXIS * (z0_d + d_h - 0.5 * rail_h), (d_w, thick, rail_h), d_rot)
    # Full clear glass glazing pane inside frame
    g_lo = d_mid - d_u * (0.5 * d_w - stile_w)
    g_hi = d_mid + d_u * (0.5 * d_w - stile_w)
    bm_dg.faces.new((
        bm_dg.verts.new(g_lo + Z_AXIS * (z0_d + rail_h)),
        bm_dg.verts.new(g_hi + Z_AXIS * (z0_d + rail_h)),
        bm_dg.verts.new(g_hi + Z_AXIS * (z0_d + d_h - rail_h)),
        bm_dg.verts.new(g_lo + Z_AXIS * (z0_d + d_h - rail_h)),
    ))
    # Brushed steel vertical pull bars on BOTH faces at 1:1 adult height (1.05 m above floor)
    for hx_off in (-0.12, 0.12):
        hp = d_mid + d_u * hx_off
        for sign in (-1.0, 1.0):
            off = d_n * (sign * (thick * 0.5 + 0.040))
            hst.add_beam(bm_ds, hp + off + Z_AXIS * (FLOOR_DECK_Z + DOOR_HANDLE_H - 0.30),
                         hp + off + Z_AXIS * (FLOOR_DECK_Z + DOOR_HANDLE_H + 0.30), 0.015, 0.015)
            for dz in (-0.22, 0.22):
                hst.add_beam(bm_ds, hp + d_n * (sign * (thick * 0.5 - 0.004)) + Z_AXIS * (FLOOR_DECK_Z + DOOR_HANDLE_H + dz),
                             hp + off + Z_AXIS * (FLOOR_DECK_Z + DOOR_HANDLE_H + dz), 0.011, 0.011)

    hinge_piv = Vector((dp1.x, dp1.y, FLOOR_DECK_Z))
    u_hinge = (dp0 - dp1).normalized()
    hinge_yaw = math.atan2(u_hinge.y, u_hinge.x)
    d1_glb, d1_sha = interactive_doors.export_door_glb(
        out_dir, "office_front_entry",
        [
            ("frame", bm_df, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_dg, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_ds, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=hinge_piv, closed_yaw_rad=hinge_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "office_front_entry", "glb": str(d1_glb), "glb_sha256": d1_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(hinge_piv.x, 4), round(hinge_piv.y, 4), round(hinge_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(hinge_yaw), 3),
        "swing_deg": -95.0,
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(dp0.x, 4), round(dp0.y, 4)], [round(dp1.x, 4), round(dp1.y, 4)]],
        "z_range": [round(FLOOR_DECK_Z, 3), round(FLOOR_DECK_Z + DOOR_HEIGHT_M, 3)],
        "interact_radius": 2.6, "sky_vis": 0.78, "warm_lamp": 0.55, "ao": 0.88,
    })
    hst.add_beam(bm_steel, dp0 + Z_AXIS * (FLOOR_DECK_Z + 0.008), dp1 + Z_AXIS * (FLOOR_DECK_Z + 0.008), 0.12, 0.010, up=d_n)

    # =========================================================================
    # 2. 2F PANORAMIC FRONT GLAZING (`X in [-12.0, -2.65], Y ~ -7.5..-8.8, Z = 4.02..mezz_ceil`)
    #    Recreates the iconic triangular/almond 2nd-floor observation window in `asymmetric_hangar-clean.png`!
    # =========================================================================
    l2_xs = [-11.55, -10.15, -8.70, -7.25, -5.80, -4.35, -2.75]
    l2_pts, l2_zs = [], []
    for x in l2_xs:
        s_x = max(0.0, min(0.60, ((x - (-11.80)) / 19.00) * 0.60))
        y = unified_roof_front_y(s_x) + 0.55
        l2_pts.append((x, y))
        z_ceil = mezz_2f_ceil_z(x, y) - 0.04
        l2_zs.append(max(FLOOR_2F_Z + 0.55, z_ceil))

    for i in range(len(l2_pts) - 1):
        add_planar_bay(
            l2_pts[i], l2_pts[i + 1], FLOOR_2F_Z, l2_zs[i], l2_zs[i + 1],
            transom_zs=(FLOOR_2F_Z + 1.08,), opened=False,
        )
    # 2F West side panoramic glazing closing the west flank of the mezzanine cleanly (`X = -11.55, Y in [l2_pts[0][1], +11.65]`)
    l2_west_ys = [l2_pts[0][1], -3.20, 0.40, 4.00, 7.80, 11.65]
    for ya, yb in zip(l2_west_ys[:-1], l2_west_ys[1:]):
        za = max(FLOOR_2F_Z + 0.55, mezz_2f_ceil_z(-11.55, ya) - 0.04)
        zb = max(FLOOR_2F_Z + 0.55, mezz_2f_ceil_z(-11.55, yb) - 0.04)
        add_planar_bay((-11.55, ya), (-11.55, yb), FLOOR_2F_Z, za, zb, transom_zs=(FLOOR_2F_Z + 1.08,), opened=False)

    # =========================================================================
    # 3. DIVIDING WALL (`X = DIVIDER_X = -2.65 m`) BETWEEN SHUTTLE BAY & FLIGHT-CONTROL WING
    #    - 1F: solid concrete wall + bay observation window (`Y in [-7.2, -3.2]`) + Interactive Door #2 (`bay_office_airlock`, Y in [-2.20, -0.75])
    #    - 2F: panoramic bay observation curtain wall (`Y in [-8.8, +4.20]`) + Interactive Door #3 (`mezzanine_catwalk_door`, Y in [+4.20, +5.65])
    # =========================================================================
    # 1F Dividing Wall segments (X in [-2.85, -2.48], Z = 0.18..4.02)
    # Front pier [-9.60..-7.20]
    add_box(bm_div, (DIVIDER_X, -8.40, 2.10), (0.36, 2.40, 3.84))
    # Below & above 1F bay observation window [-7.20..-3.20]
    add_box(bm_div, (DIVIDER_X, -5.20, FLOOR_DECK_Z + 0.48), (0.36, 4.00, 0.96))
    add_box(bm_div, (DIVIDER_X, -5.20, 3.60), (0.36, 4.00, 0.84))
    add_planar_bay((DIVIDER_X, -7.20), (DIVIDER_X, -5.20), FLOOR_DECK_Z + 0.96, 3.18, 3.18)
    add_planar_bay((DIVIDER_X, -5.20), (DIVIDER_X, -3.20), FLOOR_DECK_Z + 0.96, 3.18, 3.18)
    # Pier between window & airlock door [-3.20..-2.20]
    add_box(bm_div, (DIVIDER_X, -2.70, 2.10), (0.36, 1.00, 3.84))
    # Header above 1F airlock door [-2.20..-0.75]
    add_box(bm_div, (DIVIDER_X, -1.475, 0.5 * (FLOOR_DECK_Z + DOOR_HEIGHT_M + 4.02)), (0.36, 1.45, 4.02 - (FLOOR_DECK_Z + DOOR_HEIGHT_M)))
    # Rear solid 1F dividing wall [-0.75..+11.65]
    add_box(bm_div, (DIVIDER_X, 5.45, 2.10), (0.36, 12.40, 3.84))

    # Interactive Door #2: 1F Bay-to-Office Sliding Glass+Steel Airlock Door (`bay_office_airlock`)!
    d2_p0 = Vector((DIVIDER_X, -2.20, 0.0))
    d2_p1 = Vector((DIVIDER_X, -0.75, 0.0))
    d2_n = Vector((1.0, 0.0, 0.0))  # faces +X into shuttle bay
    add_planar_bay(
        (DIVIDER_X, -2.20), (DIVIDER_X, -0.75), FLOOR_DECK_Z, FLOOR_DECK_Z + DOOR_HEIGHT_M, FLOOR_DECK_Z + DOOR_HEIGHT_M,
        opened=True, door_top_z=FLOOR_DECK_Z + DOOR_HEIGHT_M,
    )
    add_sliding_door(
        "bay_office_airlock", d2_p0, d2_p1,
        FLOOR_DECK_Z, FLOOR_DECK_Z + DOOR_HEIGHT_M - 0.02, d2_n,
        Vector((0.0, 1.38, 0.0)), track_offset=0.20,
    )

    # 2F Dividing Wall (X = -2.55): Panoramic Observation Window overlooking Shuttle Bay & Yellow Gantry Crane!
    # Bays along Y from -8.85 to +4.20, then Interactive Door #3 (`mezzanine_catwalk_door`) at Y in [+4.20, +5.65],
    # then glazed/solid wall to +11.65!
    div2_ys = [l2_pts[-1][1], -6.25, -3.65, -1.05, 1.55, 4.20, 5.65, 8.65, 11.65]
    for i in range(len(div2_ys) - 1):
        ya, yb = div2_ys[i], div2_ys[i + 1]
        za = mezz_2f_ceil_z(-2.55, ya) - 0.04
        zb = mezz_2f_ceil_z(-2.55, yb) - 0.04
        is_cat_door = (i == 5)  # Y in [+4.20, +5.65], width = 1.45 m!
        if i >= 6:
            # Solid pocket wall behind sliding door (+5.65..+11.65)
            add_box(bm_div, (-2.55, 0.5 * (ya + yb), 0.5 * (FLOOR_2F_Z + min(za, zb))), (0.28, yb - ya, min(za, zb) - FLOOR_2F_Z))
        else:
            add_planar_bay(
                (-2.55, ya), (-2.55, yb), FLOOR_2F_Z, za, zb,
                transom_zs=(FLOOR_2F_Z + 1.06,), opened=is_cat_door,
                door_top_z=FLOOR_2F_Z + DOOR_HEIGHT_M,
            )

    # Interactive Door #3: 2F Mezzanine-to-Catwalk Sliding Glass+Steel Door (`mezzanine_catwalk_door`)!
    d3_p0 = Vector((-2.55, 4.20, 0.0))
    d3_p1 = Vector((-2.55, 5.65, 0.0))
    d3_n = Vector((1.0, 0.0, 0.0))  # faces +X out onto hangar catwalk
    add_sliding_door(
        "mezzanine_catwalk_door", d3_p0, d3_p1,
        FLOOR_2F_Z, FLOOR_2F_Z + DOOR_HEIGHT_M - 0.02, d3_n,
        Vector((0.0, 1.38, 0.0)), track_offset=0.14,
    )

    # Interactive Door #4: Rear `+Y` Hangar Bulkhead Personnel Sliding Door (`rear_personnel_door`)!
    d4_p0 = Vector((1.65, 11.92, 0.0))
    d4_p1 = Vector((0.20, 11.92, 0.0))
    d4_n = Vector((0.0, 1.0, 0.0))  # faces +Y out onto rear apron
    add_sliding_door(
        "rear_personnel_door", d4_p0, d4_p1,
        FLOOR_DECK_Z, FLOOR_DECK_Z + DOOR_HEIGHT_M - 0.02, d4_n,
        Vector((1.38, 0.0, 0.0)), track_offset=0.34,
    )

    # =========================================================================
    # 4. 1F & 2F FLIGHT-CONTROL OFFICE FLOORS, 2F STRUCTURAL SLAB & 24-RISER OAK STAIRCASE
    # =========================================================================
    # 1F Warm Oak Architectural Office Floor (Z = FLOOR_DECK_Z = 0.180 m, flush with hangar apron!)
    l1_floor_poly = [
        Vector((x, left_wing_1f_front_y(x) + 0.02, FLOOR_DECK_Z)) for x in l1_xs
    ] + [
        Vector((-2.82, 11.45, FLOOR_DECK_Z)),
        Vector((-14.08, 11.45, FLOOR_DECK_Z)),
    ]
    floor_with_holes(bm_oak, l1_floor_poly, holes=(), skirt_depth=0.14)

    # 2F Flight-Control Observation Mezzanine Oak Floor (Z = FLOOR_2F_Z = 4.020 m) with crisp stairwell cutout!
    l2_floor_poly = [
        Vector((x, y, FLOOR_2F_Z)) for x, y in l2_pts
    ] + [
        Vector((-2.54, 11.65, FLOOR_2F_Z)),
        Vector((-11.55, 11.65, FLOOR_2F_Z)),
    ]
    stair_hole = [
        Vector((OFF_STAIR_X0 - 0.02, OFF_STAIR_Y0 - 0.02, FLOOR_2F_Z)),
        Vector((OFF_STAIR_X0 - 0.02, OFF_STAIR_Y1 + 0.02, FLOOR_2F_Z)),
        Vector((OFF_STAIR_X1 + 0.02, OFF_STAIR_Y1 + 0.02, FLOOR_2F_Z)),
        Vector((OFF_STAIR_X1 + 0.02, OFF_STAIR_Y0 - 0.02, FLOOR_2F_Z)),
    ]
    floor_with_holes(bm_oak, l2_floor_poly, holes=[stair_hole], skirt_depth=0.34)
    # 1F Acoustic Ceiling Slab underside (Z = CEIL_1F_Z = 3.680 m) enclosing the intermediate slab thickness cleanly
    l1_ceil_poly = [Vector((p.x, p.y, CEIL_1F_Z)) for p in reversed(l2_floor_poly)]
    ceil_hole = [Vector((p.x, p.y, CEIL_1F_Z)) for p in reversed(stair_hole)]
    # Build inverted ceiling soffit (normal pointing -Z down into 1F office!)
    c_loops = [l1_ceil_poly, ceil_hole]
    c_verts = [bm_div.verts.new(p) for path in c_loops for p in path]
    for tri in tessellate_polygon(c_loops):
        f = bm_div.faces.new([c_verts[i] for i in tri])
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()

    # Interior 1F -> 2F Open-Riser Oak + Brushed Steel + Glass Staircase (24 risers @ 0.160 m <= 0.165 m!)
    dz_s = (FLOOR_2F_Z - FLOOR_DECK_Z) / STAIR_RISERS  # 0.160 m
    dy_s = (OFF_STAIR_Y1 - OFF_STAIR_Y0) / STAIR_RISERS  # 0.300 m
    st_xm = 0.5 * (OFF_STAIR_X0 + OFF_STAIR_X1)
    st_w = OFF_STAIR_X1 - OFF_STAIR_X0
    for k in range(STAIR_RISERS):
        ya = OFF_STAIR_Y0 + k * dy_s
        yb = ya + dy_s + 0.030
        zk = FLOOR_DECK_Z + (k + 1) * dz_s
        add_box(bm_oak, (st_xm, 0.5 * (ya + yb), zk - 0.028), (st_w - 0.08, yb - ya, 0.056))
    # Twin brushed-steel diagonal stringers + sloped steel handrails + frameless glass side guards
    for sx in (OFF_STAIR_X0 + 0.05, OFF_STAIR_X1 - 0.05):
        p_b = Vector((sx, OFF_STAIR_Y0, FLOOR_DECK_Z))
        p_t = Vector((sx, OFF_STAIR_Y1, FLOOR_2F_Z))
        hst.add_beam(bm_steel, p_b - Z_AXIS * 0.04, p_t - Z_AXIS * 0.10, 0.042, 0.12)
        hst.add_beam(bm_steel, p_b + Z_AXIS * 1.02, p_t + Z_AXIS * 1.02, 0.024, 0.024)
        bm_glass.faces.new((
            bm_glass.verts.new(p_b + Z_AXIS * 0.04),
            bm_glass.verts.new(p_t + Z_AXIS * 0.04),
            bm_glass.verts.new(p_t + Z_AXIS * 1.00),
            bm_glass.verts.new(p_b + Z_AXIS * 1.00),
        ))
    # 2F Stairwell Perimeter Glass Balustrade (West, South, East edges — North edge Y = OFF_STAIR_Y1 is open exit!)
    for p0, p1 in [
        (Vector((OFF_STAIR_X0 - 0.02, OFF_STAIR_Y1, FLOOR_2F_Z)), Vector((OFF_STAIR_X0 - 0.02, OFF_STAIR_Y0 - 0.02, FLOOR_2F_Z))),
        (Vector((OFF_STAIR_X0 - 0.02, OFF_STAIR_Y0 - 0.02, FLOOR_2F_Z)), Vector((OFF_STAIR_X1 + 0.02, OFF_STAIR_Y0 - 0.02, FLOOR_2F_Z))),
        (Vector((OFF_STAIR_X1 + 0.02, OFF_STAIR_Y0 - 0.02, FLOOR_2F_Z)), Vector((OFF_STAIR_X1 + 0.02, OFF_STAIR_Y1, FLOOR_2F_Z))),
    ]:
        hst.add_beam(bm_steel, p0 + Z_AXIS * 0.04, p1 + Z_AXIS * 0.04, 0.028, 0.045)
        hst.add_beam(bm_steel, p0 + Z_AXIS * GUARD_HEIGHT_M, p1 + Z_AXIS * GUARD_HEIGHT_M, 0.024, 0.024)
        bm_glass.faces.new((
            bm_glass.verts.new(p0 + Z_AXIS * 0.06),
            bm_glass.verts.new(p1 + Z_AXIS * 0.06),
            bm_glass.verts.new(p1 + Z_AXIS * (GUARD_HEIGHT_M - 0.02)),
            bm_glass.verts.new(p0 + Z_AXIS * (GUARD_HEIGHT_M - 0.02)),
        ))

    # =========================================================================
    # 5. BESPOKE FLIGHT-CONTROL WORKSTATIONS, CYAN TELEMETRY MONITORS (`role=20`),
    #    BACKLIT TECHNICAL BOOKCASES & WARM LINEAR CEILING LIGHTS (1F & 2F)!
    # =========================================================================
    uv_scr = bm_scr.loops.layers.uv.get("UVMap") or bm_scr.loops.layers.uv.new("UVMap")

    def add_mission_desk(cx, cy, fz, yaw_deg, width=1.85, depth=0.78):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, fz))
        # Oak desktop at 1:1 height (0.75 m) + dark bronze pedestal legs + modesty panel
        add_box(bm_oak,   base + rot @ Vector((0.0, 0.0, 0.74)), (width, depth, 0.045), rot)
        add_box(bm_frame, base + rot @ Vector((-0.44 * width, 0.0, 0.36)), (0.06, depth - 0.08, 0.72), rot)
        add_box(bm_frame, base + rot @ Vector(( 0.44 * width, 0.0, 0.36)), (0.06, depth - 0.08, 0.72), rot)
        add_box(bm_teal,  base + rot @ Vector((0.0, -0.34 * depth, 0.44)), (width - 0.14, 0.035, 0.48), rot)
        # Dual curved-bezel glowing cyan telemetry monitors (`control_screen`, role=20) on steel stands!
        for mx in (-0.42, 0.42):
            m_pos = base + rot @ Vector((mx, -0.18, 0.76))
            add_box(bm_steel, m_pos + Z_AXIS * 0.10, (0.06, 0.06, 0.20), rot)
            add_box(bm_frame, m_pos + rot @ Vector((0.0, 0.02, 0.34)), (0.64, 0.035, 0.38), rot)
            # Screen faces BOTH -Y (visible through front glass!) and +Y (facing Seated operator!)
            for sign_f, y_s in ((1.0, 0.040), (-1.0, -0.002)):
                pts = [
                    m_pos + rot @ Vector((-0.29 * sign_f, y_s, 0.17)),
                    m_pos + rot @ Vector(( 0.29 * sign_f, y_s, 0.17)),
                    m_pos + rot @ Vector(( 0.29 * sign_f, y_s, 0.51)),
                    m_pos + rot @ Vector((-0.29 * sign_f, y_s, 0.51)),
                ]
                f = bm_scr.faces.new([bm_scr.verts.new(p) for p in pts])
                for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
                    loop[uv_scr].uv = uv

    for dx, dy, dyaw in OFFICE_1F_DESK_ARC:
        add_mission_desk(dx, dy, FLOOR_DECK_Z, dyaw, width=1.82, depth=0.76)
    for dx, dy, dyaw in MEZZ_2F_DESK_ARC:
        add_mission_desk(dx, dy, FLOOR_2F_Z, dyaw, width=1.88, depth=0.78)

    # Large Hero Cyan Mission-Control Wall Status Display (`control_screen` role=20, visible right through the front office glazing like clean image!)
    for wx, wy, wz, sw, sh in [
        (-8.40, 0.25, FLOOR_DECK_Z + 1.85, 2.20, 1.25),   # Suspended 1F glowing telemetry display facing -Y!
        (-5.20, 3.60, FLOOR_2F_Z + 1.80,   2.10, 1.15),   # 2F mission-status display facing -Y!
    ]:
        add_box(bm_frame, (wx, wy + 0.04, wz), (sw + 0.12, 0.08, sh + 0.12))
        pts = [
            Vector((wx - 0.5 * sw, wy - 0.005, wz - 0.5 * sh)),
            Vector((wx + 0.5 * sw, wy - 0.005, wz - 0.5 * sh)),
            Vector((wx + 0.5 * sw, wy - 0.005, wz + 0.5 * sh)),
            Vector((wx - 0.5 * sw, wy - 0.005, wz + 0.5 * sh)),
        ]
        f = bm_scr.faces.new([bm_scr.verts.new(p) for p in pts])
        for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            loop[uv_scr].uv = uv

    # Built-in Backlit Warm Oak Engineering Bookcases (matching glowing shelves in clean image!)
    for _name, fz, cx, cy, yaw_deg, width, depth, height, shelves in SHELF_SPECS:
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, fz))
        add_box(bm_oak, base + rot @ Vector((0.0, depth * 0.46, 0.5 * height)), (width, 0.032, height), rot)
        for ux in (-0.5 * width + 0.02, -0.17 * width, 0.17 * width, 0.5 * width - 0.02):
            add_box(bm_oak, base + rot @ Vector((ux, 0.0, 0.5 * height)), (0.038, depth, height), rot)
        for s_idx in range(shelves + 1):
            zh = 0.04 + s_idx * (height - 0.08) / shelves
            add_box(bm_oak, base + rot @ Vector((0.0, 0.0, zh)), (width, depth, 0.036), rot)
            if 1 <= s_idx <= shelves:
                p0 = base + rot @ Vector((-0.46 * width, depth * 0.34, zh - 0.022))
                p1 = base + rot @ Vector(( 0.46 * width, depth * 0.34, zh - 0.022))
                hst.add_beam(bm_led, p0, p1, 0.009, 0.007)
        add_box(bm_frame, base + rot @ Vector((0.0, -0.02, 0.02)), (width - 0.02, depth - 0.06, 0.04), rot)

    # Warm Linear Recessed Ceiling LED Fixtures across 1F Office & 2F Mezzanine (exact match to glowing warm strips inside glass in clean image!)
    for lx in (-11.60, -9.20, -6.80, -4.40):
        add_box(bm_frame, (lx, -4.50, CEIL_1F_Z - 0.02), (0.14, 7.60, 0.04))
        add_box(bm_led,   (lx, -4.50, CEIL_1F_Z - 0.04), (0.08, 7.45, 0.025))
    for lx in (-10.80, -6.20):
        add_box(bm_frame, (lx,  5.20, CEIL_1F_Z - 0.02), (0.14, 7.20, 0.04))
        add_box(bm_led,   (lx,  5.20, CEIL_1F_Z - 0.04), (0.08, 7.05, 0.025))
    # 2F Mezzanine warm linear ceiling strips sloping smoothly just below the 2F roof soffit!
    for lx in (-8.80, -6.40, -4.20):
        zc = mezz_2f_roof_z(lx, 0.0) - (0.64 + 0.24 * max(0.0, (lx + 12.8) / 10.6))
        add_box(bm_frame, (lx, -0.80, zc),        (0.14, 10.20, 0.04))
        add_box(bm_led,   (lx, -0.80, zc - 0.025), (0.08, 10.05, 0.025))

    for b in (bm_div, bm_frame, bm_glass, bm_steel, bm_oak, bm_led, bm_scr, bm_teal):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("bay_office_dividing_wall", bm_div,   mats["concrete_wall"], smooth=False, uv_scale=0.35),
        hst.link_mesh("glazing_frames",           bm_frame, mats["frame"],         smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass",      bm_glass, mats["glass"],         smooth=False, uv_scale=0.50),
        hst.link_mesh("office_steel_hardware",    bm_steel, mats["steel"],         smooth=True, sharp_deg=35.0, uv_scale=0.90),
        hst.link_mesh("office_oak_floors_stair",  bm_oak,   mats["oak"],           smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("office_ceiling_leds",      bm_led,   mats["led"],           smooth=False, uv_scale=1.0),
        hst.link_mesh("office_telemetry_screens", bm_scr,   mats["screen"],        smooth=False, auto_uv=False),
        hst.link_mesh("office_teal_accents",      bm_teal,  mats["teal"],          smooth=True, sharp_deg=38.0, uv_scale=0.50),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 5: Flush Concrete Hangar Floor & Aprons, Painted Yellow Shuttle Markings
#          & Buried Hillside Retaining Foundation Plinth (`Z = -1.80 m`)
# ---------------------------------------------------------------------------
def build_apron_markings_and_plinth(mats):
    """Build buried hillside plinth (`Z=-1.80 m`), flush concrete hangar apron & yellow bay stripes."""
    bm_plinth = bmesh.new()
    bm_apron = bmesh.new()
    bm_stripes = bmesh.new()

    # 1. Buried Hillside Retaining Plinth (`foundation_plinth`, Z = -1.80 .. +0.16 m)
    #    Matches full XY hangar + apron perimeter cleanly so hillside arrival pads NEVER float!
    plinth_ring = [
        Vector((-15.40, -15.42, 0.0)), Vector(( 15.40, -15.42, 0.0)),
        Vector(( 15.56,  -8.00, 0.0)), Vector(( 15.56,  11.80, 0.0)),
        Vector(( 14.20,  15.42, 0.0)), Vector((-14.20,  15.42, 0.0)),
        Vector((-15.56,  11.80, 0.0)), Vector((-15.56,  -8.00, 0.0)),
    ]
    sj.top_slab(bm_plinth, plinth_ring, APRON_LIP_Z - 0.005, SKIRT_BOTTOM_Z, bevel=0.0)

    # 2. Continuous Flush Polished Concrete Hangar Deck + Front (-Y) & Rear (+Y) Aprons (`hangar_apron_floor`)
    #    Gentle 1.4% slope from Z = APRON_LIP_Z (0.145 m) at Y = -15.48 up to FLOOR_DECK_Z (0.180 m) at Y = -13.00,
    #    flat at Z = 0.180 m across Y in [-13.00, +13.00], gentle 1.4% slope down to 0.145 m at Y = +15.48!
    #    Note: `apron` in name keeps cook.py from decimating our walkable slab!
    apron_xs = [-15.42, -14.20, -3.00, -2.55, 0.00, 6.25, 15.05, 15.48]
    apron_ys = [
        (APRON_Y_FRONT, APRON_LIP_Z),
        (-13.00,        FLOOR_DECK_Z),
        ( -9.60,        FLOOR_DECK_Z),
        (  0.00,        FLOOR_DECK_Z),
        ( 11.65,        FLOOR_DECK_Z),
        ( 13.00,        FLOOR_DECK_Z),
        (APRON_Y_REAR,  APRON_LIP_Z),
    ]
    # Build solid stepped-ramps concrete slab (closed manifold, flat walkable top, zero z-fighting with 1F oak floor!)
    # Offset oak floor zone (X in [-14.08, -2.85], Y in [-9.60, +11.45]) 10 mm lower underneath so oak sits crisp on top!
    top_grid, bot_grid = [], []
    for y, zt in apron_ys:
        rt, rb = [], []
        for x in apron_xs:
            # Slightly recess concrete directly beneath 1F oak office floor so ZERO z-fighting!
            z_use = (zt - 0.014) if (-14.15 <= x <= -2.85 and -9.55 <= y <= 11.40) else zt
            rt.append(bm_apron.verts.new((x, y, z_use)))
            rb.append(bm_apron.verts.new((x, y, 0.0)))
        top_grid.append(rt)
        bot_grid.append(rb)
    ny_a, nx_a = len(apron_ys), len(apron_xs)
    for iy in range(ny_a - 1):
        for ix in range(nx_a - 1):
            bm_apron.faces.new((top_grid[iy][ix], top_grid[iy][ix + 1], top_grid[iy + 1][ix + 1], top_grid[iy + 1][ix]))
            bm_apron.faces.new((bot_grid[iy][ix], bot_grid[iy + 1][ix], bot_grid[iy + 1][ix + 1], bot_grid[iy][ix + 1]))
    for ix in range(nx_a - 1):
        bm_apron.faces.new((bot_grid[0][ix], bot_grid[0][ix + 1], top_grid[0][ix + 1], top_grid[0][ix]))
        bm_apron.faces.new((top_grid[-1][ix], top_grid[-1][ix + 1], bot_grid[-1][ix + 1], bot_grid[-1][ix]))
    for iy in range(ny_a - 1):
        bm_apron.faces.new((top_grid[iy][0], top_grid[iy + 1][0], bot_grid[iy + 1][0], bot_grid[iy][0]))
        bm_apron.faces.new((bot_grid[iy][-1], bot_grid[iy + 1][-1], top_grid[iy + 1][-1], top_grid[iy][-1]))

    # 3. Crisp Painted Safety-Yellow Shuttle Bay Alignment Markings (`Z = FLOOR_DECK_Z + 0.005 m`)
    #    Matching the iconic bright safety-yellow concrete grid lines in `asymmetric_hangar-clean.png`!
    def add_stripe(x0, y0, x1, y1, w=0.14):
        p0 = Vector((x0, y0, 0.0))
        p1 = Vector((x1, y1, 0.0))
        d = p1 - p0
        ln = d.length
        if ln < 0.05:
            return
        u = d / ln
        n = Vector((-u.y, u.x, 0.0)) * (0.5 * w)
        def sz(y):
            if y < -13.0:
                t = max(0.0, min(1.0, (y - APRON_Y_FRONT) / (-13.0 - APRON_Y_FRONT)))
                return APRON_LIP_Z + t * (FLOOR_DECK_Z - APRON_LIP_Z) + 0.005
            return FLOOR_DECK_Z + 0.005
        z0, z1 = sz(y0), sz(y1)
        bm_stripes.faces.new((
            bm_stripes.verts.new(p0 - n + Z_AXIS * z0),
            bm_stripes.verts.new(p0 + n + Z_AXIS * z0),
            bm_stripes.verts.new(p1 + n + Z_AXIS * z1),
            bm_stripes.verts.new(p1 - n + Z_AXIS * z1),
        ))

    # Longitudinal shuttle bay guide rails & centerline running from front apron (Y = -14.8) deep into bay (Y = +8.5)!
    for sx, sw in [(-1.40, 0.14), (1.20, 0.16), (6.25, 0.22), (11.30, 0.16), (13.90, 0.14)]:
        # Split at Y = -13.0 so stripe conforms cleanly over the gentle 1.4% apron slope!
        add_stripe(sx, -14.80, sx, -13.00, w=sw)
        add_stripe(sx, -13.00, sx,   8.20, w=sw)
    # Cross-bay shuttle parking alignment bars (exact visual rhythm of `asymmetric_hangar-clean.png`!)
    for sy, sw in [(-12.60, 0.18), (-9.40, 0.18), (-5.20, 0.15), (-0.80, 0.15), (3.60, 0.15), (8.20, 0.18)]:
        add_stripe(-1.40, sy, 13.90, sy, w=sw)
    # Pedestrian safety corridor crosswalk lane leading to `office_front_entry` (`X in [-4.5, -3.0]`)
    add_stripe(-4.60, -14.40, -4.60, -13.00, w=0.12)
    add_stripe(-4.60, -13.00, -4.60, -10.10, w=0.12)
    add_stripe(-2.85, -14.40, -2.85, -13.00, w=0.12)
    add_stripe(-2.85, -13.00, -2.85, -10.10, w=0.12)

    for b in (bm_plinth, bm_apron, bm_stripes):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("foundation_plinth",     bm_plinth,  mats["dark_stone"],     smooth=True, sharp_deg=35.0, uv_scale=0.30),
        hst.link_mesh("hangar_apron_floor",    bm_apron,   mats["concrete_floor"], smooth=False, uv_scale=0.35),
        hst.link_mesh("floor_safety_markings", bm_stripes, mats["floor_yellow"],   smooth=False, uv_scale=0.50),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Walkable 2-Storey Collision (`collision.json`) + `walk_spec.json`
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

    def add_ramp_quad(p00, p10, p11, p01):
        for tri in ((p00, p10, p11), (p00, p11, p01)):
            n = (tri[1] - tri[0]).cross(tri[2] - tri[0])
            if n.z < 0:
                tri = tri[::-1]
            walk_tris.append([[round(v, 3) for v in p] for p in tri])

    # 1. Walkable horizontal decks & aprons (hangar apron/deck, 1F & 2F office oak floors, catwalk deck!)
    for name in ("hangar_apron_floor", "office_oak_floors_stair", "catwalk_deck_concrete"):
        o = bpy.data.objects.get(name)
        if o:
            # Exclude individual stair treads from `office_oak_floors_stair` & `catwalk_deck_concrete`?
            # Actually treads sit strictly inside the stair volumes — keeping clean sloped ramp strips
            # at exact tread nosings makes walking ultra-smooth (zero stair stutter!).
            mesh = o.data
            mesh.calc_loop_triangles()
            M = o.matrix_world
            for tri in mesh.loop_triangles:
                pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
                n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                if n.length * 0.5 < 1e-4:
                    continue
                n.normalize()
                if n.z < 0.85:
                    continue
                cz = sum(p.z for p in pts) / 3.0
                # Keep only true floor/apron/catwalk slabs (not stair treads, desk tops, or shelf tops!)
                if not (0.12 <= cz <= 0.22 or 3.96 <= cz <= 4.08):
                    continue
                walk_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    # 2. Smooth Walkable Stair Ramps (1F->2F Office Stair & Bay->Catwalk Industrial Steel Stair!)
    #    Subdivided into 12 smooth segments so Walker::Advance steps <= 0.160 m cleanly up & down!
    for k in range(12):
        t0, t1 = k / 12.0, (k + 1) / 12.0
        # Office 1F -> 2F stair along +Y (X in [OFF_STAIR_X0, OFF_STAIR_X1])
        ya = OFF_STAIR_Y0 + t0 * (OFF_STAIR_Y1 - OFF_STAIR_Y0)
        yb = OFF_STAIR_Y0 + t1 * (OFF_STAIR_Y1 - OFF_STAIR_Y0)
        za = FLOOR_DECK_Z + t0 * (FLOOR_2F_Z - FLOOR_DECK_Z)
        zb = FLOOR_DECK_Z + t1 * (FLOOR_2F_Z - FLOOR_DECK_Z)
        add_ramp_quad(
            Vector((OFF_STAIR_X0, ya, za)), Vector((OFF_STAIR_X1, ya, za)),
            Vector((OFF_STAIR_X1, yb, zb)), Vector((OFF_STAIR_X0, yb, zb)),
        )
        # Bay -> Catwalk steel stair along -X (Y in [BAY_STAIR_Y0, BAY_STAIR_Y1])
        xa = BAY_STAIR_X_BOT + t0 * (BAY_STAIR_X_TOP - BAY_STAIR_X_BOT)
        xb = BAY_STAIR_X_BOT + t1 * (BAY_STAIR_X_TOP - BAY_STAIR_X_BOT)
        add_ramp_quad(
            Vector((xa, BAY_STAIR_Y0, za)), Vector((xa, BAY_STAIR_Y1, za)),
            Vector((xb, BAY_STAIR_Y1, zb)), Vector((xb, BAY_STAIR_Y0, zb)),
        )

    # 3. Wall Collision: closed glazing, dividing wall, stair guards, catwalk yellow railings, shell vertical walls!
    for name in ("architectural_glass", "bay_office_dividing_wall", "catwalk_yellow_rails"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_filter=7.50)

    # Add crisp thin barrier wall strips along the catwalk yellow railings so barriers NEVER slip between tubular bars!
    def add_barrier_wall(p0, p1, z0, z1):
        a0, a1 = Vector((p0[0], p0[1], z0)), Vector((p1[0], p1[1], z0))
        b0, b1 = Vector((p0[0], p0[1], z1)), Vector((p1[0], p1[1], z1))
        for tri in ((a0, a1, b1), (a0, b1, b0)):
            wall_tris.append([[round(v, 3) for v in p] for p in tri])

    # Catwalk continuous vertical fall-prevention collision planes (Z = 4.02..5.25)
    add_barrier_wall((-2.45, -4.46), (-0.58, -4.46), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)
    add_barrier_wall((-0.58, -4.46), (-0.58,  9.64), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)
    add_barrier_wall((-0.58,  9.64), ( 3.55,  9.64), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)
    add_barrier_wall(( 5.05,  9.64), (12.56,  9.64), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)
    add_barrier_wall((12.56,  9.64), (12.56, 11.55), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)
    add_barrier_wall(( 3.58, BAY_STAIR_Y0 + 0.04), ( 5.02, BAY_STAIR_Y0 + 0.04), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)
    add_barrier_wall(( 3.58, BAY_STAIR_Y0 + 0.04), ( 3.58, 9.64), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)

    # Decimated shell vertical walls (below Z = 7.5 m so overhead roof vault doesn't waste wall_tris)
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
    add_mesh_tris(dup, wall_tris, nz_max=0.55, z_max_filter=7.50)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # 4. Walk Spec (`walk_spec.json`):
    #    - `prepend_access: true`, `instances: [0, 1]`
    #    - Route 1: Front apron -> Shuttle bay under yellow gantry crane -> Office front door -> 1F Office ->
    #               Up 1F->2F oak stair -> 2F Flight-Control Mezzanine -> Mezzanine-to-Catwalk door ->
    #               Elevated Hangar Catwalk -> Down Industrial Steel Stair -> Back onto Main Shuttle Bay!
    #    - Route 2: Front apron -> Shuttle bay -> Bay-to-Office Airlock Door -> 1F Office -> back ->
    #               Rear Personnel Door -> Rear `+Y` service apron!
    f1 = FLOOR_DECK_Z
    f2 = FLOOR_2F_Z
    st_x = 0.5 * (OFF_STAIR_X0 + OFF_STAIR_X1)  # -8.85
    bst_y = 0.5 * (BAY_STAIR_Y0 + BAY_STAIR_Y1)  # +8.80

    off_stair_pts = [
        [round(st_x, 3), round(OFF_STAIR_Y0 + (OFF_STAIR_Y1 - OFF_STAIR_Y0) * k / 12.0, 3), round(f1 + (f2 - f1) * k / 12.0, 3)]
        for k in range(13)
    ]
    bay_stair_down_pts = [
        [round(BAY_STAIR_X_TOP + (BAY_STAIR_X_BOT - BAY_STAIR_X_TOP) * k / 12.0, 3), round(bst_y, 3), round(f2 + (f1 - f2) * k / 12.0, 3)]
        for k in range(13)
    ]

    route_full_tour = [
        [ 0.00, -14.60, 0.157],     # Front -Y flush concrete apron (seamless from street!)
        [ 2.80, -12.60, f1],        # Sweeping approach into grand open shuttle bay
        [ 5.60,  -8.00, f1],        # Enter beneath cantilevered main arch brow
        [ 6.20,  -3.60, f1],        # Directly beneath signature bright yellow gantry crane!
        [ 6.20,   3.50, f1],        # Center of cavernous shuttle bay (under skylights!)
        [ 2.50,  -5.50, f1],        # Loop back toward front open apron
        [ 2.50, -11.40, f1],        # Step cleanly out onto open -Y front apron (clear of arch pier!)
        [-3.75, -11.40, f1],        # Line up dead-center with glowing office front entry
        [-3.75,  -9.60, f1],        # Straight through opened `office_front_entry`!
        [-4.20,  -6.20, f1],        # Inside 1F Flight-Control Office (wide open aisle)
        [-5.10,  -1.80, f1],        # Mid-office circulation aisle
        [-8.85,  -0.60, f1],        # Approach 1F->2F oak/steel staircase
        *off_stair_pts,             # Ascend 24 risers @ 0.160 m cleanly to 2F!
        [-8.85,   8.80, f2],        # 2F top landing
        [-6.60,   8.20, f2],        # Turn into 2F glazed flight-control observation mezzanine
        [-5.20,   2.20, f2],        # 2F mezzanine overlook facing shuttle bay & gantry crane
        [-5.20,  -1.80, f2],        # Panoramic overlook toward front spaceport apron
        [-4.40,   4.92, f2],        # Line up dead-center with `mezzanine_catwalk_door`
        [-2.55,   4.92, f2],        # Straight through opened `mezzanine_catwalk_door`!
        [-1.48,   4.92, f2],        # Step onto elevated steel hangar maintenance catwalk!
        [-1.48,  10.55, f2],        # Walk along side catwalk to rear bulkhead corner
        [ 4.25,  10.55, f2],        # Walk across rear catwalk overlooking shuttle bay & crane!
        [ 4.25,   8.80, f2],        # Turn onto top landing of industrial steel access stair
        *bay_stair_down_pts,        # Descend 24 risers @ 0.160 m cleanly back to bay floor!
        [13.10,   8.80, f1],        # Bottom of steel stair on shuttle bay floor
        [11.50,   5.00, f1],        # Open shuttle bay floor
    ]

    route_airlock_and_rear = [
        [ 0.00, -14.60, 0.157],     # Front -Y flush concrete apron
        [ 0.40, -11.20, f1],        # Approach shuttle bay
        [ 0.40,  -1.48, f1],        # Inside shuttle bay opposite airlock door
        [-2.65,  -1.48, f1],        # Straight through opened `bay_office_airlock`!
        [-4.80,  -1.48, f1],        # Inside 1F Flight-Control Office
        [ 0.92,  -1.48, f1],        # Back through airlock into shuttle bay
        [ 0.92,   8.50, f1],        # Walk toward rear hangar bulkhead personnel door
        [ 0.92,  11.92, f1],        # Straight through opened `rear_personnel_door`!
        [ 0.92,  14.20, 0.164],     # Out onto rear +Y paved concrete service apron!
    ]

    def subdivide_route(pts, max_seg=2.5):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            n = max(1, int(math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / max_seg)))
            for k in range(1, n + 1):
                t = k / n
                out.append([round(a[j] + (b[j] - a[j]) * t, 3) for j in range(3)])
        return out

    walk_spec = {
        "id": "asymmetric_hangar",
        "instances": [0, 1],
        "routes": [
            {"name": "apron_bay_office_mezzanine_catwalk", "prepend_access": True, "points": subdivide_route(route_full_tour)},
            {"name": "bay_airlock_and_rear_personnel",     "prepend_access": True, "points": subdivide_route(route_airlock_and_rear)},
        ],
        "door_checks": [
            {"name": "office_front_entry",     "from": [-3.75, -10.80, f1], "to": [-3.75, -8.30, f1]},
            {"name": "bay_office_airlock",     "from": [-1.20,  -1.48, f1], "to": [-4.10, -1.48, f1]},
            {"name": "mezzanine_catwalk_door", "from": [-3.90,   4.92, f2], "to": [-1.35,  4.92, f2]},
            {"name": "rear_personnel_door",    "from": [ 0.92,  10.40, f1], "to": [ 0.92, 13.40, f1]},
        ],
        "barriers": [
            {"name": "office_front_glazing",   "from": [-7.95, -11.20, f1], "to": [-7.95, -8.40, f1]},
            {"name": "bay_right_wall",         "from": [13.50,   0.00, f1], "to": [16.50,  0.00, f1]},
            {"name": "bay_rear_bulkhead",      "from": [ 6.20,  10.40, f1], "to": [ 6.20, 13.40, f1]},
            {"name": "mezz_bay_window",        "from": [-4.00,  -1.00, f2], "to": [-1.10, -1.00, f2]},
            {"name": "catwalk_side_rail",      "from": [-1.50,   2.00, f2], "to": [ 0.60,  2.00, f2]},
            {"name": "catwalk_rear_rail",      "from": [ 1.50,  10.60, f2], "to": [ 1.50,  8.40, f2]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 7: Zero-Conflict UV1 Packing & Cycles OPTIX GI Lightmap Bake (GPU Lock!)
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size=1024):
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get("UVMap"):
            hst.box_project_uv(o, scale=0.45, layer_name="UVMap")
        lm_uv = o.data.uv_layers.get("UVLightmap") or o.data.uv_layers.new(name="UVLightmap")
        lm_uv.active = True
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get("city_material", "")) if mat0 else ""
        if cm not in ("arch_glass", "arch_water"):
            bake_objs.append(o)

    from furnished_contacts import mesh_arrays, receivers

    def split_conflicting_polys(obj, grid_size):
        mesh = obj.data
        layer = mesh.uv_layers.get("UVLightmap")
        p, faces = mesh_arrays(obj)
        uv = np.empty((len(mesh.loops), 2), "f4")
        layer.data.foreach_get("uv", uv.ravel())
        uv[:, 1] = 1.0 - uv[:, 1]
        uv = uv * grid_size - 0.5
        loops = np.empty_like(faces)
        mesh.loop_triangles.foreach_get("loops", loops.ravel())
        poly_idx = np.empty(len(mesh.loop_triangles), "i4")
        mesh.loop_triangles.foreach_get("polygon_index", poly_idx)
        tri_uv = uv[loops]
        first = np.maximum(0, np.ceil(tri_uv.min(axis=1)).astype(int))
        last = np.minimum(grid_size - 1, np.floor(tri_uv.max(axis=1)).astype(int))
        xyz = np.zeros((grid_size, grid_size, 3), "f4")
        occ = np.zeros((grid_size, grid_size), bool)
        bad_polys = set()
        for i in np.flatnonzero(np.all(last >= first, axis=1)):
            (x0, y0), (x1, y1) = first[i], last[i]
            a, b, c = tri_uv[i]
            u, v = b - a, c - a
            det = u[0] * v[1] - u[1] * v[0]
            if abs(det) < 1e-6:
                continue
            y, x = np.ogrid[y0:y1 + 1, x0:x1 + 1]
            s = ((x - a[0]) * v[1] - (y - a[1]) * v[0]) / det
            t = ((y - a[1]) * u[0] - (x - a[0]) * u[1]) / det
            mask = (s >= 0) & (t >= 0) & (s + t <= 1)
            if not mask.any():
                continue
            p0, p1, p2 = p[faces[i]]
            pts = p0 + s[mask, None] * (p1 - p0) + t[mask, None] * (p2 - p0)
            box = np.s_[y0:y1 + 1, x0:x1 + 1]
            already = occ[box][mask]
            if already.any():
                clash = already & (np.sum((xyz[box][mask] - pts) ** 2, axis=1) > 0.001 ** 2)
                if clash.any():
                    bad_polys.add(int(poly_idx[i]))
            xyz[box][mask] = pts
            occ[box][mask] = True
        if not bad_polys:
            return 0
        scale_uv = 0.05
        for pi in bad_polys:
            poly = mesh.polygons[pi]
            n = Vector(poly.normal).normalized()
            ax = Vector((1, 0, 0)) if abs(n.z) > 0.9 else Vector((0, 0, 1))
            t1 = n.cross(ax).normalized()
            t2 = n.cross(t1).normalized()
            origin = Vector(mesh.vertices[poly.vertices[0]].co)
            off_u = 10.0 + (pi % 100) * 0.5
            off_v = 10.0 + (pi // 100) * 0.5
            for li in poly.loop_indices:
                d = Vector(mesh.vertices[mesh.loops[li].vertex_index].co) - origin
                layer.data[li].uv = (off_u + d.dot(t1) * scale_uv, off_v + d.dot(t2) * scale_uv)
        mesh.update()
        return len(bad_polys)

    bpy.ops.object.select_all(action="DESELECT")
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(38.0), margin_method="FRACTION",
        island_margin=0.0010, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

    def uv_coverage_area(objs):
        tot = 0.0
        for obj in objs:
            obj.data.calc_loop_triangles()
            uv = obj.data.uv_layers["UVLightmap"]
            c = np.empty((len(obj.data.loops), 2), "f4")
            uv.data.foreach_get("uv", c.ravel())
            lp = np.empty((len(obj.data.loop_triangles), 3), "i4")
            obj.data.loop_triangles.foreach_get("loops", lp.ravel())
            tuv = c[lp]
            tot += float(0.5 * np.abs(
                (tuv[:, 1, 0] - tuv[:, 0, 0]) * (tuv[:, 2, 1] - tuv[:, 0, 1])
                - (tuv[:, 2, 0] - tuv[:, 0, 0]) * (tuv[:, 1, 1] - tuv[:, 0, 1])
            ).sum())
        return tot

    for shape, margin in [
        ("CONCAVE", 0.0022), ("CONCAVE", 0.0028),
        ("CONVEX",  0.0026), ("AABB",    0.0030), ("AABB", 0.0038),
    ]:
        bpy.ops.object.select_all(action="DESELECT")
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
        bpy.context.view_layer.objects.active = bake_objs[0]
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
        bpy.ops.object.mode_set(mode="OBJECT")
        cov = uv_coverage_area(bake_objs)
        conflicts = receivers(bake_objs, size)[3]
        print(f"UV1 packing {shape} margin={margin} -> overlapping texels = {conflicts}, uv_area = {cov:.3f}", flush=True)
        if not conflicts and cov >= 0.20:
            bpy.context.scene["lighting_pack"] = f"{shape} {margin} (area={cov:.3f})"
            return bake_objs
        fixed_any = sum(split_conflicting_polys(o, size) for o in bake_objs)
        if fixed_any:
            print(f"  Detached {fixed_any} self-overlapping UV1 polygons -> repacking...", flush=True)
            bpy.ops.object.select_all(action="DESELECT")
            for o in bake_objs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = bake_objs[0]
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.average_islands_scale()
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            cov = uv_coverage_area(bake_objs)
            conflicts = receivers(bake_objs, size)[3]
            print(f"UV1 repacked {shape} margin={margin} -> overlapping texels = {conflicts}, uv_area = {cov:.3f}", flush=True)
            if not conflicts and cov >= 0.20:
                bpy.context.scene["lighting_pack"] = f"{shape} {margin} (area={cov:.3f})"
                return bake_objs
    raise ValueError("UV1 charts still overlap (or collapsed) on the 1024x1024 lighting grid")


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=128):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="e2-asymmetric-hangar"):
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = "OPTIX"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == "OPTIX")
            scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
        except Exception:
            scene.cycles.device = "CPU"
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=96.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.24, 0.25, 0.22, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "skylight_glass"):
            go = bpy.data.objects.get(gname)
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

        print("BAKE 1/3: Cycles Short-Range Architectural AO (3.2m matching CityPixel meshVis)...", flush=True)
        world.light_settings.distance = 3.2
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="AO")
        ao_raw, bake_mask = read_bake(img_ao)
        if bake_mask.mean() < 0.15 or ao_raw[bake_mask].std() < 0.01:
            raise RuntimeError(f"Empty/flat AO bake detected: mask={bake_mask.mean():.3f}, std={ao_raw[bake_mask].std() if bake_mask.any() else 0:.4f}")
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        print("BAKE 2/3: Cycles Sky Daylight GI...", flush=True)
        saved_emit = []
        for m in bpy.data.materials:
            if m.node_tree:
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf and bsdf.inputs["Emission Strength"].default_value > 0:
                    saved_emit.append((bsdf, bsdf.inputs["Emission Strength"].default_value))
                    bsdf.inputs["Emission Strength"].default_value = 0.0
        img_sky = setup_bake_image("_BakeSky")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        sky_raw, sky_mask = read_bake(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles Warm Hangar Bay, Gantry & Flight-Control Wing GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        for lname, loc, energy, radius in [
            ("_BL_Bay_Front",   ( 6.20, -6.00, 8.10), 1600, 1.50),
            ("_BL_Bay_Mid",     ( 6.20,  0.50, 8.10), 1800, 1.60),
            ("_BL_Bay_Rear",    ( 6.20,  7.20, 7.60), 1600, 1.50),
            ("_BL_Bay_Right",   (12.80,  1.50, 4.20),  750, 1.20),
            ("_BL_Bay_Catwalk", ( 1.00,  9.80, 6.20),  650, 1.10),
            ("_BL_Off1_Front",  (-8.40, -6.20, CEIL_1F_Z - 0.35), 550, 0.90),
            ("_BL_Off1_Mid",    (-6.50, -1.20, CEIL_1F_Z - 0.35), 480, 0.85),
            ("_BL_Off1_Rear",   (-8.20,  6.20, CEIL_1F_Z - 0.35), 460, 0.85),
            ("_BL_Off2_Front",  (-6.80, -3.50, 6.40), 520, 0.85),
            ("_BL_Off2_Mid",    (-5.50,  2.50, 6.60), 480, 0.85),
            ("_BL_Off2_Rear",   (-6.50,  7.80, 6.50), 420, 0.80),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.72, 0.38)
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
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.06)

        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val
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
    p.add_argument("--tripo", type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA256:
        raise ValueError(f"Tripo draft SHA256 mismatch: {tripo_sha} != {EXPECTED_TRIPO_SHA256}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_hangar_materials(a.scans)

    shell, shell_aux, finish = build_ceramic_shell(mats)
    pv_objs, laminate = build_pv_laminates(shell, mats)
    bay_objs = build_shuttle_bay_interior(mats)
    off_objs, door_records = build_glazing_office_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    site_objs = build_apron_markings_and_plinth(mats)

    # CRITICAL: asymmetric_hangar_shell FIRST, solar_pv_arrays IMMEDIATELY BEFORE solar_pv_frames!
    all_objs = [shell, *pv_objs, *shell_aux, *bay_objs, *off_objs, *site_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "asymmetric_hangar"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"AAA-ARCH asymmetric_hangar: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"size={np.round(hi - lo, 3).tolist()}",
        flush=True,
    )

    if total_tris > 59000:
        raise ValueError(f"Fitted architecture exceeds LOD0 budget ({total_tris} > 59000)")

    col_path = export_walkable_collision(shell, a.out)
    if a.bake:
        lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples)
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
        "id": "asymmetric_hangar",
        "kind": "hangar",
        "floors": 2,
        "backend": "Class-A sculpted asymmetric hangar vault + overhead yellow gantry crane + 2F glazed flight-control wing + CC0 instanced prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], 0.0]],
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
        "roof_laminate": laminate,
        "shell_finish": finish,
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            "interactive_doors.py": hst.sha256_file(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": hst.sha256_file(Path(hst.__file__)),
            "shell_finish.py": hst.sha256_file(Path(shell_finish.__file__)),
            "surface_contacts.py": hst.sha256_file(Path(surface_contacts.__file__)),
            "roof_laminate.py": hst.sha256_file(Path(roof_laminate.__file__)),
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
