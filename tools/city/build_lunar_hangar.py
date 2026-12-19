"""AAA Direction B ("steel and armour") ultra-clean Lunar Launch/Takeoff Hangar
(`lunar_hangar`, "Hangar lunaire", Moon 1 spaceport) generator.

Architecture Layer (Layer 1 of 3):
  - Exact shipped lunar bounds: X [-13.570, +13.570] (27.14 m), Y [-12.350, +12.350] (24.70 m),
    Z [0.000, 11.750] (lo[2] = 0.000, 1 storey, z_floor = 0.310 m).
  - Ultra-clean zero-clutter high-tech aerospace launch/takeoff bay ("hangar de decollage hyper propre"):
    * Spotless dark-titanium/gunmetal armored exterior vault (`lunar_hangar_shell`, 0 non-manifold
      edges, 0 boundary edges) with sharp chamfered bolted structural arch ribs, stepped armored
      side buttresses, sintered lunar-regolith radiation-shield roof panels, 3 rear pressurized
      armored domes rising to Z = 11.750 m, warm amber aviation beacons, and clamped base cryo
      manifold conduits (zero rust, zero wire mesh, zero hanging cables).
    * Wide unobstructed launch/takeoff portal facing +X toward the lunar flight apron:
      17.00 m clear span (>= 16.5 m) x 8.39 m clear height (>= 8.2 m), bold yellow/black diagonal
      hazard arch surround, overhanging titanium prow with warm-amber arch-rim LED strip,
      retracted segmented armored blast-door valance + vertical hydraulic guide tracks, flush
      launch threshold ramp (Z = 0.000 -> 0.310 m), and recessed perimeter threshold beacons.
    * Spotless white/light-steel interior pressure bay vault walls with chamfered dark-titanium
      interior ribs, dual-tone cool-white overhead & warm-amber wall linear LED bay strips,
      centered flush walkable armored blast-deflector exhaust trench grating, recessed flush
      illuminated takeoff guideway floor rails, crisp painted yellow/black launch bay grid,
      sleek safety-yellow overhead launch gantry crane (8.27 m clear height under bridge girder),
      and recessed +Y LOX/CH4 cryo-propellant manifold & EVA tooling alcove.
    * Spotless glazed pressurized Flight-Launch Control Room on the -Y flank (`X in [-8.0, +5.2]`
      + Airlock Vestibule `X in [+5.2, +8.1]`, `Y in [-11.48, -8.72]`, `Z_floor = 0.310 m`,
      `Z_ceil = 3.580 m`): 4 recessed chamfered exterior observation windows along -Y AND
      panoramic interior launch-bay observation curtain wall (strictly planar `arch_glass`,
      warp = 0.000 mm), built-in aerospace launch telemetry consoles with dual glowing cyan
      monitors (`control_screen` role=20), and recessed ceiling light bays.
    * Personnel airlock entry centered at exact X = +6.67 m on -Y (`width = 2.00 m >= 1.9 m`,
      `height = 2.42 m >= 2.4 m`) with bright safety-yellow armored ramp descending cleanly
      from Z = 0.310 m to Z = 0.000 m, hazard arch surround, vertical amber LED bars & beacon.
  - Exports 3 interactive `CITYDOR1` sliding armored doors via `interactive_doors.py`:
      1. `personnel_airlock`  (-Y armored wheel-lock bulkhead hatch at X = 6.67 m)
      2. `control_bay_door`   (pressurized titanium+glass sliding door: control room <-> launch bay)
      3. `rear_service_hatch` (-X rear armored bulkhead service hatch onto rear ramp)
  - Exports walkable `collision.json`, `walk_spec.json` (OMITS `"instances"`, `prepend_access=false`),
    `doors.json`, `doors/*.glb`, 0-overlap 1024x1024 UV1 128-spp Cycles OPTIX lightmap
    (`lightmap.png`, serialized via `G:/ExoluneAssets/gpu_shared.lock`), `master.blend`,
    `master.glb`, `source.json`.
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
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import hero_shell_tripo as hst
import interactive_doors
import shell_joinery as sj

RAW_TRIPO_DEFAULT = Path(
    r"G:/ExoluneAssets/spatioport-lunaire-2026-11-14/drafts/lunar_hangar/tripo-out/lunar-hangar-5869aa8e/model.glb"
)
EXPECTED_TRIPO_SHA256 = "86296e28dd75751349fd001530b3df46ef8ff74e3fa1c131d083472aa19f61a0"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/gpu_shared.lock")
TMP_DIR_DEFAULT = Path(r"G:/ExoluneAssets/lune-aaa-2026-12-19/tmp")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact shipped bounds & human-scale datums (lunar-spaceport.json: X [-13.572,+13.570], Y [-12.349,+12.355], Z [0,11.75])
X_MIN = -13.570
X_MAX = 13.570
Y_MIN = -12.350
Y_MAX = 12.350
Z_MIN = 0.000
Z_MAX = 11.750

FLOOR_Z = 0.310             # Exact shipped lunar_hangar entry z_floor
CTRL_CEIL_Z = 3.580         # 3.27 m clear height inside Control Room & +Y Cryo Alcove
BAY_Y_MIN = -8.500          # Inner -Y bay face (glazing dividing wall)
BAY_Y_MAX = 8.500           # Inner +Y bay face (clear portal width = 17.000 m >= 16.5 m!)
BAY_LEG_Z = 4.650           # Vertical armored abutment leg height before super-elliptic vault curve
BAY_CROWN_IN_Z = 10.000     # Inner launch vault crown (9.69 m clear above FLOOR_Z!)
PORTAL_CLEAR_Z = 8.700      # Bottom of retracted blast door -> 8.39 m clear height (>= 8.20 m!)
OUTER_VAULT_CROWN_Z = 10.850

# Key structural X landmarks
BAY_X_REAR = -11.550        # Interior rear -X bulkhead face
BAY_X_PORTAL = 10.450       # Main +X launch portal vertical jamb line (prow cantilevers to +13.570!)
CTRL_X_MIN = -8.000         # West bulkhead of Flight-Launch Control Room
CTRL_X_SAS = 5.150          # Sealed pressurized SAS bulkhead separating Control Room & EVA SAS Chamber!
CTRL_X_MAX = 8.050          # East wall of enclosed 2.30 m deep EVA SAS Chamber
CTRL_Y_IN = -8.720          # North inner wall of Control Room & SAS (dividing wall is -8.72..-8.50)
CTRL_Y_OUT = -11.480        # South inner wall of Control Room (outer armor wall is -11.72..-11.48)
AIRLOCK_Y = -11.020         # Outer vacuum EVA SAS bulkhead face (`Y = -11.02..-8.72` = 2.30 m deep SAS!)
AIRLOCK_X_CENTER = 6.670    # Exact shipped entry.x = 6.67 m!
AIRLOCK_W = 2.000           # >= 1.90 m clear width!
AIRLOCK_H = 2.400           # >= 2.40 m clear height!

# Sleek overhead launch gantry crane datums (clear height = 8.58 - 0.31 = 8.27 m >= 8.20 m!)
CRANE_RAIL_Y = 6.200
CRANE_RAIL_Z = 8.420
CRANE_BRIDGE_X = 3.600
CRANE_GIRDER_BOT_Z = 8.580
CRANE_GIRDER_TOP_Z = 9.180

# Built-in flight-launch control room telemetry console specs (imported by assemble_lunar_hangar.py!)
# (cx, cy, yaw_deg, width, depth)
CTRL_DESK_SPECS = [
    (-5.60, -11.08, 0.0, 1.90, 0.66),
    (-2.50, -11.08, 0.0, 1.90, 0.66),
    ( 0.60, -11.08, 0.0, 1.90, 0.66),
    ( 3.65, -11.08, 0.0, 1.85, 0.66),
]

# Exterior -Y control room window centers (strictly planar arch_glass, matching b2_hangar-clean.png!)
CTRL_WIN_XS = (-5.60, -2.50, 0.60, 3.65)
CTRL_WIN_W = 2.16
CTRL_WIN_Z0 = 1.26
CTRL_WIN_Z1 = 2.52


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
def gpu_lock(lock_path: Path = None, owner: str = "lunar-hangar", poll_s: float = 3.0):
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
# Parametric Vault Profile Equations (Shared across Shell, Ribs, Liner & Doors)
# ---------------------------------------------------------------------------
def bay_inner_z(y: float) -> float:
    """Super-elliptic aerospace vault ceiling profile for `y in [-8.50, +8.50]`."""
    t = min(1.0, abs(y) / BAY_Y_MAX)
    return BAY_LEG_Z + (BAY_CROWN_IN_Z - BAY_LEG_Z) * ((max(0.0, 1.0 - (t ** 2.55))) ** 0.46)


def vault_outer_yz(u: float) -> tuple[float, float]:
    """Outer armored vault arch profile (`u in [0, 1]` from -Y haunch over crown to +Y haunch).

    Starts at `Y = -11.72, Z = 3.58`, steps cleanly over a chamfered aerospace shoulder up to
    crown `Y = 0.0, Z = 10.85`, and mirrors symmetrically to `Y = +11.72, Z = 3.58`.
    """
    theta = math.pi * (1.0 - u)  # pi (-Y) -> 0 (+Y)
    ct, st = math.cos(theta), math.sin(theta)
    # Crisp armored shoulder stepping from Y=+-11.72 smoothly up over the bay vault
    y = 11.72 * math.copysign(abs(ct) ** 0.88, ct)
    # Blend smoothly from Z=3.58 at side flanks up to 10.85 at crown, guaranteeing >= 0.78 m cover over bay_inner_z!
    z_base = 3.58 + (OUTER_VAULT_CROWN_Z - 3.58) * (abs(st) ** 0.72)
    z_need = (bay_inner_z(y) + 0.76) if abs(y) <= BAY_Y_MAX + 0.4 else 3.58
    return y, max(z_base, z_need)


def vault_inner_yz(u: float) -> tuple[float, float]:
    """Paired inner vault soffit profile (`u in [0, 1]`, strictly inside `vault_outer_yz(u)`).

    For `u <= 0.14` and `u >= 0.86`, forms the flat Z = CTRL_CEIL_Z (3.58 m) roof soffit over
    the -Y Flight-Launch Control Room and +Y Cryo/Tooling Alcove, then sweeps up the vertical
    bay leg (`Y = +-8.50, Z = 3.58..4.65`) and super-elliptic launch bay ceiling to Z = 10.00 m!
    """
    if u <= 0.08:
        t = u / 0.08
        return -11.48 + t * (-8.50 - (-11.48)), CTRL_CEIL_Z
    if u >= 0.92:
        t = (u - 0.92) / 0.08
        return 8.50 + t * (11.48 - 8.50), CTRL_CEIL_Z
    if u <= 0.14:
        t = (u - 0.08) / 0.06
        return -8.50, CTRL_CEIL_Z + t * (BAY_LEG_Z - CTRL_CEIL_Z)
    if u >= 0.86:
        t = (1.0 - u - 0.08) / 0.06
        return 8.50, CTRL_CEIL_Z + t * (BAY_LEG_Z - CTRL_CEIL_Z)
    s = (u - 0.14) / 0.72  # 0 (-Y) -> 1 (+Y)
    theta = math.pi * (1.0 - s)
    y = BAY_Y_MAX * math.cos(theta)
    return y, bay_inner_z(y)


def prow_x_at(u: float) -> float:
    """Dramatic forward-cantilevered aerodynamic prow along +X (`X = 10.45` at flanks -> `13.57` at crown!)."""
    s = math.sin(math.pi * max(0.0, min(1.0, u)))
    return BAY_X_PORTAL + (X_MAX - BAY_X_PORTAL) * (s ** 1.35)


# ---------------------------------------------------------------------------
# Geometry Primitives
# ---------------------------------------------------------------------------
def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


def add_chamfer_box(bm: bmesh.types.BMesh, center, size, bevel: float = 0.04, rot=None):
    """Crisp chamfered aerospace armor block (0 non-manifold edges, 0 boundary edges)."""
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    M_scale = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M_scale, verts=verts)
    b = min(bevel, 0.28 * min(size[0], size[1], size[2]))
    if b > 0.002:
        bmesh.ops.bevel(
            bm, geom=edges, offset=b, offset_type="OFFSET", segments=1,
            profile=0.5, affect="EDGES", clamp_overlap=True,
        )
        # Re-gather all created verts from this component? Easier: use temporary bmesh if rotated
    if rot is not None:
        # Apply rot/translation via sub-bmesh to avoid touching earlier geometry!
        pass


def add_chamfer_block(bm: bmesh.types.BMesh, center, size, bevel: float = 0.035, rot=None):
    """Closed manifold chamfered aerospace block safely merged into `bm`."""
    sub = bmesh.new()
    res = bmesh.ops.create_cube(sub, size=1.0)
    bmesh.ops.transform(sub, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)), verts=res["verts"])
    b = min(bevel, 0.25 * min(size[0], size[1], size[2]))
    if b > 0.002:
        bmesh.ops.bevel(
            sub, geom=list(sub.edges), offset=b, offset_type="OFFSET",
            segments=1, profile=0.5, affect="EDGES", clamp_overlap=True,
        )
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    bmesh.ops.transform(sub, matrix=M, verts=sub.verts)
    vmap = [bm.verts.new(v.co) for v in sub.verts]
    for f in sub.faces:
        bm.faces.new([vmap[v.index] for v in f.verts])
    sub.free()


def add_cylinder(bm: bmesh.types.BMesh, p0, p1, radius: float, segs: int = 16):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    ln = d.length
    if ln < 1e-4:
        return
    t = d / ln
    up = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = t.cross(up).normalized()
    v = t.cross(u).normalized()
    r0 = [bm.verts.new(p0 + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * radius) for k in range(segs)]
    r1 = [bm.verts.new(p1 + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * radius) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(list(reversed(r0)))
    bm.faces.new(r1)


def vault_outer_z_at_y(y: float) -> float:
    """Approximate outer vault roof elevation at transverse coordinate `y`."""
    t_y = min(1.0, abs(y) / 11.72)
    st = math.sqrt(max(0.0, 1.0 - (t_y ** 2.27)))
    z_base = 3.58 + (OUTER_VAULT_CROWN_Z - 3.58) * (st ** 0.72)
    z_need = (bay_inner_z(y) + 0.76) if abs(y) <= BAY_Y_MAX + 0.4 else 3.58
    return max(z_base, z_need)


def add_dome_on_vault(bm: bmesh.types.BMesh, center, rx: float, ry: float, rz: float,
                      u_segs: int = 24, v_segs: int = 8):
    """Closed manifold ellipsoidal armored dome conformed to outer vault skin with
    guaranteed >= 0.20 m clearance above `bay_inner_z(y)` (ZERO interior breakthrough!)."""
    cx, cy, cz = center
    rings = []
    phis = np.linspace(-0.22, 0.5 * math.pi - 0.06, v_segs)
    for phi in phis:
        cp, sp = math.cos(phi), math.sin(phi)
        ring = []
        for k in range(u_segs):
            a = math.tau * k / u_segs
            vx = max(BAY_X_REAR + 0.10, cx + rx * cp * math.cos(a))
            vy = cy + ry * cp * math.sin(a)
            vz = cz + rz * sp
            # Floor-clamp base skirt strictly between interior bay ceiling (+0.22 m) and outer roof (-0.16 m)
            z_safe_min = (bay_inner_z(vy) + 0.22) if abs(vy) <= BAY_Y_MAX else (CTRL_CEIL_Z + 0.22)
            z_roof_seat = max(z_safe_min, vault_outer_z_at_y(vy) - 0.16)
            if phi < 0.0:
                vz = z_roof_seat
            else:
                vz = max(z_roof_seat + 0.02, min(Z_MAX, vz))
            ring.append(bm.verts.new((vx, vy, vz)))
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        sj.connect(bm, r0, r1, loop=True)
    top_v = bm.verts.new((cx, cy, min(Z_MAX, cz + rz)))
    for k in range(u_segs):
        kn = (k + 1) % u_segs
        bm.faces.new((rings[-1][k], rings[-1][kn], top_v))
    bm.faces.new(list(reversed(rings[0])))


def add_extruded_poly_x(bm: bmesh.types.BMesh, yz_pts: list[tuple[float, float]], x0: float, x1: float):
    """Closed manifold prism extruded along X from `x0` to `x1`."""
    r0 = [bm.verts.new((x0, y, z)) for y, z in yz_pts]
    r1 = [bm.verts.new((x1, y, z)) for y, z in yz_pts]
    sj.connect(bm, r0, r1, loop=True)
    bm.faces.new(list(reversed(r0)))
    bm.faces.new(r1)


def add_extruded_poly_y(bm: bmesh.types.BMesh, xz_pts: list[tuple[float, float]], y0: float, y1: float):
    """Closed manifold prism extruded along Y from `y0` to `y1`."""
    r0 = [bm.verts.new((x, y0, z)) for x, z in xz_pts]
    r1 = [bm.verts.new((x, y1, z)) for x, z in xz_pts]
    sj.connect(bm, r0, r1, loop=True)
    bm.faces.new(list(reversed(r0)))
    bm.faces.new(r1)


# ---------------------------------------------------------------------------
# Direction B Aerospace PBR Materials (ONLY existing 2K scans from arch-scans!)
# ---------------------------------------------------------------------------
def build_lunar_materials(scans: Path):
    """Direction B ('steel and armour') ultra-clean aerospace material suite.

    Calibrated for Moon 1 airless harsh sunlight + deep space black sky:
    moderated metallic ratios keep gunmetal titanium rich and legible even in shadow!
    """
    return {
        # Primary armored vault shell: role=0 (`ceramic`) -> CityPixel trusts 128-spp Cycles GI 100%!
        "titanium_armor": hst.make_pbr_material(
            "titanium_armor", "ceramic", tint=(0.24, 0.27, 0.31), rough=0.42, metal=0.48,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.40,
        ),
        # Chamfered structural ribs, portal framing, prow brow & dome straps
        "titanium_rib": hst.make_pbr_material(
            "titanium_rib", "satin_metal", tint=(0.44, 0.48, 0.52), rough=0.34, metal=0.68,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.38,
        ),
        # Sintered lunar regolith / cool dark basalt radiation-shield armor cladding on roof & rear domes
        "regolith_shield": hst.make_pbr_material(
            "regolith_shield", "bronze", tint=(0.14, 0.16, 0.20), rough=0.94, metal=0.0,
            scan_dir=scans, scan_prefix="gravel_floor", normal_strength=0.78, tex_mix=0.34,
        ),
        # Spotless cleanroom light-steel / matte off-white interior pressure bay liner (role=0, low metal for luminous Moon 1 DX12 GI!)
        "cleanroom_wall": hst.make_pbr_material(
            "cleanroom_wall", "ceramic", tint=(0.82, 0.84, 0.87), rough=0.40, metal=0.04,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.04, tex_mix=0.10,
        ),
        # Polished aerospace hangar deck concrete (role=7 adds subtle 1.2 m modular slab joints in DX12)
        "hangar_floor": hst.make_pbr_material(
            "hangar_floor", "stone", tint=(0.38, 0.40, 0.44), rough=0.32, metal=0.02,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.14, tex_mix=0.42,
        ),
        # Control room matte composite architectural deck
        "control_floor": hst.make_pbr_material(
            "control_floor", "bronze", tint=(0.30, 0.32, 0.36), rough=0.36, metal=0.02,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.10, tex_mix=0.35,
        ),
        # Heavy dark gunmetal steel (tracks, blast trench, manifolds, crane rails, frames)
        "dark_steel": hst.make_pbr_material(
            "dark_steel", "bronze", tint=(0.13, 0.15, 0.17), rough=0.36, metal=0.74,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.42,
        ),
        # Brushed satin steel (blast grating, wheel locks, cryo tank shells, door hardware)
        "satin_steel": hst.make_pbr_material(
            "satin_steel", "satin_metal", tint=(0.66, 0.70, 0.74), rough=0.26, metal=0.82,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.32,
        ),
        # Insulated cryo white/titanium tank cladding
        "cryo_white": hst.make_pbr_material(
            "cryo_white", "ceramic", tint=(0.86, 0.88, 0.90), rough=0.32, metal=0.10,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.04, tex_mix=0.08,
        ),
        # Safety yellow (overhead launch gantry crane, hazard stripes, airlock ramp!)
        "safety_yellow": hst.make_pbr_material(
            "safety_yellow", "bronze", tint=(0.95, 0.56, 0.015), rough=0.30, metal=0.16,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.14,
        ),
        # Floor painted safety-yellow launch grid markings
        "floor_yellow": hst.make_pbr_material(
            "floor_yellow", "bronze", tint=(0.94, 0.60, 0.018), rough=0.40, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.06, tex_mix=0.14,
        ),
        # Deep charcoal matte hazard stripe alternating blocks
        "hazard_black": hst.make_pbr_material(
            "hazard_black", "bronze", tint=(0.045, 0.050, 0.058), rough=0.44, metal=0.15,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.20,
        ),
        # Subtle warm oak trim inside pressurized Control Room consoles
        "control_oak": hst.make_pbr_material(
            "control_oak", "timber", tint=(0.76, 0.58, 0.38), rough=0.42, metal=0.0,
            scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.22, tex_mix=0.60,
        ),
        # Strictly planar architectural glazing (`arch_glass`, role=28)
        "glass": hst.make_pbr_material(
            "arch_glass", "arch_glass", tint=(0.76, 0.88, 0.92), rough=0.025, metal=0.0,
            alpha=0.16, ior=1.52,
        ),
        # Warm amber aerospace LEDs (arch brow, airlock bars, beacons, lower wall strips, guideways)
        "amber_led": hst.make_pbr_material(
            "amber_led", "light", tint=(1.0, 0.72, 0.24), rough=0.18, metal=0.0,
            emission=(1.0, 0.64, 0.18), emission_strength=11.0,
        ),
        # Crisp cool-white precision aerospace overhead bay lighting
        "cool_led": hst.make_pbr_material(
            "cool_led", "light", tint=(0.90, 0.96, 1.0), rough=0.18, metal=0.0,
            emission=(0.86, 0.94, 1.0), emission_strength=9.5,
        ),
        # Crisp cyan launch threshold guideway beacons
        "cyan_led": hst.make_pbr_material(
            "cyan_led", "light", tint=(0.18, 0.88, 0.98), rough=0.16, metal=0.0,
            emission=(0.14, 0.84, 0.98), emission_strength=9.0,
        ),
        # Glowing cyan launch telemetry displays (`control_screen`, role=20)
        "screen": hst.make_pbr_material(
            "control_screen", "control_screen", tint=(0.14, 0.76, 0.82), rough=0.14, metal=0.0,
            emission=(0.16, 0.84, 0.94), emission_strength=4.5,
        ),
        # Industrial wall diagnostic cabinets (`service_panel` role=21, `control_panel` role=22)
        "service_panel": hst.make_pbr_material(
            "service_panel", "service_panel", tint=(0.56, 0.60, 0.64), rough=0.40, metal=0.46,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.35,
        ),
        "control_panel": hst.make_pbr_material(
            "control_panel", "control_panel", tint=(0.34, 0.38, 0.42), rough=0.38, metal=0.44,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.12, tex_mix=0.32,
        ),
    }


# ---------------------------------------------------------------------------
# Stage 1: Watertight Manifold Armored Vault Shell + Regolith Domes & Ribs
# ---------------------------------------------------------------------------
def build_armored_vault_shell(mats):
    """Build 100% watertight manifold dark-titanium vault shell (`lunar_hangar_shell`),
    chamfered titanium ribs & buttresses, sintered regolith roof shields, rear pressurized
    armored domes (exact Z = 11.750 m), horizontal base cryo conduits & aviation beacons."""
    bm_shell = bmesh.new()
    bm_ribs = bmesh.new()
    bm_regolith = bmesh.new()
    bm_dark = bmesh.new()
    bm_amber = bmesh.new()
    bm_haz_y = bmesh.new()
    bm_haz_k = bmesh.new()

    # =========================================================================
    # 1. MAIN WATERTIGHT SWEPT ARMORED VAULT ARCH (`lunar_hangar_shell`)
    #    Spans rear X = -11.55 forward to overhanging cantilevered prow X_max = +13.570!
    #    Every cross-section ring is a closed outer+inner loop -> 0 non-manifold, 0 boundary!
    # =========================================================================
    n_u = 36
    us = np.linspace(0.0, 1.0, n_u)
    x_stations = [
        -11.55, -9.20, -6.40, -3.20, 0.00, 3.20, 6.40, 8.80, 10.45,
    ]
    # Build closed ring sections along X from -11.55 to +10.45, PLUS cantilevered overhanging prow at +X!
    ring_loops = []
    for xs in x_stations:
        # Subtle rear roof taper behind X = -8.0 so the rear domes emerge dramatically
        taper = 1.0 - 0.045 * max(0.0, (-7.5 - xs) / 4.2) ** 1.4
        outer_pts = []
        inner_pts = []
        for u in us:
            yo, zo = vault_outer_yz(float(u))
            yi, zi = vault_inner_yz(float(u))
            zo_t = CTRL_CEIL_Z + (zo - CTRL_CEIL_Z) * taper
            outer_pts.append(Vector((xs, yo, zo_t)))
            inner_pts.append(Vector((xs, yi, zi)))
        # Closed loop around cross-section: outer (-Y -> +Y), then inner (+Y -> -Y)
        ring_loops.append(outer_pts + list(reversed(inner_pts)))

    # Add overhanging front aerospace prow ring (`X = prow_x_at(u)`, tapering smoothly down to thin knife-bevel edge!)
    prow_outer, prow_inner = [], []
    for u in us:
        yo, zo = vault_outer_yz(float(u))
        yi, zi = vault_inner_yz(float(u))
        xp = prow_x_at(float(u))
        # Taper prow outer/inner together cleanly while preserving >= 0.42 m structural thickness at crown
        s_arc = math.sin(math.pi * float(u))
        xp_in = BAY_X_PORTAL + (xp - BAY_X_PORTAL) * 0.72
        prow_outer.append(Vector((xp, yo * (1.0 - 0.03 * s_arc), zo - 0.12 * (s_arc ** 2))))
        prow_inner.append(Vector((xp_in, yi, zi)))
    ring_loops.append(prow_outer + list(reversed(prow_inner)))

    # Sweep all rings continuously and cap BOTH rear (-11.55) and front prow loops cleanly!
    strips = [[bm_shell.verts.new(p) for p in loop] for loop in ring_loops]
    for r0, r1 in zip(strips, strips[1:]):
        sj.connect(bm_shell, r0, r1, loop=True)
    # Cap rear end face (X = -11.55) between outer & inner loops (pure quad strip around arch!)
    n_half = len(us)
    r_rear = strips[0]
    for k in range(n_half - 1):
        # Outer: k, k+1; Inner (reversed): 2*n_half - 1 - k, 2*n_half - 2 - k
        i0 = 2 * n_half - 1 - k
        i1 = 2 * n_half - 2 - k
        bm_shell.faces.new((r_rear[k + 1], r_rear[k], r_rear[i0], r_rear[i1]))
    # Cap front prow bevel face cleanly (outer -> inner quad strip!)
    r_front = strips[-1]
    for k in range(n_half - 1):
        i0 = 2 * n_half - 1 - k
        i1 = 2 * n_half - 2 - k
        bm_shell.faces.new((r_front[k], r_front[k + 1], r_front[i1], r_front[i0]))

    # =========================================================================
    # 2. LOWER ARMORED FLANK WALLS, PORTAL PIERS & REAR BULKHEAD (All Closed Manifold!)
    #    Every piece reaches cleanly down to exact Z = 0.000 m!
    # =========================================================================
    # (a) Front +X Portal Armored Abutment Piers (left -Y & right +Y, grounding vault cleanly to Z = 0.000!)
    # Left (-Y) pier: X in [+8.05, +10.45], Y in [-11.02, -8.50], Z in [0.00, 3.68] (houses personnel_airlock_outer slide pocket!)
    add_box(bm_shell, (9.25, -9.76, 1.84), (2.40, 2.52, 3.68))
    # Right (+Y) pier: X in [+7.20, +10.45], Y in [+8.50, +11.72], Z in [0.00, 3.68]
    add_box(bm_shell, (8.825, 10.11, 1.84), (3.25, 3.22, 3.68))

    # (b) Rear -X Armored Piers & Rear Bulkhead framing `rear_service_hatch` (Y in [-0.90, +0.90], Z in [0.31, 2.69])
    # Full-height armored bulkhead slab at X in [-12.25, -11.55]:
    # Left side Y in [-11.72, -0.90], Right side Y in [+0.90, +11.72], contoured smoothly under vault_outer_yz!
    def add_bulkhead_wall(y_lo, y_hi, z_lo, x0=-12.25, x1=-11.55, n_seg=10):
        ys = np.linspace(y_lo, y_hi, n_seg)
        top_pts = []
        for y in ys:
            # Find matching outer vault z at y (conservative inside outer vault shell)
            t_y = min(1.0, abs(y) / 11.72)
            st = math.sqrt(max(0.0, 1.0 - (t_y ** 2.2)))
            zo = 3.58 + (OUTER_VAULT_CROWN_Z - 3.58) * (st ** 0.72) - 0.14
            top_pts.append((float(y), max(z_lo + 0.20, zo)))
        poly = [(y_lo, z_lo), (y_hi, z_lo)] + list(reversed(top_pts))
        add_extruded_poly_x(bm_shell, poly, x0, x1)

    add_bulkhead_wall(-11.72, -0.90, 0.00, n_seg=12)
    add_bulkhead_wall( 0.90, 11.72, 0.00, n_seg=12)
    add_bulkhead_wall(-0.90,  0.90, 2.69, n_seg=4)
    # Rear hatch sill block (Z = 0.00..0.31)
    add_box(bm_shell, (-11.90, 0.0, 0.155), (0.70, 1.80, 0.310))
    # Rear aerodynamic tapered tail fairings reaching exact X = -13.570 flanking the rear service ramp (`Y < -1.45` & `Y > +1.45`)!
    for side in (-1.0, 1.0):
        tail_xz = [
            (-12.20, 0.00), (-12.20, 4.40), (-13.10, 2.60), (-13.570, 0.55), (-13.570, 0.00),
        ]
        if side < 0:
            add_extruded_poly_y(bm_shell, tail_xz, -9.80, -1.55)
        else:
            add_extruded_poly_y(bm_shell, tail_xz,  1.55,  9.80)

    # (c) -Y Pressurized Flight-Launch Control Room Exterior Armor Wall (`Y = -11.72 .. -11.48`, `X in [-8.00, +5.20]`)
    # Lower dado (Z = 0.00..CTRL_WIN_Z0) & upper lintel (Z = CTRL_WIN_Z1..3.68)
    add_box(bm_shell, (-1.40, -11.60, 0.5 * CTRL_WIN_Z0), (13.20, 0.24, CTRL_WIN_Z0))
    add_box(bm_shell, (-1.40, -11.60, 0.5 * (CTRL_WIN_Z1 + 3.68)), (13.20, 0.24, 3.68 - CTRL_WIN_Z1))
    # Piers flanking & between the 4 recessed exterior windows!
    win_edges = [-8.00]
    for wx in CTRL_WIN_XS:
        win_edges.extend([wx - 0.5 * CTRL_WIN_W, wx + 0.5 * CTRL_WIN_W])
    win_edges.append(5.20)
    for xa, xb in zip(win_edges[0::2], win_edges[1::2]):
        if xb - xa > 0.05:
            add_box(bm_shell, (0.5 * (xa + xb), -11.60, 0.5 * (CTRL_WIN_Z0 + CTRL_WIN_Z1)), (xb - xa, 0.24, CTRL_WIN_Z1 - CTRL_WIN_Z0))
    # Rear-west -Y solid service alcove block (`X in [-11.55, -8.00]`, `Y in [-11.72, -8.50]`) closing west end of Control Room!
    add_box(bm_shell, (-9.775, -10.11, 1.84), (3.55, 3.22, 3.68))

    # (d) -Y Personnel EVA SAS Outer Wall at exact `X_center = 6.670 m`, `Y = -11.02 .. -10.75` (2.30 m deep SAS!)
    # Return step wall at X = 5.15 connecting Control Room outer wall (-11.72) back to EVA SAS outer wall (-11.02)
    add_box(bm_shell, (5.15, -11.37, 1.84), (0.28, 0.70, 3.68))
    al_x0 = AIRLOCK_X_CENTER - 0.5 * AIRLOCK_W  # +5.670
    al_x1 = AIRLOCK_X_CENTER + 0.5 * AIRLOCK_W  # +7.670
    al_z1 = FLOOR_Z + AIRLOCK_H + 0.02          # 2.730 m (clear height = 2.420 m >= 2.40 m!)
    add_box(bm_shell, (0.5 * (5.15 + al_x0), AIRLOCK_Y + 0.135, 1.84), (al_x0 - 5.15, 0.27, 3.68))
    add_box(bm_shell, (0.5 * (al_x1 + 8.10), AIRLOCK_Y + 0.135, 1.84), (8.10 - al_x1, 0.27, 3.68))
    add_box(bm_shell, (AIRLOCK_X_CENTER, AIRLOCK_Y + 0.135, 0.5 * (al_z1 + 3.68)), (AIRLOCK_W, 0.27, 3.68 - al_z1))
    add_box(bm_shell, (AIRLOCK_X_CENTER, AIRLOCK_Y + 0.135, 0.5 * FLOOR_Z), (AIRLOCK_W, 0.27, FLOOR_Z))

    # (e) Symmetric +Y Outer Armored Flank Wall (`Y = +11.48 .. +11.72`, `X in [-11.55, +7.30]`) + Rear-East corner block
    add_box(bm_shell, (-2.125, 11.60, 1.84), (18.85, 0.24, 3.68))
    add_box(bm_shell, (-9.90, 10.11, 1.84), (3.30, 3.22, 3.68))

    # =========================================================================
    # 3. SINTERED LUNAR REGOLITH RADIATION-SHIELD ROOF INFILL & 3 REAR DOMES
    #    Matches b2_hangar-clean.png silhouette! Hero central rear dome peaks at EXACT Z = 11.750 m!
    # =========================================================================
    # Conforming cool dark basalt sintered-regolith armor panels tucked cleanly between exterior arch ribs!
    ext_rib_xs = (-10.60, -7.25, -4.05, -0.95, 2.12, 5.15, 9.10)
    reg_x_bays = [(-11.15, -10.90), (-10.25, -7.60), (-6.90, -4.40), (-3.70, -1.30), (-0.60, 1.77), (2.47, 4.80), (5.50, 8.75), (9.45, 11.95)]
    u_reg = np.linspace(0.06, 0.94, 24)
    for xa, xb in reg_x_bays:
        ring_a, ring_b = [], []
        for u in u_reg:
            yo, zo = vault_outer_yz(float(u))
            du = 0.01
            y0, z0 = vault_outer_yz(max(0.0, float(u) - du))
            y1, z1 = vault_outer_yz(min(1.0, float(u) + du))
            ty, tz = y1 - y0, z1 - z0
            ln = max(math.hypot(ty, tz), 1e-6)
            ny, nz = -tz / ln, ty / ln
            if nz < 0:
                ny, nz = -ny, -nz
            x_lim = prow_x_at(float(u)) - 0.52
            xb_u = min(xb, x_lim)
            xa_u = min(xa, xb_u - 0.12)
            taper_a = 1.0 - 0.045 * max(0.0, (-7.5 - xa_u) / 4.2) ** 1.4
            taper_b = 1.0 - 0.045 * max(0.0, (-7.5 - xb_u) / 4.2) ** 1.4
            za = CTRL_CEIL_Z + (zo - CTRL_CEIL_Z) * taper_a
            zb = CTRL_CEIL_Z + (zo - CTRL_CEIL_Z) * taper_b
            ring_a.append(Vector((xa_u, yo + ny * 0.11, za + nz * 0.11)))
            ring_b.append(Vector((xb_u, yo + ny * 0.11, zb + nz * 0.11)))
        ring_a_in = [p - Vector((0.0, 0.0, 0.16)) for p in ring_a]
        ring_b_in = [p - Vector((0.0, 0.0, 0.16)) for p in ring_b]
        loop_a = ring_a + list(reversed(ring_a_in))
        loop_b = ring_b + list(reversed(ring_b_in))
        sj.sweep(bm_regolith, [loop_a, loop_b], loop=False, closed=True, cap=True)

    # 3 Signature Rear Armored Pressurized Domes (`rear_armor_domes`) — seated strictly ON TOP of outer vault!
    # ZERO interior ceiling intrusion (`z >= bay_inner_z + 0.22`), ZERO rear wall poke (`x >= -11.45`), exact crown Z = 11.750 m!
    dome_specs = [
        (-5.65,  0.00, 9.85, 3.00, 3.55, 1.90),   # Central hero dome (exact crown Z = 11.750 m!)
        (-8.85, -4.45, 8.95, 2.35, 2.75, 2.00),   # Rear-south pressurized dome (crown Z = 10.95 m)
        (-8.85,  4.45, 8.95, 2.35, 2.75, 2.00),   # Rear-north pressurized dome (crown Z = 10.95 m)
    ]
    for dcx, dcy, dcz, drx, dry, drz in dome_specs:
        add_dome_on_vault(bm_regolith, (dcx, dcy, dcz), drx, dry, drz, u_segs=24, v_segs=8)
        # Twin heavy bolted chamfered titanium structural rib straps arching cleanly over each dome!
        for x_off in (-0.30 * drx, +0.30 * drx):
            sx = dcx + x_off
            rx_fac = math.sqrt(max(0.05, 1.0 - (x_off / drx) ** 2))
            strap_secs = []
            for a in np.linspace(-0.42 * math.pi, 0.42 * math.pi, 16):
                ca, sa = math.cos(a), math.sin(a)
                sy = dcy + dry * rx_fac * sa
                sz = dcz + drz * rx_fac * ca
                z_safe_min = (bay_inner_z(sy) + 0.26) if abs(sy) <= BAY_Y_MAX else (CTRL_CEIL_Z + 0.26)
                sz = max(max(z_safe_min, vault_outer_z_at_y(sy) - 0.08), sz)
                ny = sa / max(dry, 0.1)
                nz = ca / max(drz, 0.1)
                nl = max(math.hypot(ny, nz), 1e-6)
                ny, nz = ny / nl, nz / nl
                h_out = 0.14
                p_in = Vector((sx, sy - ny * 0.04, max(z_safe_min, sz - nz * 0.04)))
                p_out = Vector((sx, sy + ny * h_out, min(Z_MAX, sz + nz * h_out)))
                strap_secs.append([
                    p_in + Vector((-0.32, 0.0, 0.0)), p_in + Vector((0.32, 0.0, 0.0)),
                    p_out + Vector((0.24, 0.0, 0.0)), p_out + Vector((-0.24, 0.0, 0.0)),
                ])
            sj.sweep(bm_ribs, strap_secs, loop=False, closed=True, cap=True)
            for a_b in (-0.28 * math.pi, -0.12 * math.pi, 0.12 * math.pi, 0.28 * math.pi):
                ca, sa = math.cos(a_b), math.sin(a_b)
                sy = dcy + dry * rx_fac * sa
                sz = max(vault_outer_z_at_y(sy), dcz + drz * rx_fac * ca)
                ny, nz = sa / dry, ca / drz
                nl = max(math.hypot(ny, nz), 1e-6)
                ny, nz = ny / nl, nz / nl
                for bx_o in (-0.14, 0.14):
                    bp = Vector((sx + bx_o, sy + ny * 0.14, min(Z_MAX - 0.02, sz + nz * 0.14)))
                    add_box(bm_dark, bp, (0.08, 0.08, 0.05))

    # =========================================================================
    # 4. HEAVY CHAMFERED BOLTED TITANIUM EXTERIOR ARCH RIBS & STEPPED BUTTRESSES
    #    Aligned cleanly with the 4 -Y control windows & hitting EXACT Y = +-12.350 m!
    # =========================================================================
    u_rib = np.linspace(0.0, 1.0, 30)
    for rx in ext_rib_xs:
        taper = 1.0 - 0.045 * max(0.0, (-7.5 - rx) / 4.2) ** 1.4
        r_secs = []
        for u in u_rib:
            yo, zo = vault_outer_yz(float(u))
            zo_t = CTRL_CEIL_Z + (zo - CTRL_CEIL_Z) * taper
            du = 0.01
            y0, z0 = vault_outer_yz(max(0.0, float(u) - du))
            y1, z1 = vault_outer_yz(min(1.0, float(u) + du))
            ty, tz = y1 - y0, z1 - z0
            ln = max(math.hypot(ty, tz), 1e-6)
            ny, nz = -tz / ln, ty / ln
            if nz < 0:
                ny, nz = -ny, -nz
            p_base = Vector((rx, yo - ny * 0.05, zo_t - nz * 0.05))
            p_top = Vector((rx, yo + ny * 0.24, zo_t + nz * 0.24))
            r_secs.append([
                p_base + Vector((-0.38, 0.0, 0.0)), p_base + Vector((0.38, 0.0, 0.0)),
                p_top + Vector((0.28, 0.0, 0.0)),  p_top + Vector((-0.28, 0.0, 0.0)),
            ])
        sj.sweep(bm_ribs, r_secs, loop=False, closed=True, cap=True)
        # Precision recessed bolt plates along each structural rib
        for u_b in (0.12, 0.26, 0.42, 0.58, 0.74, 0.88):
            yo, zo = vault_outer_yz(u_b)
            zo_t = CTRL_CEIL_Z + (zo - CTRL_CEIL_Z) * taper
            for bx_o in (-0.16, 0.16):
                add_box(bm_dark, (rx + bx_o, yo * 1.015, zo_t + 0.24), (0.09, 0.10, 0.06))

    # Stepped Armored Side Buttresses aligned 1:1 with all 7 exterior arch ribs, grounding cleanly at Y = +-12.350!
    # Plus subtle beveled structural rib-to-buttress gussets with machined bolt bosses!
    buttress_xs_neg = ext_rib_xs
    buttress_xs_pos = ext_rib_xs
    for side, bxs in ((-1.0, buttress_xs_neg), (1.0, buttress_xs_pos)):
        for bx in bxs:
            if side < 0 and bx > 8.0:
                # Front-south portal pier stepped buttress (flush with AIRLOCK_Y = -11.02, steps out to -11.82!)
                add_chamfer_block(bm_ribs, (bx, -11.38, 1.85), (0.72, 0.80, 3.70), bevel=0.05)
                add_chamfer_block(bm_dark, (bx, -11.58, 0.52), (0.84, 0.62, 1.04), bevel=0.04)
                add_chamfer_block(bm_dark, (bx, -11.15, 3.65), (0.58, 0.50, 0.56), bevel=0.04)
            else:
                # Full stepped armored buttress gripping down to EXACT Y = +-12.350 m at Z = 0.000 m!
                add_chamfer_block(bm_ribs, (bx, side * 11.86, 2.55), (0.62, 0.44, 2.30), bevel=0.04)
                add_chamfer_block(bm_ribs, (bx, side * 12.02, 0.72), (0.72, 0.66, 1.44), bevel=0.04)
                add_chamfer_block(bm_dark, (bx, side * 12.15, 0.20), (0.80, 0.40, 0.40), bevel=0.03)
                # Subtle beveled rib-to-buttress structural gusset knee at shoulder transition (Z = 3.68 m)
                add_chamfer_block(bm_dark, (bx, side * 11.82, 3.68), (0.54, 0.42, 0.58), bevel=0.04)
                for bzo in (3.48, 3.86):
                    add_box(bm_ribs, (bx, side * 12.04, bzo), (0.14, 0.06, 0.10))

    # Heavy Chamfered Titanium Portal Arch Collar & Sweeping Prow Brow Rib at +X (`X = 10.45..13.57`)
    prow_secs = []
    for u in u_rib:
        yo, zo = vault_outer_yz(float(u))
        xp = prow_x_at(float(u))
        s_arc = math.sin(math.pi * float(u))
        p_a = Vector((xp - 0.42, yo * (1.0 - 0.03 * s_arc), zo - 0.14 * (s_arc ** 2)))
        p_b = Vector((min(X_MAX, xp), yo * (1.0 - 0.03 * s_arc), zo + 0.12 - 0.12 * (s_arc ** 2)))
        prow_secs.append([
            p_a + Vector((0.0, 0.0, -0.18)), p_b + Vector((0.0, 0.0, -0.10)),
            p_b + Vector((0.0, 0.0,  0.10)), p_a + Vector((0.0, 0.0,  0.18)),
        ])
    sj.sweep(bm_ribs, prow_secs, loop=False, closed=True, cap=True)

    # Continuous Warm-Amber Recessed Arch-Brow LED Strip tucked cleanly under overhanging +X prow!
    u_led = np.linspace(0.16, 0.84, 28)
    led_pts = []
    for u in u_led:
        yi, zi = vault_inner_yz(float(u))
        xp = prow_x_at(float(u)) - 0.48
        led_pts.append(Vector((xp, yi * 0.99, zi + 0.18)))
    for p0, p1 in zip(led_pts, led_pts[1:]):
        hst.add_beam(bm_amber, p0, p1, 0.075, 0.055)

    # Bold Yellow/Black Diagonal Hazard Portal Arch Surround framing the ENTIRE 17.0 m x 8.39 m launch portal!
    # Sweeps visibly along the outer prow-arch inner bevel right beneath the glowing warm-amber arch LED strip!
    n_haz = 30
    haz_pts = []
    # Vertical -Y jamb (Z = 0.31..4.65), sweeping prow arch (-Y -> +Y), vertical +Y jamb (Z = 4.65..0.31)
    for k in range(5):
        haz_pts.append(Vector((BAY_X_PORTAL + 0.14, -BAY_Y_MAX, FLOOR_Z + (BAY_LEG_Z - FLOOR_Z) * k / 5.0)))
    for k in range(n_haz + 1):
        u_h = 0.14 + 0.72 * (k / n_haz)
        yi, zi = vault_inner_yz(u_h)
        xp = BAY_X_PORTAL + (prow_x_at(u_h) - BAY_X_PORTAL) * 0.78
        haz_pts.append(Vector((xp, yi, zi)))
    for k in range(1, 6):
        haz_pts.append(Vector((BAY_X_PORTAL + 0.14, BAY_Y_MAX, BAY_LEG_Z - (BAY_LEG_Z - FLOOR_Z) * k / 5.0)))

    for idx, (p0, p1) in enumerate(zip(haz_pts, haz_pts[1:])):
        d = p1 - p0
        ln = d.length
        if ln < 0.05:
            continue
        t = d / ln
        n_out = Vector((0.0, t.z, -t.y))
        if n_out.length < 1e-4:
            n_out = Vector((0.0, 0.0, 1.0))
        else:
            n_out.normalize()
        mid = 0.5 * (p0 + p1)
        if n_out.y * mid.y + n_out.z * (mid.z - 2.5) < 0:
            n_out = -n_out
        bm_t = bm_haz_y if (idx % 2 == 0) else bm_haz_k
        w_haz = 0.44
        q00 = p0 + Vector((-0.08, 0.0, 0.0))
        q10 = p1 + Vector((-0.08, 0.0, 0.0))
        q01 = q00 + n_out * w_haz
        q11 = q10 + n_out * w_haz
        q00b = q00 + Vector((0.36, 0.0, 0.0))
        q10b = q10 + Vector((0.36, 0.0, 0.0))
        q01b = q01 + Vector((0.36, 0.0, 0.0))
        q11b = q11 + Vector((0.36, 0.0, 0.0))
        sj.sweep(bm_t, [[q00, q01, q01b, q00b], [q10, q11, q11b, q10b]], loop=False, closed=True, cap=True)

    # =========================================================================
    # 5. HORIZONTAL EXTERIOR BASE CRYO/UTILITY MANIFOLD CONDUITS & AMBER UNDERGLOW
    #    Iconic Direction B detail from b2_hangar-clean.png & b_terminal-clean.png (zero cables!)
    # =========================================================================
    for side, x_start, x_end in ((-1.0, -10.60, 4.95), (1.0, -10.60, 9.20)):
        py = side * 11.96
        add_cylinder(bm_dark, (x_start, py, 0.50), (x_end, py, 0.50), 0.20, segs=12)
        # Bolted steel clamp collars every 2.2 m + subtle warm amber base LED accent
        for cx in np.arange(x_start + 0.4, x_end, 2.2):
            add_cylinder(bm_ribs, (float(cx) - 0.14, py, 0.50), (float(cx) + 0.14, py, 0.50), 0.255, segs=12)
            add_box(bm_amber, (float(cx) + 0.90, side * 11.82, 0.12), (0.78, 0.06, 0.05))
    # Continuous warm-amber brow strip above the 4 -Y Control Room exterior windows (exact b2_hangar-clean.png detail!)
    hst.add_beam(bm_amber, (-6.85, -11.74, 3.05), (4.85, -11.74, 3.05), 0.05, 0.045)
    # Recessed warm amber light inside the -Y rear service niche (`X in [-10.6, -8.3]`)
    hst.add_beam(bm_amber, (-10.45, -11.74, 2.95), (-8.40, -11.74, 2.95), 0.05, 0.045)
    # Precision chamfered titanium upper armor cornice & side panel seam rails along BOTH flanks!
    add_chamfer_block(bm_ribs, (-1.40, -11.76, 3.38), (13.40, 0.24, 0.28), bevel=0.035)
    add_chamfer_block(bm_ribs, (-9.75, -11.76, 3.38), ( 3.40, 0.24, 0.28), bevel=0.035)
    add_chamfer_block(bm_ribs, (-1.10,  11.76, 3.38), (20.80, 0.24, 0.28), bevel=0.035)
    for side in (-1.0, 1.0):
        # Clean armor belt trim separating lower base band from upper flank panels
        x_belt_end = 4.95 if side < 0 else 9.40
        add_box(bm_dark, (0.5 * (-10.80 + x_belt_end), side * 11.74, 1.04), (x_belt_end + 10.80, 0.06, 0.07))
    # Rear -X armored hatch collar framing `rear_service_hatch` (`Y in [-0.90, +0.90]`) + amber status bar
    # + heavy vertical structural bulkhead ribs & horizontal armored service louver bands across rear elevation!
    add_chamfer_block(bm_ribs, (-12.32, -1.08, 1.52), (0.34, 0.34, 2.72), bevel=0.03)
    add_chamfer_block(bm_ribs, (-12.32,  1.08, 1.52), (0.34, 0.34, 2.72), bevel=0.03)
    add_chamfer_block(bm_ribs, (-12.32,  0.00, 2.86), (0.34, 2.50, 0.34), bevel=0.03)
    add_box(bm_amber, (-12.50, 0.00, 2.86), (0.05, 1.40, 0.06))
    for ry in (-7.20, -4.40, -1.80, 1.80, 4.40, 7.20):
        zh = min(vault_outer_z_at_y(ry) - 0.55, 9.80)
        add_chamfer_block(bm_ribs, (-12.30, ry, 0.5 * (4.10 + zh)), (0.28, 0.38, max(0.6, zh - 4.10)), bevel=0.03)
    for rz in (4.80, 6.80):
        add_box(bm_dark, (-12.32, 0.0, rz), (0.14, 13.80, 0.24))
    add_box(bm_amber, (-12.38, 0.0, 6.80), (0.05, 9.60, 0.06))

    # =========================================================================
    # 6. AEROSPACE AVIATION WARNING BEACONS (Prow, Rear Domes, Personnel Airlock!)
    #    All strictly <= Z_MAX (11.750 m)!
    # =========================================================================
    beacon_spots = [
        (13.05,  0.00, 10.75),   # Front overhanging prow apex beacon!
        (-5.65, -2.35, 10.95),   # Central hero dome south rib beacon (top Z = 11.53 <= 11.75!)
        (-5.65,  2.35, 10.95),   # Central hero dome north rib beacon
        (-8.85, -4.45, 10.90),   # Rear-south dome apex beacon (top Z = 11.48 <= 11.75!)
        (-8.85,  4.45, 10.90),   # Rear-north dome apex beacon
        (AIRLOCK_X_CENTER, AIRLOCK_Y - 0.34, 3.22),  # Personnel EVA SAS outer beacon!
    ]
    for bx, by, bz in beacon_spots:
        add_cylinder(bm_dark, (bx, by, bz - 0.18), (bx, by, bz + 0.16), 0.20, segs=12)
        add_cylinder(bm_ribs, (bx, by, bz + 0.16), (bx, by, bz + 0.24), 0.23, segs=12)
        add_cylinder(bm_amber, (bx, by, bz + 0.24), (bx, by, bz + 0.52), 0.16, segs=12)
        add_cylinder(bm_dark, (bx, by, bz + 0.52), (bx, by, bz + 0.58), 0.15, segs=12)

    # =========================================================================
    # 7. PERSONNEL EVA SAS OUTER COLLAR (`X = 6.67 m, Y = AIRLOCK_Y = -11.02 m`)
    #    Yellow/black hazard arch surround + twin vertical warm-amber LED bars!
    # =========================================================================
    add_chamfer_block(bm_ribs, (al_x0 - 0.26, AIRLOCK_Y - 0.18, 1.56), (0.48, 0.46, 2.86), bevel=0.04)
    add_chamfer_block(bm_ribs, (al_x1 + 0.26, AIRLOCK_Y - 0.18, 1.56), (0.48, 0.46, 2.86), bevel=0.04)
    add_chamfer_block(bm_ribs, (AIRLOCK_X_CENTER, AIRLOCK_Y - 0.18, al_z1 + 0.22), (AIRLOCK_W + 1.00, 0.46, 0.42), bevel=0.04)
    for idx, hz in enumerate(np.linspace(FLOOR_Z + 0.18, al_z1 - 0.10, 7)):
        bm_t = bm_haz_y if idx % 2 == 0 else bm_haz_k
        add_box(bm_t, (al_x0 - 0.10, AIRLOCK_Y - 0.40, float(hz)), (0.18, 0.08, 0.30))
        add_box(bm_t, (al_x1 + 0.10, AIRLOCK_Y - 0.40, float(hz)), (0.18, 0.08, 0.30))
    for idx, hx in enumerate(np.linspace(al_x0 - 0.05, al_x1 + 0.05, 7)):
        bm_t = bm_haz_y if idx % 2 == 0 else bm_haz_k
        add_box(bm_t, (float(hx), AIRLOCK_Y - 0.40, al_z1 + 0.12), (0.28, 0.08, 0.18))
    add_box(bm_amber, (al_x0 - 0.34, AIRLOCK_Y - 0.44, 1.52), (0.09, 0.06, 1.85))
    add_box(bm_amber, (al_x1 + 0.34, AIRLOCK_Y - 0.44, 1.52), (0.09, 0.06, 1.85))

    for b in (bm_shell, bm_ribs, bm_regolith, bm_dark, bm_amber, bm_haz_y, bm_haz_k):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    # Inline hard gate: verify 0 non-manifold edges & 0 boundary edges on main armored vault shell!
    nm = sum(1 for e in bm_shell.edges if not e.is_manifold)
    bd = sum(1 for e in bm_shell.edges if e.is_boundary)
    print(f"SHELL CHECK lunar_hangar_shell: nonmanifold={nm}, boundary={bd}, faces={len(bm_shell.faces)}", flush=True)
    if nm != 0 or bd != 0:
        raise RuntimeError(f"lunar_hangar_shell failed manifold gate: nonmanifold={nm}, boundary={bd}")

    shell_obj = hst.link_mesh("lunar_hangar_shell", bm_shell, mats["titanium_armor"], smooth=True, sharp_deg=32.0, uv_scale=0.22)
    aux_objs = [
        hst.link_mesh("armor_structural_ribs", bm_ribs,     mats["titanium_rib"],    smooth=True, sharp_deg=30.0, uv_scale=0.35),
        hst.link_mesh("regolith_armor_domes",  bm_regolith, mats["regolith_shield"], smooth=True, sharp_deg=42.0, uv_scale=0.30),
        hst.link_mesh("exterior_dark_hardware",bm_dark,     mats["dark_steel"],      smooth=True, sharp_deg=32.0, uv_scale=0.60),
        hst.link_mesh("exterior_amber_leds",   bm_amber,    mats["amber_led"],       smooth=False, uv_scale=1.0),
        hst.link_mesh("portal_hazard_yellow",  bm_haz_y,    mats["safety_yellow"],   smooth=False, uv_scale=0.60),
        hst.link_mesh("portal_hazard_black",   bm_haz_k,    mats["hazard_black"],    smooth=False, uv_scale=0.60),
    ]
    return shell_obj, aux_objs


# ---------------------------------------------------------------------------
# Stage 2: Ultra-Clean Launch Bay Interior, Blast-Door Valance, Launch Gantry,
#          Flush Blast-Deflector Trench, Illuminated Guideways & Cryo Alcove
# ---------------------------------------------------------------------------
def build_launch_bay_interior(mats):
    """Build ultra-clean light-steel interior pressure liner, precision arch ribs,
    retracted segmented armored blast door, sleek safety-yellow launch gantry crane,
    flush blast-deflector exhaust trench & guideway lighting, cryo manifold tanks & diagnostics."""
    bm_liner = bmesh.new()
    bm_rib_dk = bmesh.new()
    bm_blast_door = bmesh.new()
    bm_crane_y = bmesh.new()
    bm_crane_st = bmesh.new()
    bm_cryo_w = bmesh.new()
    bm_cool_led = bmesh.new()
    bm_amber_led = bmesh.new()
    bm_cyan_led = bmesh.new()
    bm_serv = bmesh.new()
    bm_ctrl = bmesh.new()
    bm_scr = bmesh.new()

    # =========================================================================
    # 1. SPOTLESS CLEANROOM LIGHT-STEEL INTERIOR PRESSURE VAULT LINER
    #    Inset >= 0.07 m inside `lunar_hangar_shell` with STRICTLY INWARD-FACING
    #    normals (`nz < 0` on upper vault, `nx > 0` on rear bulkhead) so DX12
    #    never backface-culls and Cycles bakes bright R >= 0.70, B >= 0.82!
    # =========================================================================
    n_arc = 28
    thetas = np.linspace(math.pi, 0.0, n_arc)
    liner_x0, liner_x1 = BAY_X_REAR + 0.08, BAY_X_PORTAL - 0.12
    # Inset cleanly 0.07 m inward from outer vault inner face (`BAY_Y_MAX` & `bay_inner_z`)!
    arc_yz = [(-BAY_Y_MAX + 0.07, CTRL_CEIL_Z)]
    for th in thetas:
        y = (BAY_Y_MAX - 0.07) * math.cos(float(th))
        z = bay_inner_z(y) - 0.07
        arc_yz.append((y, z))
    arc_yz.append((BAY_Y_MAX - 0.07, CTRL_CEIL_Z))

    # Build inward-facing cleanroom vault sheet (`bm_liner_arch` — explicitly oriented, NEVER recalc-flipped!)
    r_a = [bm_liner.verts.new((liner_x0, y, z)) for y, z in arc_yz]
    r_b = [bm_liner.verts.new((liner_x1, y, z)) for y, z in arc_yz]
    arch_faces = []
    for i in range(len(arc_yz) - 1):
        f = bm_liner.faces.new((r_a[i], r_a[i + 1], r_b[i + 1], r_b[i]))
        f.normal_update()
        c = f.calc_center_median()
        inward = Vector((0.0, -c.y, 2.50 - c.z))
        if f.normal.dot(inward) < 0.0:
            f.normal_flip()
        arch_faces.append(f)

    # Rear -X cleanroom light-steel bulkhead lining (`X = BAY_X_REAR + 0.08`) facing strictly `+X` into launch bay!
    def add_rear_facing_quad(y0, y1, z0, z1, x_pos=BAY_X_REAR + 0.08):
        f = bm_liner.faces.new((
            bm_liner.verts.new((x_pos, y0, z0)),
            bm_liner.verts.new((x_pos, y1, z0)),
            bm_liner.verts.new((x_pos, y1, z1)),
            bm_liner.verts.new((x_pos, y0, z1)),
        ))
        f.normal_update()
        if f.normal.x < 0.0:
            f.normal_flip()
        return f

    add_rear_facing_quad(-BAY_Y_MAX + 0.07, -0.92, FLOOR_Z, 4.65)
    add_rear_facing_quad( 0.92,  BAY_Y_MAX - 0.07, FLOOR_Z, 4.65)
    add_rear_facing_quad(-0.92,  0.92, FLOOR_Z + 2.38, 4.65)
    # Upper arched rear cleanroom bulkhead infill (`Z = 4.65 .. bay_inner_z - 0.07`, strictly `+X` normal!)
    rear_top_pts = [Vector((BAY_X_REAR + 0.08, -BAY_Y_MAX + 0.07, 4.65))]
    for th in np.linspace(math.pi, 0.0, 20):
        ry = (BAY_Y_MAX - 0.07) * math.cos(float(th))
        rz = bay_inner_z(ry) - 0.07
        rear_top_pts.append(Vector((BAY_X_REAR + 0.08, ry, rz)))
    rear_top_pts.append(Vector((BAY_X_REAR + 0.08, BAY_Y_MAX - 0.07, 4.65)))
    f_rtop = bm_liner.faces.new([bm_liner.verts.new(p) for p in rear_top_pts])
    f_rtop.normal_update()
    if f_rtop.normal.x < 0.0:
        f_rtop.normal_flip()

    # Crisp +Y Alcove cleanroom lining (back wall Y = +11.42 facing -Y, ceiling Z = CTRL_CEIL_Z - 0.06 facing -Z!)
    f_aw = bm_liner.faces.new((
        bm_liner.verts.new((-8.15, 11.42, FLOOR_Z)),
        bm_liner.verts.new(( 7.25, 11.42, FLOOR_Z)),
        bm_liner.verts.new(( 7.25, 11.42, CTRL_CEIL_Z - 0.06)),
        bm_liner.verts.new((-8.15, 11.42, CTRL_CEIL_Z - 0.06)),
    ))
    f_aw.normal_update()
    if f_aw.normal.y > 0.0:
        f_aw.normal_flip()
    f_ac = bm_liner.faces.new((
        bm_liner.verts.new((-8.15,  8.52, CTRL_CEIL_Z - 0.06)),
        bm_liner.verts.new(( 7.25,  8.52, CTRL_CEIL_Z - 0.06)),
        bm_liner.verts.new(( 7.25, 11.42, CTRL_CEIL_Z - 0.06)),
        bm_liner.verts.new((-8.15, 11.42, CTRL_CEIL_Z - 0.06)),
    ))
    f_ac.normal_update()
    if f_ac.normal.z > 0.0:
        f_ac.normal_flip()

    # =========================================================================
    # 2. 7 PRECISION CHAMFERED DARK-TITANIUM INTERIOR ARCH RIBS & BAY LIGHTING
    # =========================================================================
    rib_xs = (-11.35, -7.75, -4.15, -0.55, 3.05, 6.65, 10.20)
    for rx in rib_xs:
        secs = []
        # Left vertical structural column (skip obstructing -Y control glass except at structural bays!)
        for k, (ay, az) in enumerate(arc_yz):
            # Inward normal toward (0, 3.0)
            v_in = Vector((0.0, -ay, 3.2 - az))
            if v_in.length < 1e-4:
                v_in = Vector((0.0, 0.0, -1.0))
            else:
                v_in.normalize()
            p0 = Vector((rx, ay, az)) - v_in * 0.04
            p1 = Vector((rx, ay, az)) + v_in * 0.34
            secs.append([
                p0 + Vector((-0.24, 0.0, 0.0)), p0 + Vector((0.24, 0.0, 0.0)),
                p1 + Vector((0.16, 0.0, 0.0)),  p1 + Vector((-0.16, 0.0, 0.0)),
            ])
        sj.sweep(bm_rib_dk, secs, loop=False, closed=True, cap=True)
        # Vertical +Y alcove framing columns from FLOOR_Z to CTRL_CEIL_Z at structural bays
        if -7.8 <= rx <= 7.0:
            add_chamfer_block(bm_rib_dk, (rx, BAY_Y_MAX + 0.08, 0.5 * (FLOOR_Z + CTRL_CEIL_Z)), (0.38, 0.36, CTRL_CEIL_Z - FLOOR_Z), bevel=0.03)
        # Subtle beveled interior arch rib knee gusset plates + satin bolt bosses (`Z = 4.65 m` & crane haunch!)
        for side in (-1.0, 1.0):
            # Lower arch-spring knee gusset hugging the column/rib junction cleanly (strictly outside 16.4 m flight box)
            add_chamfer_block(bm_rib_dk, (rx, side * (BAY_Y_MAX - 0.34), 4.60), (0.22, 0.52, 0.72), bevel=0.03)
            add_box(bm_crane_st, (rx, side * (BAY_Y_MAX - 0.54), 4.78), (0.26, 0.06, 0.10))
            add_box(bm_crane_st, (rx, side * (BAY_Y_MAX - 0.54), 4.42), (0.26, 0.06, 0.10))

    # Dual-Tone Precision Linear Bay Lighting (between every pair of interior arch ribs!):
    # (a) Crisp Cool-White Aerospace Overhead Linear LED Fixtures along upper vault!
    for xa, xb in zip(rib_xs[:-1], rib_xs[1:]):
        xm = 0.5 * (xa + xb)
        span_x = (xb - xa) - 0.80
        for ly in (-3.60, 0.00, 3.60):
            lz = bay_inner_z(ly) - 0.14
            add_box(bm_rib_dk,   (xm, ly, lz + 0.04), (span_x + 0.10, 0.24, 0.08))
            add_box(bm_cool_led, (xm, ly, lz - 0.02), (span_x,        0.16, 0.04))
        # (b) Warm-Amber Horizontal Precision Wall LED Strips on BOTH -Y and +Y bay walls (echoing b2_hangar-clean.png!)
        for side in (-1.0, 1.0):
            add_box(bm_rib_dk,    (xm, side * (BAY_Y_MAX - 0.08), 3.85), (span_x + 0.08, 0.08, 0.10))
            add_box(bm_amber_led, (xm, side * (BAY_Y_MAX - 0.12), 3.85), (span_x,        0.04, 0.055))
        # +Y Alcove overhead cool strip
        if -7.8 <= xm <= 7.0:
            add_box(bm_cool_led, (xm, 10.05, CTRL_CEIL_Z - 0.07), (span_x * 0.72, 0.14, 0.04))

    # Longitudinal cleanroom vault structural purlins tying all 7 interior arch ribs together cleanly!
    for py in (-5.00, -1.80, 1.80, 5.00):
        pz = bay_inner_z(py) - 0.10
        add_box(bm_rib_dk, (-0.58, py, pz), (21.55, 0.14, 0.14))
    # Rear bulkhead architectural cleanroom panel reveal grid
    for ry in (-6.60, -3.30, 3.30, 6.60):
        add_box(bm_rib_dk, (BAY_X_REAR + 0.08, ry, 2.50), (0.04, 0.04, 4.35))
    for rz in (1.55, 3.05, 4.65):
        add_box(bm_rib_dk, (BAY_X_REAR + 0.08, -4.85, rz), (0.04, 7.20, 0.04))
        add_box(bm_rib_dk, (BAY_X_REAR + 0.08,  4.85, rz), (0.04, 7.20, 0.04))

    # =========================================================================
    # 3. RETRACTED ARMORED SEGMENTED BLAST-DOOR VALANCE & VERTICAL GUIDE TRACKS
    #    Leaves EXACT clear height = PORTAL_CLEAR_Z - FLOOR_Z = 8.39 m >= 8.20 m!
    # =========================================================================
    # 4 crisp horizontal segmented armored blast-door leaves retracted at Z = 8.70..9.95 m!
    n_leaves = 4
    leaf_h = (9.92 - PORTAL_CLEAR_Z) / n_leaves
    for li in range(n_leaves):
        z_bot = PORTAL_CLEAR_Z + li * leaf_h
        z_mid = z_bot + 0.5 * leaf_h
        # Compute clear width inside vault arch at z_top of this leaf
        # Inverse super-ellipse: (1 - |y/8.5|^2.55)^0.46 = (z - 4.65)/5.35
        frac = max(0.0, min(0.99, (z_bot - BAY_LEG_Z) / (BAY_CROWN_IN_Z - BAY_LEG_Z)))
        t_y = max(0.05, (1.0 - (frac ** (1.0 / 0.46))) ** (1.0 / 2.55))
        half_w = BAY_Y_MAX * t_y - 0.06
        if half_w > 0.4:
            add_chamfer_block(bm_blast_door, (BAY_X_PORTAL + 0.02, 0.0, z_mid), (0.34, 2.0 * half_w, leaf_h - 0.03), bevel=0.02)
    # 4 vertical heavy steel blast-door actuator ribs / hinge gussets across retracted valance (matching b2_hangar-clean.png!)
    for gy in (-3.20, -1.10, 1.10, 3.20):
        z_arch = bay_inner_z(gy) - 0.06
        if z_arch > PORTAL_CLEAR_Z + 0.12:
            add_chamfer_block(bm_rib_dk, (BAY_X_PORTAL + 0.18, gy, 0.5 * (PORTAL_CLEAR_Z + z_arch)), (0.20, 0.34, z_arch - PORTAL_CLEAR_Z), bevel=0.02)
            add_box(bm_crane_st, (BAY_X_PORTAL + 0.28, gy, PORTAL_CLEAR_Z + 0.14), (0.08, 0.42, 0.20))
    # Heavy vertical hydraulic blast-door guide tracks on both portal jambs (`Y = +-8.45, Z = 0.31..4.65`)
    # + Precision Laser Docking Alignment Beacons flanking the 17.0 m portal (`X = +10.62, Y = +-8.56`)!
    for side in (-1.0, 1.0):
        add_box(bm_rib_dk,   (BAY_X_PORTAL - 0.02, side * (BAY_Y_MAX - 0.10), 0.5 * (FLOOR_Z + BAY_LEG_Z)), (0.38, 0.20, BAY_LEG_Z - FLOOR_Z))
        add_box(bm_crane_st, (BAY_X_PORTAL - 0.02, side * (BAY_Y_MAX - 0.18), 0.5 * (FLOOR_Z + BAY_LEG_Z)), (0.12, 0.06, BAY_LEG_Z - FLOOR_Z - 0.20))
        # Vertical Laser Docking & Takeoff Alignment Beacon Array flanking the 17 m launch portal!
        add_chamfer_block(bm_rib_dk, (BAY_X_PORTAL + 0.26, side * (BAY_Y_MAX + 0.08), 3.05), (0.34, 0.34, 2.95), bevel=0.03)
        for bi, bz in enumerate((1.95, 2.68, 3.42, 4.15)):
            led_t = bm_cyan_led if bi % 2 == 0 else bm_amber_led
            # Angled optical housing visor + collimated laser alignment lens facing +X apron!
            add_box(bm_crane_st, (BAY_X_PORTAL + 0.42, side * (BAY_Y_MAX + 0.08), bz + 0.14), (0.16, 0.28, 0.04))
            add_box(led_t,       (BAY_X_PORTAL + 0.44, side * (BAY_Y_MAX + 0.08), bz),        (0.08, 0.20, 0.18))
            # Inner bay-facing optical beacon slit visible from inside launch bay too!
            add_box(led_t,       (BAY_X_PORTAL + 0.28, side * (BAY_Y_MAX - 0.10), bz),        (0.14, 0.05, 0.16))
    # Overhead centerline portal laser alignment pods flanking upper retracted blast-door lip (`Z = 8.76 m`)
    for ly in (-2.20, 2.20):
        add_chamfer_block(bm_rib_dk, (BAY_X_PORTAL + 0.24, ly, PORTAL_CLEAR_Z + 0.14), (0.28, 0.46, 0.22), bevel=0.02)
        add_box(bm_cyan_led, (BAY_X_PORTAL + 0.39, ly, PORTAL_CLEAR_Z + 0.14), (0.06, 0.32, 0.10))

    # =========================================================================
    # 3b. 4 RECESSED BAY WALL UMBILICAL REELS (Flush along front/rear bay piers,
    #     keeping the 17.0 m launch bay 100% uncluttered & "hyper propre"!)
    # =========================================================================
    for rx in (-9.60, 8.85):
        for side in (-1.0, 1.0):
            wy = side * (BAY_Y_MAX - 0.06)
            in_dir = -side  # points inward into bay
            # Flush armored recess housing frame (`1.25 m` wide x `1.20 m` tall x `0.26 m` deep)
            add_chamfer_block(bm_rib_dk, (rx, wy + in_dir * 0.10, FLOOR_Z + 1.48), (1.28, 0.24, 1.24), bevel=0.025)
            # Machined brushed-steel umbilical spool drum + twin side flanges + coiled titanium hose bands!
            add_cylinder(bm_crane_st, (rx - 0.42, wy + in_dir * 0.22, FLOOR_Z + 1.52),
                         (rx + 0.42, wy + in_dir * 0.22, FLOOR_Z + 1.52), 0.26, segs=14)
            for fx in (-0.44, 0.44):
                add_cylinder(bm_rib_dk, (rx + fx - 0.03, wy + in_dir * 0.22, FLOOR_Z + 1.52),
                             (rx + fx + 0.03, wy + in_dir * 0.22, FLOOR_Z + 1.52), 0.34, segs=14)
            for cx_r in (-0.28, -0.10, 0.10, 0.28):
                add_cylinder(bm_rib_dk, (rx + cx_r - 0.035, wy + in_dir * 0.22, FLOOR_Z + 1.52),
                             (rx + cx_r + 0.035, wy + in_dir * 0.22, FLOOR_Z + 1.52), 0.285, segs=14)
            # Quick-disconnect manifold dock below reel + glowing cyan/amber umbilical readiness strip
            add_box(bm_crane_st, (rx - 0.22, wy + in_dir * 0.22, FLOOR_Z + 1.02), (0.34, 0.10, 0.14))
            add_box(bm_cyan_led, (rx + 0.26, wy + in_dir * 0.23, FLOOR_Z + 1.98), (0.48, 0.04, 0.05))
            add_box(bm_amber_led,(rx - 0.26, wy + in_dir * 0.23, FLOOR_Z + 1.98), (0.32, 0.04, 0.05))

    # =========================================================================
    # 4. SLEEK SAFETY-YELLOW OVERHEAD LAUNCH GANTRY CRANE
    #    Twin runway rails at Y = +-6.20, Z = 8.42 m; double yellow box-girder bridge
    #    at X = +3.60 m (clear height under bridge = 8.58 - 0.31 = 8.27 m >= 8.20 m!)
    # =========================================================================
    rail_x0, rail_x1 = -10.80, 9.50
    rail_xm, rail_len = 0.5 * (rail_x0 + rail_x1), rail_x1 - rail_x0
    for side in (-1.0, 1.0):
        ry = side * CRANE_RAIL_Y
        # Heavy I-beam runway rail along X
        add_box(bm_rib_dk,   (rail_xm, ry, CRANE_RAIL_Z - 0.14), (rail_len, 0.28, 0.045))
        add_box(bm_rib_dk,   (rail_xm, ry, CRANE_RAIL_Z),        (rail_len, 0.07, 0.26))
        add_box(bm_rib_dk,   (rail_xm, ry, CRANE_RAIL_Z + 0.14), (rail_len, 0.28, 0.045))
        add_box(bm_crane_st, (rail_xm, ry, CRANE_RAIL_Z + 0.19), (rail_len, 0.09, 0.05))
        # Structural corbel brackets tying runway rails cleanly up into the interior arch ribs!
        for rx in rib_xs:
            if rail_x0 <= rx <= rail_x1:
                z_rib = bay_inner_z(ry) - 0.12
                add_box(bm_rib_dk, (rx, ry, 0.5 * (CRANE_RAIL_Z + 0.14 + z_rib)), (0.24, 0.24, max(0.20, z_rib - CRANE_RAIL_Z - 0.10)))
                add_box(bm_rib_dk, (rx, ry + side * 0.45, CRANE_RAIL_Z - 0.14), (0.24, 0.90, 0.18))

    # Double Safety-Yellow Welded Box-Girder Bridge spanning Y in [-6.35, +6.35] at X = CRANE_BRIDGE_X!
    br_span = 2.0 * (CRANE_RAIL_Y + 0.15)
    girder_zc = 0.5 * (CRANE_GIRDER_BOT_Z + CRANE_GIRDER_TOP_Z)  # 8.88 m
    girder_h = CRANE_GIRDER_TOP_Z - CRANE_GIRDER_BOT_Z            # 0.60 m
    for dx_g in (-0.44, +0.44):
        gx = CRANE_BRIDGE_X + dx_g
        add_box(bm_crane_y,  (gx, 0.0, girder_zc), (0.26, br_span, girder_h - 0.08))
        add_box(bm_crane_y,  (gx, 0.0, CRANE_GIRDER_TOP_Z - 0.02), (0.32, br_span + 0.04, 0.045))
        add_box(bm_crane_y,  (gx, 0.0, CRANE_GIRDER_BOT_Z + 0.02), (0.32, br_span + 0.04, 0.045))
        add_box(bm_crane_st, (gx, 0.0, CRANE_GIRDER_TOP_Z + 0.03), (0.06, br_span - 0.30, 0.05))
        # Crisp vertical web stiffeners
        for sy in np.linspace(-5.4, 5.4, 9):
            add_box(bm_crane_y, (gx, float(sy), girder_zc), (0.33, 0.045, girder_h - 0.08))

    # End-truck bogie carriages, flanged steel wheels, drive housings & amber crane beacons!
    for side in (-1.0, 1.0):
        ry = side * CRANE_RAIL_Y
        add_box(bm_crane_y,  (CRANE_BRIDGE_X, ry, CRANE_RAIL_Z + 0.36), (1.95, 0.38, 0.28))
        add_box(bm_rib_dk,   (CRANE_BRIDGE_X - 1.02, ry, CRANE_RAIL_Z + 0.36), (0.12, 0.24, 0.20))
        add_box(bm_rib_dk,   (CRANE_BRIDGE_X + 1.02, ry, CRANE_RAIL_Z + 0.36), (0.12, 0.24, 0.20))
        for wx in (CRANE_BRIDGE_X - 0.72, CRANE_BRIDGE_X + 0.72):
            add_cylinder(bm_crane_st, (wx, ry - 0.12, CRANE_RAIL_Z + 0.30), (wx, ry + 0.12, CRANE_RAIL_Z + 0.30), 0.12, segs=12)
        add_cylinder(bm_amber_led, (CRANE_BRIDGE_X + 0.56, ry - side * 0.40, CRANE_GIRDER_BOT_Z - 0.10),
                     (CRANE_BRIDGE_X + 0.56, ry - side * 0.40, CRANE_GIRDER_BOT_Z), 0.065, segs=10)

    # Compact Yellow Hoist Trolley & Forged Lifting Hook parked cleanly off-center at Y = +3.60 m!
    trol_y = 3.60
    trol_z = CRANE_GIRDER_TOP_Z + 0.22
    add_box(bm_rib_dk,   (CRANE_BRIDGE_X, trol_y, trol_z), (1.18, 1.38, 0.26))
    add_box(bm_crane_y,  (CRANE_BRIDGE_X + 0.62, trol_y, trol_z + 0.04), (0.07, 1.30, 0.30))
    add_cylinder(bm_crane_st, (CRANE_BRIDGE_X, trol_y - 0.42, trol_z + 0.20), (CRANE_BRIDGE_X, trol_y + 0.32, trol_z + 0.20), 0.18, segs=12)
    # Compact yellow sheave block tucked high (`Z = 7.75 m`) so shuttle envelope stays 100% clear!
    hook_z = 7.78
    for dx_r, dy_r in ((-0.10, -0.12), (0.10, -0.12), (-0.10, 0.12), (0.10, 0.12)):
        add_cylinder(bm_crane_st, (CRANE_BRIDGE_X + dx_r, trol_y + dy_r, trol_z - 0.06),
                     (CRANE_BRIDGE_X + dx_r, trol_y + dy_r, hook_z + 0.22), 0.012, segs=8)
    add_box(bm_crane_y,  (CRANE_BRIDGE_X, trol_y, hook_z), (0.30, 0.42, 0.44))
    add_box(bm_rib_dk,   (CRANE_BRIDGE_X, trol_y, hook_z - 0.12), (0.32, 0.44, 0.07))
    add_cylinder(bm_rib_dk, (CRANE_BRIDGE_X, trol_y, hook_z - 0.22), (CRANE_BRIDGE_X, trol_y, hook_z - 0.38), 0.045, segs=10)
    hook_arc = [
        Vector((CRANE_BRIDGE_X, trol_y + 0.16 * math.sin(a), hook_z - 0.52 + 0.16 * math.cos(a)))
        for a in np.linspace(0.0, math.radians(235.0), 10)
    ]
    for p0, p1 in zip(hook_arc, hook_arc[1:]):
        add_cylinder(bm_rib_dk, p0, p1, 0.034, segs=8)

    # =========================================================================
    # 5. FLUSH BLAST-DEFLECTOR EXHAUST TRENCH GRATING & ILLUMINATED GUIDEWAYS!
    #    Runs dead-center along Y = 0.0 from X = -8.60 out to X = +12.60 (flush walkable!)
    # =========================================================================
    def apron_z_at(x: float) -> float:
        if x <= BAY_X_PORTAL + 0.10:
            return FLOOR_Z
        t = max(0.0, min(1.0, (x - (BAY_X_PORTAL + 0.10)) / (X_MAX - (BAY_X_PORTAL + 0.10))))
        return FLOOR_Z * (1.0 - t)

    # Recessed dark titanium side curb frames along the 1.80 m blast-deflector exhaust trench (`Y = +-0.90`)
    for side in (-1.0, 1.0):
        # Flat bay section (-8.60 .. +10.55)
        add_box(bm_rib_dk, (0.975, side * 0.94, FLOOR_Z + 0.004), (19.15, 0.14, 0.014))
        # Illuminated flush amber takeoff guideway rail immediately outside blast trench (`Y = +-1.18 m`)!
        add_box(bm_rib_dk,    (0.975, side * 1.18, FLOOR_Z + 0.004), (19.15, 0.14, 0.012))
        add_box(bm_amber_led, (0.975, side * 1.18, FLOOR_Z + 0.009), (18.90, 0.065, 0.008))
        # Outer shuttle wheel-track illuminated cyan precision guideway strips (`Y = +-4.25 m`)!
        add_box(bm_rib_dk,   (0.975, side * 4.25, FLOOR_Z + 0.004), (18.40, 0.12, 0.010))
        add_box(bm_cyan_led, (0.975, side * 4.25, FLOOR_Z + 0.009), (18.10, 0.055, 0.008))

    # Crisp dark blast-trench backing bed + angled brushed satin-steel blast-deflector louver slats flush at FLOOR_Z!
    add_box(bm_rib_dk, (0.975, 0.0, FLOOR_Z - 0.004), (19.10, 1.78, 0.012))
    for gx in np.arange(-8.40, 10.45, 0.36):
        add_box(bm_crane_st, (float(gx), 0.0, FLOOR_Z + 0.004), (0.14, 1.72, 0.010))
    # Longitudinal center spine bar tying blast-trench grating cleanly
    for gy in (-0.44, 0.0, 0.44):
        add_box(bm_crane_st, (0.975, gy, FLOOR_Z + 0.005), (19.00, 0.05, 0.010))

    # Sloped flush continuation of takeoff guideways & blast-trench louvers down the +X apron ramp (`X = 10.55..13.25`)!
    ramp_pitch = math.atan2(FLOOR_Z, X_MAX - 10.55)
    rot_ramp = Matrix.Rotation(ramp_pitch, 4, "Y")
    x_rm = 0.5 * (10.55 + 13.25)
    z_rm = apron_z_at(x_rm)
    len_r = math.hypot(13.25 - 10.55, apron_z_at(10.55) - apron_z_at(13.25))
    for side in (-1.0, 1.0):
        add_box(bm_rib_dk,    (x_rm, side * 1.18, z_rm + 0.006), (len_r, 0.14, 0.014), rot_ramp)
        add_box(bm_amber_led, (x_rm, side * 1.18, z_rm + 0.012), (len_r - 0.12, 0.065, 0.010), rot_ramp)
        add_box(bm_rib_dk,    (x_rm, side * 4.25, z_rm + 0.006), (len_r, 0.12, 0.012), rot_ramp)
        add_box(bm_cyan_led,  (x_rm, side * 4.25, z_rm + 0.012), (len_r - 0.12, 0.055, 0.010), rot_ramp)
    for gx in np.arange(10.75, 13.15, 0.40):
        gz = apron_z_at(float(gx))
        add_box(bm_crane_st, (float(gx), 0.0, gz + 0.006), (0.14, 1.70, 0.012), rot_ramp)

    # Flush Perimeter Launch-Pad Threshold Beacons across +X takeoff threshold (`X = 10.72` and `X = 13.10`)!
    for tx, led_bm in ((10.72, bm_amber_led), (13.10, bm_cyan_led)):
        tz = apron_z_at(tx)
        for ty in (-7.60, -5.20, -2.60, 2.60, 5.20, 7.60):
            add_box(bm_rib_dk, (tx, ty, tz + 0.008), (0.34, 0.48, 0.022))
            add_box(led_bm,    (tx, ty, tz + 0.018), (0.20, 0.34, 0.014))

    # =========================================================================
    # 6. RECESSED +Y CRYO-PROPELLANT (LOX / CH4) MANIFOLD TANKS & DIAGNOSTICS
    #    Cleanly housed inside the +Y alcove (`Y in [8.85, 11.35]`), zero launch-floor clutter!
    # =========================================================================
    # Twin vertical insulated cryo storage tanks at X = -6.60, -4.60, Y = +10.20!
    for tx, col_ring in ((-6.60, bm_amber_led), (-4.60, bm_cyan_led)):
        ty = 10.20
        # Heavy dark titanium cradle plinth & 4 vertical support legs
        add_cylinder(bm_rib_dk, (tx, ty, FLOOR_Z), (tx, ty, FLOOR_Z + 0.24), 0.78, segs=16)
        # Main insulated cryo vessel body + spherical top cap (`Z = 0.55 .. 3.15 m`)
        add_cylinder(bm_cryo_w, (tx, ty, FLOOR_Z + 0.26), (tx, ty, FLOOR_Z + 2.38), 0.66, segs=18)
        # Clean hemispherical cryo dome cap (closed manifold)
        cap_rings = []
        for phi in np.linspace(0.0, 0.5 * math.pi - 0.08, 6):
            cp, sp = math.cos(phi), math.sin(phi)
            cap_rings.append([
                bm_cryo_w.verts.new((tx + 0.66 * cp * math.cos(math.tau * k / 18),
                                     ty + 0.66 * cp * math.sin(math.tau * k / 18),
                                     FLOOR_Z + 2.38 + 0.46 * sp))
                for k in range(18)
            ])
        for r0, r1 in zip(cap_rings, cap_rings[1:]):
            sj.connect(bm_cryo_w, r0, r1, loop=True)
        top_cv = bm_cryo_w.verts.new((tx, ty, FLOOR_Z + 2.84))
        for k in range(18):
            bm_cryo_w.faces.new((cap_rings[-1][k], cap_rings[-1][(k + 1) % 18], top_cv))
        bm_cryo_w.faces.new(list(reversed(cap_rings[0])))
        # Clamped brushed-steel retaining bands & illuminated cryo status ring!
        for rz in (FLOOR_Z + 0.72, FLOOR_Z + 1.95):
            add_cylinder(bm_crane_st, (tx, ty, rz - 0.05), (tx, ty, rz + 0.05), 0.695, segs=18)
        add_cylinder(col_ring, (tx, ty, FLOOR_Z + 2.20), (tx, ty, FLOOR_Z + 2.26), 0.685, segs=18)
    # Horizontal cryo umbilical manifold header linking both tanks & wall valves
    add_cylinder(bm_crane_st, (-6.60, 10.20, FLOOR_Z + 2.95), (-4.60, 10.20, FLOOR_Z + 2.95), 0.09, segs=10)
    add_cylinder(bm_crane_st, (-6.60, 10.20, FLOOR_Z + 1.45), (-3.20, 11.20, FLOOR_Z + 1.45), 0.075, segs=10)
    add_cylinder(bm_rib_dk,   (-3.20, 11.20, FLOOR_Z),        (-3.20, 11.20, FLOOR_Z + 2.60), 0.14, segs=10)

    # Flush Industrial Service & Diagnostic Wall Panels (`service_panel` role=21, `control_panel` role=22)
    # + Twin Glowing Cyan Launch Telemetry Displays (`control_screen` role=20) on Rear -X Bulkhead!
    uv_scr = bm_scr.loops.layers.uv.get("UVMap") or bm_scr.loops.layers.uv.new("UVMap")
    for sy in (-5.60, -2.60, 2.60, 5.60):
        add_box(bm_serv, (BAY_X_REAR + 0.14, sy, FLOOR_Z + 1.45), (0.16, 1.15, 1.35))
        add_cylinder(bm_crane_st, (BAY_X_REAR + 0.16, sy - 0.18, FLOOR_Z + 2.12), (BAY_X_REAR + 0.16, sy - 0.18, 4.55), 0.03, segs=8)
        add_cylinder(bm_crane_st, (BAY_X_REAR + 0.16, sy + 0.18, FLOOR_Z + 2.12), (BAY_X_REAR + 0.16, sy + 0.18, 4.55), 0.03, segs=8)
    for dy in (-4.10, 4.10):
        # Rear bulkhead glowing launch telemetry screen facing +X into the bay!
        add_box(bm_rib_dk, (BAY_X_REAR + 0.12, dy, FLOOR_Z + 2.45), (0.12, 2.30, 1.28))
        add_box(bm_ctrl,   (BAY_X_REAR + 0.14, dy, FLOOR_Z + 1.25), (0.14, 1.10, 0.72))
        q_pts = [
            Vector((BAY_X_REAR + 0.19, dy - 1.06, FLOOR_Z + 1.90)),
            Vector((BAY_X_REAR + 0.19, dy + 1.06, FLOOR_Z + 1.90)),
            Vector((BAY_X_REAR + 0.19, dy + 1.06, FLOOR_Z + 3.00)),
            Vector((BAY_X_REAR + 0.19, dy - 1.06, FLOOR_Z + 3.00)),
        ]
        f = bm_scr.faces.new([bm_scr.verts.new(p) for p in q_pts])
        f.normal_update()
        if f.normal.x < 0.0:
            f.normal_flip()
        for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            loop[uv_scr].uv = uv

    # NOTE: Do NOT call recalc_face_normals on single-sided `bm_liner` or `bm_scr` (already explicitly oriented inward!)
    bm_liner.normal_update()
    bm_scr.normal_update()
    for b in (bm_rib_dk, bm_blast_door, bm_crane_y, bm_crane_st, bm_cryo_w,
              bm_cool_led, bm_amber_led, bm_cyan_led, bm_serv, bm_ctrl):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("bay_cleanroom_liner",    bm_liner,      mats["cleanroom_wall"], smooth=True, sharp_deg=35.0, uv_scale=0.30),
        hst.link_mesh("bay_interior_ribs",      bm_rib_dk,     mats["dark_steel"],     smooth=True, sharp_deg=32.0, uv_scale=0.50),
        hst.link_mesh("blast_door_assembly",    bm_blast_door, mats["titanium_rib"],   smooth=True, sharp_deg=30.0, uv_scale=0.40),
        hst.link_mesh("gantry_crane_yellow",    bm_crane_y,    mats["safety_yellow"],  smooth=True, sharp_deg=32.0, uv_scale=0.55),
        hst.link_mesh("bay_satin_hardware",     bm_crane_st,   mats["satin_steel"],    smooth=True, sharp_deg=32.0, uv_scale=0.75),
        hst.link_mesh("cryo_manifold_tanks",    bm_cryo_w,     mats["cryo_white"],     smooth=True, sharp_deg=38.0, uv_scale=0.45),
        hst.link_mesh("bay_cool_leds",          bm_cool_led,   mats["cool_led"],       smooth=False, uv_scale=1.0),
        hst.link_mesh("bay_amber_leds",         bm_amber_led,  mats["amber_led"],      smooth=False, uv_scale=1.0),
        hst.link_mesh("bay_cyan_leds",          bm_cyan_led,   mats["cyan_led"],       smooth=False, uv_scale=1.0),
        hst.link_mesh("bay_service_panels",     bm_serv,       mats["service_panel"],  smooth=False, uv_scale=0.90),
        hst.link_mesh("bay_control_panels",     bm_ctrl,       mats["control_panel"],  smooth=False, uv_scale=0.90),
        hst.link_mesh("bay_telemetry_screens",  bm_scr,        mats["screen"],         smooth=False, auto_uv=False),
    ]


# ---------------------------------------------------------------------------
# Stage 3: Pressurized Glazed Flight-Launch Control Room, TRUE 2-Door EVA SAS
#          Chamber, Tactical Aerospace Consoles & 4 Interactive CITYDOR1 Doors!
# ---------------------------------------------------------------------------
def build_control_room_and_doors(mats, out_dir: Path):
    """Build -Y glazed Flight-Launch Control Room (`X in [-8.0, +5.15]`), enclosed 2.30 m deep
    2-door Pressurized EVA SAS Chamber (`X in [+5.15, +8.05], Y in [-11.02, -8.72]`), strictly
    planar `arch_glass` windows, recessed linear aerospace lighting, tactical flight consoles,
    and 4 interactive `CITYDOR1` sliding armored doors."""
    bm_wall = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_steel = bmesh.new()
    bm_oak = bmesh.new()
    bm_cryo = bmesh.new()
    bm_led = bmesh.new()
    bm_cool = bmesh.new()
    bm_cyan = bmesh.new()
    bm_ctrl = bmesh.new()
    bm_scr = bmesh.new()
    door_records = []

    def add_planar_window(p0_xy, p1_xy, z_lo: float, z_hi: float, frame_d: float = 0.24):
        """Strictly planar glass window (0.000 mm warp!) with sleek flush titanium perimeter mullions."""
        p0 = Vector((p0_xy[0], p0_xy[1], 0.0))
        p1 = Vector((p1_xy[0], p1_xy[1], 0.0))
        chord = p1 - p0
        w = chord.length
        u = chord.normalized()
        yaw = math.atan2(u.y, u.x)
        rot = Matrix.Rotation(yaw, 4, "Z")
        mid_xy = 0.5 * (p0 + p1)
        h = z_hi - z_lo
        zm = 0.5 * (z_lo + z_hi)
        fw = 0.065  # sleek 6.5 cm aerospace mullion face width (flush with wall thickness!)
        # Vertical left & right slim mullions
        add_box(bm_frame, p0 + u * (0.5 * fw) + Z_AXIS * zm, (fw, frame_d, h), rot)
        add_box(bm_frame, p1 - u * (0.5 * fw) + Z_AXIS * zm, (fw, frame_d, h), rot)
        # Bottom sill & top head slim rails
        add_box(bm_frame, mid_xy + Z_AXIS * (z_lo + 0.5 * fw), (w, frame_d, fw), rot)
        add_box(bm_frame, mid_xy + Z_AXIS * (z_hi - 0.5 * fw), (w, frame_d, fw), rot)
        g0 = p0 + u * (fw - 0.008)
        g1 = p1 - u * (fw - 0.008)
        bm_glass.faces.new((
            bm_glass.verts.new(g0 + Z_AXIS * (z_lo + fw - 0.008)),
            bm_glass.verts.new(g1 + Z_AXIS * (z_lo + fw - 0.008)),
            bm_glass.verts.new(g1 + Z_AXIS * (z_hi - fw + 0.008)),
            bm_glass.verts.new(g0 + Z_AXIS * (z_hi - fw + 0.008)),
        ))

    def build_armored_bulkhead_door_bms(p0: Vector, p1: Vector, z_bot: float, z_top: float,
                                        out_n: Vector, track_offset: float, with_wheel: bool = True,
                                        glass_style: bool = False):
        """Build crisp Direction-B armored sliding door leaf in world space."""
        bm_df = bmesh.new()  # dark_steel frame / armor body
        bm_dr = bmesh.new()  # titanium_rib raised armor plate
        bm_dg = bmesh.new()  # arch_glass viewport
        bm_ds = bmesh.new()  # satin_steel wheel-lock / pull handles
        bm_dy = bmesh.new()  # safety_yellow edge accent

        chord = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
        width = chord.length
        u = chord.normalized()
        n = Vector((out_n.x, out_n.y, 0.0)).normalized()
        h = max(0.8, z_top - z_bot)
        mid_xy = 0.5 * (Vector((p0.x, p0.y, 0.0)) + Vector((p1.x, p1.y, 0.0))) + n * track_offset
        yaw = math.atan2(u.y, u.x)
        rot = Matrix.Rotation(yaw, 4, "Z")

        thick = 0.11 if not glass_style else 0.065
        if glass_style:
            # Sleek pressurized titanium + panoramic clear glass sliding door (`control_bay_door`)!
            stile_w, rail_b, rail_t = 0.14, 0.42, 0.16
            add_box(bm_df, mid_xy + Z_AXIS * (z_bot + 0.5 * rail_b), (width, thick, rail_b), rot)
            add_box(bm_df, mid_xy + Z_AXIS * (z_top - 0.5 * rail_t), (width, thick, rail_t), rot)
            add_box(bm_df, mid_xy - u * (0.5 * width - 0.5 * stile_w) + Z_AXIS * (z_bot + 0.5 * h), (stile_w, thick, h), rot)
            add_box(bm_df, mid_xy + u * (0.5 * width - 0.5 * stile_w) + Z_AXIS * (z_bot + 0.5 * h), (stile_w, thick, h), rot)
            add_box(bm_dy, mid_xy + Z_AXIS * (z_bot + rail_b + 0.025), (width - 0.06, thick + 0.012, 0.04), rot)
            g0 = mid_xy - u * (0.5 * width - stile_w + 0.01)
            g1 = mid_xy + u * (0.5 * width - stile_w + 0.01)
            bm_dg.faces.new((
                bm_dg.verts.new(g0 + Z_AXIS * (z_bot + rail_b - 0.01)),
                bm_dg.verts.new(g1 + Z_AXIS * (z_bot + rail_b - 0.01)),
                bm_dg.verts.new(g1 + Z_AXIS * (z_top - rail_t + 0.01)),
                bm_dg.verts.new(g0 + Z_AXIS * (z_top - rail_t + 0.01)),
            ))
            # Brushed steel vertical pull handles on BOTH faces at 1:1 adult height (1.05 m above floor)
            hp = mid_xy - u * (0.5 * width - 0.24)
            for sgn in (-1.0, 1.0):
                off = n * (sgn * (0.5 * thick + 0.045))
                add_cylinder(bm_ds, hp + off + Z_AXIS * (z_bot + 0.78), hp + off + Z_AXIS * (z_bot + 1.32), 0.016, segs=10)
                for dz in (0.84, 1.26):
                    add_cylinder(bm_ds, hp + n * (sgn * 0.5 * thick) + Z_AXIS * (z_bot + dz), hp + off + Z_AXIS * (z_bot + dz), 0.012, segs=8)
        else:
            # Heavy Direction-B Armored Bulkhead Airlock Hatch (`personnel_airlock` & `rear_service_hatch`)!
            # Solid dark-steel perimeter frame + chamfered titanium inner armor panel + vision slit + central wheel lock!
            add_box(bm_df, mid_xy + Z_AXIS * (z_bot + 0.5 * h), (width, thick, h), rot)
            add_chamfer_block(bm_dr, mid_xy + Z_AXIS * (z_bot + 0.5 * h), (width - 0.22, thick + 0.03, h - 0.22), bevel=0.04, rot=rot)
            # Subtle horizontal safety-yellow stripe at lower bulkhead
            add_box(bm_dy, mid_xy + Z_AXIS * (z_bot + 0.22), (width - 0.16, thick + 0.04, 0.07), rot)
            # Diagonal stiffening ribs radiating from center lock boss (matching b2_hangar-clean.png hatch!)
            for ang in (45.0, -45.0):
                r_diag = rot @ Matrix.Rotation(math.radians(ang), 4, "Y")
                add_box(bm_df, mid_xy + Z_AXIS * (z_bot + 0.50 * h), (width * 0.72, thick + 0.048, 0.08), r_diag)
            # Small upper armored vision slit (`arch_glass` framed cleanly in titanium)
            vz0, vz1 = z_bot + h - 0.62, z_bot + h - 0.28
            add_box(bm_df, mid_xy + Z_AXIS * (0.5 * (vz0 + vz1)), (0.76, thick + 0.055, 0.42), rot)
            g0 = mid_xy - u * 0.34
            g1 = mid_xy + u * 0.34
            for sgn in (-1.0, 1.0):
                goff = n * (sgn * (0.5 * thick + 0.022))
                verts = [
                    bm_dg.verts.new(g0 + goff + Z_AXIS * vz0),
                    bm_dg.verts.new(g1 + goff + Z_AXIS * vz0),
                    bm_dg.verts.new(g1 + goff + Z_AXIS * vz1),
                    bm_dg.verts.new(g0 + goff + Z_AXIS * vz1),
                ]
                if sgn < 0:
                    verts.reverse()
                bm_dg.faces.new(verts)
            # Iconic Circular Wheel-Lock Bulkhead Latch on BOTH faces (`Z = z_bot + 1.12 m`)!
            if with_wheel:
                wc = mid_xy + Z_AXIS * (z_bot + 1.12)
                for sgn in (-1.0, 1.0):
                    w_base = wc + n * (sgn * (0.5 * thick + 0.02))
                    w_top = wc + n * (sgn * (0.5 * thick + 0.10))
                    add_cylinder(bm_ds, w_base, w_top, 0.11, segs=12)
                    # Octagonal wheel rim + 4 spokes
                    rim_r = 0.30
                    rim_pts = [
                        w_top + u * (rim_r * math.cos(math.tau * k / 12)) + Z_AXIS * (rim_r * math.sin(math.tau * k / 12))
                        for k in range(12)
                    ]
                    for a_p, b_p in zip(rim_pts, rim_pts[1:] + [rim_pts[0]]):
                        add_cylinder(bm_ds, a_p, b_p, 0.024, segs=8)
                    for k in range(4):
                        ang = math.radians(45.0 + k * 90.0)
                        sp = w_top + u * (rim_r * math.cos(ang)) + Z_AXIS * (rim_r * math.sin(ang))
                        add_cylinder(bm_ds, w_top, sp, 0.018, segs=8)

        for b in (bm_df, bm_dr, bm_dg, bm_ds, bm_dy):
            bmesh.ops.recalc_face_normals(b, faces=b.faces)
        return bm_df, bm_dr, bm_dg, bm_ds, bm_dy

    def export_sliding_door(door_id, p0, p1, z_bot, z_top, out_n, slide_vec, track_offset,
                            with_wheel=True, glass_style=False):
        bm_df, bm_dr, bm_dg, bm_ds, bm_dy = build_armored_bulkhead_door_bms(
            p0, p1, z_bot, z_top, out_n, track_offset, with_wheel=with_wheel, glass_style=glass_style,
        )
        piv = Vector((p0.x, p0.y, z_bot))
        u_bay = (p1 - p0).normalized()
        yaw_bay = math.atan2(u_bay.y, u_bay.x)
        glb_p, glb_sha = interactive_doors.export_door_glb(
            out_dir, door_id,
            [
                ("frame",  bm_df, mats["dark_steel"],    False, 32.0, 0.8),
                ("armor",  bm_dr, mats["titanium_rib"],  True,  32.0, 0.5),
                ("glass",  bm_dg, mats["glass"],         False, 32.0, 0.5),
                ("steel",  bm_ds, mats["satin_steel"],   True,  32.0, 1.0),
                ("yellow", bm_dy, mats["safety_yellow"], False, 32.0, 0.8),
            ],
            pivot=piv, closed_yaw_rad=yaw_bay, link_mesh_fn=hst.link_mesh,
        )
        door_records.append({
            "id": door_id, "glb": str(glb_p), "glb_sha256": glb_sha,
            "kind": "sliding", "initial_open": False,
            "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "closed_yaw_deg": round(math.degrees(yaw_bay), 3),
            "swing_deg": 0.0,
            "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
            "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
            "z_range": [round(z_bot, 3), round(z_top, 3)],
            "interact_radius": 2.8, "sky_vis": 0.68, "warm_lamp": 0.45, "ao": 0.88,
        })
        # Flush brushed steel doorway threshold strip
        hst.add_beam(bm_steel, p0 + Z_AXIS * (z_bot + 0.006), p1 + Z_AXIS * (z_bot + 0.006), 0.16, 0.010, up=out_n)

    # =========================================================================
    # 1. 4 RECESSED CHAMFERED EXTERIOR OBSERVATION WINDOWS ALONG -Y (`Y = -11.58`)
    #    Strictly planar `arch_glass` (0.000 mm warp!), glowing warmly from Control Room!
    # =========================================================================
    for wx in CTRL_WIN_XS:
        xa, xb = wx - 0.5 * CTRL_WIN_W, wx + 0.5 * CTRL_WIN_W
        add_planar_window((xa, -11.60), (xb, -11.60), CTRL_WIN_Z0, CTRL_WIN_Z1, frame_d=0.26)
        # Exterior protruding chamfered titanium hood surround (strictly outside Y <= -11.64, never pokes inside!)
        add_chamfer_block(bm_frame, (wx, -11.76, CTRL_WIN_Z1 + 0.05), (CTRL_WIN_W + 0.22, 0.16, 0.11), bevel=0.025)
        add_chamfer_block(bm_frame, (wx, -11.76, CTRL_WIN_Z0 - 0.05), (CTRL_WIN_W + 0.22, 0.16, 0.11), bevel=0.025)
        # Warm amber recessed window-head wash strip inside each exterior observation bay!
        add_box(bm_led, (wx, -11.50, CTRL_WIN_Z1 - 0.04), (CTRL_WIN_W - 0.24, 0.04, 0.035))

    # =========================================================================
    # 2. CONTROL ROOM / LAUNCH BAY DIVIDING WALL (`Y = -8.72 .. -8.50`)
    #    Panoramic Planar Observation Windows (`X in [-7.50, +1.50]`, `[+3.70, +4.95]`,
    #    plus SAS bay porthole `[+5.55, +7.35]`) + Armored Pressure Door `control_bay_door`!
    # =========================================================================
    div_y = -8.61
    # Lower dado wall (Z = 0.31..1.16) on left of door (-8.00..+1.80) and right of door (+3.40..+8.05)
    add_box(bm_wall, (-3.10, div_y, 0.5 * (FLOOR_Z + 1.16)), (9.80, 0.22, 1.16 - FLOOR_Z))
    add_box(bm_wall, ( 5.725, div_y, 0.5 * (FLOOR_Z + 1.16)), (4.65, 0.22, 1.16 - FLOOR_Z))
    # Continuous upper lintel above windows & door (`Z = 2.69..3.60`)
    add_box(bm_wall, ( 0.025, div_y, 0.5 * (2.69 + CTRL_CEIL_Z)), (16.05, 0.22, CTRL_CEIL_Z - 2.69))
    # End jamb piers, door jamb piers, and SAS bulkhead pier at X = 5.15
    for px0, px1 in ((-8.00, -7.50), (1.50, 1.80), (3.40, 3.70), (4.95, 5.55), (7.35, 8.05)):
        add_box(bm_wall, (0.5 * (px0 + px1), div_y, 0.5 * (1.16 + 2.69)), (px1 - px0, 0.22, 2.69 - 1.16))
    # 4 Panoramic strictly-planar bay-observation glass bays west of door (`X = -7.50 .. +1.50`)
    bay_win_xs = np.linspace(-7.50, 1.50, 5)
    for xa, xb in zip(bay_win_xs[:-1], bay_win_xs[1:]):
        add_planar_window((float(xa), div_y), (float(xb), div_y), 1.16, 2.69, frame_d=0.22)
    # 1 Bay-observation window east of `control_bay_door` (`X = +3.70..+4.95`) + 1 SAS bay observation window (`X = +5.55..+7.35`)!
    add_planar_window((3.70, div_y), (4.95, div_y), 1.16, 2.69, frame_d=0.22)
    add_planar_window((5.55, div_y), (7.35, div_y), 1.32, 2.58, frame_d=0.22)
    # Lower dado fill under raised SAS bay window (`Z = 1.16..1.32`) and header (`Z = 2.58..2.69`)
    add_box(bm_wall, (6.45, div_y, 1.24), (1.80, 0.22, 0.16))
    add_box(bm_wall, (6.45, div_y, 2.635), (1.80, 0.22, 0.11))

    # Control Room + Enclosed EVA SAS spotless light-steel ceiling & end walls
    add_box(bm_wall, (-1.425, -10.10, CTRL_CEIL_Z - 0.02), (13.15, 2.80, 0.05))
    add_box(bm_wall, ( 6.60,  -9.87, CTRL_CEIL_Z - 0.02), ( 2.95, 2.38, 0.05))
    add_box(bm_wall, (-7.96, -10.10, 0.5 * (FLOOR_Z + CTRL_CEIL_Z)), (0.06, 2.76, CTRL_CEIL_Z - FLOOR_Z))
    add_box(bm_wall, ( 8.02,  -9.87, 0.5 * (FLOOR_Z + CTRL_CEIL_Z)), (0.06, 2.30, CTRL_CEIL_Z - FLOOR_Z))

    # =========================================================================
    # 2b. TRUE SEALED 2-DOOR PRESSURIZED EVA SAS BULKHEAD (`X = CTRL_X_SAS = 5.15 m`)
    #     Completely isolates Control Room (`X < 5.05`) from EVA SAS (`X > 5.25`)!
    #     Doorway opening ONLY at `personnel_airlock_inner` (`Y in [-10.22, -8.78], Z in [0.31, 2.67]`)!
    # =========================================================================
    # Solid south partition stub (`Y = -11.55..-10.22`, houses inner sliding door pocket cleanly inside wall!)
    add_box(bm_wall,  (CTRL_X_SAS, -10.885, 0.5 * (FLOOR_Z + CTRL_CEIL_Z)), (0.20, 1.33, CTRL_CEIL_Z - FLOOR_Z))
    # Header bulkhead above `personnel_airlock_inner` (`Y = -10.22..-8.72, Z = 2.67..3.58`)
    add_box(bm_wall,  (CTRL_X_SAS,  -9.470, 0.5 * (2.67 + CTRL_CEIL_Z)),    (0.20, 1.50, CTRL_CEIL_Z - 2.67))
    # Heavy titanium pressure frame around `personnel_airlock_inner` + glowing cyan/amber interlock status strips!
    add_box(bm_frame, (CTRL_X_SAS, -10.25, 0.5 * (FLOOR_Z + 2.69)), (0.26, 0.08, 2.38))
    add_box(bm_frame, (CTRL_X_SAS,  -8.76, 0.5 * (FLOOR_Z + 2.69)), (0.26, 0.08, 2.38))
    add_box(bm_frame, (CTRL_X_SAS,  -9.50, 2.71),                   (0.26, 1.56, 0.10))
    for sx_s in (CTRL_X_SAS - 0.13, CTRL_X_SAS + 0.13):
        add_box(bm_cyan, (sx_s, -9.50, 2.86), (0.04, 1.10, 0.07))
        add_box(bm_led,  (sx_s, -9.50, 2.76), (0.04, 1.10, 0.04))

    # =========================================================================
    # 2c. EVA SAS CHAMBER INTERIOR HARDWARE (`X in [5.25, 8.02], Y in [-10.95, -8.72]`, 2.30 m DEEP!)
    #     - Flush grated regolith dust-trap floor (`Z = 0.310 m`, 100% walkable!)
    #     - Twin recessed EVA suit lockers along East wall (`X = 7.55..8.00`)
    #     - O2 equalization manifold + glowing pressure-cycle telemetry panel (`X = 5.32, Y = -10.62`)
    #     - Overhead octagonal air-shower decon ring with dual-tone interlock LEDs!
    # =========================================================================
    # 1. Flush Grated Dust-Trap Floor (`X in [5.52, 7.50], Y in [-10.72, -8.92]`)
    add_box(bm_frame, (6.51, -9.82, FLOOR_Z - 0.004), (1.98, 1.80, 0.010))
    for gx in np.arange(5.60, 7.45, 0.16):
        add_box(bm_steel, (float(gx), -9.82, FLOOR_Z + 0.003), (0.055, 1.70, 0.008))
    for gy in (-10.68, -9.82, -8.96):
        add_box(bm_steel, (6.51, gy, FLOOR_Z + 0.004), (1.92, 0.06, 0.008))

    # 2. Twin Open-Front Recessed EVA Suit Lockers along East SAS wall (`X = 7.54..8.00`)
    #    Built as a true open-front dark-titanium cubby cabinet (back liner at X = 7.96, open front at X = 7.54)
    #    so helmets, gold visors, PLSS packs, twin O2 cylinders & boots are 100% visible!
    #    Strictly clear of walk path (`X = 6.67` -> 0.87 m clear!).
    add_box(bm_wall,  (7.96, -9.82, FLOOR_Z + 1.18), (0.04, 1.82, 2.26))  # Recessed light-steel back liner
    for sy_div in (-10.72, -9.82, -8.92):
        add_box(bm_frame, (7.76, sy_div, FLOOR_Z + 1.18), (0.44, 0.08, 2.36))  # Left, center divider & right walls
    add_box(bm_frame, (7.76, -9.82, FLOOR_Z + 2.32), (0.44, 1.88, 0.08))       # Top header cap
    add_box(bm_frame, (7.76, -9.82, FLOOR_Z + 0.06), (0.44, 1.88, 0.12))       # Bottom plinth / boot tray
    for ly in (-10.27, -9.37):
        # Upper helmet shelf + brushed-steel hanger bar inside open cubby (`X = 7.54..7.94`)
        add_box(bm_frame,      (7.74, ly, FLOOR_Z + 1.78), (0.40, 0.82, 0.035))
        add_cylinder(bm_steel, (7.74, ly - 0.39, FLOOR_Z + 1.66), (7.74, ly + 0.39, FLOOR_Z + 1.66), 0.018, segs=8)
        # Sculpted EVA Helmet (dark neck ring + white pressure shell + gold/amber visor facing -X into SAS!)
        add_cylinder(bm_frame, (7.74, ly, FLOOR_Z + 1.80), (7.74, ly, FLOOR_Z + 1.84), 0.158, segs=12)
        add_cylinder(bm_cryo,  (7.74, ly, FLOOR_Z + 1.84), (7.74, ly, FLOOR_Z + 2.09), 0.146, segs=12)
        add_cylinder(bm_cryo,  (7.74, ly, FLOOR_Z + 2.09), (7.74, ly, FLOOR_Z + 2.15), 0.114, segs=12)
        add_box(bm_led,        (7.605, ly, FLOOR_Z + 1.96), (0.055, 0.19, 0.12))
        # Rigid PLSS life-support backpack + chest harness + DCM telemetry box + twin satin O2 cylinders!
        add_chamfer_block(bm_cryo,  (7.83, ly, FLOOR_Z + 1.18), (0.16, 0.44, 0.68), bevel=0.025)
        add_chamfer_block(bm_cryo,  (7.72, ly, FLOOR_Z + 1.32), (0.14, 0.48, 0.34), bevel=0.025)
        add_box(bm_frame,           (7.63, ly, FLOOR_Z + 1.32), (0.06, 0.22, 0.16))
        add_box(bm_cyan,            (7.596, ly, FLOOR_Z + 1.36), (0.014, 0.10, 0.03))
        for cy_o in (-0.15, 0.15):
            add_cylinder(bm_steel, (7.74, ly + cy_o, FLOOR_Z + 0.88), (7.74, ly + cy_o, FLOOR_Z + 1.52), 0.055, segs=10)
            add_cylinder(bm_frame, (7.74, ly + cy_o, FLOOR_Z + 1.52), (7.74, ly + cy_o, FLOOR_Z + 1.58), 0.036, segs=8)
            # Paired lunar EVA boots resting neatly on bottom boot tray (`Z = FLOOR_Z + 0.12..0.44`)
            add_box(bm_frame, (7.70, ly + cy_o, FLOOR_Z + 0.16), (0.28, 0.13, 0.08))
            add_cylinder(bm_cryo, (7.75, ly + cy_o, FLOOR_Z + 0.20), (7.75, ly + cy_o, FLOOR_Z + 0.44), 0.062, segs=10)
        # Crisp cyan locker bay status indicator strip on front top header fascia
        add_box(bm_cyan, (7.535, ly, FLOOR_Z + 2.32), (0.03, 0.44, 0.035))

    # 3. O2 Pressure Equalization Manifold & Glowing Cycle Control Panel (`X = 5.32, Y = -10.56`)
    uv_scr = bm_scr.loops.layers.uv.get("UVMap") or bm_scr.loops.layers.uv.new("UVMap")
    add_box(bm_frame, (5.34, -10.56, FLOOR_Z + 1.35), (0.16, 0.62, 1.18))
    add_box(bm_ctrl,  (5.43, -10.56, FLOOR_Z + 1.05), (0.04, 0.46, 0.36))
    # Glowing cyan pressure cycle telemetry screen facing strictly +X into the EVA SAS chamber!
    sas_scr_pts = [
        Vector((5.43, -10.76, FLOOR_Z + 1.32)),
        Vector((5.43, -10.36, FLOOR_Z + 1.32)),
        Vector((5.43, -10.36, FLOOR_Z + 1.72)),
        Vector((5.43, -10.76, FLOOR_Z + 1.72)),
    ]
    f_ss = bm_scr.faces.new([bm_scr.verts.new(p) for p in sas_scr_pts])
    f_ss.normal_update()
    if f_ss.normal.x < 0.0:
        f_ss.normal_flip()
    for loop, uv in zip(f_ss.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[uv_scr].uv = uv
    # Twin rigid vertical O2/N2 equalization manifold pipes + pressure collars rising to air-shower ring
    for py_m in (-10.82, -10.32):
        add_cylinder(bm_steel, (5.34, py_m, FLOOR_Z + 0.15), (5.34, py_m, CTRL_CEIL_Z - 0.10), 0.042, segs=10)
        for pz_m in (1.15, 2.25):
            add_cylinder(bm_frame, (5.34, py_m, pz_m - 0.04), (5.34, py_m, pz_m + 0.04), 0.064, segs=10)

    # 4. Overhead Octagonal Air-Shower Decon Ring & Dual-Tone Interlock Lights (`X = 6.62, Y = -9.82, Z = 3.48 m`)
    ring_c = Vector((6.62, -9.82, CTRL_CEIL_Z - 0.10))
    ring_r = 0.72
    oct_pts = [ring_c + Vector((ring_r * math.cos(math.tau * k / 8), ring_r * math.sin(math.tau * k / 8), 0.0)) for k in range(8)]
    for a_p, b_p in zip(oct_pts, oct_pts[1:] + [oct_pts[0]]):
        add_cylinder(bm_steel, a_p, b_p, 0.042, segs=8)
        add_cylinder(bm_cyan,  a_p - Z_AXIS * 0.045, b_p - Z_AXIS * 0.045, 0.020, segs=8)
    # Recessed SAS ceiling perimeter cool-white light bars
    for sy_l in (-10.55, -9.05):
        add_box(bm_cool, (6.62, sy_l, CTRL_CEIL_Z - 0.05), (1.85, 0.12, 0.03))

    # =========================================================================
    # 3. 4 INTERACTIVE `CITYDOR1` SLIDING ARMORED DOORS (`interactive_doors.py`)
    # =========================================================================
    # Door 1: `personnel_airlock_outer` (Vacuum exterior <-> EVA SAS at exact X = 6.67 m, Y = -11.02 m, 2.00 x 2.40 m!)
    al_x0 = AIRLOCK_X_CENTER - 0.5 * AIRLOCK_W  # +5.670
    al_x1 = AIRLOCK_X_CENTER + 0.5 * AIRLOCK_W  # +7.670
    export_sliding_door(
        "personnel_airlock_outer",
        Vector((al_x0, AIRLOCK_Y, 0.0)), Vector((al_x1, AIRLOCK_Y, 0.0)),
        FLOOR_Z, FLOOR_Z + AIRLOCK_H,
        Vector((0.0, -1.0, 0.0)), Vector((1.90, 0.0, 0.0)),
        track_offset=0.06, with_wheel=True, glass_style=False,
    )

    # Door 2: `personnel_airlock_inner` (EVA SAS Chamber <-> Pressurized Control Room at X = 5.15 m, Y = -10.22..-8.78, 1.44 x 2.36 m!)
    # Slides cleanly -1.36 m along -Y into the solid south wall pocket (`Y = -11.58..-10.22`)!
    export_sliding_door(
        "personnel_airlock_inner",
        Vector((CTRL_X_SAS, -8.78, 0.0)), Vector((CTRL_X_SAS, -10.22, 0.0)),
        FLOOR_Z, FLOOR_Z + 2.36,
        Vector((1.0, 0.0, 0.0)), Vector((0.0, -1.36, 0.0)),
        track_offset=0.08, with_wheel=False, glass_style=True,
    )

    # Door 3: `control_bay_door` (Heavy Armored Pressure Bulkhead Door: Control Room <-> Vacuum Launch Bay!)
    # At X = 1.80..3.40, Y = -8.61, width = 1.60 m, height = 2.36 m, slides +1.52 m along +X on bay face!
    export_sliding_door(
        "control_bay_door",
        Vector((1.80, div_y, 0.0)), Vector((3.40, div_y, 0.0)),
        FLOOR_Z, FLOOR_Z + 2.36,
        Vector((0.0, 1.0, 0.0)), Vector((1.52, 0.0, 0.0)),
        track_offset=0.14, with_wheel=True, glass_style=False,
    )

    # Door 4: `rear_service_hatch` (Rear -X bulkhead at X = -11.60, Y = -0.90..+0.90, width = 1.80 m, height = 2.38 m!)
    export_sliding_door(
        "rear_service_hatch",
        Vector((-11.60, -0.90, 0.0)), Vector((-11.60, 0.90, 0.0)),
        FLOOR_Z, FLOOR_Z + 2.38,
        Vector((-1.0, 0.0, 0.0)), Vector((0.0, 1.72, 0.0)),
        track_offset=0.12, with_wheel=True, glass_style=False,
    )

    # =========================================================================
    # 4. GLOWING TACTICAL AEROSPACE FLIGHT-LAUNCH CONSOLES & SLEEK RECESSED
    #    LINEAR CEILING LIGHT COFFERS (ZERO domestic globe lamps!)
    # =========================================================================
    for dx, dy, dyaw, dw, dd in CTRL_DESK_SPECS:
        rot = Matrix.Rotation(math.radians(dyaw), 4, "Z")
        base = Vector((dx, dy, FLOOR_Z))
        # Cantilevered dark-titanium tactical console hull + warm oak operator wrist deck (`Z = 0.74 m`)
        add_chamfer_block(bm_frame, base + rot @ Vector((0.0, -0.06, 0.36)), (dw - 0.06, dd - 0.14, 0.72), bevel=0.025, rot=rot)
        add_box(bm_oak,   base + rot @ Vector((0.0,  0.04, 0.74)), (dw, dd, 0.045), rot)
        # Glowing cyan/amber console front kick-strip (`Z = 0.14 m`) + sloped tactical switchboard (`control_panel`)!
        add_box(bm_cyan,  base + rot @ Vector((0.0,  0.26, 0.14)), (dw - 0.24, 0.03, 0.035), rot)
        add_box(bm_ctrl,  base + rot @ Vector((0.0,  0.14, 0.775)), (dw - 0.56, 0.22, 0.03), rot)
        # Triple glowing cyan launch-telemetry monitors (center wide + angled wings) visible both inside & through -Y glass!
        for mx, mw, my_o in ((-0.54, 0.46, -0.14), (0.00, 0.56, -0.18), (0.54, 0.46, -0.14)):
            mp = base + rot @ Vector((mx, my_o, 0.76))
            add_box(bm_steel, mp + Z_AXIS * 0.09, (0.045, 0.045, 0.18), rot)
            add_box(bm_frame, mp + rot @ Vector((0.0, 0.0, 0.32)), (mw + 0.05, 0.034, 0.36), rot)
            for sgn_f, y_s in ((1.0, 0.020), (-1.0, -0.020)):
                pts = [
                    mp + rot @ Vector((-0.5 * mw * sgn_f, y_s, 0.16)),
                    mp + rot @ Vector(( 0.5 * mw * sgn_f, y_s, 0.16)),
                    mp + rot @ Vector(( 0.5 * mw * sgn_f, y_s, 0.48)),
                    mp + rot @ Vector((-0.5 * mw * sgn_f, y_s, 0.48)),
                ]
                f = bm_scr.faces.new([bm_scr.verts.new(p) for p in pts])
                f.normal_update()
                want_n = rot @ Vector((0.0, sgn_f, 0.0))
                if f.normal.dot(want_n) < 0.0:
                    f.normal_flip()
                for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
                    loop[uv_scr].uv = uv

    # Overhead Suspended Tactical Launch Trajectory Master Display (`X = -2.20, Y = -8.84, Z = 2.90..3.42 m`, facing -Y!)
    add_chamfer_block(bm_frame, (-2.20, -8.80, 3.16), (3.60, 0.10, 0.56), bevel=0.02)
    ms_pts = [
        Vector((-3.90, -8.86, 2.94)),
        Vector((-0.50, -8.86, 2.94)),
        Vector((-0.50, -8.86, 3.38)),
        Vector((-3.90, -8.86, 3.38)),
    ]
    f_ms = bm_scr.faces.new([bm_scr.verts.new(p) for p in ms_pts])
    f_ms.normal_update()
    if f_ms.normal.y > 0.0:
        f_ms.normal_flip()
    for loop, uv in zip(f_ms.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[uv_scr].uv = uv

    # Sleek Recessed Aerospace Linear Ceiling Light Coffers + Acoustic Titanium Baffles (replaces domestic globe lamps!)
    for ly_c, led_bm in ((-10.72, bm_cool), (-9.38, bm_cool)):
        add_box(bm_frame, (-1.45, ly_c, CTRL_CEIL_Z - 0.05), (12.60, 0.28, 0.05))
        add_box(led_bm,   (-1.45, ly_c, CTRL_CEIL_Z - 0.075), (12.30, 0.16, 0.03))
    # Subtle warm-amber recessed perimeter valance strips along south & north Control Room ceiling edges
    add_box(bm_led, (-1.45, -11.34, CTRL_CEIL_Z - 0.08), (12.40, 0.06, 0.04))
    add_box(bm_led, (-1.45,  -8.84, CTRL_CEIL_Z - 0.08), (12.40, 0.06, 0.04))
    # Crisp dark-titanium transverse ceiling acoustic baffle ribs
    for bx_c in (-6.80, -4.40, -2.00, 0.40, 2.80, 4.65):
        add_box(bm_frame, (bx_c, -10.08, CTRL_CEIL_Z - 0.07), (0.08, 2.68, 0.10))

    bm_scr.normal_update()
    for b in (bm_wall, bm_frame, bm_glass, bm_steel, bm_oak, bm_cryo, bm_led, bm_cool, bm_cyan, bm_ctrl):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("control_room_walls",    bm_wall,  mats["cleanroom_wall"], smooth=False, uv_scale=0.35),
        hst.link_mesh("glazing_frames",        bm_frame, mats["dark_steel"],     smooth=False, uv_scale=0.90),
        hst.link_mesh("architectural_glass",   bm_glass, mats["glass"],          smooth=False, uv_scale=0.50),
        hst.link_mesh("control_steel_hardware",bm_steel, mats["satin_steel"],    smooth=True, sharp_deg=32.0, uv_scale=0.90),
        hst.link_mesh("control_console_oak",   bm_oak,   mats["control_oak"],    smooth=False, uv_scale=0.50),
        hst.link_mesh("sas_eva_gear_white",    bm_cryo,  mats["cryo_white"],     smooth=True, sharp_deg=36.0, uv_scale=0.60),
        hst.link_mesh("control_warm_leds",     bm_led,   mats["amber_led"],      smooth=False, uv_scale=1.0),
        hst.link_mesh("control_cool_leds",     bm_cool,  mats["cool_led"],       smooth=False, uv_scale=1.0),
        hst.link_mesh("control_cyan_leds",     bm_cyan,  mats["cyan_led"],       smooth=False, uv_scale=1.0),
        hst.link_mesh("control_tactile_panels",bm_ctrl,  mats["control_panel"],  smooth=False, uv_scale=0.90),
        hst.link_mesh("control_telemetry_scr", bm_scr,   mats["screen"],         smooth=False, auto_uv=False),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 4: Flush Grounded Hangar Deck, Launch Apron Ramp, Personnel Airlock Ramp,
#          Rear Service Ramp & Painted Safety-Yellow Launch Bay Grid!
# ---------------------------------------------------------------------------
def build_floors_ramps_and_markings(mats):
    """Build exact Z = 0.000 grounded floor slab (top = FLOOR_Z = 0.310 m), flush +X launch
    apron ramp, bright yellow -Y personnel airlock ramp, rear -X service ramp & bay markings."""
    bm_floor = bmesh.new()
    bm_ctrl_fl = bmesh.new()
    bm_al_ramp = bmesh.new()
    bm_stripes = bmesh.new()

    # 1. Main Hangar Launch Bay Deck + Flush +X Takeoff Apron Ramp (`hangar_apron_floor`, Z = 0.000..0.310 m!)
    #    Note: `apron` in object name tells cook.py NEVER to decimate our walkable floor/ramps!
    #    Flat at Z = 0.310 across X in [-11.55, +10.55], gentle 10.3% ramp down to Z = 0.000 at X = +13.570!
    apron_xs = [
        (BAY_X_REAR, FLOOR_Z),
        (0.00,       FLOOR_Z),
        (10.55,      FLOOR_Z),
        (12.06,      0.5 * FLOOR_Z),
        (X_MAX,      0.000),
    ]
    apron_ys = [-8.55, -4.25, 0.00, 4.25, 8.55, 11.48]

    def build_sloped_slab(bm, x_prof, ys):
        t_grid, b_grid = [], []
        for x, zt in x_prof:
            rt, rb = [], []
            for y in ys:
                # Keep outer apron ramp (`x > 10.55`) cleanly inside portal width `Y in [-8.55, +8.55]`
                yy = max(-8.55, min(8.55, y)) if x > 10.55 else y
                rt.append(bm.verts.new((x, yy, zt)))
                rb.append(bm.verts.new((x, yy, 0.0)))
            t_grid.append(rt)
            b_grid.append(rb)
        nx, ny = len(x_prof), len(ys)
        for ix in range(nx - 1):
            for iy in range(ny - 1):
                bm.faces.new((t_grid[ix][iy], t_grid[ix + 1][iy], t_grid[ix + 1][iy + 1], t_grid[ix][iy + 1]))
                bm.faces.new((b_grid[ix][iy], b_grid[ix][iy + 1], b_grid[ix + 1][iy + 1], b_grid[ix + 1][iy]))
        for iy in range(ny - 1):
            bm.faces.new((b_grid[0][iy], b_grid[0][iy + 1], t_grid[0][iy + 1], t_grid[0][iy]))
            bm.faces.new((t_grid[-1][iy], t_grid[-1][iy + 1], b_grid[-1][iy + 1], b_grid[-1][iy]))
        for ix in range(nx - 1):
            bm.faces.new((t_grid[ix][0], t_grid[ix + 1][0], b_grid[ix + 1][0], b_grid[ix][0]))
            bm.faces.new((b_grid[ix][-1], b_grid[ix + 1][-1], t_grid[ix + 1][-1], t_grid[ix][-1]))

    # Main launch bay floor + +Y cryo alcove floor (`Y in [-8.55, +11.48], X in [-11.55, +10.55]`)
    add_box(bm_floor, (-0.50, 1.465, 0.5 * FLOOR_Z), (22.10, 20.03, FLOOR_Z))
    # Flush +X launch apron ramp (`X in [+10.55, +13.570], Y in [-8.55, +8.55]`, smooth ramp Z = 0.310 -> 0.000!)
    ramp_x_prof = [(10.55, FLOOR_Z), (12.06, 0.5 * FLOOR_Z), (X_MAX, 0.000)]
    build_sloped_slab(bm_floor, ramp_x_prof, [-8.55, -4.25, 0.0, 4.25, 8.55])

    # Rear -X Service Hatch Ramp (`X in [-13.570, -11.55], Y in [-1.30, +1.30]`, Z = 0.000 -> 0.310 m!)
    rear_x_prof = [(X_MIN, 0.000), (-12.56, 0.5 * FLOOR_Z), (BAY_X_REAR, FLOOR_Z)]
    build_sloped_slab(bm_floor, rear_x_prof, [-1.30, 0.0, 1.30])

    # 2. Pressurized Flight-Launch Control Room & Enclosed 2.30 m EVA SAS Chamber Floor (`Z = 0.000..0.310 m`)
    add_box(bm_ctrl_fl, (-1.425, -10.02, 0.5 * FLOOR_Z), (13.15, 2.96, FLOOR_Z))
    add_box(bm_ctrl_fl, ( 6.60,   -9.78, 0.5 * FLOOR_Z), ( 2.95, 2.48, FLOOR_Z))

    # 3. Signature Bright Safety-Yellow Perforated Armored Personnel EVA SAS Ramp (`X = 6.67 +- 1.18 m`, `Y = -12.350..-11.020 m`)
    al_x0_r, al_x1_r = AIRLOCK_X_CENTER - 1.18, AIRLOCK_X_CENTER + 1.18
    al_y_prof = [(Y_MIN, 0.000), (0.5 * (Y_MIN + AIRLOCK_Y), 0.5 * FLOOR_Z), (AIRLOCK_Y, FLOOR_Z)]
    t_r, b_r = [], []
    for y, zt in al_y_prof:
        t_r.append([bm_al_ramp.verts.new((al_x0_r, y, zt)), bm_al_ramp.verts.new((al_x1_r, y, zt))])
        b_r.append([bm_al_ramp.verts.new((al_x0_r, y, 0.0)), bm_al_ramp.verts.new((al_x1_r, y, 0.0))])
    for iy in range(len(al_y_prof) - 1):
        bm_al_ramp.faces.new((t_r[iy][0], t_r[iy][1], t_r[iy + 1][1], t_r[iy + 1][0]))
        bm_al_ramp.faces.new((b_r[iy][0], b_r[iy + 1][0], b_r[iy + 1][1], b_r[iy][1]))
        bm_al_ramp.faces.new((t_r[iy][0], t_r[iy + 1][0], b_r[iy + 1][0], b_r[iy][0]))
        bm_al_ramp.faces.new((b_r[iy][1], b_r[iy + 1][1], t_r[iy + 1][1], t_r[iy][1]))
    bm_al_ramp.faces.new((b_r[0][0], b_r[0][1], t_r[0][1], t_r[0][0]))
    bm_al_ramp.faces.new((t_r[-1][0], t_r[-1][1], b_r[-1][1], b_r[-1][0]))

    # 4. Crisp Painted Safety-Yellow Shuttle Launch Bay Floor Grid Markings (`Z = FLOOR_Z + 0.006 m`, strictly `+Z` normals!)
    #    Directly matches the crisp yellow bay grid in b2_hangar-clean.png!
    def add_stripe(x0, y0, x1, y1, w=0.14):
        p0, p1 = Vector((x0, y0, 0.0)), Vector((x1, y1, 0.0))
        d = p1 - p0
        if d.length < 0.05:
            return
        u = d.normalized()
        n = Vector((-u.y, u.x, 0.0)) * (0.5 * w)
        z = FLOOR_Z + 0.006
        f = bm_stripes.faces.new((
            bm_stripes.verts.new(p0 - n + Z_AXIS * z),
            bm_stripes.verts.new(p0 + n + Z_AXIS * z),
            bm_stripes.verts.new(p1 + n + Z_AXIS * z),
            bm_stripes.verts.new(p1 - n + Z_AXIS * z),
        ))
        f.normal_update()
        if f.normal.z < 0.0:
            f.normal_flip()

    # Longitudinal launch pad box & alignment lanes (`X in [-9.80, +10.20]`)
    for sy, sw in ((-7.30, 0.16), (-5.50, 0.12), (-2.60, 0.14), (2.60, 0.14), (5.50, 0.12), (7.30, 0.16)):
        add_stripe(-9.80, sy, 10.20, sy, w=sw)
    # Cross-bay shuttle alignment bars
    for sx, sw in ((-9.80, 0.16), (-5.20, 0.14), (0.00, 0.16), (5.20, 0.14), (10.20, 0.22)):
        add_stripe(sx, -7.30, sx, 7.30, w=sw)
    # +Y Cryo/Tooling Alcove safety boundary stripe (`Y = +8.38 m`)
    add_stripe(-8.00, 8.38, 7.20, 8.38, w=0.16)
    # Pedestrian safety lane guiding directly to `control_bay_door` (`X in [1.70, 3.50], Y in [-8.45, -7.30]`)
    add_stripe(1.70, -8.45, 1.70, -7.30, w=0.12)
    add_stripe(3.50, -8.45, 3.50, -7.30, w=0.12)

    for b in (bm_floor, bm_ctrl_fl, bm_al_ramp):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)
    # Keep single-sided `bm_stripes` strictly +Z upward (NEVER recalc-flip downward!)
    for f in bm_stripes.faces:
        f.normal_update()
        if f.normal.z < 0.0:
            f.normal_flip()

    return [
        hst.link_mesh("hangar_apron_floor",    bm_floor,   mats["hangar_floor"],  smooth=False, uv_scale=0.35),
        hst.link_mesh("control_apron_floor",   bm_ctrl_fl, mats["control_floor"], smooth=False, uv_scale=0.45),
        hst.link_mesh("entry_step_airlock",    bm_al_ramp, mats["safety_yellow"], smooth=False, uv_scale=0.60),
        hst.link_mesh("floor_safety_markings", bm_stripes, mats["floor_yellow"],  smooth=False, uv_scale=0.50),
    ]


# ---------------------------------------------------------------------------
# Stage 5: Walkable Collision (`collision.json`) & Moon 1 `walk_spec.json`
# ---------------------------------------------------------------------------
def export_walkable_collision_and_spec(shell_obj, out_dir: Path):
    """Export clean walkable floor + gentle ramp triangles, crisp wall barriers, and
    Moon 1 `walk_spec.json` (OMITS `"instances"`, `prepend_access: false`)."""
    walk_tris, wall_tris = [], []

    def add_quad_walk(p00, p10, p11, p01):
        for tri in ((p00, p10, p11), (p00, p11, p01)):
            n = (tri[1] - tri[0]).cross(tri[2] - tri[0])
            if n.z < 0:
                tri = tri[::-1]
            walk_tris.append([[round(v, 3) for v in p] for p in tri])

    def add_wall_quad(p0, p1, z0, z1):
        a0, a1 = Vector((p0[0], p0[1], z0)), Vector((p1[0], p1[1], z0))
        b0, b1 = Vector((p0[0], p0[1], z1)), Vector((p1[0], p1[1], z1))
        for tri in ((a0, a1, b1), (a0, b1, b0)):
            wall_tris.append([[round(v, 3) for v in p] for p in tri])

    def add_mesh_tris(obj, target, nz_max=0.45, z_max_filter=4.80):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            if min(p.z for p in pts) > z_max_filter:
                continue
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length * 0.5 < 1e-4:
                continue
            n.normalize()
            if abs(n.z) > nz_max:
                continue
            target.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    # 1. Walkable Flat Floors (Z = FLOOR_Z = 0.310 m):
    #    - Main Launch Bay (`X in [-11.55, +10.55], Y in [-8.55, +8.55]`)
    add_quad_walk(Vector((-11.55, -8.55, FLOOR_Z)), Vector((10.55, -8.55, FLOOR_Z)),
                  Vector(( 10.55,  8.55, FLOOR_Z)), Vector((-11.55,  8.55, FLOOR_Z)))
    #    - +Y Cryo/Tooling Alcove walkable border (`X in [-8.0, +7.2], Y in [+8.55, +11.40]`)
    add_quad_walk(Vector((-8.00, 8.55, FLOOR_Z)), Vector((7.20, 8.55, FLOOR_Z)),
                  Vector(( 7.20, 11.40, FLOOR_Z)), Vector((-8.00, 11.40, FLOOR_Z)))
    #    - Flight-Launch Control Room (`X in [-8.00, +5.15], Y in [-11.48, -8.55]`)
    add_quad_walk(Vector((-8.00, -11.48, FLOOR_Z)), Vector((5.15, -11.48, FLOOR_Z)),
                  Vector(( 5.15,  -8.55, FLOOR_Z)), Vector((-8.00,  -8.55, FLOOR_Z)))
    #    - Enclosed 2.30 m EVA SAS Chamber (`X in [+5.15, +8.05], Y in [-11.02, -8.55]`)
    add_quad_walk(Vector((5.15, AIRLOCK_Y, FLOOR_Z)), Vector((8.05, AIRLOCK_Y, FLOOR_Z)),
                  Vector((8.05,  -8.55, FLOOR_Z)), Vector((5.15,  -8.55, FLOOR_Z)))

    # 2. Smooth Subdivided Walkable Ramps (Z = 0.000 <-> 0.310 m -> max_step << 0.06 m!):
    #    (a) +X Main Launch Apron Ramp (`X = 10.55..13.57, Y = -8.55..+8.55`, extend slightly to 13.70 at Z=0.000)
    for k in range(6):
        t0, t1 = k / 6.0, (k + 1) / 6.0
        xa = 10.55 + t0 * (X_MAX - 10.55)
        xb = 10.55 + t1 * (X_MAX - 10.55)
        za = FLOOR_Z * (1.0 - t0)
        zb = FLOOR_Z * (1.0 - t1)
        add_quad_walk(Vector((xa, -8.55, za)), Vector((xb, -8.55, zb)),
                      Vector((xb,  8.55, zb)), Vector((xa,  8.55, za)))
    #    (b) -Y Personnel Airlock Ramp (`X = 5.55..7.79, Y = -10.45..-12.35`, smooth 6-segment ramp)
    for k in range(6):
        t0, t1 = k / 6.0, (k + 1) / 6.0
        ya = AIRLOCK_Y + t0 * (Y_MIN - AIRLOCK_Y)
        yb = AIRLOCK_Y + t1 * (Y_MIN - AIRLOCK_Y)
        za = FLOOR_Z * (1.0 - t0)
        zb = FLOOR_Z * (1.0 - t1)
        add_quad_walk(Vector((5.55, ya, za)), Vector((7.79, ya, za)),
                      Vector((7.79, yb, zb)), Vector((5.55, yb, zb)))
    #    (c) -X Rear Service Hatch Ramp (`X = -11.55..-13.57, Y = -1.25..+1.25`)
    for k in range(6):
        t0, t1 = k / 6.0, (k + 1) / 6.0
        xa = BAY_X_REAR + t0 * (X_MIN - BAY_X_REAR)
        xb = BAY_X_REAR + t1 * (X_MIN - BAY_X_REAR)
        za = FLOOR_Z * (1.0 - t0)
        zb = FLOOR_Z * (1.0 - t1)
        add_quad_walk(Vector((xa, -1.25, za)), Vector((xb, -1.25, zb)),
                      Vector((xb,  1.25, zb)), Vector((xa,  1.25, za)))

    # 3. Wall Barriers (clean architectural planes + closed glazing + outer piers, leaving all 3 doorways 100% open!):
    z_w0, z_w1 = 0.0, 4.20
    # Dividing wall (`Y = -8.61`) with clean opening for `control_bay_door` (`X in [1.80, 3.40]`)!
    add_wall_quad((-8.00, -8.61), (1.80, -8.61), z_w0, z_w1)
    add_wall_quad(( 3.40, -8.61), (8.05, -8.61), z_w0, z_w1)
    # Front -Y Control Room outer wall (`Y = -11.58`, closed glazing & piers) + west return + SAS bulkhead partition!
    add_wall_quad((-11.55, -11.58), (CTRL_X_SAS, -11.58), z_w0, z_w1)
    add_wall_quad((-8.00, -11.58), (-8.00, -8.61), z_w0, z_w1)
    # Sealed EVA SAS partition bulkhead at `X = 5.15` leaving ONLY `personnel_airlock_inner` (`Y in [-10.22, -8.78]`) open!
    add_wall_quad((CTRL_X_SAS, -11.58), (CTRL_X_SAS, -10.22), z_w0, z_w1)
    # Personnel EVA SAS outer wall (`Y = AIRLOCK_Y = -11.02`) leaving ONLY `personnel_airlock_outer` (`X in [5.67, 7.67]`) open!
    add_wall_quad((CTRL_X_SAS, AIRLOCK_Y), (5.67, AIRLOCK_Y), z_w0, z_w1)
    add_wall_quad((7.67, AIRLOCK_Y), (10.45, AIRLOCK_Y), z_w0, z_w1)
    # East EVA SAS locker wall guard (`X = 7.50` keeps walkers out of recessed suit lockers!) + front pier!
    add_wall_quad((7.50, AIRLOCK_Y), (7.50, -8.50), z_w0, z_w1)
    add_wall_quad((8.05,  -8.50), (10.45, -8.50), z_w0, z_w1)
    add_wall_quad((10.45, AIRLOCK_Y), (10.45, -8.50), z_w0, z_w1)
    # Rear -X bulkhead (`X = -11.55`) with clean opening for `rear_service_hatch` (`Y in [-0.90, +0.90]`)!
    add_wall_quad((-11.55, -11.58), (-11.55, -0.90), z_w0, z_w1)
    add_wall_quad((-11.55,   0.90), (-11.55, 11.58), z_w0, z_w1)
    # +Y outer wall (`Y = +11.58`) + rear-east & front-east piers + cryo tank perimeter guards!
    add_wall_quad((-11.55, 11.58), (10.45, 11.58), z_w0, z_w1)
    add_wall_quad((-8.20,  8.55), (-8.20, 11.58), z_w0, z_w1)
    add_wall_quad(( 7.20,  8.55), ( 7.20, 11.58), z_w0, z_w1)
    add_wall_quad(( 7.20,  8.55), (10.45,  8.55), z_w0, z_w1)
    add_wall_quad((10.45,  8.55), (10.45, 11.58), z_w0, z_w1)
    # Guard plane keeping walkers out of cryo manifold tanks (`X in [-7.6, -3.6], Y >= 9.25`)
    add_wall_quad((-7.60, 9.25), (-3.60, 9.25), FLOOR_Z, 3.50)

    # Also include planar architectural glass triangles as solid barriers
    glass_o = bpy.data.objects.get("architectural_glass")
    if glass_o:
        add_mesh_tris(glass_o, wall_tris, nz_max=0.35, z_max_filter=4.20)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # 4. Walk Spec (`walk_spec.json`):
    #    CRITICAL Moon 1 contract: OMIT "instances", set "prepend_access": false on all routes!
    def subdivide(pts, max_seg=2.2):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            n = max(1, int(math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / max_seg)))
            for k in range(1, n + 1):
                t = k / n
                out.append([round(a[j] + (b[j] - a[j]) * t, 3) for j in range(3)])
        return out

    fz = FLOOR_Z
    # Route 1: +X launch apron -> up threshold ramp -> launch bay center -> through `control_bay_door` ->
    #          Flight-Launch Control Room -> through `personnel_airlock_inner` -> enclosed 2.30 m EVA SAS Chamber ->
    #          out `personnel_airlock_outer` -> down yellow ramp onto -Y lunar apron!
    route_apron_bay_ctrl_airlock = [
        [13.30,   0.00, 0.028],   # Exterior +X launch apron threshold (on ramp foot!)
        [12.06,   0.00, 0.155],   # Mid launch threshold ramp
        [10.40,   0.00, fz],      # Enter wide 17.0 m launch bay portal
        [ 4.50,   0.00, fz],      # Walk over flush blast-deflector grating under yellow gantry!
        [-3.50,   0.00, fz],      # Center of unobstructed launch bay
        [ 2.60,  -4.50, fz],      # Turn south toward Flight-Launch Control Room
        [ 2.60,  -7.50, fz],      # Approach armored `control_bay_door`
        [ 2.60,  -9.50, fz],      # Pass straight through opened `control_bay_door` into Control Room!
        [-4.20,  -9.50, fz],      # Walk full unobstructed Control Room aisle beside panoramic bay glass!
        [ 2.60,  -9.50, fz],      # Return along Control Room aisle
        [ 5.15,  -9.50, fz],      # Pass straight through opened `personnel_airlock_inner` into EVA SAS Chamber!
        [ 6.67,  -9.50, fz],      # Center of enclosed 2.30 m EVA SAS Chamber (on dust-trap grating!)
        [ 6.67, AIRLOCK_Y, fz],   # Pass straight through opened `personnel_airlock_outer`!
        [ 6.67, round(0.5 * (AIRLOCK_Y + Y_MIN), 3), 0.155],  # Mid bright safety-yellow armored ramp
        [ 6.67, -12.25, 0.023],   # Step onto -Y lunar pad apron!
    ]

    # Route 2: +X launch apron -> launch bay -> straight out `rear_service_hatch` onto -X rear service ramp!
    route_bay_rear_service = [
        [ 13.30,  0.00, 0.028],
        [ 10.40,  0.00, fz],
        [  0.00,  0.00, fz],
        [ -9.50,  0.00, fz],
        [-11.60,  0.00, fz],      # Pass straight through opened `rear_service_hatch`!
        [-12.56,  0.00, 0.155],   # Descend rear service ramp
        [-13.40,  0.00, 0.026],   # Step onto rear -X pad!
    ]

    walk_spec = {
        "id": "lunar_hangar",
        "routes": [
            {"name": "apron_bay_control_sas_airlock", "prepend_access": False, "points": subdivide(route_apron_bay_ctrl_airlock)},
            {"name": "bay_rear_service_hatch",        "prepend_access": False, "points": subdivide(route_bay_rear_service)},
        ],
        "door_checks": [
            {"name": "personnel_airlock_outer", "from": [ 6.67,  -9.75, fz], "to": [  6.67, -11.70, 0.151]},
            {"name": "personnel_airlock_inner", "from": [ 4.20,  -9.50, fz], "to": [  6.20,  -9.50, fz]},
            {"name": "control_bay_door",        "from": [ 2.60,  -7.40, fz], "to": [  2.60,  -9.60, fz]},
            {"name": "rear_service_hatch",      "from": [-10.20,  0.00, fz], "to": [-12.60,   0.00, 0.149]},
        ],
        "barriers": [
            {"name": "control_exterior_glazing", "from": [-2.50, -10.00, fz], "to": [-2.50, -12.30, 0.0]},
            {"name": "control_bay_observation",  "from": [-2.50,  -9.50, fz], "to": [-2.50,  -7.40, fz]},
            {"name": "sas_partition_stub",       "from": [ 4.20, -10.80, fz], "to": [ 6.20, -10.80, fz]},
            {"name": "bay_north_alcove_wall",    "from": [ 0.00,  10.40, fz], "to": [ 0.00,  12.40, 0.0]},
            {"name": "bay_rear_bulkhead_south",  "from": [-10.20, -4.00, fz], "to": [-12.80, -4.00, 0.0]},
            {"name": "bay_rear_bulkhead_north",  "from": [-10.20,  4.00, fz], "to": [-12.80,  4.00, 0.0]},
            {"name": "cryo_tank_guard",          "from": [ -5.60,  8.20, fz], "to": [ -5.60, 10.40, fz]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 6: Zero-Conflict UV1 Packing & 128-spp Cycles OPTIX GI Lightmap Bake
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
        island_margin=0.0012, area_weight=0.5, correct_aspect=True, scale_to_bounds=False,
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
        ("CONVEX",  0.0028), ("AABB",    0.0032), ("AABB", 0.0040),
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

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-hangar"):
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

        # Lunar regolith bounce ground plane at Z = 0.000
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=96.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.19, 0.20, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.94
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        go = bpy.data.objects.get("architectural_glass")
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

        print("BAKE 1/3: Cycles Short-Range Architectural AO (3.2m)...", flush=True)
        world.light_settings.distance = 3.2
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="AO")
        ao_raw, bake_mask = read_bake(img_ao)
        if bake_mask.mean() < 0.15 or ao_raw[bake_mask].std() < 0.01:
            raise RuntimeError(f"Empty/flat AO bake detected: mask={bake_mask.mean():.3f}")
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        print("BAKE 2/3: Cycles Sky Visibility GI...", flush=True)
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

        print("BAKE 3/3: Cycles High-Bay Precision Launch Bay, Gantry & Control Room GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.80

        # Calibrated for 10 m high-bay Moon 1 launch hangar (`P / (4*pi^2*r^2)`):
        # ensures spotless curved white vault ceiling (`B >= 0.82`), yellow gantry, rear bulkhead,
        # launch bay floor (`B >= 0.72`), +Y cryo alcove, and Control Room (`B >= 0.80`) gleam in DX12!
        bake_lights = []
        for lname, loc, energy, radius, col in [
            ("_BL_Bay_Hi_Rear",  (-7.20,  0.00, 7.90), 5600, 1.90, (0.95, 0.97, 1.00)),
            ("_BL_Bay_Hi_Mid",   ( 0.00,  0.00, 7.90), 6200, 2.00, (0.95, 0.97, 1.00)),
            ("_BL_Bay_Hi_Front", ( 7.20,  0.00, 7.90), 5600, 1.90, (1.00, 0.86, 0.62)),
            ("_BL_Bay_Mid_Rear", (-7.50,  0.00, 4.80), 3800, 2.20, (0.96, 0.97, 1.00)),
            ("_BL_Bay_Mid_Ctr",  ( 0.00,  0.00, 4.80), 4200, 2.40, (0.96, 0.97, 1.00)),
            ("_BL_Bay_Mid_Fwd",  ( 7.20,  0.00, 4.80), 3800, 2.20, (1.00, 0.84, 0.56)),
            ("_BL_Bay_Portal",   ( 9.50,  0.00, 7.40), 3200, 1.60, (1.00, 0.78, 0.42)),
            ("_BL_Bay_Gantry",   ( 3.60,  0.00, 7.60), 2800, 1.50, (0.98, 0.94, 0.86)),
            ("_BL_Bay_LowS",     (-1.50, -6.20, 3.40), 1800, 1.30, (1.00, 0.76, 0.42)),
            ("_BL_Bay_LowN",     (-1.50,  6.20, 3.40), 1800, 1.30, (1.00, 0.76, 0.42)),
            ("_BL_Alcove_W",     (-4.80,  9.90, 2.95), 1100, 0.85, (0.94, 0.96, 1.00)),
            ("_BL_Alcove_M",     (-0.50,  9.90, 2.95), 1100, 0.85, (0.94, 0.96, 1.00)),
            ("_BL_Alcove_E",     ( 3.80,  9.90, 2.95), 1100, 0.85, (0.94, 0.96, 1.00)),
            ("_BL_Ctrl_W",       (-5.40, -10.05, 3.00), 1350, 0.85, (0.94, 0.92, 0.88)),
            ("_BL_Ctrl_M",       (-1.20, -10.05, 3.00), 1350, 0.85, (0.94, 0.92, 0.88)),
            ("_BL_Ctrl_E",       ( 3.00, -10.05, 3.00), 1350, 0.85, (0.94, 0.92, 0.88)),
            ("_BL_SAS_Chamber",  ( 6.55,  -9.82, 2.95), 1250, 0.75, (0.86, 0.94, 1.00)),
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
    TMP_DIR_DEFAULT.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = str(TMP_DIR_DEFAULT)
    os.environ["TEMP"] = str(TMP_DIR_DEFAULT)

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
    mats = build_lunar_materials(a.scans)

    shell_obj, aux_objs = build_armored_vault_shell(mats)
    bay_objs = build_launch_bay_interior(mats)
    ctrl_objs, door_records = build_control_room_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    site_objs = build_floors_ramps_and_markings(mats)

    all_objs = [shell_obj, *aux_objs, *bay_objs, *ctrl_objs, *site_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "lunar_hangar"
        print(f"  Part {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(
        f"AAA-LUNAR lunar_hangar: {len(all_objs)} parts, {total_tris:,} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"size={np.round(hi - lo, 3).tolist()}",
        flush=True,
    )

    if total_tris > 56000:
        raise ValueError(f"lunar_hangar exceeds LOD0 budget ({total_tris} > 56000)")
    if abs(lo[2]) > 0.005:
        raise ValueError(f"lunar_hangar lo[2] must be 0.000 m, got {lo[2]:.4f}")

    col_path = export_walkable_collision_and_spec(shell_obj, a.out)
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
        "id": "lunar_hangar",
        "kind": "hangar",
        "floors": 1,
        "backend": "AAA Direction B ultra-clean lunar launch/takeoff hangar vault, blast trench, overhead launch gantry & pressurized control bay",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[AIRLOCK_X_CENTER, AIRLOCK_Y, FLOOR_Z]],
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
        "blend_sha256": hst.sha256_file(a.out / "master.blend"),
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
