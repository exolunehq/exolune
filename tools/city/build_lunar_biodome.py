r"""AAA Lunar Pressurized Botanical Biodome (`lunar_biodome`, "Grand Biodôme Botanique Lunaire",
Direction B "steel and armour") geometry, interactive `CITYDOR1` doors, collision, walk spec,
and Cycles OPTIX GI lightmap builder for Moon 1.

West botanical anchor of the Moon 1 airtight pressurized street (`#230`, `#236`, `#239`):
  - Exact envelope: X [-14.000, +14.000] (28.00 m), Y [-14.000, +14.000] (28.00 m),
    Z [0.000, 17.000] (17.00 m, lo[2] = 0.000 exact, 2 walkable storeys: L1 = 0.760 m, L2 = 4.900 m).
  - Synchronized East (+X) pressurized docking collar (`COLLAR = (0.0, 1.04)`, matches `#193`):
    * Axis Y = 0.000 m, Z_center = 2.500 m, Z_floor = 0.760 m.
    * Mating gasket face at x = +12.960 m (`lunar_tube` tip enters 5 cm to +12.910 m).
    * 100% enclosed dark-steel receiving shroud (R_recv = 2.04 m / R_sleeve = 2.15 m / R_flange = 2.30 m)
      extending deep into the armored lower drum (x = +10.20 m) out to x = +14.000 m (zero interior liner
      ever peeking outside!).
    * Inner clear pressurized bore R_bore = 1.70 m, flat steel walkway width 2.24 m, recessed interactive
      CITYDOR1 armored blast door `biodome_collar_door` at x = +12.25 m.
  - Mandatory TRUE 2-door pressurized EVA / botanical quarantine airlock (SAS) on -Y (X = 0.000 m):
    * Exterior walkable armored EVA ramp (Y = -14.000 -> -11.950 m, Z = 0.000 -> 0.760 m) + yellow/black
      chevron hazard arch + twin amber LED bars + rooftop warning beacon.
    * Door #1 `biodome_airlock_outer` (CITYDOR1 hinged heavy armored spoked vault hatch at Y = -11.75 m).
    * Enclosed 2.55 m deep pressurized EVA/quarantine SAS chamber (Y in [-11.75, -9.20], clear interior
      X in [-1.45, +1.45], Z in [0.760, 3.320]): recessed lunar dust-trap floor grating, twin recessed
      EVA suit lockers with gold-visor helmets & PLSS packs, O2/N2 equalization pipe manifold & handwheel,
      glowing cyan/amber pressure cycle telemetry screen (`control_screen`), overhead stainless botanical
      decon mist-nozzle air-shower ring (2.40 m clear headroom).
    * Door #2 `biodome_airlock_inner` (CITYDOR1 glazed sliding pressure door at Y = -9.20 m) opening
      straight onto the Level 1 Botanical Oasis Promenade & reflective hydroponic lagoon!
  - Direction B armored lower drum (`Z = 0.000..4.600 m`, 16-sided faceted dark brushed titanium hull +
    sintered lunar-regolith radiation skirt + 16 bolted structural buttress ribs + glowing warm amber
    perimeter coves + exterior coolant manifolds + 8 recessed planar lower slit windows) crowned by a
    soaring faceted strictly-planar triangulated geodesic titanium & glass dome (`Z = 4.600..17.000 m`,
    `arch_glass` `max_warp_mm == 0.0000 mm`) and sculptural central skylight oculus ring with suspended
    warm full-spectrum horticultural grow-light halos!
  - 2 walkable interior levels around terraced moist `farm_soil` botanical islands & recessed reflective
    dark-blue hydroponic irrigation pond (`arch_water` role=29):
    * Level 1 (`Z = 0.760 m`): 360-deg dark-slate & honey-oak circular promenade encircling the lagoon,
      tiered `farm_soil` islands, stainless misting arches, curved observation benches & NW botanical lab.
    * Wide curved walkable steel/oak/glass staircase (`26` risers x `0.1592 m <= 0.165 m`, clear width
      `1.80 m`) ascending along the NE perimeter to Level 2.
    * Level 2 (`Z = 4.900 m`): 268-deg Elevated Canopy Skywalk Mezzanine Ring (`R = 8.40..11.40 m`) with
      planar glass balustrades, 6 illuminated cylindrical vertical aeroponic herb towers & panoramic West
      lounge terrace overlooking the living forest canopy and lunar horizon.

Usage (Blender 5.2 CLI):
  blender -b -t 8 --python-exit-code 1 -P tools/city/build_lunar_biodome.py -- \
    --out G:/ExoluneAssets/lune-aaa-2026-12-19/models/lunar_biodome --bake --bake-samples 128 --bake-device GPU
"""
import argparse
import contextlib
import ctypes
import gc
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
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import hero_shell_tripo as hst
import interactive_doors
import shell_joinery as sj

# ---------------------------------------------------------------------------
# Strict Envelope, Docking & Architectural Datums (metres, +Z up, front=-Y)
# ---------------------------------------------------------------------------
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/gpu_shared.lock")
TMP_DEFAULT = Path(r"G:/ExoluneAssets/lune-aaa-2026-12-19/tmp")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact target bounds (28.0 x 28.0 x 17.0 m)
TARGET_X_MIN = -14.000
TARGET_X_MAX = +14.000
TARGET_Y_MIN = -14.000
TARGET_Y_MAX = +14.000
TARGET_Z_MIN = 0.000
TARGET_Z_MAX = 17.000

# 16-sided faceted lower armored drum + geodesic dome parameters
N_SIDES = 16
DRUM_R_OUT = 12.500           # Outer circumradius of armored titanium drum (apothem = 12.260 m)
DRUM_R_IN = 11.750            # Inner circumradius of armored titanium drum (apothem = 11.524 m)
DRUM_APOTHEM_OUT = DRUM_R_OUT * math.cos(math.pi / N_SIDES)   # 12.260 m
DRUM_APOTHEM_IN = DRUM_R_IN * math.cos(math.pi / N_SIDES)     # 11.524 m
DRUM_TOP_Z = 4.600            # Top of lower armored drum & geodesic dome springing ring

# Walkable level & human-scale datums (Walker::Eye = 1.68 m)
FLOOR_L1_Z = 0.760            # Exact match with lunar_tube, lunar_greenhouse & lunar_habitat!
FLOOR_L2_Z = 4.900            # Elevated Canopy Skywalk Mezzanine Ring
L2_SLAB_T = 0.320             # Solid mezzanine structural deck -> soffit at 4.580 m (3.82 m L1 headroom!)
L2_R_IN = 8.400               # Inner skywalk rim (planar glass balustrade + hanging vines)
L2_R_OUT = 11.400             # Outer skywalk rim (clear width = 3.00 m!)
L2_ANG_START_DEG = 82.0       # Flush with top of NE curved staircase
L2_ANG_END_DEG = 350.0        # 268 deg wrap through W (180), S (270) to SE (-10)

DOOR_HEIGHT_M = 2.280         # Strictly within [2.15, 2.40] m
DOOR_HANDLE_H = 1.050

# East (+X) synchronized pressurized docking collar (`COLLAR = (0.0, 1.04)`, matches #193)
COLLAR_Y = 0.000
COLLAR_Z_CENTER = 2.500
COLLAR_RING_FACE_X = TARGET_X_MAX - 1.040  # +12.960 m (tube tip enters 5 cm to +12.910 m)
COLLAR_DOOR_X = +12.250                    # Recessed cleanly inboard of tube tip
COLLAR_R_BORE = 1.700                      # Inner clear pressure bore (<= 1.76 m)
COLLAR_R_RECV = 2.040                      # Receiving sleeve inner radius (clears tube R_ext = 1.985 m)
COLLAR_R_SLEEVE = 2.150                    # 100% enclosed dark-steel outer sleeve radius
COLLAR_R_FLANGE = 2.300                    # Heavy bolted exterior flange radius
COLLAR_WALK_HALF_W = 1.120                 # 2.24 m clear deck width across collar

# Front (-Y) mandatory TRUE 2-door pressurized EVA / quarantine airlock (SAS)
SAS_CX = 0.000
SAS_HALF_W = 1.450                         # Clear 2.90 m wide interior SAS chamber
SAS_DOOR_HALF_W = 1.050                    # 2.10 m clear doorway width for both SAS doors
SAS_OUTER_Y = -11.750                      # Door #1: heavy armored spoked vault hatch
SAS_INNER_Y = -9.200                       # Door #2: glazed sliding pressure door (2.55 m deep SAS!)
SAS_CEIL_Z = 3.320                         # 2.56 m clear interior SAS height (2.40 m under decon ring)
SAS_LANDING_Y = -11.950                    # Top landing of exterior EVA ramp at Z = 0.760 m
SAS_RAMP_Y0 = TARGET_Y_MIN                 # -14.000 m exact at Z = 0.000 m (run = 2.05 m)
PRIMARY_ENTRY_XY = (0.000, -14.000)

# Curved NE staircase (`L1 0.760 m` -> `L2 4.900 m`)
STAIR_ANG0_DEG = 22.0                      # Cleanly north of +X collar
STAIR_ANG1_DEG = L2_ANG_START_DEG          # +82.0 deg flush into Level 2 Canopy Skywalk
STAIR_R_IN = 9.400
STAIR_R_OUT = 11.200                       # 1.80 m clear stair width
STAIR_R_MID = 0.5 * (STAIR_R_IN + STAIR_R_OUT)
STAIR_STEPS = 26                           # Rise = 4.140 / 26 = 0.1592 m <= 0.165 m!

# Central botanical sanctuary & lagoon bounds (`R <= 6.80 m` -> leaves spacious 360-deg promenade!)
OASIS_OUTER_R = 6.750
POND_WATER_Z = 0.680
POND_BED_Z = 0.340
TERRACE_LOW_Z = 1.120                      # Outer soil bed rim
TERRACE_MID_Z = 1.520                      # Main botanical forest soil mound
TERRACE_HERO_Z = 1.960                     # Central hero canopy tree mound

# Geodesic dome tiers: (z, circumradius) for 16-gon vertices
DOME_RINGS = [
    (DRUM_TOP_Z, 12.400),   # Ring 0: Z = 4.60, R = 12.40 (armored springing ring beam)
    (7.650,      11.750),   # Ring 1: Z = 7.65, R = 11.75 (cathedral L2 skywalk viewing belt)
    (10.750,     10.100),   # Ring 2: Z = 10.75, R = 10.10 (lower geodesic tier)
    (13.500,      7.450),   # Ring 3: Z = 13.50, R = 7.45 (mid geodesic tier)
    (15.550,      4.100),   # Ring 4: Z = 15.55, R = 4.10 (sculptural central skylight oculus ring)
    (16.550,      1.650),   # Ring 5: Z = 16.55, R = 1.65 (upper oculus lantern cap)
]

# Illuminated cylindrical aeroponic herb towers along Level 2 Canopy Skywalk outer perimeter (`R = 10.72 m`)
AEROPONIC_TOWER_ANGLES_DEG = [104.0, 134.0, 224.0, 254.0, 292.0, 326.0]
AEROPONIC_TOWER_R = 10.720

# Facet indices (0..15) receiving recessed armored lower-drum panoramic slit windows
# (k=0 is +X collar, k=12 is -Y SAS, k=1..3 sit behind curved NE stair, k=6..7 behind NW lab desk)
LOWER_WINDOW_FACETS = [4, 5, 8, 9, 10, 11, 13, 14]


# ---------------------------------------------------------------------------
# Blocking GPU Lock Helper (`G:\ExoluneAssets\gpu_shared.lock`)
# ---------------------------------------------------------------------------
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
def gpu_lock(lock_path: Path = None, owner: str = "lunar-biodome", poll_s: float = 3.0):
    target = Path(lock_path or GPU_LOCK_PATH)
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
# Geometry Helpers (Strictly Manifold Closed Solids + Verified Winding)
# ---------------------------------------------------------------------------
def facet_angles(k: int):
    """Return (a0, a1, a_mid) in radians for 16-gon facet k (k=0 centered at +X, k=12 at -Y)."""
    step = math.tau / N_SIDES
    a_mid = k * step
    return a_mid - 0.5 * step, a_mid + 0.5 * step, a_mid


def ring_vertex(radius: float, z: float, idx: int) -> Vector:
    step = math.tau / N_SIDES
    ang = (idx - 0.5) * step
    return Vector((radius * math.cos(ang), radius * math.sin(ang), z))


def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_cylinder(bm: bmesh.types.BMesh, center, r1: float, r2: float, depth: float, segs: int = 16, rot=None):
    res = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r1, radius2=r2, depth=depth,
    )
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_tube_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, r0: float, r1: float = None, segs: int = 8):
    if r1 is None:
        r1 = r0
    d = p1 - p0
    ln = d.length
    if ln < 1e-5:
        return
    q = d.normalized().to_track_quat("Z", "X").to_matrix().to_4x4()
    add_cylinder(bm, 0.5 * (p0 + p1), r0, r1, ln, segs=segs, rot=q)


