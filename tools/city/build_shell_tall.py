"""AAA Tripo-guided architectural shell & CAD millwork generator for `shell_tall`
("C — Tour panoramique", 3-storey panoramic tower + sweeping ground pavilion).

V2 upgrades over V1:
  - 0.040 m OpenVDB voxel grid + 36,000-tri Class-A ceramic shell (zero floor z-fighting:
    shell floor carved 85 mm below travertine veranda & oak floor datum).
  - Sweeping S-wave outer lip kept 100% smooth & unnotched; rear tower raw ribs shaved
    cleanly so rear curved cedar louvers sit on spotless white ceramic.
  - Tower L2/L3 glazing extended to -148 deg and front saddle cedar louvers wrapped
    continuously around the tower's west cheek to meet the glass jamb (zero bare wood wall
    exposed outside; solid ceramic spine cleanly behind +16/+26 deg right glass jambs).
  - Continuous curved vertical-slatted cedar enclosure closing the entry arch right cheek
    + continuous curved cedar soffit lining overhead (zero floating sticks or stair gap).
  - Smooth 36-station stadium rear pavilion window with full 360 deg closed teal reveal
    and bronze bezel; smooth elliptical pavilion core eliminating boxy rear corners.
  - Tower L1/L2 LED ceiling rings centered cleanly clear of the stairwell void; radially
    oriented single-sided staircase glass balustrade; full-height jamb-tucked linen curtains.
  - Enlarged coupled PV laminates with inline 5-LOD roof_laminate.refit verification.
  - 160-sample Cycles OPTIX GI lightmap (0 overlapping UV1 texels) + walk_spec.json.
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
import hero_shell_tripo as hst
import roof_laminate
import shell_finish
import shell_joinery as sj
import surface_contacts

RAW_TRIPO_DEFAULT = Path(
    r'E:/ExoluneAssets/city-tripo-2026-11-11/drafts/shell_tall/tripo-out/shell-tall-63856295/model.glb'
)
SCANS_DEFAULT = Path(r'G:/ExoluneAssets/arch-scans')
GPU_LOCK_PATH = Path(r'G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock')

# Architectural datum levels (metres, local +Z up, matching delivery-03 9.0 m height)
Z_ENTRY_SILL = 0.15
FLOOR_1_Z = 0.280
FLOOR_1_OAK = 0.286
SHELL_SUBBASE_Z = 0.195  # Keeps ceramic sub-base >= 85 mm below stone/oak floor (zero z-fighting!)
CEIL_PAV_Z = 3.22
FLOOR_2_SOFFIT = 2.68
FLOOR_2_Z = 2.84
FLOOR_3_SOFFIT = 5.04
FLOOR_3_Z = 5.48
CEIL_3_Z = 8.05
SKIRT_BOTTOM_Z = -1.80

# Cylindrical 3-storey panoramic tower geometry (measured on normalized Tripo H3.1 draft)
TOWER_C = Vector((6.46, -5.18, 0.0))
TOWER_R_OUT = 3.53
TOWER_R_GLASS = 3.30
TOWER_R_FLOOR = 3.34

# Double-flight 3-storey helical staircase inside rear-north core of tower cylinder
# (shifted east to x=6.20 so the pavilion-to-tower archway & L1 passage have >= 1.15 m clear width!)
STAIR_WELL = Vector((6.20, -3.72, 0.0))
STAIR_R_WELL = 1.24
STAIR_R_OUT = 1.15
STAIR_R_IN = 0.17
STAIR_START_DEG = 215.0
STAIR_END_DEG = -45.0
STAIR_RISERS_1 = 15
STAIR_RISERS_2 = 16

SHELL_WALL_M = 0.34
SDF_VOXEL_M = 0.040
SHELL_TRI_TARGET = 35000
PRIMARY_ENTRY = [2.80, -9.40, 0.15]

Z_AXIS = Vector((0.0, 0.0, 1.0))


# ---------------------------------------------------------------------------
# Exclusive GPU Lock (shared across all parallel swarm workers & Exolune DX12)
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
            if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == 259  # STILL_ACTIVE
            return True
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def gpu_lock(agent: str = 'shell-tall', lock_path: Path = GPU_LOCK_PATH):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    while not acquired:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f'{os.getpid()} {time.time():.1f} {agent}\n'.encode('utf8'))
            finally:
                os.close(fd)
            acquired = True
            print(f'[gpu_lock] Acquired {lock_path} (pid={os.getpid()}, agent={agent})', flush=True)
        except FileExistsError:
            try:
                text = lock_path.read_text(encoding='utf8').strip()
                parts = text.split()
                owner_pid = int(parts[0]) if parts else -1
                if owner_pid > 0 and not _pid_alive(owner_pid):
                    print(f'[gpu_lock] Removing stale lock from dead pid={owner_pid}', flush=True)
                    try:
                        lock_path.unlink()
                    except FileNotFoundError:
                        pass
                    continue
            except (FileNotFoundError, ValueError, OSError):
                pass
            print(f'[gpu_lock] Waiting 3s for {lock_path}...', flush=True)
            time.sleep(3.0)
    try:
        yield
    finally:
        try:
            lock_path.unlink()
            print(f'[gpu_lock] Released {lock_path}', flush=True)
        except FileNotFoundError:
            pass


# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------
def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def make_obj_from_bm(name: str, bm: bmesh.types.BMesh):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def make_cylinder_cutter(name: str, center_xy, radius: float, z0: float, z1: float, segs: int = 64):
    bm = bmesh.new()
    cx, cy = center_xy[0], center_xy[1]
    ring = [Vector((cx + radius * math.cos(math.tau * k / segs),
                    cy + radius * math.sin(math.tau * k / segs), z0)) for k in range(segs)]
    sj.prism(bm, ring, Z_AXIS * (z1 - z0))
    return make_obj_from_bm(name, bm)


def make_wedge_cutter(name: str, center_xy, r_in: float, r_out: float,
                      ang0_deg: float, ang1_deg: float, z0: float, z1: float, segs: int = 40):
    bm = bmesh.new()
    cx, cy = center_xy[0], center_xy[1]
    angs = np.linspace(math.radians(ang0_deg), math.radians(ang1_deg), segs + 1)
    ring = [Vector((cx + r_out * math.cos(a), cy + r_out * math.sin(a), z0)) for a in angs]
    ring += [Vector((cx + r_in * math.cos(a), cy + r_in * math.sin(a), z0)) for a in reversed(angs)]
    sj.prism(bm, ring, Z_AXIS * (z1 - z0))
    return make_obj_from_bm(name, bm)


def make_curved_ribbon_cutter(name: str, xy_pts, z_lo, z_hi, thickness: float, offset_n: float = 0.0):
    bm = bmesh.new()
    npts = len(xy_pts)
    sections = []
    for i in range(npts):
        p = Vector((xy_pts[i][0], xy_pts[i][1], 0.0))
        p_prev = Vector((xy_pts[max(0, i - 1)][0], xy_pts[max(0, i - 1)][1], 0.0))
        p_next = Vector((xy_pts[min(npts - 1, i + 1)][0], xy_pts[min(npts - 1, i + 1)][1], 0.0))
        tang = (p_next - p_prev).normalized()
        nrm = Vector((tang.y, -tang.x, 0.0)).normalized()
        za = z_lo[i] if hasattr(z_lo, '__len__') else z_lo
        zb = z_hi[i] if hasattr(z_hi, '__len__') else z_hi
        if zb - za < 0.05:
            zb = za + 0.05
        p_out = p + nrm * (offset_n + thickness * 0.5)
        p_in = p + nrm * (offset_n - thickness * 0.5)
        sections.append([
            Vector((p_out.x, p_out.y, za)),
            Vector((p_in.x, p_in.y, za)),
            Vector((p_in.x, p_in.y, zb)),
            Vector((p_out.x, p_out.y, zb)),
        ])
    sj.sweep(bm, sections, loop=False, closed=True, cap=True)
    return make_obj_from_bm(name, bm)


def pavilion_front_curve(n: int = 36):
    """Smooth front curtain wall curve of the ground pavilion (left oval end -> right entry jamb)."""
    ctrl = np.array([
        [-8.30, -1.40],
        [-7.65, -2.55],
        [-6.50, -3.65],
        [-4.90, -4.45],
        [-3.00, -4.85],
        [-1.00, -4.90],
        [ 0.70, -4.55],
        [ 1.95, -3.80],
    ], dtype=float)
    t_ctrl = np.linspace(0.0, 1.0, len(ctrl))
    t_eval = np.linspace(0.0, 1.0, n)
    pts = np.column_stack([np.interp(t_eval, t_ctrl, ctrl[:, 0]),
                           np.interp(t_eval, t_ctrl, ctrl[:, 1])])
    for _ in range(8):
        pts[1:-1] = 0.25 * pts[:-2] + 0.5 * pts[1:-1] + 0.25 * pts[2:]
    return pts


def pavilion_rear_window_curve(n: int = 36):
    """Smooth curved panoramic rear glazing arc on the +Y back wall of the ground pavilion."""
    ctrl = np.array([
        [-6.45, 5.20],
        [-5.05, 6.85],
        [-3.15, 8.02],
        [-1.15, 8.65],
        [ 0.65, 8.62],
    ], dtype=float)
    t_ctrl = np.linspace(0.0, 1.0, len(ctrl))
    t_eval = np.linspace(0.0, 1.0, n)
    pts = np.column_stack([np.interp(t_eval, t_ctrl, ctrl[:, 0]),
                           np.interp(t_eval, t_ctrl, ctrl[:, 1])])
    for _ in range(10):
        pts[1:-1] = 0.25 * pts[:-2] + 0.5 * pts[1:-1] + 0.25 * pts[2:]
    return pts


def diagonal_wave_cradle_z(ang_deg: float) -> float:
    """Height of the sweeping diagonal white ceramic wave arm across the front of Tower Level 1."""
    knots_a = [-158.0, -144.0, -128.0, -112.0, -96.0, -80.0, -64.0, -50.0, 40.0]
    knots_z = [  3.00,   2.78,   2.18,   1.42,  0.84,  0.46,  0.30,  0.28, 0.28]
    return float(np.interp(ang_deg, knots_a, knots_z))


# ---------------------------------------------------------------------------
# Stage 1: Import & Normalize Tripo H3.1 Draft -> Spotless OpenVDB Hollow Shell
# ---------------------------------------------------------------------------
def import_normalized_tripo(path: Path):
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

    mesh = obj.data
    verts = np.empty((len(mesh.vertices), 3), dtype='f4')
    mesh.vertices.foreach_get('co', verts.ravel())
    R = np.array([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]], dtype='f4')
    vr = verts @ R.T
    lo, hi = vr.min(0), vr.max(0)
    sc = 9.0 / float(hi[2] - lo[2])
    vr = (vr - np.array([0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]), lo[2]], dtype='f4')) * sc
    mesh.vertices.foreach_set('co', vr.ravel())
    mesh.update()
    return obj


def build_pavilion_outer_healer():
    """Smooth organic rounded pillow core healing Tripo's messy rear-right boxy cutouts
    and interior furniture blobs BEFORE hollowing."""
    # Use a smooth organic 32-vertex rounded contour matching the pavilion's outer teardrop curve!
    poly = [
        (-9.18, -0.35), (-9.48,  1.25), (-9.20,  2.85), (-8.65,  3.75),
        (-7.55,  5.05), (-5.75,  6.85), (-3.50,  8.25), (-1.05,  9.12),
        ( 1.25,  9.15), ( 2.75,  8.25), ( 3.35,  6.25), ( 3.38,  3.10),
        ( 3.15,  0.10), ( 2.85, -2.55), ( 1.70, -3.50), (-1.20, -4.40),
        (-4.50, -4.05), (-7.40, -2.40),
    ]
    # Subdivide & Chaikin-smooth the rear portion so there are ZERO polygonal corners!
    pts = np.array(poly, dtype=float)
    for _ in range(2):
        nxt = []
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            nxt.append(0.75 * a + 0.25 * b)
            nxt.append(0.25 * a + 0.75 * b)
        pts = np.array(nxt)
    bm = bmesh.new()
    # Gentle dome taper top/bottom so the healer blends organically with the pavilion shell!
    c = pts.mean(axis=0)
    rings = []
    for z, sc in ((0.02, 0.94), (0.55, 0.99), (2.75, 0.99), (3.45, 0.92)):
        rings.append([Vector((c[0] + (x - c[0]) * sc, c[1] + (y - c[1]) * sc, z)) for x, y in pts])
    sj.sweep(bm, rings, loop=False, closed=True, cap=True)
    return make_obj_from_bm('Heal_PavilionCore', bm)


def build_pavilion_ground_pad():
    """Seat the rear/left underside of the pavilion cleanly onto Z=0."""
    poly = [
        (-9.50, -1.60), (-9.65,  0.80), (-9.00,  3.10), (-7.60,  5.20),
        (-5.70,  7.05), (-3.40,  8.45), (-0.90,  9.30), ( 1.35,  9.30),
        ( 2.95,  7.85), ( 3.25,  5.20), ( 3.25, -2.50), ( 5.80, -8.80),
        ( 2.80, -9.00), (-1.50, -7.80), (-5.50, -5.80), (-8.40, -3.60),
    ]
    bm = bmesh.new()
    sj.prism(bm, [Vector((x, y, 0.0)) for x, y in poly], Z_AXIS * 0.42)
    return make_obj_from_bm('Heal_BasePad', bm)


def build_roof_seam_healer():
    """Smoothly blend the upper wave flap into the lower pavilion roof strictly INSIDE the left brow."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=18, radius=1.0)
    M = (Matrix.Translation((-4.15, -0.35, 3.92))
         @ Matrix.Rotation(math.radians(-14.0), 4, 'Z')
         @ Matrix.Diagonal((3.85, 3.35, 0.30, 1.0)))
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
    return make_obj_from_bm('Heal_RoofSeam', bm)


