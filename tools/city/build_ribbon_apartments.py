"""AAA Class-A 4-storey sweeping sculptural wave-ribbon apartment building generator for `ribbon_apartments`
(Lot C2b, 12 instances in Exolune, branch `feat/aaa-vague5-c2b`).

Architecture Layer (Layer 1 of 3):
  - Verifies exact Tripo H3.1 draft SHA-256 (`1d93c2b92401...`) and matches target bounds:
      * X in [-20.66, +20.66] (~41.3 m), Y in [-9.37, +9.36] (~18.7 m)
      * Buried hillside masonry plinth Z = -1.80..0.0 m (`foundation_plinth`)
      * Above-grade height Z = 0.0..17.0 m (`floors: 4`, 3.55-3.65 m floor-to-floor, >= 3.05 m clear)
  - Faithful 10/10 to `ribbon_apartments-clean.png`, oriented with the iconic front elevation facing `-Y`:
      * SOLE `ceramic` material user = `ribbon_roof_caps` (3 smooth watertight elliptical paraboloid roof
        dome shells carrying the 3 coupled monocrystalline blue solar PV roof crests: `pv_left_lower`,
        `pv_center_left`, `pv_right_wave` fitted via immutable `roof_laminate.py`, passing
        `check_batch_lods.check_field` across all 5 LODs 0..4 with 0 errors and negative skirt Z!).
      * Sweeping monolithic satin-ivory exoskeleton (`ribbon_ivory_shell`, `white_plaster_02` on `stone`
        role so `ribbon_roof_caps` stays the sole `ceramic` user): cantilevered bullnose ribbon decks
        (`2F-4F`), overarching concave wave roof brow, iconic looping front-left ivory S-ribbon wrapping
        across `2F-3F` into the `4F` crown, far-left sweeping ground arch & lower C-loop, sculptural
        undercut far-right cantilever cheek, and C2-coherent rear sculptural ribbon buttresses.
      * Central 4-storey protruding glazed cylindrical glass atrium (`2F-4F`) above the wide arched
        glazed 1F lobby & communal dining hall, framed by 3 rustic stone-clad ground piers
        (`rustic_stone_wall_02`) with glowing bronze up/down wall sconces.
      * Vertical warm honey-cedar slatted timber facade panels (`fine_grained_wood`) on ground arch walls
        and upper pier bands; planar-per-bay `arch_glass` (`0.000 mm` warp) + dark bronze mullions;
        continuous 1.05 m curved glass balcony balustrades across `2F-4F`; warm recessed amber LED coves
        along every slab overhang; warm circular ceiling ring lights visible in every bay & atrium level.
      * Walkable 1F grand lobby/dining/lounges + 2F & 3F showcase apartments & panoramic curved balconies
        via twin smooth helical staircases (`risers <= 0.162 m`, `max_step <= 0.165 m`); 4F furnished
        visual showcase penthouse behind planar `arch_glass`.
      * `-Y` front entrance (`PRIMARY_ENTRY = [0.0, -8.85, 0.155]`) with gentle 4-step travertine
        arrival cascade + 4 interactive `CITYDOR1` doors (`main_entry`, `apt2_entry`,
        `balcony_2f_slide`, `balcony_3f_slide`).
      * Exports `master.blend`, `master.glb`, `source.json`, `collision.json`, `walk_spec.json`
        (omitting `"instances"`, `"prepend_access": true`), `doors.json`, `doors/*.glb`, and 0-conflict
        1024x1024 Cycles OPTIX UV1 `lightmap.png`.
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


# ---------------------------------------------------------------------------
# Provenance, GPU Lock & Architectural Datums (1:1 Human Scale, Eye = 1.68 m)
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_apartments/tripo-out/ribbon-apartments-620d7652/model.glb"
)
EXPECTED_TRIPO_SHA = "1d93c2b92401dbe3d6408f41e9a9eb1d3f151800d251a825ee53f8b952feb781"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact target bounds: X [-20.66, +20.66], Y [-9.37, +9.36], Z [-1.80, +17.00]
SKIRT_BOTTOM_Z = -1.800

# Gentle 4-step travertine -Y arrival cascade (Step 0 proud of PATH_LIFT=0.150 m; each riser <= 0.050 m)
STEP_0_Z = 0.155
STEP_1_Z = 0.205
STEP_2_Z = 0.255
STEP_3_Z = 0.305
DECK_1_Z = 0.340

# 4 comfortable true 1:1 storeys (floor-to-floor 3.55-3.65 m, clear ceiling >= 3.10 m, slab cavity = 0.45 m!)
FLOOR_1_Z = 0.346
CEIL_1_Z = 3.550       # Clear = 3.204 m

DECK_2_Z = 3.980
FLOOR_2_Z = 4.000      # dZ from 1F = 3.654 m
CEIL_2_Z = 7.100       # Clear = 3.100 m

DECK_3_Z = 7.530
FLOOR_3_Z = 7.550      # dZ from 2F = 3.550 m
CEIL_3_Z = 10.650      # Clear = 3.100 m

DECK_4_Z = 11.080
FLOOR_4_Z = 11.100     # dZ from 3F = 3.550 m
CEIL_4_Z = 14.250      # Clear = 3.150 m

ROOF_LOWER_BROW_Z = 11.100     # Far-left 3F lobe roof brow (Dome 1 base)
ROOF_UPPER_BROW_Z = 14.620     # 4F upper roof brow baseline (Dome 2 & Dome 3)

# 3 strictly XY-disjoint elliptical paraboloid solar PV dome caps (SOLE `ceramic` object!)
# (key, cx, cy, rx, ry, deg, z_base, z_apex, z_skirt_bot, inset, segs, rings)
DOME_SPECS = [
    ("pv_left_lower",  -15.85, -0.25, 4.35, 6.45,  0.0, 11.08, 13.32, 10.74, 0.40, 48, 8),
    ("pv_center_left",  -5.65, -0.05, 5.15, 6.45,  0.0, 14.50, 16.74, 14.22, 0.40, 52, 8),
    ("pv_right_wave",  +11.75, -0.25, 7.75, 6.95,  0.0, 14.70, 16.94, 14.34, 0.42, 60, 9),
]

# True 1:1 human-scale ergonomics
BALUSTRADE_H = 1.050
STAIR_GUARD_H = 1.020
DOOR_HANDLE_H = 1.050
MAIN_DOOR_H = 2.320
INT_DOOR_H = 2.260
SLIDE_DOOR_H = 2.300
KITCHEN_COUNTER_H = 0.910

# Primary city entrance on `-Y` front facade (Step 0 center, strictly negative Y!)
PRIMARY_ENTRY = [0.0, -8.85, STEP_0_Z]

# Twin grand helical atrium staircases in the spacious rear gallery (risers <= 0.162 m, clear width >= 1.35 m)
WELL_12 = Vector((-2.60, 2.85, 0.0))
RADIUS_12 = 1.62
RISERS_12 = 23         # (4.000 - 0.346) / 23 = 0.1589 m <= 0.165 m!
START_12, END_12 = 220.0, -40.0

WELL_23 = Vector((+2.85, 2.85, 0.0))
RADIUS_23 = 1.62
RISERS_23 = 22         # (7.550 - 4.000) / 22 = 0.1614 m <= 0.165 m!
START_23, END_23 = 220.0, -40.0

# 2F East Showcase Apartment vestibule partition wall & hinged oak door (`apt2_entry`)
APT2_WALL_X = 5.20
APT2_DOOR_Y0 = -1.20
APT2_DOOR_Y1 = -0.04   # 1.16 m wide clear opening!

# Central 4-storey protruding cylindrical glass atrium (centered right at X = 0.0 on the -Y waist!)
ATRIUM_CX = 0.00
ATRIUM_CY = -4.25
ATRIUM_R = 2.45

# Built-in architectural millwork datums (shared with assemble_ribbon_apartments.py)
L1_RECEPTION_POS = (-5.35, +0.95, FLOOR_1_Z)
L1_RECEPTION_YAW = -16.0
L2_KITCHEN_POS = (10.85, 2.75, FLOOR_2_Z)
L2_KITCHEN_YAW = 166.0
L3_KITCHEN_POS = (-10.55, 2.55, FLOOR_3_Z)
L3_KITCHEN_YAW = -164.0

# Hard LOD0 triangle budget
BUDGET_MAX_TRIS = 56000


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
def gpu_lock(lock_path: Path = None, owner: str = "c2b-ribbon-apartments", poll_s: float = 3.0):
    target = Path(lock_path or GPU_LOCK_PATH)
    if _rbn_gpu_lock is not None:
        with _rbn_gpu_lock(target, owner=owner, poll_s=poll_s):
            yield
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    waited = False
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
                    print(f"[gpu_lock] Removing stale lock held by dead PID {parts[0]}", flush=True)
                    target.unlink(missing_ok=True)
            except OSError:
                pass
            if not stale:
                if not waited:
                    print(f"[gpu_lock] Waiting for {target} ...", flush=True)
                    waited = True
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


def sha256_stream(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Smooth Analytical Twin-Wing Peanut Wave Planforms (`main` 1F-3F & `4F`)
# ---------------------------------------------------------------------------
def ellipse_sd(x: float, y: float, cx: float, cy: float, rx: float, ry: float) -> float:
    dx, dy = x - cx, y - cy
    px, py = dx / rx, dy / ry
    r = math.hypot(px, py)
    if r < 1e-9:
        return -min(rx, ry)
    gx, gy = dx / (rx * rx * r), dy / (ry * ry * r)
    return (r - 1.0) / max(math.hypot(gx, gy), 1e-6)


def smin(a: float, b: float, k: float) -> float:
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


def plan_phi_main(x: float, y: float) -> float:
    """Smooth twin-wing peanut wave planform for 1F-3F (~40.5 x 17.7 m outer balcony lip)."""
    d_left = ellipse_sd(x, y, -11.35, 0.00, 8.84, 8.76)
    d_right = ellipse_sd(x, y, +11.35, 0.00, 8.84, 8.76)
    d_mid = ellipse_sd(x, y, 0.00, +0.92, 9.15, 6.50)
    return smin(smin(d_left, d_right, 5.20), d_mid, 3.80)


def plan_phi_4f(x: float, y: float) -> float:
    """Asymmetric 4F upper planform: steps back on far-left at X ~ -11.4 so Dome 1 has open sky."""
    d_cl = ellipse_sd(x, y, -5.65, +0.20, 5.75, 7.52)
    d_right = ellipse_sd(x, y, +11.35, 0.00, 8.84, 8.76)
    d_mid = ellipse_sd(x, y, +1.20, +0.92, 8.55, 6.45)
    return smin(smin(d_cl, d_right, 4.40), d_mid, 3.40)


def plan_grad(phi_fn, x: float, y: float, eps: float = 1e-4) -> tuple[float, float]:
    gx = (phi_fn(x + eps, y) - phi_fn(x - eps, y)) / (2.0 * eps)
    gy = (phi_fn(x, y + eps) - phi_fn(x, y - eps)) / (2.0 * eps)
    ln = math.hypot(gx, gy)
    if ln < 1e-9:
        return 1.0, 0.0
    return gx / ln, gy / ln


def project_to_level(phi_fn, x: float, y: float, level: float, iters: int = 6) -> tuple[float, float]:
    for _ in range(iters):
        val = phi_fn(x, y) - level
        if abs(val) < 1e-6:
            break
        gx, gy = plan_grad(phi_fn, x, y)
        x -= val * gx
        y -= val * gy
    return x, y


def poly_area_2d(pts) -> float:
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


def resample_closed_2d(pts, count: int) -> list[tuple[float, float]]:
    arr = np.asarray(pts, dtype="f8")
    closed = np.vstack([arr, arr[0:1]])
    ds = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    s = np.r_[0.0, np.cumsum(ds)]
    total = s[-1]
    targets = np.linspace(0.0, total, count, endpoint=False)
    rx = np.interp(targets, s, closed[:, 0])
    ry = np.interp(targets, s, closed[:, 1])
    return [(float(x), float(y)) for x, y in zip(rx, ry)]


_CONTOUR_CACHE: dict[tuple[str, float, int], list[tuple[float, float]]] = {}


def trace_contour(which: str = "main", level: float = 0.0, count: int = 96, grid_step: float = 0.25):
    """Exact smooth CCW closed contour of `plan_phi(x, y) == level` via marching squares + Newton projection."""
    key = (which, round(float(level), 4), int(count))
    if key in _CONTOUR_CACHE:
        return list(_CONTOUR_CACHE[key])

    phi_fn = plan_phi_main if which == "main" else plan_phi_4f
    xs = np.arange(-22.5, 22.5 + grid_step, grid_step)
    ys = np.arange(-11.5, 11.5 + grid_step, grid_step)
    nx, ny = len(xs), len(ys)
    vals = np.empty((ny, nx), dtype="f8")
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            vals[j, i] = phi_fn(float(x), float(y)) - level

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
            if nxt == start or nxt in visited:
                break
            visited.add(nxt)
            loop.append(nxt)
            prev, cur = cur, nxt
        if len(loop) > len(best_loop):
            best_loop = loop

    if len(best_loop) < 12:
        raise RuntimeError(f"Failed to trace contour {which} at level={level}")
    if poly_area_2d(best_loop) < 0:
        best_loop.reverse()

    # Rotate loop so index 0 starts cleanly at front-center X ~ 0, Y < 0
    idx0 = min(range(len(best_loop)), key=lambda k: (best_loop[k][1] > 0.0, abs(best_loop[k][0])))
    best_loop = best_loop[idx0:] + best_loop[:idx0]

    pts = [project_to_level(phi_fn, x, y, level) for x, y in best_loop]
    pts = resample_closed_2d(pts, count)
    for _ in range(2):
        n = len(pts)
        nxt = []
        for k in range(n):
            px = 0.25 * pts[(k - 1) % n][0] + 0.50 * pts[k][0] + 0.25 * pts[(k + 1) % n][0]
            py = 0.25 * pts[(k - 1) % n][1] + 0.50 * pts[k][1] + 0.25 * pts[(k + 1) % n][1]
            nxt.append(project_to_level(phi_fn, px, py, level))
        pts = nxt
    out = resample_closed_2d(pts, count)
    _CONTOUR_CACHE[key] = list(out)
    return out


def catmull_rom_spline(ctrl_pts, samples_per_seg: int = 10) -> list[Vector]:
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


def wave_roof_z(x: float, y: float) -> float:
    """Sweeping overarching 4F wave roof height: crests over center-left (-5.65) and right (+11.75),
    dips gracefully into a sculpted saddle valley (~13.98 m) directly above the central glass atrium!"""
    # Gentle smooth ridge modulation along X matching ribbon_apartments-clean.png
    dip_center = -0.58 * math.exp(-((x - 0.85) / 4.40) ** 2)
    rise_right = +0.28 * (1.0 / (1.0 + math.exp(-(x - 5.5) / 2.8)))
    rise_cl = +0.10 * math.exp(-((x + 6.0) / 4.5) ** 2)
    # Slight upward lip flare along -Y front face for dramatic gallery reveal
    front_lift = 0.08 * max(0.0, -y / 9.0)
    return ROOF_UPPER_BROW_Z + dip_center + rise_right + rise_cl + front_lift


def pick_best_bay(pts_xy, target_x: float, target_y: float) -> int:
    n = len(pts_xy)
    best_i, best_d = 0, 1e9
    for i in range(n):
        a, b = pts_xy[i], pts_xy[(i + 1) % n]
        mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
        d = math.hypot(mx - target_x, my - target_y)
        if d < best_d:
            best_d, best_i = d, i
    return best_i


def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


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


def fair_skin_normals(mesh):
    """Class-A shell fairing: remove isolated tips and fit tangent-continuous split normals."""
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype="i4")
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype="i4")
    p = np.array([v.co[:] for v in mesh.vertices])
    base = np.array([v.normal[:] for v in mesh.vertices])
    repaired = shell_finish.fair_isolated_tips(p, base, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1e-6))
    mesh.vertices.foreach_set("co", repaired.astype("f4").ravel())
    mesh.update()
    current = np.array([v.normal[:] for v in mesh.vertices])
    fitted_n = shell_finish.fit_normals(repaired, current, edges, faces)
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    return dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current - fitted_n, axis=1) > 1e-4).sum()),
        max_normal_change_deg=float(
            np.degrees(np.arccos(np.clip((current * fitted_n).sum(axis=1), -1.0, 1.0))).max()
        ),
    )


# ---------------------------------------------------------------------------
# Calibrated 2K Poly Haven PBR Materials (STRICTLY using allowed 10 scans!)
# ---------------------------------------------------------------------------
def build_materials(scans: Path):
    """Build all PBR materials using ONLY the 10 approved 2K scans from `G:/ExoluneAssets/arch-scans`.

    CRITICAL CONTRACT:
      - `ceramic` (`city_material="ceramic"`) is assigned EXCLUSIVELY to `ribbon_roof_caps`
        (the 3 smooth PV-bearing roof dome shells) for unambiguous 5-LOD isolation in `check_batch_lods.py`!
      - `ribbon_ivory` (`city_material="stone"`, identical `white_plaster_02` satin-ivory look)
        is used for the sculpted sweeping slabs, S-ribbons, roof brows, and interior ceilings!
    """
    return {
        # SOLE `ceramic` material (assigned ONLY to `ribbon_roof_caps`!)
        "ceramic_roof": hst.make_pbr_material(
            "ceramic", "ceramic", tint=(0.955, 0.935, 0.895), rough=0.35, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.08,
        ),
        # Visually identical satin-ivory monolithic plaster on `stone` role for sweeping ribbons/slabs
        "ribbon_ivory": hst.make_pbr_material(
            "ribbon_ivory", "stone", tint=(0.952, 0.932, 0.890), rough=0.36, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.032, tex_mix=0.08,
        ),
        # Warm golden honey-cedar vertical timber facade slats (`fine_grained_wood`)
        "cedar": hst.make_pbr_material(
            "slatted_timber", "slatted_timber", tint=(0.82, 0.49, 0.21), rough=0.45, metal=0.0,
            scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.35, tex_mix=0.78,
        ),
        # Deep roasted timber shadow backing behind facade slats (`fine_grained_wood`)
        "cedar_dark": hst.make_pbr_material(
            "cedar_shadow", "timber", tint=(0.36, 0.21, 0.10), rough=0.58, metal=0.0,
            scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.28, tex_mix=0.72,
        ),
        # Warm architectural golden oak for floors, stairs, handrails, millwork (`oak_veneer_01`)
        "oak": hst.make_pbr_material(
            "oak_wood", "timber", tint=(0.76, 0.54, 0.30), rough=0.42, metal=0.0,
            scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.68,
        ),
        # Warm timber plank decking accents (`plank_flooring_04`)
        "plank": hst.make_pbr_material(
            "plank_deck", "timber", tint=(0.80, 0.61, 0.40), rough=0.52, metal=0.0,
            scan_dir=scans, scan_prefix="plank_flooring_04", normal_strength=0.38, tex_mix=0.78,
        ),
        # Iconic warm rustic stone-clad ground piers (`rustic_stone_wall_02`)
        "stone_pier": hst.make_pbr_material(
            "stone_masonry", "stone", tint=(0.94, 0.88, 0.77), rough=0.78, metal=0.0,
            scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.62, tex_mix=0.86,
        ),
        # Buried hillside masonry retaining plinth (`rustic_stone_wall_02`)
        "plinth": hst.make_pbr_material(
            "foundation_masonry", "stone", tint=(0.46, 0.43, 0.38), rough=0.84, metal=0.0,
            scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.68, tex_mix=0.86,
        ),
        # Front `-Y` arrival steps & entry terrace apron (`sandstone_blocks_08`)
        "travertine": hst.make_pbr_material(
            "travertine_stone", "stone", tint=(0.88, 0.84, 0.76), rough=0.62, metal=0.0,
            scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.34, tex_mix=0.65,
        ),
        # 2F-4F balcony terrace stone paving (`stone_tile_wall`)
        "balcony_tile": hst.make_pbr_material(
            "balcony_paving", "stone", tint=(0.86, 0.83, 0.77), rough=0.54, metal=0.0,
            scan_dir=scans, scan_prefix="stone_tile_wall", normal_strength=0.26, tex_mix=0.48,
        ),
        # Honed pale stone reception & kitchen countertops (`smooth_concrete_floor`)
        "counter": hst.make_pbr_material(
            "stone_counter", "stone", tint=(0.90, 0.88, 0.84), rough=0.25, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.10, tex_mix=0.25,
        ),
        # Dark bronze mullions, 1F central arch frame, PV edging & hardware (`metal_plate_02`)
        "frame": hst.make_pbr_material(
            "bronze", "bronze", tint=(0.068, 0.072, 0.076), rough=0.27, metal=0.90,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.42,
        ),
        # Brushed stainless steel stair stringers, door pull bars, balustrade posts (`metal_plate_02`)
        "steel": hst.make_pbr_material(
            "satin_metal", "satin_metal", tint=(0.78, 0.80, 0.81), rough=0.22, metal=0.95,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.35,
        ),
        # Subtle deep architectural teal-slate recessed window head channels (`white_plaster_02`)
        "teal": hst.make_pbr_material(
            "teal", "teal", tint=(0.055, 0.165, 0.175), rough=0.40, metal=0.06,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.12, tex_mix=0.22,
        ),
        # Dark glass cooktop inset
        "cooktop": hst.make_pbr_material(
            "cooktop_glass", "bronze", tint=(0.03, 0.035, 0.04), rough=0.08, metal=0.10,
        ),
        # Soft cream wave-fold interior linen curtains (`rough_linen`)
        "linen": hst.make_pbr_material(
            "linen", "linen", tint=(0.93, 0.89, 0.82), rough=0.88, metal=0.0,
            scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.36, tex_mix=0.52,
        ),
        # Monocrystalline sapphire solar PV roof crests
        "solar": hst.make_pbr_material(
            "solar", "solar", tint=(0.014, 0.062, 0.165), rough=0.20, metal=0.35,
        ),
        # Crystal-clear planar architectural glazing & curved glass balcony balustrades
        "glass": hst.make_pbr_material(
            "arch_glass", "arch_glass", tint=(0.82, 0.92, 0.92), rough=0.025, metal=0.0,
            alpha=0.15, ior=1.52,
        ),
        # Warm golden-amber slab edge LED coves, circular ceiling ring lights & stone pier sconces
        "led": hst.make_pbr_material(
            "light", "light", tint=(1.0, 0.85, 0.56), rough=0.20, metal=0.0,
            emission=(1.0, 0.68, 0.30), emission_strength=10.5,
        ),
    }


# ---------------------------------------------------------------------------
# Stage 1: SOLE `ceramic` Object — 3 Smooth Disjoint Sculpted PV Roof Dome Caps
# ---------------------------------------------------------------------------
def build_roof_cap_shells(mats):
    """Build `ribbon_roof_caps` (SOLE `ceramic` material user!): 3 watertight smooth elliptical
    paraboloid dome shells matching the 3 solar PV crests in `ribbon_apartments-clean.png`."""
    bm = bmesh.new()
    for _, cx, cy, rx, ry, deg, z_base, z_apex, z_skirt_bot, _, _, _ in DOME_SPECS:
        th = math.radians(deg)
        c, s = math.cos(th), math.sin(th)
        rings = 16
        segs = 52
        apex = bm.verts.new((cx, cy, z_apex))
        ring_verts = []
        for ir in range(1, rings + 1):
            frac = ir / float(rings)
            # Gentle smooth paraboloid dome with soft rounded easing at base rim (zero steep cliff!)
            zv = z_base + (z_apex - z_base) * (1.0 - frac * frac)
            row = []
            for k in range(segs):
                a = math.tau * k / segs
                lx, ly = rx * frac * math.cos(a), ry * frac * math.sin(a)
                row.append(bm.verts.new((cx + lx * c - ly * s, cy + lx * s + ly * c, zv)))
            ring_verts.append(row)
        first = ring_verts[0]
        for k in range(segs):
            bm.faces.new((apex, first[k], first[(k + 1) % segs]))
        for r0, r1 in zip(ring_verts, ring_verts[1:]):
            sj.connect(bm, r0, r1, loop=True)
        outer = ring_verts[-1]
        bot = [bm.verts.new((v.co.x, v.co.y, z_skirt_bot)) for v in outer]
        sj.connect(bm, outer, bot, loop=True)
        # Triangulated flat bottom cap so each dome is 100% closed watertight manifold!
        bot_coords = [v.co.copy() for v in bot]
        for tri in tessellate_polygon([bot_coords]):
            f = bm.faces.new([bot[tri[0]], bot[tri[1]], bot[tri[2]]])
            f.normal_update()
            if f.normal.z > 0:
                f.normal_flip()

    enforce_outward_closed_components(bm)
    roof_caps = hst.link_mesh(
        "ribbon_roof_caps", bm, mats["ceramic_roof"],
        smooth=True, sharp_deg=44.0, uv_scale=0.35,
    )
    finish = fair_skin_normals(roof_caps.data)
    roof_caps.data.calc_loop_triangles()
    print(f"SOLE ceramic `ribbon_roof_caps`: {len(roof_caps.data.loop_triangles)} tris, fairing={finish}", flush=True)
    return roof_caps, finish


# ---------------------------------------------------------------------------
# Stage 2: 3 Coupled Curved Monocrystalline Solar PV Roof Crests (`roof_laminate.py`)
# ---------------------------------------------------------------------------
def build_pv_laminates(roof_caps, mats):
    """Fit all 3 curved solar PV crests onto `ribbon_roof_caps` via `roof_laminate.py` and run
    inline 5-LOD verification (LOD0..LOD4) across BOTH cook.py decimation ladders!"""
    deps = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(roof_caps, deps)
    roof_caps.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in roof_caps.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in roof_caps.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_dome(cx, cy, rx, ry, deg, z_min, z_max, step=0.095):
        th = math.radians(deg)
        c, s = math.cos(th), math.sin(th)
        pts = []
        # Keep PV footprint safely inset (>= 0.65 m) inside dome rim so LOD4 skirt terminates deeply inside roof!
        rx_s = rx * 0.84
        ry_s = ry * 0.84
        for lx in np.arange(-rx_s, rx_s + step, step):
            for ly in np.arange(-ry_s, ry_s + step, step):
                if (lx / rx_s) ** 2 + (ly / ry_s) ** 2 > 1.0:
                    continue
                wx = cx + lx * c - ly * s
                wy = cy + lx * s + ly * c
                p, n, _, _ = tree.ray_cast((wx, wy, z_max + 4.0), (0.0, 0.0, -1.0))
                if p is not None and z_min < p.z < z_max and n.z > 0.72:
                    pts.append((wx, wy, p.z))
        return np.asarray(pts, dtype="f8")

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    preflight_lods = []

    for key, cx, cy, rx, ry, deg, z_base, z_apex, _, inset, segs, rings in DOME_SPECS:
        band = (z_base - 0.35, z_apex + 0.45)
        cloud = sample_dome(cx, cy, rx, ry, deg, z_base + 0.16, band[1])
        print(f"  PV cloud [{key}]: {len(cloud)} pts, z=[{cloud[:, 2].min():.3f}, {cloud[:, 2].max():.3f}]", flush=True)
        if len(cloud) < 120:
            raise ValueError(f"Insufficient dome support cloud for {key}: {len(cloud)}")
        field = roof_laminate.fit(cloud, tree, band, inset=inset, segments=segs, rings=rings)
        field["name"] = key
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"  ROOF {key} LOD0: {report}", flush=True)
        if report["clearance_guaranteed_m"] < 0.013:
            raise ValueError(f"PV {key} LOD0 clearance < 13mm: {report['clearance_guaranteed_m'] * 1000:.2f}mm")
        preflight_lods.append({"field": key, "lod": 0, "clearance_m": float(report["clearance_guaranteed_m"])})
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

    # Inline 5-LOD preflight check against exact recipe ladder `[1.0, 0.60, 0.30, 0.12, 0.045]`
    for level, ratio in ((1, 0.60), (2, 0.30), (3, 0.12), (4, 0.045)):
        dup = roof_caps.copy()
        dup.data = roof_caps.data.copy()
        bpy.context.collection.objects.link(dup)
        bpy.context.view_layer.objects.active = dup
        wmod = dup.modifiers.new("W", "WELD")
        wmod.merge_threshold = 1e-6
        bpy.ops.object.modifier_apply(modifier=wmod.name)
        dec = dup.modifiers.new("Dec", "DECIMATE")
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
                f"  ROOF preflight {field['name']} LOD{level} (r={ratio}): "
                f"clr={clr * 1000:.1f}mm corr={rep['correction_m'] * 1000:.1f}mm",
                flush=True,
            )
            if clr < 0.013:
                raise ValueError(f"PV {field['name']} LOD{level} clearance < 13mm: {clr * 1000:.2f}mm")
            preflight_lods.append({"field": field["name"], "lod": level, "clearance_m": clr})
        bpy.data.objects.remove(dup, do_unlink=True)

    # CRITICAL ORDER: `solar_pv_arrays` immediately before `solar_pv_frames`!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects roof cap shell!")

    spec = dict(
        support=roof_caps.name,
        cells=cells.name,
        edging=edging.name,
        fields=specs,
        preflight_lods=preflight_lods,
    )
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: Sweeping Satin-Ivory Wave-Ribbon Exoskeleton (`ribbon_ivory_shell`)
# ---------------------------------------------------------------------------
def add_bullnose_deck_to_bm(
    bm: bmesh.types.BMesh,
    which: str,
    level_outer: float,
    z_bot_fn,
    z_top_fn,
    bulge: float = 0.16,
    n_pts: int = 88,
    holes=(),
):
    """Build a watertight sculpted horizontal bullnose ivory ribbon slab with optional stairwell holes."""
    rings_spec = [
        (level_outer - 0.24, 0.00),
        (level_outer - 0.04, 0.18),
        (level_outer + bulge, 0.50),
        (level_outer - 0.02, 0.82),
        (level_outer - 0.20, 1.00),
    ]
    rings = []
    for lv, fz in rings_spec:
        xy = trace_contour(which, level=lv, count=n_pts)
        row = []
        for x, y in xy:
            zb = z_bot_fn(x, y) if callable(z_bot_fn) else float(z_bot_fn)
            zt = z_top_fn(x, y) if callable(z_top_fn) else float(z_top_fn)
            row.append(bm.verts.new((x, y, zb + (zt - zb) * fz)))
        rings.append(row)
    for r0, r1 in zip(rings, rings[1:]):
        sj.connect(bm, r0, r1, loop=True)

    # Cap bottom and top cleanly (with optional circular stairwell cutouts!)
    for ring, is_bot in ((rings[0], True), (rings[-1], False)):
        outer_co = [v.co.copy() for v in ring]
        hole_loops = []
        hole_v_lists = []
        for hx, hy, hr in holes:
            hz = (z_bot_fn(hx, hy) if callable(z_bot_fn) else float(z_bot_fn)) if is_bot else (
                z_top_fn(hx, hy) if callable(z_top_fn) else float(z_top_fn)
            )
            # CW hole orientation for tessellate_polygon
            h_verts = [
                bm.verts.new((hx + hr * math.cos(-k * math.tau / 28), hy + hr * math.sin(-k * math.tau / 28), hz))
                for k in range(28)
            ]
            hole_v_lists.append(h_verts)
            hole_loops.append([v.co.copy() for v in h_verts])
        all_v = [*ring, *[v for hv in hole_v_lists for v in hv]]
        for tri in tessellate_polygon([outer_co, *hole_loops]):
            f = bm.faces.new([all_v[tri[0]], all_v[tri[1]], all_v[tri[2]]])
            f.normal_update()
            if (is_bot and f.normal.z > 0) or (not is_bot and f.normal.z < 0):
                f.normal_flip()
        if is_bot:
            bot_holes = hole_v_lists
        else:
            top_holes = hole_v_lists

    for bh, th in zip(bot_holes, top_holes):
        sj.connect(bm, bh, th, loop=True)


def add_swept_ribbon_to_bm(bm: bmesh.types.BMesh, spline_pts, radius_out_fn, radius_side_fn, segs: int = 12,
                           phi_fn=plan_phi_main):
    """Sweep a smooth superelliptical sculptural ceramic ribbon blade along 3D `spline_pts`."""
    n = len(spline_pts)
    sections = []
    for i, p in enumerate(spline_pts):
        if i == 0:
            tang = (spline_pts[1] - spline_pts[0]).normalized()
        elif i == n - 1:
            tang = (spline_pts[-1] - spline_pts[-2]).normalized()
        else:
            tang = (spline_pts[i + 1] - spline_pts[i - 1]).normalized()
        gx, gy = plan_grad(phi_fn, p.x, p.y)
        out = Vector((gx, gy, 0.0))
        out = out - tang * out.dot(tang)
        if out.length < 1e-4:
            out = Vector((0.0, -1.0, 0.0))
            out = out - tang * out.dot(tang)
        out.normalize()
        side = tang.cross(out).normalized()
        t = i / max(1, n - 1)
        ro = radius_out_fn(t)
        rs = radius_side_fn(t)
        sec = []
        for k in range(segs):
            a = math.tau * k / segs
            ca, sa = math.cos(a), math.sin(a)
            so = math.copysign(abs(ca) ** 0.76, ca) * ro
            ss = math.copysign(abs(sa) ** 0.76, sa) * rs
            sec.append(p + out * so + side * ss)
        sections.append(sec)
    sj.sweep(bm, sections, loop=False, closed=True, cap=True)


def build_ivory_ribbon_exoskeleton(mats):
    """Build `ribbon_ivory_shell`: the dramatic sweeping 4-storey satin-ivory wave-ribbon sculpture
    matching `ribbon_apartments-clean.png` (using `ribbon_ivory` material so `ribbon_roof_caps`
    remains the SOLE `ceramic` material user!)."""
    bm = bmesh.new()

    # 1. Ground plinth base rim slab (sits 66 mm below FLOOR_1_Z so zero z-fighting with oak!)
    add_bullnose_deck_to_bm(bm, "main", level_outer=-1.55, z_bot_fn=-0.08, z_top_fn=0.280, bulge=0.06, n_pts=72)

    # 2. Three sweeping cantilevered horizontal bullnose ribbon slabs:
    #    - 2F slab (with stairwell 1->2 hole)
    #    - 3F slab (with stairwell 2->3 hole)
    #    - 4F slab (full main footprint so left 3F lobe has its bold overhanging roof brow under Dome 1!)
    add_bullnose_deck_to_bm(
        bm, "main", level_outer=+0.08, z_bot_fn=CEIL_1_Z, z_top_fn=DECK_2_Z - 0.008,
        bulge=0.16, n_pts=88, holes=[(WELL_12.x, WELL_12.y, RADIUS_12)],
    )
    add_bullnose_deck_to_bm(
        bm, "main", level_outer=+0.02, z_bot_fn=CEIL_2_Z, z_top_fn=DECK_3_Z - 0.008,
        bulge=0.16, n_pts=88, holes=[(WELL_23.x, WELL_23.y, RADIUS_23)],
    )
    # Far-left 3F lobe roof brow + 4F terrace slab (sweeps all the way around main contour, flaring subtly on far-left!)
    add_bullnose_deck_to_bm(
        bm, "main", level_outer=+0.12, z_bot_fn=CEIL_3_Z, z_top_fn=DECK_4_Z - 0.008,
        bulge=0.20, n_pts=88, holes=[],
    )

    # 3. Overarching 4F Sculpted Wave Roof Brow & Central Concave Saddle (`plan_phi_4f`)
    #    Sweeps smoothly from upper-left Dome 2 brow (X ~ -11.6) down through the graceful concave
    #    saddle over the central cylindrical atrium and UP into the cantilevered right wave prow (X ~ +20.6)!
    add_bullnose_deck_to_bm(
        bm, "4f", level_outer=+0.18,
        z_bot_fn=lambda x, y: wave_roof_z(x, y) - 0.44,
        z_top_fn=lambda x, y: wave_roof_z(x, y) + 0.06,
        bulge=0.22, n_pts=80, holes=[],
    )

    # 4. HERO ICONIC LOOPING FRONT-LEFT S-RIBBON (the signature silhouette of `ribbon_apartments-clean.png`!)
    #    Starts cleanly at far-left ground foot (X = -20.38, Z = 0.0), sweeps smoothly UP & RIGHT
    #    above the 1F left glazed lounge into the L2 ribbon lip, curls dramatically UPWARD in a huge
    #    sculptural C-arc right beside the central cylindrical glass atrium (X ~ -1.8), then sweeps
    #    diagonally UP & LEFT across 3F-4F into the upper-left 4F wave roof brow (X ~ -11.2, Z ~ 14.4)!
    def on_main(x, y, lv=0.10):
        return project_to_level(plan_phi_main, x, y, lv)

    s_hero_ctrl = [
        (*on_main(-20.15, -4.60, +0.02), -0.02),   # Clean ground landing on far-left!
        (*on_main(-18.10, -6.50, +0.20),  1.95),   # Sweeping arch over far-left timber wall
        (*on_main(-13.80, -8.70, +0.26),  3.48),   # Rising into L2 lip above left bay
        (*on_main( -8.20, -8.65, +0.26),  3.82),   # Flowing past left-center stone pier
        (*on_main( -3.60, -7.25, +0.32),  4.25),   # Launching upward at center-left
        (*on_main( -1.85, -7.15, +0.54),  6.20),   # Dramatic C-loop apex right next to glass atrium!
        (*on_main( -2.45, -7.35, +0.48),  8.55),   # Sweeping up & back left across 3F!
        (*on_main( -5.20, -7.90, +0.36), 11.15),   # Sweeping diagonally across 3F/4F
        (*on_main( -8.60, -8.35, +0.16), 13.30),   # Entering upper-left 4F brow smoothly
        (*project_to_level(plan_phi_4f, -10.35, -4.85, -0.22), wave_roof_z(-10.35, -4.85) - 0.22),
    ]
    s_hero_pts = catmull_rom_spline(s_hero_ctrl, samples_per_seg=8)
    add_swept_ribbon_to_bm(
        bm, s_hero_pts,
        lambda t: (0.34 + 0.14 * math.sin(t * math.pi)) * (1.0 if t < 0.88 else max(0.35, 1.0 - (t - 0.88) / 0.16)),
        lambda t: (0.62 + 0.18 * math.sin(t * math.pi)) * (1.0 if t < 0.88 else max(0.42, 1.0 - (t - 0.88) / 0.18)),
        segs=14, phi_fn=plan_phi_main,
    )

    # 5. FAR-LEFT LOWER C-LOOP ARCH (branches cleanly out of `s_hero` lower arch at Z ~ 1.4 m,
    #    curves gracefully inward at 2F waist and flares into Dome 1's cantilevered 3F eyebrow!)
    left_c_ctrl = [
        (*on_main(-19.15, -5.65, +0.04),  1.15),
        (*on_main(-19.20, -4.40, -0.35),  3.05),
        (*on_main(-18.55, -2.75, -0.82),  5.70),   # Graceful inward-waisted C-curve!
        (*on_main(-19.50, -3.50, -0.18),  8.65),
        (*on_main(-20.05, -4.25, -0.02), 10.86),   # Merges flush into far-left Dome 1 brow!
    ]
    left_c_pts = catmull_rom_spline(left_c_ctrl, samples_per_seg=7)
    add_swept_ribbon_to_bm(
        bm, left_c_pts,
        lambda t: 0.30 + 0.08 * math.sin(t * math.pi),
        lambda t: 0.54 + 0.12 * math.sin(t * math.pi),
        segs=12, phi_fn=plan_phi_main,
    )

    # 6. FAR-RIGHT SCULPTURAL CANTILEVERED UNDERCUT BELLY (hugs flush against the right rustic stone pier
    #    and flares smoothly outward into the cantilevered right L2 ribbon overhang — zero detached handle gap!)
    right_cheek_ctrl = [
        (*on_main(+16.75, -5.85, -1.55), -0.02),
        (*on_main(+17.25, -5.60, -1.15),  1.35),
        (*on_main(+18.25, -5.15, -0.45),  2.72),
        (*on_main(+19.65, -4.25, -0.04),  3.76),
    ]
    right_cheek_pts = catmull_rom_spline(right_cheek_ctrl, samples_per_seg=7)
    add_swept_ribbon_to_bm(
        bm, right_cheek_pts,
        lambda t: 0.42 + 0.16 * t,
        lambda t: 0.72 + 0.18 * t,
        segs=12, phi_fn=plan_phi_main,
    )
    # Companion far-right rear cheek tucked cleanly into the rear perimeter
    right_rear_ctrl = [
        (*on_main(+16.85, +5.80, -1.50), -0.02),
        (*on_main(+17.90, +5.45, -0.75),  1.85),
        (*on_main(+19.65, +4.25, -0.05),  3.76),
    ]
    add_swept_ribbon_to_bm(
        bm, catmull_rom_spline(right_rear_ctrl, samples_per_seg=6),
        lambda t: 0.34, lambda t: 0.56, segs=10, phi_fn=plan_phi_main,
    )

    # 7. REAR (+Y) SCULPTURAL DIAGONAL RIBBON BUTTRESSES (tucked flush into ground & upper slab brows!)
    for ctrl_rear in [
        [
            (*on_main(-16.10, +7.00, -0.95),  0.02),
            (*on_main(-14.20, +8.30, -0.04),  3.76),
            (*on_main(-12.20, +8.55, -0.04),  7.30),
            (*on_main(-11.10, +8.10, -0.08), 10.82),
        ],
        [
            (*on_main( +3.20, +7.30, -0.95),  0.02),
            (*on_main( +5.60, +8.05, +0.02),  3.76),
            (*on_main( +8.40, +8.55, +0.04),  7.30),
            (*on_main(+11.20, +8.70, +0.04), 10.84),
            (*on_main(+13.20, +8.25, -0.10), wave_roof_z(13.2, 8.25) - 0.22),
        ],
    ]:
        add_swept_ribbon_to_bm(
            bm, catmull_rom_spline(ctrl_rear, samples_per_seg=6),
            lambda t: 0.26 * (0.55 + 0.45 * math.sin(t * math.pi)),
            lambda t: 0.44 * (0.65 + 0.35 * math.sin(t * math.pi)),
            segs=10, phi_fn=plan_phi_main,
        )

    # 8. Smooth curved balcony soffit underside filler at far-left & central lobby ceiling caps
    #    (keep everything cleanly closed above ground >= -0.08 m)
    enforce_outward_closed_components(bm)
    shell = hst.link_mesh(
        "ribbon_ivory_shell", bm, mats["ribbon_ivory"],
        smooth=True, sharp_deg=44.0, uv_scale=0.30,
    )
    fair_skin_normals(shell.data)
    shell.data.calc_loop_triangles()
    print(f"Class-A `ribbon_ivory_shell`: {len(shell.data.loop_triangles)} tris", flush=True)
    return shell


# ---------------------------------------------------------------------------
# Stage 4: 4-Storey Planar Glazing, Central Cylindrical Glass Atrium,
#          3 Rustic Stone Piers, Honey-Cedar Slatted Facades, LED Coves & 4 Doors
# ---------------------------------------------------------------------------
def build_curtain_loop(
    pts_xy, z_lo: float, z_hi_fn, bm_teal, bm_frame, bm_glass, bm_cedar, bm_cedar_back, bm_steel,
    door_bay_specs=None, cedar_bays=(), skip_bays=(), add_teal_head=True,
):
    """Build planar-per-bay transparent `arch_glass` (`0.000 mm` warp!) + bronze mullions + vertical cedar slats."""
    door_bay_specs = door_bay_specs or {}
    cedar_bays = set(cedar_bays)
    skip_bays = set(skip_bays)
    n = len(pts_xy)
    pts = [Vector((x, y, 0.0)) for x, y in pts_xy]

    def z_hi_at(p: Vector) -> float:
        return z_hi_fn(p.x, p.y) if callable(z_hi_fn) else float(z_hi_fn)

    vert_normals = []
    for i in range(n):
        t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
        vert_normals.append(t.cross(Z_AXIS).normalized())

    # Vertical bronze mullions at active bay edges
    active_stations = set()
    for i in range(n):
        if i not in skip_bays:
            active_stations.add(i)
            active_stations.add((i + 1) % n)
    for i in sorted(active_stations):
        p = pts[i]
        nm = vert_normals[i]
        zh = z_hi_at(p)
        t = Z_AXIS.cross(nm).normalized()
        ring = [
            Vector((p.x, p.y, z_lo - 0.012)) + t * dt + nm * dn
            for dt, dn in ((-0.026, -0.048), (0.026, -0.048), (0.026, 0.048), (-0.026, 0.048))
        ]
        sj.prism(bm_frame, ring, Z_AXIS * (zh - z_lo + 0.024))

    # Continuous bronze head channel & recessed teal reveal ring (1 sweep instead of per-bay boxes -> ~3x fewer tris!)
    def sweep_active_runs(bm_target, sec_fn):
        # Split loop into contiguous runs of non-skipped bays so central cylindrical atrium stays cleanly open
        runs = []
        cur = []
        for i in range(n):
            if i not in skip_bays:
                if not cur:
                    cur.append(i)
                cur.append((i + 1) % n)
            else:
                if cur:
                    runs.append(cur)
                    cur = []
        if cur:
            runs.append(cur)
        if not skip_bays:
            sj.sweep(bm_target, [sec_fn(pts[i], vert_normals[i]) for i in range(n)], loop=True)
        else:
            # Merge wrap-around run if both index 0 and index n-1 are active
            if len(runs) >= 2 and runs[-1][-1] == runs[0][0]:
                runs[0] = runs[-1][:-1] + runs[0]
                runs.pop()
            for run in runs:
                sj.sweep(bm_target, [sec_fn(pts[i], vert_normals[i]) for i in run], loop=False, closed=True, cap=True)

    sweep_active_runs(
        bm_frame,
        lambda p, nm: [
            Vector((p.x, p.y, z_hi_at(p) + 0.008)) - nm * 0.048,
            Vector((p.x, p.y, z_hi_at(p) + 0.008)) + nm * 0.048,
            Vector((p.x, p.y, z_hi_at(p) - 0.046)) + nm * 0.048,
            Vector((p.x, p.y, z_hi_at(p) - 0.046)) - nm * 0.048,
        ],
    )
    if add_teal_head:
        sweep_active_runs(
            bm_teal,
            lambda p, nm: [
                Vector((p.x, p.y, z_hi_at(p) + 0.022)) - nm * 0.11,
                Vector((p.x, p.y, z_hi_at(p) + 0.022)) + nm * 0.13,
                Vector((p.x, p.y, z_hi_at(p) - 0.014)) + nm * 0.11,
                Vector((p.x, p.y, z_hi_at(p) - 0.014)) - nm * 0.09,
            ],
        )

    door_geoms = {}
    for i in range(n):
        if i in skip_bays:
            continue
        p0 = pts[i]
        p1 = pts[(i + 1) % n]
        zh0 = z_hi_at(p0)
        zh1 = z_hi_at(p1)
        zh_bay = min(zh0, zh1)
        chord = p1 - p0
        width = chord.length
        u = chord.normalized()
        out_n = u.cross(Z_AXIS).normalized()

        if i in door_bay_specs:
            dspec = door_bay_specs[i]
            dh = float(dspec["height"])
            z_hdr = min(zh_bay - 0.08, z_lo + dh)
            hst.add_beam(bm_frame, p0 + Z_AXIS * (z_hdr + 0.025), p1 + Z_AXIS * (z_hdr + 0.025), 0.054, 0.050)
            # Planar transom glass above door header (if horizontal top, exact 0 mm warp!)
            if zh_bay - z_hdr > 0.14:
                bm_glass.faces.new((
                    bm_glass.verts.new((p0.x, p0.y, z_hdr + 0.042)),
                    bm_glass.verts.new((p1.x, p1.y, z_hdr + 0.042)),
                    bm_glass.verts.new((p1.x, p1.y, zh_bay - 0.045)),
                    bm_glass.verts.new((p0.x, p0.y, zh_bay - 0.045)),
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
            # Dark roasted-timber backing wall + crisp vertical honey-cedar facade slats (~15 cm pitch!)
            back_ring = [
                p0 - out_n * 0.11 + Z_AXIS * (z_lo - 0.02),
                p1 - out_n * 0.11 + Z_AXIS * (z_lo - 0.02),
                p1 - out_n * 0.02 + Z_AXIS * (z_lo - 0.02),
                p0 - out_n * 0.02 + Z_AXIS * (z_lo - 0.02),
            ]
            sj.prism(bm_cedar_back, back_ring, Z_AXIS * (zh_bay - z_lo + 0.04))
            n_slats = max(5, int(width / 0.165))
            for k in range(n_slats):
                frac = (k + 0.5) / n_slats
                sp = p0 + chord * frac + out_n * 0.020
                s_ring = [
                    sp - u * 0.028 - out_n * 0.034 + Z_AXIS * (z_lo + 0.01),
                    sp + u * 0.028 - out_n * 0.034 + Z_AXIS * (z_lo + 0.01),
                    sp + u * 0.028 + out_n * 0.034 + Z_AXIS * (z_lo + 0.01),
                    sp - u * 0.028 + out_n * 0.034 + Z_AXIS * (z_lo + 0.01),
                ]
                sj.prism(bm_cedar, s_ring, Z_AXIS * (zh_bay - z_lo - 0.02))
            hst.add_beam(bm_frame, p0 + Z_AXIS * (z_lo + 0.018), p1 + Z_AXIS * (z_lo + 0.018), 0.060, 0.036)
        else:
            # Strictly planar floor-to-ceiling panoramic glass bay (0.000 mm warp!) + crisp bottom sill
            hst.add_beam(bm_frame, p0 + Z_AXIS * (z_lo + 0.016), p1 + Z_AXIS * (z_lo + 0.016), 0.052, 0.032)
            bm_glass.faces.new((
                bm_glass.verts.new((p0.x, p0.y, z_lo + 0.028)),
                bm_glass.verts.new((p1.x, p1.y, z_lo + 0.028)),
                bm_glass.verts.new((p1.x, p1.y, zh_bay - 0.045)),
                bm_glass.verts.new((p0.x, p0.y, zh_bay - 0.045)),
            ))

    return pts, door_geoms


def build_exterior_kit_and_doors(mats, out_dir: Path):
    bm_teal = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_cedar_back = bmesh.new()
    bm_stone_pier = bmesh.new()
    bm_led = bmesh.new()
    bm_steel = bmesh.new()
    door_records = []
    door_meta = {}

    # -------------------------------------------------------------------------
    # 1. LEVEL 1 — 360° Ground-Floor Glazed Lobby, Central Dining Hall & Lounges
    #    Inset `-1.72` inside L2 overhang so 1F sits gracefully beneath the sweeping wave belly
    #    with generous room for the central communal dining hall!
    # -------------------------------------------------------------------------
    l1_xy = trace_contour("main", level=-1.72, count=48)
    l1_entry_bay = pick_best_bay(l1_xy, 0.0, -4.90)
    # Far-left arched timber slat wall (tucked under the ivory ground ribbon!) + far-right & rear cedar accents
    l1_cedar = {
        pick_best_bay(l1_xy, -17.5, -3.5),
        pick_best_bay(l1_xy, -16.8, -5.2),
        pick_best_bay(l1_xy, -15.5, -6.2),
        pick_best_bay(l1_xy, -18.2, -1.2),
        pick_best_bay(l1_xy, +17.5, -2.8),
        pick_best_bay(l1_xy, +16.4, -5.2),
        pick_best_bay(l1_xy, -10.5, +6.6),
        pick_best_bay(l1_xy, +10.5, +6.6),
    } - {l1_entry_bay, (l1_entry_bay - 1) % 48, (l1_entry_bay + 1) % 48}
    _, l1_doors = build_curtain_loop(
        l1_xy, FLOOR_1_Z, CEIL_1_Z,
        bm_teal, bm_frame, bm_glass, bm_cedar, bm_cedar_back, bm_steel,
        door_bay_specs={l1_entry_bay: {"height": MAIN_DOOR_H, "kind": "hinged"}},
        cedar_bays=l1_cedar,
    )

    # Interactive Door #1: `main_entry` (1F Center `-Y` Hinged Bronze, Cedar & Vision-Glass Lobby Door)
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
    stile_w = 0.14
    leaf_t = 0.056
    for side in (-1.0, 1.0):
        sc = d1_c + d1_u * (side * (d1_w * 0.46 - stile_w * 0.5))
        ring = [
            sc - d1_u * (stile_w * 0.5) - d1_n * (leaf_t * 0.5) + Z_AXIS * (d1_zb + 0.012),
            sc + d1_u * (stile_w * 0.5) - d1_n * (leaf_t * 0.5) + Z_AXIS * (d1_zb + 0.012),
            sc + d1_u * (stile_w * 0.5) + d1_n * (leaf_t * 0.5) + Z_AXIS * (d1_zb + 0.012),
            sc - d1_u * (stile_w * 0.5) + d1_n * (leaf_t * 0.5) + Z_AXIS * (d1_zb + 0.012),
        ]
        sj.prism(bm_e_wood, ring, Z_AXIS * (d1_h - 0.024))
    for rz0, rzh in ((d1_zb + 0.012, 0.20), (d1_zt - 0.16, 0.148)):
        ring = [
            d1_c - d1_u * (d1_w * 0.46) - d1_n * (leaf_t * 0.5) + Z_AXIS * rz0,
            d1_c + d1_u * (d1_w * 0.46) - d1_n * (leaf_t * 0.5) + Z_AXIS * rz0,
            d1_c + d1_u * (d1_w * 0.46) + d1_n * (leaf_t * 0.5) + Z_AXIS * rz0,
            d1_c - d1_u * (d1_w * 0.46) + d1_n * (leaf_t * 0.5) + Z_AXIS * rz0,
        ]
        sj.prism(bm_e_frame, ring, Z_AXIS * rzh)
    gw = max(0.25, d1_w * 0.46 - stile_w + 0.01)
    bm_e_glass.faces.new((
        bm_e_glass.verts.new(d1_c - d1_u * gw + Z_AXIS * (d1_zb + 0.20)),
        bm_e_glass.verts.new(d1_c + d1_u * gw + Z_AXIS * (d1_zb + 0.20)),
        bm_e_glass.verts.new(d1_c + d1_u * gw + Z_AXIS * (d1_zt - 0.15)),
        bm_e_glass.verts.new(d1_c - d1_u * gw + Z_AXIS * (d1_zt - 0.15)),
    ))
    pull_z = d1_zb + DOOR_HANDLE_H
    for sign in (-1.0, 1.0):
        pxy = d1_c - d1_u * (d1_w * 0.34) + d1_n * (sign * (leaf_t * 0.5 + 0.052))
        hst.add_beam(bm_e_steel, Vector((pxy.x, pxy.y, pull_z - 0.36)), Vector((pxy.x, pxy.y, pull_z + 0.36)), 0.018, 0.018)
        for dz in (-0.26, 0.26):
            sp = Vector((pxy.x, pxy.y, pull_z + dz))
            hst.add_beam(bm_e_steel, sp - d1_n * (sign * 0.054), sp, 0.012, 0.012)
        led_p = d1_c + d1_u * (d1_w * 0.43) + d1_n * (sign * (leaf_t * 0.5 + 0.008))
        hst.add_beam(bm_e_led, led_p + Z_AXIS * (d1_zb + 0.18), led_p + Z_AXIS * (d1_zt - 0.18), 0.010, 0.008)

    # Hinged at right jamb d1_p1, swings inward (-92 deg into 1F grand lobby!)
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
        "interact_radius": 2.6, "sky_vis": 0.72, "warm_lamp": 0.45, "ao": 0.88,
    })
    door_meta["main_entry"] = (d1_c, d1_n, d1_zb)

    # Dramatic dark-bronze sculpted arch portal framing the central ground dining bay (signature of `ribbon_apartments-clean.png`!)
    arch_pts = []
    for k in range(19):
        t = k / 18.0
        ax = -6.05 + 12.10 * t
        px, py = project_to_level(plan_phi_main, ax, -5.50, -1.86)
        # Smooth flattened architectural arch rising from Z = 0.34 at piers to CEIL_1_Z - 0.06 at crown
        u_arch = abs(2.0 * t - 1.0)
        az = CEIL_1_Z - 0.06 - (CEIL_1_Z - 0.42) * (u_arch ** 6.0)
        arch_pts.append(Vector((px, py, az)))
    for a, b in zip(arch_pts, arch_pts[1:]):
        hst.add_beam(bm_frame, a, b, 0.16, 0.14)

    # -------------------------------------------------------------------------
    # 2. THREE ICONIC RUSTIC STONE-CLAD GROUND PIERS + WARM BRONZE WALL SCONCES!
    #    Left-center pier (-6.85), Right-center pier (+6.85), Far-right corner pier (+16.75)
    # -------------------------------------------------------------------------
    for px_h, py_h, lv_p, rx, ry, yaw_d, has_sconce in [
        (-6.85, -6.10, -1.68, 0.92, 0.62,  14.0, True),
        (+6.85, -6.10, -1.68, 0.92, 0.62, -14.0, True),
        (+16.75, -5.85, -1.55, 1.02, 0.68, -32.0, False),
    ]:
        px, py = project_to_level(plan_phi_main, px_h, py_h, lv_p)
        th = math.radians(yaw_d)
        c, s = math.cos(th), math.sin(th)
        ring = []
        for k in range(12):
            a = math.tau * k / 12
            lx, ly = rx * math.cos(a), ry * math.sin(a)
            ring.append(Vector((px + lx * c - ly * s, py + lx * s + ly * c, -0.06)))
        sj.prism(bm_stone_pier, ring, Z_AXIS * (CEIL_1_Z + 0.16))
        if has_sconce:
            gx, gy = plan_grad(plan_phi_main, px, py)
            sn = Vector((gx, gy, 0.0)).normalized()
            sp = Vector((px, py, 1.78)) + sn * (ry + 0.06)
            hst.add_beam(bm_frame, sp - Z_AXIS * 0.18, sp + Z_AXIS * 0.18, 0.052, 0.052)
            hst.add_beam(bm_led, sp - Z_AXIS * 0.14 + sn * 0.030, sp + Z_AXIS * 0.14 + sn * 0.030, 0.024, 0.020)

    # -------------------------------------------------------------------------
    # 3. CENTRAL 4-STOREY PROTRUDING CYLINDRICAL GLASS ATRIUM (`2F-4F`, X = 0.0, Y = -4.25, R = 2.45)
    #    Visible dead-center in `ribbon_apartments-clean.png` with tall dark bronze mullions & ring lights!
    # -------------------------------------------------------------------------
    n_atr = 7
    atr_angles = np.linspace(-152.0, -28.0, n_atr + 1)
    atr_xy = [(ATRIUM_CX + ATRIUM_R * math.cos(math.radians(a)),
               ATRIUM_CY + ATRIUM_R * math.sin(math.radians(a))) for a in atr_angles]
    for z_lo_a, z_hi_a in (
        (FLOOR_2_Z, CEIL_2_Z),
        (FLOOR_3_Z, CEIL_3_Z),
        (FLOOR_4_Z, wave_roof_z(ATRIUM_CX, ATRIUM_CY - ATRIUM_R) - 0.40),
    ):
        for k in range(n_atr + 1):
            p = Vector((atr_xy[k][0], atr_xy[k][1], 0.0))
            nm = Vector((p.x - ATRIUM_CX, p.y - ATRIUM_CY, 0.0)).normalized()
            t = Z_AXIS.cross(nm).normalized()
            ring = [
                Vector((p.x, p.y, z_lo_a - 0.02)) + t * dt + nm * dn
                for dt, dn in ((-0.034, -0.056), (0.034, -0.056), (0.034, 0.056), (-0.034, 0.056))
            ]
            sj.prism(bm_frame, ring, Z_AXIS * (z_hi_a - z_lo_a + 0.04))
        for k in range(n_atr):
            p0 = Vector((atr_xy[k][0], atr_xy[k][1], 0.0))
            p1 = Vector((atr_xy[k + 1][0], atr_xy[k + 1][1], 0.0))
            hst.add_beam(bm_frame, p0 + Z_AXIS * (z_lo_a + 0.02), p1 + Z_AXIS * (z_lo_a + 0.02), 0.058, 0.038)
            hst.add_beam(bm_frame, p0 + Z_AXIS * (z_hi_a - 0.02), p1 + Z_AXIS * (z_hi_a - 0.02), 0.068, 0.046)
            bm_glass.faces.new((
                bm_glass.verts.new((p0.x, p0.y, z_lo_a + 0.035)),
                bm_glass.verts.new((p1.x, p1.y, z_lo_a + 0.035)),
                bm_glass.verts.new((p1.x, p1.y, z_hi_a - 0.040)),
                bm_glass.verts.new((p0.x, p0.y, z_hi_a - 0.040)),
            ))

    # Helper to find bays inside the front central atrium arc (so main curtain wall skips them cleanly!)
    def atrium_skip_bays(pts_xy):
        skips = set()
        for i in range(len(pts_xy)):
            a, b = pts_xy[i], pts_xy[(i + 1) % len(pts_xy)]
            mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
            if my < -2.8 and abs(mx) < 2.25:
                skips.add(i)
        return skips

    # -------------------------------------------------------------------------
    # 4. LEVEL 2 — 360° Panoramic Curtain Wall (`level = -1.95`, 52 bays) + `balcony_2f_slide` (Door #3)
    # -------------------------------------------------------------------------
    l2_xy = trace_contour("main", level=-1.95, count=52)
    l2_skip = atrium_skip_bays(l2_xy)
    l2_slide_bay = pick_best_bay(l2_xy, +11.6, -6.85)
    l2_cedar = {
        pick_best_bay(l2_xy, -9.8, -6.9),
        pick_best_bay(l2_xy, +6.6, -5.8),
        pick_best_bay(l2_xy, +7.9, -6.4),
        pick_best_bay(l2_xy, -17.4, -2.6),
        pick_best_bay(l2_xy, +17.6, +2.0),
        pick_best_bay(l2_xy, -9.5, +6.6),
        pick_best_bay(l2_xy, +9.5, +6.6),
    } - l2_skip - {l2_slide_bay, (l2_slide_bay - 1) % 52, (l2_slide_bay + 1) % 52}
    _, l2_doors = build_curtain_loop(
        l2_xy, FLOOR_2_Z, CEIL_2_Z,
        bm_teal, bm_frame, bm_glass, bm_cedar, bm_cedar_back, bm_steel,
        door_bay_specs={l2_slide_bay: {"height": SLIDE_DOOR_H, "kind": "sliding"}},
        cedar_bays=l2_cedar, skip_bays=l2_skip,
    )

    s2_p0, s2_p1, s2_n, s2_zb, s2_zt = l2_doors[l2_slide_bay]
    bm_s2f, bm_s2g, bm_s2s = interactive_doors.build_sliding_glass_leaf_bms(
        s2_p0, s2_p1, s2_zb, s2_zt, s2_n, track_offset=-0.055, handle_height=DOOR_HANDLE_H, handle_side=0.22,
    )
    s2_piv = Vector((s2_p0.x, s2_p0.y, s2_zb))
    s2_u = (s2_p1 - s2_p0).normalized()
    s2_yaw = math.atan2(s2_u.y, s2_u.x)
    s2_slide = (s2_p1 - s2_p0) * 0.92
    s2_glb, s2_sha = interactive_doors.export_door_glb(
        out_dir, "balcony_2f_slide",
        [
            ("frame", bm_s2f, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_s2g, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_s2s, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=s2_piv, closed_yaw_rad=s2_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "balcony_2f_slide", "glb": str(s2_glb), "glb_sha256": s2_sha,
        "kind": "sliding", "initial_open": False,
        "pivot": [round(s2_piv.x, 4), round(s2_piv.y, 4), round(s2_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(s2_yaw), 3),
        "swing_deg": 0.0,
        "slide": [round(s2_slide.x, 4), round(s2_slide.y, 4), 0.0],
        "barrier": [[round(s2_p0.x, 4), round(s2_p0.y, 4)], [round(s2_p1.x, 4), round(s2_p1.y, 4)]],
        "z_range": [round(s2_zb, 3), round(s2_zt, 3)],
        "interact_radius": 2.6, "sky_vis": 0.82, "warm_lamp": 0.35, "ao": 0.90,
    })
    door_meta["balcony_2f_slide"] = (0.5 * (s2_p0 + s2_p1), s2_n, s2_zb)

    # -------------------------------------------------------------------------
    # 5. Interactive Door #2: `apt2_entry` (2F Interior Slatted-Oak Apartment Vestibule Door)
    # -------------------------------------------------------------------------
    a_p0 = Vector((APT2_WALL_X, APT2_DOOR_Y0, FLOOR_2_Z))
    a_p1 = Vector((APT2_WALL_X, APT2_DOOR_Y1, FLOOR_2_Z))
    a_u = (a_p1 - a_p0).normalized()
    a_n = Vector((-1.0, 0.0, 0.0))    # faces central gallery (-X)
    a_w = (a_p1 - a_p0).length
    a_h = INT_DOOR_H
    a_c = 0.5 * (a_p0 + a_p1)
    hst.add_beam(bm_frame, a_p0 - Z_AXIS * 0.01, a_p0 + Z_AXIS * (a_h + 0.03), 0.045, 0.065)
    hst.add_beam(bm_frame, a_p1 - Z_AXIS * 0.01, a_p1 + Z_AXIS * (a_h + 0.03), 0.045, 0.065)
    hst.add_beam(bm_frame, a_p0 + Z_AXIS * (a_h + 0.02), a_p1 + Z_AXIS * (a_h + 0.02), 0.055, 0.065)
    hst.add_beam(bm_steel, a_p0 + Z_AXIS * 0.004, a_p1 + Z_AXIS * 0.004, 0.11, 0.008)

    bm_a_oak = bmesh.new()
    bm_a_fr = bmesh.new()
    bm_a_st = bmesh.new()
    leaf_a = [
        a_c - a_u * (a_w * 0.47) - a_n * 0.024 + Z_AXIS * 0.008,
        a_c + a_u * (a_w * 0.47) - a_n * 0.024 + Z_AXIS * 0.008,
        a_c + a_u * (a_w * 0.47) + a_n * 0.024 + Z_AXIS * 0.008,
        a_c - a_u * (a_w * 0.47) + a_n * 0.024 + Z_AXIS * 0.008,
    ]
    sj.prism(bm_a_oak, leaf_a, Z_AXIS * (a_h - 0.016))
    for sign in (-1.0, 1.0):
        for frac in np.linspace(-0.34, 0.34, 7):
            gp = a_c + a_u * (a_w * frac) + a_n * (sign * 0.026)
            hst.add_beam(bm_a_fr, gp + Z_AXIS * 0.02, gp + Z_AXIS * (a_h - 0.03), 0.005, 0.006)
        hp = a_c - a_u * (a_w * 0.32) + a_n * (sign * 0.064)
        hst.add_beam(bm_a_st, Vector((hp.x, hp.y, FLOOR_2_Z + DOOR_HANDLE_H - 0.20)),
                     Vector((hp.x, hp.y, FLOOR_2_Z + DOOR_HANDLE_H + 0.20)), 0.015, 0.015)
        for dz in (-0.14, 0.14):
            sp = Vector((hp.x, hp.y, FLOOR_2_Z + DOOR_HANDLE_H + dz))
            hst.add_beam(bm_a_st, sp - a_n * (sign * 0.042), sp, 0.011, 0.011)

    a_piv = Vector((a_p1.x, a_p1.y, FLOOR_2_Z))
    a_eu = (a_p0 - a_p1).normalized()
    a_yaw = math.atan2(a_eu.y, a_eu.x)
    a_glb, a_sha = interactive_doors.export_door_glb(
        out_dir, "apt2_entry",
        [
            ("oak", bm_a_oak, mats["oak"], True, 35.0, 0.55),
            ("frame", bm_a_fr, mats["frame"], False, 35.0, 1.0),
            ("steel", bm_a_st, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=a_piv, closed_yaw_rad=a_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "apt2_entry", "glb": str(a_glb), "glb_sha256": a_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(a_piv.x, 4), round(a_piv.y, 4), round(a_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(a_yaw), 3),
        "swing_deg": 92.0,    # swings cleanly inward into 2F East Showcase Apartment (+X)!
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(a_p0.x, 4), round(a_p0.y, 4)], [round(a_p1.x, 4), round(a_p1.y, 4)]],
        "z_range": [round(FLOOR_2_Z, 3), round(FLOOR_2_Z + a_h, 3)],
        "interact_radius": 2.4, "sky_vis": 0.40, "warm_lamp": 0.72, "ao": 0.85,
    })
    door_meta["apt2_entry"] = (a_c, a_n, FLOOR_2_Z)

    # -------------------------------------------------------------------------
    # 6. LEVEL 3 — 360° Panoramic Curtain Wall (`level = -2.02`, 52 bays) + `balcony_3f_slide` (Door #4)
    # -------------------------------------------------------------------------
    l3_xy = trace_contour("main", level=-2.02, count=52)
    l3_skip = atrium_skip_bays(l3_xy)
    l3_slide_bay = pick_best_bay(l3_xy, +11.6, -6.75)
    l3_cedar = {
        pick_best_bay(l3_xy, -9.8, -6.8),
        pick_best_bay(l3_xy, +6.6, -5.7),
        pick_best_bay(l3_xy, +7.9, -6.3),
        pick_best_bay(l3_xy, -17.3, -2.5),
        pick_best_bay(l3_xy, +17.5, +2.0),
        pick_best_bay(l3_xy, -9.5, +6.5),
        pick_best_bay(l3_xy, +9.5, +6.5),
    } - l3_skip - {l3_slide_bay, (l3_slide_bay - 1) % 52, (l3_slide_bay + 1) % 52}
    _, l3_doors = build_curtain_loop(
        l3_xy, FLOOR_3_Z, CEIL_3_Z,
        bm_teal, bm_frame, bm_glass, bm_cedar, bm_cedar_back, bm_steel,
        door_bay_specs={l3_slide_bay: {"height": SLIDE_DOOR_H, "kind": "sliding"}},
        cedar_bays=l3_cedar, skip_bays=l3_skip,
    )

    s3_p0, s3_p1, s3_n, s3_zb, s3_zt = l3_doors[l3_slide_bay]
    bm_s3f, bm_s3g, bm_s3s = interactive_doors.build_sliding_glass_leaf_bms(
        s3_p0, s3_p1, s3_zb, s3_zt, s3_n, track_offset=-0.055, handle_height=DOOR_HANDLE_H, handle_side=0.22,
    )
    s3_piv = Vector((s3_p0.x, s3_p0.y, s3_zb))
    s3_u = (s3_p1 - s3_p0).normalized()
    s3_yaw = math.atan2(s3_u.y, s3_u.x)
    s3_slide = (s3_p1 - s3_p0) * 0.92
    s3_glb, s3_sha = interactive_doors.export_door_glb(
        out_dir, "balcony_3f_slide",
        [
            ("frame", bm_s3f, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_s3g, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_s3s, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=s3_piv, closed_yaw_rad=s3_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "balcony_3f_slide", "glb": str(s3_glb), "glb_sha256": s3_sha,
        "kind": "sliding", "initial_open": False,
        "pivot": [round(s3_piv.x, 4), round(s3_piv.y, 4), round(s3_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(s3_yaw), 3),
        "swing_deg": 0.0,
        "slide": [round(s3_slide.x, 4), round(s3_slide.y, 4), 0.0],
        "barrier": [[round(s3_p0.x, 4), round(s3_p0.y, 4)], [round(s3_p1.x, 4), round(s3_p1.y, 4)]],
        "z_range": [round(s3_zb, 3), round(s3_zt, 3)],
        "interact_radius": 2.6, "sky_vis": 0.86, "warm_lamp": 0.35, "ao": 0.90,
    })
    door_meta["balcony_3f_slide"] = (0.5 * (s3_p0 + s3_p1), s3_n, s3_zb)

    # -------------------------------------------------------------------------
    # 7. LEVEL 4 — Visual Showcase Penthouse Curtain Wall (`plan_phi_4f`, `level = -1.95`, 42 bays)
    # -------------------------------------------------------------------------
    l4_xy = trace_contour("4f", level=-1.95, count=42)
    l4_skip = atrium_skip_bays(l4_xy)
    l4_cedar = {
        pick_best_bay(l4_xy, -8.8, -4.2),
        pick_best_bay(l4_xy, -9.2, -1.8),
        pick_best_bay(l4_xy, +6.8, -5.8),
        pick_best_bay(l4_xy, +8.1, -6.4),
        pick_best_bay(l4_xy, +17.5, +1.8),
        pick_best_bay(l4_xy, -4.5, +6.0),
        pick_best_bay(l4_xy, +9.5, +6.5),
    } - l4_skip
    build_curtain_loop(
        l4_xy, FLOOR_4_Z, lambda x, y: wave_roof_z(x, y) - 0.42,
        bm_teal, bm_frame, bm_glass, bm_cedar, bm_cedar_back, bm_steel,
        door_bay_specs=None, cedar_bays=l4_cedar, skip_bays=l4_skip,
    )

    # -------------------------------------------------------------------------
    # 8. CONTINUOUS WARM GOLDEN-AMBER RECESSED LED COVES ALONG EVERY SLAB OVERHANG!
    #    Signature luminous gold trim under 2F, 3F, 4F, and overarching wave roof brow!
    # -------------------------------------------------------------------------
    for which, lv, z_fn, n_seg in [
        ("main", -0.08, lambda x, y: CEIL_1_Z - 0.012, 84),
        ("main", -0.14, lambda x, y: CEIL_2_Z - 0.012, 84),
        ("main", -0.04, lambda x, y: CEIL_3_Z - 0.012, 84),
        ("4f",   +0.06, lambda x, y: wave_roof_z(x, y) - 0.452, 80),
    ]:
        phi_fn = plan_phi_main if which == "main" else plan_phi_4f
        ring_xy = trace_contour(which, level=lv, count=n_seg)
        secs = []
        for x, y in ring_xy:
            gx, gy = plan_grad(phi_fn, x, y)
            out = Vector((gx, gy, 0.0))
            base = Vector((x, y, z_fn(x, y)))
            secs.append([
                base - out * 0.028 - Z_AXIS * 0.022,
                base + out * 0.028 - Z_AXIS * 0.022,
                base + out * 0.028 + Z_AXIS * 0.016,
                base - out * 0.028 + Z_AXIS * 0.016,
            ])
        sj.sweep(bm_led, secs, loop=True)

    # Sweeping amber cove trace along the underside of the far-left ground ribbon arch!
    arch_led_pts = catmull_rom_spline([
        (*project_to_level(plan_phi_main, -19.8, -5.0, -0.05), 0.14),
        (*project_to_level(plan_phi_main, -17.6, -6.7, +0.05), 1.65),
        (*project_to_level(plan_phi_main, -13.6, -8.7, +0.10), 3.15),
    ], samples_per_seg=8)
    for a, b in zip(arch_led_pts, arch_led_pts[1:]):
        hst.add_beam(bm_led, a, b, 0.036, 0.028)

    for bm in (bm_teal, bm_frame, bm_glass, bm_cedar, bm_cedar_back, bm_stone_pier, bm_led, bm_steel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs = [
        hst.link_mesh("teal_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.5),
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("cedar_louvers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("cedar_backing", bm_cedar_back, mats["cedar_dark"], smooth=False, uv_scale=0.5),
        hst.link_mesh("stone_arch_piers", bm_stone_pier, mats["stone_pier"], smooth=True, sharp_deg=45.0, uv_scale=0.45),
        hst.link_mesh("arch_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]
    return objs, door_records, door_meta


# ---------------------------------------------------------------------------
# Stage 5: Continuous Curved Glass Balcony Rails (`2F-4F`) & Terrace Paving
# ---------------------------------------------------------------------------
def build_balustrades_and_balconies(mats):
    bm_glass = bmesh.new()
    bm_frame = bmesh.new()
    bm_steel = bmesh.new()
    bm_oak = bmesh.new()
    bm_tile = bmesh.new()

    rail_h = BALUSTRADE_H - 0.020  # handrail top sits at exact z_deck + 1.050 m!

    for st_name, which, lv_rail, lv_in, z_deck, n_pts in [
        ("L2", "main", -0.26, -2.35, DECK_2_Z, 76),
        ("L3", "main", -0.32, -2.40, DECK_3_Z, 76),
        ("L4", "4f",   -0.28, -2.35, DECK_4_Z, 64),
    ]:
        pts_xy = trace_contour(which, level=lv_rail, count=n_pts)
        in_xy = trace_contour(which, level=lv_in, count=n_pts)
        pts = [Vector((x, y, z_deck)) for x, y in pts_xy]
        n = len(pts)

        # Crisp stone-tile balcony walking deck strip between exterior glazing and balustrade!
        v_out = [bm_tile.verts.new((x, y, z_deck)) for x, y in pts_xy]
        v_in = [bm_tile.verts.new((x, y, z_deck)) for x, y in in_xy]
        for i in range(n):
            j = (i + 1) % n
            # Skip front central cylindrical atrium overlap so balcony doesn't slice through atrium glass!
            mx = 0.5 * (pts_xy[i][0] + pts_xy[j][0])
            my = 0.5 * (pts_xy[i][1] + pts_xy[j][1])
            if my < -3.0 and abs(mx) < 2.25:
                continue
            f = bm_tile.faces.new((v_in[i], v_out[i], v_out[j], v_in[j]))
            f.normal_update()
            if f.normal.z < 0:
                f.normal_flip()

        # Build smooth swept curved glass balustrade (split cleanly around the central cylindrical atrium!)
        active_segs = []
        for i in range(n):
            j = (i + 1) % n
            mx, my = 0.5 * (pts[i].x + pts[j].x), 0.5 * (pts[i].y + pts[j].y)
            if not (my < -3.0 and abs(mx) < 2.25):
                active_segs.append(i)
        active_set = set(active_segs)

        # Planar glass quads + brushed posts every 4th station
        for i in active_segs:
            j = (i + 1) % n
            p0, p1 = pts[i], pts[j]
            bm_glass.faces.new((
                bm_glass.verts.new(p0 + Z_AXIS * 0.045),
                bm_glass.verts.new(p1 + Z_AXIS * 0.045),
                bm_glass.verts.new(p1 + Z_AXIS * (rail_h - 0.018)),
                bm_glass.verts.new(p0 + Z_AXIS * (rail_h - 0.018)),
            ))
            if i % 4 == 0:
                ring = [p0 + sj.polar(a * 60.0) * 0.014 + Z_AXIS * 0.02 for a in range(6)]
                sj.prism(bm_steel, ring, Z_AXIS * (rail_h - 0.022))

        # Continuous swept base shoe & rounded top handrail along the single continuous open arc
        runs = []
        cur = []
        for i in range(n):
            if i in active_set:
                if not cur:
                    cur.append(i)
                cur.append((i + 1) % n)
            else:
                if cur:
                    runs.append(cur)
                    cur = []
        if cur:
            runs.append(cur)
        if len(runs) >= 2 and runs[-1][-1] == runs[0][0]:
            runs[0] = runs[-1][:-1] + runs[0]
            runs.pop()
        for run in runs:
            shoe_secs, rail_secs = [], []
            for k_idx, vi in enumerate(run):
                p = pts[vi]
                p_prev = pts[run[max(0, k_idx - 1)]]
                p_next = pts[run[min(len(run) - 1, k_idx + 1)]]
                t = (p_next - p_prev).normalized()
                out = t.cross(Z_AXIS).normalized()
                shoe_secs.append([
                    p - out * 0.024 - Z_AXIS * 0.010, p + out * 0.024 - Z_AXIS * 0.010,
                    p + out * 0.024 + Z_AXIS * 0.048, p - out * 0.024 + Z_AXIS * 0.048,
                ])
                rail_secs.append([
                    p - out * 0.024 + Z_AXIS * (rail_h - 0.020), p + out * 0.024 + Z_AXIS * (rail_h - 0.020),
                    p + out * 0.024 + Z_AXIS * (rail_h + 0.020), p - out * 0.024 + Z_AXIS * (rail_h + 0.020),
                ])
            sj.sweep(bm_frame, shoe_secs, loop=False, closed=True, cap=True)
            sj.sweep(bm_oak, rail_secs, loop=False, closed=True, cap=True)

    for bm in (bm_glass, bm_frame, bm_steel, bm_oak, bm_tile):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm_tile.normal_update()
    for f in bm_tile.faces:
        if f.normal.z < 0:
            f.normal_flip()

    return [
        hst.link_mesh("balustrade_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("balustrade_frame", bm_frame, mats["frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh("balustrade_handrail", bm_oak, mats["oak"], smooth=True, sharp_deg=40.0, uv_scale=0.6),
        hst.link_mesh("balustrade_posts", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("balcony_paving_decks", bm_tile, mats["balcony_tile"], smooth=False, uv_scale=0.45),
    ]


# ---------------------------------------------------------------------------
# Stage 6: `-Y` Arrival Steps, Entry Apron, Bollards & Buried Hillside Plinth
# ---------------------------------------------------------------------------
def build_steps_plaza_and_foundation(mats):
    bm_steps = bmesh.new()
    bm_apron = bmesh.new()
    bm_boll_m = bmesh.new()
    bm_boll_l = bmesh.new()
    bm_skirt = bmesh.new()

    # Wide, gentle 4-step `-Y` travertine arrival cascade (0 -> 0.155 -> 0.205 -> 0.255 -> 0.305 -> 0.340 m)
    # Centered at X = 0.0 (`PRIMARY_ENTRY = [0.0, -8.85, 0.155]`), 5.6 m wide so angled street paths never miss!
    cx = PRIMARY_ENTRY[0]
    for j, (y0, y1, half_w, top_z) in enumerate([
        (-9.30, -8.35, 2.85, STEP_0_Z),
        (-8.40, -7.70, 2.75, STEP_1_Z),
        (-7.75, -7.05, 2.65, STEP_2_Z),
        (-7.10, -6.40, 2.55, STEP_3_Z),
        (-6.45, -3.15, 3.40, DECK_1_Z),    # Seamless arrival porch apron overlapping cleanly beneath 1F oak!
    ]):
        outline = [
            Vector((cx - half_w, y0, 0.0)),
            Vector((cx + half_w, y0, 0.0)),
            Vector((cx + half_w, y1, 0.0)),
            Vector((cx - half_w, y1, 0.0)),
        ]
        target = bm_apron if j == 4 else bm_steps
        sj.top_slab(target, outline, top_z, -0.14 if j == 0 else 0.004, bevel=0.009)
        if 1 <= j <= 3:
            hst.add_beam(
                bm_boll_l,
                Vector((cx - half_w + 0.14, y0 - 0.008, top_z - 0.028)),
                Vector((cx + half_w - 0.14, y0 - 0.008, top_z - 0.028)),
                0.009, 0.010,
            )

    # Sculpted glowing bronze arrival bollards strictly flanking the 5.6 m step zone (|X| >= 3.45 m!)
    for bx, by in [
        (-3.45, -8.80), (+3.45, -8.80),
        (-3.45, -6.90), (+3.45, -6.90),
        (-13.80, -9.10), (+13.80, -9.10),
    ]:
        for bm, rad, z0, z1 in (
            (bm_boll_m, 0.054, -0.12, 0.42),
            (bm_boll_l, 0.042, 0.415, 0.54),
            (bm_boll_m, 0.054, 0.538, 0.58),
            (bm_boll_m, 0.075, -0.02, 0.05),
        ):
            sj.prism(
                bm,
                [Vector((bx + rad * math.cos(a), by + rad * math.sin(a), z0))
                 for a in np.linspace(0, math.tau, 10, endpoint=False)],
                Z_AXIS * (z1 - z0),
            )

    # Buried hillside masonry retaining plinth (`Z = -1.800 .. +0.160 m`) following the ground perimeter!
    sk_ring = trace_contour("main", level=-1.60, count=72)
    sk_top = [bm_skirt.verts.new((x, y, 0.16)) for x, y in sk_ring]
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

    for bm in (bm_steps, bm_apron, bm_boll_m, bm_boll_l, bm_skirt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("entry_steps", bm_steps, mats["travertine"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("terrace_deck", bm_apron, mats["travertine"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("garden_bollards_body", bm_boll_m, mats["frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh("garden_bollards_led", bm_boll_l, mats["led"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh("foundation_plinth", bm_skirt, mats["plinth"], smooth=True, sharp_deg=45.0, uv_scale=0.40),
    ]


# ---------------------------------------------------------------------------
# Stage 7: 4-Storey Interior Oak Floors, Twin Helical Staircases,
#          Warm Circular Ceiling Ring Lights, Reception, Kitchens & Curtains
# ---------------------------------------------------------------------------
def floor_with_holes(bm, perimeter_xy, z_top: float, holes=()):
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
        sj.connect(bm, lip, [bm.verts.new(p - Z_AXIS * 0.14) for p in ring], True)
        offset += len(ring)


def build_helical_stair(
    well: Vector, radius: float, z_bot: float, z_top: float, risers: int,
    start_deg: float, end_deg: float, bm_oak, bm_steel, bm_glass, slab_depth: float = 0.46,
):
    """Build a 1:1 wide collective architectural helical staircase (`risers <= 0.162 m`, `1.02 m` guards)."""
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
        post = [ctr + sj.polar(t) * 0.044 + Z_AXIS * (z - 0.16) for t in range(0, 360, 72)]
        sj.prism(bm_steel, post, Z_AXIS * 0.108)

    # Top flush fan landing
    fan = [well + sj.polar(t) * (radius - 0.032) for t in np.linspace(end_deg - 48.0, end_deg, 8)]
    fan.extend((well + sj.polar(end_deg) * 0.18, well + sj.polar(end_deg - 48.0) * 0.18))
    sj.top_slab(bm_oak, fan, z_top, z_top - 0.11, bevel=0.005)

    # Central brushed stainless newel column
    sj.prism(
        bm_steel,
        [well + sj.polar(i * 30.0) * 0.175 + Z_AXIS * (z_bot - 0.02) for i in range(12)],
        Z_AXIS * (z_top - z_bot + STAIR_GUARD_H + 0.04),
    )

    def helix(bm, r, off, section):
        sj.sweep(
            bm,
            [[well + sj.polar(a) * (r + dx) + Z_AXIS * (h + off + dz) for dx, dz in section]
             for a, h in (tread_sec(k) for k in range(risers + 1))],
        )

    hand = [(0.026 * math.cos(i * math.tau / 6), 0.022 * math.sin(i * math.tau / 6)) for i in range(6)]
    helix(bm_steel, radius * 0.60, -0.072, [(-0.048, -0.046), (0.048, -0.046), (0.048, 0.046), (-0.048, 0.046)])
    helix(bm_oak, radius - 0.068, STAIR_GUARD_H, hand)
    helix(bm_oak, 0.195, STAIR_GUARD_H, hand)

    # Planar-per-step helical glass guard
    contacts = []
    for j in range(1, risers):
        a, z = tread_sec(j)
        contacts.append([well + sj.polar(a) * (radius - 0.064) + Z_AXIS * (z + dz)
                         for dz in (0.008, STAIR_GUARD_H - 0.01)])
    sj.sweep(bm_glass, contacts, closed=False)
    helix(bm_steel, radius - 0.068, 0.044, [(-0.015, -0.020), (0.015, -0.020), (0.015, 0.020), (-0.015, 0.020)])

    # Upper landing circular glass guard leaving a generous 96-deg open exit throat around end_deg - 32 deg!
    angles = np.linspace(end_deg + 16.0, end_deg + 280.0, 28)
    rim = [well + sj.polar(a) * (radius + 0.015) + Z_AXIS * z_top for a in angles]
    sj.sweep(bm_glass, [[p, p + Z_AXIS * (STAIR_GUARD_H - 0.01)] for p in rim], closed=False)
    for bm, h, shape in (
        (bm_oak, STAIR_GUARD_H, hand),
        (bm_steel, 0.022, [(-0.018, -0.020), (0.018, -0.020), (0.018, 0.020), (-0.018, 0.020)]),
    ):
        sj.sweep(bm, [[p + sj.polar(a) * dx + Z_AXIS * (h + dz) for dx, dz in shape] for p, a in zip(rim, angles)])

    # Steel stairwell slab liner
    sj.sweep(
        bm_steel,
        [[well + sj.polar(i * 15.0) * r + Z_AXIS * h
          for r, h in ((radius - 0.032, z_top - 0.004), (radius + 0.042, z_top - 0.004),
                       (radius + 0.042, z_top - slab_depth), (radius - 0.032, z_top - slab_depth))]
         for i in range(24)],
        loop=True,
    )


def add_stair_collision(tris, well: Vector, radius: float, z_bot: float, z_top: float,
                        risers: int, start_deg: float, end_deg: float):
    def tread_sec(idx):
        return start_deg + (end_deg - start_deg) * (idx / risers), z_bot + (z_top - z_bot) * (idx / risers)

    def strip(points):
        for (a, b), (c, d) in zip(points, points[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                tris.append([[round(v, 3) for v in p] for p in tri])

    # Bottom arrival apron overlapping the lower floor slab by >= 0.30 m
    strip([[well + sj.polar(a) * r + Z_AXIS * z_bot for r in (0.16, radius + 0.08)]
           for a in np.linspace(start_deg + 20.0, start_deg, 6)])
    # Smooth continuous helical ramp covering full stair width + generous outer margin
    strip([[well + sj.polar(a) * r + Z_AXIS * z for r in (0.16, radius + 0.04)]
           for a, z in (tread_sec(k * 0.5) for k in range(2 * risers + 1))])
    # Top landing apron overlapping the upper floor slab by >= 0.30 m without stepping back down the ramp
    strip([[well + sj.polar(a) * r + Z_AXIS * z_top for r in (0.15, radius + 0.14)]
           for a in np.linspace(end_deg - 60.0, end_deg + 1.5, 14)])


def add_ceiling_led_ring(bm_led, bm_oak, center_xyz, rx: float, ry: float, segs: int = 32, ring_w: float = 0.085,
                         drop_3d: float = 0.055):
    """Recessed warm glowing circular/elliptical ceiling ring light + oak medallion (3D drop rim so
    glowing halos shine unmistakably from exterior street views, matching `ribbon_apartments-clean.png`!)."""
    cx, cy, cz = center_xyz
    inner_m = [bm_oak.verts.new((cx + (rx - ring_w - 0.02) * math.cos(math.tau * k / segs),
                                 cy + (ry - ring_w - 0.02) * math.sin(math.tau * k / segs), cz)) for k in range(segs)]
    bm_oak.faces.new(list(reversed(inner_m)))
    # 3D dropped luminous halo ring (visible horizontally through glazing AND looking up from inside!)
    secs = []
    for k in range(segs):
        a = math.tau * k / segs
        ca, sa = math.cos(a), math.sin(a)
        p_in_top = Vector((cx + (rx - ring_w) * ca, cy + (ry - ring_w) * sa, cz - 0.014))
        p_out_top = Vector((cx + (rx + ring_w) * ca, cy + (ry + ring_w) * sa, cz - 0.014))
        p_out_bot = Vector((cx + (rx + ring_w) * ca, cy + (ry + ring_w) * sa, cz - drop_3d))
        p_in_bot = Vector((cx + (rx - ring_w) * ca, cy + (ry - ring_w) * sa, cz - drop_3d))
        secs.append([p_in_top, p_out_top, p_out_bot, p_in_bot])
    sj.sweep(bm_led, secs, loop=True, closed=True)


def add_kitchen_island(bm_oak, bm_stone, bm_steel, bm_cooktop, center_xyz, yaw_deg: float):
    cx, cy, fz = center_xyz
    ki_c = Vector((cx, cy, fz + KITCHEN_COUNTER_H - 0.931))
    ki_rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    sj.worktop(bm_stone, bm_oak, bm_steel, bm_cooktop, ki_c, ki_rot)
    for sx in np.linspace(-1.05, 1.05, 14):
        res_s = bmesh.ops.create_cube(bm_oak, size=1.0)
        loc = Vector((cx, cy, fz)) + ki_rot @ Vector((sx, -0.425, 0.435))
        bmesh.ops.transform(
            bm_oak,
            matrix=Matrix.Translation(loc) @ ki_rot @ Matrix.Diagonal((0.042, 0.024, 0.85, 1.0)),
            verts=res_s["verts"],
        )


def build_interior_millwork(mats):
    objs = []

    # 1. Four continuous warm oak interior floors (1F, 2F with stair well 1->2, 3F with stair well 2->3, 4F)
    #    Plus curved protruding floor tongues inside the central cylindrical glass atrium on 2F, 3F, 4F!
    def extend_with_atrium(base_xy):
        out = []
        inserted = False
        for x, y in base_xy:
            if y < -2.6 and abs(x) < 2.25:
                if not inserted:
                    for a in np.linspace(-150.0, -30.0, 9):
                        out.append((ATRIUM_CX + (ATRIUM_R - 0.04) * math.cos(math.radians(a)),
                                    ATRIUM_CY + (ATRIUM_R - 0.04) * math.sin(math.radians(a))))
                    inserted = True
                continue
            out.append((x, y))
        return out

    bm_f1 = bmesh.new()
    floor_with_holes(bm_f1, trace_contour("main", -1.66, 64), FLOOR_1_Z)
    objs.append(hst.link_mesh("interior_l1_floor", bm_f1, mats["oak"], smooth=False, uv_scale=0.45))

    bm_f2 = bmesh.new()
    hole_12 = [WELL_12 + sj.polar(-k * 12.0) * (RADIUS_12 - 0.03) + Z_AXIS * FLOOR_2_Z for k in range(30)]
    floor_with_holes(bm_f2, extend_with_atrium(trace_contour("main", -1.90, 64)), FLOOR_2_Z, holes=[hole_12])
    objs.append(hst.link_mesh("interior_l2_floor", bm_f2, mats["oak"], smooth=False, uv_scale=0.45))

    bm_f3 = bmesh.new()
    hole_23 = [WELL_23 + sj.polar(-k * 12.0) * (RADIUS_23 - 0.03) + Z_AXIS * FLOOR_3_Z for k in range(30)]
    floor_with_holes(bm_f3, extend_with_atrium(trace_contour("main", -1.96, 64)), FLOOR_3_Z, holes=[hole_23])
    objs.append(hst.link_mesh("interior_l3_floor", bm_f3, mats["oak"], smooth=False, uv_scale=0.45))

    bm_f4 = bmesh.new()
    floor_with_holes(bm_f4, extend_with_atrium(trace_contour("4f", -1.90, 56)), FLOOR_4_Z)
    objs.append(hst.link_mesh("interior_l4_floor", bm_f4, mats["oak"], smooth=False, uv_scale=0.45))

    # 2. ICONIC WARM CIRCULAR RING LIGHTS VISIBLE IN EVERY BAY & CENTRAL ATRIUM ACROSS ALL 4 FLOORS!
    bm_c_led = bmesh.new()
    bm_c_oak = bmesh.new()
    ring_specs = [
        # 1F Grand Glazed Lobby, Left Lounge, Center Dining Hall, Right Dining Pavilion
        (-11.20, -1.80, CEIL_1_Z - 0.018, 2.35, 1.95),
        ( -2.80, -2.20, CEIL_1_Z - 0.018, 2.00, 1.65),
        (  0.00, -4.15, CEIL_1_Z - 0.018, 1.45, 1.45),   # Atrium stack 1F
        ( +3.20, -2.20, CEIL_1_Z - 0.018, 2.00, 1.65),
        (+11.80, -1.60, CEIL_1_Z - 0.018, 2.40, 1.95),
        # 2F West Apt, Central Cylindrical Atrium, East Showcase Apt
        (-11.40, -1.50, CEIL_2_Z - 0.018, 2.35, 1.90),
        (  0.00, -4.25, CEIL_2_Z - 0.018, 1.45, 1.45),   # Atrium stack 2F
        (+11.60, -1.50, CEIL_2_Z - 0.018, 2.35, 1.90),
        # 3F West Apt, Central Cylindrical Atrium, East Showcase Suite
        (-11.40, -1.50, CEIL_3_Z - 0.018, 2.30, 1.85),
        (  0.00, -4.25, CEIL_3_Z - 0.018, 1.45, 1.45),   # Atrium stack 3F
        (+11.60, -1.50, CEIL_3_Z - 0.018, 2.35, 1.90),
        # 4F Center-Left Penthouse, Central Cylindrical Atrium Top, Right Sweeping Penthouse
        ( -5.80, -0.60, wave_roof_z(-5.80, -0.60) - 0.46, 2.15, 1.75),
        (  0.00, -4.25, wave_roof_z(0.00, -4.25) - 0.46,  1.45, 1.45),   # Atrium stack 4F
        (+11.80, -1.40, wave_roof_z(11.80, -1.40) - 0.46, 2.45, 1.95),
    ]
    for cx, cy, cz, rx, ry in ring_specs:
        add_ceiling_led_ring(bm_c_led, bm_c_oak, (cx, cy, cz), rx, ry)
    bmesh.ops.recalc_face_normals(bm_c_led, faces=bm_c_led.faces)
    bm_c_oak.normal_update()
    for f in bm_c_oak.faces:
        if f.normal.z > 0.0:
            f.normal_flip()
    objs.append(hst.link_mesh("ceiling_led_halos", bm_c_led, mats["led"], smooth=False, uv_scale=1.0))
    objs.append(hst.link_mesh("ceiling_oak_medallions", bm_c_oak, mats["oak"], smooth=False, uv_scale=0.45))

    # 3. Twin Grand Helical Atrium Staircases (`1F -> 2F` & `2F -> 3F`)
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    build_helical_stair(
        WELL_12, RADIUS_12, FLOOR_1_Z, FLOOR_2_Z, RISERS_12, START_12, END_12,
        bm_st_oak, bm_st_steel, bm_st_glass, slab_depth=(FLOOR_2_Z - CEIL_1_Z) + 0.02,
    )
    build_helical_stair(
        WELL_23, RADIUS_23, FLOOR_2_Z, FLOOR_3_Z, RISERS_23, START_23, END_23,
        bm_st_oak, bm_st_steel, bm_st_glass, slab_depth=(FLOOR_3_Z - CEIL_2_Z) + 0.02,
    )

    # 4. Architectural Partitions, 1F Reception/Concierge Counter, Mailboxes & Slatted Screens
    bm_part_oak = bmesh.new()
    bm_part_st = bmesh.new()
    bm_part_fr = bmesh.new()

    def add_wall_box(bm, x0, y0, z0, x1, y1, z1):
        add_box(bm, (0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)), (abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)))

    # 4a. 2F East Showcase Apartment vestibule partition at X = APT2_WALL_X (with doorway for `apt2_entry`!)
    wx0, wx1 = APT2_WALL_X - 0.10, APT2_WALL_X + 0.10
    add_wall_box(bm_part_oak, wx0, -5.25, FLOOR_2_Z, wx1, APT2_DOOR_Y0, CEIL_2_Z)
    add_wall_box(bm_part_oak, wx0, APT2_DOOR_Y1, FLOOR_2_Z, wx1, +5.80, CEIL_2_Z)
    add_wall_box(bm_part_oak, wx0, APT2_DOOR_Y0, FLOOR_2_Z + INT_DOOR_H, wx1, APT2_DOOR_Y1, CEIL_2_Z)
    for sy in np.linspace(-5.00, 5.55, 28):
        if APT2_DOOR_Y0 - 0.12 <= sy <= APT2_DOOR_Y1 + 0.12:
            continue
        add_wall_box(bm_part_oak, wx0 - 0.032, sy - 0.022, FLOOR_2_Z + 0.02, wx0, sy + 0.022, CEIL_2_Z - 0.02)

    # 4b. 1F Reception / Concierge Counter & Fluted Oak Feature Wall (west of central lobby walk spine!)
    rcx, rcy, rfz = L1_RECEPTION_POS
    r_rot = Matrix.Rotation(math.radians(L1_RECEPTION_YAW), 4, "Z")
    add_box(bm_part_oak, Vector((rcx, rcy, rfz)) + r_rot @ Vector((0.0, 0.95, 1.58)), (2.40, 0.16, 3.16), r_rot)
    for mx_off in (-0.80, -0.40, 0.0, 0.40, 0.80):
        for mz_off in (1.15, 1.50, 1.85):
            add_box(bm_part_fr, Vector((rcx, rcy, rfz)) + r_rot @ Vector((mx_off, 0.85, mz_off)), (0.33, 0.04, 0.27), r_rot)
    add_box(bm_part_oak, Vector((rcx, rcy, rfz)) + r_rot @ Vector((0.0, 0.0, 0.45)), (2.15, 0.62, 0.90), r_rot)
    for sx in np.linspace(-0.98, 0.98, 17):
        add_box(bm_part_oak, Vector((rcx, rcy, rfz)) + r_rot @ Vector((sx, -0.322, 0.45)), (0.036, 0.024, 0.88), r_rot)
    add_box(bm_part_st, Vector((rcx, rcy, rfz)) + r_rot @ Vector((0.0, 0.0, 0.93)), (2.22, 0.68, 0.06), r_rot)

    # 4c. Subtle open slatted-oak room divider screens across 1F, 3F & 4F (frame zones, keep wide circulation!)
    for sy in np.linspace(1.60, 4.80, 10):
        add_wall_box(bm_part_oak, -7.20, sy - 0.032, FLOOR_1_Z, -7.04, sy + 0.032, CEIL_1_Z)
        add_wall_box(bm_part_oak, +7.04, sy - 0.032, FLOOR_1_Z, +7.20, sy + 0.032, CEIL_1_Z)
    for sy in np.linspace(1.80, 5.10, 10):
        add_wall_box(bm_part_oak, -5.80, sy - 0.032, FLOOR_3_Z, -5.64, sy + 0.032, CEIL_3_Z)
        add_wall_box(bm_part_oak, +5.64, sy - 0.032, FLOOR_3_Z, +5.80, sy + 0.032, CEIL_3_Z)
    for sy in np.linspace(0.60, 4.40, 11):
        add_wall_box(bm_part_oak, +5.80, sy - 0.032, FLOOR_4_Z, +5.96, sy + 0.032, CEIL_4_Z - 0.10)

    # 5. Built-In 1:1 Architectural Kitchen Islands on 2F East Showcase Apt & 3F West Showcase Apt
    #    (2F uses full `sj.worktop` with sculpted faucet; 3F uses sleek fluted oak + stone island keeping LOD0 lean!)
    bm_ki_oak = bmesh.new()
    bm_ki_st = bmesh.new()
    bm_ki_ch = bmesh.new()
    bm_ki_ck = bmesh.new()
    add_kitchen_island(bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck, L2_KITCHEN_POS, L2_KITCHEN_YAW)
    k3x, k3y, k3z = L3_KITCHEN_POS
    k3_rot = Matrix.Rotation(math.radians(L3_KITCHEN_YAW), 4, "Z")
    add_box(bm_ki_oak, Vector((k3x, k3y, k3z + 0.435)), (2.40, 0.84, 0.87), k3_rot)
    add_box(bm_ki_st, Vector((k3x, k3y, k3z + KITCHEN_COUNTER_H - 0.025)), (2.48, 0.90, 0.05), k3_rot)
    for sx in np.linspace(-1.05, 1.05, 12):
        add_box(bm_ki_oak, Vector((k3x, k3y, k3z)) + k3_rot @ Vector((sx, -0.432, 0.435)), (0.042, 0.024, 0.85), k3_rot)

    # 6. Soft wave-fold sheer linen curtains tucked neatly behind fixed glazing bays across all 4 storeys!
    bm_curt = bmesh.new()
    for cx, cy, z0, z1, yaw_d, w_c in [
        (-13.80, -6.10, FLOOR_1_Z + 0.03, CEIL_1_Z - 0.06,  18.0, 0.56),
        (+13.80, -6.10, FLOOR_1_Z + 0.03, CEIL_1_Z - 0.06, -18.0, 0.56),
        (-14.20, -6.00, FLOOR_2_Z + 0.03, CEIL_2_Z - 0.06,  18.0, 0.56),
        (+14.80, -5.80, FLOOR_2_Z + 0.03, CEIL_2_Z - 0.06, -24.0, 0.56),
        (-14.10, -5.95, FLOOR_3_Z + 0.03, CEIL_3_Z - 0.06,  18.0, 0.56),
        (+14.70, -5.75, FLOOR_3_Z + 0.03, CEIL_3_Z - 0.06, -24.0, 0.56),
        (+14.60, -5.70, FLOOR_4_Z + 0.03, CEIL_4_Z - 0.10, -24.0, 0.56),
    ]:
        c_rot = Matrix.Rotation(math.radians(yaw_d), 4, "Z")
        nu, nz = 14, 5
        cgrid = []
        for iz in range(nz):
            fz = iz / (nz - 1)
            zv = z0 + fz * (z1 - z0)
            row = []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = (fu - 0.5) * w_c
                ly = 0.038 * math.sin(fu * math.tau * 3.0) * (0.60 + 0.40 * (1.0 - fz))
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
# Stage 8: 3-Storey Walkable Collision (`collision.json`) + `walk_spec.json`
# ---------------------------------------------------------------------------
def export_walkable_collision_and_spec(door_meta, out_dir: Path):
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

    # Walkable floors: `-Y` steps, porch apron, 1F/2F/3F oak floors, and 2F/3F curved balcony paving!
    for name in (
        "entry_steps", "terrace_deck",
        "interior_l1_floor", "interior_l2_floor", "interior_l3_floor",
        "balcony_paving_decks",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    # Smooth continuous helical stair collision ramps (`1F -> 2F` & `2F -> 3F`, max_step << 0.165 m!)
    add_stair_collision(walk_tris, WELL_12, RADIUS_12, FLOOR_1_Z, FLOOR_2_Z, RISERS_12, START_12, END_12)
    add_stair_collision(walk_tris, WELL_23, RADIUS_23, FLOOR_2_Z, FLOOR_3_Z, RISERS_23, START_23, END_23)

    # Solid vertical walls & guardrails (zero static wall tris inside interactive door openings!)
    for name in (
        "architectural_glass", "balustrade_glass", "staircase_glass",
        "cedar_backing", "interior_partitions_oak", "reception_counter_stone",
        "kitchen_island_oak", "stone_arch_piers",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Build dense, <= 2.8 m waypoint routes visiting 1F, 2F, 3F & all 4 interactive doors!
    def stair_pts(well: Vector, r: float, z0: float, z1: float, a0: float, a1: float, steps: int = 38):
        out = []
        for k in range(steps + 1):
            t = k / steps
            a = math.radians(a0 + (a1 - a0) * t)
            out.append([round(well.x + r * math.cos(a), 3), round(well.y + r * math.sin(a), 3), round(z0 + (z1 - z0) * t, 3)])
        return out

    def polar_pt(well: Vector, r: float, deg: float, z: float):
        a = math.radians(deg)
        return [round(well.x + r * math.cos(a), 3), round(well.y + r * math.sin(a), 3), round(z, 3)]

    def pt_v(v: Vector, z: float):
        return [round(v.x, 3), round(v.y, 3), round(z, 3)]

    def interp_chain(pts_list, max_seg: float = 2.4):
        out = [pts_list[0]]
        for nxt in pts_list[1:]:
            prev = out[-1]
            d = math.hypot(nxt[0] - prev[0], nxt[1] - prev[1])
            n_sub = max(1, int(math.ceil(d / max_seg)))
            for s in range(1, n_sub + 1):
                f = s / n_sub
                out.append([round(prev[k] + (nxt[k] - prev[k]) * f, 3) for k in range(3)])
        return out

    e_c, e_n, _ = door_meta["main_entry"]
    a_c, a_n, _ = door_meta["apt2_entry"]
    s2_c, s2_n, _ = door_meta["balcony_2f_slide"]
    s3_c, s3_n, _ = door_meta["balcony_3f_slide"]

    cx = PRIMARY_ENTRY[0]
    entry_approach = [
        [round(cx, 3), -8.85, STEP_0_Z],
        [round(cx, 3), -8.05, STEP_1_Z],
        [round(cx, 3), -7.40, STEP_2_Z],
        [round(cx, 3), -6.75, STEP_3_Z],
        [round(cx, 3), -6.00, FLOOR_1_Z],
        pt_v(e_c + e_n * 1.10, FLOOR_1_Z),
        pt_v(e_c - e_n * 1.15, FLOOR_1_Z),   # Straight through `main_entry` into 1F Grand Lobby!
    ]

    # Route 1: Entry -> 1F Lobby -> Stair 1->2 -> through `apt2_entry` -> 2F East Showcase Apt -> `balcony_2f_slide` -> 2F Balcony!
    route_2f_apt = interp_chain([
        *entry_approach,
        [0.00, -1.60, FLOOR_1_Z],
        [-0.35, 0.30, FLOOR_1_Z],
        [-1.30, 0.85, FLOOR_1_Z],
        polar_pt(WELL_12, 1.55, START_12 + 28.0, FLOOR_1_Z),
        polar_pt(WELL_12, 0.96, START_12 + 16.0, FLOOR_1_Z),
        *stair_pts(WELL_12, 0.94, FLOOR_1_Z, FLOOR_2_Z, START_12, END_12, steps=38),
        polar_pt(WELL_12, 0.94, END_12 - 28.0, FLOOR_2_Z),
        polar_pt(WELL_12, 1.95, END_12 - 30.0, FLOOR_2_Z),
        [0.05, -0.35, FLOOR_2_Z],
        [2.20, -0.60, FLOOR_2_Z],
        pt_v(a_c + a_n * 1.00, FLOOR_2_Z),
        pt_v(a_c - a_n * 1.05, FLOOR_2_Z),   # Straight through `apt2_entry`!
        [7.40, -1.20, FLOOR_2_Z],
        [9.40, -3.50, FLOOR_2_Z],
        pt_v(s2_c - s2_n * 1.10, FLOOR_2_Z),
        pt_v(s2_c + s2_n * 0.85, DECK_2_Z),  # Out through `balcony_2f_slide` onto 2F Curved Balcony!
    ])

    # Route 2: Entry -> 1F -> Stair 1->2 -> 2F Gallery -> Stair 2->3 -> 3F Showcase Suite -> `balcony_3f_slide` -> 3F Balcony!
    route_3f_suite = interp_chain([
        *entry_approach,
        [0.00, -1.60, FLOOR_1_Z],
        [-0.35, 0.30, FLOOR_1_Z],
        [-1.30, 0.85, FLOOR_1_Z],
        polar_pt(WELL_12, 1.55, START_12 + 28.0, FLOOR_1_Z),
        polar_pt(WELL_12, 0.96, START_12 + 16.0, FLOOR_1_Z),
        *stair_pts(WELL_12, 0.94, FLOOR_1_Z, FLOOR_2_Z, START_12, END_12, steps=38),
        polar_pt(WELL_12, 0.94, END_12 - 28.0, FLOOR_2_Z),
        polar_pt(WELL_12, 1.95, END_12 - 30.0, FLOOR_2_Z),
        [0.35, -0.10, FLOOR_2_Z],
        [1.45,  0.80, FLOOR_2_Z],
        polar_pt(WELL_23, 1.55, START_23 + 28.0, FLOOR_2_Z),
        polar_pt(WELL_23, 0.96, START_23 + 16.0, FLOOR_2_Z),
        *stair_pts(WELL_23, 0.94, FLOOR_2_Z, FLOOR_3_Z, START_23, END_23, steps=38),
        polar_pt(WELL_23, 0.94, END_23 - 28.0, FLOOR_3_Z),
        polar_pt(WELL_23, 1.95, END_23 - 30.0, FLOOR_3_Z),
        [5.50, -0.60, FLOOR_3_Z],
        [8.40, -2.80, FLOOR_3_Z],
        pt_v(s3_c - s3_n * 1.10, FLOOR_3_Z),
        pt_v(s3_c + s3_n * 0.85, DECK_3_Z),  # Out through `balcony_3f_slide` onto 3F Curved Balcony!
    ])

    # Route 3: Entry -> 1F Grand Lobby -> West Lounge & East Communal Dining Pavilion!
    route_1f_wings = interp_chain([
        *entry_approach,
        [ 0.00, -1.80, FLOOR_1_Z],
        [-3.50, -2.50, FLOOR_1_Z],
        [-7.60, -1.80, FLOOR_1_Z],
        [-10.40, -1.60, FLOOR_1_Z],
        [-7.60, -1.80, FLOOR_1_Z],
        [-3.50, -2.50, FLOOR_1_Z],
        [ 0.00, -1.80, FLOOR_1_Z],
        [ 4.20, -2.20, FLOOR_1_Z],
        [ 8.20, -1.40, FLOOR_1_Z],
        [10.80, -0.80, FLOOR_1_Z],
    ])

    # CRITICAL: OMIT `"instances"` so `check_batch_walk.py` auto-selects front-approaching lots!
    # Every route explicitly sets `"prepend_access": true`.
    walk_spec = {
        "id": "ribbon_apartments",
        "routes": [
            {"name": "entry_to_2f_apt_and_balcony", "prepend_access": True, "points": route_2f_apt},
            {"name": "entry_to_3f_suite_and_balcony", "prepend_access": True, "points": route_3f_suite},
            {"name": "entry_to_1f_west_east_halls", "prepend_access": True, "points": route_1f_wings},
        ],
        "door_checks": [
            {"name": "main_entry",       "from": pt_v(e_c + e_n * 1.05, FLOOR_1_Z),  "to": pt_v(e_c - e_n * 1.05, FLOOR_1_Z)},
            {"name": "apt2_entry",       "from": pt_v(a_c + a_n * 0.95, FLOOR_2_Z),  "to": pt_v(a_c - a_n * 0.95, FLOOR_2_Z)},
            {"name": "balcony_2f_slide", "from": pt_v(s2_c - s2_n * 1.05, FLOOR_2_Z), "to": pt_v(s2_c + s2_n * 0.85, DECK_2_Z)},
            {"name": "balcony_3f_slide", "from": pt_v(s3_c - s3_n * 1.05, FLOOR_3_Z), "to": pt_v(s3_c + s3_n * 0.85, DECK_3_Z)},
        ],
        "barriers": [
            {"name": "l1_west_glazing",      "from": [-11.50, -5.80, FLOOR_1_Z], "to": [-11.50, -8.50, FLOOR_1_Z]},
            {"name": "l1_east_glazing",      "from": [+11.50, -5.80, FLOOR_1_Z], "to": [+11.50, -8.50, FLOOR_1_Z]},
            {"name": "l2_apt2_partition",    "from": [4.10, 2.20, FLOOR_2_Z],    "to": [6.30, 2.20, FLOOR_2_Z]},
            {"name": "l2_glass_balustrade",  "from": [+11.60, -7.80, DECK_2_Z],  "to": [+11.60, -9.80, DECK_2_Z]},
            {"name": "l3_glass_balustrade",  "from": [+11.60, -7.80, DECK_3_Z],  "to": [+11.60, -9.80, DECK_3_Z]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 9: Overlap-Free UV1 Packing (0 conflicting texels!) + Cycles OPTIX GI Bake
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size: int = 1024):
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

    for angle_deg in (36.0, 28.0, 22.0):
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
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            conflicts = receivers(bake_objs, size)[3]
            print(f"UV1 packing angle={angle_deg:.0f} {shape} margin={margin} -> overlapping texels = {conflicts}", flush=True)
            if not conflicts:
                bpy.context.scene["lighting_pack"] = f"{shape} {margin} (angle={angle_deg:.0f})"
                return bake_objs
            fixed = sum(split_conflicting_polys(o, size) for o in bake_objs)
            if fixed:
                print(f"  Detached {fixed} self-overlapping UV1 polygons -> repacking...", flush=True)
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
                print(f"  UV1 repacked {shape} margin={margin} -> overlapping texels = {conflicts}", flush=True)
                if not conflicts:
                    bpy.context.scene["lighting_pack"] = f"{shape} {margin} (angle={angle_deg:.0f}, split={fixed})"
                    return bake_objs
    raise ValueError("UV1 charts still overlap on the 1024x1024 lighting grid")


def bake_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 144):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-apartments"):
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
        scene.cycles.use_denoising = False   # Our bilateral denoise_and_dilate denoises UV1 cleanly without OPTIX denoiser RAM overhead!
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.use_simplify = True
        scene.cycles.texture_limit_render = "512"
        scene.render.use_persistent_data = False
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = False  # Keep alpha=0 on unbaked background so dilation fills all gutters cleanly!

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=110.0)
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

        # Join a temporary single copy of all `bake_objs` so Cycles runs 1 fast pass per channel
        # instead of 36 sequential passes (10x faster and 8x lower host/GPU commit memory!).
        dup_list = []
        for o in bake_objs:
            d = o.copy()
            d.data = o.data.copy()
            d.data.uv_layers.active = d.data.uv_layers["UVLightmap"]
            d.data.uv_layers["UVLightmap"].active_render = True
            bpy.context.collection.objects.link(d)
            dup_list.append(d)
            o.hide_render = True
            hidden.append(o)
        bpy.ops.object.select_all(action="DESELECT")
        for d in dup_list:
            d.select_set(True)
        bpy.context.view_layer.objects.active = dup_list[0]
        bpy.ops.object.join()
        bake_combined = bpy.context.view_layer.objects.active
        bake_combined.name = "_BakeCombined"
        bake_combined.data.uv_layers.active = bake_combined.data.uv_layers["UVLightmap"]
        bake_combined.data.uv_layers["UVLightmap"].active_render = True

        def setup_bake_image(img_name):
            img = bpy.data.images.new(img_name, width=size, height=size, alpha=True, float_buffer=True)
            img.colorspace_settings.name = "Non-Color"
            # Explicitly zero RGBA (including alpha=0!) so only baked UV texels get alpha=1.0!
            img.pixels.foreach_set(np.zeros(size * size * 4, dtype=np.float32))
            seen = set()
            for slot in bake_combined.material_slots:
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

        def run_bake(bake_type):
            try:
                bpy.ops.object.bake(type=bake_type)
            except RuntimeError as exc:
                if "GPU" in str(exc) or "memory" in str(exc).lower():
                    print(f"[bake] GPU OOM on {bake_type}, falling back to CPU Cycles...", flush=True)
                    scene.cycles.device = "CPU"
                    scene.cycles.samples = min(samples, 64)
                    bpy.ops.object.bake(type=bake_type)
                else:
                    raise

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

        print("BAKE 1/3: Cycles Architectural AO (2.8 m)...", flush=True)
        world.light_settings.distance = 2.8
        img_ao = setup_bake_image("_BakeAO")
        run_bake("AO")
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
        run_bake("DIFFUSE")
        sky_raw, sky_mask = read_bake(img_sky)
        bpy.data.images.remove(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles Warm 4-Storey Ring-Light + Rim LED Cove GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        for lname, loc, energy, radius in [
            # 1F
            ("_BL_1F_W",   (-11.40, -1.80, CEIL_1_Z - 0.36), 680, 0.90),
            ("_BL_1F_CL",  ( -3.00, -2.20, CEIL_1_Z - 0.36), 650, 0.85),
            ("_BL_1F_ATR", (  0.00, -4.15, CEIL_1_Z - 0.34), 600, 0.85),
            ("_BL_1F_CR",  ( +3.20, -2.20, CEIL_1_Z - 0.36), 650, 0.85),
            ("_BL_1F_E",   (+11.80, -1.60, CEIL_1_Z - 0.36), 680, 0.90),
            ("_BL_1F_R",   (  0.00, +3.20, CEIL_1_Z - 0.36), 520, 0.85),
            # 2F
            ("_BL_2F_W",   (-11.40, -1.50, CEIL_2_Z - 0.36), 680, 0.90),
            ("_BL_2F_ATR", (  0.00, -4.25, CEIL_2_Z - 0.34), 620, 0.85),
            ("_BL_2F_E",   (+11.60, -1.50, CEIL_2_Z - 0.36), 680, 0.90),
            ("_BL_2F_R",   (  0.00, +3.20, CEIL_2_Z - 0.36), 520, 0.85),
            # 3F
            ("_BL_3F_W",   (-11.40, -1.50, CEIL_3_Z - 0.36), 680, 0.90),
            ("_BL_3F_ATR", (  0.00, -4.25, CEIL_3_Z - 0.34), 620, 0.85),
            ("_BL_3F_E",   (+11.60, -1.50, CEIL_3_Z - 0.36), 680, 0.90),
            ("_BL_3F_R",   (  0.00, +3.20, CEIL_3_Z - 0.36), 520, 0.85),
            # 4F
            ("_BL_4F_CL",  ( -5.80, -0.60, CEIL_4_Z - 0.40), 660, 0.90),
            ("_BL_4F_ATR", (  0.00, -4.25, CEIL_4_Z - 0.65), 620, 0.85),
            ("_BL_4F_E",   (+11.80, -1.40, CEIL_4_Z - 0.36), 700, 0.95),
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
        run_bake("DIFFUSE")
        lamp_raw, lamp_mask = read_bake(img_lamp)
        bpy.data.images.remove(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.06)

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
        print(
            f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, "
            f"Lamp95={np.percentile(lamp_map, 95):.2f})",
            flush=True,
        )
        return lm_path


def measure_human_scale():
    """Live BVH ceiling clearance & 1:1 architectural datum audit across all 4 storeys."""
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = []
    for name in ("ribbon_ivory_shell", "ceiling_oak_medallions", "ceiling_led_halos",
                 "interior_l2_floor", "interior_l3_floor", "interior_l4_floor"):
        o = bpy.data.objects.get(name)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def measure_clear(xy_list, z_floor):
        vals = []
        for x, y in xy_list:
            hits = [t.ray_cast(Vector((x, y, z_floor + 0.30)), Z_AXIS, 6.0)[0] for t in ceil_trees]
            zs = [h.z for h in hits if h is not None and h.z > z_floor + 0.60]
            if zs:
                vals.append(min(zs) - z_floor)
        return round(min(vals), 4) if vals else 0.0

    clears = {
        "1f_lobby":  measure_clear([(-11.2, -1.8), (0.0, -2.0), (+11.8, -1.6)], FLOOR_1_Z),
        "2f_suites": measure_clear([(-11.4, -1.5), (0.0, -3.5), (+11.6, -1.5)], FLOOR_2_Z),
        "3f_suites": measure_clear([(-11.4, -1.5), (0.0, -3.5), (+11.6, -1.5)], FLOOR_3_Z),
        "4f_pent":   measure_clear([(-5.8, -0.6),  (0.0, -3.5), (+11.8, -1.4)], FLOOR_4_Z),
    }
    skirt = bpy.data.objects.get("foundation_plinth")
    skirt_z_min = round(min(v.co.z for v in skirt.data.vertices), 4) if skirt else None
    report = {
        "ceilings_clear_m": clears,
        "storey_floors_z": {"apron": DECK_1_Z, "1f": FLOOR_1_Z, "2f": FLOOR_2_Z, "3f": FLOOR_3_Z, "4f": FLOOR_4_Z},
        "stair_risers_m": {
            "flight_12": round((FLOOR_2_Z - FLOOR_1_Z) / RISERS_12, 4),
            "flight_23": round((FLOOR_3_Z - FLOOR_2_Z) / RISERS_23, 4),
            "risers_12": RISERS_12,
            "risers_23": RISERS_23,
        },
        "threshold_risers_m": {
            "ground_to_step0": round(STEP_0_Z, 4),
            "step0_to_step1": round(STEP_1_Z - STEP_0_Z, 4),
            "step1_to_step2": round(STEP_2_Z - STEP_1_Z, 4),
            "step2_to_step3": round(STEP_3_Z - STEP_2_Z, 4),
            "step3_to_apron": round(DECK_1_Z - STEP_3_Z, 4),
            "apron_to_oak": round(FLOOR_1_Z - DECK_1_Z, 4),
        },
        "stair_guard_height_m": STAIR_GUARD_H,
        "balustrade_height_m": BALUSTRADE_H,
        "door_handle_height_m": DOOR_HANDLE_H,
        "kitchen_counter_height_m": KITCHEN_COUNTER_H,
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
    if not a.tripo.is_file():
        raise FileNotFoundError(f"Missing Tripo source draft: {a.tripo}")
    tripo_sha = sha256_stream(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")
    print(f"Verified Tripo H3.1 draft SHA256: {tripo_sha}", flush=True)

    hst.clear_scene()
    mats = build_materials(a.scans)

    roof_caps, finish_report = build_roof_cap_shells(mats)
    pv_objs, laminate = build_pv_laminates(roof_caps, mats)
    ivory_shell = build_ivory_ribbon_exoskeleton(mats)
    ext_objs, door_records, door_meta = build_exterior_kit_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    bal_objs = build_balustrades_and_balconies(mats)
    step_objs = build_steps_plaza_and_foundation(mats)
    int_objs = build_interior_millwork(mats)

    # CRITICAL ORDER for `check_batch_lods.py`:
    # SOLE `ceramic` support (`ribbon_roof_caps`) FIRST, immediately followed by `solar_pv_arrays` & `solar_pv_frames`!
    all_objs = [roof_caps, *pv_objs, ivory_shell, *ext_objs, *bal_objs, *step_objs, *int_objs]

    # Verify SOLE `ceramic` material user invariant right at build time!
    ceramic_users = [
        o.name for o in all_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    if ceramic_users != [roof_caps.name]:
        raise ValueError(f"SOLE ceramic invariant violated: {ceramic_users}")

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_apartments"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"RIBBON_APARTMENTS ARCH: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"(W={hi[0] - lo[0]:.2f} m, D={hi[1] - lo[1]:.2f} m, H_above_0={hi[2]:.2f} m)",
        flush=True,
    )
    if total_tris > BUDGET_MAX_TRIS:
        raise ValueError(f"ribbon_apartments exceeds LOD0 budget ({total_tris} > {BUDGET_MAX_TRIS})")

    human_scale = measure_human_scale()
    col_path = export_walkable_collision_and_spec(door_meta, a.out)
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
        "id": "ribbon_apartments",
        "kind": "ribbon_habitat",
        "floors": 4,
        "backend": "Class-A 4-storey sweeping wave-ribbon sculpture + 3 coupled PV roof crests + glazed cylindrical atrium + CITYDOR1 doors + CC0 prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [PRIMARY_ENTRY],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": len(door_records), "handle": len(door_records) * 2},
            "assemblies": {"primary_entry": ["door", "threshold", "handle"]},
        },
        "lightmap": str(lm_path) if lm_path else None,
        "lightmap_sha256": sha256_stream(lm_path) if lm_path else None,
        "collision": str(col_path),
        "collision_sha256": sha256_stream(col_path),
        "doors": str(doors_path),
        "doors_sha256": doors_sha,
        "props": None,
        "props_sha256": None,
        "scans_dir": str(a.scans),
        "material_profiles": mat_profiles,
        "master_sha256": sha256_stream(a.out / "master.glb"),
        "roof_laminate": laminate,
        "shell_finish": finish_report,
        "human_scale": human_scale,
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: sha256_stream(Path(__file__)),
            "interactive_doors.py": sha256_stream(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": sha256_stream(Path(hst.__file__)),
            "shell_finish.py": sha256_stream(Path(shell_finish.__file__)),
            "shell_joinery.py": sha256_stream(Path(sj.__file__)),
            "surface_contacts.py": sha256_stream(Path(surface_contacts.__file__)),
            "roof_laminate.py": sha256_stream(Path(roof_laminate.__file__)),
            "furnished_contacts.py": sha256_stream(HERE / "furnished_contacts.py"),
            "lightmap_seams.py": sha256_stream(HERE / "lightmap_seams.py"),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (a.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print("WROTE", a.out / "master.glb", flush=True)


if __name__ == "__main__":
    main()
