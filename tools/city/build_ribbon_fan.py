"""AAA Class-A 6-storey symmetrical butterfly/fan-winged stacked ribbon residence
generator for `ribbon_fan` (Lot C2b, 8 instances in Exolune).

Architecture Layer (Layer 1 of 3):
  - Sculpted Class-A 6-storey butterfly/fan-winged exoskeleton matching `ribbon_fan-clean.png`
    and calibrated to exact legacy bounds (`X [-20.32, +20.32]`, `Y [-11.56, +11.55]`,
    buried hillside masonry plinth `Z = -1.80..0.0 m`, above-grade height `Z = 0.0..20.90 m`)
    at 1:1 human scale (`Walker::Eye = 1.68 m`, `1F` lobby `3.43 m` clear >= `3.4 m`,
    `2F..6F` `2.70..2.72 m` clear).
  - Isolated watertight 3-dome PV-bearing top butterfly roof shell (`ribbon_roof_shell`) as
    the SOLE `ceramic` material user so all 5 native CITYLIB1 LODs (down to `0.045`) retain
    smooth convex domes for 3 coupled curved blue solar PV arrays (`pv_left`, `pv_center`,
    `pv_right`) via `roof_laminate.py`.
  - Symmetrical outward-flaring stacked butterfly balcony ribbons (`2F..6F`, `ivory_ribbon`)
    paired with signature deep sea-teal soffit undersides (`#1f6b6e` / `teal`), warm timber
    top roof eave soffit, and continuous glowing amber cove LED loops.
  - Central 6-storey cylindrical glazed lift atrium column with stacked glowing circular
    ceiling LED halo rings on all 6 floors, topped by the elevated central solar lotus cap.
  - Twin dramatic sculpted ivory ground arches (front `-Y` & rear `+Y`) flanked by dressed
    sandstone ashlar piers (`sandstone_blocks_08`) with up/down sconces and vertical fluted
    honey-cedar timber slats (`fine_grained_wood`) framing the wide `-Y` glazed lobby.
  - Strictly planar-per-bay `arch_glass` glazing + wrap-around curved glass balcony railings
    (`H = 1.05 m`) + fluted cedar wing shoulder piers across all 5 upper storeys.
  - Walkable `1F` central glazed lobby + left/right social lounges + `2F` & `3F` showcase
    wings & curved balconies via smooth 2-flight helical oak/steel/glass staircase
    (`riser <= 0.161 m <= 0.165 m`); `4F..6F` warm lit furnished visual showcase storeys.
  - 4 interactive `CITYDOR1` doors (`main_entry`, `apt_2f_entry`, `balcony_2f_slide`,
    `balcony_3f_slide`) via `interactive_doors.py` -> `doors.json` + `doors/*.glb`.
  - Walkable `collision.json` + `walk_spec.json` (omitting `instances`, `prepend_access: true`)
    + overlap-free 1024x1024 Cycles OPTIX UV1 GI `lightmap.png`.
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
def gpu_lock(
    lock_path: Path = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock"),
    owner: str = "c2b-ribbon-fan",
    poll_s: float = 3.0,
):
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
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_fan/tripo-out/ribbon-fan-d0d0053f/model.glb"
)
EXPECTED_TRIPO_SHA = "ed4119845ee9ac1610f3c610278f357e18f68a11d7e8bc693dc6ad068ed0bf25"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
# ---------------------------------------------------------------------------
SKIRT_BOTTOM_Z = -1.800

# 4-step curved travertine front arrival cascade (every riser <= 0.050 m < 0.055 m WalkController limit)
Z_STEP_0 = 0.155          # +5 mm proud of city PATH_LIFT = 0.150 m (<= 0.160 m from Z=0)
Z_STEP_1 = 0.205          # +0.050 m
Z_STEP_2 = 0.255          # +0.050 m
Z_STEP_3 = 0.305          # +0.050 m
Z_APRON = 0.340           # +0.035 m -> full perimeter travertine arrival apron

# 6 storeys: 1F lobby (>= 3.40 m clear!), 2F..3F walkable showcase wings, 4F..6F visual showcase
FLOOR_Z = (0.346, 4.020, 6.920, 9.820, 12.720, 15.620)
CEIL_Z = (3.766, 6.725, 9.625, 12.525, 15.425, 18.325)
# Clear heights: 1F = 3.420 m (3.408 m below halos >= 3.40 m), 2F..6F = 2.705 m (2.657 m below LED rings >= 2.65 m!)
CENTER_6F_CEIL_Z = 19.040

# Roof datums (3 proud convex solar PV domes visibly crowning the butterfly wings & center lotus cap!)
WING_ROOF_EAVE_Z = 18.540
WING_DOME_PEAK_Z = 19.860
CENTER_CAP_EAVE_Z = 19.340
CENTER_DOME_PEAK_Z = 20.855

# Helical 2-flight architectural staircase (1F -> 2F -> 3F) tucked cleanly in central-west atrium
STAIR_WELL = Vector((-3.85, 2.25, 0.0))
STAIR_R_WELL = 1.56
STAIR_R_OUT = 1.44
STAIR_R_IN = 0.24
STAIR_START_DEG = 225.0
STAIR_END_DEG = -45.0
STAIR_RISERS_1 = 23       # (4.040 - 0.346) / 23 = 0.1606 m/riser (<= 0.165 m!)
STAIR_RISERS_2 = 19       # (7.000 - 4.040) / 19 = 0.1558 m/riser (<= 0.165 m!)
STAIR_HANDRAIL_H = 1.02
BALUSTRADE_H = 1.05
DOOR_HANDLE_H = 1.05

# Central panoramic scenic glass elevator core behind central cylindrical atrium (X = 0)
LIFT_CORE_C = Vector((0.0, 2.55, 0.0))
LIFT_CORE_RX = 1.55
LIFT_CORE_RY = 1.25

# Ground front lobby glazing chord (spanning between twin sandstone piers at X = +-9.15)
LOBBY_Y = -7.50
LOBBY_HALF_W = 8.15
MAIN_DOOR_W = 1.56
MAIN_DOOR_H = 2.40

# 2F East Showcase Apartment dividing wall & hinged oak door
APT_2F_WALL_X = 3.10
APT_2F_DOOR_Y = -2.80
APT_2F_DOOR_W = 1.12
APT_2F_DOOR_H = 2.24

# 2F East & 3F West sliding balcony door angular bays (front curved butterfly wings)
SLIDE_2F_A0, SLIDE_2F_A1 = -56.0, -45.0     # East-front wing bay on 2F
SLIDE_3F_A0, SLIDE_3F_A1 = -135.0, -124.0   # West-front wing bay on 3F

# Built-in 2F East Showcase Apartment kitchen counter datum (exported for assemble_ribbon_fan.py)
KITCHEN_CENTER = Vector((7.65, 2.15, FLOOR_Z[1]))
KITCHEN_YAW_DEG = -12.0
KITCHEN_H = 0.910

# Primary city entrance point on -Y front arrival plaza (Step 0 proud of PATH_LIFT = 0.15 m)
PRIMARY_ENTRY = [0.0, -9.35, Z_STEP_0]

# ---------------------------------------------------------------------------
# Analytical Symmetrical Butterfly / Fan Planform (C-infinity smooth!)
# Flaring outward dramatically from 1F up to 6F/Roof matching exact legacy bounds:
#   X [-20.32, +20.32] (~40.64 m), Y [-11.56, +11.55] (~23.11 m)
# ---------------------------------------------------------------------------
LEVEL_A = (15.72, 16.58, 17.72, 18.82, 19.65, 20.12, 20.28)
LEVEL_B = (9.22, 10.22, 10.72, 11.12, 11.38, 11.50, 11.54)
GLASS_A = (14.10, 14.35, 14.75, 15.15, 15.52, 15.85, 15.85)
GLASS_B = (7.95, 8.55, 8.85, 9.10, 9.30, 9.45, 9.45)

# Fluted vertical honey-cedar wing shoulder pier spans on upper levels 2F..6F
# Placed cleanly between the central atrium, mid-wing bays, and rounded outer living panoramas!
CEDAR_PIER_SPANS = [
    (-114.0, -104.0),   # Front-west shoulder (visible in ribbon_fan-clean.png!)
    (-76.0, -66.0),     # Front-east shoulder (visible in ribbon_fan-clean.png!)
    (-160.0, -150.0),   # Far front-west outer turn
    (-30.0, -20.0),     # Far front-east outer turn
    (66.0, 76.0),       # Rear-east shoulder
    (104.0, 114.0),     # Rear-west shoulder
    (20.0, 30.0),       # Rear-east outer turn
    (150.0, 160.0),     # Rear-west outer turn
]

# Glazed panoramic arcs around 360 deg on 2F..6F (each sub-bay is strictly planar!)
# Notice central front (-104..-76) and central rear (76..104) form the iconic 6-storey glass lift cylinder!
GLAZING_ARCS = [
    (-104.0, -76.0, 5),    # Front central cylindrical glazed lift atrium column!
    (-66.0, -30.0, 4),     # Front-east panoramic wing (contains 2F sliding door at -56..-45!)
    (-20.0, 20.0, 5),      # East outer butterfly wing tip panorama
    (30.0, 66.0, 4),       # Rear-east panoramic wing
    (76.0, 104.0, 5),      # Rear central cylindrical glazed atrium column!
    (114.0, 150.0, 4),     # Rear-west panoramic wing
    (160.0, 200.0, 5),     # West outer butterfly wing tip panorama
    (-150.0, -114.0, 4),   # Front-west panoramic wing (contains 3F sliding door at -135..-124!)
]

# Balcony planter trough segments on 2F..6F (strictly clear of 2F/3F sliding doors & central cylinder!)
PLANTER_ARCS = [
    (-162.0, -144.0),
    (-36.0, -18.0),
    (18.0, 40.0),
    (54.0, 72.0),
    (108.0, 126.0),
    (140.0, 162.0),
]


def _raw_y_unit(th: float) -> float:
    c, s = math.cos(th), math.sin(th)
    s_sh = math.copysign(abs(s) ** 0.84, s)
    pinch = 1.0 - 0.36 * math.exp(-((c / 0.36) ** 2))
    return s_sh * pinch


_Y_NORM = max(abs(_raw_y_unit(th)) for th in np.linspace(0.0, math.tau, 256, endpoint=False))


def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def _outer_xy_base(th: float, lvl: int) -> tuple[float, float]:
    c, s = math.cos(th), math.sin(th)
    a, b = LEVEL_A[lvl], LEVEL_B[lvl]
    x = a * math.copysign(abs(c) ** 0.86, c)
    y = b * _raw_y_unit(th) / _Y_NORM
    if lvl >= 1:
        y += 0.56 * math.exp(-((x / 2.45) ** 2)) * s
    return x, y


def _glass_xy_base(th: float, lvl: int) -> tuple[float, float]:
    c, s = math.cos(th), math.sin(th)
    a, b = GLASS_A[lvl], GLASS_B[lvl]
    x = a * math.copysign(abs(c) ** 0.86, c)
    y = b * _raw_y_unit(th) / _Y_NORM
    # Central cylindrical glazed lift drum protrudes smoothly at X=0 (leaving ~0.35m sleek brow lip)
    y += 1.48 * math.exp(-((x / 2.40) ** 2)) * s
    return x, y


def outer_normal_xy(th: float, lvl: int) -> Vector:
    eps = 1e-4
    x0, y0 = _outer_xy_base(th - eps, lvl)
    x1, y1 = _outer_xy_base(th + eps, lvl)
    tang = Vector((x1 - x0, y1 - y0, 0.0)).normalized()
    return Vector((tang.y, -tang.x, 0.0)).normalized()


def glass_normal_xy(th: float, lvl: int) -> Vector:
    eps = 1e-4
    x0, y0 = _glass_xy_base(th - eps, lvl)
    x1, y1 = _glass_xy_base(th + eps, lvl)
    tang = Vector((x1 - x0, y1 - y0, 0.0)).normalized()
    return Vector((tang.y, -tang.x, 0.0)).normalized()


def outer_pt(th: float, lvl: int, z: float = 0.0, dr: float = 0.0) -> Vector:
    x, y = _outer_xy_base(th, lvl)
    p = Vector((x, y, z))
    if abs(dr) > 1e-9:
        p += outer_normal_xy(th, lvl) * dr
    return p


def glass_pt(th: float, lvl: int, z: float = 0.0, dr: float = 0.0) -> Vector:
    x, y = _glass_xy_base(th, lvl)
    p = Vector((x, y, z))
    if abs(dr) > 1e-9:
        p += glass_normal_xy(th, lvl) * dr
    return p


def is_inside_glass(x: float, y: float, lvl: int, margin: float = 0.0) -> bool:
    """Test whether (x, y) lies inside the smooth butterfly glass plan at level `lvl`."""
    # Solve parametric theta from (x, y) via Newton / angular angle estimate
    a = GLASS_A[lvl]
    if abs(x) >= a + margin:
        return False
    cx = max(-1.0, min(1.0, x / a))
    c_val = math.copysign(abs(cx) ** (1.0 / 0.86), cx)
    s_abs = math.sqrt(max(0.0, 1.0 - c_val * c_val))
    th = math.atan2(s_abs if y >= 0.0 else -s_abs, c_val)
    _, gy = _glass_xy_base(th, lvl)
    return abs(y) <= abs(gy) + margin


def wing_eave_z(th: float) -> float:
    """Gentle graceful butterfly roof eave wave: slightly proud over wings, softly dipped at waist."""
    c = math.cos(th)
    return WING_ROOF_EAVE_Z + 0.08 * (c * c - 0.5)


def wing_roof_dome_z(x: float, y: float) -> float:
    """Strictly convex twin butterfly-wing pillow domes flanking the central valley.

    Designed for generous 5-LOD PV clearance (`>= 13.0 mm` & negative skirt reveal down to LOD 4
    `ratio = 0.045`): gentle, strictly convex elliptical dome caps over left (`X = -12.4`) and
    right (`X = +12.4`) wings rising cleanly ~0.92 m above the overhanging roof eave.
    """
    # Compute normalized elliptical distance inside each wing dome
    # Broad proud butterfly-wing domes centered at (+-12.2, 0.0) so blue PV sweeps visibly in front elevation!
    z_base = WING_ROOF_EAVE_Z - 0.04
    ql = ((x + 12.20) / 7.75) ** 2 + (y / 11.10) ** 2
    qr = ((x - 12.20) / 7.75) ** 2 + (y / 11.10) ** 2
    hl = max(0.0, 1.0 - ql) ** 0.65 if ql < 1.0 else 0.0
    hr = max(0.0, 1.0 - qr) ** 0.65 if qr < 1.0 else 0.0
    dome_rise = (WING_DOME_PEAK_Z - z_base) * max(hl, hr)
    qc = (x / 7.20) ** 2 + (y / 7.60) ** 2
    hc = 0.24 * (max(0.0, 1.0 - qc) ** 1.2) if qc < 1.0 else 0.0
    return float(z_base + max(dome_rise, hc))


def center_cap_xy(th: float, scale: float = 1.0) -> tuple[float, float]:
    """Sculpted lotus/clover-flared oval planform for the elevated central solar crown cap!"""
    c, s = math.cos(th), math.sin(th)
    # Subtle 4-petal lotus flare matching ribbon_fan-clean.png's iconic central canopy!
    petal = 1.0 + 0.065 * math.cos(4.0 * th)
    rx = 5.55 * petal * scale
    ry = 8.45 * petal * scale
    return rx * c, ry * s


def center_dome_z(x: float, y: float) -> float:
    """Strictly convex elevated central solar crown pillow dome peaking cleanly at Z = 20.900 m!"""
    th = math.atan2(y / 8.45, x / 5.55)
    rx, ry = center_cap_xy(th, scale=1.0)
    r_max = math.hypot(rx, ry)
    r = math.hypot(x, y)
    u = min(1.0, r / max(0.5, r_max))
    # Smooth strictly convex cosine/ellipsoidal dome from eave (19.66 m) to apex (20.900 m)
    cap_h = CENTER_DOME_PEAK_Z - CENTER_CAP_EAVE_Z
    return float(CENTER_CAP_EAVE_Z + cap_h * (max(0.0, 1.0 - u * u) ** 0.68))


def ground_arch_spine(u: float, x_sign: float, y_sign: float):
    """Evaluate 3D spine point (x, y, z) and horizontal outward normal of the iconic twin ivory ground arches.

    u=0: merges tangentially into 2F balcony soffit right beside central glass cylinder (|X|=2.35 m)
    u=1: lands flush and solidly on the curved travertine ground apron (|X|=14.55 m, Z=0.0 m)
    """
    x = x_sign * (2.35 + u * (14.55 - 2.35))
    # Graceful parabolic arch curve: flat crown over lobby, curving cleanly downward onto apron
    z_top = FLOOR_Z[1] - 0.14
    z = 0.02 + (z_top - 0.02) * (1.0 - (u ** 2.45))
    # Y tracks cleanly inside the 1F travertine apron perimeter (zero protruding ski tips!)
    y_mag = 7.65 + 0.72 * math.sin(u * math.pi * 0.88) - 0.45 * (u ** 3.0)
    y = y_sign * y_mag
    n_out = Vector((0.20 * x_sign * (u ** 1.2), y_sign, 0.0)).normalized()
    return Vector((x, y, z)), n_out


def ground_arch_z_at_x(abs_x: float) -> float:
    """Exact height of the ground arch spine at horizontal coordinate |X|."""
    u = max(0.0, min(1.0, (abs_x - 2.35) / (14.55 - 2.35)))
    z_top = FLOOR_Z[1] - 0.14
    return 0.02 + (z_top - 0.02) * (1.0 - (u ** 2.45))


# ---------------------------------------------------------------------------
# Materials (ONLY existing 2K Poly Haven CC0 scans from G:/ExoluneAssets/arch-scans)
# ---------------------------------------------------------------------------
def build_fan_materials(scans: Path):
    """Build calibrated 2K PBR material kit.

    CRITICAL GATE: `ceramic` (`city_material="ceramic"`) is assigned SOLELY to
    `ribbon_roof_shell` (the PV-bearing 3-dome top roof shell!).
    Sculpted ivory balcony ribbons & ground arches use `ivory_ribbon` (`city_material="ivory_plaster"`)
    and interior walls/ceilings use `interior_plaster` (`city_material="ivory_plaster"`), guaranteeing
    unique material slot + sole `ceramic` user for 5-LOD `check_batch_lods` isolation!
    """
    mats = hst.build_materials(scans)

    # 1. SOLE `ceramic` material user = `ribbon_roof_shell` (PV-bearing 3-dome butterfly roof cap!)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.955, 0.930, 0.892), rough=0.35, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.028, tex_mix=0.07,
    )
    # 2. Matching sculpted satin-ivory facade ribbons & twin ground arches (distinct slot & role!)
    mats["ivory_ribbon"] = hst.make_pbr_material(
        "ivory_ribbon", "ivory_plaster", tint=(0.955, 0.930, 0.892), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.075,
    )
    # 3. Warm matte interior plaster walls & ceilings
    mats["plaster"] = hst.make_pbr_material(
        "interior_plaster", "ivory_plaster", tint=(0.942, 0.908, 0.852), rough=0.52, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.055, tex_mix=0.14,
    )
    # 4. Signature deep sea-teal concave balcony soffit undersides (#1f6b6e -> rich saturated coastal teal)
    mats["teal"] = hst.make_pbr_material(
        "teal", "teal", tint=(0.024, 0.205, 0.222), rough=0.34, metal=0.05,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.07, tex_mix=0.14,
    )
    # 5. Warm golden honey-cedar fluted vertical slats & top roof timber soffit
    mats["cedar"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.88, 0.56, 0.25), rough=0.45, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78,
    )
    mats["cedar_dark"] = hst.make_pbr_material(
        "cedar_shadow", "timber", tint=(0.42, 0.25, 0.13), rough=0.58, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.30, tex_mix=0.72,
    )
    # 6. Dressed warm sandstone ashlar limestone ground piers (2K sandstone_blocks_08)
    mats["ashlar"] = hst.make_pbr_material(
        "ashlar_stone", "stone", tint=(0.95, 0.89, 0.78), rough=0.76, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.46, tex_mix=0.84,
    )
    # 7. Buried hillside masonry plinth (2K rustic_stone_wall_02)
    mats["dark_stone"] = hst.make_pbr_material(
        "foundation_masonry", "stone", tint=(0.64, 0.60, 0.54), rough=0.86, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.50, tex_mix=0.88,
    )
    # 8. Rich dark tilled loam for perimeter balcony planter troughs (2K farm_soil)
    mats["soil"] = hst.make_pbr_material(
        "planter_soil", "soil", tint=(0.54, 0.43, 0.32), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.42, tex_mix=0.86,
    )
    # 9. Warm cream-ivory linen curtains (2K rough_linen)
    mats["linen"] = hst.make_pbr_material(
        "linen", "linen", tint=(0.95, 0.90, 0.82), rough=0.88, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.34, tex_mix=0.50,
    )
    # 10. Warm golden-amber architectural cove LED loops, sconces & circular ceiling halos
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.84, 0.54), rough=0.20, metal=0.0,
        emission=(1.0, 0.69, 0.31), emission_strength=9.8,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: Isolated Watertight 3-Dome PV Roof Shell (SOLE `ceramic` user!)
# ---------------------------------------------------------------------------
def build_pv_roof_shell(mats):
    """Build `ribbon_roof_shell` containing ONLY the PV-bearing sculpted butterfly top roof
    (left wing dome + right wing dome + elevated central lotus crown dome).

    Watertight, 0 boundary edges, 0 non-manifold edges, smooth convex domes with dense
    top-surface triangulation (~7,400 tris) so even LOD 4 decimation (0.045) preserves
    clean convex roof support with negative `sampled_skirt_z_mm` and >= 13 mm clearance!
    """
    bm = bmesh.new()

    # 1A. Main Butterfly Wing Roof Solid (outer overhanging fascia lip + smooth twin-wing top domes)
    n_seg = 84
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)
    n_rings = 18

    # Build top dome surface from (0, 0) out to butterfly perimeter (lvl=6, inset 0.14m inside rounded outer cheek)
    wing_rim_pts = []
    for th in thetas:
        p_out = outer_pt(th, 6, z=0.0, dr=0.0)
        n_out = outer_normal_xy(th, 6)
        p_rim = p_out - n_out * 0.14
        wing_rim_pts.append((p_rim.x, p_rim.y, p_out, n_out))

    center_v = bm.verts.new((0.0, 0.0, wing_roof_dome_z(0.0, 0.0)))
    dome_rings = []
    for ri in range(1, n_rings + 1):
        frac = ri / float(n_rings)
        # Slightly denser sampling near outer dome shoulders where PV perimeter skirts land
        u = 0.22 * math.sin(frac * math.pi * 0.5) + 0.78 * frac
        ring_v = []
        for rx, ry, _, _ in wing_rim_pts:
            px, py = rx * u, ry * u
            pz = wing_roof_dome_z(px, py)
            ring_v.append(bm.verts.new((px, py, pz)))
        dome_rings.append(ring_v)

    for k in range(n_seg):
        kn = (k + 1) % n_seg
        bm.faces.new((center_v, dome_rings[0][k], dome_rings[0][kn]))
    for ri in range(n_rings - 1):
        r0, r1 = dome_rings[ri], dome_rings[ri + 1]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    # Sculpted rounded white bullnose roof eave fascia welded directly to dome_rings[-1] and closed flat underneath!
    # 5 outer cheek rings going from top rim around the bullnose lip to the underside at Z = CEIL_Z[5] + 0.02
    fascia_rings = [dome_rings[-1]]
    for dr_off, dz_off in (
        (0.01, -0.055),
        (0.04, -0.155),
        (0.01, -0.255),
        (-0.14, -0.305),
    ):
        r_v = []
        for k, th in enumerate(thetas):
            _, _, p_out, n_out = wing_rim_pts[k]
            z_top = dome_rings[-1][k].co.z
            z_cur = max(CEIL_Z[5] + 0.01, z_top + dz_off)
            p_cur = p_out + n_out * dr_off + Z_AXIS * z_cur
            r_v.append(bm.verts.new(p_cur))
        fascia_rings.append(r_v)

    for ri in range(len(fascia_rings) - 1):
        r0, r1 = fascia_rings[ri], fascia_rings[ri + 1]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    # Close the butterfly wing roof underside cleanly into a single watertight solid (fan to center bottom!)
    bot_center_v = bm.verts.new((0.0, 0.0, CEIL_Z[5] + 0.02))
    bot_ring = fascia_rings[-1]
    for k in range(n_seg):
        kn = (k + 1) % n_seg
        bm.faces.new((bot_center_v, bot_ring[kn], bot_ring[k]))

    # 1B. Elevated Central Lotus Solar Crown Cap (watertight sculpted dome perched above 6F central drum!)
    nc_seg = 56
    c_thetas = np.linspace(0.0, math.tau, nc_seg, endpoint=False)
    nc_rings = 12

    c_rim_pts = [center_cap_xy(th, scale=0.96) for th in c_thetas]
    c_center_v = bm.verts.new((0.0, 0.0, center_dome_z(0.0, 0.0)))
    c_dome_rings = []
    for ri in range(1, nc_rings + 1):
        frac = ri / float(nc_rings)
        u = 0.18 * math.sin(frac * math.pi * 0.5) + 0.82 * frac
        rv = []
        for rx, ry in c_rim_pts:
            px, py = rx * u, ry * u
            pz = center_dome_z(px, py)
            rv.append(bm.verts.new((px, py, pz)))
        c_dome_rings.append(rv)

    for k in range(nc_seg):
        kn = (k + 1) % nc_seg
        bm.faces.new((c_center_v, c_dome_rings[0][k], c_dome_rings[0][kn]))
    for ri in range(nc_rings - 1):
        r0, r1 = c_dome_rings[ri], c_dome_rings[ri + 1]
        for k in range(nc_seg):
            kn = (k + 1) % nc_seg
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    # Sculpted lotus brow rim & recessed underside neck seating cleanly into main roof saddle!
    c_fascia = [c_dome_rings[-1]]
    for sc_f, z_f in (
        (1.00, CENTER_CAP_EAVE_Z - 0.045),
        (1.015, CENTER_CAP_EAVE_Z - 0.145),
        (0.99, CENTER_CAP_EAVE_Z - 0.245),
        (0.93, CENTER_CAP_EAVE_Z - 0.300),
        (0.68, CENTER_6F_CEIL_Z - 0.020),
        (0.60, WING_ROOF_EAVE_Z + 0.050),
    ):
        rv = []
        for th in c_thetas:
            px, py = center_cap_xy(th, scale=sc_f)
            rv.append(bm.verts.new((px, py, z_f)))
        c_fascia.append(rv)

    for ri in range(len(c_fascia) - 1):
        r0, r1 = c_fascia[ri], c_fascia[ri + 1]
        for k in range(nc_seg):
            kn = (k + 1) % nc_seg
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    c_bot_v = bm.verts.new((0.0, 0.0, WING_ROOF_EAVE_Z + 0.050))
    c_bot_ring = c_fascia[-1]
    for k in range(nc_seg):
        kn = (k + 1) % nc_seg
        bm.faces.new((c_bot_v, c_bot_ring[kn], c_bot_ring[k]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    shell = hst.link_mesh(
        "ribbon_roof_shell", bm, mats["shell"],
        smooth=True, sharp_deg=44.0, uv_scale=0.30,
    )

    # Apply Class-A shell_finish fairing (repaired isolated tips + smooth tangent-continuous normals)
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
    print(f"Class-A ribbon_roof_shell (SOLE ceramic): {len(mesh.loop_triangles)} tris, fairing={finish_report}", flush=True)
    return shell, finish_report


# ---------------------------------------------------------------------------
# Stage 2: Coupled 3-Dome Solar PV Roof Laminates + 5-LOD Preflight (down to 0.045!)
# ---------------------------------------------------------------------------
def build_pv_laminates(shell_obj, mats):
    """Fit 3 coupled curved blue monocrystalline solar PV domes (`pv_left`, `pv_center`, `pv_right`)
    via `roof_laminate.py` and verify >= 13.0 mm clearance across ALL 5 LODs (including 0.045!)."""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_wing_dome(sign_x: float, step: float = 0.085):
        cx = sign_x * 12.25
        pts = []
        for x in np.arange(cx - 6.8, cx + 6.8, step):
            if sign_x < 0 and x > -6.15:
                continue
            if sign_x > 0 and x < 6.15:
                continue
            for y in np.arange(-10.5, 10.5, step):
                if ((x - cx) / 6.70) ** 2 + (y / 9.80) ** 2 > 1.0:
                    continue
                # Ensure clean >= 0.72 m ceramic collar inset inside butterfly outer eave
                th = math.atan2(y, x)
                ox, oy = _outer_xy_base(th, 6)
                if math.hypot(x, y) > math.hypot(ox, oy) - 0.72:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), CENTER_DOME_PEAK_Z + 5.0)), -Z_AXIS, 12.0)
                if p is not None and WING_ROOF_EAVE_Z - 0.12 < p.z < WING_DOME_PEAK_Z + 0.25 and n.z > 0.76:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    def sample_center_dome(step: float = 0.085):
        pts = []
        for x in np.arange(-4.8, 4.8, step):
            for y in np.arange(-7.6, 7.6, step):
                if (x / 4.65) ** 2 + (y / 7.15) ** 2 > 1.0:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), CENTER_DOME_PEAK_Z + 5.0)), -Z_AXIS, 10.0)
                if p is not None and CENTER_CAP_EAVE_Z - 0.05 < p.z < CENTER_DOME_PEAK_Z + 0.25 and n.z > 0.74:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    pts_left = sample_wing_dome(-1.0)
    pts_center = sample_center_dome()
    pts_right = sample_wing_dome(+1.0)

    specs = []
    preflight_lods = []
    parts = [bmesh.new(), bmesh.new()]

    field_defs = [
        ("pv_left", pts_left, (WING_ROOF_EAVE_Z - 0.30, WING_DOME_PEAK_Z + 0.45), 0.24, 52, 7),
        ("pv_center", pts_center, (CENTER_CAP_EAVE_Z - 0.25, CENTER_DOME_PEAK_Z + 0.45), 0.24, 44, 6),
        ("pv_right", pts_right, (WING_ROOF_EAVE_Z - 0.30, WING_DOME_PEAK_Z + 0.45), 0.24, 52, 7),
    ]

    for key, points, band, inset, n_seg, rings in field_defs:
        print(f"  PV [{key}]: {len(points)} sampled dome points", flush=True)
        field = roof_laminate.fit(points, tree, band, inset, n_seg, rings)
        field["name"] = key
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

    # Inline 5-LOD decimation preflight on exact city cook ladder [1.0, 0.60, 0.30, 0.12, 0.045]
    for level, ratio in ((1, 0.60), (2, 0.30), (3, 0.12), (4, 0.045)):
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
        bpy.context.collection.objects.link(dup)
        bpy.context.view_layer.objects.active = dup
        weld = dup.modifiers.new("W", "WELD")
        weld.merge_threshold = 1e-6
        bpy.ops.object.modifier_apply(modifier=weld.name)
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
            print(
                f"  ROOF preflight {field['name']:9s} LOD{level} (r={ratio}): "
                f"clr={clr*1000:.1f}mm corr={rep['correction_m']*1000:.1f}mm",
                flush=True,
            )
            if clr < 0.013:
                raise ValueError(f"PV {field['name']} LOD{level} clearance < 13mm: {clr*1000:.2f}mm")
            preflight_lods.append({"field": field["name"], "lod": level, "clearance_m": clr})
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
# Stage 3: Sculpted Ivory Stacked Fan Ribbons (2F..6F) & Twin Ground Arches
#          (distinct `ivory_ribbon` material -> keeps `ribbon_roof_shell` SOLE `ceramic`!)
# ---------------------------------------------------------------------------
def build_sculpted_ribbons_and_arches(mats):
    bm_rib = bmesh.new()
    n_seg = 64
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    # 1. Five dramatic outward-flaring cantilevered bullnose butterfly balcony ribbons (2F..6F)
    for lvl_idx in range(1, 6):
        z_top = FLOOR_Z[lvl_idx] - 0.006   # 6 mm below timber deck / oak so zero z-fighting!
        z_bot = CEIL_Z[lvl_idx - 1]
        sections = []
        for th in thetas:
            p_out = outer_pt(th, lvl_idx, z=0.0, dr=0.0)
            p_in = glass_pt(th, lvl_idx, z=0.0, dr=-0.20)
            n_out = outer_normal_xy(th, lvl_idx)
            # Sleek rounded airfoil/bullnose ivory ribbon brow (stops cleanly 6 cm inside timber deck & teal soffit
            # so zero hidden sandwiched top/bottom slab cavities waste UV1 lightmap space!)
            profile_pts = [
                p_out - n_out * 0.30 + Z_AXIS * z_top,
                p_out - n_out * 0.04 + Z_AXIS * (z_top - 0.024),
                p_out + n_out * 0.04 + Z_AXIS * (z_top - 0.092),
                p_out + n_out * 0.02 + Z_AXIS * (z_bot + 0.085),
                p_out - n_out * 0.07 + Z_AXIS * (z_bot + 0.014),
                p_out - n_out * 0.22 + Z_AXIS * (z_bot - 0.018),
                p_out - n_out * 0.40 + Z_AXIS * (z_bot + 0.014),
                p_out - n_out * 0.34 + Z_AXIS * (z_top - 0.030),
            ]
            sections.append(profile_pts)
        sj.sweep(bm_rib, sections, loop=True, closed=True, cap=False)

    # 2. Four dramatic sculpted parabolic ivory ground arches (Front-West, Front-East, Rear-West, Rear-East)
    #    Sweeping seamlessly out of the 2F ribbon lip down to ground plinth at X = +-15.82 m!
    n_arch = 24
    u_vals = np.linspace(0.0, 1.0, n_arch)
    for y_sign in (-1.0, 1.0):
        for x_sign in (-1.0, 1.0):
            spine = [ground_arch_spine(float(u), x_sign, y_sign) for u in u_vals]
            a_secs = []
            for i, (p, n_out) in enumerate(spine):
                u = float(u_vals[i])
                p_prev = spine[max(0, i - 1)][0]
                p_next = spine[min(n_arch - 1, i + 1)][0]
                tang = (p_next - p_prev).normalized()
                # Radial-in-facade normal perpendicular to arch curve & outward normal
                bino = n_out.cross(tang)
                if bino.length < 1e-4:
                    bino = Z_AXIS
                else:
                    bino.normalize()
                if bino.z < 0:
                    bino = -bino
                n_loc = tang.cross(bino).normalized()
                if n_loc.dot(n_out) < 0:
                    n_loc = -n_loc

                # Sculptural airfoil arch blade: sleek at crown merging into 2F ribbon, cleanly seated at foot!
                half_h = 0.22 + 0.34 * (u ** 1.25)
                d_out = 0.30 + 0.14 * (u ** 0.8)
                d_in = 0.50 + 0.26 * (u ** 1.1)
                ring = []
                for k in range(10):
                    ang = k * math.tau / 10.0
                    ca, sa = math.cos(ang), math.sin(ang)
                    sx = math.copysign(abs(ca) ** 0.72, ca)
                    sy = math.copysign(abs(sa) ** 0.72, sa)
                    dn = d_out * sy if sy >= 0 else d_in * sy
                    pt = p + bino * (half_h * sx) + n_loc * dn
                    # Clamp top flush into 2F slab lip & bottom strictly flush at Z = 0.0 (ground plinth)!
                    if u < 0.25 and pt.z > FLOOR_Z[1] - 0.03:
                        pt.z = FLOOR_Z[1] - 0.03
                    if pt.z < 0.0:
                        pt.z = 0.0
                    ring.append(pt)
                a_secs.append(ring)
            sj.sweep(bm_rib, a_secs, loop=False, closed=True, cap=True)

    # 3. Sculpted outer-wing curved vertical fin struts beneath 2F outer tips (X = +-15.3 m, Y = 0)
    #    giving strong architectural grounding to the far wing tips on 360-deg side elevations!
    for x_sign in (-1.0, 1.0):
        n_z = 10
        p_secs = []
        for iz in range(n_z):
            t = iz / float(n_z - 1)
            z = Z_APRON - 0.04 + t * (FLOOR_Z[1] - 0.04 - (Z_APRON - 0.04))
            rx = 14.35 + 1.45 * (t ** 1.65)
            wy = 0.65 + 1.15 * (t ** 1.8)
            wx = 0.32 + 0.34 * (t ** 1.6)
            ring = []
            for k in range(10):
                ang = k * math.tau / 10.0
                ring.append(Vector((x_sign * (rx + wx * math.cos(ang)), wy * math.sin(ang), z)))
            p_secs.append(ring)
        sj.sweep(bm_rib, p_secs, loop=False, closed=True, cap=True)

    bmesh.ops.recalc_face_normals(bm_rib, faces=bm_rib.faces)
    obj = hst.link_mesh(
        "ribbon_facade_ribbons", bm_rib, mats["ivory_ribbon"],
        smooth=True, sharp_deg=44.0, uv_scale=0.32,
    )
    return [obj]


# ---------------------------------------------------------------------------
# Stage 4: Deep Teal Soffits, Top Timber Soffit, Continuous Cove LEDs,
#          6-Tier Planar Glazing, Fluted Cedar Piers, Ashlar Stone Piers,
#          Balustrades, Planters & Interactive Doors #1, #3, #4
# ---------------------------------------------------------------------------
def build_exterior_envelope_and_doors(mats, out_dir: Path):
    bm_teal = bmesh.new()
    bm_roof_wood = bmesh.new()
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
    planter_beds = []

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
    # A. Signature Deep Sea-Teal Balcony Soffits (2F..6F) + Warm Timber Top Roof Soffit +
    #    Continuous Glowing Warm-Amber Cove LED Loops under EVERY wing overhang!
    # ------------------------------------------------------------------
    n_seg = 52
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)
    for lvl_idx in range(1, 7):
        is_roof = (lvl_idx == 6)
        bm_sof = bm_roof_wood if is_roof else bm_teal
        z_sof = CEIL_Z[lvl_idx - 1]
        sof_in_v, sof_out_v = [], []
        led_secs = []
        for th in thetas:
            p_in = glass_pt(th, min(lvl_idx, 5), z=0.0, dr=-0.04)
            p_out = outer_pt(th, lvl_idx, z=0.0, dr=0.0)
            n_out = outer_normal_xy(th, lvl_idx)
            p_rim = p_out - n_out * 0.24
            sof_in_v.append(bm_sof.verts.new(p_in + Z_AXIS * (z_sof + 0.008)))
            sof_out_v.append(bm_sof.verts.new(p_rim + Z_AXIS * (z_sof - 0.022)))
            # Continuous recessed golden cove LED ribbon running cleanly inside every balcony & roof brow!
            p_led = p_out - n_out * 0.14
            led_secs.append([
                p_led - n_out * 0.032 + Z_AXIS * (z_sof - 0.030),
                p_led + n_out * 0.032 + Z_AXIS * (z_sof - 0.030),
                p_led + n_out * 0.032 + Z_AXIS * (z_sof - 0.010),
                p_led - n_out * 0.032 + Z_AXIS * (z_sof - 0.010),
            ])
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm_sof.faces.new((sof_out_v[k], sof_in_v[k], sof_in_v[kn], sof_out_v[kn]))
        sj.sweep(bm_led, led_secs, loop=True, closed=True, cap=False)

    # Warm ribbed timber underside + glowing cove LED loop under the elevated central lotus cap!
    nc_seg = 48
    c_thetas = np.linspace(0.0, math.tau, nc_seg, endpoint=False)
    c_in_v, c_out_v, c_led_secs = [], [], []
    for th in c_thetas:
        x_in, y_in = center_cap_xy(th, scale=0.66)
        x_out, y_out = center_cap_xy(th, scale=0.92)
        c_in_v.append(bm_roof_wood.verts.new((x_in, y_in, CENTER_6F_CEIL_Z - 0.010)))
        c_out_v.append(bm_roof_wood.verts.new((x_out, y_out, CENTER_CAP_EAVE_Z - 0.305)))
        xl, yl = center_cap_xy(th, scale=0.89)
        d_rad = Vector((xl, yl, 0.0)).normalized()
        pl = Vector((xl, yl, CENTER_CAP_EAVE_Z - 0.315))
        c_led_secs.append([
            pl - d_rad * 0.032 - Z_AXIS * 0.012,
            pl + d_rad * 0.032 - Z_AXIS * 0.012,
            pl + d_rad * 0.032 + Z_AXIS * 0.010,
            pl - d_rad * 0.032 + Z_AXIS * 0.010,
        ])
    for k in range(nc_seg):
        kn = (k + 1) % nc_seg
        bm_roof_wood.faces.new((c_out_v[k], c_in_v[k], c_in_v[kn], c_out_v[kn]))
    sj.sweep(bm_led, c_led_secs, loop=True, closed=True, cap=False)

    # Continuous glowing golden LED rib tracing the lower underside curve of all 4 ground arches!
    u_led = np.linspace(0.04, 0.98, 22)
    for y_sign in (-1.0, 1.0):
        for x_sign in (-1.0, 1.0):
            spine = [ground_arch_spine(float(u), x_sign, y_sign) for u in u_led]
            a_leds = []
            for i, (p, n_out) in enumerate(spine):
                u = float(u_led[i])
                p_prev = spine[max(0, i - 1)][0]
                p_next = spine[min(len(spine) - 1, i + 1)][0]
                tang = (p_next - p_prev).normalized()
                bino = n_out.cross(tang).normalized()
                if bino.z < 0:
                    bino = -bino
                half_h = 0.22 + 0.44 * (u ** 1.35)
                q = p - bino * (half_h * 0.96) + n_out * 0.14
                a_leds.append([
                    q - n_out * 0.026 - bino * 0.018,
                    q + n_out * 0.026 - bino * 0.018,
                    q + n_out * 0.026 + bino * 0.018,
                    q - n_out * 0.026 + bino * 0.018,
                ])
            sj.sweep(bm_led, a_leds, loop=False, closed=True, cap=True)

    # ------------------------------------------------------------------
    # B. Ground Floor (1F): Dressed Sandstone Ashlar Piers + Sconces +
    #    Vertical Fluted Timber Arch Spandrels + Wide Glazed Lobby + Interactive `main_entry`
    # ------------------------------------------------------------------
    z_l1_bot = Z_APRON
    z_l1_top = CEIL_Z[0] + 0.02
    z_l1_h = z_l1_top - z_l1_bot

    for y_sign in (-1.0, 1.0):
        out_n = Vector((0.0, y_sign, 0.0))
        u_dir = Vector((1.0, 0.0, 0.0))
        for x_sign in (-1.0, 1.0):
            # 1. Dressed warm sandstone ashlar pier flanking the wide glazed lobby (|X| = 8.20..10.10 m)
            x_pier = x_sign * 9.15
            z_pier_top = min(z_l1_top, ground_arch_z_at_x(8.40) + 0.12)
            h_pier = z_pier_top - z_l1_bot
            c_pier = Vector((x_pier, y_sign * (abs(LOBBY_Y) + 0.16), z_l1_bot + 0.5 * h_pier))
            add_oriented_box(bm_ashlar, c_pier, u_dir, out_n, w=1.92, d=0.92, h=h_pier)
            # Sleek bronze bi-directional architectural wall sconce centered on each sandstone pier!
            sc_p = Vector((x_pier, y_sign * (abs(LOBBY_Y) + 0.66), 2.02))
            add_oriented_box(bm_frame, sc_p, u_dir, out_n, w=0.16, d=0.11, h=0.38)
            add_oriented_box(bm_led, sc_p + Z_AXIS * 0.21, u_dir, out_n, w=0.14, d=0.09, h=0.045)
            add_oriented_box(bm_led, sc_p - Z_AXIS * 0.21, u_dir, out_n, w=0.14, d=0.09, h=0.045)

            # 2. Vertical fluted honey-cedar timber slats filling the outer arch spandrel (|X| = 10.10..13.85 m!)
            slat_xs = np.linspace(10.22, 13.75, 14)
            # Dark roasted cedar shadow backing panel contoured smoothly under the arch!
            back_secs = []
            for sx_abs in np.linspace(10.10, 13.95, 9):
                z_arch = max(z_l1_bot + 0.25, ground_arch_z_at_x(float(sx_abs)) + 0.08)
                p_b = Vector((x_sign * float(sx_abs), y_sign * (abs(LOBBY_Y) + 0.12), 0.0))
                back_secs.append([
                    p_b - out_n * 0.24 + Z_AXIS * (z_l1_bot - 0.02),
                    p_b + out_n * 0.14 + Z_AXIS * (z_l1_bot - 0.02),
                    p_b + out_n * 0.14 + Z_AXIS * z_arch,
                    p_b - out_n * 0.24 + Z_AXIS * z_arch,
                ])
            sj.sweep(bm_cedar_back, back_secs, loop=False, closed=True, cap=True)
            for sx_abs in slat_xs:
                z_arch = ground_arch_z_at_x(float(sx_abs))
                sh = z_arch - z_l1_bot + 0.06
                if sh < 0.28:
                    continue
                c_sl = Vector((x_sign * float(sx_abs), y_sign * (abs(LOBBY_Y) + 0.31), z_l1_bot + 0.5 * sh))
                add_oriented_box(bm_cedar, c_sl, u_dir, out_n, w=0.135, d=0.11, h=sh)

    # Wide Front (-Y) Glazed Lobby Curtain Wall (X in [-8.15, +8.15] at Y = LOBBY_Y = -7.50)
    # 10 crisp vertical bays with central interactive `main_entry` at [-0.78, +0.78]!
    front_xs = [-LOBBY_HALF_W, -6.45, -4.55, -2.55, -MAIN_DOOR_W * 0.5,
                MAIN_DOOR_W * 0.5, 2.55, 4.55, 6.45, LOBBY_HALF_W]
    out_south = Vector((0.0, -1.0, 0.0))
    add_oriented_box(bm_frame, Vector((0.0, LOBBY_Y, z_l1_top - 0.035)), Vector((1, 0, 0)), out_south,
                     w=2.0 * LOBBY_HALF_W + 0.14, d=0.14, h=0.09)
    add_oriented_box(bm_frame, Vector((0.0, LOBBY_Y, z_l1_bot + 0.025)), Vector((1, 0, 0)), out_south,
                     w=2.0 * LOBBY_HALF_W + 0.14, d=0.14, h=0.05)
    for xk in front_xs:
        add_mullion((xk, LOBBY_Y, z_l1_bot), (xk, LOBBY_Y, z_l1_top), half_w=0.038, half_d=0.064, normal_dir=out_south)

    # Door transom header at Z = z_l1_bot + MAIN_DOOR_H (= 2.74 m) + brushed-steel threshold plate
    z_door_top = z_l1_bot + MAIN_DOOR_H
    add_oriented_box(bm_frame, Vector((0.0, LOBBY_Y, z_door_top + 0.03)), Vector((1, 0, 0)), out_south,
                     w=MAIN_DOOR_W + 0.08, d=0.14, h=0.068)
    add_oriented_box(bm_steel, Vector((0.0, LOBBY_Y, z_l1_bot + 0.008)), Vector((1, 0, 0)), out_south,
                     w=MAIN_DOOR_W + 0.14, d=0.30, h=0.014)

    for bi in range(len(front_xs) - 1):
        x0, x1 = front_xs[bi], front_xs[bi + 1]
        if bi == 4:
            # Transom glass ABOVE interactive `main_entry` door (Z = z_door_top+0.06 .. z_l1_top-0.06)
            bm_glass.faces.new((
                bm_glass.verts.new((x0 + 0.03, LOBBY_Y, z_door_top + 0.06)),
                bm_glass.verts.new((x1 - 0.03, LOBBY_Y, z_door_top + 0.06)),
                bm_glass.verts.new((x1 - 0.03, LOBBY_Y, z_l1_top - 0.06)),
                bm_glass.verts.new((x0 + 0.03, LOBBY_Y, z_l1_top - 0.06)),
            ))
            continue
        bm_glass.faces.new((
            bm_glass.verts.new((x0 + 0.03, LOBBY_Y, z_l1_bot + 0.04)),
            bm_glass.verts.new((x1 - 0.03, LOBBY_Y, z_l1_bot + 0.04)),
            bm_glass.verts.new((x1 - 0.03, LOBBY_Y, z_l1_top - 0.06)),
            bm_glass.verts.new((x0 + 0.03, LOBBY_Y, z_l1_top - 0.06)),
        ))

    # --- INTERACTIVE DOOR #1: `main_entry` (Hinged bronze/cedar & glass grand lobby portal!) ---
    bm_d1_wood = bmesh.new()
    bm_d1_frame = bmesh.new()
    bm_d1_glass = bmesh.new()
    bm_d1_led = bmesh.new()
    bm_d1_steel = bmesh.new()
    dw1, dh1 = MAIN_DOOR_W - 0.04, MAIN_DOOR_H - 0.015
    d1_c = Vector((0.0, LOBBY_Y, z_l1_bot + 0.012))
    add_oriented_box(bm_d1_frame, d1_c + Vector((-dw1 * 0.46, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.10, 0.065, dh1)
    add_oriented_box(bm_d1_frame, d1_c + Vector((dw1 * 0.46, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.10, 0.065, dh1)
    add_oriented_box(bm_d1_frame, d1_c + Vector((0.0, 0.0, 0.06)), Vector((1, 0, 0)), out_south, dw1, 0.065, 0.12)
    add_oriented_box(bm_d1_frame, d1_c + Vector((0.0, 0.0, dh1 - 0.05)), Vector((1, 0, 0)), out_south, dw1, 0.065, 0.10)
    add_oriented_box(bm_d1_wood, d1_c + Vector((dw1 * 0.25, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.40, 0.058, dh1 - 0.18)
    for sign in (-1.0, 1.0):
        add_oriented_box(bm_d1_led, d1_c + Vector((dw1 * 0.05, sign * 0.034, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.018, 0.008, dh1 - 0.24)
        hx = -dw1 * 0.26
        add_oriented_box(bm_d1_steel, d1_c + Vector((hx, sign * 0.072, DOOR_HANDLE_H)), Vector((1, 0, 0)), out_south, 0.022, 0.020, 0.70)
        for dz in (-0.26, 0.26):
            add_oriented_box(bm_d1_steel, d1_c + Vector((hx, sign * 0.048, DOOR_HANDLE_H + dz)), Vector((1, 0, 0)), out_south, 0.016, 0.048, 0.016)
    bm_d1_glass.faces.new((
        bm_d1_glass.verts.new(d1_c + Vector((-dw1 * 0.41, 0.0, 0.12))),
        bm_d1_glass.verts.new(d1_c + Vector((dw1 * 0.04, 0.0, 0.12))),
        bm_d1_glass.verts.new(d1_c + Vector((dw1 * 0.04, 0.0, dh1 - 0.10))),
        bm_d1_glass.verts.new(d1_c + Vector((-dw1 * 0.41, 0.0, dh1 - 0.10))),
    ))
    d1_piv = Vector((MAIN_DOOR_W * 0.5, LOBBY_Y, z_l1_bot))
    d1_yaw = math.pi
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
        "swing_deg": -94.0,
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[-round(MAIN_DOOR_W * 0.5, 4), round(LOBBY_Y, 4)], [round(MAIN_DOOR_W * 0.5, 4), round(LOBBY_Y, 4)]],
        "z_range": [round(z_l1_bot, 3), round(z_door_top, 3)],
        "interact_radius": 2.6, "sky_vis": 0.78, "warm_lamp": 0.35, "ao": 0.90,
    })

    # Rear (+Y) Wide Glazed Atrium Curtain Wall (matching front 10-bay rhythm!)
    out_north = Vector((0.0, 1.0, 0.0))
    add_oriented_box(bm_frame, Vector((0.0, -LOBBY_Y, z_l1_top - 0.035)), Vector((1, 0, 0)), out_north,
                     w=2.0 * LOBBY_HALF_W + 0.14, d=0.14, h=0.09)
    add_oriented_box(bm_frame, Vector((0.0, -LOBBY_Y, z_l1_bot + 0.025)), Vector((1, 0, 0)), out_north,
                     w=2.0 * LOBBY_HALF_W + 0.14, d=0.14, h=0.05)
    for xk in front_xs:
        add_mullion((xk, -LOBBY_Y, z_l1_bot), (xk, -LOBBY_Y, z_l1_top), half_w=0.036, half_d=0.060, normal_dir=out_north)
    for bi in range(len(front_xs) - 1):
        x0, x1 = front_xs[bi], front_xs[bi + 1]
        bm_glass.faces.new((
            bm_glass.verts.new((x1 - 0.03, -LOBBY_Y, z_l1_bot + 0.04)),
            bm_glass.verts.new((x0 + 0.03, -LOBBY_Y, z_l1_bot + 0.04)),
            bm_glass.verts.new((x0 + 0.03, -LOBBY_Y, z_l1_top - 0.06)),
            bm_glass.verts.new((x1 - 0.03, -LOBBY_Y, z_l1_top - 0.06)),
        ))

    # East & West Curved Ground Social Lounge Glazing connecting front & rear arch spandrels cleanly!
    for a0_deg, a1_deg, nb in [(-46.0, 46.0, 6), (134.0, 226.0, 6)]:
        angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), nb + 1)
        top_r, bot_r = [], []
        for th in angs:
            p = glass_pt(th, 0, z=0.0)
            n_out = glass_normal_xy(th, 0)
            add_mullion(p + Z_AXIS * z_l1_bot, p + Z_AXIS * z_l1_top, half_w=0.032, half_d=0.054, normal_dir=n_out)
            top_r.append([p + n_out * dn + Z_AXIS * (z_l1_top + dz) for dn, dz in ((-0.058, -0.06), (0.058, -0.06), (0.058, 0.02), (-0.058, 0.02))])
            bot_r.append([p + n_out * dn + Z_AXIS * (z_l1_bot + dz) for dn, dz in ((-0.058, -0.01), (0.058, -0.01), (0.058, 0.05), (-0.058, 0.05))])
        sj.sweep(bm_frame, top_r)
        sj.sweep(bm_frame, bot_r)
        for k in range(nb):
            p0, p1 = glass_pt(angs[k], 0), glass_pt(angs[k + 1], 0)
            bm_glass.faces.new((
                bm_glass.verts.new(p0 + Z_AXIS * (z_l1_bot + 0.04)),
                bm_glass.verts.new(p1 + Z_AXIS * (z_l1_bot + 0.04)),
                bm_glass.verts.new(p1 + Z_AXIS * (z_l1_top - 0.06)),
                bm_glass.verts.new(p0 + Z_AXIS * (z_l1_top - 0.06)),
            ))

    # Closing return cheeks uniting sandstone piers seamlessly with side curved ground glazing
    for x_sign in (-1.0, 1.0):
        for y_sign in (-1.0, 1.0):
            p_pier = Vector((x_sign * 10.05, y_sign * (abs(LOBBY_Y) + 0.02), 0.0))
            a_end = math.radians(-46.0 if (x_sign > 0 and y_sign < 0) else
                                 46.0 if (x_sign > 0 and y_sign > 0) else
                                 134.0 if (x_sign < 0 and y_sign > 0) else 226.0)
            p_side = glass_pt(a_end, 0, z=0.0)
            tang = (p_side - p_pier).normalized()
            n_out = Vector((tang.y, -tang.x, 0.0)).normalized()
            if n_out.dot(Vector((x_sign, y_sign, 0.0))) < 0:
                n_out = -n_out
            mid = 0.5 * (p_pier + p_side)
            add_oriented_box(bm_cedar_back, mid + Z_AXIS * (z_l1_bot + 0.5 * z_l1_h), tang, n_out,
                             w=(p_side - p_pier).length + 0.18, d=0.24, h=z_l1_h)

    # ------------------------------------------------------------------
    # C. Upper 5 Storeys (2F..6F): Warm Timber Balcony Decks, Fluted Cedar Shoulder Piers,
    #    Planar-per-Bay Panoramic Glazing + Central Glazed Lift Cylinder,
    #    Interactive Sliding Balcony Doors (2F East & 3F West), Wing Glass Balustrades, & Planters
    # ------------------------------------------------------------------
    for lvl_idx in range(1, 6):
        zf = FLOOR_Z[lvl_idx]
        zc = CEIL_Z[lvl_idx]
        fh = zc - zf

        # 1. Single-sided upward warm timber balcony walkway deck (overlaps glass line cleanly by 12 cm!)
        d_in_v = [bm_balc_deck.verts.new(glass_pt(th, lvl_idx, z=zf - 0.002, dr=-0.12)) for th in thetas]
        d_out_v = [bm_balc_deck.verts.new(outer_pt(th, lvl_idx, z=zf - 0.002, dr=-0.24)) for th in thetas]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm_balc_deck.faces.new((d_in_v[k], d_out_v[k], d_out_v[kn], d_in_v[kn]))

        # 2. Eight fluted vertical honey-cedar wing shoulder piers around 360 deg
        for a0_deg, a1_deg in CEDAR_PIER_SPANS:
            angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), 5)
            back_secs = []
            for th in angs:
                p = glass_pt(th, lvl_idx, z=0.0)
                n_out = glass_normal_xy(th, lvl_idx)
                back_secs.append([
                    p - n_out * 0.16 + Z_AXIS * (zf - 0.01),
                    p + n_out * 0.04 + Z_AXIS * (zf - 0.01),
                    p + n_out * 0.04 + Z_AXIS * (zc + 0.02),
                    p - n_out * 0.16 + Z_AXIS * (zc + 0.02),
                ])
            sj.sweep(bm_cedar_back, back_secs, loop=False, closed=True, cap=True)
            for th_s in np.linspace(math.radians(a0_deg + 0.8), math.radians(a1_deg - 0.8), 5):
                p = glass_pt(th_s, lvl_idx, z=zf + 0.5 * fh)
                n_out = glass_normal_xy(th_s, lvl_idx)
                tang = Z_AXIS.cross(n_out).normalized()
                add_oriented_box(bm_cedar, p + n_out * 0.085, tang, n_out, w=0.145, d=0.088, h=fh + 0.01)

        # 3. Eight panoramic curved glazed expanses (strictly planar per bay!)
        #    Central front/rear cylinder bays (arc_i in (0, 4)) rise taller on 6F right into the elevated lotus cap!
        for arc_i, (a0_deg, a1_deg, nb) in enumerate(GLAZING_ARCS):
            is_central_cyl = (arc_i in (0, 4))
            zc_arc = (CENTER_6F_CEIL_Z if (lvl_idx == 5 and is_central_cyl) else zc)

            if lvl_idx == 1 and arc_i == 1:
                # 2F East-Front wing: align sliding balcony door bay cleanly to SLIDE_2F_A0..A1!
                ang_degs = [-66.0, SLIDE_2F_A0, SLIDE_2F_A1, -37.5, -30.0]
                slide_bay = 1
                door_id = "balcony_2f_slide"
                slide_dir_sign = +1.0  # Slides cleanly east behind adjacent fixed bay (-45..-37.5)
            elif lvl_idx == 2 and arc_i == 7:
                # 3F West-Front wing: align sliding balcony door bay cleanly to SLIDE_3F_A0..A1!
                ang_degs = [-150.0, -142.5, SLIDE_3F_A0, SLIDE_3F_A1, -114.0]
                slide_bay = 2
                door_id = "balcony_3f_slide"
                slide_dir_sign = -1.0  # Slides cleanly west behind adjacent fixed bay (-142.5..-135)
            else:
                ang_degs = list(np.linspace(a0_deg, a1_deg, nb + 1))
                slide_bay = -1
                door_id = None
                slide_dir_sign = 1.0

            angs = [math.radians(a) for a in ang_degs]
            top_r, bot_r = [], []
            for th in angs:
                p = glass_pt(th, lvl_idx, z=0.0)
                n_out = glass_normal_xy(th, lvl_idx)
                add_mullion(p + Z_AXIS * (zf - 0.01), p + Z_AXIS * (zc_arc + 0.02),
                            half_w=0.030, half_d=0.052, normal_dir=n_out)
                top_r.append([p + n_out * dn + Z_AXIS * (zc_arc + dz) for dn, dz in ((-0.054, -0.05), (0.054, -0.05), (0.054, 0.03), (-0.054, 0.03))])
                bot_r.append([p + n_out * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.054, -0.02), (0.054, -0.02), (0.054, 0.04), (-0.054, 0.04))])
            sj.sweep(bm_frame, top_r)
            sj.sweep(bm_frame, bot_r)

            for k in range(len(angs) - 1):
                p0 = glass_pt(angs[k], lvl_idx, z=0.0)
                p1 = glass_pt(angs[k + 1], lvl_idx, z=0.0)
                if k == slide_bay and door_id is not None:
                    tang = (p1 - p0).normalized()
                    out_n = Vector((tang.y, -tang.x, 0.0)).normalized()
                    if out_n.dot(0.5 * (p0 + p1)) < 0:
                        out_n = -out_n
                    z_sd_top = zf + 2.30
                    mid_s = 0.5 * (p0 + p1)
                    add_oriented_box(bm_frame, mid_s + Z_AXIS * (z_sd_top + 0.025), tang, out_n,
                                     w=(p1 - p0).length + 0.06, d=0.11, h=0.055)
                    bm_glass.faces.new((
                        bm_glass.verts.new(p0 + Z_AXIS * (z_sd_top + 0.05)),
                        bm_glass.verts.new(p1 + Z_AXIS * (z_sd_top + 0.05)),
                        bm_glass.verts.new(p1 + Z_AXIS * (zc_arc - 0.04)),
                        bm_glass.verts.new(p0 + Z_AXIS * (zc_arc - 0.04)),
                    ))
                    for d_tr in (-0.055, 0.055):
                        hst.add_beam(bm_steel, p0 + out_n * d_tr + Z_AXIS * (zf + 0.004),
                                     p1 + out_n * d_tr + Z_AXIS * (zf + 0.004), 0.012, 0.004)
                    bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                        p0, p1, zf, z_sd_top, out_n, track_offset=-0.055,
                        handle_height=DOOR_HANDLE_H, handle_side=(0.22 if slide_dir_sign > 0 else 0.78),
                    )
                    s_piv = Vector((p0.x, p0.y, zf))
                    s_yaw = math.atan2(tang.y, tang.x)
                    s_slide = (p1 - p0) * (0.92 * slide_dir_sign)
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
                        "interact_radius": 2.6, "sky_vis": 0.82, "warm_lamp": 0.30, "ao": 0.90,
                    })
                    continue

                bm_glass.faces.new((
                    bm_glass.verts.new(p0 + Z_AXIS * (zf + 0.03)),
                    bm_glass.verts.new(p1 + Z_AXIS * (zf + 0.03)),
                    bm_glass.verts.new(p1 + Z_AXIS * (zc_arc - 0.04)),
                    bm_glass.verts.new(p0 + Z_AXIS * (zc_arc - 0.04)),
                ))

        # 4. Sweeping curved glass balustrades (H = 1.05 m) wrapping BOTH butterfly wings cleanly
        #    (terminating cleanly against the central cylindrical glazed lift atrium column!)
        for wing_a0, wing_a1 in ((-76.0, 76.0), (104.0, 256.0)):
            n_w = 18
            w_angs = np.linspace(math.radians(wing_a0), math.radians(wing_a1), n_w + 1)
            shoe_secs, cap_secs = [], []
            r_pts = [outer_pt(th, lvl_idx, z=0.0, dr=-0.22) for th in w_angs]
            for k, th in enumerate(w_angs):
                p = r_pts[k]
                n_out = outer_normal_xy(th, lvl_idx)
                shoe_secs.append([p + n_out * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.032, -0.01), (0.032, -0.01), (0.032, 0.075), (-0.032, 0.075))])
                cap_secs.append([p + n_out * dn + Z_AXIS * (zf + BALUSTRADE_H + dz) for dn, dz in ((-0.028, -0.020), (0.028, -0.020), (0.028, 0.018), (-0.028, 0.018))])
                if k % 3 == 0 or k == n_w:
                    add_oriented_box(bm_steel, p + Z_AXIS * (zf + 0.5 * BALUSTRADE_H),
                                     Z_AXIS.cross(n_out), n_out, w=0.026, d=0.030, h=BALUSTRADE_H - 0.04)
                if k < n_w:
                    p_nxt = r_pts[k + 1]
                    bm_glass.faces.new((
                        bm_glass.verts.new(p + Z_AXIS * (zf + 0.07)),
                        bm_glass.verts.new(p_nxt + Z_AXIS * (zf + 0.07)),
                        bm_glass.verts.new(p_nxt + Z_AXIS * (zf + BALUSTRADE_H - 0.02)),
                        bm_glass.verts.new(p + Z_AXIS * (zf + BALUSTRADE_H - 0.02)),
                    ))
            sj.sweep(bm_frame, shoe_secs, loop=False, closed=True, cap=True)
            sj.sweep(bm_frame, cap_secs, loop=False, closed=True, cap=True)

            # Return end-glass closing each wing balcony cleanly into the central glass cylinder jamb!
            for end_th in (w_angs[0], w_angs[-1]):
                p_out_e = outer_pt(end_th, lvl_idx, z=0.0, dr=-0.22)
                p_in_e = glass_pt(end_th, lvl_idx, z=0.0, dr=0.02)
                if (p_out_e - p_in_e).length > 0.20:
                    bm_glass.faces.new((
                        bm_glass.verts.new(p_in_e + Z_AXIS * (zf + 0.06)),
                        bm_glass.verts.new(p_out_e + Z_AXIS * (zf + 0.06)),
                        bm_glass.verts.new(p_out_e + Z_AXIS * (zf + BALUSTRADE_H - 0.02)),
                        bm_glass.verts.new(p_in_e + Z_AXIS * (zf + BALUSTRADE_H - 0.02)),
                    ))

        # 5. Perimeter balcony planter troughs (`teal` curb H=0.28 m + `farm_soil` bed)
        for a0_deg, a1_deg in PLANTER_ARCS:
            p_angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), 4)
            pb_secs, soil_secs = [], []
            for th in p_angs:
                p_ext = outer_pt(th, lvl_idx, z=0.0, dr=-0.28)
                n_out = outer_normal_xy(th, lvl_idx)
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
            for th_f in np.linspace(math.radians(a0_deg + 4.0), math.radians(a1_deg - 4.0), 3):
                p_ext = outer_pt(th_f, lvl_idx, z=0.0, dr=-0.28)
                n_out = outer_normal_xy(th_f, lvl_idx)
                p_mid = p_ext - n_out * 0.22
                planter_beds.append({
                    "floor": lvl_idx + 1,
                    "pos": [round(p_mid.x, 4), round(p_mid.y, 4), round(zf + 0.275, 4)],
                    "yaw_deg": round(math.degrees(th_f) + 90.0, 2),
                })

    # Recalc normals (preserving single-sided downward soffits & upward decks!)
    for bm in (bm_frame, bm_cedar, bm_cedar_back, bm_ashlar, bm_led, bm_steel,
               bm_planter_body, bm_planter_soil):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for bm_down in (bm_teal, bm_roof_wood):
        bm_down.normal_update()
        for f in bm_down.faces:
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
        hst.link_mesh("roof_timber_soffit", bm_roof_wood, mats["cedar"], smooth=True, sharp_deg=42.0, uv_scale=0.55),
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
# Stage 5: Ground Travertine Apron, Wide 4-Step Arrival Cascade, & Buried Skirt
# ---------------------------------------------------------------------------
def build_plinth_and_foundation(mats):
    bm_plinth = bmesh.new()
    bm_skirt = bmesh.new()
    bm_sled = bmesh.new()

    n_seg = 64
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    # 1. Full perimeter travertine ground apron at Z_APRON = 0.340 m (matching 1F butterfly contour + arches!)
    apron_ring = [outer_pt(th, 0, z=Z_APRON, dr=0.18) for th in thetas]
    bot_ring = [Vector((p.x, p.y, -0.06)) for p in apron_ring]
    sj.sweep(bm_plinth, [bot_ring, apron_ring], loop=False, closed=True, cap=True)

    # 2. Buried hillside retaining masonry plinth (`foundation_plinth`) from Z = -1.80 m up to Z_APRON - 0.02
    skirt_bot = [outer_pt(th, 0, z=SKIRT_BOTTOM_Z, dr=0.10) for th in thetas]
    skirt_top = [outer_pt(th, 0, z=Z_APRON - 0.02, dr=0.10) for th in thetas]
    sj.sweep(bm_skirt, [skirt_bot, skirt_top], loop=False, closed=True, cap=True)

    # 3. Four wide, gentle curved travertine front arrival steps centered on X = 0.0 (-Y facade!)
    #    Every single step riser <= 0.050 m (< 0.055 m WalkController limit) & 8.4 m wide for oblique street paths!
    step_defs = [
        (Z_STEP_0, -9.62, -9.05, 4.30),   # Step 0: Z = 0.155 m (+5 mm proud of PATH_LIFT = 0.150 m)
        (Z_STEP_1, -9.12, -8.62, 4.05),   # Step 1: Z = 0.205 m (+0.050 m)
        (Z_STEP_2, -8.70, -8.22, 3.80),   # Step 2: Z = 0.255 m (+0.050 m)
        (Z_STEP_3, -8.30, -7.80, 3.55),   # Step 3: Z = 0.305 m (+0.050 m)
    ]
    for z_top, y_front, y_back, half_w in step_defs:
        pts_step = []
        for k in range(13):
            u = -1.0 + 2.0 * (k / 12.0)
            x = u * half_w
            y = y_front + 0.14 * (u * u)
            pts_step.append(Vector((x, y, -0.06)))
        pts_step.append(Vector((half_w, y_back, -0.06)))
        pts_step.append(Vector((-half_w, y_back, -0.06)))
        sj.prism(bm_plinth, pts_step, Z_AXIS * (z_top + 0.06))

        led_pts = []
        for k in range(9):
            u = -0.88 + 1.76 * (k / 8.0)
            x = u * half_w
            y = y_front + 0.14 * (u * u) - 0.008
            led_pts.append(Vector((x, y, z_top - 0.022)))
        for a, b in zip(led_pts, led_pts[1:]):
            hst.add_beam(bm_sled, a, b, 0.008, 0.008)

    # Extend buried retaining skirt beneath the front arrival steps so sloped pads have 0 gaps!
    step_skirt = [
        Vector((-4.25, -9.56, SKIRT_BOTTOM_Z)),
        Vector((4.25, -9.56, SKIRT_BOTTOM_Z)),
        Vector((4.25, -7.40, SKIRT_BOTTOM_Z)),
        Vector((-4.25, -7.40, SKIRT_BOTTOM_Z)),
    ]
    sj.prism(bm_skirt, step_skirt, Z_AXIS * (Z_STEP_0 - 0.01 - SKIRT_BOTTOM_Z))

    # Also ensure apron bridges seamlessly into lobby entrance floor at Y = -7.85..-7.35!
    apron_bridge = [
        Vector((-8.40, -7.90, -0.06)),
        Vector((8.40, -7.90, -0.06)),
        Vector((8.40, -7.30, -0.06)),
        Vector((-8.40, -7.30, -0.06)),
    ]
    sj.prism(bm_plinth, apron_bridge, Z_AXIS * (Z_APRON + 0.06))

    for bm in (bm_plinth, bm_skirt, bm_sled):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("entry_steps_plinth", bm_plinth, mats["stone"], smooth=False, uv_scale=0.45),
        hst.link_mesh("foundation_plinth", bm_skirt, mats["dark_stone"], smooth=False, uv_scale=0.38),
        hst.link_mesh("entry_step_leds", bm_sled, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 6: 6-Storey Interior Floors, Warm Ceilings & Iconic Circular LED Halos,
#          Helical Staircase (1F->2F->3F), Scenic Lift Core, Partitions,
#          Interactive Door #2 (`apt_2f_entry`), Built-in Kitchen & Linen Curtains
# ---------------------------------------------------------------------------
def build_interior_millwork(mats, out_dir: Path, door_records: list):
    bm_floors_walk = [bmesh.new(), bmesh.new(), bmesh.new()]
    bm_floors_upper = bmesh.new()
    bm_ceilings = bmesh.new()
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

    n_seg = 56
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    def _ray_to_glass_boundary(origin: Vector, d: Vector, lvl: int) -> float:
        r_lo, r_hi = 1.65, 22.0
        for _ in range(20):
            rm = 0.5 * (r_lo + r_hi)
            px, py = origin.x + d.x * rm, origin.y + d.y * rm
            if is_inside_glass(px, py, lvl, margin=0.06):
                r_lo = rm
            else:
                r_hi = rm
        return r_lo

    def make_floor_slab_with_well(bm, lvl: int, z_top: float, thickness: float, well_fan_open: bool = False):
        """Clean non-overlapping oak floor slab with circular stairwell cutout around STAIR_WELL."""
        well_angs = np.linspace(0.0, math.tau, n_seg, endpoint=False)
        inner_ring, outer_ring = [], []
        for a in well_angs:
            d = Vector((math.cos(a), math.sin(a), 0.0))
            r_hit = _ray_to_glass_boundary(STAIR_WELL, d, lvl)
            inner_ring.append(STAIR_WELL + d * STAIR_R_WELL)
            outer_ring.append(STAIR_WELL + d * r_hit)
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
        if well_fan_open:
            f_angs = np.linspace(math.radians(-135.0), math.radians(STAIR_END_DEG), 11)
            f_in = [STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * STAIR_R_IN for a in f_angs]
            f_out = [STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * (STAIR_R_WELL + 0.04) for a in f_angs]
            for k in range(len(f_angs) - 1):
                ring_b = [
                    f_in[k] + Z_AXIS * (z_top - thickness),
                    f_out[k] + Z_AXIS * (z_top - thickness),
                    f_out[k + 1] + Z_AXIS * (z_top - thickness),
                    f_in[k + 1] + Z_AXIS * (z_top - thickness),
                ]
                sj.prism(bm, ring_b, Z_AXIS * thickness)

    def make_single_sheet(bm, lvl: int, z_val: float, face_up: bool, cut_well: bool):
        if not cut_well:
            # 1F lobby uses straight front/rear glazing at Y = +-7.50 for |X| <= 8.15; keep floor flush!
            outer_2d = []
            for th in thetas:
                p = glass_pt(th, lvl, dr=0.06)
                if lvl == 0 and abs(p.x) <= LOBBY_HALF_W + 0.20:
                    p.y = math.copysign(min(abs(p.y), abs(LOBBY_Y) + 0.08), p.y)
                outer_2d.append((p.x, p.y))
            verts = [bm.verts.new((x, y, z_val)) for x, y in outer_2d]
            bm.faces.new(verts if face_up else list(reversed(verts)))
            return
        well_angs = np.linspace(0.0, math.tau, n_seg, endpoint=False)
        inner_v, outer_v = [], []
        for a in well_angs:
            d = Vector((math.cos(a), math.sin(a), 0.0))
            r_hit = _ray_to_glass_boundary(STAIR_WELL, d, lvl)
            inner_v.append(bm.verts.new(STAIR_WELL + d * STAIR_R_WELL + Z_AXIS * z_val))
            outer_v.append(bm.verts.new(STAIR_WELL + d * r_hit + Z_AXIS * z_val))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            quad = (inner_v[k], outer_v[k], outer_v[kn], inner_v[kn])
            bm.faces.new(quad if face_up else tuple(reversed(quad)))

    # 1. Six interior warm oak floors (1F single-sided, 2F & 3F with crisp stairwell rim, 4F..6F single-sided)
    make_single_sheet(bm_floors_walk[0], 0, FLOOR_Z[0], face_up=True, cut_well=False)
    # Extend 1F oak floor cleanly across front lobby doorway threshold (X in [-8.2, +8.2], Y in [-7.58, -6.20])
    l1_ent_pad = [
        bm_floors_walk[0].verts.new((-8.15, -7.58, FLOOR_Z[0])),
        bm_floors_walk[0].verts.new((8.15, -7.58, FLOOR_Z[0])),
        bm_floors_walk[0].verts.new((8.15, -5.80, FLOOR_Z[0])),
        bm_floors_walk[0].verts.new((-8.15, -5.80, FLOOR_Z[0])),
    ]
    bm_floors_walk[0].faces.new(l1_ent_pad)
    make_floor_slab_with_well(bm_floors_walk[1], 1, FLOOR_Z[1], 0.045, well_fan_open=True)
    make_floor_slab_with_well(bm_floors_walk[2], 2, FLOOR_Z[2], 0.045, well_fan_open=True)
    for lvl_idx in (3, 4, 5):
        make_single_sheet(bm_floors_upper, lvl_idx, FLOOR_Z[lvl_idx], face_up=True, cut_well=False)

    # 1b. Single-sided downward architectural ceilings (zero hidden dead cavity faces in UV1!)
    make_single_sheet(bm_ceilings, 0, CEIL_Z[0], face_up=False, cut_well=True)
    make_single_sheet(bm_ceilings, 1, CEIL_Z[1], face_up=False, cut_well=True)
    for lvl_idx in (2, 3, 4, 5):
        make_single_sheet(bm_ceilings, lvl_idx, CEIL_Z[lvl_idx], face_up=False, cut_well=False)

    # 2. Iconic Glowing Circular LED Ceiling Halo Rings on ALL 6 FLOORS
    #    (Central Cylindrical Glazed Lift Atrium column + Left Wing + Right Wing — matches ribbon_fan-clean.png!)
    def add_led_ceiling_ring(cx, cy, z_ceil, radius, tube_w=0.068, tube_h=0.036, segs=24):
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
        med_bot = [bm_ceil_oak.verts.new((cx + (radius + 0.48) * math.cos(a), cy + (radius + 0.48) * math.sin(a), z_ceil - 0.012))
                   for a in angs]
        bm_ceil_oak.faces.new(list(reversed(med_bot)))

    # 1F Lobby & Social Lounges glowing halos (3.42 m ceiling, razor-smooth 28 segs!)
    for cx, cy, rad in [
        (0.0, -4.60, 1.65),    # Central front lobby halo
        (-6.20, -3.40, 1.40),  # Left social lounge halo
        (6.20, -3.40, 1.40),   # Right social & dining lounge halo
        (0.0, 5.20, 1.35),     # Rear central lounge halo
    ]:
        add_led_ceiling_ring(cx, cy, CEIL_Z[0], rad, segs=28)

    # 2F..6F Iconic Stacked Central Cylindrical Atrium Halos + Wing Living Room Halos!
    for lvl_idx in range(1, 6):
        zc_w = CEIL_Z[lvl_idx]
        zc_c = CENTER_6F_CEIL_Z if lvl_idx == 5 else zc_w
        s_cnt = 28 if lvl_idx <= 2 else 16
        # Central cylindrical glazed lift atrium column halos (front & rear!)
        add_led_ceiling_ring(0.0, -5.25, zc_c, 1.48, segs=s_cnt)
        add_led_ceiling_ring(0.0, 5.25, zc_c, 1.30, segs=12)
        # Left & Right butterfly wing halos (visibly glowing through panoramic wing windows!)
        wing_x = 10.2 + 0.38 * (lvl_idx - 1)
        for sx in (-1.0, 1.0):
            add_led_ceiling_ring(sx * wing_x, -3.85, zc_w, 1.45, segs=s_cnt)
            add_led_ceiling_ring(sx * wing_x, 3.85, zc_w, 1.25, segs=12)

    # 3. Central Panoramic Scenic Lift Core (warm slatted oak oval drum behind central atrium on all 6 floors)
    core_angs = np.linspace(0.0, math.tau, 24, endpoint=False)
    for lvl_idx in range(6):
        zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
        ring_b = [Vector((LIFT_CORE_C.x + LIFT_CORE_RX * math.cos(a), LIFT_CORE_C.y + LIFT_CORE_RY * math.sin(a), zf - 0.01))
                  for a in core_angs]
        sj.prism(bm_wood_wall, ring_b, Z_AXIS * (zc - zf + 0.02))
        if lvl_idx <= 2:
            ey = LIFT_CORE_C.y - LIFT_CORE_RY - 0.015
            for sx in (-0.72, 0.72):
                hst.add_beam(bm_kitchen_frame, Vector((LIFT_CORE_C.x + sx, ey - 0.025, zf)),
                             Vector((LIFT_CORE_C.x + sx, ey - 0.025, zf + 2.30)), 0.032, 0.035)
            hst.add_beam(bm_kitchen_frame, Vector((LIFT_CORE_C.x - 0.75, ey - 0.025, zf + 2.29)),
                         Vector((LIFT_CORE_C.x + 0.75, ey - 0.025, zf + 2.29)), 0.036, 0.036)
            hst.add_beam(bm_kitchen_frame, Vector((LIFT_CORE_C.x, ey - 0.034, zf + 0.01)),
                         Vector((LIFT_CORE_C.x, ey - 0.034, zf + 2.26)), 0.008, 0.008)
            for dx in (-0.34, 0.34):
                p_leaf = [
                    Vector((LIFT_CORE_C.x + dx - 0.32, ey - 0.022, zf + 0.01)),
                    Vector((LIFT_CORE_C.x + dx + 0.32, ey - 0.022, zf + 0.01)),
                    Vector((LIFT_CORE_C.x + dx + 0.32, ey + 0.016, zf + 0.01)),
                    Vector((LIFT_CORE_C.x + dx - 0.32, ey + 0.016, zf + 0.01)),
                ]
                sj.prism(bm_core_steel, p_leaf, Z_AXIS * 2.25)
            hst.add_beam(bm_ceil_led, Vector((LIFT_CORE_C.x - 0.74, ey - 0.04, zf + 2.36)),
                         Vector((LIFT_CORE_C.x + 0.74, ey - 0.04, zf + 2.36)), 0.014, 0.012)

    # 4. Interior Partition Walls (2F Showcase Apt + 3F Sky Wings + 4F..6F Wing Dividers)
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

    # --- 2F East Showcase Apartment Partition Wall (X = APT_2F_WALL_X = +3.10) + INTERACTIVE DOOR #2 (`apt_2f_entry`) ---
    zf2, zc2 = FLOOR_Z[1], CEIL_Z[1]
    d2_y0 = APT_2F_DOOR_Y - APT_2F_DOOR_W * 0.5
    d2_y1 = APT_2F_DOOR_Y + APT_2F_DOOR_W * 0.5
    d2_ztop = zf2 + APT_2F_DOOR_H
    add_wall_seg(bm_plaster_wall, (APT_2F_WALL_X, -7.25), (APT_2F_WALL_X, d2_y0 - 0.03), zf2, zc2, thick=0.18)
    add_wall_seg(bm_plaster_wall, (APT_2F_WALL_X, d2_y1 + 0.03), (APT_2F_WALL_X, 7.25), zf2, zc2, thick=0.18)
    add_wall_seg(bm_plaster_wall, (APT_2F_WALL_X, d2_y0 - 0.03), (APT_2F_WALL_X, d2_y1 + 0.03), d2_ztop + 0.04, zc2, thick=0.18)
    for yj in (d2_y0 - 0.02, d2_y1 + 0.02):
        add_wall_seg(bm_kitchen_frame, (APT_2F_WALL_X - 0.10, yj), (APT_2F_WALL_X + 0.10, yj), zf2, d2_ztop + 0.04, thick=0.05)
    add_wall_seg(bm_kitchen_frame, (APT_2F_WALL_X, d2_y0 - 0.05), (APT_2F_WALL_X, d2_y1 + 0.05), d2_ztop, d2_ztop + 0.05, thick=0.20)

    # Privacy oak feature divider in East 2F wing separating living/kitchen from rear bedroom suite (open passage X = 4.0..5.8)
    add_wall_seg(bm_wood_wall, (6.40, 3.60), (12.80, 3.60), zf2, zc2, thick=0.16)
    # West 2F wing feature divider behind helical stairwell
    add_wall_seg(bm_plaster_wall, (-6.20, 3.40), (-12.50, 3.40), zf2, zc2, thick=0.16)

    # --- INTERACTIVE DOOR #2: `apt_2f_entry` (Hinged solid warm-oak apartment entry door!) ---
    bm_d2_wood = bmesh.new()
    bm_d2_frame = bmesh.new()
    bm_d2_steel = bmesh.new()
    dw2, dh2 = APT_2F_DOOR_W - 0.04, APT_2F_DOOR_H - 0.015
    d2_c = Vector((APT_2F_WALL_X, APT_2F_DOOR_Y, zf2 + 0.008))
    add_wall_seg(bm_d2_wood, (APT_2F_WALL_X, APT_2F_DOOR_Y - dw2 * 0.5), (APT_2F_WALL_X, APT_2F_DOOR_Y + dw2 * 0.5),
                 zf2 + 0.008, zf2 + 0.008 + dh2, thick=0.054)
    # Subtle bronze vertical inlay trim strip on both faces
    for sx in (-0.029, 0.029):
        hst.add_beam(bm_d2_frame, Vector((APT_2F_WALL_X + sx, APT_2F_DOOR_Y - 0.30, zf2 + 0.14)),
                     Vector((APT_2F_WALL_X + sx, APT_2F_DOOR_Y - 0.30, zf2 + dh2 - 0.14)), 0.008, 0.012)
        # 1:1 ergonomic brushed-steel lever handle at DOOR_HANDLE_H = 1.05 m
        hy = APT_2F_DOOR_Y - dw2 * 0.38
        hz = zf2 + DOOR_HANDLE_H
        hst.add_beam(bm_d2_steel, Vector((APT_2F_WALL_X + sx, hy, hz)),
                     Vector((APT_2F_WALL_X + sx * 2.5, hy, hz)), 0.010, 0.010)
        hst.add_beam(bm_d2_steel, Vector((APT_2F_WALL_X + sx * 2.5, hy - 0.01, hz)),
                     Vector((APT_2F_WALL_X + sx * 2.5, hy + 0.13, hz)), 0.010, 0.010)
    d2_piv = Vector((APT_2F_WALL_X, d2_y1, zf2))
    d2_yaw = -0.5 * math.pi  # Local +X points along (0, -1, 0) from north hinge to south latch
    d2_glb, d2_sha = interactive_doors.export_door_glb(
        out_dir, "apt_2f_entry",
        [
            ("wood", bm_d2_wood, mats["oak"], True, 35.0, 0.55),
            ("frame", bm_d2_frame, mats["frame"], False, 35.0, 1.0),
            ("steel", bm_d2_steel, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=d2_piv, closed_yaw_rad=d2_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "apt_2f_entry", "glb": str(d2_glb), "glb_sha256": d2_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(d2_piv.x, 4), round(d2_piv.y, 4), round(d2_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(d2_yaw), 3),
        "swing_deg": 94.0,  # Swings cleanly inward (+X) into East 2F Showcase Apartment!
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(APT_2F_WALL_X, 4), round(d2_y0, 4)], [round(APT_2F_WALL_X, 4), round(d2_y1, 4)]],
        "z_range": [round(zf2, 3), round(d2_ztop, 3)],
        "interact_radius": 2.5, "sky_vis": 0.45, "warm_lamp": 0.65, "ao": 0.85,
    })

    # Built-in 2F East Showcase Apartment Kitchen Counter (stone top H = 0.910 m + warm oak carcass)
    k_rot = Matrix.Rotation(math.radians(KITCHEN_YAW_DEG), 3, "Z")
    k_u = k_rot @ Vector((1.0, 0.0, 0.0))
    k_n = k_rot @ Vector((0.0, 1.0, 0.0))
    kc_base = KITCHEN_CENTER
    ring_k = [kc_base + k_u * (du * 1.48) + k_n * (dn * 0.40) for du, dn in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    sj.prism(bm_wood_wall, ring_k, Z_AXIS * (KITCHEN_H - 0.045))
    ring_top = [kc_base + k_u * (du * 1.52) + k_n * (dn * 0.43) + Z_AXIS * (KITCHEN_H - 0.045)
                for du, dn in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    sj.prism(bm_kitchen_stone, ring_top, Z_AXIS * 0.045)

    # 3F..6F interior apartment dividers (warm architectural separation visible through windows)
    for lvl_idx in range(2, 6):
        zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
        if lvl_idx == 2:
            # 3F walkable: keep central open gallery & full west/east circulation; rear feature divider walls only!
            add_wall_seg(bm_wood_wall, (5.80, 2.80), (12.80, 2.80), zf, zc, thick=0.16)
            add_wall_seg(bm_wood_wall, (-6.20, 2.80), (-12.80, 2.80), zf, zc, thick=0.16)
        else:
            # 4F..6F visual showcase apartments: crisp radial wing dividers creating distinct warm lit rooms!
            add_wall_seg(bm_plaster_wall, (-4.20, 0.0), (-14.20, 0.0), zf, zc, thick=0.16)
            add_wall_seg(bm_plaster_wall, (4.20, 0.0), (14.20, 0.0), zf, zc, thick=0.16)
            add_wall_seg(bm_wood_wall, (-4.20, -6.20), (-4.20, 6.20), zf, zc, thick=0.16)
            add_wall_seg(bm_wood_wall, (4.20, -6.20), (4.20, 6.20), zf, zc, thick=0.16)

    # 5. Smooth 2-Flight Helical Architectural Oak, Steel & Glass Staircase (1F -> 2F -> 3F)
    # Central brushed-steel newel column from 1F floor up to 3F balustrade height
    col_angs = np.linspace(0.0, math.tau, 16, endpoint=False)
    col_ring = [STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * STAIR_R_IN + Z_AXIS * (FLOOR_Z[0] - 0.01)
                for a in col_angs]
    sj.prism(bm_st_steel, col_ring, Z_AXIS * (FLOOR_Z[2] + STAIR_HANDRAIL_H - FLOOR_Z[0] + 0.02))

    for n_r, z0, z1 in (
        (STAIR_RISERS_1, FLOOR_Z[0], FLOOR_Z[1]),
        (STAIR_RISERS_2, FLOOR_Z[1], FLOOR_Z[2]),
    ):
        for k in range(1, n_r + 1):
            t0 = (k - 1) / float(n_r)
            t1 = k / float(n_r)
            a0 = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t0
            a1 = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t1
            z_tread = z0 + (z1 - z0) * t1
            d_a = polar(a0 + 2.0)
            d_b = polar(a1 - 1.5)
            ring = [
                STAIR_WELL + d_a * (STAIR_R_IN - 0.01) + Z_AXIS * (z_tread - 0.048),
                STAIR_WELL + d_a * STAIR_R_OUT + Z_AXIS * (z_tread - 0.048),
                STAIR_WELL + d_b * STAIR_R_OUT + Z_AXIS * (z_tread - 0.048),
                STAIR_WELL + d_b * (STAIR_R_IN - 0.01) + Z_AXIS * (z_tread - 0.048),
            ]
            sj.prism(bm_st_oak, ring, Z_AXIS * 0.048)

        n_h = 28
        str_secs, rail_secs, g_bot, g_top = [], [], [], []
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

    # Curved 1.02 m stairwell landing guardrails on 2F & 3F around the closed 270-deg rim (-45..+225 deg)
    guard_angs = np.linspace(STAIR_END_DEG, STAIR_START_DEG, 26)
    for z_fl in (FLOOR_Z[1], FLOOR_Z[2]):
        shoe_s, top_s, gb, gt = [], [], [], []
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

    bm_st_glass.normal_update()
    for f in bm_st_glass.faces:
        c = f.calc_center_median()
        out_r = Vector((c.x - STAIR_WELL.x, c.y - STAIR_WELL.y, 0.0))
        if out_r.length > 1e-4 and f.normal.dot(out_r) < 0:
            f.normal_flip()

    # 6. Soft wave-fold sheer linen curtains neatly flanking 2F & 3F panoramic wing jambs
    for lvl_idx in (1, 2):
        zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
        for th_deg in (-148.0, -116.0, -64.0, -32.0):
            th = math.radians(th_deg)
            p_base = glass_pt(th, lvl_idx, z=0.0, dr=-0.16)
            n_out = glass_normal_xy(th, lvl_idx)
            tang = Z_AXIS.cross(n_out).normalized()
            nu, nz = 10, 5
            grid = []
            for iz in range(nz):
                fz = iz / float(nz - 1)
                zv = zf + 0.02 + fz * (zc - zf - 0.08)
                row = []
                for iu in range(nu):
                    fu = iu / float(nu - 1)
                    lx = (fu - 0.5) * 0.56
                    ly = 0.042 * math.sin(fu * math.tau * 3.0)
                    row.append(bm_curt.verts.new(p_base + tang * lx - n_out * ly + Z_AXIS * zv))
                grid.append(row)
            for iz in range(nz - 1):
                for iu in range(nu - 1):
                    bm_curt.faces.new((grid[iz][iu], grid[iz][iu + 1], grid[iz + 1][iu + 1], grid[iz + 1][iu]))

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
# Stage 7: Walkable 3-Level Collision + walk_spec.json (OMIT instances, prepend_access=true)
# ---------------------------------------------------------------------------
def _subdivide_route(pts: list[list[float]], max_seg: float = 2.20) -> list[list[float]]:
    out = [pts[0]]
    for p1 in pts[1:]:
        p0 = out[-1]
        d = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if d > max_seg:
            n = int(math.ceil(d / max_seg))
            for k in range(1, n):
                f = k / float(n)
                out.append([
                    round(p0[0] + (p1[0] - p0[0]) * f, 3),
                    round(p0[1] + (p1[1] - p0[1]) * f, 3),
                    round(p0[2] + (p1[2] - p0[2]) * f, 3),
                ])
        out.append([round(p1[0], 3), round(p1[1], 3), round(p1[2], 3)])
    return out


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

    # Walkable horizontal surfaces: ground steps/apron, 1F/2F/3F oak floors, and 2F/3F balconies!
    for name in ("entry_steps_plinth", "interior_floor_l1", "interior_floor_l2", "interior_floor_l3"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    balc_o = bpy.data.objects.get("balcony_timber_decks")
    if balc_o:
        add_mesh_tris(balc_o, walk_tris, nz_min=0.75, z_max_keep=FLOOR_Z[2] + 0.50)

    # Smooth continuous helical stair collision ramps (Flight 1: 1F->2F, Flight 2: 2F->3F)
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
        fan_rows = [[STAIR_WELL + polar(a) * r + Z_AXIS * z1 for r in (STAIR_R_IN + 0.02, STAIR_R_WELL + 0.06)]
                    for a in np.linspace(-135.0, STAIR_END_DEG, 12)]
        add_strip(fan_rows)

    # Vertical blocking walls on walkable storeys 1F..3F (Z <= CEIL_Z[2] + 0.30)
    for name in (
        "architectural_glass", "staircase_glass", "stone_ground_piers",
        "cedar_fluted_piers", "cedar_pier_backings", "interior_wood_walls",
        "interior_plaster_walls", "kitchen_counter_stone", "balcony_planter_curbs",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_keep=CEIL_Z[2] + 0.30)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Exact sliding balcony door axes for 2F East & 3F West routes + door_checks
    th_sd2 = math.radians(0.5 * (SLIDE_2F_A0 + SLIDE_2F_A1))
    p_sd2 = glass_pt(th_sd2, 1, z=0.0)
    n_sd2 = glass_normal_xy(th_sd2, 1)
    p_sd2_in = p_sd2 - n_sd2 * 1.25
    p_sd2_out = p_sd2 + n_sd2 * 1.05
    p_sd2_rail = p_sd2 + n_sd2 * 2.55

    th_sd3 = math.radians(0.5 * (SLIDE_3F_A0 + SLIDE_3F_A1))
    p_sd3 = glass_pt(th_sd3, 2, z=0.0)
    n_sd3 = glass_normal_xy(th_sd3, 2)
    p_sd3_in = p_sd3 - n_sd3 * 1.25
    p_sd3_out = p_sd3 + n_sd3 * 1.15
    p_sd3_rail = p_sd3 + n_sd3 * 3.00

    r_walk = 0.5 * (STAIR_R_IN + STAIR_R_OUT)

    # Shared ground approach through `main_entry` -> lobby -> Flight 1 -> 2F landing
    entry_steps = [
        [0.0, -9.35, Z_STEP_0],
        [0.0, -8.88, Z_STEP_1],
        [0.0, -8.46, Z_STEP_2],
        [0.0, -8.04, Z_STEP_3],
        [0.0, -7.72, Z_APRON],
        [0.0, -7.50, FLOOR_Z[0]],     # straight through opened `main_entry`!
        [0.0, -5.85, FLOOR_Z[0]],     # spacious central arrival lobby
    ]

    entry_to_f1 = list(entry_steps) + [
        [-1.95, -4.15, FLOOR_Z[0]],
        [-3.45, -1.55, FLOOR_Z[0]],
        [-3.85, 0.55, FLOOR_Z[0]],    # open south-side approach strictly clear of outer glass guard at (-4.88, 1.22)!
        [-4.12, 1.35, FLOOR_Z[0]],
    ]
    for k in range(44):
        t = k / 43.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_Z[0] + (FLOOR_Z[1] - FLOOR_Z[0]) * t
        p = STAIR_WELL + polar(a) * r_walk
        entry_to_f1.append([round(p.x, 3), round(p.y, 3), round(z, 3)])

    # Route 1: Ground -> main_entry -> Flight 1 -> 2F Landing -> apt_2f_entry -> East 2F Apt -> balcony_2f_slide -> 2F Balcony
    route_2f = list(entry_to_f1)
    for a_deg, r_l in ((-72.0, 0.88), (-90.0, 1.95)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_2f.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[1]])
    route_2f.extend([
        [-2.20, -0.85, FLOOR_Z[1]],
        [0.00, -2.55, FLOOR_Z[1]],
        [1.85, -2.80, FLOOR_Z[1]],    # approach `apt_2f_entry`
        [3.10, -2.80, FLOOR_Z[1]],    # straight through `apt_2f_entry`!
        [4.85, -2.80, FLOOR_Z[1]],    # inside East 2F showcase wing
        [6.15, -4.60, FLOOR_Z[1]],
        [round(p_sd2_in.x, 3), round(p_sd2_in.y, 3), FLOOR_Z[1]],
        [round(p_sd2.x, 3), round(p_sd2.y, 3), FLOOR_Z[1]],        # straight through `balcony_2f_slide`!
        [round(p_sd2_out.x, 3), round(p_sd2_out.y, 3), FLOOR_Z[1]],  # standing on 2F East butterfly balcony!
    ])

    # Route 2: Ground -> main_entry -> Flight 1 -> 2F Landing -> Flight 2 -> 3F West Wing -> balcony_3f_slide -> 3F Balcony
    route_3f = list(entry_to_f1)
    for a_deg, r_l in ((-72.0, 0.84), (-96.0, 0.88), (-122.0, 0.84)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_3f.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[1]])
    for k in range(38):
        t = k / 37.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_Z[1] + (FLOOR_Z[2] - FLOOR_Z[1]) * t
        p = STAIR_WELL + polar(a) * r_walk
        route_3f.append([round(p.x, 3), round(p.y, 3), round(z, 3)])
    for a_deg, r_l in ((-72.0, 0.88), (-90.0, 1.95)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_3f.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[2]])
    route_3f.extend([
        [-3.40, -1.25, FLOOR_Z[2]],
        [-5.20, -3.55, FLOOR_Z[2]],
        [round(p_sd3_in.x, 3), round(p_sd3_in.y, 3), FLOOR_Z[2]],
        [round(p_sd3.x, 3), round(p_sd3.y, 3), FLOOR_Z[2]],        # straight through `balcony_3f_slide`!
        [round(p_sd3_out.x, 3), round(p_sd3_out.y, 3), FLOOR_Z[2]],  # standing on 3F West butterfly balcony!
    ])

    # Route 3: 1F Central Lobby -> Left & Right Social Lounges tour
    route_1f_lounges = list(entry_steps) + [
        [2.40, -4.40, FLOOR_Z[0]],
        [5.20, -2.55, FLOOR_Z[0]],
        [2.40, -4.40, FLOOR_Z[0]],
        [0.00, -5.20, FLOOR_Z[0]],
        [-3.20, -4.40, FLOOR_Z[0]],
        [-5.80, -2.20, FLOOR_Z[0]],
    ]

    # CRITICAL GATE: OMIT "instances" in walk_spec.json; set "prepend_access": true!
    walk_spec = {
        "id": "ribbon_fan",
        "prepend_access": True,
        "routes": [
            {"name": "lobby_to_2f_east_wing_and_balcony", "prepend_access": True, "points": _subdivide_route(route_2f)},
            {"name": "lobby_to_3f_west_wing_and_balcony", "prepend_access": True, "points": _subdivide_route(route_3f)},
            {"name": "lobby_social_lounges", "prepend_access": True, "points": _subdivide_route(route_1f_lounges)},
        ],
        "door_checks": [
            {"name": "main_entry", "from": [0.0, -8.35, Z_STEP_3], "to": [0.0, -6.20, FLOOR_Z[0]]},
            {"name": "apt_2f_entry", "from": [1.85, APT_2F_DOOR_Y, FLOOR_Z[1]], "to": [4.35, APT_2F_DOOR_Y, FLOOR_Z[1]]},
            {"name": "balcony_2f_slide",
             "from": [round(p_sd2_in.x, 3), round(p_sd2_in.y, 3), FLOOR_Z[1]],
             "to": [round(p_sd2_out.x, 3), round(p_sd2_out.y, 3), FLOOR_Z[1]]},
            {"name": "balcony_3f_slide",
             "from": [round(p_sd3_in.x, 3), round(p_sd3_in.y, 3), FLOOR_Z[2]],
             "to": [round(p_sd3_out.x, 3), round(p_sd3_out.y, 3), FLOOR_Z[2]]},
        ],
        "barriers": [
            {"name": "closed_lobby_glazing", "from": [-3.50, -8.40, Z_APRON], "to": [-3.50, -6.50, Z_APRON]},
            {"name": "l1_stone_pier_east", "from": [9.15, -8.80, Z_APRON], "to": [9.15, -6.40, Z_APRON]},
            {"name": "l1_stone_pier_west", "from": [-9.15, -8.80, Z_APRON], "to": [-9.15, -6.40, Z_APRON]},
            {"name": "l2_apt_partition", "from": [1.85, 0.80, FLOOR_Z[1]], "to": [4.35, 0.80, FLOOR_Z[1]]},
            {"name": "l2_east_balcony_railing",
             "from": [round(p_sd2_out.x, 3), round(p_sd2_out.y, 3), FLOOR_Z[1]],
             "to": [round(p_sd2_rail.x, 3), round(p_sd2_rail.y, 3), FLOOR_Z[1]]},
            {"name": "l3_west_balcony_railing",
             "from": [round(p_sd3_out.x, 3), round(p_sd3_out.y, 3), FLOOR_Z[2]],
             "to": [round(p_sd3_rail.x, 3), round(p_sd3_rail.y, 3), FLOOR_Z[2]]},
            {"name": "stairwell_l3_guard",
             "from": [-1.85, 2.25, FLOOR_Z[2]],
             "to": [-3.85, 2.25, FLOOR_Z[2]]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 8: Overlap-Free 1024x1024 UV1 Packing & 3-Pass Cycles OPTIX GI Bake
# ---------------------------------------------------------------------------
def bake_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 128):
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
        ("CONVEX", 0.0028), ("AABB", 0.0032), ("AABB", 0.0040),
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
        _, rec_normals, _, conflicts = receivers(bake_objs, size)
        print("UV1 packing", shape, margin, "overlapping texels", conflicts, flush=True)
        if not conflicts:
            true_uv_mask = np.any(rec_normals != 0, axis=-1)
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
            _, rec_normals, _, conflicts = receivers(bake_objs, size)
            print("UV1 repacked", shape, margin, "overlapping texels", conflicts, flush=True)
            if not conflicts:
                true_uv_mask = np.any(rec_normals != 0, axis=-1)
                break
    else:
        raise ValueError("UV1 charts still overlap on the 1024x1024 lighting grid")
    bpy.context.scene["lighting_pack"] = f"{shape} {margin}"

    with gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-fan"):
        bpy.ops.outliner.orphans_purge(do_recursive=True)
        gc.collect()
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
        scene.cycles.use_denoising = False  # Bilateral denoise_and_dilate below avoids 1.5GB OptiX denoiser spike
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 3
        scene.render.use_persistent_data = False
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=110.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        # Hide all original 2K-textured objects and bake a SINGLE lightweight joined duplicate
        # with flat tint/emission proxy materials (ZERO 2K textures in GPU VRAM -> <150 MB peak!).
        orig_hidden = []
        for o in all_objs:
            orig_hidden.append((o, o.hide_render))
            o.hide_render = True

        proxy_mats = {}
        proxy_emit = []

        def get_proxy_mat(orig_m):
            key = orig_m.name if orig_m else "_Default"
            if key in proxy_mats:
                return proxy_mats[key]
            pm = bpy.data.materials.new(f"_BakeProxy_{key}")
            bsdf = pm.node_tree.nodes["Principled BSDF"]
            tint = list(orig_m.get("city_tint", [0.85, 0.85, 0.85])) if orig_m else [0.85, 0.85, 0.85]
            rough = float(orig_m.get("city_rough", 0.6)) if orig_m else 0.6
            metal = float(orig_m.get("city_metal", 0.0)) if orig_m else 0.0
            emit = list(orig_m.get("city_emission", [0.0, 0.0, 0.0])) if orig_m else [0.0, 0.0, 0.0]
            emit_s = float(orig_m.get("city_emission_strength", 0.0)) if orig_m else 0.0
            bsdf.inputs["Base Color"].default_value = (tint[0], tint[1], tint[2], 1.0)
            bsdf.inputs["Roughness"].default_value = rough
            bsdf.inputs["Metallic"].default_value = metal
            if emit_s > 0.0:
                bsdf.inputs["Emission Color"].default_value = (emit[0], emit[1], emit[2], 1.0)
                bsdf.inputs["Emission Strength"].default_value = emit_s
                proxy_emit.append((bsdf, emit_s))
            proxy_mats[key] = pm
            return pm

        bake_dups = []
        for o in bake_objs:
            d = o.copy()
            d.data = o.data.copy()
            d.hide_render = False
            for si in range(len(d.data.materials)):
                d.data.materials[si] = get_proxy_mat(d.data.materials[si])
            d.data.uv_layers.active = d.data.uv_layers["UVLightmap"]
            bpy.context.collection.objects.link(d)
            bake_dups.append(d)

        bpy.ops.object.select_all(action="DESELECT")
        for d in bake_dups:
            d.select_set(True)
        bpy.context.view_layer.objects.active = bake_dups[0]
        bpy.ops.object.join()
        bake_joined = bpy.context.view_layer.objects.active
        bake_joined.name = "_BakeJoined"
        bake_joined.data.uv_layers.active = bake_joined.data.uv_layers["UVLightmap"]

        def setup_bake_image(img_name):
            img = bpy.data.images.new(img_name, width=size, height=size, alpha=True, float_buffer=True)
            img.colorspace_settings.name = "Non-Color"
            for m in proxy_mats.values():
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
        bake_joined.select_set(True)
        bpy.context.view_layer.objects.active = bake_joined

        world = bpy.data.worlds.new("_BakeWorld")
        scene.world = world
        nt_w = world.node_tree
        nt_w.nodes.clear()
        bg_w = nt_w.nodes.new("ShaderNodeBackground")
        out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
        nt_w.links.new(bg_w.outputs["Background"], out_w.inputs["Surface"])
        bg_w.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        bg_w.inputs["Strength"].default_value = 1.0

        print("BAKE 1/3: Cycles Short-Range Architectural AO (2.8m)...", flush=True)
        world.light_settings.distance = 2.8
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="AO")
        ao_raw, _ = read_bake(img_ao)
        bpy.data.images.remove(img_ao)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), true_uv_mask,
                                    sigma_r=0.16, smooth_iters=2, dilate_iters=48, fallback=0.78)

        print("BAKE 2/3: Cycles Sky Daylight GI...", flush=True)
        for bsdf, _ in proxy_emit:
            bsdf.inputs["Emission Strength"].default_value = 0.0
        img_sky = setup_bake_image("_BakeSky")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        sky_raw, _ = read_bake(img_sky)
        bpy.data.images.remove(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), true_uv_mask,
                                     sigma_r=0.22, smooth_iters=3, dilate_iters=48, fallback=0.45)

        print("BAKE 3/3: Cycles Warm 6-Storey Butterfly Atrium + Cove LED GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in proxy_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        for lvl_idx in range(6):
            z_l = FLOOR_Z[lvl_idx] + (2.95 if lvl_idx == 0 else 2.35)
            wx = 10.2 + 0.35 * max(0, lvl_idx - 1)
            pts_l = (
                [(0.0, -4.6, 540.0), (-6.4, -3.4, 520.0), (6.4, -3.4, 520.0), (0.0, 5.0, 440.0),
                 (-9.15, -8.4, 140.0), (9.15, -8.4, 140.0)]
                if lvl_idx == 0 else
                [(0.0, -5.2, 460.0), (0.0, 5.2, 380.0),
                 (-wx, -3.8, 520.0), (wx, -3.8, 520.0),
                 (-wx, 3.8, 440.0), (wx, 3.8, 440.0)]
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
        lamp_raw, _ = read_bake(img_lamp)
        bpy.data.images.remove(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, true_uv_mask,
                                      sigma_r=0.24, smooth_iters=3, dilate_iters=48, fallback=0.08)

        bpy.data.objects.remove(bake_joined, do_unlink=True)
        for pm in proxy_mats.values():
            bpy.data.materials.remove(pm)
        for o in [ground, *bake_lights]:
            bpy.data.objects.remove(o, do_unlink=True)
        for o, was_hidden in orig_hidden:
            o.hide_render = was_hidden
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
    for name in ("ribbon_roof_shell", "ribbon_facade_ribbons", "interior_ceilings",
                 "ceiling_oak_medallions", "ceiling_led_halos",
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
    for lvl_idx, label in enumerate(("l1_lobby", "l2_wings", "l3_wings", "l4_upper", "l5_upper", "l6_upper")):
        pts = [(0.0, -4.5), (-6.2, -3.4), (6.2, -3.4), (0.0, 5.2)] if lvl_idx == 0 else [
            (-9.5, -3.8), (9.5, -3.8), (9.5, 3.8), (-9.5, 3.8)
        ]
        clears[label] = measure_clear(pts, FLOOR_Z[lvl_idx])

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
    p.add_argument("--bake-samples", type=int, default=128)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    hst.clear_scene()
    mats = build_fan_materials(a.scans)

    shell, finish_report = build_pv_roof_shell(mats)
    pv_objs, laminate = build_pv_laminates(shell, mats)
    ribbon_objs = build_sculpted_ribbons_and_arches(mats)
    ext_objs, door_records, planter_beds = build_exterior_envelope_and_doors(mats, a.out)
    plinth_objs = build_plinth_and_foundation(mats)
    int_objs = build_interior_millwork(mats, a.out, door_records)

    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    print(f"WROTE {doors_path}: {len(door_records)} interactive CITYDOR1 doors", flush=True)

    # CRITICAL ORDERING for check_batch_lods.py:
    # Support shell FIRST (SOLE `ceramic` user!), immediately followed by solar_pv_arrays & solar_pv_frames!
    all_objs = [shell, *pv_objs, *ribbon_objs, *ext_objs, *plinth_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_fan"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"RIBBON-FAN: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"(size={np.round(hi - lo, 3).tolist()})",
        flush=True,
    )
    if total_tris > 56000:
        raise ValueError(f"Architecture exceeds <=56,000 LOD0 budget ({total_tris} tris)")

    # Verify SOLE `ceramic` material user = `ribbon_roof_shell`
    ceramic_users = [
        o.name for o in all_objs
        if any(m and (m.name == "ceramic" or m.get("city_material") == "ceramic") for m in o.data.materials)
    ]
    if ceramic_users != [shell.name]:
        raise ValueError(f"SOLE ceramic user violation: expected [{shell.name}], got {ceramic_users}")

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
        "id": "ribbon_fan",
        "kind": "ribbon_habitat",
        "floors": 6,
        "backend": "Class-A 6-storey symmetrical butterfly/fan stacked ribbon residence + 3-dome solar PV + 1:1 walkable atrium & wings + CC0 prop bank",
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
            "roof_laminate.py": hst.sha256_file(Path(roof_laminate.__file__)),
            "shell_joinery.py": hst.sha256_file(Path(sj.__file__)),
            "surface_contacts.py": hst.sha256_file(Path(surface_contacts.__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (a.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print("WROTE", a.out / "source.json", flush=True)


if __name__ == "__main__":
    main()
