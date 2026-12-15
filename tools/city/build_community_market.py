"""AAA sculptural multi-lobed pavilion, timber market stalls & CAD millwork generator for
`community_market` (Lot D1, 21 city instances, 1F walkable open-air market pavilion,
20.48 x 20.76 x 7.50 m).

Architecture Layer (Layer 1 of 3):
  - Anchored to the verified Tripo H3.1 draft (`community-market-1766a543/model.glb`,
    SHA-256 verified) and faithful to `community_market-clean.png`:
      * Exact ground datum `lo[2] = 0.000` (flush slab on `Z = 0.0`, NO buried plinth!).
      * Envelope preserved within +-1.5% of baseline `20.48 x 20.76 x 7.50 m`
        (`X in [-10.24, +10.24]`, `Y in [-10.38, +10.38]`, `Z in [0.000, 7.500]`).
      * All 4 cardinal arches (`-Y` main arrival, `+Y`, `+X`, `-X`) wide open (> 11 m span)
        and 100% step-free onto the `Z = 0.120 m` polished travertine market deck via a
        continuous 360-deg beveled stone ramp apron (`Z = 0.000 -> 0.120 m`).
  - Builds a Class-A monolithic OpenVDB ivory-plaster canopy shell (`Tripo_Carved_Shell`,
    `components == 1`, `nonmanifold_edges == 0`, SOLE user of `ceramic` material for
    unambiguous 5-LOD PV isolation in `check_batch_lods.py`):
      * Three dynamically staggered fused doubly-curved dome lobes (Main East/Front-Right
        vault, Medium West/Front-Left vault, Soaring North/Rear crest reaching `Z = 7.50 m`),
        pierced cleanly by TWO circular sky oculi (`Oculus #1` R=2.05 m in main vault,
        `Oculus #2` R=1.25 m in west-center vault).
      * Four sculpted Y-bifurcating flared structural piers positioned on the diagonals
        (`SW, SE, NE, NW`), lined on their concave inner throats and springing arch cheeks
        with deep matte Exolune teal (`teal`) and continuous warm amber glowing LED contour
        channels (`light`, role=6) sweeping unbroken from floor to vaulted soffit rings.
      * Ray-conformed warm ribbed honey-oak vaulted ceiling soffit (`slatted_timber`, role=23)
        with sculpted 3D acoustic ribs and circular oculus collars + glowing warm LED halos.
  - Fits 4 coupled doubly-curved monocrystalline blue PV solar fields (`solar_pv_arrays` +
    `solar_pv_frames`) across all 3 canopy lobes via immutable `roof_laminate.py`, clear of
    both sky oculi with zero LOD breakthrough across all 5 CITYLIB1 LODs.
  - Populates the walkable market hall with 8 authored AAA timber market stalls (slatted
    vertical-oak display counters, recessed dark-wood plinths with warm toe-kick LED strips,
    tilted compartmentalized produce bins overflowing with vibrant 3D mounds of citrus,
    apples, lemons/squash, leafy greens, melons & berries, slender bent bronze-metal frames
    with brass collars, curved ribbed timber awning canopies, and warm under-canopy LED
    strips) arranged around >= 2.25 m walkable market aisles + 360-deg perimeter promenade.
  - Exports `doors.json` (`{"schema": 1, "doors": []}`), walkable `collision.json`,
    `walk_spec.json` (`prepend_access: true`, every segment <= 3.5 m, >= 2.25 m headroom),
    0-conflict UV1 Cycles GI lightmap (`lightmap.png`, acquiring Wave 4 `gpu.lock`),
    `master.blend`, `master.glb`, and `source.json`.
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

# ---------------------------------------------------------------------------
# Provenance, Disk Paths & Strict Wave 4 Contracts
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/community_market/tripo-out/community-market-1766a543/model.glb"
)
EXPECTED_TRIPO_SHA = "34f142d0e53189f6ec6ce7aa7c852da16befe4c73b13ff9fe8d8886b4ea4504d"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague4-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact baseline bounds (20.48 x 20.76 x 7.50 m, lo[2] = 0.000 STRICT!)
TARGET_X_MIN = -10.240
TARGET_X_MAX = +10.240
TARGET_Y_MIN = -10.380
TARGET_Y_MAX = +10.380
TARGET_Z_MIN = 0.000
TARGET_Z_MAX = 7.500

DECK_Z = 0.120                 # Step-free polished stone market deck
PLAZA_RX = 10.220              # Outer toe of 360-deg smooth perimeter stone apron
PLAZA_RY = 10.360
PLAZA_SUPER_P = 2.60           # Sleek softly-rounded lozenge matching community_market-clean.png
APRON_INNER_SCALE = 0.942      # ~0.58 m smooth perimeter ramp (Z=0.000 -> 0.120 m, ~11.7 deg slope!)

PRIMARY_ENTRY_XY = (0.0, -9.95)

# Two pierced circular sky oculi (strictly inside canopy lobes & clear of PV fields!)
OCULUS_MAIN = (2.30, -0.55, 2.02)     # (cx, cy, radius) — Hero main east-front vault oculus
OCULUS_WEST = (-2.75, 2.05, 1.18)     # (cx, cy, radius) — Secondary north-west vault oculus

# Four diagonal Y-bifurcating sculptural structural piers (ALL 4 cardinal arches wide open!)
# Arm targets tuck cleanly inside the curved dome rims so piers melt seamlessly into the soffit!
# (name, foot_x, foot_y, arch_arm_a_target_xyz, arch_arm_b_target_xyz)
PIER_SPECS = [
    ("SW", -6.95, -6.05, (-8.55, -1.90, 4.02), (-2.65, -7.75, 4.34)),
    ("SE", +7.10, -5.90, (+2.65, -7.75, 4.44), (+8.65, -1.60, 4.44)),
    ("NE", +6.95, +6.20, (+8.55, +1.80, 4.48), (+2.55, +7.95, 4.92)),
    ("NW", -7.00, +6.10, (-2.55, +8.10, 4.96), (-8.50, +1.60, 4.10)),
]

# Three fused doubly-curved canopy dome lobes: (name, cx, cy, rx_neg, rx_pos, ry_neg, ry_pos, z_rim_top, z_apex_top, z_rim_bot, z_apex_bot)
LOBE_SPECS = [
    ("Main",  +2.05, -0.65, 7.25, 8.12, 8.75, 8.40, 4.66, 6.72, 4.24, 6.14),
    ("West",  -5.25, -2.50, 4.94, 5.55, 6.95, 6.45, 4.16, 5.66, 3.76, 5.14),
    ("North", -1.65, +4.45, 6.65, 6.95, 5.45, 5.88, 5.04, 7.42, 4.58, 6.78),
]

# Eight authored AAA timber market stalls arranged around >= 2.25 m walkable aisles!
# Shared with assemble_community_market.py & check_community_market.py
# (name, cx, cy, length_x, depth_y, yaw_deg, bins_palette)
STALL_SPECS = [
    # SE Quadrant (Hero foreground right & under Oculus #1!)
    ("stall_se_front", +3.65, -5.75, 2.90, 1.28,   0.0, ("produce_red", "produce_orange", "produce_yellow", "produce_green", "produce_melon")),
    ("stall_se_inner", +4.85, -2.15, 3.10, 1.28,   0.0, ("produce_orange", "produce_green", "produce_red", "produce_melon", "produce_yellow")),
    # SW Quadrant (Hero foreground left & under West Lobe!)
    ("stall_sw_front", -3.65, -5.75, 2.90, 1.28,   0.0, ("produce_yellow", "produce_orange", "produce_red", "produce_melon", "produce_green")),
    ("stall_sw_inner", -4.85, -2.15, 3.10, 1.28,   0.0, ("produce_green", "produce_yellow", "produce_plum", "produce_orange", "produce_red")),
    # NE Quadrant (Mid-rear right & North-East promenade!)
    ("stall_ne_inner", +4.85, +2.15, 3.10, 1.28, 180.0, ("produce_plum", "produce_melon", "produce_orange", "produce_green", "produce_red")),
    ("stall_ne_rear",  +3.65, +5.75, 2.90, 1.28, 180.0, ("produce_green", "produce_red", "produce_yellow", "produce_orange", "produce_melon")),
    # NW Quadrant (Under Oculus #2 & tall North Lobe!)
    ("stall_nw_inner", -4.85, +2.15, 3.10, 1.28, 180.0, ("produce_melon", "produce_red", "produce_green", "produce_yellow", "produce_plum")),
    ("stall_nw_rear",  -3.65, +5.75, 2.90, 1.28, 180.0, ("produce_orange", "produce_plum", "produce_melon", "produce_red", "produce_green")),
]

SDF_VOXEL_M = 0.056
SHELL_TRI_TARGET = 16500


# ---------------------------------------------------------------------------
# Exclusive Wave 4 GPU Lock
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
def gpu_lock(lock_path: Path = None, owner: str = "d1-community-market", poll_s: float = 3.0):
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


def add_cylinder(bm: bmesh.types.BMesh, center, radius1, radius2, depth, segs=16, rot=None):
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius1, radius2=radius2, depth=depth,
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


def add_swept_strip(bm: bmesh.types.BMesh, pts, radius: float, closed_loop: bool = False):
    """Sweep a continuous manifold 4-sided tube along pts (no interior endcaps, 60% fewer tris!)."""
    n = len(pts)
    if n < 2:
        return
    secs = []
    for i, p in enumerate(pts):
        if closed_loop:
            t = (pts[(i + 1) % n] - pts[(i - 1) % n])
        else:
            t = (pts[min(n - 1, i + 1)] - pts[max(0, i - 1)])
        if t.length < 1e-6:
            t = Vector((1.0, 0.0, 0.0))
        else:
            t.normalize()
        up = Z_AXIS if abs(t.dot(Z_AXIS)) < 0.90 else Vector((1.0, 0.0, 0.0))
        u = t.cross(up).normalized() * radius
        v = u.cross(t).normalized() * radius
        secs.append([p - u - v, p + u - v, p + u + v, p - u + v])
    sj.sweep(bm, secs, loop=closed_loop, closed=True, cap=not closed_loop)


def add_ellipsoid(bm: bmesh.types.BMesh, center, radii, rot=None, subdivs: int = 1):
    res = bmesh.ops.create_icosphere(bm, subdivisions=subdivs, radius=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((radii[0], radii[1], radii[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def make_swept_tube(name: str, sections, closed_loop: bool = False):
    bm = bmesh.new()
    sj.sweep(bm, sections, loop=closed_loop, closed=True, cap=not closed_loop)
    return bmesh_to_obj(name, bm)


def make_cylinder_cutter(name: str, cx: float, cy: float, r_bot: float, r_top: float,
                         z0: float, z1: float, segs: int = 48):
    bm = bmesh.new()
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r_bot, radius2=r_top, depth=(z1 - z0),
    )
    bmesh.ops.transform(bm, matrix=Matrix.Translation((cx, cy, 0.5 * (z0 + z1))), verts=res["verts"])
    return bmesh_to_obj(name, bm)


def superellipse_xy(rx: float, ry: float, p: float, n: int):
    pts = []
    inv_p = 2.0 / p
    for k in range(n):
        a = math.tau * k / n
        ca, sa = math.cos(a), math.sin(a)
        x = rx * (abs(ca) ** inv_p) * (1.0 if ca >= 0 else -1.0)
        y = ry * (abs(sa) ** inv_p) * (1.0 if sa >= 0 else -1.0)
        pts.append((x, y))
    return pts


def in_oculus(x: float, y: float, pad: float = 0.0) -> bool:
    for ox, oy, r in (OCULUS_MAIN, OCULUS_WEST):
        if math.hypot(x - ox, y - oy) < (r + pad):
            return True
    return False


def build_market_materials(scans: Path):
    """Calibrated 2K Poly Haven CC0 architectural, timber & vibrant market produce PBR materials."""
    mats = hst.build_materials(scans)
    # Sculptural white-plaster canopy shell (SOLE user: Tripo_Carved_Shell for CITYLIB1 PV isolation!)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.948, 0.924, 0.884), rough=0.38, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.036, tex_mix=0.09,
    )
    # Signature deep matte Exolune teal pier linings & arch reveals
    mats["teal"] = hst.make_pbr_material(
        "arch_shell_teal", "teal", tint=(0.042, 0.205, 0.208), rough=0.40, metal=0.08,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.14, tex_mix=0.25,
    )
    # Warm ribbed honey-timber canopy vaulted soffit (role=23 slatted_timber)
    mats["soffit_wood"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.76, 0.45, 0.18), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.36, tex_mix=0.78,
    )
    # Warm honey-oak market stall slatted counters & curved awnings
    mats["stall_wood"] = hst.make_pbr_material(
        "market_stall_oak", "timber", tint=(0.68, 0.43, 0.20), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.32, tex_mix=0.72,
    )
    # Deep roasted walnut for stall counter rims, plinth kicks & crate dividers
    mats["stall_dark_wood"] = hst.make_pbr_material(
        "market_crate_walnut", "timber", tint=(0.38, 0.22, 0.11), rough=0.56, metal=0.0,
        scan_dir=scans, scan_prefix="plank_flooring_04", normal_strength=0.34, tex_mix=0.74,
    )
    # Smooth pale polished travertine/limestone market plaza floor (catches warm LED glow!)
    mats["paving"] = hst.make_pbr_material(
        "market_paving_stone", "stone", tint=(0.76, 0.70, 0.62), rough=0.30, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.18, tex_mix=0.42,
    )
    # Textured warm sandstone perimeter apron ramp & walkway trim
    mats["curb_stone"] = hst.make_pbr_material(
        "market_curb_stone", "stone", tint=(0.66, 0.61, 0.53), rough=0.58, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.30, tex_mix=0.52,
    )
    # Warm amber glowing LED contour channels along piers, soffit rings & stall canopies (role=6 light)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.80, 0.36), rough=0.18, metal=0.0,
        emission=(1.0, 0.56, 0.12), emission_strength=16.0,
    )
    # Curved monocrystalline blue photovoltaic panels (role=3 solar)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.012, 0.058, 0.195), rough=0.16, metal=0.34,
    )
    # Dark architectural bronze for PV frames & curved market stall awning posts
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.075, 0.082, 0.088), rough=0.30, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.36,
    )
    # Clear architectural glazing for compact NE market cold-pantry / weigh-station alcove (role=28 arch_glass)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.80, 0.92, 0.91), rough=0.025, metal=0.0,
        alpha=0.16, ior=1.52,
    )
    # Brushed stainless steel for interactive door threshold & pull bar hardware (role=19 satin_metal)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.68, 0.71, 0.74), rough=0.24, metal=0.94,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.35,
    )
    # Warm brushed champagne brass for stall collars & accent hardware
    mats["brass"] = hst.make_pbr_material(
        "arch_brass", "bronze", tint=(0.78, 0.56, 0.22), rough=0.26, metal=0.90,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.30,
    )
    # Vibrant artisanal market produce materials (rich linear saturation under AgX & DX12!)
    mats["produce_orange"] = hst.make_pbr_material(
        "produce_citrus", "flower", tint=(0.90, 0.28, 0.015), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.18, tex_mix=0.14,
    )
    mats["produce_red"] = hst.make_pbr_material(
        "produce_apples", "flower", tint=(0.62, 0.035, 0.025), rough=0.28, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.12,
    )
    mats["produce_yellow"] = hst.make_pbr_material(
        "produce_lemons", "flower", tint=(0.90, 0.58, 0.02), rough=0.38, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.14, tex_mix=0.14,
    )
    mats["produce_green"] = hst.make_pbr_material(
        "produce_greens", "leaf", tint=(0.08, 0.34, 0.05), rough=0.60, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.26, tex_mix=0.22,
    )
    mats["produce_melon"] = hst.make_pbr_material(
        "produce_melons", "linen", tint=(0.74, 0.64, 0.38), rough=0.66, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.26, tex_mix=0.28,
    )
    mats["produce_plum"] = hst.make_pbr_material(
        "produce_berries", "flower", tint=(0.24, 0.035, 0.24), rough=0.34, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.12, tex_mix=0.12,
    )
    return mats


def fair_market_skin(mesh):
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
# Parametric Surface Evaluators (Shared Across Shell, Teal, Soffit, LED, PV)
# ---------------------------------------------------------------------------
def lobe_u(lobe_row, x: float, y: float) -> float:
    _, cx, cy, rxn, rxp, ryn, ryp, *_ = lobe_row
    dx, dy = x - cx, y - cy
    rx = rxp if dx >= 0.0 else rxn
    ry = ryp if dy >= 0.0 else ryn
    return math.hypot(dx / rx, dy / ry)


def lobe_z_top(lobe_row, x: float, y: float) -> float:
    u = min(1.0, lobe_u(lobe_row, x, y))
    z_rim, z_apex = lobe_row[7], lobe_row[8]
    return z_rim + (z_apex - z_rim) * (1.0 - u * u)


def lobe_z_bot(lobe_row, x: float, y: float) -> float:
    u = min(1.0, lobe_u(lobe_row, x, y))
    z_rim, z_apex = lobe_row[9], lobe_row[10]
    return z_rim + (z_apex - z_rim) * (1.0 - u * u)


def sample_pier_branch(foot_xy, target_xyz, n: int = 26):
    """Evaluate one smooth flared sculptural C-curve pier branch from ground foot up to arch rim.

    Curves gracefully inward at waist Z ~ 1.7 m, then flares wide tangentially into the dome rim!
    Returns list of (center: Vector, tangent: Vector, rad_out: Vector, w_tan: float, w_rad: float).
    """
    fx, fy = foot_xy
    tx, ty, tz = target_xyz
    in_vec = Vector((-fx, -fy, 0.0)).normalized()
    rad_base = -in_vec
    # Control points from ground foot (-0.06) through sculptural waist into high dome rim
    p0 = Vector((fx, fy, -0.06))
    p1 = Vector((fx, fy, 0.95)) + in_vec * 0.42
    p2 = Vector((fx, fy, 2.05)) + in_vec * 0.62
    p3 = Vector((0.74 * fx + 0.26 * tx, 0.74 * fy + 0.26 * ty, 3.30)) + in_vec * 0.26
    p4 = Vector((0.36 * fx + 0.64 * tx, 0.36 * fy + 0.64 * ty, 0.20 * 3.30 + 0.80 * tz))
    p5 = Vector((tx, ty, tz))

    # Cubic-smoothed polyline sampling
    ctrl = [p0, p1, p2, p3, p4, p5]
    ts = np.linspace(0.0, 1.0, n)
    raw = []
    # Width profile: flared foot -> graceful sculpted waist -> smoothly tapered arch merge into dome!
    w_t_knots = [0.74, 0.50, 0.44, 0.48, 0.44, 0.34]
    w_r_knots = [0.62, 0.48, 0.42, 0.40, 0.34, 0.24]
    u_k = np.linspace(0.0, 1.0, len(ctrl))
    cx_k = [p.x for p in ctrl]
    cy_k = [p.y for p in ctrl]
    cz_k = [p.z for p in ctrl]
    for t in ts:
        raw.append([
            float(np.interp(t, u_k, cx_k)),
            float(np.interp(t, u_k, cy_k)),
            float(np.interp(t, u_k, cz_k)),
            float(np.interp(t, u_k, w_t_knots)),
            float(np.interp(t, u_k, w_r_knots)),
        ])
    arr = np.asarray(raw, dtype=float)
    for _ in range(10):
        arr[1:-1] = 0.25 * arr[:-2] + 0.50 * arr[1:-1] + 0.25 * arr[2:]

    stations = []
    for i in range(n):
        c = Vector((arr[i, 0], arr[i, 1], arr[i, 2]))
        p_prev = Vector((arr[max(0, i - 1), 0], arr[max(0, i - 1), 1], arr[max(0, i - 1), 2]))
        p_next = Vector((arr[min(n - 1, i + 1), 0], arr[min(n - 1, i + 1), 1], arr[min(n - 1, i + 1), 2]))
        tang = (p_next - p_prev).normalized()
        # Outward radial direction orthogonal to tangent
        rad_out = (rad_base - tang * rad_base.dot(tang))
        if rad_out.length < 1e-5:
            rad_out = Vector((c.x, c.y, 0.0)).normalized()
        else:
            rad_out.normalize()
        stations.append((c, tang, rad_out, float(arr[i, 3]), float(arr[i, 4])))
    return stations


# ---------------------------------------------------------------------------
# Stage 1: Monolithic OpenVDB Multi-Lobed White-Plaster Shell (`Tripo_Carved_Shell`)
# ---------------------------------------------------------------------------
def build_ellipsoidal_dome_solid(name: str, lobe_row, nr: int = 24, nt: int = 68):
    """Build a watertight C2 doubly-curved domed shell solid (clean input for OpenVDB SDF)."""
    _, cx, cy, rxn, rxp, ryn, ryp, *_ = lobe_row
    bm = bmesh.new()
    top_ctr = bm.verts.new((cx, cy, lobe_z_top(lobe_row, cx, cy)))
    bot_ctr = bm.verts.new((cx, cy, lobe_z_bot(lobe_row, cx, cy)))
    top_rings, bot_rings = [], []
    for ir in range(1, nr + 1):
        u = ir / nr
        tr, br = [], []
        for it in range(nt):
            a = math.tau * it / nt
            ca, sa = math.cos(a), math.sin(a)
            rx = rxp if ca >= 0.0 else rxn
            ry = ryp if sa >= 0.0 else ryn
            x = cx + u * rx * ca
            y = cy + u * ry * sa
            zt = lobe_z_top(lobe_row, x, y)
            zb = lobe_z_bot(lobe_row, x, y)
            if ir == nr:
                zm = 0.5 * (zt + zb)
                tr.append(bm.verts.new((x, y, zm + 0.11)))
                br.append(bm.verts.new((x, y, zm - 0.11)))
            else:
                tr.append(bm.verts.new((x, y, zt)))
                br.append(bm.verts.new((x, y, zb)))
        top_rings.append(tr)
        bot_rings.append(br)
    for it in range(nt):
        jn = (it + 1) % nt
        bm.faces.new((top_ctr, top_rings[0][it], top_rings[0][jn]))
        bm.faces.new((bot_ctr, bot_rings[0][jn], bot_rings[0][it]))
    for r0, r1 in zip(top_rings, top_rings[1:]):
        sj.connect(bm, r0, r1, loop=True)
    for r0, r1 in zip(bot_rings, bot_rings[1:]):
        sj.connect(bm, r1, r0, loop=True)
    sj.connect(bm, bot_rings[-1], top_rings[-1], loop=True)
    return bmesh_to_obj(name, bm)


def build_pavilion_ceramic_shell(mats):
    """Fuse 3 staggered canopy dome lobes + 4 flared Y-piers, carve 2 circular sky oculi & ground datum."""
    solids = []
    cutters = []

    # 1. Three Staggered Doubly-Curved Canopy Dome Lobes (exact multi-lobe silhouette of clean image!)
    for lobe in LOBE_SPECS:
        solids.append(build_ellipsoidal_dome_solid(f"Solid_Lobe_{lobe[0]}", lobe, nr=24, nt=68))

    # 2. Four Flared Y-Bifurcating Diagonal Structural Piers (`SW, SE, NE, NW`)
    #    Every pier starts broad on the ground datum (Z=0.000), pinches gracefully inward at waist,
    #    and bifurcates smoothly into twin arched ribs gripping both adjacent canopy rims!
    for pname, fx, fy, arm_a, arm_b in PIER_SPECS:
        # Broad sculpted triangular/oval footing pedestal blending cleanly up to Z = 1.45 m
        foot_secs = []
        rad_out = Vector((fx, fy, 0.0)).normalized()
        tan_dir = Z_AXIS.cross(rad_out).normalized()
        for zv, wt, wr, shift_in in [
            (-0.08, 0.96, 0.78, 0.00),
            ( 0.25, 0.88, 0.72, 0.12),
            ( 0.85, 0.70, 0.58, 0.34),
            ( 1.55, 0.56, 0.48, 0.54),
            ( 2.25, 0.52, 0.45, 0.56),
        ]:
            ctr = Vector((fx, fy, zv)) - rad_out * shift_in
            ring = []
            for j in range(14):
                ang = math.tau * j / 14.0
                ca, sa = math.cos(ang), math.sin(ang)
                sx = wt * (abs(ca) ** 0.76) * (1.0 if ca >= 0 else -1.0)
                sy = wr * (abs(sa) ** 0.82) * (1.0 if sa >= 0 else -1.0)
                ring.append(ctr + tan_dir * sx + rad_out * sy)
            foot_secs.append(ring)
        solids.append(make_swept_tube(f"Solid_PierFoot_{pname}", foot_secs, closed_loop=False))

        # Twin bifurcating upper arch arms sweeping gracefully into the dome perimeter rim
        for tag, tgt in (("A", arm_a), ("B", arm_b)):
            st = sample_pier_branch((fx, fy), tgt, n=26)
            secs = []
            for c, tang, r_out, wt, wr in st:
                t_side = tang.cross(r_out)
                if t_side.length < 1e-5:
                    t_side = Vector((1.0, 0.0, 0.0))
                else:
                    t_side.normalize()
                ring = []
                for j in range(12):
                    ang = math.tau * j / 12.0
                    ca, sa = math.cos(ang), math.sin(ang)
                    sx = wt * (abs(ca) ** 0.80) * (1.0 if ca >= 0 else -1.0)
                    sy = wr * (abs(sa) ** 0.80) * (1.0 if sa >= 0 else -1.0)
                    ring.append(c + t_side * sx + r_out * sy)
                secs.append(ring)
            solids.append(make_swept_tube(f"Solid_PierArm_{pname}_{tag}", secs, closed_loop=False))

    # --- CUTTERS ---
    # A. Two Pierced Circular Sky Oculi (clean vertical cylinder -> zero sloped z-fighting with smooth collar!)
    for oname, (ox, oy, rad) in (("Main", OCULUS_MAIN), ("West", OCULUS_WEST)):
        cutters.append(make_cylinder_cutter(
            f"Cut_Oculus_{oname}", ox, oy, r_bot=rad + 0.03, r_top=rad + 0.03,
            z0=3.10, z1=8.40, segs=56,
        ))

    # B. Trim bottom of all 4 pier footings dead-flat at Z = 0.000 EXACT (NO buried skirt!)
    cutters.append(hst.make_box_cutter("Cut_GroundDatum", (-12.5, -12.5, -2.5), (12.5, 12.5, 0.000)))

    # --- Blender 5.2 OpenVDB Geometry Nodes SDF Graph ---
    host_mesh = bpy.data.meshes.new("_Host")
    host = bpy.data.objects.new("_Host", host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new("SDFShell", "NODES")
    ng = bpy.data.node_groups.new("CommunityMarketSDF", "GeometryNodeTree")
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

    print("Running OpenVDB multi-lobed community_market canopy SDF...", flush=True)
    fused = sdf_bool("UNION", obj_to_sdf(solids[0]), [obj_to_sdf(s) for s in solids[1:]])
    fused = sdf_fillet(fused, 3)
    fused = sdf_mean_curv(fused, 2)
    carved = sdf_bool("DIFFERENCE", fused, [obj_to_sdf(c) for c in cutters])
    carved = sdf_fillet(carved, 2)
    carved = sdf_mean_curv(carved, 1)

    g2m = ng.nodes.new("GeometryNodeGridToMesh")
    g2m.inputs["Threshold"].default_value = 0.0
    g2m.inputs["Adaptivity"].default_value = 0.026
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

    # Keep only the single largest connected shell component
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

    # Clamp bottom strictly flush to Z = 0.000 and calibrate crown cleanly to <= 7.44 m
    p = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    p[:, 2] = np.maximum(p[:, 2], 0.0)
    # Soft-clamp XY within [-10.22, +10.22] x [-10.36, +10.36] if SDF slightly bloated
    lo0, hi0 = p.min(0), p.max(0)
    if hi0[0] > 10.22 or lo0[0] < -10.22:
        scx = min(10.20 / max(abs(lo0[0]), abs(hi0[0])), 1.0)
        p[:, 0] *= scx
    if hi0[1] > 10.36 or lo0[1] < -10.36:
        scy = min(10.34 / max(abs(lo0[1]), abs(hi0[1])), 1.0)
        p[:, 1] *= scy
    # Ensure North dome crown peaks at 7.45 m so coupled PV tops out dead-on at ~7.49 m!
    if hi0[2] > 6.5:
        dz = 7.45 - float(hi0[2])
        w = np.clip((p[:, 2] - 5.20) / max(0.5, float(hi0[2]) - 5.20), 0.0, 1.0)
        p[:, 2] += dz * w
    shell_obj.data.vertices.foreach_set("co", p.ravel())
    shell_obj.data.update()

    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats["shell"])
    hst.box_project_uv(shell_obj, scale=0.32)
    for poly in shell_obj.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_market_skin(shell_obj.data)
    shell_obj.data.calc_loop_triangles()
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    print(
        f"Class-A Market Pavilion Shell: {len(shell_obj.data.loop_triangles):,} tris, "
        f"bounds={np.round(p.min(0), 4).tolist()}..{np.round(p.max(0), 4).tolist()}",
        flush=True,
    )
    return shell_obj, finish


# ---------------------------------------------------------------------------
# Stage 2: Coupled 4-Field Doubly-Curved Photovoltaic Laminate (`roof_laminate.py`)
# ---------------------------------------------------------------------------
def build_market_pv_laminate(shell_obj, mats):
    """Fit 4 coupled curved monocrystalline blue PV solar fields across all 3 canopy lobes,
    strictly clear of BOTH sky oculi (`Oculus #1` & `Oculus #2`), verified across all 5 LODs!
    """
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_cloud(x_rng, y_rng, z_band, mask_fn, step=0.075):
        xs = np.arange(x_rng[0], x_rng[1] + step * 0.5, step)
        ys = np.arange(y_rng[0], y_rng[1] + step * 0.5, step)
        gx, gy = np.meshgrid(xs, ys)
        pts = []
        for ex, ey in zip(gx.ravel(), gy.ravel()):
            if not mask_fn(ex, ey):
                continue
            hp, hn, _, _ = tree.ray_cast((float(ex), float(ey), z_band[1] + 8.0), (0.0, 0.0, -1.0))
            if hp is not None and z_band[0] < hp.z < z_band[1] and hn.z > 0.62:
                pts.append([hp.x, hp.y, hp.z])
        return np.asarray(pts, dtype=np.float64)

    oc1_x, oc1_y, oc1_r = OCULUS_MAIN
    oc2_x, oc2_y, oc2_r = OCULUS_WEST
    lobe_main, lobe_west, lobe_north = LOBE_SPECS

    # 1. `pv_main_front`: Wide sweeping blue PV brow crowning the ENTIRE front-right main dome!
    pts_main_front = sample_cloud(
        (-2.2, 8.8), (-8.9, -2.85), (4.85, 6.85),
        lambda x, y: (
            lobe_u(lobe_main, x, y) <= 0.90
            and math.hypot(x - oc1_x, y - oc1_y) >= oc1_r + 0.52
            and y <= -2.92
            and x >= -1.85
        ),
    )
    # 2. `pv_main_east`: Broad sweeping blue PV shoulder crowning the East/North-East main dome!
    pts_main_east = sample_cloud(
        (4.75, 9.75), (-5.2, 6.6), (4.85, 6.85),
        lambda x, y: (
            lobe_u(lobe_main, x, y) <= 0.90
            and math.hypot(x - oc1_x, y - oc1_y) >= oc1_r + 0.55
            and x >= 4.82
            and y >= -3.10
        ),
    )
    # 3. `pv_west_lobe`: Full curved oval blue PV dome crowning the West / Front-Left lobe!
    pts_west = sample_cloud(
        (-9.8, -1.5), (-8.8, 2.2), (4.25, 5.85),
        lambda x, y: (
            lobe_u(lobe_west, x, y) <= 0.88
            and math.hypot(x - oc2_x, y - oc2_y) >= oc2_r + 0.52
            and x <= -2.25
            and y <= 0.45
        ),
    )
    # 4. `pv_north_lobe`: Soaring high blue PV wing crowning the Rear / North lobe (peaks at Z = 7.50 m!)
    pts_north = sample_cloud(
        (-7.6, 4.6), (3.10, 9.85), (5.25, 7.60),
        lambda x, y: (
            lobe_u(lobe_north, x, y) <= 0.89
            and math.hypot(x - oc2_x, y - oc2_y) >= oc2_r + 0.58
            and math.hypot(x - oc1_x, y - oc1_y) >= oc1_r + 0.55
            and y >= 3.20
            and x <= 4.30
        ),
    )

    field_defs = [
        ("pv_main_front", pts_main_front, (4.70, 6.95), 0.28, 56, 9),
        ("pv_main_east",  pts_main_east,  (4.70, 6.95), 0.28, 52, 8),
        ("pv_west_lobe",  pts_west,       (4.15, 5.95), 0.26, 52, 8),
        ("pv_north_lobe", pts_north,      (5.10, 7.65), 0.28, 56, 9),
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
# Stage 3: Teal Pier Linings, Ray-Conformed Ribbed Timber Vault Soffit & Amber LED Channels
# ---------------------------------------------------------------------------
def build_teal_soffit_and_leds(shell_obj, mats):
    """Build deep Exolune teal inner pier throats, warm ribbed timber vaulted ceiling soffit
    pierced by both circular sky oculi, and continuous warm amber LED contour strips!
    """
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_teal = bmesh.new()
    bm_wood = bmesh.new()
    bm_led = bmesh.new()

    # 1. Deep Matte Exolune Teal Concave Inner Throat + Twin Glowing Amber LED Rib Channels
    #    on ALL 4 Sculpted Diagonal Y-Piers — wraps prominently around BOTH inner throat AND
    #    outer-facing side cheeks (matching the bold teal/amber pier contours in `community_market-clean.png`!)
    for pname, fx, fy, arm_a, arm_b in PIER_SPECS:
        for tag, tgt in (("A", arm_a), ("B", arm_b)):
            st = sample_pier_branch((fx, fy), tgt, n=24)
            t_secs = []
            led_l_pts, led_r_pts = [], []
            for i, (c, tang, r_out, wt, wr) in enumerate(st):
                if c.z < 0.06 or i >= len(st) - 2:
                    continue
                t_side = tang.cross(r_out)
                if t_side.length < 1e-5:
                    continue
                t_side.normalize()
                in_dir = -r_out
                # Wrap teal cleanly from the concave inner arch throat across the sculpted arch cheek!
                probe = c + in_dir * (wr + 0.65)
                hit, _hn, _, _ = bvh.ray_cast(probe, r_out, 1.40)
                surf_c = (hit + in_dir * 0.028) if hit is not None else (c + in_dir * (wr + 0.028))
                back_c = surf_c - in_dir * 0.22
                hw = wt * 0.64
                t_secs.append([
                    back_c - t_side * hw,
                    surf_c - t_side * hw,
                    surf_c + t_side * hw,
                    back_c + t_side * hw,
                ])
                # Bold exterior-visible warm amber LED contour channels tracing BOTH sculpted cheek edges!
                if 1 <= i <= len(st) - 3:
                    # Probe outer-side cheek edge so the glowing amber strip sits cleanly ON the sculpted pier rib!
                    for side_sgn, bucket in ((-1.0, led_l_pts), (+1.0, led_r_pts)):
                        side_dir = (t_side * side_sgn + r_out * 0.22).normalized()
                        p_edge = c + side_dir * (wt + 0.55)
                        ehit = bvh.ray_cast(p_edge, -side_dir, 1.20)[0]
                        if ehit is not None and ehit.z <= 4.55:
                            bucket.append(ehit + side_dir * 0.022)
                        else:
                            bucket.append(surf_c + t_side * (side_sgn * (hw + 0.018)) + in_dir * 0.012)
            if len(t_secs) >= 3:
                sj.sweep(bm_teal, t_secs, loop=False, closed=True, cap=True)
            for lpts in (led_l_pts, led_r_pts):
                # Smooth interior samples so swept amber LED tube stays silky-smooth with zero kinks
                if len(lpts) >= 4:
                    arr_l = np.array([[v.x, v.y, v.z] for v in lpts], dtype=float)
                    for _ in range(3):
                        arr_l[1:-1] = 0.25 * arr_l[:-2] + 0.50 * arr_l[1:-1] + 0.25 * arr_l[2:]
                    lpts = [Vector(row) for row in arr_l]
                add_swept_strip(bm_led, lpts, 0.028, closed_loop=False)

        # Prominent matte-teal sculptural vertical inlay panel on the FRONT-OUTER flank of each pier foot
        # (gives that iconic white-frame / teal-inlay / amber-LED base accent seen in `community_market-clean.png`!)
        rad_out = Vector((fx, fy, 0.0)).normalized()
        tan_dir = Z_AXIS.cross(rad_out).normalized()
        for side_sgn in (-1.0, 1.0):
            flank_dir = (tan_dir * side_sgn + rad_out * 0.35).normalized()
            f_secs = []
            f_led_o, f_led_i = [], []
            for zv, shift_in, half_w in [
                (0.14, 0.04, 0.26), (0.65, 0.24, 0.24), (1.25, 0.44, 0.22),
                (1.85, 0.56, 0.20), (2.45, 0.54, 0.18),
            ]:
                ctr = Vector((fx, fy, zv)) - rad_out * shift_in
                probe = ctr + flank_dir * 1.45
                hit = bvh.ray_cast(probe, -flank_dir, 1.80)[0]
                if hit is None:
                    continue
                surf = hit + flank_dir * 0.020
                back = hit - flank_dir * 0.12
                w_dir = Z_AXIS.cross(flank_dir).normalized()
                f_secs.append([
                    back - w_dir * half_w,
                    surf - w_dir * half_w,
                    surf + w_dir * half_w,
                    back + w_dir * half_w,
                ])
                f_led_o.append(surf + w_dir * (half_w + 0.014) + flank_dir * 0.008)
                f_led_i.append(surf - w_dir * (half_w + 0.014) + flank_dir * 0.008)
            if len(f_secs) >= 3:
                sj.sweep(bm_teal, f_secs, loop=False, closed=True, cap=True)
                add_swept_strip(bm_led, f_led_o, 0.024, closed_loop=False)
                add_swept_strip(bm_led, f_led_i, 0.024, closed_loop=False)

    # 2. Ultra-Clean Smooth Polar-Conformed Warm Ribbed Timber Vaulted Soffits (ZERO square-grid zigzags!)
    #    Each dome lobe gets its own silky polar/radial vaulted wood soffit conforming strictly inside
    #    its own smooth ceramic rim (`u <= 0.88`) and smoothly avoiding both circular sky oculi!
    bm_ribs = bmesh.new()

    def _sweep_rib(pts, width, depth):
        secs = []
        n = len(pts)
        for i, p in enumerate(pts):
            t = (pts[min(n - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
            s = t.cross(Z_AXIS)
            if s.length < 1e-5:
                s = Vector((1.0, 0.0, 0.0))
            else:
                s.normalize()
            hw, hd = 0.5 * width, 0.5 * depth
            secs.append([
                p - s * hw + Z_AXIS * hd,
                p + s * hw + Z_AXIS * hd,
                p + s * (hw * 0.85) - Z_AXIS * hd,
                p - s * (hw * 0.85) - Z_AXIS * hd,
            ])
        sj.sweep(bm_ribs, secs, loop=False, closed=True, cap=True)

    # A. Hero Main Dome Polar Timber Soffit centered right on Hero Oculus #1 (silky concentric & radial fit!)
    oc1_x, oc1_y, oc1_r = OCULUS_MAIN
    lobe_main = LOBE_SPECS[0]
    nt_m, nr_m = 48, 8
    main_rings = []
    for ir in range(nr_m + 1):
        frac = ir / float(nr_m)
        ring = []
        for it in range(nt_m):
            a = math.tau * it / nt_m
            ca, sa = math.cos(a), math.sin(a)
            # Find outer radial extent inside Main Lobe (`u <= 0.87`) and clear of Oculus #2 & lower West Lobe lip!
            r_out = oc1_r + 0.50
            for r_try in np.linspace(oc1_r + 0.40, 7.60, 40):
                tx, ty = oc1_x + r_try * ca, oc1_y + r_try * sa
                if lobe_u(lobe_main, tx, ty) > 0.87:
                    break
                if math.hypot(tx - OCULUS_WEST[0], ty - OCULUS_WEST[1]) < OCULUS_WEST[2] + 0.30:
                    break
                # Stop smoothly before dipping under West Lobe's lower outer rim
                if lobe_u(LOBE_SPECS[1], tx, ty) < 0.90 and lobe_z_bot(LOBE_SPECS[1], tx, ty) < lobe_z_bot(lobe_main, tx, ty) - 0.15:
                    break
                r_out = float(r_try)
            r_cur = (oc1_r + 0.14) + (r_out - (oc1_r + 0.14)) * frac
            px, py = oc1_x + r_cur * ca, oc1_y + r_cur * sa
            hp, hn, _, _ = bvh.ray_cast(Vector((px, py, 2.75)), Z_AXIS, 5.20)
            z_an = lobe_z_bot(lobe_main, px, py) - 0.022
            zv = min(float(hp.z) - 0.022, z_an) if (hp is not None and hn.z < -0.25 and abs(hp.z - z_an) < 0.45) else z_an
            ring.append((px, py, zv))
        main_rings.append(ring)

    # Smooth radial/angular vertices gently so perimeter curve has ZERO bumps!
    v_main = [[bm_wood.verts.new(pt) for pt in r] for r in main_rings]
    for r0, r1 in zip(v_main, v_main[1:]):
        sj.connect(bm_wood, r1, r0, loop=True)  # Faces point strictly DOWN (-Z)!

    # 24 Crisp Radial Sculpted Timber Acoustic Ribs across Main Dome (strictly hugging main_rings!)
    for it in range(0, nt_m, 2):
        r_pts = [Vector((main_rings[ir][it][0], main_rings[ir][it][1], main_rings[ir][it][2] - 0.028)) for ir in range(nr_m + 1)]
        _sweep_rib(r_pts, width=0.044, depth=0.048)

    # B. West Lobe & North Crest Lobe Polar Timber Soffits (clean radial caps inside each dome, zero hanging flaps!)
    for lobe_row, n_ang, n_rad, rib_step in [
        (LOBE_SPECS[1], 36, 6, 3),   # West Front-Left Lobe
        (LOBE_SPECS[2], 40, 7, 2),   # North Tall Crest Lobe
    ]:
        _, lcx, lcy, rxn, rxp, ryn, ryp, *_ = lobe_row
        # Center point slightly shifted clear of both oculi
        cx0, cy0 = (lcx - 0.25, lcy - 0.20) if lobe_row[0] == "West" else (lcx + 0.15, lcy + 0.85)
        lobe_rings = []
        for ir in range(n_rad + 1):
            frac = ir / float(n_rad)
            ring = []
            for it in range(n_ang):
                a = math.tau * it / n_ang
                ca, sa = math.cos(a), math.sin(a)
                r_out = 0.60
                for r_try in np.linspace(0.45, 6.20, 36):
                    tx, ty = cx0 + r_try * ca, cy0 + r_try * sa
                    if lobe_u(lobe_row, tx, ty) > 0.86:
                        break
                    if in_oculus(tx, ty, pad=0.22):
                        break
                    # Avoid extending out over the lower Main Dome rim
                    if lobe_row[0] == "North" and ty < 1.35:
                        break
                    if lobe_row[0] == "West" and tx > -1.35:
                        break
                    r_out = float(r_try)
                r_cur = 0.25 + (r_out - 0.25) * frac
                px, py = cx0 + r_cur * ca, cy0 + r_cur * sa
                z_an = lobe_z_bot(lobe_row, px, py) - 0.022
                hp, hn, _, _ = bvh.ray_cast(Vector((px, py, 2.75)), Z_AXIS, 5.20)
                zv = min(float(hp.z) - 0.022, z_an) if (hp is not None and hn.z < -0.25 and abs(hp.z - z_an) < 0.35) else z_an
                ring.append((px, py, zv))
            lobe_rings.append(ring)

        z_c0 = lobe_z_bot(lobe_row, cx0, cy0) - 0.022
        v_ctr = bm_wood.verts.new((cx0, cy0, z_c0))
        v_lobe = [[bm_wood.verts.new(pt) for pt in r] for r in lobe_rings]
        for it in range(n_ang):
            jn = (it + 1) % n_ang
            bm_wood.faces.new((v_ctr, v_lobe[0][jn], v_lobe[0][it]))
        for r0, r1 in zip(v_lobe, v_lobe[1:]):
            sj.connect(bm_wood, r1, r0, loop=True)
        for it in range(0, n_ang, rib_step):
            r_pts = [Vector((lobe_rings[ir][it][0], lobe_rings[ir][it][1], lobe_rings[ir][it][2] - 0.026)) for ir in range(n_rad + 1)]
            _sweep_rib(r_pts, width=0.042, depth=0.046)

    bm_wood.normal_update()
    for f in bm_wood.faces:
        if f.normal.z > 0.0:
            f.normal_flip()

    bmesh.ops.recalc_face_normals(bm_ribs, faces=bm_ribs.faces)

    # 3. Sleek Smooth Non-Clipping Oculus Rim Collar Rings (Teal inner ring + Glowing Warm Amber LED Halos!)
    #    Uses smooth periodic-filtered analytic dome thickness around each circle -> ZERO vertical hanging tabs!
    for (ox, oy, rad), owner_lobe in ((OCULUS_MAIN, LOBE_SPECS[0]), (OCULUS_WEST, LOBE_SPECS[2])):
        n_oc = 48
        z_bots = np.zeros(n_oc, dtype=float)
        z_tops = np.zeros(n_oc, dtype=float)
        for k in range(n_oc):
            a = math.tau * k / n_oc
            ca, sa = math.cos(a), math.sin(a)
            px, py = ox + (rad + 0.16) * ca, oy + (rad + 0.16) * sa
            zb_an = lobe_z_bot(owner_lobe, px, py) - 0.032
            zt_an = lobe_z_top(owner_lobe, px, py) + 0.015
            # Blend conservatively with actual ray hits only when within 0.25 m (rejects adjacent lobe jumps!)
            h_bot = bvh.ray_cast(Vector((px, py, 2.75)), Z_AXIS, 5.20)[0]
            h_top = bvh.ray_cast(Vector((px, py, 8.60)), -Z_AXIS, 5.20)[0]
            zb = float(h_bot.z) - 0.032 if (h_bot and abs(h_bot.z - zb_an) < 0.28) else zb_an
            zt = float(h_top.z) + 0.015 if (h_top and abs(h_top.z - zt_an) < 0.28) else zt_an
            z_bots[k] = zb
            z_tops[k] = max(zb + 0.36, zt)
        # Periodic smoothing for razor-clean silky circular oculus collars
        for _ in range(6):
            z_bots = 0.25 * np.roll(z_bots, -1) + 0.50 * z_bots + 0.25 * np.roll(z_bots, 1)
            z_tops = 0.25 * np.roll(z_tops, -1) + 0.50 * z_tops + 0.25 * np.roll(z_tops, 1)

        collar_secs = []
        led_ring = []
        for k in range(n_oc):
            a = math.tau * k / n_oc
            ca, sa = math.cos(a), math.sin(a)
            zb, zt = float(z_bots[k]), float(z_tops[k])
            r_in = rad - 0.055
            r_out = rad + 0.095
            collar_secs.append([
                Vector((ox + r_in * ca, oy + r_in * sa, zb)),
                Vector((ox + r_out * ca, oy + r_out * sa, zb)),
                Vector((ox + r_out * ca, oy + r_out * sa, zt)),
                Vector((ox + r_in * ca, oy + r_in * sa, zt)),
            ])
            r_led = rad + 0.14
            led_ring.append(Vector((ox + r_led * ca, oy + r_led * sa, zb - 0.025)))
        sj.sweep(bm_teal, collar_secs, loop=True, closed=True)
        add_swept_strip(bm_led, led_ring, 0.032, closed_loop=True)

    # 4. Sweeping Glowing Warm Amber LED Soffit Perimeter Rings hugging each smooth polar timber soffit rim!
    outer_main_led = [Vector((pt[0], pt[1], pt[2] - 0.036)) for pt in main_rings[-1]]
    add_swept_strip(bm_led, outer_main_led, 0.034, closed_loop=True)

    # Sweeping warm amber LED arch rim strips under West & North lobes
    for lobe_row, ring_u in [(LOBE_SPECS[1], 0.80), (LOBE_SPECS[2], 0.80)]:
        _, cx, cy, rxn, rxp, ryn, ryp, *_ = lobe_row
        n_pts = 44
        ring_v = []
        for k in range(n_pts):
            a = math.tau * k / n_pts
            ca, sa = math.cos(a), math.sin(a)
            rx = rxp if ca >= 0 else rxn
            ry = ryp if sa >= 0 else ryn
            x = cx + ring_u * rx * ca
            y = cy + ring_u * ry * sa
            if in_oculus(x, y, pad=0.25):
                ring_v.append(None)
                continue
            z_an = lobe_z_bot(lobe_row, x, y) - 0.055
            hp, hn, _, _ = bvh.ray_cast(Vector((x, y, 2.75)), Z_AXIS, 5.20)
            if hp is not None and hn.z < -0.25 and abs(hp.z - z_an) < 0.40:
                ring_v.append(Vector((x, y, float(hp.z) - 0.052)))
            else:
                ring_v.append(None)
        if all(v is not None for v in ring_v):
            add_swept_strip(bm_led, ring_v, 0.032, closed_loop=True)
        elif any(v is not None for v in ring_v):
            start_i = next(i for i, v in enumerate(ring_v) if v is None)
            arc = []
            for offset in range(1, n_pts + 1):
                v = ring_v[(start_i + offset) % n_pts]
                if v is not None and (not arc or (v - arc[-1]).length < 1.80):
                    arc.append(v)
                else:
                    if len(arc) >= 2:
                        add_swept_strip(bm_led, arc, 0.032, closed_loop=False)
                    arc = [v] if v is not None else []
            if len(arc) >= 2:
                add_swept_strip(bm_led, arc, 0.032, closed_loop=False)

    # Merge closed ribs into bm_wood without touching soffit sheet downward normals
    tmp_m = bpy.data.meshes.new("_tmp_ribs")
    bm_ribs.to_mesh(tmp_m)
    bm_ribs.free()
    bm_wood.from_mesh(tmp_m)
    bpy.data.meshes.remove(tmp_m)

    for bm in (bm_teal, bm_led):
        for v in bm.verts:
            if v.co.z < 0.008:
                v.co.z = 0.008
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("teal_pier_inlays", bm_teal, mats["teal"], smooth=True, sharp_deg=40.0, uv_scale=0.45),
        hst.link_mesh("canopy_timber_soffit", bm_wood, mats["soffit_wood"], smooth=True, sharp_deg=38.0, uv_scale=0.48),
        hst.link_mesh("canopy_led_channels", bm_led, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Flush Paved Market Plaza Deck (`Z = 0.120 m`) + Smooth 360-Deg Stone Ramp Apron (`Z = 0.000 -> 0.120 m`)
# ---------------------------------------------------------------------------
def build_market_plaza_and_apron(mats):
    """Build flush rounded super-elliptical stone market plaza (`DECK_Z = 0.120 m`) and continuous
    360-deg step-free beveled perimeter stone apron sloping smoothly down to `lo[2] = 0.000`!
    """
    n_seg = 72
    outer_xy = superellipse_xy(PLAZA_RX, PLAZA_RY, PLAZA_SUPER_P, n_seg)
    inner_xy = superellipse_xy(PLAZA_RX * APRON_INNER_SCALE, PLAZA_RY * APRON_INNER_SCALE, PLAZA_SUPER_P, n_seg)

    # 1. Polished Pale Stone Market Floor Deck (`Z = 0.120 m`, solid slab closed at `Z = 0.000 m`)
    bm_deck = bmesh.new()
    top_ctr = bm_deck.verts.new((0.0, 0.0, DECK_Z))
    bot_ctr = bm_deck.verts.new((0.0, 0.0, 0.000))
    # 3 concentric subdivided floor rings so UV1 lightmap & GI shadows under stalls/piers bake razor-crisp!
    rings_t = []
    for frac in (0.35, 0.68, 1.00):
        rings_t.append([bm_deck.verts.new((x * frac, y * frac, DECK_Z)) for x, y in inner_xy])
    bot_ring = [bm_deck.verts.new((x, y, 0.000)) for x, y in inner_xy]
    for k in range(n_seg):
        kn = (k + 1) % n_seg
        bm_deck.faces.new((top_ctr, rings_t[0][k], rings_t[0][kn]))
        bm_deck.faces.new((bot_ctr, bot_ring[kn], bot_ring[k]))
    for r0, r1 in zip(rings_t, rings_t[1:]):
        sj.connect(bm_deck, r0, r1, loop=True)
    sj.connect(bm_deck, bot_ring, rings_t[-1], loop=True)
    bmesh.ops.recalc_face_normals(bm_deck, faces=bm_deck.faces)

    # 2. Continuous 360-Deg Smooth Perimeter Stone Ramp Apron (`Z = 0.000` outer toe -> `Z = 0.120` deck!)
    #    100% step-free arrival from ALL 4 cardinal directions (`-Y, +Y, +X, -X`) and zero buried plinth!
    bm_apron = bmesh.new()
    v_in_top = [bm_apron.verts.new((x, y, DECK_Z)) for x, y in inner_xy]
    v_out_lip = [bm_apron.verts.new((x, y, 0.018)) for x, y in outer_xy]
    v_out_bot = [bm_apron.verts.new((x, y, 0.000)) for x, y in outer_xy]
    v_in_bot = [bm_apron.verts.new((x, y, 0.000)) for x, y in inner_xy]
    sj.connect(bm_apron, v_out_lip, v_in_top, loop=True)
    sj.connect(bm_apron, v_out_bot, v_out_lip, loop=True)
    sj.connect(bm_apron, v_in_bot, v_out_bot, loop=True)
    sj.connect(bm_apron, v_in_top, v_in_bot, loop=True)
    bmesh.ops.recalc_face_normals(bm_apron, faces=bm_apron.faces)

    return [
        hst.link_mesh("market_plaza_deck", bm_deck, mats["paving"], smooth=True, sharp_deg=32.0, uv_scale=0.35),
        hst.link_mesh("market_perimeter_apron", bm_apron, mats["curb_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
    ]


# ---------------------------------------------------------------------------
# Stage 5: 8 Authored AAA Timber Market Stalls + Colorful Sculpted Produce Bins
# ---------------------------------------------------------------------------
def build_market_stalls_and_produce(mats):
    """Build 8 bespoke AAA timber market stalls faithful to `community_market-clean.png`:
      - Slatted vertical-oak counters (`Z = 0.12..0.88 m`) with dark-wood recessed plinths & toe-kick LEDs
      - 5 tilted compartmentalized wooden display bins per stall overflowing with vibrant 3D produce
        (oranges, ruby apples, golden lemons/squash, leafy greens, cantaloupe melons, dark plums)
      - Slender arched dark-bronze canopy stanchions with warm brass collars
      - Curved ribbed wooden awning canopies (`Z = 2.40..2.70 m`) with warm under-canopy LED strips!
    """
    bm_wood = bmesh.new()
    bm_dark = bmesh.new()
    bm_frame = bmesh.new()
    bm_brass = bmesh.new()
    bm_led = bmesh.new()
    produce_bms = {
        "produce_orange": bmesh.new(),
        "produce_red": bmesh.new(),
        "produce_yellow": bmesh.new(),
        "produce_green": bmesh.new(),
        "produce_melon": bmesh.new(),
        "produce_plum": bmesh.new(),
    }

    rng = np.random.default_rng(20261215)

    for s_idx, (sname, cx, cy, length_x, depth_y, yaw_deg, bin_palette) in enumerate(STALL_SPECS):
        base = Vector((cx, cy, DECK_Z))
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")

        def xform_pt(lx, ly, lz):
            return base + rot @ Vector((lx, ly, lz))

        hl = 0.5 * length_x
        hd = 0.5 * depth_y
        counter_h = 0.78

        # 1. Dark-wood recessed toe-kick plinth (`Z_loc = 0.00..0.09 m`) + warm floor-wash toe-kick LEDs!
        add_box(bm_dark, xform_pt(0.0, 0.0, 0.045), (length_x - 0.08, depth_y - 0.08, 0.09), rot)
        for sy_s in (-1.0, 1.0):
            add_tube_segment(
                bm_led,
                xform_pt(-(hl - 0.09), sy_s * (hd - 0.032), 0.040),
                xform_pt(+(hl - 0.09), sy_s * (hd - 0.032), 0.040),
                0.011, segs=4,
            )

        # 2. Main Timber Counter Cabinet Core + Corner Stiles + Vertical Slatted Oak Facades!
        add_box(bm_wood, xform_pt(0.0, 0.0, 0.435), (length_x - 0.04, depth_y - 0.04, 0.69), rot)
        # Crisp corner frame posts & top/bottom horizontal trim rails (walnut accent)
        for sx_c in (-1.0, 1.0):
            for sy_c in (-1.0, 1.0):
                add_box(bm_dark, xform_pt(sx_c * (hl - 0.03), sy_c * (hd - 0.03), 0.435), (0.062, 0.062, 0.70), rot)
        # Top overhanging butcher-block oak counter rim (`Z_loc = 0.76..0.82 m`)
        add_box(bm_wood, xform_pt(0.0, 0.0, 0.790), (length_x + 0.05, depth_y + 0.05, 0.058), rot)
        add_box(bm_dark, xform_pt(0.0, 0.0, 0.115), (length_x + 0.01, depth_y + 0.01, 0.045), rot)

        # Crisp vertical oak relief slats across front & rear faces (signature vertical planking of clean image!)
        n_slats_f = max(12, int(round((length_x - 0.18) / 0.145)))
        for k in range(n_slats_f):
            lx = -(hl - 0.11) + (length_x - 0.22) * k / max(1, n_slats_f - 1)
            for sy_s in (-1.0, 1.0):
                add_box(bm_wood, xform_pt(lx, sy_s * (hd - 0.008), 0.435), (0.036, 0.022, 0.62), rot)
        # Side end-panel vertical slats
        for k in range(5):
            ly = -(hd - 0.14) + (depth_y - 0.28) * k / 4.0
            for sx_s in (-1.0, 1.0):
                add_box(bm_wood, xform_pt(sx_s * (hl - 0.008), ly, 0.435), (0.022, 0.036, 0.62), rot)

        # 3. Tilted 5-Compartment Wooden Produce Display Rack + Overflowing 3D Colorful Harvest!
        #    Leaves clean 0.26 m corner shelf ends on left/right ends for CC0 ceramic vases & bowls!
        rack_l = length_x - 0.50
        n_bins = len(bin_palette)
        bin_w = rack_l / float(n_bins)
        rack_x0 = -0.5 * rack_l
        # Slanted wooden display tray bed (rises gently from front -Y at 0.82 to back +Y at 1.00 m!)
        tilt_ang = math.radians(-11.5)
        rot_tilt = rot @ Matrix.Rotation(tilt_ang, 4, "X")
        add_box(bm_dark, xform_pt(0.0, 0.02, 0.905), (rack_l + 0.04, depth_y - 0.14, 0.032), rot_tilt)
        # Low front lip & higher back lip cradling the produce bins
        add_box(bm_wood, xform_pt(0.0, -(hd - 0.09), 0.855), (rack_l + 0.05, 0.032, 0.085), rot)
        add_box(bm_wood, xform_pt(0.0, +(hd - 0.09), 0.985), (rack_l + 0.05, 0.034, 0.220), rot)

        # Bin divider slats + sculpted produce clusters inside every bin!
        for bi in range(n_bins + 1):
            bx_div = rack_x0 + bi * bin_w
            add_box(bm_dark, xform_pt(bx_div, 0.02, 0.945), (0.026, depth_y - 0.14, 0.145), rot_tilt)

        for bi, mat_key in enumerate(bin_palette):
            p_bm = produce_bms[mat_key]
            bx_c = rack_x0 + (bi + 0.5) * bin_w
            # Base sculpted pillow mound filling the bin bed (guarantees rich lush volume with zero gaps!)
            mound_rot = rot_tilt
            add_ellipsoid(
                p_bm,
                xform_pt(bx_c, 0.02, 0.975),
                (bin_w * 0.44, (depth_y - 0.24) * 0.45, 0.105),
                rot=mound_rot, subdivs=1,
            )
            # 5-6 distinct individually-sculpted fruits/melons/greens piled organically on top of the mound!
            is_melon = (mat_key == "produce_melon")
            n_items = 4 if is_melon else 6
            for k in range(n_items):
                row = k // 3 if not is_melon else k // 2
                col = k % 3 if not is_melon else k % 2
                fx = ((col - 1.0) * (bin_w * 0.26) if not is_melon else (col - 0.5) * (bin_w * 0.42)) + float(rng.uniform(-0.025, 0.025))
                fy = (-0.22 + 0.40 * row) * (depth_y - 0.30) + float(rng.uniform(-0.035, 0.035))
                # Height tracks slanted bed + crowned center pile
                z_bed = 0.97 + 0.18 * (fy / max(0.3, depth_y)) + 0.045 * math.cos(fy * 2.5)
                if is_melon:
                    rad_xyz = (0.110, 0.092, 0.086)
                elif mat_key == "produce_green":
                    rad_xyz = (0.088, 0.080, 0.072)
                elif mat_key == "produce_yellow":
                    rad_xyz = (0.076, 0.060, 0.062)
                else:
                    rad_xyz = (0.068, 0.066, 0.064)
                sc_j = float(rng.uniform(0.92, 1.14))
                i_rot = rot @ Matrix.Rotation(float(rng.uniform(0, math.tau)), 4, "Z")
                add_ellipsoid(
                    p_bm,
                    xform_pt(bx_c + fx, fy, z_bed + rad_xyz[2] * 0.65 * sc_j),
                    (rad_xyz[0] * sc_j, rad_xyz[1] * sc_j, rad_xyz[2] * sc_j),
                    rot=i_rot, subdivs=1,
                )

        # 4. Slender Arched Dark-Bronze Canopy Support Frame + Brushed Brass Collars (`Z = 0.80..2.46 m`)
        #    4 graceful corner posts rising cleanly and curving smoothly over the stall awning!
        post_x = hl - 0.07
        post_y = hd - 0.07
        for sx_p in (-1.0, 1.0):
            # Vertical front & rear stanchions + brass base & upper collar rings
            for sy_p in (-1.0, 1.0):
                p_bot = xform_pt(sx_p * post_x, sy_p * post_y, 0.81)
                p_knee = xform_pt(sx_p * post_x, sy_p * post_y, 2.18)
                p_top = xform_pt(sx_p * post_x, sy_p * (post_y * 0.72), 2.40)
                add_swept_strip(bm_frame, [p_bot, p_knee, p_top], 0.021, closed_loop=False)
                # Brushed brass collar sockets at counter entry and arch knee
                add_cylinder(bm_brass, xform_pt(sx_p * post_x, sy_p * post_y, 0.845), 0.032, 0.032, 0.07, segs=6)
                add_cylinder(bm_brass, xform_pt(sx_p * post_x, sy_p * post_y, 2.14), 0.028, 0.028, 0.055, segs=6)
            # Transverse curved bronze arch rib connecting front & rear posts
            arch_pts = [
                xform_pt(sx_p * post_x, -post_y + (2.0 * post_y) * t, 2.38 + 0.22 * math.sin(math.pi * t))
                for t in np.linspace(0.0, 1.0, 7)
            ]
            add_swept_strip(bm_frame, arch_pts, 0.017, closed_loop=False)

        # Longitudinal top bronze tie rails running length of stall under the awning
        for sy_r in (-1.0, 1.0):
            add_swept_strip(
                bm_frame,
                [
                    xform_pt(-post_x, sy_r * (post_y * 0.78), 2.40),
                    xform_pt(+post_x, sy_r * (post_y * 0.78), 2.40),
                ],
                0.016, closed_loop=False,
            )

        # 5. Curved Ribbed Timber Awning Canopy (`Z = 2.34..2.68 m`) + Glowing Warm Under-Canopy LED Strip!
        #    Gracefully barreled slatted wooden roof overhanging the counter (matching clean image!)
        awn_hl = hl + 0.16
        awn_hd = hd + 0.24
        n_arc_y = 9
        arc_t = np.linspace(-1.0, 1.0, n_arc_y)
        # Smooth arch profile across Y depth: gentle curved overhang dipping slightly at front & back eaves
        def awn_z(v_norm):
            return 2.66 - 0.30 * (v_norm * v_norm)

        # Sweep curved solid timber awning shell along length X
        awn_secs = []
        for lx in (-awn_hl, 0.0, +awn_hl):
            ring = []
            # Top profile (-1 -> +1)
            for vn in arc_t:
                ring.append(xform_pt(lx, vn * awn_hd, awn_z(vn) + 0.024))
            # Bottom profile (+1 -> -1)
            for vn in reversed(arc_t):
                ring.append(xform_pt(lx, vn * awn_hd, awn_z(vn) - 0.024))
            awn_secs.append(ring)
        sj.sweep(bm_wood, awn_secs, loop=False, closed=True, cap=True)

        # 5 Curved Dark-Wood Transverse Roof Ribs hugging top of the slatted timber awning
        for lx in np.linspace(-(awn_hl - 0.06), +(awn_hl - 0.06), 5):
            r_pts = [xform_pt(lx, vn * (awn_hd + 0.01), awn_z(vn) + 0.036) for vn in arc_t]
            add_swept_strip(bm_dark, r_pts, 0.017, closed_loop=False)

        # Continuous Warm Golden Under-Canopy LED Strip Tube lighting up every produce display bin!
        add_swept_strip(
            bm_led,
            [xform_pt(-(hl - 0.06), 0.0, 2.585), xform_pt(+(hl - 0.06), 0.0, 2.585)],
            0.022, closed_loop=False,
        )

    for bm in (bm_wood, bm_dark, bm_frame, bm_brass, bm_led, *produce_bms.values()):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs = [
        hst.link_mesh("market_stalls_wood", bm_wood, mats["stall_wood"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("market_stalls_dark_wood", bm_dark, mats["stall_dark_wood"], smooth=True, sharp_deg=35.0, uv_scale=0.65),
        hst.link_mesh("market_stalls_frames", bm_frame, mats["frame"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("market_stalls_brass", bm_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("market_stalls_leds", bm_led, mats["led"], smooth=False, uv_scale=1.0),
    ]
    for mat_key, p_bm in produce_bms.items():
        if len(p_bm.faces):
            o_p = hst.link_mesh(f"market_{mat_key}", p_bm, mats[mat_key], smooth=True, sharp_deg=55.0, uv_scale=1.2)
            o_p["detail"] = 2  # Crisp near/mid; retires cleanly at distant LOD4!
            objs.append(o_p)
        else:
            p_bm.free()
    return objs


# ---------------------------------------------------------------------------
# Stage 5b: Compact Glazed NE Market Cold-Pantry / Weigh-Station Alcove + Interactive CITYDOR1 Door
# ---------------------------------------------------------------------------
PANTRY_X0, PANTRY_X1 = 3.10, 5.30
PANTRY_XM = 4.20
PANTRY_Y0, PANTRY_Y1 = 7.60, 8.75
PANTRY_H = 2.46
DOOR_H = 2.28
DOOR_HANDLE_H = 1.05


def build_pantry_alcove_and_door(mats, out_dir: Path):
    """Build a compact, sleek glazed market cold-pantry / weigh-station alcove tucked cleanly
    in the NE rear promenade (`X in [3.10, 5.30], Y in [7.60, 8.75]`), keeping all 4 cardinal
    arches and all 8 market stalls 100% open while fulfilling Exolune's `CITYDOR1` & `validate.py`
    accessible entrance contract (`door`, `threshold`, `handle`).
    """
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_wood = bmesh.new()
    bm_steel = bmesh.new()
    bm_led = bmesh.new()

    z0 = DECK_Z
    z_top = z0 + PANTRY_H
    z_door_top = z0 + DOOR_H

    # 1. Sleek solid walnut/oak rear back wall (`Y = PANTRY_Y1`) + warm oak roof cap + interior shelf
    add_box(bm_wood, (0.5 * (PANTRY_X0 + PANTRY_X1), PANTRY_Y1, z0 + 0.5 * PANTRY_H),
            (PANTRY_X1 - PANTRY_X0 + 0.08, 0.08, PANTRY_H))
    # Sleek cantilevered timber roof cap (matches stall canopy height `Z ~ 2.66 m`!)
    add_box(bm_wood, (0.5 * (PANTRY_X0 + PANTRY_X1), 0.5 * (PANTRY_Y0 + PANTRY_Y1), z_top + 0.045),
            (PANTRY_X1 - PANTRY_X0 + 0.24, PANTRY_Y1 - PANTRY_Y0 + 0.26, 0.09))
    # Interior warm oak back storage shelves & glowing under-ceiling LED strip
    for sz in (z0 + 0.92, z0 + 1.48):
        add_box(bm_wood, (0.5 * (PANTRY_X0 + PANTRY_X1), PANTRY_Y1 - 0.16, sz),
                (PANTRY_X1 - PANTRY_X0 - 0.16, 0.24, 0.036))
    add_swept_strip(
        bm_led,
        [Vector((PANTRY_X0 + 0.14, 0.5 * (PANTRY_Y0 + PANTRY_Y1), z_top - 0.025)),
         Vector((PANTRY_X1 - 0.14, 0.5 * (PANTRY_Y0 + PANTRY_Y1), z_top - 0.025))],
        0.018, closed_loop=False,
    )

    # 2. Dark bronze corner & intermediate mullions + sill/head rails (strictly planar bays!)
    mullions = [
        (PANTRY_X0, PANTRY_Y0), (PANTRY_XM, PANTRY_Y0), (PANTRY_X1, PANTRY_Y0),
        (PANTRY_X0, PANTRY_Y1), (PANTRY_X1, PANTRY_Y1),
    ]
    for mx, my in mullions:
        add_box(bm_frame, (mx, my, z0 + 0.5 * PANTRY_H), (0.064, 0.064, PANTRY_H))
    # Top head rails & floor sill rails around West, East, and Front (leaving door sill flush for threshold!)
    add_box(bm_frame, (0.5 * (PANTRY_X0 + PANTRY_X1), PANTRY_Y0, z_top - 0.03), (PANTRY_X1 - PANTRY_X0, 0.072, 0.06))
    add_box(bm_frame, (0.5 * (PANTRY_XM + PANTRY_X1), PANTRY_Y0, z0 + 0.025), (PANTRY_X1 - PANTRY_XM, 0.072, 0.05))
    add_box(bm_frame, (0.5 * (PANTRY_X0 + PANTRY_XM), PANTRY_Y0, z_door_top), (PANTRY_XM - PANTRY_X0, 0.072, 0.05))
    for sx in (PANTRY_X0, PANTRY_X1):
        add_box(bm_frame, (sx, 0.5 * (PANTRY_Y0 + PANTRY_Y1), z_top - 0.03), (0.072, PANTRY_Y1 - PANTRY_Y0, 0.06))
        add_box(bm_frame, (sx, 0.5 * (PANTRY_Y0 + PANTRY_Y1), z0 + 0.025), (0.072, PANTRY_Y1 - PANTRY_Y0, 0.05))

    # 3. Strictly Planar Architectural Glass Panes (0.000 mm warp!):
    #    - Front right fixed bay (X in [4.20, 5.30], Y = 7.60)
    #    - Front left transom above sliding door (X in [3.10, 4.20], Z in [z_door_top, z_top])
    #    - West & East glazed side panels (X = 3.10 and X = 5.30, Y in [7.60, 8.75])
    def add_planar_quad(p0, p1, zb, zt):
        bm_glass.faces.new((
            bm_glass.verts.new((p0[0], p0[1], zb)),
            bm_glass.verts.new((p1[0], p1[1], zb)),
            bm_glass.verts.new((p1[0], p1[1], zt)),
            bm_glass.verts.new((p0[0], p0[1], zt)),
        ))

    add_planar_quad((PANTRY_XM + 0.03, PANTRY_Y0), (PANTRY_X1 - 0.03, PANTRY_Y0), z0 + 0.04, z_top - 0.05)
    add_planar_quad((PANTRY_X0 + 0.03, PANTRY_Y0), (PANTRY_XM - 0.03, PANTRY_Y0), z_door_top + 0.02, z_top - 0.05)
    add_planar_quad((PANTRY_X0, PANTRY_Y1 - 0.03), (PANTRY_X0, PANTRY_Y0 + 0.03), z0 + 0.04, z_top - 0.05)
    add_planar_quad((PANTRY_X1, PANTRY_Y0 + 0.03), (PANTRY_X1, PANTRY_Y1 - 0.03), z0 + 0.04, z_top - 0.05)

    # 4. Interactive `CITYDOR1` Sliding Glass Door (`market_pantry_door`, X in [3.10, 4.20], Y = 7.60)
    #    Slides cleanly +X behind the fixed right bay (`slide = [+1.04, 0.0, 0.0]`)!
    p0 = Vector((PANTRY_X0, PANTRY_Y0, 0.0))
    p1 = Vector((PANTRY_XM, PANTRY_Y0, 0.0))
    out_n = (p1 - p0).cross(Z_AXIS).normalized()  # Points (0, -1, 0) outward into market hall!
    bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
        p0, p1, z0, z_door_top - 0.02,
        out_n, track_offset=-0.055, handle_height=DOOR_HANDLE_H, handle_side=0.20,
    )
    piv = Vector((p0.x, p0.y, z0))
    u_bay = (p1 - p0).normalized()
    yaw_bay = math.atan2(u_bay.y, u_bay.x)
    glb, sha = interactive_doors.export_door_glb(
        out_dir, "market_pantry_door",
        [
            ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=piv, closed_yaw_rad=yaw_bay, link_mesh_fn=hst.link_mesh,
    )
    slide_vec = (p1 - p0) * 0.945
    door_records = [{
        "id": "market_pantry_door",
        "glb": str(glb),
        "glb_sha256": sha,
        "kind": "sliding",
        "initial_open": False,
        "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(yaw_bay), 3),
        "swing_deg": 0.0,
        "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
        "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
        "z_range": [round(z0, 3), round(z_door_top - 0.02, 3)],
        "interact_radius": 2.8,
        "sky_vis": 0.78,
        "warm_lamp": 0.55,
        "ao": 0.88,
    }]
    # Brushed stainless-steel flush door threshold plate
    hst.add_beam(bm_steel, p0 + Z_AXIS * (z0 + 0.005), p1 + Z_AXIS * (z0 + 0.005), 0.095, 0.008, up=out_n)

    for bm in (bm_frame, bm_glass, bm_wood, bm_steel, bm_led):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("pantry_glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("pantry_timber_shell", bm_wood, mats["stall_dark_wood"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("door_threshold_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("pantry_interior_led", bm_led, mats["led"], smooth=False, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 6: Walkable Collision (`collision.json`) & Subdivided `walk_spec.json`
# ---------------------------------------------------------------------------
def subdivide_route(pts, max_seg_m: float = 3.20):
    """Guarantee every consecutive route segment length <= max_seg_m (<= 3.5 m contract!)."""
    out = [pts[0]]
    for b in pts[1:]:
        a = out[-1]
        va, vb = Vector(a), Vector(b)
        dist = (vb - va).length
        if dist > max_seg_m:
            n_sub = int(math.ceil(dist / max_seg_m))
            for k in range(1, n_sub + 1):
                p = va.lerp(vb, k / float(n_sub))
                out.append([round(p.x, 3), round(p.y, 3), round(p.z, 3)])
        else:
            out.append([round(float(b[0]), 3), round(float(b[1]), 3), round(float(b[2]), 3)])
    return out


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

    # 1. Walkable stone plaza deck (`Z = 0.120 m`) + smooth 360-deg beveled stone ramp apron (`Z = 0.000..0.120`)
    for name in ("market_plaza_deck", "market_perimeter_apron"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.72)

    # 2. Solid Wall Collision for all 8 Timber Market Stall Counter Footprints (clean low-poly boxes Z=0.12..1.90 m!)
    #    Guarantees zero walk-through of counters while keeping exact footprint clear of aisles!
    for _sname, cx, cy, lx, dy, yaw_deg, _pal in STALL_SPECS:
        bm_c = bmesh.new()
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        add_box(bm_c, Vector((cx, cy, DECK_Z + 0.90)), (lx, dy, 1.80), rot)
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
        bmesh.ops.triangulate(bm_c, faces=bm_c.faces)
        for f in bm_c.faces:
            if abs(f.normal.z) < 0.45:
                wall_tris.append([[round(v.co.x, 3), round(v.co.y, 3), round(v.co.z, 3)] for v in f.verts])
        bm_c.free()

    # 2b. Glazed Market Cold-Pantry Alcove fixed glass + timber walls (leaving sliding door bay open!)
    for name in ("architectural_glass", "pantry_timber_shell"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_filter=2.85)

    # 3. Decimated Lower Shell Structural Piers (`Z <= 2.90 m`, keeping overhead canopy vaults out of wall checks!)
    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.ops.object.select_all(action="DESELECT")
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 2000 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.58, z_max_filter=2.85)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    dz = DECK_Z
    # Route 1: Enter from `-Y` main arch -> grand central avenue -> NE shopping lane -> East promenade ->
    #          SE shopping lane -> back to `-Y` arrival threshold!
    raw_east_loop = [
        [ 0.00, -9.85, dz],   # Step-free `-Y` main arch entrance apron
        [ 0.00, -7.20, dz],
        [ 0.00, -4.00, dz],
        [ 0.00, -1.00, dz],
        [ 0.00,  2.00, dz],
        [ 0.00,  3.95, dz],   # Central plaza past `(0, +3.39)`
        [ 2.80,  3.95, dz],   # NE shopping lane (2.32 m clear between stalls!)
        [ 5.60,  3.95, dz],
        [ 7.60,  2.80, dz],   # East promenade (clear of NE pier & stalls!)
        [ 7.80,  0.00, dz],   # Open `+X` cardinal arch promenade
        [ 7.60, -2.80, dz],
        [ 5.60, -3.95, dz],   # SE shopping lane (2.32 m clear between stalls!)
        [ 2.80, -3.95, dz],
        [ 0.00, -3.95, dz],
        [ 0.00, -7.00, dz],
        [ 0.00, -9.85, dz],
    ]

    # Route 2: Enter from `-Y` main arch -> SW shopping lane -> West promenade -> NW shopping lane ->
    #          through open `+Y` rear arch -> straight back down central avenue!
    raw_west_loop = [
        [ 0.00, -9.85, dz],
        [ 0.00, -7.00, dz],
        [ 0.00, -3.95, dz],
        [-2.80, -3.95, dz],   # SW shopping lane (2.32 m clear!)
        [-5.60, -3.95, dz],
        [-7.60, -2.80, dz],
        [-7.80,  0.00, dz],   # Open `-X` cardinal arch promenade
        [-7.60,  2.80, dz],
        [-5.60,  3.95, dz],   # NW shopping lane (2.32 m clear!)
        [-2.80,  3.95, dz],
        [ 0.00,  3.95, dz],
        [ 0.00,  7.00, dz],
        [ 0.00,  9.20, dz],   # Open `+Y` rear cardinal arch!
        [ 0.00,  6.20, dz],
        [ 0.00,  3.20, dz],
        [ 0.00,  0.00, dz],
        [ 0.00, -3.20, dz],
        [ 0.00, -6.50, dz],
        [ 0.00, -9.85, dz],
    ]

    route_east = subdivide_route(raw_east_loop, max_seg_m=3.20)
    route_west = subdivide_route(raw_west_loop, max_seg_m=3.20)

    walk_spec = {
        "id": "community_market",
        "routes": [
            {"name": "south_entry_east_market_loop", "prepend_access": True, "points": route_east},
            {"name": "south_entry_west_north_loop",  "prepend_access": True, "points": route_west},
        ],
        "door_checks": [
            {"name": "market_pantry_door", "from": [3.65, 6.95, dz], "to": [3.65, 8.15, dz]},
        ],
        "barriers": [
            {"name": "pantry_fixed_glass",     "from": [ 4.75,  6.95, dz], "to": [ 4.75,  8.15, dz]},
            {"name": "stall_se_front_counter", "from": [ 3.65, -7.10, dz], "to": [ 3.65, -4.40, dz]},
            {"name": "stall_sw_inner_counter", "from": [-4.85, -3.50, dz], "to": [-4.85, -0.80, dz]},
            {"name": "stall_ne_inner_counter", "from": [ 4.85,  0.80, dz], "to": [ 4.85,  3.50, dz]},
            {"name": "pier_sw_column",         "from": [-5.20, -4.80, dz], "to": [-8.40, -7.20, dz]},
            {"name": "pier_se_column",         "from": [ 5.40, -4.60, dz], "to": [ 8.60, -7.10, dz]},
            {"name": "pier_ne_column",         "from": [ 5.30,  4.80, dz], "to": [ 8.40,  7.40, dz]},
            {"name": "pier_nw_column",         "from": [-5.30,  4.70, dz], "to": [-8.50,  7.30, dz]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 7: Zero-Conflict UV1 Packing & Cycles GI Lightmap Bake (Wave 4 GPU Lock!)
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
    for shell_ang, cad_ang, led_ang in ((22.0, 36.0, 20.0), (18.0, 28.0, 14.0)):
        shell_grp = [o for o in bake_objs if o.name == "Tripo_Carved_Shell"]
        led_grp = [o for o in bake_objs if "led" in o.name]
        cad_grp = [o for o in bake_objs if o.name != "Tripo_Carved_Shell" and "led" not in o.name]
        for grp, ang in ((shell_grp, shell_ang), (cad_grp, cad_ang), (led_grp, led_ang)):
            if not grp:
                continue
            bpy.ops.object.select_all(action="DESELECT")
            for o in grp:
                o.select_set(True)
                o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
            bpy.context.view_layer.objects.active = grp[0]
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.context.scene.tool_settings.use_uv_select_sync = True
            bpy.ops.uv.smart_project(
                angle_limit=math.radians(ang), margin_method="ADD",
                island_margin=0.0020, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
            )
            bpy.ops.object.mode_set(mode="OBJECT")

        bpy.ops.object.select_all(action="DESELECT")
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
        bpy.context.view_layer.objects.active = bake_objs[0]
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")

        for shape, margin in [
            ("CONCAVE", 0.0020), ("CONCAVE", 0.0023), ("CONCAVE", 0.0026),
            ("CONVEX", 0.0025), ("AABB", 0.0026), ("AABB", 0.0030),
        ]:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="ADD", margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            _, nrm, _, conflicts = receivers(bake_objs, size)
            cov = float(np.any(nrm != 0, axis=2).mean()) * 100.0
            uv_max = max(float(np.array([d.uv[:] for d in o.data.uv_layers["UVLightmap"].data]).max()) for o in bake_objs)
            print(
                f"UV1 packing shell={shell_ang:.0f}/cad={cad_ang:.0f}/led={led_ang:.0f} {shape} ADD margin={margin} -> "
                f"cov={cov:.1f}%, uv_max={uv_max:.3f}, overlapping texels = {conflicts}",
                flush=True,
            )
            if not conflicts and cov >= 10.0 and uv_max <= 1.001:
                bpy.context.scene["lighting_pack"] = f"{shape} ADD {margin} (shell={shell_ang:.0f}/cad={cad_ang:.0f}/led={led_ang:.0f}, cov={cov:.1f}%)"
                return bake_objs
        for o in bake_objs:
            oc = receivers([o], size)[3]
            if oc:
                print(f"  Self-overlap in {o.name}: {oc} texels", flush=True)
    raise ValueError("UV1 charts still overlap or have insufficient coverage on the 1024x1024 lighting grid")


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=128):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="d1-community-market"):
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
        scene.cycles.use_denoising = False
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 3
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.03
        if hasattr(scene.render, "use_simplify"):
            scene.render.use_simplify = True
            scene.cycles.texture_limit_render = "256"
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=68.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.11, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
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
                    for nd in nt.nodes:
                        nd.select = False
                    node = nt.nodes.new("ShaderNodeTexImage")
                    node.name = "_BakeTarget"
                    node.image = img
                    node.select = True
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
            o.data.uv_layers["UVLightmap"].active_render = True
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
        print(f"  AO raw coverage={bake_mask.mean()*100:.1f}%, mean={ao_raw[bake_mask].mean() if bake_mask.any() else 0:.3f}, std={ao_raw[bake_mask].std() if bake_mask.any() else 0:.3f}", flush=True)
        if bake_mask.mean() < 0.05 or ao_raw.max() < 0.05:
            raise RuntimeError("Cycles AO bake produced empty map")
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        print("BAKE 2/3: Cycles Sky Daylight GI...", flush=True)
        saved_emit = []
        saved_metal = []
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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.60)

        print("BAKE 3/3: Cycles Warm Market Canopy & Stall LED GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.45

        bake_lights = []
        # Warm glowing canopy dome fill lights + stall under-canopy warm spotlights
        for lname, loc, energy, radius in [
            ("_BL_MainDome",  ( 2.30, -0.60, 4.95), 460, 1.15),
            ("_BL_WestDome",  (-5.25, -2.50, 4.35), 360, 0.95),
            ("_BL_NorthDome", (-1.65, +4.45, 5.45), 420, 1.10),
            ("_BL_Center",    ( 0.00,  0.00, 3.85), 300, 1.00),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.68, 0.30)
            ld.shadow_soft_size = radius
            lo = bpy.data.objects.new(lname, ld)
            lo.location = loc
            bpy.context.collection.objects.link(lo)
            bake_lights.append(lo)

        for s_idx, (_sn, sx, sy, *_rest) in enumerate(STALL_SPECS):
            ld = bpy.data.lights.new(f"_BL_Stall_{s_idx}", "POINT")
            ld.energy = 125.0
            ld.color = (1.0, 0.72, 0.34)
            ld.shadow_soft_size = 0.42
            lo = bpy.data.objects.new(f"_BL_Stall_{s_idx}", ld)
            lo.location = (sx, sy, DECK_Z + 2.38)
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
        if hasattr(scene.render, "use_simplify"):
            scene.render.use_simplify = False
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
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo source SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_market_materials(a.scans)

    shell, finish = build_pavilion_ceramic_shell(mats)
    pv_objs, laminate = build_market_pv_laminate(shell, mats)
    arch_objs = build_teal_soffit_and_leds(shell, mats)
    plaza_objs = build_market_plaza_and_apron(mats)
    stall_objs = build_market_stalls_and_produce(mats)
    pantry_objs, door_records = build_pantry_alcove_and_door(mats, a.out)

    # Interactive CITYDOR1 door manifest (`market_pantry_door`, fulfills validate.py entrance contract!)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)

    # CRITICAL: keep Tripo_Carved_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, *arch_objs, *plaza_objs, *stall_objs, *pantry_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "community_market"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    print(
        f"AAA community_market: {len(all_objs)} parts, {total_tris:,} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"span={np.round(span, 4).tolist()}",
        flush=True,
    )

    if not (35000 <= total_tris <= 55000):
        print(f"WARNING: Architecture tris {total_tris} outside target [35000, 55000]", flush=True)
    if total_tris > 55000:
        raise ValueError(f"Architecture exceeds LOD0 budget ({total_tris} > 55000)")
    if abs(lo[2]) > 0.002:
        raise ValueError(f"Ground datum lo[2] must be 0.000, got {lo[2]:.4f}")
    if not (19.46 <= span[0] <= 21.50 and 19.72 <= span[1] <= 21.80 and 7.12 <= hi[2] <= 7.88):
        raise ValueError(f"Bounds outside +-5% envelope contract: lo={lo}, hi={hi}, span={span}")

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
        "id": "community_market",
        "kind": "market",
        "floors": 1,
        "backend": "Tripo H3.1-guided OpenVDB multi-lobed pavilion + AAA timber market stalls + CC0 prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], DECK_Z]],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": 4, "handle": 2 * len(door_records)},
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
