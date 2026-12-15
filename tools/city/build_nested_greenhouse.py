"""AAA twin-dome interlocking botanical greenhouse & CAD technical millwork generator for
`nested_greenhouse` (Lot D2, 4 city instances, 27.11 x 27.09 x 9.00 m, 1F walkable).

Architecture Layer (Layer 1 of 3):
  - Anchored to the verified Tripo H3.1 draft (`nested-greenhouse-269e9a8e/model.glb`,
    SHA-256 verified) and faithful to `nested_greenhouse-clean.png` with strict bounds:
      * `lo = [-13.55, -13.54, 0.000]`, `hi = [+13.55, +13.54, 9.000]`
      * Exact ground datum `lo[2] == 0.000`, front elevation facing `-Y`, unobstructed
        street arrival forecourt around `(0.0, -10.33)` covering all 4 city placements.
  - Monolithic Class-A OpenVDB white plaster shell (`Tripo_Carved_Shell`, SOLE user of
    `ceramic` material for unambiguous 5-LOD CITYLIB1 PV isolation, `components == 1`,
    `nonmanifold_edges == 0`, faired via `shell_finish.py`):
      * Dramatic sweeping primary vaulted arch shell on `-X` rising to `8.45 m`,
      * Signature cantilevered upper C-loop crest peaking at `Z = 9.000 m` EXACT with
        hollow teal-lined oval arch eye & warm amber LED inner contour halo,
      * Sweeping front-right hydro-pump sub-arch & curved recessed tank alcove,
      * Nested secondary vaulted greenhouse shell sweeping east & north to `+13.55/+13.54`,
      * Wide sculpted internal connecting arch passage linking Dome 1 and Dome 2,
      * Perimeter base plinth rim wrapped with glowing warm amber LED ground contours.
  - Coupled curved monocrystalline blue solar PV fields (`solar_pv_arrays` + `solar_pv_frames`)
    fitted via immutable `roof_laminate.py` on Dome 1 crown, Hydro-Pump sub-arch hood, and
    Dome 2 crown — verified across all 5 CITYLIB1 LODs (`>= 13.0 mm` clearance, 0 errors).
  - Full curved dark-teal structural steel rib-framed `arch_glass` vaults (`max_warp_mm == 0`)
    enclosing BOTH domes with warm overhead amber rib LEDs + 2 hinged operable tilted glass
    ridge vents with hydraulic actuator struts.
  - Elevated brushed-stainless ventilation/climate duct bridge (`satin_metal`) spanning across
    the sculptural waist beneath the upper C-loop with bolted flange collars & mitered elbows.
  - Glazed Hydro-Pump Technical Room (`X in [+1.55, +5.25], Y in [-9.00, -4.10]`) with:
      * 2 interactive hinged `CITYDOR1` double glass entry doors (`pump_room_door_left`,
        `pump_room_door_right`) + rear `pump_service_door` + Dome 1<->2 `climate_bridge_door`
        (4 interactive `CITYDOR1` doors total),
      * Interior brushed-stainless bioreactors, glowing cyan-blue control console
        (`control_screen`, `role=20`) & manufactured `service_panel` cabinets (`role=21`),
      * External twin cylindrical brushed-stainless nutrient tanks & overhead warm brass pipe
        manifold (`arch_brass`) on the front-right `-Y` apron.
  - Walkable dual-dome hydroponic interior (`FLOOR_Z = 0.140 m` seamless paved tile floor +
    flush `-Y` arrival apron ramp from `0.000`) with illuminated cream-stone raised hydroponic
    beds, under-bed warm LED toe-kicks, rich 2K `farm_soil` beds, sculpted lush rows of greens,
    red-leaf crops, and tall staked fruiting tomato vine trellises.
  - Exports `collision.json`, `walk_spec.json` (`instances: [0, 1, 2, 3]`, `prepend_access: true`),
    `doors.json`, `doors/*.glb`, 0-conflict UV1 Cycles OPTIX GI lightmap (`lightmap.png`,
    acquiring `G:/ExoluneAssets/vague4-aaa-2026-12-15/gpu.lock`), `master.blend`, `master.glb`,
    and `source.json`.
"""
import argparse
import contextlib
import ctypes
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

RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/nested_greenhouse/tripo-out/nested-greenhouse-269e9a8e/model.glb"
)
EXPECTED_TRIPO_SHA = "cbe3a7f9ea12d2d4cc02613bbdf3120bb6454edb31d49b32a869a86e56e3c464"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague4-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# Strict Bounds & Architectural Datums (metres, local +Z up, front = -Y)
# Baseline: lo=[-13.56, -13.54, 0.0], hi=[13.55, 13.54, 9.00], sz=[27.11, 27.09, 9.00]
# ---------------------------------------------------------------------------
TARGET_X_MIN = -13.550
TARGET_X_MAX = +13.550
TARGET_Y_MIN = -13.540
TARGET_Y_MAX = +13.540
TARGET_Z_MIN = 0.000
TARGET_Z_MAX = 9.000

PRIMARY_ENTRY_XY = (0.0, -10.330)
FLOOR_Z = 0.140           # Seamless interior paved floor (flush ramp from 0.000 at -Y apron!)
BED_TOP_Z = 0.720         # Raised cream-stone hydroponic planter rim (0.58 m ergonomic height)
SOIL_Z = 0.660            # Rich dark hydroponic growing substrate surface inside every bed
PUMP_CEIL_Z = 3.220       # Clear ceiling inside glazed Hydro-Pump Technical Room (3.08 m clear!)

DOOR_H_PUMP = 2.280       # Double glass doors & service door (within [2.15, 2.40] m)
DOOR_H_BRIDGE = 2.320     # Internal Dome 1 <-> Dome 2 climate divider sliding glass door
DOOR_HANDLE_H = 1.050     # 1:1 adult vertical pull handle height above FLOOR_Z

# Hydro-Pump Technical Room interior bounds (shared with assemble_nested_greenhouse.py)
PUMP_X0, PUMP_X1 = 1.60, 5.25
PUMP_Y0, PUMP_Y1 = -8.95, -4.15

# Internal connecting arch climate-zone divider X & Y span
BRIDGE_X = 1.35
BRIDGE_Y0, BRIDGE_Y1 = 0.50, 6.00
BRIDGE_DOOR_Y0, BRIDGE_DOOR_Y1 = 2.40, 4.10

# Raised Hydroponic Bed Specs (shared with assemble_nested_greenhouse.py for 1:1 botanical prop layering!)
# Each entry: (name, x0, x1, y0, y1, kind)
HYDROPONIC_BEDS = [
    # Dome 1 — West Inner Illuminated Hydroponic Beds (immediately left of main walk aisle X=-2.60!)
    ("d1_west_in_s",   -6.55, -3.95, -8.50, -3.20, "greens"),
    ("d1_west_in_m",   -6.55, -3.95, -2.20,  2.70, "red_greens"),
    ("d1_west_in_n",   -6.55, -3.95,  3.70,  8.50, "greens"),
    # Dome 1 — West Outer Tall Staked Tomato / Vine Trellis Beds (prominent on left of clean.png!)
    ("d1_tomato_s",    -9.85, -7.45, -7.80, -2.50, "tomato"),
    ("d1_tomato_m",    -9.85, -7.45, -1.60,  3.30, "tomato"),
    ("d1_tomato_n",    -9.65, -7.45,  4.20,  7.90, "tomato"),
    # Dome 1 — East Inner Illuminated Beds (cleanly west of front ceramic pier & clear of doors!)
    ("d1_east_in_s",   -1.50, -0.40, -7.70, -4.60, "red_greens"),
    ("d1_east_in_n",   -1.35,  0.35,  6.50,  9.50, "greens"),
    # Dome 2 — Front-East Panoramic Crop Beds (clearly visible through Dome 2 curved glass in clean.png!)
    ("d2_front_w",      3.60,  7.20, -2.10,  0.40, "red_greens"),
    ("d2_front_e",      7.80, 11.20, -1.20,  1.20, "greens"),
    # Dome 2 — Central-East Terraced Crop Island (walkway loops cleanly West/South/North around it!)
    ("d2_center_bed",   5.50,  8.50,  2.40,  4.80, "red_greens"),
    # Dome 2 — Rear-North Lush Crop & Tall Vine Beds
    ("d2_rear_w",       2.60,  6.20,  6.60,  9.80, "tomato"),
    ("d2_rear_e",       6.90, 10.60,  6.40,  9.40, "greens"),
]

SDF_VOXEL_M = 0.072
SHELL_TRI_TARGET = 16500


# ---------------------------------------------------------------------------
# Atomic PID-Checked GPU Lock (shared across Wave 4 workers!)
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
def gpu_lock(lock_path: Path = None, owner: str = "d2-nested-greenhouse", poll_s: float = 3.0):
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
# Geometry Helpers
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


