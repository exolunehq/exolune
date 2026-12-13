"""AAA Tripo-guided architectural shell & CAD millwork generator for `patio_house`
("B — Patio central", Organisation en U autour d'un patio ouvert).

Architecture Layer (Layer 1 of 3):
  - Normalizes the 1.87M-tri Tripo H3.1 HD sculpture to match delivery-03
    (`yaw=-90 deg`, `height_m=5.0`, `-Y` front, centered XY, `Z>=0`).
  - Carves a spotless Class-A hollow monolithic white ceramic shell
    (`Tripo_Carved_Shell`) via Blender 5.2 OpenVDB SDF with open central
    circular sky oculus, sweeping asymmetric solar dome, continuous front
    racetrack-oval patio portal, U-shaped interior rooms, rear panoramic
    garden window, and smooth faired normals (`shell_finish`).
  - Fits coupled 4-sector annular photovoltaic laminates (`solar_pv_arrays` +
    `solar_pv_frames`) using immutable `roof_laminate.py`, verified across all
    5 LOD levels with zero roof breakthrough and zero seam gaps.
  - Builds CAD-precision architectural millwork matching `patio_house-clean.png`
    and `patio_house-board.png`: large-format stone central patio with recessed
    luminous circular floor ring, front stepping-stone approach & glowing
    garden bollards, buried hillside retaining skirt (`foundation_plinth`),
    warm oak interior floors scribed to the shell, curved warm oak soffit
    ceiling with recessed luminous LED cove rings, dark-teal recessed reveals,
    planar-per-bay U-shaped curtain walls with 3 walkable open sliding bays and
    fitted architectural entry door/pull/threshold, twin warm timber pilasters
    with vertical glowing LED strips, rear panoramic garden window, built-in
    oak wall paneling & backlit shelving alcoves, and 8 vertical warm cedar
    brise-soleil louvers scribed cleanly at both top and bottom to the shell.
  - Exports walkable `collision.json`, `walk_spec.json`, 0-conflict UV1 Cycles
    lightmap (`lightmap.png`), `master.blend`, `master.glb`, and `source.json`.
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
import hero_shell_tripo as v10
import interactive_doors
import roof_laminate
import shell_finish
import shell_joinery as joinery
import surface_contacts

RAW_TRIPO_DEFAULT = Path(r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/patio_house/tripo-out/patio-house-f541b281/model.glb")
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact V6 human-scale calibration (`SCALE = 1.15`, 5.0 m -> 5.75 m)
# Stage 1 carves the battle-tested V5 OpenVDB shell in its 5.0 m reference frame,
# then uniformly scales the ceramic shell by `SCALE = 1.15` before fitting 1:1 PV
# laminates, 1:1 human-scale approach steps/handle/skirt, collision, and lightmaps.
SCALE = 1.15
V5_HEIGHT_M = 5.0
V5_FLOOR_PATIO_Z = 0.280
V5_FLOOR_INT_Z = 0.300
V5_SHELL_WALL_M = 0.340
V5_SDF_VOXEL_M = 0.038
V5_OCULUS_CX = 0.30
V5_OCULUS_CY = -1.18
V5_OCULUS_R = 3.85
V5_REAR_WIN_X = 3.85
V5_REAR_WIN_Z0 = 0.35
V5_REAR_WIN_Z1 = 2.74

# Exported V6 world-frame datums (metres, local Z-up, 1:1 human scale)
HEIGHT_M = round(V5_HEIGHT_M * SCALE, 4)        # 5.750 m
FLOOR_PATIO_Z = round(V5_FLOOR_PATIO_Z * SCALE, 4)  # 0.322 m
FLOOR_INT_Z = round(V5_FLOOR_INT_Z * SCALE, 4)      # 0.345 m
SKIRT_BOTTOM_Z = -1.800                         # Fixed real-world hillside skirt depth
SHELL_WALL_M = round(V5_SHELL_WALL_M * SCALE, 4)
SDF_VOXEL_M = V5_SDF_VOXEL_M
SHELL_TRI_TARGET = 35000

# Central circular oculus (scaled 1.15x to match V6 shell)
OCULUS_CX = V5_OCULUS_CX * SCALE
OCULUS_CY = V5_OCULUS_CY * SCALE
OCULUS_R = V5_OCULUS_R * SCALE

# U-shaped glazing coordinates (scaled 1.15x)
LEFT_GLAZE_X = -4.60 * SCALE
RIGHT_GLAZE_X = 4.70 * SCALE
PATIO_FRONT_Y = -6.05 * SCALE
LOUNGE_CORNER_Y = 3.12 * SCALE
LOUNGE_APEX_Y = 3.78 * SCALE
REAR_WIN_X = V5_REAR_WIN_X * SCALE
REAR_WIN_Z0 = V5_REAR_WIN_Z0 * SCALE
REAR_WIN_Z1 = V5_REAR_WIN_Z1 * SCALE

# Human-scale front approach steps (3 curved travertine risers: 0 -> 0.155 -> 0.238 -> 0.322 m)
# Step 0 sits 15 mm proud of Exolune's PATH_LIFT=0.15m city street (~0.140 m) so the street
# never buries Step 0 and descending from Step 1 (0.238 m) stays <= 0.055 m even on sloped lots!
APPROACH_STEPS = [
    (-9.70, -8.75, 2.20, 0.155, -0.10),
    (-9.00, -8.10, 2.44, 0.238,  0.00),
    (-8.32, -7.45, 2.66, FLOOR_PATIO_Z, 0.08),
]
PRIMARY_ENTRY_XY = (0.0, -9.45)

# Shared built-in backlit bookcase specs (cx, cy, yaw_deg, width, depth, height, shelves)
# Positioned cleanly inside the curved lower ceramic belly (zero exterior poke & zero bottom-cubby clip!)
# Imported by assemble_patio_house.py so shelf-styled props stay sub-millimetre locked!
BOOKCASE_SPECS = [
    ("lounge_left",  -4.90,  6.02,  32.0, 1.96, 0.36, 2.58, 5),
    ("lounge_right",  5.00,  5.98, -32.0, 1.96, 0.36, 2.58, 5),
    ("dining_rear",  -7.98,  1.60,  76.0, 2.06, 0.36, 2.52, 5),
    ("study_main",    8.25, -0.75, -86.0, 2.38, 0.36, 2.62, 5),
    ("study_rear",    7.68,  2.46, -64.0, 1.90, 0.36, 2.56, 5),
]


# ---------------------------------------------------------------------------
# Shared GPU Exclusive File Lock (single RTX 4070 Ti across parallel workers)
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
def gpu_lock(agent: str = "patio-house", lock_path: Path = GPU_LOCK_PATH):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    while not acquired:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf8") as f:
                f.write(f"{os.getpid()} {time.time():.1f} {agent}\n")
            acquired = True
        except FileExistsError:
            stale = False
            try:
                text = lock_path.read_text(encoding="utf8").strip()
                parts = text.split()
                if parts and parts[0].isdigit():
                    if not _pid_alive(int(parts[0])):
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
            print(f"[gpu_lock] Waiting for GPU lock ({lock_path})...", flush=True)
            time.sleep(3.0)
    print(f"[gpu_lock] Acquired by {agent} (pid={os.getpid()})", flush=True)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
            print(f"[gpu_lock] Released by {agent} (pid={os.getpid()})", flush=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def bmesh_to_obj(name: str, bm) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def add_rounded_box(bm, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def make_cylinder_obj(name: str, center, rx: float, ry: float, z0: float, z1: float, segs: int = 72):
    bm = bmesh.new()
    cx, cy = center
    ring0 = [bm.verts.new((cx + rx * math.cos(math.tau * k / segs),
                           cy + ry * math.sin(math.tau * k / segs), z0)) for k in range(segs)]
    ring1 = [bm.verts.new((cx + rx * math.cos(math.tau * k / segs),
                           cy + ry * math.sin(math.tau * k / segs), z1)) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))
    bm.faces.new(list(reversed(ring0)))
    bm.faces.new(ring1)
    return bmesh_to_obj(name, bm)


def make_loft_solid(name: str, rings_xyz):
    bm = bmesh.new()
    strips = [[bm.verts.new(p) for p in ring] for ring in rings_xyz]
    for r0, r1 in zip(strips, strips[1:]):
        joinery.connect(bm, r0, r1, loop=True)
    bm.faces.new(list(reversed(strips[0])))
    bm.faces.new(strips[-1])
    return bmesh_to_obj(name, bm)


def make_annular_tube(name: str, sections_xy_z):
    """Build a closed annular/ring solid from a cyclic list of 4-corner cross-sections."""
    bm = bmesh.new()
    joinery.sweep(bm, sections_xy_z, loop=True, closed=True)
    return bmesh_to_obj(name, bm)


def fair_patio_skin(mesh):
    """Apply shell_finish isolated-tip fairing and tangent normal fitting (without shell_house porch return)."""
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
        porch_max_change_m=0.0,
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current - fitted_n, axis=1) > 0.0001).sum()),
        max_normal_change_deg=float(np.degrees(np.arccos(
            np.clip((current * fitted_n).sum(axis=1), -1.0, 1.0))).max()),
    )


def build_patio_materials(scans: Path):
    """Reuse V10 PBR material palette tuned for patio_house travertine stone & warm oak."""
    mats = v10.build_materials(scans)
    # Warm travertine/terrazzo patio paving with tactile stone micro-relief (matching patio_house-clean.png)
    mats["patio_stone"] = v10.make_pbr_material(
        "patio_stone", "stone", tint=(0.83, 0.79, 0.72), rough=0.54, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.22, tex_mix=0.42)
    # Rich honey oak for soffit ceiling & interior wall paneling (matching patio_house-clean.png)
    mats["soffit_wood"] = v10.make_pbr_material(
        "soffit_wood", "timber", tint=(0.88, 0.68, 0.44), rough=0.45, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.24, tex_mix=0.65)
    # Warm honey-amber cedar for brise-soleil louvers and slatted entry door
    mats["cedar"] = v10.make_pbr_material(
        "cedar_timber", "slatted_timber", tint=(0.88, 0.63, 0.37), rough=0.46, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78)
    # Subtle dark bronze-stone joint grout for patio large-format travertine tiles
    mats["patio_grout"] = v10.make_pbr_material(
        "patio_grout", "stone", tint=(0.48, 0.45, 0.40), rough=0.75, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.20, tex_mix=0.50)
    # Warm golden interior LED cove glow
    mats["led_warm"] = v10.make_pbr_material(
        "light_warm", "light", tint=(1.0, 0.86, 0.60), rough=0.20, metal=0.0,
        emission=(1.0, 0.68, 0.30), emission_strength=11.0)
    return mats


# ---------------------------------------------------------------------------
# Stage 1: Import Tripo H3.1 Draft -> OpenVDB Monolithic Hollow Ceramic Shell
# ---------------------------------------------------------------------------
def import_normalized_patio_tripo(path: Path):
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

    mesh = obj.data
    verts = np.empty((len(mesh.vertices), 3), dtype="f4")
    mesh.vertices.foreach_get("co", verts.ravel())
    # Exact delivery-03 normalization: yaw_degrees = -90.0, V5 reference height_m = 5.0
    # (uniformly scaled by SCALE = 1.15 -> 5.75 m after OpenVDB carving!)
    R = np.array(Matrix.Rotation(math.radians(-90.0), 4, "Z").to_3x3(), dtype="f4")
    vr = verts @ R.T
    lo, hi = vr.min(0), vr.max(0)
    scale = V5_HEIGHT_M / float(hi[2] - lo[2])
    vr -= np.array([0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]), lo[2]], dtype="f4")
    vr *= scale
    mesh.vertices.foreach_set("co", vr.ravel())
    mesh.update()
    print(f"Normalized Tripo patio_house: scale={scale:.4f}, bounds={np.round(vr.min(0), 3).tolist()}..{np.round(vr.max(0), 3).tolist()}", flush=True)
    return obj


def measure_outer_profile(tripo_bvh: BVHTree):
    """Measure the exact Tripo outer perimeter (X, Y) around the oculus center at several heights."""
    n_ang = 96
    angs = np.linspace(0.0, math.tau, n_ang, endpoint=False)
    r_mid = np.zeros(n_ang)
    r_low = np.zeros(n_ang)
    r_hi = np.zeros(n_ang)
    z_roof_mid = np.zeros(n_ang)

    for i, a in enumerate(angs):
        dx, dy = math.cos(a), math.sin(a)
        for z_test, arr in ((0.22, r_low), (1.60, r_mid), (3.15, r_hi)):
            origin = Vector((V5_OCULUS_CX + 13.0 * dx, V5_OCULUS_CY + 13.0 * dy, z_test))
            hit = tripo_bvh.ray_cast(origin, Vector((-dx, -dy, 0.0)), 12.5)[0]
            if hit is not None:
                arr[i] = math.hypot(hit.x - V5_OCULUS_CX, hit.y - V5_OCULUS_CY)
            else:
                arr[i] = 7.5
        # Sample dome height at r=5.6
        top = tripo_bvh.ray_cast(Vector((V5_OCULUS_CX + 5.6 * dx, V5_OCULUS_CY + 5.6 * dy, 6.5)), Vector((0, 0, -1)), 6.0)[0]
        z_roof_mid[i] = top.z if top is not None and top.z > 2.5 else 4.2

    # Smooth profiles periodically
    for arr in (r_low, r_mid, r_hi, z_roof_mid):
        for _ in range(4):
            arr[:] = 0.25 * np.roll(arr, -1) + 0.50 * arr + 0.25 * np.roll(arr, 1)

    return angs, r_low, r_mid, r_hi, z_roof_mid


def build_core_healers(tripo_bvh: BVHTree):
    """Build internal solid reinforcement strictly inside the Tripo outer skin so OpenVDB hollowing
    has uniform >= 0.34 m structural ceramic walls, solid floor pad, and pinhole-free dome roof."""
    angs, r_low, r_mid, r_hi, _ = measure_outer_profile(tripo_bvh)
    healers = []

    # 1. Solid floor base pad (Z=-0.18..0.28) so `sdf_offset(outer, -0.34)` puts the inner floor bed
    #    at Z = 0.16 (allowing `r_interior` at Z = 0.280 to carve a razor-flat 0.280m structural floor
    #    strictly BELOW our 0.300m oak interior flooring, while Cut_Ground trims bottom flat at Z=0.0!)
    ring_bot = []
    ring_top = []
    for a, rl in zip(angs, r_low):
        r_use = max(4.2, rl - 0.16)
        x = V5_OCULUS_CX + r_use * math.cos(a)
        y = V5_OCULUS_CY + r_use * math.sin(a)
        if y < -6.90:
            y = -6.90
        ring_bot.append(Vector((x, y, -0.18)))
        ring_top.append(Vector((x, y, V5_FLOOR_PATIO_Z)))
    healers.append(make_loft_solid("Heal_FloorPad", [ring_bot, ring_top]))

    # 2. Solid roof-dome core ring around the oculus (strictly inside Tripo's actual thick dome!)
    roof_sections = []
    for i, a in enumerate(angs):
        dx, dy = math.cos(a), math.sin(a)
        r_in = V5_OCULUS_R + 0.38
        # Find outer extent where Tripo roof is still above Z=3.20
        r_out = r_in + 1.4
        for r_test in np.arange(r_in + 0.4, 9.2, 0.20):
            x, y = V5_OCULUS_CX + r_test * dx, V5_OCULUS_CY + r_test * dy
            h = tripo_bvh.ray_cast(Vector((x, y, 6.2)), Vector((0, 0, -1)), 5.0)[0]
            if h is not None and h.z > 3.20:
                r_out = r_test - 0.18
            else:
                break
        r_out = max(r_in + 1.0, r_out)
        # Sample top height at inner, mid, outer
        def top_at(r_val):
            h = tripo_bvh.ray_cast(Vector((V5_OCULUS_CX + r_val * dx, V5_OCULUS_CY + r_val * dy, 6.2)), Vector((0, 0, -1)), 5.0)[0]
            return h.z if (h is not None and h.z > 2.8) else 4.0

        z_ti = top_at(r_in) - 0.16
        z_tm = top_at(0.5 * (r_in + r_out)) - 0.14
        z_to = top_at(r_out) - 0.16
        # Keep roof core strictly thin and high inside Tripo's dome (especially across the front canopy
        # brow!) so ZERO bulge ever droops into the front oculus soffit!
        z_bi = max(3.32, z_ti - 0.44)
        z_bm = max(3.25, z_tm - 0.46)
        z_bo = max(3.12, z_to - 0.42)
        pi_t = Vector((V5_OCULUS_CX + r_in * dx, V5_OCULUS_CY + r_in * dy, z_ti))
        pm_t = Vector((V5_OCULUS_CX + 0.5 * (r_in + r_out) * dx, V5_OCULUS_CY + 0.5 * (r_in + r_out) * dy, z_tm))
        po_t = Vector((V5_OCULUS_CX + r_out * dx, V5_OCULUS_CY + r_out * dy, z_to))
        po_b = Vector((V5_OCULUS_CX + r_out * dx, V5_OCULUS_CY + r_out * dy, z_bo))
        pm_b = Vector((V5_OCULUS_CX + 0.5 * (r_in + r_out) * dx, V5_OCULUS_CY + 0.5 * (r_in + r_out) * dy, z_bm))
        pi_b = Vector((V5_OCULUS_CX + r_in * dx, V5_OCULUS_CY + r_in * dy, z_bi))
        roof_sections.append([pi_t, pm_t, po_t, po_b, pm_b, pi_b])
    healers.append(make_annular_tube("Heal_RoofCore", roof_sections))

    # 3. Solid U-wing interior volume fill (left dining + back curved lounge + right study)
    #    Fills ALL Tripo interior hollows/blobby furniture solid strictly inside Tripo's outer skin
    #    and seamlessly up into Heal_RoofCore (following the dome at out/mid/in radii!) so ZERO
    #    internal air-pocket stalactite forms over dining or study when `sdf_offset(outer, -0.34)` runs!
    wall_angs = np.linspace(math.radians(-38.0), math.radians(218.0), 84)
    wall_sections = []
    for idx_a, a in enumerate(wall_angs):
        dx, dy = math.cos(a), math.sin(a)
        # Smoothly tuck outer radius slightly inward at the two front ends so it stays strictly inside Tripo skin!
        end_dist = min(idx_a, len(wall_angs) - 1 - idx_a)
        t_end = min(1.0, end_dist / 8.0)
        end_w = 1.0 - t_end * t_end * (3.0 - 2.0 * t_end)
        end_inset = 0.24 * end_w
        pts_out = []
        for z_s in (0.14, 0.55, 1.60, 2.80):
            h = tripo_bvh.ray_cast(Vector((V5_OCULUS_CX + 13.0 * dx, V5_OCULUS_CY + 13.0 * dy, z_s)), Vector((-dx, -dy, 0.0)), 12.0)[0]
            r_o = math.hypot(h.x - V5_OCULUS_CX, h.y - V5_OCULUS_CY) if h is not None else 7.6
            pts_out.append(max(5.0, r_o - end_inset))
        # Clamp bottom flare strictly <= lower cheek so it NEVER protrudes below z=0.45!
        pts_out[0] = min(pts_out[0], pts_out[1] - 0.06)
        r_inner_fill = V5_OCULUS_R + 0.45
        top_margin = 0.16 + 0.10 * end_w

        def dome_under(r_val):
            ht = tripo_bvh.ray_cast(Vector((V5_OCULUS_CX + r_val * dx, V5_OCULUS_CY + r_val * dy, 6.2)), Vector((0.0, 0.0, -1.0)), 5.0)[0]
            return (ht.z - top_margin) if (ht is not None and ht.z > 2.5) else 3.40

        r_top_out = pts_out[3] - 0.14
        r_top_mid = 0.5 * (r_top_out + r_inner_fill)
        z_hi_out = dome_under(pts_out[3] - 0.35)
        z_hi_mid = max(z_hi_out, dome_under(r_top_mid))
        z_hi_in = max(z_hi_out, dome_under(r_inner_fill))
        sec = [
            Vector((V5_OCULUS_CX + (pts_out[0] - 0.14) * dx, V5_OCULUS_CY + (pts_out[0] - 0.14) * dy, -0.10)),
            Vector((V5_OCULUS_CX + (pts_out[1] - 0.10) * dx, V5_OCULUS_CY + (pts_out[1] - 0.10) * dy,  0.55)),
            Vector((V5_OCULUS_CX + (pts_out[2] - 0.10) * dx, V5_OCULUS_CY + (pts_out[2] - 0.10) * dy,  1.60)),
            Vector((V5_OCULUS_CX + r_top_out * dx,           V5_OCULUS_CY + r_top_out * dy,           z_hi_out)),
            Vector((V5_OCULUS_CX + r_top_mid * dx,           V5_OCULUS_CY + r_top_mid * dy,           z_hi_mid)),
            Vector((V5_OCULUS_CX + r_inner_fill * dx,        V5_OCULUS_CY + r_inner_fill * dy,        z_hi_in)),
            Vector((V5_OCULUS_CX + r_inner_fill * dx,        V5_OCULUS_CY + r_inner_fill * dy,        1.60)),
            Vector((V5_OCULUS_CX + r_inner_fill * dx,        V5_OCULUS_CY + r_inner_fill * dy,       -0.10)),
        ]
        wall_sections.append(sec)
    bm_w = bmesh.new()
    joinery.sweep(bm_w, wall_sections, loop=False, closed=True, cap=True)
    healers.append(bmesh_to_obj("Heal_WallBacking", bm_w))

    return healers


def build_front_portal_cutter(tripo_bvh: BVHTree):
    """Single C2-smooth racetrack-oval cutter for the sweeping open front facade & central patio.
    Eliminates piecewise cheek kinks (no right-side ceramic tooth/hook!) and extends smoothly past
    the curved lounge glazing (`Y = +4.8`) while staying >= 0.44 m below Tripo's actual roof dome."""
    def portal_loop(rx_l, rx_r, z_top_l, z_top_r, z_top_c, y_val):
        n_pts = 72
        xs, zs = [], []
        for k in range(n_pts):
            # Parameterize continuously around the full oval (0 = right mid, pi/2 = top, pi = left mid, 3pi/2 = bottom)
            a = math.tau * k / n_pts
            ca, sa = math.cos(a), math.sin(a)
            rx = rx_r if ca >= 0.0 else rx_l
            # Smooth wide stadium super-ellipse horizontally
            x = rx * (abs(ca) ** 0.56) * (1.0 if ca >= 0.0 else -1.0)
            # Smooth sweeping dome height across X (rises gently from left wing to front-right dome crest)
            t_x = (x + rx_l) / max(1.0, rx_l + rx_r)  # 0 at far left -> 1 at far right
            z_span = z_top_l * (1.0 - t_x) + z_top_r * t_x + (z_top_c - 0.5 * (z_top_l + z_top_r)) * (4.0 * t_x * (1.0 - t_x))
            zc = 0.5 * (V5_FLOOR_PATIO_Z + z_span)
            rz = 0.5 * (z_span - V5_FLOOR_PATIO_Z)
            if sa >= 0.0:
                # Upper arch: full C2 super-ellipse dome arch, ZERO kink at shoulder!
                z = zc + rz * (abs(sa) ** 0.72)
            else:
                # Lower cheek curves gracefully down into flat patio floor across |x| < 5.2
                z_raw = zc - rz * (abs(sa) ** 0.58)
                flat_w = max(0.0, min(1.0, (abs(x) - 5.1) / 2.2))
                z = V5_FLOOR_PATIO_Z + (z_raw - V5_FLOOR_PATIO_Z) * (flat_w * flat_w * (3.0 - 2.0 * flat_w))
            xs.append(x)
            zs.append(max(V5_FLOOR_PATIO_Z, z))

        xs = np.array(xs, dtype=float)
        zs = np.array(zs, dtype=float)
        # Clamp every upper vertex >= 0.44 m below Tripo's actual outer roof surface at (x, y_probe)
        y_probe = max(-7.3, min(4.2, y_val))
        for idx in range(n_pts):
            if zs[idx] > V5_FLOOR_PATIO_Z + 0.45:
                top_hit = tripo_bvh.ray_cast(Vector((xs[idx], y_probe, 6.2)), Vector((0.0, 0.0, -1.0)), 6.0)[0]
                if top_hit is not None and top_hit.z > 2.0:
                    zs[idx] = min(zs[idx], max(V5_FLOOR_PATIO_Z + 0.35, top_hit.z - 0.45))

        # 5 periodic fairing passes guarantee C2 smooth lip with zero notches or hooks!
        for _ in range(5):
            zs_new = 0.25 * np.roll(zs, -1) + 0.50 * zs + 0.25 * np.roll(zs, 1)
            zs = np.where(zs > V5_FLOOR_PATIO_Z + 0.05, np.maximum(V5_FLOOR_PATIO_Z, zs_new), V5_FLOOR_PATIO_Z)

        return [Vector((float(xs[i]), float(y_val), float(zs[i]))) for i in range(n_pts)]

    # Taper rx slightly INWARD behind the curved outer cheeks (y >= -5.0) so Cut_FrontPortal
    # never carves a recessed side-cheek pocket; Room_U_Interior opens the full wings via safe_inner!
    stations = [
        (-9.8, 7.25, 7.40, 2.72, 3.22, 3.60),
        (-7.0, 7.28, 7.42, 2.78, 3.28, 3.62),
        (-5.0, 7.22, 7.34, 2.86, 3.34, 3.62),
        (-1.5, 7.12, 7.20, 2.94, 3.34, 3.58),
        (+2.2, 6.85, 6.85, 2.92, 3.28, 3.48),
        (+4.8, 6.00, 6.00, 2.88, 3.16, 3.36),
    ]
    rings = [portal_loop(rl, rr, zl, zr, zc, yv) for (yv, rl, rr, zl, zr, zc) in stations]
    return make_loft_solid("Cut_FrontPortal", rings)


