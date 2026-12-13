"""AAA Tripo-guided architectural shell & CAD millwork generator for `shell_duplex`
("02 — Maison en terrasses", 3 terraced storeys, V6 1:1 human-scale 12.50 m tall).

Reuses the immutable V10 modules (`hero_shell_tripo`, `shell_joinery`, `roof_laminate`,
`shell_finish`, `surface_contacts`, `furnished_contacts`) without modifying them.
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

import hero_shell_tripo as hst
import interactive_doors
import roof_laminate
import shell_finish
import shell_joinery as fitted
import surface_contacts

RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/shell_duplex/tripo-out/shell-duplex-99037a55/model.glb"
)
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z = Vector((0.0, 0.0, 1.0))

# Uniform 1:1 human-scale calibration factor (HEIGHT_M: 10.0 -> 12.50 m; Walker::Eye = 1.68 m)
SCALE = 1.25
HEIGHT_M = 10.0 * SCALE  # 12.50 m

# Normalized V5 (10.0 m) datums used only for OpenVDB SDF carving before uniform SCALE transform
BASE_DECK_L1_Z = 0.450
BASE_FLOOR_L1_Z = 0.500
BASE_CEIL_L1_Z = 2.840

BASE_DECK_L2_Z = 3.500
BASE_FLOOR_L2_Z = 3.520
BASE_CEIL_L2_Z = 5.660

BASE_DECK_L3_Z = 6.000
BASE_FLOOR_L3_Z = 6.120
BASE_CEIL_L3_Z = 8.440

# Final V6 1:1 metric floor / ceiling datums (L1 clear = 2.925 m, L2 clear = 2.675 m, L3 clear = 2.900 m)
DECK_L1_Z = BASE_DECK_L1_Z * SCALE    # 0.5625 m
FLOOR_L1_Z = BASE_FLOOR_L1_Z * SCALE  # 0.6250 m
CEIL_L1_Z = BASE_CEIL_L1_Z * SCALE    # 3.5500 m (0.850 m slab cavity to L2)

DECK_L2_Z = BASE_DECK_L2_Z * SCALE    # 4.3750 m
FLOOR_L2_Z = BASE_FLOOR_L2_Z * SCALE  # 4.4000 m
CEIL_L2_Z = BASE_CEIL_L2_Z * SCALE    # 7.0750 m (0.575 m slab cavity to L3)

DECK_L3_Z = BASE_DECK_L3_Z * SCALE    # 7.5000 m
FLOOR_L3_Z = BASE_FLOOR_L3_Z * SCALE  # 7.6500 m
CEIL_L3_Z = BASE_CEIL_L3_Z * SCALE    # 10.5500 m

SKIRT_BOTTOM_Z = -1.80
SHELL_WALL_M = 0.31
SDF_VOXEL_M = 0.042
SHELL_TRI_TARGET = 32500

# Two offset interior spiral staircases rebuilt to true 1:1 human ergonomics (risers <= 0.158 m, guard = 1.02 m)
BASE_WELL_12 = Vector((-1.75, 3.45, 0.0))
BASE_RADIUS_12 = 1.12
WELL_12 = BASE_WELL_12 * SCALE        # (-2.1875, 4.3125, 0.0)
RADIUS_12 = BASE_RADIUS_12 * SCALE    # 1.400 m
RISERS_12 = 24                        # 3.775 / 24 = 0.1573 m riser
START_12, END_12 = 210.0, -55.0       # enters from -X/-Y on L1, lands facing -Y into L2 lounge

BASE_WELL_23 = Vector((2.45, 4.10, 0.0))
BASE_RADIUS_23 = 1.06
WELL_23 = BASE_WELL_23 * SCALE        # (3.0625, 5.1250, 0.0)
RADIUS_23 = BASE_RADIUS_23 * SCALE    # 1.325 m
RISERS_23 = 21                        # 3.250 / 21 = 0.1548 m riser
START_23, END_23 = 205.0, -65.0       # enters from -X/-Y on L2, lands facing -Y/-X into L3 penthouse

PRIMARY_ENTRY = [round(3.85 * SCALE, 4), round(-7.30 * SCALE, 4), 0.0]  # [4.8125, -9.125, 0.0]

# True 1:1 architectural heights (NOT inflated by SCALE!)
BALUSTRADE_HEIGHT_M = 1.05            # Top of handrail above terrace deck (rail top = z_base + h + 0.020)
STAIR_GUARD_HEIGHT_M = 1.02           # Handrail centerline above treads / landings (top = +1.044 m)
KITCHEN_COUNTER_HEIGHT_M = 0.910      # Stone worktop surface above FLOOR_L1_Z (fitted.worktop top = +0.931)
ENTRY_HANDLE_CENTER_ABOVE_DECK_M = 1.050


# ---------------------------------------------------------------------------
# Exclusive GPU lock protocol (shared across swarm workers & integrator)
# ---------------------------------------------------------------------------
def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == 'nt':
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            code = ctypes.c_ulong(0)
            ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            STILL_ACTIVE = 259
            return bool(ok and code.value == STILL_ACTIVE)
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def gpu_lock(owner: str = 'shell-duplex', poll_s: float = 3.0):
    GPU_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    waited = False
    while not acquired:
        try:
            fd = os.open(str(GPU_LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"{os.getpid()} {time.time():.1f} {owner}\n".encode('utf-8'))
            finally:
                os.close(fd)
            acquired = True
        except FileExistsError:
            stale = False
            try:
                txt = GPU_LOCK_PATH.read_text(encoding='utf-8').strip()
                parts = txt.split()
                if parts:
                    old_pid = int(parts[0])
                    if not _pid_alive(old_pid):
                        stale = True
            except Exception:
                pass
            if stale:
                print(f"[gpu_lock] Removing stale lock ({txt})", flush=True)
                try:
                    GPU_LOCK_PATH.unlink(missing_ok=True)
                except OSError:
                    pass
                continue
            if not waited:
                print(f"[gpu_lock] Waiting for {GPU_LOCK_PATH}...", flush=True)
                waited = True
            time.sleep(poll_s)
    print(f"[gpu_lock] Acquired by {owner} (pid={os.getpid()})", flush=True)
    try:
        yield
    finally:
        try:
            GPU_LOCK_PATH.unlink(missing_ok=True)
        except OSError:
            pass
        print(f"[gpu_lock] Released by {owner}", flush=True)


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------
def make_extruded_poly(name, pts_xy, z0, z1, top_fn=None):
    """Create a closed watertight vertical prism from an ordered 2D polygon (optional curved top Z)."""
    bm = bmesh.new()
    bot = [bm.verts.new((float(x), float(y), float(z0))) for x, y in pts_xy]
    top = [
        bm.verts.new((float(x), float(y), float(top_fn(x, y) if top_fn else z1)))
        for x, y in pts_xy
    ]
    n = len(pts_xy)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(name)
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(name, m)
    bpy.context.collection.objects.link(o)
    return o


def make_ring_cutter(name, outer_xy, inner_xy, z0, z1):
    """Closed watertight annular prism (outer minus inner) for trimming railings cleanly."""
    bm = bmesh.new()
    n = len(outer_xy)
    assert len(inner_xy) == n
    ob = [bm.verts.new((float(x), float(y), float(z0))) for x, y in outer_xy]
    ot = [bm.verts.new((float(x), float(y), float(z1))) for x, y in outer_xy]
    ib = [bm.verts.new((float(x), float(y), float(z0))) for x, y in inner_xy]
    it = [bm.verts.new((float(x), float(y), float(z1))) for x, y in inner_xy]
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((ob[i], ob[j], ot[j], ot[i]))
        bm.faces.new((ib[j], ib[i], it[i], it[j]))
        bm.faces.new((ot[i], ot[j], it[j], it[i]))
        bm.faces.new((ib[i], ib[j], ob[j], ob[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(name)
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(name, m)
    bpy.context.collection.objects.link(o)
    return o


def ellipse_xy(cx, cy, rx, ry, n=48, a0=0.0, a1=math.tau, endpoint=False):
    angs = np.linspace(a0, a1, n, endpoint=endpoint)
    return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in angs]


def slice_loops(obj, z, min_verts=8):
    """Return all closed horizontal cross-section loops of `obj` at height `z`."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    cut = bmesh.ops.bisect_plane(
        bm, geom=[*bm.verts, *bm.edges, *bm.faces],
        plane_co=(0.0, 0.0, z), plane_no=Z, dist=1e-5
    )
    edges = {e for e in cut['geom_cut'] if isinstance(e, bmesh.types.BMEdge)}
    loops = []
    while edges:
        e = edges.pop()
        first, v = e.verts
        ring = [first.co.copy()]
        closed = True
        while v != first:
            ring.append(v.co.copy())
            nxt = next((ed for ed in v.link_edges if ed in edges), None)
            if nxt is None:
                closed = False
                break
            edges.remove(nxt)
            v = nxt.other_vert(v)
        if closed and len(ring) >= min_verts:
            loops.append(ring)
    bm.free()
    return loops


def poly_area(ring):
    return 0.5 * sum(a.x * b.y - b.x * a.y for a, b in zip(ring, ring[1:] + ring[:1]))


def poly_contains(ring, px, py):
    crossings = 0
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if (a.y > py) != (b.y > py):
            x = a.x + (py - a.y) * (b.x - a.x) / (b.y - a.y)
            crossings += int(x > px)
    return bool(crossings % 2)


def simplify_and_offset(ring, step=0.06, inset=0.0, smooth_iters=2):
    """Resample/simplify a CCW XY loop, optionally smooth, and offset inward (+inset) or outward (-inset)."""
    pts = [p.copy() for p in ring]
    if poly_area(pts) < 0:
        pts.reverse()
    simp = []
    for p in pts:
        if not simp or (p - simp[-1]).length > step:
            simp.append(p)
    if len(simp) > 3 and (simp[0] - simp[-1]).length < step * 0.5:
        simp.pop()
    for _ in range(smooth_iters):
        n = len(simp)
        nxt = []
        for i in range(n):
            p = 0.25 * simp[(i - 1) % n] + 0.50 * simp[i] + 0.25 * simp[(i + 1) % n]
            nxt.append(Vector((p.x, p.y, simp[i].z)))
        simp = nxt
    if abs(inset) > 1e-6:
        n = len(simp)
        out = []
        for i in range(n):
            tang = simp[(i + 1) % n] - simp[(i - 1) % n]
            if tang.length < 1e-6:
                out.append(simp[i].copy())
                continue
            inward = Z.cross(tang).normalized()   # CCW loop => Z x tang points inward!
            out.append(simp[i] + inward * inset)
        simp = out
    return simp


def resample_closed(ring, count):
    """Uniform arc-length resample of a closed loop of Vectors."""
    pts = np.array([[p.x, p.y, p.z] for p in ring], dtype='f8')
    closed = np.vstack([pts, pts[0:1]])
    ds = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    s = np.r_[0.0, np.cumsum(ds)]
    total = s[-1]
    targets = np.linspace(0.0, total, count, endpoint=False)
    res = np.column_stack([np.interp(targets, s, closed[:, k]) for k in range(3)])
    return [Vector(p) for p in res]


def resample_open(pts_list, count):
    """Uniform arc-length resample of an open polyline of Vectors."""
    pts = np.array([[p.x, p.y, p.z] for p in pts_list], dtype='f8')
    ds = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.r_[0.0, np.cumsum(ds)]
    total = s[-1]
    targets = np.linspace(0.0, total, count)
    res = np.column_stack([np.interp(targets, s, pts[:, k]) for k in range(3)])
    return [Vector(p) for p in res]


def fair_duplex_skin(mesh):
    """General V10 fairing: remove 3-face fan spikes and fit continuous normals (no shell_house porch patch)."""
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype='i4')
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype='i4')
    p = np.array([v.co[:] for v in mesh.vertices])
    base = np.array([v.normal[:] for v in mesh.vertices])
    repaired = shell_finish.fair_isolated_tips(p, base, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1.0e-6))
    mesh.vertices.foreach_set('co', repaired.astype('f4').ravel())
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
# Stage 1: Import & Normalize Tripo H3.1 Draft -> OpenVDB 3-Storey Hollow Shell
# ---------------------------------------------------------------------------
def import_normalized_duplex(path: Path):
    """Match delivery-03/models/shell_duplex exactly: yaw=-90 deg, height=10.0 m, centered XY, bottom Z=0."""
    bpy.ops.import_scene.gltf(filepath=str(path))
    objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = 'Tripo_HD_Raw'
    bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for other in list(bpy.context.scene.objects):
        if other != obj:
            bpy.data.objects.remove(other, do_unlink=True)

    mesh = obj.data
    mesh.transform(Matrix.Rotation(math.radians(-90.0), 4, 'Z'))
    pts = np.empty((len(mesh.vertices), 3), dtype='f4')
    mesh.vertices.foreach_get('co', pts.ravel())
    lo, hi = pts.min(0), pts.max(0)
    scale = 10.0 / float(hi[2] - lo[2])
    centre = 0.5 * (lo + hi)
    mesh.transform(Matrix.Translation((-centre[0], -centre[1], -lo[2])))
    mesh.transform(Matrix.Diagonal((scale, scale, scale, 1.0)))
    mesh.update()
    return obj


