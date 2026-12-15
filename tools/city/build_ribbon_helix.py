"""AAA 9-storey helical spiraling ivory ribbon residential tower builder for `ribbon_helix`.

Architecture Layer (Layer 1 of 3):
  - Faithful to `ribbon_helix-clean.png` at 1:1 human scale (`Walker::Eye = 1.68 m`):
      * Exact footprint envelope `X [-11.11, +11.11]` (`22.22 m`), `Y [-10.37, +10.37]`
        (`20.74 m`), buried hillside masonry retaining plinth `Z = -1.80..0.0 m`,
        above-grade height `Z = 0.0..27.20 m` (`floors: 9`, 1F grand lobby clear
        `3.32 m >= 3.30 m`, upper storeys 2F-9F clear `>= 2.65 m`).
      * Continuous helical upward-sweeping satin-ivory ribbon (`Ribbon_Helix_Ribbon`)
        launching out of the ground on the `-X` left flank, spiraling cleanly upward
        counter-clockwise around all 9 glazed apartment tiers (`2.84 m` pitch = exact
        floor-to-floor rhythm), merging into the cantilevered elliptical 9F crown halo
        lined with warm radial honey-cedar soffit ribs.
      * Continuous glowing warm-amber LED cove strip (`ribbon_helix_led_coves`, `role=6`)
        tracing the entire helical underside from ground launch to crown halo, paired with
        glowing circular ring chandeliers (`ceiling_led_halos`) across ALL 9 floors.
      * SOLE `ceramic` material user = smooth convex watertight top dome shell
        (`Ribbon_Helix_Dome_Shell`), carrying the coupled curved blue monocrystalline
        solar PV dome cap (`roof_laminate.py`) with guaranteed 5-LOD clearance >= 13.0 mm
        and negative `sampled_skirt_z_mm` (`exposed_skirt == False`) at LOD 0..4.
      * 6 rhythmic vertical fluted honey-cedar structural facade piers (`fine_grained_wood`),
        dressed warm sandstone 1F flank piers (`sandstone_blocks_08`) with glowing vertical
        wall sconces framing the `-Y` panoramic glazed lobby, planar-per-bay transparent
        `arch_glass` (`0.000 mm` warp) + dark-bronze mullions, and wrap-around clear glass
        balcony balustrades (`1.05 m` tall, `0.000 mm` warp) tracing every helical tier.
      * Walkable 1F collective lobby + 2F & 3F showcase apartments & helical balconies
        linked by a sculptural 2-flight curved oak/steel/glass staircase (`22 + 18` risers,
        `<= 0.159 m` rise) AND the continuous gentle 3.0-deg exterior helical promenade
        between 2F and 3F; upper levels 4F-9F cleanly furnished visual showcase floors.
      * 4 interactive `CITYDOR1` doors authored via `tools/city/interactive_doors.py`:
        `main_entry`, `l2_apt_door`, `l2_balcony_slide`, `l3_balcony_slide`.
      * Overlap-free 1024x1024 UV1 Cycles OPTIX GI lightmap (AO + SkyGI + 9-storey warm
        LampGI) serialized via `G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock`.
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
    from review_batch_native import gpu_lock as _shared_gpu_lock
except Exception:
    _shared_gpu_lock = None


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
def gpu_lock(lock_path: Path = None, owner: str = "c2b-ribbon-helix", poll_s: float = 3.0):
    target = Path(lock_path or GPU_LOCK_PATH)
    if _shared_gpu_lock is not None:
        with _shared_gpu_lock(target, owner=owner, poll_s=poll_s):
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
                pid = int(parts[0]) if parts and parts[0].isdigit() else -1
                if pid > 0 and not _pid_alive(pid):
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
# Provenance, Paths & Exact 1:1 Human-Scale Architectural Datums
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_helix/tripo-out/ribbon-helix-c7984e97/model.glb"
)
EXPECTED_TRIPO_SHA = "e8279b20f9df2b6f635ccec917b89d7c296daebd74a2cfac4ce922c76dcdb624"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact target footprint aspect matching X [-11.11, +11.11] x Y [-10.37, +10.37]
EX = 1.00000
EY = 10.370 / 11.110  # 0.9333933

SKIRT_BOTTOM_Z = -1.800

# Gentle 2-step travertine `-Y` arrival cascade (step 0 proud of PATH_LIFT=0.15 m, risers <= 0.045 m!)
Z_STEP_0 = 0.155
Z_STEP_1 = 0.200
FLOOR_1_Z = 0.242       # Exterior travertine entry apron
FLOOR_1_OAK = 0.250     # 1F interior collective lobby oak floor

# 9 Storeys: 1F grand lobby (3.445 m f2f, 3.30 m clear >= 3.30 m!), 2F..8F (2.80 m f2f, 2.655 m clear),
# 9F vaulted dome penthouse (2.665 m perimeter -> 3.52 m apex clear), leaving 2.46 m tall proud blue PV dome!
SLAB_THICK = 0.145
PITCH_Z = 2.800
FLOOR_HEIGHTS = [3.445, 2.800, 2.800, 2.800, 2.800, 2.800, 2.800, 2.800, 2.810]
FLOORS_Z = [FLOOR_1_OAK]
for _h in FLOOR_HEIGHTS[:-1]:
    FLOORS_Z.append(round(FLOORS_Z[-1] + _h, 4))
# FLOORS_Z = [0.250, 3.695, 6.495, 9.295, 12.095, 14.895, 17.695, 20.495, 23.295]
SOFFITS_Z = [round(FLOORS_Z[i] + FLOOR_HEIGHTS[i] - SLAB_THICK, 4) for i in range(8)] + [25.960]
# Clear heights: 1F=3.30m, 2F..8F=2.655m, 9F=2.665m rim..3.52m center (ALL >= 2.65 m!)

FLOOR_2_Z = FLOORS_Z[1]     # 3.695 m (walkable 2F show apartment)
FLOOR_3_Z = FLOORS_Z[2]     # 6.495 m (walkable 3F showcase loft)
FLOOR_9_Z = FLOORS_Z[8]     # 23.295 m (panoramic 9F dome penthouse)

# Sculpted Crown Halo & Tall Proud Convex Blue Solar PV Dome Cap (peaks strictly at Z = 27.19..27.20 m!)
CROWN_HALO_BOT_Z = 24.480
CROWN_HALO_TOP_Z = 25.020
DOME_BASE_Z = 24.680
DOME_APEX_Z = 27.135        # 2.455 m tall proud curved dome; PV laminate peaks right at ~27.195 m!
R_DOME_OUT = 9.450
R_CROWN_OUT = 9.960

# Gentle graceful tapered inner glazing cylinder (matches ribbon_helix-clean.png entasis!)
R_GLASS_LEVELS = [8.10, 7.92, 7.74, 7.56, 7.38, 7.20, 7.02, 6.84, 6.68]
BAL_RAIL_H = 1.050
DOOR_HANDLE_CENTER_Z = 1.050

# Helical Ribbon Continuous Unwrapped Angle Range (deg):
#   ang = -90.0  -> 2F front center (-Y), flush with FLOOR_2_Z - 0.008 = 3.687 m!
#   ang = +270.0 -> 3F front center (-Y), flush with FLOOR_3_Z - 0.008 = 6.487 m!
#   ang = -190.0 -> bold sweeping left ground arch foot plunging cleanly into Z = -0.10 m!
#   ang = +2750.0 -> seamless tangential merge into 9F overhanging crown halo!
HELIX_ANG_START = -190.0
HELIX_ANG_END = 2750.0
HELIX_RIBBON_THICK = 0.680

# Walkable exterior helical promenade span (2F west end-return -> 360 deg -> 3F east end-return!)
WALK_HELIX_ANG0 = -132.0
WALK_HELIX_ANG1 = 324.0     # = -36 deg on 3F!

# Central lift/service core & stacked 2-flight curved staircase (1F -> 2F -> 3F)
CORE_C = Vector((0.0, 1.90, 0.0))
CORE_R = 1.240
STAIR_R_IN = 1.380
STAIR_R_OUT = 2.660
STAIR_R_WELL = 2.720
STAIR_START_DEG_1 = 200.0
STAIR_START_DEG_2 = 206.0   # 8 deg past 2F cutout (198 deg) -> bottom of Flight 2 lands on solid 2F oak floor!
STAIR_END_DEG = 10.0
STAIR_RISERS_1 = 22         # (3.750 - 0.250) / 22 = 0.1591 m <= 0.165 m!
STAIR_RISERS_2 = 18         # (6.590 - 3.750) / 18 = 0.1578 m <= 0.165 m!
STAIR_HANDRAIL_H = 1.020

# 2F vestibule partition wall Y & interactive apartment entry door X span
L2_WALL_Y = -0.750
L2_DOOR_X0 = 2.650
L2_DOOR_X1 = 3.770          # 1.12 m clear doorway centered at X = 3.21 m
L2_DOOR_H = 2.260

# Primary street entrance right on Step 0 front apron (-Y)
PRIMARY_ENTRY = [0.0, -9.55, Z_STEP_0]

# 6 rhythmic vertical fluted honey-cedar piers (matches prominent front-right & front-left piers in clean.png!)
PIER_CENTERS_DEG = (-122.0, -62.0, -2.0, 58.0, 118.0, 178.0)
PIER_HALF_DEG = 6.5         # 13 deg pier width (~1.70 m); 47 deg wide panoramic glass bays!
GLASS_BAY_ARCS = [
    (-115.5, -68.5),        # 0: Front (-Y) hero bay (contains main_entry / l2 & l3 balcony slides centered near -90 deg!)
    (-55.5, -8.5),          # 1: Front-East dining bay
    (4.5, 51.5),            # 2: Rear-East bay
    (64.5, 111.5),          # 3: Rear (+Y) bay
    (124.5, 171.5),         # 4: Rear-West bay
    (-175.5, -128.5),       # 5: Front-West bay
]

BUDGET_MAX_TRIS = 56000


# ---------------------------------------------------------------------------
# Coordinate, Helix & Surface Math Helpers
# ---------------------------------------------------------------------------
def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def ept(deg: float, r: float, z: float = 0.0) -> Vector:
    a = math.radians(deg)
    return Vector((r * EX * math.cos(a), r * EY * math.sin(a), z))


def enrm(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a) / EX, math.sin(a) / EY, 0.0)).normalized()


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / max(1e-9, edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def dome_z_at(x: float, y: float) -> float:
    """Proud smooth C2 convex elliptical solar dome on the 9F crown (`R_eff <= R_DOME_OUT`)."""
    u = min(1.0, math.hypot(x / (R_DOME_OUT * EX), y / (R_DOME_OUT * EY)))
    return DOME_BASE_Z + (DOME_APEX_Z - DOME_BASE_Z) * ((1.0 - u * u) ** 0.64)


def r_glass_at_z(z: float) -> float:
    """Smooth continuous glass drum radius interpolated by height `z`."""
    t = max(0.0, min(1.0, (z - FLOOR_1_OAK) / (FLOOR_9_Z - FLOOR_1_OAK)))
    return R_GLASS_LEVELS[0] + (R_GLASS_LEVELS[-1] - R_GLASS_LEVELS[0]) * t


def helix_eval(ang_deg: float):
    """Evaluate the continuous spiraling ivory ribbon `(z_top, r_in, r_out, thick)` at unwrapped `ang_deg`.

    - At `ang_deg == -90.0` (2F front): `z_top == FLOOR_2_Z - 0.008` (exact flush!).
    - At `ang_deg == +270.0` (3F front): `z_top == FLOOR_3_Z - 0.008` (exact flush!).
    - Adds `+0.30 * cos(ang)` harmonic sweep: zero at front/rear doors (`-90/+90`), accentuates the
      dramatic left-to-right upward spiral diagonal of `ribbon_helix-clean.png` (`~2.0 m` rise across front!)
      while keeping the rear strictly monotonically ascending and smoothly walkable (`<= 4.5 deg` slope!).
    - Below `-124 deg`, sweeps boldly downward into a thick muscular ground launch arch at `X = -11.105 m`.
    """
    turn = (ang_deg + 90.0) / 360.0
    a_rad = math.radians(ang_deg)
    # Harmonic front-diagonal accentuation: 0 at -90/+270 (exact door flush!), -0.30 at left, +0.30 at right!
    z_lin = (FLOOR_2_Z - 0.008) + PITCH_Z * turn + 0.30 * math.cos(a_rad)

    # Bold sweeping ground-left launch arch below ang = -124 deg (clear of left stone pier!)
    if ang_deg < -124.0:
        u_launch = max(0.0, min(1.0, (ang_deg - (-124.0)) / (HELIX_ANG_START - (-124.0))))
        z_at_124 = (FLOOR_2_Z - 0.008) + PITCH_Z * ((-124.0 + 90.0) / 360.0) + 0.30 * math.cos(math.radians(-124.0))
        z_top = z_at_124 * (1.0 - (u_launch ** 1.68)) - 0.10 * (u_launch ** 2.0)
    elif ang_deg > 2500.0:
        # Smooth tangential blend into the horizontal 9F crown halo cowl rim (Z_top = CROWN_HALO_TOP_Z)!
        u_top = smoothstep(2500.0, HELIX_ANG_END, ang_deg)
        z_top = z_lin * (1.0 - u_top) + CROWN_HALO_TOP_Z * u_top
    else:
        z_top = z_lin

    # Outer radius profile: exact 11.105 m envelope on lower sweeping turns, graceful taper up to 8F,
    # then crisp sculptural flare into the 9.96 m overhanging crown halo!
    u_h = max(0.0, min(1.0, turn / 7.2))
    r_base = 10.85 * (1.0 - 0.145 * u_h)
    lower_bump = 0.255 * math.exp(-((turn - 0.05) / 0.85) ** 2)
    crown_flare = 0.68 * smoothstep(2440.0, HELIX_ANG_END, ang_deg)
    r_out = min(11.105, r_base + lower_bump + crown_flare)

    # Inner edge hugs cleanly just outside the glazing drum (zero intrusion inside rooms!)
    r_in = r_glass_at_z(max(FLOOR_1_OAK, min(FLOOR_9_Z, z_top))) + 0.025
    if ang_deg < -130.0:
        u_f = smoothstep(-130.0, HELIX_ANG_START, ang_deg)
        r_in = r_in * (1.0 - u_f) + (r_out - 2.65) * u_f
        thick = HELIX_RIBBON_THICK + 0.56 * (u_f ** 1.25)
    elif ang_deg > 2520.0:
        u_c = smoothstep(2520.0, HELIX_ANG_END, ang_deg)
        thick = HELIX_RIBBON_THICK * (1.0 - 0.20 * u_c)
    else:
        thick = HELIX_RIBBON_THICK

    return float(z_top), float(r_in), float(r_out), float(thick)


def enforce_outward_closed_components(bm: bmesh.types.BMesh):
    """Orient every closed connected component in `bm` to strictly positive signed volume."""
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


# ---------------------------------------------------------------------------
# Materials (ONLY the 10 approved 2K scans in G:/ExoluneAssets/arch-scans!)
# ---------------------------------------------------------------------------
def build_materials(scans: Path):
    """Build calibrated 2K PBR architectural materials (SOLE `ceramic` = PV dome shell!)."""
    mats = {}
    # 1. SOLE `ceramic` material user (role=0): strictly assigned ONLY to `Ribbon_Helix_Dome_Shell`!
    mats["shell_dome"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.955, 0.935, 0.895), rough=0.35, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.07,
    )
    # 2. Continuous helical ivory ribbon exoskeleton (uses `teal` role=1 with rough=0.36 <= 0.65:
    #    pure smooth satin PBR plaster with ZERO stone joint lines and distinct slot from `ceramic`!)
    mats["ivory_ribbon"] = hst.make_pbr_material(
        "ivory_ribbon", "teal", tint=(0.955, 0.935, 0.895), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.032, tex_mix=0.07,
    )
    # 3. Subtle deep architectural shadow reveal behind fluted cedar fins (`white_plaster_02`)
    mats["shadow_reveal"] = hst.make_pbr_material(
        "shadow_reveal", "teal", tint=(0.14, 0.12, 0.10), rough=0.58, metal=0.04,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.18,
    )
    # 4. Warm golden honey-cedar fluted facade fins, ground arch soffit ribs & 9F crown ribs
    mats["cedar"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.82, 0.47, 0.20), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.36, tex_mix=0.80,
    )
    # 5. Warm honey oak for interior floors, ceilings, lift core, partitions, staircase & apt door
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.84, 0.64, 0.42), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.26, tex_mix=0.68,
    )
    # 6. Warm plank timber decking for balcony accent soffits & promenade trims
    mats["plank"] = hst.make_pbr_material(
        "plank_timber", "timber", tint=(0.80, 0.54, 0.30), rough=0.50, metal=0.0,
        scan_dir=scans, scan_prefix="plank_flooring_04", normal_strength=0.34, tex_mix=0.78,
    )
    # 7. Dark architectural bronze glazing mullions, transoms, PV edging & door frames
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.048, 0.052, 0.058), rough=0.26, metal=0.92,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.42,
    )
    # 8. Brushed satin stainless steel (balustrade shoes/rails, elevator surround, stair stringers, handles)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.76, 0.78, 0.80), rough=0.22, metal=0.95,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.32,
    )
    # 9. Dressed warm sandstone ashlar for 1F flank piers & `-Y` travertine arrival steps
    mats["stone"] = hst.make_pbr_material(
        "ashlar_stone", "stone", tint=(0.94, 0.87, 0.75), rough=0.72, metal=0.0,
        scan_dir=scans, scan_prefix="sandstone_blocks_08", normal_strength=0.46, tex_mix=0.80,
    )
    # 10. Buried hillside retaining masonry plinth (`foundation_plinth`, Z = -1.80..0.0 m)
    mats["dark_stone"] = hst.make_pbr_material(
        "foundation_masonry", "stone", tint=(0.56, 0.52, 0.46), rough=0.84, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.52, tex_mix=0.84,
    )
    # 11. Smooth pale architectural cast stone for kitchenette counters & planter troughs
    mats["counter"] = hst.make_pbr_material(
        "cast_stone", "stone", tint=(0.89, 0.86, 0.81), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.18, tex_mix=0.36,
    )
    # 12. Warm coursed stone tile accent for lobby core base & exterior entry apron
    mats["stone_tile"] = hst.make_pbr_material(
        "stone_tile", "stone", tint=(0.86, 0.81, 0.72), rough=0.64, metal=0.0,
        scan_dir=scans, scan_prefix="stone_tile_wall", normal_strength=0.36, tex_mix=0.72,
    )
    # 13. Warm cream-ivory linen sheer curtains
    mats["linen"] = hst.make_pbr_material(
        "linen", "linen", tint=(0.95, 0.90, 0.82), rough=0.88, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.32, tex_mix=0.48,
    )
    # 14. Clear planar architectural glazing (`arch_glass`, role=28) with crisp sky-cyan tint
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.64, 0.84, 0.92), rough=0.05, metal=0.0,
        alpha=0.25, ior=1.52,
    )
    # 15. Monocrystalline deep sapphire-blue solar PV cells (`solar`, role=3)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.032, 0.145, 0.44), rough=0.16, metal=0.40,
    )
    # 16. Warm golden-amber architectural LED coves, sconces & ring chandeliers (`light`, role=6)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.82, 0.46), rough=0.20, metal=0.0,
        emission=(1.0, 0.64, 0.24), emission_strength=13.5,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: SOLE `ceramic` User — Smooth Convex Watertight Top PV Dome Shell
# ---------------------------------------------------------------------------
def build_pv_dome_shell(mats):
    """Build `Ribbon_Helix_Dome_Shell` (SOLE `ceramic` material user for clean 5-LOD PV isolation!).

    Built as a dedicated smooth convex closed elliptical dome solid (`R = 0 .. R_DOME_OUT`),
    so `cook.py`'s LOD 4 decimation (6%) keeps 100% of its triangle budget on the dome itself,
    guaranteeing negative `sampled_skirt_z_mm` (`exposed_skirt == False`) and >= 13 mm clearance!
    """
    bm = bmesh.new()
    segs = 48
    n_rings = 12

    # Pole-free inner quad-cap so (0, 0) lies strictly inside a clean triangle (zero 64-valence pinch
    # and zero BVH ray-slip on vertical axis!). Inner ring starts at r_cap = 0.36 m.
    def add_dome_cap(ring_verts, flip_down: bool):
        # Connect ring (segs verts) to a clean 4-vertex central square around (0, 0)
        sq = []
        r_sq = 0.16
        for ang_sq in (45.0, 135.0, 225.0, 315.0):
            p_xy = ept(ang_sq, r_sq) + Vector((0.03, 0.02, 0.0))
            zt = dome_z_at(p_xy.x, p_xy.y)
            u = r_sq / R_DOME_OUT
            zb = min(zt - 0.22, 26.860 - 2.38 * (u ** 1.55))
            sq.append(bm.verts.new(Vector((p_xy.x, p_xy.y, zb if flip_down else zt))))
        # Central quad strictly covering (0, 0) with diagonal NOT passing through (0, 0) via slight shift
        # Split into 2 triangles whose shared edge passes cleanly off (0, 0): shift v0 slightly
        if not flip_down:
            bm.faces.new((sq[0], sq[1], sq[2], sq[3]))
        else:
            bm.faces.new((sq[3], sq[2], sq[1], sq[0]))
        # Stitch 4 quadrants (12 outer verts per quadrant) cleanly to the 4 inner square corners
        q_step = segs // 4
        for qi in range(4):
            c0 = sq[qi]
            c1 = sq[(qi + 1) % 4]
            k_start = (qi * q_step + q_step // 2) % segs
            for j in range(q_step):
                k0 = (k_start + j) % segs
                k1 = (k_start + j + 1) % segs
                v_in = c0 if j < q_step // 2 else c1
                if not flip_down:
                    bm.faces.new((v_in, ring_verts[k0], ring_verts[k1]))
                else:
                    bm.faces.new((v_in, ring_verts[k1], ring_verts[k0]))
                if j == q_step // 2 - 1:
                    if not flip_down:
                        bm.faces.new((c0, ring_verts[k1], c1))
                    else:
                        bm.faces.new((c0, c1, ring_verts[k1]))

    prev_top = None
    prev_bot = None
    for ri in range(1, n_rings + 1):
        frac = ri / float(n_rings)
        rr = 0.42 + (R_DOME_OUT - 0.42) * (0.18 * math.sin(frac * math.pi * 0.5) + 0.82 * frac)
        ring_top = []
        ring_bot = []
        for k in range(segs):
            ang = 360.0 * k / segs
            p_xy = ept(ang, rr)
            zt = dome_z_at(p_xy.x, p_xy.y)
            u = rr / R_DOME_OUT
            zb = min(zt - 0.22, 26.860 - 2.38 * (u ** 1.55))
            ring_top.append(bm.verts.new(Vector((p_xy.x, p_xy.y, zt))))
            ring_bot.append(bm.verts.new(Vector((p_xy.x, p_xy.y, zb))))
        if ri == 1:
            add_dome_cap(ring_top, flip_down=False)
            add_dome_cap(ring_bot, flip_down=True)
        else:
            for k in range(segs):
                kn = (k + 1) % segs
                bm.faces.new((prev_top[k], ring_top[k], ring_top[kn], prev_top[kn]))
                bm.faces.new((prev_bot[k], prev_bot[kn], ring_bot[kn], ring_bot[k]))
        prev_top, prev_bot = ring_top, ring_bot

    # Close outer dome skirt rim cleanly (watertight manifold solid!)
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((prev_top[k], prev_top[kn], prev_bot[kn], prev_bot[k]))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    enforce_outward_closed_components(bm)

    shell_obj = hst.link_mesh(
        "Ribbon_Helix_Dome_Shell", bm, mats["shell_dome"],
        smooth=True, sharp_deg=44.0, uv_scale=0.30,
    )

    # Class-A smooth tangent normal fitting on convex dome shell
    mesh = shell_obj.data
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype="i4")
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype="i4")
    p = np.array([v.co[:] for v in mesh.vertices])
    base_n = np.array([v.normal[:] for v in mesh.vertices])
    repaired = shell_finish.fair_isolated_tips(p, base_n, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1e-6))
    mesh.vertices.foreach_set("co", repaired.astype("f4").ravel())
    mesh.update()
    cur_n = np.array([v.normal[:] for v in mesh.vertices])
    fitted_n = shell_finish.fit_normals(repaired, cur_n, edges, faces)
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    finish_report = dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(cur_n - fitted_n, axis=1) > 1e-4).sum()),
        max_normal_change_deg=float(np.degrees(np.arccos(
            np.clip((cur_n * fitted_n).sum(axis=1), -1.0, 1.0)
        )).max()),
    )
    print(f"Class-A Ribbon_Helix_Dome_Shell: {len(mesh.loop_triangles)} tris, finish={finish_report}", flush=True)
    return shell_obj, finish_report


# ---------------------------------------------------------------------------
# Stage 2: Coupled Curved Blue Solar PV Dome (`roof_laminate.py`) + 5-LOD Preflight
# ---------------------------------------------------------------------------
def build_pv_crown(shell_obj, mats):
    import check_batch_lods

    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    # Sample smooth convex crown dome inside R <= 8.55 m (bold proud gleaming blue PV dome visible
    # from street level, while leaving 0.90 m solid convex dome rim for deep negative LOD4 skirt!)
    pts = []
    step = 0.095
    z_band = (DOME_BASE_Z - 0.10, DOME_APEX_Z + 0.35)
    r_pv_max = 8.55
    for x in np.arange(-8.7, 8.7 + 1e-4, step):
        for y in np.arange(-8.2, 8.2 + 1e-4, step):
            if math.hypot(x / (r_pv_max * EX), y / (r_pv_max * EY)) > 1.0:
                continue
            p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), z_band[1] + 5.0)), -Z_AXIS, 12.0)
            if p is not None and z_band[0] < p.z < z_band[1] and n.z > 0.68:
                pts.append([p.x, p.y, p.z])
    points = np.asarray(pts, dtype=float)
    print(f"  PV [pv_dome]: {len(points)} sampled crown dome points", flush=True)

    field = roof_laminate.fit(points, tree, z_band, inset=0.18, segments=64, rings=10)
    field["name"] = "pv_dome"
    panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
    field["contact"] = report
    print(f"  ROOF pv_dome LOD0: {report}", flush=True)

    # Full `check_batch_lods.check_field` audit on LOD0 + simulated cook.py LOD1..4!
    preflight_lods = []
    roof_tris_lod0 = xyz[faces].astype("f8")
    r0 = check_batch_lods.check_field(
        panel[glass].astype("f8"), panel[rim].astype("f8"), roof_tris_lod0, field
    )
    print(
        f"  PV check_field LOD0: passed={r0['passed']}, clr={r0['min_roof_clearance_z_mm']}mm, "
        f"skirt={r0['sampled_skirt_z_mm']}mm, exposed={r0['exposed_skirt']}, "
        f"unmatched={r0['unmatched_edges']}, cuts=({r0['frame_crossings']},{r0['roof_crossings']})",
        flush=True,
    )
    if not r0["passed"] or r0["exposed_skirt"] or (r0["min_roof_clearance_z_mm"] or 0.0) < 13.0:
        raise ValueError(f"PV dome LOD0 failed check_field: {r0}")
    preflight_lods.append({
        "field": "pv_dome",
        "lod": 0,
        "clearance_m": float(r0["min_roof_clearance_z_mm"]) / 1000.0,
        "sampled_skirt_z_mm": r0["sampled_skirt_z_mm"],
        "exposed_skirt": r0["exposed_skirt"],
        "passed": r0["passed"],
    })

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
        d_xyz = np.asarray([v.co[:] for v in dup.data.vertices])
        d_faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles])
        raw_lod = d_xyz[d_faces].reshape(-1, 3)
        lod_tree = roof_laminate.roof_surface(raw_lod)
        lod_roof = surface_contacts.upward_triangles(raw_lod)
        p_l, g_l, r_l, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
        cf = check_batch_lods.check_field(
            p_l[g_l].astype("f8"), p_l[r_l].astype("f8"), d_xyz[d_faces].astype("f8"), field
        )
        print(
            f"  PV check_field LOD{level}: passed={cf['passed']}, clr={cf['min_roof_clearance_z_mm']}mm, "
            f"skirt={cf['sampled_skirt_z_mm']}mm, exposed={cf['exposed_skirt']}, "
            f"unmatched={cf['unmatched_edges']}, cuts=({cf['frame_crossings']},{cf['roof_crossings']})",
            flush=True,
        )
        if not cf["passed"] or cf["exposed_skirt"] or (cf["min_roof_clearance_z_mm"] or 0.0) < 13.0:
            bpy.data.objects.remove(dup, do_unlink=True)
            raise ValueError(f"PV dome LOD{level} failed check_field: {cf}")
        if level == 4 and (cf["sampled_skirt_z_mm"] is None or cf["sampled_skirt_z_mm"] >= 0.0):
            bpy.data.objects.remove(dup, do_unlink=True)
            raise ValueError(f"PV dome LOD4 skirt not strictly negative: {cf['sampled_skirt_z_mm']} mm")
        preflight_lods.append({
            "field": "pv_dome",
            "lod": level,
            "clearance_m": float(cf["min_roof_clearance_z_mm"]) / 1000.0,
            "sampled_skirt_z_mm": cf["sampled_skirt_z_mm"],
            "exposed_skirt": cf["exposed_skirt"],
            "passed": cf["passed"],
        })
        bpy.data.objects.remove(dup, do_unlink=True)

    parts = [bmesh.new(), bmesh.new()]
    u = np.asarray(field["u"])
    axes = np.column_stack((u, [-u[1], u[0]]))
    uv = ((panel[:, :2] - field["origin"]) @ axes) / (8 * 0.166)
    for mesh_bm, triangles in zip(parts, (glass, rim)):
        layer = mesh_bm.loops.layers.uv.get("UVMap") or mesh_bm.loops.layers.uv.new("UVMap")
        verts = {k: mesh_bm.verts.new(panel[k]) for k in np.unique(triangles)}
        for tri in triangles:
            face = mesh_bm.faces.new(tuple(verts[k] for k in tri))
            for loop, k in zip(face.loops, tri):
                loop[layer].uv = uv[k]

    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects crown dome")
    laminate = dict(
        support=shell_obj.name,
        cells=cells.name,
        edging=edging.name,
        fields=[field],
        preflight_lods=preflight_lods,
    )
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: Continuous Helical Ivory Ribbon, Crown Halo, LED Coves & Helical Balustrades
# ---------------------------------------------------------------------------
def build_helical_ribbon_and_balustrades(mats):
    bm_ribbon = bmesh.new()
    bm_led = bmesh.new()
    bm_rail_glass = bmesh.new()
    bm_rail_steel = bmesh.new()
    bm_soffit_wood = bmesh.new()

    # 1. Continuous 8.2-turn upward-sweeping satin-ivory helical ribbon (`HELIX_ANG_START -> HELIX_ANG_END`)
    #    ~40 stations/turn -> 332 crisp stations!
    n_st = 332
    angs = np.linspace(HELIX_ANG_START, HELIX_ANG_END, n_st)
    rib_secs = []
    led_secs = []
    for i, a in enumerate(angs):
        ang = float(a)
        zt, r_in, r_out, th = helix_eval(ang)
        zb = zt - th
        zm = 0.5 * (zt + zb)
        # 10-point bold sculptural aerodynamic bullnose cross-section:
        # thick muscular outer ivory fascia (~0.68 m) tapering gracefully inward to 0.38 m at glazing drum!
        zb_in = zt - min(th, 0.38)
        prof = [
            (r_in,         zt),
            (r_out - 0.16, zt),
            (r_out - 0.04, zt - th * 0.12),
            (r_out + 0.00, zm + th * 0.14),
            (r_out + 0.00, zm - th * 0.14),
            (r_out - 0.06, zb + th * 0.12),
            (r_out - 0.18, zb),
            (r_out - 0.42, zb + 0.040),
            (r_in,         zb_in),
            (r_in,         0.5 * (zt + zb_in)),
        ]
        rib_secs.append([ept(ang, r, z) for r, z in prof])

        # Continuous glowing golden LED cove strip nestled cleanly under the outer ribbon bevel!
        if 2 <= i <= n_st - 3:
            r_l0 = r_out - 0.34
            r_l1 = r_out - 0.18
            z_l0 = zb - 0.014
            z_l1 = zb + 0.022
            led_secs.append([
                ept(ang, r_l0, z_l0),
                ept(ang, r_l1, z_l0),
                ept(ang, r_l1, z_l1),
                ept(ang, r_l0, z_l1),
            ])
    sj.sweep(bm_ribbon, rib_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_led, led_secs, loop=False, closed=True, cap=True)

    # 2. Iconic Cantilevered 9F Elliptical White Crown Halo Cowl + Radial Cedar Soffit Ribs + LED Ring!
    #    Cradles `Ribbon_Helix_Dome_Shell` cleanly around all 360 deg (matching ribbon_helix-clean.png!).
    segs_c = 64
    cowl_secs = []
    cowl_led_secs = []
    for k in range(segs_c):
        ang = 360.0 * k / segs_c
        r_mid_dom = R_DOME_OUT - 0.65
        z_mid_dom = dome_z_at(ept(ang, r_mid_dom).x, ept(ang, r_mid_dom).y)
        r_rim_dom = R_DOME_OUT - 0.08
        z_rim_dom = dome_z_at(ept(ang, r_rim_dom).x, ept(ang, r_rim_dom).y)
        r_out = R_CROWN_OUT
        zt = CROWN_HALO_TOP_Z
        zb = CROWN_HALO_BOT_Z
        zm = 0.5 * (zt + zb)
        cowl_secs.append([
            ept(ang, R_GLASS_LEVELS[8] + 0.02, SOFFITS_Z[8] - 0.02),
            ept(ang, r_mid_dom, z_mid_dom - 0.08),
            ept(ang, r_rim_dom, z_rim_dom - 0.02),
            ept(ang, r_out - 0.18, zt),
            ept(ang, r_out,        zm + 0.08),
            ept(ang, r_out - 0.02, zm - 0.10),
            ept(ang, r_out - 0.24, zb),
            ept(ang, r_out - 0.56, zb + 0.04),
            ept(ang, R_GLASS_LEVELS[8] + 0.04, SOFFITS_Z[8] - 0.09),
        ])
        # Continuous warm golden LED cove halo glowing around the entire crown overhang underside!
        cowl_led_secs.append([
            ept(ang, r_out - 0.50, zb - 0.006),
            ept(ang, r_out - 0.32, zb - 0.006),
            ept(ang, r_out - 0.32, zb + 0.042),
            ept(ang, r_out - 0.50, zb + 0.042),
        ])
    sj.sweep(bm_ribbon, cowl_secs, loop=True, closed=True)
    sj.sweep(bm_led, cowl_led_secs, loop=True, closed=True)

    # Warm ribbed honey-cedar underside soffit + continuous timber backing sheet under the 9F crown overhang!
    n_c_ribs = 56
    c_sof_in, c_sof_out = [], []
    for k in range(n_c_ribs):
        ang = 360.0 * k / n_c_ribs
        p_in = ept(ang, R_GLASS_LEVELS[8] + 0.04, SOFFITS_Z[8] - 0.08)
        p_out = ept(ang, R_CROWN_OUT - 0.58, CROWN_HALO_BOT_Z + 0.02)
        hst.add_beam(bm_soffit_wood, p_in, p_out, 0.045, 0.048)
        c_sof_in.append(bm_soffit_wood.verts.new(ept(ang, R_GLASS_LEVELS[8] + 0.02, SOFFITS_Z[8] - 0.055)))
        c_sof_out.append(bm_soffit_wood.verts.new(ept(ang, R_CROWN_OUT - 0.54, CROWN_HALO_BOT_Z + 0.045)))
    for k in range(n_c_ribs):
        kn = (k + 1) % n_c_ribs
        f_cs = bm_soffit_wood.faces.new((c_sof_in[k], c_sof_in[kn], c_sof_out[kn], c_sof_out[k]))
        f_cs.normal_update()
        if f_cs.normal.z > 0:
            f_cs.normal_flip()

    # Curved warm cedar soffit ribs lining the underside of the dramatic `-X` ground launch arch!
    for ang_r in np.linspace(-183.0, -132.0, 14):
        zt, r_in, r_out, th = helix_eval(float(ang_r))
        zb = zt - th
        p_a = ept(float(ang_r), r_in + 0.06, zb + 0.05)
        p_b = ept(float(ang_r), r_out - 0.36, zb + 0.02)
        hst.add_beam(bm_soffit_wood, p_a, p_b, 0.045, 0.050)

    # 3. Continuous Panoramic Helical Glass Balustrades (`0.000 mm` warp planar quads!) + Brushed Steel Hardware
    #    Spans from `WALK_HELIX_ANG0` (-132 deg on 2F) all the way up to `ang = 2640 deg` (9F top)!
    n_rail = 280
    r_angs = np.linspace(WALK_HELIX_ANG0, 2640.0, n_rail)
    shoe_secs = []
    cap_secs = []
    hand_prof = [(0.026 * math.cos(i * math.tau / 6), 0.022 * math.sin(i * math.tau / 6)) for i in range(6)]
    rail_pts = []
    for a in r_angs:
        ang = float(a)
        zt, _, r_out, _ = helix_eval(ang)
        r_rail = r_out - 0.14
        p = ept(ang, r_rail, zt)
        n = enrm(ang)
        rail_pts.append((p, n))
        shoe_secs.append([
            p - n * 0.028 - Z_AXIS * 0.006,
            p + n * 0.028 - Z_AXIS * 0.006,
            p + n * 0.028 + Z_AXIS * 0.058,
            p - n * 0.028 + Z_AXIS * 0.058,
        ])
        cap_secs.append([p + n * dx + Z_AXIS * (BAL_RAIL_H + dz) for dx, dz in hand_prof])
    sj.sweep(bm_rail_steel, shoe_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_rail_steel, cap_secs, loop=False, closed=True, cap=True)

    # Strict 0.000 mm warp vertical glass balustrade quads (parallel vertical side edges!)
    for i in range(n_rail - 1):
        p0, _ = rail_pts[i]
        p1, _ = rail_pts[i + 1]
        bm_rail_glass.faces.new((
            bm_rail_glass.verts.new(p0 + Z_AXIS * 0.052),
            bm_rail_glass.verts.new(p1 + Z_AXIS * 0.052),
            bm_rail_glass.verts.new(p1 + Z_AXIS * (BAL_RAIL_H - 0.016)),
            bm_rail_glass.verts.new(p0 + Z_AXIS * (BAL_RAIL_H - 0.016)),
        ))

    # End-return glass safety barriers closing the walkable 2F west end (-132 deg) and 3F east end (+324 deg)
    # so the walker on the helical promenade can never walk off the walkable ramp zone!
    for end_ang in (WALK_HELIX_ANG0, WALK_HELIX_ANG1):
        zt, r_in, r_out, _ = helix_eval(end_ang)
        p_i = ept(end_ang, r_in - 0.02, zt)
        p_o = ept(end_ang, r_out - 0.14, zt)
        bm_rail_glass.faces.new((
            bm_rail_glass.verts.new(p_i + Z_AXIS * 0.04),
            bm_rail_glass.verts.new(p_o + Z_AXIS * 0.04),
            bm_rail_glass.verts.new(p_o + Z_AXIS * (BAL_RAIL_H - 0.016)),
            bm_rail_glass.verts.new(p_i + Z_AXIS * (BAL_RAIL_H - 0.016)),
        ))
        hst.add_beam(bm_rail_steel, p_i + Z_AXIS * BAL_RAIL_H, p_o + Z_AXIS * BAL_RAIL_H, 0.028, 0.024)
        hst.add_beam(bm_rail_steel, p_i + Z_AXIS * 0.025, p_o + Z_AXIS * 0.025, 0.028, 0.032)

    for bm in (bm_ribbon, bm_led, bm_rail_steel, bm_soffit_wood):
        enforce_outward_closed_components(bm)
    for f in bm_soffit_wood.faces:
        if any(len(e.link_faces) == 1 for e in f.edges) and abs(f.normal.z) > 0.7 and f.normal.z > 0:
            f.normal_flip()

    bm_rail_glass.normal_update()
    for f in bm_rail_glass.faces:
        c = f.calc_center_median()
        out_dir = Vector((c.x, c.y, 0.0))
        if out_dir.length > 1e-4 and f.normal.dot(out_dir) < 0:
            f.normal_flip()

    return [
        hst.link_mesh("Ribbon_Helix_Ribbon", bm_ribbon, mats["ivory_ribbon"], smooth=True, sharp_deg=42.0, uv_scale=0.30),
        hst.link_mesh("ribbon_helix_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("balcony_glass_rails", bm_rail_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("balcony_rail_hardware", bm_rail_steel, mats["steel"], smooth=True, sharp_deg=38.0, uv_scale=1.0),
        hst.link_mesh("crown_and_arch_soffit_ribs", bm_soffit_wood, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
    ]


# ---------------------------------------------------------------------------
# Stage 4: 9-Storey Planar Glazing, Fluted Cedar Piers, Stone Piers & 3 Exterior Interactive Doors
# ---------------------------------------------------------------------------
def build_exterior_millwork_and_doors(mats, out_dir: Path):
    bm_frame = bmesh.new()
    bm_shadow = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_oak_pil = bmesh.new()
    bm_steel = bmesh.new()
    bm_stone = bmesh.new()
    bm_sconce_led = bmesh.new()
    door_records = []

    def add_vertical_box(bm, p_xy: Vector, z0: float, z1: float, half_w: float, half_d: float, out_n: Vector):
        n = Vector((out_n.x, out_n.y, 0.0)).normalized()
        t = Z_AXIS.cross(n).normalized()
        ring = [Vector((p_xy.x, p_xy.y, z0)) + t * dt + n * dn for dt, dn in (
            (-half_w, -half_d), (half_w, -half_d), (half_w, half_d), (-half_w, half_d)
        )]
        sj.prism(bm, ring, Z_AXIS * (z1 - z0))

    def add_arc_beam(bm, ang0: float, ang1: float, r: float, z0: float, z1: float, half_d: float, segs: int = 8):
        angs = np.linspace(ang0, ang1, segs + 1)
        secs = []
        for a in angs:
            p = ept(float(a), r)
            n = enrm(float(a))
            secs.append([
                p - n * half_d + Z_AXIS * z0,
                p + n * half_d + Z_AXIS * z0,
                p + n * half_d + Z_AXIS * z1,
                p - n * half_d + Z_AXIS * z1,
            ])
        sj.sweep(bm, secs, loop=False, closed=True, cap=True)

    # 1. Ground Floor (1F) Dressed Warm Sandstone Masonry Flank Piers + Glowing Sconces (matching clean.png!)
    #    Left pier at -131..-115 deg; Right pier at -32..-16 deg flanking the wide lobby + dining glazing!
    r1 = R_GLASS_LEVELS[0]
    for a0, a1, a_sc, z_pier_top in (
        (-131.0, -115.0, -123.0, SOFFITS_Z[0] + 0.05),
        (-32.0, -16.0, -24.0, SOFFITS_Z[0] + 0.38),
    ):
        add_arc_beam(bm_stone, a0, a1, r1 + 0.34, -0.05, z_pier_top, 0.40, segs=6)
        p_sc = ept(a_sc, r1 + 0.76)
        n_sc = enrm(a_sc)
        add_vertical_box(bm_frame, p_sc + n_sc * 0.04, 1.92, 2.40, 0.060, 0.048, n_sc)
        add_vertical_box(bm_sconce_led, p_sc + n_sc * 0.085, 1.98, 2.34, 0.038, 0.028, n_sc)

    # 2. 6 Rhythmic Vertical Fluted Warm Honey-Cedar Structural Facade Piers (1F .. 9F)
    #    On 1F, pier at -122 deg is replaced by the dressed stone flank pier; the prominent right-of-center
    #    fluted cedar pier at -62 deg runs straight down into the 1F lobby just like ribbon_helix-clean.png!
    for lvl in range(9):
        r_g = R_GLASS_LEVELS[lvl]
        z_bot = FLOORS_Z[lvl] - 0.015
        z_top = SOFFITS_Z[lvl] + 0.030
        for p_deg in PIER_CENTERS_DEG:
            if lvl == 0 and abs(p_deg - (-122.0)) < 1.0:
                continue  # 1F left flank is the dressed stone masonry pier!
            a0 = p_deg - PIER_HALF_DEG
            a1 = p_deg + PIER_HALF_DEG
            # Recessed dark shadow backing strictly behind cedar ribs (exterior side)
            add_arc_beam(bm_shadow, a0 - 0.3, a1 + 0.3, r_g + 0.08, z_bot, z_top, 0.045, segs=3)
            # Warm honey-oak interior pilaster lining inside the apartments
            add_arc_beam(bm_oak_pil, a0 - 0.3, a1 + 0.3, r_g - 0.015, z_bot, z_top, 0.048, segs=3)
            # 6 crisp warm honey-cedar vertical fluted facade ribs (keeps tris lean across 9 floors!)
            for a_rib in np.linspace(a0 + 0.9, a1 - 0.9, 6):
                p_r = ept(float(a_rib), r_g + 0.21)
                add_vertical_box(bm_cedar, p_r, z_bot + 0.01, z_top - 0.01, 0.068, 0.072, enrm(float(a_rib)))
            for a_edge in (a0, a1):
                add_vertical_box(bm_frame, ept(a_edge, r_g + 0.04), z_bot, z_top, 0.028, 0.085, enrm(a_edge))

    # 3. 9-Storey Strictly Planar (`0.000 mm` warp) Glazing + Dark-Bronze Mullions + 3 Interactive Exterior Doors
    #    - 1F bay 0 center pane (`-92 deg`): Interactive Hinged `main_entry`!
    #    - 2F bay 0 center pane (`-92 deg`): Interactive Sliding `l2_balcony_slide`!
    #    - 3F bay 0 center pane (`-92 deg`): Interactive Sliding `l3_balcony_slide`!
    for lvl in range(9):
        r_g = R_GLASS_LEVELS[lvl]
        z_fl = FLOORS_Z[lvl]
        z_top = SOFFITS_Z[lvl]
        for bay_i, (a_start, a_end) in enumerate(GLASS_BAY_ARCS):
            # On 1F bay 1 (-55.5..-8.5), flank the right dressed stone pier (-32..-16 deg) cleanly on both sides!
            if lvl == 0 and bay_i == 1:
                sub_arcs = [(-55.5, -32.0), (-16.0, -8.5)]
            else:
                sub_arcs = [(a_start, a_end)]

            for sa0, sa1 in sub_arcs:
                add_arc_beam(bm_frame, sa0, sa1, r_g, z_top - 0.048, z_top + 0.024, 0.052, segs=5)
                n_panes = 3 if (sa1 - sa0) > 30.0 else (2 if (sa1 - sa0) > 14.0 else 1)
                # Center pane of front hero bay (bay_i==0) centered symmetrically at -90.0 deg!
                if bay_i == 0 and n_panes == 3:
                    angs_p = np.array([sa0, -97.5, -82.5, sa1], dtype=float)
                else:
                    angs_p = np.linspace(sa0, sa1, n_panes + 1)

                for k in range(1, n_panes):
                    add_vertical_box(bm_frame, ept(float(angs_p[k]), r_g), z_fl - 0.01, z_top + 0.01,
                                     0.026, 0.050, enrm(float(angs_p[k])))

                for k in range(n_panes):
                    a0, a1 = float(angs_p[k]), float(angs_p[k + 1])
                    p0 = ept(a0, r_g)
                    p1 = ept(a1, r_g)
                    chord = p1 - p0
                    u_bay = chord.normalized()
                    out_n = Vector((u_bay.y, -u_bay.x, 0.0)).normalized()
                    if out_n.dot(enrm(0.5 * (a0 + a1))) < 0:
                        out_n = -out_n

                    # Interactive Door #1: 1F Hinged Slatted-Cedar & Clear Vision Glass Main Lobby Entry
                    if lvl == 0 and bay_i == 0 and k == 1:
                        dw = 1.48
                        dh = 2.34
                        mid = 0.5 * (p0 + p1)
                        # Glazed fanlight transom above door up to 3.32 m tall lobby ceiling
                        add_arc_beam(bm_frame, a0, a1, r_g, z_fl + dh, z_fl + dh + 0.055, 0.055, segs=2)
                        bm_glass.faces.new((
                            bm_glass.verts.new(p0 + Z_AXIS * (z_fl + dh + 0.052)),
                            bm_glass.verts.new(p1 + Z_AXIS * (z_fl + dh + 0.052)),
                            bm_glass.verts.new(p1 + Z_AXIS * (z_top - 0.044)),
                            bm_glass.verts.new(p0 + Z_AXIS * (z_top - 0.044)),
                        ))
                        d_left = mid - u_bay * (dw * 0.5)
                        d_right = mid + u_bay * (dw * 0.5)
                        # Narrow fixed glazed sidelights between bay mullions and door jambs
                        for jp0, jp1 in ((p0, d_left), (d_right, p1)):
                            if (jp1 - jp0).length > 0.06:
                                bm_glass.faces.new((
                                    bm_glass.verts.new(jp0 + Z_AXIS * (z_fl + 0.025)),
                                    bm_glass.verts.new(jp1 + Z_AXIS * (z_fl + 0.025)),
                                    bm_glass.verts.new(jp1 + Z_AXIS * (z_fl + dh + 0.01)),
                                    bm_glass.verts.new(jp0 + Z_AXIS * (z_fl + dh + 0.01)),
                                ))
                        for jp in (d_left, d_right):
                            add_vertical_box(bm_frame, jp, z_fl - 0.01, z_fl + dh + 0.04, 0.032, 0.065, out_n)
                        # Flush satin stainless threshold plate
                        hst.add_beam(bm_steel, d_left + Z_AXIS * (FLOOR_1_Z + 0.006),
                                     d_right + Z_AXIS * (FLOOR_1_Z + 0.006), 0.14, 0.008)

                        bm_d_wood = bmesh.new()
                        bm_d_frame = bmesh.new()
                        bm_d_led = bmesh.new()
                        bm_d_steel = bmesh.new()
                        bm_d_glass = bmesh.new()

                        def dpt(lx, ld, lz):
                            return mid + u_bay * lx + out_n * ld + Z_AXIS * (z_fl + lz)

                        sj.prism(bm_d_wood, [
                            dpt(-dw * 0.485, 0.036, 0.010), dpt(0.04, 0.036, 0.010),
                            dpt(0.04, 0.036, dh - 0.014), dpt(-dw * 0.485, 0.036, dh - 0.014),
                        ], -out_n * 0.072)
                        sj.prism(bm_d_wood, [
                            dpt(dw * 0.485 - 0.11, 0.036, 0.010), dpt(dw * 0.485, 0.036, 0.010),
                            dpt(dw * 0.485, 0.036, dh - 0.014), dpt(dw * 0.485 - 0.11, 0.036, dh - 0.014),
                        ], -out_n * 0.072)
                        for rz0, rz1 in ((0.010, 0.22), (dh - 0.16, dh - 0.014)):
                            sj.prism(bm_d_wood, [
                                dpt(0.04, 0.036, rz0), dpt(dw * 0.485 - 0.11, 0.036, rz0),
                                dpt(dw * 0.485 - 0.11, 0.036, rz1), dpt(0.04, 0.036, rz1),
                            ], -out_n * 0.072)
                        bm_d_glass.faces.new((
                            bm_d_glass.verts.new(dpt(0.04, 0.0, 0.22)),
                            bm_d_glass.verts.new(dpt(dw * 0.485 - 0.11, 0.0, 0.22)),
                            bm_d_glass.verts.new(dpt(dw * 0.485 - 0.11, 0.0, dh - 0.16)),
                            bm_d_glass.verts.new(dpt(0.04, 0.0, dh - 0.16)),
                        ))
                        for sign_f, fd in ((1.0, 0.038), (-1.0, -0.038)):
                            for sx in np.linspace(-dw * 0.42, -0.06, 6):
                                hst.add_beam(bm_d_frame, dpt(sx, fd, 0.03), dpt(sx, fd, dh - 0.03), 0.004, 0.003, up=out_n)
                            hst.add_beam(bm_d_led, dpt(0.00, fd + sign_f * 0.008, 0.08),
                                         dpt(0.00, fd + sign_f * 0.008, dh - 0.08), 0.014, 0.004, up=out_n)
                            hx = -0.36
                            hz_c = DOOR_HANDLE_CENTER_Z
                            hst.add_beam(bm_d_steel, dpt(hx, fd + sign_f * 0.055, hz_c - 0.34),
                                         dpt(hx, fd + sign_f * 0.055, hz_c + 0.34), 0.015, 0.015, up=out_n)
                            for dz_h in (-0.25, 0.25):
                                hst.add_beam(bm_d_steel, dpt(hx, fd, hz_c + dz_h),
                                             dpt(hx, fd + sign_f * 0.055, hz_c + dz_h), 0.011, 0.011)

                        e_piv = Vector((d_right.x, d_right.y, z_fl))
                        e_u = -u_bay
                        e_yaw = math.atan2(e_u.y, e_u.x)
                        e_glb, e_sha = interactive_doors.export_door_glb(
                            out_dir, "main_entry",
                            [
                                ("wood", bm_d_wood, mats["cedar"], True, 35.0, 0.55),
                                ("frame", bm_d_frame, mats["frame"], False, 35.0, 1.0),
                                ("led", bm_d_led, mats["led"], False, 35.0, 1.0),
                                ("steel", bm_d_steel, mats["steel"], True, 35.0, 1.0),
                                ("glass", bm_d_glass, mats["glass"], False, 35.0, 0.5),
                            ],
                            pivot=e_piv, closed_yaw_rad=e_yaw, link_mesh_fn=hst.link_mesh,
                        )
                        door_records.append({
                            "id": "main_entry", "glb": str(e_glb), "glb_sha256": e_sha,
                            "kind": "hinged", "initial_open": False,
                            "pivot": [round(e_piv.x, 4), round(e_piv.y, 4), round(e_piv.z, 4)],
                            "closed_yaw_deg": round(math.degrees(e_yaw), 3),
                            "swing_deg": -94.0,
                            "slide": [0.0, 0.0, 0.0],
                            "barrier": [[round(d_left.x, 4), round(d_left.y, 4)],
                                        [round(d_right.x, 4), round(d_right.y, 4)]],
                            "z_range": [round(FLOOR_1_Z, 3), round(z_fl + dh, 3)],
                            "interact_radius": 2.6, "sky_vis": 0.78, "warm_lamp": 0.36, "ao": 0.88,
                        })
                        continue

                    # Interactive Doors #3 & #4: 2F & 3F Front Panoramic Sliding Glass Balcony Bays (-90 deg!)
                    if lvl in (1, 2) and bay_i == 0 and k == 1:
                        door_id = "l2_balcony_slide" if lvl == 1 else "l3_balcony_slide"
                        dh_sl = 2.30
                        add_arc_beam(bm_frame, a0, a1, r_g, z_fl + dh_sl, z_fl + dh_sl + 0.048, 0.052, segs=2)
                        bm_glass.faces.new((
                            bm_glass.verts.new(p0 + Z_AXIS * (z_fl + dh_sl + 0.045)),
                            bm_glass.verts.new(p1 + Z_AXIS * (z_fl + dh_sl + 0.045)),
                            bm_glass.verts.new(p1 + Z_AXIS * (z_top - 0.044)),
                            bm_glass.verts.new(p0 + Z_AXIS * (z_top - 0.044)),
                        ))
                        # Flush satin steel sliding tracks & threshold bridge to helical deck
                        for d_tr in (-0.055, 0.055):
                            hst.add_beam(bm_steel, p0 + out_n * d_tr + Z_AXIS * (z_fl + 0.002),
                                         p1 + out_n * d_tr + Z_AXIS * (z_fl + 0.002), 0.014, 0.004)
                        bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                            p0, p1, z_fl, z_fl + dh_sl, out_n,
                            track_offset=-0.055, handle_height=DOOR_HANDLE_CENTER_Z, handle_side=0.24,
                        )
                        s_piv = Vector((p0.x, p0.y, z_fl))
                        s_yaw = math.atan2(u_bay.y, u_bay.x)
                        s_slide = -(p1 - p0) * 0.94
                        s_glb, s_sha = interactive_doors.export_door_glb(
                            out_dir, door_id,
                            [
                                ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
                                ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
                                ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
                            ],
                            pivot=s_piv, closed_yaw_rad=s_yaw, link_mesh_fn=hst.link_mesh,
                        )
                        door_records.append({
                            "id": door_id, "glb": str(s_glb), "glb_sha256": s_sha,
                            "kind": "sliding", "initial_open": False,
                            "pivot": [round(s_piv.x, 4), round(s_piv.y, 4), round(s_piv.z, 4)],
                            "closed_yaw_deg": round(math.degrees(s_yaw), 3),
                            "swing_deg": 0.0,
                            "slide": [round(s_slide.x, 4), round(s_slide.y, 4), 0.0],
                            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
                            "z_range": [round(z_fl, 3), round(z_fl + dh_sl, 3)],
                            "interact_radius": 2.6, "sky_vis": 0.80, "warm_lamp": 0.32, "ao": 0.90,
                        })
                        continue

                    # Standard fixed sill + strictly planar clear architectural glass pane
                    add_arc_beam(bm_frame, a0, a1, r_g, z_fl - 0.015, z_fl + 0.034, 0.052, segs=2)
                    bm_glass.faces.new((
                        bm_glass.verts.new(p0 + Z_AXIS * (z_fl + 0.028)),
                        bm_glass.verts.new(p1 + Z_AXIS * (z_fl + 0.028)),
                        bm_glass.verts.new(p1 + Z_AXIS * (z_top - 0.044)),
                        bm_glass.verts.new(p0 + Z_AXIS * (z_top - 0.044)),
                    ))

    for bm in (bm_frame, bm_shadow, bm_cedar, bm_oak_pil, bm_steel, bm_stone, bm_sconce_led):
        enforce_outward_closed_components(bm)

    bm_glass.normal_update()
    for f in bm_glass.faces:
        c = f.calc_center_median()
        out_dir = Vector((c.x, c.y, 0.0))
        if out_dir.length > 1e-4 and f.normal.dot(out_dir) < 0:
            f.normal_flip()

    objs = [
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("facade_shadow_reveals", bm_shadow, mats["shadow_reveal"], smooth=False, uv_scale=0.50),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("cedar_facade_piers", bm_cedar, mats["cedar"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("interior_pier_oak_linings", bm_oak_pil, mats["oak"], smooth=True, sharp_deg=38.0, uv_scale=0.50),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("entry_stone_piers", bm_stone, mats["stone"], smooth=True, sharp_deg=38.0, uv_scale=0.45),
        hst.link_mesh("entry_sconce_leds", bm_sconce_led, mats["led"], smooth=False, uv_scale=1.0),
    ]
    return objs, door_records


# ---------------------------------------------------------------------------
# Stage 5: `-Y` Curved Travertine Arrival Plinth & Buried Hillside Masonry Retaining Skirt
# ---------------------------------------------------------------------------
def build_plinth_and_foundation(mats):
    bm_plinth = bmesh.new()
    bm_skirt = bmesh.new()
    bm_pled = bmesh.new()

    def make_apron_poly(r_outer: float, r_inner: float, ang0: float, ang1: float, segs: int = 16):
        pts = [ept(float(a), r_outer) for a in np.linspace(ang0, ang1, segs + 1)]
        pts += [ept(float(a), r_inner) for a in np.linspace(ang1, ang0, segs + 1)]
        return pts

    # Wide `-Y` curved travertine arrival cascade:
    # Step 0 (Z=0.155 m, R=9.82..10.65 -> Y=-9.17..-9.94, PRIMARY_ENTRY=[0,-9.55,0.155])
    # Step 1 (Z=0.200 m, rise 0.045 m < 0.055 m!), Apron (Z=0.242 m, rise 0.042 m!)
    sj.top_slab(bm_plinth, make_apron_poly(10.65, 9.80, -116.0, -64.0, 16), Z_STEP_0, -0.04, bevel=0.010)
    sj.top_slab(bm_plinth, make_apron_poly(9.84, 9.05, -116.0, -64.0, 16), Z_STEP_1, -0.04, bevel=0.010)
    sj.top_slab(bm_plinth, make_apron_poly(9.09, 7.80, -120.0, -60.0, 16), FLOOR_1_Z, -0.04, bevel=0.010)

    # Subtle recessed warm step nosing LED strip along Step 1 front edge
    for k in range(10):
        a0 = -108.0 + k * 3.6
        a1 = a0 + 3.6
        hst.add_beam(bm_pled, ept(a0, 9.86, Z_STEP_1 - 0.018), ept(a1, 9.86, Z_STEP_1 - 0.018), 0.010, 0.008)

    # Buried hillside masonry retaining foundation plinth (`foundation_plinth`, strictly Z = -1.80..0.0 m!)
    segs_s = 56
    sk_top, sk_bot = [], []
    for k in range(segs_s):
        ang = 360.0 * k / segs_s
        ang_n = ang - 360.0 if ang > 180.0 else ang
        in_front = (-118.0 <= ang_n <= -62.0)
        in_left_foot = (-190.0 <= ang_n <= -135.0) or (170.0 <= ang_n <= 180.0)
        r_s = 10.45 if in_front else (10.75 if in_left_foot else 8.45)
        z_t = 0.06 if in_front else 0.14
        sk_top.append(bm_skirt.verts.new(ept(ang, r_s, z_t)))
        sk_bot.append(bm_skirt.verts.new(ept(ang, r_s * 0.99, SKIRT_BOTTOM_Z)))
    for k in range(segs_s):
        kn = (k + 1) % segs_s
        bm_skirt.faces.new((sk_top[k], sk_top[kn], sk_bot[kn], sk_bot[k]))
    bm_skirt.faces.new(list(reversed(sk_bot)))

    for bm in (bm_plinth, bm_skirt, bm_pled):
        enforce_outward_closed_components(bm)

    return [
        hst.link_mesh("entry_steps_plinth", bm_plinth, mats["stone_tile"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("entry_step_led", bm_pled, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("foundation_plinth", bm_skirt, mats["dark_stone"], smooth=True, sharp_deg=45.0, uv_scale=0.40),
    ]


# ---------------------------------------------------------------------------
# Stage 6: 9-Storey Interiors, 2-Flight Curved Staircase, L2 Apt Door & 9-Floor Ring Chandeliers
# ---------------------------------------------------------------------------
def build_interiors_stairs_and_apt_door(mats, out_dir: Path, door_records: list):
    bm_f1 = bmesh.new()
    bm_f2 = bmesh.new()
    bm_f3 = bmesh.new()
    bm_upper_fl = bmesh.new()
    bm_wood_walls = bmesh.new()
    bm_ceil_oak = bmesh.new()
    bm_ceil_led = bmesh.new()
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    bm_counter = bmesh.new()
    bm_curt = bmesh.new()

    def add_disk_with_hole(bm_top, bm_bot, z_top: float, z_bot, r_out: float, hole_pts=None, segs: int = 44):
        outer_top = [ept(360.0 * k / segs, r_out, z_top) for k in range(segs)]
        if hole_pts:
            sj.floors(bm_top, outer_top, hole_pts)
        else:
            sj.floors(bm_top, outer_top)

        if bm_bot is not None and z_bot is not None:
            outer_bot = [ept(360.0 * k / segs, r_out, z_bot) for k in range(segs)]
            loops = [outer_bot]
            if hole_pts:
                loops.append([Vector((p.x, p.y, z_bot)) for p in hole_pts])
            bot_v = [bm_bot.verts.new(p) for path in loops for p in path]
            for tri in tessellate_polygon(loops):
                try:
                    f = bm_bot.faces.new([bot_v[i] for i in tri])
                    f.normal_update()
                    if f.normal.z > 0:
                        f.normal_flip()
                except ValueError:
                    pass

    def stair_well_hole(z_val: float, start_deg: float):
        angs = np.linspace(STAIR_END_DEG, start_deg, 28)
        pts = [CORE_C + polar(float(a)) * STAIR_R_WELL + Z_AXIS * z_val for a in angs]
        pts += [CORE_C + polar(float(a)) * (CORE_R + 0.02) + Z_AXIS * z_val for a in reversed(angs)]
        return list(reversed(pts))

    # 1. 1F Continuous Warm Oak Grand Lobby Floor (Z = 0.250 m)
    add_disk_with_hole(bm_f1, None, FLOOR_1_OAK, None, R_GLASS_LEVELS[0] + 0.05, segs=48)

    # 2. 2F & 3F Walkable Oak Apartment Floors with Stacked Open Curved Stairwell Cutout!
    #    2F cutout stops at 198 deg so Flight 2 (starting at 206 deg) stands on solid 2F oak floor!
    add_disk_with_hole(bm_f2, bm_ceil_oak, FLOOR_2_Z, SOFFITS_Z[0], R_GLASS_LEVELS[1] + 0.08,
                       hole_pts=stair_well_hole(FLOOR_2_Z, 198.0), segs=48)
    add_disk_with_hole(bm_f3, bm_ceil_oak, FLOOR_3_Z, SOFFITS_Z[1], R_GLASS_LEVELS[2] + 0.08,
                       hole_pts=stair_well_hole(FLOOR_3_Z, STAIR_START_DEG_2 + 2.0), segs=48)

    # 3. 4F .. 9F Warm Oak Display Floor Slabs & Ceiling Soffits (all 9 floors warm & alive!)
    for lvl in range(3, 9):
        add_disk_with_hole(bm_upper_fl, bm_ceil_oak, FLOORS_Z[lvl], SOFFITS_Z[lvl - 1],
                           R_GLASS_LEVELS[lvl] + 0.08, segs=36)

    # Subtle interior slab-edge trim bands bridging each tapered floor's overhang between R_GLASS[lvl] and R_GLASS[lvl-1]
    for lvl in range(1, 9):
        z_t = FLOORS_Z[lvl] - 0.004
        z_b = SOFFITS_Z[lvl - 1]
        r_big = R_GLASS_LEVELS[lvl - 1] + 0.08
        r_sml = R_GLASS_LEVELS[lvl] - 0.02
        segs_e = 36
        ring_t = [bm_ceil_oak.verts.new(ept(360.0 * k / segs_e, r_big, z_t)) for k in range(segs_e)]
        ring_b = [bm_ceil_oak.verts.new(ept(360.0 * k / segs_e, r_big, z_b)) for k in range(segs_e)]
        for k in range(segs_e):
            kn = (k + 1) % segs_e
            f = bm_ceil_oak.faces.new((ring_t[k], ring_b[k], ring_b[kn], ring_t[kn]))
            f.normal_update()
            if f.normal.dot(Vector((ring_t[k].co.x, ring_t[k].co.y, 0.0))) < 0:
                f.normal_flip()

    # 9F Vaulted Warm Oak Dome Ceiling Soffit (clear 2.665 m at window rim -> 3.52 m at dome center!)
    segs_9 = 40
    r9 = R_GLASS_LEVELS[8] + 0.06
    c9_apex = bm_ceil_oak.verts.new((0.0, 0.0, 26.820))
    prev9 = None
    for ri in range(1, 7):
        u = ri / 6.0
        rr = r9 * u
        zv = 26.820 - 0.860 * (u ** 1.75)
        ring9 = [bm_ceil_oak.verts.new(ept(360.0 * k / segs_9, rr, zv)) for k in range(segs_9)]
        if ri == 1:
            for k in range(segs_9):
                kn = (k + 1) % segs_9
                bm_ceil_oak.faces.new((c9_apex, ring9[kn], ring9[k]))
        else:
            for k in range(segs_9):
                kn = (k + 1) % segs_9
                bm_ceil_oak.faces.new((prev9[k], prev9[kn], ring9[kn], ring9[k]))
        prev9 = ring9

    # 4. Central Curved Warm-Oak Lift/Service Core Drum (1F .. 8F, leaving 9F a pure open domed penthouse!)
    segs_core = 24
    core_bot = [CORE_C + polar(360.0 * k / segs_core) * CORE_R + Z_AXIS * FLOOR_1_OAK for k in range(segs_core)]
    sj.prism(bm_wood_walls, core_bot, Z_AXIS * (SOFFITS_Z[7] - FLOOR_1_OAK))

    # Brushed satin steel double elevator doors + floor LED call bar on SE face of core (1F, 2F, 3F)
    for z_el in (FLOOR_1_OAK, FLOOR_2_Z, FLOOR_3_Z):
        d_el = polar(-45.0)
        t_el = Z_AXIS.cross(d_el).normalized()
        c_el = CORE_C + d_el * (CORE_R + 0.02)
        for sign_e in (-1.0, 1.0):
            hst.add_beam(bm_st_steel, c_el + t_el * (sign_e * 0.48) + Z_AXIS * z_el,
                         c_el + t_el * (sign_e * 0.48) + Z_AXIS * (z_el + 2.18), 0.032, 0.028)
            p_leaf = c_el + t_el * (sign_e * 0.23) + d_el * 0.008
            sj.prism(bm_st_steel, [
                p_leaf - t_el * 0.215 - d_el * 0.012 + Z_AXIS * (z_el + 0.005),
                p_leaf + t_el * 0.215 - d_el * 0.012 + Z_AXIS * (z_el + 0.005),
                p_leaf + t_el * 0.215 + d_el * 0.012 + Z_AXIS * (z_el + 0.005),
                p_leaf - t_el * 0.215 + d_el * 0.012 + Z_AXIS * (z_el + 0.005),
            ], Z_AXIS * 2.14)
        hst.add_beam(bm_st_steel, c_el - t_el * 0.51 + Z_AXIS * (z_el + 2.18),
                     c_el + t_el * 0.51 + Z_AXIS * (z_el + 2.18), 0.034, 0.030)
        hst.add_beam(bm_ceil_led, c_el - t_el * 0.14 + d_el * 0.028 + Z_AXIS * (z_el + 2.26),
                     c_el + t_el * 0.14 + d_el * 0.028 + Z_AXIS * (z_el + 2.26), 0.014, 0.010)

    def add_box(bm, x0, x1, y0, y1, z0, z1):
        res = bmesh.ops.create_cube(bm, size=1.0)
        M = (Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)))
             @ Matrix.Diagonal((abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1.0)))
        bmesh.ops.transform(bm, matrix=M, verts=res["verts"])

    # 5. 2F Vestibule Partition Wall (`Y = L2_WALL_Y = -0.75 m`) + Interactive Door #2 (`l2_apt_door`)
    #    Cleanly separates the 2F circular stair/lift vestibule (Y > -0.75) from the 2F show apartment (Y < -0.75)!
    z2_top = SOFFITS_Z[1]
    add_box(bm_wood_walls, -7.80, L2_DOOR_X0, L2_WALL_Y - 0.075, L2_WALL_Y + 0.075, FLOOR_2_Z, z2_top)
    add_box(bm_wood_walls, L2_DOOR_X1, 7.80, L2_WALL_Y - 0.075, L2_WALL_Y + 0.075, FLOOR_2_Z, z2_top)
    add_box(bm_wood_walls, L2_DOOR_X0, L2_DOOR_X1, L2_WALL_Y - 0.075, L2_WALL_Y + 0.075, FLOOR_2_Z + L2_DOOR_H, z2_top)
    for jx in (L2_DOOR_X0, L2_DOOR_X1):
        add_box(bm_st_steel, jx - 0.018, jx + 0.018, L2_WALL_Y - 0.085, L2_WALL_Y + 0.085, FLOOR_2_Z, FLOOR_2_Z + L2_DOOR_H)

    # Built-in 2F Kitchenette counter tucked cleanly against the apartment south face of the west partition!
    add_box(bm_wood_walls, -5.85, -3.15, L2_WALL_Y - 0.62, L2_WALL_Y - 0.08, FLOOR_2_Z, FLOOR_2_Z + 0.86)
    add_box(bm_counter, -5.88, -3.12, L2_WALL_Y - 0.65, L2_WALL_Y - 0.07, FLOOR_2_Z + 0.86, FLOOR_2_Z + 0.91)
    hst.add_beam(bm_ceil_led, (-5.75, L2_WALL_Y - 0.11, FLOOR_2_Z + 1.50),
                 (-3.25, L2_WALL_Y - 0.11, FLOOR_2_Z + 1.50), 0.012, 0.006)
    add_box(bm_wood_walls, -5.80, -3.20, L2_WALL_Y - 0.42, L2_WALL_Y - 0.08, FLOOR_2_Z + 1.52, FLOOR_2_Z + 2.34)

    # Export Interactive Hinged Door #2 (`l2_apt_door`)
    bm_ad_wood = bmesh.new()
    bm_ad_steel = bmesh.new()
    add_box(bm_ad_wood, L2_DOOR_X0 + 0.015, L2_DOOR_X1 - 0.015, L2_WALL_Y - 0.026, L2_WALL_Y + 0.026,
            FLOOR_2_Z + 0.010, FLOOR_2_Z + L2_DOOR_H - 0.012)
    hx_ad = L2_DOOR_X0 + 0.14
    for sign_y in (-1.0, 1.0):
        hst.add_beam(bm_ad_steel, (hx_ad, L2_WALL_Y + sign_y * 0.068, FLOOR_2_Z + DOOR_HANDLE_CENTER_Z - 0.24),
                     (hx_ad, L2_WALL_Y + sign_y * 0.068, FLOOR_2_Z + DOOR_HANDLE_CENTER_Z + 0.24), 0.013, 0.013)
        for dz_h in (-0.17, 0.17):
            hst.add_beam(bm_ad_steel, (hx_ad, L2_WALL_Y + sign_y * 0.024, FLOOR_2_Z + DOOR_HANDLE_CENTER_Z + dz_h),
                         (hx_ad, L2_WALL_Y + sign_y * 0.068, FLOOR_2_Z + DOOR_HANDLE_CENTER_Z + dz_h), 0.010, 0.010)
    ad_piv = Vector((L2_DOOR_X1, L2_WALL_Y, FLOOR_2_Z))
    ad_glb, ad_sha = interactive_doors.export_door_glb(
        out_dir, "l2_apt_door",
        [
            ("wood", bm_ad_wood, mats["oak"], True, 35.0, 0.55),
            ("steel", bm_ad_steel, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=ad_piv, closed_yaw_rad=math.pi, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        "id": "l2_apt_door", "glb": str(ad_glb), "glb_sha256": ad_sha,
        "kind": "hinged", "initial_open": False,
        "pivot": [round(ad_piv.x, 4), round(ad_piv.y, 4), round(ad_piv.z, 4)],
        "closed_yaw_deg": 180.0,
        "swing_deg": 95.0,
        "slide": [0.0, 0.0, 0.0],
        "barrier": [[round(L2_DOOR_X0, 4), round(L2_WALL_Y, 4)], [round(L2_DOOR_X1, 4), round(L2_WALL_Y, 4)]],
        "z_range": [round(FLOOR_2_Z, 3), round(FLOOR_2_Z + L2_DOOR_H, 3)],
        "interact_radius": 2.5, "sky_vis": 0.56, "warm_lamp": 0.68, "ao": 0.85,
    })

    # 3F Architectural Privacy Feature Wall & Built-in Wet Bar Counter (strictly clear of walk routes!)
    add_box(bm_wood_walls, -6.20, -3.20, -0.55, -0.40, FLOOR_3_Z, SOFFITS_Z[2])
    add_box(bm_wood_walls, -5.80, -3.50, -1.10, -0.55, FLOOR_3_Z, FLOOR_3_Z + 0.86)
    add_box(bm_counter, -5.84, -3.46, -1.13, -0.54, FLOOR_3_Z + 0.86, FLOOR_3_Z + 0.91)

    # 6. Warm Inhabited Interior Apartment Divider Fins on 4F .. 8F (rich lived-in architectural depth!)
    for lvl in range(3, 8):
        z0 = FLOORS_Z[lvl]
        z1 = SOFFITS_Z[lvl]
        r_g = R_GLASS_LEVELS[lvl]
        for d_ang in (-16.0, 90.0, 196.0):
            d = polar(d_ang)
            t = Z_AXIS.cross(d).normalized()
            p_a = CORE_C + d * (CORE_R + 0.02)
            p_b = CORE_C + d * 3.85
            if math.hypot(p_b.x, p_b.y) > r_g - 0.85:
                p_b = p_b.normalized() * (r_g - 0.85)
            ring = [p_a - t * 0.075, p_b - t * 0.075, p_b + t * 0.075, p_a + t * 0.075]
            sj.prism(bm_wood_walls, [Vector((p.x, p.y, z0)) for p in ring], Z_AXIS * (z1 - z0))

    # 7. Iconic Glowing Circular Ceiling Ring Chandeliers on ALL 9 Storeys!
    #    Matches `ribbon_helix-clean.png`: warm luminous golden rings visible in EVERY central & right glass bay!
    def add_ceiling_led_ring(cx: float, cy: float, z_ceil: float, radius: float, band_w: float = 0.12, segs: int = 32):
        ri = [bm_ceil_led.verts.new((cx + (radius - band_w * 0.5) * math.cos(math.tau * k / segs),
                                     cy + (radius - band_w * 0.5) * math.sin(math.tau * k / segs), z_ceil - 0.022))
              for k in range(segs)]
        ro = [bm_ceil_led.verts.new((cx + (radius + band_w * 0.5) * math.cos(math.tau * k / segs),
                                     cy + (radius + band_w * 0.5) * math.sin(math.tau * k / segs), z_ceil - 0.022))
              for k in range(segs)]
        for k in range(segs):
            kn = (k + 1) % segs
            f = bm_ceil_led.faces.new((ri[k], ri[kn], ro[kn], ro[k]))
            f.normal_update()
            if f.normal.z > 0:
                f.normal_flip()

    for lvl in range(9):
        zc = SOFFITS_Z[lvl] if lvl < 8 else 26.220
        sc_r = max(0.82, 1.0 - 0.022 * lvl)
        # Hero front-center circular ring chandelier (unmistakably visible in central bay of every floor!)
        add_ceiling_led_ring(0.0, -3.65 * sc_r, zc, radius=1.75 * sc_r, band_w=0.13, segs=32)
        # Companion front-right circular ring chandelier (visible in right dining bay of every floor in clean.png!)
        add_ceiling_led_ring(+4.15 * sc_r, -2.15 * sc_r, zc, radius=1.08 * sc_r, band_w=0.11, segs=24)
        # Companion front-left & rear rings so 360-deg twilight views glow like a warm helical jewel!
        add_ceiling_led_ring(-4.15 * sc_r, -2.15 * sc_r, zc, radius=1.02 * sc_r, band_w=0.11, segs=24)
        if lvl >= 3:
            add_ceiling_led_ring(0.0, +4.20 * sc_r, zc, radius=1.18 * sc_r, band_w=0.11, segs=24)
    # Extra crowning central halo ring under the 9F vaulted dome apex!
    add_ceiling_led_ring(0.0, 0.0, 26.680, radius=1.85, band_w=0.14, segs=36)

    # 8. Sculptural Stacked 2-Flight Curved Oak/Steel/Glass Staircase (1F -> 2F -> 3F, rises <= 0.159 m!)
    r_stringer = 0.5 * (STAIR_R_IN + STAIR_R_OUT)
    hand_sec = [(0.028 * math.cos(i * math.tau / 6), 0.024 * math.sin(i * math.tau / 6)) for i in range(6)]
    shoe_sec = [(-0.018, -0.024), (0.018, -0.024), (0.018, 0.024), (-0.018, 0.024)]
    stringer_sec = [(-0.055, -0.055), (0.055, -0.055), (0.055, 0.055), (-0.055, 0.055)]

    def build_stair_flight(z_bot: float, z_top: float, n_risers: int, start_deg: float):
        def tread_at(idx: float):
            t = idx / n_risers
            a = start_deg + (STAIR_END_DEG - start_deg) * t
            z = z_bot + (z_top - z_bot) * t
            return a, z

        for j in range(n_risers):
            a0, _ = tread_at(j)
            a1, zt = tread_at(j + 1)
            fp = [CORE_C + polar(float(t)) * STAIR_R_OUT for t in np.linspace(a1 - 0.5, a0 + 0.5, 4)]
            fp.extend((CORE_C + polar(a0 + 0.5) * STAIR_R_IN, CORE_C + polar(a1 - 0.5) * STAIR_R_IN))
            sj.top_slab(bm_st_oak, fp, zt, zt - 0.048, 0.006)
            ctr = CORE_C + polar(0.5 * (a0 + a1)) * r_stringer
            sj.prism(bm_st_steel, [ctr + polar(t) * 0.040 + Z_AXIS * (zt - 0.135) for t in range(0, 360, 60)],
                     Z_AXIS * 0.090)

        def helix_rail(bm_t, r_h: float, z_off: float, sec):
            sj.sweep(bm_t, [[CORE_C + polar(a) * (r_h + dx) + Z_AXIS * (h + z_off + dz) for dx, dz in sec]
                            for a, h in (tread_at(k * 0.5) for k in range(2 * n_risers + 1))])

        helix_rail(bm_st_steel, r_stringer, -0.068, stringer_sec)
        helix_rail(bm_st_oak, STAIR_R_OUT, STAIR_HANDRAIL_H, hand_sec)
        helix_rail(bm_st_oak, STAIR_R_IN + 0.02, STAIR_HANDRAIL_H, hand_sec)
        helix_rail(bm_st_steel, STAIR_R_OUT, 0.038, shoe_sec)

        # Strictly planar vertical glass balustrade quads along outer stair curve
        st_pts = [CORE_C + polar(a) * (STAIR_R_OUT + 0.004) + Z_AXIS * h
                  for a, h in (tread_at(k * 0.5) for k in range(2 * n_risers + 1))]
        for p0, p1 in zip(st_pts, st_pts[1:]):
            bm_st_glass.faces.new((
                bm_st_glass.verts.new(p0 + Z_AXIS * 0.015),
                bm_st_glass.verts.new(p1 + Z_AXIS * 0.015),
                bm_st_glass.verts.new(p1 + Z_AXIS * (STAIR_HANDRAIL_H - 0.014)),
                bm_st_glass.verts.new(p0 + Z_AXIS * (STAIR_HANDRAIL_H - 0.014)),
            ))

    build_stair_flight(FLOOR_1_OAK, FLOOR_2_Z, STAIR_RISERS_1, STAIR_START_DEG_1)
    build_stair_flight(FLOOR_2_Z, FLOOR_3_Z, STAIR_RISERS_2, STAIR_START_DEG_2)

    # 2F & 3F Open Stairwell Curved Glass Guardrails + Brushed Steel Fascia
    for z_fl, z_sof_below, end_g_deg, close_sw in (
        (FLOOR_2_Z, SOFFITS_Z[0], 198.0, False),
        (FLOOR_3_Z, SOFFITS_Z[1], STAIR_START_DEG_2 + 2.0, True),
    ):
        guard_angs = np.linspace(STAIR_END_DEG + 4.0, end_g_deg, 32)
        rim = [CORE_C + polar(float(a)) * (STAIR_R_WELL + 0.012) + Z_AXIS * z_fl for a in guard_angs]
        for p0, p1 in zip(rim, rim[1:]):
            bm_st_glass.faces.new((
                bm_st_glass.verts.new(p0 + Z_AXIS * 0.015),
                bm_st_glass.verts.new(p1 + Z_AXIS * 0.015),
                bm_st_glass.verts.new(p1 + Z_AXIS * (STAIR_HANDRAIL_H - 0.014)),
                bm_st_glass.verts.new(p0 + Z_AXIS * (STAIR_HANDRAIL_H - 0.014)),
            ))
        for bm_t, h_off, shape in ((bm_st_oak, STAIR_HANDRAIL_H, hand_sec), (bm_st_steel, 0.022, shoe_sec)):
            sj.sweep(bm_t, [[p + polar(float(a)) * dx + Z_AXIS * (h_off + dz) for dx, dz in shape]
                            for p, a in zip(rim, guard_angs)])
        sj.sweep(bm_st_steel, [[CORE_C + polar(float(a)) * r + Z_AXIS * h for r, h in (
            (STAIR_R_WELL - 0.025, z_fl - 0.004), (STAIR_R_WELL + 0.038, z_fl - 0.004),
            (STAIR_R_WELL + 0.038, z_sof_below), (STAIR_R_WELL - 0.025, z_sof_below),
        )] for a in guard_angs], loop=False, closed=True, cap=True)
        if close_sw:
            d_sw = polar(end_g_deg)
            p_sw0 = CORE_C + d_sw * CORE_R + Z_AXIS * z_fl
            p_sw1 = CORE_C + d_sw * (STAIR_R_WELL + 0.012) + Z_AXIS * z_fl
            bm_st_glass.faces.new((
                bm_st_glass.verts.new(p_sw0 + Z_AXIS * 0.015),
                bm_st_glass.verts.new(p_sw1 + Z_AXIS * 0.015),
                bm_st_glass.verts.new(p_sw1 + Z_AXIS * (STAIR_HANDRAIL_H - 0.014)),
                bm_st_glass.verts.new(p_sw0 + Z_AXIS * (STAIR_HANDRAIL_H - 0.014)),
            ))
            hst.add_beam(bm_st_oak, p_sw0 + Z_AXIS * STAIR_HANDRAIL_H, p_sw1 + Z_AXIS * STAIR_HANDRAIL_H, 0.028, 0.024)

    bm_st_glass.normal_update()
    for f in bm_st_glass.faces:
        c = f.calc_center_median()
        out_r = Vector((c.x - CORE_C.x, c.y - CORE_C.y, 0.0))
        if out_r.length > 1e-4 and f.normal.dot(out_r) < 0:
            f.normal_flip()

    # 9. Soft Wave-Fold Linen Sheer Curtains Framing 1F, 2F & 3F Front Panoramic Jambs (clear of doors!)
    for lvl in (0, 1, 2):
        r_g = R_GLASS_LEVELS[lvl]
        z_fl, z_top = FLOORS_Z[lvl], SOFFITS_Z[lvl]
        for ang_c in (-112.5, -71.5):
            base_p = ept(ang_c, r_g - 0.24)
            out_n = enrm(ang_c)
            tang = Z_AXIS.cross(out_n).normalized()
            nu, nz = 10, 6
            cgrid = []
            for iz in range(nz):
                fz = iz / (nz - 1)
                zv = (z_fl + 0.02) + fz * (z_top - 0.06 - (z_fl + 0.02))
                row = []
                for iu in range(nu):
                    fu = iu / (nu - 1)
                    lx = (fu - 0.5) * 0.48
                    ln = 0.045 * math.sin(fu * math.tau * 3.0) * (0.65 + 0.35 * (1.0 - fz))
                    row.append(bm_curt.verts.new(Vector((base_p.x, base_p.y, zv)) + tang * lx + out_n * ln))
                cgrid.append(row)
            for iz in range(nz - 1):
                for iu in range(nu - 1):
                    bm_curt.faces.new((cgrid[iz][iu], cgrid[iz][iu + 1], cgrid[iz + 1][iu + 1], cgrid[iz + 1][iu]))

    for bm in (bm_wood_walls, bm_st_oak, bm_st_steel, bm_counter, bm_curt, bm_ceil_led):
        enforce_outward_closed_components(bm)
    for f in bm_ceil_led.faces:
        if any(len(e.link_faces) == 1 for e in f.edges) and abs(f.normal.z) > 0.9 and f.normal.z > 0:
            f.normal_flip()

    return [
        hst.link_mesh("interior_lobby_floor", bm_f1, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_l2_floor", bm_f2, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_l3_floor", bm_f3, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_upper_floors", bm_upper_fl, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_wood_walls", bm_wood_walls, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("ceiling_oak_soffits", bm_ceil_oak, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("ceiling_led_halos", bm_ceil_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("staircase_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("staircase_steel", bm_st_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("staircase_glass", bm_st_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("interior_stone_counters", bm_counter, mats["counter"], smooth=False, uv_scale=0.50),
        hst.link_mesh("interior_linen_curtains", bm_curt, mats["linen"], smooth=True, sharp_deg=65.0, uv_scale=1.20),
    ]


# ---------------------------------------------------------------------------
# Stage 7: Walkable Collision (`collision.json`), `walk_spec.json` & Cycles OPTIX UV1 Lightmap
# ---------------------------------------------------------------------------
def export_walkable_collision_and_spec(out_dir: Path):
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

    # Walkable interior floors & front travertine steps (1F, 2F, 3F)
    for name, zlim in (
        ("entry_steps_plinth", 1.5),
        ("interior_lobby_floor", 1.5),
        ("interior_l2_floor", 4.5),
        ("interior_l3_floor", 7.5),
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75, z_max_filter=zlim)

    def add_strip(rows):
        for (a, b), (c, d) in zip(rows, rows[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                walk_tris.append([[round(v, 3) for v in p] for p in tri])

    # Smooth continuous curved walk ramps for Flight 1 (1F -> 2F) & Flight 2 (2F -> 3F) + top landing fans!
    for z_bot, z_top, n_risers, start_deg in (
        (FLOOR_1_OAK, FLOOR_2_Z, STAIR_RISERS_1, STAIR_START_DEG_1),
        (FLOOR_2_Z, FLOOR_3_Z, STAIR_RISERS_2, STAIR_START_DEG_2),
    ):
        rows = []
        for k in range(2 * n_risers + 1):
            t = (k * 0.5) / n_risers
            a = start_deg + (STAIR_END_DEG - start_deg) * t
            z = z_bot + (z_top - z_bot) * t
            rows.append([CORE_C + polar(a) * r + Z_AXIS * z for r in (STAIR_R_IN + 0.02, STAIR_R_OUT + 0.02)])
        add_strip(rows)
        fan_rows = [[CORE_C + polar(float(a)) * r + Z_AXIS * z_top for r in (CORE_R + 0.04, STAIR_R_WELL + 0.08)]
                    for a in np.linspace(-25.0, STAIR_END_DEG + 2.0, 10)]
        add_strip(fan_rows)

    # Smooth continuous walkable helical ribbon promenade deck (`WALK_HELIX_ANG0` -> `WALK_HELIX_ANG1`:
    # connects 2F west overlook -> 2F sliding door -> 360-deg spiral promenade -> 3F sliding door -> 3F east overlook!)
    prom_rows = []
    for a in np.linspace(WALK_HELIX_ANG0, WALK_HELIX_ANG1, 96):
        ang = float(a)
        zt, r_in, r_out, _ = helix_eval(ang)
        prom_rows.append([ept(ang, r_in - 0.06, zt), ept(ang, r_out - 0.14, zt)])
    add_strip(prom_rows)

    # Flush sill bridge strips right across `l2_balcony_slide` (-90 deg) & `l3_balcony_slide` (+270 deg)
    for ang_d, z_fl, r_g in ((-90.0, FLOOR_2_Z, R_GLASS_LEVELS[1]), (270.0, FLOOR_3_Z, R_GLASS_LEVELS[2])):
        zt, _, _, _ = helix_eval(ang_d)
        bridge_rows = []
        for a in np.linspace(ang_d - 8.5, ang_d + 8.5, 6):
            bridge_rows.append([
                ept(float(a), r_g - 0.25, z_fl),
                ept(float(a), r_g + 0.35, zt),
            ])
        add_strip(bridge_rows)

    # Wall collision triangles strictly covering walkable levels 1F, 2F & 3F (Z <= 9.60 m!)
    # Excludes movable interactive door leaves (enforced dynamically by CITYDOR1 doors.bin!).
    for name in ("architectural_glass", "balcony_glass_rails", "staircase_glass",
                 "interior_wood_walls", "entry_stone_piers", "cedar_facade_piers"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_filter=9.60)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Build comprehensive `walk_spec.json` (OMIT `"instances"`, INCLUDE `"prepend_access": true`!)
    # Route traverses: Street -> `main_entry` -> 1F lobby -> Flight 1 stair -> 2F vestibule ->
    # `l2_apt_door` -> 2F show apt -> `l2_balcony_slide` -> FULL 360-deg exterior helical promenade
    # climbing smoothly from 2F to 3F -> `l3_balcony_slide` -> 3F showcase loft -> Flight 2 stair
    # back down to 2F vestibule!
    r_walk_st = 0.5 * (STAIR_R_IN + STAIR_R_OUT)
    pts = [
        [0.0, -9.55, Z_STEP_0],
        [0.0, -8.85, Z_STEP_1],
        [0.0, -8.15, FLOOR_1_Z],
        [0.0, -6.50, FLOOR_1_OAK],          # straight through opened `main_entry` door!
        [0.0, -3.20, FLOOR_1_OAK],          # center of grand 1F collective lobby
        [-1.35, -0.80, FLOOR_1_OAK],        # stroll toward SW stair foot
        [-2.05, 0.35, FLOOR_1_OAK],
    ]
    # Climb Flight 1 curved staircase (1F -> 2F)
    for k in range(33):
        t = k / 32.0
        a = STAIR_START_DEG_1 + (STAIR_END_DEG - STAIR_START_DEG_1) * t
        z = FLOOR_1_OAK + (FLOOR_2_Z - FLOOR_1_OAK) * t
        p = CORE_C + polar(a) * r_walk_st
        pts.append([round(p.x, 3), round(p.y, 3), round(z, 3)])

    # 2F vestibule landing -> straight through opened `l2_apt_door` (X = 3.21, Y = -0.75)!
    pts.extend([
        [2.95, 1.55, FLOOR_2_Z],
        [3.21, 0.15, FLOOR_2_Z],
        [3.21, -1.75, FLOOR_2_Z],           # inside 2F showcase apartment!
        [2.65, -3.50, FLOOR_2_Z],
        [1.10, -5.20, FLOOR_2_Z],
        [0.00, -6.20, FLOOR_2_Z],           # approach 2F front sliding balcony door
    ])
    # Step out through opened `l2_balcony_slide` (-90 deg) and ascend the ENTIRE 360-deg helical promenade (2F -> 3F)!
    for a_h in np.linspace(-90.0, 270.0, 31):
        ang = float(a_h)
        zt, r_in, r_out, _ = helix_eval(ang)
        r_mid = 0.5 * (r_in + r_out - 0.14)
        p_h = ept(ang, r_mid, zt)
        pts.append([round(p_h.x, 3), round(p_h.y, 3), round(zt, 3)])

    # Enter 3F showcase loft through opened `l3_balcony_slide` (+270 deg = -90 deg)!
    pts.extend([
        [0.00, -6.10, FLOOR_3_Z],
        [1.80, -4.40, FLOOR_3_Z],
        [2.95, -1.80, FLOOR_3_Z],
        [2.95, 0.70, FLOOR_3_Z],
        [2.55, 1.85, FLOOR_3_Z],
    ])
    # Descend Flight 2 curved staircase (3F -> 2F) back to solid 2F west vestibule (ang = 206 deg)!
    for k in range(29):
        t = 1.0 - k / 28.0
        a = STAIR_START_DEG_2 + (STAIR_END_DEG - STAIR_START_DEG_2) * t
        z = FLOOR_2_Z + (FLOOR_3_Z - FLOOR_2_Z) * t
        p = CORE_C + polar(a) * r_walk_st
        pts.append([round(p.x, 3), round(p.y, 3), round(z, 3)])
    # Walk south vestibule gallery back to `l2_apt_door` approach (proving full 2F vestibule loop!)
    pts.extend([
        [-1.80, 0.70, FLOOR_2_Z],
        [-1.50, 0.00, FLOOR_2_Z],
        [0.00, -0.05, FLOOR_2_Z],
        [2.20, 0.05, FLOOR_2_Z],
    ])

    z_h2, _, _, _ = helix_eval(-90.0)
    z_h3, _, _, _ = helix_eval(270.0)
    p_b2_out = ept(-90.0, 9.15, z_h2)
    p_b3_out = ept(270.0, 8.95, z_h3)
    p_b2_rail_in = ept(-90.0, 9.65, z_h2)
    p_b2_rail_out = ept(-90.0, 11.45, z_h2)
    p_b3_rail_in = ept(270.0, 9.45, z_h3)
    p_b3_rail_out = ept(270.0, 11.20, z_h3)

    # NOTE: Intentionally OMIT `"instances"` so check_batch_walk.py picks valid front-approaching lots!
    walk_spec = {
        "id": "ribbon_helix",
        "routes": [
            {
                "name": "lobby_l2_helix_promenade_l3_loop",
                "prepend_access": True,
                "points": pts,
            },
        ],
        "door_checks": [
            {
                "name": "main_entry",
                "from": [0.0, -8.35, FLOOR_1_Z],
                "to": [0.0, -6.55, FLOOR_1_OAK],
            },
            {
                "name": "l2_apt_door",
                "from": [3.21, 0.10, FLOOR_2_Z],
                "to": [3.21, -1.65, FLOOR_2_Z],
            },
            {
                "name": "l2_balcony_slide",
                "from": [0.0, -6.40, FLOOR_2_Z],
                "to": [round(p_b2_out.x, 3), round(p_b2_out.y, 3), round(z_h2, 3)],
            },
            {
                "name": "l3_balcony_slide",
                "from": [0.0, -6.25, FLOOR_3_Z],
                "to": [round(p_b3_out.x, 3), round(p_b3_out.y, 3), round(z_h3, 3)],
            },
        ],
        "barriers": [
            {
                "name": "l1_closed_front_glass_left",
                "from": [-2.20, -8.30, FLOOR_1_Z],
                "to": [-2.20, -6.30, FLOOR_1_OAK],
            },
            {
                "name": "l1_closed_stone_pier_left",
                "from": [-4.85, -7.60, FLOOR_1_Z],
                "to": [-3.60, -5.80, FLOOR_1_OAK],
            },
            {
                "name": "l2_vestibule_partition",
                "from": [5.20, 0.10, FLOOR_2_Z],
                "to": [5.20, -1.65, FLOOR_2_Z],
            },
            {
                "name": "l2_helix_balcony_rail",
                "from": [round(p_b2_rail_in.x, 3), round(p_b2_rail_in.y, 3), round(z_h2, 3)],
                "to": [round(p_b2_rail_out.x, 3), round(p_b2_rail_out.y, 3), round(z_h2, 3)],
            },
            {
                "name": "l3_helix_balcony_rail",
                "from": [round(p_b3_rail_in.x, 3), round(p_b3_rail_in.y, 3), round(z_h3, 3)],
                "to": [round(p_b3_rail_out.x, 3), round(p_b3_rail_out.y, 3), round(z_h3, 3)],
            },
            {
                "name": "l3_stairwell_guard",
                "from": [-3.30, 1.90, FLOOR_3_Z],
                "to": [-1.95, 1.90, FLOOR_3_Z],
            },
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


def bake_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 144):
    """Pack overlap-free 1024x1024 UV1 + bake Cycles OPTIX GI (AO + SkyGI + 9-storey LampGI)."""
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
        angle_limit=math.radians(42.0), margin_method="FRACTION",
        island_margin=0.0007, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

    from furnished_contacts import receivers, mesh_arrays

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

    for shape, margin in [("CONCAVE", 0.0022), ("CONCAVE", 0.0028),
                          ("CONVEX", 0.0026), ("AABB", 0.0030), ("AABB", 0.0040)]:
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
        raise ValueError("UV1 charts still overlap on the 1024x1024 lighting grid")
    bpy.context.scene["lighting_pack"] = f"{shape} {margin}"

    with gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-helix"):
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = "OPTIX"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == "OPTIX")
            scene.cycles.device = "GPU"
        except Exception:
            scene.cycles.device = "CPU"
        scene.cycles.samples = samples
        scene.cycles.use_denoising = False
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.use_simplify = True
        if hasattr(scene.cycles, "texture_limit"):
            scene.cycles.texture_limit = "512"
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = "512"
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=90.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.20, 0.11, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "balcony_glass_rails", "staircase_glass"):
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
        bpy.data.images.remove(img_ao)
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
        bpy.ops.object.bake(type="DIFFUSE")
        sky_raw, sky_mask = read_bake(img_sky)
        bpy.data.images.remove(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask,
                                     sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles 9-Storey Warm Helical Interior + Ribbon Cove GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        for lvl in range(9):
            z_l = (SOFFITS_Z[lvl] - 0.45) if lvl < 8 else (FLOOR_9_Z + 2.45)
            e_lvl = 880.0 if lvl in (0, 1, 2, 8) else 660.0
            spots = [(0.0, -3.50), (-3.80, -1.60), (3.80, -1.60), (0.0, 4.10)] if lvl < 8 else [
                (0.0, -2.60), (-2.90, 0.60), (2.90, 0.60), (0.0, 2.80)
            ]
            for si, (lx, ly) in enumerate(spots):
                ld = bpy.data.lights.new(f"_BL_L{lvl+1}_{si}", "POINT")
                ld.energy = e_lvl
                ld.color = (1.0, 0.74, 0.42)
                ld.shadow_soft_size = 0.90
                lo = bpy.data.objects.new(f"_BL_L{lvl+1}_{si}", ld)
                lo.location = (lx, ly, z_l)
                bpy.context.collection.objects.link(lo)
                bake_lights.append(lo)

        img_lamp = setup_bake_image("_BakeLamp")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        lamp_raw, lamp_mask = read_bake(img_lamp)
        bpy.data.images.remove(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask,
                                      sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.06)

        scene.render.use_simplify = False
        if hasattr(scene.cycles, "texture_limit"):
            scene.cycles.texture_limit = "OFF"
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = "OFF"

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
    print(
        f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, "
        f"Lamp95={np.percentile(lamp_map, 95):.2f})",
        flush=True,
    )
    return lm_path


def measure_human_scale():
    """Record live BVH ceiling clearances and 1:1 datums across all 9 storeys."""
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = []
    for name in ("Ribbon_Helix_Dome_Shell", "ceiling_oak_soffits", "interior_l2_floor",
                 "interior_l3_floor", "interior_upper_floors"):
        o = bpy.data.objects.get(name)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def measure_clear(xy_list, z_floor):
        vals = []
        for x, y in xy_list:
            ray = Vector((x, y, z_floor + 0.30))
            hits = [t.ray_cast(ray, Z_AXIS, 6.0)[0] for t in ceil_trees]
            zs = [h.z for h in hits if h is not None and h.z > z_floor + 0.60]
            if zs:
                vals.append(min(zs) - z_floor)
        return round(min(vals), 4) if vals else 0.0

    probes = [(0.0, -3.5), (-3.2, -2.0), (3.2, -2.0)]
    ceilings = {f"l{i+1}": measure_clear(probes, FLOORS_Z[i]) for i in range(9)}
    skirt = bpy.data.objects.get("foundation_plinth")
    skirt_z_min = round(min(v.co.z for v in skirt.data.vertices), 4) if skirt else None
    report = {
        "ceilings_clear_m": ceilings,
        "storey_floors_z": {f"l{i+1}": FLOORS_Z[i] for i in range(9)},
        "stair_risers_m": {
            "flight_1f_2f": round((FLOOR_2_Z - FLOOR_1_OAK) / STAIR_RISERS_1, 4),
            "treads_1f_2f": STAIR_RISERS_1,
            "flight_2f_3f": round((FLOOR_3_Z - FLOOR_2_Z) / STAIR_RISERS_2, 4),
            "treads_2f_3f": STAIR_RISERS_2,
        },
        "threshold_risers_m": {
            "ground_to_step0": round(Z_STEP_0, 4),
            "step0_to_step1": round(Z_STEP_1 - Z_STEP_0, 4),
            "step1_to_apron": round(FLOOR_1_Z - Z_STEP_1, 4),
            "apron_to_lobby": round(FLOOR_1_OAK - FLOOR_1_Z, 4),
        },
        "stair_guard_height_m": STAIR_HANDRAIL_H,
        "balcony_guard_height_m": BAL_RAIL_H,
        "door_handle_center_above_floor_m": DOOR_HANDLE_CENTER_Z,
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

    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_materials(a.scans)

    dome_shell, finish_report = build_pv_dome_shell(mats)
    pv_objs, laminate = build_pv_crown(dome_shell, mats)
    ribbon_objs = build_helical_ribbon_and_balustrades(mats)
    ext_objs, door_records = build_exterior_millwork_and_doors(mats, a.out)
    plinth_objs = build_plinth_and_foundation(mats)
    int_objs = build_interiors_stairs_and_apt_door(mats, a.out, door_records)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)

    # CRITICAL: Keep Ribbon_Helix_Dome_Shell (SOLE ceramic user) first, followed immediately by
    # solar_pv_arrays and solar_pv_frames so cook.py & check_batch_lods.py isolate PV cleanly!
    all_objs = [dome_shell, *pv_objs, *ribbon_objs, *ext_objs, *plinth_objs, *int_objs]

    # Verify SOLE ceramic material user rule!
    ceramic_users = [
        o.name for o in all_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    if ceramic_users != [dome_shell.name]:
        raise ValueError(f"SOLE ceramic rule violated: {ceramic_users}")

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "ribbon_helix"
        print(f"  PART {o.name:30s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"RIBBON-HELIX ARCH: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"size={np.round(hi - lo, 3).tolist()}",
        flush=True,
    )
    if total_tris > BUDGET_MAX_TRIS:
        raise ValueError(f"Architecture exceeds <= {BUDGET_MAX_TRIS} LOD0 triangle budget ({total_tris})")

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
        "id": "ribbon_helix",
        "kind": "ribbon_habitat",
        "floors": 9,
        "backend": "Class-A sculpted 9-storey continuous helical ivory ribbon tower + SOLE-ceramic PV dome + CAD millwork + CC0 instanced prop bank",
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
