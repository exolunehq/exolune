"""AAA Tripo-guided architectural shell & CAD millwork generator for `shell_crescent`
("Lot C1b — 2-storey crescent courtyard habitat", 26 city instances, 1:1 human scale).

Architecture Layer (Layer 1 of 3):
  - Normalizes the 1.95M-tri Tripo H3.1 HD sculpture (`yaw=-90 deg`, XY footprint
    preserved at `29.35 x 18.54 m` [0% drift for settlement.py pads], height calibrated
    `7.00 -> 7.91 m` via `Z_SCALE=1.13` so BOTH storeys exceed `2.70 m` clear ceiling!).
  - Carves a spotless Class-A hollow monolithic white ceramic crescent shell
    (`Tripo_Carved_Shell`) via Blender 5.2 OpenVDB SDF with open central oval sky oculus,
    soaring double-height rotunda drum opening, sculpted concave left & right wing mouths,
    arched inner-left entry portal, rear L1 panoramic garden window, recessed L2 rear
    panoramic sky-loggia, and smooth faired normals (`shell_finish`).
  - Fits coupled 2-wing photovoltaic laminates (`solar_pv_arrays` + `solar_pv_frames`)
    using immutable `roof_laminate.py`, verified across all 5 LOD levels with zero roof
    breakthrough and >= 13 mm guaranteed clearance.
  - Builds 1:1 CAD architectural millwork matching `shell_crescent-clean.png`:
    crescent travertine forecourt plaza + low approach step 0 (`Z=0.155 m` proud of
    `PATH_LIFT=0.15 m`) + glowing bollards + buried hillside stone plinth (`Z=-1.80 m`),
    warm oak L1 & L2 interior floors, double-height rotunda glass drum with 4 suspended
    concentric glowing golden ring chandeliers, recessed warm oak ceilings & LED cove
    halos, dark-teal shell-scribed reveals, planar-per-bay `arch_glass` curtain walls,
    vertical beveled cedar louvers on BOTH left & right cheeks scribed to the shell,
    true 1:1 open-riser spiral staircase (`22` risers @ `0.1636 m`, glass guard `1.02 m`),
    1:1 curved glass balustrades (`1.05 m`) along L2 mezzanine & L2 rear sky-loggia,
    1:1 kitchen island (`0.91 m`), built-in backlit oak bookcases & bedroom headboard
    wall, sheer wave-fold linen curtains, and 4 `CITYDOR1` interactive doors via
    `interactive_doors.py` (`main_entry`, `rotunda_entry_slide`, `right_patio_slide`,
    `l2_terrace_slide`).
  - Exports walkable `collision.json`, `walk_spec.json`, `doors.json`, `doors/*.glb`,
    0-conflict UV1 Cycles lightmap (`lightmap.png`), `master.blend`, `master.glb`,
    and `source.json`.
"""
import argparse
import ctypes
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
import hero_shell_tripo as v10
import interactive_doors
import roof_laminate
import shell_finish
import shell_joinery as joinery
import surface_contacts

RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/shell_crescent/tripo-out/shell-crescent-fd799cda/model.glb"
)
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# Exact 1:1 Human-Scale Calibration (`Walker::Eye = 1.68 m`)
# Preserve XY footprint (0.0% drift vs 29.34 x 18.54 m so all 26 settlement pads stay valid!)
# Calibrate Z smoothly by Z_SCALE = 1.13 (7.001 m -> 7.911 m, strictly inside 7.60..8.10 m)
# ---------------------------------------------------------------------------
BASE_HEIGHT_M = 7.0012
Z_SCALE = 1.13
HEIGHT_M = round(BASE_HEIGHT_M * Z_SCALE, 4)  # 7.9114 m

STEP0_Z = 0.155        # Step 0 apron proud of Exolune PATH_LIFT = 0.15 m
PATIO_Z = 0.300        # Crescent forecourt travertine plaza (riser 0.145 m <= 0.17 m)
FLOOR_L1_Z = 0.320     # Ground interior warm oak floor (threshold 20 mm)
CEIL_L1_Z = 3.420      # L1 underside under L2 slab -> 3.100 m clear L1 ceiling!
FLOOR_L2_Z = 3.920     # L2 upper mezzanine/suite oak floor (0.500 m structural cavity)
LOGGIA_L2_Z = 3.900    # L2 recessed rear sky-loggia timber deck (20 mm weather step)
SKIRT_BOTTOM_Z = -1.800

SHELL_WALL_M = 0.360
SDF_VOXEL_M = 0.052
SHELL_TRI_TARGET = 31500

# Central 2-storey glass rotunda & oval sky oculus (measured from Tripo H3.1 draft)
ROTUNDA_CX = 1.00
ROTUNDA_CY = -0.75
ROTUNDA_RX = 3.35
ROTUNDA_RY = 3.85

OCULUS_CX = 1.00
OCULUS_CY = -1.05
OCULUS_RX = 1.82
OCULUS_RY = 2.08

# True 1:1 architectural ergonomic heights
BALUSTRADE_HEIGHT_M = 1.05
STAIR_GUARD_HEIGHT_M = 1.02
KITCHEN_COUNTER_HEIGHT_M = 0.910
DOOR_HEIGHT_M = 2.340

# Interior sculptural spiral staircase linking L1 (0.320 m) -> L2 (3.920 m)
# Rise = 3.600 m, 22 risers -> 0.1636 m riser <= 0.170 m!
WELL_12 = Vector((-3.25, 3.65, 0.0))
RADIUS_12 = 1.42
RISERS_12 = 22
START_12 = 290.0   # enters smoothly from L1 central atrium (-70 deg, 3.0 m clear!)
END_12 = 25.0      # lands cleanly facing due East (0 deg, 1.9 m clear!) into wide L2 panoramic gallery!

# Primary entry on crescent forecourt axis (directly aligned with rotunda front door!)
PRIMARY_ENTRY_XY = (1.00, -6.20)

# Built-in backlit architectural bookcases: wall-scribed dynamically onto Tripo_Carved_Shell!
# Format: (name, probe_x, probe_y, dir_x, dir_y, z_base, width, depth, height, shelves)
# Ray casts from (probe_x, probe_y) along (dir_x, dir_y) to find the exact curved inner wall
# and seats the bookcase flush against it facing inward!
BOOKCASE_PROBES = [
    ("dining_rear_l",  -9.60,  1.20, -0.30,  0.95, FLOOR_L1_Z, 2.05, 0.36, 2.55, 5),
    ("dining_rear_c",  -6.80,  2.20, -0.15,  0.99, FLOOR_L1_Z, 2.10, 0.36, 2.55, 5),
    ("bedroom_rear_r",  7.60, -0.50,  0.52,  0.85, FLOOR_L1_Z, 2.05, 0.36, 2.55, 5),
    ("l2_study_l",     -4.40,  3.50, -0.35,  0.94, FLOOR_L2_Z, 1.90, 0.36, 2.40, 5),
    ("l2_lounge_r",     4.60,  2.80,  0.48,  0.88, FLOOR_L2_Z, 1.90, 0.36, 2.40, 5),
]

# Right-wing master bed & paneled oak headboard wall (shared with assemble_shell_crescent.py!)
# Bed local +Y = pillows, local -Y = foot -> yaw = -32 deg faces front-left panoramic glass!
BED_CENTER_XY = (9.05, -2.95)
BED_YAW_DEG = -32.0

# Kitchen island placement (shared with assemble_shell_crescent.py!)
KITCHEN_ISLAND_XY = (-6.10, 1.35)
KITCHEN_ISLAND_YAW_DEG = -16.0


# ---------------------------------------------------------------------------
# Exclusive GPU File Lock (matches review_batch_native.gpu_lock protocol!)
# ---------------------------------------------------------------------------
def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    kernel32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return False
    try:
        code = ctypes.c_ulong(0)
        if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return code.value == STILL_ACTIVE
        return True
    finally:
        kernel32.CloseHandle(handle)


@contextmanager
def gpu_lock(owner: str = "c1-crescent", lock_path: Path = GPU_LOCK_PATH):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    waited = False
    while not acquired:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf8") as f:
                f.write(f"{os.getpid()} {time.time():.1f} {owner}\n")
            acquired = True
        except FileExistsError:
            stale = False
            try:
                text = lock_path.read_text(encoding="utf8").strip()
                parts = text.split()
                if parts and parts[0].isdigit() and not _pid_alive(int(parts[0])):
                    stale = True
            except OSError:
                pass
            if stale:
                try:
                    lock_path.unlink(missing_ok=True)
                    print(f"[gpu_lock] Cleared stale lock ({text})", flush=True)
                except OSError:
                    pass
                continue
            if not waited:
                print(f"[gpu_lock] Waiting for GPU lock ({lock_path})...", flush=True)
                waited = True
            time.sleep(3.0)
    print(f"[gpu_lock] Acquired by {owner} (pid={os.getpid()})", flush=True)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
            print(f"[gpu_lock] Released by {owner} (pid={os.getpid()})", flush=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------
def bmesh_to_obj(name: str, bm) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def add_box(bm, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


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
        joinery.connect(bm, r0, r1, loop=True)
    bm.faces.new(list(reversed(strips[0])))
    bm.faces.new(strips[-1])
    return bmesh_to_obj(name, bm)


def make_cylinder_obj(name: str, center, rx: float, ry: float, z0: float, z1: float, segs: int = 64):
    cx, cy = center
    pts = [(cx + rx * math.cos(math.tau * k / segs), cy + ry * math.sin(math.tau * k / segs)) for k in range(segs)]
    return make_extruded_poly(name, pts, z0, z1)


def floor_with_holes(bm, perimeter, holes=(), skirt_depth=0.0):
    loops = [perimeter, *holes]
    verts = [bm.verts.new(p) for path in loops for p in path]
    for tri in tessellate_polygon(loops):
        face = bm.faces.new([verts[i] for i in tri])
        face.normal_update()
        if face.normal.z < 0:
            face.normal_flip()
    if skirt_depth > 0.0:
        offset = len(perimeter)
        for ring in holes:
            lip = verts[offset:offset + len(ring)]
            joinery.connect(bm, lip, [bm.verts.new(p - Z_AXIS * skirt_depth) for p in ring], True)
            offset += len(ring)


def ray_shell_z(bvh: BVHTree, x: float, y: float, z_start: float, direction: float, max_dist: float = 6.0):
    hit = bvh.ray_cast(Vector((x, y, z_start)), Vector((0.0, 0.0, direction)), max_dist)[0]
    return hit.z if hit is not None else None


def fair_crescent_skin(mesh):
    """Apply shell_finish isolated-tip fairing and tangent normal fitting."""
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype="i4")
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype="i4")
    p = np.array([v.co[:] for v in mesh.vertices], dtype="f8")
    base = np.array([v.normal[:] for v in mesh.vertices], dtype="f8")
    repaired = shell_finish.fair_isolated_tips(p, base, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1e-6))
    mesh.vertices.foreach_set("co", repaired.astype("f4").ravel())
    mesh.update()
    current = np.array([v.normal[:] for v in mesh.vertices], dtype="f8")
    fitted_n = shell_finish.fit_normals(repaired, current, edges, faces)
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    return dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current - fitted_n, axis=1) > 0.0001).sum()),
        max_normal_change_deg=float(np.degrees(np.arccos(
            np.clip((current * fitted_n).sum(axis=1), -1.0, 1.0))).max()),
    )


def build_crescent_materials(scans: Path):
    """Reuse V10 2K Poly Haven PBR material palette tuned for shell_crescent."""
    mats = v10.build_materials(scans)
    mats["patio_stone"] = v10.make_pbr_material(
        "patio_stone", "stone", tint=(0.84, 0.80, 0.74), rough=0.52, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.22, tex_mix=0.40)
    mats["patio_grout"] = v10.make_pbr_material(
        "patio_grout", "stone", tint=(0.48, 0.45, 0.40), rough=0.76, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.20, tex_mix=0.50)
    mats["soffit_wood"] = v10.make_pbr_material(
        "soffit_wood", "timber", tint=(0.88, 0.68, 0.44), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.24, tex_mix=0.65)
    mats["cedar"] = v10.make_pbr_material(
        "cedar_timber", "slatted_timber", tint=(0.88, 0.63, 0.37), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78)
    mats["led_warm"] = v10.make_pbr_material(
        "light_warm", "light", tint=(1.0, 0.86, 0.60), rough=0.20, metal=0.0,
        emission=(1.0, 0.68, 0.30), emission_strength=11.0)
    mats["planter_soil"] = v10.make_pbr_material(
        "planter_soil", "soil", tint=(0.45, 0.36, 0.27), rough=0.94, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.55, tex_mix=0.82)
    return mats


# ---------------------------------------------------------------------------
# Stage 1: Import & Normalize Tripo H3.1 Draft -> OpenVDB Monolithic Crescent Shell
# ---------------------------------------------------------------------------
def import_normalized_crescent(path: Path):
    """Match delivery-04 orientation (`yaw=-90 deg`, XY=29.35x18.54m) and calibrate Z to 7.91 m."""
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
    verts = np.empty((len(mesh.vertices), 3), dtype="f4")
    mesh.vertices.foreach_get("co", verts.ravel())
    R = np.array(Matrix.Rotation(math.radians(-90.0), 4, "Z").to_3x3(), dtype="f4")
    vr = verts @ R.T
    lo, hi = vr.min(0), vr.max(0)
    sc = BASE_HEIGHT_M / float(hi[2] - lo[2])
    vr -= np.array([0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]), lo[2]], dtype="f4")
    vr *= sc
    vr[:, 2] *= Z_SCALE
    mesh.vertices.foreach_set("co", vr.ravel())
    mesh.update()
    print(
        f"Normalized Tripo shell_crescent: scale_xy={sc:.4f}, z_scale={Z_SCALE:.2f}, "
        f"bounds={np.round(vr.min(0), 3).tolist()}..{np.round(vr.max(0), 3).tolist()}",
        flush=True,
    )
    return obj