def build_soffit_smooth_cutter(tripo_bvh: BVHTree):
    """Smooth annular dome-underside trimmer ensuring ZERO drooping white ceramic lumps hang
    into the curved patio/lounge/dining soffit (guaranteed >= 0.42 m ceramic roof thickness!)."""
    n_ang = 72
    angs = np.linspace(0.0, math.tau, n_ang, endpoint=False)
    sections = []
    for a in angs:
        dx, dy = math.cos(a), math.sin(a)
        r0 = V5_OCULUS_R - 0.12
        r1 = 7.40
        # Find where Tripo roof is still above Z=3.35
        for r_t in np.arange(V5_OCULUS_R + 0.6, 8.2, 0.20):
            h = tripo_bvh.ray_cast(Vector((V5_OCULUS_CX + r_t * dx, V5_OCULUS_CY + r_t * dy, 6.2)), Vector((0, 0, -1)), 5.0)[0]
            if h is not None and h.z > 3.25:
                r1 = r_t - 0.25
            else:
                break
        r1 = max(r0 + 1.2, r1)
        def safe_soffit_z(rv):
            h = tripo_bvh.ray_cast(Vector((V5_OCULUS_CX + rv * dx, V5_OCULUS_CY + rv * dy, 6.2)), Vector((0, 0, -1)), 5.0)[0]
            return max(2.65, (h.z - 0.44)) if (h is not None and h.z > 2.8) else 3.15
        rm = 0.5 * (r0 + r1)
        z0, zm, z1 = safe_soffit_z(r0), safe_soffit_z(rm), safe_soffit_z(r1)
        sections.append([
            Vector((V5_OCULUS_CX + r0 * dx, V5_OCULUS_CY + r0 * dy, 2.10)),
            Vector((V5_OCULUS_CX + r1 * dx, V5_OCULUS_CY + r1 * dy, 2.10)),
            Vector((V5_OCULUS_CX + r1 * dx, V5_OCULUS_CY + r1 * dy, z1)),
            Vector((V5_OCULUS_CX + rm * dx, V5_OCULUS_CY + rm * dy, zm)),
            Vector((V5_OCULUS_CX + r0 * dx, V5_OCULUS_CY + r0 * dy, z0)),
        ])
    # Smooth ceiling vertices periodically around the 360-deg ring
    arr = np.array([[[p.x, p.y, p.z] for p in s] for s in sections], dtype=float)
    for _ in range(5):
        arr[:, 2:5, 2] = 0.25 * np.roll(arr[:, 2:5, 2], -1, axis=0) + 0.50 * arr[:, 2:5, 2] + 0.25 * np.roll(arr[:, 2:5, 2], 1, axis=0)
    smooth_secs = [[Vector(arr[i, j]) for j in range(5)] for i in range(n_ang)]
    return make_annular_tube("Cut_SoffitSmooth", smooth_secs)


def build_interior_room_cutter():
    """U-shaped interior living volume (left dining wing, curved back lounge, right study wing).
    Will be INTERSECTed with `safe_inner = sdf_offset(outer, -SHELL_WALL_M)` so it NEVER pierces the shell!"""
    # Build a generous U-shaped volume from Z = FLOOR_INT_Z up to Z = 4.65 covering:
    # - Left dining wing (X=-8.6..-4.2, Y=-5.8..+6.0)
    # - Back curved lounge (X=-7.5..+7.5, Y=+2.5..+8.2)
    # - Right study wing (X=+4.2..+8.6, Y=-5.8..+6.0)
    # - Plus the patio zone (X=-5.0..+5.0, Y=-7.2..+3.5) above Z=FLOOR_PATIO_Z
    # Since it is intersected with safe_inner, the outer shell wall & dome roof stay >= 0.34m thick everywhere!
    # Keep front outer corners cleanly tucked behind the curved outer cheeks so zero side-cheek
    # peephole or thin septum ever forms between Cut_FrontPortal and Room_U_Interior!
    ring_xy = [
        (-8.05, -4.35), (-4.5, -6.5), (4.6, -6.5), (8.05, -4.35),
        (8.8, -1.0), (8.3, 3.2), (6.6, 6.0), (3.6, 7.8),
        (0.0, 8.3), (-3.6, 7.8), (-6.6, 6.0), (-8.3, 3.2), (-8.8, -1.0),
    ]
    # Start interior cut at V5_FLOOR_PATIO_Z (0.280) so raw shell floor sits cleanly 20mm BELOW interior_oak_floor!
    r0 = [Vector((x, y, V5_FLOOR_PATIO_Z)) for x, y in ring_xy]
    r1 = [Vector((x, y, 4.65)) for x, y in ring_xy]
    return make_loft_solid("Room_U_Interior", [r0, r1])


