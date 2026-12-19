"""AAA Direction B ("steel and armour") 28 m tall, 4-level walkable vertical landmark generator for
`lunar_control_tower` ("Tour de controle & observatoire lunaire", Moon 1 Lunar Spaceport & Colony).

Architecture Layer (Layer 1 of 3):
  - Exact Bounds: `X in [-8.000, +8.000]`, `Y in [-8.000, +8.000]`, `Z in [0.000, 28.000]`
    (`16.000 x 16.000 x 28.000 m`, `lo[2] = 0.000`, `hi[2] = 28.000`).
  - Armored chamfered octagonal plinth (`Z = 0.000..0.760 m`) with sintered-regolith corner
    radiation skirts and symmetrical twin smooth walkable EVA approach ramps along the `-Y` south
    plinth edge (`Z = 0.000 -> 0.760 m`, `6.50 m` run -> `11.69% <= 12.0%` slope!) rising to the
    illuminated front threshold plaza.
  - Monolithic 100% closed watertight octagonal titanium-steel central core (`Tower_Core_Armor_Shell`,
    `R_in = 4.08 m`, `R_out = 4.48 m`, `Z = 0.760..18.000 m`, `0` non-manifold edges, `0` boundary
    edges) braced by 4 sweeping diagonal external structural buttress legs (`45, 135, 225, 315 deg`)
    with bolted gusset plates, recessed Gold-MLI thermal blanket pockets, vertical amber LED accent
    bars, and twin brushed-steel conduit risers.
  - Synchronized `-X` Pressurized Docking Collar (`COLLAR = (0.0, 1.04)`, exact `#193` contract):
    `Y = 0.000 m`, `Z_center = 2.500 m`, `Z_floor = 0.760 m`, mating face `x = -6.960 m` (dark-steel
    outer sleeve `R_sleeve = 2.15 m / R_flange = 2.30 m` reaching `x = -8.000 m`, 100% enclosed dark
    steel exterior, inner bore `R = 1.72 m`, deck width `2.24 m`, interactive `CITYDOR1` sliding door
    `tower_collar_door`).
  - Mandatory TRUE 2-Door Pressurized EVA Airlock (SAS) on `-Y`:
    `tower_airlock_outer` (`CITYDOR1` armored spoked vault hatch at `Y = -6.86 m`, framed by yellow/
    black hazard chevrons & overhead amber beacon) -> enclosed `2.56 m` deep pressurized EVA SAS
    vestibule (`Y = -6.86..-4.30 m`, grated dust-trap floor, recessed twin EVA suit racks, O2/N2
    pressure equalization manifold, glowing cyan/amber cycle display, overhead air-shower ring) ->
    `tower_airlock_inner` (`CITYDOR1` glazed sliding pressure door at `Y = -4.28 m`) into Level 1.
  - 4 Walkable Pressurized Interior Levels connected by a wide (`1.45 m` clear) illuminated helical
    perimeter stairwell (`max_step = 0.153 m <= 0.165 m`, headroom `>= 2.58 m >> 2.35 m`):
      * Level 1 (`Z = 0.760 m`): Ground Operations Lobby (security check-in desk, illuminated Moon 1
        tactical base map, handrails, spaces for real 2K CC0 potted greenery).
      * Level 2 (`Z = 6.200 m`): Telemetry & Server Operations Deck (5 glowing cyan server blade
        racks, patch panels, diagnostic console desk, panoramic vertical slit windows).
      * Level 3 (`Z = 12.000 m`): Mission Planning & Crew Briefing Deck (curved oak/titanium briefing
        table, wall tactical mission displays, wide observation windows).
      * Level 4 (`Z = 18.000 m`): 360-degree Cantilevered Armored Flight-Control Cab flaring out to
        `13.60 m` diameter (`Z = 18.00..23.20 m`) with 12 strictly planar downward-angled (`11.5 deg`)
        anti-glare panoramic windows (`arch_glass`, `0.0000 mm` warp!), entered through 4th `CITYDOR1`
        door `cab_access_door`, wrap-around dark-titanium & oak ATC consoles with glowing radar/pad-dome
        telemetry screens, central Orbital Trajectory Holo-Table, and recessed aerospace LED ceiling halo.
  - Rooftop Crown (`Z = 23.20..28.000 m`): phased-array radar radome, steerable orbital tracking
    parabolic dish, and central lightning/comms spire with glowing crimson aviation strobes reaching
    exact `Z = 28.000 m`.
  - DX12 Normals & Luminous Moon 1 GI: 100% explicit inward/downward ceiling normals (`nz < 0`),
    100% upward floor normals (`nz > 0`), low-metallic interior finishes (`0.04..0.10`), 0-overlap
    1024x1024 UV1 layout, 128-spp Cycles OPTIX short-range `1.8 m` AO + bright Lambertian LampGI
    (serialized via `G:/ExoluneAssets/gpu_shared.lock`).

Usage:
  blender -b -t 6 --python-exit-code 1 -P tools/city/build_lunar_control_tower.py -- \
      --out G:/ExoluneAssets/lune-aaa-2026-12-19/models/lunar_control_tower --bake --bake-samples 128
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

TMP_DEFAULT = Path(r"G:/ExoluneAssets/lune-aaa-2026-12-19/tmp")
os.environ["TMP"] = str(TMP_DEFAULT)
os.environ["TEMP"] = str(TMP_DEFAULT)
TMP_DEFAULT.mkdir(parents=True, exist_ok=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if Path(r"E:/ExoluneTools/city-python").is_dir():
    sys.path.append(r"E:/ExoluneTools/city-python")

import hero_shell_tripo as hst
import interactive_doors

# ---------------------------------------------------------------------------
# Strict Bounds, Datum & Atmospheric Docking Contracts
# ---------------------------------------------------------------------------
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/gpu_shared.lock")
Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact model bounds: 16.000 x 16.000 x 28.000 m
HALF_XY = 8.000
Z_MIN = 0.000
Z_MAX = 28.000

# 4 Walkable Floor Elevations (exact brief datums!)
Z_L1 = 0.760    # Ground Operations Lobby, EVA SAS & -X Pressurized Collar deck
Z_L2 = 6.200    # Telemetry & Server Operations Deck (rise = 5.440 m)
Z_L3 = 12.000   # Mission Planning & Crew Briefing Deck (rise = 5.800 m)
Z_L4 = 18.000   # 360-deg Cantilevered Flight-Control Cab (rise = 6.000 m)
SLAB_THICK = 0.280

# Flight-Control Cab & Roof Crown Datums
Z_CAB_SILL = 18.880
Z_CAB_CEIL = 22.800
Z_CAB_ROOF = 23.200
R_CAB_FLOOR = 6.150       # Inner usable floor radius at Level 4
R_CAB_SILL_OUT = 6.200    # Outer wall radius at sill Z = 18.88
R_CAB_TOP_OUT = 6.800     # Exact 13.60 m outer diameter at cornice Z = 22.80..23.20!

# Octagonal Central Core Shaft (Levels 1..3, Z = 0.760..18.000)
CORE_R_IN = 4.080         # Inner apothem (flat wall distance from origin -> flat width 3.38 m!)
CORE_WALL = 0.400         # Heavy armored titanium pressure wall
CORE_R_OUT = CORE_R_IN + CORE_WALL  # 4.480 m (~4.4 m brief)

# Illuminated Helical Perimeter Stairwell (identical angular span on every floor!)
STAIR_R_IN = 2.350        # Inner handrail/balustrade radius
STAIR_R_OUT = 3.850       # Clear walking track outer radius (1.50 m clear width >= 1.35 m!)
STAIR_R_MID = 0.5 * (STAIR_R_IN + STAIR_R_OUT)  # 3.100 m
STAIR_THETA0_DEG = 30.0   # Climb starts at +30 deg (ENE)
STAIR_THETA1_DEG = 290.0  # Climb ends at +290 deg (SSE) -> span = 260 deg!
STAIR_CUT_DEG0 = 115.0    # Slab stairwell cutout angular start (gives >= 3.35 m headroom!)
STAIR_CUT_DEG1 = 290.0    # Slab stairwell cutout angular end

# -X Synchronized Pressurized Docking Collar (COLLAR = (0.0, 1.04), #193 & #236)
COLLAR_Y = 0.000
COLLAR_INSET = 1.040
COLLAR_FACE_X = -(HALF_XY - COLLAR_INSET)  # -6.960 m exact!
COLLAR_Z_CENTER = 2.500
COLLAR_R_FLANGE = 2.300
COLLAR_R_SLEEVE = 2.150
COLLAR_R_RECV = 2.020
COLLAR_R_BORE = 1.720
COLLAR_WALK_HW = 1.120    # 2.24 m clear deck width
COLLAR_DOOR_X = -5.850
COLLAR_DOOR_W = 2.160
COLLAR_DOOR_H = 2.340     # Z = 0.760..3.100 m

# -Y Mandatory True 2-Door Pressurized EVA Airlock (SAS) & Twin <= 12% EVA Ramps
SAS_INNER_Y = -4.280      # tower_airlock_inner door plane (inside South core wall)
SAS_OUTER_Y = -6.860      # tower_airlock_outer vault hatch plane (2.58 m SAS depth!)
SAS_INT_HW = 1.680        # 3.36 m wide pressurized SAS interior
SAS_EXT_HW = 2.040        # 4.08 m outer armored SAS casing
SAS_CEIL_Z = 3.500        # 2.74 m interior SAS ceiling headroom
SAS_ROOF_Z = 3.920        # Outer armored SAS roof
SAS_DOOR_W = 1.800
SAS_DOOR_H = 2.340        # Z = 0.760..3.100 m

PLAZA_HALF_X = 1.500      # Flat threshold plaza X in [-1.50, +1.50], Y in [-8.00, -6.86]
RAMP_Y0 = -8.000          # South edge of plinth
RAMP_Y1 = -6.280          # North edge of twin EVA ramps (width = 1.72 m, clear 1.54 m!)
RAMP_X_END = HALF_XY      # 8.000 m -> run = 6.50 m -> slope = 0.760/6.50 = 11.69% <= 12%!

# Level 4 Flight-Control Cab Access Door (`cab_access_door`)
CAB_DOOR_X = 3.850
CAB_DOOR_Y0 = -0.750
CAB_DOOR_Y1 = 0.750       # 1.50 m clear width
CAB_DOOR_H = 2.320        # Z = 18.000..20.320 m

DOOR_HANDLE_H = 1.050
MAX_LOD0_TRIS = 54000


# ---------------------------------------------------------------------------
# Blocking Shared GPU Lock & Hashing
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
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def gpu_lock(lock_path: Path = None, owner: str = "lunar-control-tower", poll_s: float = 3.0):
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


def sha256_stream(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Clean CAD BMesh Helpers (Watertight Solids & Explicit Normal Controls)
# ---------------------------------------------------------------------------
def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])
    return res["verts"]


def add_cylinder(bm: bmesh.types.BMesh, center, r1, r2, depth, segs=16, rot=None, cap_ends=True):
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segs,
        radius1=r1,
        radius2=r2,
        depth=depth,
    )
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])
    return res["verts"]


def add_tube(bm: bmesh.types.BMesh, a, b, radius, segs=10, cap_ends=True):
    va, vb = Vector(a), Vector(b)
    d = vb - va
    ln = d.length
    if ln < 1e-5:
        return
    rot = d.normalized().to_track_quat("Z", "X").to_matrix().to_4x4()
    add_cylinder(bm, 0.5 * (va + vb), radius, radius, ln, segs=segs, rot=rot, cap_ends=cap_ends)


def add_beam(bm: bmesh.types.BMesh, a, b, width, height, up=Z_AXIS):
    va, vb = Vector(a), Vector(b)
    d = vb - va
    ln = d.length
    if ln < 1e-5:
        return
    u = d / ln
    up_v = Vector(up)
    side = u.cross(up_v)
    if side.length < 1e-4:
        side = u.cross(Vector((1.0, 0.0, 0.0)))
    side.normalize()
    up_o = side.cross(u).normalized()
    rot = Matrix((
        (u.x, side.x, up_o.x, 0.0),
        (u.y, side.y, up_o.y, 0.0),
        (u.z, side.z, up_o.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    add_box(bm, 0.5 * (va + vb), (ln, width, height), rot=rot)


def add_prism(bm: bmesh.types.BMesh, xy_ring, z0, z1):
    """Closed watertight extruded vertical prism from CCW 2D polygon ring [(x, y), ...]."""
    n = len(xy_ring)
    if n < 3 or z1 <= z0 + 1e-6:
        return
    # Ensure CCW winding in XY
    area2 = sum(
        xy_ring[i][0] * xy_ring[(i + 1) % n][1] - xy_ring[(i + 1) % n][0] * xy_ring[i][1]
        for i in range(n)
    )
    pts = list(xy_ring) if area2 > 0 else list(reversed(xy_ring))
    vb = [bm.verts.new((p[0], p[1], z0)) for p in pts]
    vt = [bm.verts.new((p[0], p[1], z1)) for p in pts]
    bm.faces.new(tuple(reversed(vb)))  # bottom (nz = -1)
    bm.faces.new(tuple(vt))            # top (nz = +1)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vb[i], vb[j], vt[j], vt[i]))


def add_frustum_ring(bm: bmesh.types.BMesh, r_b_in, r_b_out, r_t_in, r_t_out, z0, z1, segs=12, phase=0.0):
    """Closed watertight hollow frustum ring (e.g. cab belly, cornice, ceiling halo)."""
    angs = [phase + math.tau * k / segs for k in range(segs)]
    vbi = [bm.verts.new((r_b_in * math.cos(a), r_b_in * math.sin(a), z0)) for a in angs]
    vbo = [bm.verts.new((r_b_out * math.cos(a), r_b_out * math.sin(a), z0)) for a in angs]
    vti = [bm.verts.new((r_t_in * math.cos(a), r_t_in * math.sin(a), z1)) for a in angs]
    vto = [bm.verts.new((r_t_out * math.cos(a), r_t_out * math.sin(a), z1)) for a in angs]
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((vbo[k], vbo[kn], vto[kn], vto[k]))  # outer
        bm.faces.new((vti[k], vti[kn], vbi[kn], vbi[k]))  # inner
        bm.faces.new((vbi[k], vbi[kn], vbo[kn], vbo[k]))  # bottom (-Z)
        bm.faces.new((vto[k], vto[kn], vti[kn], vti[k]))  # top (+Z)


def add_annular_x(bm: bmesh.types.BMesh, x0, x1, yc, zc, r_in, r_out, segs=28, clip_z_min=None):
    """Closed cylindrical sleeve/flange extruded along X (for -X pressurized collar)."""
    if x1 < x0:
        x0, x1 = x1, x0
    angs = [math.tau * k / segs for k in range(segs)]
    vi0, vo0, vi1, vo1 = [], [], [], []
    for a in angs:
        cy, cz = math.cos(a), math.sin(a)
        yi, zi = yc + r_in * cy, zc + r_in * cz
        yo, zo = yc + r_out * cy, zc + r_out * cz
        if clip_z_min is not None:
            zi = max(zi, clip_z_min)
            zo = max(zo, clip_z_min)
        vi0.append(bm.verts.new((x0, yi, zi)))
        vo0.append(bm.verts.new((x0, yo, zo)))
        vi1.append(bm.verts.new((x1, yi, zi)))
        vo1.append(bm.verts.new((x1, yo, zo)))
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((vo0[k], vo0[kn], vo1[kn], vo1[k]))
        bm.faces.new((vi0[kn], vi0[k], vi1[k], vi1[kn]))
        bm.faces.new((vi0[k], vo0[k], vo0[kn], vi0[kn]))
        bm.faces.new((vo1[k], vi1[k], vi1[kn], vo1[kn]))


def add_arc_shell_x(bm: bmesh.types.BMesh, x0, x1, yc, zc, r_in, r_out, a0, a1, segs=20):
    """Closed watertight partial cylindrical shell along X spanning angles a0..a1 (y = cos, z = sin)."""
    if x1 < x0:
        x0, x1 = x1, x0
    angs = [a0 + (a1 - a0) * k / segs for k in range(segs + 1)]
    vi0, vo0, vi1, vo1 = [], [], [], []
    for a in angs:
        cy, cz = math.cos(a), math.sin(a)
        vi0.append(bm.verts.new((x0, yc + r_in * cy, zc + r_in * cz)))
        vo0.append(bm.verts.new((x0, yc + r_out * cy, zc + r_out * cz)))
        vi1.append(bm.verts.new((x1, yc + r_in * cy, zc + r_in * cz)))
        vo1.append(bm.verts.new((x1, yc + r_out * cy, zc + r_out * cz)))
    for k in range(segs):
        kn = k + 1
        bm.faces.new((vo0[k], vo0[kn], vo1[kn], vo1[k]))
        bm.faces.new((vi0[kn], vi0[k], vi1[k], vi1[kn]))
        bm.faces.new((vi0[k], vo0[k], vo0[kn], vi0[kn]))
        bm.faces.new((vo1[k], vi1[k], vi1[kn], vo1[kn]))
    bm.faces.new((vi0[0], vi1[0], vo1[0], vo0[0]))
    bm.faces.new((vo0[-1], vo1[-1], vi1[-1], vi0[-1]))


def add_quad_with_normal(bm: bmesh.types.BMesh, pts, desired_n: Vector):
    """Create a strictly oriented quad whose geometric normal aligns with desired_n."""
    p = [Vector(q) for q in pts]
    n = (p[1] - p[0]).cross(p[2] - p[0])
    if n.length < 1e-9:
        return None
    if n.dot(desired_n) < 0.0:
        p = [p[0], p[3], p[2], p[1]]
    return bm.faces.new(tuple(bm.verts.new(q) for q in p))


def enforce_outward_closed_components(bm: bmesh.types.BMesh) -> int:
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
                vs = f.verts
                for i in range(1, len(vs) - 1):
                    vol += vs[0].co.dot(vs[i].co.cross(vs[i + 1].co)) / 6.0
            if vol < 0.0:
                bmesh.ops.reverse_faces(bm, faces=comp)
                flipped += 1
    bm.normal_update()
    return flipped


def oct_radius_at(theta_rad: float, apothem: float) -> float:
    """Exact radial distance from origin to the flat octagon with faces normal to 0, 45, 90, ... deg."""
    sector = ((theta_rad + math.pi / 8.0) % (math.pi / 4.0)) - math.pi / 8.0
    return apothem / max(0.5, math.cos(sector))


# ---------------------------------------------------------------------------
# Stage 0: Direction B AAA PBR Materials (ONLY 2K scans in G:/ExoluneAssets/arch-scans!)
# ---------------------------------------------------------------------------
def build_tower_materials(scans: Path) -> dict:
    return {
        # Primary exterior aerospace dark brushed titanium armor hull
        "hull_titanium": hst.make_pbr_material(
            "hull_titanium", "satin_metal",
            tint=(0.24, 0.27, 0.31), rough=0.38, metal=0.78,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.22, tex_mix=0.45,
        ),
        # Darker reinforced steel buttress ribs, cab cantilever & collar sleeves
        "armor_rib": hst.make_pbr_material(
            "armor_rib", "satin_metal",
            tint=(0.14, 0.16, 0.19), rough=0.34, metal=0.84,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.24, tex_mix=0.44,
        ),
        # Deep machined gunmetal for mullions, radar yoke, hardware & server cabinets
        "gunmetal": hst.make_pbr_material(
            "gunmetal", "bronze",
            tint=(0.09, 0.10, 0.12), rough=0.36, metal=0.78,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.18, tex_mix=0.38,
        ),
        # Brushed stainless/chrome steel for handrails, conduit risers, O2 cylinders, dish & handwheel
        "steel": hst.make_pbr_material(
            "satin_metal", "satin_metal",
            tint=(0.68, 0.71, 0.75), rough=0.24, metal=0.92,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.32,
        ),
        # Iconic aerospace Gold-MLI (Multi-Layer Insulation) thermal blanket foil
        "gold_mli": hst.make_pbr_material(
            "gold_mli", "bronze",
            tint=(0.86, 0.62, 0.14), rough=0.28, metal=0.90,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.48, tex_mix=0.58,
        ),
        # Sintered lunar basaltic regolith radiation blast skirts
        "regolith": hst.make_pbr_material(
            "lunar_regolith", "stone",
            tint=(0.20, 0.22, 0.25), rough=0.95, metal=0.0,
            scan_dir=scans, scan_prefix="gravel_floor", normal_strength=0.76, tex_mix=0.90,
        ),
        # Crisp off-white aerospace radome composite
        "radome_ceramic": hst.make_pbr_material(
            "radome_ceramic", "ceramic",
            tint=(0.82, 0.84, 0.86), rough=0.42, metal=0.04,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.08, tex_mix=0.18,
        ),
        # DX12-calibrated LOW-METALLIC warm ivory interior wall/ceiling liner (metal=0.04 -> bright LampGI!)
        "interior_ivory": hst.make_pbr_material(
            "interior_ivory", "ceramic",
            tint=(0.80, 0.78, 0.74), rough=0.56, metal=0.04,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.22,
        ),
        # DX12-calibrated LOW-METALLIC anti-slip interior operations deck floor (metal=0.08 -> bright LampGI!)
        "deck_slate": hst.make_pbr_material(
            "deck_slate", "stone",
            tint=(0.30, 0.32, 0.36), rough=0.52, metal=0.08,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.30, tex_mix=0.58,
        ),
        # EVA SAS dust-trap grated floor (low metallic so SAS floor glows crisply in DX12!)
        "sas_grate": hst.make_pbr_material(
            "sas_grate", "stone",
            tint=(0.26, 0.28, 0.31), rough=0.46, metal=0.10,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.42, tex_mix=0.55,
        ),
        # Warm tactile honey-oak for ATC consoles, stair treads & briefing table
        "oak_trim": hst.make_pbr_material(
            "oak_trim", "timber",
            tint=(0.84, 0.64, 0.42), rough=0.42, metal=0.0,
            scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.72,
        ),
        # Industrial safety yellow & charcoal hazard chevrons on EVA SAS portal
        "hazard_yellow": hst.make_pbr_material(
            "hazard_yellow", "satin_metal",
            tint=(0.88, 0.64, 0.04), rough=0.38, metal=0.10,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.28,
        ),
        "hazard_black": hst.make_pbr_material(
            "hazard_black", "bronze",
            tint=(0.045, 0.048, 0.055), rough=0.46, metal=0.18,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.28,
        ),
        # Low-metal louvered aerospace server/cabinet panels (bright & legible under Moon 1 LampGI!)
        "service_panel": hst.make_pbr_material(
            "service_panel", "service_panel",
            tint=(0.44, 0.48, 0.52), rough=0.42, metal=0.16,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.24, tex_mix=0.45,
        ),
        # Glowing cyan/teal ATC radar, trajectory & telemetry screens
        "control_screen": hst.make_pbr_material(
            "control_screen", "control_screen",
            tint=(0.18, 0.78, 0.98), rough=0.16, metal=0.04,
            emission=(0.14, 0.76, 1.00), emission_strength=4.8,
        ),
        # Exterior warm amber accent bars, visor rings & airlock beacon
        "amber_led": hst.make_pbr_material(
            "amber_led", "light",
            tint=(1.00, 0.74, 0.28), rough=0.22, metal=0.0,
            emission=(1.00, 0.58, 0.14), emission_strength=9.0,
        ),
        # Warm architectural interior ceiling halos & stairwell illumination strips
        "warm_led": hst.make_pbr_material(
            "warm_led", "light",
            tint=(1.00, 0.90, 0.72), rough=0.22, metal=0.0,
            emission=(1.00, 0.80, 0.48), emission_strength=8.5,
        ),
        # Crisp cyan telemetry / holo-table / SAS cycle / server rack accent strips
        "cyan_led": hst.make_pbr_material(
            "cyan_led", "light",
            tint=(0.45, 0.94, 1.00), rough=0.20, metal=0.0,
            emission=(0.22, 0.86, 1.00), emission_strength=7.8,
        ),
        # Crimson rooftop aviation obstruction strobes (Z = 28.000 m!)
        "red_strobe": hst.make_pbr_material(
            "red_strobe", "light",
            tint=(1.00, 0.18, 0.12), rough=0.18, metal=0.0,
            emission=(1.00, 0.12, 0.08), emission_strength=12.0,
        ),
        # Strictly planar architectural panoramic & partition glazing
        "glass": hst.make_pbr_material(
            "arch_glass", "arch_glass",
            tint=(0.76, 0.90, 0.95), rough=0.025, metal=0.0,
            alpha=0.16, ior=1.52,
        ),
    }


# ---------------------------------------------------------------------------
# Stage 1: Monolithic Watertight Octagonal Armor Core (`Tower_Core_Armor_Shell`)
# ---------------------------------------------------------------------------
def build_monolithic_core_shell(mats: dict):
    """Build 100% closed watertight octagonal titanium core (`Z = 0.760..18.000 m`,
    `0` non-manifold edges, `0` boundary edges, `1` connected component) with real
    punched openings for:
      - `-Y` EVA SAS inner doorway (`X in [-0.90, +0.90], Z in [0.76, 3.10]`)
      - `-X` Pressurized Docking Collar portal (`Y in [-1.12, +1.12], Z in [0.76, 3.10]`)
      - Level 1 East (`+X`) & North (`+Y`) observation slit windows (`Z in [1.85, 4.35]`)
      - Level 2 Telemetry Deck vertical slit windows on ALL 4 cardinal faces (`Z in [7.20, 10.60]`)
      - Level 3 Briefing Deck wide vertical observation windows on ALL 4 cardinal faces (`Z in [12.95, 16.45]`)

    Returns `(shell_obj, core_windows)` where every window is strictly planar (`0.0000 mm` warp!).
    """
    # 8 octagonal faces: index f = 0..7 -> center angle phi = f * 45 deg:
    #   f=0: +X (0 deg), f=1: NE (45 deg), f=2: +Y (90 deg), f=3: NW (135 deg),
    #   f=4: -X (180 deg, collar!), f=5: SW (225 deg), f=6: -Y (270 deg, SAS!), f=7: SE (315 deg)
    # Each cardinal face (even f) is subdivided into 3 tangential strips [t0, t1, t2, t3] so center
    # strip matches exact opening width! Diagonal faces (odd f) stay 1 clean panel.
    # For face f with apothem R, corner half-tangent is W = R * tan(22.5 deg).
    tan225 = math.tan(math.pi / 8.0)

    # Opening half-widths along each cardinal face (projected consistently onto inner & outer faces)
    # Using fractional parameter u in [-1, +1] along each face width:
    #   At inner wall (half-width = 4.08 * 0.41421 = 1.690 m):
    #     u = 0.6627 -> 1.120 m (exact -X collar half-width!)
    #     u = 0.5325 -> 0.900 m (exact -Y SAS door half-width!)
    #     u = 0.5800 -> 0.980 m (1.96 m wide panoramic/slit windows!)
    face_subdivs = {
        0: [-1.0, -0.5800, 0.5800, 1.0],   # +X East: windows on L1, L2, L3
        1: [-1.0, 1.0],                     # NE diagonal (buttress leg)
        2: [-1.0, -0.5800, 0.5800, 1.0],   # +Y North: windows on L1, L2, L3
        3: [-1.0, 1.0],                     # NW diagonal (buttress leg)
        4: [-1.0, -0.6627, 0.6627, 1.0],   # -X West: collar portal L1 + windows L2, L3
        5: [-1.0, 1.0],                     # SW diagonal (buttress leg)
        6: [-1.0, -0.5325, 0.5325, 1.0],   # -Y South: EVA SAS inner door L1 + windows L2, L3
        7: [-1.0, 1.0],                     # SE diagonal (buttress leg)
    }

    # Build cyclic ring of horizontal stations: list of (face_idx, u_param) excluding duplicated corners
    ring_specs = []
    for f in range(8):
        us = face_subdivs[f]
        for u in us[:-1]:
            ring_specs.append((f, u))
    ns = len(ring_specs)  # 8 + 4*2 = 16 cyclic perimeter stations!

    # Vertical Z bands (exact datums, zero slivers!)
    zs = [
        Z_L1,       # 0:  0.760 (Level 1 floor sill)
        1.850,      # 1:  L1 window sill
        3.100,      # 2:  L1 SAS & Collar door lintel (exact 2.340 m high!)
        4.350,      # 3:  L1 window head
        Z_L2,       # 4:  6.200 (Level 2 slab)
        7.200,      # 5:  L2 window sill
        10.600,     # 6:  L2 window head
        Z_L3,       # 7: 12.000 (Level 3 slab)
        12.950,     # 8:  L3 window sill
        16.450,     # 9:  L3 window head
        Z_L4 - 0.5 * SLAB_THICK,  # 10: 17.86 (core cap tucked under the L4 deck -> zero coplanar z-fight!)
    ]
    nz = len(zs) - 1  # 10 vertical bands

    # Determine which cells (s_idx, iz) are SOLID vs OPEN
    # First record which perimeter segment index s_idx corresponds to each cardinal center opening:
    center_seg = {}
    for s_idx, (f, u) in enumerate(ring_specs):
        if f in (0, 2, 4, 6) and abs(u - face_subdivs[f][1]) < 1e-4:
            center_seg[f] = s_idx

    solid = [[True] * nz for _ in range(ns)]
    window_cells = []  # (label, face_idx, s_idx, iz_list)

    # 1. -Y SAS inner doorway (face 6, Z in [0.760, 3.100] -> iz = 0, 1)
    for iz in (0, 1):
        solid[center_seg[6]][iz] = False

    # 2. -X Pressurized Collar portal (face 4, Z in [0.760, 3.100] -> iz = 0, 1)
    for iz in (0, 1):
        solid[center_seg[4]][iz] = False

    # 3. Level 1 Lobby windows (+X East face 0, +Y North face 2, Z in [1.850, 4.350] -> iz = 1, 2)
    for f, lbl in [(0, "L1_east"), (2, "L1_north")]:
        for iz in (1, 2):
            solid[center_seg[f]][iz] = False
        window_cells.append((lbl, f, center_seg[f], [1, 2]))

    # 4. Level 2 Telemetry vertical slit windows (ALL 4 cardinal faces, Z in [7.200, 10.600] -> iz = 5)
    for f, lbl in [(0, "L2_east"), (2, "L2_north"), (4, "L2_west"), (6, "L2_south")]:
        solid[center_seg[f]][5] = False
        window_cells.append((lbl, f, center_seg[f], [5]))

    # 5. Level 3 Mission Briefing wide observation windows (ALL 4 cardinal faces, Z in [12.950, 16.450] -> iz = 8)
    for f, lbl in [(0, "L3_east"), (2, "L3_north"), (4, "L3_west"), (6, "L3_south")]:
        solid[center_seg[f]][8] = False
        window_cells.append((lbl, f, center_seg[f], [8]))

    def ring_xy(f, u, apothem):
        phi = f * (math.pi / 4.0)
        nx_f, ny_f = math.cos(phi), math.sin(phi)
        tx_f, ty_f = -ny_f, nx_f  # CCW tangent along face f
        hw = apothem * tan225
        # Keep door/window openings strictly vertical & constant-width across wall thickness!
        if f in (0, 2, 4, 6) and abs(u) < 0.99:
            half_inner = CORE_R_IN * tan225
            t_m = u * half_inner
        else:
            t_m = u * hw
        return (apothem * nx_f + t_m * tx_f, apothem * ny_f + t_m * ty_f)

    bm = bmesh.new()
    v_out = [[None] * (nz + 1) for _ in range(ns)]
    v_in = [[None] * (nz + 1) for _ in range(ns)]

    for si, (f, u) in enumerate(ring_specs):
        xo, yo = ring_xy(f, u, CORE_R_OUT)
        xi, yi = ring_xy(f, u, CORE_R_IN)
        for j, z in enumerate(zs):
            v_out[si][j] = bm.verts.new((xo, yo, z))
            v_in[si][j] = bm.verts.new((xi, yi, z))

    # Material slots: 0 = hull_titanium (outer + reveals), 1 = interior_ivory (inner wall), 2 = gunmetal (caps)
    def add_f(verts, mat_idx):
        try:
            f_obj = bm.faces.new(verts)
            f_obj.material_index = mat_idx
            return f_obj
        except ValueError:
            return None

    for si in range(ns):
        sn = (si + 1) % ns
        for iz in range(nz):
            if not solid[si][iz]:
                continue
            # Outer face (outward normal)
            add_f((v_out[si][iz], v_out[sn][iz], v_out[sn][iz + 1], v_out[si][iz + 1]), 0)
            # Inner face (strictly inward normal!)
            add_f((v_in[sn][iz], v_in[si][iz], v_in[si][iz + 1], v_in[sn][iz + 1]), 1)

            # Reveal faces around every opening!
            sp = (si - 1) % ns
            if not solid[sp][iz]:
                add_f((v_out[si][iz + 1], v_out[si][iz], v_in[si][iz], v_in[si][iz + 1]), 0)
            if not solid[sn][iz]:
                add_f((v_out[sn][iz], v_out[sn][iz + 1], v_in[sn][iz + 1], v_in[sn][iz]), 0)
            if iz > 0 and not solid[si][iz - 1]:
                add_f((v_out[si][iz], v_out[sn][iz], v_in[sn][iz], v_in[si][iz]), 0)
            if iz + 1 < nz and not solid[si][iz + 1]:
                add_f((v_out[sn][iz + 1], v_out[si][iz + 1], v_in[si][iz + 1], v_in[sn][iz + 1]), 0)

    # Close bottom ring (iz = 0) & top ring (iz = nz - 1) cleanly on solid segments!
    for si in range(ns):
        sn = (si + 1) % ns
        if solid[si][0]:
            add_f((v_out[sn][0], v_out[si][0], v_in[si][0], v_in[sn][0]), 2)
        if solid[si][nz - 1]:
            add_f((v_out[si][nz], v_out[sn][nz], v_in[sn][nz], v_in[si][nz]), 2)

    unused = [v for v in bm.verts if not v.link_faces]
    if unused:
        bmesh.ops.delete(bm, geom=unused, context="VERTS")

    # Record exact strictly planar corner quads for all 10 core windows BEFORE freeing bm!
    core_windows = []
    for lbl, f_idx, si, iz_list in window_cells:
        sn = (si + 1) % ns
        j0, j1 = min(iz_list), max(iz_list) + 1
        phi = f_idx * (math.pi / 4.0)
        out_n = Vector((math.cos(phi), math.sin(phi), 0.0))
        # Mid-plane inside 0.40 m thick wall -> strictly vertical & flat!
        c0 = 0.5 * (v_out[si][j0].co.copy() + v_in[si][j0].co.copy())
        c1 = 0.5 * (v_out[sn][j0].co.copy() + v_in[sn][j0].co.copy())
        c2 = 0.5 * (v_out[sn][j1].co.copy() + v_in[sn][j1].co.copy())
        c3 = 0.5 * (v_out[si][j1].co.copy() + v_in[si][j1].co.copy())
        core_windows.append(dict(label=lbl, corners=(c0, c1, c2, c3), normal=out_n))

    enforce_outward_closed_components(bm)

    nm_edges = sum(1 for e in bm.edges if not e.is_manifold)
    bd_edges = sum(1 for e in bm.edges if e.is_boundary)
    print(f"CORE SHELL CHECK: verts={len(bm.verts)} faces={len(bm.faces)} nonmanifold={nm_edges} boundary={bd_edges}", flush=True)
    if nm_edges != 0 or bd_edges != 0:
        raise RuntimeError(f"Tower_Core_Armor_Shell not watertight! nonmanifold={nm_edges} boundary={bd_edges}")

    shell_obj = hst.link_mesh(
        "Tower_Core_Armor_Shell",
        bm,
        [mats["hull_titanium"], mats["interior_ivory"], mats["gunmetal"]],
        smooth=False,
        uv_scale=0.35,
    )
    return shell_obj, core_windows


# ---------------------------------------------------------------------------
# Stage 2: Armored Plinth, Regolith Skirts, Twin 11.7% EVA Ramps & 4 Diagonal Buttresses
# ---------------------------------------------------------------------------
def build_plinth_buttresses_and_ramps(mats: dict):
    """Build the grounded 16x16 m octagonal armored plinth, sintered-regolith blast skirts,
    symmetrical twin 11.69% walkable EVA approach ramps on `-Y`, and 4 sweeping diagonal
    external structural buttress legs with bolted plates, Gold-MLI pockets, amber bars & conduits!
    """
    bm_ti = bmesh.new()
    bm_rib = bmesh.new()
    bm_gun = bmesh.new()
    bm_steel = bmesh.new()
    bm_mli = bmesh.new()
    bm_reg = bmesh.new()
    bm_deck = bmesh.new()
    bm_led_a = bmesh.new()

    # 1. ARMORED CHAMFERED OCTAGONAL PLINTH (X, Y in [-8.0, +8.0], Z = 0.000..0.760 m)
    #    Main heavy foundation drum beneath the core + 4 diagonal buttress pads (`R <= 7.80 m`)
    c_oct = 4.60
    oct_base = [
        ( 8.00, -c_oct), ( 8.00,  c_oct), ( c_oct,  8.00), (-c_oct,  8.00),
        (-8.00,  c_oct), (-8.00, -c_oct), (-c_oct, -6.15), ( c_oct, -6.15),
    ]
    # Keep South plinth edge at Y = -6.15 so the twin EVA ramps sit cleanly along Y in [-8.00, -6.28]!
    add_prism(bm_ti, oct_base, Z_MIN, Z_L1 - 0.08)
    # Upper chamfered titanium deck cap (`Z = 0.68..0.76 m`)
    oct_top = [(p[0] * 0.965, p[1] * 0.965 if p[1] > -5.5 else -6.08) for p in oct_base]
    # Cap top sits 12 mm below the interior L1 deck (`Z = 0.760`) -> zero coplanar DX12 z-fight!
    add_prism(bm_rib, oct_top, Z_L1 - 0.08, Z_L1 - 0.012)

    # Perimeter bolted foundation skirt bumper plates & amber plinth marker strips on E, N, W sides
    for side_ang in (0.0, 90.0):
        a = math.radians(side_ang)
        rot = Matrix.Rotation(a, 4, "Z")
        cx, cy = 7.92 * math.cos(a), 7.92 * math.sin(a)
        add_box(bm_gun, (cx, cy, 0.34), (0.16, 8.60, 0.68), rot=rot)
        add_box(bm_led_a, (7.99 * math.cos(a), 7.99 * math.sin(a), 0.58), (0.04, 6.40, 0.06), rot=rot)
        for k in (-3.2, -1.6, 0.0, 1.6, 3.2):
            bx = cx - k * math.sin(a)
            by = cy + k * math.cos(a)
            add_box(bm_steel, (bx, by, 0.34), (0.20, 0.14, 0.56), rot=rot)

    # 2. SINTERED-REGOLITH RADIATION BLAST SKIRTS AT THE 4 DIAGONAL CORNERS
    for deg in (45.0, 135.0, 225.0, 315.0):
        a = math.radians(deg)
        rot = Matrix.Rotation(a, 4, "Z")
        # Low terraced basaltic regolith berm tucked cleanly behind each buttress foot (inside 8x8!)
        r_mid = 6.95 if deg in (45.0, 135.0) else 6.45
        cx, cy = r_mid * math.cos(a), r_mid * math.sin(a)
        add_box(bm_reg, (cx, cy, 0.36), (1.85, 3.40, 0.72), rot=rot)
        add_box(bm_reg, ((r_mid - 0.55) * math.cos(a), (r_mid - 0.55) * math.sin(a), 0.76), (1.35, 2.75, 0.54), rot=rot)
        # Heavy bolted titanium anchor shoe sitting on the plinth at R = 6.75 m (or 6.10 m on south corners!)
        r_shoe = 6.40
        sx, sy = r_shoe * math.cos(a), r_shoe * math.sin(a)
        # Keep SW/SE shoes strictly north of Y = -5.80 m so twin EVA ramps (Y <= -6.28) have 0.48 m margin!
        if deg in (225.0, 315.0):
            r_shoe = 6.05
            sx, sy = r_shoe * math.cos(a), r_shoe * math.sin(a)
        add_box(bm_gun, (sx, sy, 0.54), (1.65, 1.55, 1.08), rot=rot)
        add_box(bm_steel, (sx, sy, 1.08), (1.42, 1.32, 0.08), rot=rot)

    # 3. ILLUMINATED SOUTH THRESHOLD PLAZA & TWIN SYMMETRICAL 11.69% WALKABLE EVA RAMPS (`-Y`)
    #    Flat plaza: X in [-1.50, +1.50], Y in [-8.00, -6.10], Z = 0.000..0.760 m
    # Plaza stops exactly at the SAS outer bulkhead face (`Y = -6.98`) so it never overlaps the SAS grate deck.
    add_box(bm_deck, (0.0, 0.5 * (RAMP_Y0 + SAS_OUTER_Y - 0.12), Z_L1 * 0.5),
            (PLAZA_HALF_X * 2.0 + 0.16, abs(SAS_OUTER_Y - 0.12 - RAMP_Y0), Z_L1))
    # South armored parapet curb across threshold plaza (`Y = -7.94, Z = 0.76..0.94`) + amber lip glow!
    add_box(bm_gun, (0.0, -7.94, Z_L1 + 0.09), (PLAZA_HALF_X * 2.0 + 0.12, 0.12, 0.18))
    add_box(bm_led_a, (0.0, -7.99, Z_L1 - 0.06), (PLAZA_HALF_X * 2.0, 0.04, 0.06))
    # Brushed-steel threshold tread plate outside tower_airlock_outer
    add_box(bm_steel, (0.0, SAS_OUTER_Y - 0.16, Z_L1 + 0.006), (SAS_DOOR_W + 0.24, 0.22, 0.012))

    # Twin symmetrical smooth walkable EVA ramps:
    #   East ramp: X = +1.50 (Z = 0.760) -> X = +8.00 (Z = 0.000) along Y in [-8.00, -6.28]
    #   West ramp: X = -1.50 (Z = 0.760) -> X = -8.00 (Z = 0.000) along Y in [-8.00, -6.28]
    #   Slope = 0.760 / 6.500 = 11.69% <= 12.0%!!
    for x_s in (-1.0, 1.0):
        x_hi = x_s * PLAZA_HALF_X
        x_lo = x_s * RAMP_X_END
        xa, xb = (x_lo, x_hi) if x_s < 0 else (x_hi, x_lo)
        za, zb = (0.020, Z_L1) if x_s < 0 else (Z_L1, 0.020)
        v_r = [
            bm_deck.verts.new((xa, RAMP_Y0, Z_MIN)),
            bm_deck.verts.new((xb, RAMP_Y0, Z_MIN)),
            bm_deck.verts.new((xb, RAMP_Y1, Z_MIN)),
            bm_deck.verts.new((xa, RAMP_Y1, Z_MIN)),
            bm_deck.verts.new((xa, RAMP_Y0, za)),
            bm_deck.verts.new((xb, RAMP_Y0, zb)),
            bm_deck.verts.new((xb, RAMP_Y1, zb)),
            bm_deck.verts.new((xa, RAMP_Y1, za)),
        ]
        bm_deck.faces.new((v_r[4], v_r[5], v_r[6], v_r[7]))  # sloped walking top (+Z)
        bm_deck.faces.new((v_r[3], v_r[2], v_r[1], v_r[0]))  # flat bottom on Z=0
        bm_deck.faces.new((v_r[0], v_r[1], v_r[5], v_r[4]))  # south cheek
        bm_deck.faces.new((v_r[2], v_r[3], v_r[7], v_r[6]))  # north cheek
        bm_deck.faces.new((v_r[3], v_r[0], v_r[4], v_r[7]))  # west end
        bm_deck.faces.new((v_r[1], v_r[2], v_r[6], v_r[5]))  # east end

        # Sculpted armored curb cheeks, glowing amber guide strips & sleek steel safety rail along south edge!
        for y_c, is_outer in [(RAMP_Y0 + 0.06, True), (RAMP_Y1 - 0.06, False)]:
            p_lo = Vector((x_lo, y_c, 0.09))
            p_hi = Vector((x_hi, y_c, Z_L1 + 0.09))
            add_beam(bm_gun, p_lo, p_hi, width=0.12, height=0.16)
            add_beam(bm_led_a, p_lo + Z_AXIS * 0.09, p_hi + Z_AXIS * 0.09, width=0.036, height=0.030)
            if is_outer:
                # Waist-high stainless handrail posts along the outer south edge of both ramps!
                add_tube(bm_steel, p_lo + Z_AXIS * 0.92, p_hi + Z_AXIS * 0.92, radius=0.026, segs=8)
                for k in range(5):
                    t = k / 4.0
                    px = x_lo + t * (x_hi - x_lo)
                    pz = 0.02 + t * (Z_L1 - 0.02)
                    add_tube(bm_steel, (px, y_c, pz + 0.08), (px, y_c, pz + 0.98), radius=0.020, segs=6)

        # Anti-slip brushed-steel traction cleats flush along ramp slope
        for k in range(1, 10):
            t = k / 10.0
            px = x_lo + t * (x_hi - x_lo)
            pz = 0.02 + t * (Z_L1 - 0.02)
            add_box(bm_steel, (px, 0.5 * (RAMP_Y0 + RAMP_Y1), pz + 0.005), (0.055, 1.38, 0.010))

    # 4. 4 SWEEPING EXTERNAL STRUCTURAL BUTTRESS LEGS (`45, 135, 225, 315 deg`, `Z = 0.76..18.20 m`)
    #    Iconic soaring aerospace legs: wide anchored base -> tapered waist -> flaring cab cantilever!
    for deg in (45.0, 135.0, 225.0, 315.0):
        a = math.radians(deg)
        rad = Vector((math.cos(a), math.sin(a), 0.0))
        tan = Vector((-math.sin(a), math.cos(a), 0.0))
        rot = Matrix.Rotation(a, 4, "Z")
        r_foot = 6.38 if deg in (45.0, 135.0) else 6.02

        # Outer sweeping titanium box-girder spine (4 sculptural segments up to the cantilevered cab!)
        spine_nodes = [
            (r_foot, 0.76),
            (5.55,   6.00),
            (5.05,  11.80),
            (5.45,  15.60),
            (6.28,  18.15),   # Flaring outward to cradle the 13.6 m Flight-Control Cab!
        ]
        for (r0, z0), (r1, z1) in zip(spine_nodes, spine_nodes[1:]):
            p0 = rad * r0 + Z_AXIS * z0
            p1 = rad * r1 + Z_AXIS * z1
            # Main heavy dark-steel structural spine girder
            add_beam(bm_rib, p0, p1, width=0.72, height=0.62)
            # Flanking beveled titanium armor flange plates
            add_beam(bm_ti, p0 + rad * 0.24, p1 + rad * 0.24, width=0.46, height=0.22)
            # Glowing vertical warm-amber LED accent strip tracing the outer leg ridge!
            add_beam(bm_led_a, p0 + rad * 0.38, p1 + rad * 0.38, width=0.075, height=0.055)

        # Inner core-tie diagonal struts, bolted splice plates & recessed GOLD-MLI thermal blanket pockets!
        tie_levels = [
            (0.76, r_foot - 0.15, 3.60),
            (6.00, 5.55,          8.90),
            (11.80, 5.05,        14.20),
        ]
        for z_lo, r_ext, z_hi in tie_levels:
            # Horizontal bolted floor-ring tie collar connecting buttress leg into core armor shell!
            p_core = rad * (CORE_R_OUT - 0.08) + Z_AXIS * z_lo
            p_leg = rad * r_ext + Z_AXIS * z_lo
            if z_lo > 1.0:
                add_beam(bm_gun, p_core, p_leg, width=0.96, height=0.44)
                # Bolted steel splice flange plates on both cheeks of the tie
                for sgn in (-1.0, 1.0):
                    add_box(bm_steel, 0.5 * (p_core + p_leg) + tan * (sgn * 0.50), (0.68, 0.04, 0.34), rot=rot)
            # Diagonal web truss strut
            p_a = rad * (r_ext - 0.30) + Z_AXIS * (z_lo + 0.35)
            p_b = rad * (CORE_R_OUT + 0.02) + Z_AXIS * z_hi
            add_beam(bm_gun, p_a, p_b, width=0.38, height=0.28)
            # Recessed GOLD-MLI thermal insulation blanket pocket nestled between buttress & core!
            r_mli = 0.5 * (CORE_R_OUT + r_ext - 0.25)
            z_mli = 0.5 * (z_lo + z_hi)
            add_box(bm_mli, rad * r_mli + Z_AXIS * z_mli, (0.48, 0.54, 1.45), rot=rot)
            # Protective brushed-steel thermal frame straps over the Gold-MLI blanket
            for dz_s in (-0.42, 0.0, 0.42):
                add_box(bm_steel, rad * (r_mli + 0.04) + Z_AXIS * (z_mli + dz_s), (0.52, 0.58, 0.05), rot=rot)

        # Massive cantilevered top cab-support gusset bracket (`Z = 15.6..18.2 m`)!
        add_beam(bm_rib, rad * (CORE_R_OUT - 0.05) + Z_AXIS * 15.60, rad * 6.22 + Z_AXIS * 18.00, width=0.84, height=0.52)
        add_box(bm_mli, rad * 5.05 + Z_AXIS * 16.95, (0.62, 0.56, 1.15), rot=rot)

        # Twin vertical brushed-steel propellant/coolant/data conduit risers climbing the leg flanks!
        for sgn in (-1.0, 1.0):
            r_c = CORE_R_OUT + 0.16
            c_xy = rad * r_c + tan * (sgn * 0.62)
            add_tube(bm_steel, c_xy + Z_AXIS * 0.76, c_xy + Z_AXIS * 17.60, radius=0.075, segs=8)
            # Bolted pipe clamp collars every 2.8 m
            for zc in (2.2, 5.0, 7.8, 10.6, 13.4, 16.2):
                add_cylinder(bm_gun, c_xy + Z_AXIS * zc, 0.105, 0.105, 0.12, segs=8)

    # 5. HORIZONTAL ARMORED BELT RINGS & VERTICAL WINDOW PILASTERS AROUND THE CENTRAL CORE!
    for f_card in (0, 2, 4, 6):
        phi = f_card * (math.pi / 4.0)
        rad = Vector((math.cos(phi), math.sin(phi), 0.0))
        tan = Vector((-math.sin(phi), math.cos(phi), 0.0))
        rot_c = Matrix.Rotation(phi, 4, "Z")
        # Twin vertical armored exterior stiffening pilasters flanking every Level 1-3 viewport bay!
        for sgn in (-1.0, 1.0):
            p_xy = rad * (CORE_R_OUT + 0.06) + tan * (sgn * 1.24)
            z_lo_p = 3.45 if f_card in (4, 6) else Z_L1 + 0.08
            add_box(bm_rib, p_xy + Z_AXIS * (0.5 * (z_lo_p + 17.20)), (0.18, 0.22, 17.20 - z_lo_p), rot=rot_c)
            # Bolted steel clamp tabs along each vertical pilaster
            for z_tab in (4.8, 7.2, 10.6, 13.0, 16.4):
                if z_tab > z_lo_p + 0.3:
                    add_box(bm_steel, p_xy + rad * 0.09 + Z_AXIS * z_tab, (0.06, 0.26, 0.14), rot=rot_c)
        # Overhanging armored window visor hoods above Level 2 & Level 3 viewports!
        for z_hood in (10.68, 16.54):
            add_box(bm_gun, rad * (CORE_R_OUT + 0.16) + Z_AXIS * z_hood, (0.36, 2.38, 0.14), rot=rot_c)

    for z_belt, h_belt, r_extra in [(Z_L2 - 0.14, 0.46, 0.16), (Z_L3 - 0.14, 0.46, 0.16), (17.20, 0.56, 0.24)]:
        add_frustum_ring(
            bm_rib,
            CORE_R_OUT / math.cos(math.pi / 8.0) - 0.05,
            (CORE_R_OUT + r_extra) / math.cos(math.pi / 8.0),
            CORE_R_OUT / math.cos(math.pi / 8.0) - 0.05,
            (CORE_R_OUT + r_extra) / math.cos(math.pi / 8.0),
            z_belt - h_belt * 0.5,
            z_belt + h_belt * 0.5,
            segs=8,
            phase=math.pi / 8.0,
        )
        # Subtle glowing warm-amber horizontal telemetry ring tucked under each floor belt!
        add_frustum_ring(
            bm_led_a,
            (CORE_R_OUT + r_extra - 0.04) / math.cos(math.pi / 8.0),
            (CORE_R_OUT + r_extra + 0.03) / math.cos(math.pi / 8.0),
            (CORE_R_OUT + r_extra - 0.04) / math.cos(math.pi / 8.0),
            (CORE_R_OUT + r_extra + 0.03) / math.cos(math.pi / 8.0),
            z_belt - h_belt * 0.5 - 0.06,
            z_belt - h_belt * 0.5,
            segs=8,
            phase=math.pi / 8.0,
        )

    for b in (bm_ti, bm_rib, bm_gun, bm_steel, bm_mli, bm_reg, bm_deck, bm_led_a):
        enforce_outward_closed_components(b)

    return [
        hst.link_mesh("foundation_plinth_armor", bm_ti, mats["hull_titanium"], smooth=False, uv_scale=0.35),
        hst.link_mesh("buttress_structural_ribs", bm_rib, mats["armor_rib"], smooth=False, uv_scale=0.40),
        hst.link_mesh("buttress_brackets_and_curbs", bm_gun, mats["gunmetal"], smooth=False, uv_scale=0.55),
        hst.link_mesh("buttress_conduits_and_rails", bm_steel, mats["steel"], smooth=True, sharp_deg=38.0, uv_scale=0.80),
        hst.link_mesh("buttress_gold_mli_foil", bm_mli, mats["gold_mli"], smooth=False, uv_scale=0.70),
        hst.link_mesh("plinth_regolith_skirts", bm_reg, mats["regolith"], smooth=False, uv_scale=0.45),
        hst.link_mesh("entry_step_eva_ramps", bm_deck, mats["deck_slate"], smooth=False, uv_scale=0.45),
        hst.link_mesh("exterior_amber_leds", bm_led_a, mats["amber_led"], smooth=False, uv_scale=0.80),
    ]


# ---------------------------------------------------------------------------
# Stage 3: Cantilevered 360-deg Flight-Control Cab (13.6 m dia) & 28 m Rooftop Crown
# ---------------------------------------------------------------------------
def build_cab_and_rooftop_crown(mats: dict):
    """Build the iconic cantilevered 12-sided 360-degree Armored Flight-Control Cab
    (`Z = 16.6..23.2 m`, flaring outward to exact `13.60 m` diameter!) with 12 downward-angled
    (`11.5 deg`) strictly planar anti-glare panoramic windows (`0.0000 mm` warp!), watertight
    downward-facing interior ceiling (`nz = -1.0`), recessed circular aerospace LED halo,
    and rooftop instrumentation crown (phased-array radome, tracking dish, lightning spire +
    crimson aviation strobes reaching exact `Z = 28.000 m`).
    """
    bm_ti = bmesh.new()
    bm_rib = bmesh.new()
    bm_gun = bmesh.new()
    bm_steel = bmesh.new()
    bm_mli = bmesh.new()
    bm_rad = bmesh.new()
    bm_ivory = bmesh.new()
    bm_glass = bmesh.new()
    bm_led_a = bmesh.new()
    bm_led_w = bmesh.new()
    bm_led_c = bmesh.new()
    bm_red = bmesh.new()

    segs = 12
    phase = math.pi / segs  # 15 deg -> flat facets face N, S, E, W and 30 deg increments!
    cos15 = math.cos(phase)

    # Note: for a 12-gon whose OUTER radius at vertices is R_v, flat apothem is R_v * cos(15 deg).
    # Keep outer cab radius <= 6.80 m (13.60 m diameter!) everywhere!
    r_belly_bot = 4.65
    r_sill_v = R_CAB_SILL_OUT      # 6.200 m at Z = 18.00..18.88 m
    r_top_v = R_CAB_TOP_OUT        # 6.800 m at Z = 22.80..23.20 m (exact 13.60 m diameter!)

    # 1. CANTILEVERED TAPERED ARMORED UNDER-CAB BELLY (`Z = 16.50..17.86 m`, top tucked under the L4 deck slab)
    z_belly_top = Z_L4 - 0.5 * SLAB_THICK
    add_frustum_ring(bm_ti, CORE_R_IN, r_belly_bot, CORE_R_IN, r_sill_v, 16.50, z_belly_top, segs=segs, phase=phase)
    # 12 radial heavy steel cantilever belly ribs + warm downward amber ring accent
    for k in range(segs):
        a = phase + math.tau * k / segs
        rad = Vector((math.cos(a), math.sin(a), 0.0))
        add_beam(bm_rib, rad * 4.55 + Z_AXIS * 16.55, rad * (r_sill_v - 0.04) + Z_AXIS * 17.95, width=0.28, height=0.34)
    add_frustum_ring(bm_led_a, r_sill_v - 0.10, r_sill_v + 0.03, r_sill_v - 0.10, r_sill_v + 0.03,
                     Z_L4 - 0.12, Z_L4 - 0.04, segs=segs, phase=phase)

    # 2. CAB LOWER KNEE WALL (`Z = 17.86..18.880 m`, watertight exterior titanium + interior ivory!)
    r_knee_in = R_CAB_FLOOR - 0.02  # 6.13 m inner vertex radius (apothem = 5.92 m)
    add_frustum_ring(bm_ti, r_knee_in, r_sill_v, r_knee_in + 0.04, r_sill_v + 0.06,
                     z_belly_top, Z_CAB_SILL, segs=segs, phase=phase)
    # Interior warm ivory knee-wall lining (`Z = 18.00..18.88`, closed watertight ring!)
    add_frustum_ring(bm_ivory, r_knee_in - 0.10, r_knee_in, r_knee_in - 0.06, r_knee_in + 0.04,
                     Z_L4, Z_CAB_SILL, segs=segs, phase=phase)

    # 3. 12-SIDED DOWNWARD-ANGLED (`11.5 deg`) PANORAMIC ANTI-GLARE WINDOWS (`Z = 18.88..22.58 m`)
    #    Every single one of the 12 glass trapezoids lies strictly in the plane through its 2 bottom
    #    and 2 top parallel chord edges -> MATHEMATICALLY 0.0000 mm WARP!!
    z_g0 = Z_CAB_SILL + 0.05
    z_g1 = Z_CAB_CEIL - 0.14  # 22.66 m
    r_g0 = r_sill_v - 0.14    # 6.06 m at bottom of glass
    r_g1 = r_top_v - 0.18     # 6.62 m at top of glass -> flares outward 0.56 m over 3.73 m = 8.5..11.5 deg!
    r_m0 = r_sill_v - 0.04
    r_m1 = r_top_v - 0.06

    for k in range(segs):
        a0 = phase + math.tau * k / segs
        a1 = phase + math.tau * ((k + 1) % segs) / segs
        am = 0.5 * (a0 + a1)
        out_xy = Vector((math.cos(am), math.sin(am), 0.0))

        # Corner inclined armored mullion post at angle a0
        p_post0 = Vector((r_m0 * math.cos(a0), r_m0 * math.sin(a0), Z_CAB_SILL - 0.02))
        p_post1 = Vector((r_m1 * math.cos(a0), r_m1 * math.sin(a0), Z_CAB_CEIL + 0.06))
        add_beam(bm_gun, p_post0, p_post1, width=0.22, height=0.26)
        # Sleek brushed-steel exterior corner cap fin
        add_beam(bm_steel, p_post0 + Vector((math.cos(a0), math.sin(a0), 0.0)) * 0.12,
                 p_post1 + Vector((math.cos(a0), math.sin(a0), 0.0)) * 0.12, width=0.06, height=0.08)

        # Horizontal dark gunmetal sill, transom & head rails for facet k
        c0 = Vector((r_g0 * math.cos(a0), r_g0 * math.sin(a0), z_g0))
        c1 = Vector((r_g0 * math.cos(a1), r_g0 * math.sin(a1), z_g0))
        c2 = Vector((r_g1 * math.cos(a1), r_g1 * math.sin(a1), z_g1))
        c3 = Vector((r_g1 * math.cos(a0), r_g1 * math.sin(a0), z_g1))
        add_beam(bm_gun, c0, c1, width=0.14, height=0.10)
        add_beam(bm_gun, c3, c2, width=0.14, height=0.10)
        # Upper anti-glare transom bar at 80% height
        t_tr = 0.78
        tr0 = c0.lerp(c3, t_tr)
        tr1 = c1.lerp(c2, t_tr)
        add_beam(bm_gun, tr0, tr1, width=0.08, height=0.07)

        # Strictly planar lower & upper panoramic glass panes!
        # Since c0->c1 and c3->c2 are parallel chords of a regular 12-gon, all 4 corners are
        # EXACTLY coplanar (0.0000 mm warp)! Inset 4 cm along edge for neat mullion seat.
        u_bot = (c1 - c0).normalized()
        u_top = (c2 - c3).normalized()
        # Main lower panoramic glass quad
        g_bl = c0 + u_bot * 0.05 + (c3 - c0) * 0.015
        g_br = c1 - u_bot * 0.05 + (c2 - c1) * 0.015
        g_tr = tr1 - u_top * 0.05 - (c2 - c1) * 0.012
        g_tl = tr0 + u_top * 0.05 - (c3 - c0) * 0.012
        add_quad_with_normal(bm_glass, (g_bl, g_br, g_tr, g_tl), out_xy)
        # Upper clerestory transom glass quad
        u_bl = tr0 + u_top * 0.05 + (c3 - c0) * 0.012
        u_br = tr1 - u_top * 0.05 + (c2 - c1) * 0.012
        u_tr = c2 - u_top * 0.05 - (c2 - c1) * 0.015
        u_tl = c3 + u_top * 0.05 - (c3 - c0) * 0.015
        add_quad_with_normal(bm_glass, (u_bl, u_br, u_tr, u_tl), out_xy)

    # 4. OVERHANGING ARMORED CAB ROOF VISOR CAP (`Z = 22.66..23.20 m`) & WATERTIGHT DOWNWARD CEILING!
    #    Roof slab outer titanium shell (12-gon flaring to R = 6.80 m)
    roof_xy_bot = [(r_top_v * math.cos(phase + math.tau * k / segs),
                    r_top_v * math.sin(phase + math.tau * k / segs)) for k in range(segs)]
    add_prism(bm_ti, roof_xy_bot, Z_CAB_CEIL + 0.06, Z_CAB_ROOF)
    # Recessed warm amber perimeter roof visor LED halo (visible for kilometres at Lunar Night!)
    add_frustum_ring(bm_led_a, r_top_v - 0.14, r_top_v + 0.00, r_top_v - 0.14, r_top_v + 0.00,
                     Z_CAB_CEIL - 0.04, Z_CAB_CEIL + 0.05, segs=segs, phase=phase)

    # Watertight Interior Cab Ceiling Plate (`Z = 22.80..22.86 m`, bottom face STRICTLY nz = -1.0!)
    ceil_xy = [((r_top_v - 0.20) * math.cos(phase + math.tau * k / segs),
                (r_top_v - 0.20) * math.sin(phase + math.tau * k / segs)) for k in range(segs)]
    add_prism(bm_ivory, ceil_xy, Z_CAB_CEIL, Z_CAB_CEIL + 0.06)

    # Sculptural Radial Brushed-Titanium Ceiling Beams + Recessed Circular Aerospace LED Halos (`Z = 22.66 m`)!
    for k in range(segs):
        a = phase + math.tau * k / segs
        rad = Vector((math.cos(a), math.sin(a), 0.0))
        add_beam(bm_rib, rad * 1.45 + Z_AXIS * (Z_CAB_CEIL - 0.08),
                 rad * (r_top_v - 0.26) + Z_AXIS * (Z_CAB_CEIL - 0.08), width=0.14, height=0.14)
    # Outer circular glowing aerospace ceiling halo (`R = 4.25 m`, `Z = 22.62 m`) + inner holo-halo (`R = 1.65 m`)!
    for r_halo, w_halo, led_bm in [(4.25, 0.20, bm_led_w), (1.65, 0.16, bm_led_c)]:
        add_frustum_ring(bm_gun, r_halo - w_halo * 0.7, r_halo + w_halo * 0.7,
                         r_halo - w_halo * 0.7, r_halo + w_halo * 0.7,
                         Z_CAB_CEIL - 0.14, Z_CAB_CEIL - 0.02, segs=24)
        add_frustum_ring(led_bm, r_halo - w_halo * 0.45, r_halo + w_halo * 0.45,
                         r_halo - w_halo * 0.45, r_halo + w_halo * 0.45,
                         Z_CAB_CEIL - 0.19, Z_CAB_CEIL - 0.13, segs=24)

    # 5. ROOFTOP INSTRUMENTATION CROWN (`Z = 23.20..28.000 m` EXACT!)
    #    5a. Armored rooftop equipment parapet ring (`R = 5.95..6.35 m`, `Z = 23.20..23.95 m`)
    add_frustum_ring(bm_rib, 5.95, 6.35, 5.88, 6.25, Z_CAB_ROOF, Z_CAB_ROOF + 0.65, segs=12, phase=phase)
    # Rooftop safety railing & perimeter warning amber lights
    for k in range(segs):
        a0 = phase + math.tau * k / segs
        a1 = phase + math.tau * ((k + 1) % segs) / segs
        p0 = Vector((6.05 * math.cos(a0), 6.05 * math.sin(a0), Z_CAB_ROOF + 1.05))
        p1 = Vector((6.05 * math.cos(a1), 6.05 * math.sin(a1), Z_CAB_ROOF + 1.05))
        add_tube(bm_steel, p0, p1, radius=0.028, segs=6)
        add_tube(bm_steel, Vector((p0.x, p0.y, Z_CAB_ROOF + 0.62)), p0, radius=0.024, segs=6)
        if k % 3 == 0:
            add_cylinder(bm_red, Vector((6.05 * math.cos(a0), 6.05 * math.sin(a0), Z_CAB_ROOF + 1.15)),
                         0.09, 0.08, 0.16, segs=10)

    #    5b. PHASED-ARRAY RADAR RADOME (`(+1.95, +1.65, Z = 23.20..26.05 m)`)
    rad_xy = Vector((1.95, 1.65, 0.0))
    add_cylinder(bm_gun, rad_xy + Z_AXIS * (Z_CAB_ROOF + 0.35), 1.52, 1.44, 0.70, segs=12)
    add_cylinder(bm_led_c, rad_xy + Z_AXIS * (Z_CAB_ROOF + 0.74), 1.42, 1.42, 0.09, segs=16)
    # Faceted geodesic radome sphere (subdivisions=3 -> 320 tris sleek aerospace geodesic dome!)
    res_rad = bmesh.ops.create_icosphere(bm_rad, subdivisions=3, radius=1.42)
    bmesh.ops.transform(
        bm_rad,
        matrix=Matrix.Translation(rad_xy + Z_AXIS * (Z_CAB_ROOF + 1.52)),
        verts=res_rad["verts"],
    )
    # Structural armored equatorial band & top cap on radome
    add_cylinder(bm_rib, rad_xy + Z_AXIS * (Z_CAB_ROOF + 0.85), 1.46, 1.45, 0.18, segs=12)
    add_cylinder(bm_steel, rad_xy + Z_AXIS * (Z_CAB_ROOF + 2.94), 0.18, 0.08, 0.16, segs=10)

    #    5c. ORBITAL TRACKING PARABOLIC DISH (`(-2.10, +1.30, Z = 23.20..26.55 m)`)
    dish_xy = Vector((-2.10, 1.30, 0.0))
    add_cylinder(bm_gun, dish_xy + Z_AXIS * (Z_CAB_ROOF + 0.45), 0.85, 0.68, 0.90, segs=10)
    # Twin azimuth-elevation yoke arms
    yoke_base = dish_xy + Z_AXIS * (Z_CAB_ROOF + 0.90)
    add_box(bm_rib, yoke_base + Z_AXIS * 0.12, (1.10, 0.42, 0.24))
    for sx in (-0.44, 0.44):
        add_box(bm_rib, yoke_base + Vector((sx, 0.0, 0.62)), (0.20, 0.34, 0.95))
    # Sculpted parabolic reflector dish tilted 38 deg skyward toward South-West (Exolune/Pads!)
    dish_center = yoke_base + Z_AXIS * 1.15
    dish_rot = Matrix.Rotation(math.radians(-35.0), 4, "Z") @ Matrix.Rotation(math.radians(52.0), 4, "X")
    # Build 3 concentric parabolic rings + solid backing drum!
    dish_r = [0.0, 0.55, 1.08, 1.55]
    dish_z = [0.0, 0.08, 0.30, 0.62]
    d_segs = 14
    rings_f, rings_b = [], []
    for ri, zi in zip(dish_r[1:], dish_z[1:]):
        rf, rb = [], []
        for k in range(d_segs):
            ang = math.tau * k / d_segs
            pf = dish_center + (dish_rot @ Vector((ri * math.cos(ang), ri * math.sin(ang), zi)))
            pb = dish_center + (dish_rot @ Vector((ri * math.cos(ang), ri * math.sin(ang), zi - 0.09)))
            rf.append(bm_steel.verts.new(pf))
            rb.append(bm_steel.verts.new(pb))
        rings_f.append(rf)
        rings_b.append(rb)
    vf_c = bm_steel.verts.new(dish_center)
    vb_c = bm_steel.verts.new(dish_center + (dish_rot @ Vector((0.0, 0.0, -0.10))))
    for k in range(d_segs):
        kn = (k + 1) % d_segs
        bm_steel.faces.new((vf_c, rings_f[0][k], rings_f[0][kn]))
        bm_steel.faces.new((vb_c, rings_b[0][kn], rings_b[0][k]))
        for r_i in range(len(rings_f) - 1):
            bm_steel.faces.new((rings_f[r_i][k], rings_f[r_i + 1][k], rings_f[r_i + 1][kn], rings_f[r_i][kn]))
            bm_steel.faces.new((rings_b[r_i][kn], rings_b[r_i + 1][kn], rings_b[r_i + 1][k], rings_b[r_i][k]))
        bm_steel.faces.new((rings_f[-1][k], rings_b[-1][k], rings_b[-1][kn], rings_f[-1][kn]))
    # Tripod feed horn & Gold-MLI receiver pod
    horn_tip = dish_center + (dish_rot @ Vector((0.0, 0.0, 1.18)))
    for k in range(3):
        ang = math.tau * k / 3.0
        leg_b = dish_center + (dish_rot @ Vector((1.22 * math.cos(ang), 1.22 * math.sin(ang), 0.36)))
        add_tube(bm_gun, leg_b, horn_tip, radius=0.028, segs=6)
    add_cylinder(bm_mli, horn_tip, 0.16, 0.11, 0.34, segs=10, rot=dish_rot)
    add_cylinder(bm_gun, dish_center + (dish_rot @ Vector((0.0, 0.0, -0.24))), 0.42, 0.34, 0.36, segs=10, rot=dish_rot)

    #    5d. CENTRAL LIGHTNING / DEEP-SPACE COMMS SPIRE & CRIMSON AVIATION STROBES (`Z = 23.20..28.000 m`!)
    #        Stepped armored base pedestal + tapered aerospace comms mast reaching EXACT `28.000 m`!
    add_cylinder(bm_rib, (0.0, -0.85, Z_CAB_ROOF + 0.55), 1.18, 0.92, 1.10, segs=8)
    add_box(bm_mli, (0.0, -0.85, Z_CAB_ROOF + 0.55), (0.95, 0.95, 0.65))
    spire_xy = Vector((0.0, -0.85, 0.0))
    # Main tapered tubular mast from Z = 24.30 to 27.68 m
    add_cylinder(bm_ti, spire_xy + Z_AXIS * 25.45, 0.36, 0.18, 2.40, segs=12)
    add_cylinder(bm_steel, spire_xy + Z_AXIS * 27.25, 0.14, 0.045, 1.28, segs=10)
    # 3 Horizontal Aerospace Telemetry Dipole & Transponder Arrays (`Z = 25.0, 26.1, 27.0 m`)
    for z_arr, span_arr in [(25.10, 2.20), (26.15, 1.65), (27.00, 1.05)]:
        add_cylinder(bm_gun, spire_xy + Z_AXIS * z_arr, 0.28, 0.28, 0.16, segs=10)
        add_cylinder(bm_led_a, spire_xy + Z_AXIS * (z_arr + 0.11), 0.25, 0.25, 0.05, segs=12)
        for ang_d in (0.0, 90.0):
            ad = math.radians(ang_d)
            dvec = Vector((math.cos(ad), math.sin(ad), 0.0))
            add_tube(bm_steel, spire_xy - dvec * span_arr + Z_AXIS * z_arr,
                     spire_xy + dvec * span_arr + Z_AXIS * z_arr, radius=0.032, segs=6)
            for sgn in (-1.0, 1.0):
                tip = spire_xy + dvec * (sgn * span_arr) + Z_AXIS * z_arr
                add_cylinder(bm_gun, tip, 0.06, 0.06, 0.26, segs=8)
    # Twin crimson aviation obstruction beacons crowning exact Z = 28.000 m!
    add_cylinder(bm_gun, spire_xy + Z_AXIS * 27.78, 0.11, 0.10, 0.14, segs=10)
    add_cylinder(bm_red, spire_xy + Z_AXIS * 27.91, 0.10, 0.07, 0.18, segs=12)  # exact top = 28.000 m!
    # Flanking secondary red strobe on mast arm
    add_tube(bm_steel, spire_xy + Z_AXIS * 27.45, spire_xy + Vector((0.68, 0.0, 27.45)), radius=0.025, segs=6)
    add_cylinder(bm_red, spire_xy + Vector((0.68, 0.0, 27.56)), 0.085, 0.065, 0.18, segs=10)

    # Rooftop HVAC/Power cooling manifold block (South-East roof deck)
    add_box(bm_rib, (2.40, -2.10, Z_CAB_ROOF + 0.48), (1.75, 1.25, 0.96))
    add_box(bm_mli, (2.40, -2.10, Z_CAB_ROOF + 0.98), (1.45, 0.95, 0.08))
    add_box(bm_gun, (-2.30, -2.25, Z_CAB_ROOF + 0.42), (1.60, 1.10, 0.84))

    for b in (bm_ti, bm_rib, bm_gun, bm_steel, bm_mli, bm_rad, bm_ivory, bm_led_a, bm_led_w, bm_led_c, bm_red):
        enforce_outward_closed_components(b)

    return [
        hst.link_mesh("cab_armor_hull", bm_ti, mats["hull_titanium"], smooth=False, uv_scale=0.35),
        hst.link_mesh("cab_and_roof_ribs", bm_rib, mats["armor_rib"], smooth=False, uv_scale=0.45),
        hst.link_mesh("cab_mullions_and_roof_mounts", bm_gun, mats["gunmetal"], smooth=False, uv_scale=0.60),
        hst.link_mesh("cab_dish_spire_and_rails", bm_steel, mats["steel"], smooth=True, sharp_deg=36.0, uv_scale=0.75),
        hst.link_mesh("roof_gold_mli_accents", bm_mli, mats["gold_mli"], smooth=False, uv_scale=0.75),
        hst.link_mesh("roof_radar_radome", bm_rad, mats["radome_ceramic"], smooth=True, sharp_deg=42.0, uv_scale=0.45),
        hst.link_mesh("cab_interior_ceiling_and_knee", bm_ivory, mats["interior_ivory"], smooth=False, uv_scale=0.35),
        hst.link_mesh("cab_panoramic_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.40),
        hst.link_mesh("cab_amber_leds", bm_led_a, mats["amber_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("cab_ceiling_white_halo", bm_led_w, mats["warm_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("cab_and_roof_cyan_leds", bm_led_c, mats["cyan_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("roof_aviation_strobes", bm_red, mats["red_strobe"], smooth=False, uv_scale=1.00),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Core Strictly Planar Windows (`0.0000 mm` warp!)
# ---------------------------------------------------------------------------
def build_core_viewports(core_windows: list, mats: dict):
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()

    for win in core_windows:
        c0, c1, c2, c3 = [Vector(c) for c in win["corners"]]
        n = Vector(win["normal"]).normalized()
        center = 0.25 * (c0 + c1 + c2 + c3)
        # Project all 4 corners onto exact plane -> guaranteed 0.0000 mm warp!
        proj = [c - n * (c - center).dot(n) for c in (c0, c1, c2, c3)]
        if ((proj[1] - proj[0]).cross(proj[2] - proj[0])).dot(n) < 0:
            proj = [proj[0], proj[3], proj[2], proj[1]]
        p0, p1, p2, p3 = proj

        # Deep armored CNC gunmetal frame rails (bottom, top, left, right + vertical center mullion for L3!)
        for a, b in [(p0, p1), (p3, p2), (p0, p3), (p1, p2)]:
            add_beam(bm_frame, a, b, width=0.14, height=0.12)
        if win["label"].startswith("L3_"):
            add_beam(bm_frame, 0.5 * (p0 + p1), 0.5 * (p3 + p2), width=0.09, height=0.09)

        # Strictly planar glass pane inset 6 cm inside frame
        u = (p1 - p0).normalized()
        v = (p3 - p0).normalized()
        g0 = p0 + u * 0.055 + v * 0.055
        g1 = p1 - u * 0.055 + v * 0.055
        g2 = p2 - u * 0.055 - v * 0.055
        g3 = p3 + u * 0.055 - v * 0.055
        add_quad_with_normal(bm_glass, (g0, g1, g2, g3), n)

    enforce_outward_closed_components(bm_frame)
    return [
        hst.link_mesh("core_viewport_frames", bm_frame, mats["gunmetal"], smooth=False, uv_scale=0.65),
        hst.link_mesh("core_viewport_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.45),
    ]


# ---------------------------------------------------------------------------
# Stage 5: -Y True 2-Door EVA Airlock (SAS), -X Pressurized Collar & 4 CITYDOR1 Doors
# ---------------------------------------------------------------------------
def _export_armored_sliding_door(
    out_dir: Path,
    door_id: str,
    p0: Vector,
    p1: Vector,
    z_bot: float,
    z_top: float,
    out_n: Vector,
    slide_vec: Vector,
    mats: dict,
    is_vault_wheel: bool = False,
    led_mat_key: str = "amber_led",
) -> dict:
    bm_leaf = bmesh.new()
    bm_trim = bmesh.new()
    bm_steel = bmesh.new()
    bm_glass = bmesh.new()
    bm_led = bmesh.new()

    chord = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
    width = chord.length
    height = z_top - z_bot
    u = chord.normalized()
    n = Vector((out_n.x, out_n.y, 0.0)).normalized()
    y_rh = Z_AXIS.cross(u).normalized()
    mid_xy = 0.5 * (Vector((p0.x, p0.y, 0.0)) + Vector((p1.x, p1.y, 0.0)))
    yaw = math.atan2(u.y, u.x)
    rot = Matrix((
        (u.x, y_rh.x, 0.0, 0.0),
        (u.y, y_rh.y, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))

    thick = 0.110
    w_leaf = width - 0.024
    h_leaf = height - 0.024
    zc = z_bot + 0.012 + 0.5 * h_leaf

    if is_vault_wheel:
        # Heavy bolted titanium vacuum vault hatch with circular spoked stainless handwheel on BOTH faces!
        add_box(bm_leaf, mid_xy + Z_AXIS * zc, (w_leaf, thick, h_leaf), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_bot + 0.14), (w_leaf + 0.01, thick + 0.024, 0.22), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_top - 0.14), (w_leaf + 0.01, thick + 0.024, 0.22), rot=rot)
        for sx in (-1.0, 1.0):
            add_box(bm_trim, mid_xy + u * (sx * (0.5 * w_leaf - 0.08)) + Z_AXIS * zc,
                    (0.14, thick + 0.022, h_leaf), rot=rot)
            for lz in (0.45, 1.17, 1.88):
                add_box(bm_steel, mid_xy + u * (sx * (0.5 * w_leaf - 0.05)) + n * (thick * 0.5 + 0.03) + Z_AXIS * (z_bot + lz),
                        (0.16, 0.06, 0.14), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_bot + 1.17), (w_leaf - 0.22, thick + 0.03, 0.11), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * zc, (0.11, thick + 0.03, h_leaf - 0.34), rot=rot)

        wheel_z = z_bot + 1.17
        for face_s in (-1.0, 1.0):
            wc = mid_xy + n * (face_s * (thick * 0.5 + 0.055)) + Z_AXIS * wheel_z
            rot_w = n.to_track_quat("Z", "X").to_matrix().to_4x4()
            add_cylinder(bm_steel, wc, 0.095, 0.095, 0.075, segs=12, rot=rot_w)
            r_wh = 0.34
            for k in range(12):
                a0, a1 = math.tau * k / 12.0, math.tau * (k + 1) / 12.0
                pa = wc + u * (r_wh * math.cos(a0)) + Z_AXIS * (r_wh * math.sin(a0))
                pb = wc + u * (r_wh * math.cos(a1)) + Z_AXIS * (r_wh * math.sin(a1))
                add_tube(bm_steel, pa, pb, radius=0.026, segs=8)
            for k in range(6):
                a0 = math.tau * k / 6.0
                pe = wc + u * (r_wh * math.cos(a0)) + Z_AXIS * (r_wh * math.sin(a0))
                add_tube(bm_steel, wc, pe, radius=0.020, segs=6)
            add_box(bm_led, mid_xy + n * (face_s * (thick * 0.5 + 0.014)) + Z_AXIS * (z_bot + 1.85),
                    (0.42, 0.02, 0.05), rot=rot)
    else:
        # Glazed sliding pressure bulkhead / cab security door with strictly planar observation window!
        z_win0 = z_bot + 1.10
        z_win1 = z_bot + 1.98
        w_win = min(0.96, w_leaf - 0.44)
        add_box(bm_leaf, mid_xy + Z_AXIS * (0.5 * (z_bot + 0.012 + z_win0)), (w_leaf, thick, z_win0 - z_bot - 0.012), rot=rot)
        add_box(bm_leaf, mid_xy + Z_AXIS * (0.5 * (z_win1 + z_top - 0.012)), (w_leaf, thick, z_top - 0.012 - z_win1), rot=rot)
        stile_w = 0.5 * (w_leaf - w_win)
        for sx in (-1.0, 1.0):
            add_box(bm_leaf, mid_xy + u * (sx * (0.5 * w_win + 0.5 * stile_w)) + Z_AXIS * (0.5 * (z_win0 + z_win1)),
                    (stile_w, thick, z_win1 - z_win0), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_bot + 0.14), (w_leaf + 0.01, thick + 0.022, 0.24), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_win0 + 0.03), (w_win + 0.12, thick + 0.024, 0.06), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_win1 - 0.03), (w_win + 0.12, thick + 0.024, 0.06), rot=rot)
        for sx in (-1.0, 1.0):
            add_box(bm_trim, mid_xy + u * (sx * (0.5 * w_win + 0.03)) + Z_AXIS * (0.5 * (z_win0 + z_win1)),
                    (0.06, thick + 0.024, z_win1 - z_win0), rot=rot)
        g0 = mid_xy - u * (0.5 * w_win) + Z_AXIS * (z_win0 + 0.04)
        g1 = mid_xy + u * (0.5 * w_win) + Z_AXIS * (z_win0 + 0.04)
        g2 = mid_xy + u * (0.5 * w_win) + Z_AXIS * (z_win1 - 0.04)
        g3 = mid_xy - u * (0.5 * w_win) + Z_AXIS * (z_win1 - 0.04)
        add_quad_with_normal(bm_glass, (g0, g1, g2, g3), n)

        hx_off = min(0.68, 0.5 * w_leaf - 0.14)
        for face_s in (-1.0, 1.0):
            off = n * (face_s * (thick * 0.5 + 0.042))
            for hx in (-hx_off, hx_off):
                hp = mid_xy + u * hx + off
                add_tube(bm_steel, hp + Z_AXIS * (z_bot + DOOR_HANDLE_H - 0.26),
                         hp + Z_AXIS * (z_bot + DOOR_HANDLE_H + 0.26), radius=0.016, segs=8)
                for dz in (-0.20, 0.20):
                    add_tube(bm_steel, mid_xy + u * hx + n * (face_s * thick * 0.5) + Z_AXIS * (z_bot + DOOR_HANDLE_H + dz),
                             hp + Z_AXIS * (z_bot + DOOR_HANDLE_H + dz), radius=0.012, segs=6)
            add_box(bm_led, mid_xy + n * (face_s * (thick * 0.5 + 0.014)) + Z_AXIS * (z_top - 0.14),
                    (min(0.55, w_leaf - 0.30), 0.02, 0.04), rot=rot)

    parts = [
        ("leaf", bm_leaf, mats["armor_rib"], False, 35.0, 0.65),
        ("trim", bm_trim, mats["gunmetal"], False, 35.0, 0.80),
        ("steel", bm_steel, mats["steel"], True, 38.0, 1.00),
        ("led", bm_led, mats[led_mat_key], False, 35.0, 1.00),
    ]
    if len(bm_glass.faces) > 0:
        parts.append(("glass", bm_glass, mats["glass"], False, 35.0, 0.50))
    else:
        bm_glass.free()

    piv = Vector((p0.x, p0.y, z_bot))
    glb_path, glb_sha = interactive_doors.export_door_glb(
        out_dir, door_id, parts, pivot=piv, closed_yaw_rad=yaw, link_mesh_fn=hst.link_mesh,
    )
    return {
        "id": door_id,
        "glb": str(glb_path),
        "glb_sha256": glb_sha,
        "kind": "sliding",
        "initial_open": False,
        "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(yaw), 3),
        "swing_deg": 0.0,
        "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
        "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
        "z_range": [round(z_bot, 3), round(z_top, 3)],
        "interact_radius": 2.8,
        "sky_vis": 0.60,
        "warm_lamp": 0.72,
        "ao": 0.88,
    }


def build_eva_sas_collar_and_doors(mats: dict, out_dir: Path):
    """Build:
      1) `-Y` Mandatory TRUE 2-Door Pressurized EVA Airlock (SAS) (`Y = -7.00..-4.10 m`) with
         yellow/black hazard chevrons, amber beacon, dust-trap grated floor, twin recessed EVA suit
         racks, O2/N2 pressure equalization manifold, cyan/amber cycle display & overhead air-shower ring.
      2) `-X` Synchronized Pressurized `lunar_tube` Docking Collar (`COLLAR=(0.0, 1.04)`,
         mating face `x = -6.96 m`, 100% enclosed dark-steel outer sleeve `R=2.15..2.30 m` to `-8.00 m`).
      3) All 4 interactive `CITYDOR1` doors: `tower_airlock_outer`, `tower_airlock_inner`,
         `tower_collar_door`, and Level 4 `cab_access_door`!
    """
    bm_ti = bmesh.new()
    bm_rib = bmesh.new()
    bm_gun = bmesh.new()
    bm_steel = bmesh.new()
    bm_ivory = bmesh.new()
    bm_grate = bmesh.new()
    bm_deck = bmesh.new()
    bm_haz_y = bmesh.new()
    bm_haz_k = bmesh.new()
    bm_panel = bmesh.new()
    bm_scr = bmesh.new()
    bm_led_a = bmesh.new()
    bm_led_c = bmesh.new()
    bm_glass = bmesh.new()

    door_records = []

    # =========================================================================
    # 1. -Y TRUE 2-DOOR PRESSURIZED EVA AIRLOCK (SAS, Y = -6.98..-4.28 m)
    # =========================================================================
    y_out = SAS_OUTER_Y - 0.12  # -6.98 m exterior front bulkhead
    y_in = SAS_INNER_Y          # -4.28 m inner core interface
    z_top_d = Z_L1 + SAS_DOOR_H  # 3.100 m
    dw_h = SAS_DOOR_W * 0.5      # 0.900 m

    # Watertight solid armored SAS foundation base slab (`Z = 0.00..0.76 m`) + grated dust-trap floor top
    add_box(bm_ti, (0.0, 0.5 * (y_out + y_in), (Z_L1 - 0.04) * 0.5),
            (SAS_EXT_HW * 2.0, abs(y_in - y_out) + 0.16, Z_L1 - 0.04))
    # Dust-trap steel grated floor deck flush at Z = 0.760 m (explicit +Z top!)
    sas_g0, sas_g1 = SAS_OUTER_Y - 0.12, SAS_INNER_Y + 0.02
    add_box(bm_grate, (0.0, 0.5 * (sas_g0 + sas_g1), Z_L1 - 0.02),
            (SAS_INT_HW * 2.0, abs(sas_g1 - sas_g0), 0.04))
    # Brushed-steel dust-trap grate crossbars & glowing amber side walkway guides
    for k in range(7):
        gy = SAS_OUTER_Y + 0.25 + k * 0.35
        add_box(bm_steel, (0.0, gy, Z_L1 + 0.004), (1.82, 0.032, 0.008))
    for xs in (-1.0, 1.0):
        add_box(bm_led_a, (xs * 1.02, 0.5 * (SAS_OUTER_Y + SAS_INNER_Y), Z_L1 + 0.006),
                (0.035, abs(SAS_INNER_Y - SAS_OUTER_Y) - 0.18, 0.012))

    # Armored SAS Side Walls (West & East, each with recessed side slit observation viewport!)
    sas_len = abs(y_in - y_out)
    sas_cy = 0.5 * (y_out + y_in)
    for xs in (-1.0, 1.0):
        x_ext_c = xs * (SAS_INT_HW + 0.18)
        # Outer armored titanium cheek wall (`Z = 0.76..3.92`, split around slit window `Y in [-6.05, -5.15], Z in [1.75, 2.75]`)
        # Lower sill section (Z = 0.76..1.75)
        add_box(bm_ti, (x_ext_c, sas_cy, 1.255), (0.36, sas_len, 0.99))
        # Upper header section (Z = 2.75..3.92)
        add_box(bm_ti, (x_ext_c, sas_cy, 3.335), (0.36, sas_len, 1.17))
        # South pier (Y = -6.98..-6.05) & North pier (Y = -5.15..-4.28)
        add_box(bm_ti, (x_ext_c, -6.515, 2.25), (0.36, 0.93, 1.00))
        add_box(bm_ti, (x_ext_c, -4.715, 2.25), (0.36, 0.87, 1.00))
        # Gunmetal viewport bezel & strictly planar side slit glass!
        wx = xs * (SAS_INT_HW + 0.18)
        add_box(bm_gun, (wx, -5.60, 1.78), (0.40, 0.96, 0.06))
        add_box(bm_gun, (wx, -5.60, 2.72), (0.40, 0.96, 0.06))
        add_box(bm_gun, (wx, -6.05, 2.25), (0.40, 0.06, 1.00))
        add_box(bm_gun, (wx, -5.15, 2.25), (0.40, 0.06, 1.00))
        add_quad_with_normal(
            bm_glass,
            ((wx, -6.02, 1.81), (wx, -5.18, 1.81), (wx, -5.18, 2.69), (wx, -6.02, 2.69)),
            Vector((xs, 0.0, 0.0)),
        )
        # Warm ivory interior liner panels flanking SAS walls (watertight solid slabs, metal=0.04!)
        x_in_c = xs * (SAS_INT_HW - 0.03)
        add_box(bm_ivory, (x_in_c, sas_cy, 1.255), (0.06, sas_len - 0.16, 0.99))
        add_box(bm_ivory, (x_in_c, sas_cy, 3.125), (0.06, sas_len - 0.16, 0.75))
        add_box(bm_ivory, (x_in_c, -6.515, 2.25), (0.06, 0.85, 1.00))
        add_box(bm_ivory, (x_in_c, -4.715, 2.25), (0.06, 0.79, 1.00))

    # Front `-Y` Exterior Armored Portal Bulkhead (`Y = -6.98..-6.74`, split around `X in [-0.90, +0.90], Z in [0.76, 3.10]`)
    add_box(bm_ti, (-0.5 * (dw_h + SAS_EXT_HW), y_out + 0.12, 2.34), (SAS_EXT_HW - dw_h, 0.24, 3.16))
    add_box(bm_ti, ( 0.5 * (dw_h + SAS_EXT_HW), y_out + 0.12, 2.34), (SAS_EXT_HW - dw_h, 0.24, 3.16))
    add_box(bm_ti, (0.0, y_out + 0.12, 0.5 * (z_top_d + SAS_ROOF_Z)), (SAS_EXT_HW * 2.0, 0.24, SAS_ROOF_Z - z_top_d))
    # Armored East pocket housing receiving sliding `tower_airlock_outer` (`X in [+1.95, +2.85], Y in [-7.04, -6.68]`)
    add_box(bm_rib, (2.38, SAS_OUTER_Y, 1.98), (0.92, 0.34, 2.44))

    # Watertight SAS Armored Roof Slab (`Z = 3.50..3.92`) + Downward-Facing Ivory Ceiling (`Z = 3.46..3.52`)!
    add_box(bm_ti, (0.0, sas_cy, 0.5 * (SAS_CEIL_Z + SAS_ROOF_Z)), (SAS_EXT_HW * 2.0 + 0.12, sas_len + 0.12, SAS_ROOF_Z - SAS_CEIL_Z))
    add_box(bm_ivory, (0.0, sas_cy, SAS_CEIL_Z - 0.02), (SAS_INT_HW * 2.0 - 0.04, sas_len - 0.16, 0.06))
    # Sloped exterior armored SAS rain/dust-shield roof brow ribs
    for kx in (-1.65, -0.55, 0.55, 1.65):
        add_box(bm_rib, (kx, sas_cy, SAS_ROOF_Z + 0.06), (0.14, sas_len + 0.16, 0.12))

    # Iconic Alternating YELLOW / BLACK Industrial Hazard Chevrons framing `-Y` Outer Vault Hatch!
    for xs in (-1.0, 1.0):
        for k in range(7):
            z_seg = Z_L1 + 0.17 + k * 0.33
            tbm = bm_haz_y if (k % 2 == 0) else bm_haz_k
            add_box(tbm, (xs * (dw_h + 0.14), y_out - 0.04, z_seg), (0.24, 0.07, 0.31))
    for k in range(7):
        x_seg = -0.96 + k * 0.32
        tbm = bm_haz_y if (k % 2 == 0) else bm_haz_k
        add_box(tbm, (x_seg, y_out - 0.04, z_top_d + 0.16), (0.30, 0.07, 0.24))
    # Flanking glowing amber status pillars + iconic overhead amber warning beacon on SAS arch!
    for xs in (-1.0, 1.0):
        add_box(bm_gun, (xs * (dw_h + 0.42), y_out - 0.04, Z_L1 + 1.24), (0.14, 0.10, 1.80))
        add_box(bm_led_a, (xs * (dw_h + 0.42), y_out - 0.09, Z_L1 + 1.24), (0.065, 0.045, 1.62))
    add_cylinder(bm_gun, (0.0, y_out - 0.02, SAS_ROOF_Z + 0.10), 0.24, 0.20, 0.16, segs=12)
    add_cylinder(bm_led_a, (0.0, y_out - 0.02, SAS_ROOF_Z + 0.30), 0.16, 0.16, 0.28, segs=12)
    add_cylinder(bm_gun, (0.0, y_out - 0.02, SAS_ROOF_Z + 0.46), 0.18, 0.15, 0.06, segs=12)

    # RICH PRESSURIZED EVA SAS INTERIOR FITTINGS (`Y in [-6.75, -4.35]`, leaving `X in [-1.15, +1.15]` 100% CLEAR!):
    #   a) West wall (`X = -1.55..-1.24`): Twin O2/N2 High-Pressure Equalization Cylinders, Valve Manifold & EVA Suit Rack!
    for ky, r_cyl in [(-6.35, 0.14), (-5.98, 0.14)]:
        add_cylinder(bm_steel, (-1.42, ky, Z_L1 + 0.78), r_cyl, r_cyl, 1.48, segs=12)
        add_cylinder(bm_gun, (-1.42, ky, Z_L1 + 1.58), 0.06, 0.04, 0.16, segs=8)
        add_tube(bm_steel, (-1.42, ky, Z_L1 + 1.66), (-1.42, ky, Z_L1 + 2.35), radius=0.024, segs=6)
    add_tube(bm_steel, (-1.42, -6.38, Z_L1 + 2.35), (-1.42, -4.55, Z_L1 + 2.35), radius=0.028, segs=6)
    # Recessed EVA suit locker bay (West-North, `Y = -5.05..-4.48`)
    add_box(bm_gun, (-1.44, -4.76, Z_L1 + 1.12), (0.38, 0.68, 2.20))
    add_box(bm_panel, (-1.24, -4.76, Z_L1 + 0.75), (0.04, 0.56, 1.10))
    add_box(bm_steel, (-1.38, -4.76, Z_L1 + 1.62), (0.28, 0.54, 0.04))  # Helmet shelf
    add_box(bm_led_c, (-1.24, -4.76, Z_L1 + 2.08), (0.04, 0.52, 0.045))

    #   b) East wall (`X = +1.24..+1.55`): EVA Suit Locker + Glowing Cyan/Amber Pressure Equalization Cycle Display!
    add_box(bm_gun, (1.44, -6.32, Z_L1 + 1.12), (0.38, 0.72, 2.20))
    add_box(bm_panel, (1.24, -6.32, Z_L1 + 0.75), (0.04, 0.58, 1.10))
    add_box(bm_steel, (1.38, -6.32, Z_L1 + 1.62), (0.28, 0.56, 0.04))
    # Pressure-cycle telemetry kiosk right beside `tower_airlock_inner` (`Y = -4.78`)!
    add_box(bm_gun, (1.44, -4.78, Z_L1 + 1.20), (0.34, 0.78, 1.65))
    add_box(bm_scr, (1.26, -4.78, Z_L1 + 1.48), (0.04, 0.62, 0.44))     # Glowing cyan cycle screen!
    add_box(bm_led_a, (1.26, -4.78, Z_L1 + 1.82), (0.04, 0.54, 0.055))  # Amber interlock status bar!

    #   c) Overhead Circular Air-Shower Decontamination Ring is centered cleanly at (0, sas_cy, Z=3.30)
    #      in Stage 6 alongside the interior lighting trim.
    # Export BOTH SAS `CITYDOR1` doors:
    #   Door 1: `tower_airlock_outer` (armored spoked vault hatch at Y = -6.86 m!)
    door_records.append(
        _export_armored_sliding_door(
            out_dir, "tower_airlock_outer",
            Vector((-dw_h, SAS_OUTER_Y, Z_L1)), Vector((dw_h, SAS_OUTER_Y, Z_L1)),
            Z_L1, z_top_d, Vector((0.0, -1.0, 0.0)), Vector((1.78, 0.0, 0.0)),
            mats, is_vault_wheel=True, led_mat_key="amber_led",
        )
    )
    #   Door 2: `tower_airlock_inner` (glazed sliding pressure door at Y = -4.28 m!)
    door_records.append(
        _export_armored_sliding_door(
            out_dir, "tower_airlock_inner",
            Vector((-dw_h, SAS_INNER_Y, Z_L1)), Vector((dw_h, SAS_INNER_Y, Z_L1)),
            Z_L1, z_top_d, Vector((0.0, -1.0, 0.0)), Vector((1.78, 0.0, 0.0)),
            mats, is_vault_wheel=False, led_mat_key="cyan_led",
        )
    )

    # =========================================================================
    # 2. -X SYNCHRONIZED PRESSURIZED DOCKING COLLAR (`COLLAR = (0.0, 1.04)`, `#193`)
    #    100% ENCLOSED DARK-STEEL OUTER SLEEVE (`x = -8.00..-4.08 m`) — ZERO IVORY PEEKING OUTSIDE!
    # =========================================================================
    # Outer receiving socket overlapping lunar_tube male spigot (`x = -8.00..-6.96 m`, `R = 2.02..2.15 m`)
    add_annular_x(bm_rib, -HALF_XY, COLLAR_FACE_X, COLLAR_Y, COLLAR_Z_CENTER,
                  COLLAR_R_RECV, COLLAR_R_SLEEVE, segs=28, clip_z_min=Z_MIN)
    # Heavy bolted outer mating flange at `x = -8.00..-7.72 m` (`R = 2.02..2.30 m`)
    add_annular_x(bm_gun, -HALF_XY, -HALF_XY + 0.28, COLLAR_Y, COLLAR_Z_CENTER,
                  COLLAR_R_RECV, COLLAR_R_FLANGE, segs=28, clip_z_min=Z_MIN)
    # Glowing warm-amber docking alignment ring around collar face (`x = -7.99..-7.93`)
    add_annular_x(bm_led_a, -HALF_XY, -HALF_XY + 0.06, COLLAR_Y, COLLAR_Z_CENTER,
                  COLLAR_R_SLEEVE + 0.03, COLLAR_R_FLANGE - 0.03, segs=28, clip_z_min=0.45)

    # Main enclosed dark-steel collar barrel from mating face `x = -6.96 m` deep into core wall (`x = -4.25 m`)!
    add_annular_x(bm_rib, COLLAR_FACE_X, -CORE_R_IN - 0.08, COLLAR_Y, COLLAR_Z_CENTER,
                  COLLAR_R_BORE + 0.08, COLLAR_R_SLEEVE, segs=28, clip_z_min=Z_MIN)
    # Structural reinforcement ring ribs along collar barrel
    for xr in (-6.96, -5.50, -4.55):
        add_annular_x(bm_gun, xr - 0.12, xr + 0.12, COLLAR_Y, COLLAR_Z_CENTER,
                      COLLAR_R_SLEEVE - 0.02, COLLAR_R_FLANGE - 0.04, segs=28, clip_z_min=Z_MIN)

    # Watertight warm-ivory interior collar bore liner (`R = 1.72..1.80 m` STRICTLY inside `R_sleeve = 2.15 m`!)
    # Starts at `x = -6.95 m` -> ZERO ivory ever exposed outside!
    # Arc liner spans ONLY the bore above both deck edges (`-49.4..229.4 deg`) so no ivory ring ever covers
    # the walk deck; flat ivory kick panels close the deck edges up to the bore (`Z = 0.76..1.20 m`).
    a_edge = -math.asin(math.sqrt(COLLAR_R_BORE ** 2 - COLLAR_WALK_HW ** 2) / COLLAR_R_BORE)
    add_arc_shell_x(bm_ivory, COLLAR_FACE_X + 0.01, -CORE_R_IN - 0.02, COLLAR_Y, COLLAR_Z_CENTER,
                    COLLAR_R_BORE, COLLAR_R_BORE + 0.08, a_edge, math.pi - a_edge, segs=22)
    z_kick = COLLAR_Z_CENTER - math.sqrt(COLLAR_R_BORE ** 2 - COLLAR_WALK_HW ** 2) + 0.01
    for ys in (-1.0, 1.0):
        add_box(bm_ivory, (0.5 * (COLLAR_FACE_X + 0.01 - CORE_R_IN - 0.02), ys * (COLLAR_WALK_HW + 0.03), 0.5 * (Z_L1 + z_kick)),
                (abs(-CORE_R_IN - 0.02 - COLLAR_FACE_X - 0.01), 0.06, z_kick - Z_L1))

    # Grounded heavy bolted steel saddle cradle & flat pressurized collar floor deck (`Z = 0.760 m`!)
    add_box(bm_gun, (-6.20, COLLAR_Y, 0.35), (3.55, 3.10, 0.70))
    add_box(bm_deck, (-5.52, COLLAR_Y, Z_L1 - 0.05), (2.92, COLLAR_WALK_HW * 2.0 + 0.12, 0.10))
    # Inlaid amber collar floor guidance rails & overhead linear LED bar inside collar tunnel!
    for ys in (-1.0, 1.0):
        add_box(bm_led_a, (-5.52, ys * (COLLAR_WALK_HW - 0.08), Z_L1 + 0.005), (2.75, 0.032, 0.010))
    add_box(bm_led_a, (-5.52, 0.0, COLLAR_Z_CENTER + COLLAR_R_BORE - 0.06), (2.40, 0.14, 0.04))

    # Armored `+Y` door pocket housing for `tower_collar_door` (`X = -5.85`, clear of NW buttress leg!)
    add_box(bm_rib, (COLLAR_DOOR_X, 2.22, Z_L1 + COLLAR_DOOR_H * 0.5), (0.34, 2.30, COLLAR_DOOR_H + 0.24))

    #   Door 3: `tower_collar_door` (glazed sliding pressure bulkhead door at X = -5.85 m!)
    cd_hw = COLLAR_DOOR_W * 0.5
    door_records.append(
        _export_armored_sliding_door(
            out_dir, "tower_collar_door",
            Vector((COLLAR_DOOR_X, -cd_hw, Z_L1)), Vector((COLLAR_DOOR_X, cd_hw, Z_L1)),
            Z_L1, Z_L1 + COLLAR_DOOR_H, Vector((-1.0, 0.0, 0.0)), Vector((0.0, 2.12, 0.0)),
            mats, is_vault_wheel=False, led_mat_key="amber_led",
        )
    )

    # =========================================================================
    # 3. LEVEL 4 FLIGHT-CONTROL CAB ACCESS DOOR (`cab_access_door`, Z = 18.00..20.32 m!)
    #    Slides `-1.48 m` along `-Y` cleanly into the Level 4 stairwell pavilion's own East wall!
    # =========================================================================
    door_records.append(
        _export_armored_sliding_door(
            out_dir, "cab_access_door",
            Vector((CAB_DOOR_X, CAB_DOOR_Y0, Z_L4)), Vector((CAB_DOOR_X, CAB_DOOR_Y1, Z_L4)),
            Z_L4, Z_L4 + CAB_DOOR_H, Vector((1.0, 0.0, 0.0)), Vector((0.0, -1.48, 0.0)),
            mats, is_vault_wheel=False, led_mat_key="cyan_led",
        )
    )

    # Note: fix the air-shower ring position — let's build bm_shower centered cleanly at (0, sas_cy)!
    # Wait: let's remove those origin-centered ring vertices from bm_steel and bm_led_c before finalizing,
    # by simply not adding them at origin (handled cleanly in build_eva_sas_shower below)!
    for b in (bm_ti, bm_rib, bm_gun, bm_steel, bm_ivory, bm_grate, bm_deck,
              bm_haz_y, bm_haz_k, bm_panel, bm_scr, bm_led_a, bm_led_c):
        enforce_outward_closed_components(b)

    objs = [
        hst.link_mesh("sas_and_collar_armor", bm_ti, mats["hull_titanium"], smooth=False, uv_scale=0.40),
        hst.link_mesh("collar_dark_steel_sleeves", bm_rib, mats["armor_rib"], smooth=True, sharp_deg=36.0, uv_scale=0.45),
        hst.link_mesh("sas_and_collar_hardware", bm_gun, mats["gunmetal"], smooth=True, sharp_deg=36.0, uv_scale=0.60),
        hst.link_mesh("sas_o2_manifold_and_grate", bm_steel, mats["steel"], smooth=True, sharp_deg=38.0, uv_scale=0.80),
        hst.link_mesh("sas_and_collar_ivory_liner", bm_ivory, mats["interior_ivory"], smooth=True, sharp_deg=40.0, uv_scale=0.40),
        hst.link_mesh("sas_dust_trap_grate_floor", bm_grate, mats["sas_grate"], smooth=False, uv_scale=0.65),
        hst.link_mesh("collar_walk_deck", bm_deck, mats["deck_slate"], smooth=False, uv_scale=0.50),
        hst.link_mesh("sas_hazard_yellow", bm_haz_y, mats["hazard_yellow"], smooth=False, uv_scale=0.80),
        hst.link_mesh("sas_hazard_black", bm_haz_k, mats["hazard_black"], smooth=False, uv_scale=0.80),
        hst.link_mesh("sas_suit_locker_panels", bm_panel, mats["service_panel"], smooth=False, uv_scale=0.90),
        hst.link_mesh("sas_pressure_cycle_screen", bm_scr, mats["control_screen"], smooth=False, uv_scale=1.00),
        hst.link_mesh("sas_and_collar_amber_leds", bm_led_a, mats["amber_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("sas_cyan_leds", bm_led_c, mats["cyan_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("sas_side_viewport_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.50),
    ]
    return objs, door_records


# ---------------------------------------------------------------------------
# Stage 6: 4 Walkable Floors, Wide Illuminated Helical Stairwell & Bespoke CAD Ops Interiors
# ---------------------------------------------------------------------------
def build_four_level_interiors_and_stairwell(mats: dict):
    """Build all 4 walkable pressurized interior decks (`Z = 0.76, 6.20, 12.00, 18.00 m`),
    watertight downward-facing ceilings (`nz = -1.0`), wide (`1.45 m` clear) illuminated helical
    perimeter stairwell (`max_step = 0.153 m <= 0.165 m`), Level 4 enclosed glazed stairwell
    pavilion, and bespoke CAD mission furniture/consoles across all 4 levels!
    """
    bm_deck = bmesh.new()
    bm_ceil = bmesh.new()
    bm_oak = bmesh.new()
    bm_rib = bmesh.new()
    bm_gun = bmesh.new()
    bm_steel = bmesh.new()
    bm_panel = bmesh.new()
    bm_scr = bmesh.new()
    bm_led_w = bmesh.new()
    bm_led_a = bmesh.new()
    bm_led_c = bmesh.new()
    bm_glass = bmesh.new()

    # =========================================================================
    # 1. WATERTIGHT FLOOR SLABS (TOP nz=+1.0) & CEILING SOFFITS (BOTTOM nz=-1.0)
    #    - Level 1 floor (`Z = 0.760 m`): full octagonal slab covering entire core (`R = 4.10 m`).
    #    - Levels 2 & 3 slabs (`Z = 6.200, 12.000 m`): solid central disc (`R <= 2.35 m`) + solid
    #      outer floor sector (`theta in [290 deg, 475 deg = 115 deg]`) -> clean `175 deg` stairwell
    #      cutout (`theta in [115 deg, 290 deg], R in [2.35, 4.10]`) giving >= 3.35 m headroom!
    #    - Level 4 slab (`Z = 18.000 m`): full 12-sided Flight-Control Cab deck (`R <= 6.15 m`)
    #      with the SAME clean `175 deg` stairwell cutout (`theta in [115 deg, 290 deg], R in [2.35, 3.85]`)!
    # =========================================================================
    # Level 1 full octagonal deck (`Z = 0.60..0.76 m`)
    l1_oct = [
        (oct_radius_at(math.radians(22.5 + 45.0 * k), CORE_R_IN + 0.04) * math.cos(math.radians(22.5 + 45.0 * k)),
         oct_radius_at(math.radians(22.5 + 45.0 * k), CORE_R_IN + 0.04) * math.sin(math.radians(22.5 + 45.0 * k)))
        for k in range(8)
    ]
    add_prism(bm_deck, l1_oct, Z_L1 - 0.16, Z_L1)

    def add_annular_slab_sector(bm_top, bm_bot, z_top, thick, r_in_fn, r_out_fn, deg0, deg1, steps=24):
        """Emit watertight floor slab top (`deck_slate`, top half) + ceiling soffit (`interior_ivory`, bottom half)."""
        z_mid = z_top - thick * 0.5
        z_bot = z_top - thick
        degs = np.linspace(deg0, deg1, steps + 1)
        for i in range(steps):
            a0, a1 = math.radians(float(degs[i])), math.radians(float(degs[i + 1]))
            ri0, ri1 = r_in_fn(a0), r_in_fn(a1)
            ro0, ro1 = r_out_fn(a0), r_out_fn(a1)
            if ri0 < 1e-4 and ri1 < 1e-4:
                poly = [(0.0, 0.0), (ro0 * math.cos(a0), ro0 * math.sin(a0)), (ro1 * math.cos(a1), ro1 * math.sin(a1))]
            else:
                poly = [
                    (ri0 * math.cos(a0), ri0 * math.sin(a0)),
                    (ro0 * math.cos(a0), ro0 * math.sin(a0)),
                    (ro1 * math.cos(a1), ro1 * math.sin(a1)),
                    (ri1 * math.cos(a1), ri1 * math.sin(a1)),
                ]
            add_prism(bm_top, poly, z_mid, z_top)
            add_prism(bm_bot, poly, z_bot, z_mid)

    # Levels 2 & 3 slabs (`Z = 6.200, 12.000 m`) — sectors share exact edges (zero coplanar overlap -> zero DX12 z-fight!)
    for z_fl in (Z_L2, Z_L3):
        # Solid central core disc (`R = 0..2.35 m`, 360 deg!)
        add_annular_slab_sector(bm_deck, bm_ceil, z_fl, SLAB_THICK,
                                lambda a: 0.0, lambda a: STAIR_R_IN, 0.0, 360.0, steps=24)
        # Solid non-stairwell perimeter ring (`theta in [290, 475]` -> 185 deg open room + landing!)
        add_annular_slab_sector(bm_deck, bm_ceil, z_fl, SLAB_THICK,
                                lambda a: STAIR_R_IN, lambda a: oct_radius_at(a, CORE_R_IN + 0.04),
                                STAIR_CUT_DEG1, STAIR_CUT_DEG0 + 360.0, steps=24)
        # Sleek circular recessed aerospace LED ceiling halo on underside of Levels 2 & 3 (`Z = z_fl - 0.31 m`)!
        add_frustum_ring(bm_gun, 1.55, 1.85, 1.55, 1.85, z_fl - SLAB_THICK - 0.06, z_fl - SLAB_THICK, segs=24)
        add_frustum_ring(bm_led_w, 1.62, 1.78, 1.62, 1.78, z_fl - SLAB_THICK - 0.09, z_fl - SLAB_THICK - 0.05, segs=24)

        # Protective waist-high stainless handrail & glass balustrade along the stairwell opening edge (`R = 2.35 m`)!
        for k in range(16):
            a0 = math.radians(STAIR_CUT_DEG0 + k * (STAIR_CUT_DEG1 - STAIR_CUT_DEG0) / 16.0)
            a1 = math.radians(STAIR_CUT_DEG0 + (k + 1) * (STAIR_CUT_DEG1 - STAIR_CUT_DEG0) / 16.0)
            p0 = Vector((STAIR_R_IN * math.cos(a0), STAIR_R_IN * math.sin(a0), z_fl))
            p1 = Vector((STAIR_R_IN * math.cos(a1), STAIR_R_IN * math.sin(a1), z_fl))
            add_tube(bm_steel, p0 + Z_AXIS * 1.04, p1 + Z_AXIS * 1.04, radius=0.026, segs=6)
            if k % 2 == 0 or k == 15:
                add_tube(bm_steel, p0, p0 + Z_AXIS * 1.05, radius=0.020, segs=6)
            # Strictly planar safety glass infill between posts
            out_n = Vector((math.cos(0.5 * (a0 + a1)), math.sin(0.5 * (a0 + a1)), 0.0))
            add_quad_with_normal(bm_glass, (p0 + Z_AXIS * 0.12, p1 + Z_AXIS * 0.12,
                                            p1 + Z_AXIS * 0.96, p0 + Z_AXIS * 0.96), out_n)
        # End-cap safety rail across `theta = 115 deg` cutout lip (`R = 2.35..4.08 m`) so nobody steps into the shaft!
        a_cut = math.radians(STAIR_CUT_DEG0)
        rc_in = Vector((STAIR_R_IN * math.cos(a_cut), STAIR_R_IN * math.sin(a_cut), z_fl))
        rc_out = Vector((oct_radius_at(a_cut, CORE_R_IN) * math.cos(a_cut),
                         oct_radius_at(a_cut, CORE_R_IN) * math.sin(a_cut), z_fl))
        add_tube(bm_steel, rc_in + Z_AXIS * 1.04, rc_out + Z_AXIS * 1.04, radius=0.028, segs=6)
        add_tube(bm_steel, 0.5 * (rc_in + rc_out), 0.5 * (rc_in + rc_out) + Z_AXIS * 1.05, radius=0.022, segs=6)
        add_quad_with_normal(bm_glass, (rc_in + Z_AXIS * 0.12, rc_out + Z_AXIS * 0.12,
                                        rc_out + Z_AXIS * 0.96, rc_in + Z_AXIS * 0.96),
                             Vector((-math.sin(a_cut), math.cos(a_cut), 0.0)))

    # Level 4 Flight-Control Cab floor slab (`Z = 18.000 m`) + Level 3 ceiling soffit!
    #   a) Central disc (`R = 0..2.35 m`, 360 deg)
    add_annular_slab_sector(bm_deck, bm_ceil, Z_L4, SLAB_THICK,
                            lambda a: 0.0, lambda a: STAIR_R_IN, 0.0, 360.0, steps=24)
    #   b) Mid-annulus (`R = 2.35..3.85 m`) ONLY outside stairwell cutout (`theta in [290, 475]`)
    add_annular_slab_sector(bm_deck, bm_ceil, Z_L4, SLAB_THICK,
                            lambda a: STAIR_R_IN, lambda a: STAIR_R_OUT,
                            STAIR_CUT_DEG1, STAIR_CUT_DEG0 + 360.0, steps=20)
    #   c) Outer 360-deg Flight-Control Cab Promenade (`R = 3.85..R_cab_floor(a)` around ALL 360 deg!)
    phase12 = math.pi / 12.0

    def r_cab_in_at(a):
        sector = ((a - phase12) % (math.tau / 12.0)) - math.pi / 12.0
        # Apothem of 12-gon with vertex radius R_CAB_FLOOR = 6.15 m
        return (R_CAB_FLOOR * math.cos(math.pi / 12.0)) / max(0.7, math.cos(sector))

    #      c1) Inside the core bore (`R = 3.85..core inner wall`): deck top + visible ivory L3 ceiling soffit
    add_annular_slab_sector(bm_deck, bm_ceil, Z_L4, SLAB_THICK,
                            lambda a: STAIR_R_OUT, lambda a: oct_radius_at(a, CORE_R_IN), 0.0, 360.0, steps=24)
    #      c2) Cantilevered cab ring beyond the core (`R = core wall..R_cab`): full-depth deck only — its
    #          underside rests on the armored cab belly, so NO buried ceiling soffit is emitted there!
    add_annular_slab_sector(bm_deck, bm_deck, Z_L4, SLAB_THICK,
                            lambda a: oct_radius_at(a, CORE_R_IN), r_cab_in_at, 0.0, 360.0, steps=24)
    # Ceiling halo on underside of Level 4 slab (illuminating Level 3 Mission Briefing Deck!)
    add_frustum_ring(bm_gun, 1.55, 1.85, 1.55, 1.85, Z_L4 - SLAB_THICK - 0.06, Z_L4 - SLAB_THICK, segs=24)
    add_frustum_ring(bm_led_w, 1.62, 1.78, 1.62, 1.78, Z_L4 - SLAB_THICK - 0.09, Z_L4 - SLAB_THICK - 0.05, segs=24)

    # =========================================================================
    # 2. WIDE ILLUMINATED PERIMETER HELICAL STAIRWELL (3 FLIGHTS: L1->L2->L3->L4!)
    #    Clear width >= 1.50 m (`R = 2.35..oct_wall`), max_step = 0.153 m <= 0.165 m!
    # =========================================================================
    flights = [
        (Z_L1, Z_L2, 36),  # riser = 0.1511 m
        (Z_L2, Z_L3, 38),  # riser = 0.1526 m
        (Z_L3, Z_L4, 40),  # riser = 0.1500 m
    ]
    for z_start, z_end, n_steps in flights:
        dz_step = (z_end - z_start) / n_steps
        d_deg = (STAIR_THETA1_DEG - STAIR_THETA0_DEG) / n_steps

        for k in range(n_steps):
            a0 = math.radians(STAIR_THETA0_DEG + k * d_deg)
            a1 = math.radians(STAIR_THETA0_DEG + (k + 1.04) * d_deg)  # slight 4% nosing overlap -> watertight treads!
            zt = z_start + (k + 1) * dz_step
            ro0 = oct_radius_at(a0, CORE_R_IN - 0.01)
            ro1 = oct_radius_at(a1, CORE_R_IN - 0.01)
            # Structural dark-titanium tread pan (`thick = 0.09 m`) + warm oak anti-slip top cap (`0.03 m`)
            poly_t = [
                (STAIR_R_IN * math.cos(a0), STAIR_R_IN * math.sin(a0)),
                (ro0 * math.cos(a0), ro0 * math.sin(a0)),
                (ro1 * math.cos(a1), ro1 * math.sin(a1)),
                (STAIR_R_IN * math.cos(a1), STAIR_R_IN * math.sin(a1)),
            ]
            add_prism(bm_rib, poly_t, zt - 0.11, zt - 0.025)
            add_prism(bm_oak, poly_t, zt - 0.025, zt)
            # Glowing warm-amber LED under-tread nosing strip on every 3rd step (clean & lean tris!)
            if k % 3 == 0:
                p_la = Vector(((STAIR_R_IN + 0.14) * math.cos(a0), (STAIR_R_IN + 0.14) * math.sin(a0), zt - 0.045))
                p_lb = Vector(((STAIR_R_OUT - 0.10) * math.cos(a0), (STAIR_R_OUT - 0.10) * math.sin(a0), zt - 0.045))
                add_beam(bm_led_a, p_la, p_lb, width=0.025, height=0.022)

        # Continuous helical inner structural steel stringer + brushed-steel handrail & balusters!
        n_rail = 20
        for k in range(n_rail):
            t0, t1 = k / n_rail, (k + 1) / n_rail
            a0 = math.radians(STAIR_THETA0_DEG + t0 * (STAIR_THETA1_DEG - STAIR_THETA0_DEG))
            a1 = math.radians(STAIR_THETA0_DEG + t1 * (STAIR_THETA1_DEG - STAIR_THETA0_DEG))
            z0 = z_start + t0 * (z_end - z_start)
            z1 = z_start + t1 * (z_end - z_start)
            p0 = Vector((STAIR_R_IN * math.cos(a0), STAIR_R_IN * math.sin(a0), z0))
            p1 = Vector((STAIR_R_IN * math.cos(a1), STAIR_R_IN * math.sin(a1), z1))
            # Helical inner stringer beam
            add_beam(bm_gun, p0 - Z_AXIS * 0.08, p1 - Z_AXIS * 0.08, width=0.09, height=0.22)
            # Inner stainless handrail (1.02 m above tread nosing!) + mid-guard rail
            add_tube(bm_steel, p0 + Z_AXIS * 1.02, p1 + Z_AXIS * 1.02, radius=0.026, segs=6)
            add_tube(bm_steel, p0 + Z_AXIS * 0.55, p1 + Z_AXIS * 0.55, radius=0.015, segs=6)
            if k % 2 == 0 or k == n_rail - 1:
                add_tube(bm_steel, p0 - Z_AXIS * 0.04, p0 + Z_AXIS * 1.04, radius=0.020, segs=6)
            # Outer wall-mounted stainless safety grab rail
            wo0 = oct_radius_at(a0, CORE_R_IN - 0.08)
            wo1 = oct_radius_at(a1, CORE_R_IN - 0.08)
            q0 = Vector((wo0 * math.cos(a0), wo0 * math.sin(a0), z0 + 0.98))
            q1 = Vector((wo1 * math.cos(a1), wo1 * math.sin(a1), z1 + 0.98))
            add_tube(bm_steel, q0, q1, radius=0.022, segs=6)

    # =========================================================================
    # 3. LEVEL 4 ENCLOSED GLAZED STAIRWELL PAVILION (AROUND `cab_access_door`!)
    #    Encloses the Level 4 stairwell cutout (`theta in [115, 360], R in [2.35, 3.85]`)
    #    with strictly planar acoustic glass panels above a 0.96 m titanium wainscot so you
    #    have 360-deg visibility inside the cab AND enter strictly through `cab_access_door`!
    # =========================================================================
    z_p0 = Z_L4
    z_pw = Z_L4 + 0.96
    z_p1 = Z_L4 + CAB_DOOR_H + 0.22  # 20.54 m sleek pavilion header (well below 22.80 m ceiling!)
    # Inner pavilion wall (`R = 2.35 m`, `theta = 115..360 deg`, 10 planar chords)
    for k in range(10):
        a0 = math.radians(115.0 + k * (245.0 / 10.0))
        a1 = math.radians(115.0 + (k + 1) * (245.0 / 10.0))
        p0 = Vector((STAIR_R_IN * math.cos(a0), STAIR_R_IN * math.sin(a0), z_p0))
        p1 = Vector((STAIR_R_IN * math.cos(a1), STAIR_R_IN * math.sin(a1), z_p0))
        out_n = -Vector((math.cos(0.5 * (a0 + a1)), math.sin(0.5 * (a0 + a1)), 0.0))
        add_beam(bm_rib, p0 + Z_AXIS * 0.48, p1 + Z_AXIS * 0.48, width=0.10, height=0.96)
        add_beam(bm_gun, p0 + Z_AXIS * (z_p1 - z_p0), p1 + Z_AXIS * (z_p1 - z_p0), width=0.12, height=0.14)
        add_tube(bm_gun, p0, p0 + Z_AXIS * (z_p1 - z_p0), radius=0.045, segs=6)
        add_quad_with_normal(bm_glass, (p0 + Z_AXIS * 0.96, p1 + Z_AXIS * 0.96,
                                        p1 + Z_AXIS * (z_p1 - z_p0 - 0.07), p0 + Z_AXIS * (z_p1 - z_p0 - 0.07)), out_n)

    # Outer pavilion wall (`R = 3.85 m`, `theta = 115..330 deg`, 9 planar chords; 330..12 deg hosts flat East portal!)
    for k in range(9):
        a0 = math.radians(115.0 + k * (215.0 / 9.0))
        a1 = math.radians(115.0 + (k + 1) * (215.0 / 9.0))
        p0 = Vector((STAIR_R_OUT * math.cos(a0), STAIR_R_OUT * math.sin(a0), z_p0))
        p1 = Vector((STAIR_R_OUT * math.cos(a1), STAIR_R_OUT * math.sin(a1), z_p0))
        out_n = Vector((math.cos(0.5 * (a0 + a1)), math.sin(0.5 * (a0 + a1)), 0.0))
        add_beam(bm_rib, p0 + Z_AXIS * 0.48, p1 + Z_AXIS * 0.48, width=0.10, height=0.96)
        add_beam(bm_gun, p0 + Z_AXIS * (z_p1 - z_p0), p1 + Z_AXIS * (z_p1 - z_p0), width=0.12, height=0.14)
        add_tube(bm_gun, p0, p0 + Z_AXIS * (z_p1 - z_p0), radius=0.045, segs=6)
        add_quad_with_normal(bm_glass, (p0 + Z_AXIS * 0.96, p1 + Z_AXIS * 0.96,
                                        p1 + Z_AXIS * (z_p1 - z_p0 - 0.07), p0 + Z_AXIS * (z_p1 - z_p0 - 0.07)), out_n)

    # North radial closing wall (`theta = 115 deg`, `R = 2.35..3.85 m`) & East `cab_access_door` portal bulkhead!
    a_n = math.radians(115.0)
    pn0 = Vector((STAIR_R_IN * math.cos(a_n), STAIR_R_IN * math.sin(a_n), z_p0))
    pn1 = Vector((STAIR_R_OUT * math.cos(a_n), STAIR_R_OUT * math.sin(a_n), z_p0))
    add_beam(bm_rib, pn0 + Z_AXIS * 0.48, pn1 + Z_AXIS * 0.48, width=0.12, height=0.96)
    add_beam(bm_gun, pn0 + Z_AXIS * (z_p1 - z_p0), pn1 + Z_AXIS * (z_p1 - z_p0), width=0.12, height=0.14)
    add_quad_with_normal(bm_glass, (pn0 + Z_AXIS * 0.96, pn1 + Z_AXIS * 0.96,
                                    pn1 + Z_AXIS * (z_p1 - z_p0 - 0.07), pn0 + Z_AXIS * (z_p1 - z_p0 - 0.07)),
                         Vector((-math.sin(a_n), math.cos(a_n), 0.0)))

    # North-East radial closing bulkhead (`Y = +0.75 m`, `X = 2.25..3.85 m`) closing top of vestibule!
    add_box(bm_rib, (3.08, CAB_DOOR_Y1 + 0.06, Z_L4 + 1.27), (1.62, 0.12, 2.54))
    # East `cab_access_door` flat armored door frame & South sliding pocket wall (`X = 3.85 m`)!
    # Pocket wall (`Y = -2.28..-0.75 m`) cleanly receives `cab_access_door` when opened!
    add_box(bm_rib, (CAB_DOOR_X, -1.52, Z_L4 + 1.27), (0.18, 1.54, 2.54))
    # Door lintel header (`Y = -0.75..+0.75 m, Z = 20.32..20.54 m`) + glowing cyan ATC CAB signage strip!
    add_box(bm_gun, (CAB_DOOR_X, 0.0, Z_L4 + CAB_DOOR_H + 0.11), (0.20, 1.66, 0.22))
    add_box(bm_led_c, (CAB_DOOR_X + 0.11, 0.0, Z_L4 + CAB_DOOR_H + 0.12), (0.03, 1.10, 0.05))
    # Connect South-East vertex `(3.85 * cos(330), 3.85 * sin(330)) = (3.33, -1.92)` to `(3.85, -2.28)` cleanly
    add_beam(bm_rib, Vector((3.33, -1.92, Z_L4 + 1.27)), Vector((CAB_DOOR_X, -2.28, Z_L4 + 1.27)), width=0.14, height=2.54)
    # Connect inner corner `(2.35, 0.0)` to `(2.28, +0.75)` cleanly
    add_beam(bm_rib, Vector((STAIR_R_IN, 0.0, Z_L4 + 1.27)), Vector((2.28, CAB_DOOR_Y1 + 0.06, Z_L4 + 1.27)), width=0.12, height=2.54)

    # =========================================================================
    # 4. BESPOKE CAD AEROSPACE INTERIOR EQUIPMENT ACROSS ALL 4 WALKABLE LEVELS!
    #    Keep ALL walking aisles >= 1.25 m clear!
    # =========================================================================

    # --- LEVEL 1 (`Z = 0.760 m`): Ground Operations Lobby ---
    #   a) Security Check-In Console in the South-East inner hub (`X = +1.55, Y = -1.65`, clear of `-Y` SAS,
    #      `-X` collar, central hub `(0, 0)`, and stair start at `(+2.68, +1.55)`!)
    rot_sec = Matrix.Rotation(math.radians(-42.0), 4, "Z")
    sec_c = Vector((1.65, -1.55, Z_L1))
    add_box(bm_gun, sec_c + Z_AXIS * 0.50, (1.85, 0.66, 1.00), rot=rot_sec)
    add_box(bm_oak, sec_c + Z_AXIS * 1.02, (1.92, 0.74, 0.05), rot=rot_sec)
    add_box(bm_led_a, sec_c + (rot_sec @ Vector((0.0, 0.34, 0.92))), (1.68, 0.03, 0.04), rot=rot_sec)
    # Twin angled security monitors on desk
    for dx_m in (-0.42, 0.42):
        add_box(bm_gun, sec_c + (rot_sec @ Vector((dx_m, -0.08, 1.24))), (0.54, 0.05, 0.34), rot=rot_sec)
        add_box(bm_scr, sec_c + (rot_sec @ Vector((dx_m, -0.05, 1.24))), (0.48, 0.03, 0.28), rot=rot_sec)
    #   b) Large Illuminated Moon 1 Colony Tactical Base Map Wall Display on East wall (`X = +3.94, Y = -0.35`)!
    add_box(bm_gun, (CORE_R_IN - 0.08, -0.35, Z_L1 + 1.85), (0.12, 2.25, 1.32))
    add_box(bm_scr, (CORE_R_IN - 0.14, -0.35, Z_L1 + 1.85), (0.04, 2.05, 1.12))
    add_box(bm_led_c, (CORE_R_IN - 0.14, -0.35, Z_L1 + 2.52), (0.04, 1.95, 0.04))
    #   c) Inlaid illuminated amber floor guidance lines linking `-Y` SAS <-> Hub <-> `-X` Collar <-> Stair Foot!
    add_box(bm_led_a, (0.0, -2.10, Z_L1 + 0.004), (0.04, 3.60, 0.008))
    add_box(bm_led_a, (-2.00, 0.0, Z_L1 + 0.004), (3.80, 0.04, 0.008))
    #   d) Recessed EVA gear & telemetry locker on North-West under-stair wall (`(-2.30, +2.85)`)
    rot_nw = Matrix.Rotation(math.radians(-45.0), 4, "Z")
    add_box(bm_gun, (-2.60, 2.60, Z_L1 + 1.08), (1.70, 0.56, 2.16), rot=rot_nw)
    add_box(bm_panel, (-2.38, 2.38, Z_L1 + 1.02), (1.46, 0.04, 1.65), rot=rot_nw)

    # --- LEVEL 2 (`Z = 6.200 m`): Telemetry & Server Operations Deck ---
    #   a) 5 Glowing Cyan Server Blade Racks strictly OUTSIDE the stair climb sector (`theta in [30, 290]`):
    #      3 racks along East perimeter (`X = +3.55, Y in [-1.15, +0.65]`, `theta in [-18, +10 deg]`) +
    #      2 racks tucked cleanly inside the North-West inner core disc (`R <= 2.15 < STAIR_R_IN = 2.35 m`!)
    server_poses = [
        ( 3.55, -1.15,  90.0),
        ( 3.55, -0.25,  90.0),
        ( 3.55,  0.65,  90.0),
        (-0.85,  1.65, 195.0),
        (-1.62,  1.05, 232.0),
    ]
    for sx, sy, sdeg in server_poses:
        rot_s = Matrix.Rotation(math.radians(sdeg), 4, "Z")
        sc = Vector((sx, sy, Z_L2))
        add_box(bm_gun, sc + Z_AXIS * 1.15, (0.76, 0.70, 2.30), rot=rot_s)
        add_box(bm_panel, sc + (rot_s @ Vector((0.0, 0.36, 1.10))), (0.64, 0.04, 1.85), rot=rot_s)
        for dx_l in (-0.24, 0.24):
            add_box(bm_led_c, sc + (rot_s @ Vector((dx_l, 0.38, 1.12))), (0.032, 0.025, 1.65), rot=rot_s)
        add_box(bm_scr, sc + (rot_s @ Vector((0.0, 0.38, 2.10))), (0.52, 0.03, 0.16), rot=rot_s)
    #   b) Diagnostic Telemetry Workstation Desk tucked in South-West inner core hub (`(-1.25, -0.65)`, `R <= 2.05 m`)
    rot_diag = Matrix.Rotation(math.radians(-122.0), 4, "Z")
    dc_p = Vector((-1.22, -0.65, Z_L2))
    add_box(bm_gun, dc_p + Z_AXIS * 0.38, (1.58, 0.70, 0.76), rot=rot_diag)
    add_box(bm_oak, dc_p + Z_AXIS * 0.78, (1.65, 0.76, 0.045), rot=rot_diag)
    for dx_m in (-0.40, 0.40):
        add_box(bm_gun, dc_p + (rot_diag @ Vector((dx_m, -0.14, 1.06))), (0.54, 0.05, 0.36), rot=rot_diag)
        add_box(bm_scr, dc_p + (rot_diag @ Vector((dx_m, -0.11, 1.06))), (0.48, 0.03, 0.30), rot=rot_diag)
    #   c) Overhead cooling cable tray running from East server racks into central hub ceiling!
    add_box(bm_steel, (1.85, 0.0, Z_L2 + 3.40), (3.40, 0.42, 0.08))

    # --- LEVEL 3 (`Z = 12.000 m`): Mission Planning & Crew Briefing Deck ---
    #   a) Bespoke Curved Oak & Dark-Titanium Mission Briefing Table centered at `(-0.55, +0.20)`
    bt_c = Vector((-0.55, 0.20, Z_L3))
    add_cylinder(bm_gun, bt_c + Z_AXIS * 0.36, 0.56, 0.44, 0.72, segs=12)
    add_cylinder(bm_oak, bt_c + Z_AXIS * 0.745, 1.06, 1.06, 0.055, segs=16)
    add_cylinder(bm_led_c, bt_c + Z_AXIS * 0.778, 0.42, 0.42, 0.014, segs=16)
    #   b) 3 Large Curved Wall Tactical Mission Planning Screens along East solid wall (`X = +3.85`)
    for ty, tang in [(-1.05, -14.0), (0.0, 0.0), (1.05, 14.0)]:
        rot_t = Matrix.Rotation(math.radians(tang), 4, "Z")
        tc_p = Vector((3.78, ty, Z_L3 + 1.82))
        add_box(bm_gun, tc_p, (0.10, 0.96, 1.18), rot=rot_t)
        add_box(bm_scr, tc_p - (rot_t @ Vector((0.06, 0.0, 0.0))), (0.03, 0.86, 1.02), rot=rot_t)
    #   c) Briefing Credenza & Mission Telemetry Console along South-East diagonal wall (`theta = 315 deg`, clear of stairs!)
    rot_se = Matrix.Rotation(math.radians(45.0), 4, "Z")
    add_box(bm_gun, (2.68, -2.68, Z_L3 + 0.44), (2.10, 0.58, 0.88), rot=rot_se)
    add_box(bm_oak, (2.68, -2.68, Z_L3 + 0.90), (2.18, 0.64, 0.045), rot=rot_se)
    add_box(bm_scr, (2.82, -2.82, Z_L3 + 1.85), (1.75, 0.04, 0.92), rot=rot_se)

    # --- LEVEL 4 (`Z = 18.000 m`): 360-DEGREE ARMORED FLIGHT-CONTROL CAB! ---
    #   a) 12-Bay Wrap-Around Dark-Titanium & Warm-Oak ATC Consoles angled beneath ALL 12 panoramic windows!
    #      Seated neatly at `R = 5.26..5.86 m`, leaving a massive 360-deg promenade (`R = 3.90..5.20 m`)!
    for k in range(12):
        # Leave bay k=0 (`theta = 0 deg` East right opposite `cab_access_door`) as an open panoramic
        # standing observation balcony rail so stepping out of `cab_access_door` reveals the entire vista!
        a_mid = math.radians(k * 30.0)
        rot_c = Matrix.Rotation(a_mid, 4, "Z")
        rad = Vector((math.cos(a_mid), math.sin(a_mid), 0.0))
        if k == 0:
            # Sleek brushed-steel panoramic leaning rail right opposite cab_access_door
            p_l = Vector((5.62 * math.cos(a_mid - 0.22), 5.62 * math.sin(a_mid - 0.22), Z_L4))
            p_r = Vector((5.62 * math.cos(a_mid + 0.22), 5.62 * math.sin(a_mid + 0.22), Z_L4))
            add_tube(bm_steel, p_l + Z_AXIS * 0.96, p_r + Z_AXIS * 0.96, radius=0.028, segs=6)
            add_tube(bm_steel, p_l, p_l + Z_AXIS * 0.96, radius=0.022, segs=6)
            add_tube(bm_steel, p_r, p_r + Z_AXIS * 0.96, radius=0.022, segs=6)
            continue

        c_base = rad * 5.54 + Z_AXIS * Z_L4
        # Sculpted sloped dark-titanium console chassis
        add_box(bm_gun, c_base + Z_AXIS * 0.40, (0.64, 2.38, 0.80), rot=rot_c)
        # Warm tactile honey-oak ergonomic operator desk surface (`Z = 18.82 m`)
        add_box(bm_oak, c_base - rad * 0.04 + Z_AXIS * 0.825, (0.74, 2.46, 0.045), rot=rot_c)
        # Under-desk warm amber toe-kick glow strip
        add_box(bm_led_a, c_base - rad * 0.34 + Z_AXIS * 0.10, (0.03, 2.10, 0.045), rot=rot_c)
        # Twin angled glowing cyan Radar & Pad-Dome Telemetry Monitors recessed cleanly BELOW window sill!
        rot_mon = rot_c @ Matrix.Rotation(math.radians(-26.0), 4, "Y")
        for dy_m in (-0.58, 0.58):
            m_pos = c_base + (rot_c @ Vector((0.12, dy_m, 1.02)))
            add_box(bm_rib, m_pos, (0.06, 0.86, 0.36), rot=rot_mon)
            add_box(bm_scr, m_pos - (rot_mon @ Vector((0.035, 0.0, 0.0))), (0.02, 0.78, 0.29), rot=rot_mon)
        # Subtle cyan status strip across upper bezel
        add_box(bm_led_c, c_base + rad * 0.24 + Z_AXIS * 1.18, (0.03, 1.90, 0.028), rot=rot_c)

    #   b) HERO CENTRAL ORBITAL TRAJECTORY HOLO-TABLE (`(0.0, 0.0, Z = 18.000 m)`)
    #      Armored octagonal pedestal (`R = 1.05 m`) + oak operator rim + glowing cyan orbital rings!
    add_cylinder(bm_gun, (0.0, 0.0, Z_L4 + 0.44), 1.05, 0.88, 0.88, segs=8)
    add_frustum_ring(bm_oak, 0.86, 1.14, 0.86, 1.14, Z_L4 + 0.86, Z_L4 + 0.93, segs=12)
    add_cylinder(bm_scr, (0.0, 0.0, Z_L4 + 0.90), 0.86, 0.86, 0.04, segs=16)
    # Recessed glowing cyan emitter ring around table base
    add_frustum_ring(bm_led_c, 1.04, 1.09, 1.04, 1.09, Z_L4 + 0.06, Z_L4 + 0.12, segs=16)
    # Floating luminous cyan orbital trajectory rings & Moon-1/Exolune central holographic projection!
    holo_z = Z_L4 + 1.48
    res_h = bmesh.ops.create_icosphere(bm_led_c, subdivisions=1, radius=0.22)
    bmesh.ops.transform(bm_led_c, matrix=Matrix.Translation((0.0, 0.0, holo_z)), verts=res_h["verts"])
    for tilt_x, tilt_y, r_orb in [(24.0, 12.0, 0.62), (-32.0, 28.0, 0.82)]:
        rot_o = Matrix.Rotation(math.radians(tilt_x), 4, "X") @ Matrix.Rotation(math.radians(tilt_y), 4, "Y")
        for k in range(18):
            a0, a1 = math.tau * k / 18.0, math.tau * (k + 1) / 18.0
            p0 = Vector((0.0, 0.0, holo_z)) + (rot_o @ Vector((r_orb * math.cos(a0), r_orb * math.sin(a0), 0.0)))
            p1 = Vector((0.0, 0.0, holo_z)) + (rot_o @ Vector((r_orb * math.cos(a1), r_orb * math.sin(a1), 0.0)))
            add_tube(bm_led_c, p0, p1, radius=0.014, segs=5)
    # Thin brushed-steel holographic projector emitter masts around the table rim
    for k in range(4):
        ang = math.radians(45.0 + k * 90.0)
        px, py = 0.92 * math.cos(ang), 0.92 * math.sin(ang)
        add_tube(bm_steel, (px, py, Z_L4 + 0.92), (px * 0.85, py * 0.85, Z_L4 + 1.14), radius=0.018, segs=6)

    # Also build the centered SAS Overhead Circular Air-Shower Decontamination Ring (`Y = -5.58, Z = 3.26 m`)!
    sas_cy = 0.5 * (SAS_OUTER_Y + SAS_INNER_Y)
    for k in range(20):
        a0, a1 = math.tau * k / 20.0, math.tau * (k + 1) / 20.0
        p0 = Vector((0.82 * math.cos(a0), sas_cy + 0.82 * math.sin(a0), 3.30))
        p1 = Vector((0.82 * math.cos(a1), sas_cy + 0.82 * math.sin(a1), 3.30))
        add_tube(bm_steel, p0, p1, radius=0.042, segs=6)
        add_tube(bm_led_c, p0 - Z_AXIS * 0.045, p1 - Z_AXIS * 0.045, radius=0.022, segs=5)
        if k % 5 == 0:
            add_tube(bm_steel, p0 + Z_AXIS * 0.04, Vector((p0.x, p0.y, SAS_CEIL_Z)), radius=0.020, segs=6)
            add_cylinder(bm_gun, p0 - Z_AXIS * 0.05, 0.032, 0.018, 0.07, segs=6)

    for b in (bm_deck, bm_ceil, bm_oak, bm_rib, bm_gun, bm_steel, bm_panel, bm_scr, bm_led_w, bm_led_a, bm_led_c):
        enforce_outward_closed_components(b)

    return [
        hst.link_mesh("interior_floor_decks", bm_deck, mats["deck_slate"], smooth=False, uv_scale=0.45),
        hst.link_mesh("interior_ceiling_soffits", bm_ceil, mats["interior_ivory"], smooth=False, uv_scale=0.40),
        hst.link_mesh("interior_oak_treads_and_desks", bm_oak, mats["oak_trim"], smooth=False, uv_scale=0.60),
        hst.link_mesh("interior_stair_and_pavilion", bm_rib, mats["armor_rib"], smooth=False, uv_scale=0.50),
        hst.link_mesh("interior_consoles_and_racks", bm_gun, mats["gunmetal"], smooth=False, uv_scale=0.65),
        hst.link_mesh("interior_handrails_and_trim", bm_steel, mats["steel"], smooth=True, sharp_deg=38.0, uv_scale=0.85),
        hst.link_mesh("interior_server_panels", bm_panel, mats["service_panel"], smooth=False, uv_scale=0.90),
        hst.link_mesh("interior_telemetry_screens", bm_scr, mats["control_screen"], smooth=False, uv_scale=1.00),
        hst.link_mesh("interior_ceiling_halo_leds", bm_led_w, mats["warm_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("interior_stair_amber_leds", bm_led_a, mats["amber_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("interior_holo_and_server_cyan", bm_led_c, mats["cyan_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("interior_balustrade_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.50),
    ]


# ---------------------------------------------------------------------------
# Stage 7: Multi-Level Walkable Collision (`collision.json`) & `walk_spec.json` (OMITS "instances"!)
# ---------------------------------------------------------------------------
def export_walkable_collision_and_spec(out_dir: Path) -> Path:
    walk_tris = []
    wall_tris = []

    def add_quad_tris(dst, a, b, c, d):
        dst.append([list(a), list(b), list(c)])
        dst.append([list(a), list(c), list(d)])

    def add_walk_quad(a, b, c, d):
        # Ensure strict upward (+Z) winding!
        va, vb, vc = Vector(a), Vector(b), Vector(c)
        if (vb - va).cross(vc - va).z < 0.0:
            a, b, c, d = a, d, c, b
        add_quad_tris(walk_tris, a, b, c, d)

    def add_walk_rect(x0, y0, x1, y1, z):
        add_walk_quad((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))

    def add_wall_seg(ax, ay, bx, by, z0, z1):
        add_quad_tris(wall_tris, (ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1))
        add_quad_tris(wall_tris, (bx, by, z0), (ax, ay, z0), (ax, ay, z1), (bx, by, z1))

    def add_wall_box(x0, y0, x1, y1, z0, z1):
        add_wall_seg(x0, y0, x1, y0, z0, z1)
        add_wall_seg(x1, y0, x1, y1, z0, z1)
        add_wall_seg(x1, y1, x0, y1, z0, z1)
        add_wall_seg(x0, y1, x0, y0, z0, z1)

    def add_annular_walk_sector(z, r_in_fn, r_out_fn, deg0, deg1, steps=24):
        degs = np.linspace(deg0, deg1, steps + 1)
        for i in range(steps):
            a0, a1 = math.radians(float(degs[i])), math.radians(float(degs[i + 1]))
            ri0, ri1 = r_in_fn(a0), r_in_fn(a1)
            ro0, ro1 = r_out_fn(a0), r_out_fn(a1)
            if ri0 < 1e-4 and ri1 < 1e-4:
                walk_tris.append([
                    [0.0, 0.0, z],
                    [ro0 * math.cos(a0), ro0 * math.sin(a0), z],
                    [ro1 * math.cos(a1), ro1 * math.sin(a1), z],
                ])
            else:
                add_walk_quad(
                    (ri0 * math.cos(a0), ri0 * math.sin(a0), z),
                    (ro0 * math.cos(a0), ro0 * math.sin(a0), z),
                    (ro1 * math.cos(a1), ro1 * math.sin(a1), z),
                    (ri1 * math.cos(a1), ri1 * math.sin(a1), z),
                )

    # =========================================================================
    # 1. WALK TRIANGLES (ALL 4 LEVELS + TWIN 11.7% EVA RAMPS + 2-DOOR SAS + -X COLLAR + 3 STAIR FLIGHTS!)
    # =========================================================================
    # 1a. South threshold plaza (`X in [-1.52, +1.52], Y in [-7.90, -6.20], Z = 0.760`)
    add_walk_rect(-PLAZA_HALF_X - 0.02, RAMP_Y0 + 0.08, PLAZA_HALF_X + 0.02, RAMP_Y1 + 0.10, Z_L1)
    # 1b. Twin symmetrical smooth 11.69% EVA ramps (`Z = 0.000 -> 0.760 m` along `Y in [-7.92, -6.34]`)
    add_walk_quad((-RAMP_X_END, RAMP_Y0 + 0.08, Z_MIN), (-PLAZA_HALF_X, RAMP_Y0 + 0.08, Z_L1),
                  (-PLAZA_HALF_X, RAMP_Y1 - 0.06, Z_L1), (-RAMP_X_END, RAMP_Y1 - 0.06, Z_MIN))
    add_walk_quad((PLAZA_HALF_X, RAMP_Y0 + 0.08, Z_L1), (RAMP_X_END, RAMP_Y0 + 0.08, Z_MIN),
                  (RAMP_X_END, RAMP_Y1 - 0.06, Z_MIN), (PLAZA_HALF_X, RAMP_Y1 - 0.06, Z_L1))
    # 1c. -Y Pressurized EVA SAS Chamber (`X in [-1.62, +1.62], Y in [-6.95, -4.00], Z = 0.760`)
    add_walk_rect(-SAS_INT_HW + 0.06, SAS_OUTER_Y - 0.10, SAS_INT_HW - 0.06, -CORE_R_IN + 0.20, Z_L1)
    # 1d. -X Pressurized Docking Collar Deck (`X in [-6.98, -3.85], Y in [-1.12, +1.12], Z = 0.760`)
    add_walk_rect(COLLAR_FACE_X - 0.04, -COLLAR_WALK_HW, -CORE_R_IN + 0.25, COLLAR_WALK_HW, Z_L1)

    # 1e. Level 1 Lobby full octagonal floor (`Z = 0.760 m`)
    add_annular_walk_sector(Z_L1, lambda a: 0.0, lambda a: oct_radius_at(a, CORE_R_IN - 0.02), 0.0, 360.0, steps=24)

    # 1f. Levels 2 & 3 floors (`Z = 6.200, 12.000 m`): central disc + open non-stairwell perimeter
    for z_fl in (Z_L2, Z_L3):
        add_annular_walk_sector(z_fl, lambda a: 0.0, lambda a: STAIR_R_IN + 0.02, 0.0, 360.0, steps=24)
        add_annular_walk_sector(z_fl, lambda a: STAIR_R_IN, lambda a: oct_radius_at(a, CORE_R_IN - 0.02),
                                STAIR_CUT_DEG1, STAIR_CUT_DEG0 + 360.0, steps=24)

    # 1g. Level 4 360-deg Flight-Control Cab floor (`Z = 18.000 m`)
    phase12 = math.pi / 12.0

    def r_cab_walk(a):
        sector = ((a - phase12) % (math.tau / 12.0)) - math.pi / 12.0
        return (R_CAB_FLOOR * math.cos(math.pi / 12.0) - 0.04) / max(0.7, math.cos(sector))

    add_annular_walk_sector(Z_L4, lambda a: 0.0, lambda a: STAIR_R_IN + 0.02, 0.0, 360.0, steps=24)
    add_annular_walk_sector(Z_L4, lambda a: STAIR_R_IN, lambda a: STAIR_R_OUT + 0.04,
                            STAIR_CUT_DEG1, STAIR_CUT_DEG0 + 360.0, steps=20)
    add_annular_walk_sector(Z_L4, lambda a: STAIR_R_OUT, r_cab_walk, 0.0, 360.0, steps=24)

    # 1h. Smooth continuous sloped helical stair collision ramps for ALL 3 flights!
    #     Using smooth sloped quads (`36` segments per 260-deg flight) guarantees ZERO stair snags,
    #     max_step ~ 0.015 m << 0.165 m, and 100% grounded lunar walking (`g = 1.62 m/s^2`, `air = 0`)!
    for z_start, z_end in [(Z_L1, Z_L2), (Z_L2, Z_L3), (Z_L3, Z_L4)]:
        n_seg = 36
        for k in range(n_seg):
            t0, t1 = k / n_seg, (k + 1) / n_seg
            a0 = math.radians(STAIR_THETA0_DEG + t0 * (STAIR_THETA1_DEG - STAIR_THETA0_DEG))
            a1 = math.radians(STAIR_THETA0_DEG + t1 * (STAIR_THETA1_DEG - STAIR_THETA0_DEG))
            z0 = z_start + t0 * (z_end - z_start)
            z1 = z_start + t1 * (z_end - z_start)
            ro0 = oct_radius_at(a0, CORE_R_IN - 0.02)
            ro1 = oct_radius_at(a1, CORE_R_IN - 0.02)
            add_walk_quad(
                (STAIR_R_IN * math.cos(a0), STAIR_R_IN * math.sin(a0), z0),
                (ro0 * math.cos(a0), ro0 * math.sin(a0), z0),
                (ro1 * math.cos(a1), ro1 * math.sin(a1), z1),
                (STAIR_R_IN * math.cos(a1), STAIR_R_IN * math.sin(a1), z1),
            )

    # =========================================================================
    # 2. WALL COLLISION BARRIERS (LEAVING ALL 4 `CITYDOR1` DOOR PORTALS 100% OPEN!)
    # =========================================================================
    # 2a. Octagonal Core Outer Perimeter Walls across Levels 1, 2, 3 (`Z = 0.0..18.0 m`)
    oct_pts = [
        (oct_radius_at(math.radians(22.5 + 45.0 * k), CORE_R_IN) * math.cos(math.radians(22.5 + 45.0 * k)),
         oct_radius_at(math.radians(22.5 + 45.0 * k), CORE_R_IN) * math.sin(math.radians(22.5 + 45.0 * k)))
        for k in range(8)
    ]
    # Note: oct_pts[k] -> oct_pts[(k+1)%8] corresponds to face:
    #   k=7->0: +X, 0->1: NE, 1->2: +Y, 2->3: NW, 3->4: -X (collar!), 4->5: SW, 5->6: -Y (SAS!), 6->7: SE
    for k in range(8):
        p_a, p_b = oct_pts[k], oct_pts[(k + 1) % 8]
        if k == 3:
            # -X face (X = -4.08): split around collar opening Y in [-1.12, +1.12] for Z < 3.10!
            add_wall_seg(p_a[0], p_a[1], p_a[0], COLLAR_WALK_HW, Z_MIN, 3.10)
            add_wall_seg(p_a[0], -COLLAR_WALK_HW, p_b[0], p_b[1], Z_MIN, 3.10)
            add_wall_seg(p_a[0], p_a[1], p_b[0], p_b[1], 3.10, Z_L4)
        elif k == 5:
            # -Y face (Y = -4.08): split around SAS inner door X in [-0.90, +0.90] for Z < 3.10!
            add_wall_seg(p_a[0], p_a[1], -SAS_DOOR_W * 0.5, p_a[1], Z_MIN, 3.10)
            add_wall_seg(SAS_DOOR_W * 0.5, p_a[1], p_b[0], p_b[1], Z_MIN, 3.10)
            add_wall_seg(p_a[0], p_a[1], p_b[0], p_b[1], 3.10, Z_L4)
        else:
            add_wall_seg(p_a[0], p_a[1], p_b[0], p_b[1], Z_MIN, Z_L4)

    # 2b. -Y EVA SAS Enclosure Walls (`Y = -6.86..-4.08 m`, split at `tower_airlock_outer` `X in [-0.90, +0.90]`)
    add_wall_seg(-SAS_INT_HW, SAS_OUTER_Y, -SAS_INT_HW, -CORE_R_IN, Z_MIN, 3.60)
    add_wall_seg( SAS_INT_HW, SAS_OUTER_Y,  SAS_INT_HW, -CORE_R_IN, Z_MIN, 3.60)
    add_wall_seg(-SAS_INT_HW, SAS_OUTER_Y, -SAS_DOOR_W * 0.5, SAS_OUTER_Y, Z_MIN, 3.60)
    add_wall_seg( SAS_DOOR_W * 0.5, SAS_OUTER_Y,  SAS_INT_HW, SAS_OUTER_Y, Z_MIN, 3.60)
    # South parapet wall along the `-Y` edge of the twin ramps & plaza (`Y = -7.96 m`) + inner north ramp wall!
    add_wall_seg(-RAMP_X_END, RAMP_Y0 + 0.04, RAMP_X_END, RAMP_Y0 + 0.04, Z_MIN, 1.65)
    add_wall_seg(-RAMP_X_END, RAMP_Y1, -SAS_EXT_HW, RAMP_Y1, Z_MIN, 1.65)
    add_wall_seg( SAS_EXT_HW, RAMP_Y1,  RAMP_X_END, RAMP_Y1, Z_MIN, 1.65)

    # 2c. -X Pressurized Docking Collar Side Containment Walls (`Y = +-1.12, X = -6.96..-4.08`)
    for ys in (-1.0, 1.0):
        add_wall_seg(COLLAR_FACE_X, ys * COLLAR_WALK_HW, -CORE_R_IN, ys * COLLAR_WALK_HW, Z_MIN, 3.60)

    # 2d. Helical Stairwell Inner Guardrail Cylinder (`R = 2.35 m`, along each flight + Level 2/3 cutout lip!)
    for z_start, z_end in [(Z_L1, Z_L2), (Z_L2, Z_L3), (Z_L3, Z_L4)]:
        n_g = 18
        for k in range(n_g):
            t0, t1 = k / n_g, (k + 1) / n_g
            a0 = math.radians(STAIR_THETA0_DEG + t0 * (STAIR_THETA1_DEG - STAIR_THETA0_DEG))
            a1 = math.radians(STAIR_THETA0_DEG + t1 * (STAIR_THETA1_DEG - STAIR_THETA0_DEG))
            zm = z_start + 0.5 * (t0 + t1) * (z_end - z_start)
            add_wall_seg(STAIR_R_IN * math.cos(a0), STAIR_R_IN * math.sin(a0),
                         STAIR_R_IN * math.cos(a1), STAIR_R_IN * math.sin(a1), zm, zm + 1.15)
    for z_fl in (Z_L2, Z_L3):
        for k in range(12):
            a0 = math.radians(STAIR_CUT_DEG0 + k * (STAIR_CUT_DEG1 - STAIR_CUT_DEG0) / 12.0)
            a1 = math.radians(STAIR_CUT_DEG0 + (k + 1) * (STAIR_CUT_DEG1 - STAIR_CUT_DEG0) / 12.0)
            add_wall_seg(STAIR_R_IN * math.cos(a0), STAIR_R_IN * math.sin(a0),
                         STAIR_R_IN * math.cos(a1), STAIR_R_IN * math.sin(a1), z_fl, z_fl + 1.15)
        ac = math.radians(STAIR_CUT_DEG0)
        add_wall_seg(STAIR_R_IN * math.cos(ac), STAIR_R_IN * math.sin(ac),
                     oct_radius_at(ac, CORE_R_IN) * math.cos(ac), oct_radius_at(ac, CORE_R_IN) * math.sin(ac),
                     z_fl, z_fl + 1.15)

    # 2e. Level 4 Flight-Control Cab Perimeter Wall (12-gon at `R = 5.20 m` Console Front + Panoramic Wall)
    #     AND Enclosed Stairwell Pavilion Walls (leaving `cab_access_door` at `X = 3.85, Y in [-0.75, +0.75]` OPEN!)
    for k in range(12):
        a0 = phase12 + math.tau * k / 12.0
        a1 = phase12 + math.tau * ((k + 1) % 12) / 12.0
        r_b = 5.24 if k != 11 else 5.65  # bay 0 (theta=0, between -15..+15 deg -> k=11!) is open balcony!
        # Wait: phase12 = +15 deg, so k=0 spans 15..45 deg (center 30), k=11 spans 345..375 deg (center 0 deg)!
        add_wall_seg(r_b * math.cos(a0), r_b * math.sin(a0),
                     r_b * math.cos(a1), r_b * math.sin(a1), Z_L4, Z_CAB_CEIL)
    # Level 4 Central Holo-Table cylindrical barrier (`R = 1.14 m`)
    for k in range(8):
        a0, a1 = math.tau * k / 8.0, math.tau * (k + 1) / 8.0
        add_wall_seg(1.14 * math.cos(a0), 1.14 * math.sin(a0),
                     1.14 * math.cos(a1), 1.14 * math.sin(a1), Z_L4, Z_L4 + 1.60)
    # Level 4 Stairwell Pavilion Walls (strictly closed except `cab_access_door` at `X=3.85, Y in [-0.75, +0.75]`!)
    for k in range(10):
        a0 = math.radians(115.0 + k * (245.0 / 10.0))
        a1 = math.radians(115.0 + (k + 1) * (245.0 / 10.0))
        add_wall_seg(STAIR_R_IN * math.cos(a0), STAIR_R_IN * math.sin(a0),
                     STAIR_R_IN * math.cos(a1), STAIR_R_IN * math.sin(a1), Z_L4, Z_L4 + 2.50)
    for k in range(9):
        a0 = math.radians(115.0 + k * (215.0 / 9.0))
        a1 = math.radians(115.0 + (k + 1) * (215.0 / 9.0))
        add_wall_seg(STAIR_R_OUT * math.cos(a0), STAIR_R_OUT * math.sin(a0),
                     STAIR_R_OUT * math.cos(a1), STAIR_R_OUT * math.sin(a1), Z_L4, Z_L4 + 2.50)
    an = math.radians(115.0)
    add_wall_seg(STAIR_R_IN * math.cos(an), STAIR_R_IN * math.sin(an),
                 STAIR_R_OUT * math.cos(an), STAIR_R_OUT * math.sin(an), Z_L4, Z_L4 + 2.50)
    add_wall_seg(2.28, CAB_DOOR_Y1, CAB_DOOR_X, CAB_DOOR_Y1, Z_L4, Z_L4 + 2.50)
    add_wall_seg(STAIR_R_IN, 0.0, 2.28, CAB_DOOR_Y1, Z_L4, Z_L4 + 2.50)
    add_wall_seg(CAB_DOOR_X, -2.28, CAB_DOOR_X, CAB_DOOR_Y0, Z_L4, Z_L4 + 2.50)
    add_wall_seg(3.33, -1.92, CAB_DOOR_X, -2.28, Z_L4, Z_L4 + 2.50)

    # 2f. Major Built-in CAD Interior Obstacles (Level 1 Security Desk, Level 2 Server Racks, Level 3 Briefing Table)
    add_wall_box(0.88, -2.30, 2.38, -0.82, Z_L1, Z_L1 + 1.40)        # L1 Security Check-in Console
    add_wall_box(3.14, -1.56, 3.96,  1.06, Z_L2, Z_L2 + 2.30)        # L2 East Server Blade Racks
    add_wall_box(-2.05, 0.65, -0.42, 2.02, Z_L2, Z_L2 + 2.30)        # L2 NW Inner Core Server Racks
    add_wall_box(-1.60, -0.86, 0.52,  1.26, Z_L3, Z_L3 + 1.15)       # L3 Curved Briefing Table

    col_path = out_dir / "collision.json"
    col_doc = {
        "schema": 1,
        "id": "lunar_control_tower",
        "walk_triangles": [[[round(v, 4) for v in p] for p in tri] for tri in walk_tris],
        "wall_triangles": [[[round(v, 4) for v in p] for p in tri] for tri in wall_tris],
    }
    col_path.write_text(json.dumps(col_doc) + "\n", encoding="utf8")
    print(f"COLLISION: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # =========================================================================
    # 3. MULTI-LEVEL `walk_spec.json` (OMITS "instances"!)
    #    Tests:
    #      Route 1: Outside (-Y East EVA Ramp Z=0 -> 0.76) -> through BOTH EVA SAS doors ->
    #               Level 1 Lobby -> Stair Flight 1 -> Level 2 Telemetry -> Stair Flight 2 ->
    #               Level 3 Briefing -> Stair Flight 3 -> through `cab_access_door` ->
    #               360-deg Flight-Control Cab Promenade & Central Holo-Table!
    #      Route 2: Pressurized `-X` Lunar Tube Collar -> through `tower_collar_door` ->
    #               Level 1 Lobby -> through BOTH EVA SAS doors -> West EVA Ramp (`Z=0`)!
    # =========================================================================
    def densify(pts, max_seg=1.6):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            d = math.dist(a, b)
            n = max(1, int(math.ceil(d / max_seg)))
            for k in range(1, n + 1):
                t = k / n
                out.append([round(a[i] + (b[i] - a[i]) * t, 4) for i in range(3)])
        return out

    def stair_arc(z0, z1, r=3.12, step_deg=15.0):
        n = int(round((STAIR_THETA1_DEG - STAIR_THETA0_DEG) / step_deg))
        pts = []
        for k in range(n + 1):
            t = k / n
            a = math.radians(STAIR_THETA0_DEG + t * (STAIR_THETA1_DEG - STAIR_THETA0_DEG))
            pts.append([round(r * math.cos(a), 4), round(r * math.sin(a), 4), round(z0 + t * (z1 - z0), 4)])
        return pts

    y_ramp_mid = -7.38  # Wide clear center between south parapet (-7.96) and SAS front wall (-6.86) -> >= 0.52 m clear!
    route_full_climb = [
        # Start outside East EVA ramp toe (Z = 0.018 m -> smoothly climb 11.69% ramp to Z = 0.760!)
        [7.85, y_ramp_mid, 0.018],
        [4.75, y_ramp_mid, 0.380],
        [1.50, y_ramp_mid, Z_L1],
        [0.00, y_ramp_mid, Z_L1],  # Illuminated threshold plaza outside outer vault hatch
        [0.00, -5.60, Z_L1],       # Through opened `tower_airlock_outer` into grated EVA SAS chamber!
        [0.00, -3.20, Z_L1],       # Through opened `tower_airlock_inner` into Level 1 Ops Lobby!
        [0.00,  0.00, Z_L1],       # Level 1 Lobby Center
        [2.45,  0.20, Z_L1],       # Approach East landing cleanly OUTSIDE inner guardrail R=2.35!
        [2.98,  0.80, Z_L1],       # Curve smoothly to Stair Flight 1 foot (`theta = 30 deg`, R=3.12)
    ]
    # Climb Flight 1 (`L1 -> L2`)
    route_full_climb.extend(stair_arc(Z_L1, Z_L2))
    # Level 2 Telemetry & Server Operations Deck tour + approach Flight 2 cleanly OUTSIDE R=2.35!
    route_full_climb.extend([
        [1.85, -2.05, Z_L2],
        [2.35, -0.40, Z_L2],       # Inspect glowing East server blade racks!
        [2.52,  0.55, Z_L2],       # Curve smoothly to Stair Flight 2 foot (`theta = 30 deg`)
    ])
    # Climb Flight 2 (`L2 -> L3`)
    route_full_climb.extend(stair_arc(Z_L2, Z_L3))
    # Level 3 Mission Planning & Crew Briefing Deck tour + approach Flight 3 cleanly OUTSIDE R=2.35!
    route_full_climb.extend([
        [1.65, -2.05, Z_L3],
        [2.35, -0.25, Z_L3],       # Walk past Curved Briefing Table & Tactical Screens!
        [2.85,  0.75, Z_L3],       # Curve smoothly to Stair Flight 3 foot (`theta = 30 deg`)
    ])
    # Climb Flight 3 (`L3 -> L4`)
    route_full_climb.extend(stair_arc(Z_L3, Z_L4))
    # Level 4 Stairwell Vestibule -> through `cab_access_door` -> 360-deg Flight-Control Cab & Holo-Table!
    route_full_climb.extend([
        [2.45, -2.05, Z_L4],       # Vestibule curve
        [3.12, -0.95, Z_L4],       # Inside vestibule
        [3.12,  0.00, Z_L4],       # Facing `cab_access_door` at X = 3.85, Y = 0.00
        [4.50,  0.00, Z_L4],       # Step OUT through `cab_access_door` onto East Flight-Control Cab Promenade!
        [4.32,  1.15, Z_L4],       # NE panoramic ATC console vista (>= 0.48 m clear of stairwell corner!)
        [2.30,  3.15, Z_L4],       # Cut inward across open NE command floor toward Holo-Table!
        [0.00,  2.05, Z_L4],       # North side of Central Orbital Trajectory Holo-Table!
        [-1.85, 0.50, Z_L4],       # West side of Central Holo-Table!
        [0.00,  2.05, Z_L4],       # Return to NE command floor
        [1.10,  3.85, Z_L4],       # Outer 360-deg promenade North-East
    ])
    # Smooth 15-deg arc along the 360-deg panoramic ATC promenade (`R = 4.44 m`, >= 0.56 m clear both sides!)
    for deg_cab in range(90, 271, 15):
        ac = math.radians(deg_cab)
        route_full_climb.append([round(4.44 * math.cos(ac), 4), round(4.44 * math.sin(ac), 4), Z_L4])

    route_collar_to_west_eva = [
        [-6.85, 0.00, Z_L1],       # Exact `-X` pressurized lunar_tube collar docking face!
        [-4.80, 0.00, Z_L1],       # Through opened `tower_collar_door` (`X = -5.85`)
        [-1.60, 0.00, Z_L1],       # Level 1 Lobby West
        [ 0.00, 0.00, Z_L1],       # Level 1 Lobby Hub
        [ 0.00,-3.20, Z_L1],       # Facing `tower_airlock_inner`
        [ 0.00,-5.60, Z_L1],       # Inside pressurized EVA SAS chamber
        [ 0.00,-7.35, Z_L1],       # Out through `tower_airlock_outer` onto threshold plaza
        [-1.50, y_ramp_mid, Z_L1], # Top of West EVA ramp
        [-4.75, y_ramp_mid, 0.380],# Mid West EVA ramp
        [-7.85, y_ramp_mid, 0.018],# Ground level outside West EVA ramp toe!
    ]

    walk_spec = {
        "id": "lunar_control_tower",
        "routes": [
            {"name": "eva_sas_climb_all_4_levels_to_360_cab", "prepend_access": False, "points": densify(route_full_climb, 1.5)},
            {"name": "pressurized_collar_to_eva_sas_west_ramp", "prepend_access": False, "points": densify(route_collar_to_west_eva, 1.5)},
        ],
        "door_checks": [
            {"name": "tower_airlock_outer", "from": [ 0.00, -7.65, Z_L1], "to": [ 0.00, -5.85, Z_L1]},
            {"name": "tower_airlock_inner", "from": [ 0.00, -5.45, Z_L1], "to": [ 0.00, -3.15, Z_L1]},
            {"name": "tower_collar_door",   "from": [-6.75,  0.00, Z_L1], "to": [-4.65,  0.00, Z_L1]},
            {"name": "cab_access_door",     "from": [ 3.05,  0.00, Z_L4], "to": [ 4.70,  0.00, Z_L4]},
        ],
        "barriers": [
            {"name": "l1_east_core_hull",       "from": [ 2.60,  0.00, Z_L1], "to": [ 5.40,  0.00, Z_L1]},
            {"name": "l1_north_core_hull",      "from": [ 0.00,  2.60, Z_L1], "to": [ 0.00,  5.40, Z_L1]},
            {"name": "l1_sas_west_wall",        "from": [-0.80, -5.60, Z_L1], "to": [-2.80, -5.60, Z_L1]},
            {"name": "l1_security_desk",        "from": [ 0.40, -1.55, Z_L1], "to": [ 2.80, -1.55, Z_L1]},
            {"name": "l2_server_racks",         "from": [ 2.40, -0.25, Z_L2], "to": [ 4.40, -0.25, Z_L2]},
            {"name": "l3_briefing_table",       "from": [ 1.20,  0.20, Z_L3], "to": [-2.20,  0.20, Z_L3]},
            {"name": "l4_holo_table",           "from": [ 0.00,  2.00, Z_L4], "to": [ 0.00, -2.00, Z_L4]},
            {"name": "l4_cab_south_console",    "from": [ 0.00, -4.40, Z_L4], "to": [ 0.00, -6.50, Z_L4]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 8: Zero-Overlap 1024x1024 UV1 Packing & 128-spp Cycles OPTIX GI Bake
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size=1024):
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get("UVMap"):
            hst.box_project_uv(o, scale=0.40, layer_name="UVMap")
        lm_uv = o.data.uv_layers.get("UVLightmap") or o.data.uv_layers.new(name="UVLightmap")
        lm_uv.active = True
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get("city_material", "")) if mat0 else ""
        if cm not in ("arch_glass", "arch_water"):
            bake_objs.append(o)

    from furnished_contacts import receivers
    for angle_deg in (38.0, 30.0, 22.0):
        bpy.ops.object.select_all(action="DESELECT")
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
        bpy.context.view_layer.objects.active = bake_objs[0]
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.context.scene.tool_settings.use_uv_select_sync = True
        bpy.ops.uv.smart_project(
            angle_limit=math.radians(angle_deg),
            margin_method="FRACTION",
            island_margin=0.0016,
            area_weight=0.5,
            correct_aspect=True,
            scale_to_bounds=False,
        )
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")

        for shape, margin in [
            ("CONCAVE", 0.0026), ("CONCAVE", 0.0034),
            ("CONVEX", 0.0034), ("AABB", 0.0042), ("AABB", 0.0054),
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

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-control-tower-bake"):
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

        # Ground plane for exterior regolith bounce realism
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=140.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.18, 0.19, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.94
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for o in all_objs:
            mat0 = o.data.materials[0] if o.data.materials else None
            if mat0 and str(mat0.get("city_material", "")) == "arch_glass":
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
            luma = np.clip(0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2], 0.0, 10.0)
            return luma, arr[:, :, 3] > 0.5

        def denoise_and_dilate(channel, mask, sigma_r=0.20, smooth_iters=3, dilate_iters=32, fallback=0.5):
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

        print("BAKE 1/3: Cycles 1.8 m Architectural AO with distance falloff (R channel)...", flush=True)
        saved_surface_links = []
        ao_nodes = []
        seen_m = set()
        for o in bake_objs:
            for slot in o.material_slots:
                m = slot.material
                if not m or m in seen_m or not m.node_tree:
                    continue
                seen_m.add(m)
                nt = m.node_tree
                out_n = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if not out_n:
                    continue
                prev_sock = out_n.inputs["Surface"].links[0].from_socket if out_n.inputs["Surface"].links else None
                saved_surface_links.append((nt, out_n, prev_sock))
                # 1.8 m architectural AO with smooth linear distance falloff: mean of AO(0.6), AO(1.2), AO(1.8)
                # (a nearby wall darkens strongly; geometry near the 1.8 m range fades out instead of a hard cut).
                made = []
                for dist in (0.6, 1.2, 1.8):
                    ao_k = nt.nodes.new("ShaderNodeAmbientOcclusion")
                    ao_k.samples = 16
                    ao_k.inputs["Distance"].default_value = dist
                    made.append(ao_k)
                add1 = nt.nodes.new("ShaderNodeMath")
                add1.operation = "ADD"
                nt.links.new(made[0].outputs["AO"], add1.inputs[0])
                nt.links.new(made[1].outputs["AO"], add1.inputs[1])
                add2 = nt.nodes.new("ShaderNodeMath")
                add2.operation = "MULTIPLY_ADD"
                nt.links.new(add1.outputs[0], add2.inputs[0])
                add2.inputs[1].default_value = 1.0 / 3.0
                div3 = nt.nodes.new("ShaderNodeMath")
                div3.operation = "MULTIPLY"
                nt.links.new(made[2].outputs["AO"], div3.inputs[0])
                div3.inputs[1].default_value = 1.0 / 3.0
                nt.links.new(div3.outputs[0], add2.inputs[2])
                em_n = nt.nodes.new("ShaderNodeEmission")
                nt.links.new(add2.outputs[0], em_n.inputs["Color"])
                nt.links.new(em_n.outputs["Emission"], out_n.inputs["Surface"])
                ao_nodes.append((nt, made + [add1, add2, div3], em_n))

        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="EMIT")
        ao_raw, bake_mask = read_bake(img_ao)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        for nt, out_n, prev_sock in saved_surface_links:
            if prev_sock is not None:
                nt.links.new(prev_sock, out_n.inputs["Surface"])
        for nt, ao_list, em_n in ao_nodes:
            for nd in ao_list:
                nt.nodes.remove(nd)
            nt.nodes.remove(em_n)

        # Convert all metallic shaders temporarily to Lambertian (Metallic=0) for Sky & Lamp irradiance bakes!
        saved_metal = []
        saved_emit = []
        for m in bpy.data.materials:
            if m.node_tree:
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf:
                    if bsdf.inputs["Metallic"].default_value > 0.0:
                        saved_metal.append((bsdf, bsdf.inputs["Metallic"].default_value))
                        bsdf.inputs["Metallic"].default_value = 0.0
                    if bsdf.inputs["Emission Strength"].default_value > 0.0:
                        saved_emit.append((bsdf, bsdf.inputs["Emission Strength"].default_value))
                        bsdf.inputs["Emission Strength"].default_value = 0.0

        print("BAKE 2/3: Cycles Exterior Sky GI (G channel)...", flush=True)
        img_sky = setup_bake_image("_BakeSky")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        sky_raw, sky_mask = read_bake(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.45)

        print("BAKE 3/3: Cycles Luminous 4-Level + SAS + Collar + 360-Cab LampGI (B channel)...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 0.60

        # Rich multi-level lighting rig ensuring R_med >= 0.65, B_med >= 0.85 across ALL 4 floors & ceilings!
        bake_lights = []
        light_specs = [
            # EVA SAS Chamber & -X Collar Tunnel
            ("_BL_SAS_Center",   ( 0.00, -5.58,  2.85),  950, 0.65, (0.88, 0.96, 1.00)),
            ("_BL_SAS_Low",      ( 0.00, -5.58,  1.65),  650, 0.55, (1.00, 0.82, 0.54)),
            ("_BL_Collar",       (-5.50,  0.00,  2.85),  950, 0.70, (1.00, 0.78, 0.44)),
            ("_BL_Plaza",        ( 0.00, -7.45,  2.45),  420, 0.65, (1.00, 0.70, 0.30)),
            # Level 1 Ground Operations Lobby (`Z = 0.76..5.92 m`)
            ("_BL_L1_Center",    ( 0.00,  0.00,  4.80), 2200, 1.45, (1.00, 0.84, 0.56)),
            ("_BL_L1_Mid",       ( 0.00,  0.00,  2.60), 1700, 1.30, (1.00, 0.84, 0.58)),
            ("_BL_L1_East",      ( 2.40,  0.50,  3.20), 1100, 1.00, (1.00, 0.86, 0.62)),
            ("_BL_L1_Stair",     (-2.90,  1.40,  4.40),  900, 0.95, (1.00, 0.78, 0.44)),
            # Level 2 Telemetry & Server Operations Deck (`Z = 6.20..11.72 m`)
            ("_BL_L2_Center",    ( 0.00,  0.00, 10.60), 2200, 1.45, (0.86, 0.95, 1.00)),
            ("_BL_L2_Mid",       ( 0.00,  0.00,  8.10), 1750, 1.30, (0.94, 0.96, 1.00)),
            ("_BL_L2_East",      ( 2.20, -0.20,  8.60), 1150, 1.00, (0.84, 0.96, 1.00)),
            ("_BL_L2_Stair",     (-2.90,  1.40, 10.20),  900, 0.95, (1.00, 0.78, 0.44)),
            # Level 3 Mission Planning & Crew Briefing Deck (`Z = 12.00..17.72 m`)
            ("_BL_L3_Center",    ( 0.00,  0.00, 16.60), 2300, 1.45, (1.00, 0.88, 0.64)),
            ("_BL_L3_Mid",       ( 0.00,  0.00, 14.00), 1800, 1.30, (1.00, 0.90, 0.68)),
            ("_BL_L3_East",      ( 2.20,  0.00, 14.40), 1200, 1.00, (1.00, 0.88, 0.66)),
            ("_BL_L3_Stair",     (-2.90,  1.40, 16.00),  950, 0.95, (1.00, 0.78, 0.44)),
            # Level 4 360-deg Cantilevered Armored Flight-Control Cab (`Z = 18.00..22.80 m`)
            ("_BL_L4_Halo_Top",  ( 0.00,  0.00, 21.85), 3200, 2.00, (1.00, 0.88, 0.66)),
            ("_BL_L4_Holo",      ( 0.00,  0.00, 19.85), 2100, 1.50, (0.70, 0.96, 1.00)),
            ("_BL_L4_East",      ( 4.30,  0.00, 20.60), 1900, 1.45, (1.00, 0.88, 0.64)),
            ("_BL_L4_North",     ( 0.00,  4.30, 20.60), 1900, 1.45, (1.00, 0.88, 0.64)),
            ("_BL_L4_West",      (-4.30,  0.00, 20.60), 1900, 1.45, (1.00, 0.88, 0.64)),
            ("_BL_L4_South",     ( 0.00, -4.30, 20.60), 1900, 1.45, (1.00, 0.88, 0.64)),
            ("_BL_L4_Vest",      ( 3.00, -1.10, 20.00), 1050, 0.85, (0.88, 0.96, 1.00)),
        ]
        for lname, loc, energy, radius, col in light_specs:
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
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.2, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.06)

        for bsdf, val in saved_metal:
            bsdf.inputs["Metallic"].default_value = val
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
        print(
            f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, "
            f"Lamp95={np.percentile(lamp_map, 95):.2f})",
            flush=True,
        )
        return lm_path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_tower_materials(a.scans)

    shell, core_windows = build_monolithic_core_shell(mats)
    plinth_objs = build_plinth_buttresses_and_ramps(mats)
    cab_objs = build_cab_and_rooftop_crown(mats)
    win_objs = build_core_viewports(core_windows, mats)
    sas_objs, door_records = build_eva_sas_collar_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    int_objs = build_four_level_interiors_and_stairwell(mats)

    all_objs = [shell, *plinth_objs, *cab_objs, *win_objs, *sas_objs, *int_objs]

    total_tris = 0
    for o in all_objs:
        co = np.empty((len(o.data.vertices), 3), dtype="f4")
        o.data.vertices.foreach_get("co", co.ravel())
        if len(co):
            co[:, 0] = np.clip(co[:, 0], -HALF_XY, HALF_XY)
            co[:, 1] = np.clip(co[:, 1], -HALF_XY, HALF_XY)
            co[:, 2] = np.clip(co[:, 2], Z_MIN, Z_MAX)
            o.data.vertices.foreach_set("co", co.ravel())
            o.data.update()
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "lunar_control_tower"
        print(f"  PART {o.name:32s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    print(
        f"LUNAR-CONTROL-TOWER ARCH: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"size=[{dx:.3f}, {dy:.3f}, {dz:.3f}]",
        flush=True,
    )
    if total_tris > MAX_LOD0_TRIS:
        raise ValueError(f"Architecture exceeds <= {MAX_LOD0_TRIS} LOD0 triangle budget ({total_tris})")
    if abs(lo[0] + HALF_XY) > 0.02 or abs(hi[0] - HALF_XY) > 0.02:
        raise ValueError(f"X bounds mismatch: [{lo[0]:.4f}, {hi[0]:.4f}] vs +-{HALF_XY}")
    if abs(lo[1] + HALF_XY) > 0.02 or abs(hi[1] - HALF_XY) > 0.02:
        raise ValueError(f"Y bounds mismatch: [{lo[1]:.4f}, {hi[1]:.4f}] vs +-{HALF_XY}")
    if abs(lo[2]) > 0.005 or abs(hi[2] - Z_MAX) > 0.02:
        raise ValueError(f"Z bounds mismatch: [{lo[2]:.4f}, {hi[2]:.4f}] vs [0.0, {Z_MAX}]")

    col_path = export_walkable_collision_and_spec(a.out)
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
        "id": "lunar_control_tower",
        "kind": "control_tower",
        "floors": 4,
        "aaa_exterior": True,
        "backend": "AAA Direction B 28 m 4-level walkable lunar control tower: octagonal armored core, 4 sweeping buttresses with Gold-MLI, 13.6 m cantilevered 360-deg ATC cab, radome/dish/spire, -Y 2-door EVA SAS & -X pressurized docking collar",
        "neural_mesh": False,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[0.0, -7.35, Z_L1]],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": len(door_records), "handle": len(door_records) * 2},
            "assemblies": {"primary_entry": ["door", "threshold", "handle"]},
        },
        "collars": {
            "west": {
                "x": COLLAR_FACE_X,
                "y": COLLAR_Y,
                "z_center": COLLAR_Z_CENTER,
                "floor_z": Z_L1,
                "walk_width_m": COLLAR_WALK_HW * 2.0,
            },
        },
        "lightmap": str(lm_path) if lm_path else None,
        "lightmap_sha256": sha256_stream(lm_path) if lm_path else None,
        "collision": str(col_path),
        "collision_sha256": sha256_stream(col_path),
        "doors": str(doors_path),
        "doors_sha256": doors_sha,
        "props": None,
        "props_sha256": None,
        "scans_dir": str(a.scans),
        "material_profiles": mat_profiles,
        "master_sha256": sha256_stream(a.out / "master.glb"),
        "blend_sha256": sha256_stream(a.out / "master.blend"),
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_ao": "R = 1.8 m architectural AO with linear distance falloff (mean of Cycles AO at 0.6/1.2/1.8 m), G = sky GI, B = Lambertian LampGI (sqrt-encoded /2.2)",
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: sha256_stream(Path(__file__)),
            "interactive_doors.py": sha256_stream(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": sha256_stream(Path(hst.__file__)),
            "furnished_contacts.py": sha256_stream(HERE / "furnished_contacts.py"),
            "lightmap_seams.py": sha256_stream(HERE / "lightmap_seams.py"),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (a.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print("WROTE", a.out / "master.glb", flush=True)


if __name__ == "__main__":
    main()