def add_cylinder(bm: bmesh.types.BMesh, center, radius1, radius2, depth, segs=24, rot=None):
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius1, radius2=radius2, depth=depth,
    )
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_uv_sphere(bm: bmesh.types.BMesh, center, rx, ry=None, rz=None, segs=12, rings=7):
    ry = rx if ry is None else ry
    rz = rx if rz is None else rz
    res = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    M = Matrix.Translation(Vector(center)) @ Matrix.Diagonal((rx, ry, rz, 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_tube_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, radius: float, segs: int = 10):
    d = p1 - p0
    ln = d.length
    if ln < 1e-5:
        return
    q = d.normalized().to_track_quat("Z", "X").to_matrix().to_4x4()
    add_cylinder(bm, 0.5 * (p0 + p1), radius, radius, ln, segs=segs, rot=q)


def add_swept_pipe(bm: bmesh.types.BMesh, pts: list[Vector], radius: float, segs: int = 16, cap: bool = True):
    secs = []
    n = len(pts)
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        ref = Z_AXIS if abs(t.z) < 0.90 else Vector((1.0, 0.0, 0.0))
        u = t.cross(ref).normalized()
        v = u.cross(t).normalized()
        ring = [
            p + u * (radius * math.cos(math.tau * k / segs)) + v * (radius * math.sin(math.tau * k / segs))
            for k in range(segs)
        ]
        secs.append(ring)
    sj.sweep(bm, secs, loop=False, closed=True, cap=cap)


def make_extruded_poly(name: str, pts_xy, z0: float, z1: float):
    bm = bmesh.new()
    bot = [bm.verts.new((float(x), float(y), float(z0))) for x, y in pts_xy]
    top = [bm.verts.new((float(x), float(y), float(z1))) for x, y in pts_xy]
    n = len(pts_xy)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    return bmesh_to_obj(name, bm)


def make_swept_tube(name: str, sections, closed_loop: bool = False):
    bm = bmesh.new()
    sj.sweep(bm, sections, loop=closed_loop, closed=True, cap=not closed_loop)
    return bmesh_to_obj(name, bm)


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


def rounded_rect_xy(x0: float, x1: float, y0: float, y1: float, r: float = 0.28, segs_corner: int = 4):
    r = min(r, 0.45 * (x1 - x0), 0.45 * (y1 - y0))
    pts = []
    corners = [
        (x1 - r, y0 + r, -0.5 * math.pi, 0.0),
        (x1 - r, y1 - r, 0.0, 0.5 * math.pi),
        (x0 + r, y1 - r, 0.5 * math.pi, math.pi),
        (x0 + r, y0 + r, math.pi, 1.5 * math.pi),
    ]
    for cx, cy, a0, a1 in corners:
        for k in range(segs_corner + 1):
            a = a0 + (a1 - a0) * k / segs_corner
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def add_uv_quad(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, p2: Vector, p3: Vector):
    layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    f = bm.faces.new((bm.verts.new(p0), bm.verts.new(p1), bm.verts.new(p2), bm.verts.new(p3)))
    for lp, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        lp[layer].uv = uv
    return f


def ray_z(bvh: BVHTree, x: float, y: float, z0: float, dz: float, dist: float = 12.0):
    hit = bvh.ray_cast(Vector((x, y, z0)), Vector((0.0, 0.0, dz)), dist)[0]
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Shared Parametric Surface Evaluators (Twin Domes, Crest C-Loop, Pump Hood)
# ---------------------------------------------------------------------------
def dome1_vault_z(x: float, y: float) -> float:
    """Shared smooth C2 vaulted dome height for Primary `-X` Greenhouse Nave (Dome 1).

    West base sweeps down to X = -13.45; East edge anchors near X = +1.85;
    Front portal at Y = -9.60 arches cleanly to Z ~ 6.1 m; mid-front crown surges smoothly
    up to Z ~ 8.65 m feeding directly into the cantilevered C-loop crest (Z = 9.000 m);
    Rear apse curves down smoothly to Y = +12.80.
    """
    cx, rx = -5.80, 7.72   # [-13.52 .. +1.92]
    cy, ry = 0.60, 12.60   # [-12.00 .. +13.20]
    u = (x - cx) / rx
    v = (y - cy) / ry
    r2 = u * u + 0.56 * (v * v)
    if r2 >= 1.0:
        return 0.0
    base = 7.60 * math.sqrt(max(0.0, 1.0 - r2))
    # Broad smooth C2 aerodynamic crest surge rising seamlessly toward the C-loop root!
    surge = 1.25 * math.exp(-((x + 1.40) / 5.40) ** 2 - ((y + 2.20) / 6.80) ** 2)
    return base + surge * max(0.0, 1.0 - r2)


def dome2_vault_z(x: float, y: float) -> float:
    """Shared smooth C2 vaulted dome height for Nested Secondary `+X` Greenhouse Dome (Dome 2).

    Centered at (+5.55, +4.25), reaching X = +13.55 and Y = +13.54 EXACT, peaking at Z = 6.95 m!
    """
    cx, cy = 5.55, 4.25
    rx, ry = 7.98, 9.26
    u = (x - cx) / rx
    v = (y - cy) / ry
    r2 = u * u + v * v
    if r2 >= 1.0:
        return 0.0
    return 6.95 * math.sqrt(max(0.0, 1.0 - r2))


def pump_hood_z(x: float, y: float) -> float:
    """Sloping curved outer ceramic roof over the Front-Right Hydro-Pump Room & Twin External Tanks.

    Sweeps smoothly from X = +1.30 (Z ~ 4.35 m) down eastward to ground at X = +9.25 (Z = 0.0 m)!
    Strictly sky-unobstructed across X in [+3.5, +8.2], Y in [-8.7, -4.4] for coupled PV field #2!
    """
    # Centered around (+2.20, -6.55) with rx_pos = 7.05 (reaches +9.25), ry = 3.15 (Y in [-9.70, -3.40])
    dx = max(0.0, x - 2.00) / 7.25
    dy = (y - (-6.55)) / 3.35
    r2 = dx * dx + 0.38 * (dy * dy)
    if r2 >= 1.0:
        return 0.0
    return 4.35 * ((1.0 - r2) ** 0.72)


def sample_crest_cloop(n: int = 53):
    """Evaluate signature cantilevered sculptural C-loop arch rising from Dome 1 crown to Z = 9.000 m EXACT,
    curling dramatically over the elevated brushed-stainless duct bridge and diving into the central saddle!
    Returns list of (center: Vector, tang: Vector, rad_out: Vector, half_y: float, half_r: float).
    """
    # Control knots: (t, x, y, z, half_y, half_r)
    # Broad, sculptural, fluid aerodynamic sweep rising seamlessly out of Dome 1's crown (zero pinch!)
    # and curling dramatically over the brushed-stainless duct bridge at Z = 9.000 m EXACT!
    knots = np.array([
        [0.00, -4.80, -4.40, 7.15, 2.75, 0.44],  # Wide seamless shoulder blended right into Dome 1 crown
        [0.16, -2.55, -4.25, 7.98, 2.55, 0.42],  # Broad sweeping blue-PV-ready dorsal deck
        [0.34, -0.35, -4.05, 8.48, 2.25, 0.40],  # Soaring smoothly toward cantilevered crest
        [0.50, +1.55, -3.90, 8.62, 1.88, 0.38],  # Crown apex -> outer top = 8.62 + 0.38 = 9.000 m EXACT!
        [0.64, +3.10, -3.70, 8.18, 1.54, 0.36],  # Bold aerodynamic nose overhang above ducts!
        [0.78, +3.45, -3.45, 7.10, 1.38, 0.35],  # Curling smoothly down on the +X cheek
        [0.90, +2.55, -3.20, 5.88, 1.38, 0.36],  # Diving inward toward central saddle behind ducts
        [1.00, +1.55, -3.15, 4.42, 1.48, 0.38],  # Anchors solidly into central technical core roof!
    ], dtype=float)
    ts = np.linspace(0.0, 1.0, n)
    arr = np.column_stack([np.interp(ts, knots[:, 0], knots[:, c]) for c in range(1, 6)])
    for _ in range(8):
        arr[1:-1] = 0.25 * arr[:-2] + 0.50 * arr[1:-1] + 0.25 * arr[2:]
    # Enforce exact peak top = TARGET_Z_MAX (9.000 m) smoothly at the crest!
    top_vals = arr[:, 2] + arr[:, 4]
    peak_i = int(np.argmax(top_vals))
    dz_fix = TARGET_Z_MAX - float(top_vals[peak_i])
    bell = np.exp(-0.5 * ((np.arange(n) - peak_i) / 7.0) ** 2)
    arr[:, 2] += dz_fix * bell

    eye_center = Vector((1.05, -3.75, 6.65))
    stations = []
    for i in range(n):
        c = Vector((arr[i, 0], arr[i, 1], arr[i, 2]))
        p0 = Vector((arr[max(0, i - 1), 0], arr[max(0, i - 1), 1], arr[max(0, i - 1), 2]))
        p1 = Vector((arr[min(n - 1, i + 1), 0], arr[min(n - 1, i + 1), 1], arr[min(n - 1, i + 1), 2]))
        tang = (p1 - p0).normalized()
        # Outward radial in XZ arch plane pointing away from open eye center
        rad = Vector((-tang.z, 0.0, tang.x))
        if rad.length < 1e-6:
            rad = Z_AXIS.copy()
        else:
            rad.normalize()
        if rad.dot(c - eye_center) < 0:
            rad = -rad
        stations.append((c, tang, rad, float(arr[i, 3]), float(arr[i, 4])))
    return stations


def sample_front_arch(n: int = 57):
    """Iconic sweeping front `-Y` white ceramic arch portal framing Dome 1's glazed nave.

    Anchors at left ground (-13.38, -9.10, 0.0), rises smoothly across the open glass vault
    to Z = 6.28 m at (-4.80, -9.45), and sweeps into the S-curve ground pier (+1.18, -9.20, 0.0)
    separating Main Nave from the Glazed Hydro-Pump Technical Room!
    """
    knots = np.array([
        [0.00, -13.36, -8.90, -0.05, 0.85, 0.36],
        [0.12, -13.15, -9.25,  1.85, 0.82, 0.36],
        [0.24, -12.05, -9.45,  3.72, 0.82, 0.37],
        [0.38,  -9.75, -9.55,  5.25, 0.86, 0.38],
        [0.52,  -6.40, -9.55,  6.15, 0.94, 0.40],
        [0.66,  -3.20, -9.45,  5.98, 0.96, 0.40],
        [0.78,  -0.75, -9.35,  4.72, 0.92, 0.39],
        [0.88,   0.65, -9.25,  2.75, 0.86, 0.38],
        [0.95,   1.12, -9.20,  1.10, 0.82, 0.38],
        [1.00,   1.22, -9.18, -0.05, 0.82, 0.38],
    ], dtype=float)
    ts = np.linspace(0.0, 1.0, n)
    arr = np.column_stack([np.interp(ts, knots[:, 0], knots[:, c]) for c in range(1, 6)])
    for _ in range(7):
        arr[1:-1] = 0.25 * arr[:-2] + 0.50 * arr[1:-1] + 0.25 * arr[2:]
    arch_ctr = Vector((-5.80, -9.40, 1.20))
    stations = []
    for i in range(n):
        c = Vector((arr[i, 0], arr[i, 1], arr[i, 2]))
        p0 = Vector((arr[max(0, i - 1), 0], arr[max(0, i - 1), 1], arr[max(0, i - 1), 2]))
        p1 = Vector((arr[min(n - 1, i + 1), 0], arr[min(n - 1, i + 1), 1], arr[min(n - 1, i + 1), 2]))
        tang = (p1 - p0).normalized()
        rad = Vector((-tang.z, 0.0, tang.x))
        if rad.length < 1e-6:
            rad = Z_AXIS.copy()
        else:
            rad.normalize()
        if rad.dot(c - arch_ctr) < 0:
            rad = -rad
        stations.append((c, tang, rad, float(arr[i, 3]), float(arr[i, 4])))
    return stations


# ---------------------------------------------------------------------------
# Materials (Calibrated 2K Poly Haven CC0 Scans + Exolune Native Shader Roles)
# ---------------------------------------------------------------------------
def make_hydro_console_image(name: str = "Hydro_Console_UI", w: int = 512, h: int = 512):
    """Crisp cyan-blue climate & hydroponics telemetry screen for Cycles proof renders.
    (GLB exports with export_image_format='NONE'; native DX12 renders role=20 procedurally!)
    """
    existing = bpy.data.images.get(name)
    if existing is not None:
        return existing
    img = bpy.data.images.new(name, width=w, height=h, alpha=True)
    arr = np.zeros((h, w, 4), dtype=np.float32)
    arr[:, :, 0] = 0.02
    arr[:, :, 1] = 0.14
    arr[:, :, 2] = 0.24
    arr[:, :, 3] = 1.0
    # Crisp glowing cyan border
    arr[:10, :, :3] = (0.14, 0.80, 0.96)
    arr[-10:, :, :3] = (0.14, 0.80, 0.96)
    arr[:, :10, :3] = (0.14, 0.80, 0.96)
    arr[:, -10:, :3] = (0.14, 0.80, 0.96)
    # Header bar
    arr[420:480, 24:w - 24, :3] = (0.08, 0.48, 0.72)
    arr[442:458, 42:280, :3] = (0.65, 0.96, 1.00)
    # Nutrient & humidity bar graphs (cyan + chlorophyll emerald)
    for k, frac in enumerate([0.78, 0.92, 0.66, 0.84, 0.72]):
        x0 = 42 + k * 88
        x1 = x0 + 52
        y1 = int(70 + frac * 280)
        arr[65:365, x0:x1, :3] = (0.04, 0.20, 0.30)
        col = (0.20, 0.92, 0.65) if k in (1, 3) else (0.16, 0.82, 0.98)
        arr[65:y1, x0:x1, :3] = col
    img.pixels.foreach_set(arr.ravel())
    img.pack()
    return img


def build_greenhouse_materials(scans: Path):
    mats = hst.build_materials(scans)
    # 1. Sculptural warm ivory plaster ceramic (SOLE user: Tripo_Carved_Shell for 5-LOD PV isolation!)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.950, 0.928, 0.888), rough=0.38, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.034, tex_mix=0.09,
    )
    # 2. Deep Exolune signature matte teal arch throats, C-loop eye & tank alcove wall (`teal`, role=1)
    mats["teal"] = hst.make_pbr_material(
        "arch_shell_teal", "teal", tint=(0.022, 0.148, 0.158), rough=0.44, metal=0.06,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.14, tex_mix=0.22,
    )
    # 3. Dark architectural teal-bronze steel for greenhouse vault ribs, mullions & operable vent frames
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.048, 0.118, 0.120), rough=0.28, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.38,
    )
    # 4. Brushed aerospace stainless steel for elevated climate ducts, tanks & bioreactors (`satin_metal`, role=19)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.76, 0.80, 0.82), rough=0.22, metal=0.94,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.32,
    )
    # 5. Warm brushed architectural brass/copper-gold for exterior tank pipe manifold & valve fittings
    mats["brass"] = hst.make_pbr_material(
        "arch_brass", "bronze", tint=(0.86, 0.65, 0.26), rough=0.24, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.30,
    )
    # 6. Seamless pale warm-grey paved greenhouse floor tiles (`stone`, role=7)
    mats["paving"] = hst.make_pbr_material(
        "greenhouse_paving", "stone", tint=(0.83, 0.80, 0.75), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.22, tex_mix=0.42,
    )
    # 7. Sculpted cream architectural stone for raised illuminated hydroponic bed troughs (`stone`, role=7)
    mats["planter_stone"] = hst.make_pbr_material(
        "hydro_planter_stone", "stone", tint=(0.91, 0.88, 0.82), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.14, tex_mix=0.24,
    )
    # 8. Rich dark 2K botanical growing substrate (`soil`, role=9)
    mats["soil"] = hst.make_pbr_material(
        "hydro_soil", "soil", tint=(0.24, 0.18, 0.12), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.60, tex_mix=0.84,
    )
    # 9. Lush hydroponic foliage — vibrant rich chlorophyll greens (`leaf`, role=8)
    mats["crop_green_light"] = hst.make_pbr_material(
        "crop_green_light", "leaf", tint=(0.13, 0.38, 0.05), rough=0.58, metal=0.0,
    )
    # 10. Deep emerald tomato vine & romaine foliage (`leaf`, role=8)
    mats["crop_green_deep"] = hst.make_pbr_material(
        "crop_green_deep", "leaf", tint=(0.055, 0.22, 0.038), rough=0.62, metal=0.0,
    )
    # 11. Rich burgundy / crimson hydroponic red-leaf lettuce & chard (`leaf`, role=8)
    mats["crop_red_leaf"] = hst.make_pbr_material(
        "crop_red_leaf", "leaf", tint=(0.30, 0.042, 0.058), rough=0.56, metal=0.0,
    )
    # 12. Ripe glossy crimson-scarlet greenhouse vine tomatoes (`flower`, role=10)
    mats["tomato_fruit"] = hst.make_pbr_material(
        "tomato_fruit", "flower", tint=(0.78, 0.085, 0.022), rough=0.22, metal=0.0,
    )
    # 13. Warm natural timber trellis stakes & potting accents (`timber`, role=2)
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.76, 0.56, 0.34), rough=0.48, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.26, tex_mix=0.64,
    )
    # 14. Warm amber glowing LED contours (archways, C-loop ring, plinth base, under-bed & rib lights)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.78, 0.36), rough=0.18, metal=0.0,
        emission=(1.0, 0.62, 0.18), emission_strength=13.5,
    )
    # 15. Glowing cyan-blue hydro-pump climate control console & bioreactor displays (`control_screen`, role=20)
    scr = hst.make_pbr_material(
        "hydro_control_screen", "control_screen", tint=(0.06, 0.42, 0.62), rough=0.14, metal=0.05,
        emission=(0.14, 0.78, 0.96), emission_strength=5.8,
    )
    nt = scr.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = make_hydro_console_image()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    mats["screen"] = scr
    # 16. Manufactured brushed service access plates (`service_panel`, role=21)
    mats["service"] = hst.make_pbr_material(
        "hydro_service_panel", "service_panel", tint=(0.48, 0.52, 0.54), rough=0.38, metal=0.65,
    )
    # 17. Crystal clear greenhouse architectural glazing (`arch_glass`, role=28)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.86, 0.95, 0.96), rough=0.025, metal=0.0,
        alpha=0.14, ior=1.52,
    )
    # 18. Coupled curved monocrystalline blue photovoltaic laminate (`solar`, role=3)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.014, 0.068, 0.185), rough=0.18, metal=0.38,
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
# Stage 1: Monolithic OpenVDB Sculpted White Plaster Shell (`Tripo_Carved_Shell`)
# ---------------------------------------------------------------------------
def build_surface_patch_solid(name: str, x_vals, y_vals, z_top_fn, thick: float, mask_fn=None):
    """Build a watertight solid doubly-curved shell patch over (x, y) grid where mask_fn(x, y) is True."""
    bm = bmesh.new()
    nx, ny = len(x_vals), len(y_vals)
    # Build vertices only on active grid cells
    active = np.zeros((nx - 1, ny - 1), dtype=bool)
    for ix in range(nx - 1):
        for iy in range(ny - 1):
            xm = 0.5 * (x_vals[ix] + x_vals[ix + 1])
            ym = 0.5 * (y_vals[iy] + y_vals[iy + 1])
            if (mask_fn is None or mask_fn(xm, ym)) and z_top_fn(xm, ym) > 0.12:
                active[ix, iy] = True
    v_top = {}
    v_bot = {}

    def get_pair(ix, iy):
        key = (ix, iy)
        if key not in v_top:
            x, y = float(x_vals[ix]), float(y_vals[iy])
            zt = float(z_top_fn(x, y))
            zb = max(-0.08, zt - thick)
            v_top[key] = bm.verts.new((x, y, zt))
            v_bot[key] = bm.verts.new((x, y, zb))
        return v_top[key], v_bot[key]

    for ix in range(nx - 1):
        for iy in range(ny - 1):
            if not active[ix, iy]:
                continue
            t00, b00 = get_pair(ix, iy)
            t10, b10 = get_pair(ix + 1, iy)
            t11, b11 = get_pair(ix + 1, iy + 1)
            t01, b01 = get_pair(ix, iy + 1)
            bm.faces.new((t00, t10, t11, t01))
            bm.faces.new((b00, b01, b11, b10))
            # Close boundary skirts on any side adjacent to inactive cell
            if ix == 0 or not active[ix - 1, iy]:
                bm.faces.new((b00, t00, t01, b01))
            if ix == nx - 2 or not active[ix + 1, iy]:
                bm.faces.new((b10, b11, t11, t10))
            if iy == 0 or not active[ix, iy - 1]:
                bm.faces.new((b00, b10, t10, t00))
            if iy == ny - 2 or not active[ix, iy + 1]:
                bm.faces.new((b01, t01, t11, b11))

    return bmesh_to_obj(name, bm)


def build_elliptical_dome_shell_solid(name: str, cx: float, cy: float, rx: float, ry: float,
                                      z_fn, thick: float, nr: int = 20, nt: int = 56):
    """Build a watertight closed vaulted dome solid (outer dome surface + inner offset + flat Z=-0.06 base)."""
    bm = bmesh.new()
    top_ctr = bm.verts.new((cx, cy, z_fn(cx, cy)))
    bot_ctr = bm.verts.new((cx, cy, max(0.0, z_fn(cx, cy) - thick)))
    t_rings, b_rings = [], []
    for ir in range(1, nr + 1):
        u = ir / nr
        tr, br = [], []
        for it in range(nt):
            a = math.tau * it / nt
            ca, sa = math.cos(a), math.sin(a)
            xo = cx + u * rx * ca
            yo = cy + u * ry * sa
            zo = -0.08 if ir == nr else z_fn(xo, yo)
            # Inner offset pulls radially inward near base and downward near crown
            xi = cx + max(0.0, u * rx - thick * u) * ca
            yi = cy + max(0.0, u * ry - thick * u) * sa
            zi = -0.08 if ir == nr else max(0.0, z_fn(xo, yo) - thick * math.sqrt(max(0.15, 1.0 - 0.72 * u * u)))
            tr.append(bm.verts.new((xo, yo, zo)))
            br.append(bm.verts.new((xi, yi, zi)))
        t_rings.append(tr)
        b_rings.append(br)
    for it in range(nt):
        jn = (it + 1) % nt
        bm.faces.new((top_ctr, t_rings[0][it], t_rings[0][jn]))
        bm.faces.new((bot_ctr, b_rings[0][jn], b_rings[0][it]))
    for r0, r1 in zip(t_rings, t_rings[1:]):
        sj.connect(bm, r0, r1, loop=True)
    for r0, r1 in zip(b_rings, b_rings[1:]):
        sj.connect(bm, r1, r0, loop=True)
    sj.connect(bm, b_rings[-1], t_rings[-1], loop=True)
    return bmesh_to_obj(name, bm)