def build_rear_window_cutter():
    """Sleek rounded-corner panoramic garden opening on the rear curved lounge wall."""
    # In (X, Z) extruded along +Y from Y=5.0 to Y=9.5
    rx = V5_REAR_WIN_X
    zc = 0.5 * (V5_REAR_WIN_Z0 + V5_REAR_WIN_Z1)
    rz = 0.5 * (V5_REAR_WIN_Z1 - V5_REAR_WIN_Z0)
    n = 48
    loop = []
    for k in range(n):
        a = math.tau * k / n
        ca, sa = math.cos(a), math.sin(a)
        # Soft architectural rounded rectangle (super-ellipse p=0.32 -> clean rounded corners!)
        x = rx * (abs(ca) ** 0.32) * (1.0 if ca >= 0 else -1.0)
        z = zc + rz * (abs(sa) ** 0.32) * (1.0 if sa >= 0 else -1.0)
        loop.append((x, z))
    r0 = [Vector((x, 5.2, z)) for x, z in loop]
    r1 = [Vector((x, 9.5, z)) for x, z in loop]
    return make_loft_solid("Cut_RearWindow", [r0, r1])


def build_tripo_hollow_shell(tripo_path: Path, mats):
    """Carve the exact Tripo H3.1 sculpture into a spotless hollow ceramic patio shell."""
    tripo = import_normalized_patio_tripo(tripo_path)
    centers, normals, rgb = v10.sample_tripo_face_colors(tripo)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    is_blue = (b > r + 0.10) & (b > g + 0.03) & (normals[:, 2] > 0.28) & (centers[:, 2] > 2.60)

    features = {
        "pv_all": centers[is_blue],
    }
    print(f"  Feature [pv_all]: {len(features['pv_all'])} pts, lo={np.round(features['pv_all'].min(0), 2).tolist()} hi={np.round(features['pv_all'].max(0), 2).tolist()}", flush=True)

    tripo_bvh = BVHTree.FromObject(tripo, bpy.context.evaluated_depsgraph_get())
    healers = build_core_healers(tripo_bvh)
    c_portal = build_front_portal_cutter(tripo_bvh)
    c_soffit = build_soffit_smooth_cutter(tripo_bvh)
    r_interior = build_interior_room_cutter()
    c_oculus = make_cylinder_obj("Cut_Oculus", (V5_OCULUS_CX, V5_OCULUS_CY), V5_OCULUS_R, V5_OCULUS_R, 1.5, 6.2, segs=72)
    c_rear_win = build_rear_window_cutter()
    c_ground = v10.make_box_cutter("Cut_Ground", (-12.0, -11.0, -2.5), (12.0, 11.0, 0.015))
    # Recess the cast white shell patio sub-deck 45mm BELOW V5_FLOOR_PATIO_Z so patio_stone_floor
    # sits crisply proud with ZERO coplanar white triangles poking through the stone paving!
    c_patio_sweep = v10.make_box_cutter("Cut_PatioFlat", (-5.05, -9.8, V5_FLOOR_PATIO_Z - 0.045), (5.15, 3.8, 2.65))

    host_mesh = bpy.data.meshes.new("_Host")
    host = bpy.data.objects.new("_Host", host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new("SDFShell", "NODES")
    ng = bpy.data.node_groups.new("PatioSafeSDF", "GeometryNodeTree")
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
        if op in ("UNION", "INTERSECT"):
            ng.links.new(g1, n.inputs[1])
            for g in (g2_list if isinstance(g2_list, list) else [g2_list]):
                ng.links.new(g, n.inputs[1])
        else:
            ng.links.new(g1, n.inputs[0])
            for g in (g2_list if isinstance(g2_list, list) else [g2_list]):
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

    # 1. Union Tripo outer sculpture with internal reinforcement cores, then smooth micro-noise
    outer = sdf_bool("UNION", obj_to_sdf(tripo), [obj_to_sdf(h) for h in healers])
    outer = sdf_mean_curv(outer, 4)

    # 2. Safe inner cavity guaranteed >= V5_SHELL_WALL_M inside the actual Tripo outer skin & dome roof
    safe_inner = sdf_offset(outer, -V5_SHELL_WALL_M)
    room_void = sdf_bool("INTERSECT", safe_inner, obj_to_sdf(r_interior))
    soffit_void = sdf_bool("INTERSECT", safe_inner, obj_to_sdf(c_soffit))

    # 3. Carve rooms + smooth dome soffit + C2 front portal + oculus + rear window
    hollow = sdf_bool("DIFFERENCE", outer, [room_void, soffit_void, obj_to_sdf(c_portal), obj_to_sdf(c_patio_sweep)])
    result = sdf_bool("DIFFERENCE", hollow, [obj_to_sdf(c_oculus), obj_to_sdf(c_rear_win), obj_to_sdf(c_ground)])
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

    for o in [host, tripo, *healers, c_portal, c_soffit, r_interior, c_oculus, c_rear_win, c_ground, c_patio_sweep]:
        bpy.data.objects.remove(o, do_unlink=True)

    # Keep only the single largest connected component (zero floating SDF fragments)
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
        bmesh.ops.delete(bm, geom=[v for c in comps[1:] for v in c], context="VERTS")
        bm.to_mesh(shell_obj.data)
    bm.free()

    # Decimate cleanly to budget
    shell_obj.data.calc_loop_triangles()
    cur = len(shell_obj.data.loop_triangles)
    print(f"OpenVDB raw shell: {cur} tris (target={SHELL_TRI_TARGET})", flush=True)
    if cur > SHELL_TRI_TARGET:
        bpy.ops.object.select_all(action="DESELECT")
        shell_obj.select_set(True)
        bpy.context.view_layer.objects.active = shell_obj
        dec = shell_obj.modifiers.new("Dec", "DECIMATE")
        dec.ratio = SHELL_TRI_TARGET / cur
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    # Clamp bottom cleanly at Z=0.0, then apply uniform V6 human-scale calibration (SCALE = 1.15 -> 5.75 m)!
    verts = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", verts.ravel())
    verts[:, 2] = np.maximum(verts[:, 2], 0.0)
    verts *= SCALE
    shell_obj.data.vertices.foreach_set("co", verts.ravel())
    shell_obj.data.update()
    features["pv_all"] = features["pv_all"] * SCALE
    print(f"Scaled Tripo patio shell by {SCALE:.2f}x -> bounds={np.round(verts.min(0), 3).tolist()}..{np.round(verts.max(0), 3).tolist()}", flush=True)

    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats["shell"])
    v10.box_project_uv(shell_obj, scale=0.35)
    for p in shell_obj.data.polygons:
        p.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = fair_patio_skin(shell_obj.data)
    print("Skin fairing:", finish, flush=True)
    features["finish"] = finish
    shell_obj.data.calc_loop_triangles()
    print(f"Class-A Tripo patio shell: {len(shell_obj.data.loop_triangles)} tris", flush=True)
    return shell_obj, features


# ---------------------------------------------------------------------------
# Stage 2: Coupled 4-Sector Annular PV Laminate (100% immutable roof_laminate!)
# ---------------------------------------------------------------------------
def build_annular_pv_laminate(shell_obj, features, mats):
    """Fit 4 non-overlapping star-shaped curved solar fields around the central oculus.
    Every field is built via immutable `roof_laminate.construct` and refits cleanly on all 5 LODs."""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    pv_pts = features["pv_all"]
    rel_pv = pv_pts[:, :2] - np.array([OCULUS_CX, OCULUS_CY])
    pv_ang = np.arctan2(rel_pv[:, 1], rel_pv[:, 0])
    pv_rad = np.linalg.norm(rel_pv, axis=1)

    # 4 architectural curved solar roof cassettes separated by crisp 6-deg white ceramic expansion ribs
    # Front cassette spans symmetrically across the entire hero front elevation (-127..-53 deg)!
    sectors = [
        ("pv_front", -124.0, -56.0, 56, 9),
        ("pv_right",  -48.0,  38.0, 64, 10),
        ("pv_back",    46.0, 134.0, 64, 10),
        ("pv_left",   142.0, 228.0, 64, 10),
    ]

    S = SCALE
    z_band = (round(2.75 * S, 3), round(5.25 * S, 3))
    specs = []
    parts = [bmesh.new(), bmesh.new()]

    for name, a0_deg, a1_deg, n_perim, rings in sectors:
        n_arc = 22
        angs_rad = np.linspace(math.radians(a0_deg), math.radians(a1_deg), n_arc)
        r_in_arr = np.zeros(n_arc)
        r_out_arr = np.zeros(n_arc)

        for i, a in enumerate(angs_rad):
            dx, dy = math.cos(a), math.sin(a)
            # Find longest contiguous safe radial band on the actual scaled Tripo_Carved_Shell
            # Keep strictly on the gentle upper dome (normal.z > 0.55) so bezel & flashing never hit steep shoulders!
            rs_scan = np.arange(OCULUS_R, 9.2 * S, 0.05 * S)
            best_run = None
            cur_start = None
            for r_t in rs_scan:
                x, y = OCULUS_CX + r_t * dx, OCULUS_CY + r_t * dy
                p, normal, _, _ = tree.ray_cast((x, y, 8.0 * S), (0.0, 0.0, -1.0))
                ok = (p is not None and z_band[0] < p.z < z_band[1] and normal.z > 0.55)
                if ok:
                    if cur_start is None:
                        cur_start = r_t
                    if best_run is None or (r_t - cur_start) > (best_run[1] - best_run[0]):
                        best_run = (cur_start, r_t)
                else:
                    cur_start = None
            if best_run is None or (best_run[1] - best_run[0]) < 0.90 * S:
                raise ValueError(f"Insufficient solid solar roof band at {name} angle {math.degrees(a):.1f}: best={best_run}")
            r_safe_lo, r_safe_hi = best_run

            # Also bound outer radius by Tripo's blue solar paint mask
            da = np.abs((pv_ang - a + math.pi) % math.tau - math.pi)
            m = da < math.radians(4.0)
            r_pv_hi = float(np.percentile(pv_rad[m], 96.5)) if np.count_nonzero(m) > 20 else r_safe_hi

            # Generous crisp white ceramic border around oculus (+0.34*S) and outer rolled rim (-0.34*S)
            r_in_arr[i] = r_safe_lo + 0.34 * S
            r_out_arr[i] = min(r_safe_hi - 0.34 * S, r_pv_hi - 0.26 * S)
            if r_out_arr[i] - r_in_arr[i] < 0.70 * S:
                mid_r = 0.5 * (r_safe_lo + r_safe_hi)
                r_in_arr[i] = min(r_in_arr[i], mid_r - 0.35 * S)
                r_out_arr[i] = max(r_out_arr[i], mid_r + 0.35 * S)

        print(f"  Sector {name}: r_in=[{r_in_arr.min():.2f},{r_in_arr.max():.2f}] r_out=[{r_out_arr.min():.2f},{r_out_arr.max():.2f}]", flush=True)

        # Smooth radial bounds gently
        for arr in (r_in_arr, r_out_arr):
            for _ in range(4):
                arr[1:-1] = 0.25 * arr[:-2] + 0.50 * arr[1:-1] + 0.25 * arr[2:]

        # Add 6 smooth radial points along each end cap so outline is gently rounded with zero sharp miter spikes!
        ctrl = []
        # Outer arc (a0 -> a1, trimmed slightly at corners for smooth rounded end caps)
        for i in range(n_arc):
            a = angs_rad[i]
            r_v = r_out_arr[i]
            if i == 0 or i == n_arc - 1:
                r_v -= 0.28 * S
            elif i == 1 or i == n_arc - 2:
                r_v -= 0.08 * S
            ctrl.append([OCULUS_CX + r_v * math.cos(a), OCULUS_CY + r_v * math.sin(a)])
        # Rounded end cap at a1 (5 intermediate points stepping from outer to inner)
        for f in (0.20, 0.40, 0.50, 0.60, 0.80):
            r_v = (1.0 - f) * (r_out_arr[-1] - 0.28 * S) + f * (r_in_arr[-1] + 0.28 * S)
            a_bulge = angs_rad[-1] + math.radians(1.6) * math.sin(math.pi * f)
            ctrl.append([OCULUS_CX + r_v * math.cos(a_bulge), OCULUS_CY + r_v * math.sin(a_bulge)])
        # Inner arc (a1 -> a0, returning CCW)
        for i in range(n_arc - 1, -1, -1):
            a = angs_rad[i]
            r_v = r_in_arr[i]
            if i == 0 or i == n_arc - 1:
                r_v += 0.28 * S
            elif i == 1 or i == n_arc - 2:
                r_v += 0.08 * S
            ctrl.append([OCULUS_CX + r_v * math.cos(a), OCULUS_CY + r_v * math.sin(a)])
        # Rounded end cap at a0 (5 intermediate points stepping from inner to outer)
        for f in (0.20, 0.40, 0.50, 0.60, 0.80):
            r_v = (1.0 - f) * (r_in_arr[0] + 0.28 * S) + f * (r_out_arr[0] - 0.28 * S)
            a_bulge = angs_rad[0] - math.radians(1.6) * math.sin(math.pi * f)
            ctrl.append([OCULUS_CX + r_v * math.cos(a_bulge), OCULUS_CY + r_v * math.sin(a_bulge)])

        ctrl_arr = np.asarray(ctrl, dtype=float)
        diffs = np.roll(ctrl_arr, -1, axis=0) - ctrl_arr
        s_cum = np.r_[0.0, np.cumsum(np.linalg.norm(diffs, axis=1))]
        s_tgt = np.linspace(0.0, s_cum[-1], n_perim, endpoint=False)
        resampled = np.column_stack([np.interp(s_tgt, s_cum, np.r_[ctrl_arr[:, k], ctrl_arr[0, k]]) for k in range(2)])
        outline = roof_laminate.fair_outline(resampled)
        area2 = float(np.sum(outline[:, 0] * np.roll(outline[:, 1], -1) - np.roll(outline[:, 0], -1) * outline[:, 1]))
        if area2 < 0:
            outline = outline[::-1]

        a_mid = 0.5 * (angs_rad[0] + angs_rad[-1])
        r_c = float(0.45 * np.median(r_in_arr) + 0.55 * np.median(r_out_arr))
        origin = np.array([OCULUS_CX + r_c * math.cos(a_mid), OCULUS_CY + r_c * math.sin(a_mid)], dtype=float)
        u_dir = np.array([-math.sin(a_mid), math.cos(a_mid)], dtype=float)

        field = dict(
            origin=origin.tolist(),
            u=u_dir.tolist(),
            outline=outline.tolist(),
            rings=rings,
            height=list(z_band),
            points=int(len(pv_pts) // 4),
        )
        try:
            panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        except ValueError as err:
            # Diagnose exact outlier vertex in roof_laminate.envelope!
            xy_d, g_d, r_d, n_d, off_d = roof_laminate.plan(field, 0)
            h_d, nz_d = roof_laminate.fit_height(tree, xy_d, field["height"])
            z_d = h_d + 0.043 / np.maximum(0.60, nz_d) + off_d
            adj_d, min_d, _ = roof_laminate.envelope(roof, np.column_stack((xy_d, z_d)), np.vstack((g_d, r_d[:-2 * n_d])), 0.013)
            wk = int(np.argmax(adj_d))
            print(f"DEBUG {name} worst vert {wk}/{len(xy_d)} (is_rim={wk >= int(g_d.max())+1}): xy={np.round(xy_d[wk],3).tolist()} h={h_d[wk]:.3f} nz={nz_d[wk]:.3f} adj={adj_d[wk]:.4f} min_d={min_d:.4f}", flush=True)
            raise err
        field["contact"] = report
        print(f"ROOF {name}: {report}", flush=True)
        # Also dry-run LOD1..LOD4 right now on the LOD0 surface to guarantee star-shaped geometry & miter cleanliness!
        for lvl in (1, 2, 3, 4):
            _, _, _, rep_l = roof_laminate.construct(field, lvl, tree, roof)
            if rep_l["clearance_guaranteed_m"] < 0.013:
                raise ValueError(f"Low PV clearance on {name} LOD{lvl}: {rep_l}")

        specs.append(field)
        axes = np.column_stack((u_dir, [-u_dir[1], u_dir[0]]))
        uv = ((panel[:, :2] - origin) @ axes) / (8.0 * 0.166)
        for mesh_bm, tris in zip(parts, (glass, rim)):
            layer = mesh_bm.loops.layers.uv.get("UVMap") or mesh_bm.loops.layers.uv.new("UVMap")
            vmap = {k: mesh_bm.verts.new(panel[k]) for k in np.unique(tris)}
            for tri in tris:
                f = mesh_bm.faces.new(tuple(vmap[k] for k in tri))
                for loop, k in zip(f.loops, tri):
                    loop[layer].uv = uv[k]

    cells = v10.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = v10.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects roof")
    return [cells, edging], dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)


