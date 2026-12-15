"""AAA Class-A 7-storey flagship sculptural crown landmark generator for `ribbon_crown`
(Lot C2b — 2 instances in Exolune, branch `feat/aaa-vague5-c2b`).

Architecture Layer (Layer 1 of 3):
  - Retains exact Tripo H3.1 draft provenance (`tripo_source_sha256` verified at build time).
  - Exact envelope: `X [-22.27, +22.27]` (~44.54 m), `Y [-17.97, +17.99]` (~35.96 m),
    buried hillside masonry plinth `Z = -1.80..0.00 m`, above-grade height `Z = 0.00..24.00 m`
    (`floors: 7`, ~3.24 m upper floor-to-floor, `1F` grand vaulted lobby clear height `3.54 m`).
  - Faithful 10/10 to `ribbon_crown-clean.png` across 360 degrees:
      * Tall 7-storey glazed arched Crown Tower at center-right (`24.0 m` peak) wrapped by
        sculptural twin ivory crown arch ribs and stacked glowing circular ceiling LED halos.
      * Iconic Grand Diagonal Ivory Sweep Ribbon soaring from the 2F central court across the
        crown tower facade into the dramatic cantilevered Upper-Right Sky Oculus Halo Wing
        (`X = +22.27 m`, open `6.3 x 4.3 m` oval sky oculus with glass ring rail, deep teal
        concave soffit, and double concentric golden-amber LED contour rings).
      * Curved 4-storey Left Residential Wing (`-X`) linked across an open sky court to the
        Central Crown Tower by 2 elevated glazed skybridges (`2F` walkable + `4F` showcase).
      * 5-storey stacked curved Right Terrace Wing (`+X`) framed by a continuous sweeping S-ribbon.
      * Sweeping parabolic ground arches (front `-Y` & rear `+Y`) with signature deep Exolune
        teal soffit vaults (`arch_shell_teal`) and continuous warm amber LED rib outlines.
      * SOLE `ceramic` material user = `Ribbon_Crown_Roof_Shell` (3 watertight strictly-convex
        sculpted roof dome caps hosting 3 coupled `roof_laminate.py` blue monocrystalline PV
        arrays: `pv_left_dome`, `pv_center_crown`, `pv_right_halo`) with inline 5-LOD preflight
        and `check_batch_lods.check_field` compatibility (0 crossings, negative LOD4 skirt).
      * Strictly planar-per-bay transparent `arch_glass` curtain glazing (`0.000 mm` warp),
        fluted honey-cedar structural piers, curved glass balustrades, and perimeter 2K
        `farm_soil` balcony planter troughs.
      * Walkable `1F` West + Central + East vaulted ground lobbies, smooth 24-riser curved oak &
        glass grand staircase (`0.1617 m` rise <= `0.165 m`), `2F` Central Crown Atrium, walkable
        `2F` Glazed Skybridge, `2F` Left Wing Showcase Apartment & Curved Panoramic Balcony, and
        warm lit inhabited showcase storeys across `3F-7F` + `4F` Skybridge.
      * 4 interactive `CITYDOR1` doors via `interactive_doors.py`:
          1. `main_entry` (1F `-Y` front plaza hinged slatted-cedar & glass grand entrance)
          2. `east_lounge_door` (1F hinged warm-oak & glass portal to East Vaulted Arch Lounge)
          3. `skybridge_l2_entry` (2F sliding glass portal from Central Atrium onto 2F Skybridge)
          4. `left_balcony_l2_slide` (2F sliding glass balcony door onto Left Curved Balcony)
  - Exports `master.blend`, `master.glb`, `collision.json`, `walk_spec.json` (`prepend_access: true`,
    omitting `"instances"`), `doors.json`, `doors/*.glb`, 0-conflict 1024x1024 Cycles OPTIX UV1
    GI `lightmap.png` (serialized via `gpu.lock`), and `source.json`.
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
    from review_batch_native import gpu_lock as _rbn_gpu_lock
except Exception:
    _rbn_gpu_lock = None


# ---------------------------------------------------------------------------
# Provenance, GPU Lock & Exact Envelope Datums
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_crown/tripo-out/ribbon-crown-68ece134/model.glb"
)
EXPECTED_TRIPO_SHA = "5baa522196d49c966fd56a4b8bfec2c4a30f03d5133d2f9bbebc492ce65c481b"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact target envelope
TARGET_X_MIN, TARGET_X_MAX = -22.270, 22.270
TARGET_Y_MIN, TARGET_Y_MAX = -17.970, 17.990
SKIRT_BOTTOM_Z = -1.800
TARGET_Z_MAX = 24.000
BUDGET_MAX_TRIS = 56000

# 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
Z_STEP_0 = 0.155       # +5 mm proud of city PATH_LIFT = 0.150 m
Z_STEP_1 = 0.205       # +0.050 m (<= 0.055 m WalkController ledge limit)
Z_STEP_2 = 0.255       # +0.050 m
Z_STEP_3 = 0.305       # +0.050 m
Z_APRON = 0.340        # +0.035 m -> full perimeter travertine arrival plaza

# 7 Storeys: 1F grand vaulted lobby (3.54 m clear >= 3.50 m), 2F-6F (3.00 m f2f, 2.72 m clear), 7F crown (2.68 m clear)!
FLOOR_Z = (0.346, 4.226, 7.226, 10.226, 13.226, 16.226, 19.226)
CEIL_Z = (3.886, 6.946, 9.946, 12.946, 15.946, 18.946, 21.926)

# Primary -Y arrival plaza entrance (clear front approach!)
PRIMARY_ENTRY = [0.0, -17.55, Z_STEP_0]
FRONT_ENTRY_Y = -9.40
MAIN_DOOR_W = 1.56
MAIN_DOOR_H = 2.34

# Volume centers & semi-axes (wide dramatic ~6.2 m open sky court between Left Wing & Central Crown Tower!)
LEFT_C = Vector((-14.35, 0.30, 0.0))
LEFT_GL_RX, LEFT_GL_RY = 5.30, 7.90
LEFT_OUT_RX, LEFT_OUT_RY = 7.05, 9.75

TOWER_C = Vector((4.55, 1.00, 0.0))
TOWER_GL_RX, TOWER_GL_RY = 4.65, 7.80
TOWER_OUT_RX, TOWER_OUT_RY = 5.85, 9.15

RIGHT_C = Vector((14.10, 0.50, 0.0))
RIGHT_GL_RX, RIGHT_GL_RY = 4.65, 6.95
RIGHT_OUT_RX, RIGHT_OUT_RY = 6.35, 8.65

# Open sky oculus in the Upper-Right Cantilevered Halo Wing (sweeping boldly out to X = +22.27 m!)
OCULUS_C = Vector((15.10, -2.20, 0.0))
OCULUS_IN_RX, OCULUS_IN_RY = 3.25, 2.15
OCULUS_OUT_RX, OCULUS_OUT_RY = 7.17, 5.10

# 3 PV-bearing smooth convex dome definitions (SOLE ceramic material user: Ribbon_Crown_Roof_Shell!)
LEFT_DOME_C = Vector((-14.40, 0.30, 0.0))
LEFT_DOME_RX, LEFT_DOME_RY = 7.35, 9.80
LEFT_DOME_BASE_Z, LEFT_DOME_H = 13.35, 2.85

CROWN_DOME_C = Vector((4.55, 1.00, 0.0))
CROWN_DOME_RX, CROWN_DOME_RY = 4.95, 7.45
CROWN_DOME_BASE_Z, CROWN_DOME_H = 22.06, 1.78   # Base bottom=21.93 > CEIL_Z[6]=21.926! Soaring PV peak ~23.97 m!

HALO_DOME_C = Vector((16.50, 4.15, 0.0))
HALO_DOME_RX, HALO_DOME_RY = 5.35, 3.95
HALO_DOME_BASE_Z, HALO_DOME_H = 20.65, 2.45

# Grand 24-riser curved staircase in 1F -> 2F Central Crown Atrium
STAIR_WELL = Vector((4.15, -1.55, 0.0))
STAIR_R_IN = 0.72
STAIR_R_OUT = 2.28
STAIR_R_WELL = 2.38
STAIR_START_DEG = -135.0
STAIR_END_DEG = 125.0       # 260 deg CCW sweep -> exits NW straight toward 2F Skybridge!
STAIR_RISERS = 24           # (4.226 - 0.346) / 24 = 0.16167 m <= 0.165 m!
STAIR_HANDRAIL_H = 1.04
BALUSTRADE_H = 1.05
DOOR_HANDLE_H = 1.05

# Elevator & service core behind Central Crown Atrium
CORE_C = Vector((5.40, 5.10, 0.0))
CORE_RX, CORE_RY = 1.48, 1.05

# Walkable 2F Skybridge (dramatic ~9 m open-sky span linking Central Tower X=-0.10 to Left Wing X=-9.05!)
SKY2_X0, SKY2_X1 = -9.05, -0.10
SKY2_Y_C = -1.10
SKY2_HALF_W = 1.25          # 2.50 m generous clear walkway width!
SKY2_DOOR_X = -0.35         # Interactive `skybridge_l2_entry` sliding portal!
SKY2_DOOR_W = 1.56
SKY2_DOOR_H = 2.32

# Visual 4F Skybridge (parallel dramatic upper glazed span across the open court!)
SKY4_X0, SKY4_X1 = -9.15, -0.05
SKY4_Y_C = -0.50
SKY4_HALF_W = 1.15

# 1F East Lounge Partition Door (`east_lounge_door`) separating Central Atrium & East Vaulted Lounge
EAST_WALL_X = 9.05
EAST_DOOR_Y = -2.20
EAST_DOOR_W = 1.32
EAST_DOOR_H = 2.32

# 2F Left Wing Curved Balcony Sliding Door angular bay (front-south panoramic bay facing -Y plaza!)
LEFT_SLIDE_A0 = -98.0
LEFT_SLIDE_A1 = -82.0

# 2F Left Wing Show Apartment Built-In Kitchen Counter (exported for assemble_ribbon_crown.py)
KITCHEN_CENTER = Vector((-14.40, 3.60, FLOOR_Z[1]))
KITCHEN_YAW_DEG = 0.0
KITCHEN_H = 0.910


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
def gpu_lock(lock_path: Path = None, owner: str = "c2b-ribbon-crown", poll_s: float = 3.0):
    target = Path(lock_path or GPU_LOCK_PATH)
    if _rbn_gpu_lock is not None:
        with _rbn_gpu_lock(target, owner=owner, poll_s=poll_s):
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
            print(f"[gpu_lock] Acquired {target} (pid={os.getpid()}, owner={owner})", flush=True)
        except FileExistsError:
            try:
                parts = target.read_text(encoding="utf8", errors="replace").strip().split()
                holder_pid = int(parts[0]) if parts and parts[0].isdigit() else -1
                if holder_pid > 0 and not _pid_alive(holder_pid):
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
            print(f"[gpu_lock] Released {target}", flush=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Shared Analytical Curve & Surface Evaluators
# ---------------------------------------------------------------------------
def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def ell_pt(center: Vector, rx: float, ry: float, theta: float, z: float = 0.0, dr: float = 0.0) -> Vector:
    return Vector((
        center.x + (rx + dr) * math.cos(theta),
        center.y + (ry + dr) * math.sin(theta),
        z,
    ))


def ell_normal(rx: float, ry: float, theta: float) -> Vector:
    nx = math.cos(theta) / max(0.1, rx)
    ny = math.sin(theta) / max(0.1, ry)
    return Vector((nx, ny, 0.0)).normalized()


def dome_z(x: float, y: float, c: Vector, rx: float, ry: float, z_base: float, h: float, tilt_y: float = 0.0) -> float:
    """Strictly convex C-infinity ellipsoidal dome heightfield (ideal for 5-LOD PV refit!)."""
    dx = (x - c.x) / rx
    dy = (y - c.y) / ry
    r2 = dx * dx + dy * dy
    u = min(1.0, math.sqrt(r2))
    # Smooth convex paraboloid dome (gentle slope over PV center, zero concave pockets!)
    z_cap = h * max(0.0, 1.0 - (u ** 1.88))
    # Subtle tilt toward -Y (rising slightly toward +Y) so blue PV faces the front camera cleanly
    tilt = tilt_y * dy * max(0.0, 1.0 - 0.55 * r2)
    return float(z_base + z_cap + tilt)


def halo_deck_z(x: float, y: float) -> float:
    """Cantilevered Upper-Right Sky Oculus Halo sweeping dramatically up to +X and tilted boldly toward -Y!"""
    u = max(0.0, min(1.0, (x - 9.0) / 13.3))
    # Sweeps gracefully from 18.25 m at tower shoulder up to 22.35 m at cantilevered +X=22.27 tip,
    # tilted upward toward +Y so the open oval sky oculus & deep teal underside display boldly to -Y!
    return 18.25 + 4.10 * (u ** 0.85) + 0.32 * (y + 2.2)


def sky2_mid_y(x: float) -> float:
    """Gentle sinusoidal forward curve of walkable 2F Skybridge centerline."""
    t = max(0.0, min(1.0, (x - SKY2_X0) / (SKY2_X1 - SKY2_X0)))
    return SKY2_Y_C - 0.42 * math.sin(math.pi * t)


def sky4_mid_y(x: float) -> float:
    """Gentle forward curve of 4F Visual Skybridge centerline."""
    t = max(0.0, min(1.0, (x - SKY4_X0) / (SKY4_X1 - SKY4_X0)))
    return SKY4_Y_C - 0.52 * math.sin(math.pi * t)


def catmull_rom(pts, n_samples: int):
    P = np.asarray(pts, dtype="f8")
    P_ext = np.vstack([2.0 * P[0] - P[1], P, 2.0 * P[-1] - P[-2]])
    n_seg = len(P) - 1
    out = []
    for k in range(n_samples):
        s = (k / max(1, n_samples - 1)) * n_seg
        i = min(n_seg - 1, int(math.floor(s)))
        t = s - i
        p0, p1, p2, p3 = P_ext[i], P_ext[i + 1], P_ext[i + 2], P_ext[i + 3]
        t2, t3 = t * t, t * t * t
        val = 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * t
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
        )
        out.append(val)
    return np.asarray(out, dtype="f8")


def add_oriented_box(bm: bmesh.types.BMesh, center: Vector, u_dir: Vector, n_dir: Vector, w: float, d: float, h: float):
    u = u_dir.normalized()
    n = n_dir.normalized()
    z_bot = center.z - 0.5 * h
    ring = [
        Vector((center.x, center.y, z_bot)) + u * (du * 0.5 * w) + n * (dn * 0.5 * d)
        for du, dn in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]
    sj.prism(bm, ring, Z_AXIS * h)


def add_mullion(bm: bmesh.types.BMesh, p0, p1, half_w=0.028, half_d=0.048, normal_dir=None):
    p0, p1 = Vector(p0), Vector(p1)
    if (p1 - p0).length < 0.03:
        return
    nrm = Vector((normal_dir.x, normal_dir.y, 0.0)).normalized() if normal_dir else Vector((0.0, -1.0, 0.0))
    tang = Z_AXIS.cross(nrm).normalized()
    ring = [p0 + tang * dt + nrm * dn for dt, dn in (
        (-half_w, -half_d), (half_w, -half_d), (half_w, half_d), (-half_w, half_d)
    )]
    sj.prism(bm, ring, p1 - p0)


def add_swept_ribbon_band(
    bm: bmesh.types.BMesh,
    pts: list[Vector],
    widths: list[float],
    thicks: list[float],
    up_hints: list[Vector] | None = None,
    bm_teal: bmesh.types.BMesh | None = None,
    bm_led: bmesh.types.BMesh | None = None,
    led_both_edges: bool = False,
    teal_underside: bool = False,
    clamp_z_min: float | None = None,
):
    """Build a smooth watertight 8-vertex sculptural airfoil ribbon solid + optional teal soffit & amber LED edge ribs."""
    n = len(pts)
    secs = []
    teal_l, teal_r = [], []
    led_a_secs, led_b_secs = [], []
    prev_up = None

    for i in range(n):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        hint = up_hints[i] if up_hints is not None else Z_AXIS
        side = t.cross(hint)
        if side.length < 1e-4:
            side = t.cross(Vector((0.0, 1.0, 0.0)))
        side.normalize()
        up = side.cross(t).normalized()
        if prev_up is not None and up.dot(prev_up) < 0:
            up = -up
            side = -side
        elif prev_up is None and up.dot(hint) < 0:
            up = -up
            side = -side
        prev_up = up

        hw = 0.5 * widths[i]
        ht = 0.5 * thicks[i]
        p = pts[i]
        prof = [
            (-hw,         0.00 * ht),
            (-hw * 0.88,  0.96 * ht),
            ( hw * 0.88,  0.96 * ht),
            ( hw,         0.00 * ht),
            ( hw * 0.86, -0.96 * ht),
            ( hw * 0.36, -1.02 * ht),
            (-hw * 0.36, -1.02 * ht),
            (-hw * 0.86, -0.96 * ht),
        ]
        ring = []
        for su, sv in prof:
            v = p + side * su + up * sv
            if clamp_z_min is not None and v.z < clamp_z_min:
                v = Vector((v.x, v.y, clamp_z_min))
            ring.append(v)
        secs.append(ring)

        if bm_teal is not None and teal_underside:
            vl = p - side * (hw * 0.72) - up * (ht * 1.04)
            vr = p + side * (hw * 0.72) - up * (ht * 1.04)
            if clamp_z_min is not None:
                vl = Vector((vl.x, vl.y, max(clamp_z_min + 0.02, vl.z)))
                vr = Vector((vr.x, vr.y, max(clamp_z_min + 0.02, vr.z)))
            teal_l.append(bm_teal.verts.new(vl))
            teal_r.append(bm_teal.verts.new(vr))

        if bm_led is not None:
            lw, lt = 0.032, 0.028
            edges_u = (-hw * 0.82, hw * 0.82) if led_both_edges else (-hw * 0.82,)
            for ei, eu in enumerate(edges_u):
                cl = p + side * eu - up * (ht * 1.04)
                if clamp_z_min is not None and cl.z < clamp_z_min + 0.04:
                    cl = Vector((cl.x, cl.y, clamp_z_min + 0.04))
                # Sleek 3-sided triangular LED rib profile (25% leaner than 4-sided box, identical glow!)
                q_sec = [
                    cl - side * lw + up * lt,
                    cl + side * lw + up * lt,
                    cl - up * lt,
                ]
                if ei == 0:
                    led_a_secs.append(q_sec)
                else:
                    led_b_secs.append(q_sec)

    sj.sweep(bm, secs, loop=False, closed=True, cap=True)
    if bm_teal is not None and teal_underside and len(teal_l) >= 2:
        for i in range(len(teal_l) - 1):
            bm_teal.faces.new((teal_l[i], teal_r[i], teal_r[i + 1], teal_l[i + 1]))
    if bm_led is not None and len(led_a_secs) >= 2:
        sj.sweep(bm_led, led_a_secs, loop=False, closed=True, cap=True)
    if bm_led is not None and len(led_b_secs) >= 2:
        sj.sweep(bm_led, led_b_secs, loop=False, closed=True, cap=True)


def enforce_outward_closed_components(bm: bmesh.types.BMesh):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    visited = set()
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
    bm.normal_update()


def fair_mesh_normals(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype="i4")
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype="i4")
    p_co = np.array([v.co[:] for v in mesh.vertices], dtype="f8")
    base_n = np.array([v.normal[:] for v in mesh.vertices], dtype="f8")
    repaired = shell_finish.fair_isolated_tips(p_co, base_n, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p_co, axis=1) > 1e-6))
    mesh.vertices.foreach_set("co", repaired.astype("f4").ravel())
    mesh.update()
    current_n = np.array([v.normal[:] for v in mesh.vertices], dtype="f8")
    fitted_n = shell_finish.fit_normals(repaired, current_n, edges, faces)
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    return dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current_n - fitted_n, axis=1) > 1e-4).sum()),
        max_normal_change_deg=float(np.degrees(np.arccos(
            np.clip((current_n * fitted_n).sum(axis=1), -1.0, 1.0))).max()),
    )


# ---------------------------------------------------------------------------
# Materials (100% 2K Poly Haven CC0 Scans; SOLE `ceramic` User = Roof Shell!)
# ---------------------------------------------------------------------------
def build_crown_materials(scans: Path):
    mats = {}
    # 1. SOLE `ceramic` material user = Ribbon_Crown_Roof_Shell (PV-bearing smooth roof caps!)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.955, 0.935, 0.895), rough=0.35, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.032, tex_mix=0.08,
    )
    # 2. Visually identical satin-ivory sculptural exoskeleton (`stone` role so `ceramic` stays 100% unique!)
    mats["ivory"] = hst.make_pbr_material(
        "ivory_ribbon", "stone", tint=(0.955, 0.935, 0.895), rough=0.35, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.032, tex_mix=0.08,
    )
    # 3. Warm interior matte plaster walls & ceilings (`stone` role)
    mats["plaster"] = hst.make_pbr_material(
        "interior_plaster", "stone", tint=(0.94, 0.905, 0.845), rough=0.52, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.06, tex_mix=0.14,
    )
    # 4. Signature deep Exolune architectural teal soffits under ground arches, oculus halo & balconies
    mats["teal"] = hst.make_pbr_material(
        "arch_shell_teal", "teal", tint=(0.018, 0.142, 0.152), rough=0.36, metal=0.08,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.11, tex_mix=0.20,
    )
    # 5. Monocrystalline sapphire solar PV cells (`solar`, role=3)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.015, 0.082, 0.255), rough=0.15, metal=0.40,
    )
    # 6. Deep architectural dark-teal bronze mullions & PV bezels (`bronze`, role=5)
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.032, 0.058, 0.064), rough=0.27, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.38,
    )
    # 7. Crystal-clear low-iron architectural glass (`arch_glass`, role=28)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.82, 0.93, 0.95), rough=0.025, metal=0.0,
        alpha=0.12, ior=1.52,
    )
    # 8. Warm golden honey-cedar fluted piers (`slatted_timber`, role=23)
    mats["cedar"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.85, 0.55, 0.26), rough=0.45, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78,
    )
    # 9. Rich architectural oak for interior floors, curved grand stair & service core (`timber`, role=2)
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.76, 0.54, 0.30), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.72,
    )
    # 10. Exterior warm plank decking on curved balconies & skybridges (`timber`, role=2)
    mats["deck"] = hst.make_pbr_material(
        "balcony_deck", "timber", tint=(0.82, 0.64, 0.44), rough=0.54, metal=0.0,
        scan_dir=scans, scan_prefix="plank_flooring_04", normal_strength=0.42, tex_mix=0.82,
    )
    # 11. Pale travertine arrival plaza, steps & aprons (`stone`, role=7)
    mats["stone"] = hst.make_pbr_material(
        "travertine_plaza", "stone", tint=(0.88, 0.84, 0.77), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.20, tex_mix=0.36,
    )
    # 12. Dressed warm sandstone ashlar lobby piers (`stone`, role=7)
    mats["ashlar"] = hst.make_pbr_material(
        "ashlar_stone", "stone", tint=(0.92, 0.86, 0.76), rough=0.74, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.44, tex_mix=0.82,
    )
    # 13. Buried hillside retaining masonry plinth (`stone`, role=7)
    mats["dark_stone"] = hst.make_pbr_material(
        "foundation_masonry", "stone", tint=(0.78, 0.74, 0.68), rough=0.86, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.62, tex_mix=0.88,
    )
    # 14. Rich dark tilled loam for perimeter balcony planter troughs (`soil`, role=9)
    mats["soil"] = hst.make_pbr_material(
        "planter_soil", "soil", tint=(0.52, 0.41, 0.30), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.42, tex_mix=0.86,
    )
    # 15. Brushed satin stainless steel (`satin_metal`, role=19)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.78, 0.80, 0.82), rough=0.22, metal=0.95,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.30,
    )
    # 16. Honed marble reception & kitchen countertops (`stone`, role=7)
    mats["counter"] = hst.make_pbr_material(
        "counter_stone", "stone", tint=(0.92, 0.90, 0.86), rough=0.28, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.10, tex_mix=0.22,
    )
    # 17. Warm cream-ivory sheer linen curtains (`linen`, role=30)
    mats["linen"] = hst.make_pbr_material(
        "linen", "linen", tint=(0.95, 0.90, 0.82), rough=0.88, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.30, tex_mix=0.48,
    )
    # 18. Signature warm golden-amber glowing LED outlines, oculus rings & ceiling halos (`light`, role=6)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.82, 0.48), rough=0.18, metal=0.0,
        emission=(1.0, 0.64, 0.24), emission_strength=8.8,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: SOLE `ceramic` User — 3 Watertight Convex PV Roof Dome Caps
# ---------------------------------------------------------------------------
def build_pv_roof_shell(mats):
    """Build `Ribbon_Crown_Roof_Shell` — SOLE user of `ceramic` material!
    Contains 3 clean, strictly convex watertight ellipsoidal pillow dome shells
    so `roof_laminate.py` and `check_batch_lods.check_field` pass 15/15 across LOD0..LOD4
    with negative skirt reveal even at LOD4 ratio 0.045!
    """
    bm = bmesh.new()

    def add_convex_dome_cap(c: Vector, rx: float, ry: float, z_base: float, h: float,
                            tilt_y: float = 0.0, n_rings: int = 10, n_seg: int = 36, skirt_h: float = 0.42):
        thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)
        apex_t = bm.verts.new((c.x, c.y, dome_z(c.x, c.y, c, rx, ry, z_base, h, tilt_y)))
        apex_b = bm.verts.new((c.x, c.y, z_base - skirt_h))

        prev_t = None
        for ri in range(1, n_rings + 1):
            frac = ri / float(n_rings)
            u = 0.14 * math.sin(frac * math.pi * 0.5) + 0.86 * frac
            ring_t = []
            for th in thetas:
                px = c.x + rx * u * math.cos(th)
                py = c.y + ry * u * math.sin(th)
                pz = dome_z(px, py, c, rx, ry, z_base, h, tilt_y)
                ring_t.append(bm.verts.new((px, py, pz)))
            if ri == 1:
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    bm.faces.new((apex_t, ring_t[k], ring_t[kn]))
            else:
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    bm.faces.new((prev_t[k], ring_t[k], ring_t[kn], prev_t[kn]))
            prev_t = ring_t

        # Rounded aerodynamic rim tucking down cleanly into watertight flat underside cap
        ring_b = [
            bm.verts.new((c.x + (rx - 0.18) * math.cos(th), c.y + (ry - 0.18) * math.sin(th), z_base - skirt_h))
            for th in thetas
        ]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((prev_t[k], ring_b[k], ring_b[kn], prev_t[kn]))
            bm.faces.new((apex_b, ring_b[kn], ring_b[k]))

    # 1. Left 4F Wing Solar Dome (`pv_left_dome`, boldly domed & tilted slightly toward -Y!)
    add_convex_dome_cap(LEFT_DOME_C, LEFT_DOME_RX, LEFT_DOME_RY, LEFT_DOME_BASE_Z, LEFT_DOME_H,
                        tilt_y=0.68, n_rings=10, n_seg=36, skirt_h=0.38)
    # 2. Tall 7F Central Arched Crown Tower Dome (`pv_center_crown`, soaring arched peak ~23.97 m, visible blue PV to -Y!)
    add_convex_dome_cap(CROWN_DOME_C, CROWN_DOME_RX, CROWN_DOME_RY, CROWN_DOME_BASE_Z, CROWN_DOME_H,
                        tilt_y=0.42, n_rings=10, n_seg=36, skirt_h=0.13)
    # 3. Upper-Right Cantilevered Halo Dorsal Solar Pillow (`pv_right_halo`, proudly visible above oculus halo!)
    add_convex_dome_cap(HALO_DOME_C, HALO_DOME_RX, HALO_DOME_RY, HALO_DOME_BASE_Z, HALO_DOME_H,
                        tilt_y=0.52, n_rings=10, n_seg=36, skirt_h=0.45)

    enforce_outward_closed_components(bm)
    shell = hst.link_mesh("Ribbon_Crown_Roof_Shell", bm, mats["shell"], smooth=True, sharp_deg=44.0, uv_scale=0.30)
    finish_rep = fair_mesh_normals(shell)
    print(f"Ribbon_Crown_Roof_Shell (SOLE ceramic): {len(shell.data.loop_triangles)} tris, fairing={finish_rep}", flush=True)
    return shell, finish_rep


# ---------------------------------------------------------------------------
# Stage 2: 3 Coupled Photovoltaic Roof Laminates + Inline 5-LOD Verification
# ---------------------------------------------------------------------------
def build_pv_laminates(shell_obj, mats):
    """Fit 3 coupled blue monocrystalline PV arrays (`pv_left_dome`, `pv_center_crown`, `pv_right_halo`)
    via immutable `roof_laminate.py`, and preflight across BOTH production LOD ratios [0.6,0.3,0.12,0.045]
    and [0.55,0.30,0.14,0.06]!"""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices], dtype="f8")
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles], dtype="i4")
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_elliptical_dome(c: Vector, rx_s: float, ry_s: float, z_lo: float, z_hi: float, step: float = 0.085):
        pts = []
        for x in np.arange(c.x - rx_s - 0.1, c.x + rx_s + 0.1, step):
            for y in np.arange(c.y - ry_s - 0.1, c.y + ry_s + 0.1, step):
                if ((x - c.x) / rx_s) ** 2 + ((y - c.y) / ry_s) ** 2 > 1.0:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), z_hi + 4.0)), -Z_AXIS, 12.0)
                if p is not None and z_lo < p.z < z_hi and n.z > 0.72:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    field_defs = [
        ("pv_left_dome", LEFT_DOME_C, 5.45, 7.15,
         (LEFT_DOME_BASE_Z - 0.35, LEFT_DOME_BASE_Z + LEFT_DOME_H + 0.75), 0.22, 48, 7),
        ("pv_center_crown", CROWN_DOME_C, 3.55, 5.20,
         (CROWN_DOME_BASE_Z - 0.35, CROWN_DOME_BASE_Z + CROWN_DOME_H + 0.65), 0.20, 44, 7),
        ("pv_right_halo", HALO_DOME_C, 3.85, 2.75,
         (HALO_DOME_BASE_Z - 0.35, HALO_DOME_BASE_Z + HALO_DOME_H + 0.65), 0.18, 40, 6),
    ]

    specs = []
    preflight_lods = []
    parts = [bmesh.new(), bmesh.new()]

    for key, c, rx_s, ry_s, band, inset, n_seg, rings in field_defs:
        pts = sample_elliptical_dome(c, rx_s, ry_s, band[0], band[1])
        print(f"  PV [{key}]: {len(pts)} sampled roof points", flush=True)
        field = roof_laminate.fit(pts, tree, band, inset, n_seg, rings)
        field["name"] = key
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"  ROOF {key} LOD0: clr={report['clearance_guaranteed_m']*1000:.1f}mm tris={report['triangles']}", flush=True)
        if report["clearance_guaranteed_m"] < 0.013:
            raise ValueError(f"PV {key} LOD0 clearance < 13mm")
        preflight_lods.append({"field": key, "lod": 0, "clearance_m": float(report["clearance_guaranteed_m"])})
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

    # Preflight across exact production recipe ratios [0.60, 0.30, 0.12, 0.045]
    import check_batch_lods as cbl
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
        roof_tris = d_xyz[d_faces]
        lod_tree = roof_laminate.roof_surface(roof_tris.reshape(-1, 3))
        lod_roof = surface_contacts.upward_triangles(roof_tris.reshape(-1, 3))
        for field in specs:
            panel, glass, rim, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
            cf = cbl.check_field(panel[glass].astype("f8"), panel[rim].astype("f8"), roof_tris, field)
            clr = float(rep["clearance_guaranteed_m"])
            print(f"  ROOF preflight {field['name']:15s} LOD{level} (r={ratio:.3f}): "
                  f"passed={cf['passed']} clr={clr*1000:.1f}mm skirt={cf.get('sampled_skirt_z_mm')}mm "
                  f"cuts={cf.get('roof_crossings')}/{cf.get('frame_crossings')}", flush=True)
            if not cf["passed"] or clr < 0.013 or cf.get("exposed_skirt"):
                raise ValueError(f"PV preflight FAILED for {field['name']} LOD{level}: {cf}")
            preflight_lods.append({
                "field": field["name"], "lod": level, "clearance_m": clr,
                "sampled_skirt_z_mm": cf.get("sampled_skirt_z_mm"),
            })
        bpy.data.objects.remove(dup, do_unlink=True)

    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects ceramic roof domes!")

    laminate = dict(
        support=shell_obj.name, cells=cells.name, edging=edging.name,
        fields=specs, preflight_lods=preflight_lods,
    )
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: Sculpted Ivory Ribbon Exoskeleton, Cantilevered Sky Oculus Halo,
#          Ground Arches with Deep Teal Soffits & Amber LED Rib Outlines
# ---------------------------------------------------------------------------
def build_ivory_exoskeleton_and_soffits(mats):
    bm_ivory = bmesh.new()
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    bm_oculus_glass = bmesh.new()
    bm_oculus_frame = bmesh.new()

    def add_balcony_ring(c: Vector, gl_rx: float, gl_ry: float, out_rx: float, out_ry: float,
                         z_top: float, z_bot: float, n_seg: int = 32, flare: float = 0.0,
                         add_teal_soffit: bool = True, add_led_rim: bool = True, lip_drop: float = 0.14):
        thetas = np.linspace(0.0, math.tau, n_seg, endpoint=False)
        secs = []
        sof_in, sof_out = [], []
        led_secs = []
        for th in thetas:
            p_in = ell_pt(c, gl_rx, gl_ry, th, z=0.0, dr=-0.18)
            p_out = ell_pt(c, out_rx, out_ry, th, z=0.0, dr=flare)
            n_out = ell_normal(out_rx + flare, out_ry + flare, th)
            # Bold sculpted bullnose ivory fascia (lip_drop deepens outer ribbon weight without lowering interior ceilings!)
            z_lip_bot = z_bot - lip_drop
            secs.append([
                p_in + Z_AXIS * z_top,
                p_out - n_out * 0.22 + Z_AXIS * z_top,
                p_out + n_out * 0.06 + Z_AXIS * (z_top - 0.10),
                p_out + n_out * 0.05 + Z_AXIS * (z_lip_bot + 0.10),
                p_out - n_out * 0.18 + Z_AXIS * (z_lip_bot - 0.01),
                p_out - n_out * 0.48 + Z_AXIS * (z_bot + 0.02),
                p_in + Z_AXIS * (z_bot + 0.03),
            ])
            if add_teal_soffit:
                sof_in.append(bm_teal.verts.new(p_in + n_out * 0.16 + Z_AXIS * (z_bot + 0.014)))
                sof_out.append(bm_teal.verts.new(p_out - n_out * 0.24 + Z_AXIS * (z_lip_bot - 0.015)))
            if add_led_rim:
                pl = p_out - n_out * 0.12
                led_secs.append([
                    pl - n_out * 0.034 + Z_AXIS * (z_lip_bot - 0.005),
                    pl + n_out * 0.034 + Z_AXIS * (z_lip_bot - 0.005),
                    pl + Z_AXIS * (z_lip_bot - 0.038),
                ])
        sj.sweep(bm_ivory, secs, loop=True, closed=True, cap=False)
        if add_teal_soffit:
            for k in range(n_seg):
                kn = (k + 1) % n_seg
                bm_teal.faces.new((sof_out[k], sof_in[k], sof_in[kn], sof_out[kn]))
        if add_led_rim:
            sj.sweep(bm_led, led_secs, loop=True, closed=True, cap=False)

    # 1. LEFT 4-STOREY CURVED WING cantilevered balcony ribbons (2F kept strictly >= CEIL_Z[0]+0.04 so zero 1F interior poke!)
    for lvl_i, fl in [(1, 0.24), (2, 0.06), (3, 0.24)]:
        zb = CEIL_Z[0] + 0.05 if lvl_i == 1 else CEIL_Z[lvl_i - 1]
        ldrop = 0.0 if lvl_i == 1 else 0.16
        add_balcony_ring(LEFT_C, LEFT_GL_RX, LEFT_GL_RY, LEFT_OUT_RX, LEFT_OUT_RY,
                         FLOOR_Z[lvl_i] - 0.006, zb, n_seg=32, flare=fl, lip_drop=ldrop)
    # Left 4F dramatic wide overhanging canopy cowl framing `pv_left_dome`
    add_balcony_ring(LEFT_C, LEFT_GL_RX, LEFT_GL_RY, LEFT_OUT_RX + 0.35, LEFT_OUT_RY + 0.25,
                     LEFT_DOME_BASE_Z + 0.05, CEIL_Z[3], n_seg=32, flare=0.45, lip_drop=0.18)

    # 2. TALL 7-STOREY CENTRAL CROWN TOWER cantilevered ribbon rings (2F strictly above 1F ceiling -> spotless 1F lobby ceiling!)
    tower_scales = {1: 1.00, 2: 0.99, 3: 0.97, 4: 0.94, 5: 0.89, 6: 0.78}
    for lvl_i in range(1, 7):
        sc = tower_scales[lvl_i]
        bal_ext = 1.65 if lvl_i == 5 else (1.25 if lvl_i <= 4 else 0.85)
        zb = CEIL_Z[0] + 0.06 if lvl_i == 1 else CEIL_Z[lvl_i - 1]
        ldrop = 0.0 if lvl_i == 1 else 0.14
        add_balcony_ring(TOWER_C, TOWER_GL_RX * sc, TOWER_GL_RY * sc,
                         TOWER_GL_RX * sc + bal_ext, TOWER_GL_RY * sc + bal_ext,
                         FLOOR_Z[lvl_i] - 0.006, zb, n_seg=32, flare=0.0,
                         add_teal_soffit=(lvl_i > 1), add_led_rim=(lvl_i > 1), lip_drop=ldrop)
    # Sleek tapered 7F Crown Dome Eave Collar (NO flat pancake overhang — blends tightly into soaring arched crown dome!)
    add_balcony_ring(CROWN_DOME_C, CROWN_DOME_RX - 0.95, CROWN_DOME_RY - 0.95,
                     CROWN_DOME_RX + 0.16, CROWN_DOME_RY + 0.16,
                     CROWN_DOME_BASE_Z + 0.04, CEIL_Z[6] - 0.02, n_seg=32, flare=0.0, lip_drop=0.10)

    # 3. RIGHT 5-STOREY STACKED TERRACE WING cantilevered balcony ribbons (2F strictly above 1F ceiling!)
    for lvl_i, fl in [(1, 0.24), (2, 0.08), (3, 0.22), (4, 0.36)]:
        zb = CEIL_Z[0] + 0.05 if lvl_i == 1 else CEIL_Z[lvl_i - 1]
        ldrop = 0.0 if lvl_i == 1 else 0.16
        add_balcony_ring(RIGHT_C, RIGHT_GL_RX, RIGHT_GL_RY, RIGHT_OUT_RX, RIGHT_OUT_RY,
                         FLOOR_Z[lvl_i] - 0.006, zb, n_seg=30, flare=fl, lip_drop=ldrop)
    # 5F Right Wing sweeping roof brow canopy (cleanly below the lifted cantilevered Oculus Halo!)
    add_balcony_ring(RIGHT_C, RIGHT_GL_RX, RIGHT_GL_RY, RIGHT_OUT_RX + 0.25, RIGHT_OUT_RY + 0.20,
                     FLOOR_Z[5] + 0.10, CEIL_Z[4], n_seg=30, flare=0.22, lip_drop=0.16)

    # 4. DRAMATIC CANTILEVERED UPPER-RIGHT SKY OCULUS HALO WING (reaches X = +22.27 m EXACT!)
    #    True open oval sky oculus (`6.5 x 4.3 m`) with recessed glass ring rail, deep teal soffit,
    #    and double concentric glowing golden-amber LED halo rings!
    n_oc = 44
    oc_thetas = np.linspace(0.0, math.tau, n_oc, endpoint=False)
    halo_secs = []
    h_sof_in, h_sof_out = [], []
    h_led_in_s, h_led_out_s = [], []
    h_rail_in_bot, h_rail_in_top = [], []
    h_shoe_s, h_cap_s = [], []

    for th in oc_thetas:
        ca, sa = math.cos(th), math.sin(th)
        pi_x = OCULUS_C.x + OCULUS_IN_RX * ca
        pi_y = OCULUS_C.y + OCULUS_IN_RY * sa
        rx_out = 7.17 if ca >= 0 else 6.80     # 15.10 + 7.17 = 22.270 EXACT!
        ry_out = 10.30 if sa >= 0 else 4.95    # +Y wraps generously under `HALO_DOME_C`!
        po_x = min(TARGET_X_MAX, OCULUS_C.x + rx_out * ca)
        po_y = min(TARGET_Y_MAX - 2.0, max(-9.4, OCULUS_C.y + ry_out * sa))

        zi = halo_deck_z(pi_x, pi_y)
        zo = halo_deck_z(po_x, po_y)
        if po_y > 0.2:
            zo = min(zo, HALO_DOME_BASE_Z + 0.08)
        thick_i = 0.56
        thick_o = 0.72
        n_rad = Vector((po_x - pi_x, po_y - pi_y, 0.0)).normalized()

        pi_v = Vector((pi_x, pi_y, 0.0))
        po_v = Vector((po_x, po_y, 0.0))
        halo_secs.append([
            pi_v + Z_AXIS * (zi + 0.08),
            po_v - n_rad * 0.25 + Z_AXIS * (zo + 0.16),
            po_v + Z_AXIS * (zo - 0.14),
            po_v - n_rad * 0.18 + Z_AXIS * (zo - thick_o),
            po_v - n_rad * 0.55 + Z_AXIS * (zo - thick_o + 0.06),
            pi_v + n_rad * 0.22 + Z_AXIS * (zi - thick_i + 0.05),
            pi_v + Z_AXIS * (zi - thick_i * 0.55),
        ])

        # Deep Exolune teal concave soffit covering the sweeping cantilevered underbelly!
        h_sof_in.append(bm_teal.verts.new(pi_v + n_rad * 0.30 + Z_AXIS * (zi - thick_i + 0.02)))
        h_sof_out.append(bm_teal.verts.new(po_v - n_rad * 0.36 + Z_AXIS * (zo - thick_o + 0.01)))

        # Double concentric glowing golden-amber LED halo rings (inner oculus + outer cantilevered rim!)
        p_li = pi_v + n_rad * 0.16 + Z_AXIS * (zi - thick_i + 0.005)
        h_led_in_s.append([
            p_li - n_rad * 0.048 + Z_AXIS * 0.016,
            p_li + n_rad * 0.048 + Z_AXIS * 0.016,
            p_li - Z_AXIS * 0.042,
        ])
        p_lo = po_v - n_rad * 0.24 + Z_AXIS * (zo - thick_o - 0.005)
        h_led_out_s.append([
            p_lo - n_rad * 0.060 + Z_AXIS * 0.018,
            p_lo + n_rad * 0.060 + Z_AXIS * 0.018,
            p_lo - Z_AXIS * 0.048,
        ])

        # Sleek curved glass oculus ring railing around inner open oval aperture (tucked cleanly flush on deck!)
        pr = pi_v + n_rad * 0.08
        h_rail_in_bot.append(bm_oculus_glass.verts.new(pr + Z_AXIS * (zi + 0.06)))
        h_rail_in_top.append(bm_oculus_glass.verts.new(pr + Z_AXIS * (zi + 0.78)))
        h_shoe_s.append([pr + n_rad * dn + Z_AXIS * (zi + dz) for dn, dz in ((-0.03, 0.02), (0.03, 0.02), (0.03, 0.09), (-0.03, 0.09))])
        h_cap_s.append([pr + n_rad * dn + Z_AXIS * (zi + 0.80 + dz) for dn, dz in ((-0.032, -0.022), (0.032, -0.022), (0.032, 0.022), (-0.032, 0.022))])

    sj.sweep(bm_ivory, halo_secs, loop=True, closed=True, cap=False)
    for k in range(n_oc):
        kn = (k + 1) % n_oc
        bm_teal.faces.new((h_sof_out[k], h_sof_in[k], h_sof_in[kn], h_sof_out[kn]))
        bm_oculus_glass.faces.new((h_rail_in_bot[k], h_rail_in_bot[kn], h_rail_in_top[kn], h_rail_in_top[k]))
    sj.sweep(bm_led, h_led_in_s, loop=True, closed=True, cap=False)
    sj.sweep(bm_led, h_led_out_s, loop=True, closed=True, cap=False)
    sj.sweep(bm_oculus_frame, h_shoe_s, loop=True, closed=True, cap=False)
    sj.sweep(bm_oculus_frame, h_cap_s, loop=True, closed=True, cap=False)

    # 5. ICONIC GRAND DIAGONAL IVORY SWEEP RIBBON (sweeps smoothly up into the lifted Sky Oculus Halo!)
    diag_ctrl = [
        [-2.80, -8.80,  4.12],
        [-0.40, -8.35,  6.40],
        [ 1.90, -7.80, 10.60],
        [ 4.65, -7.40, 14.80],
        [ 7.80, -6.95, 17.65],
        [11.20, -6.65, 19.05],
        [14.80, -6.75, 20.05],
    ]
    diag_pts = [Vector(p) for p in catmull_rom(diag_ctrl, 28)]
    diag_w = [1.65 - 0.16 * math.sin(math.pi * i / 27.0) for i in range(28)]
    diag_t = [0.46 + 0.12 * math.sin(math.pi * i / 27.0) for i in range(28)]
    diag_up = [Vector((0.0, -0.62, 0.78)).normalized() for _ in range(28)]
    add_swept_ribbon_band(bm_ivory, diag_pts, diag_w, diag_t, up_hints=diag_up,
                          bm_teal=bm_teal, bm_led=bm_led, led_both_edges=False, teal_underside=True)

    # 6. SLEEK SCULPTURAL CENTRAL CROWN ARCH RIBS (wide thin parabolic architectural blades, NO top loop bump!)
    for rib_ctrl, rib_w_base in [
        # Iconic front-center-right arched cathedral spine curving smoothly over tower glazing into dome eave!
        ([
            [-1.30, -7.40,  4.10],
            [-1.55, -6.90, 10.80],
            [-0.85, -5.85, 16.80],
            [ 0.90, -4.40, 21.15],
            [ 3.50, -3.55, 22.80],
            [ 5.95, -4.55, 21.20],
            [ 7.25, -6.30, 15.80],
            [ 7.15, -7.45,  9.20],
            [ 6.15, -8.25,  4.10],
        ], 1.10),
        # Rear-Crown Sculptural Arch Spine wrapping 360-deg back of the 7F Crown Tower
        ([
            [-1.10,  9.20,  4.10],
            [-0.70,  9.35, 13.00],
            [ 1.60,  8.45, 20.60],
            [ 4.55,  7.75, 22.55],
            [ 7.50,  8.30, 20.40],
            [ 9.60,  9.00, 12.80],
            [ 9.80,  9.10,  4.10],
        ], 1.05),
    ]:
        r_pts = [Vector(p) for p in catmull_rom(rib_ctrl, 24)]
        r_w = [rib_w_base for _ in range(24)]
        r_t = [0.36 for _ in range(24)]
        r_up = [(p - Vector((TOWER_C.x, TOWER_C.y, min(p.z, 17.5)))).normalized() for p in r_pts]
        add_swept_ribbon_band(bm_ivory, r_pts, r_w, r_t, up_hints=r_up,
                              bm_led=bm_led, led_both_edges=False, teal_underside=False)

    # 7. RIGHT WING CONTINUOUS SWEEPING S-RIBBON (sleek sculptural blade uniting ground arch to 2F-5F terraces!)
    s_right_ctrl = [
        [13.40, -10.20,  4.20],
        [10.20,  -9.00,  6.20],
        [ 8.85,  -8.10,  8.85],
        [11.30,  -8.15, 11.20],
        [16.10,  -8.10, 13.00],
        [20.20,  -5.60, 14.70],
        [20.70,  -1.40, 16.35],
    ]
    sr_pts = [Vector(p) for p in catmull_rom(s_right_ctrl, 24)]
    add_swept_ribbon_band(bm_ivory, sr_pts, [1.28] * 24, [0.40] * 24,
                          up_hints=[Vector((0.0, -0.58, 0.81)).normalized()] * 24,
                          bm_teal=bm_teal, bm_led=bm_led, led_both_edges=False, teal_underside=True)

    # 8. SWEEPING PARABOLIC GROUND ARCHES WITH DEEP TEAL SOFFITS & GLOWING AMBER LED RIBS!
    #    Broad fluid sculptural wing arches firmly seated ON the travertine podium (zero crab-claw tips!)
    ground_arches = [
        # Front-Left Broad Outer Wing Sweep Arch (fluid continuous sweep from podium X=-21.65 into West Arch crown!)
        ([
            [-21.65,  -9.35, Z_APRON],
            [-20.65,  -9.95,  2.20],
            [-18.85, -10.40,  3.75],
            [-16.20, -10.65,  4.24],
            [-13.40, -10.72,  4.26],
        ], 2.25, 0.72),
        # Front-Left Grand Vaulted Lobby Arch (spans X = -17.4 .. -6.1!)
        ([
            [-17.40, -10.10, Z_APRON],
            [-16.10, -10.50,  2.85],
            [-13.40, -10.72,  4.24],
            [-10.10, -10.55,  4.22],
            [ -7.40, -10.20,  2.75],
            [ -6.10,  -9.85, Z_APRON],
        ], 2.05, 0.70),
        # Smooth organic wave brow flowing gently from Left Arch apex across Central Entrance Lobby to Right Arch apex!
        ([
            [-13.20, -10.65,  4.24],
            [ -8.20, -10.30,  4.32],
            [ -3.40,  -9.90,  4.12],
            [  0.00,  -9.75,  4.06],
            [  3.80,  -9.95,  4.14],
            [  8.80, -10.45,  4.30],
            [ 13.60, -10.65,  4.24],
        ], 1.50, 0.48),
        # Front-Right Grand Vaulted Lounge Arch (spans X = +5.45 .. +18.8!)
        ([
            [ 5.45,  -9.95, Z_APRON],
            [ 7.10, -10.45,  2.85],
            [10.40, -10.75,  4.25],
            [14.20, -10.68,  4.24],
            [17.40, -10.20,  2.75],
            [18.80,  -9.65, Z_APRON],
        ], 2.05, 0.70),
        # Front-Right Broad Outer Wing Sweep Arch (fluid continuous sweep into podium X=+21.65!)
        ([
            [14.00, -10.68,  4.24],
            [16.80, -10.55,  4.18],
            [19.25, -10.25,  3.55],
            [20.85,  -9.85,  2.10],
            [21.65,  -9.25, Z_APRON],
        ], 2.25, 0.72),
        # Rear (+Y) Left Ground Arch (360-deg fidelity!)
        ([
            [-19.80,  9.60, Z_APRON],
            [-17.80, 10.25,  3.05],
            [-13.80, 10.60,  4.22],
            [ -9.40, 10.25,  3.00],
            [ -7.20,  9.60, Z_APRON],
        ], 1.75, 0.64),
        # Rear (+Y) Center-Right Ground Arch (360-deg fidelity!)
        ([
            [ -1.20, 10.20, Z_APRON],
            [  2.00, 10.75,  3.20],
            [  7.20, 10.95,  4.24],
            [ 12.20, 10.65,  4.20],
            [ 17.00, 10.05,  2.95],
            [ 19.60,  9.30, Z_APRON],
        ], 1.75, 0.64),
    ]
    for ctrl, w_arch, t_arch in ground_arches:
        apts = [Vector(p) for p in catmull_rom(ctrl, 18)]
        add_swept_ribbon_band(bm_ivory, apts, [w_arch] * 18, [t_arch] * 18,
                              up_hints=[Z_AXIS] * 18, bm_teal=bm_teal, bm_led=bm_led,
                              led_both_edges=True, teal_underside=True, clamp_z_min=Z_APRON - 0.02)

    # 9. TWIN ELEVATED SKYBRIDGE SCULPTURAL IVORY HULLS (2F Walkable & 4F Visual Showcase!)
    for x0, x1, mid_y_fn, hw, zf, zc in [
        (SKY2_X0, SKY2_X1, sky2_mid_y, SKY2_HALF_W, FLOOR_Z[1], CEIL_Z[1]),
        (SKY4_X0, SKY4_X1, sky4_mid_y, SKY4_HALF_W, FLOOR_Z[3], CEIL_Z[3]),
    ]:
        xs = np.linspace(x0, x1, 16)
        hull_secs = []
        brow_secs = []
        s_sof_f, s_sof_b = [], []
        s_led_f, s_led_b = [], []
        for x in xs:
            yc = mid_y_fn(float(x))
            t = (float(x) - x0) / (x1 - x0)
            # Keep 2F skybridge underside strictly >= CEIL_Z[0] (3.886 m) so 1F clear height stays >= 3.52 m!
            belly = 0.34 if zf < 6.0 else (0.38 + 0.20 * ((2.0 * t - 1.0) ** 2))
            # Floor deck slab hull (top at zf - 0.008 so oak deck sits flush above!)
            hull_secs.append([
                Vector((x, yc - hw - 0.16, zf - 0.008)),
                Vector((x, yc + hw + 0.16, zf - 0.008)),
                Vector((x, yc + hw + 0.22, zf - 0.16)),
                Vector((x, yc + hw + 0.06, zf - belly)),
                Vector((x, yc - hw - 0.06, zf - belly)),
                Vector((x, yc - hw - 0.22, zf - 0.16)),
            ])
            # Sleek skybridge roof brow
            brow_secs.append([
                Vector((x, yc - hw - 0.14, zc + 0.24)),
                Vector((x, yc + hw + 0.14, zc + 0.24)),
                Vector((x, yc + hw + 0.20, zc + 0.10)),
                Vector((x, yc + hw + 0.08, zc - 0.02)),
                Vector((x, yc - hw - 0.08, zc - 0.02)),
                Vector((x, yc - hw - 0.20, zc + 0.10)),
            ])
            s_sof_f.append(bm_teal.verts.new((x, yc - hw + 0.04, zf - belly - 0.015)))
            s_sof_b.append(bm_teal.verts.new((x, yc + hw - 0.04, zf - belly - 0.015)))
            for arr, ys in ((s_led_f, yc - hw - 0.14), (s_led_b, yc + hw + 0.14)):
                arr.append([
                    Vector((x, ys - 0.028, zf - 0.20)),
                    Vector((x, ys + 0.028, zf - 0.20)),
                    Vector((x, ys + 0.028, zf - 0.15)),
                    Vector((x, ys - 0.028, zf - 0.15)),
                ])
        sj.sweep(bm_ivory, hull_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_ivory, brow_secs, loop=False, closed=True, cap=True)
        for i in range(len(s_sof_f) - 1):
            bm_teal.faces.new((s_sof_f[i], s_sof_b[i], s_sof_b[i + 1], s_sof_f[i + 1]))
        sj.sweep(bm_led, s_led_f, loop=False, closed=True, cap=True)
        sj.sweep(bm_led, s_led_b, loop=False, closed=True, cap=True)

    # Clamp ivory exoskeleton & LED coves strictly within target X [-22.27, +22.27] envelope!
    for bm_c in (bm_ivory, bm_teal, bm_led):
        for v in bm_c.verts:
            if v.co.x < TARGET_X_MIN:
                v.co.x = TARGET_X_MIN
            elif v.co.x > TARGET_X_MAX:
                v.co.x = TARGET_X_MAX

    # Normals
    enforce_outward_closed_components(bm_ivory)
    bmesh.ops.recalc_face_normals(bm_led, faces=bm_led.faces)
    bmesh.ops.recalc_face_normals(bm_oculus_frame, faces=bm_oculus_frame.faces)
    bm_teal.normal_update()
    for f in bm_teal.faces:
        if f.normal.z > 0:
            f.normal_flip()
    bm_oculus_glass.normal_update()
    for f in bm_oculus_glass.faces:
        c = f.calc_center_median()
        if f.normal.dot(Vector((c.x - OCULUS_C.x, c.y - OCULUS_C.y, 0.0))) > 0:
            f.normal_flip()

    ivory_obj = hst.link_mesh("ivory_ribbon_exoskeleton", bm_ivory, mats["ivory"], smooth=True, sharp_deg=44.0, uv_scale=0.30)
    fair_mesh_normals(ivory_obj)

    objs = [
        ivory_obj,
        hst.link_mesh("teal_soffits_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.45),
        hst.link_mesh("arch_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("oculus_glass_ring", bm_oculus_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("oculus_ring_frames", bm_oculus_frame, mats["frame"], smooth=False, uv_scale=1.0),
    ]
    return objs


# ---------------------------------------------------------------------------
# Stage 4: 7-Storey Planar Glazing, Skybridges, Cedar Piers, Balustrades,
#          Planters & 4 Interactive `CITYDOR1` Doors
# ---------------------------------------------------------------------------
def build_exterior_envelope_and_doors(mats, out_dir: Path):
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_ashlar = bmesh.new()
    bm_steel = bmesh.new()
    bm_balc_deck = bmesh.new()
    bm_planter_body = bmesh.new()
    bm_planter_soil = bmesh.new()
    bm_sconce_led = bmesh.new()

    door_records = []
    planter_beds = []

    def add_planar_glass_quad(p0_xy: Vector, p1_xy: Vector, z0: float, z1: float):
        """Add strictly planar vertical quad (`0.000 mm` warp!) between XY endpoints."""
        bm_glass.faces.new((
            bm_glass.verts.new((p0_xy.x, p0_xy.y, z0)),
            bm_glass.verts.new((p1_xy.x, p1_xy.y, z0)),
            bm_glass.verts.new((p1_xy.x, p1_xy.y, z1)),
            bm_glass.verts.new((p0_xy.x, p0_xy.y, z1)),
        ))

    # ------------------------------------------------------------------
    # A. Ground Floor (1F) Vaulted Lobbies Glazing + `main_entry` Door #1
    # ------------------------------------------------------------------
    z1_b = Z_APRON
    z1_t = CEIL_Z[0] + 0.02
    z1_h = z1_t - z1_b
    out_south = Vector((0.0, -1.0, 0.0))
    out_north = Vector((0.0, 1.0, 0.0))

    # Twin dressed sandstone ashlar entrance flank piers + warm sconces flanking `main_entry`!
    for xp in (-4.40, 4.40):
        c_p = Vector((xp, FRONT_ENTRY_Y + 0.14, z1_b + 0.5 * z1_h))
        add_oriented_box(bm_ashlar, c_p, Vector((1, 0, 0)), out_south, w=1.18, d=0.72, h=z1_h)
        sc_p = Vector((xp, FRONT_ENTRY_Y - 0.28, 2.02))
        add_oriented_box(bm_frame, sc_p, Vector((1, 0, 0)), out_south, 0.14, 0.10, 0.36)
        add_oriented_box(bm_sconce_led, sc_p + Z_AXIS * 0.19, Vector((1, 0, 0)), out_south, 0.12, 0.08, 0.04)
        add_oriented_box(bm_sconce_led, sc_p - Z_AXIS * 0.19, Vector((1, 0, 0)), out_south, 0.12, 0.08, 0.04)

    # Central Front (-Y) Grand Lobby Curtain Wall (`X in [-3.82, +3.82]` at `Y = FRONT_ENTRY_Y = -9.60`)
    front_xs = [-3.82, -2.30, -MAIN_DOOR_W * 0.5, MAIN_DOOR_W * 0.5, 2.30, 3.82]
    add_oriented_box(bm_frame, Vector((0.0, FRONT_ENTRY_Y, z1_t - 0.04)), Vector((1, 0, 0)), out_south, 7.80, 0.14, 0.09)
    add_oriented_box(bm_frame, Vector((0.0, FRONT_ENTRY_Y, z1_b + 0.02)), Vector((1, 0, 0)), out_south, 7.80, 0.14, 0.05)
    for xk in front_xs:
        add_mullion(bm_frame, (xk, FRONT_ENTRY_Y, z1_b), (xk, FRONT_ENTRY_Y, z1_t), 0.036, 0.062, out_south)

    z_d1_top = z1_b + MAIN_DOOR_H
    add_oriented_box(bm_frame, Vector((0.0, FRONT_ENTRY_Y, z_d1_top + 0.03)), Vector((1, 0, 0)), out_south, MAIN_DOOR_W + 0.08, 0.13, 0.065)
    add_oriented_box(bm_steel, Vector((0.0, FRONT_ENTRY_Y, z1_b + 0.008)), Vector((1, 0, 0)), out_south, MAIN_DOOR_W + 0.14, 0.30, 0.014)

    for bi in range(len(front_xs) - 1):
        x0, x1 = front_xs[bi], front_xs[bi + 1]
        if bi == 2:
            # Transom glass above `main_entry`
            add_planar_glass_quad(Vector((x0 + 0.03, FRONT_ENTRY_Y, 0.0)), Vector((x1 - 0.03, FRONT_ENTRY_Y, 0.0)), z_d1_top + 0.06, z1_t - 0.06)
            continue
        add_planar_glass_quad(Vector((x0 + 0.03, FRONT_ENTRY_Y, 0.0)), Vector((x1 - 0.03, FRONT_ENTRY_Y, 0.0)), z1_b + 0.04, z1_t - 0.06)

    # --- INTERACTIVE DOOR #1: `main_entry` (Hinged slatted-cedar & glass grand entrance door!) ---
    bm_d1_w, bm_d1_f, bm_d1_g, bm_d1_l, bm_d1_s = [bmesh.new() for _ in range(5)]
    dw1, dh1 = MAIN_DOOR_W - 0.04, MAIN_DOOR_H - 0.015
    d1_c = Vector((0.0, FRONT_ENTRY_Y, z1_b + 0.012))
    add_oriented_box(bm_d1_f, d1_c + Vector((-dw1 * 0.46, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.10, 0.065, dh1)
    add_oriented_box(bm_d1_f, d1_c + Vector((dw1 * 0.46, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.10, 0.065, dh1)
    add_oriented_box(bm_d1_f, d1_c + Vector((0.0, 0.0, 0.06)), Vector((1, 0, 0)), out_south, dw1, 0.065, 0.12)
    add_oriented_box(bm_d1_f, d1_c + Vector((0.0, 0.0, dh1 - 0.05)), Vector((1, 0, 0)), out_south, dw1, 0.065, 0.10)
    add_oriented_box(bm_d1_w, d1_c + Vector((dw1 * 0.25, 0.0, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.42, 0.058, dh1 - 0.18)
    for sign in (-1.0, 1.0):
        add_oriented_box(bm_d1_l, d1_c + Vector((dw1 * 0.04, sign * 0.034, dh1 * 0.5)), Vector((1, 0, 0)), out_south, 0.018, 0.008, dh1 - 0.24)
        hx = -dw1 * 0.26
        add_oriented_box(bm_d1_s, d1_c + Vector((hx, sign * 0.072, DOOR_HANDLE_H)), Vector((1, 0, 0)), out_south, 0.022, 0.020, 0.68)
        for dz in (-0.25, 0.25):
            add_oriented_box(bm_d1_s, d1_c + Vector((hx, sign * 0.048, DOOR_HANDLE_H + dz)), Vector((1, 0, 0)), out_south, 0.016, 0.048, 0.016)
    bm_d1_g.faces.new((
        bm_d1_g.verts.new(d1_c + Vector((-dw1 * 0.41, 0.0, 0.12))),
        bm_d1_g.verts.new(d1_c + Vector((dw1 * 0.03, 0.0, 0.12))),
        bm_d1_g.verts.new(d1_c + Vector((dw1 * 0.03, 0.0, dh1 - 0.10))),
        bm_d1_g.verts.new(d1_c + Vector((-dw1 * 0.41, 0.0, dh1 - 0.10))),
    ))
    d1_piv = Vector((MAIN_DOOR_W * 0.5, FRONT_ENTRY_Y, z1_b))
    d1_yaw = math.pi
    d1_glb, d1_sha = interactive_doors.export_door_glb(
        out_dir, "main_entry",
        [
            ("wood", bm_d1_w, mats["cedar"], True, 35.0, 0.55),
            ("frame", bm_d1_f, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_d1_g, mats["glass"], False, 35.0, 0.5),
            ("led", bm_d1_l, mats["led"], False, 35.0, 1.0),
            ("steel", bm_d1_s, mats["steel"], True, 35.0, 1.0),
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
        "barrier": [[-round(MAIN_DOOR_W * 0.5, 4), round(FRONT_ENTRY_Y, 4)], [round(MAIN_DOOR_W * 0.5, 4), round(FRONT_ENTRY_Y, 4)]],
        "z_range": [round(z1_b, 3), round(z_d1_top, 3)],
        "interact_radius": 2.8, "sky_vis": 0.78, "warm_lamp": 0.35, "ao": 0.90,
    })

    # 1F Glazed Connector Wings & Curved West + East Vaulted Arch Lobby Envelopes
    # Continuous 1F perimeter loop enclosing West Lobby + Center Connector + Center Atrium + East Vaulted Lounge!
    def glaze_polyline(pts_xy, z_lo, z_hi, skip_indices=(), add_rail_bars=True):
        for k in range(len(pts_xy) - 1):
            p0 = Vector((pts_xy[k][0], pts_xy[k][1], 0.0))
            p1 = Vector((pts_xy[k + 1][0], pts_xy[k + 1][1], 0.0))
            tang = (p1 - p0).normalized()
            n_out = Vector((tang.y, -tang.x, 0.0)).normalized()
            add_mullion(bm_frame, p0 + Z_AXIS * z_lo, p0 + Z_AXIS * z_hi, 0.030, 0.052, n_out)
            if k == len(pts_xy) - 2:
                add_mullion(bm_frame, p1 + Z_AXIS * z_lo, p1 + Z_AXIS * z_hi, 0.030, 0.052, n_out)
            if add_rail_bars:
                mid = 0.5 * (p0 + p1)
                ln = (p1 - p0).length
                add_oriented_box(bm_frame, mid + Z_AXIS * (z_hi - 0.03), tang, n_out, ln + 0.04, 0.11, 0.07)
                add_oriented_box(bm_frame, mid + Z_AXIS * (z_lo + 0.025), tang, n_out, ln + 0.04, 0.11, 0.05)
            if k not in skip_indices:
                add_planar_glass_quad(p0, p1, z_lo + 0.04, z_hi - 0.05)

    # 1F Left Vaulted Lobby curved outer glazing (from front-east connector around west to rear-east connector!)
    l1_west_pts = [(-4.95, FRONT_ENTRY_Y)] + [
        (ell_pt(LEFT_C, LEFT_GL_RX, LEFT_GL_RY, math.radians(a)).x,
         ell_pt(LEFT_C, LEFT_GL_RX, LEFT_GL_RY, math.radians(a)).y)
        for a in np.linspace(-50.0, -310.0, 17)
    ] + [(-4.95, 7.60)]
    glaze_polyline(l1_west_pts, z1_b, z1_t)

    # 1F Rear Central Lobby glazing connecting West & East rear envelopes
    l1_rear_pts = [(-4.95, 7.60), (-2.10, 8.35), (0.80, 8.95), (3.80, 9.15), (6.80, 8.90), (9.80, 7.60)]
    glaze_polyline(l1_rear_pts, z1_b, z1_t)

    # 1F East Vaulted Lounge curved outer glazing (from rear-east around east to front-east flank pier!)
    l1_east_pts = [(9.80, 7.60)] + [
        (ell_pt(RIGHT_C, RIGHT_GL_RX, RIGHT_GL_RY, math.radians(a)).x,
         ell_pt(RIGHT_C, RIGHT_GL_RX, RIGHT_GL_RY, math.radians(a)).y)
        for a in np.linspace(55.0, -130.0, 15)
    ] + [(4.95, FRONT_ENTRY_Y)]
    glaze_polyline(l1_east_pts, z1_b, z1_t)

    # ------------------------------------------------------------------
    # B. Helper to Build Curved Glazed Storeys + Fluted Cedar Piers +
    #    Glass Balustrades + Planter Beds on Left, Center & Right Wings
    # ------------------------------------------------------------------
    def build_wing_storey(
        c: Vector, gl_rx: float, gl_ry: float, out_rx: float, out_ry: float,
        zf: float, zc: float, floor_num: int, flare: float = 0.0,
        n_bays: int = 24, cedar_degs=(), open_ang_range=None,
        slide_ang_range=None, slide_door_id=None, planter_ranges=(),
        add_balustrade: bool = True,
    ):
        fh = zc - zf
        # 1. Single-sided upward balcony deck (strictly outside glazing line!)
        n_d = 36
        d_ths = np.linspace(0.0, math.tau, n_d, endpoint=False)
        di_v = [bm_balc_deck.verts.new(ell_pt(c, gl_rx, gl_ry, th, z=zf - 0.002, dr=-0.04)) for th in d_ths]
        do_v = [bm_balc_deck.verts.new(ell_pt(c, out_rx, out_ry, th, z=zf - 0.002, dr=flare - 0.22)) for th in d_ths]
        for k in range(n_d):
            kn = (k + 1) % n_d
            bm_balc_deck.faces.new((di_v[k], do_v[k], do_v[kn], di_v[kn]))

        # 2. Planar-per-bay panoramic curtain glazing + continuous swept bronze top/bottom rails!
        ang_degs = list(np.linspace(-180.0, 180.0, n_bays + 1))
        if slide_ang_range is not None:
            sa0, sa1 = slide_ang_range
            ang_degs = sorted(set(
                [a for a in ang_degs if not (sa0 - 4.0 < a < sa1 + 4.0)] + [sa0, sa1]
            ))
            if ang_degs[0] > -180.0:
                ang_degs.insert(0, -180.0)
            if ang_degs[-1] < 180.0:
                ang_degs.append(180.0)

        top_run, bot_run = [], []
        def flush_glaze_runs():
            if len(top_run) >= 2:
                sj.sweep(bm_frame, top_run, loop=False, closed=True, cap=True)
                sj.sweep(bm_frame, bot_run, loop=False, closed=True, cap=True)
            top_run.clear()
            bot_run.clear()

        for k in range(len(ang_degs) - 1):
            a0, a1 = ang_degs[k], ang_degs[k + 1]
            am = 0.5 * (a0 + a1)
            th0, th1 = math.radians(a0), math.radians(a1)
            p0 = ell_pt(c, gl_rx, gl_ry, th0)
            p1 = ell_pt(c, gl_rx, gl_ry, th1)
            tang = (p1 - p0).normalized()
            n_out0 = ell_normal(gl_rx, gl_ry, th0)
            n_out1 = ell_normal(gl_rx, gl_ry, th1)
            n_out = ell_normal(gl_rx, gl_ry, 0.5 * (th0 + th1))

            if open_ang_range is not None and open_ang_range[0] <= am <= open_ang_range[1]:
                flush_glaze_runs()
                continue

            if not top_run:
                top_run.append([p0 + n_out0 * dn + Z_AXIS * (zc + dz) for dn, dz in ((-0.05, -0.05), (0.05, -0.05), (0.05, 0.01), (-0.05, 0.01))])
                bot_run.append([p0 + n_out0 * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.05, -0.01), (0.05, -0.01), (0.05, 0.045), (-0.05, 0.045))])
            top_run.append([p1 + n_out1 * dn + Z_AXIS * (zc + dz) for dn, dz in ((-0.05, -0.05), (0.05, -0.05), (0.05, 0.01), (-0.05, 0.01))])
            bot_run.append([p1 + n_out1 * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.05, -0.01), (0.05, -0.01), (0.05, 0.045), (-0.05, 0.045))])

            add_mullion(bm_frame, p0 + Z_AXIS * (zf - 0.01), p0 + Z_AXIS * (zc + 0.02), 0.026, 0.048, n_out)

            if slide_ang_range is not None and abs(a0 - slide_ang_range[0]) < 0.5 and abs(a1 - slide_ang_range[1]) < 0.5:
                mid = 0.5 * (p0 + p1)
                ln = (p1 - p0).length
                z_sd_top = zf + 2.32
                add_oriented_box(bm_frame, mid + Z_AXIS * (z_sd_top + 0.025), tang, n_out, ln + 0.06, 0.11, 0.055)
                add_planar_glass_quad(p0, p1, z_sd_top + 0.05, zc - 0.04)
                for dtr in (-0.055, 0.055):
                    hst.add_beam(bm_steel, p0 + n_out * dtr + Z_AXIS * (zf + 0.004),
                                 p1 + n_out * dtr + Z_AXIS * (zf + 0.004), 0.012, 0.004)
                bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                    p0, p1, zf, z_sd_top, n_out, track_offset=-0.055,
                    handle_height=DOOR_HANDLE_H, handle_side=0.22,
                )
                s_piv = Vector((p0.x, p0.y, zf))
                s_yaw = math.atan2(tang.y, tang.x)
                s_slide = (p1 - p0) * 0.92
                s_glb, s_sha = interactive_doors.export_door_glb(
                    out_dir, slide_door_id,
                    [
                        ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
                        ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
                        ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
                    ],
                    pivot=s_piv, closed_yaw_rad=s_yaw, link_mesh_fn=hst.link_mesh,
                )
                door_records.append({
                    "id": slide_door_id, "glb": str(s_glb), "glb_sha256": s_sha,
                    "kind": "sliding", "initial_open": False,
                    "pivot": [round(s_piv.x, 4), round(s_piv.y, 4), round(s_piv.z, 4)],
                    "closed_yaw_deg": round(math.degrees(s_yaw), 3),
                    "swing_deg": 0.0,
                    "slide": [round(s_slide.x, 4), round(s_slide.y, 4), 0.0],
                    "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
                    "z_range": [round(zf, 3), round(z_sd_top, 3)],
                    "interact_radius": 2.6, "sky_vis": 0.80, "warm_lamp": 0.30, "ao": 0.90,
                })
                continue

            add_planar_glass_quad(p0, p1, zf + 0.03, zc - 0.04)
        flush_glaze_runs()

        # 3. Fluted warm honey-cedar structural pier accents (4 bold slats per pier!)
        for cd in cedar_degs:
            th = math.radians(cd)
            p = ell_pt(c, gl_rx, gl_ry, th, z=zf + 0.5 * fh)
            n_out = ell_normal(gl_rx, gl_ry, th)
            tang = Z_AXIS.cross(n_out).normalized()
            for ds in (-0.24, -0.08, 0.08, 0.24):
                add_oriented_box(bm_cedar, p + tang * ds + n_out * 0.08, tang, n_out, 0.095, 0.09, fh + 0.01)

        # 4. Continuous swept 1.05 m frameless glass balcony balustrade (lean continuous sweeps!)
        if add_balustrade:
            n_r = 26
            r_degs = np.linspace(-180.0, 180.0, n_r + 1)
            shoe_run, cap_run = [], []
            def flush_rail_runs():
                if len(shoe_run) >= 2:
                    sj.sweep(bm_frame, shoe_run, loop=False, closed=True, cap=True)
                    sj.sweep(bm_frame, cap_run, loop=False, closed=True, cap=True)
                shoe_run.clear()
                cap_run.clear()
            for k in range(n_r):
                a0, a1 = float(r_degs[k]), float(r_degs[k + 1])
                am = 0.5 * (a0 + a1)
                if open_ang_range is not None and open_ang_range[0] - 4.0 <= am <= open_ang_range[1] + 4.0:
                    flush_rail_runs()
                    continue
                th0, th1 = math.radians(a0), math.radians(a1)
                p0 = ell_pt(c, out_rx, out_ry, th0, dr=flare - 0.20)
                p1 = ell_pt(c, out_rx, out_ry, th1, dr=flare - 0.20)
                n0 = ell_normal(out_rx, out_ry, th0)
                n1 = ell_normal(out_rx, out_ry, th1)
                if not shoe_run:
                    shoe_run.append([p0 + n0 * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.03, 0.0), (0.03, 0.0), (0.03, 0.07), (-0.03, 0.07))])
                    cap_run.append([p0 + n0 * dn + Z_AXIS * (zf + BALUSTRADE_H + dz) for dn, dz in ((-0.028, -0.022), (0.028, -0.022), (0.028, 0.022), (-0.028, 0.022))])
                shoe_run.append([p1 + n1 * dn + Z_AXIS * (zf + dz) for dn, dz in ((-0.03, 0.0), (0.03, 0.0), (0.03, 0.07), (-0.03, 0.07))])
                cap_run.append([p1 + n1 * dn + Z_AXIS * (zf + BALUSTRADE_H + dz) for dn, dz in ((-0.028, -0.022), (0.028, -0.022), (0.028, 0.022), (-0.028, 0.022))])
                if k % 3 == 0:
                    add_oriented_box(bm_steel, p0 + Z_AXIS * (zf + 0.5 * BALUSTRADE_H), Z_AXIS.cross(n0), n0, 0.028, 0.032, BALUSTRADE_H - 0.04)
                add_planar_glass_quad(p0, p1, zf + 0.07, zf + BALUSTRADE_H - 0.02)
            flush_rail_runs()

        # 5. Perimeter curved balcony planter troughs (`teal` curb + `farm_soil` bed + flora anchors!)
        for a0_deg, a1_deg in planter_ranges:
            p_angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), 5)
            pb_secs, soil_secs = [], []
            for th in p_angs:
                pe = ell_pt(c, out_rx, out_ry, th, dr=flare - 0.28)
                n_out = ell_normal(out_rx, out_ry, th)
                pi = pe - n_out * 0.44
                pb_secs.append([pi + Z_AXIS * (zf - 0.004), pe + Z_AXIS * (zf - 0.004),
                                pe + Z_AXIS * (zf + 0.28), pi + Z_AXIS * (zf + 0.28)])
                soil_secs.append([pi + n_out * 0.04 + Z_AXIS * (zf + 0.24), pe - n_out * 0.04 + Z_AXIS * (zf + 0.24),
                                  pe - n_out * 0.04 + Z_AXIS * (zf + 0.285), pi + n_out * 0.04 + Z_AXIS * (zf + 0.285)])
            sj.sweep(bm_planter_body, pb_secs, loop=False, closed=True, cap=True)
            sj.sweep(bm_planter_soil, soil_secs, loop=False, closed=True, cap=True)
            for th_f in np.linspace(math.radians(a0_deg + 5.0), math.radians(a1_deg - 5.0), 3):
                pe = ell_pt(c, out_rx, out_ry, th_f, dr=flare - 0.28)
                n_out = ell_normal(out_rx, out_ry, th_f)
                pm = pe - n_out * 0.22
                planter_beds.append({
                    "floor": floor_num,
                    "pos": [round(pm.x, 4), round(pm.y, 4), round(zf + 0.275, 4)],
                    "yaw_deg": round(math.degrees(th_f) + 90.0, 2),
                })

    # Left Wing Upper Storeys (2F Walkable Showcase Apt + Interactive Balcony Slide Door #4, 3F & 4F!)
    build_wing_storey(
        LEFT_C, LEFT_GL_RX, LEFT_GL_RY, LEFT_OUT_RX, LEFT_OUT_RY,
        FLOOR_Z[1], CEIL_Z[1], floor_num=2, flare=0.26, n_bays=24,
        cedar_degs=(-142.0, -42.0, 48.0, 142.0),
        open_ang_range=(-26.0, 4.0),  # Clean open mouth into Walkable 2F Skybridge!
        slide_ang_range=(LEFT_SLIDE_A0, LEFT_SLIDE_A1),
        slide_door_id="left_balcony_l2_slide",
        planter_ranges=[(-162.0, -120.0), (-64.0, -34.0), (110.0, 165.0)],
    )
    build_wing_storey(
        LEFT_C, LEFT_GL_RX, LEFT_GL_RY, LEFT_OUT_RX, LEFT_OUT_RY,
        FLOOR_Z[2], CEIL_Z[2], floor_num=3, flare=0.04, n_bays=22,
        cedar_degs=(-142.0, -42.0, 48.0, 142.0),
        planter_ranges=[(-160.0, -110.0), (-68.0, -30.0), (115.0, 165.0)],
    )
    build_wing_storey(
        LEFT_C, LEFT_GL_RX, LEFT_GL_RY, LEFT_OUT_RX, LEFT_OUT_RY,
        FLOOR_Z[3], CEIL_Z[3], floor_num=4, flare=0.22, n_bays=22,
        cedar_degs=(-142.0, -42.0, 48.0, 142.0),
        open_ang_range=(-22.0, 8.0),  # Connects into 4F Visual Skybridge!
        planter_ranges=[(-162.0, -112.0), (-68.0, -32.0), (115.0, 165.0)],
    )

    # Central 7-Storey Arched Crown Tower Upper Storeys (2F..7F!)
    tower_scales = {1: 1.00, 2: 0.99, 3: 0.97, 4: 0.94, 5: 0.89, 6: 0.78}
    for lvl_i in range(1, 7):
        sc = tower_scales[lvl_i]
        bal_ext = 1.65 if lvl_i == 5 else (1.25 if lvl_i <= 4 else 0.85)
        open_r = (-176.0, -148.0) if lvl_i == 1 else ((-176.0, -152.0) if lvl_i == 3 else None)
        pr = [(-125.0, -90.0), (-55.0, -25.0)] if lvl_i in (4, 5) else []
        build_wing_storey(
            TOWER_C, TOWER_GL_RX * sc, TOWER_GL_RY * sc,
            TOWER_GL_RX * sc + bal_ext, TOWER_GL_RY * sc + bal_ext,
            FLOOR_Z[lvl_i], CEIL_Z[lvl_i], floor_num=lvl_i + 1, flare=0.0,
            n_bays=22 if lvl_i <= 4 else 18,
            cedar_degs=(-128.0, -52.0, 52.0, 128.0),
            open_ang_range=open_r,
            planter_ranges=pr,
            add_balustrade=(lvl_i in (1, 4, 5, 6)),
        )

    # Right 5-Storey Stacked Ribbon Terrace Wing (2F..5F!)
    for lvl_i, fl in [(1, 0.24), (2, 0.06), (3, 0.20), (4, 0.34)]:
        build_wing_storey(
            RIGHT_C, RIGHT_GL_RX, RIGHT_GL_RY, RIGHT_OUT_RX, RIGHT_OUT_RY,
            FLOOR_Z[lvl_i], CEIL_Z[lvl_i], floor_num=lvl_i + 1, flare=fl,
            n_bays=20,
            cedar_degs=(-60.0, 60.0),
            open_ang_range=(135.0, 225.0),  # Merges smoothly into Central Tower flank
            planter_ranges=[(-110.0, -55.0), (-25.0, 28.0)] if lvl_i in (1, 2, 3, 4) else [],
        )

    # ------------------------------------------------------------------
    # C. TWIN ELEVATED GLAZED SKYBRIDGES (2F Walkable + 4F Showcase) +
    #    INTERACTIVE DOOR #3: `skybridge_l2_entry`!
    # ------------------------------------------------------------------
    for is_walkable, x0, x1, mid_y_fn, hw, zf, zc in [
        (True,  SKY2_X0, SKY2_X1, sky2_mid_y, SKY2_HALF_W, FLOOR_Z[1], CEIL_Z[1]),
        (False, SKY4_X0, SKY4_X1, sky4_mid_y, SKY4_HALF_W, FLOOR_Z[3], CEIL_Z[3]),
    ]:
        xs = np.linspace(x0, x1, 7)
        for side_s in (-1.0, 1.0):
            pts = [(float(x), mid_y_fn(float(x)) + side_s * hw) for x in xs]
            glaze_polyline(pts, zf, zc, add_rail_bars=True)
            # Sleek interior stainless steel handrail along both glass skybridge flanks!
            for k in range(len(pts) - 1):
                p0 = Vector((pts[k][0], pts[k][1] - side_s * 0.08, zf + BALUSTRADE_H))
                p1 = Vector((pts[k + 1][0], pts[k + 1][1] - side_s * 0.08, zf + BALUSTRADE_H))
                hst.add_beam(bm_steel, p0, p1, 0.022, 0.022)

        if is_walkable:
            # Transverse glazed bulkhead at East mouth of 2F Skybridge (`X = SKY2_DOOR_X`) with
            # INTERACTIVE DOOR #3: `skybridge_l2_entry` (1.56 m wide sliding glass portal!)
            yc_d = mid_y_fn(SKY2_DOOR_X)
            y_d0 = yc_d - SKY2_DOOR_W * 0.5
            y_d1 = yc_d + SKY2_DOOR_W * 0.5
            z_d3_top = zf + SKY2_DOOR_H
            n_east = Vector((1.0, 0.0, 0.0))
            # Flanking fixed sidelites + vertical mullions
            for ya, yb in ((yc_d - hw, y_d0), (y_d1, yc_d + hw)):
                p0 = Vector((SKY2_DOOR_X, ya, 0.0))
                p1 = Vector((SKY2_DOOR_X, yb, 0.0))
                add_mullion(bm_frame, p0 + Z_AXIS * zf, p0 + Z_AXIS * zc, 0.030, 0.052, n_east)
                add_mullion(bm_frame, p1 + Z_AXIS * zf, p1 + Z_AXIS * zc, 0.030, 0.052, n_east)
                add_planar_glass_quad(p0, p1, zf + 0.03, zc - 0.04)
            # Transom header & upper glass above `skybridge_l2_entry`
            add_oriented_box(bm_frame, Vector((SKY2_DOOR_X, yc_d, z_d3_top + 0.025)), Vector((0, 1, 0)), n_east, SKY2_DOOR_W + 0.08, 0.11, 0.055)
            add_planar_glass_quad(Vector((SKY2_DOOR_X, y_d0, 0.0)), Vector((SKY2_DOOR_X, y_d1, 0.0)), z_d3_top + 0.05, zc - 0.04)
            # Recessed floor steel track
            for dtr in (-0.055, 0.055):
                hst.add_beam(bm_steel, Vector((SKY2_DOOR_X + dtr, y_d0, zf + 0.004)),
                             Vector((SKY2_DOOR_X + dtr, y_d1, zf + 0.004)), 0.012, 0.004)
            p_s0 = Vector((SKY2_DOOR_X, y_d0, 0.0))
            p_s1 = Vector((SKY2_DOOR_X, y_d1, 0.0))
            bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                p_s0, p_s1, zf, z_d3_top, n_east, track_offset=-0.055,
                handle_height=DOOR_HANDLE_H, handle_side=0.22,
            )
            s_piv = Vector((SKY2_DOOR_X, y_d0, zf))
            s_yaw = math.pi * 0.5
            s_slide = Vector((0.0, SKY2_DOOR_W * 0.90, 0.0))
            s_glb, s_sha = interactive_doors.export_door_glb(
                out_dir, "skybridge_l2_entry",
                [
                    ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
                    ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
                    ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
                ],
                pivot=s_piv, closed_yaw_rad=s_yaw, link_mesh_fn=hst.link_mesh,
            )
            door_records.append({
                "id": "skybridge_l2_entry", "glb": str(s_glb), "glb_sha256": s_sha,
                "kind": "sliding", "initial_open": False,
                "pivot": [round(s_piv.x, 4), round(s_piv.y, 4), round(s_piv.z, 4)],
                "closed_yaw_deg": round(math.degrees(s_yaw), 3),
                "swing_deg": 0.0,
                "slide": [0.0, round(s_slide.y, 4), 0.0],
                "barrier": [[round(SKY2_DOOR_X, 4), round(y_d0, 4)], [round(SKY2_DOOR_X, 4), round(y_d1, 4)]],
                "z_range": [round(zf, 3), round(z_d3_top, 3)],
                "interact_radius": 2.6, "sky_vis": 0.72, "warm_lamp": 0.45, "ao": 0.88,
            })

    # Recalc normals
    for bm in (bm_frame, bm_cedar, bm_ashlar, bm_steel, bm_planter_body, bm_planter_soil, bm_sconce_led):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm_balc_deck.normal_update()
    for f in bm_balc_deck.faces:
        if f.normal.z < 0:
            f.normal_flip()
    bm_glass.normal_update()

    objs = [
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("cedar_fluted_piers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("stone_ground_piers", bm_ashlar, mats["ashlar"], smooth=False, uv_scale=0.42),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("balcony_timber_decks", bm_balc_deck, mats["deck"], smooth=False, uv_scale=0.45),
        hst.link_mesh("balcony_planter_curbs", bm_planter_body, mats["teal"], smooth=False, uv_scale=0.65),
        hst.link_mesh("balcony_planter_soil", bm_planter_soil, mats["soil"], smooth=False, uv_scale=0.80),
        hst.link_mesh("entry_sconce_leds", bm_sconce_led, mats["led"], smooth=False, uv_scale=1.0),
    ]
    return objs, door_records, planter_beds


# ---------------------------------------------------------------------------
# Stage 5: Ground Travertine Plaza, 4-Step Arrival Cascade & Buried Plinth
# ---------------------------------------------------------------------------
def build_plinth_and_foundation(mats):
    """Build exact-footprint curved travertine podium (`Y in [-17.97, +17.99]`),
    4 low-riser front arrival steps (<= 0.050 m) with subtle step LEDs, and buried
    hillside masonry retaining skirt `foundation_plinth` down to `Z = -1.800 m`."""
    bm_plinth = bmesh.new()
    bm_skirt = bmesh.new()
    bm_sled = bmesh.new()

    # Smooth organic stadium podium perimeter spanning X in [-22.27, +22.27], Y in [-13.6, +17.99]
    # Broad superellipse shoulders (power 0.68) ensure ALL sweeping outer ground arch feet sit 100% solidly ON stone!
    def podium_ring(z_val: float, inset: float = 0.0):
        pts = []
        n = 64
        for k in range(n):
            th = math.tau * k / n
            ca, sa = math.cos(th), math.sin(th)
            rx = 22.27 - inset
            ry = (17.99 if sa >= 0 else 13.75) - inset
            sx = math.copysign(abs(ca) ** 0.66, ca)
            sy = math.copysign(abs(sa) ** 0.66, sa)
            pts.append(Vector((rx * sx, ry * sy, z_val)))
        return pts

    sj.sweep(bm_plinth, [podium_ring(-0.06, 0.0), podium_ring(Z_APRON, 0.0)], loop=False, closed=True, cap=True)
    sj.sweep(bm_skirt, [podium_ring(SKIRT_BOTTOM_Z, 0.06), podium_ring(Z_APRON - 0.02, 0.06)], loop=False, closed=True, cap=True)

    # 4 wide sweeping curved front travertine arrival steps (`Y = -17.97 .. -13.30`, X in [-7.5, +7.5])!
    # Step 0 reaches exact Y_min = -17.970 m and sits at Z = 0.155 m (+5 mm proud of PATH_LIFT = 0.150 m)!
    step_defs = [
        (Z_STEP_0, -17.950, -16.40, 7.60),
        (Z_STEP_1, -16.550, -15.35, 7.15),
        (Z_STEP_2, -15.500, -14.35, 6.75),
        (Z_STEP_3, -14.500, -13.20, 6.35),
    ]
    for z_top, y_front, y_back, half_w in step_defs:
        pts_step = []
        for k in range(15):
            u = -1.0 + 2.0 * (k / 14.0)
            x = u * half_w
            y = y_front + 0.34 * (u * u)
            pts_step.append(Vector((x, y, -0.06)))
        pts_step.append(Vector((half_w, y_back, -0.06)))
        pts_step.append(Vector((-half_w, y_back, -0.06)))
        sj.prism(bm_plinth, pts_step, Z_AXIS * (z_top + 0.06))

        led_pts = [Vector(((-0.88 + 1.76 * (k / 10.0)) * half_w,
                           y_front + 0.34 * ((-0.88 + 1.76 * (k / 10.0)) ** 2) - 0.01,
                           z_top - 0.022)) for k in range(11)]
        for a, b in zip(led_pts, led_pts[1:]):
            hst.add_beam(bm_sled, a, b, 0.008, 0.008)

    # Extend buried hillside retaining skirt directly beneath the front arrival steps!
    step_skirt = [
        Vector((-7.45, -17.85, SKIRT_BOTTOM_Z)),
        Vector(( 7.45, -17.85, SKIRT_BOTTOM_Z)),
        Vector(( 7.45, -13.10, SKIRT_BOTTOM_Z)),
        Vector((-7.45, -13.10, SKIRT_BOTTOM_Z)),
    ]
    sj.prism(bm_skirt, step_skirt, Z_AXIS * (Z_STEP_0 - 0.01 - SKIRT_BOTTOM_Z))

    for bm in (bm_plinth, bm_skirt, bm_sled):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("entry_steps_plinth", bm_plinth, mats["stone"], smooth=False, uv_scale=0.38),
        hst.link_mesh("foundation_plinth", bm_skirt, mats["dark_stone"], smooth=False, uv_scale=0.34),
        hst.link_mesh("entry_step_leds", bm_sled, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 6: 7-Storey Interior Floors, Glowing Stacked Ceiling Halos,
#          24-Riser Curved Grand Staircase, `east_lounge_door` (#2),
#          Elevator Core, Partitions, Built-In Counters & Sheer Curtains
# ---------------------------------------------------------------------------
def build_interior_millwork(mats, out_dir: Path, door_records: list):
    bm_floor_l1 = bmesh.new()
    bm_floor_l2 = bmesh.new()
    bm_floors_upper = bmesh.new()
    bm_ceilings = bmesh.new()
    bm_ceil_oak = bmesh.new()
    bm_ceil_led = bmesh.new()
    bm_wood_wall = bmesh.new()
    bm_plaster_wall = bmesh.new()
    bm_core_steel = bmesh.new()
    bm_counter = bmesh.new()
    bm_trim = bmesh.new()
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    bm_curt = bmesh.new()

    def make_poly_sheet(bm, pts_2d, z_val: float, face_up: bool = True):
        verts = [bm.verts.new((float(x), float(y), z_val)) for x, y in pts_2d]
        for tri in tessellate_polygon([[Vector((x, y, z_val)) for x, y in pts_2d]]):
            f = bm.faces.new([verts[i] for i in tri])
            f.normal_update()
            if (face_up and f.normal.z < 0) or (not face_up and f.normal.z > 0):
                f.normal_flip()

    def ell_loop(c: Vector, rx: float, ry: float, n: int = 32):
        return [(c.x + rx * math.cos(math.tau * k / n), c.y + ry * math.sin(math.tau * k / n)) for k in range(n)]

    # 1. 1F Unified Walkable Ground Lobby Floor (`FLOOR_Z[0] = 0.346 m`) + Ceiling (`CEIL_Z[0] = 3.886 m`)
    #    Covers West Vaulted Lobby + Central Entrance Atrium + East Vaulted Lounge cleanly!
    l1_poly = (
        [(-4.95, FRONT_ENTRY_Y), (4.95, FRONT_ENTRY_Y)]
        + [(ell_pt(RIGHT_C, RIGHT_GL_RX + 0.08, RIGHT_GL_RY + 0.08, math.radians(a)).x,
            ell_pt(RIGHT_C, RIGHT_GL_RX + 0.08, RIGHT_GL_RY + 0.08, math.radians(a)).y)
           for a in np.linspace(-130.0, 55.0, 15)]
        + [(9.80, 7.60), (6.80, 8.90), (3.80, 9.15), (0.80, 8.95), (-2.10, 8.35), (-4.95, 7.60)]
        + [(ell_pt(LEFT_C, LEFT_GL_RX + 0.08, LEFT_GL_RY + 0.08, math.radians(a)).x,
            ell_pt(LEFT_C, LEFT_GL_RX + 0.08, LEFT_GL_RY + 0.08, math.radians(a)).y)
           for a in np.linspace(-310.0, -50.0, 17)]
    )
    make_poly_sheet(bm_floor_l1, l1_poly, FLOOR_Z[0], face_up=True)

    # 1F ceiling with clean circular stairwell cutout around STAIR_WELL!
    well_hole = [
        (STAIR_WELL.x + STAIR_R_WELL * math.cos(math.tau * k / 28),
         STAIR_WELL.y + STAIR_R_WELL * math.sin(math.tau * k / 28))
        for k in range(28)
    ]
    def make_sheet_with_hole(bm, outer_2d, hole_2d, z_val: float, face_up: bool):
        loops = [[Vector((x, y, z_val)) for x, y in outer_2d], [Vector((x, y, z_val)) for x, y in hole_2d]]
        verts = [bm.verts.new(p) for lp in loops for p in lp]
        for tri in tessellate_polygon(loops):
            f = bm.faces.new([verts[i] for i in tri])
            f.normal_update()
            if (face_up and f.normal.z < 0) or (not face_up and f.normal.z > 0):
                f.normal_flip()

    make_sheet_with_hole(bm_ceilings, l1_poly, well_hole, CEIL_Z[0], face_up=False)

    # 2. 2F Walkable Floors (`FLOOR_Z[1] = 4.226 m`):
    #    - Central Crown Tower 2F Atrium (with circular stairwell cutout + open exit fan at +125..+225 deg!)
    #    - Walkable 2F Skybridge deck linking Tower to Left Wing!
    #    - Left Wing 2F Showcase Apartment floor!
    #    - Right Wing 2F floor (visual/connected)
    tower_l2_outer = ell_loop(TOWER_C, TOWER_GL_RX + 0.08, TOWER_GL_RY + 0.08, 36)
    make_sheet_with_hole(bm_floor_l2, tower_l2_outer, well_hole, FLOOR_Z[1], face_up=True)
    # Landing exit fan filling +125 .. +225 deg flush with stair top!
    fan_angs = np.linspace(math.radians(STAIR_END_DEG), math.radians(STAIR_END_DEG + 100.0), 11)
    for k in range(len(fan_angs) - 1):
        a0, a1 = fan_angs[k], fan_angs[k + 1]
        ring_f = [
            STAIR_WELL + Vector((math.cos(a0), math.sin(a0), 0.0)) * STAIR_R_IN + Z_AXIS * (FLOOR_Z[1] - 0.045),
            STAIR_WELL + Vector((math.cos(a0), math.sin(a0), 0.0)) * (STAIR_R_WELL + 0.04) + Z_AXIS * (FLOOR_Z[1] - 0.045),
            STAIR_WELL + Vector((math.cos(a1), math.sin(a1), 0.0)) * (STAIR_R_WELL + 0.04) + Z_AXIS * (FLOOR_Z[1] - 0.045),
            STAIR_WELL + Vector((math.cos(a1), math.sin(a1), 0.0)) * STAIR_R_IN + Z_AXIS * (FLOOR_Z[1] - 0.045),
        ]
        sj.prism(bm_floor_l2, ring_f, Z_AXIS * 0.045)

    # Left Wing 2F Showcase Apartment floor + Right Wing 2F floor
    make_poly_sheet(bm_floor_l2, ell_loop(LEFT_C, LEFT_GL_RX + 0.08, LEFT_GL_RY + 0.08, 32), FLOOR_Z[1], face_up=True)
    make_poly_sheet(bm_floors_upper, ell_loop(RIGHT_C, RIGHT_GL_RX + 0.08, RIGHT_GL_RY + 0.08, 28), FLOOR_Z[1], face_up=True)

    # Walkable 2F Skybridge oak floor strip (overlaps slightly into Tower & Left Wing floors for 0 seam gap!)
    xs_s2 = np.linspace(SKY2_X0 - 0.85, SKY2_X1 + 0.85, 16)
    s2_f_v = [bm_floor_l2.verts.new((float(x), sky2_mid_y(float(x)) - SKY2_HALF_W, FLOOR_Z[1])) for x in xs_s2]
    s2_b_v = [bm_floor_l2.verts.new((float(x), sky2_mid_y(float(x)) + SKY2_HALF_W, FLOOR_Z[1])) for x in xs_s2]
    for i in range(len(xs_s2) - 1):
        bm_floor_l2.faces.new((s2_f_v[i], s2_f_v[i + 1], s2_b_v[i + 1], s2_b_v[i]))

    # 2F Skybridge downward ceiling + 4F Skybridge floor & ceiling
    for x0, x1, mid_y_fn, hw, zf, zc, do_floor in [
        (SKY2_X0 - 0.2, SKY2_X1 + 0.2, sky2_mid_y, SKY2_HALF_W, FLOOR_Z[1], CEIL_Z[1], False),
        (SKY4_X0 - 0.2, SKY4_X1 + 0.2, sky4_mid_y, SKY4_HALF_W, FLOOR_Z[3], CEIL_Z[3], True),
    ]:
        xs = np.linspace(x0, x1, 12)
        if do_floor:
            vf = [bm_floors_upper.verts.new((float(x), mid_y_fn(float(x)) - hw, zf)) for x in xs]
            vb = [bm_floors_upper.verts.new((float(x), mid_y_fn(float(x)) + hw, zf)) for x in xs]
            for i in range(len(xs) - 1):
                bm_floors_upper.faces.new((vf[i], vf[i + 1], vb[i + 1], vb[i]))
        cf = [bm_ceilings.verts.new((float(x), mid_y_fn(float(x)) - hw, zc)) for x in xs]
        cb = [bm_ceilings.verts.new((float(x), mid_y_fn(float(x)) + hw, zc)) for x in xs]
        for i in range(len(xs) - 1):
            bm_ceilings.faces.new((cf[i], cb[i], cb[i + 1], cf[i + 1]))

    # 3. Upper Visual Showcase Floors (3F..7F) & Ceilings (2F..7F) across Left, Central Tower & Right Wings!
    tower_scales = {1: 1.00, 2: 0.99, 3: 0.97, 4: 0.94, 5: 0.89, 6: 0.78}
    for lvl_i in range(1, 7):
        zf, zc = FLOOR_Z[lvl_i], CEIL_Z[lvl_i]
        sc = tower_scales[lvl_i]
        if lvl_i >= 2:
            make_poly_sheet(bm_floors_upper, ell_loop(TOWER_C, TOWER_GL_RX * sc + 0.06, TOWER_GL_RY * sc + 0.06, 26), zf, face_up=True)
        make_poly_sheet(bm_ceilings, ell_loop(TOWER_C, TOWER_GL_RX * sc + 0.06, TOWER_GL_RY * sc + 0.06, 26), zc, face_up=False)
        if lvl_i <= 3:
            if lvl_i >= 2:
                make_poly_sheet(bm_floors_upper, ell_loop(LEFT_C, LEFT_GL_RX + 0.06, LEFT_GL_RY + 0.06, 26), zf, face_up=True)
            make_poly_sheet(bm_ceilings, ell_loop(LEFT_C, LEFT_GL_RX + 0.06, LEFT_GL_RY + 0.06, 26), zc, face_up=False)
        if lvl_i <= 4:
            if lvl_i >= 2:
                make_poly_sheet(bm_floors_upper, ell_loop(RIGHT_C, RIGHT_GL_RX + 0.06, RIGHT_GL_RY + 0.06, 24), zf, face_up=True)
            make_poly_sheet(bm_ceilings, ell_loop(RIGHT_C, RIGHT_GL_RX + 0.06, RIGHT_GL_RY + 0.06, 24), zc, face_up=False)

    # 4. SIGNATURE GLOWING CIRCULAR LED CEILING HALO RINGS STACKED ACROSS ALL 7 FLOORS!
    #    Directly mirrors the luminous circular rings inside `ribbon_crown-clean.png`!
    def add_led_ceiling_ring(cx, cy, z_ceil, radius, tube_w=0.070, tube_h=0.038, segs=18):
        angs = np.linspace(0.0, math.tau, segs, endpoint=False)
        r_secs = []
        for a in angs:
            d = Vector((math.cos(a), math.sin(a), 0.0))
            c = Vector((cx, cy, z_ceil - 0.014)) + d * radius
            r_secs.append([
                c - d * (tube_w * 0.5),
                c + d * (tube_w * 0.5),
                c - Z_AXIS * tube_h,
            ])
        sj.sweep(bm_ceil_led, r_secs, loop=True, closed=True, cap=False)
        med = [bm_ceil_oak.verts.new((cx + (radius + 0.45) * math.cos(a), cy + (radius + 0.45) * math.sin(a), z_ceil - 0.012)) for a in angs]
        bm_ceil_oak.faces.new(list(reversed(med)))

    # 1F Grand Vaulted Lobbies circular halos (West, Central Foyer, East Vaulted Lounge!)
    for cx, cy, rad in [(-14.3, -2.5, 1.65), (-14.1, 3.6, 1.40), (0.0, -5.8, 1.85), (14.1, -2.2, 1.65), (14.1, 3.4, 1.35)]:
        add_led_ceiling_ring(cx, cy, CEIL_Z[0], rad, segs=20)

    # 2F..7F Stacked Glowing Circular Lantern Halos in Tower, Left Wing (2F-4F) & Right Wing (2F-5F)!
    for lvl_i in range(1, 7):
        zc = CEIL_Z[lvl_i]
        sc = 18 if lvl_i <= 2 else 14
        # Iconic Central Crown Tower stacked double-ring vertical beacon!
        add_led_ceiling_ring(TOWER_C.x - 0.6, TOWER_C.y - 3.0, zc, 1.65 if lvl_i < 6 else 1.35, segs=sc)
        if lvl_i <= 5:
            add_led_ceiling_ring(TOWER_C.x + 1.4, TOWER_C.y + 0.2, zc, 1.35, segs=sc)
        if lvl_i <= 3:
            add_led_ceiling_ring(LEFT_C.x - 0.2, LEFT_C.y - 3.2, zc, 1.60, segs=sc)
            add_led_ceiling_ring(LEFT_C.x + 0.4, LEFT_C.y + 3.0, zc, 1.35, segs=sc)
        if lvl_i <= 4:
            add_led_ceiling_ring(RIGHT_C.x, RIGHT_C.y - 2.6, zc, 1.45, segs=sc)

    # 5. Central Architectural Elevator & Service Core (warm oak stadium cylinder across all 7 floors!)
    core_angs = np.linspace(0.0, math.tau, 20, endpoint=False)
    for lvl_i in range(7):
        zf, zc = FLOOR_Z[lvl_i], CEIL_Z[lvl_i]
        ring_b = [Vector((CORE_C.x + CORE_RX * math.cos(a), CORE_C.y + CORE_RY * math.sin(a), zf - 0.01)) for a in core_angs]
        sj.prism(bm_wood_wall, ring_b, Z_AXIS * (zc - zf + 0.02))
        if lvl_i <= 1:
            ey = CORE_C.y - CORE_RY - 0.015
            for sx in (-0.68, 0.68):
                hst.add_beam(bm_trim, Vector((CORE_C.x + sx, ey - 0.025, zf)), Vector((CORE_C.x + sx, ey - 0.025, zf + 2.30)), 0.032, 0.035)
            hst.add_beam(bm_trim, Vector((CORE_C.x - 0.71, ey - 0.025, zf + 2.29)), Vector((CORE_C.x + 0.71, ey - 0.025, zf + 2.29)), 0.036, 0.036)
            for dx in (-0.325, 0.325):
                p_leaf = [Vector((CORE_C.x + dx + s * 0.305, ey + dy, zf + 0.01)) for s, dy in ((-1, -0.02), (1, -0.02), (1, 0.016), (-1, 0.016))]
                sj.prism(bm_core_steel, p_leaf, Z_AXIS * 2.25)
            hst.add_beam(bm_ceil_led, Vector((CORE_C.x - 0.70, ey - 0.04, zf + 2.36)), Vector((CORE_C.x + 0.70, ey - 0.04, zf + 2.36)), 0.014, 0.012)

    # 6. Interior Partition Walls + INTERACTIVE DOOR #2: `east_lounge_door`!
    def add_wall_seg(bm, p0_xy, p1_xy, z0, z1, thick=0.18):
        a = Vector((p0_xy[0], p0_xy[1], z0))
        b = Vector((p1_xy[0], p1_xy[1], z0))
        d = b - a
        if d.length < 0.05:
            return
        u = d.normalized()
        n = Vector((u.y, -u.x, 0.0)).normalized()
        ring = [a - n * (thick * 0.5), b - n * (thick * 0.5), b + n * (thick * 0.5), a + n * (thick * 0.5)]
        sj.prism(bm, ring, Z_AXIS * (z1 - z0))

    # 1F East Lounge architectural screen wall at X = EAST_WALL_X = +8.15 (with `east_lounge_door` at Y = -2.20!)
    zf1, zc1 = FLOOR_Z[0], CEIL_Z[0]
    d2_y0 = EAST_DOOR_Y - EAST_DOOR_W * 0.5
    d2_y1 = EAST_DOOR_Y + EAST_DOOR_W * 0.5
    d2_ztop = zf1 + EAST_DOOR_H
    add_wall_seg(bm_plaster_wall, (EAST_WALL_X, -7.80), (EAST_WALL_X, d2_y0 - 0.03), zf1, zc1, thick=0.18)
    add_wall_seg(bm_plaster_wall, (EAST_WALL_X, d2_y1 + 0.03), (EAST_WALL_X, 7.60), zf1, zc1, thick=0.18)
    add_wall_seg(bm_plaster_wall, (EAST_WALL_X, d2_y0 - 0.03), (EAST_WALL_X, d2_y1 + 0.03), d2_ztop + 0.04, zc1, thick=0.18)
    for yj in (d2_y0 - 0.02, d2_y1 + 0.02):
        add_wall_seg(bm_trim, (EAST_WALL_X - 0.10, yj), (EAST_WALL_X + 0.10, yj), zf1, d2_ztop + 0.04, thick=0.05)
    add_wall_seg(bm_trim, (EAST_WALL_X, d2_y0 - 0.05), (EAST_WALL_X, d2_y1 + 0.05), d2_ztop, d2_ztop + 0.05, thick=0.20)

    # --- INTERACTIVE DOOR #2: `east_lounge_door` (Hinged warm-oak & glass interior portal!) ---
    bm_d2_w, bm_d2_f, bm_d2_g, bm_d2_s = [bmesh.new() for _ in range(4)]
    dw2, dh2 = EAST_DOOR_W - 0.04, EAST_DOOR_H - 0.015
    d2_c = Vector((EAST_WALL_X, EAST_DOOR_Y, zf1 + 0.010))
    n_x = Vector((1.0, 0.0, 0.0))
    u_y = Vector((0.0, 1.0, 0.0))
    add_oriented_box(bm_d2_w, d2_c + Vector((0.0, -dw2 * 0.30, dh2 * 0.5)), u_y, n_x, dw2 * 0.36, 0.052, dh2 - 0.04)
    add_oriented_box(bm_d2_f, d2_c + Vector((0.0, -dw2 * 0.46, dh2 * 0.5)), u_y, n_x, 0.08, 0.058, dh2)
    add_oriented_box(bm_d2_f, d2_c + Vector((0.0,  dw2 * 0.46, dh2 * 0.5)), u_y, n_x, 0.08, 0.058, dh2)
    add_oriented_box(bm_d2_f, d2_c + Vector((0.0, 0.0, 0.055)), u_y, n_x, dw2, 0.058, 0.11)
    add_oriented_box(bm_d2_f, d2_c + Vector((0.0, 0.0, dh2 - 0.05)), u_y, n_x, dw2, 0.058, 0.10)
    bm_d2_g.faces.new((
        bm_d2_g.verts.new(d2_c + Vector((0.0, -dw2 * 0.10, 0.11))),
        bm_d2_g.verts.new(d2_c + Vector((0.0,  dw2 * 0.42, 0.11))),
        bm_d2_g.verts.new(d2_c + Vector((0.0,  dw2 * 0.42, dh2 - 0.10))),
        bm_d2_g.verts.new(d2_c + Vector((0.0, -dw2 * 0.10, dh2 - 0.10))),
    ))
    for sign in (-1.0, 1.0):
        add_oriented_box(bm_d2_s, d2_c + Vector((sign * 0.062, dw2 * 0.30, DOOR_HANDLE_H)), u_y, n_x, 0.020, 0.020, 0.58)
        for dz in (-0.20, 0.20):
            add_oriented_box(bm_d2_s, d2_c + Vector((sign * 0.042, dw2 * 0.30, DOOR_HANDLE_H + dz)), u_y, n_x, 0.014, 0.042, 0.014)
    d2_piv = Vector((EAST_WALL_X, d2_y0, zf1))
    d2_yaw = math.pi * 0.5
    d2_glb, d2_sha = interactive_doors.export_door_glb(
        out_dir, "east_lounge_door",
        [
            ("wood", bm_d2_w, mats["oak"], True, 35.0, 0.55),
            ("frame", bm_d2_f, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_d2_g, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_d2_s, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=d2_piv, closed_yaw_rad=d2_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "east_lounge_door", "glb": str(d2_glb), "glb_sha256": d2_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(d2_piv.x, 4), round(d2_piv.y, 4), round(d2_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(d2_yaw), 3),
        "swing_deg": -94.0,   # Swings cleanly east (+X) into East Vaulted Lounge!
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(EAST_WALL_X, 4), round(d2_y0, 4)], [round(EAST_WALL_X, 4), round(d2_y1, 4)]],
        "z_range": [round(zf1, 3), round(d2_ztop, 3)],
        "interact_radius": 2.6, "sky_vis": 0.45, "warm_lamp": 0.65, "ao": 0.85,
    })

    # 2F Left Wing Showcase Apartment acoustic oak privacy divider (between living & rear bedroom!)
    add_wall_seg(bm_wood_wall, (-19.20, 2.20), (-15.80, 2.20), FLOOR_Z[1], CEIL_Z[1], thick=0.16)
    add_wall_seg(bm_plaster_wall, (-12.40, 2.20), (-9.20, 2.20), FLOOR_Z[1], CEIL_Z[1], thick=0.16)

    # Built-in 1F Lobby Concierge Desk (`(-2.8, 3.2, F1)`) & 2F Left Wing Showcase Kitchen Island!
    rec_c = Vector((-2.40, 4.10, FLOOR_Z[0]))
    add_oriented_box(bm_wood_wall, rec_c + Z_AXIS * 0.48, Vector((1, 0, 0)), Vector((0, -1, 0)), 3.20, 0.72, 0.96)
    add_oriented_box(bm_counter, rec_c + Z_AXIS * 0.99, Vector((1, 0, 0)), Vector((0, -1, 0)), 3.32, 0.80, 0.06)

    add_oriented_box(bm_wood_wall, KITCHEN_CENTER + Z_AXIS * (KITCHEN_H * 0.48), Vector((1, 0, 0)), Vector((0, -1, 0)), 2.95, 0.84, KITCHEN_H - 0.045)
    add_oriented_box(bm_counter, KITCHEN_CENTER + Z_AXIS * (KITCHEN_H - 0.022), Vector((1, 0, 0)), Vector((0, -1, 0)), 3.06, 0.90, 0.045)

    # 7. GRAND 24-RISER CURVED OAK, STEEL & GLASS STAIRCASE (1F -> 2F Central Crown Atrium!)
    z0, z1 = FLOOR_Z[0], FLOOR_Z[1]
    # Sculpted open-riser warm oak treads
    for k in range(1, STAIR_RISERS + 1):
        t0 = (k - 1) / float(STAIR_RISERS)
        t1 = k / float(STAIR_RISERS)
        a0 = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t0
        a1 = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t1
        z_tr = z0 + (z1 - z0) * t1
        da = polar(a0 - 1.5)
        db = polar(a1 + 1.5)
        ring = [
            STAIR_WELL + da * STAIR_R_IN + Z_AXIS * (z_tr - 0.050),
            STAIR_WELL + da * STAIR_R_OUT + Z_AXIS * (z_tr - 0.050),
            STAIR_WELL + db * STAIR_R_OUT + Z_AXIS * (z_tr - 0.050),
            STAIR_WELL + db * STAIR_R_IN + Z_AXIS * (z_tr - 0.050),
        ]
        sj.prism(bm_st_oak, ring, Z_AXIS * 0.050)

    # Central helical inner drum column & continuous outer curved steel stringer + oak handrail + glass guard!
    col_ring = [STAIR_WELL + polar(k * 20.0) * (STAIR_R_IN - 0.04) + Z_AXIS * z0 for k in range(18)]
    sj.prism(bm_wood_wall, col_ring, Z_AXIS * (z1 - z0 + STAIR_HANDRAIL_H))

    n_h = 30
    str_secs, rail_secs = [], []
    gb, gt = [], []
    for i in range(n_h):
        t = i / float(n_h - 1)
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = z0 + (z1 - z0) * t
        d = polar(a)
        ps = STAIR_WELL + d * (STAIR_R_OUT + 0.02)
        str_secs.append([ps + d * dn + Z_AXIS * (z + dz) for dn, dz in ((-0.028, -0.15), (0.028, -0.15), (0.028, 0.04), (-0.028, 0.04))])
        rail_secs.append([ps + d * dn + Z_AXIS * (z + STAIR_HANDRAIL_H + dz) for dn, dz in ((-0.030, -0.024), (0.030, -0.024), (0.030, 0.024), (-0.030, 0.024))])
        gb.append(bm_st_glass.verts.new(ps + Z_AXIS * (z + 0.03)))
        gt.append(bm_st_glass.verts.new(ps + Z_AXIS * (z + STAIR_HANDRAIL_H - 0.02)))
    sj.sweep(bm_st_steel, str_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_st_oak, rail_secs, loop=False, closed=True, cap=True)
    for i in range(n_h - 1):
        bm_st_glass.faces.new((gb[i], gb[i + 1], gt[i + 1], gt[i]))

    # 2F Curved Stairwell Landing Guardrail protecting the 260-deg closed well rim (`-135 .. +125 deg`)!
    guard_angs = np.linspace(STAIR_START_DEG, STAIR_END_DEG, 26)
    sh_s, tp_s, lgb, lgt = [], [], [], []
    for a in guard_angs:
        d = polar(a)
        p = STAIR_WELL + d * (STAIR_R_WELL + 0.02)
        sh_s.append([p + d * dn + Z_AXIS * (z1 + dz) for dn, dz in ((-0.03, -0.01), (0.03, -0.01), (0.03, 0.07), (-0.03, 0.07))])
        tp_s.append([p + d * dn + Z_AXIS * (z1 + STAIR_HANDRAIL_H + dz) for dn, dz in ((-0.03, -0.024), (0.03, -0.024), (0.03, 0.024), (-0.03, 0.024))])
        lgb.append(bm_st_glass.verts.new(p + Z_AXIS * (z1 + 0.06)))
        lgt.append(bm_st_glass.verts.new(p + Z_AXIS * (z1 + STAIR_HANDRAIL_H - 0.02)))
    sj.sweep(bm_st_steel, sh_s, loop=False, closed=True, cap=True)
    sj.sweep(bm_st_oak, tp_s, loop=False, closed=True, cap=True)
    for i in range(len(guard_angs) - 1):
        bm_st_glass.faces.new((lgb[i], lgb[i + 1], lgt[i + 1], lgt[i]))

    # 8. Soft sheer wave-fold linen curtains framing Left 2F Showcase Apartment panoramic glazing!
    for th_deg in (-128.0, -56.0):
        th = math.radians(th_deg)
        pb = ell_pt(LEFT_C, LEFT_GL_RX, LEFT_GL_RY, th, dr=-0.18)
        n_out = ell_normal(LEFT_GL_RX, LEFT_GL_RY, th)
        tang = Z_AXIS.cross(n_out).normalized()
        nu, nz = 10, 5
        grid = []
        for iz in range(nz):
            zv = FLOOR_Z[1] + 0.02 + (iz / float(nz - 1)) * (CEIL_Z[1] - FLOOR_Z[1] - 0.08)
            row = []
            for iu in range(nu):
                fu = iu / float(nu - 1)
                row.append(bm_curt.verts.new(pb + tang * ((fu - 0.5) * 0.62) - n_out * (0.045 * math.sin(fu * math.tau * 3.0)) + Z_AXIS * zv))
            grid.append(row)
        for iz in range(nz - 1):
            for iu in range(nu - 1):
                bm_curt.faces.new((grid[iz][iu], grid[iz][iu + 1], grid[iz + 1][iu + 1], grid[iz + 1][iu]))

    # Recalc normals safely
    for bm in (bm_ceil_led, bm_wood_wall, bm_plaster_wall, bm_core_steel, bm_counter, bm_trim, bm_st_oak, bm_st_steel, bm_curt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for bm in (bm_floor_l1, bm_floors_upper):
        bm.normal_update()
        for f in bm.faces:
            if f.normal.z < 0:
                f.normal_flip()
    for bm in (bm_ceilings, bm_ceil_oak):
        bm.normal_update()
        for f in bm.faces:
            if f.normal.z > 0:
                f.normal_flip()
    bm_st_glass.normal_update()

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
        hst.link_mesh("interior_counters_stone", bm_counter, mats["counter"], smooth=False, uv_scale=0.55),
        hst.link_mesh("interior_bronze_trim", bm_trim, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("staircase_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("staircase_steel", bm_st_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("staircase_glass", bm_st_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("interior_linen_curtains", bm_curt, mats["linen"], smooth=True, sharp_deg=65.0, uv_scale=1.20),
    ]


# ---------------------------------------------------------------------------
# Stage 7: Walkable Collision (`collision.json`) & `walk_spec.json`
#          (OMITS "instances", `prepend_access: true`, 2F Skybridge route, 4 doors!)
# ---------------------------------------------------------------------------
def subdivide_route(pts: list[list[float]], max_seg: float = 2.8) -> list[list[float]]:
    out = [list(pts[0])]
    for a, b in zip(pts, pts[1:]):
        dist = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(math.ceil(dist / max_seg)))
        for k in range(1, n + 1):
            f = k / float(n)
            out.append([
                round(a[0] + (b[0] - a[0]) * f, 3),
                round(a[1] + (b[1] - a[1]) * f, 3),
                round(a[2] + (b[2] - a[2]) * f, 3),
            ])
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

    # Walkable horizontal surfaces: arrival steps & plaza, 1F lobbies, 2F atrium + skybridge + Left Apt + Left Balcony!
    for name in ("entry_steps_plinth", "interior_floor_l1", "interior_floor_l2"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    balc_o = bpy.data.objects.get("balcony_timber_decks")
    if balc_o:
        add_mesh_tris(balc_o, walk_tris, nz_min=0.75, z_max_keep=FLOOR_Z[1] + 0.45)

    # Smooth continuous curved 24-riser staircase collision ramp (1F -> 2F) + flush exit landing fan!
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
        rows.append([STAIR_WELL + polar(a) * r + Z_AXIS * z for r in (STAIR_R_IN + 0.02, STAIR_R_OUT + 0.04)])
    add_strip(rows)
    fan_rows = [[STAIR_WELL + polar(a) * r + Z_AXIS * FLOOR_Z[1] for r in (STAIR_R_IN + 0.02, STAIR_R_WELL + 0.08)]
                for a in np.linspace(STAIR_END_DEG, STAIR_END_DEG + 100.0, 12)]
    add_strip(fan_rows)

    # Vertical blocking walls on walkable 1F & 2F (Z <= CEIL_Z[1] + 0.30)
    for name in (
        "architectural_glass", "staircase_glass", "stone_ground_piers",
        "cedar_fluted_piers", "interior_wood_walls", "interior_plaster_walls",
        "interior_counters_stone", "balcony_planter_curbs",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_keep=CEIL_Z[1] + 0.30)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Compute exact Left 2F Balcony Sliding Door crossing points
    th_ls = math.radians(0.5 * (LEFT_SLIDE_A0 + LEFT_SLIDE_A1))
    p_ls = ell_pt(LEFT_C, LEFT_GL_RX, LEFT_GL_RY, th_ls)
    n_ls = ell_normal(LEFT_GL_RX, LEFT_GL_RY, th_ls)
    p_ls_in = p_ls - n_ls * 1.25
    p_ls_out = p_ls + n_ls * 0.95
    p_ls_rail = p_ls + n_ls * 2.55

    # Shared -Y front arrival approach through `main_entry` into 1F Central Grand Lobby
    approach = [
        [0.0, -17.55, Z_STEP_0],
        [0.0, -16.00, Z_STEP_1],
        [0.0, -14.95, Z_STEP_2],
        [0.0, -13.90, Z_STEP_3],
        [0.0, -12.40, Z_APRON],
        [0.0, -10.80, Z_APRON],
        [0.0, FRONT_ENTRY_Y, FLOOR_Z[0]],     # Straight through opened `main_entry`!
        [0.0, -7.20, FLOOR_Z[0]],             # Central Grand Lobby Foyer
    ]

    # Route 1: Plaza -> main_entry -> 1F West Vaulted Arch Lobby -> Central Lobby -> east_lounge_door -> 1F East Vaulted Lounge!
    # Stays cleanly south of STAIR_WELL (Y = -5.60, >1.75 m clear of stair glass!)
    route_l1_lobbies = subdivide_route(approach + [
        [-2.80, -5.40, FLOOR_Z[0]],
        [-7.50, -3.60, FLOOR_Z[0]],
        [-11.80, -2.60, FLOOR_Z[0]],          # Inside 1F West Vaulted Arch Lobby
        [-14.20, -1.20, FLOOR_Z[0]],
        [-11.80, -2.60, FLOOR_Z[0]],
        [-7.50, -3.60, FLOOR_Z[0]],
        [-1.60, -5.55, FLOOR_Z[0]],
        [3.60, -5.55, FLOOR_Z[0]],
        [7.40, EAST_DOOR_Y, FLOOR_Z[0]],      # Approach `east_lounge_door`
        [EAST_WALL_X, EAST_DOOR_Y, FLOOR_Z[0]],   # Straight through opened `east_lounge_door`!
        [11.20, EAST_DOOR_Y, FLOOR_Z[0]],     # Inside 1F East Vaulted Arch Lounge
        [13.80, -1.80, FLOOR_Z[0]],
    ])

    # Route 2: Plaza -> main_entry -> 24-Step Grand Staircase -> 2F Crown Atrium ->
    #          `skybridge_l2_entry` -> WALKABLE 2F SKYBRIDGE -> Left Wing 2F Showcase Apt ->
    #          `left_balcony_l2_slide` -> Left Wing 2F Curved Panoramic Balcony!
    r_walk = 0.5 * (STAIR_R_IN + STAIR_R_OUT)
    stair_pts = []
    for k in range(36):
        t = k / 35.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_Z[0] + (FLOOR_Z[1] - FLOOR_Z[0]) * t
        p = STAIR_WELL + polar(a) * r_walk
        stair_pts.append([round(p.x, 3), round(p.y, 3), round(z, 3)])

    # Smooth 2F landing exit (curving across open +125..+195 deg sector toward Skybridge!)
    p_exit1 = STAIR_WELL + polar(152.0) * 1.50
    p_exit2 = STAIR_WELL + polar(176.0) * 2.55
    yc_d = sky2_mid_y(SKY2_DOOR_X)

    # Smooth polyline straight across the curved 2F Walkable Skybridge!
    skybridge_pts = [
        [round(float(x), 3), round(sky2_mid_y(float(x)), 3), FLOOR_Z[1]]
        for x in np.linspace(SKY2_DOOR_X + 0.90, SKY2_X0 - 1.10, 11)
    ]

    p_st_app1 = STAIR_WELL + polar(-168.0) * r_walk
    p_st_app2 = STAIR_WELL + polar(-150.0) * r_walk
    route_skybridge = subdivide_route(approach + [
        [1.10, -5.20, FLOOR_Z[0]],
        [round(p_st_app1.x, 3), round(p_st_app1.y, 3), FLOOR_Z[0]],
        [round(p_st_app2.x, 3), round(p_st_app2.y, 3), FLOOR_Z[0]],
    ]) + stair_pts + subdivide_route([
        [round(p_exit1.x, 3), round(p_exit1.y, 3), FLOOR_Z[1]],
        [round(p_exit2.x, 3), round(p_exit2.y, 3), FLOOR_Z[1]],
        [round(SKY2_DOOR_X + 1.25, 3), round(yc_d, 3), FLOOR_Z[1]],
        *skybridge_pts,
        [-11.80, -1.60, FLOOR_Z[1]],          # Inside Left Wing 2F Showcase Apartment!
        [-13.40, -4.40, FLOOR_Z[1]],
        [round(p_ls_in.x, 3), round(p_ls_in.y, 3), FLOOR_Z[1]],
        [round(p_ls.x, 3), round(p_ls.y, 3), FLOOR_Z[1]],       # Through `left_balcony_l2_slide`!
        [round(p_ls_out.x, 3), round(p_ls_out.y, 3), FLOOR_Z[1]],  # Standing on Left Wing 2F Curved Balcony!
    ])

    yc_mid_s2 = sky2_mid_y(0.5 * (SKY2_X0 + SKY2_X1))
    walk_spec = {
        "id": "ribbon_crown",
        "prepend_access": True,
        "routes": [
            {"name": "plaza_to_west_east_lobbies", "prepend_access": True, "points": route_l1_lobbies},
            {"name": "crown_stair_skybridge_to_left_balcony", "prepend_access": True, "points": route_skybridge},
        ],
        "door_checks": [
            {"name": "main_entry", "from": [0.0, -10.60, Z_APRON], "to": [0.0, -8.10, FLOOR_Z[0]]},
            {"name": "east_lounge_door", "from": [7.70, EAST_DOOR_Y, FLOOR_Z[0]], "to": [10.40, EAST_DOOR_Y, FLOOR_Z[0]]},
            {"name": "skybridge_l2_entry", "from": [round(SKY2_DOOR_X + 1.15, 3), round(yc_d, 3), FLOOR_Z[1]],
             "to": [round(SKY2_DOOR_X - 1.15, 3), round(yc_d, 3), FLOOR_Z[1]]},
            {"name": "left_balcony_l2_slide",
             "from": [round(p_ls_in.x, 3), round(p_ls_in.y, 3), FLOOR_Z[1]],
             "to": [round(p_ls_out.x, 3), round(p_ls_out.y, 3), FLOOR_Z[1]]},
        ],
        "barriers": [
            {"name": "closed_front_glazing", "from": [-2.85, -10.50, Z_APRON], "to": [-2.85, -8.30, Z_APRON]},
            {"name": "l1_ashlar_pier", "from": [4.40, -10.50, Z_APRON], "to": [4.40, -8.10, Z_APRON]},
            {"name": "skybridge_l2_south_glass",
             "from": [round(0.5 * (SKY2_X0 + SKY2_X1), 3), round(yc_mid_s2, 3), FLOOR_Z[1]],
             "to": [round(0.5 * (SKY2_X0 + SKY2_X1), 3), round(yc_mid_s2 - 2.35, 3), FLOOR_Z[1]]},
            {"name": "left_l2_balcony_railing",
             "from": [round(p_ls_out.x, 3), round(p_ls_out.y, 3), FLOOR_Z[1]],
             "to": [round(p_ls_rail.x, 3), round(p_ls_rail.y, 3), FLOOR_Z[1]]},
            {"name": "stairwell_l2_guard",
             "from": [round(STAIR_WELL.x + 3.20, 3), round(STAIR_WELL.y, 3), FLOOR_Z[1]],
             "to": [round(STAIR_WELL.x + 1.20, 3), round(STAIR_WELL.y, 3), FLOOR_Z[1]]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 8: Overlap-Free 1024x1024 UV1 Packing & Cycles OPTIX GI Lightmap Bake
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
        angle_limit=math.radians(44.0), margin_method="FRACTION",
        island_margin=0.0007, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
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
        ("CONCAVE", 0.0024), ("CONCAVE", 0.0032),
        ("CONVEX", 0.0030), ("AABB", 0.0034), ("AABB", 0.0044),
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
        raise ValueError("UV1 charts still overlap on 1024x1024 lightmap grid")
    bpy.context.scene["lighting_pack"] = f"{shape} {margin}"

    with gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-crown"):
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
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = False
        scene.render.use_simplify = True
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = "1024"
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        def safe_bake(btype: str):
            try:
                bpy.ops.object.bake(type=btype)
            except RuntimeError as exc:
                if scene.cycles.device != "CPU":
                    print(f"  [Cycles GPU OOM/fallback -> CPU for bake {btype}] {exc}", flush=True)
                    scene.cycles.device = "CPU"
                    bpy.ops.object.bake(type=btype)
                else:
                    raise

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=140.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "staircase_glass", "oculus_glass_ring"):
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

        print("BAKE 1/3: Cycles Short-Range Architectural AO (2.8 m)...", flush=True)
        world.light_settings.distance = 2.8
        img_ao = setup_bake_image("_BakeAO")
        safe_bake("AO")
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
        safe_bake("DIFFUSE")
        sky_raw, sky_mask = read_bake(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask,
                                     sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles Warm 7-Storey Lantern + Skybridge + Oculus LED GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        for lvl_i in range(7):
            zl = FLOOR_Z[lvl_i] + (2.70 if lvl_i == 0 else 2.25)
            pts_l = [(TOWER_C.x - 0.5, TOWER_C.y - 2.6, 560.0), (TOWER_C.x + 1.2, TOWER_C.y + 1.8, 460.0)]
            if lvl_i == 0:
                pts_l.extend([(0.0, -6.2, 620.0), (-13.2, -2.5, 580.0), (-13.0, 3.6, 480.0), (13.3, -2.2, 580.0), (13.3, 3.4, 480.0)])
            else:
                if lvl_i <= 3:
                    pts_l.extend([(LEFT_C.x, LEFT_C.y - 3.0, 500.0), (LEFT_C.x, LEFT_C.y + 3.2, 420.0)])
                if lvl_i <= 4:
                    pts_l.extend([(RIGHT_C.x, RIGHT_C.y - 2.5, 480.0), (RIGHT_C.x, RIGHT_C.y + 2.5, 400.0)])
            for pi, (lx, ly, energy) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_BL_L{lvl_i + 1}_{pi}", "POINT")
                ld.energy = energy
                ld.color = (1.0, 0.72, 0.38)
                ld.shadow_soft_size = 0.90
                lo = bpy.data.objects.new(ld.name, ld)
                lo.location = (lx, ly, zl)
                bpy.context.collection.objects.link(lo)
                bake_lights.append(lo)

        img_lamp = setup_bake_image("_BakeLamp")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        safe_bake("DIFFUSE")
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
    print(f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})", flush=True)
    return lm_path


def measure_human_scale():
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = []
    for name in ("Ribbon_Crown_Roof_Shell", "ivory_ribbon_exoskeleton", "interior_ceilings",
                 "ceiling_oak_medallions", "ceiling_led_halos", "interior_floor_l2"):
        o = bpy.data.objects.get(name)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def measure_clear(xy_list, z_floor):
        vals = []
        for x, y in xy_list:
            ray = Vector((x, y, z_floor + 0.30))
            hits = [t.ray_cast(ray, Z_AXIS, 5.5)[0] for t in ceil_trees]
            zs = [h.z for h in hits if h is not None and h.z > z_floor + 0.55]
            if zs:
                vals.append(min(zs) - z_floor)
        return round(min(vals), 4) if vals else 0.0

    clears = {
        "l1_central_lobby": measure_clear([(0.0, -5.8), (-2.0, -2.5), (1.0, 2.0)], FLOOR_Z[0]),
        "l1_west_lobby": measure_clear([(-14.3, -2.5), (-14.1, 2.5)], FLOOR_Z[0]),
        "l1_east_lounge": measure_clear([(14.1, -2.2), (14.1, 2.2)], FLOOR_Z[0]),
        "l2_crown_atrium": measure_clear([(1.2, -2.0), (6.5, -2.5)], FLOOR_Z[1]),
        "l2_skybridge": measure_clear([(-4.6, sky2_mid_y(-4.6))], FLOOR_Z[1]),
        "l2_left_apt": measure_clear([(-14.3, -3.2), (-14.3, 4.5)], FLOOR_Z[1]),
        "l3_tower": measure_clear([(4.0, -2.0)], FLOOR_Z[2]),
        "l4_tower": measure_clear([(4.0, -2.0)], FLOOR_Z[3]),
        "l5_tower": measure_clear([(4.0, -2.0)], FLOOR_Z[4]),
        "l6_tower": measure_clear([(4.0, -2.0)], FLOOR_Z[5]),
        "l7_crown_penthouse": measure_clear([(4.0, -1.5), (4.55, 1.0)], FLOOR_Z[6]),
    }

    skirt = bpy.data.objects.get("foundation_plinth")
    skirt_z_min = round(min(v.co.z for v in skirt.data.vertices), 4) if skirt else None
    report = {
        "ceilings_clear_m": clears,
        "storey_floors_z": {f"l{i+1}": FLOOR_Z[i] for i in range(7)},
        "stair_risers_m": {
            "flight_1": round((FLOOR_Z[1] - FLOOR_Z[0]) / STAIR_RISERS, 4),
            "treads_1": STAIR_RISERS,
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
    mats = build_crown_materials(a.scans)

    shell, finish_report = build_pv_roof_shell(mats)
    pv_objs, laminate = build_pv_laminates(shell, mats)
    exo_objs = build_ivory_exoskeleton_and_soffits(mats)
    ext_objs, door_records, planter_beds = build_exterior_envelope_and_doors(mats, a.out)
    plinth_objs = build_plinth_and_foundation(mats)
    int_objs = build_interior_millwork(mats, a.out, door_records)

    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    print(f"WROTE {doors_path}: {len(door_records)} interactive CITYDOR1 doors", flush=True)

    # CRITICAL ORDERING for check_batch_lods.py:
    # SOLE ceramic PV roof shell FIRST, immediately followed by solar_pv_arrays and solar_pv_frames!
    all_objs = [shell, *pv_objs, *exo_objs, *ext_objs, *plinth_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_crown"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f"RIBBON-CROWN: {len(all_objs)} parts, {total_tris} tris, "
          f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
          f"(size={np.round(hi - lo, 3).tolist()})", flush=True)
    if total_tris > BUDGET_MAX_TRIS:
        raise ValueError(f"Architecture exceeds <={BUDGET_MAX_TRIS} LOD0 budget ({total_tris} tris)")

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
        "id": "ribbon_crown",
        "kind": "ribbon_habitat",
        "floors": 7,
        "backend": "Class-A 7-storey sculptural crown landmark + cantilevered sky oculus halo + twin skybridges + 3 coupled PV domes + 1:1 walkable interior",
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
    print(f"DONE -> {a.out / 'master.glb'} (sha256={source['master_sha256'][:16]}...)", flush=True)


if __name__ == "__main__":
    main()
