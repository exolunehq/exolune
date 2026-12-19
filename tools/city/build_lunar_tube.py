"""AAA Direction B ("steel and armour") pressurized corridor generator for `lunar_tube`
("Tube pressurisé", Moon 1 Spaceport — 14.000 x 3.984 x 4.564 m).

Faithful to `G:/ExoluneAssets/spatioport-lunaire-2026-11-14/inputs-b/b2_tube-clean.png`
and `b_terminal-clean.png`, engineered for exact `lunar_spaceport.py` street docking:
  - Exact shipped bounds: `X [-7.000, +7.000]` (14.000 m), `Y [-1.992, +1.992]` (3.984 m),
    `Z [0.000, 4.564]` (`lo[2] = 0.000`).
  - Cylinder axis: `Y = 0.000, Z_CENTER = 2.500 m`, aligned identically with `lunar_habitat`,
    `lunar_terminal`, and `lunar_greenhouse` docking collars.
  - Walkable pressurized corridor floor: flat `Z = 0.760 m`, clear width `2.14 m`
    (`Y in [-1.07, +1.07]`), sloped armored kickboards, vaulted ceiling apex `Z = 4.110 m`
    (`3.35 m` center headroom / `>= 2.60 m` at deck edges).
  - Seamless `TUBE_OVERLAP_M = 1.160 m` segment-to-segment telescoping coupler (`dx = 12.840 m`):
      * `-X` Female Outer Socket (`X in [-7.000, -5.840]`): heavy bolted collar (`R_ext = 1.915..1.975 m`,
        radial clamp brackets reaching `|Y| = 1.991 m` and `Z = 4.564 m`), recessed glowing amber
        docking-ring arc segments, wider female inner liner (`R_int = 1.660 m`, `Z_floor = 0.750 m`).
      * `+X` Male Inner Spigot (`X in [+5.840, +7.000]`): machined titanium spigot (`R_ext = 1.840 m`,
        `Z_keel = 0.610 m`) carrying the continuous inner corridor liner (`R_int = 1.610 m`) and
        flat floor (`Z = 0.760 m`).
      * When two segments overlap by `1.160 m`, every overlapping surface is strictly ordered with
        `10..135 mm` radial/vertical separation -> ZERO Z-fighting, ZERO dark slit, ZERO obstruction!
  - 5-bay main armored pressure barrel (`X in [-5.840, +5.840]`) with 10 true watertight circular
    porthole cutouts (`R = 0.420 m`, eye-level `Z = 2.460 m`, bolted bezels, recessed strictly
    planar quad `arch_glass` panes with `0.0000 mm` warp), 6 heavy bolted structural ring ribs,
    3 grounded heavy bolted steel saddle cradles (`X = -4.95, 0.00, +4.95`, strictly clear of
    the `1.160 m` overlap!), twin lower cylindrical armored conduits with glowing amber bars,
    and warm amber interior ceiling/floor guide lights + continuous brushed-titanium handrails
    + recessed wall telemetry screens & emergency life-support lockers.

Usage:
  blender -b -t 6 --python-exit-code 1 -P tools/city/build_lunar_tube.py -- \
      --out G:/ExoluneAssets/lune-aaa-2026-12-19/models/lunar_tube --bake --bake-samples 128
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

import furnished_contacts
import hero_shell_tripo as hst

# ---------------------------------------------------------------------------
# Constants, Provenance & Exact Lunar Spaceport Docking Contract
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"G:/ExoluneAssets/spatioport-lunaire-2026-11-14/drafts/lunar_tube/tripo-out/lunar-tube-6ba5bf3f/model.glb"
)
EXPECTED_TRIPO_SHA = "456fd7b2368dd67ca58c3193f9a5d7ab55fa7d429a1aee75658ef1fb3a01c3c4"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/gpu_shared.lock")

HALF_LEN = 7.000               # Exact X in [-7.000, +7.000] -> length = 14.000 m
TUBE_OVERLAP_M = 1.160         # Exact lunar_spaceport.py TUBE_OVERLAP_M
BAY_SPAN_HALF = HALF_LEN - TUBE_OVERLAP_M  # 5.840 m -> 5 bays of 2.336 m each!
NUM_BAYS = 5
BAY_LEN = (2.0 * BAY_SPAN_HALF) / NUM_BAYS  # 2.336 m

Z_CENTER = 2.500               # Exact shared collar axis with lunar_habitat / terminal / greenhouse
Z_FLOOR = 0.760                # Exact shared walkable corridor deck height
Z_FLOOR_FEMALE = 0.750         # -10 mm in -X female socket -> ZERO floor Z-fighting on 1.16 m overlap
Y_FLOOR_HALF = 1.070           # 2.140 m clear flat walkable deck width
Y_FLOOR_FEMALE = 1.110         # +40 mm wider female inner wall -> ZERO wall Z-fighting on overlap

R_INT_MAIN = 1.610             # Inner vault radius (main & +X male spigot) -> apex Z = 4.110 m
R_INT_FEMALE = 1.660           # Female inner socket liner (+50 mm outside male inner liner)
R_EXT_MAIN = 1.860             # Main armored barrel outer radius
R_EXT_MALE = 1.840             # +X male spigot outer radius (-20 mm step, fits cleanly inside female socket)
R_EXT_RIB = 1.960              # Heavy structural ring ribs outer radius
R_EXT_COLLAR_TROUGH = 1.915    # Female collar recessed amber trough radius (+75 mm outside male spigot!)
R_EXT_COLLAR_FLANGE = 1.975    # Female collar twin outer flanges radius

Z_PORT = 2.460                 # Eye-level circular portholes (Walker eye = 0.76 + 1.68 = 2.44 m)
R_PORT = 0.420                 # Circular porthole clear aperture radius (0.84 m diameter)
PORT_PATCH_HALF = 0.500        # 1.00 x 1.00 m clean quad bay around each circular porthole
PORT_GLASS_Y = 1.700           # Strictly planar glass plane well inside [1.553..1.802] hull thickness

PORT_XS = [-BAY_SPAN_HALF + (i + 0.5) * BAY_LEN for i in range(NUM_BAYS)]
# [-4.672, -2.336, 0.000, +2.336, +4.672]
RIB_XS = [-BAY_SPAN_HALF + i * BAY_LEN for i in range(NUM_BAYS + 1)]
# [-5.840, -3.504, -1.168, +1.168, +3.504, +5.840]
CRADLE_XS = [-4.950, 0.000, +4.950]  # Strictly inside [-5.840, +5.840] -> zero cradle overlap!

# Upper vault angular stations (degrees from +Y horizontal, mirrored for -Y)
UPPER_ANGLES_DEG = [28.0, 40.5, 53.0, 65.5, 78.0]
PORT_Z_STATIONS = [Z_PORT - PORT_PATCH_HALF + k * (PORT_PATCH_HALF * 0.5) for k in range(5)]
# [1.960, 2.210, 2.460, 2.710, 2.960]

MAX_LOD0_TRIS = 36000


# ---------------------------------------------------------------------------
# Blocking Shared GPU Lock (PID-checked) & Hashing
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
def gpu_lock(lock_path: Path = GPU_LOCK_PATH, owner: str = "lunar-tube", poll_s: float = 3.0):
    target = Path(lock_path)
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
# Direction B ("Steel and Armour") 2K PBR Materials
# ---------------------------------------------------------------------------
def build_lunar_materials(scans: Path):
    """Calibrated Direction B cool titanium-steel + warm pressurized amber interior palette.

    Uses ONLY verified 2K Poly Haven scans from G:/ExoluneAssets/arch-scans (`metal_plate_02`
    and `white_plaster_02`). `tex_mix` is calibrated against measured linear albedos so steel
    reads clean cool gunmetal-titanium (zero rust-brown cast) with crisp 2K normal & ORM detail.
    """
    return {
        "armor_steel_main": hst.make_pbr_material(
            "armor_steel_main", "ceramic",
            tint=(0.40, 0.42, 0.46), rough=0.38, metal=0.76,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.32, tex_mix=0.26,
        ),
        "armor_steel_rib": hst.make_pbr_material(
            "armor_steel_rib", "bronze",
            tint=(0.22, 0.24, 0.28), rough=0.34, metal=0.82,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.36, tex_mix=0.30,
        ),
        "armor_steel_dark": hst.make_pbr_material(
            "armor_steel_dark", "bronze",
            tint=(0.11, 0.12, 0.14), rough=0.52, metal=0.52,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.24, tex_mix=0.28,
        ),
        "satin_titanium": hst.make_pbr_material(
            "satin_titanium", "satin_metal",
            tint=(0.64, 0.66, 0.70), rough=0.24, metal=0.90,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.16, tex_mix=0.20,
        ),
        "interior_liner": hst.make_pbr_material(
            "interior_liner", "ceramic",
            tint=(0.78, 0.75, 0.71), rough=0.48, metal=0.06,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.08, tex_mix=0.16,
        ),
        "interior_wall_trim": hst.make_pbr_material(
            "interior_wall_trim", "ceramic",
            tint=(0.44, 0.46, 0.49), rough=0.44, metal=0.16,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.22, tex_mix=0.22,
        ),
        "corridor_deck": hst.make_pbr_material(
            "corridor_deck", "ceramic",
            tint=(0.38, 0.40, 0.43), rough=0.50, metal=0.14,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.36, tex_mix=0.26,
        ),
        "hazard_amber": hst.make_pbr_material(
            "hazard_amber", "teal",
            tint=(0.82, 0.50, 0.08), rough=0.42, metal=0.08,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.06, tex_mix=0.12,
        ),
        "amber_light_ext": hst.make_pbr_material(
            "amber_light_ext", "light",
            tint=(1.00, 0.40, 0.03), rough=0.18, metal=0.0,
            emission=(1.00, 0.40, 0.03), emission_strength=6.2,
        ),
        "amber_light_int": hst.make_pbr_material(
            "amber_light_int", "light",
            tint=(1.00, 0.62, 0.16), rough=0.18, metal=0.0,
            emission=(1.00, 0.62, 0.16), emission_strength=6.2,
        ),
        "arch_glass": hst.make_pbr_material(
            "arch_glass", "arch_glass",
            tint=(0.86, 0.91, 0.96), rough=0.05, metal=0.0, alpha=0.22, ior=1.52,
        ),
        "telemetry_screen": hst.make_pbr_material(
            "telemetry_screen", "control_screen",
            tint=(0.12, 0.36, 0.36), rough=0.18, metal=0.08,
            emission=(0.12, 0.72, 0.66), emission_strength=2.4,
        ),
        "service_hatch": hst.make_pbr_material(
            "service_hatch", "service_panel",
            tint=(0.36, 0.38, 0.42), rough=0.40, metal=0.68,
        ),
    }


# ---------------------------------------------------------------------------
# BMesh Geometry Helpers
# ---------------------------------------------------------------------------
def add_box(bm: bmesh.types.BMesh, center, size, rot=None, mat_idx=0):
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=verts)
    vset = set(verts)
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
    return verts


def add_beveled_box(bm: bmesh.types.BMesh, center, size, bevel=0.015, rot=None, mat_idx=0):
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    M = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=verts)
    vset = set(verts)
    edges = [e for e in bm.edges if e.verts[0] in vset and e.verts[1] in vset]
    if bevel > 1e-4:
        b = min(bevel, min(size) * 0.35)
        bev = bmesh.ops.bevel(
            bm, geom=edges, offset=b, offset_type="OFFSET", segments=1,
            profile=0.5, affect="EDGES", clamp_overlap=True,
        )
        vset = {v for v in vset if v.is_valid}
        vset.update(v for v in bev["verts"] if v.is_valid)
    MT = Matrix.Translation(Vector(center))
    if rot is not None:
        MT = MT @ rot
    vlist = [v for v in vset if v.is_valid]
    bmesh.ops.transform(bm, matrix=MT, verts=vlist)
    vset = set(vlist)
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
    return vlist


def add_cylinder(bm: bmesh.types.BMesh, p0, p1, r0, r1=None, segs=16, cap=True, mat_idx=0):
    if r1 is None:
        r1 = r0
    v0, v1 = Vector(p0), Vector(p1)
    axis = v1 - v0
    length = axis.length
    if length < 1e-6:
        return []
    z_dir = axis.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_dir.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_dir = ref.cross(z_dir).normalized()
    y_dir = z_dir.cross(x_dir).normalized()
    ring0, ring1 = [], []
    for k in range(segs):
        a = math.tau * k / segs
        ca, sa = math.cos(a), math.sin(a)
        radial = x_dir * ca + y_dir * sa
        ring0.append(bm.verts.new(v0 + radial * r0))
        ring1.append(bm.verts.new(v1 + radial * r1))
    faces = []
    for k in range(segs):
        kn = (k + 1) % segs
        faces.append(bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k])))
    if cap:
        faces.append(bm.faces.new(list(reversed(ring0))))
        faces.append(bm.faces.new(ring1))
    for f in faces:
        f.material_index = mat_idx
    return ring0 + ring1


def add_extruded_poly_x(bm: bmesh.types.BMesh, x0, x1, yz_pts, mat_idx=0):
    """Extrude a closed 2D (y, z) polygon along X from x0 to x1 (CCW in YZ)."""
    n = len(yz_pts)
    r0 = [bm.verts.new((x0, y, z)) for y, z in yz_pts]
    r1 = [bm.verts.new((x1, y, z)) for y, z in yz_pts]
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((r0[i], r0[j], r1[j], r1[i])))
    faces.append(bm.faces.new(list(reversed(r0))))
    faces.append(bm.faces.new(r1))
    for f in faces:
        f.material_index = mat_idx
    return r0 + r1


def add_arc_ring_x(bm: bmesh.types.BMesh, x_profile, r_in_fn, r_out_fn, ang_start_deg, ang_end_deg,
                   segs, closed_circle=False, mat_idx=0):
    """Sweep a chamfered ring cross-section (list of (x, dr_in, dr_out)) around cylinder axis Z_CENTER.
    If `closed_circle=True`, wraps 360 deg without end caps; else caps start/end angles cleanly.
    `x_profile` is a closed loop of (x, r_scale_offset) around the ring's (X, R) cross-section!
    """
    m = len(x_profile)
    n_ang = segs if closed_circle else (segs + 1)
    rings = []
    for j in range(n_ang):
        t = j / segs
        ang = math.radians(ang_start_deg + t * (ang_end_deg - ang_start_deg))
        ca, sa = math.cos(ang), math.sin(ang)
        loop = []
        for x, r in x_profile:
            y = r * ca
            z = Z_CENTER + r * sa
            loop.append(bm.verts.new((x, y, z)))
        rings.append(loop)
    faces = []
    n_steps = segs if closed_circle else segs
    for j in range(n_steps):
        jn = (j + 1) % n_ang
        la, lb = rings[j], rings[jn]
        for i in range(m):
            inext = (i + 1) % m
            faces.append(bm.faces.new((la[i], la[inext], lb[inext], lb[i])))
    if not closed_circle:
        faces.append(bm.faces.new(list(reversed(rings[0]))))
        faces.append(bm.faces.new(rings[-1]))
    for f in faces:
        f.material_index = mat_idx
    return [v for r in rings for v in r]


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
                v0 = f.verts[0].co
                for k in range(1, len(f.verts) - 1):
                    vol += v0.dot(f.verts[k].co.cross(f.verts[k + 1].co))
            if vol < 0.0:
                bmesh.ops.reverse_faces(bm, faces=comp)
                flipped += 1
    bm.normal_update()
    return flipped


# ---------------------------------------------------------------------------
# Parametric Cross-Section Profile (32-Vertex Watertight Double-Walled Hull)
# ---------------------------------------------------------------------------
def _cyl_y(r: float, z: float) -> float:
    dz = z - Z_CENTER
    return math.sqrt(max(0.01, r * r - dz * dz))


def outer_ring_yz(r_ext: float, z_bot: float, y_keel_bot: float, y_keel_fl: float, y_keel_mid: float):
    """Return 32-vertex CCW (y, z) outer cross-section loop."""
    right = [
        (0.0, z_bot),                                     # 0: bottom center
        (0.54 * y_keel_bot, z_bot),                       # 1: bottom-right mid
        (y_keel_bot, z_bot),                              # 2: bottom-right keel corner
        (y_keel_fl, 0.760),                               # 3: floor-level outer wall
        (y_keel_mid, 1.350),                              # 4: lower armored flank mid
        (_cyl_y(r_ext, 1.700), 1.700),                    # 5: transition into circular barrel
    ]
    # 6..10: exact +Y porthole height stations Z in [1.960 .. 2.960]
    for z in PORT_Z_STATIONS:
        right.append((_cyl_y(r_ext, z), z))
    # 11..15: upper-right circular barrel arc
    for deg in UPPER_ANGLES_DEG:
        a = math.radians(deg)
        right.append((r_ext * math.cos(a), Z_CENTER + r_ext * math.sin(a)))
    crown = [(0.0, Z_CENTER + r_ext)]                     # 16: top apex
    left = [(-y, z) for (y, z) in reversed(right[1:])]    # 17..31: exact mirror
    pts = right + crown + left
    assert len(pts) == 32
    return pts


def inner_ring_yz(r_int: float, z_floor: float, y_floor: float, y_kick_mid: float):
    """Return 32-vertex CCW (y, z) inner corridor cross-section loop."""
    right = [
        (0.0, z_floor),                                   # 0: floor center
        (0.54 * y_floor, z_floor),                        # 1: floor right mid
        (y_floor, z_floor),                               # 2: floor right edge (2.14 m clear width!)
        (y_floor + 0.145, z_floor + 0.270),               # 3: lower canted kickboard base
        (y_kick_mid, 1.350),                              # 4: mid kickboard
        (_cyl_y(r_int, 1.700), 1.700),                    # 5: transition into circular pressure liner
    ]
    # 6..10: exact +Y porthole height stations Z in [1.960 .. 2.960]
    for z in PORT_Z_STATIONS:
        right.append((_cyl_y(r_int, z), z))
    # 11..15: upper-right vaulted ceiling arc
    for deg in UPPER_ANGLES_DEG:
        a = math.radians(deg)
        right.append((r_int * math.cos(a), Z_CENTER + r_int * math.sin(a)))
    crown = [(0.0, Z_CENTER + r_int)]                     # 16: ceiling apex (Z = 4.110 m)
    left = [(-y, z) for (y, z) in reversed(right[1:])]    # 17..31: exact mirror
    pts = right + crown + left
    assert len(pts) == 32
    return pts


def build_hull_x_stations():
    """Return ordered list of dicts describing every X ring along [-7.000, +7.000]."""
    stations = []

    def add(x, zone, r_ext, r_int, z_floor, y_floor, y_kick, z_bot, y_kb, y_kf, y_km, tag="barrel"):
        stations.append(dict(
            x=round(x, 5), zone=zone, r_ext=r_ext, r_int=r_int,
            z_floor=z_floor, y_floor=y_floor, y_kick=y_kick,
            z_bot=z_bot, y_kb=y_kb, y_kf=y_kf, y_km=y_km, tag=tag,
        ))

    def female(x, r_ext, tag="female"):
        add(x, "female", r_ext, R_INT_FEMALE, Z_FLOOR_FEMALE, Y_FLOOR_FEMALE, 1.420,
            0.580, 1.280, 1.390, 1.660, tag=tag)

    def main_st(x, r_ext=R_EXT_MAIN, tag="barrel"):
        add(x, "main", r_ext, R_INT_MAIN, Z_FLOOR, Y_FLOOR_HALF, 1.360,
            0.580, 1.240, 1.350, 1.590, tag=tag)

    def male(x, r_ext=R_EXT_MALE, tag="male"):
        add(x, "male", r_ext, R_INT_MAIN, Z_FLOOR, Y_FLOOR_HALF, 1.360,
            0.610, 1.200, 1.310, 1.560, tag=tag)

    # 1. -X Female Outer Docking Collar Socket (X in [-7.000, -5.840])
    # Front capture lip chamfer meets Segment A's +5.840 rib cleanly with zero Z-fighting!
    female(-7.000, 1.940, "female_lip")
    female(-6.994, 1.965, "female_flange")
    female(-6.800, 1.975, "female_flange")
    female(-6.580, 1.975, "female_flange")
    female(-6.540, R_EXT_COLLAR_TROUGH, "female_trough")
    female(-6.300, R_EXT_COLLAR_TROUGH, "female_trough")
    female(-6.260, 1.975, "female_flange")
    female(-6.020, 1.975, "female_flange")
    female(-5.980, 1.945, "female_neck")
    female(-5.848, 1.945, "female_neck")

    # 2. Main 5-Bay Armored Pressure Barrel (X in [-5.840, +5.840])
    # Micro-bevel transition at -5.838 (just 2 mm past Segment A tip x_A=+7.000!)
    main_st(-5.838, R_EXT_MAIN, "rib_seat")
    for b in range(NUM_BAYS):
        x_lo = RIB_XS[b]
        x_hi = RIB_XS[b + 1]
        xc = PORT_XS[b]
        if b > 0:
            main_st(x_lo, R_EXT_MAIN, "rib_seat")
        main_st(x_lo + 0.160, R_EXT_MAIN, "barrel")
        # Subtle recessed armor panel groove flanking each bay
        main_st(x_lo + 0.300, R_EXT_MAIN - 0.012, "seam_groove")
        main_st(x_lo + 0.340, R_EXT_MAIN, "barrel")
        # 5 exact porthole X stations (4 horizontal quads across each 1.00 m square patch!)
        for k in range(5):
            px = xc - PORT_PATCH_HALF + k * (PORT_PATCH_HALF * 0.5)
            main_st(px, R_EXT_MAIN, f"port_{b}_{k}")
        main_st(x_hi - 0.340, R_EXT_MAIN, "barrel")
        main_st(x_hi - 0.300, R_EXT_MAIN - 0.012, "seam_groove")
        main_st(x_hi - 0.160, R_EXT_MAIN, "barrel")
    main_st(+5.836, R_EXT_MAIN, "rib_seat")

    # 3. +X Male Docking Spigot (X in [+5.840, +7.000])
    # Steps 20 mm inward so it telescopes cleanly inside next segment's female socket!
    male(+5.842, R_EXT_MALE, "male_neck")
    male(+6.120, R_EXT_MALE, "male_barrel")
    male(+6.480, R_EXT_MALE, "male_barrel")
    male(+6.540, 1.852, "male_band")
    male(+6.820, 1.852, "male_band")
    male(+6.860, R_EXT_MALE, "male_tip")
    male(+7.000, R_EXT_MALE, "male_tip")

    return stations


# ---------------------------------------------------------------------------
# Part 1: Watertight Double-Walled Armored Pressure Hull + 10 Porthole Cutouts
# ---------------------------------------------------------------------------
def build_pressure_hull(mats):
    bm = bmesh.new()
    mat_list = [
        mats["armor_steel_main"],   # 0: exterior armor hull plates
        mats["armor_steel_rib"],    # 1: exterior collar flanges & male spigot band
        mats["armor_steel_dark"],   # 2: recessed panel grooves, collar trough, outer porthole reveals
        mats["interior_liner"],     # 3: bright pressurized interior upper walls & ceiling vault
        mats["interior_wall_trim"], # 4: lower sloped kickboards & inner porthole reveals
        mats["corridor_deck"],      # 5: walkable corridor floor deck (Z = 0.760 m)
    ]

    stations = build_hull_x_stations()
    n_st = len(stations)
    n_ring = 32

    out_rings = []
    in_rings = []
    for st in stations:
        oyz = outer_ring_yz(st["r_ext"], st["z_bot"], st["y_kb"], st["y_kf"], st["y_km"])
        iyz = inner_ring_yz(st["r_int"], st["z_floor"], st["y_floor"], st["y_kick"])
        out_rings.append([bm.verts.new((st["x"], y, z)) for (y, z) in oyz])
        in_rings.append([bm.verts.new((st["x"], y, z)) for (y, z) in iyz])

    # Identify exact (station_index, ring_index) cells belonging to the 10 porthole cutouts
    # Right (+Y) porthole patch: ring indices 6..10 (4 segments: 6,7,8,9)
    # Left  (-Y) porthole patch: ring indices 22..26 (4 segments: 22,23,24,25)
    port_x_starts = {}
    for s_idx, st in enumerate(stations):
        if st["tag"].startswith("port_") and st["tag"].endswith("_0"):
            b_idx = int(st["tag"].split("_")[1])
            port_x_starts[b_idx] = s_idx

    skip_cells = set()
    for b_idx, s0 in port_x_starts.items():
        for ds in range(4):
            for ri in (6, 7, 8, 9, 22, 23, 24, 25):
                skip_cells.add((s0 + ds, ri))

    def outer_face_mat(s_idx, ri):
        t0 = stations[s_idx]["tag"]
        t1 = stations[s_idx + 1]["tag"]
        if t0 == "female_trough" and t1 == "female_trough":
            return 2  # dark recessed amber-ring channel
        if "seam_groove" in (t0, t1):
            return 2  # crisp recessed armor plate seam
        if stations[s_idx]["zone"] == "female" or t0 in ("male_band", "male_tip"):
            return 1  # gunmetal collar/spigot armor
        if ri in (0, 1, 2, 3, 28, 29, 30, 31):
            return 1  # darker lower armored belly keel
        return 0      # cool brushed titanium-steel armor plate

    def inner_face_mat(ri):
        if ri in (0, 1, 30, 31):
            return 5  # walkable corridor deck floor (Y in [-1.07, +1.07])
        if ri in (2, 3, 4, 27, 28, 29):
            return 4  # lower canted gunmetal kickboards
        return 3      # bright warm-satin ceramic pressurized liner

    # Build outer & inner hull quads (skipping the 10 4x4 porthole openings)
    for s in range(n_st - 1):
        for ri in range(n_ring):
            if (s, ri) in skip_cells:
                continue
            rn = (ri + 1) % n_ring
            # Outer face (outward normal)
            fo = bm.faces.new((
                out_rings[s][ri], out_rings[s][rn],
                out_rings[s + 1][rn], out_rings[s + 1][ri],
            ))
            fo.material_index = outer_face_mat(s, ri)
            # Inner face (inward normal toward pressurized corridor)
            fi = bm.faces.new((
                in_rings[s][ri], in_rings[s + 1][ri],
                in_rings[s + 1][rn], in_rings[s][rn],
            ))
            fi.material_index = inner_face_mat(ri)

    # Cap the two open annular docking ring ends (-X at s=0, +X at s=n_st-1)
    for ri in range(n_ring):
        rn = (ri + 1) % n_ring
        # -X end rim (normal -X)
        f_neg = bm.faces.new((out_rings[0][ri], in_rings[0][ri], in_rings[0][rn], out_rings[0][rn]))
        f_neg.material_index = 1
        # +X end rim (normal +X)
        f_pos = bm.faces.new((out_rings[-1][ri], out_rings[-1][rn], in_rings[-1][rn], in_rings[-1][ri]))
        f_pos.material_index = 1

    # Stitch all 10 true circular porthole cutouts (16-sided quad rings bridged through wall!)
    for b_idx, s0 in port_x_starts.items():
        xc = PORT_XS[b_idx]
        for side_sign, r_start in ((+1.0, 6), (-1.0, 22)):
            # Collect exact 16-vertex square boundary loop around the 4x4 hole in CCW order
            # when viewed from OUTSIDE the hull along +side_sign*Y!
            if side_sign > 0:
                # Looking from +Y toward -Y: right is -X, up is +Z, left is +X, down is -Z.
                # CCW from outside: bottom (s0+4..s0, r=6), left-side (s0, r=6..10),
                # top (s0..s0+4, r=10), right-side (s0+4, r=10..6) -> let's order by angle
                # theta = atan2(z - Z_PORT, (x - xc) * (-side_sign)) so both sides share exact CCW!
                sq_coords = (
                    [(s0 + 4 - k, r_start) for k in range(4)] +        # bottom (+X -> -X)
                    [(s0, r_start + k) for k in range(4)] +            # -X edge (bottom -> top)
                    [(s0 + k, r_start + 4) for k in range(4)] +        # top (-X -> +X)
                    [(s0 + 4, r_start + 4 - k) for k in range(4)]      # +X edge (top -> bottom)
                )
            else:
                # On -Y side, r_start=22 is Z=2.96 (top) and r_start+4=26 is Z=1.96 (bottom)!
                # Looking from -Y toward +Y: right is +X, up is +Z.
                # CCW from outside (-Y): bottom (s0..s0+4, r=26), right (+X, r=26..22),
                # top (s0+4..s0, r=22), left (-X, r=22..26).
                sq_coords = (
                    [(s0 + k, r_start + 4) for k in range(4)] +        # bottom (-X -> +X)
                    [(s0 + 4, r_start + 4 - k) for k in range(4)] +    # +X edge (bottom -> top)
                    [(s0 + 4 - k, r_start) for k in range(4)] +        # top (+X -> -X)
                    [(s0, r_start + k) for k in range(4)]              # -X edge (top -> bottom)
                )

            out_sq = [out_rings[si][ri] for (si, ri) in sq_coords]
            in_sq = [in_rings[si][ri] for (si, ri) in sq_coords]

            # Match each square boundary vertex's exact radial direction to build 3 circular rings:
            # 1) outer circular porthole rim (projected onto R_EXT_MAIN cylinder)
            # 2) recessed glass-seat tunnel ring (constant Y = side_sign * PORT_GLASS_Y, R = R_PORT)
            # 3) inner circular porthole rim (projected onto R_INT_MAIN cylinder)
            out_circ = []
            mid_circ = []
            in_circ = []
            for ov in out_sq:
                dx = ov.co.x - xc
                dz = ov.co.z - Z_PORT
                ang = math.atan2(dz, dx)
                cx = xc + R_PORT * math.cos(ang)
                cz = Z_PORT + R_PORT * math.sin(ang)
                cy_out = side_sign * _cyl_y(R_EXT_MAIN, cz)
                cy_mid = side_sign * PORT_GLASS_Y
                cy_in = side_sign * _cyl_y(R_INT_MAIN, cz)
                out_circ.append(bm.verts.new((cx, cy_out, cz)))
                mid_circ.append(bm.verts.new((cx, cy_mid, cz)))
                in_circ.append(bm.verts.new((cx, cy_in, cz)))

            # Stitch: out_sq -> out_circ -> mid_circ -> in_circ -> in_sq (100% quad manifold!)
            for k in range(16):
                kn = (k + 1) % 16
                # Outer collar surround plate
                f1 = bm.faces.new((out_sq[k], out_sq[kn], out_circ[kn], out_circ[k]))
                f1.material_index = 0
                # Outer half of deep porthole reveal tunnel
                f2 = bm.faces.new((out_circ[k], out_circ[kn], mid_circ[kn], mid_circ[k]))
                f2.material_index = 2
                # Inner half of porthole reveal tunnel
                f3 = bm.faces.new((mid_circ[k], mid_circ[kn], in_circ[kn], in_circ[k]))
                f3.material_index = 4
                # Inner cabin surround plate
                f4 = bm.faces.new((in_circ[k], in_circ[kn], in_sq[kn], in_sq[k]))
                f4.material_index = 3

    # Remove the unused interior vertices from the 10 skipped 4x4 porthole grids
    unused = [v for v in bm.verts if not v.link_faces]
    if unused:
        bmesh.ops.delete(bm, geom=unused, context="VERTS")

    flipped = enforce_outward_closed_components(bm)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    bnd = sum(1 for e in bm.edges if e.is_boundary)
    print(f"  Hull topology: verts={len(bm.verts)}, faces={len(bm.faces)}, nonman={nonman}, boundary={bnd}, flipped={flipped}", flush=True)
    if nonman != 0 or bnd != 0:
        raise ValueError(f"Lunar_Tube_Hull is not watertight manifold! nonman={nonman}, boundary={bnd}")

    obj = hst.link_mesh("Lunar_Tube_Hull", bm, mat_list, smooth=True, sharp_deg=34.0, uv_scale=0.45)
    return obj


# ---------------------------------------------------------------------------
# Part 2: Heavy Bolted Ring Ribs, Collar Clamp Brackets, Porthole Bezels & Bolts
# ---------------------------------------------------------------------------
def build_external_ribs_and_clamps(mats):
    bm = bmesh.new()
    mat_list = [
        mats["armor_steel_rib"],   # 0: heavy dark gunmetal ribs, collar clamps, bezels
        mats["satin_titanium"],    # 1: machined bolts & locking pins
        mats["armor_steel_dark"],  # 2: recessed bolt channels & inner bezel gaskets
    ]

    # 1. Six heavy chamfered external structural ring ribs along main barrel
    # Rib 0 spans [-5.838, -5.560], interior ribs span [rx - 0.140, rx + 0.140],
    # Rib 5 spans [+5.560, +5.836] (chamfered flush to +5.840 so zero overlap with next tube!)
    for idx, rx in enumerate(RIB_XS):
        if idx == 0:
            x0, x1 = -5.838, -5.560
        elif idx == len(RIB_XS) - 1:
            x0, x1 = +5.560, +5.836
        else:
            x0, x1 = rx - 0.140, rx + 0.140
        xc_rib = 0.5 * (x0 + x1)
        ch = 0.032
        r_in = R_EXT_MAIN - 0.020
        r_out = R_EXT_RIB
        prof = [
            (x0, r_in),
            (x1, r_in),
            (x1, r_out - 0.025),
            (x1 - ch, r_out),
            (x0 + ch, r_out),
            (x0, r_out - 0.025),
        ]
        # Sweep over the upper/side 256 degrees (-38° to +218°, stopping cleanly into lower keel/cradles)
        add_arc_ring_x(bm, prof, None, None, -36.0, 216.0, segs=28, closed_circle=False, mat_idx=0)

        # Machined bolted clamp lug blocks + hex bolt pairs around each rib (b2_tube-clean.png!)
        for deg in (-20.0, 22.0, 62.0, 90.0, 118.0, 158.0, 200.0):
            ang = math.radians(deg)
            ca, sa = math.cos(ang), math.sin(ang)
            r_lug = r_out + 0.014
            # Local frame: X along tube, Y tangent, Z radial outward
            # Rotation around X by (deg - 90 deg) maps local +Z to radial (ca, sa)
            rot_x = Matrix.Rotation(ang - math.pi * 0.5, 4, "X")
            center = (xc_rib, r_lug * ca, Z_CENTER + r_lug * sa)
            # Keep side lugs strictly <= 1.990 m in |Y| and top lug <= 4.49 m (collar top hits 4.564)
            add_beveled_box(bm, center, (0.24, 0.19, 0.038), bevel=0.008, rot=rot_x, mat_idx=0)
            # Twin machined titanium hex bolts flanking each rib lug
            for b_side in (-0.060, +0.060):
                b_local = Vector((b_side, 0.0, 0.026))
                b_world = Vector(center) + (rot_x.to_3x3() @ b_local)
                n_rad = Vector((0.0, ca, sa))
                add_cylinder(bm, b_world - n_rad * 0.012, b_world + n_rad * 0.014, 0.022, 0.019, segs=6, mat_idx=1)

        # Lower bolted side flank gussets tying each rib cleanly into the lower armored keel
        for sy in (-1.0, 1.0):
            add_beveled_box(bm, (xc_rib, sy * 1.56, 1.32), (0.22, 0.16, 0.42), bevel=0.012, mat_idx=0)

    # 1b. Longitudinal segmented armor-plate seam ribs along upper barrel (b2_tube-clean.png detail!)
    for deg in (38.0, 74.0, 106.0, 142.0):
        ang = math.radians(deg)
        ca, sa = math.cos(ang), math.sin(ang)
        rot_x = Matrix.Rotation(ang - math.pi * 0.5, 4, "X")
        r_seam = R_EXT_MAIN + 0.008
        for b in range(NUM_BAYS):
            xc = PORT_XS[b]
            add_beveled_box(bm, (xc, r_seam * ca, Z_CENTER + r_seam * sa), (BAY_LEN - 0.30, 0.052, 0.022),
                            bevel=0.005, rot=rot_x, mat_idx=2)

    # 2. Iconic -X Female Docking Collar Heavy Radial Clamp Brackets (exact b2_tube-clean.png silhouette!)
    # Top 12 o'clock clamp reaches exact Z = 4.564 m!
    # Left/Right 3 & 9 o'clock clamps reach exact |Y| = 1.991 m!
    collar_xc = -6.420
    for deg in (0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 315.0):
        ang = math.radians(deg)
        ca, sa = math.cos(ang), math.sin(ang)
        rot_x = Matrix.Rotation(ang - math.pi * 0.5, 4, "X")
        if abs(deg - 90.0) < 1.0:
            # Top 12 o'clock master docking lock block -> hits exact Z = 4.564 m (2.500 + 2.064)
            r_mid = 1.992
            h_rad = 0.140   # outer face at 2.062 -> Z = 4.5640 m with bolt head!
            w_tan = 0.360
        elif deg in (0.0, 180.0):
            # Side 3 & 9 o'clock horizontal lock clamps -> hits exact |Y| = 1.991 m!
            r_mid = 1.944
            h_rad = 0.090   # outer face at 1.989 -> |Y| = 1.991 m with bolt head!
            w_tan = 0.300
        else:
            # Diagonal 45° clamp shoes framing the 6 glowing amber docking collar arcs
            r_mid = 1.948
            h_rad = 0.084   # outer face at 1.990 m
            w_tan = 0.280
        center = (collar_xc, r_mid * ca, Z_CENTER + r_mid * sa)
        add_beveled_box(bm, center, (0.940, w_tan, h_rad), bevel=0.014, rot=rot_x, mat_idx=0)
        # 4 heavy titanium lock bolts per collar clamp bracket
        n_rad = Vector((0.0, ca, sa))
        for bx in (-0.34, +0.34):
            for bt in (-0.085, +0.085):
                b_pos = Vector(center) + (rot_x.to_3x3() @ Vector((bx, bt, h_rad * 0.5 - 0.002)))
                # Clamp bolt tip slightly inward on top/side extremes so exact bounds stay 4.564 / 1.991
                b_tip = 0.004 if (abs(deg - 90.0) < 1.0 or deg in (0.0, 180.0)) else 0.016
                add_cylinder(bm, b_pos - n_rad * 0.010, b_pos + n_rad * b_tip, 0.024, 0.021, segs=6, mat_idx=1)

    # 3. 10 Heavy Bolted Circular Porthole Bezels (5 on -Y, 5 on +Y — signature of b2_tube-clean.png!)
    for px in PORT_XS:
        for sy in (-1.0, 1.0):
            segs_p = 20
            r_in = R_PORT - 0.004
            r_mid_in = R_PORT + 0.040
            r_out = R_PORT + 0.135
            # Build closed 4-point cross-section swept around circular porthole conformed to cylinder!
            rings = []
            for k in range(segs_p):
                a = math.tau * k / segs_p
                ca, sa = math.cos(a), math.sin(a)
                # Conform each radial station to the outer curved hull cylinder
                loop = []
                for rad, protrude in (
                    (r_in, -0.025),
                    (r_in, +0.052),
                    (r_mid_in, +0.066),
                    (r_out - 0.018, +0.056),
                    (r_out, +0.022),
                    (r_out, -0.022),
                ):
                    vx = px + rad * ca
                    vz = Z_PORT + rad * sa
                    vy = sy * (_cyl_y(R_EXT_MAIN, vz) + protrude)
                    loop.append(bm.verts.new((vx, vy, vz)))
                rings.append(loop)
            m = len(rings[0])
            for k in range(segs_p):
                kn = (k + 1) % segs_p
                la, lb = rings[k], rings[kn]
                for i in range(m):
                    inext = (i + 1) % m
                    if sy > 0:
                        f = bm.faces.new((la[i], lb[i], lb[inext], la[inext]))
                    else:
                        f = bm.faces.new((la[i], la[inext], lb[inext], lb[i]))
                    f.material_index = 2 if i == 0 else 0
            # 8 machined hex bolts evenly spaced around each porthole bezel!
            for bk in range(8):
                ba = math.tau * (bk + 0.5) / 8.0
                bx = px + (R_PORT + 0.088) * math.cos(ba)
                bz = Z_PORT + (R_PORT + 0.088) * math.sin(ba)
                by = sy * (_cyl_y(R_EXT_MAIN, bz) + 0.052)
                n_out = Vector((0.0, sy * _cyl_y(R_EXT_MAIN, bz), bz - Z_CENTER)).normalized()
                add_cylinder(bm, Vector((bx, by, bz)) - n_out * 0.010,
                             Vector((bx, by, bz)) + n_out * 0.016, 0.020, 0.017, segs=6, mat_idx=1)

    enforce_outward_closed_components(bm)
    obj = hst.link_mesh("External_Armor_Ribs_And_Clamps", bm, mat_list, smooth=True, sharp_deg=36.0, uv_scale=0.6)
    return obj


# ---------------------------------------------------------------------------
# Part 3: 3 Grounded Heavy Steel Saddle Cradles & Twin Armored Conduit Pipes
# ---------------------------------------------------------------------------
def build_cradles_and_conduits(mats):
    bm = bmesh.new()
    mat_list = [
        mats["armor_steel_rib"],   # 0: heavy steel saddle legs & conduit pipes
        mats["armor_steel_dark"],  # 1: grounded base pad footplates & recessed light pockets
        mats["satin_titanium"],    # 2: anchor bolts & cylindrical conduit coupling collars
    ]

    # 3 grounded heavy steel saddle cradles at X = -4.95, 0.00, +4.95 (clear of 1.16 m overlap!)
    for cx in CRADLE_XS:
        # Grounded heavy rectangular base anchor slab sitting dead-flat on Z = 0.000!
        add_beveled_box(bm, (cx, 0.0, 0.065), (1.36, 3.68, 0.130), bevel=0.016, mat_idx=1)
        # Upper beveled base flange collar
        add_beveled_box(bm, (cx, 0.0, 0.165), (1.22, 3.50, 0.095), bevel=0.014, mat_idx=0)
        # Solid structural cross-beam spanning under the tube keel (Z = 0.13..0.64 m)
        add_beveled_box(bm, (cx, 0.0, 0.390), (0.98, 2.74, 0.500), bevel=0.018, mat_idx=0)

        # Left & Right sculpted heavy sloped saddle leg towers (b2_tube-clean.png!)
        for sy in (-1.0, 1.0):
            # Trapezoidal profile in (Y, Z) extruded along X for chunky sloped armored leg
            leg_poly = [
                (sy * 1.12, 0.18),
                (sy * 1.78, 0.18),
                (sy * 1.74, 0.62),
                (sy * 1.66, 1.18),
                (sy * 1.72, 1.48),
                (sy * 1.50, 1.62),
                (sy * 1.24, 1.38),
                (sy * 1.12, 0.72),
            ]
            if sy < 0:
                leg_poly = list(reversed(leg_poly))
            add_extruded_poly_x(bm, cx - 0.48, cx + 0.48, leg_poly, mat_idx=0)

            # Rounded top shoulder hood wrapping the horizontal conduit pipe at Z=1.18..1.52
            add_beveled_box(bm, (cx, sy * 1.56, 1.26), (1.08, 0.42, 0.56), bevel=0.045, mat_idx=0)
            # Recessed dark shadow bezels framing the twin horizontal amber saddle bars
            add_box(bm, (cx, sy * 1.72, 0.74), (0.64, 0.06, 0.13), mat_idx=1)
            add_box(bm, (cx, sy * 1.76, 0.30), (0.74, 0.06, 0.13), mat_idx=1)

            # Heavy machined anchor bolts along the base footplate edge
            for bx in (-0.54, -0.22, +0.22, +0.54):
                add_cylinder(bm, (cx + bx, sy * 1.76, 0.115), (cx + bx, sy * 1.76, 0.158),
                             0.030, 0.026, segs=6, mat_idx=2)

    # Twin heavy horizontal cylindrical armored conduit manifolds spanning West <-> Center <-> East cradles
    # Strictly inside X in [-5.30, +5.30] -> zero overlap on 2-segment docking!
    pipe_z = 1.180
    pipe_y = 1.600
    pipe_r = 0.145
    for sy in (-1.0, 1.0):
        # Continuous heavy steel utility pipe between West and East saddle towers
        add_cylinder(bm, (-5.42, sy * pipe_y, pipe_z), (+5.42, sy * pipe_y, pipe_z),
                     pipe_r, pipe_r, segs=16, mat_idx=0)
        # Machined bolted cylindrical pipe coupling collars flanking every cradle, mid-bay & end caps!
        for k_x in (-5.46, -4.32, -2.475, -0.64, +0.64, +2.475, +4.32, +5.46):
            add_cylinder(bm, (k_x - 0.10, sy * pipe_y, pipe_z), (k_x + 0.10, sy * pipe_y, pipe_z),
                         pipe_r + 0.036, pipe_r + 0.036, segs=16, mat_idx=2)
            # Recessed seam ring on coupling
            add_cylinder(bm, (k_x - 0.025, sy * pipe_y, pipe_z), (k_x + 0.025, sy * pipe_y, pipe_z),
                         pipe_r + 0.044, pipe_r + 0.044, segs=16, mat_idx=1)

        # Armored longitudinal chassis light beam running cleanly under each conduit between cradles
        for seg_x0, seg_x1 in ((-4.35, -0.60), (+0.60, +4.35)):
            seg_xc = 0.5 * (seg_x0 + seg_x1)
            seg_len = seg_x1 - seg_x0
            add_beveled_box(bm, (seg_xc, sy * 1.44, 0.84), (seg_len, 0.24, 0.28), bevel=0.022, mat_idx=0)
            # Dark recessed pocket for glowing lower horizontal amber bar
            add_box(bm, (seg_xc, sy * 1.54, 0.80), (seg_len - 0.24, 0.06, 0.12), mat_idx=1)

    enforce_outward_closed_components(bm)
    obj = hst.link_mesh("Saddle_Cradles_And_Conduits", bm, mat_list, smooth=True, sharp_deg=38.0, uv_scale=0.55)
    return obj


# ---------------------------------------------------------------------------
# Part 4: Exterior Warm Amber Docking Ring, Cradle & Conduit Guidance Lights
# ---------------------------------------------------------------------------
def build_exterior_amber_lights(mats):
    bm = bmesh.new()
    mat_list = [mats["amber_light_ext"]]

    # 1. Six curved glowing amber arc segments recessed around -X Female Docking Collar (X = -6.420)
    # Placed cleanly between the 7 heavy clamp brackets at 0, 45, 90, 135, 180, 225, 315 deg!
    collar_xc = -6.420
    prof_f = [
        (collar_xc - 0.085, R_EXT_COLLAR_TROUGH - 0.008),
        (collar_xc + 0.085, R_EXT_COLLAR_TROUGH - 0.008),
        (collar_xc + 0.072, R_EXT_COLLAR_TROUGH + 0.030),
        (collar_xc - 0.072, R_EXT_COLLAR_TROUGH + 0.030),
    ]
    for a0, a1 in ((10.0, 35.0), (55.0, 78.0), (102.0, 125.0), (145.0, 170.0), (190.0, 215.0), (325.0, 350.0)):
        add_arc_ring_x(bm, prof_f, None, None, a0, a1, segs=6, closed_circle=False, mat_idx=0)

    # 1b. Iconic front-face glowing amber ring segments on the -X docking collar face (X = -6.998..-6.970)
    # Matches b2_tube-clean.png front collar glow! Concealed cleanly against Segment A's rib when docked!
    prof_front = [
        (-6.998, 1.775),
        (-6.972, 1.775),
        (-6.972, 1.885),
        (-6.998, 1.885),
    ]
    for a0, a1 in ((12.0, 36.0), (54.0, 78.0), (102.0, 126.0), (144.0, 168.0), (192.0, 214.0), (326.0, 348.0)):
        add_arc_ring_x(bm, prof_front, None, None, a0, a1, segs=6, closed_circle=False, mat_idx=0)

    # 2. Subtle +X Male Spigot amber docking status arcs (X = +6.680, R = 1.860 m)
    # Visible when entering a building collar; strictly <= 1.868 m so 100% concealed inside
    # next segment's female socket (R_ext >= 1.915 m) when two tubes dock!
    spigot_xc = +6.680
    prof_m = [
        (spigot_xc - 0.055, 1.844),
        (spigot_xc + 0.055, 1.844),
        (spigot_xc + 0.045, 1.866),
        (spigot_xc - 0.045, 1.866),
    ]
    for a0, a1 in ((14.0, 36.0), (54.0, 78.0), (102.0, 126.0), (144.0, 166.0)):
        add_arc_ring_x(bm, prof_m, None, None, a0, a1, segs=5, closed_circle=False, mat_idx=0)

    # 3. Twin glowing horizontal amber bars on each of the 3 heavy saddle cradles (both sides!)
    for cx in CRADLE_XS:
        for sy in (-1.0, 1.0):
            add_beveled_box(bm, (cx, sy * 1.745, 0.740), (0.56, 0.040, 0.075), bevel=0.008, mat_idx=0)
            add_beveled_box(bm, (cx, sy * 1.785, 0.300), (0.66, 0.040, 0.075), bevel=0.008, mat_idx=0)

    # 4. Long horizontal glowing amber under-conduit strips between cradles (both sides!)
    for sy in (-1.0, 1.0):
        for seg_x0, seg_x1 in ((-4.35, -0.60), (+0.60, +4.35)):
            seg_xc = 0.5 * (seg_x0 + seg_x1)
            seg_len = seg_x1 - seg_x0 - 0.34
            add_beveled_box(bm, (seg_xc, sy * 1.565, 0.800), (seg_len, 0.036, 0.068), bevel=0.008, mat_idx=0)

    enforce_outward_closed_components(bm)
    obj = hst.link_mesh("Exterior_Amber_Lights", bm, mat_list, smooth=True, sharp_deg=45.0, uv_scale=1.0)
    return obj


# ---------------------------------------------------------------------------
# Part 5: Strictly Planar Circular Quad Porthole Glazing (`arch_glass`)
# ---------------------------------------------------------------------------
def build_porthole_glazing(mats):
    """10 recessed circular planar quad glass discs at Y = +-PORT_GLASS_Y (max_warp_mm == 0.0000!)."""
    bm = bmesh.new()
    mat_list = [mats["arch_glass"]]

    # Build a clean 100% quad circular grid on exact plane Y = +-PORT_GLASS_Y:
    # Inner square (2x2 quads) surrounded by 2 concentric 8-quad rings -> 20 strictly planar quads per pane!
    r_pane = R_PORT + 0.008  # 8 mm tuck cleanly inside the 0.420 m tunnel reveal
    r_mid = r_pane * 0.62
    r_in = r_pane * 0.32
    # 8 boundary directions around a square (-45, 0, +45, +90, +135, 180, -135, -90 deg)
    sq_pts = [
        (-r_in, -r_in), (0.0, -r_in), (r_in, -r_in), (r_in, 0.0),
        (r_in, r_in), (0.0, r_in), (-r_in, r_in), (-r_in, 0.0),
    ]
    angs = [math.atan2(dz, dx) for (dx, dz) in sq_pts]

    for px in PORT_XS:
        for sy in (-1.0, 1.0):
            y_const = sy * PORT_GLASS_Y
            # Center vertex + inner 8-ring + mid 8-ring + outer 8-ring (actually 16? 8-ring -> 16-sided smooth!)
            v_c = bm.verts.new((px, y_const, Z_PORT))
            ring_in = [bm.verts.new((px + dx, y_const, Z_PORT + dz)) for (dx, dz) in sq_pts]
            ring_mid = [
                bm.verts.new((px + r_mid * math.cos(a), y_const, Z_PORT + r_mid * math.sin(a)))
                for a in angs
            ]
            ring_out = [
                bm.verts.new((px + r_pane * math.cos(a), y_const, Z_PORT + r_pane * math.sin(a)))
                for a in angs
            ]

            def add_quad(a, b, c, d):
                verts = (a, b, c, d) if sy > 0 else (a, d, c, b)
                f = bm.faces.new(verts)
                f.material_index = 0

            # 4 inner quads forming the center square
            add_quad(ring_in[0], ring_in[1], v_c, ring_in[7])
            add_quad(ring_in[1], ring_in[2], ring_in[3], v_c)
            add_quad(v_c, ring_in[3], ring_in[4], ring_in[5])
            add_quad(ring_in[7], v_c, ring_in[5], ring_in[6])
            # 8 mid-ring quads + 8 outer-ring quads = 20 pure planar quads per porthole!
            for k in range(8):
                kn = (k + 1) % 8
                add_quad(ring_in[k], ring_mid[k], ring_mid[kn], ring_in[kn])
                add_quad(ring_mid[k], ring_out[k], ring_out[kn], ring_mid[kn])

    bm.normal_update()
    obj = hst.link_mesh("Porthole_Glazing", bm, mat_list, smooth=False, uv_scale=1.0)
    return obj


# ---------------------------------------------------------------------------
# Part 6: Pressurized Corridor Interior Architecture, Handrails & Wall Panels
# ---------------------------------------------------------------------------
def build_interior_architecture(mats):
    bm = bmesh.new()
    mat_list = [
        mats["interior_wall_trim"],  # 0: curved interior bulkhead ribs & deck edge curbs
        mats["satin_titanium"],      # 1: continuous brushed-titanium wall handrails & brackets
        mats["telemetry_screen"],    # 2: recessed cyan-teal O2/pressure wall monitors
        mats["service_hatch"],       # 3: recessed emergency life-support wall panels
        mats["hazard_amber"],        # 4: subtle industrial safety latch frames
        mats["armor_steel_dark"],    # 5: bezel recesses & tread channel trim
    ]

    # 1. Six curved interior structural bulkhead ring ribs matching exterior bays
    # Strictly inside [-5.840, +5.840], leaving >= 3.06 m clear width & >= 3.26 m headroom!
    for idx, rx in enumerate(RIB_XS):
        x0 = max(-5.830, rx - 0.085)
        x1 = min(+5.830, rx + 0.085)
        prof = [
            (x0, R_INT_MAIN + 0.015),
            (x1, R_INT_MAIN + 0.015),
            (x1, R_INT_MAIN - 0.048),
            (x1 - 0.018, R_INT_MAIN - 0.062),
            (x0 + 0.018, R_INT_MAIN - 0.062),
            (x0, R_INT_MAIN - 0.048),
        ]
        add_arc_ring_x(bm, prof, None, None, -22.0, 202.0, segs=24, closed_circle=False, mat_idx=0)
        # Sleek flush-fitted lower bulkhead rib pilasters meeting the floor curb smoothly
        for sy in (-1.0, 1.0):
            foot_poly = [
                (sy * 1.045, Z_FLOOR),
                (sy * 1.105, Z_FLOOR),
                (sy * 1.565, 1.92),
                (sy * 1.520, 1.92),
            ]
            if sy < 0:
                foot_poly = list(reversed(foot_poly))
            add_extruded_poly_x(bm, x0 + 0.015, x1 - 0.015, foot_poly, mat_idx=0)

    # 2. Continuous brushed-titanium wall handrails (X in [-5.830, +7.000], Z = 1.680 m = 0.92 m above floor!)
    # Runs across main barrel + +X male spigot -> flows seamlessly into Segment B's [-5.830..] with ZERO overlap!
    rail_z = Z_FLOOR + 0.920  # 1.680 m exact 1:1 human handrail height
    rail_y = 1.385            # 2.770 m clear width between handrails (well clear of 2.14 m walkway!)
    for sy in (-1.0, 1.0):
        add_cylinder(bm, (-5.820, sy * rail_y, rail_z), (+6.990, sy * rail_y, rail_z),
                     0.022, 0.022, segs=10, mat_idx=1)
        # Wall stand-off mounting brackets at every rib + mid-male bay
        for bx in (-5.65, -3.504, -1.168, +1.168, +3.504, +5.65, +6.42):
            add_cylinder(bm, (bx, sy * rail_y, rail_z), (bx, sy * 1.555, rail_z + 0.015),
                         0.015, 0.015, segs=8, mat_idx=1)
            add_beveled_box(bm, (bx, sy * 1.545, rail_z + 0.015), (0.08, 0.04, 0.08), bevel=0.005, mat_idx=0)

    # 3. Flush deck side curbs & recessed floor tread trim framing the 2.14 m walkway (X in [-5.835, +6.995])
    # Strictly outside [-7.000, -5.840] so zero Z-fighting in the 1.16 m overlap!
    for sy in (-1.0, 1.0):
        add_beveled_box(bm, (+0.580, sy * 1.062, Z_FLOOR + 0.016), (12.830, 0.068, 0.032), bevel=0.006, mat_idx=0)
    # Subtle flush metallic expansion threshold plates at bay ribs (2 mm height, completely flat walkable)
    for rx in (-3.504, -1.168, +1.168, +3.504, +5.830):
        add_box(bm, (rx, 0.0, Z_FLOOR + 0.0015), (0.14, 2.02, 0.003), mat_idx=1)

    # 4. Built-in CAD Pressure/O2 Telemetry Wall Panels (2 recessed monitors at eye level on wall piers)
    # Positioned between portholes near X = -1.168 (-Y wall) and X = +1.168 (+Y wall), tucked flush at |Y| = 1.53 m
    for sx, sy in ((-1.168, -1.0), (+1.168, +1.0)):
        # Offset slightly right of rib (sx + 0.34) so it sits cleanly on flat pier between rib & porthole
        px = sx + (0.38 if sx < 0 else -0.38)
        pz = 2.180
        py = sy * (_cyl_y(R_INT_MAIN, pz) - 0.025)
        add_beveled_box(bm, (px, py, pz), (0.44, 0.055, 0.36), bevel=0.008, mat_idx=5)
        # Glowing cyan-teal telemetry screen face
        add_box(bm, (px, py - sy * 0.024, pz), (0.36, 0.014, 0.26), mat_idx=2)
        # Subtle amber status indicator bar below screen
        add_box(bm, (px, py - sy * 0.028, pz - 0.148), (0.20, 0.012, 0.022), mat_idx=4)

    # 5. Built-in CAD Emergency Life-Support / EVA Service Wall Lockers (flush recessed on opposite piers)
    for sx, sy in ((-3.504, +1.0), (+3.504, -1.0)):
        px = sx + (0.38 if sx < 0 else -0.38)
        pz = 2.120
        py = sy * (_cyl_y(R_INT_MAIN, pz) - 0.028)
        add_beveled_box(bm, (px, py, pz), (0.46, 0.065, 0.62), bevel=0.010, mat_idx=0)
        add_box(bm, (px, py - sy * 0.030, pz), (0.38, 0.014, 0.52), mat_idx=3)
        # Amber emergency latch bar across top/bottom trim
        add_box(bm, (px, py - sy * 0.034, pz + 0.275), (0.36, 0.014, 0.028), mat_idx=4)
        add_box(bm, (px, py - sy * 0.034, pz - 0.275), (0.36, 0.014, 0.028), mat_idx=4)

    enforce_outward_closed_components(bm)
    obj = hst.link_mesh("Interior_Architecture_And_Fittings", bm, mat_list, smooth=True, sharp_deg=38.0, uv_scale=0.7)
    return obj


# ---------------------------------------------------------------------------
# Part 7: Warm Golden Interior Ceiling Light Bars, Rib Halos & Floor Guide Strips
# ---------------------------------------------------------------------------
def build_interior_amber_lights(mats):
    bm = bmesh.new()
    mat_list = [mats["amber_light_int"]]

    # 1. Twin continuous glowing longitudinal upper ceiling light bars (X in [-5.835, +6.995])
    # Exact signature warm-amber horizontal ceiling stripes seen through open end & portholes of b2_tube-clean.png!
    for deg in (64.0, 116.0):
        ang = math.radians(deg)
        r_bar = R_INT_MAIN - 0.018
        cy = r_bar * math.cos(ang)
        cz = Z_CENTER + r_bar * math.sin(ang)
        rot_x = Matrix.Rotation(ang - math.pi * 0.5, 4, "X")
        add_beveled_box(bm, (+0.580, cy, cz), (12.830, 0.115, 0.036), bevel=0.006, rot=rot_x, mat_idx=0)

    # 2. Twin continuous warm-amber floor-edge guide strips along the 2.14 m walkway (X in [-5.835, +6.995])
    for sy in (-1.0, 1.0):
        add_beveled_box(bm, (+0.580, sy * 1.010, Z_FLOOR + 0.010), (12.830, 0.044, 0.020), bevel=0.004, mat_idx=0)

    # 3. Four subtle recessed transverse amber ceiling light arcs beside interior bulkhead ribs
    for rx in (-3.504, -1.168, +1.168, +3.504):
        prof = [
            (rx - 0.028, R_INT_MAIN - 0.056),
            (rx + 0.028, R_INT_MAIN - 0.056),
            (rx + 0.022, R_INT_MAIN - 0.072),
            (rx - 0.022, R_INT_MAIN - 0.072),
        ]
        add_arc_ring_x(bm, prof, None, None, 48.0, 132.0, segs=12, closed_circle=False, mat_idx=0)

    # 4. Female -X entry vestibule recessed amber ceiling halo at X = -6.420 (R = 1.648..1.658 m!)
    # Strictly >= 38 mm outside R_INT_MAIN (1.610 m) -> warmly illuminates building entry vestibule,
    # 100% hidden behind Segment A's inner liner (1.610 m) when two tubes dock!
    prof_vest = [
        (-6.455, R_INT_FEMALE - 0.002),
        (-6.385, R_INT_FEMALE - 0.002),
        (-6.392, R_INT_FEMALE - 0.012),
        (-6.448, R_INT_FEMALE - 0.012),
    ]
    add_arc_ring_x(bm, prof_vest, None, None, 35.0, 145.0, segs=14, closed_circle=False, mat_idx=0)

    enforce_outward_closed_components(bm)
    obj = hst.link_mesh("Interior_Amber_Lights", bm, mat_list, smooth=True, sharp_deg=45.0, uv_scale=1.0)
    return obj


# ---------------------------------------------------------------------------
# Walkable Collision Mesh & Walk Spec Export
# ---------------------------------------------------------------------------
def export_walkable_collision_and_spec(out_dir: Path):
    """Export clean walkable floor deck + interior/exterior barrier walls + walk_spec.json.

    - `walk_triangles`: continuous dead-flat floor deck spanning X in [-7.000, +7.000],
      Y in [-1.070, +1.070], Z = 0.760 m so walking flows seamlessly into adjacent tubes &
      habitat/terminal/greenhouse collars.
    - `wall_triangles`:
        * Interior curved corridor side walls & kickboards (X in [-7.000, +7.000], open at BOTH ends!)
        * Exterior armor cylinder & 3 saddle cradles so exterior walkers cannot clip through hull!
    """
    walk_tris = []
    wall_tris = []

    def add_quad_tris(dst, a, b, c, d):
        dst.append([list(a), list(b), list(c)])
        dst.append([list(a), list(c), list(d)])

    # 1. Walkable flat corridor deck (subdivided along X into 14 x 1.0 m strips for clean BVH queries)
    xs = np.linspace(-HALF_LEN, HALF_LEN, 15)
    for x0, x1 in zip(xs[:-1], xs[1:]):
        x0, x1 = float(x0), float(x1)
        add_quad_tris(
            walk_tris,
            (x0, -Y_FLOOR_HALF, Z_FLOOR),
            (x1, -Y_FLOOR_HALF, Z_FLOOR),
            (x1, +Y_FLOOR_HALF, Z_FLOOR),
            (x0, +Y_FLOOR_HALF, Z_FLOOR),
        )

    # 2. Interior corridor side walls + arched ceiling shell (X in [-7.000, +7.000], OPEN at X=+-7.000!)
    # Keeps player safely inside the pressurized corridor without ever blocking either open docking end.
    wall_profile = [
        (+Y_FLOOR_HALF, Z_FLOOR),
        (+1.34, 1.35),
        (+1.55, 1.95),
        (+1.58, 2.50),
        (+1.42, 3.25),
        (+0.92, 3.85),
        (0.0, 4.08),
        (-0.92, 3.85),
        (-1.42, 3.25),
        (-1.58, 2.50),
        (-1.55, 1.95),
        (-1.34, 1.35),
        (-Y_FLOOR_HALF, Z_FLOOR),
    ]
    for i in range(len(wall_profile) - 1):
        y0, z0 = wall_profile[i]
        y1, z1 = wall_profile[i + 1]
        for x0, x1 in zip(xs[:-1], xs[1:]):
            x0, x1 = float(x0), float(x1)
            add_quad_tris(wall_tris, (x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1))

    # 3. Exterior hull & saddle cradle side blockers (prevent walking sideways into cradles from outside)
    # Placed strictly outside Y_FLOOR_HALF + 0.30 m so they never interfere with the interior corridor!
    for sy in (-1.0, 1.0):
        # Outer cylindrical side flank at |Y| = 1.88, Z = 0.65..3.20
        for x0, x1 in zip(xs[:-1], xs[1:]):
            x0, x1 = float(x0), float(x1)
            add_quad_tris(wall_tris, (x0, sy * 1.88, 0.65), (x1, sy * 1.88, 0.65),
                          (x1, sy * 1.88, 3.20), (x0, sy * 1.88, 3.20))
        # Saddle cradle outer foot blocks (Z = 0.00..0.75)
        for cx in CRADLE_XS:
            x0, x1 = cx - 0.68, cx + 0.68
            add_quad_tris(wall_tris, (x0, sy * 1.84, 0.00), (x1, sy * 1.84, 0.00),
                          (x1, sy * 1.84, 0.75), (x0, sy * 1.84, 0.75))
            # Front/back faces of cradle feet (|Y| in [1.18, 1.84])
            add_quad_tris(wall_tris, (x0, sy * 1.18, 0.00), (x0, sy * 1.84, 0.00),
                          (x0, sy * 1.84, 0.75), (x0, sy * 1.18, 0.75))
            add_quad_tris(wall_tris, (x1, sy * 1.84, 0.00), (x1, sy * 1.18, 0.00),
                          (x1, sy * 1.18, 0.75), (x1, sy * 1.84, 0.75))

    col_path = out_dir / "collision.json"
    col_doc = {
        "walk_triangles": walk_tris,
        "wall_triangles": wall_tris,
    }
    col_path.write_text(json.dumps(col_doc, indent=2) + "\n", encoding="utf8")

    # Walk spec (STRICT: OMIT "instances", prepend_access: false!)
    walk_spec = {
        "model": "lunar_tube",
        "max_step": 0.165,
        "routes": [
            {
                "name": "corridor_west_to_east_centerline",
                "prepend_access": False,
                "points": [
                    [-6.75, 0.00, Z_FLOOR],
                    [-4.67, 0.00, Z_FLOOR],
                    [-2.34, 0.00, Z_FLOOR],
                    [0.00, 0.00, Z_FLOOR],
                    [+2.34, 0.00, Z_FLOOR],
                    [+4.67, 0.00, Z_FLOOR],
                    [+6.75, 0.00, Z_FLOOR],
                ],
            },
            {
                "name": "corridor_porthole_offset_loop",
                "prepend_access": False,
                "points": [
                    [-6.50, -0.50, Z_FLOOR],
                    [-2.34, -0.52, Z_FLOOR],
                    [+2.34, -0.52, Z_FLOOR],
                    [+6.50, -0.50, Z_FLOOR],
                    [+6.50, +0.50, Z_FLOOR],
                    [+2.34, +0.52, Z_FLOOR],
                    [-2.34, +0.52, Z_FLOOR],
                    [-6.50, +0.50, Z_FLOOR],
                ],
            },
        ],
        "barriers": [
            {"name": "south_pressurized_wall", "from": [0.0, -0.50, Z_FLOOR], "to": [0.0, -2.10, Z_FLOOR]},
            {"name": "north_pressurized_wall", "from": [0.0, +0.50, Z_FLOOR], "to": [0.0, +2.10, Z_FLOOR]},
            {"name": "west_bay_south_wall", "from": [-4.67, -0.50, Z_FLOOR], "to": [-4.67, -2.10, Z_FLOOR]},
            {"name": "east_bay_north_wall", "from": [+4.67, +0.50, Z_FLOOR], "to": [+4.67, +2.10, Z_FLOOR]},
        ],
    }
    spec_path = out_dir / "walk_spec.json"
    spec_path.write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    print(f"  Collision: walk_tris={len(walk_tris)}, wall_tris={len(wall_tris)}", flush=True)
    return col_path, spec_path


# ---------------------------------------------------------------------------
# UV1 Lightmap Packing (0 Overlaps) & 128-spp Cycles OPTIX GI Baking
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs, size=1024):
    bake_objs = [
        o for o in all_objs
        if o.type == "MESH" and not any(
            m and m.get("city_material") in ("arch_glass", "arch_water")
            for m in o.data.materials
        )
    ]
    for o in all_objs:
        if "UVMap" not in o.data.uv_layers:
            hst.box_project_uv(o, scale=0.5, layer_name="UVMap")
        if "UVLightmap" not in o.data.uv_layers:
            o.data.uv_layers.new(name="UVLightmap")
        o.data.uv_layers["UVMap"].active_render = True

    for angle_deg in (42.0, 52.0, 34.0, 26.0):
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
            island_margin=0.0018,
            area_weight=0.5,
            correct_aspect=True,
            scale_to_bounds=False,
        )
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")

        for shape, margin in [
            ("CONCAVE", 0.0028),
            ("CONCAVE", 0.0036),
            ("CONVEX", 0.0036),
            ("AABB", 0.0044),
            ("AABB", 0.0056),
        ]:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(
                rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape,
            )
            bpy.ops.object.mode_set(mode="OBJECT")
            conflicts = furnished_contacts.receivers(bake_objs, size)[3]
            print(f"UV1 packing angle={angle_deg:.0f} {shape} margin={margin} -> overlapping texels = {conflicts}", flush=True)
            if conflicts == 0:
                bpy.context.scene["lighting_pack"] = f"{shape} {margin} (angle={angle_deg:.0f})"
                return bake_objs
        for o in bake_objs:
            oc = furnished_contacts.receivers([o], size)[3]
            if oc:
                print(f"  Self-overlap in {o.name}: {oc} texels", flush=True)
    raise ValueError("UV1 charts still overlap on the 1024x1024 lighting grid")


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=128):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-tube-bake"):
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
        print(f"Cycles bake device: {scene.cycles.device}, samples={samples}", flush=True)
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        # Ground plane at Z=0.000 representing lunar graded regolith pad during AO/Sky bounce
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=60.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.16, 0.16, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.94
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        # Hide transparent porthole glass during diffuse GI bake so daylight/interior bounce passes cleanly
        hidden = []
        go = bpy.data.objects.get("Porthole_Glazing")
        if go:
            go.hide_render = True
            hidden.append(go)

        # Temporary dark end baffles during Sky/Lamp bake so open tube ends mimic docked corridor tunnel
        # (prevents blinding exterior sky from washing out the interior corridor ends in SkyGI!)
        end_caps = []
        cap_mat = bpy.data.materials.new("_BakeTunnelCap")
        cap_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.28, 0.27, 0.25, 1.0)
        cap_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.85
        for cx_cap in (-7.02, +7.02):
            bm_c = bmesh.new()
            add_box(bm_c, (cx_cap, 0.0, 2.40), (0.04, 3.20, 3.30))
            end_caps.append(hst.link_mesh(f"_BakeCap_{cx_cap:+.0f}", bm_c, cap_mat, smooth=False))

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

        print("BAKE 1/3: Cycles Short-Range Physical AO (1.15 m, exterior + interior crevices)...", flush=True)
        # Use ShaderNodeAmbientOcclusion(distance=1.15) via EMIT pass so closed interior corridor
        # surfaces bake crisp local crevice AO (0.65..0.95) instead of infinite-ray black (0.00)!
        ao_restore = []
        seen_ao = set()
        for o in bake_objs:
            for slot in o.material_slots:
                m = slot.material
                if not m or m in seen_ao or not m.node_tree:
                    continue
                seen_ao.add(m)
                nt = m.node_tree
                out_n = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if not out_n or not out_n.inputs["Surface"].is_linked:
                    continue
                orig_sock = out_n.inputs["Surface"].links[0].from_socket
                ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
                ao_n.samples = 16
                ao_n.inputs["Distance"].default_value = 1.15
                em_n = nt.nodes.new("ShaderNodeEmission")
                nt.links.new(ao_n.outputs["AO"], em_n.inputs["Color"])
                nt.links.new(em_n.outputs["Emission"], out_n.inputs["Surface"])
                ao_restore.append((nt, out_n, orig_sock, ao_n, em_n))
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="EMIT")
        ao_raw, bake_mask = read_bake(img_ao)
        for nt, out_n, orig_sock, ao_n, em_n in ao_restore:
            nt.links.new(orig_sock, out_n.inputs["Surface"])
            nt.nodes.remove(em_n)
            nt.nodes.remove(ao_n)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.84)

        print("BAKE 2/3: Cycles Sky GI...", flush=True)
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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.45)

        print("BAKE 3/3: Cycles Warm Pressurized Corridor Lamp GI (DX12 Moon-1 calibrated B=0.80..0.88)...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            # Interior emissive strips + subtle exterior collar/cradle glow contribute physically!
            bsdf.inputs["Emission Strength"].default_value = val * 0.55

        bake_lights = []
        # Upper + lower warm golden corridor lights calibrated so DX12 (2.5 * B^2 * (1 - metal))
        # renders a bright, warm, inviting pressurized tunnel matching lunar_habitat's interior!
        for idx, lx in enumerate((-6.35, -4.67, -2.34, 0.00, +2.34, +4.67, +6.35)):
            ld = bpy.data.lights.new(f"_BL_CorrHi_{idx}", "POINT")
            ld.energy = 165.0 if abs(lx) > 5.8 else 195.0
            ld.color = (1.0, 0.72, 0.34)
            ld.shadow_soft_size = 0.55
            lo = bpy.data.objects.new(f"_BL_CorrHi_{idx}", ld)
            lo.location = (lx, 0.0, 3.20)
            bpy.context.collection.objects.link(lo)
            bake_lights.append(lo)
        for idx, lx in enumerate((-5.80, -3.50, -1.17, +1.17, +3.50, +5.80)):
            ld = bpy.data.lights.new(f"_BL_CorrLo_{idx}", "POINT")
            ld.energy = 105.0
            ld.color = (1.0, 0.74, 0.38)
            ld.shadow_soft_size = 0.65
            lo = bpy.data.objects.new(f"_BL_CorrLo_{idx}", ld)
            lo.location = (lx, 0.0, 1.65)
            bpy.context.collection.objects.link(lo)
            bake_lights.append(lo)

        img_lamp = setup_bake_image("_BakeLamp")
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")
        lamp_raw, lamp_mask = read_bake(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.04)

        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val
        for m in bpy.data.materials:
            if m.node_tree:
                old = m.node_tree.nodes.get("_BakeTarget")
                if old:
                    m.node_tree.nodes.remove(old)
        for o in [ground, *end_caps, *bake_lights]:
            bpy.data.objects.remove(o, do_unlink=True)
        for go_h in hidden:
            go_h.hide_render = False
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
        # Measure exact per-material baked AO (R) & LampGI (B) on interior corridor surfaces!
        hull_o = bpy.data.objects.get("Lunar_Tube_Hull")
        if hull_o and "UVLightmap" in hull_o.data.uv_layers:
            uv_l = hull_o.data.uv_layers["UVLightmap"]
            for m_idx, mat in enumerate(hull_o.data.materials):
                if mat and mat.name in ("interior_liner", "interior_wall_trim", "corridor_deck"):
                    rs, bs = [], []
                    for poly in hull_o.data.polygons:
                        if poly.material_index != m_idx:
                            continue
                        us = [uv_l.data[li].uv.x for li in poly.loop_indices]
                        vs = [uv_l.data[li].uv.y for li in poly.loop_indices]
                        px = int(np.clip((sum(us) / len(us)) * size, 0, size - 1))
                        py = int(np.clip((1.0 - (sum(vs) / len(vs))) * size, 0, size - 1))
                        rs.append(float(ao_map[py, px]))
                        bs.append(float(lamp_map[py, px]))
                    if rs:
                        print(f"  LM_MAT {mat.name:20s}: R_AO={np.mean(rs):.3f}, B_Lamp={np.mean(bs):.3f} (p90={np.percentile(bs, 90):.3f})", flush=True)
        return lm_path


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--tripo", type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    tripo_sha = sha256_stream(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_lunar_materials(a.scans)

    hull = build_pressure_hull(mats)
    ribs = build_external_ribs_and_clamps(mats)
    cradles = build_cradles_and_conduits(mats)
    ext_lights = build_exterior_amber_lights(mats)
    glass = build_porthole_glazing(mats)
    interior = build_interior_architecture(mats)
    int_lights = build_interior_amber_lights(mats)

    all_objs = [hull, ribs, cradles, ext_lights, glass, interior, int_lights]
    total_tris = 0
    for o in all_objs:
        # Clamp tiny bevel dips strictly >= 0.000
        co = np.empty((len(o.data.vertices), 3), dtype="f4")
        o.data.vertices.foreach_get("co", co.ravel())
        if len(co) and float(co[:, 2].min()) < 0.0:
            co[:, 2] = np.maximum(co[:, 2], 0.0)
            o.data.vertices.foreach_set("co", co.ravel())
            o.data.update()
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "lunar_tube"
        print(f"  PART {o.name:34s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    print(
        f"LUNAR-TUBE AAA: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"size=[{dx:.4f}, {dy:.4f}, {dz:.4f}]",
        flush=True,
    )
    if total_tris > MAX_LOD0_TRIS:
        raise ValueError(f"lunar_tube exceeds <= {MAX_LOD0_TRIS} LOD0 triangle budget ({total_tris})")
    if abs(lo[0] + 7.0) > 0.003 or abs(hi[0] - 7.0) > 0.003:
        raise ValueError(f"Exact X length [-7, +7] violated: [{lo[0]:.4f}, {hi[0]:.4f}]")
    if abs(lo[2]) > 0.002 or abs(hi[2] - 4.564) > 0.010:
        raise ValueError(f"Exact Z bounds [0.0, 4.564] violated: [{lo[2]:.4f}, {hi[2]:.4f}]")
    if abs(lo[1]) > 1.995 or abs(hi[1]) > 1.995:
        raise ValueError(f"Exact Y bounds [-1.993, +1.991] violated: [{lo[1]:.4f}, {hi[1]:.4f}]")

    col_path, spec_path = export_walkable_collision_and_spec(a.out)
    if a.bake:
        lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples)
    else:
        pack_uv_lightmap(all_objs, size=1024)
        lm_path = None

    # Clean empty props.json (architectural tube with built-in CAD panels, zero loose floor props)
    props_path = a.out / "props.json"
    props_doc = {
        "id": "lunar_tube",
        "prop_bank": str(PREPARED_BANK_DEFAULT),
        "placements": [],
        "models": {},
    }
    props_path.write_text(json.dumps(props_doc, indent=2) + "\n", encoding="utf8")

    blend_path = a.out / "master.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    bpy.ops.object.select_all(action="DESELECT")
    for o in all_objs:
        o.select_set(True)
    glb_path = a.out / "master.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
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
        "id": "lunar_tube",
        "kind": "tube",
        "floors": 1,
        "backend": "AAA Direction B armored pressurized lunar tunnel with 1.16 m telescoping docking coupler, 10 planar portholes, grounded saddle cradles & Cycles OPTIX GI lightmap",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "docking": {
            "axis_y": 0.0,
            "axis_z": Z_CENTER,
            "floor_z": Z_FLOOR,
            "floor_width_m": round(2.0 * Y_FLOOR_HALF, 3),
            "overlap_m": TUBE_OVERLAP_M,
            "female_neg_x_r_ext": [R_EXT_COLLAR_TROUGH, R_EXT_COLLAR_FLANGE],
            "male_pos_x_r_ext": R_EXT_MALE,
            "inner_vault_r": R_INT_MAIN,
        },
        "fittings": {
            "primary_entries": [],
            "approach_clear": True,
            "parts": {"shell": 1, "glazing": 10, "cradle": 3, "handrail": 2},
            "assemblies": {},
        },
        "lightmap": str(lm_path) if lm_path else None,
        "lightmap_sha256": sha256_stream(lm_path) if lm_path else None,
        "collision": str(col_path),
        "collision_sha256": sha256_stream(col_path),
        "walk_spec": str(spec_path),
        "walk_spec_sha256": sha256_stream(spec_path),
        "props": str(props_path),
        "props_sha256": sha256_stream(props_path),
        "scans_dir": str(a.scans),
        "material_profiles": mat_profiles,
        "master_sha256": sha256_stream(glb_path),
        "blend_sha256": sha256_stream(blend_path),
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: sha256_stream(Path(__file__)),
            "hero_shell_tripo.py": sha256_stream(Path(hst.__file__)),
            "furnished_contacts.py": sha256_stream(HERE / "furnished_contacts.py"),
            "lightmap_seams.py": sha256_stream(HERE / "lightmap_seams.py"),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (a.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print("WROTE", glb_path, flush=True)


if __name__ == "__main__":
    main()
