"""AAA sculptural architectural shell, bullwheel drive & CAD millwork generator for `cable_station`
("Cable Car Station", Lot E2, 4 city instances, 22.00 x 19.53 x 10.88 m).

Architecture Layer (Layer 1 of 3):
  - Anchored to the verified Tripo H3.1 draft (`cable-station-862420d4/model.glb`, SHA-256 verified)
    and faithful to `cable_station-clean.png` while strictly honoring `settlement.py` cable contracts:
      * Exact ground datum `lo[2] = 0.000` (NO buried plinth!), `hi[2] = 10.88 m` -> bullwheel groove
        sits dead-on at `Z = 5.440 m` (`0.50 * dz`).
      * Exact footprint `dx = 22.00 m` (`X in [-11.00, +11.00]`) -> `half = 3.960 m` (`0.18 * dx`),
        twin cables anchor at `(0.0, +/-3.960, 5.440)`.
      * Exact `dy = 19.53 m` (`Y in [-9.77, +9.76]`), pedestrian entrance at `-Y` (`[0.0, -9.77, 0.0]`).
      * BOTH-DIRECTION (`+X` and `-X`) cable clearance: curved glazed waiting lounge on `-X` caps
        cleanly at `Z <= 4.53 m` (`>= 0.90 m` below `Z = 5.44 m` cables), while the sweeping PV dome
        canopy soffit arches overhead at `Z >= 6.85 m` (`>= 1.40 m` above `5.44 m` cables), and the
        ribbon arch legs & Voronoi spandrels stay outside `|Y| >= 5.30 m` at cable height.
  - Builds a Class-A monolithic OpenVDB ivory ceramic shell (`Tripo_Carved_Shell`, `components == 1`,
    `nonmanifold_edges == 0`, faired via `shell_finish`), deep Exolune teal inner arch & buttress
    linings, slatted warm oak canopy soffit with concentric glowing warm LED cove rings (`role=6`),
    and signature Voronoi-perforated golden timber spandrel webs.
  - Fits coupled doubly curved blue photovoltaic laminates (`solar_pv_arrays` + `solar_pv_frames`)
    via immutable `roof_laminate.py` on both the main cantilevered dome and lower `-X` lounge dome,
    with zero LOD breakthrough across all 5 CITYLIB1 LODs.
  - Builds the monumental centered yellow-gold spoked drive bullwheel (`R = 3.960 m`, `Z = 5.440 m`),
    ribbed teal steel drive column, brushed-steel machinery pedestal with floor LED ring, recessed
    service hatches (`role=21`) & cyan gauges (`role=20`), and twin cantilevered brushed-steel
    roller-battery guide arms extending symmetrically toward BOTH `+X` and `-X` at `Y = +/-3.96 m`.
  - Builds 4 curved glowing front entry steps (`max_riser = 0.1625 m <= 0.165 m`, first step
    `0.1625 m >= 0.150 m` street lift), level concrete boarding plaza (`Z = 0.650 m`), brushed-steel
    queue stanchions & rails, frameless glass + warm brass balustrades, glowing cyan departure totem
    (`role=20`), curved glazed waiting lounge (`X in [-10.6, -2.8]`, warm oak floor, circular ceiling
    LED halos, vertical cedar slat accent walls, built-in backlit oak bookshelves, curved concierge
    counter), and 2 interactive `CITYDOR1` sliding glazed doors (`lounge_south_door`, `lounge_north_door`).
  - Exports walkable `collision.json`, `walk_spec.json` (`instances: [0, 1, 3]`, `prepend_access: true`),
    `doors.json`, `doors/*.glb`, 0-conflict UV1 Cycles OPTIX GI lightmap (`lightmap.png`, acquiring
    shared `.gpu.lock`), `master.blend`, `master.glb`, and `source.json`.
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

RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/cable_station/tripo-out/cable-station-862420d4/model.glb"
)
EXPECTED_TRIPO_SHA = "191fd0af800b9e46724ab65ab7b9bcddd7eabc2f7126664ede4fc4f93790f0e7"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# Strict `settlement.py` & Human-Scale Datums (metres, local +Z up, front = -Y)
# ---------------------------------------------------------------------------
TARGET_X_MIN = -11.000
TARGET_X_MAX = +11.000        # dx = 22.000 m -> cable half-gauge = 0.18 * 22.00 = 3.960 m!
TARGET_Y_MIN = -9.770
TARGET_Y_MAX = +9.760         # dy = 19.530 m -> entrance_z_up = [0.0, -9.77, 0.0]
TARGET_Z_MIN = 0.000          # Exact ground datum (NO buried plinth!)
TARGET_Z_MAX = 10.880         # dz = 10.880 m -> bullwheel groove = 0.50 * 10.88 = 5.440 m!

BULLWHEEL_Z = 5.440
BULLWHEEL_R = 3.960           # Twin cables tangent dead-on at Y = +/-3.960 m, Z = 5.440 m!
PRIMARY_ENTRY_XY = (0.0, -9.770)

# Floor & ceiling datums (1:1 human scale, Walker::Eye = 1.68 m)
STEP_LEVELS = (0.1625, 0.3250, 0.4875, 0.6500)  # 4 crisp risers @ 0.1625 m <= 0.165 m, Step 0 >= 0.150 m!
DECK_Z = 0.650                # Level concrete boarding plaza
LOUNGE_FLOOR_Z = 0.660        # Warm oak interior lounge floor (10 mm architectural threshold!)
LOUNGE_CEIL_Z = 3.640         # 2.98 m generous clear interior ceiling height!
LOUNGE_ROOF_MAX_Z = 4.460     # Caps strictly <= 4.55 m even with PV laminate (>= 0.90 m below 5.44 m cables!)

CANOPY_SOFFIT_MIN_Z = 6.840   # >= 1.40 m clear above 5.44 m cables in BOTH +X and -X directions!
CANOPY_SOFFIT_APEX_Z = 7.780
CANOPY_TOP_RIM_Z = 7.140      # Razor-sleek 0.30 m aerodynamic lip so curved blue PV dome sweeps all the way down!
CANOPY_TOP_APEX_Z = 9.850

DOOR_HEIGHT_M = 2.32
DOOR_HANDLE_H = 1.05
BALUSTRADE_H = 1.05

SDF_VOXEL_M = 0.056
SHELL_TRI_TARGET = 21500

# Shared built-in lounge bookcase & concierge specs (imported by assemble_cable_station.py)
# (name, floor_z, cx, cy, yaw_deg, width, depth, height, shelves)
BOOKCASE_SPECS = [
    ("lounge_west_south", LOUNGE_FLOOR_Z, -9.28, -0.95, -86.0, 1.85, 0.36, 2.58, 5),
    ("lounge_west_north", LOUNGE_FLOOR_Z, -9.28, +1.05, -94.0, 1.85, 0.36, 2.58, 5),
    ("lounge_core_back",  LOUNGE_FLOOR_Z, -5.85, +6.95, 162.0, 2.00, 0.36, 2.54, 5),
]
CONCIERGE_DESK_XY = (-5.75, +0.05)
CONCIERGE_DESK_YAW = -90.0    # Faces +X toward boarding doors and central lounge gallery!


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
def gpu_lock(lock_path: Path = None, owner: str = "e2-cable-station", poll_s: float = 3.0):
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


def add_cylinder(bm: bmesh.types.BMesh, center, radius1, radius2, depth, segs=32, rot=None):
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius1, radius2=radius2, depth=depth,
    )
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_tube_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, radius: float, segs: int = 10):
    d = p1 - p0
    ln = d.length
    if ln < 1e-5:
        return
    q = d.normalized().to_track_quat("Z", "X").to_matrix().to_4x4()
    add_cylinder(bm, 0.5 * (p0 + p1), radius, radius, ln, segs=segs, rot=q)


def make_extruded_poly(name: str, pts_xy, z0: float, z1: float):
    bm = bmesh.new()
    bot = [bm.verts.new((float(x), float(y), float(z0))) for x, y in pts_xy]
    top = [bm.verts.new((float(x), float(y), float(z1))) for x, y in pts_xy]
    n = len(pts_xy)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    return bmesh_to_obj(name, bm)


def make_swept_tube(name: str, sections, closed_loop: bool = False):
    bm = bmesh.new()
    sj.sweep(bm, sections, loop=closed_loop, closed=True, cap=not closed_loop)
    return bmesh_to_obj(name, bm)


def floor_slab(bm: bmesh.types.BMesh, perimeter, z_top: float, z_bot: float):
    loops = [[Vector((p[0], p[1], z_top)) for p in perimeter]]
    verts_top = [bm.verts.new(p) for p in loops[0]]
    verts_bot = [bm.verts.new(Vector((p[0], p[1], z_bot))) for p in perimeter]
    for tri in tessellate_polygon(loops):
        face = bm.faces.new([verts_top[i] for i in tri])
        face.normal_update()
        if face.normal.z < 0:
            face.normal_flip()
    for tri in tessellate_polygon(loops):
        face = bm.faces.new([verts_bot[i] for i in reversed(tri)])
        face.normal_update()
        if face.normal.z > 0:
            face.normal_flip()
    sj.connect(bm, verts_bot, verts_top, loop=True)


def ray_z(bvh: BVHTree, x: float, y: float, z0: float, dz: float, dist: float = 8.0):
    hit = bvh.ray_cast(Vector((x, y, z0)), Vector((0.0, 0.0, dz)), dist)[0]
    return float(hit.z) if hit is not None else None


def build_station_materials(scans: Path):
    """Calibrated 2K Poly Haven CC0 architectural & industrial transit materials (0 Tripo atlases)."""
    mats = hst.build_materials(scans)
    # Sculptural ivory ceramic (used ONLY by Tripo_Carved_Shell for CITYLIB1 PV support isolation!)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.945, 0.918, 0.875), rough=0.38, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.036, tex_mix=0.09,
    )
    # Deep Exolune signature architectural teal (ribbon arch soffit, buttress inlay, drive column)
    mats["teal"] = hst.make_pbr_material(
        "arch_shell_teal", "teal", tint=(0.048, 0.195, 0.205), rough=0.40, metal=0.10,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.14, tex_mix=0.24,
    )
    # Deep industrial satin teal steel for the monumental drive column
    mats["drive_teal"] = hst.make_pbr_material(
        "drive_column_teal", "teal", tint=(0.068, 0.225, 0.235), rough=0.32, metal=0.68,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.38,
    )
    # Iconic saffron-gold painted steel for the massive horizontal spoked drive bullwheel
    mats["bullwheel_gold"] = hst.make_pbr_material(
        "bullwheel_gold", "bronze", tint=(0.88, 0.56, 0.07), rough=0.28, metal=0.66,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.35,
    )
    # Warm brushed architectural brass for balustrades, clips & trims
    mats["brass"] = hst.make_pbr_material(
        "arch_brass", "bronze", tint=(0.82, 0.64, 0.28), rough=0.24, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.30,
    )
    # Smooth pale architectural cast concrete for boarding plaza & curved entry steps
    mats["concrete"] = hst.make_pbr_material(
        "boarding_concrete", "stone", tint=(0.82, 0.79, 0.74), rough=0.54, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.24, tex_mix=0.44,
    )
    # Industrial charcoal brushed steel for machinery pedestal base, coffer drum & sheave liners
    mats["machinery_grey"] = hst.make_pbr_material(
        "machinery_steel", "satin_metal", tint=(0.24, 0.27, 0.29), rough=0.36, metal=0.84,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.42,
    )
    # Satin structural titanium-steel for roller-battery arms, stanchions & hardware
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.56, 0.59, 0.62), rough=0.26, metal=0.94,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.38,
    )
    # Warm slatted oak canopy soffit & cedar vertical accent slats (role=23 slatted_timber)
    mats["slatted_oak"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.82, 0.53, 0.24), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.36, tex_mix=0.78,
    )
    # Warm golden honey timber for Voronoi spandrel ribs
    mats["voronoi_gold"] = hst.make_pbr_material(
        "voronoi_timber", "timber", tint=(0.86, 0.58, 0.22), rough=0.40, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.30, tex_mix=0.70,
    )
    # Warm honey-oak interior flooring, concierge counter & backlit bookcases
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.82, 0.62, 0.39), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.26, tex_mix=0.64,
    )
    # Warm golden glowing LED cove rings & step nosing strips (role=6 light)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.84, 0.50), rough=0.18, metal=0.0,
        emission=(1.0, 0.65, 0.22), emission_strength=12.5,
    )
    # Glowing cyan transit route/departure display & mechanical telemetry screens (role=20 control_screen)
    mats["screen"] = hst.make_pbr_material(
        "control_screen", "control_screen", tint=(0.02, 0.14, 0.17), rough=0.18, metal=0.05,
        emission=(0.10, 0.66, 0.62), emission_strength=2.8,
    )
    # Manufactured brushed service access hatches on machinery pedestal (role=21 service_panel)
    mats["service"] = hst.make_pbr_material(
        "service_panel", "service_panel", tint=(0.44, 0.48, 0.50), rough=0.36, metal=0.78,
    )
    # Dark architectural bronze mullions & frames
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.072, 0.082, 0.088), rough=0.28, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.40,
    )
    # Clear architectural glazing (role=28 arch_glass)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.80, 0.92, 0.91), rough=0.025, metal=0.0,
        alpha=0.15, ior=1.52,
    )
    # Curved monocrystalline blue photovoltaic laminate (role=3 solar)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.014, 0.064, 0.168), rough=0.19, metal=0.36,
    )
    return mats


def fair_station_skin(mesh):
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
# Parametric Surface Evaluators (shared across Shell, Teal Inlay, PV, Glazing, Voronoi)
# ---------------------------------------------------------------------------
def canopy_u(x: float, y: float) -> float:
    """Normalized radial coordinate u <= 1.0 on the sweeping cantilevered ellipsoidal dome canopy."""
    xc = 2.05
    rx = 8.95 if x >= xc else 7.35   # East edge hits +11.00 m exact; West flows smoothly into ribbon arch at -5.30!
    ry = 8.55
    return math.hypot((x - xc) / rx, y / ry)


def canopy_top_z(x: float, y: float) -> float:
    u = min(1.0, canopy_u(x, y))
    # Pure C2 parabolic dome cap (normal.z >= 0.85 all the way to u=1.0 -> blue PV sweeps right down to sleek rim!)
    return CANOPY_TOP_RIM_Z + (CANOPY_TOP_APEX_Z - CANOPY_TOP_RIM_Z) * (1.0 - u * u)


def canopy_bot_z(x: float, y: float) -> float:
    u = min(1.0, canopy_u(x, y))
    return CANOPY_SOFFIT_MIN_Z + (CANOPY_SOFFIT_APEX_Z - CANOPY_SOFFIT_MIN_Z) * (1.0 - u * u)


def lounge_u(x: float, y: float) -> float:
    """Normalized radial coordinate on the curved lower `-X` passenger waiting lounge dome."""
    xc = -6.55
    rx = 4.45 if x <= xc else 4.15   # West outer shell brow hits -11.00 m exact!
    ry = 9.76                        # Front/rear outer lobes reach Y = +/-9.76 m!
    return math.hypot((x - xc) / rx, y / ry)


def lounge_roof_top_z(x: float, y: float) -> float:
    u = min(1.0, lounge_u(x, y))
    return 3.86 + (LOUNGE_ROOF_MAX_Z - 3.86) * ((1.0 - u * u) ** 0.68)


def ribbon_arch_eval(s: float):
    """Evaluate monumental ivory+teal sweeping ribbon arch for s in [-1.0, +1.0].

    Strictly clear of the BOTH-DIRECTION cable channels at Y = +/-3.96 m, Z in [4.55, 6.65]:
      - At Z = 5.44 m (s = +/-0.68), ribbon stays outside |Y| >= 6.95 m (inner edge >= 6.0 m)!
      - At |Y| = 3.96 m (s = +/-0.32), ribbon soars overhead at Z_center = 9.65 m (underside >= 9.15 m)!
      - At s = 0.0, outer crest reaches Z = 10.880 m EXACT!
    Returns (center_xyz: Vector, half_x: float, half_rad: float).
    """
    # Smooth C2 curve knots for half-arch u = |s| in [0, 1] (symmetric front -Y and rear +Y)
    sgn = -1.0 if s < 0.0 else 1.0
    u = abs(s)
    # Control knots: (u, x, |y|, z, half_x, half_rad)
    knots = np.array([
        [0.00, -5.25, 0.00, 10.44, 1.12, 0.44],  # Soaring broad sculptural crest -> outer top = 10.880 m EXACT!
        [0.18, -5.38, 2.25, 10.18, 1.08, 0.43],
        [0.32, -5.45, 3.96,  9.64, 1.04, 0.42],  # High above Y = +/-3.96 cable! (underside Z ~ 9.22 m!)
        [0.46, -5.42, 5.55,  8.52, 0.96, 0.41],  # Sweeping down OUTSIDE |Y| > 5.0 m!
        [0.58, -5.18, 6.68,  6.95, 0.88, 0.40],  # Meets upper canopy shoulder & Voronoi spandrel!
        [0.68, -4.78, 7.42,  5.35, 0.80, 0.39],  # Crosses cable Z=5.44 far out at |Y|=7.42 m!
        [0.80, -4.18, 8.10,  3.15, 0.72, 0.38],  # Sweeping gracefully down beside curved lounge glass!
        [0.92, -3.50, 8.55,  1.25, 0.66, 0.37],
        [1.00, -3.18, 8.65, -0.05, 0.62, 0.37],  # Anchors into ground podium beside front steps (X <= -2.56!)
    ], dtype=float)
    tk = knots[:, 0]
    x = float(np.interp(u, tk, knots[:, 1]))
    ay = float(np.interp(u, tk, knots[:, 2]))
    z = float(np.interp(u, tk, knots[:, 3]))
    hx = float(np.interp(u, tk, knots[:, 4]))
    hr = float(np.interp(u, tk, knots[:, 5]))
    return Vector((x, sgn * ay, z)), hx, hr


def sample_ribbon_arch(n: int = 81):
    """Return C2-smoothed list of (center, tangent, radial_out, half_x, half_rad) along s in [-1, 1]."""
    ss = np.linspace(-1.0, 1.0, n)
    raw = []
    for s in ss:
        c, hx, hr = ribbon_arch_eval(float(s))
        raw.append([c.x, c.y, c.z, hx, hr])
    arr = np.asarray(raw, dtype=float)
    for _ in range(10):
        arr[1:-1] = 0.25 * arr[:-2] + 0.50 * arr[1:-1] + 0.25 * arr[2:]
    # Smoothly enforce exact apex outer top = TARGET_Z_MAX (10.880 m) across the crown (zero center pinch!)
    mid = n // 2
    dz_apex = (TARGET_Z_MAX - arr[mid, 4]) - arr[mid, 2]
    idx_arr = np.arange(n)
    bell = np.exp(-0.5 * ((idx_arr - mid) / 10.0) ** 2)
    arr[:, 2] += dz_apex * bell
    stations = []
    for i in range(n):
        c = Vector((arr[i, 0], arr[i, 1], arr[i, 2]))
        p_prev = Vector((arr[max(0, i - 1), 0], arr[max(0, i - 1), 1], arr[max(0, i - 1), 2]))
        p_next = Vector((arr[min(n - 1, i + 1), 0], arr[min(n - 1, i + 1), 1], arr[min(n - 1, i + 1), 2]))
        tang = (p_next - p_prev).normalized()
        # Outward radial direction in the YZ arch plane (points away from (x, 0, 2.0))
        rad = Vector((0.0, tang.z, -tang.y))
        if rad.length < 1e-6:
            rad = Vector((0.0, 0.0, 1.0))
        else:
            rad.normalize()
        # Make sure rad points outward (+Z at apex, +/-Y at legs)
        if rad.y * c.y + rad.z * (c.z - 2.0) < 0:
            rad = -rad
        stations.append((c, tang, rad, float(arr[i, 3]), float(arr[i, 4])))
    return stations


def buttress_curve_eval(t: float):
    """Rear-right (+X, +Y) sculptural C-curve ceramic+teal pier supporting cantilevered canopy.

    Strictly stays at Y >= +5.85 m (>= 1.85 m clear of the Y = +3.96 m north cable!).
    """
    knots = np.array([
        [0.00, 6.20, 7.60, -0.05, 0.85, 0.55],  # Ground anchor on rear-right podium
        [0.20, 5.75, 7.05,  1.60, 0.78, 0.48],  # Sculptural inward C-waist
        [0.45, 5.70, 6.75,  3.55, 0.74, 0.45],  # Mid-height C-curve (Y >= 6.30 m!)
        [0.72, 6.35, 6.55,  5.45, 0.82, 0.48],  # Sweeping back out toward canopy soffit
        [1.00, 7.35, 6.35,  7.35, 1.10, 0.58],  # Fuses seamlessly into underside of cantilevered canopy!
    ], dtype=float)
    tk = knots[:, 0]
    vals = [float(np.interp(t, tk, knots[:, c])) for c in range(1, 6)]
    return Vector((vals[0], vals[1], vals[2])), vals[3], vals[4]


def sample_buttress(n: int = 33):
    ts = np.linspace(0.0, 1.0, n)
    arr = np.array([[*buttress_curve_eval(float(t))[0], *buttress_curve_eval(float(t))[1:]] for t in ts], dtype=float)
    for _ in range(8):
        arr[1:-1] = 0.25 * arr[:-2] + 0.50 * arr[1:-1] + 0.25 * arr[2:]
    out = []
    for i in range(n):
        c = Vector((arr[i, 0], arr[i, 1], arr[i, 2]))
        p0 = Vector((arr[max(0, i - 1), 0], arr[max(0, i - 1), 1], arr[max(0, i - 1), 2]))
        p1 = Vector((arr[min(n - 1, i + 1), 0], arr[min(n - 1, i + 1), 1], arr[min(n - 1, i + 1), 2]))
        tang = (p1 - p0).normalized()
        out.append((c, tang, float(arr[i, 3]), float(arr[i, 4])))
    return out


# ---------------------------------------------------------------------------
# Stage 1: Monolithic OpenVDB Sculpted Ceramic Shell (`Tripo_Carved_Shell`)
# ---------------------------------------------------------------------------
def build_ellipsoidal_dome_solid(name: str, xc: float, rx_neg: float, rx_pos: float, ry: float,
                                 z_bot_fn, z_top_fn, nr: int = 22, nt: int = 64):
    """Build a watertight C2 doubly-curved domed shell solid (clean input for OpenVDB SDF)."""
    bm = bmesh.new()
    top_ctr = bm.verts.new((xc, 0.0, z_top_fn(xc, 0.0)))
    bot_ctr = bm.verts.new((xc, 0.0, z_bot_fn(xc, 0.0)))
    top_rings, bot_rings = [], []
    for ir in range(1, nr + 1):
        u = ir / nr
        tr, br = [], []
        for it in range(nt):
            a = math.tau * it / nt
            ca, sa = math.cos(a), math.sin(a)
            rx = rx_pos if ca >= 0 else rx_neg
            x = xc + u * rx * ca
            y = u * ry * sa
            zt = z_top_fn(x, y)
            zb = z_bot_fn(x, y)
            # Round outer edge smoothly at u = 1.0
            if ir == nr:
                zm = 0.5 * (zt + zb)
                tr.append(bm.verts.new((x, y, zm + 0.10)))
                br.append(bm.verts.new((x, y, zm - 0.10)))
            else:
                tr.append(bm.verts.new((x, y, zt)))
                br.append(bm.verts.new((x, y, zb)))
        top_rings.append(tr)
        bot_rings.append(br)
    # Center fan
    for it in range(nt):
        jn = (it + 1) % nt
        bm.faces.new((top_ctr, top_rings[0][it], top_rings[0][jn]))
        bm.faces.new((bot_ctr, bot_rings[0][jn], bot_rings[0][it]))
    for r0, r1 in zip(top_rings, top_rings[1:]):
        sj.connect(bm, r0, r1, loop=True)
    for r0, r1 in zip(bot_rings, bot_rings[1:]):
        sj.connect(bm, r1, r0, loop=True)
    # Connect outer rim lip
    sj.connect(bm, bot_rings[-1], top_rings[-1], loop=True)
    return bmesh_to_obj(name, bm)


def build_podium_footprint_xy():
    """Continuous smooth organic podium perimeter (lo[0]~-10.95, hi[0]~+9.45, lo[1]=-9.77, hi[1]=+9.76).

    Leaves a generous concave front arrival forecourt across X in [-2.75, +2.75], Y in [-8.55, -7.15]
    so ALL THREE city street access_start approaches (-1.63,-8.61), (+0.78,-11.61), (+1.90,-9.15)
    arrive 100% unobstructed at the glowing curved front steps!
    """
    return [
        # Concave front arrival steps recess (-Y)
        (-2.85, -8.55), (-2.65, -7.22), (0.00, -7.18), (2.65, -7.22), (2.88, -8.08),
        # Front-right boarding plaza edge (+X, -Y) sweeping diagonally back (matching clean image!)
        (4.85, -7.28), (6.95, -6.42), (8.45, -5.25), (9.22, -3.20),
        (9.45,  0.00), (9.15,  3.20), (8.25,  5.75), (6.95,  7.45),
        # Rear boarding plaza & buttress base (+Y)
        (4.60,  8.38), (1.80,  8.65), (-1.40,  8.62), (-3.10,  8.95),
        # Rear-left sweeping ceramic lounge lobe reaching Y = +9.760 EXACT!
        (-4.75,  9.760), (-6.85,  9.22), (-8.75,  7.85), (-10.15,  5.45),
        (-10.85,  2.55), (-10.96,  0.00), (-10.85, -2.55), (-10.15, -5.45),
        (-8.75, -7.85), (-6.85, -9.22), (-4.75, -9.770),
    ]


def build_station_ceramic_shell(mats):
    """Fuse podium, `-X` lounge cocoon, monumental ribbon arch, cantilevered PV dome & buttress via OpenVDB SDF."""
    solids = []
    cutters = []

    # 1. Base Podium Slab (Z = -0.04 .. 0.62 m -> clipped flat at Z = 0.000! Concrete deck sits at 0.650 m)
    podium_xy = build_podium_footprint_xy()
    solids.append(make_extruded_poly("Solid_Podium", podium_xy, -0.06, DECK_Z - 0.03))

    # 2. Curved `-X` Passenger Waiting Lounge Cocoon (smooth organic rounded ovoid Z = 0.0 .. 4.46 m!)
    #    Sculpted loft curving smoothly inward at the upper brow (zero flat boxy ledge!)
    cocoon_rings = []
    # (z_level, scale_x_neg, scale_x_pos, scale_y)
    cocoon_profile = [
        (-0.04, 0.97, 0.98, 0.98),
        ( 0.68, 1.00, 1.00, 1.00),
        ( 1.95, 1.01, 1.00, 1.00),
        ( 3.10, 0.98, 0.99, 0.98),
        ( 3.72, 0.93, 0.97, 0.94),
        ( 4.02, 0.82, 0.90, 0.86),
    ]
    for zv, sxn, sxp, sy in cocoon_profile:
        ring = []
        for k in range(56):
            a = math.tau * k / 56.0
            ca, sa = math.cos(a), math.sin(a)
            rx = (4.45 * sxn) if ca <= 0 else (4.05 * sxp)
            ring.append(Vector((-6.55 + rx * ca, 9.48 * sy * sa, zv)))
        cocoon_rings.append(ring)
    solids.append(make_swept_tube("Solid_LoungeCocoon", cocoon_rings, closed_loop=False))

    # Smooth doubly-curved convex lounge dome crown capping strictly <= 4.46 m (zero boxy edge!)
    solids.append(build_ellipsoidal_dome_solid(
        "Solid_LoungeRoof", xc=-6.55, rx_neg=4.18, rx_pos=3.92, ry=8.95,
        z_bot_fn=lambda x, y: LOUNGE_CEIL_Z + 0.02,
        z_top_fn=lounge_roof_top_z,
        nr=18, nt=56,
    ))

    # 3. Monumental Sweeping Sculptural Ribbon Arch (Z = 0.0 .. 10.880 m EXACT!)
    arch_st = sample_ribbon_arch(81)
    arch_secs = []
    for c, _tang, rad, hx, hr in arch_st:
        ring = []
        for j in range(14):
            ang = math.tau * j / 14.0
            ca, sa = math.cos(ang), math.sin(ang)
            sx = hx * (abs(ca) ** 0.72) * (1.0 if ca >= 0 else -1.0)
            sr = hr * (abs(sa) ** 0.78) * (1.0 if sa >= 0 else -1.0)
            ring.append(c + Vector((sx, 0.0, 0.0)) + rad * sr)
        arch_secs.append(ring)
    solids.append(make_swept_tube("Solid_RibbonArch", arch_secs, closed_loop=False))

    # 4. Unbroken Sweeping Front-Left & Rear-Left Spandrel Framing Arches (framing the Voronoi timber eye!)
    #    Sweeps continuously from base step-cheek into the cantilevered canopy rim, strictly outside |Y| >= 5.55 m!
    for side in (-1.0, 1.0):
        rib_knots = [
            Vector((-3.25, side * 8.45, 0.25)),
            Vector((-3.20, side * 7.80, 2.25)),
            Vector((-3.05, side * 7.20, 4.35)),
            Vector((-2.65, side * 6.95, 5.85)),
            Vector((-1.70, side * 7.25, 6.90)),
            Vector(( 0.00, side * 7.85, 7.12)),
        ]
        rib_secs = []
        for i, p in enumerate(rib_knots):
            p0 = rib_knots[max(0, i - 1)]
            p1 = rib_knots[min(len(rib_knots) - 1, i + 1)]
            t = (p1 - p0).normalized()
            n1 = Vector((1.0, 0.0, 0.0))
            n2 = t.cross(n1).normalized()
            n1 = n2.cross(t).normalized()
            ring = [
                p + n1 * (0.48 * math.cos(math.tau * j / 10)) + n2 * (0.36 * math.sin(math.tau * j / 10))
                for j in range(10)
            ]
            rib_secs.append(ring)
        solids.append(make_swept_tube(f"Solid_SpandrelRib_{'S' if side < 0 else 'N'}", rib_secs, closed_loop=False))

    # 5. Sweeping Cantilevered Ellipsoidal PV Dome Canopy (X in [-5.30, +11.00], sleek blade rim -> 9.88 m crown!)
    solids.append(build_ellipsoidal_dome_solid(
        "Solid_CanopyDome", xc=2.05, rx_neg=7.35, rx_pos=8.95, ry=8.55,
        z_bot_fn=canopy_bot_z,
        z_top_fn=canopy_top_z,
        nr=24, nt=64,
    ))

    # 6. Rear-Right Sculptural C-Curve Canopy Support Buttress (+X, +Y; strictly Y >= 5.85 m!)
    but_st = sample_buttress(33)
    but_secs = []
    for c, tang, rx_b, ry_b in but_st:
        u_b = Vector((1.0, 0.0, 0.0))
        v_b = tang.cross(u_b).normalized()
        u_b = v_b.cross(tang).normalized()
        ring = []
        for j in range(12):
            ang = math.tau * j / 12.0
            ca, sa = math.cos(ang), math.sin(ang)
            sx = rx_b * (abs(ca) ** 0.78) * (1.0 if ca >= 0 else -1.0)
            sy = ry_b * (abs(sa) ** 0.78) * (1.0 if sa >= 0 else -1.0)
            ring.append(c + u_b * sx + v_b * sy)
        but_secs.append(ring)
    solids.append(make_swept_tube("Solid_RearRightButtress", but_secs, closed_loop=False))

    # --- CUTTERS ---
    # A. Hollow `-X` Waiting Lounge Interior (Z = 0.62 .. LOUNGE_CEIL_Z = 3.64 m!)
    lounge_inner_xy = []
    for k in range(56):
        a = math.tau * k / 56.0
        ca, sa = math.cos(a), math.sin(a)
        rx = 3.95 if ca <= 0 else 4.25   # Carves cleanly all the way through +X inner lounge face!
        ry = 8.45
        lounge_inner_xy.append((-6.55 + rx * ca, ry * sa))
    cutters.append(make_extruded_poly("Cut_LoungeInterior", lounge_inner_xy, LOUNGE_FLOOR_Z - 0.04, LOUNGE_CEIL_Z))

    # B. Front-Left Sweeping Panoramic Oval Window Aperture (-X, -Y, matching cable_station-clean.png!)
    #    Sweeps around angle 192 deg .. 288 deg around (-6.55, 0.0), from sill Z=0.72 up to brow Z=3.58!
    def make_radial_window_cutter(cname, a_deg_0, a_deg_1, z_lo, z_hi, n_arc=26):
        bm = bmesh.new()
        r_in, r_out = 2.60, 12.20
        rings = []
        for k in range(n_arc):
            t = k / (n_arc - 1)
            ang = math.radians(a_deg_0 + (a_deg_1 - a_deg_0) * t)
            # Smooth rounded super-oval taper at both ends of the panoramic window!
            end_s = math.sin(math.pi * t) ** 0.42
            zc = 0.5 * (z_lo + z_hi)
            hz = 0.5 * (z_hi - z_lo) * max(0.08, end_s)
            z0 = max(z_lo, zc - hz)
            z1 = min(z_hi, zc + hz)
            ca, sa = math.cos(ang), math.sin(ang)
            cx0, cy0 = -6.55, 0.0
            rx_s, ry_s = 4.5, 9.5
            p_in = Vector((cx0 + 0.55 * rx_s * ca, cy0 + 0.55 * ry_s * sa, 0.0))
            p_out = Vector((cx0 + 1.35 * rx_s * ca, cy0 + 1.35 * ry_s * sa, 0.0))
            rings.append([
                p_in + Z_AXIS * z0,
                p_out + Z_AXIS * z0,
                p_out + Z_AXIS * z1,
                p_in + Z_AXIS * z1,
            ])
        sj.sweep(bm, rings, loop=False, closed=True, cap=True)
        return bmesh_to_obj(cname, bm)

    # Front-Left Panoramic Oval Glazing (sweeps wide 186..302 deg so furnished lounge shines in hero 3/4 view!)
    cutters.append(make_radial_window_cutter("Cut_LoungeWinFront", 186.0, 302.0, LOUNGE_FLOOR_Z + 0.04, LOUNGE_CEIL_Z - 0.04, n_arc=32))
    # Rear-Left Panoramic Oval Glazing (symmetric rear panoramic view!)
    cutters.append(make_radial_window_cutter("Cut_LoungeWinRear",   58.0, 174.0, LOUNGE_FLOOR_Z + 0.04, LOUNGE_CEIL_Z - 0.04, n_arc=32))

    # C. Open Inner Lounge-to-Boarding-Deck Portal (X in [-4.5, -1.6], Y in [-5.85, +5.85], Z = 0.62..3.64)
    cutters.append(make_extruded_poly(
        "Cut_LoungeInnerPortal",
        [(-4.60, -5.85), (-1.40, -5.85), (-1.40, +5.85), (-4.60, +5.85)],
        LOUNGE_FLOOR_Z - 0.04, LOUNGE_CEIL_Z,
    ))

    # D. Boarding Plaza Open-Air Clearance Volume (stays cleanly East of Solid_SpandrelRib_S/N at |Y|>=5.8!)
    cutters.append(make_extruded_poly(
        "Cut_BoardingDeckAir",
        [
            (-2.15, -6.70), (3.40, -7.25), (9.80, -5.80), (11.50, 0.00),
            (9.80,  4.80), (5.00,  5.50), (4.80,  8.90), (-2.15,  6.70),
            (-2.65,  5.60), (-2.65, -5.60),
        ],
        DECK_Z - 0.02, CANOPY_SOFFIT_MIN_Z - 0.08,
    ))

    # D2. True Recessed Circular Bullwheel Ceiling Coffer inside Canopy Soffit (R=4.44 m, Z=6.8..8.14 m)
    #     Stays >= 1.35 m below canopy upper PV dome crown (Z=9.4..9.88 m)!
    coffer_xy = [(4.44 * math.cos(math.tau * k / 48), 4.44 * math.sin(math.tau * k / 48)) for k in range(48)]
    cutters.append(make_extruded_poly("Cut_BullwheelCoffer", coffer_xy, 6.80, CANOPY_SOFFIT_APEX_Z + 0.30))

    # E. Strict BOTH-DIRECTION Cable Tunnel Cutters at Y = +/-3.96 m, Z in [4.54, 6.76 m]!
    #    Guarantees mathematically ZERO shell geometry ever intrudes into either cable path!
    for side in (-1.0, 1.0):
        yc = side * BULLWHEEL_R
        cutters.append(make_extruded_poly(
            f"Cut_CableTunnel_{'S' if side < 0 else 'N'}",
            [(-12.0, yc - 0.62), (12.0, yc - 0.62), (12.0, yc + 0.62), (-12.0, yc + 0.62)],
            4.54, 6.78,
        ))

    # F. Front Arrival Steps Concave Recess Cutter (clear down to Z=0.000 so steps sit crisp & flush!)
    cutters.append(make_extruded_poly(
        "Cut_FrontStepsRecess",
        [(-2.72, -10.40), (2.72, -10.40), (2.72, -7.12), (-2.72, -7.12)],
        -0.50, 4.60,
    ))

    # G. Trim bottom dead-flat at Z = 0.000 EXACT (NO buried skirt!)
    cutters.append(hst.make_box_cutter("Cut_GroundDatum", (-13.0, -12.0, -3.0), (13.0, 12.0, 0.000)))

    # --- Blender 5.2 OpenVDB Geometry Nodes SDF Graph ---
    host_mesh = bpy.data.meshes.new("_Host")
    host = bpy.data.objects.new("_Host", host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new("SDFShell", "NODES")
    ng = bpy.data.node_groups.new("CableStationSDF", "GeometryNodeTree")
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

    print("Running OpenVDB sculptural ceramic shell SDF...", flush=True)
    fused = sdf_bool("UNION", obj_to_sdf(solids[0]), [obj_to_sdf(s) for s in solids[1:]])
    fused = sdf_fillet(fused, 3)
    fused = sdf_mean_curv(fused, 2)
    carved = sdf_bool("DIFFERENCE", fused, [obj_to_sdf(c) for c in cutters])
    carved = sdf_fillet(carved, 2)
    carved = sdf_mean_curv(carved, 1)

    g2m = ng.nodes.new("GeometryNodeGridToMesh")
    g2m.inputs["Threshold"].default_value = 0.0
    g2m.inputs["Adaptivity"].default_value = 0.028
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
        print(f"  Removing {len(comps) - 1} stray voxel components", flush=True)
        bmesh.ops.delete(bm, geom=[v for c in comps[1:] for v in c], context="VERTS")
        bm.to_mesh(shell_obj.data)
    bm.free()

    # Decimate smoothly to SHELL_TRI_TARGET
    shell_obj.data.calc_loop_triangles()
    cur = len(shell_obj.data.loop_triangles)
    print(f"  Raw SDF shell tris: {cur:,} (target={SHELL_TRI_TARGET:,})", flush=True)
    if cur > SHELL_TRI_TARGET:
        bpy.ops.object.select_all(action="DESELECT")
        shell_obj.select_set(True)
        bpy.context.view_layer.objects.active = shell_obj
        dec = shell_obj.modifiers.new("Dec", "DECIMATE")
        dec.ratio = SHELL_TRI_TARGET / cur
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    # Pin exact outer bounds to strict `settlement.py` contract:
    # lo = [-11.000, -9.770, 0.000], hi = [+11.000, +9.760, 10.880]
    p = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    p[:, 2] = np.maximum(p[:, 2], 0.0)
    lo0, hi0 = p.min(0), p.max(0)
    # Gentle uniform affine calibration (typically < 1.2% correction from SDF voxel rounding!)
    for ax, t_lo, t_hi in ((0, TARGET_X_MIN, TARGET_X_MAX), (1, TARGET_Y_MIN, TARGET_Y_MAX), (2, TARGET_Z_MIN, TARGET_Z_MAX)):
        if hi0[ax] - lo0[ax] > 1.0:
            if ax == 2:
                # Keep Z = 0.000 and canopy dome untouched; adjust only ribbon arch crest (Z > 9.75 m) to hit 10.880 m!
                hi_mask = p[:, 2] > 9.75
                if hi_mask.any():
                    dz_top = TARGET_Z_MAX - float(hi0[2])
                    w = np.clip((p[:, 2] - 9.75) / max(0.3, float(hi0[2]) - 9.75), 0.0, 1.0)
                    p[:, 2] += dz_top * w
            else:
                sc = (t_hi - t_lo) / float(hi0[ax] - lo0[ax])
                p[:, ax] = t_lo + (p[:, ax] - lo0[ax]) * sc
    shell_obj.data.vertices.foreach_set("co", p.ravel())
    shell_obj.data.update()

    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats["shell"])
    hst.box_project_uv(shell_obj, scale=0.32)
    for poly in shell_obj.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_station_skin(shell_obj.data)
    shell_obj.data.calc_loop_triangles()
    shell_obj.data.vertices.foreach_get("co", p.ravel())
    print(
        f"Class-A Cable Station Shell: {len(shell_obj.data.loop_triangles):,} tris, "
        f"bounds={np.round(p.min(0), 4).tolist()}..{np.round(p.max(0), 4).tolist()}",
        flush=True,
    )
    return shell_obj, finish


# ---------------------------------------------------------------------------
# Stage 2: Coupled Photovoltaic Laminate (`roof_laminate.py`, 2 curved domes!)
# ---------------------------------------------------------------------------
def build_station_pv_laminate(shell_obj, mats):
    """Fit coupled curved PV solar domes via immutable `roof_laminate.py`:
      1. `pv_main_dome`: grand sweeping cantilevered dome crown (X in [-2.6, +10.2], Z in [7.45, 9.65 m])
      2. `pv_lounge_dome`: lower `-X` waiting lounge solar skylight (X in [-10.0, -7.1], Z in [3.95, 4.50 m])
    Both fields are 100% sky-unobstructed from above (clear of ribbon arch!) so all 5 LODs pass `check_batch_lods.py`!
    """
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_dome_cloud(x_rng, y_rng, z_band, mask_fn, step=0.075):
        # Must be denser than roof_laminate.connected_patch(pitch=0.105) so 4-connected cells form one patch!
        xs = np.arange(x_rng[0], x_rng[1] + step * 0.5, step)
        ys = np.arange(y_rng[0], y_rng[1] + step * 0.5, step)
        gx, gy = np.meshgrid(xs, ys)
        pts = []
        for ex, ey in zip(gx.ravel(), gy.ravel()):
            if not mask_fn(ex, ey):
                continue
            hp, hn, _, _ = tree.ray_cast((float(ex), float(ey), z_band[1] + 10.0), (0.0, 0.0, -1.0))
            if hp is not None and z_band[0] < hp.z < z_band[1] and hn.z > 0.58:
                pts.append([hp.x, hp.y, hp.z])
        return np.asarray(pts, dtype=np.float64)

    # Main cantilevered PV dome: pure parabolic crown stays 0.30 m cleanly inside the curved ceramic rim fillet
    # so all 5 CITYLIB1 LODs refit with 0 errors and >= 13.0 mm clearance while sweeping boldly across the dome!
    pts_main = sample_dome_cloud(
        (-3.2, 10.65), (-8.15, 8.15), (7.30, 10.05),
        lambda x, y: canopy_u(x, y) <= 0.935 and x >= -3.10,
        step=0.075,
    )
    # Lower `-X` waiting lounge PV crown (cleanly West of the X=-5.25 ribbon arch, stays <= 4.53 m!)
    pts_lounge = sample_dome_cloud(
        (-10.1, -6.75), (-6.2, 6.2), (3.92, 4.55),
        lambda x, y: lounge_u(x, y) <= 0.78 and x <= -6.80,
        step=0.075,
    )

    field_defs = [
        ("pv_main_dome",   pts_main,   (7.20, 10.10), 0.30, 72, 12),
        ("pv_lounge_dome", pts_lounge, (3.85,  4.60), 0.24, 48,  7),
    ]
    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for key, pts, band, inset, n_seg, rings in field_defs:
        print(f"  Fitting PV field [{key}]: {len(pts)} sampled crown pts", flush=True)
        field = roof_laminate.fit(pts, tree, band, inset, n_seg, rings)
        field["name"] = key
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print("  ROOF", key, report, flush=True)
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

    # CRITICAL: solar_pv_arrays MUST immediately precede solar_pv_frames for CITYLIB1 audit!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects roof")

    spec = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: Teal Ribbon & Buttress Linings, Slatted Oak Canopy Soffit, Voronoi Spandrels & LED Coves
# ---------------------------------------------------------------------------
def build_voronoi_spandrel_web(bm_wood: bmesh.types.BMesh, bm_led: bmesh.types.BMesh, side: float):
    """Build signature Voronoi-perforated golden timber spandrel ribs in the curved arch-to-canopy pocket.

    Stays strictly outside |Y| >= 5.55 m (>= 1.55 m clear of Y = +/-3.96 m cable corridor!).
    """
    # Map 2D normalized coordinates (u in [0,1], v in [0,1]) smoothly onto the curved triangular spandrel eye
    # u=0: ribbon arch inner edge (X~-4.7, Z=4.8..7.3); u=1: canopy arch rib (X~-1.8, Z=5.3..7.0)
    def eval_surf(u: float, v: float, n_off: float = 0.0) -> Vector:
        # Tightly tucked 100% INSIDE the curved triangular ceramic frame (zero protruding corners!)
        x_left = -3.86 - 0.12 * v
        x_right = -2.85 + 0.92 * (v ** 0.85)
        x = x_left + (x_right - x_left) * u
        y_base = side * (7.26 - 0.38 * (0.45 * v + 0.55 * math.sin(math.pi * u)))
        z_bot = 4.72 + 1.25 * u + 0.38 * (u * u)
        z_top = 6.72 - 0.08 * u + 0.18 * math.sin(math.pi * u)
        z = z_bot + (z_top - z_bot) * v
        return Vector((x, y_base + side * n_off, z))

    # Curated organic cellular Voronoi cell centers in (u, v) space matching `cable_station-clean.png`
    # Each tuple: (uc, vc, ru, rv) for smooth organic oval cellular cutouts!
    cells = [
        (0.18, 0.22, 0.085, 0.095),
        (0.42, 0.26, 0.095, 0.095),
        (0.68, 0.34, 0.085, 0.090),
        (0.16, 0.50, 0.090, 0.105),
        (0.40, 0.52, 0.105, 0.105),
        (0.65, 0.56, 0.095, 0.095),
        (0.84, 0.62, 0.072, 0.082),
        (0.22, 0.78, 0.095, 0.095),
        (0.46, 0.78, 0.105, 0.095),
        (0.70, 0.80, 0.092, 0.088),
        (0.88, 0.84, 0.068, 0.072),
    ]
    # Build crisp extruded organic cell rings + interconnecting Voronoi ribs (clean, manifold, ~900 tris/side!)
    thick = 0.24
    ring_n = 12
    for uc, vc, ru, rv in cells:
        r_out_scale = 1.38
        front_in, front_out, back_in, back_out = [], [], [], []
        for k in range(ring_n):
            a = math.tau * k / ring_n
            ca, sa = math.cos(a), math.sin(a)
            # Slight organic squircle wobble
            wob = 1.0 + 0.08 * math.sin(3.0 * a + uc * 7.0)
            ui = max(0.02, min(0.98, uc + ru * wob * ca))
            vi = max(0.03, min(0.97, vc + rv * wob * sa))
            uo = max(0.00, min(1.00, uc + ru * r_out_scale * wob * ca))
            vo = max(0.00, min(1.00, vc + rv * r_out_scale * wob * sa))
            front_in.append(bm_wood.verts.new(eval_surf(ui, vi, +0.5 * thick)))
            front_out.append(bm_wood.verts.new(eval_surf(uo, vo, +0.5 * thick)))
            back_in.append(bm_wood.verts.new(eval_surf(ui, vi, -0.5 * thick)))
            back_out.append(bm_wood.verts.new(eval_surf(uo, vo, -0.5 * thick)))
        sj.connect(bm_wood, front_in, front_out, loop=True)
        sj.connect(bm_wood, back_out, back_in, loop=True)
        sj.connect(bm_wood, back_in, front_in, loop=True)
        sj.connect(bm_wood, front_out, back_out, loop=True)

    # Outer sculpted timber border frame tying the Voronoi web cleanly into the ceramic arch & canopy!
    border_uv = (
        [(u, 0.02) for u in np.linspace(0.02, 0.96, 8)]
        + [(0.98, v) for v in np.linspace(0.08, 0.96, 7)]
        + [(u, 0.98) for u in np.linspace(0.94, 0.02, 8)]
        + [(0.02, v) for v in np.linspace(0.92, 0.06, 7)]
    )
    b_pts = [eval_surf(u, v, 0.0) for u, v in border_uv]
    for p0, p1 in zip(b_pts, b_pts[1:] + [b_pts[0]]):
        add_tube_segment(bm_wood, p0, p1, 0.085, segs=6)

    # Subtle warm amber cove glow tucked along the upper inner spandrel rim (matches clean image glow!)
    glow_pts = [eval_surf(u, 0.92, -0.14) for u in np.linspace(0.10, 0.90, 9)]
    for p0, p1 in zip(glow_pts, glow_pts[1:]):
        add_tube_segment(bm_led, p0, p1, 0.026, segs=6)


def build_teal_soffit_and_voronoi(mats):
    """Build deep Exolune teal arch/buttress inlays, slatted oak canopy soffit, LED coves & Voronoi spandrels."""
    bm_teal = bmesh.new()
    bm_oak = bmesh.new()
    bm_vor = bmesh.new()
    bm_led = bmesh.new()

    # 1. Deep Exolune Teal Inner Soffit Lining along Monumental Ribbon Arch + Glowing Edge Cove!
    arch_st = sample_ribbon_arch(73)
    teal_secs = []
    led_front_pts, led_rear_pts = [], []
    for i, (c, _tang, rad, hx, hr) in enumerate(arch_st):
        # Inner concave face of ribbon arch sits along -rad * hr; extend teal flush & proud by 16 mm!
        x_in = hx * 0.78
        r_surf = -(hr + 0.018)
        r_back = -(hr - 0.12)
        teal_secs.append([
            c + Vector((-x_in, 0.0, 0.0)) + rad * r_back,
            c + Vector((-x_in, 0.0, 0.0)) + rad * r_surf,
            c + Vector((+x_in, 0.0, 0.0)) + rad * r_surf,
            c + Vector((+x_in, 0.0, 0.0)) + rad * r_back,
        ])
        if 8 <= i <= len(arch_st) - 9:
            led_front_pts.append(c + Vector((+(x_in - 0.06), 0.0, 0.0)) + rad * (r_surf - 0.014))
            led_rear_pts.append(c + Vector((-(x_in - 0.06), 0.0, 0.0)) + rad * (r_surf - 0.014))
    sj.sweep(bm_teal, teal_secs, loop=False, closed=True, cap=True)
    for pts_l in (led_front_pts, led_rear_pts):
        for p0, p1 in zip(pts_l, pts_l[1:]):
            add_tube_segment(bm_led, p0, p1, 0.022, segs=5)

    # 2. Deep Exolune Teal Inner Curve Lining on the Rear-Right (+X, +Y) C-Curve Buttress
    but_st = sample_buttress(29)
    bt_secs = []
    for c, tang, rx_b, ry_b in but_st:
        # Inner face faces toward the bullwheel center (-X, -Y)
        in_dir = Vector((-0.72, -0.69, 0.0)).normalized()
        side_dir = tang.cross(in_dir).normalized()
        surf = c + in_dir * (0.64 * rx_b + 0.02)
        back = c + in_dir * (0.48 * rx_b)
        w = 0.56 * ry_b
        bt_secs.append([
            back - side_dir * w,
            surf - side_dir * w,
            surf + side_dir * w,
            back + side_dir * w,
        ])
    sj.sweep(bm_teal, bt_secs, loop=False, closed=True, cap=True)

    # 2b. Deep Exolune Teal Inner Arch Cheek Lining hugging the front-left & rear-left spandrel arches!
    for side in (-1.0, 1.0):
        rib_k = [
            Vector((-3.25, side * 8.45, 0.30)),
            Vector((-3.20, side * 7.80, 2.25)),
            Vector((-3.05, side * 7.20, 4.35)),
            Vector((-2.65, side * 6.95, 5.85)),
            Vector((-1.70, side * 7.25, 6.90)),
        ]
        rt_secs = []
        for i, p in enumerate(rib_k):
            p0, p1 = rib_k[max(0, i - 1)], rib_k[min(len(rib_k) - 1, i + 1)]
            t = (p1 - p0).normalized()
            in_d = Vector((0.88, -side * 0.48, 0.0)).normalized()
            sd = t.cross(in_d).normalized()
            surf = p + in_d * 0.49
            back = p + in_d * 0.34
            rt_secs.append([back - sd * 0.28, surf - sd * 0.28, surf + sd * 0.28, back + sd * 0.28])
        sj.sweep(bm_teal, rt_secs, loop=False, closed=True, cap=True)

    # 2c. Subtle warm recessed LED cove along the curved lower front-left lounge skirt (signature of clean image!)
    skirt_led = [
        Vector((-6.55 + 4.46 * math.cos(a), 9.48 * math.sin(a), 0.24 + 0.72 * ((a - math.radians(235.0)) / math.radians(52.0)) ** 2))
        for a in np.linspace(math.radians(235.0), math.radians(287.0), 14)
    ]
    for p0, p1 in zip(skirt_led, skirt_led[1:]):
        add_tube_segment(bm_led, p0, p1, 0.022, segs=5)

    # 3. Slatted Warm Oak Cantilevered Canopy Soffit + 40 Sculpted Acoustic Oak Ribs + Dark Recessed Bullwheel Well!
    bm_well = bmesh.new()
    nt, nr = 56, 8
    soffit_rings = []
    for ir in range(nr + 1):
        frac = ir / nr
        ring = []
        for it in range(nt):
            a = math.tau * it / nt
            ca, sa = math.cos(a), math.sin(a)
            x_in, y_in = 4.42 * ca, 4.42 * sa
            rx_o = 8.45 if ca >= 0 else 6.85
            x_out, y_out = 2.05 + rx_o * ca, 8.05 * sa
            x = x_in + (x_out - x_in) * frac
            y = y_in + (y_out - y_in) * frac
            z = canopy_bot_z(x, y) - 0.028
            ring.append(bm_oak.verts.new((x, y, z)))
        soffit_rings.append(ring)
    for r0, r1 in zip(soffit_rings, soffit_rings[1:]):
        sj.connect(bm_oak, r0, r1, loop=True)
    # Guarantee canopy soffit sheet faces strictly DOWN (-Z) into the boarding hall (zero dark flipped soffit!)
    bm_oak.normal_update()
    for f in bm_oak.faces:
        if f.normal.z > 0.0:
            f.normal_flip()

    # Deep Charcoal-Steel Recessed Mechanical Bullwheel Ceiling Coffer Drum (faces INWARD & DOWN toward bullwheel!)
    well_n = 48
    well_bot = [
        bm_well.verts.new((4.42 * math.cos(math.tau * k / well_n), 4.42 * math.sin(math.tau * k / well_n),
                           canopy_bot_z(4.42 * math.cos(math.tau * k / well_n), 4.42 * math.sin(math.tau * k / well_n)) - 0.028))
        for k in range(well_n)
    ]
    well_top = [
        bm_well.verts.new((4.42 * math.cos(math.tau * k / well_n), 4.42 * math.sin(math.tau * k / well_n),
                           CANOPY_SOFFIT_APEX_Z + 0.22))
        for k in range(well_n)
    ]
    sj.connect(bm_well, well_top, well_bot, loop=True)
    well_ctr = bm_well.verts.new((0.0, 0.0, CANOPY_SOFFIT_APEX_Z + 0.22))
    for k in range(well_n):
        kn = (k + 1) % well_n
        bm_well.faces.new((well_ctr, well_top[kn], well_top[k]))
    bm_well.normal_update()
    for f in bm_well.faces:
        fc = f.calc_center_median()
        if abs(f.normal.z) > 0.5:
            if f.normal.z > 0.0:
                f.normal_flip()
        else:
            # Side wall of drum must point INWARD toward (0, 0)
            if f.normal.x * fc.x + f.normal.y * fc.y > 0.0:
                f.normal_flip()

    # 44 Crisp Radial Sculpted Warm-Oak Acoustic Battens across Canopy Soffit (separate closed bmesh -> merged clean!)
    bm_battens = bmesh.new()
    for it in range(44):
        a = math.tau * it / 44.0
        ca, sa = math.cos(a), math.sin(a)
        x_in, y_in = 4.46 * ca, 4.46 * sa
        rx_o = 8.20 if ca >= 0 else 6.65
        x_out, y_out = 2.05 + rx_o * ca, 7.85 * sa
        b_pts = []
        for s in np.linspace(0.0, 1.0, 6):
            x = x_in + (x_out - x_in) * s
            y = y_in + (y_out - y_in) * s
            z = canopy_bot_z(x, y) - 0.062
            b_pts.append(Vector((x, y, z)))
        b_secs = []
        u_dir = (b_pts[-1] - b_pts[0]).normalized()
        s_dir = u_dir.cross(Z_AXIS).normalized()
        for p in b_pts:
            b_secs.append([
                p - s_dir * 0.026 + Z_AXIS * 0.036,
                p + s_dir * 0.026 + Z_AXIS * 0.036,
                p + s_dir * 0.022 - Z_AXIS * 0.030,
                p - s_dir * 0.022 - Z_AXIS * 0.030,
            ])
        sj.sweep(bm_battens, b_secs, loop=False, closed=True, cap=True)
    bmesh.ops.recalc_face_normals(bm_battens, faces=bm_battens.faces)
    # Merge closed battens into bm_oak without touching the soffit sheet normals!
    tmp_m = bpy.data.meshes.new("_tmp_bat")
    bm_battens.to_mesh(tmp_m)
    bm_battens.free()
    bm_oak.from_mesh(tmp_m)
    bpy.data.meshes.remove(tmp_m)

    # 4. Concentric Glowing Warm-Gold LED Cove Rings under the Slatted Oak Canopy (matching clean image!)
    for ring_pts in (
        [
            Vector((4.54 * math.cos(math.tau * k / 56), 4.54 * math.sin(math.tau * k / 56),
                    canopy_bot_z(4.54 * math.cos(math.tau * k / 56), 4.54 * math.sin(math.tau * k / 56)) - 0.075))
            for k in range(56)
        ],
        [
            Vector((1.85 + (7.55 if math.cos(math.tau * k / 64) >= 0 else 5.85) * math.cos(math.tau * k / 64),
                    7.05 * math.sin(math.tau * k / 64),
                    canopy_bot_z(1.85 + (7.55 if math.cos(math.tau * k / 64) >= 0 else 5.85) * math.cos(math.tau * k / 64),
                                 7.05 * math.sin(math.tau * k / 64)) - 0.085))
            for k in range(64)
        ],
    ):
        secs = []
        n_p = len(ring_pts)
        for i in range(n_p):
            p = ring_pts[i]
            t = (ring_pts[(i + 1) % n_p] - ring_pts[(i - 1) % n_p]).normalized()
            n_h = t.cross(Z_AXIS).normalized()
            secs.append([
                p - n_h * 0.044 + Z_AXIS * 0.018,
                p + n_h * 0.044 + Z_AXIS * 0.018,
                p + n_h * 0.044 - Z_AXIS * 0.026,
                p - n_h * 0.044 - Z_AXIS * 0.026,
            ])
        sj.sweep(bm_led, secs, loop=True, closed=True)

    # 5. Signature Twin Front & Rear Voronoi-Perforated Golden Timber Spandrels!
    build_voronoi_spandrel_web(bm_vor, bm_led, side=-1.0)
    build_voronoi_spandrel_web(bm_vor, bm_led, side=+1.0)

    for bm in (bm_teal, bm_vor, bm_led):
        for v in bm.verts:
            if v.co.z < 0.005:
                v.co.z = 0.005
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("teal_arch_inlay", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.42),
        hst.link_mesh("canopy_oak_soffit", bm_oak, mats["slatted_oak"], smooth=True, sharp_deg=38.0, uv_scale=0.45),
        hst.link_mesh("canopy_coffer_well", bm_well, mats["machinery_grey"], smooth=True, sharp_deg=38.0, uv_scale=0.5),
        hst.link_mesh("voronoi_spandrel_timber", bm_vor, mats["voronoi_gold"], smooth=True, sharp_deg=42.0, uv_scale=0.55),
        hst.link_mesh("canopy_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Monumental Yellow-Gold Drive Bullwheel, Teal Column, Pedestal & Twin +X/-X Roller Batteries
# ---------------------------------------------------------------------------
def build_bullwheel_and_drive(mats):
    """Build centered R=3.960 m yellow-gold bullwheel at Z=5.440 m, ribbed teal column, machinery
    pedestal (with base LED cove, service panels & cyan telemetry screens), and symmetric +X & -X
    cantilevered steel roller-battery guide arms aligned dead-on at Y = +/-3.960 m, Z = 5.440 m!
    """
    bm_gold = bmesh.new()
    bm_dteal = bmesh.new()
    bm_mgrey = bmesh.new()
    bm_steel = bmesh.new()
    bm_serv = bmesh.new()
    bm_scr = bmesh.new()
    bm_led = bmesh.new()

    # ------------------------------------------------------------------
    # 1. Heavy Cylindrical Machinery Pedestal Base on Boarding Deck (Z = 0.65 .. 2.38 m)
    # ------------------------------------------------------------------
    add_cylinder(bm_mgrey, (0.0, 0.0, DECK_Z + 0.85), 1.92, 1.88, 1.70, segs=36)
    # Upper stepped steel machinery collar & bevel cap
    add_cylinder(bm_steel, (0.0, 0.0, DECK_Z + 1.73), 1.96, 1.84, 0.10, segs=36)
    add_cylinder(bm_mgrey, (0.0, 0.0, DECK_Z + 1.95), 1.48, 1.42, 0.36, segs=32)
    # 12 Vertical brushed-steel architectural stiffening ribs around pedestal drum
    for k in range(12):
        a = math.tau * k / 12.0
        rot = Matrix.Rotation(a, 4, "Z")
        add_box(bm_steel, (1.92 * math.cos(a), 1.92 * math.sin(a), DECK_Z + 0.86), (0.06, 0.06, 1.62), rot)

    # Glowing warm-gold circular LED cove ring around pedestal floor base (matching clean image!)
    base_secs = []
    for k in range(44):
        a = math.tau * k / 44.0
        ca, sa = math.cos(a), math.sin(a)
        base_secs.append([
            Vector((1.91 * ca, 1.91 * sa, DECK_Z + 0.015)),
            Vector((2.01 * ca, 2.01 * sa, DECK_Z + 0.015)),
            Vector((2.01 * ca, 2.01 * sa, DECK_Z + 0.065)),
            Vector((1.91 * ca, 1.91 * sa, DECK_Z + 0.065)),
        ])
    sj.sweep(bm_led, base_secs, loop=True, closed=True)

    # Recessed Mechanical Service Access Hatches (role=21 service_panel) & Cyan Control Gauges (role=20)
    def add_quad_uv(bm_t, center, w, h, yaw_deg, tilt_deg=0.0):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z") @ Matrix.Rotation(math.radians(tilt_deg), 4, "X")
        pts_l = [(-0.5 * w, 0.0, -0.5 * h), (0.5 * w, 0.0, -0.5 * h), (0.5 * w, 0.0, 0.5 * h), (-0.5 * w, 0.0, 0.5 * h)]
        vs = [bm_t.verts.new(Vector(center) + rot @ Vector(p)) for p in pts_l]
        f = bm_t.faces.new(vs)
        uv_l = bm_t.loops.layers.uv.get("UVMap") or bm_t.loops.layers.uv.new("UVMap")
        for lp, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            lp[uv_l].uv = uv

    for ang_deg, is_screen in [(-90.0, True), (0.0, False), (90.0, False), (180.0, True)]:
        a = math.radians(ang_deg)
        r_p = 1.95
        cx, cy = r_p * math.cos(a), r_p * math.sin(a)
        yaw_p = ang_deg + 90.0
        rot_p = Matrix.Rotation(math.radians(yaw_p), 4, "Z")
        add_box(bm_steel, (cx, cy, DECK_Z + 1.08), (0.76, 0.06, 0.92), rot_p)
        if is_screen:
            add_quad_uv(bm_scr, (cx + 0.036 * math.cos(a), cy + 0.036 * math.sin(a), DECK_Z + 1.18), 0.62, 0.44, yaw_p)
            add_quad_uv(bm_serv, (cx + 0.034 * math.cos(a), cy + 0.034 * math.sin(a), DECK_Z + 0.80), 0.62, 0.24, yaw_p)
        else:
            add_quad_uv(bm_serv, (cx + 0.035 * math.cos(a), cy + 0.035 * math.sin(a), DECK_Z + 1.08), 0.64, 0.78, yaw_p)

    # ------------------------------------------------------------------
    # 2. Monumental Ribbed Teal Steel Drive Column & Gearbox Housing (Z = 2.38 .. 7.80 m)
    # ------------------------------------------------------------------
    add_cylinder(bm_dteal, (0.0, 0.0, 3.85), 1.04, 1.02, 2.95, segs=32)
    # 8 Heavy vertical structural ribs + bolted flange rings (matching clean image's industrial teal column!)
    for k in range(8):
        a = math.tau * k / 8.0
        rot = Matrix.Rotation(a, 4, "Z")
        add_box(bm_dteal, (1.06 * math.cos(a), 1.06 * math.sin(a), 3.72), (0.24, 0.14, 2.55), rot)
    for z_fl in (2.50, 3.85, 4.92):
        add_cylinder(bm_steel, (0.0, 0.0, z_fl), 1.18, 1.18, 0.14, segs=32)
    # Upper hydraulic drive motor / bearing collar rising from bullwheel hub cleanly into ceiling coffer
    add_cylinder(bm_mgrey, (0.0, 0.0, 6.55), 0.92, 0.86, 2.45, segs=28)
    add_cylinder(bm_steel, (0.0, 0.0, 5.05), 1.32, 1.24, 0.34, segs=32)

    # ------------------------------------------------------------------
    # 3. Massive Horizontal Yellow-Gold Spoked Drive Bullwheel (R = 3.960 m, groove at Z = 5.440 m!)
    # ------------------------------------------------------------------
    # Profile of the V-grooved outer cable sheave rim (swept 360 deg around Z!)
    # Outer rim radius = 4.08 m, cable groove throat = 3.960 m dead-on at Z = 5.440 m!
    rim_profile = [
        (3.56, BULLWHEEL_Z - 0.21),
        (4.08, BULLWHEEL_Z - 0.21),
        (4.08, BULLWHEEL_Z - 0.13),
        (3.96, BULLWHEEL_Z - 0.04),
        (3.96, BULLWHEEL_Z + 0.04),
        (4.08, BULLWHEEL_Z + 0.13),
        (4.08, BULLWHEEL_Z + 0.21),
        (3.56, BULLWHEEL_Z + 0.21),
    ]
    bw_n = 56
    rim_secs = []
    for k in range(bw_n):
        a = math.tau * k / bw_n
        ca, sa = math.cos(a), math.sin(a)
        rim_secs.append([Vector((r * ca, r * sa, z)) for r, z in rim_profile])
    sj.sweep(bm_gold, rim_secs, loop=True, closed=True)

    # Dark steel cable groove liner ring inside throat
    liner_secs = []
    for k in range(bw_n):
        a = math.tau * k / bw_n
        ca, sa = math.cos(a), math.sin(a)
        liner_secs.append([
            Vector((3.94 * ca, 3.94 * sa, BULLWHEEL_Z - 0.06)),
            Vector((4.00 * ca, 4.00 * sa, BULLWHEEL_Z - 0.06)),
            Vector((4.00 * ca, 4.00 * sa, BULLWHEEL_Z + 0.06)),
            Vector((3.94 * ca, 3.94 * sa, BULLWHEEL_Z + 0.06)),
        ])
    sj.sweep(bm_mgrey, liner_secs, loop=True, closed=True)

    # Inner intermediate stiffening ring (R = 2.45..2.72 m) & central bullwheel hub flange
    inner_ring_secs = []
    for k in range(40):
        a = math.tau * k / 40.0
        ca, sa = math.cos(a), math.sin(a)
        inner_ring_secs.append([
            Vector((2.46 * ca, 2.46 * sa, BULLWHEEL_Z - 0.15)),
            Vector((2.70 * ca, 2.70 * sa, BULLWHEEL_Z - 0.15)),
            Vector((2.70 * ca, 2.70 * sa, BULLWHEEL_Z + 0.15)),
            Vector((2.46 * ca, 2.46 * sa, BULLWHEEL_Z + 0.15)),
        ])
    sj.sweep(bm_gold, inner_ring_secs, loop=True, closed=True)
    add_cylinder(bm_gold, (0.0, 0.0, BULLWHEEL_Z), 1.48, 1.48, 0.44, segs=32)
    add_cylinder(bm_gold, (0.0, 0.0, BULLWHEEL_Z - 0.30), 1.28, 1.18, 0.22, segs=32)

    # 8 Heavy Tapered Radial I-Beam Spokes (matching the unmistakable spoked golden bullwheel in clean image!)
    for k in range(8):
        a = math.tau * k / 8.0
        rot = Matrix.Rotation(a, 4, "Z")
        # Web + top & bottom flanges
        add_box(bm_gold, (2.52 * math.cos(a), 2.52 * math.sin(a), BULLWHEEL_Z), (2.30, 0.12, 0.32), rot)
        add_box(bm_gold, (2.52 * math.cos(a), 2.52 * math.sin(a), BULLWHEEL_Z + 0.16), (2.30, 0.28, 0.06), rot)
        add_box(bm_gold, (2.52 * math.cos(a), 2.52 * math.sin(a), BULLWHEEL_Z - 0.16), (2.30, 0.28, 0.06), rot)

    # ------------------------------------------------------------------
    # 4. Twin Cantilevered Brushed-Steel Roller-Battery Guide Arms (BOTH +X AND -X!)
    #    Aligned dead-on at Y = +/-3.960 m, Z = 5.440 m for both bottom (+X) and top (-X) stations!
    # ------------------------------------------------------------------
    # Central transverse yoke beam mounted right below the bullwheel on the teal drive column (Z = 4.78 m)
    add_box(bm_steel, (0.0, 0.0, 4.78), (0.68, 2.0 * (BULLWHEEL_R - 0.12), 0.32))
    add_box(bm_mgrey, (0.0, 0.0, 4.62), (0.88, 2.40, 0.42))

    # Diagonal outrigger brace struts from lower drive column (Z=3.95) up to the yoke tips (Y=+/-3.65, Z=4.76)
    for y_sgn in (-1.0, 1.0):
        add_tube_segment(bm_steel, Vector((0.0, y_sgn * 1.05, 3.88)), Vector((0.0, y_sgn * 3.55, 4.76)), 0.11, segs=8)
        # Longitudinal cantilevered flanged I-beam guide booms extending symmetrically toward BOTH +X (+6.25 m) and -X (-5.55 m)!
        y_boom = y_sgn * 3.68
        # Structural web + upper & lower flanged chords + transverse rib stiffeners (aerospace gantry aesthetic!)
        add_box(bm_mgrey, (0.35, y_boom, 4.88), (11.75, 0.14, 0.30))
        add_box(bm_steel, (0.35, y_boom, 5.04), (11.80, 0.30, 0.06))
        add_box(bm_steel, (0.35, y_boom, 4.72), (11.80, 0.30, 0.06))
        for x_st in (-4.4, -2.8, -1.2, 0.0, 1.4, 3.0, 4.6):
            add_box(bm_steel, (x_st, y_boom, 4.88), (0.06, 0.28, 0.28))
        # Secondary diagonal lateral braces anchoring the booms back to the drive column
        for x_br in (-2.40, +2.80):
            add_tube_segment(bm_steel, Vector((0.0, y_sgn * 1.05, 4.35)), Vector((x_br, y_boom, 4.86)), 0.085, segs=8)

        # Articulated 4-Sheave Roller-Battery Assemblies at BOTH +X (X=5.15..6.35) AND -X (X=-5.45..-4.25)!
        for x_sgn, x_ctr in ((+1.0, +5.75), (-1.0, -4.85)):
            # Rocker balance beam & side bracket plates supporting the 4 sheaves
            add_box(bm_steel, (x_ctr, y_boom, 5.14), (1.72, 0.36, 0.20))
            add_box(bm_steel, (x_ctr, y_sgn * (BULLWHEEL_R - 0.16), 5.26), (1.62, 0.07, 0.28))
            add_box(bm_steel, (x_ctr, y_sgn * (BULLWHEEL_R + 0.16), 5.26), (1.62, 0.07, 0.28))
            # Cable guide horn & top safety retainer frame
            add_box(bm_mgrey, (x_ctr + x_sgn * 0.84, y_sgn * BULLWHEEL_R, 5.28), (0.10, 0.38, 0.22))
            # 4 Articulated Steel Sheave Pulley Wheels per battery (top groove tangent at Z = 5.440 m!)
            sheave_r = 0.22
            z_axle = BULLWHEEL_Z - sheave_r  # Top groove hits Z = 5.440 m EXACT!
            rot_y = Matrix.Rotation(math.radians(90.0), 4, "X")
            for dx in (-0.60, -0.20, +0.20, +0.60):
                # Outer flanged steel wheel + dark center hub + axle bolt
                add_cylinder(bm_steel, (x_ctr + dx, y_sgn * BULLWHEEL_R, z_axle), sheave_r, sheave_r, 0.09, segs=16, rot=rot_y)
                add_cylinder(bm_mgrey, (x_ctr + dx, y_sgn * BULLWHEEL_R, z_axle), sheave_r * 0.52, sheave_r * 0.52, 0.14, segs=12, rot=rot_y)
                add_cylinder(bm_steel, (x_ctr + dx, y_sgn * BULLWHEEL_R, z_axle), 0.045, 0.045, 0.40, segs=8, rot=rot_y)

    for bm in (bm_gold, bm_dteal, bm_mgrey, bm_steel, bm_serv, bm_scr, bm_led):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("bullwheel_gold", bm_gold, mats["bullwheel_gold"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("drive_column_teal", bm_dteal, mats["drive_teal"], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        hst.link_mesh("machinery_pedestal", bm_mgrey, mats["machinery_grey"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("roller_arms_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=0.8),
        hst.link_mesh("pedestal_service_panels", bm_serv, mats["service"], smooth=False, auto_uv=False),
        hst.link_mesh("pedestal_telemetry_screens", bm_scr, mats["screen"], smooth=False, auto_uv=False),
        hst.link_mesh("pedestal_base_led", bm_led, mats["led"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 5: Planar-Per-Bay Curved Lounge Glazing + 2 Interactive `CITYDOR1` Sliding Doors
# ---------------------------------------------------------------------------
def add_planar_curtain_wall(
    bvh: BVHTree,
    stations_xy,
    z_lo: float,
    z_hi: float,
    bm_frame: bmesh.types.BMesh,
    bm_glass: bmesh.types.BMesh,
    opened_bays=(),
    transom_z: float | None = None,
    flip_normal: bool = False,
):
    """Build strictly planar-per-bay glazing (0.000 mm warp!) + architectural dark bronze mullions."""
    pts = [Vector((float(x), float(y), 0.0)) for x, y in stations_xy]
    n_pts = len(pts)
    normals = []
    for i in range(n_pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        n = t.cross(Z_AXIS).normalized()
        if flip_normal:
            n = -n
        normals.append(n)

    # Probe exact ceiling brow under ceramic shell at each station
    z_tops = []
    for p in pts:
        h_up = ray_z(bvh, p.x, p.y, 0.5 * (z_lo + z_hi), 1.0, 3.8)
        zh = min(z_hi, h_up - 0.015) if (h_up is not None and h_up > z_lo + 1.4) else z_hi
        z_tops.append(zh)

    head_frame, sill_frame = [], []
    for p, n, zh in zip(pts, normals, z_tops):
        head_frame.append([
            Vector((p.x, p.y, zh + 0.018)) - n * 0.048,
            Vector((p.x, p.y, zh + 0.018)) + n * 0.048,
            Vector((p.x, p.y, zh - 0.052)) + n * 0.048,
            Vector((p.x, p.y, zh - 0.052)) - n * 0.048,
        ])
        sill_frame.append([
            Vector((p.x, p.y, z_lo - 0.012)) - n * 0.048,
            Vector((p.x, p.y, z_lo - 0.012)) + n * 0.048,
            Vector((p.x, p.y, z_lo + 0.032)) + n * 0.048,
            Vector((p.x, p.y, z_lo + 0.032)) - n * 0.048,
        ])
    sj.sweep(bm_frame, head_frame, loop=False)
    sj.sweep(bm_frame, sill_frame, loop=False)

    # Vertical bronze mullions
    for p, n, zh in zip(pts, normals, z_tops):
        u = Z_AXIS.cross(n).normalized()
        ring = [
            Vector((p.x, p.y, z_lo)) + n * dn + u * du
            for dn, du in ((-0.046, -0.028), (0.046, -0.028), (0.046, 0.028), (-0.046, 0.028))
        ]
        sj.prism(bm_frame, ring, Z_AXIS * (zh - z_lo))

    # Strictly planar glass quads per bay
    for i in range(n_pts - 1):
        p0, p1 = pts[i], pts[i + 1]
        zh_bay = min(z_tops[i], z_tops[i + 1]) - 0.022
        u = (p1 - p0).normalized()
        bn = u.cross(Z_AXIS).normalized()
        if flip_normal:
            bn = -bn
        if i in opened_bays:
            if transom_z is not None and zh_bay > transom_z + 0.12:
                hst.add_beam(
                    bm_frame,
                    Vector((p0.x, p0.y, transom_z)),
                    Vector((p1.x, p1.y, transom_z)),
                    0.072, 0.050, up=bn,
                )
                v0 = bm_glass.verts.new(Vector((p0.x, p0.y, transom_z + 0.020)))
                v1 = bm_glass.verts.new(Vector((p1.x, p1.y, transom_z + 0.020)))
                v2 = bm_glass.verts.new(Vector((p1.x, p1.y, zh_bay)))
                v3 = bm_glass.verts.new(Vector((p0.x, p0.y, zh_bay)))
                bm_glass.faces.new((v0, v1, v2, v3))
            continue
        g0 = p0 + u * 0.020
        g1 = p1 - u * 0.020
        v0 = bm_glass.verts.new(Vector((g0.x, g0.y, z_lo + 0.024)))
        v1 = bm_glass.verts.new(Vector((g1.x, g1.y, z_lo + 0.024)))
        v2 = bm_glass.verts.new(Vector((g1.x, g1.y, zh_bay)))
        v3 = bm_glass.verts.new(Vector((g0.x, g0.y, zh_bay)))
        bm_glass.faces.new((v0, v1, v2, v3))

    return pts, z_tops, normals


def build_glazing_and_doors(shell_obj, mats, out_dir: Path):
    """Build panoramic outer lounge glazing, inner curved boarding-to-lounge glazing, and 2 CITYDOR1 doors."""
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_steel = bmesh.new()
    door_records = []

    # 1. Front-Left Panoramic Curved Oval Glazing (-X, -Y; 10 planar bays spanning 186..302 deg!)
    front_angs = np.linspace(math.radians(188.0), math.radians(300.0), 11)
    front_pts = [(-6.55 + 3.88 * math.cos(a), 8.60 * math.sin(a)) for a in front_angs]
    add_planar_curtain_wall(
        bvh, front_pts, LOUNGE_FLOOR_Z, LOUNGE_CEIL_Z + 0.02,
        bm_frame, bm_glass, opened_bays=(), flip_normal=True,
    )

    # 2. Rear-Left Panoramic Curved Oval Glazing (-X, +Y; 10 planar bays spanning 60..172 deg!)
    rear_angs = np.linspace(math.radians(60.0), math.radians(172.0), 11)
    rear_pts = [(-6.55 + 3.88 * math.cos(a), 8.60 * math.sin(a)) for a in rear_angs]
    add_planar_curtain_wall(
        bvh, rear_pts, LOUNGE_FLOOR_Z, LOUNGE_CEIL_Z + 0.02,
        bm_frame, bm_glass, opened_bays=(), flip_normal=True,
    )

    # 3. Inner Curved Lounge-to-Boarding-Deck Glazed Wall (X ~ -2.85, Y in [-5.80, +5.80])
    #    7 planar bays; Bay 1 (Y in [-3.40, -1.80], width 1.60 m) = `lounge_south_door`,
    #    Bay 5 (Y in [+1.80, +3.40], width 1.60 m) = `lounge_north_door`!
    inner_ys = [-5.80, -3.40, -1.80, -0.60, +0.60, +1.80, +3.40, +5.80]
    inner_pts = [(-2.82 - 0.018 * (y * y), y) for y in inner_ys]
    in_pts, _, _ = add_planar_curtain_wall(
        bvh, inner_pts, LOUNGE_FLOOR_Z - 0.01, LOUNGE_CEIL_Z + 0.02,
        bm_frame, bm_glass, opened_bays=(1, 5),
        transom_z=LOUNGE_FLOOR_Z + DOOR_HEIGHT_M, flip_normal=False,
    )

    def add_sliding_door(door_id, p0, p1, slide_vec, track_offset=-0.055):
        out_n = (p1 - p0).cross(Z_AXIS).normalized()  # Points +X toward boarding deck!
        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
            p0, p1, LOUNGE_FLOOR_Z, LOUNGE_FLOOR_Z + DOOR_HEIGHT_M - 0.03,
            out_n, track_offset=track_offset, handle_height=DOOR_HANDLE_H, handle_side=0.22,
        )
        piv = Vector((p0.x, p0.y, LOUNGE_FLOOR_Z))
        u_bay = (p1 - p0).normalized()
        yaw_bay = math.atan2(u_bay.y, u_bay.x)
        glb, sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
                ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
                ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
            ],
            pivot=piv, closed_yaw_rad=yaw_bay, link_mesh_fn=hst.link_mesh,
        )
        door_records.append({
            "id": door_id, "glb": str(glb), "glb_sha256": sha,
            "kind": "sliding", "initial_open": False,
            "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "closed_yaw_deg": round(math.degrees(yaw_bay), 3),
            "swing_deg": 0.0,
            "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
            "z_range": [round(LOUNGE_FLOOR_Z, 3), round(LOUNGE_FLOOR_Z + DOOR_HEIGHT_M - 0.03, 3)],
            "interact_radius": 2.8, "sky_vis": 0.72, "warm_lamp": 0.42, "ao": 0.88,
        })
        hst.add_beam(bm_steel, p0 + Z_AXIS * (LOUNGE_FLOOR_Z + 0.006), p1 + Z_AXIS * (LOUNGE_FLOOR_Z + 0.006), 0.11, 0.010, up=out_n)

    # Interactive Door #1: South Boarding-to-Lounge Sliding Door (slides south behind bay 0!)
    s_p0, s_p1 = in_pts[1], in_pts[2]
    add_sliding_door("lounge_south_door", s_p0, s_p1, -(s_p1 - s_p0) * 0.94, track_offset=-0.055)
    # Interactive Door #2: North Boarding-to-Lounge Sliding Door (slides north behind bay 6!)
    n_p0, n_p1 = in_pts[5], in_pts[6]
    add_sliding_door("lounge_north_door", n_p0, n_p1, (n_p1 - n_p0) * 0.94, track_offset=-0.055)

    for bm in (bm_frame, bm_glass, bm_steel):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("door_threshold_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 6: Curved Glowing Entry Steps, Boarding Plaza, Balustrades, Queue Stanchions & Route Totem
# ---------------------------------------------------------------------------
def build_boarding_deck_steps_and_furniture(mats):
    objs = []

    # 1. 4 Curved Illuminated Front Entry Steps (`entry_steps`, max riser = 0.1625 m <= 0.165 m!)
    #    Step 0 (Z = 0.1625 m >= 0.150 m street lift!) sits cleanly at Y = -8.52..-8.04 so ALL 3 city
    #    street access_start approaches ((-1.63,-8.61), (+0.78,-11.61), (+1.90,-9.15)) climb seamlessly!
    bm_steps = bmesh.new()
    bm_sled = bmesh.new()
    step_defs = [
        (2.74, -8.52, -8.04, STEP_LEVELS[0], 0.000),
        (2.68, -8.08, -7.62, STEP_LEVELS[1], STEP_LEVELS[0] - 0.02),
        (2.64, -7.66, -7.20, STEP_LEVELS[2], STEP_LEVELS[1] - 0.02),
    ]
    for rx, y_front, y_back, z_top, z_bot in step_defs:
        pts_s = []
        led_arc = []
        for k in range(19):
            u = -1.0 + 2.0 * k / 18.0
            x = rx * u
            y = y_front + 0.26 * (u * u)
            pts_s.append(Vector((x, y, 0.0)))
            if 1 <= k <= 17:
                led_arc.append(Vector((x, y - 0.012, z_top - 0.022)))
        pts_s.append(Vector((rx, y_back, 0.0)))
        pts_s.append(Vector((-rx, y_back, 0.0)))
        sj.top_slab(bm_steps, pts_s, z_top, z_bot, bevel=0.009)
        for p0, p1 in zip(led_arc, led_arc[1:]):
            add_tube_segment(bm_sled, p0, p1, 0.014, segs=5)
    # 4th glowing under-nosing cove strip right at the boarding deck top riser (Y = -7.22, Z = 0.630 m)!
    top_led = [Vector((2.58 * (-1.0 + 2.0 * k / 16.0), -7.24 + 0.20 * ((-1.0 + 2.0 * k / 16.0) ** 2), DECK_Z - 0.022))
               for k in range(17)]
    for p0, p1 in zip(top_led, top_led[1:]):
        add_tube_segment(bm_sled, p0, p1, 0.014, segs=5)

    # 2. Level Cast-Concrete Boarding Plaza Deck (`boarding_deck`, Z = 0.650 m)
    bm_deck = bmesh.new()
    deck_poly = [
        (-2.80, -7.24), (2.82, -7.24), (4.70, -7.12), (6.75, -6.28),
        (8.22, -5.12), (8.98, -3.10), (9.20, 0.00), (8.90, 3.10),
        (8.05, 5.55), (6.75, 7.22), (4.45, 8.15), (1.70, 8.42),
        (-1.50, 8.38), (-3.15, 7.25), (-3.35, 4.20), (-2.95, 0.00),
        (-3.35, -4.20), (-3.05, -6.40),
    ]
    floor_slab(bm_deck, deck_poly, DECK_Z, DECK_Z - 0.07)

    # 3. Frameless Glass + Warm Brushed Brass Perimeter Balustrades (`BALUSTRADE_H = 1.05 m`)
    bm_bglass = bmesh.new()
    bm_bbrass = bmesh.new()

    def add_brass_balustrade(pts_xy, z_base):
        pts = [Vector((float(x), float(y), z_base)) for x, y in pts_xy]
        n = len(pts)
        shoe_secs, rail_secs = [], []
        for i in range(n):
            if i == 0:
                t = (pts[1] - pts[0]).normalized()
            elif i == n - 1:
                t = (pts[-1] - pts[-2]).normalized()
            else:
                t = (pts[i + 1] - pts[i - 1]).normalized()
            no = t.cross(Z_AXIS).normalized()
            p = pts[i]
            shoe_secs.append([
                p - no * 0.032, p + no * 0.032,
                p + no * 0.032 + Z_AXIS * 0.088, p - no * 0.032 + Z_AXIS * 0.088,
            ])
            rc = p + Z_AXIS * BALUSTRADE_H
            rail_secs.append([
                rc - no * 0.026 - Z_AXIS * 0.022, rc + no * 0.026 - Z_AXIS * 0.022,
                rc + no * 0.026 + Z_AXIS * 0.022, rc - no * 0.026 + Z_AXIS * 0.022,
            ])
            # Slender brass post at every corner station
            add_cylinder(bm_bbrass, p + Z_AXIS * (0.5 * BALUSTRADE_H), 0.024, 0.024, BALUSTRADE_H, segs=8)
        sj.sweep(bm_bbrass, shoe_secs, loop=False)
        sj.sweep(bm_bbrass, rail_secs, loop=False)
        for p0, p1 in zip(pts, pts[1:]):
            bm_bglass.faces.new((
                bm_bglass.verts.new(p0 + Z_AXIS * 0.080),
                bm_bglass.verts.new(p1 + Z_AXIS * 0.080),
                bm_bglass.verts.new(p1 + Z_AXIS * (BALUSTRADE_H - 0.020)),
                bm_bglass.verts.new(p0 + Z_AXIS * (BALUSTRADE_H - 0.020)),
            ))

    # Front-right & East boarding plaza perimeter balustrade (stops cleanly at rear-right buttress!)
    add_brass_balustrade([
        (2.85, -7.20), (4.65, -7.02), (6.62, -6.18), (8.08, -5.02),
        (8.82, -3.05), (9.04, 0.00), (8.75, 3.05), (7.92, 5.45), (6.75, 6.45),
    ], DECK_Z)
    # Rear boarding plaza perimeter balustrade (from rear-right buttress west to lounge corner)
    add_brass_balustrade([
        (5.25, 7.68), (4.35, 8.02), (1.70, 8.28), (-1.45, 8.24), (-2.95, 7.20),
    ], DECK_Z)

    # 4. Brushed-Steel Queue Stanchions & Horizontal Handrails (matching cable_station-clean.png!)
    #    Positioned cleanly on front-center-right deck (X in [+0.75, +4.15], Y in [-5.40, -3.10]),
    #    leaving a HUGE >= 2.2 m clear arrival corridor from front steps -> lounge doors AND
    #    a wide >= 2.0 m unobstructed 360-deg loop around the central bullwheel pedestal!
    bm_queue = bmesh.new()
    queue_lanes = [
        [(0.95, -5.25), (2.05, -5.25), (3.15, -5.25), (4.10, -5.25)],
        [(0.95, -4.15), (2.05, -4.15), (3.15, -4.15)],
        [(0.95, -3.15), (2.05, -3.15), (3.15, -3.15), (4.10, -3.15)],
    ]
    for lane in queue_lanes:
        pts_l = [Vector((x, y, DECK_Z)) for x, y in lane]
        for p in pts_l:
            add_cylinder(bm_queue, p + Z_AXIS * 0.014, 0.105, 0.090, 0.028, segs=12)
            add_cylinder(bm_queue, p + Z_AXIS * 0.48, 0.028, 0.026, 0.96, segs=10)
        for p0, p1 in zip(pts_l, pts_l[1:]):
            add_tube_segment(bm_queue, p0 + Z_AXIS * 0.94, p1 + Z_AXIS * 0.94, 0.022, segs=8)
            add_tube_segment(bm_queue, p0 + Z_AXIS * 0.54, p1 + Z_AXIS * 0.54, 0.016, segs=8)

    # 5. Sleek Glowing Cyan Transit Departure & Route Totem Display (`role=20 control_screen`)
    #    Positioned gracefully at the front-right arrival plaza (X=+5.95, Y=-5.45) clear of bullwheel sightlines!
    bm_totem_st = bmesh.new()
    bm_totem_oak = bmesh.new()
    bm_totem_scr = bmesh.new()
    t_loc = Vector((5.95, -5.45, DECK_Z))
    t_yaw = math.radians(38.0)
    t_rot = Matrix.Rotation(t_yaw, 4, "Z")
    add_box(bm_totem_st, t_loc + t_rot @ Vector((0.0, 0.0, 0.035)), (0.98, 0.28, 0.07), t_rot)
    add_box(bm_totem_st, t_loc + t_rot @ Vector((0.0, 0.0, 1.00)), (0.88, 0.16, 1.92), t_rot)
    add_box(bm_totem_oak, t_loc + t_rot @ Vector((-0.46, 0.0, 1.00)), (0.05, 0.19, 1.94), t_rot)
    add_box(bm_totem_oak, t_loc + t_rot @ Vector((+0.46, 0.0, 1.00)), (0.05, 0.19, 1.94), t_rot)
    add_box(bm_totem_oak, t_loc + t_rot @ Vector((0.0, 0.0, 1.98)), (0.98, 0.20, 0.05), t_rot)
    # Double-sided glowing cyan route & departure schedule screens (front & back!)
    uv_scr = bm_totem_scr.loops.layers.uv.new("UVMap")
    for sgn in (-1.0, 1.0):
        pts_q = [(-0.37, sgn * 0.086, 0.82), (0.37, sgn * 0.086, 0.82), (0.37, sgn * 0.086, 1.80), (-0.37, sgn * 0.086, 1.80)]
        if sgn > 0:
            pts_q = list(reversed(pts_q))
        vs = [bm_totem_scr.verts.new(t_loc + t_rot @ Vector(q)) for q in pts_q]
        f = bm_totem_scr.faces.new(vs)
        for lp, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            lp[uv_scr].uv = uv

    for bm in (bm_steps, bm_sled, bm_deck, bm_bglass, bm_bbrass, bm_queue, bm_totem_st, bm_totem_oak, bm_totem_scr):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    o_queue = hst.link_mesh("boarding_queue_stanchions", bm_queue, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0)
    o_queue["detail"] = 2  # Retires cleanly at LOD4 while staying crisp near/mid!

    objs.extend([
        hst.link_mesh("entry_steps", bm_steps, mats["concrete"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("entry_step_leds", bm_sled, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("boarding_deck", bm_deck, mats["concrete"], smooth=True, sharp_deg=35.0, uv_scale=0.38),
        hst.link_mesh("balustrade_glass", bm_bglass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("balustrade_brass", bm_bbrass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        o_queue,
        hst.link_mesh("route_totem_steel", bm_totem_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=0.8),
        hst.link_mesh("route_totem_oak", bm_totem_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("route_totem_screen", bm_totem_scr, mats["screen"], smooth=False, auto_uv=False),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 7: Glazed Waiting Lounge Interior (Oak Floor, Circular LED Halos, Slat Walls, Concierge & Shelves)
# ---------------------------------------------------------------------------
def build_lounge_interior_millwork(mats):
    objs = []

    # 1. Warm Honey-Oak Lounge Interior Floor (`lounge_oak_floor`, Z = 0.660 m)
    bm_fl = bmesh.new()
    fl_poly = []
    for k in range(44):
        a = math.tau * k / 44.0
        ca, sa = math.cos(a), math.sin(a)
        rx = 4.10 if ca <= 0 else 3.78   # Spans cleanly to meet inner curtain wall at X=-2.82!
        ry = 8.75
        fl_poly.append((-6.55 + rx * ca, ry * sa))
    floor_slab(bm_fl, fl_poly, LOUNGE_FLOOR_Z, LOUNGE_FLOOR_Z - 0.05)

    # 2. Twin Glowing Circular Ceiling LED Cove Rings + Oak Ceiling Medallions (signature of clean image!)
    bm_cled = bmesh.new()
    bm_coak = bmesh.new()
    for cx, cy, rx, ry in [
        (-6.20, -4.35, 1.95, 1.75),
        (-5.90,  0.00, 1.65, 1.55),
        (-6.20, +4.35, 1.95, 1.75),
    ]:
        segs = 44
        inner_m = [
            bm_coak.verts.new((cx + (rx - 0.08) * math.cos(math.tau * k / segs),
                               cy + (ry - 0.08) * math.sin(math.tau * k / segs), LOUNGE_CEIL_Z - 0.015))
            for k in range(segs)
        ]
        bm_coak.faces.new(list(reversed(inner_m)))
        ri = [
            bm_cled.verts.new((cx + (rx - 0.06) * math.cos(math.tau * k / segs),
                               cy + (ry - 0.06) * math.sin(math.tau * k / segs), LOUNGE_CEIL_Z - 0.025))
            for k in range(segs)
        ]
        ro = [
            bm_cled.verts.new((cx + (rx + 0.06) * math.cos(math.tau * k / segs),
                               cy + (ry + 0.06) * math.sin(math.tau * k / segs), LOUNGE_CEIL_Z - 0.025))
            for k in range(segs)
        ]
        for k in range(segs):
            kn = (k + 1) % segs
            bm_cled.faces.new((ri[k], ro[k], ro[kn], ri[kn]))
    for bm_c in (bm_cled, bm_coak):
        bm_c.normal_update()
        for f in bm_c.faces:
            if f.normal.z > 0.0:
                f.normal_flip()

    # 3. Vertical Warm Cedar Wood-Slat Accent Core Dividers (matching the slatted wood walls in clean image!)
    bm_slats = bmesh.new()
    slat_h = LOUNGE_CEIL_Z - LOUNGE_FLOOR_Z - 0.04
    # Flanking the West solid ceramic pier behind the concierge & bookshelves
    for y_start, y_end, x_pos in [(-2.65, -2.02, -9.35), (2.05, 2.75, -9.35)]:
        for ys in np.linspace(y_start, y_end, 8):
            add_box(bm_slats, (x_pos, ys, LOUNGE_FLOOR_Z + 0.5 * slat_h), (0.09, 0.042, slat_h))
    # Sculptural curved wood-slat acoustic screen backing the ticket/info concierge counter!
    for k in range(18):
        ys = -1.35 + 2.70 * k / 17.0
        xs = -6.78 - 0.18 * math.cos(math.pi * (k / 17.0 - 0.5))
        add_box(bm_slats, (xs, ys, LOUNGE_FLOOR_Z + 0.5 * slat_h), (0.08, 0.045, slat_h))

    # 4. Built-In Backlit Warm Oak Bookshelves (matching glowing shelf bays inside left lounge of clean image!)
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
                p1 = base + rot @ Vector((+0.46 * width, depth * 0.34, zh - 0.024))
                hst.add_beam(bm_bc_led, p0, p1, 0.008, 0.006)
        add_box(bm_bc_fr, base + rot @ Vector((0.0, -0.02, 0.02)), (width - 0.02, depth - 0.06, 0.04), rot)

    # 5. Built-In Curved Ticket & Transit Info Concierge Counter (X=-5.75, Y=+0.05, Z_top = LOUNGE_FLOOR_Z + 0.96 m)
    bm_desk_st = bmesh.new()
    bm_desk_scr = bmesh.new()
    dc_x, dc_y = CONCIERGE_DESK_XY
    dc_rot = Matrix.Rotation(math.radians(CONCIERGE_DESK_YAW), 4, "Z")
    dc_base = Vector((dc_x, dc_y, LOUNGE_FLOOR_Z))
    # Fluted warm oak base cabinet + pale stone counter top + warm toe-kick LED!
    add_box(bm_bc_oak, dc_base + dc_rot @ Vector((0.0, 0.0, 0.46)), (2.40, 0.78, 0.90), dc_rot)
    for sx in np.linspace(-1.12, 1.12, 20):
        add_box(bm_bc_oak, dc_base + dc_rot @ Vector((sx, -0.40, 0.46)), (0.042, 0.028, 0.88), dc_rot)
    add_box(bm_desk_st, dc_base + dc_rot @ Vector((0.0, -0.03, 0.935)), (2.52, 0.90, 0.055), dc_rot)
    # Recessed counter toe-kick warm LED strip
    hst.add_beam(
        bm_bc_led,
        dc_base + dc_rot @ Vector((-1.15, -0.41, 0.035)),
        dc_base + dc_rot @ Vector((+1.15, -0.41, 0.035)),
        0.012, 0.010,
    )
    # Suspended overhead glowing cyan ticket/departure header screen above concierge counter!
    add_box(bm_bc_fr, dc_base + dc_rot @ Vector((0.0, 0.15, 2.38)), (1.76, 0.10, 0.56), dc_rot)
    add_tube_segment(bm_bc_fr, dc_base + dc_rot @ Vector((-0.68, 0.15, 2.66)), dc_base + dc_rot @ Vector((-0.68, 0.15, 2.98)), 0.020, segs=6)
    add_tube_segment(bm_bc_fr, dc_base + dc_rot @ Vector((+0.68, 0.15, 2.66)), dc_base + dc_rot @ Vector((+0.68, 0.15, 2.98)), 0.020, segs=6)
    uv_ds = bm_desk_scr.loops.layers.uv.new("UVMap")
    vs_ds = [
        bm_desk_scr.verts.new(dc_base + dc_rot @ Vector(q))
        for q in ((-0.82, 0.095, 2.14), (0.82, 0.095, 2.14), (0.82, 0.095, 2.62), (-0.82, 0.095, 2.62))
    ]
    f_ds = bm_desk_scr.faces.new(vs_ds)
    for lp, uv in zip(f_ds.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        lp[uv_ds].uv = uv

    for bm in (bm_fl, bm_slats, bm_bc_oak, bm_bc_led, bm_bc_fr, bm_desk_st, bm_desk_scr):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        hst.link_mesh("lounge_oak_floor", bm_fl, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("lounge_ceiling_leds", bm_cled, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("lounge_ceiling_oak", bm_coak, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("lounge_wood_slats", bm_slats, mats["slatted_oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("lounge_builtin_oak", bm_bc_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("lounge_shelf_leds", bm_bc_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("lounge_builtin_frames", bm_bc_fr, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("lounge_concierge_stone", bm_desk_st, mats["concrete"], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        hst.link_mesh("lounge_concierge_screen", bm_desk_scr, mats["screen"], smooth=False, auto_uv=False),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 8: Walkable Collision (`collision.json`) & `walk_spec.json` (`instances: [0, 1, 3]`)
# ---------------------------------------------------------------------------
def export_walkable_collision(shell_obj, out_dir: Path):
    walk_tris, wall_tris = [], []

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None, z_max_filter=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            if z_max_filter is not None and min(p.z for p in pts) > z_max_filter:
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

    # Walkable horizontal decks, curved steps, and warm oak lounge floor!
    for name in ("entry_steps", "boarding_deck", "lounge_oak_floor"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    # Flush entry threshold walk apron bridging street access path (Y=-9.77, Z~0.14..0.158)
    # seamlessly onto Step 0 (Y=-8.50, Z=0.1625) so steep hillside pads never dip below street level.
    apron_quads = [
        ((-4.50, -10.60, 0.142), (4.50, -10.60, 0.142), (4.50, -8.35, 0.156), (-4.50, -8.35, 0.156)),
    ]
    for a, b, c, d in apron_quads:
        walk_tris.append([list(a), list(b), list(c)])
        walk_tris.append([list(a), list(c), list(d)])

    # Wall collision: closed glazing, balustrades, machinery pedestal, queue stanchions, concierge desk,
    # bookshelves, slat walls & route totem!
    for name in (
        "architectural_glass", "balustrade_glass", "machinery_pedestal",
        "boarding_queue_stanchions", "lounge_builtin_oak", "lounge_wood_slats", "route_totem_steel",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_filter=3.60)

    # Decimated lower ceramic shell vertical walls (below Z = 3.8 m, omitting upper dome & arch!)
    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.ops.object.select_all(action="DESELECT")
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 2200 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.55, z_max_filter=3.80)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    dz, lz = DECK_Z, LOUNGE_FLOOR_Z
    # Route 1: Front street access -> 4 curved glowing steps -> boarding deck -> through opened
    #          lounge_south_door -> waiting lounge loop -> through opened lounge_north_door ->
    #          bullwheel north & east walkaround -> back to front arrival plaza!
    route_main = [
        [ 0.00, -8.32, STEP_LEVELS[0]],  # Step 0 (0.1625 m, proud of 0.15 m street path!)
        [ 0.00, -7.85, STEP_LEVELS[1]],  # Step 1 (0.3250 m)
        [ 0.00, -7.42, STEP_LEVELS[2]],  # Step 2 (0.4875 m)
        [ 0.00, -6.55, dz],              # Boarding plaza arrival
        [-1.35, -5.60, dz],              # Clear west avenue beside queue stanchions
        [-1.45, -2.60, dz],              # Line up dead-center with lounge_south_door!
        [-2.94, -2.60, lz],              # Straight through opened lounge_south_door!
        [-4.25, -2.60, lz],              # Inside warm oak waiting lounge (south gallery)
        [-4.65, -4.60, lz],              # Panoramic south lounge vista
        [-4.35, -2.00, lz],              # Northbound gallery in front of concierge desk
        [-4.25,  0.05, lz],              # Center concierge & info gallery
        [-4.25,  2.60, lz],              # Line up dead-center with lounge_north_door!
        [-2.94,  2.60, lz],              # Straight through opened lounge_north_door!
        [-1.45,  2.60, dz],              # Back out onto north boarding deck
        [ 0.25,  4.45, dz],              # North side of monumental bullwheel pedestal
        [ 3.45,  4.10, dz],              # Northeast panoramic deck
        [ 4.90,  0.00, dz],              # East boarding edge overlooking cable departure!
        [ 4.85, -2.40, dz],              # Southeast boarding plaza
        [ 1.80, -2.40, dz],              # South of bullwheel pedestal (north of queue stanchions!)
        [-1.00, -2.60, dz],
        [-1.00, -6.10, dz],              # Back to front arrival landing!
    ]

    # Route 2: Front steps -> wide east boarding corridor -> full 360-deg bullwheel inspection loop!
    route_bullwheel = [
        [ 0.00, -8.32, STEP_LEVELS[0]],
        [ 0.00, -7.85, STEP_LEVELS[1]],
        [ 0.00, -7.42, STEP_LEVELS[2]],
        [ 0.00, -6.45, dz],
        [ 3.85, -6.30, dz],              # South of queue stanchions (clear of east stanchion at 4.10, -5.25!)
        [ 4.95, -5.85, dz],              # Clean curve east of stanchions & west of route totem (5.95, -5.45)
        [ 5.45, -3.40, dz],              # East boarding lane
        [ 6.10,  0.00, dz],              # East panoramic observation edge
        [ 4.25,  4.25, dz],              # North-east corner (clear of buttress!)
        [ 0.00,  5.20, dz],              # North panoramic boarding edge
        [-2.20,  3.50, dz],              # West side of bullwheel pedestal (clear of R=1.92 pedestal!)
        [-2.38,  1.60, dz],              # Centered cleanly between pedestal (-1.92) & lounge glass (-2.82)!
        [-2.38,  0.00, dz],
        [-2.38, -1.60, dz],
        [-1.35, -5.60, dz],
        [ 0.00, -6.45, dz],
    ]

    walk_spec = {
        "id": "cable_station",
        "instances": [0, 1, 3],
        "routes": [
            {"name": "entry_lounge_and_boarding_loop", "prepend_access": True, "points": route_main},
            {"name": "boarding_bullwheel_walkaround",  "prepend_access": True, "points": route_bullwheel},
        ],
        "door_checks": [
            {"name": "lounge_south_door", "from": [-1.55, -2.60, dz], "to": [-4.25, -2.60, lz]},
            {"name": "lounge_north_door", "from": [-1.55, +2.60, dz], "to": [-4.25, +2.60, lz]},
        ],
        "barriers": [
            {"name": "lounge_center_glass",       "from": [-1.55,  0.00, dz], "to": [-4.25,  0.00, lz]},
            {"name": "lounge_front_oval_glass",   "from": [-5.20, -6.50, lz], "to": [-5.20, -9.80, lz]},
            {"name": "lounge_rear_oval_glass",    "from": [-5.20, +6.50, lz], "to": [-5.20, +9.80, lz]},
            {"name": "deck_east_balustrade",      "from": [ 7.20,  0.00, dz], "to": [10.40,  0.00, dz]},
            {"name": "deck_front_r_balustrade",   "from": [ 5.80, -4.80, dz], "to": [ 7.40, -7.40, dz]},
            {"name": "deck_north_balustrade",     "from": [ 1.20,  6.80, dz], "to": [ 1.20,  9.60, dz]},
            {"name": "bullwheel_pedestal_base",   "from": [ 3.30,  0.00, dz], "to": [ 0.00,  0.00, dz]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 9: Zero-Conflict UV1 Packing & Cycles OPTIX GI Lightmap Bake (GPU Lock!)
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
            ("CONVEX", 0.0028), ("AABB", 0.0032), ("AABB", 0.0046),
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

    with gpu_lock(GPU_LOCK_PATH, owner="e2-cable-station"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=72.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.11, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "balustrade_glass"):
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
        saved_metal = []
        for m in bpy.data.materials:
            if m.node_tree:
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf:
                    if bsdf.inputs["Emission Strength"].default_value > 0:
                        saved_emit.append((bsdf, bsdf.inputs["Emission Strength"].default_value))
                        bsdf.inputs["Emission Strength"].default_value = 0.0
                    if bsdf.inputs["Metallic"].default_value > 0.01:
                        saved_metal.append((bsdf, bsdf.inputs["Metallic"].default_value))
                        bsdf.inputs["Metallic"].default_value = 0.0
        img_sky = setup_bake_image("_BakeSky")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        sky_raw, sky_mask = read_bake(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles Warm Station Canopy, Bullwheel & Lounge GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val
        for bsdf, val in saved_metal:
            bsdf.inputs["Metallic"].default_value = val * 1.65

        bake_lights = []
        for lname, loc, energy, radius in [
            ("_BL_LoungeS",    (-6.20, -4.35, LOUNGE_CEIL_Z - 0.35), 440, 0.80),
            ("_BL_LoungeC",    (-5.60,  0.00, LOUNGE_CEIL_Z - 0.35), 420, 0.80),
            ("_BL_LoungeN",    (-6.20, +4.35, LOUNGE_CEIL_Z - 0.35), 440, 0.80),
            ("_BL_CanopyW",    ( 0.00, -4.80, CANOPY_SOFFIT_MIN_Z - 0.35), 520, 1.20),
            ("_BL_CanopyE",    ( 4.50,  0.00, CANOPY_SOFFIT_MIN_Z - 0.30), 620, 1.40),
            ("_BL_CanopyN",    ( 0.00, +4.80, CANOPY_SOFFIT_MIN_Z - 0.35), 520, 1.20),
            ("_BL_Steps",      ( 0.00, -7.80, 1.40), 220, 0.85),
            ("_BL_SpandrelS",  (-3.30, -6.50, 5.85), 260, 0.70),
            ("_BL_SpandrelN",  (-3.30, +6.50, 5.85), 260, 0.70),
            ("_BL_ArchCrest",  (-5.50,  0.00, 9.20), 260, 1.00),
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
        for bsdf, val in saved_metal:
            bsdf.inputs["Metallic"].default_value = val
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
    p.add_argument("--bake-samples", type=int, default=128)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo source SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_station_materials(a.scans)

    shell, finish = build_station_ceramic_shell(mats)
    pv_objs, laminate = build_station_pv_laminate(shell, mats)
    arch_objs = build_teal_soffit_and_voronoi(mats)
    mech_objs = build_bullwheel_and_drive(mats)
    glaze_objs, door_records = build_glazing_and_doors(shell, mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    site_objs = build_boarding_deck_steps_and_furniture(mats)
    int_objs = build_lounge_interior_millwork(mats)

    # CRITICAL: keep Tripo_Carved_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, *arch_objs, *mech_objs, *glaze_objs, *site_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "cable_station"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    print(
        f"AAA cable_station: {len(all_objs)} parts, {total_tris:,} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"span={np.round(span, 4).tolist()}",
        flush=True,
    )

    if total_tris > 59000:
        raise ValueError(f"Architecture exceeds LOD0 budget ({total_tris} > 59000)")
    if abs(lo[2]) > 0.002:
        raise ValueError(f"Ground datum lo[2] must be 0.000, got {lo[2]:.4f}")
    if not (21.75 <= span[0] <= 22.25 and 19.23 <= span[1] <= 19.83 and 10.78 <= hi[2] <= 10.98):
        raise ValueError(f"Bounds out of strict settlement.py contract: lo={lo}, hi={hi}, span={span}")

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
        "id": "cable_station",
        "kind": "cable_station",
        "floors": 1,
        "backend": "Tripo H3.1-guided OpenVDB sculptural shell + CAD bullwheel drive & glazed lounge + CC0 prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], 0.0]],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": 2, "handle": 4},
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
        "shell_finish": finish,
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
