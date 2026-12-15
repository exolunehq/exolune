"""AAA Class-A 3-dome solarpunk monument & CAD millwork generator for `space_terminal`
(Lot E2 — Flagship Interplanetary Spaceport Terminal, 64.70 x 48.29 x 13.00 m).

Architecture Layer (Layer 1 of 3):
  - Monumental 3-dome aerodynamic monolithic ivory ceramic shell (`Space_Terminal_Shell`,
    SOLE user of `ceramic` material for unambiguous 5-LOD PV isolation in `check_batch_lods.py`):
      * Central soaring departure dome (`Z_apex = 12.92 m`, outer PV peaks at `13.00 m`)
        with sweeping cantilevered airside (`-Y`) & landside (`+Y`) airfoil visor eaves and
        a thick sculpted cantilevered 2nd-floor observation gallery slab (`Z = 4.25..4.65 m`).
      * Flanking sculpted West & East passenger wing domes (`Z_apex = 9.72 m`, sweeping
        aerodynamic wingtip overhangs reaching exact `X = +-32.35 m`).
      * Iconic sweeping diagonal white ceramic structural ribbon arches matching
        `space_terminal-clean.png`: grand left arch anchoring flat on the spaceport apron at
        `Y = +-24.145 m, Z = 0.000` and sweeping over the central dome shoulder, plus twin
        right diagonal valley arches flowing into the east wing canopy.
      * Warm glowing recessed golden LED cove strips (`role=6` light) tracing every cantilevered
        visor soffit and structural ribbon underside.
  - Coupled 3-dome doubly curved monocrystalline PV crowns (`solar_pv_arrays` + `solar_pv_frames`)
    fitted via immutable `roof_laminate.py` with inline 5-LOD preflight verification
    (`>= 13.0 mm` guaranteed clearance, 0 errors across LOD0..LOD4).
  - Sweeping planar-per-bay dark-bronze curtain glazing (`max_warp_mm == 0.000 mm`) on BOTH
    airside (`-Y`, facing `landing_pad[0,1]` & `civil_shuttle[0,1]`) and landside (`+Y`,
    city arrival) with sculpted deep Exolune teal cheek reveals (`arch_shell_teal`, `role=1`).
  - 5 interactive `CITYDOR1` sliding glass doors authored via `interactive_doors.py`:
      * `airside_main_gate` (central `-Y` boarding gate, 2.40 x 2.36 m)
      * `landside_main_entry` (central `+Y` arrival entrance, 2.40 x 2.36 m)
      * `west_wing_gate` (west wing `-Y` boarding gate, 2.00 x 2.36 m)
      * `east_wing_gate` (east wing `-Y` boarding gate, 2.00 x 2.36 m)
      * `vip_lounge_door` (2F panoramic gallery -> 2F VIP departure lounge, 1.60 x 2.36 m)
  - Hero bespoke CAD interior fixtures:
      * Warm terrazzo concourse paving (`Z = 0.240 m`) with gentle flush ADA arrival ramps
        (`0.000 -> 0.240 m`) at all 4 exterior portals (flat platform datum `lo[2] = 0.000`).
      * Signature glowing cyan-blue FIDS flight departure boards (`control_screen`, `role=20`)
        prominently flanking the west & east concourse bays + boarding gate screens.
      * Sweeping curved ivory-stone & fluted honey-oak check-in desks + gate boarding podiums
        with recessed LED toe-kicks and `service_panel` (`role=21`) rear hardware plates.
      * Two elliptical raised-curb indoor Exolune 3D botanical garden islands (`farm_soil`).
      * Grand sweeping 2-flight L-staircase (`28` treads @ `0.1575 m <= 0.165 m`!) with oak
        treads, satin-metal stringers, and frameless glass balustrades (`1.04 m`) rising to the
        cantilevered 2nd-floor panoramic observation gallery (`Z = 4.650 m`).
      * Concentric glowing circular LED ceiling halos (`role=6`) suspended under the central
        dome vault and both wing domes, matching `space_terminal-clean.png`.
  - Exports walkable `collision.json`, `walk_spec.json` (`prepend_access: false`, `instances: [0]`),
    `doors.json`, `doors/*.glb`, 0-conflict UV1 Cycles OPTIX lightmap (`lightmap.png`),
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
def gpu_lock(lock_path: Path = None, owner: str = "e2-space-terminal", poll_s: float = 3.0):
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
# Provenance & Strict Spaceport Platform Constants
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/space_terminal/tripo-out/space-terminal-9f3e54d9/model.glb"
)
EXPECTED_TRIPO_SHA = "2fffe5899481b92a5ff2079150c51d672bb882deef3226cf5c36e0d5c871bca3"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact spaceport platform footprint (settlement.py lines 367 & 478)
TARGET_HALF_X = 32.350       # dx = 64.700 m (tolerance 64.70 +- 0.80 m)
TARGET_HALF_Y = 24.145       # dy = 48.290 m (tolerance 48.29 +- 0.60 m)
PLATFORM_Z = 0.000           # Flat spaceport platform datum (lo[2] = 0.000, NO deep hillside skirt!)

# 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
CONCOURSE_Z = 0.240          # Ground departure concourse terrazzo floor
MEZZ_SOFFIT_Z = 4.250        # 4.010 m clear ground-floor height under cantilevered 2F gallery
FLOOR_2F_Z = 4.650           # 2nd-floor panoramic observation gallery & VIP departure lounge
MEZZ_THICK = FLOOR_2F_Z - MEZZ_SOFFIT_Z  # 0.400 m sculpted white ceramic slab edge

DOME_C_APEX = 12.920         # Central ceramic apex (coupled PV peaks at ~12.99 m, within 13.00 +- 0.30 m)
DOME_W_APEX = 9.720          # Flanking west & east wing dome ceramic apex

DOOR_HEIGHT_M = 2.360        # Tall modern spaceport sliding glass portals (within [2.15, 2.40] m)
DOOR_HANDLE_H = 1.050
BALUSTRADE_H = 1.050
STAIR_GUARD_H = 1.040

# Sweeping 2-Flight Grand Gallery L-Staircase (28 treads @ 0.1575 m <= 0.165 m!)
STAIR_TOTAL_RISERS = 28
STAIR_F1_RISERS = 14
STAIR_F2_RISERS = 14
STAIR_RISE = (FLOOR_2F_Z - CONCOURSE_Z) / STAIR_TOTAL_RISERS  # 0.1575 m exact!
STAIR_MID_Z = CONCOURSE_Z + STAIR_F1_RISERS * STAIR_RISE      # 2.4450 m
STAIR_WIDTH = 2.200
STAIR_TREAD = 0.320          # 14 * 0.320 = 4.480 m run per flight
# Flight 1: X in [-8.40, -6.20] (center -7.30), Y from +5.40 (Z=0.240) south to +0.92 (Z=2.445)
STAIR_F1_X0, STAIR_F1_X1 = -8.40, -6.20
STAIR_F1_Y_START, STAIR_F1_Y_END = 5.40, 5.40 - STAIR_F1_RISERS * STAIR_TREAD  # +5.40 -> +0.92
# Mid-Landing: X in [-8.40, -6.20], Y in [-1.28, +0.92], Z = 2.445
STAIR_LAND_Y0, STAIR_LAND_Y1 = STAIR_F1_Y_END - STAIR_WIDTH, STAIR_F1_Y_END    # -1.28 -> +0.92
# Flight 2: Y in [-1.28, +0.92] (center -0.18), X from -6.20 (Z=2.445) east to -1.72 (Z=4.650)
STAIR_F2_X_START, STAIR_F2_X_END = STAIR_F1_X1, STAIR_F1_X1 + STAIR_F2_RISERS * STAIR_TREAD  # -6.20 -> -1.72

# 2F Stair Atrium Cutout in Mezzanine Slab (leaves > 6.0 m vault headroom over every tread!)
ATRIUM_X0, ATRIUM_X1 = -8.65, STAIR_F2_X_END
ATRIUM_Y0, ATRIUM_Y1 = STAIR_LAND_Y0 - 0.18, STAIR_F1_Y_START + 0.15

# Two Indoor Botanical Garden Islands (shared with assemble_space_terminal.py!)
GARDEN_ISLANDS = [
    ("west_garden", -11.80, 0.00, 1.95, 3.05),
    ("east_garden",  11.80, 0.00, 1.95, 3.05),
]
GARDEN_CURB_TOP_Z = CONCOURSE_Z + 0.420  # 0.660 m sculpted stone seating curb

# Two Hero Curved Check-In Desks (shared with assemble_space_terminal.py!)
CHECKIN_DESKS = [
    ("checkin_west", -5.20, 8.60, 0.0),
    ("checkin_east",  5.20, 8.60, 0.0),
]
DESK_COUNTER_H = 0.960  # top at CONCOURSE_Z + 0.960 = 1.200 m

# Primary airside entry point (directly facing landing_pad[0,1] along -Y)
PRIMARY_ENTRY_XY = (0.0, -13.00)


# ---------------------------------------------------------------------------
# Geometry & Normal Helpers
# ---------------------------------------------------------------------------
def add_box(bm: bmesh.types.BMesh, center, size, rot=None):
    res = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=res["verts"])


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


def floor_with_holes(bm: bmesh.types.BMesh, perimeter, holes=(), skirt_depth: float = 0.08):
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


def ray_z(bvh: BVHTree, x: float, y: float, z0: float, dz: float, dist: float = 16.0):
    hit = bvh.ray_cast(Vector((x, y, z0)), Vector((0.0, 0.0, dz)), dist)[0]
    return float(hit.z) if hit is not None else None


def add_uv_quad(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, p2: Vector, p3: Vector):
    """Create a planar quad with exact [0,1]x[0,1] UV coordinates (for role=20 FIDS displays)."""
    layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    v0 = bm.verts.new(p0)
    v1 = bm.verts.new(p1)
    v2 = bm.verts.new(p2)
    v3 = bm.verts.new(p3)
    f = bm.faces.new((v0, v1, v2, v3))
    uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    for loop, uv in zip(f.loops, uvs):
        loop[layer].uv = uv
    return f


# ---------------------------------------------------------------------------
# Analytical Dome Surface Functions (Smooth C2 Convex Crowns + Sweeping Parabolic Eaves)
# ---------------------------------------------------------------------------
def central_dome_z_outer(x: float, y: float) -> float:
    """Smooth C2 convex outer surface of the Central Grand Departure Dome with parabolic flank sweep."""
    rx, ry = 15.60, 18.40
    u2 = (x / rx) ** 2 + (y / ry) ** 2
    u = math.sqrt(min(1.0, u2))
    x_frac = min(1.0, abs(x) / rx)
    return DOME_C_APEX - 4.10 * (u ** 1.72) - 1.55 * (x_frac ** 2.2) * (u ** 1.15)


def central_dome_z_inner(x: float, y: float) -> float:
    """Smooth vaulted interior ceiling of the Central Grand Departure Dome."""
    rx, ry = 15.00, 17.80
    u2 = (x / rx) ** 2 + (y / ry) ** 2
    u = math.sqrt(min(1.0, u2))
    x_frac = min(1.0, abs(x) / rx)
    return (DOME_C_APEX - 0.68) - 3.95 * (u ** 1.70) - 1.45 * (x_frac ** 2.2) * (u ** 1.15)


def wing_dome_z_outer(x: float, y: float, side: float) -> float:
    """Smooth C2 convex outer surface of West (side=-1) or East (side=+1) Wing Dome.
    Sweeps boldly down toward the far cantilevered aerodynamic wingtip (|X|=32.35 m -> Z~2.3 m)
    while arching high over the front/rear glazed concourse bays!
    """
    cx = side * 20.50
    dx = x - cx
    rx = 11.85 if (dx * side) >= 0.0 else 9.50
    ry = 15.60
    u2 = (dx / rx) ** 2 + (y / ry) ** 2
    u = math.sqrt(min(1.0, u2))
    # Extra dramatic aerodynamic swoop toward far outer wingtip (dx*side > 0)
    tip_f = max(0.0, (dx * side) / 11.85)
    return DOME_W_APEX - 4.35 * (u ** 1.74) - 2.95 * (tip_f ** 2.35)


def wing_dome_z_inner(x: float, y: float, side: float) -> float:
    """Smooth vaulted interior ceiling of West (side=-1) or East (side=+1) Wing Dome."""
    cx = side * 20.35
    dx = x - cx
    rx = 10.70 if (dx * side) >= 0.0 else 9.10
    ry = 14.80
    u2 = (dx / rx) ** 2 + (y / ry) ** 2
    u = math.sqrt(min(1.0, u2))
    tip_f = max(0.0, (dx * side) / 10.70)
    return (DOME_W_APEX - 0.68) - 4.10 * (u ** 1.72) - 2.65 * (tip_f ** 2.30)


def add_swept_closed_ribbon(
    bm: bmesh.types.BMesh,
    pts: list[Vector],
    widths: list[float],
    thicks: list[float],
    up_hints: list[Vector] | None = None,
    bevel_frac: float = 0.08,
    bm_led: bmesh.types.BMesh | None = None,
    led_range: tuple[int, int] | None = None,
):
    """Build a watertight 8-vertex taut architectural ceramic ribbon solid along 3D spline `pts`."""
    n = len(pts)
    secs = []
    led_secs = []
    for i in range(n):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        hint = up_hints[i] if up_hints is not None else Z_AXIS
        side = t.cross(hint)
        if side.length < 1e-4:
            side = t.cross(Vector((1.0, 0.0, 0.0)))
        side.normalize()
        up = side.cross(t).normalized()
        if up.dot(hint) < 0:
            up = -up
            side = -side

        hw = 0.5 * widths[i]
        ht = 0.5 * thicks[i]
        bf = bevel_frac
        # Crisp flat-faced beveled architectural ceramic band (matches clean.png sharp machined edges!)
        prof = [
            (-hw,             -ht * 0.15),
            (-hw * (1 - bf),   ht),
            ( hw * (1 - bf),   ht),
            ( hw,             -ht * 0.15),
            ( hw * (1 - bf),  -ht),
            ( hw * 0.40,      -ht * 1.03),
            (-hw * 0.40,      -ht * 1.03),
            (-hw * (1 - bf),  -ht),
        ]
        p = pts[i]
        ring = []
        for s_u, s_v in prof:
            v = p + side * s_u + up * s_v
            if (i == 0 or i == n - 1) and p.z <= 0.18:
                v = Vector((v.x, v.y, PLATFORM_Z))
            ring.append(v)
        secs.append(ring)

        if bm_led is not None and led_range is not None and led_range[0] <= i <= led_range[1]:
            lw = min(0.14, hw * 0.14)
            lt = 0.028
            c_led = p - up * (ht * 1.05)
            led_secs.append([
                c_led - side * lw,
                c_led + side * lw,
                c_led + side * lw - up * lt,
                c_led - side * lw - up * lt,
            ])

    sj.sweep(bm, secs, loop=False, closed=True, cap=True)
    if bm_led is not None and len(led_secs) >= 2:
        sj.sweep(bm_led, led_secs, loop=False, closed=True, cap=True)


# ---------------------------------------------------------------------------
# Materials (2K Poly Haven CC0 Scans + Exolune Native Shader Roles)
# ---------------------------------------------------------------------------
def make_fids_cycles_image(name: str = "FIDS_Departure_Board", w: int = 1024, h: int = 512):
    """Generate a crisp high-contrast cyan-blue spaceport FIDS departure board image for Cycles proofs.
    Note: Master GLB exports with export_image_format='NONE'; native DX12 renders role=20 procedurally!
    """
    existing = bpy.data.images.get(name)
    if existing is not None:
        return existing
    img = bpy.data.images.new(name, width=w, height=h, alpha=True)
    arr = np.zeros((h, w, 4), dtype=np.float32)
    # Deep obsidian-navy glass panel base
    arr[:, :, 0] = 0.015
    arr[:, :, 1] = 0.065
    arr[:, :, 2] = 0.125
    arr[:, :, 3] = 1.0

    # Outer glowing cyan bezel frame
    arr[:12, :, :3] = (0.10, 0.72, 0.92)
    arr[-12:, :, :3] = (0.10, 0.72, 0.92)
    arr[:, :12, :3] = (0.10, 0.72, 0.92)
    arr[:, -12:, :3] = (0.10, 0.72, 0.92)

    # Top header banner bar (row y in [420..488] in bottom-up image coordinates)
    arr[424:484, 24:w - 24, :3] = (0.08, 0.42, 0.68)
    arr[446:462, 48:260, :3] = (0.55, 0.96, 1.00)
    arr[446:462, 310:560, :3] = (0.40, 0.88, 1.00)
    arr[446:462, 620:760, :3] = (0.40, 0.88, 1.00)
    arr[446:462, 800:960, :3] = (0.98, 0.82, 0.34)

    # 8 glowing flight departure rows with column dividers & status badges
    rng = np.random.default_rng(2026)
    for r in range(8):
        y0 = 32 + r * 47
        y1 = y0 + 36
        # Alternating subtle row strip
        bg = (0.025, 0.125, 0.220) if (r % 2 == 0) else (0.018, 0.092, 0.170)
        arr[y0:y1, 24:w - 24, :3] = bg
        arr[y0:y0 + 2, 24:w - 24, :3] = (0.08, 0.38, 0.56)
        # Simulated crisp character blocks in 4 columns (Flight ID, Orbital Destination, Pad, Status)
        cy0, cy1 = y0 + 11, y0 + 25
        # Col 1: Flight code (cyan-white)
        for bx in range(44, 185, 16):
            if rng.random() > 0.15:
                arr[cy0:cy1, bx:bx + 10, :3] = (0.52, 0.94, 1.00)
        # Col 2: Destination name (bright ice-blue)
        end_c2 = int(rng.integers(430, 580))
        for bx in range(230, end_c2, 15):
            if rng.random() > 0.18:
                arr[cy0:cy1, bx:bx + 10, :3] = (0.36, 0.86, 1.00)
        # Col 3: Pad number (bright cyan)
        for bx in range(630, 745, 16):
            if rng.random() > 0.22:
                arr[cy0:cy1, bx:bx + 10, :3] = (0.45, 0.92, 0.96)
        # Col 4: Status badge (boarding amber/gold on top 2 rows, emerald-cyan on others)
        badge_col = (1.00, 0.78, 0.28) if r >= 6 else (0.24, 0.95, 0.72)
        arr[y0 + 7:y1 - 7, 800:968, :3] = badge_col

    img.pixels.foreach_set(arr.ravel())
    img.pack()
    return img


def build_terminal_materials(scans: Path):
    mats = hst.build_materials(scans)
    # 1. Pure satin-ivory monolithic ceramic (SOLE user: Space_Terminal_Shell, role=0)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.955, 0.935, 0.895), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.030, tex_mix=0.08,
    )
    # 2. Deep Exolune architectural teal reveals (`arch_shell_teal`, city_material="teal" -> role=1)
    mats["teal"] = hst.make_pbr_material(
        "arch_shell_teal", "teal", tint=(0.022, 0.095, 0.108), rough=0.42, metal=0.10,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.14, tex_mix=0.22,
    )
    # 3. Warm pale concourse terrazzo/concrete paving (`stone`, role=7)
    mats["terrazzo"] = hst.make_pbr_material(
        "concourse_terrazzo", "stone", tint=(0.86, 0.83, 0.78), rough=0.38, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.18, tex_mix=0.38,
    )
    # 4. Sculpted architectural granite apron & garden island curbs (`stone`, role=7)
    mats["curb_stone"] = hst.make_pbr_material(
        "terminal_curb_stone", "stone", tint=(0.76, 0.74, 0.70), rough=0.58, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.28, tex_mix=0.50,
    )
    # 5. Polished ivory reception/check-in desk stone (`stone`, role=7)
    mats["desk_stone"] = hst.make_pbr_material(
        "desk_ivory_stone", "stone", tint=(0.93, 0.90, 0.85), rough=0.22, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.06, tex_mix=0.12,
    )
    # 6. Warm honey oak for 2F gallery deck, stair treads, check-in flutes & acoustic ceiling rings
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.86, 0.66, 0.43), rough=0.42, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.26, tex_mix=0.68,
    )
    # 7. Dark architectural bronze mullions, frames & FIDS housings (`bronze`, role=5)
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.068, 0.078, 0.085), rough=0.28, metal=0.90,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.42,
    )
    # 8. Satin brushed aerospace metal for stair stringers, handrails & thresholds (`satin_metal`, role=19)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.78, 0.80, 0.82), rough=0.22, metal=0.95,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.32,
    )
    # 9. Architectural service access plates (`service_panel`, role=21)
    mats["service"] = hst.make_pbr_material(
        "terminal_service_panel", "service_panel", tint=(0.46, 0.50, 0.52), rough=0.40, metal=0.55,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.35,
    )
    # 10. Rich dark 2K botanical garden soil (`soil`, role=9)
    mats["soil"] = hst.make_pbr_material(
        "botanical_soil", "soil", tint=(0.30, 0.23, 0.16), rough=0.94, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.62, tex_mix=0.84,
    )
    # 11. Warm golden recessed LED visor coves & concentric ceiling halos (`light`, role=6)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.86, 0.56), rough=0.18, metal=0.0,
        emission=(1.0, 0.68, 0.28), emission_strength=12.0,
    )
    # 12. Signature glowing cyan-blue FIDS flight departure screens (`control_screen`, role=20)
    fids = hst.make_pbr_material(
        "fids_display", "control_screen", tint=(0.06, 0.34, 0.52), rough=0.12, metal=0.05,
        emission=(0.14, 0.72, 0.94), emission_strength=6.5,
    )
    # Wire Cycles-only crisp FIDS departure table image into Base Color + Emission Color
    nt = fids.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    fids_img = make_fids_cycles_image()
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = fids_img
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 5.5
    mats["fids"] = fids

    return mats


def fair_terminal_skin(mesh):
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
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    return dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(current - fitted_n, axis=1) > 0.0001).sum()),
        max_normal_change_deg=float(
            np.degrees(np.arccos(np.clip((current * fitted_n).sum(axis=1), -1.0, 1.0))).max()
        ),
    )


# ---------------------------------------------------------------------------
# Stage 1: Monolithic Class-A 3-Dome Solarpunk Ceramic Exoskeleton
# (`Space_Terminal_Shell` — SOLE user of `ceramic` material!)
# ---------------------------------------------------------------------------
def build_3dome_ceramic_shell(mats):
    bm = bmesh.new()
    bm_led = bmesh.new()

    def build_dome_cap_solid(
        cx: float,
        rx_pos: float,
        rx_neg: float,
        ry: float,
        z_out_fn,
        z_in_fn,
        n_rings: int = 13,
        n_seg: int = 56,
        visor_flare: float = 0.0,
        add_visor_led: bool = True,
        led_ang_ranges=(),
    ):
        """Build a watertight doubly-curved dome shell with sculpted cantilevered airfoil rim & LED cove."""
        # Center apex vertices (top & bottom vaulted ceiling)
        apex_t = bm.verts.new(Vector((cx, 0.0, z_out_fn(cx, 0.0))))
        apex_b = bm.verts.new(Vector((cx, 0.0, z_in_fn(cx, 0.0))))

        def ring_xy(ang: float, frac: float):
            ca, sa = math.cos(ang), math.sin(ang)
            rx = rx_pos if ca >= 0.0 else rx_neg
            return cx + rx * frac * ca, ry * frac * sa

        prev_t = None
        prev_b = None
        ring_t_list = []
        ring_b_list = []
        for ri in range(1, n_rings + 1):
            frac = ri / float(n_rings)
            # Smooth denser sampling near outer airfoil lip
            f_eff = frac ** 0.92
            rt, rb = [], []
            for k in range(n_seg):
                ang = math.tau * k / n_seg
                x, y = ring_xy(ang, f_eff)
                zt = z_out_fn(x, y)
                zb = z_in_fn(x, y)
                # Taper airfoil lip smoothly at outer ring (ri == n_rings)
                if ri == n_rings:
                    zm = 0.5 * (zt + zb) + visor_flare
                    zt = zm + 0.14
                    zb = zm - 0.12
                elif ri == n_rings - 1:
                    zb = min(zb, zt - 0.34)
                else:
                    zb = min(zb, zt - 0.52)
                rt.append(bm.verts.new(Vector((x, y, zt))))
                rb.append(bm.verts.new(Vector((x, y, zb))))
            if ri == 1:
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    bm.faces.new((apex_t, rt[k], rt[kn]))
                    bm.faces.new((apex_b, rb[kn], rb[k]))
            else:
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    bm.faces.new((prev_t[k], rt[k], rt[kn], prev_t[kn]))
                    bm.faces.new((prev_b[k], prev_b[kn], rb[kn], rb[k]))
            prev_t, prev_b = rt, rb
            ring_t_list.append(rt)
            ring_b_list.append(rb)

        # Rounded aerodynamic nose bevel closing outer visor edge
        nose_ring = []
        for k in range(n_seg):
            ang = math.tau * k / n_seg
            ca, sa = math.cos(ang), math.sin(ang)
            rx = rx_pos if ca >= 0.0 else rx_neg
            x_n = cx + (rx + 0.24) * ca
            y_n = (ry + 0.24) * sa
            z_mid = 0.5 * (prev_t[k].co.z + prev_b[k].co.z) + 0.02
            nose_ring.append(bm.verts.new(Vector((x_n, y_n, z_mid))))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((prev_t[k], nose_ring[k], nose_ring[kn], prev_t[kn]))
            bm.faces.new((nose_ring[k], prev_b[k], prev_b[kn], nose_ring[kn]))

        # Warm glowing recessed LED cove strip tracing underside of cantilevered visor rim!
        if add_visor_led and led_ang_ranges:
            for a0_deg, a1_deg in led_ang_ranges:
                n_s = max(16, int(abs(a1_deg - a0_deg) / 4.0))
                angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), n_s + 1)
                led_secs = []
                for ang in angs:
                    x0, y0 = ring_xy(ang, 0.962)
                    x1, y1 = ring_xy(ang, 0.990)
                    z0 = z_in_fn(x0, y0) - 0.025
                    z1 = z_in_fn(x1, y1) - 0.025
                    led_secs.append([
                        Vector((x0, y0, z0 + 0.060)),
                        Vector((x1, y1, z1 + 0.060)),
                        Vector((x1, y1, z1 - 0.055)),
                        Vector((x0, y0, z0 - 0.055)),
                    ])
                sj.sweep(bm_led, led_secs, loop=False, closed=True, cap=True)

    # 1. Central Grand Departure Dome (RX_pos=14.6, RX_neg=15.0, RY=17.9 m -> seamless Ribbon 1 cradle!)
    build_dome_cap_solid(
        cx=0.0, rx_pos=14.60, rx_neg=15.00, ry=17.90,
        z_out_fn=central_dome_z_outer, z_in_fn=central_dome_z_inner,
        n_rings=17, n_seg=64, visor_flare=0.12,
        add_visor_led=True,
        led_ang_ranges=[(-142.0, -38.0), (38.0, 142.0)],
    )

    # 2. West & East Wing Aerodynamic Sweeping Bird-Wing Domes (outer X reaches +-32.350 m EXACT!)
    #    Each wing is ONE continuous monolithic aerodynamic shell: convex upper dome crown ->
    #    sweeping knife-edge airfoil nose -> dramatic swooping concave underside soffit curling
    #    seamlessly all the way down to ground (Z=0.000) around the outer wingtip!
    def build_sculpted_wing_dome(side: float):
        cx = side * 20.50
        rx_out = 11.610   # +0.24 m nose = 11.85 m -> |X| = 20.50 + 11.85 = 32.350 m EXACT!
        rx_in = 8.40      # tucks cleanly into central valley without overlapping central PV!
        ry = 15.35
        n_rings = 16
        n_seg = 60

        apex_t = bm.verts.new(Vector((cx, 0.0, wing_dome_z_outer(cx, 0.0, side))))
        apex_b = bm.verts.new(Vector((cx, 0.0, wing_dome_z_inner(cx, 0.0, side))))

        def ring_xy(ang: float, frac: float):
            ca, sa = math.cos(ang), math.sin(ang)
            is_outer = (ca * side) >= 0.0
            rx = rx_out if is_outer else rx_in
            return cx + rx * frac * ca, ry * frac * sa

        prev_t = None
        prev_b = None
        for ri in range(1, n_rings + 1):
            frac = ri / float(n_rings)
            f_eff = frac ** 0.90
            rt, rb = [], []
            for k in range(n_seg):
                ang = math.tau * k / n_seg
                x, y = ring_xy(ang, f_eff)
                zt = wing_dome_z_outer(x, y, side)
                zb = wing_dome_z_inner(x, y, side)
                if ri == n_rings:
                    zm = 0.5 * (zt + zb)
                    zt = zm + 0.14
                    zb = zm - 0.10
                elif ri == n_rings - 1:
                    zb = min(zb, zt - 0.30)
                else:
                    zb = min(zb, zt - 0.50)
                rt.append(bm.verts.new(Vector((x, y, max(PLATFORM_Z, zt)))))
                rb.append(bm.verts.new(Vector((x, y, max(PLATFORM_Z, zb)))))
            if ri == 1:
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    bm.faces.new((apex_t, rt[k], rt[kn]))
                    bm.faces.new((apex_b, rb[kn], rb[k]))
            else:
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    bm.faces.new((prev_t[k], rt[k], rt[kn], prev_t[kn]))
                    bm.faces.new((prev_b[k], prev_b[kn], rb[kn], rb[k]))
            prev_t, prev_b = rt, rb

        # Sweeping sharp-tapered aerodynamic outer visor nose
        nose_ring = []
        for k in range(n_seg):
            ang = math.tau * k / n_seg
            ca, sa = math.cos(ang), math.sin(ang)
            is_outer = (ca * side) >= 0.0
            rx = (rx_out if is_outer else rx_in) + 0.24
            x_n = cx + rx * ca
            y_n = (ry + 0.24) * sa
            z_mid = 0.5 * (prev_t[k].co.z + prev_b[k].co.z)
            nose_ring.append(bm.verts.new(Vector((x_n, y_n, max(PLATFORM_Z, z_mid)))))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((prev_t[k], nose_ring[k], nose_ring[kn], prev_t[kn]))
            bm.faces.new((nose_ring[k], prev_b[k], prev_b[kn], nose_ring[kn]))

        # Sculpted monolithic curved underside crescent apron curling smoothly from far outer wingtip
        # (|X|~31.9, Z~2.4 m) INWARD & DOWN to ground (|X|~27.2, Z=0.000) — exact signature of clean.png!
        a_tip0 = -64.0 if side > 0 else 116.0
        a_tip1 =  64.0 if side > 0 else 244.0
        n_a = 18
        n_v = 7
        tip_angs = np.linspace(math.radians(a_tip0), math.radians(a_tip1), n_a + 1)
        # Build a watertight curved apron shell connecting wingtip underside rim cleanly to ground!
        grid_out = []
        grid_in = []
        for iv in range(n_v + 1):
            t = iv / float(n_v)  # 0 = at outer wingtip soffit rim -> 1 = anchored flat on Z=0.000 apron!
            row_o, row_i = [], []
            for ang in tip_angs:
                ca, sa = math.cos(ang), math.sin(ang)
                # Rim point at outer wingtip soffit
                x_rim = cx + (rx_out + 0.05) * ca
                y_rim = (ry + 0.05) * sa
                z_rim = max(0.20, wing_dome_z_inner(x_rim, y_rim, side) + 0.12)
                # Ground anchor tucked smoothly inward along curved wingtip heel (|X|~27.3 m!)
                x_gnd = side * (26.75 + 1.15 * abs(ca))
                y_gnd = 9.20 * sa
                # Concave sweeping parabolic inward curl (matches clean.png left/right sweeping curves!)
                s_xy = t ** 0.72
                s_z = (1.0 - t) ** 1.18
                xo = x_rim * (1.0 - s_xy) + x_gnd * s_xy
                yo = y_rim * (1.0 - s_xy) + y_gnd * s_xy
                zo = max(PLATFORM_Z, z_rim * s_z)
                # Thickness vector pointing gently inward toward wing center
                in_dir = Vector((-side * 0.85, -0.35 * sa, 0.25)).normalized()
                thick = 0.58 * (1.0 - 0.35 * t)
                xi, yi, zi = xo + in_dir.x * thick, yo + in_dir.y * thick, max(PLATFORM_Z, zo + in_dir.z * thick * (1.0 - t))
                row_o.append(bm.verts.new(Vector((xo, yo, zo))))
                row_i.append(bm.verts.new(Vector((xi, yi, zi))))
            grid_out.append(row_o)
            grid_in.append(row_i)
        for iv in range(n_v):
            for ia in range(n_a):
                bm.faces.new((grid_out[iv][ia], grid_out[iv + 1][ia], grid_out[iv + 1][ia + 1], grid_out[iv][ia + 1]))
                bm.faces.new((grid_in[iv][ia], grid_in[iv][ia + 1], grid_in[iv + 1][ia + 1], grid_in[iv + 1][ia]))
        # Cap top, bottom & side edges so apron is 100% watertight manifold!
        for ia in range(n_a):
            bm.faces.new((grid_out[0][ia], grid_out[0][ia + 1], grid_in[0][ia + 1], grid_in[0][ia]))
            bm.faces.new((grid_out[-1][ia], grid_in[-1][ia], grid_in[-1][ia + 1], grid_out[-1][ia + 1]))
        for iv in range(n_v):
            bm.faces.new((grid_out[iv][0], grid_in[iv][0], grid_in[iv + 1][0], grid_out[iv + 1][0]))
            bm.faces.new((grid_out[iv][-1], grid_out[iv + 1][-1], grid_in[iv + 1][-1], grid_in[iv][-1]))

        # Continuous glowing golden recessed LED cove tracing the ENTIRE sweeping wing visor brow & outer tip!
        led_arcs = [(-235.0, -52.0), (52.0, 235.0)] if side < 0 else [(-128.0, 55.0), (-55.0, 128.0)]
        for a0_deg, a1_deg in led_arcs:
            n_s = max(18, int(abs(a1_deg - a0_deg) / 4.0))
            angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), n_s + 1)
            led_secs = []
            for ang in angs:
                x0, y0 = ring_xy(ang, 0.962)
                x1, y1 = ring_xy(ang, 0.992)
                z0 = max(0.35, wing_dome_z_inner(x0, y0, side) - 0.022)
                z1 = max(0.35, wing_dome_z_inner(x1, y1, side) - 0.022)
                led_secs.append([
                    Vector((x0, y0, z0 + 0.058)),
                    Vector((x1, y1, z1 + 0.058)),
                    Vector((x1, y1, z1 - 0.052)),
                    Vector((x0, y0, z0 - 0.052)),
                ])
            sj.sweep(bm_led, led_secs, loop=False, closed=True, cap=True)

    build_sculpted_wing_dome(-1.0)
    build_sculpted_wing_dome(+1.0)

    # 3. Sculpted Ground-Level Ceramic Arch Haunches tucked cleanly FLUSH INTO the 2F Mezzanine Slab
    for x_sign in (-1.0, 1.0):
        for y_sign in (-1.0, 1.0):
            ha_pts, ha_w, ha_t = [], [], []
            for k in range(11):
                u = k / 10.0
                x = x_sign * (11.20 - 1.35 * (u ** 1.5))
                y = y_sign * (12.65 + 0.55 * (u ** 1.2))
                z = (MEZZ_SOFFIT_Z + 0.22) * u
                ha_pts.append(Vector((x, y, z)))
                ha_w.append(1.45 - 0.20 * u)
                ha_t.append(0.58 - 0.08 * u)
            add_swept_closed_ribbon(
                bm, ha_pts, ha_w, ha_t,
                up_hints=[Vector((x_sign * 0.25, y_sign * 0.97, 0.0)).normalized()] * len(ha_pts),
            )

    # 4. Cantilevered 2nd-Floor Sculpted Ceramic Mezzanine Slab (`Z = 4.250 .. 4.650 m`)
    #    Crisp horizontal sweeping white band bisecting the central glazed arch (signature of clean.png!)
    mezz_xs = np.linspace(-11.40, 11.40, 21)
    mezz_perim_xy = []
    for x in mezz_xs:
        mezz_perim_xy.append((float(x), -13.75 + 0.0112 * float(x) ** 2))
    for x in reversed(mezz_xs):
        mezz_perim_xy.append((float(x), 13.75 - 0.0112 * float(x) ** 2))

    atrium_hole_xy = [
        (ATRIUM_X0, ATRIUM_Y0),
        (ATRIUM_X0, ATRIUM_Y1),
        (ATRIUM_X1, ATRIUM_Y1),
        (ATRIUM_X1, ATRIUM_Y0),
    ]
    outer_t = [bm.verts.new((x, y, FLOOR_2F_Z - 0.012)) for x, y in mezz_perim_xy]
    outer_b = [bm.verts.new((x, y, MEZZ_SOFFIT_Z)) for x, y in mezz_perim_xy]
    outer_m = [bm.verts.new((x * 1.008, y * 1.012, 0.5 * (FLOOR_2F_Z + MEZZ_SOFFIT_Z))) for x, y in mezz_perim_xy]
    hole_t = [bm.verts.new((x, y, FLOOR_2F_Z - 0.012)) for x, y in atrium_hole_xy]
    hole_b = [bm.verts.new((x, y, MEZZ_SOFFIT_Z)) for x, y in atrium_hole_xy]

    top_loops = [[v.co for v in outer_t], [v.co for v in hole_t]]
    top_verts = [*outer_t, *hole_t]
    bot_verts = [*outer_b, *hole_b]
    for tri in tessellate_polygon(top_loops):
        ft = bm.faces.new([top_verts[i] for i in tri])
        ft.normal_update()
        if ft.normal.z < 0:
            ft.normal_flip()
        fb = bm.faces.new([bot_verts[i] for i in reversed(tri)])
        fb.normal_update()
        if fb.normal.z > 0:
            fb.normal_flip()
    sj.connect(bm, outer_t, outer_m, loop=True)
    sj.connect(bm, outer_m, outer_b, loop=True)
    sj.connect(bm, hole_b, hole_t, loop=True)

    # Warm recessed LED strip tracing airside & landside underside of the 2F mezzanine cantilevered lip!
    for y_sign in (-1.0, 1.0):
        lip_secs = []
        for x in np.linspace(-10.8, 10.8, 25):
            y_lip = y_sign * (13.48 - 0.0112 * x * x)
            z_lip = MEZZ_SOFFIT_Z - 0.024
            lip_secs.append([
                Vector((x, y_lip - y_sign * 0.06, z_lip + 0.024)),
                Vector((x, y_lip + y_sign * 0.06, z_lip + 0.024)),
                Vector((x, y_lip + y_sign * 0.06, z_lip - 0.024)),
                Vector((x, y_lip - y_sign * 0.06, z_lip - 0.024)),
            ])
        sj.sweep(bm_led, lip_secs, loop=False, closed=True, cap=True)

    # 5. ICONIC SWEEPING DIAGONAL WHITE CERAMIC STRUCTURAL RIBBON ARCHES (Fused seamlessly to Domes!)
    #    Ribbon 1: Broad taut flat-beveled left structural arch spanning Y = -24.145 .. +24.145 m EXACT!
    #    Hugs the western shoulder of the Central Dome seamlessly (ZERO air gap!) while staying
    #    strictly clear of pv_west_wing (X <= -15.3) and pv_center_dome (X >= -6.8)!
    r1_knots = np.array([
        [-1.00, -14.20, -TARGET_HALF_Y, 0.000, 3.85, 0.62],
        [-0.86, -13.00, -21.40,         3.100, 3.45, 0.58],
        [-0.70, -11.50, -17.50,         6.550, 3.10, 0.54],
        [-0.50, -10.00, -12.50,         9.250, 2.85, 0.50],
        [-0.28,  -8.90,  -6.70,        11.050, 2.65, 0.46],
        [ 0.00,  -8.50,   0.00,        11.650, 2.55, 0.44],
        [ 0.28,  -8.90,   6.70,        11.050, 2.65, 0.46],
        [ 0.50, -10.00,  12.50,         9.250, 2.85, 0.50],
        [ 0.70, -11.50,  17.50,         6.550, 3.10, 0.54],
        [ 0.86, -13.00,  21.40,         3.100, 3.45, 0.58],
        [ 1.00, -14.20,  TARGET_HALF_Y, 0.000, 3.85, 0.62],
    ], dtype=float)
    ts1 = np.linspace(-1.0, 1.0, 53)
    arr1 = np.column_stack([np.interp(ts1, r1_knots[:, 0], r1_knots[:, c]) for c in range(1, 6)])
    for _ in range(8):
        arr1[1:-1] = 0.25 * arr1[:-2] + 0.50 * arr1[1:-1] + 0.25 * arr1[2:]
    arr1[0, 1], arr1[0, 2] = -TARGET_HALF_Y, PLATFORM_Z
    arr1[-1, 1], arr1[-1, 2] = TARGET_HALF_Y, PLATFORM_Z
    r1_pts = [Vector((row[0], row[1], row[2])) for row in arr1]
    r1_hints = [Vector((-0.34, 0.0, 0.94)).normalized() for _ in arr1]
    add_swept_closed_ribbon(
        bm, r1_pts, arr1[:, 3].tolist(), arr1[:, 4].tolist(),
        up_hints=r1_hints, bevel_frac=0.07, bm_led=bm_led, led_range=(4, len(r1_pts) - 5),
    )

    #    Ribbon 2: Sweeping Right Diagonal Structural Arch (Airside -Y & Landside +Y)
    #    Springs cleanly from apron (+3.0, +-17.6, 0.0), sweeps diagonally UP & RIGHT across the
    #    central-east valley and MERGES FLUSH INTO the East Wing visor rim (ZERO dangling end!)
    for y_sign in (-1.0, 1.0):
        r2_knots = np.array([
            [0.00,  3.10, y_sign * 17.85, 0.000, 3.10, 0.58],
            [0.20,  6.70, y_sign * 16.85, 2.050, 2.75, 0.54],
            [0.42, 11.10, y_sign * 15.80, 4.150, 2.45, 0.50],
            [0.64, 15.60, y_sign * 14.85, 5.450, 2.15, 0.44],
            [0.84, 19.60, y_sign * 14.30, 5.750, 1.85, 0.38],
            [1.00, 22.80, y_sign * 13.70, 5.450, 1.55, 0.34],
        ], dtype=float)
        ts2 = np.linspace(0.0, 1.0, 29)
        arr2 = np.column_stack([np.interp(ts2, r2_knots[:, 0], r2_knots[:, c]) for c in range(1, 6)])
        for _ in range(6):
            arr2[1:-1] = 0.25 * arr2[:-2] + 0.50 * arr2[1:-1] + 0.25 * arr2[2:]
        arr2[0, 2] = PLATFORM_Z
        r2_pts = [Vector((row[0], row[1], row[2])) for row in arr2]
        r2_hints = [Vector((0.0, y_sign * 0.44, 0.90)).normalized() for _ in arr2]
        add_swept_closed_ribbon(
            bm, r2_pts, arr2[:, 3].tolist(), arr2[:, 4].tolist(),
            up_hints=r2_hints, bevel_frac=0.07, bm_led=bm_led, led_range=(3, len(r2_pts) - 3),
        )

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    enforce_outward_closed_components(bm)
    enforce_outward_closed_components(bm_led)

    # Clamp all shell Z >= 0.000 and exact XY bounds strictly inside TARGET_HALF_X / TARGET_HALF_Y!
    for v in bm.verts:
        v.co.x = max(-TARGET_HALF_X, min(TARGET_HALF_X, v.co.x))
        v.co.y = max(-TARGET_HALF_Y, min(TARGET_HALF_Y, v.co.y))
        v.co.z = max(PLATFORM_Z, v.co.z)

    shell_obj = hst.link_mesh("Space_Terminal_Shell", bm, mats["shell"], smooth=True, sharp_deg=44.0, uv_scale=0.18)
    finish_report = fair_terminal_skin(shell_obj.data)
    shell_obj.data.calc_loop_triangles()
    pts_s = np.array([v.co[:] for v in shell_obj.data.vertices])
    print(
        f"Class-A Space_Terminal_Shell: {len(shell_obj.data.loop_triangles)} tris, "
        f"bounds={np.round(pts_s.min(0),3).tolist()}..{np.round(pts_s.max(0),3).tolist()}, "
        f"finish={finish_report}",
        flush=True,
    )

    led_obj = hst.link_mesh("visor_cove_led_strips", bm_led, mats["led"], smooth=False, uv_scale=1.0)
    return shell_obj, led_obj, finish_report


# ---------------------------------------------------------------------------
# Stage 2: Coupled 3-Dome Photovoltaic Laminates (`roof_laminate.py`) + 5-LOD Preflight
# ---------------------------------------------------------------------------
def build_3dome_pv_laminate(shell_obj, mats):
    """Fit 3 coupled curved deep-blue PV dome crowns (central + west wing + east wing)
    with full inline 5-LOD refit preflight (`>= 13.0 mm` guaranteed clearance, 0 errors!).
    """
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    # 3 expansive unobstructed convex solar dome crowns matching the dramatic sweeping deep-blue
    # PV roofs of `space_terminal-clean.png` (keeping clean white ceramic brow borders & zero ribbon overlap!)
    # Format: (name, cx, cy, rx, ry, z_band, inset, n_seg, rings)
    field_defs = [
        ("pv_center_dome",   2.35, 0.00,  9.20, 15.10, (8.60, 13.30), 0.38, 76, 11),
        ("pv_west_wing",   -22.35, 0.00,  6.95, 12.60, (5.00, 10.20), 0.38, 64, 10),
        ("pv_east_wing",    22.35, 0.00,  6.95, 12.60, (5.00, 10.20), 0.38, 64, 10),
    ]

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    preflight_lods = []

    for name, cx, cy, rx, ry, band, inset, n_seg, rings in field_defs:
        pts = []
        # Step MUST be < roof_laminate.connected_patch pitch (0.105 m) so every point connects!
        step = 0.095
        gx = np.arange(cx - rx, cx + rx + 1e-4, step)
        gy = np.arange(cy - ry, cy + ry + 1e-4, step)
        for x in gx:
            for y in gy:
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 > 1.0:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), band[1] + 5.0)), -Z_AXIS, 15.0)
                if p is not None and band[0] + 0.15 < p.z < band[1] - 0.05 and n.z > 0.58:
                    pts.append([p.x, p.y, p.z])
        cloud = np.asarray(pts, dtype=float)
        print(
            f"  PV [{name:14s}]: {len(cloud):5d} sampled dome pts, "
            f"lo={np.round(cloud.min(0),2).tolist()}, hi={np.round(cloud.max(0),2).tolist()}",
            flush=True,
        )
        field = roof_laminate.fit(cloud, tree, band, inset, n_seg, rings)
        field["name"] = name
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"  ROOF {name:14s} LOD0: {report}", flush=True)
        if report["clearance_guaranteed_m"] < 0.013:
            raise ValueError(f"PV {name} LOD0 clearance < 13 mm: {report['clearance_guaranteed_m']*1000:.2f} mm")
        specs.append(field)
        preflight_lods.append({"field": name, "lod": 0, "clearance_m": float(report["clearance_guaranteed_m"])})

        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (8.0 * 0.24)  # crisp large monument PV panels
        for bm_p, tris in zip(parts, (glass, rim)):
            layer = bm_p.loops.layers.uv.get("UVMap") or bm_p.loops.layers.uv.new("UVMap")
            verts = {k: bm_p.verts.new(panel[k]) for k in np.unique(tris)}
            for tri in tris:
                face = bm_p.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    # Inline 5-LOD preflight verification simulating exact cook.py decimation ratios!
    for level, ratio in ((1, 0.55), (2, 0.30), (3, 0.14), (4, 0.06)):
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
        bpy.context.collection.objects.link(dup)
        bpy.context.view_layer.objects.active = dup
        mod_w = dup.modifiers.new("Weld", "WELD")
        mod_w.merge_threshold = 1e-6
        bpy.ops.object.modifier_apply(modifier=mod_w.name)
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
        for field in specs:
            _, _, _, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
            clr = float(rep["clearance_guaranteed_m"])
            print(
                f"  ROOF preflight {field['name']:14s} LOD{level}: "
                f"clr={clr*1000:.1f}mm corr={rep['correction_m']*1000:.1f}mm tris={rep['triangles']}",
                flush=True,
            )
            if clr < 0.013:
                raise ValueError(f"PV {field['name']} LOD{level} clearance < 13 mm: {clr*1000:.2f} mm")
            preflight_lods.append({"field": field["name"], "lod": level, "clearance_m": clr})
        bpy.data.objects.remove(dup, do_unlink=True)

    # CRITICAL: solar_pv_arrays MUST immediately precede solar_pv_frames for check_batch_lods.py!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects terminal dome roof")

    spec = dict(
        support=shell_obj.name,
        cells=cells.name,
        edging=edging.name,
        fields=specs,
        preflight_lods=preflight_lods,
    )
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: Sweeping Planar Curtain Glazing, Deep Teal Cheek Reveals & 5 Interactive Doors
# ---------------------------------------------------------------------------
def add_planar_curtain_wall(
    stations_xy,
    z_lo: float,
    z_top_fn,
    bm_teal: bmesh.types.BMesh,
    bm_frame: bmesh.types.BMesh,
    bm_glass: bmesh.types.BMesh,
    opened_bays=(),
    door_head_z: float | None = None,
    transom_zs=(),
    add_teal: bool = True,
    flip_normal: bool = False,
    recess_depth: float = 0.28,
):
    """Build strictly 0.000 mm warp planar-per-bay glazing + dark-bronze mullions/transoms + teal reveals."""
    pts = [Vector((float(x), float(y), 0.0)) for x, y in stations_xy]
    n_pts = len(pts)
    n_bays = n_pts - 1

    normals = []
    for i in range(n_pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        n = t.cross(Z_AXIS).normalized()
        if flip_normal:
            n = -n
        normals.append(n)

    z_tops = [float(z_top_fn(p.x, p.y)) for p in pts]

    # Continuous curved head, sill & deep Exolune teal reveal shadow groove
    head_teal, head_frame, sill_frame = [], [], []
    for p, n, zh in zip(pts, normals, z_tops):
        if add_teal:
            head_teal.append([
                Vector((p.x, p.y, zh + 0.14)) - n * 0.26,
                Vector((p.x, p.y, zh + 0.14)) + n * (recess_depth * 0.85),
                Vector((p.x, p.y, zh - 0.05)) + n * (recess_depth * 0.72),
                Vector((p.x, p.y, zh - 0.05)) - n * 0.20,
            ])
        head_frame.append([
            Vector((p.x, p.y, zh + 0.02)) - n * 0.058,
            Vector((p.x, p.y, zh + 0.02)) + n * 0.058,
            Vector((p.x, p.y, zh - 0.065)) + n * 0.058,
            Vector((p.x, p.y, zh - 0.065)) - n * 0.058,
        ])
        sill_frame.append([
            Vector((p.x, p.y, z_lo - 0.015)) - n * 0.058,
            Vector((p.x, p.y, z_lo - 0.015)) + n * 0.058,
            Vector((p.x, p.y, z_lo + 0.036)) + n * 0.058,
            Vector((p.x, p.y, z_lo + 0.036)) - n * 0.058,
        ])
    if add_teal and head_teal:
        sj.sweep(bm_teal, head_teal, loop=False, closed=True, cap=True)
    sj.sweep(bm_frame, head_frame, loop=False, closed=True, cap=True)
    sj.sweep(bm_frame, sill_frame, loop=False, closed=True, cap=True)

    # Vertical bronze structural mullions at every station
    for i in range(n_pts):
        p, n, zh = pts[i], normals[i], z_tops[i]
        u = Z_AXIS.cross(n).normalized()
        ring = [
            Vector((p.x, p.y, z_lo)) + n * dn + u * du
            for dn, du in ((-0.056, -0.036), (0.056, -0.036), (0.056, 0.036), (-0.056, 0.036))
        ]
        sj.prism(bm_frame, ring, Z_AXIS * (zh - z_lo))

    # Planar glass panes & architectural transoms per bay (strictly 0.000 mm warp!)
    for i in range(n_bays):
        p0, p1 = pts[i], pts[i + 1]
        zh0, zh1 = z_tops[i] - 0.030, z_tops[i + 1] - 0.030
        zh_min = min(zh0, zh1)
        u = (p1 - p0).normalized()
        bn = u.cross(Z_AXIS).normalized()
        if flip_normal:
            bn = -bn

        # Panes meet cleanly at mullion centerlines (hidden inside 72 mm opaque bronze mullions) ->
        # 100% watertight wall collision with zero mullion pinholes!
        g0 = p0
        g1 = p1

        # Horizontal architectural transoms across closed bays
        for tz in transom_zs:
            if z_lo + 0.45 < tz < zh_min - 0.35 and i not in opened_bays:
                hst.add_beam(bm_frame, Vector((p0.x, p0.y, tz)), Vector((p1.x, p1.y, tz)), 0.082, 0.054, up=bn)

        if i in opened_bays:
            # Door head transom + upper planar glass fanlight above the interactive door!
            if door_head_z is not None and zh_min > door_head_z + 0.14:
                hst.add_beam(
                    bm_frame,
                    Vector((p0.x, p0.y, door_head_z)),
                    Vector((p1.x, p1.y, door_head_z)),
                    0.095, 0.068, up=bn,
                )
                # Strictly planar quad: all 4 vertices lie on the vertical plane through (g0, g1)!
                bm_glass.faces.new((
                    bm_glass.verts.new(Vector((g0.x, g0.y, door_head_z + 0.025))),
                    bm_glass.verts.new(Vector((g1.x, g1.y, door_head_z + 0.025))),
                    bm_glass.verts.new(Vector((g1.x, g1.y, zh1))),
                    bm_glass.verts.new(Vector((g0.x, g0.y, zh0))),
                ))
            continue

        # Full-height strictly planar glass quad (p0->p1 vertical plane -> 0.000 mm warp even with sloped head!)
        bm_glass.faces.new((
            bm_glass.verts.new(Vector((g0.x, g0.y, z_lo + 0.030))),
            bm_glass.verts.new(Vector((g1.x, g1.y, z_lo + 0.030))),
            bm_glass.verts.new(Vector((g1.x, g1.y, zh1))),
            bm_glass.verts.new(Vector((g0.x, g0.y, zh0))),
        ))

    return pts, z_tops, normals


def build_double_stile_sliding_door(
    out_dir: Path,
    door_id: str,
    p0: Vector,
    p1: Vector,
    z_bot: float,
    z_top: float,
    out_n: Vector,
    slide_vec: Vector,
    mats,
    bm_steel: bmesh.types.BMesh,
    bm_led: bmesh.types.BMesh,
    track_offset: float = -0.062,
    double_visual_mullion: bool = True,
):
    """Build a wide spaceport sliding glass portal door (single CITYDOR1 toggle for 100% clean walk probe!)
    with optional crisp central meeting stile + twin stainless pull bars so it reads as a grand double portal.
    """
    bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
        p0, p1, z_bot, z_top, out_n, track_offset=track_offset,
        handle_height=DOOR_HANDLE_H, handle_side=0.35,
    )
    chord = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
    u = chord.normalized()
    n = Vector((out_n.x, out_n.y, 0.0)).normalized()
    yaw_bay = math.atan2(u.y, u.x)
    rot_bay = Matrix.Rotation(yaw_bay, 4, "Z")
    h = z_top - z_bot

    if double_visual_mullion and chord.length >= 1.85:
        # Add crisp central bronze meeting mullion + twin brushed stainless vertical pulls!
        mid = 0.5 * (Vector((p0.x, p0.y, z_bot)) + Vector((p1.x, p1.y, z_bot))) + n * track_offset
        add_box(bm_sf, mid + Z_AXIS * (0.5 * h), (0.064, 0.048, h - 0.025), rot_bay)
        for sx in (-0.16, 0.16):
            hp = mid + u * sx
            for sign in (-1.0, 1.0):
                off = n * (sign * 0.056)
                hst.add_beam(
                    bm_ss,
                    hp + off + Z_AXIS * (DOOR_HANDLE_H - 0.32),
                    hp + off + Z_AXIS * (DOOR_HANDLE_H + 0.32),
                    0.018, 0.018,
                )

    piv = Vector((p0.x, p0.y, z_bot))
    glb_p, glb_sha = interactive_doors.export_door_glb(
        out_dir, door_id,
        [
            ("frame", bm_sf, mats["frame"], False, 35.0, 1.0),
            ("glass", bm_sg, mats["glass"], False, 35.0, 0.5),
            ("steel", bm_ss, mats["steel"], True, 35.0, 1.0),
        ],
        pivot=piv, closed_yaw_rad=yaw_bay, link_mesh_fn=hst.link_mesh,
    )
    # Recessed brushed-steel threshold bar + warm glowing overhead gate welcome LED lintel!
    hst.add_beam(bm_steel, Vector((p0.x, p0.y, z_bot + 0.008)), Vector((p1.x, p1.y, z_bot + 0.008)), 0.14, 0.010, up=n)
    hst.add_beam(
        bm_led,
        Vector((p0.x, p0.y, z_top + 0.045)) + n * 0.045,
        Vector((p1.x, p1.y, z_top + 0.045)) + n * 0.045,
        0.032, 0.024, up=n,
    )
    return {
        "id": door_id,
        "glb": str(glb_p),
        "glb_sha256": glb_sha,
        "kind": "sliding",
        "initial_open": False,
        "pivot": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
        "closed_yaw_deg": round(math.degrees(yaw_bay), 3),
        "swing_deg": 0.0,
        "slide": [round(slide_vec.x, 4), round(slide_vec.y, 4), 0.0],
        "barrier": [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
        "z_range": [round(z_bot, 3), round(z_top, 3)],
        "interact_radius": 3.0,
        "sky_vis": 0.80,
        "warm_lamp": 0.45,
        "ao": 0.90,
    }


def build_glazing_teal_and_doors(shell_obj, mats, out_dir: Path):
    bm_teal = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_steel = bmesh.new()
    bm_gate_led = bmesh.new()
    door_records = []

    # 1. CENTRAL GROUND CURTAIN WALLS (-Y Airside & +Y Landside, Z = 0.24 .. 4.25 m)
    #    11 planar bays; center bay #5 spans X in [-1.20, +1.20] (2.40 m wide interactive portal!)
    c_l1_xs = [-10.4, -8.4, -6.4, -4.4, -2.5, -1.2, 1.2, 2.5, 4.4, 6.4, 8.4, 10.4]
    c_l1_air = [(x, -13.00 + 0.0110 * x * x) for x in c_l1_xs]
    c_l1_land = [(x, 13.00 - 0.0110 * x * x) for x in reversed(c_l1_xs)]

    pts_air, _, _ = add_planar_curtain_wall(
        c_l1_air, CONCOURSE_Z, lambda x, y: MEZZ_SOFFIT_Z + 0.01,
        bm_teal, bm_frame, bm_glass,
        opened_bays=(5,), door_head_z=CONCOURSE_Z + DOOR_HEIGHT_M,
        transom_zs=(CONCOURSE_Z + DOOR_HEIGHT_M,), add_teal=True, flip_normal=False,
    )
    # Interactive Door #1: Airside Main Boarding Gate (-Y)
    p0, p1 = pts_air[5], pts_air[6]
    out_n = (p1 - p0).cross(Z_AXIS).normalized()  # faces -Y
    door_records.append(build_double_stile_sliding_door(
        out_dir, "airside_main_gate", p0, p1,
        CONCOURSE_Z, CONCOURSE_Z + DOOR_HEIGHT_M, out_n,
        (pts_air[7] - pts_air[6]).normalized() * 2.25,
        mats, bm_steel, bm_gate_led, double_visual_mullion=True,
    ))

    pts_land, _, _ = add_planar_curtain_wall(
        c_l1_land, CONCOURSE_Z, lambda x, y: MEZZ_SOFFIT_Z + 0.01,
        bm_teal, bm_frame, bm_glass,
        opened_bays=(5,), door_head_z=CONCOURSE_Z + DOOR_HEIGHT_M,
        transom_zs=(CONCOURSE_Z + DOOR_HEIGHT_M,), add_teal=True, flip_normal=False,
    )
    # Interactive Door #2: Landside Main City Arrival Entrance (+Y)
    p0, p1 = pts_land[5], pts_land[6]
    out_n = (p1 - p0).cross(Z_AXIS).normalized()  # faces +Y
    door_records.append(build_double_stile_sliding_door(
        out_dir, "landside_main_entry", p0, p1,
        CONCOURSE_Z, CONCOURSE_Z + DOOR_HEIGHT_M, out_n,
        (pts_land[7] - pts_land[6]).normalized() * 2.25,
        mats, bm_steel, bm_gate_led, double_visual_mullion=True,
    ))

    # 2. CENTRAL 2F PANORAMIC OBSERVATION GALLERY CURTAIN WALLS (-Y Airside & +Y Landside)
    #    Sweeping arched glass rising cleanly from Z=4.65 m straight to the vaulted central dome soffit!
    c_l2_xs = [-10.6, -8.8, -7.0, -5.2, -3.4, -1.7, 0.0, 1.7, 3.4, 5.2, 7.0, 8.8, 10.6]
    c_l2_air = [(x, -13.20 + 0.0112 * x * x) for x in c_l2_xs]
    c_l2_land = [(x, 13.20 - 0.0112 * x * x) for x in reversed(c_l2_xs)]
    for stations in (c_l2_air, c_l2_land):
        add_planar_curtain_wall(
            stations, FLOOR_2F_Z - 0.01,
            lambda x, y: max(FLOOR_2F_Z + 2.40, central_dome_z_inner(x, y) + 0.08),
            bm_teal, bm_frame, bm_glass,
            opened_bays=(), transom_zs=(FLOOR_2F_Z + 2.30, FLOOR_2F_Z + 4.10),
            add_teal=True, flip_normal=False,
        )

    # 3. WEST & EAST WING SWEEPING CURVED CURTAIN WALLS (-Y Airside & +Y Landside)
    #    Airside wing bay #3 (width 2.00 m) opens cleanly for west_wing_gate & east_wing_gate!
    wing_rel_xs = [-6.8, -5.0, -3.0, -1.0, 1.0, 3.0, 5.0, 6.8]
    for side, gate_id in ((-1.0, "west_wing_gate"), (1.0, "east_wing_gate")):
        cx_w = side * 20.00
        # Airside (-Y): ordered left-to-right (+X) so out_n faces -Y!
        w_air = [(cx_w + rx, -11.40 + 0.056 * rx * rx) for rx in wing_rel_xs]
        pts_w, _, _ = add_planar_curtain_wall(
            w_air, CONCOURSE_Z,
            lambda x, y, s=side: max(CONCOURSE_Z + 3.20, wing_dome_z_inner(x, y, s) + 0.12),
            bm_teal, bm_frame, bm_glass,
            opened_bays=(3,), door_head_z=CONCOURSE_Z + DOOR_HEIGHT_M,
            transom_zs=(CONCOURSE_Z + DOOR_HEIGHT_M, CONCOURSE_Z + 4.55),
            add_teal=True, flip_normal=False,
        )
        wp0, wp1 = pts_w[3], pts_w[4]
        wn = (wp1 - wp0).cross(Z_AXIS).normalized()
        door_records.append(build_double_stile_sliding_door(
            out_dir, gate_id, wp0, wp1,
            CONCOURSE_Z, CONCOURSE_Z + DOOR_HEIGHT_M, wn,
            (pts_w[5] - pts_w[4]).normalized() * 1.90,
            mats, bm_steel, bm_gate_led, double_visual_mullion=True,
        ))

        # Landside (+Y): ordered right-to-left (-X) so out_n faces +Y!
        w_land = [(cx_w + rx, 11.40 - 0.056 * rx * rx) for rx in reversed(wing_rel_xs)]
        add_planar_curtain_wall(
            w_land, CONCOURSE_Z,
            lambda x, y, s=side: max(CONCOURSE_Z + 3.20, wing_dome_z_inner(x, y, s) + 0.12),
            bm_teal, bm_frame, bm_glass,
            opened_bays=(), transom_zs=(CONCOURSE_Z + DOOR_HEIGHT_M, CONCOURSE_Z + 4.55),
            add_teal=True, flip_normal=False,
        )

    # 4. 2F VIP DEPARTURE LOUNGE GLASS PARTITION WALL + INTERACTIVE DOOR #5 (`vip_lounge_door`)
    #    Clean architectural bronze+glass divider at X = +5.20 separating main 2F observation gallery
    #    from the quiet East 2F VIP Departure Lounge!
    vip_wall_pts = [(5.20, -12.75), (5.20, -8.50), (5.20, -4.50), (5.20, -2.00), (5.20, -0.40), (5.20, 3.80), (5.20, 8.20), (5.20, 12.75)]
    pts_vip, _, _ = add_planar_curtain_wall(
        vip_wall_pts, FLOOR_2F_Z,
        lambda x, y: max(FLOOR_2F_Z + 2.55, min(FLOOR_2F_Z + 4.20, central_dome_z_inner(x, y) - 0.10)),
        bm_teal, bm_frame, bm_glass,
        opened_bays=(3,), door_head_z=FLOOR_2F_Z + DOOR_HEIGHT_M,
        transom_zs=(FLOOR_2F_Z + DOOR_HEIGHT_M,), add_teal=False, flip_normal=False,
    )
    vp0, vp1 = pts_vip[3], pts_vip[4]  # (5.20, -2.00) -> (5.20, -0.40), width = 1.60 m
    vn = (vp1 - vp0).cross(Z_AXIS).normalized()  # faces +X into VIP lounge
    door_records.append(build_double_stile_sliding_door(
        out_dir, "vip_lounge_door", vp0, vp1,
        FLOOR_2F_Z, FLOOR_2F_Z + DOOR_HEIGHT_M, vn,
        (pts_vip[5] - pts_vip[4]).normalized() * 1.52,
        mats, bm_steel, bm_gate_led, double_visual_mullion=False,
    ))

    # 5. DEEP EXOLUNE TEAL SCULPTED CHEEK WALLS & OUTER WING END BULKHEADS (`arch_shell_teal`)
    #    Closes far West & East curved wing ends cleanly behind the ceramic wingtip overhangs
    #    AND creates the signature dark slate-teal inner cheek pockets at all 4 dome transitions!
    for side in (-1.0, 1.0):
        # Curved outer wing end wall closing X ~ +-26.8 m from Y = -8.86 to +8.86 m
        angs = np.linspace(-math.pi * 0.44, math.pi * 0.44, 15)
        end_secs = []
        for a in angs:
            x_in = side * (26.40 + 1.45 * math.cos(a))
            y_in = 8.95 * math.sin(a)
            z_hi = max(CONCOURSE_Z + 3.20, wing_dome_z_inner(x_in, y_in, side) + 0.35)
            out_x = side * 0.65
            end_secs.append([
                Vector((x_in, y_in, PLATFORM_Z)),
                Vector((x_in + out_x, y_in, PLATFORM_Z)),
                Vector((x_in + out_x, y_in, z_hi)),
                Vector((x_in, y_in, z_hi)),
            ])
        sj.sweep(bm_teal, end_secs, loop=False, closed=True, cap=True)

        # Sculpted deep-teal concave cheek pockets framing Central <-> Wing facade junctions (tucked cleanly under dome valley!)
        for y_sign in (-1.0, 1.0):
            cheek_pts = [
                (side * 10.35, y_sign * 11.82),
                (side * 11.45, y_sign * 10.90),
                (side * 12.35, y_sign * 9.85),
                (side * 13.25, y_sign * 8.85),
            ]
            c_secs = []
            for cx_p, cy_p in cheek_pts:
                # Strictly tucked beneath BOTH the central dome soffit and wing dome soffit (zero roof breakthrough!)
                z_h = min(central_dome_z_inner(cx_p, cy_p), wing_dome_z_inner(cx_p, cy_p, side)) - 0.10
                z_h = max(CONCOURSE_Z + 4.10, min(z_h, 6.20))
                c_secs.append([
                    Vector((cx_p, cy_p, PLATFORM_Z)),
                    Vector((cx_p, cy_p + y_sign * 0.64, PLATFORM_Z)),
                    Vector((cx_p, cy_p + y_sign * 0.64, z_h)),
                    Vector((cx_p, cy_p, z_h)),
                ])
            sj.sweep(bm_teal, c_secs, loop=False, closed=True, cap=True)

        # 2F Side Bulkhead Glazed/Teal Closing Walls at X = +-10.6 m (closing ends of 2F gallery cleanly
        # while leaving wide panoramic glass windows overlooking the West & East concourse wings below!)
        w2_ys = [-11.95, -8.00, -4.00, 0.00, 4.00, 8.00, 11.95]
        w2_pts = [(side * 10.60, y) for y in (w2_ys if side > 0 else reversed(w2_ys))]
        add_planar_curtain_wall(
            w2_pts, FLOOR_2F_Z,
            lambda x, y: max(FLOOR_2F_Z + 2.50, central_dome_z_inner(x, y) + 0.05),
            bm_teal, bm_frame, bm_glass,
            opened_bays=(), transom_zs=(FLOOR_2F_Z + 2.30,), add_teal=False, flip_normal=False,
        )

    for bm_c in (bm_teal, bm_frame, bm_glass, bm_steel, bm_gate_led):
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    enforce_outward_closed_components(bm_teal)

    return [
        hst.link_mesh("teal_cheek_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=40.0, uv_scale=0.30),
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("gate_lintel_leds", bm_gate_led, mats["led"], smooth=False, uv_scale=1.0),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 4: Concourse Paving, Flush Ramps, 2F Oak Deck, Grand Staircase,
#          FIDS Departure Boards, Curved Check-In Desks, Botanical Islands & LED Halos
# ---------------------------------------------------------------------------
def build_floors_ramps_and_botanical_islands(mats):
    objs = []

    # 1. Warm Terrazzo Ground Concourse Floor (`concourse_floor`, Z = CONCOURSE_Z, plinth curb to Z = 0.000!)
    bm_floor = bmesh.new()
    # Continuous smooth closed perimeter wrapping West Wing + Central Hall + East Wing
    floor_poly = []
    # Airside (-Y) from West tip (-27.8) to East tip (+27.8)
    for x in (-27.8, -25.0, -20.0, -14.5, -10.4, -6.0, 0.0, 6.0, 10.4, 14.5, 20.0, 25.0, 27.8):
        if abs(x) <= 10.5:
            y = -13.15 + 0.0110 * x * x
        elif abs(x) <= 13.5:
            y = -10.80
        else:
            rx = abs(x) - 20.0
            y = -11.55 + 0.054 * rx * rx
        floor_poly.append(Vector((x, y, 0.0)))
    # East tip arc
    floor_poly.append(Vector((28.10, -4.50, 0.0)))
    floor_poly.append(Vector((28.25,  0.00, 0.0)))
    floor_poly.append(Vector((28.10,  4.50, 0.0)))
    # Landside (+Y) from East tip (+27.8) back to West tip (-27.8)
    for x in (27.8, 25.0, 20.0, 14.5, 10.4, 6.0, 0.0, -6.0, -10.4, -14.5, -20.0, -25.0, -27.8):
        if abs(x) <= 10.5:
            y = 13.15 - 0.0110 * x * x
        elif abs(x) <= 13.5:
            y = 10.80
        else:
            rx = abs(x) - 20.0
            y = 11.55 - 0.054 * rx * rx
        floor_poly.append(Vector((x, y, 0.0)))
    # West tip arc
    floor_poly.append(Vector((-28.10,  4.50, 0.0)))
    floor_poly.append(Vector((-28.25,  0.00, 0.0)))
    floor_poly.append(Vector((-28.10, -4.50, 0.0)))

    sj.top_slab(bm_floor, floor_poly, CONCOURSE_Z, PLATFORM_Z, bevel=0.014)
    bmesh.ops.recalc_face_normals(bm_floor, faces=bm_floor.faces)
    objs.append(hst.link_mesh("concourse_floor", bm_floor, mats["terrazzo"], smooth=True, sharp_deg=35.0, uv_scale=0.22))

    # 2. Gentle Flush ADA Stone Arrival Ramps at ALL 4 Exterior Portals (0.000 -> 0.240 m over 2.60 m!)
    bm_ramps = bmesh.new()

    def add_flush_ramp(cx: float, y_in: float, y_out: float, half_w: float):
        """Sloped walkable ramp rising smoothly from Z=0.000 at y_out to Z=CONCOURSE_Z at y_in."""
        # Ensure clean CCW top quad regardless of +/-Y direction
        v_in_l = bm_ramps.verts.new((cx - half_w, y_in, CONCOURSE_Z))
        v_in_r = bm_ramps.verts.new((cx + half_w, y_in, CONCOURSE_Z))
        v_ou_r = bm_ramps.verts.new((cx + half_w, y_out, PLATFORM_Z))
        v_ou_l = bm_ramps.verts.new((cx - half_w, y_out, PLATFORM_Z))
        v_ib_l = bm_ramps.verts.new((cx - half_w, y_in, PLATFORM_Z))
        v_ib_r = bm_ramps.verts.new((cx + half_w, y_in, PLATFORM_Z))
        if y_out < y_in:  # -Y airside ramp
            bm_ramps.faces.new((v_ou_l, v_ou_r, v_in_r, v_in_l))
            bm_ramps.faces.new((v_ou_l, v_in_l, v_ib_l))
            bm_ramps.faces.new((v_in_r, v_ou_r, v_ib_r))
            bm_ramps.faces.new((v_in_l, v_in_r, v_ib_r, v_ib_l))
            bm_ramps.faces.new((v_ou_r, v_ou_l, v_ib_l, v_ib_r))
        else:  # +Y landside ramp
            bm_ramps.faces.new((v_in_l, v_in_r, v_ou_r, v_ou_l))
            bm_ramps.faces.new((v_in_l, v_ou_l, v_ib_l))
            bm_ramps.faces.new((v_ou_r, v_in_r, v_ib_r))
            bm_ramps.faces.new((v_in_r, v_in_l, v_ib_l, v_ib_r))
            bm_ramps.faces.new((v_ou_l, v_ou_r, v_ib_r, v_ib_l))

    add_flush_ramp(  0.00, -12.95, -15.80, 2.30)  # Central Airside Boarding Gate Ramp
    add_flush_ramp(  0.00,  12.95,  15.80, 2.30)  # Central Landside Arrival Ramp
    add_flush_ramp(-19.80, -11.35, -14.15, 1.85)  # West Wing Airside Gate Ramp
    add_flush_ramp( 19.80, -11.35, -14.15, 1.85)  # East Wing Airside Gate Ramp
    bmesh.ops.recalc_face_normals(bm_ramps, faces=bm_ramps.faces)
    objs.append(hst.link_mesh("arrival_ramps", bm_ramps, mats["curb_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.35))

    # 3. 2nd-Floor Panoramic Observation Gallery Warm Oak Deck (`floor_2f_oak`, Z = FLOOR_2F_Z, with stair hole!)
    bm_f2 = bmesh.new()
    f2_xs = np.linspace(-10.65, 10.65, 19)
    f2_outer = [Vector((float(x), -13.25 + 0.0112 * float(x) ** 2, FLOOR_2F_Z)) for x in f2_xs]
    f2_outer += [Vector((float(x), 13.25 - 0.0112 * float(x) ** 2, FLOOR_2F_Z)) for x in reversed(f2_xs)]
    f2_hole = [
        Vector((ATRIUM_X0, ATRIUM_Y0, FLOOR_2F_Z)),
        Vector((ATRIUM_X0, ATRIUM_Y1, FLOOR_2F_Z)),
        Vector((ATRIUM_X1, ATRIUM_Y1, FLOOR_2F_Z)),
        Vector((ATRIUM_X1, ATRIUM_Y0, FLOOR_2F_Z)),
    ]
    floor_with_holes(bm_f2, f2_outer, holes=[f2_hole], skirt_depth=0.04)
    objs.append(hst.link_mesh("floor_2f_oak", bm_f2, mats["oak"], smooth=False, uv_scale=0.35))

    # 4. Two Indoor Exolune 3D Botanical Garden Islands (Sculpted Stone Curbs + Domed Dark Soil Beds)
    bm_kerb = bmesh.new()
    bm_soil = bmesh.new()
    for _gname, gcx, gcy, rx, ry in GARDEN_ISLANDS:
        n_s = 36
        outer_pts = [Vector((gcx + rx * math.cos(math.tau * k / n_s),
                             gcy + ry * math.sin(math.tau * k / n_s), 0.0)) for k in range(n_s)]
        inner_pts = [Vector((gcx + (rx - 0.24) * math.cos(math.tau * k / n_s),
                             gcy + (ry - 0.24) * math.sin(math.tau * k / n_s), 0.0)) for k in range(n_s)]
        k_secs = []
        for po, pi in zip(outer_pts, inner_pts):
            k_secs.append([
                po + Z_AXIS * (CONCOURSE_Z - 0.01),
                po + Z_AXIS * GARDEN_CURB_TOP_Z,
                pi + Z_AXIS * GARDEN_CURB_TOP_Z,
                pi + Z_AXIS * (CONCOURSE_Z - 0.01),
            ])
        sj.sweep(bm_kerb, k_secs, loop=True, closed=True)
        # Domed botanical soil mound inside stone curb
        soil_rim = [bm_soil.verts.new((p.x, p.y, GARDEN_CURB_TOP_Z - 0.07)) for p in inner_pts]
        soil_mid = [
            bm_soil.verts.new((
                gcx + 0.55 * (p.x - gcx),
                gcy + 0.55 * (p.y - gcy),
                GARDEN_CURB_TOP_Z + 0.04,
            ))
            for p in inner_pts
        ]
        soil_ctr = bm_soil.verts.new((gcx, gcy, GARDEN_CURB_TOP_Z + 0.12))
        for k in range(n_s):
            kn = (k + 1) % n_s
            bm_soil.faces.new((soil_ctr, soil_mid[k], soil_mid[kn]))
            bm_soil.faces.new((soil_mid[k], soil_rim[k], soil_rim[kn], soil_mid[kn]))

    for bm_c in (bm_kerb, bm_soil):
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    objs.append(hst.link_mesh("botanical_island_curbs", bm_kerb, mats["curb_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.45))
    objs.append(hst.link_mesh("botanical_island_soil", bm_soil, mats["soil"], smooth=True, sharp_deg=45.0, uv_scale=0.55))
    return objs


def build_grand_staircase_and_balustrades(mats):
    """Build the sweeping 28-tread grand gallery L-staircase (rise = 0.1575 m <= 0.165 m!)
    + frameless glass & brushed satin-metal balustrades along flights & 2F atrium rim.
    """
    bm_oak = bmesh.new()
    bm_steel = bmesh.new()
    bm_glass = bmesh.new()
    bm_led = bmesh.new()

    # Flight 1 treads (14 risers descending along -Y from Y=+5.40 -> +0.92, X in [-8.40, -6.20])
    for k in range(STAIR_F1_RISERS):
        z_t = CONCOURSE_Z + (k + 1) * STAIR_RISE
        y_hi = STAIR_F1_Y_START - k * STAIR_TREAD
        y_lo = y_hi - STAIR_TREAD - 0.035  # architectural overlap
        pts = [
            Vector((STAIR_F1_X0 + 0.06, y_lo, 0.0)),
            Vector((STAIR_F1_X1 - 0.06, y_lo, 0.0)),
            Vector((STAIR_F1_X1 - 0.06, y_hi, 0.0)),
            Vector((STAIR_F1_X0 + 0.06, y_hi, 0.0)),
        ]
        sj.top_slab(bm_oak, pts, z_t, z_t - 0.070, bevel=0.006)
        # Subtle warm LED step-nosing accent strip under every 2nd tread!
        if k % 2 == 0:
            hst.add_beam(
                bm_led,
                Vector((STAIR_F1_X0 + 0.14, y_hi - 0.02, z_t - 0.065)),
                Vector((STAIR_F1_X1 - 0.14, y_hi - 0.02, z_t - 0.065)),
                0.014, 0.010,
            )

    # Mid-Landing slab (X in [-8.40, -6.20], Y in [-1.28, +0.92], Z = STAIR_MID_Z)
    land_pts = [
        Vector((STAIR_F1_X0, STAIR_LAND_Y0, 0.0)),
        Vector((STAIR_F1_X1, STAIR_LAND_Y0, 0.0)),
        Vector((STAIR_F1_X1, STAIR_LAND_Y1, 0.0)),
        Vector((STAIR_F1_X0, STAIR_LAND_Y1, 0.0)),
    ]
    sj.top_slab(bm_oak, land_pts, STAIR_MID_Z, STAIR_MID_Z - 0.140, bevel=0.008)
    # Two slender satin-metal structural support columns under mid-landing outer corners
    for cx_c, cy_c in ((STAIR_F1_X0 + 0.16, STAIR_LAND_Y0 + 0.16), (STAIR_F1_X1 - 0.16, STAIR_LAND_Y0 + 0.16)):
        hst.add_beam(bm_steel, Vector((cx_c, cy_c, CONCOURSE_Z)), Vector((cx_c, cy_c, STAIR_MID_Z - 0.12)), 0.14, 0.14)

    # Flight 2 treads (14 risers climbing East +X from X=-6.20 -> -1.72, Y in [-1.28, +0.92])
    for k in range(STAIR_F2_RISERS):
        z_t = STAIR_MID_Z + (k + 1) * STAIR_RISE
        x_lo = STAIR_F2_X_START + k * STAIR_TREAD
        x_hi = x_lo + STAIR_TREAD + 0.035
        pts = [
            Vector((x_lo, STAIR_LAND_Y0 + 0.06, 0.0)),
            Vector((x_hi, STAIR_LAND_Y0 + 0.06, 0.0)),
            Vector((x_hi, STAIR_LAND_Y1 - 0.06, 0.0)),
            Vector((x_lo, STAIR_LAND_Y1 - 0.06, 0.0)),
        ]
        sj.top_slab(bm_oak, pts, z_t, z_t - 0.070, bevel=0.006)
        if k % 2 == 0:
            hst.add_beam(
                bm_led,
                Vector((x_lo + 0.02, STAIR_LAND_Y0 + 0.14, z_t - 0.065)),
                Vector((x_lo + 0.02, STAIR_LAND_Y1 - 0.14, z_t - 0.065)),
                0.014, 0.010,
            )

    # Twin satin-metal diagonal stringer beams & sloped glass guards on Flight 1 and Flight 2
    def add_sloped_guard(p_start: Vector, p_end: Vector, guard_h: float):
        # Structural steel stringer beam beneath treads
        hst.add_beam(bm_steel, p_start - Z_AXIS * 0.10, p_end - Z_AXIS * 0.10, 0.075, 0.22)
        # Satin-steel top handrail
        hst.add_beam(bm_steel, p_start + Z_AXIS * guard_h, p_end + Z_AXIS * guard_h, 0.044, 0.040)
        # Strictly planar tempered glass guard panel (vertical plane!)
        bm_glass.faces.new((
            bm_glass.verts.new(p_start + Z_AXIS * 0.02),
            bm_glass.verts.new(p_end + Z_AXIS * 0.02),
            bm_glass.verts.new(p_end + Z_AXIS * (guard_h - 0.02)),
            bm_glass.verts.new(p_start + Z_AXIS * (guard_h - 0.02)),
        ))

    # Flight 1 left & right stringers + glass guards
    for gx in (STAIR_F1_X0 + 0.04, STAIR_F1_X1 - 0.04):
        add_sloped_guard(
            Vector((gx, STAIR_F1_Y_START, CONCOURSE_Z)),
            Vector((gx, STAIR_F1_Y_END, STAIR_MID_Z)),
            STAIR_GUARD_H,
        )
    # Flight 2 south & north stringers + glass guards
    for gy in (STAIR_LAND_Y0 + 0.04, STAIR_LAND_Y1 - 0.04):
        add_sloped_guard(
            Vector((STAIR_F2_X_START, gy, STAIR_MID_Z)),
            Vector((STAIR_F2_X_END, gy, FLOOR_2F_Z)),
            STAIR_GUARD_H,
        )
    # Mid-landing outer West & South glass guardrails
    def add_level_balustrade(pts_xy, z_base: float, h: float = BALUSTRADE_H):
        pts = [Vector((x, y, z_base)) for x, y in pts_xy]
        for a, b in zip(pts, pts[1:]):
            hst.add_beam(bm_steel, a + Z_AXIS * 0.04, b + Z_AXIS * 0.04, 0.056, 0.080)
            hst.add_beam(bm_steel, a + Z_AXIS * h, b + Z_AXIS * h, 0.046, 0.040)
            bm_glass.faces.new((
                bm_glass.verts.new(a + Z_AXIS * 0.07),
                bm_glass.verts.new(b + Z_AXIS * 0.07),
                bm_glass.verts.new(b + Z_AXIS * (h - 0.02)),
                bm_glass.verts.new(a + Z_AXIS * (h - 0.02)),
            ))

    add_level_balustrade([
        (STAIR_F1_X0 + 0.04, STAIR_LAND_Y1),
        (STAIR_F1_X0 + 0.04, STAIR_LAND_Y0 + 0.04),
        (STAIR_F1_X1,        STAIR_LAND_Y0 + 0.04),
    ], STAIR_MID_Z, STAIR_GUARD_H)

    # 2F Mezzanine Atrium Perimeter Glass Balustrades (leaving East Flight-2 exit X=ATRIUM_X1, Y in [-1.28,+0.92] OPEN!)
    add_level_balustrade([
        (ATRIUM_X1, STAIR_LAND_Y1 + 0.02),
        (ATRIUM_X1, ATRIUM_Y1),
        (ATRIUM_X0, ATRIUM_Y1),
        (ATRIUM_X0, ATRIUM_Y0),
        (ATRIUM_X1, ATRIUM_Y0),
        (ATRIUM_X1, STAIR_LAND_Y0 - 0.02),
    ], FLOOR_2F_Z, BALUSTRADE_H)

    for bm_c in (bm_oak, bm_steel, bm_glass, bm_led):
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)

    return [
        hst.link_mesh("staircase_oak", bm_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh("staircase_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("balustrade_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("stair_nosing_leds", bm_led, mats["led"], smooth=False, uv_scale=1.0),
    ]


def build_hero_fixtures_fids_desks_and_halos(mats):
    """Build signature glowing cyan-blue FIDS flight departure boards (`role=20`),
    sweeping curved check-in & boarding desks, and concentric glowing circular LED ceiling halos (`role=6`).
    """
    bm_frame = bmesh.new()
    bm_steel = bmesh.new()
    bm_fids = bmesh.new()
    bm_desk_st = bmesh.new()
    bm_desk_oak = bmesh.new()
    bm_service = bmesh.new()
    bm_led = bmesh.new()
    bm_coak = bmesh.new()

    # -----------------------------------------------------------------------
    # 1. SIGNATURE GLOWING CYAN-BLUE FIDS FLIGHT DEPARTURE BOARDS (`role=20`)
    #    Directly matches the prominent glowing blue departure screens in `space_terminal-clean.png`!
    # -----------------------------------------------------------------------
    def add_fids_totem(cx: float, cy: float, z_fl: float, yaw_deg: float, width: float = 3.80, height: float = 1.85, z_bot_board: float = 1.65):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, z_fl))
        # Twin sleek dark-bronze structural stanchions + recessed brushed steel base shoes
        for sx in (-0.36 * width, 0.36 * width):
            add_box(bm_frame, base + rot @ Vector((sx, 0.0, 0.5 * (z_bot_board + 0.12))), (0.14, 0.16, z_bot_board + 0.12), rot)
            add_box(bm_steel, base + rot @ Vector((sx, 0.0, 0.03)), (0.34, 0.34, 0.06), rot)
        # Sleek bronze display bezel housing
        zc = z_bot_board + 0.5 * height
        add_box(bm_frame, base + rot @ Vector((0.0, 0.0, zc)), (width + 0.18, 0.16, height + 0.18), rot)
        # Brushed service access plate on side housing (`service_panel`, role=21)
        add_box(bm_service, base + rot @ Vector((0.5 * width + 0.095, 0.0, zc)), (0.015, 0.11, 0.42), rot)
        # Double-sided glowing cyan-blue FIDS screen quads (facing BOTH -Y outside AND +Y interior concourse!)
        hw, hh = 0.5 * width, 0.5 * height
        # Front face (local -Y)
        add_uv_quad(
            bm_fids,
            base + rot @ Vector((-hw, -0.086, zc - hh)),
            base + rot @ Vector(( hw, -0.086, zc - hh)),
            base + rot @ Vector(( hw, -0.086, zc + hh)),
            base + rot @ Vector((-hw, -0.086, zc + hh)),
        )
        # Rear face (local +Y)
        add_uv_quad(
            bm_fids,
            base + rot @ Vector(( hw,  0.086, zc - hh)),
            base + rot @ Vector((-hw,  0.086, zc - hh)),
            base + rot @ Vector((-hw,  0.086, zc + hh)),
            base + rot @ Vector(( hw,  0.086, zc + hh)),
        )

    # 4 Hero Wing FIDS Departure Boards (prominently visible through BOTH airside & landside glass!)
    add_fids_totem(-16.80, -8.80, CONCOURSE_Z,  16.0, width=3.90, height=1.90, z_bot_board=1.70)
    add_fids_totem( 16.80, -8.80, CONCOURSE_Z, -16.0, width=3.90, height=1.90, z_bot_board=1.70)
    add_fids_totem(-16.80,  8.80, CONCOURSE_Z, -16.0, width=3.60, height=1.80, z_bot_board=1.70)
    add_fids_totem( 16.80,  8.80, CONCOURSE_Z,  16.0, width=3.60, height=1.80, z_bot_board=1.70)
    # 2F Panoramic Observation Gallery Central Flight Status Board (north wall flank, unobstructed sightline!)
    add_fids_totem(  0.00,  7.40, FLOOR_2F_Z,    0.0, width=3.20, height=1.50, z_bot_board=1.45)

    # -----------------------------------------------------------------------
    # 2. SWEEPING CURVED IVORY STONE + FLUTED HONEY-OAK CHECK-IN & BOARDING DESKS
    # -----------------------------------------------------------------------
    def add_curved_desk(cx: float, cy: float, z_fl: float, yaw_deg: float, width: float = 3.80, depth: float = 0.92, curve_sag: float = 0.32):
        rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        base = Vector((cx, cy, z_fl))
        n_seg = 12
        ts = np.linspace(-1.0, 1.0, n_seg + 1)
        # Main sculpted ivory stone curved desk body + overhanging counter top (height = DESK_COUNTER_H = 0.96 m)
        body_secs = []
        top_secs = []
        led_secs = []
        for u in ts:
            lx = 0.5 * width * float(u)
            ly = -curve_sag * (1.0 - float(u) * float(u))
            p_c = base + rot @ Vector((lx, ly, 0.0))
            n_loc = rot @ Vector((0.0, 1.0, 0.0))
            body_secs.append([
                p_c - n_loc * (0.42 * depth) + Z_AXIS * 0.07,
                p_c + n_loc * (0.42 * depth) + Z_AXIS * 0.07,
                p_c + n_loc * (0.45 * depth) + Z_AXIS * (DESK_COUNTER_H - 0.06),
                p_c - n_loc * (0.45 * depth) + Z_AXIS * (DESK_COUNTER_H - 0.06),
            ])
            top_secs.append([
                p_c - n_loc * (0.50 * depth) + Z_AXIS * (DESK_COUNTER_H - 0.06),
                p_c + n_loc * (0.52 * depth) + Z_AXIS * (DESK_COUNTER_H - 0.06),
                p_c + n_loc * (0.52 * depth) + Z_AXIS * DESK_COUNTER_H,
                p_c - n_loc * (0.50 * depth) + Z_AXIS * DESK_COUNTER_H,
            ])
            led_secs.append([
                p_c + n_loc * (0.35 * depth) + Z_AXIS * 0.03,
                p_c + n_loc * (0.43 * depth) + Z_AXIS * 0.03,
                p_c + n_loc * (0.43 * depth) + Z_AXIS * 0.07,
                p_c + n_loc * (0.35 * depth) + Z_AXIS * 0.07,
            ])
        sj.sweep(bm_desk_st, body_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_desk_st, top_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_led, led_secs, loop=False, closed=True, cap=True)
        # Fluted vertical warm honey-oak slats wrapping the curved front apron
        for u in np.linspace(-0.92, 0.92, 19):
            lx = 0.5 * width * float(u)
            ly = -curve_sag * (1.0 - float(u) * float(u))
            add_box(bm_desk_oak, base + rot @ Vector((lx, ly + 0.45 * depth, 0.48)), (0.065, 0.040, 0.80), rot)
        # Brushed service panel on rear agent side (`service_panel`, role=21) + twin tilted cyan agent displays (`role=20`)
        add_box(bm_service, base + rot @ Vector((0.0, -0.44 * depth - 0.02, 0.46)), (0.72, 0.024, 0.54), rot)
        for sx in (-0.95, 0.95):
            ly = -curve_sag * (1.0 - (sx / (0.5 * width)) ** 2)
            m_pos = base + rot @ Vector((sx, ly - 0.08, DESK_COUNTER_H + 0.24))
            add_box(bm_frame, m_pos, (0.56, 0.045, 0.34), rot)
            add_box(bm_steel, base + rot @ Vector((sx, ly - 0.08, DESK_COUNTER_H + 0.05)), (0.14, 0.14, 0.10), rot)
            add_uv_quad(
                bm_fids,
                base + rot @ Vector((sx - 0.25, ly - 0.106, DESK_COUNTER_H + 0.10)),
                base + rot @ Vector((sx + 0.25, ly - 0.106, DESK_COUNTER_H + 0.10)),
                base + rot @ Vector((sx + 0.25, ly - 0.106, DESK_COUNTER_H + 0.38)),
                base + rot @ Vector((sx - 0.25, ly - 0.106, DESK_COUNTER_H + 0.38)),
            )

    # 2 Grand Check-In Desks flanking the landside arrival hall
    for _dname, dx, dy, dyaw in CHECKIN_DESKS:
        add_curved_desk(dx, dy, CONCOURSE_Z, dyaw, width=3.90, depth=0.94, curve_sag=0.34)
    # 2 Airside Wing Gate Boarding Podiums (clear of west_wing_gate & east_wing_gate aisles!)
    add_curved_desk(-23.20, -7.80, CONCOURSE_Z, 165.0, width=2.30, depth=0.78, curve_sag=0.18)
    add_curved_desk( 23.20, -7.80, CONCOURSE_Z,-165.0, width=2.30, depth=0.78, curve_sag=0.18)
    # 1 2F VIP Lounge Reception Concierge Podium (just east of vip_lounge_door!)
    add_curved_desk(  6.80,  1.80, FLOOR_2F_Z,  -90.0, width=2.10, depth=0.76, curve_sag=0.16)

    # -----------------------------------------------------------------------
    # 3. CONCENTRIC GLOWING CIRCULAR LED CEILING HALOS (`role=6`) + OAK MEDALLIONS
    #    Directly matches the iconic concentric glowing ceiling rings in `space_terminal-clean.png`!
    # -----------------------------------------------------------------------
    def add_suspended_led_halo(cx: float, cy: float, z_ring: float, rx: float, ry: float, tube_w: float = 0.22, segs: int = 48, z_ceil_hanger: float | None = None):
        secs_led = []
        secs_trim = []
        for k in range(segs):
            a = math.tau * k / segs
            ca, sa = math.cos(a), math.sin(a)
            p_in = Vector((cx + (rx - 0.5 * tube_w) * ca, cy + (ry - 0.5 * tube_w) * sa, z_ring))
            p_ou = Vector((cx + (rx + 0.5 * tube_w) * ca, cy + (ry + 0.5 * tube_w) * sa, z_ring))
            # Downward-facing glowing LED diffuser ring
            secs_led.append([
                p_in + Z_AXIS * 0.04, p_ou + Z_AXIS * 0.04,
                p_ou - Z_AXIS * 0.05, p_in - Z_AXIS * 0.05,
            ])
            # Sleek upper bronze halo shroud
            secs_trim.append([
                p_in + Z_AXIS * 0.14, p_ou + Z_AXIS * 0.14,
                p_ou + Z_AXIS * 0.04, p_in + Z_AXIS * 0.04,
            ])
        sj.sweep(bm_led, secs_led, loop=True, closed=True)
        sj.sweep(bm_frame, secs_trim, loop=True, closed=True)
        if z_ceil_hanger is not None and z_ceil_hanger > z_ring + 0.18:
            for k in range(4):
                a = math.radians(45.0 + 90.0 * k)
                hx = cx + rx * math.cos(a)
                hy = cy + ry * math.sin(a)
                hst.add_beam(bm_steel, Vector((hx, hy, z_ring + 0.12)), Vector((hx, hy, z_ceil_hanger)), 0.022, 0.022)

    # Central Dome Vault Concentric Halos (highly visible through the 2F panoramic arch just like clean.png!)
    add_suspended_led_halo(0.0, -1.80, 10.65, 5.40, 4.40, tube_w=0.26, segs=52, z_ceil_hanger=11.65)
    add_suspended_led_halo(0.0, -1.80, 11.10, 2.85, 2.35, tube_w=0.22, segs=44, z_ceil_hanger=12.05)
    add_suspended_led_halo(0.0,  5.60, 10.45, 3.60, 2.90, tube_w=0.22, segs=44, z_ceil_hanger=11.35)

    # West & East Wing Dome Concentric Halos (visible through BOTH wing arches in clean.png!)
    for side in (-1.0, 1.0):
        wx = side * 20.40
        add_suspended_led_halo(wx, 0.0, 7.65, 4.50, 5.10, tube_w=0.24, segs=48, z_ceil_hanger=8.45)
        add_suspended_led_halo(wx, 0.0, 8.05, 2.25, 2.55, tube_w=0.20, segs=40, z_ceil_hanger=8.85)

    # Ground Concourse Mezzanine Soffit Recessed Warm LED Rings & Oak Acoustic Medallions (`Z = MEZZ_SOFFIT_Z`)
    for rx_c, ry_c, rad in ((0.0, -6.50, 2.65), (0.0, 5.80, 2.65), (5.50, -0.50, 2.15)):
        add_suspended_led_halo(rx_c, ry_c, MEZZ_SOFFIT_Z - 0.04, rad, rad, tube_w=0.18, segs=40, z_ceil_hanger=None)
        # Warm oak acoustic ceiling medallion recessed slightly below mezzanine soffit
        med_v = [
            bm_coak.verts.new((rx_c + (rad - 0.14) * math.cos(math.tau * k / 36),
                               ry_c + (rad - 0.14) * math.sin(math.tau * k / 36), MEZZ_SOFFIT_Z - 0.02))
            for k in range(36)
        ]
        bm_coak.faces.new(list(reversed(med_v)))

    for bm_c in (bm_frame, bm_steel, bm_desk_st, bm_desk_oak, bm_service, bm_led):
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    bm_coak.normal_update()
    for f in bm_coak.faces:
        if f.normal.z > 0:
            f.normal_flip()

    # Keep FIDS explicit [0,1] UVs intact (auto_uv=False)!
    fids_obj = hst.link_mesh("fids_departure_screens", bm_fids, mats["fids"], smooth=False, auto_uv=False)
    return [
        fids_obj,
        hst.link_mesh("fixture_bronze_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("fixture_steel_trim", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("checkin_desk_stone", bm_desk_st, mats["desk_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        hst.link_mesh("checkin_desk_oak", bm_desk_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        hst.link_mesh("fixture_service_panels", bm_service, mats["service"], smooth=False, uv_scale=1.0),
        hst.link_mesh("ceiling_led_halos", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("ceiling_oak_medallions", bm_coak, mats["oak"], smooth=False, uv_scale=0.4),
    ]


# ---------------------------------------------------------------------------
# Stage 5: Walkable Collision (`collision.json`) + Spaceport `walk_spec.json`
# ---------------------------------------------------------------------------
def add_straight_ramp_collision(tris, x0, x1, y0, y1, z0, z1, axis="y"):
    """Emit smooth upward-facing collision ramp triangles for a staircase flight."""
    if axis == "y":
        p00 = Vector((x0, y0, z0))
        p10 = Vector((x1, y0, z0))
        p11 = Vector((x1, y1, z1))
        p01 = Vector((x0, y1, z1))
    else:
        p00 = Vector((x0, y0, z0))
        p01 = Vector((x0, y1, z0))
        p11 = Vector((x1, y1, z1))
        p10 = Vector((x1, y0, z1))
    for tri in ((p00, p10, p11), (p00, p11, p01)):
        if (tri[1] - tri[0]).cross(tri[2] - tri[0]).z < 0:
            tri = tri[::-1]
        tris.append([[round(v, 3) for v in p] for p in tri])


def export_walkable_collision_and_spec(shell_obj, out_dir: Path):
    walk_tris, wall_tris = [], []

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None, z_max=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            if z_max is not None and min(p.z for p in pts) > z_max:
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

    # Walkable horizontal decks & flush arrival ramps across L1 & 2F
    for name in ("arrival_ramps", "concourse_floor", "floor_2f_oak"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.72)

    # Smooth continuous walkable ramps for Grand L-Staircase Flight 1 -> Mid-Landing -> Flight 2!
    # Slight 0.08 m lip overlap onto concourse & 2F floor guarantees zero micro-gap!
    add_straight_ramp_collision(
        walk_tris, STAIR_F1_X0, STAIR_F1_X1,
        STAIR_F1_Y_START + 0.08, STAIR_F1_Y_END, CONCOURSE_Z, STAIR_MID_Z, axis="y",
    )
    add_straight_ramp_collision(
        walk_tris, STAIR_F1_X0, STAIR_F1_X1,
        STAIR_LAND_Y0, STAIR_LAND_Y1, STAIR_MID_Z, STAIR_MID_Z, axis="y",
    )
    add_straight_ramp_collision(
        walk_tris, STAIR_F2_X_START, STAIR_F2_X_END + 0.08,
        STAIR_LAND_Y0, STAIR_LAND_Y1, STAIR_MID_Z, FLOOR_2F_Z, axis="x",
    )

    # Wall collision: closed glazing, glass balustrades, teal cheek walls, botanical island curbs, desks!
    for name in (
        "architectural_glass", "balustrade_glass", "teal_cheek_reveals",
        "botanical_island_curbs", "checkin_desk_stone",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max=FLOOR_2F_Z + 2.80)

    # Decimated shell vertical piers & ribbon feet below 2F head height
    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 2200 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.50, z_max=FLOOR_2F_Z + 2.60)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Helper to subdivide long polyline segments so every leg is <= 3.0 m (always well under 240-frame probe cap!)
    def densify(pts, max_seg=2.8):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            d = (vb - va).length
            n = max(1, int(math.ceil(d / max_seg)))
            for k in range(1, n + 1):
                p = va.lerp(vb, k / n)
                out.append([round(p.x, 3), round(p.y, 3), round(p.z, 3)])
        return out

    cz, mz, f2 = CONCOURSE_Z, STAIR_MID_Z, FLOOR_2F_Z
    st_x = 0.5 * (STAIR_F1_X0 + STAIR_F1_X1)  # -7.30
    st_y = 0.5 * (STAIR_LAND_Y0 + STAIR_LAND_Y1)  # -0.18

    # Route 1: Airside Apron -> Airside Main Gate -> Central Concourse -> Grand L-Staircase ->
    #          2F Panoramic Observation Gallery -> 2F VIP Lounge (through vip_lounge_door!) ->
    #          back down staircase -> Central Concourse -> Landside Main Entry -> Landside Apron!
    route_full_monument = densify([
        [ 0.00, -15.40, 0.034],    # Airside arrival ramp foot (facing landing pads)
        [ 0.00, -14.20, 0.135],    # Smooth ramp midpoint
        [ 0.00, -13.00, cz],       # Through opened airside_main_gate!
        [ 0.00, -10.50, cz],       # Central airside entry foyer
        [ 0.00,  -5.50, cz],       # Grand central departure hall
        [ 0.00,   2.00, cz],       # Center concourse between check-in & stair
        [-2.80,   6.00, cz],       # Sweep cleanly north of stair atrium
        [st_x,    6.15, cz],       # Approach Grand L-Staircase Flight 1
        [st_x,    5.40, cz],       # Bottom of Flight 1
        [st_x,    3.16, 0.5 * (cz + mz)],
        [st_x,    0.92, mz],       # Top of Flight 1
        [st_x,    st_y, mz],       # Mid-Landing turn
        [-6.20,   st_y, mz],       # Bottom of Flight 2
        [-3.96,   st_y, 0.5 * (mz + f2)],
        [-1.72,   st_y, f2],       # Top of Flight 2 onto 2F Panoramic Gallery!
        [ 0.00,  -0.18, f2],       # Heart of 2F gallery
        [ 0.00,  -5.50, f2],       # Stroll toward airside panoramic glass
        [ 0.00,  -9.80, f2],       # Panoramic observation overlook facing landing pads & shuttles!
        [ 2.20,  -5.20, f2],       # Return across 2F gallery toward VIP Lounge door
        [ 3.60,  -1.20, f2],       # Line up dead-center with vip_lounge_door (X=5.20, Y=-1.20)!
        [ 5.20,  -1.20, f2],       # Straight through opened vip_lounge_door!
        [ 7.20,  -1.20, f2],       # Inside 2F VIP Departure Lounge!
        [ 7.40,  -4.80, f2],       # VIP panoramic airside seating overlook
        [ 7.20,  -1.20, f2],       # Return through vip_lounge_door
        [ 5.20,  -1.20, f2],
        [ 2.20,  -0.18, f2],
        [-1.72,   st_y, f2],       # Descend Grand Staircase back to Ground Concourse
        [-3.96,   st_y, 0.5 * (mz + f2)],
        [-6.20,   st_y, mz],
        [st_x,    st_y, mz],
        [st_x,    0.92, mz],
        [st_x,    3.16, 0.5 * (cz + mz)],
        [st_x,    5.40, cz],
        [st_x,    6.15, cz],
        [-1.50,   6.20, cz],
        [ 0.00,   8.60, cz],       # Between West & East Check-In Desks
        [ 0.00,  11.40, cz],       # Landside departure vestibule
        [ 0.00,  13.00, cz],       # Straight through opened landside_main_entry!
        [ 0.00,  14.20, 0.135],    # Smooth landside ramp midpoint
        [ 0.00,  15.40, 0.034],    # Landside city plaza apron!
    ], max_seg=2.6)

    # Route 2: West Wing Airside Gate -> West Concourse -> Central Promenade -> East Concourse -> East Wing Airside Gate!
    route_wings_concourse = densify([
        [-19.80, -13.75, 0.034],   # West wing airside ramp foot
        [-19.80, -12.50, 0.141],   # West ramp mid
        [-19.80, -11.40, cz],      # Straight through opened west_wing_gate!
        [-19.80,  -6.00, cz],      # West wing concourse past FIDS board
        [-17.20,  -5.40, cz],      # Wide airside promenade south of West Botanical Island
        [-11.80,  -5.40, cz],      # Passing West Botanical Garden Island!
        [  0.00,  -5.40, cz],      # Crossing Central Grand Departure Hall
        [ 11.80,  -5.40, cz],      # Passing East Botanical Garden Island!
        [ 17.20,  -5.40, cz],      # Entering East Wing Concourse
        [ 19.80,  -6.00, cz],      # East wing concourse past FIDS board
        [ 19.80, -11.40, cz],      # Straight through opened east_wing_gate!
        [ 19.80, -12.50, 0.141],   # East ramp mid
        [ 19.80, -13.75, 0.034],   # East wing airside ramp foot!
    ], max_seg=2.6)

    walk_spec = {
        "id": "space_terminal",
        "instances": [0],
        "routes": [
            {"name": "airside_to_2f_vip_and_landside", "prepend_access": False, "points": route_full_monument},
            {"name": "west_to_east_wing_gates",        "prepend_access": False, "points": route_wings_concourse},
        ],
        "door_checks": [
            {"name": "airside_main_gate",   "from": [  0.00, -14.40, 0.118], "to": [  0.00, -11.40, cz]},
            {"name": "landside_main_entry", "from": [  0.00,  14.40, 0.118], "to": [  0.00,  11.40, cz]},
            {"name": "west_wing_gate",      "from": [-19.80, -12.80, 0.116], "to": [-19.80,  -9.60, cz]},
            {"name": "east_wing_gate",      "from": [ 19.80, -12.80, 0.116], "to": [ 19.80,  -9.60, cz]},
            {"name": "vip_lounge_door",     "from": [  3.80,  -1.20, f2],    "to": [  6.60,  -1.20, f2]},
        ],
        "barriers": [
            {"name": "airside_central_glass", "from": [  5.20, -14.20, cz], "to": [  5.20, -11.20, cz]},
            {"name": "landside_central_glass","from": [ -5.20,  14.20, cz], "to": [ -5.20,  11.20, cz]},
            {"name": "west_wing_land_glass",  "from": [-20.00,  12.80, cz], "to": [-20.00,   9.80, cz]},
            {"name": "east_wing_land_glass",  "from": [ 20.00,  12.80, cz], "to": [ 20.00,   9.80, cz]},
            {"name": "west_botanical_curb",   "from": [-14.80,   0.00, cz], "to": [-11.80,   0.00, cz]},
            {"name": "east_botanical_curb",   "from": [ 14.80,   0.00, cz], "to": [ 11.80,   0.00, cz]},
            {"name": "l2_airside_glass",      "from": [  0.85, -11.80, f2], "to": [  0.85, -14.60, f2]},
            {"name": "l2_atrium_balustrade",  "from": [ -4.50,   6.80, f2], "to": [ -4.50,   4.00, f2]},
            {"name": "l2_vip_partition",      "from": [  3.80,   5.20, f2], "to": [  6.60,   5.20, f2]},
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
            hst.box_project_uv(o, scale=0.35, layer_name="UVMap")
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
            ("CONCAVE", 0.0024), ("CONCAVE", 0.0030),
            ("CONVEX", 0.0030), ("AABB", 0.0036), ("AABB", 0.0048),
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

    with gpu_lock(GPU_LOCK_PATH, owner="e2-space-terminal"):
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=160.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.28, 0.27, 0.25, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.88
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "balustrade_glass"):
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

        print("BAKE 3/3: Cycles Warm 3-Dome Spaceport Concourse & Visor Cove GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 0.45

        bake_lights = []
        for lname, loc, energy, radius in [
            # Ground Concourse under 2F mezzanine + check-in desks + stair atrium
            ("_BL_L1_AirFoyer",  (  0.00,  -8.20, 3.65), 420, 1.60),
            ("_BL_L1_Center",    (  0.00,   0.00, 3.65), 420, 1.60),
            ("_BL_L1_LandFoyer", (  0.00,   8.20, 3.65), 420, 1.60),
            ("_BL_L1_DeskW",     ( -5.20,   7.50, 3.55), 320, 1.30),
            ("_BL_L1_DeskE",     (  5.20,   7.50, 3.55), 320, 1.30),
            ("_BL_L1_Atrium",    ( -5.20,   1.50, 7.20), 460, 1.80),
            # West & East Passenger Wing Domes (soft vaulted golden glow without clipping!)
            ("_BL_West_Center",  (-20.40,   0.00, 6.80), 860, 2.40),
            ("_BL_West_Air",     (-19.50,  -6.50, 5.20), 500, 1.80),
            ("_BL_West_Land",    (-19.50,   6.50, 5.20), 500, 1.80),
            ("_BL_East_Center",  ( 20.40,   0.00, 6.80), 860, 2.40),
            ("_BL_East_Air",     ( 19.50,  -6.50, 5.20), 500, 1.80),
            ("_BL_East_Land",    ( 19.50,   6.50, 5.20), 500, 1.80),
            # 2nd-Floor Panoramic Observation Gallery & VIP Departure Lounge
            ("_BL_2F_AirObs",    (  0.00,  -6.80, 9.20), 760, 2.20),
            ("_BL_2F_Center",    (  0.00,   1.80, 9.80), 760, 2.20),
            ("_BL_2F_VIP",       (  7.60,   0.00, 8.20), 520, 1.60),
            # Botanical Garden Island uplights
            ("_BL_Gard_W",       (-11.80,   0.00, 2.80), 260, 1.20),
            ("_BL_Gard_E",       ( 11.80,   0.00, 2.80), 260, 1.20),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.72, 0.38)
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
        print(
            f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, "
            f"Lamp95={np.percentile(lamp_map, 95):.2f})",
            flush=True,
        )
        return lm_path


def measure_human_scale(shell_obj):
    deps = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(shell_obj, deps)]
    for nm in ("ceiling_oak_medallions", "ceiling_led_halos"):
        o = bpy.data.objects.get(nm)
        if o:
            trees.append(BVHTree.FromObject(o, deps))

    def clear_at(x, y, z_fl):
        hits = [t.ray_cast(Vector((x, y, z_fl + 0.50)), Z_AXIS, 14.0)[0] for t in trees]
        zs = [h.z for h in hits if h is not None and h.z > z_fl + 1.0]
        return round(min(zs) - z_fl, 3) if zs else None

    probes = {
        "l1_central_airside":  clear_at(  0.0, -7.0, CONCOURSE_Z),
        "l1_central_landside": clear_at(  0.0,  7.0, CONCOURSE_Z),
        "l1_west_wing":        clear_at(-20.4,  0.0, CONCOURSE_Z),
        "l1_east_wing":        clear_at( 20.4,  0.0, CONCOURSE_Z),
        "l2_obs_gallery":      clear_at(  0.0, -6.5, FLOOR_2F_Z),
        "l2_vip_lounge":       clear_at(  7.5,  0.0, FLOOR_2F_Z),
    }
    report = {
        "ceilings_clear_m": probes,
        "concourse_z": CONCOURSE_Z,
        "floor_2f_z": FLOOR_2F_Z,
        "stair_risers": STAIR_TOTAL_RISERS,
        "stair_rise_m": round(STAIR_RISE, 4),
        "stair_guard_h_m": STAIR_GUARD_H,
        "balustrade_h_m": BALUSTRADE_H,
        "door_height_m": DOOR_HEIGHT_M,
        "door_handle_h_m": DOOR_HANDLE_H,
        "platform_datum_z": PLATFORM_Z,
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

    tripo_sha = sha256_stream(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_terminal_materials(a.scans)

    shell, visor_led_obj, finish_report = build_3dome_ceramic_shell(mats)
    pv_objs, laminate = build_3dome_pv_laminate(shell, mats)
    ext_objs, door_records = build_glazing_teal_and_doors(shell, mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    floor_objs = build_floors_ramps_and_botanical_islands(mats)
    stair_objs = build_grand_staircase_and_balustrades(mats)
    fixture_objs = build_hero_fixtures_fids_desks_and_halos(mats)

    # CRITICAL ORDER: Space_Terminal_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, visor_led_obj, *ext_objs, *floor_objs, *stair_objs, *fixture_objs]
    total_tris = 0
    for o in all_objs:
        # Enforce strict flat platform datum Z >= 0.000 across every part (report any trimmed bevels)
        co = np.empty((len(o.data.vertices), 3), dtype="f4")
        o.data.vertices.foreach_get("co", co.ravel())
        zmin = float(co[:, 2].min()) if len(co) else 0.0
        if zmin < PLATFORM_Z:
            print(f"  [clamp Z>=0] {o.name}: zmin={zmin:.4f} -> 0.000", flush=True)
            co[:, 2] = np.maximum(co[:, 2], PLATFORM_Z)
            o.data.vertices.foreach_set("co", co.ravel())
            o.data.update()
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = "space_terminal"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    print(
        f"SPACE-TERMINAL ARCH: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"size=[{dx:.3f}, {dy:.3f}, {dz:.3f}]",
        flush=True,
    )
    if total_tris > 59000:
        raise ValueError(f"Architecture exceeds <= 59,000 LOD0 triangle budget ({total_tris})")
    if abs(lo[2]) > 0.005:
        raise ValueError(f"Platform datum violated: lo[2]={lo[2]:.4f} != 0.000")
    if not (63.90 <= dx <= 65.50 and 47.69 <= dy <= 48.89 and 12.70 <= hi[2] <= 13.30):
        raise ValueError(f"Strict spaceport bounds violated: dx={dx:.3f}, dy={dy:.3f}, hi[2]={hi[2]:.3f}")

    human_scale = measure_human_scale(shell)
    col_path = export_walkable_collision_and_spec(shell, a.out)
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
        "id": "space_terminal",
        "kind": "terminal",
        "floors": 2,
        "backend": "Class-A 3-dome solarpunk ceramic shell + coupled 3-dome PV laminate + CAD concourse, FIDS & 2F observation gallery + CC0 instanced prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[PRIMARY_ENTRY_XY[0], PRIMARY_ENTRY_XY[1], PLATFORM_Z]],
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
        "roof_laminate": laminate,
        "shell_finish": finish_report,
        "human_scale": human_scale,
        "bake_samples": a.bake_samples if a.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "tools": {
            Path(__file__).name: sha256_stream(Path(__file__)),
            "interactive_doors.py": sha256_stream(Path(interactive_doors.__file__)),
            "hero_shell_tripo.py": sha256_stream(Path(hst.__file__)),
            "shell_finish.py": sha256_stream(Path(shell_finish.__file__)),
            "shell_joinery.py": sha256_stream(Path(sj.__file__)),
            "surface_contacts.py": sha256_stream(Path(surface_contacts.__file__)),
            "roof_laminate.py": sha256_stream(Path(roof_laminate.__file__)),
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
