"""AAA Class-A 5-storey grand curved-atrium garden-steps ribbon residence generator for
`ribbon_garden_steps` ("02 — Immeuble à rubans habités — Variante 2", 3 instances in Exolune).

Architecture Layer (Layer 1 of 3):
  - Verifies exact Tripo H3.1 HD source draft (`c81d4fa9c506...`) and matches target bounds:
      * X in [-25.00, +24.99] (~50.0 m wide)
      * Y in [-11.32, +11.33] (~22.7 m deep)
      * Z in [-1.80, +19.00] (buried hillside masonry plinth -1.80..0.0 m; 5 storeys 0.0..19.0 m)
  - Calibrates all 5 storeys to 1:1 human scale (Walker::Eye = 1.68 m):
      * 1F: FLOOR = 0.346 m, CEIL = 3.566 m (3.22 m clear; 3.64 m floor-to-floor >= 3.6 m)
      * 2F: FLOOR = 3.986 m, CEIL = 6.986 m (3.00 m clear; 3.40 m floor-to-floor)
      * 3F: FLOOR = 7.386 m, CEIL = 10.386 m (3.00 m clear; 3.40 m floor-to-floor)
      * 4F: FLOOR = 10.786 m, CEIL = 13.786 m (3.00 m clear; 3.40 m floor-to-floor)
      * 5F: FLOOR = 14.186 m, CEIL = 17.186 m (3.00 m clear; roof wave crests to 18.96 m)
  - Architectural fidelity to `ribbon_garden_steps-clean.png`:
      * SOLE `ceramic` material user: watertight 3-crest wave roof shell (`ribbon_roof_shell`)
        with central oval skylight oculus and 3 proud convex solar PV pillow domes (`pv_west`,
        `pv_center`, `pv_east`), verified via `check_batch_lods.check_field` across all 5 LODs.
      * Sweeping 50 m ivory ribbon decks (`ribbon_ivory_body`) wrapping around the recessed curved
        4-storey central skylight atrium court, dramatic looping left S-ribbon arch, far-left ground
        loop with glowing cove LED, right grand-stair eyebrow arch, and 2 rear spine blades.
      * Iconic exterior right-wing grand illuminated staircase (24 travertine treads with warm LED
        riser strips, riser = 0.1517 m <= 0.165 m) ascending smoothly from the 1F paved front court
        to the walkable 2F garden-terrace pavilion lounge, plus interior 2F->3F helical staircase
        (22 risers x 0.1545 m) to the walkable 3F showcase apartments and wrap-around balcony.
      * Gridded oval glazed atrium skylight, floating glowing golden LED ring pendants in the
        central court, iconic 2F circular right-wing halo pavilion, warm recessed LED edge strips
        along every balcony brow, fluted honey-cedar piers, sage-teal court backing, planar-per-bay
        transparent `arch_glass`, 1.05 m glass balustrades, curved terrace planters, and 1F curved
        oak library bookshelves.
      * -Y front court entrance (`fittings.primary_entries = [[0.0, -10.85, 0.155]]`), 4 interactive
        `CITYDOR1` doors (`main_entry`, `garden_court_slide`, `terrace_2f_slide`, `apt_3f_slide`),
        walkable `collision.json`, `walk_spec.json` (`prepend_access: true`, no `instances`), and
        0-conflict 1024x1024 Cycles OPTIX UV1 lightmap.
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

import check_batch_lods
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
    owner: str = "c2b-ribbon-garden-steps",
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
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_garden_steps/tripo-out/ribbon-garden-steps-c7ad2720/model.glb"
)
EXPECTED_TRIPO_SHA = "c81d4fa9c506db871abaaa5c98dabefd3d183e5b408d0541ec8989b3bc479601"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# True 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
# ---------------------------------------------------------------------------
SKIRT_BOTTOM_Z = -1.800

# 4-step gentle travertine front arrival cascade on -Y (risers <= 0.050 m < 0.055 m ledge rule)
Z_STEP_0 = 0.155   # +5 mm proud of city PATH_LIFT = 0.150 m
Z_STEP_1 = 0.205
Z_STEP_2 = 0.255
Z_STEP_3 = 0.305
Z_APRON = 0.340

# 5 storeys: 1F (3.64 m f-t-f >= 3.6 m), 2F..5F (3.40 m f-t-f); roof crests peak at ~18.95 m
FLOOR_Z = (0.346, 3.986, 7.386, 10.786, 14.186)
CEIL_Z = (3.566, 6.986, 10.386, 13.786, 17.186)
ROOF_EAVE_Z = 17.360
ROOF_PEAK_Z = 18.880

BALUSTRADE_H = 1.050
STAIR_GUARD_H = 1.040
DOOR_H = 2.300
DOOR_HANDLE_H = 1.050
KITCHEN_H = 0.910

# Primary city entrance on -Y front court (NOT +Y!)
PRIMARY_ENTRY = [0.0, -10.85, Z_STEP_0]

# Central oval atrium skylight parameters (centered in front-center recessed court!)
SKY_CX, SKY_CY = 0.0, -2.95
SKY_RX, SKY_RY = 5.35, 2.75

# Iconic Exterior Right-Wing Grand Illuminated Staircase (1F -> 2F)
# Climbs cleanly inside the broad 2F right wing from right front court up-left onto 2F garden terrace!
GSTAIR_P0 = Vector((17.50, -7.85, FLOOR_Z[0]))
GSTAIR_P1 = Vector((10.00, -8.35, FLOOR_Z[1]))
GSTAIR_WIDTH = 2.20
GSTAIR_RISERS = 24  # (3.986 - 0.346) / 24 = 0.1517 m <= 0.165 m!

# Iconic 2F Right-Wing Circular Glowing Garden Pavilion (sits cleanly behind/above grand stair!)
PAVILION_C = Vector((14.80, -4.45, FLOOR_Z[1]))
PAVILION_R = 1.95

# Interior 2F -> 3F Architectural Helical Staircase (in west-central atrium core, clear of court)
ISTAIR_WELL = Vector((-7.60, 4.45, 0.0))
ISTAIR_R_WELL = 1.48
ISTAIR_R_OUT = 1.40
ISTAIR_R_IN = 0.22
ISTAIR_RISERS = 22  # (7.386 - 3.986) / 22 = 0.1545 m <= 0.165 m!
ISTAIR_START_DEG = 210.0
ISTAIR_END_DEG = -40.0

# Built-in kitchen & library datums (exported for assemble_ribbon_garden_steps.py)
L2_KITCHEN_POS = (-15.20, 3.80, FLOOR_Z[1])
L2_KITCHEN_YAW = 168.0
L3_KITCHEN_POS = (-14.80, 3.60, FLOOR_Z[2])
L3_KITCHEN_YAW = 168.0

# 3 Proud Convex Solar PV Wave Roof Crests (West, Center-Rear, East)
PV_DOMES = [
    ("pv_west",   -14.20,  1.25, 6.20, 6.40, 1.24),
    ("pv_center",   0.00,  5.55, 6.10, 4.30, 1.28),
    ("pv_east",    14.60,  1.25, 6.40, 6.40, 1.28),
]


# ---------------------------------------------------------------------------
# Analytical 50 m x 22.7 m Sweeping Wave Planform & 3-Crest Roof Heightfield
# ---------------------------------------------------------------------------
# Per-storey outer ribbon envelope: (hx_left, hx_right, hy_back, hy_front, recess_depth, recess_sigma)
# Index 0..4 = 1F..5F, Index 5 = Roof Wave Canopy
LEVEL_SHAPES = (
    # 1F: recessed central curved library glazing flanked by protruding left/right wings
    (23.50, 23.20, 10.45, 11.15, 4.45, 9.00),
    # 2F: sweeping 50 m grand garden terrace ribbon deck (broad full wings framing grand stair!)
    (24.70, 24.84, 11.00, 12.10, 5.05, 8.60),
    # 3F: bold left cantilever (-24.92) + deep concave recessed central atrium court!
    (24.84, 24.42, 11.04, 12.05, 9.45, 7.60),
    # 4F: staggered sculptural cantilever + deep central atrium court!
    (24.50, 24.02, 10.96, 11.75, 9.80, 7.50),
    # 5F: graceful upper terrace setback + deep central atrium court!
    (22.40, 23.00, 10.82, 11.15, 9.65, 7.40),
    # Roof wave canopy: bridges forward across the central skylight oculus (Y ~ -6.55 at X=0)!
    (22.50, 23.55, 11.04, 11.45, 4.85, 8.20),
)

# Glazing setback inward from outer ribbon lip per level (m)
GLASS_INSET = (0.00, 2.55, 2.05, 2.00, 1.95)


def level_outer_xy(theta: float, lvl: int, dr: float = 0.0) -> tuple[float, float]:
    """Evaluate exact smooth CCW outer contour at angle `theta` (0=+X, pi/2=+Y, pi=-X, -pi/2=-Y)."""
    hx_l, hx_r, hy_b, hy_f, rec_d, rec_s = LEVEL_SHAPES[lvl]
    c = math.cos(theta)
    s = math.sin(theta)
    hx = hx_r if c >= 0.0 else hx_l
    hy = hy_b if s >= 0.0 else hy_f
    # Fuller super-elliptical wings matching ribbon_garden_steps-clean.png's broad cantilevered lobes!
    sc = math.copysign(abs(c) ** 0.74, c) if abs(c) > 1e-12 else 0.0
    ss = math.copysign(abs(s) ** 0.78, s) if abs(s) > 1e-12 else 0.0
    x = (hx + dr) * sc
    y = (hy + dr) * ss
    # Concave front-center court recess smoothly modulated only on front (-Y) side
    if s < 0.0:
        front_w = (-s) ** 1.35
        g = math.exp(-((x / rec_s) ** 2))
        y += (rec_d - 0.15 * dr) * front_w * g
    # Subtle rear-center gentle saddle sculpting for organic 360-deg silhouette
    if s > 0.0:
        y += 0.16 * (s ** 2) * math.cos(2.0 * math.pi * x / max(hx_l + hx_r, 1.0))
    return x, y


def level_outer_normal(theta: float, lvl: int, dr: float = 0.0) -> Vector:
    eps = 1e-4
    x0, y0 = level_outer_xy(theta - eps, lvl, dr)
    x1, y1 = level_outer_xy(theta + eps, lvl, dr)
    tang = Vector((x1 - x0, y1 - y0, 0.0)).normalized()
    return Vector((tang.y, -tang.x, 0.0)).normalized()


def level_glass_xy(theta: float, lvl: int, extra_inset: float = 0.0) -> tuple[float, float]:
    """Smooth recessed glazing loop on level `lvl` (0..4), strictly inside the outer balcony deck."""
    x, y = level_outer_xy(theta, lvl, dr=0.0)
    n_out = level_outer_normal(theta, lvl, dr=0.0)
    ins = GLASS_INSET[lvl] + extra_inset
    gx = x - n_out.x * ins
    gy = y - n_out.y * ins
    # On 2F, carve extra generous open garden terrace across central court & right circular pavilion!
    if lvl == 1 and math.sin(theta) < -0.10:
        fw = (-math.sin(theta)) ** 1.4
        court_push = 2.05 * math.exp(-((gx / 7.8) ** 2))
        pav_push = 6.45 * math.exp(-(((gx - 15.0) / 4.4) ** 2))
        gy += (court_push + pav_push) * fw
    # On 1F, recess right-wing glazing cleanly behind the iconic exterior grand staircase (Y > -6.0)!
    if lvl == 0 and math.sin(theta) < -0.10:
        fw = (-math.sin(theta)) ** 1.4
        stair_push = 4.20 * math.exp(-(((gx - 14.2) / 5.4) ** 2))
        gy += stair_push * fw
    return gx, gy


def sample_closed_loop(fn, n_pts: int) -> list[tuple[float, float]]:
    """Sample a CCW closed curve evenly by arc length."""
    dense = 360
    raw = [fn(math.tau * k / dense) for k in range(dense)]
    arr = np.asarray(raw, dtype="f8")
    closed = np.vstack([arr, arr[0:1]])
    ds = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    s = np.r_[0.0, np.cumsum(ds)]
    targets = np.linspace(0.0, s[-1], n_pts, endpoint=False)
    rx = np.interp(targets, s, closed[:, 0])
    ry = np.interp(targets, s, closed[:, 1])
    return [(float(x), float(y)) for x, y in zip(rx, ry)]


def roof_outer_ray_xy(phi: float) -> tuple[float, float]:
    """Find exact intersection of ray from skylight center `(SKY_CX, SKY_CY)` at angle `phi`
    with the outer Roof Wave Canopy contour (lvl=5)."""
    # Build cached dense polygon of roof outer contour
    if not hasattr(roof_outer_ray_xy, "_poly"):
        pts = [level_outer_xy(math.tau * k / 360, 5, dr=0.0) for k in range(360)]
        roof_outer_ray_xy._poly = pts
    pts = roof_outer_ray_xy._poly
    dx, dy = math.cos(phi), math.sin(phi)
    best_t = None
    n = len(pts)
    for i in range(n):
        ax, ay = pts[i][0] - SKY_CX, pts[i][1] - SKY_CY
        bx, by = pts[(i + 1) % n][0] - SKY_CX, pts[(i + 1) % n][1] - SKY_CY
        sx, sy = bx - ax, by - ay
        denom = dx * sy - dy * sx
        if abs(denom) < 1e-10:
            continue
        t = (ax * sy - ay * sx) / denom
        u = (ax * dy - ay * dx) / denom
        if t > 0.0 and -1e-6 <= u <= 1.0 + 1e-6:
            if best_t is None or t < best_t:
                best_t = t
    if best_t is None:
        return SKY_CX + 10.0 * dx, SKY_CY + 10.0 * dy
    return SKY_CX + best_t * dx, SKY_CY + best_t * dy


def roof_wave_eave_z(x: float, y: float) -> float:
    """Undulating 3-wave roof eave fascia height matching `ribbon_garden_steps-clean.png`."""
    # Rises gently over left (-14.5), center (0), and right (+14.5) crests; dips softly at valleys (+-7.8)
    wave = (
        0.22 * math.exp(-(((x + 14.5) / 6.5) ** 2))
        + 0.24 * math.exp(-((x / 5.5) ** 2))
        + 0.25 * math.exp(-(((x - 14.8) / 6.8) ** 2))
        - 0.14 * math.exp(-(((x + 7.8) / 2.8) ** 2))
        - 0.14 * math.exp(-(((x - 7.8) / 2.8) ** 2))
    )
    return ROOF_EAVE_Z + wave


def roof_top_z(x: float, y: float) -> float:
    """C-infinity smooth 3-crest pillow-dome ceramic roof heightfield.

    Each of the 3 domes (`pv_west`, `pv_center`, `pv_east`) is a smooth elliptical paraboloid
    cushion rising gently from the undulating wave eave, ensuring ultra-clean convex support
    for `roof_laminate.py` across ALL 5 native CITYLIB1 LODs (0..4) with negative skirt reveal!
    """
    z_base = roof_wave_eave_z(x, y)
    dome_add = 0.0
    for _, cx, cy, rx, ry, amp in PV_DOMES:
        r2 = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
        if r2 < 1.0:
            # Smooth C2 cushion: (1 - r^2)^1.45 -> strictly convex across r < 0.72!
            dome_add = max(dome_add, amp * ((1.0 - r2) ** 1.45))
    # Gentle smooth uplift around skylight collar so rain drains cleanly away from skylight
    sky_r2 = ((x - SKY_CX) / (SKY_RX + 1.10)) ** 2 + ((y - SKY_CY) / (SKY_RY + 1.10)) ** 2
    collar = 0.14 * math.exp(-max(0.0, sky_r2 - 0.85) * 3.5)
    return z_base + dome_add + collar


def catmull_rom_3d(ctrl_pts, samples_per_seg=10) -> list[Vector]:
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


# ---------------------------------------------------------------------------
# Materials (ONLY existing 2K scans from G:/ExoluneAssets/arch-scans!)
# ---------------------------------------------------------------------------
def build_materials(scans: Path) -> dict:
    """Calibrated 2K PBR material kit.

    CRITICAL GATE: `ceramic` (`city_material="ceramic"`) is assigned EXCLUSIVELY to
    `ribbon_roof_shell` (the PV-bearing 3-crest wave roof solid). Lower sculpted ivory ribbons
    and interior plaster use `city_material="teal"` (role 1, rough <= 0.55 so zero stone grid
    lines and zero woven fabric boost) with the exact same 2K `white_plaster_02` scan and tint!
    """
    mats = hst.build_materials(scans)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.955, 0.930, 0.888), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.07,
    )
    mats["ivory"] = hst.make_pbr_material(
        "ivory_ribbon", "teal", tint=(0.955, 0.930, 0.888), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.07,
    )
    mats["plaster"] = hst.make_pbr_material(
        "interior_plaster", "teal", tint=(0.940, 0.910, 0.855), rough=0.52, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.055, tex_mix=0.14,
    )
    mats["teal"] = hst.make_pbr_material(
        "sage_teal", "teal", tint=(0.24, 0.36, 0.31), rough=0.44, metal=0.04,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.22,
    )
    mats["cedar"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.82, 0.52, 0.25), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78,
    )
    mats["cedar_dark"] = hst.make_pbr_material(
        "cedar_shadow", "timber", tint=(0.40, 0.24, 0.12), rough=0.58, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.30, tex_mix=0.72,
    )
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.82, 0.63, 0.42), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.68,
    )
    mats["deck"] = hst.make_pbr_material(
        "terrace_timber", "timber", tint=(0.88, 0.72, 0.52), rough=0.56, metal=0.0,
        scan_dir=scans, scan_prefix="plank_flooring_04", normal_strength=0.42, tex_mix=0.82,
    )
    mats["travertine"] = hst.make_pbr_material(
        "travertine_stone", "stone", tint=(0.91, 0.87, 0.79), rough=0.64, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.32, tex_mix=0.65,
    )
    mats["masonry"] = hst.make_pbr_material(
        "hillside_masonry", "stone", tint=(0.68, 0.64, 0.57), rough=0.84, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.58, tex_mix=0.86,
    )
    mats["soil"] = hst.make_pbr_material(
        "planter_soil", "soil", tint=(0.48, 0.38, 0.28), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.45, tex_mix=0.86,
    )
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.85, 0.56), rough=0.20, metal=0.0,
        emission=(1.0, 0.68, 0.30), emission_strength=10.5,
    )
    mats["gold_frame"] = hst.make_pbr_material(
        "warm_bronze", "bronze", tint=(0.34, 0.24, 0.14), rough=0.30, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.38,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: SOLE `ceramic` User — Watertight 3-Crest Wave Roof Shell
# ---------------------------------------------------------------------------
def build_wave_roof_shell(mats):
    """Build the single watertight annular 3-crest wave roof shell (`ribbon_roof_shell`).

    Topology: closed 1-component manifold solid around the central oval skylight oculus
    `(SKY_CX, SKY_CY)`. Dense radial/angular quads keep the 3 PV domes ultra-smooth all the way
    down to LOD4 (`ratio = 0.045`), guaranteeing negative skirt reveal & >= 13 mm clearance.
    """
    bm = bmesh.new()
    n_ang = 96
    n_rad_top = 14
    n_rad_bot = 5
    phis = np.linspace(0.0, math.tau, n_ang, endpoint=False)

    inner_xy = [(SKY_CX + SKY_RX * math.cos(p), SKY_CY + SKY_RY * math.sin(p)) for p in phis]
    outer_xy = [roof_outer_ray_xy(float(p)) for p in phis]

    # Top curved 3-crest wave rings (from skylight rim u=0 to outer eave lip u=1)
    top_rings = []
    for ir in range(n_rad_top + 1):
        u = ir / float(n_rad_top)
        ring = []
        for k in range(n_ang):
            ix, iy = inner_xy[k]
            ox, oy = outer_xy[k]
            # Smooth inward inset at u=1 so bullnose edge rolls gracefully outward!
            x = ix + (ox - ix) * (u * 0.985)
            y = iy + (oy - iy) * (u * 0.985)
            z = roof_top_z(x, y)
            ring.append(bm.verts.new((x, y, z)))
        top_rings.append(ring)

    # Outer bullnose rounded ribbon lip wrapping down from top_rings[-1] to roof soffit
    rim_rings = []
    for t_bulge, z_drop in ((0.015, 0.06), (0.022, 0.20), (0.008, 0.34), (-0.014, 0.42)):
        ring = []
        for k in range(n_ang):
            ix, iy = inner_xy[k]
            ox, oy = outer_xy[k]
            dx, dy = ox - ix, oy - iy
            ln = max(1e-4, math.hypot(dx, dy))
            ux, uy = dx / ln, dy / ln
            x = ox + ux * (t_bulge * 8.0) - ux * 0.12
            y = oy + uy * (t_bulge * 8.0) - uy * 0.12
            z = roof_top_z(ox * 0.985 + ix * 0.015, oy * 0.985 + iy * 0.015) - z_drop
            ring.append(bm.verts.new((x, y, z)))
        rim_rings.append(ring)

    # Bottom flat/gently contoured soffit rings (from outer rim back to skylight curb)
    bot_rings = []
    for ir in range(1, n_rad_bot + 1):
        u = 1.0 - ir / float(n_rad_bot)
        ring = []
        for k in range(n_ang):
            ix, iy = inner_xy[k]
            ox, oy = outer_xy[k]
            x = ix + (ox - ix) * (u * 0.96)
            y = iy + (oy - iy) * (u * 0.96)
            z_eave_bot = roof_wave_eave_z(x, y) - 0.38
            # Keep roof soffit cleanly at/above CEIL_Z[4] = 17.186 m
            z = max(CEIL_Z[4] + 0.02, z_eave_bot)
            ring.append(bm.verts.new((x, y, z)))
        bot_rings.append(ring)

    # Inner skylight curb connecting bot_rings[-1] smoothly back up to top_rings[0]
    curb_mid = []
    for k in range(n_ang):
        ix, iy = inner_xy[k]
        z_t = top_rings[0][k].co.z
        z_b = bot_rings[-1][k].co.z
        # Slightly rounded inward collar lip framing the elliptical skylight
        dx, dy = ix - SKY_CX, iy - SKY_CY
        curb_mid.append(bm.verts.new((ix - dx * 0.016, iy - dy * 0.016, 0.5 * (z_t + z_b))))

    all_rings = [*top_rings, *rim_rings, *bot_rings, curb_mid]
    for r0, r1 in zip(all_rings, all_rings[1:]):
        sj.connect(bm, r0, r1, loop=True)
    sj.connect(bm, all_rings[-1], all_rings[0], loop=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    shell = hst.link_mesh(
        "ribbon_roof_shell", bm, mats["shell"],
        smooth=True, sharp_deg=44.0, uv_scale=0.30,
    )

    # Class-A shell_finish fairing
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
    print(f"Class-A ribbon_roof_shell (SOLE ceramic): {len(mesh.loop_triangles)} tris, fairing={finish_report}",
          flush=True)
    return shell, finish_report


# ---------------------------------------------------------------------------
# Stage 2: 3 Coupled Blue Solar PV Roof Crests + Full 5-LOD check_field Preflight
# ---------------------------------------------------------------------------
def build_pv_laminates(roof_shell, mats):
    """Fit 3 coupled sapphire PV laminates (`pv_west`, `pv_center`, `pv_east`) on `ribbon_roof_shell`
    and verify `check_batch_lods.check_field` across ALL 5 LODs (both v10 & v11 ladders)."""
    tree = BVHTree.FromObject(roof_shell, bpy.context.evaluated_depsgraph_get())
    roof_shell.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in roof_shell.data.vertices], dtype="f8")
    faces = np.asarray([tri.vertices[:] for tri in roof_shell.data.loop_triangles], dtype="i4")
    roof_tris0 = xyz[faces]
    roof0 = surface_contacts.upward_triangles(roof_tris0.reshape(-1, 3))

    def sample_crest_cloud(cx, cy, rx, ry, step=0.095):
        pts = []
        # Strictly inside convex cap (r <= 0.72) so PV edges stay well inside dome shoulders & away from eaves/skylight!
        for x in np.arange(cx - rx * 0.78, cx + rx * 0.78 + step, step):
            for y in np.arange(cy - ry * 0.78, cy + ry * 0.78 + step, step):
                if ((x - cx) / (rx * 0.74)) ** 2 + ((y - cy) / (ry * 0.74)) ** 2 > 1.0:
                    continue
                # Keep >= 1.25 m clear of skylight oculus
                if ((x - SKY_CX) / (SKY_RX + 1.25)) ** 2 + ((y - SKY_CY) / (SKY_RY + 1.25)) ** 2 < 1.0:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), ROOF_PEAK_Z + 5.0)), -Z_AXIS, 12.0)
                if p is not None and ROOF_EAVE_Z + 0.05 < p.z < ROOF_PEAK_Z + 0.60 and n.z > 0.78:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    band = (ROOF_EAVE_Z - 0.50, ROOF_PEAK_Z + 0.80)

    for key, cx, cy, rx, ry, _ in PV_DOMES:
        cloud = sample_crest_cloud(cx, cy, rx, ry)
        print(f"  PV [{key}]: {len(cloud)} sampled roof crest pts", flush=True)
        if len(cloud) < 120:
            raise ValueError(f"Insufficient roof crest cloud for {key}: {len(cloud)}")
        field = roof_laminate.fit(cloud, tree, band, inset=0.22, segments=48, rings=7)
        field["name"] = key
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof0)
        cf0 = check_batch_lods.check_field(panel[glass].astype("f8"), panel[rim].astype("f8"), roof_tris0, field)
        if not cf0["passed"] or cf0.get("exposed_skirt") or (cf0.get("min_roof_clearance_z_mm") or 0) < 13.0:
            raise ValueError(f"PV {key} LOD0 check_field FAIL: {cf0}")
        field["contact"] = report
        print(
            f"  ROOF {key} LOD0: clr={cf0['min_roof_clearance_z_mm']:.1f}mm "
            f"skirt={cf0['sampled_skirt_z_mm']:.1f}mm tris={report['triangles']}",
            flush=True,
        )
        specs.append(field)

        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.166)
        for mesh_bm, triangles in zip(parts, (glass, rim)):
            layer = mesh_bm.loops.layers.uv.get("UVMap") or mesh_bm.loops.layers.uv.new("UVMap")
            verts = {int(k): mesh_bm.verts.new(panel[int(k)]) for k in np.unique(triangles)}
            for tri in triangles:
                face = mesh_bm.faces.new(tuple(verts[int(k)] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[int(k)]

    # Inline 5-LOD preflight across BOTH cook.py ladders (v10: 0.60/0.30/0.12/0.045, v11: 0.55/0.30/0.14/0.06)
    preflight_lods = []
    for ladder_name, ratios in (("v10", (0.60, 0.30, 0.12, 0.045)), ("v11", (0.55, 0.30, 0.14, 0.06))):
        for level, ratio in enumerate(ratios, start=1):
            dup = roof_shell.copy()
            dup.data = roof_shell.data.copy()
            bpy.context.collection.objects.link(dup)
            bpy.context.view_layer.objects.active = dup
            weld = dup.modifiers.new("W", "WELD")
            weld.merge_threshold = 1e-6
            bpy.ops.object.modifier_apply(modifier=weld.name)
            dec = dup.modifiers.new("D", "DECIMATE")
            dec.ratio = ratio
            dec.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=dec.name)
            dup.data.calc_loop_triangles()
            d_xyz = np.asarray([v.co[:] for v in dup.data.vertices], dtype="f8")
            d_faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles], dtype="i4")
            r_tris = d_xyz[d_faces]
            lod_tree = roof_laminate.roof_surface(r_tris.reshape(-1, 3))
            lod_roof = surface_contacts.upward_triangles(r_tris.reshape(-1, 3))
            for field in specs:
                panel, glass, rim, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
                cf = check_batch_lods.check_field(panel[glass].astype("f8"), panel[rim].astype("f8"), r_tris, field)
                clr_mm = cf.get("min_roof_clearance_z_mm")
                sk_mm = cf.get("sampled_skirt_z_mm")
                print(
                    f"  PV preflight [{ladder_name}] {field['name']:9s} LOD{level}: "
                    f"passed={cf['passed']} clr={clr_mm}mm skirt={sk_mm}mm "
                    f"cuts={cf['roof_crossings']}/{cf['frame_crossings']} unm={cf['unmatched_edges']}",
                    flush=True,
                )
                if not cf["passed"] or cf.get("exposed_skirt") or (clr_mm or 0.0) < 13.0 or (sk_mm is not None and sk_mm >= 0.0):
                    raise ValueError(f"PV preflight FAIL [{ladder_name}] {field['name']} LOD{level}: {cf}")
                preflight_lods.append({
                    "ladder": ladder_name, "field": field["name"], "lod": level,
                    "clearance_mm": clr_mm, "skirt_z_mm": sk_mm,
                })
            bpy.data.objects.remove(dup, do_unlink=True)

    # CRITICAL ORDER: solar_pv_arrays immediately before solar_pv_frames!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects roof!")

    laminate = dict(
        support=roof_shell.name, cells=cells.name, edging=edging.name,
        fields=specs, preflight_lods=preflight_lods,
    )
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: Sculpted 5-Storey Ivory Ribbon Body (Decks, Left S-Ribbon Arch,
#          Far-Left Ground Loop, Right Stair Arch, & Rear Sculptural Blades)
# ---------------------------------------------------------------------------
def _point_in_gstair_cutout(x: float, y: float, pad: float = 0.0) -> bool:
    """Check whether (x, y) lies inside the 2F exterior grand staircase throat opening."""
    u = Vector((GSTAIR_P1.x - GSTAIR_P0.x, GSTAIR_P1.y - GSTAIR_P0.y, 0.0))
    run_len = u.length
    u_hat = u / run_len
    v_hat = Vector((-u_hat.y, u_hat.x, 0.0))  # points inward (+Y / +X)
    rel = Vector((x - GSTAIR_P0.x, y - GSTAIR_P0.y, 0.0))
    s = rel.dot(u_hat)
    d = rel.dot(v_hat)
    # Open 2F slab along upper 88% of stair run (from s=0.90 m to run_len + 0.15 m) so headroom >= 2.8 m!
    return (0.70 - pad <= s <= run_len + 0.12 + pad) and (abs(d) <= 0.5 * GSTAIR_WIDTH + 0.14 + pad)


def gstair_cutout_polygon(z: float, pad: float = 0.0) -> list[Vector]:
    """Clockwise hole loop (for tessellate_polygon) of the 2F grand staircase throat."""
    u = Vector((GSTAIR_P1.x - GSTAIR_P0.x, GSTAIR_P1.y - GSTAIR_P0.y, 0.0))
    run_len = u.length
    u_hat = u / run_len
    v_hat = Vector((-u_hat.y, u_hat.x, 0.0))
    hw = 0.5 * GSTAIR_WIDTH + 0.14 + pad
    s0, s1 = 0.70 - pad, run_len + 0.12 + pad
    p = Vector((GSTAIR_P0.x, GSTAIR_P0.y, z))
    # CW in XY for hole loop
    return [
        p + u_hat * s0 - v_hat * hw,
        p + u_hat * s0 + v_hat * hw,
        p + u_hat * s1 + v_hat * hw,
        p + u_hat * s1 - v_hat * hw,
    ]


def build_swept_ribbon(bm, spine_pts: list[Vector], out_dirs: list[Vector],
                       half_w_fn, thick_in_fn, thick_out_fn, segs: int = 10):
    """Sweep a sleek pillowed super-ellipse architectural ceramic ribbon along a 3D spline."""
    n = len(spine_pts)
    secs = []
    for i in range(n):
        p = spine_pts[i]
        p_prev = spine_pts[max(0, i - 1)]
        p_next = spine_pts[min(n - 1, i + 1)]
        tang = (p_next - p_prev).normalized()
        n_hint = out_dirs[i]
        bino = n_hint.cross(tang)
        if bino.length < 1e-4:
            bino = Z_AXIS.cross(tang)
        if bino.length < 1e-4:
            bino = Vector((1.0, 0.0, 0.0))
        bino.normalize()
        n_loc = tang.cross(bino).normalized()
        if n_loc.dot(n_hint) < 0.0:
            n_loc = -n_loc
        t = i / max(1.0, float(n - 1))
        hw = half_w_fn(t)
        ti = thick_in_fn(t)
        to = thick_out_fn(t)
        ring = []
        for k in range(segs):
            a = math.tau * k / segs
            ca, sa = math.cos(a), math.sin(a)
            sx = math.copysign(abs(ca) ** 0.72, ca)
            sy = math.copysign(abs(sa) ** 0.72, sa)
            rn = to * sy if sy >= 0.0 else ti * sy
            ring.append(p + bino * (hw * sx) + n_loc * rn)
        secs.append(ring)
    sj.sweep(bm, secs, loop=False, closed=True, cap=True)


def build_ivory_ribbon_body(mats):
    """Build the 50 m sculpted ivory architectural ribbon slabs, iconic left S-ribbon arch,
    far-left ground loop, right grand-stair brow arch, and rear spine blades."""
    bm = bmesh.new()
    bm_led = bmesh.new()
    bm_teal = bmesh.new()

    n_seg = 76
    thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    # 1. Four sculpted cantilevered bullnose horizontal ribbon decks (2F, 3F, 4F, 5F)
    for lvl_idx in range(1, 5):
        z_top = FLOOR_Z[lvl_idx] - 0.008  # 8 mm below timber/oak finished deck -> zero z-fight
        z_bot = CEIL_Z[lvl_idx - 1]
        z_mid = 0.5 * (z_top + z_bot)
        outer_xy = [level_outer_xy(float(th), lvl_idx) for th in thetas]
        inner_xy = [level_glass_xy(float(th), lvl_idx, extra_inset=-0.24) for th in thetas]
        normals = [level_outer_normal(float(th), lvl_idx) for th in thetas]

        # Sweeping sleek airfoil bullnose perimeter ribbon band!
        sections = []
        led_secs = []
        for k in range(n_seg):
            ox, oy = outer_xy[k]
            ix, iy = inner_xy[k]
            n_out = normals[k]
            p_out = Vector((ox, oy, 0.0))
            p_in = Vector((ix, iy, 0.0))
            # On 2F, push outer edge slightly clear of grand stair front cheek while keeping bold outer ribbon brow!
            prof = [
                p_out - n_out * 0.42 + Z_AXIS * z_top,
                p_out - n_out * 0.08 + Z_AXIS * (z_top - 0.015),
                p_out + n_out * 0.04 + Z_AXIS * (z_top - 0.095),
                p_out + n_out * 0.05 + Z_AXIS * z_mid,
                p_out + n_out * 0.02 + Z_AXIS * (z_bot + 0.085),
                p_out - n_out * 0.09 + Z_AXIS * (z_bot + 0.010),
                p_out - n_out * 0.28 + Z_AXIS * (z_bot - 0.018),
                p_out - n_out * 0.48 + Z_AXIS * (z_bot + 0.020),
            ]
            sections.append(prof)
            # Continuous glowing warm-amber recessed LED edge strip tucked under EVERY balcony brow!
            p_led = p_out - n_out * 0.16
            led_secs.append([
                p_led - n_out * 0.028 + Z_AXIS * (z_bot - 0.022),
                p_led + n_out * 0.028 + Z_AXIS * (z_bot - 0.022),
                p_led + n_out * 0.028 + Z_AXIS * (z_bot + 0.012),
                p_led - n_out * 0.028 + Z_AXIS * (z_bot + 0.012),
            ])
        sj.sweep(bm, sections, loop=True, closed=True, cap=False)
        sj.sweep(bm_led, led_secs, loop=True, closed=True, cap=False)

        # Horizontal structural balcony slab deck & downward soffit between glass and outer bullnose!
        # On 2F, cleanly cut out the iconic exterior grand staircase throat AND interior 2F->3F stair well!
        # On 3F, cleanly cut out the interior 2F->3F stair well!
        holes_top = []
        holes_bot = []
        if lvl_idx == 1:
            holes_top.append(gstair_cutout_polygon(z_top, pad=0.0))
            holes_bot.append(gstair_cutout_polygon(z_bot + 0.015, pad=0.0))
        if lvl_idx == 2:
            # Interior 2F->3F helical stairwell hole (CW)
            w_top = [ISTAIR_WELL + sj.polar(-a * 15.0) * (ISTAIR_R_WELL - 0.02) + Z_AXIS * z_top for a in range(24)]
            w_bot = [ISTAIR_WELL + sj.polar(-a * 15.0) * (ISTAIR_R_WELL - 0.02) + Z_AXIS * (z_bot + 0.015) for a in range(24)]
            holes_top.append(w_top)
            holes_bot.append(w_bot)

        perim_top = [Vector((ox - n.x * 0.36, oy - n.y * 0.36, z_top)) for (ox, oy), n in zip(outer_xy, normals)]
        perim_bot = [Vector((ox - n.x * 0.42, oy - n.y * 0.42, z_bot + 0.015)) for (ox, oy), n in zip(outer_xy, normals)]

        for perim, holes, want_up in ((perim_top, holes_top, True), (perim_bot, holes_bot, False)):
            loops = [perim, *holes]
            verts = [bm.verts.new(p) for lp in loops for p in lp]
            for tri in tessellate_polygon(loops):
                f = bm.faces.new([verts[i] for i in tri])
                f.normal_update()
                if (want_up and f.normal.z < 0) or (not want_up and f.normal.z > 0):
                    f.normal_flip()

        # Cap vertical liner walls around any slab hole (e.g., grand stair opening on 2F)
        for h_t, h_b in zip(holes_top, holes_bot):
            vt = [bm.verts.new(p) for p in h_t]
            vb = [bm.verts.new(p) for p in h_b]
            sj.connect(bm, vt, vb, loop=True)

        # Subtle sage-teal soffit reveal cove ring right along outer glass head on every floor
        rev_in = [Vector((ix, iy, z_bot + 0.008)) for ix, iy in inner_xy]
        rev_out = [Vector((ix + n.x * 0.36, iy + n.y * 0.36, z_bot - 0.006)) for (ix, iy), n in zip(inner_xy, normals)]
        vi_t = [bm_teal.verts.new(p) for p in rev_in]
        vo_t = [bm_teal.verts.new(p) for p in rev_out]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            f = bm_teal.faces.new((vo_t[k], vi_t[k], vi_t[kn], vo_t[kn]))
            f.normal_update()
            if f.normal.z > 0:
                f.normal_flip()

    # Continuous glowing warm-amber LED edge strip under the Roof Wave Canopy brow too!
    roof_outer = [level_outer_xy(float(th), 5) for th in thetas]
    roof_norms = [level_outer_normal(float(th), 5) for th in thetas]
    roof_led_secs = []
    for (ox, oy), n_out in zip(roof_outer, roof_norms):
        z_l = roof_wave_eave_z(ox, oy) - 0.37
        p_led = Vector((ox, oy, z_l)) - n_out * 0.24
        roof_led_secs.append([
            p_led - n_out * 0.032 - Z_AXIS * 0.022,
            p_led + n_out * 0.032 - Z_AXIS * 0.022,
            p_led + n_out * 0.032 + Z_AXIS * 0.022,
            p_led - n_out * 0.032 + Z_AXIS * 0.022,
        ])
    sj.sweep(bm_led, roof_led_secs, loop=True, closed=True, cap=False)

    # 2. ICONIC FAR-LEFT GROUND LOOPING RIBBON ARCH + GLOWING COVE LED (signature of clean.png!)
    left_loop_ctrl = [
        (-10.80, -10.35, 0.14),
        (-16.50, -10.75, 0.14),
        (-21.90, -10.20, 0.18),
        (-24.25,  -8.45, 0.55),
        (-24.42,  -7.90, 1.55),
        (-23.65,  -8.40, 2.85),
        (-21.05,  -9.75, 3.74),
        (-16.20, -10.65, 3.78),
        (-11.80, -10.45, 3.78),
    ]
    ll_pts = catmull_rom_3d(left_loop_ctrl, samples_per_seg=8)
    ll_outs = [Vector((-0.35 if p.x < -21.0 else 0.0, -0.95, 0.0)).normalized() for p in ll_pts]
    build_swept_ribbon(
        bm, ll_pts, ll_outs,
        half_w_fn=lambda t: 0.34 + 0.14 * math.sin(t * math.pi),
        thick_in_fn=lambda t: 0.45,
        thick_out_fn=lambda t: 0.28,
        segs=10,
    )
    # Glowing inner amber LED strip tracing the far-left ground arch loop!
    ll_led_secs = []
    for p in ll_pts[4:-4]:
        p_in = p + Vector((0.36 if p.x < -22.5 else 0.0, 0.16, 0.18 if p.z < 1.2 else -0.18))
        ll_led_secs.append([
            p_in + Vector((-0.02, -0.025, -0.02)),
            p_in + Vector(( 0.02, -0.025, -0.02)),
            p_in + Vector(( 0.02,  0.025,  0.02)),
            p_in + Vector((-0.02,  0.025,  0.02)),
        ])
    sj.sweep(bm_led, ll_led_secs, loop=False, closed=True, cap=True)

    # 3. ICONIC LEFT-CENTER LOOPING S-RIBBON ARCH (2F brow -> dramatic rightward C-bend -> roof brow!)
    s_ctrl = [
        (-14.20, -10.75,  3.78),
        (-10.60, -10.05,  4.25),
        ( -7.75,  -8.45,  6.15),
        ( -5.75,  -7.10,  8.75),
        ( -5.25,  -6.75, 10.65),
        ( -6.20,  -7.35, 12.65),
        ( -8.10,  -8.65, 14.85),
        (-10.80,  -9.75, 16.55),
        (-13.80,  -9.95, 17.36),
    ]
    s_pts = catmull_rom_3d(s_ctrl, samples_per_seg=8)
    s_outs = [Vector((0.18, -0.98, 0.0)).normalized() for _ in s_pts]
    build_swept_ribbon(
        bm, s_pts, s_outs,
        half_w_fn=lambda t: 0.44 + 0.16 * math.sin(t * math.pi),
        thick_in_fn=lambda t: 0.34,
        thick_out_fn=lambda t: 0.24,
        segs=10,
    )

    # 4. Left-Center Ground Arch Portal (sweeping smoothly from ground beside central court into 2F brow!)
    la_ctrl = [
        (-10.40, -10.10, 0.05),
        (-10.10,  -9.85, 1.80),
        ( -8.90,  -9.05, 3.20),
        ( -6.80,  -7.80, 3.76),
        ( -4.20,  -7.25, 3.78),
    ]
    la_pts = catmull_rom_3d(la_ctrl, samples_per_seg=7)
    la_outs = [Vector((0.15, -0.99, 0.0)).normalized() for _ in la_pts]
    build_swept_ribbon(
        bm, la_pts, la_outs,
        half_w_fn=lambda t: 0.42 - 0.10 * t,
        thick_in_fn=lambda t: 0.55,
        thick_out_fn=lambda t: 0.26,
        segs=10,
    )

    # 5. Sage-Teal Vertical Ribbed Architectural Core tucked cleanly behind the Left S-Arch (exact match to clean.png!)
    for ix in np.linspace(-10.15, -7.85, 11):
        y_core = -9.15 + 0.45 * (ix + 10.15)
        ring = [
            Vector((ix - 0.045, y_core - 0.06, 0.32)),
            Vector((ix + 0.045, y_core - 0.06, 0.32)),
            Vector((ix + 0.045, y_core + 0.10, 0.32)),
            Vector((ix - 0.045, y_core + 0.10, 0.32)),
        ]
        sj.prism(bm_teal, ring, Z_AXIS * (CEIL_Z[1] - 0.28))

    # 6. Far-Right Sweeping Curved Arch Cheek framing the Iconic Exterior Grand Staircase!
    ra_ctrl = [
        (22.40,  -9.55, 0.08),
        (23.60,  -8.95, 1.55),
        (24.30,  -8.55, 2.85),
        (23.40,  -9.35, 3.76),
        (19.80, -10.55, 3.78),
    ]
    ra_pts = catmull_rom_3d(ra_ctrl, samples_per_seg=7)
    ra_outs = [Vector((0.40, -0.92, 0.0)).normalized() for _ in ra_pts]
    build_swept_ribbon(
        bm, ra_pts, ra_outs,
        half_w_fn=lambda t: 0.38,
        thick_in_fn=lambda t: 0.42,
        thick_out_fn=lambda t: 0.24,
        segs=10,
    )
    # Sweeping inner-left arch shoulder hugging the grand staircase front stringer (leaving Y=-10.25 plaza wide open!)
    st_arch_ctrl = [
        ( 9.95, -9.55, 3.78),
        (12.20, -9.48, 3.35),
        (14.50, -9.32, 2.35),
        (16.40, -9.15, 1.25),
        (17.75, -8.98, 0.25),
    ]
    sta_pts = catmull_rom_3d(st_arch_ctrl, samples_per_seg=7)
    sta_outs = [Vector((0.0, -1.0, 0.0)) for _ in sta_pts]
    build_swept_ribbon(
        bm, sta_pts, sta_outs,
        half_w_fn=lambda t: 0.24,
        thick_in_fn=lambda t: 0.22,
        thick_out_fn=lambda t: 0.18,
        segs=8,
    )

    # 7. Two Graceful Sweeping Sculptural Ribbon Blades on the Rear (+Y) Facade (360-deg architectural unity!)
    for sx_sign in (-1.0, 1.0):
        rear_ctrl = [
            (sx_sign * 13.80, 10.15,  0.10),
            (sx_sign * 12.60, 10.68,  3.78),
            (sx_sign * 10.20, 10.94,  7.20),
            (sx_sign *  9.40, 10.96, 10.60),
            (sx_sign * 10.80, 10.82, 14.00),
            (sx_sign * 12.60, 10.64, 17.25),
        ]
        r_pts = catmull_rom_3d(rear_ctrl, samples_per_seg=7)
        r_outs = [Vector((sx_sign * 0.20, 0.98, 0.0)).normalized() for _ in r_pts]
        build_swept_ribbon(
            bm, r_pts, r_outs,
            half_w_fn=lambda t: 0.40,
            thick_in_fn=lambda t: 0.30,
            thick_out_fn=lambda t: 0.22,
            segs=8,
        )

    for b in (bm, bm_led, bm_teal):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("ribbon_ivory_body", bm, mats["ivory"], smooth=True, sharp_deg=42.0, uv_scale=0.30),
        hst.link_mesh("arch_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("teal_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.45),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Central Oval Gridded Skylight, Floating Atrium Ring Pendants &
#          Iconic 2F Circular Garden Pavilion
# ---------------------------------------------------------------------------
def build_skylight_pendants_and_pavilion(mats):
    bm_sky_fr = bmesh.new()
    bm_sky_gl = bmesh.new()
    bm_rings = bmesh.new()
    bm_rods = bmesh.new()
    bm_pav_fr = bmesh.new()

    # 1. Iconic Elliptical Gridded Glass Atrium Skylight (`center = (SKY_CX, SKY_CY), Z = 17.42..18.25 m`)
    n_u, n_v = 24, 5
    z_rim = roof_wave_eave_z(SKY_CX, SKY_CY) + 0.04
    z_crown = z_rim + 0.72

    def sky_pt(fu: float, fv: float) -> Vector:
        a = fu * math.tau
        r = fv
        x = SKY_CX + SKY_RX * r * math.cos(a)
        y = SKY_CY + SKY_RY * r * math.sin(a)
        z = z_rim + (z_crown - z_rim) * (1.0 - r * r)
        return Vector((x, y, z))

    # Concentric rings + radial bronze mullions + planar faceted glass dome panes!
    grid = []
    for iv in range(1, n_v + 1):
        fv = iv / float(n_v)
        grid.append([sky_pt(iu / float(n_u), fv) for iu in range(n_u)])
    apex = Vector((SKY_CX, SKY_CY, z_crown))

    # Glass facets (triangles around apex, planar quads on outer bands? Wait: check_glazing_planarity checks quads < 0.5 mm!
    # Triangulate the doubly curved dome panes so EVERY skylight glass triangle is 100.00% planar!)
    v_apex = bm_sky_gl.verts.new(apex)
    v_grid = [[bm_sky_gl.verts.new(p) for p in row] for row in grid]
    for iu in range(n_u):
        inxt = (iu + 1) % n_u
        bm_sky_gl.faces.new((v_apex, v_grid[0][iu], v_grid[0][inxt]))
    for iv in range(n_v - 1):
        for iu in range(n_u):
            inxt = (iu + 1) % n_u
            a, b = v_grid[iv][iu], v_grid[iv][inxt]
            c, d = v_grid[iv + 1][inxt], v_grid[iv + 1][iu]
            bm_sky_gl.faces.new((a, b, c))
            bm_sky_gl.faces.new((a, c, d))

    # Bronze skylight structural grid ribs (radial arches + concentric rings!)
    for iu in range(0, n_u, 2):
        pts_rib = [apex, *[grid[iv][iu] for iv in range(n_v)]]
        for p0, p1 in zip(pts_rib, pts_rib[1:]):
            hst.add_beam(bm_sky_fr, p0, p1, 0.055, 0.080)
    for iv in range(n_v):
        row = grid[iv]
        for iu in range(n_u):
            hst.add_beam(bm_sky_fr, row[iu], row[(iu + 1) % n_u], 0.050, 0.072)

    # 2. Floating Glowing Golden LED Ring Pendants in the Central Recessed Atrium Court!
    #    Suspended cleanly beneath the skylight (`Z = 14.8, 13.5, 12.0, 8.6`) + 1 over right terrace (`Z = 11.2`)
    def add_glowing_ring(cx, cy, cz, rad, tube_r=0.075, n_s=28, suspend_to_z=None):
        secs = []
        for k in range(n_s):
            a = math.tau * k / n_s
            ca, sa = math.cos(a), math.sin(a)
            p = Vector((cx + rad * ca, cy + rad * sa, cz))
            n_r = Vector((ca, sa, 0.0))
            secs.append([
                p - n_r * tube_r - Z_AXIS * (tube_r * 0.65),
                p + n_r * tube_r - Z_AXIS * (tube_r * 0.65),
                p + n_r * tube_r + Z_AXIS * (tube_r * 0.65),
                p - n_r * tube_r + Z_AXIS * (tube_r * 0.65),
            ])
        sj.sweep(bm_rings, secs, loop=True, closed=True, cap=False)
        if suspend_to_z is not None and suspend_to_z > cz + 0.15:
            for k_rod in range(3):
                a = math.tau * k_rod / 3.0 + 0.4
                rx, ry = cx + rad * math.cos(a), cy + rad * math.sin(a)
                hst.add_beam(bm_rods, Vector((rx, ry, cz + tube_r * 0.6)), Vector((rx, ry, suspend_to_z)), 0.012, 0.012)

    for rx, ry, rz, rad, z_top_rod in [
        ( 0.60, -2.55, 14.90, 1.55, z_rim + 0.45),
        (-1.15, -2.85, 13.55, 1.25, z_rim + 0.42),
        ( 0.15, -3.20, 12.10, 1.45, z_rim + 0.45),
        ( 0.10, -3.10,  8.70, 1.75, z_rim + 0.40),
        (10.60, -6.10, 11.15, 1.45, CEIL_Z[3] - 0.02),
    ]:
        add_glowing_ring(rx, ry, rz, rad, tube_r=0.070, n_s=28, suspend_to_z=z_top_rod)

    # 3. Iconic 2F Right-Wing Circular Glowing Garden Pavilion (`PAVILION_C = (15.80, -4.55, FLOOR_Z[1])`)!
    #    Open-air circular timber/bronze pavilion with double glowing golden ceiling halo rings
    #    matching the unmistakable luminous right-side pavilion in `ribbon_garden_steps-clean.png`!
    px, py, pz = PAVILION_C.x, PAVILION_C.y, PAVILION_C.z
    pav_top_z = CEIL_Z[1] - 0.14
    add_glowing_ring(px, py, pav_top_z, PAVILION_R, tube_r=0.085, n_s=32, suspend_to_z=None)
    add_glowing_ring(px, py, pav_top_z - 0.16, PAVILION_R * 0.62, tube_r=0.060, n_s=24, suspend_to_z=None)
    # 8 slender bronze pavilion columns around perimeter (skipping west entry opening toward grand stairs!)
    for k in range(8):
        ang = math.radians(k * 45.0 + 22.5)
        # Keep west/south-west approach (155..235 deg) open for easy walk-in!
        if 150.0 <= math.degrees(ang) <= 240.0:
            continue
        cx_p = px + PAVILION_R * math.cos(ang)
        cy_p = py + PAVILION_R * math.sin(ang)
        hst.add_beam(bm_pav_fr, Vector((cx_p, cy_p, pz)), Vector((cx_p, cy_p, pav_top_z + 0.12)), 0.055, 0.055)
    # Upper circular bronze tie ring crowning the pavilion columns
    pav_ring_pts = [
        Vector((px + PAVILION_R * math.cos(math.tau * k / 28), py + PAVILION_R * math.sin(math.tau * k / 28), pav_top_z + 0.08))
        for k in range(28)
    ]
    for p0, p1 in zip(pav_ring_pts, pav_ring_pts[1:] + pav_ring_pts[:1]):
        hst.add_beam(bm_pav_fr, p0, p1, 0.065, 0.075)

    for b in (bm_sky_fr, bm_sky_gl, bm_rings, bm_rods, bm_pav_fr):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("skylight_frame", bm_sky_fr, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("skylight_glass", bm_sky_gl, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("atrium_ring_pendants", bm_rings, mats["led"], smooth=True, sharp_deg=45.0, uv_scale=1.0),
        hst.link_mesh("atrium_pendant_rods", bm_rods, mats["steel"], smooth=False, uv_scale=1.0),
        hst.link_mesh("pavilion_2f_frame", bm_pav_fr, mats["gold_frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 5: 5-Storey 360° Planar Curtain Walls, Cedar Fluted Piers & 4 CITYDOR1 Doors
# ---------------------------------------------------------------------------
def pick_best_bay(pts_xy, tx: float, ty: float) -> int:
    n = len(pts_xy)
    best_i, best_d = 0, 1e12
    for i in range(n):
        a, b = pts_xy[i], pts_xy[(i + 1) % n]
        d = math.hypot(0.5 * (a[0] + b[0]) - tx, 0.5 * (a[1] + b[1]) - ty)
        if d < best_d:
            best_d, best_i = d, i
    return best_i


def build_curtain_wall_loop(
    pts_xy, z_lo: float, z_hi: float,
    bm_frame, bm_glass, bm_cedar, bm_cedar_back, bm_steel,
    door_specs=None, cedar_bays=(),
):
    """Build 360-deg strictly planar-per-bay transparent `arch_glass` curtain wall + bronze mullions + fluted cedar piers."""
    door_specs = door_specs or {}
    cedar_bays = set(cedar_bays)
    n = len(pts_xy)
    pts = [Vector((x, y, 0.0)) for x, y in pts_xy]

    # Outward normals for CCW loop: edge tangent t = p_{i+1} - p_i -> t x Z points outward!
    v_norms = []
    for i in range(n):
        t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
        v_norms.append(t.cross(Z_AXIS).normalized())

    # Continuous bronze head channel
    head_secs = []
    for p, nm in zip(pts, v_norms):
        head_secs.append([
            Vector((p.x, p.y, z_hi + 0.014)) - nm * 0.046,
            Vector((p.x, p.y, z_hi + 0.014)) + nm * 0.046,
            Vector((p.x, p.y, z_hi - 0.046)) + nm * 0.046,
            Vector((p.x, p.y, z_hi - 0.046)) - nm * 0.046,
        ])
    sj.sweep(bm_frame, head_secs, loop=True)

    # Vertical bronze mullions at every station
    for p, nm in zip(pts, v_norms):
        t = Z_AXIS.cross(nm).normalized()
        ring = [
            Vector((p.x, p.y, z_lo - 0.012)) + t * dt + nm * dn
            for dt, dn in ((-0.024, -0.044), (0.024, -0.044), (0.024, 0.044), (-0.024, 0.044))
        ]
        sj.prism(bm_frame, ring, Z_AXIS * (z_hi - z_lo + 0.024))

    door_geoms = {}
    for i in range(n):
        p0 = pts[i]
        p1 = pts[(i + 1) % n]
        chord = p1 - p0
        width = chord.length
        u = chord.normalized()
        out_n = u.cross(Z_AXIS).normalized()

        if i in door_specs:
            dspec = door_specs[i]
            dh = float(dspec["height"])
            z_hdr = min(z_hi - 0.06, z_lo + dh)
            hst.add_beam(bm_frame, p0 + Z_AXIS * (z_hdr + 0.024), p1 + Z_AXIS * (z_hdr + 0.024), 0.048, 0.046)
            if z_hi - z_hdr > 0.10:
                bm_glass.faces.new((
                    bm_glass.verts.new((p0.x, p0.y, z_hdr + 0.04)),
                    bm_glass.verts.new((p1.x, p1.y, z_hdr + 0.04)),
                    bm_glass.verts.new((p1.x, p1.y, z_hi - 0.04)),
                    bm_glass.verts.new((p0.x, p0.y, z_hi - 0.04)),
                ))
            if dspec["kind"] == "sliding":
                for d_off in (-0.055, 0.055):
                    sj.sweep(
                        bm_steel,
                        [[p + out_n * (d_off + v) + Z_AXIS * (z_lo + h)
                          for v, h in ((-0.009, 0.0), (0.009, 0.0), (0.009, 0.006), (-0.009, 0.006))]
                         for p in (p0, p1)],
                    )
            else:
                hst.add_beam(bm_steel, p0 + Z_AXIS * (z_lo + 0.004), p1 + Z_AXIS * (z_lo + 0.004), 0.13, 0.008)
            door_geoms[i] = (p0.copy(), p1.copy(), out_n.copy(), z_lo, z_hdr)
        elif i in cedar_bays:
            # Dark roasted-cedar backing wall + crisp vertical warm honey-cedar flutes!
            back_ring = [
                p0 - out_n * 0.09 + Z_AXIS * (z_lo - 0.015),
                p1 - out_n * 0.09 + Z_AXIS * (z_lo - 0.015),
                p1 - out_n * 0.01 + Z_AXIS * (z_lo - 0.015),
                p0 - out_n * 0.01 + Z_AXIS * (z_lo - 0.015),
            ]
            sj.prism(bm_cedar_back, back_ring, Z_AXIS * (z_hi - z_lo + 0.03))
            n_slats = max(4, min(8, int(width / 0.24)))
            for k in range(n_slats):
                frac = (k + 0.5) / n_slats
                sp = p0 + chord * frac + out_n * 0.022
                s_ring = [
                    sp - u * 0.036 - out_n * 0.034 + Z_AXIS * (z_lo + 0.01),
                    sp + u * 0.036 - out_n * 0.034 + Z_AXIS * (z_lo + 0.01),
                    sp + u * 0.036 + out_n * 0.034 + Z_AXIS * (z_lo + 0.01),
                    sp - u * 0.036 + out_n * 0.034 + Z_AXIS * (z_lo + 0.01),
                ]
                sj.prism(bm_cedar, s_ring, Z_AXIS * (z_hi - z_lo - 0.02))
            hst.add_beam(bm_frame, p0 + Z_AXIS * (z_lo + 0.016), p1 + Z_AXIS * (z_lo + 0.016), 0.050, 0.032)
        else:
            hst.add_beam(bm_frame, p0 + Z_AXIS * (z_lo + 0.016), p1 + Z_AXIS * (z_lo + 0.016), 0.044, 0.030)
            bm_glass.faces.new((
                bm_glass.verts.new((p0.x, p0.y, z_lo + 0.024)),
                bm_glass.verts.new((p1.x, p1.y, z_lo + 0.024)),
                bm_glass.verts.new((p1.x, p1.y, z_hi - 0.040)),
                bm_glass.verts.new((p0.x, p0.y, z_hi - 0.040)),
            ))

    return door_geoms


def build_curtains_and_doors(mats, out_dir: Path):
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_cedar_back = bmesh.new()
    bm_steel = bmesh.new()

    door_records = []
    door_meta = {}
    glass_loops = []

    # Bay counts per storey (each bay ~2.1-2.6 m -> crisp planar glazing, generous door widths >= 1.55 m!)
    bay_counts = (52, 48, 48, 46, 44)

    for lvl in range(5):
        n_bays = bay_counts[lvl]
        pts_xy = sample_closed_loop(lambda th, lv=lvl: level_glass_xy(th, lv), n_bays)
        glass_loops.append(pts_xy)

        door_specs = {}
        if lvl == 0:
            # Door #1: main_entry on -Y central court facade (X ~ 0.0, Y ~ -6.70)
            b_main = pick_best_bay(pts_xy, 0.0, -6.70)
            # Door #2: garden_court_slide on 1F front-east court leading directly out to east forecourt!
            b_court = pick_best_bay(pts_xy, 8.20, -7.20)
            door_specs = {
                b_main: {"id": "main_entry", "height": DOOR_H, "kind": "hinged"},
                b_court: {"id": "garden_court_slide", "height": DOOR_H, "kind": "sliding"},
            }
            cedar_targets = [(-18.5, -8.5), (-11.0, -8.8), (19.5, -6.8), (-14.0, 8.8), (14.0, 8.8), (0.0, 10.2)]
        elif lvl == 1:
            # Door #3: terrace_2f_slide on 2F right garden-terrace near grand stair top & pavilion!
            b_t2 = pick_best_bay(pts_xy, 8.20, -4.60)
            door_specs = {
                b_t2: {"id": "terrace_2f_slide", "height": DOOR_H, "kind": "sliding"},
            }
            cedar_targets = [(-17.8, -8.2), (-9.8, -6.8), (18.8, -4.8), (-14.0, 8.5), (14.0, 8.5), (0.0, 8.6)]
        elif lvl == 2:
            # Door #4: apt_3f_slide on 3F west-front show apartment leading out onto wrap-around balcony!
            b_t3 = pick_best_bay(pts_xy, -13.20, -8.20)
            door_specs = {
                b_t3: {"id": "apt_3f_slide", "height": DOOR_H, "kind": "sliding"},
            }
            cedar_targets = [(-18.0, -7.8), (-8.5, -5.2), (9.5, -5.5), (18.5, -6.2), (-14.0, 8.6), (14.0, 8.6)]
        else:
            cedar_targets = [(-17.5, -7.2), (-8.2, -4.6), (9.5, -5.0), (18.2, -5.6), (-13.5, 8.4), (13.5, 8.4)]

        forbidden = set()
        for bi in door_specs:
            forbidden.update({(bi - 1) % n_bays, bi, (bi + 1) % n_bays})
        cedar_bays = {pick_best_bay(pts_xy, cx, cy) for cx, cy in cedar_targets} - forbidden

        dgeoms = build_curtain_wall_loop(
            pts_xy, FLOOR_Z[lvl], CEIL_Z[lvl],
            bm_frame, bm_glass, bm_cedar, bm_cedar_back, bm_steel,
            door_specs=door_specs, cedar_bays=cedar_bays,
        )

        # Export movable interactive CITYDOR1 door leaves
        for bi, dspec in door_specs.items():
            did = dspec["id"]
            p0, p1, out_n, zb, zt = dgeoms[bi]
            chord = p1 - p0
            u = chord.normalized()
            w = chord.length
            h = zt - zb
            mid = 0.5 * (p0 + p1)

            if dspec["kind"] == "hinged":
                bm_w, bm_f, bm_g, bm_s, bm_l = (bmesh.new() for _ in range(5))
                stile_w = 0.14
                leaf_t = 0.056
                for side in (-1.0, 1.0):
                    sc = mid + u * (side * (w * 0.46 - stile_w * 0.5))
                    ring = [
                        sc - u * (stile_w * 0.5) - out_n * (leaf_t * 0.5) + Z_AXIS * (zb + 0.012),
                        sc + u * (stile_w * 0.5) - out_n * (leaf_t * 0.5) + Z_AXIS * (zb + 0.012),
                        sc + u * (stile_w * 0.5) + out_n * (leaf_t * 0.5) + Z_AXIS * (zb + 0.012),
                        sc - u * (stile_w * 0.5) + out_n * (leaf_t * 0.5) + Z_AXIS * (zb + 0.012),
                    ]
                    sj.prism(bm_w, ring, Z_AXIS * (h - 0.024))
                for rz0, rzh in ((zb + 0.012, 0.20), (zt - 0.16, 0.148)):
                    ring = [
                        mid - u * (w * 0.46) - out_n * (leaf_t * 0.5) + Z_AXIS * rz0,
                        mid + u * (w * 0.46) - out_n * (leaf_t * 0.5) + Z_AXIS * rz0,
                        mid + u * (w * 0.46) + out_n * (leaf_t * 0.5) + Z_AXIS * rz0,
                        mid - u * (w * 0.46) + out_n * (leaf_t * 0.5) + Z_AXIS * rz0,
                    ]
                    sj.prism(bm_f, ring, Z_AXIS * rzh)
                gw = max(0.25, w * 0.46 - stile_w + 0.01)
                bm_g.faces.new((
                    bm_g.verts.new(mid - u * gw + Z_AXIS * (zb + 0.20)),
                    bm_g.verts.new(mid + u * gw + Z_AXIS * (zb + 0.20)),
                    bm_g.verts.new(mid + u * gw + Z_AXIS * (zt - 0.15)),
                    bm_g.verts.new(mid - u * gw + Z_AXIS * (zt - 0.15)),
                ))
                pull_z = zb + DOOR_HANDLE_H
                for sign in (-1.0, 1.0):
                    pxy = mid - u * (w * 0.34) + out_n * (sign * (leaf_t * 0.5 + 0.052))
                    hst.add_beam(bm_s, Vector((pxy.x, pxy.y, pull_z - 0.38)), Vector((pxy.x, pxy.y, pull_z + 0.38)), 0.018, 0.018)
                    for dz in (-0.28, 0.28):
                        sp = Vector((pxy.x, pxy.y, pull_z + dz))
                        hst.add_beam(bm_s, sp - out_n * (sign * 0.055), sp, 0.012, 0.012)
                    led_p = mid + u * (w * 0.43) + out_n * (sign * (leaf_t * 0.5 + 0.008))
                    hst.add_beam(bm_l, led_p + Z_AXIS * (zb + 0.18), led_p + Z_AXIS * (zt - 0.18), 0.010, 0.008)

                piv = Vector((p1.x, p1.y, zb))
                eu = (p0 - p1).normalized()
                yaw = math.atan2(eu.y, eu.x)
                glb, sha = interactive_doors.export_door_glb(
                    out_dir, did,
                    [
                        ("wood", bm_w, mats["cedar"], True, 35.0, 0.55),
                        ("frame", bm_f, mats["frame"], False, 35.0, 1.0),
                        ("glass", bm_g, mats["glass"], False, 35.0, 0.5),
                        ("steel", bm_s, mats["steel"], True, 35.0, 1.0),
                        ("led", bm_l, mats["led"], False, 35.0, 1.0),
                    ],
                    pivot=piv, closed_yaw_rad=yaw, link_mesh_fn=hst.link_mesh,
                )
                door_records.append({
                    "id": did, "glb": str(glb), "glb_sha256": sha,
                    "kind": "hinged", "initial_open": False,
                    "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
                    "closed_yaw_deg": round(math.degrees(yaw), 3),
                    "swing_deg": -92.0,
                    "slide": [0.0, 0.0, 0.0],
                    "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
                    "z_range": [round(zb, 3), round(zt, 3)],
                    "interact_radius": 2.7, "sky_vis": 0.72, "warm_lamp": 0.40, "ao": 0.88,
                })
            else:
                bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                    p0, p1, zb, zt, out_n, track_offset=-0.055, handle_height=DOOR_HANDLE_H, handle_side=0.22,
                )
                piv = Vector((p0.x, p0.y, zb))
                yaw = math.atan2(u.y, u.x)
                slide_vec = chord * 0.92
                glb, sha = interactive_doors.export_door_glb(
                    out_dir, did,
                    [
                        ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
                        ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
                        ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
                    ],
                    pivot=piv, closed_yaw_rad=yaw, link_mesh_fn=hst.link_mesh,
                )
                door_records.append({
                    "id": did, "glb": str(glb), "glb_sha256": sha,
                    "kind": "sliding", "initial_open": False,
                    "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
                    "closed_yaw_deg": round(math.degrees(yaw), 3),
                    "swing_deg": 0.0,
                    "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
                    "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
                    "z_range": [round(zb, 3), round(zt, 3)],
                    "interact_radius": 2.7, "sky_vis": 0.80, "warm_lamp": 0.34, "ao": 0.90,
                })
            door_meta[did] = (mid, out_n, zb, p0, p1)

    for b in (bm_frame, bm_glass, bm_cedar, bm_cedar_back, bm_steel):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    objs = [
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("cedar_louvers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("cedar_pier_backings", bm_cedar_back, mats["cedar_dark"], smooth=False, uv_scale=0.5),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]
    return objs, door_records, door_meta, glass_loops


# ---------------------------------------------------------------------------
# Stage 6: Wrap-Around Curved Glass Balustrades + Integrated Terrace Planters
# ---------------------------------------------------------------------------
def build_balustrades_and_planters(mats):
    bm_glass = bmesh.new()
    bm_frame = bmesh.new()
    bm_oak = bmesh.new()
    bm_steel = bmesh.new()
    bm_planter = bmesh.new()
    bm_soil = bmesh.new()

    rail_h = BALUSTRADE_H - 0.020  # rail top sits at exact z_deck + 1.050 m!
    planter_beds = []
    n_pts = 64

    for lvl in range(1, 5):
        z_deck = FLOOR_Z[lvl] - 0.008
        pts_xy = [level_outer_xy(math.tau * k / n_pts, lvl, dr=-0.32) for k in range(n_pts)]
        pts = [Vector((x, y, z_deck)) for x, y in pts_xy]

        # On 2F, open the perimeter balustrade strictly across the iconic grand stair opening!
        skip_rail = [(_point_in_gstair_cutout(p.x, p.y, pad=0.45) if lvl == 1 else False) for p in pts]

        for i in range(n_pts):
            j = (i + 1) % n_pts
            if skip_rail[i] or skip_rail[j]:
                continue
            p0, p1 = pts[i], pts[j]
            u = (p1 - p0).normalized()
            out = u.cross(Z_AXIS).normalized()
            # Base shoe
            shoe = [
                [p - out * 0.024 - Z_AXIS * 0.014, p + out * 0.024 - Z_AXIS * 0.014,
                 p + out * 0.024 + Z_AXIS * 0.048, p - out * 0.024 + Z_AXIS * 0.048]
                for p in (p0, p1)
            ]
            sj.sweep(bm_frame, shoe, loop=False, closed=True, cap=False)
            # Rounded warm oak handrail cap
            rail = [
                [p - out * 0.024 + Z_AXIS * (rail_h - 0.020), p + out * 0.024 + Z_AXIS * (rail_h - 0.020),
                 p + out * 0.024 + Z_AXIS * (rail_h + 0.020), p - out * 0.024 + Z_AXIS * (rail_h + 0.020)]
                for p in (p0, p1)
            ]
            sj.sweep(bm_oak, rail, loop=False, closed=True, cap=False)
            # Strictly planar glass balustrade pane!
            bm_glass.faces.new((
                bm_glass.verts.new(p0 + Z_AXIS * 0.044),
                bm_glass.verts.new(p1 + Z_AXIS * 0.044),
                bm_glass.verts.new(p1 + Z_AXIS * (rail_h - 0.018)),
                bm_glass.verts.new(p0 + Z_AXIS * (rail_h - 0.018)),
            ))
            if i % 3 == 0:
                ring = [p0 + sj.polar(a * 90.0) * 0.015 + Z_AXIS * 0.02 for a in range(4)]
                sj.prism(bm_steel, ring, Z_AXIS * (rail_h - 0.024))

        # Lush curved terrace planter troughs nestled just inside outer balustrades on 2F..5F!
        p_out_xy = [level_outer_xy(math.tau * k / n_pts, lvl, dr=-0.48) for k in range(n_pts)]
        p_in_xy = [level_outer_xy(math.tau * k / n_pts, lvl, dr=-1.04) for k in range(n_pts)]
        trough_h = 0.36
        soil_z = z_deck + trough_h - 0.04

        if lvl == 1:
            # 2F planters: left wing, central-west & central-east court edges, far-right wing, rear arcs (clear of stairs & door!)
            arc_targets = [(-20.5, -8.5), (-11.5, -9.8), (-2.5, -7.2), (4.2, -7.2), (22.5, -4.5), (-13.0, 10.2), (13.0, 10.2)]
        elif lvl == 2:
            # 3F planters: strictly clear of apt_3f_slide at (-13.2, -8.2)!
            arc_targets = [(-21.8, -6.5), (-4.0, -3.5), (5.5, -4.5), (16.5, -9.5), (22.2, -2.5), (-12.5, 10.2), (12.5, 10.2)]
        else:
            arc_targets = [(-20.5, -6.5), (-12.5, -9.4), (0.0, -2.0), (13.5, -9.2), (20.8, -4.5), (-12.0, 10.0), (12.0, 10.0)]

        for tx, ty in arc_targets:
            c_idx = pick_best_bay(p_out_xy, tx, ty)
            idxs = [(c_idx + k) % n_pts for k in range(-1, 3)]
            if lvl == 1 and any(_point_in_gstair_cutout(p_out_xy[i][0], p_out_xy[i][1], pad=0.8) for i in idxs):
                continue
            o_bot = [bm_planter.verts.new((p_out_xy[i][0], p_out_xy[i][1], z_deck - 0.008)) for i in idxs]
            o_top = [bm_planter.verts.new((p_out_xy[i][0], p_out_xy[i][1], z_deck + trough_h)) for i in idxs]
            i_bot = [bm_planter.verts.new((p_in_xy[i][0], p_in_xy[i][1], z_deck - 0.008)) for i in idxs]
            i_top = [bm_planter.verts.new((p_in_xy[i][0], p_in_xy[i][1], z_deck + trough_h)) for i in idxs]
            for k in range(len(idxs) - 1):
                bm_planter.faces.new((o_bot[k], o_bot[k + 1], o_top[k + 1], o_top[k]))
                bm_planter.faces.new((i_bot[k + 1], i_bot[k], i_top[k], i_top[k + 1]))
                bm_planter.faces.new((o_top[k], o_top[k + 1], i_top[k + 1], i_top[k]))
            bm_planter.faces.new((o_bot[0], o_top[0], i_top[0], i_bot[0]))
            bm_planter.faces.new((o_bot[-1], i_bot[-1], i_top[-1], o_top[-1]))

            so_v, si_v = [], []
            bed_pts = []
            for i in idxs:
                ox, oy = p_out_xy[i]
                ix, iy = p_in_xy[i]
                so_v.append(bm_soil.verts.new((ox * 0.85 + ix * 0.15, oy * 0.85 + iy * 0.15, soil_z)))
                si_v.append(bm_soil.verts.new((ox * 0.15 + ix * 0.85, oy * 0.15 + iy * 0.85, soil_z)))
            for k in range(len(idxs) - 1):
                bm_soil.faces.new((so_v[k], so_v[k + 1], si_v[k + 1], si_v[k]))
                mx = 0.25 * (p_out_xy[idxs[k]][0] + p_in_xy[idxs[k]][0] + p_out_xy[idxs[k + 1]][0] + p_in_xy[idxs[k + 1]][0])
                my = 0.25 * (p_out_xy[idxs[k]][1] + p_in_xy[idxs[k]][1] + p_out_xy[idxs[k + 1]][1] + p_in_xy[idxs[k + 1]][1])
                bed_pts.append((round(mx, 4), round(my, 4), round(soil_z, 4)))
            planter_beds.append({"storey": f"L{lvl + 1}", "points": bed_pts})

    # 2F Grand Stairwell Guardrail along the inner (+Y) & right (+X) sides of the 2F stair opening!
    u_g = Vector((GSTAIR_P1.x - GSTAIR_P0.x, GSTAIR_P1.y - GSTAIR_P0.y, 0.0))
    run_len = u_g.length
    u_hat = u_g / run_len
    v_hat = Vector((-u_hat.y, u_hat.x, 0.0))
    hw = 0.5 * GSTAIR_WIDTH + 0.16
    p_base = Vector((GSTAIR_P0.x, GSTAIR_P0.y, FLOOR_Z[1] - 0.008))
    # Guard along inner (+v) side of 2F cutout (from s=0.70 to run_len) + right-end return!
    g_pts = [
        p_base + u_hat * 0.70 - v_hat * hw,
        p_base + u_hat * 0.70 + v_hat * hw,
        p_base + u_hat * (run_len + 0.10) + v_hat * hw,
    ]
    for a, b in zip(g_pts, g_pts[1:]):
        du = (b - a).normalized()
        out = du.cross(Z_AXIS).normalized()
        bm_glass.faces.new((
            bm_glass.verts.new(a + Z_AXIS * 0.04),
            bm_glass.verts.new(b + Z_AXIS * 0.04),
            bm_glass.verts.new(b + Z_AXIS * (rail_h - 0.015)),
            bm_glass.verts.new(a + Z_AXIS * (rail_h - 0.015)),
        ))
        hst.add_beam(bm_oak, a + Z_AXIS * rail_h, b + Z_AXIS * rail_h, 0.048, 0.042)
        hst.add_beam(bm_frame, a + Z_AXIS * 0.025, b + Z_AXIS * 0.025, 0.046, 0.042)

    for b in (bm_glass, bm_frame, bm_oak, bm_steel, bm_planter, bm_soil):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)
    bm_soil.normal_update()
    for f in bm_soil.faces:
        if f.normal.z < 0:
            f.normal_flip()

    objs = [
        hst.link_mesh("balustrade_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("balustrade_frame", bm_frame, mats["frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh("balustrade_handrail", bm_oak, mats["oak"], smooth=True, sharp_deg=40.0, uv_scale=0.6),
        hst.link_mesh("balustrade_posts", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("terrace_planters", bm_planter, mats["dark_stone"], smooth=True, sharp_deg=40.0, uv_scale=0.5),
        hst.link_mesh("planter_soil", bm_soil, mats["soil"], smooth=False, uv_scale=0.6),
    ]
    return objs, planter_beds


# ---------------------------------------------------------------------------
# Stage 7: Iconic Exterior Grand Illuminated Staircase (1F -> 2F),
#          -Y Front Arrival Steps, Broad 1F Forecourt Apron & Buried Plinth
# ---------------------------------------------------------------------------
def build_grand_steps_apron_and_foundation(mats):
    bm_gstair = bmesh.new()
    bm_gstair_led = bmesh.new()
    bm_gstair_gl = bmesh.new()
    bm_gstair_oak = bmesh.new()
    bm_steps = bmesh.new()
    bm_apron = bmesh.new()
    bm_skirt = bmesh.new()
    bm_boll_m = bmesh.new()
    bm_boll_l = bmesh.new()

    # 1. ICONIC EXTERIOR RIGHT-WING GRAND ILLUMINATED STAIRCASE (24 risers x 0.1517 m!)
    u = Vector((GSTAIR_P1.x - GSTAIR_P0.x, GSTAIR_P1.y - GSTAIR_P0.y, 0.0))
    run_len = u.length
    u_hat = u / run_len
    v_hat = Vector((-u_hat.y, u_hat.x, 0.0))
    tread_d = run_len / GSTAIR_RISERS
    rise_h = (GSTAIR_P1.z - GSTAIR_P0.z) / GSTAIR_RISERS
    hw = 0.5 * GSTAIR_WIDTH

    for k in range(GSTAIR_RISERS):
        s0 = k * tread_d
        s1 = (k + 1) * tread_d + 0.03
        z_top = GSTAIR_P0.z + (k + 1) * rise_h
        z_bot = max(Z_APRON - 0.02, z_top - 0.38)
        p0 = Vector((GSTAIR_P0.x, GSTAIR_P0.y, 0.0)) + u_hat * s0
        p1 = Vector((GSTAIR_P0.x, GSTAIR_P0.y, 0.0)) + u_hat * s1
        outline = [
            p0 - v_hat * hw,
            p1 - v_hat * hw,
            p1 + v_hat * hw,
            p0 + v_hat * hw,
        ]
        sj.top_slab(bm_gstair, outline, z_top, z_bot, bevel=0.0)
        # Signature warm glowing LED riser strip tucked under EVERY step nose (matches clean.png!)
        led_a = p0 - v_hat * (hw - 0.08) + Z_AXIS * (z_top - 0.024) - u_hat * 0.008
        led_b = p0 + v_hat * (hw - 0.08) + Z_AXIS * (z_top - 0.024) - u_hat * 0.008
        hst.add_beam(bm_gstair_led, led_a, led_b, 0.014, 0.016)

    # Sloped structural stringer belly + sloped glass & oak handrails on BOTH sides of grand stair!
    for side in (-1.0, 1.0):
        off = v_hat * (side * (hw + 0.035))
        sb_a = GSTAIR_P0 + off
        sb_b = GSTAIR_P1 + off
        # Sloped ivory/stone stringer fascia
        str_secs = [
            [sb_a - v_hat * (side * 0.04) - Z_AXIS * 0.24, sb_a + v_hat * (side * 0.06) - Z_AXIS * 0.24,
             sb_a + v_hat * (side * 0.06) + Z_AXIS * 0.14, sb_a - v_hat * (side * 0.04) + Z_AXIS * 0.14],
            [sb_b - v_hat * (side * 0.04) - Z_AXIS * 0.34, sb_b + v_hat * (side * 0.06) - Z_AXIS * 0.34,
             sb_b + v_hat * (side * 0.06) + Z_AXIS * 0.08, sb_b - v_hat * (side * 0.04) + Z_AXIS * 0.08],
        ]
        sj.sweep(bm_gstair, str_secs, loop=False, closed=True, cap=True)
        # Sloped planar glass balustrade & warm oak handrail (exact 1.04 m above pitch line!)
        bm_gstair_gl.faces.new((
            bm_gstair_gl.verts.new(sb_a + Z_AXIS * 0.12),
            bm_gstair_gl.verts.new(sb_b + Z_AXIS * 0.06),
            bm_gstair_gl.verts.new(sb_b + Z_AXIS * (STAIR_GUARD_H - 0.02)),
            bm_gstair_gl.verts.new(sb_a + Z_AXIS * (STAIR_GUARD_H - 0.02)),
        ))
        hst.add_beam(bm_gstair_oak, sb_a + Z_AXIS * STAIR_GUARD_H, sb_b + Z_AXIS * STAIR_GUARD_H, 0.048, 0.042)

    # 2. Gentle 4-Step Front -Y Arrival Cascade centered at X = 0.0 (PRIMARY_ENTRY = [0.0, -10.85, 0.155])
    for j, (y0, y1, hw_s, top_z) in enumerate([
        (-11.28, -10.50, 4.40, Z_STEP_0),
        (-10.55,  -9.90, 4.25, Z_STEP_1),
        ( -9.95,  -9.30, 4.10, Z_STEP_2),
        ( -9.35,  -8.70, 3.95, Z_STEP_3),
    ]):
        outline = [
            Vector((-hw_s, y0, 0.0)), Vector((hw_s, y0, 0.0)),
            Vector((hw_s, y1, 0.0)), Vector((-hw_s, y1, 0.0)),
        ]
        sj.top_slab(bm_steps, outline, top_z, -0.14 if j == 0 else 0.005, bevel=0.008)
        if j >= 1:
            hst.add_beam(
                bm_boll_l,
                Vector((-hw_s + 0.15, y0 - 0.008, top_z - 0.028)),
                Vector(( hw_s - 0.15, y0 - 0.008, top_z - 0.028)),
                0.010, 0.012,
            )

    # 3. Broad Paved 1F Courtyard Apron (`Z = Z_APRON = 0.340 m`) spanning ALL the way from
    #    central front arrival steps (X=0) to the right grand stair base (X=+20.5) & around perimeter!
    apron_xy = [level_outer_xy(math.tau * k / 72, 0, dr=0.45) for k in range(72)]
    apron_pts = []
    for x, y in apron_xy:
        if y < -3.0 and -12.0 <= x <= 21.5:
            y = min(y, -8.75 if abs(x) <= 6.2 else -10.95)
        apron_pts.append(Vector((x, y, 0.0)))
    sj.top_slab(bm_apron, apron_pts, Z_APRON, -0.10, bevel=0.0)

    # Sculpted bronze & LED garden bollards flanking the -Y front entrance cascade & grand stair approach!
    for bx, by in [
        (-4.75, -10.80), (4.75, -10.80),
        (-4.55,  -9.10), (4.55,  -9.10),
        (11.50, -10.60), (20.80, -10.40),
    ]:
        for bm_t, rad, z0, z1 in (
            (bm_boll_m, 0.055, -0.10, 0.44),
            (bm_boll_l, 0.044, 0.435, 0.56),
            (bm_boll_m, 0.055, 0.558, 0.60),
        ):
            sj.prism(
                bm_t,
                [Vector((bx + rad * math.cos(a), by + rad * math.sin(a), z0)) for a in np.linspace(0, math.tau, 8, endpoint=False)],
                Z_AXIS * (z1 - z0),
            )

    # 4. Buried Hillside Retaining Masonry Foundation Plinth (`Z = -1.80 .. +0.20 m`)
    sk_ring = [level_outer_xy(math.tau * k / 72, 0, dr=0.25) for k in range(72)]
    sk_top = [bm_skirt.verts.new((x, y, 0.20)) for x, y in sk_ring]
    sk_bot = [bm_skirt.verts.new((x * 0.994, y * 0.994, SKIRT_BOTTOM_Z)) for x, y in sk_ring]
    for i in range(len(sk_top)):
        j = (i + 1) % len(sk_top)
        bm_skirt.faces.new((sk_top[i], sk_top[j], sk_bot[j], sk_bot[i]))
    bot_coords = [v.co.copy() for v in sk_bot]
    for tri in tessellate_polygon([bot_coords]):
        f = bm_skirt.faces.new([sk_bot[tri[0]], sk_bot[tri[1]], sk_bot[tri[2]]])
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()

    for b in (bm_gstair, bm_gstair_led, bm_gstair_gl, bm_gstair_oak, bm_steps, bm_apron, bm_skirt, bm_boll_m, bm_boll_l):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("grand_stair_steps", bm_gstair, mats["travertine"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("grand_stair_led", bm_gstair_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("grand_stair_glass", bm_gstair_gl, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("grand_stair_handrail", bm_gstair_oak, mats["oak"], smooth=True, sharp_deg=38.0, uv_scale=0.60),
        hst.link_mesh("entry_steps", bm_steps, mats["travertine"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("court_apron", bm_apron, mats["travertine"], smooth=False, uv_scale=0.45),
        hst.link_mesh("foundation_plinth", bm_skirt, mats["masonry"], smooth=True, sharp_deg=45.0, uv_scale=0.35),
        hst.link_mesh("garden_bollards_body", bm_boll_m, mats["frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh("garden_bollards_led", bm_boll_l, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 8: 5-Storey Interior Oak Floors, 1F Iconic Curved Library Wall,
#          2F->3F Helical Staircase, Built-In Kitchens, Ceiling Halos & Curtains
# ---------------------------------------------------------------------------
def floor_with_holes(bm, perim_xy, z_top: float, holes=()):
    perim = [Vector((x, y, z_top)) for x, y in perim_xy]
    loops = [perim, *holes]
    verts = [bm.verts.new(p) for lp in loops for p in lp]
    for tri in tessellate_polygon(loops):
        f = bm.faces.new([verts[i] for i in tri])
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
    off = len(perim)
    for ring in holes:
        lip = verts[off:off + len(ring)]
        sj.connect(bm, lip, [bm.verts.new(p - Z_AXIS * 0.12) for p in ring], True)
        off += len(ring)


def build_helical_stair_23(bm_oak, bm_steel, bm_glass):
    """Build smooth 1:1 interior helical staircase (2F -> 3F, 22 risers x 0.1545 m!)."""
    z_bot, z_top = FLOOR_Z[1], FLOOR_Z[2]
    well, r_well, r_out, r_in = ISTAIR_WELL, ISTAIR_R_WELL, ISTAIR_R_OUT, ISTAIR_R_IN
    risers, a0, a1 = ISTAIR_RISERS, ISTAIR_START_DEG, ISTAIR_END_DEG

    def tread_sec(idx):
        t = idx / float(risers)
        return a0 + (a1 - a0) * t, z_bot + (z_top - z_bot) * t

    for j in range(risers):
        aa, _ = tread_sec(j)
        bb, zz = tread_sec(j + 1)
        fp = [well + sj.polar(t) * r_out for t in np.linspace(bb - 0.5, aa + 0.5, 3)]
        fp.extend((well + sj.polar(aa + 0.5) * r_in, well + sj.polar(bb - 0.5) * r_in))
        sj.top_slab(bm_oak, fp, zz, zz - 0.048, bevel=0.0)

    # Flush top landing fan into 3F floor
    fan = [well + sj.polar(t) * (r_well - 0.02) for t in np.linspace(a1 - 52.0, a1, 7)]
    fan.extend((well + sj.polar(a1) * r_in, well + sj.polar(a1 - 52.0) * r_in))
    sj.top_slab(bm_oak, fan, z_top, z_top - 0.10, bevel=0.0)

    # Central steel newel column
    sj.prism(
        bm_steel,
        [well + sj.polar(i * 45.0) * 0.17 + Z_AXIS * (z_bot - 0.02) for i in range(8)],
        Z_AXIS * (z_top - z_bot + STAIR_GUARD_H + 0.04),
    )

    def helix(bm, r, zoff, sec):
        sj.sweep(
            bm,
            [[well + sj.polar(a) * (r + dx) + Z_AXIS * (h + zoff + dz) for dx, dz in sec]
             for a, h in (tread_sec(k) for k in range(risers + 1))],
        )

    hand = [(0.024 * math.cos(i * math.tau / 4), 0.020 * math.sin(i * math.tau / 4)) for i in range(4)]
    helix(bm_steel, r_out * 0.58, -0.072, [(-0.044, -0.042), (0.044, -0.042), (0.044, 0.042), (-0.044, 0.042)])
    helix(bm_oak, r_out - 0.04, STAIR_GUARD_H, hand)

    # Helical outer glass guard (planar quads per tread step)
    for j in range(1, risers - 1):
        aa, za = tread_sec(j)
        bb, zb = tread_sec(j + 1)
        pa = well + sj.polar(aa) * (r_out - 0.03)
        pb = well + sj.polar(bb) * (r_out - 0.03)
        bm_glass.faces.new((
            bm_glass.verts.new(pa + Z_AXIS * (za + 0.01)),
            bm_glass.verts.new(pb + Z_AXIS * (zb + 0.01)),
            bm_glass.verts.new(pb + Z_AXIS * (zb + STAIR_GUARD_H - 0.02)),
            bm_glass.verts.new(pa + Z_AXIS * (za + STAIR_GUARD_H - 0.02)),
        ))

    # 3F upper landing circular glass guard leaving a generous 105-deg open exit throat around a1 - 36 deg
    angles = np.linspace(a1 + 16.0, a1 + 270.0, 20)
    rim = [well + sj.polar(a) * (r_well + 0.015) + Z_AXIS * z_top for a in angles]
    for p0, p1 in zip(rim, rim[1:]):
        bm_glass.faces.new((
            bm_glass.verts.new(p0 + Z_AXIS * 0.02),
            bm_glass.verts.new(p1 + Z_AXIS * 0.02),
            bm_glass.verts.new(p1 + Z_AXIS * (STAIR_GUARD_H - 0.02)),
            bm_glass.verts.new(p0 + Z_AXIS * (STAIR_GUARD_H - 0.02)),
        ))
    sj.sweep(bm_oak, [[p + sj.polar(a) * dx + Z_AXIS * (STAIR_GUARD_H + dz) for dx, dz in hand] for p, a in zip(rim, angles)])


def build_interior_millwork(mats, glass_loops):
    objs = []

    # 1. Five continuous warm oak interior floors (1F, 2F, 3F separate for walkable collision; 4F-5F combined)
    bm_f1, bm_f2, bm_f3, bm_f_up = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    floor_with_holes(bm_f1, glass_loops[0], FLOOR_Z[0])
    floor_with_holes(bm_f2, glass_loops[1], FLOOR_Z[1])
    hole_23 = [ISTAIR_WELL + sj.polar(-k * 15.0) * (ISTAIR_R_WELL - 0.03) + Z_AXIS * FLOOR_Z[2] for k in range(24)]
    floor_with_holes(bm_f3, glass_loops[2], FLOOR_Z[2], holes=[hole_23])
    floor_with_holes(bm_f_up, glass_loops[3], FLOOR_Z[3])
    floor_with_holes(bm_f_up, glass_loops[4], FLOOR_Z[4])

    objs.extend([
        hst.link_mesh("interior_l1_floor", bm_f1, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_l2_floor", bm_f2, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_l3_floor", bm_f3, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_floors_upper", bm_f_up, mats["oak"], smooth=False, uv_scale=0.45),
    ])

    # 2. Glowing Circular Recessed Ceiling LED Halos + Warm Oak Medallions on ALL 5 storeys!
    bm_c_led = bmesh.new()
    bm_c_oak = bmesh.new()

    def add_halo(cx, cy, cz, rx, ry, segs=24):
        inner = [bm_c_oak.verts.new((cx + (rx - 0.07) * math.cos(math.tau * k / segs),
                                     cy + (ry - 0.07) * math.sin(math.tau * k / segs), cz)) for k in range(segs)]
        bm_c_oak.faces.new(list(reversed(inner)))
        ri = [bm_c_led.verts.new((cx + (rx - 0.06) * math.cos(math.tau * k / segs),
                                  cy + (ry - 0.06) * math.sin(math.tau * k / segs), cz - 0.012)) for k in range(segs)]
        ro = [bm_c_led.verts.new((cx + (rx + 0.06) * math.cos(math.tau * k / segs),
                                  cy + (ry + 0.06) * math.sin(math.tau * k / segs), cz - 0.012)) for k in range(segs)]
        for k in range(segs):
            kn = (k + 1) % segs
            bm_c_led.faces.new((ri[k], ri[kn], ro[kn], ro[k]))

    # 1F: Left Dining Halo, Central Library/Lounge Halos, Right Lounge Halo
    for cx, cy, rx, ry in [
        (-16.0, -3.5, 2.40, 1.85), (-5.2, -1.8, 2.10, 1.65),
        (  0.0, -1.6, 2.35, 1.75), ( 6.0, -1.8, 2.10, 1.65), (15.5, -1.8, 2.25, 1.75),
    ]:
        add_halo(cx, cy, CEIL_Z[0] - 0.016, rx, ry)
    # 2F..5F: Left Wing, Central-Rear Gallery, Right Wing glowing circular ceiling rings!
    for lvl in range(1, 5):
        cz = CEIL_Z[lvl] - 0.016
        for cx, cy, rx, ry in [
            (-15.8, -2.5, 2.25, 1.75), (-13.5, 4.8, 1.90, 1.50),
            (  0.0,  5.6, 2.20, 1.65),
            ( 15.6, -2.0, 2.25, 1.75), ( 13.8, 4.8, 1.90, 1.50),
        ]:
            add_halo(cx, cy, cz, rx, ry)

    for bc in (bm_c_led, bm_c_oak):
        bc.normal_update()
        for f in bc.faces:
            if f.normal.z > 0.0:
                f.normal_flip()
    objs.extend([
        hst.link_mesh("ceiling_led_halos", bm_c_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("ceiling_oak_medallions", bm_c_oak, mats["oak"], smooth=False, uv_scale=0.45),
    ])

    # 3. 1F ICONIC FLOOR-TO-CEILING OAK LIBRARY BOOKSHELF BACKDROP WALL (visible right through 1F center glass in clean.png!)
    #    Plus warm architectural partitions, rear service/elevator core, and L2/L3 built-in kitchen islands!
    bm_oak_w = bmesh.new()
    bm_plaster_w = bmesh.new()
    bm_ki_oak = bmesh.new()
    bm_ki_st = bmesh.new()
    bm_ki_ch = bmesh.new()
    bm_ki_ck = bmesh.new()
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()

    def add_box(bm, x0, y0, z0, x1, y1, z1):
        mx, my, mz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
        res = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.transform(
            bm,
            matrix=Matrix.Translation((mx, my, mz)) @ Matrix.Diagonal((abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1.0)),
            verts=res["verts"],
        )

    # 1F Iconic Curved/Linear Grand Library Bookcase Feature Wall at Y = +3.2 m (X in [-6.8, +6.8])!
    # Framed with vertical oak stiles, horizontal warm illuminated bookshelves, and plaster backing!
    add_box(bm_plaster_w, -7.20, 3.42, FLOOR_Z[0], 7.20, 3.68, CEIL_Z[0])
    for sx in np.linspace(-6.80, 6.80, 12):
        add_box(bm_oak_w, sx - 0.04, 2.95, FLOOR_Z[0], sx + 0.04, 3.44, CEIL_Z[0] - 0.04)
    for sz in np.linspace(FLOOR_Z[0] + 0.42, CEIL_Z[0] - 0.36, 6):
        add_box(bm_oak_w, -6.82, 2.98, sz - 0.025, 6.82, 3.44, sz + 0.025)

    # Warm oak vertical slatted screens flanking the 1F library lounge (strictly clear of walk routes!)
    for sx_screen in (-10.60, 10.60):
        for sy in np.linspace(1.60, 6.20, 10):
            add_box(bm_oak_w, sx_screen - 0.06, sy - 0.035, FLOOR_Z[0], sx_screen + 0.06, sy + 0.035, CEIL_Z[0])

    # Architectural core/apartment dividing walls on 2F..5F (clean rear spine leaving front-center atrium wide open!)
    for lvl in range(1, 5):
        zf, zc = FLOOR_Z[lvl], CEIL_Z[lvl]
        # Rear elevator/service core at (0.0, +7.6) on 2F..5F (clear of 2F/3F walk loops & stairwell!)
        add_box(bm_plaster_w, -2.20, 7.10, zf, 2.20, 8.90, zc)
        for sx in np.linspace(-2.05, 2.05, 11):
            add_box(bm_oak_w, sx - 0.035, 7.02, zf + 0.02, sx + 0.035, 7.12, zc - 0.02)
        # Wing apartment acoustic wing dividers on 4F-5F (visual showcase depth!)
        if lvl >= 3:
            add_box(bm_plaster_w, -10.50, -1.20, zf, -10.26, 6.80, zc)
            add_box(bm_plaster_w,  10.26, -1.20, zf,  10.50, 6.80, zc)
        elif lvl == 1:
            # 2F slatted oak room divider separating west show unit from central gallery (strictly clear of Y in [-1.5, +4.0]!)
            for sy in np.linspace(-5.60, -2.60, 8):
                add_box(bm_oak_w, -10.40, sy - 0.035, zf, -10.24, sy + 0.035, zc)

    # Built-in 1:1 kitchen islands on 2F & 3F West Showcase Apartments (clean architectural cabinetry + stone top + recessed induction!)
    for kpos, kyaw in ((L2_KITCHEN_POS, L2_KITCHEN_YAW), (L3_KITCHEN_POS, L3_KITCHEN_YAW)):
        kx, ky, kz = kpos
        kr = Matrix.Rotation(math.radians(kyaw), 4, "Z")

        def kbox(bm_t, dx, dy, z0, sx, sy, sz):
            res = bmesh.ops.create_cube(bm_t, size=1.0)
            loc = Vector((kx, ky, kz)) + kr @ Vector((dx, dy, z0 + 0.5 * sz))
            bmesh.ops.transform(bm_t, matrix=Matrix.Translation(loc) @ kr @ Matrix.Diagonal((sx, sy, sz, 1.0)), verts=res["verts"])

        kbox(bm_ki_oak, 0.0, 0.0, 0.0, 2.40, 0.86, KITCHEN_H - 0.045)
        for sx_fl in np.linspace(-1.08, 1.08, 13):
            kbox(bm_ki_oak, float(sx_fl), -0.44, 0.04, 0.04, 0.025, KITCHEN_H - 0.09)
        kbox(bm_ki_st, 0.0, 0.0, KITCHEN_H - 0.045, 2.48, 0.94, 0.045)
        kbox(bm_ki_ck, -0.55, 0.0, KITCHEN_H - 0.002, 0.72, 0.52, 0.008)
        kbox(bm_ki_ch,  0.58, 0.0, KITCHEN_H - 0.004, 0.54, 0.42, 0.012)
        kbox(bm_ki_ch,  0.58, 0.24, KITCHEN_H, 0.032, 0.032, 0.28)
        kbox(bm_ki_ch,  0.58, 0.14, KITCHEN_H + 0.26, 0.028, 0.22, 0.028)

    # Interior 2F -> 3F Helical Atrium Staircase
    build_helical_stair_23(bm_st_oak, bm_st_steel, bm_st_glass)

    for b in (bm_oak_w, bm_plaster_w, bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck, bm_st_oak, bm_st_steel, bm_st_glass):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    objs.extend([
        hst.link_mesh("interior_partitions_oak", bm_oak_w, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("interior_partitions_plaster", bm_plaster_w, mats["plaster"], smooth=False, uv_scale=0.45),
        hst.link_mesh("kitchen_island_oak", bm_ki_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("kitchen_island_stone", bm_ki_st, mats["counter"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("kitchen_sink_faucet", bm_ki_ch, mats["steel"], smooth=True, sharp_deg=45.0, uv_scale=1.0),
        hst.link_mesh("kitchen_cooktop_backing", bm_ki_ck, mats["cooktop"], smooth=False, uv_scale=1.0),
        hst.link_mesh("staircase_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("staircase_steel", bm_st_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("staircase_glass", bm_st_glass, mats["glass"], smooth=False, uv_scale=0.50),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 9: Walkable 1F + Grand Steps + 2F + 3F Collision & `walk_spec.json`
# ---------------------------------------------------------------------------
def export_walkable_collision(door_meta: dict, out_dir: Path):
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

    # 1. Walkable floors: entry cascade, 1F court apron, 1F/2F/3F oak interiors!
    for name in ("entry_steps", "court_apron", "interior_l1_floor", "interior_l2_floor", "interior_l3_floor"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    # 2. Walkable exterior 2F & 3F ivory ribbon balcony decks (Z <= FLOOR_Z[2] + 0.15)
    body_o = bpy.data.objects.get("ribbon_ivory_body")
    if body_o:
        m = body_o.data
        m.calc_loop_triangles()
        for tri in m.loop_triangles:
            pts = [m.vertices[vi].co for vi in tri.vertices]
            cz = (pts[0].z + pts[1].z + pts[2].z) / 3.0
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length > 1e-4:
                n.normalize()
                if n.z > 0.85 and (
                    abs(cz - (FLOOR_Z[1] - 0.008)) < 0.08
                    or abs(cz - (FLOOR_Z[2] - 0.008)) < 0.08
                ):
                    walk_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    # 3. Smooth continuous walk ramp for the Iconic Exterior Right-Wing Grand Staircase (1F -> 2F)!
    u = Vector((GSTAIR_P1.x - GSTAIR_P0.x, GSTAIR_P1.y - GSTAIR_P0.y, 0.0))
    run_len = u.length
    u_hat = u / run_len
    v_hat = Vector((-u_hat.y, u_hat.x, 0.0))
    hw = 0.5 * GSTAIR_WIDTH
    n_ramp = GSTAIR_RISERS * 2
    g_rows = []
    for k in range(n_ramp + 1):
        t = k / float(n_ramp)
        c = Vector((GSTAIR_P0.x, GSTAIR_P0.y, 0.0)) + u_hat * (t * run_len) + Z_AXIS * (GSTAIR_P0.z + t * (GSTAIR_P1.z - GSTAIR_P0.z))
        g_rows.append([c - v_hat * hw, c + v_hat * hw])
    # Add short flush landing aprons at bottom & top of grand stair ramp so transition is 100% seamless!
    g_rows.insert(0, [
        Vector((GSTAIR_P0.x, GSTAIR_P0.y, Z_APRON)) - u_hat * 0.45 - v_hat * hw,
        Vector((GSTAIR_P0.x, GSTAIR_P0.y, Z_APRON)) - u_hat * 0.45 + v_hat * hw,
    ])
    g_rows.append([
        Vector((GSTAIR_P1.x, GSTAIR_P1.y, FLOOR_Z[1])) + u_hat * 0.45 - v_hat * hw,
        Vector((GSTAIR_P1.x, GSTAIR_P1.y, FLOOR_Z[1])) + u_hat * 0.45 + v_hat * hw,
    ])

    def add_strip(rows):
        for (a, b), (c, d) in zip(rows, rows[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                walk_tris.append([[round(v, 3) for v in p] for p in tri])

    add_strip(g_rows)

    # 4. Smooth continuous helical walk ramp for the Interior 2F -> 3F Helical Staircase!
    h_rows = []
    for k in range(2 * ISTAIR_RISERS + 1):
        t = k / float(2 * ISTAIR_RISERS)
        a = ISTAIR_START_DEG + (ISTAIR_END_DEG - ISTAIR_START_DEG) * t
        z = FLOOR_Z[1] + (FLOOR_Z[2] - FLOOR_Z[1]) * t
        h_rows.append([ISTAIR_WELL + sj.polar(a) * r + Z_AXIS * z for r in (ISTAIR_R_IN + 0.02, ISTAIR_R_OUT + 0.02)])
    add_strip(h_rows)
    fan_rows = [
        [ISTAIR_WELL + sj.polar(a) * r + Z_AXIS * FLOOR_Z[2] for r in (ISTAIR_R_IN + 0.02, ISTAIR_R_WELL + 0.06)]
        for a in np.linspace(ISTAIR_END_DEG - 54.0, ISTAIR_END_DEG + 4.0, 10)
    ]
    add_strip(fan_rows)

    # 5. Blocking vertical walls across walkable levels 1F..3F (Z <= CEIL_Z[2] + 0.30)
    for name in (
        "architectural_glass", "balustrade_glass", "grand_stair_glass", "staircase_glass",
        "cedar_louvers", "cedar_pier_backings", "interior_partitions_oak", "interior_partitions_plaster",
        "kitchen_island_oak", "terrace_planters", "teal_reveals",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_keep=CEIL_Z[2] + 0.30)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # -------------------------------------------------------------------------
    # Build `walk_spec.json` (OMIT "instances", set "prepend_access": true!)
    # Max segment spacing <= 3.0 m so CPU walk probe stays super crisp!
    # -------------------------------------------------------------------------
    def pt_v(v: Vector, z: float):
        return [round(v.x, 3), round(v.y, 3), round(z, 3)]

    def interp_pts(a, b, max_step_xy=2.4):
        va, vb = Vector(a), Vector(b)
        d = math.hypot(vb.x - va.x, vb.y - va.y)
        n_s = max(1, int(math.ceil(d / max_step_xy)))
        return [[round(va.x + (vb.x - va.x) * k / n_s, 3),
                 round(va.y + (vb.y - va.y) * k / n_s, 3),
                 round(va.z + (vb.z - va.z) * k / n_s, 3)] for k in range(1, n_s + 1)]

    def densify_route(raw_pts, max_step_xy=2.4):
        out = [raw_pts[0]]
        for nxt in raw_pts[1:]:
            out.extend(interp_pts(out[-1], nxt, max_step_xy=max_step_xy))
        return out

    e1_c, e1_n, e1_z, _, _ = door_meta["main_entry"]
    e2_c, e2_n, e2_z, _, _ = door_meta["garden_court_slide"]
    e3_c, e3_n, e3_z, _, _ = door_meta["terrace_2f_slide"]
    e4_c, e4_n, e4_z, _, _ = door_meta["apt_3f_slide"]

    # Shared gentle -Y front plaza arrival approach onto apron (Z_STEP_0 -> Z_APRON)
    front_cascade = [
        [0.0, -10.85, Z_STEP_0],
        [0.0, -10.22, Z_STEP_1],
        [0.0,  -9.62, Z_STEP_2],
        [0.0,  -9.02, Z_STEP_3],
        [0.0,  -8.45, Z_APRON],
    ]

    # Sample the iconic right-wing grand stair centerline smoothly (18 waypoints, ~0.42 m spacing!)
    grand_stair_walk = [
        [round(GSTAIR_P0.x + (GSTAIR_P1.x - GSTAIR_P0.x) * k / 18.0, 3),
         round(GSTAIR_P0.y + (GSTAIR_P1.y - GSTAIR_P0.y) * k / 18.0, 3),
         round(GSTAIR_P0.z + (GSTAIR_P1.z - GSTAIR_P0.z) * k / 18.0, 3)]
        for k in range(19)
    ]

    # Route 1: -Y Front Plaza -> main_entry -> 1F Glazed Library Hall -> garden_court_slide ->
    #          ICONIC RIGHT-WING GRAND STEPS -> 2F Garden-Terrace Pavilion -> terrace_2f_slide -> 2F Lounge!
    r1_raw = [
        *front_cascade,
        pt_v(e1_c + e1_n * 1.15, Z_APRON),
        pt_v(e1_c - e1_n * 1.20, FLOOR_Z[0]),  # straight through `main_entry`!
        [ 0.00, -3.40, FLOOR_Z[0]],
        [ 3.50, -3.40, FLOOR_Z[0]],
        [ 6.40, -4.10, FLOOR_Z[0]],
        pt_v(e2_c - e2_n * 1.25, FLOOR_Z[0]),
        pt_v(e2_c + e2_n * 1.20, Z_APRON),     # out through `garden_court_slide` onto east forecourt!
        [ 9.60, -10.20, Z_APRON],              # south of grand stair footprint (strictly clear!)
        [14.00, -10.25, Z_APRON],
        [18.70, -10.05, Z_APRON],
        [18.95,  -8.40, Z_APRON],
        [18.30,  -7.80, Z_APRON],              # approach foot of iconic exterior grand staircase!
        *grand_stair_walk,                     # climb all 24 illuminated steps up to 2F!
        [ 9.10,  -8.35, FLOOR_Z[1]],           # 2F garden-terrace landing!
        [ 8.60,  -6.70, FLOOR_Z[1]],
        pt_v(e3_c + e3_n * 1.15, FLOOR_Z[1]),
        pt_v(e3_c - e3_n * 1.25, FLOOR_Z[1]),  # straight through `terrace_2f_slide` into 2F Lounge!
        [ 7.00,  0.50, FLOOR_Z[1]],
        [ 4.20,  2.20, FLOOR_Z[1]],
    ]

    # Route 2: -Y Front Plaza -> Exterior Court -> ICONIC GRAND STEPS -> 2F Terrace & Circular Pavilion ->
    #          terrace_2f_slide -> 2F Atrium Gallery -> Interior Helical Stair (2F->3F) ->
    #          3F Showcase Apartment -> apt_3f_slide -> 3F Panoramic Ribbon Balcony!
    r_walk_h = 0.5 * (ISTAIR_R_IN + ISTAIR_R_OUT)
    helix_23_pts = [
        [round(ISTAIR_WELL.x + r_walk_h * math.cos(math.radians(ISTAIR_START_DEG + (ISTAIR_END_DEG - ISTAIR_START_DEG) * k / 28.0)), 3),
         round(ISTAIR_WELL.y + r_walk_h * math.sin(math.radians(ISTAIR_START_DEG + (ISTAIR_END_DEG - ISTAIR_START_DEG) * k / 28.0)), 3),
         round(FLOOR_Z[1] + (FLOOR_Z[2] - FLOOR_Z[1]) * k / 28.0, 3)]
        for k in range(29)
    ]

    def polar_h(r: float, deg: float, z: float):
        a = math.radians(deg)
        return [round(ISTAIR_WELL.x + r * math.cos(a), 3), round(ISTAIR_WELL.y + r * math.sin(a), 3), round(z, 3)]

    r2_raw = [
        *front_cascade,
        [ 4.20,  -8.60, Z_APRON],
        [ 8.40, -10.15, Z_APRON],
        [14.00, -10.25, Z_APRON],
        [18.70, -10.05, Z_APRON],
        [18.95,  -8.40, Z_APRON],
        [18.30,  -7.80, Z_APRON],
        *grand_stair_walk,                     # climb iconic right-wing grand steps to 2F!
        [ 9.10,  -8.35, FLOOR_Z[1]],
        [ 8.60,  -6.70, FLOOR_Z[1]],
        pt_v(e3_c + e3_n * 1.15, FLOOR_Z[1]),
        pt_v(e3_c - e3_n * 1.25, FLOOR_Z[1]),  # into 2F Lounge via `terrace_2f_slide`!
        [ 6.50,  1.20, FLOOR_Z[1]],
        [ 1.50,  2.80, FLOOR_Z[1]],
        [-3.50,  2.80, FLOOR_Z[1]],
        [-6.60,  2.60, FLOOR_Z[1]],
        polar_h(1.52, ISTAIR_START_DEG + 26.0, FLOOR_Z[1]),
        polar_h(0.90, ISTAIR_START_DEG + 16.0, FLOOR_Z[1]),
        *helix_23_pts,                         # climb interior 2F->3F helical stair!
        polar_h(0.88, ISTAIR_END_DEG - 28.0, FLOOR_Z[2]),
        polar_h(1.88, ISTAIR_END_DEG - 32.0, FLOOR_Z[2]),
        [-6.80,  1.50, FLOOR_Z[2]],
        [-9.20, -1.60, FLOOR_Z[2]],
        [-11.50, -4.60, FLOOR_Z[2]],
        pt_v(e4_c - e4_n * 1.25, FLOOR_Z[2]),
        pt_v(e4_c + e4_n * 1.05, FLOOR_Z[2]),  # out through `apt_3f_slide` onto 3F Ribbon Balcony!
    ]

    # Barrier probe points (strictly crossing solid closed glass, balustrades, and library wall)
    b3_out = e4_c + e4_n * 0.90
    b3_rail = e4_c + e4_n * 2.45

    walk_spec = {
        "id": "ribbon_garden_steps",
        "routes": [
            {"name": "library_to_grand_steps_and_2f", "prepend_access": True, "points": densify_route(r1_raw)},
            {"name": "grand_steps_to_2f_and_3f_apt",  "prepend_access": True, "points": densify_route(r2_raw)},
        ],
        "door_checks": [
            {"name": "main_entry",         "from": pt_v(e1_c + e1_n * 1.15, Z_APRON),    "to": pt_v(e1_c - e1_n * 1.15, FLOOR_Z[0])},
            {"name": "garden_court_slide", "from": pt_v(e2_c - e2_n * 1.20, FLOOR_Z[0]), "to": pt_v(e2_c + e2_n * 1.15, Z_APRON)},
            {"name": "terrace_2f_slide",   "from": pt_v(e3_c + e3_n * 1.15, FLOOR_Z[1]), "to": pt_v(e3_c - e3_n * 1.20, FLOOR_Z[1])},
            {"name": "apt_3f_slide",       "from": pt_v(e4_c - e4_n * 1.20, FLOOR_Z[2]), "to": pt_v(e4_c + e4_n * 1.05, FLOOR_Z[2])},
        ],
        "barriers": [
            {"name": "l1_closed_glazing",   "from": [-4.20, -8.50, Z_APRON],    "to": [-4.20, -5.80, FLOOR_Z[0]]},
            {"name": "l1_library_backwall", "from": [ 0.00,  2.20, FLOOR_Z[0]], "to": [ 0.00,  4.40, FLOOR_Z[0]]},
            {"name": "l2_court_balustrade", "from": [ 0.00, -5.60, FLOOR_Z[1]], "to": [ 0.00, -8.20, FLOOR_Z[1]]},
            {"name": "l3_balcony_railing",  "from": pt_v(b3_out, FLOOR_Z[2]),   "to": pt_v(b3_rail, FLOOR_Z[2])},
            {"name": "l3_stairwell_guard",  "from": [-5.20,  4.45, FLOOR_Z[2]], "to": [-7.40,  4.45, FLOOR_Z[2]]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 10: Overlap-Free 1024x1024 UV1 Packing + Cycles OPTIX GI Lightmap Bake
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size: int = 1024):
    from furnished_contacts import mesh_arrays, receivers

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
            u_v, v_v = b - a, c - a
            det = u_v[0] * v_v[1] - u_v[1] * v_v[0]
            if abs(det) < 1e-6:
                continue
            y, x = np.ogrid[y0:y1 + 1, x0:x1 + 1]
            s = ((x - a[0]) * v_v[1] - (y - a[1]) * v_v[0]) / det
            t = ((y - a[1]) * u_v[0] - (x - a[0]) * u_v[1]) / det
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

    for angle_deg in (38.0, 28.0):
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
            island_margin=0.0006, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
        )
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")

        for shape, margin in (
            ("CONCAVE", 0.0022), ("CONCAVE", 0.0030),
            ("CONVEX", 0.0030), ("AABB", 0.0036),
        ):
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
            conflicts = receivers(bake_objs, size)[3]
            print(f"UV1 packing angle={angle_deg:.0f} {shape} margin={margin} -> overlapping texels={conflicts}", flush=True)
            if not conflicts:
                bpy.context.scene["lighting_pack"] = f"{shape} {margin} (angle={angle_deg:.0f})"
                return bake_objs
            fixed = sum(split_conflicting_polys(o, size) for o in bake_objs)
            if fixed:
                print(f"  Detached {fixed} self-overlapping UV1 polys -> repacking...", flush=True)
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
                conflicts = receivers(bake_objs, size)[3]
                print(f"  UV1 repacked -> overlapping texels={conflicts}", flush=True)
                if not conflicts:
                    bpy.context.scene["lighting_pack"] = f"{shape} {margin} (angle={angle_deg:.0f}, split={fixed})"
                    return bake_objs
    raise ValueError("UV1 charts still overlap on 1024x1024 lightmap grid!")


def bake_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 128):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-garden-steps"):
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
        try:
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception:
            pass
        scene.render.use_simplify = True
        scene.cycles.texture_limit_render = "1024"
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=140.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.11, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "balustrade_glass", "grand_stair_glass", "staircase_glass", "skylight_glass"):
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
        tmp_copies = []
        for o in bake_objs:
            dup = o.copy()
            dup.data = o.data.copy()
            bpy.context.collection.objects.link(dup)
            dup.data.uv_layers.active = dup.data.uv_layers["UVLightmap"]
            dup.data.uv_layers["UVLightmap"].active_render = True
            dup.select_set(True)
            tmp_copies.append(dup)
            o.hide_render = True
        bpy.context.view_layer.objects.active = tmp_copies[0]
        if len(tmp_copies) > 1:
            bpy.ops.object.join()
        bake_combined = bpy.context.view_layer.objects.active
        bake_combined.name = "_BakeCombined"
        bake_combined.data.uv_layers.active = bake_combined.data.uv_layers["UVLightmap"]
        bake_combined.data.uv_layers["UVLightmap"].active_render = True
        bpy.ops.object.select_all(action="DESELECT")
        bake_combined.select_set(True)
        bpy.context.view_layer.objects.active = bake_combined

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
        bpy.data.images.remove(img_ao)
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
        bpy.data.images.remove(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles Warm 5-Storey Atrium + Grand Steps + LED Cove GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        for lvl in range(5):
            zl = CEIL_Z[lvl] - 0.40
            pts_l = (
                [(-16.0, -3.5, 620), (-5.2, -1.8, 600), (0.0, -1.6, 680), (6.0, -1.8, 600), (15.5, -1.8, 620), (15.2, -8.5, 420)]
                if lvl == 0 else
                [(-15.8, -2.5, 580), (-13.5, 4.8, 480), (0.0, 5.4, 560), (15.6, -2.0, 580), (13.8, 4.8, 480)]
            )
            for pi, (lx, ly, energy) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_BL_L{lvl + 1}_{pi}", "POINT")
                ld.energy = energy
                ld.color = (1.0, 0.71, 0.38)
                ld.shadow_soft_size = 0.90
                lo = bpy.data.objects.new(ld.name, ld)
                lo.location = (lx, ly, zl)
                bpy.context.collection.objects.link(lo)
                bake_lights.append(lo)
        # Warm glowing central atrium floating ring lights + 2F circular pavilion glow!
        for lname, loc, energy in (
            ("_BL_Atrium_Hi",  (0.0, -2.8, 13.8), 640),
            ("_BL_Atrium_Lo",  (0.0, -3.0,  8.6), 580),
            ("_BL_Pavilion2F", (PAVILION_C.x, PAVILION_C.y, CEIL_Z[1] - 0.45), 540),
        ):
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.70, 0.36)
            ld.shadow_soft_size = 0.85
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
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.08)

        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val
        for m in bpy.data.materials:
            if m.node_tree:
                old = m.node_tree.nodes.get("_BakeTarget")
                if old:
                    m.node_tree.nodes.remove(old)
        bc_mesh = bake_combined.data
        bpy.data.objects.remove(bake_combined, do_unlink=True)
        if bc_mesh.users == 0:
            bpy.data.meshes.remove(bc_mesh)
        for o in bake_objs:
            o.hide_render = False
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
    for name in ("ribbon_roof_shell", "ribbon_ivory_body", "ceiling_oak_medallions", "ceiling_led_halos"):
        o = bpy.data.objects.get(name)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def probe_clear(xy_list, z_floor):
        vals = []
        for x, y in xy_list:
            ray = Vector((x, y, z_floor + 0.30))
            hits = [t.ray_cast(ray, Z_AXIS, 6.0)[0] for t in ceil_trees]
            zs = [h.z for h in hits if h is not None and h.z > z_floor + 0.60]
            if zs:
                vals.append(min(zs) - z_floor)
        return round(min(vals), 4) if vals else 0.0

    clears = {
        "l1_library_hall": probe_clear([(0.0, -2.5), (-15.5, -2.5), (15.0, -1.5)], FLOOR_Z[0]),
        "l2_garden_lounge": probe_clear([(-15.5, -2.0), (0.0, 5.2), (15.0, 0.5)], FLOOR_Z[1]),
        "l3_showcase_apt": probe_clear([(-15.5, -2.0), (0.0, 5.2), (15.0, 0.5)], FLOOR_Z[2]),
        "l4_upper": probe_clear([(-15.5, -2.0), (0.0, 5.2), (15.0, 0.5)], FLOOR_Z[3]),
        "l5_penthouse": probe_clear([(-14.5, -1.5), (0.0, 5.2), (14.5, 0.5)], FLOOR_Z[4]),
    }
    skirt = bpy.data.objects.get("foundation_plinth")
    skirt_z_min = round(min(v.co.z for v in skirt.data.vertices), 4) if skirt else None
    report = {
        "ceilings_clear_m": clears,
        "storey_floors_z": {f"l{i + 1}": FLOOR_Z[i] for i in range(5)},
        "floor_to_floor_m": {f"f{i + 1}_to_f{i + 2}": round(FLOOR_Z[i + 1] - FLOOR_Z[i], 4) for i in range(4)},
        "stair_risers_m": {
            "grand_exterior_1f_2f": round((FLOOR_Z[1] - FLOOR_Z[0]) / GSTAIR_RISERS, 4),
            "interior_helical_2f_3f": round((FLOOR_Z[2] - FLOOR_Z[1]) / ISTAIR_RISERS, 4),
        },
        "threshold_risers_m": {
            "ground_to_step0": round(Z_STEP_0, 4),
            "step0_to_step1": round(Z_STEP_1 - Z_STEP_0, 4),
            "step1_to_step2": round(Z_STEP_2 - Z_STEP_1, 4),
            "step2_to_step3": round(Z_STEP_3 - Z_STEP_2, 4),
            "step3_to_apron": round(Z_APRON - Z_STEP_3, 4),
            "apron_to_oak": round(FLOOR_Z[0] - Z_APRON, 4),
        },
        "balustrade_height_m": BALUSTRADE_H,
        "stair_guard_height_m": STAIR_GUARD_H,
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
    print(f"Verified Tripo H3.1 draft SHA256: {tripo_sha}", flush=True)

    hst.clear_scene()
    mats = build_materials(a.scans)

    roof_shell, finish_report = build_wave_roof_shell(mats)
    pv_objs, laminate = build_pv_laminates(roof_shell, mats)
    body_objs = build_ivory_ribbon_body(mats)
    sky_objs = build_skylight_pendants_and_pavilion(mats)
    ext_objs, door_records, door_meta, glass_loops = build_curtains_and_doors(mats, a.out)
    bal_objs, planter_beds = build_balustrades_and_planters(mats)
    step_objs = build_grand_steps_apron_and_foundation(mats)
    int_objs = build_interior_millwork(mats, glass_loops)

    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    print(f"WROTE {doors_path}: {len(door_records)} interactive CITYDOR1 doors", flush=True)

    # CRITICAL ORDERING for check_batch_lods.py:
    # Support roof shell (SOLE ceramic user) FIRST, immediately followed by solar_pv_arrays & solar_pv_frames!
    all_objs = [roof_shell, *pv_objs, *body_objs, *sky_objs, *ext_objs, *bal_objs, *step_objs, *int_objs]

    # Assert SOLE ceramic user gate before exporting!
    ceramic_users = [
        o.name for o in all_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    if ceramic_users != [roof_shell.name]:
        raise ValueError(f"SOLE ceramic gate violated: {ceramic_users}")

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_garden_steps"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"RIBBON_GARDEN_STEPS: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"(size={np.round(hi - lo, 3).tolist()})",
        flush=True,
    )
    if total_tris > 56000:
        raise ValueError(f"Architecture exceeds <=56,000 LOD0 budget ({total_tris} tris)")

    human_scale = measure_human_scale()
    col_path = export_walkable_collision(door_meta, a.out)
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
        "id": "ribbon_garden_steps",
        "kind": "ribbon_habitat",
        "floors": 5,
        "backend": "Class-A 5-storey grand curved-atrium garden-steps ribbon residence + 3 coupled PV crests + 4 CITYDOR1 doors + CC0 prop bank",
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
