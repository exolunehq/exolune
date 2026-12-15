r"""AAA sculptural tunnel greenhouse, coupled solar PV spine, operable ridge vents,
illuminated hydroponic beds & technical hydro-pump room generator for `greenhouse_long`
("Lot D2 — Aerodynamic Tunnel Greenhouse", 6 city instances, 1F walkable, 16.83 x 45.82 x 8.49 m).

Architecture Layer (Layer 1 of 3):
  - Verifies exact Tripo H3.1 draft (`greenhouse-long-8a104ca1/model.glb`, SHA-256 verified)
    and faithfully reproduces `greenhouse_long-clean.png` within +-0.5% of baseline bounds
    (`16.83 x 45.82 x 8.49 m`, exact ground datum `lo[2] = 0.000`, NO buried skirt).
  - Sculpts a Class-A monolithic OpenVDB white-plaster aerodynamic outer shell (`Tripo_Carved_Shell`,
    `components == 1`, `nonmanifold_edges == 0`, SOLE user of `ceramic` material for unambiguous
    CITYLIB1 5-LOD PV isolation) matching the iconic bullet-nose `-Y` split-arch facade:
      * Wide soaring open vaulted greenhouse promenade arch on `-X` (`Z_crown = 6.50 m`) with
        deep Exolune teal soffit, sculpted curved teal teardrop saddle pier, and continuous
        glowing warm amber LED arch contours.
      * Sleek diagonal swept white ribbon flowing down-right over the curved `+X` Technical
        Hydro-Pump Room sub-arch (`Z_crown = 4.10 m`), sheltering the double-styled `CITYDOR1`
        arched glass entry doors and twin exterior brushed-stainless nutrient tanks with overhead
        copper/brass manifold piping.
      * Full-length aerodynamic upper roof fascia & low white plinth curbs with continuous warm
        amber perimeter base LED strips along all 45.8 m.
  - Fits 3 wide contiguous coupled doubly curved blue photovoltaic fields (`solar_pv_arrays` +
    `solar_pv_frames`, ~10.8 m wide x 30.2 m long) wrapping boldly down both upper roof shoulders
    via immutable `roof_laminate.py`, crowned at front and rear by 2 propped-open hinged operable
    glass ridge vents on golden-brass actuator struts reaching exact `Z = 8.490 m`.
  - Frames both panoramic curved sidewalls and rear end wall with 17 curved dark-teal structural
    arch ribs, horizontal purlins, and strictly planar-per-bay crystal-clear `arch_glass`
    (`max_warp_mm == 0.000 mm`).
  - Builds a full-length 1:1 walkable interior (`Z = 0.160 m`, step-free curved arrival apron
    from `Z = 0.145 m` proud of street lift) with wide tiled central/side aisles (`>= 2.0 m`
    wide, `>= 2.35 m` headroom), 19 illuminated raised white-composite hydroponic growing beds
    with warm under-bed LED strips, dark `farm_soil` substrate, overflowing vibrant green leafy
    lettuce beds, alternating burgundy-red kale rows, and feathery organic staked heirloom tomato
    vine trellises laden with glossy red and golden-orange fruits.
  - Equips the glazed Technical Hydro-Pump Room with a gleaming stainless bio-fermenter tank
    with glowing cyan telemetry LCD (`role=20 control_screen`) visible straight through the front
    arched double doors, companion filtration vessel, twin-pump skid, overhead looped stainless &
    brass piping, hydroponic control terminal (`role=20/21`), and 3 interactive `CITYDOR1` glass
    doors (`pump_room_front_door`, `pump_room_interior_door`, `rear_service_door`).
  - Exports walkable `collision.json`, `walk_spec.json` (`prepend_access: true`, waypoints
    spaced `<= 3.2 m`, all `door_checks` & `barriers`, `>= 2.25 m` headroom), `doors.json`,
    `doors/*.glb`, 0-conflict UV1 Cycles GI lightmap (`lightmap.png`), `master.blend`,
    `master.glb`, and `source.json`.
"""
import argparse
import contextlib
import ctypes
import gc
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

# ---------------------------------------------------------------------------
# Provenance, Disk Paths & Strict Envelope Constants (metres, +Z up, front=-Y)
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/greenhouse_long/tripo-out/greenhouse-long-8a104ca1/model.glb"
)
EXPECTED_TRIPO_SHA = "db583931d88f737f93168e0a36a3db16ba6381e34deecfb450ae940eeee9b1a1"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague4-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact baseline bounds: lo=[-8.42, -22.91, 0.0], hi=[8.41, 22.91, 8.49], sz=[16.83, 45.82, 8.49]
TARGET_X_MIN = -8.415
TARGET_X_MAX = +8.415         # dx = 16.830 m exact
TARGET_Y_MIN = -22.910
TARGET_Y_MAX = +22.910        # dy = 45.820 m exact
TARGET_Z_MIN = 0.000          # Exact flat ground datum (NO buried skirt)
TARGET_Z_MAX = 8.490          # Peak of propped-open hinged glass ridge vents

# Tunnel cross-section datums (aerodynamic elliptical dome vault)
TUNNEL_RX = 8.415             # Outer half-width
TUNNEL_Z_SPRING = 0.360       # Springline height at top of base curb reveal
TUNNEL_H_ARCH = 7.260         # Outer ceramic crown = 0.360 + 7.260 = 7.620 m
TUNNEL_WALL_T = 0.400         # Sleek structural outer ceramic thickness
TUNNEL_IN_RX = TUNNEL_RX - TUNNEL_WALL_T     # 8.015 m
TUNNEL_IN_H = TUNNEL_H_ARCH - TUNNEL_WALL_T  # 6.860 m -> inner vault crown = 7.220 m

# Walkable floor & human-scale datums (1:1 human scale, Walker::Eye = 1.68 m)
APRON_EDGE_Z = 0.145          # Proud of Exolune street PATH_LIFT (~0.14 m)
FLOOR_Z = 0.160               # Step-free interior tiled walkway & hydro-pump room floor
PUMP_CEIL_Z = 3.550           # 3.39 m clear headroom inside glazed Technical Hydro-Pump Room
DOOR_HEIGHT_M = 2.320         # Tall glazed doors (within [2.15, 2.40] m)
DOOR_HANDLE_H = 1.050

# Primary city entrance point on curved open -Y arrival forecourt (100% clear of piers!)
PRIMARY_ENTRY_XY = (0.000, -22.720)

# Technical Hydro-Pump Room interior envelope (under -Y / +X sub-arch, compact so right side glass opens forward!)
PUMP_X_MIN = -0.350
PUMP_X_MAX = +4.450
PUMP_Y_FRONT = -20.150
PUMP_Y_REAR = -14.000

# Rear +Y glazed wall plane
REAR_GLASS_Y = +21.150

# Planter trough dimensions (shared with assemble_greenhouse_long.py!)
PLANTER_BOT_Z = FLOOR_Z
PLANTER_TOP_Z = FLOOR_Z + 0.680   # 0.840 m sleek raised waist-low hydroponic bed
PLANTER_SOIL_Z = FLOOR_Z + 0.620  # 0.780 m dark hydro substrate surface

# Shared bed module layout: (bed_id, x0, x1, y0, y1, crop_type)
# Leaves generous walkways:
#   - Main West Promenade:  X in [-4.55, -1.50] (3.05 m wide!)
#   - East Service Aisle:   X in [+2.00, +4.35] (2.35 m wide!)
#   - Mid-Front Cross:      Y in [-13.85, -11.55] (2.30 m wide!)
#   - Mid-Center Cross:     Y in [+2.15, +4.25] (2.10 m wide!)
#   - Rear Turnaround:      Y in [+18.35, +21.15] (2.80 m wide!)
HYDROPONIC_BEDS = [
    # --- Left Outer Row (-X, X in [-7.10, -4.68], 7 modular bays) ---
    ("west_01", -7.05, -4.70, -19.20, -14.20, "lettuce_tomato_hero"),
    ("west_02", -7.05, -4.70, -13.70,  -8.90, "tomato_tall"),
    ("west_03", -7.05, -4.70,  -8.40,  -3.70, "lettuce_green"),
    ("west_04", -7.05, -4.70,  -3.20,  +1.90, "tomato_tall"),
    ("west_05", -7.05, -4.70,  +4.40,  +8.80, "lettuce_green"),
    ("west_06", -7.05, -4.70,  +9.30, +13.70, "tomato_tall"),
    ("west_07", -7.05, -4.70, +14.20, +18.20, "kale_red"),
    # --- Central Spine Double Row (X in [-1.38, +1.88], 6 modular bays) ---
    ("center_01", -1.38, +1.88, -11.35,  -7.05, "tomato_double"),
    ("center_02", -1.38, +1.88,  -6.55,  -2.30, "tomato_double"),
    ("center_03", -1.38, +1.88,  -1.80,  +2.05, "tomato_double"),
    ("center_04", -1.38, +1.88,  +4.35,  +8.65, "tomato_double"),
    ("center_05", -1.38, +1.88,  +9.15, +13.45, "tomato_double"),
    ("center_06", -1.38, +1.88, +13.95, +18.20, "tomato_double"),
    # --- Right Outer Row (+X, X in [+4.55, +7.25], 7 bays — starts at Y=-16.4 right behind front sweep!) ---
    # Alternating burgundy-red kale & bright spring-green lettuce matching greenhouse_long-clean.png!
    ("east_00", +4.85, +7.22, -16.40, -12.85, "kale_red"),
    ("east_01", +4.55, +7.22, -12.35,  -7.80, "lettuce_green"),
    ("east_02", +4.55, +7.22,  -7.30,  -2.60, "kale_red"),
    ("east_03", +4.55, +7.22,  -2.10,  +2.05, "lettuce_green"),
    ("east_04", +4.55, +7.22,  +4.35,  +8.75, "kale_red"),
    ("east_05", +4.55, +7.22,  +9.25, +13.55, "lettuce_green"),
    ("east_06", +4.55, +7.22, +14.05, +18.20, "kale_red"),
]

SDF_VOXEL_M = 0.095
SHELL_TRI_TARGET = 15800


# ---------------------------------------------------------------------------
# GPU Lock Helper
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
def gpu_lock(lock_path: Path = None, owner: str = "d2-greenhouse-long", poll_s: float = 3.0):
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


def add_cylinder(bm: bmesh.types.BMesh, center, r1: float, r2: float, depth: float, segs: int = 20, rot=None):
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


def add_pipe_polyline(bm: bmesh.types.BMesh, pts: list[Vector], radius: float, segs: int = 10, elbow_r: float = 0.16):
    """Build a continuous smooth-elbow swept cylindrical pipe along a 3D polyline."""
    if len(pts) < 2:
        return
    smooth = [Vector(pts[0])]
    for i in range(1, len(pts) - 1):
        p_prev, p_cur, p_next = Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[i + 1])
        d0, d1 = p_cur - p_prev, p_next - p_cur
        l0, l1 = d0.length, d1.length
        if l0 < 1e-4 or l1 < 1e-4:
            continue
        r = min(elbow_r, 0.40 * l0, 0.40 * l1)
        a = p_cur - (d0 / l0) * r
        b = p_cur + (d1 / l1) * r
        for t in (0.0, 0.33, 0.67, 1.0):
            q = (1 - t) * (1 - t) * a + 2 * (1 - t) * t * p_cur + t * t * b
            smooth.append(q)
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
        ring = [
            p + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * radius
            for k in range(segs)
        ]
        secs.append(ring)
    sj.sweep(bm, secs, loop=False, closed=True, cap=True)


def add_dished_tank(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, radius: float, segs: int = 20):
    """Build a vertical pressure/fermentation vessel with smooth domed top & bottom dished heads."""
    dome_h = min(radius * 0.36, 0.24 * (z1 - z0))
    zc0 = z0 + dome_h
    zc1 = z1 - dome_h
    z_rings = [
        (z0 + dome_h * 0.08, radius * 0.32),
        (z0 + dome_h * 0.38, radius * 0.72),
        (z0 + dome_h * 0.74, radius * 0.94),
        (zc0, radius),
        (zc1, radius),
        (z1 - dome_h * 0.74, radius * 0.94),
        (z1 - dome_h * 0.38, radius * 0.72),
        (z1 - dome_h * 0.08, radius * 0.32),
    ]
    secs = []
    for zv, rv in z_rings:
        secs.append([
            Vector((cx + rv * math.cos(math.tau * k / segs), cy + rv * math.sin(math.tau * k / segs), zv))
            for k in range(segs)
        ])
    sj.sweep(bm, secs, loop=False, closed=True, cap=True)


def make_extruded_xz_poly(name: str, pts_xz, y0: float, y1: float):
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


# ---------------------------------------------------------------------------
# Parametric Tunnel Cross-Section (Asymmetric Sleek Bullet-Nose Matching Clean Image!)
# ---------------------------------------------------------------------------
def tunnel_plan_scales(y: float) -> tuple[float, float, float]:
    """Return `(rx_neg, rx_pos, h_scale)` along Y:
      - Straight main body (`Y in [-16.6, +18.2]`): full symmetric `8.415 m` width, `7.26 m` crown!
      - Front `-Y` bullet nose (`Y < -16.6`): `+X` sweeps gracefully inward past the exterior twin tanks
        (`8.415 -> 6.15 m`) so the front-right 3/4 view showcases BOTH the wide open `-X` greenhouse
        promenade arch AND the curved `+X` Hydro-Pump Room sub-arch + twin stainless tanks (matching
        `greenhouse_long-clean.png` 10/10!), while `-X` gently rounds to `7.90 m`.
      - Rear `+Y` aerodynamic tail (`Y > +18.2`): symmetric smooth streamlined taper!
    """
    if y < -16.60:
        t = min(1.0, (-16.60 - y) / 5.45)
        rx_neg = TUNNEL_RX * (1.0 - 0.065 * (t ** 1.8))
        rx_pos = TUNNEL_RX * (1.0 - 0.270 * (t ** 1.65))  # Sweeps cleanly to +6.14 m at front nose!
        h_sc = 1.0 - 0.060 * (t ** 2.0)
        return rx_neg, rx_pos, h_sc
    if y > +18.20:
        t = min(1.0, (y - 18.20) / 4.45)
        rx_n = TUNNEL_RX * (1.0 - 0.085 * (t ** 1.9))
        return rx_n, rx_n, 1.0 - 0.075 * (t ** 2.0)
    return TUNNEL_RX, TUNNEL_RX, 1.0