def build_core_healers(tripo_bvh: BVHTree):
    """Build solid internal reinforcement cores strictly inside Tripo's outer skin so
    ALL baked-in Tripo furniture, mullions, and louvers are absorbed into a thick solid shell
    before safe inward hollowing (`sdf_offset(outer, -SHELL_WALL_M)`)."""
    healers = []

    def roof_under(x, y, margin=0.18, fallback=5.5):
        h = tripo_bvh.ray_cast(Vector((x, y, 9.5)), Vector((0.0, 0.0, -1.0)), 9.5)[0]
        return (h.z - margin) if (h is not None and h.z > 2.2) else fallback

    # 1. Monolithic solid base slab pad across entire footprint (Z=-0.22..0.30 m)
    #    Inset cleanly inside the sweeping boomerang plan so zero bottom bulge protrudes!
    base_poly = [
        (-12.2, -3.2), (-10.8, -4.6), (-8.5, -4.3), (-5.5, -3.7), (-2.6, -2.8),
        (1.0, -3.5), (4.4, -2.5), (6.8, -5.6), (8.8, -7.6), (11.0, -6.5),
        (12.2, -4.2), (11.8, -1.5), (9.8, 1.3), (7.0, 3.6), (4.2, 5.1),
        (1.0, 5.7), (-2.5, 5.5), (-6.2, 4.9), (-9.6, 4.1), (-11.8, 2.6), (-12.8, 0.2),
    ]
    healers.append(make_extruded_poly("Heal_FloorPad", base_poly, -0.22, PATIO_Z))

    # 2. Five strictly CONVEX overlapping internal cores (left wing + left bridge + rear spine + right bridge + right wing)
    #    Zero concave n-gon triangulation artifacts, strictly >= 0.45 m below outer dome PV skin,
    #    and seamlessly overlapping across the wing-spine junctions so ZERO internal OpenVDB lobes form!
    left_core_xy = [
        (-12.2, -2.4), (-10.5, -3.5), (-7.6, -3.3), (-4.5, -2.6),
        (-3.2, 0.5), (-3.5, 4.8), (-6.8, 4.6), (-10.0, 3.8), (-11.9, 2.0), (-12.6, -0.3),
    ]
    bridge_l_xy = [
        (-5.2, -1.6), (-2.4, -1.4), (-1.8, 5.2), (-5.4, 4.8),
    ]
    spine_core_xy = [
        (-4.5, 1.4), (5.0, 1.4), (5.2, 4.8), (3.5, 5.9), (0.8, 6.3), (-2.2, 6.0), (-4.2, 5.0),
    ]
    bridge_r_xy = [
        (3.2, -1.2), (6.0, -2.2), (6.2, 3.8), (3.2, 4.8),
    ]
    right_core_xy = [
        (4.6, -1.6), (6.4, -4.1), (8.6, -6.3), (10.7, -6.1), (12.1, -4.3),
        (11.9, -1.7), (10.1, 0.8), (7.6, 3.0), (4.6, 4.5), (3.8, 1.6),
    ]
    for hname, hxy, z_cap_h in [
        ("Heal_LeftCore", left_core_xy, 7.10),
        ("Heal_BridgeL", bridge_l_xy, 4.40),
        ("Heal_SpineCore", spine_core_xy, 7.10),
        ("Heal_BridgeR", bridge_r_xy, 4.40),
        ("Heal_RightCore", right_core_xy, 7.10),
    ]:
        healers.append(make_extruded_poly(
            hname, hxy, 0.20, z_cap_h,
            top_fn=lambda x, y, zc=z_cap_h: min(zc, max(2.2, roof_under(x, y, margin=0.45, fallback=4.2))),
        ))

    # 3. Solid toroidal roof core around the central oval oculus (ensures pinhole-free cantilevered canopy brow!)
    oc_secs = []
    n_ang = 56
    for k in range(n_ang):
        a = math.tau * k / n_ang
        ca, sa = math.cos(a), math.sin(a)
        # Inner edge sits safely outside the oval oculus; outer edge tucks inside the cantilevered brow
        r_in_x, r_in_y = OCULUS_RX + 0.14, OCULUS_RY + 0.14
        r_out_x, r_out_y = OCULUS_RX + 1.55, OCULUS_RY + 1.65
        xi, yi = OCULUS_CX + r_in_x * ca, OCULUS_CY + r_in_y * sa
        xo, yo = OCULUS_CX + r_out_x * ca, OCULUS_CY + r_out_y * sa
        xm, ym = 0.5 * (xi + xo), 0.5 * (yi + yo)
        zti = roof_under(xi, yi, margin=0.14, fallback=7.55)
        ztm = roof_under(xm, ym, margin=0.14, fallback=7.50)
        zto = roof_under(xo, yo, margin=0.16, fallback=7.30)
        z_bot = max(6.75, min(zti, ztm, zto) - 0.55)
        oc_secs.append([
            Vector((xi, yi, zti)),
            Vector((xm, ym, ztm)),
            Vector((xo, yo, zto)),
            Vector((xo, yo, z_bot)),
            Vector((xm, ym, z_bot)),
            Vector((xi, yi, z_bot)),
        ])
    bm_oc = bmesh.new()
    joinery.sweep(bm_oc, oc_secs, loop=True, closed=True)
    healers.append(bmesh_to_obj("Heal_RotundaRoof", bm_oc))

    return healers


def build_wing_mouth_cutter(name: str, tripo_bvh: BVHTree, side: int):
    """Build a C2-smooth almond-section horizontal portal tunnel opening the left (side=-1)
    or right (side=+1) sweeping crescent wing cleanly from floor up to >= 0.48 m under the roof brow."""
    if side < 0:
        # Left wing mouth faces roughly (-0.20, -0.98) — spans u from -12.6 to -3.4
        u_vals = np.linspace(-12.45, -3.55, 21)
        # Depth stations from outside front (s=0) smoothly into wing interior (s=1)
        def xy_at(u, depth_m):
            # Front ceramic lip curve y0(u)
            t = (u + 12.45) / (-3.55 + 12.45)
            y_front = -5.40 + 1.35 * ((2.0 * t - 1.0) ** 2) + 1.05 * t
            return u + 0.14 * depth_m, y_front + 0.99 * depth_m
        depths = [-1.6, -0.4, 0.6, 1.8, 3.2]
        z_cap = 4.65
    else:
        # Right wing mouth faces front-left (normal roughly (-0.54, -0.84))!
        # Keep outer cheek cleanly tucked inside X <= 11.75 so sculpted white ceramic crescent rim stays thick & continuous!
        u_vals = np.linspace(0.0, 1.0, 21)
        def xy_at(u, depth_m):
            x0 = 4.85 + 6.95 * u
            y0 = -3.20 - 6.90 * u + 4.35 * (u * u)
            # Inward normal pushes toward (+0.40, +0.92), tapering inward at deep slices
            return x0 + 0.36 * depth_m, y0 + 0.93 * depth_m
        depths = [-1.8, -0.4, 0.65, 1.75, 2.95]
        z_cap = 5.30

    # Build smooth oval cross-section loops at each depth slice
    rings = []
    n_loop = 48
    for d_m in depths:
        pts_u = []
        pts_z = []
        # Taper smoothly inward on deep slices so cutter never slices outer cheek wall!
        u_pad = 0.14 if (side > 0 and d_m > 1.5) else (0.06 if d_m > 2.0 else 0.0)
        u0_e = float(u_vals[0]) + u_pad * float(u_vals[-1] - u_vals[0])
        u1_e = float(u_vals[-1]) - u_pad * float(u_vals[-1] - u_vals[0])
        u_mid = 0.5 * (u0_e + u1_e)
        u_half = 0.5 * (u1_e - u0_e)

        for k in range(n_loop):
            a = math.tau * k / n_loop
            ca, sa = math.cos(a), math.sin(a)
            # Super-ellipse stadium horizontally (broad clean opening with graceful rounded almond ends!)
            uu = u_mid + u_half * (abs(ca) ** 0.58) * (1.0 if ca >= 0 else -1.0)
            px, py = xy_at(uu, max(0.0, d_m))
            h_top = tripo_bvh.ray_cast(Vector((px, py, 9.5)), Vector((0.0, 0.0, -1.0)), 9.5)[0]
            z_roof_lim = (h_top.z - 0.52) if (h_top is not None and h_top.z > 2.0) else (z_cap - 0.5)
            z_hi_here = min(z_cap, max(1.8, z_roof_lim))
            zc = 0.5 * (PATIO_Z + z_hi_here)
            rz = 0.5 * (z_hi_here - PATIO_Z)
            if sa >= 0.0:
                zz = zc + rz * (abs(sa) ** 0.72)
            else:
                # Flat across bottom threshold, curving gently up at outer almond tips!
                z_raw = zc - rz * (abs(sa) ** 0.58)
                tip_w = max(0.0, min(1.0, (abs(ca) - 0.72) / 0.28))
                zz = PATIO_Z + (z_raw - PATIO_Z) * (tip_w * tip_w * (3.0 - 2.0 * tip_w))
            pts_u.append(uu)
            pts_z.append(max(PATIO_Z - 0.015, zz))

        z_arr = np.array(pts_z, dtype=float)
        for _ in range(4):
            zn = 0.25 * np.roll(z_arr, -1) + 0.50 * z_arr + 0.25 * np.roll(z_arr, 1)
            z_arr = np.where(z_arr > PATIO_Z + 0.05, np.maximum(PATIO_Z, zn), PATIO_Z - 0.015)

        ring = []
        for uu, zz in zip(pts_u, z_arr):
            px, py = xy_at(uu, d_m)
            ring.append(Vector((px, py, float(zz))))
        rings.append(ring)

    return make_loft_solid(name, rings)


def build_entry_alcove_cutter():
    """Carve the iconic arched honey-oak front entry doorway through the inner-left ceramic cheek
    (`X in [-3.4, -1.9], Y ~ -2.8..-1.0`, matching `shell_crescent-clean.png`!)."""
    # Portal center on the inner-left cheek facing front-right toward the crescent forecourt!
    p_ctr = Vector((-2.62, -2.35, FLOOR_L1_Z))
    # Tangent along wall (~16 deg) -> outward normal points toward (-0.28, -0.96)
    u = Vector((0.96, -0.28, 0.0)).normalized()
    n = Vector((-0.28, -0.96, 0.0)).normalized()
    contour = joinery.arch(0.64, 1.80, 0.62, -0.02, segments=24)  # 1.28 m wide x 2.42 m arched opening!
    perim = [p_ctr + u * x + Z_AXIS * z + n * 1.45 for x, z in contour]
    return joinery.cutter("Cut_EntryAlcove", perim, -n * 3.10)


def build_rear_openings():
    """Carve (1) L1 sleek wide rounded-rectangle panoramic garden window &
    (2) L2 recessed panoramic rear garden sky-loggia terrace on the sweeping rear spine."""
    # 1. L1 Rear Panoramic Garden Window (X in [-3.8, +4.8], Z in [0.45, 3.05], cutting Y=4.8..8.8)
    rx, cx = 4.25, 0.50
    z0, z1 = 0.45, 3.08
    zc, rz = 0.5 * (z0 + z1), 0.5 * (z1 - z0)
    n_pts = 48
    loop1 = []
    for k in range(n_pts):
        a = math.tau * k / n_pts
        ca, sa = math.cos(a), math.sin(a)
        x = cx + rx * (abs(ca) ** 0.30) * (1.0 if ca >= 0 else -1.0)
        z = zc + rz * (abs(sa) ** 0.30) * (1.0 if sa >= 0 else -1.0)
        loop1.append((x, z))
    cut_l1_rear = make_loft_solid(
        "Cut_RearWin_L1",
        [[Vector((x, 4.4, z)) for x, z in loop1], [Vector((x, 8.6, z)) for x, z in loop1]],
    )

    # 2. L2 Recessed Panoramic Rear Sky-Loggia / Terrace (X in [-2.6, +3.8], Y=5.6..10.2, Z=3.89..6.48)
    #    Stays >= 0.60 m below outer rear roof crown (Z=7.2..7.5 m) so upper ceramic arch stays thick & strong!
    rx2, cx2 = 3.25, 0.60
    z0_2, z1_2 = LOGGIA_L2_Z - 0.015, 6.46
    zc2, rz2 = 0.5 * (z0_2 + z1_2), 0.5 * (z1_2 - z0_2)
    loop2 = []
    for k in range(n_pts):
        a = math.tau * k / n_pts
        ca, sa = math.cos(a), math.sin(a)
        x = cx2 + rx2 * (abs(ca) ** 0.35) * (1.0 if ca >= 0 else -1.0)
        if sa >= 0.0:
            z = zc2 + rz2 * (abs(sa) ** 0.42)
        else:
            z_raw = zc2 - rz2 * (abs(sa) ** 0.35)
            z = max(z0_2, z_raw)
        loop2.append((x, z))
    cut_l2_loggia = make_loft_solid(
        "Cut_RearLoggia_L2",
        [[Vector((x, 5.2, z)) for x, z in loop2], [Vector((x, 10.2, z)) for x, z in loop2]],
    )
    return cut_l1_rear, cut_l2_loggia


def build_unified_interior_cavity():
    """Generous continuous interior volume (left wing + central double-height rotunda +
    rear 2-storey spine + right wing). Intersected with `safe_inner = sdf_offset(outer, -SHELL_WALL_M)`
    so EVERY outer ceramic wall and PV roof dome retains >= 0.36 m structural thickness!"""
    poly_xy = [
        (-13.4, -2.5), (-11.0, -4.5), (-7.2, -4.0), (-3.8, -3.2),
        (-2.2, -2.8), (1.0, -4.3), (4.2, -2.6), (6.5, -5.2),
        (9.2, -7.8), (11.8, -7.2), (13.3, -4.6), (12.8, -1.2),
        (10.6, 1.8), (7.6, 4.8), (4.8, 7.6), (1.0, 8.6),
        (-3.2, 7.8), (-6.8, 6.0), (-10.6, 4.8), (-12.8, 2.8), (-13.6, 0.2),
    ]
    return make_extruded_poly("Room_Unified_Cavity", poly_xy, PATIO_Z, 7.55)