def build_tower_solid_healers():
    """Solidify the tower L3 ceramic fascia ring, crown cap, and cleanly-bounded curved back spine wall."""
    objs = []
    # 1. Crisp circular white ceramic fascia ring between Level 2 and Level 3 (Z=5.04..5.48)
    objs.append(make_cylinder_cutter('Heal_TowerRingL3', TOWER_C, TOWER_R_OUT + 0.04,
                                     FLOOR_3_SOFFIT, FLOOR_3_Z, segs=72))
    # 2. Crisp Level 3 crown cap core (Z=8.05..8.72, tucked inside Tripo's sculpted crown rim)
    objs.append(make_cylinder_cutter('Heal_TowerCrownCore', TOWER_C, TOWER_R_OUT + 0.16,
                                     CEIL_3_Z, 8.68, segs=72))
    # 3. Solid curved white ceramic back-right structural wall of the tower — cleanly split by tier
    #    so it NEVER protrudes past +16 deg on L1/L2 or +26 deg on L3!
    objs.append(make_wedge_cutter('Heal_TowerBackL12', TOWER_C, TOWER_R_FLOOR - 0.10, TOWER_R_OUT + 0.02,
                                  16.5, 130.0, 0.0, FLOOR_3_Z + 0.02, segs=36))
    objs.append(make_wedge_cutter('Heal_TowerBackL3', TOWER_C, TOWER_R_FLOOR - 0.10, TOWER_R_OUT + 0.02,
                                  26.5, 130.0, FLOOR_3_SOFFIT, 8.62, segs=36))
    # 4. Solid ground base cylinder under the tower (Z=0.0..FLOOR_1_Z)
    objs.append(make_cylinder_cutter('Heal_TowerBase', TOWER_C, TOWER_R_OUT + 0.18, 0.0, FLOOR_1_Z + 0.04, segs=72))
    return objs


def build_arch_neck_healer():
    """Smooth rear ceramic bridge joining pavilion east flank to tower north flank so the
    interior pavilion-to-tower archway has a solid >= 0.48 m thick exterior rear wall."""
    poly = [
        (2.40, -3.50), (5.55, -3.50), (5.55, -1.75),
        (4.65, -1.55), (2.70, -1.50),
    ]
    bm = bmesh.new()
    sj.prism(bm, [Vector((x, y, 0.0)) for x, y in poly], Z_AXIS * (FLOOR_2_Z + 0.25))
    return make_obj_from_bm('Heal_ArchNeck', bm)


def build_tripo_hollow_shell(tripo_path: Path, mats):
    """Carve the exact Tripo H3.1 draft into a spotless hollow 3-storey ceramic shell."""
    tripo = import_normalized_tripo(tripo_path)
    tripo_bvh = BVHTree.FromObject(tripo, bpy.context.evaluated_depsgraph_get())

    healers = [
        build_pavilion_outer_healer(),
        build_pavilion_ground_pad(),
        build_roof_seam_healer(),
        build_arch_neck_healer(),
        *build_tower_solid_healers(),
    ]

    # --- Interior Room Voids (carved down to SHELL_SUBBASE_Z = 0.195 m so ZERO z-fighting with floors!) ---
    pav_room_poly = [
        (-8.65, -0.75), (-8.65,  1.25), (-8.00,  3.15), (-6.70,  4.95),
        (-4.95,  6.55), (-2.85,  7.75), (-0.75,  8.45), ( 1.25,  8.40),
        ( 2.25,  7.10), ( 2.55,  4.80), ( 2.55, -2.55), ( 1.85, -3.70),
        (-0.80, -4.75), (-4.50, -4.45), (-7.45, -2.70),
    ]
    bm_pr = bmesh.new()
    sj.prism(bm_pr, [Vector((x, y, SHELL_SUBBASE_Z)) for x, y in pav_room_poly],
             Z_AXIS * (CEIL_PAV_Z - SHELL_SUBBASE_Z))
    r_pav = make_obj_from_bm('Room_Pavilion', bm_pr)

    # Full-width (1.35 m wide x 2.45 m high) interior foyer-to-tower arched passage behind entry door!
    bm_conn = bmesh.new()
    conn_poly = [(1.60, -3.40), (5.30, -4.05), (5.30, -2.28), (4.15, -2.12), (1.70, -2.02)]
    sj.prism(bm_conn, [Vector((x, y, SHELL_SUBBASE_Z)) for x, y in conn_poly],
             Z_AXIS * (FLOOR_2_SOFFIT - SHELL_SUBBASE_Z))
    r_conn = make_obj_from_bm('Room_PavToTower', bm_conn)

    # Recess the curved front veranda sub-base to SHELL_SUBBASE_Z = 0.195 m strictly INSIDE the outer white lip
    # so entry_steps_plinth (Z=0.280) sits 85 mm cleanly above ceramic with ZERO z-fighting!
    front_pts = pavilion_front_curve(36)
    veranda_outer = [
        (-8.80, -1.95), (-8.00, -3.50), (-6.65, -4.95), (-4.88, -6.18),
        (-2.82, -7.22), (-0.65, -8.02), ( 1.42, -8.62), ( 3.42, -8.92),
        ( 4.45, -8.75), ( 4.18, -6.70), ( 3.60, -3.45),
    ]
    veranda_inner = [(float(p[0]), float(p[1])) for p in reversed(front_pts)]
    bm_ver = bmesh.new()
    sj.prism(bm_ver, [Vector((x, y, SHELL_SUBBASE_Z)) for x, y in (veranda_outer + veranda_inner)],
             Z_AXIS * 0.45)
    c_veranda = make_obj_from_bm('Cut_VerandaRecess', bm_ver)

    # Tower interior room cylinders (Level 1, Level 2, Level 3 + Stairwell void)
    r_t1 = make_cylinder_cutter('Room_TowerL1', TOWER_C, TOWER_R_FLOOR - 0.04, SHELL_SUBBASE_Z, FLOOR_2_SOFFIT + 0.09, segs=64)
    r_t2 = make_cylinder_cutter('Room_TowerL2', TOWER_C, TOWER_R_FLOOR - 0.04, FLOOR_2_Z - 0.08, FLOOR_3_SOFFIT + 0.06, segs=64)
    r_t3 = make_cylinder_cutter('Room_TowerL3', TOWER_C, TOWER_R_FLOOR - 0.04, FLOOR_3_Z - 0.04, CEIL_3_Z, segs=64)
    r_well = make_cylinder_cutter('Room_TowerStairWell', STAIR_WELL, STAIR_R_WELL + 0.04,
                                  FLOOR_1_Z + 0.05, CEIL_3_Z - 0.10, segs=48)

    # Direct pavilion floor recess cut (bypasses outer SDF_offset(-0.34) floor thickening at Z=0.34 m!)
    # Keeps ceramic sub-base at Z=0.195 m (91 mm BELOW oak floor!) strictly inside outer shell walls!
    pav_floor_cut_poly = [
        (-8.30, -0.75), (-8.30,  1.20), (-7.65,  3.00), (-6.40,  4.70),
        (-4.70,  6.25), (-2.70,  7.40), (-0.70,  8.05), ( 1.15,  8.00),
        ( 2.15,  6.85), ( 2.50,  4.70), ( 2.55, -1.95), ( 4.85, -2.15),
        ( 4.95, -5.15), ( 1.85, -3.70), (-0.80, -4.75), (-4.50, -4.45),
        (-7.45, -2.70),
    ]
    bm_pfc = bmesh.new()
    sj.prism(bm_pfc, [Vector((x, y, SHELL_SUBBASE_Z)) for x, y in pav_floor_cut_poly], Z_AXIS * 0.65)
    c_pav_floor = make_obj_from_bm('Cut_PavFloorRecess', bm_pfc)

    # --- Exterior Aperture Cutters ---
    n_f = len(front_pts)
    z_f_lo = np.full(n_f, SHELL_SUBBASE_Z)
    z_f_hi = np.empty(n_f)
    for i, (px, py) in enumerate(front_pts):
        t = i / (n_f - 1)
        left_taper = math.sin(min(1.0, t / 0.24) * math.pi * 0.5) ** 0.72
        arch_z = 2.90 + 0.32 * math.sin(t * math.pi)
        hit = tripo_bvh.ray_cast(Vector((px, py - 0.65, 11.0)), Vector((0, 0, -1)), 12.0)[0]
        roof_lim = (hit.z - 0.48) if (hit is not None and hit.z > 2.2) else 3.20
        z_f_hi[i] = max(FLOOR_1_Z + 0.55, min(arch_z, roof_lim))
        if t < 0.14:
            mid = 0.5 * (FLOOR_1_Z + z_f_hi[i])
            half = max(0.32, 0.5 * (z_f_hi[i] - FLOOR_1_Z) * left_taper)
            z_f_lo[i] = max(SHELL_SUBBASE_Z, mid - half)
            z_f_hi[i] = mid + half
    for _ in range(4):
        z_f_hi[1:-1] = 0.25 * z_f_hi[:-2] + 0.5 * z_f_hi[1:-1] + 0.25 * z_f_hi[2:]
        z_f_lo[1:-1] = 0.25 * z_f_lo[:-2] + 0.5 * z_f_lo[1:-1] + 0.25 * z_f_lo[2:]
    c_pav_front = make_curved_ribbon_cutter(
        'Cut_PavFront', front_pts, z_f_lo, z_f_hi, thickness=4.80, offset_n=1.20
    )

    c_entry_alcove = hst.make_box_cutter('Cut_EntryAlcove', (1.20, -6.20, SHELL_SUBBASE_Z), (3.75, -2.55, 2.95))

    # Rear curved panoramic pavilion window: smooth 36-station stadium/super-ellipse profile!
    rear_pts = pavilion_rear_window_curve(36)
    z_r_lo = np.empty(len(rear_pts))
    z_r_hi = np.empty(len(rear_pts))
    z_r_mid = 0.5 * (FLOOR_1_Z + 0.34 + 2.74)
    z_r_half_max = 0.5 * (2.74 - (FLOOR_1_Z + 0.34))
    for i in range(len(rear_pts)):
        # Parameter u in [-1, +1]; smooth super-ellipse (|u|^3.2 + |v|^3.2 = 1) gives crisp rounded ends!
        u = 2.0 * (i / (len(rear_pts) - 1)) - 1.0
        v = max(0.18, (max(0.0, 1.0 - abs(u) ** 3.2)) ** (1.0 / 3.2))
        z_r_lo[i] = z_r_mid - z_r_half_max * v
        z_r_hi[i] = z_r_mid + z_r_half_max * v
    c_pav_rear = make_curved_ribbon_cutter(
        'Cut_PavRear', rear_pts, z_r_lo, z_r_hi, thickness=4.40, offset_n=0.0
    )

    # Tower panoramic glazing openings — extended to -148 deg on L2/L3 so ZERO bare wood shows outside,
    # and trimmed cleanly at +15.5 deg (L1/L2) and +25.5 deg (L3) so ZERO white spine bleeds inside glass!
    # Also stop 40 mm inside crown soffit & L3 ring soffit so ceramic rim edges NEVER notch!
    c_t3_glass = make_wedge_cutter(
        'Cut_TowerL3Glass', TOWER_C, TOWER_R_FLOOR - 0.65, TOWER_R_OUT + 0.65,
        -150.0, 25.5, FLOOR_3_Z + 0.01, CEIL_3_Z - 0.02, segs=44
    )
    c_t2_glass = make_wedge_cutter(
        'Cut_TowerL2Glass', TOWER_C, TOWER_R_FLOOR - 0.65, TOWER_R_OUT + 0.65,
        -150.0, 15.5, FLOOR_2_Z - 0.04, FLOOR_3_SOFFIT - 0.02, segs=44
    )
    bm_t1g = bmesh.new()
    t1_angs = np.linspace(-134.0, 15.5, 40)
    t1_secs = []
    for ad in t1_angs:
        d = polar(ad)
        z_bot = diagonal_wave_cradle_z(ad) + 0.05
        z_top = FLOOR_2_Z + 0.02
        if z_top - z_bot < 0.08:
            z_bot = z_top - 0.08
        p_in = TOWER_C + d * (TOWER_R_FLOOR - 0.70)
        p_out = TOWER_C + d * (TOWER_R_OUT + 0.65)
        t1_secs.append([
            Vector((p_out.x, p_out.y, z_bot)),
            Vector((p_in.x, p_in.y, z_bot)),
            Vector((p_in.x, p_in.y, z_top)),
            Vector((p_out.x, p_out.y, z_top)),
        ])
    sj.sweep(bm_t1g, t1_secs, loop=False, closed=True, cap=True)
    c_t1_glass = make_obj_from_bm('Cut_TowerL1Glass', bm_t1g)

    # Front rising saddle louver & clerestory pocket: sweep forward past the louvers so NO thin
    # front hanging ceramic fang can remain, while keeping >= 0.56 m smooth ceramic S-wave roof thickness!
    saddle_xs = np.linspace(0.05, 3.30, 22)
    saddle_xy = [(x, -4.40 - 0.35 * max(0.0, (x - 1.4) / 1.90)) for x in saddle_xs]
    s_zlo = np.empty(len(saddle_xs))
    s_zhi = np.empty(len(saddle_xs))
    for i, (sx, sy) in enumerate(saddle_xy):
        s_zlo[i] = 4.12 if sx < 2.2 else 3.55
        roof_z = 8.20
        for dy_test in (-1.45, -0.95, -0.45, 0.05, 0.55):
            hit = tripo_bvh.ray_cast(Vector((sx, sy + dy_test, 11.0)), Vector((0, 0, -1)), 12.0)[0]
            if hit is not None and hit.z > s_zlo[i] + 0.68:
                roof_z = min(roof_z, hit.z - 0.56)
        s_zhi[i] = max(s_zlo[i] + 0.12, roof_z)
    # Enforce strictly monotonic smooth S-curve rise across the saddle so zero tooth/hook can ever form!
    for i in range(1, len(s_zhi)):
        s_zhi[i] = max(s_zhi[i], s_zhi[i - 1])
    for _ in range(8):
        s_zhi[1:-1] = 0.25 * s_zhi[:-2] + 0.5 * s_zhi[1:-1] + 0.25 * s_zhi[2:]
    c_saddle = make_curved_ribbon_cutter(
        'Cut_Saddle', saddle_xy, s_zlo, s_zhi, thickness=2.40, offset_n=0.0
    )
    # Upper-only forward sweep (z >= 4.75 m, strictly where s_zhi > 4.95 m!) shaves the hanging S-wave brow tooth
    # completely smooth without EVER touching the lower pavilion roof or front entry arch below!
    up_idx = [i for i in range(len(saddle_xs)) if s_zhi[i] > 4.95]
    c_saddle_up = make_curved_ribbon_cutter(
        'Cut_SaddleUpper', [saddle_xy[i] for i in up_idx],
        np.full(len(up_idx), 4.75), np.array([s_zhi[i] for i in up_idx]),
        thickness=3.80, offset_n=0.60
    )

    # Shave Tripo's rough vertical rear tower ribs cleanly off the +Y curved back wall
    # so our rear cedar louvers sit on spotless smooth white ceramic (zero zebra striping!)
    c_rear_ribs = make_wedge_cutter(
        'Cut_TowerRearRibs', TOWER_C, TOWER_R_OUT + 0.02, TOWER_R_OUT + 0.72,
        42.0, 134.0, FLOOR_1_Z + 0.02, 8.15, segs=36
    )

    c_ground = hst.make_box_cutter('Cut_Ground', (-12.0, -11.0, -3.0), (12.0, 11.0, 0.01))

    # --- OpenVDB Geometry Nodes Pipeline (Blender 5.2 native SDF at 40 mm voxels) ---
    host_mesh = bpy.data.meshes.new('_Host')
    host = bpy.data.objects.new('_Host', host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new('SDFShell', 'NODES')
    ng = bpy.data.node_groups.new('ShellTallSDF', 'GeometryNodeTree')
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
        if op in ('UNION', 'INTERSECT'):
            ng.links.new(g1, n.inputs[1])
            for g in (g2_list if isinstance(g2_list, list) else [g2_list]):
                ng.links.new(g, n.inputs[1])
        else:
            ng.links.new(g1, n.inputs[0])
            for g in (g2_list if isinstance(g2_list, list) else [g2_list]):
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

    outer = sdf_bool('UNION', obj_to_sdf(tripo), [obj_to_sdf(h) for h in healers])
    outer = sdf_mean_curv(outer, 5)

    safe_inner = sdf_offset(outer, -SHELL_WALL_M)
    rooms_safe = sdf_bool('INTERSECT', safe_inner, obj_to_sdf(r_pav))
    tower_voids = sdf_bool('UNION', obj_to_sdf(r_t1),
                           [obj_to_sdf(r_conn), obj_to_sdf(r_t2), obj_to_sdf(r_t3), obj_to_sdf(r_well)])
    interior_void = sdf_bool('UNION', rooms_safe, tower_voids)

    hollow = sdf_bool('DIFFERENCE', outer, interior_void)
    cutters = [c_ground, c_veranda, c_pav_floor, c_pav_front, c_entry_alcove, c_pav_rear,
               c_t1_glass, c_t2_glass, c_t3_glass, c_saddle, c_saddle_up, c_rear_ribs]
    result = sdf_bool('DIFFERENCE', hollow, [obj_to_sdf(c) for c in cutters])
    result = sdf_fillet(result, 2)
    result = sdf_mean_curv(result, 2)

    g2m = ng.nodes.new('GeometryNodeGridToMesh')
    g2m.inputs['Threshold'].default_value = 0.0
    g2m.inputs['Adaptivity'].default_value = 0.028
    ng.links.new(result, g2m.inputs['Grid'])
    out_node = ng.nodes.new('NodeGroupOutput')
    ng.links.new(g2m.outputs['Mesh'], out_node.inputs['Geometry'])

    deps = bpy.context.evaluated_depsgraph_get()
    final_mesh = bpy.data.meshes.new_from_object(host.evaluated_get(deps))
    final_mesh.name = 'Tripo_Carved_Shell_Mesh'
    shell_obj = bpy.data.objects.new('Tripo_Carved_Shell', final_mesh)
    bpy.context.collection.objects.link(shell_obj)

    for o in [host, tripo, *healers, r_pav, r_conn, r_t1, r_t2, r_t3, r_well, *cutters]:
        bpy.data.objects.remove(o, do_unlink=True)

    # Keep only largest connected shell component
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
        print(f'  Removed {len(comps)-1} tiny voxel islands ({sum(len(c) for c in comps[1:])} verts)', flush=True)
        bmesh.ops.delete(bm, geom=[v for c in comps[1:] for v in c], context='VERTS')
        bm.to_mesh(shell_obj.data)
    bm.free()

    shell_obj.data.calc_loop_triangles()
    cur = len(shell_obj.data.loop_triangles)
    if cur > SHELL_TRI_TARGET:
        bpy.ops.object.select_all(action='DESELECT')
        shell_obj.select_set(True)
        bpy.context.view_layer.objects.active = shell_obj
        dec = shell_obj.modifiers.new('Dec', 'DECIMATE')
        dec.ratio = SHELL_TRI_TARGET / cur
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats['shell'])
    hst.box_project_uv(shell_obj, scale=0.35)
    for p in shell_obj.data.polygons:
        p.use_smooth = True

    mesh = shell_obj.data
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype='i4')
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype='i4')
    p = np.array([v.co[:] for v in mesh.vertices])
    base = np.array([v.normal[:] for v in mesh.vertices])
    repaired = shell_finish.fair_isolated_tips(p, base, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1e-6))
    mesh.vertices.foreach_set('co', repaired.astype('f4').ravel())
    mesh.update()
    current = np.array([v.normal[:] for v in mesh.vertices])
    fitted_n = shell_finish.fit_normals(repaired, current, edges, faces)
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    finish_report = dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current - fitted_n, axis=1) > 1e-4).sum()),
        max_normal_change_deg=float(np.degrees(np.arccos(
            np.clip((current * fitted_n).sum(axis=1), -1.0, 1.0))).max()),
    )
    print('Skin fairing:', finish_report, flush=True)
    mesh.calc_loop_triangles()
    print(f'Class-A Tripo shell_tall: {len(mesh.loop_triangles)} tris', flush=True)

    meta_geom = {
        'front_pts': front_pts, 'front_zlo': z_f_lo, 'front_zhi': z_f_hi,
        'rear_pts': rear_pts, 'rear_zlo': z_r_lo, 'rear_zhi': z_r_hi,
        'finish': finish_report,
    }
    return shell_obj, meta_geom