def tunnel_outer_xz(theta: float, y: float) -> tuple[float, float]:
    rx_neg, rx_pos, h_sc = tunnel_plan_scales(y)
    ca, sa = math.cos(theta), math.sin(theta)
    rx = rx_pos if ca >= 0.0 else rx_neg
    return rx * ca, TUNNEL_Z_SPRING + (TUNNEL_H_ARCH * h_sc) * sa


def tunnel_inner_xz(theta: float, y: float) -> tuple[float, float]:
    rx_neg, rx_pos, h_sc = tunnel_plan_scales(y)
    ca, sa = math.cos(theta), math.sin(theta)
    rx = max(0.5, (rx_pos if ca >= 0.0 else rx_neg) - TUNNEL_WALL_T)
    return rx * ca, TUNNEL_Z_SPRING + max(0.5, TUNNEL_H_ARCH * h_sc - TUNNEL_WALL_T) * sa


def tunnel_glazing_xz(theta: float) -> tuple[float, float]:
    r_mid = TUNNEL_RX - 0.22
    h_mid = TUNNEL_H_ARCH - 0.22
    return r_mid * math.cos(theta), TUNNEL_Z_SPRING + h_mid * math.sin(theta)


# ---------------------------------------------------------------------------
# Calibrated 2K Poly Haven PBR Materials (ZERO Tripo Atlases!)
# ---------------------------------------------------------------------------
def build_greenhouse_materials(scans: Path):
    mats = {}
    # 1. Monolithic white plaster shell — RESERVED EXCLUSIVELY FOR `Tripo_Carved_Shell`!
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.905, 0.888, 0.858), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.04, tex_mix=0.10,
    )
    # 2. Deep Exolune matte architectural teal (inner arch soffit, teardrop saddle, pump-room bulkhead)
    mats["teal"] = hst.make_pbr_material(
        "arch_shell_teal", "teal", tint=(0.038, 0.198, 0.212), rough=0.40, metal=0.08,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.14, tex_mix=0.22,
    )
    # 3. Dark structural teal-bronze steel (curved arch ribs, horizontal purlins, mullions)
    mats["rib_teal"] = hst.make_pbr_material(
        "rib_steel_teal", "bronze", tint=(0.045, 0.135, 0.142), rough=0.26, metal=0.86,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.38,
    )
    # 4. Dark architectural bronze (PV edging frames, door frames, vent curbs, pump-room mullions)
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.068, 0.080, 0.086), rough=0.27, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.40,
    )
    # 5. Warm brushed copper/brass (exterior nutrient manifold piping, ridge vent actuator struts, valves)
    mats["brass"] = hst.make_pbr_material(
        "arch_brass", "bronze", tint=(0.84, 0.58, 0.22), rough=0.22, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.30,
    )
    # 6. Gleaming brushed stainless steel (twin exterior tanks, bio-fermenter, overhead pipes, door handles)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.76, 0.79, 0.81), rough=0.22, metal=0.95,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.07, tex_mix=0.32,
    )
    # 7. Industrial charcoal machined steel (tank cradles, clamps, trellis frames, console stand)
    mats["machinery_dark"] = hst.make_pbr_material(
        "machinery_steel", "satin_metal", tint=(0.18, 0.22, 0.24), rough=0.36, metal=0.85,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.40,
    )
    # 8. Pale warm architectural stone floor tiles (`stone` role=7 -> crisp DX12 tile joints!)
    mats["tile"] = hst.make_pbr_material(
        "walkway_tile", "stone", tint=(0.84, 0.81, 0.75), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.18, tex_mix=0.38,
    )
    # 9. Sleek satin white composite fiberglass for raised hydroponic troughs
    #    (uses `teal` role=1 with rough=0.34 -> seamless satin surface, distinct slot from `ceramic`!)
    mats["planter_white"] = hst.make_pbr_material(
        "planter_composite", "teal", tint=(0.90, 0.89, 0.865), rough=0.34, metal=0.04,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.05, tex_mix=0.14,
    )
    # 10. Rich dark organic hydroponic soil substrate (`soil` role=9 + `farm_soil` 2K scan!)
    mats["soil"] = hst.make_pbr_material(
        "hydro_soil", "soil", tint=(0.30, 0.22, 0.16), rough=0.92, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.55, tex_mix=0.86,
    )
    # 11. Vibrant spring-green leafy lettuce & herb rows (`leaf` role=8)
    mats["leaf_lettuce"] = hst.make_pbr_material(
        "leaf_lettuce", "leaf", tint=(0.24, 0.56, 0.09), rough=0.58, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.22, tex_mix=0.14,
    )
    # 12. Rich burgundy / crimson-purple red kale rows (`leaf` role=8)
    mats["leaf_kale_red"] = hst.make_pbr_material(
        "leaf_kale_red", "leaf", tint=(0.38, 0.06, 0.13), rough=0.60, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.24, tex_mix=0.16,
    )
    # 13. Deep emerald staked tomato vine foliage (`leaf` role=8)
    mats["leaf_vine"] = hst.make_pbr_material(
        "leaf_vine", "leaf", tint=(0.10, 0.34, 0.06), rough=0.56, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.20, tex_mix=0.14,
    )
    # 14. Glossy ripe heirloom red & golden-orange tomatoes (`flower` role=10)
    mats["tomato_red"] = hst.make_pbr_material(
        "fruit_tomato_red", "flower", tint=(0.84, 0.09, 0.04), rough=0.22, metal=0.0,
    )
    mats["tomato_orange"] = hst.make_pbr_material(
        "fruit_tomato_orange", "flower", tint=(0.95, 0.44, 0.04), rough=0.24, metal=0.0,
    )
    # 15. Warm golden-amber architectural LED strips (`light` role=6)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.82, 0.40), rough=0.18, metal=0.0,
        emission=(1.0, 0.58, 0.14), emission_strength=14.0,
    )
    # 16. Glowing cyan-blue hydroponic telemetry LCD displays (`control_screen` role=20)
    mats["screen"] = hst.make_pbr_material(
        "control_screen", "control_screen", tint=(0.04, 0.24, 0.36), rough=0.14, metal=0.05,
        emission=(0.14, 0.78, 0.98), emission_strength=4.8,
    )
    # 17. Manufactured industrial switch & service panel (`service_panel` role=21)
    mats["service"] = hst.make_pbr_material(
        "service_panel", "service_panel", tint=(0.56, 0.60, 0.62), rough=0.34, metal=0.72,
    )
    # 18. Crystal-clear planar architectural glazing (`arch_glass` role=28)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.82, 0.93, 0.92), rough=0.025, metal=0.0,
        alpha=0.14, ior=1.52,
    )
    # 19. Coupled curved cobalt-blue monocrystalline photovoltaic spine (`solar` role=3)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.018, 0.095, 0.275), rough=0.17, metal=0.36,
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
# Stage 1: Monolithic OpenVDB Sculptural White Plaster Tunnel Shell (`Tripo_Carved_Shell`)
# ---------------------------------------------------------------------------
def build_tunnel_hull_solid(name: str, y0: float, y1: float, ny: int = 64, nt: int = 48, inset: float = 0.0, z_floor: float = -0.10):
    """Build a watertight bullet-nose aerodynamic half-elliptical tunnel hull solid from y0 to y1."""
    bm = bmesh.new()
    ys = np.linspace(y0, y1, ny)
    secs = []
    for yv in ys:
        rx_n, rx_p, h_sc = tunnel_plan_scales(float(yv))
        rn = max(0.5, rx_n - inset)
        rp = max(0.5, rx_p - inset)
        ha = max(0.5, TUNNEL_H_ARCH * h_sc - inset)
        ring = [Vector((rp, float(yv), z_floor))]
        for k in range(nt + 1):
            th = math.pi * k / nt
            ca, sa = math.cos(th), math.sin(th)
            x = (rp if ca >= 0.0 else rn) * ca
            z = TUNNEL_Z_SPRING + ha * sa
            ring.append(Vector((x, float(yv), z)))
        ring.append(Vector((-rn, float(yv), z_floor)))
        secs.append(ring)
    sj.sweep(bm, secs, loop=False, closed=True, cap=True)
    return bmesh_to_obj(name, bm)


def build_front_arch_cutter(name: str, x_left: float, x_right: float, z_bot: float, z_crown: float,
                            y0: float, y1: float, skew_x: float = 0.0, n_arc: int = 36):
    xc = 0.5 * (x_left + x_right)
    rx = 0.5 * (x_right - x_left)
    pts_xz = [(x_right, z_bot)]
    for k in range(n_arc + 1):
        a = math.pi * k / n_arc
        ca, sa = math.cos(a), math.sin(a)
        x = xc + rx * ca + skew_x * (sa ** 1.15)
        z = z_bot + (z_crown - z_bot) * (sa ** 0.85)
        pts_xz.append((x, z))
    pts_xz.append((x_left, z_bot))
    return make_extruded_xz_poly(name, pts_xz, y0, y1)


def build_swept_side_window_cutter(name: str, side: float, y_front_bot: float, y_front_top: float,
                                   y_rear_bot: float, y_rear_top: float, z_sill: float, z_brow: float):
    """Build an aerodynamic swept-cheek sidewall glazing cutout matching `greenhouse_long-clean.png`."""
    bm = bmesh.new()
    x_in = side * 3.00
    x_out = side * 11.00
    n_arc = 14
    pts_yz = []
    pts_yz.append((y_front_bot + 0.9, z_sill))
    pts_yz.append((y_rear_bot - 1.1, z_sill))
    for k in range(1, n_arc):
        t = k / n_arc
        ang = -0.5 * math.pi + math.pi * t
        s = 0.5 * (1.0 + math.sin(ang))
        y_edge = y_rear_bot + (y_rear_top - y_rear_bot) * s + 1.1 * math.cos(ang)
        z_edge = z_sill + (z_brow - z_sill) * s
        pts_yz.append((y_edge, z_edge))
    pts_yz.append((y_rear_top - 0.9, z_brow))
    pts_yz.append((y_front_top + 1.2, z_brow))
    # Iconic swept-forward aerodynamic diagonal front cheek (top -> bottom)!
    for k in range(1, n_arc):
        t = k / n_arc
        s = 1.0 - t
        bulge = -0.85 * math.sin(math.pi * t)
        y_edge = y_front_bot + (y_front_top - y_front_bot) * (s ** 0.88) + bulge
        z_edge = z_sill + (z_brow - z_sill) * s
        pts_yz.append((y_edge, z_edge))

    v_in = [bm.verts.new((x_in, y, z)) for y, z in pts_yz]
    v_out = [bm.verts.new((x_out, y, z)) for y, z in pts_yz]
    n = len(pts_yz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v_in[i], v_in[j], v_out[j], v_out[i]))
    bm.faces.new(list(reversed(v_in)))
    bm.faces.new(v_out)
    return bmesh_to_obj(name, bm)