def build_tripo_hollow_shell(tripo_path: Path, mats):
    """Sculpt a pristine 2-storey hollow monolithic ceramic crescent shell from the 1.95M-tri Tripo draft."""
    tripo = import_normalized_crescent(tripo_path)
    centers, normals, rgb = v10.sample_tripo_face_colors(tripo)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    is_blue = (b > r + 0.10) & (b > g + 0.02) & (normals[:, 2] > 0.32)

    features = {
        "pv_left": centers[is_blue & (centers[:, 0] < -2.2) & (centers[:, 2] > 2.2)],
        "pv_right": centers[is_blue & (centers[:, 0] > 4.2) & (centers[:, 2] > 3.0)],
    }
    for k, arr in features.items():
        print(
            f"  Feature [{k}]: {len(arr)} pts, lo={np.round(arr.min(0), 2).tolist()} "
            f"hi={np.round(arr.max(0), 2).tolist()}",
            flush=True,
        )

    tripo_bvh = BVHTree.FromObject(tripo, bpy.context.evaluated_depsgraph_get())
    healers = build_core_healers(tripo_bvh)
    room_cavity = build_unified_interior_cavity()

    # Crisp exterior architectural opening cutters
    cut_rotunda = make_cylinder_obj(
        "Cut_RotundaDrum", (ROTUNDA_CX, ROTUNDA_CY), ROTUNDA_RX + 0.08, ROTUNDA_RY + 0.08,
        PATIO_Z - 0.015, 6.92, segs=64,
    )
    # Tight horizontal span X in [-1.65, +3.65] so the sweeping white ceramic arch over main_entry stays 100% smooth!
    cut_rotunda_front = v10.make_box_cutter(
        "Cut_RotundaFrontClear",
        (ROTUNDA_CX - 2.65, -6.50, PATIO_Z - 0.015),
        (ROTUNDA_CX + 2.65, -2.60, 6.82),
    )
    cut_oculus = make_cylinder_obj(
        "Cut_Oculus", (OCULUS_CX, OCULUS_CY), OCULUS_RX, OCULUS_RY, 5.20, 9.20, segs=64
    )
    cut_left = build_wing_mouth_cutter("Cut_LeftWingMouth", tripo_bvh, side=-1)
    cut_right = build_wing_mouth_cutter("Cut_RightWingMouth", tripo_bvh, side=1)
    # Surgical trimmer removing Tripo's old baked-in right louver stalagmites/stalactites inside the right mouth
    # strictly inside the thick curved ceramic cradle (bottom >= 0.55 m, top <= outer roof - 0.62 m)!
    def _roof_cap(x, y):
        h = tripo_bvh.ray_cast(Vector((x, y, 9.5)), Vector((0.0, 0.0, -1.0)), 9.5)[0]
        return min(5.05, max(1.8, (h.z - 0.62) if (h is not None and h.z > 2.2) else 4.2))
    cut_right_tripo_louvers = make_extruded_poly(
        "Cut_RightTripoLouvers",
        [(9.05, -7.85), (11.55, -7.75), (12.45, -6.15), (12.35, -4.65), (10.95, -4.45), (9.10, -5.85)],
        0.55, 5.05, top_fn=_roof_cap,
    )

    cut_entry = build_entry_alcove_cutter()
    cut_rear_l1, cut_rear_l2 = build_rear_openings()
    cut_ground = v10.make_box_cutter("Cut_Ground", (-16.0, -11.0, -2.5), (16.0, 11.0, 0.018))

    # Recess front concave crescent forecourt floor pad slightly below PATIO_Z so travertine paving sits razor-clean!
    cut_forecourt = make_extruded_poly(
        "Cut_ForecourtClear",
        [(-5.4, -7.2), (6.5, -7.2), (6.2, -4.4), (3.8, -2.6), (1.0, -4.2), (-2.6, -2.8), (-5.2, -4.0)],
        PATIO_Z - 0.045, 3.60,
    )

    host_mesh = bpy.data.meshes.new("_Host")
    host = bpy.data.objects.new("_Host", host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new("SDFShell", "NODES")
    ng = bpy.data.node_groups.new("CrescentSafeSDF", "GeometryNodeTree")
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

    print("Running OpenVDB 2-storey hollow crescent SDF...", flush=True)
    outer = sdf_bool("UNION", obj_to_sdf(tripo), [obj_to_sdf(h) for h in healers])
    outer = sdf_mean_curv(outer, 4)

    safe_inner = sdf_offset(outer, -SHELL_WALL_M)
    room_void = sdf_bool("INTERSECT", safe_inner, obj_to_sdf(room_cavity))

    hollow = sdf_bool(
        "DIFFERENCE", outer,
        [
            room_void,
            obj_to_sdf(cut_rotunda),
            obj_to_sdf(cut_rotunda_front),
            obj_to_sdf(cut_left),
            obj_to_sdf(cut_right),
            obj_to_sdf(cut_right_tripo_louvers),
            obj_to_sdf(cut_forecourt),
        ],
    )
    result = sdf_bool(
        "DIFFERENCE", hollow,
        [
            obj_to_sdf(cut_oculus),
            obj_to_sdf(cut_entry),
            obj_to_sdf(cut_rear_l1),
            obj_to_sdf(cut_rear_l2),
            obj_to_sdf(cut_ground),
        ],
    )
    result = sdf_fillet(result, 2)
    result = sdf_mean_curv(result, 1)

    g2m = ng.nodes.new("GeometryNodeGridToMesh")
    g2m.inputs["Threshold"].default_value = 0.0
    g2m.inputs["Adaptivity"].default_value = 0.028
    ng.links.new(result, g2m.inputs["Grid"])

    out_node = ng.nodes.new("NodeGroupOutput")
    ng.links.new(g2m.outputs["Mesh"], out_node.inputs["Geometry"])

    deps = bpy.context.evaluated_depsgraph_get()
    final_mesh = bpy.data.meshes.new_from_object(host.evaluated_get(deps))
    final_mesh.name = "Tripo_Carved_Shell_Mesh"
    shell_obj = bpy.data.objects.new("Tripo_Carved_Shell", final_mesh)
    bpy.context.collection.objects.link(shell_obj)

    for o in [
        host, tripo, *healers, room_cavity, cut_rotunda, cut_rotunda_front,
        cut_oculus, cut_left, cut_right, cut_right_tripo_louvers, cut_entry, cut_rear_l1, cut_rear_l2,
        cut_ground, cut_forecourt,
    ]:
        bpy.data.objects.remove(o, do_unlink=True)

    # Keep only the single largest connected shell component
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
        bmesh.ops.delete(bm, geom=[v for c in comps[1:] for v in c], context="VERTS")
        bm.to_mesh(shell_obj.data)
    bm.free()

    # Decimate smoothly to SHELL_TRI_TARGET
    shell_obj.data.calc_loop_triangles()
    cur = len(shell_obj.data.loop_triangles)
    print(f"OpenVDB raw crescent shell: {cur} tris (target={SHELL_TRI_TARGET})", flush=True)
    if cur > SHELL_TRI_TARGET:
        bpy.ops.object.select_all(action="DESELECT")
        shell_obj.select_set(True)
        bpy.context.view_layer.objects.active = shell_obj
        dec = shell_obj.modifiers.new("Dec", "DECIMATE")
        dec.ratio = SHELL_TRI_TARGET / cur
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    # Clamp bottom cleanly at Z=0.0
    verts = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", verts.ravel())
    verts[:, 2] = np.maximum(verts[:, 2], 0.0)
    shell_obj.data.vertices.foreach_set("co", verts.ravel())
    shell_obj.data.update()

    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats["shell"])
    v10.box_project_uv(shell_obj, scale=0.35)
    for p in shell_obj.data.polygons:
        p.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_crescent_skin(shell_obj.data)
    print("Skin fairing:", finish, flush=True)
    features["finish"] = finish
    shell_obj.data.calc_loop_triangles()
    print(
        f"Class-A Tripo crescent shell: {len(shell_obj.data.loop_triangles)} tris, "
        f"bounds={np.round(verts.min(0), 3).tolist()}..{np.round(verts.max(0), 3).tolist()}",
        flush=True,
    )
    return shell_obj, features


# ---------------------------------------------------------------------------
# Stage 2: Coupled 2-Wing Photovoltaic Roof Laminates (`roof_laminate.py`)
# ---------------------------------------------------------------------------
def build_twin_wing_pv_laminates(shell_obj, features, mats):
    """Fit 2 sweeping non-overlapping elliptical PV domes (left wing + right wing) via immutable roof_laminate."""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for key, band, inset, n_seg, rings in [
        ("pv_left",  (4.80, 7.45), 0.38, 84, 12),
        ("pv_right", (5.95, 8.35), 0.56, 88, 13),
    ]:
        pts = features[key]
        pts = pts[pts[:, 2] > band[0] + 0.15]
        field = roof_laminate.fit(pts, tree, band, inset, n_seg, rings)
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"ROOF {key}: {report}", flush=True)
        for lvl in (1, 2, 3, 4):
            _, _, _, rep_l = roof_laminate.construct(field, lvl, tree, roof)
            if rep_l["clearance_guaranteed_m"] < 0.013:
                raise ValueError(f"Low PV clearance on {key} LOD{lvl}: {rep_l}")
        specs.append(field)
        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.166)
        for mesh_bm, tris in zip(parts, (glass, rim)):
            layer = mesh_bm.loops.layers.uv.get("UVMap") or mesh_bm.loops.layers.uv.new("UVMap")
            vmap = {k: mesh_bm.verts.new(panel[k]) for k in np.unique(tris)}
            for tri in tris:
                f = mesh_bm.faces.new(tuple(vmap[k] for k in tri))
                for loop, k in zip(f.loops, tri):
                    loop[layer].uv = uv[k]

    # CRITICAL: solar_pv_arrays MUST be created immediately before solar_pv_frames for CITYLIB1!
    cells = v10.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = v10.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects roof")
    return [cells, edging], dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)


