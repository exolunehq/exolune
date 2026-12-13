"""AAA Tripo-guided architectural shell & CAD millwork generator for `shell_courtyard`
("Courtyard Habitat", 2-storey symmetric 4-lobe organic courtyard home, 19.72 x 16.50 x 8.30 m).

Architecture Layer (Layer 1 of 3):
  - Normalizes the 1.89M-tri Tripo H3.1 HD sculpture (`yaw=-90 deg`, XY 1:1 with delivery-04
    `19.72 x 16.50 m` so all 41 city pads & access lines stay exact, `HEIGHT_M = 8.30 m`
    for comfortable 1:1 human scale `Walker::Eye = 1.68 m` with >= 2.75 m ceilings everywhere).
  - Carves a spotless Class-A hollow monolithic white ceramic shell (`Tripo_Carved_Shell`) via
    Blender 5.2 OpenVDB SDF with open central elliptical courtyard & glowing sky oculus, two
    sweeping L1 living/dining wings, rear courtyard gallery pavilion, two massive L2 suite
    domes, L2 front panoramic balcony, L2 rear sheltered sky-court terrace, and faired smooth
    normals (`shell_finish`).
  - Fits coupled 4-dome photovoltaic laminates (`solar_pv_arrays` + `solar_pv_frames`) via
    immutable `roof_laminate.py`, verified across all 5 LOD levels with 0 roof breakthrough.
  - Builds CAD-precision architectural millwork matching `shell_courtyard-clean.png`:
    travertine 3-step front arrival cascade (Step 0 = 0.155 m proud of PATH_LIFT=0.15 m),
    buried hillside stone retaining plinth (`Z = -1.80 m`), luminous circular foyer floor LED
    ring, central raised stone botanical garden planter bed, warm oak L1 & L2 floors, dark-teal
    elliptical reveals, planar-per-bay bronze-framed `arch_glass` glazing, 4 cheeks of scribed
    vertical warm cedar brise-soleil louvers, 4 interactive `CITYDOR1` doors (`main_entry`,
    `courtyard_south_slide`, `l2_front_terrace_slide`, `l2_rear_terrace_slide`), open-riser
    helical oak/steel/glass staircase (20 risers @ 0.1655 m), built-in 1:1 kitchen island &
    backlit oak bookcases, frameless glass terrace & oculus balustrades, and glowing recessed
    LED ceiling cove rings.
  - Exports walkable `collision.json`, `walk_spec.json`, `doors.json`, `doors/*.glb`,
    0-conflict UV1 Cycles lightmap (`lightmap.png`), `master.blend`, `master.glb`, `source.json`.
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
    import review_batch_native
    _GPU_LOCK_FN = review_batch_native.gpu_lock
except Exception:
    _GPU_LOCK_FN = None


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
def gpu_lock(lock_path: Path = None, owner: str = "c1-courtyard", poll_s: float = 3.0):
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

RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/shell_courtyard/tripo-out/shell-courtyard-67c7de6c/model.glb"
)
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact 1:1 human-scale datums (XY = legacy 19.72 x 16.50 m so all 41 pads match; Z = 8.30 m)
BASE_LEGACY_H = 7.798
HEIGHT_M = 8.300
SCALE_Z = HEIGHT_M / BASE_LEGACY_H  # 1.064375

SKIRT_BOTTOM_Z = -1.800
COURTYARD_Z = 0.320          # Travertine front foyer & open-sky courtyard terrace
FLOOR_L1_Z = 0.340           # Warm oak L1 interior floor (20 mm flush transition)
CEIL_L1_Z = 3.240            # 2.90 m L1 clear floor-to-ceiling height!
DECK_L2_Z = 3.620            # L2 front balcony, oculus gallery & rear sky-court deck
FLOOR_L2_Z = 3.650           # Warm oak L2 interior floor (30 mm flush transition)
CEIL_L2_Z = 6.500            # 2.85 m L2 clear height inside twin L2 side domes!
CEIL_L2_BRIDGE_Z = 6.440     # 2.79 m L2 clear height under central oculus bridge (>= 2.75 m!)
SHELL_SUBBASE_Z = 0.220      # Raw ceramic sub-floor sits 100 mm below travertine/oak (zero z-fighting!)

SHELL_WALL_M = 0.310
SDF_VOXEL_M = 0.044
SHELL_TRI_TARGET = 35000

# Front arrival 3-step curved cascade (each riser <= 0.055 m; Step 0 = 0.155 m proud of PATH_LIFT=0.15 m!)
STEP_LEVELS = (0.155, 0.210, 0.265, COURTYARD_Z)
PRIMARY_ENTRY_XY = (0.0, -7.212)

# Central open-sky elliptical courtyard & L2 oculus center
COURT_CX = 0.00
COURT_CY = -1.25
COURT_RX = 2.28              # Glazed courtyard ellipse semi-axes (4.56 m wide x 4.56 m deep)
COURT_RY = 2.28
OCULUS_R_IN = 2.15           # Open sky oculus radius in L2 central roof bridge
PLANTER_RX = 1.24            # Raised central planted botanical island inside courtyard
PLANTER_RY = 1.28
PLANTER_Z_TOP = COURTYARD_Z + 0.26

# Interior open-riser helical oak/steel/glass staircase (L1 -> L2, 20 risers @ 0.1655 m <= 0.19 m!)
STAIR_WELL = Vector((-4.35, 1.05, 0.0))
STAIR_RADIUS = 1.18
STAIR_RISERS = 20
STAIR_START_DEG = 260.0      # Bottom entry facing South (-Y) from L1 left living wing
STAIR_END_DEG = -10.0        # Top landing facing East (+X) into L2 central gallery & suites

# True 1:1 human-scale ergonomic constants
DOOR_HEIGHT_M = 2.32
DOOR_HANDLE_H = 1.05
BALUSTRADE_H = 1.05
STAIR_GUARD_H = 1.02
KITCHEN_COUNTER_H = 0.910

# Shared built-in kitchen island & backlit oak bookcase specs (imported by assemble_shell_courtyard.py)
KITCHEN_ISLAND_XY = (5.35, -0.55)
KITCHEN_ISLAND_YAW = -10.0

# (name, floor_z, cx, cy, yaw_deg, width, depth, height, shelves)
BOOKCASE_SPECS = [
    ("l1_lounge_rear",  FLOOR_L1_Z, -6.55, -2.55,  14.0, 2.00, 0.36, 2.55, 5),
    ("l1_kitchen_rear", FLOOR_L1_Z,  6.20,  1.45, -28.0, 2.00, 0.36, 2.55, 5),
    ("l1_study_left",   FLOOR_L1_Z, -2.65,  5.55,  62.0, 1.80, 0.36, 2.52, 5),
    ("l1_study_right",  FLOOR_L1_Z,  2.65,  5.55, -62.0, 1.80, 0.36, 2.52, 5),
    ("l2_bridge_left",  FLOOR_L2_Z, -1.72,  2.92,   0.0, 1.32, 0.34, 2.48, 5),
    ("l2_bridge_right", FLOOR_L2_Z,  1.72,  2.92,   0.0, 1.32, 0.34, 2.48, 5),
    ("l2_suite_r_back", FLOOR_L2_Z,  6.40,  2.15, -18.0, 2.05, 0.36, 2.52, 5),
]


# ---------------------------------------------------------------------------
# Geometry & Material Helpers
# ---------------------------------------------------------------------------
def bmesh_to_obj(name: str, bm: bmesh.types.BMesh) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def ellipse_xy(cx: float, cy: float, rx: float, ry: float, n: int = 56, a0: float = 0.0, a1: float = math.tau):
    angs = np.linspace(a0, a1, n, endpoint=False)
    return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in angs]


def make_extruded_poly(name: str, pts_xy, z0: float, z1: float, top_fn=None):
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
    return bmesh_to_obj(name, bm)


def make_loft_solid(name: str, rings_xyz):
    bm = bmesh.new()
    strips = [[bm.verts.new(p) for p in ring] for ring in rings_xyz]
    for r0, r1 in zip(strips, strips[1:]):
        sj.connect(bm, r0, r1, loop=True)
    bm.faces.new(list(reversed(strips[0])))
    bm.faces.new(strips[-1])
    return bmesh_to_obj(name, bm)


def make_ring_solid(name: str, outer_xy, inner_xy, z0: float, z1: float):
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
    return bmesh_to_obj(name, bm)


def floor_with_holes(bm: bmesh.types.BMesh, perimeter, holes=(), skirt_depth: float = 0.14):
    loops = [perimeter, *holes]
    verts = [bm.verts.new(p) for path in loops for p in path]
    for tri in tessellate_polygon(loops):
        face = bm.faces.new([verts[i] for i in tri])
        face.normal_update()
        if face.normal.z < 0:
            face.normal_flip()
    offset = len(perimeter)
    for ring in holes:
        lip = verts[offset:offset + len(ring)]
        sj.connect(bm, lip, [bm.verts.new(p - Z_AXIS * skirt_depth) for p in ring], True)
        offset += len(ring)


def ray_z(bvh: BVHTree, x: float, y: float, z0: float, dz: float, dist: float = 6.0):
    hit = bvh.ray_cast(Vector((x, y, z0)), Vector((0.0, 0.0, dz)), dist)[0]
    return float(hit.z) if hit is not None else None


def build_courtyard_materials(scans: Path):
    mats = hst.build_materials(scans)
    mats["teal"] = hst.make_pbr_material(
        "teal", "teal", tint=(0.042, 0.165, 0.172), rough=0.42, metal=0.07,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.14, tex_mix=0.26)
    mats["patio_stone"] = hst.make_pbr_material(
        "patio_stone", "stone", tint=(0.84, 0.80, 0.74), rough=0.52, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.22, tex_mix=0.42)
    mats["planter_soil"] = hst.make_pbr_material(
        "planter_soil", "stone", tint=(0.24, 0.19, 0.14), rough=0.94, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.60, tex_mix=0.80)
    mats["cedar"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.88, 0.64, 0.38), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78)
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.86, 0.68, 0.46), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.26, tex_mix=0.65)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.86, 0.58), rough=0.20, metal=0.0,
        emission=(1.0, 0.68, 0.30), emission_strength=11.0)
    mats["linen"] = hst.make_pbr_material(
        "linen", "linen", tint=(0.88, 0.83, 0.75), rough=0.88, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.35, tex_mix=0.50)
    return mats


def fair_courtyard_skin(mesh):
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype="i4")
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype="i4")
    p = np.array([v.co[:] for v in mesh.vertices], dtype="f8")
    base = np.array([v.normal[:] for v in mesh.vertices], dtype="f8")
    repaired = shell_finish.fair_isolated_tips(p, base, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1.0e-6))
    mesh.vertices.foreach_set("co", repaired.astype("f4").ravel())
    mesh.update()
    current = np.array([v.normal[:] for v in mesh.vertices], dtype="f8")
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
# Stage 1: Import Tripo H3.1 Draft -> OpenVDB Monolithic 2-Storey Courtyard Shell
# ---------------------------------------------------------------------------
def import_normalized_courtyard_tripo(path: Path):
    bpy.ops.import_scene.gltf(filepath=str(path))
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = "Tripo_HD_Raw"
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for other in list(bpy.context.scene.objects):
        if other != obj:
            bpy.data.objects.remove(other, do_unlink=True)

    mesh = obj.data
    mesh.transform(Matrix.Rotation(math.radians(-90.0), 4, "Z"))
    pts = np.empty((len(mesh.vertices), 3), dtype="f4")
    mesh.vertices.foreach_get("co", pts.ravel())
    lo, hi = pts.min(0), pts.max(0)
    sc_xy = BASE_LEGACY_H / float(hi[2] - lo[2])
    sc_z = HEIGHT_M / float(hi[2] - lo[2])
    cx, cy = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1])
    mesh.transform(Matrix.Translation((-cx, -cy, -lo[2])))
    mesh.transform(Matrix.Diagonal((sc_xy, sc_xy, sc_z, 1.0)))
    mesh.update()
    mesh.vertices.foreach_get("co", pts.ravel())
    print(
        f"Normalized Tripo shell_courtyard: sc_xy={sc_xy:.4f}, sc_z={sc_z:.4f}, "
        f"bounds={np.round(pts.min(0), 3).tolist()}..{np.round(pts.max(0), 3).tolist()}",
        flush=True,
    )
    return obj


def build_oval_portal_cutter(name: str, cx: float, y0: float, y1: float, rx: float, z_lo: float, z_hi: float, p_exp=0.55):
    """Smooth super-elliptical arch portal extruded along Y from y0 to y1."""
    n = 56
    zc = 0.5 * (z_lo + z_hi)
    rz = 0.5 * (z_hi - z_lo)
    loop = []
    for k in range(n):
        a = math.tau * k / n
        ca, sa = math.cos(a), math.sin(a)
        x = cx + rx * (abs(ca) ** p_exp) * (1.0 if ca >= 0 else -1.0)
        if sa >= 0:
            z = zc + rz * (abs(sa) ** 0.72)
        else:
            # Flat bottom across inner 72% of width, smoothly sweeping up at outer cheeks!
            z_raw = zc - rz * (abs(sa) ** 0.56)
            flat_w = max(0.0, min(1.0, (abs(x - cx) - rx * 0.58) / max(0.25, rx * 0.42)))
            z = z_lo + (z_raw - z_lo) * (flat_w * flat_w * (3.0 - 2.0 * flat_w))
        loop.append((x, max(z_lo, z)))
    r0 = [Vector((x, y0, z)) for x, z in loop]
    r1 = [Vector((x, y1, z)) for x, z in loop]
    return make_loft_solid(name, [r0, r1])


def build_tripo_hollow_shell(tripo_path: Path, mats):
    """Carve the exact 1.89M-tri Tripo H3.1 draft into a pristine 2-storey hollow ceramic courtyard shell."""
    tripo = import_normalized_courtyard_tripo(tripo_path)
    centers, normals, rgb = hst.sample_tripo_face_colors(tripo)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    # Cool blue/cyan solar glass (including specular sky-glint centers where b > r + 0.015,
    # whereas warm ivory ceramic has r >= b!)
    is_blue = (b > r + 0.015) & (b > g - 0.015) & (normals[:, 2] > 0.38)
    pv_all = centers[is_blue]

    features = {
        "pv_l1_left":  pv_all[(pv_all[:, 2] < 5.1) & (pv_all[:, 2] > 3.15) & (pv_all[:, 0] < -2.6) & (pv_all[:, 1] < -3.45) & (pv_all[:, 1] > -7.55)],
        "pv_l1_right": pv_all[(pv_all[:, 2] < 5.1) & (pv_all[:, 2] > 3.15) & (pv_all[:, 0] >  2.6) & (pv_all[:, 1] < -3.45) & (pv_all[:, 1] > -7.55)],
        "pv_l2_left":  pv_all[(pv_all[:, 2] > 6.20) & (pv_all[:, 0] < -2.1) & (pv_all[:, 1] > -3.10) & (pv_all[:, 1] < 3.10)],
        "pv_l2_right": pv_all[(pv_all[:, 2] > 6.20) & (pv_all[:, 0] >  2.1) & (pv_all[:, 1] > -3.10) & (pv_all[:, 1] < 3.10)],
    }
    for k, arr in features.items():
        print(
            f"  Feature [{k:11s}]: {len(arr):6d} pts, mean={np.round(arr.mean(0),2).tolist()} "
            f"lo={np.round(arr.min(0),2).tolist()} hi={np.round(arr.max(0),2).tolist()}",
            flush=True,
        )

    # --- 1. Internal Solid Healers (swallow Tripo blobby interior mullions/furniture & guarantee solid slabs) ---
    healers = []
    # L1 ground base floor pad (strictly inside outer contour, flat bed at SHELL_SUBBASE_Z)
    base_l1_poly = [
        (-8.10, -6.90), (-5.80, -7.50), (-3.10, -7.25), (0.00, -7.45),
        (3.10, -7.25), (5.80, -7.50), (8.10, -6.90),
        (8.80, -5.20), (8.45, -3.50), (7.05, -2.00), (7.20, 0.00),
        (6.65, 1.80), (5.30, 2.85), (3.85, 3.60), (3.65, 5.40),
        (2.60, 6.85), (0.00, 7.50), (-2.60, 6.85), (-3.65, 5.40),
        (-3.85, 3.60), (-5.30, 2.85), (-6.65, 1.80), (-7.20, 0.00),
        (-7.05, -2.00), (-8.45, -3.50), (-8.80, -5.20),
    ]
    healers.append(make_extruded_poly("Heal_BasePad", base_l1_poly, -0.18, SHELL_SUBBASE_Z))

    # Solid interior wing fills so OpenVDB hollowing has zero floating Tripo furniture/columns inside!
    # Left & Right L1 front pods
    healers.append(make_extruded_poly("Heal_L1_FrontL", ellipse_xy(-5.90, -5.45, 2.95, 1.95, 44), 0.15, 3.65))
    healers.append(make_extruded_poly("Heal_L1_FrontR", ellipse_xy( 5.90, -5.45, 2.95, 1.95, 44), 0.15, 3.65))
    # Left & Right L1+L2 main lateral domes (full height interior fill -> cleanly hollowed by safe_inner!)
    healers.append(make_extruded_poly("Heal_MainL", ellipse_xy(-5.75, 0.00, 3.45, 2.55, 48), 0.15, 7.20))
    healers.append(make_extruded_poly("Heal_MainR", ellipse_xy( 5.75, 0.00, 3.45, 2.55, 48), 0.15, 7.20))
    # Rear L1 pavilion fill (Z up to L2 terrace deck)
    healers.append(make_extruded_poly("Heal_RearL1", ellipse_xy(0.00, 4.45, 3.45, 2.85, 48), 0.15, DECK_L2_Z - 0.02))

    # Flat structural L2 floor slab spanning Left Dome, Right Dome, Front Balcony & Rear Terrace
    # (with central oval courtyard hole carved cleanly afterwards!)
    l2_slab_poly = [
        (-8.65, -2.60), (-5.20, -3.35), (-3.15, -5.65), (-1.80, -6.55),
        (0.00, -6.80), (1.80, -6.55), (3.15, -5.65), (5.20, -3.35),
        (8.65, -2.60), (9.15, 0.00), (8.45, 2.50), (5.20, 3.05),
        (3.20, 3.55), (3.10, 5.80), (2.25, 7.10), (0.00, 7.55),
        (-2.25, 7.10), (-3.10, 5.80), (-3.20, 3.55), (-5.20, 3.05),
        (-8.45, 2.50), (-9.15, 0.00),
    ]
    healers.append(make_extruded_poly("Heal_L2Slab", l2_slab_poly, CEIL_L1_Z, DECK_L2_Z - 0.015))

    # L2 Central Oculus Roof Ring Healer: clean solid ceramic roof ring at Z = 6.46..6.88 m
    oculus_outer = ellipse_xy(COURT_CX, -0.75, 4.50, 4.70, 64)
    oculus_inner = ellipse_xy(COURT_CX, COURT_CY, OCULUS_R_IN + 0.04, OCULUS_R_IN + 0.04, 64)
    healers.append(make_ring_solid("Heal_OculusRoof", oculus_outer, oculus_inner, CEIL_L2_BRIDGE_Z, 6.88))

    # --- 2. Trim off Tripo opaque railings on L2 front balcony, central oculus & rear terrace ---
    trimmers = []
    # Trim L2 front balcony railing & noisy blobs between Z = DECK_L2_Z and CEIL_L2_BRIDGE_Z
    trimmers.append(make_extruded_poly(
        "Trim_L2FrontRail",
        [(-3.45, -7.40), (3.45, -7.40), (3.45, -3.30), (-3.45, -3.30)],
        DECK_L2_Z - 0.02, CEIL_L2_BRIDGE_Z - 0.02,
    ))
    # Trim L2 central courtyard oval railing cleanly down to the flat courtyard floor
    trimmers.append(make_extruded_poly(
        "Trim_CourtyardCenter",
        ellipse_xy(COURT_CX, COURT_CY, COURT_RX + 0.16, COURT_RY + 0.16, 64),
        SHELL_SUBBASE_Z, CEIL_L2_BRIDGE_Z - 0.02,
    ))
    # Trim L2 rear sky-court terrace open to the sky inside the white curved parapet wall!
    rear_terrace_inner = [
        (-2.55, 3.25), (2.55, 3.25), (2.60, 5.45), (2.10, 6.65),
        (1.05, 7.22), (0.00, 7.35), (-1.05, 7.22), (-2.10, 6.65), (-2.60, 5.45),
    ]
    trimmers.append(make_extruded_poly("Trim_RearL2Terrace", rear_terrace_inner, DECK_L2_Z - 0.02, 8.60))

    # --- 3. Interior Room Volumes (intersected with safe_inner = offset(outer, -SHELL_WALL_M)) ---
    # L1 Full Habitable Interior (left wing + front foyer + right wing + rear study gallery)
    room_l1_poly = [
        (-9.15, -6.95), (-6.20, -7.85), (0.00, -7.85), (6.20, -7.85), (9.15, -6.95),
        (9.30, -4.50), (7.60, -1.80), (7.65, 0.40), (6.80, 2.35), (4.30, 3.60),
        (4.15, 5.80), (2.80, 7.45), (0.00, 7.90), (-2.80, 7.45), (-4.15, 5.80),
        (-4.30, 3.60), (-6.80, 2.35), (-7.65, 0.40), (-7.60, -1.80), (-9.30, -4.50),
    ]
    room_l1 = make_extruded_poly("Room_L1", room_l1_poly, SHELL_SUBBASE_Z, CEIL_L1_Z)

    # L2 Twin Side Suites + Rear Courtyard Bridge (carved directly to CEIL_L2_BRIDGE_Z = 6.44 m!)
    room_l2_left = make_extruded_poly("Room_L2_Left", ellipse_xy(-5.95, 0.00, 3.90, 3.15, 56), DECK_L2_Z - 0.02, CEIL_L2_Z)
    room_l2_right = make_extruded_poly("Room_L2_Right", ellipse_xy( 5.95, 0.00, 3.90, 3.15, 56), DECK_L2_Z - 0.02, CEIL_L2_Z)
    room_l2_bridge = make_extruded_poly(
        "Room_L2_Bridge",
        [(-4.50, 0.65), (4.50, 0.65), (4.10, 3.30), (-4.10, 3.30)],
        DECK_L2_Z - 0.02, CEIL_L2_BRIDGE_Z,
    )
    # L2 West & East gallery corridors connecting Suites <-> Stairwell <-> Front Balcony Door <-> Rear Bridge!
    portal_l2_l = make_extruded_poly(
        "Portal_L2_WestHall",
        [(-4.65, -2.95), (-2.42, -2.95), (-2.32, 2.70), (-4.65, 2.70)],
        DECK_L2_Z - 0.02, CEIL_L2_BRIDGE_Z,
    )
    portal_l2_r = make_extruded_poly(
        "Portal_L2_EastHall",
        [( 2.42, -2.95), ( 4.65, -2.95), ( 4.65, 2.70), ( 2.32, 2.70)],
        DECK_L2_Z - 0.02, CEIL_L2_BRIDGE_Z,
    )
    # Interior L1 wide arched portals connecting Front Foyer <-> Left/Right Front Wings <-> Main Wings <-> Rear Study!
    portal_l1_l = make_extruded_poly(
        "Portal_L1_FoyerLeft",
        [
            (-5.45, -5.55), (-1.80, -5.55), (-1.80, -3.55), (-2.95, -3.55),
            (-2.95, 0.70), (-1.35, 3.25), (-3.55, 3.25), (-4.55, 1.25), (-5.45, -1.00),
        ],
        SHELL_SUBBASE_Z, CEIL_L1_Z,
    )
    portal_l1_r = make_extruded_poly(
        "Portal_L1_FoyerRight",
        [
            ( 1.80, -5.55), ( 5.45, -5.55), ( 5.45, -1.00), ( 4.55, 1.25),
            ( 3.55, 3.25), ( 1.35, 3.25), ( 2.95, 0.70), ( 2.95, -3.55), ( 1.80, -3.55),
        ],
        SHELL_SUBBASE_Z, CEIL_L1_Z,
    )

    # Stairwell slab penetration connecting L1 -> L2 cleanly through the intermediate slab!
    stair_well_cut = make_extruded_poly(
        "Well_12",
        ellipse_xy(STAIR_WELL.x, STAIR_WELL.y, STAIR_RADIUS + 0.02, STAIR_RADIUS + 0.02, 48),
        CEIL_L1_Z - 0.35, FLOOR_L2_Z + 0.45,
    )

    # --- 4. Crisp Architectural Aperture Cutters (front/rear glazing, sky oculus, ground plane) ---
    cutters = []
    # L1 Front Center Entry Arch (X in [-2.68, +2.68], Y=-8.4..-3.4, Z = SHELL_SUBBASE_Z .. 3.30 m)
    cutters.append(build_oval_portal_cutter("Cut_L1_EntryArch", 0.0, -8.50, -3.40, 2.68, SHELL_SUBBASE_Z, 3.30, p_exp=0.52))
    # L1 Front Left & Right Wing Ovals (matching shell_courtyard-clean.png!)
    cutters.append(build_oval_portal_cutter("Cut_L1_WingL", -5.85, -8.50, -4.60, 2.85, SHELL_SUBBASE_Z, 3.24, p_exp=0.56))
    cutters.append(build_oval_portal_cutter("Cut_L1_WingR",  5.85, -8.50, -4.60, 2.85, SHELL_SUBBASE_Z, 3.24, p_exp=0.56))
    # L1 Rear Panoramic Garden Window (at back of rear study pavilion, Y = +5.2..+8.5)
    cutters.append(build_oval_portal_cutter("Cut_L1_RearWin", 0.0, 5.20, 8.60, 2.45, SHELL_SUBBASE_Z + 0.16, 3.12, p_exp=0.38))

    # L2 Front Panoramic Suite Windows (Left Bedroom & Right Lounge, Y = -4.2..-1.2)
    cutters.append(build_oval_portal_cutter("Cut_L2_FrontL", -5.70, -4.40, -1.20, 2.82, DECK_L2_Z - 0.02, 6.42, p_exp=0.52))
    cutters.append(build_oval_portal_cutter("Cut_L2_FrontR",  5.70, -4.40, -1.20, 2.82, DECK_L2_Z - 0.02, 6.42, p_exp=0.52))
    # L2 Rear Suite Windows (Left & Right domes looking North, Y = +1.2..+4.2)
    cutters.append(build_oval_portal_cutter("Cut_L2_RearL", -5.70, 1.20, 4.40, 2.55, DECK_L2_Z - 0.02, 6.38, p_exp=0.50))
    cutters.append(build_oval_portal_cutter("Cut_L2_RearR",  5.70, 1.20, 4.40, 2.55, DECK_L2_Z - 0.02, 6.38, p_exp=0.50))
    # L2 Bridge-to-Front-Balcony & Bridge-to-Rear-Terrace open portals
    cutters.append(make_extruded_poly(
        "Cut_L2_FrontBalcPortal",
        [(-3.75, -7.20), (3.75, -7.20), (3.75, -2.50), (-3.75, -2.50)],
        DECK_L2_Z - 0.02, CEIL_L2_BRIDGE_Z,
    ))
    cutters.append(make_extruded_poly(
        "Cut_L2_RearTerracePortal",
        [(-2.55, 2.30), (2.55, 2.30), (2.55, 4.30), (-2.55, 4.30)],
        DECK_L2_Z - 0.02, CEIL_L2_BRIDGE_Z,
    ))
    # Central Open-Sky Courtyard + L2 Sky Oculus (straight up through L2 roof!)
    cutters.append(make_extruded_poly(
        "Cut_SkyOculus",
        ellipse_xy(COURT_CX, COURT_CY, OCULUS_R_IN, OCULUS_R_IN, 64),
        SHELL_SUBBASE_Z, 8.80,
    ))
    # Also cut the wider L1/L2 courtyard cylinder below the L2 roof ring so glazing sits cleanly inset
    cutters.append(make_extruded_poly(
        "Cut_CourtyardWell",
        ellipse_xy(COURT_CX, COURT_CY, COURT_RX + 0.14, COURT_RY + 0.14, 64),
        SHELL_SUBBASE_Z, CEIL_L2_BRIDGE_Z,
    ))
    # Trim bottom dead-flat at Z=0.015 (base sits solidly on ground, plinth buries to -1.80 m)
    cut_ground = hst.make_box_cutter("Cut_Ground", (-11.5, -10.0, -3.0), (11.5, 10.0, 0.015))
    cutters.append(cut_ground)

    # --- 5. Blender 5.2 OpenVDB Geometry Nodes SDF Graph ---
    host_mesh = bpy.data.meshes.new("_Host")
    host = bpy.data.objects.new("_Host", host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new("SDFShell", "NODES")
    ng = bpy.data.node_groups.new("CourtyardSafeSDF", "GeometryNodeTree")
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

    def sdf_offset(g, dist):
        n = ng.nodes.new("GeometryNodeSDFGridOffset")
        n.inputs["Distance"].default_value = dist
        ng.links.new(g, n.inputs["Grid"])
        return n.outputs["Grid"]

    print("Running OpenVDB 2-storey hollow courtyard SDF...", flush=True)
    outer = sdf_bool("UNION", obj_to_sdf(tripo), [obj_to_sdf(h) for h in healers])
    outer = sdf_bool("DIFFERENCE", outer, [obj_to_sdf(t) for t in trimmers])
    outer = sdf_mean_curv(outer, 4)

    safe_inner = sdf_offset(outer, -SHELL_WALL_M)
    room_union = sdf_bool(
        "UNION",
        obj_to_sdf(room_l1),
        [obj_to_sdf(o) for o in (room_l2_left, room_l2_right, room_l2_bridge, stair_well_cut)],
    )
    interior_void = sdf_bool("INTERSECT", safe_inner, room_union)

    hollow = sdf_bool(
        "DIFFERENCE",
        outer,
        [
            interior_void,
            obj_to_sdf(stair_well_cut),
            obj_to_sdf(room_l2_bridge),
            obj_to_sdf(portal_l2_l),
            obj_to_sdf(portal_l2_r),
            obj_to_sdf(portal_l1_l),
            obj_to_sdf(portal_l1_r),
        ],
    )
    result = sdf_bool("DIFFERENCE", hollow, [obj_to_sdf(c) for c in cutters])
    result = sdf_fillet(result, 2)
    result = sdf_mean_curv(result, 1)

    g2m = ng.nodes.new("GeometryNodeGridToMesh")
    g2m.inputs["Threshold"].default_value = 0.0
    g2m.inputs["Adaptivity"].default_value = 0.026
    ng.links.new(result, g2m.inputs["Grid"])

    out_node = ng.nodes.new("NodeGroupOutput")
    ng.links.new(g2m.outputs["Mesh"], out_node.inputs["Geometry"])

    deps = bpy.context.evaluated_depsgraph_get()
    final_mesh = bpy.data.meshes.new_from_object(host.evaluated_get(deps))
    final_mesh.name = "Tripo_Carved_Shell_Mesh"
    shell_obj = bpy.data.objects.new("Tripo_Carved_Shell", final_mesh)
    bpy.context.collection.objects.link(shell_obj)

    for o in [host, tripo, *healers, *trimmers, room_l1, room_l2_left, room_l2_right, room_l2_bridge,
              portal_l2_l, portal_l2_r, portal_l1_l, portal_l1_r, stair_well_cut, *cutters]:
        bpy.data.objects.remove(o, do_unlink=True)

    # Keep only the single largest connected shell component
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
        print(f"  Removing {len(comps) - 1} stray voxel components ({sum(len(c) for c in comps[1:])} verts)", flush=True)
        bmesh.ops.delete(bm, geom=[v for c in comps[1:] for v in c], context="VERTS")
        bm.to_mesh(shell_obj.data)
    bm.free()

    # Decimate smoothly to SHELL_TRI_TARGET
    shell_obj.data.calc_loop_triangles()
    cur = len(shell_obj.data.loop_triangles)
    print(f"  Raw SDF shell tris: {cur} (target={SHELL_TRI_TARGET})", flush=True)
    if cur > SHELL_TRI_TARGET:
        bpy.ops.object.select_all(action="DESELECT")
        shell_obj.select_set(True)
        bpy.context.view_layer.objects.active = shell_obj
        dec = shell_obj.modifiers.new("Dec", "DECIMATE")
        dec.ratio = SHELL_TRI_TARGET / cur
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    # Clamp bottom cleanly at Z=0.0
    p = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    p[:, 2] = np.maximum(p[:, 2], 0.0)
    shell_obj.data.vertices.foreach_set("co", p.ravel())
    shell_obj.data.update()

    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats["shell"])
    hst.box_project_uv(shell_obj, scale=0.35)
    for poly in shell_obj.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_courtyard_skin(shell_obj.data)
    print("Skin fairing:", finish, flush=True)
    features["finish"] = finish
    shell_obj.data.calc_loop_triangles()
    print(
        f"Class-A Tripo shell_courtyard: {len(shell_obj.data.loop_triangles)} tris, "
        f"bounds={np.round(p.min(0), 3).tolist()}..{np.round(p.max(0), 3).tolist()}",
        flush=True,
    )
    return shell_obj, features


# ---------------------------------------------------------------------------
# Stage 2: Coupled 4-Dome Photovoltaic Laminate (`roof_laminate.py`)
# ---------------------------------------------------------------------------
def build_4dome_pv_laminate(shell_obj, features, mats):
    """Fit 4 symmetric doubly curved solar fields (2 L1 front lobes + 2 L2 upper domes)."""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    field_defs = [
        ("pv_l1_left",  (3.05, 5.15), 0.30, 52, 8),
        ("pv_l1_right", (3.05, 5.15), 0.30, 52, 8),
        ("pv_l2_left",  (6.15, 8.65), 0.42, 68, 10),
        ("pv_l2_right", (6.15, 8.65), 0.42, 68, 10),
    ]
    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for key, band, inset, n_seg, rings in field_defs:
        pts = features[key]
        # Supplement interior dome crown points strictly inside the detected PV hull so specular
        # sky reflections in the Tripo atlas never bias the star-origin toward the steep front rim!
        cx_h, cy_h = 0.5 * (pts[:, 0].min() + pts[:, 0].max()), 0.5 * (pts[:, 1].min() + pts[:, 1].max())
        rx_h, ry_h = 0.42 * (pts[:, 0].max() - pts[:, 0].min()), 0.42 * (pts[:, 1].max() - pts[:, 1].min())
        gx, gy = np.meshgrid(
            np.linspace(cx_h - rx_h, cx_h + rx_h, 24),
            np.linspace(cy_h - ry_h, cy_h + ry_h, 18),
        )
        ell = ((gx - cx_h) / max(rx_h, 0.1)) ** 2 + ((gy - cy_h) / max(ry_h, 0.1)) ** 2 <= 1.0
        extra = []
        for ex, ey in zip(gx[ell], gy[ell]):
            h_pt, h_n, _, _ = tree.ray_cast((float(ex), float(ey), band[1] + 5.0), (0.0, 0.0, -1.0))
            if h_pt is not None and band[0] + 0.15 < h_pt.z < band[1] - 0.15 and h_n.z > 0.65:
                extra.append([h_pt.x, h_pt.y, h_pt.z])
        if extra:
            pts = np.vstack([pts, np.asarray(extra, dtype=pts.dtype)])
        field = roof_laminate.fit(pts, tree, band, inset, n_seg, rings)
        field["name"] = key
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print("ROOF", key, report, flush=True)
        specs.append(field)
        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.166)
        for bm, tris in zip(parts, (glass, rim)):
            layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
            verts = {k: bm.verts.new(panel[k]) for k in np.unique(tris)}
            for tri in tris:
                face = bm.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    # CRITICAL: solar_pv_arrays MUST immediately precede solar_pv_frames for CITYLIB1 run audit!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects roof")

    spec = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: Planar-Per-Bay Curtain Glazing, Dark-Teal Reveals, Cedar Louvers & 4 Interactive Doors
# ---------------------------------------------------------------------------
def add_planar_curtain_wall(
    bvh: BVHTree,
    stations_xy,
    z_lo: float,
    z_hi: float,
    bm_teal: bmesh.types.BMesh,
    bm_frame: bmesh.types.BMesh,
    bm_glass: bmesh.types.BMesh,
    opened_bays=(),
    transom_z: float | None = None,
    add_teal: bool = True,
    flip_normal: bool = False,
    recess_depth: float = 0.20,
    closed_loop: bool = False,
):
    """Build strictly planar-per-bay glazing + bronze mullions + optional transom + dark-teal reveals."""
    pts = [Vector((float(x), float(y), 0.0)) for x, y in stations_xy]
    n_pts = len(pts)
    n_bays = n_pts if closed_loop else n_pts - 1

    normals = []
    for i in range(n_pts):
        if closed_loop:
            t = (pts[(i + 1) % n_pts] - pts[(i - 1) % n_pts]).normalized()
        elif i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        n = t.cross(Z_AXIS).normalized()
        if flip_normal:
            n = -n
        normals.append(n)

    # Probe exact ceiling height under shell brow at each station
    z_tops = []
    for p in pts:
        h_up = ray_z(bvh, p.x, p.y, 0.5 * (z_lo + z_hi), 1.0, 4.2)
        zh = min(z_hi, h_up - 0.015) if (h_up is not None and h_up > z_lo + 1.2) else z_hi
        z_tops.append(zh)

    # Continuous head & sill bronze frames + optional deep teal reveal
    head_teal, head_frame, sill_frame = [], [], []
    for p, n, zh in zip(pts, normals, z_tops):
        if add_teal:
            head_teal.append([
                Vector((p.x, p.y, zh + 0.08)) - n * 0.22,
                Vector((p.x, p.y, zh + 0.08)) + n * (recess_depth * 0.72),
                Vector((p.x, p.y, zh - 0.03)) + n * (recess_depth * 0.60),
                Vector((p.x, p.y, zh - 0.03)) - n * 0.16,
            ])
        head_frame.append([
            Vector((p.x, p.y, zh + 0.015)) - n * 0.044,
            Vector((p.x, p.y, zh + 0.015)) + n * 0.044,
            Vector((p.x, p.y, zh - 0.048)) + n * 0.044,
            Vector((p.x, p.y, zh - 0.048)) - n * 0.044,
        ])
        sill_frame.append([
            Vector((p.x, p.y, z_lo - 0.010)) - n * 0.044,
            Vector((p.x, p.y, z_lo - 0.010)) + n * 0.044,
            Vector((p.x, p.y, z_lo + 0.026)) + n * 0.044,
            Vector((p.x, p.y, z_lo + 0.026)) - n * 0.044,
        ])
    if add_teal and head_teal:
        sj.sweep(bm_teal, head_teal, loop=closed_loop)
    sj.sweep(bm_frame, head_frame, loop=closed_loop)
    sj.sweep(bm_frame, sill_frame, loop=closed_loop)

    # End jamb teal reveals for open walls (sleek 0.08 m profile nested cleanly inside shell arch!)
    if add_teal and not closed_loop:
        for idx, sign in ((0, -1.0), (n_pts - 1, 1.0)):
            p, n, zh = pts[idx], normals[idx], z_tops[idx]
            u = (pts[1] - pts[0]).normalized() if idx == 0 else (pts[-1] - pts[-2]).normalized()
            ring = [
                Vector((p.x, p.y, z_lo - 0.02)) - n * 0.16 + u * (sign * (-0.01)),
                Vector((p.x, p.y, z_lo - 0.02)) + n * (recess_depth * 0.58) + u * (sign * (-0.01)),
                Vector((p.x, p.y, z_lo - 0.02)) + n * (recess_depth * 0.58) + u * (sign * 0.08),
                Vector((p.x, p.y, z_lo - 0.02)) - n * 0.16 + u * (sign * 0.08),
            ]
            sj.prism(bm_teal, ring, Z_AXIS * (zh - z_lo + 0.07))

    # Vertical bronze mullions at every station
    for i in range(n_pts):
        p, n, zh = pts[i], normals[i], z_tops[i]
        u = Z_AXIS.cross(n).normalized()
        ring = [
            Vector((p.x, p.y, z_lo)) + n * dn + u * du
            for dn, du in ((-0.044, -0.026), (0.044, -0.026), (0.044, 0.026), (-0.044, 0.026))
        ]
        sj.prism(bm_frame, ring, Z_AXIS * (zh - z_lo))

    # Planar glass panes per bay (strictly 0.000 mm warp!)
    for i in range(n_bays):
        j = (i + 1) % n_pts
        p0, p1 = pts[i], pts[j]
        zh_bay = min(z_tops[i], z_tops[j]) - 0.020
        u = (p1 - p0).normalized()
        bn = u.cross(Z_AXIS).normalized()
        if flip_normal:
            bn = -bn

        if i in opened_bays:
            # Transom bar + upper glass pane above the 2.32 m interactive door leaf!
            if transom_z is not None and zh_bay > transom_z + 0.12:
                hst.add_beam(
                    bm_frame,
                    Vector((p0.x, p0.y, transom_z)),
                    Vector((p1.x, p1.y, transom_z)),
                    0.072, 0.048, up=bn,
                )
                v0 = bm_glass.verts.new(Vector((p0.x, p0.y, transom_z + 0.020)))
                v1 = bm_glass.verts.new(Vector((p1.x, p1.y, transom_z + 0.020)))
                v2 = bm_glass.verts.new(Vector((p1.x, p1.y, zh_bay)))
                v3 = bm_glass.verts.new(Vector((p0.x, p0.y, zh_bay)))
                bm_glass.faces.new((v0, v1, v2, v3))
            continue

        # Full-height planar glass quad (inset 18 mm from mullion centers)
        g0 = p0 + u * 0.018
        g1 = p1 - u * 0.018
        v0 = bm_glass.verts.new(Vector((g0.x, g0.y, z_lo + 0.022)))
        v1 = bm_glass.verts.new(Vector((g1.x, g1.y, z_lo + 0.022)))
        v2 = bm_glass.verts.new(Vector((g1.x, g1.y, zh_bay)))
        v3 = bm_glass.verts.new(Vector((g0.x, g0.y, zh_bay)))
        bm_glass.faces.new((v0, v1, v2, v3))

    return pts, z_tops, normals


def add_curved_louvers(
    bvh: BVHTree,
    bm_cedar: bmesh.types.BMesh,
    bm_frame: bmesh.types.BMesh,
    positions_xy,
    z_mid: float,
    z_lo_min: float,
    z_hi_max: float,
    yaw_deg: float,
    blade_w: float = 0.056,
    blade_d: float = 0.24,
):
    """Vertical warm cedar brise-soleil blades scribed cleanly to both bottom sill & upper ceramic brow."""
    rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    for x, y in positions_xy:
        h_up = ray_z(bvh, x, y, z_mid, 1.0, 4.0)
        h_dn = ray_z(bvh, x, y, z_mid, -1.0, 4.0)
        if h_up is None or h_dn is None:
            continue
        # Ensure blade never approaches outer shell roof skin
        outer_top = ray_z(bvh, x, y, z_hi_max + 3.0, -1.0, 8.0)
        z_top = min(z_hi_max, h_up + 0.025)
        if outer_top is not None:
            z_top = min(z_top, outer_top - 0.14)
        z_bot = max(z_lo_min, h_dn - 0.025)
        if z_top - z_bot < 0.65:
            continue
        add_box(bm_cedar, (x, y, 0.5 * (z_bot + z_top)), (blade_w, blade_d, z_top - z_bot), rot)
        # Subtle dark bronze top & bottom mounting shoes
        add_box(bm_frame, (x, y, z_bot + 0.025), (blade_w + 0.012, blade_d + 0.012, 0.045), rot)
        add_box(bm_frame, (x, y, z_top - 0.025), (blade_w + 0.012, blade_d + 0.012, 0.045), rot)


def build_glazing_louvers_and_doors(shell_obj, mats, out_dir: Path):
    """Build all L1 & L2 curtain glazing, teal reveals, 4 cedar louver cheeks, and 4 CITYDOR1 doors."""
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_teal = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_steel = bmesh.new()
    door_records = []

    # ------------------------------------------------------------------
    # 1. L1 FRONT CENTRAL ENTRY PAVILION CURTAIN WALL + INTERACTIVE DOOR #1 (`main_entry`)
    #    5 planar bays curving across X in [-2.62, +2.62]; center bay #2 is wide 1.48 m entry!
    # ------------------------------------------------------------------
    entry_xs = [-2.62, -1.68, -0.74, 0.74, 1.68, 2.62]
    entry_pts = [(x, -6.92 + 0.085 * (x * x)) for x in entry_xs]
    e_pts, e_zt, _ = add_planar_curtain_wall(
        bvh, entry_pts, COURTYARD_Z, 3.26, bm_teal, bm_frame, bm_glass,
        opened_bays=(2,), transom_z=COURTYARD_Z + DOOR_HEIGHT_M,
        add_teal=True, flip_normal=False, recess_depth=0.22,
    )
    # Build Interactive Door #1: Grand Hinged Bronze + Clear Glass + Cedar-Trimmed Entry Door!
    d_p0, d_p1 = e_pts[2], e_pts[3]  # (-0.74, -6.87) -> (+0.74, -6.87), width = 1.48 m!
    d_u = (d_p1 - d_p0).normalized()
    d_n = d_u.cross(Z_AXIS).normalized()  # faces -Y outward
    d_mid = 0.5 * (d_p0 + d_p1)
    d_w = (d_p1 - d_p0).length - 0.048
    d_h = DOOR_HEIGHT_M - 0.032
    d_yaw = math.atan2(d_u.y, d_u.x)
    d_rot = Matrix.Rotation(d_yaw, 4, "Z")

    bm_df, bm_dg, bm_ds, bm_dw = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    # Architectural bronze perimeter stiles & rails + warm cedar center accent stile
    stile_w, rail_h, thick = 0.068, 0.080, 0.050
    z0_d = COURTYARD_Z + 0.012
    add_box(bm_df, d_mid - d_u * (0.5 * d_w - 0.5 * stile_w) + Z_AXIS * (z0_d + 0.5 * d_h), (stile_w, thick, d_h), d_rot)
    add_box(bm_df, d_mid + d_u * (0.5 * d_w - 0.5 * stile_w) + Z_AXIS * (z0_d + 0.5 * d_h), (stile_w, thick, d_h), d_rot)
    add_box(bm_df, d_mid + Z_AXIS * (z0_d + 0.5 * rail_h), (d_w, thick, rail_h), d_rot)
    add_box(bm_df, d_mid + Z_AXIS * (z0_d + d_h - 0.5 * rail_h), (d_w, thick, rail_h), d_rot)
    # Warm cedar wood kickplate & side stile accent matching Exolune warm solarpunk craft
    add_box(bm_dw, d_mid + Z_AXIS * (z0_d + 0.14), (d_w - 2 * stile_w + 0.01, thick * 0.72, 0.16), d_rot)
    add_box(bm_dw, d_mid - d_u * (0.5 * d_w - stile_w - 0.06) + Z_AXIS * (z0_d + 0.5 * d_h), (0.11, thick * 0.85, d_h - 2 * rail_h), d_rot)
    # Clear glazing panel inside door leaf (letting the glowing foyer ring shine right through!)
    g_lo = d_mid - d_u * (0.5 * d_w - stile_w - 0.11)
    g_hi = d_mid + d_u * (0.5 * d_w - stile_w)
    bm_dg.faces.new((
        bm_dg.verts.new(g_lo + Z_AXIS * (z0_d + 0.22)),
        bm_dg.verts.new(g_hi + Z_AXIS * (z0_d + 0.22)),
        bm_dg.verts.new(g_hi + Z_AXIS * (z0_d + d_h - rail_h + 0.004)),
        bm_dg.verts.new(g_lo + Z_AXIS * (z0_d + d_h - rail_h + 0.004)),
    ))
    # Brushed stainless vertical pull bars on BOTH sides at true 1:1 adult height (1.05 m above floor!)
    hp = d_mid - d_u * (0.5 * d_w - stile_w - 0.06)
    for sign in (-1.0, 1.0):
        off = d_n * (sign * (thick * 0.5 + 0.042))
        hst.add_beam(bm_ds, hp + off + Z_AXIS * (COURTYARD_Z + DOOR_HANDLE_H - 0.30),
                     hp + off + Z_AXIS * (COURTYARD_Z + DOOR_HANDLE_H + 0.30), 0.016, 0.016)
        for dz in (-0.22, 0.22):
            hst.add_beam(bm_ds, hp + d_n * (sign * (thick * 0.5 - 0.004)) + Z_AXIS * (COURTYARD_Z + DOOR_HANDLE_H + dz),
                         hp + off + Z_AXIS * (COURTYARD_Z + DOOR_HANDLE_H + dz), 0.012, 0.012)

    hinge_piv = Vector((d_p1.x, d_p1.y, COURTYARD_Z))
    u_hinge = (d_p0 - d_p1).normalized()
    hinge_yaw = math.atan2(u_hinge.y, u_hinge.x)
    d1_glb, d1_sha = interactive_doors.export_door_glb(
        out_dir, "main_entry",
        [
            ("frame", bm_df, mats["frame"], False, 35.0, 1.0),
            ("wood", bm_dw, mats["cedar"], True, 35.0, 0.6),
            ("glass", bm_dg, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_ds, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=hinge_piv, closed_yaw_rad=hinge_yaw, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "main_entry", "glb": str(d1_glb), "glb_sha256": d1_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(hinge_piv.x, 4), round(hinge_piv.y, 4), round(hinge_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(hinge_yaw), 3),
        "swing_deg": -95.0,
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(d_p0.x, 4), round(d_p0.y, 4)], [round(d_p1.x, 4), round(d_p1.y, 4)]],
        "z_range": [round(COURTYARD_Z, 3), round(COURTYARD_Z + DOOR_HEIGHT_M, 3)],
        "interact_radius": 2.6, "sky_vis": 0.78, "warm_lamp": 0.35, "ao": 0.88,
    })
    # Satin steel entry threshold bar across center entry bay
    hst.add_beam(bm_steel, d_p0 + Z_AXIS * (COURTYARD_Z + 0.008), d_p1 + Z_AXIS * (COURTYARD_Z + 0.008), 0.12, 0.010, up=d_n)

    def add_sliding_door(door_id, p0, p1, z_bot, z_top, out_n, slide_vec, track_offset=-0.055):
        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
            p0, p1, z_bot, z_top, out_n, track_offset=track_offset,
            handle_height=DOOR_HANDLE_H, handle_side=0.22,
        )
        piv = Vector((p0.x, p0.y, z_bot))
        u_bay = (p1 - p0).normalized()
        yaw_bay = math.atan2(u_bay.y, u_bay.x)
        s_glb, s_sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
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
            "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
            "z_range": [round(z_bot, 3), round(z_top, 3)],
            "interact_radius": 2.6, "sky_vis": 0.78, "warm_lamp": 0.30, "ao": 0.88,
        })
        hst.add_beam(bm_steel, p0 + Z_AXIS * (z_bot + 0.008), p1 + Z_AXIS * (z_bot + 0.008), 0.09, 0.009, up=out_n)

    # ------------------------------------------------------------------
    # 2. L1 CENTRAL ELLIPTICAL COURTYARD GLAZED RING + INTERACTIVE DOOR #2 (`courtyard_south_slide`)
    #    12 planar bays forming a crisp dodecagonal glass atrium around the open-sky garden!
    #    Bay 0 sits dead South at Y = COURT_CY - COURT_RY (-3.53), width ~1.40 m!
    # ------------------------------------------------------------------
    # Choose angles so bay 0 is strictly symmetric around South (-90 deg): -108 deg -> -72 deg (chord = 1.41 m!)
    c_angs = [math.radians(-108.0 + k * 30.0) for k in range(12)]
    # Make exact 12 stations where bay 0 spans -108..-72 (36 deg, 1.41 m wide) and remaining 11 span 324/11 deg
    c_angs = [math.radians(-108.0), math.radians(-72.0)]
    for k in range(1, 11):
        c_angs.append(math.radians(-72.0 + k * (324.0 / 11.0)))
    court_ring_xy = [(COURT_CX + COURT_RX * math.cos(a), COURT_CY + COURT_RY * math.sin(a)) for a in c_angs]
    c_pts, c_zt, _ = add_planar_curtain_wall(
        bvh, court_ring_xy, COURTYARD_Z, CEIL_L1_Z + 0.02, bm_teal, bm_frame, bm_glass,
        opened_bays=(0,), transom_z=COURTYARD_Z + DOOR_HEIGHT_M,
        add_teal=False, flip_normal=True, closed_loop=True,
    )
    # Interactive Door #2: Sliding glass door from L1 front foyer into open-sky planted courtyard!
    cs_p0, cs_p1 = c_pts[0], c_pts[1]
    cs_n = (cs_p1 - cs_p0).cross(Z_AXIS).normalized()  # points -Y toward foyer
    add_sliding_door(
        "courtyard_south_slide", cs_p0, cs_p1,
        COURTYARD_Z, COURTYARD_Z + DOOR_HEIGHT_M - 0.02, cs_n,
        (c_pts[2] - c_pts[1]).normalized() * ((cs_p1 - cs_p0).length * 0.92),
        track_offset=0.055,
    )

    # ------------------------------------------------------------------
    # 3. L1 FRONT LEFT & RIGHT WING OVAL GLAZING + CEDAR LOUVER CHEEKS (matching clean image!)
    # ------------------------------------------------------------------
    # Left L1 living wing glazing (X in [-7.10, -3.45], recessed behind outer cheek louvers X in [-8.35, -7.15])
    l1_left_pts = [(-7.15, -6.58), (-6.22, -6.88), (-5.28, -6.96), (-4.35, -6.86), (-3.45, -6.52)]
    add_planar_curtain_wall(
        bvh, l1_left_pts, FLOOR_L1_Z - 0.01, CEIL_L1_Z, bm_teal, bm_frame, bm_glass,
        opened_bays=(), add_teal=True, flip_normal=False, recess_depth=0.22,
    )
    # Right L1 dining wing glazing (mirror of left)
    l1_right_pts = [(3.45, -6.52), (4.35, -6.86), (5.28, -6.96), (6.22, -6.88), (7.15, -6.58)]
    add_planar_curtain_wall(
        bvh, l1_right_pts, FLOOR_L1_Z - 0.01, CEIL_L1_Z, bm_teal, bm_frame, bm_glass,
        opened_bays=(), add_teal=True, flip_normal=False, recess_depth=0.22,
    )
    # L1 Rear Study Pavilion Panoramic Curved Garden Window (Y ~ +7.10..+6.70)
    l1_rear_pts = [
        (2.35, 6.45), (1.45, 6.96), (0.48, 7.18), (-0.48, 7.18), (-1.45, 6.96), (-2.35, 6.45),
    ]
    add_planar_curtain_wall(
        bvh, l1_rear_pts, FLOOR_L1_Z, 3.12, bm_teal, bm_frame, bm_glass,
        opened_bays=(), add_teal=True, flip_normal=False, recess_depth=0.20,
    )

    # Sweeping vertical warm cedar louvers on L1 Left & Right outer cheeks (9 blades each!)
    l1_louver_l = [(-8.36 + k * 0.150, -6.42 - 0.28 * math.sin(k * 0.38)) for k in range(9)]
    l1_louver_r = [( 8.36 - k * 0.150, -6.42 - 0.28 * math.sin(k * 0.38)) for k in range(9)]
    add_curved_louvers(bvh, bm_cedar, bm_frame, l1_louver_l, 1.75, 0.35, 3.25, yaw_deg=18.0)
    add_curved_louvers(bvh, bm_cedar, bm_frame, l1_louver_r, 1.75, 0.35, 3.25, yaw_deg=-18.0)

    # ------------------------------------------------------------------
    # 4. LEVEL 2 FRONT SUITE GLAZING + L2 BRIDGE GLAZING + INTERACTIVE DOORS #3 & #4!
    # ------------------------------------------------------------------
    # L2 Left Suite Front Panoramic Wall (X in [-7.10, -2.55], curving smoothly toward front balcony!)
    # Bay 3 (innermost right bay of L2 Left Suite, X in [-3.85, -2.55], Y ~ -2.85) is Interactive Door #3
    # leading straight onto the panoramic L2 Front Balcony Terrace!
    l2_front_l_pts = [
        (-7.10, -2.42), (-6.08, -2.68), (-4.96, -2.84), (-3.84, -2.90), (-2.50, -2.92),
    ]
    l2l_pts, l2l_zt, _ = add_planar_curtain_wall(
        bvh, l2_front_l_pts, FLOOR_L2_Z - 0.01, CEIL_L2_BRIDGE_Z, bm_teal, bm_frame, bm_glass,
        opened_bays=(3,), transom_z=FLOOR_L2_Z + DOOR_HEIGHT_M - 0.02,
        add_teal=True, flip_normal=False, recess_depth=0.22,
    )
    # Interactive Door #3: L2 Front Balcony Sliding Glass Door!
    d3_p0, d3_p1 = l2l_pts[3], l2l_pts[4]  # (-3.84, -2.90) -> (-2.50, -2.92), width = 1.34 m!
    d3_n = (d3_p1 - d3_p0).cross(Z_AXIS).normalized()  # faces -Y out onto front balcony
    add_sliding_door(
        "l2_front_terrace_slide", d3_p0, d3_p1,
        FLOOR_L2_Z, FLOOR_L2_Z + DOOR_HEIGHT_M - 0.04, d3_n,
        -(d3_p1 - d3_p0) * 0.94,
        track_offset=-0.055,
    )

    # L2 Right Suite Front Panoramic Wall (symmetric mirror of left, fixed panoramic glazing)
    l2_front_r_pts = [
        (2.50, -2.92), (3.84, -2.90), (4.96, -2.84), (6.08, -2.68), (7.10, -2.42),
    ]
    add_planar_curtain_wall(
        bvh, l2_front_r_pts, FLOOR_L2_Z - 0.01, CEIL_L2_BRIDGE_Z, bm_teal, bm_frame, bm_glass,
        opened_bays=(), add_teal=True, flip_normal=False, recess_depth=0.22,
    )

    # L2 Rear Suite Glazing (Left & Right domes looking North)
    l2_rear_l_pts = [(-3.45, 2.75), (-4.70, 2.75), (-5.95, 2.62), (-7.05, 2.38)]
    l2_rear_r_pts = [( 7.05, 2.38), ( 5.95, 2.62), ( 4.70, 2.75), ( 3.45, 2.75)]
    add_planar_curtain_wall(
        bvh, l2_rear_l_pts, FLOOR_L2_Z - 0.01, CEIL_L2_BRIDGE_Z, bm_teal, bm_frame, bm_glass,
        opened_bays=(), add_teal=True, flip_normal=False, recess_depth=0.20,
    )
    add_planar_curtain_wall(
        bvh, l2_rear_r_pts, FLOOR_L2_Z - 0.01, CEIL_L2_BRIDGE_Z, bm_teal, bm_frame, bm_glass,
        opened_bays=(), add_teal=True, flip_normal=False, recess_depth=0.20,
    )

    # L2 Central Rear Gallery Glazing overlooking the Central Open-Sky Oculus (South side of bridge, Y ~ +1.15)
    l2_bridge_south = [
        (-2.50, -2.92), (-2.42, -1.65), (-2.38, -0.35), (-2.28, 0.85),
        (-1.45, 1.15), (0.00, 1.24), (1.45, 1.15),
        (2.28, 0.85), (2.38, -0.35), (2.42, -1.65), (2.50, -2.92),
    ]
    add_planar_curtain_wall(
        bvh, l2_bridge_south, FLOOR_L2_Z - 0.01, CEIL_L2_BRIDGE_Z, bm_teal, bm_frame, bm_glass,
        opened_bays=(), add_teal=False, flip_normal=True,
    )

    # L2 Central Rear Gallery North Wall + INTERACTIVE DOOR #4 (`l2_rear_terrace_slide`) onto Rear Sky-Court!
    l2_bridge_north = [
        (2.55, 3.16), (0.76, 3.22), (-0.76, 3.22), (-2.55, 3.16),
    ]
    l2n_pts, l2n_zt, _ = add_planar_curtain_wall(
        bvh, l2_bridge_north, FLOOR_L2_Z - 0.01, CEIL_L2_BRIDGE_Z, bm_teal, bm_frame, bm_glass,
        opened_bays=(1,), transom_z=FLOOR_L2_Z + DOOR_HEIGHT_M - 0.02,
        add_teal=True, flip_normal=False, recess_depth=0.18,
    )
    # Interactive Door #4: Center sliding glass door (width 1.52 m, X in [-0.76, +0.76], Y = +3.22)
    d4_p0, d4_p1 = l2n_pts[1], l2n_pts[2]  # (+0.76, +3.22) -> (-0.76, +3.22)
    d4_n = (d4_p1 - d4_p0).cross(Z_AXIS).normalized()  # faces +Y out onto rear terrace!
    add_sliding_door(
        "l2_rear_terrace_slide", d4_p0, d4_p1,
        FLOOR_L2_Z, FLOOR_L2_Z + DOOR_HEIGHT_M - 0.04, d4_n,
        (l2n_pts[3] - l2n_pts[2]).normalized() * ((d4_p1 - d4_p0).length * 0.94),
        track_offset=-0.055,
    )

    # Sweeping vertical warm cedar louvers on L2 Left & Right front outer cheeks (8 blades each!)
    l2_louver_l = [(-8.28 + k * 0.152, -2.32 - 0.16 * math.sin(k * 0.40)) for k in range(8)]
    l2_louver_r = [( 8.28 - k * 0.152, -2.32 - 0.16 * math.sin(k * 0.40)) for k in range(8)]
    add_curved_louvers(bvh, bm_cedar, bm_frame, l2_louver_l, 5.10, FLOOR_L2_Z + 0.02, 6.45, yaw_deg=14.0)
    add_curved_louvers(bvh, bm_cedar, bm_frame, l2_louver_r, 5.10, FLOOR_L2_Z + 0.02, 6.45, yaw_deg=-14.0)

    for bm in (bm_teal, bm_frame, bm_glass, bm_cedar, bm_steel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("teal_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.5),
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("cedar_louvers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 4: Approach Steps, Foundation Plinth, Courtyard Stone & Planter, L2 Decks & Balustrades
# ---------------------------------------------------------------------------
def build_steps_plinth_decks_and_balustrades(shell_obj, mats):
    objs = []

    # 1. Buried Hillside Retaining Plinth (`foundation_plinth`, Z = -1.80 .. +0.26 m)
    #    Matches outer base silhouette of Tripo_Carved_Shell cleanly so hillside sites have zero float!
    bm_plinth = bmesh.new()
    plinth_ring = [
        (-8.10, -7.25), (-5.80, -7.75), (-2.60, -7.45), (0.00, -7.55),
        (2.60, -7.45), (5.80, -7.75), (8.10, -7.25),
        (8.95, -5.25), (8.60, -3.50), (7.15, -2.00), (7.30, 0.00),
        (6.75, 1.85), (5.35, 2.95), (3.90, 3.70), (3.70, 5.50),
        (2.65, 6.95), (0.00, 7.62), (-2.65, 6.95), (-3.70, 5.50),
        (-3.90, 3.70), (-5.35, 2.95), (-6.75, 1.85), (-7.30, 0.00),
        (-7.15, -2.00), (-8.60, -3.50), (-8.95, -5.25),
    ]
    sj.top_slab(bm_plinth, [Vector((x, y, 0.0)) for x, y in plinth_ring], 0.24, SKIRT_BOTTOM_Z, bevel=0.0)
    bmesh.ops.recalc_face_normals(bm_plinth, faces=bm_plinth.faces)
    objs.append(hst.link_mesh("foundation_plinth", bm_plinth, mats["dark_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.32))

    # 2. Front Arrival 3-Step Curved Travertine Cascade (`entry_steps`, risers <= 0.055 m!)
    #    Step 0 (0.155 m) sits proud of Exolune PATH_LIFT=0.15 m across X in [-2.65, +2.65]!
    bm_steps = bmesh.new()
    step_defs = [
        (2.70, -8.55, -7.90, 0.155, -0.30),
        (2.55, -8.00, -7.40, 0.210, -0.10),
        (2.42, -7.48, -6.92, 0.265,  0.04),
    ]
    for rx, y_front, y_back, z_top, z_bot in step_defs:
        pts_s = []
        for k in range(17):
            u = -1.0 + 2.0 * k / 16.0
            x = rx * u
            y = y_front + 0.24 * (u * u)
            pts_s.append(Vector((x, y, 0.0)))
        pts_s.append(Vector((rx, y_back, 0.0)))
        pts_s.append(Vector((-rx, y_back, 0.0)))
        sj.top_slab(bm_steps, pts_s, z_top, z_bot, bevel=0.010)
    bmesh.ops.recalc_face_normals(bm_steps, faces=bm_steps.faces)
    objs.append(hst.link_mesh("entry_steps", bm_steps, mats["patio_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.45))

    # 3. Travertine Front Foyer + Central Open-Sky Courtyard Paving (`courtyard_stone_deck`, Z = COURTYARD_Z)
    bm_stone = bmesh.new()
    foyer_court_poly = [
        (-2.85, -7.12), (2.85, -7.12), (3.55, -5.20), (3.15, -3.10),
        (2.60, -1.25), (2.55, 0.90), (1.75, 1.55), (-1.75, 1.55),
        (-2.55, 0.90), (-2.60, -1.25), (-3.15, -3.10), (-3.55, -5.20),
    ]
    sj.top_slab(bm_stone, [Vector((x, y, 0.0)) for x, y in foyer_court_poly], COURTYARD_Z, SHELL_SUBBASE_Z - 0.02, bevel=0.008)
    # Luminous circular LED floor ring in the front foyer (signature of shell_courtyard-clean.png!)
    bm_fled = bmesh.new()
    fcx, fcy = 0.0, -5.18
    segs = 48
    ri = [bm_fled.verts.new((fcx + 1.48 * math.cos(math.tau * k / segs),
                             fcy + 1.48 * math.sin(math.tau * k / segs), COURTYARD_Z + 0.005)) for k in range(segs)]
    ro = [bm_fled.verts.new((fcx + 1.60 * math.cos(math.tau * k / segs),
                             fcy + 1.60 * math.sin(math.tau * k / segs), COURTYARD_Z + 0.005)) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm_fled.faces.new((ri[k], ro[k], ro[kn], ri[kn]))
    bmesh.ops.recalc_face_normals(bm_fled, faces=bm_fled.faces)

    # 4. Raised Sculptural Stone Central Courtyard Botanical Planter Bed + Rich Soil Surface
    bm_kerb = bmesh.new()
    bm_soil = bmesh.new()
    p_outer = [Vector((COURT_CX + PLANTER_RX * math.cos(math.tau * k / 40),
                       COURT_CY + PLANTER_RY * math.sin(math.tau * k / 40), 0.0)) for k in range(40)]
    p_inner = [Vector((COURT_CX + (PLANTER_RX - 0.14) * math.cos(math.tau * k / 40),
                       COURT_CY + (PLANTER_RY - 0.14) * math.sin(math.tau * k / 40), 0.0)) for k in range(40)]
    # Swept annular stone bench/kerb around planter
    kerb_secs = []
    for po, pi in zip(p_outer, p_inner):
        kerb_secs.append([
            po + Z_AXIS * (COURTYARD_Z - 0.01),
            po + Z_AXIS * PLANTER_Z_TOP,
            pi + Z_AXIS * PLANTER_Z_TOP,
            pi + Z_AXIS * (COURTYARD_Z - 0.01),
        ])
    sj.sweep(bm_kerb, kerb_secs, loop=True)
    # Slightly domed dark botanical soil bed inside kerb (Exolune 3D ferns/flowers/grasses root here!)
    soil_top = [bm_soil.verts.new((p.x, p.y, PLANTER_Z_TOP - 0.04)) for p in p_inner]
    soil_ctr = bm_soil.verts.new((COURT_CX, COURT_CY, PLANTER_Z_TOP + 0.06))
    for k in range(40):
        kn = (k + 1) % 40
        bm_soil.faces.new((soil_ctr, soil_top[k], soil_top[kn]))
    for bm in (bm_stone, bm_kerb, bm_soil):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # 5. L2 Exterior Decks (Front Central Panoramic Balcony + Rear Open-Sky Courtyard Terrace)
    bm_l2deck = bmesh.new()
    # Front balcony deck wrapping around the front edge of the central oculus & entry arch brow
    front_balc_outer = [
        (-3.98, -2.90), (-3.55, -5.25), (-2.25, -6.22), (0.00, -6.52),
        (2.25, -6.22), (3.55, -5.25), (3.98, -2.90),
        (2.65, -2.85), (1.80, -3.65), (0.00, -3.95), (-1.80, -3.65), (-2.65, -2.85),
    ]
    sj.top_slab(bm_l2deck, [Vector((x, y, 0.0)) for x, y in front_balc_outer], DECK_L2_Z, DECK_L2_Z - 0.16, bevel=0.008)
    # Rear sheltered sky-court terrace deck (Y in [+3.18, +7.25])
    rear_deck_poly = [
        (-2.60, 3.18), (2.60, 3.18), (2.62, 5.45), (2.08, 6.62),
        (1.05, 7.18), (0.00, 7.30), (-1.05, 7.18), (-2.08, 6.62), (-2.62, 5.45),
    ]
    sj.top_slab(bm_l2deck, [Vector((x, y, 0.0)) for x, y in rear_deck_poly], DECK_L2_Z, DECK_L2_Z - 0.16, bevel=0.008)
    bmesh.ops.recalc_face_normals(bm_l2deck, faces=bm_l2deck.faces)

    # 6. Frameless Architectural Glass Balustrades + Brushed Steel Handrails (1:1 height = 1.05 m!)
    bm_bglass = bmesh.new()
    bm_bsteel = bmesh.new()

    def add_balustrade_curve(pts_xy, z_base, closed=False):
        pts = [Vector((float(x), float(y), z_base)) for x, y in pts_xy]
        n = len(pts)
        m = n if closed else n - 1
        # Base shoe + top cylindrical/beveled stainless handrail + planar glass panels
        shoe_secs, rail_secs = [], []
        for i in range(n):
            if closed:
                t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
            elif i == 0:
                t = (pts[1] - pts[0]).normalized()
            elif i == n - 1:
                t = (pts[-1] - pts[-2]).normalized()
            else:
                t = (pts[i + 1] - pts[i - 1]).normalized()
            no = t.cross(Z_AXIS).normalized()
            p = pts[i]
            shoe_secs.append([
                p - no * 0.028, p + no * 0.028,
                p + no * 0.028 + Z_AXIS * 0.085, p - no * 0.028 + Z_AXIS * 0.085,
            ])
            rc = p + Z_AXIS * BALUSTRADE_H
            rail_secs.append([
                rc - no * 0.022 - Z_AXIS * 0.018, rc + no * 0.022 - Z_AXIS * 0.018,
                rc + no * 0.022 + Z_AXIS * 0.018, rc - no * 0.022 + Z_AXIS * 0.018,
            ])
        sj.sweep(bm_bsteel, shoe_secs, loop=closed)
        sj.sweep(bm_bsteel, rail_secs, loop=closed)
        for i in range(m):
            j = (i + 1) % n
            p0, p1 = pts[i], pts[j]
            bm_bglass.faces.new((
                bm_bglass.verts.new(p0 + Z_AXIS * 0.075),
                bm_bglass.verts.new(p1 + Z_AXIS * 0.075),
                bm_bglass.verts.new(p1 + Z_AXIS * (BALUSTRADE_H - 0.015)),
                bm_bglass.verts.new(p0 + Z_AXIS * (BALUSTRADE_H - 0.015)),
            ))

    # L2 Front Balcony Curved Glass Balustrade (signature of shell_courtyard-clean.png!)
    balc_front_curve = [
        (-3.90, -2.94), (-3.45, -5.18), (-2.18, -6.12), (-1.08, -6.38),
        (0.00, -6.44), (1.08, -6.38), (2.18, -6.12), (3.45, -5.18), (3.90, -2.94),
    ]
    add_balustrade_curve(balc_front_curve, DECK_L2_Z, closed=False)
    # L2 Front Balcony Inner Oculus Guardrail (preventing falling into central courtyard from front balcony!)
    oculus_front_guard = [
        (-2.48, -2.92), (-1.75, -3.55), (-0.90, -3.82), (0.00, -3.90),
        (0.90, -3.82), (1.75, -3.55), (2.48, -2.92),
    ]
    add_balustrade_curve(oculus_front_guard, DECK_L2_Z, closed=False)

    for bm in (bm_bglass, bm_bsteel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        hst.link_mesh("courtyard_stone_deck", bm_stone, mats["patio_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.42),
        hst.link_mesh("foyer_floor_led_ring", bm_fled, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("courtyard_planter_kerb", bm_kerb, mats["patio_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("courtyard_planter_soil", bm_soil, mats["planter_soil"], smooth=True, sharp_deg=45.0, uv_scale=0.65),
        hst.link_mesh("l2_terrace_decks", bm_l2deck, mats["deck"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("balustrade_glass", bm_bglass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("balustrade_steel", bm_bsteel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 5: Interior Floors, Helical Staircase, LED Cove Rings, Kitchen Island & Built-In Bookcases
# ---------------------------------------------------------------------------
def build_spiral_stair(well, radius, z_bot, z_top, risers, start_deg, end_deg,
                       bm_oak, bm_steel, bm_glass, slab_depth=0.42):
    """True 1:1 open-riser oak/steel/glass helical staircase (20 risers @ 0.1655 m, guard = 1.02 m)."""
    r_in = 0.20
    r_out = radius - 0.085
    # Central satin-steel column
    res = bmesh.ops.create_cone(
        bm_steel, cap_ends=True, cap_tris=False, segments=20,
        radius1=0.11, radius2=0.11, depth=(z_top - z_bot) + 0.12,
    )
    bmesh.ops.transform(
        bm_steel,
        matrix=Matrix.Translation(well + Z_AXIS * (0.5 * (z_bot + z_top) - 0.06)),
        verts=res["verts"],
    )

    da = (end_deg - start_deg) / risers
    dz = (z_top - z_bot) / risers
    rail_pts = []
    for k in range(risers):
        a0 = start_deg + k * da
        a1 = a0 + da * 1.18  # slight architectural overlap
        z_tread = z_bot + (k + 1) * dz
        pts = [
            well + sj.polar(a0) * r_in,
            well + sj.polar(a0) * r_out,
            well + sj.polar(a1) * r_out,
            well + sj.polar(a1) * r_in,
        ]
        sj.top_slab(bm_oak, pts, z_tread, z_tread - 0.055, bevel=0.006)
        am = 0.5 * (a0 + a1)
        rail_pts.append(well + sj.polar(am) * (r_out - 0.025) + Z_AXIS * z_tread)

    # Helical outer steel stringer + stainless handrail (STAIR_GUARD_H = 1.02 m) + planar glass guard
    def sweep_tube(bm, pts, r_half):
        secs = []
        for i, p in enumerate(pts):
            t = (pts[min(len(pts) - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
            n = Vector((p.x - well.x, p.y - well.y, 0.0)).normalized()
            u = n.cross(t).normalized()
            secs.append([p + n * dn + u * du for dn, du in ((-r_half, -r_half), (r_half, -r_half), (r_half, r_half), (-r_half, r_half))])
        sj.sweep(bm, secs, loop=False)

    sweep_tube(bm_steel, [p - Z_AXIS * 0.05 for p in rail_pts], 0.026)
    sweep_tube(bm_steel, [p + Z_AXIS * STAIR_GUARD_H for p in rail_pts], 0.022)
    for p0, p1 in zip(rail_pts, rail_pts[1:]):
        bm_glass.faces.new((
            bm_glass.verts.new(p0 + Z_AXIS * 0.02),
            bm_glass.verts.new(p1 + Z_AXIS * 0.02),
            bm_glass.verts.new(p1 + Z_AXIS * (STAIR_GUARD_H - 0.02)),
            bm_glass.verts.new(p0 + Z_AXIS * (STAIR_GUARD_H - 0.02)),
        ))

    # Upper stairwell ring trim & landing guard around non-exit arc (exit is centered at end_deg = -10 deg!)
    sj.sweep(
        bm_oak,
        [[well + sj.polar(i * 10.0) * r + Z_AXIS * h
          for r, h in ((radius - 0.03, z_top - 0.005), (radius + 0.045, z_top - 0.005),
                       (radius + 0.045, z_top - slab_depth), (radius - 0.03, z_top - slab_depth))]
         for i in range(36)],
        loop=True,
    )
    # Guard arc along well rim from end_deg + 35 deg around to end_deg + 315 deg (leaving 80 deg wide exit!)
    g_angs = np.linspace(end_deg + 38.0, end_deg + 312.0, 22)
    g_pts = [well + sj.polar(a) * (radius + 0.015) + Z_AXIS * z_top for a in g_angs]
    sweep_tube(bm_steel, [p + Z_AXIS * 0.03 for p in g_pts], 0.022)
    sweep_tube(bm_steel, [p + Z_AXIS * STAIR_GUARD_H for p in g_pts], 0.022)
    for p0, p1 in zip(g_pts, g_pts[1:]):
        bm_glass.faces.new((
            bm_glass.verts.new(p0 + Z_AXIS * 0.04),
            bm_glass.verts.new(p1 + Z_AXIS * 0.04),
            bm_glass.verts.new(p1 + Z_AXIS * (STAIR_GUARD_H - 0.02)),
            bm_glass.verts.new(p0 + Z_AXIS * (STAIR_GUARD_H - 0.02)),
        ))


def add_stair_collision(tris, well, radius, z_bot, z_top, risers, start_deg, end_deg):
    def tread_sec(idx):
        return start_deg + (end_deg - start_deg) * (idx / risers), z_bot + (z_top - z_bot) * (idx / risers)

    def strip(points):
        for (a, b), (c, d) in zip(points, points[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                tris.append([[round(v, 3) for v in p] for p in tri])

    strip([[well + sj.polar(a) * r + Z_AXIS * z for r in (0.20, radius - 0.045)]
           for a, z in (tread_sec(k * 0.5) for k in range(2 * risers + 1))])
    # Smooth top landing collar bridging into L2 oak floor cleanly (stops at end_deg + 2 deg so ZERO overlap over upper treads!)
    strip([[well + sj.polar(a) * r + Z_AXIS * z_top for r in (0.20, radius + 0.08)]
           for a in np.linspace(end_deg - 52.0, end_deg + 2.0, 12)])


def add_ceiling_led_ring(bm_led, bm_oak, center_xyz, rx, ry, segs=44, with_medallion=True):
    cx, cy, cz = center_xyz
    if with_medallion:
        inner_m = [bm_oak.verts.new((cx + (rx - 0.08) * math.cos(math.tau * k / segs),
                                     cy + (ry - 0.08) * math.sin(math.tau * k / segs), cz)) for k in range(segs)]
        bm_oak.faces.new(list(reversed(inner_m)))
    ri = [bm_led.verts.new((cx + (rx - 0.06) * math.cos(math.tau * k / segs),
                            cy + (ry - 0.06) * math.sin(math.tau * k / segs), cz - 0.012)) for k in range(segs)]
    ro = [bm_led.verts.new((cx + (rx + 0.05) * math.cos(math.tau * k / segs),
                            cy + (ry + 0.05) * math.sin(math.tau * k / segs), cz - 0.012)) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm_led.faces.new((ri[k], ro[k], ro[kn], ri[kn]))


def build_interior_millwork(shell_obj, mats):
    objs = []

    # 1. Level 1 Interior Warm Oak Floor (U-wings + Rear Study Gallery, with central courtyard cutout!)
    bm_f1 = bmesh.new()
    l1_outer = [
        Vector((x, y, FLOOR_L1_Z)) for x, y in (
            (-8.55, -6.55), (-6.15, -7.25), (-3.25, -6.85), (-2.60, -5.20),
            (-2.60, -3.70), (2.60, -3.70), (2.60, -5.20), (3.25, -6.85),
            (6.15, -7.25), (8.55, -6.55), (8.70, -4.85), (8.25, -3.35),
            (6.90, -1.75), (7.02, 0.00), (6.50, 1.65), (5.00, 2.75),
            (3.62, 3.55), (3.45, 5.45), (2.45, 6.72), (0.00, 7.28),
            (-2.45, 6.72), (-3.45, 5.45), (-3.62, 3.55), (-5.00, 2.75),
            (-6.50, 1.65), (-7.02, 0.00), (-6.90, -1.75), (-8.25, -3.35), (-8.70, -4.85),
        )
    ]
    # Cut out the elliptical courtyard center (paved in travertine at COURTYARD_Z)
    l1_hole = [
        Vector((COURT_CX + (COURT_RX + 0.03) * math.cos(-math.tau * k / 36),
                COURT_CY + (COURT_RY + 0.03) * math.sin(-math.tau * k / 36), FLOOR_L1_Z))
        for k in range(36)
    ]
    floor_with_holes(bm_f1, l1_outer, holes=[l1_hole], skirt_depth=0.04)
    objs.append(hst.link_mesh("interior_l1_floor", bm_f1, mats["oak"], smooth=False, uv_scale=0.45))

    # 2. Level 2 Interior Warm Oak Floor (Twin L2 Suites + Rear Courtyard Bridge, with STAIR_WELL cutout!)
    bm_f2 = bmesh.new()
    l2_outer = [
        Vector((x, y, FLOOR_L2_Z)) for x, y in (
            (-8.55, -2.35), (-6.00, -2.85), (-2.42, -2.96), (-2.34, -0.35),
            (-2.22, 0.90), (-1.40, 1.20), (0.00, 1.28), (1.40, 1.20),
            (2.22, 0.90), (2.34, -0.35), (2.42, -2.96), (6.00, -2.85),
            (8.55, -2.35), (9.05, 0.00), (8.45, 2.25), (6.05, 2.82),
            (3.25, 3.12), (2.50, 3.24), (-2.50, 3.24), (-3.25, 3.12),
            (-6.05, 2.82), (-8.45, 2.25), (-9.05, 0.00),
        )
    ]
    l2_stair_hole = [
        STAIR_WELL + sj.polar(-k * 10.0) * (STAIR_RADIUS - 0.02) + Z_AXIS * FLOOR_L2_Z
        for k in range(36)
    ]
    floor_with_holes(bm_f2, l2_outer, holes=[l2_stair_hole], skirt_depth=0.14)
    objs.append(hst.link_mesh("interior_l2_floor", bm_f2, mats["oak"], smooth=False, uv_scale=0.45))

    # 3. Glowing Circular Recessed LED Ceiling Rings (signature of shell_courtyard-clean.png!)
    bm_cled = bmesh.new()
    bm_coak = bmesh.new()
    # L1: left lounge, front foyer atrium, right dining, rear study gallery
    add_ceiling_led_ring(bm_cled, bm_coak, (-5.65, -5.35, CEIL_L1_Z - 0.02), 1.45, 1.15)
    add_ceiling_led_ring(bm_cled, bm_coak, ( 0.00, -5.18, CEIL_L1_Z + 0.04), 1.65, 1.45)
    add_ceiling_led_ring(bm_cled, bm_coak, ( 5.65, -5.35, CEIL_L1_Z - 0.02), 1.45, 1.15)
    add_ceiling_led_ring(bm_cled, bm_coak, ( 0.00,  4.45, CEIL_L1_Z - 0.02), 1.55, 1.35)
    # L2: left master bedroom dome, central sky oculus glowing halo, right upper lounge dome!
    add_ceiling_led_ring(bm_cled, bm_coak, (-5.80, -0.35, CEIL_L2_Z - 0.02), 1.55, 1.25)
    add_ceiling_led_ring(bm_cled, bm_coak, ( 5.80, -0.35, CEIL_L2_Z - 0.02), 1.55, 1.25)
    add_ceiling_led_ring(bm_cled, bm_coak, (COURT_CX, COURT_CY, CEIL_L2_BRIDGE_Z - 0.01),
                         OCULUS_R_IN + 0.14, OCULUS_R_IN + 0.14, segs=56, with_medallion=False)
    for bm_c in (bm_cled, bm_coak):
        bm_c.normal_update()
        for f in bm_c.faces:
            if f.normal.z > 0.0:
                f.normal_flip()
    objs.append(hst.link_mesh("ceiling_led_halos", bm_cled, mats["led"], smooth=False, uv_scale=1.0))
    objs.append(hst.link_mesh("ceiling_oak_medallions", bm_coak, mats["oak"], smooth=False, uv_scale=0.45))

    # 4. Open-Riser Oak/Steel/Glass Helical Staircase (20 risers @ 0.1655 m!)
    bm_st_oak, bm_st_steel, bm_st_glass = bmesh.new(), bmesh.new(), bmesh.new()
    build_spiral_stair(
        STAIR_WELL, STAIR_RADIUS, FLOOR_L1_Z, FLOOR_L2_Z, STAIR_RISERS, STAIR_START_DEG, STAIR_END_DEG,
        bm_st_oak, bm_st_steel, bm_st_glass, slab_depth=(FLOOR_L2_Z - CEIL_L1_Z) + 0.01,
    )

    # 5. Built-In True 1:1 Architectural Kitchen Island (Right Wing, counter top = FLOOR_L1_Z + 0.910 m!)
    bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    ki_x, ki_y = KITCHEN_ISLAND_XY
    ki_c = Vector((ki_x, ki_y, FLOOR_L1_Z + KITCHEN_COUNTER_H - 0.931))
    ki_rot = Matrix.Rotation(math.radians(KITCHEN_ISLAND_YAW), 4, "Z")
    sj.worktop(bm_ki_st, bm_ki_oak, bm_ki_ch, bm_ki_ck, ki_c, ki_rot)
    for sx in np.linspace(-1.08, 1.08, 18):
        loc = Vector((ki_x, ki_y, FLOOR_L1_Z)) + ki_rot @ Vector((sx, -0.425, 0.435))
        add_box(bm_ki_oak, loc, (0.042, 0.025, 0.85), ki_rot)
    for side in (-1, 1):
        loc = Vector((ki_x, ki_y, FLOOR_L1_Z)) + ki_rot @ Vector((side * 1.172, -0.05, 0.445))
        add_box(bm_ki_st, loc, (0.052, 0.974, 0.89), ki_rot)

    # 6. Built-In Backlit Warm Oak Bookcases (matching glowing shelf walls in shell_courtyard-clean.png!)
    bm_bc_oak, bm_bc_led, bm_bc_fr = bmesh.new(), bmesh.new(), bmesh.new()
    for _name, fz, cx, cy, yaw_deg, width, depth, height, shelves in BOOKCASE_SPECS:
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, fz))
        add_box(bm_bc_oak, base + rot @ Vector((0.0, depth * 0.46, 0.5 * height)), (width, 0.032, height), rot)
        for ux in (-0.5 * width + 0.02, -0.17 * width, 0.17 * width, 0.5 * width - 0.02):
            add_box(bm_bc_oak, base + rot @ Vector((ux, 0.0, 0.5 * height)), (0.038, depth, height), rot)
        for s_idx in range(shelves + 1):
            zh = 0.04 + s_idx * (height - 0.08) / shelves
            add_box(bm_bc_oak, base + rot @ Vector((0.0, 0.0, zh)), (width, depth, 0.036), rot)
            if 1 <= s_idx <= shelves:
                p0 = base + rot @ Vector((-0.46 * width, depth * 0.34, zh - 0.024))
                p1 = base + rot @ Vector(( 0.46 * width, depth * 0.34, zh - 0.024))
                hst.add_beam(bm_bc_led, p0, p1, 0.008, 0.006)
        add_box(bm_bc_fr, base + rot @ Vector((0.0, -0.02, 0.02)), (width - 0.02, depth - 0.06, 0.04), rot)

    # 7. Wave-Fold Sheer Linen Curtains tucked neatly behind glazing jambs (L1 & L2)
    bm_curt = bmesh.new()
    for cx, cy, z0, z1, yaw_d, w_c in [
        (-6.85, -6.18, FLOOR_L1_Z + 0.03, CEIL_L1_Z - 0.06,  14.0, 0.54),
        (-3.65, -6.12, FLOOR_L1_Z + 0.03, CEIL_L1_Z - 0.06, -12.0, 0.54),
        ( 3.65, -6.12, FLOOR_L1_Z + 0.03, CEIL_L1_Z - 0.06,  12.0, 0.54),
        ( 6.85, -6.18, FLOOR_L1_Z + 0.03, CEIL_L1_Z - 0.06, -14.0, 0.54),
        (-6.78, -2.18, FLOOR_L2_Z + 0.03, CEIL_L2_BRIDGE_Z - 0.08,  12.0, 0.52),
        ( 6.78, -2.18, FLOOR_L2_Z + 0.03, CEIL_L2_BRIDGE_Z - 0.08, -12.0, 0.52),
    ]:
        c_rot = Matrix.Rotation(math.radians(yaw_d), 4, "Z")
        nu, nz = 20, 7
        cgrid = []
        for iz in range(nz):
            fz_t = iz / (nz - 1)
            zv = z0 + fz_t * (z1 - z0)
            row = []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = (fu - 0.5) * w_c
                ly = 0.038 * math.sin(fu * math.tau * 3.0) * (0.60 + 0.40 * (1.0 - fz_t))
                row.append(bm_curt.verts.new(Vector((cx, cy, zv)) + c_rot @ Vector((lx, ly, 0.0))))
            cgrid.append(row)
        for iz in range(nz - 1):
            for iu in range(nu - 1):
                bm_curt.faces.new((cgrid[iz][iu], cgrid[iz][iu + 1], cgrid[iz + 1][iu + 1], cgrid[iz + 1][iu]))

    for bm in (bm_st_oak, bm_st_steel, bm_st_glass, bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck,
               bm_bc_oak, bm_bc_led, bm_bc_fr, bm_curt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        hst.link_mesh("staircase_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("staircase_steel", bm_st_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("staircase_glass", bm_st_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("kitchen_island_oak", bm_ki_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("kitchen_island_stone", bm_ki_st, mats["counter"], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        hst.link_mesh("kitchen_sink_faucet", bm_ki_ch, mats["steel"], smooth=True, sharp_deg=45.0, uv_scale=1.0),
        hst.link_mesh("kitchen_cooktop_backing", bm_ki_ck, mats["cooktop"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_builtin_oak", bm_bc_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("interior_shelf_leds", bm_bc_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_shelf_plinth", bm_bc_fr, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_linen_curtains", bm_curt, mats["linen"], smooth=True, sharp_deg=65.0, uv_scale=1.2),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 6: Walkable 2-Storey Collision (`collision.json`) + `walk_spec.json`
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

    # Walkable horizontal decks, steps, and interior oak floors across L1 & L2!
    for name in ("entry_steps", "courtyard_stone_deck", "interior_l1_floor", "interior_l2_floor", "l2_terrace_decks"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    # Smooth helical walkable ramp connecting L1 -> L2 cleanly!
    add_stair_collision(walk_tris, STAIR_WELL, STAIR_RADIUS, FLOOR_L1_Z, FLOOR_L2_Z, STAIR_RISERS, STAIR_START_DEG, STAIR_END_DEG)

    # Wall collision: closed glazing, balustrades, stair glass, planter kerb, kitchen island, louvers, bookcases
    for name in (
        "architectural_glass", "balustrade_glass", "staircase_glass",
        "courtyard_planter_kerb", "kitchen_island_oak", "cedar_louvers", "interior_builtin_oak",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45)

    # Decimated shell vertical walls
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
    add_mesh_tris(dup, wall_tris, nz_max=0.55)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Emit walk_spec.json with bidirectional routes across L1, courtyard, spiral stair, L2 & terraces + all 4 doors!
    def stair_pts(well, r, z0, z1, a0, a1, steps=32):
        pts = []
        for k in range(steps + 1):
            t = k / steps
            a = math.radians(a0 + (a1 - a0) * t)
            pts.append([round(well.x + r * math.cos(a), 3), round(well.y + r * math.sin(a), 3), round(z0 + (z1 - z0) * t, 3)])
        return pts

    def polar_pt(well, r, deg, z):
        a = math.radians(deg)
        return [round(well.x + r * math.cos(a), 3), round(well.y + r * math.sin(a), 3), round(z, 3)]

    cz, f1, d2, f2 = COURTYARD_Z, FLOOR_L1_Z, DECK_L2_Z, FLOOR_L2_Z
    # Route 1: Front arrival steps -> main_entry -> foyer -> L1 Left Living -> Spiral Stair -> L2 Master -> Front Balcony -> Rear Bridge -> Rear Sky Terrace!
    route_l1_to_l2 = [
        [ 0.00, -8.30, 0.155],    # Step 0 welcome apron (proud of 0.14 m street)
        [ 0.00, -7.75, 0.210],    # Step 1
        [ 0.00, -7.25, 0.265],    # Step 2
        [ 0.00, -6.95, cz],       # Entry threshold
        [ 0.00, -6.00, cz],       # Straight through opened main_entry door!
        [ 0.00, -4.95, cz],       # Center of glowing foyer ring
        [-2.85, -4.75, f1],       # Enter L1 Left Living Wing
        [-4.25, -4.15, f1],       # Through living lounge clearance corridor
        [-4.20, -1.95, f1],       # Approach spiral staircase from South
        polar_pt(STAIR_WELL, 1.44, STAIR_START_DEG + 16.0, f1),
        polar_pt(STAIR_WELL, 0.72, STAIR_START_DEG + 12.0, f1),
        *stair_pts(STAIR_WELL, 0.70, f1, f2, STAIR_START_DEG, STAIR_END_DEG, steps=32),
        polar_pt(STAIR_WELL, 0.78, STAIR_END_DEG - 18.0, f2),
        polar_pt(STAIR_WELL, 1.46, STAIR_END_DEG - 20.0, f2),  # Clear L2 exit dead-center between -58 and -4.5 deg!
        [-3.12, -1.55, f2],       # Line up dead-center with L2 front terrace sliding door!
        [-3.17, -2.91, f2],       # Through opened l2_front_terrace_slide!
        [-2.75, -4.35, d2],       # Out onto L2 panoramic front balcony (wide clear of balustrade)!
        [ 0.00, -5.20, d2],       # Center of L2 front balcony overlooking neighborhood & oculus
        [-2.75, -4.35, d2],       # Back to L2 front terrace door
        [-3.17, -2.91, f2],       # Back inside L2 West Gallery
        [-2.95, -0.80, f2],
        [-2.82,  0.85, f2],       # Clean corridor between stair well (-3.17) & oculus glass (-2.28)
        [-2.70,  1.95, f2],       # Enter L2 Rear Courtyard Gallery Bridge
        [ 0.00,  2.15, f2],       # Center of L2 Rear Bridge overlooking sky oculus
        [ 0.00,  3.22, f2],       # Straight through opened l2_rear_terrace_slide!
        [ 0.00,  4.85, d2],       # Out onto L2 Rear Sheltered Sky-Court Terrace!
    ]

    # Route 2: Front entry -> foyer -> Courtyard Sliding Door -> Open-Sky Planted Courtyard -> back -> Right Dining/Kitchen & Rear Study!
    route_courtyard_and_wings = [
        [ 0.00, -8.30, 0.155],
        [ 0.00, -7.75, 0.210],
        [ 0.00, -7.25, 0.265],
        [ 0.00, -6.95, cz],
        [ 0.00, -5.60, cz],
        [ 0.00, -4.30, cz],       # Approach courtyard_south_slide from foyer
        [ 0.00, -3.53, cz],       # Straight through opened courtyard_south_slide!
        [ 0.00, -2.92, cz],       # Inside open-sky planted courtyard perimeter walkway!
        [ 0.00, -4.40, cz],       # Back into front foyer
        [ 2.85, -4.60, f1],       # Enter L1 Right Dining & Kitchen Wing
        [ 3.65, -3.45, f1],       # Wide aisle between dining table & courtyard glass
        [ 3.45, -1.25, f1],       # Wide aisle between kitchen island & courtyard glass
        [ 3.35,  0.95, f1],       # Sweep cleanly into Rear Study Gallery
        [ 2.55,  2.35, f1],       # Dead center of rear arched gallery portal!
        [ 1.75,  3.25, f1],       # Smooth entry into Rear Study Pavilion
        [ 0.00,  3.65, f1],       # Center of Rear Study Pavilion!
    ]

    walk_spec = {
        "id": "shell_courtyard",
        "routes": [
            {"name": "l1_to_l2_and_terraces", "points": route_l1_to_l2},
            {"name": "courtyard_and_l1_wings", "points": route_courtyard_and_wings},
        ],
        "door_checks": [
            {"name": "main_entry",             "from": [ 0.00, -7.75, 0.210], "to": [ 0.00, -5.75, cz]},
            {"name": "courtyard_south_slide",  "from": [ 0.00, -4.45, cz],    "to": [ 0.00, -2.85, cz]},
            {"name": "l2_front_terrace_slide", "from": [-3.17, -1.80, f2],    "to": [-2.95, -4.25, d2]},
            {"name": "l2_rear_terrace_slide",  "from": [ 0.00,  2.15, f2],    "to": [ 0.00,  4.50, d2]},
        ],
        "barriers": [
            {"name": "l1_left_front_glass",   "from": [-5.25, -7.80, f1], "to": [-5.25, -5.80, f1]},
            {"name": "l1_right_front_glass",  "from": [ 5.25, -7.80, f1], "to": [ 5.25, -5.80, f1]},
            {"name": "l1_courtyard_east",     "from": [ 3.20, -1.25, f1], "to": [ 1.40, -1.25, cz]},
            {"name": "l1_rear_window",        "from": [ 0.00,  6.10, f1], "to": [ 0.00,  8.10, f1]},
            {"name": "l2_front_balustrade",   "from": [ 0.00, -5.40, d2], "to": [ 0.00, -7.40, d2]},
            {"name": "l2_oculus_guard",       "from": [ 0.00, -4.80, d2], "to": [ 0.00, -2.80, d2]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 7: Zero-Conflict UV1 Packing & Cycles OPTIX GI Lightmap Bake (GPU Lock!)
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
            island_margin=0.0012, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
        )
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")

        for shape, margin in [
            ("CONCAVE", 0.0022), ("CONCAVE", 0.0028),
            ("CONVEX", 0.0028), ("AABB", 0.0032), ("AABB", 0.0044),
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


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=144):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="c1-courtyard"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=64.0)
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

        print("BAKE 3/3: Cycles Warm 2-Storey Courtyard & LED Cove GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        for lname, loc, energy, radius in [
            ("_BL_L1_Foyer",    ( 0.00, -5.18, CEIL_L1_Z - 0.30), 420, 0.85),
            ("_BL_L1_Lounge",   (-5.65, -5.35, CEIL_L1_Z - 0.35), 420, 0.75),
            ("_BL_L1_LoungeB",  (-5.10, -1.50, CEIL_L1_Z - 0.40), 280, 0.65),
            ("_BL_L1_Dining",   ( 5.65, -5.35, CEIL_L1_Z - 0.35), 440, 0.75),
            ("_BL_L1_Kitchen",  ( 5.05, -0.55, CEIL_L1_Z - 0.38), 340, 0.65),
            ("_BL_L1_Study",    ( 0.00,  4.45, CEIL_L1_Z - 0.35), 390, 0.75),
            ("_BL_L1_Stair",    (-4.55,  0.65, CEIL_L1_Z - 0.35), 240, 0.55),
            ("_BL_Court",       ( 0.00, -1.25, COURTYARD_Z + 1.15), 180, 0.80),
            ("_BL_L2_Master",   (-5.80, -0.35, CEIL_L2_Z - 0.38), 460, 0.80),
            ("_BL_L2_Lounge",   ( 5.80, -0.35, CEIL_L2_Z - 0.38), 460, 0.80),
            ("_BL_L2_Bridge",   ( 0.00,  2.15, CEIL_L2_BRIDGE_Z - 0.36), 340, 0.65),
            ("_BL_L2_FrontB",   ( 0.00, -4.90, CEIL_L2_BRIDGE_Z - 0.45), 220, 0.75),
            ("_BL_L2_RearT",    ( 0.00,  5.00, DECK_L2_Z + 1.40), 140, 0.80),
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
    p.add_argument("--bake-samples", type=int, default=144)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_courtyard_materials(a.scans)

    shell, features = build_tripo_hollow_shell(a.tripo, mats)
    pv_objs, laminate = build_4dome_pv_laminate(shell, features, mats)
    ext_objs, door_records = build_glazing_louvers_and_doors(shell, mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    site_objs = build_steps_plinth_decks_and_balustrades(shell, mats)
    int_objs = build_interior_millwork(shell, mats)

    # CRITICAL: keep Tripo_Carved_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, *ext_objs, *site_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "shell_courtyard"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"TRIPO-ARCH shell_courtyard: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()}",
        flush=True,
    )

    if total_tris >= 58000:
        raise ValueError(f"Fitted architecture exceeds LOD0 target ({total_tris} >= 58000)")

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
        "id": "shell_courtyard",
        "kind": "courtyard_habitat",
        "floors": 2,
        "backend": "Tripo H3.1 HD OpenVDB hollow shell + CAD architectural millwork + CC0 instanced prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": hst.sha256_file(a.tripo),
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], 0.0]],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": 1, "handle": 2},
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
