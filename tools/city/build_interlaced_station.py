"""AAA Class-A architectural shell & CAD millwork generator for `interlaced_station`
(Lot E2 — Flagship Central Suspended-Rail Station, 54.5 x 42.6 x 30.0 m, 1:1 human scale).

Architecture Layer (Layer 1 of 3):
  - Verifies exact Tripo H3.1 HD source draft provenance (`11564ceab79a...`) and honors the
    legacy delivery-04 footprint (`54.60 x 43.31 m` within +/-2%) and height (`30.00 +/- 0.30 m`)
    with EXACT ground datum `lo[2] = 0.000` (NO buried plinth — `settlement.py` digs earthwork
    at `datum + lo[2] - SEAT_M`).
  - Enforces STRICT suspended rail corridor clearance: ZERO triangles inside
    `|Y| <= 4.40 m, Z in [17.20, 23.85 m]` (housing `canopy_guideway` and dual-lane suspended
    `panoramic_train` gliding straight through along local `X`).
  - Sculpts monumental twin interlacing ivory ceramic (`white_plaster_02`) + deep Exolune teal
    (`teal`, role 1) structural ribbons soaring symmetrically outside `|Y| >= 5.2 m` and arching
    cleanly over `Z = 24.4..30.0 m`, carrying twin sweeping cantilevered blue PV wing canopies
    (`roof_laminate.py` coupled PV arrays verified across all 5 CITYLIB1 LODs), oval skylight
    cutout, warm slatted oak soffits, glowing elliptical warm LED cove rings (`light`, role 6),
    and 3D organic Voronoi-perforated golden timber spandrel ribs.
  - Builds a grand walkable 3-level station interior & exterior:
      * Ground Arrival Plaza (`Z = 0.120 m`, bottom `0.000 m`), monumental teal-lined parabolic
        arch underpasses, 2 raised stone Exolune botanical garden islands, and iconic glowing
        cylindrical glass+brass elevator tower (`CITYDOR1` Door #1: `elevator_ground_entry`).
      * Sweeping curved concrete exterior stair (`46` risers @ `0.1583 m <= 0.165 m`, `2.80 m` wide)
        with glass+brass balustrades rising from front-left plaza to Level 2 Central Crossing.
      * Twin Elevated Panoramic Glazed Concourse Wings (`FLOOR_L2_Z = 7.400 m`, `4.00 m` clear):
        West Oval Glazed Waiting Hall (`CITYDOR1` Door #2: `west_wing_entry`) and East Cantilevered
        Glazed Concourse Wing (`CITYDOR1` Door #3: `east_wing_entry`) wrapped by a cantilevered
        perimeter balcony promenade (`CITYDOR1` Door #4: `east_balcony_door`), complete with warm
        circular LED ceiling rings, glowing cyan FIDS departure boards (`control_screen`, role 20),
        curved ticketing/concierge counters, and slatted oak dividers.
      * Open-riser interior mezzanine stair (`30` risers @ `0.160 m <= 0.165 m`) rising along the
        North gallery (`Y = +7.80 m`) to the Level 3 Elevated Rail-Overlook Sky-Gallery
        (`Z = 12.200 m`, strictly `Y >= +5.30 m`) with unobstructed panoramic views of passing trains.
  - Exports `master.blend`, `master.glb`, `source.json`, `collision.json`, `walk_spec.json`,
    `doors.json`, `doors/*.glb`, and zero-conflict UV1 Cycles OPTIX GI `lightmap.png`.
"""
from __future__ import annotations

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
import surface_contacts

try:
    import review_batch_native
    _GPU_LOCK_FN = review_batch_native.gpu_lock
except Exception:
    _GPU_LOCK_FN = None


# ---------------------------------------------------------------------------
# Provenance, Paths & Shared Architectural Constants
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/interlaced_station/tripo-out/interlaced-station-50caf45f/model.glb"
)
REQUIRED_TRIPO_SHA256 = "11564ceab79af75e2e9792ae69bd9494d3f5378c8e5d5288d19faed95f4220e8"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")
DEFAULT_OUT = Path(r"G:/ExoluneAssets/vague3-aaa-2026-12-13/e2/interlaced_station")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact `settlement.py` & Rail Corridor Contracts
GROUND_Z = 0.000             # EXACT lo[2] = 0.000 (NO buried plinth!)
PLAZA_Z = 0.120              # Walkable stone arrival plaza (0.12 m gentle perimeter curb)
FLOOR_L2_Z = 8.400           # Elevated West & East glazed concourse interior oak floor (faithful to ref!)
DECK_L2_Z = 8.380            # Exterior balcony promenade & central bridge deck (20 mm flush)
CEIL_L2_Z = 13.600           # 5.20 m soaring panoramic glazed concourse wings!
ROOF_L2_TOP_Z = 14.350       # Sleek curved white fascia roof deck (2.85 m below rail tunnel!)
OVERLOOK_Z = 14.560          # Level 3 Elevated Rail-Overlook Sky-Gallery (strictly Y >= +5.30 m!)

RAIL_Y_LIMIT = 4.40          # Strict zero-triangle exclusion: |Y| <= 4.40 m
RAIL_Z_LO = 17.20            # Strict zero-triangle exclusion: Z in [17.20, 23.85]
RAIL_Z_HI = 23.85

# Ergonomic 1:1 human-scale constants
DOOR_HEIGHT_M = 2.34
DOOR_HANDLE_H = 1.05
BALUSTRADE_H = 1.05
EXT_STAIR_RISERS = 52        # 8.28 / 52 = 0.1592 m <= 0.165 m!
INT_STAIR_RISERS = 38        # 6.16 / 38 = 0.1621 m <= 0.165 m!
EXT_STAIR_HALF_W = 1.45      # 2.90 m clear grand sweeping exterior stair!
INT_STAIR_HALF_W = 1.02      # 2.04 m clear open-riser mezzanine stair!

# Key landmark anchors (shared with assemble_interlaced_station.py & check_interlaced_station.py)
ELEV_CX, ELEV_CY, ELEV_R = -2.60, -7.80, 2.05
PRIMARY_ENTRY_XY = (ELEV_CX, ELEV_CY - ELEV_R)

# Ground Plaza Landscaped Botanical Garden Islands: (name, cx, cy, rx, ry, z_top)
GARDEN_ISLANDS = [
    ("east_arch_garden",  11.80,  2.10, 2.55, 2.05, PLAZA_Z + 0.34),
    ("west_plaza_garden", -14.20, 4.10, 2.65, 2.15, PLAZA_Z + 0.34),
]

# East Wing Oval Skylight Cutout center & semi-axes (prominent glowing skylight eye!)
EAST_SKYLIGHT_CX = 19.90
EAST_SKYLIGHT_CY = -1.70
EAST_SKYLIGHT_RX = 4.10
EAST_SKYLIGHT_RY = 2.65

# Sweeping exterior stair control curve (centerline in XY from PLAZA_Z -> FLOOR_L2_Z)
EXT_STAIR_CTRL = [
    (-10.80, -19.20),
    (-19.80, -18.00),
    (-21.30, -11.40),
    (-14.40,  -8.75),
    ( -7.20,  -8.60),
]

# Interior North mezzanine stair endpoints (straight open-riser flight along Y = +7.80)
INT_STAIR_X0 = -3.40
INT_STAIR_X1 = 10.20
INT_STAIR_Y = 7.80


# ---------------------------------------------------------------------------
# Exclusive GPU Lock (shared across all parallel Wave 3 workers)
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
def gpu_lock(lock_path: Path = None, owner: str = "e2-interlaced-station", poll_s: float = 3.0):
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
# Mathematical Curve & BMesh CAD Helpers
# ---------------------------------------------------------------------------
def eval_bezier(ctrl_pts, t: float) -> Vector:
    """De Casteljau evaluation of an N-point Bezier curve."""
    pts = [Vector(p) for p in ctrl_pts]
    while len(pts) > 1:
        pts = [pts[i].lerp(pts[i + 1], t) for i in range(len(pts) - 1)]
    return pts[0]


def sample_catmull_rom(pts, segs_per_span: int = 10, closed: bool = False):
    """Smooth centripetal-like Catmull-Rom spline sampling returning list[Vector]."""
    arr = [Vector(p) for p in pts]
    n = len(arr)
    out = []
    if closed:
        spans = n
        get = lambda idx: arr[idx % n]
    else:
        spans = n - 1
        def get(idx):
            if idx < 0:
                return arr[0] + (arr[0] - arr[1])
            if idx >= n:
                return arr[-1] + (arr[-1] - arr[-2])
            return arr[idx]
    for i in range(spans):
        p0, p1, p2, p3 = get(i - 1), get(i), get(i + 1), get(i + 2)
        steps = segs_per_span if (i < spans - 1 or closed) else segs_per_span + 1
        for k in range(steps):
            t = k / float(segs_per_span)
            t2, t3 = t * t, t * t * t
            pt = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(pt)
    return out


def sample_ext_stair_curve(n_samples: int):
    """Return arc-length-parameterized (pos_2d, tangent_2d, right_2d, s_norm) along exterior stair."""
    dense = [eval_bezier(EXT_STAIR_CTRL, k / 240.0) for k in range(241)]
    cum = [0.0]
    for a, b in zip(dense, dense[1:]):
        cum.append(cum[-1] + (b - a).length)
    total = cum[-1]
    res = []
    for k in range(n_samples):
        s = k / float(n_samples - 1)
        target_d = s * total
        idx = int(np.searchsorted(cum, target_d))
        idx = max(1, min(len(dense) - 1, idx))
        frac = (target_d - cum[idx - 1]) / max(1e-9, cum[idx] - cum[idx - 1])
        p = dense[idx - 1].lerp(dense[idx], frac)
        p_prev = dense[max(0, idx - 2)]
        p_next = dense[min(len(dense) - 1, idx + 1)]
        tang = (p_next - p_prev).normalized()
        right = Vector((tang.y, -tang.x))
        res.append((p, tang, right, s))
    return res, total


def rounded_rect_xy(cx: float, cy: float, hx: float, hy: float, r: float, corner_segs: int = 6):
    """CCW rounded-rectangle loop in XY."""
    r = min(r, hx - 0.05, hy - 0.05)
    corners = [
        (cx + hx - r, cy - hy + r, -math.pi * 0.5, 0.0),
        (cx + hx - r, cy + hy - r, 0.0, math.pi * 0.5),
        (cx - hx + r, cy + hy - r, math.pi * 0.5, math.pi),
        (cx - hx + r, cy - hy + r, math.pi, math.pi * 1.5),
    ]
    pts = []
    for x0, y0, a0, a1 in corners:
        for k in range(corner_segs + 1):
            a = a0 + (a1 - a0) * (k / float(corner_segs))
            pts.append((x0 + r * math.cos(a), y0 + r * math.sin(a)))
    return pts


def ellipse_xy(cx: float, cy: float, rx: float, ry: float, n: int = 48):
    return [(cx + rx * math.cos(math.tau * k / n), cy + ry * math.sin(math.tau * k / n)) for k in range(n)]


def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_extruded_poly_bm(bm: bmesh.types.BMesh, pts_xy, z0: float, z1: float, bevel_top: float = 0.0):
    """Add a closed manifold extruded polygon to `bm` (handles convex & concave via tessellate_polygon)."""
    n = len(pts_xy)
    if n < 3:
        return
    # Ensure CCW winding
    area2 = sum(pts_xy[i][0] * pts_xy[(i + 1) % n][1] - pts_xy[(i + 1) % n][0] * pts_xy[i][1] for i in range(n))
    if area2 < 0:
        pts_xy = list(reversed(pts_xy))

    bot_v = [bm.verts.new((float(x), float(y), float(z0))) for x, y in pts_xy]
    if bevel_top > 1e-4:
        # Compute inward offset for crisp bullnose/chamfer rim
        cx = sum(p[0] for p in pts_xy) / n
        cy = sum(p[1] for p in pts_xy) / n
        mid_v = [bm.verts.new((float(x), float(y), float(z1 - bevel_top))) for x, y in pts_xy]
        top_v = []
        for x, y in pts_xy:
            dx, dy = cx - x, cy - y
            ln = max(1e-6, math.hypot(dx, dy))
            top_v.append(bm.verts.new((float(x + dx / ln * bevel_top * 0.7), float(y + dy / ln * bevel_top * 0.7), float(z1))))
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((bot_v[i], bot_v[j], mid_v[j], mid_v[i]))
            bm.faces.new((mid_v[i], mid_v[j], top_v[j], top_v[i]))
        top_pts = [Vector((v.co.x, v.co.y, v.co.z)) for v in top_v]
    else:
        top_v = [bm.verts.new((float(x), float(y), float(z1))) for x, y in pts_xy]
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
        top_pts = [Vector((v.co.x, v.co.y, v.co.z)) for v in top_v]

    bot_pts = [Vector((v.co.x, v.co.y, v.co.z)) for v in bot_v]
    for tri in tessellate_polygon([top_pts]):
        f = bm.faces.new((top_v[tri[0]], top_v[tri[1]], top_v[tri[2]]))
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
    for tri in tessellate_polygon([bot_pts]):
        f = bm.faces.new((bot_v[tri[0]], bot_v[tri[2]], bot_v[tri[1]]))
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()


def add_poly_with_holes_slab(bm: bmesh.types.BMesh, outer_xy, holes_xy, z0: float, z1: float):
    """Closed manifold horizontal slab with optional polygon holes (exact tessellation)."""
    loops_top = [[Vector((x, y, z1)) for x, y in outer_xy]]
    loops_bot = [[Vector((x, y, z0)) for x, y in outer_xy]]
    for h in holes_xy:
        loops_top.append([Vector((x, y, z1)) for x, y in h])
        loops_bot.append([Vector((x, y, z0)) for x, y in h])

    tv = [bm.verts.new(p) for lp in loops_top for p in lp]
    bv = [bm.verts.new(p) for lp in loops_bot for p in lp]

    for tri in tessellate_polygon(loops_top):
        f = bm.faces.new((tv[tri[0]], tv[tri[1]], tv[tri[2]]))
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
    for tri in tessellate_polygon(loops_bot):
        f = bm.faces.new((bv[tri[0]], bv[tri[2]], bv[tri[1]]))
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()

    off = 0
    for lp_idx, lp in enumerate(loops_top):
        m = len(lp)
        for i in range(m):
            j = (i + 1) % m
            if lp_idx == 0:
                bm.faces.new((bv[off + i], bv[off + j], tv[off + j], tv[off + i]))
            else:
                bm.faces.new((bv[off + j], bv[off + i], tv[off + i], tv[off + j]))
        off += m