def build_tripo_hollow_shell(tripo_path: Path, mats):
    """Sculpt a pristine 3-storey monolithic white ceramic shell from the 1.95M-tri Tripo H3.1 draft."""
    tripo = import_normalized_duplex(tripo_path)
    centers, normals, rgb = hst.sample_tripo_face_colors(tripo)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    is_blue = (b > r + 0.10) & (b > g + 0.03) & (normals[:, 2] > 0.30) & (centers[:, 2] > 8.6)
    is_wood = (r > b + 0.10) & (r > 0.18) & (g > 0.10) & (lum < 0.72)

    features = {
        'pv_crown': centers[is_blue],
        'deck_wood': centers[is_wood & (centers[:, 2] > 0.30) & (centers[:, 2] < 0.62) & (normals[:, 2] > 0.80) & (centers[:, 1] < -2.2)],
    }
    for k, arr in features.items():
        if len(arr):
            print(f"  Feature [{k}]: {len(arr)} pts, lo={np.round(arr.min(0),2).tolist()} hi={np.round(arr.max(0),2).tolist()}", flush=True)

    # --- 1. Solid interior cavity cores (swallow Tripo blobby furniture/mullions into solid outer mass) ---
    # Asymmetric cx=-0.45, rx=8.55 covers X=[-9.00, +8.10]: swallows far-left lounge completely while leaving far-right louver pocket boss-free!
    core_l1 = make_extruded_poly(
        'Core_L1', ellipse_xy(-0.45, 1.55, 8.55, 5.10, 56), 0.35, 3.15
    )
    core_l2 = make_extruded_poly(
        'Core_L2', ellipse_xy(0.0, 1.90, 6.10, 3.85, 56), 3.35, 5.82
    )
    core_l3 = make_extruded_poly(
        'Core_L3', ellipse_xy(3.95, 4.15, 3.85, 2.85, 48), 5.85, 8.80
    )

    # Flat terrace bedding discs (slightly inset under the curved ceramic lips) to heal scan ripples
    bed_l2 = make_extruded_poly(
        'Bed_L2', ellipse_xy(-0.05, 1.48, 9.32, 5.95, 64), 3.06, BASE_DECK_L2_Z
    )
    bed_l3 = make_extruded_poly(
        'Bed_L3', ellipse_xy(0.35, 1.45, 4.90, 4.05, 56), 5.72, BASE_DECK_L3_Z
    )

    # --- 2. Trim off BOTH opaque Tripo balustrades cleanly down to the flat terrace slabs ---
    # L2 balustrade sits on the outer ring of L1's roof (Z = 3.502..4.80) outside the L2 pod.
    trim_rail_l2 = make_ring_cutter(
        'Trim_Rail_L2',
        outer_xy=ellipse_xy(0.0, 1.60, 11.0, 7.8, 64),
        inner_xy=ellipse_xy(-0.05, 1.95, 6.95, 4.30, 64),
        z0=BASE_DECK_L2_Z + 0.002, z1=4.85,
    )
    trim_rail_l2_front = make_extruded_poly(
        'Trim_Rail_L2_Front',
        [(-9.9, -5.5), (9.9, -5.5), (9.9, -2.35), (6.5, -2.18), (-6.5, -2.18), (-9.9, -2.35)],
        BASE_DECK_L2_Z + 0.002, 4.85,
    )
    # L3 balustrade ONLY exists on the left/front L2 roof terrace (X in [-4.85, +1.35], Y in [-2.85, +5.90]).
    # NEVER extend behind the L3 crown pod (X > 1.35) or past the left L2 curved ceramic brow (X < -4.85)!
    trim_rail_l3 = make_extruded_poly(
        'Trim_Rail_L3',
        [
            (-4.85, -1.65), (-4.40, -2.50), (-2.60, -2.85), (0.85, -2.75), (1.35, -1.85),
            (1.05, 0.25), (0.20, 1.85), (0.15, 3.85), (1.15, 5.55), (0.75, 6.00),
            (-1.85, 5.95), (-4.15, 4.65), (-4.85, 2.35),
        ],
        BASE_DECK_L3_Z + 0.012, 7.25,
    )
    # Trim front railing remnant & right-corner stub (X<=6.55, Y<=1.45) strictly BEFORE the continuous L3 right ceramic cradle (X>=6.70, Y>=1.75)!
    trim_rail_l3_front = make_extruded_poly(
        'Trim_Rail_L3_Front',
        [(-1.2, -3.20), (6.55, -3.20), (6.55, 1.48), (5.20, 1.25), (2.20, 0.65), (-1.2, 0.65)],
        BASE_DECK_L3_Z + 0.025, 7.15,
    )

    # --- 3. Interior room volumes (intersected with safe_inner = offset(outer, -SHELL_WALL_M)) ---
    room_l1 = make_extruded_poly(
        'Room_L1', ellipse_xy(0.0, 1.65, 9.80, 6.20, 56), BASE_FLOOR_L1_Z - 0.02, BASE_CEIL_L1_Z
    )
    room_l2 = make_extruded_poly(
        'Room_L2', ellipse_xy(0.0, 1.95, 6.95, 4.55, 56), BASE_FLOOR_L2_Z - 0.02, BASE_CEIL_L2_Z
    )
    room_l3 = make_extruded_poly(
        'Room_L3', ellipse_xy(3.95, 3.75, 4.25, 2.95, 48), BASE_FLOOR_L3_Z - 0.02, BASE_CEIL_L3_Z
    )
    # Stairwell slab penetrations (connecting L1->L2 and L2->L3 cleanly through the intermediate slabs!)
    stair_well_12 = make_extruded_poly(
        'Well_12', ellipse_xy(BASE_WELL_12.x, BASE_WELL_12.y, BASE_RADIUS_12, BASE_RADIUS_12, 40),
        BASE_CEIL_L1_Z - 0.30, BASE_FLOOR_L2_Z + 0.50
    )
    stair_well_23 = make_extruded_poly(
        'Well_23', ellipse_xy(BASE_WELL_23.x, BASE_WELL_23.y, BASE_RADIUS_23, BASE_RADIUS_23, 40),
        BASE_CEIL_L2_Z - 0.30, BASE_FLOOR_L3_Z + 0.50
    )

    # --- 4. Crisp architectural aperture cutters for the 3 panoramic glazed fronts ---
    # Right side smoothly reaches X=8.85 at Y=[-1.15..+0.15] (strictly inside X=9.47..10.02 outer horn) to clear any inner SDF boss!
    l1_ap_poly = [
        (-8.45, -1.55), (-8.10, -2.55), (-7.00, -3.55), (-4.00, -4.15),
        (0.00, -4.35), (4.00, -4.15), (7.10, -3.45), (8.30, -2.25),
        (8.85, -1.15), (8.85, 0.15), (7.80, 0.45),
        (5.50, 0.25), (0.00, 0.15), (-5.50, 0.25), (-7.95, 0.35),
    ]
    cut_front_l1 = make_extruded_poly('Cut_Front_L1', l1_ap_poly, BASE_FLOOR_L1_Z - 0.03, BASE_CEIL_L1_Z)

    # L2 Front Panorama: arch top gently downward on outer front brow & left/right ends so ZERO brow pinhole occurs!
    def l2_top_z(x, y):
        z_top = BASE_CEIL_L2_Z
        if x < -2.2:
            t = min(1.0, (-2.2 - x) / 3.0)
            z_top -= 0.62 * (t * t)
        if x > 4.0:
            t = min(1.0, (x - 4.0) / 1.6)
            z_top -= 0.34 * (t * t)
        if y < -1.6:
            ty = min(1.0, (-1.6 - y) / 1.6)
            z_top -= 0.24 * (ty * ty)
        return z_top

    l2_ap_poly = [
        (-5.15, 0.45), (-4.85, -1.05), (-3.85, -2.25), (-1.40, -3.15),
        (1.50, -3.15), (4.25, -2.25), (5.35, -0.85), (5.55, 0.55),
        (4.65, 1.30), (0.00, 1.15), (-4.35, 1.30),
    ]
    cut_front_l2 = make_extruded_poly('Cut_Front_L2', l2_ap_poly, BASE_FLOOR_L2_Z - 0.02, BASE_CEIL_L2_Z, top_fn=l2_top_z)

    # L3 Crown Penthouse Front Panorama + Wide Left Terrace Doorway + Clean Right Louver Cheek:
    # Front-right sweeps cleanly past (6.20, 0.65) to vaporize any front stub while staying inside X<=6.72 so the curved right cradle stays unbroken!
    l3_ap_poly = [
        (0.55, 3.25), (0.80, 1.55), (2.15, 0.55), (4.10, 0.40),
        (6.20, 0.65), (6.68, 1.85), (6.72, 3.15),
        (6.05, 3.75), (3.95, 3.45), (1.40, 3.75),
    ]
    cut_front_l3 = make_extruded_poly('Cut_Front_L3', l3_ap_poly, BASE_FLOOR_L3_Z - 0.02, BASE_CEIL_L3_Z)

    cut_ground = hst.make_box_cutter('Cut_Ground', (-12.5, -10.5, -3.0), (12.5, 10.5, 0.018))

    # --- 5. Blender 5.2 OpenVDB Geometry Nodes SDF Graph ---
    host_mesh = bpy.data.meshes.new('_Host')
    host = bpy.data.objects.new('_Host', host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new('SDFShell', 'NODES')
    ng = bpy.data.node_groups.new('DuplexSafeSDF', 'GeometryNodeTree')
    mod.node_group = ng
    ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')

    def obj_to_sdf(obj, vox=SDF_VOXEL_M):
        oi = ng.nodes.new('GeometryNodeObjectInfo')
        oi.inputs['Object'].default_value = obj
        oi.transform_space = 'RELATIVE'
        m2s = ng.nodes.new('GeometryNodeMeshToSDFGrid')
        m2s.inputs['Voxel Size'].default_value = vox
        m2s.inputs['Band Width'].default_value = 3
        ng.links.new(oi.outputs['Geometry'], m2s.inputs['Mesh'])
        return m2s.outputs['SDF Grid']

    def sdf_bool(op, g1, g2_list):
        n = ng.nodes.new('GeometryNodeSDFGridBoolean')
        n.operation = op
        items = g2_list if isinstance(g2_list, list) else [g2_list]
        if op in ('UNION', 'INTERSECT'):
            ng.links.new(g1, n.inputs[1])
            for g in items:
                ng.links.new(g, n.inputs[1])
        else:
            ng.links.new(g1, n.inputs[0])
            for g in items:
                ng.links.new(g, n.inputs[1])
        return n.outputs['Grid']

    def sdf_mean_curv(g, iters):
        n = ng.nodes.new('GeometryNodeSDFGridMeanCurvature')
        n.inputs['Iterations'].default_value = iters
        ng.links.new(g, n.inputs['Grid'])
        return n.outputs['Grid']

    def sdf_fillet(g, iters):
        n = ng.nodes.new('GeometryNodeSDFGridFillet')
        n.inputs['Iterations'].default_value = iters
        ng.links.new(g, n.inputs['Grid'])
        return n.outputs['Grid']

    def sdf_offset(g, dist):
        n = ng.nodes.new('GeometryNodeSDFGridOffset')
        n.inputs['Distance'].default_value = dist
        ng.links.new(g, n.inputs['Grid'])
        return n.outputs['Grid']

    print("Running OpenVDB 3-storey hollow SDF...", flush=True)
    outer = sdf_bool(
        'UNION',
        obj_to_sdf(tripo),
        [obj_to_sdf(o) for o in (core_l1, core_l2, core_l3, bed_l2, bed_l3)],
    )
    outer = sdf_bool(
        'DIFFERENCE',
        outer,
        [obj_to_sdf(o) for o in (trim_rail_l2, trim_rail_l2_front, trim_rail_l3, trim_rail_l3_front)],
    )
    outer = sdf_mean_curv(outer, 4)

    safe_inner = sdf_offset(outer, -SHELL_WALL_M)
    room_union = sdf_bool(
        'UNION',
        obj_to_sdf(room_l1),
        [obj_to_sdf(o) for o in (room_l2, room_l3, stair_well_12, stair_well_23)],
    )
    interior_void = sdf_bool('INTERSECT', safe_inner, room_union)

    hollow = sdf_bool('DIFFERENCE', outer, interior_void)
    result = sdf_bool(
        'DIFFERENCE',
        hollow,
        [obj_to_sdf(o) for o in (cut_ground, cut_front_l1, cut_front_l2, cut_front_l3)],
    )
    result = sdf_fillet(result, 2)
    result = sdf_mean_curv(result, 1)

    g2m = ng.nodes.new('GeometryNodeGridToMesh')
    g2m.inputs['Threshold'].default_value = 0.0
    g2m.inputs['Adaptivity'].default_value = 0.025
    ng.links.new(result, g2m.inputs['Grid'])

    out_node = ng.nodes.new('NodeGroupOutput')
    ng.links.new(g2m.outputs['Mesh'], out_node.inputs['Geometry'])

    deps = bpy.context.evaluated_depsgraph_get()
    final_mesh = bpy.data.meshes.new_from_object(host.evaluated_get(deps))
    final_mesh.name = 'Tripo_Carved_Shell_Mesh'
    shell_obj = bpy.data.objects.new('Tripo_Carved_Shell', final_mesh)
    bpy.context.collection.objects.link(shell_obj)

    temp_objs = [
        host, tripo, core_l1, core_l2, core_l3, bed_l2, bed_l3,
        trim_rail_l2, trim_rail_l2_front, trim_rail_l3, trim_rail_l3_front,
        room_l1, room_l2, room_l3, stair_well_12, stair_well_23,
        cut_ground, cut_front_l1, cut_front_l2, cut_front_l3,
    ]
    for o in temp_objs:
        bpy.data.objects.remove(o, do_unlink=True)

    # Keep only largest connected shell component (eliminates any stray voxel islands)
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    bm.verts.ensure_lookup_table()
    visited = set()
    comps = []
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
        print(f"  Removing {len(comps) - 1} stray voxel components ({sum(len(c) for c in comps[1:])} verts)", flush=True)
        bmesh.ops.delete(bm, geom=[v for c in comps[1:] for v in c], context='VERTS')
        bm.to_mesh(shell_obj.data)
    bm.free()

    # Decimate smoothly to SHELL_TRI_TARGET
    shell_obj.data.calc_loop_triangles()
    cur = len(shell_obj.data.loop_triangles)
    print(f"  Raw SDF shell tris: {cur}", flush=True)
    if cur > SHELL_TRI_TARGET:
        bpy.ops.object.select_all(action='DESELECT')
        shell_obj.select_set(True)
        bpy.context.view_layer.objects.active = shell_obj
        dec = shell_obj.modifiers.new('Dec', 'DECIMATE')
        dec.ratio = SHELL_TRI_TARGET / cur
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    # Gently flatten horizontal terrace tops on the decimated shell so balustrades & furniture sit dead-level
    p = np.empty((len(shell_obj.data.vertices), 3), dtype='f4')
    shell_obj.data.vertices.foreach_get('co', p.ravel())
    x, y, z = p.T
    # Level 2 terrace top (~3.50 in base space -> 4.375 m after SCALE)
    m2 = (z > 3.36) & (z < 3.64)
    if np.any(m2):
        # Smooth ramp into BASE_DECK_L2_Z where interior of deck
        w2 = np.clip(1.0 - np.abs(z - BASE_DECK_L2_Z) / 0.14, 0.0, 1.0)
        z = np.where(m2, z + 0.65 * w2 * (BASE_DECK_L2_Z - z), z)
    # Level 3 terrace top (~6.00 in base space -> 7.500 m after SCALE)
    m3 = (z > 5.88) & (z < 6.12)
    if np.any(m3):
        w3 = np.clip(1.0 - np.abs(z - BASE_DECK_L3_Z) / 0.12, 0.0, 1.0)
        z = np.where(m3, z + 0.65 * w3 * (BASE_DECK_L3_Z - z), z)
    p[:, 2] = z
    shell_obj.data.vertices.foreach_set('co', p.ravel())
    shell_obj.data.update()

    # Apply exact uniform SCALE = 1.25x to shell & feature point clouds BEFORE PV fitting, UVs, fairing, and millwork!
    shell_obj.data.transform(Matrix.Diagonal((SCALE, SCALE, SCALE, 1.0)))
    shell_obj.data.update()
    for k in ('pv_crown', 'deck_wood'):
        if len(features[k]):
            features[k] = features[k] * SCALE

    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats['shell'])
    hst.box_project_uv(shell_obj, scale=0.35)
    for poly in shell_obj.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_duplex_skin(shell_obj.data)
    print('Skin fairing:', finish, flush=True)
    features['finish'] = finish
    shell_obj.data.calc_loop_triangles()
    print(f"Class-A Tripo shell (V6 {HEIGHT_M:.2f} m): {len(shell_obj.data.loop_triangles)} tris", flush=True)
    return shell_obj, features


