"""AAA Direction B ("steel and armour") 3-Level Vertical Habitat & Science Tower generator
for `lunar_hab_tower` ("Tour d'habitation & laboratoire lunaire", 2 instances on Moon 1).

Architecture Layer (Layer 1 of 3):
  - Footprint & Verticality (`23.000 x 18.000 x 19.500 m`, `lo[2] = 0.000`, `hi[2] = 19.500`):
      * Bounds: X in [-11.500, +11.500], Y in [-9.000, +9.000], Z in [0.000, +19.500].
      * Watertight 1-component double-walled 3-tiered chamfered Direction B titanium armor hull
        (`Lunar_Hab_Tower_Armor_Shell`, 0 non-manifold edges, 0 boundary edges):
          - Tier 1 (`Z = 0.00..5.20 m`): Heavy chamfered dark-titanium base drum anchored by
            sculpted sintered-regolith flank shielding berms & 8 vertical structural buttress fins.
          - Tier 2 (`Z = 5.20..10.20 m`): Cantilevered armored science laboratory module supported
            on diagonal truss brackets with recessed bolted hull seams, crinkled gold-MLI thermal
            insulation panels, under-cantilever amber cove LEDs & deep-set planar viewports.
          - Tier 3 (`Z = 10.20..19.50 m`): Sculptural vaulted 3rd-floor Sky-Lounge & Observatory
            Pavilion wrapped in sweeping curved armored exoskeleton ribs, warm amber horizontal
            light coves, 360-deg planar observation windows & angled planar skylight glazing
            (`max_warp_mm == 0.000 mm`), crowned by thermal spine, comms dishes & aviation beacon.
  - Synchronized `-X` & `+X` Pressurized Docking Collars (`COLLAR = (0.0, 1.04)`):
      * Exact `#193` contract: `Y = 0.000 m`, `Z_center = 2.500 m`, `Z_floor = 0.760 m`, mating
        faces at `X = +-10.460 m` (tube enters `+-10.410 m`), 100% enclosed dark-steel outer
        sleeve (`R_sleeve = 2.15 m`, `R_flange = 2.30 m`, zero interior liner peeking outside),
        inner sealing bore `R = 1.70 m`, flat deck width `2.24 m`, and recessed interactive
        `CITYDOR1` sliding blast doors `collar_west_door` & `collar_east_door`.
  - Mandatory TRUE 2-Door Pressurized EVA Airlock (SAS) on `-Y`:
      * Smooth armored EVA entry ramp (`Y = -9.000 -> -7.450`, `Z = 0.000 -> 0.760 m`) +
        yellow/black chevron hazard portal + amber warning beacon -> `habtower_airlock_outer`
        (`CITYDOR1` hinged spoked armored vault hatch) -> enclosed `2.40 m` deep pressurized
        EVA SAS vestibule (grated dust-trap floor, twin recessed EVA suit lockers, O2 pressure
        equalization manifold, glowing cyan/amber pressure cycle display, overhead stainless
        air-shower ring) -> `habtower_airlock_inner` (`CITYDOR1` glazed sliding pressure door).
  - 3 Walkable Pressurized Interior Storeys Connected by Wide Illuminated Steel/Oak Staircase
    (`width = 1.50 m >= 1.40 m`, `max_step = 0.160 m <= 0.165 m`, `headroom >= 4.10 m >= 2.35 m`):
      * Level 1 (`Z = 0.760 m`): Double-Height Pressurized Street Atrium — direct sightline
        between `-X` and `+X` collars, 2-tier built-in botanical living wall troughs (`farm_soil`
        + grow lights, populated with REAL 2K-textured CC0 plants in `assemble_lunar_hab_tower.py`),
        EVA gear storage lockers & mission telemetry screens.
      * Level 2 (`Z = 5.400 m`): Lunar Geology & Astrobiology Science Lab — armored lab
        workbenches, 2 sealed planar-glass regolith core analysis gloveboxes, cyan spectrometer
        telemetry screens, specimen racks & crisp recessed LED ceiling strips.
      * Level 3 (`Z = 10.200 m`): Panoramic Crew Sky-Lounge & Observatory Deck — honey-oak
        lounge deck, suspended warm-amber architectural ceiling halo, north observatory telescope
        console, perimeter botanical planters & 360-deg planar windows/skylights.
  - DX12 Normals & Luminous Moon 1 GI:
      * 100% explicit downward ceiling normals (`nz < 0`), 100% upward floor normals (`nz > 0`),
        100% inward wall normals, low metallic on interior walls/ceilings (`0.04..0.08`), 0 UV1
        overlaps (`1024x1024`), 128-spp Cycles OPTIX short-range `1.8 m` AO + warm LampGI bake
        serialized via `G:/ExoluneAssets/gpu_shared.lock`.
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
if Path(r"E:/ExoluneTools/city-python").is_dir():
    sys.path.append(r"E:/ExoluneTools/city-python")

import hero_shell_tripo as hst
import interactive_doors
import shell_joinery as sj

# ---------------------------------------------------------------------------
# Paths, Shared GPU Lock & Exact Lunar Hab Tower Constants
# ---------------------------------------------------------------------------
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/gpu_shared.lock")
TMP_DEFAULT = Path(r"G:/ExoluneAssets/lune-aaa-2026-12-19/tmp")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact target bounds (23.000 x 18.000 x 19.500 m)
TARGET_HALF_X = 11.500
TARGET_HALF_Y = 9.000
PLATFORM_Z = 0.000
TARGET_Z_MAX = 19.500

# 3 Walkable Storeys (Walker::Eye = 1.68 m)
FLOOR_L1_Z = 0.760           # Matches lunar_tube Z = 0.760 m flush!
FLOOR_L2_Z = 5.400           # Level 2 Science Lab (+4.64 m)
FLOOR_L3_Z = 10.200          # Level 3 Panoramic Sky-Lounge (+4.80 m)
CEIL_L1_Z = 5.060            # Level 1 ceiling soffit (4.30 m clear atrium!)
CEIL_L2_Z = 9.860            # Level 2 ceiling soffit (4.46 m clear lab!)
CEIL_L3_EAVE_Z = 14.200      # Level 3 eave ceiling (4.00..5.50 m vaulted!)
CEIL_L3_RIDGE_Z = 15.650     # Level 3 vaulted ceiling ridge

DOOR_HEIGHT_M = 2.300        # Strict [2.15, 2.40] m
COLLAR_DOOR_H = 2.340        # Strict [2.15, 2.40] m
DOOR_HANDLE_H = 1.050

# Synchronized -X / +X Pressurized Docking Collar Contract (COLLAR = (0.0, 1.04), #193)
COLLAR_Y = 0.000
COLLAR_INSET = 1.040
COLLAR_FACE_X = TARGET_HALF_X - COLLAR_INSET  # 10.460 m exact!
COLLAR_TUBE_STOP_X = COLLAR_FACE_X - 0.050    # 10.410 m exact tube enter!
COLLAR_Z_CENTER = 2.500
COLLAR_R_FLANGE = 2.300
COLLAR_R_SLEEVE = 2.150
COLLAR_R_POCKET = 2.020
COLLAR_R_BORE = 1.700
COLLAR_PASS_W = 2.240
COLLAR_PASS_H = 2.340
COLLAR_DOOR_X = 9.550                         # 0.86 m clear inside tube stop!

# Mandatory TRUE 2-Door Pressurized EVA Airlock (SAS) on -Y
SAS_X = 0.000
SAS_RAMP_FOOT_Y = -9.000                      # Exact Y_MIN = -9.000 m, Z = 0.000 m
SAS_PORCH_Y = -7.450                          # Smooth 1.55 m EVA ramp (-9.000 -> -7.450)
SAS_OUTER_Y = -7.100                          # Outer spoked vault hatch (`habtower_airlock_outer`)
SAS_INNER_Y = -4.700                          # Inner glazed sliding door (`habtower_airlock_inner`, 2.40 m deep!)
SAS_OUTER_W = 1.900
SAS_INNER_W = 2.000
SAS_CHAMBER_HALF_W = 1.900                    # 3.80 m wide enclosed SAS vestibule!
SAS_CEIL_Z = 3.220                            # 2.46 m clear headroom inside SAS!

# Tier Planform Parameters: (hx, y_south, y_north, chamfer)
T1_HX, T1_YS, T1_YN, T1_CH = 9.200, -5.150, 6.350, 1.450
T2_HX, T2_YS, T2_YN, T2_CH = 10.100, -6.450, 6.850, 1.550
T3_HX, T3_YS, T3_YN, T3_CH = 8.950, -5.750, 6.250, 1.150
HULL_T1_WALL = 0.450
HULL_T2_WALL = 0.420
HULL_T3_WALL = 0.380

# Wide Illuminated Switchback Stairwell (North-East Bay, clear of ALL collars, SAS & living wall!)
STAIR_X0 = 1.850             # Foot of Flights A / Top of Flights B
STAIR_X1 = 5.900             # Top of Flights A / Foot of Flights B (4.05 m run)
STAIR_LAND_X1 = 7.550        # East U-turn landing outer edge (1.65 m deep landing!)
STAIR_Y_A0 = 2.150           # Flight A (ascending +X): Y in [2.15, 3.65], width 1.50 m
STAIR_Y_A1 = 3.650
STAIR_Y_B0 = 3.850           # Flight B (ascending -X): Y in [3.85, 5.35], width 1.50 m
STAIR_Y_B1 = 5.350
STAIR_MID1_Z = 3.080         # Mid-landing 1.5 (15 steps x 0.1547 m)
STAIR_MID2_Z = 7.800         # Mid-landing 2.5 (15 steps x 0.1600 m)

# Shared Interior Feature Coordinates (imported by assemble_lunar_hab_tower.py & check_lunar_hab_tower.py)
LIVING_WALL_X0 = -5.800
LIVING_WALL_X1 = 0.800
LIVING_TRAY1_Y = 5.180
LIVING_TRAY1_Z = 1.480       # Lower botanical soil bed Z
LIVING_TRAY2_Y = 5.560
LIVING_TRAY2_Z = 2.740       # Upper botanical soil bed Z
L3_PLANTER_Z = 10.820        # Level 3 perimeter botanical planter soil Z


# ---------------------------------------------------------------------------
# Blocking GPU Lock (`G:\ExoluneAssets\gpu_shared.lock`) & SHA Utility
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
def gpu_lock(lock_path: Path = None, owner: str = "lunar-hab-tower", poll_s: float = 3.0):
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
# Clean CAD Geometry Helpers
# ---------------------------------------------------------------------------
def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_cylinder_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, r0: float, r1: float = None, segs: int = 16, cap: bool = True):
    if r1 is None:
        r1 = r0
    d = p1 - p0
    ln = d.length
    if ln < 1e-5:
        return
    u = d / ln
    up = Vector((0.0, 0.0, 1.0)) if abs(u.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    v = u.cross(up).normalized()
    w = u.cross(v).normalized()
    ring0, ring1 = [], []
    for k in range(segs):
        a = math.tau * k / segs
        dir_r = v * math.cos(a) + w * math.sin(a)
        ring0.append(bm.verts.new(p0 + dir_r * r0))
        ring1.append(bm.verts.new(p1 + dir_r * r1))
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))
    if cap:
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)


def add_ring_tube(bm: bmesh.types.BMesh, center: Vector, axis: Vector, r_in: float, r_out: float, length: float, segs: int = 32):
    ax = axis.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = ax.cross(up).normalized()
    v = ax.cross(u).normalized()
    half = 0.5 * length
    pa, pb = center - ax * half, center + ax * half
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


def add_beam(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, width: float, height: float, up=Z_AXIS):
    va, vb = Vector(p0), Vector(p1)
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


def add_oriented_quad(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, p2: Vector, p3: Vector, target_n: Vector):
    """Create a quad guaranteed to face in the direction of `target_n` (DX12 single-sided safe!)."""
    pts = [Vector(p0), Vector(p1), Vector(p2), Vector(p3)]
    n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
    if n.dot(target_n) < 0.0:
        pts = list(reversed(pts))
    vs = [bm.verts.new(p) for p in pts]
    return bm.faces.new(vs)


def add_uv_quad(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, p2: Vector, p3: Vector, target_n: Vector = None):
    layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    pts = [Vector(p0), Vector(p1), Vector(p2), Vector(p3)]
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    if target_n is not None:
        n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
        if n.dot(target_n) < 0.0:
            pts = [pts[1], pts[0], pts[3], pts[2]]
            uvs = [(1.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
    vs = [bm.verts.new(p) for p in pts]
    f = bm.faces.new(vs)
    for loop, uv in zip(f.loops, uvs):
        loop[layer].uv = uv
    return f


def add_prism_xy(bm: bmesh.types.BMesh, poly_xy, z0: float, z1: float):
    """Watertight extruded prism from a CCW 2D polygon `poly_xy` spanning `z0..z1`."""
    n = len(poly_xy)
    area = sum(poly_xy[i][0] * poly_xy[(i + 1) % n][1] - poly_xy[(i + 1) % n][0] * poly_xy[i][1] for i in range(n))
    pts = list(poly_xy) if area > 0 else list(reversed(poly_xy))
    vb = [bm.verts.new(Vector((x, y, z0))) for x, y in pts]
    vt = [bm.verts.new(Vector((x, y, z1))) for x, y in pts]
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vb[i], vb[j], vt[j], vt[i]))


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
                vs = [v.co for v in f.verts]
                for k in range(1, len(vs) - 1):
                    vol += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0
            if vol < 0.0:
                bmesh.ops.reverse_faces(bm, faces=comp)
                flipped += 1
    bm.normal_update()
    return flipped


# ---------------------------------------------------------------------------
# Telemetry Display Textures (Spectrometer Lab + EVA SAS Status Screen)
# ---------------------------------------------------------------------------
def make_telemetry_image(name: str, mode: str = "lab", w: int = 1024, h: int = 512):
    existing = bpy.data.images.get(name)
    if existing is not None:
        return existing
    img = bpy.data.images.new(name, width=w, height=h, alpha=True)
    arr = np.zeros((h, w, 4), dtype=np.float32)
    arr[:, :, :3] = (0.010, 0.026, 0.042)
    arr[:, :, 3] = 1.0

    # Outer bezel
    bezel = (0.96, 0.62, 0.14) if mode == "sas" else (0.20, 0.82, 0.96)
    arr[:10, :, :3] = bezel
    arr[-10:, :, :3] = bezel
    arr[:, :10, :3] = bezel
    arr[:, -10:, :3] = bezel

    # Top header banner
    arr[432:492, 18:w - 18, :3] = (0.08, 0.22, 0.34)
    arr[452:472, 38:320, :3] = (1.00, 0.76, 0.28)
    arr[452:472, 355:680, :3] = (0.34, 0.90, 0.98)
    arr[452:472, 720:975, :3] = (0.24, 0.96, 0.66)

    yy, xx = np.mgrid[0:h, 0:w]
    if mode == "sas":
        # EVA Airlock Pressure Equalization Panel: dual kPa gauge + interlock green/amber status
        arr[42:410, 28:500, :3] = (0.016, 0.056, 0.082)
        arr[42:410, 524:996, :3] = (0.016, 0.056, 0.082)
        # Pressure gauge ring left (101.3 kPa NOMINAL)
        rr = np.hypot(xx - 264, yy - 226)
        arr[(rr > 112) & (rr < 126), :3] = (0.22, 0.92, 0.98)
        arr[(rr > 84) & (rr < 94), :3] = (0.24, 0.96, 0.64)
        arr[rr < 24, :3] = (1.00, 0.72, 0.18)
        # Right interlock bars (OUTER SEALED / CHAMBER 101.3 kPa / O2 21% / INNER READY)
        for idx, col in enumerate([
            (1.00, 0.68, 0.16),
            (0.24, 0.96, 0.68),
            (0.32, 0.88, 0.98),
            (0.24, 0.96, 0.68),
        ]):
            y0 = 64 + idx * 82
            arr[y0:y0 + 54, 552:968, :3] = (0.025, 0.075, 0.115)
            arr[y0 + 12:y0 + 42, 568:820, :3] = col
            arr[y0 + 12:y0 + 42, 845:952, :3] = col
    else:
        # Lunar Geology Spectrometer & Regolith Core Stratigraphy Display
        arr[36:412, 24:620, :3] = (0.014, 0.044, 0.074)
        # Grid lines
        for gx in range(44, 610, 56):
            arr[44:404, gx:gx + 2, :3] = (0.06, 0.18, 0.28)
        for gy in range(56, 404, 48):
            arr[gy:gy + 2, 32:612, :3] = (0.06, 0.18, 0.28)
        # Spectral emission curve (He-3, TiO2, Ilmenite, Silicate peaks)
        xs = np.arange(36, 608)
        t = (xs - 36.0) / 572.0
        sig = (
            0.16
            + 0.68 * np.exp(-((t - 0.24) / 0.045) ** 2)
            + 0.52 * np.exp(-((t - 0.52) / 0.060) ** 2)
            + 0.76 * np.exp(-((t - 0.78) / 0.038) ** 2)
            + 0.14 * np.sin(t * 28.0) ** 2
        )
        for xi, sv in zip(xs, sig):
            y_val = int(52 + min(0.95, sv) * 335)
            arr[max(44, y_val - 4):min(404, y_val + 4), xi, :3] = (0.28, 0.94, 0.98)
            arr[44:y_val, xi, :3] = np.maximum(arr[44:y_val, xi, :3], (0.04, 0.22, 0.30))
        # Right core sample column & mineral assays
        arr[36:412, 646:w - 24, :3] = (0.016, 0.050, 0.080)
        for idx, (col, frac) in enumerate([
            ((1.00, 0.72, 0.22), 0.84),
            ((0.32, 0.90, 0.98), 0.66),
            ((0.26, 0.96, 0.64), 0.92),
            ((0.96, 0.56, 0.20), 0.48),
            ((0.40, 0.86, 0.96), 0.74),
        ]):
            y0 = 56 + idx * 68
            arr[y0:y0 + 44, 668:976, :3] = (0.025, 0.072, 0.108)
            arr[y0 + 10:y0 + 34, 682:int(682 + 278 * frac), :3] = col

    img.pixels.foreach_set(arr.ravel())
    img.pack()
    return img


# ---------------------------------------------------------------------------
# Materials (2K Poly Haven Scans in G:\ExoluneAssets\arch-scans + Native Roles)
# ---------------------------------------------------------------------------
def build_lunar_materials(scans: Path):
    mats = hst.build_materials(scans)
    # 1. Primary exterior Direction B dark brushed titanium-steel hull (SOLE user of role=0 ceramic!)
    mats["armor_shell"] = hst.make_pbr_material(
        "lunar_titanium_armor", "ceramic", tint=(0.48, 0.51, 0.55), rough=0.36, metal=0.52,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.26, tex_mix=0.58,
    )
    # 2. Heavy gunmetal-steel structural ribs, buttresses, collar sleeves & window shrouds (bronze)
    mats["armor_rib"] = hst.make_pbr_material(
        "lunar_armor_rib", "bronze", tint=(0.25, 0.27, 0.31), rough=0.34, metal=0.58,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.22, tex_mix=0.52,
    )
    # 3. Crinkled Gold-MLI aerospace thermal insulation foil panels (bronze, high specular gold!)
    mats["gold_mli"] = hst.make_pbr_material(
        "lunar_gold_mli", "bronze", tint=(0.88, 0.64, 0.16), rough=0.24, metal=0.90,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.45, tex_mix=0.42,
    )
    # 4. Brushed aerospace stainless steel trim, airlock wheel, handrails, lab tops, pipes (satin_metal)
    mats["satin_steel"] = hst.make_pbr_material(
        "lunar_satin_steel", "satin_metal", tint=(0.74, 0.77, 0.80), rough=0.24, metal=0.78,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.36,
    )
    # 5. Sintered lunar regolith radiation-shielding flank berms (soil -> pure matte basalt regolith!)
    mats["regolith"] = hst.make_pbr_material(
        "lunar_regolith_shield", "soil", tint=(0.32, 0.33, 0.35), rough=0.94, metal=0.0,
        scan_dir=scans, scan_prefix="stone_tile_wall", normal_strength=0.68, tex_mix=0.82,
    )
    # 6. Dark moist hydroponic botanical substrate for living wall & Level 3 planters (soil)
    mats["hydro_soil"] = hst.make_pbr_material(
        "lunar_hydro_soil", "soil", tint=(0.18, 0.13, 0.09), rough=0.92, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.55, tex_mix=0.84,
    )
    # 7. Industrial yellow-amber hazard chevron paint (teal slot with hazard tint)
    mats["hazard_yellow"] = hst.make_pbr_material(
        "lunar_hazard_yellow", "teal", tint=(0.92, 0.62, 0.05), rough=0.40, metal=0.12,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.24,
    )
    # 8. Matte carbon-black chevron stripes, pressure gaskets & dust sump (rubber)
    mats["hazard_black"] = hst.make_pbr_material(
        "lunar_hazard_black", "rubber", tint=(0.055, 0.060, 0.068), rough=0.70, metal=0.06,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.16, tex_mix=0.24,
    )
    # 9. Luminous warm champagne-ivory interior composite wall & ceiling liner (metal = 0.04 for Moon 1 DX12!)
    mats["interior_wall"] = hst.make_pbr_material(
        "lunar_cabin_liner", "teal", tint=(0.88, 0.85, 0.80), rough=0.48, metal=0.04,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.22,
    )
    # 10. Crisp aerospace light-slate interior deck flooring for L1 Atrium & L2 Science Lab (metal = 0.06!)
    mats["deck_floor"] = hst.make_pbr_material(
        "lunar_atrium_deck", "stone", tint=(0.46, 0.48, 0.51), rough=0.42, metal=0.06,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.20, tex_mix=0.44,
    )
    # 11. Light terrazzo/composite central street & lab walkway inlay (metal = 0.04!)
    mats["walkway_inlay"] = hst.make_pbr_material(
        "lunar_walkway_inlay", "stone", tint=(0.68, 0.67, 0.64), rough=0.40, metal=0.04,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.16, tex_mix=0.36,
    )
    # 12. Warm honey-oak lounge flooring, stair treads, acoustic slats & planter trim (timber, metal = 0.0!)
    mats["oak"] = hst.make_pbr_material(
        "lunar_honey_oak", "timber", tint=(0.78, 0.58, 0.36), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="plank_flooring_04", normal_strength=0.28, tex_mix=0.72,
    )
    # 13. Warm fine-grain oak veneer for cabinets, stair stringer accents & lab desks (timber)
    mats["oak_trim"] = hst.make_pbr_material(
        "lunar_oak_trim", "timber", tint=(0.74, 0.53, 0.32), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.22, tex_mix=0.66,
    )
    # 14. Bolted aerospace life-support & EVA locker service panels (service_panel)
    mats["service"] = hst.make_pbr_material(
        "lunar_service_panel", "service_panel", tint=(0.50, 0.54, 0.58), rough=0.38, metal=0.48,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.18, tex_mix=0.36,
    )
    # 15. Warm saturated amber exterior cove LEDs, collar lights & airlock guides (light)
    mats["amber_led"] = hst.make_pbr_material(
        "lunar_amber_led", "light", tint=(1.0, 0.60, 0.14), rough=0.18, metal=0.0,
        emission=(1.0, 0.54, 0.10), emission_strength=6.2,
    )
    # 16. Warm-white recessed interior aerospace LED ceiling strips & Sky-Lounge halo (light)
    mats["interior_led"] = hst.make_pbr_material(
        "lunar_interior_led", "light", tint=(1.0, 0.88, 0.66), rough=0.20, metal=0.0,
        emission=(1.0, 0.84, 0.56), emission_strength=5.4,
    )
    # 17. Crisp botanical full-spectrum & cyan lab inspection LED strips (light)
    mats["cyan_led"] = hst.make_pbr_material(
        "lunar_cyan_led", "light", tint=(0.35, 0.92, 1.0), rough=0.18, metal=0.0,
        emission=(0.24, 0.84, 0.98), emission_strength=5.8,
    )
    # 18. Rooftop red aviation warning beacon (light)
    mats["red_beacon"] = hst.make_pbr_material(
        "lunar_red_beacon", "light", tint=(1.0, 0.16, 0.10), rough=0.18, metal=0.0,
        emission=(1.0, 0.12, 0.08), emission_strength=8.0,
    )
    # 19. Glowing Lab Spectrometer Telemetry Screens (control_screen)
    def make_screen_mat(mname, img_name, mode, tint_rgb, emit_rgb):
        m = hst.make_pbr_material(
            mname, "control_screen", tint=tint_rgb, rough=0.14, metal=0.06,
            emission=emit_rgb, emission_strength=5.6,
        )
        nt = m.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = make_telemetry_image(img_name, mode=mode)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 5.4
        return m

    mats["lab_screen"] = make_screen_mat(
        "lunar_lab_telemetry", "Lunar_HabTower_LabScreen", "lab", (0.08, 0.38, 0.50), (0.24, 0.84, 0.96),
    )
    mats["sas_screen"] = make_screen_mat(
        "lunar_sas_telemetry", "Lunar_HabTower_SasScreen", "sas", (0.14, 0.42, 0.36), (0.26, 0.88, 0.72),
    )
    # 20. Strictly Planar Pressurized Architectural Glazing (arch_glass, max_warp == 0.000 mm!)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.86, 0.93, 0.96), rough=0.04, metal=0.0, alpha=0.22,
    )
    return mats


# ---------------------------------------------------------------------------
# Parametric Chamfered-Octagon 3-Tier Hull Grid (Guaranteed Planar Walls!)
# ---------------------------------------------------------------------------
# Ordered CCW perimeter stations around the chamfered octagon:
#   - South wall (`side == "S"`): fixed world X stations in [-7.20, +7.20] -> exact straight vertical jambs!
#   - SE chamfer (`side == "SE"`): straight 45-deg bevel connecting (hx-ch, ys) -> (hx, ys+ch)
#   - East wall (`side == "E"`): fixed world Y stations in [-3.40, +3.40] -> exact collars & E viewports!
#   - NE chamfer (`side == "NE"`): straight 45-deg bevel connecting (hx, yn-ch) -> (hx-ch, yn)
#   - North wall (`side == "N"`): fixed world X stations in [+7.20, -7.20]
#   - NW chamfer (`side == "NW"`): straight 45-deg bevel connecting (-hx+ch, yn) -> (-hx, yn-ch)
#   - West wall (`side == "W"`): fixed world Y stations in [+3.40, -3.40] -> exact collars & W viewports!
#   - SW chamfer (`side == "SW"`): straight 45-deg bevel connecting (-hx, ys+ch) -> (-hx+ch, ys)

SOUTH_XS = [-7.00, -6.50, -3.60, -2.20, -1.90, 0.00, 1.90, 2.20, 3.60, 6.50, 7.00]
NORTH_XS = [7.00, 6.50, 3.40, 2.20, 0.00, -2.20, -3.40, -6.50, -7.00]
EAST_YS = [-3.30, -2.60, -1.12, 0.00, 1.12, 2.60, 3.30]
WEST_YS = [3.30, 2.60, 1.12, 0.00, -1.12, -2.60, -3.30]


def build_perimeter_stations():
    """Return ordered list of `(side, val, tag)` descriptors around the CCW octagon perimeter."""
    stations = []
    # South wall left -> right
    stations.append(("SC_SW", 0.0))  # exact corner (-hx + ch, ys)
    for x in SOUTH_XS:
        stations.append(("S", x))
    stations.append(("SC_SE", 0.0))  # exact corner (+hx - ch, ys)
    # East wall bottom -> top
    stations.append(("EC_SE", 0.0))  # exact corner (+hx, ys + ch)
    for y in EAST_YS:
        stations.append(("E", y))
    stations.append(("EC_NE", 0.0))  # exact corner (+hx, yn - ch)
    # North wall right -> left
    stations.append(("NC_NE", 0.0))  # exact corner (+hx - ch, yn)
    for x in NORTH_XS:
        stations.append(("N", x))
    stations.append(("NC_NW", 0.0))  # exact corner (-hx + ch, yn)
    # West wall top -> bottom
    stations.append(("WC_NW", 0.0))  # exact corner (-hx, yn - ch)
    for y in WEST_YS:
        stations.append(("W", y))
    stations.append(("WC_SW", 0.0))  # exact corner (-hx, ys + ch)
    return stations


def eval_station_xy(side: str, val: float, hx: float, ys: float, yn: float, ch: float):
    if side == "SC_SW":
        return (-hx + ch, ys)
    if side == "S":
        return (val, ys)
    if side == "SC_SE":
        return (hx - ch, ys)
    if side == "EC_SE":
        return (hx, ys + ch)
    if side == "E":
        y_lo, y_hi = ys + ch + 0.08, yn - ch - 0.08
        if y_lo > -3.30 or y_hi < 3.30:
            # Smoothly compress East roof-slope stations strictly between corners (zero fold!)
            ym = 0.5 * (y_lo + y_hi)
            half = max(0.05, 0.5 * (y_hi - y_lo))
            return (hx, ym + (val / 3.30) * half)
        return (hx, val)
    if side == "EC_NE":
        return (hx, yn - ch)
    if side == "NC_NE":
        return (hx - ch, yn)
    if side == "N":
        return (val, yn)
    if side == "NC_NW":
        return (-hx + ch, yn)
    if side == "WC_NW":
        return (-hx, yn - ch)
    if side == "W":
        y_lo, y_hi = ys + ch + 0.08, yn - ch - 0.08
        if y_lo > -3.30 or y_hi < 3.30:
            ym = 0.5 * (y_lo + y_hi)
            half = max(0.05, 0.5 * (y_hi - y_lo))
            return (-hx, ym + (val / 3.30) * half)
        return (-hx, val)
    if side == "WC_SW":
        return (-hx, ys + ch)
    raise ValueError(f"Unknown side: {side}")


def build_z_rings():
    """Return list of `(z, hx, ys, yn, ch, wall_t)` rings from Z = 0.000 to Z = 16.200 m!

    All vertical windows, collars & SAS openings sit between constant-profile rings so every
    wall viewport is a 100% planar rectangle; Tier 3 angled skylight panels sit between
    `Z = 14.55` and `Z = 15.85` on a uniform linear roof slope -> 100% planar skylights too!
    """
    t1 = (T1_HX, T1_YS, T1_YN, T1_CH, HULL_T1_WALL)
    t2 = (T2_HX, T2_YS, T2_YN, T2_CH, HULL_T2_WALL)
    t3 = (T3_HX, T3_YS, T3_YN, T3_CH, HULL_T3_WALL)

    def roof_tier(ds):
        # Shrink X gently (0.22*ds -> hx-ch >= 7.22 > 7.00!) & Y linearly -> ZERO corner fold, 100% planar skylights!
        return (T3_HX - 0.22 * ds, T3_YS + ds, T3_YN - ds, T3_CH, HULL_T3_WALL)

    return [
        (0.000,  *t1),   # 0: Ground datum
        (0.760,  *t1),   # 1: Level 1 floor / collar & SAS sill
        (1.650,  *t1),   # 2: Level 1 south window sill
        (3.100,  *t1),   # 3: Collar passage head (0.76 + 2.34)
        (3.220,  *t1),   # 4: SAS interior opening head / L1 north clerestory sill
        (3.750,  *t1),   # 5: Level 1 south window head
        (4.500,  *t1),   # 6: Level 1 north clerestory head
        (4.880,  *t1),   # 7: Top of Tier 1 vertical drum (start of cantilever flare!)
        (5.400,  *t2),   # 8: Level 2 floor / cantilevered Tier 2 armor shoulder
        (6.450,  *t2),   # 9: Level 2 Science Lab viewport sill
        (8.450,  *t2),   # 10: Level 2 Science Lab viewport head
        (9.880,  *t2),   # 11: Top of Tier 2 vertical module
        (10.200, *t3),   # 12: Level 3 Sky-Lounge floor / terraced step-in parapet!
        (10.950, *t3),   # 13: Level 3 panoramic window sill
        (13.950, *t3),   # 14: Level 3 panoramic window head
        (14.350, *t3),   # 15: Level 3 eave cornice (start of planar angled skylight vault!)
        (14.550, *roof_tier(0.28)),  # 16: Skylight sill
        (15.850, *roof_tier(2.10)),  # 17: Skylight head (linear slope -> 0.000 mm warp!)
        (16.200, *roof_tier(2.60)),  # 18: Roof crown deck perimeter!
    ]


# ---------------------------------------------------------------------------
# Stage 1: Watertight Manifold 3-Tier Direction B Titanium Armor Shell
# ---------------------------------------------------------------------------
def build_three_tier_armor_shell(mats):
    """Build 100% closed watertight manifold 3-tier armored hull (`0` non-manifold, `0` boundary)."""
    stations = build_perimeter_stations()
    rings = build_z_rings()
    n_p = len(stations)
    n_r = len(rings)

    # Opening definitions: (side, lo_coord, hi_coord, z_lo, z_hi, tag, is_window)
    # Note: for "S" and "N", coord is X; for "E" and "W", coord is Y!
    openings = [
        # --- TIER 1 (Level 1 Atrium, Z = 0.76..4.50) ---
        ("S", -1.90,  1.90, 0.760, 3.220, "t1_sas_portal",      False),
        ("S", -6.50, -3.60, 1.650, 3.750, "t1_win_south_w",     True),
        ("S",  3.60,  6.50, 1.650, 3.750, "t1_win_south_e",     True),
        ("N", -6.50, -3.40, 3.220, 4.500, "t1_win_north_w",     True),
        ("N",  3.40,  6.50, 3.220, 4.500, "t1_win_north_e",     True),
        ("W", -1.12,  1.12, 0.760, 3.100, "t1_collar_west",     False),
        ("E", -1.12,  1.12, 0.760, 3.100, "t1_collar_east",     False),
        # --- TIER 2 (Level 2 Science Lab, Z = 6.45..8.45) ---
        ("S", -6.50, -3.60, 6.450, 8.450, "t2_win_south_w",     True),
        ("S", -2.20,  2.20, 6.450, 8.450, "t2_win_south_c",     True),
        ("S",  3.60,  6.50, 6.450, 8.450, "t2_win_south_e",     True),
        ("N", -6.50, -2.20, 6.450, 8.450, "t2_win_north_w",     True),
        ("N",  2.20,  6.50, 6.450, 8.450, "t2_win_north_e",     True),
        ("W", -2.60,  2.60, 6.450, 8.450, "t2_win_west",        True),
        ("E", -2.60,  2.60, 6.450, 8.450, "t2_win_east",        True),
        # --- TIER 3 (Level 3 Sky-Lounge Panoramic Windows, Z = 10.95..13.95) ---
        ("S", -6.50, -3.60, 10.950, 13.950, "t3_win_south_w",   True),
        ("S", -2.20,  2.20, 10.950, 13.950, "t3_win_south_c",   True),
        ("S",  3.60,  6.50, 10.950, 13.950, "t3_win_south_e",   True),
        ("N", -6.50, -2.20, 10.950, 13.950, "t3_win_north_w",   True),
        ("N",  2.20,  6.50, 10.950, 13.950, "t3_win_north_e",   True),
        ("W", -2.60,  2.60, 10.950, 13.950, "t3_win_west",      True),
        ("E", -2.60,  2.60, 10.950, 13.950, "t3_win_east",      True),
        # --- TIER 3 ANGLED PLANAR SKYLIGHTS (Z = 14.55..15.85, strictly planar sloped quads!) ---
        ("S", -6.50, -3.60, 14.550, 15.850, "t3_sky_south_w",   True),
        ("S", -2.20,  2.20, 14.550, 15.850, "t3_sky_south_c",   True),
        ("S",  3.60,  6.50, 14.550, 15.850, "t3_sky_south_e",   True),
        ("N", -6.50, -2.20, 14.550, 15.850, "t3_sky_north_w",   True),
        ("N",  2.20,  6.50, 14.550, 15.850, "t3_sky_north_e",   True),
    ]

    # Classify each perimeter edge `(i, inext)` by which flat wall it lies on
    def edge_wall_info(i):
        inext = (i + 1) % n_p
        s0, v0 = stations[i]
        s1, v1 = stations[inext]
        if s0 in ("S", "SC_SW") and s1 in ("S", "SC_SE"):
            x0 = v0 if s0 == "S" else -99.0
            x1 = v1 if s1 == "S" else 99.0
            if s0 == "S" and s1 == "S":
                return ("S", min(x0, x1), max(x0, x1))
        if s0 in ("N", "NC_NE") and s1 in ("N", "NC_NW"):
            if s0 == "N" and s1 == "N":
                return ("N", min(v0, v1), max(v0, v1))
        if s0 == "E" and s1 == "E":
            return ("E", min(v0, v1), max(v0, v1))
        if s0 == "W" and s1 == "W":
            return ("W", min(v0, v1), max(v0, v1))
        return (None, 0.0, 0.0)

    is_open = [[False] * (n_r - 1) for _ in range(n_p)]
    window_cells = {op[5]: [] for op in openings if op[6]}

    for i in range(n_p):
        wall_s, c_lo, c_hi = edge_wall_info(i)
        if wall_s is None:
            continue
        cm = 0.5 * (c_lo + c_hi)
        for j in range(n_r - 1):
            zm = 0.5 * (rings[j][0] + rings[j + 1][0])
            for op_s, op_lo, op_hi, oz0, oz1, tag, is_win in openings:
                if wall_s == op_s and (op_lo + 1e-3) < cm < (op_hi - 1e-3) and (oz0 + 1e-3) < zm < (oz1 - 1e-3):
                    is_open[i][j] = True
                    if is_win:
                        window_cells[tag].append((i, j))
                    break

    bm = bmesh.new()
    V_out = [[None] * n_r for _ in range(n_p)]
    V_in = [[None] * n_r for _ in range(n_p)]

    for j, (z, hx, ys, yn, ch, wt) in enumerate(rings):
        # Inner offset strictly shrinks hx/ys/yn inward while preserving exact X/Y aperture stations!
        hx_in = hx - wt
        ys_in = ys + wt
        yn_in = yn - wt
        ch_in = max(0.70, ch - wt * 0.42)
        z_in = z
        if j == n_r - 1:
            z_in = z - 0.36
        for i, (side, val) in enumerate(stations):
            xo, yo = eval_station_xy(side, val, hx, ys, yn, ch)
            xi, yi = eval_station_xy(side, val, hx_in, ys_in, yn_in, ch_in)
            V_out[i][j] = bm.verts.new(Vector((xo, yo, z)))
            V_in[i][j] = bm.verts.new(Vector((xi, yi, z_in)))

    # Emit double-walled faces + watertight stitched aperture reveals
    for i in range(n_p):
        inext = (i + 1) % n_p
        iprev = (i - 1) % n_p
        for j in range(n_r - 1):
            if is_open[i][j]:
                continue
            # Outer face (CCW from outside)
            bm.faces.new((V_out[i][j], V_out[inext][j], V_out[inext][j + 1], V_out[i][j + 1]))
            # Inner face (inward normal)
            bm.faces.new((V_in[i][j], V_in[i][j + 1], V_in[inext][j + 1], V_in[inext][j]))

            # Bottom cap (j == 0) or header lintel above an opening
            if j == 0:
                bm.faces.new((V_out[i][0], V_in[i][0], V_in[inext][0], V_out[inext][0]))
            elif is_open[i][j - 1]:
                bm.faces.new((V_out[i][j], V_in[i][j], V_in[inext][j], V_out[inext][j]))

            # Top sill below an opening
            if j + 1 < n_r - 1 and is_open[i][j + 1]:
                bm.faces.new((V_out[i][j + 1], V_out[inext][j + 1], V_in[inext][j + 1], V_in[i][j + 1]))

            # Left & right vertical jambs
            if is_open[iprev][j]:
                bm.faces.new((V_out[i][j], V_out[i][j + 1], V_in[i][j + 1], V_in[i][j]))
            if is_open[inext][j]:
                bm.faces.new((V_out[inext][j], V_in[inext][j], V_in[inext][j + 1], V_out[inext][j + 1]))

    # Close roof cap cleanly to a centered dorsal crown hub (outer at Z=16.52, inner at Z=15.95)
    top_j = n_r - 1
    cy_mid = 0.5 * (T3_YS + T3_YN)
    apex_out = bm.verts.new(Vector((0.0, cy_mid, 16.520)))
    apex_in = bm.verts.new(Vector((0.0, cy_mid, 15.950)))
    for i in range(n_p):
        inext = (i + 1) % n_p
        bm.faces.new((V_out[i][top_j], V_out[inext][top_j], apex_out))
        bm.faces.new((V_in[i][top_j], apex_in, V_in[inext][top_j]))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    orphans = [v for v in bm.verts if not v.link_faces]
    if orphans:
        bmesh.ops.delete(bm, geom=orphans, context="VERTS")
    enforce_outward_closed_components(bm)

    nm = sum(1 for e in bm.edges if not e.is_manifold)
    bd = sum(1 for e in bm.edges if e.is_boundary)
    print(f"SHELL CHECK: verts={len(bm.verts)} faces={len(bm.faces)} nonmanifold={nm} boundary={bd}", flush=True)
    if nm != 0 or bd != 0:
        raise RuntimeError(f"Armor shell not watertight manifold! nm={nm}, bd={bd}")

    shell_obj = hst.link_mesh(
        "Lunar_Hab_Tower_Armor_Shell", bm, mats["armor_shell"],
        smooth=True, sharp_deg=34.0, uv_scale=0.28,
    )
    return shell_obj, stations, rings, openings, is_open, window_cells


# ---------------------------------------------------------------------------
# Stage 2: Direction B Exterior Armor — Sintered Regolith Berms, 8 Structural
#          Buttresses, Cantilever Brackets, Gold-MLI Thermal Panels, Vaulted
#          Roof Exoskeleton Ribs, Comms Crown (Z=19.500 m) & Warm Amber Coves
# ---------------------------------------------------------------------------
def build_exterior_armor_and_crown(mats):
    bm_reg = bmesh.new()
    bm_rib = bmesh.new()
    bm_mli = bmesh.new()
    bm_steel = bmesh.new()
    bm_led = bmesh.new()
    bm_red = bmesh.new()
    bm_srv = bmesh.new()

    # 1. GROUNDED ARMORED BASE PLINTH SKIRT (Z = 0.000..0.760 m) + WARM AMBER PERIMETER COVE
    #    Stays cleanly outside Tier 1 wall while leaving -X/+X collars & -Y SAS open!
    for sx in (-1.0, 1.0):
        # South flank plinths left/right of SAS
        add_box(bm_rib, (sx * 5.60, T1_YS - 0.16, 0.38), (6.60, 0.42, 0.76))
        add_box(bm_led, (sx * 5.55, T1_YS - 0.38, 0.18), (5.20, 0.05, 0.08))
        # North plinth segments
        add_box(bm_rib, (sx * 4.20, T1_YN + 0.16, 0.38), (7.60, 0.42, 0.76))
        add_box(bm_led, (sx * 4.20, T1_YN + 0.38, 0.18), (6.40, 0.05, 0.08))

    # 2. SCULPTED SINTERED-REGOLITH RADIATION SHIELDING FLANK BERMS
    #    - West & East flanks (`|X| = 9.05 -> EXACT 11.500 m`, strictly keeping |Y| >= 2.55 m clear of collars!)
    #    - North flank (`Y = +6.35 -> EXACT +9.000 m`) with cryo life-support tank bay!
    for sx in (-1.0, 1.0):
        for sy, y_in_edge, y_out_edge in ((-1.0, -2.65, -5.65), (1.0, 2.65, 6.45)):
            # Sloped trapezoidal sintered-regolith flank buttress berm reaching EXACT X = +-11.500 m!
            x_wall = sx * 9.05
            x_toe = sx * TARGET_HALF_X  # +-11.500 exact!
            x_crest = sx * 9.65
            y0, y1 = min(y_in_edge, y_out_edge), max(y_in_edge, y_out_edge)
            z_crest = 3.15 if sy > 0 else 2.65
            # Build sloped wedge prism along Y
            if sx > 0:
                prof = [(x_wall, 0.0), (x_toe, 0.0), (x_toe, 0.42), (x_crest, z_crest), (x_wall, z_crest + 0.35)]
            else:
                prof = [(x_wall, 0.0), (x_wall, z_crest + 0.35), (x_crest, z_crest), (x_toe, 0.42), (x_toe, 0.0)]
            v_front = [bm_reg.verts.new(Vector((px, y0, pz))) for px, pz in prof]
            v_back = [bm_reg.verts.new(Vector((px, y1, pz))) for px, pz in prof]
            bm_reg.faces.new(list(reversed(v_front)))
            bm_reg.faces.new(v_back)
            npf = len(prof)
            for k in range(npf):
                kn = (k + 1) % npf
                bm_reg.faces.new((v_front[k], v_front[kn], v_back[kn], v_back[k]))
            # Bolted dark-titanium retaining strap arching over the regolith berm (strictly within +-11.500 m!)
            ym = 0.5 * (y0 + y1)
            add_beam(bm_rib, Vector((x_wall, ym, z_crest + 0.36)), Vector((x_crest + sx * 0.04, ym, z_crest + 0.04)), 0.44, 0.22)
            add_beam(bm_rib, Vector((x_crest + sx * 0.04, ym, z_crest + 0.04)), Vector((x_toe - sx * 0.24, ym, 0.44)), 0.44, 0.22)
            add_box(bm_rib, (x_toe - sx * 0.20, ym, 0.22), (0.32, 0.54, 0.44))

    # North sintered-regolith shielding apron reaching EXACT Y = +9.000 m + twin life-support cryo tanks!
    y_n_wall, y_n_toe, y_n_crest = 6.20, TARGET_HALF_Y, 6.95
    for x0, x1 in ((-7.60, -2.50), (2.50, 7.60)):
        prof_n = [(y_n_wall, 0.0), (y_n_toe, 0.0), (y_n_toe, 0.45), (y_n_crest, 2.75), (y_n_wall, 3.05)]
        v_l = [bm_reg.verts.new(Vector((x0, py, pz))) for py, pz in prof_n]
        v_r = [bm_reg.verts.new(Vector((x1, py, pz))) for py, pz in prof_n]
        bm_reg.faces.new(list(reversed(v_l)))
        bm_reg.faces.new(v_r)
        for k in range(len(prof_n)):
            kn = (k + 1) % len(prof_n)
            bm_reg.faces.new((v_l[k], v_l[kn], v_r[kn], v_r[k]))
        xm = 0.5 * (x0 + x1)
        add_beam(bm_rib, Vector((xm, y_n_wall, 3.08)), Vector((xm, y_n_crest + 0.04, 2.78)), 0.44, 0.22)
        add_beam(bm_rib, Vector((xm, y_n_crest + 0.04, 2.78)), Vector((xm, y_n_toe - 0.22, 0.46)), 0.44, 0.22)

    # Central North Life-Support O2/Water Cryo Tank Bay (`X in [-2.30, +2.30], Y in [6.35, 8.85]`)
    add_box(bm_rib, (0.0, 7.60, 0.26), (4.60, 2.40, 0.52))
    for tz in (1.18, 2.38):
        add_cylinder_segment(bm_steel, Vector((-1.85, 7.65, tz)), Vector((1.85, 7.65, tz)), 0.46, 0.46, segs=18)
        # Gold-MLI thermal insulation jacket band wrapping middle of each cryo tank!
        add_cylinder_segment(bm_mli, Vector((-1.10, 7.65, tz)), Vector((1.10, 7.65, tz)), 0.485, 0.485, segs=18)
        for tx in (-1.35, 0.0, 1.35):
            add_ring_tube(bm_rib, Vector((tx, 7.65, tz)), Vector((1, 0, 0)), 0.46, 0.53, 0.14, segs=18)
    for tx in (-1.35, 1.35):
        add_box(bm_rib, (tx, 7.65, 1.30), (0.24, 1.10, 2.20))

    # 3. EIGHT HEAVY DIRECTION B VERTICAL STRUCTURAL BUTTRESS FINS & CANTILEVER TRUSS BRACKETS
    #    Rise from Z = 0 -> flare outward under Tier 2 cantilever -> frame Tier 2 -> step into Tier 3 ribs!
    buttress_specs = [
        # South wall piers (between windows)
        (-3.00, T1_YS, T2_YS, T3_YS, 0.0, -1.0),
        ( 3.00, T1_YS, T2_YS, T3_YS, 0.0, -1.0),
        (-7.10, T1_YS, T2_YS, T3_YS, 0.0, -1.0),
        ( 7.10, T1_YS, T2_YS, T3_YS, 0.0, -1.0),
        # North wall piers
        (-2.80, T1_YN, T2_YN, T3_YN, 0.0,  1.0),
        ( 2.80, T1_YN, T2_YN, T3_YN, 0.0,  1.0),
        (-7.10, T1_YN, T2_YN, T3_YN, 0.0,  1.0),
        ( 7.10, T1_YN, T2_YN, T3_YN, 0.0,  1.0),
    ]
    for bx, y1, y2, y3, nx, ny in buttress_specs:
        # Tier 1 vertical armor pilaster
        add_box(bm_rib, (bx, y1 + ny * 0.14, 2.48), (0.48, 0.36, 4.96))
        # Diagonal cantilever support strut cradling Tier 2 overhang!
        add_beam(bm_rib, Vector((bx, y1 + ny * 0.24, 3.65)), Vector((bx, y2 + ny * 0.10, 5.45)), 0.44, 0.34)
        # Tier 2 vertical armor pilaster with bolted steel spine cap
        add_box(bm_rib, (bx, y2 + ny * 0.16, 7.65), (0.54, 0.40, 4.60))
        add_box(bm_steel, (bx, y2 + ny * 0.37, 7.65), (0.14, 0.06, 4.10))
        # Tier 3 vertical pilaster transitioning into vaulted roof exoskeleton arch!
        add_box(bm_rib, (bx, y3 + ny * 0.15, 12.28), (0.46, 0.38, 4.15))

    # East & West vertical structural pilasters + cantilever brackets flanking the docking collars!
    for sx in (-1.0, 1.0):
        for by in (-3.15, 3.15):
            add_box(bm_rib, (sx * (T1_HX + 0.14), by, 2.48), (0.36, 0.48, 4.96))
            add_beam(bm_rib, Vector((sx * (T1_HX + 0.22), by, 3.70)), Vector((sx * (T2_HX + 0.08), by, 5.45)), 0.44, 0.34)
            add_box(bm_rib, (sx * (T2_HX + 0.16), by, 7.65), (0.40, 0.54, 4.60))
            add_box(bm_steel, (sx * (T2_HX + 0.37), by, 7.65), (0.06, 0.14, 4.10))
            add_box(bm_rib, (sx * (T3_HX + 0.15), by, 12.28), (0.38, 0.46, 4.15))

    # 4. CANTILEVERED TIER 2 BELT ARMOR, RECESSED BOLTED SEAMS, GOLD-MLI THERMAL PANELS & AMBER COVES
    #    Continuous horizontal dark-steel belt bands at Z = 5.35, 6.22, 8.68, 9.95 m!
    for z_band, thick_z, hx, ys, yn, ch, protrude in [
        (5.38, 0.32, T2_HX, T2_YS, T2_YN, T2_CH, 0.14),
        (9.98, 0.36, T2_HX, T2_YS, T2_YN, T2_CH, 0.16),
        (10.35, 0.26, T3_HX, T3_YS, T3_YN, T3_CH, 0.14),
        (14.32, 0.34, T3_HX, T3_YS, T3_YN, T3_CH, 0.18),
    ]:
        # Build clean hollow octagonal belt band along the 8 sides!
        corners = [
            (-hx + ch, ys), (hx - ch, ys), (hx, ys + ch), (hx, yn - ch),
            (hx - ch, yn), (-hx + ch, yn), (-hx, yn - ch), (-hx, ys + ch),
        ]
        for k in range(8):
            x0, y0 = corners[k]
            x1, y1 = corners[(k + 1) % 8]
            p0, p1 = Vector((x0, y0, z_band)), Vector((x1, y1, z_band))
            d = p1 - p0
            out_n = Vector((d.y, -d.x, 0.0)).normalized()
            add_beam(bm_rib, p0 + out_n * (protrude * 0.5), p1 + out_n * (protrude * 0.5), protrude + 0.16, thick_z)

    # Warm amber horizontal architectural light coves under Tier 2 cantilever (Z=5.12), Tier 3 terrace (Z=10.16), & eave (Z=14.12)!
    for z_led, hx, ys, yn, ch, off in [
        (5.16,  T2_HX, T2_YS, T2_YN, T2_CH, -0.06),   # Under Tier 2 cantilever soffit glow!
        (10.16, T3_HX, T3_YS, T3_YN, T3_CH,  0.12),   # Tier 3 terraced deck perimeter amber strip!
        (14.12, T3_HX, T3_YS, T3_YN, T3_CH,  0.14),   # Tier 3 crown eave amber halo!
    ]:
        corners = [
            (-hx + ch, ys), (hx - ch, ys), (hx, ys + ch), (hx, yn - ch),
            (hx - ch, yn), (-hx + ch, yn), (-hx, yn - ch), (-hx, ys + ch),
        ]
        for k in range(8):
            p0 = Vector((corners[k][0], corners[k][1], z_led))
            p1 = Vector((corners[(k + 1) % 8][0], corners[(k + 1) % 8][1], z_led))
            d = p1 - p0
            out_n = Vector((d.y, -d.x, 0.0)).normalized()
            add_beam(bm_led, p0 + out_n * off, p1 + out_n * off, 0.06, 0.07)

    # Recessed CRINKLED GOLD-MLI THERMAL INSULATION BLANKET PANELS on Tier 2 & Tier 3 solid armor bays!
    # South & North Tier 2 lower spandrel panels (`Z = 5.56..6.25 m`) & upper frieze (`Z = 8.68..9.62 m`)!
    for y_face, ny in ((T2_YS, -1.0), (T2_YN, 1.0)):
        for x0, x1 in ((-6.40, -3.70), (-2.10, 2.10), (3.70, 6.40)):
            xm, w = 0.5 * (x0 + x1), (x1 - x0)
            for zm, zh in ((5.88, 0.56), (9.16, 0.72)):
                # Gunmetal bezel frame + slightly proud crinkled gold-MLI thermal foil pocket + steel clamp bars!
                add_box(bm_rib, (xm, y_face + ny * 0.04, zm), (w + 0.14, 0.10, zh + 0.12))
                add_box(bm_mli, (xm, y_face + ny * 0.09, zm), (w - 0.06, 0.06, zh - 0.06))
                add_box(bm_steel, (xm, y_face + ny * 0.13, zm), (w - 0.10, 0.025, 0.04))
    # East & West Tier 2 Gold-MLI panels + chamfer panels!
    for sx in (-1.0, 1.0):
        for zm, zh in ((5.88, 0.56), (9.16, 0.72)):
            add_box(bm_rib, (sx * (T2_HX + 0.04), 0.0, zm), (0.10, 5.10, zh + 0.12))
            add_box(bm_mli, (sx * (T2_HX + 0.09), 0.0, zm), (0.06, 4.90, zh - 0.06))
            add_box(bm_steel, (sx * (T2_HX + 0.13), 0.0, zm), (0.025, 4.86, 0.04))
        # Diagonal 45-deg Tier 2 corner chamfer Gold-MLI thermal pods!
        for sy, y_corner in ((-1.0, T2_YS + T2_CH * 0.5), (1.0, T2_YN - T2_CH * 0.5)):
            cx = sx * (T2_HX - T2_CH * 0.5)
            ang = math.atan2(sy, sx)
            rot_c = Matrix.Rotation(ang - math.pi * 0.5, 4, "Z")
            out_v = Vector((sx, sy, 0.0)).normalized()
            add_box(bm_rib, Vector((cx, y_corner, 7.65)) + out_v * 0.05, (1.45, 0.14, 3.60), rot=rot_c)
            add_box(bm_mli, Vector((cx, y_corner, 7.65)) + out_v * 0.11, (1.18, 0.07, 3.25), rot=rot_c)
            for zb in (6.40, 7.65, 8.90):
                add_box(bm_steel, Vector((cx, y_corner, zb)) + out_v * 0.15, (1.26, 0.04, 0.06), rot=rot_c)

    # Vertical exterior brushed-steel life-support coolant conduit risers on West & East flanks (Z = 0.6..10.2 m)
    for sx in (-1.0, 1.0):
        for dy in (-3.65, -3.42, 3.42, 3.65):
            add_cylinder_segment(bm_steel, Vector((sx * (T1_HX + 0.24), dy, 0.55)), Vector((sx * (T1_HX + 0.24), dy, 4.90)), 0.065, 0.065, segs=10)
            add_cylinder_segment(bm_steel, Vector((sx * (T1_HX + 0.24), dy, 4.90)), Vector((sx * (T2_HX + 0.24), dy, 5.45)), 0.065, 0.065, segs=10)
            add_cylinder_segment(bm_steel, Vector((sx * (T2_HX + 0.24), dy, 5.45)), Vector((sx * (T2_HX + 0.24), dy, 10.15)), 0.065, 0.065, segs=10)

    # Tier 3 exterior terrace safety balustrade rail along the Z = 10.20 m cantilevered parapet rim
    corners_t2 = [
        (-T2_HX + T2_CH, T2_YS), (T2_HX - T2_CH, T2_YS), (T2_HX, T2_YS + T2_CH), (T2_HX, T2_YN - T2_CH),
        (T2_HX - T2_CH, T2_YN), (-T2_HX + T2_CH, T2_YN), (-T2_HX, T2_YN - T2_CH), (-T2_HX, T2_YS + T2_CH),
    ]
    for k in range(8):
        p0 = Vector((corners_t2[k][0], corners_t2[k][1], 10.42))
        p1 = Vector((corners_t2[(k + 1) % 8][0], corners_t2[(k + 1) % 8][1], 10.42))
        add_beam(bm_rib, p0, p1, 0.14, 0.14)
        add_cylinder_segment(bm_steel, p0 + Z_AXIS * 0.34, p1 + Z_AXIS * 0.34, 0.032, 0.032, segs=8)
        for frac in (0.0, 0.33, 0.67):
            ps = p0.lerp(p1, frac)
            add_box(bm_rib, ps + Z_AXIS * 0.17, (0.10, 0.10, 0.38))

    # 5. SCULPTURAL VAULTED ARMORED EXOSKELETON ROOF RIBS (6 sweeping arches over Tier 3 Sky-Lounge!)
    #    Cross from South eave -> angled skylight rib -> dorsal spine -> North angled rib -> North eave!
    cy_t3 = 0.5 * (T3_YS + T3_YN)  # +0.250
    for rx in (-7.05, -3.10, -2.55, 2.55, 3.10, 7.05):
        pts_arch = [
            Vector((rx, T3_YS - 0.14, 14.28)),
            Vector((rx, T3_YS + 0.12, 14.52)),
            Vector((rx, T3_YS + 2.35, 16.05)),
            Vector((rx, cy_t3,        16.82)),
            Vector((rx, T3_YN - 2.35, 16.05)),
            Vector((rx, T3_YN - 0.12, 14.52)),
            Vector((rx, T3_YN + 0.14, 14.28)),
        ]
        for a, b in zip(pts_arch, pts_arch[1:]):
            add_beam(bm_rib, a, b, 0.34, 0.42)
            # Subtle warm-amber recessed accent strip along the outer spine of every arch!
            add_beam(bm_steel, a + Z_AXIS * 0.22, b + Z_AXIS * 0.22, 0.10, 0.05)

    # 6. ROOFTOP OBSERVATORY CROWN, DORSAL THERMAL POD, COMMS DISHES & AVIATION BEACON (`Z = 16.40..19.500 m`!)
    #    Sculpted armored dorsal spine housing (`X in [-5.80, +5.80], Y in [-1.55, +2.05], Z = 16.25..17.35 m`)
    add_box(bm_rib, (0.0, cy_t3, 16.78), (11.20, 3.10, 1.05))
    add_box(bm_mli, (0.0, cy_t3, 16.82), (9.20, 3.22, 0.62))       # Gold-MLI dorsal thermal wrap!
    add_box(bm_rib, (0.0, cy_t3, 17.35), (8.60, 2.20, 0.36))       # Upper equipment deck
    for sx in (-1.0, 1.0):
        add_box(bm_led, (sx * 3.80, cy_t3 - 1.58, 16.78), (2.40, 0.05, 0.07))
        add_box(bm_led, (sx * 3.80, cy_t3 + 1.58, 16.78), (2.40, 0.05, 0.07))
        # Armored rooftop radiator louvers on East & West crown wings
        for k in range(4):
            add_box(bm_srv, (sx * (4.10 + k * 0.36), cy_t3, 17.55), (0.22, 1.75, 0.32))

    # Central Armored Observatory Sensor Turret & Spire reaching EXACT Z = 19.500 m!
    add_cylinder_segment(bm_rib, Vector((0.0, cy_t3, 17.35)), Vector((0.0, cy_t3, 18.05)), 1.25, 0.95, segs=16)
    add_ring_tube(bm_led, Vector((0.0, cy_t3, 17.92)), Z_AXIS, 0.92, 1.04, 0.10, segs=16)
    add_cylinder_segment(bm_steel, Vector((0.0, cy_t3, 18.05)), Vector((0.0, cy_t3, 19.34)), 0.11, 0.055, segs=12)
    # Crossbar sensor arms on spire
    add_cylinder_segment(bm_steel, Vector((-0.85, cy_t3, 18.75)), Vector((0.85, cy_t3, 18.75)), 0.032, 0.032, segs=8)
    add_cylinder_segment(bm_steel, Vector((0.0, cy_t3 - 0.65, 19.05)), Vector((0.0, cy_t3 + 0.65, 19.05)), 0.026, 0.026, segs=8)
    # Red glowing aviation strobe beacon cresting at EXACT Z = 19.500 m!
    add_cylinder_segment(bm_red, Vector((0.0, cy_t3, 19.32)), Vector((0.0, cy_t3, TARGET_Z_MAX)), 0.11, 0.08, segs=12)

    # Twin High-Gain Orbital Comms Dishes flanking the central turret (`X = +-2.80`)
    for sx, yaw_deg in ((-1.0, 28.0), (1.0, -35.0)):
        base_d = Vector((sx * 2.85, cy_t3, 17.45))
        add_cylinder_segment(bm_rib, base_d, base_d + Z_AXIS * 0.72, 0.20, 0.15, segs=12)
        hub = base_d + Z_AXIS * 0.85
        dir_aim = Vector((sx * 0.45, -0.58, 0.68)).normalized()
        add_cylinder_segment(bm_steel, hub - dir_aim * 0.08, hub + dir_aim * 0.18, 0.28, 0.82, segs=16)
        add_cylinder_segment(bm_rib, hub - dir_aim * 0.12, hub - dir_aim * 0.04, 0.24, 0.78, segs=16)
        add_cylinder_segment(bm_steel, hub, hub + dir_aim * 0.64, 0.035, 0.020, segs=8)
        add_cylinder_segment(bm_mli, hub + dir_aim * 0.56, hub + dir_aim * 0.66, 0.08, 0.06, segs=10)

    for b in (bm_reg, bm_rib, bm_mli, bm_steel, bm_led, bm_red, bm_srv):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("regolith_flank_shielding", bm_reg, mats["regolith"], smooth=True, sharp_deg=44.0, uv_scale=0.35),
        hst.link_mesh("exterior_armor_ribs_and_crown", bm_rib, mats["armor_rib"], smooth=True, sharp_deg=35.0, uv_scale=0.40),
        hst.link_mesh("exterior_gold_mli_panels", bm_mli, mats["gold_mli"], smooth=False, uv_scale=0.65),
        hst.link_mesh("exterior_steel_conduits_and_dishes", bm_steel, mats["satin_steel"], smooth=True, sharp_deg=36.0, uv_scale=0.60),
        hst.link_mesh("exterior_amber_cove_leds", bm_led, mats["amber_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("rooftop_aviation_beacon", bm_red, mats["red_beacon"], smooth=False, uv_scale=1.0),
        hst.link_mesh("rooftop_thermal_louvers", bm_srv, mats["service"], smooth=False, uv_scale=0.80),
    ]


# ---------------------------------------------------------------------------
# Stage 3: Synchronized -X / +X Pressurized Docking Collars + Mandatory
#          TRUE 2-Door EVA Airlock (SAS) Vestibule + 4 `CITYDOR1` Doors
# ---------------------------------------------------------------------------
def build_collars_sas_and_doors(mats, out_dir: Path):
    bm_rib = bmesh.new()
    bm_steel = bmesh.new()
    bm_mli = bmesh.new()
    bm_haz_y = bmesh.new()
    bm_haz_b = bmesh.new()
    bm_led = bmesh.new()
    bm_in_led = bmesh.new()
    bm_cyan = bmesh.new()
    bm_srv = bmesh.new()
    bm_sas_scr = bmesh.new()
    bm_in_wall = bmesh.new()
    bm_floor = bmesh.new()

    # =========================================================================
    # A. SYNCHRONIZED -X & +X PRESSURIZED DOCKING COLLARS (COLLAR = (0.0, 1.04))
    #    100% enclosed dark-steel outer sleeve penetrating deep into Tier 1 drum!
    #    ZERO interior liner vertices outside R_sleeve = 2.15 m!
    # =========================================================================
    for side in (-1, 1):
        x_face = side * COLLAR_FACE_X                # +-10.460 m exact!
        x_stop = side * COLLAR_TUBE_STOP_X           # +-10.410 m exact!
        x_cuff_out = x_face + side * 0.320           # +-10.780 m (sleeves 37 cm over tube!)
        x_cuff_in = side * 8.650                     # Penetrates deep inside Tier 1 wall (9.20 m)!

        # Grounded dark-steel docking cradle strictly BELOW tube keel (Z <= 0.52 m outside |X| > 10.35!)
        x_ped_in = side * 8.70
        x_ped_out = side * 10.32
        add_box(bm_rib, (0.5 * (x_ped_in + x_ped_out), COLLAR_Y, 0.38), (abs(x_ped_out - x_ped_in), 3.10, 0.76))
        # Flush low cradle pad extending under tube tip (`Z = 0.00..0.50 m < 0.58 m` tube keel!)
        add_box(bm_rib, (side * 10.56, COLLAR_Y, 0.25), (0.56, 2.90, 0.50))
        add_box(bm_steel, (side * 9.75, COLLAR_Y, 0.05), (2.26, 3.34, 0.10))

        # Outer dark-steel cylindrical docking cuff (`R_pocket = 2.02 .. R_sleeve = 2.15`) over tube end
        add_ring_tube(
            bm_rib, Vector((0.5 * (x_cuff_out + x_stop), COLLAR_Y, COLLAR_Z_CENTER)), Vector((1, 0, 0)),
            COLLAR_R_POCKET, COLLAR_R_SLEEVE, abs(x_cuff_out - x_stop), segs=32,
        )
        # Continuous dark-steel barrel penetrating deep into Tier 1 drum (`|X| = 8.65 .. 10.41`)
        add_ring_tube(
            bm_rib, Vector((0.5 * (x_stop + x_cuff_in), COLLAR_Y, COLLAR_Z_CENTER)), Vector((1, 0, 0)),
            COLLAR_R_BORE + 0.20, COLLAR_R_SLEEVE, abs(x_stop - x_cuff_in), segs=32,
        )
        # Heavy stepped outer bolted mating flange ring (`R_pocket .. R_flange = 2.30 m`)
        add_ring_tube(
            bm_rib, Vector((x_face + side * 0.10, COLLAR_Y, COLLAR_Z_CENTER)), Vector((1, 0, 0)),
            COLLAR_R_POCKET, COLLAR_R_FLANGE, 0.42, segs=32,
        )
        # 6 heavy clamping lugs + 6 segmented warm amber LED docking arc bars
        for k in range(6):
            ang = math.radians(k * 60.0 + 30.0)
            ly = COLLAR_Y + (COLLAR_R_FLANGE - 0.04) * math.cos(ang)
            lz = COLLAR_Z_CENTER + (COLLAR_R_FLANGE - 0.04) * math.sin(ang)
            if lz >= 0.48:
                rot_x = Matrix.Rotation(ang, 4, "X")
                add_box(bm_rib, (x_face + side * 0.12, ly, lz), (0.56, 0.34, 0.34), rot=rot_x)
                add_box(bm_steel, (x_cuff_out + side * 0.02, ly, lz), (0.07, 0.15, 0.15), rot=rot_x)
            ang_l = math.radians(k * 60.0)
            ly_l = COLLAR_Y + (COLLAR_R_POCKET + 0.08) * math.cos(ang_l)
            lz_l = COLLAR_Z_CENTER + (COLLAR_R_POCKET + 0.08) * math.sin(ang_l)
            if lz_l >= 0.65:
                rot_l = Matrix.Rotation(ang_l, 4, "X")
                add_box(bm_led, (x_cuff_out - side * 0.02, ly_l, lz_l), (0.06, 0.10, 0.88), rot=rot_l)

        # Carbon-black elastomer pressure gasket ring at exact tube stop (`|X| = 10.410`)
        add_ring_tube(
            bm_haz_b, Vector((x_stop, COLLAR_Y, COLLAR_Z_CENTER)), Vector((1, 0, 0)),
            COLLAR_R_BORE, COLLAR_R_POCKET + 0.01, 0.16, segs=32,
        )

        # Open walk-through collar tunnel (`|X| = 8.70 .. 10.45`, flat floor EXACT `Z = 0.760 m`!)
        z0, z1 = FLOOR_L1_Z, FLOOR_L1_Z + COLLAR_PASS_H
        vx0, vx1 = side * 8.70, side * 10.44
        vxm, vlen = 0.5 * (vx0 + vx1), abs(vx1 - vx0)
        # Solid steel lower keel sealing below Z = 0.760 m
        add_box(bm_rib, (vxm, COLLAR_Y, 0.55), (vlen, 2.74, 0.38))
        # Flat walkable collar deck (top face EXACT Z = 0.760 m!)
        add_box(bm_floor, (vxm, COLLAR_Y, FLOOR_L1_Z - 0.08), (vlen + 0.06, COLLAR_PASS_W + 0.18, 0.16))
        # Brushed steel door threshold plate
        add_box(bm_steel, (side * COLLAR_DOOR_X, COLLAR_Y, FLOOR_L1_Z - 0.002), (0.30, COLLAR_PASS_W, 0.014))

        # Slim interior collar wall & ceiling liner STRICTLY INSIDE `R <= 1.98 < 2.15 m` (ZERO poke-through!)
        # Starts cleanly above the 14 cm dark-steel curb (`z = 0.90..3.10 m`), 5 cm thick -> R_max = 1.976 m!
        for ys in (-1.0, 1.0):
            wy = COLLAR_Y + ys * (COLLAR_PASS_W * 0.5 + 0.025)
            add_box(bm_in_wall, (vxm, wy, 0.5 * (z0 + 0.14 + z1)), (vlen - 0.08, 0.05, COLLAR_PASS_H - 0.14))
            add_box(bm_rib, (vxm, COLLAR_Y + ys * (COLLAR_PASS_W * 0.5 + 0.03), z0 + 0.07), (vlen - 0.06, 0.06, 0.14))
            add_box(bm_led, (vxm, COLLAR_Y + ys * (COLLAR_PASS_W * 0.5 - 0.04), FLOOR_L1_Z + 0.03), (vlen - 0.12, 0.04, 0.04))
            add_box(bm_steel, (vxm, COLLAR_Y + ys * (COLLAR_PASS_W * 0.5 - 0.04), FLOOR_L1_Z + 0.96), (vlen - 0.24, 0.035, 0.035))
        add_box(bm_in_wall, (vxm, COLLAR_Y, z1 + 0.06), (vlen - 0.08, COLLAR_PASS_W + 0.10, 0.12))
        add_box(bm_in_led, (vxm, COLLAR_Y, z1 - 0.02), (vlen - 0.18, 0.34, 0.04))

        # Yellow/black industrial collar blast door frame & enclosed interior sliding pocket (`|X| = 8.95`, strictly inside drum!)
        xd = side * COLLAR_DOOR_X
        for k in range(7):
            zz = z0 + 0.17 + k * 0.31
            mbm = bm_haz_y if (k % 2 == 0) else bm_haz_b
            for ys in (-1.0, 1.0):
                add_box(mbm, (xd - side * 0.16, COLLAR_Y + ys * (COLLAR_PASS_W * 0.5 + 0.05), zz), (0.12, 0.10, 0.29))
        # Enclosed pocket on +Y side of collar door inside the Tier 1 atrium (`X = +-8.52`, tucked flush against inner wall!)
        xp_in = side * 8.55
        py_pk = COLLAR_Y + COLLAR_PASS_W * 0.5 + 1.24
        add_box(bm_rib, (xp_in, py_pk, 0.5 * (z0 + z1) + 0.04), (0.36, 2.48, COLLAR_PASS_H + 0.24))
        add_box(bm_in_wall, (xp_in - side * 0.19, py_pk, 0.5 * (z0 + z1) + 0.04), (0.05, 2.26, COLLAR_PASS_H - 0.06))
        add_box(bm_led, (xp_in - side * 0.22, py_pk, z1 + 0.02), (0.04, 1.90, 0.06))

    # =========================================================================
    # B. MANDATORY TRUE 2-DOOR PRESSURIZED EVA AIRLOCK (SAS) ON `-Y`
    #    Exterior EVA Ramp (`-9.000 -> -7.450`) -> Porch (`-7.450 -> -7.100`)
    #    -> `habtower_airlock_outer` (`Y = -7.100`)
    #    -> Enclosed `2.400 m` Pressurized EVA SAS Vestibule (`Y = -7.100 .. -4.700`, `X in [-1.90, +1.90]`)
    #    -> `habtower_airlock_inner` (`Y = -4.700`) entering Level 1 Atrium!
    # =========================================================================
    y_arm_out = SAS_OUTER_Y - 0.32   # -7.42 outer bezel face
    y_arm_in = SAS_INNER_Y           # -4.70 inner atrium bulkhead
    ym_sas = 0.5 * (SAS_OUTER_Y + SAS_INNER_Y)  # -5.900 exact SAS center!
    sas_depth = abs(SAS_INNER_Y - SAS_OUTER_Y)  # 2.400 m exact!

    # 1. Grounded armored SAS foundation plinth (Z = 0.000..0.760)
    add_box(bm_rib, (SAS_X, 0.5 * (y_arm_out + y_arm_in), 0.38), (5.00, abs(y_arm_in - y_arm_out), 0.76))
    # Left & right thick armored SAS chamber outer walls (`X = +-2.22`, leaving `X in [-1.90, +1.90]` clear inside!)
    for sx in (-1.0, 1.0):
        add_box(bm_rib, (sx * 2.22, 0.5 * (y_arm_out + y_arm_in), 2.15), (0.64, abs(y_arm_in - y_arm_out), 2.95))
        # External vertical structural stiffener ribs along the SAS armored hull
        for yr in (-7.25, -6.40, -5.55):
            add_box(bm_rib, (sx * 2.58, yr, 2.02), (0.18, 0.24, 2.80))
        # Gold-MLI exterior thermal side pocket on SAS housing
        add_box(bm_mli, (sx * 2.56, -6.00, 2.15), (0.06, 1.40, 1.25))
    # Armored chamfered roof slab hood over SAS vestibule (`Z = 3.24..3.88`, cleanly below Tier 2 overhang Z = 5.15!)
    add_box(bm_rib, (SAS_X, 0.5 * (y_arm_out + y_arm_in), 3.56), (5.16, abs(y_arm_in - y_arm_out) + 0.12, 0.64))
    add_box(bm_rib, (SAS_X, 0.5 * (y_arm_out + y_arm_in), 3.96), (4.40, abs(y_arm_in - y_arm_out) - 0.10, 0.24))
    # Rooftop glowing amber EVA airlock warning beacon (`Y = -7.25, Z = 4.08..4.42`)
    add_cylinder_segment(bm_rib, Vector((SAS_X, -7.22, 4.04)), Vector((SAS_X, -7.22, 4.20)), 0.22, 0.18, segs=12)
    add_cylinder_segment(bm_led, Vector((SAS_X, -7.22, 4.20)), Vector((SAS_X, -7.22, 4.44)), 0.16, 0.14, segs=12)
    add_box(bm_rib, (SAS_X, -7.22, 4.46), (0.36, 0.36, 0.06))

    # 2. Front `-Y` Outer Airlock Portal Surround, Bold Yellow/Black Chevron Arch & Twin Amber Guidance Bars!
    for sx in (-1.0, 1.0):
        # Outer jamb piers narrowing from 3.80 m chamber to 1.90 m outer vault hatch (`X in [-0.95, +0.95]`)
        add_box(bm_rib, (sx * 1.44, SAS_OUTER_Y - 0.14, 1.94), (0.98, 0.42, 2.40))
        # 8 alternating yellow/black industrial chevron blocks flanking the hatch
        for k in range(8):
            zz = FLOOR_L1_Z + 0.15 + k * 0.285
            mbm = bm_haz_y if (k % 2 == 0) else bm_haz_b
            add_box(mbm, (sx * 1.12, y_arm_out - 0.04, zz), (0.28, 0.09, 0.27))
        # Twin vertical recessed warm-amber LED airlock status columns
        add_box(bm_rib, (sx * 1.78, y_arm_out - 0.04, 1.96), (0.28, 0.14, 2.08))
        add_box(bm_led, (sx * 1.78, y_arm_out - 0.09, 1.96), (0.14, 0.06, 1.90))
    # Overhead chevron lintel arch bar above outer vault hatch
    add_box(bm_rib, (SAS_X, SAS_OUTER_Y - 0.14, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.16), (3.84, 0.44, 0.34))
    for k in range(9):
        xx = -1.12 + k * 0.28
        mbm = bm_haz_y if (k % 2 == 0) else bm_haz_b
        add_box(mbm, (xx, y_arm_out - 0.04, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.15), (0.26, 0.09, 0.24))

    # 3. Smooth Armored Exterior EVA Entry Ramp (`Y = -9.000 -> -7.450`, `Z = 0.000 -> 0.760 m`) + Flat Porch!
    #    Flat illuminated threshold porch (`Y in [-7.45, -7.10]`, `Z = 0.760 m`)
    add_box(bm_floor, (SAS_X, 0.5 * (SAS_PORCH_Y + SAS_OUTER_Y), 0.38), (3.60, abs(SAS_OUTER_Y - SAS_PORCH_Y) + 0.08, 0.76))
    #    Sloped solid ramp prism (`X in [-1.65, +1.65]`, `Y = -9.000 -> -7.450`, `Z = 0.000 -> 0.760 m`)
    r_prof = [(SAS_RAMP_FOOT_Y, 0.0), (SAS_PORCH_Y, 0.0), (SAS_PORCH_Y, FLOOR_L1_Z), (SAS_RAMP_FOOT_Y, 0.03)]
    vl_r = [bm_floor.verts.new(Vector((-1.65, py, pz))) for py, pz in r_prof]
    vr_r = [bm_floor.verts.new(Vector(( 1.65, py, pz))) for py, pz in r_prof]
    bm_floor.faces.new(list(reversed(vl_r)))
    bm_floor.faces.new(vr_r)
    for k in range(len(r_prof)):
        kn = (k + 1) % len(r_prof)
        bm_floor.faces.new((vl_r[k], vl_r[kn], vr_r[kn], vr_r[k]))
    # Side armored ramp curbs, brushed stainless handrails & glowing amber ramp edge guide strips (strictly >= -9.000 m!)
    for sx in (-1.0, 1.0):
        add_beam(bm_rib, Vector((sx * 1.76, SAS_RAMP_FOOT_Y + 0.16, 0.16)), Vector((sx * 1.76, SAS_PORCH_Y, FLOOR_L1_Z + 0.12)), 0.24, 0.24)
        add_box(bm_rib, (sx * 1.76, 0.5 * (SAS_RAMP_FOOT_Y + 0.04 + SAS_PORCH_Y), 0.18), (0.24, 1.48, 0.36))
        add_beam(bm_led, Vector((sx * 1.62, SAS_RAMP_FOOT_Y + 0.12, 0.10)), Vector((sx * 1.62, SAS_PORCH_Y - 0.04, FLOOR_L1_Z + 0.05)), 0.045, 0.045)
        # Stainless EVA handrail along ramp
        add_cylinder_segment(bm_steel, Vector((sx * 1.76, SAS_RAMP_FOOT_Y + 0.10, 0.15)), Vector((sx * 1.76, SAS_RAMP_FOOT_Y + 0.10, 1.02)), 0.028, 0.028, segs=8)
        add_cylinder_segment(bm_steel, Vector((sx * 1.76, SAS_PORCH_Y, FLOOR_L1_Z)), Vector((sx * 1.76, SAS_PORCH_Y, FLOOR_L1_Z + 0.96)), 0.028, 0.028, segs=8)
        add_cylinder_segment(bm_steel, Vector((sx * 1.76, SAS_RAMP_FOOT_Y + 0.10, 1.00)), Vector((sx * 1.76, SAS_PORCH_Y, FLOOR_L1_Z + 0.94)), 0.032, 0.032, segs=8)
    # Flush non-slip steel tactile traction cleats across ramp
    for st in range(6):
        fr = (st + 0.5) / 6.0
        yy = SAS_RAMP_FOOT_Y + fr * (SAS_PORCH_Y - SAS_RAMP_FOOT_Y)
        zz = 0.03 + fr * (FLOOR_L1_Z - 0.03)
        add_box(bm_steel, (SAS_X, yy, zz + 0.008), (2.96, 0.045, 0.016))
    add_box(bm_led, (SAS_X, SAS_RAMP_FOOT_Y + 0.02, 0.04), (3.00, 0.04, 0.04))

    # 4. ENCLOSED 2.40 m PRESSURIZED EVA SAS VESTIBULE INTERIOR (`X in [-1.90, +1.90], Y in [-7.10, -4.70], Z in [0.760, 3.220]`)
    #    - Grated dust-trap floor: solid walkable deck at Z=0.760 + dark sump recess + crisp brushed-steel grate bars!
    add_box(bm_floor, (SAS_X, ym_sas, FLOOR_L1_Z - 0.06), (3.80, sas_depth + 0.16, 0.12))
    add_box(bm_haz_b, (SAS_X, ym_sas, FLOOR_L1_Z + 0.002), (1.76, 1.66, 0.006))
    for k in range(11):
        gy = SAS_OUTER_Y + 0.42 + k * 0.155
        add_box(bm_steel, (SAS_X, gy, FLOOR_L1_Z + 0.008), (1.70, 0.038, 0.012))
    for gx in (-0.84, -0.28, 0.28, 0.84):
        add_box(bm_steel, (gx, ym_sas, FLOOR_L1_Z + 0.009), (0.04, 1.64, 0.012))
    # Brushed steel airlock thresholds at outer & inner portals
    add_box(bm_steel, (SAS_X, SAS_OUTER_Y, FLOOR_L1_Z - 0.002), (SAS_OUTER_W, 0.30, 0.016))
    add_box(bm_steel, (SAS_X, SAS_INNER_Y, FLOOR_L1_Z - 0.002), (SAS_INNER_W, 0.30, 0.016))

    #    - Clean luminous champagne-ivory interior SAS walls & ceiling (closed boxes -> 100% outward/inward DX12 safe!)
    add_box(bm_in_wall, (SAS_X, ym_sas, SAS_CEIL_Z + 0.06), (3.82, sas_depth + 0.08, 0.12))
    for sx in (-1.0, 1.0):
        add_box(bm_in_wall, (sx * 1.88, ym_sas, 0.5 * (FLOOR_L1_Z + SAS_CEIL_Z)), (0.06, sas_depth, SAS_CEIL_Z - FLOOR_L1_Z))
        add_box(bm_led, (sx * 1.82, ym_sas, FLOOR_L1_Z + 0.05), (0.04, sas_depth - 0.26, 0.05))

    #    - TWIN RECESSED EVA SUIT LOCKERS (West wall `X = -1.68`, East wall `X = +1.68`, tucked cleanly clear of central `2.50 m` aisle!)
    for sx in (-1.0, 1.0):
        lx = sx * 1.64
        # Recessed armored locker frame with 2 vertical suit bays (Y = -6.30 and Y = -5.45)
        add_box(bm_rib, (lx, -5.88, 1.92), (0.42, 1.72, 2.28))
        for bay_y in (-6.30, -5.46):
            # Inner clean niche back + helmet shelf + hanging steel suit bar + oxygen umbilical coil
            add_box(bm_srv, (lx - sx * 0.19, bay_y, 1.92), (0.04, 0.68, 2.02))
            add_box(bm_steel, (lx - sx * 0.10, bay_y, 2.52), (0.24, 0.68, 0.03))
            add_cylinder_segment(bm_steel, Vector((lx - sx * 0.08, bay_y - 0.30, 2.26)), Vector((lx - sx * 0.08, bay_y + 0.30, 2.26)), 0.016, 0.016, segs=8)
            # Helmet visor sphere-box silhouette & backpack PLSS unit resting neatly on shelf!
            add_box(bm_in_wall, (lx - sx * 0.08, bay_y, 2.70), (0.24, 0.26, 0.28))
            add_box(bm_mli, (lx - sx * 0.19, bay_y, 2.70), (0.04, 0.20, 0.16))  # Gold EVA sun visor!
            # Vertical amber cabinet accent light strip
            add_box(bm_in_led, (lx - sx * 0.21, bay_y, 2.94), (0.03, 0.56, 0.03))

    #    - O2 EQUALIZATION MANIFOLD & GAS CYLINDERS (North-East inner corner of SAS: X = +1.42, Y = -4.92)
    for ox in (1.28, 1.54):
        add_cylinder_segment(bm_steel, Vector((ox, -4.96, FLOOR_L1_Z + 0.06)), Vector((ox, -4.96, FLOOR_L1_Z + 1.56)), 0.105, 0.105, segs=12)
        add_cylinder_segment(bm_mli, Vector((ox, -4.96, FLOOR_L1_Z + 1.56)), Vector((ox, -4.96, FLOOR_L1_Z + 1.72)), 0.095, 0.04, segs=12)
    add_cylinder_segment(bm_steel, Vector((1.20, -4.96, FLOOR_L1_Z + 1.74)), Vector((1.62, -4.96, FLOOR_L1_Z + 1.74)), 0.032, 0.032, segs=10)
    add_box(bm_cyan, (1.41, -5.06, FLOOR_L1_Z + 1.74), (0.14, 0.04, 0.10))  # Glowing O2 gauge!

    #    - GLOWING CYAN/AMBER PRESSURE CYCLE STATUS DISPLAY (North-West inner SAS wall: X = -1.42, Y = -4.88, facing -Y!)
    add_box(bm_rib, (-1.42, -4.86, 2.02), (0.76, 0.10, 0.52))
    add_uv_quad(
        bm_sas_scr,
        Vector((-1.75, -4.92, 1.80)), Vector((-1.09, -4.92, 1.80)),
        Vector((-1.09, -4.92, 2.24)), Vector((-1.75, -4.92, 2.24)),
        target_n=Vector((0.0, -1.0, 0.0)),
    )
    add_box(bm_cyan, (-1.42, -4.91, 2.34), (0.64, 0.04, 0.05))  # Interlock ready bar!

    #    - OVERHEAD STAINLESS AIR-SHOWER NOZZLE RING (`X = 0.0, Y = -5.90, Z = 3.12 m`)
    add_ring_tube(bm_steel, Vector((SAS_X, ym_sas, SAS_CEIL_Z - 0.09)), Z_AXIS, 0.62, 0.78, 0.10, segs=16)
    add_ring_tube(bm_cyan, Vector((SAS_X, ym_sas, SAS_CEIL_Z - 0.14)), Z_AXIS, 0.66, 0.74, 0.03, segs=16)
    add_box(bm_in_led, (SAS_X, ym_sas, SAS_CEIL_Z - 0.03), (0.85, 0.85, 0.04))

    #    - INNER SAS BULKHEAD WALL (`Y = -4.700 m`) with enclosed sliding door pocket along `+X` (`X = +1.00 .. +3.35`)!
    add_box(bm_in_wall, (-1.50, SAS_INNER_Y, 2.02), (0.98, 0.28, 2.52))
    add_box(bm_in_wall, ( 2.22, SAS_INNER_Y, 2.02), (2.44, 0.30, 2.52))  # Enclosed pocket for `habtower_airlock_inner`!
    add_box(bm_in_wall, ( 0.40, SAS_INNER_Y, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.22), (4.80, 0.32, 0.44))
    add_box(bm_rib, (SAS_X, SAS_INNER_Y, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.05), (SAS_INNER_W + 0.24, 0.36, 0.10))
    add_box(bm_led, (SAS_X, SAS_INNER_Y + 0.19, FLOOR_L1_Z + DOOR_HEIGHT_M + 0.14), (SAS_INNER_W * 0.86, 0.04, 0.06))
    for k in range(7):
        zz = FLOOR_L1_Z + 0.17 + k * 0.31
        mbm = bm_haz_y if (k % 2 == 0) else bm_haz_b
        for sx in (-1.0, 1.0):
            add_box(mbm, (sx * (SAS_INNER_W * 0.5 + 0.07), SAS_INNER_Y + 0.16, zz), (0.12, 0.06, 0.28))

    # =========================================================================
    # C. FOUR INTERACTIVE `CITYDOR1` ARMORED DOORS (`interactive_doors.py`)
    # =========================================================================
    door_records = []

    def export_door(
        door_id: str,
        p0: Vector,
        p1: Vector,
        z_bot: float,
        z_top: float,
        out_n: Vector,
        kind: str,
        pivot: Vector,
        closed_yaw_rad: float,
        swing_deg: float = 0.0,
        slide_vec=(0.0, 0.0, 0.0),
        has_wheel: bool = False,
        has_glass: bool = True,
        sky_vis: float = 0.70,
        warm_lamp: float = 0.65,
    ):
        bm_d_rib = bmesh.new()
        bm_d_st = bmesh.new()
        bm_d_hy = bmesh.new()
        bm_d_hb = bmesh.new()
        bm_d_gl = bmesh.new()

        chord = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
        w = chord.length
        u = chord.normalized()
        n = Vector((out_n.x, out_n.y, 0.0)).normalized()
        h = z_top - z_bot
        mid_xy = 0.5 * (Vector((p0.x, p0.y, 0.0)) + Vector((p1.x, p1.y, 0.0)))
        rot = Matrix(((u.x, n.x, 0, 0), (u.y, n.y, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
        thick = 0.14 if has_wheel else 0.10

        if has_glass:
            stile_w, bot_h, top_h = 0.30, 0.90, 0.28
            add_box(bm_d_rib, Vector((p0.x, p0.y, z_bot + 0.5 * h)) + u * (stile_w * 0.5), (stile_w, thick, h - 0.02), rot=rot)
            add_box(bm_d_rib, Vector((p1.x, p1.y, z_bot + 0.5 * h)) - u * (stile_w * 0.5), (stile_w, thick, h - 0.02), rot=rot)
            add_box(bm_d_rib, Vector((mid_xy.x, mid_xy.y, z_bot + bot_h * 0.5 + 0.01)), (w - 2 * stile_w + 0.02, thick, bot_h), rot=rot)
            add_box(bm_d_rib, Vector((mid_xy.x, mid_xy.y, z_top - top_h * 0.5 - 0.01)), (w - 2 * stile_w + 0.02, thick, top_h), rot=rot)
            for s_n in (-1.0, 1.0):
                add_box(bm_d_hy, Vector((mid_xy.x, mid_xy.y, z_bot + 0.22)) + n * (s_n * (thick * 0.5 + 0.008)), (w - 0.24, 0.016, 0.10), rot=rot)
            g0 = Vector((p0.x, p0.y, z_bot + bot_h)) + u * (stile_w - 0.01)
            g1 = Vector((p1.x, p1.y, z_bot + bot_h)) - u * (stile_w - 0.01)
            gh = h - bot_h - top_h
            bm_d_gl.faces.new((
                bm_d_gl.verts.new(g0),
                bm_d_gl.verts.new(g1),
                bm_d_gl.verts.new(g1 + Z_AXIS * gh),
                bm_d_gl.verts.new(g0 + Z_AXIS * gh),
            ))
        else:
            add_box(bm_d_rib, Vector((mid_xy.x, mid_xy.y, z_bot + 0.5 * h)), (w - 0.02, thick, h - 0.02), rot=rot)
            add_box(bm_d_st, Vector((mid_xy.x, mid_xy.y, z_bot + 0.5 * h)) + n * (thick * 0.5 + 0.018), (w - 0.24, 0.036, 0.11), rot=rot)
            add_box(bm_d_st, Vector((mid_xy.x, mid_xy.y, z_bot + 0.5 * h)) + n * (thick * 0.5 + 0.018), (0.11, 0.036, h - 0.26), rot=rot)
            for zs in (z_bot + 0.14, z_top - 0.14):
                add_box(bm_d_hb, Vector((mid_xy.x, mid_xy.y, zs)) + n * (thick * 0.5 + 0.012), (w - 0.12, 0.024, 0.10), rot=rot)

        if has_wheel:
            wc = Vector((mid_xy.x, mid_xy.y, z_bot + DOOR_HANDLE_H + 0.12))
            for s_n in (-1.0, 1.0):
                p_hub = wc + n * (s_n * (thick * 0.5 + 0.06))
                add_cylinder_segment(bm_d_st, wc + n * (s_n * thick * 0.45), p_hub + n * (s_n * 0.04), 0.11, 0.09, segs=12)
                add_ring_tube(bm_d_st, p_hub, n, 0.25, 0.33, 0.05, segs=16)
                for sp in range(4):
                    ang = sp * math.pi * 0.5 + math.pi * 0.25
                    d_sp = u * math.cos(ang) + Z_AXIS * math.sin(ang)
                    add_cylinder_segment(bm_d_st, p_hub, p_hub + d_sp * 0.28, 0.022, 0.022, segs=8)

        hp = Vector((p0.x, p0.y, z_bot + DOOR_HANDLE_H)) + u * 0.18
        for s_n in (-1.0, 1.0):
            off = n * (s_n * (thick * 0.5 + 0.055))
            add_box(bm_d_st, hp + off, (0.026, 0.026, 0.50), rot=rot)
            for dz in (-0.19, 0.19):
                add_box(bm_d_st, hp + n * (s_n * (thick * 0.5 + 0.026)) + Z_AXIS * dz, (0.022, 0.056, 0.022), rot=rot)

        parts = [
            ("armor", bm_d_rib, mats["armor_rib"], True, 35.0, 0.5),
            ("steel", bm_d_st, mats["satin_steel"], True, 35.0, 0.8),
            ("haz_y", bm_d_hy, mats["hazard_yellow"], False, 35.0, 0.5),
            ("haz_b", bm_d_hb, mats["hazard_black"], False, 35.0, 0.5),
            ("glass", bm_d_gl, mats["glass"], False, 35.0, 1.0),
        ]
        glb_path, glb_sha = interactive_doors.export_door_glb(
            out_dir, door_id, parts, pivot, closed_yaw_rad, hst.link_mesh,
        )
        door_records.append({
            "id": door_id,
            "kind": kind,
            "glb": str(glb_path),
            "glb_sha256": glb_sha,
            "pivot": [round(float(v), 4) for v in pivot],
            "closed_yaw_deg": round(math.degrees(closed_yaw_rad), 3),
            "swing_deg": round(float(swing_deg), 3),
            "slide": [round(float(v), 4) for v in slide_vec],
            "barrier": [
                [round(float(p0.x), 4), round(float(p0.y), 4)],
                [round(float(p1.x), 4), round(float(p1.y), 4)],
            ],
            "z_range": [round(float(z_bot), 4), round(float(z_top), 4)],
            "interact_radius": 2.8,
            "initial_open": False,
            "sky_vis": sky_vis,
            "warm_lamp": warm_lamp,
            "ao": 0.86,
        })

    # 1. `habtower_airlock_outer`: Armored spoked vault hatch at Y = -7.100, swings -90 deg inward!
    export_door(
        "habtower_airlock_outer",
        p0=Vector((-SAS_OUTER_W * 0.5, SAS_OUTER_Y, 0.0)),
        p1=Vector(( SAS_OUTER_W * 0.5, SAS_OUTER_Y, 0.0)),
        z_bot=FLOOR_L1_Z,
        z_top=FLOOR_L1_Z + DOOR_HEIGHT_M,
        out_n=Vector((0.0, -1.0, 0.0)),
        kind="hinged",
        pivot=Vector((SAS_OUTER_W * 0.5, SAS_OUTER_Y, FLOOR_L1_Z)),
        closed_yaw_rad=math.pi,
        swing_deg=-90.0,
        has_wheel=True,
        has_glass=False,
        sky_vis=0.90,
        warm_lamp=0.32,
    )

    # 2. `habtower_airlock_inner`: Glazed sliding pressure door at Y = -4.700, slides +2.10 m along +X!
    export_door(
        "habtower_airlock_inner",
        p0=Vector((-SAS_INNER_W * 0.5, SAS_INNER_Y, 0.0)),
        p1=Vector(( SAS_INNER_W * 0.5, SAS_INNER_Y, 0.0)),
        z_bot=FLOOR_L1_Z,
        z_top=FLOOR_L1_Z + DOOR_HEIGHT_M,
        out_n=Vector((0.0, -1.0, 0.0)),
        kind="sliding",
        pivot=Vector((-SAS_INNER_W * 0.5, SAS_INNER_Y, FLOOR_L1_Z)),
        closed_yaw_rad=0.0,
        slide_vec=(2.10, 0.0, 0.0),
        has_wheel=False,
        has_glass=True,
        sky_vis=0.35,
        warm_lamp=0.88,
    )

    # 3. `collar_west_door`: Recessed sliding blast door at X = -9.550, slides +2.30 m along +Y!
    export_door(
        "collar_west_door",
        p0=Vector((-COLLAR_DOOR_X, COLLAR_Y - COLLAR_PASS_W * 0.5, 0.0)),
        p1=Vector((-COLLAR_DOOR_X, COLLAR_Y + COLLAR_PASS_W * 0.5, 0.0)),
        z_bot=FLOOR_L1_Z,
        z_top=FLOOR_L1_Z + COLLAR_DOOR_H,
        out_n=Vector((-1.0, 0.0, 0.0)),
        kind="sliding",
        pivot=Vector((-COLLAR_DOOR_X, COLLAR_Y - COLLAR_PASS_W * 0.5, FLOOR_L1_Z)),
        closed_yaw_rad=math.pi * 0.5,
        slide_vec=(0.0, 2.30, 0.0),
        has_wheel=False,
        has_glass=True,
        sky_vis=0.22,
        warm_lamp=0.90,
    )

    # 4. `collar_east_door`: Recessed sliding blast door at X = +9.550, slides +2.30 m along +Y!
    export_door(
        "collar_east_door",
        p0=Vector((COLLAR_DOOR_X, COLLAR_Y - COLLAR_PASS_W * 0.5, 0.0)),
        p1=Vector((COLLAR_DOOR_X, COLLAR_Y + COLLAR_PASS_W * 0.5, 0.0)),
        z_bot=FLOOR_L1_Z,
        z_top=FLOOR_L1_Z + COLLAR_DOOR_H,
        out_n=Vector((1.0, 0.0, 0.0)),
        kind="sliding",
        pivot=Vector((COLLAR_DOOR_X, COLLAR_Y - COLLAR_PASS_W * 0.5, FLOOR_L1_Z)),
        closed_yaw_rad=math.pi * 0.5,
        slide_vec=(0.0, 2.30, 0.0),
        has_wheel=False,
        has_glass=True,
        sky_vis=0.22,
        warm_lamp=0.90,
    )

    for b in (bm_rib, bm_steel, bm_mli, bm_haz_y, bm_haz_b, bm_led, bm_in_led, bm_cyan, bm_srv, bm_in_wall, bm_floor):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("collars_and_sas_armor", bm_rib, mats["armor_rib"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("collars_and_sas_steel", bm_steel, mats["satin_steel"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("sas_gold_mli_accents", bm_mli, mats["gold_mli"], smooth=False, uv_scale=0.70),
        hst.link_mesh("sas_hazard_yellow", bm_haz_y, mats["hazard_yellow"], smooth=False, uv_scale=0.50),
        hst.link_mesh("sas_hazard_black", bm_haz_b, mats["hazard_black"], smooth=False, uv_scale=0.50),
        hst.link_mesh("collars_and_sas_amber_leds", bm_led, mats["amber_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_interior_leds", bm_in_led, mats["interior_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_cyan_leds", bm_cyan, mats["cyan_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_eva_lockers", bm_srv, mats["service"], smooth=False, uv_scale=0.80),
        hst.link_mesh("sas_pressure_screen", bm_sas_scr, mats["sas_screen"], smooth=False, auto_uv=False),
        hst.link_mesh("sas_and_collar_liner", bm_in_wall, mats["interior_wall"], smooth=False, uv_scale=0.35),
        hst.link_mesh("collars_and_sas_deck", bm_floor, mats["deck_floor"], smooth=False, uv_scale=0.40),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 4: Strictly Planar Pressurized Viewports & Tier 3 Skylights
#          (`arch_glass`, max_warp_mm == 0.0000 mm!) + Heavy Armored Shrouds
# ---------------------------------------------------------------------------
def build_planar_viewports_and_skylights(mats, stations, rings, openings):
    bm_glass = bmesh.new()
    bm_frame = bmesh.new()
    bm_steel = bmesh.new()

    def ring_index(z_target):
        return min(range(len(rings)), key=lambda idx: abs(rings[idx][0] - z_target))

    for op_s, op_lo, op_hi, oz0, oz1, tag, is_win in openings:
        if not is_win:
            continue
        j0 = ring_index(oz0)
        j1 = ring_index(oz1)
        z0, hx0, ys0, yn0, ch0, wt0 = rings[j0]
        z1, hx1, ys1, yn1, ch1, wt1 = rings[j1]

        # Mid-wall plane inset cleanly halfway into the double-walled armor shell -> 0.0000 mm warp!
        def wall_pt(coord, z, hx, ys, yn, wt):
            ins = wt * 0.48
            if op_s == "S":
                return Vector((coord, ys + ins, z))
            if op_s == "N":
                return Vector((coord, yn - ins, z))
            if op_s == "E":
                return Vector((hx - ins, coord, z))
            return Vector((-hx + ins, coord, z))

        p00 = wall_pt(op_lo, z0, hx0, ys0, yn0, wt0)
        p10 = wall_pt(op_hi, z0, hx0, ys0, yn0, wt0)
        p11 = wall_pt(op_hi, z1, hx1, ys1, yn1, wt1)
        p01 = wall_pt(op_lo, z1, hx1, ys1, yn1, wt1)

        out_dir = {"S": Vector((0, -1, 0)), "N": Vector((0, 1, 0)), "E": Vector((1, 0, 0)), "W": Vector((-1, 0, 0))}[op_s]
        if "sky" in tag:
            out_dir = (out_dir + Vector((0, 0, 1.35))).normalized()

        # Verify planarity analytically & add clean architectural glazing quad
        add_oriented_quad(bm_glass, p00, p10, p11, p01, out_dir)

        # Heavy beveled gunmetal viewport bezel frame + vertical mullions + overhanging armor visor brow!
        frame_d = 0.24
        frame_w = 0.12
        add_beam(bm_frame, p00, p10, frame_d, frame_w, up=Z_AXIS)
        add_beam(bm_frame, p01, p11, frame_d, frame_w, up=Z_AXIS)
        add_beam(bm_frame, p00, p01, frame_d, frame_w, up=out_dir)
        add_beam(bm_frame, p10, p11, frame_d, frame_w, up=out_dir)

        # Overhanging armored exterior sun-visor hood on vertical viewports (Direction B signature!)
        if "sky" not in tag:
            brow_off = out_dir * (wt1 * 0.55 + 0.16)
            add_beam(bm_frame, p01 + brow_off, p11 + brow_off, 0.34, 0.13, up=Z_AXIS)
            add_beam(bm_steel, p00 + out_dir * (wt0 * 0.48 + 0.04), p10 + out_dir * (wt0 * 0.48 + 0.04), 0.12, 0.05, up=Z_AXIS)

        # Clean intermediate structural mullions for spans > 2.4 m
        span = (p10 - p00).length
        n_div = 3 if span >= 4.0 else (2 if span >= 2.6 else 1)
        for k in range(1, n_div):
            fr = k / float(n_div)
            m0 = p00.lerp(p10, fr)
            m1 = p01.lerp(p11, fr)
            add_beam(bm_frame, m0, m1, 0.14, 0.08, up=out_dir)
            add_beam(bm_steel, m0 + out_dir * 0.05, m1 + out_dir * 0.05, 0.04, 0.04, up=out_dir)

    bmesh.ops.recalc_face_normals(bm_frame, faces=bm_frame.faces)
    bmesh.ops.recalc_face_normals(bm_steel, faces=bm_steel.faces)
    return [
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.50),
        hst.link_mesh("viewport_armor_frames", bm_frame, mats["armor_rib"], smooth=False, uv_scale=0.50),
        hst.link_mesh("viewport_steel_mullions", bm_steel, mats["satin_steel"], smooth=False, uv_scale=0.60),
    ]


# ---------------------------------------------------------------------------
# Stage 5: 3 Walkable Pressurized Interior Storeys + Wide Switchback Staircase
#          (100% Verified DX12 Downward Ceilings, Upward Floors, Inward Walls!)
# ---------------------------------------------------------------------------
def octagon_inner_poly(hx, ys, yn, ch, inset=0.0):
    hx_i = hx - inset
    ys_i = ys + inset
    yn_i = yn - inset
    ch_i = max(0.60, ch - inset * 0.42)
    return [
        (-hx_i + ch_i, ys_i), (hx_i - ch_i, ys_i), (hx_i, ys_i + ch_i), (hx_i, yn_i - ch_i),
        (hx_i - ch_i, yn_i), (-hx_i + ch_i, yn_i), (-hx_i, yn_i - ch_i), (-hx_i, ys_i + ch_i),
    ]


def add_floor_with_stair_cutout(bm: bmesh.types.BMesh, hx, ys, yn, ch, z_top: float, z_bot: float, cut_stair: bool = False):
    """Build clean closed floor slab boxes with 100% upward top faces (`nz = +1.0`) and exact stairwell cutout."""
    # Exact bounding rectangle of the chamfered interior (cut cleanly around corners with corner wedges)
    # Using exact non-overlapping rectangular strips + corner triangular fills around the stairwell cutout!
    sx0, sx1 = STAIR_X0, STAIR_LAND_X1   # 1.85 .. 7.55
    sy0, sy1 = STAIR_Y_A0, STAIR_Y_B1    # 2.15 .. 5.35

    def add_slab_rect(x0, x1, y0, y1):
        if x1 - x0 < 0.02 or y1 - y0 < 0.02:
            return
        # Clip cleanly against the 4 octagonal 45-deg corners by constructing polygon and extruding!
        # Corner half-planes:
        #   SE: (x - (hx - ch)) - (y - ys) <= ch  =>  x - y <= hx - ys - ch
        #   NE: x + y <= hx + yn - ch
        #   NW: -x + y <= hx + yn - ch
        #   SW: -x - y <= hx - ys - ch
        poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        clips = [
            ( 1.0, -1.0, hx - ys - ch),
            ( 1.0,  1.0, hx + yn - ch),
            (-1.0,  1.0, hx + yn - ch),
            (-1.0, -1.0, hx - ys - ch),
        ]
        for a, b, c in clips:
            if not poly:
                break
            out = []
            for k in range(len(poly)):
                p = poly[k]
                q = poly[(k + 1) % len(poly)]
                vp = a * p[0] + b * p[1] - c
                vq = a * q[0] + b * q[1] - c
                if vp <= 1e-5:
                    out.append(p)
                if (vp <= 1e-5) != (vq <= 1e-5):
                    t = vp / (vp - vq)
                    out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
            poly = out
        if len(poly) >= 3:
            add_prism_xy(bm, poly, z_bot, z_top)

    if not cut_stair:
        add_slab_rect(-hx, hx, ys, yn)
    else:
        # 4 non-overlapping regions cleanly surrounding the stairwell opening `X in [1.85, 7.55], Y in [2.15, 5.35]`!
        add_slab_rect(-hx, sx0, ys, yn)         # Entire West + Central floor (`X <= 1.85`)
        add_slab_rect(sx0, hx, ys, sy0)         # South-East floor (`X >= 1.85, Y <= 2.15`)
        add_slab_rect(sx1, hx, sy0, yn)         # Narrow East strip (`X >= 7.55, Y >= 2.15`)
        add_slab_rect(sx0, sx1, sy1, yn)        # Narrow North strip (`X in [1.85, 7.55], Y >= 5.35`)


def add_ceiling_plane_with_cutout(bm: bmesh.types.BMesh, hx, ys, yn, ch, z_ceil: float, cut_stair: bool = False):
    """Build explicit 100% DOWNWARD-FACING (`nz = -1.0`) ceiling sheet for Moon 1 DX12 (ZERO backface culling!)."""
    sx0, sx1 = STAIR_X0, STAIR_LAND_X1
    sy0, sy1 = STAIR_Y_A0, STAIR_Y_B1

    def add_ceil_rect(x0, x1, y0, y1):
        if x1 - x0 < 0.02 or y1 - y0 < 0.02:
            return
        poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        clips = [
            ( 1.0, -1.0, hx - ys - ch),
            ( 1.0,  1.0, hx + yn - ch),
            (-1.0,  1.0, hx + yn - ch),
            (-1.0, -1.0, hx - ys - ch),
        ]
        for a, b, c in clips:
            if not poly:
                break
            out = []
            for k in range(len(poly)):
                p = poly[k]
                q = poly[(k + 1) % len(poly)]
                vp = a * p[0] + b * p[1] - c
                vq = a * q[0] + b * q[1] - c
                if vp <= 1e-5:
                    out.append(p)
                if (vp <= 1e-5) != (vq <= 1e-5):
                    t = vp / (vp - vq)
                    out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
            poly = out
        if len(poly) >= 3:
            area = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))
            # For downward normal (-Z), vertices must be CW when viewed from +Z (negative signed area)!
            pts = list(reversed(poly)) if area > 0 else list(poly)
            vs = [bm.verts.new(Vector((px, py, z_ceil))) for px, py in pts]
            bm.faces.new(vs)

    if not cut_stair:
        add_ceil_rect(-hx, hx, ys, yn)
    else:
        add_ceil_rect(-hx, sx0, ys, yn)
        add_ceil_rect(sx0, hx, ys, sy0)
        add_ceil_rect(sx1, hx, sy0, yn)
        add_ceil_rect(sx0, sx1, sy1, yn)


def add_inward_wall_liner_for_tier(bm_wall: bmesh.types.BMesh, stations, rings, is_open, j_start: int, j_end: int):
    """Build explicit 100% INWARD-FACING interior wall liner inset 5.5 cm inside the armor shell!

    NEVER calls blind `recalc_face_normals`: every single quad is oriented explicitly inward
    toward the room center `(0, 0.5, z)` for 100% DX12 visibility & rich Moon 1 GI!
    """
    n_p = len(stations)
    inset_extra = 0.055
    for i in range(n_p):
        inext = (i + 1) % n_p
        for j in range(j_start, j_end):
            if is_open[i][j]:
                continue
            z0, hx0, ys0, yn0, ch0, wt0 = rings[j]
            z1, hx1, ys1, yn1, ch1, wt1 = rings[j + 1]
            p00 = Vector((*eval_station_xy(*stations[i],     hx0 - wt0 - inset_extra, ys0 + wt0 + inset_extra, yn0 - wt0 - inset_extra, max(0.65, ch0 - (wt0 + inset_extra) * 0.42)), z0))
            p10 = Vector((*eval_station_xy(*stations[inext], hx0 - wt0 - inset_extra, ys0 + wt0 + inset_extra, yn0 - wt0 - inset_extra, max(0.65, ch0 - (wt0 + inset_extra) * 0.42)), z0))
            p11 = Vector((*eval_station_xy(*stations[inext], hx1 - wt1 - inset_extra, ys1 + wt1 + inset_extra, yn1 - wt1 - inset_extra, max(0.65, ch1 - (wt1 + inset_extra) * 0.42)), z1))
            p01 = Vector((*eval_station_xy(*stations[i],     hx1 - wt1 - inset_extra, ys1 + wt1 + inset_extra, yn1 - wt1 - inset_extra, max(0.65, ch1 - (wt1 + inset_extra) * 0.42)), z1))
            center = 0.25 * (p00 + p10 + p11 + p01)
            inward = Vector((-center.x, 0.50 - center.y, 0.0))
            if inward.length < 1e-4:
                inward = Vector((0.0, 0.0, -1.0))
            else:
                inward.normalize()
            add_oriented_quad(bm_wall, p00, p10, p11, p01, inward)


def build_three_level_interiors_and_staircase(mats, stations, rings, is_open):
    bm_f1 = bmesh.new()
    bm_f2 = bmesh.new()
    bm_f3 = bmesh.new()
    bm_inlay = bmesh.new()
    bm_c1 = bmesh.new()
    bm_c2 = bmesh.new()
    bm_c3 = bmesh.new()
    bm_w1 = bmesh.new()
    bm_w2 = bmesh.new()
    bm_w3 = bmesh.new()

    bm_rib = bmesh.new()
    bm_steel = bmesh.new()
    bm_oak = bmesh.new()
    bm_soil = bmesh.new()
    bm_srv = bmesh.new()
    bm_scr = bmesh.new()
    bm_led_a = bmesh.new()
    bm_led_w = bmesh.new()
    bm_led_c = bmesh.new()
    bm_glass_int = bmesh.new()

    # =========================================================================
    # 1. FLOOR SLABS & 100% DOWNWARD CEILING LINERS + INWARD WALL LINERS
    # =========================================================================
    # Level 1 (`Z = 0.760`, ceiling `5.060` with stairwell cutout!)
    add_floor_with_stair_cutout(bm_f1, T1_HX - HULL_T1_WALL, T1_YS + HULL_T1_WALL, T1_YN - HULL_T1_WALL, T1_CH - 0.18, FLOOR_L1_Z, 0.000, cut_stair=False)
    add_ceiling_plane_with_cutout(bm_c1, T1_HX - HULL_T1_WALL - 0.04, T1_YS + HULL_T1_WALL + 0.04, T1_YN - HULL_T1_WALL - 0.04, T1_CH - 0.20, CEIL_L1_Z, cut_stair=True)
    add_inward_wall_liner_for_tier(bm_w1, stations, rings, is_open, 1, 7)

    # Level 2 (`Z = 5.400`, ceiling `9.860`, BOTH floor & ceiling have stairwell cutout!)
    add_floor_with_stair_cutout(bm_f2, T2_HX - HULL_T2_WALL, T2_YS + HULL_T2_WALL, T2_YN - HULL_T2_WALL, T2_CH - 0.18, FLOOR_L2_Z, CEIL_L1_Z + 0.02, cut_stair=True)
    add_ceiling_plane_with_cutout(bm_c2, T2_HX - HULL_T2_WALL - 0.04, T2_YS + HULL_T2_WALL + 0.04, T2_YN - HULL_T2_WALL - 0.04, T2_CH - 0.20, CEIL_L2_Z, cut_stair=True)
    add_inward_wall_liner_for_tier(bm_w2, stations, rings, is_open, 8, 11)

    # Level 3 (`Z = 10.200`, honey-oak lounge floor with stairwell cutout + vaulted skylight ceiling!)
    add_floor_with_stair_cutout(bm_f3, T3_HX - HULL_T3_WALL, T3_YS + HULL_T3_WALL, T3_YN - HULL_T3_WALL, T3_CH - 0.16, FLOOR_L3_Z, CEIL_L2_Z + 0.02, cut_stair=True)
    add_inward_wall_liner_for_tier(bm_w3, stations, rings, is_open, 12, 15)

    # Level 3 Vaulted Skylight Ceiling (`Z = 14.35..15.85` sloped solid panels between skylights + flat central dorsal cap!)
    # Every single face explicitly oriented DOWNWARD (`nz < 0`)!
    n_p = len(stations)
    ins3 = 0.06
    for i in range(n_p):
        inext = (i + 1) % n_p
        for j in (15, 16, 17):
            if is_open[i][j]:
                continue
            z0, hx0, ys0, yn0, ch0, wt0 = rings[j]
            z1, hx1, ys1, yn1, ch1, wt1 = rings[j + 1]
            p00 = Vector((*eval_station_xy(*stations[i],     hx0 - wt0 - ins3, ys0 + wt0 + ins3, yn0 - wt0 - ins3, max(0.55, ch0 - (wt0 + ins3) * 0.42)), z0 - 0.04))
            p10 = Vector((*eval_station_xy(*stations[inext], hx0 - wt0 - ins3, ys0 + wt0 + ins3, yn0 - wt0 - ins3, max(0.55, ch0 - (wt0 + ins3) * 0.42)), z0 - 0.04))
            p11 = Vector((*eval_station_xy(*stations[inext], hx1 - wt1 - ins3, ys1 + wt1 + ins3, yn1 - wt1 - ins3, max(0.55, ch1 - (wt1 + ins3) * 0.42)), z1 - 0.14))
            p01 = Vector((*eval_station_xy(*stations[i],     hx1 - wt1 - ins3, ys1 + wt1 + ins3, yn1 - wt1 - ins3, max(0.55, ch1 - (wt1 + ins3) * 0.42)), z1 - 0.14))
            add_oriented_quad(bm_c3, p00, p10, p11, p01, Vector((0.0, 0.0, -1.0)))
    # Top vaulted ceiling cap closing ring 18 cleanly downward (`Z = 15.65 -> 15.85`)
    z_top_r, hx_t, ys_t, yn_t, ch_t, wt_t = rings[18]
    cy_t3 = 0.5 * (T3_YS + T3_YN)
    apex_c3 = Vector((0.0, cy_t3, CEIL_L3_RIDGE_Z + 0.12))
    ring_c3 = [
        Vector((*eval_station_xy(*stations[i], hx_t - wt_t - ins3, ys_t + wt_t + ins3, yn_t - wt_t - ins3, max(0.55, ch_t - (wt_t + ins3) * 0.42)), z_top_r - 0.38))
        for i in range(n_p)
    ]
    for i in range(n_p):
        inext = (i + 1) % n_p
        p0, p1, p2 = ring_c3[i], ring_c3[inext], apex_c3
        n = (p1 - p0).cross(p2 - p0)
        vs = [bm_c3.verts.new(p) for p in ((p0, p2, p1) if n.z > 0 else (p0, p1, p2))]
        bm_c3.faces.new(vs)

    # Flush light terrazzo walkway inlays on Level 1 street spine (disjoint single-sided +Z quads, hidden during bake!)
    # East-West street spine (`X in [-8.65, +8.65], Y in [-1.05, +1.05]`) + South SAS arrival spine (`X in [-1.00, +1.00], Y in [-4.55, -1.05]`)
    add_oriented_quad(
        bm_inlay,
        Vector((-8.60, -1.02, FLOOR_L1_Z + 0.005)), Vector((8.60, -1.02, FLOOR_L1_Z + 0.005)),
        Vector(( 8.60,  1.02, FLOOR_L1_Z + 0.005)), Vector((-8.60,  1.02, FLOOR_L1_Z + 0.005)),
        Z_AXIS,
    )
    add_oriented_quad(
        bm_inlay,
        Vector((-0.98, -4.52, FLOOR_L1_Z + 0.005)), Vector((0.98, -4.52, FLOOR_L1_Z + 0.005)),
        Vector(( 0.98, -1.04, FLOOR_L1_Z + 0.005)), Vector((-0.98, -1.04, FLOOR_L1_Z + 0.005)),
        Z_AXIS,
    )
    # Recessed amber floor guide strips framing the Level 1 pressurized street spine!
    for sy in (-1.12, 1.12):
        add_box(bm_led_a, (-4.90, sy, FLOOR_L1_Z + 0.012), (7.10, 0.045, 0.022))
        add_box(bm_led_a, ( 4.90, sy, FLOOR_L1_Z + 0.012), (7.10, 0.045, 0.022))

    # =========================================================================
    # 2. WIDE ILLUMINATED STEEL & OAK SWITCHBACK STAIRCASE (L1 -> L2 -> L3)
    #    Clear width = 1.50 m (>= 1.40 m), max riser = 0.160 m (<= 0.165 m)!
    # =========================================================================
    def build_stair_flight(x_start, x_end, y0, y1, z_start, z_end, n_steps=15):
        ym = 0.5 * (y0 + y1)
        w = y1 - y0
        dz = (z_end - z_start) / n_steps
        dx = (x_end - x_start) / n_steps
        # Twin angled dark-steel structural box stringers flanking the treads
        for sy in (y0 + 0.05, y1 - 0.05):
            add_beam(bm_rib, Vector((x_start, sy, z_start - 0.10)), Vector((x_end, sy, z_end - 0.10)), 0.10, 0.24)
            # Sleek brushed-steel inclined handrail (`0.96 m` above pitch line) + 3 stanchion posts!
            add_cylinder_segment(bm_steel, Vector((x_start, sy, z_start + 0.96)), Vector((x_end, sy, z_end + 0.96)), 0.026, 0.026, segs=8)
            for fk in (0.05, 0.50, 0.95):
                px = x_start + fk * (x_end - x_start)
                pz = z_start + fk * (z_end - z_start)
                add_box(bm_steel, (px, sy, pz + 0.48), (0.045, 0.045, 0.96))
            # Strictly planar inclined glass side balustrade pane!
            g_n = Vector((0.0, -1.0 if sy < ym else 1.0, 0.0))
            add_oriented_quad(
                bm_glass_int,
                Vector((x_start, sy, z_start + 0.10)), Vector((x_end, sy, z_end + 0.10)),
                Vector((x_end, sy, z_end + 0.88)), Vector((x_start, sy, z_start + 0.88)),
                g_n,
            )
        # Warm honey-oak treads + recessed under-nosing warm amber LED strips (every 3rd step for lean tris + glowing rhythm!)
        for k in range(n_steps):
            tx = x_start + (k + 0.5) * dx
            tz = z_start + (k + 1) * dz
            add_box(bm_oak, (tx, ym, tz - 0.028), (abs(dx) + 0.03, w - 0.14, 0.056))
            if k % 3 == 1:
                edge_x = x_start + k * dx + (0.02 if dx > 0 else -0.02)
                add_box(bm_led_a, (edge_x, ym, tz - 0.052), (0.025, w - 0.30, 0.022))

    # Stair 1: Level 1 -> Mid-Landing 1.5 -> Level 2
    build_stair_flight(STAIR_X0, STAIR_X1, STAIR_Y_A0, STAIR_Y_A1, FLOOR_L1_Z, STAIR_MID1_Z, n_steps=15)
    build_stair_flight(STAIR_X1, STAIR_X0, STAIR_Y_B0, STAIR_Y_B1, STAIR_MID1_Z, FLOOR_L2_Z, n_steps=15)
    # Stair 2: Level 2 -> Mid-Landing 2.5 -> Level 3
    build_stair_flight(STAIR_X0, STAIR_X1, STAIR_Y_A0, STAIR_Y_A1, FLOOR_L2_Z, STAIR_MID2_Z, n_steps=15)
    build_stair_flight(STAIR_X1, STAIR_X0, STAIR_Y_B0, STAIR_Y_B1, STAIR_MID2_Z, FLOOR_L3_Z, n_steps=15)

    # Mid-Landings 1.5 & 2.5 (`X in [5.90, 7.55], Y in [2.15, 5.35]`) with honey-oak deck, structural steel frame & glass rail!
    for z_mid in (STAIR_MID1_Z, STAIR_MID2_Z):
        xm_l = 0.5 * (STAIR_X1 + STAIR_LAND_X1)
        ym_l = 0.5 * (STAIR_Y_A0 + STAIR_Y_B1)
        add_box(bm_oak, (xm_l, ym_l, z_mid - 0.03), (STAIR_LAND_X1 - STAIR_X1, STAIR_Y_B1 - STAIR_Y_A0, 0.06))
        add_box(bm_rib, (xm_l, ym_l, z_mid - 0.12), (STAIR_LAND_X1 - STAIR_X1 + 0.06, STAIR_Y_B1 - STAIR_Y_A0 + 0.06, 0.14))
        add_box(bm_led_w, (xm_l, ym_l, z_mid - 0.21), (1.10, 2.20, 0.04))
        # Protective east glass balustrade on landing edge
        add_cylinder_segment(bm_steel, Vector((STAIR_LAND_X1 - 0.04, STAIR_Y_A0, z_mid + 0.96)), Vector((STAIR_LAND_X1 - 0.04, STAIR_Y_B1, z_mid + 0.96)), 0.026, 0.026, segs=8)
        add_oriented_quad(
            bm_glass_int,
            Vector((STAIR_LAND_X1 - 0.04, STAIR_Y_A0, z_mid + 0.05)), Vector((STAIR_LAND_X1 - 0.04, STAIR_Y_B1, z_mid + 0.05)),
            Vector((STAIR_LAND_X1 - 0.04, STAIR_Y_B1, z_mid + 0.92)), Vector((STAIR_LAND_X1 - 0.04, STAIR_Y_A0, z_mid + 0.92)),
            Vector((-1.0, 0.0, 0.0)),
        )
    # 4 vertical steel stairwell corner columns anchoring landings cleanly to floor slabs
    for cx in (STAIR_X1, STAIR_LAND_X1):
        for cy in (STAIR_Y_A0, STAIR_Y_B1):
            add_box(bm_rib, (cx, cy, 0.5 * (FLOOR_L1_Z + FLOOR_L3_Z)), (0.14, 0.14, FLOOR_L3_Z - FLOOR_L1_Z))

    # Protective planar glass balustrades around the open stairwell cutouts on Level 2 & Level 3!
    def add_balustrade(p0: Vector, p1: Vector, z_fl: float, out_n: Vector):
        add_beam(bm_rib, Vector((p0.x, p0.y, z_fl + 0.05)), Vector((p1.x, p1.y, z_fl + 0.05)), 0.09, 0.10)
        add_cylinder_segment(bm_steel, Vector((p0.x, p0.y, z_fl + 1.02)), Vector((p1.x, p1.y, z_fl + 1.02)), 0.028, 0.028, segs=8)
        for fk in (0.0, 0.5, 1.0):
            ps = p0.lerp(p1, fk)
            add_box(bm_steel, (ps.x, ps.y, z_fl + 0.51), (0.045, 0.045, 1.02))
        add_oriented_quad(
            bm_glass_int,
            Vector((p0.x, p0.y, z_fl + 0.10)), Vector((p1.x, p1.y, z_fl + 0.10)),
            Vector((p1.x, p1.y, z_fl + 0.96)), Vector((p0.x, p0.y, z_fl + 0.96)),
            out_n,
        )

    for z_fl, open_a in ((FLOOR_L2_Z, True), (FLOOR_L3_Z, False)):
        # South edge of stairwell cutout (`Y = 2.15`)
        add_balustrade(Vector((STAIR_X0, STAIR_Y_A0, 0)), Vector((STAIR_LAND_X1, STAIR_Y_A0, 0)), z_fl, Vector((0, -1, 0)))
        # East edge (`X = 7.55`)
        add_balustrade(Vector((STAIR_LAND_X1, STAIR_Y_A0, 0)), Vector((STAIR_LAND_X1, STAIR_Y_B1, 0)), z_fl, Vector((1, 0, 0)))
        # North edge (`Y = 5.35`)
        add_balustrade(Vector((STAIR_X0, STAIR_Y_B1, 0)), Vector((STAIR_LAND_X1, STAIR_Y_B1, 0)), z_fl, Vector((0, 1, 0)))
        # On Level 3, West side of Flight 2A (`Y in [2.15, 3.85]`) is guarded while Flight 2B exit (`[3.85, 5.35]`) stays wide open!
        if not open_a:
            add_balustrade(Vector((STAIR_X0, STAIR_Y_A0, 0)), Vector((STAIR_X0, STAIR_Y_B0, 0)), z_fl, Vector((-1, 0, 0)))

    # =========================================================================
    # 3. LEVEL 1 INTERIOR (`Z = 0.760 m`): DOUBLE-HEIGHT ATRIUM, HERO 2-TIER
    #    BOTANICAL LIVING WALL CHASSIS, EVA GEAR LOCKERS & MISSION SCREENS
    # =========================================================================
    # HERO 2-TIER BOTANICAL LIVING WALL (`X in [-5.80, +0.80], Y in [+4.82, +5.86]`)
    # Populated with REAL 2K-textured CC0 flora in `assemble_lunar_hab_tower.py`!
    lw_xm = 0.5 * (LIVING_WALL_X0 + LIVING_WALL_X1)  # -2.50
    lw_w = LIVING_WALL_X1 - LIVING_WALL_X0           # 6.60 m wide!
    # Vertical honey-oak slatted backdrop panel anchored against the north atrium wall (`Y = +5.80`)
    add_box(bm_rib, (lw_xm, 5.82, 2.68), (lw_w + 0.36, 0.14, 3.84))
    for k in range(18):
        sx_sl = LIVING_WALL_X0 + 0.18 + k * ((lw_w - 0.36) / 17.0)
        add_box(bm_oak, (sx_sl, 5.74, 2.68), (0.09, 0.06, 3.68))
    # Tier 1 Lower Hydroponic Planter Trough (`Z = 0.76..1.52`, dark moist `farm_soil` top at `Z = 1.480 m`!)
    add_box(bm_rib, (lw_xm, LIVING_TRAY1_Y, 1.12), (lw_w + 0.16, 0.76, 0.72))
    add_box(bm_oak, (lw_xm, LIVING_TRAY1_Y - 0.39, 1.14), (lw_w + 0.04, 0.05, 0.62))
    add_box(bm_soil, (lw_xm, LIVING_TRAY1_Y, LIVING_TRAY1_Z - 0.06), (lw_w - 0.10, 0.58, 0.12))
    # Overhead stainless drip-irrigation pipe & full-spectrum grow-light bar for Tier 1 (`Z = 2.42 m`)
    add_cylinder_segment(bm_steel, Vector((LIVING_WALL_X0, LIVING_TRAY1_Y, 2.42)), Vector((LIVING_WALL_X1, LIVING_TRAY1_Y, 2.42)), 0.025, 0.025, segs=8)
    add_box(bm_led_w, (lw_xm, LIVING_TRAY1_Y - 0.10, 2.40), (lw_w - 0.25, 0.12, 0.04))

    # Tier 2 Upper Stepped Hydroponic Planter Trough (`Z = 2.45..2.78`, `farm_soil` top at `Z = 2.740 m`!)
    add_box(bm_rib, (lw_xm, LIVING_TRAY2_Y, 2.60), (lw_w - 0.16, 0.58, 0.32))
    add_box(bm_oak, (lw_xm, LIVING_TRAY2_Y - 0.30, 2.60), (lw_w - 0.22, 0.04, 0.26))
    add_box(bm_soil, (lw_xm, LIVING_TRAY2_Y, LIVING_TRAY2_Z - 0.05), (lw_w - 0.36, 0.44, 0.10))
    # Cantilevered stainless brackets + upper botanical grow-light canopy (`Z = 3.92 m`)
    for bx in (-5.20, -2.50, 0.20):
        add_box(bm_steel, (bx, LIVING_TRAY2_Y - 0.08, 2.38), (0.08, 0.56, 0.10))
        add_box(bm_steel, (bx, LIVING_TRAY2_Y - 0.10, 3.92), (0.08, 0.65, 0.08))
    add_box(bm_rib, (lw_xm, LIVING_TRAY2_Y - 0.12, 3.94), (lw_w - 0.10, 0.30, 0.08))
    add_box(bm_led_w, (lw_xm, LIVING_TRAY2_Y - 0.12, 3.89), (lw_w - 0.30, 0.16, 0.04))

    # Level 1 West EVA Gear Storage & Life-Support Monitoring Wall (`X = -8.45, Y in [-3.80, -1.65]` & `[+1.65, +4.40]`)
    for y_loc in (-2.75, 3.05):
        add_box(bm_rib, (-8.38, y_loc, 1.92), (0.58, 2.10, 2.30))
        add_box(bm_srv, (-8.07, y_loc, 1.92), (0.05, 1.88, 2.04))
        add_box(bm_led_c, (-8.04, y_loc, 2.94), (0.03, 1.70, 0.04))
    # Level 1 Mission Status & Base Map Telemetry Monitor (`X = -3.45, Y = -4.52`, facing `+Y` inside Atrium!)
    add_box(bm_rib, (-3.45, -4.56, 2.15), (1.76, 0.14, 1.04))
    add_uv_quad(
        bm_scr,
        Vector((-4.25, -4.48, 1.70)), Vector((-2.65, -4.48, 1.70)),
        Vector((-2.65, -4.48, 2.60)), Vector((-4.25, -4.48, 2.60)),
        target_n=Vector((0.0, 1.0, 0.0)),
    )

    # Level 1 Recessed Linear Aerospace Ceiling Light Strips (`Z = 5.02 m`, completely unobstructed!)
    for lx, ly, lw, ld in [
        (-4.50,  0.00, 6.20, 0.34),
        ( 4.50,  0.00, 6.20, 0.34),
        ( 0.00, -2.65, 3.60, 0.34),
        (-3.20,  3.10, 5.20, 0.34),
        (-5.20, -2.65, 3.20, 0.30),
        ( 5.20, -2.65, 3.20, 0.30),
    ]:
        add_box(bm_rib, (lx, ly, CEIL_L1_Z - 0.03), (lw + 0.16, ld + 0.12, 0.06))
        add_box(bm_led_w, (lx, ly, CEIL_L1_Z - 0.06), (lw, ld, 0.035))

    # =========================================================================
    # 4. LEVEL 2 INTERIOR (`Z = 5.400 m`): LUNAR GEOLOGY & ASTROBIOLOGY LAB
    #    Armored Workbenches, 2 Sealed Planar-Glass Core Gloveboxes, Cyan
    #    Spectrometer Telemetry Wall & Recessed Linear LED Ceiling Strips!
    # =========================================================================
    # A. TWO SEALED REGOLITH CORE ANALYSIS GLOVEBOXES (`X = -6.80, Y = +3.60` & `X = -6.80, Y = -3.40`)
    #    Strictly clear of central lab walk loop (`X in [-4.8, +4.5], Y in [-2.6, +3.2]`)!
    def add_glovebox(cx, cy, z_fl, face_sign_x=1.0):
        # Heavy dark-titanium lab base pedestal (`Z = 0..0.90 m`) with reagent drawers
        add_box(bm_rib, (cx, cy, z_fl + 0.45), (1.10, 2.20, 0.90))
        add_box(bm_srv, (cx + face_sign_x * 0.56, cy, z_fl + 0.45), (0.04, 1.96, 0.72))
        # Brushed stainless sealed worktop (`Z = 0.90..0.96 m`)
        add_box(bm_steel, (cx, cy, z_fl + 0.93), (1.18, 2.26, 0.06))
        # Upper pressurized containment hood (`Z = 0.96..2.02 m`): solid back, sides & top + planar angled glass front!
        add_box(bm_rib, (cx - face_sign_x * 0.46, cy, z_fl + 1.49), (0.18, 2.20, 1.06))   # Back wall
        add_box(bm_rib, (cx, cy, z_fl + 1.98), (1.06, 2.20, 0.12))                        # Hood roof
        for sy in (-1.0, 1.0):
            add_box(bm_rib, (cx, cy + sy * 1.04, z_fl + 1.49), (1.04, 0.12, 1.06))        # End walls
        # Glowing interior UV/white lab inspection strip inside glovebox!
        add_box(bm_led_c, (cx, cy, z_fl + 1.90), (0.40, 1.84, 0.04))
        # Lunar basalt regolith core sample cylinders resting inside on stainless cradle!
        for ky in (-0.52, 0.0, 0.52):
            add_box(bm_steel, (cx - face_sign_x * 0.08, cy + ky, z_fl + 1.02), (0.46, 0.24, 0.06))
            add_cylinder_segment(
                bm_rib,
                Vector((cx - face_sign_x * 0.24, cy + ky, z_fl + 1.09)),
                Vector((cx + face_sign_x * 0.12, cy + ky, z_fl + 1.09)),
                0.055, 0.055, segs=10,
            )
        # Strictly planar angled observation front glass (`arch_glass`, 0.000 mm warp!)
        x_bot = cx + face_sign_x * 0.52
        x_top = cx + face_sign_x * 0.34
        out_g = Vector((face_sign_x * 0.96, 0.0, 0.28)).normalized()
        add_oriented_quad(
            bm_glass_int,
            Vector((x_bot, cy - 0.96, z_fl + 0.97)), Vector((x_bot, cy + 0.96, z_fl + 0.97)),
            Vector((x_top, cy + 0.96, z_fl + 1.92)), Vector((x_top, cy - 0.96, z_fl + 1.92)),
            out_g,
        )
        # Dual brushed-steel circular glove-port rings mounted on the lower front glass!
        for gy in (-0.42, 0.42):
            add_ring_tube(
                bm_steel, Vector((cx + face_sign_x * 0.48, cy + gy, z_fl + 1.24)),
                Vector((face_sign_x, 0.0, 0.0)), 0.11, 0.15, 0.07, segs=14,
            )

    add_glovebox(-7.55,  3.20, FLOOR_L2_Z, face_sign_x=1.0)
    add_glovebox(-7.55, -3.20, FLOOR_L2_Z, face_sign_x=1.0)

    # B. TWO ARMORED LABORATORY WORKBENCHES WITH ANALYZERS & SPECIMEN RACKS
    #    1) South-Center Lab Bench (`X = 0.00, Y = -4.85`) facing north toward central lab aisle
    #    2) East Lab Bench (`X = +7.65, Y = -2.60`) facing west
    def add_lab_workbench(cx, cy, z_fl, length, depth, yaw_deg=0.0):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        add_box(bm_rib, (cx, cy, z_fl + 0.44), (length - 0.16, depth - 0.10, 0.88), rot=rot)
        add_box(bm_steel, (cx, cy, z_fl + 0.91), (length, depth, 0.06), rot=rot)
        add_box(bm_oak, (cx, cy, z_fl + 0.87), (length - 0.04, depth + 0.02, 0.03), rot=rot)
        # Desktop mass-spectrometer / optical microscope instrument units + cyan status bar
        for dx in (-0.30 * length, 0.25 * length):
            p_inst = Vector((cx, cy, z_fl + 1.18)) + (rot @ Vector((dx, 0.0, 0.0)))
            add_box(bm_rib, p_inst, (0.58, 0.44, 0.48), rot=rot)
            p_bar = Vector((cx, cy, z_fl + 1.32)) + (rot @ Vector((dx, -0.23, 0.0)))
            add_box(bm_led_c, p_bar, (0.42, 0.03, 0.06), rot=rot)

    add_lab_workbench(-0.10, -5.05, FLOOR_L2_Z, length=4.40, depth=1.05, yaw_deg=0.0)
    add_lab_workbench( 7.65, -2.55, FLOOR_L2_Z, length=3.80, depth=1.05, yaw_deg=90.0)

    # C. CYAN SPECTROMETER & LUNAR STRATIGRAPHY TELEMETRY WALL (`X in [-4.5, +0.4], Y = +6.12`, facing `-Y`!)
    for sx_sc in (-3.65, -1.65, 0.35):
        add_box(bm_rib, (sx_sc, 6.18, FLOOR_L2_Z + 1.88), (1.72, 0.14, 1.06))
        add_uv_quad(
            bm_scr,
            Vector((sx_sc - 0.80, 6.10, FLOOR_L2_Z + 1.42)), Vector((sx_sc + 0.80, 6.10, FLOOR_L2_Z + 1.42)),
            Vector((sx_sc + 0.80, 6.10, FLOOR_L2_Z + 2.34)), Vector((sx_sc - 0.80, 6.10, FLOOR_L2_Z + 2.34)),
            target_n=Vector((0.0, -1.0, 0.0)),
        )
        add_box(bm_led_c, (sx_sc, 6.12, FLOOR_L2_Z + 2.48), (1.45, 0.04, 0.05))
    # Under-screen specimen analysis console counter (`X in [-4.6, +1.0], Y = +5.65`, clear of walk loop!)
    add_box(bm_rib, (-1.80, 5.72, FLOOR_L2_Z + 0.44), (5.50, 0.82, 0.88))
    add_box(bm_steel, (-1.80, 5.70, FLOOR_L2_Z + 0.91), (5.60, 0.88, 0.06))

    # D. LEVEL 2 CRISP RECESSED LINEAR LED CEILING STRIPS (`Z = 9.82 m`)
    for lx, ly, lw, ld in [
        (-5.20,  2.80, 4.60, 0.34),
        (-5.20, -2.80, 4.60, 0.34),
        (-1.40,  0.00, 5.60, 0.36),
        ( 4.60, -2.40, 4.80, 0.34),
        ( 0.00, -4.20, 4.40, 0.32),
        (-1.80,  4.40, 4.80, 0.32),
    ]:
        add_box(bm_rib, (lx, ly, CEIL_L2_Z - 0.03), (lw + 0.16, ld + 0.12, 0.06))
        add_box(bm_led_w, (lx, ly, CEIL_L2_Z - 0.06), (lw, ld, 0.035))

    # =========================================================================
    # 5. LEVEL 3 INTERIOR (`Z = 10.200 m`): PANORAMIC CREW SKY-LOUNGE &
    #    OBSERVATORY DECK — Honey-Oak Deck, Suspended Warm Halo, Telescope
    #    Observatory Console & Perimeter Botanical Planter Boxes!
    # =========================================================================
    # A. SCULPTURAL SUSPENDED WARM-AMBER SKY-LOUNGE HALO RING (`Z = 13.85 m`, centered at `X = -1.60, Y = -0.35`)
    hx, hy, hz = -1.50, -0.30, 13.85
    rx_h, ry_h = 3.10, 2.30
    segs_h = 28
    for k in range(segs_h):
        a0, a1 = math.tau * k / segs_h, math.tau * (k + 1) / segs_h
        p0 = Vector((hx + rx_h * math.cos(a0), hy + ry_h * math.sin(a0), hz))
        p1 = Vector((hx + rx_h * math.cos(a1), hy + ry_h * math.sin(a1), hz))
        add_beam(bm_rib, p0 + Z_AXIS * 0.05, p1 + Z_AXIS * 0.05, 0.24, 0.12)
        add_beam(bm_led_w, p0 - Z_AXIS * 0.03, p1 - Z_AXIS * 0.03, 0.18, 0.055)
    for ang_deg in (45.0, 135.0, 225.0, 315.0):
        a = math.radians(ang_deg)
        sx_r, sy_r = hx + rx_h * math.cos(a), hy + ry_h * math.sin(a)
        add_cylinder_segment(bm_steel, Vector((sx_r, sy_r, hz + 0.09)), Vector((sx_r, sy_r, 15.10)), 0.028, 0.028, segs=8)
    # East Sky-Lounge secondary linear ceiling light cove over Dining/Stairwell (`Z = 14.05 m`)
    for ly_3 in (-2.40, 3.65):
        add_box(bm_rib, (4.30, ly_3, 14.05), (4.40, 0.34, 0.10))
        add_box(bm_led_w, (4.30, ly_3, 13.98), (4.20, 0.24, 0.05))

    # B. PERIMETER HONEY-OAK & TITANIUM BOTANICAL PLANTER TROUGHS (`Z_soil = 10.820 m`)
    #    Positioned right under the South & North panoramic windows! Populated with real 2K plants!
    for px, py, pw, pd in [
        (-5.05, -4.92, 2.70, 0.62),   # South-West panoramic window planter
        ( 5.05, -4.92, 2.70, 0.62),   # South-East panoramic window planter
        (-4.50,  5.38, 3.20, 0.62),   # North-West panoramic window planter
    ]:
        add_box(bm_rib, (px, py, FLOOR_L3_Z + 0.31), (pw, pd, 0.62))
        add_box(bm_oak, (px, py, FLOOR_L3_Z + 0.32), (pw + 0.04, pd - 0.06, 0.52))
        add_box(bm_soil, (px, py, L3_PLANTER_Z - 0.05), (pw - 0.14, pd - 0.16, 0.10))

    # C. NORTH OBSERVATORY TELESCOPE & LUNAR HORIZON CONSOLE (`X = -1.10, Y = +5.15`, clear of stair arrival!)
    add_box(bm_rib, (-1.10, 5.20, FLOOR_L3_Z + 0.44), (2.10, 0.72, 0.88))
    add_box(bm_oak, (-1.10, 5.18, FLOOR_L3_Z + 0.90), (2.18, 0.78, 0.05))
    # Brushed-steel optical lunar observation telescope mounted on swiveling azimuth pier!
    t_base = Vector((-1.10, 5.18, FLOOR_L3_Z + 0.92))
    add_cylinder_segment(bm_steel, t_base, t_base + Z_AXIS * 0.56, 0.07, 0.05, segs=12)
    t_piv = t_base + Z_AXIS * 0.58
    t_dir = Vector((0.0, 0.92, 0.38)).normalized()
    add_cylinder_segment(bm_rib, t_piv - t_dir * 0.38, t_piv + t_dir * 0.56, 0.095, 0.125, segs=16)
    add_cylinder_segment(bm_steel, t_piv + t_dir * 0.56, t_piv + t_dir * 0.66, 0.132, 0.132, segs=16)
    # Angled cyan sky-map readout console next to telescope
    add_box(bm_rib, (-0.15, 5.18, FLOOR_L3_Z + 1.06), (0.64, 0.36, 0.24))
    add_uv_quad(
        bm_scr,
        Vector((-0.44, 4.98, FLOOR_L3_Z + 0.96)), Vector((0.14, 4.98, FLOOR_L3_Z + 0.96)),
        Vector((0.14, 5.18, FLOOR_L3_Z + 1.20)), Vector((-0.44, 5.18, FLOOR_L3_Z + 1.20)),
        target_n=Vector((0.0, -0.75, 0.66)),
    )

    # =========================================================================
    # 6. CRITICAL DX12 NORMAL ENFORCEMENT & VERIFICATION
    #    NEVER call blind `recalc_face_normals` on single-sided ceiling/wall/inlay meshes!
    # =========================================================================
    for b_solid in (bm_f1, bm_f2, bm_f3, bm_rib, bm_steel, bm_oak, bm_soil, bm_srv, bm_led_a, bm_led_w, bm_led_c):
        bmesh.ops.recalc_face_normals(b_solid, faces=b_solid.faces)
    # Explicitly triangulate & verify 100% downward normals on all 3 ceilings (`nz < 0`)!
    for b_ceil in (bm_c1, bm_c2, bm_c3):
        bmesh.ops.triangulate(b_ceil, faces=b_ceil.faces)
        b_ceil.normal_update()
        for f in b_ceil.faces:
            if f.normal.z >= 0.0:
                f.normal_flip()
        b_ceil.normal_update()
    # Explicitly verify 100% upward normals on inlay!
    bm_inlay.normal_update()
    for f in bm_inlay.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    bm_inlay.normal_update()
    # Explicitly verify 100% inward normals on all 3 interior wall liners!
    for b_wall in (bm_w1, bm_w2, bm_w3):
        b_wall.normal_update()
        for f in b_wall.faces:
            fc = f.calc_center_median()
            inw = Vector((-fc.x, 0.50 - fc.y, 0.0))
            if inw.length > 1e-4 and f.normal.dot(inw) < 0.0:
                f.normal_flip()
        b_wall.normal_update()

    return [
        hst.link_mesh("level1_floor", bm_f1, mats["deck_floor"], smooth=False, uv_scale=0.35),
        hst.link_mesh("level2_floor", bm_f2, mats["deck_floor"], smooth=False, uv_scale=0.35),
        hst.link_mesh("level3_floor", bm_f3, mats["oak"], smooth=False, uv_scale=0.45),
        hst.link_mesh("level1_walkway_inlay", bm_inlay, mats["walkway_inlay"], smooth=False, uv_scale=0.35),
        hst.link_mesh("level1_ceiling", bm_c1, mats["interior_wall"], smooth=False, uv_scale=0.30),
        hst.link_mesh("level2_ceiling", bm_c2, mats["interior_wall"], smooth=False, uv_scale=0.30),
        hst.link_mesh("level3_ceiling", bm_c3, mats["interior_wall"], smooth=False, uv_scale=0.30),
        hst.link_mesh("level1_wall_liner", bm_w1, mats["interior_wall"], smooth=False, uv_scale=0.30),
        hst.link_mesh("level2_wall_liner", bm_w2, mats["interior_wall"], smooth=False, uv_scale=0.30),
        hst.link_mesh("level3_wall_liner", bm_w3, mats["interior_wall"], smooth=False, uv_scale=0.30),
        hst.link_mesh("interior_lab_and_stair_armor", bm_rib, mats["armor_rib"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("interior_steel_fixtures", bm_steel, mats["satin_steel"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("interior_oak_stairs_and_trim", bm_oak, mats["oak_trim"], smooth=False, uv_scale=0.55),
        hst.link_mesh("interior_planter_soil", bm_soil, mats["hydro_soil"], smooth=False, uv_scale=0.80),
        hst.link_mesh("interior_eva_and_lab_cabinets", bm_srv, mats["service"], smooth=False, uv_scale=0.80),
        hst.link_mesh("interior_telemetry_screens", bm_scr, mats["lab_screen"], smooth=False, auto_uv=False),
        hst.link_mesh("interior_amber_leds", bm_led_a, mats["amber_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_white_leds", bm_led_w, mats["interior_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_cyan_leds", bm_led_c, mats["cyan_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_glass_rails_and_glovebox", bm_glass_int, mats["glass"], smooth=False, uv_scale=0.50),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Multi-Level Walkable Collision (`collision.json`) & `walk_spec.json`
#          (OMITS `"instances"`! Walks SAS -> Collars -> L1 -> L2 -> L3!)
# ---------------------------------------------------------------------------
def add_walk_ramp_quad(tris, x0, x1, y0, y1, z0, z1, axis="y"):
    if axis == "y":
        p00, p10 = Vector((x0, y0, z0)), Vector((x1, y0, z0))
        p11, p01 = Vector((x1, y1, z1)), Vector((x0, y1, z1))
    else:
        p00, p01 = Vector((x0, y0, z0)), Vector((x0, y1, z0))
        p11, p10 = Vector((x1, y1, z1)), Vector((x1, y0, z1))
    for tri in ((p00, p10, p11), (p00, p11, p01)):
        if (tri[1] - tri[0]).cross(tri[2] - tri[0]).z < 0:
            tri = tri[::-1]
        tris.append([[round(v, 3) for v in p] for p in tri])


def export_collision_and_walk_spec(shell_obj, out_dir: Path):
    walk_tris, wall_tris = [], []

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None, z_min=None, z_max=None, skip_fn=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            if z_max is not None and min(p.z for p in pts) > z_max:
                continue
            if z_min is not None and max(p.z for p in pts) < z_min:
                continue
            c = (pts[0] + pts[1] + pts[2]) / 3.0
            if skip_fn is not None and skip_fn(c):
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

    # 1. WALKABLE FLOORS across ALL 3 LEVELS + Collar Decks + SAS Vestibule!
    for name, z0, z1 in [
        ("level1_floor",         0.68, 0.84),
        ("level2_floor",         5.32, 5.48),
        ("level3_floor",        10.12, 10.28),
        ("collars_and_sas_deck", 0.68, 0.84),
    ]:
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.80, z_min=z0, z_max=z1)

    # Smooth continuous walkable EVA exterior entry ramp (`Y = -9.00 -> -7.45`, `Z = 0.000 -> 0.760 m`) + SAS apron!
    add_walk_ramp_quad(walk_tris, -1.65, 1.65, SAS_RAMP_FOOT_Y - 0.04, SAS_PORCH_Y + 0.06, 0.000, FLOOR_L1_Z, axis="y")
    add_walk_ramp_quad(walk_tris, -1.85, 1.85, SAS_PORCH_Y, SAS_INNER_Y + 0.30, FLOOR_L1_Z, FLOOR_L1_Z, axis="y")

    # Smooth continuous walkable switchback staircase ramps & mid-landings (ZERO step snags, 1.50 m clear width!)
    # Flight 1A (L1 -> Mid 1.5)
    add_walk_ramp_quad(walk_tris, STAIR_X0 - 0.06, STAIR_X1 + 0.06, STAIR_Y_A0, STAIR_Y_A1, FLOOR_L1_Z, STAIR_MID1_Z, axis="x")
    # Mid-Landing 1.5
    add_walk_ramp_quad(walk_tris, STAIR_X1, STAIR_LAND_X1, STAIR_Y_A0, STAIR_Y_B1, STAIR_MID1_Z, STAIR_MID1_Z, axis="x")
    # Flight 1B (Mid 1.5 -> L2)
    add_walk_ramp_quad(walk_tris, STAIR_X0 - 0.06, STAIR_X1 + 0.06, STAIR_Y_B0, STAIR_Y_B1, FLOOR_L2_Z, STAIR_MID1_Z, axis="x")
    # Flight 2A (L2 -> Mid 2.5)
    add_walk_ramp_quad(walk_tris, STAIR_X0 - 0.06, STAIR_X1 + 0.06, STAIR_Y_A0, STAIR_Y_A1, FLOOR_L2_Z, STAIR_MID2_Z, axis="x")
    # Mid-Landing 2.5
    add_walk_ramp_quad(walk_tris, STAIR_X1, STAIR_LAND_X1, STAIR_Y_A0, STAIR_Y_B1, STAIR_MID2_Z, STAIR_MID2_Z, axis="x")
    # Flight 2B (Mid 2.5 -> L3)
    add_walk_ramp_quad(walk_tris, STAIR_X0 - 0.06, STAIR_X1 + 0.06, STAIR_Y_B0, STAIR_Y_B1, FLOOR_L3_Z, STAIR_MID2_Z, axis="x")

    # 2. WALL COLLISION across ALL 3 LEVELS (outer hull, planar glazing, SAS walls, balustrades, lab benches, living wall!)
    def skip_open_portals(c: Vector) -> bool:
        # Keep -Y EVA ramp, SAS vestibule walk centerline & both SAS doorways 100% open!
        if abs(c.x) < 1.12 and -9.15 < c.y < -4.40 and 0.0 <= c.z <= 3.12:
            return True
        # Keep -X and +X pressurized docking collar walkthrough bores 100% open!
        if abs(c.y - COLLAR_Y) < 1.10 and abs(c.x) > 8.20 and 0.65 <= c.z <= 3.12:
            return True
        # Keep stairwell ramp passages clear of spurious step-riser wall tris!
        if STAIR_X0 - 0.15 < c.x < STAIR_LAND_X1 - 0.10 and STAIR_Y_A0 + 0.12 < c.y < STAIR_Y_B1 - 0.12:
            if not (STAIR_Y_A1 - 0.02 < c.y < STAIR_Y_B0 + 0.02):
                return True
        return False

    for name in ("architectural_glass", "interior_glass_rails_and_glovebox", "sas_and_collar_liner"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_min=0.35, z_max=14.40, skip_fn=skip_open_portals)

    # Armor shell vertical walls across ALL 3 walkable storeys (`Z = 0.25..14.40 m`)
    add_mesh_tris(shell_obj, wall_tris, nz_max=0.48, z_min=0.25, z_max=14.40, skip_fn=skip_open_portals)

    # Interior lab benches, living wall & SAS armor walls (excluding stair risers & open doorways!)
    for name in ("collars_and_sas_armor", "interior_lab_and_stair_armor"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_min=0.35, z_max=13.50, skip_fn=skip_open_portals)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    def densify(pts, max_seg=2.2):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            d = (vb - va).length
            n = max(1, int(math.ceil(d / max_seg)))
            for k in range(1, n + 1):
                p = va.lerp(vb, k / n)
                out.append([round(p.x, 3), round(p.y, 3), round(p.z, 3)])
        return out

    z1, z2, z3 = FLOOR_L1_Z, FLOOR_L2_Z, FLOOR_L3_Z
    m1, m2 = STAIR_MID1_Z, STAIR_MID2_Z
    ya = 0.5 * (STAIR_Y_A0 + STAIR_Y_A1)   # +2.900
    yb = 0.5 * (STAIR_Y_B0 + STAIR_Y_B1)   # +4.600
    xl = 0.5 * (STAIR_X1 + STAIR_LAND_X1)  # +6.725

    # Route 1: Outside EVA Ramp -> BOTH `-Y` SAS Doors -> Level 1 Atrium & Living Wall ->
    #          Up Stair 1 -> Level 2 Science Lab Loop -> Up Stair 2 -> Level 3 Panoramic Sky-Lounge!
    route_vertical_tour = densify([
        [0.00, -8.90, 0.049],        # Foot of exterior EVA ramp
        [0.00, -8.15, 0.417],        # Mid EVA ramp
        [0.00, -7.30, z1],           # Flat illuminated SAS porch
        [0.00, -7.10, z1],           # Through opened `habtower_airlock_outer`!
        [0.00, -5.90, z1],           # Center of enclosed 2.40 m pressurized EVA SAS vestibule
        [0.00, -4.70, z1],           # Through opened `habtower_airlock_inner`!
        [0.00, -2.10, z1],           # South Level 1 Atrium arrival plaza
        [0.00,  0.00, z1],           # Center pressurized street intersection
        [-2.20, 2.85, z1],           # Facing Hero 2-Tier Botanical Living Wall!
        [ 1.05, ya,   z1],           # Approach base of Stair 1
        [STAIR_X0, ya, z1],          # Bottom of Flight 1A
        [STAIR_X1, ya, m1],          # Top of Flight 1A -> Mid-Landing 1.5
        [xl,       ya, m1],          # Landing 1.5 south
        [xl,       yb, m1],          # Landing 1.5 north U-turn
        [STAIR_X1, yb, m1],          # Bottom of Flight 1B
        [STAIR_X0, yb, z2],          # Top of Flight 1B -> Level 2 Science Lab!
        [ 0.90,    yb, z2],          # Step clear onto Level 2 floor
        [-2.40,  3.20, z2],          # Facing Cyan Spectrometer Wall & NW Glovebox
        [-4.80,  0.00, z2],          # West Lab Gallery between both Core Gloveboxes
        [-2.20, -2.60, z2],          # South-West Lab Bench overlook
        [ 2.60, -2.60, z2],          # South-East Lab Bench overlook
        [ 4.20, -0.35, z2],          # East Lab Gallery
        [ 0.85,  0.35, z2],          # Clean turn south of stairwell balustrade!
        [ 0.85,    ya, z2],          # Approach base of Stair 2 cleanly clear of corner!
        [STAIR_X0, ya, z2],          # Bottom of Flight 2A
        [STAIR_X1, ya, m2],          # Top of Flight 2A -> Mid-Landing 2.5
        [xl,       ya, m2],          # Landing 2.5 south
        [xl,       yb, m2],          # Landing 2.5 north U-turn
        [STAIR_X1, yb, m2],          # Bottom of Flight 2B
        [STAIR_X0, yb, z3],          # Top of Flight 2B -> Level 3 Panoramic Sky-Lounge!
        [ 0.85,    yb, z3],          # Level 3 arrival gallery
        [-1.30,  3.10, z3],          # North Observatory Telescope & Horizon View
        [-2.50,  0.20, z3],          # Central Sky-Lounge beneath warm ceiling halo
        [ 0.00, -2.50, z3],          # South Panoramic Viewport overlook
        [ 4.20, -0.55, z3],          # East Sky-Lounge Dining & Observatory Panorama
    ], max_seg=2.0)

    # Route 2: Continuous Pressurized Street Spine (`-X` Docking Collar -> Level 1 Atrium -> `+X` Docking Collar)
    route_collar_spine = densify([
        [-10.42, COLLAR_Y, z1],      # Exact -X docking collar face (meets lunar_tube!)
        [ -9.55, COLLAR_Y, z1],      # Through opened `collar_west_door`!
        [ -6.00, COLLAR_Y, z1],      # West atrium spine
        [  0.00, COLLAR_Y, z1],      # Central hub intersection
        [  6.00, COLLAR_Y, z1],      # East atrium spine
        [  9.55, COLLAR_Y, z1],      # Through opened `collar_east_door`!
        [ 10.42, COLLAR_Y, z1],      # Exact +X docking collar face (meets lunar_tube!)
    ], max_seg=2.2)

    # IMPORTANT: OMIT `"instances"` per Moon 1 lunar spaceport contract!
    walk_spec = {
        "id": "lunar_hab_tower",
        "routes": [
            {"name": "eva_sas_and_3level_tower_tour", "prepend_access": False, "points": route_vertical_tour},
            {"name": "west_collar_to_east_collar_street", "prepend_access": False, "points": route_collar_spine},
        ],
        "door_checks": [
            {"name": "habtower_airlock_outer", "from": [0.00, -7.40, z1], "to": [0.00, -6.10, z1]},
            {"name": "habtower_airlock_inner", "from": [0.00, -5.65, z1], "to": [0.00, -3.50, z1]},
            {"name": "collar_west_door",       "from": [-10.38, COLLAR_Y, z1], "to": [-8.40, COLLAR_Y, z1]},
            {"name": "collar_east_door",       "from": [  8.40, COLLAR_Y, z1], "to": [ 10.38, COLLAR_Y, z1]},
        ],
        "barriers": [
            {"name": "l1_south_west_viewport", "from": [-5.00, -6.50, z1], "to": [-5.00, -3.20, z1]},
            {"name": "l1_south_east_viewport", "from": [ 5.00, -6.50, z1], "to": [ 5.00, -3.20, z1]},
            {"name": "l1_north_hull_wall",     "from": [-3.00,  3.60, z1], "to": [-3.00,  7.40, z1]},
            {"name": "l1_sas_west_wall",       "from": [ 0.00, -5.90, z1], "to": [-3.20, -5.90, z1]},
            {"name": "l2_west_lab_window",     "from": [-5.50,  0.00, z2], "to": [-11.00, 0.00, z2]},
            {"name": "l2_south_lab_window",    "from": [ 0.00, -3.50, z2], "to": [ 0.00, -7.80, z2]},
            {"name": "l3_west_lounge_window",  "from": [-5.00,  0.00, z3], "to": [-10.20, 0.00, z3]},
            {"name": "l3_south_lounge_window", "from": [ 0.00, -3.20, z3], "to": [ 0.00, -7.20, z3]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 7: Zero-Overlap UV1 Packing & 128-spp Cycles OPTIX Luminous Moon 1 GI
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size=1024):
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get("UVMap"):
            hst.box_project_uv(o, scale=0.35, layer_name="UVMap")
        lm_uv = o.data.uv_layers.get("UVLightmap") or o.data.uv_layers.new(name="UVLightmap")
        lm_uv.active = True
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get("city_material", "")) if mat0 else ""
        if cm not in ("arch_glass", "arch_water"):
            bake_objs.append(o)

    from furnished_contacts import receivers
    for angle_deg in (34.0, 26.0, 20.0):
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
            ("CONCAVE", 0.0024), ("CONCAVE", 0.0032),
            ("CONVEX", 0.0034), ("AABB", 0.0040), ("AABB", 0.0052),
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
    raise ValueError("UV1 charts still overlap on 1024x1024 lighting grid")


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=128):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-hab-tower-bake"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=120.0)
        g_mat = bpy.data.materials.new("_BakeRegolithGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.16, 0.17, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
        ground = hst.link_mesh("_BakeRegolithGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "interior_glass_rails_and_glovebox"):
            go = bpy.data.objects.get(gname)
            if go:
                go.hide_render = True
                hidden.append(go)
        # Prevent thin 5 mm flush street inlay from casting zero-distance AO shadow on level1_floor below!
        inlay_obj = bpy.data.objects.get("level1_walkway_inlay")
        if inlay_obj:
            inlay_obj.visible_diffuse = False
            inlay_obj.visible_shadow = False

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

        print("BAKE 1/3: Cycles Short-Range 1.8 m Architectural AO (R channel)...", flush=True)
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
                ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
                ao_n.samples = 16
                ao_n.inputs["Distance"].default_value = 1.8
                em_n = nt.nodes.new("ShaderNodeEmission")
                nt.links.new(ao_n.outputs["AO"], em_n.inputs["Color"])
                nt.links.new(em_n.outputs["Emission"], out_n.inputs["Surface"])
                ao_nodes.append((nt, ao_n, em_n))

        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="EMIT")
        ao_raw, bake_mask = read_bake(img_ao)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        for nt, out_n, prev_sock in saved_surface_links:
            if prev_sock is not None:
                nt.links.new(prev_sock, out_n.inputs["Surface"])
        for nt, ao_n, em_n in ao_nodes:
            nt.nodes.remove(ao_n)
            nt.nodes.remove(em_n)

        print("BAKE 2/3: Cycles Exterior Hemisphere Sky GI (G channel)...", flush=True)
        saved_emit = []
        saved_metal = []
        for m in bpy.data.materials:
            if m.node_tree:
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf:
                    if bsdf.inputs["Emission Strength"].default_value > 0:
                        saved_emit.append((bsdf, bsdf.inputs["Emission Strength"].default_value))
                        bsdf.inputs["Emission Strength"].default_value = 0.0
                    if bsdf.inputs["Metallic"].default_value > 0:
                        saved_metal.append((bsdf, bsdf.inputs["Metallic"].default_value))
                        bsdf.inputs["Metallic"].default_value = 0.0
        img_sky = setup_bake_image("_BakeSky")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        sky_raw, sky_mask = read_bake(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.45)

        print("BAKE 3/3: Cycles Luminous 3-Level Moon 1 LampGI (B channel)...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 0.65

        bake_lights = []
        for lname, loc, energy, radius in [
            # Level 1 Pressurized Street Atrium + Collars + EVA SAS (hits floor & ceiling B >= 0.88!)
            ("_BL_L1_Center",    ( 0.00,  0.00, 3.15), 2600, 1.80),
            ("_BL_L1_West",      (-5.20,  0.00, 3.15), 2200, 1.60),
            ("_BL_L1_East",      ( 5.20,  0.00, 3.15), 2200, 1.60),
            ("_BL_L1_SouthW",    (-4.20, -2.80, 3.10), 1800, 1.40),
            ("_BL_L1_SouthE",    ( 4.20, -2.80, 3.10), 1800, 1.40),
            ("_BL_L1_Botanic",   (-2.60,  3.20, 3.10), 2400, 1.60),
            ("_BL_L1_SAS",       ( 0.00, -5.90, 2.55),  720, 0.65),
            ("_BL_L1_CollarW",   (-9.60,  0.00, 2.50),  680, 0.60),
            ("_BL_L1_CollarE",   ( 9.60,  0.00, 2.50),  680, 0.60),
            # Stairwell vertical illumination (Mid-Landings 1.5 & 2.5)
            ("_BL_Stair_M1",     ( 5.00,  3.75, 4.35), 1400, 1.20),
            ("_BL_Stair_M2",     ( 5.00,  3.75, 9.10), 1400, 1.20),
            # Level 2 Lunar Geology & Astrobiology Science Lab (crisp bright ceiling & floor B >= 0.88!)
            ("_BL_L2_Center",    (-1.00,  0.20, 7.80), 3000, 1.90),
            ("_BL_L2_WestN",     (-5.60,  2.80, 7.75), 2200, 1.60),
            ("_BL_L2_WestS",     (-5.60, -2.80, 7.75), 2200, 1.60),
            ("_BL_L2_EastS",     ( 4.80, -2.40, 7.75), 2400, 1.60),
            ("_BL_L2_SouthC",    ( 0.00, -3.60, 7.75), 2000, 1.50),
            ("_BL_L2_NorthC",    (-1.80,  3.90, 7.75), 2000, 1.50),
            # Level 3 Panoramic Crew Sky-Lounge & Observatory Deck (warm cathedral glow B >= 0.88!)
            ("_BL_L3_Halo",      (-1.50, -0.30, 13.00), 3400, 2.10),
            ("_BL_L3_West",      (-5.40,  0.20, 12.60), 2200, 1.60),
            ("_BL_L3_EastS",     ( 4.40, -2.20, 12.60), 2400, 1.60),
            ("_BL_L3_North",     (-1.20,  3.50, 12.60), 2200, 1.60),
            ("_BL_L3_StairTop",  ( 4.20,  3.80, 12.90), 2000, 1.50),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.78, 0.46)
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
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.08)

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
        if inlay_obj:
            inlay_obj.visible_diffuse = True
            inlay_obj.visible_shadow = True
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
            f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})",
            flush=True,
        )
        return lm_path


def measure_human_scale(shell_obj):
    deps = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(shell_obj, deps)]
    for nm in (
        "level1_ceiling", "level2_ceiling", "level3_ceiling",
        "sas_and_collar_liner", "interior_oak_stairs_and_trim", "interior_lab_and_stair_armor",
    ):
        o = bpy.data.objects.get(nm)
        if o:
            trees.append(BVHTree.FromObject(o, deps))

    def clear_at(x, y, z_fl):
        hits = [t.ray_cast(Vector((x, y, z_fl + 0.50)), Z_AXIS, 16.0)[0] for t in trees]
        zs = [h.z for h in hits if h is not None and h.z > z_fl + 1.0]
        return round(min(zs) - z_fl, 3) if zs else None

    return {
        "ceilings_clear_m": {
            "level1_atrium":     clear_at( 0.00,  0.00, FLOOR_L1_Z),
            "level2_science_lab":clear_at(-1.00,  0.00, FLOOR_L2_Z),
            "level3_sky_lounge": clear_at(-1.00,  0.00, FLOOR_L3_Z),
            "eva_sas_vestibule": clear_at( 0.00, -5.90, FLOOR_L1_Z),
            "west_collar_tube":  clear_at(-9.60,  0.00, FLOOR_L1_Z),
            "east_collar_tube":  clear_at( 9.60,  0.00, FLOOR_L1_Z),
        },
        "floors_z": [FLOOR_L1_Z, FLOOR_L2_Z, FLOOR_L3_Z],
        "stair_clear_width_m": round(STAIR_Y_A1 - STAIR_Y_A0, 3),
        "stair_max_riser_m": round((FLOOR_L3_Z - STAIR_MID2_Z) / 15.0, 4),
        "sas_depth_m": round(abs(SAS_INNER_Y - SAS_OUTER_Y), 3),
        "collar_face_x_m": COLLAR_FACE_X,
        "collar_pass_width_m": COLLAR_PASS_W,
    }


def main():
    os.environ["TMP"] = str(TMP_DEFAULT)
    os.environ["TEMP"] = str(TMP_DEFAULT)
    TMP_DEFAULT.mkdir(parents=True, exist_ok=True)

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_lunar_materials(a.scans)

    shell, stations, rings, openings, is_open, _ = build_three_tier_armor_shell(mats)
    ext_objs = build_exterior_armor_and_crown(mats)
    collar_objs, door_records = build_collars_sas_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    viewport_objs = build_planar_viewports_and_skylights(mats, stations, rings, openings)
    interior_objs = build_three_level_interiors_and_staircase(mats, stations, rings, is_open)

    all_objs = [shell, *ext_objs, *collar_objs, *viewport_objs, *interior_objs]
    total_tris = 0
    for o in all_objs:
        co = np.empty((len(o.data.vertices), 3), dtype="f4")
        o.data.vertices.foreach_get("co", co.ravel())
        if len(co):
            zmin = float(co[:, 2].min())
            if zmin < PLATFORM_Z:
                print(f"  [clamp Z>=0] {o.name}: zmin={zmin:.4f} -> 0.000", flush=True)
                co[:, 2] = np.maximum(co[:, 2], PLATFORM_Z)
                o.data.vertices.foreach_set("co", co.ravel())
                o.data.update()
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "lunar_hab_tower"
        print(f"  PART {o.name:34s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    print(
        f"LUNAR-HAB-TOWER ARCH: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"size=[{dx:.3f}, {dy:.3f}, {dz:.3f}]",
        flush=True,
    )
    if total_tris > 54000:
        raise ValueError(f"Architecture exceeds <= 54,000 LOD0 triangle budget ({total_tris})")
    if abs(lo[2]) > 0.005:
        raise ValueError(f"Platform datum violated: lo[2]={lo[2]:.4f} != 0.000")
    if not (
        abs(lo[0] + TARGET_HALF_X) <= 0.06
        and abs(hi[0] - TARGET_HALF_X) <= 0.06
        and abs(lo[1] + TARGET_HALF_Y) <= 0.06
        and abs(hi[1] - TARGET_HALF_Y) <= 0.06
        and abs(hi[2] - TARGET_Z_MAX) <= 0.06
    ):
        raise ValueError(
            f"Target bounds violated: got X=[{lo[0]:.4f},{hi[0]:.4f}], "
            f"Y=[{lo[1]:.4f},{hi[1]:.4f}], Z=[{lo[2]:.4f},{hi[2]:.4f}]"
        )

    human_scale = measure_human_scale(shell)
    print("HUMAN-SCALE AUDIT:", json.dumps(human_scale), flush=True)
    col_path = export_collision_and_walk_spec(shell, a.out)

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
        "id": "lunar_hab_tower",
        "kind": "habitat",
        "label": "Tour d'habitation & laboratoire lunaire",
        "floors": 3,
        "z_floor": FLOOR_L1_Z,
        "backend": "AAA Direction B 3-tier vertical titanium habitat & science lab tower + sintered regolith shielding + gold-MLI thermal panels + 2-door EVA SAS + synchronized -X/+X collars + 2K botanical living wall",
        "neural_mesh": False,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "collars": {
            "west": {
                "x": -COLLAR_FACE_X,
                "y": COLLAR_Y,
                "z_center": COLLAR_Z_CENTER,
                "floor_z": FLOOR_L1_Z,
                "walk_width_m": COLLAR_PASS_W,
            },
            "east": {
                "x": COLLAR_FACE_X,
                "y": COLLAR_Y,
                "z_center": COLLAR_Z_CENTER,
                "floor_z": FLOOR_L1_Z,
                "walk_width_m": COLLAR_PASS_W,
            },
        },
        "fittings": {
            "primary_entries": [[SAS_X, SAS_OUTER_Y, FLOOR_L1_Z]],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": len(door_records), "handle": len(door_records) * 2},
            "assemblies": {"primary_entry": ["door", "threshold", "handle"]},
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
        "human_scale": human_scale,
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: sha256_stream(Path(__file__)),
            "interactive_doors.py": sha256_stream(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": sha256_stream(Path(hst.__file__)),
            "shell_joinery.py": sha256_stream(Path(sj.__file__)),
            "furnished_contacts.py": sha256_stream(HERE / "furnished_contacts.py"),
            "lightmap_seams.py": sha256_stream(HERE / "lightmap_seams.py"),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (a.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(f"DONE -> {a.out / 'master.glb'} + source.json", flush=True)


if __name__ == "__main__":
    main()