# ---------------------------------------------------------------------------
# Stage 3: Crescent Forecourt Plaza, Entry Steps, Planter Curbs & Buried Plinth
# ---------------------------------------------------------------------------
def build_forecourt_floors_and_plinth(shell_obj, mats):
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    objs = []

    # 1. Sunlit Concave Crescent Forecourt Travertine Plaza (Z = PATIO_Z = 0.300 m)
    #    Extends cleanly THROUGH main_entry (-2.62, -2.35), rotunda door, and right patio door (zero floor gap!)
    forecourt_xy = [
        (-5.25, -4.60), (-4.00, -5.25), (-2.10, -5.65), (1.00, -5.82),
        (4.10, -5.65), (6.05, -5.60), (7.55, -6.55), (6.80, -4.95),
        (5.20, -3.15), (4.15, -2.35), (2.75, -3.60), (1.00, -4.10),
        (-0.85, -3.55), (-1.75, -1.85), (-3.55, -1.85), (-4.15, -3.20), (-5.20, -3.85),
    ]
    bm_patio = bmesh.new()
    joinery.top_slab(bm_patio, [Vector((x, y, 0.0)) for x, y in forecourt_xy], PATIO_Z, -0.06, bevel=0.014)
    bmesh.ops.recalc_face_normals(bm_patio, faces=bm_patio.faces)
    objs.append(v10.link_mesh("crescent_forecourt_plaza", bm_patio, mats["patio_stone"], smooth=False, uv_scale=0.35))

    # Subtle 1.2 m architectural stone tile joint inlays on the forecourt plaza
    bm_grout = bmesh.new()
    zg = PATIO_Z + 0.0014
    for gx in (-3.6, -2.4, -1.2, 0.0, 1.2, 2.4, 3.6, 4.8):
        y0 = -5.50 if abs(gx - 1.0) < 3.2 else -4.90
        y1 = -3.70 if abs(gx - 1.0) < 2.2 else -3.35
        if y1 > y0 + 0.25:
            v10.add_beam(bm_grout, Vector((gx, y0, zg)), Vector((gx, y1, zg)), 0.007, 0.0012)
    for gy in (-5.2, -4.4):
        v10.add_beam(bm_grout, Vector((-3.8, gy, zg)), Vector((5.6, gy, zg)), 0.007, 0.0012)
    bmesh.ops.recalc_face_normals(bm_grout, faces=bm_grout.faces)
    objs.append(v10.link_mesh("forecourt_tile_joints", bm_grout, mats["patio_grout"], smooth=False, uv_scale=1.0))

    # 2. Welcoming Wide Crescent Approach Step 0 (Z = STEP0_Z = 0.155 m, proud of PATH_LIFT = 0.15 m!)
    #    Centered on PRIMARY_ENTRY_XY = (1.00, -6.20), riser 0.155 -> 0.300 m = 0.145 m!
    bm_steps = bmesh.new()
    bm_sled = bmesh.new()
    step0_outline = []
    for ang in np.linspace(0.0, math.pi, 26):
        cx = -math.cos(ang)
        sx = 1.00 + 3.15 * cx
        sy = -6.75 + 0.36 * (1.0 - math.sin(ang))
        step0_outline.append(Vector((sx, sy, 0.0)))
    step0_outline.extend([Vector((4.00, -5.55, 0.0)), Vector((-2.00, -5.55, 0.0))])
    joinery.top_slab(bm_steps, step0_outline, STEP0_Z, -0.14, bevel=0.014)

    # Warm under-nosing LED ribbon along both the Step 0 crescent arc and the forecourt step edge
    for ribbon_pts, z_r in [
        (step0_outline[2:24], STEP0_Z - 0.036),
        ([Vector((1.00 - 2.85 * math.cos(a), -5.80 + 0.24 * (1.0 - math.sin(a)), 0.0)) for a in np.linspace(0.15, math.pi - 0.15, 22)], PATIO_Z - 0.036),
    ]:
        secs = []
        for p in ribbon_pts:
            secs.append([p + Vector((0.0, dy, z_r + dz)) for dy, dz in ((-0.008, -0.006), (0.006, -0.006), (0.006, 0.006), (-0.008, 0.006))])
        joinery.sweep(bm_sled, secs)

    # 3. Low Sculpted Stone Crescent Garden Planter Curbs + Dark Soil Beds flanking the forecourt!
    bm_curb = bmesh.new()
    bm_soil = bmesh.new()
    for pts_bed in [
        [(-5.60, -5.20), (-3.80, -6.05), (-2.35, -6.25), (-2.55, -5.65), (-4.10, -5.30), (-5.45, -4.65)],
        [( 4.35, -6.25), ( 5.95, -6.45), ( 7.45, -7.25), ( 7.15, -6.45), ( 5.75, -5.75), ( 4.45, -5.65)],
    ]:
        vpts = [Vector((x, y, 0.0)) for x, y in pts_bed]
        joinery.top_slab(bm_curb, vpts, 0.19, -0.10, bevel=0.016)
        c_mid = sum(vpts, Vector((0, 0, 0))) / len(vpts)
        soil_pts = [c_mid + (p - c_mid) * 0.84 for p in vpts]
        joinery.top_slab(bm_soil, soil_pts, 0.205, 0.02, bevel=0.005)

    # 4. Four sleek 1:1 architectural bronze garden bollards (0.54 m tall) with glowing warm lantern heads
    bm_boll_m = bmesh.new()
    bm_boll_l = bmesh.new()
    for bx, by in [(-2.40, -6.55), (4.40, -6.55), (-5.20, -5.55), (6.75, -7.35)]:
        for bm_t, rad, z1, z2 in (
            (bm_boll_m, 0.056, -0.12, 0.37),
            (bm_boll_l, 0.042, 0.366, 0.50),
            (bm_boll_m, 0.056, 0.498, 0.54),
            (bm_boll_m, 0.074, -0.02, 0.045),
        ):
            joinery.prism(
                bm_t,
                [Vector((bx + rad * math.cos(a), by + rad * math.sin(a), z1))
                 for a in np.linspace(0.0, math.tau, 14, endpoint=False)],
                Z_AXIS * (z2 - z1),
            )

    # 5. Buried Hillside Stone Retaining Plinth (`foundation_plinth`, fixed Z = -1.80 m!)
    #    Traces the entire boomerang crescent belly inset cleanly 0.45 m inside outer wall at Z=0.22 m
    bm_skirt = bmesh.new()
    sk_outline_xy = [
        (-12.35, -2.85), (-11.00, -4.45), (-9.20, -4.35), (-6.80, -3.90), (-4.20, -3.35),
        (-1.80, -3.65), (1.00, -4.65), (3.85, -3.55), (5.55, -4.15), (7.10, -6.25),
        (8.85, -7.65), (10.75, -6.95), (12.15, -4.75), (12.25, -1.85), (10.65, 0.75),
        (8.25, 2.85), (5.65, 4.45), (3.25, 5.55), (0.65, 5.95), (-2.25, 5.75),
        (-5.45, 5.20), (-8.55, 4.45), (-11.15, 3.25), (-12.55, 1.05), (-12.95, -1.10),
    ]
    sk_top = [bm_skirt.verts.new((x, y, 0.14 if y > -4.8 else 0.04)) for x, y in sk_outline_xy]
    sk_bot = [bm_skirt.verts.new((x * 0.99, y * 0.99, SKIRT_BOTTOM_Z)) for x, y in sk_outline_xy]
    for i in range(len(sk_top)):
        j = (i + 1) % len(sk_top)
        bm_skirt.faces.new((sk_top[i], sk_top[j], sk_bot[j], sk_bot[i]))
    bm_skirt.faces.new(list(reversed(sk_bot)))

    for bm_t in (bm_steps, bm_sled, bm_curb, bm_soil, bm_boll_m, bm_boll_l, bm_skirt):
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)

    objs.extend([
        v10.link_mesh("entry_steps", bm_steps, mats["stone"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        v10.link_mesh("entry_step_leds", bm_sled, mats["led_warm"], smooth=False, uv_scale=1.0),
        v10.link_mesh("garden_planter_curbs", bm_curb, mats["stone"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        v10.link_mesh("garden_planter_soil", bm_soil, mats["planter_soil"], smooth=False, uv_scale=0.45),
        v10.link_mesh("garden_bollards_body", bm_boll_m, mats["frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        v10.link_mesh("garden_bollards_led", bm_boll_l, mats["led_warm"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        v10.link_mesh("foundation_plinth", bm_skirt, mats["dark_stone"], smooth=True, sharp_deg=45.0, uv_scale=0.4),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 4: L1 & L2 Floors, Mezzanine Slab, Spiral Stair, Balustrades, Chandeliers & Millwork
# ---------------------------------------------------------------------------
def build_spiral_stair(
    well, radius, z_bot, z_top, risers, start_deg, end_deg,
    bm_oak, bm_steel, bm_glass, slab_depth=0.50,
):
    """Build true 1:1 sculptural curved open-riser oak & brushed-steel spiral staircase."""
    def tread_sec(idx):
        a = start_deg + (end_deg - start_deg) * (idx / risers)
        h = z_bot + (z_top - z_bot) * (idx / risers)
        return a, h

    for j in range(risers):
        a, _ = tread_sec(j)
        b, z = tread_sec(j + 1)
        fp = [well + joinery.polar(t) * (radius - 0.065) for t in np.linspace(b - 0.5, a + 0.5, 4)]
        fp.extend((well + joinery.polar(a + 0.5) * 0.16, well + joinery.polar(b - 0.5) * 0.16))
        joinery.top_slab(bm_oak, fp, z, z - 0.052, bevel=0.006)
        ctr = well + joinery.polar(0.5 * (a + b)) * (radius * 0.62)
        post = [ctr + joinery.polar(t) * 0.044 + Z_AXIS * (z - 0.155) for t in range(0, 360, 45)]
        joinery.prism(bm_steel, post, Z_AXIS * 0.105)

    # Top fan landing flush with FLOOR_L2_Z
    fan = [well + joinery.polar(t) * (radius - 0.032) for t in np.linspace(end_deg - 48.0, end_deg, 10)]
    fan.extend((well + joinery.polar(end_deg) * 0.14, well + joinery.polar(end_deg - 48.0) * 0.14))
    joinery.top_slab(bm_oak, fan, z_top, z_top - 0.11, bevel=0.005)

    # Central brushed-steel newel column
    joinery.prism(
        bm_steel,
        [well + joinery.polar(i * 20.0) * 0.155 + Z_AXIS * (z_bot - 0.02) for i in range(18)],
        Z_AXIS * (z_top - z_bot + STAIR_GUARD_HEIGHT_M + 0.04),
    )

    def helix(bm, r, off, section):
        joinery.sweep(
            bm,
            [[well + joinery.polar(a) * (r + dx) + Z_AXIS * (h + off + dz) for dx, dz in section]
             for a, h in (tread_sec(k * 0.5) for k in range(2 * risers + 1))],
        )

    hand = [(0.028 * math.cos(i * math.tau / 8), 0.024 * math.sin(i * math.tau / 8)) for i in range(8)]
    helix(bm_steel, radius * 0.62, -0.072, [(-0.050, -0.048), (0.050, -0.048), (0.050, 0.048), (-0.050, 0.048)])
    helix(bm_oak, radius - 0.068, STAIR_GUARD_HEIGHT_M, hand)
    helix(bm_oak, 0.175, STAIR_GUARD_HEIGHT_M, hand)

    # Curved stair glass guard (open throat at bottom & top!)
    contacts = []
    for j in range(2, 2 * risers - 1):
        a, z = tread_sec(j * 0.5)
        contacts.append([well + joinery.polar(a) * (radius - 0.064) + Z_AXIS * (z + dz)
                         for dz in (0.008, STAIR_GUARD_HEIGHT_M - 0.01)])
    joinery.sweep(bm_glass, contacts, closed=False)
    helix(bm_steel, radius - 0.068, 0.044, [(-0.016, -0.022), (0.016, -0.022), (0.016, 0.022), (-0.016, 0.022)])

    # Upper landing curved glass guard leaving generous 100-deg open exit throat centered at end_deg - 34 deg!
    angles = np.linspace(end_deg + 16.0, end_deg + 276.0, 32)
    rim = [well + joinery.polar(a) * (radius + 0.015) + Z_AXIS * z_top for a in angles]
    joinery.sweep(bm_glass, [[p, p + Z_AXIS * (STAIR_GUARD_HEIGHT_M - 0.01)] for p in rim], closed=False)
    for bm, h, shape in (
        (bm_oak, STAIR_GUARD_HEIGHT_M, hand),
        (bm_steel, 0.022, [(-0.018, -0.022), (0.018, -0.022), (0.018, 0.022), (-0.018, 0.022)]),
    ):
        joinery.sweep(bm, [[p + joinery.polar(a) * dx + Z_AXIS * (h + dz) for dx, dz in shape] for p, a in zip(rim, angles)])
    # Steel stairwell trim ring capping full L2 slab cutout depth cleanly down to CEIL_L1_Z!
    joinery.sweep(
        bm_steel,
        [[well + joinery.polar(i * 10.0) * r + Z_AXIS * h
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

    strip([[well + joinery.polar(a) * r + Z_AXIS * z for r in (0.18, radius - 0.055)]
           for a, z in (tread_sec(k * 0.5) for k in range(2 * risers + 1))])
    strip([[well + joinery.polar(a) * r + Z_AXIS * z_top for r in (0.15, radius + 0.025)]
           for a in np.linspace(end_deg - 55.0, end_deg + 8.0, 14)])


def add_balustrade_run(pts, z_base, height, closed, bm_glass, bm_frame, bm_steel):
    """Build sleek 1:1 curved glass balustrade (top rail = z_base + height + 0.020 m)."""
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
        out = t.cross(Z_AXIS).normalized()
        base = Vector((p.x, p.y, z_base))
        shoe_secs.append([
            base - out * 0.026 - Z_AXIS * 0.018, base + out * 0.026 - Z_AXIS * 0.018,
            base + out * 0.026 + Z_AXIS * 0.055, base - out * 0.026 + Z_AXIS * 0.055,
        ])
        rail_secs.append([
            base - out * 0.022 + Z_AXIS * (height - 0.020), base + out * 0.022 + Z_AXIS * (height - 0.020),
            base + out * 0.022 + Z_AXIS * (height + 0.020), base - out * 0.022 + Z_AXIS * (height + 0.020),
        ])
        glass_cols.append([base + Z_AXIS * 0.050, base + Z_AXIS * (height - 0.018)])

    joinery.sweep(bm_frame, shoe_secs, loop=closed)
    joinery.sweep(bm_frame, rail_secs, loop=closed)
    joinery.sweep(bm_glass, glass_cols, loop=closed, closed=False)

    step = max(2, n // 12)
    idxs = list(range(0, n, step))
    if not closed and (n - 1) not in idxs:
        idxs.append(n - 1)
    for i in idxs:
        base = Vector((pts[i].x, pts[i].y, z_base))
        ring = [base + joinery.polar(a * 60.0) * 0.014 + Z_AXIS * 0.02 for a in range(6)]
        joinery.prism(bm_steel, ring, Z_AXIS * (height - 0.03))


def add_ceiling_led_ring(bm_led, bm_frame, center_xyz, rx, ry, segs=48):
    """Recessed warm glowing elliptical LED halo ring + slim bronze cove bezel."""
    cx, cy, cz = center_xyz
    for bm_t, dr_in, dr_out, dz in [
        (bm_frame, -0.055, -0.025, 0.004),
        (bm_frame,  0.025,  0.055, 0.004),
        (bm_led,   -0.025,  0.025, -0.004),
    ]:
        ri = [bm_t.verts.new((cx + (rx + dr_in) * math.cos(math.tau * k / segs),
                              cy + (ry + dr_in) * math.sin(math.tau * k / segs), cz + dz)) for k in range(segs)]
        ro = [bm_t.verts.new((cx + (rx + dr_out) * math.cos(math.tau * k / segs),
                              cy + (ry + dr_out) * math.sin(math.tau * k / segs), cz + dz)) for k in range(segs)]
        for k in range(segs):
            kn = (k + 1) % segs
            bm_t.faces.new((ri[k], ro[k], ro[kn], ri[kn]))


def add_vault_led_ring(bm_led, bm_frame, bvh: BVHTree, center_xyz, rx, ry, z_probe_base, segs=48, drop_m=0.045):
    """Drape a C2-smooth recessed warm LED halo ring cleanly below the actual vaulted shell ceiling
    (ZERO clipping into curved ceiling!)."""
    cx, cy, z_fallback = center_xyz
    raw_z = np.full(segs, z_fallback, dtype=float)
    pts_xy = []
    for k in range(segs):
        a = math.tau * k / segs
        px = cx + rx * math.cos(a)
        py = cy + ry * math.sin(a)
        pts_xy.append((px, py, math.cos(a), math.sin(a)))
        # Sample 3 radial points (inner, center, outer) and take min so outer bezel NEVER clips ceiling!
        zs = []
        for dr in (-0.06, 0.0, 0.06):
            qx = cx + (rx + dr) * math.cos(a)
            qy = cy + (ry + dr) * math.sin(a)
            h = bvh.ray_cast(Vector((qx, qy, z_probe_base)), Z_AXIS, 7.0)[0]
            if h is not None and h.z > z_probe_base + 0.5:
                zs.append(h.z)
        if zs:
            raw_z[k] = min(zs) - drop_m
    z_sm = raw_z.copy()
    for _ in range(8):
        z_sm = 0.25 * np.roll(z_sm, -1) + 0.50 * z_sm + 0.25 * np.roll(z_sm, 1)
    # Clamp strictly below raw_z + 0.015 so ring NEVER enters shell!
    z_sm = np.minimum(z_sm, raw_z + 0.010)
    for bm_t, dr_in, dr_out, dz in [
        (bm_frame, -0.055, -0.025, 0.004),
        (bm_frame,  0.025,  0.055, 0.004),
        (bm_led,   -0.025,  0.025, -0.005),
    ]:
        ri = [bm_t.verts.new((cx + (rx + dr_in) * ca, cy + (ry + dr_in) * sa, float(z_sm[k]) + dz))
              for k, (_, _, ca, sa) in enumerate(pts_xy)]
        ro = [bm_t.verts.new((cx + (rx + dr_out) * ca, cy + (ry + dr_out) * sa, float(z_sm[k]) + dz))
              for k, (_, _, ca, sa) in enumerate(pts_xy)]
        for k in range(segs):
            kn = (k + 1) % segs
            bm_t.faces.new((ri[k], ro[k], ro[kn], ri[kn]))


def build_interior_floors_stair_and_millwork(shell_obj, mats):
    """Build L1 & L2 oak floors, structural L2 mezzanine slab/soffit/fascia, spiral staircase,
    1:1 glass balustrades, suspended concentric golden ring chandeliers in the double-height rotunda,
    vault-draped ceiling LED halos, 1:1 kitchen island, wall-scribed backlit oak bookcases &
    bedroom headboard wall, and sheer wave-fold linen curtains."""
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    objs = []

    # 1. Level 1 Continuous Warm Oak Interior Floor (`FLOOR_L1_Z = 0.320 m`)
    #    Overlaps cleanly through `main_entry` (-2.62, -2.35) & `rotunda_entry_slide` so ZERO threshold gap occurs!
    l1_pts_xy = [
        (-12.25, -3.55), (-10.00, -4.35), (-7.80, -4.05), (-5.60, -3.55), (-3.50, -3.05),
        (-2.55, -2.85), (-1.45, -3.25), (-0.30, -4.25), (1.00, -4.60), (2.30, -4.25),
        (3.45, -3.25), (4.55, -2.60), (5.85, -4.45), (7.35, -6.15), (9.00, -7.05),
        (10.65, -6.90), (11.75, -5.75), (12.15, -3.40),
        (11.80, -1.20), (10.10, 1.35), (7.80, 3.20), (5.20, 4.95), (2.60, 5.95),
        (0.20, 6.08), (-2.60, 5.80), (-5.60, 5.20), (-8.60, 4.45), (-11.15, 3.15),
        (-12.35, 1.25), (-12.70, -1.10),
    ]
    bm_f1 = bmesh.new()
    floor_with_holes(bm_f1, [Vector((x, y, FLOOR_L1_Z)) for x, y in l1_pts_xy])
    bmesh.ops.recalc_face_normals(bm_f1, faces=bm_f1.faces)
    objs.append(v10.link_mesh("interior_l1_floor", bm_f1, mats["oak"], smooth=False, uv_scale=0.45))

    # 2. Level 2 Structural Mezzanine & Upper Suite Floor Slab (`FLOOR_L2_Z = 3.920 m`, soffit `CEIL_L1_Z = 3.420 m`)
    #    Clamp EVERY rear/side vertex strictly inside Tripo_Carved_Shell's outer wall at Z=CEIL_L1_Z (outer - 0.14 m)
    #    so ZERO wood fascia EVER pokes out the rear white ceramic shell!
    def safe_rear_y(x_val: float, y_desired: float) -> float:
        limits = [y_desired]
        for z_chk in (CEIL_L1_Z + 0.04, 0.5 * (CEIL_L1_Z + FLOOR_L2_Z), FLOOR_L2_Z - 0.04):
            ho = bvh.ray_cast(Vector((x_val, 11.5, z_chk)), Vector((0.0, -1.0, 0.0)), 10.5)[0]
            if ho is not None and ho.y > 2.5:
                limits.append(ho.y - 0.16)
        return min(limits)

    mezz_front_arc = [
        Vector((-5.75,  1.20, 0.0)),
        Vector((-4.60,  0.85, 0.0)),
        Vector((-3.10,  0.68, 0.0)),
        Vector((-1.50,  1.05, 0.0)),
        Vector(( 0.00,  1.50, 0.0)),
        Vector(( 1.00,  1.62, 0.0)),
        Vector(( 2.00,  1.50, 0.0)),
        Vector(( 3.45,  1.05, 0.0)),
        Vector(( 4.85,  0.65, 0.0)),
        Vector(( 6.15,  0.82, 0.0)),
    ]
    l2_perim_xy = [
        *[(p.x, p.y) for p in mezz_front_arc],
        ( 6.65, safe_rear_y( 6.65, 2.35)),
        ( 6.15, safe_rear_y( 6.15, 4.10)),
        ( 5.05, safe_rear_y( 5.05, 5.20)),
        ( 3.70, safe_rear_y( 3.70, 5.85)),
        ( 3.55, 5.58),   # inset around recessed L2 rear sky-loggia curtain wall!
        (-2.35, 5.58),
        (-2.55, safe_rear_y(-2.55, 5.85)),
        (-4.20, safe_rear_y(-4.20, 5.50)),
        (-5.45, safe_rear_y(-5.45, 4.80)),
        (-6.25, safe_rear_y(-6.25, 3.40)),
    ]
    hole_12 = [WELL_12 + joinery.polar(-k * 10.0) * (RADIUS_12 - 0.03) + Z_AXIS * FLOOR_L2_Z for k in range(36)]
    bm_f2 = bmesh.new()
    floor_with_holes(bm_f2, [Vector((x, y, FLOOR_L2_Z)) for x, y in l2_perim_xy], holes=[hole_12], skirt_depth=0.50)
    bmesh.ops.recalc_face_normals(bm_f2, faces=bm_f2.faces)
    objs.append(v10.link_mesh("interior_l2_floor", bm_f2, mats["oak"], smooth=False, uv_scale=0.45))

    # L2 Slab Structural Soffit Ceiling (`CEIL_L1_Z = 3.420 m` facing DOWN) + sleek curved ceramic/bronze mezzanine fascia
    bm_sof1 = bmesh.new()
    hole_12_b = [WELL_12 + joinery.polar(-k * 10.0) * (RADIUS_12 - 0.03) + Z_AXIS * CEIL_L1_Z for k in range(36)]
    loops_b = [[Vector((x, y, CEIL_L1_Z)) for x, y in l2_perim_xy], hole_12_b]
    verts_b = [bm_sof1.verts.new(p) for path in loops_b for p in path]
    for tri in tessellate_polygon(loops_b):
        face = bm_sof1.faces.new([verts_b[i] for i in tri])
        face.normal_update()
        if face.normal.z > 0:
            face.normal_flip()
    # Close the front/side perimeter edge of the L2 mezzanine slab with crisp warm oak fascia!
    f_top = [bm_sof1.verts.new((x, y, FLOOR_L2_Z)) for x, y in l2_perim_xy]
    f_bot = [bm_sof1.verts.new((x, y, CEIL_L1_Z)) for x, y in l2_perim_xy]
    for i in range(len(l2_perim_xy)):
        j = (i + 1) % len(l2_perim_xy)
        bm_sof1.faces.new((f_top[i], f_bot[i], f_bot[j], f_top[j]))
    bmesh.ops.recalc_face_normals(bm_sof1, faces=bm_sof1.faces)
    objs.append(v10.link_mesh("l2_slab_soffit_oak", bm_sof1, mats["soffit_wood"], smooth=True, sharp_deg=38.0, uv_scale=0.5))

    # 3. Recessed L2 Rear Panoramic Sky-Loggia Timber Deck (`LOGGIA_L2_Z = 3.900 m`)
    loggia_xy = [
        (-2.55, 5.52), (3.75, 5.52), (3.75, 7.25), (2.40, 7.75), (0.60, 7.90), (-1.20, 7.75), (-2.55, 7.25),
    ]
    bm_loggia = bmesh.new()
    joinery.top_slab(bm_loggia, [Vector((x, y, 0.0)) for x, y in loggia_xy], LOGGIA_L2_Z, CEIL_L1_Z, bevel=0.012)
    bmesh.ops.recalc_face_normals(bm_loggia, faces=bm_loggia.faces)
    objs.append(v10.link_mesh("l2_rear_loggia_deck", bm_loggia, mats["deck"], smooth=True, sharp_deg=35.0, uv_scale=0.55))

    # 4. True 1:1 Curved Glass Balustrades (`BALUSTRADE_HEIGHT_M = 1.05 m`)
    #    (a) Concave L2 mezzanine balcony overlooking the soaring double-height rotunda & left/right wings!
    #    (b) Recessed L2 rear sky-loggia panoramic edge overlooking the Exolune garden canopy!
    bm_bglass = bmesh.new()
    bm_bframe = bmesh.new()
    bm_bsteel = bmesh.new()
    rail_h = BALUSTRADE_HEIGHT_M - 0.020  # rail top sits at exact z_base + 1.050 m!

    # Smoothly resample mezzanine edge inset 0.08 m from fascia
    mezz_rail = []
    for t in np.linspace(0.0, 1.0, 28):
        idx_f = t * (len(mezz_front_arc) - 1)
        i0 = int(math.floor(idx_f))
        i1 = min(len(mezz_front_arc) - 1, i0 + 1)
        u = idx_f - i0
        p = mezz_front_arc[i0].lerp(mezz_front_arc[i1], u)
        mezz_rail.append(Vector((p.x, p.y + 0.08, FLOOR_L2_Z)))
    add_balustrade_run(mezz_rail, FLOOR_L2_Z, rail_h, closed=False, bm_glass=bm_bglass, bm_frame=bm_bframe, bm_steel=bm_bsteel)

    # Rear L2 sky-loggia curved glass balustrade
    loggia_rail = []
    for x in np.linspace(-2.45, 3.65, 22):
        u = (x - 0.60) / 3.05
        y = 7.72 - 0.56 * (u * u)
        loggia_rail.append(Vector((float(x), float(y), LOGGIA_L2_Z)))
    add_balustrade_run(loggia_rail, LOGGIA_L2_Z, rail_h, closed=False, bm_glass=bm_bglass, bm_frame=bm_bframe, bm_steel=bm_bsteel)

    # 5. Sculptural 1:1 Spiral Staircase (`WELL_12`, 22 risers @ 0.1636 m, glass guard = 1.02 m)
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    build_spiral_stair(
        WELL_12, RADIUS_12, FLOOR_L1_Z, FLOOR_L2_Z, RISERS_12, START_12, END_12,
        bm_st_oak, bm_st_steel, bm_st_glass, slab_depth=(FLOOR_L2_Z - CEIL_L1_Z) + 0.01,
    )

    # 6. Signature Rotunda Concentric Glowing Golden Ring Chandeliers + Oval Oculus Trim & Ceiling Halos!
    #    (Matches the iconic tiered suspended glowing golden rings visible in `shell_crescent-clean.png`!)
    bm_led = bmesh.new()
    bm_cfr = bmesh.new()
    bm_csteel = bmesh.new()

    # 4 tiered luminous concentric sculptural halo rings hanging cleanly inside the double-height rotunda atrium!
    # Lowest ring at Z = 4.55 m (> 4.23 m above L1 floor, completely clear of L2 mezzanine at Y >= +1.5!)
    atrium_cx, atrium_cy = ROTUNDA_CX, -1.35
    ring_specs = [
        (1.65, 1.80, 6.20),
        (1.38, 1.50, 5.65),
        (1.12, 1.22, 5.10),
        (0.86, 0.94, 4.55),
    ]
    n_seg = 48
    for rx_r, ry_r, zr in ring_specs:
        # Slim bronze outer band + glowing golden warm-amber inner/bottom diffuser
        for bm_t, dr0, dr1, dz0, dz1 in [
            (bm_cfr,  -0.020,  0.025, -0.025,  0.028),
            (bm_led,  -0.042, -0.018, -0.032,  0.020),
        ]:
            secs = []
            for k in range(n_seg):
                a = math.tau * k / n_seg
                ca, sa = math.cos(a), math.sin(a)
                p0 = Vector((atrium_cx + (rx_r + dr0) * ca, atrium_cy + (ry_r + dr0) * sa, zr))
                p1 = Vector((atrium_cx + (rx_r + dr1) * ca, atrium_cy + (ry_r + dr1) * sa, zr))
                secs.append([p0 + Z_AXIS * dz0, p1 + Z_AXIS * dz0, p1 + Z_AXIS * dz1, p0 + Z_AXIS * dz1])
            joinery.sweep(bm_t, secs, loop=True, closed=True)
        # 4 delicate brushed-steel suspension cables up to the oculus rim
        for a_deg in (35.0, 145.0, 215.0, 325.0):
            a = math.radians(a_deg)
            px = atrium_cx + rx_r * math.cos(a)
            py = atrium_cy + ry_r * math.sin(a)
            v10.add_beam(bm_csteel, Vector((px, py, zr + 0.02)), Vector((px, py, 7.05)), 0.005, 0.005)

    # Oval Sky Oculus Recessed Bronze Skylight Trim + Glowing Upper Oculus Halo Ring!
    oc_frame_secs, oc_led_secs = [], []
    for k in range(56):
        a = math.tau * k / 56
        ca, sa = math.cos(a), math.sin(a)
        px = OCULUS_CX + (OCULUS_RX + 0.02) * ca
        py = OCULUS_CY + (OCULUS_RY + 0.02) * sa
        out_v = Vector((ca, sa, 0.0)).normalized()
        zt = ray_shell_z(bvh, OCULUS_CX + (OCULUS_RX + 0.25) * ca, OCULUS_CY + (OCULUS_RY + 0.25) * sa, 9.2, -1.0, 4.0) or 7.65
        zb = ray_shell_z(bvh, OCULUS_CX + (OCULUS_RX + 0.25) * ca, OCULUS_CY + (OCULUS_RY + 0.25) * sa, 4.5, 1.0, 4.5) or 6.95
        oc_frame_secs.append([
            Vector((px, py, zb - 0.02)) - out_v * 0.04,
            Vector((px, py, zb - 0.02)) + out_v * 0.14,
            Vector((px, py, zt + 0.03)) + out_v * 0.14,
            Vector((px, py, zt + 0.03)) - out_v * 0.04,
        ])
        oc_led_secs.append([
            Vector((px, py, zb + 0.02)) - out_v * 0.06,
            Vector((px, py, zb + 0.02)) - out_v * 0.03,
            Vector((px, py, zb + 0.08)) - out_v * 0.03,
            Vector((px, py, zb + 0.08)) - out_v * 0.06,
        ])
    joinery.sweep(bm_cfr, oc_frame_secs, loop=True, closed=True)
    joinery.sweep(bm_led, oc_led_secs, loop=True, closed=True)

    # Skylight transparent oval dome glass pane + 2 slim bronze skylight ribs (matches shell_crescent-clean.png!)
    bm_sky_glass = bmesh.new()
    sky_ring = [
        bm_sky_glass.verts.new((OCULUS_CX + (OCULUS_RX + 0.02) * math.cos(math.tau * k / 48),
                                OCULUS_CY + (OCULUS_RY + 0.02) * math.sin(math.tau * k / 48), 7.36))
        for k in range(48)
    ]
    bm_sky_glass.faces.new(sky_ring)
    for x_rib in (OCULUS_CX - 0.65, OCULUS_CX + 0.65):
        u = (x_rib - OCULUS_CX) / OCULUS_RX
        dy = OCULUS_RY * math.sqrt(max(0.05, 1.0 - u * u))
        v10.add_beam(bm_cfr, Vector((x_rib, OCULUS_CY - dy, 7.35)), Vector((x_rib, OCULUS_CY + dy, 7.35)), 0.028, 0.036)

    # Recessed Luminous Warm Ceiling Cove Halos on L1 & L2 & Wings (crisp smooth rings, ZERO dimples!)
    add_vault_led_ring(bm_led, bm_cfr, bvh, (-8.15, -0.85, 5.70), 2.05, 1.35, FLOOR_L1_Z + 1.5, drop_m=0.06)
    add_vault_led_ring(bm_led, bm_cfr, bvh, ( 8.80, -2.75, 6.45), 1.95, 1.35, FLOOR_L1_Z + 1.5, drop_m=0.06)
    add_ceiling_led_ring(bm_led, bm_cfr, ( 0.85,  3.60, CEIL_L1_Z - 0.015), 2.45, 1.40)  # L1 flat oak soffit!
    add_ceiling_led_ring(bm_led, bm_cfr, ( 0.85,  3.25, 6.94), 1.95, 1.05)  # L2 crisp horizontal architectural halo!

    # 7. Built-In True 1:1 Architectural Kitchen Island (`0.910 m` counter height) in Left-Rear Kitchen Zone
    bm_ki_oak = bmesh.new()
    bm_ki_st = bmesh.new()
    bm_ki_ch = bmesh.new()
    bm_ki_ck = bmesh.new()
    ki_c = Vector((KITCHEN_ISLAND_XY[0], KITCHEN_ISLAND_XY[1], FLOOR_L1_Z + KITCHEN_COUNTER_HEIGHT_M - 0.931))
    ki_rot = Matrix.Rotation(math.radians(KITCHEN_ISLAND_YAW_DEG), 4, "Z")
    joinery.worktop(bm_ki_st, bm_ki_oak, bm_ki_ch, bm_ki_ck, ki_c, ki_rot)
    for sx in np.linspace(-1.08, 1.08, 18):
        loc = Vector((ki_c.x, ki_c.y, FLOOR_L1_Z)) + ki_rot @ Vector((sx, -0.425, 0.435))
        add_box(bm_ki_oak, loc, (0.042, 0.025, 0.85), ki_rot)
    for side in (-1, 1):
        loc = Vector((ki_c.x, ki_c.y, FLOOR_L1_Z)) + ki_rot @ Vector((side * 1.172, -0.05, 0.445))
        add_box(bm_ki_st, loc, (0.052, 0.974, 0.89), ki_rot)

    # 8. Wall-Scribed Built-In Backlit Architectural Oak Bookcases & Bedroom Panelled Headboard Wall!
    bm_oak_bi = bmesh.new()
    bm_bi_led = bmesh.new()
    bm_bi_fr = bmesh.new()
    realized_bookcases = []

    for lbl, px, py, dx, dy, z_base, width, depth, height, shelves in BOOKCASE_PROBES:
        dvec = Vector((dx, dy, 0.0)).normalized()
        # Probe curved inner ceramic shell at 3 heights & take nearest inward wall distance so bookcase NEVER pokes outside!
        hits_d = []
        hit_norms = []
        for zh in (z_base + 0.45, z_base + 1.25, z_base + 2.05):
            hp, hn, _, dist = bvh.ray_cast(Vector((px, py, zh)), dvec, 7.5)
            if hp is not None:
                hits_d.append(dist)
                nxy = Vector((hn.x, hn.y, 0.0))
                if nxy.length > 0.2:
                    hit_norms.append(nxy.normalized())
        if not hits_d:
            continue
        # Place bookcase center strictly flush against inner wall (back panel sits right at min_dist - 0.03 m!)
        w_dist = min(hits_d) - 0.5 * depth - 0.04
        cx = px + dvec.x * w_dist
        cy = py + dvec.y * w_dist
        if hit_norms:
            inward = sum(hit_norms, Vector((0, 0, 0))).normalized()
            # Bookcase local -Y faces outward into room (= inward wall normal!), local +Y is back panel against wall!
            yaw_deg = math.degrees(math.atan2(-inward.x, inward.y)) + 180.0
        else:
            yaw_deg = math.degrees(math.atan2(-dvec.x, dvec.y))
        # Clamp height cleanly under vaulted ceiling at (cx, cy)
        ht_ceil = bvh.ray_cast(Vector((cx, cy, z_base + 0.8)), Z_AXIS, 5.5)[0]
        h_use = min(height, (ht_ceil.z - z_base - 0.14) if (ht_ceil is not None and ht_ceil.z > z_base + 1.8) else height)
        h_use = max(1.85, h_use)

        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, z_base))
        add_box(bm_oak_bi, base + rot @ Vector((0.0, depth * 0.46, 0.5 * h_use)), (width, 0.032, h_use), rot)
        for ux in (-0.5 * width + 0.02, -0.17 * width, 0.17 * width, 0.5 * width - 0.02):
            add_box(bm_oak_bi, base + rot @ Vector((ux, 0.0, 0.5 * h_use)), (0.038, depth, h_use), rot)
        for s_idx in range(shelves + 1):
            zh = 0.04 + s_idx * (h_use - 0.08) / shelves
            add_box(bm_oak_bi, base + rot @ Vector((0.0, 0.0, zh)), (width, depth, 0.036), rot)
            if 1 <= s_idx <= shelves:
                p0 = base + rot @ Vector((-0.46 * width, depth * 0.34, zh - 0.024))
                p1 = base + rot @ Vector(( 0.46 * width, depth * 0.34, zh - 0.024))
                v10.add_beam(bm_bi_led, p0, p1, 0.008, 0.006)
        add_box(bm_bi_fr, base + rot @ Vector((0.0, -0.02, 0.02)), (width - 0.02, depth - 0.06, 0.04), rot)
        realized_bookcases.append(dict(
            name=lbl, cx=round(cx, 4), cy=round(cy, 4), z_base=round(z_base, 4),
            yaw_deg=round(yaw_deg, 2), width=round(width, 3), depth=round(depth, 3),
            height=round(h_use, 3), shelves=shelves,
        ))
        print(f"  Wall-scribed bookcase {lbl:16s}: pos=({cx:+.2f},{cy:+.2f},{z_base:.2f}) yaw={yaw_deg:+.1f} h={h_use:.2f}", flush=True)

    # Signature Right-Wing Warm Panelled Oak Headboard Accent Wall tucked cleanly BEHIND bed pillows (+Y local of bed!)
    bed_rot = Matrix.Rotation(math.radians(BED_YAW_DEG), 4, "Z")
    hb_ctr = Vector((BED_CENTER_XY[0], BED_CENTER_XY[1], FLOOR_L1_Z)) + bed_rot @ Vector((0.0, 1.24, 0.0))
    add_box(bm_oak_bi, hb_ctr + bed_rot @ Vector((0.0, 0.0, 1.48)), (3.85, 0.07, 2.96), bed_rot)
    for vx in np.linspace(-1.65, 1.65, 9):
        v10.add_beam(bm_bi_fr, hb_ctr + bed_rot @ Vector((vx, -0.038, 0.05)),
                     hb_ctr + bed_rot @ Vector((vx, -0.038, 2.90)), 0.006, 0.006)
    v10.add_beam(bm_bi_led, hb_ctr + bed_rot @ Vector((-1.80, -0.042, 2.86)),
                 hb_ctr + bed_rot @ Vector((1.80, -0.042, 2.86)), 0.015, 0.010)

    # 9. Soft Wave-Fold Sheer Linen Curtains framing the Right Bedroom Wing & Left Dining Wing Jambs!
    bm_curt = bmesh.new()
    for cx, cy, z0, z1, yaw_d, w_c in [
        ( 6.65, -4.65, FLOOR_L1_Z + 0.03, 3.95, -44.0, 0.68),
        (10.35, -6.15, FLOOR_L1_Z + 0.03, 4.35, -12.0, 0.68),
        (-9.65, -3.95, FLOOR_L1_Z + 0.03, 3.65,  10.0, 0.62),
        (-4.55, -2.95, FLOOR_L1_Z + 0.03, 3.30,  18.0, 0.62),
    ]:
        c_rot = Matrix.Rotation(math.radians(yaw_d), 4, "Z")
        nu, nz = 20, 7
        cgrid = []
        for iz in range(nz):
            fz = iz / (nz - 1)
            zv = z0 + fz * (z1 - z0)
            row = []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = (fu - 0.5) * w_c
                ly = 0.044 * math.sin(fu * math.tau * 3.5) * (0.60 + 0.40 * (1.0 - fz))
                row.append(bm_curt.verts.new(Vector((cx, cy, zv)) + c_rot @ Vector((lx, ly, 0.0))))
            cgrid.append(row)
        for iz in range(nz - 1):
            for iu in range(nu - 1):
                bm_curt.faces.new((cgrid[iz][iu], cgrid[iz][iu + 1], cgrid[iz + 1][iu + 1], cgrid[iz + 1][iu]))

    for bm_t in (
        bm_bglass, bm_bframe, bm_bsteel, bm_st_oak, bm_st_steel, bm_st_glass,
        bm_led, bm_cfr, bm_csteel, bm_sky_glass, bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck,
        bm_oak_bi, bm_bi_led, bm_bi_fr, bm_curt,
    ):
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)

    objs.extend([
        v10.link_mesh("balustrade_glass", bm_bglass, mats["glass"], smooth=False, uv_scale=0.5),
        v10.link_mesh("balustrade_frame", bm_bframe, mats["frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        v10.link_mesh("balustrade_posts", bm_bsteel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        v10.link_mesh("staircase_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        v10.link_mesh("staircase_steel", bm_st_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        v10.link_mesh("staircase_glass", bm_st_glass, mats["glass"], smooth=False, uv_scale=0.5),
        v10.link_mesh("ceiling_led_halos", bm_led, mats["led_warm"], smooth=False, uv_scale=1.0),
        v10.link_mesh("oculus_and_halo_frames", bm_cfr, mats["frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        v10.link_mesh("chandelier_cables", bm_csteel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        v10.link_mesh("oculus_skylight_glass", bm_sky_glass, mats["glass"], smooth=False, uv_scale=0.5),
        v10.link_mesh("kitchen_island_oak", bm_ki_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        v10.link_mesh("kitchen_island_stone", bm_ki_st, mats["counter"], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        v10.link_mesh("kitchen_sink_faucet", bm_ki_ch, mats["steel"], smooth=True, sharp_deg=45.0, uv_scale=1.0),
        v10.link_mesh("kitchen_cooktop_backing", bm_ki_ck, mats["cooktop"], smooth=False, uv_scale=1.0),
        v10.link_mesh("interior_builtin_oak", bm_oak_bi, mats["soffit_wood"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        v10.link_mesh("interior_shelf_leds", bm_bi_led, mats["led_warm"], smooth=False, uv_scale=1.0),
        v10.link_mesh("interior_shelf_plinth", bm_bi_fr, mats["frame"], smooth=False, uv_scale=1.0),
        v10.link_mesh("interior_linen_curtains", bm_curt, mats["linen"], smooth=True, sharp_deg=65.0, uv_scale=1.2),
    ])
    return objs, realized_bookcases


# ---------------------------------------------------------------------------
# Stage 5: Curtain Walls, Teal Reveals, Cedar Louvers & 4 CITYDOR1 Interactive Doors
# ---------------------------------------------------------------------------
def build_planar_curtain_wall(
    bvh: BVHTree, pts_xy, z_lo: float, z_hi_max: float,
    bm_teal, bm_frame, bm_glass, bm_steel,
    opened_bays=(), mid_transom_z=None, add_teal_head=True, door_head_z=None,
):
    """Build planar-per-bay glazing + dark bronze mullions + shell-scribed dark-teal reveals."""
    pts = [Vector((float(x), float(y), 0.0)) for x, y in pts_xy]
    n_pts = len(pts)
    n_bays = n_pts - 1

    # Outward normals (ordered left -> right along front => t x Z points outward -Y!)
    normals = []
    for i in range(n_pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        normals.append(t.cross(Z_AXIS).normalized())

    z_tops = []
    for p in pts:
        zt = ray_shell_z(bvh, p.x, p.y, z_lo + 1.40, 1.0, z_hi_max - z_lo + 1.5)
        z_tops.append(min(z_hi_max, zt - 0.015) if (zt is not None and zt > z_lo + 1.5) else z_hi_max)

    # Top teal reveal & bronze header
    if add_teal_head:
        ht_secs, hf_secs, sf_secs = [], [], []
        for p, n, zt in zip(pts, normals, z_tops):
            ht_secs.append([
                Vector((p.x, p.y, zt + 0.08)) - n * 0.24,
                Vector((p.x, p.y, zt + 0.08)) + n * 0.20,
                Vector((p.x, p.y, zt - 0.025)) + n * 0.16,
                Vector((p.x, p.y, zt - 0.025)) - n * 0.18,
            ])
            hf_secs.append([
                Vector((p.x, p.y, zt + 0.015)) - n * 0.048,
                Vector((p.x, p.y, zt + 0.015)) + n * 0.048,
                Vector((p.x, p.y, zt - 0.050)) + n * 0.048,
                Vector((p.x, p.y, zt - 0.050)) - n * 0.048,
            ])
            sf_secs.append([
                Vector((p.x, p.y, z_lo - 0.01)) - n * 0.048,
                Vector((p.x, p.y, z_lo - 0.01)) + n * 0.048,
                Vector((p.x, p.y, z_lo + 0.026)) + n * 0.048,
                Vector((p.x, p.y, z_lo + 0.026)) - n * 0.048,
            ])
        joinery.sweep(bm_teal, ht_secs)
        joinery.sweep(bm_frame, hf_secs)
        # Bottom sill only on closed runs (open bays get flush steel sliding track)

    # Bays: planar glass quads, bronze sills / steel tracks, optional horizontal mid-height transom
    for i in range(n_bays):
        p0, p1 = pts[i], pts[i + 1]
        z0, z1 = z_tops[i], z_tops[i + 1]
        tang = (p1 - p0).normalized()
        n = tang.cross(Z_AXIS).normalized()
        is_open = i in opened_bays

        if not add_teal_head:
            v10.add_beam(bm_frame, p0 + Z_AXIS * (z0 - 0.03), p1 + Z_AXIS * (z1 - 0.03), 0.048, 0.036, up=n)

        if mid_transom_z is not None:
            v10.add_beam(bm_frame, p0 + Z_AXIS * mid_transom_z, p1 + Z_AXIS * mid_transom_z, 0.052, 0.044, up=n)

        if is_open:
            # Flush recessed stainless sliding track on threshold!
            for off in (-0.036, 0.036):
                v10.add_beam(bm_steel, p0 + n * off + Z_AXIS * (z_lo + 0.004),
                             p1 + n * off + Z_AXIS * (z_lo + 0.004), 0.009, 0.005, up=n)
            # If this tall bay has a lower interactive sliding door (`z_lo .. door_head_z`), add door transom & fixed upper glass!
            if door_head_z is not None and min(z0, z1) > door_head_z + 0.25:
                v10.add_beam(bm_frame, p0 + Z_AXIS * door_head_z, p1 + Z_AXIS * door_head_z, 0.050, 0.038, up=n)
                v00 = bm_glass.verts.new(p0 + Z_AXIS * (door_head_z + 0.022))
                v10_v = bm_glass.verts.new(p1 + Z_AXIS * (door_head_z + 0.022))
                v11 = bm_glass.verts.new(p1 + Z_AXIS * (z1 - 0.035))
                v01 = bm_glass.verts.new(p0 + Z_AXIS * (z0 - 0.035))
                bm_glass.faces.new((v00, v10_v, v11, v01))
        else:
            v10.add_beam(bm_frame, p0 + Z_AXIS * (z_lo + 0.018), p1 + Z_AXIS * (z_lo + 0.018), 0.048, 0.026, up=n)
            v00 = bm_glass.verts.new(p0 + Z_AXIS * (z_lo + 0.025))
            v10_v = bm_glass.verts.new(p1 + Z_AXIS * (z_lo + 0.025))
            v11 = bm_glass.verts.new(p1 + Z_AXIS * (z1 - 0.035))
            v01 = bm_glass.verts.new(p0 + Z_AXIS * (z0 - 0.035))
            bm_glass.faces.new((v00, v10_v, v11, v01))

    # Vertical chamfered bronze mullions at every station
    for i, (p, zt) in enumerate(zip(pts, z_tops)):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = ((pts[i + 1] - pts[i]).normalized() + (pts[i] - pts[i - 1]).normalized()).normalized()
        n = t.cross(Z_AXIS).normalized()
        ring = [p + t * dt + n * dn + Z_AXIS * (z_lo - 0.010)
                for dt, dn in ((-0.024, -0.046), (0.024, -0.046), (0.029, -0.041), (0.029, 0.041),
                               (0.024, 0.046), (-0.024, 0.046), (-0.029, 0.041), (-0.029, -0.041))]
        joinery.prism(bm_frame, ring, Z_AXIS * max(0.2, zt - z_lo + 0.035))

    return pts, z_tops, normals


def build_scribed_cedar_louvers(bm_cedar, bm_frame, bvh: BVHTree, louver_specs, blade_yaw_deg: float):
    """Build vertical beveled honey-cedar brise-soleil blades scribed directly to Tripo_Carved_Shell
    at BOTH ends so ZERO blade pokes outside the shell and ZERO blade floats!"""
    ang = math.radians(blade_yaw_deg)
    axis = Vector((-math.sin(ang), -math.cos(ang), 0.0))
    across = Z_AXIS.cross(axis)
    section = [
        (-0.026, -0.145), (0.026, -0.145), (0.038, -0.128), (0.038, 0.128),
        (0.026,  0.145), (-0.026, 0.145), (-0.038, 0.128), (-0.038, -0.128),
    ]
    built = 0
    for x_c, y_c in louver_specs:
        bot_ring, top_ring = [], []
        ok = True
        zb_min, zt_max = 1e9, -1e9
        for dt, dn in section:
            q = Vector((x_c, y_c, 0.0)) + across * dt + axis * dn
            hit_t = bvh.ray_cast(Vector((q.x, q.y, 2.10)), Z_AXIS, 5.8)[0]
            hit_b = bvh.ray_cast(Vector((q.x, q.y, 2.10)), -Z_AXIS, 2.4)[0]
            top_out = bvh.ray_cast(Vector((q.x, q.y, 9.50)), -Z_AXIS, 9.5)[0]
            if hit_t is None or hit_b is None:
                ok = False
                break
            zb = max(PATIO_Z - 0.05, hit_b.z - 0.015)
            zt = hit_t.z + 0.015
            if top_out is not None:
                zt = min(zt, top_out.z - 0.10)
            if zt - zb < 0.85:
                ok = False
                break
            bot_ring.append(Vector((q.x, q.y, zb)))
            top_ring.append(Vector((q.x, q.y, zt)))
            zb_min = min(zb_min, zb)
            zt_max = max(zt_max, zt)
        if not ok:
            continue
        joinery.sweep(bm_cedar, [bot_ring, top_ring])
        for z_shoe in (zb_min + 0.022, zt_max - 0.022):
            shoe_ring = [Vector((x_c, y_c, z_shoe - 0.018)) + across * w + axis * s
                         for w, s in ((-0.044, -0.125), (0.044, -0.125), (0.044, 0.125), (-0.044, 0.125))]
            joinery.prism(bm_frame, shoe_ring, Z_AXIS * 0.036)
        built += 1
    return built


def build_rear_window_l1(bm_frame, bm_teal, bm_glass, bvh: BVHTree):
    """Build sleek 5-bay L1 rear panoramic garden window matching the carved rounded-rectangle opening."""
    rx, cx = 4.18, 0.50
    z0, z1 = 0.48, 3.04
    zc, rz = 0.5 * (z0 + z1), 0.5 * (z1 - z0)

    def wall_y(xv):
        u = (xv - 0.50) / 4.25
        return 6.08 - 0.72 * (u * u)

    n_bays = 5
    bxs = np.linspace(cx - rx, cx + rx, n_bays + 1)
    bys = [wall_y(float(x)) for x in bxs]

    # Scribed dark-teal reveal sleeve & bronze perimeter stop
    n_ring = 52
    teal_secs, frame_secs = [], []
    for k in range(n_ring):
        a = math.tau * k / n_ring
        ca, sa = math.cos(a), math.sin(a)
        x = cx + rx * (abs(ca) ** 0.30) * (1.0 if ca >= 0 else -1.0)
        z = zc + rz * (abs(sa) ** 0.30) * (1.0 if sa >= 0 else -1.0)
        ym = wall_y(x)
        d_out = Vector((ca / max(rx, 0.1), 0.0, sa / max(rz, 0.1))).normalized()
        p = Vector((x, ym, z))
        teal_secs.append([
            p + d_out * 0.12 + Vector((0.0,  0.24, 0.0)),
            p + d_out * 0.03 + Vector((0.0,  0.26, 0.0)),
            p + Vector((0.0,  0.052, 0.0)),
            p + Vector((0.0, -0.052, 0.0)),
            p + d_out * 0.03 - Vector((0.0,  0.24, 0.0)),
            p + d_out * 0.12 - Vector((0.0,  0.22, 0.0)),
        ])
        frame_secs.append([
            p + d_out * 0.030 + Vector((0.0,  0.050, 0.0)),
            p - d_out * 0.032 + Vector((0.0,  0.050, 0.0)),
            p - d_out * 0.032 - Vector((0.0,  0.050, 0.0)),
            p + d_out * 0.030 - Vector((0.0,  0.050, 0.0)),
        ])
    joinery.sweep(bm_teal, teal_secs, loop=True, closed=True)
    joinery.sweep(bm_frame, frame_secs, loop=True, closed=True)

    for i in range(n_bays):
        xa, xb = float(bxs[i]), float(bxs[i + 1])
        ya, yb = float(bys[i]), float(bys[i + 1])
        rows = []
        for t in np.linspace(0.0, 1.0, 6):
            px = xa + t * (xb - xa)
            py = ya + t * (yb - ya)
            u = min(0.995, abs(px - cx) / rx)
            p_exp = 2.0 / 0.30
            dz = rz * ((1.0 - (u ** p_exp)) ** (1.0 / p_exp))
            rows.append((bm_glass.verts.new((px, py, zc - dz + 0.02)),
                         bm_glass.verts.new((px, py, zc + dz - 0.02))))
        for lr, rr in zip(rows, rows[1:]):
            bm_glass.faces.new((lr[0], rr[0], rr[1], lr[1]))
    for i in range(1, n_bays):
        v10.add_beam(bm_frame, Vector((float(bxs[i]), float(bys[i]), z0 + 0.01)),
                     Vector((float(bxs[i]), float(bys[i]), z1 - 0.01)), 0.028, 0.048, up=Vector((0, 1, 0)))


def build_glazing_louvers_and_doors(shell_obj, mats, out_dir: Path):
    """Build ALL crescent curtain walls, teal reveals, left & right cedar louvers,
    and 4 `CITYDOR1` interactive doors (`main_entry`, `rotunda_entry_slide`,
    `right_patio_slide`, `l2_terrace_slide`)."""
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_teal = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_steel = bmesh.new()
    door_records = []

    def add_sliding_door(door_id, p0, p1, z_bot, z_top, out_n, slide_vec, track_offset=-0.055, interact_r=2.6):
        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
            p0, p1, z_bot, z_top, out_n, track_offset=track_offset, handle_height=1.05, handle_side=0.22,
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
            pivot=piv, closed_yaw_rad=yaw_bay, link_mesh_fn=v10.link_mesh,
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
            "interact_radius": interact_r, "sky_vis": 0.78, "warm_lamp": 0.25, "ao": 0.90,
        })

    # 1. CENTRAL DOUBLE-HEIGHT GLASS ROTUNDA DRUM (8 planar bays around front arc!)
    #    Angles from -158 deg (left cheek) around -90 deg (front apex (1.00, -4.60)) to -22 deg (right cheek)!
    rot_angs = np.linspace(math.radians(-156.0), math.radians(-24.0), 9)
    rot_xy = [(ROTUNDA_CX + ROTUNDA_RX * math.cos(a), ROTUNDA_CY + ROTUNDA_RY * math.sin(a)) for a in rot_angs]
    # Bay 4 is centered right at the front apex (X ~ +1.00, Y ~ -4.58) -> Interactive Door #1 (`rotunda_entry_slide`)!
    rot_pts, rot_ztops, rot_norms = build_planar_curtain_wall(
        bvh, rot_xy, PATIO_Z, 6.90, bm_teal, bm_frame, bm_glass, bm_steel,
        opened_bays=(4,), mid_transom_z=FLOOR_L2_Z - 0.05, add_teal_head=True,
        door_head_z=PATIO_Z + DOOR_HEIGHT_M,
    )
    # Export Interactive Door #1 (`rotunda_entry_slide`) — slides cleanly left behind bay 3!
    r_p0, r_p1 = rot_pts[4], rot_pts[5]
    r_out = (r_p1 - r_p0).cross(Z_AXIS).normalized()
    add_sliding_door(
        "rotunda_entry_slide", r_p0, r_p1, PATIO_Z, PATIO_Z + DOOR_HEIGHT_M - 0.02,
        r_out, -(r_p1 - r_p0) * 0.94, track_offset=-0.055,
    )

    # 2. LEFT WING PANORAMIC DINING CURTAIN WALL (7 planar bays curving smoothly under the left ceramic brow!)
    left_xy = [
        (-11.85, -3.60), (-10.65, -4.12), (-9.35, -4.22), (-8.00, -4.06),
        (-6.65, -3.76), (-5.25, -3.38), (-3.85, -2.90),
    ]
    build_planar_curtain_wall(
        bvh, left_xy, FLOOR_L1_Z, 4.70, bm_teal, bm_frame, bm_glass, bm_steel,
        opened_bays=(), add_teal_head=True,
    )
    # 7 vertical beveled warm honey-cedar brise-soleil louvers on far-left cheek (matching shell_crescent-clean.png!)
    left_louver_xy = [
        (-12.30, -3.55), (-11.96, -3.82), (-11.62, -4.06), (-11.28, -4.26),
        (-10.94, -4.40), (-10.60, -4.48), (-10.26, -4.52),
    ]
    n_ll = build_scribed_cedar_louvers(bm_cedar, bm_frame, bvh, left_louver_xy, blade_yaw_deg=-16.0)
    print(f"LEFT CEDAR LOUVERS: {n_ll} scribed blades", flush=True)

    # 3. RIGHT WING PANORAMIC BEDROOM CURTAIN WALL (7 planar bays curving cleanly under the right brow!)
    #    Bay 1 (`(+5.55, -3.95) -> (+6.55, -5.15)`) is Interactive Door #3 (`right_patio_slide`) opening to forecourt!
    right_xy = [
        ( 4.60, -2.70), ( 5.55, -3.95), ( 6.55, -5.15), ( 7.75, -6.18),
        ( 9.05, -6.82), (10.30, -6.68), (11.35, -5.92), (12.05, -4.75),
    ]
    rwing_pts, rwing_zt, _ = build_planar_curtain_wall(
        bvh, right_xy, PATIO_Z, 5.30, bm_teal, bm_frame, bm_glass, bm_steel,
        opened_bays=(1,), add_teal_head=True, door_head_z=PATIO_Z + DOOR_HEIGHT_M,
    )
    rw_p0, rw_p1 = rwing_pts[1], rwing_pts[2]
    rw_out = (rw_p1 - rw_p0).cross(Z_AXIS).normalized()
    add_sliding_door(
        "right_patio_slide", rw_p0, rw_p1, PATIO_Z, PATIO_Z + DOOR_HEIGHT_M - 0.02,
        rw_out, (rw_p1 - rw_p0) * 0.94, track_offset=-0.055,
    )
    # 8 vertical beveled warm honey-cedar brise-soleil louvers seated cleanly along the sweeping outer-right cheek!
    right_louver_xy = [
        ( 9.65, -7.25), ( 9.95, -7.15), (10.25, -6.96), (10.55, -6.72),
        (10.85, -6.42), (11.15, -6.08), (11.45, -5.68), (11.75, -5.24),
    ]
    n_rl = build_scribed_cedar_louvers(bm_cedar, bm_frame, bvh, right_louver_xy, blade_yaw_deg=26.0)
    print(f"RIGHT CEDAR LOUVERS: {n_rl} scribed blades", flush=True)

    # 4. ICONIC HINGED WARM HONEY-OAK MAIN ENTRY DOOR WITH VERTICAL AMBER LED SLIT (`main_entry`)
    #    Positioned in the carved inner-left ceramic cheek portal (`X=-2.62, Y=-2.35`, matching shell_crescent-clean.png!)
    e_ctr = Vector((-2.62, -2.35, FLOOR_L1_Z))
    e_u = Vector((0.96, -0.28, 0.0)).normalized()
    e_n = Vector((-0.28, -0.96, 0.0)).normalized()  # faces outward toward crescent forecourt
    d_w = 1.14
    d_h = 2.30
    e_p0 = e_ctr - e_u * (0.5 * d_w)
    e_p1 = e_ctr + e_u * (0.5 * d_w)
    # Static bronze jamb surround + dark-teal arched portal sleeve lining the carved cheek
    contour_f = joinery.arch(0.61, 1.78, 0.59, -0.01, segments=22)
    t_secs, f_secs = [], []
    for cx_a, cz_a in contour_f:
        p = e_ctr + e_u * cx_a + Z_AXIS * cz_a
        t_secs.append([p + e_n * 0.24, p - e_n * 0.24, p - e_n * 0.24 + Z_AXIS * 0.02, p + e_n * 0.24 + Z_AXIS * 0.02])
    # Clean rectangular jamb frame & header inside arched portal
    for sgn in (-1.0, 1.0):
        jp = e_ctr + e_u * (sgn * (0.5 * d_w + 0.032))
        v10.add_beam(bm_frame, jp, jp + Z_AXIS * (d_h + 0.04), 0.055, 0.060, up=e_n)
    v10.add_beam(bm_frame, e_p0 + Z_AXIS * (d_h + 0.03), e_p1 + Z_AXIS * (d_h + 0.03), 0.055, 0.055, up=e_n)
    v10.add_beam(bm_steel, e_p0 + Z_AXIS * 0.005, e_p1 + Z_AXIS * 0.005, 0.12, 0.010, up=e_n)

    # Movable hinged slatted oak door leaf with vertical glowing amber LED slit & 1.05 m brushed steel pull!
    d_yaw = math.atan2(e_u.y, e_u.x)
    d_rot = Matrix.Rotation(d_yaw, 4, "Z")
    bm_dw = bmesh.new()
    bm_df = bmesh.new()
    bm_dl = bmesh.new()
    bm_ds = bmesh.new()
    add_box(bm_dw, e_ctr + Z_AXIS * (0.018 + 0.5 * d_h), (d_w - 0.02, 0.054, d_h - 0.02), d_rot)
    for side_s in (-1.0, 1.0):
        for u_slat in (-0.36, -0.24, -0.12, 0.12, 0.24, 0.36):
            sp = e_ctr + e_u * (u_slat * d_w) + e_n * (side_s * 0.028)
            v10.add_beam(bm_df, sp + Z_AXIS * 0.04, sp + Z_AXIS * (d_h - 0.02), 0.004, 0.004)
        # Signature glowing vertical amber light slit down the center of the warm timber entry door!
        lp = e_ctr + e_n * (side_s * 0.031)
        v10.add_beam(bm_dl, lp + Z_AXIS * 0.20, lp + Z_AXIS * (d_h - 0.20), 0.011, 0.005)
        # Brushed steel vertical pull handle on BOTH faces at true 1:1 adult height (1.05 m above floor!)
        hp = e_ctr - e_u * (d_w * 0.34) + e_n * (side_s * 0.054)
        v10.add_beam(bm_ds, hp + Z_AXIS * 0.78, hp + Z_AXIS * 1.32, 0.013, 0.013)
        for zh in (0.85, 1.25):
            v10.add_beam(bm_ds, hp - e_n * (side_s * 0.032) + Z_AXIS * zh, hp + Z_AXIS * zh, 0.010, 0.010)
    hinge_piv = Vector((e_p1.x, e_p1.y, FLOOR_L1_Z))
    u_hinge = (e_p0 - e_p1).normalized()
    hinge_yaw = math.atan2(u_hinge.y, u_hinge.x)
    m_glb, m_sha = interactive_doors.export_door_glb(
        out_dir, "main_entry",
        [
            ("wood", bm_dw, mats["soffit_wood"], True, 35.0, 0.55),
            ("frame", bm_df, mats["frame"], False, 35.0, 1.0),
            ("led", bm_dl, mats["led_warm"], False, 35.0, 1.0),
            ("steel", bm_ds, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=hinge_piv, closed_yaw_rad=hinge_yaw, link_mesh_fn=v10.link_mesh,
    )
    door_records.append({
        "id": "main_entry", "glb": str(m_glb), "glb_sha256": m_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(hinge_piv.x, 4), round(hinge_piv.y, 4), round(hinge_piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(hinge_yaw), 3),
        "swing_deg": -94.0,
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(e_p0.x, 4), round(e_p0.y, 4)], [round(e_p1.x, 4), round(e_p1.y, 4)]],
        "z_range": [round(FLOOR_L1_Z, 3), round(FLOOR_L1_Z + d_h, 3)],
        "interact_radius": 2.6, "sky_vis": 0.72, "warm_lamp": 0.34, "ao": 0.88,
    })

    # 5. L2 REAR SKY-LOGGIA CURTAIN WALL (4 planar bays at Y = +5.58, X in [-2.35, +3.55])
    #    Bay 1 (`X = [-0.875, +0.60]`) is Interactive Door #4 (`l2_terrace_slide`), sliding cleanly right behind bay 2!
    #    Note: stations ordered right -> left so `t x Z` points outward (+Y toward rear loggia)!
    l2_loggia_xy = [(float(x), 5.58) for x in np.linspace(3.55, -2.35, 5)]
    l2_pts, l2_zt, _ = build_planar_curtain_wall(
        bvh, l2_loggia_xy, FLOOR_L2_Z, 6.45, bm_teal, bm_frame, bm_glass, bm_steel,
        opened_bays=(2,), add_teal_head=True, door_head_z=FLOOR_L2_Z + 2.30,
    )
    l2_p0, l2_p1 = l2_pts[2], l2_pts[3]
    l2_out = (l2_p1 - l2_p0).cross(Z_AXIS).normalized()
    add_sliding_door(
        "l2_terrace_slide", l2_p0, l2_p1, FLOOR_L2_Z, FLOOR_L2_Z + 2.28,
        l2_out, -(l2_p1 - l2_p0) * 0.94, track_offset=-0.055,
    )

    # 6. L1 Rear Panoramic Garden Window (`X in [-3.7, +4.7], Y ~ +6.0`) + L2 Rear Sky-Loggia Teal Reveal Rim!
    build_rear_window_l1(bm_frame, bm_teal, bm_glass, bvh)
    # Continuous sculpted dark-teal reveal sleeve framing the recessed L2 rear sky-loggia opening!
    rx2, cx2 = 3.22, 0.60
    z0_2, z1_2 = LOGGIA_L2_Z - 0.01, 6.44
    zc2, rz2 = 0.5 * (z0_2 + z1_2), 0.5 * (z1_2 - z0_2)
    log_teal = []
    for k in range(48):
        a = math.tau * k / 48
        ca, sa = math.cos(a), math.sin(a)
        x = cx2 + rx2 * (abs(ca) ** 0.35) * (1.0 if ca >= 0 else -1.0)
        z = (zc2 + rz2 * (abs(sa) ** 0.42)) if sa >= 0.0 else max(z0_2, zc2 - rz2 * (abs(sa) ** 0.35))
        u_w = (x - cx2) / rx2
        y_edge = 7.76 - 0.58 * (u_w * u_w)
        d_out = Vector((ca / rx2, 0.0, sa / rz2)).normalized()
        p = Vector((x, y_edge, z))
        log_teal.append([
            p + d_out * 0.10 + Vector((0.0,  0.14, 0.0)),
            p + d_out * 0.02 + Vector((0.0,  0.18, 0.0)),
            p - Vector((0.0, 0.14, 0.0)),
            p + d_out * 0.10 - Vector((0.0, 0.12, 0.0)),
        ])
    joinery.sweep(bm_teal, log_teal, loop=True, closed=True)

    for bm_t in (bm_teal, bm_frame, bm_glass, bm_cedar, bm_steel):
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)

    return [
        v10.link_mesh("teal_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.5),
        v10.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        v10.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        v10.link_mesh("cedar_louvers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        v10.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 6: Walkable Collision (`collision.json` + `walk_spec.json`)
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

    # Explicit walkable top surfaces across approach, forecourt, L1, L2, and L2 rear sky-loggia!
    for name in (
        "entry_steps", "crescent_forecourt_plaza", "interior_l1_floor",
        "interior_l2_floor", "l2_rear_loggia_deck",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    # Smooth helical walkable ramp triangles for L1 -> L2 spiral staircase!
    add_stair_collision(walk_tris, WELL_12, RADIUS_12, FLOOR_L1_Z, FLOOR_L2_Z, RISERS_12, START_12, END_12)

    # Wall collision: closed glass, balustrades, stair guard, cedar louvers, kitchen island, built-ins, decimated shell
    # (Interactive doors are handled dynamically by CITYDOR1!)
    for name in (
        "architectural_glass", "balustrade_glass", "staircase_glass",
        "cedar_louvers", "kitchen_island_oak", "interior_builtin_oak",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45)

    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.ops.object.select_all(action="DESELECT")
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 2000 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.55)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Helper for spiral stair route waypoints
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

    # Exact bay center points for our 4 interactive doors!
    # rotunda_entry_slide (bay 4 of rot_angs): midpoint ~ (+1.68, -4.53)
    a4_0 = math.radians(-156.0 + 4 * 132.0 / 8.0)
    a4_1 = math.radians(-156.0 + 5 * 132.0 / 8.0)
    r4_p0 = Vector((ROTUNDA_CX + ROTUNDA_RX * math.cos(a4_0), ROTUNDA_CY + ROTUNDA_RY * math.sin(a4_0), 0.0))
    r4_p1 = Vector((ROTUNDA_CX + ROTUNDA_RX * math.cos(a4_1), ROTUNDA_CY + ROTUNDA_RY * math.sin(a4_1), 0.0))
    r4_mid = 0.5 * (r4_p0 + r4_p1)
    r4_out = (r4_p1 - r4_p0).cross(Z_AXIS).normalized()

    # right_patio_slide (bay 1 of right_xy): (5.55, -3.95) -> (6.55, -5.15)
    rw_mid = Vector((6.05, -4.55, 0.0))
    rw_out = Vector((6.55 - 5.55, -5.15 + 3.95, 0.0)).cross(Z_AXIS).normalized()

    # main_entry hinged oak door: center (-2.62, -2.35), outward normal (-0.28, -0.96)
    me_ctr = Vector((-2.62, -2.35, 0.0))
    me_out = Vector((-0.28, -0.96, 0.0)).normalized()

    # l2_terrace_slide (bay 2 of l2_loggia_xy: x from 0.60 to -0.875 at y=5.58)
    l2d_mid = Vector((-0.1375, 5.58, 0.0))

    def pt3(v, z):
        return [round(v.x, 3), round(v.y, 3), round(z, 3)]

    route_l1_to_l2_terrace = [
        [ 1.00, -6.15, STEP0_Z],
        [ 1.25, -5.35, PATIO_Z],
        pt3(r4_mid + r4_out * 0.70, PATIO_Z),
        pt3(r4_mid, FLOOR_L1_Z),                 # dead-center through rotunda_entry_slide!
        pt3(r4_mid - r4_out * 1.15, FLOOR_L1_Z),
        [ 1.00, -1.50, FLOOR_L1_Z],              # inside double-height rotunda atrium!
        [-0.80,  0.40, FLOOR_L1_Z],
        [-1.85,  1.85, FLOOR_L1_Z],              # wide atrium foyer approaching spiral stair!
        polar_pt(WELL_12, 1.48, START_12 + 26.0, FLOOR_L1_Z),
        polar_pt(WELL_12, 0.86, START_12 + 16.0, FLOOR_L1_Z),
        *stair_pts(WELL_12, 0.84, FLOOR_L1_Z, FLOOR_L2_Z, START_12, END_12, steps=36),
        polar_pt(WELL_12, 0.84, END_12 - 28.0, FLOOR_L2_Z),
        polar_pt(WELL_12, 1.85, END_12 - 28.0, FLOOR_L2_Z),
        [-0.14,  3.60, FLOOR_L2_Z],              # wide sunlit L2 panoramic mezzanine gallery!
        [-0.14,  4.65, FLOOR_L2_Z],
        [-0.14,  5.58, FLOOR_L2_Z],              # straight through l2_terrace_slide!
        [-0.14,  6.55, LOGGIA_L2_Z],             # out onto recessed L2 rear sky-loggia!
    ]

    route_main_entry_dining = [
        [ 1.00, -6.15, STEP0_Z],
        [-0.85, -5.20, PATIO_Z],
        [-2.40, -4.35, PATIO_Z],
        pt3(me_ctr + me_out * 0.90, PATIO_Z),
        pt3(me_ctr, FLOOR_L1_Z),                 # straight through hinged main_entry oak door!
        pt3(me_ctr - me_out * 1.10, FLOOR_L1_Z),
        [-2.05,  0.15, FLOOR_L1_Z],              # clear of inner left pier -> wide atrium foyer!
        [-4.20,  0.20, FLOOR_L1_Z],
        [-5.95, -0.85, FLOOR_L1_Z],              # into left panoramic dining hall!
        [-6.65, -1.60, FLOOR_L1_Z],
    ]

    route_right_patio_suite = [
        [ 1.00, -6.15, STEP0_Z],
        [ 3.10, -5.20, PATIO_Z],
        [ 4.95, -5.10, PATIO_Z],
        pt3(rw_mid + rw_out * 0.85, PATIO_Z),
        pt3(rw_mid, FLOOR_L1_Z),                 # straight through right_patio_slide!
        pt3(rw_mid - rw_out * 1.05, FLOOR_L1_Z),
        [ 7.45, -3.55, FLOOR_L1_Z],              # center of wide right master suite floor (clear of bed & headboard!)
        [ 6.95, -2.35, FLOOR_L1_Z],
    ]

    walk_spec = {
        "id": "shell_crescent",
        "routes": [
            {"name": "rotunda_to_l2_loggia", "points": route_l1_to_l2_terrace},
            {"name": "main_entry_to_dining", "points": route_main_entry_dining},
            {"name": "forecourt_to_right_suite", "points": route_right_patio_suite},
        ],
        "door_checks": [
            {"name": "rotunda_entry_slide", "from": pt3(r4_mid + r4_out * 0.85, PATIO_Z), "to": pt3(r4_mid - r4_out * 0.95, FLOOR_L1_Z)},
            {"name": "main_entry",          "from": pt3(me_ctr + me_out * 0.90, PATIO_Z), "to": pt3(me_ctr - me_out * 0.95, FLOOR_L1_Z)},
            {"name": "right_patio_slide",   "from": pt3(rw_mid + rw_out * 0.90, PATIO_Z), "to": pt3(rw_mid - rw_out * 0.95, FLOOR_L1_Z)},
            {"name": "l2_terrace_slide",    "from": [-0.14, 4.70, FLOOR_L2_Z],            "to": [-0.14, 6.50, LOGGIA_L2_Z]},
        ],
        "barriers": [
            {"name": "left_closed_glazing",   "from": [-7.55, -5.10, FLOOR_L1_Z], "to": [-7.55, -3.00, FLOOR_L1_Z]},
            {"name": "rotunda_closed_glass",  "from": [-0.80, -5.00, FLOOR_L1_Z], "to": [-0.40, -3.10, FLOOR_L1_Z]},
            {"name": "rear_l1_window",        "from": [ 0.50,  5.00, FLOOR_L1_Z], "to": [ 0.50,  7.20, FLOOR_L1_Z]},
            {"name": "l2_mezzanine_rail",     "from": [ 1.00,  2.40, FLOOR_L2_Z], "to": [ 1.00,  0.40, FLOOR_L2_Z]},
            {"name": "l2_loggia_rail",        "from": [ 0.60,  6.70, LOGGIA_L2_Z], "to": [ 0.60, 8.70, LOGGIA_L2_Z]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 7: Zero-Conflict UV1 Packing + Cycles OPTIX GI Lightmap Bake
# ---------------------------------------------------------------------------
def bake_crescent_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 128):
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get("UVMap"):
            v10.box_project_uv(o, scale=0.5, layer_name="UVMap")
        lm_uv = o.data.uv_layers.get("UVLightmap") or o.data.uv_layers.new(name="UVLightmap")
        lm_uv.active = True
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get("city_material", "")) if mat0 else ""
        if cm not in ("arch_glass", "arch_water"):
            bake_objs.append(o)

    from furnished_contacts import receivers

    bpy.ops.object.select_all(action="DESELECT")
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(38.0), margin_method="FRACTION",
        island_margin=0.0020, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

    def try_pack():
        bpy.ops.object.select_all(action="DESELECT")
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
        bpy.context.view_layer.objects.active = bake_objs[0]
        for shape, margin in [
            ("CONCAVE", 0.0022), ("CONCAVE", 0.0028),
            ("CONVEX", 0.0028), ("AABB", 0.0032), ("AABB", 0.0042),
        ]:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            conflicts = receivers(bake_objs, size)[3]
            print(f"UV1 packing {shape} {margin}: overlapping texels = {conflicts}", flush=True)
            if not conflicts:
                return f"{shape} {margin}"
        return None

    chosen_pack = try_pack()
    for fallback_deg in (28.0, 20.0, 14.0):
        if chosen_pack is not None:
            break
        for o in bake_objs:
            c_self = receivers([o], size)[3]
            if c_self > 0:
                print(f"UV1 self-overlap on {o.name}: {c_self} -> re-projecting at {fallback_deg:.0f} deg", flush=True)
                bpy.ops.object.select_all(action="DESELECT")
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
                bpy.ops.object.mode_set(mode="EDIT")
                bpy.ops.mesh.select_all(action="SELECT")
                bpy.ops.uv.smart_project(
                    angle_limit=math.radians(fallback_deg), margin_method="FRACTION",
                    island_margin=0.0030, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
                )
                bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="DESELECT")
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
        bpy.context.view_layer.objects.active = bake_objs[0]
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")
        chosen_pack = try_pack()
    if chosen_pack is None:
        raise ValueError("UV1 charts still overlap on the 1024x1024 lighting grid")
    bpy.context.scene["lighting_pack"] = chosen_pack

    with gpu_lock("c1-crescent:bake"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=80.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = v10.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "balustrade_glass", "staircase_glass", "oculus_skylight_glass"):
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

        print("BAKE 3/3: Cycles Warm Interior + Atrium Ring Chandelier GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.45

        bake_lights = []
        for lname, loc, energy, radius in [
            ("_BL_AtriumHi",  ( 1.00, -1.35, 5.20), 520, 0.95),
            ("_BL_AtriumLo",  ( 1.00, -1.20, 2.75), 340, 0.80),
            ("_BL_LivingBk",  ( 0.85,  3.50, 2.85), 320, 0.85),
            ("_BL_DiningC",   (-8.00, -0.80, 3.30), 380, 0.75),
            ("_BL_Kitchen",   (-5.80,  1.60, 2.85), 240, 0.60),
            ("_BL_BedroomC",  ( 8.60, -2.90, 3.60), 380, 0.75),
            ("_BL_BedroomIn", ( 6.50, -0.60, 2.95), 240, 0.60),
            ("_BL_L2MezzC",   ( 0.60,  3.45, 6.20), 340, 0.80),
            ("_BL_L2Left",    (-3.20,  3.60, 6.00), 220, 0.65),
            ("_BL_L2Right",   ( 4.10,  2.80, 6.00), 220, 0.65),
            ("_BL_Forecourt", ( 1.00, -5.20, 2.20), 140, 0.75),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.72, 0.40)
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
    v10.write_png(lm_path, rgba)
    print(f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})", flush=True)
    return lm_path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--tripo", type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    p.add_argument("--props", type=Path, default=None)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    v10.clear_scene()
    mats = build_crescent_materials(a.scans)

    shell, features = build_tripo_hollow_shell(a.tripo, mats)
    pv_objs, laminate = build_twin_wing_pv_laminates(shell, features, mats)
    flr_objs = build_forecourt_floors_and_plinth(shell, mats)
    int_objs, realized_bookcases = build_interior_floors_stair_and_millwork(shell, mats)
    ext_objs, door_records = build_glazing_louvers_and_doors(shell, mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)

    # IMPORTANT: Keep `solar_pv_arrays` immediately before `solar_pv_frames` in scene/GLB order!
    all_objs = [shell, *pv_objs, *flr_objs, *int_objs, *ext_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "shell_crescent"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"TRIPO-ARCH shell_crescent: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()}",
        flush=True,
    )

    if total_tris >= 59900:
        raise ValueError(f"Fitted architecture exceeds the LOD0 budget ({total_tris} >= 59900)")

    col_path = export_walkable_collision(shell, a.out)
    lm_path = bake_crescent_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples) if a.bake else None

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
        "id": "shell_crescent",
        "kind": "courtyard_habitat",
        "floors": 2,
        "backend": "Tripo H3.1 HD OpenVDB hollow shell + CAD architectural millwork + CC0 instanced prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": v10.sha256_file(a.tripo),
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], 0.0]],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": len(door_records), "handle": len(door_records) * 2},
            "assemblies": {"primary_entry": ["door", "threshold", "handle"]},
        },
        "lightmap": str(lm_path) if lm_path else None,
        "lightmap_sha256": v10.sha256_file(lm_path) if lm_path else None,
        "collision": str(col_path),
        "collision_sha256": v10.sha256_file(col_path),
        "doors": str(doors_path),
        "doors_sha256": doors_sha,
        "props": str(a.props) if a.props and a.props.exists() else None,
        "props_sha256": v10.sha256_file(a.props) if a.props and a.props.exists() else None,
        "scans_dir": str(a.scans),
        "material_profiles": mat_profiles,
        "master_sha256": v10.sha256_file(a.out / "master.glb"),
        "roof_laminate": laminate,
        "shell_finish": features["finish"],
        "bookcases": realized_bookcases,
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            "build_shell_crescent.py": v10.sha256_file(Path(__file__)),
            "interactive_doors.py": v10.sha256_file(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": v10.sha256_file(Path(v10.__file__)),
            "shell_finish.py": v10.sha256_file(Path(shell_finish.__file__)),
            "furnished_contacts.py": v10.sha256_file(HERE / "furnished_contacts.py"),
            "lightmap_seams.py": v10.sha256_file(HERE / "lightmap_seams.py"),
            "surface_contacts.py": v10.sha256_file(Path(surface_contacts.__file__)),
            "roof_laminate.py": v10.sha256_file(Path(roof_laminate.__file__)),
            "shell_joinery.py": v10.sha256_file(Path(joinery.__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (a.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print("WROTE", a.out / "master.glb", flush=True)


if __name__ == "__main__":
    main()
