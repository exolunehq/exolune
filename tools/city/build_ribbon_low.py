"""AAA modular collective architectural shell & CAD millwork generator for `ribbon_low`
("Rubans habités", 3-storey terraced twin-wing ribbon habitat, 1:1 human scale, 31 city instances).

Architecture Layer (Layer 1 of 3):
  - Verifies the exact Tripo H3.1 HD source draft (`1344ff71bf8c...`) and matches its twin-lobe
    organic figure-8 planform (`29.3 × 22.4 × 11.65 m`, within ±2.5% of legacy bounds) while
    calibrating all 3 terraced storeys to true 1:1 human ergonomics (`Walker::Eye = 1.68 m`):
      * Level 1: `FLOOR_1_Z = 0.340 m`, `CEIL_1_Z = 3.200 m` (2.86 m clear)
      * Level 2: `FLOOR_2_Z = 3.650 m`, `CEIL_2_Z = 6.500 m` (2.85 m clear)
      * Level 3: `FLOOR_3_Z = 6.950 m`, `CEIL_3_Z = 9.820 m` (2.87 m clear; vaulted clerestory to 11.10 m)
  - Sculpts a liquid-smooth Class-A monolithic ivory ceramic exoskeleton (`Tripo_Carved_Shell`)
    via Blender 5.2 OpenVDB SDF fusion (`UNION` + `SDFGridFillet` + `SDFGridMeanCurvature` +
    `shell_finish` fairing): sweeping bullnose cantilevered ribbon decks, iconic front-center
    S-curve figure-8 vertical ribbon loop, sweeping far-left ground arch, flared far-right pier,
    rear structural spine ribs, Wing A solar dome, and Wing B elevated penthouse clerestory canopy.
  - Fits two coupled curved photovoltaic roof laminates (`solar_pv_arrays` + `solar_pv_frames`)
    using immutable `roof_laminate.py`, verified across all 5 native CITYLIB1 LODs.
  - Builds CAD-precision 1:1 architectural millwork matching `ribbon_low-clean.png`:
      * Ocean-teal recessed soffit inlays under sweeping roof brows + continuous amber rim LEDs
      * 360-degree planar-per-bay transparent `arch_glass` curtain walls + dark bronze mullions
      * Vertical warm cedar slatted brise-soleil piers + ground rustic-stone arch bases with sconces
      * Continuous 1.05 m curved glass balustrades + integrated ceramic/soil terrace planter troughs
      * 4-step gentle travertine front approach (`step 0 = 0.155 m` proud of `PATH_LIFT = 0.15 m`) +
        buried hillside retaining plinth down to `Z = -1.80 m` (`foundation_plinth`)
      * Collective ground lobby with slatted-oak reception/mail wall & desk, two 1:1 wide helical
        atrium staircases (`L1->L2`, `L2->L3`, risers `0.165 m`, 1.02 m glass/oak guards), Show Apt #1
        & #2 built-in kitchens/partitions, glowing circular ceiling LED halos, and sheer linen curtains
      * 4 `CITYDOR1` interactive doors (`main_entry`, `apt1_entry`, `l2_terrace_slide`, `l3_terrace_slide`)
        via `interactive_doors.py` -> `doors/*.glb` + `doors.json`.
  - Exports walkable `collision.json`, `walk_spec.json`, 0-conflict UV1 Cycles GI `lightmap.png`,
    `master.blend`, `master.glb`, and `source.json`.
"""
import argparse
import ctypes
import hashlib
import json
import math
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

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


@contextmanager
def gpu_lock(lock_path: Path, owner: str = "c2a-ribbon-low", poll_s: float = 3.0):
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
        except FileExistsError:
            stale = False
            try:
                text = lock_path.read_text(encoding="utf8", errors="replace").strip()
                parts = text.split()
                holder_pid = int(parts[0]) if parts else -1
                if holder_pid > 0 and not _pid_alive(holder_pid):
                    stale = True
                    print(f"[gpu_lock] Removing stale lock held by dead PID {holder_pid}", flush=True)
                    lock_path.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass
            if not stale:
                if not waited:
                    print(f"[gpu_lock] Waiting for {lock_path} ...", flush=True)
                    waited = True
                time.sleep(poll_s)
    print(f"[gpu_lock] Acquired by {owner} (pid={os.getpid()})", flush=True)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass
        print(f"[gpu_lock] Released by {owner}", flush=True)

RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_low/tripo-out/ribbon-low-b851725d/model.glb"
)
EXPECTED_TRIPO_SHA256 = "1344ff71bf8ce22bc3958d5dfb321e8980c9c252b0e9f3ab6d01482b0c29c3f5"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# True 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
# ---------------------------------------------------------------------------
STEP_0_Z = 0.155
STEP_1_Z = 0.205
STEP_2_Z = 0.272
DECK_1_Z = 0.334
FLOOR_1_Z = 0.340
CEIL_1_Z = 3.200       # Clear height = 2.860 m (>= 2.75 m); slab cavity to L2 = 0.450 m

DECK_2_Z = 3.620
FLOOR_2_Z = 3.650
CEIL_2_Z = 6.500       # Clear height = 2.850 m (>= 2.75 m); slab cavity to L3 = 0.450 m

DECK_3_Z = 6.920
FLOOR_3_Z = 6.950
CEIL_3_Z = 9.820       # Clear height = 2.870 m (>= 2.75 m)

ROOF_BROW_TOP_Z = 10.140
WING_A_DOME_APEX_Z = 11.680
WING_B_CLERESTORY_BOT_Z = 10.000
WING_B_CLERESTORY_TOP_Z = 11.060
WING_B_CROWN_APEX_Z = 11.720

SKIRT_BOTTOM_Z = -1.800
SDF_VOXEL_M = 0.068
SHELL_TRI_TARGET = 23500

# True 1:1 ergonomics
BALUSTRADE_HEIGHT_M = 1.05
STAIR_GUARD_HEIGHT_M = 1.02
DOOR_HEIGHT_M = 2.28
KITCHEN_COUNTER_HEIGHT_M = 0.910

# Twin-lobe organic peanut planform centers & axes
WING_A_C = (-6.95, -3.35)
WING_A_RX, WING_A_RY, WING_A_DEG = 7.75, 7.80, 14.0
WING_B_C = (5.65, 2.25)
WING_B_RX, WING_B_RY, WING_B_DEG = 9.05, 9.05, -18.0
SMOOTH_UNION_K = 5.20

# Wing B elevated clerestory crown parameters
CROWN_B_C = (5.15, 2.55)
CROWN_B_RX, CROWN_B_RY, CROWN_B_DEG = 5.55, 4.75, -18.0

# Primary city entrance point (front-center arrival plaza, Step 0 proud of PATH_LIFT=0.15 m)
PRIMARY_ENTRY = [1.00, -8.35, STEP_0_Z]

# Grand twin helical atrium staircases (1:1 risers = 0.165 m, clear width >= 1.25 m)
WELL_12 = Vector((0.65, 2.65, 0.0))
RADIUS_12 = 1.50
RISERS_12 = 20          # (3.650 - 0.340) / 20 = 0.1655 m
START_12, END_12 = 215.0, -25.0

WELL_23 = Vector((4.15, 4.75, 0.0))
RADIUS_23 = 1.46
RISERS_23 = 20          # (6.950 - 3.650) / 20 = 0.1650 m
START_23, END_23 = 215.0, -25.0

# Interior apartment divider wall (separating L1 lobby from East Wing Show Apartment #1)
APT1_WALL_X = 4.15
APT1_DOOR_Y0 = -0.55
APT1_DOOR_Y1 = 0.62     # 1.17 m clear doorway width

# Built-in kitchen island & reception datums (exported for assemble_ribbon_low.py)
L1_KITCHEN_POS = (8.35, 3.65, FLOOR_1_Z)
L1_KITCHEN_YAW = -16.0
L2_KITCHEN_POS = (-6.25, 0.55, FLOOR_2_Z)
L2_KITCHEN_YAW = 162.0
L1_RECEPTION_POS = (-1.15, -0.55, FLOOR_1_Z)
L1_RECEPTION_YAW = -12.0


# ---------------------------------------------------------------------------
# Twin-Lobe Signed Distance Field & Smooth Contour Tracer
# ---------------------------------------------------------------------------
def rot_ellipse_sd(x, y, cx, cy, rx, ry, deg):
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    dx, dy = x - cx, y - cy
    lx = dx * c + dy * s
    ly = -dx * s + dy * c
    px, py = lx / rx, ly / ry
    r = math.hypot(px, py)
    if r < 1e-9:
        return -min(rx, ry)
    gx, gy = lx / (rx * rx * r), ly / (ry * ry * r)
    return (r - 1.0) / max(math.hypot(gx, gy), 1e-6)


def smin(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


def plan_phi(x, y):
    dA = rot_ellipse_sd(x, y, *WING_A_C, WING_A_RX, WING_A_RY, WING_A_DEG)
    dB = rot_ellipse_sd(x, y, *WING_B_C, WING_B_RX, WING_B_RY, WING_B_DEG)
    return smin(dA, dB, SMOOTH_UNION_K)


def plan_grad(x, y, eps=1e-4):
    gx = (plan_phi(x + eps, y) - plan_phi(x - eps, y)) / (2.0 * eps)
    gy = (plan_phi(x, y + eps) - plan_phi(x, y - eps)) / (2.0 * eps)
    ln = math.hypot(gx, gy)
    if ln < 1e-9:
        return 1.0, 0.0
    return gx / ln, gy / ln


def project_to_level(x, y, level, iters=5):
    for _ in range(iters):
        val = plan_phi(x, y) - level
        if abs(val) < 1e-6:
            break
        gx, gy = plan_grad(x, y)
        x -= val * gx
        y -= val * gy
    return x, y


def poly_area_2d(pts):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


def resample_closed_2d(pts, count):
    arr = np.asarray(pts, dtype="f8")
    closed = np.vstack([arr, arr[0:1]])
    ds = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    s = np.r_[0.0, np.cumsum(ds)]
    total = s[-1]
    targets = np.linspace(0.0, total, count, endpoint=False)
    rx = np.interp(targets, s, closed[:, 0])
    ry = np.interp(targets, s, closed[:, 1])
    return [(float(x), float(y)) for x, y in zip(rx, ry)]


def trace_plan_contour(level=0.0, count=96, grid_step=0.22):
    """Extract an exact smooth CCW closed contour of `plan_phi(x, y) == level` via marching squares + Newton projection."""
    xs = np.arange(-16.2, 16.2 + grid_step, grid_step)
    ys = np.arange(-12.6, 12.6 + grid_step, grid_step)
    nx, ny = len(xs), len(ys)
    vals = np.empty((ny, nx), dtype="f8")
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            vals[j, i] = plan_phi(float(x), float(y)) - level

    # Marching squares segments keyed by quantized grid-edge vertex
    adj = {}

    def interp_pt(x0, y0, v0, x1, y1, v1):
        t = v0 / (v0 - v1) if abs(v0 - v1) > 1e-12 else 0.5
        t = max(0.0, min(1.0, t))
        return (round(x0 + t * (x1 - x0), 5), round(y0 + t * (y1 - y0), 5))

    def add_seg(a, b):
        if a == b:
            return
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)

    for j in range(ny - 1):
        y0, y1 = float(ys[j]), float(ys[j + 1])
        for i in range(nx - 1):
            x0, x1 = float(xs[i]), float(xs[i + 1])
            v00, v10 = vals[j, i], vals[j, i + 1]
            v11, v01 = vals[j + 1, i + 1], vals[j + 1, i]
            mask = (int(v00 < 0) << 0) | (int(v10 < 0) << 1) | (int(v11 < 0) << 2) | (int(v01 < 0) << 3)
            if mask == 0 or mask == 15:
                continue
            crossings = []
            if (v00 < 0) != (v10 < 0):
                crossings.append(interp_pt(x0, y0, v00, x1, y0, v10))
            if (v10 < 0) != (v11 < 0):
                crossings.append(interp_pt(x1, y0, v10, x1, y1, v11))
            if (v11 < 0) != (v01 < 0):
                crossings.append(interp_pt(x1, y1, v11, x0, y1, v01))
            if (v01 < 0) != (v00 < 0):
                crossings.append(interp_pt(x0, y1, v01, x0, y0, v00))
            if len(crossings) == 2:
                add_seg(crossings[0], crossings[1])
            elif len(crossings) == 4:
                add_seg(crossings[0], crossings[1])
                add_seg(crossings[2], crossings[3])

    # Stitch largest closed loop
    visited = set()
    best_loop = []
    for start in adj:
        if start in visited:
            continue
        loop = [start]
        visited.add(start)
        prev, cur = None, start
        while True:
            nbrs = [n for n in adj[cur] if n != prev]
            if not nbrs:
                break
            nxt = nbrs[0]
            if nxt == start:
                break
            if nxt in visited:
                break
            visited.add(nxt)
            loop.append(nxt)
            prev, cur = cur, nxt
        if len(loop) > len(best_loop):
            best_loop = loop

    if len(best_loop) < 12:
        raise RuntimeError(f"Failed to trace contour at level={level}")

    if poly_area_2d(best_loop) < 0:
        best_loop.reverse()

    # Rotate loop so index 0 starts at the front-center lobby pinch (closest to X=+1.0, Y<0)
    idx0 = min(
        range(len(best_loop)),
        key=lambda k: (best_loop[k][1] > -1.0, abs(best_loop[k][0] - 1.0) + max(0.0, best_loop[k][1] + 4.5)),
    )
    best_loop = best_loop[idx0:] + best_loop[:idx0]

    # Exact Newton projection + uniform arc-length resampling + 2 light smoothing passes re-projected to level
    pts = [project_to_level(x, y, level) for x, y in best_loop]
    pts = resample_closed_2d(pts, count)
    for _ in range(2):
        n = len(pts)
        nxt = []
        for k in range(n):
            px = 0.25 * pts[(k - 1) % n][0] + 0.50 * pts[k][0] + 0.25 * pts[(k + 1) % n][0]
            py = 0.25 * pts[(k - 1) % n][1] + 0.50 * pts[k][1] + 0.25 * pts[(k + 1) % n][1]
            nxt.append(project_to_level(px, py, level))
        pts = nxt
    return resample_closed_2d(pts, count)


def rot_ellipse_loop(cx, cy, rx, ry, deg, count=64):
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    out = []
    for k in range(count):
        a = math.tau * k / count
        lx, ly = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + lx * c - ly * s, cy + lx * s + ly * c))
    return out