# ---------------------------------------------------------------------------
# Stage 3: Precision CAD Millwork (Patio, Soffit, Curtain Walls, Louvers, Interior)
# ---------------------------------------------------------------------------
def ray_shell_z(bvh: BVHTree, x: float, y: float, z_start: float, direction: float, max_dist: float = 4.5):
    hit = bvh.ray_cast(Vector((x, y, z_start)), Vector((0.0, 0.0, direction)), max_dist)[0]
    return hit.z if hit is not None else None


def slice_shell_interior_loop(shell_obj, z_cut: float, probe_xy):
    """Recover exact interior room contour at height z_cut from Tripo_Carved_Shell."""
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    cut = bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces],
                                 plane_co=(0.0, 0.0, z_cut), plane_no=Z_AXIS, dist=1e-6)
    edges = {e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)}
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
        if closed and len(ring) > 6:
            loops.append(ring)
    bm.free()
    return loops


def build_patio_floors_and_approach(shell_obj, mats):
    """Build central stone patio slab + luminous floor ring, warm oak U-interior floors,
    front travertine approach steps + glowing garden bollards, and buried hillside retaining skirt."""
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    objs = []

    S = SCALE
    # 1. Central stone/terrazzo patio slab (Z = FLOOR_PATIO_Z = 0.322) with real-world 1.2 m tile seams!
    #    Single C2-smooth continuous elliptical front terrace edge covering the recessed shell apron
    #    cleanly from dining corner (-4.68*S) across the entry steps (0.0) to study corner (+4.78*S) — ZERO notches!
    patio_xy = []
    for x in np.linspace(-4.68 * S, 4.78 * S, 37):
        y_front = (-6.84 + 0.033 * ((x / S) ** 2)) * S
        patio_xy.append((float(x), float(y_front)))
    patio_xy.append((RIGHT_GLAZE_X + 0.06, LOUNGE_CORNER_Y + 0.06))
    for t in np.linspace(1.0, 0.0, 17):
        x = LEFT_GLAZE_X + t * (RIGHT_GLAZE_X - LEFT_GLAZE_X)
        u = (x - 0.05 * S) / (4.65 * S)
        y = LOUNGE_APEX_Y - (LOUNGE_APEX_Y - LOUNGE_CORNER_Y) * (u * u)
        patio_xy.append((float(x), float(y + 0.06)))
    patio_xy.append((LEFT_GLAZE_X - 0.06, LOUNGE_CORNER_Y + 0.06))

    bm_patio = bmesh.new()
    joinery.top_slab(bm_patio, [Vector((x, y, 0.0)) for x, y in patio_xy], FLOOR_PATIO_Z, FLOOR_PATIO_Z - 0.14 * S, bevel=0.012)
    bmesh.ops.recalc_face_normals(bm_patio, faces=bm_patio.faces)
    objs.append(v10.link_mesh("patio_stone_floor", bm_patio, mats["patio_stone"], smooth=False, uv_scale=0.35))

    # Subtle large-format 1.2 m real-world architectural stone slab joint inlays across the central patio!
    bm_grout = bmesh.new()
    z_g = FLOOR_PATIO_Z + 0.0012
    for gx in np.arange(-4.8, 4.81, 1.2):
        u = (gx - 0.05 * S) / (4.65 * S)
        y_b = LOUNGE_APEX_Y - (LOUNGE_APEX_Y - LOUNGE_CORNER_Y) * (u * u) - 0.08
        y_f = (-6.78 + 0.033 * ((gx / S) ** 2)) * S
        v10.add_beam(bm_grout, Vector((gx, y_f, z_g)), Vector((gx, y_b, z_g)), 0.007, 0.0012)
    for gy in np.arange(-6.0, 3.61, 1.2):
        v10.add_beam(bm_grout, Vector((LEFT_GLAZE_X + 0.08, gy, z_g)), Vector((RIGHT_GLAZE_X - 0.08, gy, z_g)), 0.007, 0.0012)
    bmesh.ops.recalc_face_normals(bm_grout, faces=bm_grout.faces)
    objs.append(v10.link_mesh("patio_tile_joints", bm_grout, mats["patio_grout"], smooth=False, uv_scale=1.0))

    # 2. Signature Recessed Luminous Circular Floor Ring in Central Patio (matches patio_house-clean.png!)
    bm_ring_led = bmesh.new()
    bm_ring_fr = bmesh.new()
    ring_r = OCULUS_R - 0.15 * S
    n_seg = 72
    for r0, r1, bm_t, z_h in [
        (ring_r - 0.048, ring_r - 0.024, bm_ring_fr, FLOOR_PATIO_Z + 0.0024),
        (ring_r + 0.024, ring_r + 0.048, bm_ring_fr, FLOOR_PATIO_Z + 0.0024),
        (ring_r - 0.024, ring_r + 0.024, bm_ring_led, FLOOR_PATIO_Z + 0.0032),
    ]:
        ri = [bm_t.verts.new((OCULUS_CX + r0 * math.cos(math.tau * k / n_seg),
                              OCULUS_CY + r0 * math.sin(math.tau * k / n_seg), z_h)) for k in range(n_seg)]
        ro = [bm_t.verts.new((OCULUS_CX + r1 * math.cos(math.tau * k / n_seg),
                              OCULUS_CY + r1 * math.sin(math.tau * k / n_seg), z_h)) for k in range(n_seg)]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm_t.faces.new((ri[k], ro[k], ro[kn], ri[kn]))
    for bm_t in (bm_ring_led, bm_ring_fr):
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
    objs.append(v10.link_mesh("patio_floor_led_ring", bm_ring_led, mats["led_warm"], smooth=False, uv_scale=1.0))
    objs.append(v10.link_mesh("patio_floor_ring_bezel", bm_ring_fr, mats["frame"], smooth=False, uv_scale=1.0))

    # 3. Warm Oak Interior Floors (U-shaped: left dining + back curved lounge + right study, Z = FLOOR_INT_Z = 0.345)
    # CRITICAL: Ray-cast strictly at scaled FLOOR HEIGHT so oak floor stays 100% INSIDE the
    # rounded lower ceramic belly while extending cleanly up to both curved front glazing sills!
    bm_oak = bmesh.new()
    outer_u = []
    for deg in np.linspace(216.0, -36.0, 84):
        a = math.radians(deg)
        dx, dy = math.cos(a), math.sin(a)
        r_candidates = []
        for z_chk in (0.20 * S, 0.28 * S, 0.36 * S):
            h_out = bvh.ray_cast(Vector((OCULUS_CX + 12.5 * S * dx, OCULUS_CY + 12.5 * S * dy, z_chk)), Vector((-dx, -dy, 0.0)), 12.5 * S)[0]
            if h_out is not None:
                r_candidates.append(math.hypot(h_out.x - OCULUS_CX, h_out.y - OCULUS_CY))
        r_in = (min(r_candidates) - 0.20 * S) if r_candidates else (7.0 * S)
        px = OCULUS_CX + r_in * dx
        py = max(PATIO_FRONT_Y - 0.08 * S, OCULUS_CY + r_in * dy)
        outer_u.append(Vector((px, py, FLOOR_INT_Z)))

    # Return along the U-shaped glazing inner edge (front-right -> right patio -> back arc -> left patio -> front-left)
    inner_u = [Vector((RIGHT_GLAZE_X - 0.04, PATIO_FRONT_Y - 0.12 * S, FLOOR_INT_Z)),
               Vector((RIGHT_GLAZE_X - 0.04, LOUNGE_CORNER_Y - 0.04, FLOOR_INT_Z))]
    for t in np.linspace(1.0, 0.0, 17):
        x = LEFT_GLAZE_X + t * (RIGHT_GLAZE_X - LEFT_GLAZE_X)
        u = (x - 0.05 * S) / (4.65 * S)
        y = LOUNGE_APEX_Y - (LOUNGE_APEX_Y - LOUNGE_CORNER_Y) * (u * u)
        inner_u.append(Vector((float(x), float(y - 0.04), FLOOR_INT_Z)))
    inner_u.append(Vector((LEFT_GLAZE_X + 0.04, LOUNGE_CORNER_Y - 0.04, FLOOR_INT_Z)))
    inner_u.append(Vector((LEFT_GLAZE_X + 0.04, PATIO_FRONT_Y - 0.12 * S, FLOOR_INT_Z)))

    u_poly = outer_u + inner_u
    joinery.floors(bm_oak, u_poly)
    # Add slim 28mm oak vertical nosing/riser along the U-glazing step down to patio
    for a_p, b_p in zip(inner_u, inner_u[1:]):
        v0 = bm_oak.verts.new(a_p)
        v1 = bm_oak.verts.new(b_p)
        v2 = bm_oak.verts.new(b_p - Z_AXIS * 0.028)
        v3 = bm_oak.verts.new(a_p - Z_AXIS * 0.028)
        bm_oak.faces.new((v0, v1, v2, v3))
    bmesh.ops.recalc_face_normals(bm_oak, faces=bm_oak.faces)
    objs.append(v10.link_mesh("interior_oak_floor", bm_oak, mats["oak"], smooth=False, uv_scale=0.45))

    # 4. Human-Scale 1:1 Front Travertine Approach Steps (3 steps, riser <= 0.108 m <= 0.16 m!)
    #    + Recessed Toe-Kick LEDs + 2 Real-World 1:1 Garden Bollards
    bm_steps = bmesh.new()
    bm_step_led = bmesh.new()
    bm_boll_m = bmesh.new()
    bm_boll_l = bmesh.new()

    for j, (y_front, y_back, half_w, z_top, z_bot) in enumerate(APPROACH_STEPS):
        outline = []
        for ang in np.linspace(0.0, math.pi, 24):
            cx = -math.cos(ang)
            outline.append(Vector((half_w * cx, y_front + 0.24 * (1.0 - math.sin(ang)), 0.0)))
        outline.append(Vector((half_w * 0.96, y_back, 0.0)))
        outline.append(Vector((-half_w * 0.96, y_back, 0.0)))
        joinery.top_slab(bm_steps, outline, z_top, z_bot, bevel=0.012)
        # Warm under-nosing LED ribbon on front arc
        ribbon = []
        for p in outline[2:22]:
            ribbon.append([p + Vector((0.0, dy, z_top + dz)) for dy, dz in
                           ((-0.008, -0.044), (0.004, -0.044), (0.004, -0.032), (-0.008, -0.032))])
        joinery.sweep(bm_step_led, ribbon)

    # 2 sleek warm bronze bollards flanking the entry path (true 1:1 height 0.53 m!)
    for bx, by in ((-2.85, -9.05), (2.85, -9.05)):
        for bm_t, rad, z1, z2 in (
            (bm_boll_m, 0.055, -0.12, 0.36),
            (bm_boll_l, 0.042, 0.356, 0.49),
            (bm_boll_m, 0.055, 0.488, 0.53),
            (bm_boll_m, 0.072, -0.02, 0.045),
        ):
            joinery.prism(bm_t, [Vector((bx + rad * math.cos(a), by + rad * math.sin(a), z1))
                                 for a in np.linspace(0.0, math.tau, 14, endpoint=False)], Z_AXIS * (z2 - z1))

    # 5. Buried Hillside Retaining Plinth (`foundation_plinth`, fixed Z = -1.80 m bottom!)
    bm_skirt = bmesh.new()
    sk_top, sk_bot = [], []
    for k in range(72):
        a = math.tau * k / 72
        dx, dy = math.cos(a), math.sin(a)
        hit = bvh.ray_cast(Vector((OCULUS_CX + 12.5 * S * dx, OCULUS_CY + 12.5 * S * dy, 0.20 * S)), Vector((-dx, -dy, 0.0)), 14.5 * S)[0]
        if hit is not None:
            p = hit - Vector((dx, dy, 0.0)) * (0.46 * S)
            head = 0.04 if (p.y < -6.2 * S and abs(p.x) < 2.8 * S) else (0.16 * S)
            sk_top.append(bm_skirt.verts.new((p.x, p.y, head)))
            sk_bot.append(bm_skirt.verts.new((p.x * 0.99, p.y * 0.99, SKIRT_BOTTOM_Z)))
    if len(sk_top) >= 8:
        for k in range(len(sk_top)):
            kn = (k + 1) % len(sk_top)
            bm_skirt.faces.new((sk_top[k], sk_top[kn], sk_bot[kn], sk_bot[k]))
        bm_skirt.faces.new(list(reversed(sk_bot)))

    for bm_t in (bm_steps, bm_step_led, bm_boll_m, bm_boll_l, bm_skirt):
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)

    objs.extend([
        v10.link_mesh("entry_steps", bm_steps, mats["stone"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        v10.link_mesh("entry_step_leds", bm_step_led, mats["led_warm"], smooth=False, uv_scale=1.0),
        v10.link_mesh("garden_bollards_body", bm_boll_m, mats["frame"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        v10.link_mesh("garden_bollards_led", bm_boll_l, mats["led_warm"], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        v10.link_mesh("foundation_plinth", bm_skirt, mats["dark_stone"], smooth=True, sharp_deg=45.0, uv_scale=0.4),
    ])
    return objs


def build_timber_soffit_and_coves(shell_obj, mats):
    """Build the iconic sweeping warm honey-oak curved soffit ceiling around the central oculus
    with recessed glowing warm LED cove rings (matching patio_house-clean.png & patio_house-board.png!).
    Samples fixed (X, Y) polar grid with 5-point local-minimum shell probes + post-mesh quad centroid
    verification so ZERO white ceramic shell triangles ever bleed down through the timber soffit!"""
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_wood = bmesh.new()
    bm_led = bmesh.new()
    bm_ch = bmesh.new()

    S = SCALE
    n_ang = 120
    n_rad = 16
    angs = np.linspace(0.0, math.tau, n_ang, endpoint=False)

    # 1. Measure & periodically smooth r_out(a) FIRST, so (x, y) coordinates NEVER shift after Z-sampling!
    r_in = OCULUS_R + 0.13 * S
    r_out_arr = np.zeros(n_ang, dtype="f8")
    for i, a in enumerate(angs):
        dx, dy = math.cos(a), math.sin(a)
        r_o = r_in + 2.0 * S
        for r_t in np.arange(r_in + 0.4 * S, 8.6 * S, 0.10 * S):
            x, y = OCULUS_CX + r_t * dx, OCULUS_CY + r_t * dy
            hit = bvh.ray_cast(Vector((x, y, 1.55 * S)), Vector((0.0, 0.0, 1.0)), 4.6 * S)[0]
            if hit is not None and (2.58 * S) < hit.z < (4.95 * S):
                r_o = r_t
            else:
                break
        r_out_arr[i] = max(r_in + 1.35 * S, r_o - 0.14 * S)
    for _ in range(6):
        r_out_arr = 0.25 * np.roll(r_out_arr, -1) + 0.50 * r_out_arr + 0.25 * np.roll(r_out_arr, 1)

    # 2. Sample fixed (x, y) grid with a 5-point local-minimum ceiling stencil (catches curved dome dips!)
    grid = np.zeros((n_ang, n_rad, 3), dtype="f8")
    raw_shell_z = np.full((n_ang, n_rad), 4.0 * S, dtype="f8")
    d_st = 0.09 * S
    stencil = ((0.0, 0.0), (d_st, 0.0), (-d_st, 0.0), (0.0, d_st), (0.0, -d_st))
    for i, a in enumerate(angs):
        dx, dy = math.cos(a), math.sin(a)
        r_out = float(r_out_arr[i])
        for j, f in enumerate(np.linspace(0.0, 1.0, n_rad)):
            r = r_in + f * (r_out - r_in)
            x, y = OCULUS_CX + r * dx, OCULUS_CY + r * dy
            zs = []
            for ox, oy in stencil:
                hit = bvh.ray_cast(Vector((x + ox, y + oy, 1.45 * S)), Vector((0.0, 0.0, 1.0)), 4.6 * S)[0]
                if hit is not None and hit.z > 2.20 * S:
                    zs.append(hit.z)
            if zs:
                z_min = min(zs)
                raw_shell_z[i, j] = z_min
                z = z_min - 0.050
            else:
                z = grid[i, max(0, j - 1), 2] if j > 0 else (3.05 * S)
                raw_shell_z[i, j] = z + 0.050
            grid[i, j] = (x, y, z)

    # 3. Build a C2-smooth architectural vault heightfield (NO sharp single-quad cloth drapes or kinks!)
    z_mat = raw_shell_z - 0.052
    for _ in range(14):
        z_mat = 0.25 * np.roll(z_mat, -1, axis=0) + 0.50 * z_mat + 0.25 * np.roll(z_mat, 1, axis=0)
        z_r = z_mat.copy()
        z_r[:, 1:-1] = 0.25 * z_mat[:, :-2] + 0.50 * z_mat[:, 1:-1] + 0.25 * z_mat[:, 2:]
        z_mat = z_r
    for _ in range(4):
        deficit = np.maximum(0.0, z_mat - (raw_shell_z - 0.038))
        if float(deficit.max()) < 1e-4:
            break
        d_broad = deficit.copy()
        for _ in range(6):
            d_s = 0.25 * np.roll(d_broad, -1, axis=0) + 0.50 * d_broad + 0.25 * np.roll(d_broad, 1, axis=0)
            d_s2 = d_s.copy()
            d_s2[:, 1:-1] = 0.25 * d_s[:, :-2] + 0.50 * d_s[:, 1:-1] + 0.25 * d_s[:, 2:]
            d_broad = np.maximum(deficit, d_s2)
        z_mat -= d_broad

    # 4. Exact 9-point-per-quad (corners + edge midpoints + centroid) clearance verification loop:
    #    guarantees ZERO white ceramic shell slivers ever bleed down through the curved oak soffit!
    for _ in range(4):
        quad_def = np.zeros_like(z_mat)
        for i in range(n_ang):
            inext = (i + 1) % n_ang
            for j in range(n_rad - 1):
                p00 = (grid[i, j, 0], grid[i, j, 1], z_mat[i, j])
                p10 = (grid[inext, j, 0], grid[inext, j, 1], z_mat[inext, j])
                p01 = (grid[i, j + 1, 0], grid[i, j + 1, 1], z_mat[i, j + 1])
                p11 = (grid[inext, j + 1, 0], grid[inext, j + 1, 1], z_mat[inext, j + 1])
                max_drop = 0.0
                for u, v in (
                    (0.5, 0.5), (0.5, 0.0), (0.5, 1.0), (0.0, 0.5), (1.0, 0.5),
                    (0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75),
                ):
                    sx = (1 - u) * ((1 - v) * p00[0] + v * p01[0]) + u * ((1 - v) * p10[0] + v * p11[0])
                    sy = (1 - u) * ((1 - v) * p00[1] + v * p01[1]) + u * ((1 - v) * p10[1] + v * p11[1])
                    sz = (1 - u) * ((1 - v) * p00[2] + v * p01[2]) + u * ((1 - v) * p10[2] + v * p11[2])
                    h = bvh.ray_cast(Vector((sx, sy, 1.45 * S)), Vector((0.0, 0.0, 1.0)), 4.8 * S)[0]
                    if h is not None and h.z > 2.0 * S and sz > h.z - 0.042:
                        max_drop = max(max_drop, sz - (h.z - 0.048))
                if max_drop > 0.0:
                    for ii in (i, inext):
                        for jj in (j, j + 1):
                            quad_def[ii, jj] = max(quad_def[ii, jj], max_drop)
        if float(quad_def.max()) < 1e-4:
            break
        q_broad = quad_def.copy()
        for _ in range(5):
            qs = 0.25 * np.roll(q_broad, -1, axis=0) + 0.50 * q_broad + 0.25 * np.roll(q_broad, 1, axis=0)
            q_broad = np.maximum(quad_def, qs)
        z_mat -= q_broad
    grid[:, :, 2] = z_mat

    # Create underside mesh facing DOWN (-Z), plus upward return lips into the ceramic dome (zero thin edge!)
    vgrid = [[bm_wood.verts.new(grid[i, j]) for j in range(n_rad)] for i in range(n_ang)]
    for i in range(n_ang):
        inext = (i + 1) % n_ang
        for j in range(n_rad - 1):
            bm_wood.faces.new((vgrid[i][j], vgrid[i][j + 1], vgrid[inext][j + 1], vgrid[inext][j]))

    # Upward backing lips along inner oculus edge and outer rim
    for j_edge, flip in ((0, True), (n_rad - 1, False)):
        rim = [vgrid[i][j_edge] for i in range(n_ang)]
        back = [bm_wood.verts.new(v.co + Z_AXIS * 0.11) for v in rim]
        for i in range(n_ang):
            inext = (i + 1) % n_ang
            quad = (rim[i], rim[inext], back[inext], back[i]) if flip else (rim[i], back[i], back[inext], rim[inext])
            bm_wood.faces.new(quad)

    # Recessed curved luminous warm LED cove rings!
    # Ring 1: continuous circular glowing LED cove hugging the central oculus (j_frac = 0.14)
    # Ring 2: sweeping outer canopy LED cove ring (j_frac = 0.78)
    def add_cove_ring(j_frac, half_w_led=0.022, half_w_ch=0.038, ang_mask=None):
        j_f = j_frac * (n_rad - 1)
        j0 = int(math.floor(j_f))
        j1 = min(n_rad - 1, j0 + 1)
        t = j_f - j0
        # Smooth cove centerline in XY & Z so glowing LED ribbons are 100% razor-crisp C2 curves!
        pts_sm = ((1.0 - t) * grid[:, j0] + t * grid[:, j1]).copy()
        for _ in range(12):
            pts_sm[:, :2] = 0.25 * np.roll(pts_sm[:, :2], -1, axis=0) + 0.50 * pts_sm[:, :2] + 0.25 * np.roll(pts_sm[:, :2], 1, axis=0)
        # Re-sample exact soffit surface Z at the smoothed XY so the cove hugs the timber ceiling tightly with zero gap!
        for i_s in range(n_ang):
            rx_s = pts_sm[i_s, 0] - OCULUS_CX
            ry_s = pts_sm[i_s, 1] - OCULUS_CY
            r_s = math.hypot(rx_s, ry_s)
            f_s = max(0.0, min(1.0, (r_s - r_in) / max(0.1, float(r_out_arr[i_s]) - r_in)))
            jf_s = f_s * (n_rad - 1)
            ja = int(math.floor(jf_s))
            jb = min(n_rad - 1, ja + 1)
            ts = jf_s - ja
            pts_sm[i_s, 2] = (1.0 - ts) * grid[i_s, ja, 2] + ts * grid[i_s, jb, 2]
        pts = pts_sm
        # Radial outward unit vector at each station
        rad_dir = grid[:, j1] - grid[:, j0]
        rad_dir[:, 2] = 0.0
        rad_dir /= np.maximum(np.linalg.norm(rad_dir, axis=1, keepdims=True), 1e-6)

        if ang_mask is None:
            idxs = list(range(n_ang))
            closed_loop = True
        else:
            idxs = [i for i in range(n_ang) if ang_mask(math.degrees(angs[i]))]
            closed_loop = False
        if len(idxs) < 3:
            return

        ch_secs, led_secs = [], []
        for i in idxs:
            p = Vector(pts[i])
            rd = Vector(rad_dir[i])
            ch_secs.append([
                p - rd * half_w_ch + Z_AXIS * 0.015,
                p + rd * half_w_ch + Z_AXIS * 0.015,
                p + rd * half_w_ch - Z_AXIS * 0.012,
                p - rd * half_w_ch - Z_AXIS * 0.012,
            ])
            led_secs.append([
                p - rd * half_w_led - Z_AXIS * 0.008,
                p + rd * half_w_led - Z_AXIS * 0.008,
                p + rd * half_w_led - Z_AXIS * 0.018,
                p - rd * half_w_led - Z_AXIS * 0.018,
            ])
        joinery.sweep(bm_ch, ch_secs, loop=closed_loop, closed=True)
        joinery.sweep(bm_led, led_secs, loop=closed_loop, closed=True)

    add_cove_ring(0.14, half_w_led=0.024, half_w_ch=0.040)
    add_cove_ring(0.76, half_w_led=0.020, half_w_ch=0.036)

    for bm_t in (bm_led, bm_ch):
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
    bm_wood.normal_update()

    # Assign clean radial-tangential UV to timber soffit so wood grain sweeps gracefully around the oculus!
    soffit_obj = v10.link_mesh("timber_soffit_ceiling", bm_wood, mats["soffit_wood"], smooth=True, sharp_deg=48.0, auto_uv=False)
    uv_layer = soffit_obj.data.uv_layers.new(name="UVMap")
    for poly in soffit_obj.data.polygons:
        for li in poly.loop_indices:
            p = soffit_obj.data.vertices[soffit_obj.data.loops[li].vertex_index].co
            dx, dy = p.x - OCULUS_CX, p.y - OCULUS_CY
            ang = math.atan2(dy, dx)
            rad = math.hypot(dx, dy)
            uv_layer.data[li].uv = (ang * 1.4, rad * 0.45)

    return [
        soffit_obj,
        v10.link_mesh("soffit_led_coves", bm_led, mats["led_warm"], smooth=False, uv_scale=1.0),
        v10.link_mesh("soffit_cove_channels", bm_ch, mats["frame"], smooth=False, uv_scale=1.0),
    ]


def add_planar_bay_wall(bm_frame, bm_glass, bm_steel, bvh: BVHTree, waypoints_xy,
                        z_floor: float, opened_bays=(), add_track=True, keep_mullions=()):
    """Build a continuous polyline of planar full-height glazing bays scribed cleanly to the overhead ceiling."""
    pts = [Vector((x, y, 0.0)) for x, y in waypoints_xy]
    n_bays = len(pts) - 1
    z_tops = []
    for p in pts:
        zt = ray_shell_z(bvh, p.x, p.y, 1.50 * SCALE, 1.0, 4.8 * SCALE)
        z_tops.append((zt - 0.012) if zt is not None else (3.25 * SCALE))

    # Bottom bronze sill channel + top bronze head channel along every bay
    for i in range(n_bays):
        p0, p1 = pts[i], pts[i + 1]
        z0, z1 = z_tops[i], z_tops[i + 1]
        tang = (p1 - p0).normalized()
        norm = Z_AXIS.cross(tang).normalized()
        is_open = i in opened_bays

        # Top bronze head header (runs across ALL bays including open sliding doorways!)
        v10.add_beam(bm_frame, p0 + Z_AXIS * (z0 - 0.032), p1 + Z_AXIS * (z1 - 0.032), 0.048, 0.036, up=norm)
        # Bottom sill (flush stainless steel track for open sliding doorways, bronze sill for closed bays)
        if is_open:
            if add_track:
                for d_off in (-0.036, 0.036):
                    v10.add_beam(bm_steel, p0 + norm * d_off + Z_AXIS * (z_floor + 0.004),
                                 p1 + norm * d_off + Z_AXIS * (z_floor + 0.004), 0.009, 0.005, up=norm)
        else:
            v10.add_beam(bm_frame, p0 + Z_AXIS * (z_floor + 0.020), p1 + Z_AXIS * (z_floor + 0.020), 0.048, 0.026, up=norm)
            # Single strictly PLANAR glass quad for this bay!
            v00 = bm_glass.verts.new(p0 + Z_AXIS * (z_floor + 0.025))
            v10_v = bm_glass.verts.new(p1 + Z_AXIS * (z_floor + 0.025))
            v11 = bm_glass.verts.new(p1 + Z_AXIS * (z1 - 0.035))
            v01 = bm_glass.verts.new(p0 + Z_AXIS * (z0 - 0.035))
            bm_glass.faces.new((v00, v10_v, v11, v01))

    # Vertical chamfered dark-bronze mullions at every station (skipping middle post of double open bay!)
    for i, (p, zt) in enumerate(zip(pts, z_tops)):
        if (i - 1) in opened_bays and i in opened_bays and i not in keep_mullions:
            continue
        if i == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = ((pts[i + 1] - pts[i]).normalized() + (pts[i] - pts[i - 1]).normalized()).normalized()
        norm = Z_AXIS.cross(tang).normalized()
        # Extruded mullion with crisp 5mm chamfered corners (exact V10 profile!)
        ring = [p + tang * dt + norm * dn + Z_AXIS * (z_floor - 0.010)
                for dt, dn in ((-0.024, -0.046), (0.024, -0.046), (0.029, -0.041), (0.029, 0.041),
                               (0.024, 0.046), (-0.024, 0.046), (-0.029, 0.041), (-0.029, -0.041))]
        joinery.prism(bm_frame, ring, Z_AXIS * (zt - z_floor + 0.035))
    return pts, z_tops


def build_front_wing_glazing_and_reveals(bm_frame, bm_teal, bm_glass, bvh: BVHTree, side: int):
    """Build the curved almond-shaped front wing opening (side=-1 left dining, side=+1 right study)
    with dark-teal recessed reveal scribed to the shell + planar glass bays & bronze mullions."""
    # Front-left spans X in [-7.25, LEFT_GLAZE_X], front-right spans X in [RIGHT_GLAZE_X, +7.35]
    # Curve Y gently backward toward the outer cheek so the glazing seats inside the ceramic arch!
    S = SCALE
    n_bays = 3
    if side < 0:
        xs = np.linspace(-7.18 * S, LEFT_GLAZE_X, n_bays + 1)
        ys = [PATIO_FRONT_Y + 0.72 * S * ((x - LEFT_GLAZE_X) / (-7.18 * S - LEFT_GLAZE_X)) ** 1.65 for x in xs]
    else:
        xs = np.linspace(RIGHT_GLAZE_X, 7.25 * S, n_bays + 1)
        ys = [PATIO_FRONT_Y + 0.75 * S * ((x - RIGHT_GLAZE_X) / (7.25 * S - RIGHT_GLAZE_X)) ** 1.65 for x in xs]

    # Sample exact shell bottom (sill) and top (arch soffit) along the front cheek curve
    n_prof = 19
    u_xs = np.linspace(xs[0], xs[-1], n_prof)
    u_ys = np.interp(u_xs, xs, ys)
    z_lo, z_hi = [], []
    for x, y in zip(u_xs, u_ys):
        # Probe downward & upward from mid-height
        hit_top = bvh.ray_cast(Vector((x, y, 1.55 * S)), Vector((0.0, 0.0, 1.0)), 4.4 * S)[0]
        hit_bot = bvh.ray_cast(Vector((x, y, 1.55 * S)), Vector((0.0, 0.0, -1.0)), 1.85 * S)[0]
        zt = hit_top.z if (hit_top is not None and hit_top.z > 1.75 * S) else (2.65 * S)
        zb = max(FLOOR_PATIO_Z, hit_bot.z) if (hit_bot is not None and hit_bot.z < 1.40 * S) else FLOOR_PATIO_Z
        z_lo.append(zb)
        z_hi.append(zt)
    z_lo = np.array(z_lo)
    z_hi = np.array(z_hi)
    # Trim outermost station if shell closed in too tight
    valid = (z_hi - z_lo) > 0.55 * S
    if np.count_nonzero(valid) >= 6:
        idx_v = np.flatnonzero(valid)
        i0, i1 = int(idx_v[0]), int(idx_v[-1])
        u_xs, u_ys, z_lo, z_hi = u_xs[i0:i1 + 1], u_ys[i0:i1 + 1], z_lo[i0:i1 + 1], z_hi[i0:i1 + 1]
    # Smooth ceiling/sill curves
    for arr in (z_lo, z_hi):
        for _ in range(2):
            arr[1:-1] = 0.25 * arr[:-2] + 0.50 * arr[1:-1] + 0.25 * arr[2:]

    # Build continuous dark-teal recessed reveal wrapping the curved top arch & cheek sill!
    d_rev = 0.22 * S
    teal_top_secs, teal_bot_secs = [], []
    frame_top_secs, frame_bot_secs = [], []
    for x, y, zb, zt in zip(u_xs, u_ys, z_lo, z_hi):
        p_t = Vector((x, y, zt))
        p_b = Vector((x, y, zb))
        # Top teal reveal & bronze stop
        teal_top_secs.append([
            p_t + Vector((0.0, -d_rev, 0.14 * S)),
            p_t + Vector((0.0,  d_rev, 0.14 * S)),
            p_t + Vector((0.0,  d_rev, -0.025)),
            p_t + Vector((0.0, -d_rev, -0.025)),
        ])
        frame_top_secs.append([
            p_t + Vector((0.0, -0.048, 0.015)),
            p_t + Vector((0.0,  0.048, 0.015)),
            p_t + Vector((0.0,  0.048, -0.048)),
            p_t + Vector((0.0, -0.048, -0.048)),
        ])
        # Bottom teal sill & bronze stop
        teal_bot_secs.append([
            p_b + Vector((0.0, -d_rev, 0.028)),
            p_b + Vector((0.0,  d_rev, 0.028)),
            p_b + Vector((0.0,  d_rev, -0.10 * S)),
            p_b + Vector((0.0, -d_rev, -0.10 * S)),
        ])
        frame_bot_secs.append([
            p_b + Vector((0.0, -0.048, 0.045)),
            p_b + Vector((0.0,  0.048, 0.045)),
            p_b + Vector((0.0,  0.048, -0.010)),
            p_b + Vector((0.0, -0.048, -0.010)),
        ])
    for secs in (teal_top_secs, teal_bot_secs):
        joinery.sweep(bm_teal, secs, loop=False, closed=True)
    for secs in (frame_top_secs, frame_bot_secs):
        joinery.sweep(bm_frame, secs, loop=False, closed=True)

    # Outer cheek reveal tapered smoothly into the curved ceramic shell pocket (NO chunky vertical pillar!)
    end_idx = 0 if side < 0 else -1
    xe, ye, zbe, zte = u_xs[end_idx], u_ys[end_idx], z_lo[end_idx], z_hi[end_idx]
    out_sign = -1.0 if side < 0 else 1.0
    d_cap = 0.16 * S
    cap_ring = [
        Vector((xe + out_sign * (-0.015), ye - d_cap, zbe - 0.04)),
        Vector((xe + out_sign * (0.095 * S), ye - d_cap, zbe - 0.04)),
        Vector((xe + out_sign * (0.095 * S), ye + d_cap, zbe - 0.04)),
        Vector((xe + out_sign * (-0.015), ye + d_cap, zbe - 0.04)),
    ]
    joinery.prism(bm_teal, cap_ring, Z_AXIS * (zte - zbe + 0.08))

    # Planar glass bays & vertical bronze mullions
    bay_xs = np.linspace(u_xs[0], u_xs[-1], n_bays + 1)
    bay_ys = np.interp(bay_xs, u_xs, u_ys)
    for i in range(n_bays):
        xa, xb = bay_xs[i], bay_xs[i + 1]
        ya, yb = bay_ys[i], bay_ys[i + 1]
        # Sub-stations along this planar chord so the glass follows the curved arch head & sill EXACTLY!
        ks = np.linspace(0.0, 1.0, 7)
        rows = []
        for t in ks:
            px = xa + t * (xb - xa)
            py = ya + t * (yb - ya)
            zb = float(np.interp(px, u_xs, z_lo)) + 0.032
            zt = float(np.interp(px, u_xs, z_hi)) - 0.032
            if zt > zb + 0.05:
                rows.append((bm_glass.verts.new((px, py, zb)), bm_glass.verts.new((px, py, zt))))
        for left_r, right_r in zip(rows, rows[1:]):
            bm_glass.faces.new((left_r[0], right_r[0], right_r[1], left_r[1]))

    # Vertical bronze mullions at bay edges
    for i in range(n_bays + 1):
        px, py = float(bay_xs[i]), float(bay_ys[i])
        zb = float(np.interp(px, u_xs, z_lo)) + 0.010
        zt = float(np.interp(px, u_xs, z_hi)) - 0.010
        if i == 0:
            tang = Vector((bay_xs[1] - bay_xs[0], bay_ys[1] - bay_ys[0], 0.0)).normalized()
        elif i == n_bays:
            tang = Vector((bay_xs[-1] - bay_xs[-2], bay_ys[-1] - bay_ys[-2], 0.0)).normalized()
        else:
            tang = Vector((bay_xs[i + 1] - bay_xs[i - 1], bay_ys[i + 1] - bay_ys[i - 1], 0.0)).normalized()
        norm = Z_AXIS.cross(tang).normalized()
        ring = [Vector((px, py, zb)) + tang * dt + norm * dn
                for dt, dn in ((-0.024, -0.044), (0.024, -0.044), (0.029, -0.039), (0.029, 0.039),
                               (0.024, 0.044), (-0.024, 0.044), (-0.029, 0.039), (-0.029, -0.039))]
        joinery.prism(bm_frame, ring, Z_AXIS * max(0.1, zt - zb))

    return u_xs, u_ys, z_lo, z_hi


def build_right_cedar_louvers(bm_cedar, bm_frame, bvh: BVHTree, right_u_xs, right_u_ys):
    """Build 8 iconic vertical warm cedar brise-soleil louvers across the right front curved aperture
    (matching patio_house-clean.png & patio_house-board.png!).
    Every corner of every beveled blade is scribed directly to the actual Tripo_Carved_Shell surface
    so ZERO louver pierces the exterior shell and ZERO louver floats!"""
    S = SCALE
    # 9 crisp 1:1 vertical warm cedar brise-soleil blades across the scaled 1.15x right front aperture
    x_start = max(float(right_u_xs[0]) + 0.28 * S, 4.98 * S)
    x_end = min(float(right_u_xs[-1]) - 0.22 * S, 7.10 * S)
    louver_xs = np.linspace(x_start, x_end, 9)
    louver_report = []

    for x_c in louver_xs:
        y_glaze = float(np.interp(x_c, right_u_xs, right_u_ys))
        y_c = y_glaze - 0.34 * S
        # Slight architectural cant (14 deg) matching the sweeping curve
        ang = math.radians(14.0)
        axis = Vector((-math.sin(ang), -math.cos(ang), 0.0))  # depth axis (front-back)
        across = Z_AXIS.cross(axis)                           # thickness axis (left-right)

        # 8-vertex beveled cedar blade cross-section (72mm thick x 260mm deep — true 1:1 architectural blades!)
        section = [
            (-0.024, -0.130), (0.024, -0.130), (0.036, -0.114), (0.036, 0.114),
            (0.024,  0.130), (-0.024, 0.130), (-0.036, 0.114), (-0.036, -0.114),
        ]
        bot_ring, top_ring = [], []
        valid_blade = True
        z_b_min, z_t_max = 1e9, -1e9
        for dt, dn in section:
            q = Vector((x_c, y_c, 0.0)) + across * dt + axis * dn
            # Cast upward and downward from mid-aperture onto the ACTUAL scaled Tripo_Carved_Shell!
            hit_t = bvh.ray_cast(Vector((q.x, q.y, 1.60 * S)), Vector((0.0, 0.0, 1.0)), 4.5 * S)[0]
            hit_b = bvh.ray_cast(Vector((q.x, q.y, 1.60 * S)), Vector((0.0, 0.0, -1.0)), 1.90 * S)[0]
            if hit_t is None or hit_b is None:
                valid_blade = False
                break
            # Seat cleanly 15mm INTO the inner shell reveal face (never floating above recessed sill!)
            zb = max(FLOOR_PATIO_Z - 0.065, hit_b.z - 0.015)
            zt = hit_t.z + 0.015
            if zt - zb < 0.40:
                valid_blade = False
                break
            bot_ring.append(Vector((q.x, q.y, zb)))
            top_ring.append(Vector((q.x, q.y, zt)))
            z_b_min = min(z_b_min, zb)
            z_t_max = max(z_t_max, zt)

        if not valid_blade:
            continue
        joinery.sweep(bm_cedar, [bot_ring, top_ring])
        # Slim bronze mounting shoes top & bottom seating the blade cleanly into the shell
        for z_shoe in (z_b_min + 0.022, z_t_max - 0.022):
            shoe_ring = [Vector((x_c, y_c, z_shoe - 0.018)) + across * w + axis * s
                         for w, s in ((-0.042, -0.115), (0.042, -0.115), (0.042, 0.115), (-0.042, 0.115))]
            joinery.prism(bm_frame, shoe_ring, Z_AXIS * 0.036)
        louver_report.append((round(float(x_c), 3), round(float(y_c), 3), round(z_b_min, 3), round(z_t_max, 3)))

    print(f"CEDAR LOUVERS: {len(louver_report)} scribed blades -> {louver_report}", flush=True)
    return louver_report


def build_rear_panoramic_window(bm_frame, bm_teal, bm_glass, bvh: BVHTree):
    """Scribe the 5-bay rear panoramic garden window behind the central lounge cleanly to BOTH
    inner and outer shell faces with sleek uniform wall depth (no oversized inner corner flaps!)."""
    S = SCALE
    rx = REAR_WIN_X - 0.06 * S
    zc = 0.5 * (REAR_WIN_Z0 + REAR_WIN_Z1)
    rz = 0.5 * (REAR_WIN_Z1 - REAR_WIN_Z0) - 0.05 * S

    # Probe curved rear shell centerline Y(x) directly on the vertical rear wall band
    sample_xs = np.linspace(-rx - 0.35 * S, rx + 0.35 * S, 19)
    sample_ymid = []
    for x in sample_xs:
        ys_m = []
        for z_probe in (1.55 * S, 2.94 * S):
            ho = bvh.ray_cast(Vector((x, 10.5 * S, z_probe)), Vector((0.0, -1.0, 0.0)), 6.2 * S)[0]
            hi = bvh.ray_cast(Vector((x, 4.5 * S, z_probe)), Vector((0.0, 1.0, 0.0)), 6.2 * S)[0]
            if ho is not None and hi is not None and (0.25 * S) < (ho.y - hi.y) < (0.72 * S):
                ys_m.append(0.5 * (ho.y + hi.y))
        sample_ymid.append(float(np.mean(ys_m)) if ys_m else (7.54 * S - (0.044 / S) * x * x))
    # Fit smooth symmetric quadratic wall curve y_wall(x) = c0 + c1*x + c2*x^2
    poly_c = np.polyfit(sample_xs, np.array(sample_ymid), 2)

    def wall_y_mid(x_val: float) -> float:
        return float(np.polyval(poly_c, x_val))

    n_bays = 5
    bay_xs = np.linspace(-rx, rx, n_bays + 1)
    bay_ys = [wall_y_mid(float(x)) for x in bay_xs]

    # Scribe continuous rounded-rectangle dark-teal reveal loop with sleek uniform architectural sleeve depth
    n_ring = 56
    ring_pts, ring_dout = [], []
    front_ds = np.zeros(n_ring, dtype="f8")
    back_ds = np.zeros(n_ring, dtype="f8")
    for k in range(n_ring):
        a = math.tau * k / n_ring
        ca, sa = math.cos(a), math.sin(a)
        x = rx * (abs(ca) ** 0.32) * (1.0 if ca >= 0 else -1.0)
        z = zc + rz * (abs(sa) ** 0.32) * (1.0 if sa >= 0 else -1.0)
        y_mid = wall_y_mid(x)
        nx = math.copysign(abs(ca) ** (2.0 / 0.32 - 1.0) / max(rx, 0.1), ca) if abs(ca) > 1e-4 else 0.0
        nz = math.copysign(abs(sa) ** (2.0 / 0.32 - 1.0) / max(rz, 0.1), sa) if abs(sa) > 1e-4 else 0.0
        d_out = Vector((nx, 0.0, nz))
        if d_out.length < 1e-6:
            d_out = Vector((ca, 0.0, sa))
        d_out.normalize()

        # Probe shell outer & inner faces tightly right at the aperture lip
        q = Vector((x, y_mid, z)) + d_out * (0.08 * S)
        ho = bvh.ray_cast(Vector((q.x, 10.5 * S, q.z)), Vector((0.0, -1.0, 0.0)), 6.2 * S)[0]
        hi = bvh.ray_cast(Vector((q.x, 4.5 * S, q.z)), Vector((0.0, 1.0, 0.0)), 6.2 * S)[0]
        fd = (ho.y - y_mid + 0.032 * S) if (ho is not None and ho.y > y_mid + 0.10 * S) else (0.25 * S)
        bd = (y_mid - hi.y + 0.024 * S) if (hi is not None and hi.y < y_mid - 0.10 * S) else (0.23 * S)
        # Strictly bound sleeve depths so corners stay sleek & flush (ZERO oversized inner flaps!)
        front_ds[k] = max(0.21 * S, min(0.31 * S, fd))
        back_ds[k] = max(0.20 * S, min(0.27 * S, bd))
        ring_pts.append(Vector((x, y_mid, z)))
        ring_dout.append(d_out)

    # Smooth depths periodically around the 56-point aperture loop
    for arr in (front_ds, back_ds):
        for _ in range(4):
            arr[:] = 0.25 * np.roll(arr, -1) + 0.50 * arr + 0.25 * np.roll(arr, 1)

    teal_secs, frame_secs = [], []
    for k in range(n_ring):
        p = ring_pts[k]
        d_out = ring_dout[k]
        front_d = float(front_ds[k])
        back_d = float(back_ds[k])
        teal_secs.append([
            p + d_out * 0.135 + Vector((0.0, front_d - 0.022, 0.0)),
            p + d_out * 0.105 + Vector((0.0, front_d, 0.0)),
            p + d_out * 0.032 + Vector((0.0, front_d - 0.005, 0.0)),
            p + Vector((0.0,  0.052, 0.0)),
            p + Vector((0.0, -0.052, 0.0)),
            p + d_out * 0.030 - Vector((0.0, back_d - 0.005, 0.0)),
            p + d_out * 0.088 - Vector((0.0, back_d, 0.0)),
            p + d_out * 0.115 - Vector((0.0, back_d - 0.020, 0.0)),
        ])
        frame_secs.append([
            p + d_out * 0.030 + Vector((0.0,  0.052, 0.0)),
            p - d_out * 0.032 + Vector((0.0,  0.052, 0.0)),
            p - d_out * 0.032 - Vector((0.0,  0.052, 0.0)),
            p + d_out * 0.030 - Vector((0.0,  0.052, 0.0)),
        ])
    joinery.sweep(bm_teal, teal_secs, loop=True, closed=True)
    joinery.sweep(bm_frame, frame_secs, loop=True, closed=True)

    # 5 planar glass panels & 4 vertical bronze mullions
    for i in range(n_bays):
        xa, xb = float(bay_xs[i]), float(bay_xs[i + 1])
        ya, yb = float(bay_ys[i]), float(bay_ys[i + 1])
        # Compute local top/bottom Z on the rounded rectangle profile
        ks = np.linspace(0.0, 1.0, 6)
        rows = []
        for t in ks:
            px = xa + t * (xb - xa)
            py = ya + t * (yb - ya)
            u = min(0.995, abs(px) / rx)
            # Invert super-ellipse |x/rx|^(2/0.32) + |z/rz|^(2/0.32) = 1
            p_exp = 2.0 / 0.32
            dz = rz * ((1.0 - (u ** p_exp)) ** (1.0 / p_exp))
            rows.append((bm_glass.verts.new((px, py, zc - dz + 0.02)),
                         bm_glass.verts.new((px, py, zc + dz - 0.02))))
        for lr, rr in zip(rows, rows[1:]):
            bm_glass.faces.new((lr[0], rr[0], rr[1], lr[1]))

    for i in range(1, n_bays):
        px, py = float(bay_xs[i]), float(bay_ys[i])
        v10.add_beam(bm_frame, Vector((px, py, zc - rz + 0.01)), Vector((px, py, zc + rz - 0.01)), 0.028, 0.048, up=Vector((0, 1, 0)))


def build_exterior_kit_and_glazing(shell_obj, mats, out_dir: Path):
    """Build all U-shaped curtain walls, open walkable bays, interactive hinged cedar entry door
    and 4 sliding glass terrace doors, curved front wing reveals & glazing, rear garden window,
    cedar louvers, and twin LED timber pilasters."""
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_teal = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_steel = bmesh.new()
    bm_pilaster = bmesh.new()
    bm_led = bmesh.new()
    door_records = []

    S = SCALE
    # 1. Left Patio Curtain Wall (Dining wing along X = LEFT_GLAZE_X, 6 bays, bay 3 interactive sliding glass!)
    left_pts = [(LEFT_GLAZE_X, float(y)) for y in np.linspace(PATIO_FRONT_Y, LOUNGE_CORNER_Y, 7)]
    left_v, left_zt = add_planar_bay_wall(bm_frame, bm_glass, bm_steel, bvh, left_pts, FLOOR_PATIO_Z, opened_bays=(3,))

    # 2. Central Curved Back Lounge Curtain Wall (8 planar bays curving from left pilaster to right pilaster!)
    # Bays 5 & 6 interactive sliding glass doors; bay 7 interactive hinged slatted cedar entrance door!
    lounge_pts = []
    for x in np.linspace(LEFT_GLAZE_X + 0.56 * S, RIGHT_GLAZE_X - 0.56 * S, 9):
        u = (x - 0.05 * S) / (4.65 * S)
        y = LOUNGE_APEX_Y - (LOUNGE_APEX_Y - LOUNGE_CORNER_Y) * (u * u)
        lounge_pts.append((float(x), float(y)))
    l_pts_v, l_ztops = add_planar_bay_wall(
        bm_frame, bm_glass, bm_steel, bvh, lounge_pts, FLOOR_PATIO_Z,
        opened_bays=(5, 6, 7), keep_mullions=(7,),
    )

    # 3. Right Patio Curtain Wall (Study wing along X = RIGHT_GLAZE_X, 6 bays, bay 3 interactive sliding glass!)
    right_pts = [(RIGHT_GLAZE_X, float(y)) for y in np.linspace(LOUNGE_CORNER_Y, PATIO_FRONT_Y, 7)]
    right_v, right_zt = add_planar_bay_wall(bm_frame, bm_glass, bm_steel, bvh, right_pts, FLOOR_PATIO_Z, opened_bays=(3,))

    # 4. Interactive Hinged Warm Slatted Cedar Entry Door (bay 7, hinged at right jamb l_pts_v[8], swings inward!)
    d_p0 = l_pts_v[7]
    d_p1 = l_pts_v[8]
    d_tang = (d_p1 - d_p0).normalized()
    d_norm = d_tang.cross(Z_AXIS).normalized()  # faces outward toward patio (-Y)
    d_mid = 0.5 * (d_p0 + d_p1)
    d_len = (d_p1 - d_p0).length - 0.058
    d_h = min(l_ztops[7], l_ztops[8]) - FLOOR_PATIO_Z - 0.06
    d_yaw = math.atan2(d_tang.y, d_tang.x)
    d_rot = Matrix.Rotation(d_yaw, 4, "Z")

    bm_door = bmesh.new()
    bm_door_frame = bmesh.new()
    bm_door_led = bmesh.new()
    bm_door_steel = bmesh.new()
    add_rounded_box(bm_door, d_mid + Z_AXIS * (FLOOR_PATIO_Z + 0.02 + 0.5 * d_h), (d_len, 0.052, d_h), d_rot)
    for side_s in (-1.0, 1.0):
        for u_slat in (-0.36, -0.24, -0.12, 0.12, 0.24, 0.36):
            sp = d_mid + d_tang * (u_slat * d_len) + d_norm * (side_s * 0.027)
            v10.add_beam(bm_door_frame, sp + Z_AXIS * (FLOOR_PATIO_Z + 0.04), sp + Z_AXIS * (FLOOR_PATIO_Z + d_h), 0.004, 0.004)
        lp = d_mid + d_norm * (side_s * 0.030)
        v10.add_beam(bm_door_led, lp + Z_AXIS * (FLOOR_PATIO_Z + 0.22), lp + Z_AXIS * (FLOOR_PATIO_Z + d_h - 0.22), 0.008, 0.004)
        # Brushed stainless-steel pull handle on BOTH faces centered at TRUE 1:1 ergonomics (1.05 m above patio!)
        h_pos = d_mid - d_tang * (d_len * 0.34) + d_norm * (side_s * 0.052)
        v10.add_beam(bm_door_steel, h_pos + Z_AXIS * (FLOOR_PATIO_Z + 0.78), h_pos + Z_AXIS * (FLOOR_PATIO_Z + 1.32), 0.013, 0.013)
        for zh in (FLOOR_PATIO_Z + 0.85, FLOOR_PATIO_Z + 1.25):
            v10.add_beam(bm_door_steel, h_pos - d_norm * (side_s * 0.032) + Z_AXIS * zh,
                         h_pos + Z_AXIS * zh, 0.010, 0.010)
    hinge_pivot = Vector((d_p1.x, d_p1.y, FLOOR_PATIO_Z))
    u_hinge = (d_p0 - d_p1).normalized()
    hinge_yaw = math.atan2(u_hinge.y, u_hinge.x)
    glb_p, glb_sha = interactive_doors.export_door_glb(
        out_dir, "main_entry",
        [
            ("wood", bm_door, mats["soffit_wood"], True, 35.0, 0.55),
            ("frame", bm_door_frame, mats["frame"], False, 35.0, 1.0),
            ("led", bm_door_led, mats["led_warm"], False, 35.0, 1.0),
            ("steel", bm_door_steel, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=hinge_pivot, closed_yaw_rad=hinge_yaw, link_mesh_fn=v10.link_mesh,
    )
    door_records.append({
        "id": "main_entry", "glb": str(glb_p), "glb_sha256": glb_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(hinge_pivot.x, 4), round(hinge_pivot.y, 4), round(hinge_pivot.z, 4)],
        "closed_yaw_deg": round(math.degrees(hinge_yaw), 3),
        "swing_deg": -94.0,
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(d_p0.x, 4), round(d_p0.y, 4)], [round(d_p1.x, 4), round(d_p1.y, 4)]],
        "z_range": [round(FLOOR_PATIO_Z, 3), round(FLOOR_PATIO_Z + d_h, 3)],
        "interact_radius": 2.5, "sky_vis": 0.72, "warm_lamp": 0.30, "ao": 0.88,
    })

    # 4b. Four Interactive Framed Sliding Glass Patio Doors (lounge bays 5 & 6, dining bay 3, study bay 3)
    def add_sliding_bay_door(door_id, p0, p1, zt0, zt1, out_n, slide_vec, track_offset=-0.055):
        zt = min(zt0, zt1) - 0.036
        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
            p0, p1, FLOOR_PATIO_Z, zt, out_n, track_offset=track_offset, handle_height=1.05, handle_side=0.22,
        )
        piv = Vector((p0.x, p0.y, FLOOR_PATIO_Z))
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
            "z_range": [round(FLOOR_PATIO_Z, 3), round(zt, 3)],
            "interact_radius": 2.5, "sky_vis": 0.78, "warm_lamp": 0.24, "ao": 0.90,
        })

    n_b5 = (l_pts_v[6] - l_pts_v[5]).cross(Z_AXIS).normalized()
    add_sliding_bay_door("lounge_slide_left", l_pts_v[5], l_pts_v[6], l_ztops[5], l_ztops[6],
                         n_b5, -(l_pts_v[6] - l_pts_v[5]) * 0.96, track_offset=-0.055)
    n_b6 = (l_pts_v[7] - l_pts_v[6]).cross(Z_AXIS).normalized()
    add_sliding_bay_door("lounge_slide_right", l_pts_v[6], l_pts_v[7], l_ztops[6], l_ztops[7],
                         n_b6, -(l_pts_v[7] - l_pts_v[6]) * 0.96, track_offset=-0.105)
    add_sliding_bay_door("dining_slide", left_v[3], left_v[4], left_zt[3], left_zt[4],
                         Vector((1.0, 0.0, 0.0)), (left_v[4] - left_v[3]) * 0.95, track_offset=-0.055)
    add_sliding_bay_door("study_slide", right_v[3], right_v[4], right_zt[3], right_zt[4],
                         Vector((-1.0, 0.0, 0.0)), -(right_v[4] - right_v[3]) * 0.95, track_offset=-0.055)

    # Wide stainless-steel entry threshold bar spanning the walkable lounge bays & main entry (bays 5..7)
    v10.add_beam(bm_steel, l_pts_v[5] + Z_AXIS * (FLOOR_PATIO_Z + 0.010),
                 l_pts_v[8] + Z_AXIS * (FLOOR_PATIO_Z + 0.010), 0.11, 0.010, up=d_norm)

    # 5. Twin Warm Timber Architectural Pilasters with Vertical Recessed Glowing LED Sconces!
    for px0, px1, py_a, py_b in [
        (LEFT_GLAZE_X - 0.04 * S, LEFT_GLAZE_X + 0.56 * S, LOUNGE_CORNER_Y, lounge_pts[0][1]),
        (RIGHT_GLAZE_X - 0.56 * S, RIGHT_GLAZE_X + 0.04 * S, lounge_pts[-1][1], LOUNGE_CORNER_Y),
    ]:
        pmx, pmy = 0.5 * (px0 + px1), 0.5 * (py_a + py_b)
        zt = ray_shell_z(bvh, pmx, pmy, 1.50 * S, 1.0, 4.8 * S) or (3.20 * S)
        pw = abs(px1 - px0)
        ph = zt - FLOOR_PATIO_Z + 0.04
        add_rounded_box(bm_pilaster, (pmx, pmy + 0.14 * S, FLOOR_PATIO_Z + 0.5 * ph - 0.02), (pw, 0.36 * S, ph))
        v10.add_beam(bm_frame, Vector((pmx, pmy - 0.045 * S, FLOOR_PATIO_Z + 0.16)),
                     Vector((pmx, pmy - 0.045 * S, zt - 0.16)), 0.026, 0.014, up=Vector((0, -1, 0)))
        v10.add_beam(bm_led, Vector((pmx, pmy - 0.056 * S, FLOOR_PATIO_Z + 0.18)),
                     Vector((pmx, pmy - 0.056 * S, zt - 0.18)), 0.014, 0.008, up=Vector((0, -1, 0)))

    # 6. Curved Front Wing Reveals & Glazing (Left Dining + Right Study)
    build_front_wing_glazing_and_reveals(bm_frame, bm_teal, bm_glass, bvh, side=-1)
    r_uxs, r_uys, _, _ = build_front_wing_glazing_and_reveals(bm_frame, bm_teal, bm_glass, bvh, side=1)

    # 7. Right-Wing Vertical Warm Cedar Brise-Soleil Louvers (scribed cleanly to shell!)
    build_right_cedar_louvers(bm_cedar, bm_frame, bvh, r_uxs, r_uys)

    # 8. Rear Panoramic Garden Window behind the Central Lounge
    build_rear_panoramic_window(bm_frame, bm_teal, bm_glass, bvh)

    for bm_t in (bm_teal, bm_frame, bm_glass, bm_cedar, bm_steel, bm_pilaster, bm_led):
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)

    return [
        v10.link_mesh("teal_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.5),
        v10.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        v10.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        v10.link_mesh("cedar_louvers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        v10.link_mesh("timber_pilasters", bm_pilaster, mats["soffit_wood"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        v10.link_mesh("pilaster_led_sconces", bm_led, mats["led_warm"], smooth=False, uv_scale=1.0),
        v10.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ], door_records


def build_interior_feature_millwork(shell_obj, mats):
    """Built-in warm oak wall wainscoting & backlit architectural bookcases inside the U-wings
    (matching the warm golden timber interior backdrop visible in patio_house-clean.png!)."""
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    bm_oak = bmesh.new()
    bm_led = bmesh.new()
    bm_frame = bmesh.new()

    def add_bookcase(cx, cy, yaw_deg, width, depth, height, shelves=5):
        """Architectural built-in oak bookcase with warm concealed top & shelf LED strips."""
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, FLOOR_INT_Z))
        # Back panel
        add_rounded_box(bm_oak, base + rot @ Vector((0.0, depth * 0.46, 0.5 * height)), (width, 0.032, height), rot)
        # Side & divider uprights
        for ux in (-0.5 * width + 0.02, -0.17 * width, 0.17 * width, 0.5 * width - 0.02):
            add_rounded_box(bm_oak, base + rot @ Vector((ux, 0.0, 0.5 * height)), (0.038, depth, height), rot)
        # Horizontal shelves + subtle warm under-shelf LED accent strips
        for s_idx in range(shelves + 1):
            zh = 0.04 + s_idx * (height - 0.08) / shelves
            add_rounded_box(bm_oak, base + rot @ Vector((0.0, 0.0, zh)), (width, depth, 0.036), rot)
            if 1 <= s_idx <= shelves:
                p0 = base + rot @ Vector((-0.46 * width, depth * 0.34, zh - 0.024))
                p1 = base + rot @ Vector(( 0.46 * width, depth * 0.34, zh - 0.024))
                v10.add_beam(bm_led, p0, p1, 0.008, 0.006)
        # Slim dark bronze kick plinth
        add_rounded_box(bm_frame, base + rot @ Vector((0.0, -0.02, 0.02)), (width - 0.02, depth - 0.06, 0.04), rot)

    S = SCALE
    # Build all 5 architectural backlit oak bookcases from shared BOOKCASE_SPECS
    for _label, cx, cy, yaw_deg, width, depth, height, shelves in BOOKCASE_SPECS:
        add_bookcase(cx, cy, yaw_deg, width, depth, height, shelves=shelves)

    # Continuous warm honey-oak curved interior wall wainscoting behind the dining credenza (170..202 deg).
    # Keep the study's sculpted white ceramic front curve cleanly exposed without an isolated short wall panel.
    for deg_lo, deg_hi, n_seg in ((170.0, 202.0, 12),):
        wall_secs = []
        for deg_s in np.linspace(deg_lo, deg_hi, n_seg):
            a = math.radians(deg_s)
            dx, dy = math.cos(a), math.sin(a)
            r_safe = []
            for z_p in (0.55 * S, 1.35 * S, 2.15 * S):
                h_w = bvh.ray_cast(Vector((OCULUS_CX + 5.2 * S * dx, OCULUS_CY + 5.2 * S * dy, z_p)), Vector((dx, dy, 0.0)), 4.8 * S)[0]
                if h_w is not None:
                    r_safe.append(math.hypot(h_w.x - OCULUS_CX, h_w.y - OCULUS_CY))
            if not r_safe:
                continue
            r_panel = min(r_safe) - 0.06
            p_in = Vector((OCULUS_CX + r_panel * dx, OCULUS_CY + r_panel * dy, 0.0))
            p_bk = Vector((OCULUS_CX + (r_panel + 0.045) * dx, OCULUS_CY + (r_panel + 0.045) * dy, 0.0))
            zt = ray_shell_z(bvh, p_in.x, p_in.y, 1.40 * S, 1.0, 4.2 * S)
            z_top = min(2.38 * S, (zt - 0.08) if zt is not None else (2.25 * S))
            wall_secs.append([
                p_in + Z_AXIS * FLOOR_INT_Z,
                p_bk + Z_AXIS * FLOOR_INT_Z,
                p_bk + Z_AXIS * z_top,
                p_in + Z_AXIS * z_top,
            ])
        if len(wall_secs) >= 3:
            joinery.sweep(bm_oak, wall_secs, loop=False, closed=True)

    for bm_t in (bm_oak, bm_led, bm_frame):
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)

    return [
        v10.link_mesh("interior_builtin_oak", bm_oak, mats["soffit_wood"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        v10.link_mesh("interior_shelf_leds", bm_led, mats["led_warm"], smooth=False, uv_scale=1.0),
        v10.link_mesh("interior_shelf_plinth", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Walkable Collision (`collision.json` + `walk_spec.json`) & Cycles UV1 Lightmap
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

    for name in ("entry_steps", "patio_stone_floor", "interior_oak_floor"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    S = SCALE
    # Also keep flat top patio threshold faces on Tripo_Carved_Shell walkable
    s_mesh = shell_obj.data
    s_mesh.calc_loop_triangles()
    for tri in s_mesh.loop_triangles:
        pts = [s_mesh.vertices[vi].co for vi in tri.vertices]
        c = (pts[0] + pts[1] + pts[2]) / 3.0
        n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
        if n.length > 1e-4:
            n.normalize()
            if n.z > 0.78 and 0.02 < c.z < (0.36 * S) and (-7.3 * S) < c.y < (3.6 * S) and (-7.4 * S) < c.x < (7.4 * S):
                walk_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    # Wall collision: closed glass, louvers, timber pilasters, built-in shelving, decimated shell (movable doors handled dynamically!)
    for name in ("architectural_glass", "cedar_louvers", "timber_pilasters", "interior_builtin_oak"):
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
    dec.ratio = min(1.0, 1500 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.55)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Emit walk_spec.json for @integrator-scale's check_batch_walk.py!
    # Smooth 3-step human-scale approach (risers <= 0.108 m) -> sunlit patio -> open lounge / dining / study bays.
    def sp(x, y, z):
        return [round(x * S, 3), round(y * S, 3), round(z, 3)]

    fl_p = FLOOR_PATIO_Z
    fl_i = FLOOR_INT_Z
    walk_spec = {
        "id": "patio_house",
        "routes": [
            {
                "name": "entry_patio_lounge_wings",
                "points": [
                    [ 0.00, -9.35, 0.155],    # Step 0 welcome apron tread (proud of 0.140 m city path)
                    [ 0.00, -8.65, 0.238],    # Step 1 middle tread
                    [ 0.00, -7.95, fl_p],     # Step 2 flush patio lip (0.322 m)
                    sp( 0.00, -4.50, fl_p),
                    sp( 0.30, -1.05, fl_p),
                    sp( 1.80,  1.80, fl_p),
                    sp( 1.90,  3.35, fl_i),   # dead-center through wide open lounge sliding doorway (bays 5-6)
                    sp( 1.90,  4.45, fl_i),   # inside central lounge
                    sp( 0.00,  4.75, fl_i),   # central lounge hearth
                    sp(-2.40,  4.55, fl_i),   # across lounge toward left wing
                    sp(-4.45,  4.45, fl_i),   # smoothly behind left timber pilaster
                    sp(-5.55,  3.55, fl_i),   # enter left dining wing
                    sp(-5.55,  0.20, fl_i),
                    sp(-5.40, -0.70, fl_i),   # line up dead-center with open dining bay 3
                    sp(-4.60, -0.70, fl_p),   # out through open dining sliding bay onto patio
                    sp(-2.20, -0.70, fl_p),
                    sp( 2.20, -2.23, fl_p),   # across sunlit patio toward open study bay 3
                    sp( 4.70, -2.23, fl_i),   # dead-center through open study sliding bay into right wing
                    sp( 5.60, -2.23, fl_i),   # inside right study wing behind louvers
                ],
            },
            {
                "name": "main_entry_door_to_lounge",
                "points": [
                    [ 0.00, -9.35, 0.155],
                    [ 0.00, -8.65, 0.238],
                    [ 0.00, -7.95, fl_p],
                    sp( 1.20, -3.50, fl_p),
                    [ 2.35, -0.85, fl_p],     # midpoint across open central patio (< 3.5 m leg)
                    sp( 2.85,  1.95, fl_p),
                    [ 3.45,  2.65, fl_p],     # approach main cedar entrance door from patio
                    [ 3.77,  3.46, fl_i],     # straight through opened hinged main cedar door (bay 7)!
                    [ 4.10,  4.40, fl_i],     # inside lounge foyer right behind entrance door
                    sp( 1.90,  4.45, fl_i),   # into central lounge
                ],
            },
        ],
        "door_checks": [
            {"name": "main_entry",         "from": [3.45, 2.65, fl_p], "to": [4.10, 4.30, fl_i]},
            {"name": "lounge_slide_left",  "from": [1.50, 3.10, fl_p], "to": [1.75, 4.70, fl_i]},
            {"name": "lounge_slide_right", "from": [2.55, 2.95, fl_p], "to": [2.85, 4.55, fl_i]},
            {"name": "dining_slide",       "from": [-3.90, -0.80, fl_p], "to": [-5.60, -0.80, fl_i]},
            {"name": "study_slide",        "from": [4.00, -2.56, fl_p], "to": [5.75, -2.56, fl_i]},
        ],
        "barriers": [
            {"name": "closed_left_glass",   "from": sp(-3.6, -3.8, fl_p), "to": sp(-5.6, -3.8, fl_i)},
            {"name": "closed_lounge_glass", "from": sp(-1.5,  2.6, fl_p), "to": sp(-1.5,  4.5, fl_i)},
            {"name": "closed_right_glass",  "from": sp( 3.7, -3.8, fl_p), "to": sp( 5.7, -3.8, fl_i)},
            {"name": "closed_rear_window",  "from": sp( 0.0,  6.2, fl_i), "to": sp( 0.0,  8.6, fl_i)},
            {"name": "outer_shell_left",    "from": sp(-6.5,  0.0, fl_i), "to": sp(-9.5,  0.0, fl_i)},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


def bake_patio_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 128):
    """Pack zero-conflict UVLightmap (UV1) and bake denoised + 32px-dilated Cycles GI
    (R=AO, G=SkyGI, B=sqrt(LampGI/2.5), A=255) under exclusive GPU lock."""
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

    bpy.ops.object.select_all(action="DESELECT")
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    # Keep LARGE continuous smooth charts (NEVER shatter Tripo_Carved_Shell with lightmap_pack!)
    bpy.ops.uv.smart_project(angle_limit=math.radians(42.0), margin_method="FRACTION",
                             island_margin=0.0025, area_weight=0.5, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

    from furnished_contacts import receivers

    def try_pack():
        bpy.ops.object.select_all(action="DESELECT")
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
        bpy.context.view_layer.objects.active = bake_objs[0]
        for shape, margin in [
            ("CONCAVE", 0.0022), ("CONCAVE", 0.0028),
            ("CONVEX", 0.0026), ("AABB", 0.0028),
            ("AABB", 0.0038),
        ]:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION",
                                    margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            conflicts = receivers(bake_objs, size)[3]
            print(f"UV1 packing {shape} {margin}: overlapping texels = {conflicts}", flush=True)
            if not conflicts:
                return f"{shape} {margin}"
        return None

    chosen_pack = try_pack()
    for fallback_deg in (30.0, 22.0, 16.0):
        if chosen_pack is not None:
            break
        # Only re-project specific objects that still have an internal self-overlap AFTER packing
        # using a tighter smart_project angle (NEVER lightmap_pack confetti on smooth shell!)
        for o in bake_objs:
            c_self = receivers([o], size)[3]
            if c_self > 0:
                print(f"UV1 post-pack self-overlap on {o.name}: {c_self} -> re-projecting at {fallback_deg:.0f} deg", flush=True)
                bpy.ops.object.select_all(action="DESELECT")
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
                bpy.ops.object.mode_set(mode="EDIT")
                bpy.ops.mesh.select_all(action="SELECT")
                bpy.ops.uv.smart_project(angle_limit=math.radians(fallback_deg), margin_method="FRACTION",
                                         island_margin=0.0035, area_weight=0.5, correct_aspect=True, scale_to_bounds=False)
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
        raise ValueError("UV1 charts still overlap on the lighting grid")
    bpy.context.scene["lighting_pack"] = chosen_pack

    # Acquire exclusive GPU lock ONLY for the Cycles OPTIX GPU bake!
    with gpu_lock("patio-house-bake"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=60.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = v10.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass",):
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

        print("BAKE 3/3: Cycles Warm Interior + Oculus LED Cove GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.40

        S = SCALE
        S2 = S * S
        bake_lights = []
        for lname, loc, energy, radius in [
            ("_BL_DiningC", (-6.05 * S, -1.75 * S, 2.55 * S), 260 * S2, 0.55),
            ("_BL_DiningB", (-6.15 * S,  1.20 * S, 2.55 * S), 180 * S2, 0.50),
            ("_BL_LoungeC", ( 0.00 * S,  5.35 * S, 2.65 * S), 360 * S2, 0.85),
            ("_BL_LoungeL", (-3.15 * S,  4.85 * S, 2.55 * S), 210 * S2, 0.55),
            ("_BL_LoungeR", ( 3.15 * S,  4.85 * S, 2.55 * S), 210 * S2, 0.55),
            ("_BL_StudyC",  ( 6.10 * S, -1.65 * S, 2.55 * S), 250 * S2, 0.55),
            ("_BL_StudyB",  ( 6.10 * S,  1.45 * S, 2.55 * S), 180 * S2, 0.50),
            ("_BL_PatioF",  ( 0.25 * S, -5.10 * S, 3.10 * S), 140 * S2, 0.70),
            ("_BL_PatioL",  (-3.50 * S, -1.00 * S, 2.65 * S), 120 * S2, 0.65),
            ("_BL_PatioR",  ( 3.60 * S, -1.00 * S, 2.80 * S), 120 * S2, 0.65),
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
    r2 = rgba.reshape(size // 2, 2, size // 2, 2, 4).mean(axis=(1, 3)).astype(np.uint8)
    prev_rgb = np.hstack([np.repeat(r2[:, :, k:k + 1], 3, axis=2) for k in range(3)])
    prev = np.concatenate([prev_rgb, np.full((*prev_rgb.shape[:2], 1), 255, dtype=np.uint8)], axis=2)
    v10.write_png(out_dir / "lightmap_preview.png", prev)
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
    mats = build_patio_materials(a.scans)

    shell, features = build_tripo_hollow_shell(a.tripo, mats)
    pv_objs, laminate = build_annular_pv_laminate(shell, features, mats)
    flr_objs = build_patio_floors_and_approach(shell, mats)
    sof_objs = build_timber_soffit_and_coves(shell, mats)
    ext_objs, door_records = build_exterior_kit_and_glazing(shell, mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    int_objs = build_interior_feature_millwork(shell, mats)

    # IMPORTANT: Keep `solar_pv_arrays` immediately before `solar_pv_frames` in scene/GLB order!
    all_objs = [shell, *pv_objs, *flr_objs, *sof_objs, *ext_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "patio_house"
        print(f"  Part {o.name:26s}: {t:6d} tris", flush=True)
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f"TRIPO-ARCH patio_house: {len(all_objs)} parts, {total_tris} tris, bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()}", flush=True)

    if total_tris >= 60000:
        raise ValueError(f"Fitted architecture exceeds the LOD0 budget ({total_tris} >= 60000)")

    col_path = export_walkable_collision(shell, a.out)
    lm_path = bake_patio_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples) if a.bake else None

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
        "id": "patio_house",
        "kind": "house",
        "floors": 1,
        "backend": "Tripo H3.1 HD OpenVDB hollow shell + CAD architectural millwork + CC0 instanced prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": v10.sha256_file(a.tripo),
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], 0.0]],
            "approach_clear": True,
            "parts": {"door": 1, "threshold": 1, "handle": 2},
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
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            "build_patio_house.py": v10.sha256_file(Path(__file__)),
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