def build_greenhouse_ceramic_shell(mats):
    """Fuse Dome 1 sculptural shell, iconic upper C-loop crest, front sweeping portal arch,
    Hydro-Pump sub-arch, Dome 2 nested shell, and ground plinth rims via Blender 5.2 OpenVDB SDF.
    """
    solids = []
    cutters = []

    # 1. Primary Dome 1 Outer Vault Solid (`cx=-5.85, cy=+0.60, rx=7.65, ry=12.60`)
    solids.append(build_elliptical_dome_shell_solid(
        "Solid_Dome1", cx=-5.85, cy=0.60, rx=7.65, ry=12.60,
        z_fn=dome1_vault_z, thick=0.64, nr=22, nt=64,
    ))

    # 2. Grand Sweeping Front Portal Arch Ribbon (proud sculpted framing arch on `-Y`!)
    front_st = sample_front_arch(57)
    front_secs = []
    for c, _t, rad, hy, hr in front_st:
        ring = []
        for j in range(12):
            ang = math.tau * j / 12.0
            ca, sa = math.cos(ang), math.sin(ang)
            sy = hy * (abs(ca) ** 0.78) * (1.0 if ca >= 0 else -1.0)
            sr = hr * (abs(sa) ** 0.80) * (1.0 if sa >= 0 else -1.0)
            ring.append(c + Vector((0.0, sy, 0.0)) + rad * sr)
        front_secs.append(ring)
    solids.append(make_swept_tube("Solid_Dome1_FrontArch", front_secs, closed_loop=False))

    # 3. Signature Cantilevered Upper Sculptural C-Loop Crest (peaking at Z = 9.000 m EXACT!)
    loop_st = sample_crest_cloop(53)
    loop_secs = []
    for c, _t, rad, hy, hr in loop_st:
        ring = []
        for j in range(14):
            ang = math.tau * j / 14.0
            ca, sa = math.cos(ang), math.sin(ang)
            sy = hy * (abs(ca) ** 0.74) * (1.0 if ca >= 0 else -1.0)
            sr = hr * (abs(sa) ** 0.78) * (1.0 if sa >= 0 else -1.0)
            ring.append(c + Vector((0.0, sy, 0.0)) + rad * sr)
        loop_secs.append(ring)
    solids.append(make_swept_tube("Solid_CrestCLoop", loop_secs, closed_loop=False))

    # 4. Sweeping Front-Right Hydro-Pump Technical Room & External Tank Bay Sub-Arch Hood
    #    Solid outer hull carved cleanly inside for the Pump Room & External Tank Alcove!
    xs_ph = np.linspace(0.60, 9.40, 32)
    ys_ph = np.linspace(-9.45, -3.55, 22)
    bm_ph = bmesh.new()
    # Extrude curved hood volume down to Z = -0.08 so front sub-arch piers anchor cleanly at ground!
    ph_top = {}
    ph_bot = {}
    for ix, xv in enumerate(xs_ph):
        for iy, yv in enumerate(ys_ph):
            zt = pump_hood_z(float(xv), float(yv))
            ph_top[(ix, iy)] = bm_ph.verts.new((float(xv), float(yv), max(-0.08, zt)))
            ph_bot[(ix, iy)] = bm_ph.verts.new((float(xv), float(yv), -0.08))
    nx_p, ny_p = len(xs_ph), len(ys_ph)
    for ix in range(nx_p - 1):
        for iy in range(ny_p - 1):
            if max(ph_top[(ix, iy)].co.z, ph_top[(ix + 1, iy)].co.z,
                   ph_top[(ix + 1, iy + 1)].co.z, ph_top[(ix, iy + 1)].co.z) <= 0.05:
                continue
            bm_ph.faces.new((ph_top[(ix, iy)], ph_top[(ix + 1, iy)], ph_top[(ix + 1, iy + 1)], ph_top[(ix, iy + 1)]))
            bm_ph.faces.new((ph_bot[(ix, iy)], ph_bot[(ix, iy + 1)], ph_bot[(ix + 1, iy + 1)], ph_bot[(ix + 1, iy)]))
    for ix in range(nx_p - 1):
        bm_ph.faces.new((ph_bot[(ix, 0)], ph_bot[(ix + 1, 0)], ph_top[(ix + 1, 0)], ph_top[(ix, 0)]))
        bm_ph.faces.new((ph_bot[(ix, ny_p - 1)], ph_top[(ix, ny_p - 1)], ph_top[(ix + 1, ny_p - 1)], ph_bot[(ix + 1, ny_p - 1)]))
    for iy in range(ny_p - 1):
        bm_ph.faces.new((ph_bot[(0, iy)], ph_top[(0, iy)], ph_top[(0, iy + 1)], ph_bot[(0, iy + 1)]))
        bm_ph.faces.new((ph_bot[(nx_p - 1, iy)], ph_bot[(nx_p - 1, iy + 1)], ph_top[(nx_p - 1, iy + 1)], ph_top[(nx_p - 1, iy)]))
    solids.append(bmesh_to_obj("Solid_PumpSubArch", bm_ph))

    # 5. Nested Secondary Dome 2 Outer Vault Solid (`cx=+5.55, cy=+4.25, rx=7.98, ry=9.26`, X_max=13.53, Y_max=13.51)
    solids.append(build_elliptical_dome_shell_solid(
        "Solid_Dome2", cx=5.55, cy=4.25, rx=7.98, ry=9.26,
        z_fn=dome2_vault_z, thick=0.58, nr=20, nt=60,
    ))

    # 6. Sweeping Sculptural Valley Bridge Spine connecting Dome 1 rear-east shoulder cleanly into Dome 2
    bridge_spine_xy = [(-0.80, -3.40), (3.40, -3.40), (3.40, 8.80), (-0.80, 8.80)]
    solids.append(make_extruded_poly("Solid_ValleySaddle", bridge_spine_xy, 4.35, 5.45))

    # 7. Ground-level White Ceramic Base Perimeter Plinth Bands (keeping front `-Y` entry wide open!)
    #    Also adds a subtle low architectural front-left & front-right curved cheek anchor.
    def make_arc_plinth(name, cx, cy, rx, ry, a0_deg, a1_deg, width=0.56, z_hi=0.38, n_seg=36):
        bm = bmesh.new()
        secs = []
        for k in range(n_seg + 1):
            a = math.radians(a0_deg + (a1_deg - a0_deg) * k / n_seg)
            ca, sa = math.cos(a), math.sin(a)
            p_out = Vector((cx + rx * ca, cy + ry * sa, 0.0))
            p_in = Vector((cx + (rx - width) * ca, cy + (ry - width) * sa, 0.0))
            secs.append([
                p_in + Z_AXIS * (-0.06),
                p_out + Z_AXIS * (-0.06),
                p_out + Z_AXIS * z_hi,
                p_in + Z_AXIS * z_hi,
            ])
        sj.sweep(bm, secs, loop=False, closed=True, cap=True)
        return bmesh_to_obj(name, bm)

    solids.append(make_arc_plinth("Solid_Plinth_D1", -5.85, 0.60, 7.68, 12.62, 62.0, 224.0, width=0.58, z_hi=0.40))
    solids.append(make_arc_plinth("Solid_Plinth_D2",  5.55, 4.25, 7.98,  9.26, -78.0, 126.0, width=0.58, z_hi=0.42))

    # --- PRECISION SUBTRACTIVE CUTTERS ---
    # A. Carve Dome 1 Full Walkable Interior Volume (strictly clear floor-to-vault!)
    d1_inner = [
        (-5.85 + 6.92 * math.cos(math.tau * k / 48), 0.60 + 11.75 * math.sin(math.tau * k / 48))
        for k in range(48)
    ]
    cutters.append(make_extruded_poly("Cut_Dome1_Interior", d1_inner, FLOOR_Z - 0.10, 5.20))

    # B. Carve HUGE Open Front Portal of Dome 1 (`Y < -8.85`, cleanly inside FrontArch ribbon!)
    #    Spans all the way to X = -12.70 so zero left-side ceramic fang hangs into the front glazing!
    cut_front_secs = []
    for k in range(29):
        u = -1.0 + 2.0 * k / 28.0
        x = -5.85 + 6.95 * u
        z_hi = max(0.35, dome1_vault_z(x, -9.15) - 0.38)
        cut_front_secs.append([
            Vector((x, -14.20, -0.20)),
            Vector((x,  -7.55, -0.20)),
            Vector((x,  -7.55, z_hi)),
            Vector((x, -14.20, z_hi)),
        ])
    cutters.append(make_swept_tube("Cut_Dome1_FrontOpen", cut_front_secs, closed_loop=False))

    # C. Carve Sweeping Panoramic West & Rear Glazed Vault Aperture of Dome 1!
    #    Starts cleanly at Y = -9.60 (overlapping Cut_Dome1_FrontOpen) so zero ceramic fang hangs at far left!
    cut_d1_west_xy = [
        (-14.20, -9.60), (-6.75, -9.60), (-6.35, -4.50), (-6.65, 0.50),
        (-6.20,  5.50), (-5.20,  8.60), (-1.40,  9.20), ( 0.45, 9.60),
        ( 0.45, 13.80), (-14.20, 13.80),
    ]
    cutters.append(make_extruded_poly("Cut_Dome1_WestRearGlass", cut_d1_west_xy, 0.44, 7.60))

    # D. Carve Sweeping Panoramic Front-East, East & North Glazed Vault Aperture of Dome 2!
    #    Preserves Dome 2's smooth upper PV crown (`X in [+2.8, +9.8], Y in [+0.4, +8.8]`) and
    #    perimeter base plinth (`Z <= 0.42 m`) while opening huge sunlit glass vaults on all flanks!
    def make_radial_dome_glass_cutter(cname, cx, cy, rx, ry, a0_deg, a1_deg, r_in_frac, z_lo, z_hi, n_arc=32):
        bm = bmesh.new()
        secs = []
        for k in range(n_arc + 1):
            a = math.radians(a0_deg + (a1_deg - a0_deg) * k / n_arc)
            ca, sa = math.cos(a), math.sin(a)
            p_in = Vector((cx + rx * r_in_frac * ca, cy + ry * r_in_frac * sa, 0.0))
            p_out = Vector((cx + rx * 1.28 * ca, cy + ry * 1.28 * sa, 0.0))
            secs.append([
                p_in + Z_AXIS * z_lo,
                p_out + Z_AXIS * z_lo,
                p_out + Z_AXIS * z_hi,
                p_in + Z_AXIS * z_hi,
            ])
        sj.sweep(bm, secs, loop=False, closed=True, cap=True)
        return bmesh_to_obj(cname, bm)

    # Dome 2 sweeping glass flank: front-east (-72 deg) around east (0 deg) to north (+104 deg),
    # cutting cleanly from base plinth Z=0.45 up to Z=5.15 m (leaving upper PV crown Z=5.2..6.95 solid!)
    cutters.append(make_radial_dome_glass_cutter(
        "Cut_Dome2_PanGlass", 5.55, 4.25, 7.98, 9.26, -74.0, 108.0, 0.44, 0.44, 5.18, n_arc=38,
    ))

    # E. Carve Dome 2 Full Walkable Interior Cavity
    d2_inner = [
        (5.55 + 7.28 * math.cos(math.tau * k / 44), 4.25 + 8.55 * math.sin(math.tau * k / 44))
        for k in range(44)
    ]
    cutters.append(make_extruded_poly("Cut_Dome2_Interior", d2_inner, FLOOR_Z - 0.10, 4.95))

    # F. Carve Wide Sculpted Internal Connecting Arch Passage between Dome 1 & Dome 2 (`Y in [-3.8, +6.4]`)
    #    Connects Dome 1 main aisle, Hydro-Pump rear service exit (`Y=-4.15`), AND Dome 2 seamlessly!
    cutters.append(make_extruded_poly(
        "Cut_ConnectingArch",
        [(-2.40, -3.95), (4.60, -3.95), (4.60, 6.20), (-2.40, 6.20)],
        FLOOR_Z - 0.10, 4.05,
    ))

    # G. Carve Glazed Hydro-Pump Technical Room Interior (`X in [1.60, 5.25], Y in [-9.60, -3.90], Z in [0.05, 3.22]`)
    #    Rounded-top arched portal cutter on the front `-Y` face so it matches clean.png's curved archway!
    pump_secs = []
    for k in range(19):
        u = -1.0 + 2.0 * k / 18.0
        x = 3.425 + 1.84 * u
        # Arched top curve matching clean.png's sleek arched glazed pump room entrance!
        z_arch = 2.65 + 0.56 * math.sqrt(max(0.0, 1.0 - 0.88 * u * u))
        pump_secs.append([
            Vector((x, -10.50, FLOOR_Z - 0.12)),
            Vector((x,  -3.85, FLOOR_Z - 0.12)),
            Vector((x,  -3.85, z_arch)),
            Vector((x, -10.50, z_arch)),
        ])
    cutters.append(make_swept_tube("Cut_PumpRoom", pump_secs, closed_loop=False))

    # H. Carve Front-Right External Twin Stainless Tank Recessed Alcove (`X in [5.48, 8.55], Y in [-10.50, -6.70]`)
    tank_secs = []
    for k in range(15):
        u = -1.0 + 2.0 * k / 14.0
        x = 7.00 + 1.56 * u
        # Follows sloping underside of PumpSubArch cleanly down toward the east ground leg!
        z_alc = max(0.95, pump_hood_z(x, -7.80) - 0.42)
        tank_secs.append([
            Vector((x, -10.50, FLOOR_Z - 0.12)),
            Vector((x,  -6.65, FLOOR_Z - 0.12)),
            Vector((x,  -6.65, z_alc)),
            Vector((x, -10.50, z_alc)),
        ])
    cutters.append(make_swept_tube("Cut_ExternalTankAlcove", tank_secs, closed_loop=False))

    # I. Carve Open Sculptural Hollow Eye inside Upper C-Loop Crest + Ventilation Duct Clearance Air Pocket!
    #    Guarantees the elevated stainless steel duct bridge sits in dramatic open daylight beneath the C-loop!
    eye_secs = []
    for k in range(24):
        a = math.tau * k / 24.0
        ex = 1.05 + 1.55 * math.cos(a)
        ez = 6.72 + 1.18 * math.sin(a)
        eye_secs.append([Vector((ex, -7.50, ez)), Vector((ex, 0.20, ez))])
    # Extrude oval eye cylinder along Y from Y=-7.5 to Y=+0.2
    bm_eye = bmesh.new()
    v_f = [bm_eye.verts.new(s[0]) for s in eye_secs]
    v_b = [bm_eye.verts.new(s[1]) for s in eye_secs]
    sj.connect(bm_eye, v_f, v_b, loop=True)
    bm_eye.faces.new(list(reversed(v_f)))
    bm_eye.faces.new(v_b)
    cutters.append(bmesh_to_obj("Cut_CrestEye", bm_eye))

    # J. Trim bottom dead-flat at Z = 0.000 EXACT (zero buried skirt!)
    cutters.append(hst.make_box_cutter("Cut_GroundDatum", (-15.0, -15.0, -3.0), (15.0, 15.0, 0.000)))

    # --- Blender 5.2 OpenVDB Geometry Nodes SDF Graph ---
    host_mesh = bpy.data.meshes.new("_Host")
    host = bpy.data.objects.new("_Host", host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new("SDFShell", "NODES")
    ng = bpy.data.node_groups.new("NestedGreenhouseSDF", "GeometryNodeTree")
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

    def sdf_mean_curv(g, iters):
        n = ng.nodes.new("GeometryNodeSDFGridMeanCurvature")
        n.inputs["Iterations"].default_value = iters
        ng.links.new(g, n.inputs["Grid"])
        return n.outputs["Grid"]

    def sdf_fillet(g, iters):
        n = ng.nodes.new("GeometryNodeSDFGridFillet")
        n.inputs["Iterations"].default_value = iters
        ng.links.new(g, n.inputs["Grid"])
        return n.outputs["Grid"]

    print("Running OpenVDB sculptural twin-dome ceramic shell SDF...", flush=True)
    fused = sdf_bool("UNION", obj_to_sdf(solids[0]), [obj_to_sdf(s) for s in solids[1:]])
    fused = sdf_fillet(fused, 3)
    fused = sdf_mean_curv(fused, 2)
    carved = sdf_bool("DIFFERENCE", fused, [obj_to_sdf(c) for c in cutters])
    carved = sdf_fillet(carved, 2)
    carved = sdf_mean_curv(carved, 1)

    g2m = ng.nodes.new("GeometryNodeGridToMesh")
    g2m.inputs["Threshold"].default_value = 0.0
    g2m.inputs["Adaptivity"].default_value = 0.032
    ng.links.new(carved, g2m.inputs["Grid"])
    out_node = ng.nodes.new("NodeGroupOutput")
    ng.links.new(g2m.outputs["Mesh"], out_node.inputs["Geometry"])

    deps = bpy.context.evaluated_depsgraph_get()
    final_mesh = bpy.data.meshes.new_from_object(host.evaluated_get(deps))
    final_mesh.name = "Tripo_Carved_Shell_Mesh"
    shell_obj = bpy.data.objects.new("Tripo_Carved_Shell", final_mesh)
    bpy.context.collection.objects.link(shell_obj)

    for o in [host, *solids, *cutters]:
        bpy.data.objects.remove(o, do_unlink=True)

    # Keep only the single largest monolithic connected ceramic shell component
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

    # Decimate smoothly to SHELL_TRI_TARGET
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

    # Pin exact ground datum lo[2] = 0.000 and smoothly calibrate Z crest to 9.000 m!
    p = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    p[:, 2] = np.maximum(p[:, 2], 0.0)
    lo0, hi0 = p.min(0), p.max(0)
    if hi0[2] > 8.0 and abs(hi0[2] - TARGET_Z_MAX) > 0.005:
        dz_top = TARGET_Z_MAX - float(hi0[2])
        w = np.clip((p[:, 2] - 7.80) / max(0.3, float(hi0[2]) - 7.80), 0.0, 1.0)
        p[:, 2] += dz_top * w
    # Gently calibrate X span to [-13.55, +13.55] if slightly off from voxel rounding
    if hi0[0] - lo0[0] > 20.0:
        sc_x = (TARGET_X_MAX - TARGET_X_MIN) / float(hi0[0] - lo0[0])
        if 0.96 <= sc_x <= 1.04:
            p[:, 0] = TARGET_X_MIN + (p[:, 0] - lo0[0]) * sc_x
    shell_obj.data.vertices.foreach_set("co", p.ravel())
    shell_obj.data.update()

    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats["shell"])
    hst.box_project_uv(shell_obj, scale=0.28)
    for poly in shell_obj.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_shell_skin(shell_obj.data)
    shell_obj.data.calc_loop_triangles()
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    print(
        f"Class-A Nested Greenhouse Shell: {len(shell_obj.data.loop_triangles):,} tris, "
        f"bounds={np.round(p.min(0), 4).tolist()}..{np.round(p.max(0), 4).tolist()}",
        flush=True,
    )
    return shell_obj, finish