def catmull_rom_spline(ctrl_pts, samples_per_seg=10):
    """Evaluate a smooth open Catmull-Rom 3D spline through `ctrl_pts`."""
    pts = [Vector(p) for p in ctrl_pts]
    ext = [pts[0] + (pts[0] - pts[1]), *pts, pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        n = samples_per_seg
        for k in range(n):
            t = k / n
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
# Solid Primitive Builders for OpenVDB Sculpting
# ---------------------------------------------------------------------------
def make_bullnose_slab(name, level_outer, z_bot, z_top, bulge=0.14, n_pts=104):
    """Watertight sculpted horizontal ribbon slab with organic rounded bullnose outer rim."""
    z_mid = 0.5 * (z_bot + z_top)
    dz = 0.5 * (z_top - z_bot)
    rings_spec = [
        (level_outer - 0.22, z_bot),
        (level_outer - 0.04, z_bot + dz * 0.20),
        (level_outer + bulge, z_mid),
        (level_outer - 0.02, z_top - dz * 0.18),
        (level_outer - 0.18, z_top),
    ]
    bm = bmesh.new()
    rings = []
    for lv, zv in rings_spec:
        xy = trace_plan_contour(level=lv, count=n_pts)
        rings.append([bm.verts.new((x, y, zv)) for x, y in xy])
    for r0, r1 in zip(rings, rings[1:]):
        sj.connect(bm, r0, r1, loop=True)

    # Cap bottom & top with clean triangulated polygon fill (tessellate_polygon handles non-convex kidney!)
    for ring, flip_down in ((rings[0], True), (rings[-1], False)):
        coords = [v.co.copy() for v in ring]
        for tri in tessellate_polygon([coords]):
            f = bm.faces.new([ring[tri[0]], ring[tri[1]], ring[tri[2]]])
            f.normal_update()
            if (flip_down and f.normal.z > 0) or (not flip_down and f.normal.z < 0):
                f.normal_flip()

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def make_extruded_poly(name, pts_xy, z0, z1):
    bm = bmesh.new()
    bot = [bm.verts.new((float(x), float(y), float(z0))) for x, y in pts_xy]
    top = [bm.verts.new((float(x), float(y), float(z1))) for x, y in pts_xy]
    n = len(pts_xy)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    for ring, flip_down in ((bot, True), (top, False)):
        coords = [v.co.copy() for v in ring]
        for tri in tessellate_polygon([coords]):
            f = bm.faces.new([ring[tri[0]], ring[tri[1]], ring[tri[2]]])
            f.normal_update()
            if (flip_down and f.normal.z > 0) or (not flip_down and f.normal.z < 0):
                f.normal_flip()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def make_paraboloid_dome(name, cx, cy, rx, ry, deg, z_base, z_apex, z_skirt_bot, rings=18, segs=64):
    """Watertight smooth elliptical paraboloid dome solid (ideal smooth upward curvature for roof_laminate PV!)."""
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    bm = bmesh.new()
    apex = bm.verts.new((cx, cy, z_apex))
    ring_verts = []
    for ir in range(1, rings + 1):
        frac = ir / rings
        # Smooth paraboloid cap with gentle ease into the base rim
        zv = z_base + (z_apex - z_base) * (1.0 - frac * frac)
        row = []
        for k in range(segs):
            a = math.tau * k / segs
            lx, ly = rx * frac * math.cos(a), ry * frac * math.sin(a)
            row.append(bm.verts.new((cx + lx * c - ly * s, cy + lx * s + ly * c, zv)))
        ring_verts.append(row)
    # Cap around apex
    first = ring_verts[0]
    for k in range(segs):
        bm.faces.new((apex, first[k], first[(k + 1) % segs]))
    for r0, r1 in zip(ring_verts, ring_verts[1:]):
        sj.connect(bm, r0, r1, loop=True)
    # Extrude skirt down to z_skirt_bot and close bottom so solid is 100% watertight for OpenVDB
    outer = ring_verts[-1]
    bot = [bm.verts.new((v.co.x, v.co.y, z_skirt_bot)) for v in outer]
    sj.connect(bm, outer, bot, loop=True)
    bm.faces.new(list(reversed(bot)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def make_swept_ribbon_tube(name, spline_pts, radius_out_fn, radius_tang_fn, segs=18):
    """Watertight sculpted ceramic ribbon band swept along a 3D spline with oval rounded profile."""
    bm = bmesh.new()
    n = len(spline_pts)
    sections = []
    for i, p in enumerate(spline_pts):
        if i == 0:
            tang = (spline_pts[1] - spline_pts[0]).normalized()
        elif i == n - 1:
            tang = (spline_pts[-1] - spline_pts[-2]).normalized()
        else:
            tang = (spline_pts[i + 1] - spline_pts[i - 1]).normalized()
        # Outward radial direction from twin-lobe planform gradient
        gx, gy = plan_grad(p.x, p.y)
        out = Vector((gx, gy, 0.0))
        # Orthogonalize out against tang
        out = out - tang * out.dot(tang)
        if out.length < 1e-4:
            out = Vector((0.0, -1.0, 0.0))
            out = out - tang * out.dot(tang)
        out.normalize()
        side = tang.cross(out).normalized()
        t = i / max(1, n - 1)
        ro = radius_out_fn(t)
        rs = radius_tang_fn(t)
        sec = []
        for k in range(segs):
            a = math.tau * k / segs
            # Superellipse rounded ceramic ribbon cross-section (crisp yet silky smooth!)
            ca, sa = math.cos(a), math.sin(a)
            so = math.copysign(abs(ca) ** 0.78, ca) * ro
            ss = math.copysign(abs(sa) ** 0.78, sa) * rs
            sec.append(p + out * so + side * ss)
        sections.append(sec)
    sj.sweep(bm, sections, loop=False, closed=True, cap=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def fair_ribbon_skin(mesh):
    """V10 Class-A fairing: remove 3-face fan spikes and fit continuous split normals."""
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype="i4")
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype="i4")
    p = np.array([v.co[:] for v in mesh.vertices])
    base = np.array([v.normal[:] for v in mesh.vertices])
    repaired = shell_finish.fair_isolated_tips(p, base, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1.0e-6))
    mesh.vertices.foreach_set("co", repaired.astype("f4").ravel())
    mesh.update()
    current = np.array([v.normal[:] for v in mesh.vertices])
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
# Stage 1: Sculpt Class-A Monolithic 3-Level Ribbon Exoskeleton (OpenVDB SDF)
# ---------------------------------------------------------------------------
def build_ribbon_exoskeleton(tripo_path: Path, mats):
    """Verify exact Tripo H3.1 draft hash and fuse a spotless Class-A 3-level ivory ribbon exoskeleton."""
    if not tripo_path.is_file():
        raise FileNotFoundError(f"Missing Tripo H3.1 draft: {tripo_path}")
    tripo_sha = hst.sha256_file(tripo_path)
    if tripo_sha != EXPECTED_TRIPO_SHA256:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA256}")
    print(f"Verified Tripo H3.1 draft SHA256: {tripo_sha}", flush=True)

    solids = []

    # 1. Ground plinth base slab (sits 74 mm beneath DECK_1_Z / FLOOR_1_Z -> zero z-fighting!)
    solids.append(make_extruded_poly("Base_Plinth", trace_plan_contour(-1.30, 96), -0.14, 0.260))
    # Sculpted curved arrival porch sub-slab bridging cleanly out to front entry forecourt
    porch_pts = [
        (-2.20, -4.40), (-1.95, -6.55), (-0.75, -6.95), (1.00, -7.05),
        (2.75, -6.85), (3.85, -6.30), (4.10, -4.40), (1.00, -3.40),
    ]
    solids.append(make_extruded_poly("Entry_Porch_Base", porch_pts, -0.14, 0.260))

    # 2. Three sweeping cantilevered horizontal ribbon decks (L2, L3, Roof Overhang) with sleek organic bullnose lips
    solids.append(make_bullnose_slab("Ribbon_L2_Deck", level_outer=-0.02, z_bot=CEIL_1_Z, z_top=DECK_2_Z, bulge=0.14))
    solids.append(make_bullnose_slab("Ribbon_L3_Deck", level_outer=-0.12, z_bot=CEIL_2_Z, z_top=DECK_3_Z, bulge=0.14))
    solids.append(make_bullnose_slab("Ribbon_Roof_Brow", level_outer=0.14, z_bot=CEIL_3_Z, z_top=ROOF_BROW_TOP_Z, bulge=0.18))

    # 3. Wing A Bold Doubly-Curved Solar Dome (prominent sapphire PV dome visible from street & flight, matching ribbon_low-clean.png!)
    solids.append(make_paraboloid_dome(
        "Dome_WingA", *WING_A_C, rx=7.30, ry=7.00, deg=WING_A_DEG,
        z_base=ROOF_BROW_TOP_Z - 0.12, z_apex=WING_A_DOME_APEX_Z, z_skirt_bot=CEIL_3_Z + 0.04,
        rings=22, segs=72,
    ))

    # 4. Wing B Elevated Penthouse Clerestory Crown Canopy (right upper pavilion wave canopy + 2nd solar crown!)
    crown_lip = rot_ellipse_loop(*CROWN_B_C, CROWN_B_RX + 1.05, CROWN_B_RY + 0.95, CROWN_B_DEG, count=72)
    solids.append(make_extruded_poly("Crown_B_Canopy_Rim", crown_lip, WING_B_CLERESTORY_TOP_Z - 0.04, WING_B_CLERESTORY_TOP_Z + 0.22))
    solids.append(make_paraboloid_dome(
        "Dome_WingB_Crown", *CROWN_B_C, rx=CROWN_B_RX + 0.72, ry=CROWN_B_RY + 0.62, deg=CROWN_B_DEG,
        z_base=WING_B_CLERESTORY_TOP_Z + 0.14, z_apex=WING_B_CROWN_APEX_Z, z_skirt_bot=WING_B_CLERESTORY_TOP_Z - 0.02,
        rings=16, segs=64,
    ))
    # Two sleek sculptural vertical ceramic corner fins linking Wing B's elevated canopy down to the L3 roof brow
    for fin_ang_deg in (42.0, 205.0):
        th = math.radians(CROWN_B_DEG)
        a = math.radians(fin_ang_deg)
        lx, ly = (CROWN_B_RX + 0.12) * math.cos(a), (CROWN_B_RY + 0.12) * math.sin(a)
        fx = CROWN_B_C[0] + lx * math.cos(th) - ly * math.sin(th)
        fy = CROWN_B_C[1] + lx * math.sin(th) + ly * math.cos(th)
        f_pts = catmull_rom_spline([
            (fx, fy, CEIL_3_Z + 0.15),
            (fx, fy, WING_B_CLERESTORY_BOT_Z + 0.45),
            (fx, fy, WING_B_CLERESTORY_TOP_Z + 0.10),
        ], samples_per_seg=8)
        solids.append(make_swept_ribbon_tube(
            f"Crown_B_Fin_{int(fin_ang_deg)}", f_pts,
            lambda t: 0.36, lambda t: 0.20, segs=14,
        ))

    # 5. ICONIC SCULPTURAL CERAMIC RIBBON BLADES (wide radially, sleek profile thickness matching ribbon_low-clean.png!)
    def on_lip(x, y, lv=0.0):
        px, py = project_to_level(x, y, lv)
        return px, py

    # 5a. Far-Left Sweeping Ground-to-L2 Organic Arch Blade (rises gracefully from far-left ground into L2 lip + cheek to L3!)
    lx0, ly0 = on_lip(-14.25, -4.60, -0.25)
    lx1, ly1 = on_lip(-14.10, -5.20, -0.05)
    lx2, ly2 = on_lip(-13.35, -6.20, -0.02)
    lx3, ly3 = on_lip(-14.15, -3.40, -0.08)
    lx4, ly4 = on_lip(-13.85, -2.50, -0.12)
    left_arch_pts = catmull_rom_spline([
        (lx0, ly0, -0.10),
        (lx1, ly1, 1.35),
        (lx2, ly2, 3.42),
    ], samples_per_seg=10)
    solids.append(make_swept_ribbon_tube(
        "Ribbon_Left_Arch_Lower", left_arch_pts,
        lambda t: 0.72 - 0.10 * t, lambda t: 0.28 + 0.04 * math.sin(t * math.pi), segs=18,
    ))
    left_cheek_pts = catmull_rom_spline([
        (lx2, ly2, 3.42),
        (lx3, ly3, 5.10),
        (lx4, ly4, 6.72),
    ], samples_per_seg=10)
    solids.append(make_swept_ribbon_tube(
        "Ribbon_Left_Arch_Upper", left_cheek_pts,
        lambda t: 0.62 - 0.08 * t, lambda t: 0.24, segs=16,
    ))

    # 5b. Front-Center HERO S-Curve / C-Loop Ribbon Blade (signature of ribbon_low-clean.png!)
    # Emerges seamlessly out of the L2 ribbon lip at center-left (leaving the ground stone arch pier cleanly visible below!),
    # loops boldly UP & rightward around the pinch in a wide flat-ribbon C-arc, and flows cleanly into Wing A's roof brow!
    s_ctrl = [
        (*on_lip(-3.95, -10.10, -0.06), 3.42),
        (*on_lip(-1.85,  -8.95,  0.00), 3.55),
        (*on_lip(-0.20,  -7.80,  0.08), 4.55),
        (*on_lip( 0.15,  -7.55,  0.10), 5.60),
        (*on_lip(-0.55,  -8.05,  0.04), 6.95),
        (*on_lip(-2.15,  -9.20, -0.02), 8.45),
        (*on_lip(-4.65, -10.45,  0.08), 9.95),
    ]
    hero_s_pts = catmull_rom_spline(s_ctrl, samples_per_seg=12)
    solids.append(make_swept_ribbon_tube(
        "Ribbon_Center_SCurve", hero_s_pts,
        lambda t: 0.68 + 0.10 * math.sin(t * math.pi),
        lambda t: 0.24 + 0.04 * math.sin(t * math.pi),
        segs=18,
    ))

    # 5c. Far-Right Sweeping Curved Arch Cheek (curves cleanly from right L2 lip down to embrace the rustic stone corner pier!)
    rx0, ry0 = on_lip(12.25, -3.45, -1.05)
    rx1, ry1 = on_lip(13.05, -2.85, -0.45)
    rx2, ry2 = on_lip(13.85, -1.85, -0.04)
    right_pier_pts = catmull_rom_spline([
        (rx0, ry0, -0.10),
        (rx1, ry1, 1.85),
        (rx2, ry2, 3.42),
    ], samples_per_seg=10)
    solids.append(make_swept_ribbon_tube(
        "Ribbon_Right_Pier", right_pier_pts,
        lambda t: 0.64, lambda t: 0.26 + 0.06 * t, segs=18,
    ))

    # 5d. Rear Sculptural Sweeping Blade Ribs (two sleek sweeping organic fins on rear +Y facade — thin & graceful, NOT pipes!)
    for idx_r, (qx0, qy0, qx1, qy1) in enumerate([
        (-7.40, 4.10, -5.10, 4.75),
        ( 7.60, 10.65, 9.65, 9.55),
    ]):
        px0, py0 = on_lip(qx0, qy0, -0.75)
        px1, py1 = on_lip(0.5 * (qx0 + qx1), 0.5 * (qy0 + qy1), -0.08)
        px2, py2 = on_lip(qx1, qy1, -0.06)
        px3, py3 = on_lip(0.5 * (qx0 + qx1), 0.5 * (qy0 + qy1),  0.08)
        rear_pts = catmull_rom_spline([
            (px0, py0, -0.10),
            (px1, py1, 3.42),
            (px2, py2, 6.72),
            (px3, py3, 9.95),
        ], samples_per_seg=10)
        solids.append(make_swept_ribbon_tube(
            f"Ribbon_Rear_Blade_{idx_r}", rear_pts,
            lambda t: 0.62, lambda t: 0.22, segs=16,
        ))

    # --- Subtractors: stairwell voids, L3 clerestory skylight void, and flat ground cut ---
    cutters = []
    # Stairwell 1->2 cutout cleanly through L2 slab
    well12_xy = [(WELL_12.x + RADIUS_12 * math.cos(a), WELL_12.y + RADIUS_12 * math.sin(a)) for a in np.linspace(0, math.tau, 40, endpoint=False)]
    cutters.append(make_extruded_poly("Cut_Well_12", well12_xy, CEIL_1_Z - 0.15, DECK_2_Z + 0.20))

    # Stairwell 2->3 cutout cleanly through L3 slab
    well23_xy = [(WELL_23.x + RADIUS_23 * math.cos(a), WELL_23.y + RADIUS_23 * math.sin(a)) for a in np.linspace(0, math.tau, 40, endpoint=False)]
    cutters.append(make_extruded_poly("Cut_Well_23", well23_xy, CEIL_2_Z - 0.15, DECK_3_Z + 0.20))

    # Vaulted skylight opening inside Wing B's L3 penthouse clerestory (connects L3 penthouse ceiling up into clerestory!)
    clere_void = rot_ellipse_loop(*CROWN_B_C, CROWN_B_RX - 0.42, CROWN_B_RY - 0.42, CROWN_B_DEG, count=56)
    cutters.append(make_extruded_poly("Cut_WingB_Clerestory_Void", clere_void, CEIL_3_Z - 0.20, WING_B_CLERESTORY_TOP_Z - 0.08))

    # Crisp flat ground cut at Z = 0.002 m
    cutters.append(hst.make_box_cutter("Cut_Ground", (-17.0, -14.0, -2.5), (17.0, 14.0, 0.002)))

    # --- Blender 5.2 OpenVDB Geometry Nodes SDF Fusion ---
    host_mesh = bpy.data.meshes.new("_RibbonSDFHost")
    host = bpy.data.objects.new("_RibbonSDFHost", host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new("SDFShell", "NODES")
    ng = bpy.data.node_groups.new("RibbonSafeSDF", "GeometryNodeTree")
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

    print("Running Blender 5.2 OpenVDB 3-level ribbon exoskeleton fusion...", flush=True)
    fused = sdf_bool("UNION", obj_to_sdf(solids[0]), [obj_to_sdf(o) for o in solids[1:]])
    # Liquid-ceramic fillets where vertical ribbons melt into horizontal decks & domes!
    fused = sdf_fillet(fused, 4)
    fused = sdf_mean_curv(fused, 2)
    carved = sdf_bool("DIFFERENCE", fused, [obj_to_sdf(o) for o in cutters])
    carved = sdf_fillet(carved, 1)

    g2m = ng.nodes.new("GeometryNodeGridToMesh")
    g2m.inputs["Threshold"].default_value = 0.0
    g2m.inputs["Adaptivity"].default_value = 0.020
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

    # Keep only largest connected manifold shell component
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
        print(f"  Removing {len(comps) - 1} stray voxel islands", flush=True)
        bmesh.ops.delete(bm, geom=[v for c in comps[1:] for v in c], context="VERTS")
        bm.to_mesh(shell_obj.data)
    bm.free()

    # Decimate smoothly to SHELL_TRI_TARGET
    shell_obj.data.calc_loop_triangles()
    raw_tris = len(shell_obj.data.loop_triangles)
    print(f"  Raw OpenVDB shell tris: {raw_tris}", flush=True)
    if raw_tris > SHELL_TRI_TARGET:
        bpy.ops.object.select_all(action="DESELECT")
        shell_obj.select_set(True)
        bpy.context.view_layer.objects.active = shell_obj
        dec = shell_obj.modifiers.new("Dec", "DECIMATE")
        dec.ratio = SHELL_TRI_TARGET / raw_tris
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    # Gently level horizontal terrace deck tops on L2 (DECK_2_Z) and L3 (DECK_3_Z) so railings & furniture sit dead-level
    p = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    x, y, z = p.T
    for target_z in (DECK_2_Z, DECK_3_Z):
        mask = (z > target_z - 0.08) & (z < target_z + 0.08)
        if np.any(mask):
            w = np.clip(1.0 - np.abs(z - target_z) / 0.08, 0.0, 1.0)
            z = np.where(mask, z + 0.72 * w * (target_z - z), z)
    p[:, 2] = z
    shell_obj.data.vertices.foreach_set("co", p.ravel())
    shell_obj.data.update()

    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats["shell"])
    hst.box_project_uv(shell_obj, scale=0.35)
    for poly in shell_obj.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_ribbon_skin(shell_obj.data)
    print("Skin fairing:", finish, flush=True)
    shell_obj.data.calc_loop_triangles()
    print(f"Class-A Ribbon Exoskeleton: {len(shell_obj.data.loop_triangles)} tris", flush=True)
    return shell_obj, {"finish": finish, "tripo_sha256": tripo_sha}


