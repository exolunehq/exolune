"""AAA Class-A 6-storey twin sculpted oval ribbon loft towers linked by 3 suspended
glazed skybridges above a central pedestrian arch (`ribbon_twin_loft`, Lot C2b,
8 instances in Exolune).

Architecture Layer (Layer 1 of 3):
  - Symmetrical twin rounded super-elliptical glass-and-ribbon towers (`CX = +-10.30 m`,
    footprint `36.16 x 19.84 m`, buried hillside masonry plinth `Z = -1.80..0.0 m`,
    above-grade height `Z = 0.0..19.60 m`, 6 comfortable 1:1 human-scale storeys:
    `1F = 3.32 m` floor-to-floor, `2F..6F = 3.03 m` floor-to-floor, clear ceiling >= 2.72 m).
  - SOLE `ceramic` material user = `ribbon_roof_domes` (watertight coupled West & East
    doubly-curved pillow domes supporting `roof_laminate.py` blue solar PV domes with
    verified 5-LOD clearance >= 13.0 mm and strictly negative `sampled_skirt_z_mm` at LOD4).
  - Sculpted monolithic satin-ivory exoskeleton (`ribbon_ivory_exoskeleton`, non-ceramic
    smooth white plaster slot matching `ribbon_twin_loft-clean.png`):
      * Cantilevered rounded bullnose wrap-around balconies (`2F..6F`) + overhanging crown lip
      * Dramatic flared parabolic ground arch wings (`1F` outer `-X/+X` flanks)
      * Wide arched ground pedestrian underpass (`X in [-3.25, +3.25]`) with warm timber vault
      * Sweeping mirrored ivory S-ribbons crossing diagonally up the inner flanks of both
        towers on front (`-Y`) and rear (`+Y`) elevations, framing the middle `4F` skybridge
      * 3 suspended glazed skybridges at `2F` (walkable!), `4F`, and `6F` with warm glowing
        circular ceiling LED ring lights, warm slatted honey-timber soffits, and edge LEDs
  - Dressed sandstone ashlar piers (`sandstone_blocks_08`) with bronze up/down sconces
    flanking the central underpass; vertical fluted honey-cedar piers (`fine_grained_wood`)
    across all 6 storeys; strictly planar-per-bay transparent `arch_glass` glazing;
    wrap-around `1.05 m` clear glass balcony balustrades; perimeter balcony planters (`farm_soil`).
  - Walkable `1F` central arch + East & West ground lobbies + smooth 21-riser helical
    oak/steel/glass stair (`riser = 0.1581 m <= 0.165 m`) in East tower -> walkable `2F`
    East loft -> walkable `2F` glazed skybridge -> walkable `2F` West loft & curved balconies;
    `3F..6F` & `4F/6F` skybridges warmly lit showcase levels behind planar `arch_glass`.
  - 4 interactive `CITYDOR1` doors via `interactive_doors.py`:
      1. `main_entry`         (1F `-Y` East lobby hinged slatted-cedar & glass portal)
      2. `west_lobby_entry`   (1F `-Y` West lobby hinged slatted-cedar & glass portal)
      3. `east_balcony_slide` (2F East loft front `-Y` sliding glass balcony door)
      4. `west_balcony_slide` (2F West loft front `-Y` sliding glass balcony door)
  - Exports `master.blend`, `master.glb`, `source.json`, `collision.json`, `walk_spec.json`,
    `doors.json`, `doors/*.glb`, and overlap-free 1024x1024 Cycles OPTIX UV1 `lightmap.png`.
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
    owner: str = "c2b-ribbon-twin-loft",
    poll_s: float = 3.0,
):
    if _rbn_gpu_lock is not None:
        with _rbn_gpu_lock(lock_path, owner=owner, poll_s=poll_s):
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
            print(f"[gpu_lock] Acquired {lock_path} (pid={os.getpid()}, owner={owner})", flush=True)
        except FileExistsError:
            stale = False
            try:
                parts = lock_path.read_text(encoding="utf8", errors="replace").strip().split()
                holder_pid = int(parts[0]) if parts else -1
                if holder_pid > 0 and not _pid_alive(holder_pid):
                    lock_path.unlink(missing_ok=True)
                    stale = True
            except (OSError, ValueError):
                pass
            if not stale:
                if not waited:
                    print(f"[gpu_lock] Waiting for {lock_path} ...", flush=True)
                    waited = True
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
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_twin_loft/tripo-out/ribbon-twin-loft-973fa516/model.glb"
)
EXPECTED_TRIPO_SHA = "729416e97c6e86e082eae1081819d31821ec35284f525286677679957dbe873d"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
# Exact legacy envelope: X [-18.09, +18.10], Y [-9.97, +9.95], Z [-1.80 .. +19.60]
# ---------------------------------------------------------------------------
SKIRT_BOTTOM_Z = -1.800

# Low-riser arrival cascade (every riser <= 0.050 m < 0.055 m WalkController ledge limit)
Z_STEP_0 = 0.155          # +5 mm proud of city PATH_LIFT = 0.150 m (central arch + arrival base)
Z_STEP_1 = 0.205          # +0.050 m
Z_APRON = 0.255           # +0.050 m -> perimeter travertine lobby apron

# 6 storeys: 1F = 3.32 m floor-to-floor (>= 3.3 m), 2F..6F = 2.95 m floor-to-floor
FLOOR_Z = (0.260, 3.580, 6.530, 9.480, 12.430, 15.380)
CEIL_Z = (3.260, 6.260, 9.210, 12.160, 15.110, 18.060)
# Clear floor-to-ceiling: 1F = 3.000 m, 2F..6F = 2.680 m (>= 2.65 m everywhere!)

ROOF_EAVE_Z = 18.140      # Top rim of overhanging twin-tower roof crown brow
ROOF_PEAK_Z = 19.560      # Proud sculpted twin-dome ceramic apex (rise = 1.42 m -> ~19.60 m with PV!)

# Twin tower planform constants (symmetrical West = -1, East = +1)
TOWER_CX = 10.30          # West center X = -10.30, East center X = +10.30
TOWER_RX_OUT = 7.25       # Outer balcony lip X semi-axis -> X_outer = 17.55 (1F arch flares to 18.08)
TOWER_RY_OUT = 9.18       # Outer balcony lip Y semi-axis -> Y_outer = 9.18 (with S-ribbon/crown -> ~9.92)
TOWER_RX_GLASS = 5.60     # Recessed glazing X semi-axis -> inner glass X = +-4.70 m
TOWER_RY_GLASS = 7.50     # Recessed glazing Y semi-axis -> front/rear glass Y = +-7.50 m
TOWER_SE_EXP = 2.30       # Smooth rounded super-ellipse exponent

# Central pedestrian underpass & 3 suspended glazed skybridges (at 2F, 4F, 6F!)
UNDERPASS_HALF_W = 3.25   # Clear width 6.50 m between sandstone ashlar piers (X in [-3.25, +3.25])
UNDERPASS_CROWN_Z = 3.04  # Clear arch crown 2.885 m above Z_STEP_0 = 0.155 m
SKYBRIDGE_LEVELS = (1, 3, 5)  # 0-based indices for 2F (walkable!), 4F, 6F
BRIDGE_HALF_Y = 2.25      # Skybridge Y in [-2.25, +2.25] (4.50 m total, 4.10 m clear interior!)
BRIDGE_SPAN_X = 5.05      # Overlaps cleanly into West/East inner glazing at X = +-4.70 m

# 1F front lobby glazing & interactive doors (`main_entry` East, `west_lobby_entry` West)
LOBBY_FRONT_Y = -7.50
LOBBY_DOOR_X = 9.60       # East door at X = +9.60, West door at X = -9.60
MAIN_DOOR_W = 1.44
MAIN_DOOR_H = 2.32
DOOR_HANDLE_H = 1.05
BALUSTRADE_H = 1.05

# Primary `-Y` front entrance on the East (right) lobby arrival threshold
PRIMARY_ENTRY = [LOBBY_DOOR_X, -9.60, Z_STEP_0]

# Smooth 1:1 helical open-riser staircase inside East tower (1F -> 2F)
STAIR_WELL = Vector((10.85, 3.35, 0.0))
STAIR_R_WELL = 1.52
STAIR_R_OUT = 1.42
STAIR_R_IN = 0.24
STAIR_START_DEG = 215.0
STAIR_END_DEG = -45.0
STAIR_RISERS = 21         # (3.580 - 0.260) / 21 = 0.1581 m <= 0.165 m!
STAIR_HANDRAIL_H = 1.02

# Built-in 2F East loft kitchen counter datum (exported for assemble_ribbon_twin_loft.py)
KITCHEN_CENTER = Vector((13.35, -0.35, FLOOR_Z[1]))
KITCHEN_YAW_DEG = -90.0
KITCHEN_H = 0.910

# 2F interactive sliding glass balcony door angular bay (tower-local polar degrees!)
# Front-facing bay centered at -90 deg (dead south -Y on each tower!)
SLIDE_BAY_A0 = -99.0
SLIDE_BAY_A1 = -81.0

# 2F..6F vertical fluted honey-cedar structural pier angular bands (tower-local deg, mirrored for West!)
# For East tower (side = +1): inner flank is around 180 deg, outer flank is around 0 deg, front is -90, rear is +90.
EAST_CEDAR_SPANS = [
    (-144.0, -124.0),   # Front-inner diagonal pier behind S-ribbon
    (-46.0, -28.0),     # Front-outer shoulder pier
    (28.0, 46.0),       # Rear-outer shoulder pier
    (124.0, 144.0),     # Rear-inner diagonal pier behind rear S-ribbon
]

# Glazed panoramic arcs around East tower (between cedar piers & inner skybridge opening!)
# Inner face [144..216 deg] is open at skybridge levels (2F, 4F, 6F) for Y in [-BRIDGE_HALF_Y, +BRIDGE_HALF_Y]
# and glazed on open-air gap levels (3F, 5F)!
EAST_GLAZING_ARCS_COMMON = [
    (-124.0, -46.0, 5),   # Grand front (-Y) panoramic arc (contains sliding balcony door on 2F!)
    (-28.0, 28.0, 4),     # Grand outer (+X) curved panorama
    (46.0, 124.0, 5),     # Grand rear (+Y) panoramic arc
]

# Outer & rear balcony planter arcs (tower-local deg on East tower; strictly clear of front -90 deg balcony doors!)
EAST_PLANTER_ARCS = [
    (-38.0, -8.0),
    (8.0, 38.0),
    (66.0, 114.0),
]


# ---------------------------------------------------------------------------
# Smooth Analytical Super-Ellipse Twin-Tower & Roof Dome Geometry
# ---------------------------------------------------------------------------
def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def superellipse_radius(theta_rad: float, rx: float, ry: float, exp: float = TOWER_SE_EXP) -> float:
    """Exact polar radius r(theta) of |x/rx|^exp + |y/ry|^exp = 1."""
    ca = abs(math.cos(theta_rad))
    sa = abs(math.sin(theta_rad))
    denom = ((ca / rx) ** exp + (sa / ry) ** exp) ** (1.0 / exp)
    return 1.0 / max(denom, 1e-9)


def tower_pt(side: int, theta_rad: float, rx: float, ry: float, z: float = 0.0, dr: float = 0.0) -> Vector:
    """Point on tower `side` (-1 = West, +1 = East) super-ellipse perimeter."""
    r = superellipse_radius(theta_rad, rx, ry) + dr
    return Vector((side * TOWER_CX + r * math.cos(theta_rad), r * math.sin(theta_rad), z))


def tower_outer_pt(side: int, theta_rad: float, z: float = 0.0, dr: float = 0.0, flare_x: float = 0.0, flare_y: float = 0.0) -> Vector:
    return tower_pt(side, theta_rad, TOWER_RX_OUT + flare_x, TOWER_RY_OUT + flare_y, z=z, dr=dr)


def tower_glass_pt(side: int, theta_rad: float, z: float = 0.0, dr: float = 0.0) -> Vector:
    return tower_pt(side, theta_rad, TOWER_RX_GLASS, TOWER_RY_GLASS, z=z, dr=dr)


def tower_normal_xy(theta_rad: float, rx: float, ry: float) -> Vector:
    """Exact outward unit horizontal normal to tower super-ellipse."""
    eps = 1e-4
    r0 = superellipse_radius(theta_rad - eps, rx, ry)
    r1 = superellipse_radius(theta_rad + eps, rx, ry)
    p0 = Vector((r0 * math.cos(theta_rad - eps), r0 * math.sin(theta_rad - eps), 0.0))
    p1 = Vector((r1 * math.cos(theta_rad + eps), r1 * math.sin(theta_rad + eps), 0.0))
    tang = (p1 - p0).normalized()
    return Vector((tang.y, -tang.x, 0.0)).normalized()


def mirror_span(side: int, a0_deg: float, a1_deg: float):
    """Mirror an East-tower angular interval [a0, a1] across X=0 to the West tower."""
    if side > 0:
        return a0_deg, a1_deg
    # Reflecting (cos a, sin a) -> (-cos a, sin a) maps angle a -> 180 - a
    b0 = 180.0 - a1_deg
    b1 = 180.0 - a0_deg
    return b0, b1


def dome_z_local(dx: float, dy: float, rx: float = 7.45, ry: float = 9.34) -> float:
    """Proud smooth convex pillow dome heightfield for one tower crown (`ribbon_roof_domes`).

    Rises 1.42 m above the crown brow so BOTH cobalt-blue solar PV domes visibly crown the
    front silhouette (matching `ribbon_twin_loft-clean.png`), while keeping curvature gentle
    enough for >= 13.0 mm clearance & deeply negative `sampled_skirt_z_mm` across all 5 LODs!
    """
    u = ((abs(dx) / rx) ** TOWER_SE_EXP + (abs(dy) / ry) ** TOWER_SE_EXP) ** (1.0 / TOWER_SE_EXP)
    u = min(1.0, max(0.0, u))
    rise = (ROOF_PEAK_Z - ROOF_EAVE_Z) * ((1.0 - u * u) ** 0.78) if u < 1.0 else 0.0
    return ROOF_EAVE_Z + rise


def s_ribbon_point(s: float, tower_side: int, y_side: int):
    """Evaluate 3D spine point, outward facade normal, and half-width for one of the 4
    fluid, sinuous sweeping S-ribbons (`ribbon_twin_loft-clean.png`).

    Uses a C-infinity analytical sinusoidal-scroll curve so the inner C-bend waist beside
    the 4F skybridge (`s ~ 0.56`) is a silky, generous circular arc with zero V-kink!
    """
    # Smooth vertical progression from ground outer wing (0.08 m) to crown brow (ROOF_EAVE_Z - 0.16 m)
    z_top = ROOF_EAVE_Z - 0.16
    # Gentle S-ease in Z near bottom & top so ribbon enters ground & roof crown tangentially!
    s_z = s - 0.035 * math.sin(math.tau * s)
    z = 0.08 + (z_top - 0.08) * s_z

    # Silky circular C-scroll in X (East tower x_abs > 0; mirrored for West!):
    #   s=0.00 -> 17.95 (flared ground outer arch foot)
    #   s=0.14 -> 14.80 (sweeping smoothly over 1F lobby brow)
    #   s=0.56 ->  3.55 (broad rounded C-waist beside 4F skybridge, dx/ds == 0 smoothly!)
    #   s=0.86 -> 10.60 (sweeping gracefully outward across 5F-6F)
    #   s=1.00 -> 14.30 (flowing tangentially into overhanging roof crown brow!)
    # Constructed via smooth cosine-power scroll blended with gentle outer launch/landing:
    c_phase = (s - 0.56) / 0.56  # -1 at s=0, 0 at s=0.56, +0.786 at s=1
    if s <= 0.56:
        u = 1.0 - s / 0.56  # 1 at bottom, 0 at waist
        # Smooth bell-curve in u: stays rounded near waist (u^2) and sweeps boldly to outer foot!
        scroll = 0.5 * (1.0 - math.cos(math.pi * (u ** 0.92)))
        x_abs = 3.55 + (17.95 - 3.55) * scroll
    else:
        u = (s - 0.56) / 0.44  # 0 at waist, 1 at top crown
        scroll = 0.5 * (1.0 - math.cos(math.pi * (u ** 0.96)))
        x_abs = 3.55 + (14.40 - 3.55) * scroll

    # Smooth Y protrusion outside balcony railings, tapering flush at both ends
    env = math.sin(math.pi * s)
    y_off = 0.08 + 0.28 * (env ** 0.70) - (0.14 if s > 0.90 else 0.0) * ((s - 0.90) / 0.10)
    hw = 0.30 + 0.24 * (env ** 0.65) + 0.14 * ((1.0 - s) ** 3.0)

    dx = x_abs - TOWER_CX
    rx_ref = TOWER_RX_OUT + (0.65 * ((1.0 - min(1.0, s / 0.22)) ** 1.5))
    ry_ref = TOWER_RY_OUT + (0.22 if (s < 0.24 or s > 0.86) else 0.0)
    u_x = min(0.985, abs(dx) / rx_ref)
    y_surf = ry_ref * ((1.0 - (u_x ** TOWER_SE_EXP)) ** (1.0 / TOWER_SE_EXP))
    if s < 0.14:
        f0 = 1.0 - s / 0.14
        y_surf = y_surf * (1.0 - 0.52 * f0)
    y = y_side * (y_surf + y_off)
    x = tower_side * x_abs

    nx = tower_side * (0.72 * (dx / max(rx_ref, 1.0)))
    ny = y_side * max(0.38, y_surf / max(ry_ref, 1.0))
    n_out = Vector((nx, ny, 0.0)).normalized()
    return Vector((x, y, z)), n_out, hw


# ---------------------------------------------------------------------------
# Materials (ONLY 2K Poly Haven CC0 scans from G:/ExoluneAssets/arch-scans)
# CRITICAL: `ceramic` is EXCLUSIVELY assigned to `ribbon_roof_domes`!
# ---------------------------------------------------------------------------
def build_twin_loft_materials(scans: Path):
    mats = hst.build_materials(scans)
    # Remove unused default `ceramic` material so `ribbon_roof_domes` gets literal name `"ceramic"` (zero `.001`!)
    old_shell = mats.pop("shell", None)
    if old_shell is not None:
        bpy.data.materials.remove(old_shell)

    # 1. SOLE `ceramic` material user: PV-bearing top twin-tower roof domes (`ribbon_roof_domes`)!
    mats["roof_dome"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.955, 0.932, 0.892), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.07,
    )
    # 2. Satin-ivory monolithic sculpted ribbons, balconies, arches & skybridge fascia!
    #    Uses `city_material="teal"` (role=1, rough=0.36 <= 0.65 -> ZERO tile lines, ZERO woven sheen,
    #    100% identical satin-ivory plaster look in Cycles + D3D12 while keeping `ceramic` 100% unique!)
    mats["ivory"] = hst.make_pbr_material(
        "ribbon_ivory", "teal", tint=(0.955, 0.932, 0.892), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.07,
    )
    # 3. Warm matte interior plaster walls & ceilings (non-ceramic slot!)
    mats["plaster"] = hst.make_pbr_material(
        "interior_plaster", "teal", tint=(0.942, 0.908, 0.850), rough=0.52, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.055, tex_mix=0.14,
    )
    # 4. Warm golden honey-cedar slatted soffits & fluted vertical facade piers (`fine_grained_wood`)
    mats["cedar"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.86, 0.56, 0.27), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78,
    )
    mats["soffit_wood"] = hst.make_pbr_material(
        "timber_soffit", "slatted_timber", tint=(0.88, 0.63, 0.36), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.30, tex_mix=0.72,
    )
    mats["cedar_dark"] = hst.make_pbr_material(
        "cedar_shadow", "timber", tint=(0.42, 0.26, 0.13), rough=0.58, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.30, tex_mix=0.72,
    )
    # 5. Dressed warm sandstone ashlar piers flanking central pedestrian underpass (`sandstone_blocks_08`)
    mats["ashlar"] = hst.make_pbr_material(
        "ashlar_stone", "stone", tint=(0.86, 0.74, 0.58), rough=0.76, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.52, tex_mix=0.92,
    )
    # 6. Buried hillside retaining masonry plinth (`rustic_stone_wall_02`)
    mats["masonry_skirt"] = hst.make_pbr_material(
        "hillside_masonry", "stone", tint=(0.56, 0.53, 0.48), rough=0.82, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.48, tex_mix=0.82,
    )
    # 7. Smooth pale travertine ground apron & pedestrian underpass paving (`smooth_concrete_floor`)
    mats["travertine"] = hst.make_pbr_material(
        "travertine_plaza", "stone", tint=(0.85, 0.81, 0.74), rough=0.56, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.22, tex_mix=0.44,
    )
    # 8. Rich tilled planter loam (`farm_soil`)
    mats["soil"] = hst.make_pbr_material(
        "planter_soil", "soil", tint=(0.54, 0.43, 0.32), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.42, tex_mix=0.86,
    )
    # 9. Matte dark architectural bronze curbs/planters/frames (`metal_plate_02`)
    mats["planter_curb"] = hst.make_pbr_material(
        "planter_curb_bronze", "bronze", tint=(0.14, 0.15, 0.16), rough=0.42, metal=0.65,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.35,
    )
    # 10. Warm cream linen curtains (`rough_linen`)
    mats["linen"] = hst.make_pbr_material(
        "linen", "linen", tint=(0.95, 0.91, 0.84), rough=0.88, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.32, tex_mix=0.48,
    )
    # 11. Warm golden-amber architectural LED balcony coves, sconces & glowing ceiling rings (`light`)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.84, 0.52), rough=0.20, metal=0.0,
        emission=(1.0, 0.68, 0.28), emission_strength=10.5,
    )
    # 12. Monocrystalline cobalt-blue solar PV domes (`solar`)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.015, 0.072, 0.235), rough=0.17, metal=0.36,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: SOLE `ceramic` User — Watertight Twin-Tower PV Roof Domes
# ---------------------------------------------------------------------------
def build_twin_roof_domes(mats):
    """Build `ribbon_roof_domes`: two watertight, doubly-curved smooth ivory ceramic
    pillow domes crowning the West and East towers.

    Being the SOLE mesh using `ceramic`, `cook.py` decimates these smooth domes cleanly
    with zero interference from lower balconies/ribbons, guaranteeing 10/10 5-LOD PV pass
    with strictly negative `sampled_skirt_z_mm` even at LOD4 (ratio 0.045 / 0.06)!
    """
    bm = bmesh.new()
    n_seg = 56
    n_rings = 16
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)
    rx_dome = TOWER_RX_OUT + 0.22    # 7.47 m
    ry_dome = TOWER_RY_OUT + 0.16    # 9.34 m
    z_base = CEIL_Z[5] + 0.04        # 18.10 m (cleanly seated inside crown fascia rim!)

    for side in (-1, 1):
        cx = side * TOWER_CX
        center_v = bm.verts.new((cx, 0.0, dome_z_local(0.0, 0.0, rx_dome, ry_dome)))
        rings = []
        for ri in range(1, n_rings + 1):
            frac = ri / float(n_rings)
            # Slightly denser near rim so silhouette and PV skirt landing stay crisp under decimation
            u = 0.22 * math.sin(frac * math.pi * 0.5) + 0.78 * frac
            ring_v = []
            for th in thetas:
                r = superellipse_radius(th, rx_dome, ry_dome) * u
                dx = r * math.cos(th)
                dy = r * math.sin(th)
                pz = dome_z_local(dx, dy, rx_dome, ry_dome)
                ring_v.append(bm.verts.new((cx + dx, dy, pz)))
            rings.append(ring_v)

        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((center_v, rings[0][k], rings[0][kn]))
        for ri in range(n_rings - 1):
            r0, r1 = rings[ri], rings[ri + 1]
            for k in range(n_seg):
                kn = (k + 1) % n_seg
                bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

        # Watertight vertical rim skirt down to flat bottom cap (0 boundary edges!)
        outer_top = rings[-1]
        bot_ring = [bm.verts.new((v.co.x, v.co.y, z_base)) for v in outer_top]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((outer_top[k], bot_ring[k], bot_ring[kn], outer_top[kn]))
        bot_ctr = bm.verts.new((cx, 0.0, z_base))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((bot_ctr, bot_ring[kn], bot_ring[k]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    shell = hst.link_mesh(
        "ribbon_roof_domes", bm, mats["roof_dome"],
        smooth=True, sharp_deg=44.0, uv_scale=0.30,
    )

    # Class-A shell_finish fairing on roof domes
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
    print(f"Class-A ribbon_roof_domes (SOLE ceramic): {len(mesh.loop_triangles)} tris, fairing={finish_report}", flush=True)
    return shell, finish_report


# ---------------------------------------------------------------------------
# Stage 2: Coupled Twin-Dome Solar PV Arrays + Strict 5-LOD Preflight
# ---------------------------------------------------------------------------
def build_pv_laminates(roof_shell, mats):
    """Fit twin monocrystalline solar PV domes (`pv_west`, `pv_east`) via `roof_laminate.py`
    and verify BOTH v10 & v11 5-LOD decimation ladders using `check_batch_lods.check_field`!"""
    import check_batch_lods as cbl

    tree = BVHTree.FromObject(roof_shell, bpy.context.evaluated_depsgraph_get())
    roof_shell.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in roof_shell.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in roof_shell.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_tower_dome(cx: float, rx_sample: float, ry_sample: float, step: float = 0.085):
        pts = []
        for dx in np.arange(-rx_sample - 0.15, rx_sample + 0.15, step):
            for dy in np.arange(-ry_sample - 0.15, ry_sample + 0.15, step):
                if ((abs(dx) / rx_sample) ** TOWER_SE_EXP + (abs(dy) / ry_sample) ** TOWER_SE_EXP) > 1.0:
                    continue
                x, y = cx + dx, dy
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), ROOF_PEAK_Z + 4.0)), -Z_AXIS, 10.0)
                if p is not None and ROOF_EAVE_Z + 0.08 < p.z < ROOF_PEAK_Z + 0.30 and n.z > 0.72:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    # Generous inset inside dome rim so PV crowns each tower boldly in front/3/4 views while
    # keeping the flashing skirt deeply buried inside the ceramic dome even at coarse LOD4!
    pts_west = sample_tower_dome(-TOWER_CX, 6.20, 7.80)
    pts_east = sample_tower_dome(+TOWER_CX, 6.20, 7.80)

    specs = []
    preflight_lods = []
    parts = [bmesh.new(), bmesh.new()]
    band = (ROOF_EAVE_Z - 0.35, ROOF_PEAK_Z + 0.55)

    for key, points, inset, n_seg, rings in [
        ("pv_west", pts_west, 0.24, 56, 8),
        ("pv_east", pts_east, 0.24, 56, 8),
    ]:
        print(f"  PV [{key}]: {len(points)} sampled roof dome points", flush=True)
        field = roof_laminate.fit(points, tree, band, inset, n_seg, rings)
        field["name"] = key
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        chk0 = cbl.check_field(panel[glass], panel[rim], xyz[faces], field)
        print(
            f"  ROOF {key} LOD0: passed={chk0['passed']} min_dz={chk0['min_roof_clearance_z_mm']}mm "
            f"skirt={chk0['sampled_skirt_z_mm']}mm cuts={chk0['roof_crossings']}",
            flush=True,
        )
        if not chk0["passed"] or chk0["exposed_skirt"] or (chk0["sampled_skirt_z_mm"] or 0.0) >= 0.0:
            raise ValueError(f"PV {key} LOD0 check_field failed: {chk0}")
        if report["clearance_guaranteed_m"] < 0.013:
            raise ValueError(f"PV {key} LOD0 clearance < 13mm: {report['clearance_guaranteed_m']*1000:.2f}mm")
        preflight_lods.append({
            "field": key, "lod": 0, "clearance_m": float(report["clearance_guaranteed_m"]),
            "sampled_skirt_z_mm": chk0["sampled_skirt_z_mm"], "passed": True,
        })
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

    # Strict 5-LOD preflight on BOTH v10 (0.045) & v11 (0.06) cook.py ladders via check_batch_lods.check_field!
    for ladder_name, ratios in (
        ("v10", ((1, 0.60), (2, 0.30), (3, 0.12), (4, 0.045))),
        ("v11", ((1, 0.55), (2, 0.30), (3, 0.14), (4, 0.060))),
    ):
        for level, ratio in ratios:
            dup = roof_shell.copy()
            dup.data = roof_shell.data.copy()
            bpy.context.collection.objects.link(dup)
            bpy.context.view_layer.objects.active = dup
            wm = dup.modifiers.new("W", "WELD")
            wm.merge_threshold = 1e-6
            bpy.ops.object.modifier_apply(modifier=wm.name)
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
                p_lod, g_lod, r_lod, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
                chk = cbl.check_field(p_lod[g_lod], p_lod[r_lod], d_xyz[d_faces], field)
                clr = float(rep["clearance_guaranteed_m"])
                print(
                    f"  PV preflight [{ladder_name}] {field['name']} LOD{level}: "
                    f"passed={chk['passed']} dz={chk['min_roof_clearance_z_mm']}mm "
                    f"skirt={chk['sampled_skirt_z_mm']}mm cuts={chk['roof_crossings']}",
                    flush=True,
                )
                if not chk["passed"] or chk["exposed_skirt"] or (chk["sampled_skirt_z_mm"] or 0.0) >= 0.0:
                    raise ValueError(f"PV preflight [{ladder_name}] {field['name']} LOD{level} failed: {chk}")
                if clr < 0.013:
                    raise ValueError(f"PV {field['name']} LOD{level} clearance < 13mm: {clr*1000:.2f}mm")
                if ladder_name == "v11":
                    preflight_lods.append({
                        "field": field["name"], "lod": level, "clearance_m": clr,
                        "sampled_skirt_z_mm": chk["sampled_skirt_z_mm"], "passed": True,
                    })
            bpy.data.objects.remove(dup, do_unlink=True)

    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects ceramic roof dome!")

    laminate = dict(
        support=roof_shell.name, cells=cells.name, edging=edging.name,
        fields=specs, preflight_lods=preflight_lods,
    )
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: Sculpted Satin-Ivory Ribbon Exoskeleton, Arches, S-Ribbons & Bridges
# ---------------------------------------------------------------------------
def build_ivory_exoskeleton(mats):
    """Build `ribbon_ivory_exoskeleton` (non-ceramic satin-ivory plaster):
      - Wrap-around rounded bullnose balconies (`2F..6F`) + overhanging crown rims on BOTH towers
      - Sweeping ground flared outer arch wings (`X = +-18.08 m`) + central pedestrian underpass arch
      - 4 mirrored sweeping diagonal S-ribbons (Front -Y & Rear +Y on West & East towers)
      - 3 suspended skybridge structural decks (`2F`, `4F`, `6F`) + sculpted 6F saddle roof brow
    """
    bm = bmesh.new()
    n_seg = 36
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    # 1. Five cantilevered rounded bullnose ribbon balconies (2F..6F) on BOTH towers
    for side in (-1, 1):
        for lvl_idx in range(1, 6):
            z_top = FLOOR_Z[lvl_idx] - 0.006   # 6 mm below deck/oak -> zero z-fighting
            z_bot = CEIL_Z[lvl_idx - 1]
            # Subtle organic rhythmic flare: 2F & 6F sweep slightly bolder like reference
            fx = 0.16 if lvl_idx == 1 else (0.10 if lvl_idx == 5 else 0.0)
            fy = 0.24 if lvl_idx == 1 else (0.14 if lvl_idx == 5 else 0.0)
            sections = []
            for th in thetas:
                p_out = tower_outer_pt(side, th, z=0.0, flare_x=fx, flare_y=fy)
                p_in = tower_glass_pt(side, th, z=0.0, dr=-0.20)
                n_out = tower_normal_xy(th, TOWER_RX_OUT + fx, TOWER_RY_OUT + fy)
                sections.append([
                    p_in + Z_AXIS * z_top,
                    p_out - n_out * 0.20 + Z_AXIS * z_top,
                    p_out + n_out * 0.03 + Z_AXIS * (z_top - 0.065),
                    p_out + n_out * 0.02 + Z_AXIS * (z_bot + 0.075),
                    p_out - n_out * 0.07 + Z_AXIS * (z_bot + 0.008),
                    p_out - n_out * 0.24 + Z_AXIS * (z_bot - 0.018),
                    p_in + Z_AXIS * (z_bot + 0.030),
                    p_in + Z_AXIS * (z_bot + 0.150),
                ])
            sj.sweep(bm, sections, loop=True, closed=True, cap=False)

        # 2. Overhanging sculpted top roof crown brow framing each PV dome!
        fx_c, fy_c = 0.28, 0.30
        crown_secs = []
        for th in thetas:
            p_out = tower_outer_pt(side, th, z=0.0, flare_x=fx_c, flare_y=fy_c)
            p_in = tower_glass_pt(side, th, z=0.0, dr=-0.20)
            n_out = tower_normal_xy(th, TOWER_RX_OUT + fx_c, TOWER_RY_OUT + fy_c)
            z_rim_top = ROOF_EAVE_Z + 0.08
            z_bot = CEIL_Z[5]
            crown_secs.append([
                p_in + Z_AXIS * (z_rim_top - 0.04),
                p_out - n_out * 0.18 + Z_AXIS * z_rim_top,
                p_out + n_out * 0.07 + Z_AXIS * (z_rim_top - 0.110),
                p_out + n_out * 0.04 + Z_AXIS * (z_bot + 0.070),
                p_out - n_out * 0.08 + Z_AXIS * (z_bot - 0.022),
                p_out - n_out * 0.32 + Z_AXIS * (z_bot - 0.024),
                p_in + Z_AXIS * (z_bot + 0.035),
            ])
        sj.sweep(bm, crown_secs, loop=True, closed=True, cap=False)

    # 3. Sculptural Flared Outer Ground Arch Wings (`1F`, West X -> -18.08, East X -> +18.08!)
    #    Matches the iconic wide sweeping ivory shoulders hugging the ground outer flanks!
    for side in (-1, 1):
        n_a = 18
        arch_secs = []
        for i in range(n_a):
            t = i / float(n_a - 1)
            # Sweeps from ground outer-most foot (t=0) smoothly up and inward into 2F balcony belly (t=1)
            ang_z = t * math.pi * 0.5
            x_outer = side * (18.06 - 0.65 * (1.0 - math.cos(ang_z)))
            x_inner = side * (16.82 - 1.15 * (t ** 1.35))
            z_cur = 0.02 + (FLOOR_Z[1] - 0.08) * math.sin(ang_z)
            # Sweeps wider in Y near top where it merges seamlessly into the 2F balcony bullnose
            half_y = 4.25 + 2.95 * (t ** 1.3)
            thick_z = 0.24 if t > 0.75 else 0.16
            if side > 0:
                x_lo, x_hi = min(x_inner, x_outer), max(x_inner, x_outer)
            else:
                x_lo, x_hi = min(x_outer, x_inner), max(x_outer, x_inner)
            # Rounded front-to-back pillow cross section across Y in [-half_y, +half_y]
            ring = [
                Vector((x_lo, -half_y * 0.85, z_cur)),
                Vector((x_hi, -half_y * 0.94, z_cur)),
                Vector((x_hi + side * 0.04, 0.0, z_cur + thick_z * 0.15)),
                Vector((x_hi, half_y * 0.94, z_cur)),
                Vector((x_lo, half_y * 0.85, z_cur)),
                Vector((x_lo - side * 0.08, half_y * 0.72, z_cur + 0.05)),
                Vector((x_lo - side * 0.12, 0.0, z_cur + 0.08)),
                Vector((x_lo - side * 0.08, -half_y * 0.72, z_cur + 0.05)),
            ]
            arch_secs.append(ring)
        sj.sweep(bm, arch_secs, loop=False, closed=True, cap=True)

    # 4. Central Pedestrian Underpass Arch Structure (`X in [-3.40, +3.40]`, `Y in [-7.65, +7.65]`)
    #    Sleek arched ivory fascia bridging between the dressed sandstone ashlar piers (leaving
    #    the stone piers proudly exposed on the front & rear facades just like ribbon_twin_loft-clean.png!).
    n_ax = 24
    arch_xs = np.linspace(-3.45, 3.45, n_ax)
    def underpass_intrados_z(x: float) -> float:
        ax = abs(x)
        if ax <= 1.65:
            return UNDERPASS_CROWN_Z
        u = min(1.0, (ax - 1.65) / (UNDERPASS_HALF_W + 0.14 - 1.65))
        return UNDERPASS_CROWN_Z - 1.25 * (1.0 - math.sqrt(max(0.0, 1.0 - u * u)))

    y_stations = (-7.85, -7.45, -4.20, 0.0, 4.20, 7.45, 7.85)
    u_secs = []
    for yv in y_stations:
        edge_drop = 0.05 if abs(yv) > 7.60 else 0.0
        sec = []
        z_top_u = FLOOR_Z[1] - 0.014
        for x in arch_xs:
            sec.append(Vector((float(x), yv, z_top_u - edge_drop)))
        for x in reversed(arch_xs):
            ax = abs(float(x))
            zb = Z_APRON + 0.02 if ax > UNDERPASS_HALF_W + 0.08 else underpass_intrados_z(float(x)) + 0.03
            sec.append(Vector((float(x), yv, zb)))
        u_secs.append(sec)
    sj.sweep(bm, u_secs, loop=False, closed=True, cap=True)

    # 5. Four Iconic Mirrored Sweeping Sculptural Ivory S-Ribbons (Front -Y & Rear +Y on BOTH towers!)
    n_rib = 44
    s_vals = np.linspace(0.0, 1.0, n_rib)
    for tower_side in (-1, 1):
        for y_side in (-1, 1):
            spine = [s_ribbon_point(float(s), tower_side, y_side) for s in s_vals]
            rib_secs = []
            for i in range(n_rib):
                p, n_out, half_w = spine[i]
                p_prev = spine[max(0, i - 1)][0]
                p_next = spine[min(n_rib - 1, i + 1)][0]
                tang = (p_next - p_prev).normalized()
                bino = n_out.cross(tang)
                if bino.length < 1e-4:
                    bino = Z_AXIS
                else:
                    bino.normalize()
                n_loc = tang.cross(bino).normalized()
                if n_loc.dot(n_out) < 0:
                    n_loc = -n_loc

                s_cur = float(s_vals[i])
                end_taper = min(1.0, (i + 1.5) / 4.5) * min(1.0, (n_rib - 1 - i) / 4.5)
                t_in = 0.22 * (0.45 + 0.55 * end_taper)
                t_out = 0.16 * (0.35 + 0.65 * end_taper)
                ring = []
                for k in range(8):
                    ang = k * math.tau / 8.0
                    ca, sa = math.cos(ang), math.sin(ang)
                    sx = math.copysign(abs(ca) ** 0.72, ca)
                    sy = math.copysign(abs(sa) ** 0.72, sa)
                    rn = t_out * sy if sy >= 0 else t_in * sy
                    pt = p + bino * (half_w * sx) + n_loc * rn
                    if s_cur > 0.80 and pt.z > ROOF_EAVE_Z + 0.04:
                        pt.z = ROOF_EAVE_Z + 0.04
                    if s_cur < 0.08 and pt.z < 0.01:
                        pt.z = 0.01
                    ring.append(pt)
                rib_secs.append(ring)
            sj.sweep(bm, rib_secs, loop=False, closed=True, cap=True)

            # Structural horizontal tie-bridges anchoring S-ribbon cleanly into balcony lips at crossing levels
            for s_cross in (0.30, 0.50, 0.72, 0.88):
                p, n_out, _ = s_ribbon_point(s_cross, tower_side, y_side)
                nearest_lvl = min(range(1, 6), key=lambda k: abs(FLOOR_Z[k] - 0.15 - p.z))
                z_slab = FLOOR_Z[nearest_lvl] - 0.15
                if abs(z_slab - p.z) < 0.85:
                    p_in = Vector((p.x, p.y - y_side * 0.75, z_slab))
                    tang_xy = Vector((1.0, 0.0, 0.0))
                    b_secs = []
                    for f in (0.0, 0.5, 1.0):
                        q = p_in.lerp(Vector((p.x, p.y, z_slab)), f)
                        q.z = z_slab + (p.z - z_slab) * (f * f)
                        bw = 0.38 - 0.10 * f
                        bh = 0.13
                        b_secs.append([
                            q + tang_xy * (-bw) + Z_AXIS * (-bh),
                            q + tang_xy * (bw) + Z_AXIS * (-bh),
                            q + tang_xy * (bw) + Z_AXIS * (bh),
                            q + tang_xy * (-bw) + Z_AXIS * (bh),
                        ])
                    sj.sweep(bm, b_secs, loop=False, closed=True, cap=True)

    # 6. Three Suspended Glazed Skybridge Structural Ivory Slabs & Roof Brows (at 2F, 4F, 6F!)
    for lvl_idx in SKYBRIDGE_LEVELS:
        zf = FLOOR_Z[lvl_idx]
        zc = CEIL_Z[lvl_idx]
        # Floor structural slab (sleek bullnose ivory edge along Y = +-BRIDGE_HALF_Y)
        slab_secs = []
        for xv in np.linspace(-BRIDGE_SPAN_X, BRIDGE_SPAN_X, 9):
            slab_secs.append([
                Vector((float(xv), -BRIDGE_HALF_Y, zf - 0.008)),
                Vector((float(xv), -BRIDGE_HALF_Y - 0.07, zf - 0.09)),
                Vector((float(xv), -BRIDGE_HALF_Y - 0.04, zf - 0.24)),
                Vector((float(xv), -BRIDGE_HALF_Y + 0.12, zf - 0.30)),
                Vector((float(xv),  BRIDGE_HALF_Y - 0.12, zf - 0.30)),
                Vector((float(xv),  BRIDGE_HALF_Y + 0.04, zf - 0.24)),
                Vector((float(xv),  BRIDGE_HALF_Y + 0.07, zf - 0.09)),
                Vector((float(xv),  BRIDGE_HALF_Y, zf - 0.008)),
            ])
        sj.sweep(bm, slab_secs, loop=False, closed=True, cap=True)

        # Roof fascia brow over each skybridge (at 6F it sweeps smoothly into the continuous crown saddle!)
        roof_thick = 0.32 if lvl_idx == 5 else 0.24
        roof_secs = []
        for xv in np.linspace(-BRIDGE_SPAN_X - (0.35 if lvl_idx == 5 else 0.0),
                              BRIDGE_SPAN_X + (0.35 if lvl_idx == 5 else 0.0), 11):
            # Subtle graceful downward saddle curve on the 6F crown bridge!
            u = float(xv) / BRIDGE_SPAN_X
            saddle_dz = 0.16 * (u * u) if lvl_idx == 5 else 0.0
            zb = zc + 0.01 + saddle_dz * 0.35
            zt = zc + roof_thick + saddle_dz
            hy = BRIDGE_HALF_Y + (0.14 if lvl_idx == 5 else 0.04)
            roof_secs.append([
                Vector((float(xv), -hy, zb)),
                Vector((float(xv), -hy - 0.08, zb + 0.06)),
                Vector((float(xv), -hy - 0.06, zt - 0.05)),
                Vector((float(xv), -hy + 0.12, zt)),
                Vector((float(xv),  hy - 0.12, zt)),
                Vector((float(xv),  hy + 0.06, zt - 0.05)),
                Vector((float(xv),  hy + 0.08, zb + 0.06)),
                Vector((float(xv),  hy, zb)),
            ])
        sj.sweep(bm, roof_secs, loop=False, closed=True, cap=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    exo = hst.link_mesh(
        "ribbon_ivory_exoskeleton", bm, mats["ivory"],
        smooth=True, sharp_deg=44.0, uv_scale=0.32,
    )
    print(f"Sculpted ribbon_ivory_exoskeleton: {len(exo.data.loop_triangles)} tris", flush=True)
    return exo


# ---------------------------------------------------------------------------
# Stage 4: Envelope Millwork — Honey-Timber Soffits, Sandstone Ashlar Piers,
#          Fluted Cedar Piers, Planar-per-Bay Glazing, 3 Skybridges,
#          Glass Balustrades, Planters & 4 Interactive CITYDOR1 Doors
# ---------------------------------------------------------------------------
def build_exterior_envelope_and_doors(mats, out_dir: Path):
    bm_soffit = bmesh.new()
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

    def add_mullion(p0, p1, half_w=0.026, half_d=0.046, normal_dir=None):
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

    def add_planar_glass_quad(p0_xy: Vector, p1_xy: Vector, z0: float, z1: float):
        """Strictly planar vertical architectural glazing quad (max_warp_mm == 0.000 mm!)."""
        bm_glass.faces.new((
            bm_glass.verts.new((p0_xy.x, p0_xy.y, z0)),
            bm_glass.verts.new((p1_xy.x, p1_xy.y, z0)),
            bm_glass.verts.new((p1_xy.x, p1_xy.y, z1)),
            bm_glass.verts.new((p0_xy.x, p0_xy.y, z1)),
        ))

    # ------------------------------------------------------------------
    # A. Warm Honey-Timber Balcony & Crown Soffits + Continuous Golden Edge LEDs
    # ------------------------------------------------------------------
    n_seg = 32
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)
    for side in (-1, 1):
        for lvl_idx in range(1, 7):
            fx = 0.16 if lvl_idx == 1 else (0.10 if lvl_idx == 5 else (0.28 if lvl_idx == 6 else 0.0))
            fy = 0.24 if lvl_idx == 1 else (0.14 if lvl_idx == 5 else (0.30 if lvl_idx == 6 else 0.0))
            z_sof = CEIL_Z[lvl_idx - 1]
            sof_in_v, sof_out_v = [], []
            led_secs = []
            for th in thetas:
                p_in = tower_glass_pt(side, th, z=0.0, dr=-0.04)
                p_out = tower_outer_pt(side, th, z=0.0, flare_x=fx, flare_y=fy)
                n_out = tower_normal_xy(th, TOWER_RX_OUT + fx, TOWER_RY_OUT + fy)
                p_rim = p_out - n_out * 0.24
                sof_in_v.append(bm_soffit.verts.new(p_in + Z_AXIS * (z_sof + 0.008)))
                sof_out_v.append(bm_soffit.verts.new(p_rim + Z_AXIS * (z_sof - 0.022)))
                p_led = p_out - n_out * 0.14
                led_secs.append([
                    p_led - n_out * 0.028 + Z_AXIS * (z_sof - 0.030),
                    p_led + n_out * 0.028 + Z_AXIS * (z_sof - 0.030),
                    p_led + n_out * 0.028 + Z_AXIS * (z_sof - 0.010),
                    p_led - n_out * 0.028 + Z_AXIS * (z_sof - 0.010),
                ])
            for k in range(n_seg):
                kn = (k + 1) % n_seg
                bm_soffit.faces.new((sof_out_v[k], sof_in_v[k], sof_in_v[kn], sof_out_v[kn]))
            sj.sweep(bm_led, led_secs, loop=True, closed=True, cap=False)

    # Warm honey-timber slatted underside soffit across the central pedestrian underpass arch vault!
    n_ax = 20
    u_xs = np.linspace(-UNDERPASS_HALF_W, UNDERPASS_HALF_W, n_ax)
    def underpass_z(x: float) -> float:
        ax = abs(x)
        if ax <= 1.65:
            return UNDERPASS_CROWN_Z
        u = min(1.0, (ax - 1.65) / (UNDERPASS_HALF_W + 0.14 - 1.65))
        return UNDERPASS_CROWN_Z - 1.25 * (1.0 - math.sqrt(max(0.0, 1.0 - u * u)))

    v_front = [bm_soffit.verts.new((float(x), -7.70, underpass_z(float(x)))) for x in u_xs]
    v_back = [bm_soffit.verts.new((float(x), +7.70, underpass_z(float(x)))) for x in u_xs]
    for k in range(n_ax - 1):
        bm_soffit.faces.new((v_front[k], v_back[k], v_back[k + 1], v_front[k + 1]))

    # Glowing golden LED edge trim along BOTH outer ground parabolic arch curves (front & rear)!
    for side in (-1, 1):
        for y_sign in (-1.0, 1.0):
            l_secs = []
            for i in range(16):
                t = i / 15.0
                ang_z = t * math.pi * 0.5
                x_in = side * (16.78 - 1.15 * (t ** 1.35))
                z_cur = 0.08 + (FLOOR_Z[1] - 0.14) * math.sin(ang_z)
                y_cur = y_sign * (3.85 + 2.85 * (t ** 1.3))
                q = Vector((x_in, y_cur, z_cur))
                l_secs.append([
                    q + Vector((-0.025, -0.025, -0.020)),
                    q + Vector(( 0.025, -0.025, -0.020)),
                    q + Vector(( 0.025,  0.025,  0.020)),
                    q + Vector((-0.025,  0.025,  0.020)),
                ])
            sj.sweep(bm_led, l_secs, loop=False, closed=True, cap=True)

    # Subtle glowing golden accent ribbon along the trailing underside of all 4 sweeping S-ribbons!
    for tower_side in (-1, 1):
        for y_side in (-1, 1):
            s_vals = np.linspace(0.08, 0.92, 26)
            spine = [s_ribbon_point(float(s), tower_side, y_side) for s in s_vals]
            l_secs = []
            for i, (p, n_out, hw) in enumerate(spine):
                p_prev = spine[max(0, i - 1)][0]
                p_next = spine[min(len(spine) - 1, i + 1)][0]
                tang = (p_next - p_prev).normalized()
                bino = n_out.cross(tang).normalized()
                if bino.z < 0:
                    bino = -bino
                q = p - bino * (hw * 0.86) + n_out * 0.03
                l_secs.append([
                    q - n_out * 0.020 - bino * 0.015,
                    q + n_out * 0.020 - bino * 0.015,
                    q + n_out * 0.020 + bino * 0.015,
                    q - n_out * 0.020 + bino * 0.015,
                ])
            sj.sweep(bm_led, l_secs, loop=False, closed=True, cap=True)

    # ------------------------------------------------------------------
    # B. Ground Floor (1F): Dressed Sandstone Ashlar Piers + Sconces,
    #    Fluted Outer Honey-Cedar Cheeks, Curved Lobby Glazing,
    #    and Interactive Doors #1 (`main_entry`) & #2 (`west_lobby_entry`)
    # ------------------------------------------------------------------
    z_l1_bot = Z_APRON
    z_l1_top = CEIL_Z[0] + 0.02
    z_l1_h = z_l1_top - z_l1_bot

    # 4 dressed warm sandstone ashlar piers flanking central pedestrian underpass (front & rear) + sconces!
    for y_sign in (-1.0, 1.0):
        out_n = Vector((0.0, y_sign, 0.0))
        u_dir = Vector((1.0, 0.0, 0.0))
        for x_pier in (-3.95, 3.95):
            c_pier = Vector((x_pier, y_sign * 7.82, z_l1_bot + 0.5 * z_l1_h))
            add_oriented_box(bm_ashlar, c_pier, u_dir, out_n, w=1.42, d=0.92, h=z_l1_h)
            # Sleek bronze up/down architectural sconce centered on each sandstone pier at Z = 1.95 m
            sc_p = Vector((x_pier, y_sign * 8.33, 1.95))
            add_oriented_box(bm_frame, sc_p, u_dir, out_n, w=0.14, d=0.10, h=0.36)
            add_oriented_box(bm_led, sc_p + Z_AXIS * 0.19, u_dir, out_n, w=0.12, d=0.08, h=0.04)
            add_oriented_box(bm_led, sc_p - Z_AXIS * 0.19, u_dir, out_n, w=0.12, d=0.08, h=0.04)

    # Solid interior dividing cheeks separating central pedestrian underpass (|X| <= 3.25)
    # from the West & East 1F lobbies (|X| >= 4.65)!
    for side in (-1, 1):
        x_wall = side * 3.95
        # Dressed sandstone interior cheek along the underpass from Y = -7.38 to +7.38
        add_oriented_box(
            bm_ashlar,
            Vector((x_wall, 0.0, z_l1_bot + 0.5 * z_l1_h)),
            Vector((0.0, 1.0, 0.0)), Vector((-side, 0.0, 0.0)),
            w=14.76, d=1.38, h=z_l1_h,
        )

    # West & East 1F Grand Glazed Lobbies (planar-per-bay curtain wall + fluted cedar outer cheeks!)
    for side in (-1, 1):
        # 1F outer fluted honey-cedar cheek alcove tucked beneath the sweeping outer ivory arch!
        a0_c, a1_c = mirror_span(side, -30.0, 30.0)
        angs_c = np.linspace(math.radians(a0_c), math.radians(a1_c), 8)
        back_s = []
        for th in angs_c:
            p = tower_glass_pt(side, th, z=0.0)
            n_out = tower_normal_xy(th, TOWER_RX_GLASS, TOWER_RY_GLASS)
            back_s.append([
                p - n_out * 0.18 + Z_AXIS * (z_l1_bot - 0.01),
                p + n_out * 0.04 + Z_AXIS * (z_l1_bot - 0.01),
                p + n_out * 0.04 + Z_AXIS * z_l1_top,
                p - n_out * 0.18 + Z_AXIS * z_l1_top,
            ])
        sj.sweep(bm_cedar_back, back_s, loop=False, closed=True, cap=True)
        for th_s in np.linspace(math.radians(a0_c + 2.0), math.radians(a1_c - 2.0), 10):
            p = tower_glass_pt(side, th_s, z=z_l1_bot + 0.5 * z_l1_h)
            n_out = tower_normal_xy(th_s, TOWER_RX_GLASS, TOWER_RY_GLASS)
            tang = Z_AXIS.cross(n_out).normalized()
            add_oriented_box(bm_cedar, p + n_out * 0.085, tang, n_out, w=0.14, d=0.09, h=z_l1_h)

        # Front (-Y) 1F straight panoramic lobby glazing chord (X from inner pier +-4.66 to outer shoulder +-14.30)
        # Contains Interactive Door #1 (`main_entry` on East) and #2 (`west_lobby_entry` on West)!
        x_in = side * 4.66
        x_out = side * 14.30
        x_door = side * LOBBY_DOOR_X
        x_d0 = x_door - MAIN_DOOR_W * 0.5
        x_d1 = x_door + MAIN_DOOR_W * 0.5
        # Ordered west-to-east X station list for this tower's front 1F curtain wall
        xs_raw = sorted([x_in, side * 6.85, x_d0, x_d1, side * 12.20, x_out])
        out_south = Vector((0.0, -1.0, 0.0))
        y_gl = LOBBY_FRONT_Y
        span_w = abs(x_out - x_in)
        mid_x = 0.5 * (x_in + x_out)

        add_oriented_box(bm_frame, Vector((mid_x, y_gl, z_l1_top - 0.03)), Vector((1, 0, 0)), out_south,
                         w=span_w + 0.14, d=0.14, h=0.09)
        add_oriented_box(bm_frame, Vector((mid_x, y_gl, z_l1_bot + 0.02)), Vector((1, 0, 0)), out_south,
                         w=span_w + 0.14, d=0.14, h=0.05)
        for xk in xs_raw:
            add_mullion((xk, y_gl, z_l1_bot), (xk, y_gl, z_l1_top), half_w=0.034, half_d=0.058, normal_dir=out_south)

        z_door_top = z_l1_bot + MAIN_DOOR_H
        add_oriented_box(bm_frame, Vector((x_door, y_gl, z_door_top + 0.03)), Vector((1, 0, 0)), out_south,
                         w=MAIN_DOOR_W + 0.08, d=0.13, h=0.065)
        # Flush brushed-steel entry threshold plate
        add_oriented_box(bm_steel, Vector((x_door, y_gl, z_l1_bot + 0.008)), Vector((1, 0, 0)), out_south,
                         w=MAIN_DOOR_W + 0.14, d=0.28, h=0.014)

        for bi in range(len(xs_raw) - 1):
            xa, xb = xs_raw[bi], xs_raw[bi + 1]
            if abs(0.5 * (xa + xb) - x_door) < 0.10:
                # Upper clerestory transom glass above hinged door
                add_planar_glass_quad(Vector((xa + 0.03, y_gl, 0.0)), Vector((xb - 0.03, y_gl, 0.0)),
                                      z_door_top + 0.06, z_l1_top - 0.06)
            else:
                add_planar_glass_quad(Vector((xa + 0.03, y_gl, 0.0)), Vector((xb - 0.03, y_gl, 0.0)),
                                      z_l1_bot + 0.04, z_l1_top - 0.06)

        # Export interactive hinged door leaf (`main_entry` for East, `west_lobby_entry` for West)
        door_id = "main_entry" if side > 0 else "west_lobby_entry"
        bm_dw = bmesh.new()
        bm_df = bmesh.new()
        bm_dg = bmesh.new()
        bm_dl = bmesh.new()
        bm_ds = bmesh.new()
        dw, dh = MAIN_DOOR_W - 0.04, MAIN_DOOR_H - 0.015
        dc = Vector((x_door, y_gl, z_l1_bot + 0.012))
        add_oriented_box(bm_df, dc + Vector((-dw * 0.46, 0.0, dh * 0.5)), Vector((1, 0, 0)), out_south, 0.10, 0.065, dh)
        add_oriented_box(bm_df, dc + Vector(( dw * 0.46, 0.0, dh * 0.5)), Vector((1, 0, 0)), out_south, 0.10, 0.065, dh)
        add_oriented_box(bm_df, dc + Vector((0.0, 0.0, 0.06)), Vector((1, 0, 0)), out_south, dw, 0.065, 0.12)
        add_oriented_box(bm_df, dc + Vector((0.0, 0.0, dh - 0.05)), Vector((1, 0, 0)), out_south, dw, 0.065, 0.10)
        # Fluted honey-cedar stile panel on hinge side + warm vertical LED accent + adult pull bars!
        add_oriented_box(bm_dw, dc + Vector((dw * 0.24, 0.0, dh * 0.5)), Vector((1, 0, 0)), out_south, 0.36, 0.058, dh - 0.18)
        for sgn in (-1.0, 1.0):
            add_oriented_box(bm_dl, dc + Vector((dw * 0.04, sgn * 0.034, dh * 0.5)), Vector((1, 0, 0)), out_south, 0.018, 0.008, dh - 0.24)
            hx = -dw * 0.26
            add_oriented_box(bm_ds, dc + Vector((hx, sgn * 0.072, DOOR_HANDLE_H)), Vector((1, 0, 0)), out_south, 0.022, 0.020, 0.68)
            for dz in (-0.25, 0.25):
                add_oriented_box(bm_ds, dc + Vector((hx, sgn * 0.048, DOOR_HANDLE_H + dz)), Vector((1, 0, 0)), out_south, 0.016, 0.048, 0.016)
        bm_dg.faces.new((
            bm_dg.verts.new(dc + Vector((-dw * 0.41, 0.0, 0.12))),
            bm_dg.verts.new(dc + Vector(( dw * 0.03, 0.0, 0.12))),
            bm_dg.verts.new(dc + Vector(( dw * 0.03, 0.0, dh - 0.10))),
            bm_dg.verts.new(dc + Vector((-dw * 0.41, 0.0, dh - 0.10))),
        ))
        dpiv = Vector((x_d1, y_gl, z_l1_bot))
        dyaw = math.pi  # Local +X runs from east hinge jamb to west latch jamb
        dglb, dsha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("wood", bm_dw, mats["cedar"], True, 35.0, 0.55),
                ("frame", bm_df, mats["frame"], False, 35.0, 1.0),
                ("glass", bm_dg, mats["glass"], False, 35.0, 0.5),
                ("led", bm_dl, mats["led"], False, 35.0, 1.0),
                ("steel", bm_ds, mats["steel"], True, 35.0, 1.0),
            ],
            pivot=dpiv, closed_yaw_rad=dyaw, link_mesh_fn=hst.link_mesh,
        )
        door_records.append({
            "id": door_id, "glb": str(dglb), "glb_sha256": dsha,
            "kind": "hinged", "initial_open": False,
            "pivot": [round(dpiv.x, 4), round(dpiv.y, 4), round(dpiv.z, 4)],
            "closed_yaw_deg": round(math.degrees(dyaw), 3),
            "swing_deg": -94.0,  # Swings cleanly inward (+Y) into lobby!
            "slide": [0.0, 0.0, 0.0],
            "barrier": [[round(x_d0, 4), round(y_gl, 4)], [round(x_d1, 4), round(y_gl, 4)]],
            "z_range": [round(z_l1_bot, 3), round(z_door_top, 3)],
            "interact_radius": 2.6, "sky_vis": 0.78, "warm_lamp": 0.35, "ao": 0.90,
        })

        # Rear (+Y) 1F straight panoramic lobby curtain wall (5 clear bays!)
        out_north = Vector((0.0, 1.0, 0.0))
        y_rear = -LOBBY_FRONT_Y
        add_oriented_box(bm_frame, Vector((mid_x, y_rear, z_l1_top - 0.03)), Vector((1, 0, 0)), out_north,
                         w=span_w + 0.14, d=0.14, h=0.09)
        add_oriented_box(bm_frame, Vector((mid_x, y_rear, z_l1_bot + 0.02)), Vector((1, 0, 0)), out_north,
                         w=span_w + 0.14, d=0.14, h=0.05)
        for xk in xs_raw:
            add_mullion((xk, y_rear, z_l1_bot), (xk, y_rear, z_l1_top), half_w=0.032, half_d=0.054, normal_dir=out_north)
        for bi in range(len(xs_raw) - 1):
            xa, xb = xs_raw[bi], xs_raw[bi + 1]
            add_planar_glass_quad(Vector((xb - 0.03, y_rear, 0.0)), Vector((xa + 0.03, y_rear, 0.0)),
                                  z_l1_bot + 0.04, z_l1_top - 0.06)

        # Curved outer corner closing bays connecting front/rear straight chords (X = +-14.30) to outer cedar cheeks (+-30 deg)
        for y_sign in (-1.0, 1.0):
            p_chord = Vector((x_out, y_sign * abs(LOBBY_FRONT_Y), 0.0))
            a_end_e = -30.0 if y_sign < 0 else 30.0
            a_end = a_end_e if side > 0 else (180.0 - a_end_e)
            p_arc = tower_glass_pt(side, math.radians(a_end), z=0.0)
            mid_p = 0.5 * (p_chord + p_arc)
            # Push midpoint slightly out onto curve
            a_mid_e = -48.0 if y_sign < 0 else 48.0
            a_mid = a_mid_e if side > 0 else (180.0 - a_mid_e)
            p_mid = tower_glass_pt(side, math.radians(a_mid), z=0.0)
            pts_c = [p_chord, p_mid, p_arc]
            for pa, pb in zip(pts_c, pts_c[1:]):
                tang = (pb - pa).normalized()
                n_out = Vector((tang.y, -tang.x, 0.0)).normalized()
                if n_out.dot(Vector((side, y_sign, 0.0))) < 0:
                    n_out = -n_out
                add_mullion(pa + Z_AXIS * z_l1_bot, pa + Z_AXIS * z_l1_top, half_w=0.030, half_d=0.050, normal_dir=n_out)
                add_oriented_box(bm_frame, 0.5 * (pa + pb) + Z_AXIS * (z_l1_top - 0.03), tang, n_out, (pb - pa).length + 0.08, 0.11, 0.08)
                add_oriented_box(bm_frame, 0.5 * (pa + pb) + Z_AXIS * (z_l1_bot + 0.02), tang, n_out, (pb - pa).length + 0.08, 0.11, 0.05)
                add_planar_glass_quad(pa, pb, z_l1_bot + 0.04, z_l1_top - 0.06)

    # ------------------------------------------------------------------
    # C. Upper 5 Storeys (2F..6F) on BOTH Towers:
    #    Balcony Timber Decks, Fluted Cedar Piers, Planar-per-Bay Glazing,
    #    2F Interactive Sliding Balcony Doors, Glass Balustrades & Planters
    # ------------------------------------------------------------------
    for side in (-1, 1):
        for lvl_idx in range(1, 6):
            zf = FLOOR_Z[lvl_idx]
            zc = CEIL_Z[lvl_idx]
            fh = zc - zf
            fx = 0.16 if lvl_idx == 1 else (0.10 if lvl_idx == 5 else 0.0)
            fy = 0.24 if lvl_idx == 1 else (0.14 if lvl_idx == 5 else 0.0)
            is_bridge_lvl = (lvl_idx in SKYBRIDGE_LEVELS)

            # 1. Single-sided upward warm timber balcony walkway deck
            d_in_v = [bm_balc_deck.verts.new(tower_glass_pt(side, th, z=zf - 0.002, dr=-0.05)) for th in thetas]
            d_out_v = [bm_balc_deck.verts.new(tower_outer_pt(side, th, z=zf - 0.002, dr=-0.22, flare_x=fx, flare_y=fy)) for th in thetas]
            for k in range(n_seg):
                kn = (k + 1) % n_seg
                bm_balc_deck.faces.new((d_in_v[k], d_out_v[k], d_out_v[kn], d_in_v[kn]))

            # 2. Four warm fluted honey-cedar structural piers around each tower
            for a0_e, a1_e in EAST_CEDAR_SPANS:
                a0_deg, a1_deg = mirror_span(side, a0_e, a1_e)
                angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), 5)
                back_secs = []
                for th in angs:
                    p = tower_glass_pt(side, th, z=0.0)
                    n_out = tower_normal_xy(th, TOWER_RX_GLASS, TOWER_RY_GLASS)
                    back_secs.append([
                        p - n_out * 0.15 + Z_AXIS * (zf - 0.01),
                        p + n_out * 0.04 + Z_AXIS * (zf - 0.01),
                        p + n_out * 0.04 + Z_AXIS * (zc + 0.02),
                        p - n_out * 0.15 + Z_AXIS * (zc + 0.02),
                    ])
                sj.sweep(bm_cedar_back, back_secs, loop=False, closed=True, cap=True)
                for th_s in np.linspace(math.radians(a0_deg + 1.5), math.radians(a1_deg - 1.5), 6):
                    p = tower_glass_pt(side, th_s, z=zf + 0.5 * fh)
                    n_out = tower_normal_xy(th_s, TOWER_RX_GLASS, TOWER_RY_GLASS)
                    tang = Z_AXIS.cross(n_out).normalized()
                    add_oriented_box(bm_cedar, p + n_out * 0.08, tang, n_out, w=0.125, d=0.085, h=fh + 0.01)

            # 3. Panoramic curved planar-per-bay glazing + 2F interactive sliding balcony doors!
            arcs = list(EAST_GLAZING_ARCS_COMMON)
            # Inner tower face (facing X=0): open at skybridge levels (2F, 4F, 6F), glazed on 3F & 5F!
            if not is_bridge_lvl:
                arcs.append((144.0, 216.0, 4))
            else:
                # Close the flanking shoulders beside the skybridge mouth (|Y| > BRIDGE_HALF_Y)
                arcs.append((144.0, 162.5, 1))
                arcs.append((197.5, 216.0, 1))

            for arc_i, (a0_e, a1_e, nb) in enumerate(arcs):
                a0_deg, a1_deg = mirror_span(side, a0_e, a1_e)
                if lvl_idx == 1 and arc_i == 0:
                    # Front (-Y) 2F panoramic arc: align exact bay to SLIDE_BAY_A0..A1 (-99 .. -81 deg, ~1.72 m clear!)
                    ang_degs = [-124.0, -111.5, SLIDE_BAY_A0, SLIDE_BAY_A1, -68.5, -46.0]
                    slide_bay = 2
                else:
                    ang_degs = list(np.linspace(a0_deg, a1_deg, nb + 1))
                    slide_bay = -1

                angs = [math.radians(a) for a in ang_degs]
                top_r, bot_r = [], []
                for th in angs:
                    p = tower_glass_pt(side, th, z=0.0)
                    n_out = tower_normal_xy(th, TOWER_RX_GLASS, TOWER_RY_GLASS)
                    add_mullion(p + Z_AXIS * (zf - 0.01), p + Z_AXIS * (zc + 0.02),
                                half_w=0.026, half_d=0.048, normal_dir=n_out)
                    top_r.append([p + n_out * dn + Z_AXIS * (zc + dz) for dn, dz in ((-0.052, -0.05), (0.052, -0.05), (0.052, 0.03), (-0.052, 0.03))])
                    bot_r.append([p + n_out * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.052, -0.02), (0.052, -0.02), (0.052, 0.04), (-0.052, 0.04))])
                sj.sweep(bm_frame, top_r)
                sj.sweep(bm_frame, bot_r)

                for k in range(len(angs) - 1):
                    p0 = tower_glass_pt(side, angs[k], z=0.0)
                    p1 = tower_glass_pt(side, angs[k + 1], z=0.0)
                    if k == slide_bay:
                        tang = (p1 - p0).normalized()
                        out_n = Vector((tang.y, -tang.x, 0.0)).normalized()
                        if out_n.y > 0:
                            out_n = -out_n
                        z_sd_top = zf + 2.30
                        mid_s = 0.5 * (p0 + p1)
                        add_oriented_box(bm_frame, mid_s + Z_AXIS * (z_sd_top + 0.025), tang, out_n,
                                         w=(p1 - p0).length + 0.06, d=0.11, h=0.055)
                        add_planar_glass_quad(p0, p1, z_sd_top + 0.05, zc - 0.04)
                        for d_tr in (-0.055, 0.055):
                            hst.add_beam(bm_steel, p0 + out_n * d_tr + Z_AXIS * (zf + 0.004),
                                         p1 + out_n * d_tr + Z_AXIS * (zf + 0.004), 0.012, 0.004)
                        door_id = "east_balcony_slide" if side > 0 else "west_balcony_slide"
                        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                            p0, p1, zf, z_sd_top, out_n, track_offset=-0.055,
                            handle_height=DOOR_HANDLE_H, handle_side=0.22,
                        )
                        s_piv = Vector((p0.x, p0.y, zf))
                        s_yaw = math.atan2(tang.y, tang.x)
                        s_slide = (p1 - p0) * 0.92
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
                    add_planar_glass_quad(p0, p1, zf + 0.03, zc - 0.04)

            # 4. Continuous wrap-around 1.05 m glass + swept bronze balustrade (gapped cleanly across skybridge throat!)
            rail_pts = [tower_outer_pt(side, th, z=0.0, dr=-0.20, flare_x=fx, flare_y=fy) for th in thetas]
            rail_nrms = [tower_normal_xy(th, TOWER_RX_OUT + fx, TOWER_RY_OUT + fy) for th in thetas]
            run_shoe, run_cap = [], []
            for k in range(n_seg):
                kn = (k + 1) % n_seg
                p0, p1 = rail_pts[k], rail_pts[kn]
                pm = 0.5 * (p0 + p1)
                skip = is_bridge_lvl and abs(pm.x) < BRIDGE_SPAN_X + 0.25 and abs(pm.y) < BRIDGE_HALF_Y + 0.15
                if skip:
                    if len(run_shoe) >= 2:
                        sj.sweep(bm_frame, run_shoe, loop=False, closed=True, cap=True)
                        sj.sweep(bm_frame, run_cap, loop=False, closed=True, cap=True)
                    run_shoe, run_cap = [], []
                    continue
                if not run_shoe:
                    n0 = rail_nrms[k]
                    run_shoe.append([p0 + n0 * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.028, -0.01), (0.028, -0.01), (0.028, 0.068), (-0.028, 0.068))])
                    run_cap.append([p0 + n0 * dn + Z_AXIS * (zf + BALUSTRADE_H + dz) for dn, dz in ((-0.026, -0.020), (0.026, -0.020), (0.026, 0.018), (-0.026, 0.018))])
                n1 = rail_nrms[kn]
                run_shoe.append([p1 + n1 * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.028, -0.01), (0.028, -0.01), (0.028, 0.068), (-0.028, 0.068))])
                run_cap.append([p1 + n1 * dn + Z_AXIS * (zf + BALUSTRADE_H + dz) for dn, dz in ((-0.026, -0.020), (0.026, -0.020), (0.026, 0.018), (-0.026, 0.018))])
                if k % 3 == 0:
                    tang = (p1 - p0).normalized()
                    add_oriented_box(bm_steel, p0 + Z_AXIS * (zf + 0.5 * BALUSTRADE_H), tang, rail_nrms[k], 0.026, 0.030, BALUSTRADE_H - 0.04)
                add_planar_glass_quad(p0, p1, zf + 0.065, zf + BALUSTRADE_H - 0.020)
            if len(run_shoe) >= 2:
                closed_rail = (not is_bridge_lvl) and (len(run_shoe) == n_seg + 1)
                if closed_rail:
                    run_shoe.pop()
                    run_cap.pop()
                sj.sweep(bm_frame, run_shoe, loop=closed_rail, closed=True, cap=not closed_rail)
                sj.sweep(bm_frame, run_cap, loop=closed_rail, closed=True, cap=not closed_rail)

            # 5. Sleek low perimeter balcony planter troughs (`farm_soil` beds) on outer/rear arcs
            for a0_e, a1_e in EAST_PLANTER_ARCS:
                a0_deg, a1_deg = mirror_span(side, a0_e, a1_e)
                p_angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), 3)
                pb_secs, soil_secs = [], []
                for th in p_angs:
                    p_ext = tower_outer_pt(side, th, z=0.0, dr=-0.28, flare_x=fx, flare_y=fy)
                    n_out = tower_normal_xy(th, TOWER_RX_OUT + fx, TOWER_RY_OUT + fy)
                    p_int = p_ext - n_out * 0.42
                    pb_secs.append([
                        p_int + Z_AXIS * (zf - 0.005),
                        p_ext + Z_AXIS * (zf - 0.005),
                        p_ext + Z_AXIS * (zf + 0.27),
                        p_int + Z_AXIS * (zf + 0.27),
                    ])
                    soil_secs.append([
                        p_int + n_out * 0.04 + Z_AXIS * (zf + 0.23),
                        p_ext - n_out * 0.04 + Z_AXIS * (zf + 0.23),
                        p_ext - n_out * 0.04 + Z_AXIS * (zf + 0.275),
                        p_int + n_out * 0.04 + Z_AXIS * (zf + 0.275),
                    ])
                sj.sweep(bm_planter_body, pb_secs, loop=False, closed=True, cap=True)
                sj.sweep(bm_planter_soil, soil_secs, loop=False, closed=True, cap=True)
                for th_f in np.linspace(math.radians(a0_deg + 5.0), math.radians(a1_deg - 5.0), 2):
                    p_ext = tower_outer_pt(side, th_f, z=0.0, dr=-0.28, flare_x=fx, flare_y=fy)
                    n_out = tower_normal_xy(th_f, TOWER_RX_OUT + fx, TOWER_RY_OUT + fy)
                    p_mid = p_ext - n_out * 0.21
                    planter_beds.append({
                        "floor": lvl_idx + 1,
                        "pos": [round(p_mid.x, 4), round(p_mid.y, 4), round(zf + 0.268, 4)],
                        "yaw_deg": round(math.degrees(th_f) + 90.0, 2),
                    })

    # ------------------------------------------------------------------
    # D. Three Suspended Glazed Skybridges (`2F`, `4F`, `6F`):
    #    Planar Glass Walls, Bronze Mullions, Warm Timber Underside Soffits & Edge LEDs!
    # ------------------------------------------------------------------
    b_xs = np.linspace(-4.72, 4.72, 6)  # 5 sleek vertical glazed bays per bridge face!
    for lvl_idx in SKYBRIDGE_LEVELS:
        zf = FLOOR_Z[lvl_idx]
        zc = CEIL_Z[lvl_idx]
        # Warm honey-timber underside soffit & perimeter golden LED strips under each skybridge
        bm_soffit.faces.new((
            bm_soffit.verts.new((-4.80, -BRIDGE_HALF_Y + 0.14, zf - 0.305)),
            bm_soffit.verts.new((-4.80,  BRIDGE_HALF_Y - 0.14, zf - 0.305)),
            bm_soffit.verts.new(( 4.80,  BRIDGE_HALF_Y - 0.14, zf - 0.305)),
            bm_soffit.verts.new(( 4.80, -BRIDGE_HALF_Y + 0.14, zf - 0.305)),
        ))
        for y_sign in (-1.0, 1.0):
            yg = y_sign * (BRIDGE_HALF_Y - 0.12)
            out_n = Vector((0.0, y_sign, 0.0))
            # Glowing golden LED strip along bottom edge & top edge of each skybridge!
            hst.add_beam(bm_led, Vector((-4.75, y_sign * (BRIDGE_HALF_Y - 0.04), zf - 0.28)),
                         Vector((4.75, y_sign * (BRIDGE_HALF_Y - 0.04), zf - 0.28)), 0.022, 0.016)
            hst.add_beam(bm_led, Vector((-4.75, y_sign * (BRIDGE_HALF_Y - 0.04), zc + 0.02)),
                         Vector((4.75, y_sign * (BRIDGE_HALF_Y - 0.04), zc + 0.02)), 0.022, 0.016)
            # Continuous bronze sill, guardrail bar, & top header along skybridge glazing
            add_oriented_box(bm_frame, Vector((0.0, yg, zf + 0.02)), Vector((1, 0, 0)), out_n, 9.52, 0.10, 0.05)
            add_oriented_box(bm_frame, Vector((0.0, yg, zc - 0.02)), Vector((1, 0, 0)), out_n, 9.52, 0.10, 0.06)
            add_oriented_box(bm_steel, Vector((0.0, yg - y_sign * 0.08, zf + BALUSTRADE_H)), Vector((1, 0, 0)), out_n, 9.36, 0.036, 0.032)
            for xk in b_xs:
                add_mullion((float(xk), yg, zf), (float(xk), yg, zc), half_w=0.028, half_d=0.048, normal_dir=out_n)
            for xa, xb in zip(b_xs, b_xs[1:]):
                if y_sign < 0:
                    add_planar_glass_quad(Vector((float(xa) + 0.026, yg, 0.0)), Vector((float(xb) - 0.026, yg, 0.0)), zf + 0.04, zc - 0.04)
                else:
                    add_planar_glass_quad(Vector((float(xb) - 0.026, yg, 0.0)), Vector((float(xa) + 0.026, yg, 0.0)), zf + 0.04, zc - 0.04)

    # Recalc normals cleanly (keep single-sided soffits downward -Z & balcony decks upward +Z!)
    for bm in (bm_frame, bm_cedar, bm_cedar_back, bm_ashlar, bm_led, bm_steel, bm_planter_body, bm_planter_soil):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm_soffit.normal_update()
    for f in bm_soffit.faces:
        if f.normal.z > 0:
            f.normal_flip()
    bm_balc_deck.normal_update()
    for f in bm_balc_deck.faces:
        if f.normal.z < 0:
            f.normal_flip()
    bm_glass.normal_update()
    for f in bm_glass.faces:
        c = f.calc_center_median()
        if abs(c.x) < 4.75:
            out_dir = Vector((0.0, 1.0 if c.y >= 0 else -1.0, 0.0))
        else:
            cx_ref = TOWER_CX if c.x >= 0 else -TOWER_CX
            out_dir = Vector((c.x - cx_ref, c.y, 0.0))
        if out_dir.length > 1e-4 and f.normal.dot(out_dir) < 0:
            f.normal_flip()

    objs = [
        hst.link_mesh("timber_soffits", bm_soffit, mats["soffit_wood"], smooth=True, sharp_deg=42.0, uv_scale=0.45),
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("cedar_fluted_piers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("cedar_pier_backings", bm_cedar_back, mats["cedar_dark"], smooth=True, sharp_deg=40.0, uv_scale=0.55),
        hst.link_mesh("stone_ground_piers", bm_ashlar, mats["ashlar"], smooth=False, uv_scale=0.42),
        hst.link_mesh("arch_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("balcony_planter_curbs", bm_planter_body, mats["planter_curb"], smooth=False, uv_scale=0.65),
        hst.link_mesh("balcony_planter_soil", bm_planter_soil, mats["soil"], smooth=False, uv_scale=0.80),
        hst.link_mesh("balcony_timber_decks", bm_balc_deck, mats["deck"], smooth=False, uv_scale=0.45),
    ]
    return objs, door_records, planter_beds


# ---------------------------------------------------------------------------
# Stage 5: Ground Travertine Plaza, Underpass Pavement, Arrival Steps &
#          Buried Hillside Masonry Plinth (`Z = -1.80..0.0 m`)
# ---------------------------------------------------------------------------
def build_plinth_and_foundation(mats):
    bm_plinth = bmesh.new()
    bm_skirt = bmesh.new()
    bm_sled = bmesh.new()

    # 1. Unified ground base terrace at Z_STEP_0 = 0.155 m (flush with city PATH_LIFT = 0.150 m!)
    #    Covers central pedestrian underpass (X in [-4.5, +4.5], Y in [-9.85, +9.85]) AND continuous
    #    front & rear arrival promenades across the full twin-tower width!
    p_base = [
        Vector((-17.65, -9.85, -0.05)),
        Vector(( 17.65, -9.85, -0.05)),
        Vector(( 17.65,  9.85, -0.05)),
        Vector((-17.65,  9.85, -0.05)),
    ]
    sj.prism(bm_plinth, p_base, Z_AXIS * (Z_STEP_0 + 0.05))

    # 2. Buried hillside retaining masonry plinth (`foundation_plinth`, Z = -1.800 .. Z_STEP_0 - 0.01)
    #    Unbroken retaining foundation beneath BOTH towers, central underpass, and arrival terraces!
    p_skirt = [
        Vector((-17.60, -9.80, SKIRT_BOTTOM_Z)),
        Vector(( 17.60, -9.80, SKIRT_BOTTOM_Z)),
        Vector(( 17.60,  9.80, SKIRT_BOTTOM_Z)),
        Vector((-17.60,  9.80, SKIRT_BOTTOM_Z)),
    ]
    sj.prism(bm_skirt, p_skirt, Z_AXIS * (Z_STEP_0 - 0.01 - SKIRT_BOTTOM_Z))

    # 3. Low-riser travertine lobby plinths (Z_STEP_1 = 0.205, Z_APRON = 0.255, riser <= 0.050 m!)
    #    under the West & East ground lobbies while keeping central underpass flush at Z_STEP_0 = 0.155 m!
    for side in (-1, 1):
        x0 = 3.60 if side > 0 else -17.35
        x1 = 17.35 if side > 0 else -3.60
        # Step 1 (Y from -9.05 to +9.05, Z = 0.205 m)
        sj.prism(
            bm_plinth,
            [Vector((x0, -9.05, 0.10)), Vector((x1, -9.05, 0.10)), Vector((x1, 9.05, 0.10)), Vector((x0, 9.05, 0.10))],
            Z_AXIS * (Z_STEP_1 - 0.10),
        )
        # Apron (Y from -8.40 to +8.40, Z = 0.255 m)
        sj.prism(
            bm_plinth,
            [Vector((x0 + 0.15 * side, -8.40, 0.15)), Vector((x1 - 0.15 * side, -8.40, 0.15)),
             Vector((x1 - 0.15 * side,  8.40, 0.15)), Vector((x0 + 0.15 * side,  8.40, 0.15))],
            Z_AXIS * (Z_APRON - 0.15),
        )
        # Warm glowing nosing LED strips beneath the two front arrival steps of each lobby!
        xl_a = min(side * 5.0, side * 13.8)
        xl_b = max(side * 5.0, side * 13.8)
        hst.add_beam(bm_sled, Vector((xl_a, -9.06, Z_STEP_1 - 0.02)), Vector((xl_b, -9.06, Z_STEP_1 - 0.02)), 0.008, 0.008)
        hst.add_beam(bm_sled, Vector((xl_a, -8.41, Z_APRON - 0.02)), Vector((xl_b, -8.41, Z_APRON - 0.02)), 0.008, 0.008)

    for bm in (bm_plinth, bm_skirt, bm_sled):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("entry_steps_plinth", bm_plinth, mats["travertine"], smooth=False, uv_scale=0.42),
        hst.link_mesh("foundation_plinth", bm_skirt, mats["masonry_skirt"], smooth=False, uv_scale=0.38),
        hst.link_mesh("entry_step_leds", bm_sled, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 6: 6-Storey Twin-Tower Interior Floors, Skybridge Decks, Ceilings,
#          Iconic Glowing Circular Ceiling LED Halos, Helical Stair (1F->2F),
#          Partitions, Built-in 2F Kitchen & Linen Curtains
# ---------------------------------------------------------------------------
def build_interior_millwork(mats):
    bm_floor_l1 = bmesh.new()
    bm_floor_l2 = bmesh.new()      # Walkable 2F West loft + 2F Skybridge + 2F East loft!
    bm_floors_upper = bmesh.new()  # 3F..6F + 4F & 6F skybridges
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

    n_seg = 36
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    def make_tower_single_sheet(bm, side: int, z_val: float, face_up: bool, cut_well: bool = False, well_fan: bool = False):
        outer_2d = [(tower_glass_pt(side, th, dr=0.08).x, tower_glass_pt(side, th, dr=0.08).y) for th in thetas]
        if not cut_well:
            verts = [bm.verts.new((x, y, z_val)) for x, y in outer_2d]
            bm.faces.new(verts if face_up else list(reversed(verts)))
            return
        # Cut circular stairwell opening around STAIR_WELL in East tower
        well_angs = np.linspace(0.0, math.tau, n_seg, endpoint=False)
        inner_v, outer_v = [], []
        for a in well_angs:
            d = Vector((math.cos(a), math.sin(a), 0.0))
            r_lo, r_hi = 1.6, 12.0
            for _ in range(18):
                rm = 0.5 * (r_lo + r_hi)
                px, py = STAIR_WELL.x + d.x * rm, STAIR_WELL.y + d.y * rm
                dx = px - side * TOWER_CX
                th = math.atan2(py, dx)
                if math.hypot(dx, py) < superellipse_radius(th, TOWER_RX_GLASS, TOWER_RY_GLASS) + 0.08:
                    r_lo = rm
                else:
                    r_hi = rm
            inner_v.append(bm.verts.new(STAIR_WELL + d * STAIR_R_WELL + Z_AXIS * z_val))
            outer_v.append(bm.verts.new(STAIR_WELL + d * r_lo + Z_AXIS * z_val))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            quad = (inner_v[k], outer_v[k], outer_v[kn], inner_v[kn])
            bm.faces.new(quad if face_up else tuple(reversed(quad)))
        if well_fan:
            f_angs = np.linspace(math.radians(-145.0), math.radians(STAIR_END_DEG), 11)
            f_in = [bm.verts.new(STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * STAIR_R_IN + Z_AXIS * z_val) for a in f_angs]
            f_out = [bm.verts.new(STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * (STAIR_R_WELL + 0.04) + Z_AXIS * z_val) for a in f_angs]
            for k in range(len(f_angs) - 1):
                quad = (f_in[k], f_out[k], f_out[k + 1], f_in[k + 1])
                bm.faces.new(quad if face_up else tuple(reversed(quad)))

    def make_tower_slab_with_well(bm, side: int, z_top: float, thickness: float):
        """Crisp rimmed oak floor slab on East 2F around helical stairwell opening."""
        well_angs = np.linspace(0.0, math.tau, n_seg, endpoint=False)
        inner_r, outer_r = [], []
        for a in well_angs:
            d = Vector((math.cos(a), math.sin(a), 0.0))
            r_lo, r_hi = 1.6, 12.0
            for _ in range(18):
                rm = 0.5 * (r_lo + r_hi)
                px, py = STAIR_WELL.x + d.x * rm, STAIR_WELL.y + d.y * rm
                dx = px - side * TOWER_CX
                th = math.atan2(py, dx)
                if math.hypot(dx, py) < superellipse_radius(th, TOWER_RX_GLASS, TOWER_RY_GLASS) + 0.08:
                    r_lo = rm
                else:
                    r_hi = rm
            inner_r.append(STAIR_WELL + d * STAIR_R_WELL)
            outer_r.append(STAIR_WELL + d * r_lo)
        top_in = [bm.verts.new(p + Z_AXIS * z_top) for p in inner_r]
        top_out = [bm.verts.new(p + Z_AXIS * z_top) for p in outer_r]
        bot_in = [bm.verts.new(p + Z_AXIS * (z_top - thickness)) for p in inner_r]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((top_in[k], top_out[k], top_out[kn], top_in[kn]))
            bm.faces.new((top_in[kn], top_in[k], bot_in[k], bot_in[kn]))
        # Flush landing transition fan at top of stair
        f_angs = np.linspace(math.radians(-145.0), math.radians(STAIR_END_DEG), 11)
        f_in = [STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * STAIR_R_IN for a in f_angs]
        f_out = [STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * (STAIR_R_WELL + 0.04) for a in f_angs]
        for k in range(len(f_angs) - 1):
            ring_b = [f_in[k] + Z_AXIS * (z_top - thickness), f_out[k] + Z_AXIS * (z_top - thickness),
                      f_out[k + 1] + Z_AXIS * (z_top - thickness), f_in[k + 1] + Z_AXIS * (z_top - thickness)]
            sj.prism(bm, ring_b, Z_AXIS * thickness)

    def add_bridge_sheet(bm, z_val: float, face_up: bool):
        pts = [
            (-BRIDGE_SPAN_X, -BRIDGE_HALF_Y + 0.12, z_val),
            ( BRIDGE_SPAN_X, -BRIDGE_HALF_Y + 0.12, z_val),
            ( BRIDGE_SPAN_X,  BRIDGE_HALF_Y - 0.12, z_val),
            (-BRIDGE_SPAN_X,  BRIDGE_HALF_Y - 0.12, z_val),
        ]
        vs = [bm.verts.new(p) for p in pts]
        bm.faces.new(vs if face_up else list(reversed(vs)))

    # 1. Interior oak floors across BOTH towers & ALL 3 skybridges!
    for side in (-1, 1):
        make_tower_single_sheet(bm_floor_l1, side, FLOOR_Z[0], face_up=True, cut_well=False)
    make_tower_single_sheet(bm_floor_l2, -1, FLOOR_Z[1], face_up=True, cut_well=False)
    make_tower_slab_with_well(bm_floor_l2, +1, FLOOR_Z[1], thickness=0.05)
    add_bridge_sheet(bm_floor_l2, FLOOR_Z[1], face_up=True)  # Walkable 2F skybridge floor!

    for lvl_idx in (2, 3, 4, 5):
        for side in (-1, 1):
            make_tower_single_sheet(bm_floors_upper, side, FLOOR_Z[lvl_idx], face_up=True, cut_well=False)
        if lvl_idx in SKYBRIDGE_LEVELS:
            add_bridge_sheet(bm_floors_upper, FLOOR_Z[lvl_idx], face_up=True)

    # 2. Single-sided downward interior ceilings (zero hidden cavity back-faces in UV1!)
    for side in (-1, 1):
        make_tower_single_sheet(bm_ceilings, side, CEIL_Z[0], face_up=False, cut_well=(side > 0))
    for lvl_idx in range(1, 6):
        for side in (-1, 1):
            make_tower_single_sheet(bm_ceilings, side, CEIL_Z[lvl_idx], face_up=False, cut_well=False)
        if lvl_idx in SKYBRIDGE_LEVELS:
            add_bridge_sheet(bm_ceilings, CEIL_Z[lvl_idx], face_up=False)

    # 3. ICONIC GLOWING CIRCULAR LED CEILING HALO RINGS ON ALL 6 FLOORS + ALL 3 SKYBRIDGES!
    #    (Matches ribbon_twin_loft-clean.png's unmistakable glowing rings inside every room & skybridge!)
    def add_led_ceiling_ring(cx: float, cy: float, z_ceil: float, radius: float, tube_w: float = 0.068, tube_h: float = 0.036, segs: int = 24):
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
        med = [bm_ceil_oak.verts.new((cx + (radius + 0.45) * math.cos(a), cy + (radius + 0.45) * math.sin(a), z_ceil - 0.011))
               for a in angs]
        bm_ceil_oak.faces.new(list(reversed(med)))

    for lvl_idx in range(6):
        zc = CEIL_Z[lvl_idx]
        s_cnt = 28 if lvl_idx <= 1 else 14
        # Twin towers: front & rear glowing circular ceiling halos on every storey!
        for side in (-1, 1):
            add_led_ceiling_ring(side * 10.10, -3.55, zc, 1.48 if lvl_idx == 0 else 1.32, segs=s_cnt)
            add_led_ceiling_ring(side * 10.10,  3.55, zc, 1.25, segs=s_cnt)
        # Signature glowing circular LED ring centered inside ALL 3 SKYBRIDGES (2F, 4F, 6F)!
        if lvl_idx in SKYBRIDGE_LEVELS:
            add_led_ceiling_ring(0.0, 0.0, zc, 1.30, tube_w=0.075, tube_h=0.040, segs=32)

    # 4. Warm Fluted Oak Elevator / Service Core Drums (one in West tower, one in East tower!)
    #    Positioned cleanly in rear-outer quadrant so front panoramas & walk corridors stay wide open!
    core_angs = np.linspace(0.0, math.tau, 20, endpoint=False)
    for side in (-1, 1):
        core_c = Vector((side * 13.05, 4.15, 0.0)) if side < 0 else Vector((side * 7.25, 4.45, 0.0))
        crx, cry = 1.30, 0.95
        for lvl_idx in range(6):
            zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
            ring_b = [Vector((core_c.x + crx * math.cos(a), core_c.y + cry * math.sin(a), zf - 0.01)) for a in core_angs]
            sj.prism(bm_wood_wall, ring_b, Z_AXIS * (zc - zf + 0.02))
            if lvl_idx <= 1:
                ey = core_c.y - cry - 0.015
                for sx in (-0.64, 0.64):
                    hst.add_beam(bm_kitchen_frame, Vector((core_c.x + sx, ey - 0.022, zf)),
                                 Vector((core_c.x + sx, ey - 0.022, zf + 2.24)), 0.030, 0.032)
                hst.add_beam(bm_kitchen_frame, Vector((core_c.x - 0.67, ey - 0.022, zf + 2.23)),
                             Vector((core_c.x + 0.67, ey - 0.022, zf + 2.23)), 0.034, 0.034)
                for dx in (-0.31, 0.31):
                    leaf = [
                        Vector((core_c.x + dx - 0.29, ey - 0.020, zf + 0.01)),
                        Vector((core_c.x + dx + 0.29, ey - 0.020, zf + 0.01)),
                        Vector((core_c.x + dx + 0.29, ey + 0.015, zf + 0.01)),
                        Vector((core_c.x + dx - 0.29, ey + 0.015, zf + 0.01)),
                    ]
                    sj.prism(bm_core_steel, leaf, Z_AXIS * 2.20)
                hst.add_beam(bm_ceil_led, Vector((core_c.x - 0.65, ey - 0.036, zf + 2.30)),
                             Vector((core_c.x + 0.65, ey - 0.036, zf + 2.30)), 0.012, 0.012)

    # 5. Interior Partition Screens (2F West bedroom screen + 3F..6F subtle architectural dividers)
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

    # 2F West Loft warm oak bedroom privacy screen (leaves wide 3.2 m walk opening at X = -8.5..-5.3!)
    add_wall_seg(bm_wood_wall, (-14.80, 1.95), (-9.85, 1.95), FLOOR_Z[1], CEIL_Z[1], thick=0.16)
    # 3F..6F warm interior apartment dividers (keeps every room richly structured & warmly lit!)
    for lvl_idx in range(2, 6):
        zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
        for side in (-1, 1):
            add_wall_seg(bm_plaster_wall, (side * 14.90, 0.85), (side * 10.60, 0.85), zf, zc, thick=0.16)
            add_wall_seg(bm_wood_wall, (side * 10.60, 0.85), (side * 10.60, 6.80), zf, zc, thick=0.16)

    # 6. Built-In 2F East Loft Kitchen Counter (`KITCHEN_CENTER = (13.35, -0.35, F2)`, yaw=-90 deg)
    kf_rot = Matrix.Rotation(math.radians(KITCHEN_YAW_DEG), 3, "Z")
    def kpt(lx, ly, lz):
        return KITCHEN_CENTER + kf_rot @ Vector((lx, ly, lz))

    cab_ring = [kpt(lx, ly, 0.02) for lx, ly in ((-1.45, -0.40), (1.45, -0.40), (1.45, 0.40), (-1.45, 0.40))]
    sj.prism(bm_wood_wall, cab_ring, Z_AXIS * (KITCHEN_H - 0.07))
    top_ring = [kpt(lx, ly, KITCHEN_H - 0.05) for lx, ly in ((-1.52, -0.45), (1.52, -0.45), (1.52, 0.45), (-1.52, 0.45))]
    sj.prism(bm_kitchen_stone, top_ring, Z_AXIS * 0.05)
    # Recessed brushed-steel sink & induction cooktop accent
    sink_r = [kpt(lx, ly, KITCHEN_H - 0.002) for lx, ly in ((-0.85, -0.22), (-0.28, -0.22), (-0.28, 0.22), (-0.85, 0.22))]
    sj.prism(bm_core_steel, sink_r, Z_AXIS * 0.012)
    cook_r = [kpt(lx, ly, KITCHEN_H - 0.001) for lx, ly in ((0.25, -0.24), (0.98, -0.24), (0.98, 0.24), (0.25, 0.24))]
    sj.prism(bm_kitchen_frame, cook_r, Z_AXIS * 0.010)

    # 7. Smooth 1:1 Helical Open-Riser Oak, Steel & Glass Staircase (East Tower: 1F -> 2F, 21 risers = 0.1581 m!)
    z0, z1 = FLOOR_Z[0], FLOOR_Z[1]
    # Central brushed-steel newel column
    newel = [STAIR_WELL + polar(k * 24.0) * (STAIR_R_IN - 0.02) + Z_AXIS * (z0 - 0.02) for k in range(15)]
    sj.prism(bm_st_steel, newel, Z_AXIS * (z1 - z0 + STAIR_HANDRAIL_H + 0.10))

    for k in range(1, STAIR_RISERS + 1):
        t0 = (k - 1) / float(STAIR_RISERS)
        t1 = k / float(STAIR_RISERS)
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

    # Continuous helical outer steel stringer + 1.02 m oak handrail + glass guard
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

    # Curved 1.02 m stairwell landing guardrail on 2F East around the closed well rim (-45 .. +215 deg)
    guard_angs = np.linspace(STAIR_END_DEG, STAIR_START_DEG, 24)
    shoe_s, top_s = [], []
    gb, gt = [], []
    for a in guard_angs:
        d = polar(a)
        p = STAIR_WELL + d * (STAIR_R_WELL + 0.02)
        shoe_s.append([p + d * dn + Z_AXIS * (z1 + dz) for dn, dz in ((-0.03, -0.01), (0.03, -0.01), (0.03, 0.07), (-0.03, 0.07))])
        top_s.append([p + d * dn + Z_AXIS * (z1 + STAIR_HANDRAIL_H + dz) for dn, dz in ((-0.03, -0.022), (0.03, -0.022), (0.03, 0.024), (-0.03, 0.024))])
        gb.append(bm_st_glass.verts.new(p + Z_AXIS * (z1 + 0.06)))
        gt.append(bm_st_glass.verts.new(p + Z_AXIS * (z1 + STAIR_HANDRAIL_H - 0.02)))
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

    # 8. Soft full-height wave-fold sheer linen curtains neatly tucked beside 1F & 2F jambs!
    for side in (-1, 1):
        for lvl_idx in (0, 1):
            zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
            for a_e in (-121.0, -49.0):
                a_deg = a_e if side > 0 else (180.0 - a_e)
                th = math.radians(a_deg)
                p_base = tower_glass_pt(side, th, z=0.0, dr=-0.16)
                n_out = tower_normal_xy(th, TOWER_RX_GLASS, TOWER_RY_GLASS)
                tang = Z_AXIS.cross(n_out).normalized()
                nu, nz = 10, 5
                grid = []
                for iz in range(nz):
                    zv = zf + 0.02 + (iz / float(nz - 1)) * (zc - zf - 0.08)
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

    for bm in (bm_ceil_led, bm_wood_wall, bm_plaster_wall, bm_core_steel,
               bm_kitchen_stone, bm_kitchen_frame, bm_st_oak, bm_st_steel, bm_curt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for bm in (bm_floor_l1, bm_floor_l2, bm_floors_upper):
        bm.normal_update()
        for f in bm.faces:
            if f.normal.z < 0 and abs(f.normal.z) > 0.5:
                f.normal_flip()
    for bm in (bm_ceilings, bm_ceil_oak):
        bm.normal_update()
        for f in bm.faces:
            if f.normal.z > 0:
                f.normal_flip()

    return [
        hst.link_mesh("interior_floor_l1", bm_floor_l1, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_floor_l2", bm_floor_l2, mats["oak"], smooth=False, uv_scale=0.45),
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
# Stage 7: Walkable Collision (`1F` + Arch + `2F` + `2F` Skybridge + Balconies)
#          & `walk_spec.json` (OMITS `"instances"`, `"prepend_access": true`)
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

    # Walkable horizontal surfaces: ground plaza/underpass/steps, 1F lobbies, 2F lofts + 2F skybridge!
    for name in ("entry_steps_plinth", "interior_floor_l1", "interior_floor_l2"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    # Walkable 2F curved balcony decks on BOTH towers (strictly below 3F so upper decks stay lean!)
    balc_o = bpy.data.objects.get("balcony_timber_decks")
    if balc_o:
        add_mesh_tris(balc_o, walk_tris, nz_min=0.75, z_max_keep=FLOOR_Z[1] + 0.50)

    # Smooth continuous helical stair collision ramp (East tower: 1F -> 2F, 21 risers = 0.1581 m!)
    def add_strip(rows):
        for (a, b), (c, d) in zip(rows, rows[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                walk_tris.append([[round(v, 3) for v in p] for p in tri])

    rows = []
    for k in range(2 * STAIR_RISERS + 1):
        t = (k * 0.5) / float(STAIR_RISERS)
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_Z[0] + (FLOOR_Z[1] - FLOOR_Z[0]) * t
        rows.append([STAIR_WELL + polar(a) * r + Z_AXIS * z for r in (STAIR_R_IN + 0.02, STAIR_R_OUT + 0.03)])
    add_strip(rows)
    fan_rows = [[STAIR_WELL + polar(a) * r + Z_AXIS * FLOOR_Z[1] for r in (STAIR_R_IN + 0.02, STAIR_R_WELL + 0.06)]
                for a in np.linspace(-145.0, STAIR_END_DEG, 12)]
    add_strip(fan_rows)

    # Vertical blocking walls on walkable storeys 1F & 2F + 2F skybridge (Z <= CEIL_Z[1] + 0.30)
    for name in (
        "architectural_glass", "staircase_glass", "stone_ground_piers",
        "cedar_fluted_piers", "cedar_pier_backings", "interior_wood_walls",
        "interior_plaster_walls", "kitchen_counter_stone", "balcony_planter_curbs",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_keep=CEIL_Z[1] + 0.30)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Exact sliding balcony door midpoints on East (+1) & West (-1) towers (theta = -90 deg -> dead south!)
    th_sd = math.radians(-90.0)
    p_sd_e = tower_glass_pt(+1, th_sd, z=0.0)
    p_sd_w = tower_glass_pt(-1, th_sd, z=0.0)
    r_walk = 0.5 * (STAIR_R_IN + STAIR_R_OUT)

    # Route 1: Front approach -> East 1F `main_entry` -> Helical Stair -> East 2F Loft ->
    #          WALK ACROSS 2F GLAZED SKYBRIDGE -> West 2F Loft -> `west_balcony_slide` -> West 2F Balcony!
    route_skybridge = [
        [LOBBY_DOOR_X, -9.60, Z_STEP_0],
        [LOBBY_DOOR_X, -9.00, Z_STEP_1],
        [LOBBY_DOOR_X, -8.30, Z_APRON],
        [LOBBY_DOOR_X, LOBBY_FRONT_Y, FLOOR_Z[0]],     # straight through opened `main_entry`
        [LOBBY_DOOR_X, -5.80, FLOOR_Z[0]],
        [ 9.65, -2.50, FLOOR_Z[0]],
        [ 9.85,  0.40, FLOOR_Z[0]],
        [10.40,  1.95, FLOOR_Z[0]],            # approach open south mouth of helical stair cleanly
    ]
    for k in range(42):
        t = k / 41.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_Z[0] + (FLOOR_Z[1] - FLOOR_Z[0]) * t
        p = STAIR_WELL + polar(a) * r_walk
        route_skybridge.append([round(p.x, 3), round(p.y, 3), round(z, 3)])
    for a_deg, r_l in ((-70.0, 0.85), (-90.0, 1.95)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_skybridge.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[1]])
    route_skybridge.extend([
        [10.20,  0.20, FLOOR_Z[1]],
        [ 7.60, -0.75, FLOOR_Z[1]],
        [ 4.70, -0.75, FLOOR_Z[1]],            # enter 2F Glazed Skybridge (east mouth)!
        [ 2.20, -0.75, FLOOR_Z[1]],
        [ 0.00, -0.75, FLOOR_Z[1]],            # dead center of 2F Glazed Skybridge!
        [-2.20, -0.75, FLOOR_Z[1]],
        [-4.70, -0.75, FLOOR_Z[1]],            # exit 2F Glazed Skybridge into West 2F Loft!
        [-7.20, -1.20, FLOOR_Z[1]],
        [-9.20, -4.20, FLOOR_Z[1]],
        [round(p_sd_w.x, 3), round(p_sd_w.y + 1.15, 3), FLOOR_Z[1]],
        [round(p_sd_w.x, 3), round(p_sd_w.y, 3), FLOOR_Z[1]],         # through `west_balcony_slide`!
        [round(p_sd_w.x, 3), round(p_sd_w.y - 0.92, 3), FLOOR_Z[1]],  # standing on West 2F balcony!
    ])

    # Route 2: Front approach -> East 1F `main_entry` -> Helical Stair -> East 2F Loft ->
    #          `east_balcony_slide` -> East 2F Balcony!
    route_east_balcony = list(route_skybridge[:route_skybridge.index([7.60, -0.75, FLOOR_Z[1]])])
    route_east_balcony.extend([
        [ 9.60, -2.50, FLOOR_Z[1]],
        [round(p_sd_e.x, 3), round(p_sd_e.y + 1.15, 3), FLOOR_Z[1]],
        [round(p_sd_e.x, 3), round(p_sd_e.y, 3), FLOOR_Z[1]],         # through `east_balcony_slide`!
        [round(p_sd_e.x, 3), round(p_sd_e.y - 0.92, 3), FLOOR_Z[1]],  # standing on East 2F balcony!
    ])

    # Route 3: Front arrival -> Promenade to Central Pedestrian Underpass -> Through Arch ->
    #          Return & enter 1F West Lobby (`west_lobby_entry`)!
    route_arch_and_west = [
        [LOBBY_DOOR_X, -9.60, Z_STEP_0],
        [ 5.20, -9.55, Z_STEP_0],
        [ 0.00, -9.55, Z_STEP_0],              # front plaza centered on central pedestrian arch
        [ 0.00, -5.00, Z_STEP_0],
        [ 0.00,  0.00, Z_STEP_0],              # center of central arched pedestrian underpass!
        [ 0.00,  5.00, Z_STEP_0],
        [ 0.00,  9.20, Z_STEP_0],              # rear garden side of central underpass
        [ 0.00,  5.00, Z_STEP_0],
        [ 0.00,  0.00, Z_STEP_0],
        [ 0.00, -5.00, Z_STEP_0],
        [ 0.00, -9.55, Z_STEP_0],
        [-5.20, -9.55, Z_STEP_0],
        [-LOBBY_DOOR_X, -9.55, Z_STEP_0],
        [-LOBBY_DOOR_X, -8.95, Z_STEP_1],
        [-LOBBY_DOOR_X, -8.30, Z_APRON],
        [-LOBBY_DOOR_X, LOBBY_FRONT_Y, FLOOR_Z[0]],    # straight through opened `west_lobby_entry`!
        [-LOBBY_DOOR_X, -5.80, FLOOR_Z[0]],    # inside West 1F Ground Lounge!
    ]

    # NOTE: Strictly OMIT `"instances"` so check_batch_walk.py selects 3 front-accessible city placements automatically!
    walk_spec = {
        "id": "ribbon_twin_loft",
        "routes": [
            {"name": "east_to_2f_skybridge_to_west_balcony", "prepend_access": True, "points": route_skybridge},
            {"name": "east_to_2f_east_balcony", "prepend_access": True, "points": route_east_balcony},
            {"name": "central_arch_and_west_lobby", "prepend_access": True, "points": route_arch_and_west},
        ],
        "door_checks": [
            {"name": "main_entry", "from": [LOBBY_DOOR_X, -8.35, Z_APRON], "to": [LOBBY_DOOR_X, -6.55, FLOOR_Z[0]]},
            {"name": "west_lobby_entry", "from": [-LOBBY_DOOR_X, -8.35, Z_APRON], "to": [-LOBBY_DOOR_X, -6.55, FLOOR_Z[0]]},
            {"name": "east_balcony_slide",
             "from": [round(p_sd_e.x, 3), round(p_sd_e.y + 1.15, 3), FLOOR_Z[1]],
             "to": [round(p_sd_e.x, 3), round(p_sd_e.y - 0.92, 3), FLOOR_Z[1]]},
            {"name": "west_balcony_slide",
             "from": [round(p_sd_w.x, 3), round(p_sd_w.y + 1.15, 3), FLOOR_Z[1]],
             "to": [round(p_sd_w.x, 3), round(p_sd_w.y - 0.92, 3), FLOOR_Z[1]]},
        ],
        "barriers": [
            {"name": "east_lobby_glazing", "from": [6.00, -8.45, Z_APRON], "to": [6.00, -6.65, Z_APRON]},
            {"name": "west_lobby_glazing", "from": [-6.00, -8.45, Z_APRON], "to": [-6.00, -6.65, Z_APRON]},
            {"name": "underpass_east_pier", "from": [2.20, -4.00, Z_STEP_0], "to": [4.90, -4.00, Z_STEP_0]},
            {"name": "skybridge_2f_south_glass", "from": [0.00, -1.00, FLOOR_Z[1]], "to": [0.00, -3.20, FLOOR_Z[1]]},
            {"name": "skybridge_2f_north_glass", "from": [0.00,  1.00, FLOOR_Z[1]], "to": [0.00,  3.20, FLOOR_Z[1]]},
            {"name": "east_2f_balcony_railing",
             "from": [round(p_sd_e.x, 3), round(p_sd_e.y - 0.92, 3), FLOOR_Z[1]],
             "to": [round(p_sd_e.x, 3), round(p_sd_e.y - 2.45, 3), FLOOR_Z[1]]},
            {"name": "west_2f_balcony_railing",
             "from": [round(p_sd_w.x, 3), round(p_sd_w.y - 0.92, 3), FLOOR_Z[1]],
             "to": [round(p_sd_w.x, 3), round(p_sd_w.y - 2.45, 3), FLOOR_Z[1]]},
            {"name": "stairwell_2f_guard", "from": [12.90, 3.35, FLOOR_Z[1]], "to": [10.85, 3.35, FLOOR_Z[1]]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 8: Overlap-Free 1024x1024 UV1 Packing & 3-Pass Cycles OPTIX GI Bake
# ---------------------------------------------------------------------------
def bake_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 128):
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
        ("CONVEX", 0.0026), ("CONCAVE", 0.0026),
        ("AABB", 0.0032), ("AABB", 0.0040),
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

    with gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-twin-loft"):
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
        scene.cycles.use_denoising = False  # Bilateral denoise_and_dilate runs in NumPy; avoids OIDN RAM spike!
        scene.render.use_simplify = True
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = "512"
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=110.0)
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

        print("BAKE 1/3: Cycles Short-Range Architectural AO (2.8m)...", flush=True)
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

        print("BAKE 3/3: Cycles Warm 6-Storey Twin-Tower + 3-Skybridge + Arch GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.60

        bake_lights = []
        for lvl_idx in range(6):
            z_l = FLOOR_Z[lvl_idx] + 2.38
            pts_l = [(-10.1, -3.5, 480.0), (-10.1, 3.5, 420.0), (10.1, -3.5, 480.0), (10.1, 3.5, 420.0)]
            if lvl_idx in SKYBRIDGE_LEVELS:
                pts_l.append((0.0, 0.0, 440.0))
            if lvl_idx == 0:
                pts_l.extend([(0.0, -4.0, 260.0), (0.0, 4.0, 260.0), (-3.95, -8.7, 160.0), (3.95, -8.7, 160.0)])
            for pi, (lx, ly, energy) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_BL_L{lvl_idx + 1}_{pi}", "POINT")
                ld.energy = energy
                ld.color = (1.0, 0.72, 0.38)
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
    print(f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})",
          flush=True)
    return lm_path


def measure_human_scale():
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = []
    for name in ("ribbon_roof_domes", "ribbon_ivory_exoskeleton", "timber_soffits",
                 "interior_ceilings", "ceiling_oak_medallions", "ceiling_led_halos",
                 "interior_floor_l2", "interior_floors_upper"):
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

    clears = {
        "underpass_arch": measure_clear([(0.0, -4.0), (0.0, 0.0), (0.0, 4.0)], Z_STEP_0),
        "1f_east_lobby": measure_clear([(9.6, -4.0), (10.5, 0.0)], FLOOR_Z[0]),
        "1f_west_lobby": measure_clear([(-9.6, -4.0), (-10.5, 0.0)], FLOOR_Z[0]),
        "2f_east_loft": measure_clear([(9.8, -3.5), (8.0, -0.75)], FLOOR_Z[1]),
        "2f_skybridge": measure_clear([(-2.0, -0.75), (0.0, -0.75), (2.0, -0.75)], FLOOR_Z[1]),
        "2f_west_loft": measure_clear([(-9.8, -3.5), (-8.0, -0.75)], FLOOR_Z[1]),
        "4f_skybridge": measure_clear([(0.0, 0.0)], FLOOR_Z[3]),
        "6f_skybridge": measure_clear([(0.0, 0.0)], FLOOR_Z[5]),
    }

    skirt = bpy.data.objects.get("foundation_plinth")
    skirt_z_min = round(min(v.co.z for v in skirt.data.vertices), 4) if skirt else None
    report = {
        "ceilings_clear_m": clears,
        "storey_floors_z": {f"l{i + 1}": FLOOR_Z[i] for i in range(6)},
        "floor_to_floor_m": {
            "1f": round(FLOOR_Z[1] - FLOOR_Z[0], 4),
            "2f_to_6f": round(FLOOR_Z[2] - FLOOR_Z[1], 4),
        },
        "stair_riser_m": round((FLOOR_Z[1] - FLOOR_Z[0]) / STAIR_RISERS, 4),
        "stair_treads": STAIR_RISERS,
        "threshold_risers_m": {
            "ground_to_step0": round(Z_STEP_0, 4),
            "step0_to_step1": round(Z_STEP_1 - Z_STEP_0, 4),
            "step1_to_apron": round(Z_APRON - Z_STEP_1, 4),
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
    mats = build_twin_loft_materials(a.scans)

    roof_shell, finish_report = build_twin_roof_domes(mats)
    pv_objs, laminate = build_pv_laminates(roof_shell, mats)
    exo_obj = build_ivory_exoskeleton(mats)
    ext_objs, door_records, planter_beds = build_exterior_envelope_and_doors(mats, a.out)
    plinth_objs = build_plinth_and_foundation(mats)
    int_objs = build_interior_millwork(mats)

    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    print(f"WROTE {doors_path}: {len(door_records)} interactive CITYDOR1 doors", flush=True)

    # CRITICAL ORDERING for check_batch_lods.py:
    # Support shell (`ribbon_roof_domes`, SOLE ceramic user!) FIRST, immediately followed by PV arrays & frames!
    all_objs = [roof_shell, *pv_objs, exo_obj, *ext_objs, *plinth_objs, *int_objs]

    # Verify SOLE `ceramic` user invariant immediately!
    ceramic_users = [
        o.name for o in all_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    if ceramic_users != [roof_shell.name]:
        raise RuntimeError(f"SOLE ceramic material user invariant violated: {ceramic_users}")

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_twin_loft"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f"RIBBON-TWIN-LOFT: {len(all_objs)} parts, {total_tris} tris, "
          f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
          f"(size={np.round(hi - lo, 3).tolist()})", flush=True)
    if total_tris > 56000:
        raise ValueError(f"Architecture exceeds <=56,000 LOD0 budget ({total_tris} tris)")

    # Verify strict glazing planarity on `architectural_glass` (max_warp_mm < 0.5 mm)
    g_obj = bpy.data.objects.get("architectural_glass")
    g_quads, g_max_warp_mm = 0, 0.0
    if g_obj:
        gm = g_obj.data
        for poly in gm.polygons:
            if len(poly.vertices) == 4:
                g_quads += 1
                qpts = [gm.vertices[vi].co for vi in poly.vertices]
                qn = (qpts[1] - qpts[0]).cross(qpts[2] - qpts[0])
                if qn.length > 1e-8:
                    qn.normalize()
                    g_max_warp_mm = max(g_max_warp_mm, abs((qpts[3] - qpts[0]).dot(qn)) * 1000.0)
    glazing_planarity = {"quads": g_quads, "max_warp_mm": round(g_max_warp_mm, 4)}
    print(f"GLAZING PLANARITY: {glazing_planarity}", flush=True)
    if g_quads == 0 or g_max_warp_mm >= 0.5:
        raise ValueError(f"Non-planar glazing detected: {glazing_planarity}")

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
        "id": "ribbon_twin_loft",
        "kind": "ribbon_habitat",
        "floors": 6,
        "backend": "Class-A 6-storey twin sculpted oval ribbon loft towers + 3 glazed skybridges + twin PV domes + 1:1 walkable interior + CC0 prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [PRIMARY_ENTRY],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": 2, "handle": len(door_records)},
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
        "glazing_planarity": glazing_planarity,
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
            "roof_laminate.py": hst.sha256_file(Path(roof_laminate.__file__)),
            "surface_contacts.py": hst.sha256_file(Path(surface_contacts.__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (a.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(f"DONE -> {a.out / 'master.glb'} (sha={source['master_sha256'][:12]})", flush=True)


if __name__ == "__main__":
    main()
