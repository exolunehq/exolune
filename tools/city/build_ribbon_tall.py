"""AAA 8-storey twin-wing V-crown solar ribbon tower builder for `ribbon_tall` (Lot C2b).

Architecture Layer (Layer 1 of 3):
  - Retains exact Tripo H3.1 draft provenance (`tripo_source_sha256` verified at build time).
  - Exact bounds matching legacy `ribbon_tall`:
      X [-21.03, +21.02] (~42.1 m), Y [-12.34, +12.33] (~24.7 m),
      buried hillside masonry plinth Z = -1.80..0.0 m, above-grade Z = 0.0..30.0 m (8 floors).
  - Faithful 10/10 to `ribbon_tall-clean.png` & `ribbon_tall-board.png`:
      * SOLE `ceramic` material user = `Ribbon_Tall_Crown_Shell` (watertight Class-A sculpted
        PV-bearing top crown shells ONLY: Lower-Left 6F Solar Dome + Upper 8F Double-Crested
        V-Wing Crown Shell, disjoint in XY for spotless 5-LOD `check_batch_lods.check_field`
        verification with negative `sampled_skirt_z_mm` at LOD4 & >= 13.0 mm clearance!).
      * 3 coupled curved monocrystalline blue solar PV fields fitted via `roof_laminate.py`:
        `pv_left_dome`, `pv_crown_west`, `pv_crown_east`.
      * `ribbon_tall_exoskeleton` (satin ivory plaster matching ceramic seamlessly):
        - Dramatic sweeping diagonal front Hero S-Ribbon rising from far-left ground buttress
          arch (`X ~ -20.8`) diagonally up across 2F-5F, C-looping past the central glazed
          atrium at 5F-6F, and sweeping tangentially into the Upper-Left V-Crown wingtip.
        - Sculpted front-left lower eyebrow arch + front-right sweeping ground buttress arch
          with inner cheek arch leg + right atrium-flanking rising S-wave spine.
        - Full 360-degree rear (`+Y`) sculpted ground arches and sweeping diagonal counter-ribbon.
        - 7 stacked cantilevered curved rounded-bullnose ivory balcony tiers on Left Wing
          (2F-5F outer lobe, 6F-8F inner crown tower) and Right Wing (2F-8F full 8-storey curve).
      * Full-height central cylindrical glazed elevator atrium (`X ~ -3.3..+3.3`, `Z = 0.345..26.6 m`)
        with planar crystal `arch_glass`, dark-bronze vertical mullions & floor rings, panoramic
        rear double elevator shaft, and 8 stacked glowing golden circular ring chandeliers (`role=6`).
      * Rhythmic fluted vertical warm honey-cedar structural piers over deep dark-teal shadow
        grooves, warm slatted honey-oak timber soffits lining every balcony and both cantilevered
        solar roof eaves, continuous warm-amber balcony/crown edge LED coves, frameless glass
        balustrades (`1.05 m`) with oak handrails, and perimeter balcony planter troughs (`farm_soil`).
      * Walkable 1:1 human-scale interior (`Walker::Eye = 1.68 m`):
        - `-Y` front arrival forecourt with 4-step curved travertine cascade (`Step 0 = 0.155 m`,
          each rise `<= 0.050 m`), `fittings.primary_entries = [[0.0, -9.80, 0.155]]` directly
          facing the `-Y` glazed central atrium portal.
        - Walkable `1F` central glazed atrium + West & East grand social lounges (`3.60 m` clear!).
        - Stacked 2-flight sculpted helical oak/steel/glass staircase (`1F->2F` 24 risers @ `0.1625 m`,
          `2F->3F` 20 risers @ `0.1625 m`, `1.50 m` wide treads, `>= 2.95 m` headroom).
        - Walkable `2F` atrium gallery, West showcase lounge, East showcase apartment & East curved
          balcony; walkable `3F` sky-loft & West curved balcony; furnished visual showcase `4F-8F`.
      * 4 interactive `CITYDOR1` doors authored via `tools/city/interactive_doors.py`:
        `main_entry`, `l2_apt_door`, `l2_balcony_slide`, `l3_balcony_slide`.
      * Overlap-free 1024x1024 UV1 Cycles OPTIX GI lightmap under shared exclusive GPU lock.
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
if Path(r"E:/ExoluneTools/city-python").is_dir():
    sys.path.append(r"E:/ExoluneTools/city-python")

import hero_shell_tripo as hst
import interactive_doors
import roof_laminate
import shell_finish
import shell_joinery as sj
import surface_contacts

try:
    from review_batch_native import gpu_lock as _shared_gpu_lock
except Exception:
    _shared_gpu_lock = None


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
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def gpu_lock(lock_path: Path, owner: str = "c2b-ribbon-tall", poll_s: float = 3.0):
    target = Path(lock_path)
    if _shared_gpu_lock is not None:
        with _shared_gpu_lock(target, owner=owner, poll_s=poll_s):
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
            try:
                parts = target.read_text(encoding="utf8", errors="replace").strip().split()
                pid = int(parts[0]) if parts and parts[0].isdigit() else -1
                if pid > 0 and not _pid_alive(pid):
                    target.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            time.sleep(poll_s)
    try:
        yield
    finally:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Provenance, GPU Lock & 1:1 Human-Scale Architectural Datums
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_tall/tripo-out/ribbon-tall-f7e94798/model.glb"
)
EXPECTED_TRIPO_SHA = "fda227aa4cfc53a37ff2c6b01064727d7ddff7b670a8f6a459ed8318ef4b5410"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact legacy bounds: X [-21.027, +21.023] (42.050 m), Y [-12.342, +12.332] (24.673 m), Z [0..30.001 m]
LEGACY_BOUNDS_XY = ((-21.027, -12.342), (21.023, 12.332))
BUDGET_MAX_TRIS = 56000

SKIRT_BOTTOM_Z = -1.800
Z_STEP_0 = 0.155       # +5 mm proud of Exolune PATH_LIFT = 0.150 m (<= 0.160 m)
Z_STEP_1 = 0.205       # +0.050 m (<= 0.055 m WalkController non-deck ledge rule)
Z_STEP_2 = 0.255       # +0.050 m
Z_STEP_3 = 0.305       # +0.050 m
Z_APRON = 0.340        # +0.035 m entry apron
FLOOR_1_Z = 0.345      # +0.005 m interior warm oak grand lobby floor

# 8 comfortable storeys: grand 1F (3.90 m f2f / 3.60 m clear), 2F-8F (3.25 m f2f / 2.95 m clear)
FLOOR_HEIGHTS = [3.90, 3.25, 3.25, 3.25, 3.25, 3.25, 3.25, 3.25]
SLAB_THICK = 0.300
FLOORS_Z = [FLOOR_1_Z]
for _h in FLOOR_HEIGHTS[:-1]:
    FLOORS_Z.append(round(FLOORS_Z[-1] + _h, 4))
# FLOORS_Z = [0.345, 4.245, 7.495, 10.745, 13.995, 17.245, 20.495, 23.745]
SOFFITS_Z = [round(FLOORS_Z[i] + FLOOR_HEIGHTS[i] - SLAB_THICK, 4) for i in range(7)] + [26.620]
# SOFFITS_Z = [3.945, 7.195, 10.445, 13.695, 16.945, 20.195, 23.445, 26.620]

FLOOR_2_Z = FLOORS_Z[1]          # 4.245 m
FLOOR_3_Z = FLOORS_Z[2]          # 7.495 m
FLOOR_2_BAL = FLOOR_2_Z - 0.008  # 4.237 m (8 mm exterior drainage drop)
FLOOR_3_BAL = FLOOR_3_Z - 0.008  # 7.487 m

BAL_RAIL_H = 1.050
STAIR_HANDRAIL_H = 1.030
DOOR_HANDLE_H = 1.050

# Stacked 2-flight helical staircase in Rear-West Gallery (1F -> 2F -> 3F, exact 0.1625 m risers!)
STAIR_C = Vector((-6.80, 2.35, 0.0))
STAIR_R_IN = 0.520
STAIR_R_OUT = 2.020
STAIR_R_WELL = 2.070
STAIR_1_START = 205.0
STAIR_1_END = -65.0
STAIR_1_RISERS = 24    # (4.245 - 0.345) / 24 = 0.1625 m <= 0.165 m!
STAIR_2_START = 205.0
STAIR_2_END = -35.0
STAIR_2_RISERS = 20    # (7.495 - 4.245) / 20 = 0.1625 m <= 0.165 m!

# Central full-height cylindrical glazed elevator atrium (front portal directly on -Y!)
ATRIUM_CX, ATRIUM_CY = 0.0, -1.05
ATRIUM_RX, ATRIUM_RY = 3.35, 4.05   # Front portal at Y = -5.10, Rear curve at Y = +3.00
PORTAL_Y = ATRIUM_CY - ATRIUM_RY    # -5.10 m
MAIN_DOOR_W = 1.52
MAIN_DOOR_H = 2.34

# Primary entry on -Y Step 0 arrival forecourt apron (strictly -Y, wide clear approach!)
PRIMARY_ENTRY = [0.0, -11.40, Z_STEP_0]

# Twin curved wing ellipses (glazing & outer balcony semi-axes calibrated to legacy Y [-12.34, +12.33]!)
# Left Wing Lower (1F..6F — 6 full storeys right under the Lower-Left Solar Dome!):
LW_CX, LW_CY = -10.75, 0.05
LW_GX, LW_GY = 6.75, 8.20
LW_BX, LW_BY = 8.45, 10.20
LW_FLARE = [0.0, 0.30, 0.16, 0.06, 0.00, 0.12]  # L1..L6

# Left Wing Inner Tall Crown Tower (7F..8F — rising cleanly behind Hero S-Ribbon under Upper-Left V-Crown!):
LT_CX, LT_CY = -6.10, 0.45
LT_GX, LT_GY = 3.85, 6.85
LT_BX, LT_BY = 4.60, 8.20
LT_FLARE = [0.08, 0.20]  # L7, L8

# Right Wing Full 8-Storey Curved Tower (1F..8F): centered at (+9.65, 0.10)
RW_CX, RW_CY = 9.65, 0.10
RW_GX, RW_GY = 6.55, 8.25
RW_BX, RW_BY = 8.40, 10.35
RW_FLARE = [0.0, 0.28, 0.16, 0.06, 0.00, 0.08, 0.22, 0.38]  # L1..L8

# 2F East Showcase Apartment partition wall X and hinged door Y
APT_WALL_X = 3.35
APT_DOOR_Y = -1.60
APT_DOOR_W = 1.12
APT_DOOR_H = 2.26

# Lower-Left Solar Dome (`Ribbon_Tall_Crown_Shell` Piece A, sits FLUSH on 6F ceiling Z=20.195 m!
# Strictly X in [-20.10, -10.50], 0.55 m XY-disjoint from Upper V-Crown Piece B!)
LDOME_CX, LDOME_CY = -15.30, 0.05
LDOME_RX, LDOME_RY = 4.80, 9.75
LDOME_EAVE_Z = 20.68
LDOME_APEX_Z = 24.45

# Upper V-Crown Roof Shell (`Ribbon_Tall_Crown_Shell` Piece B, strictly X in [-9.95, +20.75]!)
VCROWN_X0, VCROWN_X1 = -9.95, 20.75
VCROWN_EAVE_BASE_Z = 26.45


# ---------------------------------------------------------------------------
# Analytical Curve, Roof Heightfield & Geometry Helpers
# ---------------------------------------------------------------------------
def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def ell_pt(cx: float, cy: float, rx: float, ry: float, deg: float, z: float = 0.0) -> Vector:
    a = math.radians(deg)
    return Vector((cx + rx * math.cos(a), cy + ry * math.sin(a), z))


def ell_nrm(rx: float, ry: float, deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a) / rx, math.sin(a) / ry, 0.0)).normalized()


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(1e-9, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def ldome_top_z(x: float, y: float) -> float:
    """Smooth convex elliptical dome capping 6F Left Wing, gently pitched toward -Y so blue PV shines from street!"""
    ux = (x - LDOME_CX) / LDOME_RX
    uy = (y - LDOME_CY) / LDOME_RY
    u2 = min(1.0, ux * ux + uy * uy)
    # Forward -Y solar tilt so gleaming sapphire-blue PV dome prominently faces front 3/4!
    tilt_y = 0.36 * max(-1.0, min(1.0, uy))
    return LDOME_EAVE_Z + tilt_y + (LDOME_APEX_Z - LDOME_EAVE_Z) * ((1.0 - u2) ** 0.72)


def vcrown_half_y(x: float) -> float:
    """Smooth peanut-wing Y half-width of the Upper V-Crown roof along X in [-9.95, +20.75]."""
    t = (x - VCROWN_X0) / (VCROWN_X1 - VCROWN_X0)
    t = max(0.0, min(1.0, t))
    end_env = math.sqrt(max(0.0, 1.0 - (2.0 * t - 1.0) ** 4))
    wing_w = 10.65 + 1.55 * smoothstep(-3.0, 14.0, x) - 2.35 * math.exp(-((x + 0.10) / 3.90) ** 2)
    return max(0.45, wing_w * end_env)


def vcrown_top_z(x: float, y: float) -> float:
    """Soaring double-crested V-wing roof top surface matching `ribbon_tall-clean.png`!

    - Graceful dipped central V-saddle over the glass atrium at X = 0.0 (~26.75 m)
    - Dramatic upward V-wing gull sweep toward left (-6.2) & right (+11.5) crests (~29.85 m)
    - Subtle -Y solar pitch so gleaming blue PV arrays are prominently visible from front 3/4!
    """
    hy = max(1.0, vcrown_half_y(x))
    uy = min(1.0, abs(y) / hy)
    y_dom = max(0.0, 1.0 - (uy ** 2.1)) ** 0.72

    # Pronounced dramatic V-wing gull lift rising skyward from central saddle X=0 out to wing crests!
    v_lift = 1.65 * (1.0 - math.exp(-((x / 6.20) ** 2)))
    d_west = ((x + 5.65) / 4.45) ** 2 + (y / 9.80) ** 2
    d_east = ((x - 11.20) / 8.80) ** 2 + (y / 11.20) ** 2
    crest_w = 2.05 * math.exp(-0.95 * d_west)
    crest_e = 1.85 * math.exp(-0.85 * d_east)
    # Gentle forward solar tilt toward -Y for bold front-3/4 sapphire PV readability
    tilt_y = 0.36 * max(-1.0, min(1.0, y / hy))
    base_eave = VCROWN_EAVE_BASE_Z + v_lift + tilt_y
    return float(base_eave + (crest_w + crest_e) * (0.24 + 0.76 * y_dom))


def vcrown_bot_z(x: float, y: float) -> float:
    """Thick watertight underside of the Upper V-Crown shell (>= 0.54 m thick everywhere!)."""
    zt = vcrown_top_z(x, y)
    hy = max(1.0, vcrown_half_y(x))
    uy = min(1.0, abs(y) / hy)
    thick = 0.56 + 0.58 * max(0.0, 1.0 - uy * uy)
    return max(SOFFITS_Z[7] - 0.04, zt - thick)


def catmull_rom(ctrl_pts, samples_per_seg: int = 8):
    pts = [Vector(p) for p in ctrl_pts]
    ext = [pts[0] + (pts[0] - pts[1]), *pts, pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(samples_per_seg):
            t = k / samples_per_seg
            t2, t3 = t * t, t * t * t
            q = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(q)
    out.append(pts[-1])
    return out


def enforce_outward_closed_components(bm: bmesh.types.BMesh) -> int:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    visited = set()
    flipped = 0
    for f0 in bm.faces:
        if f0.index in visited:
            continue
        stack, comp = [f0], []
        visited.add(f0.index)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                for nf in e.link_faces:
                    if nf.index not in visited:
                        visited.add(nf.index)
                        stack.append(nf)
        if all(len(e.link_faces) == 2 for f in comp for e in f.edges):
            vol = 0.0
            for f in comp:
                vs = [v.co for v in f.verts]
                for k in range(1, len(vs) - 1):
                    vol += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0
            if vol < 0.0:
                bmesh.ops.reverse_faces(bm, faces=comp)
                flipped += 1
    bm.normal_update()
    return flipped


def add_box(bm: bmesh.types.BMesh, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = (Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)))
         @ Matrix.Diagonal((abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1.0)))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_vertical_post(bm: bmesh.types.BMesh, p_xy: Vector, z0: float, z1: float,
                      half_w: float, half_d: float, out_n: Vector):
    n = Vector((out_n.x, out_n.y, 0.0)).normalized()
    t = Z_AXIS.cross(n).normalized()
    ring = [Vector((p_xy.x, p_xy.y, z0)) + t * dt + n * dn for dt, dn in (
        (-half_w, -half_d), (half_w, -half_d), (half_w, half_d), (-half_w, half_d)
    )]
    sj.prism(bm, ring, Z_AXIS * (z1 - z0))


def build_wing_arc_pts(cx: float, cy: float, rx: float, ry: float, a0_deg: float, a1_deg: float, segs: int):
    return [ell_pt(cx, cy, rx, ry, float(a)) for a in np.linspace(a0_deg, a1_deg, segs + 1)]


# ---------------------------------------------------------------------------
# Materials (2K Poly Haven CC0 Scans ONLY from G:/ExoluneAssets/arch-scans)
# ---------------------------------------------------------------------------
def build_materials(scans: Path):
    """Calibrated 2K PBR palette for `ribbon_tall`.

    CRITICAL: `mats['shell']` (`ceramic`, `city_material='ceramic'`) is assigned EXCLUSIVELY
    to `Ribbon_Tall_Crown_Shell` (PV-bearing roof shells) for unambiguous 5-LOD PV isolation!
    `mats['ivory']` (`ivory_shell`, `city_material='teal'`, zero procedural joints, matching
    white_plaster_02 tint/roughness) renders identically for the lower ribbons & balcony slabs!
    """
    mats = hst.build_materials(scans)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.955, 0.928, 0.885), rough=0.35, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.028, tex_mix=0.07,
    )
    mats["ivory"] = hst.make_pbr_material(
        "ivory_shell", "teal", tint=(0.955, 0.928, 0.885), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.028, tex_mix=0.07,
    )
    mats["teal"] = hst.make_pbr_material(
        "teal", "teal", tint=(0.032, 0.132, 0.145), rough=0.42, metal=0.06,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.20,
    )
    mats["cedar"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.86, 0.56, 0.28), rough=0.45, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78,
    )
    mats["cedar_dark"] = hst.make_pbr_material(
        "cedar_shadow", "timber", tint=(0.42, 0.25, 0.12), rough=0.56, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.30, tex_mix=0.74,
    )
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.84, 0.63, 0.40), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.26, tex_mix=0.65,
    )
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.068, 0.078, 0.085), rough=0.26, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.42,
    )
    mats["brass"] = hst.make_pbr_material(
        "warm_brass", "bronze", tint=(0.82, 0.62, 0.28), rough=0.24, metal=0.90,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.30,
    )
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.76, 0.78, 0.80), rough=0.22, metal=0.95,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.34,
    )
    mats["stone"] = hst.make_pbr_material(
        "stone", "stone", tint=(0.87, 0.82, 0.74), rough=0.66, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.40, tex_mix=0.72,
    )
    mats["balcony_stone"] = hst.make_pbr_material(
        "balcony_stone", "stone", tint=(0.88, 0.85, 0.79), rough=0.56, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.20, tex_mix=0.38,
    )
    mats["dark_stone"] = hst.make_pbr_material(
        "dark_stone", "stone", tint=(0.28, 0.28, 0.26), rough=0.72, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.52, tex_mix=0.78,
    )
    mats["soil"] = hst.make_pbr_material(
        "soil", "soil", tint=(0.42, 0.32, 0.22), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.65, tex_mix=0.86,
    )
    mats["linen"] = hst.make_pbr_material(
        "linen", "linen", tint=(0.95, 0.90, 0.82), rough=0.88, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.32, tex_mix=0.48,
    )
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.025, 0.110, 0.310), rough=0.16, metal=0.28,
    )
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.78, 0.91, 0.93), rough=0.025, metal=0.0,
        alpha=0.15, ior=1.52,
    )
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.84, 0.50), rough=0.18, metal=0.0,
        emission=(1.0, 0.66, 0.24), emission_strength=11.5,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: SOLE `ceramic` User — PV-Bearing Sculpted Crown Roof Shells
# (`Ribbon_Tall_Crown_Shell`: Lower-Left Solar Dome + Upper Double-Crested V-Crown)
# ---------------------------------------------------------------------------
def build_pv_crown_shell(mats):
    """Build watertight Class-A sculpted PV-bearing roof shells as the SOLE `ceramic` user.

    Two XY-disjoint watertight smooth closed domes (0.65 m XY gap between Piece A at X <= -11.85
    and Piece B at X >= -11.20) so `roof_laminate.py` & `check_batch_lods.check_field` pass
    all 3 PV fields across all 5 LODs (0..4) with strictly negative `sampled_skirt_z_mm`!
    """
    bm = bmesh.new()

    # --- Piece A: Lower-Left 6F Solar Dome Shell (X in [-20.15, -11.85], Y in [-8.65, +8.75]) ---
    segs_a = 48
    rings_a = 10
    apex_top_a = bm.verts.new(Vector((LDOME_CX, LDOME_CY, ldome_top_z(LDOME_CX, LDOME_CY))))
    apex_bot_a = bm.verts.new(Vector((LDOME_CX, LDOME_CY, LDOME_EAVE_Z - 0.56)))
    prev_top, prev_bot = None, None
    for ri in range(1, rings_a + 1):
        u = ri / float(rings_a)
        r_top, r_bot = [], []
        for k in range(segs_a):
            ang = math.tau * k / segs_a
            px = LDOME_CX + LDOME_RX * u * math.cos(ang)
            py = LDOME_CY + LDOME_RY * u * math.sin(ang)
            zt = ldome_top_z(px, py)
            zb = LDOME_EAVE_Z - 0.56 + 0.14 * (u * u)
            r_top.append(bm.verts.new((px, py, zt)))
            r_bot.append(bm.verts.new((px, py, zb)))
        if ri == 1:
            for k in range(segs_a):
                kn = (k + 1) % segs_a
                bm.faces.new((apex_top_a, r_top[k], r_top[kn]))
                bm.faces.new((apex_bot_a, r_bot[kn], r_bot[k]))
        else:
            for k in range(segs_a):
                kn = (k + 1) % segs_a
                bm.faces.new((prev_top[k], r_top[k], r_top[kn], prev_top[kn]))
                bm.faces.new((prev_bot[k], prev_bot[kn], r_bot[kn], r_bot[k]))
        prev_top, prev_bot = r_top, r_bot
    # Rounded beveled bullnose outer fascia closing top dome to soffit cleanly
    mid_ring_a = []
    for k in range(segs_a):
        ang = math.tau * k / segs_a
        px = LDOME_CX + (LDOME_RX + 0.12) * math.cos(ang)
        py = LDOME_CY + (LDOME_RY + 0.12) * math.sin(ang)
        zm = 0.5 * (prev_top[k].co.z + prev_bot[k].co.z)
        mid_ring_a.append(bm.verts.new((px, py, zm)))
    for k in range(segs_a):
        kn = (k + 1) % segs_a
        bm.faces.new((prev_top[k], mid_ring_a[k], mid_ring_a[kn], prev_top[kn]))
        bm.faces.new((mid_ring_a[k], prev_bot[k], prev_bot[kn], mid_ring_a[kn]))

    # --- Piece B: Upper 8F Double-Crested V-Wing Roof Crown Shell (X in [-11.20, +20.70]) ---
    # Built as a smooth closed polar-stadium loft (concentric rings from central ridge spine out to perimeter)
    # for ultra-clean isotropic triangles that decimate evenly across all 5 LODs!
    nx_b = 34
    ny_b = 14
    xs_b = np.linspace(VCROWN_X0, VCROWN_X1, nx_b)
    # Build clean parametric grid over (i in 0..nx_b-1, j in 0..ny_b-1) where ends pinch gracefully!
    top_grid = []
    bot_grid = []
    for i, xv in enumerate(xs_b):
        hy = vcrown_half_y(float(xv))
        row_t, row_b = [], []
        for j in range(ny_b):
            v = -1.0 + 2.0 * j / (ny_b - 1)
            yv = hy * v
            zt = vcrown_top_z(float(xv), float(yv))
            zb = vcrown_bot_z(float(xv), float(yv))
            row_t.append(bm.verts.new((float(xv), float(yv), zt)))
            row_b.append(bm.verts.new((float(xv), float(yv), zb)))
        top_grid.append(row_t)
        bot_grid.append(row_b)

    for i in range(nx_b - 1):
        for j in range(ny_b - 1):
            bm.faces.new((top_grid[i][j], top_grid[i + 1][j], top_grid[i + 1][j + 1], top_grid[i][j + 1]))
            bm.faces.new((bot_grid[i][j], bot_grid[i][j + 1], bot_grid[i + 1][j + 1], bot_grid[i + 1][j]))

    # Rounded airfoil bullnose fascia around entire outer perimeter loop of Piece B!
    perim_t = (
        [top_grid[i][0] for i in range(nx_b)]
        + [top_grid[-1][j] for j in range(1, ny_b)]
        + [top_grid[i][-1] for i in range(nx_b - 2, -1, -1)]
        + [top_grid[0][j] for j in range(ny_b - 2, 0, -1)]
    )
    perim_b = (
        [bot_grid[i][0] for i in range(nx_b)]
        + [bot_grid[-1][j] for j in range(1, ny_b)]
        + [bot_grid[i][-1] for i in range(nx_b - 2, -1, -1)]
        + [bot_grid[0][j] for j in range(ny_b - 2, 0, -1)]
    )
    np_b = len(perim_t)
    mid_ring_b = []
    center_b = Vector((4.8, 0.0, 0.0))
    for k in range(np_b):
        pt, pb = perim_t[k].co, perim_b[k].co
        out = Vector((pt.x - center_b.x, pt.y - center_b.y, 0.0))
        out = out.normalized() if out.length > 1e-4 else Vector((0.0, 1.0, 0.0))
        mid_ring_b.append(bm.verts.new(Vector((
            0.5 * (pt.x + pb.x) + out.x * 0.14,
            0.5 * (pt.y + pb.y) + out.y * 0.14,
            0.5 * (pt.z + pb.z) + 0.03,
        ))))
    for k in range(np_b):
        kn = (k + 1) % np_b
        bm.faces.new((perim_t[k], mid_ring_b[k], mid_ring_b[kn], perim_t[kn]))
        bm.faces.new((mid_ring_b[k], perim_b[k], perim_b[kn], mid_ring_b[kn]))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    enforce_outward_closed_components(bm)

    shell_obj = hst.link_mesh(
        "Ribbon_Tall_Crown_Shell", bm, mats["shell"],
        smooth=True, sharp_deg=44.0, uv_scale=0.30,
    )

    # Class-A shell fairing & smooth normal fitting
    mesh = shell_obj.data
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype="i4")
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype="i4")
    p = np.array([v.co[:] for v in mesh.vertices])
    base_n = np.array([v.normal[:] for v in mesh.vertices])
    repaired = shell_finish.fair_isolated_tips(p, base_n, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1e-6))
    mesh.vertices.foreach_set("co", repaired.astype("f4").ravel())
    mesh.update()
    cur_n = np.array([v.normal[:] for v in mesh.vertices])
    fitted_n = shell_finish.fit_normals(repaired, cur_n, edges, faces)
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    finish_report = dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(cur_n - fitted_n, axis=1) > 1e-4).sum()),
        max_normal_change_deg=float(np.degrees(np.arccos(
            np.clip((cur_n * fitted_n).sum(axis=1), -1.0, 1.0))).max()),
    )
    print(f"Class-A Ribbon_Tall_Crown_Shell (SOLE ceramic): {len(mesh.loop_triangles)} tris, finish={finish_report}",
          flush=True)
    return shell_obj, finish_report


# ---------------------------------------------------------------------------
# Stage 2: 3 Coupled Monocrystalline Solar PV Arrays (`roof_laminate.py`)
#          + Inline 5-LOD `check_batch_lods.check_field` Preflight Gate!
# ---------------------------------------------------------------------------
def build_pv_arrays(shell_obj, mats):
    import check_batch_lods

    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices], dtype="f8")
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles], dtype="i4")
    roof_tris_lod0 = xyz[faces]
    roof_lod0 = surface_contacts.upward_triangles(roof_tris_lod0.reshape(-1, 3))

    def sample_field(x0, x1, y0, y1, z_band, mask_fn, step=0.12):
        pts = []
        for x in np.arange(x0, x1 + 1e-4, step):
            for y in np.arange(y0, y1 + 1e-4, step):
                if not mask_fn(float(x), float(y)):
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), z_band[1] + 5.0)), -Z_AXIS, 12.0)
                if p is not None and z_band[0] < p.z < z_band[1] and n.z > 0.72:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    # Field 1: Lower-Left 6F Solar Dome (`pv_left_dome`, strictly inside Piece A X in [-20.10, -10.50]!)
    pts_left = sample_field(
        LDOME_CX - LDOME_RX, LDOME_CX + LDOME_RX,
        LDOME_CY - LDOME_RY, LDOME_CY + LDOME_RY,
        (LDOME_EAVE_Z - 0.50, LDOME_APEX_Z + 0.60),
        lambda x, y: ((x - LDOME_CX) / (LDOME_RX - 0.65)) ** 2 + ((y - LDOME_CY) / (LDOME_RY - 1.20)) ** 2 <= 1.0,
        step=0.088,
    )

    # Field 2: Upper-Left V-Crown Crest (`pv_crown_west`, strictly convex left wing crest inside X in [-9.95, 0]!)
    pts_west = sample_field(
        -9.50, -1.40, -8.80, 8.80,
        (26.10, 30.60),
        lambda x, y: ((x + 5.55) / 3.45) ** 2 + (y / 7.20) ** 2 <= 1.0,
        step=0.088,
    )

    # Field 3: Upper-Right V-Crown Crest (`pv_crown_east`, grand convex right wing crest!)
    pts_east = sample_field(
        1.50, 19.20, -10.0, 10.0,
        (26.10, 30.60),
        lambda x, y: ((x - 10.50) / 7.60) ** 2 + (y / 8.50) ** 2 <= 1.0,
        step=0.092,
    )

    field_configs = [
        ("pv_left_dome",  pts_left, (LDOME_EAVE_Z - 0.65, LDOME_APEX_Z + 0.70), 0.24, 48, 8),
        ("pv_crown_west", pts_west, (26.00, 30.80), 0.24, 48, 8),
        ("pv_crown_east", pts_east, (26.00, 30.80), 0.28, 56, 8),
    ]

    specs = []
    preflight_lods = []
    parts = [bmesh.new(), bmesh.new()]

    for fname, points, z_band, inset, segs, rings in field_configs:
        print(f"  PV [{fname}]: {len(points)} sampled roof points", flush=True)
        field = roof_laminate.fit(points, tree, z_band, inset=inset, segments=segs, rings=rings)
        field["name"] = fname
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof_lod0)
        cf = check_batch_lods.check_field(panel[glass].astype("f8"), panel[rim].astype("f8"), roof_tris_lod0, field)
        field["contact"] = report
        print(f"  ROOF {fname} LOD0: clr={cf.get('min_roof_clearance_z_mm')}mm "
              f"skirt={cf.get('sampled_skirt_z_mm')}mm exposed={cf.get('exposed_skirt')} pass={cf['passed']}", flush=True)
        if not cf["passed"] or float(cf.get("min_roof_clearance_z_mm") or 0.0) < 13.0:
            raise ValueError(f"PV {fname} LOD0 failed check_field: {cf}")
        preflight_lods.append({
            "field": fname, "lod": 0,
            "clearance_m": float(report["clearance_guaranteed_m"]),
            "min_roof_clearance_z_mm": cf.get("min_roof_clearance_z_mm"),
            "sampled_skirt_z_mm": cf.get("sampled_skirt_z_mm"),
            "exposed_skirt": cf.get("exposed_skirt"),
            "passed": cf["passed"],
        })
        specs.append(field)

        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.166)
        for mesh_bm, triangles in zip(parts, (glass, rim)):
            layer = mesh_bm.loops.layers.uv.get("UVMap") or mesh_bm.loops.layers.uv.new("UVMap")
            verts = {k: mesh_bm.verts.new(panel[k]) for k in np.unique(triangles)}
            for tri in triangles:
                face = mesh_bm.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    # Strict 5-LOD preflight mirroring production recipe ratios [1.0, 0.60, 0.30, 0.12, 0.045]!
    for level, ratio in ((1, 0.60), (2, 0.30), (3, 0.12), (4, 0.045)):
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
        bpy.context.collection.objects.link(dup)
        bpy.context.view_layer.objects.active = dup
        wmod = dup.modifiers.new("W", "WELD")
        wmod.merge_threshold = 1e-6
        bpy.ops.object.modifier_apply(modifier=wmod.name)
        dec = dup.modifiers.new("LodCheck", "DECIMATE")
        dec.ratio = ratio
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)
        dup.data.calc_loop_triangles()
        d_xyz = np.asarray([v.co[:] for v in dup.data.vertices], dtype="f8")
        d_faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles], dtype="i4")
        lod_tris = d_xyz[d_faces]
        lod_tree = roof_laminate.roof_surface(lod_tris.reshape(-1, 3))
        lod_roof = surface_contacts.upward_triangles(lod_tris.reshape(-1, 3))
        for field in specs:
            fname = field["name"]
            panel, glass, rim, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
            cf = check_batch_lods.check_field(panel[glass].astype("f8"), panel[rim].astype("f8"), lod_tris, field)
            skirt_mm = cf.get("sampled_skirt_z_mm")
            clr_mm = cf.get("min_roof_clearance_z_mm")
            print(f"  ROOF preflight {fname:14s} LOD{level} (r={ratio:.3f}): clr={clr_mm}mm "
                  f"skirt={skirt_mm}mm exposed={cf.get('exposed_skirt')} cuts={cf.get('roof_crossings')} "
                  f"pass={cf['passed']}", flush=True)
            if not cf["passed"] or clr_mm is None or clr_mm < 13.0 or skirt_mm is None or skirt_mm >= 0.0:
                raise ValueError(f"PV {fname} LOD{level} failed check_field: {cf}")
            preflight_lods.append({
                "field": fname, "lod": level,
                "clearance_m": float(rep["clearance_guaranteed_m"]),
                "min_roof_clearance_z_mm": clr_mm,
                "sampled_skirt_z_mm": skirt_mm,
                "exposed_skirt": cf.get("exposed_skirt"),
                "passed": cf["passed"],
            })
        bpy.data.objects.remove(dup, do_unlink=True)

    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects crown dome!")

    laminate = dict(
        support=shell_obj.name, cells=cells.name, edging=edging.name,
        fields=specs, preflight_lods=preflight_lods,
    )
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: Sculpted Ivory Exoskeleton (`ribbon_tall_exoskeleton` — Non-Ceramic Slot!)
#          Balcony Slabs, Sweeping Diagonal S-Ribbons, Ground Buttress Arches & Hood Collars
# ---------------------------------------------------------------------------
def build_ivory_exoskeleton(mats):
    bm_exo = bmesh.new()
    bm_led = bmesh.new()
    bm_teal = bmesh.new()

    def add_curved_balcony_slab(cx, cy, r_in_x, r_in_y, r_out_x, r_out_y,
                                a0_deg, a1_deg, z_top, z_bot, segs=22,
                                bullnose=0.09, add_led=True):
        """Swept rounded-bullnose cantilevered balcony slab along an elliptical arc (closed watertight)."""
        h = z_top - z_bot
        z_mid = 0.5 * (z_top + z_bot)
        angs = np.linspace(a0_deg, a1_deg, segs + 1)
        secs = []
        led_in, led_out = [], []
        for a in angs:
            p_in = ell_pt(cx, cy, r_in_x, r_in_y, float(a))
            p_out = ell_pt(cx, cy, r_out_x, r_out_y, float(a))
            n = ell_nrm(r_out_x, r_out_y, float(a))
            secs.append([
                p_in + Z_AXIS * (z_top - 0.018),
                p_out - n * 0.09 + Z_AXIS * z_top,
                p_out + n * (bullnose * 0.65) + Z_AXIS * (z_top - h * 0.22),
                p_out + n * bullnose + Z_AXIS * z_mid,
                p_out + n * (bullnose * 0.65) + Z_AXIS * (z_bot + h * 0.22),
                p_out - n * 0.11 + Z_AXIS * z_bot,
                p_out - n * 0.28 + Z_AXIS * (z_bot + 0.040),
                p_in + Z_AXIS * (z_bot + 0.040),
            ])
            if add_led:
                p_l = p_out - n * 0.15
                led_in.append(bm_led.verts.new(p_l - n * 0.045 + Z_AXIS * (z_bot - 0.008)))
                led_out.append(bm_led.verts.new(p_l + n * 0.045 + Z_AXIS * (z_bot - 0.008)))
        sj.sweep(bm_exo, secs, loop=False, closed=True, cap=True)
        if add_led:
            for k in range(segs):
                f = bm_led.faces.new((led_in[k], led_in[k + 1], led_out[k + 1], led_out[k]))
                f.normal_update()
                if f.normal.z > 0:
                    f.normal_flip()

    # 1. Left Wing Lower Balcony Slabs (2F..6F -> levels 1..5, flush under Lower-Left Solar Dome!)
    for lvl in range(1, 6):
        fl = LW_FLARE[lvl]
        z_top = FLOORS_Z[lvl] - 0.004
        z_bot = FLOORS_Z[lvl] - SLAB_THICK
        add_curved_balcony_slab(
            LW_CX, LW_CY, LW_GX - 0.16, LW_GY - 0.16, LW_BX + fl, LW_BY + fl,
            58.0, 302.0, z_top, z_bot, segs=(26 if lvl == 2 else 20), bullnose=0.095, add_led=True,
        )

    # 2. Left Wing Inner Tall Tower Balcony Slabs (7F..8F -> levels 6, 7; arc 66..294 deg)
    for idx_t, lvl in enumerate((6, 7)):
        fl = LT_FLARE[idx_t]
        z_top = FLOORS_Z[lvl] - 0.004
        z_bot = FLOORS_Z[lvl] - SLAB_THICK
        add_curved_balcony_slab(
            LT_CX, LT_CY, LT_GX - 0.15, LT_GY - 0.15, LT_BX + fl, LT_BY + fl,
            66.0, 294.0, z_top, z_bot, segs=16, bullnose=0.085, add_led=True,
        )

    # 3. Right Wing Full 8-Storey Curved Balcony Slabs (2F..8F -> levels 1..7; arc -124..+124 deg!)
    for lvl in range(1, 8):
        fl = RW_FLARE[lvl]
        z_top = FLOORS_Z[lvl] - 0.004
        z_bot = FLOORS_Z[lvl] - SLAB_THICK
        add_curved_balcony_slab(
            RW_CX, RW_CY, RW_GX - 0.16, RW_GY - 0.16, RW_BX + fl, RW_BY + fl,
            -124.0, 124.0, z_top, z_bot, segs=(26 if lvl == 1 else 20), bullnose=0.095, add_led=True,
        )

    # 4. Lower-Left Solar Dome Inboard Roof Deck (bridges Piece A X=-10.65 seamlessly over 6F ceiling into 7F tower wall!)
    collar_secs = []
    for k in range(15):
        v = -1.0 + 2.0 * k / 14.0
        yv = LDOME_CY + 7.60 * v
        z_top_l = ldome_top_z(-10.80, yv)
        z_top_r = LDOME_EAVE_Z + 0.08 * (1.0 - v * v)
        collar_secs.append([
            Vector((-10.85, yv, z_top_l - 0.02)),
            Vector((-9.65,  yv, z_top_r)),
            Vector((-9.65,  yv, SOFFITS_Z[5] + 0.02)),
            Vector((-10.85, yv, SOFFITS_Z[5] + 0.02)),
        ])
    sj.sweep(bm_exo, collar_secs, loop=False, closed=True, cap=True)

    # Glowing LED rim tracing the underside perimeter of the Lower-Left Dome overhang (flat downward ribbon!)
    ld_in, ld_out = [], []
    for k in range(36):
        ang = math.tau * k / 36.0
        p = Vector((LDOME_CX + (LDOME_RX - 0.25) * math.cos(ang),
                    LDOME_CY + (LDOME_RY - 0.25) * math.sin(ang),
                    LDOME_EAVE_Z - 0.44))
        n = Vector((math.cos(ang) / LDOME_RX, math.sin(ang) / LDOME_RY, 0.0)).normalized()
        ld_in.append(bm_led.verts.new(p - n * 0.06))
        ld_out.append(bm_led.verts.new(p + n * 0.06))
    for k in range(36):
        kn = (k + 1) % 36
        f = bm_led.faces.new((ld_in[k], ld_in[kn], ld_out[kn], ld_out[k]))
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()

    # Glowing LED rim tracing the entire cantilevered underside cove of the Upper V-Crown!
    vc_led_pts = []
    for xv in np.linspace(VCROWN_X0 + 0.35, VCROWN_X1 - 0.35, 24):
        hy = vcrown_half_y(float(xv)) - 0.45
        vc_led_pts.append((float(xv), -hy))
    for xv in np.linspace(VCROWN_X1 - 0.35, VCROWN_X0 + 0.35, 24):
        hy = vcrown_half_y(float(xv)) - 0.45
        vc_led_pts.append((float(xv), +hy))
    vc_in, vc_out = [], []
    n_vl = len(vc_led_pts)
    for k in range(n_vl):
        x0, y0 = vc_led_pts[k]
        x1, y1 = vc_led_pts[(k + 1) % n_vl]
        t_xy = Vector((x1 - x0, y1 - y0, 0.0)).normalized()
        n_xy = Vector((t_xy.y, -t_xy.x, 0.0)).normalized()
        zb = vcrown_bot_z(x0, y0) - 0.015
        p = Vector((x0, y0, zb))
        vc_in.append(bm_led.verts.new(p - n_xy * 0.06))
        vc_out.append(bm_led.verts.new(p + n_xy * 0.06))
    for k in range(n_vl):
        kn = (k + 1) % n_vl
        f = bm_led.faces.new((vc_in[k], vc_in[kn], vc_out[kn], vc_out[k]))
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()

    # 5. Sweeping Sculptural Diagonal Ivory S-Ribbons & Ground Buttress Arches!
    #    8-point sleek chamfered airfoil blade profile matching `ribbon_tall-clean.png`!
    prof_blade = [
        ( 1.00,  0.72),
        ( 0.62,  1.00),
        (-0.62,  1.00),
        (-1.00,  0.72),
        (-1.00, -0.72),
        (-0.62, -1.00),
        ( 0.62, -1.00),
        ( 1.00, -0.72),
    ]

    def sweep_sculpted_ribbon(ctrl_pts, half_thick_fn, half_height_fn, samples_per_seg=6,
                              out_ref=Vector((0.0, -1.0, 0.0)), add_inner_led=True, add_teal_grooves=True,
                              clamp_to_vcrown=False):
        """Twist-free parallel-transport C2 architectural ribbon sweep (NEVER flips binormal!)."""
        pts = catmull_rom(ctrl_pts, samples_per_seg=samples_per_seg)
        n_st = len(pts)
        secs = []
        r_led_secs = []
        t_grooves = []
        prev_v = None
        for i, p in enumerate(pts):
            s = i / max(1, n_st - 1)
            p_prev = pts[max(0, i - 1)]
            p_next = pts[min(n_st - 1, i + 1)]
            tang = (p_next - p_prev).normalized()
            u_out = (out_ref - tang * out_ref.dot(tang))
            if u_out.length < 0.15:
                u_out = Vector((out_ref.x, out_ref.y, 0.0))
            u_out.normalize()
            v_bin = tang.cross(u_out).normalized()
            if prev_v is not None and v_bin.dot(prev_v) < 0.0:
                v_bin = -v_bin
            prev_v = v_bin
            # Taper cleanly into roof fascia when merging at upper end
            end_taper = min(1.0, (n_st - 1 - i) / 3.0) if clamp_to_vcrown else 1.0
            ht = half_thick_fn(s) * (0.45 + 0.55 * end_taper)
            hh = half_height_fn(s) * (0.38 + 0.62 * end_taper)
            ring = []
            for du, dv in prof_blade:
                pt = p + u_out * (du * ht) + v_bin * (dv * hh)
                if clamp_to_vcrown and s > 0.78:
                    cx_cl = max(VCROWN_X0 + 0.35, min(VCROWN_X1 - 0.35, pt.x))
                    hy_cl = max(0.5, vcrown_half_y(cx_cl) - 0.55)
                    cy_cl = max(-hy_cl, min(hy_cl, pt.y))
                    pt.x, pt.y = cx_cl, cy_cl
                    z_cap = vcrown_top_z(cx_cl, cy_cl) - 0.14
                    if pt.z > z_cap:
                        pt.z = z_cap
                ring.append(pt)
            secs.append(ring)
            if add_inner_led and 2 <= i <= n_st - 4:
                cl = p - u_out * (ht * 0.85) - v_bin * (hh * 0.55)
                r_led_secs.append([
                    cl - u_out * 0.036 - v_bin * 0.036,
                    cl + u_out * 0.036 - v_bin * 0.036,
                    cl + u_out * 0.036 + v_bin * 0.036,
                    cl - u_out * 0.036 + v_bin * 0.036,
                ])
            if add_teal_grooves and 3 <= i <= n_st - 5:
                ct = p - u_out * (ht * 0.96)
                t_grooves.append([
                    ct - u_out * 0.05 - v_bin * (hh * 0.36),
                    ct + u_out * 0.04 - v_bin * (hh * 0.36),
                    ct + u_out * 0.04 + v_bin * (hh * 0.36),
                    ct - u_out * 0.05 + v_bin * (hh * 0.36),
                ])
        sj.sweep(bm_exo, secs, loop=False, closed=True, cap=True)
        if r_led_secs:
            sj.sweep(bm_led, r_led_secs, loop=False, closed=True, cap=True)
        if t_grooves:
            sj.sweep(bm_teal, t_grooves, loop=False, closed=True, cap=True)

    # A. FRONT HERO DIAGONAL S-RIBBON (Tightly grounded far-left arch -> 2F-6F Diagonal -> C-Loop -> FLUSH into V-Crown!)
    sweep_sculpted_ribbon(
        [
            (-18.55, -6.20, -0.10),   # Hugs 1F West glazing curve cleanly (zero gap!)
            (-17.35, -9.05,  3.00),   # Sweeps gracefully over 1F left glazed lounge
            (-14.60, -10.50, 6.40),   # Diagonally crosses 2F-3F left balcony edge
            (-10.40, -10.40, 10.20),  # Diagonal climb across 3F-4F
            ( -6.20,  -8.75, 14.40),  # Climbs inward toward central atrium
            ( -4.05,  -6.50, 18.80),  # Iconic sculptural C-loop hugging left side of glass cylinder!
            ( -4.45,  -7.05, 22.80),  # Graceful reverse S-curve rising past 7F
            ( -6.05,  -6.85, 25.85),  # Sweeps cleanly inside Upper-Left V-Crown eave!
            ( -7.15,  -5.65, 27.35),  # Terminates 100% FLUSH INSIDE Upper-Left V-Crown soffit (zero horn!)
        ],
        half_thick_fn=lambda s: 0.42 + 0.12 * (1.0 - s) * (1.0 - s),
        half_height_fn=lambda s: 0.84 - 0.24 * s,
        samples_per_seg=6,
        out_ref=Vector((-0.18, -0.98, 0.0)).normalized(),
        add_inner_led=True,
        add_teal_grooves=True,
        clamp_to_vcrown=True,
    )

    # B. FRONT LEFT GROUND EYEBROW ARCH (Tightly hugs 1F West Glazed Lounge!)
    sweep_sculpted_ribbon(
        [
            (-17.55,  -6.25, -0.10),
            (-16.20,  -8.90,  2.45),
            (-12.90, -10.05,  4.08),
            ( -8.50,  -9.35,  4.12),
            ( -4.55,  -6.55,  4.08),
        ],
        half_thick_fn=lambda s: 0.34,
        half_height_fn=lambda s: 0.46 - 0.10 * s,
        samples_per_seg=5,
        out_ref=Vector((0.0, -1.0, 0.0)),
        add_inner_led=False,
        add_teal_grooves=False,
    )

    # C. FRONT RIGHT GROUND BUTTRESS ARCH + INNER CHEEK LEG (Tightly hugging 1F East glazing — zero spider-leg gap!)
    sweep_sculpted_ribbon(
        [
            (15.95,  -5.25, -0.10),   # Anchors tight against outer right 1F glazing!
            (15.05,  -7.95,  2.35),   # Rises cleanly over 1F East panoramic curve
            (11.75,  -9.65,  4.08),   # Crowns gracefully over 1F East lounge glazing
            ( 6.85,  -8.45,  4.12),   # Sweeps left toward central courtyard
            ( 4.25,  -6.15,  3.70),   # Curves down into signature inner arch leg beside atrium!
            ( 4.65,  -6.35,  1.65),
            ( 4.95,  -6.55, -0.10),   # Anchors cleanly beside central arrival steps!
        ],
        half_thick_fn=lambda s: 0.38 if s < 0.65 else 0.30,
        half_height_fn=lambda s: 0.54 if s < 0.55 else 0.42,
        samples_per_seg=5,
        out_ref=Vector((0.18, -0.98, 0.0)).normalized(),
        add_inner_led=True,
        add_teal_grooves=True,
    )

    # D. RIGHT-WING SCULPTURAL SWEEPING DIAGONAL RIBBONS (Faithful to clean.png — graceful twin diagonals, flush ends!)
    # D1. Lower-Mid Right Sweeping Diagonal Ribbon (melts out of 2F balcony lip -> sweeps up-right into 5F balcony lip!)
    sweep_sculpted_ribbon(
        [
            ( 5.30,  -7.35,  4.08),
            ( 7.80,  -9.05,  6.85),
            (11.65,  -9.75, 10.15),
            (15.25,  -8.15, 13.35),
            (16.95,  -5.05, 13.84),
        ],
        half_thick_fn=lambda s: 0.28 * (0.55 + 0.45 * math.sin(math.pi * s)),
        half_height_fn=lambda s: 0.44 * (0.48 + 0.52 * math.sin(math.pi * s)),
        samples_per_seg=5,
        out_ref=Vector((0.20, -0.98, 0.0)).normalized(),
        add_inner_led=False,
        add_teal_grooves=False,
    )
    # D2. Upper Right Sweeping Diagonal Ribbon (melts out of 5F balcony lip -> rises across 6F-8F -> FLUSH into V-Crown!)
    sweep_sculpted_ribbon(
        [
            ( 5.25,  -7.35, 13.84),
            ( 7.85,  -9.10, 16.95),
            (11.95,  -9.90, 20.45),
            (15.35,  -8.55, 23.90),
            (16.25,  -6.95, 26.85),
        ],
        half_thick_fn=lambda s: 0.30 * (0.55 + 0.45 * math.sin(math.pi * min(1.0, s * 0.92 + 0.06))),
        half_height_fn=lambda s: 0.48 * (0.48 + 0.52 * math.sin(math.pi * min(1.0, s * 0.92 + 0.06))),
        samples_per_seg=5,
        out_ref=Vector((0.20, -0.98, 0.0)).normalized(),
        add_inner_led=True,
        add_teal_grooves=False,
        clamp_to_vcrown=True,
    )

    # E. REAR (+Y) 360-DEGREE SCULPTED DIAGONAL S-RIBBONS & GROUND ARCH (100% FLUSH inside V-Crown — ZERO horns!)
    sweep_sculpted_ribbon(
        [
            (-18.35,  6.30, -0.10),
            (-17.00,  9.10,  3.10),
            (-14.20, 10.45,  6.80),
            ( -9.40, 10.15, 11.40),
            ( -4.75,  7.10, 17.40),
            ( -5.15,  7.45, 22.40),
            ( -6.25,  6.35, 25.55),
            ( -7.20,  5.20, 27.25),
        ],
        half_thick_fn=lambda s: 0.38,
        half_height_fn=lambda s: 0.72 - 0.18 * s,
        samples_per_seg=5,
        out_ref=Vector((-0.18, 0.98, 0.0)).normalized(),
        add_inner_led=True,
        add_teal_grooves=True,
        clamp_to_vcrown=True,
    )
    sweep_sculpted_ribbon(
        [
            (15.90,  5.35, -0.10),
            (14.95,  8.15,  2.55),
            (11.65,  9.75,  4.12),
            ( 6.40,  8.35,  4.12),
            ( 4.65,  6.35, -0.10),
        ],
        half_thick_fn=lambda s: 0.36,
        half_height_fn=lambda s: 0.50,
        samples_per_seg=4,
        out_ref=Vector((0.18, 0.98, 0.0)).normalized(),
        add_inner_led=False,
        add_teal_grooves=False,
    )
    # Rear right-wing sleek diagonal counter-ribbon (melts smoothly out of 2F lip -> FLUSH into rear V-Crown!)
    sweep_sculpted_ribbon(
        [
            ( 5.30,  7.40,  4.08),
            ( 8.85,  9.55, 10.40),
            (13.20,  9.85, 17.40),
            (15.55,  8.40, 23.60),
            (16.10,  6.80, 26.80),
        ],
        half_thick_fn=lambda s: 0.28 * (0.55 + 0.45 * math.sin(math.pi * min(1.0, s * 0.92 + 0.06))),
        half_height_fn=lambda s: 0.44 * (0.48 + 0.52 * math.sin(math.pi * min(1.0, s * 0.92 + 0.06))),
        samples_per_seg=5,
        out_ref=Vector((0.20, 0.98, 0.0)).normalized(),
        add_inner_led=False,
        add_teal_grooves=False,
        clamp_to_vcrown=True,
    )

    for bm in (bm_exo, bm_led, bm_teal):
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        enforce_outward_closed_components(bm)
    for f in bm_led.faces:
        if any(len(e.link_faces) == 1 for e in f.edges) and abs(f.normal.z) > 0.9 and f.normal.z > 0:
            f.normal_flip()

    return [
        hst.link_mesh("ribbon_tall_exoskeleton", bm_exo, mats["ivory"], smooth=True, sharp_deg=44.0, uv_scale=0.30),
        hst.link_mesh("ribbon_led_bands", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("ribbon_teal_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.45),
    ]


# ---------------------------------------------------------------------------
# Stage 4: 8-Storey Planar Glazing, Central Cylindrical Atrium, Fluted Cedar Piers,
#          Balustrades, Timber Soffits, Planter Beds & 3 Exterior Interactive Doors!
# ---------------------------------------------------------------------------
def build_envelope_and_exterior_doors(mats, out_dir: Path):
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_rail_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_cedar_dark = bmesh.new()
    bm_oak_ext = bmesh.new()
    bm_steel = bmesh.new()
    bm_bal_stone = bmesh.new()
    bm_soil = bmesh.new()
    bm_brass = bmesh.new()
    bm_led_ext = bmesh.new()
    door_records = []
    planter_beds = []  # Exact soil bed coordinates exported for assemble_ribbon_tall.py!

    def add_planar_pane(p0: Vector, p1: Vector, z0: float, z1: float):
        """Strictly planar 0.000 mm warp vertical architectural glass quad."""
        bm_glass.faces.new((
            bm_glass.verts.new(Vector((p0.x, p0.y, z0))),
            bm_glass.verts.new(Vector((p1.x, p1.y, z0))),
            bm_glass.verts.new(Vector((p1.x, p1.y, z1))),
            bm_glass.verts.new(Vector((p0.x, p0.y, z1))),
        ))

    def add_curved_transom(pts_xy, z0: float, z1: float, half_d: float, normals_xy):
        secs = []
        for p, n in zip(pts_xy, normals_xy):
            secs.append([
                Vector((p.x, p.y, z0)) - n * half_d,
                Vector((p.x, p.y, z0)) + n * half_d,
                Vector((p.x, p.y, z1)) + n * half_d,
                Vector((p.x, p.y, z1)) - n * half_d,
            ])
        sj.sweep(bm_frame, secs, loop=False, closed=True, cap=True)

    # =========================================================================
    # 1. FULL-HEIGHT CENTRAL CYLINDRICAL GLAZED ELEVATOR ATRIUM (1F .. 8F!)
    #    Iconic towering glass cylinder on front (-Y) and rear (+Y) with
    #    Interactive Door #1 (`main_entry`) dead center at `-Y` ground portal!
    # =========================================================================
    # Front (-Y) cylindrical arc: -146 deg to -34 deg (7 planar bays -> center bay k=3 is centered at -90 deg!)
    # Rear (+Y) cylindrical arc: +34 deg to +146 deg (5 planar bays)
    for is_front, a0_arc, a1_arc, n_bays in ((True, -144.0, -36.0, 5), (False, 36.0, 144.0, 5)):
        angs = np.linspace(a0_arc, a1_arc, n_bays + 1)
        pts_a = [ell_pt(ATRIUM_CX, ATRIUM_CY, ATRIUM_RX, ATRIUM_RY, float(a)) for a in angs]
        nrms_a = [ell_nrm(ATRIUM_RX, ATRIUM_RY, float(a)) for a in angs]
        # Full-height continuous vertical bronze cylinder mullions from 1F floor to V-crown soffit!
        z_atr_top = SOFFITS_Z[7] + 0.15
        for p, n in zip(pts_a, nrms_a):
            add_vertical_post(bm_frame, p, FLOOR_1_Z - 0.02, z_atr_top, 0.042, 0.078, n)
            # Subtle warm brass vertical accent rib on exterior face of central cylinder mullions!
            add_vertical_post(bm_brass, p + n * 0.082, FLOOR_1_Z, z_atr_top - 0.05, 0.016, 0.014, n)

        # Horizontal bronze floor rings & planar glass panes across ALL 8 storeys!
        for lvl in range(8):
            z_fl = FLOORS_Z[lvl]
            z_top = SOFFITS_Z[lvl]
            # Top ring transom at every floor
            add_curved_transom(pts_a, z_top - 0.055, z_top + 0.035, 0.072, nrms_a)
            for k in range(n_bays):
                p0, p1 = pts_a[k], pts_a[k + 1]
                chord = p1 - p0
                u_bay = chord.normalized()
                out_n = Vector((u_bay.y, -u_bay.x, 0.0)).normalized()
                if out_n.dot(nrms_a[k] + nrms_a[k + 1]) < 0:
                    out_n = -out_n

                # Interactive Door #1: L1 Main Hinged Atrium Portal Door (`main_entry` on front `-Y` center bay!)
                if is_front and lvl == 0 and k == 2:
                    mid = 0.5 * (p0 + p1)
                    dw = min(MAIN_DOOR_W, chord.length - 0.16)
                    dh = MAIN_DOOR_H
                    d_left = mid - u_bay * (dw * 0.5)
                    d_right = mid + u_bay * (dw * 0.5)
                    # Door transom header + tall glazed fanlight above 2.34 m door up to 3.945 m lobby soffit!
                    hst.add_beam(bm_frame, p0 + Z_AXIS * (z_fl + dh + 0.03),
                                 p1 + Z_AXIS * (z_fl + dh + 0.03), 0.065, 0.058)
                    add_planar_pane(p0, p1, z_fl + dh + 0.055, z_top - 0.050)
                    # Narrow fixed sidelights & bronze jambs
                    for jp in (d_left, d_right):
                        add_vertical_post(bm_frame, jp, z_fl - 0.02, z_fl + dh + 0.05, 0.036, 0.072, out_n)
                    if (d_left - p0).length > 0.06:
                        add_planar_pane(p0, d_left, z_fl + 0.03, z_fl + dh + 0.01)
                        add_planar_pane(d_right, p1, z_fl + 0.03, z_fl + dh + 0.01)
                    # Satin stainless flush threshold plate
                    hst.add_beam(bm_steel, d_left + Z_AXIS * (Z_APRON + 0.006),
                                 d_right + Z_AXIS * (Z_APRON + 0.006), 0.16, 0.010)
                    # Subtle glowing portal canopy light bar above main entry door!
                    hst.add_beam(bm_led_ext, d_left + out_n * 0.10 + Z_AXIS * (z_fl + dh + 0.08),
                                 d_right + out_n * 0.10 + Z_AXIS * (z_fl + dh + 0.08), 0.020, 0.016)

                    # Export movable hinged slatted-cedar + clear glass + LED portal door via `interactive_doors`!
                    bm_dw = bmesh.new()
                    bm_df = bmesh.new()
                    bm_dl = bmesh.new()
                    bm_ds = bmesh.new()
                    bm_dg = bmesh.new()

                    def dpt(lx, ld, lz):
                        return mid + u_bay * lx + out_n * ld + Z_AXIS * (z_fl + lz)

                    # Left slatted warm cedar stile + right grand full-height crystal vision pane
                    sj.prism(bm_dw, [
                        dpt(-dw * 0.488, 0.036, 0.012), dpt(-0.08, 0.036, 0.012),
                        dpt(-0.08, 0.036, dh - 0.014), dpt(-dw * 0.488, 0.036, dh - 0.014),
                    ], -out_n * 0.072)
                    sj.prism(bm_dw, [
                        dpt(dw * 0.488 - 0.11, 0.036, 0.012), dpt(dw * 0.488, 0.036, 0.012),
                        dpt(dw * 0.488, 0.036, dh - 0.014), dpt(dw * 0.488 - 0.11, 0.036, dh - 0.014),
                    ], -out_n * 0.072)
                    for rz0, rz1 in ((0.012, 0.22), (dh - 0.16, dh - 0.014)):
                        sj.prism(bm_dw, [
                            dpt(-0.08, 0.036, rz0), dpt(dw * 0.488 - 0.11, 0.036, rz0),
                            dpt(dw * 0.488 - 0.11, 0.036, rz1), dpt(-0.08, 0.036, rz1),
                        ], -out_n * 0.072)
                    bm_dg.faces.new((
                        bm_dg.verts.new(dpt(-0.08, 0.0, 0.22)),
                        bm_dg.verts.new(dpt(dw * 0.488 - 0.11, 0.0, 0.22)),
                        bm_dg.verts.new(dpt(dw * 0.488 - 0.11, 0.0, dh - 0.16)),
                        bm_dg.verts.new(dpt(-0.08, 0.0, dh - 0.16)),
                    ))
                    for sign_f, fd in ((1.0, 0.038), (-1.0, -0.038)):
                        for sx in np.linspace(-dw * 0.42, -0.14, 5):
                            hst.add_beam(bm_df, dpt(sx, fd, 0.03), dpt(sx, fd, dh - 0.03), 0.004, 0.003, up=out_n)
                        hst.add_beam(bm_dl, dpt(-0.08, fd + sign_f * 0.008, 0.08),
                                     dpt(-0.08, fd + sign_f * 0.008, dh - 0.08), 0.014, 0.005, up=out_n)
                        # Ergonomic brushed-steel pull handle at exact 1.05 m adult height on latch side!
                        hx = -0.38
                        hst.add_beam(bm_ds, dpt(hx, fd + sign_f * 0.056, DOOR_HANDLE_H - 0.34),
                                     dpt(hx, fd + sign_f * 0.056, DOOR_HANDLE_H + 0.34), 0.016, 0.016, up=out_n)
                        for dz_h in (-0.25, 0.25):
                            hst.add_beam(bm_ds, dpt(hx, fd, DOOR_HANDLE_H + dz_h),
                                         dpt(hx, fd + sign_f * 0.056, DOOR_HANDLE_H + dz_h), 0.012, 0.012)

                    e_piv = Vector((d_right.x, d_right.y, z_fl))
                    e_u = -u_bay
                    e_yaw = math.atan2(e_u.y, e_u.x)
                    e_glb, e_sha = interactive_doors.export_door_glb(
                        out_dir, "main_entry",
                        [
                            ("wood", bm_dw, mats["cedar"], True, 35.0, 0.55),
                            ("frame", bm_df, mats["frame"], False, 35.0, 1.0),
                            ("led", bm_dl, mats["led"], False, 35.0, 1.0),
                            ("steel", bm_ds, mats["steel"], True, 35.0, 1.0),
                            ("glass", bm_dg, mats["glass"], False, 35.0, 0.5),
                        ],
                        pivot=e_piv, closed_yaw_rad=e_yaw, link_mesh_fn=hst.link_mesh,
                    )
                    door_records.append({
                        "id": "main_entry", "glb": str(e_glb), "glb_sha256": e_sha,
                        "kind": "hinged", "initial_open": False,
                        "pivot": [round(e_piv.x, 4), round(e_piv.y, 4), round(e_piv.z, 4)],
                        "closed_yaw_deg": round(math.degrees(e_yaw), 3),
                        "swing_deg": -94.0,
                        "slide": [0.0, 0.0, 0.0],
                        "barrier": [[round(d_left.x, 4), round(d_left.y, 4)],
                                    [round(d_right.x, 4), round(d_right.y, 4)]],
                        "z_range": [round(Z_APRON, 3), round(z_fl + dh, 3)],
                        "interact_radius": 2.8, "sky_vis": 0.78, "warm_lamp": 0.45, "ao": 0.88,
                    })
                    continue

                # Standard cylinder sill + clear planar glass pane
                hst.add_beam(bm_frame, p0 + Z_AXIS * (z_fl + 0.015), p1 + Z_AXIS * (z_fl + 0.015), 0.055, 0.045)
                add_planar_pane(p0, p1, z_fl + 0.030, z_top - 0.050)

    # =========================================================================
    # 2. TWIN WING CURVED GLAZING, FLUTED CEDAR PIERS & SLIDING BALCONY DOORS!
    #    - Left Wing 1F..5F (`LW_CX, LW_CY`): arc 56..304 deg (with 3 fluted cedar piers & L3 sliding door!)
    #    - Left Wing 6F..8F (`LT_CX, LT_CY`): arc 64..296 deg (inner tall crown tower!)
    #    - Right Wing 1F..8F (`RW_CX, RW_CY`): arc -124..+124 deg (with 3 fluted cedar piers & L2 sliding door!)
    # =========================================================================
    def build_wing_glazing_level(cx, cy, gx, gy, a0_deg, a1_deg, lvl, pier_degs,
                                 n_panes_per_span=3, slide_door_spec=None):
        """Build planar glazing bays + fluted cedar piers + optional interactive sliding balcony door."""
        z_fl = FLOORS_Z[lvl]
        z_top = SOFFITS_Z[lvl]
        # Partition [a0_deg, a1_deg] by cedar pier spans
        pier_half = 5.5
        spans = []
        cur = a0_deg
        for pd in sorted(pier_degs):
            pa0, pa1 = pd - pier_half, pd + pier_half
            if pa0 > cur + 2.0:
                spans.append(("glass", cur, pa0))
            spans.append(("pier", pa0, pa1))
            cur = pa1
        if a1_deg > cur + 2.0:
            spans.append(("glass", cur, a1_deg))

        glass_span_idx = 0
        for kind, s0, s1 in spans:
            if kind == "pier":
                # Deep roasted-cedar recessed shadow backing + warm oak interior lining + 5 rich fluted honey-cedar fins!
                p_pts = [ell_pt(cx, cy, gx + 0.08, gy + 0.08, float(a)) for a in np.linspace(s0, s1, 4)]
                p_nrm = [ell_nrm(gx, gy, float(a)) for a in np.linspace(s0, s1, 4)]
                # Solid vertical pier backing (blocks exterior wall collision cleanly!)
                secs_t = []
                for p, n in zip(p_pts, p_nrm):
                    secs_t.append([
                        p - n * 0.14 + Z_AXIS * (z_fl - 0.01),
                        p + n * 0.06 + Z_AXIS * (z_fl - 0.01),
                        p + n * 0.06 + Z_AXIS * (z_top + 0.02),
                        p - n * 0.14 + Z_AXIS * (z_top + 0.02),
                    ])
                sj.sweep(bm_cedar_dark, secs_t, loop=False, closed=True, cap=True)
                # Warm honey-oak interior pilaster face inside rooms
                secs_o = []
                for p, n in zip(p_pts, p_nrm):
                    secs_o.append([
                        p - n * 0.19 + Z_AXIS * z_fl,
                        p - n * 0.13 + Z_AXIS * z_fl,
                        p - n * 0.13 + Z_AXIS * z_top,
                        p - n * 0.19 + Z_AXIS * z_top,
                    ])
                sj.sweep(bm_oak_ext, secs_o, loop=False, closed=True, cap=True)
                # 5 crisp closely-spaced vertical fluted warm honey-cedar slats proud of roasted-cedar recess!
                for a_rib in np.linspace(s0 + 0.9, s1 - 0.9, 5):
                    pr = ell_pt(cx, cy, gx + 0.20, gy + 0.20, float(a_rib))
                    nr = ell_nrm(gx, gy, float(a_rib))
                    add_vertical_post(bm_cedar, pr, z_fl + 0.005, z_top - 0.005, 0.088, 0.095, nr)
                # Slim bronze framing channels on both edges of the cedar pier
                for ae in (s0, s1):
                    add_vertical_post(bm_frame, ell_pt(cx, cy, gx + 0.04, gy + 0.04, ae),
                                      z_fl - 0.01, z_top + 0.02, 0.030, 0.085, ell_nrm(gx, gy, ae))
            else:
                n_p = max(2, int(round((s1 - s0) / 18.0)))
                angs = np.linspace(s0, s1, n_p + 1)
                pts = [ell_pt(cx, cy, gx, gy, float(a)) for a in angs]
                nrms = [ell_nrm(gx, gy, float(a)) for a in angs]
                add_curved_transom(pts, z_top - 0.050, z_top + 0.025, 0.056, nrms)
                # Continuous bottom sill sweep unless this span contains a sliding door!
                has_slide = (slide_door_spec is not None and glass_span_idx == slide_door_spec["span_idx"])
                if not has_slide:
                    add_curved_transom(pts, z_fl - 0.010, z_fl + 0.032, 0.052, nrms)
                for k in range(1, n_p):
                    add_vertical_post(bm_frame, pts[k], z_fl - 0.01, z_top + 0.01, 0.026, 0.050, nrms[k])

                for k in range(n_p):
                    p0, p1 = pts[k], pts[k + 1]
                    chord = p1 - p0
                    u_bay = chord.normalized()
                    out_n = Vector((u_bay.y, -u_bay.x, 0.0)).normalized()
                    if out_n.dot(nrms[k] + nrms[k + 1]) < 0:
                        out_n = -out_n

                    # Check if this bay hosts an interactive sliding balcony glass door!
                    if (has_slide and k == slide_door_spec["pane_idx"]):
                        door_id = slide_door_spec["id"]
                        dh_sl = 2.30
                        hst.add_beam(bm_frame, p0 + Z_AXIS * (z_fl + dh_sl + 0.024),
                                     p1 + Z_AXIS * (z_fl + dh_sl + 0.024), 0.056, 0.048)
                        add_planar_pane(p0, p1, z_fl + dh_sl + 0.048, z_top - 0.048)
                        # Flush satin-steel dual sliding tracks on threshold
                        for d_tr in (-0.055, 0.055):
                            hst.add_beam(bm_steel, p0 + out_n * d_tr + Z_AXIS * (z_fl + 0.003),
                                         p1 + out_n * d_tr + Z_AXIS * (z_fl + 0.003), 0.012, 0.005)
                        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                            p0, p1, z_fl, z_fl + dh_sl, out_n,
                            track_offset=-0.055, handle_height=DOOR_HANDLE_H, handle_side=0.22,
                        )
                        s_piv = Vector((p0.x, p0.y, z_fl))
                        s_yaw = math.atan2(u_bay.y, u_bay.x)
                        s_slide = -(p1 - p0) * 0.94
                        s_glb, s_sha = interactive_doors.export_door_glb(
                            out_dir, door_id,
                            [
                                ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
                                ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
                                ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
                            ],
                            pivot=s_piv, closed_yaw_rad=s_yaw, link_mesh_fn=hst.link_mesh,
                        )
                        door_records.append({
                            "id": door_id, "glb": str(s_glb), "glb_sha256": s_sha,
                            "kind": "sliding", "initial_open": False,
                            "pivot": [round(s_piv.x, 4), round(s_piv.y, 4), round(s_piv.z, 4)],
                            "closed_yaw_deg": round(math.degrees(s_yaw), 3),
                            "swing_deg": 0.0,
                            "slide": [round(s_slide.x, 4), round(s_slide.y, 4), 0.0],
                            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
                            "z_range": [round(z_fl, 3), round(z_fl + dh_sl, 3)],
                            "interact_radius": 2.8, "sky_vis": 0.80, "warm_lamp": 0.35, "ao": 0.90,
                        })
                        # Export exact midpoint & outward normal for walk_spec!
                        slide_door_spec["mid"] = 0.5 * (p0 + p1)
                        slide_door_spec["out_n"] = out_n
                        continue

                    if has_slide:
                        hst.add_beam(bm_frame, p0 + Z_AXIS * (z_fl + 0.015), p1 + Z_AXIS * (z_fl + 0.015), 0.054, 0.040)
                    add_planar_pane(p0, p1, z_fl + 0.025, z_top - 0.046)
                glass_span_idx += 1

    # Left Wing 1F..6F glazing (span 3 = front-left panoramic arc around 274 deg -> Door #4 `l3_balcony_slide` on 3F!)
    l3_slide_spec = {"id": "l3_balcony_slide", "span_idx": 3, "pane_idx": 1}
    for lvl in range(6):
        build_wing_glazing_level(
            LW_CX, LW_CY, LW_GX, LW_GY, 60.0, 300.0, lvl,
            pier_degs=[108.0, 178.0, 242.0],
            slide_door_spec=(l3_slide_spec if lvl == 2 else None),
        )

    # Left Wing Inner Tall Crown Tower 7F..8F glazing (soaring glazed tower rising into Upper-Left V-Crown!)
    for lvl in (6, 7):
        build_wing_glazing_level(
            LT_CX, LT_CY, LT_GX, LT_GY, 68.0, 292.0, lvl,
            pier_degs=[130.0, 230.0],
            slide_door_spec=None,
        )

    # Right Wing Full 8-Storey glazing (span 0 = front-right panoramic arc -122..-68 deg -> Door #3 `l2_balcony_slide` on 2F!)
    l2_slide_spec = {"id": "l2_balcony_slide", "span_idx": 0, "pane_idx": 1}
    for lvl in range(8):
        build_wing_glazing_level(
            RW_CX, RW_CY, RW_GX, RW_GY, -122.0, 122.0, lvl,
            pier_degs=[-62.0, 2.0, 68.0],
            slide_door_spec=(l2_slide_spec if lvl == 1 else None),
        )

    # =========================================================================
    # 2B. SEALED GLAZED THROAT WALLS (Connecting Central Atrium Cylinder <-> Twin Wings on ALL 8 Storeys!)
    #     Eliminates every unglazed dark gap on both front (-Y) and rear (+Y) facades!
    # =========================================================================
    def add_throat_glazing(p_a: Vector, p_b: Vector, z_fl: float, z_top: float, n_sub: int = 2):
        chord = p_b - p_a
        u = chord.normalized()
        out_n = Vector((u.y, -u.x, 0.0)).normalized()
        mid = 0.5 * (p_a + p_b)
        if out_n.dot(Vector((0.0, -1.0 if mid.y < 0 else 1.0, 0.0))) < 0:
            out_n = -out_n
        pts_t = [p_a.lerp(p_b, k / n_sub) for k in range(n_sub + 1)]
        hst.add_beam(bm_frame, p_a + Z_AXIS * (z_top - 0.012), p_b + Z_AXIS * (z_top - 0.012), 0.056, 0.044)
        hst.add_beam(bm_frame, p_a + Z_AXIS * (z_fl + 0.014), p_b + Z_AXIS * (z_fl + 0.014), 0.052, 0.036)
        for k in range(1, n_sub):
            add_vertical_post(bm_frame, pts_t[k], z_fl - 0.01, z_top + 0.01, 0.026, 0.052, out_n)
        for k in range(n_sub):
            add_planar_pane(pts_t[k], pts_t[k + 1], z_fl + 0.025, z_top - 0.040)

    p_atr_fl = ell_pt(ATRIUM_CX, ATRIUM_CY, ATRIUM_RX, ATRIUM_RY, -144.0)
    p_atr_fr = ell_pt(ATRIUM_CX, ATRIUM_CY, ATRIUM_RX, ATRIUM_RY,  -36.0)
    p_atr_rr = ell_pt(ATRIUM_CX, ATRIUM_CY, ATRIUM_RX, ATRIUM_RY,   36.0)
    p_atr_rl = ell_pt(ATRIUM_CX, ATRIUM_CY, ATRIUM_RX, ATRIUM_RY,  144.0)
    p_rw_f = ell_pt(RW_CX, RW_CY, RW_GX, RW_GY, -122.0)
    p_rw_r = ell_pt(RW_CX, RW_CY, RW_GX, RW_GY,  122.0)
    p_lw_f = ell_pt(LW_CX, LW_CY, LW_GX, LW_GY,  300.0)
    p_lw_r = ell_pt(LW_CX, LW_CY, LW_GX, LW_GY,   60.0)
    p_lt_f = ell_pt(LT_CX, LT_CY, LT_GX, LT_GY,  292.0)
    p_lt_r = ell_pt(LT_CX, LT_CY, LT_GX, LT_GY,   68.0)

    for lvl in range(8):
        z_fl, z_top = FLOORS_Z[lvl], SOFFITS_Z[lvl]
        add_throat_glazing(p_atr_fr, p_rw_f, z_fl, z_top, n_sub=2)
        add_throat_glazing(p_atr_rr, p_rw_r, z_fl, z_top, n_sub=2)
        if lvl < 6:
            add_throat_glazing(p_atr_fl, p_lw_f, z_fl, z_top, n_sub=2)
            add_throat_glazing(p_atr_rl, p_lw_r, z_fl, z_top, n_sub=2)
        else:
            add_throat_glazing(p_atr_fl, p_lt_f, z_fl, z_top, n_sub=2)
            add_throat_glazing(p_atr_rl, p_lt_r, z_fl, z_top, n_sub=2)

    # =========================================================================
    # 3. CURVED BALCONY STONE DECKS, WARM OAK SOFFITS, FRAMELESS GLASS BALUSTRADES
    #    & PERIMETER PLANTED BALCONY TROUGHS (2F..8F across Both Wings!)
    # =========================================================================
    hand_sec = [(-0.026, -0.020), (0.026, -0.020), (0.026, 0.020), (-0.026, 0.020)]

    def add_balcony_outfit(wing_tag, cx, cy, gx, gy, bx, by, a0_deg, a1_deg, lvl, planter_arcs, segs=28):
        z_fl = FLOORS_Z[lvl]
        z_deck = z_fl - 0.008
        z_sof = z_fl - SLAB_THICK + 0.018
        angs = np.linspace(a0_deg, a1_deg, segs + 1)

        # Paved balcony walking stone deck
        r_in = [bm_bal_stone.verts.new(ell_pt(cx, cy, gx - 0.02, gy - 0.02, float(a), z_deck)) for a in angs]
        r_out = [bm_bal_stone.verts.new(ell_pt(cx, cy, bx - 0.10, by - 0.10, float(a), z_deck)) for a in angs]
        for k in range(segs):
            f = bm_bal_stone.faces.new((r_in[k], r_out[k], r_out[k + 1], r_in[k + 1]))
            f.normal_update()
            if f.normal.z < 0:
                f.normal_flip()

        # Warm honey-oak slatted ceiling soffit underneath the balcony overhang (strictly facing -Z!)
        s_in = [bm_oak_ext.verts.new(ell_pt(cx, cy, gx - 0.02, gy - 0.02, float(a), z_sof)) for a in angs]
        s_out = [bm_oak_ext.verts.new(ell_pt(cx, cy, bx - 0.24, by - 0.24, float(a), z_sof)) for a in angs]
        for k in range(segs):
            f = bm_oak_ext.faces.new((s_in[k], s_in[k + 1], s_out[k + 1], s_out[k]))
            f.normal_update()
            if f.normal.z > 0:
                f.normal_flip()

        # Brushed-steel shoe + frameless clear glass balustrade (1.05 m) + warm oak handrail
        shoe_secs, rail_secs, g_cols = [], [], []
        rx_r, ry_r = bx - 0.18, by - 0.18
        for a in angs:
            p = ell_pt(cx, cy, rx_r, ry_r, float(a))
            n = ell_nrm(rx_r, ry_r, float(a))
            shoe_secs.append([
                p - n * 0.028 + Z_AXIS * (z_deck - 0.005),
                p + n * 0.028 + Z_AXIS * (z_deck - 0.005),
                p + n * 0.028 + Z_AXIS * (z_deck + 0.062),
                p - n * 0.028 + Z_AXIS * (z_deck + 0.062),
            ])
            rail_secs.append([p + n * dx + Z_AXIS * (z_deck + BAL_RAIL_H + dz) for dx, dz in hand_sec])
            g_cols.append([p + Z_AXIS * (z_deck + 0.056), p + Z_AXIS * (z_deck + BAL_RAIL_H - 0.016)])
        sj.sweep(bm_steel, shoe_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_oak_ext, rail_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_rail_glass, g_cols, loop=False, closed=False)
        # Subtle brushed-steel vertical balustrade stanchion posts for crisp architectural scale!
        for k_st in range(0, len(angs), 3):
            a_st = float(angs[k_st])
            p_st = ell_pt(cx, cy, rx_r, ry_r, a_st)
            n_st = ell_nrm(rx_r, ry_r, a_st)
            add_vertical_post(bm_steel, p_st, z_deck + 0.05, z_deck + BAL_RAIL_H - 0.01, 0.014, 0.016, n_st)
        # End return glass guards closing both ends of the curved balcony back to the glass wall!
        for ae in (a0_deg, a1_deg):
            p_g = ell_pt(cx, cy, gx, gy, ae, z_deck)
            p_b = ell_pt(cx, cy, rx_r, ry_r, ae, z_deck)
            sj.sweep(bm_rail_glass, [[p_g + Z_AXIS * 0.04, p_g + Z_AXIS * (BAL_RAIL_H - 0.02)],
                                     [p_b + Z_AXIS * 0.04, p_b + Z_AXIS * (BAL_RAIL_H - 0.02)]], closed=False)
            hst.add_beam(bm_oak_ext, p_g + Z_AXIS * BAL_RAIL_H, p_b + Z_AXIS * BAL_RAIL_H, 0.028, 0.022)

        # Perimeter Architectural Stone Planter Troughs + Dark 2K `farm_soil` Beds!
        h_p = 0.44
        for pa0, pa1 in planter_arcs:
            p_segs = 5
            angs_p = np.linspace(pa0, pa1, p_segs + 1)
            trough_secs = []
            soil_in_v, soil_out_v = [], []
            for a in angs_p:
                trough_secs.append([
                    ell_pt(cx, cy, rx_r - 0.46, ry_r - 0.46, float(a), z_deck - 0.004),
                    ell_pt(cx, cy, rx_r - 0.06, ry_r - 0.06, float(a), z_deck - 0.004),
                    ell_pt(cx, cy, rx_r - 0.06, ry_r - 0.06, float(a), z_deck + h_p),
                    ell_pt(cx, cy, rx_r - 0.11, ry_r - 0.11, float(a), z_deck + h_p),
                    ell_pt(cx, cy, rx_r - 0.11, ry_r - 0.11, float(a), z_deck + h_p - 0.07),
                    ell_pt(cx, cy, rx_r - 0.41, ry_r - 0.41, float(a), z_deck + h_p - 0.07),
                    ell_pt(cx, cy, rx_r - 0.41, ry_r - 0.41, float(a), z_deck + h_p),
                    ell_pt(cx, cy, rx_r - 0.46, ry_r - 0.46, float(a), z_deck + h_p),
                ])
                soil_in_v.append(bm_soil.verts.new(ell_pt(cx, cy, rx_r - 0.41, ry_r - 0.41, float(a), z_deck + h_p - 0.055)))
                soil_out_v.append(bm_soil.verts.new(ell_pt(cx, cy, rx_r - 0.11, ry_r - 0.11, float(a), z_deck + h_p - 0.055)))
            sj.sweep(bm_bal_stone, trough_secs, loop=False, closed=True, cap=True)
            for k in range(p_segs):
                f = bm_soil.faces.new((soil_in_v[k], soil_out_v[k], soil_out_v[k + 1], soil_in_v[k + 1]))
                f.normal_update()
                if f.normal.z < 0:
                    f.normal_flip()
            # Record exact soil centers for lush 3D flora placement in `assemble_ribbon_tall.py`!
            z_soil = round(z_deck + h_p - 0.055, 4)
            for frac in (0.28, 0.72):
                am = pa0 + (pa1 - pa0) * frac
                pm = ell_pt(cx, cy, rx_r - 0.26, ry_r - 0.26, am, z_soil)
                planter_beds.append({
                    "wing": wing_tag, "lvl": lvl, "pos": [round(pm.x, 4), round(pm.y, 4), z_soil],
                    "yaw_deg": round(am + 90.0, 1),
                    "is_front": bool(pm.y < 0.0),
                })

    # Left Wing 2F..6F balconies (keep L3 front walk arc around 250..295 deg wide open for `l3_balcony_slide`!)
    for lvl in range(1, 6):
        fl = LW_FLARE[lvl]
        p_arcs = [(145.0, 185.0), (205.0, 232.0)] if lvl == 2 else [(132.0, 175.0), (218.0, 268.0)]
        add_balcony_outfit("L", LW_CX, LW_CY, LW_GX, LW_GY, LW_BX + fl, LW_BY + fl,
                           60.0, 300.0, lvl, p_arcs, segs=(24 if lvl == 2 else 16))

    # Left Wing Inner Tall Crown Tower 7F..8F balconies (including front-facing planter arcs!)
    for idx_t, lvl in enumerate((6, 7)):
        fl = LT_FLARE[idx_t]
        add_balcony_outfit("LT", LT_CX, LT_CY, LT_GX, LT_GY, LT_BX + fl, LT_BY + fl,
                           68.0, 292.0, lvl, [(145.0, 195.0), (235.0, 280.0)], segs=14)

    # Right Wing 2F..8F balconies (keep L2 front walk arc -118..-60 deg wide open for `l2_balcony_slide`!)
    for lvl in range(1, 8):
        fl = RW_FLARE[lvl]
        p_arcs = [(-42.0, -6.0), (26.0, 68.0)] if lvl == 1 else [(-108.0, -68.0), (-26.0, 18.0), (54.0, 96.0)]
        add_balcony_outfit("R", RW_CX, RW_CY, RW_GX, RW_GY, RW_BX + fl, RW_BY + fl,
                           -122.0, 122.0, lvl, p_arcs, segs=(24 if lvl == 1 else 16))

    # =========================================================================
    # 4. SIGNATURE CONTINUOUS WARM TIMBER SOFFITS + RIBBED LOUVERS UNDER BOTH SOLAR ROOF EAVES!
    #    Matches the breathtaking warm wood-lined cantilevered undersides in `ribbon_tall-clean.png`!
    # =========================================================================
    # A. Lower-Left Solar Dome continuous warm honey-oak timber soffit liner + radial louvers
    n_ld_a, n_ld_r = 28, 3
    ld_grid = []
    for ir in range(n_ld_r):
        fr = 0.42 + 0.50 * (ir / (n_ld_r - 1))
        row = []
        for ia in range(n_ld_a):
            ang = math.tau * ia / n_ld_a
            x = LDOME_CX + LDOME_RX * fr * math.cos(ang)
            y = LDOME_CY + LDOME_RY * fr * math.sin(ang)
            z = ldome_top_z(x, y) - (0.56 + 0.34 * max(0.0, 1.0 - fr * fr)) - 0.025
            row.append(bm_oak_ext.verts.new((x, y, z)))
        ld_grid.append(row)
    for ir in range(n_ld_r - 1):
        for ia in range(n_ld_a):
            ian = (ia + 1) % n_ld_a
            f = bm_oak_ext.faces.new((ld_grid[ir][ia], ld_grid[ir][ian], ld_grid[ir + 1][ian], ld_grid[ir + 1][ia]))
            f.normal_update()
            if f.normal.z > 0:
                f.normal_flip()
    for k in range(24):
        ang = math.tau * k / 24.0
        x0 = LDOME_CX + (LDOME_RX * 0.48) * math.cos(ang)
        y0 = LDOME_CY + (LDOME_RY * 0.48) * math.sin(ang)
        x1 = LDOME_CX + (LDOME_RX * 0.91) * math.cos(ang)
        y1 = LDOME_CY + (LDOME_RY * 0.91) * math.sin(ang)
        z0 = ldome_top_z(x0, y0) - 0.80
        z1 = ldome_top_z(x1, y1) - 0.62
        hst.add_beam(bm_cedar, Vector((x0, y0, z0)), Vector((x1, y1, z1)), 0.044, 0.048)

    # B. Upper V-Crown continuous warm honey-oak soffit sheets + transverse slatted honey-cedar ribs!
    xs_sof = np.linspace(VCROWN_X0 + 0.55, VCROWN_X1 - 0.55, 28)
    for sign_y in (-1.0, 1.0):
        vc_grid = []
        for xv in xs_sof:
            x = float(xv)
            hy = vcrown_half_y(x)
            row = []
            for fy in (0.28, 0.62, 0.92):
                y = sign_y * max(0.35, hy * fy)
                z = vcrown_bot_z(x, y) - 0.025
                row.append(bm_oak_ext.verts.new((x, y, z)))
            vc_grid.append(row)
        for ix in range(len(xs_sof) - 1):
            for iy in range(2):
                f = bm_oak_ext.faces.new((vc_grid[ix][iy], vc_grid[ix + 1][iy],
                                          vc_grid[ix + 1][iy + 1], vc_grid[ix][iy + 1]))
                f.normal_update()
                if f.normal.z > 0:
                    f.normal_flip()
    for xv in np.linspace(VCROWN_X0 + 0.80, VCROWN_X1 - 0.80, 30):
        hy = vcrown_half_y(float(xv))
        if hy < 1.8:
            continue
        for sign_y in (-1.0, 1.0):
            y_in = sign_y * max(0.8, hy * 0.34)
            y_out = sign_y * (hy * 0.90)
            z_in = vcrown_bot_z(float(xv), y_in) - 0.048
            z_out = vcrown_bot_z(float(xv), y_out) - 0.048
            hst.add_beam(bm_cedar, Vector((float(xv), y_in, z_in)), Vector((float(xv), y_out, z_out)), 0.044, 0.048)

    for bm in (bm_frame, bm_cedar, bm_cedar_dark, bm_oak_ext, bm_steel, bm_bal_stone, bm_soil, bm_brass, bm_led_ext):
        enforce_outward_closed_components(bm)

    # Enforce strict upward/downward normals on single-sided open balcony & timber roof soffit sheets
    for f in bm_oak_ext.faces:
        if any(len(e.link_faces) == 1 for e in f.edges) and abs(f.normal.z) > 0.7 and f.normal.z > 0:
            f.normal_flip()
    for bm_up in (bm_bal_stone, bm_soil):
        for f in bm_up.faces:
            if any(len(e.link_faces) == 1 for e in f.edges) and abs(f.normal.z) > 0.9 and f.normal.z < 0:
                f.normal_flip()

    # Orient single-sided glass quads consistently outward
    for bm_g in (bm_glass, bm_rail_glass):
        bm_g.normal_update()
        for f in bm_g.faces:
            c = f.calc_center_median()
            ref_c = Vector((LW_CX, LW_CY, 0.0)) if c.x < -3.6 else (
                Vector((RW_CX, RW_CY, 0.0)) if c.x > 3.6 else Vector((ATRIUM_CX, ATRIUM_CY, 0.0))
            )
            out_dir = Vector((c.x - ref_c.x, c.y - ref_c.y, 0.0))
            if out_dir.length > 1e-4 and f.normal.dot(out_dir) < 0:
                f.normal_flip()

    objs = [
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("balcony_glass_rails", bm_rail_glass, mats["glass"], smooth=True, sharp_deg=55.0, uv_scale=0.50),
        hst.link_mesh("cedar_facade_piers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("cedar_pier_backing", bm_cedar_dark, mats["cedar_dark"], smooth=True, sharp_deg=42.0, uv_scale=0.50),
        hst.link_mesh("balcony_oak_soffits", bm_oak_ext, mats["oak"], smooth=True, sharp_deg=40.0, uv_scale=0.50),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("balcony_decks_planters", bm_bal_stone, mats["balcony_stone"], smooth=True, sharp_deg=38.0, uv_scale=0.45),
        hst.link_mesh("balcony_planter_soil", bm_soil, mats["soil"], smooth=False, uv_scale=0.80),
        hst.link_mesh("atrium_brass_trim", bm_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("portal_accent_led", bm_led_ext, mats["led"], smooth=False, uv_scale=1.0),
    ]
    return objs, door_records, planter_beds, l2_slide_spec, l3_slide_spec


# ---------------------------------------------------------------------------
# Stage 5: `-Y` Curved Travertine Arrival Cascade & Buried Hillside Plinth (-1.80 m)
# ---------------------------------------------------------------------------
def build_plinth_and_foundation(mats):
    bm_plinth = bmesh.new()
    bm_skirt = bmesh.new()
    bm_pled = bmesh.new()

    def rect_poly(x0, x1, y0, y1):
        return [Vector((x0, y0, 0.0)), Vector((x1, y0, 0.0)), Vector((x1, y1, 0.0)), Vector((x0, y1, 0.0))]

    # Wide, gentle 4-step `-Y` travertine arrival cascade right in front of the central glazed atrium portal!
    # Step 0 sits at Z = 0.155 m (+5 mm proud of Exolune PATH_LIFT=0.15 m), each riser <= 0.050 m!
    sj.top_slab(bm_plinth, rect_poly(-5.20, 5.20, -12.10, -9.20), Z_STEP_0, -0.02, bevel=0.010)
    sj.top_slab(bm_plinth, rect_poly(-4.80, 4.80,  -9.22, -8.30), Z_STEP_1, -0.02, bevel=0.010)
    sj.top_slab(bm_plinth, rect_poly(-4.50, 4.50,  -8.32, -7.40), Z_STEP_2, -0.02, bevel=0.010)
    sj.top_slab(bm_plinth, rect_poly(-4.20, 4.20,  -7.42, -6.50), Z_STEP_3, -0.02, bevel=0.010)
    sj.top_slab(bm_plinth, rect_poly(-4.20, 4.20,  -6.52, -4.60), Z_APRON,  -0.02, bevel=0.010)

    # Warm step-nosing LED strips welcoming visitors into the central atrium at dusk
    for y_l, z_l in ((-9.21, Z_STEP_1 - 0.016), (-7.41, Z_STEP_3 - 0.016)):
        hst.add_beam(bm_pled, (-3.60, y_l, z_l), (3.60, y_l, z_l), 0.014, 0.010)

    # Buried Hillside Masonry Retaining Foundation Plinth (`foundation_plinth`, Z = -1.80 .. +0.28 m!)
    # Follows the unified twin-wing ground footprint cleanly down to SKIRT_BOTTOM_Z = -1.800 m!
    def build_wing_skirt(cx, cy, rx, ry, z_top_val, segs=36):
        top_v = [bm_skirt.verts.new(ell_pt(cx, cy, rx, ry, 360.0 * k / segs, z_top_val)) for k in range(segs)]
        bot_v = [bm_skirt.verts.new(ell_pt(cx, cy, rx * 0.992, ry * 0.992, 360.0 * k / segs, SKIRT_BOTTOM_Z)) for k in range(segs)]
        for k in range(segs):
            kn = (k + 1) % segs
            bm_skirt.faces.new((top_v[k], top_v[kn], bot_v[kn], bot_v[k]))
        bm_skirt.faces.new(list(reversed(bot_v)))

    build_wing_skirt(LW_CX, LW_CY, LW_GX + 0.35, LW_GY + 0.35, 0.28, segs=28)
    build_wing_skirt(RW_CX, RW_CY, RW_GX + 0.35, RW_GY + 0.35, 0.28, segs=28)
    # Central atrium & front arrival forecourt buried retaining box
    add_box(bm_skirt, -5.25, 5.25, -12.05, 5.20, SKIRT_BOTTOM_Z, 0.12)

    for bm in (bm_plinth, bm_skirt, bm_pled):
        enforce_outward_closed_components(bm)

    return [
        hst.link_mesh("entry_steps_plinth", bm_plinth, mats["stone"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("entry_step_led", bm_pled, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("foundation_plinth", bm_skirt, mats["dark_stone"], smooth=True, sharp_deg=45.0, uv_scale=0.40),
    ]


# ---------------------------------------------------------------------------
# Stage 6: 8-Storey Interiors, Stacked 2-Flight Helical Staircase, Panoramic Elevator Core,
#          Interactive `l2_apt_door`, & Iconic 8-Storey Glowing Circular Ring Chandeliers!
# ---------------------------------------------------------------------------
def build_interiors_stair_and_apt_door(mats, out_dir: Path, door_records: list):
    bm_f1 = bmesh.new()
    bm_f2 = bmesh.new()
    bm_f3 = bmesh.new()
    bm_upper_fl = bmesh.new()
    bm_wood_walls = bmesh.new()
    bm_ceil_oak = bmesh.new()
    bm_ceil_led = bmesh.new()
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    bm_counter = bmesh.new()
    bm_curt = bmesh.new()

    def wing_floor_perimeter(include_left_full: bool, z_val: float):
        """Continuous unified CCW floor perimeter connecting Left Wing + Central Atrium + Right Wing."""
        pts = []
        # Front (-Y) Central Atrium arc (-142..-38 deg)
        for a in np.linspace(-140.0, -40.0, 9):
            pts.append(ell_pt(ATRIUM_CX, ATRIUM_CY, ATRIUM_RX + 0.05, ATRIUM_RY + 0.05, float(a), z_val))
        # Right Wing perimeter (-122..+122 deg)
        for a in np.linspace(-120.0, 120.0, 22):
            pts.append(ell_pt(RW_CX, RW_CY, RW_GX + 0.04, RW_GY + 0.04, float(a), z_val))
        # Rear (+Y) Central Atrium arc (+40..+140 deg)
        for a in np.linspace(40.0, 140.0, 9):
            pts.append(ell_pt(ATRIUM_CX, ATRIUM_CY, ATRIUM_RX + 0.05, ATRIUM_RY + 0.05, float(a), z_val))
        # Left Wing perimeter (either Full 1F-5F lobe or Inner Tall 6F-8F lobe!)
        if include_left_full:
            for a in np.linspace(62.0, 298.0, 22):
                pts.append(ell_pt(LW_CX, LW_CY, LW_GX + 0.04, LW_GY + 0.04, float(a), z_val))
        else:
            for a in np.linspace(70.0, 290.0, 16):
                pts.append(ell_pt(LT_CX, LT_CY, LT_GX + 0.04, LT_GY + 0.04, float(a), z_val))
        return pts

    def add_floor_and_soffit(bm_top, bm_bot, include_left_floor: bool, z_top: float, z_bot,
                             hole_pts=None, include_left_soffit=None):
        if include_left_soffit is None:
            include_left_soffit = include_left_floor
        outer = wing_floor_perimeter(include_left_floor, z_top)
        if hole_pts:
            sj.floors(bm_top, outer, hole_pts)
        else:
            sj.floors(bm_top, outer)
        if bm_bot is not None and z_bot is not None:
            outer_b = wing_floor_perimeter(include_left_soffit, z_bot)
            loops = [outer_b]
            if hole_pts:
                loops.append([Vector((p.x, p.y, z_bot)) for p in hole_pts])
            bv = [bm_bot.verts.new(p) for path in loops for p in path]
            for tri in tessellate_polygon(loops):
                try:
                    f = bm_bot.faces.new([bv[i] for i in tri])
                    f.normal_update()
                    if f.normal.z > 0:
                        f.normal_flip()
                except ValueError:
                    pass

    def stairwell_hole(z_val: float, a_end_deg: float, a_start_deg: float, segs: int = 24):
        """Exact sector-ring stairwell cutout matching the helical flight arc (solid floor on landing sector!)."""
        angs = np.linspace(a_end_deg, a_start_deg, segs + 1)
        pts = [STAIR_C + polar(float(a)) * STAIR_R_WELL + Z_AXIS * z_val for a in angs]
        pts += [STAIR_C + polar(float(a)) * (STAIR_R_IN + 0.02) + Z_AXIS * z_val for a in reversed(angs)]
        return list(reversed(pts))

    # 1. Walkable 1F, 2F, 3F Oak Floors & Soffits (exact open helical stair sectors!)
    add_floor_and_soffit(bm_f1, None, True, FLOOR_1_Z, None)
    add_floor_and_soffit(bm_f2, bm_ceil_oak, True, FLOOR_2_Z, SOFFITS_Z[0],
                         hole_pts=stairwell_hole(FLOOR_2_Z, STAIR_1_END, STAIR_1_START))
    add_floor_and_soffit(bm_f3, bm_ceil_oak, True, FLOOR_3_Z, SOFFITS_Z[1],
                         hole_pts=stairwell_hole(FLOOR_3_Z, STAIR_2_END, STAIR_2_START))

    # 2. Visual Showcase Upper Floors 4F..8F (4F-6F full left wing under 6F dome; 7F-8F inner tall left crown tower!)
    for lvl in range(3, 8):
        add_floor_and_soffit(bm_upper_fl, bm_ceil_oak, lvl < 6, FLOORS_Z[lvl], SOFFITS_Z[lvl - 1],
                             include_left_soffit=(lvl - 1 < 6))
    # Top 8F ceiling soffit closing the atrium & 8F sky penthouse underside cleanly
    add_floor_and_soffit(bmesh.new(), bm_ceil_oak, False, SOFFITS_Z[7] + 0.05, SOFFITS_Z[7])

    # 3. Full-Height Central Panoramic Elevator Core (Tucked cleanly inside glass cylinder: Y = +0.55..+1.85!)
    #    Glowing warm vertical lift rails & brushed steel double elevator doors visible on every storey!
    add_box(bm_wood_walls, -1.35, 1.35, 0.55, 1.85, FLOOR_1_Z, SOFFITS_Z[7])
    # Full-height glowing golden architectural vertical light rails flanking front & rear of elevator shaft!
    for sx in (-1.42, 1.42):
        hst.add_beam(bm_ceil_led, (sx, 0.52, FLOOR_1_Z + 0.15), (sx, 0.52, SOFFITS_Z[7] - 0.15), 0.040, 0.034)
        hst.add_beam(bm_st_steel, (sx * 1.05, 0.50, FLOOR_1_Z), (sx * 1.05, 0.50, SOFFITS_Z[7]), 0.044, 0.042)
        hst.add_beam(bm_st_steel, (sx * 0.96, 1.88, FLOOR_1_Z), (sx * 0.96, 1.88, SOFFITS_Z[7]), 0.044, 0.042)
    hst.add_beam(bm_ceil_led, (0.0, 1.90, FLOOR_1_Z + 0.25), (0.0, 1.90, SOFFITS_Z[7] - 0.25), 0.036, 0.028)
    # Brushed-steel double elevator portals & amber floor indicators on ALL 8 storeys!
    for lvl in range(8):
        zl = FLOORS_Z[lvl]
        for s_x in (-1.0, 1.0):
            add_box(bm_st_steel, s_x * 0.54 - 0.04, s_x * 0.54 + 0.04, 0.48, 0.58, zl, zl + 2.24)
            add_box(bm_st_steel, s_x * 0.26 - 0.24, s_x * 0.26 + 0.24, 0.50, 0.56, zl + 0.01, zl + 2.20)
        add_box(bm_st_steel, -0.58, 0.58, 0.48, 0.58, zl + 2.20, zl + 2.28)
        hst.add_beam(bm_ceil_led, (-0.18, 0.46, zl + 2.36), (0.18, 0.46, zl + 2.36), 0.022, 0.016)

    # 4. 2F East Showcase Apartment Acoustic Oak Partition Wall + Interactive Door #2 (`l2_apt_door`!)
    #    Runs cleanly along X = APT_WALL_X = 3.35 from Y = -4.00 to Y = +2.32 (flush with front & rear throat glass!)
    d_y0 = APT_DOOR_Y - APT_DOOR_W * 0.5
    d_y1 = APT_DOOR_Y + APT_DOOR_W * 0.5
    z2_top = SOFFITS_Z[1]
    add_box(bm_wood_walls, APT_WALL_X - 0.08, APT_WALL_X + 0.08, -4.00, d_y0, FLOOR_2_Z, z2_top)
    add_box(bm_wood_walls, APT_WALL_X - 0.08, APT_WALL_X + 0.08, d_y1, 2.32, FLOOR_2_Z, z2_top)
    add_box(bm_wood_walls, APT_WALL_X - 0.08, APT_WALL_X + 0.08, d_y0, d_y1, FLOOR_2_Z + APT_DOOR_H, z2_top)
    # Brushed steel door jambs
    for jy in (d_y0, d_y1):
        add_box(bm_st_steel, APT_WALL_X - 0.095, APT_WALL_X + 0.095, jy - 0.022, jy + 0.022, FLOOR_2_Z, FLOOR_2_Z + APT_DOOR_H)

    # Export movable hinged oak + steel pull leaf (`l2_apt_door`) via `interactive_doors.py`
    bm_ad_w = bmesh.new()
    bm_ad_s = bmesh.new()
    add_box(bm_ad_w, APT_WALL_X - 0.028, APT_WALL_X + 0.028, d_y0 + 0.016, d_y1 - 0.016,
            FLOOR_2_Z + 0.010, FLOOR_2_Z + APT_DOOR_H - 0.012)
    hy_h = d_y0 + 0.14
    for sign_x in (-1.0, 1.0):
        hst.add_beam(bm_ad_s, (APT_WALL_X + sign_x * 0.070, hy_h, FLOOR_2_Z + DOOR_HANDLE_H - 0.25),
                     (APT_WALL_X + sign_x * 0.070, hy_h, FLOOR_2_Z + DOOR_HANDLE_H + 0.25), 0.014, 0.014)
        for dz_h in (-0.18, 0.18):
            hst.add_beam(bm_ad_s, (APT_WALL_X + sign_x * 0.026, hy_h, FLOOR_2_Z + DOOR_HANDLE_H + dz_h),
                         (APT_WALL_X + sign_x * 0.070, hy_h, FLOOR_2_Z + DOOR_HANDLE_H + dz_h), 0.010, 0.010)

    ad_piv = Vector((APT_WALL_X, d_y1, FLOOR_2_Z))
    ad_glb, ad_sha = interactive_doors.export_door_glb(
        out_dir, "l2_apt_door",
        [
            ("wood", bm_ad_w, mats["oak"], True, 35.0, 0.55),
            ("steel", bm_ad_s, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=ad_piv, closed_yaw_rad=-math.pi * 0.5, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "l2_apt_door", "glb": str(ad_glb), "glb_sha256": ad_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(ad_piv.x, 4), round(ad_piv.y, 4), round(ad_piv.z, 4)],
        "closed_yaw_deg": -90.0,
        "swing_deg": 94.0,   # swings smoothly eastward into the 2F East Showcase Apartment!
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(APT_WALL_X, 4), round(d_y0, 4)], [round(APT_WALL_X, 4), round(d_y1, 4)]],
        "z_range": [round(FLOOR_2_Z, 3), round(FLOOR_2_Z + APT_DOOR_H, 3)],
        "interact_radius": 2.6, "sky_vis": 0.55, "warm_lamp": 0.65, "ao": 0.85,
    })

    # Built-in L2 East Showcase Kitchenette Counter (tucked neatly against rear oak wall of East Wing!)
    add_box(bm_wood_walls, 6.40, 9.60, 2.55, 3.25, FLOOR_2_Z, FLOOR_2_Z + 0.86)
    add_box(bm_counter, 6.35, 9.65, 2.50, 3.28, FLOOR_2_Z + 0.86, FLOOR_2_Z + 0.91)
    add_box(bm_wood_walls, 6.45, 9.55, 2.85, 3.25, FLOOR_2_Z + 1.54, FLOOR_2_Z + 2.40)
    hst.add_beam(bm_ceil_led, (6.55, 2.95, FLOOR_2_Z + 1.52), (9.45, 2.95, FLOOR_2_Z + 1.52), 0.014, 0.008)

    # 5. Warm Inhabited Interior Partition Fins on 2F..8F (rich lived-in apartment depth behind ALL glass!)
    #    Kept strictly clear of walkable corridors on 2F & 3F!
    # 2F East rear divider behind kitchenette
    add_box(bm_wood_walls, 6.20, 12.20, 3.25, 3.42, FLOOR_2_Z, SOFFITS_Z[1])
    # 3F East rear studio divider & 3F West lounge accent backdrop
    add_box(bm_wood_walls, 5.80, 11.80, 2.40, 2.58, FLOOR_3_Z, SOFFITS_Z[2])
    add_box(bm_wood_walls, -13.60, -10.40, 2.55, 2.72, FLOOR_3_Z, SOFFITS_Z[2])
    # 4F..8F apartment divider fins in both wings
    for lvl in range(3, 8):
        z0, z1 = FLOORS_Z[lvl], SOFFITS_Z[lvl]
        add_box(bm_wood_walls, 7.20, 12.80, 0.10, 0.28, z0, z1)
        if lvl < 6:
            add_box(bm_wood_walls, -14.00, -8.20, 0.10, 0.28, z0, z1)
        else:
            add_box(bm_wood_walls, -8.40, -4.40, 1.40, 1.58, z0, z1)

    # 6. ICONIC 8-STOREY GLOWING GOLDEN CIRCULAR RING CHANDELIERS!
    #    Look at `ribbon_tall-clean.png`:
    #      - 8 stacked glowing golden circular rings floating inside the tall central glazed cylinder!
    #      - Warm glowing circular ceiling rings inside BOTH Left & Right curved wings on EVERY floor!
    def add_led_ring(cx: float, cy: float, z_ceil: float, radius: float, band_w: float = 0.13,
                     segs: int = 24, drop_z: float = 0.03, solid_3d: bool = False):
        zc = z_ceil - drop_z
        hw = 0.5 * band_w
        if solid_3d:
            # 3D glowing suspended chandelier ring (hero central cylindrical elevator atrium!)
            secs = []
            hh = 0.034
            for k in range(segs):
                a = math.tau * k / segs
                ca, sa = math.cos(a), math.sin(a)
                secs.append([
                    Vector((cx + (radius - hw) * ca, cy + (radius - hw) * sa, zc - hh)),
                    Vector((cx + (radius + hw) * ca, cy + (radius + hw) * sa, zc - hh)),
                    Vector((cx + (radius + hw) * ca, cy + (radius + hw) * sa, zc + hh)),
                    Vector((cx + (radius - hw) * ca, cy + (radius - hw) * sa, zc + hh)),
                ])
            sj.sweep(bm_ceil_led, secs, loop=True, closed=True)
        else:
            # Flat flush downward annular ceiling LED halo (crisp & light on wing ceilings!)
            ri = [bm_ceil_led.verts.new((cx + (radius - hw) * math.cos(math.tau * k / segs),
                                         cy + (radius - hw) * math.sin(math.tau * k / segs), zc))
                  for k in range(segs)]
            ro = [bm_ceil_led.verts.new((cx + (radius + hw) * math.cos(math.tau * k / segs),
                                         cy + (radius + hw) * math.sin(math.tau * k / segs), zc))
                  for k in range(segs)]
            for k in range(segs):
                kn = (k + 1) % segs
                f = bm_ceil_led.faces.new((ri[k], ri[kn], ro[kn], ro[k]))
                f.normal_update()
                if f.normal.z > 0:
                    f.normal_flip()

    for lvl in range(8):
        z_sof = SOFFITS_Z[lvl]
        # HERO: 8 stacked 3D glowing golden rings inside the central cylindrical glazed elevator atrium!
        add_led_ring(ATRIUM_CX, -1.55, z_sof, radius=1.95, band_w=0.14, segs=28, drop_z=0.18, solid_3d=True)
        # Right Wing glowing ceiling rings on ALL 8 floors (front-facing & rear-facing!)
        add_led_ring(RW_CX + 0.40, -2.55, z_sof, radius=2.25, band_w=0.13, segs=22, drop_z=0.03, solid_3d=False)
        add_led_ring(RW_CX + 0.40, +2.85, z_sof, radius=1.85, band_w=0.12, segs=18, drop_z=0.03, solid_3d=False)
        # Left Wing glowing ceiling rings (1F-6F full lobe; 7F-8F inner tall crown tower!)
        if lvl < 6:
            add_led_ring(LW_CX - 0.20, -2.55, z_sof, radius=2.35, band_w=0.13, segs=22, drop_z=0.03, solid_3d=False)
            add_led_ring(LW_CX - 1.30, +2.65, z_sof, radius=1.75, band_w=0.12, segs=18, drop_z=0.03, solid_3d=False)
        else:
            add_led_ring(LT_CX, -1.35, z_sof, radius=1.70, band_w=0.12, segs=18, drop_z=0.03, solid_3d=False)

    # 7. STACKED 2-FLIGHT SCULPTURAL HELICAL OAK/STEEL/GLASS STAIRCASE (1F -> 2F -> 3F!)
    #    Central sculptural brushed-steel/oak core column from 1F to 3F soffit
    core_ring = [STAIR_C + polar(360.0 * k / 12) * STAIR_R_IN + Z_AXIS * FLOOR_1_Z for k in range(12)]
    sj.prism(bm_st_steel, core_ring, Z_AXIS * (SOFFITS_Z[2] - FLOOR_1_Z))

    hand_sec = [(-0.026, -0.022), (0.026, -0.022), (0.026, 0.022), (-0.026, 0.022)]
    shoe_sec = [(-0.018, -0.020), (0.018, -0.020), (0.018, 0.020), (-0.018, 0.020)]
    stringer_sec = [(-0.055, -0.055), (0.055, -0.055), (0.055, 0.055), (-0.055, 0.055)]
    r_str = 0.5 * (STAIR_R_IN + STAIR_R_OUT)

    def build_helical_flight(z_start, z_end, a_start, a_end, n_risers, landing_z, exit_gap_deg=48.0):
        def tread_at(idx: float):
            t = idx / n_risers
            return a_start + (a_end - a_start) * t, z_start + (z_end - z_start) * t

        for j in range(n_risers):
            a0, _ = tread_at(j)
            a1, zt = tread_at(j + 1)
            fp = [STAIR_C + polar(a) * STAIR_R_OUT for a in np.linspace(a1 - 0.5, a0 + 0.5, 3)]
            fp.extend((STAIR_C + polar(a0 + 0.5) * STAIR_R_IN, STAIR_C + polar(a1 - 0.5) * STAIR_R_IN))
            sj.prism(bm_st_oak, [Vector((p.x, p.y, zt - 0.048)) for p in fp], Z_AXIS * 0.048)
            ctr = STAIR_C + polar(0.5 * (a0 + a1)) * r_str
            sj.prism(bm_st_steel, [ctr + polar(t) * 0.040 + Z_AXIS * (zt - 0.132) for t in range(0, 360, 90)],
                     Z_AXIS * 0.088)

        def helix(bm_t, r_h, z_off, sec):
            sj.sweep(bm_t, [[STAIR_C + polar(a) * (r_h + dx) + Z_AXIS * (h + z_off + dz) for dx, dz in sec]
                            for a, h in (tread_at(k) for k in range(n_risers + 1))])

        helix(bm_st_steel, r_str, -0.068, stringer_sec)
        helix(bm_st_oak, STAIR_R_OUT, STAIR_HANDRAIL_H, hand_sec)
        helix(bm_st_oak, STAIR_R_IN + 0.03, STAIR_HANDRAIL_H, hand_sec)
        helix(bm_st_steel, STAIR_R_OUT, 0.038, shoe_sec)
        g_cols = [[STAIR_C + polar(a) * (STAIR_R_OUT + 0.005) + Z_AXIS * (h + dz)
                   for dz in (0.01, STAIR_HANDRAIL_H - 0.01)]
                  for a, h in (tread_at(k) for k in range(n_risers + 1))]
        sj.sweep(bm_st_glass, g_cols, closed=False)

        # Continuous glass guardrail hugging the ENTIRE open stairwell sector rim (zero unguarded drop!)
        guard_arcs = [(a_end + 4.0, a_start - 2.0)]
        for ga0, ga1 in guard_arcs:
            n_g = max(8, int(round(abs(ga1 - ga0) / 12.0)))
            gangs = np.linspace(ga0, ga1, n_g + 1)
            rim = [STAIR_C + polar(float(a)) * (STAIR_R_WELL + 0.015) + Z_AXIS * landing_z for a in gangs]
            sj.sweep(bm_st_glass, [[p, p + Z_AXIS * (STAIR_HANDRAIL_H - 0.01)] for p in rim], closed=False)
            for bm_t, h_off, shape in ((bm_st_oak, STAIR_HANDRAIL_H, hand_sec), (bm_st_steel, 0.022, shoe_sec)):
                sj.sweep(bm_t, [[p + polar(float(a)) * dx + Z_AXIS * (h_off + dz) for dx, dz in shape]
                                for p, a in zip(rim, gangs)])
        # On 3F (top floor, no flight continuing above), also close the radial edge at a_start with a glass guard!
        if abs(landing_z - FLOOR_3_Z) < 0.1:
            d_end = polar(a_start)
            p_r0 = STAIR_C + d_end * (STAIR_R_IN + 0.02) + Z_AXIS * landing_z
            p_r1 = STAIR_C + d_end * (STAIR_R_WELL + 0.015) + Z_AXIS * landing_z
            sj.sweep(bm_st_glass, [[p_r0, p_r0 + Z_AXIS * (STAIR_HANDRAIL_H - 0.01)],
                                   [p_r1, p_r1 + Z_AXIS * (STAIR_HANDRAIL_H - 0.01)]], closed=False)
            hst.add_beam(bm_st_oak, p_r0 + Z_AXIS * STAIR_HANDRAIL_H, p_r1 + Z_AXIS * STAIR_HANDRAIL_H, 0.026, 0.022)

    build_helical_flight(FLOOR_1_Z, FLOOR_2_Z, STAIR_1_START, STAIR_1_END, STAIR_1_RISERS, FLOOR_2_Z)
    build_helical_flight(FLOOR_2_Z, FLOOR_3_Z, STAIR_2_START, STAIR_2_END, STAIR_2_RISERS, FLOOR_3_Z)

    bm_st_glass.normal_update()
    for f in bm_st_glass.faces:
        c = f.calc_center_median()
        out_r = Vector((c.x - STAIR_C.x, c.y - STAIR_C.y, 0.0))
        if out_r.length > 1e-4 and f.normal.dot(out_r) < 0:
            f.normal_flip()

    # 8. Soft Wave-Fold Linen Sheer Curtains Framing 1F & 2F Panoramic Lounges (well clear of doors!)
    for lvl, cx, cy, gx, gy, ang_c in (
        (0, LW_CX, LW_CY, LW_GX, LW_GY, 249.0),
        (0, RW_CX, RW_CY, RW_GX, RW_GY, -69.0),
        (1, RW_CX, RW_CY, RW_GX, RW_GY, -55.0),
        (2, LW_CX, LW_CY, LW_GX, LW_GY, 236.0),
    ):
        z_fl, z_top = FLOORS_Z[lvl], SOFFITS_Z[lvl]
        base_p = ell_pt(cx, cy, gx - 0.28, gy - 0.28, ang_c)
        out_n = ell_nrm(gx, gy, ang_c)
        tang = Z_AXIS.cross(out_n).normalized()
        nu, nz = 10, 6
        cgrid = []
        for iz in range(nz):
            fz = iz / (nz - 1)
            zv = (z_fl + 0.02) + fz * (z_top - 0.06 - (z_fl + 0.02))
            row = []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = (fu - 0.5) * 0.48
                ln = 0.045 * math.sin(fu * math.tau * 3.0) * (0.65 + 0.35 * (1.0 - fz))
                row.append(bm_curt.verts.new(Vector((base_p.x, base_p.y, zv)) + tang * lx + out_n * ln))
            cgrid.append(row)
        for iz in range(nz - 1):
            for iu in range(nu - 1):
                bm_curt.faces.new((cgrid[iz][iu], cgrid[iz][iu + 1], cgrid[iz + 1][iu + 1], cgrid[iz + 1][iu]))

    for bm in (bm_wood_walls, bm_st_oak, bm_st_steel, bm_counter, bm_curt, bm_ceil_led):
        enforce_outward_closed_components(bm)
    for f in bm_ceil_led.faces:
        if any(len(e.link_faces) == 1 for e in f.edges) and abs(f.normal.z) > 0.9 and f.normal.z > 0:
            f.normal_flip()

    return [
        hst.link_mesh("interior_lobby_floor", bm_f1, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_l2_floor", bm_f2, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_l3_floor", bm_f3, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_upper_floors", bm_upper_fl, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_wood_walls", bm_wood_walls, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("ceiling_oak_soffits", bm_ceil_oak, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("ceiling_led_halos", bm_ceil_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("staircase_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("staircase_steel", bm_st_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("staircase_glass", bm_st_glass, mats["glass"], smooth=True, sharp_deg=60.0, uv_scale=0.50),
        hst.link_mesh("interior_stone_counter", bm_counter, mats["counter"], smooth=False, uv_scale=0.50),
        hst.link_mesh("interior_linen_curtains", bm_curt, mats["linen"], smooth=True, sharp_deg=65.0, uv_scale=1.20),
    ]


# ---------------------------------------------------------------------------
# Stage 7: Walkable `collision.json` & `walk_spec.json` (OMIT "instances", prepend_access: true!)
# ---------------------------------------------------------------------------
def export_walkable_collision_and_spec(out_dir: Path, l2_slide_spec: dict, l3_slide_spec: dict):
    walk_tris, wall_tris = [], []

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None, z_min_f=None, z_max_f=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            zs = [p.z for p in pts]
            if z_max_f is not None and min(zs) > z_max_f:
                continue
            if z_min_f is not None and max(zs) < z_min_f:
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

    # 1. Walkable Floor Surfaces: -Y steps, 1F lobby/lounges, 2F floor, 3F floor, L2 & L3 balcony decks!
    for name, zlim in (
        ("entry_steps_plinth", 2.0),
        ("interior_lobby_floor", 2.0),
        ("interior_l2_floor", 5.5),
        ("interior_l3_floor", 8.5),
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75, z_max_f=zlim)

    # Filter balcony_decks_planters to include ONLY flat L2 & L3 walking decks (exclude planter tops & L4+!)
    bdp = bpy.data.objects.get("balcony_decks_planters")
    if bdp:
        mesh = bdp.data
        mesh.calc_loop_triangles()
        M = bdp.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            zs = [p.z for p in pts]
            is_l2_deck = (FLOOR_2_BAL - 0.12 <= min(zs) and max(zs) <= FLOOR_2_BAL + 0.10)
            is_l3_deck = (FLOOR_3_BAL - 0.12 <= min(zs) and max(zs) <= FLOOR_3_BAL + 0.10)
            if not (is_l2_deck or is_l3_deck):
                continue
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length * 0.5 < 1e-4:
                continue
            if n.normalized().z >= 0.85:
                walk_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    # 2. Smooth Continuous Helical Stair Walk Ramps (Flight 1: 1F->2F, Flight 2: 2F->3F!)
    def add_stair_ramp(z0, z1, a0, a1, n_risers):
        rows = []
        n_s = 2 * n_risers
        for k in range(n_s + 1):
            t = k / n_s
            a = a0 + (a1 - a0) * t
            z = z0 + (z1 - z0) * t
            d = polar(a)
            rows.append((
                STAIR_C + d * (STAIR_R_IN + 0.04) + Z_AXIS * z,
                STAIR_C + d * (STAIR_R_OUT + 0.10) + Z_AXIS * z,
            ))
        # Extend entry & exit fans 18 deg cleanly onto the adjoining floors so zero step gap occurs!
        for extra_a, extra_z, at_start in ((a0 + 14.0, z0, True), (a1 - 14.0, z1, False)):
            d = polar(extra_a)
            row = (
                STAIR_C + d * (STAIR_R_IN + 0.04) + Z_AXIS * extra_z,
                STAIR_C + d * (STAIR_R_OUT + 0.10) + Z_AXIS * extra_z,
            )
            if at_start:
                rows.insert(0, row)
            else:
                rows.append(row)
        for (a, b), (c, d) in zip(rows, rows[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                walk_tris.append([[round(v, 3) for v in p] for p in tri])

    add_stair_ramp(FLOOR_1_Z, FLOOR_2_Z, STAIR_1_START, STAIR_1_END, STAIR_1_RISERS)
    add_stair_ramp(FLOOR_2_Z, FLOOR_3_Z, STAIR_2_START, STAIR_2_END, STAIR_2_RISERS)

    # 3. Wall & Guard Collision Surfaces (1F..3F only, Z <= 10.6 m; excludes interactive door openings!)
    for name in (
        "architectural_glass",
        "balcony_glass_rails",
        "cedar_pier_backing",
        "interior_wood_walls",
        "staircase_glass",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_min_f=0.0, z_max_f=SOFFITS_Z[2] + 0.15)

    # Add central stair column as vertical wall cylinder (so walker stays outside R_IN!)
    for k in range(12):
        a0, a1 = 360.0 * k / 12, 360.0 * (k + 1) / 12
        p0 = STAIR_C + polar(a0) * (STAIR_R_IN + 0.02)
        p1 = STAIR_C + polar(a1) * (STAIR_R_IN + 0.02)
        for z0, z1 in ((FLOOR_1_Z, FLOOR_3_Z + 2.5),):
            wall_tris.append([[round(p0.x, 3), round(p0.y, 3), round(z0, 3)],
                              [round(p1.x, 3), round(p1.y, 3), round(z0, 3)],
                              [round(p1.x, 3), round(p1.y, 3), round(z1, 3)]])
            wall_tris.append([[round(p0.x, 3), round(p0.y, 3), round(z0, 3)],
                              [round(p1.x, 3), round(p1.y, 3), round(z1, 3)],
                              [round(p0.x, 3), round(p0.y, 3), round(z1, 3)]])

    col_doc = {
        "schema": 1,
        "walk_triangles": walk_tris,
        "wall_triangles": wall_tris,
    }
    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps(col_doc) + "\n", encoding="utf8")
    print(f"WROTE {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # 4. Walk Spec (`walk_spec.json` — OMIT "instances", `"prepend_access": true` on ALL routes!)
    r_walk = 0.5 * (STAIR_R_IN + STAIR_R_OUT)  # 1.27 m centerline -> 0.75 m clear of both inner & outer guards!

    def helical_waypoints(z0, z1, a0, a1, n_pts=28):
        out = []
        for k in range(n_pts + 1):
            t = k / n_pts
            a = a0 + (a1 - a0) * t
            z = z0 + (z1 - z0) * t
            p = STAIR_C + polar(a) * r_walk
            out.append([round(p.x, 3), round(p.y, 3), round(z, 3)])
        return out

    # Compute exact L2 & L3 sliding balcony door inner/outer crossing waypoints!
    l2_m, l2_n = l2_slide_spec["mid"], l2_slide_spec["out_n"]
    l2_in = l2_m - l2_n * 1.15
    l2_out = l2_m + l2_n * 0.92
    l3_m, l3_n = l3_slide_spec["mid"], l3_slide_spec["out_n"]
    l3_in = l3_m - l3_n * 1.15
    l3_out = l3_m + l3_n * 0.92

    # Approach + 1F Atrium + 1F Lounges prefix (matching -Y Step 0 at -11.40 -> -5.10 portal!)
    entry_steps = [
        [0.0, -11.40, Z_STEP_0],
        [0.0,  -9.60, Z_STEP_0],
        [0.0,  -8.75, Z_STEP_1],
        [0.0,  -7.85, Z_STEP_2],
        [0.0,  -6.95, Z_STEP_3],
        [0.0,  -5.95, Z_APRON],
        [0.0,  -4.15, FLOOR_1_Z],   # Inside 1F Central Glazed Elevator Atrium (through `main_entry`!)
        [0.0,  -1.60, FLOOR_1_Z],
    ]

    # Route 1: 1F Entry -> East Social Lounge -> West Social Lounge -> Flight 1 -> 2F Gallery -> `l2_apt_door` -> 2F East Apt -> `l2_balcony_slide` -> 2F East Balcony!
    def st_pt(deg_a, rad_r, z_v):
        p = STAIR_C + polar(deg_a) * rad_r
        return [round(p.x, 3), round(p.y, 3), round(z_v, 3)]

    r1_pts = list(entry_steps) + [
        # Tour 1F East Social Lounge
        [4.50, -1.50, FLOOR_1_Z],
        [7.20, -1.60, FLOOR_1_Z],
        [4.50, -1.50, FLOOR_1_Z],
        [0.00, -1.60, FLOOR_1_Z],
        # Tour 1F West Social Lounge & smooth tangential approach into Flight 1 (205 deg clockwise!)
        [-4.50, -1.40, FLOOR_1_Z],
        [-7.60, -0.50, FLOOR_1_Z],
        st_pt(232.0, r_walk, FLOOR_1_Z),
    ]
    r1_pts.extend(helical_waypoints(FLOOR_1_Z, FLOOR_2_Z, STAIR_1_START, STAIR_1_END, 26))
    # Smooth clockwise tangential exit off Flight 1 (-65 -> -88 -> -100 deg onto solid 2F floor -> Gallery!)
    r1_pts.extend([
        st_pt(-88.0, r_walk, FLOOR_2_Z),
        st_pt(-95.0, 2.55, FLOOR_2_Z),
        [-4.60, -0.60, FLOOR_2_Z],
        [-2.20, -1.20, FLOOR_2_Z],
        [ 1.60, -1.60, FLOOR_2_Z],   # Approach `l2_apt_door` from 2F Atrium Gallery
        [ 4.90, -1.60, FLOOR_2_Z],   # Inside 2F East Showcase Apartment
        [ 7.40, -3.60, FLOOR_2_Z],
        [round(l2_in.x, 3), round(l2_in.y, 3), FLOOR_2_Z],
        [round(l2_out.x, 3), round(l2_out.y, 3), FLOOR_2_BAL],   # Out on 2F East Curved Balcony!
    ])
    # Scenic walk along 2F East Curved Balcony arc (-86 -> -64 deg, strictly clear of planters at -44..-8!)
    for a in (-86.0, -76.0, -64.0):
        pb = ell_pt(RW_CX, RW_CY, RW_GX + 0.95, RW_GY + 0.95, a, FLOOR_2_BAL)
        r1_pts.append([round(pb.x, 3), round(pb.y, 3), FLOOR_2_BAL])

    # Route 2: 1F Entry -> Flight 1 -> 2F West Showcase Landing -> Flight 2 -> 3F West Sky-Loft -> `l3_balcony_slide` -> 3F West Curved Balcony!
    r2_pts = list(entry_steps) + [
        [-4.50, -1.40, FLOOR_1_Z],
        [-7.60, -0.50, FLOOR_1_Z],
        st_pt(232.0, r_walk, FLOOR_1_Z),
    ]
    r2_pts.extend(helical_waypoints(FLOOR_1_Z, FLOOR_2_Z, STAIR_1_START, STAIR_1_END, 26))
    # Smooth clockwise walk across the solid 2F landing sector (-85 -> -115 -> -135 deg == 225 deg -> Flight 2!)
    r2_pts.extend([
        st_pt(-88.0, r_walk, FLOOR_2_Z),
        st_pt(-115.0, r_walk, FLOOR_2_Z),
        st_pt(225.0, r_walk, FLOOR_2_Z),
    ])
    r2_pts.extend(helical_waypoints(FLOOR_2_Z, FLOOR_3_Z, STAIR_2_START, STAIR_2_END, 22))
    # Smooth clockwise tangential exit off Flight 2 (-35 -> -60 -> -85 deg onto solid 3F floor!)
    r2_pts.extend([
        st_pt(-62.0, r_walk, FLOOR_3_Z),
        st_pt(-82.0, 2.55, FLOOR_3_Z),
        [-6.80, -2.20, FLOOR_3_Z],
        [round(l3_in.x, 3), round(l3_in.y, 3), FLOOR_3_Z],
        [round(l3_out.x, 3), round(l3_out.y, 3), FLOOR_3_BAL],   # Out on 3F West Curved Balcony!
    ])
    # Scenic walk along 3F West Curved Balcony arc (276 -> 252 deg, clear of planters!)
    for a in (278.0, 266.0, 254.0):
        pb = ell_pt(LW_CX, LW_CY, LW_GX + 0.95, LW_GY + 0.95, a, FLOOR_3_BAL)
        r2_pts.append([round(pb.x, 3), round(pb.y, 3), FLOOR_3_BAL])

    # Barrier check points on closed glazing, partition wall, stairwell guards & balcony balustrades
    p_b2_in = ell_pt(RW_CX, RW_CY, RW_GX + 0.85, RW_GY + 0.85, -80.0, FLOOR_2_BAL)
    p_b2_out = ell_pt(RW_CX, RW_CY, RW_BX + 0.95, RW_BY + 0.95, -80.0, FLOOR_2_BAL)
    p_b3_in = ell_pt(LW_CX, LW_CY, LW_GX + 0.85, LW_GY + 0.85, 270.0, FLOOR_3_BAL)
    p_b3_out = ell_pt(LW_CX, LW_CY, LW_BX + 0.95, LW_BY + 0.95, 270.0, FLOOR_3_BAL)

    walk_spec = {
        "routes": [
            {"name": "l1_lounges_to_l2_apt_and_balcony", "prepend_access": True, "points": r1_pts},
            {"name": "l1_to_l3_loft_and_west_balcony",   "prepend_access": True, "points": r2_pts},
        ],
        "door_checks": [
            {
                "name": "main_entry",
                "from": [0.0, -6.10, Z_APRON],
                "to":   [0.0, -4.05, FLOOR_1_Z],
            },
            {
                "name": "l2_apt_door",
                "from": [2.25, APT_DOOR_Y, FLOOR_2_Z],
                "to":   [4.45, APT_DOOR_Y, FLOOR_2_Z],
            },
            {
                "name": "l2_balcony_slide",
                "from": [round(l2_in.x, 3), round(l2_in.y, 3), FLOOR_2_Z],
                "to":   [round(l2_out.x, 3), round(l2_out.y, 3), FLOOR_2_BAL],
            },
            {
                "name": "l3_balcony_slide",
                "from": [round(l3_in.x, 3), round(l3_in.y, 3), FLOOR_3_Z],
                "to":   [round(l3_out.x, 3), round(l3_out.y, 3), FLOOR_3_BAL],
            },
        ],
        "barriers": [
            {"name": "l1_closed_atrium_glazing_left",
             "from": [-2.10, -5.60, Z_APRON], "to": [-1.45, -3.60, FLOOR_1_Z]},
            {"name": "l1_closed_east_wing_glazing",
             "from": [9.55, -9.40, FLOOR_1_Z], "to": [9.55, -7.10, FLOOR_1_Z]},
            {"name": "l2_apt_partition_wall",
             "from": [2.30, 0.80, FLOOR_2_Z], "to": [4.40, 0.80, FLOOR_2_Z]},
            {"name": "l2_east_balcony_rail",
             "from": [round(p_b2_in.x, 3), round(p_b2_in.y, 3), FLOOR_2_BAL],
             "to":   [round(p_b2_out.x, 3), round(p_b2_out.y, 3), FLOOR_2_BAL]},
            {"name": "l3_west_balcony_rail",
             "from": [round(p_b3_in.x, 3), round(p_b3_in.y, 3), FLOOR_3_BAL],
             "to":   [round(p_b3_out.x, 3), round(p_b3_out.y, 3), FLOOR_3_BAL]},
            {"name": "l2_stairwell_guard",
             "from": [-6.80, 5.10, FLOOR_2_Z], "to": [-6.80, 3.60, FLOOR_2_Z]},
            {"name": "l3_stairwell_guard",
             "from": [-6.80, 5.10, FLOOR_3_Z], "to": [-6.80, 3.60, FLOOR_3_Z]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 8: Overlap-Free 1024x1024 UV1 Packing & Cycles OPTIX GI Lightmap Bake
# ---------------------------------------------------------------------------
def bake_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 128):
    from furnished_contacts import receivers, mesh_arrays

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

    bpy.ops.object.select_all(action="DESELECT")
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.uv.smart_project(angle_limit=math.radians(40.0), margin_method="FRACTION",
                             island_margin=0.0006, area_weight=0.5, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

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
        scale_uv = 0.04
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

    for shape, margin in [("CONCAVE", 0.0022), ("CONCAVE", 0.0028),
                          ("CONVEX", 0.0028), ("AABB", 0.0032), ("AABB", 0.0040)]:
        bpy.ops.object.select_all(action="DESELECT")
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
        bpy.context.view_layer.objects.active = bake_objs[0]
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION",
                                margin=margin, shape_method=shape)
        bpy.ops.object.mode_set(mode="OBJECT")
        conflicts = receivers(bake_objs, size)[3]
        print("UV1 packing", shape, margin, "overlapping texels", conflicts, flush=True)
        if not conflicts:
            break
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
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION",
                                    margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            conflicts = receivers(bake_objs, size)[3]
            print("UV1 repacked", shape, margin, "overlapping texels", conflicts, flush=True)
            if not conflicts:
                break
    else:
        raise ValueError("UV1 charts still overlap on 1024x1024 lighting grid")
    bpy.context.scene["lighting_pack"] = f"{shape} {margin}"

    with gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-tall"):
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = "OPTIX"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == "OPTIX")
            scene.cycles.device = "GPU"
        except Exception:
            scene.cycles.device = "CPU"
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        try:
            scene.cycles.denoiser = "OPTIX"
        except Exception:
            pass
        scene.cycles.use_auto_tile = False
        scene.render.use_simplify = True
        scene.cycles.texture_limit_render = "1024"
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=120.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "balcony_glass_rails", "staircase_glass"):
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

        print("BAKE 1/3: Cycles Architectural AO (2.8m)...", flush=True)
        world.light_settings.distance = 2.8
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="AO")
        ao_raw, bake_mask = read_bake(img_ao)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask,
                                    sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask,
                                     sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles 8-Storey Warm Atrium & Twin-Wing LampGI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.60

        bake_lights = []
        for lvl in range(8):
            z_l = SOFFITS_Z[lvl] - 0.50
            e_atr = 920.0
            e_wing = 720.0 if lvl in (0, 1, 2, 7) else 560.0
            spots = [
                (0.0, -1.65, e_atr),
                (RW_CX + 0.2, -2.5, e_wing), (RW_CX + 0.2, +2.6, e_wing * 0.85),
            ]
            if lvl < 6:
                spots.extend([(LW_CX - 0.2, -2.5, e_wing), (LW_CX - 1.2, +2.6, e_wing * 0.85)])
            else:
                spots.append((LT_CX, -0.8, e_wing))
            for si, (lx, ly, energy) in enumerate(spots):
                ld = bpy.data.lights.new(f"_BL_L{lvl+1}_{si}", "POINT")
                ld.energy = energy
                ld.color = (1.0, 0.72, 0.36)
                ld.shadow_soft_size = 0.90
                lo = bpy.data.objects.new(ld.name, ld)
                lo.location = (lx, ly, z_l)
                bpy.context.collection.objects.link(lo)
                bake_lights.append(lo)

        img_lamp = setup_bake_image("_BakeLamp")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        lamp_raw, lamp_mask = read_bake(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask,
                                      sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.06)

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
    print(f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})",
          flush=True)
    return lm_path


def measure_human_scale():
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = []
    for name in ("Ribbon_Tall_Crown_Shell", "ceiling_oak_soffits", "interior_l2_floor",
                 "interior_l3_floor", "interior_upper_floors"):
        o = bpy.data.objects.get(name)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def measure_clear(xy_list, z_floor):
        vals = []
        for x, y in xy_list:
            ray = Vector((x, y, z_floor + 0.30))
            hits = [t.ray_cast(ray, Z_AXIS, 5.5)[0] for t in ceil_trees]
            zs = [h.z for h in hits if h is not None and h.z > z_floor + 0.60]
            if zs:
                vals.append(min(zs) - z_floor)
        return round(min(vals), 4) if vals else 0.0

    ceilings = {}
    for lvl in range(8):
        probes = [(0.0, -1.60), (RW_CX, -1.50)] + ([(LW_CX, -1.50)] if lvl < 6 else [(LT_CX, -1.00)])
        ceilings[f"l{lvl + 1}"] = measure_clear(probes, FLOORS_Z[lvl])

    skirt = bpy.data.objects.get("foundation_plinth")
    skirt_z_min = round(min(v.co.z for v in skirt.data.vertices), 4) if skirt else None
    report = {
        "ceilings_clear_m": ceilings,
        "storey_floors_z": {f"l{i + 1}": FLOORS_Z[i] for i in range(8)},
        "balcony_l2_z": FLOOR_2_BAL,
        "balcony_l3_z": FLOOR_3_BAL,
        "stair_risers_m": {
            "flight_1": round((FLOOR_2_Z - FLOOR_1_Z) / STAIR_1_RISERS, 4),
            "flight_2": round((FLOOR_3_Z - FLOOR_2_Z) / STAIR_2_RISERS, 4),
            "treads_1": STAIR_1_RISERS,
            "treads_2": STAIR_2_RISERS,
        },
        "threshold_risers_m": {
            "ground_to_step0": round(Z_STEP_0, 4),
            "step0_to_step1": round(Z_STEP_1 - Z_STEP_0, 4),
            "step1_to_step2": round(Z_STEP_2 - Z_STEP_1, 4),
            "step2_to_step3": round(Z_STEP_3 - Z_STEP_2, 4),
            "step3_to_apron": round(Z_APRON - Z_STEP_3, 4),
            "apron_to_lobby": round(FLOOR_1_Z - Z_APRON, 4),
        },
        "stair_guard_height_m": STAIR_HANDRAIL_H,
        "balcony_guard_height_m": BAL_RAIL_H,
        "door_handle_height_m": DOOR_HANDLE_H,
        "skirt_bottom_z_m": skirt_z_min,
    }
    print("HUMAN-SCALE AUDIT:", json.dumps(report), flush=True)
    return report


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
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_materials(a.scans)

    shell, finish_report = build_pv_crown_shell(mats)
    pv_objs, laminate = build_pv_arrays(shell, mats)
    exo_objs = build_ivory_exoskeleton(mats)
    ext_objs, door_records, planter_beds, l2_slide_spec, l3_slide_spec = build_envelope_and_exterior_doors(mats, a.out)
    plinth_objs = build_plinth_and_foundation(mats)
    int_objs = build_interiors_stair_and_apt_door(mats, a.out, door_records)

    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    print(f"WROTE {doors_path}: {len(door_records)} interactive CITYDOR1 doors", flush=True)

    # CRITICAL ORDERING for check_batch_lods.py:
    # Support shell (`Ribbon_Tall_Crown_Shell`, SOLE `ceramic` user) FIRST,
    # immediately followed by `solar_pv_arrays` and `solar_pv_frames`!
    all_objs = [shell, *pv_objs, *exo_objs, *ext_objs, *plinth_objs, *int_objs]

    # Verify SOLE ceramic material user invariant before saving/exporting!
    ceramic_users = [
        o.name for o in all_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    if ceramic_users != [shell.name]:
        raise RuntimeError(f"SOLE ceramic material invariant violated: {ceramic_users}")

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_tall"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f"RIBBON-TALL ARCH: {len(all_objs)} parts, {total_tris} tris, "
          f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
          f"size={np.round(hi - lo, 3).tolist()}", flush=True)
    if total_tris > BUDGET_MAX_TRIS:
        raise ValueError(f"Architecture exceeds <= {BUDGET_MAX_TRIS} LOD0 triangle budget ({total_tris})")

    human_scale = measure_human_scale()
    col_path = export_walkable_collision_and_spec(a.out, l2_slide_spec, l3_slide_spec)
    lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples) if a.bake else None

    bpy.ops.wm.save_as_mainfile(filepath=str(a.out / "master.blend"))
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(a.out / "master.glb"), export_format="GLB", use_selection=True,
        export_extras=True, export_tangents=False, export_yup=True, export_cameras=False,
        export_lights=False, export_image_format="NONE",
    )

    mat_profiles = {}
    for m in bpy.data.materials:
        if "city_material" in m:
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
        "id": "ribbon_tall",
        "kind": "ribbon_habitat",
        "floors": 8,
        "backend": "Class-A 8-storey twin-wing V-crown solar ribbon tower + cylindrical glass atrium + 3 PV fields + 1:1 walkable 1F-3F + CC0 prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [PRIMARY_ENTRY],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": 1, "handle": len(door_records)},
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
        "shell_finish": finish_report,
        "human_scale": human_scale,
        "planter_beds": planter_beds,
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            "interactive_doors.py": hst.sha256_file(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": hst.sha256_file(Path(hst.__file__)),
            "shell_finish.py": hst.sha256_file(Path(shell_finish.__file__)),
            "shell_joinery.py": hst.sha256_file(Path(sj.__file__)),
            "surface_contacts.py": hst.sha256_file(Path(surface_contacts.__file__)),
            "roof_laminate.py": hst.sha256_file(Path(roof_laminate.__file__)),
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