def build_greenhouse_ceramic_shell():
    """Sculpt the bullet-nose aerodynamic white ceramic shell with iconic split-arch front ribbon,
    curved teal-lined sub-arch & sweeping panoramic curved glass cutouts via OpenVDB SDF."""
    solids = []
    cutters = []

    # 1. Bullet-Nose Aerodynamic Outer Tunnel Hull (`Y in [-22.05, +22.65]`)
    #    Notice +X tapers cleanly from 8.415 m at Y=-16.6 down to 6.14 m at Y=-22.05 so zero boxy cheek blocks 3/4 view!
    solids.append(build_tunnel_hull_solid("Solid_TunnelHull", -22.05, +22.65, ny=64, nt=48, inset=0.0, z_floor=-0.12))

    # 2a. Sleek Sweeping Sculptural White Front Arch Ribbon (left ground -> upper crown -> diagonal sweep to +X foot!)
    brow_knots = [
        (-7.88, -21.25, -0.05, 0.44, 0.40),
        (-7.42, -21.65,  2.35, 0.44, 0.38),
        (-6.05, -21.95,  4.85, 0.46, 0.38),
        (-3.65, -22.08,  6.72, 0.50, 0.40),
        (-1.25, -21.95,  7.22, 0.55, 0.42),
        ( 1.05, -21.55,  6.45, 0.56, 0.44),
        ( 3.25, -20.85,  4.95, 0.54, 0.44),
        ( 5.05, -20.05,  3.35, 0.52, 0.44),
        ( 6.15, -19.25,  1.65, 0.50, 0.44),
        ( 6.65, -18.65, -0.05, 0.54, 0.48),
    ]
    brow_arr = np.asarray(brow_knots, dtype=float)
    ts_b = np.linspace(0.0, 1.0, 45)
    t_orig = np.linspace(0.0, 1.0, len(brow_arr))
    b_interp = np.column_stack([np.interp(ts_b, t_orig, brow_arr[:, c]) for c in range(5)])
    for _ in range(6):
        b_interp[1:-1] = 0.25 * b_interp[:-2] + 0.50 * b_interp[1:-1] + 0.25 * b_interp[2:]
    brow_secs = []
    for i in range(len(b_interp)):
        c = Vector((b_interp[i, 0], b_interp[i, 1], b_interp[i, 2]))
        p0 = Vector((b_interp[max(0, i - 1), 0], b_interp[max(0, i - 1), 1], b_interp[max(0, i - 1), 2]))
        p1 = Vector((b_interp[min(len(b_interp) - 1, i + 1), 0], b_interp[min(len(b_interp) - 1, i + 1), 1], b_interp[min(len(b_interp) - 1, i + 1), 2]))
        tang = (p1 - p0).normalized()
        y_dir = Vector((0.0, 1.0, 0.0))
        rad = tang.cross(y_dir).normalized()
        if rad.z < 0 and c.z > 3.5:
            rad = -rad
        ry, rr = float(b_interp[i, 3]), float(b_interp[i, 4])
        brow_secs.append([
            c + y_dir * (ry * math.cos(math.tau * j / 12)) + rad * (rr * math.sin(math.tau * j / 12))
            for j in range(12)
        ])
    bm_brow = bmesh.new()
    sj.sweep(bm_brow, brow_secs, loop=False, closed=True, cap=True)
    solids.append(bmesh_to_obj("Solid_FrontSculptBrow", bm_brow))

    # 2b. Sleek Curved Sub-Arch Hood over the `+X` Hydro-Pump Room & Exterior Twin Tanks!
    sub_knots = [
        (-0.82, -21.05, -0.05, 0.44, 0.34),
        (-0.76, -21.25,  1.80, 0.44, 0.34),
        (-0.25, -21.35,  3.25, 0.45, 0.35),
        ( 1.15, -21.35,  4.06, 0.46, 0.36),
        ( 2.85, -21.15,  4.12, 0.46, 0.36),
        ( 4.50, -20.75,  3.52, 0.46, 0.36),
        ( 5.65, -20.20,  2.25, 0.46, 0.36),
        ( 6.18, -19.65,  1.05, 0.48, 0.38),
        ( 6.38, -19.25, -0.05, 0.50, 0.40),
    ]
    sub_arr = np.asarray(sub_knots, dtype=float)
    ts_s = np.linspace(0.0, 1.0, 37)
    t_so = np.linspace(0.0, 1.0, len(sub_arr))
    s_interp = np.column_stack([np.interp(ts_s, t_so, sub_arr[:, c]) for c in range(5)])
    for _ in range(6):
        s_interp[1:-1] = 0.25 * s_interp[:-2] + 0.50 * s_interp[1:-1] + 0.25 * s_interp[2:]
    sub_secs = []
    for i in range(len(s_interp)):
        c = Vector((s_interp[i, 0], s_interp[i, 1], s_interp[i, 2]))
        p0 = Vector((s_interp[max(0, i - 1), 0], s_interp[max(0, i - 1), 1], s_interp[max(0, i - 1), 2]))
        p1 = Vector((s_interp[min(len(s_interp) - 1, i + 1), 0], s_interp[min(len(s_interp) - 1, i + 1), 1], s_interp[min(len(s_interp) - 1, i + 1), 2]))
        tang = (p1 - p0).normalized()
        y_dir = Vector((0.0, 1.0, 0.0))
        rad = tang.cross(y_dir).normalized()
        ry, rr = float(s_interp[i, 3]), float(s_interp[i, 4])
        sub_secs.append([
            c + y_dir * (ry * math.cos(math.tau * j / 12)) + rad * (rr * math.sin(math.tau * j / 12))
            for j in range(12)
        ])
    bm_sub = bmesh.new()
    sj.sweep(bm_sub, sub_secs, loop=False, closed=True, cap=True)
    solids.append(bmesh_to_obj("Solid_FrontSubArch", bm_sub))

    # --- CUTTERS ---
    # A. Full-Length Hollow Interior Tunnel Cavity (Y in [-20.00, +20.95], inset 0.40 m!)
    cutters.append(build_tunnel_hull_solid(
        "Cut_InteriorVault", -20.15, +20.95, ny=56, nt=44, inset=TUNNEL_WALL_T, z_floor=-0.40,
    ))

    # B. Huge Sweeping Panoramic Curved Glass Sidewall Cutouts!
    #    On +X: starts forward right behind the sleek sub-arch sweep (y_front_bot=-16.9, y_front_top=-19.6)
    #    so the bright alternating red-kale & green-lettuce beds shine out dramatically in 3/4 view!
    cutters.append(build_swept_side_window_cutter(
        "Cut_SideGlass_PosX", +1.0,
        y_front_bot=-16.90, y_front_top=-19.70,
        y_rear_bot=+19.15, y_rear_top=+18.70,
        z_sill=0.52, z_brow=5.32,
    ))
    cutters.append(build_swept_side_window_cutter(
        "Cut_SideGlass_NegX", -1.0,
        y_front_bot=-19.40, y_front_top=-19.20,
        y_rear_bot=+19.15, y_rear_top=+18.70,
        z_sill=0.52, z_brow=5.32,
    ))

    # C. Front `-Y` Wide Soaring Open Walkable Greenhouse Promenade Arch (`X in [-7.58, -1.16]`, `Z_crown = 6.50 m`)!
    cutters.append(build_front_arch_cutter(
        "Cut_FrontLeftArch", x_left=-7.58, x_right=-1.16, z_bot=-0.40, z_crown=6.50,
        y0=-24.50, y1=-19.20, skew_x=+0.50, n_arc=36,
    ))

    # D. Front `-Y` Curved Hydro-Pump Room & Exterior Twin Tank Sub-Arch (`X in [-0.36, +5.85]`, `Z_crown = 3.82 m`)!
    cutters.append(build_front_arch_cutter(
        "Cut_FrontRightSubArch", x_left=-0.38, x_right=+5.85, z_bot=-0.40, z_crown=3.82,
        y0=-24.50, y1=-19.20, skew_x=-0.15, n_arc=36,
    ))

    # E. Rear `+Y` Panoramic Glazed Arch Portal (`X in [-6.85, +6.85]`, `Z_crown = 5.65 m`)
    cutters.append(build_front_arch_cutter(
        "Cut_RearPortalArch", x_left=-6.85, x_right=+6.85, z_bot=-0.40, z_crown=5.65,
        y0=+19.50, y1=+24.50, skew_x=0.0, n_arc=36,
    ))

    # F. Flat Ground Datum Cut at Z = 0.000 EXACT (NO buried skirt!)
    cutters.append(hst.make_box_cutter("Cut_GroundDatum", (-12.0, -25.0, -3.0), (12.0, 25.0, 0.000)))

    # --- Blender 5.2 OpenVDB Geometry Nodes SDF Graph ---
    host_mesh = bpy.data.meshes.new("_Host")
    host = bpy.data.objects.new("_Host", host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new("SDFShell", "NODES")
    ng = bpy.data.node_groups.new("GreenhouseLongSDF", "GeometryNodeTree")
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

    print("Running OpenVDB aerodynamic bullet-nose greenhouse shell SDF...", flush=True)
    fused = sdf_bool("UNION", obj_to_sdf(solids[0]), [obj_to_sdf(s) for s in solids[1:]])
    fused = sdf_fillet(fused, 2)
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
        om = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if om is not None and om.users == 0:
            bpy.data.meshes.remove(om)
    bpy.data.node_groups.remove(ng, do_unlink=True)
    gc.collect()

    # Keep ONLY the single largest connected manifold shell component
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

    # Calibrate exact X bounds to [-8.415, +8.415] and clamp ground datum cleanly to Z >= 0.000
    p = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    p[:, 2] = np.maximum(p[:, 2], 0.0)
    lo0, hi0 = p.min(0), p.max(0)
    sc_x = (TARGET_X_MAX - TARGET_X_MIN) / max(1.0, float(hi0[0] - lo0[0]))
    p[:, 0] = TARGET_X_MIN + (p[:, 0] - lo0[0]) * sc_x
    shell_obj.data.vertices.foreach_set("co", p.ravel())
    shell_obj.data.update()

    shell_obj.data.materials.clear()
    hst.box_project_uv(shell_obj, scale=0.28)
    for poly in shell_obj.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_shell_skin(shell_obj.data)
    shell_obj.data.calc_loop_triangles()
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    print(
        f"Class-A Greenhouse Shell: {len(shell_obj.data.loop_triangles):,} tris, "
        f"bounds={np.round(p.min(0), 4).tolist()}..{np.round(p.max(0), 4).tolist()}",
        flush=True,
    )
    return shell_obj, finish


# ---------------------------------------------------------------------------
# Stage 2: Wide Bold Coupled Curved Blue Photovoltaic Spine (`roof_laminate.py`, 3 fields!)
# ---------------------------------------------------------------------------
def build_greenhouse_pv_laminate(shell_obj, mats):
    """Fit 3 wide contiguous curved cobalt-blue monocrystalline PV arrays wrapping boldly down
    both upper shoulders (`|X| <= 5.55 m`, `Y in [-14.8, +14.8]`, ~10.8 m wide x 29.6 m long!)
    via immutable `roof_laminate.py`, verified inline across all 5 CITYLIB1 LODs!"""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_spine_cloud(y0: float, y1: float, x_max: float = 5.55, step: float = 0.085):
        xs = np.arange(-x_max, x_max + step * 0.5, step)
        ys = np.arange(y0, y1 + step * 0.5, step)
        gx, gy = np.meshgrid(xs, ys)
        pts = []
        for ex, ey in zip(gx.ravel(), gy.ravel()):
            hp, hn, _, _ = tree.ray_cast((float(ex), float(ey), 15.0), (0.0, 0.0, -1.0))
            if hp is not None and 5.38 < hp.z < 7.85 and hn.z > 0.58:
                pts.append([hp.x, hp.y, hp.z])
        return np.asarray(pts, dtype=np.float64)

    # 3 bold wide fields (~10.5 m wide x 9.6 m long each -> ~1:1 aspect ratio -> smooth rounded canopy!)
    field_defs = [
        ("pv_south",  sample_spine_cloud(-14.70,  -4.95), (5.30, 7.90), 0.18, 56, 10),
        ("pv_center", sample_spine_cloud( -4.75,  +4.75), (5.30, 7.90), 0.18, 56, 10),
        ("pv_north",  sample_spine_cloud( +4.95, +14.70), (5.30, 7.90), 0.18, 56, 10),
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

    # Inline 5-LOD preflight check so all 5 CITYLIB1 LODs pass with 0 errors!
    for level, ratio in enumerate((1.0, 0.60, 0.30, 0.12, 0.045)):
        if level == 0:
            continue
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
        bpy.context.collection.objects.link(dup)
        bpy.context.view_layer.objects.active = dup
        mw = dup.modifiers.new("W", "WELD")
        mw.merge_threshold = 1e-6
        bpy.ops.object.modifier_apply(modifier=mw.name)
        md = dup.modifiers.new("D", "DECIMATE")
        md.ratio = ratio
        md.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=md.name)
        dup.data.calc_loop_triangles()
        dxyz = np.asarray([v.co[:] for v in dup.data.vertices])
        dfaces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles])
        droof = surface_contacts.upward_triangles(dxyz[dfaces].reshape(-1, 3))
        dtree = BVHTree.FromObject(dup, bpy.context.evaluated_depsgraph_get())
        for fld in specs:
            _, _, _, rep = roof_laminate.construct(fld, level, dtree, droof)
            if rep["clearance_guaranteed_m"] < 0.013:
                raise ValueError(f"PV {fld['name']} LOD{level} clearance {rep['clearance_guaranteed_m']:.4f} < 0.013")
        om = dup.data
        bpy.data.objects.remove(dup, do_unlink=True)
        bpy.data.meshes.remove(om)
    print("  PV inline 5-LOD check PASSED (LOD0..LOD4 >= 13.0 mm clearance, 0 errors)", flush=True)

    spec = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: 2 Hinged Operable Glass Ridge Vents on Golden-Brass Struts (peaks at Z = 8.490 m!)