# ---------------------------------------------------------------------------
# Stage 2: Coupled Photovoltaic Roof Laminates + 5-LOD Refit Preflight Check
# ---------------------------------------------------------------------------
def build_pv_laminates(shell_obj, mats):
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_roof_zone(x_range, y_range, z_band, mask_fn, step=0.075):
        pts = []
        for x in np.arange(x_range[0], x_range[1], step):
            for y in np.arange(y_range[0], y_range[1], step):
                if not mask_fn(x, y):
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), z_band[1] + 5.0)), Vector((0, 0, -1)), 15.0)
                if p is not None and z_band[0] < p.z < z_band[1] and n.z > 0.76:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    # Enlarged lower wave pavilion oval + upper tower crown circle (clean white ceramic margin all around!)
    pts_lower = sample_roof_zone(
        (-8.0, -0.8), (-3.6, 4.9), (3.50, 4.95),
        lambda x, y: ((x + 4.40) / 3.25) ** 2 + ((y - 0.65) / 3.30) ** 2 <= 1.0,
    )
    pts_upper = sample_roof_zone(
        (3.1, 9.8), (-8.6, -1.6), (8.25, 9.15),
        lambda x, y: math.hypot(x - TOWER_C.x, y - TOWER_C.y) <= 2.82,
    )

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for key, points, band, inset, n, rings in [
        ('pv_lower', pts_lower, (3.40, 5.05), 0.18, 68, 9),
        ('pv_upper', pts_upper, (8.15, 9.25), 0.18, 68, 9),
    ]:
        print(f'  PV [{key}]: {len(points)} sampled roof points', flush=True)
        field = roof_laminate.fit(points, tree, band, inset, n, rings)
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field['contact'] = report
        print(f'  ROOF {key} LOD0: {report}', flush=True)
        specs.append(field)
        u = np.asarray(field['u'])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field['origin']) @ axes) / (8 * 0.166)
        for mesh_bm, triangles in zip(parts, (glass, rim)):
            layer = mesh_bm.loops.layers.uv.get('UVMap') or mesh_bm.loops.layers.uv.new('UVMap')
            verts = {k: mesh_bm.verts.new(panel[k]) for k in np.unique(triangles)}
            for tri in triangles:
                face = mesh_bm.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    # Inline 5-LOD preflight verification simulating cook.py decimation ratios!
    for level, ratio in ((1, 0.55), (2, 0.30), (3, 0.14), (4, 0.06)):
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
        bpy.context.collection.objects.link(dup)
        bpy.context.view_layer.objects.active = dup
        dec = dup.modifiers.new('LodCheck', 'DECIMATE')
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
            print(f'  ROOF preflight field={fi} LOD{level}: clr={rep["clearance_guaranteed_m"]*1000:.1f}mm corr={rep["correction_m"]*1000:.1f}mm', flush=True)
        bpy.data.objects.remove(dup, do_unlink=True)

    cells = hst.link_mesh('solar_pv_arrays', parts[0], mats['solar'], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh('solar_pv_frames', parts[1], mats['frame'], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError('Photovoltaic surface intersects roof')
    laminate = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: Pavilion Curtain Wall, Tower Glazing, Entry Door, & Scribed Cedar Louvers
# ---------------------------------------------------------------------------
def build_exterior_glazing_door_and_louvers(shell_obj, meta_geom, mats):
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_frame = bmesh.new()
    bm_teal = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_door = bmesh.new()
    bm_led = bmesh.new()
    bm_steel = bmesh.new()

    def add_mullion(p0, p1, half_w=0.028, half_d=0.048, normal_dir=None):
        p0, p1 = Vector(p0), Vector(p1)
        if (p1 - p0).length < 0.03:
            return
        if normal_dir is None:
            hst.add_beam(bm_frame, p0, p1, half_w, half_d)
            return
        nrm = Vector((normal_dir.x, normal_dir.y, 0.0)).normalized()
        tang = Z_AXIS.cross(nrm).normalized()
        ring = [p0 + tang * dt + nrm * dn for dt, dn in (
            (-half_w, -half_d), (half_w, -half_d), (half_w, half_d), (-half_w, half_d)
        )]
        sj.prism(bm_frame, ring, p1 - p0)

    # 1. Ground Pavilion Front Curved Curtain Wall (9 planar bays; bay 8 = OPEN walkable sliding entry!)
    f_pts = meta_geom['front_pts']
    f_zlo = np.maximum(FLOOR_1_Z, meta_geom['front_zlo'])
    f_zhi = meta_geom['front_zhi']
    n_bays = 9
    bay_idx = np.linspace(0, len(f_pts) - 1, n_bays + 1)
    bay_xy = np.column_stack([
        np.interp(bay_idx, np.arange(len(f_pts)), f_pts[:, 0]),
        np.interp(bay_idx, np.arange(len(f_pts)), f_pts[:, 1]),
    ])
    bay_zlo = np.interp(bay_idx, np.arange(len(f_pts)), f_zlo)
    bay_zhi = np.interp(bay_idx, np.arange(len(f_pts)), f_zhi)

    head_ring_f, sill_ring_f = [], []
    for k in range(n_bays + 1):
        px, py = bay_xy[k]
        p_prev = bay_xy[max(0, k - 1)]
        p_next = bay_xy[min(n_bays, k + 1)]
        tang = Vector((p_next[0] - p_prev[0], p_next[1] - p_prev[1], 0.0)).normalized()
        out_n = Vector((tang.y, -tang.x, 0.0)).normalized()
        zl = float(bay_zlo[k])
        zh = float(bay_zhi[k])
        hit_up = bvh.ray_cast(Vector((px, py, max(zl + 0.4, zh - 0.5))), Z_AXIS, 1.8)[0]
        if hit_up is not None and hit_up.z > zl + 0.45:
            zh = min(zh + 0.18, hit_up.z + 0.03)
        bay_zhi[k] = zh
        add_mullion((px, py, zl - 0.02), (px, py, zh + 0.04), half_w=0.030, half_d=0.052, normal_dir=out_n)
        p_top = Vector((px, py, zh))
        p_bot = Vector((px, py, zl))
        head_ring_f.append([p_top + out_n * dn + Z_AXIS * dz for dn, dz in (
            (-0.060, -0.040), (0.060, -0.040), (0.060, 0.075), (-0.060, 0.075)
        )])
        sill_ring_f.append([p_bot + out_n * dn + Z_AXIS * dz for dn, dz in (
            (-0.065, -0.035), (0.065, -0.035), (0.065, 0.015), (-0.065, 0.015)
        )])
    sj.sweep(bm_frame, head_ring_f)
    sj.sweep(bm_frame, sill_ring_f)

    open_bay = 8  # Rightmost bay (~X=0.55..1.95, clear width ~1.45 m, right beside the LED cedar door!)
    for k in range(n_bays):
        p0 = Vector((bay_xy[k][0], bay_xy[k][1], 0.0))
        p1 = Vector((bay_xy[k + 1][0], bay_xy[k + 1][1], 0.0))
        zl0, zh0 = float(bay_zlo[k]), float(bay_zhi[k])
        zl1, zh1 = float(bay_zlo[k + 1]), float(bay_zhi[k + 1])
        tang = (p1 - p0).normalized()
        out_n = Vector((tang.y, -tang.x, 0.0)).normalized()
        if k == open_bay:
            for d_track in (-0.045, 0.045):
                hst.add_beam(bm_steel, p0 + out_n * d_track + Z_AXIS * (FLOOR_1_OAK + 0.003),
                             p1 + out_n * d_track + Z_AXIS * (FLOOR_1_OAK + 0.003), 0.012, 0.004)
            continue
        bm_glass.faces.new((
            bm_glass.verts.new(p0 + Z_AXIS * zl0),
            bm_glass.verts.new(p1 + Z_AXIS * zl1),
            bm_glass.verts.new(p1 + Z_AXIS * zh1),
            bm_glass.verts.new(p0 + Z_AXIS * zh0),
        ))

    meta_geom['bay_xy'] = bay_xy
    meta_geom['bay_zhi'] = bay_zhi

    # 2. Rear Curved Panoramic Pavilion Window (+Y wall, full 360-deg closed stadium reveal & bronze bezel!)
    r_pts = meta_geom['rear_pts']
    r_zlo = meta_geom['rear_zlo']
    r_zhi = meta_geom['rear_zhi']
    n_r = len(r_pts)
    # Build closed perimeter loop (bottom left->right, then top right->left) so teal reveal & bezel wrap ALL 4 sides!
    perim_pts, perim_out, perim_rad = [], [], []
    for i in range(n_r):
        p = Vector((r_pts[i][0], r_pts[i][1], r_zlo[i]))
        p_prev = r_pts[max(0, i - 1)]
        p_next = r_pts[min(n_r - 1, i + 1)]
        tang = Vector((p_next[0] - p_prev[0], p_next[1] - p_prev[1], 0.0)).normalized()
        out_n = Vector((-tang.y, tang.x, 0.0)).normalized()
        # Outward in-plane direction pointing away from window center into ceramic wall
        u = 2.0 * (i / (n_r - 1)) - 1.0
        d_inplane = (tang * (u * 0.85) - Z_AXIS * (1.0 - 0.65 * abs(u))).normalized()
        perim_pts.append(p)
        perim_out.append(out_n)
        perim_rad.append(d_inplane)
    for i in range(n_r - 1, -1, -1):
        p = Vector((r_pts[i][0], r_pts[i][1], r_zhi[i]))
        p_prev = r_pts[max(0, i - 1)]
        p_next = r_pts[min(n_r - 1, i + 1)]
        tang = Vector((p_next[0] - p_prev[0], p_next[1] - p_prev[1], 0.0)).normalized()
        out_n = Vector((-tang.y, tang.x, 0.0)).normalized()
        u = 2.0 * (i / (n_r - 1)) - 1.0
        d_inplane = (tang * (u * 0.85) + Z_AXIS * (1.0 - 0.65 * abs(u))).normalized()
        perim_pts.append(p)
        perim_out.append(out_n)
        perim_rad.append(d_inplane)

    teal_loop, frame_loop = [], []
    for p, out_n, d_rad in zip(perim_pts, perim_out, perim_rad):
        # Keep teal reveal tucked cleanly inside the ceramic wall aperture (zero protruding outer bar!)
        teal_loop.append([
            p + d_rad * 0.01 + out_n * 0.12,
            p + d_rad * 0.09 + out_n * 0.13,
            p + d_rad * 0.10 - out_n * 0.24,
            p + d_rad * 0.01 - out_n * 0.22,
        ])
        frame_loop.append([
            p - d_rad * 0.025 + out_n * 0.055,
            p + d_rad * 0.045 + out_n * 0.055,
            p + d_rad * 0.045 - out_n * 0.055,
            p - d_rad * 0.025 - out_n * 0.055,
        ])
    sj.sweep(bm_teal, teal_loop, loop=True)
    sj.sweep(bm_frame, frame_loop, loop=True)

    # Planar glass bays & vertical bronze mullions across the rear stadium window (6 bays)
    n_rbays = 6
    rb_idx = np.linspace(0, n_r - 1, n_rbays + 1)
    rb_xy = np.column_stack([
        np.interp(rb_idx, np.arange(n_r), r_pts[:, 0]),
        np.interp(rb_idx, np.arange(n_r), r_pts[:, 1]),
    ])
    rb_zlo = np.interp(rb_idx, np.arange(n_r), r_zlo)
    rb_zhi = np.interp(rb_idx, np.arange(n_r), r_zhi)
    for k in range(1, n_rbays):
        px, py = rb_xy[k]
        p_prev, p_next = rb_xy[k - 1], rb_xy[k + 1]
        tang = Vector((p_next[0] - p_prev[0], p_next[1] - p_prev[1], 0.0)).normalized()
        out_n = Vector((-tang.y, tang.x, 0.0)).normalized()
        add_mullion((px, py, float(rb_zlo[k]) - 0.02), (px, py, float(rb_zhi[k]) + 0.02),
                    half_w=0.026, half_d=0.048, normal_dir=out_n)
    # Tessellate glass across all 35 fine stations so glass fills curved stadium ends with ZERO corner gaps!
    for i in range(n_r - 1):
        p0 = Vector((r_pts[i][0], r_pts[i][1], 0.0))
        p1 = Vector((r_pts[i + 1][0], r_pts[i + 1][1], 0.0))
        bm_glass.faces.new((
            bm_glass.verts.new(p0 + Z_AXIS * float(r_zlo[i])),
            bm_glass.verts.new(p1 + Z_AXIS * float(r_zlo[i + 1])),
            bm_glass.verts.new(p1 + Z_AXIS * float(r_zhi[i + 1])),
            bm_glass.verts.new(p0 + Z_AXIS * float(r_zhi[i])),
        ))

    # 3. Iconic Vertical-Slatted Cedar Entrance Door + LED Strip + Sidelight + Closed Curved Cedar Arch Cheek!
    door_c = Vector((2.58, -3.55, FLOOR_1_Z))
    door_u = polar(-12.0)
    door_n = polar(-102.0)
    dw = 1.18
    dh = 2.66

    def dpt(x, d, z):
        return door_c + door_u * x + door_n * d + Z_AXIS * z

    leaf_ring = [dpt(-dw * 0.5, 0.04, 0.012), dpt(dw * 0.5, 0.04, 0.012),
                 dpt(dw * 0.5, 0.04, dh), dpt(-dw * 0.5, 0.04, dh)]
    sj.prism(bm_door, leaf_ring, -door_n * 0.085)
    for sign, face_d in ((1.0, 0.041), (-1.0, -0.046)):
        for sx in np.linspace(-0.48, 0.48, 9):
            if abs(sx) < 0.06:
                continue
            hst.add_beam(bm_frame, dpt(sx, face_d, 0.02), dpt(sx, face_d, dh - 0.02), 0.003, 0.002, up=door_n)
        d_ch = face_d + sign * 0.006
        hst.add_beam(bm_frame, dpt(0.0, d_ch, 0.04), dpt(0.0, d_ch, dh - 0.04), 0.024, 0.010, up=door_n)
        hst.add_beam(bm_led, dpt(0.0, d_ch + sign * 0.011, 0.06), dpt(0.0, d_ch + sign * 0.011, dh - 0.06), 0.012, 0.003, up=door_n)
        hx = -0.22
        for hz in (0.86, 1.56):
            hst.add_beam(bm_frame, dpt(hx, face_d, hz), dpt(hx, face_d + sign * 0.065, hz), 0.011, 0.011)
        hst.add_beam(bm_frame, dpt(hx, face_d + sign * 0.065, 0.78), dpt(hx, face_d + sign * 0.065, 1.64), 0.016, 0.014, up=door_n)
    hst.add_beam(bm_frame, dpt(-dw * 0.5 - 0.03, 0.0, 0.0), dpt(-dw * 0.5 - 0.03, 0.0, dh + 0.06), 0.032, 0.065, up=door_n)
    hst.add_beam(bm_frame, dpt(dw * 0.5 + 0.03, 0.0, 0.0), dpt(dw * 0.5 + 0.03, 0.0, dh + 0.06), 0.032, 0.065, up=door_n)
    hst.add_beam(bm_frame, dpt(-dw * 0.5 - 0.06, 0.0, dh + 0.03), dpt(dw * 0.5 + 0.56, 0.0, dh + 0.03), 0.035, 0.065, up=door_n)
    hst.add_beam(bm_frame, dpt(dw * 0.5 + 0.54, 0.0, 0.0), dpt(dw * 0.5 + 0.54, 0.0, dh + 0.06), 0.032, 0.065, up=door_n)
    bm_glass.faces.new((
        bm_glass.verts.new(dpt(dw * 0.5 + 0.04, 0.0, 0.02)),
        bm_glass.verts.new(dpt(dw * 0.5 + 0.52, 0.0, 0.02)),
        bm_glass.verts.new(dpt(dw * 0.5 + 0.52, 0.0, dh)),
        bm_glass.verts.new(dpt(dw * 0.5 + 0.04, 0.0, dh)),
    ))
    hst.add_beam(bm_steel, dpt(-dw * 0.5 - 0.08, 0.0, 0.008), dpt(dw * 0.5 + 0.56, 0.0, 0.008), 0.14, 0.008)

    # Closed curved warm vertical-slatted cedar enclosure wall closing the right cheek of the entry arch
    # (from sidelight right jamb at (3.68, -3.79) sweeping cleanly into the sloping diagonal ceramic wave arch!)
    # Matches shell_tall-clean.png and seals Tower L1 & the spiral stair 100% weather-tight from the porch!
    cheek_ctrl = np.array([
        [3.66, -3.78],
        [3.92, -4.55],
        [4.12, -5.45],
        [4.28, -6.40],
        [4.38, -7.30],
    ], dtype=float)
    n_chk = 18
    chk_xy = np.column_stack([
        np.interp(np.linspace(0, 1, n_chk), np.linspace(0, 1, len(cheek_ctrl)), cheek_ctrl[:, 0]),
        np.interp(np.linspace(0, 1, n_chk), np.linspace(0, 1, len(cheek_ctrl)), cheek_ctrl[:, 1]),
    ])
    chk_secs = []
    for i in range(n_chk):
        cx, cy = chk_xy[i]
        p_prev = chk_xy[max(0, i - 1)]
        p_next = chk_xy[min(n_chk - 1, i + 1)]
        tang = Vector((p_next[0] - p_prev[0], p_next[1] - p_prev[1], 0.0)).normalized()
        # tang points toward -Y (+dx, -dy) -> (-tang.y, tang.x) = (+dy, +dx) points +X (tower);
        # porch-facing outward normal pointing -X toward front veranda is (tang.y, -tang.x)!
        out_n = Vector((tang.y, -tang.x, 0.0)).normalized()
        h_up = bvh.ray_cast(Vector((cx, cy, FLOOR_1_Z + 0.25)), Z_AXIS, 3.6)[0]
        zt = min(FLOOR_2_Z + 0.04, (h_up.z + 0.06) if (h_up and h_up.z > FLOOR_1_Z + 0.4) else 2.80)
        p = Vector((cx, cy, 0.0))
        chk_secs.append([
            p + out_n * 0.04 + Z_AXIS * (FLOOR_1_Z - 0.02),
            p - out_n * 0.14 + Z_AXIS * (FLOOR_1_Z - 0.02),
            p - out_n * 0.14 + Z_AXIS * zt,
            p + out_n * 0.04 + Z_AXIS * zt,
        ])
        # Crisp vertical cedar battens facing the front porch (matching shell_tall-clean.png!)
        if zt > FLOOR_1_Z + 0.35:
            hst.add_beam(bm_cedar, p + out_n * 0.062 + Z_AXIS * FLOOR_1_Z,
                         p + out_n * 0.062 + Z_AXIS * (zt - 0.02), 0.032, 0.028, up=out_n)
    sj.sweep(bm_cedar, chk_secs)

    # Crisp recessed architectural warm cedar transom lintel flush above the entrance door + linear LED strip
    sof_ring = [
        dpt(-dw * 0.5 - 0.10, 0.22, dh + 0.06),
        dpt( dw * 0.5 + 0.56, 0.22, dh + 0.06),
        dpt( dw * 0.5 + 0.56, -0.18, dh + 0.06),
        dpt(-dw * 0.5 - 0.10, -0.18, dh + 0.06),
    ]
    sj.prism(bm_cedar, sof_ring, Z_AXIS * 0.06)
    hst.add_beam(bm_led, dpt(-dw * 0.48, 0.14, dh + 0.052), dpt(dw * 0.48, 0.14, dh + 0.052), 0.015, 0.007)

    # 4. 3-Storey Cylindrical Panoramic Tower Glazing (L2/L3 extended to -148 deg matching shell_tall-clean.png!)
    def build_tower_glazing_tier(ang0_deg, ang1_deg, nbays, z_bot_fn, z_top_val):
        angs = np.linspace(ang0_deg, ang1_deg, nbays + 1)
        top_rail, bot_rail = [], []
        for ad in angs:
            d = polar(ad)
            p_xy = TOWER_C + d * TOWER_R_GLASS
            zb = z_bot_fn(ad) if callable(z_bot_fn) else float(z_bot_fn)
            zt = float(z_top_val)
            if zt - zb < 0.18:
                zb = zt - 0.18
            add_mullion((p_xy.x, p_xy.y, zb - 0.03), (p_xy.x, p_xy.y, zt + 0.03),
                        half_w=0.026, half_d=0.048, normal_dir=d)
            top_rail.append([p_xy + d * dn + Z_AXIS * (zt + dz) for dn, dz in ((-0.052, -0.032), (0.052, -0.032), (0.052, 0.042), (-0.052, 0.042))])
            bot_rail.append([p_xy + d * dn + Z_AXIS * (zb + dz) for dn, dz in ((-0.052, -0.042), (0.052, -0.042), (0.052, 0.032), (-0.052, 0.032))])
        sj.sweep(bm_frame, top_rail)
        sj.sweep(bm_frame, bot_rail)
        for k in range(nbays):
            a0, a1 = angs[k], angs[k + 1]
            p0 = TOWER_C + polar(a0) * TOWER_R_GLASS
            p1 = TOWER_C + polar(a1) * TOWER_R_GLASS
            zb0 = z_bot_fn(a0) if callable(z_bot_fn) else float(z_bot_fn)
            zb1 = z_bot_fn(a1) if callable(z_bot_fn) else float(z_bot_fn)
            zt = float(z_top_val)
            if zt - min(zb0, zb1) < 0.15:
                continue
            bm_glass.faces.new((
                bm_glass.verts.new(p0 + Z_AXIS * zb0),
                bm_glass.verts.new(p1 + Z_AXIS * zb1),
                bm_glass.verts.new(p1 + Z_AXIS * zt),
                bm_glass.verts.new(p0 + Z_AXIS * zt),
            ))

    build_tower_glazing_tier(-134.0, 15.0, 9, lambda a: diagonal_wave_cradle_z(a) + 0.01, FLOOR_2_Z)
    build_tower_glazing_tier(-148.0, 15.0, 10, FLOOR_2_Z, FLOOR_3_SOFFIT)
    build_tower_glazing_tier(-148.0, 25.0, 11, FLOOR_3_Z, CEIL_3_Z)

    # Sleek architectural 90 mm dark-bronze transom band around Level 2 floor slab edge (harmonious with L3 ceramic ribbon!)
    f2_angs = np.linspace(-149.0, 16.0, 52)
    f2_secs = []
    for ad in f2_angs:
        d = polar(ad)
        p = TOWER_C + d * (TOWER_R_GLASS + 0.015)
        f2_secs.append([p + d * dn + Z_AXIS * z for dn, z in (
            (-0.18, FLOOR_2_SOFFIT), (-0.02, FLOOR_2_Z - 0.095), (0.048, FLOOR_2_Z - 0.088),
            (0.048, FLOOR_2_Z + 0.008), (-0.18, FLOOR_2_Z + 0.008)
        )])
    sj.sweep(bm_frame, f2_secs)

    # 5. Sculptural Vertical Warm Cedar Louvers:
    #    (a) Rising S-wave saddle screen (X = 0.85..3.25) PLUS
    #    (b) Curved tower west-cheek vertical louvers wrapping seamlessly from saddle (3.25)
    #        around the tower cylinder (-182 deg -> -150 deg) right up to the L2/L3 glazing mullion!
    #    ZERO bare wood wall exposed outside!
    def add_scribed_cedar_fin(cx, cy, z_probe, yaw_deg, half_t=0.044, half_d=0.22):
        rot = Matrix.Rotation(math.radians(yaw_deg), 3, 'Z')
        corners_2d = [(-half_t, -half_d), (half_t, -half_d), (half_t, half_d), (-half_t, half_d)]
        bot_pts, top_pts = [], []
        for dx, dy in corners_2d:
            off = rot @ Vector((dx, dy, 0.0))
            qx, qy = cx + off.x, cy + off.y
            h_up = bvh.ray_cast(Vector((qx, qy, z_probe)), Z_AXIS, 5.2)[0]
            h_dn = bvh.ray_cast(Vector((qx, qy, z_probe)), -Z_AXIS, 5.2)[0]
            if h_up is None or h_dn is None:
                return False
            h_roof = bvh.ray_cast(Vector((qx, qy, 11.0)), -Z_AXIS, 12.0)[0]
            zt = h_up.z + 0.025
            if h_roof is not None:
                zt = min(zt, h_roof.z - 0.16)
            zb = h_dn.z - 0.025
            if zt - zb < 0.30:
                return False
            bot_pts.append(Vector((qx, qy, zb)))
            top_pts.append(Vector((qx, qy, zt)))
        sj.sweep(bm_cedar, [bot_pts, top_pts], loop=False, closed=True, cap=True)
        return True

    n_front_fins = 14
    fins_placed = 0
    for k in range(n_front_fins):
        t = k / (n_front_fins - 1)
        fx = 0.85 + t * 2.35
        fy = -4.20 - 0.45 * t
        h_top = bvh.ray_cast(Vector((fx, fy, 11.0)), -Z_AXIS, 12.0)[0]
        if h_top is None or h_top.z < 4.75:
            continue
        z_mid = 0.5 * (4.20 + (h_top.z - 0.40))
        if add_scribed_cedar_fin(fx, fy, z_mid, yaw_deg=14.0, half_t=0.044, half_d=0.22):
            fins_placed += 1

    # Curved tower west-cheek vertical cedar louvers wrapping from -184 deg to -151 deg (L2 & L3!)
    # seamlessly bridging the front saddle louvers into the left jamb of the panoramic tower glazing!
    cheek_fins = 0
    for ad in np.linspace(-184.0, -151.0, 9):
        d = polar(ad)
        p = TOWER_C + d * (TOWER_R_GLASS + 0.04)
        tang = Z_AXIS.cross(d).normalized()
        for z_bot_c, z_top_c in ((FLOOR_2_Z + 0.02, FLOOR_3_SOFFIT + 0.03), (FLOOR_3_Z - 0.01, CEIL_3_Z + 0.03)):
            # Also check actual roof height above p so L3 cheek fins never poke out crown!
            h_rf = bvh.ray_cast(Vector((p.x, p.y, 11.0)), -Z_AXIS, 12.0)[0]
            zt = min(z_top_c, h_rf.z - 0.22) if (h_rf and h_rf.z > 6.5) else z_top_c
            ring = [p + tang * dt + d * dn + Z_AXIS * z_bot_c for dt, dn in (
                (-0.044, -0.06), (0.044, -0.06), (0.044, 0.14), (-0.044, 0.14)
            )]
            sj.prism(bm_cedar, ring, Z_AXIS * (zt - z_bot_c))
        cheek_fins += 1
    print(f'  Front saddle louvers: {fins_placed}/{n_front_fins}, tower west-cheek louvers: {cheek_fins}', flush=True)

    # Glazed clerestory wedge tucked strictly UNDERNEATH the rising S-wave saddle brow (zero roof poke-through!)
    cl_xs = np.linspace(0.32, 0.80, 3)
    cl_y = -3.72
    cl_pts = []
    for cx in cl_xs:
        h_top = bvh.ray_cast(Vector((cx, cl_y, 11.0)), -Z_AXIS, 12.0)[0]
        h_top_f = bvh.ray_cast(Vector((cx, cl_y - 0.22, 11.0)), -Z_AXIS, 12.0)[0]
        if h_top is None or h_top_f is None or min(h_top.z, h_top_f.z) < 4.95:
            continue
        z_mid = 0.5 * (4.18 + (h_top.z - 0.42))
        h_up = bvh.ray_cast(Vector((cx, cl_y, z_mid)), Z_AXIS, 4.0)[0]
        h_dn = bvh.ray_cast(Vector((cx, cl_y, z_mid)), -Z_AXIS, 4.0)[0]
        zt_cap = min(h_up.z - 0.01, min(h_top.z, h_top_f.z) - 0.30) if h_up else 0.0
        if h_up and h_dn and zt_cap - h_dn.z > 0.32:
            cl_pts.append((cx, cl_y, h_dn.z - 0.02, zt_cap))
    for i, (cx, cy, zb, zt) in enumerate(cl_pts):
        add_mullion((cx, cy, zb), (cx, cy, zt), half_w=0.024, half_d=0.042, normal_dir=Vector((0, -1, 0)))
        if i + 1 < len(cl_pts):
            nx, ny, nzb, nzt = cl_pts[i + 1]
            bm_glass.faces.new((
                bm_glass.verts.new((cx, cy, zb)),
                bm_glass.verts.new((nx, ny, nzb)),
                bm_glass.verts.new((nx, ny, nzt)),
                bm_glass.verts.new((cx, cy, zt)),
            ))

    # Rear curved vertical cedar louver screen wrapping the smooth shaved +Y back of the tower
    # (46..124 deg covers the full curved tower rear seamlessly into the neck!)
    rear_fins = 0
    for k in range(20):
        ad = 46.0 + k * (78.0 / 19.0)
        d = polar(ad)
        p = TOWER_C + d * (TOWER_R_OUT + 0.10)
        h_roof = bvh.ray_cast(Vector((p.x, p.y, 11.0)), -Z_AXIS, 12.0)[0]
        z_top_fin = min(8.16, (h_roof.z - 0.28) if (h_roof and h_roof.z > 6.0) else 8.14)
        z_bot_fin = FLOOR_1_Z + 0.04
        tang = Z_AXIS.cross(d).normalized()
        ring = [p + tang * dt + d * dn + Z_AXIS * z_bot_fin for dt, dn in (
            (-0.045, -0.04), (0.045, -0.04), (0.045, 0.15), (-0.045, 0.15)
        )]
        sj.prism(bm_cedar, ring, Z_AXIS * (z_top_fin - z_bot_fin))
        for zb in (0.45, FLOOR_2_Z, FLOOR_3_Z, z_top_fin - 0.15):
            hst.add_beam(bm_frame, p - d * 0.14 + Z_AXIS * zb, p + d * 0.04 + Z_AXIS * zb, 0.018, 0.018)
        rear_fins += 1
    print(f'  Rear tower cedar louvers mounted: {rear_fins}', flush=True)

    for bm in (bm_frame, bm_teal, bm_cedar, bm_door, bm_led, bm_steel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Orient every single-sided architectural glass quad consistently OUTWARD (never flipped inward!)
    bm_glass.normal_update()
    for f in bm_glass.faces:
        c = f.calc_center_median()
        if c.x > 3.0 and c.y < -1.0:
            out_dir = Vector((c.x - TOWER_C.x, c.y - TOWER_C.y, 0.0))
        elif c.y > 3.0:
            out_dir = Vector((c.x + 2.5, c.y - 1.5, 0.0))  # rear window outward (+Y)
        else:
            out_dir = Vector((0.0, -1.0, 0.0))             # front pavilion & clerestory outward (-Y)
        if f.normal.dot(out_dir) < 0:
            f.normal_flip()

    return [
        hst.link_mesh('teal_reveals', bm_teal, mats['teal'], smooth=True, sharp_deg=42.0, uv_scale=0.5),
        hst.link_mesh('glazing_frames', bm_frame, mats['frame'], smooth=False, uv_scale=1.0),
        hst.link_mesh('architectural_glass', bm_glass, mats['glass'], smooth=False, uv_scale=0.5),
        hst.link_mesh('cedar_louvers', bm_cedar, mats['cedar'], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh('entry_door_leaf', bm_door, mats['cedar'], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh('arch_led_coves', bm_led, mats['led'], smooth=False, uv_scale=1.0),
        hst.link_mesh('arch_steel_hardware', bm_steel, mats['steel'], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Curved Stone Entry Plinth, Arrival Sill, Bollards, & Buried Retaining Skirt
# ---------------------------------------------------------------------------
def build_plinth_and_foundation(shell_obj, meta_geom, mats):
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_plinth = bmesh.new()
    bm_tled = bmesh.new()
    bm_boll_m = bmesh.new()
    bm_boll_l = bmesh.new()
    bm_skirt = bmesh.new()

    # 1. Sweeping pale-stone front entry veranda & plinth (Z = FLOOR_1_Z = 0.280 m, 85 mm above recessed ceramic!)
    f_pts = meta_geom['front_pts']
    plinth_outer = [
        (-8.82, -1.94), (-8.02, -3.50), (-6.68, -4.96), (-4.90, -6.20),
        (-2.84, -7.24), (-0.66, -8.04), ( 1.42, -8.64), ( 3.42, -8.94),
        ( 4.46, -8.76), ( 4.20, -6.72), ( 3.65, -3.50),
    ]
    plinth_inner = [(float(p[0]), float(p[1])) for p in reversed(f_pts)]
    plinth_ring = [Vector((x, y, FLOOR_1_Z)) for x, y in (plinth_outer + plinth_inner)]
    sj.floors(bm_plinth, plinth_ring)
    plinth_top_v = [bm_plinth.verts.new(p) for p in plinth_ring]
    plinth_bot_v = [bm_plinth.verts.new(Vector((p.x, p.y, 0.14))) for p in plinth_ring]
    sj.connect(bm_plinth, plinth_top_v, plinth_bot_v, loop=True)

    # Wide curved arrival step/sill at Z = Z_ENTRY_SILL = 0.15 m receiving the city access path!
    sill_poly = [
        Vector((0.35, -9.20, 0.0)),
        Vector((1.45, -9.52, 0.0)),
        Vector((2.80, -9.58, 0.0)),
        Vector((4.15, -9.48, 0.0)),
        Vector((4.95, -9.12, 0.0)),
        Vector((4.60, -8.35, 0.0)),
        Vector((0.55, -7.90, 0.0)),
    ]
    sj.top_slab(bm_plinth, sill_poly, Z_ENTRY_SILL, -0.10, bevel=0.012)

    for i in range(len(plinth_outer) - 3):
        p0 = Vector((plinth_outer[i][0], plinth_outer[i][1], 0.15))
        p1 = Vector((plinth_outer[i + 1][0], plinth_outer[i + 1][1], 0.15))
        hst.add_beam(bm_tled, p0, p1, 0.018, 0.012)

    for bx, by in ((0.45, -9.25), (4.85, -9.15), (-4.20, -7.05)):
        for bm_t, rad, z1, z2 in (
            (bm_boll_m, 0.056, -0.10, 0.39),
            (bm_boll_l, 0.042, 0.385, 0.52),
            (bm_boll_m, 0.056, 0.518, 0.56),
            (bm_boll_m, 0.074, -0.02, 0.05),
        ):
            sj.prism(bm_t, [Vector((bx + rad * math.cos(a), by + rad * math.sin(a), z1))
                            for a in np.linspace(0, math.tau, 14, endpoint=False)], Z_AXIS * (z2 - z1))

    # 2. Buried hillside retaining skirt (foundation_plinth, Z = +0.18 down to SKIRT_BOTTOM_Z = -1.80 m)
    sk_top, sk_bot = [], []
    for k in range(84):
        a = math.tau * k / 84
        d = Vector((-math.cos(a), -math.sin(a), 0.0))
        origin = Vector((14.0 * math.cos(a), 14.0 * math.sin(a), 0.22))
        hit = bvh.ray_cast(origin, d, 22.0)[0]
        if hit is not None:
            p = hit + d * 0.24
            head_z = 0.08 if (p.y < -7.5 and 0.0 < p.x < 5.2) else 0.18
            sk_top.append(bm_skirt.verts.new((p.x, p.y, head_z)))
            sk_bot.append(bm_skirt.verts.new((p.x * 0.99, p.y * 0.99, SKIRT_BOTTOM_Z)))
    if len(sk_top) >= 8:
        for k in range(len(sk_top)):
            kn = (k + 1) % len(sk_top)
            bm_skirt.faces.new((sk_top[k], sk_top[kn], sk_bot[kn], sk_bot[k]))
        bm_skirt.faces.new(list(reversed(sk_bot)))

    for bm in (bm_plinth, bm_tled, bm_boll_m, bm_boll_l, bm_skirt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh('entry_steps_plinth', bm_plinth, mats['stone'], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh('terrace_lip_led', bm_tled, mats['led'], smooth=False, uv_scale=1.0),
        hst.link_mesh('garden_bollards_body', bm_boll_m, mats['frame'], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh('garden_bollards_led', bm_boll_l, mats['led'], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        hst.link_mesh('foundation_plinth', bm_skirt, mats['dark_stone'], smooth=True, sharp_deg=45.0, uv_scale=0.40),
    ]


# ---------------------------------------------------------------------------
# Stage 5: 3-Storey Interior Floors, Wood Feature Walls, Glowing LED Rings, & Spiral Staircase
# ---------------------------------------------------------------------------
def build_interior_millwork(shell_obj, meta_geom, mats):
    objs = []
    bm_gf = bmesh.new()
    bm_f2 = bmesh.new()
    bm_f3 = bmesh.new()
    bm_wood_wall = bmesh.new()
    bm_ceil_oak = bmesh.new()
    bm_ceil_led = bmesh.new()
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    bm_curt = bmesh.new()

    # 1. Continuous Ground Interior Warm Oak Floor (Z = FLOOR_1_OAK = 0.286 m, 91 mm above ceramic sub-base!)
    f_pts = meta_geom['front_pts']
    gf_poly = [(float(p[0]), float(p[1])) for p in f_pts]
    gf_poly.extend([(3.55, -3.55), (3.92, -4.55), (4.15, -5.60)])
    for ad in np.linspace(-138.0, 118.0, 32):
        p = TOWER_C + polar(ad) * TOWER_R_FLOOR
        gf_poly.append((p.x, p.y))
    gf_poly.extend([
        ( 2.80,  0.50), ( 2.75,  4.80), ( 2.40,  7.40), ( 1.20,  8.65),
        (-0.90,  8.75), (-3.20,  8.00), (-5.25,  6.75), (-6.95,  5.10),
        (-8.20,  3.25), (-8.85,  1.25), (-8.80, -0.75),
    ])
    sj.floors(bm_gf, [Vector((x, y, FLOOR_1_OAK)) for x, y in gf_poly])
    objs.append(hst.link_mesh('interior_ground_floor', bm_gf, mats['oak'], smooth=False, uv_scale=0.45))

    # 2. Tower Level 2 & Level 3 Circular Oak Floor Slabs with Exact 260-deg Open Stairwell Cutout
    #    (Seamless flush oak floor & soffit over the solid -145..-45 deg landing sector — zero floating pie-slice!)
    def stair_well_hole(z_val, r_out=STAIR_R_WELL - 0.02, r_in=STAIR_R_IN + 0.01, cw=True):
        pts = [STAIR_WELL + polar(a) * r_out + Z_AXIS * z_val for a in np.linspace(STAIR_END_DEG, STAIR_START_DEG, 36)]
        pts.extend(STAIR_WELL + polar(a) * r_in + Z_AXIS * z_val for a in np.linspace(STAIR_START_DEG, STAIR_END_DEG, 16))
        return list(reversed(pts)) if cw else pts

    def make_tower_floor_with_well(bm_target, z_top, z_bot, r_floor=TOWER_R_FLOOR, trim_porch=False):
        def ring_pt(k, z_val):
            p = TOWER_C + polar(k * 7.5) * r_floor + Z_AXIS * z_val
            if trim_porch and p.x < 3.72 and p.y < -3.45:
                p.x = 3.72
            return p

        outer_ring = [ring_pt(k, z_top) for k in range(48)]
        well_ring = stair_well_hole(z_top, cw=True)
        sj.floors(bm_target, outer_ring, well_ring)
        outer_bot = [ring_pt(-k, z_bot) for k in range(48)]
        well_bot = stair_well_hole(z_bot, cw=False)
        bm_tmp = bmesh.new()
        sj.floors(bm_tmp, outer_bot, well_bot)
        for f in bm_tmp.faces:
            f.normal_flip()
        vmap = {v.index: bm_ceil_oak.verts.new(v.co) for v in bm_tmp.verts}
        for f in bm_tmp.faces:
            try:
                bm_ceil_oak.faces.new([vmap[v.index] for v in f.verts])
            except ValueError:
                pass
        bm_tmp.free()

    make_tower_floor_with_well(bm_f2, FLOOR_2_Z, FLOOR_2_SOFFIT, r_floor=TOWER_R_FLOOR + 0.04, trim_porch=True)
    make_tower_floor_with_well(bm_f3, FLOOR_3_Z + 0.004, FLOOR_3_SOFFIT, r_floor=TOWER_R_FLOOR + 0.04, trim_porch=False)
    objs.append(hst.link_mesh('interior_tower_floor_2', bm_f2, mats['oak'], smooth=False, uv_scale=0.45))
    objs.append(hst.link_mesh('interior_tower_floor_3', bm_f3, mats['oak'], smooth=False, uv_scale=0.45))

    # 3. Warm Oak Interior Feature Walls + Illuminated Architectural Built-In Shelving Niches
    #    Frames BOTH the east pavilion wall AND the rear-right wall beside the panoramic rear window
    #    so the interior seen through the front glass glows with rich golden timber depth (shell_tall-clean.png)!
    wx = 2.38
    res = bmesh.ops.create_cube(bm_wood_wall, size=1.0)
    bmesh.ops.transform(bm_wood_wall,
                        matrix=Matrix.Translation((wx, 2.35, 0.5 * (FLOOR_1_OAK + CEIL_PAV_Z - 0.04)))
                        @ Matrix.Diagonal((0.12, 8.30, CEIL_PAV_Z - 0.04 - FLOOR_1_OAK, 1.0)), verts=res['verts'])
    for sy0, sy1 in ((-1.15, 1.45), (2.25, 4.85)):
        rb = bmesh.ops.create_cube(bm_wood_wall, size=1.0)
        bmesh.ops.transform(bm_wood_wall,
                            matrix=Matrix.Translation((wx - 0.22, 0.5 * (sy0 + sy1), FLOOR_1_OAK + 0.30))
                            @ Matrix.Diagonal((0.38, sy1 - sy0, 0.60, 1.0)), verts=rb['verts'])
        for sz in (0.94, 1.40, 1.86, 2.32):
            rs = bmesh.ops.create_cube(bm_wood_wall, size=1.0)
            bmesh.ops.transform(bm_wood_wall,
                                matrix=Matrix.Translation((wx - 0.19, 0.5 * (sy0 + sy1), sz))
                                @ Matrix.Diagonal((0.34, sy1 - sy0, 0.036, 1.0)), verts=rs['verts'])
            hst.add_beam(bm_ceil_led, (wx - 0.10, sy0 + 0.08, sz - 0.022),
                         (wx - 0.10, sy1 - 0.08, sz - 0.022), 0.009, 0.005)
        for sy_cheek in (sy0, sy1):
            rc = bmesh.ops.create_cube(bm_wood_wall, size=1.0)
            bmesh.ops.transform(bm_wood_wall,
                                matrix=Matrix.Translation((wx - 0.19, sy_cheek, 1.63))
                                @ Matrix.Diagonal((0.36, 0.045, 1.48, 1.0)), verts=rc['verts'])

    # Warm oak feature paneling + illuminated display alcove along the rear-right wall (X = 0.55..2.35, Y = 6.35)
    # framing the right side of the rounded rear panoramic window!
    wy_rear = 6.38
    res_rw = bmesh.ops.create_cube(bm_wood_wall, size=1.0)
    bmesh.ops.transform(bm_wood_wall,
                        matrix=Matrix.Translation((1.42, wy_rear, 0.5 * (FLOOR_1_OAK + CEIL_PAV_Z - 0.04)))
                        @ Matrix.Diagonal((1.92, 0.12, CEIL_PAV_Z - 0.04 - FLOOR_1_OAK, 1.0)), verts=res_rw['verts'])
    for sz in (0.94, 1.40, 1.86, 2.32):
        rs = bmesh.ops.create_cube(bm_wood_wall, size=1.0)
        bmesh.ops.transform(bm_wood_wall,
                            matrix=Matrix.Translation((1.38, wy_rear - 0.18, sz))
                            @ Matrix.Diagonal((1.62, 0.32, 0.036, 1.0)), verts=rs['verts'])
        hst.add_beam(bm_ceil_led, (0.65, wy_rear - 0.10, sz - 0.022),
                     (2.10, wy_rear - 0.10, sz - 0.022), 0.009, 0.005)
    # Warm curved oak soffit band & sill apron framing the rounded rear panoramic window from inside!
    r_pts = meta_geom['rear_pts']
    r_zlo = meta_geom['rear_zlo']
    r_zhi = meta_geom['rear_zhi']
    for z_arr, dz_off in ((r_zlo, -0.05), (r_zhi, 0.05)):
        trim_secs = []
        for i in range(len(r_pts)):
            p = Vector((r_pts[i][0], r_pts[i][1], float(z_arr[i]) + dz_off))
            p_prev = r_pts[max(0, i - 1)]
            p_next = r_pts[min(len(r_pts) - 1, i + 1)]
            tang = Vector((p_next[0] - p_prev[0], p_next[1] - p_prev[1], 0.0)).normalized()
            in_n = Vector((tang.y, -tang.x, 0.0)).normalized()
            trim_secs.append([p + in_n * dn + Z_AXIS * dz for dn, dz in (
                (0.24, -0.045), (0.38, -0.045), (0.38, 0.045), (0.24, 0.045)
            )])
        sj.sweep(bm_wood_wall, trim_secs)

    # Curved warm oak interior lining walls strictly BEHIND solid tower spine & cedar louvers!
    def add_tower_wood_lining(ang0_deg, ang1_deg, z0, z1, r_lin=TOWER_R_FLOOR - 0.14, thick=0.06):
        angs = np.linspace(ang0_deg, ang1_deg, 28)
        secs = []
        for ad in angs:
            d = polar(ad)
            p_in = TOWER_C + d * (r_lin - thick)
            p_out = TOWER_C + d * r_lin
            secs.append([
                Vector((p_in.x, p_in.y, z0)),
                Vector((p_out.x, p_out.y, z0)),
                Vector((p_out.x, p_out.y, z1)),
                Vector((p_in.x, p_in.y, z1)),
            ])
        sj.sweep(bm_wood_wall, secs)

    add_tower_wood_lining(17.0, 108.0, FLOOR_1_OAK, FLOOR_2_SOFFIT)
    add_tower_wood_lining(17.0, 208.0, FLOOR_2_Z, FLOOR_3_SOFFIT)
    add_tower_wood_lining(27.0, 208.0, FLOOR_3_Z, CEIL_3_Z)

    # Built-in curved library shelves inside Tower L1 & L2 with warm indirect LED strips!
    for z_levels, ang_start, ang_end in [
        ((0.92, 1.38, 1.84, 2.28), 32.0, 80.0),
        ((3.42, 3.86, 4.30, 4.72), 30.0, 82.0),
    ]:
        for sz in z_levels:
            sh_secs = []
            for ad in np.linspace(ang_start, ang_end, 14):
                d = polar(ad)
                p0 = TOWER_C + d * (TOWER_R_FLOOR - 0.48)
                p1 = TOWER_C + d * (TOWER_R_FLOOR - 0.18)
                sh_secs.append([Vector((p0.x, p0.y, sz - 0.016)), Vector((p1.x, p1.y, sz - 0.016)),
                                Vector((p1.x, p1.y, sz + 0.016)), Vector((p0.x, p0.y, sz + 0.016))])
            sj.sweep(bm_wood_wall, sh_secs)

    # 4. Signature Glowing Oval & Circular Recessed Warm LED Ceiling Light Rings!
    #    Tower L1 & L2 rings centered at (7.02, -5.88) R=1.02/1.08 m -> 100% CLEAR of stairwell void!
    def add_ceiling_led_halo(cx, cy, z_ceil, rx, ry, band_w=0.09, segs=48, with_medallion=True):
        if with_medallion:
            ring_m = [bm_ceil_oak.verts.new((cx + (rx + 0.42) * math.cos(math.tau * k / segs),
                                             cy + (ry + 0.42) * math.sin(math.tau * k / segs), z_ceil))
                      for k in range(segs)]
            f_m = bm_ceil_oak.faces.new(list(reversed(ring_m)))
            f_m.normal_update()
            if f_m.normal.z > 0:
                f_m.normal_flip()
        ri = [bm_ceil_led.verts.new((cx + (rx - band_w * 0.5) * math.cos(math.tau * k / segs),
                                     cy + (ry - band_w * 0.5) * math.sin(math.tau * k / segs), z_ceil - 0.018))
              for k in range(segs)]
        ro = [bm_ceil_led.verts.new((cx + (rx + band_w * 0.5) * math.cos(math.tau * k / segs),
                                     cy + (ry + band_w * 0.5) * math.sin(math.tau * k / segs), z_ceil - 0.018))
              for k in range(segs)]
        for k in range(segs):
            kn = (k + 1) % segs
            f = bm_ceil_led.faces.new((ri[k], ri[kn], ro[kn], ro[k]))
            f.normal_update()
            if f.normal.z > 0:
                f.normal_flip()

    # Ground Pavilion double-loop oval LED halo
    add_ceiling_led_halo(-2.60, 0.25, CEIL_PAV_Z - 0.04, rx=3.10, ry=1.95, band_w=0.09, with_medallion=True)
    add_ceiling_led_halo(-2.60, 0.25, CEIL_PAV_Z - 0.04, rx=1.75, ry=1.05, band_w=0.075, with_medallion=False)
    # Tower Level 1 circular glowing LED ring (>= 0.50 m clean oak margin clear of steel stair collar!)
    add_ceiling_led_halo(6.95, -6.30, FLOOR_2_SOFFIT - 0.015, rx=0.84, ry=0.84, band_w=0.078, with_medallion=False)
    # Tower Level 2 circular glowing LED ring (>= 0.45 m clean oak margin clear of L3 stairwell!)
    add_ceiling_led_halo(6.92, -6.28, FLOOR_3_SOFFIT - 0.015, rx=0.90, ry=0.90, band_w=0.082, with_medallion=False)
    # Tower Level 3 grand panoramic circular glowing LED ring (solid crown ceiling!)
    add_ceiling_led_halo(TOWER_C.x + 0.12, TOWER_C.y - 0.12, CEIL_3_Z - 0.015,
                         rx=1.68, ry=1.68, band_w=0.105, with_medallion=True)

    # 5. Sculptural 3-Storey Double-Flight Helical Oak/Steel/Glass Staircase
    def tread_at(flight, idx):
        n_r = STAIR_RISERS_1 if flight == 1 else STAIR_RISERS_2
        z0 = FLOOR_1_OAK if flight == 1 else FLOOR_2_Z
        z1 = FLOOR_2_Z if flight == 1 else FLOOR_3_Z
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * (idx / n_r)
        z = z0 + (z1 - z0) * (idx / n_r)
        return a, z

    sj.prism(bm_st_steel,
             [STAIR_WELL + polar(i * 18) * STAIR_R_IN + Z_AXIS * (FLOOR_1_Z - 0.02) for i in range(20)],
             Z_AXIS * (FLOOR_3_Z + 1.05 - FLOOR_1_Z))

    hand_sec = [(0.030 * math.cos(i * math.tau / 8), 0.026 * math.sin(i * math.tau / 8)) for i in range(8)]
    shoe_sec = [(-0.018, -0.024), (0.018, -0.024), (0.018, 0.024), (-0.018, 0.024)]
    stringer_sec = [(-0.052, -0.052), (0.052, -0.052), (0.052, 0.052), (-0.052, 0.052)]

    for flight in (1, 2):
        n_r = STAIR_RISERS_1 if flight == 1 else STAIR_RISERS_2
        z_top_fl = FLOOR_2_Z if flight == 1 else FLOOR_3_Z
        for j in range(n_r):
            a0, _ = tread_at(flight, j)
            a1, zt = tread_at(flight, j + 1)
            fp = [STAIR_WELL + polar(t) * STAIR_R_OUT for t in np.linspace(a1 - 0.6, a0 + 0.6, 4)]
            fp.extend((STAIR_WELL + polar(a0 + 0.6) * STAIR_R_IN, STAIR_WELL + polar(a1 - 0.6) * STAIR_R_IN))
            sj.top_slab(bm_st_oak, fp, zt, zt - 0.052, 0.007)
            ctr = STAIR_WELL + polar(0.5 * (a0 + a1)) * 0.68
            sj.prism(bm_st_steel, [ctr + polar(t) * 0.042 + Z_AXIS * (zt - 0.155) for t in range(0, 360, 45)],
                     Z_AXIS * 0.105)

        def helix(bm_t, r_h, z_off, sec):
            sj.sweep(bm_t, [[STAIR_WELL + polar(a) * (r_h + dx) + Z_AXIS * (h + z_off + dz) for dx, dz in sec]
                            for a, h in (tread_at(flight, k * 0.5) for k in range(2 * n_r + 1))])

        helix(bm_st_steel, 0.68, -0.070, stringer_sec)
        helix(bm_st_oak, STAIR_R_OUT, 0.98, hand_sec)
        helix(bm_st_oak, STAIR_R_IN + 0.02, 0.98, hand_sec)
        helix(bm_st_steel, STAIR_R_OUT, 0.042, shoe_sec)
        g_cols = [[STAIR_WELL + polar(a) * (STAIR_R_OUT + 0.004) + Z_AXIS * (h + dz) for dz in (0.01, 0.97)]
                  for a, h in (tread_at(flight, k * 0.5) for k in range(2 * n_r + 1))]
        sj.sweep(bm_st_glass, g_cols, closed=False)

    for z_fl, z_sof in ((FLOOR_2_Z, FLOOR_2_SOFFIT), (FLOOR_3_Z, FLOOR_3_SOFFIT)):
        guard_angs = np.linspace(STAIR_END_DEG, STAIR_START_DEG, 44)
        rim = [STAIR_WELL + polar(a) * (STAIR_R_WELL + 0.01) + Z_AXIS * z_fl for a in guard_angs]
        sj.sweep(bm_st_glass, [[p, p + Z_AXIS * 0.98] for p in rim], closed=False)
        for bm_t, h_off, shape in ((bm_st_oak, 0.99, hand_sec), (bm_st_steel, 0.022, shoe_sec)):
            sj.sweep(bm_t, [[p + polar(a) * dx + Z_AXIS * (h_off + dz) for dx, dz in shape]
                            for p, a in zip(rim, guard_angs)])
        # Brushed steel fascia framing ONLY the open 260-deg stairwell cutout + its two radial return edges!
        sj.sweep(bm_st_steel, [[STAIR_WELL + polar(a) * r + Z_AXIS * h for r, h in (
            (STAIR_R_WELL - 0.03, z_fl - 0.005), (STAIR_R_WELL + 0.04, z_fl - 0.005),
            (STAIR_R_WELL + 0.04, z_sof), (STAIR_R_WELL - 0.03, z_sof)
        )] for a in guard_angs], loop=False, closed=True, cap=True)
        for edge_a in (STAIR_END_DEG, STAIR_START_DEG):
            d_e = polar(edge_a)
            t_e = Z_AXIS.cross(d_e).normalized()
            p0 = STAIR_WELL + d_e * STAIR_R_IN
            p1 = STAIR_WELL + d_e * (STAIR_R_WELL + 0.03)
            z_mid = 0.5 * (z_fl + z_sof)
            sj.sweep(bm_st_steel, [
                [p + t_e * dt + Z_AXIS * h for dt, h in (
                    (-0.028, z_fl - 0.005), (0.028, z_fl - 0.005), (0.028, z_sof), (-0.028, z_sof)
                )] for p in (p0, p1)
            ], loop=False, closed=True, cap=True)

    # Orient single-sided curved glass faces consistently radially outward from STAIR_WELL!
    bm_st_glass.normal_update()
    for f in bm_st_glass.faces:
        c = f.calc_center_median()
        out_r = Vector((c.x - STAIR_WELL.x, c.y - STAIR_WELL.y, 0.0))
        if f.normal.dot(out_r) < 0:
            f.normal_flip()

    # 6. Full-height soft wave-fold sheer linen curtains neatly tucked beside the fixed jamb mullions!
    bay_xy = meta_geom['bay_xy']
    bay_zhi = meta_geom['bay_zhi']
    for bay_k, shift_u, yaw_d, w_c in [
        (1, 0.24, -44.0, 0.56),   # Left oval mullion jamb
        (8, -0.26,  18.0, 0.52),  # Mullion immediately left of open sliding entry bay!
    ]:
        px, py = bay_xy[bay_k]
        zt = float(bay_zhi[bay_k]) - 0.02
        c_rot = Matrix.Rotation(math.radians(yaw_d), 4, 'Z')
        base_p = Vector((px, py, 0.0)) + c_rot @ Vector((shift_u, 0.14, 0.0))
        nu, nz = 18, 10
        cgrid = []
        for iz in range(nz):
            fz = iz / (nz - 1)
            zv = (FLOOR_1_OAK + 0.015) + fz * (zt - (FLOOR_1_OAK + 0.015))
            row = []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = (fu - 0.5) * w_c
                ly = 0.055 * math.sin(fu * math.tau * 3.5) * (0.65 + 0.35 * (1.0 - fz))
                row.append(bm_curt.verts.new(Vector((base_p.x, base_p.y, zv)) + c_rot @ Vector((lx, ly, 0.0))))
            cgrid.append(row)
        for iz in range(nz - 1):
            for iu in range(nu - 1):
                bm_curt.faces.new((cgrid[iz][iu], cgrid[iz][iu + 1], cgrid[iz + 1][iu + 1], cgrid[iz + 1][iu]))

    for bm in (bm_wood_wall, bm_st_oak, bm_st_steel, bm_curt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        hst.link_mesh('interior_wood_walls', bm_wood_wall, mats['oak'], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh('ceiling_oak_soffits', bm_ceil_oak, mats['oak'], smooth=False, uv_scale=0.45),
        hst.link_mesh('ceiling_led_halos', bm_ceil_led, mats['led'], smooth=False, uv_scale=1.0),
        hst.link_mesh('staircase_oak', bm_st_oak, mats['oak'], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh('staircase_steel', bm_st_steel, mats['steel'], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh('staircase_glass', bm_st_glass, mats['glass'], smooth=True, sharp_deg=60.0, uv_scale=0.50),
        hst.link_mesh('interior_linen_curtains', bm_curt, mats['linen'], smooth=True, sharp_deg=65.0, uv_scale=1.20),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 6: Walkable 3-Storey Collision + walk_spec.json + Cycles UV1 GI Lightmap
# ---------------------------------------------------------------------------
def export_walkable_collision_and_spec(shell_obj, out_dir: Path):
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

    for name in ('entry_steps_plinth', 'interior_ground_floor', 'interior_tower_floor_2', 'interior_tower_floor_3'):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    def add_strip(rows):
        for (a, b), (c, d) in zip(rows, rows[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                walk_tris.append([[round(v, 3) for v in p] for p in tri])

    for flight, n_r, z0, z1 in (
        (1, STAIR_RISERS_1, FLOOR_1_OAK, FLOOR_2_Z),
        (2, STAIR_RISERS_2, FLOOR_2_Z, FLOOR_3_Z),
    ):
        rows = []
        for k in range(2 * n_r + 1):
            t = (k * 0.5) / n_r
            a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
            z = z0 + (z1 - z0) * t
            rows.append([STAIR_WELL + polar(a) * r + Z_AXIS * z for r in (STAIR_R_IN + 0.03, STAIR_R_OUT + 0.02)])
        add_strip(rows)
        fan_rows = [[STAIR_WELL + polar(a) * r + Z_AXIS * z1 for r in (STAIR_R_IN + 0.02, STAIR_R_WELL + 0.04)]
                    for a in np.linspace(-145.0, STAIR_END_DEG, 12)]
        add_strip(fan_rows)

    for name in ('architectural_glass', 'entry_door_leaf', 'staircase_glass', 'interior_wood_walls', 'cedar_louvers'):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45)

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
    print(f'COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris', flush=True)

    r_walk = 0.66
    pts = [
        [2.80, -9.40, Z_ENTRY_SILL],
        [2.40, -8.50, FLOOR_1_Z],
        [1.55, -6.50, FLOOR_1_Z],
        [1.38, -4.75, FLOOR_1_Z],
        [1.38, -3.55, FLOOR_1_OAK],
        [1.45, -2.75, FLOOR_1_OAK],
        [2.65, -2.75, FLOOR_1_OAK],
        [4.20, -2.95, FLOOR_1_OAK],
        [4.50, -4.15, FLOOR_1_OAK],
        [5.12, -5.08, FLOOR_1_OAK],
        [5.72, -4.64, FLOOR_1_OAK],
    ]
    for k in range(36):
        t = k / 35.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_1_OAK + (FLOOR_2_Z - FLOOR_1_OAK) * t
        p = STAIR_WELL + polar(a) * r_walk
        pts.append([round(p.x, 3), round(p.y, 3), round(z, 3)])
    # Smooth L2 landing transition staying right in the center of the open -145..-45 deg sector (>= 0.48 m clear of guards!)
    for a_deg, r_l in ((-68.0, 0.72), (-85.0, 0.82), (-105.0, 0.82), (-122.0, 0.72)):
        p = STAIR_WELL + polar(a_deg) * r_l
        pts.append([round(p.x, 3), round(p.y, 3), round(FLOOR_2_Z, 3)])
    for k in range(36):
        t = k / 35.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_2_Z + (FLOOR_3_Z - FLOOR_2_Z) * t
        p = STAIR_WELL + polar(a) * r_walk
        pts.append([round(p.x, 3), round(p.y, 3), round(z, 3)])
    for a_deg, r_l in ((-72.0, 0.82), (-85.0, 1.55)):
        p = STAIR_WELL + polar(a_deg) * r_l
        pts.append([round(p.x, 3), round(p.y, 3), round(FLOOR_3_Z, 3)])
    pts.append([6.45, -5.90, FLOOR_3_Z])
    walk_spec = {
        'id': 'shell_tall',
        'routes': [{'name': 'ground_to_tower_l3', 'points': pts}],
        'barriers': [
            {'name': 'closed_pavilion_glass', 'from': [-3.0, -6.2, FLOOR_1_Z], 'to': [-3.0, -3.5, FLOOR_1_Z]},
            {'name': 'closed_entry_door', 'from': [2.58, -4.8, FLOOR_1_Z], 'to': [2.58, -2.5, FLOOR_1_Z]},
            {'name': 'closed_entry_cheek', 'from': [3.40, -5.4, FLOOR_1_Z], 'to': [4.80, -5.4, FLOOR_1_Z]},
            {'name': 'closed_tower_l3_glass', 'from': [6.46, -6.8, FLOOR_3_Z], 'to': [6.46, -9.5, FLOOR_3_Z]},
            {'name': 'stairwell_l3_guard', 'from': [7.80, -3.72, FLOOR_3_Z], 'to': [6.20, -3.72, FLOOR_3_Z]},
        ],
    }
    (out_dir / 'walk_spec.json').write_text(json.dumps(walk_spec, indent=2) + '\n', encoding='utf8')
    return col_path


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=160):
    """Pack overlap-free 1024x1024 UV1 + bake Cycles OPTIX GI (holding shared .gpu.lock!)."""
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

    bpy.ops.object.select_all(action='DESELECT')
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers['UVLightmap']
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.uv.smart_project(angle_limit=math.radians(42.0), margin_method='FRACTION',
                             island_margin=0.0005, area_weight=0.5, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode='OBJECT')

    from furnished_contacts import receivers, mesh_arrays

    def split_conflicting_polys(obj, grid_size):
        mesh = obj.data
        layer = mesh.uv_layers.get('UVLightmap')
        p, faces = mesh_arrays(obj)
        uv = np.empty((len(mesh.loops), 2), 'f4')
        layer.data.foreach_get('uv', uv.ravel())
        uv[:, 1] = 1.0 - uv[:, 1]
        uv = uv * grid_size - 0.5
        loops = np.empty_like(faces)
        mesh.loop_triangles.foreach_get('loops', loops.ravel())
        poly_idx = np.empty(len(mesh.loop_triangles), 'i4')
        mesh.loop_triangles.foreach_get('polygon_index', poly_idx)
        tri_uv = uv[loops]
        first = np.maximum(0, np.ceil(tri_uv.min(axis=1)).astype(int))
        last = np.minimum(grid_size - 1, np.floor(tri_uv.max(axis=1)).astype(int))
        xyz = np.zeros((grid_size, grid_size, 3), 'f4')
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

    for shape, margin in [('CONCAVE', 0.0022), ('CONCAVE', 0.0026),
                          ('CONVEX', 0.0024), ('AABB', 0.0026), ('AABB', 0.0034)]:
        bpy.ops.object.select_all(action='DESELECT')
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers['UVLightmap']
        bpy.context.view_layer.objects.active = bake_objs[0]
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.select_all(action='SELECT')
        bpy.ops.uv.average_islands_scale()
        bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION',
                                margin=margin, shape_method=shape)
        bpy.ops.object.mode_set(mode='OBJECT')
        conflicts = receivers(bake_objs, size)[3]
        print('UV1 packing', shape, margin, 'overlapping texels', conflicts, flush=True)
        if not conflicts:
            break
        fixed_any = sum(split_conflicting_polys(o, size) for o in bake_objs)
        if fixed_any:
            print(f'  Detached {fixed_any} self-overlapping UV1 polygons -> repacking...', flush=True)
            bpy.ops.object.select_all(action='DESELECT')
            for o in bake_objs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = bake_objs[0]
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.select_all(action='SELECT')
            bpy.ops.uv.average_islands_scale()
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION',
                                    margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode='OBJECT')
            conflicts = receivers(bake_objs, size)[3]
            print('UV1 repacked', shape, margin, 'overlapping texels', conflicts, flush=True)
            if not conflicts:
                break
    else:
        raise ValueError('UV1 charts still overlap on the 1024x1024 lighting grid')
    bpy.context.scene['lighting_pack'] = f'{shape} {margin}'

    with gpu_lock('shell-tall-bake'):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=56.0)
        g_mat = bpy.data.materials.new('_BakeGround')
        g_mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.95
        ground = hst.link_mesh('_BakeGround', bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ('architectural_glass', 'staircase_glass'):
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
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask,
                                    sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask,
                                     sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print('BAKE 3/3: Cycles Warm Interior + 3-Storey LED Rings GI...', flush=True)
        bg_w.inputs['Strength'].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs['Emission Strength'].default_value = val * 1.65

        bake_lights = []
        for lname, loc, energy, radius in [
            ('_BL_PavSofa', (-4.90, 0.20, 2.85), 450, 0.90),
            ('_BL_PavDining', (-2.15, -1.25, 2.85), 450, 0.85),
            ('_BL_PavRear', (-1.20, 3.80, 2.85), 350, 0.70),
            ('_BL_PavEast', (1.20, 1.20, 2.75), 300, 0.55),
            ('_BL_Entry', (2.55, -4.40, 2.72), 240, 0.45),
            ('_BL_TowerL1', (6.85, -5.65, 2.38), 340, 0.65),
            ('_BL_TowerL2', (6.85, -5.55, 4.78), 440, 0.70),
            ('_BL_TowerL3', (6.65, -5.35, 7.72), 480, 0.75),
            ('_BL_Saddle', (2.10, -4.60, 5.40), 150, 0.50),
        ]:
            ld = bpy.data.lights.new(lname, 'POINT')
            ld.energy = energy
            ld.color = (1.0, 0.74, 0.44)
            ld.shadow_soft_size = radius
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
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask,
                                      sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.05)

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
    print(f'BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})', flush=True)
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
    # Warm cream-ivory linen tint updated on BOTH city metadata AND Blender shader graph!
    warm_linen = (0.95, 0.90, 0.82)
    mats['linen']['city_tint'] = list(warm_linen)
    mats['linen'].diffuse_color = (*warm_linen, 1.0)
    for node in mats['linen'].node_tree.nodes:
        if node.type == 'MIX' and node.data_type == 'RGBA':
            if node.blend_type == 'MULTIPLY':
                node.inputs['B'].default_value = (*warm_linen, 1.0)
            elif node.blend_type == 'MIX':
                node.inputs['A'].default_value = (*warm_linen, 1.0)
    shell, meta_geom = build_tripo_hollow_shell(a.tripo, mats)
    pv_objs, laminate = build_pv_laminates(shell, mats)
    ext_objs = build_exterior_glazing_door_and_louvers(shell, meta_geom, mats)
    plinth_objs = build_plinth_and_foundation(shell, meta_geom, mats)
    int_objs = build_interior_millwork(shell, meta_geom, mats)

    # Keep Tripo_Carved_Shell first and solar_pv_arrays immediately followed by solar_pv_frames!
    all_objs = [shell, *pv_objs, *ext_objs, *plinth_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o['asset_id'] = 'shell_tall'
        print(f'  PART {o.name:28s}: {t:6d} tris', flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f'TRIPO-ARCH shell_tall: {len(all_objs)} parts, {total_tris} tris, bounds={np.round(lo,2).tolist()}..{np.round(hi,2).tolist()}', flush=True)
    if total_tris >= 60000:
        raise ValueError(f'Fitted architecture exceeds the <60,000 LOD0 budget ({total_tris})')

    col_path = export_walkable_collision_and_spec(shell, a.out)
    lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples) if a.bake else None

    bpy.ops.wm.save_as_mainfile(filepath=str(a.out / 'master.blend'))
    bpy.ops.object.select_all(action='DESELECT')
    for o in all_objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(a.out / 'master.glb'), export_format='GLB', use_selection=True,
        export_extras=True, export_tangents=False, export_yup=True, export_cameras=False,
        export_lights=False, export_image_format='NONE')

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
        'id': 'shell_tall',
        'kind': 'house',
        'floors': 3,
        'backend': 'Tripo H3.1 HD OpenVDB hollow shell + CAD 3-storey panoramic millwork + CC0 instanced prop bank',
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
        'props': None,
        'props_sha256': None,
        'scans_dir': str(a.scans),
        'material_profiles': mat_profiles,
        'master_sha256': hst.sha256_file(a.out / 'master.glb'),
        'roof_laminate': laminate,
        'shell_finish': meta_geom['finish'],
        'bake_samples': a.bake_samples if a.bake else None,
        'lightmap_packing': bpy.context.scene.get('lighting_pack'),
        'tools': {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            'hero_shell_tripo.py': hst.sha256_file(Path(hst.__file__)),
            'shell_finish.py': hst.sha256_file(Path(shell_finish.__file__)),
            'shell_joinery.py': hst.sha256_file(Path(sj.__file__)),
            'surface_contacts.py': hst.sha256_file(Path(surface_contacts.__file__)),
            'roof_laminate.py': hst.sha256_file(Path(roof_laminate.__file__)),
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
