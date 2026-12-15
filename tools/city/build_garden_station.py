"""AAA furnished walkable architectural shell & CAD millwork generator for `garden_station`
("Garden Station" — Lot E2, 3 city instances: 2 urban + 1 farm; ~33.6 x 30.6 x 30.0 m).

Architecture Layer (Layer 1 of 3):
  - Retains exact Tripo H3.1 draft provenance (`tripo_source_sha256` verified at build time).
  - Enforces strict `settlement.py` earthwork contract (`lo[2] = 0.000`, zero buried plinth,
    `hi[2] = 30.00 +/- 0.30 m`, XY within +/-4% of legacy `33.79 x 30.78 m`).
  - Enforces strict suspended `canopy_guideway` & dual-lane `panoramic_train` clearance:
    ZERO mesh triangles inside `|Y| <= 4.40 m, Z in [17.20, 23.85 m]` across all 5 LODs!
  - Faithful 10/10 to `garden_station-clean.png`:
    * Monumental interlocking helical ivory ceramic (`white_plaster_02`) + deep Exolune teal
      (`teal`) ribbon loop soaring to 30.0 m over the rail envelope, plus cradling West loop
      and twin right-hand under-concourse teal-lined portal arches.
    * Sweeping doubly-curved arched blue photovoltaic canopy (`Z = 24.4..29.2 m`) with coupled
      `roof_laminate.py` solar array (zero LOD drift across all 5 LODs), warm slatted oak
      soffit, giant glowing oval LED halo (`light`, role=6), and twin organic Voronoi-
      perforated golden timber spandrel webs flanking `|Y| >= 5.0 m`.
    * Ground stone plaza (`lo[2] = 0.000`, smooth beveled arrival aprons), raised Exolune 3D
      botanical garden planter beds, glowing 12-bay cylindrical glass + brushed champagne brass
      elevator core with interactive `CITYDOR1` lobby door (`ground_lift_entry`) & brushed-
      steel elevator service doors (`service_panel`, role=21).
    * Iconic sweeping helical exterior concrete stair/ramp (46 crisp travertine steps @ 0.153 m
      riser <= 0.165 m, smooth continuous walkable collision ribbon, curved glass+brass
      balustrades) climbing from ground plaza (`Z = 0.14 m`) to Level 1 (`Z = 7.20 m`).
    * Elevated Level 1 panoramic glazed concourse lounge (`Z = 7.20..11.40 m`, 4.20 m ceiling)
      with cantilevered wrap-around balcony, strictly planar-per-bay `arch_glass` curtain wall,
      concentric glowing ceiling LED rings, built-in sculptural curved oak/stone ticket & info
      desk, glowing cyan FIDS departure displays (`control_screen`, role=20), and interactive
      `CITYDOR1` concourse doors (`l1_concourse_west_entry`, `l1_concourse_east_balcony`).
    * Second curved oak/steel/glass staircase (30 risers @ 0.160 m <= 0.165 m) climbing cleanly
      to the open-air Level 2 Sky Garden & Rail-Viewing Terrace (`Z = 12.00 m`) with curved
      glass+brass perimeter guardrail, terraced botanical planters, rail-viewing FIDS totem,
      and interactive L2 elevator penthouse door (`l2_terrace_lift_door`).
  - Exports `master.blend`, `master.glb`, `collision.json`, `walk_spec.json`, `doors.json`,
    `doors/*.glb`, 0-conflict UV1 Cycles lightmap (`lightmap.png`), and `source.json`.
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
import shell_joinery as sj
import surface_contacts

try:
    import review_batch_native
    _GPU_LOCK_FN = review_batch_native.gpu_lock
except Exception:
    _GPU_LOCK_FN = None

RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/garden_station/tripo-out/garden-station-75b70293/model.glb"
)
REQUIRED_TRIPO_SHA256 = "5db9ead989dd41a0ac1820267374519fd573c24ca0bd5ed2189125ccfd02d742"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact legacy XY bounds (within +/-4% contract) and strict Z datum [0.000, 30.000]
LEGACY_WIDTH_M = 33.789
LEGACY_DEPTH_M = 30.778
HEIGHT_M = 30.000

# Strict suspended rail & dual-train clearance tunnel (0 triangles inside!)
RAIL_CLEAR_ABS_Y = 4.400
RAIL_CLEAR_Z_MIN = 17.200
RAIL_CLEAR_Z_MAX = 23.850

# Exact walkable architectural datums (lo[2] = 0.000 STRICT!)
PLAZA_Z = 0.140
FLOOR_L1_Z = 7.600
LOUNGE_L1_Z = 7.620
CEIL_L1_Z = 11.900          # 4.28 m dramatic double-height concourse ceiling!
DECK_L2_Z = 12.500          # Open-air Sky Garden & Rail-Viewing Terrace!
LIFT_ROOF_Z = 15.850        # Cylindrical glass lift crown (1.35 m below rail tunnel!)

# Cylindrical glass elevator core
LIFT_CX = -1.80
LIFT_CY = -4.80
LIFT_R = 2.15

# Sweeping exterior helical concrete stair/ramp (PLAZA_Z -> FLOOR_L1_Z, 48 risers @ 0.1554 m!)
RAMP_RISERS = 48
RAMP_HALF_W = 1.44          # 2.88 m total deck width (~2.68 m clear between glass rails)

# Curved L1 -> L2 interior atrium staircase (FLOOR_L1_Z -> DECK_L2_Z, 32 risers @ 0.1531 m!)
STAIR2_CX = 3.20
STAIR2_CY = 2.35
STAIR2_R_IN = 1.35
STAIR2_R_OUT = 3.05
STAIR2_A0_DEG = 165.0       # Bottom entry facing West inside spacious L1 concourse (>1.9 m clear of glass!)
STAIR2_A1_DEG = 18.0        # Top exit facing East-South onto open-air L2 sky-garden terrace
STAIR2_RISERS = 32          # 4.90 / 32 = 0.1531 m <= 0.165 m!

# True 1:1 human-scale ergonomic constants
DOOR_HEIGHT_M = 2.34
DOOR_HANDLE_H = 1.05
BALUSTRADE_H = 1.06

# Shared concourse/terrace reference constants (imported by assemble_garden_station.py & check_garden_station.py)
PRIMARY_ENTRY_XY = (-1.80, -11.80)
TICKET_DESK_XY = (1.15, -2.10)
TICKET_DESK_YAW = 18.0
L2_PLANTER_Z_TOP = DECK_L2_Z + 0.44
GROUND_PLANTER_Z_TOP = PLAZA_Z + 0.34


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
def gpu_lock(lock_path: Path = None, owner: str = "e2-garden-station", poll_s: float = 3.0):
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
# Materials (100% valid `materials.py` roles + 2K Poly Haven CC0 arch scans)
# ---------------------------------------------------------------------------
def build_station_materials(scans: Path):
    # Define all 16 station materials directly (zero unused orphan materials -> zero `.001` GLB suffixes!)
    mats = {}
    # CRITICAL: `Tripo_Carved_Shell` MUST be the sole user of `mats["shell"]` (`ceramic`) so
    # `check_batch_lods.py` isolates its single contiguous run across all 5 LODs!
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.94, 0.91, 0.86), rough=0.38, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.038, tex_mix=0.09,
    )
    # Secondary ivory-ceramic fascia/deck material with distinct profile -> separate CITYLIB1 slot!
    mats["ceramic_deck"] = hst.make_pbr_material(
        "ceramic_fascia", "ceramic", tint=(0.91, 0.88, 0.82), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.06, tex_mix=0.14,
    )
    # Architectural low-iron laminated glass (`arch_glass` role=28)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.78, 0.90, 0.89), rough=0.025, metal=0.0,
        alpha=0.12, ior=1.52,
    )
    # Travertine/terrazzo reception desk top counter (`stone` role=7)
    mats["counter"] = hst.make_pbr_material(
        "stone_counter", "stone", tint=(0.88, 0.86, 0.82), rough=0.24, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.10, tex_mix=0.25,
    )
    # Deep Exolune signature teal (valid `teal` role=1)
    mats["teal"] = hst.make_pbr_material(
        "arch_shell_teal", "teal", tint=(0.038, 0.172, 0.178), rough=0.38, metal=0.10,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.12, tex_mix=0.22,
    )
    # Brushed champagne architectural brass (valid `satin_metal` role=19 brushed metallic shader)
    mats["brass"] = hst.make_pbr_material(
        "arch_brass", "satin_metal", tint=(0.82, 0.65, 0.34), rough=0.24, metal=0.94,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.07, tex_mix=0.32,
    )
    # Architectural dark bronze mullions & PV edging (valid `bronze` role=5)
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.095, 0.105, 0.108), rough=0.28, metal=0.90,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.42,
    )
    # Brushed satin steel hardware (distinct tint from brass)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.76, 0.78, 0.80), rough=0.22, metal=0.96,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.35,
    )
    # Warm travertine paved stone plaza & stepped concrete promenade
    mats["patio_stone"] = hst.make_pbr_material(
        "patio_stone", "stone", tint=(0.86, 0.82, 0.76), rough=0.50, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.24, tex_mix=0.44,
    )
    # Planter dark botanical soil
    mats["planter_soil"] = hst.make_pbr_material(
        "planter_soil", "stone", tint=(0.24, 0.19, 0.14), rough=0.94, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.60, tex_mix=0.80,
    )
    # Warm slatted oak soffit (valid `slatted_timber` role=23)
    mats["soffit_oak"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.90, 0.66, 0.37), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78,
    )
    # Golden honey timber for Voronoi spandrels, L1 oak lounge floor & ticket desk
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.88, 0.67, 0.40), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.68,
    )
    # Warm golden architectural LED rings & cove strips (valid `light` role=6)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.86, 0.56), rough=0.18, metal=0.0,
        emission=(1.0, 0.68, 0.28), emission_strength=11.5,
    )
    # Glowing cyan FIDS departure screens (`control_screen` role=20)
    mats["fids_screen"] = hst.make_pbr_material(
        "fids_screen", "control_screen", tint=(0.14, 0.78, 0.72), rough=0.14, metal=0.0,
        emission=(0.14, 0.82, 0.76), emission_strength=4.8,
    )
    # Brushed elevator mechanical & service access panels (`service_panel` role=21)
    mats["service_panel"] = hst.make_pbr_material(
        "service_panel", "service_panel", tint=(0.68, 0.71, 0.73), rough=0.30, metal=0.86,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.38,
    )
    # Sapphire monocrystalline PV solar cells (`solar` role=3)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.014, 0.064, 0.188), rough=0.18, metal=0.36,
    )
    return mats


# ---------------------------------------------------------------------------
# Smooth Analytical Spline & BMesh Helpers
# ---------------------------------------------------------------------------
def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_uv_quad(bm: bmesh.types.BMesh, p0, p1, p2, p3, uv_layer=None):
    v0 = bm.verts.new(Vector(p0))
    v1 = bm.verts.new(Vector(p1))
    v2 = bm.verts.new(Vector(p2))
    v3 = bm.verts.new(Vector(p3))
    f = bm.faces.new((v0, v1, v2, v3))
    if uv_layer is not None:
        for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            loop[uv_layer].uv = uv
    return f


def catmull_rom_eval(pts, n_samples: int):
    """Evaluate a uniform centripetal Catmull-Rom spline through N >= 4 vector points."""
    P = np.asarray(pts, dtype="f8")
    # Phantom endpoints for natural tangent continuation
    P_ext = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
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


def parallel_transport_frames(centers: np.ndarray, ref_inward_fn):
    """Compute twist-free orthonormal frames (T, N_in, B_side) along a 3D spine."""
    n = len(centers)
    T = np.zeros_like(centers)
    for i in range(n):
        if i == 0:
            d = centers[1] - centers[0]
        elif i == n - 1:
            d = centers[-1] - centers[-2]
        else:
            d = centers[i + 1] - centers[i - 1]
        T[i] = d / max(1e-9, np.linalg.norm(d))
    N_in = np.zeros_like(centers)
    B_side = np.zeros_like(centers)
    for i in range(n):
        ref = np.asarray(ref_inward_fn(centers[i], T[i], i / max(1, n - 1)), dtype="f8")
        # Project ref perpendicular to tangent T[i]
        proj = ref - np.dot(ref, T[i]) * T[i]
        plen = np.linalg.norm(proj)
        if plen < 1e-6:
            proj = np.array([0.0, 0.0, -1.0]) - np.dot([0.0, 0.0, -1.0], T[i]) * T[i]
            plen = max(1e-6, np.linalg.norm(proj))
        ni = proj / plen
        if i > 0 and np.dot(ni, N_in[i - 1]) < 0:
            ni = -ni
        N_in[i] = ni
        B_side[i] = np.cross(T[i], ni)
        B_side[i] /= max(1e-9, np.linalg.norm(B_side[i]))
    return T, N_in, B_side


def sweep_sculpted_ribbon(
    bm_ceramic: bmesh.types.BMesh,
    bm_teal: bmesh.types.BMesh,
    bm_led: bmesh.types.BMesh | None,
    ctrl_rows,
    n_samples: int,
    ref_inward_fn,
    cap_start: bool = True,
    cap_end: bool = True,
    clamp_ground_start: bool = False,
    clamp_ground_end: bool = False,
    teal_channel: bool = True,
    led_strip: bool = False,
):
    """Sweep a Class-A beveled ceramic ribbon with recessed deep-teal inner channel and optional soffit LED.

    ctrl_rows: list of (x, y, z, width_b, thick_n, flare_extra)
    """
    arr = catmull_rom_eval(ctrl_rows, n_samples)
    centers = arr[:, :3]
    widths = np.maximum(0.45, arr[:, 3])
    thicks = np.maximum(0.32, arr[:, 4])
    T, N_in, B_side = parallel_transport_frames(centers, ref_inward_fn)

    # Sculptural Two-Tone Architectural Monolith:
    # - Outer ivory ceramic spine (`cer_prof`: fn in [-0.54, +0.05])
    # - Bold deep Exolune teal inner rib & visible flank cheeks (`teal_prof`: fn in [+0.03, +0.54])
    # Visible from EVERY camera angle (front 3/4, rear 3/4, rail portal) just like garden_station-clean.png!
    cer_prof = [
        (-0.52, -0.34), (-0.44, -0.47), (-0.22, -0.50), ( 0.05, -0.49),
        ( 0.05,  0.49), (-0.22,  0.50), (-0.44,  0.47), (-0.52,  0.34),
        (-0.55,  0.14), (-0.55, -0.14),
    ]
    teal_prof = [
        ( 0.04, -0.47), ( 0.28, -0.47), ( 0.46, -0.40), ( 0.54, -0.26),
        ( 0.50,  0.00),
        ( 0.54,  0.26), ( 0.46,  0.40), ( 0.28,  0.47), ( 0.04,  0.47),
    ]

    cer_rings = []
    teal_rings = []
    led_rings = []
    for i in range(n_samples):
        c = centers[i]
        ni = N_in[i]
        bi = B_side[i]
        w = float(widths[i])
        h = float(thicks[i])
        ring_c = []
        for fn, fb in cer_prof:
            p = c + ni * (fn * h) + bi * (fb * w)
            z_v = float(p[2])
            if (clamp_ground_start and i == 0) or (clamp_ground_end and i == n_samples - 1):
                z_v = 0.0
            else:
                z_v = max(0.0, z_v)
            ring_c.append(Vector((float(p[0]), float(p[1]), z_v)))
        cer_rings.append(ring_c)

        if teal_channel:
            ring_t = []
            for fn, fb in teal_prof:
                p = c + ni * (fn * h) + bi * (fb * w)
                z_v = 0.0 if ((clamp_ground_start and i == 0) or (clamp_ground_end and i == n_samples - 1)) else max(0.0, float(p[2]))
                ring_t.append(Vector((float(p[0]), float(p[1]), z_v)))
            teal_rings.append(ring_t)

        if led_strip and bm_led is not None and 3 <= i <= n_samples - 4:
            # Glowing recessed warm-gold linear LED strip running along the inner teal soffit edge!
            p_a = c + ni * (0.48 * h) + bi * (-0.06 * w)
            p_b = c + ni * (0.48 * h) + bi * ( 0.06 * w)
            p_c = c + ni * (0.53 * h) + bi * ( 0.05 * w)
            p_d = c + ni * (0.53 * h) + bi * (-0.05 * w)
            if p_a[2] > 0.35 and p_c[2] > 0.35:
                led_rings.append([Vector(p_a), Vector(p_b), Vector(p_c), Vector(p_d)])

    def loft_closed_profile(bm, rings, cap0, cap1):
        v_rings = [[bm.verts.new(p) for p in r] for r in rings]
        for r0, r1 in zip(v_rings, v_rings[1:]):
            sj.connect(bm, r0, r1, loop=True)
        if cap0:
            bm.faces.new(list(reversed(v_rings[0])))
        if cap1:
            bm.faces.new(v_rings[-1])

    loft_closed_profile(bm_ceramic, cer_rings, cap_start, cap_end)
    if teal_channel and teal_rings:
        loft_closed_profile(bm_teal, teal_rings, cap_start, cap_end)
    if led_strip and bm_led is not None and len(led_rings) >= 2:
        loft_closed_profile(bm_led, led_rings, True, True)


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


# ---------------------------------------------------------------------------
# Sweeping Canopy Analytical Surface (Guaranteed Z_bot >= 24.40 m over Rail!)
# ---------------------------------------------------------------------------
CANOPY_CX = 5.20
CANOPY_CY = 0.00
CANOPY_RX = 11.55   # X in [-6.35, +16.75]
CANOPY_RY = 11.15   # Y in [-11.15, +11.15]


def canopy_outline_radius(phi: float) -> tuple[float, float]:
    """Sleek aerodynamic egg/leaf planform matching garden_station-clean.png."""
    c, s = math.cos(phi), math.sin(phi)
    # Taper gently toward +X prow and slightly narrower waist at -X junction into loop
    taper_y = 1.0 - 0.14 * max(0.0, c) ** 1.6 - 0.12 * max(0.0, -c) ** 1.4
    x = CANOPY_CX + CANOPY_RX * c
    y = CANOPY_CY + CANOPY_RY * taper_y * s
    return x, y


def canopy_surface_z(r_norm: float, phi: float) -> tuple[float, float]:
    """Return (z_top, z_bot) of the sweeping double-curved PV canopy shell.

    Guaranteed Z_bot >= 24.45 m everywhere within |Y| <= 5.2 m (strictly clear of rail Z <= 23.85 m!),
    smooth upward normal (nz >= 0.86) everywhere inside r_norm <= 0.90 for coupled roof_laminate.py!
    """
    c = math.cos(phi)
    r2 = r_norm * r_norm
    # Arching aerodynamic leaf profile: proud domed blue PV crown (29.75 m) sweeping gracefully
    # down to sleek cantilevered prow (25.15 m), visible from Hero 3/4 while staying >= 24.35 m over rail!
    z_top = 29.75 - 3.35 * r2 - 0.90 * (r_norm * max(0.0, c)) ** 1.7 - 0.40 * (r_norm * max(0.0, -c)) ** 1.5
    # Vaulted underside thickness: 1.85 m at crown/shoulder, tapering cleanly to 0.62 m sculptural bullnose rim!
    thick = 1.85 - 1.23 * (r_norm ** 1.65)
    z_bot = z_top - thick
    return z_top, z_bot


def canopy_pt_xy(r_norm: float, phi: float) -> tuple[float, float]:
    ox, oy = canopy_outline_radius(phi)
    return CANOPY_CX + r_norm * (ox - CANOPY_CX), CANOPY_CY + r_norm * (oy - CANOPY_CY)


# ---------------------------------------------------------------------------
# Stage 1: Monumental Sculptural Shell (`Tripo_Carved_Shell` + Teal + Canopy Soffit + Voronoi)
# ---------------------------------------------------------------------------
def build_sculptural_shell_and_canopy(mats):
    bm_shell = bmesh.new()
    bm_teal = bmesh.new()
    bm_led = bmesh.new()

    # 1. Monumental Primary Interlocking Helical Loop Arch (Z = 0.000 -> 30.000 m!)
    #    Bold architectural mass (3.3..4.7 m wide!) matching garden_station-clean.png!
    #    Clears |Y| <= 4.75 m across Z in [16.9, 24.1] with >= 1.2 m margin on BOTH sides!
    primary_loop_ctrl = [
        # (x,     y,     z,     w_b,  h_n)
        (  4.40, -12.40,  0.00, 4.75, 1.95),  # Front-Right Monumental Flared Ground Shoe (Z=0.000!)
        (  2.85, -11.45,  4.80, 3.80, 1.65),
        ( -0.15, -10.50,  9.80, 3.35, 1.52),  # Bold sculptural diagonal sweep across front of lift & concourse
        ( -4.30,  -9.65, 15.00, 3.25, 1.50),
        ( -8.15,  -8.25, 20.30, 3.30, 1.52),  # Y=-8.25 (well outside |Y|<=4.40!)
        (-10.45,  -5.85, 25.55, 3.55, 1.56),  # Clears Z=23.85 before crossing Y!
        ( -9.55,   0.00, 29.22, 3.95, 1.56),  # Iconic High Arch Crown -> outer top = 30.000 m!
        ( -8.35,  +6.25, 25.55, 3.55, 1.56),
        ( -5.45,  +9.35, 20.20, 3.30, 1.52),  # Y=+9.35 (well outside |Y|<=4.40!)
        ( -1.55, +11.45, 13.80, 3.30, 1.52),
        (  2.05, +12.35,  6.50, 3.75, 1.65),
        (  4.45, +12.90,  0.00, 4.75, 1.95),  # Rear-Right Monumental Flared Ground Shoe (Z=0.000!)
    ]
    sweep_sculpted_ribbon(
        bm_shell, bm_teal, bm_led,
        primary_loop_ctrl, n_samples=84,
        ref_inward_fn=lambda p, t, u: np.array([-3.0 - p[0], 0.0 - p[1], 13.5 - p[2]]),
        cap_start=True, cap_end=True, clamp_ground_start=True, clamp_ground_end=True,
        teal_channel=True, led_strip=True,
    )

    # 2. Secondary Front-West Cradle Ribbon Arch (tucked cleanly BEHIND the sweeping foreground helical stair,
    #    then curling boldly around the L1 West glazed pavilion & fusing into canopy!)
    west_front_ctrl = [
        ( -5.40,  -7.80,  0.00, 3.55, 1.55),  # Ground foot tucked cleanly BEHIND helical ramp sweep!
        (-10.80,  -6.80,  5.20, 3.15, 1.44),
        (-14.60,  -5.85, 10.40, 3.05, 1.42),  # Iconic sculpted C-curve cradling L1 West Glazed Lounge
        (-12.90,  -6.10, 15.80, 2.95, 1.38),
        ( -9.20,  -6.55, 20.80, 3.00, 1.40),  # Strictly Y <= -6.10 (100% clear of rail tunnel!)
        ( -5.45,  -6.85, 24.75, 3.20, 1.44),
        ( -1.80,  -6.40, 26.55, 3.40, 1.42),  # Fuses seamlessly into front-left canopy shoulder!
    ]
    sweep_sculpted_ribbon(
        bm_shell, bm_teal, bm_led,
        west_front_ctrl, n_samples=52,
        ref_inward_fn=lambda p, t, u: np.array([-6.0 - p[0], -2.0 - p[1], 11.8 - p[2]]),
        cap_start=True, cap_end=True, clamp_ground_start=True, clamp_ground_end=False,
        teal_channel=True, led_strip=True,
    )

    # 3. Secondary Rear-West Counter-Ribbon Arch (structural symmetry on +Y flank, joining rear canopy shoulder!)
    west_rear_ctrl = [
        ( -8.40, +11.40,  0.00, 3.70, 1.60),
        (-12.30,  +9.00,  5.40, 3.20, 1.45),
        (-14.30,  +6.80, 10.80, 3.05, 1.42),
        (-11.90,  +6.60, 16.20, 2.95, 1.38),
        ( -8.50,  +6.70, 20.90, 3.00, 1.40),  # Strictly Y >= +6.60 (100% clear of rail tunnel!)
        ( -5.10,  +6.80, 24.65, 3.20, 1.44),
        ( -1.80,  +6.40, 26.35, 3.40, 1.42),  # Fuses seamlessly into rear-left canopy shoulder!
    ]
    sweep_sculpted_ribbon(
        bm_shell, bm_teal, bm_led,
        west_rear_ctrl, n_samples=52,
        ref_inward_fn=lambda p, t, u: np.array([-6.0 - p[0], +2.0 - p[1], 11.8 - p[2]]),
        cap_start=True, cap_end=True, clamp_ground_start=True, clamp_ground_end=False,
        teal_channel=True, led_strip=True,
    )

    # 4. Right Under-Concourse Sculptural Smooth Semicircular Teal-Lined Portal Arches (matching bottom-right of reference!)
    for sy in (-1.0, 1.0):
        # True smooth elliptical arch (11 control points along cos/sin from X=4.9 -> X=12.6, crown Z=7.05 m!)
        portal_ctrl = []
        for k in range(11):
            th = math.pi * (1.0 - k / 10.0)  # pi (left foot) -> 0 (right foot)
            px = 8.75 + 3.85 * math.cos(th)
            py = sy * (8.55 + 2.45 * (math.cos(th) ** 2) * (1.15 if math.cos(th) < 0 else 0.55))
            pz = 6.95 * (math.sin(th) ** 0.88)
            wb = 2.75 + 0.85 * (abs(math.cos(th)) ** 2)
            hn = 1.25 + 0.35 * (abs(math.cos(th)) ** 2)
            portal_ctrl.append((px, py, pz, wb, hn))
        sweep_sculpted_ribbon(
            bm_shell, bm_teal, None,
            portal_ctrl, n_samples=42,
            ref_inward_fn=lambda p, t, u, sgn=sy: np.array([8.75 - p[0], sgn * 8.4 - p[1], 0.0 - p[2]]),
            cap_start=True, cap_end=True, clamp_ground_start=True, clamp_ground_end=True,
            teal_channel=True, led_strip=False,
        )

    # Smooth Semicircular Transverse East Arch Vault beneath East L1 concourse (X=+11.6, Y=-9.2..+9.2, Z=0..6.90)
    east_cross_ctrl = []
    for k in range(11):
        th = math.pi * (1.0 - k / 10.0)
        py = 9.10 * math.cos(th)
        px = 11.45 + 0.95 * (math.cos(th) ** 2)
        pz = 6.90 * (math.sin(th) ** 0.85)
        wb = 2.55 + 0.70 * (abs(math.cos(th)) ** 2)
        hn = 1.20 + 0.28 * (abs(math.cos(th)) ** 2)
        east_cross_ctrl.append((px, py, pz, wb, hn))
    sweep_sculpted_ribbon(
        bm_shell, bm_teal, None,
        east_cross_ctrl, n_samples=42,
        ref_inward_fn=lambda p, t, u: np.array([0.0, 0.0 - p[1], 0.0 - p[2]]),
        cap_start=True, cap_end=True, clamp_ground_start=True, clamp_ground_end=True,
        teal_channel=True, led_strip=False,
    )

    # 5. Sweeping Doubly-Curved Arched PV Canopy Shell (merged into `Tripo_Carved_Shell` for roof_laminate!)
    #    Closed manifold thick aerodynamic shell with smooth analytical top + rounded bullnose rim + recessed soffit bay
    n_phi = 72
    n_rad = 14
    phis = [math.tau * k / n_phi for k in range(n_phi)]
    r_vals = [k / n_rad for k in range(1, n_rad + 1)]

    # Top dome vertices
    zt0, zb0 = canopy_surface_z(0.0, 0.0)
    v_top_c = bm_shell.verts.new((CANOPY_CX, CANOPY_CY, zt0))
    v_bot_c = bm_shell.verts.new((CANOPY_CX, CANOPY_CY, zb0))

    top_rings = []
    bot_rings = []
    for r in r_vals:
        t_ring, b_ring = [], []
        for phi in phis:
            x, y = canopy_pt_xy(r, phi)
            zt, zb = canopy_surface_z(r, phi)
            t_ring.append(bm_shell.verts.new((x, y, zt)))
            b_ring.append(bm_shell.verts.new((x, y, zb)))
        top_rings.append(t_ring)
        bot_rings.append(b_ring)

    # Smooth bullnose outer edge ring (protruding 0.22 m outward at mid-height for crisp Class-A silhouette!)
    rim_ring = []
    for phi in phis:
        x, y = canopy_pt_xy(1.018, phi)
        zt, zb = canopy_surface_z(1.0, phi)
        rim_ring.append(bm_shell.verts.new((x, y, 0.5 * (zt + zb))))

    # Center fans (top faces +Z, bottom faces -Z)
    for k in range(n_phi):
        kn = (k + 1) % n_phi
        bm_shell.faces.new((v_top_c, top_rings[0][k], top_rings[0][kn]))
        bm_shell.faces.new((v_bot_c, bot_rings[0][kn], bot_rings[0][k]))

    # Concentric annular rings
    for ir in range(len(r_vals) - 1):
        for k in range(n_phi):
            kn = (k + 1) % n_phi
            bm_shell.faces.new((top_rings[ir][k], top_rings[ir + 1][k], top_rings[ir + 1][kn], top_rings[ir][kn]))
            bm_shell.faces.new((bot_rings[ir][kn], bot_rings[ir + 1][kn], bot_rings[ir + 1][k], bot_rings[ir][k]))

    # Bullnose rim stitches top outer ring -> rim_ring -> bottom outer ring cleanly (100% manifold!)
    for k in range(n_phi):
        kn = (k + 1) % n_phi
        bm_shell.faces.new((top_rings[-1][k], rim_ring[k], rim_ring[kn], top_rings[-1][kn]))
        bm_shell.faces.new((rim_ring[k], bot_rings[-1][k], bot_rings[-1][kn], rim_ring[kn]))

    # Clamp exact peak top vertex to HEIGHT_M = 30.000 and floor to 0.000
    bmesh.ops.recalc_face_normals(bm_shell, faces=bm_shell.faces)
    z_max_cur = max(v.co.z for v in bm_shell.verts)
    if z_max_cur > 1.0:
        # Gently tune only crown vertices above Z=28.0 if needed so hi[2] = 30.000 exactly
        dz_top = HEIGHT_M - z_max_cur
        for v in bm_shell.verts:
            if v.co.z > 27.5:
                w = (v.co.z - 27.5) / max(0.1, z_max_cur - 27.5)
                v.co.z += dz_top * w
            if v.co.z < 0.0:
                v.co.z = 0.0

    shell_obj = hst.link_mesh("Tripo_Carved_Shell", bm_shell, mats["shell"], smooth=True, sharp_deg=44.0, uv_scale=0.18)

    # 6. Warm Slatted Oak Curved Canopy Soffit + Signature Glowing Oval LED Ring + Perimeter Downlights
    bm_soffit = bmesh.new()
    bm_sled = bmesh.new()
    s_r_vals = [k / 8.0 * 0.89 for k in range(1, 9)]
    v_sc = bm_soffit.verts.new((CANOPY_CX, CANOPY_CY, zb0 - 0.028))
    s_rings = []
    for r in s_r_vals:
        ring = []
        for phi in phis:
            x, y = canopy_pt_xy(r, phi)
            _, zb = canopy_surface_z(r, phi)
            ring.append(bm_soffit.verts.new((x, y, zb - 0.028)))
        s_rings.append(ring)
    dome_faces = []
    for k in range(n_phi):
        kn = (k + 1) % n_phi
        dome_faces.append(bm_soffit.faces.new((v_sc, s_rings[0][kn], s_rings[0][k])))
    for ir in range(len(s_rings) - 1):
        for k in range(n_phi):
            kn = (k + 1) % n_phi
            dome_faces.append(bm_soffit.faces.new((s_rings[ir][kn], s_rings[ir + 1][kn], s_rings[ir + 1][k], s_rings[ir][k])))
    dome_face_set = set(dome_faces)

    # Sculpted curved oak soffit perimeter trim bead & longitudinal acoustic oak slats (subtle 3D ribs!)
    for slat_y in np.linspace(-8.2, 8.2, 17):
        slat_pts = []
        for x_s in np.linspace(-3.5, 14.2, 18):
            # Convert (x_s, slat_y) to normalized canopy coords
            dx = (x_s - CANOPY_CX) / CANOPY_RX
            dy = (slat_y - CANOPY_CY) / CANOPY_RY
            r_est = math.hypot(dx, dy)
            if r_est < 0.82:
                phi = math.atan2(dy, dx)
                _, zb = canopy_surface_z(r_est, phi)
                slat_pts.append(Vector((x_s, slat_y, zb - 0.055)))
        if len(slat_pts) >= 3:
            for p0, p1 in zip(slat_pts, slat_pts[1:]):
                hst.add_beam(bm_soffit, p0, p1, 0.065, 0.048)

    # Giant Iconic Glowing Warm-Gold Oval LED Ring embedded in the wooden soffit (matching clean image!)
    r_led_in, r_led_out = 0.56, 0.625
    led_in_v, led_out_v = [], []
    for phi in phis:
        xi, yi = canopy_pt_xy(r_led_in, phi)
        xo, yo = canopy_pt_xy(r_led_out, phi)
        _, zbi = canopy_surface_z(r_led_in, phi)
        _, zbo = canopy_surface_z(r_led_out, phi)
        led_in_v.append(bm_sled.verts.new((xi, yi, zbi - 0.048)))
        led_out_v.append(bm_sled.verts.new((xo, yo, zbo - 0.048)))
    sled_open_faces = []
    for k in range(n_phi):
        kn = (k + 1) % n_phi
        sled_open_faces.append(bm_sled.faces.new((led_in_v[kn], led_out_v[kn], led_out_v[k], led_in_v[k])))

    # Recessed warm soffit downlight discs arrayed around the outer canopy wooden rim (24 warm stars!)
    for k in range(24):
        phi = math.tau * k / 24.0
        xd, yd = canopy_pt_xy(0.76, phi)
        _, zbd = canopy_surface_z(0.76, phi)
        d_ring = [
            bm_sled.verts.new((xd + 0.14 * math.cos(math.tau * j / 8),
                               yd + 0.14 * math.sin(math.tau * j / 8),
                               zbd - 0.052))
            for j in range(8)
        ]
        sled_open_faces.append(bm_sled.faces.new(list(reversed(d_ring))))
    sled_open_set = set(sled_open_faces)

    # 7. Twin Organic Voronoi-Perforated Golden Timber Spandrel Webs (|Y| >= 5.00 m -> 0 rail collision!)
    bm_voronoi = bmesh.new()
    build_voronoi_spandrel_webs(bm_voronoi, bm_sled)

    for bm in (bm_teal, bm_led, bm_voronoi):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Recalc only closed slat/cove faces, and strictly force open soffit dome & ceiling LEDs to face DOWNWARD (-Z)!
    bmesh.ops.recalc_face_normals(bm_soffit, faces=[f for f in bm_soffit.faces if f not in dome_face_set])
    bm_soffit.normal_update()
    for f in dome_faces:
        if f.normal.z > 0.0:
            f.normal_flip()
    bmesh.ops.recalc_face_normals(bm_sled, faces=[f for f in bm_sled.faces if f not in sled_open_set])
    bm_sled.normal_update()
    for f in sled_open_faces:
        if f.normal.z > 0.0:
            f.normal_flip()

    # Combine ribbon cove LEDs + canopy oval LEDs into one clean emissive object
    # (keep downward normals on canopy soffit & LEDs)
    extra_objs = [
        hst.link_mesh("teal_ribbon_inlays", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.25),
        hst.link_mesh("canopy_oak_soffit", bm_soffit, mats["soffit_oak"], smooth=True, sharp_deg=38.0, uv_scale=0.35),
        hst.link_mesh("voronoi_timber_spandrels", bm_voronoi, mats["oak"], smooth=True, sharp_deg=40.0, uv_scale=0.45),
        hst.link_mesh("ribbon_cove_leds", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("canopy_led_oval", bm_sled, mats["led"], smooth=False, uv_scale=1.0),
    ]
    return shell_obj, extra_objs


def build_voronoi_spandrel_webs(bm_wood: bmesh.types.BMesh, bm_led: bmesh.types.BMesh):
    """Build twin sculptural organic cellular / Voronoi-perforated golden timber spandrel ribs
    bridging the rising ribbon arches to the sweeping canopy underside on BOTH front (-Y) and rear (+Y)
    flanks strictly at |Y| >= 5.15 m (100% clear of the |Y| <= 4.40 m suspended rail tunnel!).
    """
    # Map normalized curved spandrel domain (u in [0, 1], v in [0, 1]) -> 3D point on front/rear flank.
    # u runs along the canopy underside from X=-6.8 to X=+3.2; v runs down from canopy soffit toward ribbon arch.
    def spandrel_pt(u: float, v: float, side_y: float) -> Vector:
        # Upper edge hugs the curved canopy underside at |Y| ~ 5.6..7.4
        x_top = -6.2 + 9.2 * u
        y_top = side_y * (6.25 + 1.65 * math.sin(math.pi * u))
        dx_t = (x_top - CANOPY_CX) / CANOPY_RX
        dy_t = (y_top - CANOPY_CY) / CANOPY_RY
        r_t = min(0.86, math.hypot(dx_t, dy_t))
        phi_t = math.atan2(dy_t, dx_t)
        _, z_top = canopy_surface_z(r_t, phi_t)
        z_top -= 0.04

        # Lower edge follows the rising sculptural ribbon arch strictly outside |Y| >= 5.6!
        x_bot = -8.6 + 6.4 * (u ** 0.85)
        y_bot = side_y * (7.80 - 1.40 * u)
        z_bot = 18.40 + 5.80 * (u ** 1.25)

        # Smooth triangular/lens taper so spandrel pinches gracefully at its right tip (u -> 1)
        span_v = v * (1.0 - 0.72 * (u ** 1.6))
        x = x_top * (1.0 - span_v) + x_bot * span_v
        y = y_top * (1.0 - span_v) + y_bot * span_v
        z = z_top * (1.0 - span_v) + z_bot * span_v
        return Vector((x, y, z))

    # Build a crisp organic multi-cell Voronoi rib network via smooth circular/elliptical cell hoops + outer frame!
    # Cell centers (u, v, rx_u, rv_v) carefully laid out in a lush biological Voronoi honeycomb matching clean image!
    cells = [
        (0.14, 0.28, 0.085, 0.16),
        (0.16, 0.66, 0.075, 0.14),
        (0.30, 0.20, 0.095, 0.15),
        (0.32, 0.54, 0.090, 0.16),
        (0.29, 0.82, 0.065, 0.11),
        (0.49, 0.24, 0.095, 0.16),
        (0.50, 0.62, 0.085, 0.15),
        (0.67, 0.28, 0.088, 0.15),
        (0.68, 0.66, 0.072, 0.13),
        (0.83, 0.42, 0.078, 0.16),
    ]

    for side_y in (-1.0, 1.0):
        thick_n = Vector((0.0, side_y * 0.22, 0.0))

        # Sculpted outer curved perimeter frame (top canopy chord + bottom arch chord)
        for v_edge in (0.02, 0.96):
            pts_e = [spandrel_pt(k / 18.0, v_edge, side_y) for k in range(19)]
            for a, b in zip(pts_e, pts_e[1:]):
                hst.add_beam(bm_wood, a, b, 0.34, 0.26)
        # Left vertical curved chord closing the loop junction
        pts_l = [spandrel_pt(0.02, k / 10.0, side_y) for k in range(11)]
        for a, b in zip(pts_l, pts_l[1:]):
            hst.add_beam(bm_wood, a, b, 0.34, 0.26)

        # Organic cellular Voronoi rings (sculpted rounded wooden ribs with deep 3D shadow reveals!)
        for uc, vc, ru, rv in cells:
            n_seg = 14
            outer_pts = []
            inner_pts = []
            for k in range(n_seg):
                a = math.tau * k / n_seg
                # Subtle organic Voronoi squaring/softening
                ca, sa = math.cos(a), math.sin(a)
                mod = 1.0 + 0.08 * math.cos(3.0 * a + uc * 9.0)
                u_o = max(0.03, min(0.95, uc + ru * 1.24 * mod * ca))
                v_o = max(0.04, min(0.94, vc + rv * 1.24 * mod * sa))
                u_i = max(0.04, min(0.94, uc + ru * 0.78 * mod * ca))
                v_i = max(0.05, min(0.93, vc + rv * 0.78 * mod * sa))
                outer_pts.append(spandrel_pt(u_o, v_o, side_y))
                inner_pts.append(spandrel_pt(u_i, v_i, side_y))

            # Extrude thick perforated 3D cellular wooden collar (front face, back face, inner tunnel wall, outer rim)
            vo_f = [bm_wood.verts.new(p + thick_n) for p in outer_pts]
            vo_b = [bm_wood.verts.new(p - thick_n) for p in outer_pts]
            vi_f = [bm_wood.verts.new(p + thick_n) for p in inner_pts]
            vi_b = [bm_wood.verts.new(p - thick_n) for p in inner_pts]
            for k in range(n_seg):
                kn = (k + 1) % n_seg
                bm_wood.faces.new((vo_f[k], vo_f[kn], vi_f[kn], vi_f[k]))
                bm_wood.faces.new((vi_b[k], vi_b[kn], vo_b[kn], vo_b[k]))
                bm_wood.faces.new((vi_f[k], vi_f[kn], vi_b[kn], vi_b[k]))
                bm_wood.faces.new((vo_b[k], vo_b[kn], vo_f[kn], vo_f[k]))

        # Connect neighboring cell hubs with sculpted organic structural timber struts so web reads as one monolith!
        for i in range(len(cells)):
            for j in range(i + 1, len(cells)):
                du = cells[i][0] - cells[j][0]
                dv = cells[i][1] - cells[j][1]
                if math.hypot(du * 1.2, dv * 0.65) < 0.29:
                    pa = spandrel_pt(cells[i][0], cells[i][1], side_y)
                    pb = spandrel_pt(cells[j][0], cells[j][1], side_y)
                    # Only bridge the solid web neck between cell rims (keep holes open!)
                    mid = 0.5 * (pa + pb)
                    d_vec = pb - pa
                    if d_vec.length > 0.35:
                        dir_u = d_vec.normalized()
                        hst.add_beam(bm_wood, mid - dir_u * 0.22, mid + dir_u * 0.22, 0.32, 0.36)

        # Warm glowing golden cove strip tucked along the top seam of the Voronoi web
        led_pts = [spandrel_pt(0.08 + 0.80 * k / 12.0, 0.05, side_y) - thick_n * 0.45 for k in range(13)]
        for a, b in zip(led_pts, led_pts[1:]):
            hst.add_beam(bm_led, a, b, 0.08, 0.08)


# ---------------------------------------------------------------------------
# Stage 2: Coupled Curved Blue Photovoltaic Canopy (`roof_laminate.py`)
# ---------------------------------------------------------------------------
def build_coupled_pv_canopy(shell_obj, mats):
    """Fit ONE sweeping elliptical/leaf photovoltaic canopy directly onto `Tripo_Carved_Shell`."""
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    # Check canopy samples up to Z=30.0 for the prouder blue PV dome!
    pts_list = []
    for x in np.arange(-4.70, 15.80, 0.095):
        for y in np.arange(-10.10, 10.10, 0.095):
            dx = (float(x) - CANOPY_CX) / CANOPY_RX
            dy = (float(y) - CANOPY_CY) / CANOPY_RY
            phi = math.atan2(dy, dx)
            ox, oy = canopy_outline_radius(phi)
            rx_eff = max(0.5, math.hypot(ox - CANOPY_CX, oy - CANOPY_CY))
            if math.hypot(float(x) - CANOPY_CX, float(y) - CANOPY_CY) > rx_eff * 0.88:
                continue
            hit, nrm, _, _ = tree.ray_cast((float(x), float(y), 36.0), (0.0, 0.0, -1.0))
            if hit is not None and 25.0 < hit.z < 29.95 and nrm.z > 0.65:
                pts_list.append([hit.x, hit.y, hit.z])
    pts = np.asarray(pts_list, dtype="f8")
    print(
        f"  Canopy PV samples: {len(pts)} pts, "
        f"X=[{pts[:,0].min():.2f}, {pts[:,0].max():.2f}], "
        f"Y=[{pts[:,1].min():.2f}, {pts[:,1].max():.2f}], "
        f"Z=[{pts[:,2].min():.2f}, {pts[:,2].max():.2f}]",
        flush=True,
    )

    field = roof_laminate.fit(pts, tree, (24.60, 29.98), inset=0.38, segments=72, rings=11)
    field["name"] = "pv_main_canopy"
    panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
    field["contact"] = report
    print("ROOF pv_main_canopy", report, flush=True)

    u = np.asarray(field["u"])
    axes = np.column_stack((u, [-u[1], u[0]]))
    uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.22)

    parts = [bmesh.new(), bmesh.new()]
    for bm, tris in zip(parts, (glass, rim)):
        layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
        verts = {k: bm.verts.new(panel[k]) for k in np.unique(tris)}
        for tri in tris:
            face = bm.faces.new(tuple(verts[k] for k in tri))
            for loop, k in zip(face.loops, tri):
                loop[layer].uv = uv[k]

    # CRITICAL: `solar_pv_arrays` MUST immediately precede `solar_pv_frames`!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects canopy roof")

    spec = dict(support=shell_obj.name, cells=cells.name, edging=edging.name, fields=[field])
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: Ground Plaza (`lo[2] = 0.000`!), Botanical Planters & Sweeping Helical Ramp
# ---------------------------------------------------------------------------
def helical_ramp_centerline(t: float) -> tuple[float, float, float, float]:
    """Parametric sweeping curved exterior ramp from ground plaza (t=0) up to L1 West concourse (t=1).

    Returns (x, y, z, angle_rad_tangent_outward_normal).
    Sweeps clockwise from front-left plaza (-4.8, -13.2, 0.14) around the West flank (-14.7, -6.5, 3.3)
    back up into the L1 West Concourse arrival deck (-6.6, -0.6, 7.20)!
    """
    # Center of curvature (-6.90, -6.40); angle sweeps -74 deg -> -274 deg (= +86 deg, 200 deg total sweep!)
    a0 = math.radians(-74.0)
    a1 = math.radians(-274.0)
    ang = a0 + (a1 - a0) * t
    # Graceful expanding-then-tightening spiral radius matching garden_station-clean.png!
    rad = 7.20 + 0.95 * math.sin(math.pi * t) - 0.65 * (t ** 1.6)
    cx, cy = -6.90, -6.30
    x = cx + rad * math.cos(ang)
    y = cy + rad * math.sin(ang)
    z = PLAZA_Z + (FLOOR_L1_Z - PLAZA_Z) * t
    return x, y, z, ang


def add_curved_balustrade(bm_glass, bm_brass, pts_xyz, height=BALUSTRADE_H, post_stride=2, closed=False):
    """Build sleek curved frameless `arch_glass` balustrade with brushed champagne `arch_brass` rails & posts."""
    pts = [Vector(p) for p in pts_xyz]
    n = len(pts)
    m = n if closed else n - 1
    shoe_secs, rail_secs = [], []
    normals = []
    for i in range(n):
        if closed:
            t = (pts[(i + 1) % n] - pts[(i - 1) % n])
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        t_xy = Vector((t.x, t.y, 0.0)).normalized()
        no = t_xy.cross(Z_AXIS).normalized()
        normals.append(no)
        p = pts[i]
        shoe_secs.append([
            p - no * 0.032, p + no * 0.032,
            p + no * 0.032 + Z_AXIS * 0.085, p - no * 0.032 + Z_AXIS * 0.085,
        ])
        rc = p + Z_AXIS * height
        rail_secs.append([
            rc - no * 0.026 - Z_AXIS * 0.022, rc + no * 0.026 - Z_AXIS * 0.022,
            rc + no * 0.026 + Z_AXIS * 0.022, rc - no * 0.026 + Z_AXIS * 0.022,
        ])
    sj.sweep(bm_brass, shoe_secs, loop=closed)
    sj.sweep(bm_brass, rail_secs, loop=closed)

    # Vertical champagne brass stanchion posts
    for i in range(0, n, max(1, post_stride)):
        p = pts[i]
        hst.add_beam(bm_brass, p + Z_AXIS * 0.04, p + Z_AXIS * (height - 0.01), 0.034, 0.034)
    if not closed and (n - 1) % max(1, post_stride) != 0:
        p = pts[-1]
        hst.add_beam(bm_brass, p + Z_AXIS * 0.04, p + Z_AXIS * (height - 0.01), 0.034, 0.034)

    # Strictly planar glass panels per segment (each vertical quad lies in a single vertical plane!)
    for i in range(m):
        j = (i + 1) % n
        p0, p1 = pts[i], pts[j]
        bm_glass.faces.new((
            bm_glass.verts.new(p0 + Z_AXIS * 0.075),
            bm_glass.verts.new(p1 + Z_AXIS * 0.075),
            bm_glass.verts.new(p1 + Z_AXIS * (height - 0.020)),
            bm_glass.verts.new(p0 + Z_AXIS * (height - 0.020)),
        ))


def build_ground_plaza_planters_and_ramp(mats):
    objs = []

    # 1. Ground Stone Plaza (`lo[2] = 0.000` EXACT!, beveled arrival apron 0.000 -> 0.140 m!)
    bm_plaza = bmesh.new()
    # Sculptural organic station plaza wrapping the ribbon feet, helical ramp & lift lobby
    plaza_inner = [
        (-13.80, -10.80), (-9.60, -13.60), (-4.40, -14.20), (1.80, -13.80),
        (7.40, -12.80), (12.80, -10.20), (13.80, -4.20), (13.80, +4.20),
        (12.80, +10.20), (7.40, +13.00), (1.50, +13.60), (-5.20, +13.40),
        (-10.80, +11.60), (-14.20, +6.20), (-15.00, -1.80), (-15.20, -6.80),
    ]
    # Outer beveled perimeter apron extending 1.05 m outward at Z = 0.000 (gentle 7.5 deg step-free ramp!)
    plaza_outer = []
    for x, y in plaza_inner:
        r = math.hypot(x, y)
        sc = (r + 1.05) / max(1.0, r)
        # Keep strictly within legacy footprint [-16.6, +16.6] x [-15.2, +15.2]
        ox = max(-16.40, min(16.40, x * sc))
        oy = max(-15.15, min(15.15, y * sc))
        plaza_outer.append((ox, oy))

    v_in_top = [bm_plaza.verts.new((x, y, PLAZA_Z)) for x, y in plaza_inner]
    v_out_bot = [bm_plaza.verts.new((x, y, 0.0)) for x, y in plaza_outer]
    # Top flat plaza deck (triangulated cleanly)
    for tri in tessellate_polygon([[Vector((x, y, PLAZA_Z)) for x, y in plaza_inner]]):
        f = bm_plaza.faces.new([v_in_top[i] for i in tri])
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
    # Smooth beveled arrival skirt all around (Z = PLAZA_Z -> 0.000)
    n_p = len(plaza_inner)
    for i in range(n_p):
        j = (i + 1) % n_p
        bm_plaza.faces.new((v_out_bot[i], v_out_bot[j], v_in_top[j], v_in_top[i]))
    # Bottom flat cap at Z = 0.000
    for tri in tessellate_polygon([[Vector((x, y, 0.0)) for x, y in plaza_outer]]):
        f = bm_plaza.faces.new([v_out_bot[i] for i in reversed(tri)])
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()

    bmesh.ops.recalc_face_normals(bm_plaza, faces=bm_plaza.faces)
    objs.append(hst.link_mesh("ground_plaza_apron", bm_plaza, mats["patio_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.35))

    # 2. Ground Landscaped Exolune Botanical Planter Beds (3 sculpted curved stone beds, clear of routes!)
    bm_kerb = bmesh.new()
    bm_soil = bmesh.new()

    def add_planter_bed(center_xy, rx, ry, yaw_deg, z_base, z_top, segs=24):
        rot = Matrix.Rotation(math.radians(yaw_deg), 3, "Z")
        cx, cy = center_xy
        p_out, p_in = [], []
        for k in range(segs):
            a = math.tau * k / segs
            lo_o = rot @ Vector((rx * math.cos(a), ry * math.sin(a), 0.0))
            lo_i = rot @ Vector(((rx - 0.16) * math.cos(a), (ry - 0.16) * math.sin(a), 0.0))
            p_out.append(Vector((cx + lo_o.x, cy + lo_o.y, 0.0)))
            p_in.append(Vector((cx + lo_i.x, cy + lo_i.y, 0.0)))
        secs = [
            [po + Z_AXIS * (z_base - 0.01), po + Z_AXIS * z_top,
             pi + Z_AXIS * z_top, pi + Z_AXIS * (z_base - 0.01)]
            for po, pi in zip(p_out, p_in)
        ]
        sj.sweep(bm_kerb, secs, loop=True)
        ring_v = [bm_soil.verts.new((p.x, p.y, z_top - 0.04)) for p in p_in]
        ctr_v = bm_soil.verts.new((cx, cy, z_top + 0.07))
        for k in range(segs):
            kn = (k + 1) % segs
            bm_soil.faces.new((ctr_v, ring_v[k], ring_v[kn]))

    # Flanking front-right garden bed, north plaza garden island, and west-plaza shade bed
    add_planter_bed((+8.60, -11.40), 2.25, 1.35, -18.0, PLAZA_Z, GROUND_PLANTER_Z_TOP)
    add_planter_bed((+0.20, +10.20), 3.40, 1.75,   4.0, PLAZA_Z, GROUND_PLANTER_Z_TOP)
    add_planter_bed((-11.80, +5.80), 2.15, 1.45,  32.0, PLAZA_Z, GROUND_PLANTER_Z_TOP)
    # Interior central atrium ground garden bed tucked gracefully north of lift core
    add_planter_bed((-1.80, +1.80), 2.05, 1.55,   0.0, PLAZA_Z, GROUND_PLANTER_Z_TOP)

    for bm in (bm_kerb, bm_soil):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs.append(hst.link_mesh("ground_planter_kerbs", bm_kerb, mats["ceramic_deck"], smooth=True, sharp_deg=35.0, uv_scale=0.45))
    objs.append(hst.link_mesh("ground_planter_soil", bm_soil, mats["planter_soil"], smooth=True, sharp_deg=45.0, uv_scale=0.60))

    # 3. Iconic Sweeping Helical Exterior Concrete Ramp/Stair (46 crisp steps @ 0.1535 m riser!)
    bm_ramp_body = bmesh.new()
    bm_ramp_steps = bmesh.new()
    bm_ramp_glass = bmesh.new()
    bm_ramp_brass = bmesh.new()

    n_sec = RAMP_RISERS + 1
    body_secs = []
    inner_rail_pts = []
    outer_rail_pts = []
    step_center_pts = []

    for k in range(n_sec):
        t = k / float(RAMP_RISERS)
        x, y, z, ang = helical_ramp_centerline(t)
        rad_out = Vector((math.cos(ang), math.sin(ang), 0.0))
        p_c = Vector((x, y, z))
        p_in = p_c - rad_out * RAMP_HALF_W
        p_out = p_c + rad_out * RAMP_HALF_W
        step_center_pts.append((p_c, p_in, p_out, rad_out, z))

        # Sculptural sweeping cheek wall: lower half sweeps solidly down to Z=0.000 (just like clean image!),
        # upper half transitions cleanly into a soaring 0.62 m thick cantilevered concrete deck beam!
        if t < 0.45:
            z_bot_out = 0.0
            z_bot_in = max(0.0, z - 0.65 - 1.2 * (0.45 - t))
        else:
            blend = min(1.0, (t - 0.45) / 0.18)
            z_bot_out = max(0.0, (z - 0.68) * blend)
            z_bot_in = max(0.0, z - 0.62)

        # Slightly flared sculptural outer curb lip (top set 45 mm below step nosings -> zero coplanar overlap!)
        p_out_curb = p_out + rad_out * 0.14
        p_in_curb = p_in - rad_out * 0.12
        z_body_top = max(0.02, z - 0.045)
        body_secs.append([
            Vector((p_in_curb.x, p_in_curb.y, z_body_top)),
            Vector((p_out_curb.x, p_out_curb.y, z_body_top)),
            Vector((p_out_curb.x + rad_out.x * 0.16 * (1.0 - t), p_out_curb.y + rad_out.y * 0.16 * (1.0 - t), z_bot_out)),
            Vector((p_in_curb.x, p_in_curb.y, z_bot_in)),
        ])
        inner_rail_pts.append(p_in - rad_out * 0.03)
        outer_rail_pts.append(p_out + rad_out * 0.04)

    # Loft continuous sculptural ramp body (manifold with start/end caps!)
    v_body = [[bm_ramp_body.verts.new(p) for p in sec] for sec in body_secs]
    for r0, r1 in zip(v_body, v_body[1:]):
        sj.connect(bm_ramp_body, r0, r1, loop=True)
    bm_ramp_body.faces.new(list(reversed(v_body[0])))
    bm_ramp_body.faces.new(v_body[-1])

    # 46 crisp stepped travertine promenade treads sitting cleanly on the ramp spine!
    dz_step = (FLOOR_L1_Z - PLAZA_Z) / float(RAMP_RISERS)
    for k in range(RAMP_RISERS):
        _, pin0, pout0, _, z0 = step_center_pts[k]
        _, pin1, pout1, _, z1 = step_center_pts[k + 1]
        z_tread = PLAZA_Z + (k + 1) * dz_step
        quad = [
            Vector((pin0.x, pin0.y, 0.0)),
            Vector((pout0.x, pout0.y, 0.0)),
            Vector((pout1.x, pout1.y, 0.0)),
            Vector((pin1.x, pin1.y, 0.0)),
        ]
        sj.top_slab(bm_ramp_steps, quad, z_tread, z0 - 0.06, bevel=0.008)

    # Curved frameless glass + champagne brass balustrades along BOTH sides of the helical ramp!
    add_curved_balustrade(bm_ramp_glass, bm_ramp_brass, outer_rail_pts, height=BALUSTRADE_H, post_stride=2, closed=False)
    add_curved_balustrade(bm_ramp_glass, bm_ramp_brass, inner_rail_pts, height=BALUSTRADE_H, post_stride=2, closed=False)

    for bm in (bm_ramp_body, bm_ramp_steps, bm_ramp_glass, bm_ramp_brass):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        hst.link_mesh("helical_ramp_body", bm_ramp_body, mats["ceramic_deck"], smooth=True, sharp_deg=36.0, uv_scale=0.35),
        hst.link_mesh("helical_ramp_steps", bm_ramp_steps, mats["patio_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("helical_ramp_glass", bm_ramp_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("helical_ramp_brass", bm_ramp_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=0.90),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 4: L1 Glazed Concourse, L2 Sky-Garden Terrace, Glass Lift Core, 4 CITYDOR1 Doors & L1->L2 Stair
# ---------------------------------------------------------------------------
def l1_outer_deck_poly():
    """Sweeping figure-8 / cantilevered double-oval L1 Concourse Deck (Z = 7.20 m)."""
    # East grand cantilevered pavilion oval (X in [-4.0, +14.6], Y in [-9.6, +9.6])
    # seamlessly joined to West arrival/pavilion wing (X in [-13.0, -3.5], Y in [-5.8, +5.8])!
    pts = []
    # East semicircular sweep from -112 deg -> +112 deg around (+4.6, 0.0), rx=10.0, ry=9.5
    for a_deg in np.linspace(-112.0, 112.0, 32):
        a = math.radians(a_deg)
        pts.append((4.60 + 10.00 * math.cos(a), 0.00 + 9.50 * math.sin(a)))
    # North waist transition toward West arrival wing
    pts.extend([(-2.80, 7.60), (-6.80, 6.20), (-10.60, 4.90)])
    # West semicircular pavilion wrap around (-8.6, -0.4), rx=4.6, ry=5.0
    for a_deg in np.linspace(115.0, 245.0, 14):
        a = math.radians(a_deg)
        pts.append((-8.60 + 4.40 * math.cos(a), -0.40 + 5.20 * math.sin(a)))
    # South waist smoothly wrapping front of cylindrical glass elevator core (-1.8, -4.8)
    pts.extend([(-6.80, -6.20), (-3.80, -7.80), (-1.20, -8.50)])
    return pts


def l1_glass_wall_stations():
    """Curved L1 floor-to-ceiling panoramic glass concourse enclosure (inset cleanly inside cantilevered balcony!).

    Returns ordered closed loop of (x, y) stations around the L1 Concourse Lounge, with explicit wide planar
    door bays for Door #2 (West arrival entry) and Door #3 (East panoramic balcony door)!
    """
    pts = []
    # East panoramic curved glass facade around (+4.8, 0.0), rx=7.85, ry=7.55
    # Leave dead-East bay centered at Y=0 (from -6 deg to +6 deg -> chord = 1.60 m!) for Door #3!
    east_degs = list(np.linspace(-108.0, -6.0, 14)) + list(np.linspace(+6.0, 108.0, 14))
    for a_deg in east_degs:
        a = math.radians(a_deg)
        pts.append((4.80 + 7.85 * math.cos(a), 0.00 + 7.55 * math.sin(a)))
    # North glass wall sweeping cleanly past stairwell
    pts.extend([(0.20, 6.75), (-2.60, 5.55), (-4.40, 3.60)])
    # West arrival entry wall facing -X toward the top of the helical ramp!
    # Bay between (-4.55, +1.55) and (-4.55, -0.05) -> exact 1.60 m wide planar bay for Door #2!
    pts.extend([(-4.55, 1.55), (-4.55, -0.05), (-4.55, -1.85), (-4.25, -3.55)])
    # Wrap cleanly around the East/North side of the cylindrical lift core (-1.80, -4.80)
    pts.extend([(-2.85, -6.45), (-0.45, -7.05), (1.30, -7.25)])
    return pts


def l2_terrace_poly():
    """Open-air L2 Sky Garden & Rail-Viewing Terrace (Z = 12.00 m), directly crowning the L1 concourse!"""
    pts = []
    # Grand elliptical open-air terrace matching garden_station-clean.png
    for a_deg in np.linspace(-118.0, 118.0, 36):
        a = math.radians(a_deg)
        pts.append((4.60 + 9.05 * math.cos(a), 0.00 + 8.65 * math.sin(a)))
    # Smooth West curved rim wrapping cleanly behind the cylindrical elevator penthouse drum (-1.8, -4.8)
    pts.extend([(-1.80, 7.25), (-4.45, 5.20), (-5.20, 1.80), (-5.05, -2.10), (-3.80, -5.80), (-1.40, -7.35)])
    return pts


def add_planar_curtain_wall_fixed(
    stations_xy,
    z_lo: float,
    z_hi: float,
    bm_frame: bmesh.types.BMesh,
    bm_brass: bmesh.types.BMesh,
    bm_glass: bmesh.types.BMesh,
    opened_bays=(),
    transom_z: float | None = None,
    closed_loop: bool = True,
    flip_normal: bool = False,
    use_brass_mullions: bool = False,
):
    """Build strictly planar-per-bay transparent `arch_glass` curtain wall with bronze/brass mullions."""
    pts = [Vector((float(x), float(y), 0.0)) for x, y in stations_xy]
    n_pts = len(pts)
    n_bays = n_pts if closed_loop else n_pts - 1
    bm_m = bm_brass if use_brass_mullions else bm_frame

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

    # Head & sill channels
    head_s, sill_s = [], []
    for p, n in zip(pts, normals):
        head_s.append([
            Vector((p.x, p.y, z_hi + 0.02)) - n * 0.055,
            Vector((p.x, p.y, z_hi + 0.02)) + n * 0.055,
            Vector((p.x, p.y, z_hi - 0.075)) + n * 0.055,
            Vector((p.x, p.y, z_hi - 0.075)) - n * 0.055,
        ])
        sill_s.append([
            Vector((p.x, p.y, z_lo - 0.01)) - n * 0.055,
            Vector((p.x, p.y, z_lo - 0.01)) + n * 0.055,
            Vector((p.x, p.y, z_lo + 0.045)) + n * 0.055,
            Vector((p.x, p.y, z_lo + 0.045)) - n * 0.055,
        ])
    sj.sweep(bm_m, head_s, loop=closed_loop)
    sj.sweep(bm_m, sill_s, loop=closed_loop)

    # Vertical mullions at every station
    for i in range(n_pts):
        p, n = pts[i], normals[i]
        u = Z_AXIS.cross(n).normalized()
        ring = [
            Vector((p.x, p.y, z_lo)) + n * dn + u * du
            for dn, du in ((-0.052, -0.032), (0.052, -0.032), (0.052, 0.032), (-0.052, 0.032))
        ]
        sj.prism(bm_m, ring, Z_AXIS * (z_hi - z_lo))

    # Strictly planar glass quads per bay (0.000 mm warp!)
    for i in range(n_bays):
        j = (i + 1) % n_pts
        p0, p1 = pts[i], pts[j]
        u = (p1 - p0).normalized()
        bn = u.cross(Z_AXIS).normalized()
        if flip_normal:
            bn = -bn
        g0 = p0 + u * 0.026
        g1 = p1 - u * 0.026

        if i in opened_bays:
            if transom_z is not None and z_hi > transom_z + 0.12:
                hst.add_beam(bm_m, Vector((p0.x, p0.y, transom_z)), Vector((p1.x, p1.y, transom_z)), 0.085, 0.065, up=bn)
                bm_glass.faces.new((
                    bm_glass.verts.new(Vector((g0.x, g0.y, transom_z + 0.028))),
                    bm_glass.verts.new(Vector((g1.x, g1.y, transom_z + 0.028))),
                    bm_glass.verts.new(Vector((g1.x, g1.y, z_hi - 0.065))),
                    bm_glass.verts.new(Vector((g0.x, g0.y, z_hi - 0.065))),
                ))
            continue

        bm_glass.faces.new((
            bm_glass.verts.new(Vector((g0.x, g0.y, z_lo + 0.040))),
            bm_glass.verts.new(Vector((g1.x, g1.y, z_lo + 0.040))),
            bm_glass.verts.new(Vector((g1.x, g1.y, z_hi - 0.065))),
            bm_glass.verts.new(Vector((g0.x, g0.y, z_hi - 0.065))),
        ))
    return pts


def build_concourse_terrace_lift_stairs_and_doors(mats, out_dir: Path):
    objs = []
    door_records = []

    bm_slab = bmesh.new()
    bm_l1_oak = bmesh.new()
    bm_l2_deck = bmesh.new()
    bm_glass = bmesh.new()
    bm_frame = bmesh.new()
    bm_brass = bmesh.new()
    bm_steel = bmesh.new()
    bm_led = bmesh.new()
    bm_service = bmesh.new()
    bm_fids = bmesh.new()
    uv_fids = bm_fids.loops.layers.uv.new("UVMap")
    bm_l2_kerb = bmesh.new()
    bm_l2_soil = bmesh.new()
    bm_ceil_oak = bmesh.new()

    # Helper to add interactive sliding glass CITYDOR1 door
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
                ("frame", bm_sf, mats["brass"], False, 35.0, 1.0),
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
            "interact_radius": 2.8, "sky_vis": 0.80, "warm_lamp": 0.42, "ao": 0.88,
        })
        hst.add_beam(bm_steel, p0 + Z_AXIS * (z_bot + 0.008), p1 + Z_AXIS * (z_bot + 0.008), 0.11, 0.010, up=out_n)

    # ------------------------------------------------------------------
    # 1. LEVEL 1 CANTILEVERED CONCOURSE SLAB, WARM OAK LOUNGE FLOOR & GLAZING
    # ------------------------------------------------------------------
    l1_poly = l1_outer_deck_poly()
    # Sculpted curved cantilevered ceramic fascia slab (Z = 6.45..7.20 m) with beveled underside
    sj.top_slab(bm_slab, [Vector((x, y, 0.0)) for x, y in l1_poly], FLOOR_L1_Z, FLOOR_L1_Z - 0.72, bevel=0.06)

    # Warm honey-oak interior floor inlay strictly inside L1 concourse glass enclosure (with cutout for lift!)
    l1_glass_pts = l1_glass_wall_stations()
    lift_hole_l1 = [
        Vector((LIFT_CX + (LIFT_R + 0.04) * math.cos(-math.tau * k / 24),
                LIFT_CY + (LIFT_R + 0.04) * math.sin(-math.tau * k / 24), LOUNGE_L1_Z))
        for k in range(24)
    ]
    floor_with_holes(
        bm_l1_oak,
        [Vector((x, y, LOUNGE_L1_Z)) for x, y in l1_glass_pts],
        holes=[], skirt_depth=0.02,
    )

    # Curved floor-to-ceiling L1 Panoramic Glazing (`Z = 7.20..11.40 m`)
    # Identify exact indices of Door #2 (West arrival bay) and Door #3 (East balcony bay):
    # East bay at Y=0 is between index 13 (-6 deg) and index 14 (+6 deg) -> bay 13!
    # West entry bay is (-4.55, +1.55) -> (-4.55, -0.05) -> index 31 to 32 -> bay 31!
    door_e_idx = 13
    door_w_idx = 31
    assert abs(l1_glass_pts[door_e_idx][1] + l1_glass_pts[door_e_idx + 1][1]) < 0.05
    assert abs(l1_glass_pts[door_w_idx][0] - (-4.55)) < 0.05 and abs(l1_glass_pts[door_w_idx + 1][0] - (-4.55)) < 0.05

    g_pts = add_planar_curtain_wall_fixed(
        l1_glass_pts, FLOOR_L1_Z, CEIL_L1_Z, bm_frame, bm_brass, bm_glass,
        opened_bays=(door_e_idx, door_w_idx), transom_z=FLOOR_L1_Z + DOOR_HEIGHT_M,
        closed_loop=True, flip_normal=False, use_brass_mullions=False,
    )

    # Interactive Door #2: L1 Concourse West Entry (from helical ramp arrival deck into concourse!)
    dw0, dw1 = g_pts[door_w_idx], g_pts[door_w_idx + 1]
    dw_n = (dw1 - dw0).cross(Z_AXIS).normalized()  # outward toward -X ramp deck
    add_sliding_door(
        "l1_concourse_west_entry", dw0, dw1,
        FLOOR_L1_Z, FLOOR_L1_Z + DOOR_HEIGHT_M - 0.02, dw_n,
        (g_pts[door_w_idx + 2] - g_pts[door_w_idx + 1]).normalized() * ((dw1 - dw0).length * 0.92),
        track_offset=-0.060,
    )

    # Interactive Door #3: L1 Concourse East Balcony Sliding Door (out onto panoramic cantilevered balcony!)
    de0, de1 = g_pts[door_e_idx], g_pts[door_e_idx + 1]
    de_n = (de1 - de0).cross(Z_AXIS).normalized()  # outward toward +X balcony
    add_sliding_door(
        "l1_concourse_east_balcony", de0, de1,
        FLOOR_L1_Z, FLOOR_L1_Z + DOOR_HEIGHT_M - 0.02, de_n,
        (g_pts[door_e_idx + 2] - g_pts[door_e_idx + 1]).normalized() * ((de1 - de0).length * 0.92),
        track_offset=-0.060,
    )

    # L1 Cantilevered Outer Balcony Curved Glass + Champagne Brass Balustrade!
    # Leave a clean 3.0 m arrival opening where the helical ramp lands at West-North (X ~ -7.0, Y ~ +0.8..+2.8)!
    l1_balc_pts = []
    for x, y in l1_poly:
        # Shrink slightly inward 0.16 m from outer ceramic edge
        cx_r, cy_r = (4.6, 0.0) if x > -3.5 else (-8.2, -0.4)
        v = Vector((x - cx_r, y - cy_r, 0.0))
        if v.length > 0.5:
            p_in = Vector((x, y, FLOOR_L1_Z)) - v.normalized() * 0.16
        else:
            p_in = Vector((x, y, FLOOR_L1_Z))
        l1_balc_pts.append(p_in)
    # Break open the L1 perimeter railing only across the helical ramp landing throat (X < -5.8, Y in [-1.8, +2.6])
    open_mask = [p.x < -5.8 and -1.8 <= p.y <= 3.0 for p in l1_balc_pts]
    # Rotate list so it starts right after the open gap
    start_i = next((i for i in range(len(l1_balc_pts)) if not open_mask[i] and open_mask[i - 1]), 0)
    ordered_balc = []
    for k in range(len(l1_balc_pts)):
        idx = (start_i + k) % len(l1_balc_pts)
        if not open_mask[idx]:
            ordered_balc.append(l1_balc_pts[idx])
    add_curved_balustrade(bm_glass, bm_brass, ordered_balc, height=BALUSTRADE_H, post_stride=2, closed=False)

    # L1 Signature Concentric Glowing Oval Ceiling LED Rings (directly visible through curved glass!)
    def add_ceil_halo(cx, cy, cz, rx, ry, w_ring=0.14, segs=44, with_medallion=True):
        if with_medallion:
            m_ring = [bm_ceil_oak.verts.new((cx + (rx - 0.10) * math.cos(math.tau * k / segs),
                                             cy + (ry - 0.10) * math.sin(math.tau * k / segs), cz + 0.015)) for k in range(segs)]
            bm_ceil_oak.faces.new(list(reversed(m_ring)))
        ri = [bm_led.verts.new((cx + (rx - w_ring * 0.5) * math.cos(math.tau * k / segs),
                                cy + (ry - w_ring * 0.5) * math.sin(math.tau * k / segs), cz)) for k in range(segs)]
        ro = [bm_led.verts.new((cx + (rx + w_ring * 0.5) * math.cos(math.tau * k / segs),
                                cy + (ry + w_ring * 0.5) * math.sin(math.tau * k / segs), cz)) for k in range(segs)]
        for k in range(segs):
            kn = (k + 1) % segs
            bm_led.faces.new((ri[kn], ro[kn], ro[k], ri[k]))

    # Concentric twin luminous ceiling rings in main East concourse (exact signature of garden_station-clean.png!)
    add_ceil_halo(5.20, -0.35, CEIL_L1_Z - 0.02, 5.20, 4.65, w_ring=0.18, segs=48, with_medallion=True)
    add_ceil_halo(5.20, -0.35, CEIL_L1_Z - 0.02, 2.75, 2.35, w_ring=0.14, segs=36, with_medallion=False)
    # Glowing ceiling ring in West entrance lounge pavilion & South-West curved glass pod
    add_ceil_halo(-1.50, 0.80, CEIL_L1_Z - 0.02, 2.15, 1.85, w_ring=0.14, segs=32, with_medallion=True)

    # Iconic West Curved Glazed Lounge Pavilion Wing (tucked inside the left white-and-teal C-curve,
    # staying cleanly >= 1.2 m clear of the upper helical ramp curve at (-11.1, -0.4)!)
    west_pod_glass = [
        (-5.60, -4.45), (-7.15, -4.80), (-8.70, -4.68), (-10.05, -4.05),
        (-10.85, -3.05), (-10.95, -2.05), (-10.05, -1.45), (-8.55, -1.35), (-7.10, -1.55),
    ]
    add_planar_curtain_wall_fixed(
        west_pod_glass, FLOOR_L1_Z, CEIL_L1_Z, bm_frame, bm_brass, bm_glass,
        opened_bays=(), closed_loop=False, flip_normal=False, use_brass_mullions=False,
    )
    # Sculpted curved roof canopy over the West Lounge Pavilion (Z = CEIL_L1_Z..DECK_L2_Z) + warm glowing LED ring!
    west_roof_poly = [
        (-4.80, -4.65), (-7.20, -5.08), (-8.90, -4.96), (-10.35, -4.25),
        (-11.20, -3.15), (-11.30, -1.95), (-10.25, -1.25), (-8.50, -1.15),
        (-6.20, -1.35), (-4.60, -2.50),
    ]
    sj.top_slab(bm_slab, [Vector((x, y, 0.0)) for x, y in west_roof_poly], DECK_L2_Z, CEIL_L1_Z, bevel=0.04)
    add_ceil_halo(-8.20, -3.00, CEIL_L1_Z - 0.02, 2.05, 1.35, w_ring=0.14, segs=28, with_medallion=True)

    # ------------------------------------------------------------------
    # 2. GLOWING CYLINDRICAL GLASS ELEVATOR CORE (Z = 0.14 -> 15.40 m, 1.80 m below rail!)
    # ------------------------------------------------------------------
    # 12-sided planar glazed cylinder centered at (LIFT_CX=-1.80, LIFT_CY=-4.80), R=2.15 m
    # Orient so bay 0 sits dead South (-105 deg -> -75 deg, chord = 1.11 m? Make 10-sided -> chord = 1.33 m!)
    # Better: custom 10-bay ring where bay 0 is wide 1.44 m South ground entry AND bay 3 is wide 1.44 m East L2 entry!
    lift_angs = [
        -109.5, -70.5, -36.0, -19.5, +19.5, +54.0, +90.0, +126.0, +162.0, -155.0,
    ]
    lift_xy = [(LIFT_CX + LIFT_R * math.cos(math.radians(a)), LIFT_CY + LIFT_R * math.sin(math.radians(a))) for a in lift_angs]

    # Ground lobby glass cylinder (Z = PLAZA_Z .. FLOOR_L1_Z): bay 0 (-109.5 -> -70.5, South) = Door #1!
    lg_pts = add_planar_curtain_wall_fixed(
        lift_xy, PLAZA_Z, FLOOR_L1_Z - 0.08, bm_frame, bm_brass, bm_glass,
        opened_bays=(0,), transom_z=PLAZA_Z + DOOR_HEIGHT_M,
        closed_loop=True, flip_normal=False, use_brass_mullions=True,
    )
    # Interactive Door #1: Ground Cylindrical Glass Elevator Lobby Hinged Glass+Brass Door!
    d1_p0, d1_p1 = lg_pts[0], lg_pts[1]
    d1_u = (d1_p1 - d1_p0).normalized()
    d1_n = d1_u.cross(Z_AXIS).normalized()
    d1_mid = 0.5 * (d1_p0 + d1_p1)
    d1_w = (d1_p1 - d1_p0).length - 0.044
    d1_h = DOOR_HEIGHT_M - 0.028
    d1_rot = Matrix.Rotation(math.atan2(d1_u.y, d1_u.x), 4, "Z")

    bm_d1b, bm_d1g, bm_d1s = bmesh.new(), bmesh.new(), bmesh.new()
    z0_1 = PLAZA_Z + 0.012
    st_w, rl_h, th_d = 0.062, 0.075, 0.046
    add_box(bm_d1b, d1_mid - d1_u * (0.5 * d1_w - 0.5 * st_w) + Z_AXIS * (z0_1 + 0.5 * d1_h), (st_w, th_d, d1_h), d1_rot)
    add_box(bm_d1b, d1_mid + d1_u * (0.5 * d1_w - 0.5 * st_w) + Z_AXIS * (z0_1 + 0.5 * d1_h), (st_w, th_d, d1_h), d1_rot)
    add_box(bm_d1b, d1_mid + Z_AXIS * (z0_1 + 0.5 * rl_h), (d1_w, th_d, rl_h), d1_rot)
    add_box(bm_d1b, d1_mid + Z_AXIS * (z0_1 + d1_h - 0.5 * rl_h), (d1_w, th_d, rl_h), d1_rot)
    g1_lo = d1_mid - d1_u * (0.5 * d1_w - st_w + 0.004)
    g1_hi = d1_mid + d1_u * (0.5 * d1_w - st_w + 0.004)
    bm_d1g.faces.new((
        bm_d1g.verts.new(g1_lo + Z_AXIS * (z0_1 + rl_h)),
        bm_d1g.verts.new(g1_hi + Z_AXIS * (z0_1 + rl_h)),
        bm_d1g.verts.new(g1_hi + Z_AXIS * (z0_1 + d1_h - rl_h)),
        bm_d1g.verts.new(g1_lo + Z_AXIS * (z0_1 + d1_h - rl_h)),
    ))
    hp1 = d1_mid - d1_u * (0.5 * d1_w - st_w - 0.10)
    for sgn in (-1.0, 1.0):
        off = d1_n * (sgn * (th_d * 0.5 + 0.040))
        hst.add_beam(bm_d1s, hp1 + off + Z_AXIS * (PLAZA_Z + DOOR_HANDLE_H - 0.30),
                     hp1 + off + Z_AXIS * (PLAZA_Z + DOOR_HANDLE_H + 0.30), 0.016, 0.016)
    hinge1 = Vector((d1_p1.x, d1_p1.y, PLAZA_Z))
    yaw1 = math.atan2((d1_p0 - d1_p1).y, (d1_p0 - d1_p1).x)
    d1_glb, d1_sha = interactive_doors.export_door_glb(
        out_dir, "ground_lift_entry",
        [
            ("brass", bm_d1b, mats["brass"], False, 35.0, 1.0),
            ("glass", bm_d1g, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_d1s, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=hinge1, closed_yaw_rad=yaw1, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "ground_lift_entry", "glb": str(d1_glb), "glb_sha256": d1_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(hinge1.x, 4), round(hinge1.y, 4), round(hinge1.z, 4)],
        "closed_yaw_deg": round(math.degrees(yaw1), 3),
        "swing_deg": -95.0,
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(d1_p0.x, 4), round(d1_p0.y, 4)], [round(d1_p1.x, 4), round(d1_p1.y, 4)]],
        "z_range": [round(PLAZA_Z, 3), round(PLAZA_Z + DOOR_HEIGHT_M, 3)],
        "interact_radius": 2.8, "sky_vis": 0.78, "warm_lamp": 0.55, "ao": 0.88,
    })
    hst.add_beam(bm_steel, d1_p0 + Z_AXIS * (PLAZA_Z + 0.008), d1_p1 + Z_AXIS * (PLAZA_Z + 0.008), 0.11, 0.010, up=d1_n)

    # Mid-shaft L1 glass cylinder (Z = FLOOR_L1_Z .. DECK_L2_Z, closed glass viewing shaft through L1)
    add_planar_curtain_wall_fixed(
        lift_xy, FLOOR_L1_Z, DECK_L2_Z - 0.06, bm_frame, bm_brass, bm_glass,
        opened_bays=(), closed_loop=True, flip_normal=False, use_brass_mullions=True,
    )

    # Upper L2 glass lift penthouse drum (Z = DECK_L2_Z .. LIFT_ROOF_Z): bay 3 (-19.5 -> +19.5, East) = Door #4!
    l2g_pts = add_planar_curtain_wall_fixed(
        lift_xy, DECK_L2_Z, LIFT_ROOF_Z - 0.25, bm_frame, bm_brass, bm_glass,
        opened_bays=(3,), transom_z=DECK_L2_Z + DOOR_HEIGHT_M,
        closed_loop=True, flip_normal=False, use_brass_mullions=True,
    )
    # Interactive Door #4: L2 Terrace Glass Elevator Penthouse Sliding Door!
    d4_p0, d4_p1 = l2g_pts[3], l2g_pts[4]
    d4_n = (d4_p1 - d4_p0).cross(Z_AXIS).normalized()
    add_sliding_door(
        "l2_terrace_lift_door", d4_p0, d4_p1,
        DECK_L2_Z, DECK_L2_Z + DOOR_HEIGHT_M - 0.02, d4_n,
        (l2g_pts[5] - l2g_pts[4]).normalized() * ((d4_p1 - d4_p0).length * 0.90),
        track_offset=-0.055,
    )

    # Elevator Core Horizontal Brass Rings, Glowing Warm Interior LED Rings & Penthouse Cap!
    for z_ring, emit_halo in [(PLAZA_Z + 2.80, True), (4.85, False), (FLOOR_L1_Z + 3.60, True), (LIFT_ROOF_Z - 0.25, True)]:
        ring_secs = []
        for k in range(24):
            a = math.tau * k / 24.0
            ca, sa = math.cos(a), math.sin(a)
            p_c = Vector((LIFT_CX + (LIFT_R + 0.05) * ca, LIFT_CY + (LIFT_R + 0.05) * sa, z_ring))
            rn = Vector((ca, sa, 0.0))
            ring_secs.append([p_c - rn * 0.07 - Z_AXIS * 0.06, p_c + rn * 0.07 - Z_AXIS * 0.06,
                              p_c + rn * 0.07 + Z_AXIS * 0.06, p_c - rn * 0.07 + Z_AXIS * 0.06])
        sj.sweep(bm_brass, ring_secs, loop=True)
        if emit_halo:
            add_ceil_halo(LIFT_CX, LIFT_CY, z_ring - 0.08, LIFT_R - 0.35, LIFT_R - 0.35, w_ring=0.14, segs=24, with_medallion=False)

    # Sleek rounded ceramic+brass penthouse roof crown cap (Z = 15.15..15.40 m, strictly < 17.20 m!)
    cap_poly = [Vector((LIFT_CX + (LIFT_R + 0.22) * math.cos(math.tau * k / 24),
                        LIFT_CY + (LIFT_R + 0.22) * math.sin(math.tau * k / 24), 0.0)) for k in range(24)]
    sj.top_slab(bm_slab, cap_poly, LIFT_ROOF_Z, LIFT_ROOF_Z - 0.28, bevel=0.04)

    # Interior Ground & L2 Elevator Mechanical Core Wall + Twin Brushed-Steel Service Doors (`service_panel` role=21)
    # Ground elevator rear shaft wall at Y = LIFT_CY + 0.90 (leaves wide 2.8 m walkable glass vestibule!)
    add_box(bm_brass, (LIFT_CX, LIFT_CY + 1.05, PLAZA_Z + 1.45), (2.40, 0.22, 2.90))
    for sx in (-0.42, +0.42):
        add_box(bm_service, (LIFT_CX + sx, LIFT_CY + 0.92, PLAZA_Z + 1.15), (0.76, 0.04, 2.26))
    # L2 elevator penthouse interior mechanical cabinet on West side (leaves East entry door #4 100% open!)
    add_box(bm_brass, (LIFT_CX - 0.95, LIFT_CY, DECK_L2_Z + 1.45), (0.24, 2.10, 2.90))
    for sy in (-0.40, +0.40):
        add_box(bm_service, (LIFT_CX - 0.81, LIFT_CY + sy, DECK_L2_Z + 1.15), (0.04, 0.74, 2.26))

    # ------------------------------------------------------------------
    # 3. LEVEL 2 OPEN-AIR SKY GARDEN & RAIL-VIEWING TERRACE (Z = 12.00 m!)
    # ------------------------------------------------------------------
    l2_poly = l2_terrace_poly()
    # Curved stairwell cutout hole in L2 slab around STAIR2
    sw_hole_pts = []
    for a_deg in np.linspace(STAIR2_A0_DEG, STAIR2_A1_DEG + 4.0, 16):
        a = math.radians(a_deg)
        sw_hole_pts.append(Vector((STAIR2_CX + (STAIR2_R_OUT + 0.04) * math.cos(a),
                                   STAIR2_CY + (STAIR2_R_OUT + 0.04) * math.sin(a), DECK_L2_Z)))
    for a_deg in np.linspace(STAIR2_A1_DEG + 4.0, STAIR2_A0_DEG, 16):
        a = math.radians(a_deg)
        sw_hole_pts.append(Vector((STAIR2_CX + (STAIR2_R_IN - 0.04) * math.cos(a),
                                   STAIR2_CY + (STAIR2_R_IN - 0.04) * math.sin(a), DECK_L2_Z)))

    # L2 sculptural ceramic slab fascia (bottom Z = CEIL_L1_Z = 11.40, top = DECK_L2_Z = 12.00)
    # Build top surface with stairwell hole + solid perimeter skirt down to CEIL_L1_Z!
    l2_top_v = [Vector((x, y, DECK_L2_Z)) for x, y in l2_poly]
    floor_with_holes(bm_l2_deck, l2_top_v, holes=[list(reversed(sw_hole_pts))], skirt_depth=0.60)
    # Outer ceramic fascia skirt + soffit underside at CEIL_L1_Z
    l2_outer_top = [bm_slab.verts.new((x, y, DECK_L2_Z - 0.01)) for x, y in l2_poly]
    l2_outer_bot = [bm_slab.verts.new((x, y, CEIL_L1_Z)) for x, y in l2_poly]
    n_l2 = len(l2_poly)
    for i in range(n_l2):
        j = (i + 1) % n_l2
        bm_slab.faces.new((l2_outer_bot[i], l2_outer_bot[j], l2_outer_top[j], l2_outer_top[i]))
    # L1 Ceiling soffit underside (with stairwell hole!)
    l2_bot_loop = [Vector((x, y, CEIL_L1_Z)) for x, y in l2_poly]
    sw_hole_bot = [Vector((p.x, p.y, CEIL_L1_Z)) for p in reversed(sw_hole_pts)]
    loops_b = [l2_bot_loop, sw_hole_bot]
    vb_all = [bm_slab.verts.new(p) for path in loops_b for p in path]
    for tri in tessellate_polygon(loops_b):
        f = bm_slab.faces.new([vb_all[i] for i in tri])
        f.normal_update()
        if f.normal.z > 0:
            f.normal_flip()

    # L2 Curved Glass + Brushed Champagne Brass Perimeter Guardrail (signature of garden_station-clean.png!)
    l2_rail_pts = []
    for x, y in l2_poly:
        v = Vector((x - 4.0, y - 0.0, 0.0))
        l2_rail_pts.append(Vector((x, y, DECK_L2_Z)) - v.normalized() * 0.16)
    add_curved_balustrade(bm_glass, bm_brass, l2_rail_pts, height=BALUSTRADE_H, post_stride=2, closed=True)

    # L2 Terraced Sculpted Botanical Planter Beds (hugging East-North & South-East terrace edges, clear of routes!)
    def add_l2_planter(cx, cy, rx, ry, yaw_deg):
        rot = Matrix.Rotation(math.radians(yaw_deg), 3, "Z")
        segs = 20
        po, pi = [], []
        for k in range(segs):
            a = math.tau * k / segs
            lo_o = rot @ Vector((rx * math.cos(a), ry * math.sin(a), 0.0))
            lo_i = rot @ Vector(((rx - 0.14) * math.cos(a), (ry - 0.14) * math.sin(a), 0.0))
            po.append(Vector((cx + lo_o.x, cy + lo_o.y, 0.0)))
            pi.append(Vector((cx + lo_i.x, cy + lo_i.y, 0.0)))
        sj.sweep(bm_l2_kerb, [
            [o + Z_AXIS * (DECK_L2_Z - 0.01), o + Z_AXIS * L2_PLANTER_Z_TOP,
             i + Z_AXIS * L2_PLANTER_Z_TOP, i + Z_AXIS * (DECK_L2_Z - 0.01)]
            for o, i in zip(po, pi)
        ], loop=True)
        rv = [bm_l2_soil.verts.new((p.x, p.y, L2_PLANTER_Z_TOP - 0.04)) for p in pi]
        cv = bm_l2_soil.verts.new((cx, cy, L2_PLANTER_Z_TOP + 0.05))
        for k in range(segs):
            bm_l2_soil.faces.new((cv, rv[k], rv[(k + 1) % segs]))

    add_l2_planter(11.35,  3.20, 1.45, 2.35, -18.0)
    add_l2_planter(10.80, -4.60, 1.55, 1.95,  28.0)
    add_l2_planter( 3.20, -6.95, 2.25, 1.15,   6.0)
    add_l2_planter(-3.30,  2.40, 1.25, 1.85, -12.0)

    # ------------------------------------------------------------------
    # 4. SECOND SWEEPING CURVED STAIRCASE (L1 Z=7.20 -> L2 Z=12.00 m, 30 risers @ 0.160 m!)
    # ------------------------------------------------------------------
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    bm_st_brass = bmesh.new()

    da2 = (STAIR2_A1_DEG - STAIR2_A0_DEG) / float(STAIR2_RISERS)
    dz2 = (DECK_L2_Z - FLOOR_L1_Z) / float(STAIR2_RISERS)
    in_r_pts, out_r_pts = [], []
    ctr2 = Vector((STAIR2_CX, STAIR2_CY, 0.0))

    for k in range(STAIR2_RISERS):
        a0 = STAIR2_A0_DEG + k * da2
        a1 = a0 + da2 * 1.15
        z_t = FLOOR_L1_Z + (k + 1) * dz2
        quad = [
            ctr2 + sj.polar(a0) * STAIR2_R_IN,
            ctr2 + sj.polar(a0) * STAIR2_R_OUT,
            ctr2 + sj.polar(a1) * STAIR2_R_OUT,
            ctr2 + sj.polar(a1) * STAIR2_R_IN,
        ]
        sj.top_slab(bm_st_oak, quad, z_t, z_t - 0.065, bevel=0.008)
        am = 0.5 * (a0 + a1)
        in_r_pts.append(ctr2 + sj.polar(am) * (STAIR2_R_IN + 0.03) + Z_AXIS * z_t)
        out_r_pts.append(ctr2 + sj.polar(am) * (STAIR2_R_OUT - 0.03) + Z_AXIS * z_t)

    # Twin curved structural steel stair stringers
    for r_list in (in_r_pts, out_r_pts):
        for p0, p1 in zip(r_list, r_list[1:]):
            hst.add_beam(bm_st_steel, p0 - Z_AXIS * 0.12, p1 - Z_AXIS * 0.12, 0.075, 0.16)
    # Curved glass + brass stair balustrades
    add_curved_balustrade(bm_st_glass, bm_st_brass, in_r_pts, height=BALUSTRADE_H, post_stride=3, closed=False)
    add_curved_balustrade(bm_st_glass, bm_st_brass, out_r_pts, height=BALUSTRADE_H, post_stride=3, closed=False)

    # L2 Stairwell Perimeter Safety Glass Guardrail (surrounding the curved opening, leaving wide exit!)
    sw_guard_out = [ctr2 + sj.polar(a) * (STAIR2_R_OUT + 0.06) + Z_AXIS * DECK_L2_Z for a in np.linspace(STAIR2_A0_DEG + 2.0, STAIR2_A1_DEG + 10.0, 14)]
    sw_guard_in = [ctr2 + sj.polar(a) * (STAIR2_R_IN - 0.06) + Z_AXIS * DECK_L2_Z for a in np.linspace(STAIR2_A1_DEG + 10.0, STAIR2_A0_DEG + 2.0, 12)]
    sw_guard_back = [sw_guard_in[-1], sw_guard_out[0]]
    add_curved_balustrade(bm_st_glass, bm_st_brass, sw_guard_out, height=BALUSTRADE_H, post_stride=2, closed=False)
    add_curved_balustrade(bm_st_glass, bm_st_brass, sw_guard_in, height=BALUSTRADE_H, post_stride=2, closed=False)
    add_curved_balustrade(bm_st_glass, bm_st_brass, sw_guard_back, height=BALUSTRADE_H, post_stride=1, closed=False)

    # ------------------------------------------------------------------
    # 5. BUILT-IN CONCOURSE TICKET/INFO DESK & GLOWING CYAN FIDS SCREENS (role=20!)
    # ------------------------------------------------------------------
    bm_desk_oak = bmesh.new()
    bm_desk_st = bmesh.new()

    # Sculptural curved Ticket & Information Reception Counter in L1 Concourse
    # CRITICAL: base xy points MUST have z=0.0 because `sj.top_slab` adds z_top / z_bot directly!
    td_c = Vector((TICKET_DESK_XY[0], TICKET_DESK_XY[1], 0.0))
    td_rot = Matrix.Rotation(math.radians(TICKET_DESK_YAW), 4, "Z")
    # Curved crescent reception desk body (oak front slatted drum + travertine counter top + recessed LED kick!)
    n_td = 14
    desk_outer = []
    desk_inner = []
    for k in range(n_td):
        a = math.radians(-68.0 + 136.0 * k / (n_td - 1))
        po = td_c + td_rot @ Vector((1.75 * math.cos(a), 1.55 * math.sin(a), 0.0))
        pi = td_c + td_rot @ Vector((1.05 * math.cos(a), 0.90 * math.sin(a), 0.0))
        desk_outer.append(po)
        desk_inner.append(pi)
    desk_ring = desk_outer + list(reversed(desk_inner))
    sj.top_slab(bm_desk_oak, desk_ring, LOUNGE_L1_Z + 0.96, LOUNGE_L1_Z, bevel=0.01)
    sj.top_slab(bm_desk_st, desk_ring, LOUNGE_L1_Z + 1.03, LOUNGE_L1_Z + 0.955, bevel=0.012)
    # Recessed warm brass/LED accent strip along desk front kickplate
    for a, b in zip(desk_outer, desk_outer[1:]):
        hst.add_beam(bm_led, a + Z_AXIS * (LOUNGE_L1_Z + 0.09), b + Z_AXIS * (LOUNGE_L1_Z + 0.09), 0.025, 0.028)

    # Glowing Cyan FIDS Departure Display Totems (`control_screen`, role=20 with exact [0,1]x[0,1] UVs!)
    def add_fids_totem(base_xyz, yaw_deg, width=1.85, screen_h=1.05, total_h=2.55):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        bp = Vector(base_xyz)
        # Sleek bronze + brass monolithic bezel pedestal
        add_box(bm_frame, bp + rot @ Vector((0.0, 0.0, total_h * 0.5)), (width + 0.14, 0.18, total_h), rot)
        add_box(bm_brass, bp + rot @ Vector((0.0, 0.0, total_h + 0.03)), (width + 0.18, 0.22, 0.06), rot)
        add_box(bm_brass, bp + rot @ Vector((0.0, 0.0, 0.06)), (width + 0.24, 0.34, 0.12), rot)
        # Double-sided glowing cyan timetable screens (`role=20`) cleanly proud by 8 mm, facing strictly OUTWARD!
        z_s0 = total_h - screen_h - 0.16
        z_s1 = total_h - 0.16
        hw = width * 0.47
        for sgn in (-1.0, 1.0):
            y_off = sgn * 0.098
            p0 = bp + rot @ Vector(( hw * sgn, y_off, z_s0))
            p1 = bp + rot @ Vector((-hw * sgn, y_off, z_s0))
            p2 = bp + rot @ Vector((-hw * sgn, y_off, z_s1))
            p3 = bp + rot @ Vector(( hw * sgn, y_off, z_s1))
            add_uv_quad(bm_fids, p0, p1, p2, p3, uv_layer=uv_fids)

    # 3 crisp FIDS departure boards: Ground Plaza arrival totem, L1 Concourse Main FIDS, L2 Sky-Rail Viewing FIDS!
    add_fids_totem((+1.55, -7.85, PLAZA_Z),     yaw_deg=-15.0, width=1.65, screen_h=0.95, total_h=2.45)
    add_fids_totem((+4.45, -1.65, LOUNGE_L1_Z), yaw_deg=+48.0, width=2.10, screen_h=1.10, total_h=2.62)
    add_fids_totem((+0.60, -1.60, DECK_L2_Z),   yaw_deg= 25.0, width=1.75, screen_h=0.95, total_h=2.35)

    for bm in (bm_slab, bm_l1_oak, bm_l2_deck, bm_glass, bm_frame, bm_brass, bm_steel,
               bm_service, bm_l2_kerb, bm_l2_soil, bm_ceil_oak,
               bm_st_oak, bm_st_steel, bm_st_glass, bm_st_brass, bm_desk_oak, bm_desk_st):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # Ensure ceiling medallions & ALL concourse/lift ceiling LED halos strictly face DOWNWARD (-Z)!
    bm_led.normal_update()
    for f in bm_led.faces:
        if f.calc_center_median().z > LOUNGE_L1_Z + 1.5 and f.normal.z > 0.0:
            f.normal_flip()
        elif abs(f.calc_center_median().z - (PLAZA_Z + 2.72)) < 0.25 and f.normal.z > 0.0:
            f.normal_flip()
    for bm_dn in (bm_ceil_oak,):
        bm_dn.normal_update()
        for f in bm_dn.faces:
            if f.normal.z > 0.0:
                f.normal_flip()

    objs.extend([
        hst.link_mesh("concourse_slabs_ceramic", bm_slab, mats["ceramic_deck"], smooth=True, sharp_deg=36.0, uv_scale=0.32),
        hst.link_mesh("concourse_l1_oak_floor", bm_l1_oak, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("terrace_l2_stone_deck", bm_l2_deck, mats["patio_stone"], smooth=False, uv_scale=0.40),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=0.90),
        hst.link_mesh("architectural_brass", bm_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=0.90),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("concourse_led_halos", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("elevator_service_panels", bm_service, mats["service_panel"], smooth=False, uv_scale=1.0),
        hst.link_mesh("fids_departure_screens", bm_fids, mats["fids_screen"], smooth=False, auto_uv=False),
        hst.link_mesh("terrace_planter_kerbs", bm_l2_kerb, mats["ceramic_deck"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("terrace_planter_soil", bm_l2_soil, mats["planter_soil"], smooth=True, sharp_deg=45.0, uv_scale=0.60),
        hst.link_mesh("concourse_ceil_medallions", bm_ceil_oak, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("stair_l1_l2_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("stair_l1_l2_steel", bm_st_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("stair_l1_l2_glass", bm_st_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("stair_l1_l2_brass", bm_st_brass, mats["brass"], smooth=True, sharp_deg=35.0, uv_scale=0.90),
        hst.link_mesh("ticket_desk_oak", bm_desk_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("ticket_desk_stone", bm_desk_st, mats["counter"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
    ])
    return objs, door_records


# ---------------------------------------------------------------------------
# Stage 5: Walkable 3-Level Collision (`collision.json`) & `walk_spec.json`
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

    def append_strip(points_pairs):
        for (a, b), (c, d) in zip(points_pairs, points_pairs[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                walk_tris.append([[round(v, 3) for v in p] for p in tri])

    # 1. Walkable horizontal floors: ground plaza + beveled apron, L1 cantilevered deck, L1 oak lounge, L2 sky terrace
    def clip_poly_halfplane(poly, fn):
        """Sutherland-Hodgman clip of 3D polygon against fn(p) >= 0."""
        if not poly:
            return []
        out = []
        n = len(poly)
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            fa, fb = fn(a), fn(b)
            if fa >= -1e-9:
                out.append(a)
                if fb < -1e-9:
                    t = fa / (fa - fb)
                    out.append([a[k] + (b[k] - a[k]) * t for k in range(3)])
            elif fb >= -1e-9:
                t = fa / (fa - fb)
                out.append([a[k] + (b[k] - a[k]) * t for k in range(3)])
        return out

    def append_tri_subtract_box(tri, xmin, xmax, ymin, ymax):
        """Subtract an XY box from a single 3D triangle so L1 slab never overhangs the approaching ramp."""
        xs = [p[0] for p in tri]
        ys = [p[1] for p in tri]
        if max(xs) <= xmin or min(xs) >= xmax or max(ys) <= ymin or min(ys) >= ymax:
            walk_tris.append(tri)
            return
        # Partition outside region into 4 non-overlapping half-plane strips:
        # 1) x >= xmax, 2) x <= xmin, 3) xmin <= x <= xmax & y >= ymax, 4) xmin <= x <= xmax & y <= ymin
        pieces = [
            clip_poly_halfplane(tri, lambda p: p[0] - xmax),
            clip_poly_halfplane(tri, lambda p: xmin - p[0]),
            clip_poly_halfplane(
                clip_poly_halfplane(clip_poly_halfplane(tri, lambda p: p[0] - xmin), lambda p: xmax - p[0]),
                lambda p: p[1] - ymax,
            ),
            clip_poly_halfplane(
                clip_poly_halfplane(clip_poly_halfplane(tri, lambda p: p[0] - xmin), lambda p: xmax - p[0]),
                lambda p: ymin - p[1],
            ),
        ]
        for poly in pieces:
            for k in range(1, len(poly) - 1):
                a, b, c = poly[0], poly[k], poly[k + 1]
                area2 = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
                if area2 > 1e-4:
                    walk_tris.append([[round(v, 3) for v in pt] for pt in (a, b, c)])

    raw_floors = []
    for name in ("ground_plaza_apron", "concourse_slabs_ceramic", "concourse_l1_oak_floor", "terrace_l2_stone_deck"):
        o = bpy.data.objects.get(name)
        if o:
            # Exclude elevator penthouse roof cap (Z > 14.0) from walkable decks!
            add_mesh_tris(o, raw_floors, nz_min=0.75, z_max_filter=13.5)
    for tri in raw_floors:
        zavg = (tri[0][2] + tri[1][2] + tri[2][2]) / 3.0
        if 7.45 <= zavg <= 7.75:
            # Remove L1 overhang directly above the climbing helical ramp (X in [-12.5, -6.62], Y in [-1.60, +1.60])
            append_tri_subtract_box(tri, -12.50, -6.62, -1.60, 1.60)
        else:
            walk_tris.append(tri)

    # 2. Smooth continuous ramped helical collision ribbon (Ground PLAZA_Z -> L1 FLOOR_L1_Z!)
    ramp_pairs = []
    for k in range(RAMP_RISERS * 2 + 1):
        t = k / float(RAMP_RISERS * 2)
        x, y, z, ang = helical_ramp_centerline(t)
        rad_out = Vector((math.cos(ang), math.sin(ang), 0.0))
        pc = Vector((x, y, z))
        ramp_pairs.append([pc - rad_out * (RAMP_HALF_W - 0.04), pc + rad_out * (RAMP_HALF_W - 0.04)])
    append_strip(ramp_pairs)
    # Smooth landing apron bridging top of helical ramp cleanly onto L1 West Concourse Deck!
    x_top, y_top, _, ang_top = helical_ramp_centerline(1.0)
    rad_t = Vector((math.cos(ang_top), math.sin(ang_top), 0.0))
    tan_t = Vector((math.sin(ang_top), -math.cos(ang_top), 0.0))  # clockwise travel tangent
    p_top = Vector((x_top, y_top, FLOOR_L1_Z))
    append_strip([
        [p_top - rad_t * (RAMP_HALF_W - 0.04), p_top + rad_t * (RAMP_HALF_W - 0.04)],
        [p_top + tan_t * 2.20 - rad_t * 1.45,  p_top + tan_t * 2.20 + rad_t * 1.45],
    ])

    # 3. Smooth continuous curved collision ramp for L1 -> L2 Staircase (FLOOR_L1_Z -> DECK_L2_Z!)
    ctr2 = Vector((STAIR2_CX, STAIR2_CY, 0.0))
    st2_pairs = []
    for k in range(STAIR2_RISERS * 2 + 1):
        t = k / float(STAIR2_RISERS * 2)
        a = STAIR2_A0_DEG + (STAIR2_A1_DEG - STAIR2_A0_DEG) * t
        z = FLOOR_L1_Z + (DECK_L2_Z - FLOOR_L1_Z) * t
        st2_pairs.append([
            ctr2 + sj.polar(a) * (STAIR2_R_IN + 0.02) + Z_AXIS * z,
            ctr2 + sj.polar(a) * (STAIR2_R_OUT - 0.02) + Z_AXIS * z,
        ])
    # Top landing bridge extending 10 deg past top riser cleanly onto L2 terrace deck
    for extra_a in (STAIR2_A1_DEG - 4.0, STAIR2_A1_DEG - 10.0):
        st2_pairs.append([
            ctr2 + sj.polar(extra_a) * (STAIR2_R_IN - 0.06) + Z_AXIS * DECK_L2_Z,
            ctr2 + sj.polar(extra_a) * (STAIR2_R_OUT + 0.06) + Z_AXIS * DECK_L2_Z,
        ])
    append_strip(st2_pairs)

    # 4. Wall collision: all vertical glass walls, balustrades, planters, ticket desk, FIDS totems, elevator cores
    for name in (
        "architectural_glass", "helical_ramp_glass", "stair_l1_l2_glass",
        "ground_planter_kerbs", "terrace_planter_kerbs",
        "ticket_desk_oak", "elevator_service_panels", "glazing_frames",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_filter=16.2)

    # Decimated shell structural legs below Z=16.5 (zero collision triangles in the Z=[17.2, 23.85] rail zone!)
    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.ops.object.select_all(action="DESELECT")
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 1400 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.55, z_max_filter=16.5)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # 5. Emit `walk_spec.json` (`prepend_access: false`, `instances: [0, 1, 2]`, full 3-level walk + 4 doors + 6 barriers!)
    pz, f1, d2 = PLAZA_Z, FLOOR_L1_Z, DECK_L2_Z

    # Sample smooth centerline points up the sweeping helical ramp (t=0 -> 1)
    ramp_route = []
    for k in range(33):
        t = k / 32.0
        x, y, z, _ = helical_ramp_centerline(t)
        ramp_route.append([round(x, 3), round(y, 3), round(z, 3)])

    # Sample smooth centerline points up the L1 -> L2 curved staircase
    st2_r_mid = 0.5 * (STAIR2_R_IN + STAIR2_R_OUT)
    st2_route = []
    for k in range(25):
        t = k / 24.0
        a = math.radians(STAIR2_A0_DEG + (STAIR2_A1_DEG - STAIR2_A0_DEG) * t)
        z = f1 + (d2 - f1) * t
        st2_route.append([round(STAIR2_CX + st2_r_mid * math.cos(a), 3),
                          round(STAIR2_CY + st2_r_mid * math.sin(a), 3), round(z, 3)])

    # Door #2 West Concourse Entry center & Door #3 East Balcony center
    l1_gp = l1_glass_wall_stations()
    dw_mid = 0.5 * (Vector((*l1_gp[31], f1)) + Vector((*l1_gp[32], f1)))
    de_mid = 0.5 * (Vector((*l1_gp[13], f1)) + Vector((*l1_gp[14], f1)))

    # Main 3-Level Grand Tour Route: Ground Plaza -> Glass Lift Lobby -> Helical Ramp -> L1 Glazed Concourse
    # -> East Panoramic Balcony -> Curved Stair -> Open-Air L2 Sky Garden Terrace -> L2 Lift Vestibule!
    route_grand_tour = [
        [-1.80, -11.50, pz],             # Front open stone plaza arrival
        [-1.80,  -8.40, pz],             # Approach glowing cylindrical glass lift core
        [-1.80,  -6.95, pz],             # Through interactive Door #1 (ground_lift_entry)!
        [-1.80,  -5.40, pz],             # Inside cylindrical glass elevator lobby!
        [-1.80,  -6.95, pz],             # Back out onto front plaza
        [-1.80, -11.80, pz],
        [-3.60, -12.90, pz],             # Approach sweeping helical concrete stair start
        *ramp_route,                     # Glide smoothly up 46-step helical ramp (0.14 -> 7.20 m)!
        [-6.35,   0.80, f1],             # L1 West arrival landing deck
        [round(dw_mid.x - 1.25, 3), round(dw_mid.y, 3), f1],
        [round(dw_mid.x, 3),        round(dw_mid.y, 3), f1],  # Through Door #2 (l1_concourse_west_entry)!
        [-2.80,   0.75, LOUNGE_L1_Z],    # Inside L1 Glazed Concourse Lounge!
        [-0.80,   1.40, LOUNGE_L1_Z],    # Wide concourse aisle past ticket desk
        [ 4.20,   0.20, LOUNGE_L1_Z],    # Center of panoramic East glazed concourse
        [ 9.60,   0.00, LOUNGE_L1_Z],    # Approach East balcony sliding door
        [round(de_mid.x, 3),        round(de_mid.y, 3), f1],  # Through Door #3 (l1_concourse_east_balcony)!
        [13.45,   0.00, f1],             # Out on cantilevered East Panoramic Balcony!
        [round(de_mid.x, 3),        round(de_mid.y, 3), f1],  # Back inside concourse
        [ 7.60,   1.80, LOUNGE_L1_Z],
        [ 3.80,   1.20, LOUNGE_L1_Z],
        [ 0.55,   2.15, LOUNGE_L1_Z],    # Approach bottom of curved L1->L2 staircase (at 165 deg around (3.20, 2.35)!)
        [ 0.85,   2.75, LOUNGE_L1_Z],
        *st2_route,                      # Climb smoothly up 32-step curved stair (7.60 -> 12.50 m)!
        [ 5.95,   2.95, d2],             # Emerge cleanly onto Open-Air L2 Sky Garden Terrace!
        [ 7.20,   1.40, d2],             # Open-air rail-viewing promenade under soaring canopy
        [ 5.80,  -2.40, d2],             # Stroll south across sky-garden lounge deck
        [ 2.20,  -4.80, d2],             # Approach L2 glass lift penthouse vestibule
        [ 0.35,  -4.80, d2],             # Through Door #4 (l2_terrace_lift_door)!
        [-1.10,  -4.80, d2],             # Inside L2 glass elevator vestibule!
    ]

    # Secondary Ground Plaza Arch Promenade Route (subdivided <= 3.0 m per segment for 240-frame Walker budget)
    route_plaza_arches = [
        [-1.80, -11.50, pz],
        [ 0.00, -10.30, pz],
        [ 1.50,  -9.20, pz],
        [ 4.65,  -7.85, pz],
        [ 7.80,  -6.50, pz],
        [ 8.10,  -3.25, pz],
        [ 8.40,   0.00, pz],             # Under monumental East cantilevered concourse & portal arches!
        [ 8.30,  +3.25, pz],
        [ 8.20,  +6.50, pz],
        [ 8.35,  +8.35, pz],
        [ 8.50, +10.20, pz],
    ]

    walk_spec = {
        "id": "garden_station",
        "prepend_access": False,
        "instances": [0, 1, 2],
        "routes": [
            {"name": "plaza_ramp_concourse_skygarden", "prepend_access": False, "points": route_grand_tour},
            {"name": "plaza_under_portal_arches", "prepend_access": False, "points": route_plaza_arches},
        ],
        "door_checks": [
            {"name": "ground_lift_entry",
             "from": [-1.80, -8.30, pz], "to": [-1.80, -5.60, pz]},
            {"name": "l1_concourse_west_entry",
             "from": [round(dw_mid.x - 1.35, 3), round(dw_mid.y, 3), f1],
             "to":   [round(dw_mid.x + 1.35, 3), round(dw_mid.y, 3), LOUNGE_L1_Z]},
            {"name": "l1_concourse_east_balcony",
             "from": [round(de_mid.x - 1.35, 3), round(de_mid.y, 3), LOUNGE_L1_Z],
             "to":   [round(de_mid.x + 1.20, 3), round(de_mid.y, 3), f1]},
            {"name": "l2_terrace_lift_door",
             "from": [1.80, -4.80, d2], "to": [-0.90, -4.80, d2]},
        ],
        "barriers": [
            {"name": "ground_lift_west_glass",    "from": [-5.20, -4.80, pz], "to": [-2.80, -4.80, pz]},
            {"name": "l1_east_glass_south_bay",   "from": [ 8.50, -5.20, LOUNGE_L1_Z], "to": [11.20, -7.20, f1]},
            {"name": "l1_east_balcony_rail",      "from": [13.20,  0.00, f1], "to": [15.40,  0.00, f1]},
            {"name": "l2_east_terrace_rail",      "from": [12.00,  0.00, d2], "to": [14.60,  0.00, d2]},
            {"name": "l2_north_terrace_rail",     "from": [ 5.00,  7.20, d2], "to": [ 5.00,  9.80, d2]},
            {"name": "l2_stairwell_guard",        "from": [ 3.20,  4.20, d2], "to": [ 3.20,  6.40, d2]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 6: Zero-Conflict UV1 Packing & Cycles OPTIX GI Lightmap Bake (GPU Lock!)
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size=1024):
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get("UVMap"):
            hst.box_project_uv(o, scale=0.4, layer_name="UVMap")
        lm_uv = o.data.uv_layers.get("UVLightmap") or o.data.uv_layers.new(name="UVLightmap")
        lm_uv.active = True
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get("city_material", "")) if mat0 else ""
        if cm not in ("arch_glass", "arch_water"):
            bake_objs.append(o)

    from furnished_contacts import receivers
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
            island_margin=0.0014, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
        )
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")

        for shape, margin in [
            ("CONCAVE", 0.0024), ("CONCAVE", 0.0030),
            ("CONVEX", 0.0030), ("AABB", 0.0035), ("AABB", 0.0046),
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

    with gpu_lock(GPU_LOCK_PATH, owner="e2-garden-station"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=96.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "helical_ramp_glass", "stair_l1_l2_glass"):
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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.55)

        print("BAKE 3/3: Cycles Warm Concourse, Lift Core & Canopy Soffit GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        for lname, loc, energy, radius in [
            ("_BL_Lift_Gnd",   (LIFT_CX, LIFT_CY, 2.60),       520, 0.75),
            ("_BL_Lift_L1",    (LIFT_CX, LIFT_CY, 9.80),       460, 0.75),
            ("_BL_Lift_L2",    (LIFT_CX, LIFT_CY, 14.30),      420, 0.70),
            ("_BL_Plaza_Arch", ( 8.40,  0.00,  4.80),          550, 1.40),
            ("_BL_L1_Center",  ( 5.20, -0.35, 10.65),          980, 1.60),
            ("_BL_L1_North",   ( 5.00,  4.50, 10.65),          620, 1.20),
            ("_BL_L1_South",   ( 5.00, -4.80, 10.65),          620, 1.20),
            ("_BL_L1_East",    (10.00,  0.00, 10.65),          640, 1.20),
            ("_BL_L1_West",    (-1.80,  0.80, 10.65),          580, 1.10),
            ("_BL_L2_Sky",     ( 5.20,  0.00, 14.40),          420, 1.80),
            ("_BL_Canopy_C",   ( 5.20,  0.00, 26.20),         1800, 2.80),
            ("_BL_Canopy_W",   (-2.50,  0.00, 25.60),         1100, 2.20),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.70, 0.34)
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


def verify_rail_tunnel_clearance(all_objs):
    """Exact triangle-AABB intersection test guaranteeing ZERO triangles inside |Y|<=4.40, Z in [17.20, 23.85]!"""
    bmin = np.array([-100.0, -RAIL_CLEAR_ABS_Y, RAIL_CLEAR_Z_MIN], dtype="f8")
    bmax = np.array([+100.0, +RAIL_CLEAR_ABS_Y, RAIL_CLEAR_Z_MAX], dtype="f8")
    violations = {}
    for o in all_objs:
        mesh = o.data
        mesh.calc_loop_triangles()
        M = np.array(o.matrix_world, dtype="f8")
        pts = np.empty((len(mesh.vertices), 3), dtype="f4")
        mesh.vertices.foreach_get("co", pts.ravel())
        wp = pts.astype("f8") @ M[:3, :3].T + M[:3, 3]
        tris = np.empty((len(mesh.loop_triangles), 3), dtype="i4")
        mesh.loop_triangles.foreach_get("vertices", tris.ravel())
        tv = wp[tris]  # (T, 3, 3)
        # Conservative AABB check first, then exact SAT / clipped Y-Z segment test
        tlo = tv.min(axis=1)
        thi = tv.max(axis=1)
        cand = np.flatnonzero((thi[:, 1] >= bmin[1]) & (tlo[:, 1] <= bmax[1]) &
                              (thi[:, 2] >= bmin[2]) & (tlo[:, 2] <= bmax[2]))
        if len(cand):
            # Exact 2D polygon-box intersection in YZ plane (since tunnel runs along all X!)
            hits = 0
            for idx in cand:
                yz = tv[idx, :, 1:3]
                if _tri_2d_intersects_rect(yz, -RAIL_CLEAR_ABS_Y, RAIL_CLEAR_ABS_Y, RAIL_CLEAR_Z_MIN, RAIL_CLEAR_Z_MAX):
                    hits += 1
            if hits:
                violations[o.name] = hits
    return violations


def _tri_2d_intersects_rect(tri_yz, xmin, xmax, ymin, ymax) -> bool:
    """Exact 2D Sutherland-Hodgman polygon clip of a triangle against an axis-aligned rectangle."""
    poly = [tuple(p) for p in tri_yz]

    def clip_edge(pts, inside_fn, intersect_fn):
        if not pts:
            return []
        out = []
        prev = pts[-1]
        prev_in = inside_fn(prev)
        for cur in pts:
            cur_in = inside_fn(cur)
            if cur_in:
                if not prev_in:
                    out.append(intersect_fn(prev, cur))
                out.append(cur)
            elif prev_in:
                out.append(intersect_fn(prev, cur))
            prev, prev_in = cur, cur_in
        return out

    poly = clip_edge(poly, lambda p: p[0] >= xmin, lambda a, b: (xmin, a[1] + (b[1] - a[1]) * (xmin - a[0]) / max(1e-12, abs(b[0] - a[0])) * (1 if b[0] >= a[0] else -1)))
    poly = clip_edge(poly, lambda p: p[0] <= xmax, lambda a, b: (xmax, a[1] + (b[1] - a[1]) * (xmax - a[0]) / max(1e-12, abs(b[0] - a[0])) * (1 if b[0] >= a[0] else -1)))
    poly = clip_edge(poly, lambda p: p[1] >= ymin, lambda a, b: (a[0] + (b[0] - a[0]) * (ymin - a[1]) / max(1e-12, abs(b[1] - a[1])) * (1 if b[1] >= a[1] else -1), ymin))
    poly = clip_edge(poly, lambda p: p[1] <= ymax, lambda a, b: (a[0] + (b[0] - a[0]) * (ymax - a[1]) / max(1e-12, abs(b[1] - a[1])) * (1 if b[1] >= a[1] else -1), ymax))
    return len(poly) >= 3


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--tripo", type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != REQUIRED_TRIPO_SHA256:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {REQUIRED_TRIPO_SHA256}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_station_materials(a.scans)

    shell, shell_extras = build_sculptural_shell_and_canopy(mats)
    pv_objs, laminate = build_coupled_pv_canopy(shell, mats)
    site_objs = build_ground_plaza_planters_and_ramp(mats)
    concourse_objs, door_records = build_concourse_terrace_lift_stairs_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)

    # CRITICAL: `Tripo_Carved_Shell` FIRST, `solar_pv_arrays` IMMEDIATELY before `solar_pv_frames`!
    all_objs = [shell, *pv_objs, *shell_extras, *site_objs, *concourse_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "garden_station"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    w_m, d_m, h_m = float(hi[0] - lo[0]), float(hi[1] - lo[1]), float(hi[2] - lo[2])
    print(
        f"AAA garden_station: {len(all_objs)} parts, {total_tris} tris, "
        f"size={w_m:.3f} x {d_m:.3f} x {h_m:.3f} m, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()}",
        flush=True,
    )

    # Strict contract checks at build time!
    if total_tris > 59000:
        raise ValueError(f"Architecture exceeds LOD0 budget ({total_tris} > 59000)")
    if abs(lo[2]) > 0.002:
        raise ValueError(f"Ground datum violated: lo[2] = {lo[2]:.5f} (must be 0.000!)")
    if abs(hi[2] - HEIGHT_M) > 0.30:
        raise ValueError(f"Height violated: hi[2] = {hi[2]:.3f} (expected 30.00 +/- 0.30 m)")
    if abs(w_m - LEGACY_WIDTH_M) / LEGACY_WIDTH_M > 0.04 or abs(d_m - LEGACY_DEPTH_M) / LEGACY_DEPTH_M > 0.04:
        raise ValueError(f"XY footprint outside +/-4% of legacy {LEGACY_WIDTH_M:.2f}x{LEGACY_DEPTH_M:.2f}: got {w_m:.2f}x{d_m:.2f}")

    rail_viols = verify_rail_tunnel_clearance(all_objs)
    if rail_viols:
        raise ValueError(f"RAIL TUNNEL VIOLATION (|Y|<=4.40, Z in [17.20, 23.85]): {rail_viols}")
    print("RAIL CLEARANCE CHECK: 0 triangles inside |Y|<=4.40 m, Z in [17.20, 23.85 m]!", flush=True)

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
        "id": "garden_station",
        "kind": "station",
        "floors": 3,
        "backend": "Class-A analytical sculptural ribbon & PV canopy shell (Tripo H3.1 provenance) + CAD concourse millwork + CC0 instanced prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], 0.0]],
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
        "rail_tunnel_clearance": {
            "abs_y_m": RAIL_CLEAR_ABS_Y,
            "z_min_m": RAIL_CLEAR_Z_MIN,
            "z_max_m": RAIL_CLEAR_Z_MAX,
            "triangles_inside": 0,
        },
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            "interactive_doors.py": hst.sha256_file(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": hst.sha256_file(Path(hst.__file__)),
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