# ---------------------------------------------------------------------------
# Stage 2: Coupled Crown Photovoltaic Roof Laminate (`roof_laminate.py`)
# ---------------------------------------------------------------------------
def build_crown_pv(shell, features, mats):
    """Fit single star-shaped elliptical PV laminate on the scaled 12.50 m 3rd-floor crown dome."""
    tree = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())
    shell.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    pts = features['pv_crown']
    pts = pts[(pts[:, 2] > 8.95 * SCALE) & (pts[:, 0] > 0.25 * SCALE) & (pts[:, 1] > 0.60 * SCALE)]
    field = roof_laminate.fit(
        pts, tree, (8.65 * SCALE, 10.35 * SCALE), inset=0.24 * SCALE, segments=88, rings=12
    )
    panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
    field['contact'] = report
    print('ROOF pv_crown:', report, flush=True)

    parts = [bmesh.new(), bmesh.new()]
    u = np.asarray(field['u'])
    axes = np.column_stack((u, [-u[1], u[0]]))
    uv = ((panel[:, :2] - field['origin']) @ axes) / (8.0 * 0.166)
    for bm, tris in zip(parts, (glass, rim)):
        layer = bm.loops.layers.uv.get('UVMap') or bm.loops.layers.uv.new('UVMap')
        verts = {k: bm.verts.new(panel[k]) for k in np.unique(tris)}
        for tri in tris:
            face = bm.faces.new(tuple(verts[k] for k in tri))
            for loop, k in zip(face.loops, tri):
                loop[layer].uv = uv[k]

    # CRITICAL: solar_pv_arrays MUST be created immediately before solar_pv_frames for CITYLIB1 run audit!
    cells = hst.link_mesh('solar_pv_arrays', parts[0], mats['solar'], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = hst.link_mesh('solar_pv_frames', parts[1], mats['frame'], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError('Photovoltaic surface intersects roof')

    spec = dict(support=shell.name, cells=cells.name, edging=edging.name, fields=[field])
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: Precision Curtain Walls, Teal Reveals, Entrance Door & Cedar Louvers
# ---------------------------------------------------------------------------
def build_curtain_bay(
    bvh, stations_xy, z_lo, z_hi, bm_teal, bm_frame, bm_glass, bm_steel,
    opened_bays=(), add_sill_reveal=True, recess_depth=0.22
):
    """Build planar-per-bay glazing + dark bronze mullions + shell-scribed teal head/sill/jamb reveals."""
    n_bays = len(stations_xy) - 1
    pts = [Vector((x, y, 0.0)) for x, y in stations_xy]

    # Outward normal at each station (facing generally -Y / outward from center)
    normals = []
    for i in range(len(pts)):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        # With stations ordered left (-X) -> right (+X), t points +X, so t x Z points -Y (outward front)!
        n = t.cross(Z).normalized()
        normals.append(n)

    # Top head & bottom sill bronze rails + deep teal reveals scribed cleanly UNDER shell brow (never protruding!)
    head_teal, head_frame = [], []
    sill_teal, sill_frame = [], []
    station_zh = []
    for i, (p, n) in enumerate(zip(pts, normals)):
        up_hit = bvh.ray_cast(Vector((p.x, p.y, 0.5 * (z_lo + z_hi))), Z, 4.0)[0]
        zh = min(z_hi, up_hit.z - 0.015) if up_hit is not None else z_hi
        station_zh.append(zh)
        head_teal.append([
            Vector((p.x, p.y, zh + 0.07)) - n * 0.24,
            Vector((p.x, p.y, zh + 0.07)) + n * (recess_depth * 0.65),
            Vector((p.x, p.y, zh - 0.03)) + n * (recess_depth * 0.55),
            Vector((p.x, p.y, zh - 0.03)) - n * 0.16,
        ])
        head_frame.append([
            Vector((p.x, p.y, zh + 0.015)) - n * 0.050,
            Vector((p.x, p.y, zh + 0.015)) + n * 0.050,
            Vector((p.x, p.y, zh - 0.052)) + n * 0.050,
            Vector((p.x, p.y, zh - 0.052)) - n * 0.050,
        ])
        if add_sill_reveal:
            sill_teal.append([
                Vector((p.x, p.y, z_lo - 0.06)) - n * 0.20,
                Vector((p.x, p.y, z_lo - 0.06)) + n * (recess_depth * 0.65),
                Vector((p.x, p.y, z_lo + 0.012)) + n * (recess_depth * 0.55),
                Vector((p.x, p.y, z_lo + 0.012)) - n * 0.14,
            ])
        sill_frame.append([
            Vector((p.x, p.y, z_lo - 0.01)) - n * 0.050,
            Vector((p.x, p.y, z_lo - 0.01)) + n * 0.050,
            Vector((p.x, p.y, z_lo + 0.026)) + n * 0.050,
            Vector((p.x, p.y, z_lo + 0.026)) - n * 0.050,
        ])

    fitted.sweep(bm_teal, head_teal)
    fitted.sweep(bm_frame, head_frame)
    if add_sill_reveal:
        fitted.sweep(bm_teal, sill_teal)
    for i in range(n_bays):
        if i in opened_bays:
            p0, p1 = pts[i], pts[i + 1]
            n_mid = (normals[i] + normals[i + 1]).normalized()
            for d in (-0.055, 0.055):
                fitted.sweep(
                    bm_steel,
                    [[p + n_mid * (d + v) + Z * (z_lo + h) for v, h in ((-0.009, 0.0), (0.009, 0.0), (0.009, 0.006), (-0.009, 0.006))]
                     for p in (p0, p1)]
                )
        else:
            fitted.sweep(bm_frame, [sill_frame[i], sill_frame[i + 1]])

    # Vertical bronze mullions fitted to actual per-station shell soffit height!
    for i, (p, n, zh) in enumerate(zip(pts, normals, station_zh)):
        if (i - 1) in opened_bays and i in opened_bays:
            continue
        t = Z.cross(n).normalized()
        ring = [
            Vector((p.x, p.y, z_lo - 0.015)) + t * dt + n * dn
            for dt, dn in (
                (-0.024, -0.048), (0.024, -0.048), (0.029, -0.043), (0.029, 0.043),
                (0.024, 0.048), (-0.024, 0.048), (-0.029, 0.043), (-0.029, -0.043),
            )
        ]
        fitted.prism(bm_frame, ring, Z * (zh - z_lo + 0.03))

    # Recessed teal end jamb cheek reveals (sleek architectural shadow reveals tucked under brow!)
    for idx, side in ((0, -1), (len(pts) - 1, 1)):
        p, n, zh = pts[idx], normals[idx], station_zh[idx]
        t = Z.cross(n).normalized() * side
        jamb = [
            Vector((p.x, p.y, z_lo - 0.04)) + t * dt + n * dn
            for dt, dn in (
                (-0.015, -0.30), (0.18, -0.30), (0.18, recess_depth * 0.60),
                (0.015, recess_depth * 0.60), (-0.015, 0.05),
            )
        ]
        fitted.prism(bm_teal, jamb, Z * (zh - z_lo + 0.09))

    # Planar-per-bay architectural glass panes fitted cleanly to per-station soffits!
    for i in range(n_bays):
        if i in opened_bays:
            continue
        p0, p1 = pts[i], pts[i + 1]
        zh0, zh1 = station_zh[i] - 0.035, station_zh[i + 1] - 0.035
        v0 = bm_glass.verts.new((p0.x, p0.y, z_lo + 0.02))
        v1 = bm_glass.verts.new((p1.x, p1.y, z_lo + 0.02))
        v2 = bm_glass.verts.new((p1.x, p1.y, zh1))
        v3 = bm_glass.verts.new((p0.x, p0.y, zh0))
        bm_glass.faces.new((v0, v1, v2, v3))
    return pts, station_zh


def build_seated_louvers(bvh, curve_pts, z_lo, z_hi, bm_cedar, bm_frame, bm_teal, blade_angle_deg=22.0):
    """Build vertical beveled cedar louvers seated cleanly at BOTH ends with GUARANTEED ZERO shell intersection!"""
    # Deep continuous curved teal backing wall tucked behind all louvers and meeting the shell cheek cleanly
    back_sections = []
    for px, py, nx, ny in curve_pts:
        p = Vector((px, py, 0.0))
        n = Vector((nx, ny, 0.0)).normalized()
        up_hit = bvh.ray_cast(Vector((px, py, 0.5 * (z_lo + z_hi))) - n * 0.28, Z, 4.0)[0]
        zh = min(z_hi + 0.06, up_hit.z + 0.04) if up_hit is not None else (z_hi + 0.06)
        back_sections.append([
            p - n * 0.52 + Z * (z_lo - 0.05),
            p - n * 0.24 + Z * (z_lo - 0.05),
            p - n * 0.24 + Z * zh,
            p - n * 0.52 + Z * zh,
        ])
    fitted.sweep(bm_teal, back_sections)

    # Top & bottom dark bronze louver rails (clamped inside clear shell height)
    for is_top in (False, True):
        rsecs = []
        for px, py, nx, ny in curve_pts:
            p = Vector((px, py, 0.0))
            n = Vector((nx, ny, 0.0)).normalized()
            mid_z = 0.5 * (z_lo + z_hi)
            hit = bvh.ray_cast(Vector((px, py, mid_z)), Z if is_top else -Z, 3.5)[0]
            if is_top:
                rz = min(z_hi - 0.025, hit.z - 0.032) if hit is not None else (z_hi - 0.025)
            else:
                rz = max(z_lo + 0.025, hit.z + 0.032) if hit is not None else (z_lo + 0.025)
            rsecs.append([
                p - n * 0.13 + Z * (rz - 0.024), p + n * 0.13 + Z * (rz - 0.024),
                p + n * 0.13 + Z * (rz + 0.024), p - n * 0.13 + Z * (rz + 0.024),
            ])
        fitted.sweep(bm_frame, rsecs)

    # Individual vertical beveled cedar blades — check 9 sample points around full blade perimeter so ZERO shell touch!
    for px, py, nx, ny in curve_pts[1:-1]:
        n = Vector((nx, ny, 0.0)).normalized()
        axis = n.copy()
        axis.rotate(Matrix.Rotation(math.radians(blade_angle_deg), 3, 'Z'))
        across = Z.cross(axis).normalized()
        z_bot = z_lo + 0.022
        z_top = z_hi - 0.022
        mid_z = 0.5 * (z_lo + z_hi)
        # Test full 3x3 grid across blade thickness/depth + safety clearance margin (35 mm!)
        blocked = False
        for dt in (-0.036, 0.0, 0.036):
            for dn in (-0.118, 0.0, 0.118):
                q = Vector((px, py, mid_z)) + across * dt + axis * dn
                # Reject if mid point itself is near shell side wall
                near_hit = bvh.find_nearest(q, 0.055)[0]
                if near_hit is not None:
                    blocked = True
                    break
                hit_up = bvh.ray_cast(q, Z, 3.5)[0]
                hit_dn = bvh.ray_cast(q, -Z, 3.5)[0]
                if hit_up is not None:
                    z_top = min(z_top, hit_up.z - 0.038)
                if hit_dn is not None:
                    z_bot = max(z_bot, hit_dn.z + 0.038)
            if blocked:
                break
        if blocked or (z_top - z_bot < 0.45):
            continue
        # Verify zero shell vertex/face within 25 mm along blade height!
        safe_bot, safe_top = z_bot, z_top
        for hz in np.linspace(z_bot, z_top, 12):
            for dt, dn in ((-0.034, -0.112), (0.034, -0.112), (0.034, 0.112), (-0.034, 0.112)):
                pt = Vector((px, py, hz)) + across * dt + axis * dn
                if bvh.find_nearest(pt, 0.025)[0] is not None:
                    if hz < mid_z:
                        safe_bot = max(safe_bot, hz + 0.035)
                    else:
                        safe_top = min(safe_top, hz - 0.035)
        if safe_top - safe_bot < 0.45:
            continue
        # Mathematically guarantee ZERO BVH triangle overlap between this cedar blade and Tripo_Carved_Shell!
        for _trim in range(8):
            if safe_top - safe_bot < 0.40:
                break
            ring = [
                Vector((px, py, safe_bot)) + across * dt + axis * dn
                for dt, dn in (
                    (-0.022, -0.110), (0.022, -0.110), (0.031, -0.095), (0.031, 0.095),
                    (0.022, 0.110), (-0.022, 0.110), (-0.031, 0.095), (-0.031, -0.095),
                )
            ]
            bm_test = bmesh.new()
            fitted.prism(bm_test, ring, Z * (safe_top - safe_bot))
            bmesh.ops.recalc_face_normals(bm_test, faces=bm_test.faces)
            tbvh = BVHTree.FromBMesh(bm_test)
            ov = tbvh.overlap(bvh)
            bm_test.free()
            if not ov:
                fitted.prism(bm_cedar, ring, Z * (safe_top - safe_bot))
                # Bronze seating sockets connecting cleanly from blade ends into top/bottom rails
                for sz0, sz1 in ((z_lo + 0.01, safe_bot + 0.015), (safe_top - 0.015, z_hi - 0.01)):
                    if sz1 > sz0 + 0.005:
                        sock = [
                            Vector((px, py, sz0)) + across * dt + axis * dn
                            for dt, dn in ((-0.024, -0.085), (0.024, -0.085), (0.024, 0.085), (-0.024, 0.085))
                        ]
                        fitted.prism(bm_frame, sock, Z * (sz1 - sz0))
                break
            safe_bot += 0.025
            safe_top -= 0.025


def build_exterior_kit_and_glazing(shell_obj, mats, out_dir: Path):
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_teal = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_led = bmesh.new()
    bm_steel = bmesh.new()
    bm_portal2 = bmesh.new()
    door_records = []

    # --- LEVEL 1: Left oval glazed lounge + teal pier + wide central panorama (open bay #4!) + slatted door + cedar louvers ---
    # Left oval glazing (4 curved bays, scaled by SCALE)
    l1_left_xy = [
        (x * SCALE, y * SCALE)
        for x, y in ((-7.75, -1.25), (-7.20, -2.05), (-6.10, -2.55), (-4.75, -2.82), (-3.35, -2.92))
    ]
    build_curtain_bay(bvh, l1_left_xy, FLOOR_L1_Z, CEIL_L1_Z, bm_teal, bm_frame, bm_glass, bm_steel, opened_bays=())

    # Deep teal structural pier between left lounge and central hall (matching shell_duplex-clean.png!)
    pier_xy = [(x * SCALE, y * SCALE) for x, y in ((-3.35, -2.98), (-2.65, -3.02), (-2.65, -2.25), (-3.35, -2.22))]
    fitted.prism(bm_teal, [Vector((x, y, FLOOR_L1_Z - 0.04)) for x, y in pier_xy], Z * (CEIL_L1_Z - FLOOR_L1_Z + 0.14))
    # Subtle warm architectural wall indicator sconce on teal pier (true 1:1 height ~1.05 m above deck!)
    sconce_z0 = DECK_L1_Z + 0.96
    hst.add_beam(bm_frame, (-3.00 * SCALE, -3.03 * SCALE, sconce_z0), (-3.00 * SCALE, -3.03 * SCALE, sconce_z0 + 0.18), 0.035, 0.025)
    hst.add_beam(bm_led, (-3.00 * SCALE, -3.05 * SCALE, sconce_z0 + 0.03), (-3.00 * SCALE, -3.05 * SCALE, sconce_z0 + 0.15), 0.015, 0.012)

    # Central expansive panorama (6 bays; bay #4 is OPEN walkable!)
    l1_center_xy = [
        (x * SCALE, y * SCALE)
        for x, y in (
            (-2.65, -2.96), (-1.38, -3.08), (-0.12, -3.14), (1.15, -3.14),
            (2.42, -3.08), (3.68, -2.96), (4.95, -2.76),
        )
    ]
    l1c_pts, l1c_zh = build_curtain_bay(
        bvh, l1_center_xy, FLOOR_L1_Z, CEIL_L1_Z,
        bm_teal, bm_frame, bm_glass, bm_steel, opened_bays=(4,)
    )
    # Interactive L1 Panorama Sliding Glass Door (bay 4, slides left cleanly behind fixed bay 3!)
    b4_p0, b4_p1 = l1c_pts[4], l1c_pts[5]
    b4_zt = min(l1c_zh[4], l1c_zh[5]) - 0.055
    b4_n = (b4_p1 - b4_p0).cross(Z).normalized()
    bm_s1f, bm_s1g, bm_s1s = interactive_doors.build_sliding_glass_leaf_bms(
        b4_p0, b4_p1, FLOOR_L1_Z, b4_zt, b4_n, track_offset=-0.055, handle_height=1.05, handle_side=0.22,
    )
    b4_piv = Vector((b4_p0.x, b4_p0.y, FLOOR_L1_Z))
    b4_u = (b4_p1 - b4_p0).normalized()
    b4_yaw = math.atan2(b4_u.y, b4_u.x)
    b4_slide = -(b4_p1 - b4_p0) * 0.94
    s1_glb, s1_sha = interactive_doors.export_door_glb(
        out_dir, 'l1_bay_slide',
        [
            ('frame', bm_s1f, mats['frame'], False, 35.0, 1.0),
            ('glass', bm_s1g, mats['glass'], False, 35.0, 0.5),
            ('steel', bm_s1s, mats['steel'], True, 35.0, 1.0),
        ],
        pivot=b4_piv, closed_yaw_rad=b4_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        'id': 'l1_bay_slide', 'glb': str(s1_glb), 'glb_sha256': s1_sha,
        'kind': 'sliding', 'initial_open': False,
        'pivot': [round(b4_piv.x, 4), round(b4_piv.y, 4), round(b4_piv.z, 4)],
        'closed_yaw_deg': round(math.degrees(b4_yaw), 3),
        'swing_deg': 0.0,
        'slide': [round(b4_slide.x, 4), round(b4_slide.y, 4), 0.0],
        'barrier': [[round(b4_p0.x, 4), round(b4_p0.y, 4)], [round(b4_p1.x, 4), round(b4_p1.y, 4)]],
        'z_range': [round(FLOOR_L1_Z, 3), round(b4_zt, 3)],
        'interact_radius': 2.6, 'sky_vis': 0.78, 'warm_lamp': 0.25, 'ao': 0.90,
    })

    # Right Wing Interactive Hinged Vertical-Slatted Timber Entrance Door (hinged at right jamb d_p1, swings inward!)
    d_p0 = Vector((4.95 * SCALE, -2.76 * SCALE, FLOOR_L1_Z))
    d_p1 = Vector((6.10 * SCALE, -2.40 * SCALE, FLOOR_L1_Z))
    d_u = (d_p1 - d_p0).normalized()
    d_n = d_u.cross(Z).normalized()   # faces -Y (outward front)
    d_w = (d_p1 - d_p0).length
    d_h = CEIL_L1_Z - FLOOR_L1_Z - 0.04
    d_c = 0.5 * (d_p0 + d_p1)
    # Static door bronze outer frame & threshold stay in master.glb!
    hst.add_beam(bm_frame, d_p0 - Z * 0.02, d_p0 + Z * (d_h + 0.04), 0.048, 0.075)
    hst.add_beam(bm_frame, d_p1 - Z * 0.02, d_p1 + Z * (d_h + 0.04), 0.048, 0.075)
    hst.add_beam(bm_frame, d_p0 + Z * (d_h + 0.02), d_p1 + Z * (d_h + 0.02), 0.058, 0.080)
    hst.add_beam(bm_steel, d_p0 + Z * 0.005, d_p1 + Z * 0.005, 0.14, 0.012)
    # Movable solid cedar entrance door leaf + bronze plank grooves + twin 1:1 pull bars + LED strip!
    bm_door = bmesh.new()
    bm_door_frame = bmesh.new()
    bm_door_steel = bmesh.new()
    bm_door_led = bmesh.new()
    leaf_corners = [
        d_c + d_u * (-d_w * 0.46) + d_n * 0.042 + Z * 0.01,
        d_c + d_u * (d_w * 0.46) + d_n * 0.042 + Z * 0.01,
        d_c + d_u * (d_w * 0.46) - d_n * 0.042 + Z * 0.01,
        d_c + d_u * (-d_w * 0.46) - d_n * 0.042 + Z * 0.01,
    ]
    fitted.prism(bm_door, leaf_corners, Z * (d_h - 0.02))
    pull_center_z = DECK_L1_Z + ENTRY_HANDLE_CENTER_ABOVE_DECK_M
    for sign in (1.0, -1.0):
        for frac in np.linspace(-0.38, 0.38, 9):
            gp = d_c + d_u * (d_w * frac) + d_n * (sign * 0.045)
            hst.add_beam(bm_door_frame, gp + Z * 0.02, gp + Z * (d_h - 0.03), 0.006, 0.007)
        pull_xy = d_c + d_u * (-d_w * 0.18) + d_n * (sign * 0.102)
        pull_bot = Vector((pull_xy.x, pull_xy.y, pull_center_z - 0.45))
        pull_top = Vector((pull_xy.x, pull_xy.y, pull_center_z + 0.45))
        hst.add_beam(bm_door_steel, pull_bot, pull_top, 0.020, 0.020)
        for hz_off in (-0.33, 0.33):
            sp = Vector((pull_xy.x, pull_xy.y, pull_center_z + hz_off))
            hst.add_beam(bm_door_steel, sp - d_n * (sign * 0.062), sp, 0.014, 0.014)
        led_base = d_c + d_u * (d_w * 0.41) + d_n * (sign * 0.052)
        hst.add_beam(bm_door_led, led_base + Z * 0.10, led_base + Z * (d_h - 0.10), 0.012, 0.008)
    e_piv = Vector((d_p1.x, d_p1.y, FLOOR_L1_Z))
    e_u = (d_p0 - d_p1).normalized()
    e_yaw = math.atan2(e_u.y, e_u.x)
    e_glb, e_sha = interactive_doors.export_door_glb(
        out_dir, 'main_entry',
        [
            ('wood', bm_door, mats['cedar'], True, 35.0, 0.55),
            ('frame', bm_door_frame, mats['frame'], False, 35.0, 1.0),
            ('steel', bm_door_steel, mats['steel'], True, 35.0, 1.0),
            ('led', bm_door_led, mats['led'], False, 35.0, 1.0),
        ],
        pivot=e_piv, closed_yaw_rad=e_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        'id': 'main_entry', 'glb': str(e_glb), 'glb_sha256': e_sha,
        'kind': 'hinged', 'initial_open': False,
        'pivot': [round(e_piv.x, 4), round(e_piv.y, 4), round(e_piv.z, 4)],
        'closed_yaw_deg': round(math.degrees(e_yaw), 3),
        'swing_deg': -94.0,
        'slide': [0.0, 0.0, 0.0],
        'barrier': [[round(d_p0.x, 4), round(d_p0.y, 4)], [round(d_p1.x, 4), round(d_p1.y, 4)]],
        'z_range': [round(FLOOR_L1_Z, 3), round(FLOOR_L1_Z + d_h, 3)],
        'interact_radius': 2.6, 'sky_vis': 0.72, 'warm_lamp': 0.28, 'ao': 0.88,
    })

    # Right Wing Vertical Cedar Brise-Soleil Louvers (true 1:1 blade profile, 17 blades across scaled curve!)
    l1_louver_pts = []
    for k in range(17):
        t = k / 16.0
        ang = math.radians(-76.0 + t * 80.0)
        px = (5.45 + 2.75 * math.cos(ang)) * SCALE
        py = (0.18 + 2.62 * math.sin(ang)) * SCALE
        nx, ny = math.cos(ang), math.sin(ang)
        l1_louver_pts.append((px, py, nx, ny))
    # Bridge door right jamb cleanly to louver curve start with a dark-teal cheek
    l1_start = Vector((l1_louver_pts[0][0], l1_louver_pts[0][1], FLOOR_L1_Z))
    fitted.prism(
        bm_teal,
        [d_p1 + d_n * 0.06 - Z * 0.04, l1_start + d_n * 0.06 - Z * 0.04,
         l1_start - d_n * 0.38 - Z * 0.04, d_p1 - d_n * 0.38 - Z * 0.04],
        Z * (d_h + 0.10),
    )
    build_seated_louvers(bvh, l1_louver_pts, FLOOR_L1_Z, CEIL_L1_Z, bm_cedar, bm_frame, bm_teal, blade_angle_deg=18.0)

    # --- LEVEL 2: Panoramic Curved Curtain Wall (7 bays tucked cleanly under L2 ceramic brow!) + Wide Terrace Doorway ---
    l2_xy = []
    for k in range(8):
        t = k / 7.0
        ang = math.radians(-156.0 + t * 114.0)
        px = (-0.05 + 4.88 * math.cos(ang)) * SCALE
        py = (0.72 + 2.95 * math.sin(ang)) * SCALE
        l2_xy.append((px, py))
    build_curtain_bay(bvh, l2_xy, FLOOR_L2_Z, CEIL_L2_Z, bm_teal, bm_frame, bm_glass, bm_steel, opened_bays=(), recess_depth=0.20)

    # Level 2 right-side teal pier & wide openable warm-cedar-lined terrace doorway (matches shell_duplex-clean.png!)
    p2_a = Vector((l2_xy[-1][0], l2_xy[-1][1], FLOOR_L2_Z))
    p2_b = Vector((5.05 * SCALE, 0.55 * SCALE, FLOOR_L2_Z))
    u2 = (p2_b - p2_a).normalized()
    n2 = u2.cross(Z).normalized()
    fitted.prism(
        bm_teal,
        [p2_a + u2 * du + n2 * dn - Z * 0.04 for du, dn in ((-0.04, -0.24), (0.38, -0.24), (0.38, 0.14), (-0.04, 0.14))],
        Z * (CEIL_L2_Z - FLOOR_L2_Z + 0.06),
    )
    door2_0 = p2_a + u2 * 0.38
    door2_1 = p2_b
    for dp in (door2_0, door2_1):
        fitted.prism(
            bm_portal2,
            [dp + u2 * du + n2 * dn for du, dn in ((-0.04, -0.17), (0.04, -0.17), (0.04, 0.17), (-0.04, 0.17))],
            Z * (CEIL_L2_Z - FLOOR_L2_Z - 0.06),
        )
    hst.add_beam(bm_portal2, door2_0 + Z * (CEIL_L2_Z - FLOOR_L2_Z - 0.06), door2_1 + Z * (CEIL_L2_Z - FLOOR_L2_Z - 0.06), 0.17, 0.052)
    hst.add_beam(bm_led, door2_0 + Z * (CEIL_L2_Z - FLOOR_L2_Z - 0.12), door2_1 + Z * (CEIL_L2_Z - FLOOR_L2_Z - 0.12), 0.020, 0.012)
    hst.add_beam(bm_steel, door2_0 + Z * 0.004, door2_1 + Z * 0.004, 0.14, 0.008)
    # Interactive L2 Hinged Bronze-Framed Glass Terrace Door (hinged at door2_1, swings inward!)
    d2_a = door2_0 + u2 * 0.045
    d2_b = door2_1 - u2 * 0.045
    d2_zt = CEIL_L2_Z - 0.12
    bm_d2f, bm_d2g, bm_d2s = interactive_doors.build_sliding_glass_leaf_bms(
        d2_a, d2_b, FLOOR_L2_Z, d2_zt, n2, track_offset=0.0, handle_height=1.05, handle_side=0.18,
    )
    d2_piv = Vector((d2_b.x, d2_b.y, FLOOR_L2_Z))
    d2_u = (d2_a - d2_b).normalized()
    d2_yaw = math.atan2(d2_u.y, d2_u.x)
    d2_glb, d2_sha = interactive_doors.export_door_glb(
        out_dir, 'l2_terrace_door',
        [
            ('frame', bm_d2f, mats['frame'], False, 35.0, 1.0),
            ('glass', bm_d2g, mats['glass'], False, 35.0, 0.5),
            ('steel', bm_d2s, mats['steel'], True, 35.0, 1.0),
        ],
        pivot=d2_piv, closed_yaw_rad=d2_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        'id': 'l2_terrace_door', 'glb': str(d2_glb), 'glb_sha256': d2_sha,
        'kind': 'hinged', 'initial_open': False,
        'pivot': [round(d2_piv.x, 4), round(d2_piv.y, 4), round(d2_piv.z, 4)],
        'closed_yaw_deg': round(math.degrees(d2_yaw), 3),
        'swing_deg': -94.0,
        'slide': [0.0, 0.0, 0.0],
        'barrier': [[round(door2_0.x, 4), round(door2_0.y, 4)], [round(door2_1.x, 4), round(door2_1.y, 4)]],
        'z_range': [round(FLOOR_L2_Z, 3), round(d2_zt, 3)],
        'interact_radius': 2.6, 'sky_vis': 0.80, 'warm_lamp': 0.25, 'ao': 0.90,
    })

    # --- LEVEL 3: Crown Penthouse Glazing (4 generous bays: bay #0 interactive sliding glass door to upper terrace!) + Right Cedar Louvers ---
    l3_angles = [-156.0, -118.0, -99.3, -80.7, -62.0]
    l3_xy = [
        ((3.85 + 2.85 * math.cos(math.radians(a))) * SCALE, (3.55 + 2.22 * math.sin(math.radians(a))) * SCALE)
        for a in l3_angles
    ]
    l3_pts, l3_zh = build_curtain_bay(
        bvh, l3_xy, FLOOR_L3_Z, CEIL_L3_Z,
        bm_teal, bm_frame, bm_glass, bm_steel, opened_bays=(0,), recess_depth=0.18
    )
    # Interactive L3 Penthouse Sliding Glass Terrace Door (bay 0, slides right cleanly behind fixed bay 1!)
    l3_p0, l3_p1 = l3_pts[0], l3_pts[1]
    l3_zt = min(l3_zh[0], l3_zh[1]) - 0.055
    l3_n = (l3_p1 - l3_p0).cross(Z).normalized()
    bm_s3f, bm_s3g, bm_s3s = interactive_doors.build_sliding_glass_leaf_bms(
        l3_p0, l3_p1, FLOOR_L3_Z, l3_zt, l3_n, track_offset=-0.055, handle_height=1.05, handle_side=0.22,
    )
    l3_piv = Vector((l3_p0.x, l3_p0.y, FLOOR_L3_Z))
    l3_u = (l3_p1 - l3_p0).normalized()
    l3_yaw = math.atan2(l3_u.y, l3_u.x)
    l3_slide = (l3_p1 - l3_p0) * 0.92
    s3_glb, s3_sha = interactive_doors.export_door_glb(
        out_dir, 'l3_terrace_slide',
        [
            ('frame', bm_s3f, mats['frame'], False, 35.0, 1.0),
            ('glass', bm_s3g, mats['glass'], False, 35.0, 0.5),
            ('steel', bm_s3s, mats['steel'], True, 35.0, 1.0),
        ],
        pivot=l3_piv, closed_yaw_rad=l3_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        'id': 'l3_terrace_slide', 'glb': str(s3_glb), 'glb_sha256': s3_sha,
        'kind': 'sliding', 'initial_open': False,
        'pivot': [round(l3_piv.x, 4), round(l3_piv.y, 4), round(l3_piv.z, 4)],
        'closed_yaw_deg': round(math.degrees(l3_yaw), 3),
        'swing_deg': 0.0,
        'slide': [round(l3_slide.x, 4), round(l3_slide.y, 4), 0.0],
        'barrier': [[round(l3_p0.x, 4), round(l3_p0.y, 4)], [round(l3_p1.x, 4), round(l3_p1.y, 4)]],
        'z_range': [round(FLOOR_L3_Z, 3), round(l3_zt, 3)],
        'interact_radius': 2.6, 'sky_vis': 0.82, 'warm_lamp': 0.25, 'ao': 0.90,
    })

    # Level 3 Right Wing Cedar Louvers (tucked cleanly inside continuous curved ceramic cradle, 12 blades!)
    l3_louver_pts = []
    for k in range(12):
        t = k / 11.0
        ang = math.radians(-62.0 + t * 50.0)
        px = (3.95 + 2.66 * math.cos(ang)) * SCALE
        py = (3.55 + 2.08 * math.sin(ang)) * SCALE
        nx, ny = math.cos(ang), math.sin(ang)
        l3_louver_pts.append((px, py, nx, ny))
    build_seated_louvers(bvh, l3_louver_pts, FLOOR_L3_Z, CEIL_L3_Z, bm_cedar, bm_frame, bm_teal, blade_angle_deg=20.0)

    for bm in (bm_teal, bm_frame, bm_glass, bm_cedar, bm_led, bm_steel, bm_portal2):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh('teal_reveals', bm_teal, mats['teal'], smooth=True, sharp_deg=42.0, uv_scale=0.5),
        hst.link_mesh('glazing_frames', bm_frame, mats['frame'], smooth=False, uv_scale=1.0),
        hst.link_mesh('architectural_glass', bm_glass, mats['glass'], smooth=False, uv_scale=0.5),
        hst.link_mesh('cedar_louvers', bm_cedar, mats['cedar'], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh('l2_terrace_portal_cedar', bm_portal2, mats['cedar'], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh('arch_led_coves', bm_led, mats['led'], smooth=False, uv_scale=1.0),
        hst.link_mesh('arch_steel_hardware', bm_steel, mats['steel'], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 4: Curved Glass Terrace Balustrades (Level 2 & Level 3)
# ---------------------------------------------------------------------------
def add_balustrade_run(pts, z_base, height, closed, bm_glass, bm_frame, bm_steel):
    """Build sleek curved glass balustrade + bronze base shoe + bronze handrail + subtle vertical posts."""
    n = len(pts)
    shoe_secs, rail_secs, glass_cols = [], [], []
    for i in range(n):
        p = pts[i]
        if closed:
            t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
        elif i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        out = t.cross(Z).normalized()
        base = Vector((p.x, p.y, z_base))
        # Bronze base channel shoe embedded 2 cm into deck slab
        shoe_secs.append([
            base - out * 0.026 - Z * 0.020, base + out * 0.026 - Z * 0.020,
            base + out * 0.026 + Z * 0.055, base - out * 0.026 + Z * 0.055,
        ])
        # Sleek bronze rounded top handrail
        rail_secs.append([
            base - out * 0.022 + Z * (height - 0.022), base + out * 0.022 + Z * (height - 0.022),
            base + out * 0.022 + Z * (height + 0.020), base - out * 0.022 + Z * (height + 0.020),
        ])
        glass_cols.append([base + Z * 0.050, base + Z * (height - 0.020)])

    fitted.sweep(bm_frame, shoe_secs, loop=closed)
    fitted.sweep(bm_frame, rail_secs, loop=closed)
    fitted.sweep(bm_glass, glass_cols, loop=closed, closed=False)

    # Discreet slender vertical mullion clamps every ~3 segments (plus ends if open)
    step = max(2, n // 24) if closed else max(2, n // 14)
    indices = list(range(0, n, step))
    if not closed and (n - 1) not in indices:
        indices.append(n - 1)
    for i in indices:
        p = pts[i]
        base = Vector((p.x, p.y, z_base))
        ring = [base + fitted.polar(a * 60.0) * 0.015 + Z * 0.02 for a in range(6)]
        fitted.prism(bm_steel, ring, Z * (height - 0.03))


def build_terrace_balustrades(shell_obj, mats):
    """Extract exact Level 2 & Level 3 terrace outer edges from scaled Tripo_Carved_Shell and fit true 1:1 1.05 m balustrades."""
    bm_glass = bmesh.new()
    bm_frame = bmesh.new()
    bm_steel = bmesh.new()
    rail_h = BALUSTRADE_HEIGHT_M - 0.020  # rail top surface sits at z_base + 1.050 m exactly!

    # 1. Level 2 full 360-degree panoramic terrace balustrade (inset 0.52*SCALE from shell outer lip at Z=3.36*SCALE)
    loops_l2 = slice_loops(shell_obj, 3.36 * SCALE)
    outer_l2 = max(loops_l2, key=lambda r: abs(poly_area(r)))
    rail_l2_raw = simplify_and_offset(outer_l2, step=0.14 * SCALE, inset=0.52 * SCALE, smooth_iters=4)
    rail_l2 = resample_closed(rail_l2_raw, 72)
    add_balustrade_run(rail_l2, DECK_L2_Z, rail_h, closed=True, bm_glass=bm_glass, bm_frame=bm_frame, bm_steel=bm_steel)

    # 2. Level 3 upper terrace balustrade: wraps ONLY the exposed left/front-left upper terrace,
    # terminating cleanly into the left-front & rear-left cheeks of the 3rd-floor crown pod (matches shell_duplex-clean.png!)
    loops_l3_deck = slice_loops(shell_obj, 5.88 * SCALE)
    outer_l3_deck = max(loops_l3_deck, key=lambda r: abs(poly_area(r)))
    deck_ring = resample_closed(simplify_and_offset(outer_l3_deck, step=0.12 * SCALE, inset=0.40 * SCALE, smooth_iters=4), 72)

    # Keep ONLY the left/front-left terrace arc strictly outside the 3rd-floor crown pod zone!
    def is_l3_terrace_edge(p):
        if p.x > 1.35 * SCALE:
            return False
        if ((p.x - 3.95 * SCALE) / (3.25 * SCALE)) ** 2 + ((p.y - 3.75 * SCALE) / (2.75 * SCALE)) ** 2 < 1.0:
            return False
        return True

    outside_mask = [is_l3_terrace_edge(p) for p in deck_ring]
    n = len(deck_ring)
    best_run = []
    if any(outside_mask) and not all(outside_mask):
        start = next(i for i in range(n) if outside_mask[i] and not outside_mask[(i - 1) % n])
        cur_run = []
        for k in range(n):
            idx = (start + k) % n
            if outside_mask[idx]:
                cur_run.append(deck_ring[idx])
            else:
                if len(cur_run) > len(best_run):
                    best_run = cur_run
                cur_run = []
        if len(cur_run) > len(best_run):
            best_run = cur_run
    if len(best_run) >= 6:
        # Smooth organic return into front-center & rear-left cheeks of the 3rd-floor crown pod
        front_arc_return = [
            Vector((1.35 * SCALE, -0.75 * SCALE, DECK_L3_Z)),
            Vector((1.75 * SCALE, 0.25 * SCALE, DECK_L3_Z)),
            Vector((2.32 * SCALE, 1.25 * SCALE, DECK_L3_Z)),
        ]
        rear_cheek = Vector((0.88 * SCALE, 5.25 * SCALE, DECK_L3_Z))
        if best_run[0].y < best_run[-1].y:
            trimmed = [p for p in best_run if not (p.y < 0.0 and p.x > 0.65 * SCALE)]
            run_pts = [*reversed(front_arc_return), *trimmed, rear_cheek]
        else:
            trimmed = [p for p in best_run if not (p.y < 0.0 and p.x > 0.65 * SCALE)]
            run_pts = [rear_cheek, *trimmed, *front_arc_return]
        for _ in range(2):
            nxt = [run_pts[0]]
            for i in range(1, len(run_pts) - 1):
                nxt.append(0.25 * run_pts[i - 1] + 0.50 * run_pts[i] + 0.25 * run_pts[i + 1])
            nxt.append(run_pts[-1])
            run_pts = nxt
        rail_l3 = resample_open(run_pts, 38)
        add_balustrade_run(rail_l3, DECK_L3_Z, rail_h, closed=False, bm_glass=bm_glass, bm_frame=bm_frame, bm_steel=bm_steel)

    for bm in (bm_glass, bm_frame, bm_steel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh('balustrade_glass', bm_glass, mats['glass'], smooth=False, uv_scale=0.5),
        hst.link_mesh('balustrade_frame', bm_frame, mats['frame'], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh('balustrade_posts', bm_steel, mats['steel'], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 5: Ground Timber Deck, Stone Approach Steps, Bollards & Buried Plinth
# ---------------------------------------------------------------------------
def build_deck_steps_and_foundation(shell_obj, features, mats):
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    objs = []

    # 1. Sweeping curved front timber deck (matching `shell_duplex-clean.png` — fits flush inside scaled ceramic rim!)
    bm_deck = bmesh.new()
    bm_tled = bmesh.new()
    loops_base = slice_loops(shell_obj, 0.36 * SCALE)
    outer_base = max(loops_base, key=lambda r: abs(poly_area(r)))
    deck_inset = simplify_and_offset(outer_base, step=0.14 * SCALE, inset=0.28 * SCALE, smooth_iters=4)
    n_di = len(deck_inset)
    mask = [p.y <= -1.20 * SCALE for p in deck_inset]
    if any(mask):
        start = next((i for i in range(n_di) if mask[i] and not mask[(i - 1) % n_di]), 0)
        arc = []
        for k in range(n_di):
            idx = (start + k) % n_di
            if mask[idx]:
                arc.append(deck_inset[idx])
            elif arc:
                break
        if len(arc) >= 8:
            deck_outline = [Vector((p.x, p.y, 0.0)) for p in arc]
            deck_outline.extend([
                Vector((7.5 * SCALE, -1.25 * SCALE, 0.0)),
                Vector((0.0, -2.55 * SCALE, 0.0)),
                Vector((-7.5 * SCALE, -1.25 * SCALE, 0.0)),
            ])
            fitted.top_slab(bm_deck, deck_outline, DECK_L1_Z, DECK_L1_Z - 0.06, bevel=0.012)
            # Subtle warm recessed under-lip LED ribbon along the sweeping front ceramic curve!
            led_arc = [p for p in arc if p.y < -4.2 * SCALE and -6.2 * SCALE < p.x < 3.2 * SCALE]
            for a, b in zip(led_arc, led_arc[1:]):
                if (b - a).length < 1.5:
                    hst.add_beam(bm_tled, Vector((a.x, a.y, 0.22 * SCALE)), Vector((b.x, b.y, 0.22 * SCALE)), 0.018, 0.012)
    bmesh.ops.recalc_face_normals(bm_deck, faces=bm_deck.faces)
    bmesh.ops.recalc_face_normals(bm_tled, faces=bm_tled.faces)
    objs.append(hst.link_mesh('terrace_deck', bm_deck, mats['deck'], smooth=True, sharp_deg=35.0, uv_scale=0.55))
    objs.append(hst.link_mesh('terrace_lip_led', bm_tled, mats['led'], smooth=False, uv_scale=1.0))

    # 2. Four crisp pale stone approach steps on front-right (0 -> DECK_L1_Z = 0.5625 m, 0.141 m riser each, flush to scaled ceramic lip!)
    bm_steps = bmesh.new()
    bm_boll_m = bmesh.new()
    bm_boll_l = bmesh.new()

    step_origin = Vector((PRIMARY_ENTRY[0], PRIMARY_ENTRY[1], 0.0))
    step_in = Vector((-0.44, 0.898, 0.0)).normalized()
    step_side = Z.cross(step_in).normalized()

    for j, (s0, s1, half_w, top_z) in enumerate([
        (-0.42, 0.24, 1.48, 0.141),
        (0.18, 0.80, 1.42, 0.282),
        (0.74, 1.34, 1.36, 0.422),
        (1.28, 1.85, 1.30, DECK_L1_Z - 0.004),
    ]):
        outline = [
            step_origin + step_in * s0 - step_side * half_w,
            step_origin + step_in * s0 + step_side * half_w,
            step_origin + step_in * s1 + step_side * half_w,
            step_origin + step_in * s1 - step_side * half_w,
        ]
        fitted.top_slab(bm_steps, outline, top_z, -0.10 if j == 0 else 0.01, bevel=0.012)
        if j >= 1:
            p_l = step_origin + step_in * (s0 - 0.01) - step_side * (half_w - 0.08) + Z * (top_z - 0.04)
            p_r = step_origin + step_in * (s0 - 0.01) + step_side * (half_w - 0.08) + Z * (top_z - 0.04)
            hst.add_beam(bm_boll_l, p_l, p_r, 0.010, 0.012)

    for bx, by in [
        (step_origin.x - step_side.x * 1.78, step_origin.y - step_side.y * 1.78),
        (step_origin.x + step_side.x * 1.78, step_origin.y + step_side.y * 1.78),
        (-5.65 * SCALE, -6.55 * SCALE),
    ]:
        for bm, rad, z0, z1 in (
            (bm_boll_m, 0.056, -0.12, 0.40),
            (bm_boll_l, 0.042, 0.396, 0.53),
            (bm_boll_m, 0.056, 0.528, 0.57),
            (bm_boll_m, 0.075, -0.02, 0.05),
        ):
            fitted.prism(
                bm,
                [Vector((bx + rad * math.cos(a), by + rad * math.sin(a), z0)) for a in np.linspace(0, math.tau, 12, endpoint=False)],
                Z * (z1 - z0),
            )

    # 3. Buried retaining hillside stone plinth (inset 0.58*SCALE under ceramic belly, bottom fixed at SKIRT_BOTTOM_Z = -1.80 m!)
    bm_skirt = bmesh.new()
    sk_ring = resample_closed(simplify_and_offset(outer_base, step=0.18 * SCALE, inset=0.58 * SCALE, smooth_iters=3), 72)
    sk_top = [bm_skirt.verts.new((p.x, p.y, 0.14 * SCALE)) for p in sk_ring]
    sk_bot = [bm_skirt.verts.new((p.x * 0.99, p.y * 0.99, SKIRT_BOTTOM_Z)) for p in sk_ring]
    for i in range(len(sk_top)):
        j = (i + 1) % len(sk_top)
        bm_skirt.faces.new((sk_top[i], sk_top[j], sk_bot[j], sk_bot[i]))
    bm_skirt.faces.new(list(reversed(sk_bot)))

    for bm in (bm_steps, bm_boll_m, bm_boll_l, bm_skirt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        hst.link_mesh('entry_steps', bm_steps, mats['stone'], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh('garden_bollards_body', bm_boll_m, mats['frame'], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh('garden_bollards_led', bm_boll_l, mats['led'], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh('foundation_plinth', bm_skirt, mats['dark_stone'], smooth=True, sharp_deg=45.0, uv_scale=0.4),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 6: 3-Storey Interior Oak Floors, LED Cove Rings, Spiral Staircases, Kitchen & Curtains
# ---------------------------------------------------------------------------
def build_spiral_stair(
    well, radius, z_bot, z_top, risers, start_deg, end_deg,
    bm_oak, bm_steel, bm_glass, add_landing_guard=True, slab_depth=0.45
):
    """Build one clean 1:1 human-ergonomic spiral stair (riser <= 0.158 m, handrail = 1.02 m, bent glass guard)."""
    def tread_sec(idx):
        a = start_deg + (end_deg - start_deg) * (idx / risers)
        h = z_bot + (z_top - z_bot) * (idx / risers)
        return a, h

    # Tapered oak treads + steel risers
    for j in range(risers):
        a, _ = tread_sec(j)
        b, z = tread_sec(j + 1)
        fp = [well + fitted.polar(t) * (radius - 0.065) for t in np.linspace(b - 0.5, a + 0.5, 4)]
        fp.extend((well + fitted.polar(a + 0.5) * 0.16, well + fitted.polar(b - 0.5) * 0.16))
        fitted.top_slab(bm_oak, fp, z, z - 0.052, bevel=0.006)
        ctr = well + fitted.polar(0.5 * (a + b)) * (radius * 0.62)
        post = [ctr + fitted.polar(t) * 0.044 + Z * (z - 0.155) for t in range(0, 360, 45)]
        fitted.prism(bm_steel, post, Z * 0.105)

    # Top fan landing flush with upper floor
    fan = [well + fitted.polar(t) * (radius - 0.032) for t in np.linspace(end_deg - 48.0, end_deg, 10)]
    fan.extend((well + fitted.polar(end_deg) * 0.14, well + fitted.polar(end_deg - 48.0) * 0.14))
    fitted.top_slab(bm_oak, fan, z_top, z_top - 0.11, bevel=0.005)
    # Central steel newel column (top at z_top + STAIR_GUARD_HEIGHT_M + 0.024)
    fitted.prism(
        bm_steel,
        [well + fitted.polar(i * 20.0) * 0.155 + Z * (z_bot - 0.02) for i in range(18)],
        Z * (z_top - z_bot + STAIR_GUARD_HEIGHT_M + 0.04),
    )

    def helix(bm, r, off, section):
        fitted.sweep(
            bm,
            [[well + fitted.polar(a) * (r + dx) + Z * (h + off + dz) for dx, dz in section]
             for a, h in (tread_sec(k * 0.5) for k in range(2 * risers + 1))]
        )

    hand = [(0.028 * math.cos(i * math.tau / 8), 0.024 * math.sin(i * math.tau / 8)) for i in range(8)]
    helix(bm_steel, radius * 0.62, -0.072, [(-0.050, -0.048), (0.050, -0.048), (0.050, 0.048), (-0.050, 0.048)])
    helix(bm_oak, radius - 0.068, STAIR_GUARD_HEIGHT_M, hand)
    helix(bm_oak, 0.175, STAIR_GUARD_HEIGHT_M, hand)

    # Curved stair glass balustrade + base shoe (trim 1 tread at bottom entry & top exit for generous open throat!)
    contacts = []
    for j in range(2, 2 * risers - 1):
        a, z = tread_sec(j * 0.5)
        contacts.append([well + fitted.polar(a) * (radius - 0.064) + Z * (z + dz) for dz in (0.008, STAIR_GUARD_HEIGHT_M - 0.01)])
    fitted.sweep(bm_glass, contacts, closed=False)
    helix(bm_steel, radius - 0.068, 0.044, [(-0.016, -0.022), (0.016, -0.022), (0.016, 0.022), (-0.016, 0.022)])

    if add_landing_guard:
        # Upper landing semicircular glass guard joining top of helical rail (end_deg+16) around to end_deg+280,
        # leaving a generous 96-deg open exit throat centered at end_deg-32 deg!
        angles = np.linspace(end_deg + 16.0, end_deg + 280.0, 34)
        rim = [well + fitted.polar(a) * (radius + 0.015) + Z * z_top for a in angles]
        fitted.sweep(bm_glass, [[p, p + Z * (STAIR_GUARD_HEIGHT_M - 0.01)] for p in rim], closed=False)
        for bm, h, shape in (
            (bm_oak, STAIR_GUARD_HEIGHT_M, hand),
            (bm_steel, 0.022, [(-0.018, -0.022), (0.018, -0.022), (0.018, 0.022), (-0.018, 0.022)]),
        ):
            fitted.sweep(bm, [[p + fitted.polar(a) * dx + Z * (h + dz) for dx, dz in shape] for p, a in zip(rim, angles)])
        # Steel stairwell trim ring capping the full slab cutout depth down to ceiling below!
        fitted.sweep(
            bm_steel,
            [[well + fitted.polar(i * 10.0) * r + Z * h
              for r, h in ((radius - 0.035, z_top - 0.005), (radius + 0.045, z_top - 0.005),
                           (radius + 0.045, z_top - slab_depth), (radius - 0.035, z_top - slab_depth))]
             for i in range(36)],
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

    strip([[well + fitted.polar(a) * r + Z * z for r in (0.18, radius - 0.055)]
           for a, z in (tread_sec(k * 0.5) for k in range(2 * risers + 1))])
    strip([[well + fitted.polar(a) * r + Z * z_top for r in (0.15, radius + 0.020)]
           for a in np.linspace(end_deg - 52.0, end_deg + 5.0, 12)])


def floor_with_holes(bm, perimeter, holes=()):
    """Tessellate a floor polygon with 0, 1, or 2 circular stairwell cutouts."""
    loops = [perimeter, *holes]
    verts = [bm.verts.new(p) for path in loops for p in path]
    for tri in tessellate_polygon(loops):
        face = bm.faces.new([verts[i] for i in tri])
        face.normal_update()
        if face.normal.z < 0:
            face.normal_flip()
    # Add inner rim skirt down around each stairwell hole
    offset = len(perimeter)
    for ring in holes:
        lip = verts[offset:offset + len(ring)]
        fitted.connect(bm, lip, [bm.verts.new(p - Z * 0.14) for p in ring], True)
        offset += len(ring)


def add_ceiling_led_ring(bm_led, bm_oak, center_xyz, rx, ry, segs=44):
    """Recessed warm elliptical LED cove ring + flush warm oak ceiling medallion (signature of shell_duplex-clean.png!)."""
    cx, cy, cz = center_xyz
    # Inner oak medallion
    inner_m = [bm_oak.verts.new((cx + (rx - 0.08) * math.cos(math.tau * k / segs),
                                 cy + (ry - 0.08) * math.sin(math.tau * k / segs), cz)) for k in range(segs)]
    bm_oak.faces.new(list(reversed(inner_m)))
    # Glowing cove ring around medallion
    ri = [bm_led.verts.new((cx + (rx - 0.06) * math.cos(math.tau * k / segs),
                            cy + (ry - 0.06) * math.sin(math.tau * k / segs), cz - 0.012)) for k in range(segs)]
    ro = [bm_led.verts.new((cx + (rx + 0.05) * math.cos(math.tau * k / segs),
                            cy + (ry + 0.05) * math.sin(math.tau * k / segs), cz - 0.012)) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm_led.faces.new((ri[k], ri[kn], ro[kn], ro[k]))


def build_interior_millwork(shell_obj, mats):
    objs = []

    # 1. Level 1 Interior Oak Floor (scaled by SCALE, seated at FLOOR_L1_Z = 0.625 m)
    bm_f1 = bmesh.new()
    l1_floor_pts = [
        *[Vector((x * SCALE, y * SCALE, FLOOR_L1_Z)) for x, y in (
            (-7.85, -1.25), (-7.25, -2.10), (-6.10, -2.60), (-3.35, -2.98),
            (-1.38, -3.14), (1.15, -3.18), (3.68, -3.02), (6.05, -2.45), (7.85, -1.25),
        )],
        *[Vector((8.65 * SCALE * math.cos(a), (1.50 + 5.35 * math.sin(a)) * SCALE, FLOOR_L1_Z))
          for a in np.linspace(math.radians(-12), math.radians(192), 28)],
    ]
    floor_with_holes(bm_f1, l1_floor_pts)
    objs.append(hst.link_mesh('interior_ground_floor', bm_f1, mats['oak'], smooth=False, uv_scale=0.45))

    # 2. Level 2 Interior Oak Floor (WELL_12 arriving cutout, FLOOR_L2_Z = 4.400 m)
    bm_f2 = bmesh.new()
    l2_floor_pts = [
        *[Vector(((-0.10 + 5.32 * math.cos(a)) * SCALE, (0.80 + 3.10 * math.sin(a)) * SCALE, FLOOR_L2_Z))
          for a in np.linspace(math.radians(-168), math.radians(-12), 22)],
        *[Vector((5.75 * SCALE * math.cos(a), (1.85 + 3.85 * math.sin(a)) * SCALE, FLOOR_L2_Z))
          for a in np.linspace(math.radians(-8), math.radians(188), 26)],
    ]
    hole_12_l2 = [WELL_12 + fitted.polar(-k * 10.0) * (RADIUS_12 - 0.03) + Z * FLOOR_L2_Z for k in range(36)]
    floor_with_holes(bm_f2, l2_floor_pts, holes=[hole_12_l2])
    objs.append(hst.link_mesh('interior_l2_floor', bm_f2, mats['oak'], smooth=False, uv_scale=0.45))

    # 3. Level 3 Crown Penthouse Oak Floor (WELL_23 arriving cutout, FLOOR_L3_Z = 7.650 m)
    bm_f3 = bmesh.new()
    l3_floor_pts = [
        *[Vector(((3.85 + 3.00 * math.cos(a)) * SCALE, (3.55 + 2.35 * math.sin(a)) * SCALE, FLOOR_L3_Z))
          for a in np.linspace(math.radians(-155), math.radians(-10), 18)],
        *[Vector(((3.95 + 3.45 * math.cos(a)) * SCALE, (3.90 + 2.70 * math.sin(a)) * SCALE, FLOOR_L3_Z))
          for a in np.linspace(math.radians(-5), math.radians(185), 22)],
    ]
    hole_23_l3 = [WELL_23 + fitted.polar(-k * 10.0) * (RADIUS_23 - 0.03) + Z * FLOOR_L3_Z for k in range(36)]
    floor_with_holes(bm_f3, l3_floor_pts, holes=[hole_23_l3])
    objs.append(hst.link_mesh('interior_l3_floor', bm_f3, mats['oak'], smooth=False, uv_scale=0.45))

    # Level 3 exterior threshold step (7.5 cm intermediate step spanning the full ~1.82 m wide open L3 doorway cleanly!)
    bm_l3_step = bmesh.new()
    l3_step_pts = [
        Vector((0.88 * SCALE, 2.25 * SCALE, 0.0)), Vector((2.15 * SCALE, 1.18 * SCALE, 0.0)),
        Vector((2.58 * SCALE, 1.66 * SCALE, 0.0)), Vector((1.32 * SCALE, 2.74 * SCALE, 0.0)),
    ]
    fitted.top_slab(bm_l3_step, l3_step_pts, 0.5 * (DECK_L3_Z + FLOOR_L3_Z), DECK_L3_Z - 0.02, bevel=0.008)
    bmesh.ops.recalc_face_normals(bm_l3_step, faces=bm_l3_step.faces)
    objs.append(hst.link_mesh('l3_terrace_step', bm_l3_step, mats['stone'], smooth=True, sharp_deg=35.0, uv_scale=0.55))

    # 4. Recessed Curved Warm LED Ceiling Cove Rings across ALL 3 storeys (matching shell_duplex-clean.png!)
    bm_c_led = bmesh.new()
    bm_c_oak = bmesh.new()
    add_ceiling_led_ring(bm_c_led, bm_c_oak, (1.45 * SCALE, -0.30 * SCALE, CEIL_L1_Z - 0.02), 2.55 * SCALE, 1.55 * SCALE)
    add_ceiling_led_ring(bm_c_led, bm_c_oak, (-5.50 * SCALE, -0.25 * SCALE, CEIL_L1_Z - 0.02), 1.55 * SCALE, 1.15 * SCALE)
    # L2 medallion centered at (0.35, 0.35) cleanly aligned above L2 coffee table & chandelier!
    add_ceiling_led_ring(bm_c_led, bm_c_oak, (0.35, 0.35, CEIL_L2_Z - 0.02), 2.85, 1.55)
    add_ceiling_led_ring(bm_c_led, bm_c_oak, (3.85 * SCALE, 2.90 * SCALE, CEIL_L3_Z - 0.02), 1.65 * SCALE, 1.05 * SCALE)
    for bm_c in (bm_c_led, bm_c_oak):
        bm_c.normal_update()
        for f in bm_c.faces:
            if f.normal.z > 0.0:
                f.normal_flip()
    objs.append(hst.link_mesh('ceiling_led_halos', bm_c_led, mats['led'], smooth=False, uv_scale=1.0))
    objs.append(hst.link_mesh('ceiling_oak_medallions', bm_c_oak, mats['oak'], smooth=False, uv_scale=0.45))

    # 5. Two 1:1 Human-Ergonomic Architectural Spiral Staircases (L1->L2: 24 risers @ 0.157 m; L2->L3: 21 risers @ 0.155 m)
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    build_spiral_stair(
        WELL_12, RADIUS_12, FLOOR_L1_Z, FLOOR_L2_Z, RISERS_12, START_12, END_12,
        bm_st_oak, bm_st_steel, bm_st_glass, slab_depth=(FLOOR_L2_Z - CEIL_L1_Z) + 0.01
    )
    build_spiral_stair(
        WELL_23, RADIUS_23, FLOOR_L2_Z, FLOOR_L3_Z, RISERS_23, START_23, END_23,
        bm_st_oak, bm_st_steel, bm_st_glass, slab_depth=(FLOOR_L3_Z - CEIL_L2_Z) + 0.01
    )

    # 6. Built-In True 1:1 Architectural Kitchen Island (counter top = FLOOR_L1_Z + 0.910 m, NOT inflated by 1.25x!)
    bm_ki_oak = bmesh.new()
    bm_ki_st = bmesh.new()
    bm_ki_ch = bmesh.new()
    bm_ki_ck = bmesh.new()
    # fitted.worktop stone top is at ki_c.z + 0.931 -> shift base by -0.021 so top sits at exact FLOOR_L1_Z + 0.910 m!
    ki_c = Vector((2.60 * SCALE, 3.65 * SCALE, FLOOR_L1_Z + KITCHEN_COUNTER_HEIGHT_M - 0.931))
    ki_rot = Matrix.Rotation(math.radians(-6.0), 4, 'Z')
    fitted.worktop(bm_ki_st, bm_ki_oak, bm_ki_ch, bm_ki_ck, ki_c, ki_rot)
    for sx in np.linspace(-1.08, 1.08, 20):
        res_s = bmesh.ops.create_cube(bm_ki_oak, size=1.0)
        loc = Vector((ki_c.x, ki_c.y, FLOOR_L1_Z)) + ki_rot @ Vector((sx, -0.425, 0.435))
        bmesh.ops.transform(bm_ki_oak, matrix=Matrix.Translation(loc) @ ki_rot @ Matrix.Diagonal((0.042, 0.025, 0.85, 1.0)), verts=res_s['verts'])
    for side in (-1, 1):
        res_w = bmesh.ops.create_cube(bm_ki_st, size=1.0)
        loc = Vector((ki_c.x, ki_c.y, FLOOR_L1_Z)) + ki_rot @ Vector((side * 1.172, -0.05, 0.445))
        bmesh.ops.transform(bm_ki_st, matrix=Matrix.Translation(loc) @ ki_rot @ Matrix.Diagonal((0.052, 0.974, 0.89, 1.0)), verts=res_w['verts'])

    # 7. Soft wave-fold sheer linen curtains neatly tucked behind closed glazing jambs!
    bm_curt = bmesh.new()
    for cx, cy, z0, z1, yaw_d, w_c in [
        (-3.65 * SCALE, -2.35 * SCALE, FLOOR_L1_Z + 0.03, CEIL_L1_Z - 0.06, 6.0, 0.58),
        (-2.30 * SCALE, -2.42 * SCALE, FLOOR_L1_Z + 0.03, CEIL_L1_Z - 0.06, 4.0, 0.58),
        (4.55 * SCALE, -2.30 * SCALE, FLOOR_L1_Z + 0.03, CEIL_L1_Z - 0.06, -12.0, 0.58),
        (4.02, -1.48, FLOOR_L2_Z + 0.03, CEIL_L2_Z - 0.08, 27.0, 0.50),
        (4.75 * SCALE, 1.85 * SCALE, FLOOR_L3_Z + 0.03, CEIL_L3_Z - 0.08, -22.0, 0.50),
    ]:
        c_rot = Matrix.Rotation(math.radians(yaw_d), 4, 'Z')
        nu, nz = 24, 8
        cgrid = []
        for iz in range(nz):
            fz = iz / (nz - 1)
            zv = z0 + fz * (z1 - z0)
            row = []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = (fu - 0.5) * w_c
                ly = 0.042 * math.sin(fu * math.tau * 3.5) * (0.60 + 0.40 * (1.0 - fz))
                p = Vector((cx, cy, zv)) + c_rot @ Vector((lx, ly, 0.0))
                row.append(bm_curt.verts.new(p))
            cgrid.append(row)
        for iz in range(nz - 1):
            for iu in range(nu - 1):
                bm_curt.faces.new((cgrid[iz][iu], cgrid[iz][iu + 1], cgrid[iz + 1][iu + 1], cgrid[iz + 1][iu]))

    for bm in (bm_st_oak, bm_st_steel, bm_st_glass, bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck, bm_curt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        hst.link_mesh('staircase_oak', bm_st_oak, mats['oak'], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh('staircase_steel', bm_st_steel, mats['steel'], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh('staircase_glass', bm_st_glass, mats['glass'], smooth=False, uv_scale=0.5),
        hst.link_mesh('kitchen_island_oak', bm_ki_oak, mats['oak'], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh('kitchen_island_stone', bm_ki_st, mats['counter'], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        hst.link_mesh('kitchen_sink_faucet', bm_ki_ch, mats['steel'], smooth=True, sharp_deg=45.0, uv_scale=1.0),
        hst.link_mesh('kitchen_cooktop_backing', bm_ki_ck, mats['cooktop'], smooth=False, uv_scale=1.0),
        hst.link_mesh('interior_linen_curtains', bm_curt, mats['linen'], smooth=True, sharp_deg=65.0, uv_scale=1.2),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 7: 3-Storey Walkable Collision (`collision.json`) + `walk_spec.json`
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

    # Explicit walkable floor & step top surfaces across ALL 3 storeys!
    for name in (
        'entry_steps', 'terrace_deck', 'interior_ground_floor',
        'interior_l2_floor', 'interior_l3_floor', 'l3_terrace_step',
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    # Smooth helical walkable ramps for BOTH spiral staircases!
    add_stair_collision(walk_tris, WELL_12, RADIUS_12, FLOOR_L1_Z, FLOOR_L2_Z, RISERS_12, START_12, END_12)
    add_stair_collision(walk_tris, WELL_23, RADIUS_23, FLOOR_L2_Z, FLOOR_L3_Z, RISERS_23, START_23, END_23)

    # Walkable exterior ceramic terrace tops on Level 2 (Z ~ 3.50) & Level 3 (Z ~ 6.00) + ground rim transition!
    s_mesh = shell_obj.data
    s_mesh.calc_loop_triangles()
    for tri in s_mesh.loop_triangles:
        pts = [s_mesh.vertices[vi].co for vi in tri.vertices]
        c = (pts[0] + pts[1] + pts[2]) / 3.0
        n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
        if n.length > 1e-4:
            n.normalize()
            if n.z > 0.80:
                is_l1_rim = 0.05 * SCALE < c.z < 0.56 * SCALE and c.y < -1.5 * SCALE
                is_l2_terrace = (DECK_L2_Z - 0.22) < c.z < (FLOOR_L2_Z + 0.18)
                is_l3_terrace = (DECK_L3_Z - 0.22) < c.z < (FLOOR_L3_Z + 0.18)
                if is_l1_rim or is_l2_terrace or is_l3_terrace:
                    walk_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    # Wall collision: closed glazing, terrace glass balustrades, stair glass guards, kitchen island, teal pier (movable doors dynamic!)
    for name in ('architectural_glass', 'balustrade_glass', 'staircase_glass', 'kitchen_island_oak', 'teal_reveals'):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45)

    # Decimated shell vertical walls
    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.ops.object.select_all(action='DESELECT')
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new('CollDec', 'DECIMATE')
    dec.ratio = min(1.0, 1800 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.55)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / 'collision.json'
    col_path.write_text(json.dumps({'walk_triangles': walk_tris, 'wall_triangles': wall_tris}), encoding='utf8')
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Emit walk_spec.json for @integrator's check_batch_walk.py!
    # Every waypoint + stair entry/exit is aligned to the open throat center so capsule clearance >= 0.45 m everywhere!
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

    step_origin = Vector((PRIMARY_ENTRY[0], PRIMARY_ENTRY[1], 0.0))
    step_in = Vector((-0.44, 0.898, 0.0)).normalized()
    def step_pt(s_dist, z):
        q = step_origin + step_in * s_dist
        return [round(q.x, 3), round(q.y, 3), round(z, 3)]

    def sxy(x, y, z):
        return [round(x * SCALE, 3), round(y * SCALE, 3), round(z, 3)]

    route_main = [
        step_pt(-0.08, 0.141),
        step_pt(0.48, 0.282),
        step_pt(1.04, 0.422),
        step_pt(1.56, DECK_L1_Z),
        sxy(3.12, -4.35, DECK_L1_Z),
        sxy(3.05, -3.02, FLOOR_L1_Z),   # straight through open ground sliding bay #4!
        sxy(2.60, -1.60, FLOOR_L1_Z),
        sxy(0.40, 0.40, FLOOR_L1_Z),
        sxy(-1.30, 1.65, FLOOR_L1_Z),
        polar_pt(WELL_12, 1.35 * SCALE, START_12 + 28.0, FLOOR_L1_Z),
        polar_pt(WELL_12, 0.85 * SCALE, START_12 + 18.0, FLOOR_L1_Z),
        *stair_pts(WELL_12, 0.82, FLOOR_L1_Z, FLOOR_L2_Z, START_12, END_12, steps=36),
        polar_pt(WELL_12, 0.78 * SCALE, END_12 - 28.0, FLOOR_L2_Z),
        polar_pt(WELL_12, 1.55 * SCALE, END_12 - 32.0, FLOOR_L2_Z),
        sxy(0.35, 1.35, FLOOR_L2_Z),
        sxy(2.45, 0.65, FLOOR_L2_Z),
        sxy(4.35, -0.35, FLOOR_L2_Z),   # straight through center of wide L2 terrace portal!
        sxy(6.05, -1.25, DECK_L2_Z),    # onto Level 2 panoramic terrace!
        sxy(4.35, -0.35, FLOOR_L2_Z),   # back inside Level 2
        sxy(2.40, 1.65, FLOOR_L2_Z),
        polar_pt(WELL_23, 1.35 * SCALE, START_23 + 32.0, FLOOR_L2_Z),
        polar_pt(WELL_23, 0.82 * SCALE, START_23 + 18.0, FLOOR_L2_Z),
        *stair_pts(WELL_23, 0.76, FLOOR_L2_Z, FLOOR_L3_Z, START_23, END_23, steps=32),
        polar_pt(WELL_23, 0.78 * SCALE, END_23 - 28.0, FLOOR_L3_Z),
        polar_pt(WELL_23, 1.48 * SCALE, END_23 - 30.0, FLOOR_L3_Z),
        sxy(2.15, 2.38, FLOOR_L3_Z),
        sxy(1.82, 2.04, FLOOR_L3_Z),    # center of wide ~1.82 m open L3 terrace doorway!
        sxy(1.32, 1.56, 0.5 * (DECK_L3_Z + FLOOR_L3_Z)),   # center of L3 stone threshold step!
        sxy(0.45, 1.15, DECK_L3_Z),
        sxy(-1.10, 0.80, DECK_L3_Z),    # onto Level 3 panoramic upper terrace!
    ]
    route_entry_door = [
        step_pt(-0.08, 0.141),
        step_pt(0.48, 0.282),
        step_pt(1.04, 0.422),
        step_pt(1.56, DECK_L1_Z),
        sxy(5.85, -3.55, DECK_L1_Z),
        [7.18, -4.08, DECK_L1_Z],        # approach L1 hinged cedar entrance door from deck
        [6.91, -3.22, FLOOR_L1_Z],       # straight through opened main cedar entrance door!
        [6.55, -2.05, FLOOR_L1_Z],       # inside L1 foyer
        sxy(2.60, -1.60, FLOOR_L1_Z),
    ]
    walk_spec = {
        'id': 'shell_duplex',
        'routes': [
            {'name': 'ground_to_3rd_terrace', 'points': route_main},
            {'name': 'main_entry_door_to_foyer', 'points': route_entry_door},
        ],
        'door_checks': [
            {'name': 'main_entry',       'from': [7.18, -4.08, DECK_L1_Z], 'to': [6.62, -2.30, FLOOR_L1_Z]},
            {'name': 'l1_bay_slide',     'from': sxy(3.12, -4.15, DECK_L1_Z), 'to': sxy(2.95, -2.10, FLOOR_L1_Z)},
            {'name': 'l2_terrace_door',  'from': sxy(3.80, 0.10, FLOOR_L2_Z), 'to': sxy(5.60, -1.00, DECK_L2_Z)},
            {'name': 'l3_terrace_slide', 'from': sxy(2.35, 2.55, FLOOR_L3_Z), 'to': sxy(1.30, 1.55, DECK_L3_Z)},
        ],
        'barriers': [
            {'name': 'l1_closed_glazing', 'from': sxy(0.50, -4.10, FLOOR_L1_Z), 'to': sxy(0.50, -2.10, FLOOR_L1_Z)},
            {'name': 'l1_kitchen_island', 'from': [round(2.60 * SCALE, 3), round(3.65 * SCALE - 1.0, 3), FLOOR_L1_Z],
             'to': [round(2.60 * SCALE, 3), round(3.65 * SCALE, 3), FLOOR_L1_Z]},
            {'name': 'l2_glass_balustrade', 'from': sxy(0.0, -2.90, DECK_L2_Z), 'to': sxy(0.0, -4.90, DECK_L2_Z)},
            {'name': 'l3_glass_balustrade', 'from': sxy(-2.0, -1.50, DECK_L3_Z), 'to': sxy(-2.0, -3.50, DECK_L3_Z)},
        ],
    }
    (out_dir / 'walk_spec.json').write_text(json.dumps(walk_spec, indent=2) + '\n', encoding='utf8')
    return col_path


# ---------------------------------------------------------------------------
# Stage 8: UV1 Lightmap Packing (0 conflicting texels!) + Cycles GI Bake (GPU lock!)
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size=1024):
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get('UVMap'):
            hst.box_project_uv(o, scale=0.5, layer_name='UVMap')
        lm_uv = o.data.uv_layers.get('UVLightmap') or o.data.uv_layers.new(name='UVLightmap')
        lm_uv.active = True
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get('city_material', '')) if mat0 else ''
        if cm not in ('arch_glass', 'arch_water'):
            bake_objs.append(o)

    from furnished_contacts import receivers
    for angle_deg in (28.0, 26.0, 24.0):
        bpy.ops.object.select_all(action='DESELECT')
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers['UVLightmap']
        bpy.context.view_layer.objects.active = bake_objs[0]
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.context.scene.tool_settings.use_uv_select_sync = True
        bpy.ops.uv.smart_project(
            angle_limit=math.radians(angle_deg), margin_method='FRACTION',
            island_margin=0.0006, area_weight=0.5, correct_aspect=True, scale_to_bounds=False
        )
        bpy.ops.uv.select_all(action='SELECT')
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode='OBJECT')

        for shape, margin in [
            ('CONCAVE', 0.0022), ('CONCAVE', 0.0028),
            ('CONVEX', 0.0028), ('AABB', 0.0032), ('AABB', 0.0042),
        ]:
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.select_all(action='SELECT')
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION', margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode='OBJECT')
            conflicts = receivers(bake_objs, size)[3]
            print(f"UV1 packing angle={angle_deg:.0f} {shape} margin={margin} -> overlapping texels = {conflicts}", flush=True)
            if not conflicts:
                bpy.context.scene['lighting_pack'] = f'{shape} {margin} (angle={angle_deg:.0f})'
                return bake_objs
        # Print per-object self-conflicts for diagnostics before trying tighter angle
        for o in bake_objs:
            oc = receivers([o], size)[3]
            if oc:
                print(f"  Self-overlap in {o.name}: {oc} texels", flush=True)
    raise ValueError('UV1 charts still overlap on the 1024x1024 lighting grid')


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=160):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock('shell-duplex:bake'):
        scene = bpy.context.scene
        scene.render.engine = 'CYCLES'
        prefs = bpy.context.preferences.addons['cycles'].preferences
        try:
            prefs.compute_device_type = 'OPTIX'
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == 'OPTIX')
            scene.cycles.device = 'GPU'
        except Exception:
            scene.cycles.device = 'CPU'
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=72.0)
        g_mat = bpy.data.materials.new('_BakeGround')
        g_mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.95
        ground = hst.link_mesh('_BakeGround', bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ('architectural_glass', 'balustrade_glass', 'staircase_glass'):
            go = bpy.data.objects.get(gname)
            if go:
                go.hide_render = True
                hidden.append(go)

        def setup_bake_image(img_name):
            img = bpy.data.images.new(img_name, width=size, height=size, alpha=True, float_buffer=True)
            img.colorspace_settings.name = 'Non-Color'
            seen = set()
            for o in bake_objs:
                for slot in o.material_slots:
                    m = slot.material
                    if not m or m in seen:
                        continue
                    seen.add(m)
                    nt = m.node_tree
                    old = nt.nodes.get('_BakeTarget')
                    if old:
                        nt.nodes.remove(old)
                    node = nt.nodes.new('ShaderNodeTexImage')
                    node.name = '_BakeTarget'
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

        bpy.ops.object.select_all(action='DESELECT')
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers['UVLightmap']
        bpy.context.view_layer.objects.active = bake_objs[0]

        world = bpy.data.worlds.new('_BakeWorld')
        scene.world = world
        nt_w = world.node_tree
        nt_w.nodes.clear()
        bg_w = nt_w.nodes.new('ShaderNodeBackground')
        out_w = nt_w.nodes.new('ShaderNodeOutputWorld')
        nt_w.links.new(bg_w.outputs['Background'], out_w.inputs['Surface'])
        bg_w.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
        bg_w.inputs['Strength'].default_value = 1.0

        print('BAKE 1/3: Cycles AO...', flush=True)
        img_ao = setup_bake_image('_BakeAO')
        bpy.ops.object.bake(type='AO')
        ao_raw, bake_mask = read_bake(img_ao)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        print('BAKE 2/3: Cycles Sky Daylight GI...', flush=True)
        saved_emit = []
        for m in bpy.data.materials:
            if m.node_tree:
                bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                if bsdf and bsdf.inputs['Emission Strength'].default_value > 0:
                    saved_emit.append((bsdf, bsdf.inputs['Emission Strength'].default_value))
                    bsdf.inputs['Emission Strength'].default_value = 0.0
        img_sky = setup_bake_image('_BakeSky')
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type='DIFFUSE')
        sky_raw, sky_mask = read_bake(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print('BAKE 3/3: Cycles Warm 3-Storey Interior + LED Cove GI...', flush=True)
        bg_w.inputs['Strength'].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs['Emission Strength'].default_value = val * 1.70

        # Rich golden-amber 3-storey interior lighting scaled photometrically for 1.25x rooms (energy * 1.55 -> V10 p95~0.82-0.88!)
        bake_lights = []
        e_scale = SCALE * SCALE  # inverse-square compensation (1.5625x)
        for lname, loc, energy, radius in [
            ('_BL_L1_Left', (-5.45 * SCALE, -0.25 * SCALE, CEIL_L1_Z - 0.36), 390, 0.70),
            ('_BL_L1_LeftBack', (-5.60 * SCALE, 2.40 * SCALE, CEIL_L1_Z - 0.42), 230, 0.60),
            ('_BL_L1_Dining', (-1.50 * SCALE, -0.45 * SCALE, CEIL_L1_Z - 0.40), 340, 0.60),
            ('_BL_L1_Center', (1.10 * SCALE, -0.35 * SCALE, CEIL_L1_Z - 0.34), 560, 0.85),
            ('_BL_L1_CenterRight', (3.70 * SCALE, -0.55 * SCALE, CEIL_L1_Z - 0.40), 310, 0.65),
            ('_BL_L1_Kitchen', (2.60 * SCALE, 3.65 * SCALE, CEIL_L1_Z - 0.40), 330, 0.55),
            ('_BL_L1_Stair', (-1.75 * SCALE, 3.45 * SCALE, CEIL_L1_Z - 0.38), 200, 0.50),
            ('_BL_L1_Entry', (5.40 * SCALE, -2.85 * SCALE, CEIL_L1_Z - 0.55), 190, 0.40),
            ('_BL_L2_Center', (0.35, 0.35, CEIL_L2_Z - 0.34), 520, 0.80),
            ('_BL_L2_Left', (-3.25 * SCALE, 0.55 * SCALE, CEIL_L2_Z - 0.42), 300, 0.55),
            ('_BL_L2_Right', (3.15 * SCALE, 0.85 * SCALE, CEIL_L2_Z - 0.42), 270, 0.55),
            ('_BL_L2_Door', (4.50 * SCALE, -0.35 * SCALE, CEIL_L2_Z - 0.52), 190, 0.40),
            ('_BL_L3_Crown', (3.85 * SCALE, 2.95 * SCALE, CEIL_L3_Z - 0.38), 450, 0.70),
            ('_BL_L3_Bed', (4.95 * SCALE, 3.85 * SCALE, CEIL_L3_Z - 0.62), 240, 0.55),
            ('_BL_L3_Read', (2.85 * SCALE, 2.15 * SCALE, CEIL_L3_Z - 0.62), 200, 0.50),
            ('_BL_Deck', (0.20 * SCALE, -5.80 * SCALE, DECK_L1_Z + 0.50), 110, 0.70),
        ]:
            ld = bpy.data.lights.new(lname, 'POINT')
            ld.energy = energy * e_scale
            ld.color = (1.0, 0.70, 0.36)
            ld.shadow_soft_size = radius * 1.20
            lo = bpy.data.objects.new(lname, ld)
            lo.location = loc
            bpy.context.collection.objects.link(lo)
            bake_lights.append(lo)

        img_lamp = setup_bake_image('_BakeLamp')
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type='DIFFUSE')
        lamp_raw, lamp_mask = read_bake(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.05)

        for bsdf, val in saved_emit:
            bsdf.inputs['Emission Strength'].default_value = val
        for m in bpy.data.materials:
            if m.node_tree:
                old = m.node_tree.nodes.get('_BakeTarget')
                if old:
                    m.node_tree.nodes.remove(old)
        for o in [ground, *bake_lights]:
            bpy.data.objects.remove(o, do_unlink=True)
        for go in hidden:
            go.hide_render = False
        for o in all_objs:
            o.data.uv_layers.active = o.data.uv_layers['UVMap']
            o.data.uv_layers['UVMap'].active_render = True

        rgba = np.zeros((size, size, 4), dtype=np.uint8)
        rgba[:, :, 0] = np.rint(ao_map * 255.0).astype(np.uint8)
        rgba[:, :, 1] = np.rint(sky_map * 255.0).astype(np.uint8)
        rgba[:, :, 2] = np.rint(lamp_map * 255.0).astype(np.uint8)
        rgba[:, :, 3] = 255
        lm_path = out_dir / 'lightmap.png'
        hst.write_png(lm_path, rgba)
        r2 = rgba.reshape(size // 2, 2, size // 2, 2, 4).mean(axis=(1, 3)).astype(np.uint8)
        prev_rgb = np.hstack([np.repeat(r2[:, :, k:k + 1], 3, axis=2) for k in range(3)])
        prev = np.concatenate([prev_rgb, np.full((*prev_rgb.shape[:2], 1), 255, dtype=np.uint8)], axis=2)
        hst.write_png(out_dir / 'lightmap_preview.png', prev)
        print(f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})", flush=True)
        return lm_path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--tripo', type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument('--scans', type=Path, default=SCANS_DEFAULT)
    p.add_argument('--bake', action='store_true')
    p.add_argument('--bake-samples', type=int, default=160)
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = hst.build_materials(a.scans)
    # Tune teal reveal to rich deep architectural ocean-teal & warm up cream linen curtains (matching shell_duplex-clean.png!)
    mats['teal'] = hst.make_pbr_material(
        'teal', 'teal', tint=(0.036, 0.140, 0.150), rough=0.42, metal=0.08,
        scan_dir=a.scans, scan_prefix='white_plaster_02', normal_strength=0.14, tex_mix=0.25)
    mats['linen'] = hst.make_pbr_material(
        'linen', 'linen', tint=(0.84, 0.78, 0.69), rough=0.88, metal=0.0,
        scan_dir=a.scans, scan_prefix='rough_linen', normal_strength=0.35, tex_mix=0.50)

    shell, features = build_tripo_hollow_shell(a.tripo, mats)
    pv_objs, laminate = build_crown_pv(shell, features, mats)
    ext_objs, door_records = build_exterior_kit_and_glazing(shell, mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    bal_objs = build_terrace_balustrades(shell, mats)
    deck_objs = build_deck_steps_and_foundation(shell, features, mats)
    int_objs = build_interior_millwork(shell, mats)

    # Keep Tripo_Carved_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, *ext_objs, *bal_objs, *deck_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o['asset_id'] = 'shell_duplex'
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f"TRIPO-ARCH shell_duplex: {len(all_objs)} parts, {total_tris} tris, bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()}", flush=True)

    if total_tris >= 60000:
        raise ValueError(f"Fitted architecture exceeds LOD0 budget ({total_tris} >= 60000)")

    col_path = export_walkable_collision(shell, a.out)
    if a.bake:
        lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples)
    else:
        pack_uv_lightmap(all_objs, size=1024)
        lm_path = None

    bpy.ops.wm.save_as_mainfile(filepath=str(a.out / 'master.blend'))
    bpy.ops.object.select_all(action='DESELECT')
    for o in all_objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(a.out / 'master.glb'), export_format='GLB', use_selection=True,
        export_extras=True, export_tangents=False, export_yup=True, export_cameras=False,
        export_lights=False, export_image_format='NONE'
    )

    mat_profiles = {}
    for m in bpy.data.materials:
        if 'city_material' in m:
            mat_profiles[m.name] = {
                'city_material': str(m['city_material']),
                'scan': str(m.get('city_scan', '')),
                'tint': list(m.get('city_tint', [1.0, 1.0, 1.0])),
                'rough': float(m.get('city_rough', 0.5)),
                'metal': float(m.get('city_metal', 0.0)),
                'normal_scale': float(m.get('city_normal_scale', 0.3)),
                'tex_mix': float(m.get('city_tex_mix', 1.0)),
                'emission': list(m.get('city_emission', [0.0, 0.0, 0.0])),
                'emission_strength': float(m.get('city_emission_strength', 0.0)),
            }

    source = {
        'id': 'shell_duplex',
        'kind': 'house',
        'floors': 3,
        'backend': 'Tripo H3.1 HD OpenVDB hollow shell + CAD architectural millwork + CC0 instanced prop bank',
        'neural_mesh': False,
        'tripo_source': str(a.tripo),
        'tripo_source_sha256': hst.sha256_file(a.tripo),
        'triangles': total_tris,
        'bounds_z_up': [lo.tolist(), hi.tolist()],
        'fittings': {
            'primary_entries': [PRIMARY_ENTRY],
            'approach_clear': True,
            'parts': {'door': 1, 'threshold': 1, 'handle': 1},
            'assemblies': {'primary_entry': ['door', 'threshold', 'handle']},
        },
        'lightmap': str(lm_path) if lm_path else None,
        'lightmap_sha256': hst.sha256_file(lm_path) if lm_path else None,
        'collision': str(col_path),
        'collision_sha256': hst.sha256_file(col_path),
        'doors': str(doors_path),
        'doors_sha256': doors_sha,
        'props': None,
        'props_sha256': None,
        'scans_dir': str(a.scans),
        'material_profiles': mat_profiles,
        'master_sha256': hst.sha256_file(a.out / 'master.glb'),
        'roof_laminate': laminate,
        'shell_finish': features['finish'],
        'bake_samples': a.bake_samples if a.bake else None,
        'lightmap_packing': bpy.context.scene.get('lighting_pack'),
        'tools': {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            'interactive_doors.py': hst.sha256_file(Path(interactive_doors.__file__)),
            'hero_shell_tripo.py': hst.sha256_file(Path(hst.__file__)),
            'shell_finish.py': hst.sha256_file(Path(shell_finish.__file__)),
            'surface_contacts.py': hst.sha256_file(Path(surface_contacts.__file__)),
            'roof_laminate.py': hst.sha256_file(Path(roof_laminate.__file__)),
            'shell_joinery.py': hst.sha256_file(Path(fitted.__file__)),
            'furnished_contacts.py': hst.sha256_file(HERE / 'furnished_contacts.py'),
            'lightmap_seams.py': hst.sha256_file(HERE / 'lightmap_seams.py'),
        },
        'art_accepted': False,
        'performance_accepted': False,
    }
    (a.out / 'source.json').write_text(json.dumps(source, indent=2) + '\n', encoding='utf8')
    print('WROTE', a.out / 'master.glb', flush=True)


if __name__ == '__main__':
    main()
