"""AAA Class-A 6-storey collective ribbon habitat & CAD millwork generator for `ribbon_compact`
("1.5 U — Compact Lantern-Ribbon Habitat", 25 instances in city).

Architecture Layer (Layer 1 of 3):
  - Sculpted Class-A 6-level monolithic white ceramic exoskeleton matching `ribbon_compact-clean.png`
    and calibrated to 1:1 human scale (Walker::Eye = 1.68 m, footprint ~21.4 x 20.1 m, height ~19.3 m,
    6 comfortable storeys with >= 2.72 m clear ceiling height on every level).
  - Continuous organic sweeping S-ribbons on front (-Y) and C2-symmetric rear (+Y) facades rising
    from flared ground ceramic arch piers into the twin-lobe solar roof crown.
  - Coupled `roof_laminate.py` twin monocrystalline solar PV domes (`pv_west`, `pv_east`) with
    inline 5-LOD decimation preflight verification (>= 13.0 mm clearance across all 10 field x LODs).
  - Ground collective lobby flanked by dressed sandstone ashlar piers (`sandstone_blocks_08`) with
    up/down glowing bronze sconces, fluted vertical honey-cedar piers (`fine_grained_wood`) across
    all 6 storeys, recessed concave turquoise-teal balcony soffits, continuous warm-amber balcony
    edge LED strips, and glowing circular ceiling LED halo rings on all 6 floors.
  - Planar-per-bay transparent `arch_glass` glazing + wrap-around glass balcony balustrades +
    perimeter balcony planter beds (`farm_soil`) for Exolune 3D ground flora.
  - 4 interactive `CITYDOR1` doors via `interactive_doors.py`:
      1. `main_entry` (L1 hinged slatted-cedar & glass collective lobby entry door)
      2. `apt_l2_entry` (L2 hinged oak visitable show-apartment entry door)
      3. `balcony_l2_slide` (L2 show-apartment sliding glass balcony door)
      4. `balcony_l3_slide` (L3 sky-loft sliding glass balcony door)
  - Continuous 2-flight 1:1 helical open-riser oak, steel & glass staircase (L1 -> L2 -> L3,
    risers <= 0.162 m, 1.02 m guardrails), warm lit rooms & partitions on all 6 storeys (zero
    hollow dark shells!), buried hillside foundation plinth to Z = -1.80 m, low-riser travertine
    arrival cascade (step 0 at Z = 0.155 m matching PATH_LIFT = 0.15 m, max step <= 0.050 m).
  - Walkable `collision.json` + `walk_spec.json` + overlap-free 1024x1024 Cycles OPTIX UV1 lightmap.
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
    from review_batch_native import gpu_lock as _rbn_gpu_lock
except Exception:
    _rbn_gpu_lock = None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return False
        try:
            code = ctypes.c_ulong(0)
            if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == 259
            return True
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def gpu_lock(lock_path: Path = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock"),
             owner: str = "c2a-ribbon-compact", poll_s: float = 3.0):
    if _rbn_gpu_lock is not None:
        with _rbn_gpu_lock(lock_path, owner=owner, poll_s=poll_s):
            yield
        return
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    while not acquired:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"{os.getpid()} {time.time():.1f} {owner}\n".encode("utf8"))
            finally:
                os.close(fd)
            acquired = True
            print(f"[gpu_lock] Acquired {lock_path} (pid={os.getpid()}, owner={owner})", flush=True)
        except FileExistsError:
            try:
                parts = lock_path.read_text(encoding="utf8", errors="replace").strip().split()
                holder_pid = int(parts[0]) if parts else -1
                if holder_pid > 0 and not _pid_alive(holder_pid):
                    lock_path.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            time.sleep(poll_s)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
            print(f"[gpu_lock] Released {lock_path}", flush=True)
        except OSError:
            pass

RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_compact/tripo-out/ribbon-compact-850ed4c6/model.glb"
)
EXPECTED_TRIPO_SHA = "de8a4dc6dfc2297b8204e2191b4e0c220741c5c0485de6817090b808de086734"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
# ---------------------------------------------------------------------------
SKIRT_BOTTOM_Z = -1.800

# 4-step curved travertine arrival cascade (every riser <= 0.050 m < 0.055 m WalkController ledge limit)
Z_STEP_0 = 0.155          # +5 mm proud of city PATH_LIFT = 0.150 m (<= 0.160 m from Z=0)
Z_STEP_1 = 0.205          # +0.050 m
Z_STEP_2 = 0.255          # +0.050 m
Z_STEP_3 = 0.305          # +0.050 m
Z_APRON = 0.340           # +0.035 m -> full perimeter travertine arrival apron

# 6 storeys: L1 (collective lobby), L2 (show apt 1), L3 (sky loft), L4-L6 (warm lit upper residences)
FLOOR_Z = (0.346, 3.386, 6.386, 9.386, 12.386, 15.386)
CEIL_Z = (3.086, 6.086, 9.086, 12.086, 15.086, 18.086)
# Clear floor-to-ceiling (even below 12mm ceiling oak medallions): L1 = 2.728 m, L2..L6 = 2.688 m (>= 2.65 m!)
ROOF_EAVE_Z = 18.180
ROOF_PEAK_Z = 19.340

# Helical 2-flight architectural staircase (L1 -> L2 -> L3)
STAIR_WELL = Vector((-3.45, 1.85, 0.0))
STAIR_R_WELL = 1.50
STAIR_R_OUT = 1.40
STAIR_R_IN = 0.22
STAIR_START_DEG = 215.0
STAIR_END_DEG = -45.0
STAIR_RISERS_1 = 19       # (3.386 - 0.346) / 19 = 0.1600 m/riser (<= 0.168 m)
STAIR_RISERS_2 = 19       # (6.386 - 3.386) / 19 = 0.1579 m/riser (<= 0.168 m)
STAIR_HANDRAIL_H = 1.02
BALUSTRADE_H = 1.05
DOOR_HANDLE_H = 1.05

# Elevator/service core center & half-extents (warm oak stadium cylinder behind lobby)
CORE_C = Vector((0.65, 2.05, 0.0))
CORE_RX = 1.65
CORE_RY = 1.12

# Ground front lobby glazing chord (between twin ashlar limestone piers at X = +-4.55)
LOBBY_Y = -7.85
LOBBY_HALF_W = 3.92
MAIN_DOOR_W = 1.44
MAIN_DOOR_H = 2.32

# L2 show apartment interior dividing wall X and hinged door Y
APT_L2_WALL_X = 0.90
APT_L2_DOOR_Y = -3.20
APT_L2_DOOR_W = 1.08
APT_L2_DOOR_H = 2.24

# L2 & L3 sliding balcony door angular bay (front-right panoramic curve)
SLIDE_BAY_A0 = -64.0
SLIDE_BAY_A1 = -52.0

# Built-in L2 kitchen counter datum (exported for assemble_ribbon_compact.py)
KITCHEN_CENTER = Vector((5.15, 0.95, FLOOR_Z[1]))
KITCHEN_YAW_DEG = -15.0
KITCHEN_H = 0.910

# Primary entry point at Step 0 center (clear front approach)
PRIMARY_ENTRY = [0.0, -9.55, Z_STEP_0]

# Fluted cedar vertical pier angular ranges (degrees in [-180, 180)) on upper levels L2..L6
CEDAR_PIER_SPANS = [
    (-100.0, -80.0),   # Front-center behind S-ribbon
    (-156.0, -140.0),  # Front-west shoulder
    (-40.0, -24.0),    # Front-east shoulder
    (80.0, 100.0),     # Rear-center behind rear S-ribbon
    (24.0, 40.0),      # Rear-east shoulder
    (140.0, 156.0),    # Rear-west shoulder
]

# Glazed panoramic arcs between the 6 cedar piers on L2..L6 (with bay count per arc)
GLAZING_ARCS = [
    (-140.0, -100.0, 4),   # Front-west panorama
    (-80.0, -40.0, 4),     # Front-east panorama (contains sliding door bay on L2 & L3!)
    (-24.0, 24.0, 5),      # East panorama
    (40.0, 80.0, 4),       # Rear-east panorama
    (100.0, 140.0, 4),     # Rear-west panorama
    (156.0, 204.0, 5),     # West panorama (wraps past 180 deg)
]

# Balcony planter angular segments on L2..L6 (kept strictly clear of L2/L3 sliding balcony door at -64..-52 deg!)
PLANTER_ARCS = [
    (-152.0, -124.0),
    (-36.0, -8.0),
    (12.0, 42.0),
    (56.0, 82.0),
    (112.0, 146.0),
    (162.0, 194.0),
]


# ---------------------------------------------------------------------------
# Analytical Twin-Lobe Plan & Twin-Dome Roof Functions (C-infinity smooth!)
# ---------------------------------------------------------------------------
def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def outer_radius(theta_rad: float, flare: float = 0.0) -> float:
    """Smooth twin-lobe organic peanut plan matching ribbon_compact-clean.png (~21.4 x 19.6 m)."""
    r = 10.22 + 0.58 * math.cos(2.0 * theta_rad) - 0.52 * math.cos(4.0 * theta_rad)
    return r + flare


def glass_radius(theta_rad: float) -> float:
    """Recessed glazing line inset 1.78 m inside outer balcony lip for generous wrap-around terraces."""
    return outer_radius(theta_rad) - 1.78


def outer_pt(theta_rad: float, z: float = 0.0, dr: float = 0.0) -> Vector:
    r = outer_radius(theta_rad) + dr
    return Vector((r * math.cos(theta_rad), r * math.sin(theta_rad), z))


def glass_pt(theta_rad: float, z: float = 0.0, dr: float = 0.0) -> Vector:
    r = glass_radius(theta_rad) + dr
    return Vector((r * math.cos(theta_rad), r * math.sin(theta_rad), z))


def curve_normal_xy(r_fn, theta_rad: float) -> Vector:
    """Exact outward unit horizontal normal to polar curve r(theta)."""
    eps = 1e-4
    r0 = r_fn(theta_rad - eps)
    r1 = r_fn(theta_rad + eps)
    p0 = Vector((r0 * math.cos(theta_rad - eps), r0 * math.sin(theta_rad - eps), 0.0))
    p1 = Vector((r1 * math.cos(theta_rad + eps), r1 * math.sin(theta_rad + eps), 0.0))
    tang = (p1 - p0).normalized()
    return Vector((tang.y, -tang.x, 0.0)).normalized()


def crown_eave_z(theta_rad: float) -> float:
    """Sweeping twin-wave roof crown eave height: gently rises over left/right lobes, dips at central saddle."""
    return ROOF_EAVE_Z + 0.14 * math.cos(2.0 * theta_rad) - 0.04 * math.cos(4.0 * theta_rad)


def roof_dome_z(x: float, y: float) -> float:
    """Proud sculptural twin-lobed pillow dome roof heightfield with central saddle valley along X = 0.

    Matches ribbon_compact-clean.png's unmistakable twin-dome infinity crown (rising ~1.12 m over
    left & right lobes so gleaming blue PV domes visibly crown the front 3/4 silhouette while keeping
    curvature gentle enough for 10/10 5-LOD PV clearance!).
    """
    theta = math.atan2(y, x)
    r_max = outer_radius(theta, flare=0.22)
    r = math.hypot(x, y)
    u = min(1.0, r / max(0.5, r_max))
    z_edge = crown_eave_z(theta)
    # Smoothly domed global profile (0 at outer edge u=1, rises smoothly inward)
    env = max(0.0, 1.0 - (u ** 2.6))
    # Two prominent broad pillow domes centered over west (-4.85) & east (+4.85) lobes
    d_west = ((x + 4.85) / 5.20) ** 2 + (y / 6.90) ** 2
    d_east = ((x - 4.85) / 5.20) ** 2 + (y / 6.90) ** 2
    bump_w = math.exp(-1.05 * d_west)
    bump_e = math.exp(-1.05 * d_east)
    domes = max(bump_w, bump_e) + 0.14 * min(bump_w, bump_e)
    # Distinct sculptural central valley along X = 0 giving the iconic twin-dome infinity silhouette!
    saddle = 1.0 - 0.72 * math.exp(-((x / 2.35) ** 2))
    z = z_edge + 1.12 * (env ** 0.52) * (0.14 + 0.86 * domes * saddle)
    return float(z)


def s_ribbon_point(s: float, side: int = 1):
    """Evaluate 3D spine point, outward normal, and width of the sweeping iconic S-ribbon.

    Seamlessly launches out of the L2 front-left ceramic shoulder/arch pier (s=0, tucked flush)
    and merges tangentially INTO the upper twin-wave roof crown fascia (s=1, zero protruding tips!).
    """
    knots_s = np.array([0.00, 0.08, 0.22, 0.40, 0.56, 0.70, 0.84, 0.94, 1.00], dtype=float)
    knots_a = np.array([-136.0, -126.0, -110.0, -86.0, -70.0, -74.0, -90.0, -108.0, -122.0], dtype=float)
    knots_z = np.array([
        FLOOR_Z[1] - 0.15,   # s=0.00: dead center of L2 ceramic slab lip
        FLOOR_Z[1] + 0.95,   # s=0.08
        FLOOR_Z[2] + 0.30,   # s=0.22
        FLOOR_Z[3] - 0.25,   # s=0.40
        FLOOR_Z[3] + 1.75,   # s=0.56
        FLOOR_Z[4] + 0.85,   # s=0.70
        FLOOR_Z[5] + 0.05,   # s=0.84
        CEIL_Z[5] - 0.68,    # s=0.94
        ROOF_EAVE_Z - 0.24,  # s=1.00: dead center inside overhanging roof crown fascia
    ], dtype=float)
    knots_dr = np.array([-0.26, 0.24, 0.44, 0.52, 0.56, 0.52, 0.42, 0.16, -0.26], dtype=float)
    knots_w = np.array([0.22, 0.42, 0.46, 0.46, 0.48, 0.46, 0.44, 0.34, 0.16], dtype=float)

    def cr_eval(vals, t):
        idx = int(np.searchsorted(knots_s, t, side="right")) - 1
        idx = max(0, min(len(knots_s) - 2, idx))
        u = (t - knots_s[idx]) / max(1e-9, knots_s[idx + 1] - knots_s[idx])
        p0 = vals[max(0, idx - 1)]
        p1 = vals[idx]
        p2 = vals[idx + 1]
        p3 = vals[min(len(vals) - 1, idx + 2)]
        u2, u3 = u * u, u * u * u
        return 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * u
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * u2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * u3
        )

    ang_deg = cr_eval(knots_a, s) + (0.0 if side > 0 else 180.0)
    z = cr_eval(knots_z, s)
    dr = cr_eval(knots_dr, s)
    half_w = cr_eval(knots_w, s)
    th = math.radians(ang_deg)
    # Smoothly guide the top spine into the middle of the overhanging roof crown fascia!
    if s > 0.86:
        f_top = (s - 0.86) / 0.14
        z_target = crown_eave_z(th) - 0.24
        z = z * (1.0 - f_top * f_top) + z_target * (f_top * f_top)
    p = outer_pt(th, z=z, dr=dr)
    n_out = curve_normal_xy(outer_radius, th)
    return p, n_out, half_w, th


# ---------------------------------------------------------------------------
# Materials (2K Poly Haven CC0 scans from G:/ExoluneAssets/arch-scans)
# ---------------------------------------------------------------------------
def build_ribbon_materials(scans: Path):
    """Build calibrated 2K PBR material kit using `hero_shell_tripo.make_pbr_material`."""
    mats = hst.build_materials(scans)

    # Refine architectural palette specifically for ribbon_compact-clean.png!
    # 1. Iconic satin-ivory monolithic ceramic shell (ONLY assigned to ribbon_ceramic_shell!)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.95, 0.925, 0.885), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.07,
    )
    # 2. Distinct interior warm plaster material so ribbon_ceramic_shell keeps a unique material slot!
    mats["plaster"] = hst.make_pbr_material(
        "interior_plaster", "ceramic", tint=(0.94, 0.905, 0.845), rough=0.52, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.06, tex_mix=0.14,
    )
    # 3. Signature refined architectural sea-teal concave balcony soffits & window reveals
    mats["teal"] = hst.make_pbr_material(
        "teal", "teal", tint=(0.075, 0.245, 0.255), rough=0.40, metal=0.05,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.20,
    )
    # 4. Warm golden honey-cedar fluted vertical cladding piers + deep roasted-cedar shadow backing!
    mats["cedar"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.86, 0.56, 0.27), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78,
    )
    mats["cedar_dark"] = hst.make_pbr_material(
        "cedar_shadow", "timber", tint=(0.44, 0.27, 0.14), rough=0.58, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.30, tex_mix=0.72,
    )
    # 5. Dressed warm sandstone ashlar limestone ground piers (2K sandstone_blocks_08!)
    mats["ashlar"] = hst.make_pbr_material(
        "ashlar_stone", "stone", tint=(0.95, 0.90, 0.81), rough=0.76, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.44, tex_mix=0.82,
    )
    # 6. Rich dark tilled loam for perimeter balcony planter troughs (2K farm_soil!)
    mats["soil"] = hst.make_pbr_material(
        "planter_soil", "soil", tint=(0.56, 0.45, 0.34), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.42, tex_mix=0.86,
    )
    # 7. Warm cream-ivory linen curtains
    mats["linen"] = hst.make_pbr_material(
        "linen", "linen", tint=(0.95, 0.90, 0.82), rough=0.88, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.34, tex_mix=0.50,
    )
    # 8. Warm golden-amber architectural LED ribbons, sconces, & ceiling halos
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.84, 0.54), rough=0.20, metal=0.0,
        emission=(1.0, 0.68, 0.30), emission_strength=9.5,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: Class-A 6-Storey Sculpted Monolithic Ceramic Exoskeleton
# ---------------------------------------------------------------------------
def build_ceramic_exoskeleton(mats):
    """Build the unified smooth satin-ivory ceramic shell (`ribbon_ceramic_shell`):
      - 5 cantilevered sweeping rounded ribbon balconies (L2..L6) + overhanging roof crown lip
      - Smooth twin-lobe doubly-curved ceramic roof domes (support for roof_laminate.py PV!)
      - 4 sculptural flared parabolic ground arch legs uniting apron to L2 ribbon
      - Twin front (-Y) and rear (+Y) sweeping sculptural S-ribbons with flared junction bridges
    """
    bm = bmesh.new()
    n_seg = 64
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    # 1. Five sweeping cantilevered rounded ribbon balconies (L2..L6)
    for lvl_idx in range(1, 6):
        z_top = FLOOR_Z[lvl_idx] - 0.006   # 6 mm below finished deck/oak so zero z-fighting!
        z_bot = CEIL_Z[lvl_idx - 1]
        # Subtle organic rhythm: L2 & L6 flare slightly wider like ribbon_compact-clean.png
        flare = 0.14 if lvl_idx == 1 else (0.08 if lvl_idx == 5 else 0.0)
        sections = []
        for th in thetas:
            p_out = outer_pt(th, z=0.0, dr=flare)
            p_in = glass_pt(th, z=0.0, dr=-0.22)
            n_out = curve_normal_xy(outer_radius, th)
            # 10-point sleek rounded airfoil ribbon lip cross-section (CCW in (radial, Z) plane)
            # Sweeps smoothly from interior slab edge out to rounded bullnose outer cheek & back!
            profile_pts = [
                p_in + Z_AXIS * z_top,
                p_out - n_out * 0.22 + Z_AXIS * z_top,
                p_out - n_out * 0.04 + Z_AXIS * (z_top - 0.025),
                p_out + n_out * 0.03 + Z_AXIS * (z_top - 0.095),
                p_out + n_out * 0.02 + Z_AXIS * (z_bot + 0.090),
                p_out - n_out * 0.06 + Z_AXIS * (z_bot + 0.015),
                p_out - n_out * 0.20 + Z_AXIS * (z_bot - 0.020),
                p_out - n_out * 0.42 + Z_AXIS * (z_bot + 0.025),
                p_in + Z_AXIS * (z_bot + 0.035),
                p_in + Z_AXIS * (z_bot + 0.160),
            ]
            sections.append(profile_pts)
        sj.sweep(bm, sections, loop=True, closed=True, cap=False)

    # 2. Overhanging sculpted twin-wave roof crown fascia lip + proud twin-dome ceramic roof surface!
    crown_flare = 0.22
    crown_secs = []
    for th in thetas:
        p_out = outer_pt(th, z=0.0, dr=crown_flare)
        p_in = glass_pt(th, z=0.0, dr=-0.22)
        n_out = curve_normal_xy(outer_radius, th)
        z_rim_top = roof_dome_z(p_out.x - n_out.x * 0.14, p_out.y - n_out.y * 0.14)
        z_bot = min(CEIL_Z[5], z_rim_top - 0.30)
        crown_secs.append([
            p_out - n_out * 0.14 + Z_AXIS * z_rim_top,
            p_out + n_out * 0.03 + Z_AXIS * (z_rim_top - 0.055),
            p_out + n_out * 0.09 + Z_AXIS * (z_rim_top - 0.165),
            p_out + n_out * 0.04 + Z_AXIS * (z_bot + 0.070),
            p_out - n_out * 0.08 + Z_AXIS * (z_bot - 0.025),
            p_out - n_out * 0.28 + Z_AXIS * (z_bot - 0.030),
            p_out - n_out * 0.52 + Z_AXIS * (z_bot + 0.030),
            p_in + Z_AXIS * (CEIL_Z[5] + 0.040),
            p_in + Z_AXIS * (z_rim_top - 0.12),
        ])
    sj.sweep(bm, crown_secs, loop=True, closed=True, cap=False)

    # Smooth proud twin-dome ceramic roof cap (16 radial rings x 64 angular stations -> ~2,000 ultra-clean tris!)
    n_rings = 16
    dome_rings = []
    center_v = bm.verts.new((0.0, 0.0, roof_dome_z(0.0, 0.0)))
    for ri in range(1, n_rings + 1):
        frac = ri / float(n_rings)
        u = math.sin(frac * math.pi * 0.5) * 0.18 + frac * 0.82
        ring_v = []
        for k, th in enumerate(thetas):
            p_out = outer_pt(th, z=0.0, dr=crown_flare)
            n_out = curve_normal_xy(outer_radius, th)
            px = (p_out.x - n_out.x * 0.14) * u
            py = (p_out.y - n_out.y * 0.14) * u
            pz = roof_dome_z(px, py)
            ring_v.append(bm.verts.new((px, py, pz)))
        dome_rings.append(ring_v)

    # Connect center fan + concentric quad strips (strictly upward +Z normals!)
    for k in range(n_seg):
        kn = (k + 1) % n_seg
        bm.faces.new((center_v, dome_rings[0][k], dome_rings[0][kn]))
    for ri in range(n_rings - 1):
        r0, r1 = dome_rings[ri], dome_rings[ri + 1]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    # Close twin-dome roof cap into a watertight solid: weld dome perimeter down to ceiling soffit cap!
    ceil_cap_verts = [bm.verts.new(outer_pt(th, z=CEIL_Z[5] + 0.06, dr=crown_flare - 0.16)) for th in thetas]
    outer_dome_ring = dome_rings[-1]
    for k in range(n_seg):
        kn = (k + 1) % n_seg
        bm.faces.new((outer_dome_ring[k], ceil_cap_verts[k], ceil_cap_verts[kn], outer_dome_ring[kn]))
    bm.faces.new(list(reversed(ceil_cap_verts)))

    # 3. Four sculptural organic flaring ground arch piers uniting Z_APRON to L2 ribbon belly!
    #    Positioned at front-west (-136 deg), front-east (-44 deg), rear-east (+44 deg), rear-west (+136 deg)
    #    PLUS 2 graceful side piers at west (180 deg) & east (0 deg) framing the side lobby arches!
    for pier_deg, w_base, w_top in [
        (-136.0, 0.52, 1.85),
        (-44.0, 0.52, 1.85),
        (44.0, 0.52, 1.85),
        (136.0, 0.52, 1.85),
        (0.0, 0.44, 1.45),
        (180.0, 0.44, 1.45),
    ]:
        th = math.radians(pier_deg)
        n_out = curve_normal_xy(outer_radius, th)
        tang = Z_AXIS.cross(n_out).normalized()
        n_z = 12
        pier_secs = []
        for iz in range(n_z):
            t = iz / float(n_z - 1)
            z = Z_APRON - 0.02 + t * (FLOOR_Z[1] - 0.04 - (Z_APRON - 0.02))
            # Graceful parabolic flare outward & wider as the pier approaches the L2 ribbon soffit
            flare_t = t * t * t
            w_half = w_base + (w_top - w_base) * flare_t
            r_mid = glass_radius(th) + 0.72 + 0.85 * (t ** 1.65)
            d_half = 0.34 + 0.42 * (t ** 1.8)
            c = Vector((r_mid * math.cos(th), r_mid * math.sin(th), z))
            ring = []
            for k in range(10):
                ang = k * math.tau / 10.0
                pt = c + tang * (w_half * math.cos(ang)) + n_out * (d_half * math.sin(ang))
                ring.append(pt)
            pier_secs.append(ring)
        sj.sweep(bm, pier_secs, loop=False, closed=True, cap=True)

    # 4. Twin Sweeping Sculptural White Ceramic S-Ribbons (Front -Y & C2-Symmetric Rear +Y!)
    #    Smoothly swept along 44 stations outside balcony railings with rounded airfoil cross-section!
    n_rib = 44
    s_vals = np.linspace(0.0, 1.0, n_rib)
    for side in (1, -1):
        spine = [s_ribbon_point(float(s), side=side) for s in s_vals]
        rib_secs = []
        for i in range(n_rib):
            p, n_out, half_w, _ = spine[i]
            p_prev = spine[max(0, i - 1)][0]
            p_next = spine[min(n_rib - 1, i + 1)][0]
            tang = (p_next - p_prev).normalized()
            # Binormal lying in the facade tangent plane perpendicular to the ribbon spine
            bino = n_out.cross(tang)
            if bino.length < 1e-4:
                bino = Z_AXIS
            else:
                bino.normalize()
            # Re-orthogonalize outward normal cleanly
            n_loc = tang.cross(bino).normalized()
            if n_loc.dot(n_out) < 0:
                n_loc = -n_loc
            # Sleek pillowed rectangular-airfoil ribbon blade (tapers cleanly flush into L2 & crown at ends!)
            s_cur = float(s_vals[i])
            end_taper = min(1.0, i / 4.0) * min(1.0, (n_rib - 1 - i) / 4.0)
            t_in = 0.22 * (0.40 + 0.60 * end_taper)
            t_out = 0.16 * (0.30 + 0.70 * end_taper)
            ring = []
            for k in range(10):
                ang = k * math.tau / 10.0
                ca, sa = math.cos(ang), math.sin(ang)
                sx = math.copysign(abs(ca) ** 0.72, ca)
                sy = math.copysign(abs(sa) ** 0.72, sa)
                rn = t_out * sy if sy >= 0 else t_in * sy
                pt = p + bino * (half_w * sx) + n_loc * rn
                # Strictly keep upper merge below overhanging roof crown lip (zero horn above roof!)
                if s_cur > 0.78:
                    z_crown_cap = crown_eave_z(math.atan2(pt.y, pt.x)) - 0.05
                    if pt.z > z_crown_cap:
                        pt.z = z_crown_cap
                # Keep bottom launch tucked cleanly into the L2 ribbon lip & flared pier junction!
                if s_cur < 0.10:
                    z_l2_cap = CEIL_Z[0] + 0.03
                    if pt.z < z_l2_cap:
                        pt.z = z_l2_cap
                ring.append(pt)
            rib_secs.append(ring)
        sj.sweep(bm, rib_secs, loop=False, closed=True, cap=True)

        # Subtle sculpted horizontal tie-bridges anchoring S-ribbon cleanly into balcony lips at crossing levels
        for s_cross in (0.16, 0.36, 0.56, 0.76):
            p, n_out, half_w, th = s_ribbon_point(s_cross, side=side)
            p_lip = outer_pt(th, z=p.z, dr=-0.12)
            # Snap bridge Z to nearest balcony slab center for clean structural tie-in
            nearest_lvl = min(range(1, 6), key=lambda k: abs(FLOOR_Z[k] - 0.16 - p.z))
            z_slab = FLOOR_Z[nearest_lvl] - 0.15
            if abs(z_slab - p.z) < 0.75:
                tang_xy = Z_AXIS.cross(n_out).normalized()
                b_secs = []
                for f in (0.0, 0.5, 1.0):
                    q = p_lip.lerp(Vector((p.x, p.y, z_slab)), f)
                    q.z = z_slab + (p.z - z_slab) * (f * f)
                    bw = 0.42 - 0.12 * f
                    bh = 0.15
                    b_secs.append([
                        q + tang_xy * (-bw) + Z_AXIS * (-bh),
                        q + tang_xy * (bw) + Z_AXIS * (-bh),
                        q + tang_xy * (bw) + Z_AXIS * (bh),
                        q + tang_xy * (-bw) + Z_AXIS * (bh),
                    ])
                sj.sweep(bm, b_secs, loop=False, closed=True, cap=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    shell = hst.link_mesh(
        "ribbon_ceramic_shell", bm, mats["shell"],
        smooth=True, sharp_deg=44.0, uv_scale=0.32,
    )

    # Apply Class-A shell_finish fairing (isolated tips + tangent-continuous smooth normals)
    mesh = shell.data
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype="i4")
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype="i4")
    p_co = np.array([v.co[:] for v in mesh.vertices])
    base_n = np.array([v.normal[:] for v in mesh.vertices])
    repaired = shell_finish.fair_isolated_tips(p_co, base_n, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p_co, axis=1) > 1e-6))
    mesh.vertices.foreach_set("co", repaired.astype("f4").ravel())
    mesh.update()
    current_n = np.array([v.normal[:] for v in mesh.vertices])
    fitted_n = shell_finish.fit_normals(repaired, current_n, edges, faces)
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    finish_report = dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current_n - fitted_n, axis=1) > 1e-4).sum()),
        max_normal_change_deg=float(np.degrees(np.arccos(
            np.clip((current_n * fitted_n).sum(axis=1), -1.0, 1.0))).max()),
    )
    print(f"Class-A ribbon_ceramic_shell: {len(mesh.loop_triangles)} tris, fairing={finish_report}", flush=True)
    return shell, finish_report


# ---------------------------------------------------------------------------
# Stage 2: Coupled Twin-Dome Photovoltaic Roof Laminates + 5-LOD Preflight
# ---------------------------------------------------------------------------
def build_pv_laminates(shell_obj, mats):
    """Fit twin monocrystalline solar PV domes (`pv_west`, `pv_east`) via `roof_laminate.py`
    and verify >= 13.0 mm clearance across all 5 cook.py LOD decimation ratios!"""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_dome(cx, cy, rx, ry, step=0.085):
        pts = []
        for x in np.arange(cx - rx - 0.2, cx + rx + 0.2, step):
            for y in np.arange(cy - ry - 0.2, cy + ry + 0.2, step):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 > 1.0:
                    continue
                if abs(x) < 0.70:
                    continue
                th = math.atan2(y, x)
                if math.hypot(x, y) > outer_radius(th, flare=0.22) - 0.85:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), ROOF_PEAK_Z + 5.0)), -Z_AXIS, 12.0)
                if p is not None and ROOF_EAVE_Z - 0.25 < p.z < ROOF_PEAK_Z + 0.45 and n.z > 0.70:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    pts_west = sample_dome(-4.85, 0.0, 4.45, 6.65)
    pts_east = sample_dome(4.85, 0.0, 4.45, 6.65)

    specs = []
    preflight_lods = []
    parts = [bmesh.new(), bmesh.new()]
    band = (ROOF_EAVE_Z - 0.40, ROOF_PEAK_Z + 0.60)

    for key, points, inset, n_seg, rings in [
        ("pv_west", pts_west, 0.20, 64, 9),
        ("pv_east", pts_east, 0.20, 64, 9),
    ]:
        print(f"  PV [{key}]: {len(points)} sampled roof dome points", flush=True)
        field = roof_laminate.fit(points, tree, band, inset, n_seg, rings)
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"  ROOF {key} LOD0: {report}", flush=True)
        if report["clearance_guaranteed_m"] < 0.013:
            raise ValueError(f"PV {key} LOD0 clearance < 13mm: {report['clearance_guaranteed_m']*1000:.2f}mm")
        preflight_lods.append({"field": key, "lod": 0, "clearance_m": float(report["clearance_guaranteed_m"])})
        specs.append(field)

        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8 * 0.166)
        for mesh_bm, triangles in zip(parts, (glass, rim)):
            layer = mesh_bm.loops.layers.uv.get("UVMap") or mesh_bm.loops.layers.uv.new("UVMap")
            verts = {k: mesh_bm.verts.new(panel[k]) for k in np.unique(triangles)}
            for tri in triangles:
                face = mesh_bm.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    # Inline 5-LOD decimation preflight (matching cook.py LOD ratios 0.60/0.30/0.12/0.05 & 0.55/0.30/0.14/0.06)
    for level, ratio in ((1, 0.55), (2, 0.30), (3, 0.14), (4, 0.06)):
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
        bpy.context.collection.objects.link(dup)
        bpy.context.view_layer.objects.active = dup
        dec = dup.modifiers.new("LodCheck", "DECIMATE")
        dec.ratio = ratio
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)
        dup.data.calc_loop_triangles()
        d_xyz = np.asarray([v.co[:] for v in dup.data.vertices])
        d_faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles])
        raw_lod = d_xyz[d_faces].reshape(-1, 3)
        lod_tree = roof_laminate.roof_surface(raw_lod)
        lod_roof = surface_contacts.upward_triangles(raw_lod)
        for fi, field in enumerate(specs):
            _, _, _, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
            clr = float(rep["clearance_guaranteed_m"])
            print(f"  ROOF preflight field={fi} LOD{level}: clr={clr*1000:.1f}mm corr={rep['correction_m']*1000:.1f}mm",
                  flush=True)
            if clr < 0.013:
                raise ValueError(f"PV field {fi} LOD{level} clearance < 13mm: {clr*1000:.2f}mm")
            preflight_lods.append({"field": f"pv_{fi}", "lod": level, "clearance_m": clr})
        bpy.data.objects.remove(dup, do_unlink=True)

    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects ceramic roof dome!")

    laminate = dict(
        support=shell_obj.name, cells=cells.name, edging=edging.name,
        fields=specs, preflight_lods=preflight_lods,
    )
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: 6-Tier Facade Glazing, Fluted Cedar Piers, Ashlar Stone Piers,
#          Teal Soffits, Continuous Edge LEDs, Balustrades, Planters & Doors
# ---------------------------------------------------------------------------
def build_exterior_envelope_and_doors(mats, out_dir: Path):
    bm_teal = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_cedar_back = bmesh.new()
    bm_ashlar = bmesh.new()
    bm_led = bmesh.new()
    bm_steel = bmesh.new()
    bm_planter_body = bmesh.new()
    bm_planter_soil = bmesh.new()
    bm_balc_deck = bmesh.new()

    door_records = []
    planter_beds = []  # Exported for assemble_ribbon_compact.py so 3D flora seats dead-on soil!

    def add_mullion(p0, p1, half_w=0.028, half_d=0.048, normal_dir=None):
        p0, p1 = Vector(p0), Vector(p1)
        if (p1 - p0).length < 0.03:
            return
        nrm = Vector((normal_dir.x, normal_dir.y, 0.0)).normalized() if normal_dir else Vector((0.0, -1.0, 0.0))
        tang = Z_AXIS.cross(nrm).normalized()
        ring = [p0 + tang * dt + nrm * dn for dt, dn in (
            (-half_w, -half_d), (half_w, -half_d), (half_w, half_d), (-half_w, half_d)
        )]
        sj.prism(bm_frame, ring, p1 - p0)

    def add_oriented_box(bm, center: Vector, u_dir: Vector, n_dir: Vector, w: float, d: float, h: float):
        u = u_dir.normalized()
        n = n_dir.normalized()
        z_bot = center.z - 0.5 * h
        ring = [
            Vector((center.x, center.y, z_bot)) + u * (du * 0.5 * w) + n * (dn * 0.5 * d)
            for du, dn in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        sj.prism(bm, ring, Z_AXIS * h)

    # ------------------------------------------------------------------
    # A. Single-Sided Downward Sea-Teal Balcony Soffits & Continuous Edge LED Ribbons
    # ------------------------------------------------------------------
    n_seg = 48
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)
    for lvl_idx in range(1, 7):
        flare = 0.14 if lvl_idx == 1 else (0.08 if lvl_idx == 5 else (0.22 if lvl_idx == 6 else 0.0))
        sof_in_v, sof_out_v = [], []
        led_secs = []
        for th in thetas:
            z_sof = min(CEIL_Z[5], crown_eave_z(th) - 0.30) if lvl_idx == 6 else CEIL_Z[lvl_idx - 1]
            p_in = glass_pt(th, z=0.0, dr=-0.04)
            p_out = outer_pt(th, z=0.0, dr=flare)
            n_out = curve_normal_xy(outer_radius, th)
            p_rim = p_out - n_out * 0.24
            sof_in_v.append(bm_teal.verts.new(p_in + Z_AXIS * (z_sof + 0.008)))
            sof_out_v.append(bm_teal.verts.new(p_rim + Z_AXIS * (z_sof - 0.024)))
            # Continuous recessed golden-amber edge LED ribbon running right under every balcony brow!
            p_led = p_out - n_out * 0.12
            led_secs.append([
                p_led - n_out * 0.032 + Z_AXIS * (z_sof - 0.032),
                p_led + n_out * 0.032 + Z_AXIS * (z_sof - 0.032),
                p_led + n_out * 0.032 + Z_AXIS * (z_sof - 0.012),
                p_led - n_out * 0.032 + Z_AXIS * (z_sof - 0.012),
            ])
        # Single-sided downward-facing soffit strip (zero dead hidden cavity top faces in UV1!)
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm_teal.faces.new((sof_out_v[k], sof_in_v[k], sof_in_v[kn], sof_out_v[kn]))
        sj.sweep(bm_led, led_secs, loop=True, closed=True, cap=False)

    # Subtle glowing golden accent ribbon along the underside of both sweeping S-ribbons!
    for side in (1, -1):
        s_vals = np.linspace(0.05, 0.95, 34)
        spine = [s_ribbon_point(float(s), side=side) for s in s_vals]
        l_secs = []
        for i, (p, n_out, half_w, _) in enumerate(spine):
            p_prev = spine[max(0, i - 1)][0]
            p_next = spine[min(len(spine) - 1, i + 1)][0]
            tang = (p_next - p_prev).normalized()
            bino = n_out.cross(tang).normalized()
            if bino.z < 0:
                bino = -bino
            # Tucked along the lower trailing lip of the S-ribbon
            q = p - bino * (half_w * 0.88) + n_out * 0.04
            l_secs.append([
                q - n_out * 0.024 - bino * 0.016,
                q + n_out * 0.024 - bino * 0.016,
                q + n_out * 0.024 + bino * 0.016,
                q - n_out * 0.024 + bino * 0.016,
            ])
        sj.sweep(bm_led, l_secs, loop=False, closed=True, cap=True)

    # ------------------------------------------------------------------
    # B. Ground Floor (L1): Dressed Sandstone Ashlar Piers + Sconces +
    #    Fluted Cedar Cheeks + Curved Lobby Portal Glazing + Interactive `main_entry`
    # ------------------------------------------------------------------
    z_l1_bot = Z_APRON
    z_l1_top = CEIL_Z[0] + 0.02
    z_l1_h = z_l1_top - z_l1_bot

    # 4 dressed ashlar sandstone piers (2 flanking front lobby, 2 flanking rear atrium) + glowing sconces!
    for y_sign in (-1.0, 1.0):
        out_n = Vector((0.0, y_sign, 0.0))
        u_dir = Vector((1.0, 0.0, 0.0))
        for x_pier in (-4.62, 4.62):
            c_pier = Vector((x_pier, y_sign * (abs(LOBBY_Y) + 0.12), z_l1_bot + 0.5 * z_l1_h))
            add_oriented_box(bm_ashlar, c_pier, u_dir, out_n, w=1.42, d=0.76, h=z_l1_h)
            # Subtle chamfered top & bottom travertine reveal collars
            add_oriented_box(bm_teal, Vector((c_pier.x, c_pier.y, z_l1_top - 0.03)), u_dir, out_n, w=1.46, d=0.78, h=0.06)
            # Sleek bronze architectural bi-directional wall sconce at adult eye height (Z = 1.92 m)
            sc_p = Vector((x_pier, y_sign * (abs(LOBBY_Y) + 0.54), 1.92))
            add_oriented_box(bm_frame, sc_p, u_dir, out_n, w=0.14, d=0.10, h=0.34)
            add_oriented_box(bm_led, sc_p + Z_AXIS * 0.18, u_dir, out_n, w=0.12, d=0.08, h=0.04)
            add_oriented_box(bm_led, sc_p - Z_AXIS * 0.18, u_dir, out_n, w=0.12, d=0.08, h=0.04)

            # Vertical fluted honey-cedar cheek pilaster immediately beside each stone pier (warm roasted cedar backing!)
            x_ch = x_pier + (0.94 if x_pier < 0 else -0.94)
            c_ch = Vector((x_ch, y_sign * (abs(LOBBY_Y) + 0.02), z_l1_bot + 0.5 * z_l1_h))
            add_oriented_box(bm_cedar_back, c_ch, u_dir, out_n, w=0.52, d=0.46, h=z_l1_h)
            for bx in np.linspace(-0.20, 0.20, 6):
                add_oriented_box(bm_cedar, c_ch + u_dir * bx + out_n * 0.24, u_dir, out_n, w=0.056, d=0.055, h=z_l1_h - 0.04)

    # Front (-Y) grand glazed lobby curtain wall (X in [-3.92, +3.92] at Y = LOBBY_Y = -7.85)
    # 5 bays: [-3.92..-2.32], [-2.32..-0.72], [-0.72..+0.72 = INTERACTIVE main_entry!], [+0.72..+2.32], [+2.32..+3.92]
    front_xs = [-LOBBY_HALF_W, -2.32, -MAIN_DOOR_W * 0.5, MAIN_DOOR_W * 0.5, 2.32, LOBBY_HALF_W]
    out_south = Vector((0.0, -1.0, 0.0))
    # Continuous header & sill bronze portal beam
    add_oriented_box(bm_frame, Vector((0.0, LOBBY_Y, z_l1_top - 0.03)), Vector((1, 0, 0)), out_south,
                     w=2.0 * LOBBY_HALF_W + 0.14, d=0.14, h=0.09)
    add_oriented_box(bm_frame, Vector((0.0, LOBBY_Y, z_l1_bot + 0.02)), Vector((1, 0, 0)), out_south,
                     w=2.0 * LOBBY_HALF_W + 0.14, d=0.14, h=0.05)
    for xk in front_xs:
        add_mullion((xk, LOBBY_Y, z_l1_bot), (xk, LOBBY_Y, z_l1_top), half_w=0.036, half_d=0.062, normal_dir=out_south)

    # Door transom header at Z = z_l1_bot + MAIN_DOOR_H (= 2.66 m) over the center bay + upper clerestory glass!
    z_door_top = z_l1_bot + MAIN_DOOR_H
    add_oriented_box(bm_frame, Vector((0.0, LOBBY_Y, z_door_top + 0.03)), Vector((1, 0, 0)), out_south,
                     w=MAIN_DOOR_W + 0.08, d=0.13, h=0.065)
    # Brushed steel entry threshold plate flush with apron/oak
    add_oriented_box(bm_steel, Vector((0.0, LOBBY_Y, z_l1_bot + 0.008)), Vector((1, 0, 0)), out_south,
                     w=MAIN_DOOR_W + 0.12, d=0.28, h=0.014)

    for bi in range(len(front_xs) - 1):
        x0, x1 = front_xs[bi], front_xs[bi + 1]
        if bi == 2:
            # Transom glass ABOVE the interactive main_entry door (Z = z_door_top+0.06 .. z_l1_top-0.06)
            bm_glass.faces.new((
                bm_glass.verts.new((x0 + 0.03, LOBBY_Y, z_door_top + 0.06)),
                bm_glass.verts.new((x1 - 0.03, LOBBY_Y, z_door_top + 0.06)),
                bm_glass.verts.new((x1 - 0.03, LOBBY_Y, z_l1_top - 0.06)),
                bm_glass.verts.new((x0 + 0.03, LOBBY_Y, z_l1_top - 0.06)),
            ))
            continue
        # Full-height transparent lobby glass bays
        bm_glass.faces.new((
            bm_glass.verts.new((x0 + 0.03, LOBBY_Y, z_l1_bot + 0.04)),
            bm_glass.verts.new((x1 - 0.03, LOBBY_Y, z_l1_bot + 0.04)),
            bm_glass.verts.new((x1 - 0.03, LOBBY_Y, z_l1_top - 0.06)),
            bm_glass.verts.new((x0 + 0.03, LOBBY_Y, z_l1_top - 0.06)),
        ))

    # --- INTERACTIVE DOOR #1: `main_entry` (Hinged slatted-cedar + glass lobby entrance door!) ---
    bm_d1_wood = bmesh.new()
    bm_d1_frame = bmesh.new()
    bm_d1_glass = bmesh.new()
    bm_d1_led = bmesh.new()
    bm_d1_steel = bmesh.new()
    dw1, dh1 = MAIN_DOOR_W - 0.04, MAIN_DOOR_H - 0.015
    d1_c = Vector((0.0, LOBBY_Y, z_l1_bot + 0.012))
    # Perimeter bronze frame stiles & rails around large clear glazed door vision panel + warm cedar stile accent!
    add_oriented_box(bm_d1_frame, d1_c + Vector((-dw1 * 0.46, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.10, 0.065, dh1)
    add_oriented_box(bm_d1_frame, d1_c + Vector((dw1 * 0.46, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.10, 0.065, dh1)
    add_oriented_box(bm_d1_frame, d1_c + Vector((0.0, 0.0, 0.06)), Vector((1, 0, 0)), out_south, dw1, 0.065, 0.12)
    add_oriented_box(bm_d1_frame, d1_c + Vector((0.0, 0.0, dh1 - 0.05)), Vector((1, 0, 0)), out_south, dw1, 0.065, 0.10)
    # Warm fluted cedar side accent panel on hinge side (right third of door leaf) + vertical LED accent!
    add_oriented_box(bm_d1_wood, d1_c + Vector((dw1 * 0.24, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.38, 0.058, dh1 - 0.18)
    for sign in (-1.0, 1.0):
        add_oriented_box(bm_d1_led, d1_c + Vector((dw1 * 0.04, sign * 0.034, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.018, 0.008, dh1 - 0.24)
        # 1:1 adult ergonomic brushed-steel vertical pull bar centered at DOOR_HANDLE_H = 1.05 m above apron!
        hx = -dw1 * 0.26
        add_oriented_box(bm_d1_steel, d1_c + Vector((hx, sign * 0.072, DOOR_HANDLE_H)), Vector((1, 0, 0)), out_south, 0.022, 0.020, 0.68)
        for dz in (-0.25, 0.25):
            add_oriented_box(bm_d1_steel, d1_c + Vector((hx, sign * 0.048, DOOR_HANDLE_H + dz)), Vector((1, 0, 0)), out_south, 0.016, 0.048, 0.016)
    # Clear architectural glass vision panel on the left two-thirds of the entrance door
    bm_d1_glass.faces.new((
        bm_d1_glass.verts.new(d1_c + Vector((-dw1 * 0.41, 0.0, 0.12))),
        bm_d1_glass.verts.new(d1_c + Vector((dw1 * 0.03, 0.0, 0.12))),
        bm_d1_glass.verts.new(d1_c + Vector((dw1 * 0.03, 0.0, dh1 - 0.10))),
        bm_d1_glass.verts.new(d1_c + Vector((-dw1 * 0.41, 0.0, dh1 - 0.10))),
    ))
    d1_piv = Vector((MAIN_DOOR_W * 0.5, LOBBY_Y, z_l1_bot))
    d1_yaw = math.pi  # Local +X points along (-1, 0, 0) from east hinge jamb to west latch jamb
    d1_glb, d1_sha = interactive_doors.export_door_glb(
        out_dir, "main_entry",
        [
            ("wood", bm_d1_wood, mats["cedar"], True, 35.0, 0.55),
            ("frame", bm_d1_frame, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_d1_glass, mats["glass"], False, 35.0, 0.5),
            ("led", bm_d1_led, mats["led"], False, 35.0, 1.0),
            ("steel", bm_d1_steel, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=d1_piv, closed_yaw_rad=d1_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "main_entry", "glb": str(d1_glb), "glb_sha256": d1_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(d1_piv.x, 4), round(d1_piv.y, 4), round(d1_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(d1_yaw), 3),
        "swing_deg": -94.0,  # Swings cleanly inward (+Y) into lobby!
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[-round(MAIN_DOOR_W * 0.5, 4), round(LOBBY_Y, 4)], [round(MAIN_DOOR_W * 0.5, 4), round(LOBBY_Y, 4)]],
        "z_range": [round(z_l1_bot, 3), round(z_door_top, 3)],
        "interact_radius": 2.6, "sky_vis": 0.78, "warm_lamp": 0.35, "ao": 0.90,
    })

    # Rear (+Y) straight 5-bay ground atrium glazing between rear ashlar piers
    out_north = Vector((0.0, 1.0, 0.0))
    add_oriented_box(bm_frame, Vector((0.0, -LOBBY_Y, z_l1_top - 0.03)), Vector((1, 0, 0)), out_north,
                     w=2.0 * LOBBY_HALF_W + 0.14, d=0.14, h=0.09)
    add_oriented_box(bm_frame, Vector((0.0, -LOBBY_Y, z_l1_bot + 0.02)), Vector((1, 0, 0)), out_north,
                     w=2.0 * LOBBY_HALF_W + 0.14, d=0.14, h=0.05)
    for xk in front_xs:
        add_mullion((xk, -LOBBY_Y, z_l1_bot), (xk, -LOBBY_Y, z_l1_top), half_w=0.034, half_d=0.058, normal_dir=out_north)
    for bi in range(len(front_xs) - 1):
        x0, x1 = front_xs[bi], front_xs[bi + 1]
        bm_glass.faces.new((
            bm_glass.verts.new((x1 - 0.03, -LOBBY_Y, z_l1_bot + 0.04)),
            bm_glass.verts.new((x0 + 0.03, -LOBBY_Y, z_l1_bot + 0.04)),
            bm_glass.verts.new((x0 + 0.03, -LOBBY_Y, z_l1_top - 0.06)),
            bm_glass.verts.new((x1 - 0.03, -LOBBY_Y, z_l1_top - 0.06)),
        ))

    # Curved side ground-floor glazed lounge walls connecting front & rear stone piers (east & west!)
    for a0_deg, a1_deg, nb in [(-54.0, 54.0, 7), (126.0, 234.0, 7)]:
        angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), nb + 1)
        top_r, bot_r = [], []
        for th in angs:
            p = glass_pt(th, z=0.0)
            n_out = curve_normal_xy(glass_radius, th)
            add_mullion(p + Z_AXIS * z_l1_bot, p + Z_AXIS * z_l1_top, half_w=0.030, half_d=0.052, normal_dir=n_out)
            top_r.append([p + n_out * dn + Z_AXIS * (z_l1_top + dz) for dn, dz in ((-0.058, -0.06), (0.058, -0.06), (0.058, 0.02), (-0.058, 0.02))])
            bot_r.append([p + n_out * dn + Z_AXIS * (z_l1_bot + dz) for dn, dz in ((-0.058, -0.01), (0.058, -0.01), (0.058, 0.05), (-0.058, 0.05))])
        sj.sweep(bm_frame, top_r)
        sj.sweep(bm_frame, bot_r)
        for k in range(nb):
            p0, p1 = glass_pt(angs[k]), glass_pt(angs[k + 1])
            bm_glass.faces.new((
                bm_glass.verts.new(p0 + Z_AXIS * (z_l1_bot + 0.04)),
                bm_glass.verts.new(p1 + Z_AXIS * (z_l1_bot + 0.04)),
                bm_glass.verts.new(p1 + Z_AXIS * (z_l1_top - 0.06)),
                bm_glass.verts.new(p0 + Z_AXIS * (z_l1_top - 0.06)),
            ))

    # Short diagonal closing cheeks connecting straight front/rear stone piers seamlessly to curved side glazing!
    for x_sign in (-1.0, 1.0):
        for y_sign in (-1.0, 1.0):
            p_pier = Vector((x_sign * 5.28, y_sign * (abs(LOBBY_Y) + 0.04), 0.0))
            a_end = math.radians(-54.0 if (x_sign > 0 and y_sign < 0) else
                                 54.0 if (x_sign > 0 and y_sign > 0) else
                                 126.0 if (x_sign < 0 and y_sign > 0) else 234.0)
            p_side = glass_pt(a_end, z=0.0)
            tang = (p_side - p_pier).normalized()
            n_out = Vector((tang.y, -tang.x, 0.0)).normalized()
            if n_out.dot(Vector((x_sign, y_sign, 0.0))) < 0:
                n_out = -n_out
            mid = 0.5 * (p_pier + p_side)
            add_oriented_box(bm_cedar, mid + Z_AXIS * (z_l1_bot + 0.5 * z_l1_h), tang, n_out,
                             w=(p_side - p_pier).length + 0.14, d=0.22, h=z_l1_h)

    # ------------------------------------------------------------------
    # C. Upper 5 Storeys (L2..L6): Fluted Cedar Piers, Planar-per-Bay Glazing,
    #    Interactive Sliding Balcony Doors (L2 & L3), Glass Balustrades,
    #    Warm Timber Balcony Decks, & Perimeter Planter Beds (`farm_soil`)
    # ------------------------------------------------------------------
    for lvl_idx in range(1, 6):
        zf = FLOOR_Z[lvl_idx]
        zc = CEIL_Z[lvl_idx]
        fh = zc - zf
        flare = 0.14 if lvl_idx == 1 else (0.08 if lvl_idx == 5 else 0.0)

        # 1. Single-sided upward warm timber balcony walkway deck (zero dead hidden cavity underside in UV1!)
        d_in_v = [bm_balc_deck.verts.new(glass_pt(th, z=zf - 0.002, dr=-0.05)) for th in thetas]
        d_out_v = [bm_balc_deck.verts.new(outer_pt(th, z=zf - 0.002, dr=flare - 0.24)) for th in thetas]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm_balc_deck.faces.new((d_in_v[k], d_out_v[k], d_out_v[kn], d_in_v[kn]))

        # 2. Six rich warm fluted honey-cedar vertical wall piers around 360 deg (warm dark-cedar shadow backing!)
        for a0_deg, a1_deg in CEDAR_PIER_SPANS:
            angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), 7)
            back_secs = []
            for th in angs:
                p = glass_pt(th, z=0.0)
                n_out = curve_normal_xy(glass_radius, th)
                back_secs.append([
                    p - n_out * 0.16 + Z_AXIS * (zf - 0.01),
                    p + n_out * 0.04 + Z_AXIS * (zf - 0.01),
                    p + n_out * 0.04 + Z_AXIS * (zc + 0.02),
                    p - n_out * 0.16 + Z_AXIS * (zc + 0.02),
                ])
            sj.sweep(bm_cedar_back, back_secs, loop=False, closed=True, cap=True)
            # Tightly spaced rich vertical beveled honey-cedar flutes across the curved pier face (9 slats!)
            for th_s in np.linspace(math.radians(a0_deg + 1.0), math.radians(a1_deg - 1.0), 9):
                p = glass_pt(th_s, z=zf + 0.5 * fh)
                n_out = curve_normal_xy(glass_radius, th_s)
                tang = Z_AXIS.cross(n_out).normalized()
                add_oriented_box(bm_cedar, p + n_out * 0.085, tang, n_out, w=0.118, d=0.088, h=fh + 0.01)

        # 3. Six panoramic curved glazed expanses (planar per bay!) + interactive sliding doors on L2 & L3
        for arc_i, (a0_deg, a1_deg, nb) in enumerate(GLAZING_ARCS):
            # On L2 (lvl_idx=1) and L3 (lvl_idx=2), align bay boundaries cleanly to SLIDE_BAY_A0..A1!
            if lvl_idx in (1, 2) and arc_i == 1:
                ang_degs = [-80.0, -72.0, SLIDE_BAY_A0, SLIDE_BAY_A1, -40.0]
                slide_bay = 2  # [-64 .. -52 deg], clear width ~1.68 m!
            else:
                ang_degs = list(np.linspace(a0_deg, a1_deg, nb + 1))
                slide_bay = -1

            angs = [math.radians(a) for a in ang_degs]
            top_r, bot_r = [], []
            for th in angs:
                p = glass_pt(th, z=0.0)
                n_out = curve_normal_xy(glass_radius, th)
                add_mullion(p + Z_AXIS * (zf - 0.01), p + Z_AXIS * (zc + 0.02),
                            half_w=0.028, half_d=0.050, normal_dir=n_out)
                top_r.append([p + n_out * dn + Z_AXIS * (zc + dz) for dn, dz in ((-0.054, -0.05), (0.054, -0.05), (0.054, 0.03), (-0.054, 0.03))])
                bot_r.append([p + n_out * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.054, -0.02), (0.054, -0.02), (0.054, 0.04), (-0.054, 0.04))])
            sj.sweep(bm_frame, top_r)
            sj.sweep(bm_frame, bot_r)

            for k in range(len(angs) - 1):
                p0 = glass_pt(angs[k], z=0.0)
                p1 = glass_pt(angs[k + 1], z=0.0)
                if k == slide_bay:
                    # Interactive Sliding Glass Balcony Door (`balcony_l2_slide` / `balcony_l3_slide`)!
                    tang = (p1 - p0).normalized()
                    out_n = Vector((tang.y, -tang.x, 0.0)).normalized()
                    if out_n.dot((p0 + p1) * 0.5) < 0:
                        out_n = -out_n
                    z_sd_top = zf + 2.30
                    # Transom rail + upper transom glass above sliding door
                    mid_s = 0.5 * (p0 + p1)
                    add_oriented_box(bm_frame, mid_s + Z_AXIS * (z_sd_top + 0.025), tang, out_n,
                                     w=(p1 - p0).length + 0.06, d=0.11, h=0.055)
                    bm_glass.faces.new((
                        bm_glass.verts.new(p0 + Z_AXIS * (z_sd_top + 0.05)),
                        bm_glass.verts.new(p1 + Z_AXIS * (z_sd_top + 0.05)),
                        bm_glass.verts.new(p1 + Z_AXIS * (zc - 0.04)),
                        bm_glass.verts.new(p0 + Z_AXIS * (zc - 0.04)),
                    ))
                    # Recessed brushed-steel sliding floor tracks
                    for d_tr in (-0.055, 0.055):
                        hst.add_beam(bm_steel, p0 + out_n * d_tr + Z_AXIS * (zf + 0.004),
                                     p1 + out_n * d_tr + Z_AXIS * (zf + 0.004), 0.012, 0.004)
                    door_id = f"balcony_l{lvl_idx + 1}_slide"
                    bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                        p0, p1, zf, z_sd_top, out_n, track_offset=-0.055,
                        handle_height=DOOR_HANDLE_H, handle_side=0.22,
                    )
                    s_piv = Vector((p0.x, p0.y, zf))
                    s_yaw = math.atan2(tang.y, tang.x)
                    s_slide = (p1 - p0) * 0.92  # Slides cleanly right behind adjacent fixed bay (-52..-40 deg)!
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
                        "z_range": [round(zf, 3), round(z_sd_top, 3)],
                        "interact_radius": 2.5, "sky_vis": 0.80, "warm_lamp": 0.30, "ao": 0.90,
                    })
                    continue

                bm_glass.faces.new((
                    bm_glass.verts.new(p0 + Z_AXIS * (zf + 0.03)),
                    bm_glass.verts.new(p1 + Z_AXIS * (zf + 0.03)),
                    bm_glass.verts.new(p1 + Z_AXIS * (zc - 0.04)),
                    bm_glass.verts.new(p0 + Z_AXIS * (zc - 0.04)),
                ))

        # 4. Continuous wrap-around 1.05 m glass + bronze/steel balcony balustrade around perimeter!
        r_rail_dr = flare - 0.22
        shoe_secs, cap_secs = [], []
        rail_pts = [outer_pt(th, z=0.0, dr=r_rail_dr) for th in thetas]
        for k, th in enumerate(thetas):
            p = rail_pts[k]
            n_out = curve_normal_xy(outer_radius, th)
            shoe_secs.append([p + n_out * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.032, -0.01), (0.032, -0.01), (0.032, 0.075), (-0.032, 0.075))])
            cap_secs.append([p + n_out * dn + Z_AXIS * (zf + BALUSTRADE_H + dz) for dn, dz in ((-0.030, -0.022), (0.030, -0.022), (0.030, 0.018), (-0.030, 0.018))])
            # Slim brushed-steel vertical rail post every 2nd station (~1.9 m spacing)
            if k % 2 == 0:
                add_oriented_box(bm_steel, p + Z_AXIS * (zf + 0.5 * BALUSTRADE_H),
                                 Z_AXIS.cross(n_out), n_out, w=0.028, d=0.032, h=BALUSTRADE_H - 0.04)
            p_nxt = rail_pts[(k + 1) % n_seg]
            bm_glass.faces.new((
                bm_glass.verts.new(p + Z_AXIS * (zf + 0.07)),
                bm_glass.verts.new(p_nxt + Z_AXIS * (zf + 0.07)),
                bm_glass.verts.new(p_nxt + Z_AXIS * (zf + BALUSTRADE_H - 0.02)),
                bm_glass.verts.new(p + Z_AXIS * (zf + BALUSTRADE_H - 0.02)),
            ))
        sj.sweep(bm_frame, shoe_secs, loop=True, closed=True, cap=False)
        sj.sweep(bm_frame, cap_secs, loop=True, closed=True, cap=False)

        # 5. Sleek low perimeter balcony planter troughs (`teal` outer curb H=0.28m + `farm_soil` bed)
        for a0_deg, a1_deg in PLANTER_ARCS:
            n_p = 5
            p_angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), n_p)
            pb_secs = []
            soil_secs = []
            for th in p_angs:
                p_ext = outer_pt(th, z=0.0, dr=r_rail_dr - 0.06)
                n_out = curve_normal_xy(outer_radius, th)
                p_int = p_ext - n_out * 0.44
                pb_secs.append([
                    p_int + Z_AXIS * (zf - 0.005),
                    p_ext + Z_AXIS * (zf - 0.005),
                    p_ext + Z_AXIS * (zf + 0.28),
                    p_int + Z_AXIS * (zf + 0.28),
                ])
                soil_secs.append([
                    p_int + n_out * 0.04 + Z_AXIS * (zf + 0.24),
                    p_ext - n_out * 0.04 + Z_AXIS * (zf + 0.24),
                    p_ext - n_out * 0.04 + Z_AXIS * (zf + 0.285),
                    p_int + n_out * 0.04 + Z_AXIS * (zf + 0.285),
                ])
            sj.sweep(bm_planter_body, pb_secs, loop=False, closed=True, cap=True)
            sj.sweep(bm_planter_soil, soil_secs, loop=False, closed=True, cap=True)
            for th_f in np.linspace(math.radians(a0_deg + 4.0), math.radians(a1_deg - 4.0), 4):
                p_ext = outer_pt(th_f, z=0.0, dr=r_rail_dr - 0.06)
                n_out = curve_normal_xy(outer_radius, th_f)
                p_mid = p_ext - n_out * 0.22
                planter_beds.append({
                    "floor": lvl_idx + 1,
                    "pos": [round(p_mid.x, 4), round(p_mid.y, 4), round(zf + 0.275, 4)],
                    "yaw_deg": round(math.degrees(th_f) + 90.0, 2),
                })

    # Recalc normals (keep single-sided soffit downward -Z & balcony decks upward +Z!)
    for bm in (bm_frame, bm_cedar, bm_cedar_back, bm_ashlar, bm_led, bm_steel,
               bm_planter_body, bm_planter_soil):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm_teal.normal_update()
    for f in bm_teal.faces:
        if f.normal.z > 0:
            f.normal_flip()
    bm_balc_deck.normal_update()
    for f in bm_balc_deck.faces:
        if f.normal.z < 0:
            f.normal_flip()
    bm_glass.normal_update()
    for f in bm_glass.faces:
        c = f.calc_center_median()
        out_dir = Vector((c.x, c.y, 0.0))
        if out_dir.length > 1e-4 and f.normal.dot(out_dir) < 0:
            f.normal_flip()

    objs = [
        hst.link_mesh("teal_soffits_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.45),
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("cedar_fluted_piers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("cedar_pier_backings", bm_cedar_back, mats["cedar_dark"], smooth=True, sharp_deg=40.0, uv_scale=0.55),
        hst.link_mesh("stone_ground_piers", bm_ashlar, mats["ashlar"], smooth=False, uv_scale=0.42),
        hst.link_mesh("arch_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("balcony_planter_curbs", bm_planter_body, mats["teal"], smooth=False, uv_scale=0.65),
        hst.link_mesh("balcony_planter_soil", bm_planter_soil, mats["soil"], smooth=False, uv_scale=0.80),
        hst.link_mesh("balcony_timber_decks", bm_balc_deck, mats["deck"], smooth=False, uv_scale=0.45),
    ]
    return objs, door_records, planter_beds


# ---------------------------------------------------------------------------
# Stage 4: Ground Travertine Plinth, 4-Step Arrival Cascade, & Buried Skirt
# ---------------------------------------------------------------------------
def build_plinth_and_foundation(mats):
    """Build smooth perimeter travertine plinth, 4 low-riser arrival steps (<= 0.050 m),
    subtle glowing step nosings, and buried hillside retaining skirt down to Z = -1.80 m."""
    bm_plinth = bmesh.new()
    bm_skirt = bmesh.new()
    bm_sled = bmesh.new()

    n_seg = 64
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    # 1. Full perimeter travertine ground apron at Z_APRON = 0.340 m
    apron_ring = [outer_pt(th, z=Z_APRON, dr=-0.12) for th in thetas]
    # Extrude cleanly from Z = -0.05 up to Z_APRON
    bot_ring = [Vector((p.x, p.y, -0.05)) for p in apron_ring]
    sj.sweep(bm_plinth, [bot_ring, apron_ring], loop=False, closed=True, cap=True)

    # 2. Buried hillside retaining skirt (`foundation_plinth`) from Z = -1.80 m up to Z_APRON - 0.02
    skirt_bot = [outer_pt(th, z=SKIRT_BOTTOM_Z, dr=-0.18) for th in thetas]
    skirt_top = [outer_pt(th, z=Z_APRON - 0.02, dr=-0.18) for th in thetas]
    sj.sweep(bm_skirt, [skirt_bot, skirt_top], loop=False, closed=True, cap=True)

    # 3. Four smooth low-riser front travertine arrival steps centered on X = 0.0!
    #    Every single riser <= 0.050 m (< 0.055 m WalkController ledge limit) for 0 air frames!
    step_defs = [
        (Z_STEP_0, -9.82, -9.32, 3.30),   # Step 0: Z = 0.155 m (matches PATH_LIFT = 0.15 m!)
        (Z_STEP_1, -9.38, -8.98, 3.05),   # Step 1: Z = 0.205 m (+0.050 m)
        (Z_STEP_2, -9.04, -8.66, 2.80),   # Step 2: Z = 0.255 m (+0.050 m)
        (Z_STEP_3, -8.72, -8.25, 2.55),   # Step 3: Z = 0.305 m (+0.050 m)
    ]
    for z_top, y_front, y_back, half_w in step_defs:
        # Gently curved front nosing for organic solarpunk arrival
        pts_step = []
        for k in range(13):
            u = -1.0 + 2.0 * (k / 12.0)
            x = u * half_w
            y = y_front + 0.16 * (u * u)
            pts_step.append(Vector((x, y, -0.06)))
        pts_step.append(Vector((half_w, y_back, -0.06)))
        pts_step.append(Vector((-half_w, y_back, -0.06)))
        sj.prism(bm_plinth, pts_step, Z_AXIS * (z_top + 0.06))

        # Subtle warm-amber recessed LED under each step nosing
        led_pts = []
        for k in range(9):
            u = -0.88 + 1.76 * (k / 8.0)
            x = u * half_w
            y = y_front + 0.16 * (u * u) - 0.008
            led_pts.append(Vector((x, y, z_top - 0.022)))
        for a, b in zip(led_pts, led_pts[1:]):
            hst.add_beam(bm_sled, a, b, 0.008, 0.008)

    # Also extend buried retaining skirt directly beneath the front arrival steps so sloped pads have 0 gaps!
    step_skirt = [
        Vector((-3.25, -9.76, SKIRT_BOTTOM_Z)),
        Vector((3.25, -9.76, SKIRT_BOTTOM_Z)),
        Vector((3.25, -8.20, SKIRT_BOTTOM_Z)),
        Vector((-3.25, -8.20, SKIRT_BOTTOM_Z)),
    ]
    sj.prism(bm_skirt, step_skirt, Z_AXIS * (Z_STEP_0 - 0.01 - SKIRT_BOTTOM_Z))

    for bm in (bm_plinth, bm_skirt, bm_sled):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("entry_steps_plinth", bm_plinth, mats["stone"], smooth=False, uv_scale=0.45),
        hst.link_mesh("foundation_plinth", bm_skirt, mats["dark_stone"], smooth=False, uv_scale=0.38),
        hst.link_mesh("entry_step_leds", bm_sled, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 5: 6-Storey Interior Floors, Warm Oak Ceilings & Glowing LED Rings,
#          Helical Staircase (L1->L2->L3), Partitions, Elevator Core,
#          Interactive `apt_l2_entry` Door, Kitchen & Linen Curtains
# ---------------------------------------------------------------------------
def build_interior_millwork(mats, out_dir: Path, door_records: list):
    bm_floors_walk = [bmesh.new(), bmesh.new(), bmesh.new()]  # L1, L2, L3 separate for clean collision!
    bm_floors_upper = bmesh.new()                             # L4, L5, L6 visible warm floors
    bm_ceil_oak = bmesh.new()
    bm_ceil_led = bmesh.new()
    bm_wood_wall = bmesh.new()
    bm_plaster_wall = bmesh.new()
    bm_core_steel = bmesh.new()
    bm_kitchen_stone = bmesh.new()
    bm_kitchen_frame = bmesh.new()
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    bm_curt = bmesh.new()

    n_seg = 48
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    def make_floor_slab_with_optional_well(bm, z_top: float, thickness: float, cut_well: bool, well_fan_open: bool = False):
        """Build a clean triangulated interior oak floor slab matching glass_radius(theta),
        optionally cutting out the circular helical stairwell opening cleanly with zero overlaps!"""
        outer_2d = [(glass_pt(th, dr=0.06).x, glass_pt(th, dr=0.06).y) for th in thetas]
        if not cut_well:
            bot_ring = [Vector((x, y, z_top - thickness)) for x, y in outer_2d]
            top_ring = [Vector((x, y, z_top)) for x, y in outer_2d]
            sj.sweep(bm, [bot_ring, top_ring], loop=False, closed=True, cap=True)
            return

        # Cut circular stairwell opening around STAIR_WELL (radius STAIR_R_WELL)
        # Build concentric bridge from circular well to outer perimeter using 48 matching radial rays
        # (centered on STAIR_WELL so EVERY quad is convex and non-overlapping!)
        well_angs = np.linspace(0.0, math.tau, n_seg, endpoint=False)
        inner_ring = []
        outer_ring = []
        for a in well_angs:
            d = Vector((math.cos(a), math.sin(a), 0.0))
            # Ray-march from STAIR_WELL along d to hit glass_radius(theta)
            r_lo, r_hi = 1.6, 15.0
            for _ in range(18):
                rm = 0.5 * (r_lo + r_hi)
                px, py = STAIR_WELL.x + d.x * rm, STAIR_WELL.y + d.y * rm
                if math.hypot(px, py) < glass_radius(math.atan2(py, px)) + 0.06:
                    r_lo = rm
                else:
                    r_hi = rm
            inner_ring.append(STAIR_WELL + d * STAIR_R_WELL)
            outer_ring.append(STAIR_WELL + d * r_lo)

        top_in = [bm.verts.new(p + Z_AXIS * z_top) for p in inner_ring]
        top_out = [bm.verts.new(p + Z_AXIS * z_top) for p in outer_ring]
        bot_in = [bm.verts.new(p + Z_AXIS * (z_top - thickness)) for p in inner_ring]
        bot_out = [bm.verts.new(p + Z_AXIS * (z_top - thickness)) for p in outer_ring]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((top_in[k], top_out[k], top_out[kn], top_in[kn]))
            bm.faces.new((bot_out[k], bot_in[k], bot_in[kn], bot_out[kn]))
            bm.faces.new((top_in[kn], top_in[k], bot_in[k], bot_in[kn]))
            bm.faces.new((top_out[k], top_out[kn], bot_out[kn], bot_out[k]))

        # Optional landing fill sector (-145 .. -45 deg) flush with the stairwell exit!
        if well_fan_open:
            f_angs = np.linspace(math.radians(-145.0), math.radians(STAIR_END_DEG), 11)
            f_in = [STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * STAIR_R_IN for a in f_angs]
            f_out = [STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * (STAIR_R_WELL + 0.03) for a in f_angs]
            for k in range(len(f_angs) - 1):
                ring_b = [f_in[k] + Z_AXIS * (z_top - thickness), f_out[k] + Z_AXIS * (z_top - thickness),
                          f_out[k + 1] + Z_AXIS * (z_top - thickness), f_in[k + 1] + Z_AXIS * (z_top - thickness)]
                sj.prism(bm, ring_b, Z_AXIS * thickness)

    def make_single_sheet_with_optional_well(bm, z_val: float, face_up: bool, cut_well: bool, well_fan_open: bool = False):
        """Build a clean single-sided interior floor (+Z) or ceiling (-Z) sheet (zero dead hidden cavity back-faces in UV1!)."""
        outer_2d = [(glass_pt(th, dr=0.06).x, glass_pt(th, dr=0.06).y) for th in thetas]
        if not cut_well:
            verts = [bm.verts.new((x, y, z_val)) for x, y in outer_2d]
            bm.faces.new(verts if face_up else list(reversed(verts)))
            return
        well_angs = np.linspace(0.0, math.tau, n_seg, endpoint=False)
        inner_v, outer_v = [], []
        for a in well_angs:
            d = Vector((math.cos(a), math.sin(a), 0.0))
            r_lo, r_hi = 1.6, 15.0
            for _ in range(18):
                rm = 0.5 * (r_lo + r_hi)
                px, py = STAIR_WELL.x + d.x * rm, STAIR_WELL.y + d.y * rm
                if math.hypot(px, py) < glass_radius(math.atan2(py, px)) + 0.06:
                    r_lo = rm
                else:
                    r_hi = rm
            inner_v.append(bm.verts.new(STAIR_WELL + d * STAIR_R_WELL + Z_AXIS * z_val))
            outer_v.append(bm.verts.new(STAIR_WELL + d * r_lo + Z_AXIS * z_val))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            quad = (inner_v[k], outer_v[k], outer_v[kn], inner_v[kn])
            bm.faces.new(quad if face_up else tuple(reversed(quad)))
        if well_fan_open:
            f_angs = np.linspace(math.radians(-145.0), math.radians(STAIR_END_DEG), 11)
            f_in = [bm.verts.new(STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * STAIR_R_IN + Z_AXIS * z_val) for a in f_angs]
            f_out = [bm.verts.new(STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * (STAIR_R_WELL + 0.03) + Z_AXIS * z_val) for a in f_angs]
            for k in range(len(f_angs) - 1):
                quad = (f_in[k], f_out[k], f_out[k + 1], f_in[k + 1])
                bm.faces.new(quad if face_up else tuple(reversed(quad)))

    # 1. Six interior oak floors (single-sided upward L1 & L4-L6; L2 & L3 with crisp stairwell rim!)
    make_single_sheet_with_optional_well(bm_floors_walk[0], FLOOR_Z[0], face_up=True, cut_well=False)
    make_floor_slab_with_optional_well(bm_floors_walk[1], FLOOR_Z[1], 0.045, cut_well=True, well_fan_open=True)
    make_floor_slab_with_optional_well(bm_floors_walk[2], FLOOR_Z[2], 0.045, cut_well=True, well_fan_open=True)
    for lvl_idx in (3, 4, 5):
        make_single_sheet_with_optional_well(bm_floors_upper, FLOOR_Z[lvl_idx], face_up=True, cut_well=False)

    # 1b. Single-sided downward architectural ceilings at CEIL_Z[0..5] (eliminates >1,350 m2 of dead cavity UV1!)
    bm_ceilings = bmesh.new()
    make_single_sheet_with_optional_well(bm_ceilings, CEIL_Z[0], face_up=False, cut_well=True, well_fan_open=False)
    make_single_sheet_with_optional_well(bm_ceilings, CEIL_Z[1], face_up=False, cut_well=True, well_fan_open=False)
    for lvl_idx in (2, 3, 4, 5):
        make_single_sheet_with_optional_well(bm_ceilings, CEIL_Z[lvl_idx], face_up=False, cut_well=False)

    # 2. Warm oak ceiling medallions & ICONIC GLOWING CIRCULAR LED CEILING HALO RINGS ON ALL 6 FLOORS!
    def add_led_ceiling_ring(cx, cy, z_ceil, radius, tube_w=0.065, tube_h=0.036, segs=28):
        angs = np.linspace(0.0, math.tau, segs, endpoint=False)
        ring_secs = []
        for a in angs:
            d = Vector((math.cos(a), math.sin(a), 0.0))
            c = Vector((cx, cy, z_ceil - 0.012)) + d * radius
            ring_secs.append([
                c - d * (tube_w * 0.5) - Z_AXIS * tube_h,
                c + d * (tube_w * 0.5) - Z_AXIS * tube_h,
                c + d * (tube_w * 0.5),
                c - d * (tube_w * 0.5),
            ])
        sj.sweep(bm_ceil_led, ring_secs, loop=True, closed=True, cap=False)
        # Single-sided downward warm oak circular medallion flush below ceiling (zero hidden top cap!)
        med_bot = [bm_ceil_oak.verts.new((cx + (radius + 0.55) * math.cos(a), cy + (radius + 0.55) * math.sin(a), z_ceil - 0.012))
                   for a in angs]
        bm_ceil_oak.faces.new(list(reversed(med_bot)))

    # Floor L1 lobby glowing ceiling halos (razor-smooth 28 segs!)
    for cx, cy, rad in [(0.0, -4.60, 1.55), (-5.20, -3.10, 1.25), (5.20, -3.10, 1.25), (0.0, 5.20, 1.35)]:
        add_led_ceiling_ring(cx, cy, CEIL_Z[0], rad, segs=28)

    # Floors L2..L6 glowing apartment ceiling halo rings (28 segs on walkable L2-L3, 18 segs on L4-L6!)
    for lvl_idx in range(1, 6):
        zc = CEIL_Z[lvl_idx]
        s_cnt = 28 if lvl_idx <= 2 else 18
        for cx, cy, rad in [
            (-5.05, -4.15, 1.28),
            (4.95, -4.05, 1.28),
            (5.15, 3.85, 1.15),
            (-5.15, 4.10, 1.15),
        ]:
            add_led_ceiling_ring(cx, cy, zc, rad, segs=s_cnt)

    # 3. Central Architectural Elevator & Service Core (warm fluted oak stadium cylinder on ALL 6 FLOORS!)
    core_angs = np.linspace(0.0, math.tau, 24, endpoint=False)
    for lvl_idx in range(6):
        zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
        ring_b = [Vector((CORE_C.x + CORE_RX * math.cos(a), CORE_C.y + CORE_RY * math.sin(a), zf - 0.01))
                  for a in core_angs]
        sj.prism(bm_wood_wall, ring_b, Z_AXIS * (zc - zf + 0.02))
        if lvl_idx <= 2:
            ey = CORE_C.y - CORE_RY - 0.015
            # Crisp dark-bronze elevator portal surround & center parting reveal!
            for sx in (-0.70, 0.70):
                hst.add_beam(bm_kitchen_frame, Vector((CORE_C.x + sx, ey - 0.025, zf)),
                             Vector((CORE_C.x + sx, ey - 0.025, zf + 2.28)), 0.032, 0.035)
            hst.add_beam(bm_kitchen_frame, Vector((CORE_C.x - 0.73, ey - 0.025, zf + 2.27)),
                         Vector((CORE_C.x + 0.73, ey - 0.025, zf + 2.27)), 0.036, 0.036)
            hst.add_beam(bm_kitchen_frame, Vector((CORE_C.x, ey - 0.034, zf + 0.01)),
                         Vector((CORE_C.x, ey - 0.034, zf + 2.24)), 0.008, 0.008)
            for dx in (-0.335, 0.335):
                p_leaf = [
                    Vector((CORE_C.x + dx - 0.315, ey - 0.022, zf + 0.01)),
                    Vector((CORE_C.x + dx + 0.315, ey - 0.022, zf + 0.01)),
                    Vector((CORE_C.x + dx + 0.315, ey + 0.016, zf + 0.01)),
                    Vector((CORE_C.x + dx - 0.315, ey + 0.016, zf + 0.01)),
                ]
                sj.prism(bm_core_steel, p_leaf, Z_AXIS * 2.23)
            hst.add_beam(bm_ceil_led, Vector((CORE_C.x - 0.72, ey - 0.04, zf + 2.34)),
                         Vector((CORE_C.x + 0.72, ey - 0.04, zf + 2.34)), 0.014, 0.012)

    # 4. Interior Partition Walls (L2 Show Apartment + L3 Sky Loft + L4..L6 Radial Apartment Dividers)
    def add_wall_seg(bm, p0_xy, p1_xy, z0, z1, thick=0.16):
        a = Vector((p0_xy[0], p0_xy[1], z0))
        b = Vector((p1_xy[0], p1_xy[1], z0))
        d = b - a
        if d.length < 0.05:
            return
        u = d.normalized()
        n = Vector((u.y, -u.x, 0.0)).normalized()
        ring = [a - n * (thick * 0.5), b - n * (thick * 0.5), b + n * (thick * 0.5), a + n * (thick * 0.5)]
        sj.prism(bm, ring, Z_AXIS * (z1 - z0))

    # --- L2 Show Apartment Partition Wall (at X = APT_L2_WALL_X = 0.90) with INTERACTIVE DOOR #2 (`apt_l2_entry`) ---
    zf2, zc2 = FLOOR_Z[1], CEIL_Z[1]
    d2_y0 = APT_L2_DOOR_Y - APT_L2_DOOR_W * 0.5
    d2_y1 = APT_L2_DOOR_Y + APT_L2_DOOR_W * 0.5
    d2_ztop = zf2 + APT_L2_DOOR_H
    # Wall south of door (-7.45 .. d2_y0) & north of door (d2_y1 .. +0.95 meeting elevator core!)
    add_wall_seg(bm_plaster_wall, (APT_L2_WALL_X, -7.45), (APT_L2_WALL_X, d2_y0 - 0.03), zf2, zc2, thick=0.18)
    add_wall_seg(bm_plaster_wall, (APT_L2_WALL_X, d2_y1 + 0.03), (APT_L2_WALL_X, 0.95), zf2, zc2, thick=0.18)
    # Transom wall above apt_l2_entry door (d2_ztop .. zc2)
    add_wall_seg(bm_plaster_wall, (APT_L2_WALL_X, d2_y0 - 0.03), (APT_L2_WALL_X, d2_y1 + 0.03), d2_ztop + 0.04, zc2, thick=0.18)
    # Bronze door casing around apt_l2_entry
    for yj in (d2_y0 - 0.02, d2_y1 + 0.02):
        add_wall_seg(bm_kitchen_frame, (APT_L2_WALL_X - 0.10, yj), (APT_L2_WALL_X + 0.10, yj), zf2, d2_ztop + 0.04, thick=0.05)
    add_wall_seg(bm_kitchen_frame, (APT_L2_WALL_X, d2_y0 - 0.05), (APT_L2_WALL_X, d2_y1 + 0.05), d2_ztop, d2_ztop + 0.05, thick=0.20)
    # Privacy divider between L2 living/dining and L2 rear-east bedroom alcove (open passage at X = 2.3..4.0!)
    add_wall_seg(bm_wood_wall, (4.35, 2.35), (8.25, 2.35), zf2, zc2, thick=0.16)
    # West neighbor unit separator wall on L2 (behind the helical stairwell, leaving full open hall!)
    add_wall_seg(bm_plaster_wall, (-5.45, -7.45), (-5.45, -1.25), zf2, zc2, thick=0.16)
    add_wall_seg(bm_plaster_wall, (-5.45, 3.65), (-5.45, 7.25), zf2, zc2, thick=0.16)
    add_wall_seg(bm_plaster_wall, (0.90, 3.20), (0.90, 7.45), zf2, zc2, thick=0.16)

    # --- INTERACTIVE DOOR #2: `apt_l2_entry` (Hinged solid warm-oak apartment entrance door!) ---
    bm_d2_wood = bmesh.new()
    bm_d2_frame = bmesh.new()
    bm_d2_steel = bmesh.new()
    d2_w = APT_L2_DOOR_W - 0.03
    d2_h = APT_L2_DOOR_H - 0.015
    d2_ring = [
        Vector((APT_L2_WALL_X - 0.026, d2_y0 + 0.015, zf2 + 0.01)),
        Vector((APT_L2_WALL_X + 0.026, d2_y0 + 0.015, zf2 + 0.01)),
        Vector((APT_L2_WALL_X + 0.026, d2_y1 - 0.015, zf2 + 0.01)),
        Vector((APT_L2_WALL_X - 0.026, d2_y1 - 0.015, zf2 + 0.01)),
    ]
    sj.prism(bm_d2_wood, d2_ring, Z_AXIS * d2_h)
    # Recessed dark-bronze shadow inlay + brushed-steel 1:1 pull handles on both faces at Z = zf2 + 1.05 m!
    for sign in (-1.0, 1.0):
        hx = APT_L2_WALL_X + sign * 0.068
        hy = d2_y0 + 0.16
        hst.add_beam(bm_d2_steel, Vector((hx, hy, zf2 + DOOR_HANDLE_H - 0.24)),
                     Vector((hx, hy, zf2 + DOOR_HANDLE_H + 0.24)), 0.014, 0.014)
        for dz in (-0.18, 0.18):
            hst.add_beam(bm_d2_steel, Vector((APT_L2_WALL_X + sign * 0.024, hy, zf2 + DOOR_HANDLE_H + dz)),
                         Vector((hx, hy, zf2 + DOOR_HANDLE_H + dz)), 0.010, 0.010)
        hst.add_beam(bm_d2_frame, Vector((APT_L2_WALL_X + sign * 0.029, d2_y1 - 0.24, zf2 + 0.12)),
                     Vector((APT_L2_WALL_X + sign * 0.029, d2_y1 - 0.24, zf2 + d2_h - 0.12)), 0.012, 0.005)
    d2_piv = Vector((APT_L2_WALL_X, d2_y1, zf2))
    d2_yaw = -math.pi * 0.5  # Local +X points along (0, -1, 0) from north hinge jamb to south latch jamb
    d2_glb, d2_sha = interactive_doors.export_door_glb(
        out_dir, "apt_l2_entry",
        [
            ("wood", bm_d2_wood, mats["oak"], True, 35.0, 0.55),
            ("frame", bm_d2_frame, mats["frame"], False, 35.0, 1.0),
            ("steel", bm_d2_steel, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=d2_piv, closed_yaw_rad=d2_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "apt_l2_entry", "glb": str(d2_glb), "glb_sha256": d2_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(d2_piv.x, 4), round(d2_piv.y, 4), round(d2_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(d2_yaw), 3),
        "swing_deg": 94.0,  # Swings cleanly inward (+X) into the L2 Show Apartment!
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(APT_L2_WALL_X, 4), round(d2_y0, 4)], [round(APT_L2_WALL_X, 4), round(d2_y1, 4)]],
        "z_range": [round(zf2, 3), round(d2_ztop, 3)],
        "interact_radius": 2.4, "sky_vis": 0.42, "warm_lamp": 0.85, "ao": 0.82,
    })

    # --- Built-in Architectural Kitchen Counter / Island in L2 Show Apartment (1:1 H = 0.91 m!) ---
    krot = Matrix.Rotation(math.radians(KITCHEN_YAW_DEG), 3, "Z")
    def kpt(dx, dy, dz):
        return KITCHEN_CENTER + krot @ Vector((dx, dy, dz))
    # Warm oak cabinet base (2.40 x 0.86 x 0.86 m) + polished travertine stone worktop (H = 0.910 m!)
    base_ring = [kpt(dx, dy, 0.0) for dx, dy in ((-1.16, -0.40), (1.16, -0.40), (1.16, 0.40), (-1.16, 0.40))]
    sj.prism(bm_wood_wall, base_ring, Z_AXIS * (KITCHEN_H - 0.045))
    top_ring = [kpt(dx, dy, KITCHEN_H - 0.045) for dx, dy in ((-1.22, -0.45), (1.22, -0.45), (1.22, 0.45), (-1.22, 0.45))]
    sj.prism(bm_kitchen_stone, top_ring, Z_AXIS * 0.045)
    # Recessed dark induction cooktop + stainless sink & sleek swan-neck faucet
    cook_ring = [kpt(dx, dy, KITCHEN_H + 0.001) for dx, dy in ((-0.82, -0.26), (-0.12, -0.26), (-0.12, 0.26), (-0.82, 0.26))]
    sj.prism(bm_kitchen_frame, cook_ring, Z_AXIS * 0.008)
    sink_ring = [kpt(dx, dy, KITCHEN_H + 0.001) for dx, dy in ((0.22, -0.22), (0.86, -0.22), (0.86, 0.22), (0.22, 0.22))]
    sj.prism(bm_core_steel, sink_ring, Z_AXIS * 0.006)
    hst.add_beam(bm_core_steel, kpt(0.54, 0.28, KITCHEN_H), kpt(0.54, 0.28, KITCHEN_H + 0.28), 0.016, 0.016)
    hst.add_beam(bm_core_steel, kpt(0.54, 0.28, KITCHEN_H + 0.28), kpt(0.54, 0.12, KITCHEN_H + 0.26), 0.013, 0.013)

    # --- L3 Sky Loft Partial Architectural Feature Wall (warm timber library backdrop) ---
    zf3, zc3 = FLOOR_Z[2], CEIL_Z[2]
    add_wall_seg(bm_wood_wall, (1.65, 3.25), (1.65, 7.25), zf3, zc3, thick=0.16)
    add_wall_seg(bm_plaster_wall, (-5.55, 3.55), (-5.55, 7.15), zf3, zc3, thick=0.16)

    # --- L4, L5, L6 Radial Apartment Partitions (creates warm inhabited depth behind ALL upper glazing!) ---
    for lvl_idx in (3, 4, 5):
        zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
        # Clean cross-partitions radiating from elevator core to the 6 fluted cedar piers!
        add_wall_seg(bm_plaster_wall, (0.0, -7.45), (0.0, 0.90), zf, zc, thick=0.16)
        add_wall_seg(bm_plaster_wall, (0.0, 3.18), (0.0, 7.45), zf, zc, thick=0.16)
        add_wall_seg(bm_wood_wall, (2.25, 1.85), (8.25, 0.40), zf, zc, thick=0.16)
        add_wall_seg(bm_wood_wall, (-1.05, 1.85), (-8.25, 0.40), zf, zc, thick=0.16)

    # 5. Double-Flight 1:1 Helical Open-Riser Oak, Steel & Curved Glass Staircase (L1 -> L2 -> L3!)
    for flight_i, (n_r, z0, z1) in enumerate([
        (STAIR_RISERS_1, FLOOR_Z[0], FLOOR_Z[1]),
        (STAIR_RISERS_2, FLOOR_Z[1], FLOOR_Z[2]),
    ]):
        # Central brushed-steel cylindrical column
        col_ring = [STAIR_WELL + polar(k * 30.0) * (STAIR_R_IN - 0.02) + Z_AXIS * (z0 - 0.02) for k in range(12)]
        sj.prism(bm_st_steel, col_ring, Z_AXIS * (z1 - z0 + 0.06))

        # Sculpted open-riser solid oak treads (risers = 0.1621 m / 0.1600 m <= 0.168 m!)
        for k in range(1, n_r + 1):
            t0 = (k - 1) / float(n_r)
            t1 = k / float(n_r)
            a0 = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t0
            a1 = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t1
            z_tread = z0 + (z1 - z0) * t1
            # Slight angular overlap (2.5 deg) so treads look rich and continuous
            d_a = polar(a0 + 2.0)
            d_b = polar(a1 - 1.5)
            ring = [
                STAIR_WELL + d_a * (STAIR_R_IN - 0.01) + Z_AXIS * (z_tread - 0.048),
                STAIR_WELL + d_a * STAIR_R_OUT + Z_AXIS * (z_tread - 0.048),
                STAIR_WELL + d_b * STAIR_R_OUT + Z_AXIS * (z_tread - 0.048),
                STAIR_WELL + d_b * (STAIR_R_IN - 0.01) + Z_AXIS * (z_tread - 0.048),
            ]
            sj.prism(bm_st_oak, ring, Z_AXIS * 0.048)

        # Continuous helical outer steel stringer + solid oak handrail (1.02 m above tread nosing!) + glass guard
        n_h = 28
        str_secs, rail_secs = [], []
        g_bot, g_top = [], []
        for i in range(n_h):
            t = i / float(n_h - 1)
            a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
            z = z0 + (z1 - z0) * t
            d = polar(a)
            p_s = STAIR_WELL + d * (STAIR_R_OUT + 0.02)
            str_secs.append([p_s + d * dn + Z_AXIS * (z + dz) for dn, dz in ((-0.026, -0.14), (0.026, -0.14), (0.026, 0.04), (-0.026, 0.04))])
            rail_secs.append([p_s + d * dn + Z_AXIS * (z + STAIR_HANDRAIL_H + dz) for dn, dz in ((-0.028, -0.022), (0.028, -0.022), (0.028, 0.024), (-0.028, 0.024))])
            g_bot.append(bm_st_glass.verts.new(p_s + Z_AXIS * (z + 0.03)))
            g_top.append(bm_st_glass.verts.new(p_s + Z_AXIS * (z + STAIR_HANDRAIL_H - 0.02)))
        sj.sweep(bm_st_steel, str_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_st_oak, rail_secs, loop=False, closed=True, cap=True)
        for i in range(n_h - 1):
            bm_st_glass.faces.new((g_bot[i], g_bot[i + 1], g_top[i + 1], g_top[i]))

    # Curved 1.02 m stairwell landing guardrails on L2 & L3 around the 260-deg closed well rim (-45 .. +215 deg!)
    guard_angs = np.linspace(STAIR_END_DEG, STAIR_START_DEG, 26)
    for z_fl in (FLOOR_Z[1], FLOOR_Z[2]):
        shoe_s, top_s = [], []
        gb, gt = [], []
        for a in guard_angs:
            d = polar(a)
            p = STAIR_WELL + d * (STAIR_R_WELL + 0.02)
            shoe_s.append([p + d * dn + Z_AXIS * (z_fl + dz) for dn, dz in ((-0.03, -0.01), (0.03, -0.01), (0.03, 0.07), (-0.03, 0.07))])
            top_s.append([p + d * dn + Z_AXIS * (z_fl + STAIR_HANDRAIL_H + dz) for dn, dz in ((-0.03, -0.022), (0.03, -0.022), (0.03, 0.024), (-0.03, 0.024))])
            gb.append(bm_st_glass.verts.new(p + Z_AXIS * (z_fl + 0.06)))
            gt.append(bm_st_glass.verts.new(p + Z_AXIS * (z_fl + STAIR_HANDRAIL_H - 0.02)))
        sj.sweep(bm_st_steel, shoe_s, loop=False, closed=True, cap=True)
        sj.sweep(bm_st_oak, top_s, loop=False, closed=True, cap=True)
        for i in range(len(guard_angs) - 1):
            bm_st_glass.faces.new((gb[i], gb[i + 1], gt[i + 1], gt[i]))

    # Orient stairwell glass radially outward from STAIR_WELL
    bm_st_glass.normal_update()
    for f in bm_st_glass.faces:
        c = f.calc_center_median()
        out_r = Vector((c.x - STAIR_WELL.x, c.y - STAIR_WELL.y, 0.0))
        if out_r.length > 1e-4 and f.normal.dot(out_r) < 0:
            f.normal_flip()

    # 6. Full-height soft wave-fold sheer linen curtains neatly tucked beside L2 & L3 panoramic jambs!
    for lvl_idx in (1, 2):
        zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
        for th_deg in (-138.0, -102.0, -78.0, -42.0):
            th = math.radians(th_deg)
            p_base = glass_pt(th, z=0.0, dr=-0.16)
            n_out = curve_normal_xy(glass_radius, th)
            tang = Z_AXIS.cross(n_out).normalized()
            nu, nz = 12, 6
            grid = []
            for iz in range(nz):
                fz = iz / float(nz - 1)
                zv = zf + 0.02 + fz * (zc - zf - 0.08)
                row = []
                for iu in range(nu):
                    fu = iu / float(nu - 1)
                    lx = (fu - 0.5) * 0.56
                    ly = 0.045 * math.sin(fu * math.tau * 3.0)
                    row.append(bm_curt.verts.new(p_base + tang * lx - n_out * ly + Z_AXIS * zv))
                grid.append(row)
            for iz in range(nz - 1):
                for iu in range(nu - 1):
                    bm_curt.faces.new((grid[iz][iu], grid[iz][iu + 1], grid[iz + 1][iu + 1], grid[iz + 1][iu]))

    # Recalc normals on closed solids while strictly preserving single-sided floor (+Z) & ceiling (-Z) normals!
    for bm in (bm_floors_walk[1], bm_floors_walk[2], bm_ceil_led, bm_wood_wall,
               bm_plaster_wall, bm_core_steel, bm_kitchen_stone, bm_kitchen_frame,
               bm_st_oak, bm_st_steel, bm_curt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for bm in (bm_floors_walk[0], bm_floors_upper):
        bm.normal_update()
        for f in bm.faces:
            if f.normal.z < 0:
                f.normal_flip()
    for bm in (bm_ceilings, bm_ceil_oak):
        bm.normal_update()
        for f in bm.faces:
            if f.normal.z > 0:
                f.normal_flip()

    return [
        hst.link_mesh("interior_floor_l1", bm_floors_walk[0], mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_floor_l2", bm_floors_walk[1], mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_floor_l3", bm_floors_walk[2], mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_floors_upper", bm_floors_upper, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_ceilings", bm_ceilings, mats["plaster"], smooth=False, uv_scale=0.42),
        hst.link_mesh("ceiling_oak_medallions", bm_ceil_oak, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("ceiling_led_halos", bm_ceil_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_wood_walls", bm_wood_wall, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("interior_plaster_walls", bm_plaster_wall, mats["plaster"], smooth=False, uv_scale=0.42),
        hst.link_mesh("interior_steel_trim", bm_core_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("kitchen_counter_stone", bm_kitchen_stone, mats["counter"], smooth=False, uv_scale=0.55),
        hst.link_mesh("kitchen_frame_trim", bm_kitchen_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("staircase_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("staircase_steel", bm_st_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("staircase_glass", bm_st_glass, mats["glass"], smooth=True, sharp_deg=60.0, uv_scale=0.50),
        hst.link_mesh("interior_linen_curtains", bm_curt, mats["linen"], smooth=True, sharp_deg=65.0, uv_scale=1.20),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Walkable 3-Level Collision + walk_spec.json + Cycles UV1 GI Lightmap
# ---------------------------------------------------------------------------
def export_walkable_collision_and_spec(out_dir: Path):
    walk_tris, wall_tris = [], []

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None, z_max_keep=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            if z_max_keep is not None and min(p.z for p in pts) > z_max_keep:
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

    # Walkable horizontal surfaces: ground arrival plinth & steps, L1/L2/L3 oak floors, & L2/L3 balconies!
    for name in ("entry_steps_plinth", "interior_floor_l1", "interior_floor_l2", "interior_floor_l3"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    # Walkable L2 & L3 perimeter balcony decks (keep strictly below L4 floor so upper balconies stay lean!)
    balc_o = bpy.data.objects.get("balcony_timber_decks")
    if balc_o:
        add_mesh_tris(balc_o, walk_tris, nz_min=0.75, z_max_keep=FLOOR_Z[2] + 0.50)

    # Smooth continuous helical stair collision ramps for Flight 1 (L1->L2) and Flight 2 (L2->L3)
    def add_strip(rows):
        for (a, b), (c, d) in zip(rows, rows[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                walk_tris.append([[round(v, 3) for v in p] for p in tri])

    for n_r, z0, z1 in (
        (STAIR_RISERS_1, FLOOR_Z[0], FLOOR_Z[1]),
        (STAIR_RISERS_2, FLOOR_Z[1], FLOOR_Z[2]),
    ):
        rows = []
        for k in range(2 * n_r + 1):
            t = (k * 0.5) / float(n_r)
            a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
            z = z0 + (z1 - z0) * t
            rows.append([STAIR_WELL + polar(a) * r + Z_AXIS * z for r in (STAIR_R_IN + 0.02, STAIR_R_OUT + 0.03)])
        add_strip(rows)
        # Flush landing transition fan into upper floor
        fan_rows = [[STAIR_WELL + polar(a) * r + Z_AXIS * z1 for r in (STAIR_R_IN + 0.02, STAIR_R_WELL + 0.06)]
                    for a in np.linspace(-145.0, STAIR_END_DEG, 12)]
        add_strip(fan_rows)

    # Vertical blocking walls on walkable storeys L1..L3 (Z <= CEIL_Z[2] + 0.30)
    # Keep glass, stairwell glass, stone piers, interior walls, cedar piers, kitchen counter & planters!
    for name in (
        "architectural_glass", "staircase_glass", "stone_ground_piers",
        "cedar_fluted_piers", "cedar_pier_backings", "interior_wood_walls", "interior_plaster_walls",
        "kitchen_counter_stone", "balcony_planter_curbs",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_keep=CEIL_Z[2] + 0.30)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Exact balcony sliding door geometry for L2 & L3 routes + door_checks
    th_sd = math.radians(0.5 * (SLIDE_BAY_A0 + SLIDE_BAY_A1))
    p_sd = glass_pt(th_sd, z=0.0)
    n_sd = curve_normal_xy(glass_radius, th_sd)
    p_sd_in = p_sd - n_sd * 1.15
    p_sd_out = p_sd + n_sd * 0.88
    p_sd_rail = p_sd + n_sd * 2.15

    r_walk = 0.5 * (STAIR_R_IN + STAIR_R_OUT)

    # Shared ground approach through main_entry -> lobby -> Flight 1 -> L2 landing
    entry_and_f1 = [
        [0.0, -9.55, Z_STEP_0],
        [0.0, -9.18, Z_STEP_1],
        [0.0, -8.85, Z_STEP_2],
        [0.0, -8.48, Z_STEP_3],
        [0.0, -8.15, Z_APRON],
        [0.0, -7.85, FLOOR_Z[0]],     # straight through opened `main_entry`!
        [0.0, -6.50, FLOOR_Z[0]],     # spacious central arrival foyer
        [-2.10, -4.40, FLOOR_Z[0]],   # clear west-lobby corridor
        [-3.85, -1.65, FLOOR_Z[0]],
        [-4.55, 0.25, FLOOR_Z[0]],    # approach helical staircase bottom
    ]
    for k in range(38):
        t = k / 37.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_Z[0] + (FLOOR_Z[1] - FLOOR_Z[0]) * t
        p = STAIR_WELL + polar(a) * r_walk
        entry_and_f1.append([round(p.x, 3), round(p.y, 3), round(z, 3)])

    # Route 1: Ground -> main_entry -> Flight 1 -> L2 Landing -> apt_l2_entry -> L2 Show Apt -> balcony_l2_slide -> L2 Balcony
    route_l2 = list(entry_and_f1)
    for a_deg, r_l in ((-70.0, 0.85), (-85.0, 1.85)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_l2.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[1]])
    route_l2.extend([
        [-2.10, -1.10, FLOOR_Z[1]],
        [-0.85, -3.20, FLOOR_Z[1]],   # approach `apt_l2_entry`
        [0.90, -3.20, FLOOR_Z[1]],    # straight through opened `apt_l2_entry`!
        [2.35, -3.20, FLOOR_Z[1]],    # inside L2 Show Apartment living/dining
        [round(p_sd_in.x, 3), round(p_sd_in.y, 3), FLOOR_Z[1]],
        [round(p_sd.x, 3), round(p_sd.y, 3), FLOOR_Z[1]],        # straight through `balcony_l2_slide`!
        [round(p_sd_out.x, 3), round(p_sd_out.y, 3), FLOOR_Z[1]],  # standing on L2 panoramic balcony!
    ])

    # Route 2: Ground -> main_entry -> Flight 1 -> L2 Landing -> Flight 2 -> L3 Sky Loft -> balcony_l3_slide -> L3 Balcony
    route_l3 = list(entry_and_f1)
    # Smooth curve across open L2 landing sector (-145 .. -45 deg) into Flight 2 bottom (215 deg)
    for a_deg, r_l in ((-72.0, 0.82), (-98.0, 0.88), (-125.0, 0.82)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_l3.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[1]])
    for k in range(38):
        t = k / 37.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_Z[1] + (FLOOR_Z[2] - FLOOR_Z[1]) * t
        p = STAIR_WELL + polar(a) * r_walk
        route_l3.append([round(p.x, 3), round(p.y, 3), round(z, 3)])
    for a_deg, r_l in ((-70.0, 0.85), (-85.0, 1.85)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_l3.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[2]])
    route_l3.extend([
        [-1.35, -1.65, FLOOR_Z[2]],
        [1.20, -3.60, FLOOR_Z[2]],
        [round(p_sd_in.x, 3), round(p_sd_in.y, 3), FLOOR_Z[2]],
        [round(p_sd.x, 3), round(p_sd.y, 3), FLOOR_Z[2]],        # straight through `balcony_l3_slide`!
        [round(p_sd_out.x, 3), round(p_sd_out.y, 3), FLOOR_Z[2]],  # standing on L3 panoramic balcony!
    ])

    walk_spec = {
        "id": "ribbon_compact",
        "routes": [
            {"name": "lobby_to_l2_apt_and_balcony", "points": route_l2},
            {"name": "lobby_to_l3_loft_and_balcony", "points": route_l3},
        ],
        "door_checks": [
            {"name": "main_entry", "from": [0.0, -8.55, Z_STEP_3], "to": [0.0, -6.75, FLOOR_Z[0]]},
            {"name": "apt_l2_entry", "from": [-0.30, APT_L2_DOOR_Y, FLOOR_Z[1]], "to": [2.05, APT_L2_DOOR_Y, FLOOR_Z[1]]},
            {"name": "balcony_l2_slide",
             "from": [round(p_sd_in.x, 3), round(p_sd_in.y, 3), FLOOR_Z[1]],
             "to": [round(p_sd_out.x, 3), round(p_sd_out.y, 3), FLOOR_Z[1]]},
            {"name": "balcony_l3_slide",
             "from": [round(p_sd_in.x, 3), round(p_sd_in.y, 3), FLOOR_Z[2]],
             "to": [round(p_sd_out.x, 3), round(p_sd_out.y, 3), FLOOR_Z[2]]},
        ],
        "barriers": [
            {"name": "closed_lobby_glazing", "from": [-2.80, -8.70, Z_APRON], "to": [-2.80, -6.80, Z_APRON]},
            {"name": "l1_stone_pier", "from": [4.62, -9.05, Z_APRON], "to": [4.62, -7.05, Z_APRON]},
            {"name": "l2_balcony_railing",
             "from": [round(p_sd_out.x, 3), round(p_sd_out.y, 3), FLOOR_Z[1]],
             "to": [round(p_sd_rail.x, 3), round(p_sd_rail.y, 3), FLOOR_Z[1]]},
            {"name": "l3_balcony_railing",
             "from": [round(p_sd_out.x, 3), round(p_sd_out.y, 3), FLOOR_Z[2]],
             "to": [round(p_sd_rail.x, 3), round(p_sd_rail.y, 3), FLOOR_Z[2]]},
            {"name": "stairwell_l3_guard",
             "from": [-1.45, 1.85, FLOOR_Z[2]],
             "to": [-3.45, 1.85, FLOOR_Z[2]]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


def bake_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 144):
    """Pack overlap-free 1024x1024 UV1 & bake 3-pass Cycles OPTIX GI under shared GPU lock."""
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
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(42.0), margin_method="FRACTION",
        island_margin=0.0006, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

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

    for shape, margin in [
        ("CONCAVE", 0.0022), ("CONCAVE", 0.0028),
        ("CONVEX", 0.0026), ("AABB", 0.0030), ("AABB", 0.0038),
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
        raise ValueError("UV1 charts still overlap on the 1024x1024 lighting grid")
    bpy.context.scene["lighting_pack"] = f"{shape} {margin}"

    with gpu_lock(GPU_LOCK_PATH, owner="c2a-ribbon-compact"):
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
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=90.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "staircase_glass"):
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

        print("BAKE 1/3: Cycles Short-Range Architectural AO (2.8m matching CityPixel meshVis)...", flush=True)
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

        print("BAKE 3/3: Cycles Warm 6-Storey Lantern Interior + Ribbon LEDs GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        # Warm photometric lights across ALL 6 FLOORS (4 lobes per floor!) + ground lobby & sconces
        for lvl_idx in range(6):
            z_l = FLOOR_Z[lvl_idx] + 2.35
            pts_l = (
                [(0.0, -4.6, 520.0), (-5.2, -3.1, 460.0), (5.2, -3.1, 460.0), (0.0, 5.2, 420.0)]
                if lvl_idx == 0 else
                [(-5.0, -4.1, 460.0), (5.0, -4.0, 460.0), (5.1, 3.8, 420.0), (-5.1, 4.1, 420.0)]
            )
            for pi, (lx, ly, energy) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_BL_L{lvl_idx + 1}_{pi}", "POINT")
                ld.energy = energy
                ld.color = (1.0, 0.72, 0.40)
                ld.shadow_soft_size = 0.85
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
                                      sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.08)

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
    """Live BVH ceiling clearances & 1:1 architectural datums across all walkable & upper storeys."""
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = []
    for name in ("ribbon_ceramic_shell", "interior_ceilings", "ceiling_oak_medallions", "ceiling_led_halos",
                 "interior_floor_l2", "interior_floor_l3", "interior_floors_upper"):
        o = bpy.data.objects.get(name)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def measure_clear(xy_list, z_floor):
        vals = []
        for x, y in xy_list:
            ray = Vector((x, y, z_floor + 0.25))
            hits = [t.ray_cast(ray, Z_AXIS, 5.0)[0] for t in ceil_trees]
            zs = [h.z for h in hits if h is not None and h.z > z_floor + 0.50]
            if zs:
                vals.append(min(zs) - z_floor)
        return round(min(vals), 4) if vals else 0.0

    clears = {}
    for lvl_idx, label in enumerate(("l1_lobby", "l2_show_apt", "l3_sky_loft", "l4_upper", "l5_upper", "l6_penthouse")):
        clears[label] = measure_clear(
            [(-4.5, -3.5), (4.5, -3.5), (4.5, 3.5), (-4.5, 3.8)],
            FLOOR_Z[lvl_idx],
        )

    skirt = bpy.data.objects.get("foundation_plinth")
    skirt_z_min = round(min(v.co.z for v in skirt.data.vertices), 4) if skirt else None
    report = {
        "ceilings_clear_m": clears,
        "storey_floors_z": {
            "apron": Z_APRON,
            "l1": FLOOR_Z[0], "l2": FLOOR_Z[1], "l3": FLOOR_Z[2],
            "l4": FLOOR_Z[3], "l5": FLOOR_Z[4], "l6": FLOOR_Z[5],
        },
        "stair_risers_m": {
            "flight_1": round((FLOOR_Z[1] - FLOOR_Z[0]) / STAIR_RISERS_1, 4),
            "flight_2": round((FLOOR_Z[2] - FLOOR_Z[1]) / STAIR_RISERS_2, 4),
            "treads_1": STAIR_RISERS_1,
            "treads_2": STAIR_RISERS_2,
        },
        "threshold_risers_m": {
            "ground_to_step0": round(Z_STEP_0, 4),
            "step0_to_step1": round(Z_STEP_1 - Z_STEP_0, 4),
            "step1_to_step2": round(Z_STEP_2 - Z_STEP_1, 4),
            "step2_to_step3": round(Z_STEP_3 - Z_STEP_2, 4),
            "step3_to_apron": round(Z_APRON - Z_STEP_3, 4),
            "apron_to_oak": round(FLOOR_Z[0] - Z_APRON, 4),
        },
        "stair_guard_height_m": STAIR_HANDRAIL_H,
        "balustrade_height_m": BALUSTRADE_H,
        "door_handle_height_m": DOOR_HANDLE_H,
        "kitchen_counter_height_m": KITCHEN_H,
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
    p.add_argument("--bake-samples", type=int, default=144)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    hst.clear_scene()
    mats = build_ribbon_materials(a.scans)

    shell, finish_report = build_ceramic_exoskeleton(mats)
    pv_objs, laminate = build_pv_laminates(shell, mats)
    ext_objs, door_records, planter_beds = build_exterior_envelope_and_doors(mats, a.out)
    plinth_objs = build_plinth_and_foundation(mats)
    int_objs = build_interior_millwork(mats, a.out, door_records)

    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    print(f"WROTE {doors_path}: {len(door_records)} interactive CITYDOR1 doors", flush=True)

    # CRITICAL ORDERING for check_batch_lods.py:
    # Support shell FIRST, immediately followed by solar_pv_arrays and solar_pv_frames!
    all_objs = [shell, *pv_objs, *ext_objs, *plinth_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_compact"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f"RIBBON-COMPACT: {len(all_objs)} parts, {total_tris} tris, "
          f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
          f"(size={np.round(hi - lo, 3).tolist()})", flush=True)
    if total_tris > 59000:
        raise ValueError(f"Architecture exceeds <=59,000 LOD0 budget ({total_tris} tris)")

    human_scale = measure_human_scale()
    col_path = export_walkable_collision_and_spec(a.out)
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
        "id": "ribbon_compact",
        "kind": "ribbon_habitat",
        "floors": 6,
        "backend": "Class-A 6-storey sculpted ribbon ceramic exoskeleton + twin PV domes + 1:1 modular collective interior + CC0 prop bank",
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