def add_swept_ribbon_solid(
    bm: bmesh.types.BMesh,
    centerline: list[Vector],
    half_w_fn,
    half_h_fn,
    up_hint_fn=None,
    profile_pts=None,
    cap_ends: bool = True,
    clamp_z_min: float | None = 0.0,
):
    """Sweep a smooth rounded architectural ribbon cross-section along a 3D centerline with parallel transport."""
    if profile_pts is None:
        # Chamfered Class-A solarpunk ribbon cross-section (12 pts around unit oval-bevel box)
        profile_pts = [
            ( 1.00, -0.45), ( 0.92, -0.82), ( 0.55, -1.00),
            (-0.55, -1.00), (-0.92, -0.82), (-1.00, -0.45),
            (-1.00,  0.45), (-0.92,  0.82), (-0.55,  1.00),
            ( 0.55,  1.00), ( 0.92,  0.82), ( 1.00,  0.45),
        ]
    n_pts = len(centerline)
    rings = []
    prev_n = None
    for i, p in enumerate(centerline):
        s = i / float(max(1, n_pts - 1))
        if i == 0:
            tang = (centerline[1] - centerline[0]).normalized()
        elif i == n_pts - 1:
            tang = (centerline[-1] - centerline[-2]).normalized()
        else:
            tang = (centerline[i + 1] - centerline[i - 1]).normalized()

        hint = Vector(up_hint_fn(s, p, tang)) if up_hint_fn else Vector((0.0, 0.0, 1.0))
        if prev_n is None:
            side = tang.cross(hint)
            if side.length < 1e-4:
                side = tang.cross(Vector((0.0, 1.0, 0.0)))
            side.normalize()
            norm = side.cross(tang).normalized()
        else:
            # Blend parallel transport with gentle up_hint stabilization so ribbons never twist wildly
            pt_n = prev_n - tang * prev_n.dot(tang)
            if pt_n.length < 1e-4:
                pt_n = hint - tang * hint.dot(tang)
            pt_n.normalize()
            h_proj = hint - tang * hint.dot(tang)
            if h_proj.length > 0.25:
                h_proj.normalize()
                if h_proj.dot(pt_n) < 0:
                    h_proj = -h_proj
                norm = (pt_n * 0.78 + h_proj * 0.22).normalized()
            else:
                norm = pt_n
            side = tang.cross(norm).normalized()
            norm = side.cross(tang).normalized()
        prev_n = norm

        hw = float(half_w_fn(s))
        hh = float(half_h_fn(s))
        ring = []
        for u, v in profile_pts:
            pos = p + side * (u * hw) + norm * (v * hh)
            if clamp_z_min is not None and pos.z < clamp_z_min:
                pos.z = clamp_z_min
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    m = len(profile_pts)
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(m):
            kn = (k + 1) % m
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))

    if cap_ends:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def add_swept_ribbon_inlay(
    bm: bmesh.types.BMesh,
    centerline: list[Vector],
    half_w_fn,
    half_h_fn,
    up_hint_fn=None,
    side_sign: float = -1.0,
    width_frac: float = 0.74,
    proud_m: float = 0.04,
    clamp_z_min: float = 0.02,
):
    """Thin recessed/proud teal architectural inlay strip hugging the inner face (v = side_sign) of a ribbon."""
    n_pts = len(centerline)
    # Closed thin rectangular cross-section seated slightly proud of inner ribbon face
    t0 = side_sign * 0.94
    t1 = side_sign * (1.00 + proud_m)
    w = width_frac
    prof = [(-w, t0), (w, t0), (w, t1), (-w, t1)]
    add_swept_ribbon_solid(
        bm, centerline, half_w_fn, half_h_fn, up_hint_fn=up_hint_fn,
        profile_pts=prof, cap_ends=True, clamp_z_min=clamp_z_min,
    )


def add_cylinder_ring_led(bm: bmesh.types.BMesh, cx: float, cy: float, z: float, rx: float, ry: float,
                          tube_w: float = 0.14, tube_h: float = 0.08, segs: int = 48):
    """Glowing closed elliptical LED cove ring."""
    pts = [Vector((cx + rx * math.cos(math.tau * k / segs), cy + ry * math.sin(math.tau * k / segs), z)) for k in range(segs)]
    rings = []
    for k in range(segs):
        p = pts[k]
        rad = Vector((p.x - cx, p.y - cy, 0.0)).normalized()
        ring = [
            bm.verts.new(p - rad * (tube_w * 0.5) - Z_AXIS * (tube_h * 0.5)),
            bm.verts.new(p + rad * (tube_w * 0.5) - Z_AXIS * (tube_h * 0.5)),
            bm.verts.new(p + rad * (tube_w * 0.5) + Z_AXIS * (tube_h * 0.5)),
            bm.verts.new(p - rad * (tube_w * 0.5) + Z_AXIS * (tube_h * 0.5)),
        ]
        rings.append(ring)
    for i in range(segs):
        j = (i + 1) % segs
        for c in range(4):
            cn = (c + 1) % 4
            bm.faces.new((rings[i][c], rings[i][cn], rings[j][cn], rings[j][c]))


