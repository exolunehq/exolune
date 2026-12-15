"""AAA Class-A 6-storey terraced descending wave-cascade ribbon residence generator for `ribbon_cascade`
(6 instances in Exolune, Lot C2b, branch `feat/aaa-vague5-c2b`).

Architecture Layer (Layer 1 of 3):
  - Sculpted Class-A 6-level wave-cascade residence faithful to `ribbon_cascade-clean.png` and
    calibrated to exact bounds (`X [-22.59, +22.59]`, `Y [-10.29, +10.28]`, buried hillside
    masonry plinth `Z = -1.80..0.0 m`, above-grade `Z = 0.0..20.9 m`, 6 storeys stepping down
    dramatically from 6F on the left `-X` to 2F/1F terraced decks on the right `+X`).
  - SOLE `ceramic` material user = `ribbon_cascade_roof_caps` (4 strictly disjoint smooth convex
    PV-bearing sculpted roof dome shells stepping cleanly across X: `pv_6f_crest`, `pv_5f_cascade`,
    `pv_4f_cascade`, `pv_3f_cascade`), guaranteeing 20/20 `check_batch_lods.check_field` PASS
    across all 5 CITYLIB1 LODs (`exposed_skirt == False`, negative `sampled_skirt_z_mm` at LOD4,
    0 crossings, 0 unmatched edges, `min_roof_clearance_z_mm >= 13.0 mm`).
  - Seamless satin-ivory sculpted `ribbon_ivory_exoskeleton` (bold S-ribbon swooping up from the
    far-left ground arch across 2F–5F into the 6F crown, matching rear S-ribbon, cantilevered
    bullnose ribbon slabs, and sweeping far-right ground arch), deep sea-teal concave soffit
    undersides, continuous warm recessed golden-amber LED edge strips, dressed sandstone ashlar
    ground piers (`sandstone_blocks_08`) with glowing sconces, fluted warm honey-cedar vertical
    slat piers (`fine_grained_wood`), planar-per-bay transparent `arch_glass`, curved 1.05 m
    glass balcony balustrades, and perimeter `farm_soil` terrace planter troughs.
  - Walkable `1F` wide glazed ground lobby/lounges (`3.50 m` floor-to-floor, `3.17 m` clear) +
    `2F` & `3F` stepped showcase apartments & cascading east terrace decks accessed via a smooth
    2-flight 1:1 helical oak/steel/glass staircase (`max_step <= 0.160 m`); `4F–6F` warm lit
    inhabited showcase levels with circular recessed ceiling LED halo rings on all 6 floors.
  - `-Y` front entrance (`PRIMARY_ENTRY` at `X = 0.0` on low-riser travertine arrival cascade) +
    4 interactive `CITYDOR1` doors via `interactive_doors.py`:
      1. `main_entry` (1F `-Y` hinged cedar & glass arched lobby entrance)
      2. `apt_2f_entry` (2F hinged oak showcase apartment entrance)
      3. `terrace_2f_slide` (2F east sliding glass door to walkable 2F cascading sun terrace)
      4. `terrace_3f_slide` (3F east sliding glass door to walkable 3F cascading sky terrace)
  - Walkable `collision.json` + `walk_spec.json` (omitting `instances`, `prepend_access: true`) +
    overlap-free 1024x1024 Cycles OPTIX UV1 lightmap under shared `gpu.lock`.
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
    owner: str = "c2b-ribbon-cascade",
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
            except (OSError, ValueError):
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
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_cascade/tripo-out/ribbon-cascade-f7daa955/model.glb"
)
EXPECTED_TRIPO_SHA = "97c7ff058eedc18863c6064c519ef75bb187e722d4f4f9e493f047c6c64dd175"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
# Exact bounds target: X [-22.59, +22.59], Y [-10.29, +10.28], Z [-1.80 .. 20.90]
# ---------------------------------------------------------------------------
SKIRT_BOTTOM_Z = -1.800

# 4-step curved travertine arrival cascade at -Y front entrance (max step <= 0.050 m)
Z_STEP_0 = 0.155          # +5 mm proud of city PATH_LIFT = 0.150 m (<= 0.160 m from Z=0)
Z_STEP_1 = 0.205          # +0.050 m
Z_STEP_2 = 0.255          # +0.050 m
Z_STEP_3 = 0.305          # +0.050 m
Z_APRON = 0.340           # +0.035 m -> full perimeter travertine arrival apron

# 6 storeys: 1F = 3.500 m floor-to-floor (>= 3.4 m!), 2F..6F = 3.160 m floor-to-floor (~3.2 m)
FLOOR_Z = (0.346, 3.846, 7.006, 10.166, 13.326, 16.486)
CEIL_Z = (3.520, 6.720, 9.880, 13.040, 16.200, 19.360)
# Clear floor-to-ceiling: 1F = 3.174 m, 2F..6F = 2.874 m (even below 12 mm medallions >= 2.86 m!)

# Cascading storey outer slab & glazing X extents (dramatic monolithic step-down from 6F left to 2F/1F right!)
# NOTE: Each horizontal ribbon slab (lvl_idx k) forms BOTH the floor of level k AND the continuous
# monolithic roof brow over level (k-1), seamlessly cradling its stepped PV dome cap with ZERO gaps!
SLAB_X_RANGE = (
    (-22.48, +22.48),   # 1F apron
    (-22.36, +22.38),   # 2F floor / 1F roof brow (unites sweeping left & right ground arches)
    (-22.32, +21.55),   # 3F floor / 2F roof brow (shelters 2F east terrace; carries 3F east terrace)
    (-22.28, +21.55),   # 4F floor / 3F roof brow (extends continuously to +21.55 cradling Cap 4!)
    (-22.24, +15.92),   # 5F floor / 4F roof brow (extends continuously to +15.92 cradling Cap 3!)
    (-22.32, +9.52),    # 6F floor / 5F roof brow (extends continuously to +9.52 cradling Cap 2!)
)
# Walkable / visible balcony balustrade X max per level (stops cleanly right before the stepped PV cap!)
BALCONY_RAIL_X_MAX = (
    +22.48,             # 1F (unused)
    +22.38,             # 2F full terrace balustrade
    +21.55,             # 3F full terrace balustrade (under Cap 4 solar canopy!)
    +15.90,             # 4F balcony stops right before Cap 4 (+16.30)
    +9.50,              # 5F balcony stops right before Cap 3 (+9.95)
    +2.58,              # 6F balcony stops right before Cap 2 (+3.05)
)
GLASS_X_RANGE = (
    (-17.20, +17.20),   # 1F grand glazed ground lobby & east/west lounges
    (-19.50, +16.40),   # 2F showcase apartment + west wing (east glazing at +16.40 -> 2F sun terrace!)
    (-19.50, +14.60),   # 3F sky suite + west wing (east glazing at +14.60 -> 3F sheltered veranda!)
    (-19.50, +13.20),   # 4F visual showcase apartments (fills solidly underneath Cap 3!)
    (-19.50, +7.60),    # 5F visual showcase apartments (fills solidly underneath Cap 2!)
    (-19.50, +0.20),    # 6F visual showcase penthouse (fills solidly underneath Cap 1!)
)

# 4 strictly disjoint X-interval smooth convex PV-bearing ceramic roof caps (SOLE `ceramic` user!)
# Generous bold pillow domes seated FLUSH on their continuous horizontal ribbon roof slabs!
# Guaranteed >= 0.45 m horizontal separation between consecutive caps -> ZERO XY overlap!
ROOF_CAPS = (
    dict(
        name="pv_6f_crest",
        cx=-9.95, cy=0.0, rx=12.40, ry=9.00,
        z_eave=19.580, z_apex=20.830, z_bot=19.340,
        pv_rx=11.10, pv_ry=7.75, inset=0.20, n_seg=64, rings=9,
    ),
    dict(
        name="pv_5f_cascade",
        cx=6.28, cy=0.0, rx=3.22, ry=8.95,
        z_eave=16.480, z_apex=17.440, z_bot=16.220,
        pv_rx=2.40, pv_ry=7.40, inset=0.18, n_seg=48, rings=7,
    ),
    dict(
        name="pv_4f_cascade",
        cx=12.92, cy=0.0, rx=2.98, ry=9.60,
        z_eave=13.320, z_apex=14.240, z_bot=13.060,
        pv_rx=2.18, pv_ry=7.85, inset=0.18, n_seg=48, rings=7,
    ),
    dict(
        name="pv_3f_cascade",
        cx=18.92, cy=0.0, rx=2.62, ry=8.95,
        z_eave=10.160, z_apex=11.020, z_bot=9.900,
        pv_rx=1.84, pv_ry=7.25, inset=0.16, n_seg=48, rings=7,
    ),
)

# Helical 2-flight architectural staircase (1F -> 2F -> 3F, risers <= 0.160 m!)
STAIR_WELL = Vector((-4.60, 2.00, 0.0))
STAIR_R_WELL = 1.65
STAIR_R_OUT = 1.54
STAIR_R_IN = 0.24
STAIR_START_DEG = 215.0
STAIR_END_DEG = -45.0
STAIR_RISERS_1 = 22       # (3.846 - 0.346) / 22 = 0.1591 m/riser (<= 0.165 m!)
STAIR_RISERS_2 = 20       # (7.006 - 3.846) / 20 = 0.1580 m/riser (<= 0.165 m!)
STAIR_HANDRAIL_H = 1.02
BALUSTRADE_H = 1.05
DOOR_HANDLE_H = 1.05

# Central fluted-oak elevator/service core spanning all 6 storeys
CORE_C = Vector((0.40, 3.60, 0.0))
CORE_RX = 1.85
CORE_RY = 1.18

# Front (-Y) grand lobby glazing chord & central entrance at X = 0.0
LOBBY_Y = -6.90
STONE_PIER_XS = (-8.30, 7.50)
MAIN_DOOR_W = 1.48
MAIN_DOOR_H = 2.34

# Primary entry on Step 0 front (-Y) travertine arrival cascade
PRIMARY_ENTRY = [0.0, -9.85, Z_STEP_0]

# 2F Showcase Apartment partition wall & hinged entrance door (`apt_2f_entry`)
APT_2F_WALL_X = 2.80
APT_2F_DOOR_Y = -2.20
APT_2F_DOOR_W = 1.16
APT_2F_DOOR_H = 2.26

# 2F & 3F East cascading terrace sliding glass doors (`terrace_2f_slide`, `terrace_3f_slide`)
SLIDE_2F_X = GLASS_X_RANGE[1][1]     # +15.80 m
SLIDE_2F_Y0, SLIDE_2F_Y1 = -2.60, -0.80
SLIDE_3F_X = GLASS_X_RANGE[2][1]     # +12.60 m
SLIDE_3F_Y0, SLIDE_3F_Y1 = -2.40, -0.60

# Built-in 2F Showcase Kitchen Island datum (exported for assemble_ribbon_cascade.py)
KITCHEN_CENTER = Vector((7.60, 1.35, FLOOR_Z[1]))
KITCHEN_YAW_DEG = -6.0
KITCHEN_H = 0.910


# ---------------------------------------------------------------------------
# Analytical Smooth Double-Wave Planform & Contour Helpers
# ---------------------------------------------------------------------------
def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def envelope_hy(x: float) -> float:
    """Smooth organic double-wave half-depth along X matching `delivery04` & `ribbon_cascade-clean.png`.

    West lobe bulges smoothly (~9.15 m around X=-14.5), central waist pinches gently (~7.90 m around
    X=-2.5 where the sculpted S-ribbon loops), and east lobe swells to ~10.05 m around X=+14.5
    so outer flared 2F bullnose stays dead-on exact target `Y [-10.29, +10.28]`!
    """
    base = 9.08 + 0.036 * x
    waist = -1.14 * math.exp(-((x + 2.5) / 6.2) ** 2)
    east_swell = 0.42 * math.exp(-((x - 13.8) / 6.8) ** 2)
    west_swell = 0.48 * math.exp(-((x + 14.5) / 6.5) ** 2)
    return float(max(5.5, base + waist + east_swell + west_swell))


def resample_closed_2d(pts, count: int):
    arr = np.asarray(pts, dtype="f8")
    closed = np.vstack([arr, arr[0:1]])
    ds = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    s = np.r_[0.0, np.cumsum(ds)]
    total = max(1e-6, float(s[-1]))
    targets = np.linspace(0.0, total, count, endpoint=False)
    rx = np.interp(targets, s, closed[:, 0])
    ry = np.interp(targets, s, closed[:, 1])
    return [(float(x), float(y)) for x, y in zip(rx, ry)]


def tier_contour(
    x_min: float,
    x_max: float,
    inset_y: float = 0.0,
    inset_x_w: float = 0.0,
    inset_x_e: float = 0.0,
    n_pts: int = 84,
    cap_round_w: float = 6.2,
    cap_round_e: float = 5.4,
):
    """Build a C2-smooth CCW closed contour spanning `[x_min+inset_x_w, x_max-inset_x_e]`
    whose Y silhouette follows `envelope_hy(x) - inset_y` with graceful rounded west & east noses.
    """
    x0 = x_min + inset_x_w
    x1 = x_max - inset_x_e
    span = max(2.0, x1 - x0)
    rw = min(cap_round_w, span * 0.42)
    re = min(cap_round_e, span * 0.42)
    xf_w = x0 + rw
    xf_e = x1 - re
    hy_w = max(2.0, envelope_hy(xf_w) - inset_y)
    hy_e = max(2.0, envelope_hy(xf_e) - inset_y)

    raw = []
    # 1. East rounded nose (-pi/2 -> +pi/2)
    for a in np.linspace(-0.5 * math.pi, 0.5 * math.pi, 17, endpoint=False):
        raw.append((xf_e + re * math.cos(a), hy_e * math.sin(a)))
    # 2. North (+Y) undulating wave flank (east -> west)
    for x in np.linspace(xf_e, xf_w, 24, endpoint=False):
        raw.append((float(x), max(2.0, envelope_hy(float(x)) - inset_y)))
    # 3. West rounded nose (+pi/2 -> 3*pi/2)
    for a in np.linspace(0.5 * math.pi, 1.5 * math.pi, 17, endpoint=False):
        raw.append((xf_w + rw * math.cos(a), hy_w * math.sin(a)))
    # 4. South (-Y) undulating wave flank (west -> east)
    for x in np.linspace(xf_w, xf_e, 24, endpoint=False):
        raw.append((float(x), -max(2.0, envelope_hy(float(x)) - inset_y)))

    pts = resample_closed_2d(raw, n_pts)
    # 2 gentle periodic smoothing passes for C2 fairness while strictly preserving X/Y bounds
    for _ in range(2):
        n = len(pts)
        pts = [
            (
                0.22 * pts[(k - 1) % n][0] + 0.56 * pts[k][0] + 0.22 * pts[(k + 1) % n][0],
                0.22 * pts[(k - 1) % n][1] + 0.56 * pts[k][1] + 0.22 * pts[(k + 1) % n][1],
            )
            for k in range(n)
        ]
    return resample_closed_2d(pts, n_pts)


def contour_normals_2d(pts):
    """Exact outward unit 2D normal at each vertex of a CCW closed contour."""
    n = len(pts)
    out = []
    for k in range(n):
        a = pts[(k - 1) % n]
        b = pts[(k + 1) % n]
        tx, ty = b[0] - a[0], b[1] - a[1]
        ln = max(1e-9, math.hypot(tx, ty))
        out.append(Vector((ty / ln, -tx / ln, 0.0)))
    return out


def front_y_at_x(x: float, inset: float = 0.0) -> float:
    """Smooth `-Y` outer facade line at coordinate `x`."""
    return -(envelope_hy(x) - inset)


def s_ribbon_eval(s: float, side: int = 1):
    """Evaluate 3D spine point, outward normal, and half-width of the signature sweeping S-ribbon.

    Matches `ribbon_cascade-clean.png` front (-Y) sculpture:
      - s=0.00: Launches out of the far-left sweeping ground arch foot (X=-22.52, Z=0.02)
      - s=0.14: Rises gracefully over the far-left fluted cedar cheek & glazed west lounge
      - s=0.30: Sweeps rightward across 2F lip past the left stone pier (X=-8.2, Z=4.6)
      - s=0.52: Dramatic vertical C-loop proudly protruding outside 3F/4F balconies (X=-5.4, Z=10.8)
      - s=0.76: Curves boldly UP & LEFT across 5F/6F balconies (X=-8.8 -> -14.5, Z=15.8 -> 18.8)
      - s=1.00: Merges tangentially into the overhanging 6F upper roof crown brow (X=-20.5, Z=19.45)
    """
    knots_s = np.array([0.00, 0.08, 0.18, 0.30, 0.42, 0.54, 0.66, 0.78, 0.90, 1.00], dtype=float)
    knots_x = np.array([-22.05, -20.20, -16.50, -11.30, -6.80, -5.20, -6.25, -9.60, -14.20, -17.60], dtype=float)
    knots_z = np.array([
        0.02,     # s=0.00: far-left ground arch footing
        1.85,     # s=0.08: ground arch shoulder
        3.45,     # s=0.18: crest of left ground arch into 2F lip
        4.75,     # s=0.30: sweeping rightward above left stone pier
        7.35,     # s=0.42: turning upward at 3F
        10.75,    # s=0.54: apex of rightward C-loop at 4F
        14.15,    # s=0.66: sweeping up & left at 5F
        17.05,    # s=0.78: climbing into 6F
        18.95,    # s=0.90: sweeping into 6F crown eave
        19.44,    # s=1.00: blended cleanly INSIDE overhanging 6F roof brow (zero protruding horn!)
    ], dtype=float)
    # Outward projection proud of the outer balcony lip (tucks neatly inside 6F crown at s=1.0!)
    knots_dr = np.array([0.02, 0.18, 0.36, 0.50, 0.60, 0.66, 0.62, 0.50, 0.12, -0.65], dtype=float)
    knots_hw = np.array([0.52, 0.58, 0.56, 0.52, 0.54, 0.56, 0.54, 0.48, 0.38, 0.20], dtype=float)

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

    x = float(cr_eval(knots_x, s))
    z = float(cr_eval(knots_z, s))
    dr = float(cr_eval(knots_dr, s))
    hw = float(cr_eval(knots_hw, s))

    # Follow the curved outer balcony planform on front (-Y if side>0) or rear (+Y if side<0)
    # Account for rounded west nose tapering smoothly when x < -16.2
    hy = envelope_hy(x)
    if x < -16.2:
        ux = min(0.995, (-16.2 - x) / 6.35)
        hy = envelope_hy(-16.2) * math.sqrt(max(0.04, 1.0 - ux * ux))
    y_abs = hy + dr
    y = -y_abs if side > 0 else y_abs

    # Outward horizontal normal pointing away from building facade
    eps = 0.08
    x_next = min(-5.0, x + eps)
    hy_n = envelope_hy(x_next)
    if x_next < -16.2:
        ux_n = min(0.995, (-16.2 - x_next) / 6.35)
        hy_n = envelope_hy(-16.2) * math.sqrt(max(0.04, 1.0 - ux_n * ux_n))
    dy_dx = (hy_n - hy) / max(1e-4, x_next - x)
    if side > 0:
        n_out = Vector((-dy_dx, -1.0, 0.0)).normalized()
    else:
        n_out = Vector((-dy_dx, 1.0, 0.0)).normalized()
    return Vector((x, y, z)), n_out, hw


def add_oriented_box(bm, center: Vector, u_dir: Vector, n_dir: Vector, w: float, d: float, h: float):
    u = u_dir.normalized()
    n = n_dir.normalized()
    z_bot = center.z - 0.5 * h
    ring = [
        Vector((center.x, center.y, z_bot)) + u * (du * 0.5 * w) + n * (dn * 0.5 * d)
        for du, dn in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]
    sj.prism(bm, ring, Z_AXIS * h)


def add_mullion(bm, p0, p1, half_w=0.028, half_d=0.048, normal_dir=None):
    p0, p1 = Vector(p0), Vector(p1)
    if (p1 - p0).length < 0.03:
        return
    nrm = Vector((normal_dir.x, normal_dir.y, 0.0)).normalized() if normal_dir else Vector((0.0, -1.0, 0.0))
    tang = Z_AXIS.cross(nrm).normalized()
    ring = [p0 + tang * dt + nrm * dn for dt, dn in (
        (-half_w, -half_d), (half_w, -half_d), (half_w, half_d), (-half_w, half_d)
    )]
    sj.prism(bm, ring, p1 - p0)


def add_capped_polygon(bm, pts_2d, z_val: float, face_up: bool = True, holes_2d=None):
    """Cleanly triangulate an arbitrary 2D polygon (with optional holes) at `z_val`."""
    loops_3d = [[Vector((x, y, z_val)) for x, y in pts_2d]]
    verts = [bm.verts.new((x, y, z_val)) for x, y in pts_2d]
    if holes_2d:
        for hole in holes_2d:
            loops_3d.append([Vector((x, y, z_val)) for x, y in hole])
            verts.extend(bm.verts.new((x, y, z_val)) for x, y in hole)
    for tri in tessellate_polygon(loops_3d):
        try:
            f = bm.faces.new((verts[tri[0]], verts[tri[1]], verts[tri[2]]))
        except ValueError:
            continue
        f.normal_update()
        if (face_up and f.normal.z < 0) or (not face_up and f.normal.z > 0):
            f.normal_flip()


# ---------------------------------------------------------------------------
# Materials (2K Poly Haven CC0 scans from G:/ExoluneAssets/arch-scans)
# CRITICAL: `ceramic` (`city_material="ceramic"`) is EXCLUSIVELY assigned to
# `ribbon_cascade_roof_caps` (PV-bearing roof cap shells)!
# ---------------------------------------------------------------------------
def build_cascade_materials(scans: Path):
    mats = hst.build_materials(scans)

    # 1. SOLE `ceramic` material (role=0): EXCLUSIVELY for `ribbon_cascade_roof_caps`!
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.952, 0.928, 0.888), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.07,
    )
    # 2. Seamless twin satin-ivory ribbon exoskeleton material (`teal` role=1 with rough=0.36 <= 0.65:
    #    renders bit-for-bit identically to `ceramic` in both Cycles and CityPixel.hlsl, while keeping
    #    `ribbon_cascade_roof_caps` the SOLE `ceramic` material user for clean 5-LOD PV isolation!)
    mats["ivory_ribbon"] = hst.make_pbr_material(
        "ivory_ribbon", "teal", tint=(0.952, 0.928, 0.888), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.07,
    )
    # 3. Interior warm matte plaster (also `teal` role=1 with rough=0.52 <= 0.65 -> never `ceramic`!)
    mats["plaster"] = hst.make_pbr_material(
        "interior_plaster", "teal", tint=(0.940, 0.906, 0.848), rough=0.52, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.06, tex_mix=0.14,
    )
    # 4. Signature deep architectural sea-teal concave soffits & arch undersides (rich vibrant ocean teal!)
    mats["teal"] = hst.make_pbr_material(
        "teal", "teal", tint=(0.042, 0.275, 0.295), rough=0.38, metal=0.04,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.16,
    )
    # 5. Warm golden honey-cedar fluted vertical slat piers + deep roasted-cedar shadow backing
    mats["cedar"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.86, 0.56, 0.26), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78,
    )
    mats["cedar_dark"] = hst.make_pbr_material(
        "cedar_shadow", "timber", tint=(0.42, 0.25, 0.13), rough=0.58, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.30, tex_mix=0.72,
    )
    # 6. Dressed warm sandstone ashlar limestone ground piers (2K sandstone_blocks_08)
    mats["ashlar"] = hst.make_pbr_material(
        "ashlar_stone", "stone", tint=(0.95, 0.90, 0.80), rough=0.76, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.44, tex_mix=0.82,
    )
    # 7. Buried hillside masonry plinth (2K rustic_stone_wall_02)
    mats["dark_stone"] = hst.make_pbr_material(
        "hillside_masonry", "stone", tint=(0.36, 0.34, 0.30), rough=0.86, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.52, tex_mix=0.86,
    )
    # 8. Rich dark tilled loam for perimeter balcony & terrace planter beds (2K farm_soil)
    mats["soil"] = hst.make_pbr_material(
        "planter_soil", "soil", tint=(0.56, 0.45, 0.34), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.42, tex_mix=0.86,
    )
    # 9. Warm cream-ivory sheer linen curtains
    mats["linen"] = hst.make_pbr_material(
        "linen", "linen", tint=(0.95, 0.90, 0.82), rough=0.88, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.34, tex_mix=0.50,
    )
    # 10. Warm golden-amber architectural LED ribbons, sconces, & ceiling halos
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.84, 0.54), rough=0.20, metal=0.0,
        emission=(1.0, 0.68, 0.30), emission_strength=9.5,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: SOLE `ceramic` PV-Bearing Sculpted Roof Cap Shells (4 Disjoint Convex Domes)
# ---------------------------------------------------------------------------
def build_pv_roof_caps(mats):
    """Build `ribbon_cascade_roof_caps`: 4 watertight, strictly convex, horizontally disjoint
    elliptical paraboloid ceramic roof dome shells (`pv_6f_crest`, `pv_5f_cascade`,
    `pv_4f_cascade`, `pv_3f_cascade`).

    Because this mesh is the SOLE user of `ceramic` and holds ONLY the 4 smooth roof caps,
    all 4 caps decimate with high geometric fidelity all the way to LOD4 (`ratio=0.06`),
    guaranteeing `exposed_skirt == False`, negative `sampled_skirt_z_mm`, and >= 13 mm clearance!
    """
    bm = bmesh.new()
    n_seg = 48
    n_rings = 10
    angs = np.linspace(0.0, math.tau, n_seg, endpoint=False)

    for cap in ROOF_CAPS:
        cx, cy = cap["cx"], cap["cy"]
        rx, ry = cap["rx"], cap["ry"]
        z_eave, z_apex, z_bot = cap["z_eave"], cap["z_apex"], cap["z_bot"]
        rise = z_apex - z_eave

        apex_v = bm.verts.new((cx, cy, z_apex))
        ring_v = []
        for ri in range(1, n_rings + 1):
            frac = ri / float(n_rings)
            # Slightly denser rings near outer rim for smooth brow curvature
            u = 0.20 * math.sin(frac * math.pi * 0.5) + 0.80 * frac
            # Strictly convex elliptical paraboloid dome!
            z_cur = z_eave + rise * (1.0 - u * u)
            row = [
                bm.verts.new((cx + rx * u * math.cos(a), cy + ry * u * math.sin(a), z_cur))
                for a in angs
            ]
            ring_v.append(row)

        # Apex fan
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((apex_v, ring_v[0][k], ring_v[0][kn]))
        # Concentric dome quad strips
        for ri in range(n_rings - 1):
            r0, r1 = ring_v[ri], ring_v[ri + 1]
            for k in range(n_seg):
                kn = (k + 1) % n_seg
                bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

        # Rounded sculptural bullnose brow lip + watertight flat bottom closure
        outer = ring_v[-1]
        lip_mid = [
            bm.verts.new((cx + (rx + 0.11) * math.cos(a), cy + (ry + 0.11) * math.sin(a), 0.5 * (z_eave + z_bot)))
            for a in angs
        ]
        lip_bot = [
            bm.verts.new((cx + (rx - 0.18) * math.cos(a), cy + (ry - 0.18) * math.sin(a), z_bot))
            for a in angs
        ]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((outer[k], lip_mid[k], lip_mid[kn], outer[kn]))
            bm.faces.new((lip_mid[k], lip_bot[k], lip_bot[kn], lip_mid[kn]))
        bm.faces.new(list(reversed(lip_bot)))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    shell = hst.link_mesh(
        "ribbon_cascade_roof_caps", bm, mats["shell"],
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
    print(f"Class-A ribbon_cascade_roof_caps (SOLE ceramic): {len(mesh.loop_triangles)} tris, fairing={finish_report}",
          flush=True)
    return shell, finish_report


# ---------------------------------------------------------------------------
# Stage 2: Coupled 4-Tier Cascading Photovoltaic Roof Laminates + 5-LOD Preflight
# ---------------------------------------------------------------------------
def build_pv_laminates(shell_obj, mats):
    """Fit 4 coupled monocrystalline solar PV canopies via `roof_laminate.py` and verify
    ALL 4 fields x ALL 5 LODs with both `roof_laminate.construct` AND `check_batch_lods.check_field`!"""
    import check_batch_lods as cbl

    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof_tris_lod0 = xyz[faces].astype("f8")
    roof = surface_contacts.upward_triangles(roof_tris_lod0.reshape(-1, 3))

    specs = []
    preflight_lods = []
    parts = [bmesh.new(), bmesh.new()]

    for cap in ROOF_CAPS:
        cx, cy = cap["cx"], cap["cy"]
        pv_rx, pv_ry = cap["pv_rx"], cap["pv_ry"]
        band = (cap["z_eave"] - 0.12, cap["z_apex"] + 0.45)
        step = 0.085 if pv_rx > 4.0 else 0.065
        pts = []
        for x in np.arange(cx - pv_rx - 0.15, cx + pv_rx + 0.15, step):
            for y in np.arange(cy - pv_ry - 0.15, cy + pv_ry + 0.15, step):
                if ((x - cx) / pv_rx) ** 2 + ((y - cy) / pv_ry) ** 2 > 1.0:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), cap["z_apex"] + 5.0)), -Z_AXIS, 12.0)
                if p is not None and band[0] < p.z < band[1] and n.z > 0.72:
                    pts.append([p.x, p.y, p.z])
        points = np.asarray(pts, dtype=float)
        print(f"  PV [{cap['name']}]: {len(points)} sampled dome points", flush=True)
        field = roof_laminate.fit(points, tree, band, cap["inset"], cap["n_seg"], cap["rings"])
        field["name"] = cap["name"]
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        chk0 = cbl.check_field(panel[glass].astype("f8"), panel[rim].astype("f8"), roof_tris_lod0, field)
        print(
            f"  ROOF {cap['name']} LOD0: clr={chk0['min_roof_clearance_z_mm']}mm "
            f"skirt={chk0['sampled_skirt_z_mm']}mm cuts={chk0['roof_crossings']} "
            f"passed={chk0['passed']}",
            flush=True,
        )
        if not chk0["passed"] or chk0["exposed_skirt"] or (chk0["min_roof_clearance_z_mm"] or 0.0) < 13.0:
            raise ValueError(f"PV {cap['name']} LOD0 failed check_field: {chk0}")
        preflight_lods.append({
            "field": cap["name"], "lod": 0,
            "clearance_m": float(report["clearance_guaranteed_m"]),
            "min_roof_clearance_z_mm": chk0["min_roof_clearance_z_mm"],
            "sampled_skirt_z_mm": chk0["sampled_skirt_z_mm"],
            "exposed_skirt": chk0["exposed_skirt"],
            "passed": chk0["passed"],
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

    # Inline 5-LOD decimation preflight (both cook.py ratio ladders!) using exact check_batch_lods.check_field!
    for level, ratio in ((1, 0.55), (2, 0.30), (3, 0.14), (4, 0.06)):
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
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
        lod_tris = d_xyz[d_faces].astype("f8")
        raw_lod = lod_tris.reshape(-1, 3)
        lod_tree = roof_laminate.roof_surface(raw_lod)
        lod_roof = surface_contacts.upward_triangles(raw_lod)
        for field in specs:
            p_arr, g_arr, r_arr, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
            chk = cbl.check_field(p_arr[g_arr].astype("f8"), p_arr[r_arr].astype("f8"), lod_tris, field)
            print(
                f"  ROOF preflight {field['name']:14s} LOD{level}: "
                f"clr={chk['min_roof_clearance_z_mm']}mm skirt={chk['sampled_skirt_z_mm']}mm "
                f"exposed={chk['exposed_skirt']} cuts={chk['roof_crossings']} passed={chk['passed']}",
                flush=True,
            )
            if not chk["passed"] or chk["exposed_skirt"] or (chk["min_roof_clearance_z_mm"] or 0.0) < 13.0:
                raise ValueError(f"PV {field['name']} LOD{level} failed check_field: {chk}")
            if level == 4 and (chk["sampled_skirt_z_mm"] is None or chk["sampled_skirt_z_mm"] >= 0.0):
                raise ValueError(f"PV {field['name']} LOD4 skirt not strictly negative: {chk['sampled_skirt_z_mm']}")
            preflight_lods.append({
                "field": field["name"], "lod": level,
                "clearance_m": float(rep["clearance_guaranteed_m"]),
                "min_roof_clearance_z_mm": chk["min_roof_clearance_z_mm"],
                "sampled_skirt_z_mm": chk["sampled_skirt_z_mm"],
                "exposed_skirt": chk["exposed_skirt"],
                "passed": chk["passed"],
            })
        bpy.data.objects.remove(dup, do_unlink=True)

    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects ceramic roof cap!")

    laminate = dict(
        support=shell_obj.name, cells=cells.name, edging=edging.name,
        fields=specs, preflight_lods=preflight_lods,
    )
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: Sculpted Ivory Ribbon Exoskeleton (Balconies, S-Ribbons, Ground Arches)
# ---------------------------------------------------------------------------
def build_ivory_ribbon_exoskeleton(mats):
    """Build `ribbon_ivory_exoskeleton` (visually identical satin-ivory twin of `ceramic`,
    using `ivory_ribbon` material slot so `ribbon_cascade_roof_caps` stays SOLE `ceramic` user):
      - 5 cascading bullnose cantilevered balcony ribbons (2F..6F)
      - Bold sculpted front (-Y) and rear (+Y) sweeping S-ribbons with tie-bridges
      - Sweeping parabolic far-left & far-right ground arches uniting apron to 2F prow
      - Structural scalloped edge fins framing the far-right 3F sky canopy
    """
    bm = bmesh.new()

    # 1. Five cascading cantilevered bullnose ribbon balcony slabs (2F..6F)
    for lvl_idx in range(1, 6):
        x_min, x_max = SLAB_X_RANGE[lvl_idx]
        z_top = FLOOR_Z[lvl_idx] - 0.006   # 6 mm below oak/deck -> zero z-fighting!
        z_bot = CEIL_Z[lvl_idx - 1]
        flare = 0.14 if lvl_idx == 1 else (0.06 if lvl_idx == 5 else 0.0)
        pts_out = tier_contour(x_min - flare, x_max + flare, inset_y=-flare, n_pts=72)
        nrms = contour_normals_2d(pts_out)
        # Sleek 8-point bullnose airfoil ribbon fascia profile wrapping smoothly around every tier
        sections = []
        for (px, py), n_out in zip(pts_out, nrms):
            p_out = Vector((px, py, 0.0))
            p_in = p_out - n_out * 2.10
            sections.append([
                p_in + Z_AXIS * z_top,
                p_out - n_out * 0.24 + Z_AXIS * z_top,
                p_out + n_out * 0.02 + Z_AXIS * (z_top - 0.055),
                p_out + n_out * 0.04 + Z_AXIS * (0.5 * (z_top + z_bot)),
                p_out - n_out * 0.04 + Z_AXIS * (z_bot + 0.035),
                p_out - n_out * 0.24 + Z_AXIS * (z_bot - 0.020),
                p_in + Z_AXIS * (z_bot + 0.020),
                p_in + Z_AXIS * (z_bot + 0.140),
            ])
        sj.sweep(bm, sections, loop=True, closed=True, cap=False)
        # Seal the monolithic horizontal roof deck seamlessly under & around stepped PV caps (4F/5F/6F brows!)
        if lvl_idx in (3, 4, 5):
            top_seal_xy = tier_contour(x_min - flare + 0.20, x_max + flare - 0.20, inset_y=0.20 - flare, n_pts=48)
            add_capped_polygon(bm, top_seal_xy, z_val=z_top - 0.004, face_up=True)

    # 2. Sweeping Sculptural Far-Left & Far-Right Parabolic Ground Arches (1F -> 2F prow)
    #    Left arch sweeps out of X=-22.56, Z=0 up into the 2F ribbon lip & S-ribbon launch;
    #    Right arch sweeps boldly from X=+22.56, Z=0 up into the far-right 2F cantilevered prow!
    def build_ground_arch(x_foot: float, x_crest: float, side_y_sign: float, flip_x: bool):
        n_st = 18
        secs = []
        for i in range(n_st):
            t = i / float(n_st - 1)
            # Smooth parabolic arch rising from ground (Z=-0.02) up to 2F ribbon mid (Z=3.70)
            x = x_foot + (x_crest - x_foot) * (t ** 1.25)
            z = -0.02 + (FLOOR_Z[1] - 0.14) * math.sin(t * math.pi * 0.5)
            # Follow outer rounded nose planform
            ux = min(0.992, max(0.0, (abs(x) - 16.2) / 6.38))
            hy_base = envelope_hy(-16.2 if x < 0 else 16.2)
            hy = hy_base * math.sqrt(max(0.06, 1.0 - ux * ux))
            y = side_y_sign * (hy - 0.06)
            n_out = Vector(((-1.0 if x < 0 else 1.0) * ux, side_y_sign * math.sqrt(max(0.04, 1.0 - ux * ux)), 0.0)).normalized()
            tang_xy = Vector((-n_out.y, n_out.x, 0.0)).normalized()
            # Arch cross-section: thick sculptural parabolic haunch tapering gracefully into 2F ribbon lip
            w_t = 0.72 + 0.28 * (1.0 - t)
            d_n = 0.34 + 0.16 * (1.0 - t)
            c = Vector((x, y, z))
            ring = []
            for k in range(8):
                a = k * math.tau / 8.0
                ca, sa = math.cos(a), math.sin(a)
                sx = math.copysign(abs(ca) ** 0.75, ca)
                sy = math.copysign(abs(sa) ** 0.75, sa)
                ring.append(c + tang_xy * (w_t * sx) + n_out * (d_n * sy))
            secs.append(ring)
        sj.sweep(bm, secs, loop=False, closed=True, cap=True)

    # Four sculptural sweeping ground arch haunches (front-left, front-right, rear-left, rear-right)
    # Plus broad curving nose cowls wrapping around the far-west (-22.56) & far-east (+22.56) prows!
    for y_sgn in (-1.0, 1.0):
        build_ground_arch(-21.85, -15.60, y_sgn, flip_x=False)
        build_ground_arch(+21.85, +15.80, y_sgn, flip_x=True)

    # Sculpted sweeping parabolic nose blades at extreme west (-22.52) & east (+22.52) tips
    for x_tip, x_dir in ((-22.52, -1.0), (+22.52, +1.0)):
        secs = []
        for i in range(14):
            t = i / 13.0
            z = -0.02 + (FLOOR_Z[1] - 0.08) * t
            # Flared sweeping parabolic prow curving outward as it rises to 2F balcony prow!
            x = x_tip - x_dir * (0.45 * (1.0 - t) ** 1.8)
            hw_y = 2.65 + 3.40 * (t ** 1.45)
            d_x = 0.52 + 0.34 * (t ** 1.3)
            c = Vector((x - x_dir * (d_x * 0.5), 0.0, z))
            ring = []
            for k in range(10):
                a = k * math.tau / 10.0
                ca, sa = math.cos(a), math.sin(a)
                ring.append(c + Vector((x_dir * d_x * 0.5 * ca, hw_y * sa, 0.0)))
            secs.append(ring)
        sj.sweep(bm, secs, loop=False, closed=True, cap=True)

    # 3. Bold Sculpted Sweeping S-Ribbons (Hero Front -Y + Complementary Rear +Y!)
    n_rib = 44
    s_vals = np.linspace(0.0, 1.0, n_rib)
    for side in (1, -1):
        spine = [s_ribbon_eval(float(s), side=side) for s in s_vals]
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
            end_taper = min(1.0, i / 4.0) * min(1.0, (n_rib - 1 - i) / 4.0)
            t_in = 0.28 * (0.45 + 0.55 * end_taper)
            t_out = 0.20 * (0.35 + 0.65 * end_taper)
            ring = []
            for k in range(10):
                a = k * math.tau / 10.0
                ca, sa = math.cos(a), math.sin(a)
                sx = math.copysign(abs(ca) ** 0.72, ca)
                sy = math.copysign(abs(sa) ** 0.72, sa)
                rn = t_out * sy if sy >= 0 else t_in * sy
                pt = p + bino * (half_w * sx) + n_loc * rn
                # Strictly clamp top flush below 6F crown eave, ground Z >= 0.0, and X/Y within target bounds!
                if s_cur > 0.84 and pt.z > ROOF_CAPS[0]["z_eave"] - 0.04:
                    pt.z = ROOF_CAPS[0]["z_eave"] - 0.04
                if s_cur < 0.08 and pt.z < 0.0:
                    pt.z = 0.0
                pt.x = max(-22.55, min(22.55, pt.x))
                pt.y = max(-10.26, min(10.26, pt.y))
                ring.append(pt)
            rib_secs.append(ring)
        sj.sweep(bm, rib_secs, loop=False, closed=True, cap=True)

        # Clean structural ivory tie-bridges anchoring S-ribbon into 2F..5F balcony lips
        for s_cross in (0.24, 0.44, 0.64, 0.82):
            p, n_out, _ = s_ribbon_eval(s_cross, side=side)
            nearest_lvl = min(range(1, 6), key=lambda k: abs(FLOOR_Z[k] - 0.16 - p.z))
            z_slab = FLOOR_Z[nearest_lvl] - 0.16
            if abs(z_slab - p.z) < 0.90:
                tang_xy = Z_AXIS.cross(n_out).normalized()
                b_secs = []
                for f in (0.0, 0.5, 1.0):
                    q = Vector((p.x, p.y, z_slab)) - n_out * (0.85 * (1.0 - f))
                    q.z = z_slab + (p.z - z_slab) * (f * f)
                    bw = 0.44 - 0.12 * f
                    bh = 0.15
                    b_secs.append([
                        q + tang_xy * (-bw) + Z_AXIS * (-bh),
                        q + tang_xy * (bw) + Z_AXIS * (-bh),
                        q + tang_xy * (bw) + Z_AXIS * (bh),
                        q + tang_xy * (-bw) + Z_AXIS * (bh),
                    ])
                sj.sweep(bm, b_secs, loop=False, closed=True, cap=True)

    # 4. Sleek dark-bronze structural perimeter columns cleanly grounding the 3F east canopy overhang
    #    (monolithic 4F roof slab already carries Cap 4 continuously with zero floating fins!)
    #    Keep ribbon_ivory_exoskeleton pure, fluid, and organic!

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = hst.link_mesh(
        "ribbon_ivory_exoskeleton", bm, mats["ivory_ribbon"],
        smooth=True, sharp_deg=44.0, uv_scale=0.30,
    )
    return obj


# ---------------------------------------------------------------------------
# Stage 4: 6-Tier Facade Glazing, Fluted Cedar Piers, Ashlar Stone Piers,
#          Teal Soffits, Continuous Edge LEDs, Balustrades, Planters & 4 Doors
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
    planter_beds = []

    # ------------------------------------------------------------------
    # A. Deep Sea-Teal Concave Soffit Undersides & Warm Recessed Edge LEDs
    #    Under EVERY cantilevered ribbon tier (2F..6F), all 4 roof caps,
    #    AND sculpted concave sea-teal underbellies on BOTH sweeping ground arches!
    # ------------------------------------------------------------------
    for lvl_idx in range(1, 6):
        x_min, x_max = SLAB_X_RANGE[lvl_idx]
        flare = 0.14 if lvl_idx == 1 else (0.06 if lvl_idx == 5 else 0.0)
        z_sof = CEIL_Z[lvl_idx - 1]
        pts_out = tier_contour(x_min - flare, x_max + flare, inset_y=-flare, n_pts=44)
        nrms = contour_normals_2d(pts_out)
        sof_in_v, sof_mid_v, sof_out_v = [], [], []
        led_secs = []
        for (px, py), n_out in zip(pts_out, nrms):
            p_out = Vector((px, py, 0.0))
            p_rim = p_out - n_out * 0.20
            p_mid = p_out - n_out * 1.05
            p_in = p_out - n_out * 2.15
            # Graceful concave upward-coved teal soffit clearly visible from street & 3/4 angles!
            sof_out_v.append(bm_teal.verts.new(p_rim + Z_AXIS * (z_sof - 0.036)))
            sof_mid_v.append(bm_teal.verts.new(p_mid + Z_AXIS * (z_sof + 0.045)))
            sof_in_v.append(bm_teal.verts.new(p_in + Z_AXIS * (z_sof + 0.006)))
            p_led = p_out - n_out * 0.11
            led_secs.append([
                p_led - n_out * 0.034 + Z_AXIS * (z_sof - 0.044),
                p_led + n_out * 0.034 + Z_AXIS * (z_sof - 0.044),
                p_led + n_out * 0.034 + Z_AXIS * (z_sof - 0.022),
                p_led - n_out * 0.034 + Z_AXIS * (z_sof - 0.022),
            ])
        n_s = len(pts_out)
        for k in range(n_s):
            kn = (k + 1) % n_s
            bm_teal.faces.new((sof_out_v[k], sof_mid_v[k], sof_mid_v[kn], sof_out_v[kn]))
            bm_teal.faces.new((sof_mid_v[k], sof_in_v[k], sof_in_v[kn], sof_mid_v[kn]))
        sj.sweep(bm_led, led_secs, loop=True, closed=True, cap=False)

    # Signature sculptural deep sea-teal concave underbelly coves inside far-left & far-right ground arches!
    for x_sign in (-1.0, 1.0):
        for y_sign in (-1.0, 1.0):
            n_u = 11
            v_ext, v_int = [], []
            for i in range(n_u):
                t = i / float(n_u - 1)
                x = x_sign * (21.65 - 5.30 * (t ** 1.15))
                ux = min(0.96, max(0.0, (abs(x) - 16.2) / 6.35))
                hy_ext = envelope_hy(x_sign * 16.2) * math.sqrt(max(0.08, 1.0 - ux * ux)) - 0.18
                hy_int = max(2.2, hy_ext - 1.35)
                z_arch = 0.45 + (CEIL_Z[0] - 0.47) * math.sin(t * math.pi * 0.5)
                v_ext.append(bm_teal.verts.new((x, y_sign * hy_ext, z_arch)))
                v_int.append(bm_teal.verts.new((x, y_sign * hy_int, z_arch + 0.16 * (1.0 - t))))
            for i in range(n_u - 1):
                bm_teal.faces.new((v_ext[i], v_int[i], v_int[i + 1], v_ext[i + 1]))

    # Deep sea-teal concave soffit & warm golden edge LED ring underneath 6F crown overhang (Cap 1)!
    # (Caps 2, 3, 4 sit flush atop continuous horizontal 5F/4F/3F ribbon slabs which already carry teal coves!)
    angs_cap = np.linspace(0.0, math.tau, 44, endpoint=False)
    cap0 = ROOF_CAPS[0]
    cx, cy, rx, ry, z_sof = cap0["cx"], cap0["cy"], cap0["rx"], cap0["ry"], cap0["z_bot"] - 0.008
    sof_in_v, sof_mid_v, sof_out_v = [], [], []
    led_secs = []
    for a in angs_cap:
        ca, sa = math.cos(a), math.sin(a)
        p_rim = Vector((cx + (rx - 0.18) * ca, cy + (ry - 0.18) * sa, 0.0))
        p_mid = Vector((cx + (rx - 1.15) * ca, cy + (ry - 1.15) * sa, 0.0))
        p_in = Vector((cx + (rx - 2.35) * ca, cy + (ry - 2.35) * sa, 0.0))
        n_out = Vector((ca / rx, sa / ry, 0.0)).normalized()
        sof_out_v.append(bm_teal.verts.new(p_rim + Z_AXIS * (z_sof - 0.032)))
        sof_mid_v.append(bm_teal.verts.new(p_mid + Z_AXIS * (z_sof + 0.055)))
        sof_in_v.append(bm_teal.verts.new(p_in + Z_AXIS * (z_sof + 0.008)))
        p_led = Vector((cx + (rx - 0.06) * ca, cy + (ry - 0.06) * sa, 0.0))
        led_secs.append([
            p_led - n_out * 0.034 + Z_AXIS * (z_sof - 0.042),
            p_led + n_out * 0.034 + Z_AXIS * (z_sof - 0.042),
            p_led + n_out * 0.034 + Z_AXIS * (z_sof - 0.018),
            p_led - n_out * 0.034 + Z_AXIS * (z_sof - 0.018),
        ])
    n_c = len(angs_cap)
    for k in range(n_c):
        kn = (k + 1) % n_c
        bm_teal.faces.new((sof_out_v[k], sof_mid_v[k], sof_mid_v[kn], sof_out_v[kn]))
        bm_teal.faces.new((sof_mid_v[k], sof_in_v[k], sof_in_v[kn], sof_mid_v[kn]))
    sj.sweep(bm_led, led_secs, loop=True, closed=True, cap=False)

    # Glowing golden-amber LED strips tracing BOTH sweeping S-ribbons & far-right ground arch!
    for side in (1, -1):
        s_vals = np.linspace(0.03, 0.96, 36)
        spine = [s_ribbon_eval(float(s), side=side) for s in s_vals]
        l_secs = []
        for i, (p, n_out, half_w) in enumerate(spine):
            p_prev = spine[max(0, i - 1)][0]
            p_next = spine[min(len(spine) - 1, i + 1)][0]
            tang = (p_next - p_prev).normalized()
            bino = n_out.cross(tang).normalized()
            if bino.z < 0:
                bino = -bino
            q = p - bino * (half_w * 0.88) + n_out * 0.05
            l_secs.append([
                q - n_out * 0.024 - bino * 0.016,
                q + n_out * 0.024 - bino * 0.016,
                q + n_out * 0.024 + bino * 0.016,
                q - n_out * 0.024 + bino * 0.016,
            ])
        sj.sweep(bm_led, l_secs, loop=False, closed=True, cap=True)

    # Far-right sweeping ground arch LED outline (front & rear!)
    for y_sgn in (-1.0, 1.0):
        ra_secs = []
        for i in range(16):
            t = i / 15.0
            x = 22.05 - 6.10 * (t ** 1.25)
            z = 0.08 + (FLOOR_Z[1] - 0.24) * math.sin(t * math.pi * 0.5)
            ux = min(0.992, max(0.0, (abs(x) - 16.2) / 6.38))
            hy = envelope_hy(16.2) * math.sqrt(max(0.06, 1.0 - ux * ux))
            p = Vector((x, y_sgn * (hy - 0.14), z))
            n_out = Vector((ux, y_sgn * math.sqrt(max(0.04, 1.0 - ux * ux)), 0.0)).normalized()
            ra_secs.append([
                p - n_out * 0.024 - Z_AXIS * 0.022,
                p + n_out * 0.024 - Z_AXIS * 0.022,
                p + n_out * 0.024 + Z_AXIS * 0.022,
                p - n_out * 0.024 + Z_AXIS * 0.022,
            ])
        sj.sweep(bm_led, ra_secs, loop=False, closed=True, cap=True)

    # ------------------------------------------------------------------
    # B. Ground Floor (1F): Dressed Sandstone Ashlar Piers + Sconces +
    #    Fluted Cedar Cheeks + Grand Curved Lobby Glazing + `main_entry`
    # ------------------------------------------------------------------
    z_l1_bot = Z_APRON
    z_l1_top = CEIL_Z[0] + 0.02
    z_l1_h = z_l1_top - z_l1_bot

    # 4 monumental dressed sandstone ashlar piers (2 front -Y, 2 rear +Y) + glowing bronze sconces!
    for y_sign in (-1.0, 1.0):
        out_n = Vector((0.0, y_sign, 0.0))
        u_dir = Vector((1.0, 0.0, 0.0))
        for x_pier in STONE_PIER_XS:
            y_pier = y_sign * (abs(LOBBY_Y) + 0.24)
            c_pier = Vector((x_pier, y_pier, z_l1_bot + 0.5 * z_l1_h))
            add_oriented_box(bm_ashlar, c_pier, u_dir, out_n, w=1.54, d=0.84, h=z_l1_h)
            # Crisp dark-teal reveal top & base collars
            add_oriented_box(bm_teal, Vector((x_pier, y_pier, z_l1_top - 0.03)), u_dir, out_n, w=1.58, d=0.88, h=0.06)
            # Bi-directional bronze architectural sconce at eye height (Z = 2.00 m)
            sc_p = Vector((x_pier, y_pier + y_sign * 0.46, 2.00))
            add_oriented_box(bm_frame, sc_p, u_dir, out_n, w=0.15, d=0.10, h=0.38)
            add_oriented_box(bm_led, sc_p + Z_AXIS * 0.20, u_dir, out_n, w=0.13, d=0.08, h=0.045)
            add_oriented_box(bm_led, sc_p - Z_AXIS * 0.20, u_dir, out_n, w=0.13, d=0.08, h=0.045)

    # Far-left & far-right fluted vertical honey-cedar curved cheeks tucked inside the ground arches!
    for x_sign in (-1.0, 1.0):
        for y_sign in (-1.0, 1.0):
            xs_c = np.linspace(x_sign * 16.50, x_sign * 19.60, 12)
            for xc in xs_c:
                ux = min(0.95, max(0.0, (abs(xc) - 16.2) / 6.35))
                hy = envelope_hy(x_sign * 16.2) * math.sqrt(max(0.10, 1.0 - ux * ux)) - 1.15
                p_c = Vector((float(xc), y_sign * hy, z_l1_bot + 0.5 * z_l1_h))
                n_out = Vector((x_sign * ux * 0.6, y_sign, 0.0)).normalized()
                tang = Z_AXIS.cross(n_out).normalized()
                add_oriented_box(bm_cedar, p_c + n_out * 0.09, tang, n_out, w=0.14, d=0.085, h=z_l1_h - 0.04)
            # Solid roasted-cedar curved backing wall closing the cheek weather-tight
            b_secs = []
            for xc in np.linspace(x_sign * 16.35, x_sign * 19.70, 6):
                ux = min(0.95, max(0.0, (abs(xc) - 16.2) / 6.35))
                hy = envelope_hy(x_sign * 16.2) * math.sqrt(max(0.10, 1.0 - ux * ux)) - 1.18
                p_b = Vector((float(xc), y_sign * hy, 0.0))
                n_out = Vector((x_sign * ux * 0.6, y_sign, 0.0)).normalized()
                b_secs.append([
                    p_b - n_out * 0.16 + Z_AXIS * z_l1_bot,
                    p_b + n_out * 0.04 + Z_AXIS * z_l1_bot,
                    p_b + n_out * 0.04 + Z_AXIS * z_l1_top,
                    p_b - n_out * 0.16 + Z_AXIS * z_l1_top,
                ])
            sj.sweep(bm_cedar_back, b_secs, loop=False, closed=True, cap=True)

    # Front (-Y) grand lobby curtain wall across X in [-16.60 .. +16.60] at Y = LOBBY_Y = -6.90
    # Center section between stone piers: [-7.53 .. +6.73] with centered `main_entry` at [-0.74 .. +0.74]!
    out_south = Vector((0.0, -1.0, 0.0))
    front_segments = [
        # West ground lounge glazing (west of left stone pier)
        [-16.60, -14.70, -12.80, -10.90, -9.07],
        # Central grand lobby glazing (between the two stone piers, with main_entry at index 3!)
        [-7.53, -5.60, -3.65, -1.80, -MAIN_DOOR_W * 0.5, MAIN_DOOR_W * 0.5, 2.30, 4.50, 6.73],
        # East ground dining/lounge glazing (east of right stone pier)
        [8.27, 10.35, 12.45, 14.55, 16.60],
    ]
    z_door_top = z_l1_bot + MAIN_DOOR_H
    for seg_i, xs in enumerate(front_segments):
        w_seg = xs[-1] - xs[0]
        cx_seg = 0.5 * (xs[0] + xs[-1])
        add_oriented_box(bm_frame, Vector((cx_seg, LOBBY_Y, z_l1_top - 0.035)), Vector((1, 0, 0)), out_south,
                         w=w_seg + 0.14, d=0.14, h=0.09)
        add_oriented_box(bm_frame, Vector((cx_seg, LOBBY_Y, z_l1_bot + 0.025)), Vector((1, 0, 0)), out_south,
                         w=w_seg + 0.14, d=0.14, h=0.05)
        for xk in xs:
            add_mullion(bm_frame, (xk, LOBBY_Y, z_l1_bot), (xk, LOBBY_Y, z_l1_top),
                        half_w=0.038, half_d=0.064, normal_dir=out_south)
        for bi in range(len(xs) - 1):
            x0, x1 = xs[bi], xs[bi + 1]
            if seg_i == 1 and bi == 4:
                # Central entrance portal bay (`main_entry` interactive door + upper transom glass!)
                add_oriented_box(bm_frame, Vector((0.0, LOBBY_Y, z_door_top + 0.03)), Vector((1, 0, 0)), out_south,
                                 w=MAIN_DOOR_W + 0.10, d=0.13, h=0.065)
                # Brushed stainless threshold plate flush with apron/oak
                add_oriented_box(bm_steel, Vector((0.0, LOBBY_Y, z_l1_bot + 0.008)), Vector((1, 0, 0)), out_south,
                                 w=MAIN_DOOR_W + 0.16, d=0.30, h=0.014)
                # Signature sculptural dark-bronze arched eyebrow frame over main_entry (matching clean image!)
                arch_pts = []
                for ak in range(13):
                    ang = math.pi * (ak / 12.0)
                    ax = (MAIN_DOOR_W * 0.5 + 0.08) * math.cos(ang)
                    az = z_door_top + 0.04 + 0.62 * math.sin(ang)
                    arch_pts.append(Vector((ax, LOBBY_Y - 0.05, az)))
                for a_p, b_p in zip(arch_pts, arch_pts[1:]):
                    hst.add_beam(bm_frame, a_p, b_p, 0.048, 0.055)
                # Transom clear glass above main_entry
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

    # --- INTERACTIVE DOOR #1: `main_entry` (1F -Y Hinged Cedar & Glass Lobby Portal) ---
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
    add_oriented_box(bm_d1_wood, d1_c + Vector((dw1 * 0.24, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.38, 0.058, dh1 - 0.18)
    for sign in (-1.0, 1.0):
        add_oriented_box(bm_d1_led, d1_c + Vector((dw1 * 0.04, sign * 0.034, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.018, 0.008, dh1 - 0.24)
        hx = -dw1 * 0.26
        add_oriented_box(bm_d1_steel, d1_c + Vector((hx, sign * 0.072, DOOR_HANDLE_H)), Vector((1, 0, 0)), out_south, 0.022, 0.020, 0.68)
        for dz in (-0.25, 0.25):
            add_oriented_box(bm_d1_steel, d1_c + Vector((hx, sign * 0.048, DOOR_HANDLE_H + dz)), Vector((1, 0, 0)), out_south, 0.016, 0.048, 0.016)
    bm_d1_glass.faces.new((
        bm_d1_glass.verts.new(d1_c + Vector((-dw1 * 0.41, 0.0, 0.12))),
        bm_d1_glass.verts.new(d1_c + Vector((dw1 * 0.03, 0.0, 0.12))),
        bm_d1_glass.verts.new(d1_c + Vector((dw1 * 0.03, 0.0, dh1 - 0.10))),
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
        "swing_deg": -94.0,  # Swings cleanly inward (+Y) into lobby!
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[-round(MAIN_DOOR_W * 0.5, 4), round(LOBBY_Y, 4)], [round(MAIN_DOOR_W * 0.5, 4), round(LOBBY_Y, 4)]],
        "z_range": [round(z_l1_bot, 3), round(z_door_top, 3)],
        "interact_radius": 2.6, "sky_vis": 0.78, "warm_lamp": 0.35, "ao": 0.90,
    })

    # Rear (+Y) matching 1F panoramic glazed curtain wall between rear stone piers
    out_north = Vector((0.0, 1.0, 0.0))
    for xs in front_segments:
        w_seg = xs[-1] - xs[0]
        cx_seg = 0.5 * (xs[0] + xs[-1])
        add_oriented_box(bm_frame, Vector((cx_seg, -LOBBY_Y, z_l1_top - 0.035)), Vector((1, 0, 0)), out_north,
                         w=w_seg + 0.14, d=0.14, h=0.09)
        add_oriented_box(bm_frame, Vector((cx_seg, -LOBBY_Y, z_l1_bot + 0.025)), Vector((1, 0, 0)), out_north,
                         w=w_seg + 0.14, d=0.14, h=0.05)
        for xk in xs:
            add_mullion(bm_frame, (xk, -LOBBY_Y, z_l1_bot), (xk, -LOBBY_Y, z_l1_top),
                        half_w=0.034, half_d=0.058, normal_dir=out_north)
        for bi in range(len(xs) - 1):
            x0, x1 = xs[bi], xs[bi + 1]
            bm_glass.faces.new((
                bm_glass.verts.new((x1 - 0.03, -LOBBY_Y, z_l1_bot + 0.04)),
                bm_glass.verts.new((x0 + 0.03, -LOBBY_Y, z_l1_bot + 0.04)),
                bm_glass.verts.new((x0 + 0.03, -LOBBY_Y, z_l1_top - 0.06)),
                bm_glass.verts.new((x1 - 0.03, -LOBBY_Y, z_l1_top - 0.06)),
            ))

    # East & West 1F curved end-walls closing the ground enclosure seamlessly inside the arches
    for x_sign in (-1.0, 1.0):
        x_end = x_sign * 16.60
        out_x = Vector((x_sign, 0.0, 0.0))
        ys_end = np.linspace(-LOBBY_Y, LOBBY_Y, 7) if x_sign < 0 else np.linspace(LOBBY_Y, -LOBBY_Y, 7)
        for yk in ys_end:
            add_mullion(bm_frame, (x_end, float(yk), z_l1_bot), (x_end, float(yk), z_l1_top),
                        half_w=0.032, half_d=0.055, normal_dir=out_x)
        add_oriented_box(bm_frame, Vector((x_end, 0.0, z_l1_top - 0.035)), Vector((0, 1, 0)), out_x,
                         w=2.0 * abs(LOBBY_Y) + 0.14, d=0.14, h=0.09)
        add_oriented_box(bm_frame, Vector((x_end, 0.0, z_l1_bot + 0.025)), Vector((0, 1, 0)), out_x,
                         w=2.0 * abs(LOBBY_Y) + 0.14, d=0.14, h=0.05)
        for k in range(len(ys_end) - 1):
            y0, y1 = float(ys_end[k]), float(ys_end[k + 1])
            bm_glass.faces.new((
                bm_glass.verts.new((x_end, y0, z_l1_bot + 0.04)),
                bm_glass.verts.new((x_end, y1, z_l1_bot + 0.04)),
                bm_glass.verts.new((x_end, y1, z_l1_top - 0.06)),
                bm_glass.verts.new((x_end, y0, z_l1_top - 0.06)),
            ))

    # ------------------------------------------------------------------
    # C. Upper 5 Storeys (2F..6F): Cascading Terrace Decks, Fluted Cedar Piers,
    #    Planar-per-Bay Panoramic Glazing, Interactive East Terrace Sliding Doors
    #    (2F & 3F), Continuous 1.05 m Glass Balustrades, & Perimeter Planters
    # ------------------------------------------------------------------
    for lvl_idx in range(1, 6):
        zf = FLOOR_Z[lvl_idx]
        zc = CEIL_Z[lvl_idx]
        fh = zc - zf
        xs_min = SLAB_X_RANGE[lvl_idx][0]
        xs_max = BALCONY_RAIL_X_MAX[lvl_idx]   # Terrace deck & balustrade stop cleanly right before stepped PV cap!
        xg_min, xg_max = GLASS_X_RANGE[lvl_idx]
        flare = 0.14 if lvl_idx == 1 else (0.06 if lvl_idx == 5 else 0.0)

        # 1. Single-sided upward warm timber balcony + cascading east terrace deck!
        deck_outer = tier_contour(xs_min - flare + 0.24, xs_max + flare - 0.24, inset_y=0.24 - flare, n_pts=64)
        glass_loop = tier_contour(xg_min, xg_max, inset_y=2.05, n_pts=60, cap_round_w=4.8, cap_round_e=3.2)
        # Flatten the east glazing wall on 2F & 3F into a crisp straight planar bay so the interactive
        # sliding terrace doors (`terrace_2f_slide`, `terrace_3f_slide`) glide on a true straight track!
        if lvl_idx in (1, 2):
            sx_e = SLIDE_2F_X if lvl_idx == 1 else SLIDE_3F_X
            gl_clean = []
            for gx, gy in glass_loop:
                if gx > sx_e - 0.45 and abs(gy) < 4.5:
                    gl_clean.append((sx_e, gy))
                else:
                    gl_clean.append((min(gx, sx_e), gy))
            glass_loop = gl_clean

        # Exterior deck ring = `deck_outer` minus interior `glass_loop` hole (zero overlap with interior oak!)
        add_capped_polygon(bm_balc_deck, deck_outer, z_val=zf - 0.002, face_up=True,
                           holes_2d=[list(reversed(glass_loop))])

        # 2. Panoramic planar-per-bay glazing + rhythmic vertical fluted honey-cedar piers!
        #    Determine which segments of `glass_loop` become fluted cedar piers vs clear glass vs sliding door!
        gl_n = len(glass_loop)
        # Cedar pier X centers matching `ribbon_cascade-clean.png` rhythm (kept strictly off east sliding doors!)
        cedar_x_targets = [-13.4, -7.8, -1.6, 4.4, 9.6]

        def is_cedar_seg(p0, p1):
            mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
            if abs(my) < 4.8:
                return False  # Keep west & east panoramic end arcs + sliding doors 100% open glass!
            for tx in cedar_x_targets:
                if abs(mx - tx) < 1.05 and tx < xg_max - 1.8:
                    return True
            return False

        # On 2F & 3F, inject exact planar straight east terrace glazing bay containing the sliding door!
        # Build perimeter mullions, headers, sills, cedar piers, and planar glass quads
        top_r, bot_r = [], []
        gl_nrms = contour_normals_2d(glass_loop)

        # Separate straight east door wall on 2F/3F from curved remainder for exact door-frame precision
        if lvl_idx in (1, 2):
            sx_e = SLIDE_2F_X if lvl_idx == 1 else SLIDE_3F_X
            sy0, sy1 = (SLIDE_2F_Y0, SLIDE_2F_Y1) if lvl_idx == 1 else (SLIDE_3F_Y0, SLIDE_3F_Y1)
            # Filter out glass_loop segments that lie on the east straight door span `x >= sx_e - 0.15, y in [-4.2, +4.2]`
            east_ys = [-4.20, sy0, sy1, 1.40, 4.20]
            out_east = Vector((1.0, 0.0, 0.0))
            add_oriented_box(bm_frame, Vector((sx_e, 0.0, zc - 0.02)), Vector((0, 1, 0)), out_east,
                             w=8.48, d=0.12, h=0.07)
            add_oriented_box(bm_frame, Vector((sx_e, 0.0, zf + 0.02)), Vector((0, 1, 0)), out_east,
                             w=8.48, d=0.12, h=0.05)
            for yk in east_ys:
                add_mullion(bm_frame, (sx_e, yk, zf - 0.01), (sx_e, yk, zc + 0.02),
                            half_w=0.030, half_d=0.052, normal_dir=out_east)
            for bi in range(len(east_ys) - 1):
                y0, y1 = east_ys[bi], east_ys[bi + 1]
                p0_s = Vector((sx_e, y0, 0.0))
                p1_s = Vector((sx_e, y1, 0.0))
                if bi == 1:
                    # Interactive Sliding Glass Terrace Door (`terrace_2f_slide` / `terrace_3f_slide`)!
                    z_sd_top = zf + 2.32
                    add_oriented_box(bm_frame, Vector((sx_e, 0.5 * (y0 + y1), z_sd_top + 0.025)),
                                     Vector((0, 1, 0)), out_east, w=(y1 - y0) + 0.06, d=0.11, h=0.055)
                    bm_glass.faces.new((
                        bm_glass.verts.new((sx_e, y0 + 0.02, z_sd_top + 0.05)),
                        bm_glass.verts.new((sx_e, y1 - 0.02, z_sd_top + 0.05)),
                        bm_glass.verts.new((sx_e, y1 - 0.02, zc - 0.04)),
                        bm_glass.verts.new((sx_e, y0 + 0.02, zc - 0.04)),
                    ))
                    for d_tr in (-0.055, 0.055):
                        hst.add_beam(bm_steel, Vector((sx_e + d_tr, y0, zf + 0.004)),
                                     Vector((sx_e + d_tr, y1, zf + 0.004)), 0.012, 0.004)
                    door_id = f"terrace_{lvl_idx + 1}f_slide"
                    bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                        p0_s, p1_s, zf, z_sd_top, out_east, track_offset=-0.055,
                        handle_height=DOOR_HANDLE_H, handle_side=0.22,
                    )
                    s_piv = Vector((sx_e, y0, zf))
                    s_yaw = math.pi * 0.5  # Local +X points along +Y (from y0 to y1)
                    s_slide = Vector((0.0, (y1 - y0) * 0.94, 0.0))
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
                        "barrier": [[round(sx_e, 4), round(y0, 4)], [round(sx_e, 4), round(y1, 4)]],
                        "z_range": [round(zf, 3), round(z_sd_top, 3)],
                        "interact_radius": 2.6, "sky_vis": 0.80, "warm_lamp": 0.30, "ao": 0.90,
                    })
                else:
                    bm_glass.faces.new((
                        bm_glass.verts.new((sx_e, y0 + 0.02, zf + 0.03)),
                        bm_glass.verts.new((sx_e, y1 - 0.02, zf + 0.03)),
                        bm_glass.verts.new((sx_e, y1 - 0.02, zc - 0.04)),
                        bm_glass.verts.new((sx_e, y0 + 0.02, zc - 0.04)),
                    ))

        # Build continuous swept bronze header & sill rails around the glazing loop (crisp & lean!)
        h_secs, s_secs = [], []
        for (px, py), n0 in zip(glass_loop, gl_nrms):
            vp = Vector((px, py, 0.0))
            h_secs.append([vp + n0 * dn + Z_AXIS * (zc + dz) for dn, dz in ((-0.048, -0.048), (0.048, -0.048), (0.048, 0.018), (-0.048, 0.018))])
            s_secs.append([vp + n0 * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.048, -0.012), (0.048, -0.012), (0.048, 0.036), (-0.048, 0.036))])
        sj.sweep(bm_frame, h_secs, loop=True, closed=True, cap=False)
        sj.sweep(bm_frame, s_secs, loop=True, closed=True, cap=False)

        for k in range(gl_n):
            p0 = glass_loop[k]
            p1 = glass_loop[(k + 1) % gl_n]
            n0 = gl_nrms[k]
            v0 = Vector((p0[0], p0[1], 0.0))
            v1 = Vector((p1[0], p1[1], 0.0))
            seg_v = v1 - v0
            seg_len = seg_v.length
            if seg_len < 0.05:
                continue

            # Skip segments already built by the exact straight east terrace sliding-door bay on 2F/3F
            if lvl_idx in (1, 2):
                sx_e = SLIDE_2F_X if lvl_idx == 1 else SLIDE_3F_X
                mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                if mx > sx_e - 0.25 and -4.25 <= my <= 4.25:
                    continue

            tang = seg_v / seg_len
            n_seg = Vector((tang.y, -tang.x, 0.0)).normalized()
            if is_cedar_seg(p0, p1):
                # Solid warm roasted-cedar backing + bold beveled honey-cedar vertical flutes!
                mid = 0.5 * (v0 + v1) + Z_AXIS * (zf + 0.5 * fh)
                add_oriented_box(bm_cedar_back, mid - n_seg * 0.04, tang, n_seg, w=seg_len + 0.06, d=0.18, h=fh + 0.02)
                n_flutes = max(3, int(round(seg_len / 0.30)))
                for fi in range(n_flutes):
                    u_f = (fi + 0.5) / float(n_flutes)
                    pf = v0.lerp(v1, u_f) + Z_AXIS * (zf + 0.5 * fh)
                    add_oriented_box(bm_cedar, pf + n_seg * 0.085, tang, n_seg, w=0.135, d=0.085, h=fh + 0.01)
            else:
                # Planar-per-bay panoramic clear `arch_glass` + slim dark-bronze mullions
                if k % 2 == 0:
                    add_mullion(bm_frame, v0 + Z_AXIS * (zf - 0.01), v0 + Z_AXIS * (zc + 0.02),
                                half_w=0.026, half_d=0.046, normal_dir=n0)
                bm_glass.faces.new((
                    bm_glass.verts.new(v0 + Z_AXIS * (zf + 0.03)),
                    bm_glass.verts.new(v1 + Z_AXIS * (zf + 0.03)),
                    bm_glass.verts.new(v1 + Z_AXIS * (zc - 0.04)),
                    bm_glass.verts.new(v0 + Z_AXIS * (zc - 0.04)),
                ))

        # 3. Continuous wrap-around 1.05 m glass + bronze/steel balcony & terrace balustrade!
        rail_pts = tier_contour(xs_min - flare + 0.24, xs_max + flare - 0.24, inset_y=0.24 - flare, n_pts=56)
        r_nrms = contour_normals_2d(rail_pts)
        shoe_secs, cap_secs = [], []
        n_r = len(rail_pts)
        for k, ((rx, ry), n_out) in enumerate(zip(rail_pts, r_nrms)):
            p = Vector((rx, ry, 0.0))
            shoe_secs.append([p + n_out * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.030, -0.01), (0.030, -0.01), (0.030, 0.072), (-0.030, 0.072))])
            cap_secs.append([p + n_out * dn + Z_AXIS * (zf + BALUSTRADE_H + dz) for dn, dz in ((-0.028, -0.020), (0.028, -0.020), (0.028, 0.018), (-0.028, 0.018))])
            if k % 2 == 0:
                add_oriented_box(bm_steel, p + Z_AXIS * (zf + 0.5 * BALUSTRADE_H),
                                 Z_AXIS.cross(n_out), n_out, w=0.026, d=0.030, h=BALUSTRADE_H - 0.04)
            pn = Vector((rail_pts[(k + 1) % n_r][0], rail_pts[(k + 1) % n_r][1], 0.0))
            bm_glass.faces.new((
                bm_glass.verts.new(p + Z_AXIS * (zf + 0.07)),
                bm_glass.verts.new(pn + Z_AXIS * (zf + 0.07)),
                bm_glass.verts.new(pn + Z_AXIS * (zf + BALUSTRADE_H - 0.02)),
                bm_glass.verts.new(p + Z_AXIS * (zf + BALUSTRADE_H - 0.02)),
            ))
        sj.sweep(bm_frame, shoe_secs, loop=True, closed=True, cap=False)
        sj.sweep(bm_frame, cap_secs, loop=True, closed=True, cap=False)

        # 4. Sleek perimeter balcony & cascading terrace planter troughs (`teal` curb + `farm_soil` bed)
        #    Placed along scenic front/rear/east perimeter arcs, strictly clear of walk routes!
        planter_spans = []
        # Select short 4-station arcs around the perimeter rail_pts
        for start_k in (4, 15, 25, 36, 46):
            arc = [rail_pts[(start_k + j) % n_r] for j in range(5)]
            arc_n = [r_nrms[(start_k + j) % n_r] for j in range(5)]
            # Keep east-center 2F/3F walk-route terrace arrival wide open!
            mx = sum(p[0] for p in arc) / 5.0
            my = sum(p[1] for p in arc) / 5.0
            if lvl_idx in (1, 2) and mx > (xg_max - 1.0) and -3.5 < my < 2.2:
                continue
            planter_spans.append((arc, arc_n))

        for arc, arc_n in planter_spans:
            pb_secs, soil_secs = [], []
            for (px, py), n_out in zip(arc, arc_n):
                p_ext = Vector((px, py, 0.0)) - n_out * 0.06
                p_int = p_ext - n_out * 0.44
                pb_secs.append([
                    p_int + Z_AXIS * (zf - 0.004),
                    p_ext + Z_AXIS * (zf - 0.004),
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
            for j in (1, 2, 3):
                p_mid = Vector((arc[j][0], arc[j][1], 0.0)) - arc_n[j] * 0.28
                yaw_p = math.degrees(math.atan2(arc_n[j].y, arc_n[j].x)) + 90.0
                planter_beds.append({
                    "floor": lvl_idx + 1,
                    "pos": [round(p_mid.x, 4), round(p_mid.y, 4), round(zf + 0.275, 4)],
                    "yaw_deg": round(yaw_p, 2),
                })

    # Recalc normals (preserving single-sided soffit -Z & balcony deck +Z!)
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
        out_dir = Vector((c.x * 0.45, c.y, 0.0))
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
# Stage 5: Ground Travertine Plinth, 4-Step -Y Arrival Cascade, & Buried Skirt
# ---------------------------------------------------------------------------
def build_plinth_and_foundation(mats):
    """Build smooth full-footprint travertine plinth, 4-step curved `-Y` arrival cascade
    (max riser <= 0.050 m), step-nosing LEDs, and buried hillside masonry skirt to Z = -1.80 m."""
    bm_plinth = bmesh.new()
    bm_skirt = bmesh.new()
    bm_sled = bmesh.new()

    apron_xy = tier_contour(SLAB_X_RANGE[0][0] + 0.08, SLAB_X_RANGE[0][1] - 0.08, inset_y=0.06, n_pts=72)
    bot_ring = [Vector((x, y, -0.05)) for x, y in apron_xy]
    top_ring = [Vector((x, y, Z_APRON)) for x, y in apron_xy]
    sj.sweep(bm_plinth, [bot_ring, top_ring], loop=False, closed=True, cap=False)
    add_capped_polygon(bm_plinth, apron_xy, z_val=Z_APRON, face_up=True)
    add_capped_polygon(bm_plinth, apron_xy, z_val=-0.05, face_up=False)

    # Buried hillside masonry retaining skirt (`foundation_plinth`) from Z = -1.80 m up to Z_APRON - 0.02
    skirt_xy = tier_contour(SLAB_X_RANGE[0][0] + 0.14, SLAB_X_RANGE[0][1] - 0.14, inset_y=0.12, n_pts=72)
    s_bot = [Vector((x, y, SKIRT_BOTTOM_Z)) for x, y in skirt_xy]
    s_top = [Vector((x, y, Z_APRON - 0.02)) for x, y in skirt_xy]
    sj.sweep(bm_skirt, [s_bot, s_top], loop=False, closed=True, cap=False)
    add_capped_polygon(bm_skirt, skirt_xy, z_val=SKIRT_BOTTOM_Z, face_up=False)

    # Wide curved 4-step `-Y` travertine arrival cascade centered on X = 0.0!
    # Extends cleanly out to Y = -10.18 m (within [-10.28, +10.28]) so pedestrian access paths meet Step 0 flush!
    step_defs = [
        (Z_STEP_0, -10.18, -9.55, 4.40),   # Step 0: Z = 0.155 m (PRIMARY_ENTRY at Y=-9.85!)
        (Z_STEP_1,  -9.62, -9.12, 4.05),   # Step 1: Z = 0.205 m (+0.050 m)
        (Z_STEP_2,  -9.18, -8.68, 3.70),   # Step 2: Z = 0.255 m (+0.050 m)
        (Z_STEP_3,  -8.74, -8.10, 3.35),   # Step 3: Z = 0.305 m (+0.050 m)
    ]
    for z_top, y_front, y_back, half_w in step_defs:
        pts_step = []
        for k in range(13):
            u = -1.0 + 2.0 * (k / 12.0)
            x = u * half_w
            y = y_front + 0.18 * (u * u)
            pts_step.append(Vector((x, y, -0.06)))
        pts_step.append(Vector((half_w, y_back, -0.06)))
        pts_step.append(Vector((-half_w, y_back, -0.06)))
        sj.prism(bm_plinth, pts_step, Z_AXIS * (z_top + 0.06))

        # Warm amber recessed LED under each arrival step nosing
        led_pts = []
        for k in range(9):
            u = -0.88 + 1.76 * (k / 8.0)
            x = u * half_w
            y = y_front + 0.18 * (u * u) - 0.008
            led_pts.append(Vector((x, y, z_top - 0.022)))
        for a, b in zip(led_pts, led_pts[1:]):
            hst.add_beam(bm_sled, a, b, 0.008, 0.008)

    # Extend buried hillside masonry skirt directly beneath the front arrival steps!
    step_skirt = [
        Vector((-4.32, -10.12, SKIRT_BOTTOM_Z)),
        Vector((4.32, -10.12, SKIRT_BOTTOM_Z)),
        Vector((4.32, -7.80, SKIRT_BOTTOM_Z)),
        Vector((-4.32, -7.80, SKIRT_BOTTOM_Z)),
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
# Stage 6: 6-Storey Interior Floors, Ceilings, Glowing Circular LED Halos,
#          Helical Staircase (1F->2F->3F), Elevator Core, Partitions,
#          Interactive `apt_2f_entry` Door, Built-In Kitchen & Linen Curtains
# ---------------------------------------------------------------------------
def build_interior_millwork(mats, out_dir: Path, door_records: list):
    bm_floors_walk = [bmesh.new(), bmesh.new(), bmesh.new()]   # 1F, 2F, 3F walkable oak floors
    bm_floors_upper = bmesh.new()                              # 4F, 5F, 6F visible warm oak floors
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

    # Exact circular stairwell hole loop (CW for hole inside CCW outer loop!)
    well_angs = np.linspace(0.0, math.tau, 36, endpoint=False)
    well_hole_cw = [
        (STAIR_WELL.x + STAIR_R_WELL * math.cos(a), STAIR_WELL.y + STAIR_R_WELL * math.sin(a))
        for a in reversed(well_angs)
    ]

    def floor_poly_2d(lvl_idx: int):
        if lvl_idx == 0:
            # Matches 1F glazed ground enclosure [-16.65..+16.65] x [-6.92..+6.92]
            return [(-16.65, -6.92), (16.65, -6.92), (16.65, 6.92), (-16.65, 6.92)]
        xg_min, xg_max = GLASS_X_RANGE[lvl_idx]
        poly = tier_contour(xg_min, xg_max, inset_y=2.00, n_pts=56, cap_round_w=4.8, cap_round_e=3.2)
        if lvl_idx in (1, 2):
            sx_e = SLIDE_2F_X if lvl_idx == 1 else SLIDE_3F_X
            poly = [(sx_e + 0.04 if (x > sx_e - 0.45 and abs(y) < 4.5) else min(x, sx_e + 0.04), y) for x, y in poly]
        return poly

    def add_well_rim_and_landing(bm, z_top: float, thickness: float):
        # Vertical stairwell opening rim cylinder + open landing sector (-145 .. -45 deg)
        for k in range(len(well_angs)):
            kn = (k + 1) % len(well_angs)
            a0, a1 = well_angs[k], well_angs[kn]
            p0 = STAIR_WELL + Vector((math.cos(a0), math.sin(a0), 0.0)) * STAIR_R_WELL
            p1 = STAIR_WELL + Vector((math.cos(a1), math.sin(a1), 0.0)) * STAIR_R_WELL
            bm.faces.new((
                bm.verts.new(p1 + Z_AXIS * z_top),
                bm.verts.new(p0 + Z_AXIS * z_top),
                bm.verts.new(p0 + Z_AXIS * (z_top - thickness)),
                bm.verts.new(p1 + Z_AXIS * (z_top - thickness)),
            ))
        f_angs = np.linspace(math.radians(-145.0), math.radians(STAIR_END_DEG), 11)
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

    # 1. Six interior oak floors & single-sided downward architectural ceilings (zero hidden cavity UV1!)
    add_capped_polygon(bm_floors_walk[0], floor_poly_2d(0), FLOOR_Z[0], face_up=True)
    for lvl_idx in (1, 2):
        poly = floor_poly_2d(lvl_idx)
        add_capped_polygon(bm_floors_walk[lvl_idx], poly, FLOOR_Z[lvl_idx], face_up=True, holes_2d=[well_hole_cw])
        add_well_rim_and_landing(bm_floors_walk[lvl_idx], FLOOR_Z[lvl_idx], 0.048)
    for lvl_idx in (3, 4, 5):
        add_capped_polygon(bm_floors_upper, floor_poly_2d(lvl_idx), FLOOR_Z[lvl_idx], face_up=True)

    # Ceilings (with circular stairwell cutout on 1F & 2F ceilings for unobstructed >= 2.85 m stair headroom!)
    add_capped_polygon(bm_ceilings, floor_poly_2d(0), CEIL_Z[0], face_up=False, holes_2d=[well_hole_cw])
    add_capped_polygon(bm_ceilings, floor_poly_2d(1), CEIL_Z[1], face_up=False, holes_2d=[well_hole_cw])
    for lvl_idx in (2, 3, 4, 5):
        add_capped_polygon(bm_ceilings, floor_poly_2d(lvl_idx), CEIL_Z[lvl_idx], face_up=False)

    # 2. Iconic Glowing Circular LED Ceiling Halo Rings + Oak Medallions on ALL 6 FLOORS!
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
        med_bot = [
            bm_ceil_oak.verts.new((cx + (radius + 0.50) * math.cos(a), cy + (radius + 0.50) * math.sin(a), z_ceil - 0.012))
            for a in angs
        ]
        bm_ceil_oak.faces.new(list(reversed(med_bot)))

    # Ceiling halo placement matching the luminous golden ceiling rings in `ribbon_cascade-clean.png`!
    halo_layouts = {
        0: [(-12.5, -2.5, 1.45), (-3.8, -3.6, 1.55), (2.4, -3.6, 1.55), (12.2, -2.5, 1.45), (0.0, 4.6, 1.35)],
        1: [(-14.5, -3.2, 1.35), (-3.2, -3.4, 1.35), (6.5, -3.4, 1.45), (12.2, -3.2, 1.35), (11.2, 3.8, 1.25)],
        2: [(-14.5, -3.2, 1.35), (-3.2, -3.4, 1.35), (4.8, -3.4, 1.40), (9.8, -2.6, 1.25), (6.8, 3.8, 1.20)],
        3: [(-14.5, -3.2, 1.30), (-3.5, -3.4, 1.30), (5.2, -3.4, 1.30), (-11.5, 3.8, 1.20)],
        4: [(-14.5, -3.2, 1.30), (-3.8, -3.4, 1.30), (2.2, -3.0, 1.25), (-11.5, 3.8, 1.20)],
        5: [(-14.5, -3.2, 1.30), (-6.2, -3.2, 1.30), (-11.5, 3.6, 1.20)],
    }
    for lvl_idx, rings in halo_layouts.items():
        zc = CEIL_Z[lvl_idx]
        segs = 18 if lvl_idx <= 2 else 14
        for cx, cy, rad in rings:
            add_led_ceiling_ring(cx, cy, zc, rad, segs=segs)

    # 3. Central Fluted-Oak Elevator & Service Core (spans 1F..5F; stops neatly at 5F ceiling so 6F stays open!)
    core_angs = np.linspace(0.0, math.tau, 24, endpoint=False)
    for lvl_idx in range(5):
        zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
        ring_b = [
            Vector((CORE_C.x + CORE_RX * math.cos(a), CORE_C.y + CORE_RY * math.sin(a), zf - 0.01))
            for a in core_angs
        ]
        sj.prism(bm_wood_wall, ring_b, Z_AXIS * (zc - zf + 0.02))
        if lvl_idx <= 2:
            ey = CORE_C.y - CORE_RY - 0.015
            for sx in (-0.72, 0.72):
                hst.add_beam(bm_kitchen_frame, Vector((CORE_C.x + sx, ey - 0.025, zf)),
                             Vector((CORE_C.x + sx, ey - 0.025, zf + 2.30)), 0.032, 0.035)
            hst.add_beam(bm_kitchen_frame, Vector((CORE_C.x - 0.75, ey - 0.025, zf + 2.29)),
                         Vector((CORE_C.x + 0.75, ey - 0.025, zf + 2.29)), 0.036, 0.036)
            for dx in (-0.34, 0.34):
                p_leaf = [
                    Vector((CORE_C.x + dx - 0.32, ey - 0.022, zf + 0.01)),
                    Vector((CORE_C.x + dx + 0.32, ey - 0.022, zf + 0.01)),
                    Vector((CORE_C.x + dx + 0.32, ey + 0.016, zf + 0.01)),
                    Vector((CORE_C.x + dx - 0.32, ey + 0.016, zf + 0.01)),
                ]
                sj.prism(bm_core_steel, p_leaf, Z_AXIS * 2.25)
            hst.add_beam(bm_ceil_led, Vector((CORE_C.x - 0.74, ey - 0.04, zf + 2.36)),
                         Vector((CORE_C.x + 0.74, ey - 0.04, zf + 2.36)), 0.014, 0.012)

    # 4. Interior Partition Walls + INTERACTIVE DOOR #2 (`apt_2f_entry`) + 2F Built-In Kitchen Island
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

    # --- 2F Showcase Apartment Partition Wall at X = APT_2F_WALL_X = 2.80 with `apt_2f_entry` ---
    zf2, zc2 = FLOOR_Z[1], CEIL_Z[1]
    d2_y0 = APT_2F_DOOR_Y - APT_2F_DOOR_W * 0.5
    d2_y1 = APT_2F_DOOR_Y + APT_2F_DOOR_W * 0.5
    d2_ztop = zf2 + APT_2F_DOOR_H
    add_wall_seg(bm_plaster_wall, (APT_2F_WALL_X, -6.50), (APT_2F_WALL_X, d2_y0 - 0.03), zf2, zc2, thick=0.18)
    add_wall_seg(bm_plaster_wall, (APT_2F_WALL_X, d2_y1 + 0.03), (APT_2F_WALL_X, 6.60), zf2, zc2, thick=0.18)
    add_wall_seg(bm_plaster_wall, (APT_2F_WALL_X, d2_y0 - 0.03), (APT_2F_WALL_X, d2_y1 + 0.03), d2_ztop + 0.04, zc2, thick=0.18)
    for yj in (d2_y0 - 0.02, d2_y1 + 0.02):
        add_wall_seg(bm_kitchen_frame, (APT_2F_WALL_X - 0.10, yj), (APT_2F_WALL_X + 0.10, yj), zf2, d2_ztop + 0.04, thick=0.05)
    add_wall_seg(bm_kitchen_frame, (APT_2F_WALL_X, d2_y0 - 0.05), (APT_2F_WALL_X, d2_y1 + 0.05), d2_ztop, d2_ztop + 0.05, thick=0.20)

    # Privacy divider between 2F living/dining and 2F rear-east master bedroom suite (wide passage at X=5.5..8.5)
    add_wall_seg(bm_wood_wall, (8.80, 2.30), (14.60, 2.30), zf2, zc2, thick=0.16)
    # West wing apartment divider on 2F & 3F (strictly west of helical stairwell!)
    for lv in (1, 2):
        add_wall_seg(bm_plaster_wall, (-8.80, -6.40), (-8.80, -1.60), FLOOR_Z[lv], CEIL_Z[lv], thick=0.16)
        add_wall_seg(bm_plaster_wall, (-8.80, 2.40), (-8.80, 6.60), FLOOR_Z[lv], CEIL_Z[lv], thick=0.16)
    # Subtle apartment divider walls on visual showcase floors 4F..6F
    for lv, x_divs in ((3, (-9.2, 1.2)), (4, (-9.2, -1.5)), (5, (-10.2,))):
        for xd in x_divs:
            add_wall_seg(bm_plaster_wall, (xd, -5.8), (xd, -1.4), FLOOR_Z[lv], CEIL_Z[lv], thick=0.16)
            add_wall_seg(bm_plaster_wall, (xd, 2.0), (xd, 6.2), FLOOR_Z[lv], CEIL_Z[lv], thick=0.16)

    # --- INTERACTIVE DOOR #2: `apt_2f_entry` (2F Hinged Solid Warm-Oak Showcase Door) ---
    bm_d2_wood = bmesh.new()
    bm_d2_steel = bmesh.new()
    dw2, dh2 = APT_2F_DOOR_W - 0.03, APT_2F_DOOR_H - 0.015
    d2_c = Vector((APT_2F_WALL_X, APT_2F_DOOR_Y, zf2 + 0.010))
    out_x2 = Vector((1.0, 0.0, 0.0))
    add_oriented_box(bm_d2_wood, d2_c + Vector((0.0, 0.0, dh2 * 0.5)), Vector((0, 1, 0)), out_x2, dw2, 0.052, dh2)
    for sign in (-1.0, 1.0):
        # Ergonomic brushed-steel lever handle at DOOR_HANDLE_H = 1.05 m on BOTH faces!
        hy = -dw2 * 0.36
        add_oriented_box(bm_d2_steel, d2_c + Vector((sign * 0.052, hy, DOOR_HANDLE_H)), Vector((0, 1, 0)), out_x2, 0.14, 0.018, 0.022)
        add_oriented_box(bm_d2_steel, d2_c + Vector((sign * 0.032, hy - 0.05, DOOR_HANDLE_H)), Vector((0, 1, 0)), out_x2, 0.042, 0.028, 0.042)
    d2_piv = Vector((APT_2F_WALL_X, d2_y1, zf2))
    d2_yaw = -math.pi * 0.5  # Local +X points along -Y from north hinge to south latch
    d2_glb, d2_sha = interactive_doors.export_door_glb(
        out_dir, "apt_2f_entry",
        [
            ("wood", bm_d2_wood, mats["oak"], True, 35.0, 0.55),
            ("steel", bm_d2_steel, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=d2_piv, closed_yaw_rad=d2_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "apt_2f_entry", "glb": str(d2_glb), "glb_sha256": d2_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(d2_piv.x, 4), round(d2_piv.y, 4), round(d2_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(d2_yaw), 3),
        "swing_deg": 94.0,  # Swings cleanly inward (+X) into 2F showcase apartment!
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(APT_2F_WALL_X, 4), round(d2_y0, 4)], [round(APT_2F_WALL_X, 4), round(d2_y1, 4)]],
        "z_range": [round(zf2, 3), round(d2_ztop, 3)],
        "interact_radius": 2.5, "sky_vis": 0.45, "warm_lamp": 0.72, "ao": 0.85,
    })

    # Built-in 2F Showcase Apartment Kitchen Island (h = KITCHEN_H = 0.910 m!)
    ku = polar(KITCHEN_YAW_DEG)
    kn = Vector((-ku.y, ku.x, 0.0))
    add_oriented_box(bm_wood_wall, KITCHEN_CENTER + Z_AXIS * (0.5 * (KITCHEN_H - 0.055)), ku, kn, 2.75, 0.88, KITCHEN_H - 0.055)
    add_oriented_box(bm_kitchen_stone, KITCHEN_CENTER + Z_AXIS * (KITCHEN_H - 0.0275), ku, kn, 2.86, 0.96, 0.055)
    # Recessed brushed-steel sink basin & sleek gooseneck faucet
    add_oriented_box(bm_core_steel, KITCHEN_CENTER + ku * 0.25 + Z_AXIS * (KITCHEN_H + 0.004), ku, kn, 0.56, 0.42, 0.008)
    add_oriented_box(bm_core_steel, KITCHEN_CENTER + ku * 0.25 + kn * 0.26 + Z_AXIS * (KITCHEN_H + 0.16), ku, kn, 0.026, 0.026, 0.32)

    # 5. Smooth 2-Flight Helical Oak, Steel & Glass Staircase (1F -> 2F -> 3F, max_step <= 0.160 m!)
    # Central brushed-steel structural column from 1F to 3F landing + oak cap
    col_angs = np.linspace(0.0, math.tau, 16, endpoint=False)
    col_ring = [STAIR_WELL + Vector((math.cos(a), math.sin(a), 0.0)) * STAIR_R_IN + Z_AXIS * FLOOR_Z[0] for a in col_angs]
    sj.prism(bm_st_steel, col_ring, Z_AXIS * (FLOOR_Z[2] + STAIR_HANDRAIL_H - FLOOR_Z[0]))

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

        # Continuous helical outer steel stringer, oak handrail (1.02 m) & curved glass guard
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

    # Curved 1.02 m stairwell landing guardrails on 2F & 3F around the closed well rim (-45..+215 deg)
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

    bm_st_glass.normal_update()
    for f in bm_st_glass.faces:
        c = f.calc_center_median()
        out_r = Vector((c.x - STAIR_WELL.x, c.y - STAIR_WELL.y, 0.0))
        if out_r.length > 1e-4 and f.normal.dot(out_r) < 0:
            f.normal_flip()

    # 6. Full-height soft wave-fold sheer linen curtains neatly framing 2F & 3F front panoramas
    for lvl_idx in (1, 2):
        zf, zc = FLOOR_Z[lvl_idx], CEIL_Z[lvl_idx]
        for cx_c in (-12.2, -6.5, 4.0, 9.8):
            if cx_c > GLASS_X_RANGE[lvl_idx][1] - 1.5:
                continue
            cy_c = front_y_at_x(cx_c, inset=2.22)
            nu, nz = 10, 6
            grid = []
            for iz in range(nz):
                fz = iz / float(nz - 1)
                zv = zf + 0.02 + fz * (zc - zf - 0.08)
                row = []
                for iu in range(nu):
                    fu = iu / float(nu - 1)
                    lx = (fu - 0.5) * 0.58
                    ly = 0.045 * math.sin(fu * math.tau * 3.0)
                    row.append(bm_curt.verts.new((cx_c + lx, cy_c + ly, zv)))
                grid.append(row)
            for iz in range(nz - 1):
                for iu in range(nu - 1):
                    bm_curt.faces.new((grid[iz][iu], grid[iz][iu + 1], grid[iz + 1][iu + 1], grid[iz + 1][iu]))

    for bm in (bm_ceil_led, bm_wood_wall, bm_plaster_wall, bm_core_steel,
               bm_kitchen_stone, bm_kitchen_frame, bm_st_oak, bm_st_steel, bm_curt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for bm in (bm_floors_walk[0], bm_floors_walk[1], bm_floors_walk[2], bm_floors_upper):
        bm.normal_update()
        for f in bm.faces:
            if abs(f.normal.z) > 0.7 and f.normal.z < 0:
                f.normal_flip()
    for bm in (bm_ceilings, bm_ceil_oak):
        bm.normal_update()
        for f in bm.faces:
            if f.normal.z > 0:
                f.normal_flip()

    return [
        hst.link_mesh("interior_floor_1f", bm_floors_walk[0], mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_floor_2f", bm_floors_walk[1], mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_floor_3f", bm_floors_walk[2], mats["oak"], smooth=False, uv_scale=0.45),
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
# Stage 7: Walkable 3-Level Collision + walk_spec.json (OMIT `instances`,
#          `prepend_access: true`) + Overlap-Free Cycles UV1 GI Lightmap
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

    # Walkable horizontal surfaces: ground arrival plinth & steps, 1F/2F/3F oak floors, & 2F/3F cascading decks!
    for name in ("entry_steps_plinth", "interior_floor_1f", "interior_floor_2f", "interior_floor_3f"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    balc_o = bpy.data.objects.get("balcony_timber_decks")
    if balc_o:
        add_mesh_tris(balc_o, walk_tris, nz_min=0.75, z_max_keep=FLOOR_Z[2] + 0.50)

    # Smooth continuous helical stair collision ramps for Flight 1 (1F->2F) and Flight 2 (2F->3F)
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
            rows.append([STAIR_WELL + polar(a) * r + Z_AXIS * z for r in (STAIR_R_IN + 0.02, STAIR_R_OUT + 0.04)])
        add_strip(rows)
        fan_rows = [
            [STAIR_WELL + polar(a) * r + Z_AXIS * z1 for r in (STAIR_R_IN + 0.02, STAIR_R_WELL + 0.08)]
            for a in np.linspace(-145.0, STAIR_END_DEG, 12)
        ]
        add_strip(fan_rows)

    # Vertical blocking walls on walkable storeys 1F..3F (Z <= CEIL_Z[2] + 0.30)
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

    r_walk = 0.5 * (STAIR_R_IN + STAIR_R_OUT)
    s2_y = 0.5 * (SLIDE_2F_Y0 + SLIDE_2F_Y1)   # -1.70
    s3_y = 0.5 * (SLIDE_3F_Y0 + SLIDE_3F_Y1)   # -1.50

    # Shared -Y ground arrival cascade -> main_entry -> lobby -> Flight 1 (spacing strictly <= 3.0 m!)
    entry_and_f1 = [
        [0.0, -9.85, Z_STEP_0],
        [0.0, -9.35, Z_STEP_1],
        [0.0, -8.90, Z_STEP_2],
        [0.0, -8.40, Z_STEP_3],
        [0.0, -7.80, Z_APRON],
        [0.0, LOBBY_Y, FLOOR_Z[0]],     # straight through opened `main_entry`!
        [0.0, -5.20, FLOOR_Z[0]],
        [-1.80, -3.40, FLOOR_Z[0]],
        [-3.60, -1.60, FLOOR_Z[0]],
        [-5.20, 0.10, FLOOR_Z[0]],      # clean approach to helical staircase bottom
    ]
    for k in range(42):
        t = k / 41.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_Z[0] + (FLOOR_Z[1] - FLOOR_Z[0]) * t
        p = STAIR_WELL + polar(a) * r_walk
        entry_and_f1.append([round(p.x, 3), round(p.y, 3), round(z, 3)])

    # Route 1: -Y Approach -> main_entry -> Flight 1 -> 2F Landing -> apt_2f_entry ->
    #          2F Showcase Apt -> terrace_2f_slide -> Walkable 2F Cascading East Sun Terrace!
    route_2f = list(entry_and_f1)
    for a_deg, r_l in ((-70.0, 0.90), (-88.0, 2.00)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_2f.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[1]])
    route_2f.extend([
        [-2.80, -1.40, FLOOR_Z[1]],
        [-0.40, -2.20, FLOOR_Z[1]],
        [1.40, -2.20, FLOOR_Z[1]],
        [APT_2F_WALL_X, APT_2F_DOOR_Y, FLOOR_Z[1]],  # straight through `apt_2f_entry`!
        [4.50, -2.20, FLOOR_Z[1]],
        [7.20, -2.00, FLOOR_Z[1]],
        [10.00, -1.85, FLOOR_Z[1]],
        [12.80, -1.75, FLOOR_Z[1]],
        [15.20, s2_y, FLOOR_Z[1]],
        [SLIDE_2F_X, s2_y, FLOOR_Z[1]],              # straight through `terrace_2f_slide`!
        [18.20, s2_y, FLOOR_Z[1]],
        [19.80, -1.20, FLOOR_Z[1]],                  # panoramic 2F cascading east sun terrace!
    ])

    # Route 2: -Y Approach -> main_entry -> Flight 1 -> 2F Landing -> Flight 2 ->
    #          3F Sky Suite -> terrace_3f_slide -> Walkable 3F Cascading East Sky Terrace!
    route_3f = list(entry_and_f1)
    for a_deg, r_l in ((-72.0, 0.88), (-98.0, 0.92), (-125.0, 0.88)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_3f.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[1]])
    for k in range(40):
        t = k / 39.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_Z[1] + (FLOOR_Z[2] - FLOOR_Z[1]) * t
        p = STAIR_WELL + polar(a) * r_walk
        route_3f.append([round(p.x, 3), round(p.y, 3), round(z, 3)])
    for a_deg, r_l in ((-70.0, 0.90), (-88.0, 2.00)):
        p = STAIR_WELL + polar(a_deg) * r_l
        route_3f.append([round(p.x, 3), round(p.y, 3), FLOOR_Z[2]])
    route_3f.extend([
        [-2.40, -1.30, FLOOR_Z[2]],
        [0.40, -1.40, FLOOR_Z[2]],
        [3.40, -1.45, FLOOR_Z[2]],
        [6.40, -1.50, FLOOR_Z[2]],
        [9.40, -1.50, FLOOR_Z[2]],
        [12.20, s3_y, FLOOR_Z[2]],
        [13.45, s3_y, FLOOR_Z[2]],
        [SLIDE_3F_X, s3_y, FLOOR_Z[2]],              # straight through `terrace_3f_slide`!
        [16.60, s3_y, FLOOR_Z[2]],
        [18.60, -1.20, FLOOR_Z[2]],                  # panoramic 3F cascading east sky terrace!
    ])

    # NOTE: Strictly OMIT `"instances"` and set `"prepend_access": True` on every route!
    walk_spec = {
        "id": "ribbon_cascade",
        "routes": [
            {"name": "lobby_to_2f_apt_and_cascade_terrace", "prepend_access": True, "points": route_2f},
            {"name": "lobby_to_3f_suite_and_cascade_terrace", "prepend_access": True, "points": route_3f},
        ],
        "door_checks": [
            {"name": "main_entry", "from": [0.0, -7.90, Z_APRON], "to": [0.0, -5.60, FLOOR_Z[0]]},
            {"name": "apt_2f_entry", "from": [1.60, APT_2F_DOOR_Y, FLOOR_Z[1]], "to": [4.00, APT_2F_DOOR_Y, FLOOR_Z[1]]},
            {"name": "terrace_2f_slide", "from": [SLIDE_2F_X - 1.15, s2_y, FLOOR_Z[1]], "to": [SLIDE_2F_X + 1.15, s2_y, FLOOR_Z[1]]},
            {"name": "terrace_3f_slide", "from": [SLIDE_3F_X - 1.15, s3_y, FLOOR_Z[2]], "to": [SLIDE_3F_X + 1.15, s3_y, FLOOR_Z[2]]},
        ],
        "barriers": [
            {"name": "closed_lobby_glazing", "from": [-3.00, -7.85, Z_APRON], "to": [-3.00, -5.80, Z_APRON]},
            {"name": "l1_stone_pier_west", "from": [STONE_PIER_XS[0], -8.25, Z_APRON], "to": [STONE_PIER_XS[0], -6.00, Z_APRON]},
            {"name": "l1_stone_pier_east", "from": [STONE_PIER_XS[1], -8.25, Z_APRON], "to": [STONE_PIER_XS[1], -6.00, Z_APRON]},
            {"name": "terrace_2f_east_rail", "from": [20.40, 0.0, FLOOR_Z[1]], "to": [23.20, 0.0, FLOOR_Z[1]]},
            {"name": "terrace_3f_east_rail", "from": [19.40, 0.0, FLOOR_Z[2]], "to": [22.40, 0.0, FLOOR_Z[2]]},
            {"name": "stairwell_3f_guard", "from": [-2.40, 2.00, FLOOR_Z[2]], "to": [-4.60, 2.00, FLOOR_Z[2]]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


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

    with gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-cascade"):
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
        scene.cycles.use_denoising = False
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.02
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = False

        # Build ONE lightweight joined `_BakeProxy` mesh with flat PBR/emission proxy materials
        # (zero 2K texture maps loaded into Cycles!) so all 3 bake passes run in <15s and <400 MB RAM!
        proxy_mats = {}
        proxy_dups = []
        for o in bake_objs:
            dup = o.copy()
            dup.data = o.data.copy()
            bpy.context.collection.objects.link(dup)
            # Keep ONLY UVLightmap on proxy so active UV is unambiguous
            for uvl in list(dup.data.uv_layers):
                if uvl.name != "UVLightmap":
                    dup.data.uv_layers.remove(uvl)
            for si, slot in enumerate(dup.material_slots):
                orig_m = slot.material
                key = orig_m.name if orig_m else "_default"
                if key not in proxy_mats:
                    pm = bpy.data.materials.new(f"_BP_{key}")
                    pm.use_nodes = True
                    nt = pm.node_tree
                    bsdf = nt.nodes.get("Principled BSDF")
                    if orig_m and bsdf:
                        tint = list(orig_m.get("city_tint", [0.8, 0.8, 0.8]))
                        scan = str(orig_m.get("city_scan", ""))
                        # Approximate mean albedo of dark wood/soil scans accurately for diffuse bounce
                        mul = 0.72 if scan in ("fine_grained_wood", "plank_flooring_04", "oak_veneer_01", "farm_soil", "rustic_stone_wall_02") else 0.94
                        bsdf.inputs["Base Color"].default_value = (tint[0] * mul, tint[1] * mul, tint[2] * mul, 1.0)
                        bsdf.inputs["Roughness"].default_value = float(orig_m.get("city_rough", 0.5))
                        bsdf.inputs["Metallic"].default_value = float(orig_m.get("city_metal", 0.0))
                        em = list(orig_m.get("city_emission", [0.0, 0.0, 0.0]))
                        es = float(orig_m.get("city_emission_strength", 0.0))
                        if es > 0.0:
                            bsdf.inputs["Emission Color"].default_value = (em[0], em[1], em[2], 1.0)
                            bsdf.inputs["Emission Strength"].default_value = es
                    proxy_mats[key] = pm
                dup.data.materials[si] = proxy_mats[key]
            proxy_dups.append(dup)

        bpy.ops.object.select_all(action="DESELECT")
        for d in proxy_dups:
            d.select_set(True)
        bpy.context.view_layer.objects.active = proxy_dups[0]
        if len(proxy_dups) > 1:
            bpy.ops.object.join()
        bake_proxy = bpy.context.view_layer.objects.active
        bake_proxy.name = "_BakeProxy"

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=120.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        # Hide all original 34 textured objects from Cycles during proxy bake
        for o in all_objs:
            o.hide_render = True

        def setup_bake_image(img_name):
            img = bpy.data.images.new(img_name, width=size, height=size, alpha=True, float_buffer=True)
            img.colorspace_settings.name = "Non-Color"
            # Zero-initialize RGBA (alpha=0) so unbaked UV gutters are cleanly detected & dilated!
            img.pixels.foreach_set(np.zeros(size * size * 4, dtype=np.float32))
            for pm in proxy_mats.values():
                nt = pm.node_tree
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
        bake_proxy.select_set(True)
        bpy.context.view_layer.objects.active = bake_proxy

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
        bpy.data.images.remove(img_ao)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask,
                                    sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        print("BAKE 2/3: Cycles Sky Daylight GI...", flush=True)
        saved_emit = []
        for pm in proxy_mats.values():
            bsdf = pm.node_tree.nodes.get("Principled BSDF")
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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask,
                                     sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles Warm 6-Storey Cascade Lantern + Ribbon LEDs GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        lamp_sets = {
            0: [(-12.5, -2.5, 580.0), (-3.8, -3.5, 580.0), (2.4, -3.5, 580.0), (12.2, -2.5, 580.0), (0.0, 4.5, 480.0)],
            1: [(-14.2, -3.0, 520.0), (-3.2, -3.2, 520.0), (6.5, -3.2, 560.0), (12.2, -3.0, 520.0), (11.2, 3.8, 460.0)],
            2: [(-14.2, -3.0, 520.0), (-3.2, -3.2, 520.0), (5.0, -3.2, 520.0), (9.8, -2.4, 480.0), (6.8, 3.8, 440.0)],
            3: [(-14.2, -3.0, 500.0), (-3.5, -3.2, 500.0), (5.2, -3.2, 500.0), (-11.5, 3.8, 440.0)],
            4: [(-14.2, -3.0, 500.0), (-3.8, -3.2, 500.0), (2.2, -2.8, 480.0), (-11.5, 3.8, 440.0)],
            5: [(-14.2, -3.0, 500.0), (-6.2, -3.0, 500.0), (-11.5, 3.6, 440.0)],
        }
        for lvl_idx, pts_l in lamp_sets.items():
            z_l = FLOOR_Z[lvl_idx] + 2.45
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
        bpy.data.images.remove(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask,
                                      sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.08)

        # Clean up temporary proxy mesh, proxy materials, ground & lights
        proxy_mesh = bake_proxy.data
        bpy.data.objects.remove(bake_proxy, do_unlink=True)
        bpy.data.meshes.remove(proxy_mesh)
        for pm in proxy_mats.values():
            bpy.data.materials.remove(pm)
        for o in [ground, *bake_lights]:
            bpy.data.objects.remove(o, do_unlink=True)
        for o in all_objs:
            o.hide_render = False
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
    """Live BVH ceiling clearances & 1:1 architectural datums across all 6 storeys."""
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = []
    for name in (
        "ribbon_cascade_roof_caps", "ribbon_ivory_exoskeleton", "interior_ceilings",
        "ceiling_oak_medallions", "ceiling_led_halos",
        "interior_floor_2f", "interior_floor_3f", "interior_floors_upper",
    ):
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

    probes = {
        "1f_lobby":    ([(-12.0, -2.0), (0.0, -3.5), (12.0, -2.0)], FLOOR_Z[0]),
        "2f_show_apt": ([(-13.0, -2.5), (6.0, -2.5), (12.0, -2.0)], FLOOR_Z[1]),
        "3f_sky_suite": ([(-13.0, -2.5), (4.5, -2.5), (9.5, -2.0)], FLOOR_Z[2]),
        "4f_upper":    ([(-13.0, -2.5), (-3.0, -2.5), (5.0, -2.5)], FLOOR_Z[3]),
        "5f_upper":    ([(-13.0, -2.5), (-3.0, -2.5), (2.0, -2.0)], FLOOR_Z[4]),
        "6f_penthouse": ([(-14.0, -2.5), (-6.0, -2.5)], FLOOR_Z[5]),
    }
    clears = {label: measure_clear(xys, zf) for label, (xys, zf) in probes.items()}

    skirt = bpy.data.objects.get("foundation_plinth")
    skirt_z_min = round(min(v.co.z for v in skirt.data.vertices), 4) if skirt else None
    report = {
        "ceilings_clear_m": clears,
        "storey_floors_z": {
            "apron": Z_APRON,
            "1f": FLOOR_Z[0], "2f": FLOOR_Z[1], "3f": FLOOR_Z[2],
            "4f": FLOOR_Z[3], "5f": FLOOR_Z[4], "6f": FLOOR_Z[5],
        },
        "floor_to_floor_m": {
            "1f_to_2f": round(FLOOR_Z[1] - FLOOR_Z[0], 4),
            "2f_to_3f": round(FLOOR_Z[2] - FLOOR_Z[1], 4),
            "3f_to_4f": round(FLOOR_Z[3] - FLOOR_Z[2], 4),
            "4f_to_5f": round(FLOOR_Z[4] - FLOOR_Z[3], 4),
            "5f_to_6f": round(FLOOR_Z[5] - FLOOR_Z[4], 4),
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
    mats = build_cascade_materials(a.scans)

    roof_caps, finish_report = build_pv_roof_caps(mats)
    pv_objs, laminate = build_pv_laminates(roof_caps, mats)
    ribbon_exo = build_ivory_ribbon_exoskeleton(mats)
    ext_objs, door_records, planter_beds = build_exterior_envelope_and_doors(mats, a.out)
    plinth_objs = build_plinth_and_foundation(mats)
    int_objs = build_interior_millwork(mats, a.out, door_records)

    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    print(f"WROTE {doors_path}: {len(door_records)} interactive CITYDOR1 doors", flush=True)

    # CRITICAL ORDERING for check_batch_lods.py:
    # SOLE `ceramic` support mesh FIRST, immediately followed by `solar_pv_arrays` & `solar_pv_frames`!
    all_objs = [roof_caps, *pv_objs, ribbon_exo, *ext_objs, *plinth_objs, *int_objs]

    # Verify SOLE `ceramic` user invariant immediately before export!
    ceramic_users = [
        o.name for o in all_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    if ceramic_users != [roof_caps.name]:
        raise RuntimeError(f"SOLE ceramic user invariant violated: {ceramic_users}")

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_cascade"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"RIBBON-CASCADE: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"(size={np.round(hi - lo, 3).tolist()})",
        flush=True,
    )
    if total_tris > 56000:
        raise ValueError(f"Architecture exceeds <=56,000 LOD0 budget ({total_tris} tris)")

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
        "id": "ribbon_cascade",
        "kind": "ribbon_habitat",
        "floors": 6,
        "backend": "Class-A 6-storey terraced wave-cascade ceramic exoskeleton + 4 coupled PV domes + 1:1 walkable interior + CC0 prop bank",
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
            "roof_laminate.py": hst.sha256_file(Path(roof_laminate.__file__)),
            "surface_contacts.py": hst.sha256_file(Path(surface_contacts.__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (a.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(f"SAVED {a.out / 'master.glb'} & source.json (master_sha256={source['master_sha256'][:16]}...)", flush=True)


if __name__ == "__main__":
    main()