# ---------------------------------------------------------------------------
# Stage 2: Coupled Photovoltaic Laminates (`roof_laminate.py`, 3 curved solar crowns!)
# ---------------------------------------------------------------------------
def build_greenhouse_pv_laminate(shell_obj, mats):
    """Fit 3 coupled doubly curved blue monocrystalline PV fields via immutable `roof_laminate.py`:
      1. `pv_dome1_crown`: primary Dome 1 sweeping upper solar roof + crest spine (Z ~ 5.8..8.9 m)
      2. `pv_pump_hood`:   front-right Hydro-Pump / external tank hood solar strip (Z ~ 1.8..4.3 m)
      3. `pv_dome2_crown`: nested secondary Dome 2 upper solar crown (Z ~ 5.2..7.0 m)
    All 3 fields are 100% sky-unobstructed from above (`+Z`) and verified across all 5 LODs!
    """
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_dome_cloud(x_rng, y_rng, z_band, mask_fn, step=0.075):
        xs = np.arange(x_rng[0], x_rng[1] + step * 0.5, step)
        ys = np.arange(y_rng[0], y_rng[1] + step * 0.5, step)
        gx, gy = np.meshgrid(xs, ys)
        pts = []
        for ex, ey in zip(gx.ravel(), gy.ravel()):
            if not mask_fn(ex, ey):
                continue
            hp, hn, _, _ = tree.ray_cast((float(ex), float(ey), z_band[1] + 10.0), (0.0, 0.0, -1.0))
            if hp is not None and z_band[0] < hp.z < z_band[1] and hn.z > 0.62:
                pts.append([hp.x, hp.y, hp.z])
        return np.asarray(pts, dtype=np.float64)

    # 1. Primary Dome 1 sweeping blue PV crown (broad C2 upper spine, clearly visible from front-left & above!)
    pts_d1 = sample_dome_cloud(
        (-6.35, -0.35), (-2.10, +8.30), (5.80, 8.95),
        lambda x, y: (-6.15 <= x <= -0.45) and (-1.85 <= y <= 8.00) and dome1_vault_z(x, y) > 5.95,
        step=0.075,
    )
    # 1b. Iconic Sweeping Crest Blue PV Field crowning the dramatic C-loop dorsal deck!
    #     Stays cleanly on the gently-curved dorsal crown (`hn.z > 0.74`, inset=0.34, 64 perimeter segs)
    #     so LOD0..LOD4 flashing skirts remain deeply buried inside the shell (`sampled_skirt_z_mm < 0`)!
    pts_crest = sample_dome_cloud(
        (-5.50, +2.25), (-5.80, -2.30), (6.50, 9.10),
        lambda x, y: (-5.30 <= x <= 2.10) and (-5.50 <= y <= -2.50),
        step=0.075,
    )
    # Filter crest sample strictly to gentle crown slope (`hn.z > 0.74`) so LOD4 chords never bridge steep edges!
    pts_crest_gentle = []
    for px, py, pz in pts_crest:
        hp, hn, _, _ = tree.ray_cast((float(px), float(py), 15.0), (0.0, 0.0, -1.0))
        if hp is not None and hn.z > 0.74:
            pts_crest_gentle.append([hp.x, hp.y, hp.z])
    pts_crest = np.asarray(pts_crest_gentle, dtype=np.float64)
    # 2. Front-right Hydro-Pump / tank hood curved solar strip (strictly south of C-loop overhang!)
    pts_ph = sample_dome_cloud(
        (3.55, 8.10), (-8.85, -5.45), (1.75, 4.35),
        lambda x, y: (3.70 <= x <= 7.80) and (-8.60 <= y <= -5.60) and pump_hood_z(x, y) > 1.95,
        step=0.075,
    )
    # 3. Nested Secondary Dome 2 curved blue PV crown (cleanly above the glass flank cut Z=5.18 m!)
    pts_d2 = sample_dome_cloud(
        (2.40, 10.35), (-0.60, 9.50), (5.25, 7.15),
        lambda x, y: math.hypot((x - 5.55) / 4.45, (y - 4.25) / 5.10) <= 0.94 and x >= 2.60,
        step=0.075,
    )

    field_defs = [
        ("pv_dome1_crown", pts_d1,    (5.55, 9.05), 0.26, 56,  9),
        ("pv_crest_arch",  pts_crest, (6.35, 9.15), 0.34, 64,  7),
        ("pv_pump_hood",   pts_ph,    (1.50, 4.55), 0.24, 38,  6),
        ("pv_dome2_crown", pts_d2,    (5.05, 7.20), 0.26, 54,  8),
    ]
    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for key, pts, band, inset, n_seg, rings in field_defs:
        print(f"  Fitting PV field [{key}]: {len(pts)} sampled crown pts", flush=True)
        field = roof_laminate.fit(pts, tree, band, inset, n_seg, rings)
        field["name"] = key
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print("  ROOF", key, report, flush=True)
        specs.append(field)
        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.166)
        for bm, tris in zip(parts, (glass, rim)):
            layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
            verts = {k: bm.verts.new(panel[k]) for k in np.unique(tris)}
            for tri in tris:
                face = bm.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    # CRITICAL: solar_pv_arrays MUST immediately precede solar_pv_frames for CITYLIB1 audit!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects roof")

    spec = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: Matte Teal Arch Linings, Tank Alcove Wall & Warm Amber LED Contours