# ---------------------------------------------------------------------------
# Stage 2: Twin Coupled Photovoltaic Roof Laminates (`roof_laminate.py`)
# ---------------------------------------------------------------------------
def build_pv_arrays(shell_obj, mats):
    """Fit coupled curved sapphire PV laminates onto Wing A's solar dome and Wing B's elevated crown canopy."""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_dome_cloud(cx, cy, rx, ry, deg, z_min, z_max, step=0.075):
        th = math.radians(deg)
        c, s = math.cos(th), math.sin(th)
        pts = []
        for lx in np.arange(-rx, rx + step, step):
            for ly in np.arange(-ry, ry + step, step):
                if (lx / rx) ** 2 + (ly / ry) ** 2 > 1.0:
                    continue
                wx = cx + lx * c - ly * s
                wy = cy + lx * s + ly * c
                hit, norm, _, _ = tree.ray_cast((wx, wy, z_max + 4.0), (0.0, 0.0, -1.0))
                if hit is not None and z_min < hit.z < z_max and norm.z > 0.72:
                    pts.append((wx, wy, hit.z))
        return np.asarray(pts, dtype="f8")

    configs = [
        ("pv_left_dome", WING_A_C[0], WING_A_C[1], 5.75, 5.45, WING_A_DEG,
         (ROOF_BROW_TOP_Z - 0.35, WING_A_DOME_APEX_Z + 0.35), ROOF_BROW_TOP_Z + 0.14, 0.28, 56, 9),
        ("pv_right_crown", CROWN_B_C[0], CROWN_B_C[1], CROWN_B_RX - 0.55, CROWN_B_RY - 0.55, CROWN_B_DEG,
         (WING_B_CLERESTORY_TOP_Z - 0.25, WING_B_CROWN_APEX_Z + 0.35), WING_B_CLERESTORY_TOP_Z + 0.10, 0.28, 48, 7),
    ]

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for key, cx, cy, rx, ry, deg, band, cloud_zmin, inset, segs, rings in configs:
        cloud = sample_dome_cloud(cx, cy, rx, ry, deg, cloud_zmin, band[1])
        print(f"  PV cloud {key}: {len(cloud)} pts, z=[{cloud[:,2].min():.3f}, {cloud[:,2].max():.3f}]" if len(cloud) else f"  PV cloud {key}: EMPTY!", flush=True)
        if len(cloud) < 100:
            raise ValueError(f"Insufficient dome support cloud for {key}: {len(cloud)}")
        field = roof_laminate.fit(cloud, tree, band, inset=inset, segments=segs, rings=rings)
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"ROOF {key}: {report}", flush=True)
        specs.append(field)

        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.166)
        for bm, tris in zip(parts, (glass, rim)):
            layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
            verts = {int(k): bm.verts.new(panel[int(k)]) for k in np.unique(tris)}
            for tri in tris:
                face = bm.faces.new(tuple(verts[int(k)] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[int(k)]

    # CRITICAL for check_batch_lods: solar_pv_arrays MUST be created immediately before solar_pv_frames!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects roof")

    spec = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: 360° Glazing Curtain Walls, Cedar Accent Piers, Teal Soffits,
#          Stone Bases, Rim LEDs & 4 CITYDOR1 Interactive Doors
# ---------------------------------------------------------------------------
def build_curtain_loop(
    pts_xy, z_lo, z_hi, bm_teal, bm_frame, bm_glass, bm_cedar, bm_steel,
    door_bay_specs=None, cedar_bays=(), add_teal_head=True,
):
    """Build a closed 360° planar-per-bay transparent curtain wall around `pts_xy` (CCW loop).

    - `door_bay_specs`: dict `{bay_idx: {'height': 2.28, 'kind': 'sliding'|'hinged'}}`
      Leaves the door aperture strictly open below `z_lo + height` and fills the transom glass above!
    - `cedar_bays`: set of bay indices filled with warm vertical slatted-cedar architectural accent panels
      (matching the signature vertical timber accent piers between glazing bays in `ribbon_low-clean.png`!).
    """
    door_bay_specs = door_bay_specs or {}
    cedar_bays = set(cedar_bays)
    n = len(pts_xy)
    pts = [Vector((x, y, 0.0)) for x, y in pts_xy]

    # Outward normals for CCW loop: edge tangent t = p_{i+1} - p_i, so t x Z points OUTWARD!
    vert_normals = []
    for i in range(n):
        t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
        vert_normals.append(t.cross(Z).normalized())

    # Continuous bronze head channel & recessed teal ceiling reveal ring
    head_frame = []
    head_teal = []
    for p, nm in zip(pts, vert_normals):
        head_frame.append([
            Vector((p.x, p.y, z_hi + 0.012)) - nm * 0.048,
            Vector((p.x, p.y, z_hi + 0.012)) + nm * 0.048,
            Vector((p.x, p.y, z_hi - 0.048)) + nm * 0.048,
            Vector((p.x, p.y, z_hi - 0.048)) - nm * 0.048,
        ])
        if add_teal_head:
            head_teal.append([
                Vector((p.x, p.y, z_hi + 0.03)) - nm * 0.14,
                Vector((p.x, p.y, z_hi + 0.03)) + nm * 0.16,
                Vector((p.x, p.y, z_hi - 0.025)) + nm * 0.14,
                Vector((p.x, p.y, z_hi - 0.025)) - nm * 0.10,
            ])
    sj.sweep(bm_frame, head_frame, loop=True)
    if add_teal_head:
        sj.sweep(bm_teal, head_teal, loop=True)

    # Vertical slender dark-bronze mullions at every station
    for i, (p, nm) in enumerate(zip(pts, vert_normals)):
        t = Z.cross(nm).normalized()
        ring = [
            Vector((p.x, p.y, z_lo - 0.012)) + t * dt + nm * dn
            for dt, dn in ((-0.024, -0.046), (0.024, -0.046), (0.024, 0.046), (-0.024, 0.046))
        ]
        sj.prism(bm_frame, ring, Z * (z_hi - z_lo + 0.024))

    door_geoms = {}
    for i in range(n):
        p0 = pts[i]
        p1 = pts[(i + 1) % n]
        chord = p1 - p0
        width = chord.length
        u = chord.normalized()
        out_n = u.cross(Z).normalized()

        if i in door_bay_specs:
            dspec = door_bay_specs[i]
            dh = float(dspec["height"])
            z_hdr = min(z_hi - 0.06, z_lo + dh)
            # Crisp bronze door header beam separating the 1:1 door opening from the glazed transom above
            hst.add_beam(bm_frame, p0 + Z * (z_hdr + 0.025), p1 + Z * (z_hdr + 0.025), 0.050, 0.048)
            # Fixed clear glass transom above the 2.28 m door opening
            if z_hi - z_hdr > 0.12:
                bm_glass.faces.new((
                    bm_glass.verts.new((p0.x, p0.y, z_hdr + 0.04)),
                    bm_glass.verts.new((p1.x, p1.y, z_hdr + 0.04)),
                    bm_glass.verts.new((p1.x, p1.y, z_hi - 0.04)),
                    bm_glass.verts.new((p0.x, p0.y, z_hi - 0.04)),
                ))
            # Flush brushed-steel threshold / sliding track
            if dspec["kind"] == "sliding":
                for d_off in (-0.055, 0.055):
                    sj.sweep(
                        bm_steel,
                        [[p + out_n * (d_off + v) + Z * (z_lo + h)
                          for v, h in ((-0.009, 0.0), (0.009, 0.0), (0.009, 0.006), (-0.009, 0.006))]
                         for p in (p0, p1)],
                    )
            else:
                hst.add_beam(bm_steel, p0 + Z * (z_lo + 0.004), p1 + Z * (z_lo + 0.004), 0.13, 0.008)
            door_geoms[i] = (p0.copy(), p1.copy(), out_n.copy(), z_lo, z_hdr)
        elif i in cedar_bays:
            # Dark-teal backing wall behind warm vertical slatted cedar accent panel!
            back_ring = [
                p0 - out_n * 0.10 + Z * (z_lo - 0.02),
                p1 - out_n * 0.10 + Z * (z_lo - 0.02),
                p1 - out_n * 0.02 + Z * (z_lo - 0.02),
                p0 - out_n * 0.02 + Z * (z_lo - 0.02),
            ]
            sj.prism(bm_teal, back_ring, Z * (z_hi - z_lo + 0.04))
            # Crisp vertical warm cedar slats (evenly spaced ~16 cm pitch)
            n_slats = max(4, int(width / 0.160))
            for k in range(n_slats):
                frac = (k + 0.5) / n_slats
                sp = p0 + chord * frac + out_n * 0.018
                s_ring = [
                    sp - u * 0.028 - out_n * 0.032 + Z * (z_lo + 0.01),
                    sp + u * 0.028 - out_n * 0.032 + Z * (z_lo + 0.01),
                    sp + u * 0.028 + out_n * 0.032 + Z * (z_lo + 0.01),
                    sp - u * 0.028 + out_n * 0.032 + Z * (z_lo + 0.01),
                ]
                sj.prism(bm_cedar, s_ring, Z * (z_hi - z_lo - 0.02))
            # Bottom & top bronze retainer channel
            hst.add_beam(bm_frame, p0 + Z * (z_lo + 0.018), p1 + Z * (z_lo + 0.018), 0.055, 0.036)
        else:
            # Standard fixed panoramic floor-to-ceiling planar glass pane + bottom bronze sill
            hst.add_beam(bm_frame, p0 + Z * (z_lo + 0.016), p1 + Z * (z_lo + 0.016), 0.048, 0.032)
            bm_glass.faces.new((
                bm_glass.verts.new((p0.x, p0.y, z_lo + 0.025)),
                bm_glass.verts.new((p1.x, p1.y, z_lo + 0.025)),
                bm_glass.verts.new((p1.x, p1.y, z_hi - 0.040)),
                bm_glass.verts.new((p0.x, p0.y, z_hi - 0.040)),
            ))

    return pts, door_geoms


def pick_best_bay(pts_xy, target_x, target_y):
    """Find bay index whose midpoint is closest to `(target_x, target_y)`."""
    n = len(pts_xy)
    best_i, best_d = 0, 1e9
    for i in range(n):
        a, b = pts_xy[i], pts_xy[(i + 1) % n]
        mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
        d = math.hypot(mx - target_x, my - target_y)
        if d < best_d:
            best_d, best_i = d, i
    return best_i


def build_exterior_kit_and_doors(shell_obj, mats, out_dir: Path):
    bm_teal = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_led = bmesh.new()
    bm_steel = bmesh.new()
    bm_stone_pier = bmesh.new()
    door_records = []
    door_meta = {}

    # -------------------------------------------------------------------------
    # 1. LEVEL 1 — 360° Ground-Floor Curtain Wall (`level = -1.95`, 36 bays, ~1.72 m/bay)
    # -------------------------------------------------------------------------
    l1_xy = trace_plan_contour(-1.95, count=36)
    l1_entry_bay = pick_best_bay(l1_xy, 1.05, -3.90)
    # Cedar slatted accent bays matching ribbon_low-clean.png (far-left arch cheek, central flanks, far-right flank)
    l1_cedar = {
        pick_best_bay(l1_xy, -12.3, -4.5),
        pick_best_bay(l1_xy, -12.1, -2.5),
        pick_best_bay(l1_xy, -3.2, -7.2),
        pick_best_bay(l1_xy, 3.6, -4.3),
        pick_best_bay(l1_xy, 12.1, -0.5),
        pick_best_bay(l1_xy, -4.5, 2.2),
        pick_best_bay(l1_xy, 8.2, 8.2),
    } - {l1_entry_bay}
    _, l1_doors = build_curtain_loop(
        l1_xy, FLOOR_1_Z, CEIL_1_Z, bm_teal, bm_frame, bm_glass, bm_cedar, bm_steel,
        door_bay_specs={l1_entry_bay: {"height": DOOR_HEIGHT_M, "kind": "hinged"}},
        cedar_bays=l1_cedar,
    )

    # Interactive Door #1: `main_entry` (Hinged Architectural Slatted-Cedar & Vision-Glass Lobby Door)
    d1_p0, d1_p1, d1_n, d1_zb, d1_zt = l1_doors[l1_entry_bay]
    d1_u = (d1_p1 - d1_p0).normalized()
    d1_w = (d1_p1 - d1_p0).length
    d1_h = d1_zt - d1_zb
    d1_c = 0.5 * (d1_p0 + d1_p1)
    bm_e_wood = bmesh.new()
    bm_e_frame = bmesh.new()
    bm_e_glass = bmesh.new()
    bm_e_steel = bmesh.new()
    bm_e_led = bmesh.new()
    # Outer bronze door leaf frame stiles + rails + slatted cedar side + centered glazed vision panel
    stile_w = 0.14
    leaf_t = 0.056
    # Left & right vertical bronze-framed cedar stiles
    for side in (-1.0, 1.0):
        sc = d1_c + d1_u * (side * (d1_w * 0.46 - stile_w * 0.5))
        ring = [
            sc - d1_u * (stile_w * 0.5) - d1_n * (leaf_t * 0.5) + Z * (d1_zb + 0.012),
            sc + d1_u * (stile_w * 0.5) - d1_n * (leaf_t * 0.5) + Z * (d1_zb + 0.012),
            sc + d1_u * (stile_w * 0.5) + d1_n * (leaf_t * 0.5) + Z * (d1_zb + 0.012),
            sc - d1_u * (stile_w * 0.5) + d1_n * (leaf_t * 0.5) + Z * (d1_zb + 0.012),
        ]
        sj.prism(bm_e_wood, ring, Z * (d1_h - 0.024))
    # Bottom kick rail & top rail
    for rz0, rzh in ((d1_zb + 0.012, 0.20), (d1_zt - 0.16, 0.148)):
        ring = [
            d1_c - d1_u * (d1_w * 0.46) - d1_n * (leaf_t * 0.5) + Z * rz0,
            d1_c + d1_u * (d1_w * 0.46) - d1_n * (leaf_t * 0.5) + Z * rz0,
            d1_c + d1_u * (d1_w * 0.46) + d1_n * (leaf_t * 0.5) + Z * rz0,
            d1_c - d1_u * (d1_w * 0.46) + d1_n * (leaf_t * 0.5) + Z * rz0,
        ]
        sj.prism(bm_e_frame, ring, Z * rzh)
    # Center clear architectural glass vision panel (welcoming lobby transparency!)
    gw = d1_w * 0.46 - stile_w + 0.01
    bm_e_glass.faces.new((
        bm_e_glass.verts.new(d1_c - d1_u * gw + Z * (d1_zb + 0.20)),
        bm_e_glass.verts.new(d1_c + d1_u * gw + Z * (d1_zb + 0.20)),
        bm_e_glass.verts.new(d1_c + d1_u * gw + Z * (d1_zt - 0.15)),
        bm_e_glass.verts.new(d1_c - d1_u * gw + Z * (d1_zt - 0.15)),
    ))
    # Twin brushed-stainless architectural vertical pull bars at 1:1 height (1.05 m above floor)
    pull_z = d1_zb + 1.05
    for sign in (-1.0, 1.0):
        pxy = d1_c - d1_u * (d1_w * 0.34) + d1_n * (sign * (leaf_t * 0.5 + 0.052))
        hst.add_beam(bm_e_steel, Vector((pxy.x, pxy.y, pull_z - 0.38)), Vector((pxy.x, pxy.y, pull_z + 0.38)), 0.018, 0.018)
        for dz in (-0.28, 0.28):
            sp = Vector((pxy.x, pxy.y, pull_z + dz))
            hst.add_beam(bm_e_steel, sp - d1_n * (sign * 0.055), sp, 0.012, 0.012)
        led_p = d1_c + d1_u * (d1_w * 0.43) + d1_n * (sign * (leaf_t * 0.5 + 0.008))
        hst.add_beam(bm_e_led, led_p + Z * (d1_zb + 0.18), led_p + Z * (d1_zt - 0.18), 0.010, 0.008)

    # Hinged at right jamb d1_p1, swings inward (-92 deg into lobby!)
    e1_piv = Vector((d1_p1.x, d1_p1.y, d1_zb))
    e1_u = (d1_p0 - d1_p1).normalized()
    e1_yaw = math.atan2(e1_u.y, e1_u.x)
    e1_glb, e1_sha = interactive_doors.export_door_glb(
        out_dir, "main_entry",
        [
            ("wood", bm_e_wood, mats["cedar"], True, 35.0, 0.55),
            ("frame", bm_e_frame, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_e_glass, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_e_steel, mats["steel"], True, 35.0, 1.0),
            ("led", bm_e_led, mats["led"], False, 35.0, 1.0),
        ],
        pivot=e1_piv, closed_yaw_rad=e1_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "main_entry", "glb": str(e1_glb), "glb_sha256": e1_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(e1_piv.x, 4), round(e1_piv.y, 4), round(e1_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(e1_yaw), 3),
        "swing_deg": -92.0,
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(d1_p0.x, 4), round(d1_p0.y, 4)], [round(d1_p1.x, 4), round(d1_p1.y, 4)]],
        "z_range": [round(d1_zb, 3), round(d1_zt, 3)],
        "interact_radius": 2.6, "sky_vis": 0.72, "warm_lamp": 0.35, "ao": 0.88,
    })
    door_meta["main_entry"] = (d1_c, d1_n, d1_zb)

    # -------------------------------------------------------------------------
    # 2. Interactive Door #2: `apt1_entry` (Hinged Interior Show Apartment #1 Oak Door, L1 East Wing)
    # -------------------------------------------------------------------------
    a_p0 = Vector((APT1_WALL_X, APT1_DOOR_Y0, FLOOR_1_Z))
    a_p1 = Vector((APT1_WALL_X, APT1_DOOR_Y1, FLOOR_1_Z))
    a_u = (a_p1 - a_p0).normalized()   # +Y
    a_n = Vector((-1.0, 0.0, 0.0))     # faces lobby (-X)
    a_w = (a_p1 - a_p0).length
    a_h = 2.25
    a_c = 0.5 * (a_p0 + a_p1)
    # Static bronze jambs + threshold stay in master.glb
    hst.add_beam(bm_frame, a_p0 - Z * 0.01, a_p0 + Z * (a_h + 0.03), 0.045, 0.065)
    hst.add_beam(bm_frame, a_p1 - Z * 0.01, a_p1 + Z * (a_h + 0.03), 0.045, 0.065)
    hst.add_beam(bm_frame, a_p0 + Z * (a_h + 0.02), a_p1 + Z * (a_h + 0.02), 0.055, 0.065)
    hst.add_beam(bm_steel, a_p0 + Z * 0.004, a_p1 + Z * 0.004, 0.11, 0.008)

    bm_a_oak = bmesh.new()
    bm_a_fr = bmesh.new()
    bm_a_st = bmesh.new()
    leaf_a = [
        a_c - a_u * (a_w * 0.47) - a_n * 0.024 + Z * 0.008,
        a_c + a_u * (a_w * 0.47) - a_n * 0.024 + Z * 0.008,
        a_c + a_u * (a_w * 0.47) + a_n * 0.024 + Z * 0.008,
        a_c - a_u * (a_w * 0.47) + a_n * 0.024 + Z * 0.008,
    ]
    sj.prism(bm_a_oak, leaf_a, Z * (a_h - 0.016))
    for sign in (-1.0, 1.0):
        for frac in np.linspace(-0.34, 0.34, 7):
            gp = a_c + a_u * (a_w * frac) + a_n * (sign * 0.026)
            hst.add_beam(bm_a_fr, gp + Z * 0.02, gp + Z * (a_h - 0.03), 0.005, 0.006)
        hp = a_c - a_u * (a_w * 0.32) + a_n * (sign * 0.064)
        hst.add_beam(bm_a_st, Vector((hp.x, hp.y, FLOOR_1_Z + 0.85)), Vector((hp.x, hp.y, FLOOR_1_Z + 1.25)), 0.015, 0.015)
        for dz in (-0.14, 0.14):
            sp = Vector((hp.x, hp.y, FLOOR_1_Z + 1.05 + dz))
            hst.add_beam(bm_a_st, sp - a_n * (sign * 0.042), sp, 0.011, 0.011)

    a_piv = Vector((a_p1.x, a_p1.y, FLOOR_1_Z))
    a_eu = (a_p0 - a_p1).normalized()
    a_yaw = math.atan2(a_eu.y, a_eu.x)
    a_glb, a_sha = interactive_doors.export_door_glb(
        out_dir, "apt1_entry",
        [
            ("oak", bm_a_oak, mats["oak"], True, 35.0, 0.55),
            ("frame", bm_a_fr, mats["frame"], False, 35.0, 1.0),
            ("steel", bm_a_st, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=a_piv, closed_yaw_rad=a_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "apt1_entry", "glb": str(a_glb), "glb_sha256": a_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(a_piv.x, 4), round(a_piv.y, 4), round(a_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(a_yaw), 3),
        "swing_deg": 92.0,    # swings cleanly inward into East Wing (+X)!
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(a_p0.x, 4), round(a_p0.y, 4)], [round(a_p1.x, 4), round(a_p1.y, 4)]],
        "z_range": [round(FLOOR_1_Z, 3), round(FLOOR_1_Z + a_h, 3)],
        "interact_radius": 2.4, "sky_vis": 0.35, "warm_lamp": 0.72, "ao": 0.85,
    })
    door_meta["apt1_entry"] = (a_c, a_n, FLOOR_1_Z)

    # -------------------------------------------------------------------------
    # 3. LEVEL 2 — 360° Panoramic Curtain Wall (`level = -2.05`, 38 bays) + Interactive Door #3 (`l2_terrace_slide`)
    # -------------------------------------------------------------------------
    l2_xy = trace_plan_contour(-2.05, count=38)
    l2_slide_bay = pick_best_bay(l2_xy, -6.50, -8.85)
    l2_cedar = {
        pick_best_bay(l2_xy, -3.2, -7.2),
        pick_best_bay(l2_xy, 3.6, -4.3),
        pick_best_bay(l2_xy, -12.3, -3.2),
        pick_best_bay(l2_xy, 12.2, 0.5),
        pick_best_bay(l2_xy, -3.2, 2.8),
        pick_best_bay(l2_xy, 7.6, 8.6),
    } - {l2_slide_bay, (l2_slide_bay - 1) % 38, (l2_slide_bay + 1) % 38}
    _, l2_doors = build_curtain_loop(
        l2_xy, FLOOR_2_Z, CEIL_2_Z, bm_teal, bm_frame, bm_glass, bm_cedar, bm_steel,
        door_bay_specs={l2_slide_bay: {"height": DOOR_HEIGHT_M, "kind": "sliding"}},
        cedar_bays=l2_cedar,
    )

    s2_p0, s2_p1, s2_n, s2_zb, s2_zt = l2_doors[l2_slide_bay]
    bm_s2f, bm_s2g, bm_s2s = interactive_doors.build_sliding_glass_leaf_bms(
        s2_p0, s2_p1, s2_zb, s2_zt, s2_n, track_offset=-0.055, handle_height=1.05, handle_side=0.22,
    )
    s2_piv = Vector((s2_p0.x, s2_p0.y, s2_zb))
    s2_u = (s2_p1 - s2_p0).normalized()
    s2_yaw = math.atan2(s2_u.y, s2_u.x)
    s2_slide = -(s2_p1 - s2_p0) * 0.92
    s2_glb, s2_sha = interactive_doors.export_door_glb(
        out_dir, "l2_terrace_slide",
        [
            ("frame", bm_s2f, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_s2g, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_s2s, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=s2_piv, closed_yaw_rad=s2_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "l2_terrace_slide", "glb": str(s2_glb), "glb_sha256": s2_sha,
        "kind": "sliding", "initial_open": False,
        "pivot": [round(s2_piv.x, 4), round(s2_piv.y, 4), round(s2_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(s2_yaw), 3),
        "swing_deg": 0.0,
        "slide": [round(s2_slide.x, 4), round(s2_slide.y, 4), 0.0],
        "barrier": [[round(s2_p0.x, 4), round(s2_p0.y, 4)], [round(s2_p1.x, 4), round(s2_p1.y, 4)]],
        "z_range": [round(s2_zb, 3), round(s2_zt, 3)],
        "interact_radius": 2.6, "sky_vis": 0.80, "warm_lamp": 0.30, "ao": 0.90,
    })
    door_meta["l2_terrace_slide"] = (0.5 * (s2_p0 + s2_p1), s2_n, s2_zb)

    # -------------------------------------------------------------------------
    # 4. LEVEL 3 — 360° Panoramic Curtain Wall (`level = -2.20`, 38 bays) + Interactive Door #4 (`l3_terrace_slide`)
    # -------------------------------------------------------------------------
    l3_xy = trace_plan_contour(-2.20, count=38)
    l3_slide_bay = pick_best_bay(l3_xy, 5.80, -4.55)
    l3_cedar = {
        pick_best_bay(l3_xy, -3.2, -7.2),
        pick_best_bay(l3_xy, 2.8, -4.0),
        pick_best_bay(l3_xy, -12.1, -3.2),
        pick_best_bay(l3_xy, 12.1, 0.6),
        pick_best_bay(l3_xy, -3.2, 2.8),
        pick_best_bay(l3_xy, 7.6, 8.5),
    } - {l3_slide_bay, (l3_slide_bay - 1) % 38, (l3_slide_bay + 1) % 38}
    _, l3_doors = build_curtain_loop(
        l3_xy, FLOOR_3_Z, CEIL_3_Z, bm_teal, bm_frame, bm_glass, bm_cedar, bm_steel,
        door_bay_specs={l3_slide_bay: {"height": DOOR_HEIGHT_M, "kind": "sliding"}},
        cedar_bays=l3_cedar,
    )

    s3_p0, s3_p1, s3_n, s3_zb, s3_zt = l3_doors[l3_slide_bay]
    bm_s3f, bm_s3g, bm_s3s = interactive_doors.build_sliding_glass_leaf_bms(
        s3_p0, s3_p1, s3_zb, s3_zt, s3_n, track_offset=-0.055, handle_height=1.05, handle_side=0.22,
    )
    s3_piv = Vector((s3_p0.x, s3_p0.y, s3_zb))
    s3_u = (s3_p1 - s3_p0).normalized()
    s3_yaw = math.atan2(s3_u.y, s3_u.x)
    s3_slide = (s3_p1 - s3_p0) * 0.92
    s3_glb, s3_sha = interactive_doors.export_door_glb(
        out_dir, "l3_terrace_slide",
        [
            ("frame", bm_s3f, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_s3g, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_s3s, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=s3_piv, closed_yaw_rad=s3_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "l3_terrace_slide", "glb": str(s3_glb), "glb_sha256": s3_sha,
        "kind": "sliding", "initial_open": False,
        "pivot": [round(s3_piv.x, 4), round(s3_piv.y, 4), round(s3_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(s3_yaw), 3),
        "swing_deg": 0.0,
        "slide": [round(s3_slide.x, 4), round(s3_slide.y, 4), 0.0],
        "barrier": [[round(s3_p0.x, 4), round(s3_p0.y, 4)], [round(s3_p1.x, 4), round(s3_p1.y, 4)]],
        "z_range": [round(s3_zb, 3), round(s3_zt, 3)],
        "interact_radius": 2.6, "sky_vis": 0.85, "warm_lamp": 0.30, "ao": 0.90,
    })
    door_meta["l3_terrace_slide"] = (0.5 * (s3_p0 + s3_p1), s3_n, s3_zb)

    # -------------------------------------------------------------------------
    # 5. Wing B Elevated Penthouse Clerestory Glazing (`Z = 10.12 .. 11.12 m`)
    # -------------------------------------------------------------------------
    clere_xy = rot_ellipse_loop(*CROWN_B_C, CROWN_B_RX - 0.16, CROWN_B_RY - 0.16, CROWN_B_DEG, count=24)
    build_curtain_loop(
        clere_xy, WING_B_CLERESTORY_BOT_Z, WING_B_CLERESTORY_TOP_Z,
        bm_teal, bm_frame, bm_glass, bm_cedar, bm_steel,
        door_bay_specs=None, cedar_bays=(), add_teal_head=False,
    )

    # -------------------------------------------------------------------------
    # 6. Signature Ocean-Teal Overhang Soffit Inlays + Continuous Amber Rim LED Ribbons!
    # -------------------------------------------------------------------------
    # Look at ribbon_low-clean.png: vivid curved turquoise-teal soffit bands tucked beneath
    # the dramatic cantilevered upper roof overhangs!
    outer_roof = trace_plan_contour(0.02, count=84)
    inner_roof = trace_plan_contour(-1.75, count=84)
    # Ocean-teal downward-facing soffit band sitting 22 mm below CEIL_3_Z (zero z-fight with white shell!)
    rt_out = [bm_teal.verts.new((x, y, CEIL_3_Z - 0.022)) for x, y in outer_roof]
    rt_in = [bm_teal.verts.new((x, y, CEIL_3_Z - 0.022)) for x, y in inner_roof]
    for i in range(len(rt_out)):
        j = (i + 1) % len(rt_out)
        # Downward-facing quad (CW when viewed from +Z -> normal points -Z!)
        bm_teal.faces.new((rt_out[i], rt_in[i], rt_in[j], rt_out[j]))

    # Also subtle teal soffit band under Wing B's elevated crown canopy overhang!
    cb_out = rot_ellipse_loop(*CROWN_B_C, CROWN_B_RX + 0.88, CROWN_B_RY + 0.78, CROWN_B_DEG, count=48)
    cb_in = rot_ellipse_loop(*CROWN_B_C, CROWN_B_RX - 0.10, CROWN_B_RY - 0.10, CROWN_B_DEG, count=48)
    co_v = [bm_teal.verts.new((x, y, WING_B_CLERESTORY_TOP_Z - 0.055)) for x, y in cb_out]
    ci_v = [bm_teal.verts.new((x, y, WING_B_CLERESTORY_TOP_Z - 0.055)) for x, y in cb_in]
    for i in range(len(co_v)):
        j = (i + 1) % len(co_v)
        bm_teal.faces.new((co_v[i], ci_v[i], ci_v[j], co_v[j]))

    # Continuous glowing warm-amber recessed LED edge strips along EVERY sweeping slab rim (signature of ribbon_low-clean.png!)
    for lv, z_led, n_seg in [
        (-0.08, CEIL_1_Z + 0.04, 80),
        (-0.18, CEIL_2_Z + 0.04, 80),
        ( 0.10, CEIL_3_Z + 0.04, 84),
    ]:
        ring_xy = trace_plan_contour(lv, count=n_seg)
        secs = []
        for x, y in ring_xy:
            gx, gy = plan_grad(x, y)
            out = Vector((gx, gy, 0.0))
            base = Vector((x, y, z_led))
            secs.append([
                base - out * 0.025 - Z * 0.018,
                base + out * 0.025 - Z * 0.018,
                base + out * 0.025 + Z * 0.018,
                base - out * 0.025 + Z * 0.018,
            ])
        sj.sweep(bm_led, secs, loop=True)

    # LED strip under Wing B elevated crown canopy lip
    cb_led = rot_ellipse_loop(*CROWN_B_C, CROWN_B_RX + 0.94, CROWN_B_RY + 0.84, CROWN_B_DEG, count=48)
    secs_cb = []
    for k, (x, y) in enumerate(cb_led):
        nx, ny = x - CROWN_B_C[0], y - CROWN_B_C[1]
        out = Vector((nx, ny, 0.0)).normalized()
        base = Vector((x, y, WING_B_CLERESTORY_TOP_Z - 0.025))
        secs_cb.append([
            base - out * 0.020 - Z * 0.015, base + out * 0.020 - Z * 0.015,
            base + out * 0.020 + Z * 0.015, base - out * 0.020 + Z * 0.015,
        ])
    sj.sweep(bm_led, secs_cb, loop=True)

    # -------------------------------------------------------------------------
    # 7. Ground-Floor Rustic Stone Arch Base Piers + Warm Wall Sconces (signature of ribbon_low-clean.png!)
    # -------------------------------------------------------------------------
    # Left entry arch shoulder pier + right corner pier clad in rustic natural stone masonry,
    # rising cleanly ALL THE WAY INTO the L2 ceramic soffit (Z = 3.30 m, zero top gap!)
    for px, py, rx, ry, yaw_d, h_pier, sconce_dir in [
        (-3.25, -7.85, 0.64, 0.52, 22.0, CEIL_1_Z + 0.10, Vector((0.35, -0.94, 0.0))),
        (11.95, -3.20, 0.68, 0.54, -26.0, CEIL_1_Z + 0.10, Vector((0.55, -0.83, 0.0))),
    ]:
        th = math.radians(yaw_d)
        c, s = math.cos(th), math.sin(th)
        ring = []
        for k in range(14):
            a = math.tau * k / 14
            lx, ly = rx * math.cos(a), ry * math.sin(a)
            ring.append(Vector((px + lx * c - ly * s, py + lx * s + ly * c, -0.05)))
        sj.prism(bm_stone_pier, ring, Z * (h_pier + 0.05))
        # Architectural bronze & warm LED up/down wall sconce at 1:1 eye height (1.65 m above ground)
        sn = sconce_dir.normalized()
        sp = Vector((px, py, 1.65)) + sn * (max(rx, ry) + 0.04)
        hst.add_beam(bm_frame, sp - Z * 0.14, sp + Z * 0.14, 0.045, 0.045)
        hst.add_beam(bm_led, sp - Z * 0.10 + sn * 0.025, sp + Z * 0.10 + sn * 0.025, 0.020, 0.018)

    for bm in (bm_teal, bm_frame, bm_glass, bm_cedar, bm_led, bm_steel, bm_stone_pier):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # Keep downward-facing roof soffit teal panels pointing -Z!
    bm_teal.normal_update()
    for f in bm_teal.faces:
        if f.calc_center_median().z > CEIL_3_Z - 0.08 and abs(f.normal.z) > 0.95 and f.normal.z > 0:
            f.normal_flip()

    objs = [
        hst.link_mesh("teal_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.5),
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("cedar_louvers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("stone_arch_piers", bm_stone_pier, mats["stone_masonry"], smooth=True, sharp_deg=45.0, uv_scale=0.45),
        hst.link_mesh("arch_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]
    return objs, door_records, door_meta


# ---------------------------------------------------------------------------
# Stage 4: Curved Glass Balcony Balustrades + Integrated Ribbon Planters
# ---------------------------------------------------------------------------
def build_balustrades_and_planters(mats):
    """Build continuous 1.05 m transparent curved glass balustrades + curved ceramic/soil planter troughs on L2 & L3."""
    bm_glass = bmesh.new()
    bm_frame = bmesh.new()
    bm_oak = bmesh.new()
    bm_steel = bmesh.new()
    bm_planter = bmesh.new()
    bm_soil = bmesh.new()

    rail_h = BALUSTRADE_HEIGHT_M - 0.020  # rail top sits at exact z_base + 1.050 m!
    planter_beds = []  # exported for assemble_ribbon_low.py to populate lush 3D flora!

    for st_name, lv_rail, z_deck, lv_planter_out, lv_planter_in, n_pts in [
        ("L2", -0.34, DECK_2_Z, -0.46, -0.96, 72),
        ("L3", -0.44, DECK_3_Z, -0.56, -1.06, 72),
    ]:
        pts_xy = trace_plan_contour(lv_rail, count=n_pts)
        pts = [Vector((x, y, z_deck)) for x, y in pts_xy]
        n = len(pts)

        # Smooth continuous bronze base shoe, rounded warm oak/bronze top cap, and planar glass panels
        shoe_secs, rail_secs, glass_cols = [], [], []
        for i in range(n):
            p = pts[i]
            t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
            out = t.cross(Z).normalized()
            shoe_secs.append([
                p - out * 0.026 - Z * 0.018, p + out * 0.026 - Z * 0.018,
                p + out * 0.026 + Z * 0.052, p - out * 0.026 + Z * 0.052,
            ])
            rail_secs.append([
                p - out * 0.026 + Z * (rail_h - 0.020), p + out * 0.026 + Z * (rail_h - 0.020),
                p + out * 0.026 + Z * (rail_h + 0.020), p - out * 0.026 + Z * (rail_h + 0.020),
            ])
            glass_cols.append([p + Z * 0.048, p + Z * (rail_h - 0.018)])

        sj.sweep(bm_frame, shoe_secs, loop=True)
        sj.sweep(bm_oak, rail_secs, loop=True)
        sj.sweep(bm_glass, glass_cols, loop=True, closed=False)

        for i in range(0, n, 3):
            p = pts[i]
            ring = [p + sj.polar(a * 60.0) * 0.014 + Z * 0.02 for a in range(6)]
            sj.prism(bm_steel, ring, Z * (rail_h - 0.025))

        # Integrated curved planter troughs nestled neatly inside the balustrade along scenic terrace arcs
        # (strictly clear of the L2 & L3 sliding terrace door walk zones!)
        p_out_xy = trace_plan_contour(lv_planter_out, count=n_pts)
        p_in_xy = trace_plan_contour(lv_planter_in, count=n_pts)
        trough_h = 0.38
        soil_z = z_deck + trough_h - 0.04

        if st_name == "L2":
            arc_targets = [(-12.6, -6.4), (-11.2, 2.2), (1.4, -6.2), (11.8, -3.0), (11.0, 7.6)]
        else:
            arc_targets = [(-12.2, -5.8), (-9.8, 2.4), (-4.2, -9.2), (12.4, 2.0), (8.2, 9.6)]

        for tx, ty in arc_targets:
            c_idx = pick_best_bay(p_out_xy, tx, ty)
            idxs = [(c_idx + k) % n_pts for k in range(-2, 4)]
            o_bot = [bm_planter.verts.new((p_out_xy[i][0], p_out_xy[i][1], z_deck - 0.01)) for i in idxs]
            o_top = [bm_planter.verts.new((p_out_xy[i][0], p_out_xy[i][1], z_deck + trough_h)) for i in idxs]
            i_bot = [bm_planter.verts.new((p_in_xy[i][0], p_in_xy[i][1], z_deck - 0.01)) for i in idxs]
            i_top = [bm_planter.verts.new((p_in_xy[i][0], p_in_xy[i][1], z_deck + trough_h)) for i in idxs]
            for k in range(len(idxs) - 1):
                bm_planter.faces.new((o_bot[k], o_bot[k + 1], o_top[k + 1], o_top[k]))
                bm_planter.faces.new((i_bot[k + 1], i_bot[k], i_top[k], i_top[k + 1]))
                bm_planter.faces.new((o_top[k], o_top[k + 1], i_top[k + 1], i_top[k]))
                bm_planter.faces.new((i_bot[k], i_bot[k + 1], o_bot[k + 1], o_bot[k]))
            bm_planter.faces.new((o_bot[0], o_top[0], i_top[0], i_bot[0]))
            bm_planter.faces.new((o_bot[-1], i_bot[-1], i_top[-1], o_top[-1]))

            # Inset dark organic soil bed inside trough + 5 dense planting stations per trough!
            so_v, si_v = [], []
            bed_pts = []
            for k, i in enumerate(idxs):
                ox, oy = p_out_xy[i]
                ix, iy = p_in_xy[i]
                sx_o, sy_o = ox * 0.86 + ix * 0.14, oy * 0.86 + iy * 0.14
                sx_i, sy_i = ox * 0.14 + ix * 0.86, oy * 0.14 + iy * 0.86
                so_v.append(bm_soil.verts.new((sx_o, sy_o, soil_z)))
                si_v.append(bm_soil.verts.new((sx_i, sy_i, soil_z)))
            for k in range(len(idxs) - 1):
                bm_soil.faces.new((so_v[k], so_v[k + 1], si_v[k + 1], si_v[k]))
                # Midpoint of each of the 5 curved segments -> 5 lush flora clusters per trough!
                mx = 0.25 * (p_out_xy[idxs[k]][0] + p_in_xy[idxs[k]][0] + p_out_xy[idxs[k + 1]][0] + p_in_xy[idxs[k + 1]][0])
                my = 0.25 * (p_out_xy[idxs[k]][1] + p_in_xy[idxs[k]][1] + p_out_xy[idxs[k + 1]][1] + p_in_xy[idxs[k + 1]][1])
                bed_pts.append((mx, my, soil_z))
            planter_beds.append({"storey": st_name, "points": bed_pts})

    for bm in (bm_glass, bm_frame, bm_oak, bm_steel, bm_planter, bm_soil):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # Keep soil bed faces pointing +Z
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
# Stage 5: Front Approach Steps, Arrival Plaza, Bollards & Buried Plinth
# ---------------------------------------------------------------------------
def build_steps_plaza_and_foundation(mats):
    bm_steps = bmesh.new()
    bm_apron = bmesh.new()
    bm_boll_m = bmesh.new()
    bm_boll_l = bmesh.new()
    bm_skirt = bmesh.new()

    # 1. Gentle 4-step front-center arrival cascade (0 -> 0.155 -> 0.205 -> 0.272 -> 0.340 m)
    # Step 0 sits 5 mm proud of Exolune's PATH_LIFT=0.15 m city access path; Step 0->1 riser = 0.050 m (< 0.055 m!)
    cx = PRIMARY_ENTRY[0]  # +1.00
    for j, (y0, y1, half_w, top_z) in enumerate([
        (-8.65, -7.95, 2.35, STEP_0_Z),
        (-8.00, -7.35, 2.25, STEP_1_Z),
        (-7.40, -6.75, 2.15, STEP_2_Z),
        (-6.80, -3.75, 2.45, DECK_1_Z),    # Seamless arrival terrace apron (6 mm below oak FLOOR_1_Z -> zero z-fight!)
    ]):
        outline = [
            Vector((cx - half_w, y0, 0.0)),
            Vector((cx + half_w, y0, 0.0)),
            Vector((cx + half_w, y1, 0.0)),
            Vector((cx - half_w, y1, 0.0)),
        ]
        target = bm_apron if j == 3 else bm_steps
        sj.top_slab(target, outline, top_z, -0.14 if j == 0 else 0.005, bevel=0.010)
        if 1 <= j <= 2:
            hst.add_beam(
                bm_boll_l,
                Vector((cx - half_w + 0.12, y0 - 0.008, top_z - 0.032)),
                Vector((cx + half_w - 0.12, y0 - 0.008, top_z - 0.032)),
                0.009, 0.010,
            )

    # Sculpted glowing bronze garden bollards flanking arrival cascade & corners
    for bx, by in [
        (cx - 2.65, -8.20), (cx + 2.65, -8.20),
        (cx - 2.55, -6.65), (cx + 2.55, -6.65),
        (-9.60, -10.80), (10.80, -6.30),
    ]:
        for bm, rad, z0, z1 in (
            (bm_boll_m, 0.054, -0.12, 0.42),
            (bm_boll_l, 0.042, 0.415, 0.54),
            (bm_boll_m, 0.054, 0.538, 0.58),
            (bm_boll_m, 0.075, -0.02, 0.05),
        ):
            sj.prism(
                bm,
                [Vector((bx + rad * math.cos(a), by + rad * math.sin(a), z0)) for a in np.linspace(0, math.tau, 10, endpoint=False)],
                Z * (z1 - z0),
            )

    # 2. Buried hillside retaining foundation plinth down to SKIRT_BOTTOM_Z = -1.80 m
    sk_ring = trace_plan_contour(-1.45, count=72)
    sk_top = [bm_skirt.verts.new((x, y, 0.16)) for x, y in sk_ring]
    sk_bot = [bm_skirt.verts.new((x * 0.992, y * 0.992, SKIRT_BOTTOM_Z)) for x, y in sk_ring]
    for i in range(len(sk_top)):
        j = (i + 1) % len(sk_top)
        bm_skirt.faces.new((sk_top[i], sk_top[j], sk_bot[j], sk_bot[i]))
    # Cap bottom with tessellated polygon
    bot_coords = [v.co.copy() for v in sk_bot]
    for tri in tessellate_polygon([bot_coords]):
        f = bm_skirt.faces.new([sk_bot[tri[0]], sk_bot[tri[1]], sk_bot[tri[2]]])
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()

    for bm in (bm_steps, bm_apron, bm_boll_m, bm_boll_l, bm_skirt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("entry_steps", bm_steps, mats["stone"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("terrace_deck", bm_apron, mats["stone"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("garden_bollards_body", bm_boll_m, mats["frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh("garden_bollards_led", bm_boll_l, mats["led"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh("foundation_plinth", bm_skirt, mats["dark_stone"], smooth=True, sharp_deg=45.0, uv_scale=0.4),
    ]


# ---------------------------------------------------------------------------
# Stage 6: 3-Storey Interior Oak Floors, Twin Helical Staircases, Lobby Reception,
#          Apartment Partitions, Built-In Kitchens, Ceiling LED Halos & Curtains
# ---------------------------------------------------------------------------
def floor_with_holes(bm, perimeter_xy, z_top, holes=()):
    perim = [Vector((x, y, z_top)) for x, y in perimeter_xy]
    loops = [perim, *holes]
    verts = [bm.verts.new(p) for path in loops for p in path]
    for tri in tessellate_polygon(loops):
        f = bm.faces.new([verts[i] for i in tri])
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
    offset = len(perim)
    for ring in holes:
        lip = verts[offset:offset + len(ring)]
        sj.connect(bm, lip, [bm.verts.new(p - Z * 0.14) for p in ring], True)
        offset += len(ring)


def build_helical_stair(
    well, radius, z_bot, z_top, risers, start_deg, end_deg,
    bm_oak, bm_steel, bm_glass, slab_depth=0.45,
):
    """Build a 1:1 wide collective architectural helical staircase (risers ~0.165 m, 1.02 m glass/oak guards)."""
    def tread_sec(idx):
        a = start_deg + (end_deg - start_deg) * (idx / risers)
        h = z_bot + (z_top - z_bot) * (idx / risers)
        return a, h

    for j in range(risers):
        a, _ = tread_sec(j)
        b, z = tread_sec(j + 1)
        fp = [well + sj.polar(t) * (radius - 0.065) for t in np.linspace(b - 0.5, a + 0.5, 3)]
        fp.extend((well + sj.polar(a + 0.5) * 0.19, well + sj.polar(b - 0.5) * 0.19))
        sj.top_slab(bm_oak, fp, z, z - 0.052, bevel=0.0)
        ctr = well + sj.polar(0.5 * (a + b)) * (radius * 0.60)
        post = [ctr + sj.polar(t) * 0.044 + Z * (z - 0.16) for t in range(0, 360, 72)]
        sj.prism(bm_steel, post, Z * 0.108)

    # Top flush fan landing
    fan = [well + sj.polar(t) * (radius - 0.032) for t in np.linspace(end_deg - 48.0, end_deg, 8)]
    fan.extend((well + sj.polar(end_deg) * 0.18, well + sj.polar(end_deg - 48.0) * 0.18))
    sj.top_slab(bm_oak, fan, z_top, z_top - 0.11, bevel=0.005)

    # Central brushed-steel newel column
    sj.prism(
        bm_steel,
        [well + sj.polar(i * 30.0) * 0.175 + Z * (z_bot - 0.02) for i in range(12)],
        Z * (z_top - z_bot + STAIR_GUARD_HEIGHT_M + 0.04),
    )

    def helix(bm, r, off, section):
        sj.sweep(
            bm,
            [[well + sj.polar(a) * (r + dx) + Z * (h + off + dz) for dx, dz in section]
             for a, h in (tread_sec(k) for k in range(risers + 1))],
        )

    hand = [(0.026 * math.cos(i * math.tau / 6), 0.022 * math.sin(i * math.tau / 6)) for i in range(6)]
    helix(bm_steel, radius * 0.60, -0.072, [(-0.048, -0.046), (0.048, -0.046), (0.048, 0.046), (-0.048, 0.046)])
    helix(bm_oak, radius - 0.068, STAIR_GUARD_HEIGHT_M, hand)
    helix(bm_oak, 0.195, STAIR_GUARD_HEIGHT_M, hand)

    # Helical glass guard (leave generous 1-tread entry/exit throats!)
    contacts = []
    for j in range(1, risers):
        a, z = tread_sec(j)
        contacts.append([well + sj.polar(a) * (radius - 0.064) + Z * (z + dz) for dz in (0.008, STAIR_GUARD_HEIGHT_M - 0.01)])
    sj.sweep(bm_glass, contacts, closed=False)
    helix(bm_steel, radius - 0.068, 0.044, [(-0.015, -0.020), (0.015, -0.020), (0.015, 0.020), (-0.015, 0.020)])

    # Upper landing circular glass guard leaving a generous 96° open exit throat around end_deg - 32°
    angles = np.linspace(end_deg + 16.0, end_deg + 280.0, 28)
    rim = [well + sj.polar(a) * (radius + 0.015) + Z * z_top for a in angles]
    sj.sweep(bm_glass, [[p, p + Z * (STAIR_GUARD_HEIGHT_M - 0.01)] for p in rim], closed=False)
    for bm, h, shape in (
        (bm_oak, STAIR_GUARD_HEIGHT_M, hand),
        (bm_steel, 0.022, [(-0.018, -0.020), (0.018, -0.020), (0.018, 0.020), (-0.018, 0.020)]),
    ):
        sj.sweep(bm, [[p + sj.polar(a) * dx + Z * (h + dz) for dx, dz in shape] for p, a in zip(rim, angles)])

    # Steel stairwell slab liner capping the slab cutout cleanly down to ceiling soffit below
    sj.sweep(
        bm_steel,
        [[well + sj.polar(i * 15.0) * r + Z * h
          for r, h in ((radius - 0.032, z_top - 0.004), (radius + 0.042, z_top - 0.004),
                       (radius + 0.042, z_top - slab_depth), (radius - 0.032, z_top - slab_depth))]
         for i in range(24)],
        loop=True,
    )


def add_stair_collision(tris, well, radius, z_bot, z_top, risers, start_deg, end_deg):
    def tread_sec(idx):
        return start_deg + (end_deg - start_deg) * (idx / risers), z_bot + (z_top - z_bot) * (idx / risers)

    def strip(points):
        for (a, b), (c, d) in zip(points, points[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                tris.append([[round(v, 3) for v in p] for p in tri])

    strip([[well + sj.polar(a) * r + Z * z for r in (0.20, radius - 0.055)]
           for a, z in (tread_sec(k * 0.5) for k in range(2 * risers + 1))])
    strip([[well + sj.polar(a) * r + Z * z_top for r in (0.18, radius + 0.020)]
           for a in np.linspace(end_deg - 52.0, end_deg + 5.0, 12)])


def add_ceiling_led_ring(bm_led, bm_oak, center_xyz, rx, ry, segs=36):
    """Recessed warm glowing circular/elliptical ceiling LED halo + oak medallion (signature of ribbon_low-clean.png!)."""
    cx, cy, cz = center_xyz
    inner_m = [bm_oak.verts.new((cx + (rx - 0.08) * math.cos(math.tau * k / segs),
                                 cy + (ry - 0.08) * math.sin(math.tau * k / segs), cz)) for k in range(segs)]
    bm_oak.faces.new(list(reversed(inner_m)))
    ri = [bm_led.verts.new((cx + (rx - 0.06) * math.cos(math.tau * k / segs),
                            cy + (ry - 0.06) * math.sin(math.tau * k / segs), cz - 0.012)) for k in range(segs)]
    ro = [bm_led.verts.new((cx + (rx + 0.06) * math.cos(math.tau * k / segs),
                            cy + (ry + 0.06) * math.sin(math.tau * k / segs), cz - 0.012)) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm_led.faces.new((ri[k], ri[kn], ro[kn], ro[k]))


def add_kitchen_island(bm_oak, bm_stone, bm_steel, bm_cooktop, center_xyz, yaw_deg):
    """True 1:1 architectural kitchen island (stone countertop at exact floor + 0.910 m!)."""
    cx, cy, fz = center_xyz
    ki_c = Vector((cx, cy, fz + KITCHEN_COUNTER_HEIGHT_M - 0.931))
    ki_rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    sj.worktop(bm_stone, bm_oak, bm_steel, bm_cooktop, ki_c, ki_rot)
    for sx in np.linspace(-1.05, 1.05, 16):
        res_s = bmesh.ops.create_cube(bm_oak, size=1.0)
        loc = Vector((cx, cy, fz)) + ki_rot @ Vector((sx, -0.425, 0.435))
        bmesh.ops.transform(bm_oak, matrix=Matrix.Translation(loc) @ ki_rot @ Matrix.Diagonal((0.042, 0.024, 0.85, 1.0)), verts=res_s["verts"])


def build_interior_millwork(mats):
    objs = []

    # 1. Three continuous warm oak interior floors scribed cleanly inside glazing
    bm_f1 = bmesh.new()
    floor_with_holes(bm_f1, trace_plan_contour(-1.88, count=64), FLOOR_1_Z)
    objs.append(hst.link_mesh("interior_l1_floor", bm_f1, mats["oak"], smooth=False, uv_scale=0.45))

    bm_f2 = bmesh.new()
    hole_12 = [WELL_12 + sj.polar(-k * 12.0) * (RADIUS_12 - 0.03) + Z * FLOOR_2_Z for k in range(30)]
    floor_with_holes(bm_f2, trace_plan_contour(-1.98, count=64), FLOOR_2_Z, holes=[hole_12])
    objs.append(hst.link_mesh("interior_l2_floor", bm_f2, mats["oak"], smooth=False, uv_scale=0.45))

    bm_f3 = bmesh.new()
    hole_23 = [WELL_23 + sj.polar(-k * 12.0) * (RADIUS_23 - 0.03) + Z * FLOOR_3_Z for k in range(30)]
    floor_with_holes(bm_f3, trace_plan_contour(-2.12, count=64), FLOOR_3_Z, holes=[hole_23])
    objs.append(hst.link_mesh("interior_l3_floor", bm_f3, mats["oak"], smooth=False, uv_scale=0.45))

    # 2. Glowing Circular Recessed Ceiling LED Halos + Warm Oak Medallions on ALL 3 floors!
    # Look at ribbon_low-clean.png: every wing & central atrium glows warmly with circular ceiling rings!
    bm_c_led = bmesh.new()
    bm_c_oak = bmesh.new()
    for cx, cy, cz, rx, ry in [
        # Level 1 (Left Lounge, Central Lobby, East Show Apt #1 Living & Dining)
        (-7.40, -3.50, CEIL_1_Z - 0.018, 2.35, 1.85),
        ( 0.65, -0.60, CEIL_1_Z - 0.018, 1.95, 1.65),
        ( 7.60,  0.20, CEIL_1_Z - 0.018, 2.25, 1.75),
        ( 7.40,  4.80, CEIL_1_Z - 0.018, 1.85, 1.45),
        # Level 2 (West Show Apt #2 Lounge, Central Gallery, East Panoramic Suite)
        (-7.20, -3.40, CEIL_2_Z - 0.018, 2.35, 1.85),
        ( 0.70, -0.45, CEIL_2_Z - 0.018, 1.75, 1.50),
        ( 7.40,  1.20, CEIL_2_Z - 0.018, 2.35, 1.85),
        # Level 3 (West Solar-Dome Suite, Central Atrium, East Penthouse Clerestory Crown!)
        (-7.10, -3.35, CEIL_3_Z - 0.018, 2.30, 1.80),
        ( 0.65, -0.40, CEIL_3_Z - 0.018, 1.55, 1.35),
        (CROWN_B_C[0], CROWN_B_C[1], WING_B_CLERESTORY_TOP_Z - 0.08, 2.55, 2.05),
    ]:
        add_ceiling_led_ring(bm_c_led, bm_c_oak, (cx, cy, cz), rx, ry)
    for bm_c in (bm_c_led, bm_c_oak):
        bm_c.normal_update()
        for f in bm_c.faces:
            if f.normal.z > 0.0:
                f.normal_flip()
    objs.append(hst.link_mesh("ceiling_led_halos", bm_c_led, mats["led"], smooth=False, uv_scale=1.0))
    objs.append(hst.link_mesh("ceiling_oak_medallions", bm_c_oak, mats["oak"], smooth=False, uv_scale=0.45))

    # 3. Twin Grand Helical Atrium Staircases (L1->L2 & L2->L3)
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    build_helical_stair(
        WELL_12, RADIUS_12, FLOOR_1_Z, FLOOR_2_Z, RISERS_12, START_12, END_12,
        bm_st_oak, bm_st_steel, bm_st_glass, slab_depth=(FLOOR_2_Z - CEIL_1_Z) + 0.01,
    )
    build_helical_stair(
        WELL_23, RADIUS_23, FLOOR_2_Z, FLOOR_3_Z, RISERS_23, START_23, END_23,
        bm_st_oak, bm_st_steel, bm_st_glass, slab_depth=(FLOOR_3_Z - CEIL_2_Z) + 0.01,
    )

    # 4. Collective Lobby Millwork (Warm Slatted-Oak Reception/Mail Wall + Sculpted Desk) & Apartment Partitions
    bm_part_oak = bmesh.new()
    bm_part_st = bmesh.new()
    bm_part_fr = bmesh.new()

    def add_wall_box(bm, x0, y0, z0, x1, y1, z1):
        mx, my, mz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
        res = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.transform(
            bm,
            matrix=Matrix.Translation((mx, my, mz)) @ Matrix.Diagonal((abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1.0)),
            verts=res["verts"],
        )

    # 4a. L1 East Show Apartment #1 acoustic partition wall at X = APT1_WALL_X (with crisp 1.17×2.25 m doorway for `apt1_entry`!)
    wx0, wx1 = APT1_WALL_X - 0.10, APT1_WALL_X + 0.10
    # South wing of partition (Y = -4.20 to APT1_DOOR_Y0)
    add_wall_box(bm_part_oak, wx0, -4.20, FLOOR_1_Z, wx1, APT1_DOOR_Y0, CEIL_1_Z)
    # North wing of partition (Y = APT1_DOOR_Y1 to +8.45)
    add_wall_box(bm_part_oak, wx0, APT1_DOOR_Y1, FLOOR_1_Z, wx1, 8.45, CEIL_1_Z)
    # Header panel above `apt1_entry` door (Z = FLOOR_1_Z + 2.25 to CEIL_1_Z)
    add_wall_box(bm_part_oak, wx0, APT1_DOOR_Y0, FLOOR_1_Z + 2.25, wx1, APT1_DOOR_Y1, CEIL_1_Z)
    # Vertical oak fluting slats on the lobby side (-X) of the apartment vestibule wall
    for sy in np.linspace(-3.95, 8.15, 36):
        if APT1_DOOR_Y0 - 0.12 <= sy <= APT1_DOOR_Y1 + 0.12:
            continue
        add_wall_box(bm_part_oak, wx0 - 0.035, sy - 0.022, FLOOR_1_Z + 0.02, wx0, sy + 0.022, CEIL_1_Z - 0.02)

    # 4b. L1 Collective Lobby Reception & Mail Alcove Desk (curved-front slatted oak + honed stone counter at 1.02 m)
    rcx, rcy, rfz = L1_RECEPTION_POS
    r_rot = Matrix.Rotation(math.radians(L1_RECEPTION_YAW), 4, "Z")
    # Slatted oak reception back feature wall (behind desk, clear of WELL_12 & lounge passage!)
    res_bw = bmesh.ops.create_cube(bm_part_oak, size=1.0)
    bmesh.ops.transform(
        bm_part_oak,
        matrix=Matrix.Translation(Vector((rcx, rcy, rfz)) + r_rot @ Vector((0.0, 0.95, 1.43))) @ r_rot @ Matrix.Diagonal((2.50, 0.16, 2.86, 1.0)),
        verts=res_bw["verts"],
    )
    # Recessed bronze collective mailbox grid framed into the reception back wall!
    for mx_off in (-0.85, -0.45, -0.05, 0.35, 0.75):
        for mz_off in (1.15, 1.48, 1.81):
            res_mb = bmesh.ops.create_cube(bm_part_fr, size=1.0)
            bmesh.ops.transform(
                bm_part_fr,
                matrix=Matrix.Translation(Vector((rcx, rcy, rfz)) + r_rot @ Vector((mx_off, 0.86, mz_off))) @ r_rot @ Matrix.Diagonal((0.34, 0.04, 0.27, 1.0)),
                verts=res_mb["verts"],
            )
    # Reception desk body (with vertical fluted oak front slats!) + honed travertine countertop (height = 0.96 m)
    res_db = bmesh.ops.create_cube(bm_part_oak, size=1.0)
    bmesh.ops.transform(
        bm_part_oak,
        matrix=Matrix.Translation(Vector((rcx, rcy, rfz)) + r_rot @ Vector((0.0, 0.0, 0.45))) @ r_rot @ Matrix.Diagonal((2.15, 0.62, 0.90, 1.0)),
        verts=res_db["verts"],
    )
    for sx in np.linspace(-1.00, 1.00, 19):
        res_fl = bmesh.ops.create_cube(bm_part_oak, size=1.0)
        bmesh.ops.transform(
            bm_part_oak,
            matrix=Matrix.Translation(Vector((rcx, rcy, rfz)) + r_rot @ Vector((sx, -0.322, 0.45))) @ r_rot @ Matrix.Diagonal((0.036, 0.024, 0.88, 1.0)),
            verts=res_fl["verts"],
        )
    res_dt = bmesh.ops.create_cube(bm_part_st, size=1.0)
    bmesh.ops.transform(
        bm_part_st,
        matrix=Matrix.Translation(Vector((rcx, rcy, rfz)) + r_rot @ Vector((0.0, 0.0, 0.93))) @ r_rot @ Matrix.Diagonal((2.22, 0.68, 0.06, 1.0)),
        verts=res_dt["verts"],
    )

    # 4c. Subtle open slatted-oak architectural room screens on L2 & L3 (define apartment entries while keeping wide open circulation!)
    # L2 slatted divider between central gallery and East Wing suite (X = +3.35, Y in [-3.4, -0.8])
    for sy in np.linspace(-3.35, -0.95, 10):
        add_wall_box(bm_part_oak, 3.30, sy - 0.032, FLOOR_2_Z, 3.46, sy + 0.032, CEIL_2_Z)
    # L2 slatted divider between central gallery and West Show Apt #2 (X = -2.45, Y in [1.0, 3.4])
    for sy in np.linspace(1.10, 3.30, 9):
        add_wall_box(bm_part_oak, -2.52, sy - 0.032, FLOOR_2_Z, -2.36, sy + 0.032, CEIL_2_Z)
    # L3 penthouse slatted oak feature backdrop behind sofa (X = +6.65, Y in [4.5, 7.2])
    for sy in np.linspace(4.55, 7.15, 11):
        add_wall_box(bm_part_oak, 6.55, sy - 0.032, FLOOR_3_Z, 6.72, sy + 0.032, CEIL_3_Z)

    # 5. Built-In 1:1 Architectural Kitchen Islands in Show Apt #1 (L1 East) & Show Apt #2 (L2 West)
    bm_ki_oak = bmesh.new()
    bm_ki_st = bmesh.new()
    bm_ki_ch = bmesh.new()
    bm_ki_ck = bmesh.new()
    add_kitchen_island(bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck, L1_KITCHEN_POS, L1_KITCHEN_YAW)
    add_kitchen_island(bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck, L2_KITCHEN_POS, L2_KITCHEN_YAW)

    # 6. Soft wave-fold sheer linen curtains neatly tucked behind fixed glazing jambs on all 3 storeys!
    bm_curt = bmesh.new()
    for cx, cy, z0, z1, yaw_d, w_c in [
        (-9.60, -7.25, FLOOR_1_Z + 0.03, CEIL_1_Z - 0.06, 26.0, 0.56),
        ( 6.60, -3.75, FLOOR_1_Z + 0.03, CEIL_1_Z - 0.06, -12.0, 0.56),
        (-9.45, -7.10, FLOOR_2_Z + 0.03, CEIL_2_Z - 0.06, 26.0, 0.54),
        ( 9.55, -2.45, FLOOR_2_Z + 0.03, CEIL_2_Z - 0.06, -32.0, 0.54),
        (-9.25, -6.95, FLOOR_3_Z + 0.03, CEIL_3_Z - 0.06, 26.0, 0.54),
        ( 9.40, -2.35, FLOOR_3_Z + 0.03, CEIL_3_Z - 0.06, -32.0, 0.54),
    ]:
        c_rot = Matrix.Rotation(math.radians(yaw_d), 4, "Z")
        nu, nz = 18, 6
        cgrid = []
        for iz in range(nz):
            fz = iz / (nz - 1)
            zv = z0 + fz * (z1 - z0)
            row = []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = (fu - 0.5) * w_c
                ly = 0.040 * math.sin(fu * math.tau * 3.0) * (0.60 + 0.40 * (1.0 - fz))
                p = Vector((cx, cy, zv)) + c_rot @ Vector((lx, ly, 0.0))
                row.append(bm_curt.verts.new(p))
            cgrid.append(row)
        for iz in range(nz - 1):
            for iu in range(nu - 1):
                bm_curt.faces.new((cgrid[iz][iu], cgrid[iz][iu + 1], cgrid[iz + 1][iu + 1], cgrid[iz + 1][iu]))

    for bm in (bm_st_oak, bm_st_steel, bm_st_glass, bm_part_oak, bm_part_st, bm_part_fr,
               bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck, bm_curt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        hst.link_mesh("staircase_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("staircase_steel", bm_st_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("staircase_glass", bm_st_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("interior_partitions_oak", bm_part_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("reception_counter_stone", bm_part_st, mats["counter"], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        hst.link_mesh("lobby_mailboxes_bronze", bm_part_fr, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("kitchen_island_oak", bm_ki_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("kitchen_island_stone", bm_ki_st, mats["counter"], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        hst.link_mesh("kitchen_sink_faucet", bm_ki_ch, mats["steel"], smooth=True, sharp_deg=45.0, uv_scale=1.0),
        hst.link_mesh("kitchen_cooktop_backing", bm_ki_ck, mats["cooktop"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_linen_curtains", bm_curt, mats["linen"], smooth=True, sharp_deg=65.0, uv_scale=1.2),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 7: 3-Storey Walkable Collision (`collision.json`) + `walk_spec.json`
# ---------------------------------------------------------------------------
def export_walkable_collision(shell_obj, door_meta, out_dir: Path):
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

    # Explicit walkable floors, steps, and arrival apron across ALL 3 storeys
    for name in ("entry_steps", "terrace_deck", "interior_l1_floor", "interior_l2_floor", "interior_l3_floor"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    # Smooth continuous helical walk ramps for BOTH staircases (L1->L2 & L2->L3)
    add_stair_collision(walk_tris, WELL_12, RADIUS_12, FLOOR_1_Z, FLOOR_2_Z, RISERS_12, START_12, END_12)
    add_stair_collision(walk_tris, WELL_23, RADIUS_23, FLOOR_2_Z, FLOOR_3_Z, RISERS_23, START_23, END_23)

    # Walkable exterior ceramic ribbon balcony decks on L2 (DECK_2_Z) and L3 (DECK_3_Z)
    s_mesh = shell_obj.data
    s_mesh.calc_loop_triangles()
    for tri in s_mesh.loop_triangles:
        pts = [s_mesh.vertices[vi].co for vi in tri.vertices]
        c = (pts[0] + pts[1] + pts[2]) / 3.0
        n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
        if n.length > 1e-4:
            n.normalize()
            if n.z > 0.80:
                is_l1_base = (DECK_1_Z - 0.10) < c.z < (FLOOR_1_Z + 0.08)
                is_l2_deck = (DECK_2_Z - 0.14) < c.z < (FLOOR_2_Z + 0.12)
                is_l3_deck = (DECK_3_Z - 0.14) < c.z < (FLOOR_3_Z + 0.12)
                if is_l1_base or is_l2_deck or is_l3_deck:
                    walk_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    # Wall collision: closed glazing, terrace glass balustrades, stair glass guards, cedar louvers,
    # interior partitions, reception desk, kitchen islands, stone piers, terrace planters
    for name in (
        "architectural_glass", "balustrade_glass", "staircase_glass", "cedar_louvers",
        "interior_partitions_oak", "reception_counter_stone", "kitchen_island_oak",
        "stone_arch_piers", "terrace_planters",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45)

    # Decimated shell vertical ceramic ribbons/walls
    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.ops.object.select_all(action="DESELECT")
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 1600 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.55)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Emit walk_spec.json covering L1 -> L2 -> L3 + ALL 4 interactive doors + solid barriers!
    def stair_pts(well, r, z0, z1, a0, a1, steps=36):
        pts = []
        for k in range(steps + 1):
            t = k / steps
            a = math.radians(a0 + (a1 - a0) * t)
            pts.append([round(well.x + r * math.cos(a), 3), round(well.y + r * math.sin(a), 3), round(z0 + (z1 - z0) * t, 3)])
        return pts

    def polar_pt(well, r, deg, z):
        a = math.radians(deg)
        return [round(well.x + r * math.cos(a), 3), round(well.y + r * math.sin(a), 3), round(z, 3)]

    cx = PRIMARY_ENTRY[0]
    e_c, e_n, e_z = door_meta["main_entry"]
    a_c, a_n, a_z = door_meta["apt1_entry"]
    s2_c, s2_n, s2_z = door_meta["l2_terrace_slide"]
    s3_c, s3_n, s3_z = door_meta["l3_terrace_slide"]

    def pt_v(v, z):
        return [round(v.x, 3), round(v.y, 3), round(z, 3)]

    entry_approach = [
        [round(cx, 3), -8.30, STEP_0_Z],
        [round(cx, 3), -7.65, STEP_1_Z],
        [round(cx, 3), -7.05, STEP_2_Z],
        [round(cx, 3), -6.20, FLOOR_1_Z],
        pt_v(e_c + e_n * 1.15, FLOOR_1_Z),
        pt_v(e_c - e_n * 1.15, FLOOR_1_Z),   # straight through `main_entry`!
    ]

    # Route 1: Full L1 -> L2 (out onto L2 West Ribbon Terrace via `l2_terrace_slide`) -> L3 (out onto L3 Sky Terrace via `l3_terrace_slide`)
    route_l1_to_l3 = [
        *entry_approach,
        [1.50, -1.60, FLOOR_1_Z],
        [1.45,  0.40, FLOOR_1_Z],
        [-0.35, 0.90, FLOOR_1_Z],
        polar_pt(WELL_12, 1.55, START_12 + 26.0, FLOOR_1_Z),
        polar_pt(WELL_12, 0.92, START_12 + 16.0, FLOOR_1_Z),
        *stair_pts(WELL_12, 0.88, FLOOR_1_Z, FLOOR_2_Z, START_12, END_12, steps=36),
        polar_pt(WELL_12, 0.88, END_12 - 28.0, FLOOR_2_Z),
        polar_pt(WELL_12, 1.85, END_12 - 30.0, FLOOR_2_Z),
        [1.45, -0.80, FLOOR_2_Z],
        [-1.80, -2.50, FLOOR_2_Z],
        [-4.90, -5.20, FLOOR_2_Z],
        pt_v(s2_c - s2_n * 1.15, FLOOR_2_Z),
        pt_v(s2_c + s2_n * 0.95, DECK_2_Z),   # out through `l2_terrace_slide` onto L2 Ribbon Terrace!
        pt_v(s2_c - s2_n * 1.15, FLOOR_2_Z),  # back inside L2 Show Apt #2
        [-4.90, -5.20, FLOOR_2_Z],
        [-1.80, -2.50, FLOOR_2_Z],
        [1.45, -0.80, FLOOR_2_Z],
        [2.75,  0.80, FLOOR_2_Z],
        [2.85,  2.55, FLOOR_2_Z],
        polar_pt(WELL_23, 1.52, START_23 + 26.0, FLOOR_2_Z),
        polar_pt(WELL_23, 0.90, START_23 + 16.0, FLOOR_2_Z),
        *stair_pts(WELL_23, 0.86, FLOOR_2_Z, FLOOR_3_Z, START_23, END_23, steps=36),
        polar_pt(WELL_23, 0.86, END_23 - 28.0, FLOOR_3_Z),
        polar_pt(WELL_23, 1.80, END_23 - 30.0, FLOOR_3_Z),
        [4.80,  1.20, FLOOR_3_Z],
        [5.20, -1.60, FLOOR_3_Z],
        pt_v(s3_c - s3_n * 1.15, FLOOR_3_Z),
        pt_v(s3_c + s3_n * 0.95, DECK_3_Z),   # out through `l3_terrace_slide` onto L3 Sky Terrace!
    ]

    # Route 2: Ground Entry -> Lobby -> through `apt1_entry` into L1 East Show Apartment #1 & Lounge!
    route_l1_apt1 = [
        *entry_approach,
        [1.75, -1.40, FLOOR_1_Z],
        [2.85,  0.05, FLOOR_1_Z],
        pt_v(a_c + a_n * 0.95, FLOOR_1_Z),
        pt_v(a_c - a_n * 1.05, FLOOR_1_Z),    # straight through `apt1_entry`!
        [6.10,  0.10, FLOOR_1_Z],
        [6.60,  2.20, FLOOR_1_Z],
    ]

    walk_spec = {
        "id": "ribbon_low",
        "routes": [
            {"name": "lobby_to_l2_l3_terraces", "points": route_l1_to_l3},
            {"name": "lobby_to_apt1_show_unit", "points": route_l1_apt1},
        ],
        "door_checks": [
            {"name": "main_entry",       "from": pt_v(e_c + e_n * 1.10, FLOOR_1_Z),  "to": pt_v(e_c - e_n * 1.10, FLOOR_1_Z)},
            {"name": "apt1_entry",       "from": pt_v(a_c + a_n * 0.95, FLOOR_1_Z),  "to": pt_v(a_c - a_n * 0.95, FLOOR_1_Z)},
            {"name": "l2_terrace_slide", "from": pt_v(s2_c - s2_n * 1.10, FLOOR_2_Z), "to": pt_v(s2_c + s2_n * 0.95, DECK_2_Z)},
            {"name": "l3_terrace_slide", "from": pt_v(s3_c - s3_n * 1.10, FLOOR_3_Z), "to": pt_v(s3_c + s3_n * 0.95, DECK_3_Z)},
        ],
        "barriers": [
            {"name": "l1_closed_glazing",   "from": [-7.0, -7.8, FLOOR_1_Z], "to": [-7.0, -10.2, FLOOR_1_Z]},
            {"name": "l1_apt1_partition",   "from": [3.20, 2.20, FLOOR_1_Z], "to": [5.10, 2.20, FLOOR_1_Z]},
            {"name": "l2_glass_balustrade", "from": [-6.5, -9.8, DECK_2_Z],  "to": [-6.5, -11.6, DECK_2_Z]},
            {"name": "l3_glass_balustrade", "from": [5.8, -5.8, DECK_3_Z],   "to": [5.8, -7.6, DECK_3_Z]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 8: UV1 Lightmap Packing (0 overlapping texels!) + Cycles OPTIX GI Bake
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
    for angle_deg in (28.0, 25.0, 22.0):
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

        for shape, margin in [
            ("CONCAVE", 0.0022), ("CONCAVE", 0.0030),
            ("CONVEX", 0.0030), ("AABB", 0.0034), ("AABB", 0.0044),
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


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=160):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="c2a-ribbon-low"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=90.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "balustrade_glass", "staircase_glass"):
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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles Warm 3-Storey Collective Interior + Rim LED GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        for lname, loc, energy, radius in [
            # Level 1 (Left Lounge, Central Lobby, Stairwell, East Show Apt #1 Living/Kitchen)
            ("_BL_L1_WestA", (-7.40, -3.50, CEIL_1_Z - 0.36), 620, 0.85),
            ("_BL_L1_WestB", (-8.80, -0.40, CEIL_1_Z - 0.40), 420, 0.75),
            ("_BL_L1_Lobby", ( 0.70, -0.60, CEIL_1_Z - 0.34), 660, 0.90),
            ("_BL_L1_Stair", ( 0.65,  2.65, CEIL_1_Z - 0.38), 380, 0.70),
            ("_BL_L1_EastA", ( 7.40, -0.30, CEIL_1_Z - 0.36), 600, 0.85),
            ("_BL_L1_EastB", ( 7.60,  4.40, CEIL_1_Z - 0.38), 540, 0.80),
            ("_BL_L1_Entry", ( 1.00, -5.60, CEIL_1_Z - 0.45), 260, 0.65),
            # Level 2 (West Show Apt #2, Central Atrium, East Suite)
            ("_BL_L2_WestA", (-7.20, -3.40, CEIL_2_Z - 0.36), 640, 0.85),
            ("_BL_L2_WestB", (-6.20,  0.50, CEIL_2_Z - 0.40), 460, 0.75),
            ("_BL_L2_Cent",  ( 0.70, -0.40, CEIL_2_Z - 0.36), 540, 0.80),
            ("_BL_L2_Stair", ( 4.15,  4.75, CEIL_2_Z - 0.38), 420, 0.70),
            ("_BL_L2_EastA", ( 7.40,  0.40, CEIL_2_Z - 0.36), 620, 0.85),
            ("_BL_L2_EastB", ( 7.80,  4.80, CEIL_2_Z - 0.38), 520, 0.80),
            # Level 3 (West Dome Suite, Central Gallery, East Penthouse Clerestory Lounge)
            ("_BL_L3_WestA", (-7.10, -3.35, CEIL_3_Z - 0.36), 620, 0.85),
            ("_BL_L3_WestB", (-6.40,  0.40, CEIL_3_Z - 0.40), 420, 0.75),
            ("_BL_L3_Cent",  ( 0.65, -0.40, CEIL_3_Z - 0.36), 480, 0.75),
            ("_BL_L3_EastA", ( 6.50, -0.40, CEIL_3_Z - 0.36), 640, 0.85),
            ("_BL_L3_Crown", (CROWN_B_C[0], CROWN_B_C[1], WING_B_CLERESTORY_TOP_Z - 0.45), 700, 0.95),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.70, 0.36)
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


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--tripo", type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=160)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = hst.build_materials(a.scans)
    # Tune rich warm honey-cedar louvers, golden architectural oak, deep ocean-teal soffits, stone piers & soil!
    mats["cedar"] = hst.make_pbr_material(
        "cedar_wood", "slatted_timber", tint=(0.54, 0.27, 0.12), rough=0.48, metal=0.0,
        scan_dir=a.scans, scan_prefix="fine_grained_wood", normal_strength=0.38, tex_mix=0.72,
    )
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.72, 0.49, 0.28), rough=0.44, metal=0.0,
        scan_dir=a.scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.68,
    )
    mats["teal"] = hst.make_pbr_material(
        "teal", "teal", tint=(0.036, 0.175, 0.195), rough=0.38, metal=0.06,
        scan_dir=a.scans, scan_prefix="white_plaster_02", normal_strength=0.12, tex_mix=0.22,
    )
    mats["linen"] = hst.make_pbr_material(
        "linen", "linen", tint=(0.86, 0.80, 0.71), rough=0.88, metal=0.0,
        scan_dir=a.scans, scan_prefix="rough_linen", normal_strength=0.35, tex_mix=0.50,
    )
    mats["stone_masonry"] = hst.make_pbr_material(
        "stone_masonry", "stone", tint=(0.84, 0.79, 0.70), rough=0.82, metal=0.0,
        scan_dir=a.scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.72, tex_mix=0.88,
    )
    mats["soil"] = hst.make_pbr_material(
        "planter_soil", "soil", tint=(0.30, 0.23, 0.16), rough=0.96, metal=0.0,
        scan_dir=a.scans, scan_prefix="farm_soil", normal_strength=0.65, tex_mix=0.86,
    )

    shell, features = build_ribbon_exoskeleton(a.tripo, mats)
    pv_objs, laminate = build_pv_arrays(shell, mats)
    ext_objs, door_records, door_meta = build_exterior_kit_and_doors(shell, mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    bal_objs, planter_beds = build_balustrades_and_planters(mats)
    step_objs = build_steps_plaza_and_foundation(mats)
    int_objs = build_interior_millwork(mats)

    # CRITICAL ORDER: Tripo_Carved_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, *ext_objs, *bal_objs, *step_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_low"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f"RIBBON_LOW ARCH: {len(all_objs)} parts, {total_tris} tris, bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()}", flush=True)
    print(f"  Size: W={hi[0]-lo[0]:.2f} m (legacy 29.39), D={hi[1]-lo[1]:.2f} m (legacy 22.75), H_above_0={hi[2]:.2f} m (legacy 11.40)", flush=True)

    if total_tris > 59000:
        raise ValueError(f"ribbon_low exceeds LOD0 budget ({total_tris} > 59000)")

    col_path = export_walkable_collision(shell, door_meta, a.out)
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
        "id": "ribbon_low",
        "kind": "ribbon_habitat",
        "floors": 3,
        "backend": "Class-A sculpted 3-level OpenVDB ribbon exoskeleton + CAD millwork + CITYDOR1 doors + CC0 instanced prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": features["tripo_sha256"],
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [PRIMARY_ENTRY],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": 1, "handle": 2},
            "assemblies": {"primary_entry": ["door", "threshold", "handle"]},
        },
        "planter_beds": planter_beds,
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
        "shell_finish": features["finish"],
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
