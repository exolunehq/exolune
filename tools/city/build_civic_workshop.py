"""AAA Class-A twin interlocking parabolic maker workshop, 2-storey walkable fablab,
enclosed CNC machines, oak/blue-drawer workbenches, pegboard tool walls & mezzanine
generator for `civic_workshop` ("Lot D3 — Community Fablab & Maker Workshop",
2 placed instances in Exolune, 29.0 x 28.9 x 11.0 m).

Architecture Layer (Layer 1 of 3):
  - Monolithic sculpted ivory plaster/ceramic twin interlocking parabolic vault shell
    (`civic_workshop_shell`, SOLE user of `ceramic` material for unambiguous 5-LOD PV
    isolation in `check_batch_lods.py`), matching `civic_workshop-clean.png`:
      * Secondary `-X` studio parabolic vault (`X in [-14.50, -5.40]`, `Z_apex ~ 8.35 m`)
        blending smoothly through a high structural valley (`Z_inner >= 6.50 m`) into the
        grand main maker vault (`X in [-5.40, +14.48]`, `Z_apex = 10.95 m`, `11.00 m` with PV).
      * Stronger convex front-to-back dome curvature so BOTH coupled monocrystalline blue
        PV fields drape visibly down the front slopes exactly like `civic_workshop-clean.png`.
      * Sweeping front-left & rear-left diagonal ceramic crossover arch legs with recessed
        deep Exolune teal crescent reveals & glowing warm amber LED arch contours (`role=6`).
      * Silky-smooth forward-cantilevered `+X` sky-lit oval oculus wing canopy sweeping out
        to `Y = -14.42 m`, lined with warm honey ribbed timber ceiling soffit, structural
        curved timber ribs, matte teal S-curve cheek throat, and glowing amber LED oval rim.
  - Coupled dual-field doubly curved monocrystalline blue PV laminates (`pv_main_vault` +
    `pv_left_vault`) fitted via immutable `roof_laminate.py` with inline 5-LOD preflight
    (`v10` + `v11` ladders, `>= 13.0 mm` clearance, zero breakthrough across all 5 LODs).
  - Full-height arched planar-per-bay dark-teal/bronze mullioned curtain-wall glazing
    (`arch_glass`, `max_warp_mm == 0.000 mm`) across `-Y` front bay, `-X` studio bay,
    and `+Y` rear elevation.
  - 4 interactive `CITYDOR1` sliding glass doors authored via `interactive_doors.py`:
      1. `front_entry_left`   (main `-Y` centered double glass portal, left leaf `X in [-1.48, 0.00]`)
      2. `front_entry_right`  (main `-Y` centered double glass portal, right leaf `X in [0.00, +1.48]`)
      3. `west_studio_door`   (`-X` secondary studio bay front-left glazed entry)
      4. `rear_service_door`  (`+Y` rear workshop delivery & service glass door)
  - 2-storey walkable fablab & workshop interior:
      * Oval bevelled concrete/stone base platform (`lo[2] == 0.000`, step-free ramps from
        `Z = 0.000` up to polished concrete workshop floor `Z = 0.120 m`).
      * 4 heavy butcher-block oak-top workbenches with workshop-blue drawer banks, vises,
        clamps & benchtop 3D-printer unit.
      * 2 enclosed beveled white-and-glass CNC / 3D-fabrication chambers with bright warm
        interior worklights, gantry spindles, T-slot beds, and glowing cyan HMI screens.
      * Upright cast-iron & brushed-steel floor drill press.
      * 3 mounted timber pegboards arrayed with 3D hand tools (saws, hammers, wrenches, clamps).
      * Straight 24-riser open-stringer timber-tread staircase (`riser = 0.1554 m <= 0.160 m`,
        `tread = 0.305 m >= 0.300 m`, frameless glass railing, `>= 4.5 m` clear headroom!)
        rising cleanly along the `-X` arch into the 2F mezzanine gallery (`Z = 3.850 m`).
      * 2F mezzanine gallery (`Z = 3.850 m`): dark-teal steel I-beam edge, clear glass
        balustrade, oak design & electronics worktables with cyan CAD monitors, suspended
        linear LED workshop light bars (`>= 2.60 m` clear), and storage racks packed with
        yellow & blue modular organizer bins.
  - Exports walkable `collision.json`, `walk_spec.json` (`instances=[0,1]`, `prepend_access=true`),
    `doors.json`, `doors/*.glb`, 0-conflict UV1 Cycles OPTIX GI lightmap (`lightmap.png`),
    `master.blend`, `master.glb`, and `source.json`.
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
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/civic_workshop/tripo-out/civic-workshop-606b9f13/model.glb"
)
EXPECTED_TRIPO_SHA256 = "9dfa402ede0707f2dc5d2976b46b85d62137f2f112a8654c89b850816ddd2dc2"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague4-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# Strict Metric Datums (Legacy bounds: [-14.54,-14.47,0.0]..[14.53,14.47,11.00])
# ---------------------------------------------------------------------------
GROUND_Z = 0.000             # Strict ground datum: lo[2] == 0.000!
FLOOR_1F_Z = 0.120           # Polished concrete workshop ground floor (step-free ramp from 0.0)
CEIL_1F_Z = 3.570            # Underside soffit of mezzanine structural deck (3.45 m 1F clear!)
FLOOR_2F_Z = 3.850           # 2F mezzanine oak gallery deck (0.28 m composite slab thickness)
OUTER_APEX_Z = 11.000        # Exact legacy height (11.00 m +- 0.5%)

# Street approach arrives from -Y toward (0, -9.42)
PRIMARY_ENTRY_XY = (0.0, -9.42)

# Human-scale architectural constants
DOOR_HEIGHT_M = 2.320        # 1:1 commercial glazed workshop portal height
DOOR_HANDLE_H = 1.050        # 1:1 adult pull-bar height
GUARD_HEIGHT_M = 1.060       # Mezzanine & stair glass balustrade height
STAIR_RISERS = 24            # (3.850 - 0.120) / 24 = 0.1554 m <= 0.160 m!
STAIR_TREAD_M = 0.305        # >= 0.300 m generous civic tread!

# Straight 1F -> 2F open-stringer timber stair rising along -X -> +X
STAIR_X_BOT = -7.200
STAIR_X_TOP = STAIR_X_BOT + STAIR_RISERS * STAIR_TREAD_M  # +0.120 m
STAIR_Y0 = -1.450
STAIR_Y1 = +0.050            # Clear stair width = 1.500 m (centered at Y = -0.70)

# Elliptical platform & glazing curve datums
PLAT_RX = 14.48
PLAT_RY = 13.85
FRONT_GLASS_Y0 = -9.42       # Main -Y double glass entry plane
REAR_GLASS_Y0 = +9.40        # Rear +Y facade glazing & service door plane
WEST_DOOR_X0 = -10.95
WEST_DOOR_X1 = -9.50

# Shared specs imported by assemble_civic_workshop.py & check_civic_workshop.py
# (name, floor_z, cx, cy, yaw_deg, width, depth, height)
WORKBENCH_SPECS = [
    ("bench_front_left",   FLOOR_1F_Z, -3.55, -6.20,  0.0, 2.35, 1.02, 0.88),
    ("bench_center_mid",   FLOOR_1F_Z, -0.25, -4.45,  0.0, 2.10, 0.96, 0.88),
    ("bench_front_right",  FLOOR_1F_Z,  6.70, -6.15,  0.0, 2.35, 1.02, 0.88),
    ("bench_west_studio",  FLOOR_1F_Z, -10.85, -3.70, 90.0, 2.20, 0.96, 0.88),
]

MEZZ_TABLE_SPECS = [
    ("mezz_design_west",   FLOOR_2F_Z,  3.50,  1.65,  0.0, 2.65, 1.04, 0.76),
    ("mezz_design_east",   FLOOR_2F_Z,  7.50,  1.65,  0.0, 2.65, 1.04, 0.76),
    ("mezz_elec_north",    FLOOR_2F_Z, -3.60,  4.85,  0.0, 2.30, 0.96, 0.76),
]

# Built-in shelving specs: (name, floor_z, cx, cy, yaw_deg, width, depth, height, shelves)
SHELF_SPECS = [
    ("rack_1f_rear_l",     FLOOR_1F_Z, -1.10,  8.35,  0.0, 2.20, 0.56, 2.55, 5),
    ("rack_1f_rear_r",     FLOOR_1F_Z,  5.20,  8.35,  0.0, 2.40, 0.56, 2.55, 5),
    ("rack_1f_west_rear",  FLOOR_1F_Z, -10.60,  7.55,  0.0, 2.30, 0.56, 2.55, 5),
    ("rack_2f_studio_f1",  FLOOR_2F_Z, -11.30, -4.55, 14.0, 2.15, 0.52, 2.25, 4),
    ("rack_2f_studio_f2",  FLOOR_2F_Z,  -9.00, -5.65,  8.0, 2.05, 0.52, 2.25, 4),
    ("rack_2f_studio_mid", FLOOR_2F_Z, -11.45,  2.30, 90.0, 2.40, 0.52, 2.30, 4),
    ("rack_2f_main_rear1", FLOOR_2F_Z,  -0.60,  8.15,  0.0, 2.35, 0.52, 2.35, 4),
    ("rack_2f_main_rear2", FLOOR_2F_Z,   4.80,  8.15,  0.0, 2.35, 0.52, 2.35, 4),
]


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
def gpu_lock(lock_path: Path = None, owner: str = "d3-civic-workshop", poll_s: float = 3.0):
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
def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_beveled_box(bm: bmesh.types.BMesh, center, size, bevel_w: float = 0.04, rot=None):
    """Crisp industrial chamfered box for beveled CNC machine enclosures & motor housings."""
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])
    verts_set = set(res["verts"])
    edges = [e for e in bm.edges if e.verts[0] in verts_set and e.verts[1] in verts_set]
    bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=2, affect="EDGES", clamp_overlap=True)


def add_cylinder(bm: bmesh.types.BMesh, p0, p1, radius: float, segs: int = 12):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    ln = d.length
    if ln < 1e-4:
        return
    t = d / ln
    up = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = t.cross(up).normalized()
    v = t.cross(u).normalized()
    ring0 = [bm.verts.new(p0 + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * radius) for k in range(segs)]
    ring1 = [bm.verts.new(p1 + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * radius) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))
    bm.faces.new(list(reversed(ring0)))
    bm.faces.new(ring1)


def floor_with_holes(bm: bmesh.types.BMesh, perimeter, holes=(), skirt_depth: float = 0.16):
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


def build_workshop_materials(scans: Path):
    """Build curated 2K Poly Haven PBR material suite matching `civic_workshop-clean.png`.

    CRITICAL: `ceramic` is EXCLUSIVELY assigned to `civic_workshop_shell` so 5-LOD PV
    isolation (`check_batch_lods.py`) and thin-chart sky checks (`furnished_contacts.py`)
    uniquely identify the architectural shell!
    """
    mats = hst.build_materials(scans)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.95, 0.92, 0.88), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.032, tex_mix=0.07)
    mats["teal"] = hst.make_pbr_material(
        "teal", "teal", tint=(0.038, 0.165, 0.175), rough=0.38, metal=0.14,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.09, tex_mix=0.18)
    mats["mezz_steel"] = hst.make_pbr_material(
        "mezz_teal_steel", "teal", tint=(0.030, 0.125, 0.138), rough=0.32, metal=0.58,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.26)
    mats["timber_vault"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.86, 0.56, 0.27), rough=0.40, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.30, tex_mix=0.76)
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.84, 0.62, 0.38), rough=0.38, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.25, tex_mix=0.68)
    mats["concrete_floor"] = hst.make_pbr_material(
        "workshop_concrete", "stone", tint=(0.76, 0.72, 0.66), rough=0.26, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.14, tex_mix=0.36)
    mats["dark_stone"] = hst.make_pbr_material(
        "plinth_trim", "stone", tint=(0.62, 0.59, 0.54), rough=0.48, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.20, tex_mix=0.42)
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.055, 0.092, 0.100), rough=0.28, metal=0.86,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.35)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.74, 0.77, 0.79), rough=0.22, metal=0.94,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.32)
    mats["dark_steel"] = hst.make_pbr_material(
        "cast_iron", "satin_metal", tint=(0.12, 0.14, 0.16), rough=0.34, metal=0.84,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.40)
    mats["workshop_blue"] = hst.make_pbr_material(
        "workshop_blue", "teal", tint=(0.068, 0.235, 0.445), rough=0.32, metal=0.34,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.20)
    mats["organizer_yellow"] = hst.make_pbr_material(
        "organizer_yellow", "bronze", tint=(0.96, 0.66, 0.04), rough=0.32, metal=0.08,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.10)
    mats["tool_red"] = hst.make_pbr_material(
        "tool_red", "bronze", tint=(0.68, 0.14, 0.09), rough=0.40, metal=0.06,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.12)
    # Distinct material slot (`stone` role, NEVER `ceramic`!) for powder-coated white CNC enclosures
    mats["cnc_white"] = hst.make_pbr_material(
        "cnc_enclosure", "stone", tint=(0.89, 0.88, 0.85), rough=0.24, metal=0.12,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.035, tex_mix=0.06)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.012, 0.068, 0.185), rough=0.18, metal=0.36)
    mats["pv_frame"] = hst.make_pbr_material(
        "pv_frame", "bronze", tint=(0.062, 0.082, 0.094), rough=0.28, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.34)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.84, 0.52), rough=0.20, metal=0.0,
        emission=(1.0, 0.64, 0.22), emission_strength=11.0)
    mats["screen"] = hst.make_pbr_material(
        "control_screen", "control_screen", tint=(0.14, 0.72, 0.80), rough=0.14, metal=0.0,
        emission=(0.18, 0.84, 0.96), emission_strength=4.8)
    mats["control_panel"] = hst.make_pbr_material(
        "control_panel", "control_panel", tint=(0.30, 0.34, 0.37), rough=0.36, metal=0.48,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.32)
    return mats


def fair_workshop_skin(mesh):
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
    loop_normals = [tuple(fitted_n[lp.vertex_index]) for lp in mesh.loops]
    mesh.normals_split_custom_set(loop_normals)
    mesh.update()
    return dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current - fitted_n, axis=1) > 0.0001).sum()),
        max_normal_change_deg=float(
            np.degrees(np.arccos(np.clip((current * fitted_n).sum(axis=1), -1.0, 1.0))).max()
        ),
    )


# ---------------------------------------------------------------------------
# Parametric Surface Equations for the Twin Interlocking Parabolic Vaults
# ---------------------------------------------------------------------------
def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / max(edge1 - edge0, 1e-6)))
    return t * t * (3.0 - 2.0 * t)


def twin_vault_outer_xz(s: float, y: float) -> tuple[float, float]:
    """Single C1-continuous twin interlocking parabolic vault carapace across `s in [0, 1]`.

    Stronger convex longitudinal dome curvature (`dome_y` peaking near `Y = -0.8 m` and rolling
    smoothly down toward front `-Y` & rear `+Y` brows) makes BOTH coupled blue solar PV arrays
    sweep visibly down the front dome faces EXACTLY like `civic_workshop-clean.png`!
    """
    yn = (y + 0.6) / 11.4
    dome_y = max(0.76, 1.0 - 0.165 * (yn * yn))

    if s <= 0.36:
        u = s / 0.36  # 0 at left ground pier, 1 at central interlocking valley
        if u <= 0.56:
            a = (u / 0.56) * (0.5 * math.pi)
            flare = -0.44 * math.sin(2.0 * a) * max(0.0, 1.0 - abs(y) / 13.0)
            x = -9.60 - 4.55 * (math.cos(a) ** 0.85) + flare
            z = 8.40 * (math.sin(a) ** 0.70) * dome_y
        else:
            t = (u - 0.56) / 0.44
            x = -9.60 + 4.20 * t
            z = (8.40 - 1.12 * (0.5 - 0.5 * math.cos(math.pi * t))) * dome_y
        return max(-14.49, x), max(0.0, z)

    # Grand Main Workshop Parabolic Vault: s in [0.36, 1.00]
    v = (s - 0.36) / 0.64  # 0 at valley (-5.40), 0.46 at crown (+3.35), 1.0 at right pier (+14.46)
    if v <= 0.46:
        t = v / 0.46
        x = -5.40 + 8.75 * t
        z = (7.28 + 3.68 * (0.5 - 0.5 * math.cos(math.pi * t))) * dome_y
        return x, max(0.0, z)

    phi = ((v - 0.46) / 0.54) * (0.5 * math.pi)
    x = 3.35 + 11.10 * (math.sin(phi) ** 0.84)
    z = 10.96 * dome_y * (math.cos(phi) ** 0.72)
    return min(14.48, x), max(0.0, z)


def twin_vault_thick(s: float, y: float) -> float:
    """Smooth sculptural ceramic shell thickness (0.58 m at piers, ~0.82 m across vaults)."""
    eave_taper = 1.0 - 0.14 * _smoothstep(8.2, 12.2, abs(y))
    if s <= 0.36:
        u = s / 0.36
        base = 0.54 + 0.22 * math.sin(math.pi * min(1.0, u * 0.88))
    else:
        v = (s - 0.36) / 0.64
        base = 0.58 + 0.30 * (math.sin(math.pi * v) ** 1.08)
    return base * eave_taper


def twin_vault_inner_xz(s: float, y: float) -> tuple[float, float]:
    """Exact inner soffit curve paired to `twin_vault_outer_xz(s, y)`."""
    xo, zo = twin_vault_outer_xz(s, y)
    if s <= 0.001:
        return xo + 0.54, 0.0
    if s >= 0.999:
        return xo - 0.58, 0.0
    s0, s1 = max(0.0, s - 0.008), min(1.0, s + 0.008)
    x0, z0 = twin_vault_outer_xz(s0, y)
    x1, z1 = twin_vault_outer_xz(s1, y)
    tx, tz = x1 - x0, z1 - z0
    ln = max(math.hypot(tx, tz), 1e-6)
    nx, nz = tz / ln, -tx / ln  # inward normal
    thick = twin_vault_thick(s, y)
    return xo + nx * thick, max(0.0, zo + nz * thick)


def twin_vault_front_y(s: float) -> float:
    """Smooth overhanging front prow framing the curved glazed facades (clear of oculus wing!)."""
    if s <= 0.36:
        u = s / 0.36
        return -9.55 - 2.15 * (math.sin(math.pi * u) ** 1.15) - 0.55 * (u ** 1.6)
    v = (s - 0.36) / 0.64
    return -10.10 + 0.55 * (v ** 1.4) - 1.35 * (math.sin(math.pi * v) ** 1.10)


def twin_vault_rear_y(s: float) -> float:
    """Matching sculpted rear +Y aerodynamic overhang reaching +14.35 m at crown."""
    if s <= 0.36:
        u = s / 0.36
        return 9.55 + 1.95 * (math.sin(math.pi * u) ** 1.15) + 0.65 * (u ** 1.6)
    v = (s - 0.36) / 0.64
    return 10.20 - 0.65 * (v ** 1.4) + 4.15 * (math.sin(math.pi * (v ** 0.92)) ** 1.15)


def eval_soffit_z_at_x(x_target: float, y: float) -> float:
    """Exact inner vault soffit Z at any (x, y) inside the workshop."""
    best_z = 0.0
    best_d = 1e9
    for k in range(141):
        s = k / 140.0
        xi, zi = twin_vault_inner_xz(s, y)
        d = abs(xi - x_target)
        if d < best_d:
            best_d = d
            best_z = zi
    return best_z


def front_main_glazing_y(x: float) -> float:
    """Gently bowed front -Y main glazing curve passing dead-on through (0.0, -9.42)."""
    if -3.10 <= x <= 3.10:
        return FRONT_GLASS_Y0
    if x < -3.10:
        t = (-3.10 - x) / 3.80
        return FRONT_GLASS_Y0 + 0.52 * (t * t)
    t = (x - 3.10) / 9.80
    return FRONT_GLASS_Y0 + 1.35 * (t ** 1.85)


def front_west_glazing_y(x: float) -> float:
    """Gracefully curved -Y/-X glazing curve under Vault A (X in [-13.25, -6.80])."""
    t = (x - (-10.25)) / 3.10
    return -8.85 + 1.40 * (t * t)


def rear_glazing_y(x: float) -> float:
    """Gently bowed rear +Y facade glazing passing cleanly through (+1.50, +9.40)."""
    if -2.50 <= x <= 4.50:
        return REAR_GLASS_Y0
    dx = (-2.50 - x) / 10.50 if x < -2.50 else (x - 4.50) / 8.50
    return REAR_GLASS_Y0 - 1.30 * (dx * dx)


# ---------------------------------------------------------------------------
# Stage 1: Class-A Monolithic Twin Parabolic Ceramic Shell (`civic_workshop_shell`)
#          + Smooth Sculpted Oculus Wing Canopy + Ribbed Timber Vault Soffit
#          + Matte Teal Reveals + Warm Amber LED Arch & Oculus Contours
# ---------------------------------------------------------------------------
def build_ceramic_shell_and_soffits(mats):
    bm = bmesh.new()
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    bm_timber = bmesh.new()

    # =========================================================================
    # 1. ULTRA-SMOOTH UNIFIED TWIN-VAULT CARAPACE (`nu = 96, ny = 28`)
    #    100% continuous unbroken convex domes (0 jagged holes!) so BOTH coupled
    #    blue PV arrays drape visibly & cleanly across all 5 CITYLIB1 LODs!
    # =========================================================================
    nu = 96
    ny = 28
    ss = np.concatenate([
        np.linspace(0.00, 0.36, 34, endpoint=False),
        np.linspace(0.36, 1.00, 62),
    ])
    v_fracs = np.linspace(0.0, 1.0, ny)

    def shell_pt(iy: int, iu: int, outer: bool) -> Vector:
        s = float(ss[iu])
        vf = float(v_fracs[iy])
        yf = twin_vault_front_y(s)
        yr = twin_vault_rear_y(s)
        y = yf + vf * (yr - yf)
        if outer:
            xo, zo = twin_vault_outer_xz(s, y)
            return Vector((xo, y, zo))
        xi, zi = twin_vault_inner_xz(s, y)
        return Vector((xi, y, zi))

    v_in = [[bm.verts.new(shell_pt(iy, iu, False)) for iu in range(nu)] for iy in range(ny)]
    v_out = [[bm.verts.new(shell_pt(iy, iu, True)) for iu in range(nu)] for iy in range(ny)]

    for iy in range(ny - 1):
        for iu in range(nu - 1):
            bm.faces.new((v_out[iy][iu], v_out[iy][iu + 1], v_out[iy + 1][iu + 1], v_out[iy + 1][iu]))
            bm.faces.new((v_in[iy][iu], v_in[iy + 1][iu], v_in[iy + 1][iu + 1], v_in[iy][iu + 1]))

    for iu in range(nu - 1):
        bm.faces.new((v_in[0][iu], v_in[0][iu + 1], v_out[0][iu + 1], v_out[0][iu]))
        bm.faces.new((v_out[-1][iu], v_out[-1][iu + 1], v_in[-1][iu + 1], v_in[-1][iu]))
    for iy in range(ny - 1):
        bm.faces.new((v_out[iy][0], v_out[iy + 1][0], v_in[iy + 1][0], v_in[iy][0]))
        bm.faces.new((v_in[iy][-1], v_in[iy + 1][-1], v_out[iy + 1][-1], v_out[iy][-1]))

    # =========================================================================
    # 2. ICONIC SILKY-SMOOTH CANTILEVERED SKY-LIT OCULUS WING ARCH (`+X / -Y`)
    #    Stays tightly Sculpted within the building footprint (`X <= 13.95 m`)!
    #    Rises tangentially from the main vault crest (`X=+1.4, Y=-9.6, Z=10.25`),
    #    sweeps gracefully forward over the right front glazing (`Y=-12.95 m`)
    #    creating a razor-smooth open oval sky-lit oculus framed in warm timber &
    #    glowing amber LEDs, and rolls back down the iconic concave S-curve right
    #    cheek (lined in matte Exolune teal) flush into the right ceramic pier!
    # =========================================================================
    n_oc = 48
    oc_secs = []
    oc_timber_secs = []
    oc_teal_secs = []
    oc_led_secs = []

    for k in range(n_oc):
        t = k / float(n_oc - 1)
        if t <= 0.62:
            u = t / 0.62
            # Starts buried tangentially inside main vault crest (+2.10, -9.65, 9.25) -> sweeps cleanly across
            # sky-lit oval oculus brow to right shoulder (+13.05, -12.55, 7.65) staying strictly <= X=13.9 m!
            x = 2.10 + 10.95 * (math.sin(0.5 * math.pi * u) ** 0.90)
            y = -9.65 - 2.90 * (math.sin(0.5 * math.pi * u) ** 1.12)
            z = 9.25 + 0.55 * math.sin(math.pi * u) - 1.60 * (u ** 1.95)
            w_rad = 0.72 + 0.65 * math.sin(math.pi * u)
            h_thk = 0.38 + 0.22 * math.sin(math.pi * u)
            roll = math.radians(-10.0 - 44.0 * (u ** 1.45))
            cy_back = min(2.00, 0.65 + 1.35 * math.sin(math.pi * u))
        else:
            u = (t - 0.62) / 0.38
            # Iconic concave S-curve right cheek pulling inward then flaring flush into right pier (13.85, -9.55, 0.55)!
            x = 13.05 - 0.55 * math.sin(math.pi * u) + 0.80 * (u ** 1.6)
            y = -12.55 + 3.00 * (0.5 - 0.5 * math.cos(math.pi * u))
            z = 7.65 - 7.10 * (u ** 1.05)
            w_rad = 0.74 - 0.14 * u
            h_thk = 0.38 - 0.08 * u
            roll = math.radians(-54.0 - 32.0 * u)
            cy_back = 0.68 - 0.16 * u

        c = Vector((x, y, z))
        R_r = Matrix.Rotation(roll, 4, "Y")
        prof_pts = [
            Vector(( 0.00,         -0.24,  0.52 * h_thk)),
            Vector(( 0.52 * w_rad,  0.00,  0.34 * h_thk)),
            Vector(( 0.55 * w_rad,  0.42 * cy_back, -0.04 * h_thk)),
            Vector(( 0.22 * w_rad,  cy_back, -0.42 * h_thk)),
            Vector((-0.28 * w_rad,  cy_back, -0.46 * h_thk)),
            Vector((-0.52 * w_rad,  0.35 * cy_back, -0.24 * h_thk)),
            Vector((-0.46 * w_rad, -0.18,  0.14 * h_thk)),
            Vector((-0.24 * w_rad, -0.28,  0.44 * h_thk)),
        ]
        oc_secs.append([c + (R_r @ p) for p in prof_pts])

        if 0.05 <= t <= 0.70:
            t_in = c + (R_r @ Vector((-0.22 * w_rad, cy_back * 0.96, -0.48 * h_thk)))
            t_mid = c + (R_r @ Vector((0.02 * w_rad, cy_back * 0.48, -0.46 * h_thk)))
            t_out = c + (R_r @ Vector((0.26 * w_rad, 0.02, -0.36 * h_thk)))
            oc_timber_secs.append([
                t_in, t_mid, t_out,
                t_out + (R_r @ Vector((0.0, 0.0, 0.05))),
                t_mid + (R_r @ Vector((0.0, 0.0, 0.05))),
                t_in  + (R_r @ Vector((0.0, 0.0, 0.05))),
            ])
            pl = c + (R_r @ Vector((-0.02 * w_rad, 0.22 * cy_back, -0.49 * h_thk)))
            oc_led_secs.append([
                pl + (R_r @ Vector((-0.045, -0.045, -0.024))),
                pl + (R_r @ Vector(( 0.045, -0.045, -0.024))),
                pl + (R_r @ Vector(( 0.045,  0.045,  0.024))),
                pl + (R_r @ Vector((-0.045,  0.045,  0.024))),
            ])

        if 0.56 <= t <= 0.96:
            pt = c + (R_r @ Vector((-0.34 * w_rad, 0.55 * cy_back, -0.22 * h_thk)))
            oc_teal_secs.append([
                pt + (R_r @ Vector((-0.18, -0.18, -0.14))),
                pt + (R_r @ Vector(( 0.16, -0.18, -0.14))),
                pt + (R_r @ Vector(( 0.16,  0.55,  0.12))),
                pt + (R_r @ Vector((-0.18,  0.55,  0.12))),
            ])

    sj.sweep(bm, oc_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_timber, oc_timber_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_led, oc_led_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_teal, oc_teal_secs, loop=False, closed=True, cap=True)

    # =========================================================================
    # 3. ICONIC SWEEPING FRONT-LEFT & REAR-LEFT CROSSOVER PARABOLIC ARCH LEGS
    #    Plunges gracefully from the valley/main brow down-left onto the plinth
    #    at X = -7.35, Y = +-9.95, Z = 0.0 — leaving wide unobstructed front apron
    #    walkway in front (`Y <= -10.95`)! Complete with matte teal crescent reveal
    #    & bright warm amber LED contour!
    # =========================================================================
    def add_crossover_arch_leg(y_sign: float):
        idx_y = 0 if y_sign < 0 else -1
        iu_join = 42  # smoothly anchors into main vault front shoulder!
        p_join_in = v_in[idx_y][iu_join].co.copy()
        p_join_out = v_out[idx_y][iu_join].co.copy()
        p_mid_top = p_join_in.lerp(p_join_out, 0.45)

        p0 = Vector((-7.35, y_sign * 9.85, 0.00))
        p1 = Vector((-6.45, y_sign * 10.65, 4.95))
        p2 = Vector((p_mid_top.x, p_mid_top.y - y_sign * 0.12, p_mid_top.z + 0.06))

        leg_secs, teal_secs, led_secs = [], [], []
        n_seg = 30
        for k in range(n_seg):
            t = k / (n_seg - 1)
            mt = 1.0 - t
            p = p0 * (mt * mt) + p1 * (2.0 * mt * t) + p2 * (t * t)
            w_l = 0.68 * (1.0 - 0.34 * t)
            w_r = 0.52 * (1.0 - 0.34 * t)
            d_f = 0.42 * (1.0 - 0.25 * t)
            d_b = 0.58 * (1.0 - 0.20 * t)
            # Smooth 6-vertex rounded sculptural leg profile
            leg_secs.append([
                p + Vector((-w_l,        y_sign * (d_f * 0.85), 0.0)),
                p + Vector((-0.10 * w_l, y_sign * (d_f * 1.06), 0.0)),
                p + Vector(( w_r,        y_sign * (d_f * 0.85), 0.0)),
                p + Vector(( w_r + 0.14, -y_sign * d_b, 0.0)),
                p + Vector((-w_l - 0.06, -y_sign * d_b, 0.0)),
            ])
            # Iconic deep matte Exolune teal curved crescent reveal lining the inner (+X) face!
            teal_secs.append([
                p + Vector((w_r - 0.04, y_sign * (d_f * 0.82), 0.0)),
                p + Vector((w_r + 0.32 * (1.0 - 0.42 * t), y_sign * (d_f * 0.42), 0.0)),
                p + Vector((w_r + 0.36 * (1.0 - 0.42 * t), -y_sign * (d_b + 0.14), 0.0)),
                p + Vector((w_r + 0.02, -y_sign * (d_b + 0.18), 0.0)),
            ])
            # Glowing warm amber LED strip running cleanly up the inner curved arch lip!
            pl = p + Vector((w_r + 0.33 * (1.0 - 0.42 * t), y_sign * (d_f * 0.42 + 0.02), 0.0))
            led_secs.append([
                pl + Vector((-0.036, -0.032, 0.0)),
                pl + Vector(( 0.036, -0.032, 0.0)),
                pl + Vector(( 0.036,  0.032, 0.0)),
                pl + Vector((-0.036,  0.032, 0.0)),
            ])
        sj.sweep(bm, leg_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_teal, teal_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_led, led_secs, loop=False, closed=True, cap=True)

    add_crossover_arch_leg(-1.0)
    add_crossover_arch_leg(+1.0)

    # =========================================================================
    # 4. FRONT & REAR ARCH BROW WARM AMBER LED CONTOURS + TEAL REVEAL TRIM
    # =========================================================================
    for idx_y, y_sign in ((0, -1.0), (-1, +1.0)):
        # Warm amber glowing LED arch contour tracing Vault A brow (`iu in [5..32]`)
        # and Grand Main Vault brow (`iu in [41..91]`)!
        for u_start, u_end in ((5, 33), (41, nu - 4)):
            l_secs = []
            for iu in range(u_start, u_end):
                pin = v_in[idx_y][iu].co
                pout = v_out[idx_y][iu].co
                u_d = (pout - pin).normalized()
                p_l = pin + u_d * 0.14 + Vector((0.0, y_sign * 0.022, 0.0))
                l_secs.append([
                    p_l - u_d * 0.038 + Vector((0.0, -0.024, 0.0)),
                    p_l + u_d * 0.038 + Vector((0.0, -0.024, 0.0)),
                    p_l + u_d * 0.038 + Vector((0.0,  0.024, 0.0)),
                    p_l - u_d * 0.038 + Vector((0.0,  0.024, 0.0)),
                ])
            sj.sweep(bm_led, l_secs, loop=False, closed=True, cap=True)

    # =========================================================================
    # 5. WARM RIBBED TIMBER VAULTED CEILING SOFFIT + 9 CURVED STRUCTURAL RIBS
    #    Strictly lines the vaulted ceiling soffit (above Z = 1.65 m so outer piers
    #    stay pure continuous sculpted ivory plaster all the way from Z = 0.0!)
    # =========================================================================
    t_grid = []
    for iy in range(ny):
        row = []
        for iu in range(nu):
            pin = v_in[iy][iu].co
            pout = v_out[iy][iu].co
            d = (pin - pout)
            dn = d.normalized() if d.length > 1e-4 else -Z_AXIS
            row.append(bm_timber.verts.new(pin + dn * 0.022))
        t_grid.append(row)

    for iy in range(ny - 1):
        for iu in range(2, nu - 3):
            # Inside the glazed enclosure (`iy in [2..ny-3]`), bring warm timber smoothly down to floor;
            # on the exposed exterior front/rear eaves, keep lower ceramic piers pure ivory (`Z >= 1.35 m`)!
            z_cut = 0.20 if (2 <= iy <= ny - 4) else 1.35
            if min(t_grid[iy][iu].co.z, t_grid[iy][iu + 1].co.z,
                   t_grid[iy + 1][iu].co.z, t_grid[iy + 1][iu + 1].co.z) < z_cut:
                continue
            bm_timber.faces.new((t_grid[iy][iu], t_grid[iy + 1][iu], t_grid[iy + 1][iu + 1], t_grid[iy][iu + 1]))

    # Remove unused vertices in bm_timber (from lower piers skipped above Z < 1.65 m)
    orphan_t = [v for v in bm_timber.verts if not v.link_faces]
    if orphan_t:
        bmesh.ops.delete(bm_timber, geom=orphan_t, context="VERTS")

    # 8 Curved Laminated Timber Structural Vault Ribs sweeping across BOTH vaults!
    for iy_rib in (1, 4, 8, 12, 16, 20, 24, 26):
        rib_secs = []
        for iu in range(4, nu - 4):
            pin = v_in[iy_rib][iu].co
            pout = v_out[iy_rib][iu].co
            dn = (pin - pout).normalized() if (pin - pout).length > 1e-4 else -Z_AXIS
            if pin.z < 1.85:
                if len(rib_secs) >= 2:
                    sj.sweep(bm_timber, rib_secs, loop=False, closed=True, cap=True)
                rib_secs = []
                continue
            rib_secs.append([
                pin - dn * 0.015 + Vector((0.0, -0.09, 0.0)),
                pin - dn * 0.015 + Vector((0.0,  0.09, 0.0)),
                pin + dn * 0.19  + Vector((0.0,  0.065, 0.0)),
                pin + dn * 0.19  + Vector((0.0, -0.065, 0.0)),
            ])
        if len(rib_secs) >= 2:
            sj.sweep(bm_timber, rib_secs, loop=False, closed=True, cap=True)

    # Interior warm glowing arched ceiling LED coves (clearly visible through the front glass!)
    for iy_cov in (5, 10, 15):
        l_cov = []
        for iu in range(42, nu - 7):
            pin = v_in[iy_cov][iu].co
            pout = v_out[iy_cov][iu].co
            dn = (pin - pout).normalized()
            if pin.z < 4.10:
                continue
            pl = pin + dn * 0.20
            l_cov.append([
                pl + Vector((0.0, -0.042, -0.022)),
                pl + Vector((0.0,  0.042, -0.022)),
                pl + Vector((0.0,  0.042,  0.022)),
                pl + Vector((0.0, -0.042,  0.022)),
            ])
        if len(l_cov) >= 2:
            sj.sweep(bm_led, l_cov, loop=False, closed=True, cap=True)

    for b in (bm, bm_teal, bm_led, bm_timber):
        # Purge any isolated vertices for spotless component count!
        orphans = [v for v in b.verts if not v.link_faces]
        if orphans:
            bmesh.ops.delete(b, geom=orphans, context="VERTS")
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    # Link SOLE ceramic shell mesh & strictly clamp Z in [0.000, OUTER_APEX_Z - 0.04]
    shell_obj = hst.link_mesh("civic_workshop_shell", bm, mats["shell"], smooth=True, sharp_deg=44.0, uv_scale=0.30)
    p_co = np.empty((len(shell_obj.data.vertices), 3), dtype="f4")
    shell_obj.data.vertices.foreach_get("co", p_co.ravel())
    p_co[:, 2] = np.clip(p_co[:, 2], GROUND_Z, OUTER_APEX_Z - 0.045)
    shell_obj.data.vertices.foreach_set("co", p_co.ravel())
    shell_obj.data.update()

    finish = fair_workshop_skin(shell_obj.data)
    shell_obj.data.calc_loop_triangles()
    print(
        f"Class-A civic_workshop_shell: {len(shell_obj.data.loop_triangles)} tris, "
        f"bounds={np.round(p_co.min(0), 3).tolist()}..{np.round(p_co.max(0), 3).tolist()}, fairing={finish}",
        flush=True,
    )

    aux_objs = [
        hst.link_mesh("shell_teal_reveals",     bm_teal,   mats["teal"],         smooth=True, sharp_deg=42.0, uv_scale=0.40),
        hst.link_mesh("shell_arch_leds",        bm_led,    mats["led"],          smooth=False, uv_scale=1.0),
        hst.link_mesh("workshop_timber_soffit", bm_timber, mats["timber_vault"], smooth=True, sharp_deg=40.0, uv_scale=0.45),
    ]
    return shell_obj, aux_objs, finish


# ---------------------------------------------------------------------------
# Stage 2: Coupled Dual-Field Curved Photovoltaic Laminates (`roof_laminate.py`)
#          + Inline 5-LOD Decimation Preflight (`v10` + `v11` ladders)!
# ---------------------------------------------------------------------------
def build_pv_laminates(shell_obj, mats):
    """Fit 2 coupled sweeping curved blue PV fields crowning BOTH front-sloping parabolic vaults!"""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    def sample_dome_pv(cx, cy, rx, ry, z_band, min_nz=0.64, step=0.090, p_exp=2.5, y_min=-10.2, y_max=9.5):
        pts = []
        for x in np.arange(cx - rx, cx + rx + 0.01, step):
            for y in np.arange(cy - ry, cy + ry + 0.01, step):
                if float(y) < y_min or float(y) > y_max:
                    continue
                if abs((x - cx) / rx) ** p_exp + abs((y - cy) / ry) ** p_exp > 1.0:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), z_band[1] + 6.0)), -Z_AXIS, 18.0)
                if p is not None and z_band[0] + 0.12 < p.z < z_band[1] - 0.04 and n.z > min_nz:
                    pts.append([p.x, p.y, p.z])
        return np.asarray(pts, dtype=float)

    # Field 1: Grand sweeping curved blue PV field draping boldly across the Main Workshop Vault!
    pts_main = sample_dome_pv(
        cx=2.65, cy=-0.45, rx=7.40, ry=9.35, z_band=(6.80, 11.20),
        min_nz=0.58, step=0.090, p_exp=2.6, y_min=-9.30, y_max=9.20,
    )
    # Field 2: Generous sweeping curved blue PV field crowning the `-X` Studio Vault!
    pts_left = sample_dome_pv(
        cx=-9.65, cy=-0.75, rx=3.80, ry=8.65, z_band=(5.20, 8.70),
        min_nz=0.58, step=0.085, p_exp=2.5, y_min=-9.50, y_max=8.40,
    )

    field_defs = [
        ("pv_main_vault", pts_main, (6.20, 11.35), 0.24, 76, 12),
        ("pv_left_vault", pts_left, (4.80,  8.95), 0.20, 60, 10),
    ]

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for key, pts, band, inset, n_seg, rings in field_defs:
        print(f"  PV [{key}]: {len(pts)} sampled roof points", flush=True)
        if len(pts) < 40:
            raise ValueError(f"Insufficient roof points for PV field {key}: {len(pts)}")
        field = roof_laminate.fit(pts, tree, band, inset, n_seg, rings)
        field["name"] = key
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"  ROOF {key} LOD0: {report}", flush=True)
        if report["clearance_guaranteed_m"] < 0.013:
            raise ValueError(f"PV {key} LOD0 clearance < 13 mm: {report['clearance_guaranteed_m']*1000:.2f} mm")
        specs.append(field)

        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.166)
        for bm_p, tris in zip(parts, (glass, rim)):
            layer = bm_p.loops.layers.uv.get("UVMap") or bm_p.loops.layers.uv.new("UVMap")
            verts = {k: bm_p.verts.new(panel[k]) for k in np.unique(tris)}
            for tri in tris:
                face = bm_p.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    # Inline 5-LOD decimation preflight across BOTH v10 & v11 cook.py ratio ladders!
    for ladder_name, ratios in [
        ("v10", ((1, 0.60), (2, 0.30), (3, 0.12), (4, 0.045))),
        ("v11", ((1, 0.55), (2, 0.30), (3, 0.14), (4, 0.06))),
    ]:
        for level, ratio in ratios:
            dup = shell_obj.copy()
            dup.data = shell_obj.data.copy()
            bpy.context.collection.objects.link(dup)
            bpy.context.view_layer.objects.active = dup
            mod_w = dup.modifiers.new("W", "WELD")
            mod_w.merge_threshold = 1e-6
            bpy.ops.object.modifier_apply(modifier=mod_w.name)
            dec = dup.modifiers.new("D", "DECIMATE")
            dec.ratio = ratio
            dec.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=dec.name)
            dup.data.calc_loop_triangles()
            d_xyz = np.asarray([v.co[:] for v in dup.data.vertices])
            d_faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles])
            raw_lod = d_xyz[d_faces].reshape(-1, 3)
            lod_tree = roof_laminate.roof_surface(raw_lod)
            lod_roof = surface_contacts.upward_triangles(raw_lod)
            for field in specs:
                _, _, _, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
                clr_mm = rep["clearance_guaranteed_m"] * 1000.0
                if clr_mm < 13.0:
                    bpy.data.objects.remove(dup, do_unlink=True)
                    raise ValueError(f"PV {field['name']} {ladder_name} LOD{level} clearance {clr_mm:.2f} mm < 13 mm")
            bpy.data.objects.remove(dup, do_unlink=True)
    print("  ROOF 5-LOD inline preflight: ALL PASS (v10 + v11 ladders, >= 13.0 mm clearance!)", flush=True)

    # CRITICAL ORDER: solar_pv_arrays IMMEDIATELY BEFORE solar_pv_frames!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["pv_frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects ceramic roof shell!")

    laminate_spec = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=specs)
    return [cells, edging], laminate_spec


# ---------------------------------------------------------------------------
# Stage 3: Planar Curtain-Wall Glazing, 4 Interactive `CITYDOR1` Doors,
#          2F Mezzanine Structure & Straight 24-Riser Open-Stringer Timber Stair
# ---------------------------------------------------------------------------
def build_glazing_mezzanine_stair_and_doors(mats, out_dir: Path):
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_steel = bmesh.new()
    bm_teal = bmesh.new()
    bm_oak = bmesh.new()
    bm_ceil = bmesh.new()
    bm_led = bmesh.new()

    door_records = []

    def add_planar_bay(p0_xy, p1_xy, z_bot, z_top0, z_top1, transom_zs=(),
                       opened=False, door_top_z=None, skip_left_mullion=False, skip_right_mullion=False):
        """Build ONE strictly planar (0.000 mm warp!) vertical glass bay + mullions."""
        a = Vector((p0_xy[0], p0_xy[1], 0.0))
        b = Vector((p1_xy[0], p1_xy[1], 0.0))
        d = b - a
        if d.length < 0.05:
            return
        z0 = max(z_bot + 0.15, float(z_top0))
        z1 = max(z_bot + 0.15, float(z_top1))

        if not opened:
            hst.add_beam(bm_frame, a + Z_AXIS * (z_bot + 0.025), b + Z_AXIS * (z_bot + 0.025), 0.052, 0.048)
        hst.add_beam(bm_frame, a + Z_AXIS * (z0 - 0.025), b + Z_AXIS * (z1 - 0.025), 0.058, 0.062)

        if not skip_left_mullion:
            hst.add_beam(bm_frame, a + Z_AXIS * z_bot, a + Z_AXIS * z0, 0.048, 0.068)
        else:
            if door_top_z is not None and z0 > door_top_z + 0.15:
                hst.add_beam(bm_frame, a + Z_AXIS * door_top_z, a + Z_AXIS * z0, 0.045, 0.062)
        if not skip_right_mullion:
            hst.add_beam(bm_frame, b + Z_AXIS * z_bot, b + Z_AXIS * z1, 0.048, 0.068)
        else:
            if door_top_z is not None and z1 > door_top_z + 0.15:
                hst.add_beam(bm_frame, b + Z_AXIS * door_top_z, b + Z_AXIS * z1, 0.045, 0.062)

        valid_ts = sorted({tz for tz in transom_zs if z_bot + 0.20 < tz < min(z0, z1) - 0.15})
        if opened and door_top_z is not None and z_bot + 0.20 < door_top_z < min(z0, z1) - 0.12:
            if all(abs(door_top_z - tz) > 0.06 for tz in valid_ts):
                valid_ts.append(door_top_z)
                valid_ts.sort()
        for tz in valid_ts:
            hst.add_beam(bm_frame, a + Z_AXIS * tz, b + Z_AXIS * tz, 0.046, 0.060)

        g_bot = (door_top_z if (opened and door_top_z is not None) else z_bot) + 0.02
        if min(z0, z1) - g_bot > 0.10:
            bm_glass.faces.new((
                bm_glass.verts.new(a + Z_AXIS * g_bot),
                bm_glass.verts.new(b + Z_AXIS * g_bot),
                bm_glass.verts.new(b + Z_AXIS * (z1 - 0.02)),
                bm_glass.verts.new(a + Z_AXIS * (z0 - 0.02)),
            ))

    def add_sliding_door(door_id: str, p0: Vector, p1: Vector, z_bot: float, z_top: float,
                         out_n: Vector, slide_vec: Vector, track_offset: float = -0.065,
                         handle_side: float = 0.22):
        bm_df, bm_dg, bm_ds = interactive_doors.build_sliding_glass_leaf_bms(
            p0, p1, z_bot, z_top, out_n,
            track_offset=track_offset, handle_height=DOOR_HANDLE_H, handle_side=handle_side,
        )
        piv = Vector((p0.x, p0.y, z_bot))
        u_dir = Vector((p1.x - p0.x, p1.y - p0.y, 0.0)).normalized()
        yaw_rad = math.atan2(u_dir.y, u_dir.x)
        glb_path, glb_sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("frame", bm_df, mats["frame"], False, 35.0, 1.0),
                ("glass", bm_dg, mats["glass"], False, 35.0, 0.5),
                ("steel", bm_ds, mats["steel"], True,  35.0, 1.0),
            ],
            pivot=piv, closed_yaw_rad=yaw_rad, link_mesh_fn=hst.link_mesh,
        )
        door_records.append({
            "id": door_id,
            "glb": str(glb_path),
            "glb_sha256": glb_sha,
            "kind": "sliding",
            "initial_open": False,
            "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "closed_yaw_deg": round(math.degrees(yaw_rad), 3),
            "swing_deg": 0.0,
            "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), round(slide_vec.z, 4)],
            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
            "z_range": [round(z_bot, 3), round(z_top, 3)],
            "interact_radius": 2.6,
            "sky_vis": 0.80,
            "warm_lamp": 0.55,
            "ao": 0.88,
        })
        hst.add_beam(bm_steel, Vector((p0.x, p0.y, z_bot + 0.006)), Vector((p1.x, p1.y, z_bot + 0.006)),
                     0.09, 0.010, up=out_n)

    # =========================================================================
    # 1. MAIN `-Y` ARCHED FRONT CURTAIN-WALL GLAZING (13 tight planar bays!)
    #    Tucks 12 cm cleanly inside the thick ceramic arch vault lip -> zero gap!
    # =========================================================================
    main_f_xs = [-6.80, -5.50, -4.20, -2.96, -1.48, 0.00, 1.48, 2.96, 4.75, 6.55, 8.35, 10.05, 11.45, 12.65]
    main_f_pts = [(x, front_main_glazing_y(x)) for x in main_f_xs]
    main_f_zs = [max(FLOOR_1F_Z + 0.55, eval_soffit_z_at_x(x, y) + 0.12) for x, y in main_f_pts]

    door_top_1f = FLOOR_1F_Z + DOOR_HEIGHT_M  # 2.440 m
    for i in range(len(main_f_pts) - 1):
        is_left_door = (i == 4)   # X in [-1.48,  0.00]
        is_right_door = (i == 5)  # X in [ 0.00, +1.48]
        ts = (door_top_1f, FLOOR_2F_Z) if i in (3, 4, 5, 6) else (FLOOR_2F_Z,)
        add_planar_bay(
            main_f_pts[i], main_f_pts[i + 1], FLOOR_1F_Z, main_f_zs[i], main_f_zs[i + 1],
            transom_zs=ts,
            opened=(is_left_door or is_right_door),
            door_top_z=door_top_1f,
            skip_left_mullion=is_right_door,
            skip_right_mullion=is_left_door,
        )
    # Sleek dark-teal steel portal header framing the centered 4-bay glass entry
    hst.add_beam(bm_teal, (-2.96, FRONT_GLASS_Y0 - 0.04, door_top_1f + 0.05),
                 (2.96, FRONT_GLASS_Y0 - 0.04, door_top_1f + 0.05), 0.12, 0.12)
    for i in range(len(main_f_pts) - 1):
        if min(main_f_zs[i], main_f_zs[i + 1]) > FLOOR_2F_Z + 0.25:
            p0 = Vector((main_f_pts[i][0], main_f_pts[i][1], FLOOR_2F_Z))
            p1 = Vector((main_f_pts[i + 1][0], main_f_pts[i + 1][1], FLOOR_2F_Z))
            hst.add_beam(bm_teal, p0, p1, 0.09, 0.13)

    add_sliding_door(
        "front_entry_left",
        Vector((-1.48, FRONT_GLASS_Y0, 0.0)), Vector((0.00, FRONT_GLASS_Y0, 0.0)),
        FLOOR_1F_Z, door_top_1f - 0.02, Vector((0.0, -1.0, 0.0)),
        Vector((-1.42, 0.0, 0.0)), track_offset=-0.065, handle_side=1.28,
    )
    add_sliding_door(
        "front_entry_right",
        Vector((0.00, FRONT_GLASS_Y0, 0.0)), Vector((1.48, FRONT_GLASS_Y0, 0.0)),
        FLOOR_1F_Z, door_top_1f - 0.02, Vector((0.0, -1.0, 0.0)),
        Vector((1.42, 0.0, 0.0)), track_offset=-0.065, handle_side=0.20,
    )

    # =========================================================================
    # 2. SECONDARY `-X` STUDIO BAY CURVED GLAZING (`X in [-13.25, -6.80]`)
    # =========================================================================
    west_f_xs = [-13.25, -12.15, WEST_DOOR_X0, WEST_DOOR_X1, -8.10, -6.80]
    west_f_pts = [(x, front_west_glazing_y(x)) for x in west_f_xs]
    west_f_pts[-1] = main_f_pts[0]
    west_f_zs = [max(FLOOR_1F_Z + 0.55, eval_soffit_z_at_x(x, y) + 0.12) for x, y in west_f_pts]

    for i in range(len(west_f_pts) - 1):
        is_west_door = (i == 2)  # X in [-10.95, -9.50], width = 1.45 m!
        add_planar_bay(
            west_f_pts[i], west_f_pts[i + 1], FLOOR_1F_Z, west_f_zs[i], west_f_zs[i + 1],
            transom_zs=(FLOOR_2F_Z,), opened=is_west_door, door_top_z=door_top_1f,
        )
        if min(west_f_zs[i], west_f_zs[i + 1]) > FLOOR_2F_Z + 0.25:
            hst.add_beam(
                bm_teal,
                Vector((west_f_pts[i][0], west_f_pts[i][1], FLOOR_2F_Z)),
                Vector((west_f_pts[i + 1][0], west_f_pts[i + 1][1], FLOOR_2F_Z)),
                0.09, 0.14,
            )

    w_p0 = Vector((west_f_pts[2][0], west_f_pts[2][1], 0.0))
    w_p1 = Vector((west_f_pts[3][0], west_f_pts[3][1], 0.0))
    w_u = (w_p1 - w_p0).normalized()
    w_out = Vector((w_u.y, -w_u.x, 0.0)).normalized()
    if w_out.y > 0:
        w_out = -w_out
    add_sliding_door(
        "west_studio_door",
        w_p0, w_p1, FLOOR_1F_Z, door_top_1f - 0.02, w_out,
        -w_u * 1.38, track_offset=-0.065, handle_side=1.22,
    )

    # =========================================================================
    # 3. REAR `+Y` ARCHITECTURAL GLAZED FACADE (`X in [-13.20, +12.65]`)
    # =========================================================================
    rear_xs = [-13.20, -11.40, -9.20, -6.80, -4.40, -2.00, 0.75, 2.25, 4.40, 6.80, 9.20, 11.10, 12.65]
    rear_pts = [(x, rear_glazing_y(x)) for x in rear_xs]
    rear_zs = [max(FLOOR_1F_Z + 0.55, eval_soffit_z_at_x(x, y) + 0.12) for x, y in rear_pts]

    for i in range(len(rear_pts) - 1):
        is_rear_door = (i == 6)  # X in [+0.75, +2.25], width = 1.50 m!
        add_planar_bay(
            rear_pts[i], rear_pts[i + 1], FLOOR_1F_Z, rear_zs[i], rear_zs[i + 1],
            transom_zs=(FLOOR_2F_Z,), opened=is_rear_door, door_top_z=door_top_1f,
        )
        if min(rear_zs[i], rear_zs[i + 1]) > FLOOR_2F_Z + 0.25:
            hst.add_beam(
                bm_teal,
                Vector((rear_pts[i][0], rear_pts[i][1], FLOOR_2F_Z)),
                Vector((rear_pts[i + 1][0], rear_pts[i + 1][1], FLOOR_2F_Z)),
                0.09, 0.14,
            )

    r_p0 = Vector((rear_pts[6][0], rear_pts[6][1], 0.0))
    r_p1 = Vector((rear_pts[7][0], rear_pts[7][1], 0.0))
    add_sliding_door(
        "rear_service_door",
        r_p0, r_p1, FLOOR_1F_Z, door_top_1f - 0.02, Vector((0.0, 1.0, 0.0)),
        Vector((1.44, 0.0, 0.0)), track_offset=-0.065, handle_side=0.22,
    )

    # =========================================================================
    # 4. 2F MEZZANINE GALLERY DECK (`Z = 3.850 m`), DARK-TEAL I-BEAM FASCIA,
    #    SLENDER STRUCTURAL STEEL COLUMNS & FRAMELESS GLASS BALUSTRADES!
    # =========================================================================
    mezz_poly = [
        Vector((-13.10, front_west_glazing_y(-13.10) + 0.10, FLOOR_2F_Z)),
        Vector((-11.80, front_west_glazing_y(-11.80) + 0.10, FLOOR_2F_Z)),
        Vector((-10.25, front_west_glazing_y(-10.25) + 0.10, FLOOR_2F_Z)),
        Vector(( -8.50, front_west_glazing_y( -8.50) + 0.10, FLOOR_2F_Z)),
        Vector(( -7.35, front_west_glazing_y( -7.35) + 0.12, FLOOR_2F_Z)),
        Vector(( -7.35, +0.12, FLOOR_2F_Z)),
        Vector(( +0.12, +0.12, FLOOR_2F_Z)),
        Vector(( +0.12, -1.55, FLOOR_2F_Z)),
        Vector((+11.85, -1.55, FLOOR_2F_Z)),
        Vector((+12.30,  1.50, FLOOR_2F_Z)),
        Vector((+12.30,  5.50, FLOOR_2F_Z)),
        Vector((+11.80, rear_glazing_y(11.80) - 0.10, FLOOR_2F_Z)),
        Vector((  8.50, rear_glazing_y( 8.50) - 0.10, FLOOR_2F_Z)),
        Vector((  4.50, rear_glazing_y( 4.50) - 0.10, FLOOR_2F_Z)),
        Vector((  0.00, rear_glazing_y( 0.00) - 0.10, FLOOR_2F_Z)),
        Vector(( -4.50, rear_glazing_y(-4.50) - 0.10, FLOOR_2F_Z)),
        Vector(( -8.50, rear_glazing_y(-8.50) - 0.10, FLOOR_2F_Z)),
        Vector((-12.20, rear_glazing_y(-12.20) - 0.10, FLOOR_2F_Z)),
        Vector((-13.20,  4.00, FLOOR_2F_Z)),
        Vector((-13.30, -1.00, FLOOR_2F_Z)),
    ]
    floor_with_holes(bm_oak, mezz_poly, holes=(), skirt_depth=FLOOR_2F_Z - CEIL_1F_Z)

    c_poly = [Vector((p.x, p.y, CEIL_1F_Z)) for p in reversed(mezz_poly)]
    c_verts = [bm_ceil.verts.new(p) for p in c_poly]
    for tri in tessellate_polygon([c_poly]):
        f = bm_ceil.faces.new([c_verts[i] for i in tri])
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()

    mezz_beam_runs = [
        (Vector((+0.12, -1.55, 0.0)), Vector((+11.90, -1.55, 0.0))),
        (Vector((-7.35, +0.12, 0.0)), Vector(( +0.12, +0.12, 0.0))),
        (Vector((+0.12, -1.55, 0.0)), Vector(( +0.12, +0.12, 0.0))),
        (Vector((-7.35, -7.80, 0.0)), Vector(( -7.35, +0.12, 0.0))),
    ]
    z_bm_mid = 0.5 * (FLOOR_2F_Z + CEIL_1F_Z)
    for p0, p1 in mezz_beam_runs:
        hst.add_beam(bm_teal, p0 + Z_AXIS * z_bm_mid, p1 + Z_AXIS * z_bm_mid, 0.12, 0.28)
        hst.add_beam(bm_teal, p0 + Z_AXIS * (FLOOR_2F_Z - 0.018), p1 + Z_AXIS * (FLOOR_2F_Z - 0.018), 0.24, 0.04)
        hst.add_beam(bm_teal, p0 + Z_AXIS * (CEIL_1F_Z + 0.018), p1 + Z_AXIS * (CEIL_1F_Z + 0.018), 0.24, 0.04)

    for cx, cy, z_top_col in [
        ( +0.20, -1.55, CEIL_1F_Z + 0.04),
        ( +5.60, -1.55, CEIL_1F_Z + 0.04),
        (+11.40, -1.55, CEIL_1F_Z + 0.04),
        ( -7.35, -6.20, eval_soffit_z_at_x(-7.35, -6.20)),
        ( -7.35, +0.12, eval_soffit_z_at_x(-7.35, +0.12)),
        ( -5.40, +5.80, eval_soffit_z_at_x(-5.40, +5.80)),
        ( +5.60, +5.80, CEIL_1F_Z + 0.04),
    ]:
        add_box(bm_teal, (cx, cy, 0.5 * (FLOOR_1F_Z + z_top_col)), (0.20, 0.20, z_top_col - FLOOR_1F_Z))
        add_box(bm_steel, (cx, cy, FLOOR_1F_Z + 0.025), (0.30, 0.30, 0.05))

    balustrade_runs = [
        (Vector((+0.12, -1.55, FLOOR_2F_Z)), Vector((+11.90, -1.55, FLOOR_2F_Z))),
        (Vector((-7.35, +0.12, FLOOR_2F_Z)), Vector(( +0.12, +0.12, FLOOR_2F_Z))),
        (Vector((-7.35, -7.65, FLOOR_2F_Z)), Vector(( -7.35, +0.12, FLOOR_2F_Z))),
    ]
    for p0, p1 in balustrade_runs:
        ln = (p1 - p0).length
        hst.add_beam(bm_steel, p0 + Z_AXIS * 0.045, p1 + Z_AXIS * 0.045, 0.036, 0.065)
        hst.add_beam(bm_steel, p0 + Z_AXIS * GUARD_HEIGHT_M, p1 + Z_AXIS * GUARD_HEIGHT_M, 0.028, 0.028)
        n_posts = max(2, int(round(ln / 1.85)) + 1)
        for k in range(n_posts):
            pt = p0.lerp(p1, k / (n_posts - 1))
            hst.add_beam(bm_steel, pt + Z_AXIS * 0.02, pt + Z_AXIS * GUARD_HEIGHT_M, 0.022, 0.022)
        bm_glass.faces.new((
            bm_glass.verts.new(p0 + Z_AXIS * 0.06),
            bm_glass.verts.new(p1 + Z_AXIS * 0.06),
            bm_glass.verts.new(p1 + Z_AXIS * (GUARD_HEIGHT_M - 0.025)),
            bm_glass.verts.new(p0 + Z_AXIS * (GUARD_HEIGHT_M - 0.025)),
        ))

    # =========================================================================
    # 5. ICONIC STRAIGHT 24-RISER OPEN-STRINGER TIMBER STAIRCASE (`-X -> +X`)
    # =========================================================================
    dz_s = (FLOOR_2F_Z - FLOOR_1F_Z) / STAIR_RISERS   # 0.1554 m <= 0.160 m!
    dx_s = STAIR_TREAD_M                               # 0.3050 m >= 0.300 m!
    st_ym = 0.5 * (STAIR_Y0 + STAIR_Y1)
    st_w = STAIR_Y1 - STAIR_Y0

    for k in range(STAIR_RISERS):
        xa = STAIR_X_BOT + k * dx_s
        xb = xa + dx_s + 0.028
        zk = FLOOR_1F_Z + (k + 1) * dz_s
        add_box(bm_oak, (0.5 * (xa + xb), st_ym, zk - 0.028), (xb - xa, st_w - 0.08, 0.056))
        if k % 2 == 0:
            add_box(bm_led, (xa + 0.02, st_ym, zk - 0.062), (0.018, st_w - 0.24, 0.016))

    for sy in (STAIR_Y0 + 0.05, STAIR_Y1 - 0.05):
        p_b = Vector((STAIR_X_BOT, sy, FLOOR_1F_Z))
        p_t = Vector((STAIR_X_TOP, sy, FLOOR_2F_Z))
        hst.add_beam(bm_teal,  p_b - Z_AXIS * 0.06, p_t - Z_AXIS * 0.12, 0.065, 0.18)
        hst.add_beam(bm_steel, p_b + Z_AXIS * 1.00, p_t + Z_AXIS * 1.00, 0.026, 0.026)
        for frac in (0.0, 0.25, 0.50, 0.75, 1.0):
            ps = p_b.lerp(p_t, frac)
            hst.add_beam(bm_steel, ps + Z_AXIS * 0.02, ps + Z_AXIS * 1.00, 0.022, 0.022)
        bm_glass.faces.new((
            bm_glass.verts.new(p_b + Z_AXIS * 0.06),
            bm_glass.verts.new(p_t + Z_AXIS * 0.06),
            bm_glass.verts.new(p_t + Z_AXIS * 0.98),
            bm_glass.verts.new(p_b + Z_AXIS * 0.98),
        ))

    for b in (bm_frame, bm_glass, bm_steel, bm_teal, bm_oak, bm_ceil, bm_led):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("glazing_frames",        bm_frame, mats["frame"],          smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass",   bm_glass, mats["glass"],          smooth=False, uv_scale=0.50),
        hst.link_mesh("workshop_steel_rails",  bm_steel, mats["steel"],          smooth=True, sharp_deg=35.0, uv_scale=0.90),
        hst.link_mesh("mezzanine_teal_steel",  bm_teal,  mats["mezz_steel"],     smooth=False, uv_scale=0.45),
        hst.link_mesh("mezzanine_oak_stair",   bm_oak,   mats["oak"],            smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("mezzanine_ceil_soffit", bm_ceil,  mats["concrete_floor"], smooth=False, uv_scale=0.35),
        hst.link_mesh("stair_accent_leds",     bm_led,   mats["led"],            smooth=False, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 4: Authored AAA Maker Equipment & Fablab Fixtures
# ---------------------------------------------------------------------------
def build_maker_equipment_and_fixtures(mats):
    bm_oak = bmesh.new()
    bm_frame = bmesh.new()
    bm_blue = bmesh.new()
    bm_yellow = bmesh.new()
    bm_red = bmesh.new()
    bm_steel = bmesh.new()
    bm_iron = bmesh.new()
    bm_cnc = bmesh.new()
    bm_cnc_glass = bmesh.new()
    bm_led = bmesh.new()
    bm_scr = bmesh.new()
    bm_ctrl = bmesh.new()

    uv_scr = bm_scr.loops.layers.uv.get("UVMap") or bm_scr.loops.layers.uv.new("UVMap")

    def add_screen_quad(pts):
        f = bm_scr.faces.new([bm_scr.verts.new(p) for p in pts])
        for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            loop[uv_scr].uv = uv

    # =========================================================================
    # 1. 4 HEAVY OAK-TOP STEEL WORKBENCHES WITH WORKSHOP-BLUE DRAWER CABINETS
    # =========================================================================
    for idx_wb, (_name, fz, cx, cy, yaw_deg, w, d, h) in enumerate(WORKBENCH_SPECS):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, fz))
        # Beveled solid laminated oak butcher-block top
        add_beveled_box(bm_oak, base + rot @ Vector((0.0, 0.0, h - 0.032)), (w, d, 0.064), bevel_w=0.010, rot=rot)
        for sx in (-0.5 * w + 0.06, 0.5 * w - 0.06):
            for sy in (-0.5 * d + 0.06, 0.5 * d - 0.06):
                add_box(bm_frame, base + rot @ Vector((sx, sy, 0.5 * (h - 0.06))), (0.058, 0.058, h - 0.06), rot)
                add_box(bm_iron,  base + rot @ Vector((sx, sy, 0.018)), (0.088, 0.088, 0.036), rot)
        add_box(bm_frame, base + rot @ Vector((0.0, 0.0, h - 0.088)), (w - 0.10, d - 0.10, 0.052), rot)
        add_box(bm_oak,   base + rot @ Vector((0.0, 0.0, 0.18)), (w - 0.16, d - 0.16, 0.032), rot)

        ped_w = min(0.68, w * 0.30)
        ped_h = h - 0.28
        for side_x in (-0.5 * w + 0.09 + 0.5 * ped_w, 0.5 * w - 0.09 - 0.5 * ped_w):
            add_box(bm_blue, base + rot @ Vector((side_x, 0.0, 0.21 + 0.5 * ped_h)), (ped_w, d - 0.16, ped_h), rot)
            for dk in range(4):
                dz = 0.26 + dk * (ped_h / 4.0) + 0.065
                for f_sign in (-1.0, 1.0):
                    add_box(bm_frame, base + rot @ Vector((side_x, f_sign * (0.5 * d - 0.072), dz - 0.055)),
                            (ped_w - 0.04, 0.012, 0.008), rot)
                    add_box(bm_steel, base + rot @ Vector((side_x, f_sign * (0.5 * d - 0.064), dz)),
                            (ped_w * 0.56, 0.018, 0.016), rot)

        add_box(bm_yellow, base + rot @ Vector((-0.14, 0.0, 0.27)), (0.28, 0.36, 0.15), rot)
        add_box(bm_blue,   base + rot @ Vector(( 0.16, 0.0, 0.27)), (0.28, 0.36, 0.15), rot)

        # Mechanic's vise clamped on corner
        v_pos = base + rot @ Vector((0.5 * w - 0.22, -0.5 * d + 0.14, h + 0.06))
        add_box(bm_iron,  v_pos, (0.16, 0.24, 0.12), rot)
        add_box(bm_steel, v_pos + rot @ Vector((0.0, -0.14, 0.03)), (0.14, 0.04, 0.08), rot)
        add_cylinder(bm_steel, v_pos + rot @ Vector((-0.11, -0.18, 0.0)), v_pos + rot @ Vector((0.11, -0.18, 0.0)), 0.010, 8)
        add_box(bm_yellow, base + rot @ Vector((-0.5 * w + 0.34, 0.14, h + 0.055)), (0.34, 0.24, 0.11), rot)

        # Open-Frame Desktop CoreXY 3D Printer on Bench 2 (`bench_center_mid`)!
        if idx_wb == 1:
            p3 = base + rot @ Vector((-0.24, -0.04, h))
            # Base chassis + 4 slender corner extrusions + top frame + gantry rail + build plate + glowing print!
            add_box(bm_iron,  p3 + rot @ Vector((0.0, 0.0, 0.045)), (0.46, 0.42, 0.09), rot)
            for cx3 in (-0.21, 0.21):
                for cy3 in (-0.19, 0.19):
                    add_box(bm_frame, p3 + rot @ Vector((cx3, cy3, 0.28)), (0.028, 0.028, 0.46), rot)
            for cy3 in (-0.19, 0.19):
                add_box(bm_frame, p3 + rot @ Vector((0.0, cy3, 0.50)), (0.45, 0.028, 0.028), rot)
            for cx3 in (-0.21, 0.21):
                add_box(bm_frame, p3 + rot @ Vector((cx3, 0.0, 0.50)), (0.028, 0.41, 0.028), rot)
            add_box(bm_steel,  p3 + rot @ Vector((0.0, 0.0, 0.11)), (0.32, 0.30, 0.022), rot)
            add_box(bm_steel,  p3 + rot @ Vector((0.0, 0.02, 0.36)), (0.40, 0.03, 0.03), rot)
            add_box(bm_red,    p3 + rot @ Vector((0.04, 0.02, 0.32)), (0.07, 0.07, 0.09), rot)
            add_box(bm_led,    p3 + rot @ Vector((0.0, -0.14, 0.485)), (0.34, 0.025, 0.018), rot)
            add_box(bm_yellow, p3 + rot @ Vector((0.04, 0.0, 0.175)), (0.12, 0.11, 0.11), rot)
        else:
            add_box(bm_steel, base + rot @ Vector((0.05, -0.04, h + 0.025)), (0.42, 0.28, 0.05), rot)

    # =========================================================================
    # 2. 2 ENCLOSED BEVELED WHITE-AND-GLASS CNC / 3D-FABRICATION MACHINES
    # =========================================================================
    def add_cnc_machine(cx: float, cy: float, w: float, d: float, h: float, variant: int = 0):
        base = Vector((cx, cy, FLOOR_1F_Z))
        add_box(bm_iron, base + Vector((0.0, 0.0, 0.16)), (w - 0.08, d - 0.08, 0.32))
        # Beveled powder-coated off-white lower cabinet & upper sculpted chamber walls
        add_beveled_box(bm_cnc, base + Vector((0.0, 0.0, 0.65)), (w, d, 0.66), bevel_w=0.032)
        wall_t = 0.17
        ch_z0 = 0.98
        ch_z1 = h - 0.34
        ch_h = ch_z1 - ch_z0
        add_beveled_box(bm_cnc, base + Vector((0.0, 0.5 * d - 0.5 * wall_t, ch_z0 + 0.5 * ch_h)), (w, wall_t, ch_h), bevel_w=0.025)
        add_beveled_box(bm_cnc, base + Vector((-0.5 * w + 0.5 * wall_t, 0.0, ch_z0 + 0.5 * ch_h)), (wall_t, d, ch_h), bevel_w=0.025)
        add_beveled_box(bm_cnc, base + Vector(( 0.5 * w - 0.5 * wall_t, 0.0, ch_z0 + 0.5 * ch_h)), (wall_t, d, ch_h), bevel_w=0.025)
        add_beveled_box(bm_cnc, base + Vector((0.0, 0.0, ch_z1 + 0.17)), (w + 0.02, d + 0.02, 0.34), bevel_w=0.035)
        # Sculpted top spindle drive shroud & dual exhaust stacks
        add_beveled_box(bm_iron, base + Vector((0.0, 0.10, h + 0.14)), (w * 0.52, d * 0.48, 0.28), bevel_w=0.022)
        add_cylinder(bm_steel, base + Vector((0.26 * w, 0.18, h)), base + Vector((0.26 * w, 0.18, h + 0.44)), 0.075, 12)
        add_cylinder(bm_steel, base + Vector((-0.24 * w, 0.18, h)), base + Vector((-0.24 * w, 0.18, h + 0.36)), 0.055, 10)
        # Side ventilation louvers on left cheek
        for lk in range(5):
            add_box(bm_frame, base + Vector((-0.5 * w - 0.008, 0.0, 0.45 + lk * 0.085)), (0.016, d * 0.52, 0.024))

        # Interior CNC Chamber: T-slot bed, linear guideways, gantry, rotary chuck & glowing worklight!
        in_w = w - 2.0 * wall_t - 0.08
        in_d = d - wall_t - 0.18
        add_box(bm_steel, base + Vector((0.0, 0.04, ch_z0 + 0.07)), (in_w * 0.84, in_d * 0.72, 0.14))
        for gx in (-0.36 * in_w, 0.36 * in_w):
            add_box(bm_iron, base + Vector((gx, 0.12, ch_z0 + 0.52 * ch_h)), (0.09, 0.12, ch_h * 0.88))
        add_box(bm_steel, base + Vector((0.0, 0.10, ch_z0 + 0.68 * ch_h)), (in_w * 0.82, 0.10, 0.12))
        sp_x = -0.10 if variant == 0 else 0.12
        add_beveled_box(bm_iron, base + Vector((sp_x, 0.06, ch_z0 + 0.56 * ch_h)), (0.20, 0.20, 0.36), bevel_w=0.018)
        add_cylinder(bm_steel, base + Vector((sp_x, 0.06, ch_z0 + 0.38 * ch_h)),
                     base + Vector((sp_x, 0.06, ch_z0 + 0.18 * ch_h)), 0.042, 12)
        add_box(bm_yellow if variant == 0 else bm_blue,
                base + Vector((sp_x, 0.04, ch_z0 + 0.18)), (0.30, 0.24, 0.10))
        add_box(bm_led, base + Vector((0.0, -0.06, ch_z1 - 0.03)), (in_w * 0.88, 0.16, 0.042))

        # Recessed planar front observation window (`arch_glass`, 0.000 mm warp!) + dark door frame
        fy = -0.5 * d + 0.03
        gw = w - 2.0 * wall_t - 0.04
        hst.add_beam(bm_frame, base + Vector((-0.5 * gw, fy, ch_z0)), base + Vector(( 0.5 * gw, fy, ch_z0)), 0.045, 0.05)
        hst.add_beam(bm_frame, base + Vector((-0.5 * gw, fy, ch_z1)), base + Vector(( 0.5 * gw, fy, ch_z1)), 0.045, 0.05)
        hst.add_beam(bm_frame, base + Vector((-0.5 * gw, fy, ch_z0)), base + Vector((-0.5 * gw, fy, ch_z1)), 0.045, 0.05)
        hst.add_beam(bm_frame, base + Vector(( 0.5 * gw, fy, ch_z0)), base + Vector(( 0.5 * gw, fy, ch_z1)), 0.045, 0.05)
        bm_cnc_glass.faces.new((
            bm_cnc_glass.verts.new(base + Vector((-0.5 * gw + 0.02, fy, ch_z0 + 0.02))),
            bm_cnc_glass.verts.new(base + Vector(( 0.5 * gw - 0.02, fy, ch_z0 + 0.02))),
            bm_cnc_glass.verts.new(base + Vector(( 0.5 * gw - 0.02, fy, ch_z1 - 0.02))),
            bm_cnc_glass.verts.new(base + Vector((-0.5 * gw + 0.02, fy, ch_z1 - 0.02))),
        ))
        add_box(bm_steel, base + Vector((-0.5 * gw + 0.09, fy - 0.04, ch_z0 + 0.45 * ch_h)), (0.022, 0.035, 0.34))

        # Side-mounted glowing Cyan CNC HMI Touchscreen + E-Stop Control Panel
        hmi_x = 0.5 * w + 0.14
        hmi_y = -0.5 * d + 0.22
        add_beveled_box(bm_ctrl, base + Vector((hmi_x, hmi_y, 1.38)), (0.28, 0.09, 0.62), bevel_w=0.012)
        add_box(bm_red,  base + Vector((hmi_x + 0.05, hmi_y - 0.055, 1.16)), (0.05, 0.03, 0.05))
        add_screen_quad([
            base + Vector((hmi_x - 0.11, hmi_y - 0.048, 1.28)),
            base + Vector((hmi_x + 0.11, hmi_y - 0.048, 1.28)),
            base + Vector((hmi_x + 0.11, hmi_y - 0.048, 1.64)),
            base + Vector((hmi_x - 0.11, hmi_y - 0.048, 1.64)),
        ])

    add_cnc_machine(3.55, -2.10, w=2.05, d=1.55, h=2.34, variant=0)
    add_cnc_machine(6.45, -2.10, w=1.78, d=1.48, h=2.26, variant=1)

    # =========================================================================
    # 3. UPRIGHT FLOOR DRILL PRESS (Front-Right, exact match to clean image!)
    # =========================================================================
    dp = Vector((10.15, -5.85, FLOOR_1F_Z))
    add_beveled_box(bm_iron, dp + Vector((0.0, 0.0, 0.045)), (0.46, 0.60, 0.09), bevel_w=0.014)
    add_cylinder(bm_steel, dp + Vector((0.0, 0.14, 0.08)), dp + Vector((0.0, 0.14, 1.88)), 0.052, 16)
    add_beveled_box(bm_iron, dp + Vector((0.0, -0.04, 1.04)), (0.44, 0.42, 0.058), bevel_w=0.010)
    add_cylinder(bm_iron, dp + Vector((0.0, 0.14, 0.98)), dp + Vector((0.0, 0.14, 1.10)), 0.075, 12)
    add_beveled_box(bm_iron, dp + Vector((0.0, 0.04, 1.82)), (0.30, 0.66, 0.28), bevel_w=0.025)
    add_cylinder(bm_frame, dp + Vector((0.0, 0.38, 1.72)), dp + Vector((0.0, 0.38, 1.98)), 0.12, 14)
    add_cylinder(bm_steel, dp + Vector((0.0, -0.14, 1.68)), dp + Vector((0.0, -0.14, 1.40)), 0.036, 12)
    add_cylinder(bm_iron,  dp + Vector((0.0, -0.14, 1.42)), dp + Vector((0.0, -0.14, 1.32)), 0.042, 12)
    for ang_deg in (15.0, 135.0, 255.0):
        ar = math.radians(ang_deg)
        p_hub = dp + Vector((0.18, -0.06, 1.78))
        p_tip = p_hub + Vector((0.02, 0.22 * math.cos(ar), 0.22 * math.sin(ar)))
        add_cylinder(bm_steel, p_hub, p_tip, 0.011, 8)
        add_box(bm_red, p_tip, (0.032, 0.032, 0.032))

    # =========================================================================
    # 4. 3 MOUNTED TIMBER PEGBOARDS ARRAYED WITH 3D HAND TOOLS!
    # =========================================================================
    def add_pegboard_tool_wall(cx: float, cy: float, yaw_deg: float, width: float = 3.10, freestanding: bool = True):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, FLOOR_1F_Z))
        z_bot_pb = 1.08
        z_top_pb = 2.48
        pb_h = z_top_pb - z_bot_pb
        if freestanding:
            for sx in (-0.5 * width + 0.05, 0.0, 0.5 * width - 0.05):
                add_box(bm_frame, base + rot @ Vector((sx, 0.06, 0.5 * z_top_pb)), (0.065, 0.08, z_top_pb), rot)
                add_box(bm_frame, base + rot @ Vector((sx, 0.06, 0.025)), (0.08, 0.48, 0.05), rot)
        add_box(bm_oak,   base + rot @ Vector((0.0, 0.0, z_bot_pb + 0.5 * pb_h)), (width, 0.042, pb_h), rot)
        add_box(bm_frame, base + rot @ Vector((0.0, -0.01, z_top_pb + 0.025)), (width + 0.04, 0.07, 0.05), rot)
        add_box(bm_frame, base + rot @ Vector((0.0, -0.01, z_bot_pb - 0.025)), (width + 0.04, 0.07, 0.05), rot)
        add_box(bm_led,   base + rot @ Vector((0.0, -0.05, z_top_pb + 0.01)), (width * 0.85, 0.025, 0.020), rot)

        ty = -0.045
        n_wr = 7
        for k in range(n_wr):
            wx = -0.42 * width + k * (0.28 * width / max(1, n_wr - 1))
            w_len = 0.20 + k * 0.032
            add_box(bm_steel, base + rot @ Vector((wx, ty, z_top_pb - 0.14 - 0.5 * w_len)), (0.022, 0.012, w_len), rot)
            add_box(bm_steel, base + rot @ Vector((wx, ty, z_top_pb - 0.14)), (0.044, 0.014, 0.036), rot)
        for sx, sl in ((0.02 * width, 0.52), (0.14 * width, 0.44)):
            add_box(bm_steel, base + rot @ Vector((sx, ty, z_top_pb - 0.24 - 0.5 * sl)), (0.11, 0.008, sl), rot)
            add_box(bm_red,   base + rot @ Vector((sx + 0.01, ty - 0.006, z_top_pb - 0.18)), (0.12, 0.024, 0.12), rot)
        for k in range(4):
            cx_t = 0.26 * width + k * 0.065 * width
            add_box(bm_steel, base + rot @ Vector((cx_t, ty, z_top_pb - 0.42)), (0.016, 0.014, 0.46), rot)
            add_box(bm_blue,  base + rot @ Vector((cx_t - 0.03, ty - 0.01, z_top_pb - 0.22)), (0.08, 0.022, 0.036), rot)
            add_box(bm_yellow,base + rot @ Vector((cx_t - 0.03, ty - 0.01, z_top_pb - 0.52)), (0.08, 0.022, 0.036), rot)

        for k in range(4):
            hx = -0.40 * width + k * 0.11 * width
            add_box(bm_oak,  base + rot @ Vector((hx, ty, z_bot_pb + 0.34)), (0.026, 0.022, 0.34), rot)
            add_box(bm_iron, base + rot @ Vector((hx, ty - 0.006, z_bot_pb + 0.50)), (0.12, 0.038, 0.042), rot)
        for k in range(8):
            sdx = 0.04 * width + k * 0.048 * width
            h_col = bm_red if k % 3 == 0 else (bm_yellow if k % 3 == 1 else bm_blue)
            add_box(h_col,    base + rot @ Vector((sdx, ty - 0.006, z_bot_pb + 0.48)), (0.028, 0.028, 0.12), rot)
            add_box(bm_steel, base + rot @ Vector((sdx, ty, z_bot_pb + 0.28)), (0.010, 0.010, 0.28), rot)

    add_pegboard_tool_wall(8.95, -4.15, yaw_deg=0.0, width=3.10, freestanding=True)
    add_pegboard_tool_wall(-10.65, -1.65, yaw_deg=0.0, width=2.80, freestanding=True)
    add_pegboard_tool_wall(-4.40, 8.35, yaw_deg=0.0, width=2.80, freestanding=True)

    # =========================================================================
    # 5. 2F MEZZANINE DESIGN & ELECTRONICS WORKTABLES W/ DUAL CAD MONITORS
    # =========================================================================
    for _name, fz, cx, cy, yaw_deg, w, d, h in MEZZ_TABLE_SPECS:
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, fz))
        add_beveled_box(bm_oak, base + rot @ Vector((0.0, 0.0, h - 0.025)), (w, d, 0.050), bevel_w=0.008, rot=rot)
        for sx in (-0.46 * w, 0.46 * w):
            add_box(bm_frame, base + rot @ Vector((sx, 0.0, 0.5 * (h - 0.048))), (0.055, d - 0.12, h - 0.048), rot)
        add_box(bm_frame, base + rot @ Vector((0.0, 0.0, 0.22)), (w - 0.16, 0.045, 0.045), rot)
        for mx in (-0.58, 0.58):
            mp = base + rot @ Vector((mx, -0.06, h))
            add_box(bm_steel, mp + Z_AXIS * 0.11, (0.05, 0.05, 0.22), rot)
            add_box(bm_frame, mp + rot @ Vector((0.0, 0.0, 0.34)), (0.58, 0.036, 0.35), rot)
            for sgn, yo in ((1.0, 0.020), (-1.0, -0.020)):
                add_screen_quad([
                    mp + rot @ Vector((-0.26 * sgn, yo, 0.19)),
                    mp + rot @ Vector(( 0.26 * sgn, yo, 0.19)),
                    mp + rot @ Vector(( 0.26 * sgn, yo, 0.49)),
                    mp + rot @ Vector((-0.26 * sgn, yo, 0.49)),
                ])
        add_box(bm_yellow, base + rot @ Vector((-0.42 * w, 0.26, h + 0.055)), (0.24, 0.22, 0.11), rot)
        add_box(bm_blue,   base + rot @ Vector(( 0.42 * w, 0.26, h + 0.055)), (0.24, 0.22, 0.11), rot)

    # =========================================================================
    # 6. WORKSHOP SHELVING BAYS PACKED WITH YELLOW & BLUE ORGANIZER BINS!
    # =========================================================================
    for idx_sh, (_name, fz, cx, cy, yaw_deg, w, d, h, shelves) in enumerate(SHELF_SPECS):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, fz))
        for sx in (-0.5 * w + 0.025, 0.5 * w - 0.025):
            for sy in (-0.5 * d + 0.025, 0.5 * d - 0.025):
                add_box(bm_frame, base + rot @ Vector((sx, sy, 0.5 * h)), (0.045, 0.045, h), rot)
        for sk in range(shelves + 1):
            zh = 0.08 + sk * (h - 0.14) / float(shelves)
            add_box(bm_oak, base + rot @ Vector((0.0, 0.0, zh)), (w, d, 0.032), rot)
            if sk < shelves:
                n_bins = 4 if w >= 2.20 else 3
                bw = (w - 0.24) / float(n_bins) - 0.06
                bh = min(0.28, (h - 0.14) / float(shelves) * 0.62)
                for bk in range(n_bins):
                    bx = -0.5 * w + 0.12 + (bk + 0.5) * ((w - 0.24) / float(n_bins))
                    bm_bin = bm_yellow if ((bk + sk + idx_sh) % 2 == 0) else bm_blue
                    add_box(bm_bin, base + rot @ Vector((bx, -0.02, zh + 0.016 + 0.5 * bh)), (bw, d - 0.10, bh), rot)
                    add_box(bm_steel, base + rot @ Vector((bx, -0.5 * d + 0.046, zh + 0.016 + 0.58 * bh)),
                            (bw * 0.40, 0.012, 0.045), rot)

    # =========================================================================
    # 7. SUSPENDED LINEAR WARM LED WORKSHOP PENDANT BARS (`>= 2.60 m` CLEAR!)
    # =========================================================================
    pendant_bars = [
        (-3.55, -6.20, 3.25, 2.20, 0.0, 5.20),
        (-0.25, -4.45, 3.25, 2.00, 0.0, 6.80),
        ( 6.70, -6.15, 3.25, 2.20, 0.0, 5.50),
        ( 3.50,  1.65, 6.55, 2.40, 0.0, 8.80),
        ( 7.50,  1.65, 6.55, 2.40, 0.0, 8.20),
        (-3.60,  4.85, 6.35, 2.10, 0.0, 7.60),
    ]
    for lx, ly, lz, llen, lyaw, z_ceil_est in pendant_bars:
        z_rod_top = min(z_ceil_est, eval_soffit_z_at_x(lx, ly) - 0.02)
        if z_rod_top <= lz + 0.15:
            continue
        rot = Matrix.Rotation(math.radians(lyaw), 4, "Z")
        add_box(bm_frame, (lx, ly, lz + 0.025), (llen, 0.11, 0.05), rot)
        add_box(bm_led,   (lx, ly, lz - 0.008), (llen - 0.06, 0.075, 0.024), rot)
        for rx_off in (-0.38 * llen, 0.38 * llen):
            p_r = Vector((lx, ly, 0.0)) + rot @ Vector((rx_off, 0.0, 0.0))
            add_cylinder(bm_steel, (p_r.x, p_r.y, lz + 0.04), (p_r.x, p_r.y, z_rod_top), 0.008, 6)

    for b in (bm_oak, bm_frame, bm_blue, bm_yellow, bm_red, bm_steel, bm_iron,
              bm_cnc, bm_cnc_glass, bm_led, bm_scr, bm_ctrl):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("workshop_benches_oak",    bm_oak,       mats["oak"],              smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("workshop_bench_frames",   bm_frame,     mats["frame"],            smooth=False, uv_scale=1.0),
        hst.link_mesh("workshop_drawers_blue",   bm_blue,      mats["workshop_blue"],    smooth=False, uv_scale=0.70),
        hst.link_mesh("workshop_bins_yellow",    bm_yellow,    mats["organizer_yellow"], smooth=False, uv_scale=0.80),
        hst.link_mesh("workshop_tools_red",      bm_red,       mats["tool_red"],         smooth=False, uv_scale=1.0),
        hst.link_mesh("workshop_hardware_steel", bm_steel,     mats["steel"],            smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("workshop_machines_iron",  bm_iron,      mats["dark_steel"],       smooth=True, sharp_deg=35.0, uv_scale=0.80),
        hst.link_mesh("cnc_enclosures_white",    bm_cnc,       mats["cnc_white"],        smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("cnc_chamber_glass",       bm_cnc_glass, mats["glass"],            smooth=False, uv_scale=0.50),
        hst.link_mesh("workshop_pendant_leds",   bm_led,       mats["led"],              smooth=False, uv_scale=1.0),
        hst.link_mesh("workshop_hmi_screens",    bm_scr,       mats["screen"],           smooth=False, auto_uv=False),
        hst.link_mesh("workshop_ctrl_panels",    bm_ctrl,      mats["control_panel"],    smooth=True, sharp_deg=35.0, uv_scale=0.80),
    ]


# ---------------------------------------------------------------------------
# Stage 5: Elliptical Architectural Plinth Platform (`lo[2] == 0.000`,
#          Step-Free Perimeter Apron Ramp -> Polished Concrete `Z = 0.120 m`)
# ---------------------------------------------------------------------------
def build_elliptical_platform(mats):
    bm_plat = bmesh.new()
    bm_joints = bmesh.new()

    n_ang = 84
    ring_spec = [
        (0.45, FLOOR_1F_Z),
        (0.84, FLOOR_1F_Z),
        (0.955, 0.048),
        (1.00, GROUND_Z),
    ]

    def oval_xy(ang: float, frac: float) -> tuple[float, float]:
        ca, sa = math.cos(ang), math.sin(ang)
        sx = math.copysign(abs(ca) ** 0.90, ca)
        sy = math.copysign(abs(sa) ** 0.90, sa)
        return PLAT_RX * frac * sx, PLAT_RY * frac * sy

    v_center_top = bm_plat.verts.new((0.0, 0.0, FLOOR_1F_Z))
    v_center_bot = bm_plat.verts.new((0.0, 0.0, GROUND_Z))

    top_rings = []
    for frac, z_r in ring_spec:
        ring = []
        for k in range(n_ang):
            ang = math.tau * k / n_ang
            x, y = oval_xy(ang, frac)
            ring.append(bm_plat.verts.new((x, y, z_r)))
        top_rings.append(ring)

    outer_ring = top_rings[-1]
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        bm_plat.faces.new((v_center_top, top_rings[0][k], top_rings[0][kn]))
        bm_plat.faces.new((v_center_bot, outer_ring[kn], outer_ring[k]))

    for r_i in range(len(top_rings) - 1):
        ra, rb = top_rings[r_i], top_rings[r_i + 1]
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_plat.faces.new((ra[k], rb[k], rb[kn], ra[kn]))

    # Architectural radial expansion joints + outer stone trim ring matching clean image!
    for k in range(0, n_ang, 3):
        ang = math.tau * k / n_ang
        x0, y0 = oval_xy(ang, 0.84)
        x1, y1 = oval_xy(ang, 0.955)
        hst.add_beam(bm_joints, (x0, y0, FLOOR_1F_Z + 0.002), (x1, y1, 0.050), 0.022, 0.006)
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        a0, a1 = math.tau * k / n_ang, math.tau * kn / n_ang
        p0 = Vector((*oval_xy(a0, 0.955), 0.050))
        p1 = Vector((*oval_xy(a1, 0.955), 0.050))
        hst.add_beam(bm_joints, p0, p1, 0.055, 0.010)

    for b in (bm_plat, bm_joints):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("workshop_apron_platform", bm_plat,   mats["concrete_floor"], smooth=False, uv_scale=0.30),
        hst.link_mesh("workshop_apron_joints",   bm_joints, mats["dark_stone"],     smooth=False, uv_scale=0.50),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Walkable 2-Storey Collision (`collision.json`) + `walk_spec.json`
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

    def add_ramp_quad(p00, p10, p11, p01):
        for tri in ((p00, p10, p11), (p00, p11, p01)):
            n = (tri[1] - tri[0]).cross(tri[2] - tri[0])
            if n.z < 0:
                tri = tri[::-1]
            walk_tris.append([[round(v, 3) for v in p] for p in tri])

    for name in ("workshop_apron_platform", "mezzanine_oak_stair"):
        o = bpy.data.objects.get(name)
        if not o:
            continue
        mesh = o.data
        mesh.calc_loop_triangles()
        M = o.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length * 0.5 < 1e-4:
                continue
            n.normalize()
            if n.z < 0.85:
                continue
            cz = sum(p.z for p in pts) / 3.0
            if not (0.00 <= cz <= 0.16 or 3.80 <= cz <= 3.90):
                continue
            walk_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    for k in range(12):
        t0, t1 = k / 12.0, (k + 1) / 12.0
        xa = STAIR_X_BOT + t0 * (STAIR_X_TOP - STAIR_X_BOT)
        xb = STAIR_X_BOT + t1 * (STAIR_X_TOP - STAIR_X_BOT)
        za = FLOOR_1F_Z + t0 * (FLOOR_2F_Z - FLOOR_1F_Z)
        zb = FLOOR_1F_Z + t1 * (FLOOR_2F_Z - FLOOR_1F_Z)
        add_ramp_quad(
            Vector((xa, STAIR_Y0, za)), Vector((xb, STAIR_Y0, zb)),
            Vector((xb, STAIR_Y1, zb)), Vector((xa, STAIR_Y1, za)),
        )

    for name in ("architectural_glass", "cnc_enclosures_white", "workshop_benches_oak"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_filter=6.80)

    def add_barrier_wall(p0, p1, z0, z1):
        a0, a1 = Vector((p0[0], p0[1], z0)), Vector((p1[0], p1[1], z0))
        b0, b1 = Vector((p0[0], p0[1], z1)), Vector((p1[0], p1[1], z1))
        for tri in ((a0, a1, b1), (a0, b1, b0)):
            wall_tris.append([[round(v, 3) for v in p] for p in tri])

    add_barrier_wall((+0.12, -1.55), (+11.90, -1.55), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)
    add_barrier_wall((-7.35, +0.12), ( +0.12, +0.12), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)
    add_barrier_wall((-7.35, -7.65), ( -7.35, +0.12), FLOOR_2F_Z, FLOOR_2F_Z + 1.25)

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
    add_mesh_tris(dup, wall_tris, nz_max=0.55, z_max_filter=6.50)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    f1 = FLOOR_1F_Z
    f2 = FLOOR_2F_Z
    st_y = 0.5 * (STAIR_Y0 + STAIR_Y1)

    stair_up_pts = [
        [round(STAIR_X_BOT + (STAIR_X_TOP - STAIR_X_BOT) * k / 12.0, 3),
         round(st_y, 3),
         round(f1 + (f2 - f1) * k / 12.0, 3)]
        for k in range(13)
    ]

    route_main_and_mezz = [
        [ 0.00, -11.00, f1],        # Front -Y flat apron (seamless from street ramp!)
        [ 0.00,  -9.42, f1],        # Straight through opened centered double glass doors!
        [ 0.00,  -7.55, f1],        # Ground workshop arrival bay
        [ 3.50,  -7.55, f1],        # Walk east past front-left workbench
        [ 3.50,  -4.45, f1],        # View enclosed CNC machines & right workbench + drill press!
        [ 1.85,  -4.20, f1],        # Open aisle between center workbench & CNC bay
        [ 1.85,  -2.60, f1],        # Clear main cross-aisle
        [-1.80,  -2.60, f1],        # Cross main workshop aisle
        [-5.60,  -2.60, f1],        # Approach foot of straight timber staircase
        [-8.05,  -2.60, f1],        # Clear bottom landing approach (clear of left pier!)
        [-8.05,  st_y,  f1],        # Align dead-center with straight timber stair!
        *stair_up_pts,              # Ascend 24 risers @ 0.1554 m cleanly to 2F mezzanine!
        [ 1.40,  st_y,  f2],        # 2F Mezzanine top landing overlooking main workshop bay!
        [ 4.20,  -0.35, f2],        # Walk along main mezzanine glass balustrade overlooking CNCs!
        [ 9.75,  -0.35, f2],        # East mezzanine gallery overlook (clear of east design table!)
        [ 9.75,   4.15, f2],        # Walk around behind 2F design & electronics worktables
        [ 1.80,   4.15, f2],        # Center mezzanine circulation gallery
        [ 1.80,   2.20, f2],        # Turn cleanly into north mezzanine bridge
        [-4.50,   2.20, f2],        # Cross north mezzanine bridge (overlooking staircase!)
        [-8.80,   2.20, f2],        # Enter 2F `-X` studio storage & maker gallery!
        [-8.80,  -2.20, f2],        # View yellow/blue organizer bin racks & west glass bay!
    ]

    w_mid_x = 0.5 * (WEST_DOOR_X0 + WEST_DOOR_X1)
    w_mid_y = 0.5 * (front_west_glazing_y(WEST_DOOR_X0) + front_west_glazing_y(WEST_DOOR_X1))
    # Route swings cleanly IN FRONT of the front-left crossover arch leg (foot at X=-7.35, Y=-9.85)!
    route_studio_and_rear = [
        [ 0.00, -11.00, f1],        # Front -Y flat apron
        [-4.80, -11.00, f1],        # Walk west across open front apron
        [-7.60, -11.15, 0.098],     # Swing smoothly in front of crossover arch leg (> 0.85 m clear!)
        [round(w_mid_x, 3), round(w_mid_y - 1.35, 3), 0.105],  # Outside `west_studio_door`
        [round(w_mid_x, 3), round(w_mid_y + 1.15, 3), f1],     # Straight through opened `west_studio_door`!
        [-8.35,  -4.20, f1],        # Inside `-X` workshop studio bay (beside pegboard & Bench 4!)
        [-8.35,   2.40, f1],        # Walk north through open valley passage into rear workshop!
        [-2.80,   4.20, f1],        # Rear workshop aisle under mezzanine
        [ 1.50,   5.60, f1],        # Align dead-center with `rear_service_door`
        [ 1.50,   9.40, f1],        # Straight through opened `rear_service_door`!
        [ 1.50,  10.95, f1],        # Out onto smooth rear `+Y` service apron!
    ]

    def subdivide_route(pts, max_seg=2.4):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            n = max(1, int(math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / max_seg)))
            for k in range(1, n + 1):
                t = k / n
                out.append([round(a[j] + (b[j] - a[j]) * t, 3) for j in range(3)])
        return out

    walk_spec = {
        "id": "civic_workshop",
        "routes": [
            {"name": "entry_fablab_stair_mezzanine", "prepend_access": True, "points": subdivide_route(route_main_and_mezz)},
            {"name": "west_studio_and_rear_service", "prepend_access": True, "points": subdivide_route(route_studio_and_rear)},
        ],
        "door_checks": [
            {"name": "front_entry_left",  "from": [-0.74, -10.75, f1], "to": [-0.74, -8.10, f1]},
            {"name": "front_entry_right", "from": [ 0.74, -10.75, f1], "to": [ 0.74, -8.10, f1]},
            {"name": "west_studio_door",  "from": [round(w_mid_x, 3), round(w_mid_y - 1.30, 3), f1],
                                          "to":   [round(w_mid_x, 3), round(w_mid_y + 1.30, 3), f1]},
            {"name": "rear_service_door", "from": [ 1.50,   8.05, f1], "to": [ 1.50, 10.75, f1]},
        ],
        "barriers": [
            {"name": "front_glazing_east",    "from": [ 6.15, -10.60, f1], "to": [ 6.15, -7.80, f1]},
            {"name": "front_glazing_west",    "from": [-3.90, -10.70, f1], "to": [-3.90, -8.10, f1]},
            {"name": "east_arch_shell",       "from": [11.80,   0.50, f1], "to": [14.80,  0.50, f1]},
            {"name": "rear_glazing_west",     "from": [-3.20,   8.00, f1], "to": [-3.20, 10.80, f1]},
            {"name": "mezz_front_balustrade", "from": [ 4.20,  -0.45, f2], "to": [ 4.20, -2.65, f2]},
            {"name": "mezz_stair_balustrade", "from": [-3.80,   1.20, f2], "to": [-3.80, -0.95, f2]},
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
            hst.box_project_uv(o, scale=0.45, layer_name="UVMap")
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
        island_margin=0.0010, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

    def uv_coverage_area(objs):
        tot = 0.0
        for obj in objs:
            obj.data.calc_loop_triangles()
            uv = obj.data.uv_layers["UVLightmap"]
            c = np.empty((len(obj.data.loops), 2), "f4")
            uv.data.foreach_get("uv", c.ravel())
            lp = np.empty((len(obj.data.loop_triangles), 3), "i4")
            obj.data.loop_triangles.foreach_get("loops", lp.ravel())
            tuv = c[lp]
            tot += float(0.5 * np.abs(
                (tuv[:, 1, 0] - tuv[:, 0, 0]) * (tuv[:, 2, 1] - tuv[:, 0, 1])
                - (tuv[:, 2, 0] - tuv[:, 0, 0]) * (tuv[:, 1, 1] - tuv[:, 0, 1])
            ).sum())
        return tot

    for shape, margin in [
        ("CONCAVE", 0.0022), ("CONCAVE", 0.0028),
        ("CONVEX",  0.0026), ("AABB",    0.0030), ("AABB", 0.0038),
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
        bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
        bpy.ops.object.mode_set(mode="OBJECT")
        cov = uv_coverage_area(bake_objs)
        conflicts = receivers(bake_objs, size)[3]
        print(f"UV1 packing {shape} margin={margin} -> overlapping texels = {conflicts}, uv_area = {cov:.3f}", flush=True)
        if not conflicts and cov >= 0.20:
            bpy.context.scene["lighting_pack"] = f"{shape} {margin} (area={cov:.3f})"
            return bake_objs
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
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            cov = uv_coverage_area(bake_objs)
            conflicts = receivers(bake_objs, size)[3]
            print(f"UV1 repacked {shape} margin={margin} -> overlapping texels = {conflicts}, uv_area = {cov:.3f}", flush=True)
            if not conflicts and cov >= 0.20:
                bpy.context.scene["lighting_pack"] = f"{shape} {margin} (area={cov:.3f})"
                return bake_objs
    raise ValueError("UV1 charts still overlap (or collapsed) on the 1024x1024 lighting grid")


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=128):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="d3-civic-workshop"):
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
        # Bilateral denoise_and_dilate handles bake smoothing in NumPy; keeping Cycles bake
        # denoiser off avoids 100 MB+ OIDN scratch allocs per object on 25-part multi-bake!
        scene.cycles.use_denoising = False
        scene.render.use_simplify = True
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = "512"
        if hasattr(scene.cycles, "use_tiling"):
            scene.cycles.use_tiling = True
            scene.cycles.tile_size = 512
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=96.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.24, 0.25, 0.22, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "cnc_chamber_glass"):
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

        def run_bake(bake_type: str):
            try:
                bpy.ops.object.bake(type=bake_type)
            except RuntimeError as exc:
                if "memory" in str(exc).lower() and scene.cycles.device != "CPU":
                    print(f"[bake] GPU OOM during {bake_type}; falling back to CPU Cycles...", flush=True)
                    scene.cycles.device = "CPU"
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

        print("BAKE 1/3: Cycles Architectural AO (3.2 m)...", flush=True)
        world.light_settings.distance = 3.2
        img_ao = setup_bake_image("_BakeAO")
        run_bake("AO")
        ao_raw, bake_mask = read_bake(img_ao)
        bpy.data.images.remove(img_ao)
        if bake_mask.mean() < 0.15 or ao_raw[bake_mask].std() < 0.01:
            raise RuntimeError(f"Empty/flat AO bake detected: mask={bake_mask.mean():.3f}")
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

        print("BAKE 3/3: Cycles Warm Workshop Fablab & Mezzanine GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.55

        bake_lights = []
        for lname, loc, energy, radius in [
            ("_BL_1F_FrontL", (-3.20, -6.00, 3.30),  680, 1.10),
            ("_BL_1F_Center", ( 0.80, -4.80, 3.50),  780, 1.20),
            ("_BL_1F_FrontR", ( 6.80, -5.80, 3.30),  720, 1.10),
            ("_BL_1F_CNC",    ( 5.00, -1.80, 3.10),  650, 1.00),
            ("_BL_1F_Studio", (-10.20, -3.50, 3.10), 540, 0.90),
            ("_BL_1F_Rear",   ( 1.20,  5.50, 3.10),  560, 1.00),
            ("_BL_2F_MainW",  ( 2.80,  1.80, 6.80),  820, 1.20),
            ("_BL_2F_MainE",  ( 7.60,  1.80, 6.60),  780, 1.10),
            ("_BL_2F_North",  (-3.50,  4.80, 6.30),  620, 1.00),
            ("_BL_2F_Studio", (-10.00, -1.20, 6.10), 540, 0.90),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.74, 0.40)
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
    if tripo_sha != EXPECTED_TRIPO_SHA256:
        raise ValueError(f"Tripo draft SHA256 mismatch: {tripo_sha} != {EXPECTED_TRIPO_SHA256}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_workshop_materials(a.scans)

    shell, shell_aux, finish = build_ceramic_shell_and_soffits(mats)
    pv_objs, laminate = build_pv_laminates(shell, mats)
    glz_objs, door_records = build_glazing_mezzanine_stair_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    eq_objs = build_maker_equipment_and_fixtures(mats)
    site_objs = build_elliptical_platform(mats)

    # CRITICAL ORDER: civic_workshop_shell FIRST, solar_pv_arrays IMMEDIATELY BEFORE solar_pv_frames!
    all_objs = [shell, *pv_objs, *shell_aux, *glz_objs, *eq_objs, *site_objs]
    total_tris = 0
    for o in all_objs:
        co = np.empty((len(o.data.vertices), 3), dtype="f4")
        o.data.vertices.foreach_get("co", co.ravel())
        if len(co) and float(co[:, 2].min()) < GROUND_Z:
            co[:, 2] = np.maximum(co[:, 2], GROUND_Z)
            o.data.vertices.foreach_set("co", co.ravel())
            o.data.update()
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "civic_workshop"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"AAA-ARCH civic_workshop: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"size={np.round(hi - lo, 3).tolist()}",
        flush=True,
    )
    if not (36000 <= total_tris <= 54000):
        print(f"WARNING: total_tris={total_tris} outside target [36000, 54000]!", flush=True)
    if total_tris > 54000:
        raise ValueError(f"Architecture exceeds 54,000 LOD0 budget ({total_tris})")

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
        "id": "civic_workshop",
        "kind": "civic",
        "floors": 2,
        "backend": "Class-A twin interlocking parabolic maker workshop + coupled 2-field PV + 2F walkable fablab, CNC bay & mezzanine + CC0 instanced prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], FLOOR_1F_Z]],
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
        "shell_finish": finish,
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            "interactive_doors.py": hst.sha256_file(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": hst.sha256_file(Path(hst.__file__)),
            "shell_finish.py": hst.sha256_file(Path(shell_finish.__file__)),
            "shell_joinery.py": hst.sha256_file(Path(sj.__file__)),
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