# ---------------------------------------------------------------------------
def build_teal_linings_and_leds(mats):
    """Build deep Exolune teal soffit linings along front arch, upper C-loop eye, tank alcove backdrop,
    and warm amber glowing LED contours tracing outer archways, C-loop halo & base plinth rims!
    """
    bm_teal = bmesh.new()
    bm_led = bmesh.new()

    def sweep_led_ribbon(bm_l, pts_l, half_r=0.024, closed_loop=False):
        if len(pts_l) < 2:
            return
        secs = []
        n = len(pts_l)
        for i, p in enumerate(pts_l):
            p0 = pts_l[(i - 1) % n] if closed_loop else pts_l[max(0, i - 1)]
            p1 = pts_l[(i + 1) % n] if closed_loop else pts_l[min(n - 1, i + 1)]
            t = (p1 - p0).normalized()
            ref = Z_AXIS if abs(t.z) < 0.90 else Vector((1.0, 0.0, 0.0))
            u = t.cross(ref).normalized()
            v = u.cross(t).normalized()
            secs.append([
                p - u * half_r - v * half_r,
                p + u * half_r - v * half_r,
                p + u * half_r + v * half_r,
                p - u * half_r + v * half_r,
            ])
        sj.sweep(bm_l, secs, loop=closed_loop, closed=True, cap=not closed_loop)

    # 1. Deep Teal Inner Soffit & Warm Amber Glowing LED Contour tracing Grand Front Portal Arch!
    front_st = sample_front_arch(57)
    teal_secs = []
    led_front_pts = []
    for i, (c, _t, rad, hy, hr) in enumerate(front_st):
        y_in = hy * 0.60
        r_surf = -(hr + 0.015)
        r_back = -(hr - 0.14)
        teal_secs.append([
            c + Vector((0.0, -y_in, 0.0)) + rad * r_back,
            c + Vector((0.0, -y_in, 0.0)) + rad * r_surf,
            c + Vector((0.0, +y_in, 0.0)) + rad * r_surf,
            c + Vector((0.0, +y_in, 0.0)) + rad * r_back,
        ])
        if 3 <= i <= len(front_st) - 4:
            led_front_pts.append(c + Vector((0.0, -(y_in - 0.04), 0.0)) + rad * (r_surf - 0.016))
    sj.sweep(bm_teal, teal_secs, loop=False, closed=True, cap=True)
    sweep_led_ribbon(bm_led, led_front_pts, half_r=0.026, closed_loop=False)

    # 2. Deep Teal Inner Throat & Warm Amber Glowing Ring LED inside Upper Sculptural C-Loop Eye!
    loop_st = sample_crest_cloop(49)
    l_secs = []
    loop_led_pts = []
    for i, (c, _t, rad, hy, hr) in enumerate(loop_st):
        if i < 9:
            continue  # Keep teal strictly inside the cantilevered open eye (zero side bleed on Dome 1!)
        y_in = hy * 0.56
        r_surf = -(hr + 0.016)
        r_back = -(hr - 0.14)
        l_secs.append([
            c + Vector((0.0, -y_in, 0.0)) + rad * r_back,
            c + Vector((0.0, -y_in, 0.0)) + rad * r_surf,
            c + Vector((0.0, +y_in, 0.0)) + rad * r_surf,
            c + Vector((0.0, +y_in, 0.0)) + rad * r_back,
        ])
        if 11 <= i <= len(loop_st) - 5:
            loop_led_pts.append(c + Vector((0.0, -(y_in - 0.04), 0.0)) + rad * (r_surf - 0.018))
    sj.sweep(bm_teal, l_secs, loop=False, closed=True, cap=True)
    sweep_led_ribbon(bm_led, loop_led_pts, half_r=0.028, closed_loop=False)

    # 3. Matte Teal Recessed Backdrop & Divider Walls strictly tucked INSIDE curved Hydro-Pump sub-arch!
    #    Curved arch-cropped teal backdrop directly behind the external twin tanks (Y = -6.78, ZERO roof poke-through!)
    t_xs = np.linspace(5.26, 8.65, 17)
    t_secs = []
    for xv in t_xs:
        z_top_t = max(FLOOR_Z + 0.15, pump_hood_z(float(xv), -6.78) - 0.42)
        t_secs.append([
            Vector((float(xv), -6.86, FLOOR_Z)),
            Vector((float(xv), -6.70, FLOOR_Z)),
            Vector((float(xv), -6.70, z_top_t)),
            Vector((float(xv), -6.86, z_top_t)),
        ])
    sj.sweep(bm_teal, t_secs, loop=False, closed=True, cap=True)
    #    - Partition wall between Hydro-Pump Room (X=5.25) and External Tank Bay (X=5.45), cropped under hood!
    p_ys = np.linspace(-8.92, -6.78, 9)
    p_secs = []
    for yv in p_ys:
        z_top_p = max(FLOOR_Z + 0.30, pump_hood_z(5.36, float(yv)) - 0.40)
        p_secs.append([
            Vector((5.24, float(yv), FLOOR_Z)),
            Vector((5.44, float(yv), FLOOR_Z)),
            Vector((5.44, float(yv), z_top_p)),
            Vector((5.24, float(yv), z_top_p)),
        ])
    sj.sweep(bm_teal, p_secs, loop=False, closed=True, cap=True)
    #    - Side cheek inside Hydro-Pump East wall (Y in [-6.78, -4.15], X = 5.34, cropped strictly under hood!)
    e_ys = np.linspace(-6.78, -4.15, 9)
    e_secs = []
    for yv in e_ys:
        z_top_e = max(FLOOR_Z + 0.30, min(PUMP_CEIL_Z - 0.18, pump_hood_z(5.36, float(yv)) - 0.40))
        e_secs.append([
            Vector((5.24, float(yv), FLOOR_Z)),
            Vector((5.44, float(yv), FLOOR_Z)),
            Vector((5.44, float(yv), z_top_e)),
            Vector((5.24, float(yv), z_top_e)),
        ])
    sj.sweep(bm_teal, e_secs, loop=False, closed=True, cap=True)
    #    - West solid teal wall separating Dome 1 from Hydro-Pump Room (`X = 1.50, Y in [-8.95, -4.15]`)
    add_box(bm_teal, (1.50, -6.55, 1.62), (0.20, 4.80, 2.96))
    #    - Sleek matte teal jamb reveals flanking the front Hydro-Pump arched glass doors (strictly inside arch!)
    add_box(bm_teal, (1.68, -8.94, 1.44), (0.28, 0.16, 2.60))
    add_box(bm_teal, (5.16, -8.94, 1.40), (0.24, 0.16, 2.52))

    # 4. Warm Amber Base Plinth Perimeter LED Contour Bands (matching clean.png glowing orange plinth rim!)
    #    Dome 1 outer west & rear plinth LED
    d1_led = [
        Vector((-5.85 + 7.66 * math.cos(a), 0.60 + 12.60 * math.sin(a), 0.10))
        for a in np.linspace(math.radians(72.0), math.radians(220.0), 34)
    ]
    sweep_led_ribbon(bm_led, d1_led, half_r=0.024, closed_loop=False)
    #    Dome 2 outer front-east, east & rear plinth LED (iconic glowing base curve on right of clean.png!)
    d2_led = [
        Vector((5.55 + 7.96 * math.cos(a), 4.25 + 9.25 * math.sin(a), 0.10))
        for a in np.linspace(math.radians(-74.0), math.radians(118.0), 38)
    ]
    sweep_led_ribbon(bm_led, d2_led, half_r=0.026, closed_loop=False)

    for bm in (bm_teal, bm_led):
        for v in bm.verts:
            if v.co.z < 0.0:
                v.co.z = 0.0
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("teal_arch_inlay", bm_teal, mats["teal"], smooth=True, sharp_deg=38.0, uv_scale=0.40),
        hst.link_mesh("arch_led_contours", bm_led, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Curved Dark-Teal Steel Rib-Framed `arch_glass` Vaults + 2 Hinged Ridge Vents
# ---------------------------------------------------------------------------
def build_vault_glazing_and_vents(shell_obj, mats):
    """Build curved dark-teal structural ribs, purlins, warm overhead rib LEDs, strictly planar
    per-bay `arch_glass` vaults (0.000 mm warp!) for BOTH domes, and 2 hinged operable glass ridge vents!
    """
    bm_ribs = bmesh.new()
    bm_glass = bmesh.new()
    bm_vled = bmesh.new()
    bm_vglass = bmesh.new()
    bm_vframe = bmesh.new()
    bm_vsteel = bmesh.new()

    def add_planar_glass_quad(bm_g, p0: Vector, p1: Vector, p2: Vector, p3: Vector):
        """Split curved quad into two strictly planar triangles if non-coplanar, or planar quad when flat."""
        n = (p1 - p0).cross(p2 - p0)
        if n.length < 1e-6:
            return
        n.normalize()
        warp = abs((p3 - p0).dot(n))
        v0, v1, v2, v3 = bm_g.verts.new(p0), bm_g.verts.new(p1), bm_g.verts.new(p2), bm_g.verts.new(p3)
        if warp <= 0.0005:
            bm_g.faces.new((v0, v1, v2, v3))
        else:
            # Strict 0.000 mm warp triangulation across doubly-curved geodesic vault bays!
            bm_g.faces.new((v0, v1, v2))
            bm_g.faces.new((v0, v2, v3))

    # =========================================================================
    # 1. DOME 1 CURVED STEEL RIB-FRAMED GLASS VAULT (West flank + Rear curved apse!)
    # =========================================================================
    # Parametric grid: `ny = 12` ribs along Y from -9.05 to +9.00, curving from west plinth
    # (`theta = 0` at west base Z=0.40) up over the glass vault to the ceramic spine edge (`theta = 1`)!
    d1_ys = np.linspace(-9.05, 8.85, 11)
    n_arc = 7
    grid_d1 = []
    for yi, yv in enumerate(d1_ys):
        # Compute west footprint X at this Y on Dome 1 ellipse
        vy = (yv - 0.60) / 12.60
        rem = max(0.05, 1.0 - 0.56 * vy * vy)
        x_west = -5.85 - 7.36 * math.sqrt(rem)
        # Span across to ceramic spine brow at X = -6.15 (or further east near front/rear!)
        x_east_brow = -4.85 if yv < -5.5 else (-6.05 if yv < 5.5 else -4.60)
        row = []
        for k in range(n_arc):
            t = k / float(n_arc - 1)
            # Cosine spacing clusters vertices cleanly along steep curved lower flank!
            s = 1.0 - math.cos(0.5 * math.pi * t)
            xv = x_west + (x_east_brow - x_west) * s
            zv = max(0.36, dome1_vault_z(xv, float(yv)) - 0.14)
            if k == 0:
                zv = 0.36
            row.append(Vector((xv, float(yv), zv)))
        grid_d1.append(row)

    # Curved transverse dark-teal structural ribs + warm overhead amber bar LEDs along upper nave vault!
    for row in grid_d1:
        for p0, p1 in zip(row, row[1:]):
            add_tube_segment(bm_ribs, p0, p1, 0.055, segs=5)
    # Longitudinal purlins & warm overhead linear greenhouse rib LEDs (matching clean.png!)
    for k in range(n_arc):
        col = [row[k] for row in grid_d1]
        for p0, p1 in zip(col, col[1:]):
            add_tube_segment(bm_ribs, p0, p1, 0.042 if k in (0, n_arc - 1) else 0.032, segs=4)
            if k in (3, 5):
                # Warm golden linear LED strip hugging underside of upper glass purlins!
                add_tube_segment(bm_vled, p0 - Z_AXIS * 0.055, p1 - Z_AXIS * 0.055, 0.022, segs=4)
    # Vault glazing panels across every Dome 1 west bay
    for i in range(len(grid_d1) - 1):
        for k in range(n_arc - 1):
            add_planar_glass_quad(bm_glass, grid_d1[i][k], grid_d1[i + 1][k], grid_d1[i + 1][k + 1], grid_d1[i][k + 1])

    # Additional interior curved transverse ribs hugging the ACTUAL ceramic dome ceiling via BVH ray-cast!
    # Strictly stays inside Dome 1 ceiling (`x <= -0.60`, ray capped cleanly below C-loop eye) -> ZERO stray lines!
    shell_bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    for yv in d1_ys[1:-1]:
        arch_pts = []
        for k in range(6):
            t = k / 5.0
            xv = -6.05 + 5.25 * t   # [-6.05 .. -0.80] strictly under Dome 1 solid ceiling!
            z_ref = dome1_vault_z(xv, float(yv))
            hz = ray_z(shell_bvh, xv, float(yv), 2.2, 1.0, max(1.0, z_ref - 1.95))
            if hz is not None and 3.80 < hz < z_ref + 0.15:
                arch_pts.append(Vector((xv, float(yv), hz - 0.035)))
        for p0, p1 in zip(arch_pts, arch_pts[1:]):
            if (p1 - p0).length < 1.85:
                add_tube_segment(bm_ribs, p0, p1, 0.044, segs=5)
        # Warm glowing transverse overhead nave LED light bar mounted flush against ceiling rib over main aisle!
        hz0 = ray_z(shell_bvh, -3.85, float(yv), 2.2, 1.0, max(1.0, dome1_vault_z(-3.85, float(yv)) - 1.95))
        hz1 = ray_z(shell_bvh, -1.55, float(yv), 2.2, 1.0, max(1.0, dome1_vault_z(-1.55, float(yv)) - 1.95))
        if hz0 and hz1 and 3.8 < hz0 < 8.4 and 3.8 < hz1 < 8.4:
            add_tube_segment(bm_vled, Vector((-3.85, float(yv), hz0 - 0.085)), Vector((-1.55, float(yv), hz1 - 0.085)), 0.022, segs=4)

    # Dome 1 Curved Rear Glazed Apse (`Y > +8.85`, wrapping from X = -10.4 around Y = +12.3 to X = +0.5!)
    rear_angs = np.linspace(math.radians(52.0), math.radians(136.0), 9)
    rear_grid = []
    for a in rear_angs:
        ca, sa = math.cos(a), math.sin(a)
        row = []
        for k in range(6):
            frac = 0.965 - 0.42 * (k / 5.0)
            xv = -5.85 + 7.52 * frac * ca
            yv = 0.60 + 12.40 * frac * sa
            zv = 0.36 if k == 0 else max(0.40, dome1_vault_z(xv, yv) - 0.14)
            row.append(Vector((xv, yv, zv)))
        rear_grid.append(row)
    for row in rear_grid:
        for p0, p1 in zip(row, row[1:]):
            add_tube_segment(bm_ribs, p0, p1, 0.050, segs=5)
    for k in range(6):
        col = [row[k] for row in rear_grid]
        for p0, p1 in zip(col, col[1:]):
            add_tube_segment(bm_ribs, p0, p1, 0.034, segs=4)
    for i in range(len(rear_grid) - 1):
        for k in range(5):
            add_planar_glass_quad(bm_glass, rear_grid[i][k], rear_grid[i + 1][k], rear_grid[i + 1][k + 1], rear_grid[i][k + 1])

    # =========================================================================
    # 2. DOME 2 CURVED STEEL RIB-FRAMED GLASS VAULT (Front-East, East & North panoramic dome!)
    # =========================================================================
    d2_angs = np.linspace(math.radians(-74.0), math.radians(108.0), 14)
    n_d2_arc = 7
    grid_d2 = []
    for a in d2_angs:
        ca, sa = math.cos(a), math.sin(a)
        row = []
        for k in range(n_d2_arc):
            # Sweep smoothly from base plinth (`frac=0.965, Z=0.38`) up to upper PV crown brow (`frac=0.58, Z~5.45 m`)
            frac = 0.965 - 0.395 * (k / float(n_d2_arc - 1))
            xv = 5.55 + 7.90 * frac * ca
            yv = 4.25 + 9.18 * frac * sa
            zv = 0.38 if k == 0 else max(0.42, dome2_vault_z(xv, yv) - 0.14)
            row.append(Vector((xv, yv, zv)))
        grid_d2.append(row)

    for row in grid_d2:
        for p0, p1 in zip(row, row[1:]):
            add_tube_segment(bm_ribs, p0, p1, 0.052, segs=5)
    for k in range(n_d2_arc):
        col = [row[k] for row in grid_d2]
        for p0, p1 in zip(col, col[1:]):
            add_tube_segment(bm_ribs, p0, p1, 0.038 if k in (0, n_d2_arc - 1) else 0.030, segs=4)
            if k in (3, 5):
                add_tube_segment(bm_vled, p0 - Z_AXIS * 0.055, p1 - Z_AXIS * 0.055, 0.022, segs=4)
    for i in range(len(grid_d2) - 1):
        for k in range(n_d2_arc - 1):
            add_planar_glass_quad(bm_glass, grid_d2[i][k], grid_d2[i + 1][k], grid_d2[i + 1][k + 1], grid_d2[i][k + 1])

    # =========================================================================
    # 3. TWO SIGNATURE HINGED OPERABLE GLASS RIDGE VENTS (flush-seated on dome slope + crisp 26-deg open!)
    #    Matches clean.png left Dome 1 upper ridge vent + right Dome 2 upper ridge vent!
    # =========================================================================
    def add_operable_ridge_vent(cx: float, cy: float, z_surf_fn, yaw_deg: float, width_u: float, depth_v: float,
                                open_lift_m: float = 0.72):
        """Seat curb strictly flush onto exact analytical dome surface, then hinge sash smoothly open!"""
        rot_z = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        hw = 0.5 * width_u

        def surf_pt(u_l: float, v_l: float, dz: float = 0.0) -> Vector:
            p = Vector((cx, cy, 0.0)) + rot_z @ Vector((u_l, v_l, 0.0))
            return Vector((p.x, p.y, z_surf_fn(p.x, p.y) + dz))

        # 4 Curb corners seated flush right on the curved dome surface!
        # v=0 is the HIGH (ridge/hinge) edge; v=depth_v is the LOWER (opening) edge!
        c0 = surf_pt(-hw, 0.0, -0.04)
        c1 = surf_pt(+hw, 0.0, -0.04)
        c2 = surf_pt(+hw, depth_v, -0.04)
        c3 = surf_pt(-hw, depth_v, -0.04)
        curb_pts = [c0, c1, c2, c3]
        for a, b in zip(curb_pts, curb_pts[1:] + [curb_pts[0]]):
            add_tube_segment(bm_vframe, a, b, 0.055, segs=6)

        # Planar hinged sash: pivots around hinge axis (c0 -> c1) lifting outer edge (c2, c3) smoothly upward!
        hinge_axis = (c1 - c0).normalized()
        down_dir = (0.5 * (c2 + c3) - 0.5 * (c0 + c1))
        down_len = down_dir.length
        # Normal pointing outward from dome roof
        roof_n = hinge_axis.cross(down_dir).normalized()
        if roof_n.z < 0:
            roof_n = -roof_n
        # Lift outer edge by open_lift_m along roof_n while keeping true rigid sash length!
        theta = math.asin(min(0.70, open_lift_m / max(0.3, down_len)))
        open_vec = (down_dir.normalized() * math.cos(theta) + roof_n * math.sin(theta)) * down_len
        s0 = c0 + roof_n * 0.05
        s1 = c1 + roof_n * 0.05
        s2 = s1 + open_vec
        s3 = s0 + open_vec
        sash_pts = [s0, s1, s2, s3]
        for a, b in zip(sash_pts, sash_pts[1:] + [sash_pts[0]]):
            add_tube_segment(bm_vframe, a, b, 0.044, segs=6)
        m0 = 0.5 * (s0 + s1)
        m1 = 0.5 * (s3 + s2)
        add_tube_segment(bm_vframe, m0, m1, 0.032, segs=6)
        # Two strictly planar glass panes inside tilted sash (0.000 mm warp!)
        bm_vglass.faces.new((bm_vglass.verts.new(s0), bm_vglass.verts.new(m0), bm_vglass.verts.new(m1), bm_vglass.verts.new(s3)))
        bm_vglass.faces.new((bm_vglass.verts.new(m0), bm_vglass.verts.new(s1), bm_vglass.verts.new(s2), bm_vglass.verts.new(m1)))
        # Twin telescopic hydraulic actuator struts connecting curb cleanly to lifted sash corners!
        for frac in (0.16, 0.84):
            p_curb = c3.lerp(c2, frac)
            p_sash = s3.lerp(s2, frac)
            add_tube_segment(bm_vsteel, p_curb, p_sash, 0.025, segs=8)
            add_tube_segment(bm_vsteel, p_curb, p_curb.lerp(p_sash, 0.50), 0.038, segs=8)

    # Vent #1: Dome 1 Upper-Left Shoulder (`X = -7.05, Y = -4.20`, seated flush & opening outward-left!)
    add_operable_ridge_vent(-7.05, -4.20, dome1_vault_z, yaw_deg=92.0, width_u=2.65, depth_v=1.55, open_lift_m=0.82)
    # Vent #2: Dome 2 Upper-Right Crown (`X = +8.85, Y = +2.40`, seated flush & opening outward-right!)
    add_operable_ridge_vent(8.85, 2.40, dome2_vault_z, yaw_deg=-84.0, width_u=2.25, depth_v=1.35, open_lift_m=0.74)

    for bm in (bm_ribs, bm_glass, bm_vled, bm_vglass, bm_vframe, bm_vsteel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("vault_steel_ribs", bm_ribs, mats["frame"], smooth=True, sharp_deg=38.0, uv_scale=0.8),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.45),
        hst.link_mesh("vault_rib_leds", bm_vled, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("ridge_vent_frames", bm_vframe, mats["frame"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("ridge_vent_glass", bm_vglass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("ridge_vent_actuators", bm_vsteel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 5: Elevated Brushed-Stainless Ventilation Duct Bridge, Hydro-Pump Core & External Twin Tanks
# ---------------------------------------------------------------------------
def build_climate_ducts_and_hydro_core(mats):
    """Build the iconic industrial-solarpunk heart of `nested_greenhouse`:
      1. Twin elevated brushed-stainless ventilation/climate ducts spanning across the open waist
         beneath the upper C-loop (`Z ~ 5.0 m`), with flanged collars & 90-deg bends down into the
         Hydro-Pump climate plenum and east into Dome 2!
      2. External twin cylindrical brushed-stainless nutrient tanks & overhead brass pipe manifold
         in the recessed front-right `-Y` teal alcove (matching clean.png bottom-right!).
      3. Interior Hydro-Pump Technical Room stainless bioreactors, glowing cyan-blue control console
         (`control_screen`, role=20), manufactured `service_panel` housings, and overhead piping!
    """
    bm_steel = bmesh.new()
    bm_brass = bmesh.new()
    bm_frame = bmesh.new()
    bm_teal = bmesh.new()
    bm_scr = bmesh.new()
    bm_serv = bmesh.new()
    bm_led = bmesh.new()

    def add_flange(p: Vector, tang: Vector, r_out: float, thick: float = 0.065):
        q = tang.normalized().to_track_quat("Z", "X").to_matrix().to_4x4()
        add_cylinder(bm_frame, p, r_out, r_out, thick, segs=18, rot=q)

    def add_elbow_arc(p_start: Vector, p_corner: Vector, p_end: Vector, n_seg: int = 6):
        pts = []
        for k in range(n_seg + 1):
            t = k / float(n_seg)
            # Quadratic Bezier smooth 90-deg duct bend
            pt = ((1 - t) ** 2) * p_start + 2 * (1 - t) * t * p_corner + (t ** 2) * p_end
            pts.append(pt)
        return pts

    # =========================================================================
    # 1. ELEVATED BRUSHED-STAINLESS VENTILATION / CLIMATE DUCT BRIDGE
    #    Spans prominently right under the open C-loop eye (`Z ~ 5.0 m`, Y ~ -4.5..-3.5)!
    # =========================================================================
    # Duct 1 (Front primary brushed-stainless trunk: Dome 1 spine -> horizontal bridge -> 90-deg drop into Hydro-Pump roof!)
    d1_pts = (
        [Vector((-1.30, -4.45, 5.15)), Vector((0.40, -4.45, 5.15)), Vector((2.35, -4.45, 5.15))]
        + add_elbow_arc(Vector((2.35, -4.45, 5.15)), Vector((3.35, -4.45, 5.15)), Vector((3.35, -4.45, 4.15)), 6)[1:]
        + [Vector((3.35, -4.45, 3.30))]
    )
    add_swept_pipe(bm_steel, d1_pts, radius=0.31, segs=18, cap=True)
    for x_fl in (-0.45, 0.85, 2.15):
        add_flange(Vector((x_fl, -4.45, 5.15)), Vector((1.0, 0.0, 0.0)), 0.365, 0.075)
    add_flange(Vector((3.35, -4.45, 3.75)), Z_AXIS, 0.365, 0.075)

    # Duct 2 (Parallel upper-rear cross-dome climate exchange duct bridging Dome 1 -> Dome 2!)
    d2_pts = (
        [Vector((-1.20, -3.62, 5.42)), Vector((1.20, -3.62, 5.42)), Vector((3.45, -3.62, 5.42))]
        + add_elbow_arc(Vector((3.45, -3.62, 5.42)), Vector((4.35, -3.62, 5.42)), Vector((4.35, -3.62, 4.52)), 6)[1:]
        + [Vector((4.35, -3.62, 3.55))]
    )
    add_swept_pipe(bm_steel, d2_pts, radius=0.26, segs=16, cap=True)
    for x_fl in (-0.30, 1.10, 2.55):
        add_flange(Vector((x_fl, -3.62, 5.42)), Vector((1.0, 0.0, 0.0)), 0.31, 0.068)
    add_flange(Vector((4.35, -3.62, 4.00)), Z_AXIS, 0.31, 0.068)

    # Duct 3 (Horizontal stainless branch terminating cleanly INSIDE Dome 2's upper ceramic saddle!)
    d3_pts = [Vector((3.10, -3.62, 5.42)), Vector((4.85, -1.65, 5.55)), Vector((6.20, +0.40, 5.65))]
    add_swept_pipe(bm_steel, d3_pts, radius=0.22, segs=14, cap=True)
    add_flange(Vector((4.85, -1.65, 5.55)), Vector((0.62, 0.78, 0.04)), 0.27, 0.068)
    # Brushed-steel saddle support stanchions anchoring duct bridge to central saddle
    for sx, sy in ((0.85, -4.45), (2.15, -4.45), (1.10, -3.62)):
        add_tube_segment(bm_frame, Vector((sx, sy, 4.15)), Vector((sx, sy, 4.92)), 0.048, segs=8)

    # =========================================================================
    # 2. EXTERNAL TWIN CYLINDRICAL STAINLESS TANKS & OVERHEAD BRASS PIPE MANIFOLD
    #    Positioned right on front-right `-Y` apron inside teal alcove (`X in [5.6, 8.4], Y = -7.85`)!
    # =========================================================================
    def add_vertical_tank(cx: float, cy: float, r: float, h_cyl: float, leg_h: float = 0.24, has_screen: bool = False):
        z_bot = FLOOR_Z + leg_h
        z_mid = z_bot + 0.5 * h_cyl
        z_top = z_bot + h_cyl
        # Main stainless cylinder body
        add_cylinder(bm_steel, (cx, cy, z_mid), r, r, h_cyl, segs=24)
        # Domed stainless top & bottom pressure heads
        add_uv_sphere(bm_steel, (cx, cy, z_top), r * 0.99, r * 0.99, r * 0.34, segs=20, rings=8)
        add_uv_sphere(bm_steel, (cx, cy, z_bot), r * 0.99, r * 0.99, r * 0.28, segs=20, rings=7)
        # Crisp stainless welded seam ribs + teal top inspection cap collar
        for z_rib in (z_bot + 0.05, z_top - 0.05):
            add_cylinder(bm_frame, (cx, cy, z_rib), r + 0.018, r + 0.018, 0.036, segs=24)
        add_cylinder(bm_teal, (cx, cy, z_top + r * 0.34), r * 0.36, r * 0.32, 0.10, segs=16)
        # 3 Bolted teal/steel support legs seated flush on FLOOR_Z = 0.140 m!
        for k in range(3):
            a = math.radians(30.0 + 120.0 * k)
            lx = cx + (r * 0.72) * math.cos(a)
            ly = cy + (r * 0.72) * math.sin(a)
            add_cylinder(bm_teal, (lx, ly, FLOOR_Z + 0.5 * (leg_h + 0.14)), 0.048, 0.048, leg_h + 0.14, segs=8)
            add_cylinder(bm_frame, (lx, ly, FLOOR_Z + 0.015), 0.088, 0.088, 0.030, segs=10)
        if has_screen:
            # Small glowing cyan tank telemetry screen on front (-Y) face!
            add_box(bm_frame, (cx, cy - r - 0.018, z_mid + 0.12), (0.34, 0.036, 0.30))
            add_uv_quad(
                bm_scr,
                Vector((cx - 0.14, cy - r - 0.040, z_mid)),
                Vector((cx + 0.14, cy - r - 0.040, z_mid)),
                Vector((cx + 0.14, cy - r - 0.040, z_mid + 0.24)),
                Vector((cx - 0.14, cy - r - 0.040, z_mid + 0.24)),
            )

    # External Tank 1 (Left larger nutrient vessel) & Tank 2 (Right bio-filter vessel)
    add_vertical_tank(6.30, -7.85, r=0.56, h_cyl=1.16, leg_h=0.22, has_screen=False)
    add_vertical_tank(7.50, -7.85, r=0.43, h_cyl=1.02, leg_h=0.22, has_screen=False)

    # Iconic Overhead Warm Brushed-Brass Pipe Manifold arching across BOTH external tanks (100% under sub-arch!)
    brass_main = (
        [Vector((5.44, -7.85, 0.14)), Vector((5.44, -7.85, 1.88))]
        + add_elbow_arc(Vector((5.44, -7.85, 1.88)), Vector((5.44, -7.85, 2.08)), Vector((5.64, -7.85, 2.08)), 5)[1:]
        + [Vector((7.26, -7.85, 2.08))]
        + add_elbow_arc(Vector((7.26, -7.85, 2.08)), Vector((7.48, -7.85, 2.08)), Vector((7.48, -7.85, 1.86)), 5)[1:]
        + [Vector((7.48, -7.85, 1.56))]
    )
    add_swept_pipe(bm_brass, brass_main, radius=0.052, segs=12, cap=True)
    # Branch drop feed into Tank 1 crown + bolted brass flange collars + shutoff valve wheel
    add_tube_segment(bm_brass, Vector((6.30, -7.85, 2.08)), Vector((6.30, -7.85, 1.66)), 0.046, segs=10)
    for fx, fz in ((5.85, 2.08), (6.88, 2.08)):
        add_flange(Vector((fx, -7.85, fz)), Vector((1.0, 0.0, 0.0)), 0.084, 0.036)
    add_cylinder(bm_brass, (5.44, -7.85, 1.25), 0.11, 0.11, 0.035, segs=12, rot=Matrix.Rotation(math.radians(90.0), 4, "Y"))
    # Right-side stainless return drain pipe dropping neatly to apron floor at X = +8.14
    drain_pts = (
        [Vector((7.88, -7.85, 1.38))]
        + add_elbow_arc(Vector((7.88, -7.85, 1.38)), Vector((8.14, -7.85, 1.38)), Vector((8.14, -7.85, 1.12)), 5)[1:]
        + [Vector((8.14, -7.85, FLOOR_Z))]
    )
    add_swept_pipe(bm_steel, drain_pts, radius=0.046, segs=10, cap=True)
    add_cylinder(bm_teal, (8.14, -7.85, FLOOR_Z + 0.025), 0.10, 0.10, 0.05, segs=12)

    # =========================================================================
    # 3. GLAZED HYDRO-PUMP TECHNICAL ROOM INTERIOR (`X in [1.60, 5.25], Y in [-8.95, -4.15]`)
    #    Clear walkable center aisle at `X in [2.60, 4.15]`! Equipment neatly flanks West & East walls!
    # =========================================================================
    # A. East-wall Twin Interior Brushed-Stainless Bioreactor Vessels (clearly visible through front glass!)
    add_vertical_tank(4.62, -7.30, r=0.42, h_cyl=1.28, leg_h=0.22, has_screen=True)
    add_vertical_tank(4.68, -5.85, r=0.34, h_cyl=1.18, leg_h=0.22, has_screen=False)
    # Interior overhead brushed-stainless piping loop connecting bioreactors cleanly into ceiling plenum!
    int_pipe = (
        [Vector((4.62, -7.30, 1.78)), Vector((4.62, -7.30, 2.66))]
        + add_elbow_arc(Vector((4.62, -7.30, 2.66)), Vector((4.62, -7.30, 2.86)), Vector((4.42, -7.30, 2.86)), 4)[1:]
        + [Vector((4.10, -7.30, 2.86)), Vector((4.10, -5.85, 2.86)), Vector((4.68, -5.85, 2.86)), Vector((4.68, -5.85, 1.65))]
    )
    add_swept_pipe(bm_steel, int_pipe, radius=0.044, segs=10, cap=True)
    add_tube_segment(bm_steel, Vector((4.10, -6.55, 2.86)), Vector((4.10, -6.55, PUMP_CEIL_Z)), 0.056, segs=10)

    # B. West-wall Sleek Hydroponic Climate Control Console (`X = 2.02, Y = -6.70`, facing front -Y!)
    #    Crisp stainless console desk + glowing cyan telemetry monitor facing front glass doors (matching clean.png!)
    add_box(bm_steel, (2.06, -6.70, FLOOR_Z + 0.44), (0.64, 0.56, 0.88))
    add_box(bm_steel, (2.06, -6.54, FLOOR_Z + 1.24), (0.62, 0.24, 0.72))
    add_box(bm_frame, (2.06, -6.68, FLOOR_Z + 1.26), (0.54, 0.04, 0.56))
    add_uv_quad(
        bm_scr,
        Vector((1.82, -6.705, FLOOR_Z + 1.02)),
        Vector((2.30, -6.705, FLOOR_Z + 1.02)),
        Vector((2.30, -6.705, FLOOR_Z + 1.50)),
        Vector((1.82, -6.705, FLOOR_Z + 1.50)),
    )
    # Lower manufactured service access hatch (`role=21 service_panel`)
    add_uv_quad(
        bm_serv,
        Vector((1.80, -6.99, FLOOR_Z + 0.14)),
        Vector((2.32, -6.99, FLOOR_Z + 0.14)),
        Vector((2.32, -6.99, FLOOR_Z + 0.78)),
        Vector((1.80, -6.99, FLOOR_Z + 0.78)),
    )

    # C. Warm Golden Linear Ceiling Strip Lights inside Hydro-Pump Technical Room (glowing warm gold as in clean.png!)
    for lx in (2.65, 4.15):
        add_box(bm_led, (lx, -6.55, PUMP_CEIL_Z - 0.12), (0.09, 3.40, 0.04))

    for bm in (bm_steel, bm_brass, bm_frame, bm_teal, bm_scr, bm_serv, bm_led):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("climate_duct_bridge_and_tanks", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("brass_pipe_manifold", bm_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("hydro_hardware_flanges", bm_frame, mats["frame"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("hydro_tank_mounts_teal", bm_teal, mats["teal"], smooth=True, sharp_deg=35.0, uv_scale=0.8),
        hst.link_mesh("hydro_control_screens", bm_scr, mats["screen"], smooth=False, auto_uv=False),
        hst.link_mesh("hydro_service_panels", bm_serv, mats["service"], smooth=False, auto_uv=False),
        hst.link_mesh("pump_room_ceiling_leds", bm_led, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Hydro-Pump Facade, Climate Divider Glazing & 4 Interactive `CITYDOR1` Doors
# ---------------------------------------------------------------------------
def build_portals_and_doors(shell_obj, mats, out_dir: Path):
    """Build glazed technical room facade, internal climate-zone divider partition, and
    4 interactive `CITYDOR1` glass doors:
      1. `pump_room_door_left`  (hinged, 0.96 x 2.28 m, front `-Y` hydro-pump left leaf)
      2. `pump_room_door_right` (hinged, 0.96 x 2.28 m, front `-Y` hydro-pump right leaf)
      3. `pump_service_door`    (sliding, 1.40 x 2.28 m, rear `+Y` hydro-pump -> corridor)
      4. `climate_bridge_door`  (sliding, 1.70 x 2.32 m, internal Dome 1 <-> Dome 2 arch!)
    """
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_steel = bmesh.new()
    door_records = []

    def build_hinged_glass_door(door_id: str, p_hinge: Vector, p_latch: Vector,
                                z_bot: float, z_top: float, out_n: Vector, swing_deg: float):
        """Export one crisp bronze/dark-teal framed glass door leaf with dual stainless pull bars."""
        u = (p_latch - p_hinge).normalized()
        w = (p_latch - p_hinge).length - 0.024
        h = z_top - z_bot - 0.024
        mid = p_hinge + u * (0.5 * (p_latch - p_hinge).length)
        yaw = math.atan2(u.y, u.x)
        rot = Matrix.Rotation(yaw, 4, "Z")

        bm_df, bm_dg, bm_ds = bmesh.new(), bmesh.new(), bmesh.new()
        stile_w, rail_h, thick = 0.052, 0.068, 0.044
        z0 = z_bot + 0.012
        # Left/right stiles & top/bottom rails
        add_box(bm_df, mid - u * (0.5 * w - 0.5 * stile_w) + Z_AXIS * (z0 + 0.5 * h), (stile_w, thick, h), rot)
        add_box(bm_df, mid + u * (0.5 * w - 0.5 * stile_w) + Z_AXIS * (z0 + 0.5 * h), (stile_w, thick, h), rot)
        add_box(bm_df, mid + Z_AXIS * (z0 + 0.5 * rail_h), (w, thick, rail_h), rot)
        add_box(bm_df, mid + Z_AXIS * (z0 + h - 0.5 * rail_h), (w, thick, rail_h), rot)
        # Planar glass pane
        g0 = mid - u * (0.5 * w - stile_w + 0.004)
        g1 = mid + u * (0.5 * w - stile_w + 0.004)
        bm_dg.faces.new((
            bm_dg.verts.new(g0 + Z_AXIS * (z0 + rail_h - 0.004)),
            bm_dg.verts.new(g1 + Z_AXIS * (z0 + rail_h - 0.004)),
            bm_dg.verts.new(g1 + Z_AXIS * (z0 + h - rail_h + 0.004)),
            bm_dg.verts.new(g0 + Z_AXIS * (z0 + h - rail_h + 0.004)),
        ))
        # Vertical brushed stainless pull bar near the latch stile (1:1 adult height 1.05 m!)
        hp = p_latch - u * 0.14
        hc = z_bot + DOOR_HANDLE_H
        for sgn in (-1.0, 1.0):
            off = out_n * (sgn * (0.5 * thick + 0.038))
            hst.add_beam(bm_ds, hp + off + Z_AXIS * (hc - 0.28), hp + off + Z_AXIS * (hc + 0.28), 0.015, 0.015)
            for dz in (-0.21, 0.21):
                hst.add_beam(
                    bm_ds,
                    hp + out_n * (sgn * (0.5 * thick - 0.004)) + Z_AXIS * (hc + dz),
                    hp + off + Z_AXIS * (hc + dz), 0.011, 0.011,
                )

        piv = Vector((p_hinge.x, p_hinge.y, z_bot))
        glb, sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("frame", bm_df, mats["frame"], False, 35.0, 1.0),
                ("glass", bm_dg, mats["glass"], False, 35.0, 0.5),
                ("steel", bm_ds, mats["steel"], True, 35.0, 1.0),
            ],
            pivot=piv, closed_yaw_rad=yaw, link_mesh_fn=hst.link_mesh,
        )
        door_records.append({
            "id": door_id, "glb": str(glb), "glb_sha256": sha,
            "kind": "hinged", "initial_open": False,
            "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "closed_yaw_deg": round(math.degrees(yaw), 3),
            "swing_deg": float(swing_deg),
            "slide": [0.0, 0.0, 0.0],
            "barrier": [[round(p_hinge.x, 4), round(p_hinge.y, 4)], [round(p_latch.x, 4), round(p_latch.y, 4)]],
            "z_range": [round(z_bot, 3), round(z_top, 3)],
            "interact_radius": 2.6, "sky_vis": 0.78, "warm_lamp": 0.55, "ao": 0.88,
        })
        hst.add_beam(bm_steel, p_hinge + Z_AXIS * (z_bot + 0.006), p_latch + Z_AXIS * (z_bot + 0.006), 0.11, 0.010, up=out_n)

    def build_sliding_glass_door(door_id: str, p0: Vector, p1: Vector,
                                 z_bot: float, z_top: float, out_n: Vector, slide_vec: Vector):
        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
            p0, p1, z_bot, z_top - 0.024,
            out_n, track_offset=-0.055, handle_height=DOOR_HANDLE_H, handle_side=0.22,
        )
        piv = Vector((p0.x, p0.y, z_bot))
        u_bay = (p1 - p0).normalized()
        yaw_bay = math.atan2(u_bay.y, u_bay.x)
        glb, sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
                ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
                ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
            ],
            pivot=piv, closed_yaw_rad=yaw_bay, link_mesh_fn=hst.link_mesh,
        )
        door_records.append({
            "id": door_id, "glb": str(glb), "glb_sha256": sha,
            "kind": "sliding", "initial_open": False,
            "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "closed_yaw_deg": round(math.degrees(yaw_bay), 3),
            "swing_deg": 0.0,
            "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
            "z_range": [round(z_bot, 3), round(z_top - 0.024, 3)],
            "interact_radius": 2.7, "sky_vis": 0.72, "warm_lamp": 0.48, "ao": 0.88,
        })
        hst.add_beam(bm_steel, p0 + Z_AXIS * (z_bot + 0.006), p1 + Z_AXIS * (z_bot + 0.006), 0.11, 0.010, up=out_n)

    # =========================================================================
    # 1. HYDRO-PUMP FRONT `-Y` GLAZED FACADE (`Y = -8.95, X in [1.84, 5.04]`)
    #    Sidelights `[1.84..2.46]` & `[4.42..5.04]`, DOUBLE HINGED GLASS DOORS `[2.46..3.43]` & `[3.45..4.42]`,
    #    plus curved glazed arch transom overhead (matching clean.png!)
    # =========================================================================
    y_pf = -8.95
    z_tr = FLOOR_Z + DOOR_H_PUMP
    x_posts = [1.84, 2.46, 4.42, 5.04]
    # Vertical dark-teal steel jambs + horizontal door transom
    for xp in x_posts:
        u = (xp - 3.425) / 1.84
        z_top_p = min(PUMP_CEIL_Z - 0.04, 2.65 + 0.56 * math.sqrt(max(0.0, 1.0 - 0.88 * u * u)))
        add_box(bm_frame, (xp, y_pf, 0.5 * (FLOOR_Z + z_top_p)), (0.068, 0.092, z_top_p - FLOOR_Z))
    add_box(bm_frame, (3.44, y_pf, z_tr + 0.032), (3.26, 0.092, 0.064))
    # Curved top arch transom molding + planar glass transom segments
    arch_xs = np.linspace(1.84, 5.04, 13)
    arch_top = []
    for xv in arch_xs:
        u = (float(xv) - 3.425) / 1.84
        za = min(PUMP_CEIL_Z - 0.04, 2.65 + 0.56 * math.sqrt(max(0.0, 1.0 - 0.88 * u * u)))
        arch_top.append(Vector((float(xv), y_pf, za)))
    for p0, p1 in zip(arch_top, arch_top[1:]):
        add_tube_segment(bm_frame, p0, p1, 0.044, segs=6)
        if p0.z > z_tr + 0.08 and p1.z > z_tr + 0.08:
            bm_glass.faces.new((
                bm_glass.verts.new(Vector((p0.x, y_pf, z_tr + 0.05))),
                bm_glass.verts.new(Vector((p1.x, y_pf, z_tr + 0.05))),
                bm_glass.verts.new(p1 - Z_AXIS * 0.02),
                bm_glass.verts.new(p0 - Z_AXIS * 0.02),
            ))
    # Fixed glazed sidelights flanking the double glass doors
    for x0, x1 in ((1.87, 2.43), (4.45, 5.01)):
        bm_glass.faces.new((
            bm_glass.verts.new(Vector((x0, y_pf, FLOOR_Z + 0.02))),
            bm_glass.verts.new(Vector((x1, y_pf, FLOOR_Z + 0.02))),
            bm_glass.verts.new(Vector((x1, y_pf, z_tr))),
            bm_glass.verts.new(Vector((x0, y_pf, z_tr))),
        ))
    # Interactive Doors #1 & #2: Double Hinged Glass Entry Doors!
    out_pf = Vector((0.0, -1.0, 0.0))
    build_hinged_glass_door(
        "pump_room_door_left",
        Vector((2.46, y_pf, 0.0)), Vector((3.43, y_pf, 0.0)),
        FLOOR_Z, z_tr, out_pf, swing_deg=-96.0,
    )
    build_hinged_glass_door(
        "pump_room_door_right",
        Vector((4.42, y_pf, 0.0)), Vector((3.45, y_pf, 0.0)),
        FLOOR_Z, z_tr, out_pf, swing_deg=+96.0,
    )

    # =========================================================================
    # 2. HYDRO-PUMP REAR `+Y` GLAZED SERVICE PARTITION (`Y = -4.15, X in [1.62, 5.24]`)
    #    Interactive Door #3: `pump_service_door` (`X in [2.72, 4.12]`, slides cleanly `-X`!)
    # =========================================================================
    y_pr = -4.15
    for xp in (1.62, 2.72, 4.12, 5.24):
        add_box(bm_frame, (xp, y_pr, 0.5 * (FLOOR_Z + PUMP_CEIL_Z)), (0.064, 0.088, PUMP_CEIL_Z - FLOOR_Z))
    add_box(bm_frame, (3.43, y_pr, z_tr + 0.032), (3.64, 0.088, 0.064))
    add_box(bm_frame, (3.43, y_pr, PUMP_CEIL_Z - 0.04), (3.64, 0.088, 0.08))
    for x0, x1, z0, z1 in (
        (1.65, 2.69, FLOOR_Z + 0.02, z_tr),
        (4.15, 5.21, FLOOR_Z + 0.02, z_tr),
        (1.65, 5.21, z_tr + 0.06, PUMP_CEIL_Z - 0.06),
    ):
        bm_glass.faces.new((
            bm_glass.verts.new(Vector((x0, y_pr, z0))),
            bm_glass.verts.new(Vector((x1, y_pr, z0))),
            bm_glass.verts.new(Vector((x1, y_pr, z1))),
            bm_glass.verts.new(Vector((x0, y_pr, z1))),
        ))
    build_sliding_glass_door(
        "pump_service_door",
        Vector((2.72, y_pr, 0.0)), Vector((4.12, y_pr, 0.0)),
        FLOOR_Z, z_tr, Vector((0.0, 1.0, 0.0)), Vector((-1.05, 0.0, 0.0)),
    )

    # =========================================================================
    # 3. INTERNAL CONNECTING ARCH CLIMATE-ZONE GLAZED DIVIDER (`X = +1.35, Y in [0.50, 6.00]`)
    #    Interactive Door #4: `climate_bridge_door` (`Y in [2.40, 4.10]`, width 1.70 m, slides `+Y`!)
    # =========================================================================
    z_btr = FLOOR_Z + DOOR_H_BRIDGE
    b_ys = [0.50, 2.40, 4.10, 6.00]
    b_tops = []
    for yv in b_ys:
        h_up = ray_z(bvh, BRIDGE_X, yv, 1.80, 1.0, 4.5)
        b_tops.append(min(4.02, h_up - 0.02) if (h_up is not None and h_up > 2.6) else 3.92)
    for yv, zt in zip(b_ys, b_tops):
        add_box(bm_frame, (BRIDGE_X, yv, 0.5 * (FLOOR_Z + zt)), (0.088, 0.068, zt - FLOOR_Z))
    add_box(bm_frame, (BRIDGE_X, 3.25, z_btr + 0.032), (0.088, 5.56, 0.064))
    add_box(bm_frame, (BRIDGE_X, 3.25, min(b_tops) - 0.02), (0.088, 5.56, 0.072))
    # Fixed glass panels flanking the climate_bridge_door + transom overhead
    for y0, y1, z0, z1 in (
        (0.54, 2.36, FLOOR_Z + 0.02, z_btr),
        (4.14, 5.96, FLOOR_Z + 0.02, z_btr),
        (0.54, 5.96, z_btr + 0.06, min(b_tops) - 0.04),
    ):
        bm_glass.faces.new((
            bm_glass.verts.new(Vector((BRIDGE_X, y0, z0))),
            bm_glass.verts.new(Vector((BRIDGE_X, y1, z0))),
            bm_glass.verts.new(Vector((BRIDGE_X, y1, z1))),
            bm_glass.verts.new(Vector((BRIDGE_X, y0, z1))),
        ))
    build_sliding_glass_door(
        "climate_bridge_door",
        Vector((BRIDGE_X, BRIDGE_DOOR_Y0, 0.0)), Vector((BRIDGE_X, BRIDGE_DOOR_Y1, 0.0)),
        FLOOR_Z, z_btr, Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.56, 0.0)),
    )

    for bm in (bm_frame, bm_glass, bm_steel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("portal_glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("portal_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("door_threshold_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 7: Seamless Paved Floor, Front Apron Ramp, Illuminated Hydroponic Beds & Lush Crops
# ---------------------------------------------------------------------------
def build_floors_beds_and_crops(mats):
    """Build seamless paved floor (`FLOOR_Z = 0.140 m` + flush front arrival ramp from `Z=0.000` at `Y=-13.54`),
    sculpted cream-stone raised hydroponic beds with continuous under-bed warm amber LED toe-kicks,
    dark 2K `farm_soil` growing substrate, and dense sculpted rows of leafy greens, red-leaf crops,
    and tall staked fruiting tomato trellises across BOTH domes!
    """
    bm_pave = bmesh.new()
    bm_beds = bmesh.new()
    bm_soil = bmesh.new()
    bm_bled = bmesh.new()
    bm_gl = bmesh.new()   # light vibrant green hydroponic rosettes
    bm_gd = bmesh.new()   # deep green romaine / tomato vine foliage
    bm_gr = bmesh.new()   # crimson red-leaf hydroponic greens
    bm_tom = bmesh.new()  # ripe glossy red-orange vine tomatoes
    bm_st = bmesh.new()   # oak/bamboo trellis stakes & support wires

    # 1. Seamless Continuous Curved Kidney-Elliptical Paved Greenhouse Floor (`FLOOR_Z = 0.140 m`)
    #    Smooth curved perimeter matching clean.png's organic sculpted ground pad!
    floor_poly = [
        (-12.60, -8.50), (-11.10, -9.85), (-8.40, -10.65), (-4.60, -11.05), (0.00, -11.18),
        ( 4.40, -10.85), ( 7.80, -9.95), ( 9.55, -8.70), (10.70, -6.40),
        (11.95, -3.40), (13.05,  0.20), (13.30,  4.25), (12.65,  8.40),
        (10.35, 11.75), ( 6.20, 13.30), ( 2.20, 12.60), (-0.80, 11.40),
        (-4.50, 12.85), (-8.80, 11.90), (-11.80,  8.60), (-13.10,  4.20),
        (-13.25,  0.40), (-13.00, -4.40),
    ]
    floor_slab(bm_pave, floor_poly, FLOOR_Z, 0.000)

    # Flush ADA-gentle paved arrival apron ramp bridging `Y = -13.54` (`Z = 0.000` EXACT!) seamlessly into
    # the curved front terrace edge (`Y ~ -11.10`, `Z = 0.140 m`) across the entire front approach `X in [-8.2, +7.6]`!
    apron_n = 17
    front_arc, back_top, back_bot = [], [], []
    for k in range(apron_n):
        u = -1.0 + 2.0 * k / (apron_n - 1)
        x = -0.30 + 7.90 * u
        y_f = -13.540 + 2.45 * (u * u)   # center hits Y = -13.540 EXACT!
        y_b = -11.10 + 0.95 * (u * u)
        front_arc.append(bm_pave.verts.new((x, y_f, 0.000)))
        back_top.append(bm_pave.verts.new((x, y_b, FLOOR_Z)))
        back_bot.append(bm_pave.verts.new((x, y_b, 0.000)))
    for i in range(apron_n - 1):
        bm_pave.faces.new((front_arc[i], front_arc[i + 1], back_top[i + 1], back_top[i]))
        bm_pave.faces.new((front_arc[i + 1], front_arc[i], back_bot[i], back_bot[i + 1]))
        bm_pave.faces.new((back_bot[i], back_top[i], back_top[i + 1], back_bot[i + 1]))
    bm_pave.faces.new((front_arc[0], back_top[0], back_bot[0]))
    bm_pave.faces.new((front_arc[-1], back_bot[-1], back_top[-1]))

    # 2. Illuminated Raised Cream-Stone Hydroponic Planter Beds + Dark Soil + Lush 3D Crops!
    rng = np.random.default_rng(20261215)

    def add_leaf_rosette(bm_target, cx: float, cy: float, z0: float, radius: float, height: float, n_leaves: int = 5):
        """Lush organic domed leafy lettuce / herb crown (compact domed center heart + curled outer leaves)."""
        base_phase = float(rng.uniform(0.0, math.tau))
        # Compact 5-vert organic inner lettuce heart mound (4 tris!)
        r_h = radius * 0.36
        v_top = bm_target.verts.new((cx, cy, z0 + height * 0.72))
        ring_h = [
            bm_target.verts.new((cx + r_h * math.cos(base_phase + math.tau * k / 4.0),
                                 cy + r_h * math.sin(base_phase + math.tau * k / 4.0), z0 + height * 0.14))
            for k in range(4)
        ]
        for k in range(4):
            bm_target.faces.new((v_top, ring_h[k], ring_h[(k + 1) % 4]))
        # Curled surrounding organic outer leaf blades
        for k in range(n_leaves):
            a = base_phase + math.tau * k / n_leaves + float(rng.uniform(-0.15, 0.15))
            ca, sa = math.cos(a), math.sin(a)
            px, py = -sa, ca
            r_l = radius * float(rng.uniform(0.88, 1.12))
            h_l = height * float(rng.uniform(0.80, 1.12))
            w_l = radius * 0.42
            v_root = bm_target.verts.new((cx + ca * r_l * 0.14, cy + sa * r_l * 0.14, z0))
            v_l = bm_target.verts.new((cx + ca * r_l * 0.62 + px * w_l, cy + sa * r_l * 0.62 + py * w_l, z0 + h_l * 0.85))
            v_r = bm_target.verts.new((cx + ca * r_l * 0.62 - px * w_l, cy + sa * r_l * 0.62 - py * w_l, z0 + h_l * 0.85))
            v_tip = bm_target.verts.new((cx + ca * r_l, cy + sa * r_l, z0 + h_l * 0.44))
            bm_target.faces.new((v_root, v_l, v_tip, v_r))

    def add_tomato_vine_column(x: float, y: float, z0: float, height: float):
        """Tall staked fruiting tomato vine column with wooden stake, layered green foliage & ripe red tomatoes!"""
        # Vertical wooden stake
        add_cylinder(bm_st, (x, y, z0 + 0.5 * height), 0.022, 0.018, height, segs=5)
        # 4 vertical foliage & fruiting tomato tiers up the vine (budget-clean icosphere fruit!)
        for tier in range(4):
            zt = z0 + 0.34 + tier * ((height - 0.44) / 3.4)
            add_leaf_rosette(bm_gd, x, y, zt, radius=0.36, height=0.22, n_leaves=4)
            for _ in range(2):
                ang = float(rng.uniform(0.0, math.tau))
                rt = float(rng.uniform(0.15, 0.27))
                tx = x + rt * math.cos(ang)
                ty = y + rt * math.sin(ang)
                tz = zt - float(rng.uniform(0.02, 0.11))
                sr = float(rng.uniform(0.062, 0.082))
                res = bmesh.ops.create_icosphere(bm_tom, subdivisions=1, radius=sr)
                bmesh.ops.transform(
                    bm_tom,
                    matrix=Matrix.Translation((tx, ty, tz)) @ Matrix.Diagonal((1.0, 1.0, 0.90, 1.0)),
                    verts=res["verts"],
                )

    for bname, x0, x1, y0, y1, kind in HYDROPONIC_BEDS:
        # Recessed dark plinth toe-kick (`Z = 0.14..0.22`) + glowing amber under-bed LED perimeter strip!
        outer_xy = rounded_rect_xy(x0, x1, y0, y1, r=0.26, segs_corner=3)
        kick_xy = rounded_rect_xy(x0 + 0.07, x1 - 0.07, y0 + 0.07, y1 - 0.07, r=0.20, segs_corner=3)
        inner_xy = rounded_rect_xy(x0 + 0.13, x1 - 0.13, y0 + 0.13, y1 - 0.13, r=0.16, segs_corner=3)

        # Lower toe-kick base + warm amber glowing LED ring hugging the bottom reveal (signature of clean.png!)
        floor_slab(bm_beds, kick_xy, FLOOR_Z + 0.09, FLOOR_Z)
        led_pts = [Vector((px, py, FLOOR_Z + 0.045)) for px, py in rounded_rect_xy(x0 + 0.03, x1 - 0.03, y0 + 0.03, y1 - 0.03, r=0.23, segs_corner=2)]
        l_secs = []
        n_lp = len(led_pts)
        for li in range(n_lp):
            p = led_pts[li]
            t = (led_pts[(li + 1) % n_lp] - led_pts[(li - 1) % n_lp]).normalized()
            no = t.cross(Z_AXIS).normalized()
            l_secs.append([
                p - no * 0.018 - Z_AXIS * 0.018,
                p + no * 0.018 - Z_AXIS * 0.018,
                p + no * 0.018 + Z_AXIS * 0.018,
                p - no * 0.018 + Z_AXIS * 0.018,
            ])
        sj.sweep(bm_bled, l_secs, loop=True, closed=True)

        # Main cream-stone planter trough body (`Z = 0.22..0.72 m`) with crisp top rim lip
        floor_slab(bm_beds, outer_xy, BED_TOP_Z, FLOOR_Z + 0.08)
        # Rich dark 2K soil substrate slab flush inside planter top rim (`Z = SOIL_Z = 0.66 m`, raised slightly above rim recess!)
        floor_slab(bm_soil, inner_xy, BED_TOP_Z + 0.012, BED_TOP_Z - 0.04)

        # Populate lush sculpted 3D hydroponic crops along clean longitudinal rows!
        if kind == "tomato":
            # Tall horizontal trellis frame rails + 2 staggered rows of staked fruiting tomato columns!
            top_h = 1.92
            for rx_off in (x0 + 0.55, x1 - 0.55):
                add_tube_segment(bm_st, Vector((rx_off, y0 + 0.35, BED_TOP_Z + top_h)), Vector((rx_off, y1 - 0.35, BED_TOP_Z + top_h)), 0.020, segs=5)
                add_tube_segment(bm_st, Vector((rx_off, y0 + 0.35, BED_TOP_Z + 0.95)), Vector((rx_off, y1 - 0.35, BED_TOP_Z + 0.95)), 0.015, segs=4)
                n_plants = max(3, int(round((y1 - y0 - 0.6) / 0.88)))
                for yp in np.linspace(y0 + 0.48, y1 - 0.48, n_plants):
                    add_tomato_vine_column(rx_off, float(yp), BED_TOP_Z + 0.01, top_h)
        else:
            # Dense manicured hydroponic lettuce, herb & red-leaf chard rows (matching clean.png!)
            nx_r = max(2, int(round((x1 - x0 - 0.35) / 0.62)))
            ny_r = max(3, int(round((y1 - y0 - 0.35) / 0.62)))
            xs_c = np.linspace(x0 + 0.36, x1 - 0.36, nx_r)
            ys_c = np.linspace(y0 + 0.36, y1 - 0.36, ny_r)
            for ix_c, xc in enumerate(xs_c):
                for iy_c, yc in enumerate(ys_c):
                    # Alternate lush bands of bright greens, deep greens & crimson red-leaf beds!
                    if kind == "red_greens" and (iy_c % 3 == 1 or (ix_c == nx_r - 1 and iy_c % 2 == 0)):
                        bm_t = bm_gr
                    elif (ix_c + iy_c) % 3 == 0:
                        bm_t = bm_gd
                    else:
                        bm_t = bm_gl
                    add_leaf_rosette(
                        bm_t,
                        float(xc + rng.uniform(-0.06, 0.06)),
                        float(yc + rng.uniform(-0.06, 0.06)),
                        BED_TOP_Z + 0.015,
                        radius=0.27, height=0.24, n_leaves=5,
                    )

    for bm in (bm_pave, bm_beds, bm_soil, bm_bled, bm_gl, bm_gd, bm_gr, bm_tom, bm_st):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    o_tom = hst.link_mesh("tomato_fruits_red", bm_tom, mats["tomato_fruit"], smooth=True, sharp_deg=45.0, uv_scale=1.0)
    o_tom["detail"] = 2

    return [
        hst.link_mesh("greenhouse_floor_paving", bm_pave, mats["paving"], smooth=False, uv_scale=0.45),
        hst.link_mesh("raised_hydro_beds", bm_beds, mats["planter_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("hydro_soil_substrate", bm_soil, mats["soil"], smooth=False, uv_scale=0.65),
        hst.link_mesh("hydro_bed_leds", bm_bled, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("hydro_crops_light_green", bm_gl, mats["crop_green_light"], smooth=True, sharp_deg=55.0, uv_scale=1.0),
        hst.link_mesh("hydro_crops_deep_green", bm_gd, mats["crop_green_deep"], smooth=True, sharp_deg=55.0, uv_scale=1.0),
        hst.link_mesh("hydro_crops_red_leaf", bm_gr, mats["crop_red_leaf"], smooth=True, sharp_deg=55.0, uv_scale=1.0),
        o_tom,
        hst.link_mesh("tomato_trellis_stakes", bm_st, mats["oak"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 8: Walkable Collision (`collision.json`) & `walk_spec.json` (`instances: [0, 1, 2, 3]`)
# ---------------------------------------------------------------------------
def export_walkable_collision(shell_obj, out_dir: Path):
    walk_tris, wall_tris = [], []

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None, z_max_filter=None, z_min_filter=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            if z_max_filter is not None and min(p.z for p in pts) > z_max_filter:
                continue
            if z_min_filter is not None and max(p.z for p in pts) < z_min_filter:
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

    # 1. Walkable horizontal paving & front sloped arrival apron
    pave = bpy.data.objects.get("greenhouse_floor_paving")
    if pave:
        add_mesh_tris(pave, walk_tris, nz_min=0.75)

    # 2. Wall collision: glazing walls, portal glass, raised hydroponic beds, teal partition walls,
    #    external stainless tanks & interior bioreactors/console, plus decimated lower ceramic shell!
    for name in (
        "architectural_glass", "portal_glass", "raised_hydro_beds",
        "teal_arch_inlay", "climate_duct_bridge_and_tanks",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.55, z_max_filter=2.80, z_min_filter=FLOOR_Z + 0.15)

    # Decimated lower ceramic shell vertical walls (Z in [0.25 .. 2.85 m], omitting upper arches/domes!)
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
    add_mesh_tris(dup, wall_tris, nz_max=0.60, z_max_filter=2.85, z_min_filter=0.24)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    fz = FLOOR_Z
    # Route 1: Front street arrival -> Main `-X` Vaulted Nave central aisle -> through opened
    #          `climate_bridge_door` -> Dome 2 nested botanical promenade loop -> back out!
    #          Every adjacent waypoint pair is strictly <= 3.5 m!
    route_twin_domes = [
        [ 0.00, -10.75, fz],    # Open front paved arrival plaza (100% clear of all 4 street approaches!)
        [-2.55,  -9.60, fz],    # Center of Main Nave arched portal entrance
        [-2.55,  -6.80, fz],    # Main Nave aisle alongside illuminated greens & fruiting tomatoes
        [-2.55,  -3.60, fz],    # Mid-South Nave
        [-2.55,  -0.40, fz],    # Center Nave
        [-2.55,   2.80, fz],    # Connecting Arch junction
        [-0.30,   3.25, fz],    # Approach dead-center to `climate_bridge_door`!
        [ 1.35,   3.25, fz],    # Straight through opened `climate_bridge_door`!
        [ 3.60,   3.25, fz],    # Inside Nested Dome 2 (west promenade)
        [ 4.20,   1.45, fz],    # Dome 2 South-West view overlooking panoramic front-east glass & beds
        [ 6.80,   1.45, fz],    # Dome 2 South aisle
        [ 9.65,   2.40, fz],    # Dome 2 East panoramic curved glass vista
        [ 9.65,   4.80, fz],    # Dome 2 North-East promenade
        [ 7.10,   5.65, fz],    # Dome 2 North aisle alongside rear tomato & green beds
        [ 4.20,   5.65, fz],    # Dome 2 North-West return
        [ 3.50,   3.25, fz],    # Re-align with `climate_bridge_door`
        [ 1.35,   3.25, fz],    # Back through `climate_bridge_door` into Dome 1
        [-0.60,   3.25, fz],    # Midpoint keeping every segment <= 3.5 m!
        [-2.55,   3.25, fz],    # Dome 1 North promenade
        [-2.55,   6.40, fz],    # Deep Dome 1 north aisle
        [-2.55,   9.00, fz],    # Rear glazed apse botanical overlook
        [-2.55,   6.00, fz],
        [-2.55,   2.80, fz],
        [-2.55,  -0.40, fz],
        [-2.55,  -3.60, fz],
        [-2.55,  -6.80, fz],
        [-2.55,  -9.60, fz],
        [ 0.00, -10.75, fz],
    ]

    # Route 2: Front street arrival -> Hydro-Pump Technical Room (through opened front double glass doors) ->
    #          inspect glowing control console & stainless bioreactors -> through opened `pump_service_door` ->
    #          central connecting corridor -> Main Nave -> back to front arrival plaza!
    route_hydro_circuit = [
        [ 0.00, -10.75, fz],    # Wide open front arrival plaza (well south of front ceramic pier!)
        [ 1.65, -10.75, fz],    # Sweeping cleanly south of front pier (`>= 0.85 m` clearance!)
        [ 3.15, -10.25, fz],    # Line up cleanly in front of Hydro-Pump double glass doors!
        [ 3.40,  -8.95, fz],    # Through opened Hydro-Pump double glass doors!
        [ 3.40,  -6.60, fz],    # Center of Hydro-Pump Technical Room (console on -X, bioreactors on +X!)
        [ 3.42,  -4.15, fz],    # Straight through opened `pump_service_door`!
        [ 3.40,  -2.90, fz],    # Central interior corridor north of pump room
        [ 0.50,  -2.80, fz],    # Connecting gallery into Dome 1 main nave
        [-2.55,  -2.80, fz],    # Join Main Nave central aisle
        [-2.55,  -6.20, fz],
        [-2.55,  -9.60, fz],
        [ 0.00, -10.75, fz],
    ]

    walk_spec = {
        "id": "nested_greenhouse",
        "instances": [0, 1, 2, 3],
        "routes": [
            {"name": "twin_dome_botanical_loop", "prepend_access": True, "points": route_twin_domes},
            {"name": "hydro_pump_technical_circuit", "prepend_access": True, "points": route_hydro_circuit},
        ],
        "door_checks": [
            {"name": "pump_room_door_left",  "from": [2.94, -10.15, fz], "to": [2.94, -7.75, fz]},
            {"name": "pump_room_door_right", "from": [3.94, -10.15, fz], "to": [3.94, -7.75, fz]},
            {"name": "pump_service_door",    "from": [3.42,  -5.45, fz], "to": [3.42, -2.95, fz]},
            {"name": "climate_bridge_door",  "from": [0.10,   3.25, fz], "to": [2.65,  3.25, fz]},
        ],
        "barriers": [
            {"name": "dome1_west_glass_wall",     "from": [-10.80,  0.00, fz], "to": [-14.20,  0.00, fz]},
            {"name": "dome1_rear_apse_glass",     "from": [ -2.55,  9.20, fz], "to": [ -2.55, 13.80, fz]},
            {"name": "dome2_east_glass_wall",     "from": [  9.80,  4.20, fz], "to": [ 14.20,  4.20, fz]},
            {"name": "climate_divider_south_glass", "from": [0.10,  1.45, fz], "to": [  2.65,  1.45, fz]},
            {"name": "pump_west_teal_wall",       "from": [ -0.20, -6.60, fz], "to": [  3.10, -6.60, fz]},
            {"name": "external_tanks_barrier",    "from": [  6.35, -9.80, fz], "to": [  6.35, -6.20, fz]},
            {"name": "hydro_bed_west_barrier",    "from": [ -2.55, -5.80, fz], "to": [ -5.80, -5.80, fz]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 9: Zero-Conflict UV1 Packing & Cycles OPTIX GI Lightmap Bake (GPU Lock!)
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
            island_margin=0.0012, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
        )
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")

        for shape, margin in [
            ("CONCAVE", 0.0022), ("CONCAVE", 0.0028),
            ("CONVEX", 0.0028), ("AABB", 0.0032), ("AABB", 0.0046),
        ]:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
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


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=112):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="d2-nested-greenhouse"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=80.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.11, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "ridge_vent_glass", "portal_glass"):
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

        print("BAKE 1/3: Cycles AO...", flush=True)
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="AO")
        ao_raw, bake_mask = read_bake(img_ao)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        print("BAKE 2/3: Cycles Sky Daylight GI...", flush=True)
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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.55)

        print("BAKE 3/3: Cycles Warm Greenhouse & Hydro-Pump GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val
        for bsdf, val in saved_metal:
            bsdf.inputs["Metallic"].default_value = min(1.0, val * 1.45)

        bake_lights = []
        for lname, loc, energy, radius in [
            ("_BL_NaveS",    (-3.20, -6.20, 4.20), 420, 1.10),
            ("_BL_NaveC",    (-3.20,  0.20, 5.10), 460, 1.25),
            ("_BL_NaveN",    (-3.20,  6.50, 4.60), 420, 1.10),
            ("_BL_Bridge",   ( 1.35,  3.25, 3.20), 340, 0.85),
            ("_BL_Dome2S",   ( 6.60,  0.80, 3.80), 400, 1.15),
            ("_BL_Dome2N",   ( 6.40,  5.80, 4.20), 440, 1.20),
            ("_BL_PumpRoom", ( 3.40, -6.60, 2.75), 480, 0.70),
            ("_BL_TankBay",  ( 6.80, -7.90, 2.25), 240, 0.65),
            ("_BL_CrestEye", ( 1.40, -3.90, 6.75), 320, 0.90),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.68, 0.30)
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
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.08)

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
    p.add_argument("--tripo", type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=112)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo source SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_greenhouse_materials(a.scans)

    shell, finish = build_greenhouse_ceramic_shell(mats)
    pv_objs, laminate = build_greenhouse_pv_laminate(shell, mats)
    arch_objs = build_teal_linings_and_leds(mats)
    vault_objs = build_vault_glazing_and_vents(shell, mats)
    hydro_objs = build_climate_ducts_and_hydro_core(mats)
    portal_objs, door_records = build_portals_and_doors(shell, mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    int_objs = build_floors_beds_and_crops(mats)

    # CRITICAL: keep Tripo_Carved_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, *arch_objs, *vault_objs, *hydro_objs, *portal_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "nested_greenhouse"
        print(f"  Part {o.name:30s}: {t:6d} tris", flush=True)
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    print(
        f"AAA nested_greenhouse: {len(all_objs)} parts, {total_tris:,} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"span={np.round(span, 4).tolist()}",
        flush=True,
    )

    if not (35000 <= total_tris <= 55000):
        raise ValueError(f"Architecture LOD0 budget must be in [35000, 55000], got {total_tris}")
    if abs(lo[2]) > 0.002:
        raise ValueError(f"Ground datum lo[2] must be 0.000, got {lo[2]:.4f}")
    if not (25.75 <= span[0] <= 28.47 and 25.74 <= span[1] <= 28.44 and 8.55 <= hi[2] <= 9.45):
        raise ValueError(f"Bounds out of +-5% contract: lo={lo}, hi={hi}, span={span}")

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
        "id": "nested_greenhouse",
        "kind": "greenhouse",
        "floors": 1,
        "backend": "Tripo H3.1-guided OpenVDB twin-dome botanical greenhouse + CAD ducts, hydro-pump core & CC0 prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], 0.0]],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": 4, "handle": 8},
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