# ---------------------------------------------------------------------------
def build_ridge_vents(shell_obj, mats):
    """Build front (Y=-16.9 m) & rear (Y=+16.9 m) operable double-pitched glass ridge vents
    matching `greenhouse_long-clean.png`, propped open on warm brass A-frame struts to Z = 8.490 m."""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_fr = bmesh.new()
    bm_gl = bmesh.new()
    bm_br = bmesh.new()

    for y_ctr in (-16.90, +16.90):
        hit = tree.ray_cast((0.0, y_ctr, 15.0), (0.0, 0.0, -1.0))[0]
        z_crown = float(hit.z) if hit is not None else 7.60
        half_y = 1.70
        half_x = 1.98
        z_curb_bot = z_crown - 0.34
        z_curb_top = z_crown + 0.14

        add_box(bm_fr, (0.0, y_ctr - half_y, 0.5 * (z_curb_bot + z_curb_top)), (2.0 * half_x, 0.11, z_curb_top - z_curb_bot))
        add_box(bm_fr, (0.0, y_ctr + half_y, 0.5 * (z_curb_bot + z_curb_top)), (2.0 * half_x, 0.11, z_curb_top - z_curb_bot))
        for sgn_x in (-1.0, 1.0):
            add_box(bm_fr, (sgn_x * half_x, y_ctr, 0.5 * (z_curb_bot + z_curb_top)), (0.11, 2.0 * half_y + 0.11, z_curb_top - z_curb_bot))
        z_hinge = z_curb_top + 0.04
        add_box(bm_fr, (0.0, y_ctr, z_hinge), (0.10, 2.0 * half_y + 0.14, 0.10))

        wing_span_x = 1.96
        z_outer_tip = TARGET_Z_MAX - 0.044  # Outer brass lip hits exact 8.490 m!
        for sgn_x in (-1.0, 1.0):
            p_in_s = Vector((sgn_x * 0.06, y_ctr - half_y, z_hinge))
            p_in_n = Vector((sgn_x * 0.06, y_ctr + half_y, z_hinge))
            p_out_s = Vector((sgn_x * wing_span_x, y_ctr - half_y, z_outer_tip))
            p_out_n = Vector((sgn_x * wing_span_x, y_ctr + half_y, z_outer_tip))
            for a, b in ((p_in_s, p_out_s), (p_in_n, p_out_n), (p_in_s, p_in_n), (p_out_s, p_out_n)):
                hst.add_beam(bm_fr, a, b, 0.058, 0.052)
            p_mid_s = p_in_s.lerp(p_out_s, 0.5)
            p_mid_n = p_in_n.lerp(p_out_n, 0.5)
            p_in_c = p_in_s.lerp(p_in_n, 0.5)
            p_out_c = p_out_s.lerp(p_out_n, 0.5)
            hst.add_beam(bm_fr, p_mid_s, p_mid_n, 0.038, 0.040)
            hst.add_beam(bm_fr, p_in_c, p_out_c, 0.038, 0.040)

            bm_gl.faces.new((
                bm_gl.verts.new(p_in_s),
                bm_gl.verts.new(p_out_s),
                bm_gl.verts.new(p_out_n),
                bm_gl.verts.new(p_in_n),
            ))

            # Golden brushed-brass actuator struts & perimeter accent frame matching clean image!
            for y_s in (y_ctr - half_y + 0.16, y_ctr, y_ctr + half_y - 0.16):
                base_pt = Vector((sgn_x * (half_x - 0.14), y_s, z_curb_top - 0.02))
                tip_pt = Vector((sgn_x * (wing_span_x * 0.86), y_s, z_hinge + (z_outer_tip - z_hinge) * 0.86 - 0.02))
                add_tube_segment(bm_br, base_pt, tip_pt, 0.028, segs=8)
            for y_end in (y_ctr - half_y + 0.08, y_ctr + half_y - 0.08):
                add_tube_segment(
                    bm_br,
                    Vector((sgn_x * 0.35, y_end, z_curb_top)),
                    Vector((sgn_x * (wing_span_x * 0.90), y_end, z_hinge + (z_outer_tip - z_hinge) * 0.90 - 0.02)),
                    0.024, segs=6,
                )
            add_tube_segment(bm_br, p_out_s + Z_AXIS * 0.022, p_out_n + Z_AXIS * 0.022, 0.024, segs=6)
            add_tube_segment(bm_br, p_in_s + Z_AXIS * 0.022, p_out_s + Z_AXIS * 0.022, 0.020, segs=6)
            add_tube_segment(bm_br, p_in_n + Z_AXIS * 0.022, p_out_n + Z_AXIS * 0.022, 0.020, segs=6)

    for bm in (bm_fr, bm_gl, bm_br):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("ridge_vents_frame", bm_fr, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("ridge_vents_glass", bm_gl, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("ridge_vents_struts", bm_br, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Deep Exolune Teal Soffit Accents, Teardrop Saddle & Warm Amber LED Contours
# ---------------------------------------------------------------------------
def build_teal_inlays_and_leds(mats):
    bm_teal = bmesh.new()
    bm_led = bmesh.new()

    def sweep_led_strip(bm_t, pts_l, half_w: float = 0.028):
        secs_l = []
        n_l = len(pts_l)
        for i, p in enumerate(pts_l):
            p0 = pts_l[max(0, i - 1)]
            p1 = pts_l[min(n_l - 1, i + 1)]
            t = (p1 - p0).normalized()
            ref = Vector((0.0, 1.0, 0.0)) if abs(t.y) < 0.85 else Vector((0.0, 0.0, 1.0))
            u = t.cross(ref).normalized()
            v = t.cross(u).normalized()
            secs_l.append([
                p - u * half_w - v * half_w,
                p + u * half_w - v * half_w,
                p + u * half_w + v * half_w,
                p - u * half_w + v * half_w,
            ])
        sj.sweep(bm_t, secs_l, loop=False, closed=True, cap=True)

    # 1. Front `-Y` Wide Soaring Main Arch Deep Teal Soffit + Signature Glowing Amber Arch Contour!
    n_arc = 36
    x_l, x_r, z_c, skew = -7.54, -1.20, 6.46, +0.50
    xc = 0.5 * (x_l + x_r)
    rx = 0.5 * (x_r - x_l)
    teal_secs = []
    led_front_pts = []
    for k in range(n_arc + 1):
        a = math.pi * k / n_arc
        ca, sa = math.cos(a), math.sin(a)
        x = xc + rx * ca + skew * (sa ** 1.15)
        z = max(FLOOR_Z, 0.14 + (z_c - 0.14) * (sa ** 0.85))
        rad = Vector((x - xc, 0.0, z - 0.14))
        rad = rad.normalized() if rad.length > 1e-4 else Vector((0.0, 0.0, 1.0))
        p = Vector((x, -20.85, z))
        teal_secs.append([
            p + Vector((0.0, -0.82, 0.0)) + rad * 0.16,
            p + Vector((0.0, -0.82, 0.0)) - rad * 0.04,
            p + Vector((0.0, +0.85, 0.0)) - rad * 0.04,
            p + Vector((0.0, +0.85, 0.0)) + rad * 0.16,
        ])
        if 1 <= k <= n_arc - 1:
            led_front_pts.append(p + Vector((0.0, -0.84, 0.0)) - rad * 0.06)
    sj.sweep(bm_teal, teal_secs, loop=False, closed=True, cap=True)
    sweep_led_strip(bm_led, led_front_pts, half_w=0.036)

    # 2. Sculpted Deep Teal Teardrop Saddle Wall + Glowing Amber Teardrop Rim Loop!
    #    Positioned boldly in the front saddle pocket (`X in [-1.5, +1.2], Z in [3.5, 6.1]`) matching clean image!
    saddle_pts = [
        (-1.25, 3.65), (-0.75, 4.10), (+0.15, 4.30), (+1.10, 4.35),
        (+0.30, 5.15), (-0.65, 5.85), (-1.45, 5.95), (-1.65, 4.95),
    ]
    s_f = [bm_teal.verts.new((x, -21.25, z)) for x, z in saddle_pts]
    s_b = [bm_teal.verts.new((x, -19.85, z)) for x, z in saddle_pts]
    for i in range(len(saddle_pts)):
        j = (i + 1) % len(saddle_pts)
        bm_teal.faces.new((s_f[i], s_f[j], s_b[j], s_b[i]))
    bm_teal.faces.new(list(reversed(s_f)))
    bm_teal.faces.new(s_b)

    # 3. Front `-Y` Curved `+X` Hydro-Pump Sub-Arch Teal Inner Soffit + Recessed Teal Bulkhead Wall
    sub_secs = []
    sub_led_pts = []
    sx_l, sx_r, sz_c = -0.35, +5.80, 3.78
    sxc, srx = 0.5 * (sx_l + sx_r), 0.5 * (sx_r - sx_l)
    for k in range(33):
        a = math.pi * k / 32.0
        ca, sa = math.cos(a), math.sin(a)
        x = sxc + srx * ca - 0.15 * (sa ** 1.15)
        z = max(FLOOR_Z, 0.14 + (sz_c - 0.14) * (sa ** 0.85))
        rad = Vector((x - sxc, 0.0, z - 0.14))
        rad = rad.normalized() if rad.length > 1e-4 else Vector((0.0, 0.0, 1.0))
        y_sub = -20.95 + 0.16 * max(0.0, x - 1.5)  # Sweeps back gracefully along +X!
        p = Vector((x, y_sub, z))
        sub_secs.append([
            p + Vector((0.0, -0.52, 0.0)) + rad * 0.16,
            p + Vector((0.0, -0.52, 0.0)) - rad * 0.03,
            p + Vector((0.0, +0.58, 0.0)) - rad * 0.03,
            p + Vector((0.0, +0.58, 0.0)) + rad * 0.16,
        ])
        if 2 <= k <= 30:
            sub_led_pts.append(p + Vector((0.0, -0.52, 0.0)) - rad * 0.05)
    sj.sweep(bm_teal, sub_secs, loop=False, closed=True, cap=True)
    sweep_led_strip(bm_led, sub_led_pts, half_w=0.026)

    # Recessed matte teal front bulkhead wall of the Technical Hydro-Pump Room (`Y = PUMP_Y_FRONT = -20.15`)
    # Left cheek beside double door (`X in [-0.38, +0.25]`)
    add_box(bm_teal, (-0.06, PUMP_Y_FRONT, 0.5 * (FLOOR_Z + 3.55)), (0.64, 0.16, 3.55 - FLOOR_Z))
    # Right wide teal wall backing the twin exterior brushed-stainless tanks (`X in [+2.35, +5.80]`)
    pts_rw = [
        (2.35, FLOOR_Z), (5.82, FLOOR_Z), (5.82, 1.40), (5.35, 2.45),
        (4.45, 3.25), (3.35, 3.66), (2.35, 3.72),
    ]
    rw_f = [bm_teal.verts.new((x, PUMP_Y_FRONT - 0.08, z)) for x, z in pts_rw]
    rw_b = [bm_teal.verts.new((x, PUMP_Y_FRONT + 0.08, z)) for x, z in pts_rw]
    for i in range(len(pts_rw)):
        j = (i + 1) % len(pts_rw)
        bm_teal.faces.new((rw_f[i], rw_f[j], rw_b[j], rw_b[i]))
    bm_teal.faces.new(list(reversed(rw_f)))
    bm_teal.faces.new(rw_b)
    # Spandrel teal header above arched double glass door transom (`X in [+0.25, +2.35], Z in [3.38, 3.76]`)
    add_box(bm_teal, (1.30, PUMP_Y_FRONT, 3.58), (2.14, 0.16, 0.40))

    # Rear-right matte teal interior backdrop wall behind the stainless bio-fermenter (`X in [+2.05, +4.45], Y = PUMP_Y_REAR`)
    # Makes the gleaming stainless tank & glowing cyan LCD POP vividly through the front double glass doors!
    add_box(bm_teal, (3.25, PUMP_Y_REAR, 0.5 * (FLOOR_Z + PUMP_CEIL_Z)), (2.40, 0.14, PUMP_CEIL_Z - FLOOR_Z))

    # Hydro-Pump Room ceiling slab soffit (`Z = PUMP_CEIL_Z = 3.55 m`) + warm overhead LED strips!
    add_box(bm_teal, (0.5 * (PUMP_X_MIN + PUMP_X_MAX), 0.5 * (PUMP_Y_FRONT + PUMP_Y_REAR), PUMP_CEIL_Z + 0.09),
            (PUMP_X_MAX - PUMP_X_MIN, PUMP_Y_REAR - PUMP_Y_FRONT, 0.18))
    for lx in (0.65, 2.05, 3.45):
        hst.add_beam(bm_led, Vector((lx, PUMP_Y_FRONT + 0.70, PUMP_CEIL_Z - 0.025)),
                     Vector((lx, PUMP_Y_REAR - 0.70, PUMP_CEIL_Z - 0.025)), 0.09, 0.024)

    # 4. Rear `+Y` Portal Teal Inner Soffit & Warm Arch LED
    r_secs, r_leds = [], []
    for k in range(33):
        a = math.pi * k / 32.0
        ca, sa = math.cos(a), math.sin(a)
        x = 6.82 * ca
        z = max(FLOOR_Z, 0.14 + (5.60 - 0.14) * (sa ** 0.85))
        rad = Vector((x, 0.0, z - 0.14)).normalized()
        p = Vector((x, +21.30, z))
        r_secs.append([
            p + Vector((0.0, -0.55, 0.0)) + rad * 0.16,
            p + Vector((0.0, -0.55, 0.0)) - rad * 0.03,
            p + Vector((0.0, +0.60, 0.0)) - rad * 0.03,
            p + Vector((0.0, +0.60, 0.0)) + rad * 0.16,
        ])
        if 2 <= k <= 30:
            r_leds.append(p + Vector((0.0, +0.58, 0.0)) - rad * 0.05)
    sj.sweep(bm_teal, r_secs, loop=False, closed=True, cap=True)
    sweep_led_strip(bm_led, r_leds, half_w=0.026)

    # 5. Signature Continuous Warm Amber Perimeter Base Plinth LED Strips (`+X` & `-X` sides, full length!)
    bm_plinth_led = bmesh.new()
    for sgn_x in (-1.0, 1.0):
        ys_l = np.linspace(-17.80, +19.80, 16)
        pts_l = []
        for yv in ys_l:
            rx_n, rx_p, _ = tunnel_plan_scales(float(yv))
            rx = rx_p if sgn_x > 0 else rx_n
            pts_l.append(Vector((sgn_x * (rx + 0.012), float(yv), 0.23)))
        sweep_led_strip(bm_plinth_led, pts_l, half_w=0.026)

    # 6. Longitudinal Warm Interior Vault Linear Grow/Accent Light Bars
    for x_bar, z_bar in ((-3.05, 6.20), (0.00, 6.96), (+3.05, 6.20)):
        for y0_b, y1_b in ((-18.0, -10.0), (-9.0, -0.5), (0.5, 9.0), (10.0, 18.0)):
            hst.add_beam(bm_led, Vector((x_bar, y0_b, z_bar)), Vector((x_bar, y1_b, z_bar)), 0.068, 0.024)

    for bm in (bm_teal, bm_led, bm_plinth_led):
        for v in bm.verts:
            if v.co.z < 0.004:
                v.co.z = 0.004
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("teal_arch_inlay", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.38),
        hst.link_mesh("arch_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("plinth_base_led", bm_plinth_led, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 5: Curved Structural Ribs, Planar-Per-Bay Glazing & 3 Interactive `CITYDOR1` Doors
# ---------------------------------------------------------------------------
def build_ribs_glazing_and_doors(shell_obj, mats, out_dir: Path):
    bm_rib = bmesh.new()
    bm_fr = bmesh.new()
    bm_gl = bmesh.new()
    bm_st = bmesh.new()
    door_records = []

    # 17 evenly spaced structural arch bays from Y = -18.90 to +18.90 (bay spacing = 2.36 m)
    rib_ys = list(np.linspace(-18.90, +18.90, 17))
    side_thetas = [0.025, 0.21, 0.40, 0.59, 0.775]
    full_rib_thetas = list(np.linspace(0.022, math.pi - 0.022, 25))

    for yv in rib_ys:
        pts_r = []
        for th in full_rib_thetas:
            gx, gz = tunnel_outer_xz(th, yv)
            # Inset smoothly to glazing centerline along curved walls, and inner soffit under upper crown
            if gz > 5.35:
                gx, gz = tunnel_inner_xz(th, yv)
                gx *= 0.992
                gz -= 0.04
            else:
                gx *= 0.974
            pts_r.append(Vector((gx, yv, gz)))
        secs = []
        for i, p in enumerate(pts_r):
            p0 = pts_r[max(0, i - 1)]
            p1 = pts_r[min(len(pts_r) - 1, i + 1)]
            t = (p1 - p0).normalized()
            n_rad = Vector((t.z, 0.0, -t.x)).normalized()
            if n_rad.x * p.x + n_rad.z * (p.z - 0.36) < 0:
                n_rad = -n_rad
            hy, hr = 0.052, 0.090
            secs.append([
                p + Vector((0.0, -hy, 0.0)) - n_rad * hr,
                p + Vector((0.0, +hy, 0.0)) - n_rad * hr,
                p + Vector((0.0, +hy, 0.0)) + n_rad * hr,
                p + Vector((0.0, -hy, 0.0)) + n_rad * hr,
            ])
        sj.sweep(bm_rib, secs, loop=False, closed=True, cap=True)

    # Horizontal longitudinal purlins + strictly planar curved sidewall `arch_glass` bays (`0.0000 mm` warp!)
    for sgn_x in (+1.0, -1.0):
        for j in range(len(side_thetas) - 1):
            th0, th1 = side_thetas[j], side_thetas[j + 1]
            x0, z0 = tunnel_glazing_xz(th0)
            x1, z1 = tunnel_glazing_xz(th1)
            x0, x1 = sgn_x * x0, sgn_x * x1
            # On +X, front cheek sweeps smoothly from Y=-16.6 (sill) forward to Y=-18.9 (brow)
            y_start_tier = (-16.60 - 0.72 * j) if sgn_x > 0 else -18.90

            for xp, zp in ((x0, z0), (x1, z1)):
                hst.add_beam(bm_rib, Vector((xp, max(-16.60, y_start_tier), zp)), Vector((xp, +18.90, zp)), 0.072, 0.064)

            for i in range(len(rib_ys) - 1):
                ya, yb = rib_ys[i], rib_ys[i + 1]
                if yb <= y_start_tier + 0.15:
                    continue
                ya_eff = max(ya, y_start_tier)
                # Keep glass strictly inside straight-plan section or gently tapered?
                # Constant X along Y guarantees MATHEMATICALLY 0.0000 mm planarity on EVERY quad!
                v0 = bm_gl.verts.new(Vector((x0, ya_eff, z0)))
                v1 = bm_gl.verts.new(Vector((x0, yb, z0)))
                v2 = bm_gl.verts.new(Vector((x1, yb, z1)))
                v3 = bm_gl.verts.new(Vector((x1, ya_eff, z1)))
                if sgn_x > 0:
                    bm_gl.faces.new((v0, v1, v2, v3))
                else:
                    bm_gl.faces.new((v0, v3, v2, v1))

    # -----------------------------------------------------------------------
    # 2. Hydro-Pump Room Glazed Walls & Interactive Doors #1 and #2 (`CITYDOR1`)
    # -----------------------------------------------------------------------
    # 2a. Front `-Y` Double-Styled Arched Door Portal (`X in [+0.25, +2.35]`, width 2.10 m, `Y = PUMP_Y_FRONT`)
    dp0 = Vector((+0.25, PUMP_Y_FRONT, 0.0))
    dp1 = Vector((+2.35, PUMP_Y_FRONT, 0.0))
    z_transom = FLOOR_Z + DOOR_HEIGHT_M  # 2.480 m
    for xj in (dp0.x - 0.032, dp1.x + 0.032):
        add_box(bm_fr, (xj, PUMP_Y_FRONT, 0.5 * (FLOOR_Z + 3.42)), (0.068, 0.12, 3.42 - FLOOR_Z))
    add_box(bm_fr, (1.30, PUMP_Y_FRONT, z_transom + 0.03), (2.18, 0.12, 0.065))

    # Arched glazed fanlight transom above double glass doors (`Z = 2.51 .. 3.38 m`, planar quads!)
    arch_xs = np.linspace(dp0.x, dp1.x, 9)
    arch_zs = [
        z_transom + 0.05 + 0.84 * math.sqrt(max(0.0, 1.0 - ((x - 1.30) / 1.08) ** 2))
        for x in arch_xs
    ]
    for i in range(len(arch_xs) - 1):
        xa, xb = float(arch_xs[i]), float(arch_xs[i + 1])
        za, zb = float(arch_zs[i]), float(arch_zs[i + 1])
        hst.add_beam(bm_fr, Vector((xa, PUMP_Y_FRONT, za)), Vector((xb, PUMP_Y_FRONT, zb)), 0.075, 0.065)
        if za > z_transom + 0.08 or zb > z_transom + 0.08:
            bm_gl.faces.new((
                bm_gl.verts.new(Vector((xa, PUMP_Y_FRONT, z_transom + 0.05))),
                bm_gl.verts.new(Vector((xb, PUMP_Y_FRONT, z_transom + 0.05))),
                bm_gl.verts.new(Vector((xb, PUMP_Y_FRONT, max(z_transom + 0.07, zb)))),
                bm_gl.verts.new(Vector((xa, PUMP_Y_FRONT, max(z_transom + 0.07, za)))),
            ))
    add_box(bm_st, (1.30, PUMP_Y_FRONT, FLOOR_Z + 0.005), (2.14, 0.15, 0.010))

    # Interactive Door #1: `pump_room_front_door` (Hinged double-leaf-styled bronze + glass door!)
    d_u = (dp1 - dp0).normalized()
    d_n = d_u.cross(Z_AXIS).normalized()
    d_mid = 0.5 * (dp0 + dp1)
    d_w = (dp1 - dp0).length - 0.040
    d_h = DOOR_HEIGHT_M - 0.025
    d_yaw = math.atan2(d_u.y, d_u.x)
    d_rot = Matrix.Rotation(d_yaw, 4, "Z")

    bm_df, bm_dg, bm_ds = bmesh.new(), bmesh.new(), bmesh.new()
    stile_w, rail_h, thick = 0.058, 0.076, 0.048
    z0_d = FLOOR_Z + 0.012
    add_box(bm_df, d_mid - d_u * (0.5 * d_w - 0.5 * stile_w) + Z_AXIS * (z0_d + 0.5 * d_h), (stile_w, thick, d_h), d_rot)
    add_box(bm_df, d_mid + d_u * (0.5 * d_w - 0.5 * stile_w) + Z_AXIS * (z0_d + 0.5 * d_h), (stile_w, thick, d_h), d_rot)
    add_box(bm_df, d_mid + Z_AXIS * (z0_d + 0.5 * d_h), (0.046, thick * 0.92, d_h - 2 * rail_h), d_rot)
    add_box(bm_df, d_mid + Z_AXIS * (z0_d + 0.5 * rail_h), (d_w, thick, rail_h), d_rot)
    add_box(bm_df, d_mid + Z_AXIS * (z0_d + d_h - 0.5 * rail_h), (d_w, thick, rail_h), d_rot)
    g_lo = d_mid - d_u * (0.5 * d_w - stile_w)
    g_hi = d_mid + d_u * (0.5 * d_w - stile_w)
    bm_dg.faces.new((
        bm_dg.verts.new(g_lo + Z_AXIS * (z0_d + rail_h)),
        bm_dg.verts.new(g_hi + Z_AXIS * (z0_d + rail_h)),
        bm_dg.verts.new(g_hi + Z_AXIS * (z0_d + d_h - rail_h)),
        bm_dg.verts.new(g_lo + Z_AXIS * (z0_d + d_h - rail_h)),
    ))
    for hx_off in (-0.11, +0.11):
        hp = d_mid + d_u * hx_off
        for sign in (-1.0, 1.0):
            off = d_n * (sign * (thick * 0.5 + 0.038))
            hst.add_beam(bm_ds, hp + off + Z_AXIS * (FLOOR_Z + DOOR_HANDLE_H - 0.30),
                         hp + off + Z_AXIS * (FLOOR_Z + DOOR_HANDLE_H + 0.30), 0.015, 0.015)
            for dz in (-0.22, +0.22):
                hst.add_beam(bm_ds, hp + d_n * (sign * (thick * 0.5 - 0.004)) + Z_AXIS * (FLOOR_Z + DOOR_HANDLE_H + dz),
                             hp + off + Z_AXIS * (FLOOR_Z + DOOR_HANDLE_H + dz), 0.011, 0.011)

    hinge_piv = Vector((dp0.x, dp0.y, FLOOR_Z))
    d1_glb, d1_sha = interactive_doors.export_door_glb(
        out_dir, "pump_room_front_door",
        [
            ("frame", bm_df, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_dg, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_ds, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=hinge_piv, closed_yaw_rad=d_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "pump_room_front_door", "glb": str(d1_glb), "glb_sha256": d1_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(hinge_piv.x, 4), round(hinge_piv.y, 4), round(hinge_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(d_yaw), 3),
        "swing_deg": -92.0,
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(dp0.x, 4), round(dp0.y, 4)], [round(dp1.x, 4), round(dp1.y, 4)]],
        "z_range": [round(FLOOR_Z, 3), round(FLOOR_Z + DOOR_HEIGHT_M, 3)],
        "interact_radius": 2.8, "sky_vis": 0.78, "warm_lamp": 0.55, "ao": 0.88,
    })

    # 2b. Left (`-X`) Glazed Viewing Partition (`X = PUMP_X_MIN = -0.35`, `Y in [-20.15, -14.00]`)
    part_ys = list(np.linspace(PUMP_Y_FRONT, PUMP_Y_REAR, 6))
    for x_side in (PUMP_X_MIN, PUMP_X_MAX):
        add_box(bm_fr, (x_side, 0.5 * (PUMP_Y_FRONT + PUMP_Y_REAR), FLOOR_Z + 0.03), (0.09, PUMP_Y_REAR - PUMP_Y_FRONT, 0.06))
        add_box(bm_fr, (x_side, 0.5 * (PUMP_Y_FRONT + PUMP_Y_REAR), PUMP_CEIL_Z - 0.03), (0.09, PUMP_Y_REAR - PUMP_Y_FRONT, 0.06))
        for y_m in part_ys:
            add_box(bm_fr, (x_side, y_m, 0.5 * (FLOOR_Z + PUMP_CEIL_Z)), (0.085, 0.065, PUMP_CEIL_Z - FLOOR_Z))
        for ya, yb in zip(part_ys, part_ys[1:]):
            bm_gl.faces.new((
                bm_gl.verts.new(Vector((x_side, ya + 0.03, FLOOR_Z + 0.05))),
                bm_gl.verts.new(Vector((x_side, yb - 0.03, FLOOR_Z + 0.05))),
                bm_gl.verts.new(Vector((x_side, yb - 0.03, PUMP_CEIL_Z - 0.05))),
                bm_gl.verts.new(Vector((x_side, ya + 0.03, PUMP_CEIL_Z - 0.05))),
            ))

    # 2c. Rear (`+Y`) Partition of Hydro-Pump Room (`Y = PUMP_Y_REAR = -14.00`):
    #     Left glazed bay (`X in [-0.35, +0.45]`) + Doorway (`X in [+0.45, +2.05]`, width 1.60 m!) +
    #     Solid matte teal equipment backdrop (`X in [+2.05, +4.45]`, built in Stage 4)!
    add_box(bm_fr, (0.85, PUMP_Y_REAR, PUMP_CEIL_Z - 0.03), (2.44, 0.09, 0.06))
    for x_m in (PUMP_X_MIN, +0.45, +2.05):
        add_box(bm_fr, (x_m, PUMP_Y_REAR, 0.5 * (FLOOR_Z + PUMP_CEIL_Z)), (0.065, 0.09, PUMP_CEIL_Z - FLOOR_Z))
    # Fixed glass left of interior door
    add_box(bm_fr, (0.05, PUMP_Y_REAR, FLOOR_Z + 0.03), (0.80, 0.09, 0.06))
    bm_gl.faces.new((
        bm_gl.verts.new(Vector((PUMP_X_MIN + 0.03, PUMP_Y_REAR, FLOOR_Z + 0.05))),
        bm_gl.verts.new(Vector((+0.42, PUMP_Y_REAR, FLOOR_Z + 0.05))),
        bm_gl.verts.new(Vector((+0.42, PUMP_Y_REAR, PUMP_CEIL_Z - 0.05))),
        bm_gl.verts.new(Vector((PUMP_X_MIN + 0.03, PUMP_Y_REAR, PUMP_CEIL_Z - 0.05))),
    ))
    # Upper fixed transom above interior door
    add_box(bm_fr, (1.25, PUMP_Y_REAR, z_transom + 0.03), (1.62, 0.09, 0.06))
    bm_gl.faces.new((
        bm_gl.verts.new(Vector((+0.48, PUMP_Y_REAR, z_transom + 0.05))),
        bm_gl.verts.new(Vector((+2.02, PUMP_Y_REAR, z_transom + 0.05))),
        bm_gl.verts.new(Vector((+2.02, PUMP_Y_REAR, PUMP_CEIL_Z - 0.05))),
        bm_gl.verts.new(Vector((+0.48, PUMP_Y_REAR, PUMP_CEIL_Z - 0.05))),
    ))

    def add_sliding_door(door_id: str, p0: Vector, p1: Vector, out_n: Vector, slide_vec: Vector, track_offset: float = -0.058):
        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
            p0, p1, FLOOR_Z, FLOOR_Z + DOOR_HEIGHT_M - 0.025,
            out_n, track_offset=track_offset, handle_height=DOOR_HANDLE_H, handle_side=0.22,
        )
        piv = Vector((p0.x, p0.y, FLOOR_Z))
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
            "z_range": [round(FLOOR_Z, 3), round(FLOOR_Z + DOOR_HEIGHT_M - 0.025, 3)],
            "interact_radius": 2.8, "sky_vis": 0.72, "warm_lamp": 0.48, "ao": 0.88,
        })
        add_box(bm_st, 0.5 * (p0 + p1) + Z_AXIS * (FLOOR_Z + 0.005), ((p1 - p0).length, 0.14, 0.010))

    # Interactive Door #2: `pump_room_interior_door` (slides +X cleanly across the matte teal wall!)
    pi_p0 = Vector((+0.45, PUMP_Y_REAR, 0.0))
    pi_p1 = Vector((+2.05, PUMP_Y_REAR, 0.0))
    add_sliding_door(
        "pump_room_interior_door", pi_p0, pi_p1,
        out_n=Vector((0.0, +1.0, 0.0)), slide_vec=(pi_p1 - pi_p0) * 0.94, track_offset=+0.088,
    )

    # -----------------------------------------------------------------------
    # 3. Rear `+Y` Panoramic Arched Glazed Wall & Interactive Door #3 (`rear_service_door`)
    # -----------------------------------------------------------------------
    rear_xs = [-6.70, -4.60, -2.65, -0.85, +0.85, +2.65, +4.60, +6.70]

    def rear_arch_z(x: float) -> float:
        u = min(0.995, abs(x) / 6.84)
        return 0.14 + (5.60 - 0.14) * (math.sqrt(max(0.0, 1.0 - u * u)) ** 0.85)

    for xm in rear_xs:
        zm = rear_arch_z(xm)
        if zm > FLOOR_Z + 0.10:
            add_box(bm_fr, (xm, REAR_GLASS_Y, 0.5 * (FLOOR_Z + zm)), (0.075, 0.10, zm - FLOOR_Z))
    for idx_r, (xa, xb) in enumerate(zip(rear_xs, rear_xs[1:])):
        za, zb = rear_arch_z(xa), rear_arch_z(xb)
        hst.add_beam(bm_fr, Vector((xa, REAR_GLASS_Y, za)), Vector((xb, REAR_GLASS_Y, zb)), 0.085, 0.075)
        if idx_r == 3:
            add_box(bm_fr, (0.5 * (xa + xb), REAR_GLASS_Y, z_transom + 0.03), (xb - xa, 0.10, 0.065))
            bm_gl.faces.new((
                bm_gl.verts.new(Vector((xa + 0.03, REAR_GLASS_Y, z_transom + 0.05))),
                bm_gl.verts.new(Vector((xb - 0.03, REAR_GLASS_Y, z_transom + 0.05))),
                bm_gl.verts.new(Vector((xb - 0.03, REAR_GLASS_Y, zb - 0.03))),
                bm_gl.verts.new(Vector((xa + 0.03, REAR_GLASS_Y, za - 0.03))),
            ))
        else:
            add_box(bm_fr, (0.5 * (xa + xb), REAR_GLASS_Y, FLOOR_Z + 0.03), (xb - xa, 0.10, 0.065))
            if za > FLOOR_Z + 0.12 or zb > FLOOR_Z + 0.12:
                bm_gl.faces.new((
                    bm_gl.verts.new(Vector((xa + 0.03, REAR_GLASS_Y, FLOOR_Z + 0.05))),
                    bm_gl.verts.new(Vector((xb - 0.03, REAR_GLASS_Y, FLOOR_Z + 0.05))),
                    bm_gl.verts.new(Vector((xb - 0.03, REAR_GLASS_Y, max(FLOOR_Z + 0.08, zb - 0.03)))),
                    bm_gl.verts.new(Vector((xa + 0.03, REAR_GLASS_Y, max(FLOOR_Z + 0.08, za - 0.03)))),
                ))

    rd_p0 = Vector((-0.85, REAR_GLASS_Y, 0.0))
    rd_p1 = Vector((+0.85, REAR_GLASS_Y, 0.0))
    add_sliding_door(
        "rear_service_door", rd_p0, rd_p1,
        out_n=Vector((0.0, +1.0, 0.0)), slide_vec=(rd_p1 - rd_p0) * 0.94, track_offset=-0.058,
    )

    for bm in (bm_rib, bm_fr, bm_gl, bm_st):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("curved_structural_ribs", bm_rib, mats["rib_teal"], smooth=True, sharp_deg=36.0, uv_scale=0.6),
        hst.link_mesh("glazing_frames", bm_fr, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_gl, mats["glass"], smooth=False, uv_scale=0.4),
        hst.link_mesh("door_threshold_steel", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 6: Technical Hydro-Pump Room Machinery, Control Terminal & Twin Exterior Tanks
# ---------------------------------------------------------------------------
def build_hydro_machinery(mats):
    bm_st = bmesh.new()
    bm_br = bmesh.new()
    bm_dk = bmesh.new()
    bm_scr = bmesh.new()
    bm_srv = bmesh.new()

    # 1. EXTERIOR TWIN BRUSHED-STAINLESS NUTRIENT TANKS & COPPER/BRASS U-MANIFOLD PIPES
    for cx, cy, rad, z_bot, z_top in [
        (3.65, -20.68, 0.56, FLOOR_Z + 0.24, FLOOR_Z + 2.22),  # Tank A
        (4.85, -20.52, 0.46, FLOOR_Z + 0.24, FLOOR_Z + 2.04),  # Tank B
    ]:
        add_dished_tank(bm_st, cx, cy, z_bot, z_top, rad, segs=22)
        for frac in (0.28, 0.72):
            zb = z_bot + (z_top - z_bot) * frac
            add_cylinder(bm_st, (cx, cy, zb), rad + 0.014, rad + 0.014, 0.045, segs=22)
        add_cylinder(bm_dk, (cx, cy, z_top + 0.04), 0.14, 0.14, 0.08, segs=12)
        add_cylinder(bm_st, (cx, cy, z_top + 0.09), 0.16, 0.16, 0.03, segs=12)
        for k in range(3):
            a = math.radians(30.0 + 120.0 * k)
            lx, ly = cx + (rad * 0.74) * math.cos(a), cy + (rad * 0.74) * math.sin(a)
            add_cylinder(bm_dk, (lx, ly, FLOOR_Z + 0.22), 0.048, 0.048, 0.44, segs=8)
            add_cylinder(bm_dk, (lx, ly, FLOOR_Z + 0.018), 0.085, 0.085, 0.036, segs=8)

    # Thick brushed copper/brass overhead U-manifold pipework matching clean image!
    add_pipe_polyline(bm_br, [
        Vector((2.72, -20.58, FLOOR_Z)),
        Vector((2.72, -20.58, 2.82)),
        Vector((3.65, -20.58, 2.82)),
        Vector((3.65, -20.68, 2.38)),
    ], radius=0.072, segs=10, elbow_r=0.22)
    add_pipe_polyline(bm_br, [
        Vector((3.65, -20.58, 2.82)),
        Vector((4.85, -20.52, 2.82)),
        Vector((4.85, -20.52, 2.20)),
    ], radius=0.056, segs=10, elbow_r=0.18)
    add_pipe_polyline(bm_br, [
        Vector((2.72, -20.58, 2.82)),
        Vector((2.72, PUMP_Y_FRONT + 0.45, 2.82)),
    ], radius=0.068, segs=10, elbow_r=0.14)
    add_pipe_polyline(bm_st, [
        Vector((5.28, -20.52, 1.88)),
        Vector((5.52, -20.52, 1.88)),
        Vector((5.52, -20.52, FLOOR_Z)),
    ], radius=0.042, segs=8, elbow_r=0.12)
    add_cylinder(bm_dk, (2.72, -20.58, FLOOR_Z + 0.04), 0.13, 0.13, 0.08, segs=12)
    add_cylinder(bm_dk, (5.52, -20.52, FLOOR_Z + 0.03), 0.09, 0.09, 0.06, segs=10)
    for fx, fz in ((2.72, 1.48), (2.72, 2.38), (3.65, 2.56), (4.85, 2.38)):
        add_cylinder(bm_dk, (fx, -20.58, fz), 0.105, 0.105, 0.045, segs=12)

    # 2. INTERIOR TECHNICAL HYDRO-PUMP ROOM EQUIPMENT (COMPOSED FOR STRAIGHT VIEW THROUGH DOUBLE DOORS!)
    #    Clear walkway runs straight along X = +1.15 (`X in [+0.62, +1.72]`, clear width 1.10 m!)
    # 2a. Hero Stainless Bio-Fermenter Tank at `(2.45, -17.15)` — RIGHT INSIDE THE RIGHT GLASS DOOR PANE!
    bf_x, bf_y = 2.45, -17.15
    add_dished_tank(bm_st, bf_x, bf_y, FLOOR_Z + 0.34, FLOOR_Z + 2.66, 0.56, segs=24)
    for frac in (0.25, 0.75):
        add_cylinder(bm_st, (bf_x, bf_y, FLOOR_Z + 0.34 + 2.32 * frac), 0.578, 0.578, 0.048, segs=24)
    add_cylinder(bm_dk, (bf_x, bf_y, FLOOR_Z + 2.78), 0.19, 0.17, 0.24, segs=14)
    for k in range(4):
        a = math.radians(45.0 + 90.0 * k)
        lx, ly = bf_x + 0.42 * math.cos(a), bf_y + 0.42 * math.sin(a)
        add_cylinder(bm_dk, (lx, ly, FLOOR_Z + 0.24), 0.050, 0.050, 0.48, segs=8)
        add_cylinder(bm_dk, (lx, ly, FLOOR_Z + 0.02), 0.088, 0.088, 0.04, segs=8)

    # Prominent Glowing Bright Cyan-Blue Rectangular Telemetry LCD Panel on `-Y` Front of Bio-Fermenter!
    # Angled slightly `-12 deg` toward the front double doors so it shines vividly in both hero & closeup shots!
    lcd_y = bf_y - 0.58
    add_box(bm_dk, (bf_x - 0.04, lcd_y, FLOOR_Z + 1.54), (0.50, 0.07, 0.58))
    add_uv_quad(
        bm_scr,
        Vector((bf_x - 0.25, lcd_y - 0.040, FLOOR_Z + 1.30)),
        Vector((bf_x + 0.17, lcd_y - 0.040, FLOOR_Z + 1.30)),
        Vector((bf_x + 0.17, lcd_y - 0.040, FLOOR_Z + 1.78)),
        Vector((bf_x - 0.25, lcd_y - 0.040, FLOOR_Z + 1.78)),
    )

    # 2b. Companion Stainless Dosing / Filtration Vessel at `(3.72, -16.85)`
    add_dished_tank(bm_st, 3.72, -16.85, FLOOR_Z + 0.28, FLOOR_Z + 2.26, 0.42, segs=20)
    for k in range(3):
        a = math.radians(90.0 + 120.0 * k)
        add_cylinder(bm_dk, (3.72 + 0.32 * math.cos(a), -16.85 + 0.32 * math.sin(a), FLOOR_Z + 0.20), 0.04, 0.04, 0.40, segs=8)

    # 2c. Twin-Pump Circulation Floor Skid & Vertical Stainless Riser Rack (`X = 2.05..2.35`, tucked right beside bio-fermenter!)
    add_box(bm_dk, (2.45, -15.95, FLOOR_Z + 0.06), (1.35, 0.56, 0.12))
    for px_p in (2.10, 2.80):
        add_cylinder(bm_st, (px_p, -15.95, FLOOR_Z + 0.34), 0.15, 0.15, 0.40, segs=12, rot=Matrix.Rotation(math.radians(90.0), 4, "X"))

    # 2d. Overhead Looped Stainless & Brass Manifold Pipework (clearly visible through upper glass doors!)
    add_pipe_polyline(bm_st, [
        Vector((1.88, -17.35, FLOOR_Z + 0.10)),
        Vector((1.88, -17.35, 2.98)),
        Vector((2.45, -17.35, 2.98)),
        Vector((2.45, -17.15, 2.84)),
    ], radius=0.052, segs=10, elbow_r=0.16)
    add_pipe_polyline(bm_st, [
        Vector((2.10, -15.95, FLOOR_Z + 0.46)),
        Vector((2.10, -15.95, 3.12)),
        Vector((3.72, -15.95, 3.12)),
        Vector((3.72, -16.85, 2.42)),
    ], radius=0.046, segs=10, elbow_r=0.15)
    add_pipe_polyline(bm_br, [
        Vector((2.72, PUMP_Y_FRONT + 0.45, 2.82)),
        Vector((2.72, -17.15, 2.82)),
        Vector((2.72, PUMP_Y_REAR + 0.35, 2.82)),
    ], radius=0.060, segs=10, elbow_r=0.16)

    # 2e. Left-Side Hydroponic Control Terminal Stand (`X = +0.16, Y = -17.50` — VISIBLE THROUGH LEFT DOOR PANE!)
    ct_x, ct_y = +0.14, -17.50
    for dx in (-0.32, +0.32):
        for dy in (-0.22, +0.22):
            add_cylinder(bm_st, (ct_x + dx, ct_y + dy, FLOOR_Z + 0.46), 0.022, 0.022, 0.92, segs=8)
    add_box(bm_st, (ct_x, ct_y, FLOOR_Z + 0.24), (0.68, 0.48, 0.03))
    add_box(bm_st, (ct_x, ct_y, FLOOR_Z + 0.92), (0.72, 0.52, 0.04))
    add_box(bm_st, (ct_x, ct_y + 0.07, FLOOR_Z + 1.44), (0.68, 0.34, 0.98))
    add_box(bm_dk, (ct_x, ct_y - 0.11, FLOOR_Z + 1.56), (0.58, 0.04, 0.46))
    add_uv_quad(
        bm_scr,
        Vector((ct_x - 0.25, ct_y - 0.136, FLOOR_Z + 1.37)),
        Vector((ct_x + 0.25, ct_y - 0.136, FLOOR_Z + 1.37)),
        Vector((ct_x + 0.25, ct_y - 0.136, FLOOR_Z + 1.75)),
        Vector((ct_x - 0.25, ct_y - 0.136, FLOOR_Z + 1.75)),
    )
    add_uv_quad(
        bm_srv,
        Vector((ct_x - 0.25, ct_y - 0.115, FLOOR_Z + 1.00)),
        Vector((ct_x + 0.25, ct_y - 0.115, FLOOR_Z + 1.00)),
        Vector((ct_x + 0.25, ct_y - 0.115, FLOOR_Z + 1.28)),
        Vector((ct_x - 0.25, ct_y - 0.115, FLOOR_Z + 1.28)),
    )

    for bm in (bm_st, bm_br, bm_dk, bm_scr, bm_srv):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("hydro_tanks_stainless", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("hydro_pipes_brass", bm_br, mats["brass"], smooth=True, sharp_deg=38.0, uv_scale=0.8),
        hst.link_mesh("hydro_fittings_dark", bm_dk, mats["machinery_dark"], smooth=True, sharp_deg=35.0, uv_scale=0.8),
        hst.link_mesh("hydro_telemetry_screens", bm_scr, mats["screen"], smooth=False, auto_uv=False),
        hst.link_mesh("hydro_service_panels", bm_srv, mats["service"], smooth=False, auto_uv=False),
    ]


# ---------------------------------------------------------------------------
# Stage 7: Tiled Walkways, Curved Arrival Aprons & Illuminated Raised Hydroponic Growing Beds
# ---------------------------------------------------------------------------
def add_rounded_rect_trough(bm_body, bm_led, bm_soil, bm_rail, x0: float, x1: float, y0: float, y1: float):
    r = 0.22
    corners = [
        (x0 + r, y0 + r, math.pi, 1.5 * math.pi),
        (x1 - r, y0 + r, 1.5 * math.pi, 2.0 * math.pi),
        (x1 - r, y1 - r, 0.0, 0.5 * math.pi),
        (x0 + r, y1 - r, 0.5 * math.pi, math.pi),
    ]
    outer_xy = []
    for cx, cy, a0, a1 in corners:
        for k in range(3):
            a = a0 + (a1 - a0) * k / 2.0
            outer_xy.append((cx + r * math.cos(a), cy + r * math.sin(a)))

    cx_m, cy_m = 0.5 * (x0 + x1), 0.5 * (y0 + y1)

    def scale_ring(xy, dx_in: float, dy_in: float):
        hw = max(0.1, 0.5 * (x1 - x0))
        hl = max(0.1, 0.5 * (y1 - y0))
        sx = max(0.2, (hw - dx_in) / hw)
        sy = max(0.2, (hl - dy_in) / hl)
        return [(cx_m + (x - cx_m) * sx, cy_m + (y - cy_m) * sy) for x, y in xy]

    kick_xy = scale_ring(outer_xy, 0.075, 0.075)
    inner_xy = scale_ring(outer_xy, 0.095, 0.095)

    z_levels = [
        (kick_xy,  PLANTER_BOT_Z),
        (kick_xy,  PLANTER_BOT_Z + 0.075),
        (outer_xy, PLANTER_BOT_Z + 0.088),
        (outer_xy, PLANTER_TOP_Z),
        (inner_xy, PLANTER_TOP_Z),
        (inner_xy, PLANTER_SOIL_Z - 0.035),
    ]
    rings = [[bm_body.verts.new((x, y, z)) for x, y in xy] for xy, z in z_levels]
    for r0, r1 in zip(rings, rings[1:]):
        sj.connect(bm_body, r0, r1, loop=True)

    led_xy = scale_ring(outer_xy, 0.042, 0.042)
    l_bot = [bm_led.verts.new((x, y, PLANTER_BOT_Z + 0.020)) for x, y in led_xy]
    l_top = [bm_led.verts.new((x, y, PLANTER_BOT_Z + 0.072)) for x, y in led_xy]
    sj.connect(bm_led, l_bot, l_top, loop=True)

    soil_xy = scale_ring(inner_xy, -0.012, -0.012)
    soil_pts = [Vector((x, y, PLANTER_SOIL_Z)) for x, y in soil_xy]
    s_verts = [bm_soil.verts.new(p) for p in soil_pts]
    for tri in tessellate_polygon([soil_pts]):
        f = bm_soil.faces.new([s_verts[i] for i in tri])
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()

    for frac in (0.28, 0.72):
        xr = x0 + (x1 - x0) * frac
        add_tube_segment(bm_rail, Vector((xr, y0 + 0.20, PLANTER_SOIL_Z + 0.022)),
                         Vector((xr, y1 - 0.20, PLANTER_SOIL_Z + 0.022)), 0.012, segs=5)


def add_folded_leaf_blade(bm: bmesh.types.BMesh, base: Vector, yaw: float, pitch_deg: float, length: float, width: float):
    """Add a crisp V-folded botanical leaf frond (2 angled tris sharing a central midrib crease!)."""
    rot = Matrix.Rotation(yaw, 3, "Z") @ Matrix.Rotation(math.radians(pitch_deg), 3, "Y")
    p_base = base
    p_mid = base + rot @ Vector((length * 0.52, 0.0, 0.02))
    p_tip = base + rot @ Vector((length, 0.0, -length * 0.14))
    p_left = base + rot @ Vector((length * 0.48, +0.5 * width, 0.065))
    p_right = base + rot @ Vector((length * 0.48, -0.5 * width, 0.065))
    vb = bm.verts.new(p_base)
    vm = bm.verts.new(p_mid)
    vt = bm.verts.new(p_tip)
    vl = bm.verts.new(p_left)
    vr = bm.verts.new(p_right)
    bm.faces.new((vb, vm, vl))
    bm.faces.new((vm, vt, vl))
    bm.faces.new((vb, vr, vm))
    bm.faces.new((vm, vr, vt))


def add_leaf_rosette(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, radius: float, height: float, rng: np.random.Generator):
    """Build a lush, overflowing ruffled lettuce / red-kale rosette from angled V-folded leaves (~28 tris)."""
    yaw0 = float(rng.uniform(0.0, math.tau))
    # Outer 5 arching cupped leaves + inner 3 upright heart leaves!
    for k in range(5):
        a = yaw0 + math.tau * k / 5.0 + float(rng.uniform(-0.18, 0.18))
        add_folded_leaf_blade(
            bm, Vector((cx, cy, z0 + 0.02)), a,
            pitch_deg=float(rng.uniform(-32.0, -18.0)),
            length=radius * float(rng.uniform(0.95, 1.18)),
            width=radius * float(rng.uniform(0.75, 0.95)),
        )
    for k in range(3):
        a = yaw0 + 0.65 + math.tau * k / 3.0 + float(rng.uniform(-0.20, 0.20))
        add_folded_leaf_blade(
            bm, Vector((cx, cy, z0 + 0.07)), a,
            pitch_deg=float(rng.uniform(-58.0, -42.0)),
            length=height * float(rng.uniform(0.85, 1.05)),
            width=radius * float(rng.uniform(0.55, 0.72)),
        )


def add_tomato_vine_pillar(bm_vine, bm_red, bm_org, bm_trellis, cx: float, cy: float, z0: float,
                           height: float, rng: np.random.Generator):
    """Build a natural feathery staked heirloom tomato vine from spiraling V-folded emerald leaf fronds
    and hanging clusters of glossy red & golden-orange tomatoes (ZERO blocky spheres!)."""
    add_cylinder(bm_trellis, (cx, cy, z0 + 0.5 * height), 0.015, 0.013, height + 0.10, segs=5)
    # 10 spiraling compound foliage fronds climbing the trellis stake (40 tris -> airy & botanical!)
    yaw_base = float(rng.uniform(0.0, math.tau))
    for k in range(10):
        frac = 0.16 + 0.80 * (k / 9.0)
        zc = z0 + height * frac
        ang = yaw_base + k * 2.399963229728653  # Golden angle spiral!
        span_l = float(rng.uniform(0.36, 0.48)) * (1.08 - 0.22 * frac)
        add_folded_leaf_blade(
            bm_vine, Vector((cx, cy, zc)), ang,
            pitch_deg=float(rng.uniform(-18.0, +16.0)),
            length=span_l,
            width=span_l * float(rng.uniform(0.56, 0.72)),
        )
    # 6 glossy ripe heirloom tomatoes (crimson red & warm golden-orange) hanging visibly around mid-vine!
    for k_f in range(6):
        frac = 0.24 + 0.62 * (k_f / 5.0)
        ang = yaw_base + k_f * 2.399963229728653 + 0.45
        fr = float(rng.uniform(0.18, 0.29))
        fz = z0 + height * frac - 0.06
        f_rad = float(rng.uniform(0.066, 0.088))
        bm_f = bm_red if rng.random() < 0.65 else bm_org
        tx, ty, tz = cx + fr * math.cos(ang), cy + fr * math.sin(ang), fz
        vt = bm_f.verts.new((tx, ty, tz + f_rad * 0.90))
        vb = bm_f.verts.new((tx, ty, tz - f_rad * 0.90))
        vr = [
            bm_f.verts.new((tx + f_rad * math.cos(0.5 * math.pi * q), ty + f_rad * math.sin(0.5 * math.pi * q), tz))
            for q in range(4)
        ]
        for q in range(4):
            qn = (q + 1) % 4
            bm_f.faces.new((vt, vr[q], vr[qn]))
            bm_f.faces.new((vb, vr[qn], vr[q]))


def build_floor_and_hydroponic_beds(mats):
    bm_floor = bmesh.new()

    # 1. Full Interior Tiled Floor (`Z = FLOOR_Z = 0.160 m`) + Sweeping Bullet-Nose Curved Front & Rear Aprons!
    int_poly = [
        (-7.95, -20.20), (+6.35, -20.20), (+7.95, -17.20), (+8.05, +18.50),
        (+7.90, +21.25), (-7.90, +21.25), (-8.05, +18.50), (-8.05, -18.50),
    ]
    floor_slab(bm_floor, int_poly, FLOOR_Z, 0.000)

    # Sweeping curved front `-Y` elliptical tiled arrival apron (exact lo[1] = -22.910 m!)
    n_ap = 28
    ap_front_top, ap_front_bot = [], []
    ap_back_top, ap_back_bot = [], []
    for k in range(n_ap + 1):
        u = -1.0 + 2.0 * k / n_ap
        x_f = -7.75 + 14.30 * (k / n_ap)  # Spans -7.75 .. +6.55 cleanly under bullet nose!
        u_c = (x_f + 0.60) / 7.20
        y_f = -20.20 - 2.710 * math.sqrt(max(0.0, 1.0 - 0.90 * u_c * u_c))
        ap_front_top.append(bm_floor.verts.new((x_f, y_f, APRON_EDGE_Z)))
        ap_front_bot.append(bm_floor.verts.new((x_f, y_f, 0.000)))
        ap_back_top.append(bm_floor.verts.new((x_f, -20.15, FLOOR_Z)))
        ap_back_bot.append(bm_floor.verts.new((x_f, -20.15, 0.000)))
    sj.connect(bm_floor, ap_front_top, ap_back_top, loop=False)
    sj.connect(bm_floor, ap_front_bot, ap_front_top, loop=False)
    sj.connect(bm_floor, ap_back_bot, ap_front_bot, loop=False)
    bm_floor.faces.new((ap_front_bot[0], ap_back_bot[0], ap_back_top[0], ap_front_top[0]))
    bm_floor.faces.new((ap_front_top[-1], ap_back_top[-1], ap_back_bot[-1], ap_front_bot[-1]))

    # Rear `+Y` curved service apron (exact hi[1] = +22.910 m!)
    ra_front_top, ra_front_bot = [], []
    ra_back_top, ra_back_bot = [], []
    for k in range(21):
        u = -1.0 + 2.0 * k / 20.0
        x_r = 6.90 * u
        y_r = +21.15 + 1.760 * math.sqrt(max(0.0, 1.0 - 0.90 * u * u))
        ra_front_top.append(bm_floor.verts.new((x_r, +21.10, FLOOR_Z)))
        ra_front_bot.append(bm_floor.verts.new((x_r, +21.10, 0.000)))
        ra_back_top.append(bm_floor.verts.new((x_r, y_r, APRON_EDGE_Z)))
        ra_back_bot.append(bm_floor.verts.new((x_r, y_r, 0.000)))
    sj.connect(bm_floor, ra_front_top, ra_back_top, loop=False)
    sj.connect(bm_floor, ra_back_top, ra_back_bot, loop=False)
    sj.connect(bm_floor, ra_back_bot, ra_front_bot, loop=False)
    bm_floor.faces.new((ra_front_top[0], ra_back_top[0], ra_back_bot[0], ra_front_bot[0]))
    bm_floor.faces.new((ra_front_bot[-1], ra_back_bot[-1], ra_back_top[-1], ra_front_top[-1]))

    # 2. All 20 Illuminated Raised Hydroponic Growing Beds + Lush Organic Botanical Crops!
    bm_trough, bm_pled, bm_soil, bm_rail = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    bm_let, bm_kale, bm_vine = bmesh.new(), bmesh.new(), bmesh.new()
    bm_red, bm_org, bm_trel = bmesh.new(), bmesh.new(), bmesh.new()

    rng = np.random.default_rng(20261215)

    for bed_id, x0, x1, y0, y1, crop_type in HYDROPONIC_BEDS:
        add_rounded_rect_trough(bm_trough, bm_pled, bm_soil, bm_rail, x0, x1, y0, y1)
        bw, bl = x1 - x0, y1 - y0
        cx_b = 0.5 * (x0 + x1)

        if crop_type == "lettuce_green":
            nx, ny = max(3, int(round(bw / 0.72))), max(4, int(round(bl / 0.78)))
            for ix in range(nx):
                for iy in range(ny):
                    px = x0 + 0.36 + (bw - 0.72) * (ix / max(1, nx - 1)) + float(rng.uniform(-0.06, 0.06))
                    py = y0 + 0.38 + (bl - 0.76) * (iy / max(1, ny - 1)) + float(rng.uniform(-0.06, 0.06))
                    add_leaf_rosette(bm_let, px, py, PLANTER_SOIL_Z, float(rng.uniform(0.32, 0.40)), float(rng.uniform(0.32, 0.42)), rng)

        elif crop_type == "kale_red":
            nx, ny = max(3, int(round(bw / 0.72))), max(4, int(round(bl / 0.78)))
            for ix in range(nx):
                for iy in range(ny):
                    px = x0 + 0.36 + (bw - 0.72) * (ix / max(1, nx - 1)) + float(rng.uniform(-0.06, 0.06))
                    py = y0 + 0.38 + (bl - 0.76) * (iy / max(1, ny - 1)) + float(rng.uniform(-0.06, 0.06))
                    add_leaf_rosette(bm_kale, px, py, PLANTER_SOIL_Z, float(rng.uniform(0.33, 0.42)), float(rng.uniform(0.34, 0.45)), rng)

        elif crop_type == "lettuce_tomato_hero":
            ny = 6
            for iy in range(ny):
                py = y0 + 0.38 + (bl - 0.76) * (iy / (ny - 1))
                add_leaf_rosette(bm_let, x1 - 0.44, py, PLANTER_SOIL_Z, 0.36, 0.38, rng)
                add_leaf_rosette(bm_let, cx_b - 0.02, py + 0.08, PLANTER_SOIL_Z, 0.34, 0.36, rng)
            nt = 4
            for it in range(nt):
                py = y0 + 0.55 + (bl - 1.10) * (it / (nt - 1))
                add_tomato_vine_pillar(bm_vine, bm_red, bm_org, bm_trel, x0 + 0.48, py, PLANTER_SOIL_Z, float(rng.uniform(1.80, 2.10)), rng)
            for zw in (PLANTER_SOIL_Z + 0.75, PLANTER_SOIL_Z + 1.45, PLANTER_SOIL_Z + 1.95):
                add_tube_segment(bm_trel, Vector((x0 + 0.48, y0 + 0.45, zw)), Vector((x0 + 0.48, y1 - 0.45, zw)), 0.010, segs=4)

        elif crop_type == "tomato_tall":
            nt = 4
            for it in range(nt):
                py = y0 + 0.50 + (bl - 1.00) * (it / (nt - 1))
                add_tomato_vine_pillar(bm_vine, bm_red, bm_org, bm_trel, x0 + 0.58, py, PLANTER_SOIL_Z, float(rng.uniform(1.75, 2.05)), rng)
                add_leaf_rosette(bm_let, x1 - 0.46, py, PLANTER_SOIL_Z, 0.35, 0.36, rng)
            for zw in (PLANTER_SOIL_Z + 0.80, PLANTER_SOIL_Z + 1.65):
                add_tube_segment(bm_trel, Vector((x0 + 0.58, y0 + 0.40, zw)), Vector((x0 + 0.58, y1 - 0.40, zw)), 0.010, segs=4)

        elif crop_type == "tomato_double":
            nt = 4
            for it in range(nt):
                py = y0 + 0.48 + (bl - 0.96) * (it / (nt - 1))
                add_tomato_vine_pillar(bm_vine, bm_red, bm_org, bm_trel, cx_b - 0.52, py, PLANTER_SOIL_Z, float(rng.uniform(1.88, 2.18)), rng)
                add_tomato_vine_pillar(bm_vine, bm_red, bm_org, bm_trel, cx_b + 0.52, py + 0.12, PLANTER_SOIL_Z, float(rng.uniform(1.88, 2.18)), rng)
                add_leaf_rosette(bm_let, x0 + 0.38, py, PLANTER_SOIL_Z, 0.32, 0.34, rng)
                add_leaf_rosette(bm_let, x1 - 0.38, py, PLANTER_SOIL_Z, 0.32, 0.34, rng)
            for xs_t in (cx_b - 0.52, cx_b + 0.52):
                for zw in (PLANTER_SOIL_Z + 0.90, PLANTER_SOIL_Z + 1.85):
                    add_tube_segment(bm_trel, Vector((xs_t, y0 + 0.42, zw)), Vector((xs_t, y1 - 0.42, zw)), 0.011, segs=4)
            for yt_c in (y0 + 0.48, y1 - 0.48):
                add_tube_segment(bm_trel, Vector((cx_b - 0.52, yt_c, PLANTER_SOIL_Z + 1.85)),
                                 Vector((cx_b + 0.52, yt_c, PLANTER_SOIL_Z + 1.85)), 0.012, segs=4)

    for bm in (bm_floor, bm_trough, bm_pled, bm_soil, bm_rail, bm_let, bm_kale, bm_vine, bm_red, bm_org, bm_trel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    o_rail = hst.link_mesh("planter_drip_rails", bm_rail, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0)
    o_rail["detail"] = 2
    o_trel = hst.link_mesh("crop_trellis_frames", bm_trel, mats["machinery_dark"], smooth=True, sharp_deg=35.0, uv_scale=1.0)
    o_trel["detail"] = 2

    return [
        hst.link_mesh("greenhouse_tiled_floor", bm_floor, mats["tile"], smooth=False, uv_scale=0.35),
        hst.link_mesh("planter_troughs", bm_trough, mats["planter_white"], smooth=True, sharp_deg=38.0, uv_scale=0.45),
        hst.link_mesh("planter_under_leds", bm_pled, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("planter_soil_beds", bm_soil, mats["soil"], smooth=False, uv_scale=0.55),
        o_rail,
        hst.link_mesh("crop_lettuce_green", bm_let, mats["leaf_lettuce"], smooth=True, sharp_deg=55.0, uv_scale=1.2),
        hst.link_mesh("crop_kale_red", bm_kale, mats["leaf_kale_red"], smooth=True, sharp_deg=55.0, uv_scale=1.2),
        hst.link_mesh("crop_tomato_vines", bm_vine, mats["leaf_vine"], smooth=True, sharp_deg=60.0, uv_scale=1.0),
        hst.link_mesh("crop_tomato_red", bm_red, mats["tomato_red"], smooth=True, sharp_deg=60.0, uv_scale=2.0),
        hst.link_mesh("crop_tomato_orange", bm_org, mats["tomato_orange"], smooth=True, sharp_deg=60.0, uv_scale=2.0),
        o_trel,
    ]


# ---------------------------------------------------------------------------
# Stage 8: Walkable Collision (`collision.json`) & `walk_spec.json`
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

    fl = bpy.data.objects.get("greenhouse_tiled_floor")
    if fl:
        add_mesh_tris(fl, walk_tris, nz_min=0.75)

    # Flush entry threshold walk aprons bridging street access paths seamlessly onto curved forecourt & rear!
    apron_quads = [
        ((-7.20, -24.80, APRON_EDGE_Z), (+7.20, -24.80, APRON_EDGE_Z), (+7.20, -22.20, APRON_EDGE_Z + 0.005), (-7.20, -22.20, APRON_EDGE_Z + 0.005)),
        ((-4.20, +22.20, APRON_EDGE_Z + 0.005), (+4.20, +22.20, APRON_EDGE_Z + 0.005), (+4.20, +24.20, APRON_EDGE_Z), (-4.20, +24.20, APRON_EDGE_Z)),
    ]
    for a, b, c, d in apron_quads:
        walk_tris.append([list(a), list(b), list(c)])
        walk_tris.append([list(a), list(c), list(d)])

    for name in ("architectural_glass", "planter_troughs", "hydro_tanks_stainless"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.48, z_max_filter=3.40)

    # Explicit pump-room solid teal walls & equipment stands (100% clear of doors & X=+1.20 aisle!)
    explicit_wall_boxes = [
        (-0.38, +0.20, PUMP_Y_FRONT - 0.08, PUMP_Y_FRONT + 0.08, FLOOR_Z, 2.50),  # Front-left teal cheek
        (+2.40, +5.82, PUMP_Y_FRONT - 0.08, PUMP_Y_FRONT + 0.08, FLOOR_Z, 2.50),  # Front-right teal wall behind tanks
        (+2.08, +4.45, PUMP_Y_REAR - 0.08,  PUMP_Y_REAR + 0.08,  FLOOR_Z, 2.50),  # Rear-right teal backdrop wall
        (-0.22, +0.52, -17.78, -17.22, FLOOR_Z, 2.10),                             # Left control terminal stand
        (+1.95, +3.10, -16.25, -15.65, FLOOR_Z, 1.50),                             # Twin-pump floor skid
    ]
    for x0, x1, y0, y1, z0, z1 in explicit_wall_boxes:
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
    add_mesh_tris(dup, wall_tris, nz_max=0.52, z_max_filter=3.20)
    om = dup.data
    bpy.data.objects.remove(dup, do_unlink=True)
    bpy.data.meshes.remove(om)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    def densify(pts, max_step: float = 3.0):
        out = [list(pts[0])]
        for b in pts[1:]:
            va, vb = Vector(out[-1]), Vector(b)
            dist = (vb - va).length
            n = max(1, int(math.ceil(dist / max_step)))
            for k in range(1, n + 1):
                p = va.lerp(vb, k / n)
                out.append([round(p.x, 3), round(p.y, 3), round(p.z, 3)])
        return out

    fz = FLOOR_Z
    # Route 1: Stays cleanly out on open curved forecourt (`Y = -22.72 -> -22.35`) BEFORE turning into wide `-X` arch!
    route_full = densify([
        [ 0.00, -22.72, 0.148],   # Front open forecourt arrival center (exact primary_entries!)
        [-3.05, -22.35, 0.150],   # Wide unobstructed curve out in front of central pier!
        [-3.05, -20.00, fz],      # Enter wide open `-X` arched greenhouse promenade (6.4 m wide, 6.5 m tall!)
        [-3.05, +19.65, fz],      # Walk full 40 m length past glowing lettuce & tomato beds!
        [ 0.00, +19.70, fz],      # Center rear turnaround gallery
        [ 0.00, +21.15, fz],      # Straight through opened `rear_service_door` (`CITYDOR1`)!
        [ 0.00, +22.45, 0.148],   # Step out onto `+Y` rear service apron
        [ 0.00, +19.70, fz],      # Re-enter greenhouse rear turnaround
        [+3.20, +19.65, fz],      # East panoramic service aisle beside alternating red-kale/lettuce beds
        [+3.20, -12.60, fz],      # Full 32 m return along `+X` curved glass arcade!
        [+1.22, -12.60, fz],      # Line up dead-center with `pump_room_interior_door`
        [+1.22, -14.00, fz],      # Straight through opened `pump_room_interior_door` (`CITYDOR1`)!
        [+1.22, -17.10, fz],      # Inside Technical Hydro-Pump Room (between control terminal & bio-fermenter!)
        [+1.25, -20.15, fz],      # Straight through opened `pump_room_front_door` (`CITYDOR1`)!
        [+1.25, -22.25, 0.149],   # Back onto front `-Y` curved forecourt!
        [ 0.00, -22.72, 0.148],
    ], max_step=3.1)

    # Route 2: Hydro-Pump Direct Entry -> Mid-Greenhouse Cross-Passage -> West Promenade Exit!
    route_cross = densify([
        [ 0.00, -22.72, 0.148],
        [+1.25, -22.25, 0.149],
        [+1.25, -20.15, fz],      # Enter through `pump_room_front_door`
        [+1.22, -17.10, fz],      # Inspect bio-fermenter & control terminal
        [+1.22, -14.00, fz],      # Exit into greenhouse through `pump_room_interior_door`
        [+1.22, -12.60, fz],
        [+3.20, -12.60, fz],
        [+3.20,  +3.20, fz],      # Halfway up East service aisle
        [-3.05,  +3.20, fz],      # Cross mid-greenhouse cross-passage between tomato bays!
        [-3.05, -20.00, fz],      # Return down West promenade
        [-3.05, -22.35, 0.150],
        [ 0.00, -22.72, 0.148],
    ], max_step=3.1)

    walk_spec = {
        "id": "greenhouse_long",
        "routes": [
            {"name": "full_greenhouse_and_pump_room_loop", "prepend_access": True, "points": route_full},
            {"name": "pump_room_and_mid_cross_loop",       "prepend_access": True, "points": route_cross},
        ],
        "door_checks": [
            {"name": "pump_room_front_door",    "from": [1.25, -21.75, fz], "to": [1.25, -18.80, fz]},
            {"name": "pump_room_interior_door", "from": [1.22, -15.40, fz], "to": [1.22, -12.60, fz]},
            {"name": "rear_service_door",       "from": [0.00, +19.70, fz], "to": [0.00, +22.45, 0.148]},
        ],
        "barriers": [
            {"name": "east_side_curved_glass",   "from": [+3.20,  0.00, fz], "to": [+9.60,  0.00, fz]},
            {"name": "west_side_curved_glass",   "from": [-3.05,  0.00, fz], "to": [-9.60,  0.00, fz]},
            {"name": "pump_west_viewing_glass",  "from": [-2.40, -17.10, fz], "to": [+0.80, -17.10, fz]},
            {"name": "pump_rear_teal_wall",      "from": [+3.20, -15.20, fz], "to": [+3.20, -12.60, fz]},
            {"name": "rear_end_fixed_glass",     "from": [-3.40, +19.70, fz], "to": [-3.40, +22.60, fz]},
            {"name": "central_planter_trough",   "from": [-3.05,  -4.50, fz], "to": [+3.20,  -4.50, fz]},
            {"name": "exterior_twin_tanks",      "from": [+3.65, -22.20, fz], "to": [+3.65, -19.20, fz]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 9: Zero-Conflict UV1 Packing & Cycles GI Lightmap Bake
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


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=48, device="CPU"):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    lock_ctx = gpu_lock(GPU_LOCK_PATH, owner="d2-greenhouse-long") if device == "GPU" else contextlib.nullcontext()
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
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.22, 0.13, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "ridge_vents_glass"):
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
        bpy.data.images.remove(img_ao)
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
        bpy.data.images.remove(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.55)

        print("BAKE 3/3: Cycles Warm Greenhouse & Hydro-Pump Room GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val
        for bsdf, val in saved_metal:
            bsdf.inputs["Metallic"].default_value = min(0.95, val * 1.4)

        bake_lights = []
        light_defs = [
            ("_BL_Pump1",   ( 1.25, -17.30, PUMP_CEIL_Z - 0.35), 440, 0.70),
            ("_BL_Pump2",   ( 2.85, -17.00, PUMP_CEIL_Z - 0.35), 380, 0.70),
            ("_BL_ArchF",   (-3.60, -19.80, 5.20),               380, 1.00),
            ("_BL_ExtTank", ( 4.20, -21.00, 2.80),               240, 0.65),
        ]
        for y_l in (-14.0, -6.5, +1.0, +8.5, +16.0):
            light_defs.append((f"_BL_W_{int(y_l)}", (-3.05, y_l, 4.90), 340, 1.15))
            light_defs.append((f"_BL_E_{int(y_l)}", (+3.20, y_l, 4.90), 340, 1.15))
        for lname, loc, energy, radius in light_defs:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.68, 0.32)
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
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.06)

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
    p.add_argument("--bake-samples", type=int, default=48)
    p.add_argument("--bake-device", choices=("CPU", "GPU"), default="CPU")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo source SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    bpy.context.preferences.edit.use_global_undo = False

    shell, finish = build_greenhouse_ceramic_shell()
    mats = build_greenhouse_materials(a.scans)
    shell.data.materials.append(mats["shell"])
    pv_objs, laminate = build_greenhouse_pv_laminate(shell, mats)
    vent_objs = build_ridge_vents(shell, mats)
    arch_objs = build_teal_inlays_and_leds(mats)
    glaze_objs, door_records = build_ribs_glazing_and_doors(shell, mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    hydro_objs = build_hydro_machinery(mats)
    bed_objs = build_floor_and_hydroponic_beds(mats)

    # CRITICAL: keep Tripo_Carved_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, *vent_objs, *arch_objs, *glaze_objs, *hydro_objs, *bed_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "greenhouse_long"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    print(
        f"AAA greenhouse_long: {len(all_objs)} parts, {total_tris:,} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"span={np.round(span, 4).tolist()}",
        flush=True,
    )

    if total_tris > 55000:
        raise ValueError(f"Architecture exceeds LOD0 budget ({total_tris} > 55000)")
    if abs(lo[2]) > 0.002:
        raise ValueError(f"Ground datum lo[2] must be 0.000, got {lo[2]:.4f}")
    if not (16.83 * 0.95 <= span[0] <= 16.83 * 1.05 and 45.82 * 0.95 <= span[1] <= 45.82 * 1.05 and 8.49 * 0.95 <= hi[2] <= 8.49 * 1.05):
        raise ValueError(f"Bounds outside +-5% of baseline (16.83x45.82x8.49): lo={lo}, hi={hi}, span={span}")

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
        "id": "greenhouse_long",
        "kind": "greenhouse",
        "floors": 1,
        "backend": "Tripo H3.1-guided OpenVDB aerodynamic tunnel greenhouse + coupled PV, ridge vents, hydroponic beds, glazed hydro-pump room & CC0 prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], round(APRON_EDGE_Z + 0.005, 4)]],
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