# ---------------------------------------------------------------------------
# Materials Kit (2K Poly Haven CC0 Scans + Exolune Native Roles)
# ---------------------------------------------------------------------------
def build_station_materials(scans: Path):
    mats = hst.build_materials(scans)
    # Primary monolithic shell ceramic (EXCLUSIVE material slot for `Tripo_Carved_Shell`!)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.94, 0.91, 0.86), rough=0.38, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.04, tex_mix=0.10,
    )
    # Distinct ceramic trim slot for concourse deck fascias, exterior stair spine & balcony rims
    # (keeps `Tripo_Carved_Shell` 100% isolated in its own material slot for check_batch_lods.py!)
    mats["ceramic_trim"] = hst.make_pbr_material(
        "ceramic_trim", "ceramic", tint=(0.915, 0.888, 0.842), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.08, tex_mix=0.18,
    )
    # Deep Exolune signature architectural teal for ribbon intrados & arch underpasses (role=1)
    mats["teal"] = hst.make_pbr_material(
        "teal", "teal", tint=(0.025, 0.145, 0.152), rough=0.38, metal=0.08,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.14, tex_mix=0.22,
    )
    # Warm travertine/concrete stone plaza & stair treads (role=7)
    mats["patio_stone"] = hst.make_pbr_material(
        "patio_stone", "stone", tint=(0.82, 0.78, 0.72), rough=0.54, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.24, tex_mix=0.48,
    )
    # Darker textured stone curb for botanical garden islands
    mats["garden_kerb"] = hst.make_pbr_material(
        "garden_kerb", "stone", tint=(0.66, 0.63, 0.57), rough=0.66, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.38, tex_mix=0.65,
    )
    # Rich organic planter soil (role=9 soil)
    mats["planter_soil"] = hst.make_pbr_material(
        "planter_soil", "soil", tint=(0.24, 0.19, 0.14), rough=0.94, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.58, tex_mix=0.82,
    )
    # Rich warm honey-cedar slatted canopy soffits (role=23 slatted_timber — glowing golden under wings!)
    mats["slatted_soffit"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.88, 0.56, 0.25), rough=0.40, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.38, tex_mix=0.82,
    )
    # Golden honey timber for Voronoi spandrel ribs & interior floors/counters (role=2 timber)
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.86, 0.64, 0.38), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.68,
    )
    mats["voronoi_wood"] = hst.make_pbr_material(
        "voronoi_timber", "timber", tint=(0.84, 0.50, 0.20), rough=0.34, metal=0.06,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.32, tex_mix=0.72,
    )
    # Warm brushed architectural brass for elevator tower, balcony handrails & accents (role=5 bronze)
    mats["brass"] = hst.make_pbr_material(
        "arch_brass", "bronze", tint=(0.76, 0.60, 0.34), rough=0.28, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.25,
    )
    # Dark architectural bronze mullions & PV perimeter frames (role=5 bronze)
    mats["frame"] = hst.make_pbr_material(
        "bronze_frame", "bronze", tint=(0.14, 0.13, 0.12), rough=0.34, metal=0.82,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.25,
    )
    # Brushed satin steel thresholds & stair stringers (role=19 satin_metal)
    mats["steel"] = hst.make_pbr_material(
        "satin_steel", "satin_metal", tint=(0.68, 0.70, 0.72), rough=0.28, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.20,
    )
    # Crystal-clear architectural glazing (role=28 arch_glass)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.82, 0.93, 0.94), rough=0.04, metal=0.0, alpha=0.22,
    )
    # Deep solar photovoltaic cells (role=3 solar)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.048, 0.125, 0.245), rough=0.18, metal=0.40,
    )
    # Glowing warm amber-gold architectural LED rings (role=6 light — native furnished lampDrive!)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.84, 0.54), rough=0.18, metal=0.0,
        emission=(1.0, 0.68, 0.30), emission_strength=11.0,
    )
    # Glowing cyan FIDS departure information screens (role=20 control_screen!)
    mats["fids"] = hst.make_pbr_material(
        "fids_screen", "control_screen", tint=(0.06, 0.34, 0.38), rough=0.14, metal=0.08,
        emission=(0.14, 0.80, 0.74), emission_strength=4.8,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: Wing Canopy Airfoil Surface Equations & Monumental Shell (`Tripo_Carved_Shell`)
# ---------------------------------------------------------------------------
def east_wing_z_bounds(x: float, y: float):
    """C-infinity smooth cupped cantilevered East PV wing canopy!
    Smooth parabolic gull-wing dome across Y (zero kinks -> clean 5-LOD roof_laminate!)
    so Z_bot >= 25.0 m across the rail corridor |Y| <= 4.6 m while curving gracefully down
    toward its South/North brows so the glistening curved blue PV field shines from Hero 3/4!
    """
    u = (x - 11.80) / 15.45  # -1 at inner root (-3.65), +1 at soaring East tip (+27.25)
    v = y / 16.40
    r2 = min(1.0, u * u + v * v)
    # Smooth soaring dorsal arch peaking at ~29.88 m along spine, curving smoothly down -2.70 m to Y=+/-16.4!
    z_top = 28.05 + 1.85 * u - 0.50 * (u * u) + 0.48 * (1.0 - (u - 0.25) ** 2) - 2.70 * (v * v)
    thick = 0.44 + 0.68 * max(0.0, 1.0 - r2) ** 0.75
    z_bot = z_top - thick
    return z_bot, z_top


def west_wing_z_bounds(x: float, y: float):
    """C-infinity smooth cupped cantilevered West PV wing canopy!
    Arches cleanly at Z_bot >= 24.8 m over the rail corridor |Y| <= 4.6 m and rolls smoothly
    down -2.60 m toward its South/North brows (zero kinks -> spotless 5-LOD PV fit!).
    """
    u = (x + 16.20) / 11.05  # -1 at far West tip (-27.25), +1 at inner East root (-5.15)
    v = y / 15.60
    r2 = min(1.0, u * u + v * v)
    z_top = 27.05 - 0.48 * u - 0.45 * (u * u) - 2.60 * (v * v)
    thick = 0.42 + 0.62 * max(0.0, 1.0 - r2) ** 0.75
    z_bot = z_top - thick
    return z_bot, z_top


def add_solid_wing_shell(bm: bmesh.types.BMesh, cx: float, cy: float, rx: float, ry: float,
                         z_fn, n_theta: int = 56, n_rad: int = 12,
                         hole=None, bm_soffit: bmesh.types.BMesh | None = None):
    """Build a watertight Class-A double-curved airfoil wing shell with optional smooth oval skylight hole!

    If `hole=(hcx, hcy, hrx, hry)` is provided, constructs a smooth harmonic interpolation between
    the inner oval skylight rim and the outer wing contour (zero boolean artifacts, 100% manifold!).
    """
    thetas = [math.tau * k / n_theta for k in range(n_theta)]

    def outer_xy(th):
        # Slightly organic aerodynamic manta-wing contour
        ct, st = math.cos(th), math.sin(th)
        pinch = 1.0 - 0.06 * (st * st)
        return cx + rx * ct * pinch, cy + ry * st

    if hole is None:
        # Solid disk-like top & bottom caps joined seamlessly at feathered perimeter edge
        top_rings = []
        bot_rings = []
        c_zb, c_zt = z_fn(cx, cy)
        top_center = bm.verts.new((cx, cy, c_zt))
        bot_center = bm.verts.new((cx, cy, c_zb))
        for ri in range(1, n_rad + 1):
            frac = ri / float(n_rad)
            # Slightly denser rings near outer rim for smooth bevel
            rf = math.sin(frac * math.pi * 0.5) if ri < n_rad else 1.0
            tr, br = [], []
            for th in thetas:
                ox, oy = outer_xy(th)
                x = cx + (ox - cx) * rf
                y = cy + (oy - cy) * rf
                zb, zt = z_fn(x, y)
                tr.append(bm.verts.new((x, y, zt)))
                br.append(bm.verts.new((x, y, zb)))
            top_rings.append(tr)
            bot_rings.append(br)

        # Center fan
        for k in range(n_theta):
            kn = (k + 1) % n_theta
            bm.faces.new((top_center, top_rings[0][k], top_rings[0][kn]))
            bm.faces.new((bot_center, bot_rings[0][kn], bot_rings[0][k]))
        # Concentric strips
        for r0, r1 in zip(top_rings, top_rings[1:]):
            for k in range(n_theta):
                kn = (k + 1) % n_theta
                bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
        for r0, r1 in zip(bot_rings, bot_rings[1:]):
            for k in range(n_theta):
                kn = (k + 1) % n_theta
                bm.faces.new((r0[kn], r1[kn], r1[k], r0[k]))
        # Rounded feathered bullnose outer rim connecting top_rings[-1] <-> bot_rings[-1]
        rim_mid = []
        for k, th in enumerate(thetas):
            ox, oy = outer_xy(th)
            zb, zt = z_fn(ox, oy)
            dx, dy = ox - cx, oy - cy
            ln = max(1e-6, math.hypot(dx, dy))
            rim_mid.append(bm.verts.new((ox + dx / ln * 0.16, oy + dy / ln * 0.16, 0.5 * (zb + zt))))
        for k in range(n_theta):
            kn = (k + 1) % n_theta
            bm.faces.new((top_rings[-1][k], rim_mid[k], rim_mid[kn], top_rings[-1][kn]))
            bm.faces.new((rim_mid[k], bot_rings[-1][k], bot_rings[-1][kn], rim_mid[kn]))

        # Warm slatted oak underside soffit panel inset cleanly (18 mm proud below underside)
        if bm_soffit is not None:
            s_center = bm_soffit.verts.new((cx, cy, c_zb - 0.022))
            s_rings = []
            for ri in range(1, 7):
                rf = 0.86 * (ri / 6.0)
                sr = []
                for th in thetas:
                    ox, oy = outer_xy(th)
                    x = cx + (ox - cx) * rf
                    y = cy + (oy - cy) * rf
                    zb, _ = z_fn(x, y)
                    sr.append(bm_soffit.verts.new((x, y, zb - 0.022)))
                s_rings.append(sr)
            for k in range(n_theta):
                kn = (k + 1) % n_theta
                bm_soffit.faces.new((s_center, s_rings[0][kn], s_rings[0][k]))
            for r0, r1 in zip(s_rings, s_rings[1:]):
                for k in range(n_theta):
                    kn = (k + 1) % n_theta
                    bm_soffit.faces.new((r0[kn], r1[kn], r1[k], r0[k]))
    else:
        # Annular wing shell with smooth oval skylight cutout (100% manifold, zero booleans!)
        hcx, hcy, hrx, hry = hole
        # Parameterize angles from hole center `(hcx, hcy)` so every radial ray hits BOTH inner oval & outer wing!
        outer_ray_pts = []
        inner_pts = []
        for th in thetas:
            dx, dy = math.cos(th), math.sin(th)
            inner_pts.append((hcx + hrx * dx, hcy + hry * dy))
            # Solve ray `(hcx + t*dx, hcy + t*dy)` intersection with outer ellipse `((x-cx)/rx)^2 + ((y-cy)/ry)^2 = 1`
            ox0, oy0 = hcx - cx, hcy - cy
            A = (dx / rx) ** 2 + (dy / ry) ** 2
            B = 2.0 * (ox0 * dx / (rx * rx) + oy0 * dy / (ry * ry))
            C = (ox0 / rx) ** 2 + (oy0 / ry) ** 2 - 1.0
            disc = max(0.0, B * B - 4.0 * A * C)
            t_hit = (-B + math.sqrt(disc)) / (2.0 * A)
            outer_ray_pts.append((hcx + t_hit * dx, hcy + t_hit * dy))

        top_rings, bot_rings = [], []
        for ri in range(n_rad + 1):
            frac = ri / float(n_rad)
            # Smooth easing so rings cluster gracefully near both skylight rim and outer wing brow
            rf = frac
            tr, br = [], []
            for k in range(n_theta):
                ix, iy = inner_pts[k]
                ox, oy = outer_ray_pts[k]
                x = ix + (ox - ix) * rf
                y = iy + (oy - iy) * rf
                zb, zt = z_fn(x, y)
                tr.append(bm.verts.new((x, y, zt)))
                br.append(bm.verts.new((x, y, zb)))
            top_rings.append(tr)
            bot_rings.append(br)

        # Top & bottom annular strips
        for r0, r1 in zip(top_rings, top_rings[1:]):
            for k in range(n_theta):
                kn = (k + 1) % n_theta
                bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
        for r0, r1 in zip(bot_rings, bot_rings[1:]):
            for k in range(n_theta):
                kn = (k + 1) % n_theta
                bm.faces.new((r0[kn], r1[kn], r1[k], r0[k]))

        # Outer rounded bullnose rim
        outer_mid = []
        for k in range(n_theta):
            ox, oy = outer_ray_pts[k]
            zb, zt = z_fn(ox, oy)
            dx, dy = ox - cx, oy - cy
            ln = max(1e-6, math.hypot(dx, dy))
            outer_mid.append(bm.verts.new((ox + dx / ln * 0.18, oy + dy / ln * 0.18, 0.5 * (zb + zt))))
        for k in range(n_theta):
            kn = (k + 1) % n_theta
            bm.faces.new((top_rings[-1][k], outer_mid[k], outer_mid[kn], top_rings[-1][kn]))
            bm.faces.new((outer_mid[k], bot_rings[-1][k], bot_rings[-1][kn], outer_mid[kn]))

        # Inner skylight oculus smooth bevel wall
        inner_mid = []
        for k in range(n_theta):
            ix, iy = inner_pts[k]
            zb, zt = z_fn(ix, iy)
            dx, dy = hcx - ix, hcy - iy
            ln = max(1e-6, math.hypot(dx, dy))
            inner_mid.append(bm.verts.new((ix + dx / ln * 0.10, iy + dy / ln * 0.10, 0.5 * (zb + zt))))
        for k in range(n_theta):
            kn = (k + 1) % n_theta
            bm.faces.new((top_rings[0][kn], inner_mid[kn], inner_mid[k], top_rings[0][k]))
            bm.faces.new((inner_mid[kn], bot_rings[0][kn], bot_rings[0][k], inner_mid[k]))

        # Warm slatted oak soffit covering underside of East wing (from inner rim out to 88% of wing!)
        if bm_soffit is not None:
            s_rings = []
            for ri in range(7):
                rf = 0.02 + 0.86 * (ri / 6.0)
                sr = []
                for k in range(n_theta):
                    ix, iy = inner_pts[k]
                    ox, oy = outer_ray_pts[k]
                    x = ix + (ox - ix) * rf
                    y = iy + (oy - iy) * rf
                    zb, _ = z_fn(x, y)
                    sr.append(bm_soffit.verts.new((x, y, zb - 0.022)))
                s_rings.append(sr)
            for r0, r1 in zip(s_rings, s_rings[1:]):
                for k in range(n_theta):
                    kn = (k + 1) % n_theta
                    bm_soffit.faces.new((r0[kn], r1[kn], r1[k], r0[k]))


def build_monumental_shell_and_ribbons(mats):
    """Build `Tripo_Carved_Shell` (monolithic white ceramic ribbons + twin PV wings),
    `teal_ribbon_inlays`, `canopy_soffit_timber`, and `canopy_led_rings`.

    Every single ribbon stays strictly outside `|Y| <= 4.75 m` while in `Z in [16.85, 24.15 m]`,
    arching cleanly OVER `Z >= 24.30 m` to give 100% clearance for the suspended guideway & trains!
    """
    bm_shell = bmesh.new()
    bm_teal = bmesh.new()
    bm_soffit = bmesh.new()
    bm_led = bmesh.new()

    # ------------------------------------------------------------------
    # 1. Twin Cantilevered Wing Canopies (ZERO outer stilts — pure floating cantilevers!)
    # ------------------------------------------------------------------
    add_solid_wing_shell(
        bm_shell, cx=11.80, cy=0.00, rx=15.45, ry=16.40,
        z_fn=east_wing_z_bounds, n_theta=64, n_rad=13,
        hole=(EAST_SKYLIGHT_CX, EAST_SKYLIGHT_CY, EAST_SKYLIGHT_RX, EAST_SKYLIGHT_RY),
        bm_soffit=bm_soffit,
    )
    add_solid_wing_shell(
        bm_shell, cx=-16.20, cy=0.00, rx=11.05, ry=15.60,
        z_fn=west_wing_z_bounds, n_theta=56, n_rad=11,
        hole=None,
        bm_soffit=bm_soffit,
    )

    # Glowing elliptical warm LED cove rings tracing both cantilevered wing undersides!
    def add_curved_wing_led(cx, cy, rx, ry, z_fn, segs=56, tube_w=0.20, tube_h=0.10):
        pts = []
        for k in range(segs):
            a = math.tau * k / segs
            x = cx + rx * math.cos(a)
            y = cy + ry * math.sin(a)
            zb, _ = z_fn(x, y)
            pts.append(Vector((x, y, zb - 0.055)))
        rings = []
        for k in range(segs):
            p = pts[k]
            rad = Vector((p.x - cx, p.y - cy, 0.0)).normalized()
            rings.append([
                bm_led.verts.new(p - rad * (tube_w * 0.5) - Z_AXIS * (tube_h * 0.5)),
                bm_led.verts.new(p + rad * (tube_w * 0.5) - Z_AXIS * (tube_h * 0.5)),
                bm_led.verts.new(p + rad * (tube_w * 0.5) + Z_AXIS * (tube_h * 0.5)),
                bm_led.verts.new(p - rad * (tube_w * 0.5) + Z_AXIS * (tube_h * 0.5)),
            ])
        for i in range(segs):
            j = (i + 1) % segs
            for c in range(4):
                cn = (c + 1) % 4
                bm_led.faces.new((rings[i][c], rings[i][cn], rings[j][cn], rings[j][c]))

    add_curved_wing_led(EAST_SKYLIGHT_CX, EAST_SKYLIGHT_CY, EAST_SKYLIGHT_RX + 0.55, EAST_SKYLIGHT_RY + 0.55, east_wing_z_bounds, segs=48, tube_w=0.24, tube_h=0.11)
    add_curved_wing_led(11.80, 0.00, 12.60, 13.00, east_wing_z_bounds, segs=60, tube_w=0.22, tube_h=0.10)
    add_curved_wing_led(-16.20, 0.00, 8.60, 11.60, west_wing_z_bounds, segs=56, tube_w=0.22, tube_h=0.10)

    # ------------------------------------------------------------------
    # 2. Monumental Interlaced Ribbon A (Broad Sculptural Front-Right Diagonal Giant S-Loop!)
    #    Flared triangular ceramic foot at (+5.8, -12.2, 0.0), sweeping boldly UP-LEFT across
    #    the elevator tower & front facade (|Y| >= 6.8 m through rail heights!), soaring high
    #    over the iconic upper-left crest loop (Z=29.0 m), and descending cleanly on North side!
    # ------------------------------------------------------------------
    rib_a_ctrl = [
        (  6.20, -12.60,  0.00),
        (  3.40, -11.30,  4.80),
        ( -0.60, -10.50, 10.60),
        ( -4.80,  -9.60, 16.40),
        ( -7.80,  -8.00, 22.00),   # Y = -8.0 (inner face <= -6.4 m, 2.0 m clear of rail!)
        ( -8.60,  -4.40, 27.30),   # Bottom >= 26.0 m (> 23.85 m!)
        ( -7.20,   0.40, 28.95),   # Iconic dramatic upper-left crest loop!
        ( -3.60,   5.60, 27.50),   # Bottom >= 26.2 m
        (  1.20,   9.20, 22.00),   # Y = +9.2 (inner face >= +7.6 m!)
        (  5.60,  11.80, 14.50),   # Y = +11.8 (North of Overlook Gallery Y<=10.6!)
        (  9.40,  12.80,  6.50),
        ( 11.60,  13.40,  0.00),
    ]
    rib_a = sample_catmull_rom(rib_a_ctrl, segs_per_span=8)
    hw_a = lambda s: 1.80 + 1.95 * max(0.0, 1.0 - 3.6 * min(s, 1.0 - s)) ** 1.45
    hh_a = lambda s: 1.02 + 0.50 * max(0.0, 1.0 - 3.2 * min(s, 1.0 - s)) ** 1.25
    hint_a = lambda s, p, t: (0.0, -p.y / max(1.0, abs(p.y)) * 0.35, 1.0)
    add_swept_ribbon_solid(bm_shell, rib_a, hw_a, hh_a, up_hint_fn=hint_a, clamp_z_min=0.0)
    add_swept_ribbon_inlay(bm_teal, rib_a, hw_a, hh_a, up_hint_fn=hint_a, side_sign=-1.0, width_frac=0.80, proud_m=0.06)

    # ------------------------------------------------------------------
    # 3. Monumental Interlaced Ribbon B (Counter-Crossing Diagonal Arch Carrying East Wing Root!)
    #    Springs from broad flared pier left of elevator (-5.6, -12.0, 0.0), rises boldly UP-RIGHT
    #    framing the Voronoi spandrel eye, merges seamlessly into the East Wing structural spine
    #    at Z=25.5..26.0 m (ZERO outer columns needed!), and sweeps down to North-West pier!
    # ------------------------------------------------------------------
    rib_b_ctrl = [
        ( -5.60, -12.20,  0.00),
        ( -3.80, -10.80,  5.60),
        ( -1.00,  -9.80, 12.20),
        (  2.20,  -9.00, 18.40),   # Y = -9.0 (inner face <= -7.2 m!)
        (  4.80,  -8.20, 23.30),   # Y = -8.2 (inner face <= -6.4 m!)
        (  7.20,  -5.80, 25.55),   # Strictly |Y|>4.4 until bottom >= 24.65 m!
        (  8.40,   0.20, 26.00),   # Structural cantilevered spine carrying East Wing cleanly!
        (  4.40,   6.20, 25.55),
        ( -1.20,   9.60, 21.00),   # Y = +9.6 (inner face >= +7.8 m!)
        ( -6.80,  11.80, 13.80),   # Clear of North Overlook Gallery!
        (-10.40,  12.80,  6.20),
        (-12.40,  13.40,  0.00),
    ]
    rib_b = sample_catmull_rom(rib_b_ctrl, segs_per_span=8)
    hw_b = lambda s: 1.65 + 1.55 * max(0.0, 1.0 - 3.8 * min(s, 1.0 - s)) ** 1.4
    hh_b = lambda s: 0.78 + 0.42 * max(0.0, 1.0 - 3.4 * min(s, 1.0 - s)) ** 1.2
    add_swept_ribbon_solid(bm_shell, rib_b, hw_b, hh_b, up_hint_fn=hint_a, clamp_z_min=0.0)
    add_swept_ribbon_inlay(bm_teal, rib_b, hw_b, hh_b, up_hint_fn=hint_a, side_sign=-1.0, width_frac=0.78, proud_m=0.06)

    # ------------------------------------------------------------------
    # 4. West Sculptural C-Cradle Loop + Arching Upper Halo (Wrapping West Oval Glazed Pod!)
    #    Sweeps boldly around the West Oval Hall (Z=8.4..13.6 m) from ground piers up around
    #    the West nose (X=-20.6) and curves smoothly OVER its upper brow (Z=14.8 m) right into
    #    the inner West Wing root (ZERO clumsy vertical outer stilts!).
    # ------------------------------------------------------------------
    west_cradle_ctrl = [
        (-12.40,  -6.20,  0.00),   # Anchored cleanly behind curved exterior stair!
        (-16.20,  -6.00,  4.80),
        (-19.80,  -4.60,  8.80),
        (-20.80,   0.00, 11.20),   # Iconic sculpted white+teal West C-nose wrapping the oval pod!
        (-19.80,   5.00,  8.80),
        (-16.20,   7.80,  4.80),
        (-13.00,  10.40,  0.00),
    ]
    west_cradle = sample_catmull_rom(west_cradle_ctrl, segs_per_span=8)
    hw_wc = lambda s: 1.50 + 0.95 * max(0.0, 1.0 - 3.8 * min(s, 1.0 - s)) ** 1.3
    hh_wc = lambda s: 0.88 + 0.30 * math.sin(s * math.pi)
    hint_wc = lambda s, p, t: (1.0, 0.0, 0.35)
    add_swept_ribbon_solid(bm_shell, west_cradle, hw_wc, hh_wc, up_hint_fn=hint_wc, clamp_z_min=0.0)
    add_swept_ribbon_inlay(bm_teal, west_cradle, hw_wc, hh_wc, up_hint_fn=hint_wc, side_sign=1.0, width_frac=0.78, proud_m=0.06)

    # Iconic West Upper Sweeping Cradle Arch: liquid-smooth organic continuation from the West
    # C-cradle nose curving gracefully over the West Oval roof brow and into the West PV Wing root!
    for sy in (-1.0, 1.0):
        w_root_ctrl = [
            (-19.80, sy * 3.80, 10.60),   # Blends tangentially out of the West C-nose loop!
            (-19.60, sy * 5.20, 13.40),   # Sweeps smoothly around West Oval upper shoulder!
            (-16.80, sy * 6.80, 15.60),   # Cradles West Oval roof brow cleanly!
            (-13.60, sy * 7.80, 18.60),   # Strictly |Y| = 7.8 m (inner face >= 6.2 m!)
            (-12.20, sy * 7.40, 22.40),   # Sweeps smoothly up toward central West Wing root!
            (-13.20, sy * 5.60, 25.00),   # Anchors cleanly into West PV Wing inner root spine!
        ]
        w_root = sample_catmull_rom(w_root_ctrl, segs_per_span=6)
        hw_wr = lambda s: 1.38 - 0.16 * s
        hh_wr = lambda s: 0.78
        hint_wr = lambda s, p, t, sy=sy: (0.15, -sy * 0.75, 0.65)
        add_swept_ribbon_solid(bm_shell, w_root, hw_wr, hh_wr, up_hint_fn=hint_wr, clamp_z_min=0.0)
        add_swept_ribbon_inlay(bm_teal, w_root, hw_wr, hh_wr, up_hint_fn=hint_wr, side_sign=1.0, width_frac=0.74, proud_m=0.05)

    # ------------------------------------------------------------------
    # 5. Monumental East Parabolic Arch Underpass Vault (Bottom-Right Hero Feature!)
    #    Crowns cleanly at Z=7.05 m (top <= 8.05 m < DECK_L2_Z=8.38 m!) snugly underneath
    #    the cantilevered East Concourse slab so the balcony deck stays 100% flush & open!
    # ------------------------------------------------------------------
    for sy in (-1.0, 1.0):
        e_under_ctrl = [
            ( 4.80, sy * 9.80, 0.00),
            ( 7.20, sy * 9.20, 4.70),
            (11.80, sy * 8.60, 7.05),   # Top <= 8.02 m, seated cleanly BELOW East Balcony floor (8.38 m)!
            (16.60, sy * 9.20, 4.70),
            (19.00, sy * 9.80, 0.00),
        ]
        e_under = sample_catmull_rom(e_under_ctrl, segs_per_span=8)
        hw_eu = lambda s: 1.80 + 1.20 * max(0.0, 1.0 - 3.6 * min(s, 1.0 - s)) ** 1.35
        hh_eu = lambda s: 0.88 + 0.34 * max(0.0, 1.0 - 3.6 * min(s, 1.0 - s))
        add_swept_ribbon_solid(bm_shell, e_under, hw_eu, hh_eu, clamp_z_min=0.0)
        add_swept_ribbon_inlay(bm_teal, e_under, hw_eu, hh_eu, side_sign=-1.0, width_frac=0.82, proud_m=0.06)

    # Inner deep-teal parabolic arch barrel-rib connecting South & North East arches overhead
    for ix_arch in (7.80, 15.80):
        vault_ctrl = [
            (ix_arch, -8.80, 5.20),
            (ix_arch, -4.40, 6.95),
            (ix_arch,  0.00, 7.20),
            (ix_arch,  4.40, 6.95),
            (ix_arch,  8.80, 5.20),
        ]
        vc = sample_catmull_rom(vault_ctrl, segs_per_span=5)
        add_swept_ribbon_solid(bm_shell, vc, lambda s: 1.45, lambda s: 0.56, clamp_z_min=0.0)
        add_swept_ribbon_inlay(bm_teal, vc, lambda s: 1.45, lambda s: 0.56, side_sign=-1.0, width_frac=0.84, proud_m=0.05)

    # ------------------------------------------------------------------
    # 6. Signature North Sculptural Arrival Arch Ribbon (grounds North Y=+21.25 footprint!)
    # ------------------------------------------------------------------
    north_arch_ctrl = [
        (-9.50, 18.80, 0.00),
        (-5.20, 20.10, 4.80),
        ( 0.00, 20.45, 6.40),
        ( 5.20, 20.10, 4.80),
        ( 9.50, 18.80, 0.00),
    ]
    north_arch = sample_catmull_rom(north_arch_ctrl, segs_per_span=6)
    hw_na = lambda s: 1.05 + 0.65 * max(0.0, 1.0 - 3.6 * min(s, 1.0 - s)) ** 1.3
    hh_na = lambda s: 0.56
    add_swept_ribbon_solid(bm_shell, north_arch, hw_na, hh_na, clamp_z_min=0.0)
    add_swept_ribbon_inlay(bm_teal, north_arch, hw_na, hh_na, side_sign=-1.0, width_frac=0.74, proud_m=0.05)

    for bm in (bm_shell, bm_teal, bm_soffit, bm_led):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    shell_obj = hst.link_mesh("Tripo_Carved_Shell", bm_shell, mats["shell"], smooth=True, sharp_deg=48.0, uv_scale=0.18)
    teal_obj = hst.link_mesh("teal_ribbon_inlays", bm_teal, mats["teal"], smooth=True, sharp_deg=45.0, uv_scale=0.22)
    soffit_obj = hst.link_mesh("canopy_soffit_timber", bm_soffit, mats["slatted_soffit"], smooth=True, sharp_deg=45.0, uv_scale=0.35)
    led_obj = hst.link_mesh("canopy_led_rings", bm_led, mats["led"], smooth=True, sharp_deg=45.0, uv_scale=1.0)
    return shell_obj, [teal_obj, soffit_obj, led_obj]


# ---------------------------------------------------------------------------
# Stage 2: Coupled Twin-Wing Photovoltaic Laminates (`roof_laminate.py` — 5 LODs!)
# ---------------------------------------------------------------------------
def build_twin_pv_laminate(shell_obj, mats):
    """Fit TWO coupled curved solar PV fields (`west_wing_pv` and `east_wing_pv`) onto
    `Tripo_Carved_Shell` via immutable `roof_laminate.py`, verified for zero breakthrough.
    """
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def make_field_outline(cx, cy, rx, ry, segs):
        # Smooth super-elliptical almond PV outline well inside the solid dorsal wing roof
        pts = []
        for k in range(segs):
            a = math.tau * k / segs
            ca, sa = math.cos(a), math.sin(a)
            pts.append([
                round(cx + rx * (abs(ca) ** 0.92) * (1.0 if ca >= 0 else -1.0), 4),
                round(cy + ry * (abs(sa) ** 0.92) * (1.0 if sa >= 0 else -1.0), 4),
            ])
        return pts

    # Two sweeping coupled PV fields following the cupped gull-wing camber!
    # 1) `east_wing_pv`: Broad curved dorsal crest of East Wing (strictly west of oval skylight X>=15.8!)
    # 2) `west_wing_pv`: Sweeping curved dorsal crown of West Wing (X in [-25.0, -10.0], clear of Ribbon A!)
    field_defs = [
        dict(
            name="east_wing_pv",
            origin=[6.60, 0.00],
            u=[1.0, 0.0],
            outline=make_field_outline(6.60, 0.00, 7.20, 11.80, 48),
            rings=11,
            height=[21.50, 30.20],
            points=1000,
        ),
        dict(
            name="west_wing_pv",
            origin=[-17.50, 0.00],
            u=[1.0, 0.0],
            outline=make_field_outline(-17.50, 0.00, 6.80, 11.40, 48),
            rings=10,
            height=[20.50, 28.00],
            points=1000,
        ),
    ]

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for field in field_defs:
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"ROOF {field['name']}: {report}", flush=True)
        specs.append(field)
        u_vec = np.asarray(field["u"])
        axes = np.column_stack((u_vec, [-u_vec[1], u_vec[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.22)
        for mesh_bm, tris in zip(parts, (glass, rim)):
            layer = mesh_bm.loops.layers.uv.get("UVMap") or mesh_bm.loops.layers.uv.new("UVMap")
            verts = {k: mesh_bm.verts.new(panel[k]) for k in np.unique(tris)}
            for tri in tris:
                face = mesh_bm.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], smooth=True, sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects roof")

    laminate = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: Signature 3D Organic Voronoi-Perforated Golden Timber Spandrel Ribs
# ---------------------------------------------------------------------------
def build_voronoi_spandrel_ribs(mats):
    """Generate true 3D Voronoi-cellular organic golden timber spandrel ribs tucked cleanly
    inside BOTH South (`Y ~ -8.4 m`) and North (`Y ~ +8.4 m`) upper ribbon arch pockets
    (100% clear of the `|Y| <= 4.40 m` rail tunnel!).
    """
    bm_vor = bmesh.new()

    # Deterministic organic Voronoi cell centers inside a teardrop/almond spandrel domain u in [-1,1], v in [-1,1]
    seeds = [
        (-0.55, -0.45), ( 0.05, -0.52), ( 0.58, -0.35),
        (-0.62,  0.08), (-0.12, -0.04), ( 0.38,  0.05), ( 0.72,  0.18),
        (-0.38,  0.52), ( 0.14,  0.48), ( 0.52,  0.56),
        (-0.08,  0.76),
    ]
    # Compute Voronoi dual edges (perpendicular bisectors clipped to spandrel boundary) -> organic perforated cells!
    # Build clean rounded polygonal cell rings around each seed (shrunk inward by strut half-width)
    # and loft solid struts between adjacent rings + outer almond frame!
    def clip_halfplane(poly, px, py, nx, ny):
        """Clip 2D CCW polygon to `(x - px)*nx + (y - py)*ny <= 0`."""
        if not poly:
            return []
        out = []
        n = len(poly)
        for i in range(n):
            a = poly[i]
            b = poly[(i + 1) % n]
            da = (a[0] - px) * nx + (a[1] - py) * ny
            db = (b[0] - px) * nx + (b[1] - py) * ny
            if da <= 0:
                out.append(a)
                if db > 0:
                    t = da / (da - db)
                    out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            elif db <= 0:
                t = da / (da - db)
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        return out

    def chaikin_round(poly, iters=1):
        p = list(poly)
        for _ in range(iters):
            nxt = []
            n = len(p)
            for i in range(n):
                a, b = p[i], p[(i + 1) % n]
                nxt.append((0.76 * a[0] + 0.24 * b[0], 0.76 * a[1] + 0.24 * b[1]))
                nxt.append((0.24 * a[0] + 0.76 * b[0], 0.24 * a[1] + 0.76 * b[1]))
            p = nxt
        return p

    # Outer teardrop/almond spandrel envelope in normalized (u, v)
    outer_uv = []
    for k in range(28):
        a = math.tau * k / 28.0
        ca, sa = math.cos(a), math.sin(a)
        u = 0.94 * ca
        v = 0.88 * sa * (0.86 + 0.16 * ca)
        outer_uv.append((u, v))

    # Compute exact clipped Voronoi cell polygons
    cells_uv = []
    for i, (sx, sy) in enumerate(seeds):
        poly = list(outer_uv)
        for j, (ox, oy) in enumerate(seeds):
            if i == j:
                continue
            mx, my = 0.5 * (sx + ox), 0.5 * (sy + oy)
            nx, ny = ox - sx, oy - sy
            poly = clip_halfplane(poly, mx, my, nx, ny)
        if len(poly) >= 3:
            cells_uv.append((sx, sy, poly))

    # Build BOTH South spandrel pocket (iconic front view!) and North symmetric spandrel pocket
    for sy_side in (-1.0, 1.0):
        # Curved mapping from (u, v) into 3D arch pocket strictly at |Y| in [7.2, 9.0], Z in [15.5, 24.4]!
        def uv_to_3d(u, v, depth_off=0.0):
            # Tilted almond nestled snugly inside the arch eye between Ribbon A, Ribbon B & East Wing root!
            x = 0.15 + 3.60 * u + 0.85 * v
            z = 20.15 + 3.65 * v + 1.15 * u
            # Hugs the inner crossing sweep strictly at |Y| >= 7.2 m (100% clear of rail tunnel!)
            y = sy_side * (8.75 - 0.60 * v - 0.32 * u * u) + sy_side * depth_off
            return Vector((x, y, z))

        half_d = 0.24
        # 1. Outer solid sculpted golden timber rim framing the spandrel pocket
        n_o = len(outer_uv)
        for k in range(n_o):
            kn = (k + 1) % n_o
            u0, v0 = outer_uv[k]
            u1, v1 = outer_uv[kn]
            in0 = (u0 * 0.88, v0 * 0.88)
            in1 = (u1 * 0.88, v1 * 0.88)
            p_f0, p_f1 = uv_to_3d(u0, v0, half_d), uv_to_3d(u1, v1, half_d)
            p_b0, p_b1 = uv_to_3d(u0, v0, -half_d), uv_to_3d(u1, v1, -half_d)
            q_f0, q_f1 = uv_to_3d(in0[0], in0[1], half_d), uv_to_3d(in1[0], in1[1], half_d)
            q_b0, q_b1 = uv_to_3d(in0[0], in0[1], -half_d), uv_to_3d(in1[0], in1[1], -half_d)
            vs = [bm_vor.verts.new(p) for p in (p_f0, p_f1, q_f1, q_f0, p_b0, p_b1, q_b1, q_b0)]
            bm_vor.faces.new((vs[0], vs[1], vs[2], vs[3]))
            bm_vor.faces.new((vs[7], vs[6], vs[5], vs[4]))
            bm_vor.faces.new((vs[0], vs[4], vs[5], vs[1]))
            bm_vor.faces.new((vs[3], vs[2], vs[6], vs[7]))

        # 2. Each Voronoi cell web: annular organic rib from cell boundary inward to rounded oval aperture!
        for sx, sy, poly in cells_uv:
            cx_c = sum(p[0] for p in poly) / len(poly)
            cy_c = sum(p[1] for p in poly) / len(poly)
            # Round outer & inner rings (inner aperture shrunk by 0.72 -> crisp organic cellular timber web!)
            outer_r = chaikin_round(poly, iters=1)
            inner_r = [(cx_c + (px - cx_c) * 0.70, cy_c + (py - cy_c) * 0.70) for px, py in outer_r]
            m = len(outer_r)
            of_v = [bm_vor.verts.new(uv_to_3d(u, v, half_d)) for u, v in outer_r]
            ob_v = [bm_vor.verts.new(uv_to_3d(u, v, -half_d)) for u, v in outer_r]
            if_v = [bm_vor.verts.new(uv_to_3d(u, v, half_d)) for u, v in inner_r]
            ib_v = [bm_vor.verts.new(uv_to_3d(u, v, -half_d)) for u, v in inner_r]
            for k in range(m):
                kn = (k + 1) % m
                bm_vor.faces.new((of_v[k], of_v[kn], if_v[kn], if_v[k]))
                bm_vor.faces.new((ib_v[k], ib_v[kn], ob_v[kn], ob_v[k]))
                bm_vor.faces.new((if_v[k], if_v[kn], ib_v[kn], ib_v[k]))
                bm_vor.faces.new((ob_v[k], ob_v[kn], of_v[kn], of_v[k]))

    bmesh.ops.recalc_face_normals(bm_vor, faces=bm_vor.faces)
    return hst.link_mesh("voronoi_spandrel_ribs", bm_vor, mats["voronoi_wood"], smooth=True, sharp_deg=42.0, uv_scale=0.6)


# ---------------------------------------------------------------------------
# Stage 4: Ground Arrival Plaza, Botanical Garden Islands, Elevated Decks & Stairs
# ---------------------------------------------------------------------------
def build_plaza_decks_and_stairs(mats):
    objs = []

    # 1. Ground Arrival Stone Concourse Plaza (`lo[2] = 0.000`, top = `PLAZA_Z = 0.120 m`!)
    #    Graceful rounded stadium plaza framing the arch underpasses & stair foot
    bm_plaza = bmesh.new()
    plaza_poly = rounded_rect_xy(0.0, -0.35, 22.00, 20.80, 10.20, corner_segs=8)
    add_extruded_poly_bm(bm_plaza, plaza_poly, GROUND_Z, PLAZA_Z, bevel_top=0.04)
    bmesh.ops.recalc_face_normals(bm_plaza, faces=bm_plaza.faces)
    objs.append(hst.link_mesh("ground_arrival_plaza", bm_plaza, mats["patio_stone"], smooth=False, uv_scale=0.35))

    # 2. Ground Botanical Garden Islands (raised stone curbs + organic soil beds)
    bm_kerb = bmesh.new()
    bm_soil = bmesh.new()
    for _gname, gx, gy, rx, ry, z_top in GARDEN_ISLANDS:
        outer_g = ellipse_xy(gx, gy, rx, ry, 32)
        inner_g = ellipse_xy(gx, gy, rx - 0.24, ry - 0.24, 32)
        add_poly_with_holes_slab(bm_kerb, outer_g, [inner_g], PLAZA_Z - 0.02, z_top)
        add_extruded_poly_bm(bm_soil, ellipse_xy(gx, gy, rx - 0.22, ry - 0.22, 28), PLAZA_Z, z_top - 0.06)
    for bm in (bm_kerb, bm_soil):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs.append(hst.link_mesh("plaza_garden_kerbs", bm_kerb, mats["garden_kerb"], smooth=True, sharp_deg=35.0, uv_scale=0.6))
    objs.append(hst.link_mesh("plaza_garden_soil", bm_soil, mats["planter_soil"], smooth=False, uv_scale=0.5))

    # 3. Sweeping Curved Concrete Exterior Staircase (Z = PLAZA_Z -> FLOOR_L2_Z, 46 risers @ 0.1583 m!)
    bm_st_body = bmesh.new()
    bm_st_treads = bmesh.new()
    bm_st_glass = bmesh.new()
    bm_st_brass = bmesh.new()

    curve_samples, _ = sample_ext_stair_curve(EXT_STAIR_RISERS + 1)
    # Continuous sculptural concrete ribbon soffit spine underneath the treads
    # (solid sweeping skirt down to GROUND_Z on the lower front arc `s <= 0.36`, matching ref!)
    spine_rings = []
    for k, (p2, _t2, r2, s) in enumerate(curve_samples):
        z_top = PLAZA_Z + (FLOOR_L2_Z - PLAZA_Z) * s
        if s <= 0.34:
            z_bot = GROUND_Z
        else:
            lift_t = min(1.0, (s - 0.34) / 0.24)
            smooth_t = lift_t * lift_t * (3.0 - 2.0 * lift_t)
            z_bot = max(GROUND_Z, (z_top - 0.72) * smooth_t)
        hw = EXT_STAIR_HALF_W + 0.22
        skirt_flare = 0.65 * max(0.0, 1.0 - s / 0.42) ** 1.5
        p_l = p2 - r2 * hw
        p_r = p2 + r2 * hw
        p_lm = p2 - r2 * (hw + skirt_flare)
        p_rm = p2 + r2 * (hw - 0.18)
        ring = [
            bm_st_body.verts.new((p_l.x, p_l.y, z_top - 0.02)),
            bm_st_body.verts.new((p_r.x, p_r.y, z_top - 0.02)),
            bm_st_body.verts.new((p_rm.x, p_rm.y, z_bot)),
            bm_st_body.verts.new((p_lm.x, p_lm.y, z_bot)),
        ]
        spine_rings.append(ring)
    for r0, r1 in zip(spine_rings, spine_rings[1:]):
        for c in range(4):
            cn = (c + 1) % 4
            bm_st_body.faces.new((r0[c], r0[cn], r1[cn], r1[c]))
    bm_st_body.faces.new(list(reversed(spine_rings[0])))
    bm_st_body.faces.new(spine_rings[-1])

    # 46 crisp architectural stone stair treads (exact riser 0.1583 m!)
    for k in range(EXT_STAIR_RISERS):
        p0, _t0, r0, s0 = curve_samples[k]
        p1, _t1, r1, s1 = curve_samples[k + 1]
        z0 = PLAZA_Z + (FLOOR_L2_Z - PLAZA_Z) * s0
        z1 = PLAZA_Z + (FLOOR_L2_Z - PLAZA_Z) * s1
        hw = EXT_STAIR_HALF_W + 0.04
        # Slight overlap into next riser for solid closed step geometry
        a0, b0 = p0 - r0 * hw, p0 + r0 * hw
        a1, b1 = p1 - r1 * hw, p1 + r1 * hw
        zb = max(GROUND_Z, z0 - 0.04)
        vs = [
            bm_st_treads.verts.new((a0.x, a0.y, zb)),
            bm_st_treads.verts.new((b0.x, b0.y, zb)),
            bm_st_treads.verts.new((b1.x, b1.y, zb)),
            bm_st_treads.verts.new((a1.x, a1.y, zb)),
            bm_st_treads.verts.new((a0.x, a0.y, z1)),
            bm_st_treads.verts.new((b0.x, b0.y, z1)),
            bm_st_treads.verts.new((b1.x, b1.y, z1)),
            bm_st_treads.verts.new((a1.x, a1.y, z1)),
        ]
        bm_st_treads.faces.new((vs[4], vs[5], vs[6], vs[7]))  # top tread
        bm_st_treads.faces.new((vs[0], vs[1], vs[5], vs[4]))  # riser front
        bm_st_treads.faces.new((vs[1], vs[2], vs[6], vs[5]))  # right side
        bm_st_treads.faces.new((vs[3], vs[0], vs[4], vs[7]))  # left side
        bm_st_treads.faces.new((vs[2], vs[3], vs[7], vs[6]))  # back
        bm_st_treads.faces.new((vs[3], vs[2], vs[1], vs[0]))  # bottom

    # Continuous curved glass + brushed-brass handrails along BOTH sides of exterior stair
    bal_samples, _ = sample_ext_stair_curve(24)
    for side_sign in (-1.0, 1.0):
        off_r = side_sign * (EXT_STAIR_HALF_W + 0.10)
        pts_bot = []
        pts_top = []
        for p2, _t2, r2, s in bal_samples:
            z_b = PLAZA_Z + (FLOOR_L2_Z - PLAZA_Z) * s
            p = p2 + r2 * off_r
            pts_bot.append(Vector((p.x, p.y, z_b + 0.04)))
            pts_top.append(Vector((p.x, p.y, z_b + BALUSTRADE_H)))
        for k in range(len(pts_bot) - 1):
            # Planar glass panel between consecutive stations
            bm_st_glass.faces.new((
                bm_st_glass.verts.new(pts_bot[k]),
                bm_st_glass.verts.new(pts_bot[k + 1]),
                bm_st_glass.verts.new(pts_top[k + 1]),
                bm_st_glass.verts.new(pts_top[k]),
            ))
            # Brushed brass top handrail & bottom channel
            hst.add_beam(bm_st_brass, pts_top[k], pts_top[k + 1], 0.055, 0.042)
            hst.add_beam(bm_st_brass, pts_bot[k], pts_bot[k + 1], 0.045, 0.040)
            if k % 2 == 0 or k == len(pts_bot) - 2:
                hst.add_beam(bm_st_brass, pts_bot[k], pts_top[k], 0.036, 0.036)
        hst.add_beam(bm_st_brass, pts_bot[-1], pts_top[-1], 0.036, 0.036)

    for bm in (bm_st_body, bm_st_treads, bm_st_glass, bm_st_brass):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs.extend([
        hst.link_mesh("exterior_stair_body", bm_st_body, mats["ceramic_trim"], smooth=True, sharp_deg=35.0, uv_scale=0.35),
        hst.link_mesh("exterior_stair_treads", bm_st_treads, mats["patio_stone"], smooth=False, uv_scale=0.5),
        hst.link_mesh("exterior_stair_glass", bm_st_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("exterior_stair_brass", bm_st_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ])

    # 4. Level 2 Elevated Structural Concourse Slabs, Cantilevered East Balcony & Curved Roof Fascias
    bm_slabs = bmesh.new()
    bm_oak_fl = bmesh.new()

    # West Oval Glazed Waiting Hall floor slab & roof fascia slab (X in [-18.6, -5.4], Y in [-6.8, +6.8])
    west_slab_xy = rounded_rect_xy(-12.00, 0.00, 6.60, 6.75, 5.20, corner_segs=6)
    add_extruded_poly_bm(bm_slabs, west_slab_xy, DECK_L2_Z - 0.68, DECK_L2_Z, bevel_top=0.06)
    add_extruded_poly_bm(bm_slabs, west_slab_xy, CEIL_L2_Z, ROOF_L2_TOP_Z, bevel_top=0.14)
    # Interior warm oak floor for West Oval Waiting Hall (Z = FLOOR_L2_Z = 7.400)
    west_oak_xy = rounded_rect_xy(-12.00, 0.00, 6.45, 6.45, 4.95, corner_segs=6)
    add_extruded_poly_bm(bm_oak_fl, west_oak_xy, DECK_L2_Z - 0.02, FLOOR_L2_Z)

    # Central Crossing Landing & Bridge Deck (connects exterior stair (-7.2,-8.6), elevator, West, East & North Mezzanine Stair!)
    central_deck_xy = [
        (-7.50, -10.10), ( 2.20, -10.10), ( 2.20,  9.20), (-7.50,  9.20),
    ]
    add_extruded_poly_bm(bm_slabs, central_deck_xy, DECK_L2_Z - 0.62, FLOOR_L2_Z, bevel_top=0.04)
    # Sheltered central bridge roof soffit above X in [-5.8, +1.8], Y in [-6.8, +6.8]
    central_roof_xy = [
        (-5.80, -6.80), ( 1.80, -6.80), ( 1.80,  6.80), (-5.80,  6.80),
    ]
    add_extruded_poly_bm(bm_slabs, central_roof_xy, CEIL_L2_Z, ROOF_L2_TOP_Z, bevel_top=0.10)

    # East Cantilevered Concourse Floor & Wrap-Around Perimeter Balcony Promenade!
    # Iconic sweeping white cantilevered deck (X in [+1.5, +22.8], Y in [-9.2, +9.2], rounded East nose!)
    east_balcony_xy = rounded_rect_xy(12.15, 0.00, 10.65, 9.20, 6.20, corner_segs=7)
    add_extruded_poly_bm(bm_slabs, east_balcony_xy, DECK_L2_Z - 0.72, DECK_L2_Z, bevel_top=0.10)
    # East Concourse Interior Warm Oak Floor (X in [+1.6, +19.8], Y in [-6.4, +6.4], Z = FLOOR_L2_Z = 7.400)
    east_oak_xy = rounded_rect_xy(10.70, 0.00, 9.10, 6.40, 4.40, corner_segs=6)
    add_extruded_poly_bm(bm_oak_fl, east_oak_xy, DECK_L2_Z - 0.02, FLOOR_L2_Z)
    # East Concourse Sculpted White Roof Fascia Slab (overhangs glazing cleanly!)
    east_roof_xy = rounded_rect_xy(11.10, 0.00, 9.85, 7.15, 4.90, corner_segs=6)
    add_extruded_poly_bm(bm_slabs, east_roof_xy, CEIL_L2_Z, ROOF_L2_TOP_Z, bevel_top=0.14)

    # 5. Level 3 Elevated Rail-Overlook Sky-Gallery Deck (`OVERLOOK_Z = 14.560`, strictly `Y in [+5.30, +10.60]`!)
    #    Stairwell cutout matches North Mezzanine Stair (`X in [-3.65, +10.20], Y in [+6.74, +8.86]`)!
    overlook_xy = [
        (-8.20,  5.30), (15.40,  5.30), (16.00,  6.10), (16.00,  9.80),
        (15.20, 10.60), (-8.20, 10.60), (-8.80,  9.80), (-8.80,  6.10),
    ]
    stair_well_hole = [
        (INT_STAIR_X0 - 0.25, 6.74), (INT_STAIR_X0 - 0.25, 8.86),
        (INT_STAIR_X1,        8.86), (INT_STAIR_X1,        6.74),
    ]
    add_poly_with_holes_slab(bm_slabs, overlook_xy, [stair_well_hole], OVERLOOK_Z - 0.54, OVERLOOK_Z)
    overlook_oak_xy = [
        (-7.80,  5.55), (15.00,  5.55), (15.50,  6.25), (15.50,  9.65),
        (14.90, 10.30), (-7.80, 10.30), (-8.30,  9.65), (-8.30,  6.25),
    ]
    stair_well_oak_hole = [
        (INT_STAIR_X0 - 0.30, 6.70), (INT_STAIR_X0 - 0.30, 8.90),
        (INT_STAIR_X1 + 0.02, 8.90), (INT_STAIR_X1 + 0.02, 6.70),
    ]
    add_poly_with_holes_slab(bm_oak_fl, overlook_oak_xy, [stair_well_oak_hole], OVERLOOK_Z - 0.03, OVERLOOK_Z + 0.015)

    for bm in (bm_slabs, bm_oak_fl):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs.append(hst.link_mesh("concourse_structural_slabs", bm_slabs, mats["ceramic_trim"], smooth=True, sharp_deg=36.0, uv_scale=0.28))
    objs.append(hst.link_mesh("concourse_oak_floors", bm_oak_fl, mats["oak"], smooth=False, uv_scale=0.45))

    # 6. Open-Riser Oak/Steel/Glass Interior Mezzanine Stair (`FLOOR_L2_Z=7.400 -> OVERLOOK_Z=12.200`, 30 risers @ 0.160 m!)
    #    Climbs along North Gallery `Y = INT_STAIR_Y = +7.80`, `X = -2.20 -> +9.00` (100% clear of East glazing Y<=6.40!)
    bm_ms_oak = bmesh.new()
    bm_ms_steel = bmesh.new()
    bm_ms_glass = bmesh.new()
    bm_ms_brass = bmesh.new()

    dx_tot = INT_STAIR_X1 - INT_STAIR_X0
    dz_tot = OVERLOOK_Z - FLOOR_L2_Z
    tread_d = dx_tot / float(INT_STAIR_RISERS)
    riser_h = dz_tot / float(INT_STAIR_RISERS)

    # Twin brushed-steel structural stringer beams
    for sy_off in (-INT_STAIR_HALF_W + 0.12, INT_STAIR_HALF_W - 0.12):
        p0 = Vector((INT_STAIR_X0, INT_STAIR_Y + sy_off, FLOOR_L2_Z - 0.12))
        p1 = Vector((INT_STAIR_X1, INT_STAIR_Y + sy_off, OVERLOOK_Z - 0.12))
        hst.add_beam(bm_ms_steel, p0, p1, 0.10, 0.24)
    # 30 solid warm oak open-riser treads
    for k in range(INT_STAIR_RISERS):
        xc = INT_STAIR_X0 + (k + 0.5) * tread_d
        zt = FLOOR_L2_Z + (k + 1) * riser_h
        add_box(bm_ms_oak, (xc, INT_STAIR_Y, zt - 0.032), (tread_d + 0.04, INT_STAIR_HALF_W * 2.0, 0.064))
    # Glass & brushed-brass stair balustrades on BOTH sides
    for side_sign in (-1.0, 1.0):
        yg = INT_STAIR_Y + side_sign * (INT_STAIR_HALF_W + 0.04)
        p0b = Vector((INT_STAIR_X0, yg, FLOOR_L2_Z + 0.04))
        p1b = Vector((INT_STAIR_X1, yg, OVERLOOK_Z + 0.04))
        p0t = Vector((INT_STAIR_X0, yg, FLOOR_L2_Z + BALUSTRADE_H))
        p1t = Vector((INT_STAIR_X1, yg, OVERLOOK_Z + BALUSTRADE_H))
        n_b = 6
        for k in range(n_b):
            t0, t1 = k / float(n_b), (k + 1) / float(n_b)
            a0, a1 = p0b.lerp(p1b, t0), p0b.lerp(p1b, t1)
            b0, b1 = p0t.lerp(p1t, t0), p0t.lerp(p1t, t1)
            bm_ms_glass.faces.new((
                bm_ms_glass.verts.new(a0), bm_ms_glass.verts.new(a1),
                bm_ms_glass.verts.new(b1), bm_ms_glass.verts.new(b0),
            ))
            hst.add_beam(bm_ms_brass, b0, b1, 0.048, 0.040)
            hst.add_beam(bm_ms_brass, a0, b0, 0.032, 0.032)
        hst.add_beam(bm_ms_brass, p1b, p1t, 0.032, 0.032)

    for bm in (bm_ms_oak, bm_ms_steel, bm_ms_glass, bm_ms_brass):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs.extend([
        hst.link_mesh("mezzanine_stair_oak", bm_ms_oak, mats["oak"], smooth=False, uv_scale=0.6),
        hst.link_mesh("mezzanine_stair_steel", bm_ms_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("mezzanine_stair_glass", bm_ms_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("mezzanine_stair_brass", bm_ms_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ])

    return objs


# ---------------------------------------------------------------------------
# Stage 5: Panoramic Planar Glazing, Glass Elevator Tower, Balustrades & 4 CITYDOR1 Doors
# ---------------------------------------------------------------------------
def build_glazing_balustrades_and_doors(mats, out_dir: Path):
    """Build crystal-clear planar-per-bay glazing for West Oval Wing, East Cantilevered Wing,
    Glowing Cylindrical Glass Elevator Tower, continuous perimeter balcony balustrades, and
    4 smooth interactive `CITYDOR1` doors (`doors.json` + `doors/*.glb`).
    """
    bm_glass = bmesh.new()
    bm_frame = bmesh.new()
    bm_brass = bmesh.new()
    bm_steel = bmesh.new()
    bm_bal_glass = bmesh.new()
    bm_led = bmesh.new()
    door_records = []

    def add_planar_bay_wall(pts_xy, z_bot, z_top, opened_bays=(), closed_loop=False,
                            mullion_bm=None, transom_z=None, post_size=0.075):
        m_bm = mullion_bm if mullion_bm is not None else bm_frame
        n = len(pts_xy)
        n_bays = n if closed_loop else n - 1
        pts3 = [Vector((x, y, z_bot)) for x, y in pts_xy]
        for i in range(n_bays):
            j = (i + 1) % n
            p0, p1 = pts3[i], pts3[j]
            # Vertical mullion post at bay start
            hst.add_beam(m_bm, p0, p0 + Z_AXIS * (z_top - z_bot), post_size, post_size)
            if not closed_loop and i == n_bays - 1:
                hst.add_beam(m_bm, p1, p1 + Z_AXIS * (z_top - z_bot), post_size, post_size)
            # Top & bottom frame rails
            hst.add_beam(m_bm, p0 + Z_AXIS * (z_top - z_bot - 0.045), p1 + Z_AXIS * (z_top - z_bot - 0.045), 0.085, 0.085)
            if i not in opened_bays:
                hst.add_beam(m_bm, p0 + Z_AXIS * 0.04, p1 + Z_AXIS * 0.04, 0.085, 0.075)
                # Planar quad glass pane (0.000 mm warp!)
                bm_glass.faces.new((
                    bm_glass.verts.new(p0 + Z_AXIS * 0.06),
                    bm_glass.verts.new(p1 + Z_AXIS * 0.06),
                    bm_glass.verts.new(p1 + Z_AXIS * (z_top - z_bot - 0.06)),
                    bm_glass.verts.new(p0 + Z_AXIS * (z_top - z_bot - 0.06)),
                ))
            else:
                # Doorway bay: transom bar + upper transom glass above DOOR_HEIGHT_M!
                tz = transom_z if transom_z is not None else (z_bot + DOOR_HEIGHT_M)
                hst.add_beam(m_bm, Vector((p0.x, p0.y, tz)), Vector((p1.x, p1.y, tz)), 0.085, 0.075)
                if z_top - tz > 0.25:
                    bm_glass.faces.new((
                        bm_glass.verts.new(Vector((p0.x, p0.y, tz + 0.03))),
                        bm_glass.verts.new(Vector((p1.x, p1.y, tz + 0.03))),
                        bm_glass.verts.new(Vector((p1.x, p1.y, z_top - 0.06))),
                        bm_glass.verts.new(Vector((p0.x, p0.y, z_top - 0.06))),
                    ))
        return pts3

    def add_sliding_door(door_id, p0_xy, p1_xy, z_bot, out_n_xy, slide_vec_xy, track_offset=-0.055):
        p0 = Vector((p0_xy[0], p0_xy[1], 0.0))
        p1 = Vector((p1_xy[0], p1_xy[1], 0.0))
        out_n = Vector((out_n_xy[0], out_n_xy[1], 0.0)).normalized()
        slide_v = Vector((slide_vec_xy[0], slide_vec_xy[1], 0.0))
        z_top = z_bot + DOOR_HEIGHT_M
        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
            p0, p1, z_bot, z_top - 0.02, out_n, track_offset=track_offset,
            handle_height=DOOR_HANDLE_H, handle_side=0.22,
        )
        piv = Vector((p0.x, p0.y, z_bot))
        u_bay = (p1 - p0).normalized()
        yaw_bay = math.atan2(u_bay.y, u_bay.x)
        s_glb, s_sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("frame", bm_sf, mats["brass"], False, 35.0, 1.0),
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
            "slide": [round(slide_v.x, 4), round(slide_v.y, 4), 0.0],
            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
            "z_range": [round(z_bot, 3), round(z_top, 3)],
            "interact_radius": 2.8, "sky_vis": 0.78, "warm_lamp": 0.42, "ao": 0.88,
        })
        hst.add_beam(bm_steel, Vector((p0.x, p0.y, z_bot + 0.008)), Vector((p1.x, p1.y, z_bot + 0.008)), 0.10, 0.010, up=out_n)

    # ------------------------------------------------------------------
    # 1. Iconic Glowing Cylindrical Glass + Brass Elevator Tower (center (-2.60, -7.80), R=2.05)
    #    12 planar bays, Bay 0 sits dead South facing arrival plaza for Door #1 (`elevator_ground_entry`)!
    # ------------------------------------------------------------------
    # Make Bay 0 span symmetrically around South (-90 deg) with chord width 1.60 m (half-angle ~23.0 deg)
    half_da = math.asin(0.80 / ELEV_R)
    e_angs = [-math.pi * 0.5 - half_da, -math.pi * 0.5 + half_da]
    rem = math.tau - 2.0 * half_da
    for k in range(1, 11):
        e_angs.append(e_angs[1] + k * (rem / 11.0))
    elev_ring_xy = [(ELEV_CX + ELEV_R * math.cos(a), ELEV_CY + ELEV_R * math.sin(a)) for a in e_angs]

    # Lower elevator cylinder (PLAZA_Z -> FLOOR_L2_Z): Bay 0 open for interactive ground entry door!
    add_planar_bay_wall(
        elev_ring_xy, PLAZA_Z, FLOOR_L2_Z, opened_bays=(0,), closed_loop=True,
        mullion_bm=bm_brass, transom_z=PLAZA_Z + DOOR_HEIGHT_M, post_size=0.072,
    )
    # Upper elevator cylinder (FLOOR_L2_Z -> ROOF_L2_TOP_Z + 0.45 m): gleaming panoramic glass shaft!
    elev_top_z = ROOF_L2_TOP_Z + 0.45
    add_planar_bay_wall(
        elev_ring_xy, FLOOR_L2_Z, elev_top_z, opened_bays=(), closed_loop=True,
        mullion_bm=bm_brass, post_size=0.072,
    )
    # Brass crown cap & glowing horizontal warm amber LED bands around the glass cylinder!
    add_extruded_poly_bm(bm_brass, elev_ring_xy, elev_top_z - 0.05, elev_top_z + 0.24)
    for z_ring in (PLAZA_Z + 0.08, 4.20, FLOOR_L2_Z - 0.05, CEIL_L2_Z - 0.05, elev_top_z - 0.12):
        add_cylinder_ring_led(bm_led, ELEV_CX, ELEV_CY, z_ring, ELEV_R + 0.04, ELEV_R + 0.04, tube_w=0.10, tube_h=0.08, segs=36)
    # Interior glowing brass+glass elevator core column (tucked near North side of cylinder so front lobby is open!)
    add_extruded_poly_bm(bm_brass, ellipse_xy(ELEV_CX, ELEV_CY + 0.92, 0.55, 0.48, 20), PLAZA_Z, elev_top_z)
    add_cylinder_ring_led(bm_led, ELEV_CX, ELEV_CY + 0.92, PLAZA_Z + 2.60, 0.60, 0.52, tube_w=0.07, tube_h=0.07, segs=24)
    add_cylinder_ring_led(bm_led, ELEV_CX, ELEV_CY + 0.92, FLOOR_L2_Z + 2.60, 0.60, 0.52, tube_w=0.07, tube_h=0.07, segs=24)

    # INTERACTIVE DOOR #1: `elevator_ground_entry` (Ground Plaza -> Glowing Elevator Vestibule!)
    e0, e1 = elev_ring_xy[0], elev_ring_xy[1]
    e_slide = (Vector((elev_ring_xy[2][0] - e1[0], elev_ring_xy[2][1] - e1[1])).normalized()) * (
        math.hypot(e1[0] - e0[0], e1[1] - e0[1]) * 0.94
    )
    add_sliding_door("elevator_ground_entry", e0, e1, PLAZA_Z, (0.0, -1.0), (e_slide.x, e_slide.y), track_offset=0.055)

    # ------------------------------------------------------------------
    # 2. West Oval Panoramic Glazed Waiting Hall Curtain Wall + Door #2 (`west_wing_entry`)
    #    Perimeter X in [-18.30, -5.60], Y in [-6.35, +6.35]; Bay 0 on East wall (X=-5.60, Y in [-0.80,+0.80])!
    # ------------------------------------------------------------------
    west_wall_xy = [
        (-5.60, -0.80), (-5.60,  0.80),   # Bay 0: Interactive Door #2 (`west_wing_entry`, width 1.60 m!)
        (-5.60,  3.20), (-6.30,  5.00), (-8.20,  6.10), (-11.80, 6.35),
        (-15.20, 6.00), (-17.40, 4.40), (-18.30, 1.80), (-18.30, -1.80),
        (-17.40, -4.40), (-15.20, -6.00), (-11.80, -6.35), (-8.20, -6.10),
        (-6.30, -5.00), (-5.60, -3.20),
    ]
    add_planar_bay_wall(
        west_wall_xy, FLOOR_L2_Z, CEIL_L2_Z, opened_bays=(0,), closed_loop=True,
        mullion_bm=bm_frame, transom_z=FLOOR_L2_Z + DOOR_HEIGHT_M, post_size=0.082,
    )
    # INTERACTIVE DOOR #2: `west_wing_entry` (Central Crossing -> West Oval Waiting Hall!)
    add_sliding_door("west_wing_entry", (-5.60, -0.80), (-5.60, 0.80), FLOOR_L2_Z, (1.0, 0.0), (0.0, 1.56), track_offset=-0.055)

    # ------------------------------------------------------------------
    # 3. East Cantilevered Panoramic Glazed Concourse Curtain Wall + Doors #3 & #4!
    #    Perimeter X in [+1.60, +19.70], Y in [-6.40, +6.40], sweeping rounded East nose!
    # ------------------------------------------------------------------
    east_wall_xy = [
        ( 1.60,  0.80), ( 1.60, -0.80),   # Bay 0: Interactive Door #3 (`east_wing_entry`, width 1.60 m!)
        ( 1.60, -3.60), ( 2.30, -5.60), ( 4.40, -6.40), ( 7.60, -6.40),
        (10.80, -6.40), (12.40, -6.40),   # Bay 6: Interactive Door #4 (`east_balcony_door`, width 1.60 m!)
        (15.20, -6.40), (17.60, -5.60), (19.15, -3.75), (19.70, -1.35),
        (19.70,  1.35), (19.15,  3.75), (17.60,  5.60), (15.20,  6.40),
        (11.60,  6.40), ( 7.60,  6.40), ( 4.40,  6.40), ( 2.30,  5.60),
        ( 1.60,  3.60),
    ]
    add_planar_bay_wall(
        east_wall_xy, FLOOR_L2_Z, CEIL_L2_Z, opened_bays=(0, 6), closed_loop=True,
        mullion_bm=bm_frame, transom_z=FLOOR_L2_Z + DOOR_HEIGHT_M, post_size=0.082,
    )
    # INTERACTIVE DOOR #3: `east_wing_entry` (Central Crossing -> East Glazed Concourse!)
    add_sliding_door("east_wing_entry", (1.60, 0.80), (1.60, -0.80), FLOOR_L2_Z, (-1.0, 0.0), (0.0, -1.56), track_offset=-0.055)
    # INTERACTIVE DOOR #4: `east_balcony_door` (East Concourse -> Cantilevered Balcony Promenade!)
    add_sliding_door("east_balcony_door", (10.80, -6.40), (12.40, -6.40), FLOOR_L2_Z, (0.0, -1.0), (1.56, 0.0), track_offset=-0.055)

    # ------------------------------------------------------------------
    # 4. Continuous Glass + Brushed-Brass Perimeter Balustrades
    #    (East Balcony Promenade + Central Landing South/North Edges + Level 3 Overlook Gallery!)
    # ------------------------------------------------------------------
    def add_balustrade_chain(pts_xy, z_base, closed=False):
        n = len(pts_xy)
        segs = n if closed else n - 1
        for i in range(segs):
            j = (i + 1) % n
            a = Vector((pts_xy[i][0], pts_xy[i][1], z_base))
            b = Vector((pts_xy[j][0], pts_xy[j][1], z_base))
            bm_bal_glass.faces.new((
                bm_bal_glass.verts.new(a + Z_AXIS * 0.05),
                bm_bal_glass.verts.new(b + Z_AXIS * 0.05),
                bm_bal_glass.verts.new(b + Z_AXIS * BALUSTRADE_H),
                bm_bal_glass.verts.new(a + Z_AXIS * BALUSTRADE_H),
            ))
            hst.add_beam(bm_brass, a + Z_AXIS * BALUSTRADE_H, b + Z_AXIS * BALUSTRADE_H, 0.056, 0.044)
            hst.add_beam(bm_brass, a + Z_AXIS * 0.04, b + Z_AXIS * 0.04, 0.048, 0.042)
            hst.add_beam(bm_brass, a + Z_AXIS * 0.04, a + Z_AXIS * BALUSTRADE_H, 0.038, 0.038)
            if not closed and i == segs - 1:
                hst.add_beam(bm_brass, b + Z_AXIS * 0.04, b + Z_AXIS * BALUSTRADE_H, 0.038, 0.038)

    # East Cantilevered Balcony Promenade outer rim (sweeps continuously around South -> East Nose -> North!)
    east_bal_full = rounded_rect_xy(12.15, 0.00, 10.45, 9.00, 6.00, corner_segs=7)
    # Keep only the outer East-South-North arc (X >= +1.80) so it joins seamlessly with Central Deck!
    east_bal_pts = [p for p in east_bal_full if p[0] >= 1.80]
    # Sort counter-clockwise starting from South-West (+1.80, -9.00) -> East Nose (+22.6, 0) -> North-West (+1.80, +9.00)
    east_bal_pts.sort(key=lambda p: math.atan2(p[1], p[0] - 1.50))
    add_balustrade_chain([(1.80, -9.00), *east_bal_pts, (1.80, 9.00)], DECK_L2_Z, closed=False)

    # Central Crossing South rim (from stair arrival right edge X=-5.60 to East balcony X=+1.80, clear of elevator!)
    add_balustrade_chain([(-7.35, -10.00), (-4.70, -10.00)], FLOOR_L2_Z, closed=False)
    add_balustrade_chain([(-0.50, -10.00), ( 1.80, -10.00), (1.80, -9.00)], FLOOR_L2_Z, closed=False)
    # Central Crossing North rim (X=-7.35 -> +1.80 along Y=+9.08, leaving West access clear!)
    add_balustrade_chain([(-7.35, 5.20), (-7.35, 9.08), (1.80, 9.08)], FLOOR_L2_Z, closed=False)

    # Level 3 Elevated Rail-Overlook Sky-Gallery Panoramic Balustrade (Z = OVERLOOK_Z = 14.560!)
    overlook_bal_pts = [
        (-8.65, 6.10), (-8.10, 5.38), (15.30, 5.38), (15.85, 6.15),
        (15.85, 9.75), (15.15, 10.50), (-8.10, 10.50), (-8.65, 9.75),
    ]
    add_balustrade_chain(overlook_bal_pts, OVERLOOK_Z, closed=True)
    # 3-sided stairwell guardrail on Overlook deck (open at East stair landing X=INT_STAIR_X1!)
    add_balustrade_chain(
        [(INT_STAIR_X1, 6.74), (INT_STAIR_X0 - 0.25, 6.74), (INT_STAIR_X0 - 0.25, 8.86), (INT_STAIR_X1, 8.86)],
        OVERLOOK_Z, closed=False,
    )

    for bm in (bm_glass, bm_frame, bm_brass, bm_steel, bm_bal_glass, bm_led):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("arch_brass_hardware", bm_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("arch_steel_thresholds", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("balustrade_glass", bm_bal_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("elevator_led_rings", bm_led, mats["led"], smooth=True, sharp_deg=45.0, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 6: Bespoke Station Interior Fixtures (Ceiling LED Halos, Cyan FIDS, Counters & Dividers)
# ---------------------------------------------------------------------------
def build_interior_fixtures(mats):
    bm_led = bmesh.new()
    bm_fids = bmesh.new()
    bm_frame = bmesh.new()
    bm_oak = bmesh.new()
    bm_trim = bmesh.new()
    bm_brass = bmesh.new()

    # 1. Signature Glowing Circular/Oval Ceiling LED Halos inside BOTH glazed wings (matching clean ref!)
    # West Oval Waiting Hall glowing concentric ceiling rings
    add_cylinder_ring_led(bm_led, -12.00, 0.00, CEIL_L2_Z - 0.04, 4.20, 3.30, tube_w=0.16, tube_h=0.08, segs=48)
    add_cylinder_ring_led(bm_led, -12.00, 0.00, CEIL_L2_Z - 0.04, 2.20, 1.75, tube_w=0.12, tube_h=0.07, segs=36)
    # East Cantilevered Concourse twin grand glowing ceiling rings + central bridge halo
    add_cylinder_ring_led(bm_led,  6.80, 0.00, CEIL_L2_Z - 0.04, 3.60, 3.00, tube_w=0.16, tube_h=0.08, segs=48)
    add_cylinder_ring_led(bm_led, 14.60, 0.00, CEIL_L2_Z - 0.04, 3.40, 2.80, tube_w=0.16, tube_h=0.08, segs=48)
    add_cylinder_ring_led(bm_led, -2.00, 0.00, CEIL_L2_Z - 0.04, 2.10, 2.10, tube_w=0.14, tube_h=0.07, segs=36)

    # 2. Hero Bespoke Curved Ticket / Concierge Desks (West Oval Hall & East Concourse!)
    def add_concierge_desk(cx, cy, fz, yaw_deg, w=3.20, d=0.82, h=1.02):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, fz))
        # White ceramic curved body + warm oak countertop + brass accent trim + vertical oak slats
        add_box(bm_trim, base + rot @ Vector((0.0, 0.0, h * 0.48)), (w, d, h * 0.96), rot)
        add_box(bm_oak, base + rot @ Vector((0.0, 0.0, h + 0.03)), (w + 0.14, d + 0.14, 0.06), rot)
        add_box(bm_brass, base + rot @ Vector((0.0, -d * 0.50 - 0.02, 0.10)), (w + 0.04, 0.04, 0.08), rot)
        for sx in np.linspace(-w * 0.44, w * 0.44, 15):
            add_box(bm_oak, base + rot @ Vector((float(sx), -d * 0.51, h * 0.52)), (0.055, 0.035, h * 0.78), rot)

    add_concierge_desk(-11.80,  3.85, FLOOR_L2_Z,   0.0, w=3.20)
    add_concierge_desk(  5.60,  3.95, FLOOR_L2_Z,   0.0, w=3.60)

    # 3. Signature Glowing Cyan FIDS Departure Display Boards (`control_screen`, role=20!)
    #    Dedicated explicit [0,1]x[0,1] UV quads so CityPixel.hlsl draws crisp glowing cyan schedule rows!
    fids_uv = bm_fids.loops.layers.uv.get("UVMap") or bm_fids.loops.layers.uv.new("UVMap")

    def add_fids_totem(cx, cy, fz, yaw_deg, width=2.30, height=1.35, z_bottom=1.30):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, fz))
        # Twin brushed-bronze pedestal legs + sleek dark bezel housing
        for sx in (-width * 0.38, width * 0.38):
            add_box(bm_frame, base + rot @ Vector((sx, 0.0, (z_bottom + 0.10) * 0.5)), (0.10, 0.14, z_bottom + 0.10), rot)
        add_box(bm_frame, base + rot @ Vector((0.0, 0.0, z_bottom + height * 0.5)), (width + 0.16, 0.14, height + 0.16), rot)
        add_box(bm_brass, base + rot @ Vector((0.0, 0.0, z_bottom + height + 0.095)), (width + 0.20, 0.16, 0.03), rot)
        # Double-sided glowing cyan FIDS screen panels (front -Y and back +Y) with exact [0,1] UVs
        for sy_s in (-1.0, 1.0):
            y_off = sy_s * 0.076
            c0 = base + rot @ Vector((-width * 0.5, y_off, z_bottom))
            c1 = base + rot @ Vector(( width * 0.5, y_off, z_bottom))
            c2 = base + rot @ Vector(( width * 0.5, y_off, z_bottom + height))
            c3 = base + rot @ Vector((-width * 0.5, y_off, z_bottom + height))
            pts = (c0, c1, c2, c3) if sy_s < 0 else (c1, c0, c3, c2)
            uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
            face = bm_fids.faces.new([bm_fids.verts.new(p) for p in pts])
            for lp, uv_c in zip(face.loops, uvs):
                lp[fids_uv].uv = uv_c

    # 4 prominent FIDS boards: Ground Arrival Plaza, West Oval Hall, East Concourse, and Level 3 Rail-Overlook!
    add_fids_totem(  2.60, -10.80, PLAZA_Z,      -15.0, width=2.40, height=1.30, z_bottom=1.25)
    add_fids_totem(-11.80,   4.95, FLOOR_L2_Z,     0.0, width=2.40, height=1.35, z_bottom=1.35)
    add_fids_totem(  5.60,   5.10, FLOOR_L2_Z,     0.0, width=2.80, height=1.40, z_bottom=1.35)
    add_fids_totem( 13.80,   4.85, FLOOR_L2_Z,   -18.0, width=2.40, height=1.35, z_bottom=1.35)
    add_fids_totem(  3.20,   9.65, OVERLOOK_Z,     0.0, width=2.60, height=1.30, z_bottom=1.25)

    # 4. Warm Vertical Slatted Oak Architectural Screen Dividers inside West & East Concourses
    def add_slat_screen(x0, y0, x1, y1, fz, h=3.85, count=14):
        p0, p1 = Vector((x0, y0, fz)), Vector((x1, y1, fz))
        d = p1 - p0
        yaw = math.atan2(d.y, d.x)
        rot = Matrix.Rotation(yaw, 4, "Z")
        for k in range(count):
            t = k / float(max(1, count - 1))
            p = p0.lerp(p1, t)
            add_box(bm_oak, p + Z_AXIS * (h * 0.5), (0.055, 0.14, h), rot)
        hst.add_beam(bm_brass, p0 + Z_AXIS * 0.04, p1 + Z_AXIS * 0.04, 0.08, 0.08)
        hst.add_beam(bm_brass, p0 + Z_AXIS * (h - 0.04), p1 + Z_AXIS * (h - 0.04), 0.08, 0.08)

    slat_h = CEIL_L2_Z - FLOOR_L2_Z - 0.08
    add_slat_screen(-9.10,  2.80, -9.10,  5.30, FLOOR_L2_Z, h=slat_h, count=11)
    add_slat_screen( 9.60,  2.80,  9.60,  5.50, FLOOR_L2_Z, h=slat_h, count=12)
    add_slat_screen( 9.60, -5.20,  9.60, -2.90, FLOOR_L2_Z, h=slat_h, count=10)

    for bm in (bm_led, bm_fids, bm_frame, bm_oak, bm_trim, bm_brass):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("interior_ceiling_leds", bm_led, mats["led"], smooth=True, sharp_deg=45.0, uv_scale=1.0),
        hst.link_mesh("fids_departure_screens", bm_fids, mats["fids"], smooth=False, auto_uv=False),
        hst.link_mesh("fids_and_divider_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_oak_fixtures", bm_oak, mats["oak"], smooth=False, uv_scale=0.5),
        hst.link_mesh("interior_counter_ceramic", bm_trim, mats["ceramic_trim"], smooth=True, sharp_deg=35.0, uv_scale=0.4),
        hst.link_mesh("interior_brass_accents", bm_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 7: Walkable 3-Level Collision (`collision.json`) + `walk_spec.json`
# ---------------------------------------------------------------------------
def export_walkable_collision(shell_obj, out_dir: Path):
    walk_tris, wall_tris = [], []

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length * 0.5 < 1e-4:
                continue
            n.normalize()
            if nz_min is not None and n.z < nz_min:
                continue
            if nz_max is not None and abs(n.z) > nz_max:
                continue
            target.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    # 1. Walkable horizontal floors: ground arrival plaza, concourse slabs, oak floors
    for name in ("ground_arrival_plaza", "concourse_structural_slabs", "concourse_oak_floors"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.80)

    # 2. Smooth continuous collision ramp for Sweeping Curved Exterior Stair (`PLAZA_Z -> FLOOR_L2_Z`)
    ext_samples, _ = sample_ext_stair_curve(40)
    hw_e = EXT_STAIR_HALF_W + 0.08
    for k in range(len(ext_samples) - 1):
        p0, _t0, r0, s0 = ext_samples[k]
        p1, _t1, r1, s1 = ext_samples[k + 1]
        z0 = PLAZA_Z + (FLOOR_L2_Z - PLAZA_Z) * s0
        z1 = PLAZA_Z + (FLOOR_L2_Z - PLAZA_Z) * s1
        a0 = [round(p0.x - r0.x * hw_e, 3), round(p0.y - r0.y * hw_e, 3), round(z0, 3)]
        b0 = [round(p0.x + r0.x * hw_e, 3), round(p0.y + r0.y * hw_e, 3), round(z0, 3)]
        b1 = [round(p1.x + r1.x * hw_e, 3), round(p1.y + r1.y * hw_e, 3), round(z1, 3)]
        a1 = [round(p1.x - r1.x * hw_e, 3), round(p1.y - r1.y * hw_e, 3), round(z1, 3)]
        walk_tris.append([a0, b0, b1])
        walk_tris.append([a0, b1, a1])

    # 3. Smooth continuous collision ramp for Interior North Mezzanine Stair (`FLOOR_L2_Z -> OVERLOOK_Z`)
    hw_i = INT_STAIR_HALF_W + 0.04
    n_ms = 16
    for k in range(n_ms):
        t0, t1 = k / float(n_ms), (k + 1) / float(n_ms)
        x0 = INT_STAIR_X0 + (INT_STAIR_X1 - INT_STAIR_X0) * t0
        x1 = INT_STAIR_X0 + (INT_STAIR_X1 - INT_STAIR_X0) * t1
        z0 = FLOOR_L2_Z + (OVERLOOK_Z - FLOOR_L2_Z) * t0
        z1 = FLOOR_L2_Z + (OVERLOOK_Z - FLOOR_L2_Z) * t1
        a0 = [round(x0, 3), round(INT_STAIR_Y - hw_i, 3), round(z0, 3)]
        b0 = [round(x0, 3), round(INT_STAIR_Y + hw_i, 3), round(z0, 3)]
        b1 = [round(x1, 3), round(INT_STAIR_Y + hw_i, 3), round(z1, 3)]
        a1 = [round(x1, 3), round(INT_STAIR_Y - hw_i, 3), round(z1, 3)]
        walk_tris.append([a0, b1, b0])
        walk_tris.append([a0, a1, b1])

    # 4. Wall collision: fixed glazing, balustrades, stair guards, garden kerbs, desks, FIDS, dividers
    for name in (
        "architectural_glass", "balustrade_glass", "exterior_stair_glass", "mezzanine_stair_glass",
        "plaza_garden_kerbs", "interior_counter_ceramic", "fids_and_divider_frames",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45)

    # Decimated shell vertical piers/walls below Z=15 m (keeps rail corridor & upper ribbons out of wall checks)
    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.ops.object.select_all(action="DESELECT")
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 1800 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    mesh = dup.data
    mesh.calc_loop_triangles()
    M = dup.matrix_world
    for tri in mesh.loop_triangles:
        pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
        if min(p.z for p in pts) > 14.5:
            continue
        n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
        if n.length * 0.5 < 1e-3:
            continue
        n.normalize()
        if abs(n.z) <= 0.55:
            wall_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # ------------------------------------------------------------------
    # Emit `walk_spec.json` (`prepend_access: false`, `instances: [0]`!)
    # Walking: Ground Plaza -> Elevator Lobby -> Sweeping Curved Exterior Stair ->
    # West Oval Glazed Waiting Hall -> East Cantilevered Glazed Concourse ->
    # East Balcony Promenade -> North Mezzanine Stair -> Level 3 Rail-Overlook Sky-Gallery!
    # ------------------------------------------------------------------
    ext_walk_pts = []
    for k, (p2, _t2, _r2, s) in enumerate(sample_ext_stair_curve(14)[0]):
        z = PLAZA_Z + (FLOOR_L2_Z - PLAZA_Z) * s
        ext_walk_pts.append([round(p2.x, 3), round(p2.y, 3), round(z, 3)])

    ms_walk_pts = []
    for k in range(7):
        t = k / 6.0
        ms_walk_pts.append([
            round(INT_STAIR_X0 + (INT_STAIR_X1 - INT_STAIR_X0) * t, 3),
            round(INT_STAIR_Y, 3),
            round(FLOOR_L2_Z + (OVERLOOK_Z - FLOOR_L2_Z) * t, 3),
        ])

    pz, f2, d2, f3 = PLAZA_Z, FLOOR_L2_Z, DECK_L2_Z, OVERLOOK_Z
    # Route 1: Ground arrival plaza -> glowing glass elevator vestibule -> sweeping curved exterior stair
    # -> Central Crossing -> through `west_wing_entry` into West Oval Waiting Hall -> back through `east_wing_entry`
    # -> across East Glazed Concourse -> out `east_balcony_door` onto cantilevered balcony promenade!
    route_main = [
        [ -2.60, -14.80, pz],       # Grand South arrival plaza
        [ -2.60, -11.40, pz],       # Approach glowing glass elevator tower
        [ -2.60,  -9.85, pz],       # Straight through opened `elevator_ground_entry`!
        [ -2.60,  -8.65, pz],       # Inside glowing glass elevator vestibule!
        [ -2.60, -11.40, pz],       # Exit elevator vestibule onto arrival plaza
        [ -2.60, -16.80, pz],       # Wide open South plaza clear of Ribbon B pier!
        [ -7.20, -18.60, pz],       # Sweep gracefully toward foot of curved exterior stair
        [-10.40, -19.00, pz],       # Line up cleanly with sweeping curved exterior stair
        *ext_walk_pts,              # Ascend curved stair (52 risers @ 0.1592 m -> FLOOR_L2_Z!)
        [ -5.80,  -8.60, f2],       # Arrive on Elevated Central Crossing Landing (clear of elevator!)
        [ -5.10,  -5.40, f2],       # Wide corridor between elevator & West Oval glass!
        [ -4.20,  -2.20, f2],       # Central Concourse Crossing
        [ -4.20,   0.00, f2],       # Face `west_wing_entry` dead-center!
        [ -5.60,   0.00, f2],       # Through opened `west_wing_entry`!
        [ -8.80,   0.00, f2],       # Center of West Oval Glazed Waiting Hall!
        [-12.20,  -0.40, f2],       # West panoramic waiting lounge aisle
        [ -8.80,   0.00, f2],       # Return toward Central Crossing
        [ -4.20,   0.00, f2],       # Back across Central Crossing
        [ -1.20,   0.00, f2],
        [  0.20,   0.00, f2],       # Face `east_wing_entry` dead-center!
        [  1.60,   0.00, f2],       # Through opened `east_wing_entry`!
        [  5.80,   0.00, f2],       # Grand central aisle of East Cantilevered Concourse
        [ 11.60,   0.00, f2],       # East Concourse main hall
        [ 11.60,  -4.60, f2],       # Line up with `east_balcony_door`!
        [ 11.60,  -6.40, f2],       # Through opened `east_balcony_door`!
        [ 11.60,  -7.85, d2],       # Out onto East Cantilevered Balcony Promenade!
        [ 16.50,  -7.60, d2],       # Walk along cantilevered South-East balcony!
        [ 20.80,  -3.60, d2],       # Panoramic East nose overlook!
        [ 21.10,   0.00, d2],       # Far East cantilevered promenade tip!
    ]

    # Route 2: Level 2 Central Crossing -> North Mezzanine Stair -> Level 3 Elevated Rail-Overlook Sky-Gallery!
    # Subdivided <= 3.5 m per segment to stay well within 240-frame Walker waypoint budget.
    route_overlook = [
        [ -4.20,   0.00, f2],       # Central Concourse Crossing
        [ -4.50,   2.10, f2],
        [ -4.80,   4.20, f2],       # North side of Central Crossing
        [ -4.80,   6.00, f2],
        [ -4.80,   7.80, f2],       # Line up cleanly with North Mezzanine Stair (X=-3.40)
        *ms_walk_pts,               # Ascend open-riser mezzanine stair (38 risers @ 0.1621 m -> OVERLOOK_Z!)
        [ 12.20,   7.80, f3],       # East arrival terrace of Level 3 Rail-Overlook Sky-Gallery
        [ 12.80,   6.06, f3],       # Panoramic South overlook rim facing passing suspended trains!
        [  9.80,   6.06, f3],
        [  6.80,   6.06, f3],       # Walk along South overlook gallery (centered between Y=5.38 & Y=6.74!)
        [  4.00,   6.06, f3],
        [  1.20,   6.06, f3],       # Center overlook vantage directly below the soaring crossing arches!
        [ -2.10,   6.13, f3],
        [ -5.40,   6.20, f3],       # West overlook terrace!
    ]

    # Route 3: Ground Plaza Parabolic Arch Underpass Circuit (subdivided <= 3.5 m per segment!)
    route_plaza = [
        [  0.00, -17.20, pz],
        [  3.20, -17.20, pz],
        [  6.40, -17.20, pz],
        [  9.60, -17.20, pz],       # Sweep wide South of Ribbon A pier (+6.2, -12.6)!
        [ 10.70, -14.60, pz],
        [ 11.80, -12.00, pz],
        [ 11.80,  -9.25, pz],
        [ 11.80,  -6.50, pz],       # Thread dead-center beneath East Parabolic Arch Underpass!
        [ 13.80,  -4.35, pz],
        [ 15.80,  -2.20, pz],       # East plaza walkway around botanical garden island
        [ 15.80,   1.15, pz],
        [ 15.80,   4.50, pz],
        [ 13.80,   5.05, pz],
        [ 11.80,   5.60, pz],       # North side of East garden island
        [  9.30,   4.00, pz],
        [  6.80,   2.40, pz],       # Wide open central underpass hall clear of North arch piers!
        [  3.40,   3.45, pz],
        [  0.00,   4.50, pz],       # Center of grand ground concourse atrium
        [  0.00,   7.90, pz],
        [  0.00,  11.35, pz],
        [  0.00,  14.80, pz],       # Open North arrival court approaching North sculpted arch!
    ]

    walk_spec = {
        "id": "interlaced_station",
        "instances": [0],
        "routes": [
            {"name": "plaza_stair_wings_and_balcony", "prepend_access": False, "points": route_main},
            {"name": "mezzanine_to_rail_overlook",    "prepend_access": False, "points": route_overlook},
            {"name": "ground_plaza_arch_underpass",   "prepend_access": False, "points": route_plaza},
        ],
        "door_checks": [
            {"name": "elevator_ground_entry", "from": [-2.60, -11.20, pz], "to": [-2.60, -8.70, pz]},
            {"name": "west_wing_entry",       "from": [-4.20,   0.00, f2], "to": [-7.00,  0.00, f2]},
            {"name": "east_wing_entry",       "from": [ 0.20,   0.00, f2], "to": [ 3.00,  0.00, f2]},
            {"name": "east_balcony_door",     "from": [11.60,  -5.00, f2], "to": [11.60, -7.80, d2]},
        ],
        "barriers": [
            {"name": "west_wing_south_glass",  "from": [-11.80, -5.00, f2], "to": [-11.80, -7.80, f2]},
            {"name": "east_wing_north_glass",  "from": [ 11.60,  5.00, f2], "to": [ 11.60,  7.80, f2]},
            {"name": "east_balcony_south_rail","from": [ 14.00, -7.80, d2], "to": [ 14.00, -10.50, d2]},
            {"name": "east_balcony_nose_rail", "from": [ 21.20,  0.00, d2], "to": [ 24.00,   0.00, d2]},
            {"name": "overlook_south_rail",    "from": [  2.00,  6.20, f3], "to": [  2.00,   4.00, f3]},
            {"name": "overlook_north_rail",    "from": [  2.00,  9.60, f3], "to": [  2.00,  11.80, f3]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 8: Zero-Conflict UV1 Packing & Cycles OPTIX GI Lightmap Bake (GPU Lock!)
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size=1024):
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get("UVMap"):
            hst.box_project_uv(o, scale=0.35, layer_name="UVMap")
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
            ("CONVEX", 0.0030), ("AABB", 0.0036), ("AABB", 0.0048),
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


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=128):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="e2-interlaced-station"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=140.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.21, 0.12, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)
        ground.location = (0.0, 0.0, -0.02)

        hidden = []
        for gname in ("architectural_glass", "balustrade_glass", "exterior_stair_glass", "mezzanine_stair_glass"):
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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.55)

        print("BAKE 3/3: Cycles Warm Concourse, Canopy & Elevator GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.55

        bake_lights = []
        for lname, loc, energy, radius in [
            ("_BL_Elev_G",   (ELEV_CX, ELEV_CY, 2.40), 750, 0.85),
            ("_BL_Elev_L2",  (ELEV_CX, ELEV_CY, FLOOR_L2_Z + 2.60), 750, 0.85),
            ("_BL_Plaza_E",  ( 11.80,   0.00,   5.60), 1050, 1.50),
            ("_BL_West_L2",  (-12.00,   0.00,  CEIL_L2_Z - 0.60), 1900, 1.60),
            ("_BL_West_B",   (-15.50,   0.00,  CEIL_L2_Z - 0.60), 1200, 1.30),
            ("_BL_Cent_L2",  ( -2.00,   0.00,  CEIL_L2_Z - 0.60), 1300, 1.30),
            ("_BL_East1_L2", (  6.80,   0.00,  CEIL_L2_Z - 0.60), 2100, 1.60),
            ("_BL_East2_L2", ( 14.60,   0.00,  CEIL_L2_Z - 0.60), 2100, 1.60),
            ("_BL_Overlook", (  3.20,   7.80,  OVERLOOK_Z + 2.00), 900, 1.40),
            ("_BL_Wing_W",   (-16.20,   0.00,  22.80), 2400, 2.50),
            ("_BL_Wing_E",   ( 12.20,   0.00,  23.80), 2800, 2.80),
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
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.05)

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


# ---------------------------------------------------------------------------
# Main Entrypoint
# ---------------------------------------------------------------------------
def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--tripo", type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    a = p.parse_args(argv)

    if not a.tripo.is_file():
        raise FileNotFoundError(f"Missing required Tripo draft GLB: {a.tripo}")
    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != REQUIRED_TRIPO_SHA256:
        raise ValueError(f"Tripo draft SHA256 mismatch: got {tripo_sha}, expected {REQUIRED_TRIPO_SHA256}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_station_materials(a.scans)

    shell, ribbon_objs = build_monumental_shell_and_ribbons(mats)
    pv_objs, laminate = build_twin_pv_laminate(shell, mats)
    vor_obj = build_voronoi_spandrel_ribs(mats)
    site_objs = build_plaza_decks_and_stairs(mats)
    ext_objs, door_records = build_glazing_balustrades_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    int_objs = build_interior_fixtures(mats)

    # CRITICAL ORDER: Tripo_Carved_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, *ribbon_objs, vor_obj, *site_objs, *ext_objs, *int_objs]

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "interlaced_station"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    size = hi - lo
    print(
        f"AAA interlaced_station: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()}, "
        f"size={np.round(size, 3).tolist()}",
        flush=True,
    )

    if total_tris > 59000:
        raise ValueError(f"Architecture exceeds LOD0 budget ({total_tris} > 59000)")
    if abs(lo[2]) > 0.005:
        raise ValueError(f"Ground datum violated: lo[2]={lo[2]:.4f} != 0.000")
    if not (29.70 <= hi[2] <= 30.30):
        raise ValueError(f"Height contract violated: hi[2]={hi[2]:.4f} outside [29.70, 30.30]")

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
        "id": "interlaced_station",
        "kind": "station",
        "floors": 3,
        "backend": "Class-A parametric interlaced ribbons & twin PV wing canopies + CAD millwork + CC0 instanced prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], PLAZA_Z]],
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
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            "interactive_doors.py": hst.sha256_file(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": hst.sha256_file(Path(hst.__file__)),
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
