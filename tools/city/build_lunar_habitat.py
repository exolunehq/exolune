"""AAA Direction B ("steel and armour") pressurized lunar habitat generator for `lunar_habitat`
("Habitat lunaire", 4 instances along the pressurized street on Moon 1, 30.594 x 14.494 x 8.600 m).

Architecture Layer (Layer 1 of 3):
  - Monolithic 3-dome vaulted titanium-steel pressurized armor hull (`Lunar_Habitat_Armor_Shell`,
    100% closed watertight solid, 0 non-manifold edges, 0 boundary edges):
      * Taller central pressure dome (`Z_apex = 8.46 m`, bolted clamp ribs reaching exact `8.600 m`)
        with 3 front (`-Y`) & 3 rear (`+Y`) clerestory observation viewports directly above the
        central airlock hub, matching `b2_habitat-clean.png`.
      * Sculpted flanking West (`-X`) and East (`+X`) pressurized living-wing domes (`Z_apex = 6.96 m`)
        with overhanging armored visor brows and 3 recessed panoramic viewports on each flank
        (12 wing viewports + 6 central clerestory viewports = 18 real see-through apertures).
      * Strictly planar recessed glazing (`arch_glass`, `max_warp_mm == 0.000 mm`) seated inside
        deep beveled gunmetal viewport frames.
  - Direction B exterior aerospace armor details:
      * 3 sculpted dark sintered-regolith radiation shielding dome caps + flanking regolith
        collar anchor berms reaching exact shipped `X [-15.297, +15.297]` and `Y [-7.245, +7.249]`
        (keeping `Z <= 0.44 m` cleanly beneath the docking collar bores for zero tube interference).
      * 6 heavy curved bolted titanium-steel clamping straps with rivet/bolt bosses over the
        regolith shielding domes + overhanging front/rear almond visor rims.
      * Heavy horizontal brushed-steel life-support conduit pipes with bolted flange collars
        sweeping along the lower West & East dome flanks.
      * Sweeping warm-amber recessed LED cove strips tracing the central dome brow, both wing
        almond recesses, airlock status bars, top rotating beacons, and both docking collar lips.
  - Exact Lunar Street Docking Collars & Front Airlock Contracts:
      * Facing cylindrical bolted titanium-steel docking collars on BOTH `-X` (`x = -14.257 m`)
        and `+X` (`x = +14.257 m`) ends centered at `Y = 0.000 m, Z_c = 2.530 m` matching
        `lunar_spaceport.py` `COLLAR['lunar_habitat'] = (0.0, 1.04)`, with clean open walk-through
        corridor (`width = 2.30 m >= 2.10 m`, `floor Z = 0.760 m`).
      * Front `-Y` airlock portal centered at `X = 0.000 m, Y = -4.600 m` (`1.80 x 2.30 m` clear),
        framed by crisp yellow/black diagonal hazard chevrons, amber beacon dome, flat illuminated
        porch landing, and smooth wide armored EVA entry ramp descending to `Y = -7.245 m, Z = 0.000 m`.
      * 3 interactive `CITYDOR1` sliding armored blast/airlock doors exported via `interactive_doors.py`:
        `airlock_front` (vault hatch with central circular spoked handwheel), `collar_west_door`,
        and `collar_east_door`.
  - Warm, livable 1:1 pressurized crew interior (`z_floor = 0.760 m`):
      * Central pressurized dark-slate titanium spine connecting `-X` collar -> Hub -> `+X` collar
        and `-Y` airlock with inlaid amber floor guide strips.
      * Iconic suspended warm-amber circular LED halo inside the central dome vault (visible right
        through the 3 upper clerestory windows!) + curved linear LED coves along both wings.
      * Hero bespoke CAD **Lunar Hydroponics & Algae Bioreactor Grow Wall** along the north hub wall
        with tiered nutrient trays (`farm_soil`), glowing full-spectrum grow bars, twin cyan algae
        photobioreactor columns, and bio-telemetry display (`control_screen`).
      * West Wing Crew Dining & Lounge zone with honey-oak flooring and built-in **Crew Galley Counter**.
      * East Wing Private Crew Sleeping Alcoves (slatted-oak privacy fins & lit headboards) +
        built-in **ECLSS Environmental Life-Support Locker Bank** (`service_panel` + `control_screen`).
  - Exports `collision.json`, `walk_spec.json` (OMITTING `"instances"`), `doors.json`, `doors/*.glb`,
    0-overlap UV1 128-spp Cycles OPTIX GI `lightmap.png` (serialized via `G:/ExoluneAssets/gpu_shared.lock`),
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if Path(r"E:/ExoluneTools/city-python").is_dir():
    sys.path.append(r"E:/ExoluneTools/city-python")

import hero_shell_tripo as hst
import interactive_doors

# ---------------------------------------------------------------------------
# Provenance, GPU Lock & Strict Lunar Street Contract Constants
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"G:/ExoluneAssets/spatioport-lunaire-2026-11-14/drafts/lunar_habitat/tripo-out/lunar-habitat-bee9c81b/model.glb"
)
EXPECTED_TRIPO_SHA = "e189a51ab2843bd45fd3ab166b859f522ed794614966a4553ee33c54495d85df"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/gpu_shared.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact shipped bounds (delivery-01 / lunar-spaceport.json)
TARGET_HALF_X = 15.297       # X in [-15.297, +15.297] -> 30.594 m
TARGET_Y_MIN = -7.245        # Y in [-7.245, +7.249]  -> 14.494 m
TARGET_Y_MAX = 7.249
TARGET_Z_MIN = 0.000         # lo[2] = 0.000
TARGET_Z_MAX = 8.600         # hi[2] = 8.600 m

# 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
FLOOR_Z = 0.760              # Pressurized deck datum matching lunar_tube & lunar_greenhouse
WALL_THICK = 0.360           # Heavy titanium-steel armored pressure hull wall thickness
SHELL_END_X = 12.650         # Main dome end bulkheads transitioning into docking collar sleeves

# Pressurized Docking Collar Contract (COLLAR['lunar_habitat'] = (0.0, 1.04))
COLLAR_Y = 0.000
COLLAR_INSET = 1.040
COLLAR_FACE_X = TARGET_HALF_X - COLLAR_INSET  # 14.257 m exact!
COLLAR_Z_CENTER = 2.500      # Exact match to lunar_tube cylinder axis (#193)
COLLAR_FLANGE_R = 2.280      # Heavy outer bolted mating flange ring (>= 2.04 m)
COLLAR_BARREL_R = 2.120      # Outer cylindrical armor sleeve
COLLAR_BORE_R = 1.720        # Inner sealing bore (<= 1.76 m, outside tube inner R=1.61 m -> >=120 mm overlap!)
COLLAR_WALK_HALF_W = 1.150   # 2.30 m clear walkway width (>= 2.10 m)
COLLAR_DOOR_W = 2.200        # Clear door opening width (>= 2.10 m)
COLLAR_DOOR_H = 2.340        # Door leaf height in [2.15, 2.40] m

# Front -Y TRUE 2-Door Pressurized EVA Airlock Chamber (SAS) Contract
AIRLOCK_X = 0.000
AIRLOCK_Y = -4.850           # Outer vacuum blast bulkhead recessed cleanly under central dome brow
AIRLOCK_INNER_Y = -2.450     # Inner glazed pressure door bulkhead (2.40 m deep enclosed EVA SAS!)
SAS_HALF_W = 1.880           # 3.76 m outer / 3.44 m interior enclosed SAS chamber width
SAS_CEIL_Z = FLOOR_Z + 2.660 # 3.420 m enclosed airtight SAS ceiling (cleanly below clerestory windows!)
AIRLOCK_DOOR_W = 1.800       # Clear width >= 1.60 m
AIRLOCK_DOOR_H = 2.300       # Clear height >= 2.10 m (and in [2.15, 2.40] m)
AIRLOCK_PORCH_Y = -5.500     # Flat illuminated entry threshold pad Y in [-5.50, -4.85]
AIRLOCK_RAMP_Y = TARGET_Y_MIN  # Smooth EVA ramp descending to Y = -7.245, Z = 0.000
DOOR_HANDLE_H = 1.050

# Shared Interior Feature Constants (imported by assemble_lunar_habitat.py)
HYDRO_WALL_Y = 4.350         # North lunar hydroponics grow wall front face
HYDRO_X0, HYDRO_X1 = -2.80, 2.80
GALLEY_X = -11.20            # West crew galley counter
ECLSS_X = 10.95              # East ECLSS life-support locker bank
SLEEP_DIV_X = 8.40           # Slatted-oak sleeping alcove privacy partition


# ---------------------------------------------------------------------------
# Utilities & Blocking Shared GPU Lock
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
def gpu_lock(lock_path: Path = None, owner: str = "lunar-habitat", poll_s: float = 3.0):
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
# Geometry Helpers
# ---------------------------------------------------------------------------
def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_cylinder(bm: bmesh.types.BMesh, center, radius, depth, segs=24, rot=None, cap_ends=True):
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=depth,
    )
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_tube_segment(bm: bmesh.types.BMesh, a, b, radius, segs=12, cap_ends=True):
    va, vb = Vector(a), Vector(b)
    d = vb - va
    ln = d.length
    if ln < 1e-5:
        return
    rot = d.normalized().to_track_quat("Z", "X").to_matrix().to_4x4()
    add_cylinder(bm, 0.5 * (va + vb), radius, ln, segs=segs, rot=rot, cap_ends=cap_ends)


def add_quad_beam(bm: bmesh.types.BMesh, a, b, width, height, up=Z_AXIS):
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


def add_sweep_strip(bm: bmesh.types.BMesh, centers, normals, half_w, thick, close_loop=False):
    """Extrude a rectangular armored rib/LED profile along a 3D spine with local outward normals."""
    n = len(centers)
    if n < 2:
        return
    rings = []
    for i in range(n):
        c = Vector(centers[i])
        nrm = Vector(normals[i]).normalized()
        if close_loop:
            t = Vector(centers[(i + 1) % n]) - Vector(centers[(i - 1) % n])
        elif i == 0:
            t = Vector(centers[1]) - Vector(centers[0])
        elif i == n - 1:
            t = Vector(centers[-1]) - Vector(centers[-2])
        else:
            t = Vector(centers[i + 1]) - Vector(centers[i - 1])
        if t.length < 1e-6:
            t = Vector((1.0, 0.0, 0.0))
        t.normalize()
        b = nrm.cross(t)
        if b.length < 1e-5:
            b = Vector((0.0, 0.0, 1.0)).cross(t)
        b.normalize()
        nrm = t.cross(b).normalized()
        pts = [
            c - b * half_w,
            c + b * half_w,
            c + b * half_w + nrm * thick,
            c - b * half_w + nrm * thick,
        ]
        rings.append([bm.verts.new(p) for p in pts])

    seg_count = n if close_loop else n - 1
    for i in range(seg_count):
        r0 = rings[i]
        r1 = rings[(i + 1) % n]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    if not close_loop:
        bm.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
        bm.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))


def add_annular_ring(bm: bmesh.types.BMesh, x0, x1, yc, zc, r_in, r_out, segs=32, clip_z_min=None):
    """Build a closed cylindrical sleeve / flange ring extruded along X from x0 to x1."""
    if x1 < x0:
        x0, x1 = x1, x0
    angs = [math.tau * k / segs for k in range(segs)]
    v_in0, v_out0, v_in1, v_out1 = [], [], [], []
    for a in angs:
        cy, cz = math.cos(a), math.sin(a)
        yi0, zi0 = yc + r_in * cy, zc + r_in * cz
        yo0, zo0 = yc + r_out * cy, zc + r_out * cz
        if clip_z_min is not None:
            zi0 = max(zi0, clip_z_min)
            zo0 = max(zo0, clip_z_min)
        v_in0.append(bm.verts.new((x0, yi0, zi0)))
        v_out0.append(bm.verts.new((x0, yo0, zo0)))
        v_in1.append(bm.verts.new((x1, yi0, zi0)))
        v_out1.append(bm.verts.new((x1, yo0, zo0)))
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((v_out0[k], v_out0[kn], v_out1[kn], v_out1[k]))
        bm.faces.new((v_in0[kn], v_in0[k], v_in1[k], v_in1[kn]))
        bm.faces.new((v_in0[k], v_out0[k], v_out0[kn], v_in0[kn]))
        bm.faces.new((v_out1[k], v_in1[k], v_in1[kn], v_out1[kn]))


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


# ---------------------------------------------------------------------------
# 3-Dome Analytical Parametric Envelope (Matches b2_habitat-clean.png!)
# ---------------------------------------------------------------------------
def _gauss(x, mu, sig):
    d = (x - mu) / sig
    return math.exp(-0.5 * d * d)


def envelope_half_y(x: float) -> float:
    """Smooth outer armor hull half-width Y(x) tracing Central Dome + West/East Lobes."""
    ax = abs(x)
    # Central dome hub (~5.75 m), subtle waist (~5.20 m at x=+-4.0), wide side lobes (~6.70 m at x=+-8.5),
    # tapering into collar end shoulder (~3.85 m at x=+-12.65)
    t_end = max(0.0, min(1.0, (ax - 9.2) / (SHELL_END_X - 9.2)))
    end_taper = 1.0 - 0.44 * (t_end ** 1.85)
    base_w = 5.45 * end_taper
    central_bump = 0.42 * _gauss(ax, 0.0, 2.35)
    waist_pinch = -0.58 * _gauss(ax, 4.10, 1.35)
    wing_swell = 1.48 * _gauss(ax, 8.35, 2.45)
    return max(3.65, base_w + central_bump + waist_pinch + wing_swell)


def envelope_crown_z(x: float) -> float:
    """Smooth outer armor shell crown apex Z(x) across Central Dome (8.42 m) & Side Lobes (6.80 m)."""
    ax = abs(x)
    t_end = max(0.0, min(1.0, (ax - 9.0) / (SHELL_END_X - 9.0)))
    base_h = 5.45 - 0.85 * (t_end ** 1.75)
    central_dome = 3.01 * _gauss(ax, 0.0, 3.05)
    wing_dome = 1.44 * _gauss(ax, 8.20, 2.60)
    waist_dip = -0.35 * _gauss(ax, 4.35, 1.15)
    return max(4.65, base_h + central_dome + wing_dome + waist_dip)


def shell_profile_yz(x: float, s: float, inner: bool = False):
    """Cross-section point (y, z) around the vaulted arch at station x, parameter s in [-1, +1].

    s = -1 -> front base (Y = -W, Z = FLOOR_Z)
    s =  0 -> roof crown (Y =  0, Z = H)
    s = +1 -> rear base  (Y = +W, Z = FLOOR_Z)

    Shaped as a super-elliptical aerospace pressure vault with near-vertical lower viewport walls
    and a broad, sturdy armored crown.
    """
    w = envelope_half_y(x)
    h_apex = envelope_crown_z(x)
    h_span = h_apex - FLOOR_Z

    # Map s in [-1, +1] -> angle phi in [-pi/2, +pi/2]
    phi = s * (math.pi * 0.5)
    sp = math.sin(phi)
    cp = max(0.0, math.cos(phi))

    # Superellipse exponents: lower walls slightly fuller (n_y=0.76) for spacious 1:1 headroom & clean viewports
    ny = 0.78
    nz = 0.84
    y_out = math.copysign(abs(sp) ** ny, sp) * w
    z_out = FLOOR_Z + (cp ** nz) * h_span

    if not inner:
        return y_out, z_out

    # Analytical inward offset along approximate cross-section normal (guaranteed non-self-intersecting)
    eps = 0.004
    s0 = max(-1.0, s - eps)
    s1 = min(1.0, s + eps)
    p0 = math.sin(s0 * math.pi * 0.5)
    c0 = max(0.0, math.cos(s0 * math.pi * 0.5))
    p1 = math.sin(s1 * math.pi * 0.5)
    c1 = max(0.0, math.cos(s1 * math.pi * 0.5))
    y0 = math.copysign(abs(p0) ** ny, p0) * w
    z0 = FLOOR_Z + (c0 ** nz) * h_span
    y1 = math.copysign(abs(p1) ** ny, p1) * w
    z1 = FLOOR_Z + (c1 ** nz) * h_span
    ty, tz = y1 - y0, z1 - z0
    tl = math.hypot(ty, tz)
    if tl < 1e-6:
        in_y, in_z = 0.0, -1.0
    else:
        # Tangent runs from front (-Y) over top (+Z) to rear (+Y), so inward normal is (+tz, -ty)/tl
        in_y, in_z = tz / tl, -ty / tl

    # At s = +-1 (floor base), keep inner Z strictly at FLOOR_Z so floor meets inner wall cleanly
    if abs(s) > 0.995:
        in_y = -math.copysign(1.0, s)
        in_z = 0.0

    y_in = y_out + in_y * WALL_THICK
    z_in = max(FLOOR_Z, z_out + in_z * WALL_THICK)
    return y_in, z_in


def build_station_grids():
    """Construct structured X and S coordinates whose cell boundaries align cleanly with every aperture."""
    # X grid stations (symmetric across X = 0):
    #   Collar wall at +-12.65
    #   West/East wing viewports (3 per side): [-10.95,-9.55], [-8.95,-7.55], [-6.95,-5.55] and mirrored +X
    #   Central clerestory windows (3): [-2.95,-1.65], [-1.15,+1.15], [+1.65,+2.95]
    #   Front airlock opening: [-0.90, +0.90] (aligned inside [-1.15, +1.15] -> add exact +-0.90 stations!)
    pos_xs = [
        0.00, 0.45, 0.90, 1.30, 1.75, 2.35, 2.95, 3.55, 4.15, 4.75, 5.15,
        5.55, 6.25, 6.95, 7.25, 7.55, 8.25, 8.95, 9.25, 9.55, 10.25, 10.95,
        11.50, 12.10, SHELL_END_X,
    ]
    xs = sorted({-x for x in pos_xs} | set(pos_xs))

    # S grid stations (symmetric across S = 0 crown):
    #   |s| in [0.72, 0.90] -> Wing panoramic viewports (Z ~ 1.55..3.10 m)
    #   |s| in [0.72, 1.00] -> Front airlock aperture (Z = 0.76..3.06 m at central dome!)
    #   |s| in [0.40, 0.56] -> Central dome clerestory viewports (Z ~ 4.30..5.65 m)
    pos_ss = [
        0.00, 0.08, 0.16, 0.24, 0.32, 0.40, 0.48, 0.56, 0.64, 0.72, 0.81, 0.90, 0.95, 1.00,
    ]
    ss = sorted({-s for s in pos_ss} | set(pos_ss))
    return xs, ss


# ---------------------------------------------------------------------------
# Direction B PBR Material Kit (ONLY 2K scans from G:/ExoluneAssets/arch-scans!)
# ---------------------------------------------------------------------------
def build_lunar_materials(scans: Path) -> dict:
    return {
        # Primary Direction B exterior brushed titanium-steel armor panels
        "hull_titanium": hst.make_pbr_material(
            "hull_titanium", "satin_metal",
            tint=(0.48, 0.50, 0.53), rough=0.38, metal=0.84,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.22, tex_mix=0.52,
        ),
        # Heavier bolted clamping ribs, visor rims & airlock vault door armor
        "armor_rib": hst.make_pbr_material(
            "armor_rib", "satin_metal",
            tint=(0.33, 0.35, 0.38), rough=0.34, metal=0.88,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.28, tex_mix=0.50,
        ),
        # Deep dark gunmetal steel for viewport frames, collar gaskets, piping clamps & base skirt
        "gunmetal": hst.make_pbr_material(
            "gunmetal", "bronze",
            tint=(0.13, 0.14, 0.16), rough=0.36, metal=0.86,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.24, tex_mix=0.45,
        ),
        # Polished brushed chrome/stainless for airlock vault wheel, grab handles & pipe collars
        "steel": hst.make_pbr_material(
            "satin_metal", "satin_metal",
            tint=(0.68, 0.70, 0.73), rough=0.24, metal=0.94,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.32,
        ),
        # Sintered dark lunar basaltic regolith radiation domes & anchor berms (cool neutral lunar grey!)
        "regolith": hst.make_pbr_material(
            "lunar_regolith", "stone",
            tint=(0.21, 0.23, 0.26), rough=0.95, metal=0.0,
            scan_dir=scans, scan_prefix="gravel_floor", normal_strength=0.78, tex_mix=0.90,
        ),
        # Industrial safety yellow hazard stripes (airlock surround & bulkhead sill accents)
        "hazard_yellow": hst.make_pbr_material(
            "hazard_yellow", "satin_metal",
            tint=(0.86, 0.62, 0.04), rough=0.40, metal=0.14,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.30,
        ),
        # Industrial matte charcoal hazard stripes
        "hazard_black": hst.make_pbr_material(
            "hazard_black", "bronze",
            tint=(0.045, 0.048, 0.052), rough=0.48, metal=0.28,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.30,
        ),
        # Warm light-ivory acoustic insulated interior habitat liner (bright matte architectural ceramic for luminous DX12 GI)
        "interior_ivory": hst.make_pbr_material(
            "interior_ivory", "ceramic",
            tint=(0.86, 0.83, 0.78), rough=0.56, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.20,
        ),
        # Pressurized spine dark-titanium slate floor deck (low metallic so DX12 LampGI illuminates cleanly!)
        "deck_slate": hst.make_pbr_material(
            "deck_slate", "stone",
            tint=(0.30, 0.32, 0.35), rough=0.52, metal=0.08,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.30, tex_mix=0.58,
        ),
        # Aerospace gold-Kapton Multi-Layer Insulation (MLI) thermal foil collars & O2 bottle wraps
        "gold_mli": hst.make_pbr_material(
            "gold_mli", "satin_metal",
            tint=(0.92, 0.70, 0.16), rough=0.26, metal=0.92,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.34, tex_mix=0.45,
        ),
        # Crisp cyan aerospace EVA airlock interlock & overhead air-shower LED strips
        "cyan_led": hst.make_pbr_material(
            "cyan_led", "light",
            tint=(0.55, 0.94, 1.00), rough=0.20, metal=0.0,
            emission=(0.22, 0.84, 1.00), emission_strength=8.5,
        ),
        # Warm honey-oak crew living-zone flooring
        "oak_floor": hst.make_pbr_material(
            "oak_floor", "timber",
            tint=(0.86, 0.67, 0.45), rough=0.48, metal=0.0,
            scan_dir=scans, scan_prefix="plank_flooring_04", normal_strength=0.38, tex_mix=0.80,
        ),
        # Fluted warm oak acoustic slats for sleeping alcove dividers & lounge bulkhead
        "oak_slats": hst.make_pbr_material(
            "oak_slats", "slatted_timber",
            tint=(0.84, 0.63, 0.40), rough=0.46, metal=0.0,
            scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.32, tex_mix=0.78,
        ),
        # Smooth pale mineral countertop for crew galley & hydro bay
        "counter_stone": hst.make_pbr_material(
            "counter_stone", "stone",
            tint=(0.84, 0.82, 0.78), rough=0.28, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.10, tex_mix=0.28,
        ),
        # Nutrient substrate in lunar hydroponics grow troughs
        "hydro_soil": hst.make_pbr_material(
            "hydro_soil", "soil",
            tint=(0.55, 0.45, 0.36), rough=0.95, metal=0.0,
            scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.68, tex_mix=0.88,
        ),
        # Exterior warm amber LED trim rings, visor coves & beacons
        "amber_led": hst.make_pbr_material(
            "amber_led", "light",
            tint=(1.0, 0.74, 0.32), rough=0.22, metal=0.0,
            emission=(1.0, 0.58, 0.16), emission_strength=9.0,
        ),
        # Warm interior architectural ceiling halo & linear coves (2900K cozy habitat glow)
        "warm_led": hst.make_pbr_material(
            "warm_led", "light",
            tint=(1.0, 0.86, 0.64), rough=0.24, metal=0.0,
            emission=(1.0, 0.74, 0.38), emission_strength=8.5,
        ),
        # Full-spectrum hydroponic grow bars & photobioreactor emerald glow
        "grow_led": hst.make_pbr_material(
            "grow_led", "light",
            tint=(0.82, 1.00, 0.90), rough=0.22, metal=0.0,
            emission=(0.48, 0.98, 0.74), emission_strength=7.5,
        ),
        # Glowing cyan aerospace telemetry displays (airlock, hydro, ECLSS)
        "control_screen": hst.make_pbr_material(
            "control_screen", "control_screen",
            tint=(0.24, 0.76, 0.96), rough=0.18, metal=0.05,
            emission=(0.18, 0.72, 0.96), emission_strength=4.5,
        ),
        # Manufactured louvered aerospace service panels (ECLSS & airlock lockers)
        "service_panel": hst.make_pbr_material(
            "service_panel", "service_panel",
            tint=(0.46, 0.49, 0.53), rough=0.40, metal=0.72,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.22, tex_mix=0.45,
        ),
        # Strictly planar architectural viewport glazing
        "glass": hst.make_pbr_material(
            "arch_glass", "arch_glass",
            tint=(0.80, 0.90, 0.92), rough=0.025, metal=0.0,
            alpha=0.16, ior=1.52,
        ),
    }


# ---------------------------------------------------------------------------
# Stage 1: Monolithic Watertight 3-Dome Armor Shell (`Lunar_Habitat_Armor_Shell`)
# ---------------------------------------------------------------------------
def build_monolithic_armor_shell(mats: dict):
    """Build 100% closed watertight 3-dome pressure hull (0 non-manifold, 0 boundary edges)
    with real punched viewport apertures, front `-Y` airlock portal, and `-X`/`+X` docking
    collar bulkhead passages!

    Returns `(shell_obj, viewport_specs, airlock_opening, collar_openings)`.
    """
    xs, ss = build_station_grids()
    nx = len(xs) - 1
    ns = len(ss) - 1

    # Classify each curved-vault quad cell (ix, iseg) as SOLID (True) or OPENING (False)
    solid = [[True] * ns for _ in range(nx)]
    viewport_cells = []  # list of (label, ix_list, iseg_list, side_sign)

    def x_mid(ix):
        return 0.5 * (xs[ix] + xs[ix + 1])

    def s_mid(iseg):
        return 0.5 * (ss[iseg] + ss[iseg + 1])

    # Identify exact viewport and airlock openings on the curved hull grid
    # 1. Wing panoramic viewports: 3 on West (-X) and 3 on East (+X), on BOTH front (-Y) and rear (+Y)
    wing_x_ranges = [(-10.95, -9.55), (-8.95, -7.55), (-6.95, -5.55), (5.55, 6.95), (7.55, 8.95), (9.55, 10.95)]
    for wi, (x0, x1) in enumerate(wing_x_ranges):
        ixs = [ix for ix in range(nx) if x0 + 1e-4 < x_mid(ix) < x1 - 1e-4]
        for side_lbl, s_lo, s_hi, s_sign in [("front", -0.90, -0.72, -1), ("rear", 0.72, 0.90, 1)]:
            isegs = [j for j in range(ns) if s_lo + 1e-4 < s_mid(j) < s_hi - 1e-4]
            for ix in ixs:
                for j in isegs:
                    solid[ix][j] = False
            viewport_cells.append((f"wing_{wi}_{side_lbl}", ixs, isegs, s_sign))

    # 2. Central Dome Clerestory Viewports: 3 on front (-Y) & 3 on rear (+Y) above the airlock!
    clere_x_ranges = [(-2.95, -1.75), (-0.90, 0.90), (1.75, 2.95)]
    for ci, (x0, x1) in enumerate(clere_x_ranges):
        ixs = [ix for ix in range(nx) if x0 + 1e-4 < x_mid(ix) < x1 - 1e-4]
        for side_lbl, s_lo, s_hi, s_sign in [("front", -0.56, -0.40, -1), ("rear", 0.40, 0.56, 1)]:
            isegs = [j for j in range(ns) if s_lo + 1e-4 < s_mid(j) < s_hi - 1e-4]
            for ix in ixs:
                for j in isegs:
                    solid[ix][j] = False
            viewport_cells.append((f"clere_{ci}_{side_lbl}", ixs, isegs, s_sign))

    # 3. Front -Y Airlock Portal Opening (X in [-0.90, +0.90], s in [-1.00, -0.72] -> Z in [0.76, ~3.10 m])
    airlock_ixs = [ix for ix in range(nx) if -0.90 + 1e-4 < x_mid(ix) < 0.90 - 1e-4]
    airlock_isegs = [j for j in range(ns) if -1.00 + 1e-4 < s_mid(j) < -0.72 - 1e-4]
    for ix in airlock_ixs:
        for j in airlock_isegs:
            solid[ix][j] = False

    # Build 2D indexed vertex grids for outer and inner surfaces + flat floor underside
    bm = bmesh.new()
    v_out = [[None] * len(ss) for _ in range(len(xs))]
    v_in = [[None] * len(ss) for _ in range(len(xs))]

    for i, x in enumerate(xs):
        for j, s in enumerate(ss):
            yo, zo = shell_profile_yz(x, s, inner=False)
            yi, zi = shell_profile_yz(x, s, inner=True)
            # Flatten front airlock portal jamb slightly to exact AIRLOCK_Y so door & hazard surround sit flush!
            if abs(x) <= 1.35 and s <= -0.71:
                blend = 1.0 if abs(x) <= 0.92 else max(0.0, (1.35 - abs(x)) / 0.43)
                yo = yo * (1.0 - blend) + AIRLOCK_Y * blend
                yi = yo + WALL_THICK
                if abs(s - (-0.72)) < 1e-4:
                    zo = FLOOR_Z + AIRLOCK_DOOR_H
                    zi = FLOOR_Z + AIRLOCK_DOOR_H
            v_out[i][j] = bm.verts.new((x, yo, zo))
            v_in[i][j] = bm.verts.new((x, yi, zi))

    # Material slots on Lunar_Habitat_Armor_Shell:
    #   slot 0 = hull_titanium (exterior steel armor & reveals)
    #   slot 1 = interior_ivory (warm insulated interior pressurized walls & vault ceiling)
    #   slot 2 = gunmetal (base foundation underside & collar bulkhead edges)
    def add_face(verts, mat_idx):
        try:
            f = bm.faces.new(verts)
            f.material_index = mat_idx
            return f
        except ValueError:
            return None

    # Emit outer & inner vault shell quads for SOLID cells
    for ix in range(nx):
        for j in range(ns):
            if not solid[ix][j]:
                continue
            # Outer face (outward normal)
            add_face((v_out[ix][j], v_out[ix + 1][j], v_out[ix + 1][j + 1], v_out[ix][j + 1]), 0)
            # Inner face (inward normal, reversed winding)
            add_face((v_in[ix][j + 1], v_in[ix + 1][j + 1], v_in[ix + 1][j], v_in[ix][j]), 1)

    # Bridge ALL opening boundaries (outer <-> inner reveals!) so every viewport & airlock edge is watertight!
    for ix in range(nx):
        for j in range(ns):
            if not solid[ix][j]:
                continue
            # Left X edge (ix) if ix > 0 and solid[ix-1][j] is False
            if ix > 0 and not solid[ix - 1][j]:
                add_face((v_out[ix][j], v_out[ix][j + 1], v_in[ix][j + 1], v_in[ix][j]), 0)
            # Right X edge (ix+1) if ix+1 < nx and solid[ix+1][j] is False
            if ix + 1 < nx and not solid[ix + 1][j]:
                add_face((v_out[ix + 1][j + 1], v_out[ix + 1][j], v_in[ix + 1][j], v_in[ix + 1][j + 1]), 0)
            # Lower S edge (j) if j > 0 and solid[ix][j-1] is False
            if j > 0 and not solid[ix][j - 1]:
                add_face((v_out[ix + 1][j], v_out[ix][j], v_in[ix][j], v_in[ix + 1][j]), 0)
            # Upper S edge (j+1) if j+1 < ns and solid[ix][j+1] is False
            if j + 1 < ns and not solid[ix][j + 1]:
                add_face((v_out[ix][j + 1], v_out[ix + 1][j + 1], v_in[ix + 1][j + 1], v_in[ix][j + 1]), 0)

    # Close base slab edges at j = 0 (front floor sill) and j = ns (rear floor sill)
    # Every base segment where solid[ix][0] is True gets bridged outer <-> inner!
    # Where solid[ix][0] is False (front airlock!), outer & inner are ALREADY open at the threshold —
    # wait: we must close the horizontal base loop cleanly so there are ZERO boundary edges!
    # Solution: close the full bottom foundation plate across the bottom of the shell:
    #   - At SOLID base edges: bridge v_out[ix][0] <-> v_in[ix][0] (and v_out[ix][ns] <-> v_in[ix][ns]).
    #   - At AIRLOCK base edges (solid[ix][0] is False): v_out[ix][0] and v_in[ix][0] have NO vault faces attached!
    #     They are unused on the vault, so we simply omit them (and clean isolated verts later), while the
    #     airlock vertical jamb faces already meet the floor slab cleanly!
    #   WAIT: check the bottom of the airlock vertical jamb face!
    #     At ix_left (left jamb of airlock, solid[ix_left-1][0]=True, solid[ix_left][0]=False):
    #     The jamb quad uses (v_out[ix_left][1], v_out[ix_left][0], v_in[ix_left][0], v_in[ix_left][1]).
    #     Its bottom edge is (v_out[ix_left][0], v_in[ix_left][0])!
    #     Meanwhile the neighboring solid cell's base cap uses (v_out[ix_left-1][0], v_out[ix_left][0], v_in[ix_left][0], v_in[ix_left-1][0]),
    #     which shares THAT EXACT edge (v_out[ix_left][0], v_in[ix_left][0])!!
    #     WAIT A SECOND! That means every single base edge around the airlock ALREADY shares exactly 2 faces!
    for ix in range(nx):
        if solid[ix][0]:
            add_face((v_out[ix + 1][0], v_out[ix][0], v_in[ix][0], v_in[ix + 1][0]), 2)
        if solid[ix][ns - 1]:
            add_face((v_out[ix][ns], v_out[ix + 1][ns], v_in[ix + 1][ns], v_in[ix][ns]), 2)

    # Close BOTH end bulkheads (West ix=0 at X=-12.65 and East ix=nx at X=+12.65) with clean rectangular
    # walk-through docking collar portals (Y in [-COLLAR_DOOR_W/2, +COLLAR_DOOR_W/2], Z in [FLOOR_Z, FLOOR_Z+COLLAR_DOOR_H])!
    # We construct each end bulkhead as a watertight perforated wall joining the outer arch ring (v_out[end][0..ns])
    # to the inner arch ring (v_in[end][0..ns]) while cutting out the central collar doorway!
    collar_hw = COLLAR_DOOR_W * 0.50       # 1.10 m
    collar_z1 = FLOOR_Z + COLLAR_DOOR_H    # 3.10 m

    for is_east in (False, True):
        ei = nx if is_east else 0
        x_ext = SHELL_END_X if is_east else -SHELL_END_X
        x_int = x_ext - (WALL_THICK if is_east else -WALL_THICK)

        # Create 4 corner vertices of the collar doorway on exterior & interior bulkhead faces
        # Order around doorway (excluding open floor edge): BL (-Y, FLOOR_Z), TL (-Y, z1), TR (+Y, z1), BR (+Y, FLOOR_Z)
        d_out = [
            bm.verts.new((x_ext, -collar_hw, FLOOR_Z)),
            bm.verts.new((x_ext, -collar_hw, collar_z1)),
            bm.verts.new((x_ext,  collar_hw, collar_z1)),
            bm.verts.new((x_ext,  collar_hw, FLOOR_Z)),
        ]
        d_in = [
            bm.verts.new((x_int, -collar_hw, FLOOR_Z)),
            bm.verts.new((x_int, -collar_hw, collar_z1)),
            bm.verts.new((x_int,  collar_hw, collar_z1)),
            bm.verts.new((x_int,  collar_hw, FLOOR_Z)),
        ]
        # Intermediate outer/inner perimeter ring shifted to x_int for inner bulkhead wall
        # Wait: v_in[ei][j] currently sits at x = x_ext! To give the end bulkhead real WALL_THICK (0.36 m) thickness
        # WITHOUT disconnecting from the longitudinal shell, we simply keep v_in[ei][j] on the inner vault boundary
        # AND pull ONLY the inner ring at ei inward by WALL_THICK along X (before building end faces)!
        for j in range(len(ss)):
            v_in[ei][j].co.x = x_int

        # Map each arch perimeter segment j -> j+1 cleanly onto the 4 doorway vertices so there are ZERO T-junctions:
        #   Front cheek (s < -0.50): maps to d[0] -> d[1]
        #   Upper lintel (-0.50 <= s <= +0.50): maps to d[1] -> d[2]
        #   Rear cheek (s > +0.50): maps to d[2] -> d[3]
        # Find exact split indices j_tl and j_tr in ss:
        j_tl = min(range(len(ss)), key=lambda j: abs(ss[j] - (-0.56)))
        j_tr = min(range(len(ss)), key=lambda j: abs(ss[j] - (+0.56)))

        def emit_bulkhead_sheet(ring, door_vs, flip, mat_idx):
            def tri(a, b, c):
                add_face((c, b, a) if flip else (a, b, c), mat_idx)

            def quad(a, b, c, d):
                add_face((d, c, b, a) if flip else (a, b, c, d), mat_idx)

            # Front side wall: ring[0..j_tl] fanned to door_vs[0] and door_vs[1]
            # Split front cheek at j_mid_f so bottom meets door_vs[0] and upper meets door_vs[1]
            j_f = max(1, j_tl - 2)
            for j in range(j_f):
                tri(ring[j], ring[j + 1], door_vs[0])
            quad(ring[j_f], ring[j_f + 1], door_vs[1], door_vs[0])
            for j in range(j_f + 1, j_tl):
                tri(ring[j], ring[j + 1], door_vs[1])

            # Top lintel over collar doorway: ring[j_tl..j_tr] to door_vs[1] -> door_vs[2]
            j_c = len(ss) // 2
            for j in range(j_tl, j_c - 1):
                tri(ring[j], ring[j + 1], door_vs[1])
            quad(ring[j_c - 1], ring[j_c + 1], door_vs[2], door_vs[1]) if False else None
            # Connect j_c-1 -> j_c -> j_c+1 cleanly with zero skipped vertices:
            tri(ring[j_c - 1], ring[j_c], door_vs[1])
            tri(ring[j_c], door_vs[2], door_vs[1])
            tri(ring[j_c], ring[j_c + 1], door_vs[2])
            for j in range(j_c + 1, j_tr):
                tri(ring[j], ring[j + 1], door_vs[2])

            # Rear side wall: ring[j_tr..ns] to door_vs[2] -> door_vs[3]
            j_r = min(ns - 1, j_tr + 2)
            for j in range(j_tr, j_r - 1):
                tri(ring[j], ring[j + 1], door_vs[2])
            quad(ring[j_r - 1], ring[j_r], door_vs[3], door_vs[2])
            for j in range(j_r, ns):
                tri(ring[j], ring[j + 1], door_vs[3])

        # Outer bulkhead face (normal outward: +X on East, -X on West)
        emit_bulkhead_sheet(v_out[ei], d_out, flip=not is_east, mat_idx=0)
        # Inner bulkhead face (normal inward: -X on East, +X on West)
        emit_bulkhead_sheet(v_in[ei], d_in, flip=is_east, mat_idx=1)

        # Bridge the collar doorway jambs (left, top, right) + bottom cheek sills (outer <-> inner)!
        if is_east:
            add_face((d_out[0], d_out[1], d_in[1], d_in[0]), 2)  # front jamb
            add_face((d_out[1], d_out[2], d_in[2], d_in[1]), 2)  # top lintel
            add_face((d_out[2], d_out[3], d_in[3], d_in[2]), 2)  # rear jamb
            # Base sill strips connecting ring[0]->d[0] and d[3]->ring[ns]
            add_face((v_out[ei][0], d_out[0], d_in[0], v_in[ei][0]), 2)
            add_face((d_out[3], v_out[ei][ns], v_in[ei][ns], d_in[3]), 2)
        else:
            add_face((d_in[0], d_in[1], d_out[1], d_out[0]), 2)
            add_face((d_in[1], d_in[2], d_out[2], d_out[1]), 2)
            add_face((d_in[2], d_in[3], d_out[3], d_out[2]), 2)
            add_face((v_in[ei][0], d_in[0], d_out[0], v_out[ei][0]), 2)
            add_face((d_in[3], v_in[ei][ns], v_out[ei][ns], d_out[3]), 2)

    # Remove any isolated unused verts (e.g. airlock floor-sill inner/outer intermediate verts)
    unused = [v for v in bm.verts if not v.link_faces]
    if unused:
        bmesh.ops.delete(bm, geom=unused, context="VERTS")

    # Record exact world-space corner quads of every viewport BEFORE freeing bm!
    viewport_specs = []
    for label, ixs, isegs, s_sign in viewport_cells:
        ix0, ix1 = min(ixs), max(ixs) + 1
        j0, j1 = min(isegs), max(isegs) + 1
        # Collect midpoint of outer & inner corner vertices for recessed planar window fitting
        p_bl = 0.5 * (v_out[ix0][j0].co.copy() + v_in[ix0][j0].co.copy())
        p_br = 0.5 * (v_out[ix1][j0].co.copy() + v_in[ix1][j0].co.copy())
        p_tr = 0.5 * (v_out[ix1][j1].co.copy() + v_in[ix1][j1].co.copy())
        p_tl = 0.5 * (v_out[ix0][j1].co.copy() + v_in[ix0][j1].co.copy())
        # Ensure consistent CCW orientation looking from outside
        if s_sign < 0:
            # Front (-Y): j increases upward (+Z), ix increases right (+X)
            corners = (p_bl, p_br, p_tr, p_tl)
        else:
            # Rear (+Y): j increases downward (-Z)! Flip j0/j1 and ix0/ix1 so bottom-left -> bottom-right -> top-right -> top-left
            corners = (p_tr, p_tl, p_bl, p_br)
        viewport_specs.append(dict(label=label, corners=corners, side_sign=s_sign))

    enforce_outward_closed_components(bm)

    # Verify strict 0 non-manifold & 0 boundary invariant right here!
    nm_edges = sum(1 for e in bm.edges if not e.is_manifold)
    bd_edges = sum(1 for e in bm.edges if e.is_boundary)
    print(f"ARMOR SHELL CHECK: verts={len(bm.verts)} faces={len(bm.faces)} nonmanifold={nm_edges} boundary={bd_edges}", flush=True)
    if nm_edges != 0 or bd_edges != 0:
        raise RuntimeError(f"Armor shell is not watertight! nonmanifold={nm_edges}, boundary={bd_edges}")

    shell_obj = hst.link_mesh(
        "Lunar_Habitat_Armor_Shell",
        bm,
        [mats["hull_titanium"], mats["interior_ivory"], mats["gunmetal"]],
        smooth=True,
        sharp_deg=34.0,
        uv_scale=0.35,
    )
    return shell_obj, viewport_specs


# ---------------------------------------------------------------------------
# Stage 2: Strictly Planar Armored Viewports & Frames (max_warp_mm == 0.000)
# ---------------------------------------------------------------------------
def build_viewports_and_glazing(viewport_specs: list, mats: dict):
    """Fit flush CNC-precision gunmetal armored viewport frames and strictly planar `arch_glass` panes
    by projecting each opening's exact 4 corners onto its best-fit plane (0.0000 mm warp, 0 overhang!).
    """
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()

    for vp in viewport_specs:
        c0, c1, c2, c3 = [Vector(c) for c in vp["corners"]]
        center = 0.25 * (c0 + c1 + c2 + c3)
        u_raw = (c1 - c0) + (c2 - c3)
        v_raw = (c3 - c0) + (c2 - c1)
        n = u_raw.cross(v_raw)
        if n.length < 1e-6:
            continue
        n.normalize()
        # Orient normal strictly outward (front side_sign=-1 -> n.y < 0; rear side_sign=+1 -> n.y > 0)
        if n.y * vp["side_sign"] < 0:
            n = -n

        # Project all 4 ACTUAL opening corners onto the exact plane (center, n) -> 0.0000 mm warp & exact reveal fit!
        # Shift plane slightly outward (+0.04 m along n) so inner ivory dome wall stays 100% smooth & clean!
        plane_c = center + n * 0.04
        proj = [c - n * (c - plane_c).dot(n) for c in (c0, c1, c2, c3)]
        # Ensure CCW ordering looking against outward normal n
        if ((proj[1] - proj[0]).cross(proj[2] - proj[0])).dot(n) < 0:
            proj = [proj[0], proj[3], proj[2], proj[1]]

        # Compute outer flange ring (1.03x slight seat into 0.36m wall reveal) and inner glass rim (inset 0.075 m)
        p_mid = 0.25 * (proj[0] + proj[1] + proj[2] + proj[3])

        def offset_poly(pts, inset_m):
            out = []
            for k in range(4):
                p_prev = pts[(k - 1) % 4]
                p_cur = pts[k]
                p_next = pts[(k + 1) % 4]
                e0 = (p_cur - p_prev).normalized()
                e1 = (p_next - p_cur).normalized()
                # Inward edge normals in the plane (n x e points inward for CCW polygon)
                in0 = n.cross(e0).normalized()
                in1 = n.cross(e1).normalized()
                bis = in0 + in1
                if bis.length < 1e-4:
                    bis = in0
                else:
                    bis.normalize()
                denom = max(0.45, bis.dot(in0))
                out.append(p_cur + bis * (inset_m / denom))
            return out

        outer_pts = offset_poly(proj, -0.025)   # seats 2.5 cm cleanly inside the 36 cm reveal
        inner_pts = offset_poly(proj,  0.072)   # 9.7 cm dark gunmetal armored frame width
        glass_pts = offset_poly(proj,  0.062)   # glass tucked 1.0 cm inside frame rebate

        # Build closed 3D beveled frame ring extruded along +-n (`depth = 0.22 m` strictly inside 0.36 m wall!)
        half_d = 0.110
        vo_f = [bm_frame.verts.new(p + n * half_d) for p in outer_pts]
        vi_f = [bm_frame.verts.new(p + n * half_d) for p in inner_pts]
        vo_b = [bm_frame.verts.new(p - n * half_d) for p in outer_pts]
        vi_b = [bm_frame.verts.new(p - n * half_d) for p in inner_pts]

        for k in range(4):
            kn = (k + 1) % 4
            bm_frame.faces.new((vo_f[k], vo_f[kn], vi_f[kn], vi_f[k]))  # outer face
            bm_frame.faces.new((vi_b[k], vi_b[kn], vo_b[kn], vo_b[k]))  # inner face
            bm_frame.faces.new((vo_b[k], vo_b[kn], vo_f[kn], vo_f[k]))  # perimeter wall
            bm_frame.faces.new((vi_f[k], vi_f[kn], vi_b[kn], vi_b[k]))  # inner glass rebate

        # Strictly planar glass quad (`glass_pts` all lie on exact plane `(plane_c, n)` -> 0.0000 mm warp!)
        bm_glass.faces.new(tuple(bm_glass.verts.new(p) for p in glass_pts))

    bmesh.ops.recalc_face_normals(bm_frame, faces=bm_frame.faces)
    bmesh.ops.recalc_face_normals(bm_glass, faces=bm_glass.faces)

    obj_frame = hst.link_mesh("viewport_frames", bm_frame, mats["gunmetal"], smooth=False, uv_scale=0.65)
    obj_glass = hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.40)
    return [obj_frame, obj_glass]


# ---------------------------------------------------------------------------
# Stage 3: Regolith Radiation Domes, Anchor Berms & Bolted Armor Clamp Ribs
# ---------------------------------------------------------------------------
def build_regolith_shield_and_armor_ribs(mats: dict):
    """Build the iconic sintered-regolith shielding domes, flanking collar berms reaching exact
    shipped bounds X[-15.297, +15.297] Y[-7.245, +7.249] Z[0.0, 8.600], bolted titanium clamp
    straps, overhanging almond visor rims, horizontal life-support conduits & exterior amber LEDs.
    """
    bm_reg = bmesh.new()
    bm_ribs = bmesh.new()
    bm_bolts = bmesh.new()
    bm_pipes = bmesh.new()
    bm_led = bmesh.new()
    bm_plinth = bmesh.new()
    bm_mli = bmesh.new()

    # 1. SOLID ARMORED BASE FOUNDATION PLINTH (Z = 0.000..FLOOR_Z under main hull)
    #    Smoothly hugs the curved 3-dome footprint and flares subtly at side lobes to exact Y = -7.245 / +7.249!
    xs_p = np.linspace(-SHELL_END_X, SHELL_END_X, 49)
    top_f, bot_f, top_r, bot_r = [], [], [], []
    for x in xs_p:
        x = float(x)
        # Smooth aerodynamic flared base skirt reaching exact Y = -7.245 / +7.249 at side lobe peaks (|X| ~ 8.35)
        flare = 0.36 * _gauss(abs(x), 8.35, 2.40)
        w = envelope_half_y(x) + 0.10
        w_bot = w + 0.16 + flare
        yf = -w
        yf_bot = -min(abs(TARGET_Y_MIN), w_bot)
        yr_bot = min(TARGET_Y_MAX, w_bot)
        if abs(x) < 1.35:
            b = 1.0 if abs(x) < 0.92 else (1.35 - abs(x)) / 0.43
            yf = yf * (1.0 - b) + (AIRLOCK_Y - 0.10) * b
            yf_bot = yf_bot * (1.0 - b) + (AIRLOCK_Y - 0.18) * b
        top_f.append(bm_plinth.verts.new((x, yf, FLOOR_Z - 0.08)))
        bot_f.append(bm_plinth.verts.new((x, yf_bot, TARGET_Z_MIN)))
        top_r.append(bm_plinth.verts.new((x, w, FLOOR_Z - 0.08)))
        bot_r.append(bm_plinth.verts.new((x, yr_bot, TARGET_Z_MIN)))
    for i in range(len(xs_p) - 1):
        bm_plinth.faces.new((bot_f[i], bot_f[i + 1], top_f[i + 1], top_f[i]))
        bm_plinth.faces.new((top_r[i], top_r[i + 1], bot_r[i + 1], bot_r[i]))
        bm_plinth.faces.new((top_f[i], top_f[i + 1], top_r[i + 1], top_r[i]))
        bm_plinth.faces.new((bot_r[i], bot_r[i + 1], bot_f[i + 1], bot_f[i]))
    bm_plinth.faces.new((bot_r[0], bot_f[0], top_f[0], top_r[0]))
    bm_plinth.faces.new((bot_f[-1], bot_r[-1], top_r[-1], top_f[-1]))

    # 2. SCULPTED SINTERED-REGOLITH RADIATION SHIELDING DOME CAP (atop all 3 domes!)
    #    Covers s in [-s_cap(x), +s_cap(x)] where s_cap sweeps lower over the side lobes & higher over
    #    the central clerestory brow — directly faithful to `b2_habitat-clean.png`!
    nx_r, ns_r = 56, 20
    xs_r = np.linspace(-SHELL_END_X + 0.15, SHELL_END_X - 0.15, nx_r)

    def regolith_s_limit(x):
        ax = abs(x)
        # Over central dome (ax < 3.6): stops above the 3 clerestory windows (s ~ 0.36)
        # Over side lobes (ax in [4.5, 11.8]): drapes lower over the side dome brows (s ~ 0.62)
        c_lim = 0.35
        w_lim = 0.61
        t = 1.0 - _gauss(ax, 0.0, 2.85)
        return c_lim + (w_lim - c_lim) * max(0.0, min(1.0, t))

    def regolith_bump(x, s):
        # Deterministic natural lunar regolith aggregate/pebble surface relief (no random jitter)
        return (
            0.068 * math.sin(1.45 * x + 2.3 * s * 6.0) * math.cos(1.10 * x - 3.1 * s * 5.0)
            + 0.038 * math.sin(3.3 * x + 7.5 * s)
            + 0.022 * math.cos(5.1 * x - 11.2 * s)
        )

    reg_top = [[None] * (ns_r + 1) for _ in range(nx_r)]
    reg_bot = [[None] * (ns_r + 1) for _ in range(nx_r)]
    for i, x in enumerate(xs_r):
        x = float(x)
        slim = regolith_s_limit(x)
        for j in range(ns_r + 1):
            u = -1.0 + 2.0 * j / ns_r  # -1..+1 across regolith cap
            s = u * slim
            yo, zo = shell_profile_yz(x, s, inner=False)
            # Outward radial direction from interior axis (x, 0, FLOOR_Z)
            dy, dz = yo, zo - FLOOR_Z
            rl = max(1e-5, math.hypot(dy, dz))
            ny, nz = dy / rl, dz / rl
            # Taper thickness cleanly to 0.06 m at the visor rim, swelling to 0.24 m at the crown
            edge_taper = max(0.0, 1.0 - u * u)
            thick = 0.07 + 0.16 * (edge_taper ** 0.65) + regolith_bump(x, s) * (0.25 + 0.75 * edge_taper)
            px = x
            py = yo + ny * thick
            pz = min(TARGET_Z_MAX - 0.08, zo + nz * thick)
            reg_top[i][j] = bm_reg.verts.new((px, py, pz))
            reg_bot[i][j] = bm_reg.verts.new((px, yo - ny * 0.04, max(FLOOR_Z + 0.1, zo - nz * 0.04)))

    # Scatter subtle deterministic angular lunar basalt pebbles/clods embedded on the 3 regolith domes
    # (matching the textured rocky lunar regolith cap of `b2_habitat-clean.png`!)
    rng_rock = np.random.default_rng(20261219)
    for _ in range(72):
        rx = float(rng_rock.uniform(-11.8, 11.8))
        # Avoid sitting directly on top of the 6 bolted clamping straps!
        if any(abs(rx - sx) < 0.55 for sx in (-10.35, -6.55, -1.55, 0.0, 1.55, 6.55, 10.35)):
            continue
        slim = regolith_s_limit(rx) * 0.82
        rs = float(rng_rock.uniform(-slim, slim))
        yo, zo = shell_profile_yz(rx, rs, inner=False)
        dy, dz = yo, zo - FLOOR_Z
        rl = max(1e-5, math.hypot(dy, dz))
        ny, nz = dy / rl, dz / rl
        u = rs / max(0.01, regolith_s_limit(rx))
        reg_t = 0.07 + 0.16 * (max(0.0, 1.0 - u * u) ** 0.65)
        rad = float(rng_rock.uniform(0.11, 0.24))
        c_rock = Vector((rx, yo + ny * (reg_t + rad * 0.18), min(TARGET_Z_MAX - 0.15, zo + nz * (reg_t + rad * 0.18))))
        res = bmesh.ops.create_icosphere(bm_reg, subdivisions=1, radius=rad)
        rot_r = Matrix.Rotation(float(rng_rock.uniform(0, math.tau)), 4, "Z") @ Matrix.Rotation(float(rng_rock.uniform(0, 1.2)), 4, "X")
        sc_r = Matrix.Diagonal((float(rng_rock.uniform(0.85, 1.35)), float(rng_rock.uniform(0.85, 1.35)), float(rng_rock.uniform(0.45, 0.72)), 1.0))
        bmesh.ops.transform(bm_reg, matrix=Matrix.Translation(c_rock) @ rot_r @ sc_r, verts=res["verts"])

    for i in range(nx_r - 1):
        for j in range(ns_r):
            bm_reg.faces.new((reg_top[i][j], reg_top[i + 1][j], reg_top[i + 1][j + 1], reg_top[i][j + 1]))
            bm_reg.faces.new((reg_bot[i][j + 1], reg_bot[i + 1][j + 1], reg_bot[i + 1][j], reg_bot[i][j]))
    # Close cap rim all around
    for i in range(nx_r - 1):
        bm_reg.faces.new((reg_bot[i][0], reg_bot[i + 1][0], reg_top[i + 1][0], reg_top[i][0]))
        bm_reg.faces.new((reg_top[i][ns_r], reg_top[i + 1][ns_r], reg_bot[i + 1][ns_r], reg_bot[i][ns_r]))
    for j in range(ns_r):
        bm_reg.faces.new((reg_bot[0][j + 1], reg_bot[0][j], reg_top[0][j], reg_top[0][j + 1]))
        bm_reg.faces.new((reg_top[-1][j + 1], reg_top[-1][j], reg_bot[-1][j], reg_bot[-1][j + 1]))

    # 3. FLANKING LUNAR REGOLITH ANCHOR BERMS AT BOTH -X & +X ENDS (Matches b2_habitat-clean.png!)
    #    Strictly OUTSIDE |X| >= SHELL_END_X (12.65 m) so ZERO regolith ever pokes into the interior rooms!
    #    Extends smoothly out to EXACT shipped `X = +-15.297 m` while staying safely `Z <= 0.34 m` directly
    #    beneath the collar bore (`|Y| <= 1.85 m`) so docked `lunar_tube` segments have 100% clearance!
    for side in (-1.0, 1.0):
        # 3a. Twin exterior regolith mound berms flanking each docking collar (strictly |X| in [12.66, 15.297]!)
        for y_sign in (-1.0, 1.0):
            nu_b, nv_b = 9, 7
            grid_b = [[None] * (nv_b + 1) for _ in range(nu_b + 1)]
            grid_f = [[None] * (nv_b + 1) for _ in range(nu_b + 1)]
            for iu in range(nu_b + 1):
                tu = iu / nu_b  # 0 at outer bulkhead face (|X|=12.66), 1 at outer toe (|X|=15.297)
                px = side * (SHELL_END_X + 0.01 + tu * (TARGET_HALF_X - (SHELL_END_X + 0.01)))
                y_in_b = 2.02 - 0.55 * tu
                y_out_b = 4.15 * (1.0 - tu) + 1.55 * tu
                for iv in range(nv_b + 1):
                    tv = iv / nv_b  # 0 at collar flank, 1 at outer toe
                    py = y_sign * (y_in_b + tv * (y_out_b - y_in_b))
                    ridge = (1.0 - tu) ** 1.15 * math.sin(math.pi * max(0.0, min(1.0, tv * 0.90 + 0.05)))
                    if iu == nu_b or iv == nv_b:
                        pz = TARGET_Z_MIN
                    else:
                        pz = TARGET_Z_MIN + max(0.02, 2.35 * ridge + 0.07 * math.sin(3.2 * px + 4.1 * py) * ridge)
                    grid_b[iu][iv] = bm_reg.verts.new((px, py, pz))
                    grid_f[iu][iv] = bm_reg.verts.new((px, py, TARGET_Z_MIN))
            for iu in range(nu_b):
                for iv in range(nv_b):
                    if side * y_sign > 0:
                        bm_reg.faces.new((grid_b[iu][iv], grid_b[iu + 1][iv], grid_b[iu + 1][iv + 1], grid_b[iu][iv + 1]))
                        bm_reg.faces.new((grid_f[iu][iv + 1], grid_f[iu + 1][iv + 1], grid_f[iu + 1][iv], grid_f[iu][iv]))
                    else:
                        bm_reg.faces.new((grid_b[iu][iv + 1], grid_b[iu + 1][iv + 1], grid_b[iu + 1][iv], grid_b[iu][iv]))
                        bm_reg.faces.new((grid_f[iu][iv], grid_f[iu + 1][iv], grid_f[iu + 1][iv + 1], grid_f[iu][iv + 1]))
            for iu in range(nu_b):
                bm_reg.faces.new((grid_f[iu][0], grid_f[iu + 1][0], grid_b[iu + 1][0], grid_b[iu][0]))
            for iv in range(nv_b):
                bm_reg.faces.new((grid_f[0][iv], grid_f[0][iv + 1], grid_b[0][iv + 1], grid_b[0][iv]))

        # 3b. Low compacted regolith cradle apron directly beneath the collar (X = 12.66..15.297, Z <= 0.28 m)
        add_box(bm_reg, (side * (0.5 * (SHELL_END_X + 0.02 + TARGET_HALF_X)), 0.0, 0.14),
                (TARGET_HALF_X - (SHELL_END_X + 0.02), 3.70, 0.28))

    # 3c. Sleek low aerodynamic base bumper lips on widest side lobe peaks to guarantee EXACT Y=[-7.245, +7.249]
    for y_t, y_s in [(TARGET_Y_MIN, -1.0), (TARGET_Y_MAX, 1.0)]:
        for x_c in (-8.35, 8.35):
            # Subtle ground-level sculpted regolith fillet hugging the flared armored plinth
            b_xs = np.linspace(x_c - 2.6, x_c + 2.6, 11)
            pts_f = [Vector((float(xx), y_s * (envelope_half_y(float(xx)) + 0.24 + 0.34 * _gauss(abs(float(xx)), 8.35, 1.80)), 0.06)) for xx in b_xs]
            # Clamp exact outer apex vertex cleanly to y_t
            mid_i = len(pts_f) // 2
            pts_f[mid_i].y = y_t + (0.04 if y_s < 0 else -0.04)
            nrms_f = [Vector((0.0, y_s, 0.35)).normalized() for _ in b_xs]
            add_sweep_strip(bm_reg, pts_f, nrms_f, half_w=0.06, thick=0.05)

    # 4. 7 ICONIC BOLTED TITANIUM-STEEL CLAMP STRAPS ARCHING OVER ALL 3 DOMES!
    #    Matches b2_habitat-clean.png: central keystone strap (crowning at EXACT Z=8.600 m!) +
    #    flanking central dome straps + twin bolted straps on West Lobe + twin bolted straps on East Lobe!
    strap_xs = [-10.35, -6.55, -2.05, 0.00, 2.05, 6.55, 10.35]
    for sx in strap_xs:
        slim = regolith_s_limit(sx) + 0.03
        n_st = 24
        pts, nrms = [], []
        is_keystone = abs(sx) < 0.20
        for k in range(n_st + 1):
            s = -slim + 2.0 * slim * k / n_st
            yo, zo = shell_profile_yz(sx, s, inner=False)
            dy, dz = yo, zo - FLOOR_Z
            rl = max(1e-5, math.hypot(dy, dz))
            ny, nz = dy / rl, dz / rl
            # Sit proud above regolith cap!
            u = s / max(0.01, slim)
            edge_taper = max(0.0, 1.0 - u * u)
            reg_t = 0.08 + 0.16 * (edge_taper ** 0.65)
            py = yo + ny * (reg_t - 0.02)
            pz = zo + nz * (reg_t - 0.02)
            if is_keystone:
                # Calibrate central keystone crown top to reach EXACT TARGET_Z_MAX = 8.600 m!
                pz = min(TARGET_Z_MAX - 0.160, pz + 0.04 * edge_taper)
            pts.append(Vector((sx, py, pz)))
            nrms.append(Vector((0.0, ny, nz)))
        add_sweep_strip(bm_ribs, pts, nrms, half_w=0.30 if is_keystone else 0.26, thick=0.160)

        # Crisp bolted fastener bosses along both edges of every clamping strap (2 per station!)
        for k in range(1, n_st, 2):
            c = pts[k] + nrms[k] * 0.165
            rot = nrms[k].to_track_quat("Z", "X").to_matrix().to_4x4()
            for dx_b in (-0.17, 0.17):
                add_cylinder(bm_bolts, c + Vector((dx_b, 0.0, 0.0)), radius=0.046, depth=0.042, segs=8, rot=rot)

        # Bolted structural rib anchor gusset brackets tying every clamp strap foot into the visor rim!
        for end_idx, y_dir in ((0, -1.0), (-1, 1.0)):
            fp = pts[end_idx]
            fn = nrms[end_idx]
            add_box(bm_bolts, fp + fn * 0.09 + Vector((0.0, y_dir * 0.08, -0.05)), (0.64, 0.34, 0.24))
            for dx_g in (-0.24, 0.24):
                add_box(bm_ribs, fp + fn * 0.05 + Vector((dx_g, y_dir * 0.12, -0.14)), (0.07, 0.38, 0.30))

    # 4b. HORIZONTAL ARMOR PANEL SEAM BELTS & ROOF ENVIRONMENTAL VENT / TELEMETRY SHROUD (AAA micro-detail!)
    for y_sign in (-1.0, 1.0):
        for x_side in (-1.0, 1.0):
            # Subtle recessed titanium armor belt seam rib sweeping between the upper & lower wing hull bands
            sm_xs = np.linspace(4.55, 11.45, 13)
            sm_pts, sm_nrms = [], []
            for xa in sm_xs:
                x = float(x_side * xa)
                yo, zo = shell_profile_yz(x, y_sign * 0.92, inner=False)
                sm_pts.append(Vector((x, yo + y_sign * 0.015, zo)))
                sm_nrms.append(Vector((0.0, y_sign, 0.10)).normalized())
            add_sweep_strip(bm_bolts, sm_pts, sm_nrms, half_w=0.032, thick=0.038)

    # Low-profile armored roof environmental pressure-relief vent manifold + gold-MLI collar + S-band telemetry stub
    # Positioned neatly on rear central dome shoulder (strictly <= TARGET_Z_MAX = 8.600 m!)
    vx, vy, vz = 0.0, 1.35, 8.12
    add_box(bm_bolts, (vx, vy, vz), (1.10, 0.62, 0.26))
    add_box(bm_mli,   (vx, vy, vz - 0.10), (1.16, 0.68, 0.08))
    for dx_v in (-0.34, 0.34):
        add_cylinder(bm_pipes, (vx + dx_v, vy, vz + 0.18), radius=0.11, depth=0.18, segs=12)
        add_cylinder(bm_bolts, (vx + dx_v, vy, vz + 0.28), radius=0.13, depth=0.04, segs=12)
    # Compact low-profile S-band comms dome on west side of vent (top Z = 8.54 m < 8.600 m)
    add_cylinder(bm_bolts, (-0.76, vy - 0.10, vz + 0.12), radius=0.14, depth=0.22, segs=12)
    add_cylinder(bm_mli,   (-0.76, vy - 0.10, vz + 0.25), radius=0.10, depth=0.06, segs=12)

    # 5. ICONIC OVERHANGING ARMORED VISOR BROWS & WARM AMBER LED COVES (Front -Y & Rear +Y!)
    #    5a. Central Dome curved upper visor brow + recessed warm amber LED cove directly above clerestory windows
    for y_sign in (-1.0, 1.0):
        c_xs = np.linspace(-3.85, 3.85, 19)
        brow_pts, brow_nrms = [], []
        led_pts, led_nrms = [], []
        for x in c_xs:
            x = float(x)
            s_edge = y_sign * (regolith_s_limit(x) + 0.02)
            yo, zo = shell_profile_yz(x, s_edge, inner=False)
            ny = y_sign * 0.88
            nz = 0.47
            brow_pts.append(Vector((x, yo + ny * 0.10, zo + nz * 0.10)))
            brow_nrms.append(Vector((0.0, ny, nz)))
            # Warm amber LED strip tucked directly under the visor lip!
            led_pts.append(Vector((x, yo + y_sign * 0.24, zo - 0.14)))
            led_nrms.append(Vector((0.0, y_sign * 0.55, -0.84)))
        add_sweep_strip(bm_ribs, brow_pts, brow_nrms, half_w=0.24, thick=0.34)
        add_sweep_strip(bm_led, led_pts, led_nrms, half_w=0.042, thick=0.045)

        # 5b. West & East Side-Lobe Sweeping Almond Visor Rims + Glowing Perimeter Amber LED Loops!
        for x_side in (-1.0, 1.0):
            # Upper sweeping arch over the 3 wing viewports (from x=+-4.2 to x=+-12.1)
            w_xs = np.linspace(4.25, 12.15, 17)
            u_pts, u_nrms = [], []
            ul_pts, ul_nrms = [], []
            for x_abs in w_xs:
                x = float(x_side * x_abs)
                s_edge = y_sign * (regolith_s_limit(x) + 0.02)
                yo, zo = shell_profile_yz(x, s_edge, inner=False)
                ny = y_sign * 0.90
                nz = 0.44
                u_pts.append(Vector((x, yo + ny * 0.12, zo + nz * 0.08)))
                u_nrms.append(Vector((0.0, ny, nz)))
                ul_pts.append(Vector((x, yo + y_sign * 0.22, zo - 0.13)))
                ul_nrms.append(Vector((0.0, y_sign * 0.50, -0.86)))
            add_sweep_strip(bm_ribs, u_pts, u_nrms, half_w=0.22, thick=0.34)
            add_sweep_strip(bm_led, ul_pts, ul_nrms, half_w=0.038, thick=0.042)

            # Outer curved almond frame return + glowing amber LED curve looping around the side-lobe bay!
            loop_pts, loop_nrms = [], []
            loop_led_pts, loop_led_nrms = [], []
            for k in range(11):
                ang = -0.45 * math.pi + (math.pi * 0.90) * k / 10.0
                x_abs = 11.75 + 0.52 * math.cos(ang)
                s_val = y_sign * (0.63 + 0.32 * (0.5 - 0.5 * math.sin(ang)))
                yo, zo = shell_profile_yz(x_side * x_abs, s_val, inner=False)
                loop_pts.append(Vector((x_side * x_abs, yo + y_sign * 0.18, zo)))
                loop_nrms.append(Vector((x_side * 0.45, y_sign * 0.89, 0.0)))
                loop_led_pts.append(Vector((x_side * (x_abs - 0.16), yo + y_sign * 0.22, zo)))
                loop_led_nrms.append(Vector((x_side * 0.30, y_sign * 0.95, 0.0)))
            add_sweep_strip(bm_ribs, loop_pts, loop_nrms, half_w=0.18, thick=0.22)
            add_sweep_strip(bm_led, loop_led_pts, loop_led_nrms, half_w=0.032, thick=0.036)

            # Lower almond LED return line sweeping cleanly above the conduit pipe (matching b2_habitat-clean.png!)
            ll_xs = np.linspace(4.80, 11.65, 13)
            ll_pts, ll_nrms = [], []
            for xa in ll_xs:
                x = float(x_side * xa)
                yo, zo = shell_profile_yz(x, y_sign * 0.96, inner=False)
                ll_pts.append(Vector((x, yo + y_sign * 0.15, zo + 0.16)))
                ll_nrms.append(Vector((0.0, y_sign, 0.12)).normalized())
            add_sweep_strip(bm_led, ll_pts, ll_nrms, half_w=0.028, thick=0.032)

    # 6. HEAVY HORIZONTAL BRUSHED-STEEL LIFE-SUPPORT CONDUIT PIPES (Matches b2_habitat-clean.png!)
    #    Runs along lower West & East dome flanks (Z = 0.50 m) on BOTH front (-Y) and rear (+Y),
    #    curving cleanly into the central airlock bulkhead with chunky bolted flange collars + ground LEDs!
    for y_sign in (-1.0, 1.0):
        for x_side in (-1.0, 1.0):
            p_xs = [2.65, 3.80, 5.20, 6.80, 8.40, 10.00, 11.40]
            pts_p = []
            for xa in p_xs:
                x = x_side * xa
                w = envelope_half_y(x) + 0.34
                z_p = 0.52 if xa > 3.2 else 0.72
                pts_p.append(Vector((x, y_sign * w, z_p)))
            # Elbow turn inward into central hub cheek wall at xa = 2.65
            pts_p.insert(0, Vector((x_side * 2.25, y_sign * (envelope_half_y(2.25) - 0.15), 0.76)))
            for a, b in zip(pts_p, pts_p[1:]):
                add_tube_segment(bm_pipes, a, b, radius=0.19, segs=12)
            # Bolted cylindrical pipe clamp collars + aerospace Gold-MLI thermal blanket sleeves at joints!
            for idx_c in (2, 4, 6):
                cp = pts_p[idx_c]
                t_dir = (pts_p[min(len(pts_p) - 1, idx_c + 1)] - pts_p[max(0, idx_c - 1)]).normalized()
                rot = t_dir.to_track_quat("Z", "X").to_matrix().to_4x4()
                add_cylinder(bm_bolts, cp, radius=0.255, depth=0.24, segs=12, rot=rot)
                # Gold-Kapton MLI thermal foil band flanking each pipe flange collar!
                for off_m in (-0.17, 0.17):
                    add_cylinder(bm_mli, cp + t_dir * off_m, radius=0.215, depth=0.11, segs=12, rot=rot)
                # Steel ground saddle support under clamp
                add_box(bm_bolts, (cp.x, cp.y, 0.24), (0.30, 0.34, 0.48))

            # Subtle recessed warm amber floor-level perimeter strip light beneath the conduit pipe!
            for lx_a, lx_b in [(5.4, 7.6), (8.8, 10.6)]:
                xm = x_side * 0.5 * (lx_a + lx_b)
                ym = y_sign * (envelope_half_y(xm) + 0.36)
                add_box(bm_led, (xm, ym, 0.12), (lx_b - lx_a, 0.06, 0.06))

    for bm in (bm_reg, bm_ribs, bm_bolts, bm_pipes, bm_led, bm_plinth, bm_mli):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return [
        hst.link_mesh("foundation_plinth", bm_plinth, mats["gunmetal"], smooth=False, uv_scale=0.35),
        hst.link_mesh("regolith_shield_domes", bm_reg, mats["regolith"], smooth=True, sharp_deg=45.0, uv_scale=0.45),
        hst.link_mesh("armor_structural_ribs", bm_ribs, mats["armor_rib"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("armor_bolts_and_clamps", bm_bolts, mats["gunmetal"], smooth=True, sharp_deg=38.0, uv_scale=1.0),
        hst.link_mesh("exterior_conduit_pipes", bm_pipes, mats["steel"], smooth=True, sharp_deg=42.0, uv_scale=0.65),
        hst.link_mesh("exterior_gold_mli", bm_mli, mats["gold_mli"], smooth=True, sharp_deg=38.0, uv_scale=1.0),
        hst.link_mesh("exterior_led_trim", bm_led, mats["amber_led"], smooth=False, uv_scale=0.8),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Pressurized Docking Collars (-X & +X) + Front Airlock & EVA Ramp
# ---------------------------------------------------------------------------
def build_docking_collars_and_airlock(mats: dict, out_dir: Path):
    """Build BOTH `-X` and `+X` cylindrical steel docking collars (`x = +-14.257, Y = 0.0, Z_c = 2.500`),
    the TRUE 2-DOOR PRESSURIZED EVA AIRLOCK CHAMBER (SAS) on `-Y` (`airlock_outer` -> grated dust-trap
    floor, twin EVA suit lockers, O2 pressure equalization manifold & cyan/amber cycle display, overhead
    circular air-shower ring -> `airlock_inner` glazed sliding pressure door), and export all 4 interactive
    `CITYDOR1` doors (`airlock_outer`, `airlock_inner`, `collar_west_door`, `collar_east_door`).
    """
    # Clean stale v1 single-door GLB if present
    stale_door = out_dir / "doors" / "airlock_front.glb"
    if stale_door.exists():
        stale_door.unlink()

    bm_collar = bmesh.new()
    bm_flange = bmesh.new()
    bm_led = bmesh.new()
    bm_cyan = bmesh.new()
    bm_haz_y = bmesh.new()
    bm_haz_k = bmesh.new()
    bm_ramp = bmesh.new()
    bm_steel = bmesh.new()
    bm_sas_ivory = bmesh.new()
    bm_sas_panel = bmesh.new()
    bm_sas_screen = bmesh.new()
    bm_sas_mli = bmesh.new()

    door_records = []

    # =========================================================================
    # 1. WEST (-X) & EAST (+X) PRESSURIZED CYLINDRICAL DOCKING COLLARS
    #    Matches COLLAR['lunar_habitat'] = (0.0, 1.04) -> face at X = +-14.257 m!
    # =========================================================================
    for side in (-1.0, 1.0):
        x_wall = side * SHELL_END_X           # +-12.650 m
        x_face = side * COLLAR_FACE_X         # +-14.257 m
        x_lo = min(x_wall, x_face)
        x_hi = max(x_wall, x_face)

        # Heavy cylindrical outer steel docking barrel sleeve (X = 12.65..14.257)
        # Inner sealing bore R=1.72m (> tube R_int=1.61m) + outer sleeve R=2.12m (> tube R_ext=1.985m)
        # guarantees >=120 mm solid light-tight overlap on BOTH -X female & +X male lunar_tube ends (#193)!
        add_annular_ring(
            bm_collar, x_lo, x_hi, COLLAR_Y, COLLAR_Z_CENTER,
            r_in=COLLAR_BORE_R, r_out=COLLAR_BARREL_R, segs=32, clip_z_min=0.05,
        )
        # Chunky bolted outer mating flange ring right at X = +-14.257 m (depth 0.24 m)
        x_fl0 = x_face - side * 0.24
        add_annular_ring(
            bm_flange, min(x_fl0, x_face), max(x_fl0, x_face), COLLAR_Y, COLLAR_Z_CENTER,
            r_in=COLLAR_BORE_R, r_out=COLLAR_FLANGE_R, segs=32, clip_z_min=0.05,
        )
        # Mid-barrel reinforcing stiffening ring + recessed aerospace Gold-MLI thermal bellows band!
        x_mid = side * (SHELL_END_X + 0.65)
        add_annular_ring(
            bm_flange, x_mid - 0.10, x_mid + 0.10, COLLAR_Y, COLLAR_Z_CENTER,
            r_in=COLLAR_BARREL_R - 0.02, r_out=COLLAR_FLANGE_R - 0.06, segs=32, clip_z_min=0.05,
        )
        x_mli = side * (SHELL_END_X + 0.94)
        add_annular_ring(
            bm_sas_mli, x_mli - 0.09, x_mli + 0.09, COLLAR_Y, COLLAR_Z_CENTER,
            r_in=COLLAR_BARREL_R - 0.01, r_out=COLLAR_BARREL_R + 0.045, segs=32, clip_z_min=0.45,
        )

        # 8 radial triangular structural gusset fins welding collar barrel cleanly to the dome bulkhead!
        for k in range(8):
            ang = math.pi * 0.125 + math.tau * k / 8.0
            cy, cz = math.cos(ang), math.sin(ang)
            if COLLAR_Z_CENTER + COLLAR_BARREL_R * cz < 0.70:
                continue
            r_mid = COLLAR_BARREL_R + 0.08
            gx = side * (SHELL_END_X + 0.32)
            gy = COLLAR_Y + r_mid * cy
            gz = COLLAR_Z_CENTER + r_mid * cz
            rot_g = Matrix.Rotation(ang, 4, "X")
            add_box(bm_flange, (gx, gy, gz), (0.62, 0.24, 0.07), rot=rot_g)

        # 12 bolted perimeter bosses around each collar flange
        for k in range(12):
            ang = math.tau * k / 12.0
            by = COLLAR_Y + (COLLAR_FLANGE_R - 0.10) * math.cos(ang)
            bz = COLLAR_Z_CENTER + (COLLAR_FLANGE_R - 0.10) * math.sin(ang)
            if bz < 0.35:
                continue
            rot_x = Matrix.Rotation(math.pi * 0.5, 4, "Y")
            add_cylinder(bm_steel, (x_face + side * 0.02, by, bz), radius=0.055, depth=0.055, segs=8, rot=rot_x)

        # Glowing warm amber circular docking LED ring on outer collar face (R=2.01..2.09m: stays 100% visible
        # around the docked lunar_tube R_ext<=1.985m seam!) + inner warm collar interior glow ring!
        x_led_out = x_face + side * 0.012
        add_annular_ring(
            bm_led, x_led_out - 0.015, x_led_out + 0.015, COLLAR_Y, COLLAR_Z_CENTER,
            r_in=2.01, r_out=2.09, segs=32, clip_z_min=0.55,
        )
        x_led_in = side * (SHELL_END_X + 0.85)
        add_annular_ring(
            bm_led, x_led_in - 0.035, x_led_in + 0.035, COLLAR_Y, COLLAR_Z_CENTER,
            r_in=COLLAR_BORE_R - 0.03, r_out=COLLAR_BORE_R + 0.01, segs=32, clip_z_min=FLOOR_Z + 0.12,
        )

        # Top amber docking beacon housing perched cleanly atop each collar (Matches b2_habitat-clean.png!)
        bx = side * (COLLAR_FACE_X - 0.42)
        bz_top = COLLAR_Z_CENTER + COLLAR_BARREL_R
        add_cylinder(bm_flange, (bx, 0.0, bz_top + 0.10), radius=0.18, depth=0.22, segs=12)
        add_cylinder(bm_led,    (bx, 0.0, bz_top + 0.28), radius=0.13, depth=0.22, segs=12)
        add_cylinder(bm_flange, (bx, 0.0, bz_top + 0.40), radius=0.15, depth=0.04, segs=12)

        # Flat pressurized steel walkway deck inside collar tunnel extending flush to X = +-14.26 m!
        # Top strictly at FLOOR_Z = 0.760 m, width = 2.30 m (Y in [-1.15, +1.15])
        deck_len = abs(x_face - (x_wall - side * WALL_THICK))
        deck_cx = 0.5 * (x_face + (x_wall - side * WALL_THICK))
        add_box(bm_ramp, (deck_cx, 0.0, FLOOR_Z - 0.26), (deck_len, COLLAR_WALK_HALF_W * 2.0 + 0.30, 0.52))
        # Grounded steel collar cradle plinth below collar walkway (down to Z = 0.000)
        add_box(bm_flange, (deck_cx, 0.0, 0.24), (deck_len - 0.10, 3.00, 0.48))

        # Interior collar vestibule tunnel arch frame + warm amber threshold floor guide bars
        for y_s in (-1.0, 1.0):
            add_box(bm_led, (deck_cx, y_s * (COLLAR_WALK_HALF_W - 0.06), FLOOR_Z + 0.012), (deck_len - 0.18, 0.045, 0.024))
            # Armored vestibule wall cheeks tucked inside |X| <= 13.85 (clear of lunar_tube tip at |X|=14.207!)
            cheeks_len = 13.80 - SHELL_END_X
            add_box(bm_collar, (side * (SHELL_END_X + 0.5 * cheeks_len), y_s * 1.44, FLOOR_Z + 1.22),
                    (cheeks_len, 0.54, 2.44))

        # Subtle yellow/black industrial caution strips flanking the collar bulkhead doorway
        x_frame = x_wall - side * (WALL_THICK + 0.02)
        for y_s in (-1.0, 1.0):
            for k in range(6):
                z_seg = FLOOR_Z + 0.18 + k * 0.36
                target_bm = bm_haz_y if (k % 2 == 0) else bm_haz_k
                add_box(target_bm, (x_frame, y_s * (COLLAR_DOOR_W * 0.5 + 0.12), z_seg), (0.06, 0.18, 0.34))

        # Interactive CITYDOR1 Collar Bulkhead Blast Door (`collar_west_door` / `collar_east_door`)
        door_id = "collar_west_door" if side < 0 else "collar_east_door"
        x_door = side * (SHELL_END_X - WALL_THICK * 0.50)
        p0 = Vector((x_door, -COLLAR_DOOR_W * 0.5, FLOOR_Z))
        p1 = Vector((x_door,  COLLAR_DOOR_W * 0.5, FLOOR_Z))
        out_n = Vector((side, 0.0, 0.0))
        slide_vec = Vector((0.0, 2.15, 0.0))
        door_records.append(
            _export_armored_sliding_door(
                out_dir, door_id, p0, p1, FLOOR_Z, FLOOR_Z + COLLAR_DOOR_H,
                out_n, slide_vec, mats, style="collar_blast",
            )
        )
        # Flush brushed stainless door sill track plate + recessed collar threshold floor grate bars
        add_box(bm_steel, (x_door, 0.0, FLOOR_Z + 0.006), (0.14, COLLAR_DOOR_W + 0.10, 0.012))
        x_grate = x_wall - side * (WALL_THICK + 0.42)
        for gy in np.linspace(-0.95, 0.95, 9):
            add_box(bm_steel, (x_grate, float(gy), FLOOR_Z + 0.005), (0.34, 0.04, 0.010))

    # =========================================================================
    # 2. FRONT -Y TRUE 2-DOOR PRESSURIZED EVA AIRLOCK CHAMBER (SAS) + EVA RAMP
    #    Outer hatch (`airlock_outer`, Y=-4.71) -> 2.40 m enclosed grated EVA SAS ->
    #    Inner glazed pressure door (`airlock_inner`, Y=-2.45) into central living hub!
    # =========================================================================
    aw_half = AIRLOCK_DOOR_W * 0.50   # 0.90 m
    az_top = FLOOR_Z + AIRLOCK_DOOR_H  # 3.06 m

    # 2a. Heavy exterior beveled armored steel airlock surround cowling (matches b2_habitat-clean.png!)
    add_box(bm_collar, (-aw_half - 0.24, AIRLOCK_Y - 0.18, FLOOR_Z + AIRLOCK_DOOR_H * 0.5), (0.48, 0.52, AIRLOCK_DOOR_H + 0.42))
    add_box(bm_collar, ( aw_half + 0.24, AIRLOCK_Y - 0.18, FLOOR_Z + AIRLOCK_DOOR_H * 0.5), (0.48, 0.52, AIRLOCK_DOOR_H + 0.42))
    add_box(bm_collar, (0.0, AIRLOCK_Y - 0.18, az_top + 0.24), (AIRLOCK_DOOR_W + 0.96, 0.56, 0.48))

    # Alternating YELLOW / BLACK industrial hazard blocks framing left, right & top arch of outer airlock!
    for x_s in (-1.0, 1.0):
        for k in range(7):
            z_seg = FLOOR_Z + 0.17 + k * 0.33
            tbm = bm_haz_y if (k % 2 == 0) else bm_haz_k
            add_box(tbm, (x_s * (aw_half + 0.14), AIRLOCK_Y - 0.43, z_seg), (0.24, 0.07, 0.31))
    for k in range(7):
        x_seg = -0.96 + k * 0.32
        tbm = bm_haz_y if (k % 2 == 0) else bm_haz_k
        add_box(tbm, (x_seg, AIRLOCK_Y - 0.43, az_top + 0.16), (0.30, 0.07, 0.24))

    # Flanking vertical warm-amber status light bars & top rotating amber beacon dome (proud above arch!)
    for x_s in (-1.0, 1.0):
        add_box(bm_flange, (x_s * (aw_half + 0.40), AIRLOCK_Y - 0.41, FLOOR_Z + 1.22), (0.14, 0.10, 1.75))
        add_box(bm_led,    (x_s * (aw_half + 0.40), AIRLOCK_Y - 0.46, FLOOR_Z + 1.22), (0.065, 0.045, 1.56))
    add_cylinder(bm_flange, (0.0, AIRLOCK_Y - 0.52, az_top + 0.50), radius=0.22, depth=0.14, segs=14)
    add_cylinder(bm_led,    (0.0, AIRLOCK_Y - 0.52, az_top + 0.70), radius=0.16, depth=0.28, segs=14)
    add_cylinder(bm_flange, (0.0, AIRLOCK_Y - 0.52, az_top + 0.85), radius=0.17, depth=0.05, segs=14)

    # Flush flat illuminated airlock entry porch (Y in [-5.50, -4.60], Z = 0.760 m)
    porch_w = 2.60
    porch_len = abs(AIRLOCK_PORCH_Y - (AIRLOCK_Y + WALL_THICK))
    porch_cy = 0.5 * (AIRLOCK_PORCH_Y + (AIRLOCK_Y + WALL_THICK))
    add_box(bm_ramp, (0.0, porch_cy, FLOOR_Z * 0.5), (porch_w, porch_len, FLOOR_Z))
    add_box(bm_led, (0.0, AIRLOCK_PORCH_Y - 0.02, FLOOR_Z - 0.04), (porch_w - 0.16, 0.05, 0.05))

    # Smooth wide beveled armored EVA entry ramp descending from (Y = -5.50, Z = 0.760) to (Y = -7.245, Z = 0.000)
    rw_top = 1.30
    rw_bot = 1.55
    y_top, y_bot = AIRLOCK_PORCH_Y, AIRLOCK_RAMP_Y
    v_r = [
        bm_ramp.verts.new((-rw_bot, y_bot, TARGET_Z_MIN)),
        bm_ramp.verts.new(( rw_bot, y_bot, TARGET_Z_MIN)),
        bm_ramp.verts.new(( rw_top, y_top, TARGET_Z_MIN)),
        bm_ramp.verts.new((-rw_top, y_top, TARGET_Z_MIN)),
        bm_ramp.verts.new((-rw_bot, y_bot, TARGET_Z_MIN + 0.025)),
        bm_ramp.verts.new(( rw_bot, y_bot, TARGET_Z_MIN + 0.025)),
        bm_ramp.verts.new(( rw_top, y_top, FLOOR_Z)),
        bm_ramp.verts.new((-rw_top, y_top, FLOOR_Z)),
    ]
    bm_ramp.faces.new((v_r[4], v_r[5], v_r[6], v_r[7]))
    bm_ramp.faces.new((v_r[3], v_r[2], v_r[1], v_r[0]))
    bm_ramp.faces.new((v_r[0], v_r[1], v_r[5], v_r[4]))
    bm_ramp.faces.new((v_r[2], v_r[3], v_r[7], v_r[6]))
    bm_ramp.faces.new((v_r[3], v_r[0], v_r[4], v_r[7]))
    bm_ramp.faces.new((v_r[1], v_r[2], v_r[6], v_r[5]))

    for x_s in (-1.0, 1.0):
        a_c = Vector((x_s * (rw_bot - 0.06), y_bot + 0.06, 0.08))
        b_c = Vector((x_s * (rw_top - 0.06), y_top, FLOOR_Z + 0.08))
        add_quad_beam(bm_flange, a_c, b_c, width=0.14, height=0.16)
        add_quad_beam(bm_led, a_c + Z_AXIS * 0.085, b_c + Z_AXIS * 0.085, width=0.04, height=0.03)
    for k in range(1, 7):
        t = k / 7.0
        yt = y_bot + t * (y_top - y_bot)
        zt = (TARGET_Z_MIN + 0.025) + t * (FLOOR_Z - (TARGET_Z_MIN + 0.025))
        wt = 2.0 * (rw_bot + t * (rw_top - rw_bot) - 0.22)
        add_box(bm_steel, (0.0, yt, zt + 0.004), (wt, 0.055, 0.012))

    # 2b. ENCLOSED 2.40 m DEEP PRESSURIZED EVA AIRLOCK CHAMBER (SAS)!
    #     Spans X in [-SAS_HALF_W, +SAS_HALF_W] (-1.88..+1.88), Y in [AIRLOCK_Y + 0.20, AIRLOCK_INNER_Y] (-4.65..-2.45),
    #     Z in [FLOOR_Z, SAS_CEIL_Z] (0.76..3.42 m), topped by 0.22 m pressurized structural ceiling deck!
    sas_y0 = AIRLOCK_Y + 0.20       # -4.65 m (just inside outer blast hatch)
    sas_y1 = AIRLOCK_INNER_Y        # -2.45 m (inner glazed pressure bulkhead)
    sas_ym = 0.5 * (sas_y0 + sas_y1)  # -3.55 m
    sas_len = sas_y1 - sas_y0       # 2.20 m clear chamber (+ 0.20 m portal depth = 2.40 m SAS!)
    sas_h = SAS_CEIL_Z - FLOOR_Z    # 2.66 m clear interior height
    sas_wt = 0.16                   # Airtight chamber wall thickness
    sas_in_x = SAS_HALF_W - sas_wt  # 1.72 m inner chamber wall face

    # Helper: single-sided subdivided inward-facing ivory panel (ZERO buried back faces -> crisp DX12 GI!)
    def add_oriented_grid(bm, p0, p1, p2, p3, nx_g=3, ny_g=3, nx_t=0.0, ny_t=0.0, nz_t=0.0):
        v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
        n_test = (v1 - v0).cross(v2 - v0)
        flip = n_test.dot(Vector((nx_t, ny_t, nz_t))) < 0.0
        grid = []
        for ix in range(nx_g + 1):
            u = ix / float(nx_g)
            row = []
            for iy in range(ny_g + 1):
                v = iy / float(ny_g)
                pt = (1.0 - u) * (1.0 - v) * v0 + u * (1.0 - v) * v1 + u * v * v2 + (1.0 - u) * v * v3
                row.append(bm.verts.new(pt))
            grid.append(row)
        for ix in range(nx_g):
            for iy in range(ny_g):
                a, b, c, d = grid[ix][iy], grid[ix + 1][iy], grid[ix + 1][iy + 1], grid[ix][iy + 1]
                bm.faces.new((a, d, c, b) if flip else (a, b, c, d))

    # Side airtight bulkhead walls (West X=-1.88..-1.72, East X=+1.72..+1.88): steel exterior + single-sided inward ivory liner!
    for x_s in (-1.0, 1.0):
        add_box(bm_collar, (x_s * (SAS_HALF_W - 0.06), sas_ym, FLOOR_Z + 0.5 * sas_h + 0.11), (0.12, sas_len + 0.24, sas_h + 0.22))
        add_box(bm_collar, (x_s * (SAS_HALF_W - 0.08), AIRLOCK_Y - 0.05, FLOOR_Z + 0.5 * sas_h + 0.11), (0.16, 0.45, sas_h + 0.22))

    # Single-sided inward West SAS wall framed cleanly AROUND the recessed steel EVA suit locker bay (zero buried verts!)
    xi_w = -(sas_in_x - 0.004)
    add_oriented_grid(
        bm_sas_ivory,
        (xi_w, sas_y0, FLOOR_Z), (xi_w, sas_ym - 0.78, FLOOR_Z),
        (xi_w, sas_ym - 0.78, SAS_CEIL_Z), (xi_w, sas_y0, SAS_CEIL_Z),
        nx_g=1, ny_g=3, nx_t=1.0,
    )
    add_oriented_grid(
        bm_sas_ivory,
        (xi_w, sas_ym + 0.78, FLOOR_Z), (xi_w, sas_y1, FLOOR_Z),
        (xi_w, sas_y1, SAS_CEIL_Z), (xi_w, sas_ym + 0.78, SAS_CEIL_Z),
        nx_g=1, ny_g=3, nx_t=1.0,
    )
    add_oriented_grid(
        bm_sas_ivory,
        (xi_w, sas_ym - 0.78, FLOOR_Z + 2.34), (xi_w, sas_ym + 0.78, FLOOR_Z + 2.34),
        (xi_w, sas_ym + 0.78, SAS_CEIL_Z), (xi_w, sas_ym - 0.78, SAS_CEIL_Z),
        nx_g=3, ny_g=1, nx_t=1.0,
    )
    # Single-sided inward East SAS wall framed cleanly AROUND the solid O2 manifold cabinet (zero buried vertices!)
    xi_e = (sas_in_x - 0.004)
    add_oriented_grid(
        bm_sas_ivory,
        (xi_e, sas_y0, FLOOR_Z), (xi_e, sas_ym - 0.78, FLOOR_Z),
        (xi_e, sas_ym - 0.78, SAS_CEIL_Z), (xi_e, sas_y0, SAS_CEIL_Z),
        nx_g=1, ny_g=3, nx_t=-1.0,
    )
    add_oriented_grid(
        bm_sas_ivory,
        (xi_e, sas_ym + 0.78, FLOOR_Z), (xi_e, sas_y1, FLOOR_Z),
        (xi_e, sas_y1, SAS_CEIL_Z), (xi_e, sas_ym + 0.78, SAS_CEIL_Z),
        nx_g=1, ny_g=3, nx_t=-1.0,
    )
    add_oriented_grid(
        bm_sas_ivory,
        (xi_e, sas_ym - 0.78, FLOOR_Z + 2.32), (xi_e, sas_ym + 0.78, FLOOR_Z + 2.32),
        (xi_e, sas_ym + 0.78, SAS_CEIL_Z), (xi_e, sas_ym - 0.78, SAS_CEIL_Z),
        nx_g=3, ny_g=1, nx_t=-1.0,
    )

    # Solid airtight SAS pressurized ceiling deck (`Z = SAS_CEIL_Z..SAS_CEIL_Z + 0.22`) — subdivided single-sided -Z ivory ceiling!
    add_oriented_grid(
        bm_sas_ivory,
        (-sas_in_x, sas_y0, SAS_CEIL_Z - 0.004), ( sas_in_x, sas_y0, SAS_CEIL_Z - 0.004),
        ( sas_in_x, sas_y1, SAS_CEIL_Z - 0.004), (-sas_in_x, sas_y1, SAS_CEIL_Z - 0.004),
        nx_g=4, ny_g=4, nz_t=-1.0,
    )
    add_box(bm_collar, (0.0, sas_ym, SAS_CEIL_Z + 0.11), (SAS_HALF_W * 2.0 + 0.04, sas_len + 0.30, 0.22))
    # Clean aerospace service plenum ribs across top of SAS box (visible from the hub atrium!)
    for px in (-1.20, 0.0, 1.20):
        add_box(bm_flange, (px, sas_ym, SAS_CEIL_Z + 0.23), (0.16, sas_len + 0.22, 0.06))

    # North SAS bulkhead wall at `Y = AIRLOCK_INNER_Y (-2.45 m)` split cleanly around `airlock_inner` (X in [-0.90, +0.90])!
    cheek_w = SAS_HALF_W - aw_half  # 0.98 m on each side
    frame_edge_x = aw_half + 0.12   # 1.02 m (strictly outside gunmetal door frame so zero ivory verts are buried!)
    frame_top_z = az_top + 0.12     # 3.18 m
    for x_s in (-1.0, 1.0):
        cx = x_s * (aw_half + 0.5 * cheek_w)
        add_box(bm_collar, (cx, sas_y1, FLOOR_Z + 0.5 * sas_h), (cheek_w, 0.16, sas_h))
        x0_hub = frame_edge_x if x_s > 0 else -SAS_HALF_W
        x1_hub = SAS_HALF_W if x_s > 0 else -frame_edge_x
        x0_sas = frame_edge_x if x_s > 0 else -sas_in_x
        x1_sas = sas_in_x if x_s > 0 else -frame_edge_x
        # Single-sided hub-facing (+Y) & SAS-facing (-Y) subdivided ivory architectural wall claddings
        add_oriented_grid(bm_sas_ivory, (x0_hub, sas_y1 + 0.085, FLOOR_Z), (x1_hub, sas_y1 + 0.085, FLOOR_Z),
                          (x1_hub, sas_y1 + 0.085, SAS_CEIL_Z), (x0_hub, sas_y1 + 0.085, SAS_CEIL_Z),
                          nx_g=2, ny_g=3, ny_t=1.0)
        add_oriented_grid(bm_sas_ivory, (x0_sas, sas_y1 - 0.085, FLOOR_Z), (x1_sas, sas_y1 - 0.085, FLOOR_Z),
                          (x1_sas, sas_y1 - 0.085, SAS_CEIL_Z), (x0_sas, sas_y1 - 0.085, SAS_CEIL_Z),
                          nx_g=2, ny_g=3, ny_t=-1.0)
    # Upper header lintel above `airlock_inner` (Z = 3.06..3.64 m)
    lintel_h = (SAS_CEIL_Z + 0.22) - az_top
    add_box(bm_collar, (0.0, sas_y1, az_top + 0.5 * lintel_h), (SAS_HALF_W * 2.0, 0.16, lintel_h))
    add_oriented_grid(bm_sas_ivory, (-SAS_HALF_W, sas_y1 + 0.085, frame_top_z), (SAS_HALF_W, sas_y1 + 0.085, frame_top_z),
                      (SAS_HALF_W, sas_y1 + 0.085, SAS_CEIL_Z + 0.22), (-SAS_HALF_W, sas_y1 + 0.085, SAS_CEIL_Z + 0.22),
                      nx_g=4, ny_g=1, ny_t=1.0)
    add_oriented_grid(bm_sas_ivory, (-sas_in_x, sas_y1 - 0.085, frame_top_z), (sas_in_x, sas_y1 - 0.085, frame_top_z),
                      (sas_in_x, sas_y1 - 0.085, SAS_CEIL_Z), (-sas_in_x, sas_y1 - 0.085, SAS_CEIL_Z),
                      nx_g=4, ny_g=1, ny_t=-1.0)
    # Gunmetal portal frame & glowing cyan/amber interlock status bars flanking `airlock_inner` on BOTH sides!
    for x_s in (-1.0, 1.0):
        add_box(bm_flange, (x_s * (aw_half + 0.06), sas_y1, FLOOR_Z + 0.5 * AIRLOCK_DOOR_H), (0.12, 0.24, AIRLOCK_DOOR_H + 0.12))
        add_box(bm_cyan,   (x_s * (aw_half + 0.18), sas_y1 + 0.11, FLOOR_Z + 1.35), (0.04, 0.03, 1.30))
        add_box(bm_cyan,   (x_s * (aw_half + 0.18), sas_y1 - 0.11, FLOOR_Z + 1.35), (0.04, 0.03, 1.30))
    add_box(bm_flange, (0.0, sas_y1, az_top + 0.06), (AIRLOCK_DOOR_W + 0.24, 0.24, 0.12))
    # Glowing cyan SAS status header & amber interlock indicator on BOTH inner and hub sides
    add_box(bm_sas_screen, (0.0, sas_y1 + 0.11, az_top + 0.26), (0.96, 0.03, 0.18))
    add_box(bm_sas_screen, (0.0, sas_y1 - 0.11, az_top + 0.26), (0.96, 0.03, 0.18))
    add_box(bm_led,        (0.0, sas_y1 + 0.11, az_top + 0.42), (1.35, 0.03, 0.04))
    add_box(bm_led,        (0.0, sas_y1 - 0.11, az_top + 0.42), (1.35, 0.03, 0.04))

    # 2c. INSIDE THE EVA SAS CHAMBER — GRATED DUST-TRAP FLOOR, EVA SUIT LOCKERS, O2 MANIFOLD & AIR-SHOWER RING!
    #     * Recessed Lunar-Dust Trap Floor Grate (flush walkable at FLOOR_Z = 0.760 m!)
    add_box(bm_flange, (0.0, sas_ym, FLOOR_Z - 0.04), (2.26, sas_len - 0.16, 0.06))  # dark dust-catch trough beneath grate
    for x_s in (-1.0, 1.0):
        add_box(bm_steel, (x_s * 1.12, sas_ym, FLOOR_Z + 0.005), (0.08, sas_len - 0.12, 0.012))  # perimeter grate border rails
        add_box(bm_cyan,  (x_s * 1.04, sas_ym, FLOOR_Z + 0.007), (0.03, sas_len - 0.24, 0.012))  # cyan floor cycle guide strips
    for k in range(13):
        gy = sas_y0 + 0.18 + k * ((sas_len - 0.36) / 12.0)
        add_box(bm_steel, (0.0, gy, FLOOR_Z + 0.004), (2.00, 0.048, 0.010))  # slotted steel dust-trap grate slats!
    for gx in (-0.65, 0.0, 0.65):
        add_box(bm_steel, (gx, sas_ym, FLOOR_Z + 0.004), (0.04, sas_len - 0.28, 0.010))  # longitudinal cross-bars

    #     * WEST SAS WALL (`X = -1.72..-1.24`, `Y in [-4.30, -2.80]`): TWIN RECESSED EVA SUIT LOCKERS
    #       WITH SCULPTED EVA HELMETS + GOLD-MLI VISORS, PLSS BACKPACKS & PAIRED LUNAR BOOTS!
    lx_wall = -sas_in_x + 0.24  # -1.48 m (keeps central X in [-1.18, +1.18] 100% clear!)
    add_box(bm_collar, (lx_wall - 0.21, sas_ym, FLOOR_Z + 1.28), (0.04, 1.56, 2.00))  # brushed titanium locker backplane
    add_box(bm_flange, (lx_wall, sas_ym, FLOOR_Z + 0.16), (0.46, 1.56, 0.32))  # boot-decon plinth
    add_box(bm_flange, (lx_wall, sas_ym, FLOOR_Z + 2.28), (0.48, 1.56, 0.12))  # upper helmet shelf hood
    add_box(bm_steel,  (lx_wall, sas_ym, FLOOR_Z + 1.82), (0.42, 1.48, 0.024)) # helmet shelf deck
    for dy_div in (-0.75, 0.0, 0.75):
        add_box(bm_collar, (lx_wall, sas_ym + dy_div, FLOOR_Z + 1.18), (0.46, 0.06, 2.24))  # bay dividers
    for dy_bay in (-0.375, 0.375):
        by = sas_ym + dy_bay
        add_box(bm_sas_panel, (lx_wall + 0.23, by, FLOOR_Z + 0.16), (0.03, 0.62, 0.24))  # boot-vent louver
        add_box(bm_steel,     (lx_wall + 0.04, by, FLOOR_Z + 0.33), (0.34, 0.56, 0.02))  # steel boot drip tray
        # Paired EVA lunar boots seated on the drip tray
        for db in (-0.11, 0.11):
            add_box(bm_flange,    (lx_wall + 0.06, by + db, FLOOR_Z + 0.38), (0.28, 0.12, 0.08))
            add_box(bm_sas_panel, (lx_wall + 0.01, by + db, FLOOR_Z + 0.53), (0.16, 0.12, 0.24))
        add_tube_segment(bm_steel, (lx_wall + 0.06, by - 0.28, FLOOR_Z + 1.72),
                         (lx_wall + 0.06, by + 0.28, FLOOR_Z + 1.72), radius=0.016, segs=8)  # EVA suit hanger bar
        add_box(bm_collar,    (lx_wall - 0.05, by, FLOOR_Z + 1.24), (0.24, 0.44, 0.62))  # PLSS life-support backpack dock
        add_box(bm_sas_panel, (lx_wall + 0.09, by, FLOOR_Z + 1.32), (0.05, 0.32, 0.34))  # chest DCM unit
        add_box(bm_cyan,      (lx_wall + 0.12, by, FLOOR_Z + 1.42), (0.02, 0.16, 0.06))  # DCM telemetry bar
        add_box(bm_sas_mli,   (lx_wall + 0.09, by, FLOOR_Z + 1.04), (0.04, 0.34, 0.14))  # gold-MLI thermal belt
        # Sculpted EVA helmet with gold-MLI reflective sun visor resting on upper shelf (`Z = FLOOR_Z + 1.98`)
        add_cylinder(bm_flange, (lx_wall + 0.02, by, FLOOR_Z + 1.85), radius=0.125, depth=0.04, segs=16)  # neck ring
        res_h = bmesh.ops.create_uvsphere(bm_sas_panel, u_segments=20, v_segments=12, radius=0.145)
        bmesh.ops.transform(bm_sas_panel, matrix=Matrix.Translation((lx_wall + 0.02, by, FLOOR_Z + 1.99)), verts=res_h["verts"])
        res_v = bmesh.ops.create_uvsphere(bm_sas_mli, u_segments=16, v_segments=10, radius=0.126)
        bmesh.ops.transform(
            bm_sas_mli,
            matrix=Matrix.Translation((lx_wall + 0.085, by, FLOOR_Z + 1.99)) @ Matrix.Diagonal((0.72, 0.92, 0.78, 1.0)),
            verts=res_v["verts"],
        )
        add_box(bm_led,       (lx_wall + 0.16, by, FLOOR_Z + 2.20), (0.05, 0.54, 0.03))  # warm bay light bar

    #     * EAST SAS WALL (`X = +1.24..+1.72`, `Y in [-4.30, -2.80]`): O2/N2 PRESSURE EQUALIZATION MANIFOLD & CYCLE DISPLAY!
    #       (Twin gold-MLI O2/N2 bottles on South half + glowing cyan/amber pressure-cycle display & valve wheel on North half!)
    rx_wall = sas_in_x - 0.24   # +1.48 m (keeps central X in [-1.18, +1.18] 100% clear!)
    add_box(bm_flange,     (rx_wall + 0.06, sas_ym, FLOOR_Z + 1.18), (0.34, 1.54, 2.26))
    add_box(bm_sas_panel,  (rx_wall - 0.12, sas_ym + 0.36, FLOOR_Z + 0.74), (0.04, 0.64, 0.94))
    add_box(bm_sas_screen, (rx_wall - 0.13, sas_ym + 0.36, FLOOR_Z + 1.58), (0.04, 0.68, 0.48))  # glowing cyan pressure-cycle display!
    add_box(bm_cyan,       (rx_wall - 0.13, sas_ym + 0.36, FLOOR_Z + 1.94), (0.03, 0.64, 0.04))  # cyan interlock status bar
    add_box(bm_led,        (rx_wall - 0.13, sas_ym + 0.36, FLOOR_Z + 2.04), (0.03, 0.64, 0.04))  # amber depressurization warning bar
    # Twin vertical O2/N2 high-pressure equalization bottles (Gold-MLI wrapped!) + brushed stainless manifold pipes & valve wheel!
    for dy_t in (-0.52, -0.18):
        ty = sas_ym + dy_t
        add_cylinder(bm_steel,   (rx_wall - 0.06, ty, FLOOR_Z + 0.95), radius=0.11, depth=1.18, segs=12)
        add_cylinder(bm_sas_mli, (rx_wall - 0.06, ty, FLOOR_Z + 0.95), radius=0.116, depth=0.66, segs=12)
        add_tube_segment(bm_steel, (rx_wall - 0.06, ty, FLOOR_Z + 1.54), (rx_wall - 0.06, ty, SAS_CEIL_Z - 0.04), radius=0.032, segs=8)
    # Cross manifold header + pressure equalizer isolation handwheel
    add_tube_segment(bm_steel, (rx_wall - 0.06, sas_ym - 0.58, FLOOR_Z + 1.80),
                     (rx_wall - 0.06, sas_ym - 0.12, FLOOR_Z + 1.80), radius=0.028, segs=8)
    rot_val = Matrix.Rotation(math.pi * 0.5, 4, "Y")
    add_cylinder(bm_haz_y, (rx_wall - 0.14, sas_ym - 0.35, FLOOR_Z + 1.80), radius=0.095, depth=0.03, segs=10, rot=rot_val)

    #     * OVERHEAD CIRCULAR AIR-SHOWER DECONTAMINATION RING (`Z = SAS_CEIL_Z - 0.08 = 3.34 m`, centered `(0.0, sas_ym)`)!
    r_sh = 0.88
    n_sh = 24
    sh_pts = [Vector((r_sh * math.cos(math.tau * k / n_sh), sas_ym + r_sh * math.sin(math.tau * k / n_sh), SAS_CEIL_Z - 0.07)) for k in range(n_sh)]
    sh_nrms = [Vector((0.0, 0.0, -1.0)) for _ in range(n_sh)]
    add_sweep_strip(bm_flange, [p + Z_AXIS * 0.05 for p in sh_pts], sh_nrms, half_w=0.085, thick=0.06, close_loop=True)
    add_sweep_strip(bm_cyan,   sh_pts, sh_nrms, half_w=0.045, thick=0.035, close_loop=True)
    # 8 angled stainless air-jet nozzles spaced around the air-shower ring
    for k in range(8):
        ang = math.tau * k / 8.0
        nx_p, ny_p = r_sh * math.cos(ang), sas_ym + r_sh * math.sin(ang)
        add_cylinder(bm_steel, (nx_p, ny_p, SAS_CEIL_Z - 0.13), radius=0.032, depth=0.08, segs=8)

    # 2d. EXPORT BOTH SAS INTERACTIVE `CITYDOR1` DOORS (`airlock_outer` & `airlock_inner`)!
    #     Door #1: `airlock_outer` — Heavy armored bolted vault hatch with central circular spoked wheel (`Y = -4.71 m`)!
    ap0 = Vector((-aw_half, AIRLOCK_Y + 0.14, FLOOR_Z))
    ap1 = Vector(( aw_half, AIRLOCK_Y + 0.14, FLOOR_Z))
    door_records.append(
        _export_armored_sliding_door(
            out_dir, "airlock_outer", ap0, ap1, FLOOR_Z, az_top,
            Vector((0.0, -1.0, 0.0)), Vector((1.74, 0.0, 0.0)), mats, style="vault_wheel", interact_radius=2.4,
        )
    )
    add_box(bm_steel, (0.0, AIRLOCK_Y + 0.14, FLOOR_Z + 0.006), (AIRLOCK_DOOR_W + 0.10, 0.14, 0.012))

    #     Door #2: `airlock_inner` — Sleek glazed sliding pressure door separating SAS from central living hub (`Y = -2.45 m`)!
    ip0 = Vector((-aw_half, AIRLOCK_INNER_Y, FLOOR_Z))
    ip1 = Vector(( aw_half, AIRLOCK_INNER_Y, FLOOR_Z))
    door_records.append(
        _export_armored_sliding_door(
            out_dir, "airlock_inner", ip0, ip1, FLOOR_Z, az_top,
            Vector((0.0, -1.0, 0.0)), Vector((1.74, 0.0, 0.0)), mats, style="sas_inner_glazed", interact_radius=2.4,
        )
    )
    add_box(bm_steel, (0.0, AIRLOCK_INNER_Y, FLOOR_Z + 0.006), (AIRLOCK_DOOR_W + 0.10, 0.14, 0.012))

    for bm in (bm_collar, bm_flange, bm_led, bm_cyan, bm_haz_y, bm_haz_k, bm_ramp, bm_steel,
               bm_sas_panel, bm_sas_screen, bm_sas_mli):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Single-sided inward-oriented `bm_sas_ivory` keeps exact authored normals (never blind-recalc!)
    bm_sas_ivory.normal_update()

    objs = [
        hst.link_mesh("docking_collars", bm_collar, mats["hull_titanium"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("collar_flanges_and_beacons", bm_flange, mats["gunmetal"], smooth=True, sharp_deg=35.0, uv_scale=0.65),
        hst.link_mesh("collar_and_airlock_leds", bm_led, mats["amber_led"], smooth=False, uv_scale=0.8),
        hst.link_mesh("sas_cyan_interlock_leds", bm_cyan, mats["cyan_led"], smooth=False, uv_scale=0.8),
        hst.link_mesh("airlock_hazard_yellow", bm_haz_y, mats["hazard_yellow"], smooth=False, uv_scale=0.8),
        hst.link_mesh("airlock_hazard_black", bm_haz_k, mats["hazard_black"], smooth=False, uv_scale=0.8),
        hst.link_mesh("entry_step_eva_ramp", bm_ramp, mats["deck_slate"], smooth=False, uv_scale=0.50),
        hst.link_mesh("airlock_and_collar_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=38.0, uv_scale=1.0),
        hst.link_mesh("sas_interior_liner", bm_sas_ivory, mats["interior_ivory"], smooth=False, uv_scale=0.45),
        hst.link_mesh("sas_service_panels", bm_sas_panel, mats["service_panel"], smooth=True, sharp_deg=38.0, uv_scale=0.90),
        hst.link_mesh("sas_telemetry_screens", bm_sas_screen, mats["control_screen"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_and_collar_gold_mli", bm_sas_mli, mats["gold_mli"], smooth=True, sharp_deg=38.0, uv_scale=1.0),
    ]
    return objs, door_records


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
    style: str = "collar_blast",
    interact_radius: float = 2.8,
) -> dict:
    """Author a heavy Direction B sliding blast/airlock door leaf (`vault_wheel`, `sas_inner_glazed`,
    or `collar_blast`) and export door-local GLB via `interactive_doors.py`.
    """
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
    # Strictly right-handed rotation matrix (u along local +X, y_rh = Z x u along local +Y, Z up -> det == +1!)
    y_rh = Z_AXIS.cross(u).normalized()
    mid_xy = 0.5 * (Vector((p0.x, p0.y, 0.0)) + Vector((p1.x, p1.y, 0.0)))
    yaw = math.atan2(u.y, u.x)
    rot = Matrix((
        (u.x, y_rh.x, 0.0, 0.0),
        (u.y, y_rh.y, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))

    thick = 0.115 if style != "sas_inner_glazed" else 0.088
    w_leaf = width - 0.025
    h_leaf = height - 0.024
    zc = z_bot + 0.012 + 0.5 * h_leaf
    led_mat = mats["cyan_led"] if style == "sas_inner_glazed" else mats["amber_led"]

    if style == "vault_wheel":
        # Iconic heavy bolted outer vacuum blast hatch with central circular spoked handwheel (b2_habitat-clean.png!)
        add_box(bm_leaf, mid_xy + Z_AXIS * zc, (w_leaf, thick, h_leaf), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_bot + 0.14), (w_leaf + 0.01, thick + 0.025, 0.22), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_top - 0.14), (w_leaf + 0.01, thick + 0.025, 0.22), rot=rot)
        for sx in (-1.0, 1.0):
            add_box(bm_trim, mid_xy + u * (sx * (0.5 * w_leaf - 0.08)) + Z_AXIS * zc, (0.14, thick + 0.022, h_leaf), rot=rot)
            for lz in (0.45, 1.15, 1.85):
                add_box(bm_steel, mid_xy + u * (sx * (0.5 * w_leaf - 0.05)) + n * (thick * 0.5 + 0.03) + Z_AXIS * (z_bot + lz),
                        (0.16, 0.06, 0.14), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_bot + 1.15), (w_leaf - 0.22, thick + 0.03, 0.11), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * zc, (0.11, thick + 0.03, h_leaf - 0.34), rot=rot)

        wheel_z = z_bot + 1.15
        for face_s in (-1.0, 1.0):
            wc = mid_xy + n * (face_s * (thick * 0.5 + 0.055)) + Z_AXIS * wheel_z
            rot_w = n.to_track_quat("Z", "X").to_matrix().to_4x4()
            add_cylinder(bm_steel, wc, radius=0.095, depth=0.075, segs=12, rot=rot_w)
            r_wh = 0.34
            for k in range(12):
                a0 = math.tau * k / 12.0
                a1 = math.tau * (k + 1) / 12.0
                pa = wc + u * (r_wh * math.cos(a0)) + Z_AXIS * (r_wh * math.sin(a0))
                pb = wc + u * (r_wh * math.cos(a1)) + Z_AXIS * (r_wh * math.sin(a1))
                add_tube_segment(bm_steel, pa, pb, radius=0.026, segs=8)
            for k in range(6):
                a0 = math.tau * k / 6.0
                pe = wc + u * (r_wh * math.cos(a0)) + Z_AXIS * (r_wh * math.sin(a0))
                add_tube_segment(bm_steel, wc, pe, radius=0.020, segs=6)
        for face_s in (-1.0, 1.0):
            add_box(bm_led, mid_xy + n * (face_s * (thick * 0.5 + 0.012)) + Z_AXIS * (z_bot + 1.82), (0.36, 0.02, 0.05), rot=rot)
    else:
        # Glazed sliding pressurized door (`sas_inner_glazed` large panoramic pane or `collar_blast` observation pane)
        if style == "sas_inner_glazed":
            z_win0 = z_bot + 0.86
            z_win1 = z_bot + 2.04
            w_win = 1.16
            hx_handle = 0.70
        else:
            z_win0 = z_bot + 1.18
            z_win1 = z_bot + 1.94
            w_win = 0.92
            hx_handle = 0.72

        add_box(bm_leaf, mid_xy + Z_AXIS * (0.5 * (z_bot + 0.012 + z_win0)), (w_leaf, thick, z_win0 - z_bot - 0.012), rot=rot)
        add_box(bm_leaf, mid_xy + Z_AXIS * (0.5 * (z_win1 + z_top - 0.012)), (w_leaf, thick, z_top - 0.012 - z_win1), rot=rot)
        stile_w = 0.5 * (w_leaf - w_win)
        for sx in (-1.0, 1.0):
            add_box(bm_leaf, mid_xy + u * (sx * (0.5 * w_win + 0.5 * stile_w)) + Z_AXIS * (0.5 * (z_win0 + z_win1)),
                    (stile_w, thick, z_win1 - z_win0), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_bot + 0.14), (w_leaf + 0.01, thick + 0.02, 0.24), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_win0 + 0.03), (w_win + 0.12, thick + 0.025, 0.06), rot=rot)
        add_box(bm_trim, mid_xy + Z_AXIS * (z_win1 - 0.03), (w_win + 0.12, thick + 0.025, 0.06), rot=rot)
        for sx in (-1.0, 1.0):
            add_box(bm_trim, mid_xy + u * (sx * (0.5 * w_win + 0.03)) + Z_AXIS * (0.5 * (z_win0 + z_win1)),
                    (0.06, thick + 0.025, z_win1 - z_win0), rot=rot)

        # Strictly planar clear glass viewport pane inside sliding pressure door!
        g0 = mid_xy - u * (0.5 * w_win) + Z_AXIS * (z_win0 + 0.04)
        g1 = mid_xy + u * (0.5 * w_win) + Z_AXIS * (z_win0 + 0.04)
        g2 = mid_xy + u * (0.5 * w_win) + Z_AXIS * (z_win1 - 0.04)
        g3 = mid_xy - u * (0.5 * w_win) + Z_AXIS * (z_win1 - 0.04)
        bm_glass.faces.new((
            bm_glass.verts.new(g0), bm_glass.verts.new(g1),
            bm_glass.verts.new(g2), bm_glass.verts.new(g3),
        ))

        for face_s in (-1.0, 1.0):
            off = n * (face_s * (thick * 0.5 + 0.042))
            for hx in (-hx_handle, hx_handle):
                hp = mid_xy + u * hx + off
                add_tube_segment(bm_steel, hp + Z_AXIS * (z_bot + DOOR_HANDLE_H - 0.26),
                                 hp + Z_AXIS * (z_bot + DOOR_HANDLE_H + 0.26), radius=0.016, segs=8)
                for dz in (-0.20, 0.20):
                    add_tube_segment(bm_steel, mid_xy + u * hx + n * (face_s * thick * 0.5) + Z_AXIS * (z_bot + DOOR_HANDLE_H + dz),
                                     hp + Z_AXIS * (z_bot + DOOR_HANDLE_H + dz), radius=0.012, segs=6)
            add_box(bm_led, mid_xy + n * (face_s * (thick * 0.5 + 0.012)) + Z_AXIS * (z_top - 0.14), (0.62, 0.02, 0.04), rot=rot)

    parts = [
        ("leaf", bm_leaf, mats["armor_rib"], False, 35.0, 0.65),
        ("trim", bm_trim, mats["gunmetal"], False, 35.0, 0.8),
        ("steel", bm_steel, mats["steel"], True, 38.0, 1.0),
        ("led", bm_led, led_mat, False, 35.0, 1.0),
    ]
    if len(bm_glass.faces) > 0:
        parts.append(("glass", bm_glass, mats["glass"], False, 35.0, 0.5))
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
        "interact_radius": interact_radius,
        "sky_vis": 0.65,
        "warm_lamp": 0.72,
        "ao": 0.88,
    }


# ---------------------------------------------------------------------------
# Stage 5: Warm Pressurized Crew Interior (Floors, Coves, Hydroponics, Galley, ECLSS, Alcoves)
# ---------------------------------------------------------------------------
def build_pressurized_interior(mats: dict):
    """Build the warm, livable 1:1 lunar habitat interior at Z = FLOOR_Z (0.760 m):
      - Full interior pressurized floor deck (dark-titanium spine + warm honey-oak living zones)
      - Interior structural brushed-titanium arch ring ribs & warm linear ceiling LED coves
      - Iconic suspended circular warm-amber LED ceiling halo inside Central Dome (Z = 5.65 m)
      - Hero bespoke CAD Lunar Hydroponics & Algae Bioreactor Grow Wall (North Central Hub)
      - Compact Built-in Crew Galley Counter with sink & overhead storage (West Wing)
      - Private Sleeping Alcove slatted-oak divider & warm lit headboards (South-East Wing)
      - ECLSS Environmental Life-Support Locker Bank & Airlock EVA Suit Bays (`service_panel` + `control_screen`)
    """
    bm_spine = bmesh.new()
    bm_oak_fl = bmesh.new()
    bm_ribs = bmesh.new()
    bm_led_warm = bmesh.new()
    bm_led_grow = bmesh.new()
    bm_slats = bmesh.new()
    bm_counter = bmesh.new()
    bm_soil = bmesh.new()
    bm_steel = bmesh.new()
    bm_gun = bmesh.new()
    bm_panel = bmesh.new()
    bm_screen = bmesh.new()

    # 1. INTERIOR FLOOR DECK AT EXACT FLOOR_Z = 0.760 m (100% single-sided +Z walkable surfaces:
    #    ZERO buried underside faces -> 100% UV1 texels on visible flooring & luminous DX12 LampGI!)
    #    1a. Central pressurized dark-slate titanium walkway spine running straight from -X to +X collar
    #        plus cross-aisle from front -Y SAS chamber (Y=-4.75) to north hydroponics wall (Y=+4.60)!
    spine_hw = 1.15

    def add_top_grid(bm, x0, y0, x1, y1, z, nx_g, ny_g):
        xs_g = np.linspace(x0, x1, nx_g + 1)
        ys_g = np.linspace(y0, y1, ny_g + 1)
        g = [[bm.verts.new((float(x), float(y), z)) for y in ys_g] for x in xs_g]
        for ix in range(nx_g):
            for iy in range(ny_g):
                bm.faces.new((g[ix][iy], g[ix + 1][iy], g[ix + 1][iy + 1], g[ix][iy + 1]))

    # Disjoint +Z subdivided spine panels (west wing, central hub + SAS floor, east wing) — crisp UV1 & AO sampling!
    add_top_grid(bm_spine, -SHELL_END_X + 0.05, -spine_hw, -1.88, spine_hw, FLOOR_Z, 10, 2)
    add_top_grid(bm_spine,  1.88, -spine_hw,  SHELL_END_X - 0.05, spine_hw, FLOOR_Z, 10, 2)
    add_top_grid(bm_spine, -1.88, AIRLOCK_Y + 0.14, 1.88, 4.65, FLOOR_Z, 4, 10)

    # Recessed brushed-steel floor grate border rails, titanium expansion joints & amber guide strips!
    for y_s in (-1.0, 1.0):
        for xa, xb in [(-12.15, -2.05), (2.05, 12.15)]:
            add_box(bm_led_warm, (0.5 * (xa + xb), y_s * (spine_hw - 0.06), FLOOR_Z + 0.004), (xb - xa, 0.032, 0.008))
            add_box(bm_steel,    (0.5 * (xa + xb), y_s * (spine_hw + 0.015), FLOOR_Z + 0.003), (xb - xa, 0.045, 0.006))
    for ex_x in (-10.60, -7.25, -4.25, 4.25, 7.25, 10.60):
        add_box(bm_steel, (ex_x, 0.0, FLOOR_Z + 0.003), (0.045, spine_hw * 2.0 - 0.16, 0.006))
    # Recessed stainless hydroponics drainage floor grate strip directly in front of the grow wall (`Y = 4.10 m`)!
    add_box(bm_gun, (0.0, 4.08, FLOOR_Z + 0.002), (5.50, 0.28, 0.005))
    for k in range(25):
        gx_d = -2.64 + k * (5.28 / 24.0)
        add_box(bm_steel, (gx_d, 4.08, FLOOR_Z + 0.005), (0.045, 0.24, 0.008))

    #    1b. Warm honey-oak living-zone flooring panels covering all West & East wing rooms flush at FLOOR_Z!
    #        Strictly single-sided +Z quads conforming inside `envelope_half_y(x) - WALL_THICK` (0 buried faces!)
    for x_seg_lo, x_seg_hi in [(-SHELL_END_X + WALL_THICK + 0.04, -1.88), (1.88, SHELL_END_X - WALL_THICK - 0.04)]:
        xs_fl = np.linspace(x_seg_lo, x_seg_hi, 17)
        for y_s in (-1.0, 1.0):
            v_in_t, v_out_t = [], []
            for x in xs_fl:
                x = float(x)
                w_in = envelope_half_y(x) - WALL_THICK + 0.12
                y0 = y_s * (spine_hw + 0.01)
                y1 = y_s * w_in
                v_in_t.append(bm_oak_fl.verts.new((x, y0, FLOOR_Z - 0.001)))
                v_out_t.append(bm_oak_fl.verts.new((x, y1, FLOOR_Z - 0.001)))
            for i in range(len(xs_fl) - 1):
                if y_s > 0:
                    bm_oak_fl.faces.new((v_in_t[i], v_in_t[i + 1], v_out_t[i + 1], v_out_t[i]))
                else:
                    bm_oak_fl.faces.new((v_out_t[i], v_out_t[i + 1], v_in_t[i + 1], v_in_t[i]))

    # 2. INTERIOR STRUCTURAL ARCH RING RIBS, OVERHEAD HVAC DUCTS & WARM LINEAR CEILING LED COVES
    #    Clean architectural aerospace frame rings arching gracefully across the pressurized interior
    #    at waist transitions & wing bays, hiding soft recessed warm linear LED coves!
    for rx in (-10.60, -7.25, -4.25, 4.25, 7.25, 10.60):
        pts_r, nrms_r = [], []
        pts_l, nrms_l = [], []
        for k in range(21):
            s = -0.92 + 1.84 * k / 20.0
            yi, zi = shell_profile_yz(rx, s, inner=True)
            dy, dz = -yi, FLOOR_Z + 1.8 - zi
            rl = max(1e-5, math.hypot(dy, dz))
            in_n = Vector((0.0, dy / rl, dz / rl))
            pts_r.append(Vector((rx, yi, zi)) - in_n * 0.02)
            nrms_r.append(in_n)
            if abs(s) <= 0.42:
                pts_l.append(Vector((rx, yi, zi)) + in_n * 0.12)
                nrms_l.append(in_n)
        add_sweep_strip(bm_ribs, pts_r, nrms_r, half_w=0.11, thick=0.14)
        add_sweep_strip(bm_led_warm, pts_l, nrms_l, half_w=0.045, thick=0.035)

    #    2a. Sleek overhead pressurized HVAC air-circulation ducts hugging upper interior vault (West & East wings!)
    for x_side in (-1.0, 1.0):
        for y_s in (-1.0, 1.0):
            d_xs = np.linspace(4.45, 11.40, 11)
            d_pts, d_nrms = [], []
            for xa in d_xs:
                x = float(x_side * xa)
                yi, zi = shell_profile_yz(x, y_s * 0.30, inner=True)
                d_pts.append(Vector((x, yi - y_s * 0.14, zi - 0.18)))
                d_nrms.append(Vector((0.0, -y_s * 0.35, -0.94)).normalized())
            add_sweep_strip(bm_ribs, d_pts, d_nrms, half_w=0.14, thick=0.13)
            # Dark slatted HVAC diffuser grilles recessed along duct underside
            for idx_v in (2, 5, 8):
                vp = d_pts[idx_v] + d_nrms[idx_v] * 0.135
                add_box(bm_gun, vp, (0.68, 0.18, 0.03))

    #    2b. ICONIC SUSPENDED WARM-AMBER CIRCULAR CEILING LED HALO INSIDE CENTRAL DOME!
    #        Positioned at Z = 5.55 m (directly visible right through all 6 central clerestory windows,
    #        recreating the signature glowing warm circular halo seen in `b2_habitat-clean.png`!!)
    halo_z = 5.55
    halo_r = 2.05
    n_h = 32
    h_pts = [Vector((halo_r * math.cos(math.tau * k / n_h), halo_r * math.sin(math.tau * k / n_h), halo_z)) for k in range(n_h)]
    h_nrms = [Vector((0.0, 0.0, -1.0)) for _ in range(n_h)]
    add_sweep_strip(bm_gun, [p + Z_AXIS * 0.08 for p in h_pts], h_nrms, half_w=0.11, thick=0.09, close_loop=True)
    add_sweep_strip(bm_led_warm, h_pts, h_nrms, half_w=0.075, thick=0.055, close_loop=True)
    # 4 slender satin-steel suspension rods anchoring halo cleanly into central dome apex
    for k in range(4):
        ang = math.pi * 0.25 + k * math.pi * 0.5
        hx, hy = halo_r * math.cos(ang), halo_r * math.sin(ang)
        z_ceil = envelope_crown_z(hx) - WALL_THICK - 0.15
        add_tube_segment(bm_steel, (hx, hy, halo_z + 0.08), (hx, hy, z_ceil), radius=0.018, segs=6)

    #    2c. Twin smaller glowing circular ceiling rings in West Lounge & East Quarters domes (Z = 5.10 m)!
    for wing_cx in (-8.35, 8.35):
        wr = 1.45
        wz = 5.05
        w_pts = [Vector((wing_cx + wr * math.cos(math.tau * k / 24), wr * math.sin(math.tau * k / 24), wz)) for k in range(24)]
        w_nrms = [Vector((0.0, 0.0, -1.0)) for _ in range(24)]
        add_sweep_strip(bm_gun, [p + Z_AXIS * 0.07 for p in w_pts], w_nrms, half_w=0.09, thick=0.07, close_loop=True)
        add_sweep_strip(bm_led_warm, w_pts, w_nrms, half_w=0.06, thick=0.045, close_loop=True)
        for k in range(4):
            ang = k * math.pi * 0.5
            hx, hy = wing_cx + wr * math.cos(ang), wr * math.sin(ang)
            add_tube_segment(bm_steel, (hx, hy, wz + 0.07), (hx, hy, wz + 1.25), radius=0.016, segs=6)

    # 3. HERO BESPOKE CAD LUNAR HYDROPONICS & ALGAE BIOREACTOR GROW WALL (North Central Hub!)
    #    Centered at X in [-2.80, +2.80], Y in [4.25, 5.15], Z in [0.76, 3.65]!
    hy_c = 4.68
    hw_len = HYDRO_X1 - HYDRO_X0  # 5.60 m
    # Lower dark-titanium nutrient reservoir & water-recycling plinth (Z = 0.76..1.34)
    add_box(bm_gun, (0.0, hy_c, FLOOR_Z + 0.29), (hw_len, 0.74, 0.58))
    add_box(bm_counter, (0.0, hy_c - 0.02, FLOOR_Z + 0.595), (hw_len + 0.06, 0.78, 0.045))
    # Louvered maintenance service panels across lower front plinth + bio-telemetry control screen!
    for px in (-1.95, 0.0, 1.95):
        add_box(bm_panel, (px, hy_c - 0.38, FLOOR_Z + 0.28), (1.10, 0.04, 0.42))
    add_box(bm_screen, (-0.95, hy_c - 0.385, FLOOR_Z + 0.34), (0.62, 0.03, 0.30))
    add_box(bm_screen, ( 0.95, hy_c - 0.385, FLOOR_Z + 0.34), (0.62, 0.03, 0.30))

    # Brushed titanium vertical rack frame & rear white reflective backing wall
    add_box(bm_counter, (0.0, hy_c + 0.32, FLOOR_Z + 1.68), (hw_len - 0.16, 0.08, 2.25))
    for ux in (-2.72, -1.36, 0.0, 1.36, 2.72):
        add_box(bm_ribs, (ux, hy_c, FLOOR_Z + 1.72), (0.10, 0.68, 2.34))
    # Top canopy hood over grow wall
    add_box(bm_gun, (0.0, hy_c - 0.02, FLOOR_Z + 2.86), (hw_len + 0.12, 0.78, 0.14))

    # 2 Tiered illuminated hydroponic soil troughs (`Z = 1.38 m` and `Z = 2.18 m`) with stainless misting
    # rails & drip irrigation manifolds for dense 2K-textured CC0 botanical flora!
    for tier_z in (FLOOR_Z + 0.64, FLOOR_Z + 1.44):
        for bx in (-2.04, -0.68, 0.68, 2.04):
            add_box(bm_counter, (bx, hy_c - 0.02, tier_z + 0.07), (1.22, 0.56, 0.14))
            add_box(bm_soil,    (bx, hy_c - 0.02, tier_z + 0.135), (1.14, 0.48, 0.04))
            # Overhead glowing emerald-white full-spectrum LED grow bar beneath next shelf/hood!
            add_box(bm_led_grow, (bx, hy_c - 0.06, tier_z + 0.68), (1.12, 0.07, 0.035))
            # Stainless steel misting feeder bar + drip nozzles along upper rear of each grow bay
            add_tube_segment(bm_steel, (bx - 0.54, hy_c + 0.14, tier_z + 0.63),
                             (bx + 0.54, hy_c + 0.14, tier_z + 0.63), radius=0.012, segs=6)
            for dx_n in (-0.34, 0.0, 0.34):
                add_cylinder(bm_steel, (bx + dx_n, hy_c + 0.14, tier_z + 0.60), radius=0.016, depth=0.04, segs=6)

    # Twin flanking vertical glowing Cyan-Emerald Algae Photobioreactor Columns at X = +-3.20 m!
    for xs_b in (-1.0, 1.0):
        bx = xs_b * 3.22
        add_cylinder(bm_gun,      (bx, hy_c - 0.05, FLOOR_Z + 0.18), radius=0.30, depth=0.36, segs=16)
        add_cylinder(bm_led_grow, (bx, hy_c - 0.05, FLOOR_Z + 1.50), radius=0.22, depth=2.28, segs=16)
        add_cylinder(bm_gun,      (bx, hy_c - 0.05, FLOOR_Z + 2.74), radius=0.30, depth=0.24, segs=16)
        for z_ring in (FLOOR_Z + 0.90, FLOOR_Z + 1.50, FLOOR_Z + 2.10):
            add_cylinder(bm_steel, (bx, hy_c - 0.05, z_ring), radius=0.245, depth=0.05, segs=16)

    # (Note: EVA Suit Lockers & O2 Equalization Display now live INSIDE the enclosed 2-door EVA SAS chamber!)

    # 5. WEST WING BUILT-IN CREW GALLEY COUNTER (`X = -11.30, Y in [-4.05, -1.75]`)
    gx = GALLEY_X
    add_box(bm_gun,     (gx, -2.90, FLOOR_Z + 0.44), (0.72, 2.30, 0.88))
    add_box(bm_counter, (gx + 0.02, -2.90, FLOOR_Z + 0.90), (0.78, 2.36, 0.05))
    # Brushed steel sink basin & gooseneck faucet + warm under-cabinet galley LED + upper lockers
    add_box(bm_steel, (gx + 0.04, -2.45, FLOOR_Z + 0.928), (0.44, 0.54, 0.015))
    add_tube_segment(bm_steel, (gx - 0.22, -2.45, FLOOR_Z + 0.92), (gx - 0.22, -2.45, FLOOR_Z + 1.24), 0.015, 8)
    add_tube_segment(bm_steel, (gx - 0.22, -2.45, FLOOR_Z + 1.24), (gx - 0.04, -2.45, FLOOR_Z + 1.20), 0.014, 8)
    add_box(bm_gun,      (gx - 0.14, -2.90, FLOOR_Z + 1.92), (0.44, 2.25, 0.68))
    add_box(bm_led_warm, (gx + 0.04, -2.90, FLOOR_Z + 1.56), (0.04, 2.10, 0.03))
    add_box(bm_panel,    (gx + 0.37, -3.45, FLOOR_Z + 0.44), (0.03, 0.85, 0.66))

    # 6. EAST WING PRIVATE SLEEPING ALCOVE SLATTED-OAK PRIVACY FIN & LIT HEADBOARDS!
    #    6a. Sculpted slatted-oak divider between Sleeping Bay 1 (X~6.6) and Sleeping Bay 2 (X~10.0)
    #        Stays strictly south of Y = -2.00 so the pressurized spine & aisle stay 100% open!
    add_box(bm_gun, (SLEEP_DIV_X, -3.65, FLOOR_Z + 0.08), (0.14, 3.10, 0.16))
    add_box(bm_gun, (SLEEP_DIV_X, -3.65, FLOOR_Z + 2.32), (0.14, 3.10, 0.12))
    for k in range(14):
        sy = -5.05 + k * 0.215
        add_box(bm_slats, (SLEEP_DIV_X, sy, FLOOR_Z + 1.20), (0.075, 0.095, 2.12))
    #    6b. Slatted-oak warm backlit headboard accents behind both crew beds along Y ~ -5.35 (below windows!)
    for bx in (6.55, 10.10):
        add_box(bm_slats,    (bx, -5.28, FLOOR_Z + 0.56), (2.45, 0.09, 1.12))
        add_box(bm_led_warm, (bx, -5.22, FLOOR_Z + 1.14), (2.30, 0.04, 0.035))

    # 7. EAST WING BUILT-IN ECLSS ENVIRONMENTAL LIFE-SUPPORT LOCKER BANK (`X = +10.95, Y in [+2.05, +4.45]`)
    ex = ECLSS_X
    add_box(bm_gun,      (ex, 3.25, FLOOR_Z + 1.18), (0.74, 2.40, 2.36))
    for dy_e in (-0.72, 0.0, 0.72):
        add_box(bm_panel,    (ex - 0.38, 3.25 + dy_e, FLOOR_Z + 0.72), (0.04, 0.58, 1.05))
        add_box(bm_screen,   (ex - 0.385, 3.25 + dy_e, FLOOR_Z + 1.66), (0.03, 0.54, 0.42))
    add_box(bm_led_warm, (ex - 0.38, 3.25, FLOOR_Z + 2.28), (0.04, 2.20, 0.04))

    for bm in (bm_ribs, bm_led_warm, bm_led_grow, bm_slats,
               bm_counter, bm_soil, bm_steel, bm_gun, bm_panel, bm_screen):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Single-sided walkable floor slabs (`bm_spine`, `bm_oak_fl`) keep explicit +Z upward normals (never blind-recalc!)
    bm_spine.normal_update()
    bm_oak_fl.normal_update()

    return [
        hst.link_mesh("interior_spine_deck", bm_spine, mats["deck_slate"], smooth=False, uv_scale=0.50),
        hst.link_mesh("interior_oak_floor", bm_oak_fl, mats["oak_floor"], smooth=False, uv_scale=0.55),
        hst.link_mesh("interior_arch_ribs", bm_ribs, mats["hull_titanium"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("interior_warm_leds", bm_led_warm, mats["warm_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("interior_grow_leds", bm_led_grow, mats["grow_led"], smooth=False, uv_scale=0.80),
        hst.link_mesh("interior_oak_slats", bm_slats, mats["oak_slats"], smooth=False, uv_scale=0.65),
        hst.link_mesh("interior_counters", bm_counter, mats["counter_stone"], smooth=False, uv_scale=0.60),
        hst.link_mesh("hydroponics_soil", bm_soil, mats["hydro_soil"], smooth=False, uv_scale=0.80),
        hst.link_mesh("interior_steel_fittings", bm_steel, mats["steel"], smooth=True, sharp_deg=38.0, uv_scale=1.0),
        hst.link_mesh("interior_cabinet_frames", bm_gun, mats["gunmetal"], smooth=False, uv_scale=0.65),
        hst.link_mesh("interior_service_panels", bm_panel, mats["service_panel"], smooth=False, uv_scale=0.90),
        hst.link_mesh("interior_telemetry_screens", bm_screen, mats["control_screen"], smooth=False, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Walkable Collision (`collision.json`) & `walk_spec.json` (NO "instances"!)
# ---------------------------------------------------------------------------
def export_walkable_collision_and_spec(out_dir: Path) -> Path:
    walk_tris = []
    wall_tris = []

    def add_quad_tris(dst, a, b, c, d):
        dst.append([list(a), list(b), list(c)])
        dst.append([list(a), list(c), list(d)])

    def add_walk_rect(x0, y0, x1, y1, z):
        add_quad_tris(walk_tris, (x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))

    def add_wall_seg(ax, ay, bx, by, z0, z1):
        add_quad_tris(wall_tris, (ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1))
        add_quad_tris(wall_tris, (bx, by, z0), (ax, ay, z0), (ax, ay, z1), (bx, by, z1))

    def add_wall_box(x0, y0, x1, y1, z0, z1):
        add_wall_seg(x0, y0, x1, y0, z0, z1)
        add_wall_seg(x1, y0, x1, y1, z0, z1)
        add_wall_seg(x1, y1, x0, y1, z0, z1)
        add_wall_seg(x0, y1, x0, y0, z0, z1)

    # 1. WALKABLE FLOOR TRIANGLES (`Z = FLOOR_Z = 0.760 m` throughout interior + collars + EVA ramp to Z=0!)
    #    1a. Continuous pressurized collar-to-collar central spine (`X in [-14.26, +14.26], Y in [-1.15, +1.15]`)
    add_walk_rect(-COLLAR_FACE_X - 0.02, -COLLAR_WALK_HALF_W, COLLAR_FACE_X + 0.02, COLLAR_WALK_HALF_W, FLOOR_Z)
    #    1b. Interior rooms inside curved inner envelope (strip quads following `envelope_half_y(x) - WALL_THICK`)
    xs_w = np.linspace(-SHELL_END_X + WALL_THICK, SHELL_END_X - WALL_THICK, 29)
    for i in range(len(xs_w) - 1):
        x0, x1 = float(xs_w[i]), float(xs_w[i + 1])
        w0 = envelope_half_y(x0) - WALL_THICK - 0.04
        w1 = envelope_half_y(x1) - WALL_THICK - 0.04
        # Front half (-Y) & rear half (+Y)
        add_quad_tris(walk_tris, (x0, -w0, FLOOR_Z), (x1, -w1, FLOOR_Z), (x1, 0.0, FLOOR_Z), (x0, 0.0, FLOOR_Z))
        add_quad_tris(walk_tris, (x0, 0.0, FLOOR_Z), (x1, 0.0, FLOOR_Z), (x1, w1, FLOOR_Z), (x0, w0, FLOOR_Z))
    #    1c. Front -Y Airlock Threshold Porch (`X in [-1.30, +1.30], Y in [-5.40, -4.40], Z = 0.760`)
    add_walk_rect(-1.30, AIRLOCK_PORCH_Y, 1.30, AIRLOCK_Y + 0.30, FLOOR_Z)
    #    1d. Smooth continuous sloped EVA entry ramp (`Y = -7.245, Z = 0.000` -> `Y = -5.40, Z = 0.760`)
    add_quad_tris(
        walk_tris,
        (-1.55, AIRLOCK_RAMP_Y, TARGET_Z_MIN),
        ( 1.55, AIRLOCK_RAMP_Y, TARGET_Z_MIN),
        ( 1.30, AIRLOCK_PORCH_Y, FLOOR_Z),
        (-1.30, AIRLOCK_PORCH_Y, FLOOR_Z),
    )

    # 2. WALL BARRIER TRIANGLES (leaves ALL 3 interactive door portals 100% unobstructed!)
    z_w0, z_w1 = TARGET_Z_MIN, 3.60

    #    2a. Outer curved perimeter walls along front (-Y, split around airlock X in [-0.90, +0.90]) & rear (+Y)
    pts_front_l, pts_front_r, pts_rear = [], [], []
    for x in xs_w:
        x = float(x)
        w = envelope_half_y(x) - WALL_THICK
        pts_rear.append((x, w))
        if x <= -0.90 + 1e-3:
            yf = AIRLOCK_Y + 0.14 if x >= -1.15 else -w
            pts_front_l.append((x, yf))
        if x >= 0.90 - 1e-3:
            yf = AIRLOCK_Y + 0.14 if x <= 1.15 else -w
            pts_front_r.append((x, yf))
    # Snap exact airlock jambs at X = +-0.90, Y = AIRLOCK_Y + 0.14
    pts_front_l.append((-0.90, AIRLOCK_Y + 0.14))
    pts_front_r.insert(0, (0.90, AIRLOCK_Y + 0.14))

    for poly in (pts_front_l, pts_front_r, pts_rear):
        for (ax, ay), (bx, by) in zip(poly, poly[1:]):
            if math.hypot(bx - ax, by - ay) > 0.03:
                add_wall_seg(ax, ay, bx, by, z_w0, z_w1)

    #    2b. West & East end bulkhead walls (split cleanly around collar doorway Y in [-1.10, +1.10])
    for side in (-1.0, 1.0):
        xb = side * (SHELL_END_X - WALL_THICK * 0.50)
        w_end = envelope_half_y(SHELL_END_X) - WALL_THICK
        add_wall_seg(xb, -w_end, xb, -COLLAR_DOOR_W * 0.5, z_w0, z_w1)
        add_wall_seg(xb,  COLLAR_DOOR_W * 0.5, xb, w_end, z_w0, z_w1)
        # Collar sleeve side containment walls (`Y = +-1.15` from bulkhead out to collar face `X = +-14.257`)
        xc0 = side * (SHELL_END_X - WALL_THICK * 0.50)
        xc1 = side * COLLAR_FACE_X
        for y_s in (-1.0, 1.0):
            add_wall_seg(xc0, y_s * COLLAR_WALK_HALF_W, xc1, y_s * COLLAR_WALK_HALF_W, z_w0, z_w1)

    #    2c. Enclosed 2-Door Pressurized EVA SAS Chamber Bulkheads (airtight West/East/North walls leaving
    #        `airlock_outer` at Y=-4.71 and `airlock_inner` at Y=-2.45 completely unobstructed!)
    add_wall_seg(-SAS_HALF_W, AIRLOCK_Y + 0.14, -SAS_HALF_W, AIRLOCK_INNER_Y, FLOOR_Z, SAS_CEIL_Z + 0.22)
    add_wall_seg( SAS_HALF_W, AIRLOCK_Y + 0.14,  SAS_HALF_W, AIRLOCK_INNER_Y, FLOOR_Z, SAS_CEIL_Z + 0.22)
    add_wall_seg(-SAS_HALF_W, AIRLOCK_INNER_Y, -AIRLOCK_DOOR_W * 0.5, AIRLOCK_INNER_Y, FLOOR_Z, SAS_CEIL_Z + 0.22)
    add_wall_seg( AIRLOCK_DOOR_W * 0.5, AIRLOCK_INNER_Y,  SAS_HALF_W, AIRLOCK_INNER_Y, FLOOR_Z, SAS_CEIL_Z + 0.22)
    # Recessed SAS interior side fittings (EVA lockers on West, O2 manifold on East -> leaves X in [-1.18, +1.18] clear!)
    add_wall_box(-SAS_HALF_W + 0.05, -4.35, -1.24, -2.75, FLOOR_Z, FLOOR_Z + 2.30)
    add_wall_box( 1.24, -4.35,  SAS_HALF_W - 0.05, -2.75, FLOOR_Z, FLOOR_Z + 2.30)

    #    2d. Interior permanent CAD built-in barriers (hydroponics grow wall, galley, ECLSS, sleep divider)
    add_wall_box(-3.55, 4.25, 3.55, 5.20, FLOOR_Z, FLOOR_Z + 2.80)          # North Hydroponics & Algae Wall
    add_wall_box(GALLEY_X - 0.40, -4.10, GALLEY_X + 0.42, -1.70, FLOOR_Z, FLOOR_Z + 2.20)  # West Galley Counter
    add_wall_box(ECLSS_X - 0.42,  2.00, ECLSS_X + 0.42,  4.50, FLOOR_Z, FLOOR_Z + 2.35)    # East ECLSS Lockers
    add_wall_box(SLEEP_DIV_X - 0.08, -5.20, SLEEP_DIV_X + 0.08, -2.05, FLOOR_Z, FLOOR_Z + 2.35)  # Sleeping Privacy Fin

    #    2e. Ramp curb side walls (keeps walker smoothly on ramp without stepping off sides)
    add_wall_seg(-1.55, AIRLOCK_RAMP_Y, -1.30, AIRLOCK_PORCH_Y, TARGET_Z_MIN, FLOOR_Z + 0.60)
    add_wall_seg( 1.55, AIRLOCK_RAMP_Y,  1.30, AIRLOCK_PORCH_Y, TARGET_Z_MIN, FLOOR_Z + 0.60)

    col_path = out_dir / "collision.json"
    col_doc = {
        "schema": 1,
        "id": "lunar_habitat",
        "walk_triangles": [[[round(v, 4) for v in p] for p in tri] for tri in walk_tris],
        "wall_triangles": [[[round(v, 4) for v in p] for p in tri] for tri in wall_tris],
    }
    col_path.write_text(json.dumps(col_doc) + "\n", encoding="utf8")
    print(f"COLLISION: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # 3. WALK SPEC (`walk_spec.json`) — STRICTLY OMIT "instances" so check_batch_walk probes across all 4 habitats!
    def densify(pts, max_seg=2.2):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            d = math.dist(a, b)
            n = max(1, int(math.ceil(d / max_seg)))
            for k in range(1, n + 1):
                t = k / n
                out.append([round(a[i] + (b[i] - a[i]) * t, 4) for i in range(3)])
        return out

    fz = FLOOR_Z
    # Route 1: Exterior -Y apron -> EVA ramp -> `airlock_outer` -> Enclosed EVA SAS -> `airlock_inner` ->
    #          Central Hub -> Hydroponics promenade -> West Collar!
    route_airlock_to_west = densify([
        [  0.00, -7.05, 0.085],    # Bottom of EVA ramp
        [  0.00, -6.25, 0.433],    # Mid EVA ramp
        [  0.00, -5.30, fz],       # Flat illuminated airlock porch
        [  0.00, -3.55, fz],       # Center of enclosed 2-door EVA SAS chamber (grated dust-trap floor!)
        [  0.00, -1.40, fz],       # Inside central hub past glazed `airlock_inner`
        [  0.00,  0.00, fz],       # Central hub beneath glowing circular halo
        [  0.00,  2.80, fz],       # North hydroponics grow wall promenade
        [  0.00,  0.00, fz],       # Back to pressurized central spine
        [ -6.50,  0.00, fz],       # West lounge / dining pressurized spine
        [-11.40,  0.00, fz],       # West bulkhead door approach
        [-14.05,  0.00, fz],       # Through collar_west_door right out to West lunar_tube seam!
    ])
    # Route 2: Full end-to-end pressurized street traversal (`-X collar -> Hub -> +X collar`) + East Quarters loop!
    route_west_to_east_spine = densify([
        [-14.05,  0.00, fz],       # West docking collar entrance
        [ -8.00,  0.00, fz],       # West wing spine
        [  0.00,  0.00, fz],       # Central hub
        [  6.00,  0.00, fz],       # East wing spine
        [  6.00, -1.60, fz],       # Glance into crew sleeping bay 1
        [  6.00,  0.00, fz],       # Return to pressurized spine
        [ 11.40,  0.00, fz],       # East bulkhead door approach
        [ 14.05,  0.00, fz],       # Through collar_east_door right out to East lunar_tube seam!
    ])

    walk_spec = {
        "id": "lunar_habitat",
        "routes": [
            {"name": "airlock_sas_hub_hydro_west_collar", "prepend_access": False, "points": route_airlock_to_west},
            {"name": "west_collar_to_east_collar_spine",  "prepend_access": False, "points": route_west_to_east_spine},
        ],
        "door_checks": [
            {"name": "airlock_outer",    "from": [  0.00, -5.32, fz], "to": [  0.00, -3.85, fz]},
            {"name": "airlock_inner",    "from": [  0.00, -3.45, fz], "to": [  0.00, -1.40, fz]},
            {"name": "collar_west_door", "from": [-11.55,  0.00, fz], "to": [-13.65,  0.00, fz]},
            {"name": "collar_east_door", "from": [ 11.55,  0.00, fz], "to": [ 13.65,  0.00, fz]},
        ],
        "barriers": [
            {"name": "sas_west_bulkhead",    "from": [ -0.60, -3.55, fz], "to": [ -2.80, -3.55, fz]},
            {"name": "sas_east_bulkhead",    "from": [  0.60, -3.55, fz], "to": [  2.80, -3.55, fz]},
            {"name": "west_front_hull",      "from": [ -8.00, -4.60, fz], "to": [ -8.00, -7.20, fz]},
            {"name": "east_rear_hull",       "from": [  8.00,  4.60, fz], "to": [  8.00,  7.20, fz]},
            {"name": "hydroponics_wall",     "from": [  0.00,  3.20, fz], "to": [  0.00,  5.60, fz]},
            {"name": "west_galley_counter",  "from": [-10.00, -2.90, fz], "to": [-12.00, -2.90, fz]},
            {"name": "east_eclss_lockers",   "from": [  9.60,  3.25, fz], "to": [ 11.80,  3.25, fz]},
            {"name": "sleep_privacy_fin",    "from": [  7.20, -3.40, fz], "to": [  9.60, -3.40, fz]},
            {"name": "west_collar_bulkhead", "from": [-11.40,  2.40, fz], "to": [-13.60,  2.40, fz]},
            {"name": "east_collar_bulkhead", "from": [ 11.40, -2.40, fz], "to": [ 13.60, -2.40, fz]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 7: Zero-Overlap UV1 Packing & 128-spp Cycles OPTIX GI Lightmap Bake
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
    raise ValueError("UV1 charts still overlap on the 1024x1024 lighting grid")


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=128):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-habitat-bake"):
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

        # Ground apron for AO / bounce realism
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=120.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.18, 0.19, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.94
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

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

        print("BAKE 1/3: Cycles Short-Range Architectural AO (0.90 m crevice radius for enclosed pressurized habitat & SAS)...", flush=True)
        # Wire temporary 0.90 m ShaderNodeAmbientOcclusion -> Material Output so enclosed pressurized rooms
        # & the 2.4 m EVA SAS bake crisp architectural corner/crevice AO without darkening mid-room walls!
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
                ao_n.inputs["Distance"].default_value = 0.90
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

        # Temporarily convert metallic shaders to Lambertian (Metallic=0) during Sky & Lamp irradiance bakes
        # so Cycles DIFFUSE bake captures 100% incoming GI irradiance on titanium-steel armor panels!
        saved_metal = []
        for m in bpy.data.materials:
            if m.node_tree:
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf and bsdf.inputs["Metallic"].default_value > 0.0:
                    saved_metal.append((bsdf, bsdf.inputs["Metallic"].default_value))
                    bsdf.inputs["Metallic"].default_value = 0.0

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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print("BAKE 3/3: Cycles Luminous Moon 1 Interior, Hydroponics & 2-Door SAS GI (B >= 0.80)...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 0.72

        bake_lights = []
        for lname, loc, energy, radius, col in [
            # Central Hub & Hydroponics Promenade (high luminous warm bounce so DX12 LampGI B >= 0.82!)
            ("_BL_Hub_Halo",     (  0.00,  0.00, 4.90), 2100, 1.85, (1.0, 0.76, 0.42)),
            ("_BL_Hub_Low",      (  0.00,  0.40, 2.75),  950, 1.25, (1.0, 0.78, 0.46)),
            ("_BL_Hydro_Wall",   (  0.00,  3.25, 2.95), 1150, 1.25, (0.88, 0.98, 0.90)),
            # Enclosed 2-Door EVA SAS Chamber (bright clean cyan-warm decontamination lighting!)
            ("_BL_SAS_Center",   (  0.00, -3.55, 2.95),  880, 0.75, (0.86, 0.95, 1.00)),
            ("_BL_SAS_Low",      (  0.00, -3.55, 1.85),  440, 0.65, (1.00, 0.84, 0.62)),
            # West Wing Lounge, Dining & Galley
            ("_BL_West_Center",  ( -8.35,  0.00, 4.40), 1950, 1.65, (1.0, 0.74, 0.40)),
            ("_BL_West_Dining",  ( -8.00, -3.30, 3.10), 1250, 1.25, (1.0, 0.74, 0.40)),
            ("_BL_West_Lounge",  ( -8.00,  3.30, 3.10), 1250, 1.25, (1.0, 0.74, 0.40)),
            ("_BL_West_Mid",     ( -4.60,  0.00, 3.40),  850, 1.20, (1.0, 0.76, 0.42)),
            ("_BL_West_Collar",  (-12.90,  0.00, 2.70),  580, 0.80, (1.0, 0.70, 0.34)),
            # East Wing Sleeping Alcoves, Workstation & ECLSS
            ("_BL_East_Center",  (  8.35,  0.00, 4.40), 1950, 1.65, (1.0, 0.74, 0.40)),
            ("_BL_East_Sleep1",  (  6.55, -3.30, 3.05), 1150, 1.15, (1.0, 0.72, 0.38)),
            ("_BL_East_Sleep2",  ( 10.10, -3.30, 3.05), 1150, 1.15, (1.0, 0.72, 0.38)),
            ("_BL_East_Work",    (  8.00,  3.30, 3.10), 1200, 1.20, (1.0, 0.76, 0.44)),
            ("_BL_East_Mid",     (  4.60,  0.00, 3.40),  850, 1.20, (1.0, 0.76, 0.42)),
            ("_BL_East_Collar",  ( 12.90,  0.00, 2.70),  580, 0.80, (1.0, 0.70, 0.34)),
        ]:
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
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 1.85, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.08)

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
    p.add_argument("--tripo", type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--bake", action="store_true")
    p.add_argument("--bake-samples", type=int, default=128)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    tripo_sha = sha256_stream(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_lunar_materials(a.scans)

    shell, viewport_specs = build_monolithic_armor_shell(mats)
    vp_objs = build_viewports_and_glazing(viewport_specs, mats)
    ext_objs = build_regolith_shield_and_armor_ribs(mats)
    collar_objs, door_records = build_docking_collars_and_airlock(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    int_objs = build_pressurized_interior(mats)

    all_objs = [shell, *vp_objs, *ext_objs, *collar_objs, *int_objs]

    total_tris = 0
    for o in all_objs:
        co = np.empty((len(o.data.vertices), 3), dtype="f4")
        o.data.vertices.foreach_get("co", co.ravel())
        if len(co):
            # Enforce exact shipped bounds clamping on outer Z>=0 / Z<=8.600 / X[-15.297, +15.297] / Y[-7.245, +7.249]
            co[:, 0] = np.clip(co[:, 0], -TARGET_HALF_X, TARGET_HALF_X)
            co[:, 1] = np.clip(co[:, 1], TARGET_Y_MIN, TARGET_Y_MAX)
            co[:, 2] = np.clip(co[:, 2], TARGET_Z_MIN, TARGET_Z_MAX)
            o.data.vertices.foreach_set("co", co.ravel())
            o.data.update()
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "lunar_habitat"
        print(f"  PART {o.name:30s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    print(
        f"LUNAR-HABITAT ARCH: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"size=[{dx:.3f}, {dy:.3f}, {dz:.3f}]",
        flush=True,
    )
    if total_tris > 56000:
        raise ValueError(f"Architecture exceeds <= 56,000 LOD0 triangle budget ({total_tris})")
    if abs(lo[0] + TARGET_HALF_X) > 0.02 or abs(hi[0] - TARGET_HALF_X) > 0.02:
        raise ValueError(f"X bounds mismatch: [{lo[0]:.4f}, {hi[0]:.4f}] vs +-{TARGET_HALF_X}")
    if abs(lo[1] - TARGET_Y_MIN) > 0.02 or abs(hi[1] - TARGET_Y_MAX) > 0.02:
        raise ValueError(f"Y bounds mismatch: [{lo[1]:.4f}, {hi[1]:.4f}] vs [{TARGET_Y_MIN}, {TARGET_Y_MAX}]")
    if abs(lo[2]) > 0.005 or abs(hi[2] - TARGET_Z_MAX) > 0.02:
        raise ValueError(f"Z bounds mismatch: [{lo[2]:.4f}, {hi[2]:.4f}] vs [0.0, {TARGET_Z_MAX}]")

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
        "id": "lunar_habitat",
        "kind": "habitat",
        "floors": 1,
        "backend": "AAA Direction B vaulted titanium-steel pressure hull + sintered-regolith radiation domes + bolted ribs, collars, hydroponics & 1:1 crew quarters",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[AIRLOCK_X, AIRLOCK_PORCH_Y, FLOOR_Z]],
            "approach_clear": True,
            "parts": {"door": len(door_records), "threshold": len(door_records), "handle": len(door_records) * 2},
            "assemblies": {"primary_entry": ["door", "threshold", "handle"]},
        },
        "collars": {
            "west": {"x": -COLLAR_FACE_X, "y": COLLAR_Y, "z_center": COLLAR_Z_CENTER, "floor_z": FLOOR_Z, "walk_width_m": COLLAR_WALK_HALF_W * 2.0},
            "east": {"x":  COLLAR_FACE_X, "y": COLLAR_Y, "z_center": COLLAR_Z_CENTER, "floor_z": FLOOR_Z, "walk_width_m": COLLAR_WALK_HALF_W * 2.0},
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
        "bake_samples": a.bake_samples if a.bake else None,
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