def add_beam(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, thick_w: float, thick_h: float, up_hint: Vector = None):
    d = p1 - p0
    ln = d.length
    if ln < 1e-5:
        return
    u = d / ln
    ref = up_hint if up_hint is not None else (Z_AXIS if abs(u.z) < 0.90 else Vector((1.0, 0.0, 0.0)))
    v = u.cross(ref)
    if v.length < 1e-4:
        v = u.cross(Vector((1.0, 0.0, 0.0)))
    v.normalize()
    w = v.cross(u).normalized()
    rot = Matrix((
        (u.x, v.x, w.x, 0.0),
        (u.y, v.y, w.y, 0.0),
        (u.z, v.z, w.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    add_box(bm, 0.5 * (p0 + p1), (ln, thick_w, thick_h), rot=rot)


def add_ring_tube(bm: bmesh.types.BMesh, center: Vector, axis: Vector, r_in: float, r_out: float, length: float, segs: int = 32):
    ax = axis.normalized()
    up = Z_AXIS if abs(ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = ax.cross(up).normalized()
    v = ax.cross(u).normalized()
    half = 0.5 * length
    pa = center - ax * half
    pb = center + ax * half
    oa, ob, ia, ib = [], [], [], []
    for k in range(segs):
        ang = math.tau * k / segs
        d = u * math.cos(ang) + v * math.sin(ang)
        oa.append(bm.verts.new(pa + d * r_out))
        ob.append(bm.verts.new(pb + d * r_out))
        ia.append(bm.verts.new(pa + d * r_in))
        ib.append(bm.verts.new(pb + d * r_in))
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((oa[k], oa[kn], ob[kn], ob[k]))
        bm.faces.new((ia[k], ib[k], ib[kn], ia[kn]))
        bm.faces.new((oa[k], ia[k], ia[kn], oa[kn]))
        bm.faces.new((ob[k], ob[kn], ib[kn], ib[k]))


def add_extruded_poly(bm: bmesh.types.BMesh, pts_2d, z_bot: float, z_top: float):
    """Watertight extruded horizontal polygon slab (guaranteed CCW top +Z, CW bottom -Z, outward walls)."""
    area2 = 0.0
    n = len(pts_2d)
    for i in range(n):
        x0, y0 = pts_2d[i]
        x1, y1 = pts_2d[(i + 1) % n]
        area2 += x0 * y1 - x1 * y0
    pts = list(pts_2d) if area2 > 0 else list(reversed(pts_2d))
    bot = [bm.verts.new((float(x), float(y), float(z_bot))) for x, y in pts]
    top = [bm.verts.new((float(x), float(y), float(z_top))) for x, y in pts]
    tris = tessellate_polygon([[Vector((float(x), float(y), 0.0)) for x, y in pts]])
    for tri in tris:
        bm.faces.new([top[i] for i in tri])
        bm.faces.new([bot[i] for i in reversed(tri)])
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))


def add_annular_arc_slab(bm: bmesh.types.BMesh, r_in: float, r_out: float, z_bot: float, z_top: float,
                         ang0_deg: float, ang1_deg: float, segs: int = 32, full_ring: bool = False):
    """Watertight solid annular arc/ring slab (guaranteed outward normals everywhere)."""
    a0 = math.radians(ang0_deg)
    a1 = math.radians(ang1_deg)
    if full_ring:
        secs = []
        for k in range(segs):
            ang = math.tau * k / segs
            ca, sa = math.cos(ang), math.sin(ang)
            secs.append([
                Vector((r_in * ca, r_in * sa, z_bot)),
                Vector((r_out * ca, r_out * sa, z_bot)),
                Vector((r_out * ca, r_out * sa, z_top)),
                Vector((r_in * ca, r_in * sa, z_top)),
            ])
        sj.sweep(bm, secs, loop=True, closed=True, cap=False)
    else:
        secs = []
        for k in range(segs + 1):
            ang = a0 + (a1 - a0) * (k / segs)
            ca, sa = math.cos(ang), math.sin(ang)
            secs.append([
                Vector((r_in * ca, r_in * sa, z_bot)),
                Vector((r_out * ca, r_out * sa, z_bot)),
                Vector((r_out * ca, r_out * sa, z_top)),
                Vector((r_in * ca, r_in * sa, z_top)),
            ])
        sj.sweep(bm, secs, loop=False, closed=True, cap=True)


def add_uv_quad(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, p2: Vector, p3: Vector):
    layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    v0 = bm.verts.new(p0)
    v1 = bm.verts.new(p1)
    v2 = bm.verts.new(p2)
    v3 = bm.verts.new(p3)
    f = bm.faces.new((v0, v1, v2, v3))
    for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[layer].uv = uv
    return f


def add_wedge_prism(bm: bmesh.types.BMesh, p0_in: Vector, p1_in: Vector, p0_out: Vector, p1_out: Vector,
                    z_bot: float, z_top: float):
    """Build a closed 6-face trapezoidal wall block between inner chord and outer chord."""
    b0 = bm.verts.new((p0_out.x, p0_out.y, z_bot))
    b1 = bm.verts.new((p1_out.x, p1_out.y, z_bot))
    b2 = bm.verts.new((p1_in.x, p1_in.y, z_bot))
    b3 = bm.verts.new((p0_in.x, p0_in.y, z_bot))
    t0 = bm.verts.new((p0_out.x, p0_out.y, z_top))
    t1 = bm.verts.new((p1_out.x, p1_out.y, z_top))
    t2 = bm.verts.new((p1_in.x, p1_in.y, z_top))
    t3 = bm.verts.new((p0_in.x, p0_in.y, z_top))
    bm.faces.new((b0, b1, t1, t0))  # outer
    bm.faces.new((b2, b3, t3, t2))  # inner
    bm.faces.new((b1, b2, t2, t1))  # right end
    bm.faces.new((b3, b0, t0, t3))  # left end
    bm.faces.new((t0, t1, t2, t3))  # top
    bm.faces.new((b3, b2, b1, b0))  # bottom


# ---------------------------------------------------------------------------
# Direction B Lunar + Botanical Sanctuary PBR Material Suite (2K arch-scans)
# ---------------------------------------------------------------------------
def build_biodome_materials(scans: Path):
    mats = {}
    # 1. Direction B brushed dark titanium exterior pressure drum & geodesic struts (`metal_plate_02`)
    mats["armor_hull"] = hst.make_pbr_material(
        "biodome_armor_hull", "satin_metal", tint=(0.24, 0.27, 0.31), rough=0.38, metal=0.78,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.40, tex_mix=0.58,
    )
    # 2. Deeper gunmetal structural buttress ribs, collar sleeve, geodesic node hubs & bezels
    mats["armor_dark"] = hst.make_pbr_material(
        "biodome_armor_dark", "bronze", tint=(0.12, 0.14, 0.17), rough=0.34, metal=0.82,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.30, tex_mix=0.45,
    )
    # 3. Brushed aerospace stainless steel (misting arches, handrails, airlock wheel, pipework, collar bolts)
    mats["steel"] = hst.make_pbr_material(
        "biodome_steel_trim", "satin_metal", tint=(0.74, 0.78, 0.82), rough=0.26, metal=0.86,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.25,
    )
    # 4. Gold-MLI aerospace thermal insulation accents & EVA helmet visors
    mats["gold_mli"] = hst.make_pbr_material(
        "biodome_gold_mli", "bronze", tint=(0.86, 0.64, 0.18), rough=0.26, metal=0.88,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.32, tex_mix=0.22,
    )
    # 5. Sintered lunar basalt/regolith lower radiation blast skirt (cool Moon 1 slate-grey)
    mats["regolith"] = hst.make_pbr_material(
        "biodome_regolith", "stone", tint=(0.20, 0.22, 0.26), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.72, tex_mix=0.55,
    )
    # 6. Warm ivory-white aerospace composite interior drum wall liner, SAS walls & L2 soffit (LOW metal!)
    mats["interior_white"] = hst.make_pbr_material(
        "biodome_interior_white", "ceramic", tint=(0.88, 0.89, 0.87), rough=0.40, metal=0.04,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.06, tex_mix=0.16,
    )
    # 7. Precision dark-slate botanical promenade floor tiles (LOW metal <= 0.08 for luminous Moon 1 GI!)
    mats["deck_slate"] = hst.make_pbr_material(
        "biodome_deck_slate", "stone", tint=(0.44, 0.48, 0.52), rough=0.46, metal=0.06,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.22, tex_mix=0.52,
    )
    # 8. Warm honey-oak inner promenade boardwalk, stair treads, skywalk inlays & benches (`plank_flooring_04`)
    mats["oak_deck"] = hst.make_pbr_material(
        "biodome_oak_deck", "timber", tint=(0.88, 0.72, 0.50), rough=0.52, metal=0.0,
        scan_dir=scans, scan_prefix="plank_flooring_04", normal_strength=0.40, tex_mix=0.80,
    )
    # 9. Fine-grained architectural warm oak trim, bench slats & handrails (`oak_veneer_01`)
    mats["oak_trim"] = hst.make_pbr_material(
        "biodome_oak_trim", "timber", tint=(0.82, 0.62, 0.38), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.76,
    )
    # 10. Curved dark volcanic basalt stone planter retaining curbs & pond coping (`stone_tile_wall`)
    mats["stone_curb"] = hst.make_pbr_material(
        "biodome_stone_curb", "stone", tint=(0.21, 0.23, 0.26), rough=0.80, metal=0.0,
        scan_dir=scans, scan_prefix="stone_tile_wall", normal_strength=0.70, tex_mix=0.72,
    )
    # 11. Dark submerged basalt pond basin floor (`rustic_stone_wall_02`)
    mats["pond_bed"] = hst.make_pbr_material(
        "biodome_pond_bed", "stone", tint=(0.10, 0.16, 0.22), rough=0.72, metal=0.0,
        scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_strength=0.50, tex_mix=0.55,
    )
    # 12. Rich dark moist organic botanical forest soil (`farm_soil`, role=9 soil)
    mats["soil"] = hst.make_pbr_material(
        "biodome_farm_soil", "soil", tint=(0.24, 0.18, 0.13), rough=0.92, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.58, tex_mix=0.88,
    )
    # 13. Direction B safety yellow & charcoal matte hazard stripes (EVA SAS portal & collar lock)
    mats["hazard_yellow"] = hst.make_pbr_material(
        "biodome_hazard_yellow", "teal", tint=(0.90, 0.64, 0.04), rough=0.42, metal=0.05,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.16,
    )
    mats["hazard_black"] = hst.make_pbr_material(
        "biodome_hazard_black", "bronze", tint=(0.05, 0.055, 0.06), rough=0.44, metal=0.14,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.18,
    )
    # 14. Warm golden-amber exterior safety, dome cornice, step & perimeter cove LEDs (`light` role=6)
    mats["led_amber"] = hst.make_pbr_material(
        "biodome_light_amber", "light", tint=(1.0, 0.72, 0.24), rough=0.18, metal=0.0,
        emission=(1.0, 0.58, 0.14), emission_strength=14.0,
    )
    # 15. Warm full-spectrum botanical daylight grow halos, soffit coves & aeroponic bars (`light` role=6)
    mats["led_grow_warm"] = hst.make_pbr_material(
        "biodome_light_grow_warm", "light", tint=(1.0, 0.95, 0.84), rough=0.16, metal=0.0,
        emission=(1.0, 0.92, 0.76), emission_strength=15.0,
    )
    # 16. Soft horticultural violet-rose & cyan decon accents (`light` role=6)
    mats["led_grow_spectrum"] = hst.make_pbr_material(
        "biodome_light_spectrum", "light", tint=(0.92, 0.74, 0.96), rough=0.16, metal=0.0,
        emission=(0.88, 0.62, 0.96), emission_strength=11.0,
    )
    mats["led_cyan"] = hst.make_pbr_material(
        "biodome_light_cyan", "light", tint=(0.24, 0.88, 1.00), rough=0.16, metal=0.0,
        emission=(0.20, 0.86, 1.00), emission_strength=11.0,
    )
    # 17. Cyan telemetry screens (`control_screen` role=20) & service panels (`service_panel` role=21)
    mats["screen"] = hst.make_pbr_material(
        "biodome_control_screen", "control_screen", tint=(0.04, 0.28, 0.40), rough=0.14, metal=0.04,
        emission=(0.14, 0.84, 1.00), emission_strength=5.4,
    )
    mats["service"] = hst.make_pbr_material(
        "biodome_service_panel", "service_panel", tint=(0.50, 0.54, 0.58), rough=0.34, metal=0.68,
    )
    # 18. Strictly planar low-iron pressurized architectural glass (`arch_glass` role=28)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.84, 0.94, 0.95), rough=0.02, metal=0.0,
        alpha=0.14, ior=1.52,
    )
    # 19. Reflective dark-blue hydroponic irrigation pond water (`arch_water` role=29)
    mats["water"] = hst.make_pbr_material(
        "arch_water", "arch_water", tint=(0.04, 0.22, 0.34), rough=0.03, metal=0.0,
        alpha=0.28, ior=1.333,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: Armored 16-Sided Lower Pressurized Drum, Radiation Skirt & Buttresses
# ---------------------------------------------------------------------------
def build_lower_armored_drum(mats):
    bm_hull = bmesh.new()
    bm_dark = bmesh.new()
    bm_reg = bmesh.new()
    bm_lin = bmesh.new()
    bm_st = bmesh.new()
    bm_mli = bmesh.new()
    bm_amb = bmesh.new()
    bm_gl = bmesh.new()

    # 1. Continuous solid lower base plinth footing (`Z = 0.000 .. FLOOR_L1_Z = 0.760 m`, grounded exact!)
    #    16-gon ring spanning R_in = 11.40 .. R_out = 12.68 m
    add_annular_arc_slab(bm_hull, 11.40, 12.68, 0.000, FLOOR_L1_Z, 0.0, 360.0, segs=N_SIDES, full_ring=True)

    # 2. 16 Faceted Armored Lower Drum Wall Segments (`Z = 0.760 .. DRUM_TOP_Z = 4.600 m`)
    #    Every segment is a watertight manifold closed solid -> 100% outward exterior & inward interior normals!
    for k in range(N_SIDES):
        a0, a1, am = facet_angles(k)
        p0_out = Vector((DRUM_R_OUT * math.cos(a0), DRUM_R_OUT * math.sin(a0), 0.0))
        p1_out = Vector((DRUM_R_OUT * math.cos(a1), DRUM_R_OUT * math.sin(a1), 0.0))
        p0_in = Vector((DRUM_R_IN * math.cos(a0), DRUM_R_IN * math.sin(a0), 0.0))
        p1_in = Vector((DRUM_R_IN * math.cos(a1), DRUM_R_IN * math.sin(a1), 0.0))

        # Helper to interpolate along the facet chord (t in [0, 1])
        def lerp_f(t):
            return p0_in.lerp(p1_in, t), p0_out.lerp(p1_out, t)

        # Inward-facing low-metallic warm-white composite liner (`0.08 m` thick, inset inside DRUM_R_IN)
        lin_r_out = DRUM_R_IN - 0.01
        lin_r_in = DRUM_R_IN - 0.11
        l0_out = Vector((lin_r_out * math.cos(a0), lin_r_out * math.sin(a0), 0.0))
        l1_out = Vector((lin_r_out * math.cos(a1), lin_r_out * math.sin(a1), 0.0))
        l0_in = Vector((lin_r_in * math.cos(a0), lin_r_in * math.sin(a0), 0.0))
        l1_in = Vector((lin_r_in * math.cos(a1), lin_r_in * math.sin(a1), 0.0))

        def lerp_l(t):
            return l0_in.lerp(l1_in, t), l0_out.lerp(l1_out, t)

        if k == 0:
            # East (+X) Pressurized Docking Collar Facet:
            # Leave clean open rectangular/portal bay Y in [-1.72, +1.72] (t in [0.13, 0.87]), Z in [0.76, 4.18]!
            # Left & right armored cheek piers + upper crown lintel seamlessly frame the cylindrical collar!
            ta, tb = 0.14, 0.86
            pi_a, po_a = lerp_f(ta)
            pi_b, po_b = lerp_f(tb)
            add_wedge_prism(bm_hull, p0_in, pi_a, p0_out, po_a, FLOOR_L1_Z, DRUM_TOP_Z)
            add_wedge_prism(bm_hull, pi_b, p1_in, po_b, p1_out, FLOOR_L1_Z, DRUM_TOP_Z)
            add_wedge_prism(bm_hull, pi_a, pi_b, po_a, po_b, 4.18, DRUM_TOP_Z)
            li_a, lo_a = lerp_l(ta)
            li_b, lo_b = lerp_l(tb)
            add_wedge_prism(bm_lin, l0_in, li_a, l0_out, lo_a, FLOOR_L1_Z, DRUM_TOP_Z - 0.04)
            add_wedge_prism(bm_lin, li_b, l1_in, lo_b, l1_out, FLOOR_L1_Z, DRUM_TOP_Z - 0.04)
            add_wedge_prism(bm_lin, li_a, li_b, lo_a, lo_b, 4.18, DRUM_TOP_Z - 0.04)
        elif k == 12:
            # Front (-Y) Mandatory 2-Door EVA SAS Facet:
            # Clean open SAS portal X in [-1.46, +1.46] (t in [0.19, 0.81]), Z in [0.76, 3.40]!
            ta, tb = 0.19, 0.81
            pi_a, po_a = lerp_f(ta)
            pi_b, po_b = lerp_f(tb)
            add_wedge_prism(bm_hull, p0_in, pi_a, p0_out, po_a, FLOOR_L1_Z, DRUM_TOP_Z)
            add_wedge_prism(bm_hull, pi_b, p1_in, po_b, p1_out, FLOOR_L1_Z, DRUM_TOP_Z)
            add_wedge_prism(bm_hull, pi_a, pi_b, po_a, po_b, 3.40, DRUM_TOP_Z)
            li_a, lo_a = lerp_l(ta)
            li_b, lo_b = lerp_l(tb)
            add_wedge_prism(bm_lin, l0_in, li_a, l0_out, lo_a, FLOOR_L1_Z, DRUM_TOP_Z - 0.04)
            add_wedge_prism(bm_lin, li_b, l1_in, lo_b, l1_out, FLOOR_L1_Z, DRUM_TOP_Z - 0.04)
            add_wedge_prism(bm_lin, li_a, li_b, lo_a, lo_b, 3.40, DRUM_TOP_Z - 0.04)
        elif k in LOWER_WINDOW_FACETS:
            # Recessed Armored Lower-Drum Panoramic Viewport Facet (strictly planar arch_glass!)
            ta, tb = 0.18, 0.82
            z_sill, z_head = 1.68, 3.58
            pi_a, po_a = lerp_f(ta)
            pi_b, po_b = lerp_f(tb)
            # Lower dado wall, upper lintel, left/right jamb piers
            add_wedge_prism(bm_hull, p0_in, p1_in, p0_out, p1_out, FLOOR_L1_Z, z_sill)
            add_wedge_prism(bm_hull, p0_in, p1_in, p0_out, p1_out, z_head, DRUM_TOP_Z)
            add_wedge_prism(bm_hull, p0_in, pi_a, p0_out, po_a, z_sill, z_head)
            add_wedge_prism(bm_hull, pi_b, p1_in, po_b, p1_out, z_sill, z_head)
            # Matching white composite interior liner framing the viewport
            li_a, lo_a = lerp_l(ta)
            li_b, lo_b = lerp_l(tb)
            add_wedge_prism(bm_lin, l0_in, l1_in, l0_out, l1_out, FLOOR_L1_Z, z_sill)
            add_wedge_prism(bm_lin, l0_in, l1_in, l0_out, l1_out, z_head, DRUM_TOP_Z - 0.04)
            add_wedge_prism(bm_lin, l0_in, li_a, l0_out, lo_a, z_sill, z_head)
            add_wedge_prism(bm_lin, li_b, l1_in, lo_b, l1_out, z_sill, z_head)
            # Dark anodized armored window surround bezel + central vertical mullion + strictly planar glass!
            gm_a = pi_a.lerp(po_a, 0.50)
            gm_b = pi_b.lerp(po_b, 0.50)
            gm_c = gm_a.lerp(gm_b, 0.50)
            out_n = Vector((math.cos(am), math.sin(am), 0.0))
            tang = (gm_b - gm_a).normalized()
            add_beam(bm_dark, gm_a + Z_AXIS * z_sill, gm_b + Z_AXIS * z_sill, 0.52, 0.12, up_hint=out_n)
            add_beam(bm_dark, gm_a + Z_AXIS * z_head, gm_b + Z_AXIS * z_head, 0.52, 0.12, up_hint=out_n)
            add_beam(bm_dark, gm_a + Z_AXIS * z_sill, gm_a + Z_AXIS * z_head, 0.12, 0.52, up_hint=out_n)
            add_beam(bm_dark, gm_b + Z_AXIS * z_sill, gm_b + Z_AXIS * z_head, 0.12, 0.52, up_hint=out_n)
            add_beam(bm_dark, gm_c + Z_AXIS * z_sill, gm_c + Z_AXIS * z_head, 0.09, 0.24, up_hint=out_n)
            # Subtle armored brow visor hood above each lower slit window
            brow_a = po_a + out_n * 0.24 + Z_AXIS * (z_head + 0.06)
            brow_b = po_b + out_n * 0.24 + Z_AXIS * (z_head + 0.06)
            add_beam(bm_dark, brow_a, brow_b, 0.54, 0.10, up_hint=Z_AXIS)
            add_beam(bm_amb, brow_a - out_n * 0.06 - Z_AXIS * 0.06, brow_b - out_n * 0.06 - Z_AXIS * 0.06, 0.05, 0.035, up_hint=Z_AXIS)
            # 2 strictly planar glass quads (vertical edges parallel -> 0.0000 mm warp!)
            for ga, gb in ((gm_a + tang * 0.04, gm_c - tang * 0.03), (gm_c + tang * 0.03, gm_b - tang * 0.04)):
                bm_gl.faces.new((
                    bm_gl.verts.new(ga + Z_AXIS * (z_sill + 0.04)),
                    bm_gl.verts.new(gb + Z_AXIS * (z_sill + 0.04)),
                    bm_gl.verts.new(gb + Z_AXIS * (z_head - 0.04)),
                    bm_gl.verts.new(ga + Z_AXIS * (z_head - 0.04)),
                ))
        else:
            # Solid Armored Titanium Facet (with subtle exterior recessed armor seam + gold-MLI thermal bay!)
            add_wedge_prism(bm_hull, p0_in, p1_in, p0_out, p1_out, FLOOR_L1_Z, DRUM_TOP_Z)
            add_wedge_prism(bm_lin, l0_in, l1_in, l0_out, l1_out, FLOOR_L1_Z, DRUM_TOP_Z - 0.04)
            # Exterior gold-MLI thermal insulation pocket framed by dark titanium molding on blind panels
            out_n = Vector((math.cos(am), math.sin(am), 0.0))
            mid_xy = 0.5 * (p0_out + p1_out)
            rot_f = Matrix.Rotation(am, 4, "Z")
            add_box(bm_dark, mid_xy + out_n * 0.04 + Z_AXIS * 2.95, (0.12, 2.40, 1.45), rot=rot_f)
            add_box(bm_mli,  mid_xy + out_n * 0.08 + Z_AXIS * 2.95, (0.06, 2.08, 1.15), rot=rot_f)
            # Exterior stainless vertical conduit risers
            for sy in (-1.38, +1.38):
                cp = mid_xy + Vector((-math.sin(am) * sy, math.cos(am) * sy, 0.0)) + out_n * 0.12
                add_tube_segment(bm_st, cp + Z_AXIS * 1.15, cp + Z_AXIS * 4.35, 0.055, segs=8)

        # 3. Sintered Lunar Regolith Sloped Radiation Blast Skirt on all non-collar/non-SAS facets!
        if k not in (0, 12):
            r_sk_bot = 13.72
            r_sk_top = 12.62
            z_sk_top = 1.62 if k in LOWER_WINDOW_FACETS else 2.20
            sb0 = Vector((r_sk_bot * math.cos(a0), r_sk_bot * math.sin(a0), 0.000))
            sb1 = Vector((r_sk_bot * math.cos(a1), r_sk_bot * math.sin(a1), 0.000))
            st0 = Vector((r_sk_top * math.cos(a0), r_sk_top * math.sin(a0), z_sk_top))
            st1 = Vector((r_sk_top * math.cos(a1), r_sk_top * math.sin(a1), z_sk_top))
            si0 = Vector((DRUM_R_OUT * math.cos(a0), DRUM_R_OUT * math.sin(a0), 0.000))
            si1 = Vector((DRUM_R_OUT * math.cos(a1), DRUM_R_OUT * math.sin(a1), 0.000))
            sit0 = Vector((DRUM_R_OUT * math.cos(a0), DRUM_R_OUT * math.sin(a0), z_sk_top))
            sit1 = Vector((DRUM_R_OUT * math.cos(a1), DRUM_R_OUT * math.sin(a1), z_sk_top))
            # Watertight 6-face sloped radiation skirt wedge grounded at Z = 0.000!
            vb0, vb1, vi0, vi1 = bm_reg.verts.new(sb0), bm_reg.verts.new(sb1), bm_reg.verts.new(si0), bm_reg.verts.new(si1)
            vt0, vt1, vit0, vit1 = bm_reg.verts.new(st0), bm_reg.verts.new(st1), bm_reg.verts.new(sit0), bm_reg.verts.new(sit1)
            bm_reg.faces.new((vb0, vb1, vt1, vt0))      # outer sloped regolith armor
            bm_reg.faces.new((vi1, vi0, vit0, vit1))    # inner face against drum
            bm_reg.faces.new((vt0, vt1, vit1, vit0))    # top cap
            bm_reg.faces.new((vi0, vi1, vb1, vb0))      # flat base at Z = 0.000
            bm_reg.faces.new((vb1, vi1, vit1, vt1))     # right cheek
            bm_reg.faces.new((vi0, vb0, vt0, vit0))     # left cheek
            # Bolted dark-titanium retaining cap bar & glowing perimeter coolant pipe
            add_beam(bm_dark, st0, st1, 0.20, 0.14, up_hint=Z_AXIS)
            # Lower insulated coolant pipe manifold running cleanly around the skirt lip (`Z = 0.92 m`)
            pm0 = sb0.lerp(st0, 0.52) + Vector((math.cos(a0), math.sin(a0), 0.0)) * 0.14
            pm1 = sb1.lerp(st1, 0.52) + Vector((math.cos(a1), math.sin(a1), 0.0)) * 0.14
            add_tube_segment(bm_st, pm0, pm1, 0.095, segs=8)
            add_tube_segment(bm_st, pm0 + Z_AXIS * 0.24, pm1 + Z_AXIS * 0.24, 0.065, segs=8)

    # 4. 16 Heavy Bolted Structural Buttress Ribs at every vertex angle `th_k = (k - 0.5)*22.5 deg`!
    #    Sweep cleanly from grounded footing pad (`R = 13.94 m, Z = 0.000 m`) up to the geodesic ring (`Z = 4.68 m`)!
    for k in range(N_SIDES):
        ang = (k - 0.5) * (math.tau / N_SIDES)
        ca, sa = math.cos(ang), math.sin(ang)
        u_rad = Vector((ca, sa, 0.0))
        u_tan = Vector((-sa, ca, 0.0))
        rot_r = Matrix.Rotation(ang, 4, "Z")
        # Grounded armored anchor foot pad (strictly within R <= 13.96 m -> inside [-14, +14]!)
        add_box(bm_dark, u_rad * 13.30 + Z_AXIS * 0.28, (1.28, 0.56, 0.56), rot=rot_r)
        # Swept tapered buttress spine from Z = 0.000 up to Z = DRUM_TOP_Z + 0.18
        secs = []
        for z_b, r_out_b, hw_b in [
            (0.000, 13.92, 0.22),
            (1.100, 13.68, 0.21),
            (2.850, 13.10, 0.19),
            (4.350, 12.78, 0.18),
            (4.780, 12.66, 0.17),
        ]:
            r_in_b = DRUM_R_OUT - 0.18
            secs.append([
                u_rad * r_in_b - u_tan * hw_b + Z_AXIS * z_b,
                u_rad * r_out_b - u_tan * hw_b + Z_AXIS * z_b,
                u_rad * r_out_b + u_tan * hw_b + Z_AXIS * z_b,
                u_rad * r_in_b + u_tan * hw_b + Z_AXIS * z_b,
            ])
        sj.sweep(bm_dark, secs, loop=False, closed=True, cap=True)
        # Machined brushed-steel gusset splice plate + bolt bosses + vertical warm amber accent marker
        add_box(bm_st, u_rad * 13.18 + Z_AXIS * 2.55, (0.14, 0.44, 0.42), rot=rot_r)
        add_box(bm_amb, u_rad * 13.42 + Z_AXIS * 1.90, (0.06, 0.10, 1.05), rot=rot_r)
        # Base amber safety marker at foot of buttress
        add_box(bm_amb, u_rad * 13.94 + Z_AXIS * 0.22, (0.05, 0.34, 0.07), rot=rot_r)

    # 5. West (-X) Atmospheric Condenser & North (+Y) Thermal Chiller Armored Plinths
    #    Bring exact -X and +Y bounds to -14.000 m and +14.000 m with authentic Direction B hardware!
    for ang_deg, label_ang in [(180.0, math.pi), (90.0, 0.5 * math.pi)]:
        rot_p = Matrix.Rotation(label_ang, 4, "Z")
        u_r = Vector((math.cos(label_ang), math.sin(label_ang), 0.0))
        u_t = Vector((-math.sin(label_ang), math.cos(label_ang), 0.0))
        # Grounded armored utility equipment base pad reaching exact R = 14.000 m (`Z = 0.000 .. 0.48 m`)
        add_box(bm_dark, u_r * 13.28 + Z_AXIS * 0.24, (1.44, 3.20, 0.48), rot=rot_p)
        # Twin horizontal armored pressure condenser/chiller vessels + steel bands + gold-MLI end caps
        for sy in (-0.82, +0.82):
            c_v = u_r * 13.38 + u_t * sy + Z_AXIS * 0.96
            add_cylinder(bm_hull, c_v, 0.38, 0.38, 1.12, segs=12, rot=rot_p @ Matrix.Rotation(math.pi * 0.5, 4, "Y"))
            add_cylinder(bm_mli,  c_v + u_r * 0.54, 0.34, 0.24, 0.12, segs=12, rot=rot_p @ Matrix.Rotation(math.pi * 0.5, 4, "Y"))
            add_box(bm_st, c_v - Z_AXIS * 0.42, (0.86, 0.20, 0.24), rot=rot_p)
        # Central armored manifold valve housing & amber status beacon strip
        add_box(bm_dark, u_r * 13.34 + Z_AXIS * 1.15, (0.85, 0.72, 1.35), rot=rot_p)
        add_box(bm_amb,  u_r * 13.78 + Z_AXIS * 1.56, (0.05, 0.46, 0.07), rot=rot_p)
        add_box(bm_amb,  u_r * 13.98 + Z_AXIS * 0.24, (0.04, 2.20, 0.07), rot=rot_p)

    # 6. Heavy Bolted Upper Drum Cornice Compression Ring (`Z = 4.38 .. 4.74 m`) + Glowing Amber Perimeter Cove!
    add_annular_arc_slab(bm_dark, DRUM_R_IN - 0.18, DRUM_R_OUT + 0.36, 4.38, 4.74, 0.0, 360.0, segs=N_SIDES, full_ring=True)
    # Recessed warm amber perimeter light cove right under the outer ring cornice (`Z = 4.33 m`)
    for k in range(N_SIDES):
        a0, a1, am = facet_angles(k)
        p0 = Vector(((DRUM_R_OUT + 0.22) * math.cos(a0), (DRUM_R_OUT + 0.22) * math.sin(a0), 4.34))
        p1 = Vector(((DRUM_R_OUT + 0.22) * math.cos(a1), (DRUM_R_OUT + 0.22) * math.sin(a1), 4.34))
        add_beam(bm_amb, p0, p1, 0.08, 0.07, up_hint=Z_AXIS)

    for bm in (bm_hull, bm_dark, bm_reg, bm_lin, bm_st, bm_mli, bm_amb, bm_gl):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("Biodome_Armor_Drum", bm_hull, mats["armor_hull"], smooth=True, sharp_deg=34.0, uv_scale=0.35),
        hst.link_mesh("drum_buttresses_and_cornice", bm_dark, mats["armor_dark"], smooth=True, sharp_deg=34.0, uv_scale=0.45),
        hst.link_mesh("drum_regolith_skirt", bm_reg, mats["regolith"], smooth=False, uv_scale=0.32),
        hst.link_mesh("interior_drum_liner", bm_lin, mats["interior_white"], smooth=False, uv_scale=0.35),
        hst.link_mesh("drum_coolant_manifolds", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=0.90),
        hst.link_mesh("drum_gold_mli_accents", bm_mli, mats["gold_mli"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("drum_amber_coves", bm_amb, mats["led_amber"], smooth=False, uv_scale=1.0),
    ], bm_gl


# ---------------------------------------------------------------------------
# Stage 2: Soaring Faceted Strictly-Planar Geodesic Titanium & Glass Dome
#          + Central Skylight Oculus Ring & Suspended Full-Spectrum Grow Halos
# ---------------------------------------------------------------------------
def build_geodesic_dome_and_halos(mats, bm_gl: bmesh.types.BMesh):
    bm_strut = bmesh.new()
    bm_hub = bmesh.new()
    bm_st = bmesh.new()
    bm_warm = bmesh.new()
    bm_spec = bmesh.new()
    bm_amb = bmesh.new()

    # Build vertex grid: rings[ti][k] = Vector on 16-gon vertex k
    rings = []
    for z_r, rad in DOME_RINGS:
        rings.append([ring_vertex(rad, z_r, k) for k in range(N_SIDES)])

    # 1. Horizontal compression ring beams at every dome tier + bolted circular geodesic hub nodes!
    ring_sizes = [
        (0.24, 0.28),  # Ring 0 springing
        (0.20, 0.24),  # Ring 1 skywalk transom
        (0.18, 0.22),  # Ring 2 geodesic ring
        (0.17, 0.20),  # Ring 3 geodesic ring
        (0.32, 0.38),  # Ring 4 sculptural skylight oculus compression ring!
        (0.20, 0.22),  # Ring 5 oculus apex lantern collar
    ]
    for ti, pts in enumerate(rings):
        bw, bh = ring_sizes[ti]
        for k in range(N_SIDES):
            kn = (k + 1) % N_SIDES
            p0, p1 = pts[k], pts[kn]
            mid = 0.5 * (p0 + p1)
            out_h = Vector((mid.x, mid.y, 0.35 * max(0.0, mid.z - 4.5))).normalized()
            add_beam(bm_strut, p0, p1, bw, bh, up_hint=out_h)
            # Bolted circular dark-titanium geodesic node hub at every vertex!
            node_n = Vector((p0.x, p0.y, max(0.2, (p0.z - 3.5) * 0.85))).normalized()
            q_n = node_n.to_track_quat("Z", "X").to_matrix().to_4x4()
            hub_r = 0.34 if ti == 4 else (0.26 if ti in (0, 1) else 0.22)
            add_cylinder(bm_hub, p0, hub_r, hub_r * 0.90, bh + 0.08, segs=10, rot=q_n)

    # 2. Meridian ribs + Geodesic triangulated diagonal struts + Strictly Planar Glass Panes!
    #    - Tier 0->1 (`Z = 4.60..7.65`): 16 wide unobstructed strictly planar trapezoidal cathedral panes!
    #    - Tiers 1->2, 2->3, 3->4 (`Z = 7.65..15.55`): TRUE TRIANGULATED GEODESIC PANES (alternating
    #      diagonal titanium struts creating crisp triangular facets -> 0.0000 mm warp guaranteed!)
    #    - Tier 4->5 (`Z = 15.55..16.55`): 16 strictly planar skylight oculus lantern quads!
    for ti in range(len(rings) - 1):
        r_lo, r_hi = rings[ti], rings[ti + 1]
        is_geodesic = ti in (1, 2, 3)
        rib_w = 0.22 if ti == 0 else (0.16 if is_geodesic else 0.14)
        rib_h = 0.26 if ti == 0 else (0.20 if is_geodesic else 0.18)

        for k in range(N_SIDES):
            kn = (k + 1) % N_SIDES
            p0, p1 = r_lo[k], r_lo[kn]
            p2, p3 = r_hi[kn], r_hi[k]
            # Primary meridian rib `p0 -> p3`
            mid_m = 0.5 * (p0 + p3)
            out_m = Vector((mid_m.x, mid_m.y, max(0.2, mid_m.z - 4.0))).normalized()
            add_beam(bm_strut, p0, p3, rib_w, rib_h, up_hint=out_m)

            # Slight inward offset so glass pane edges seat neatly inside titanium mullions
            # (keeps every pane mathematically 100.0000% planar!)
            if is_geodesic:
                # Alternating chevron geodesic diagonal strut -> unmistakable triangulated geodesic dome!
                diag_flip = ((k + ti) % 2 == 0)
                da, db = (p0, p2) if diag_flip else (p1, p3)
                mid_d = 0.5 * (da + db)
                out_d = Vector((mid_d.x, mid_d.y, max(0.2, mid_d.z - 4.0))).normalized()
                add_beam(bm_strut, da, db, 0.12, 0.16, up_hint=out_d)
                # 2 strictly planar triangular geodesic glass panes (every triangle is exact 0.0000 mm warp!)
                if diag_flip:
                    bm_gl.faces.new((bm_gl.verts.new(p0), bm_gl.verts.new(p1), bm_gl.verts.new(p2)))
                    bm_gl.faces.new((bm_gl.verts.new(p0), bm_gl.verts.new(p2), bm_gl.verts.new(p3)))
                else:
                    bm_gl.faces.new((bm_gl.verts.new(p0), bm_gl.verts.new(p1), bm_gl.verts.new(p3)))
                    bm_gl.faces.new((bm_gl.verts.new(p1), bm_gl.verts.new(p2), bm_gl.verts.new(p3)))
            else:
                # Strictly planar trapezoidal glass quad (`p1-p0` || `p2-p3` -> mathematically 0.0000 mm warp!)
                bm_gl.faces.new((
                    bm_gl.verts.new(p0),
                    bm_gl.verts.new(p1),
                    bm_gl.verts.new(p2),
                    bm_gl.verts.new(p3),
                ))

            # Glowing exterior amber rib markers on the 4 cardinal ribs (tier 0->2) for iconic night silhouette!
            if ti in (0, 1) and (k % 4 == 0):
                a_out = out_m * (0.5 * rib_h + 0.03)
                add_beam(bm_amb, p0.lerp(p3, 0.12) + a_out, p0.lerp(p3, 0.88) + a_out, 0.055, 0.04, up_hint=out_m)

    # 3. Sculptural Central Skylight Oculus Compression Ring (`Z = 15.40..16.75 m`) & Crown Finial (`Z = 17.000 m`)
    add_ring_tube(bm_hub, Vector((0.0, 0.0, 15.55)), Z_AXIS, 3.68, 4.32, 0.44, segs=32)
    add_ring_tube(bm_warm, Vector((0.0, 0.0, 15.32)), Z_AXIS, 3.78, 4.02, 0.07, segs=32)  # Inner oculus halo LED!
    # 16 radial aerodynamic skylight fin gussets around the oculus lantern collar
    for k in range(N_SIDES):
        ang = k * (math.tau / N_SIDES)
        u_r = Vector((math.cos(ang), math.sin(ang), 0.0))
        add_beam(bm_hub, u_r * 4.25 + Z_AXIS * 15.72, u_r * 1.65 + Z_AXIS * 16.65, 0.14, 0.26, up_hint=Z_AXIS)
    # Apex glazed skylight cap (`R = 1.65 m` at `Z = 16.55 m` -> central armored sensor hub `R = 0.55 m` at `Z = 16.75 m`)
    for k in range(N_SIDES):
        kn = (k + 1) % N_SIDES
        a0 = (k - 0.5) * (math.tau / N_SIDES)
        a1 = (kn - 0.5) * (math.tau / N_SIDES)
        q0 = Vector((1.65 * math.cos(a0), 1.65 * math.sin(a0), 16.55))
        q1 = Vector((1.65 * math.cos(a1), 1.65 * math.sin(a1), 16.55))
        q2 = Vector((0.55 * math.cos(a1), 0.55 * math.sin(a1), 16.76))
        q3 = Vector((0.55 * math.cos(a0), 0.55 * math.sin(a0), 16.76))
        bm_gl.faces.new((bm_gl.verts.new(q0), bm_gl.verts.new(q1), bm_gl.verts.new(q2), bm_gl.verts.new(q3)))
    # Central armored apex cap & atmospheric navigation beacon finial hitting EXACT `Z = 17.000 m`!
    add_cylinder(bm_hub, (0.0, 0.0, 16.74), 0.68, 0.52, 0.24, segs=16)
    add_cylinder(bm_st,  (0.0, 0.0, 16.90), 0.16, 0.10, 0.14, segs=12)
    add_cylinder(bm_amb, (0.0, 0.0, 16.96), 0.14, 0.11, 0.08, segs=12)  # Top = 17.000 m EXACT!

    # 4. Suspended Warm Full-Spectrum Botanical Grow-Light Halos!
    #    Two dramatic concentric glowing aerospace rings suspended cleanly under the geodesic oculus!
    #    - Upper Canopy Halo (`R = 5.50 m, Z = 12.65 m`)
    #    - Lower Forest Core Halo (`R = 3.15 m, Z = 9.95 m`)
    for r_halo, z_halo, z_anch, r_anch, n_cables, has_spec in [
        (5.50, 12.65, 15.48, 4.00, 8, True),
        (3.15,  9.95, 12.65, 5.45, 6, False),
    ]:
        # Sleek brushed-steel ring housing + warm full-spectrum downward/inward LED diffuser ring
        add_ring_tube(bm_st,   Vector((0.0, 0.0, z_halo + 0.08)), Z_AXIS, r_halo - 0.18, r_halo + 0.18, 0.14, segs=32)
        add_ring_tube(bm_warm, Vector((0.0, 0.0, z_halo - 0.02)), Z_AXIS, r_halo - 0.14, r_halo + 0.14, 0.07, segs=32)
        if has_spec:
            add_ring_tube(bm_spec, Vector((0.0, 0.0, z_halo + 0.02)), Z_AXIS, r_halo - 0.22, r_halo - 0.15, 0.05, segs=32)
        # Crisp stainless steel tension suspension cables anchoring up to the oculus ring
        for c in range(n_cables):
            ang = math.tau * c / n_cables + 0.22
            p_lo = Vector((r_halo * math.cos(ang), r_halo * math.sin(ang), z_halo + 0.14))
            p_hi = Vector((r_anch * math.cos(ang), r_anch * math.sin(ang), z_anch))
            add_tube_segment(bm_st, p_lo, p_hi, 0.018, segs=6)

    for bm in (bm_strut, bm_hub, bm_st, bm_warm, bm_spec, bm_amb):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("geodesic_dome_struts", bm_strut, mats["armor_hull"], smooth=True, sharp_deg=34.0, uv_scale=0.50),
        hst.link_mesh("geodesic_dome_hubs_oculus", bm_hub, mats["armor_dark"], smooth=True, sharp_deg=34.0, uv_scale=0.55),
        hst.link_mesh("grow_halo_hardware", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("grow_halo_leds_warm", bm_warm, mats["led_grow_warm"], smooth=False, uv_scale=1.0),
        hst.link_mesh("grow_halo_leds_spectrum", bm_spec, mats["led_grow_spectrum"], smooth=False, uv_scale=1.0),
        hst.link_mesh("dome_beacon_leds_amber", bm_amb, mats["led_amber"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 3: Synchronized +X Pressurized Docking Collar (100% Enclosed Dark Steel!)
# ---------------------------------------------------------------------------
def build_east_docking_collar(mats):
    bm_dark = bmesh.new()
    bm_st = bmesh.new()
    bm_lin = bmesh.new()
    bm_fl = bmesh.new()
    bm_amb = bmesh.new()
    bm_hy = bmesh.new()
    bm_hb = bmesh.new()

    c_yz = Vector((0.0, COLLAR_Y, COLLAR_Z_CENTER))
    x_deep = 10.65                 # Deeply embedded inside the lower titanium drum (ZERO gap!)
    x_face = COLLAR_RING_FACE_X    # +12.960 m mating gasket face (tube enters to +12.910 m!)
    x_tip = TARGET_X_MAX           # +14.000 m exact outer dark-steel shroud tip!

    # 1. 100% Enclosed Heavy Dark-Steel Outer Cylindrical Collar Barrel (`x = +10.65 .. +12.96 m`, R_sleeve = 2.15 m)
    #    Completely wraps the bore so ZERO interior white liner can EVER peek outside (fixes #218!)
    add_ring_tube(
        bm_dark,
        Vector((0.5 * (x_deep + x_face), COLLAR_Y, COLLAR_Z_CENTER)),
        Vector((1.0, 0.0, 0.0)),
        COLLAR_R_BORE + 0.08, COLLAR_R_SLEEVE, x_face - x_deep, segs=32,
    )
    # 2. Receiving Dark-Steel Telescoping Shroud (`x = +12.92 .. +14.000 m`, R_recv = 2.04 .. R_sleeve = 2.15 m)
    #    Sleeves cleanly OVER lunar_tube (`R_ext = 1.985 m`, tip at +12.910 m -> 1.09 m overlap, ZERO starlight gap!)
    add_ring_tube(
        bm_dark,
        Vector((0.5 * (x_face - 0.04 + x_tip), COLLAR_Y, COLLAR_Z_CENTER)),
        Vector((1.0, 0.0, 0.0)),
        COLLAR_R_RECV, COLLAR_R_SLEEVE, x_tip - (x_face - 0.04), segs=32,
    )
    # 3. Heavy Bolted Exterior Flange Rings (`R_flange = 2.30 m`) at x = +12.35, +12.96, and +13.88 m!
    for xf, fl_len in ((12.36, 0.22), (12.96, 0.20), (13.89, 0.22)):
        add_ring_tube(
            bm_dark,
            Vector((xf, COLLAR_Y, COLLAR_Z_CENTER)),
            Vector((1.0, 0.0, 0.0)),
            COLLAR_R_SLEEVE - 0.02, COLLAR_R_FLANGE, fl_len, segs=32,
        )
    # Brushed steel machined gasket face & 16 perimeter clamping bolts
    add_ring_tube(
        bm_st,
        Vector((x_face, COLLAR_Y, COLLAR_Z_CENTER)),
        Vector((1.0, 0.0, 0.0)),
        COLLAR_R_BORE, COLLAR_R_RECV + 0.02, 0.08, segs=32,
    )
    for k in range(16):
        ang = math.tau * k / 16.0
        by = COLLAR_Y + (COLLAR_R_FLANGE - 0.07) * math.cos(ang)
        bz = COLLAR_Z_CENTER + (COLLAR_R_FLANGE - 0.07) * math.sin(ang)
        if bz > 0.35:
            add_cylinder(
                bm_st, (13.90, by, bz), 0.045, 0.045, 0.16, segs=6,
                rot=Matrix.Rotation(math.pi * 0.5, 4, "Y"),
            )

    # 4. Grounded Armored Collar Cradle Pier (`Z = 0.000 .. 0.760 m`, flush under collar to x = +13.96 m!)
    add_box(bm_dark, (12.40, COLLAR_Y, 0.380), (3.10, 3.60, 0.760))
    # Armored collar crown fairing bridging `Z = 4.50..4.85 m` smoothly into the drum cornice
    add_box(bm_dark, (12.20, COLLAR_Y, 4.62), (1.85, 3.90, 0.46))

    # 5. Luminous Low-Metallic Interior Collar Bore Liner (strictly INSIDE `R <= 1.77 m < R_sleeve = 2.15 m`!)
    #    Open walk-through curved upper arch (`R_in = 1.70 m`, `R_out = 1.77 m`, `x = +11.42 .. +12.92 m`)
    n_cb = 20
    ang_lo = math.atan2(FLOOR_L1_Z - COLLAR_Z_CENTER, COLLAR_WALK_HALF_W)  # ~ -57.2 deg
    ang_hi = math.pi - ang_lo
    cb_secs = []
    for xv in (11.42, 12.18, 12.92):
        in_p, out_p = [], []
        for k in range(n_cb + 1):
            a = ang_lo + (ang_hi - ang_lo) * (k / n_cb)
            ca, sa = math.cos(a), math.sin(a)
            in_p.append(Vector((xv, COLLAR_Y + COLLAR_R_BORE * ca, COLLAR_Z_CENTER + COLLAR_R_BORE * sa)))
            out_p.append(Vector((xv, COLLAR_Y + (COLLAR_R_BORE + 0.07) * ca, COLLAR_Z_CENTER + (COLLAR_R_BORE + 0.07) * sa)))
        cb_secs.append(in_p + list(reversed(out_p)))
    sj.sweep(bm_lin, cb_secs, loop=False, closed=True, cap=True)

    # 6. Seamless Flat Collar Walkway Deck (`Z = 0.760 m`, `Y in [-1.14, +1.14]`, `x = +11.30 .. +13.08 m`!)
    add_box(bm_fl, (12.19, COLLAR_Y, FLOOR_L1_Z - 0.14), (1.78, 2.28, 0.28))
    # Sloped lower kick-walls matching lunar_tube #193 seamlessly (`(+-1.12, 0.76) -> (+-1.56, 1.76)`)
    for sy in (-1.0, +1.0):
        kw_secs = []
        for xv in (11.42, 12.92):
            kw_secs.append([
                Vector((xv, sy * 1.12, FLOOR_L1_Z)),
                Vector((xv, sy * 1.24, FLOOR_L1_Z)),
                Vector((xv, sy * 1.68, 1.76)),
                Vector((xv, sy * 1.56, 1.76)),
            ])
        sj.sweep(bm_dark, kw_secs, loop=False, closed=True, cap=True)
        # Warm amber docking guide LED strips along collar deck edge & interior collar arch
        add_box(bm_amb, (12.18, sy * 1.09, FLOOR_L1_Z + 0.025), (1.50, 0.04, 0.035))
        # Exterior amber guidance markers flanking outer collar flange
        add_box(bm_amb, (13.94, sy * 2.24, COLLAR_Z_CENTER), (0.08, 0.08, 1.15))

    # 7. Interior Collar Door Jamb Frame & Yellow/Black Safety Striping at `x = COLLAR_DOOR_X = +12.25 m`
    for sy in (-1.0, +1.0):
        add_box(bm_dark, (COLLAR_DOOR_X, sy * 1.22, FLOOR_L1_Z + 0.5 * DOOR_HEIGHT_M), (0.28, 0.24, DOOR_HEIGHT_M + 0.12))
        for k in range(7):
            mat_b = bm_hy if (k % 2 == 0) else bm_hb
            add_box(mat_b, (COLLAR_DOOR_X - 0.14, sy * 1.20, FLOOR_L1_Z + 0.18 + k * 0.31), (0.04, 0.18, 0.28))
    add_box(bm_dark, (COLLAR_DOOR_X, COLLAR_Y, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.14), (0.30, 2.66, 0.24))
    add_box(bm_amb,  (COLLAR_DOOR_X - 0.15, COLLAR_Y, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.14), (0.04, 1.85, 0.055))
    add_box(bm_st,   (COLLAR_DOOR_X, COLLAR_Y, FLOOR_L1_Z + 0.005), (0.26, 2.22, 0.012))  # Flush wear threshold!

    # Interior collar ceiling warm LED strip
    add_box(bm_amb, (12.18, COLLAR_Y, COLLAR_Z_CENTER + COLLAR_R_BORE - 0.06), (1.42, 0.22, 0.04))

    for bm in (bm_dark, bm_st, bm_lin, bm_fl, bm_amb, bm_hy, bm_hb):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("docking_collar_east_shell", bm_dark, mats["armor_dark"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("docking_collar_east_hardware", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("docking_collar_east_liner", bm_lin, mats["interior_white"], smooth=True, sharp_deg=38.0, uv_scale=0.45),
        hst.link_mesh("docking_collar_east_deck", bm_fl, mats["deck_slate"], smooth=False, uv_scale=0.45),
        hst.link_mesh("docking_collar_east_leds", bm_amb, mats["led_amber"], smooth=False, uv_scale=1.0),
        hst.link_mesh("docking_collar_hazard_y", bm_hy, mats["hazard_yellow"], smooth=False, uv_scale=1.0),
        hst.link_mesh("docking_collar_hazard_b", bm_hb, mats["hazard_black"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Mandatory TRUE 2-Door Pressurized EVA / Quarantine Airlock (SAS)
#          on -Y (Exterior EVA Ramp -> Door #1 -> 2.55 m SAS Chamber -> Door #2)
# ---------------------------------------------------------------------------
def build_front_eva_sas(mats):
    bm_dark = bmesh.new()
    bm_lin = bmesh.new()
    bm_fl = bmesh.new()
    bm_st = bmesh.new()
    bm_mli = bmesh.new()
    bm_amb = bmesh.new()
    bm_warm = bmesh.new()
    bm_cyan = bmesh.new()
    bm_hy = bmesh.new()
    bm_hb = bmesh.new()
    bm_scr = bmesh.new()
    bm_srv = bmesh.new()

    cx = SAS_CX
    y_out = SAS_OUTER_Y    # -11.750 m (Door #1 outer spoked vault hatch)
    y_in = SAS_INNER_Y     # -9.200 m  (Door #2 inner glazed sliding door)
    y_mid = 0.5 * (y_out + y_in)   # -10.475 m
    sas_len = abs(y_in - y_out)    # 2.550 m
    y_portal = SAS_LANDING_Y       # -11.950 m outer face of hazard portal bezel

    # 1. Grounded Foundation Block beneath SAS Chamber (`Z = 0.000 .. FLOOR_L1_Z = 0.760 m`)
    add_box(bm_dark, (cx, 0.5 * (y_portal + y_in), 0.5 * FLOOR_L1_Z), (3.80, abs(y_in - y_portal) + 0.20, FLOOR_L1_Z))

    # 2. Smooth Walkable Exterior Armored EVA Ramp (`Y = -14.000 -> -11.950 m`, `Z = 0.000 -> 0.760 m`, width = 2.48 m!)
    rx0, rx1 = cx - 1.24, cx + 1.24
    ramp_yz = [(SAS_RAMP_Y0, 0.000), (y_portal, 0.000), (y_portal, FLOOR_L1_Z), (SAS_RAMP_Y0, 0.020)]
    vl = [bm_fl.verts.new((rx0, y, z)) for y, z in ramp_yz]
    vr = [bm_fl.verts.new((rx1, y, z)) for y, z in ramp_yz]
    for i in range(4):
        j = (i + 1) % 4
        bm_fl.faces.new((vl[i], vl[j], vr[j], vr[i]))
    bm_fl.faces.new(list(reversed(vl)))
    bm_fl.faces.new(vr)
    # Side armored ramp curbs + glowing warm amber guidance strips + steel handrails
    for sx in (-1.0, +1.0):
        # Tapered ramp curb cheek
        c_pts = [(SAS_RAMP_Y0, 0.000), (y_portal, 0.000), (y_portal, FLOOR_L1_Z + 0.16), (SAS_RAMP_Y0, 0.14)]
        cxa, cxb = cx + sx * 1.24, cx + sx * 1.48
        if sx < 0:
            cxa, cxb = cxb, cxa
        cl = [bm_dark.verts.new((cxa, y, z)) for y, z in c_pts]
        cr = [bm_dark.verts.new((cxb, y, z)) for y, z in c_pts]
        for i in range(4):
            j = (i + 1) % 4
            bm_dark.faces.new((cl[i], cl[j], cr[j], cr[i]))
        bm_dark.faces.new(list(reversed(cl)))
        bm_dark.faces.new(cr)
        add_beam(
            bm_amb,
            Vector((cx + sx * 1.24, SAS_RAMP_Y0 + 0.10, 0.12)),
            Vector((cx + sx * 1.24, y_portal - 0.05, FLOOR_L1_Z + 0.09)),
            0.045, 0.045, up_hint=Z_AXIS,
        )
        # Exterior brushed stainless EVA ramp handrails
        add_tube_segment(bm_st, Vector((cx + sx * 1.36, SAS_RAMP_Y0 + 0.16, 0.08)), Vector((cx + sx * 1.36, SAS_RAMP_Y0 + 0.16, 1.02)), 0.025, segs=8)
        add_tube_segment(bm_st, Vector((cx + sx * 1.36, y_portal - 0.12, FLOOR_L1_Z + 0.08)), Vector((cx + sx * 1.36, y_portal - 0.12, FLOOR_L1_Z + 0.96)), 0.025, segs=8)
        add_tube_segment(bm_st, Vector((cx + sx * 1.36, SAS_RAMP_Y0 + 0.16, 1.00)), Vector((cx + sx * 1.36, y_portal - 0.12, FLOOR_L1_Z + 0.94)), 0.028, segs=8)

    # 3. Enclosed Armored SAS Chamber Shell (Watertight Solid Walls + Ceiling -> 100% Verified DX12 Inward Normals!)
    #    Clear interior: X in [-1.45, +1.45] (2.90 m), Y in [-11.75, -9.20] (2.55 m), Z in [0.760, 3.320] (2.56 m)
    #    Open-frame SAS floor strictly on exposed walkable floor strips around the recessed `1.52 x 1.60 m` dust-trap pit
    #    (`X in [-0.76, +0.76], Y in [-11.28, -9.68]`), clear of East EVA suit lockers (X>=+1.18) & steel door thresholds!
    add_box(bm_fl, (cx - 0.13, -11.44, FLOOR_L1_Z - 0.08), (2.58, 0.32, 0.16))  # South exposed strip (-11.60..-11.28)
    add_box(bm_fl, (cx - 0.13,  -9.52, FLOOR_L1_Z - 0.08), (2.58, 0.32, 0.16))  # North exposed strip (-9.68..-9.36)
    add_box(bm_fl, (-1.09, y_mid, FLOOR_L1_Z - 0.08), (0.66, 1.62, 0.16))       # West exposed deck (-1.42..-0.76)
    add_box(bm_fl, (+0.96, y_mid, FLOOR_L1_Z - 0.08), (0.40, 1.62, 0.16))       # East exposed deck (+0.76..+1.16)
    add_box(bm_fl, (cx, -11.925, FLOOR_L1_Z - 0.08), (2.56, 0.05, 0.16))        # Exterior ramp top sill lip
    # Left (-X) & Right (+X) armored side walls + low-metallic warm-white interior SAS wall liner
    for sx in (-1.0, +1.0):
        add_box(bm_dark, (cx + sx * 1.72, y_mid, 2.15), (0.42, sas_len + 0.56, 2.86))
        add_box(bm_lin,  (cx + sx * 1.48, y_mid, 2.04), (0.08, sas_len + 0.04, 2.56))
    # Solid SAS ceiling slab (`Z = 3.320 .. 3.420 m`, trimmed strictly between outer lintel Y=-11.54 & inner transom Y=-9.36!)
    add_box(bm_lin,  (cx, -10.45, SAS_CEIL_Z + 0.05), (2.86, 2.18, 0.10))
    add_box(bm_dark, (cx, y_mid, SAS_CEIL_Z + 0.25), (3.88, sas_len + 0.62, 0.24))
    # Sculpted vaulted exterior EVA portal armor hood + rooftop amber warning beacon (`Y = -12.12 .. -11.40`)
    hood_secs = []
    for yh in (y_portal - 0.14, y_out + 0.45):
        ring_h = []
        for k in range(11):
            a = math.pi * (1.0 - k / 10.0)
            ring_h.append(Vector((cx + 2.08 * math.cos(a), yh, 3.25 + 0.92 * math.sin(a))))
        for k in range(11):
            a = math.pi * (k / 10.0)
            ring_h.append(Vector((cx + 1.54 * math.cos(a), yh, 3.25 + 0.45 * math.sin(a))))
        hood_secs.append(ring_h)
    sj.sweep(bm_dark, hood_secs, loop=False, closed=True, cap=True)
    # Rooftop EVA airlock amber beacon pedestal & strobe lens
    add_cylinder(bm_dark, (cx, y_portal + 0.12, 4.24), 0.22, 0.18, 0.16, segs=12)
    add_cylinder(bm_amb,  (cx, y_portal + 0.12, 4.40), 0.16, 0.14, 0.18, segs=12)

    # 4. Outer -Y EVA Portal Jambs, Yellow/Black Hazard Chevron Arch & Vertical Amber Guidance Bars
    for sx in (-1.0, +1.0):
        add_box(bm_dark, (cx + sx * 1.28, y_out - 0.08, FLOOR_L1_Z + 0.5 * DOOR_HEIGHT_M), (0.44, 0.40, DOOR_HEIGHT_M + 0.12))
        for k in range(8):
            mat_b = bm_hy if (k % 2 == 0) else bm_hb
            add_box(mat_b, (cx + sx * 1.26, y_portal - 0.05, FLOOR_L1_Z + 0.14 + k * 0.29), (0.26, 0.09, 0.27))
        # Twin vertical amber LED guidance columns flanking the outer hatch
        add_box(bm_dark, (cx + sx * 1.72, y_portal - 0.04, FLOOR_L1_Z + 1.20), (0.26, 0.14, 2.06))
        add_box(bm_amb,  (cx + sx * 1.72, y_portal - 0.09, FLOOR_L1_Z + 1.20), (0.12, 0.05, 1.88))
    # Top hazard chevron lintel
    add_box(bm_dark, (cx, y_out - 0.08, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.16), (2.96, 0.42, 0.34))
    for k in range(9):
        mat_b = bm_hy if (k % 2 == 0) else bm_hb
        add_box(mat_b, (cx - 1.12 + k * 0.28, y_portal - 0.05, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.14), (0.26, 0.09, 0.24))

    # 5. Inner SAS Bulkhead Wall (`Y = SAS_INNER_Y = -9.200 m`) with Enclosed Sliding Door Pocket (`+X` side!)
    #    `biodome_airlock_inner` slides +2.18 m along +X into `X in [+1.06, +3.36]`!
    add_box(bm_lin,  (cx - 1.32, y_in, 2.04), (0.54, 0.30, 2.56))  # West jamb pier
    add_box(bm_lin,  (cx + 2.26, y_in, 2.04), (2.40, 0.34, 2.56))  # Enclosed sliding door pocket wall!
    add_box(bm_dark, (cx + 2.26, y_in - 0.02, 3.38), (2.44, 0.40, 0.16))  # Top pocket cornice
    add_box(bm_lin,  (cx + 0.94, y_in, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.22), (4.92, 0.32, 0.44))  # Inner transom
    add_box(bm_dark, (cx, y_in, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.05), (2.34, 0.36, 0.10))
    add_box(bm_cyan, (cx, y_in + 0.18, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.14), (1.76, 0.04, 0.055))  # Cyan bio-seal header!
    # Flush brushed-steel threshold wear plates under BOTH SAS doors
    add_box(bm_st, (cx, y_out, FLOOR_L1_Z + 0.005), (2.14, 0.30, 0.012))
    add_box(bm_st, (cx, y_in,  FLOOR_L1_Z + 0.005), (2.14, 0.30, 0.012))

    # 6. SHOWCASE SAS INTERIOR HARDWARE (Dust-Trap Grate, Twin EVA Suit Lockers, Decon Mist Ring, O2 Panel!)
    # (a) Recessed Lunar Dust-Trap Floor Grating (`X in [-0.76, +0.76], Y in [-11.28, -9.68]`) seated cleanly in open pit!
    add_box(bm_hb, (cx, y_mid, FLOOR_L1_Z - 0.025), (1.52, 1.60, 0.024))
    for k in range(11):
        yg = -11.20 + k * 0.145
        add_box(bm_st, (cx, yg, FLOOR_L1_Z - 0.002), (1.48, 0.045, 0.012))
    for sx in (-1.0, +1.0):
        add_box(bm_hy, (cx + sx * 0.76, y_mid, FLOOR_L1_Z + 0.003), (0.04, 1.60, 0.006))
    add_box(bm_amb, (-1.40, y_mid, FLOOR_L1_Z + 0.025), (0.035, 1.72, 0.035))
    add_box(bm_amb, (+1.15, y_mid, FLOOR_L1_Z + 0.025), (0.035, 1.72, 0.035))

    # (b) Twin Recessed EVA Suit Lockers on EAST SAS Wall (`X = +1.18 .. +1.44`, 100% clear of West-swinging outer hatch!)
    for ly in (-11.08, -10.28):
        add_box(bm_dark, (+1.32, ly, FLOOR_L1_Z + 1.08), (0.26, 0.72, 2.16))
        add_box(bm_lin,  (+1.26, ly, FLOOR_L1_Z + 1.08), (0.14, 0.60, 1.98))
        # Helmet stowage shelf + spherical pressurized EVA helmet & gold-MLI sun visor
        add_box(bm_st, (+1.26, ly, FLOOR_L1_Z + 1.66), (0.18, 0.58, 0.04))
        add_cylinder(bm_lin, (+1.24, ly, FLOOR_L1_Z + 1.82), 0.14, 0.12, 0.28, segs=12)
        add_box(bm_mli, (+1.13, ly, FLOOR_L1_Z + 1.83), (0.06, 0.18, 0.14))
        # Stowed PLSS life-support backpack + gold-MLI thermal panel + boot cradle + warm locker LED
        add_box(bm_st,   (+1.27, ly, FLOOR_L1_Z + 1.15), (0.12, 0.34, 0.56))
        add_box(bm_mli,  (+1.20, ly, FLOOR_L1_Z + 1.15), (0.04, 0.22, 0.36))
        add_box(bm_dark, (+1.26, ly, FLOOR_L1_Z + 0.22), (0.20, 0.52, 0.14))
        add_box(bm_warm, (+1.17, ly, FLOOR_L1_Z + 2.08), (0.03, 0.50, 0.035))

    # (c) O2 / N2 Equalization Manifold, Decon Control Service Panel & Glowing Cyan/Amber Pressure Cycle Screen!
    #     Mounted cleanly on East wall right beside inner door (`Y = -9.58`, facing `-X` into SAS!)
    for py_r in (-11.52, -9.62):
        add_tube_segment(bm_st,  Vector((+1.36, py_r, FLOOR_L1_Z + 0.12)), Vector((+1.36, py_r, 3.05)), 0.046, segs=10)
        add_tube_segment(bm_mli, Vector((+1.36, py_r, 1.68)), Vector((+1.36, py_r, 2.04)), 0.058, segs=10)
    add_tube_segment(bm_st, Vector((+1.36, -11.55, 2.96)), Vector((+1.36, -9.58, 2.96)), 0.048, segs=10)
    add_tube_segment(bm_st, Vector((-1.36, -11.55, 2.96)), Vector((-1.36, -9.58, 2.96)), 0.048, segs=10)
    # Valve manifold box + service panel + safety-yellow purge handwheel
    add_box(bm_dark, (+1.32, -9.58, FLOOR_L1_Z + 0.58), (0.20, 0.46, 0.68))
    add_box(bm_srv,  (+1.21, -9.58, FLOOR_L1_Z + 0.58), (0.04, 0.36, 0.54))
    add_ring_tube(bm_hy, Vector((+1.16, -9.58, FLOOR_L1_Z + 0.58)), Vector((1.0, 0.0, 0.0)), 0.08, 0.11, 0.025, segs=12)
    # Glowing cyan/amber pressure cycle display (`control_screen` role=20!)
    add_box(bm_dark, (+1.34, -9.58, FLOOR_L1_Z + 1.28), (0.12, 0.54, 0.42))
    add_box(bm_amb,  (+1.27, -9.58, FLOOR_L1_Z + 1.52), (0.03, 0.46, 0.035))
    add_uv_quad(
        bm_scr,
        Vector((+1.26, -9.35, FLOOR_L1_Z + 1.11)),
        Vector((+1.26, -9.81, FLOOR_L1_Z + 1.11)),
        Vector((+1.26, -9.81, FLOOR_L1_Z + 1.45)),
        Vector((+1.26, -9.35, FLOOR_L1_Z + 1.45)),
    )
    # Mirror quarantine/pressure cycle telemetry monitor on biodome interior bulkhead (`Y = -8.98`, facing `+Y`!)
    add_box(bm_dark, (+1.65, y_in + 0.20, FLOOR_L1_Z + 1.38), (0.58, 0.10, 0.42))
    add_box(bm_cyan, (+1.65, y_in + 0.25, FLOOR_L1_Z + 1.62), (0.50, 0.03, 0.035))
    add_uv_quad(
        bm_scr,
        Vector((+1.90, y_in + 0.26, FLOOR_L1_Z + 1.21)),
        Vector((+1.40, y_in + 0.26, FLOOR_L1_Z + 1.21)),
        Vector((+1.40, y_in + 0.26, FLOOR_L1_Z + 1.55)),
        Vector((+1.90, y_in + 0.26, FLOOR_L1_Z + 1.55)),
    )

    # (d) Overhead Botanical Decontamination Mist-Nozzle Frame & Air-Shower Ring (`Z = 3.16 m`, 2.40 m headroom!)
    mz = 3.16
    add_box(bm_warm, (cx, y_mid, SAS_CEIL_Z - 0.03), (0.98, 1.65, 0.04))  # Bright SAS ceiling light panel!
    for sx in (-1.0, +1.0):
        add_box(bm_dark, (cx + sx * 0.80, y_mid, mz), (0.12, 1.92, 0.09))
        add_box(bm_cyan, (cx + sx * 0.80, y_mid, mz - 0.05), (0.05, 1.76, 0.02))
        for k in range(4):
            yn = -11.18 + k * 0.47
            add_tube_segment(
                bm_st,
                Vector((cx + sx * 0.74, yn, mz - 0.02)),
                Vector((cx + sx * 0.64, yn, mz - 0.08)),
                0.030, 0.018, segs=8,
            )
    for sy in (-1.0, +1.0):
        add_box(bm_dark, (cx, y_mid + sy * 0.90, mz), (1.72, 0.12, 0.09))
        add_box(bm_amb,  (cx, y_mid + sy * 0.90, mz - 0.05), (1.42, 0.05, 0.02))

    # Brushed steel handrail on West SAS wall (flush behind open outer hatch)
    add_box(bm_st, (-1.38, y_mid, FLOOR_L1_Z + 0.96), (0.04, 1.80, 0.04))

    for bm in (bm_dark, bm_lin, bm_fl, bm_st, bm_mli, bm_amb, bm_warm, bm_cyan, bm_hy, bm_hb, bm_scr, bm_srv):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("sas_armor_enclosure", bm_dark, mats["armor_dark"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("sas_interior_liner", bm_lin, mats["interior_white"], smooth=False, uv_scale=0.45),
        hst.link_mesh("sas_ramp_and_floor", bm_fl, mats["deck_slate"], smooth=False, uv_scale=0.45),
        hst.link_mesh("sas_hardware_steel", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("sas_eva_gold_mli", bm_mli, mats["gold_mli"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("sas_leds_amber", bm_amb, mats["led_amber"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_leds_warm", bm_warm, mats["led_grow_warm"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_leds_cyan", bm_cyan, mats["led_cyan"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_hazard_yellow", bm_hy, mats["hazard_yellow"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_hazard_black", bm_hb, mats["hazard_black"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_telemetry_screens", bm_scr, mats["screen"], smooth=False, auto_uv=False),
        hst.link_mesh("sas_service_panels", bm_srv, mats["service"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 5: Three Interactive `CITYDOR1` Pressurized Doors via `interactive_doors.py`
#          1. `biodome_airlock_outer` (armored spoked vault hatch, hinged inward)
#          2. `biodome_airlock_inner` (glazed sliding pressure door into botanical oasis)
#          3. `biodome_collar_door`   (armored +X docking collar blast door, hinged inward)
# ---------------------------------------------------------------------------
def build_armored_door_leaf_bms(p0: Vector, p1: Vector, z_bot: float, z_top: float, out_n: Vector,
                                glazed: bool = False, has_wheel: bool = True, track_offset: float = 0.0):
    bm_ar = bmesh.new()
    bm_st = bmesh.new()
    bm_gl = bmesh.new()
    bm_hy = bmesh.new()

    chord = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
    width = chord.length
    u = chord.normalized()
    n = Vector((out_n.x, out_n.y, 0.0)).normalized()
    h = z_top - z_bot
    rot_l = Matrix((
        (u.x, n.x, 0.0, 0.0),
        (u.y, n.y, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    base_mid = 0.5 * (p0 + p1) + n * track_offset
    mid = Vector((base_mid.x, base_mid.y, z_bot + 0.5 * h))
    thick = 0.13 if has_wheel else 0.085

    if glazed:
        # Glazed sliding pressure door (heavy Direction B titanium stiles/rails + panoramic clear glass!)
        stile_w, rail_h = 0.22, 0.24
        add_box(bm_ar, mid - u * (0.5 * width - 0.5 * stile_w), (stile_w, thick, h), rot=rot_l)
        add_box(bm_ar, mid + u * (0.5 * width - 0.5 * stile_w), (stile_w, thick, h), rot=rot_l)
        add_box(bm_ar, Vector((mid.x, mid.y, z_bot + 0.34)), (width - 2.0 * stile_w + 0.02, thick, 0.68), rot=rot_l)
        add_box(bm_ar, Vector((mid.x, mid.y, z_top - 0.5 * rail_h)), (width - 2.0 * stile_w + 0.02, thick, rail_h), rot=rot_l)
        # Clear planar architectural glass pane (`Z = z_bot + 0.68 .. z_top - 0.24`)
        g0 = base_mid - u * (0.5 * width - stile_w + 0.01)
        g1 = base_mid + u * (0.5 * width - stile_w + 0.01)
        bm_gl.faces.new((
            bm_gl.verts.new(Vector((g0.x, g0.y, z_bot + 0.66))),
            bm_gl.verts.new(Vector((g1.x, g1.y, z_bot + 0.66))),
            bm_gl.verts.new(Vector((g1.x, g1.y, z_top - rail_h + 0.02))),
            bm_gl.verts.new(Vector((g0.x, g0.y, z_top - rail_h + 0.02))),
        ))
        # Brushed steel vertical pull bars on both faces at adult 1:1 height (`1.05 m`)
        for sgn in (-1.0, +1.0):
            hp = base_mid - u * (0.5 * width - 0.13) + n * (sgn * (0.5 * thick + 0.042))
            add_tube_segment(bm_st, Vector((hp.x, hp.y, z_bot + DOOR_HANDLE_H - 0.26)), Vector((hp.x, hp.y, z_bot + DOOR_HANDLE_H + 0.26)), 0.016, segs=8)
            add_box(bm_hy, Vector((mid.x, mid.y, z_bot + 0.58)) + n * (sgn * (0.5 * thick + 0.008)), (width - 0.24, 0.016, 0.06), rot=rot_l)
    else:
        # Heavy Armored Spoked Vault Hatch (with recessed upper observation viewport + central spoked wheel!)
        vp_w, vp_z0, vp_z1 = 0.56, z_bot + 1.48, z_bot + 1.98
        # Lower solid armored slab, upper lintel, left/right stiles around recessed viewport
        add_box(bm_ar, Vector((mid.x, mid.y, z_bot + 0.5 * (vp_z0 - z_bot))), (width, thick, vp_z0 - z_bot), rot=rot_l)
        add_box(bm_ar, Vector((mid.x, mid.y, 0.5 * (vp_z1 + z_top))), (width, thick, z_top - vp_z1), rot=rot_l)
        side_w = 0.5 * (width - vp_w)
        for sx in (-1.0, +1.0):
            add_box(bm_ar, Vector((mid.x, mid.y, 0.5 * (vp_z0 + vp_z1))) + u * (sx * (0.5 * vp_w + 0.5 * side_w)), (side_w, thick, vp_z1 - vp_z0), rot=rot_l)
        # Beveled steel viewport frame & planar viewport glass
        add_box(bm_st, Vector((mid.x, mid.y, vp_z0 + 0.02)), (vp_w + 0.08, thick + 0.03, 0.05), rot=rot_l)
        add_box(bm_st, Vector((mid.x, mid.y, vp_z1 - 0.02)), (vp_w + 0.08, thick + 0.03, 0.05), rot=rot_l)
        g0 = base_mid - u * (0.5 * vp_w - 0.01)
        g1 = base_mid + u * (0.5 * vp_w - 0.01)
        bm_gl.faces.new((
            bm_gl.verts.new(Vector((g0.x, g0.y, vp_z0 + 0.01))),
            bm_gl.verts.new(Vector((g1.x, g1.y, vp_z0 + 0.01))),
            bm_gl.verts.new(Vector((g1.x, g1.y, vp_z1 - 0.01))),
            bm_gl.verts.new(Vector((g0.x, g0.y, vp_z1 - 0.01))),
        ))
        # Reinforced horizontal rib bands + yellow hazard kick strip
        for rz in (0.34, 1.38, 2.08):
            add_box(bm_st, Vector((mid.x, mid.y, z_bot + rz)), (width - 0.08, thick + 0.024, 0.075), rot=rot_l)
        for sgn in (-1.0, +1.0):
            add_box(bm_hy, Vector((mid.x, mid.y, z_bot + 0.14)) + n * (sgn * (0.5 * thick + 0.008)), (width - 0.18, 0.016, 0.08), rot=rot_l)
        # Iconic 6-Spoke Armored Submarine/Lunar Pressure Locking Wheel on BOTH faces (`Z = z_bot + 1.05 m`)!
        if has_wheel:
            for sgn in (-1.0, +1.0):
                wc = Vector((mid.x, mid.y, z_bot + DOOR_HANDLE_H)) + n * (sgn * (0.5 * thick + 0.09))
                add_ring_tube(bm_st, wc, n, 0.22, 0.27, 0.038, segs=18)
                add_tube_segment(bm_st, Vector((mid.x, mid.y, z_bot + DOOR_HANDLE_H)) + n * (sgn * 0.5 * thick), wc + n * (sgn * 0.03), 0.055, segs=10)
                for sp in range(6):
                    sa = math.tau * sp / 6.0
                    d_sp = u * math.cos(sa) + Z_AXIS * math.sin(sa)
                    add_tube_segment(bm_st, wc, wc + d_sp * 0.24, 0.018, segs=6)

    for bm in (bm_ar, bm_st, bm_gl, bm_hy):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm_ar, bm_st, bm_gl, bm_hy


def export_biodome_doors(mats, out_dir: Path):
    door_records = []

    def reg(door_id: str, kind: str, p0: Vector, p1: Vector, out_n: Vector,
            slide_vec: Vector, swing_deg: float, glazed: bool, has_wheel: bool,
            track_offset: float, sky_vis: float, warm_lamp: float):
        bm_ar, bm_st, bm_gl, bm_hy = build_armored_door_leaf_bms(
            p0, p1, FLOOR_L1_Z, FLOOR_L1_Z + DOOR_HEIGHT_M, out_n,
            glazed=glazed, has_wheel=has_wheel, track_offset=track_offset,
        )
        piv = Vector((p0.x, p0.y, FLOOR_L1_Z))
        u_bay = (p1 - p0).normalized()
        yaw_bay = math.atan2(u_bay.y, u_bay.x)
        glb, sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("armor",  bm_ar, mats["armor_hull"],    True,  36.0, 0.8),
                ("steel",  bm_st, mats["steel"],         True,  35.0, 1.0),
                ("glass",  bm_gl, mats["glass"],         False, 35.0, 0.5),
                ("hazard", bm_hy, mats["hazard_yellow"], False, 35.0, 1.0),
            ],
            pivot=piv, closed_yaw_rad=yaw_bay, link_mesh_fn=hst.link_mesh,
        )
        door_records.append({
            "id": door_id,
            "glb": str(glb),
            "glb_sha256": sha,
            "kind": kind,
            "initial_open": False,
            "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "closed_yaw_deg": round(math.degrees(yaw_bay), 3),
            "swing_deg": round(float(swing_deg), 3),
            "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
            "z_range": [round(FLOOR_L1_Z, 3), round(FLOOR_L1_Z + DOOR_HEIGHT_M, 3)],
            "interact_radius": 2.9,
            "sky_vis": sky_vis,
            "warm_lamp": warm_lamp,
            "ao": 0.88,
        })

    # Door #1: `biodome_airlock_outer` — Heavy armored spoked vault hatch at Y = -11.750 m, swings +90 deg inward against West SAS wall!
    reg(
        "biodome_airlock_outer", "hinged",
        Vector((SAS_CX - SAS_DOOR_HALF_W, SAS_OUTER_Y, 0.0)),
        Vector((SAS_CX + SAS_DOOR_HALF_W, SAS_OUTER_Y, 0.0)),
        out_n=Vector((0.0, -1.0, 0.0)), slide_vec=Vector((0.0, 0.0, 0.0)), swing_deg=+90.0,
        glazed=False, has_wheel=True, track_offset=0.0, sky_vis=0.72, warm_lamp=0.75,
    )

    # Door #2: `biodome_airlock_inner` — Glazed sliding pressure door at Y = -9.200 m, slides +2.18 m along +X into enclosed pocket!
    reg(
        "biodome_airlock_inner", "sliding",
        Vector((SAS_CX - SAS_DOOR_HALF_W, SAS_INNER_Y, 0.0)),
        Vector((SAS_CX + SAS_DOOR_HALF_W, SAS_INNER_Y, 0.0)),
        out_n=Vector((0.0, -1.0, 0.0)), slide_vec=Vector((+2.18, 0.0, 0.0)), swing_deg=0.0,
        glazed=True, has_wheel=False, track_offset=-0.04, sky_vis=0.45, warm_lamp=0.95,
    )

    # Door #3: `biodome_collar_door` — Armored +X pressurized docking collar sliding blast door at x = +12.250 m!
    # Slides +2.26 m along +Y cleanly inside the armored East collar wall pocket (zero promenade swing encroachment!)
    reg(
        "biodome_collar_door", "sliding",
        Vector((COLLAR_DOOR_X, -COLLAR_WALK_HALF_W + 0.02, 0.0)),
        Vector((COLLAR_DOOR_X, +COLLAR_WALK_HALF_W - 0.02, 0.0)),
        out_n=Vector((+1.0, 0.0, 0.0)), slide_vec=Vector((0.0, +2.26, 0.0)), swing_deg=0.0,
        glazed=False, has_wheel=True, track_offset=0.0, sky_vis=0.38, warm_lamp=0.90,
    )

    return interactive_doors.write_doors_manifest(out_dir, door_records), door_records


# ---------------------------------------------------------------------------
# Stage 6: Level 1 Botanical Promenade, Terraced Soil Islands, Reflective
#          Hydroponic Pond (`arch_water`), Misting Arches, Benches & NW Lab
# ---------------------------------------------------------------------------
def build_level1_botanical_oasis(mats):
    bm_slate = bmesh.new()
    bm_oak = bmesh.new()
    bm_trim = bmesh.new()
    bm_curb = bmesh.new()
    bm_soil = bmesh.new()
    bm_bed = bmesh.new()
    bm_water = bmesh.new()
    bm_st = bmesh.new()
    bm_dark = bmesh.new()
    bm_amb = bmesh.new()
    bm_scr = bmesh.new()
    bm_cyan = bmesh.new()

    # 1. Level 1 Outer Circular Dark-Slate Promenade Deck (`Z = 0.000 .. 0.760 m`, R = 9.04 .. 11.75 m)
    #    Non-overlapping with BOTH inner oak boardwalk (`R <= 9.04 m`) AND -Y SAS chamber (`-79..259 deg` arc!)
    #    so ZERO slate or SAS floor texels are ever coplanar or buried!
    add_annular_arc_slab(bm_slate, 9.04, DRUM_R_IN, 0.000, FLOOR_L1_Z, -78.0, 258.0, segs=32, full_ring=False)

    # 2. Inner Warm Honey-Oak Curved Botanical Boardwalk Ring (`R = 6.62 .. 9.04 m`, full solid grounded deck!)
    add_annular_arc_slab(bm_oak, OASIS_OUTER_R - 0.15, 9.04, 0.000, FLOOR_L1_Z, 0.0, 360.0, segs=36, full_ring=True)
    # South oak entry apron seamlessly meeting `biodome_airlock_inner` (`Y = -9.20`) without entering the SAS chamber!
    add_box(bm_oak, (0.0, -9.08, 0.5 * FLOOR_L1_Z), (3.10, 0.24, FLOOR_L1_Z))

    # Recessed warm-amber perimeter floor guide cove & stainless floor drainage grate strips along promenade
    for k in range(32):
        a0 = math.tau * k / 32.0
        a1 = math.tau * (k + 1) / 32.0
        am_deg = math.degrees(0.5 * (a0 + a1))
        # Skip across -Y SAS & +X collar doorways
        if 252.0 < am_deg < 288.0 or am_deg < 12.0 or am_deg > 348.0:
            continue
        p0 = Vector((9.12 * math.cos(a0), 9.12 * math.sin(a0), FLOOR_L1_Z + 0.005))
        p1 = Vector((9.12 * math.cos(a1), 9.12 * math.sin(a1), FLOOR_L1_Z + 0.005))
        add_beam(bm_st, p0, p1, 0.12, 0.008, up_hint=Z_AXIS)
        q0 = Vector((11.28 * math.cos(a0), 11.28 * math.sin(a0), FLOOR_L1_Z + 0.018))
        q1 = Vector((11.28 * math.cos(a1), 11.28 * math.sin(a1), FLOOR_L1_Z + 0.018))
        add_beam(bm_amb, q0, q1, 0.045, 0.032, up_hint=Z_AXIS)

    # 3. Recessed Reflective Dark-Blue Hydroponic Irrigation Pond (`arch_water` role=29!)
    #    Organic kidney-lagoon occupying South-East / South-Center foreground so visitors entering
    #    from BOTH `-Y` EVA SAS AND `+X` collar immediately see reflective water & lush mossy shores!
    n_pond = 28
    pond_outer = []
    pond_inner = []
    for k in range(n_pond):
        t = math.tau * k / n_pond
        # Organic curved crescent centered near (+1.45, -3.55), spanning X in [-2.6, +5.4], Y in [-6.35, -1.05]
        # Strictly inside R <= 6.65 m!
        rx = 3.85 + 0.45 * math.cos(2.0 * t - 0.5)
        ry = 2.30 + 0.35 * math.sin(t + 0.4)
        lx = rx * math.cos(t)
        ly = ry * math.sin(t)
        # Rotate slightly +18 deg to curve harmoniously along SE-S promenade
        ca, sa = math.cos(math.radians(18.0)), math.sin(math.radians(18.0))
        px = 1.35 + lx * ca - ly * sa
        py = -3.45 + lx * sa + ly * ca
        # Clamp strictly within R <= 6.52 m so pond never encroaches on the promenade!
        rr = math.hypot(px, py)
        if rr > 6.52:
            px *= 6.52 / rr
            py *= 6.52 / rr
        pond_outer.append((px, py))
        # Inner shoreline inset 0.34 m for sloped stone coping curb
        dx, dy = px - 1.35, py - (-3.45)
        dn = max(0.5, math.hypot(dx, dy))
        pond_inner.append((px - 0.32 * dx / dn, py - 0.32 * dy / dn))

    # Solid submerged dark basalt pond bed (`Z = 0.000 .. POND_BED_Z = 0.340 m`)
    add_extruded_poly(bm_bed, pond_outer, 0.000, POND_BED_Z)
    # Stone pond retaining rim curb (`Z = POND_BED_Z .. 0.90 m`)
    curb_secs = []
    for k in range(n_pond):
        ox, oy = pond_outer[k]
        ix, iy = pond_inner[k]
        curb_secs.append([
            Vector((ix, iy, POND_BED_Z)),
            Vector((ox, oy, POND_BED_Z)),
            Vector((ox, oy, 0.90)),
            Vector((ix, iy, 0.88)),
        ])
    sj.sweep(bm_curb, curb_secs, loop=True, closed=True, cap=False)

    # Strictly horizontal planar `arch_water` surface at `Z = POND_WATER_Z = 0.680 m` (normal strictly +Z!)
    w_layer = bm_water.loops.layers.uv.get("UVMap") or bm_water.loops.layers.uv.new("UVMap")
    w_verts = [bm_water.verts.new((float(x), float(y), POND_WATER_Z)) for x, y in pond_inner]
    w_tris = tessellate_polygon([[Vector((float(x), float(y), 0.0)) for x, y in pond_inner]])
    for tri in w_tris:
        f = bm_water.faces.new([w_verts[i] for i in tri])
        for lp in f.loops:
            # Keep UV < 10 so CityGlass.hlsl uses gentle capillary pond ripples + SSR + Fresnel reflections!
            lp[w_layer].uv = (lp.vert.co.x * 0.25, lp.vert.co.y * 0.25)

    # Subtle glowing underwater cyan-blue LED rim wash & stainless pond aerator fountain spout
    for k in range(0, n_pond, 2):
        p0 = Vector((*pond_inner[k], POND_WATER_Z - 0.08))
        p1 = Vector((*pond_inner[(k + 1) % n_pond], POND_WATER_Z - 0.08))
        add_beam(bm_cyan, p0, p1, 0.04, 0.03, up_hint=Z_AXIS)
    # Sculpted stainless hydroponic water-recirculation aerator arch over pond center
    aer_pts = []
    for k in range(11):
        t = k / 10.0
        ax = 0.85 + 2.35 * t
        ay = -3.65 + 0.55 * math.sin(math.pi * t)
        az = POND_BED_Z + 0.15 + 1.48 * math.sin(math.pi * t)
        aer_pts.append(Vector((ax, ay, az)))
    for a, b in zip(aer_pts, aer_pts[1:]):
        add_tube_segment(bm_st, a, b, 0.042, segs=8)

    # 4. Three Tiered Organic Moist `farm_soil` Botanical Forest Islands (`R <= 6.72 m`)!
    #    - Tier 1 Outer Sanctuary Ring Bed (`Z = 0.76 -> 1.12 m`, wrapping West, North & North-East around lagoon!)
    #    - Tier 2 Main Forest Mound (`Z = 1.12 -> 1.52 m`, organic sculpted ovoid centered NW/N-center!)
    #    - Tier 3 Central Hero Canopy Island (`Z = 1.52 -> 1.96 m`, crowned by towering 6-7 m Pachira & Olive trees!)
    def add_organic_soil_terrace(pts_2d, z_bot: float, z_top: float, curb_w: float = 0.26, curb_extra: float = 0.07):
        # Ensure CCW ordering so the hollow retaining curb ring sweeps with strictly outward normals!
        area2 = sum(
            pts_2d[i][0] * pts_2d[(i + 1) % len(pts_2d)][1] - pts_2d[(i + 1) % len(pts_2d)][0] * pts_2d[i][1]
            for i in range(len(pts_2d))
        )
        outer = list(pts_2d) if area2 > 0 else list(reversed(pts_2d))
        cx_p = sum(x for x, _ in outer) / len(outer)
        cy_p = sum(y for _, y in outer) / len(outer)
        inner = []
        for x, y in outer:
            dx, dy = x - cx_p, y - cy_p
            d = max(0.4, math.hypot(dx, dy))
            inner.append((x - curb_w * dx / d, y - curb_w * dy / d))
        # HOLLOW dark volcanic basalt stone retaining curb ring (leaves central rich `farm_soil` 100% EXPOSED!)
        ring_secs = []
        for (ox, oy), (ix, iy) in zip(outer, inner):
            ring_secs.append([
                Vector((ix, iy, z_bot)),
                Vector((ox, oy, z_bot)),
                Vector((ox, oy, z_top + curb_extra)),
                Vector((ix, iy, z_top + curb_extra)),
            ])
        sj.sweep(bm_curb, ring_secs, loop=True, closed=True, cap=False)
        # Rich dark moist 2K `farm_soil` top substrate seated cleanly inside the open hollow stone border!
        add_extruded_poly(bm_soil, inner, z_bot, z_top)
        # Stainless drip-irrigation header pipe curving cleanly around the exposed soil shoulder
        for k in range(0, len(inner), 2):
            p0 = Vector((*inner[k], z_top + 0.04))
            p1 = Vector((*inner[(k + 1) % len(inner)], z_top + 0.04))
            add_tube_segment(bm_st, p0, p1, 0.022, segs=6)

    # Island A: Main North-West-East Botanical Sanctuary Base (`Z = 0.000 .. TERRACE_LOW_Z = 1.120 m`)
    pts_a = []
    for k in range(32):
        ang = math.radians(-18.0 + 236.0 * (k / 31.0))  # Wraps E (-18) -> N (+90) -> W (+180) -> SW (+218)!
        rad = 6.62 + 0.12 * math.sin(3.0 * ang)
        pts_a.append((rad * math.cos(ang), rad * math.sin(ang)))
    # Close cleanly along the organic north bank of the reflective lagoon!
    for k in range(10):
        t = k / 9.0
        # Sweep from SW (-5.2, -4.0) curving north of lagoon (-0.8, -1.3) -> E (+6.2, -2.0)
        bx = -5.20 * (1.0 - t) + 6.20 * t
        by = -4.05 * (1.0 - t) - 2.00 * t + 2.15 * math.sin(math.pi * t)
        pts_a.append((bx, by))
    add_organic_soil_terrace(pts_a, 0.000, TERRACE_LOW_Z, curb_w=0.28, curb_extra=0.06)

    # Island B: Elevated Mid-Story Forest Mound (`Z = TERRACE_LOW_Z - 0.10 .. TERRACE_MID_Z = 1.520 m`)
    pts_b = []
    for k in range(24):
        t = math.tau * k / 24.0
        rx = 4.95 + 0.35 * math.cos(2.0 * t + 0.6)
        ry = 3.55 + 0.30 * math.sin(3.0 * t)
        pts_b.append((-0.45 + rx * math.cos(t), 1.95 + ry * math.sin(t)))
    add_organic_soil_terrace(pts_b, TERRACE_LOW_Z - 0.10, TERRACE_MID_Z, curb_w=0.24, curb_extra=0.06)

    # Island C: Central Hero Canopy Crown Mound (`Z = TERRACE_MID_Z - 0.10 .. TERRACE_HERO_Z = 1.960 m`)
    pts_c = []
    for k in range(20):
        t = math.tau * k / 20.0
        rx = 2.65 + 0.22 * math.sin(2.0 * t)
        ry = 2.15 + 0.18 * math.cos(3.0 * t)
        pts_c.append((-0.35 + rx * math.cos(t), 2.10 + ry * math.sin(t)))
    add_organic_soil_terrace(pts_c, TERRACE_MID_Z - 0.10, TERRACE_HERO_Z, curb_w=0.22, curb_extra=0.06)

    # 5. Three Delicate Stainless Botanical Misting Arches Spanning the Terraced Forest Islands!
    for arch_ang_deg, span_r, apex_z in [
        (35.0,  3.20, 4.15),
        (115.0, 3.60, 4.45),
        (188.0, 3.10, 3.95),
    ]:
        aa = math.radians(arch_ang_deg)
        c_arch = Vector((-0.40 + 2.40 * math.cos(aa), 1.60 + 2.10 * math.sin(aa), TERRACE_LOW_Z))
        u_dir = Vector((-math.sin(aa), math.cos(aa), 0.0))
        apts = []
        for k in range(13):
            th = math.pi * k / 12.0
            apts.append(c_arch + u_dir * (span_r * math.cos(th)) + Z_AXIS * ((apex_z - TERRACE_LOW_Z) * math.sin(th)))
        for p0, p1 in zip(apts, apts[1:]):
            add_tube_segment(bm_st, p0, p1, 0.036, segs=8)
        # 5 stainless micro-mister nozzles along each arch
        for k in (2, 4, 6, 8, 10):
            np_p = apts[k]
            add_tube_segment(bm_st, np_p, np_p - Z_AXIS * 0.11, 0.018, 0.010, segs=6)

    # 6. Four Sculpted Honey-Oak & Brushed-Titanium Curved Observation Benches (`R = 10.65 m`, facing inward!)
    #    Clear of SAS (-90), +X collar (0), NE stairs (+22..+82), and NW lab (+132..+156)!
    for b_deg in (108.0, 198.0, 232.0, 316.0):
        ba = math.radians(b_deg)
        u_r = Vector((math.cos(ba), math.sin(ba), 0.0))
        rot_b = Matrix.Rotation(ba + 0.5 * math.pi, 4, "Z")
        bc = u_r * 10.65
        # Curved honey-oak slat seat (`Z = FLOOR_L1_Z + 0.45 m`) + sleek cantilevered dark-steel legs + under-bench amber glow!
        add_box(bm_trim, bc + Z_AXIS * (FLOOR_L1_Z + 0.45), (2.25, 0.56, 0.07), rot=rot_b)
        add_box(bm_trim, bc + u_r * 0.24 + Z_AXIS * (FLOOR_L1_Z + 0.78), (2.25, 0.07, 0.42), rot=rot_b)
        for sx in (-0.82, +0.82):
            leg_p = bc + Vector((-math.sin(ba) * sx, math.cos(ba) * sx, FLOOR_L1_Z + 0.22))
            add_box(bm_dark, leg_p, (0.09, 0.48, 0.44), rot=rot_b)
        add_box(bm_amb, bc - u_r * 0.16 + Z_AXIS * (FLOOR_L1_Z + 0.39), (1.96, 0.04, 0.03), rot=rot_b)

    # 7. Botanical Telemetry & Astro-Botany Lab Station (NW Promenade at `angle = +146 deg, R = 10.55 m`)!
    la = math.radians(146.0)
    u_lr = Vector((math.cos(la), math.sin(la), 0.0))
    u_lt = Vector((-math.sin(la), math.cos(la), 0.0))
    rot_lab = Matrix.Rotation(la + 0.5 * math.pi, 4, "Z")
    lab_c = u_lr * 10.65
    # Armored titanium & warm-oak curved botanical research console (`worktop Z = FLOOR_L1_Z + 0.94 = 1.70 m`)
    add_box(bm_dark, lab_c + Z_AXIS * (FLOOR_L1_Z + 0.45), (3.10, 0.88, 0.90), rot=rot_lab)
    add_box(bm_trim, lab_c + Z_AXIS * (FLOOR_L1_Z + 0.92), (3.24, 0.98, 0.06), rot=rot_lab)
    add_box(bm_amb,  lab_c - u_lr * 0.45 + Z_AXIS * (FLOOR_L1_Z + 0.86), (2.90, 0.04, 0.04), rot=rot_lab)
    # 3 angled cyan botanical atmosphere/soil/O2 telemetry screens mounted behind worktop (facing inward `-u_lr`!)
    for off_t in (-0.95, 0.0, +0.95):
        sc_c = lab_c + u_lt * off_t + u_lr * 0.24 + Z_AXIS * (FLOOR_L1_Z + 1.38)
        add_box(bm_dark, sc_c, (0.78, 0.08, 0.50), rot=rot_lab)
        add_tube_segment(bm_st, sc_c - Z_AXIS * 0.44, sc_c - Z_AXIS * 0.24, 0.032, segs=8)
        # Screen quad facing `-u_lr` (inward toward the biodome center!)
        f_p = sc_c - u_lr * 0.046
        hw, hh = 0.35, 0.21
        add_uv_quad(
            bm_scr,
            f_p - u_lt * hw - Z_AXIS * hh,
            f_p + u_lt * hw - Z_AXIS * hh,
            f_p + u_lt * hw + Z_AXIS * hh,
            f_p - u_lt * hw + Z_AXIS * hh,
        )

    for bm in (bm_slate, bm_oak, bm_trim, bm_curb, bm_soil, bm_bed, bm_st, bm_dark, bm_amb, bm_scr, bm_cyan):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("l1_promenade_slate", bm_slate, mats["deck_slate"], smooth=False, uv_scale=0.38),
        hst.link_mesh("l1_promenade_oak", bm_oak, mats["oak_deck"], smooth=False, uv_scale=0.42),
        hst.link_mesh("l1_benches_and_lab_oak", bm_trim, mats["oak_trim"], smooth=True, sharp_deg=35.0, uv_scale=0.75),
        hst.link_mesh("oasis_stone_curbs", bm_curb, mats["stone_curb"], smooth=True, sharp_deg=36.0, uv_scale=0.45),
        hst.link_mesh("oasis_farm_soil", bm_soil, mats["soil"], smooth=False, uv_scale=0.45),
        hst.link_mesh("pond_basalt_bed", bm_bed, mats["pond_bed"], smooth=False, uv_scale=0.40),
        hst.link_mesh("hydroponic_pond_water", bm_water, mats["water"], smooth=False, auto_uv=False),
        hst.link_mesh("oasis_misting_arches_steel", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("oasis_lab_bench_frames", bm_dark, mats["armor_dark"], smooth=True, sharp_deg=35.0, uv_scale=0.65),
        hst.link_mesh("oasis_promenade_leds_amber", bm_amb, mats["led_amber"], smooth=False, uv_scale=1.0),
        hst.link_mesh("oasis_lab_screens", bm_scr, mats["screen"], smooth=False, auto_uv=False),
        hst.link_mesh("pond_underwater_leds_cyan", bm_cyan, mats["led_cyan"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 7: Wide Curved Walkable Staircase (L1 -> L2) + Level 2 Elevated Canopy
#          Skywalk Mezzanine Ring + Planar Glass Balustrades + 6 Aeroponic Herb Towers
# ---------------------------------------------------------------------------
def build_level2_skywalk_and_stairs(mats, bm_gl: bmesh.types.BMesh):
    bm_dark = bmesh.new()
    bm_soffit = bmesh.new()
    bm_slate = bmesh.new()
    bm_oak = bmesh.new()
    bm_st = bmesh.new()
    bm_trim = bmesh.new()
    bm_lin = bmesh.new()
    bm_warm = bmesh.new()
    bm_amb = bmesh.new()
    bm_soil = bmesh.new()

    # 1. LEVEL 2 ELEVATED CANOPY SKYWALK MEZZANINE RING (`Z = FLOOR_L2_Z = 4.900 m`, 268 deg wrap!)
    #    Built from closed watertight solid slabs:
    #    - Lower low-metallic white composite soffit (`Z = 4.580 .. 4.720 m`) -> 100% downward nz=-1 normals!
    #    - Structural dark-titanium edge fascia (`Z = 4.620 .. 4.920 m`)
    #    - Walkable dark-slate outer deck (`R = 9.75 .. 11.42 m`, `Z = 4.720 .. 4.900 m`)
    #    - Warm honey-oak inner canopy boardwalk (`R = 8.40 .. 9.75 m`, `Z = 4.720 .. 4.904 m`)
    n_l2 = 44
    add_annular_arc_slab(bm_soffit, L2_R_IN, L2_R_OUT, FLOOR_L2_Z - L2_SLAB_T, FLOOR_L2_Z - 0.16,
                         L2_ANG_START_DEG, L2_ANG_END_DEG, segs=n_l2, full_ring=False)
    add_annular_arc_slab(bm_slate,  9.72, L2_R_OUT, FLOOR_L2_Z - 0.16, FLOOR_L2_Z,
                         L2_ANG_START_DEG, L2_ANG_END_DEG, segs=n_l2, full_ring=False)
    add_annular_arc_slab(bm_oak,    L2_R_IN, 9.74, FLOOR_L2_Z - 0.16, FLOOR_L2_Z + 0.004,
                         L2_ANG_START_DEG, L2_ANG_END_DEG, segs=n_l2, full_ring=False)
    # Outer perimeter armored curb sill bridging L2 deck edge (`R = 11.40`) cleanly to outer geodesic glass wall (`R = 12.22`)!
    add_annular_arc_slab(bm_dark, L2_R_OUT - 0.04, 12.26, FLOOR_L2_Z - 0.24, FLOOR_L2_Z + 0.26,
                         L2_ANG_START_DEG - 4.0, L2_ANG_END_DEG + 4.0, segs=n_l2, full_ring=False)
    # Inner sleek dark-titanium cantilevered edge fascia beam + recessed warm underside cove LED lighting L1 below!
    add_annular_arc_slab(bm_dark, L2_R_IN - 0.10, L2_R_IN + 0.06, FLOOR_L2_Z - L2_SLAB_T - 0.02, FLOOR_L2_Z + 0.06,
                         L2_ANG_START_DEG, L2_ANG_END_DEG, segs=n_l2, full_ring=False)
    add_annular_arc_slab(bm_warm, L2_R_IN + 0.45, L2_R_IN + 0.65, FLOOR_L2_Z - L2_SLAB_T - 0.03, FLOOR_L2_Z - L2_SLAB_T + 0.01,
                         L2_ANG_START_DEG + 2.0, L2_ANG_END_DEG - 2.0, segs=n_l2, full_ring=False)
    add_annular_arc_slab(bm_amb,  L2_R_IN + 0.06, L2_R_IN + 0.11, FLOOR_L2_Z + 0.005, FLOOR_L2_Z + 0.035,
                         L2_ANG_START_DEG + 1.0, L2_ANG_END_DEG - 1.0, segs=n_l2, full_ring=False)

    # 12 Sculpted Radial Cantilevered Titanium Brackets under the L2 Canopy Skywalk (`Z = 3.78 .. 4.62 m` -> >3.0 m L1 headroom!)
    for k in range(13):
        ang = math.radians(L2_ANG_START_DEG + (L2_ANG_END_DEG - L2_ANG_START_DEG) * (k / 12.0))
        u_r = Vector((math.cos(ang), math.sin(ang), 0.0))
        add_beam(
            bm_dark,
            u_r * 11.48 + Z_AXIS * 3.84,
            u_r * (L2_R_IN + 0.15) + Z_AXIS * (FLOOR_L2_Z - L2_SLAB_T + 0.04),
            0.18, 0.24, up_hint=Z_AXIS,
        )

    # 2. Strictly Planar Segmented Glass Balustrades (`arch_glass`, `0.0000 mm` warp!) + Stainless Stanchions + Oak Cap Rail
    #    Along inner skywalk rim (`R = L2_R_IN + 0.04 = 8.44 m`, height = 1.08 m -> `Z = 4.92 .. 6.00 m`)
    n_bal = 30
    bal_r = L2_R_IN + 0.04
    z_b0, z_b1 = FLOOR_L2_Z + 0.05, FLOOR_L2_Z + 1.06
    for k in range(n_bal):
        a0 = math.radians(L2_ANG_START_DEG + (L2_ANG_END_DEG - L2_ANG_START_DEG) * (k / n_bal))
        a1 = math.radians(L2_ANG_START_DEG + (L2_ANG_END_DEG - L2_ANG_START_DEG) * ((k + 1) / n_bal))
        p0 = Vector((bal_r * math.cos(a0), bal_r * math.sin(a0), 0.0))
        p1 = Vector((bal_r * math.cos(a1), bal_r * math.sin(a1), 0.0))
        # Vertical stainless stanchion post at a0
        add_tube_segment(bm_st, p0 + Z_AXIS * FLOOR_L2_Z, p0 + Z_AXIS * (z_b1 + 0.04), 0.024, segs=8)
        # Warm honey-oak top cap rail + stainless mid tension cable
        add_beam(bm_trim, p0 + Z_AXIS * (z_b1 + 0.04), p1 + Z_AXIS * (z_b1 + 0.04), 0.075, 0.045, up_hint=Z_AXIS)
        # Strictly planar vertical glass quad (parallel vertical edges -> 0.0000 mm warp!)
        q0 = p0.lerp(p1, 0.03)
        q1 = p0.lerp(p1, 0.97)
        bm_gl.faces.new((
            bm_gl.verts.new(q0 + Z_AXIS * z_b0),
            bm_gl.verts.new(q1 + Z_AXIS * z_b0),
            bm_gl.verts.new(q1 + Z_AXIS * z_b1),
            bm_gl.verts.new(q0 + Z_AXIS * z_b1),
        ))
    # Final stanchion + South-East terminal balustrade closing the `L2_ANG_END_DEG = 350 deg` balcony!
    ae = math.radians(L2_ANG_END_DEG)
    u_re = Vector((math.cos(ae), math.sin(ae), 0.0))
    pe0 = u_re * bal_r
    pe1 = u_re * (L2_R_OUT - 0.04)
    add_tube_segment(bm_st, pe0 + Z_AXIS * FLOOR_L2_Z, pe0 + Z_AXIS * (z_b1 + 0.04), 0.026, segs=8)
    add_tube_segment(bm_st, pe1 + Z_AXIS * FLOOR_L2_Z, pe1 + Z_AXIS * (z_b1 + 0.04), 0.026, segs=8)
    add_beam(bm_trim, pe0 + Z_AXIS * (z_b1 + 0.04), pe1 + Z_AXIS * (z_b1 + 0.04), 0.075, 0.045, up_hint=Z_AXIS)
    bm_gl.faces.new((
        bm_gl.verts.new(pe0.lerp(pe1, 0.03) + Z_AXIS * z_b0),
        bm_gl.verts.new(pe0.lerp(pe1, 0.97) + Z_AXIS * z_b0),
        bm_gl.verts.new(pe0.lerp(pe1, 0.97) + Z_AXIS * z_b1),
        bm_gl.verts.new(pe0.lerp(pe1, 0.03) + Z_AXIS * z_b1),
    ))
    # Subtle continuous dark-titanium hanging-vine planter trough tucked along outside of L2 rim (`R = 8.24 m`)
    add_annular_arc_slab(bm_dark, L2_R_IN - 0.28, L2_R_IN - 0.08, FLOOR_L2_Z - 0.14, FLOOR_L2_Z + 0.08,
                         L2_ANG_START_DEG + 4.0, L2_ANG_END_DEG - 4.0, segs=30, full_ring=False)
    add_annular_arc_slab(bm_soil, L2_R_IN - 0.25, L2_R_IN - 0.11, FLOOR_L2_Z - 0.04, FLOOR_L2_Z + 0.05,
                         L2_ANG_START_DEG + 5.0, L2_ANG_END_DEG - 5.0, segs=30, full_ring=False)

    # 3. WIDE CURVED WALKABLE STEEL, OAK & GLASS STAIRCASE (NE Perimeter: `22 deg -> 82 deg`, `26` risers x `0.1592 m`)
    a0_st = math.radians(STAIR_ANG0_DEG)
    a1_st = math.radians(STAIR_ANG1_DEG)
    step_dz = (FLOOR_L2_Z - FLOOR_L1_Z) / STAIR_STEPS
    da_st = (a1_st - a0_st) / STAIR_STEPS

    # Twin swept curved structural dark-titanium box stringers under stair (`R = 9.52` and `R = 11.08 m`)
    for r_str in (STAIR_R_IN + 0.12, STAIR_R_OUT - 0.12):
        str_secs = []
        for k in range(STAIR_STEPS + 1):
            ang = a0_st + da_st * k
            z_top_s = FLOOR_L1_Z + step_dz * k
            u_r = Vector((math.cos(ang), math.sin(ang), 0.0))
            str_secs.append([
                u_r * (r_str - 0.09) + Z_AXIS * (z_top_s - 0.30),
                u_r * (r_str + 0.09) + Z_AXIS * (z_top_s - 0.30),
                u_r * (r_str + 0.09) + Z_AXIS * (z_top_s - 0.04),
                u_r * (r_str - 0.09) + Z_AXIS * (z_top_s - 0.04),
            ])
        sj.sweep(bm_dark, str_secs, loop=False, closed=True, cap=True)

    # 2 sleek intermediate brushed-titanium columns supporting mid-stair stringers down to L1 deck
    for frac in (0.38, 0.72):
        ang_c = a0_st + (a1_st - a0_st) * frac
        z_c = FLOOR_L1_Z + (FLOOR_L2_Z - FLOOR_L1_Z) * frac - 0.24
        for r_str in (STAIR_R_IN + 0.12, STAIR_R_OUT - 0.12):
            p_b = Vector((r_str * math.cos(ang_c), r_str * math.sin(ang_c), FLOOR_L1_Z))
            p_t = Vector((r_str * math.cos(ang_c), r_str * math.sin(ang_c), z_c))
            add_tube_segment(bm_dark, p_b, p_t, 0.085, 0.075, segs=10)

    # 26 Solid Honey-Oak Stair Treads (`rise = 0.1592 m <= 0.165 m`) with Warm Recessed Amber Nose LEDs!
    for i in range(STAIR_STEPS):
        sa0 = a0_st + da_st * i
        sa1 = a0_st + da_st * (i + 1) + 0.006  # Slight overlap so risers look crisp & solid
        z_tr = FLOOR_L1_Z + step_dz * (i + 1)
        p0_in = Vector((STAIR_R_IN * math.cos(sa0), STAIR_R_IN * math.sin(sa0), 0.0))
        p1_in = Vector((STAIR_R_IN * math.cos(sa1), STAIR_R_IN * math.sin(sa1), 0.0))
        p0_out = Vector((STAIR_R_OUT * math.cos(sa0), STAIR_R_OUT * math.sin(sa0), 0.0))
        p1_out = Vector((STAIR_R_OUT * math.cos(sa1), STAIR_R_OUT * math.sin(sa1), 0.0))
        add_wedge_prism(bm_oak, p0_in, p1_in, p0_out, p1_out, z_tr - 0.065, z_tr)
        # Subtle recessed warm amber step-nose guide LED along front edge of every 2nd tread
        if i % 2 == 0:
            add_beam(bm_amb, p0_in.lerp(p0_out, 0.08) + Z_AXIS * (z_tr - 0.02),
                     p0_in.lerp(p0_out, 0.92) + Z_AXIS * (z_tr - 0.02), 0.024, 0.022, up_hint=Z_AXIS)

    # Sloped Strictly Planar Glass Balustrades & Handrails on BOTH Sides of Curved Staircase!
    n_sbal = 13
    for r_b in (STAIR_R_IN + 0.03, STAIR_R_OUT - 0.03):
        for k in range(n_sbal):
            f0, f1 = k / n_sbal, (k + 1) / n_sbal
            ba0 = a0_st + (a1_st - a0_st) * f0
            ba1 = a0_st + (a1_st - a0_st) * f1
            z0 = FLOOR_L1_Z + (FLOOR_L2_Z - FLOOR_L1_Z) * f0
            z1 = FLOOR_L1_Z + (FLOOR_L2_Z - FLOOR_L1_Z) * f1
            q0 = Vector((r_b * math.cos(ba0), r_b * math.sin(ba0), z0))
            q1 = Vector((r_b * math.cos(ba1), r_b * math.sin(ba1), z1))
            add_tube_segment(bm_st, q0, q0 + Z_AXIS * 1.06, 0.022, segs=8)
            add_beam(bm_trim, q0 + Z_AXIS * 1.06, q1 + Z_AXIS * 1.06, 0.068, 0.042, up_hint=Z_AXIS)
            # Parallel vertical edges -> strictly planar glass quad (`0.0000 mm` warp!)
            bm_gl.faces.new((
                bm_gl.verts.new(q0 + Z_AXIS * 0.06),
                bm_gl.verts.new(q1 + Z_AXIS * 0.06),
                bm_gl.verts.new(q1 + Z_AXIS * 1.02),
                bm_gl.verts.new(q0 + Z_AXIS * 1.02),
            ))
        # Final top post
        qt = Vector((r_b * math.cos(a1_st), r_b * math.sin(a1_st), FLOOR_L2_Z))
        add_tube_segment(bm_st, qt, qt + Z_AXIS * 1.06, 0.024, segs=8)

    # 4. SIX ILLUMINATED CYLINDRICAL VERTICAL AEROPONIC HERB TOWERS ON LEVEL 2 SKYWALK (`R = 10.72 m`)!
    #    Each tower (`H = 2.65 m`, `R = 0.34 m`) sits strictly along the outer skywalk rim (leaves >= 2.0 m clear walking ring!)
    for t_deg in AEROPONIC_TOWER_ANGLES_DEG:
        ta = math.radians(t_deg)
        tc = Vector((AEROPONIC_TOWER_R * math.cos(ta), AEROPONIC_TOWER_R * math.sin(ta), FLOOR_L2_Z))
        # Brushed-titanium nutrient reservoir base drum (`Z = 4.90 .. 5.42 m`)
        add_cylinder(bm_dark, tc + Z_AXIS * 0.26, 0.44, 0.42, 0.52, segs=14)
        add_cylinder(bm_st,   tc + Z_AXIS * 0.54, 0.45, 0.40, 0.06, segs=14)
        # White low-metallic aeroponic growing column (`Z = 5.45 .. 7.25 m`, 3 tiered collar ledges for real CC0 herb props!)
        add_cylinder(bm_lin,  tc + Z_AXIS * 1.45, 0.24, 0.22, 1.82, segs=12)
        for z_tier in (0.78, 1.38, 1.98):
            add_cylinder(bm_dark, tc + Z_AXIS * z_tier, 0.34, 0.30, 0.14, segs=12)
            add_cylinder(bm_soil, tc + Z_AXIS * (z_tier + 0.06), 0.29, 0.29, 0.04, segs=12)
        # Top cap & 3 vertical brushed-steel + warm full-spectrum LED grow pillars encircling each aeroponic tower!
        add_cylinder(bm_dark, tc + Z_AXIS * 2.44, 0.42, 0.36, 0.12, segs=14)
        for p_idx in range(3):
            pa = ta + math.pi + math.tau * p_idx / 3.0
            dp = Vector((math.cos(pa), math.sin(pa), 0.0))
            add_tube_segment(bm_st, tc + dp * 0.41 + Z_AXIS * 0.52, tc + dp * 0.41 + Z_AXIS * 2.42, 0.022, segs=6)
            add_tube_segment(bm_warm, tc + dp * 0.37 + Z_AXIS * 0.62, tc + dp * 0.37 + Z_AXIS * 2.34, 0.018, segs=6)

    for bm in (bm_dark, bm_soffit, bm_slate, bm_oak, bm_st, bm_trim, bm_lin, bm_warm, bm_amb, bm_soil):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("l2_skywalk_structure", bm_dark, mats["armor_dark"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("l2_skywalk_soffit", bm_soffit, mats["interior_white"], smooth=False, uv_scale=0.38),
        hst.link_mesh("l2_skywalk_deck_slate", bm_slate, mats["deck_slate"], smooth=False, uv_scale=0.38),
        hst.link_mesh("l2_skywalk_and_stairs_oak", bm_oak, mats["oak_deck"], smooth=False, uv_scale=0.42),
        hst.link_mesh("l2_skywalk_stanchions_steel", bm_st, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("l2_skywalk_handrails_oak", bm_trim, mats["oak_trim"], smooth=True, sharp_deg=35.0, uv_scale=0.80),
        hst.link_mesh("l2_aeroponic_columns", bm_lin, mats["interior_white"], smooth=True, sharp_deg=36.0, uv_scale=0.65),
        hst.link_mesh("l2_skywalk_leds_warm", bm_warm, mats["led_grow_warm"], smooth=False, uv_scale=1.0),
        hst.link_mesh("l2_skywalk_leds_amber", bm_amb, mats["led_amber"], smooth=False, uv_scale=1.0),
        hst.link_mesh("l2_skywalk_planter_soil", bm_soil, mats["soil"], smooth=False, uv_scale=0.55),
    ]


# ---------------------------------------------------------------------------
# Stage 8: Walkable Collision (`collision.json`) & `walk_spec.json` (NO "instances"!)
# ---------------------------------------------------------------------------
def export_walkable_collision(out_dir: Path):
    walk_tris = []
    wall_tris = []

    def tri(dst, a, b, c):
        dst.append([
            [round(float(a[0]), 4), round(float(a[1]), 4), round(float(a[2]), 4)],
            [round(float(b[0]), 4), round(float(b[1]), 4), round(float(b[2]), 4)],
            [round(float(c[0]), 4), round(float(c[1]), 4), round(float(c[2]), 4)],
        ])

    def quad(dst, p0, p1, p2, p3):
        tri(dst, p0, p1, p2)
        tri(dst, p0, p2, p3)

    def wall_quad(p0, p1, z0, z1):
        quad(wall_tris, (p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1))

    # --- A. WALKABLE FLOOR SURFACES (`walk_triangles`) ---
    # 1. Level 1 Full Circular Promenade (`R = 6.72 .. 11.62 m`, Z = FLOOR_L1_Z = 0.760 m)
    n_w = 40
    for k in range(n_w):
        a0 = math.tau * k / n_w
        a1 = math.tau * (k + 1) / n_w
        p0 = (6.72 * math.cos(a0), 6.72 * math.sin(a0), FLOOR_L1_Z)
        p1 = (11.62 * math.cos(a0), 11.62 * math.sin(a0), FLOOR_L1_Z)
        p2 = (11.62 * math.cos(a1), 11.62 * math.sin(a1), FLOOR_L1_Z)
        p3 = (6.72 * math.cos(a1), 6.72 * math.sin(a1), FLOOR_L1_Z)
        quad(walk_tris, p0, p1, p2, p3)

    # 2. East (+X) Pressurized Collar Walkway (`X in [+11.20, +13.15]`, `Y in [-1.14, +1.14]`, `Z = 0.760 m`)
    quad(walk_tris, (11.20, -1.14, FLOOR_L1_Z), (13.15, -1.14, FLOOR_L1_Z),
         (13.15, +1.14, FLOOR_L1_Z), (11.20, +1.14, FLOOR_L1_Z))

    # 3. Front (-Y) 2-Door SAS Chamber Floor + Outer Landing + Smooth Armored EVA Ramp + Lunar Ground Apron!
    #    SAS floor (`Y = -11.95 .. -8.90`, `X in [-1.42, +1.42]`, `Z = 0.760 m`)
    quad(walk_tris, (-1.42, SAS_LANDING_Y, FLOOR_L1_Z), (+1.42, SAS_LANDING_Y, FLOOR_L1_Z),
         (+1.42, -8.90, FLOOR_L1_Z), (-1.42, -8.90, FLOOR_L1_Z))
    #    Smooth EVA ramp (`Y = -14.000 -> -11.950`, `Z = 0.015 -> 0.760 m`)
    quad(walk_tris, (-1.24, SAS_RAMP_Y0, 0.015), (+1.24, SAS_RAMP_Y0, 0.015),
         (+1.24, SAS_LANDING_Y, FLOOR_L1_Z), (-1.24, SAS_LANDING_Y, FLOOR_L1_Z))
    #    Exterior ground entry apron (`Y = -15.20 -> -14.000`, `Z = 0.010 m`)
    quad(walk_tris, (-1.60, -15.20, 0.010), (+1.60, -15.20, 0.010),
         (+1.60, SAS_RAMP_Y0, 0.015), (-1.60, SAS_RAMP_Y0, 0.015))

    # 4. Curved NE Staircase Continuous Walkable Ramp (`22 deg -> 82 deg`, `R = 9.40 .. 11.20 m`, `Z = 0.760 -> 4.900 m`)
    #    Smoothly matches tread nosings so Walker glides cleanly up & down with max_step <= 0.08 m!
    a0_s, a1_s = math.radians(STAIR_ANG0_DEG), math.radians(STAIR_ANG1_DEG)
    for k in range(STAIR_STEPS):
        f0, f1 = k / STAIR_STEPS, (k + 1) / STAIR_STEPS
        sa0 = a0_s + (a1_s - a0_s) * f0
        sa1 = a0_s + (a1_s - a0_s) * f1
        z0 = FLOOR_L1_Z + (FLOOR_L2_Z - FLOOR_L1_Z) * f0
        z1 = FLOOR_L1_Z + (FLOOR_L2_Z - FLOOR_L1_Z) * f1
        quad(
            walk_tris,
            (STAIR_R_IN * math.cos(sa0), STAIR_R_IN * math.sin(sa0), z0),
            (STAIR_R_OUT * math.cos(sa0), STAIR_R_OUT * math.sin(sa0), z0),
            (STAIR_R_OUT * math.cos(sa1), STAIR_R_OUT * math.sin(sa1), z1),
            (STAIR_R_IN * math.cos(sa1), STAIR_R_IN * math.sin(sa1), z1),
        )

    # 5. Level 2 Elevated Canopy Skywalk Ring (`82 deg -> 350 deg`, `R = 8.40 .. 11.40 m`, `Z = 4.900 m`)
    n_l2w = 36
    al0, al1 = math.radians(L2_ANG_START_DEG), math.radians(L2_ANG_END_DEG)
    for k in range(n_l2w):
        b0 = al0 + (al1 - al0) * (k / n_l2w)
        b1 = al0 + (al1 - al0) * ((k + 1) / n_l2w)
        quad(
            walk_tris,
            (L2_R_IN * math.cos(b0), L2_R_IN * math.sin(b0), FLOOR_L2_Z),
            (L2_R_OUT * math.cos(b0), L2_R_OUT * math.sin(b0), FLOOR_L2_Z),
            (L2_R_OUT * math.cos(b1), L2_R_OUT * math.sin(b1), FLOOR_L2_Z),
            (L2_R_IN * math.cos(b1), L2_R_IN * math.sin(b1), FLOOR_L2_Z),
        )

    # --- B. SOLID WALL & BARRIER SURFACES (`wall_triangles`) ---
    # 1. Outer 16-sided Armored Drum Perimeter Wall (`Z = 0.0 .. 8.0 m`, cleanly open at +X collar & -Y SAS!)
    for k in range(N_SIDES):
        a0, a1, _ = facet_angles(k)
        p0 = (DRUM_R_IN * math.cos(a0), DRUM_R_IN * math.sin(a0))
        p1 = (DRUM_R_IN * math.cos(a1), DRUM_R_IN * math.sin(a1))
        if k == 0:
            # East +X collar opening: solid cheeks outside |Y| > 1.14 m
            wall_quad(p0, (DRUM_APOTHEM_IN, -1.14), 0.0, 4.6)
            wall_quad((DRUM_APOTHEM_IN, +1.14), p1, 0.0, 4.6)
            wall_quad(p0, p1, 4.6, 8.2)
        elif k == 12:
            # South -Y SAS opening: solid cheeks outside |X| > 1.45 m
            wall_quad(p0, (-SAS_HALF_W, -DRUM_APOTHEM_IN), 0.0, 4.6)
            wall_quad((+SAS_HALF_W, -DRUM_APOTHEM_IN), p1, 0.0, 4.6)
            wall_quad(p0, p1, 4.6, 8.2)
        else:
            wall_quad(p0, p1, 0.0, 8.2)

    # 2. East (+X) Collar Tunnel Side Walls (`Y = +-1.14 m`, `X = 11.40 .. 13.15 m`)
    for sy in (-1.0, +1.0):
        wall_quad((11.40, sy * 1.14), (13.15, sy * 1.14), FLOOR_L1_Z, 3.60)

    # 3. Front (-Y) 2-Door EVA SAS Chamber Walls + Inner Pocket Bulkhead (open strictly across doorway X in [-1.05, +1.05]!)
    wall_quad((-SAS_HALF_W, SAS_LANDING_Y), (-SAS_HALF_W, SAS_INNER_Y), 0.0, 3.60)
    wall_quad((+SAS_HALF_W, SAS_LANDING_Y), (+SAS_HALF_W, SAS_INNER_Y), 0.0, 3.60)
    # Inner SAS sliding pocket wall on +X side (`X = +1.06 .. +3.45` at `Y = -9.20 m`)
    wall_quad((+1.06, SAS_INNER_Y), (+3.45, SAS_INNER_Y), FLOOR_L1_Z, 3.50)
    wall_quad((-SAS_HALF_W, SAS_INNER_Y), (-1.06, SAS_INNER_Y), FLOOR_L1_Z, 3.50)
    # Ramp side curbs
    wall_quad((-1.28, SAS_RAMP_Y0), (-1.28, SAS_LANDING_Y), 0.0, 1.50)
    wall_quad((+1.28, SAS_RAMP_Y0), (+1.28, SAS_LANDING_Y), 0.0, 1.50)

    # 4. Central Botanical Oasis & Pond Barrier Ring (`R = 6.72 m`, keeps Walker cleanly on the Level 1 Promenade!)
    for k in range(32):
        a0 = math.tau * k / 32.0
        a1 = math.tau * (k + 1) / 32.0
        wall_quad((6.72 * math.cos(a0), 6.72 * math.sin(a0)),
                  (6.72 * math.cos(a1), 6.72 * math.sin(a1)), FLOOR_L1_Z, FLOOR_L1_Z + 1.80)

    # 5. Level 2 Canopy Skywalk Glass Balustrade Barriers (`R = 8.40 m` inner rail + `350 deg` SE balcony end rail!)
    for k in range(30):
        b0 = al0 + (al1 - al0) * (k / 30.0)
        b1 = al0 + (al1 - al0) * ((k + 1) / 30.0)
        wall_quad((L2_R_IN * math.cos(b0), L2_R_IN * math.sin(b0)),
                  (L2_R_IN * math.cos(b1), L2_R_IN * math.sin(b1)), FLOOR_L2_Z, FLOOR_L2_Z + 1.60)
    ae = math.radians(L2_ANG_END_DEG)
    wall_quad((L2_R_IN * math.cos(ae), L2_R_IN * math.sin(ae)),
              (L2_R_OUT * math.cos(ae), L2_R_OUT * math.sin(ae)), FLOOR_L2_Z, FLOOR_L2_Z + 1.60)

    # 6. Curved Staircase Inner & Outer Balustrade Side Walls (`22 deg -> 82 deg`)
    for r_sb in (STAIR_R_IN, STAIR_R_OUT):
        for k in range(13):
            f0, f1 = k / 13.0, (k + 1) / 13.0
            ba0 = a0_s + (a1_s - a0_s) * f0
            ba1 = a0_s + (a1_s - a0_s) * f1
            z0 = FLOOR_L1_Z + (FLOOR_L2_Z - FLOOR_L1_Z) * f0
            z1 = FLOOR_L1_Z + (FLOOR_L2_Z - FLOOR_L1_Z) * f1
            quad(
                wall_tris,
                (r_sb * math.cos(ba0), r_sb * math.sin(ba0), z0),
                (r_sb * math.cos(ba1), r_sb * math.sin(ba1), z1),
                (r_sb * math.cos(ba1), r_sb * math.sin(ba1), z1 + 1.40),
                (r_sb * math.cos(ba0), r_sb * math.sin(ba0), z0 + 1.40),
            )

    # 7. Level 2 Aeroponic Herb Tower Columns (compact square barrier around each tower at R = 10.72 m)
    for t_deg in AEROPONIC_TOWER_ANGLES_DEG:
        ta = math.radians(t_deg)
        tx, ty = AEROPONIC_TOWER_R * math.cos(ta), AEROPONIC_TOWER_R * math.sin(ta)
        r_t = 0.44
        pts_t = [(tx - r_t, ty - r_t), (tx + r_t, ty - r_t), (tx + r_t, ty + r_t), (tx - r_t, ty + r_t)]
        for i in range(4):
            wall_quad(pts_t[i], pts_t[(i + 1) % 4], FLOOR_L2_Z, FLOOR_L2_Z + 2.40)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}) + "\n", encoding="utf8")

    # --- C. WALK SPEC (`walk_spec.json` — STRICTLY OMITTING "instances"!) ---
    def densify(pts, max_step=2.4):
        out = [[round(pts[0][0], 3), round(pts[0][1], 3), round(pts[0][2], 3)]]
        for b in pts[1:]:
            va, vb = Vector(out[-1]), Vector(b)
            n = max(1, int(math.ceil((vb - va).length / max_step)))
            for k in range(1, n + 1):
                p = va.lerp(vb, k / n)
                out.append([round(p.x, 3), round(p.y, 3), round(p.z, 3)])
        return out

    fz = FLOOR_L1_Z
    z2 = FLOOR_L2_Z
    # Route 1: Outside -Y EVA ramp -> BOTH SAS doors -> Level 1 Botanical Promenade (full 360 loop!) ->
    #          Curved NE Staircase -> 268-deg Level 2 Canopy Skywalk -> back down stairs -> East +X Collar!
    r_prom = 8.15   # Generous clear walking radius on L1 boardwalk (clear of R=6.72 oasis & R=10.65 benches/lab & stairs R=9.40!)
    pts_full = [
        [0.00, -14.80, 0.010],
        [0.00, -14.00, 0.015],
        [0.00, -12.98, 0.388],
        [0.00, -11.95, fz],
        [0.00, -11.75, fz],          # Through Door #1 `biodome_airlock_outer`
        [0.00, -10.48, fz],          # Inside 2.55 m EVA/quarantine SAS chamber
        [0.00,  -9.20, fz],          # Through Door #2 `biodome_airlock_inner`
        [0.00,  -8.05, fz],          # South botanical boardwalk plaza overlooking pond!
    ]
    # Walk clockwise West -> North -> East around Level 1 Promenade (`-90 deg -> -180 -> -270 -> -345 deg`)
    for deg in (-105, -135, -165, -195, -225, -255, -285, -315, -345):
        a = math.radians(deg)
        pts_full.append([r_prom * math.cos(a), r_prom * math.sin(a), fz])
    # Approach foot of NE Curved Staircase (`ang = +15 deg -> +22 deg` at `R = 10.30 m`)
    pts_full.append([9.40 * math.cos(math.radians(15.0)), 9.40 * math.sin(math.radians(15.0)), fz])
    pts_full.append([STAIR_R_MID * math.cos(math.radians(19.0)), STAIR_R_MID * math.sin(math.radians(19.0)), fz])
    # Ascend Curved NE Staircase (`22 deg -> 82 deg`, smooth samples!)
    for k in range(11):
        f = k / 10.0
        a = math.radians(STAIR_ANG0_DEG + (STAIR_ANG1_DEG - STAIR_ANG0_DEG) * f)
        pts_full.append([STAIR_R_MID * math.cos(a), STAIR_R_MID * math.sin(a), fz + (z2 - fz) * f])
    # Walk 268-deg Level 2 Canopy Skywalk (`R = 9.45 m`, clear of R=8.40 glass rail & R=10.72 aeroponic towers & West chairs!)
    r_l2_walk = 9.45
    for deg in (96, 120, 148, 176, 204, 232, 260, 288, 316, 338):
        a = math.radians(deg)
        pts_full.append([r_l2_walk * math.cos(a), r_l2_walk * math.sin(a), z2])
    # Return along Level 2 Skywalk back to top of stairs (`82 deg`)
    for deg in (316, 288, 260, 232, 204, 176, 148, 120, 96, 82):
        a = math.radians(deg)
        pts_full.append([STAIR_R_MID * math.cos(a) if deg == 82 else r_l2_walk * math.cos(a),
                         STAIR_R_MID * math.sin(a) if deg == 82 else r_l2_walk * math.sin(a), z2])
    # Descend Curved NE Staircase back to Level 1
    for k in range(1, 11):
        f = 1.0 - k / 10.0
        a = math.radians(STAIR_ANG0_DEG + (STAIR_ANG1_DEG - STAIR_ANG0_DEG) * f)
        pts_full.append([STAIR_R_MID * math.cos(a), STAIR_R_MID * math.sin(a), fz + (z2 - fz) * f])
    # Walk straight into East (+X) Pressurized Docking Collar (`x = +12.25` door -> `+13.05` lunar_tube handoff!)
    pts_full.extend([
        [9.80,  +2.60, fz],
        [9.80,   0.00, fz],
        [11.40,  0.00, fz],
        [12.25,  0.00, fz],          # Through Door #3 `biodome_collar_door`
        [13.05,  0.00, fz],          # Seamless handoff into docked `lunar_tube` at Z = 0.760 m!
    ])

    # Route 2: Direct Pressurized Street Entry (+X Collar -> South Promenade -> Pond View -> SAS Inner Door)
    pts_collar = [
        [13.05,  0.00, fz],
        [12.25,  0.00, fz],
        [10.20,  0.00, fz],
        [r_prom * math.cos(math.radians(-15.0)), r_prom * math.sin(math.radians(-15.0)), fz],
        [r_prom * math.cos(math.radians(-42.0)), r_prom * math.sin(math.radians(-42.0)), fz],
        [r_prom * math.cos(math.radians(-68.0)), r_prom * math.sin(math.radians(-68.0)), fz],
        [0.00,  -8.05, fz],
    ]

    # CRITICAL: walk_spec.json OMITS "instances"!
    walk_spec = {
        "id": "lunar_biodome",
        "routes": [
            {"name": "sas_promenade_skywalk_and_collar", "prepend_access": False, "points": densify(pts_full, 2.3)},
            {"name": "collar_to_pond_and_sas",           "prepend_access": False, "points": densify(pts_collar, 2.3)},
        ],
        "door_checks": [
            {"name": "biodome_airlock_outer", "from": [0.00, -12.15, fz], "to": [0.00, -10.60, fz]},
            {"name": "biodome_airlock_inner", "from": [0.00, -10.30, fz], "to": [0.00,  -8.10, fz]},
            {"name": "biodome_collar_door",   "from": [11.20,  0.00, fz], "to": [13.05,  0.00, fz]},
        ],
        "barriers": [
            {"name": "west_drum_armor_wall",     "from": [-9.20,  0.00, fz], "to": [-13.40,  0.00, fz]},
            {"name": "north_drum_armor_wall",    "from": [ 0.00, +9.20, fz], "to": [  0.00, +13.40, fz]},
            {"name": "central_pond_oasis_rim",   "from": [ 0.00, -8.00, fz], "to": [  0.00,  -4.50, fz]},
            {"name": "sas_east_wall",            "from": [ 0.00, -10.50, fz], "to": [ +2.60, -10.50, fz]},
            {"name": "l2_inner_glass_rail",      "from": [-9.60,  0.00, z2], "to": [ -6.80,   0.00, z2]},
            {"name": "l2_outer_dome_wall",       "from": [-9.60,  0.00, z2], "to": [-13.20,   0.00, z2]},
            {"name": "l2_se_balcony_end_rail",   "from": [ 9.40 * math.cos(math.radians(-22.0)), 9.40 * math.sin(math.radians(-22.0)), z2],
                                                 "to":   [ 9.40 * math.cos(math.radians( +2.0)), 9.40 * math.sin(math.radians( +2.0)), z2]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 9: Zero-Conflict UV1 Packing & 128-spp Cycles OPTIX GI Lightmap Bake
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
            island_margin=0.0014, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
        )
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")

        for shape, margin in [
            ("CONCAVE", 0.0022), ("CONCAVE", 0.0030),
            ("CONVEX", 0.0032), ("AABB", 0.0038), ("AABB", 0.0054),
        ]:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            gc.collect()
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


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=128, device="GPU"):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    lock_ctx = gpu_lock(GPU_LOCK_PATH, owner="lunar-biodome-bake") if device == "GPU" else contextlib.nullcontext()
    with lock_ctx:
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        if device == "GPU":
            prefs = bpy.context.preferences.addons["cycles"].preferences
            try:
                prefs.compute_device_type = "OPTIX"
                prefs.get_devices()
                for d in prefs.devices:
                    d.use = (d.type == "OPTIX")
                scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
            except Exception:
                scene.cycles.device = "CPU"
        else:
            scene.cycles.device = "CPU"
        print(f"Cycles bake device={scene.cycles.device}, samples={samples}", flush=True)
        scene.cycles.samples = samples
        scene.cycles.use_denoising = False
        scene.cycles.max_bounces = 5
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 2
        scene.cycles.transmission_bounces = 2
        scene.cycles.texture_limit_render = "512"
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        # Neutral lunar basalt ground plane for bounce occlusion
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=100.0)
        bmesh.ops.translate(bm_g, vec=(0.0, 0.0, -0.05), verts=bm_g.verts)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.14, 0.14, 0.15, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.96
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        # Hide transparent glass & water during GI bake so sky & practical halos illuminate cleanly!
        hidden = []
        for nm in ("architectural_glass", "hydroponic_pond_water"):
            o = bpy.data.objects.get(nm)
            if o:
                o.hide_render = True
                hidden.append(o)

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
            luma = np.clip(0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2], 0.0, 12.0)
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

        print("BAKE 1/3: Cycles OPTIX Short-Range Architectural AO (1.8 m, interiors crisp & luminous)...", flush=True)
        # Flush emissive LED light strips & panels must not cast dark AO halos onto the ceilings/floors they illuminate!
        ao_hidden_leds = []
        for o in bake_objs:
            if "_leds_" in o.name:
                o.hide_render = True
                o.select_set(False)
                ao_hidden_leds.append(o)
        ao_saved_links = []
        seen_ao = set()
        for o in bake_objs:
            for slot in o.material_slots:
                m = slot.material
                if not m or m in seen_ao or not m.node_tree:
                    continue
                seen_ao.add(m)
                nt = m.node_tree
                out_m = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if not out_m:
                    continue
                prev_sock = out_m.inputs["Surface"].links[0].from_socket if out_m.inputs["Surface"].links else None
                ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
                ao_n.samples = 16
                ao_n.inputs["Distance"].default_value = 0.95
                em_n = nt.nodes.new("ShaderNodeEmission")
                em_n.inputs["Strength"].default_value = 1.0
                nt.links.new(ao_n.outputs["AO"], em_n.inputs["Color"])
                nt.links.new(em_n.outputs["Emission"], out_m.inputs["Surface"])
                ao_saved_links.append((nt, out_m, prev_sock, ao_n, em_n))

        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="EMIT")
        ao_raw, bake_mask = read_bake(img_ao)
        bpy.data.images.remove(img_ao)
        for o in ao_hidden_leds:
            o.hide_render = False
            o.select_set(True)
        for nt, out_m, prev_sock, ao_n, em_n in ao_saved_links:
            if prev_sock is not None:
                nt.links.new(prev_sock, out_m.inputs["Surface"])
            nt.nodes.remove(ao_n)
            nt.nodes.remove(em_n)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.86)

        print("BAKE 2/3: Cycles OPTIX Sky Hemisphere Visibility GI...", flush=True)
        saved_emit, saved_metal = [], []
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
        bpy.data.images.remove(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.55)

        print("BAKE 3/3: Cycles OPTIX Full-Spectrum Botanical Halo, Skywalk & SAS LampGI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.5

        # High-output Moon 1 interior botanical LampGI rig so ALL floors, soffit, drum liner & SAS bake R>=0.60, B>=0.82!
        bake_lights = []
        light_defs = [
            # Suspended Central Full-Spectrum Botanical Halos (soaring skylight core!)
            ("_BL_HaloTop",  ( 0.00,  0.00, 12.10), 16000, 2.60, (1.00, 0.94, 0.84)),
            ("_BL_HaloMid",  ( 0.00,  0.00,  9.30), 11000, 2.20, (1.00, 0.92, 0.82)),
            ("_BL_Forest",   ( 0.00,  0.50,  5.60),  6500, 1.80, (1.00, 0.93, 0.84)),
            # East (+X) Pressurized Docking Collar Passage
            ("_BL_CollarIn", (+11.80, 0.00,  2.95),  1800, 0.70, (1.00, 0.84, 0.62)),
            ("_BL_CollarOut",(+12.68, 0.00,  2.95),  1500, 0.65, (1.00, 0.80, 0.56)),
            # Front (-Y) Enclosed 2-Door EVA / Quarantine SAS Chamber (bright crisp decon illumination!)
            ("_BL_SAS_Mid",  ( 0.00, -10.48, 2.78),  2200, 0.65, (0.96, 0.96, 1.00)),
            ("_BL_SAS_Out",  ( 0.00, -12.35, 2.65),   950, 0.55, (1.00, 0.78, 0.44)),
            # NE Curved Staircase Illumination
            ("_BL_StairLo",  ( 9.30,  +4.65, 3.20),  2800, 1.00, (1.00, 0.90, 0.76)),
            ("_BL_StairHi",  ( 5.40,  +8.80, 6.40),  3400, 1.15, (1.00, 0.92, 0.80)),
        ]
        # 12 Promenade Under-Skywalk Soffit Ring Lights (bathe L1 slate/oak deck, inner drum liner & L2 soffit!)
        for k in range(12):
            ang = math.tau * k / 12.0
            light_defs.append((
                f"_BL_L1_{k:02d}",
                (9.45 * math.cos(ang), 9.45 * math.sin(ang), 3.15),
                3200, 1.25, (1.00, 0.91, 0.78),
            ))
        # 10 Elevated Level 2 Canopy Skywalk & Aeroponic Herb Tower Lights!
        for k in range(10):
            ang = math.radians(L2_ANG_START_DEG + 10.0 + (L2_ANG_END_DEG - L2_ANG_START_DEG - 20.0) * (k / 9.0))
            light_defs.append((
                f"_BL_L2_{k:02d}",
                (9.65 * math.cos(ang), 9.65 * math.sin(ang), 7.35),
                4200, 1.45, (1.00, 0.94, 0.84),
            ))

        for lname, loc, energy, radius, col in light_defs:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = col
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
        bpy.data.images.remove(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.12)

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
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    p.add_argument("--bake-device", choices=("CPU", "GPU"), default="GPU")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    bpy.context.preferences.edit.use_global_undo = False

    mats = build_biodome_materials(a.scans)
    drum_objs, bm_gl = build_lower_armored_drum(mats)
    dome_objs = build_geodesic_dome_and_halos(mats, bm_gl)
    collar_objs = build_east_docking_collar(mats)
    sas_objs = build_front_eva_sas(mats)
    (doors_path, doors_sha), door_records = export_biodome_doors(mats, a.out)
    oasis_objs = build_level1_botanical_oasis(mats)
    l2_objs = build_level2_skywalk_and_stairs(mats, bm_gl)

    # Link single unified planar `architectural_glass` mesh (`max_warp_mm == 0.0000 mm`!)
    bmesh.ops.recalc_face_normals(bm_gl, faces=bm_gl.faces)
    glass_obj = hst.link_mesh("architectural_glass", bm_gl, mats["glass"], smooth=False, uv_scale=0.35)

    all_objs = [*drum_objs, *dome_objs, *collar_objs, *sas_objs, *oasis_objs, *l2_objs, glass_obj]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "lunar_biodome"
        print(f"  Part {o.name:30s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    print(
        f"AAA lunar_biodome: {len(all_objs)} parts, {total_tris:,} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"span={np.round(span, 4).tolist()}",
        flush=True,
    )

    if total_tris > 55000:
        raise ValueError(f"Architecture exceeds LOD0 budget ({total_tris} > 55000)")
    if abs(lo[2]) > 0.002:
        raise ValueError(f"Ground datum lo[2] must be 0.000, got {lo[2]:.4f}")
    if not (abs(lo[0] - TARGET_X_MIN) <= 0.08 and abs(hi[0] - TARGET_X_MAX) <= 0.08
            and abs(lo[1] - TARGET_Y_MIN) <= 0.08 and abs(hi[1] - TARGET_Y_MAX) <= 0.08
            and abs(hi[2] - TARGET_Z_MAX) <= 0.08):
        raise ValueError(f"Bounds out of exact target envelope [-14..14, -14..14, 0..17]: lo={lo}, hi={hi}")

    col_path = export_walkable_collision(a.out)
    if a.bake:
        lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples, device=a.bake_device)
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
        "id": "lunar_biodome",
        "kind": "biodome",
        "label": "Grand Biodôme Botanique Lunaire",
        "floors": 2,
        "z_floor": FLOOR_L1_Z,
        "z_mezzanine": FLOOR_L2_Z,
        "collar_east": {
            "axis_y": COLLAR_Y,
            "z_center": COLLAR_Z_CENTER,
            "ring_face_depth_m": 1.04,
            "ring_face_x": COLLAR_RING_FACE_X,
            "r_bore": COLLAR_R_BORE,
            "r_recv": COLLAR_R_RECV,
            "r_sleeve": COLLAR_R_SLEEVE,
            "r_flange": COLLAR_R_FLANGE,
            "floor_z": FLOOR_L1_Z,
        },
        "eva_sas_south": {
            "axis_x": SAS_CX,
            "outer_door_y": SAS_OUTER_Y,
            "inner_door_y": SAS_INNER_Y,
            "chamber_depth_m": round(abs(SAS_INNER_Y - SAS_OUTER_Y), 3),
            "ramp_toe_y": SAS_RAMP_Y0,
            "floor_z": FLOOR_L1_Z,
        },
        "backend": "Direction B (steel & armour) 17 m faceted geodesic pressurized lunar botanical biodome + 2-level Canopy Skywalk + 2-door EVA SAS + +X docking collar + multi-strata 2K CC0 botanical forest",
        "neural_mesh": False,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], 0.015]],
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
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            "interactive_doors.py": hst.sha256_file(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": hst.sha256_file(Path(hst.__file__)),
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
