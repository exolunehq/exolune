"""AAA 8-storey lantern-ribbon collective residential tower builder for `ribbon_lantern`.

Architecture Layer (Layer 1 of 3):
  - Class-A sculpted monolithic ivory ceramic exoskeleton (`Ribbon_Lantern_Shell`):
    graceful 8-storey lantern tower matching `ribbon_lantern-clean.png` with base twin
    arched piers, sweeping continuous helical ceramic ribbon wrapping 360 deg from ground
    to crown, 8 cantilevered beveled balcony rings, and sweeping elliptical crown hood
    cradling a smooth convex dome.
  - Coupled curved monocrystalline PV solar crown fitted via `roof_laminate.py` with inline
    5-LOD refit verification (>= 13.0 mm guaranteed clearance, 0 PV LOD errors).
  - Full 8-storey planar-per-bay transparent `arch_glass` glazing + dark-bronze mullions,
    6 rhythmic vertical fluted cedar structural piers (L1-L7), uninterrupted 360-deg
    panoramic L8 sky lantern pavilion, glass balcony balustrades with oak handrails,
    perimeter balcony planter troughs with 2K `farm_soil`, recessed dark-teal reveals,
    warm oak soffits, and glowing warm lantern dusk accent bands (`role=6`) on every tier.
  - 1:1 human-scale walkable interior (`Walker::Eye = 1.68 m`):
    3-step travertine arrival cascade (`0.155 -> 0.207 -> 0.268 -> 0.330 m`) + buried
    hillside `foundation_plinth` down to `Z = -1.80 m`, grand L1 collective lobby
    (`3.12 m` clear), sculptural curved 20-riser oak/steel/glass staircase (`0.170 m` rise)
    to L2 vestibule, visitable L2 show apartment (`2.72 m` clear) + 360-deg walkable L2
    balcony, and warm inhabited lit interiors across all upper floors L3-L8 (`>= 2.67 m`
    clear, L8 sky lounge `3.39 m` clear).
  - 4 interactive `CITYDOR1` doors authored via `tools/city/interactive_doors.py`:
    `main_entry` (hinged slatted oak + LED), `l2_apt_door` (hinged oak apartment entry),
    `l2_balcony_south_slide` & `l2_balcony_east_slide` (bronze-framed sliding glass bays).
  - Overlap-free 1024x1024 UV1 Cycles OPTIX GI lightmap (AO + SkyGI + 8-storey warm LampGI)
    under shared exclusive GPU lock + walkable `collision.json` + `walk_spec.json`.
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
if Path(r'E:/ExoluneTools/city-python').is_dir():
    sys.path.append(r'E:/ExoluneTools/city-python')
import hero_shell_tripo as hst
import interactive_doors
import roof_laminate
import shell_finish
import shell_joinery as sj
import surface_contacts

try:
    from review_batch_native import gpu_lock as _shared_gpu_lock
except Exception:
    def _pid_alive(pid: int) -> bool:
        if pid <= 0:
            return False
        if os.name == 'nt':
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
    def _shared_gpu_lock(lock_path: Path, owner: str = 'c2a-ribbon-lantern', poll_s: float = 3.0):
        lock_path = Path(lock_path)
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        acquired = False
        while not acquired:
            try:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                try:
                    os.write(fd, f'{os.getpid()} {time.time():.1f} {owner}\n'.encode('utf8'))
                finally:
                    os.close(fd)
                acquired = True
            except FileExistsError:
                try:
                    parts = lock_path.read_text(encoding='utf8', errors='replace').strip().split()
                    pid = int(parts[0]) if parts else -1
                    if pid > 0 and not _pid_alive(pid):
                        lock_path.unlink(missing_ok=True)
                        continue
                except (OSError, ValueError):
                    pass
                time.sleep(poll_s)
        try:
            yield
        finally:
            try:
                lock_path.unlink(missing_ok=True)
            except OSError:
                pass

RAW_TRIPO_DEFAULT = Path(
    r'E:/ExoluneAssets/city-tripo-2026-11-11/drafts/ribbon_lantern/tripo-out/ribbon-lantern-05831fe4/model.glb'
)
EXPECTED_TRIPO_SHA = 'ecd981ddeeae36cecdfa79066a7d6ae2efed4feabb7cd3d7dd86e9b7b17ff3cf'
SCANS_DEFAULT = Path(r'G:/ExoluneAssets/arch-scans')
GPU_LOCK_PATH = Path(r'G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock')

Z_AXIS = Vector((0.0, 0.0, 1.0))

# ---------------------------------------------------------------------------
# 1:1 Human-Scale Architectural Datums (metres, local +Z up, front = -Y)
# Legacy bounds: [-8.016, -7.849, -0.002] .. [8.015, 7.853, 25.104] (16.03 x 15.70 x 25.11 m)
# ---------------------------------------------------------------------------
EX = 1.000
EY = 0.980  # Subtle oval matching 16.03 x 15.70 m footprint ratio

SKIRT_BOTTOM_Z = -1.800
Z_STEP_0 = 0.155       # +0.5 cm proud of Exolune PATH_LIFT = 0.15 m
Z_STEP_1 = 0.207       # rise 0.052 m (< 0.055 m WalkController non-deck ledge rule!)
Z_STEP_2 = 0.268       # rise 0.061 m
FLOOR_1_Z = 0.330      # exterior travertine threshold / entry apron (rise 0.062 m)
FLOOR_1_OAK = 0.340    # L1 interior lobby warm oak floor

# 8 comfortable storeys: grand L1 lobby (3.40 m), L2 (3.00 m), L3-L7 (2.95 m), panoramic L8 crown!
FLOOR_HEIGHTS = [3.40, 3.00, 2.95, 2.95, 2.95, 2.95, 2.95, 3.39]
SLAB_THICK = 0.280
FLOORS_Z = [FLOOR_1_OAK]
for _h in FLOOR_HEIGHTS[:-1]:
    FLOORS_Z.append(round(FLOORS_Z[-1] + _h, 4))
# FLOORS_Z = [0.340, 3.740, 6.740, 9.690, 12.640, 15.590, 18.540, 21.490]
SOFFITS_Z = [round(FLOORS_Z[i] + FLOOR_HEIGHTS[i] - SLAB_THICK, 4) for i in range(7)] + [24.880]
# Clear heights: L1=3.12m, L2=2.72m, L3..L7=2.67m, L8=3.39m (ALL >= 2.65 m!)

FLOOR_2_Z = FLOORS_Z[1]        # 3.740 m (visitable L2 show apartment oak floor)
FLOOR_2_BAL = FLOOR_2_Z - 0.008  # 3.732 m (8 mm flush exterior balcony deck)
FLOOR_8_Z = FLOORS_Z[7]        # 21.490 m (panoramic L8 sky lantern penthouse)
CROWN_EAVE_Z = 24.520          # sweeping crown hood rim datum
DOME_BASE_Z = 24.580           # base of smooth convex PV dome at R = 6.25 m
DOME_APEX_Z = 25.820           # tall sculpted dome ceramic apex -> PV peaks ~25.89 m (within 25.0-26.0 m!)

# Core & balcony radii (elliptical scaling EX, EY applied via ellipse_pt)
R_GLASS = 5.350                # interior panoramic glazing centerline
R_FLOOR_IN = 5.330             # interior floor slab radius
R_BAL_LEVELS = [               # L2..L8 subtle classic lantern barrel curve (7 balcony tiers)
    6.86,  # L2 (walkable visitable balcony, 1.51 m wide!)
    6.96,  # L3
    7.04,  # L4
    7.05,  # L5
    7.00,  # L6
    6.90,  # L7
    6.84,  # L8 (sky terrace)
]
R_CROWN_OUT = 7.820            # sweeping L8 hood outer cowl radius
BAL_RAIL_H = 1.050             # 1:1 human-scale glass balcony balustrade height

# Central lift/service core & concentric curved L1->L2 architectural staircase
CORE_C = Vector((0.0, 1.55, 0.0))
CORE_R = 1.120
STAIR_R_IN = 1.220
STAIR_R_OUT = 2.480
STAIR_R_WELL = 2.520
STAIR_START_DEG = 205.0        # L1 SW stair entry
STAIR_END_DEG = 10.0           # L2 East vestibule landing (195 deg clockwise arc, ~6.3 m walk)
STAIR_RISERS = 20              # (3.740 - 0.340) / 20 = 0.1700 m exact riser!
STAIR_HANDRAIL_H = 1.020
DOOR_HANDLE_CENTER_Z = 1.050

# Primary entry right on Step 0 front apron (-Y)
PRIMARY_ENTRY = [0.0, -7.25, Z_STEP_0]

# 6 structural fluted cedar piers around L2-L7 (centered at -120, -60, 0, +60, +120, +180 deg)
PIER_CENTERS_DEG = (-120.0, -60.0, 0.0, 60.0, 120.0, 180.0)
PIER_HALF_DEG = 7.0            # each pier spans 14 deg (~1.30 m); each glass bay spans 46 deg (~4.30 m)
GLASS_BAY_ARCS = [
    (-113.0, -67.0),           # 0: Front (-Y) hero bay
    ( -53.0,  -7.0),           # 1: Front-East bay
    (   7.0,  53.0),           # 2: Rear-East bay
    (  67.0, 113.0),           # 3: Rear (+Y) bay
    ( 127.0, 173.0),           # 4: Rear-West bay
    (-173.0, -127.0),          # 5: Front-West bay
]

# Perimeter balcony planter arcs (level_idx 1..7 -> list of (ang0, ang1) arcs tucked on balcony rim)
# On L2 (walkable), planters frame the scenic arcs while keeping the front-south & front-east
# balcony walk zones wide open (walkable strip R = 5.45..6.35 m clear all around!).
PLANTER_ARCS = {
    1: [(-158.0, -128.0), (-58.0, -40.0), (18.0, 52.0), (125.0, 162.0)],
    2: [(-148.0, -116.0), (-64.0, -32.0), (42.0, 78.0), (132.0, 168.0)],
    3: [(-168.0, -138.0), (-42.0, -10.0), (75.0, 112.0), (155.0, 185.0)],
    4: [(-125.0, -96.0),  (-58.0, -28.0), (22.0, 58.0), (118.0, 152.0)],
    5: [(-162.0, -130.0), (-78.0, -48.0), (52.0, 88.0), (140.0, 174.0)],
    6: [(-138.0, -106.0), (-48.0, -16.0), (16.0, 50.0), (108.0, 144.0)],
    7: [(-156.0, -126.0), (-56.0, -26.0), (35.0, 68.0), (128.0, 160.0)],
}


# ---------------------------------------------------------------------------
# Coordinate & Math Helpers
# ---------------------------------------------------------------------------
def polar(deg: float) -> Vector:
    a = math.radians(deg)
    return Vector((math.cos(a), math.sin(a), 0.0))


def enforce_outward_closed_components(bm: bmesh.types.BMesh):
    """Orient every closed connected component in `bm` to strictly positive signed volume (outward normals)."""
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


def ept(deg: float, r: float, z: float = 0.0) -> Vector:
    """Elliptical tower point (EX=1.00, EY=0.98) at angle `deg`, radius `r`, height `z`."""
    a = math.radians(deg)
    return Vector((r * EX * math.cos(a), r * EY * math.sin(a), z))


def enrm(deg: float) -> Vector:
    """Unit outward horizontal normal on the (EX, EY) ellipse at angle `deg`."""
    a = math.radians(deg)
    v = Vector((math.cos(a) / EX, math.sin(a) / EY, 0.0))
    return v.normalized()


def dome_z_at(x: float, y: float) -> float:
    """Smooth C2 convex dome surface height on the crown roof (R_eff <= 6.35 m)."""
    u = math.hypot(x / (6.30 * EX), y / (6.30 * EY))
    u = min(1.0, u)
    # Smooth flattened paraboloid-spherical cap: gentle slope near center, crisp curve toward rim
    return DOME_BASE_Z + (DOME_APEX_Z - DOME_BASE_Z) * ((1.0 - u * u) ** 0.85)


def ribbon_path_eval(t: float):
    """Evaluate the signature sweeping 3D helical ceramic ribbon curve for t in [0, 1].

    Matches `ribbon_lantern-clean.png` silhouette faithfully:
      - t=0.00..0.14: Left base arch foot rising over front glazed lobby arch (-146 -> -90 -> -34 deg)
      - t=0.14..0.44: Sweeps smoothly around east & rear (+X -> +Y -> -X) rising L2 -> L4
      - t=0.44..0.78: Hero diagonal front sweep from L4 left (-170 deg) UP & RIGHT to L7 right (-34 deg)
      - t=0.78..1.00: Graceful upper-right swan-neck S-curve sweeping UP & LEFT into L8 crown cowl
    Returns (theta_deg, z, r_center, half_h, half_thick).
    """
    # Control knots: (t, theta_deg, z, r_center, half_h, half_thick)
    # Sculpted taut architectural ribbon BAND (broad vertically ~1.15-1.45 m, crisp slender depth ~0.46-0.56 m!)
    knots = np.array([
        [0.00, -148.0,  -0.08, 7.12, 0.72, 0.27],  # Left ground arch foot
        [0.05, -132.0,   1.65, 7.16, 0.64, 0.26],  # Left arch shoulder
        [0.10,  -90.0,   3.32, 6.96, 0.50, 0.24],  # Over front lobby arch crown (L2 rim)
        [0.16,  -36.0,   3.70, 7.56, 0.66, 0.28],  # Right base haunch flare (meets right buttress foot)
        [0.24,   18.0,   5.40, 7.46, 0.56, 0.24],  # East ascending L2->L3
        [0.34,   98.0,   8.30, 7.46, 0.56, 0.24],  # Rear ascending L3->L4
        [0.44,  176.0,  10.95, 7.56, 0.58, 0.25],  # West flank turn at L4 (-184 deg)
        [0.52,  212.0,  12.15, 7.54, 0.58, 0.25],  # Front-left diagonal start (-148 deg)
        [0.60,  250.0,  14.20, 7.44, 0.56, 0.24],  # Front-left-center (-110 deg, L5)
        [0.66,  274.0,  15.75, 7.38, 0.56, 0.24],  # Front center diagonal (-86 deg, L6)
        [0.74,  312.0,  18.30, 7.48, 0.58, 0.25],  # Front-right rising (-48 deg, L7)
        [0.82,  329.0,  20.65, 7.58, 0.62, 0.27],  # Upper-right S-curve apex (-31 deg, L7->L8)
        [0.89,  316.0,  22.75, 7.52, 0.58, 0.26],  # Curving back-left around L8 right (-44 deg)
        [0.95,  284.0,  24.18, 7.50, 0.52, 0.25],  # Sweeping into front crown cowl (-76 deg)
        [1.00,  238.0,  24.58, 7.56, 0.48, 0.25],  # Blending smoothly into L8 crown cowl rim (-122 deg)
    ], dtype=float)

    # Smooth cubic-like resampling via repeated Chaikin/Catmull-Rom interpolation
    tk = knots[:, 0]
    vals = [float(np.interp(t, tk, knots[:, c])) for c in range(1, 6)]
    return tuple(vals)


def sample_smooth_ribbon_curve(n_stations: int = 128):
    """Return smooth C2-filtered arrays (theta_deg, z, r_mid, half_h, half_t) along the ribbon."""
    ts = np.linspace(0.0, 1.0, n_stations)
    raw = np.array([ribbon_path_eval(float(t)) for t in ts], dtype=float)
    # Apply gentle interior Gaussian-like smoothing keeping endpoints pinned
    arr = raw.copy()
    for _ in range(14):
        arr[1:-1] = 0.25 * arr[:-2] + 0.50 * arr[1:-1] + 0.25 * arr[2:]
    return arr


def build_materials(scans: Path):
    """Build calibrated 2K Poly Haven CC0 architectural materials (0 Tripo atlases)."""
    mats = hst.build_materials(scans)
    # Refine ceramic ivory shell tint & satin micro-roughness (used ONLY by Ribbon_Lantern_Shell!)
    mats['shell']['city_tint'] = [0.95, 0.92, 0.87]
    mats['shell']['city_rough'] = 0.38
    mats['shell'].diffuse_color = (0.95, 0.92, 0.87, 1.0)
    # Deep architectural dark-teal structural reveals (rich moody slate-teal shadow grooves, never mint!)
    mats['teal']['city_tint'] = [0.032, 0.115, 0.125]
    mats['teal']['city_rough'] = 0.45
    mats['teal'].diffuse_color = (0.032, 0.115, 0.125, 1.0)
    # Warm honey-oak & slatted cedar matching ribbon_lantern-clean.png
    mats['cedar']['city_tint'] = [0.86, 0.58, 0.32]
    mats['cedar']['city_rough'] = 0.46
    mats['cedar'].diffuse_color = (0.86, 0.58, 0.32, 1.0)
    mats['oak']['city_tint'] = [0.84, 0.64, 0.42]
    mats['oak']['city_rough'] = 0.44
    mats['oak'].diffuse_color = (0.84, 0.64, 0.42, 1.0)
    # Warm sandstone dressed blocks for base flank piers & travertine steps
    mats['stone'] = hst.make_pbr_material(
        'stone', 'stone', tint=(0.86, 0.80, 0.71), rough=0.68, metal=0.0,
        scan_dir=scans, scan_prefix='sandstone_blocks_08', normal_strength=0.45, tex_mix=0.72)
    # Smooth pale architectural cast stone for balcony walking decks & planter troughs
    mats['balcony_stone'] = hst.make_pbr_material(
        'balcony_stone', 'stone', tint=(0.86, 0.83, 0.77), rough=0.58, metal=0.0,
        scan_dir=scans, scan_prefix='smooth_concrete_floor', normal_strength=0.22, tex_mix=0.40)
    # Rich dark 2K farm_soil for perimeter planted balcony troughs
    mats['soil'] = hst.make_pbr_material(
        'soil', 'soil', tint=(0.44, 0.34, 0.24), rough=0.94, metal=0.0,
        scan_dir=scans, scan_prefix='farm_soil', normal_strength=0.68, tex_mix=0.86)
    # Warm cream linen curtains
    warm_linen = (0.95, 0.90, 0.82)
    mats['linen']['city_tint'] = list(warm_linen)
    mats['linen'].diffuse_color = (*warm_linen, 1.0)
    # Warm golden lantern dusk LED strips & ceiling halos (role=6)
    mats['led'] = hst.make_pbr_material(
        'light', 'light', tint=(1.0, 0.85, 0.56), rough=0.20, metal=0.0,
        emission=(1.0, 0.68, 0.30), emission_strength=10.5)
    # Sync Blender Cycles Base Color mixes with updated tints
    for key in ('shell', 'teal', 'cedar', 'oak', 'linen'):
        m = mats[key]
        tint = m['city_tint']
        if m.node_tree:
            for node in m.node_tree.nodes:
                if node.type == 'MIX' and node.data_type == 'RGBA':
                    if node.blend_type == 'MULTIPLY':
                        node.inputs['B'].default_value = (*tint, 1.0)
                    elif node.blend_type == 'MIX':
                        node.inputs['A'].default_value = (*tint, 1.0)
    return mats


# ---------------------------------------------------------------------------
# Stage 1: Monolithic Class-A Sculpted Ivory Ceramic Exoskeleton
# (`Ribbon_Lantern_Shell` — SOLE user of `ceramic` material for clean PV LOD isolation!)
# ---------------------------------------------------------------------------
def build_ceramic_shell(mats):
    bm = bmesh.new()
    bm_led_ribbon = bmesh.new()

    def add_rounded_ring_slab(z_top: float, z_bot: float, r_in: float, r_out: float, segs: int = 56,
                              bullnose_ext: float = 0.06, add_bottom_led: bool = True):
        """Beveled bullnose cantilevered ivory ceramic balcony ring slab."""
        h = z_top - z_bot
        z_mid = 0.5 * (z_top + z_bot)
        # 9-point smooth rounded airfoil outer coping lip + recessed tray (16 mm below stone deck)
        # + recessed soffit step 20 mm ABOVE `balcony_oak_soffits` (zero z-fight or soffit occlusion!)
        profile = [
            (r_in,                        z_top - 0.020),
            (r_out - 0.09,                z_top - 0.020),
            (r_out - 0.075,               z_top),
            (r_out + bullnose_ext * 0.45, z_top - h * 0.14),
            (r_out + bullnose_ext,        z_mid),
            (r_out + bullnose_ext * 0.45, z_bot + h * 0.14),
            (r_out - 0.10,                z_bot),
            (r_out - 0.24,                z_bot + 0.036),
            (r_in,                        z_bot + 0.036),
        ]
        secs = []
        for k in range(segs):
            ang = 360.0 * k / segs
            secs.append([ept(ang, r, z) for r, z in profile])
        sj.sweep(bm, secs, loop=True, closed=True)

        if add_bottom_led:
            # Signature warm golden LED lantern rim tucked cleanly into the underside bevel!
            led_secs = []
            r_l0, r_l1 = r_out - 0.17, r_out - 0.09
            z_l = z_bot + 0.008
            for k in range(segs):
                ang = 360.0 * k / segs
                led_secs.append([
                    ept(ang, r_l0, z_l - 0.014),
                    ept(ang, r_l1, z_l - 0.014),
                    ept(ang, r_l1, z_l + 0.016),
                    ept(ang, r_l0, z_l + 0.016),
                ])
            sj.sweep(bm_led_ribbon, led_secs, loop=True, closed=True)

    # 1. 7 Stacked Cantilevered Ivory Ceramic Balcony Rings (L2 .. L8)
    for lvl_idx, r_bal in enumerate(R_BAL_LEVELS):
        z_fl = FLOORS_Z[lvl_idx + 1]   # L2..L8 floor datum
        z_top = z_fl - 0.004           # balcony stone deck sits flush on top (zero z-fight!)
        z_bot = z_fl - SLAB_THICK
        add_rounded_ring_slab(z_top, z_bot, r_in=R_GLASS - 0.14, r_out=r_bal, segs=56,
                              bullnose_ext=0.075, add_bottom_led=True)

    # 2. Ground-Floor Sculpted Ceramic Plinth Collar (rear/sides outside the front glazed arch)
    #    Curved ceramic drum skirt along rear/side arcs grounding the tower organically
    for ang0, ang1, segs_arc in ((-162.0, -130.0, 12), (-50.0, -18.0, 12)):
        # Sculpted tapered buttress cheek piers flanking the front stone entry
        secs = []
        for k in range(segs_arc + 1):
            t = k / segs_arc
            ang = ang0 + (ang1 - ang0) * t
            # Flared base tapering slightly upward into L2 slab
            r_o = 6.90 + 0.25 * math.sin(t * math.pi)
            secs.append([
                ept(ang, R_GLASS + 0.10, -0.05),
                ept(ang, r_o, -0.05),
                ept(ang, r_o - 0.18, FLOOR_2_Z - SLAB_THICK + 0.04),
                ept(ang, R_GLASS + 0.10, FLOOR_2_Z - SLAB_THICK + 0.04),
            ])
        sj.sweep(bm, secs, loop=False, closed=True, cap=True)

    # 3. Signature Sweeping Continuous Helical Ivory Ceramic Ribbon (128 stations, 10-pt airfoil!)
    curve = sample_smooth_ribbon_curve(116)
    n_st = len(curve)
    pts3 = np.array([[ept(row[0], row[2], row[1]).x,
                      ept(row[0], row[2], row[1]).y,
                      row[1]] for row in curve], dtype=float)
    rib_secs = []
    rib_led_secs = []
    # 10-point sleek architectural chamfered ribbon BLADE cross-section (flat sculpted face + crisp eased bevels!)
    prof_uv = [
        ( 1.00,  0.76),
        ( 0.72,  1.00),
        (-0.52,  1.00),
        (-0.96,  0.76),
        (-1.00,  0.00),
        (-0.96, -0.76),
        (-0.52, -1.00),
        ( 0.72, -1.00),
        ( 1.00, -0.76),
        ( 1.05,  0.00),
    ]
    for i in range(n_st):
        ang, zc, r_mid, hh, ht = curve[i]
        p = Vector(pts3[i])
        p_prev = Vector(pts3[max(0, i - 1)])
        p_next = Vector(pts3[min(n_st - 1, i + 1)])
        tang = (p_next - p_prev).normalized()
        rad_out = enrm(ang)
        # Always-continuous C2 frame: v_up strictly upward (+Z proj), u_out strictly radially outward!
        v_up = (Z_AXIS - tang * Z_AXIS.dot(tang))
        if v_up.length < 1e-4:
            v_up = Vector((0.0, 0.0, 1.0))
        else:
            v_up.normalize()
        u_out = (rad_out - tang * rad_out.dot(tang) - v_up * rad_out.dot(v_up))
        if u_out.length < 1e-4:
            u_out = rad_out
        else:
            u_out.normalize()
        if u_out.dot(rad_out) < 0:
            u_out = -u_out
        rib_secs.append([p + u_out * (du * ht) + v_up * (dv * hh) for du, dv in prof_uv])
        # Continuous warm golden recessed LED strip hugging the inner underside bevel of the ribbon!
        if 3 <= i <= n_st - 3:
            c_led = p - u_out * (ht * 0.82) - v_up * (hh * 0.56)
            rib_led_secs.append([
                c_led - u_out * 0.032 - v_up * 0.032,
                c_led + u_out * 0.032 - v_up * 0.032,
                c_led + u_out * 0.032 + v_up * 0.032,
                c_led - u_out * 0.032 + v_up * 0.032,
            ])
    sj.sweep(bm, rib_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_led_ribbon, rib_led_secs, loop=False, closed=True, cap=True)

    # 4. Sculpted Right Base Flaring Buttress Foot (matching the iconic right ground arch in clean.png!)
    right_foot_knots = np.array([
        [-22.0, -0.08, 6.85, 0.68, 0.27],
        [-24.0,  0.95, 7.16, 0.62, 0.26],
        [-28.0,  2.15, 7.46, 0.58, 0.26],
        [-34.0,  3.35, 7.56, 0.60, 0.27],
        [-42.0,  3.75, 7.44, 0.52, 0.25],
    ], dtype=float)
    rf_ts = np.linspace(0.0, 1.0, 20)
    rf_k = np.linspace(0.0, 1.0, len(right_foot_knots))
    rf_arr = np.column_stack([np.interp(rf_ts, rf_k, right_foot_knots[:, c]) for c in range(5)])
    for _ in range(4):
        rf_arr[1:-1] = 0.25 * rf_arr[:-2] + 0.5 * rf_arr[1:-1] + 0.25 * rf_arr[2:]
    rf_pts = np.array([[ept(r[0], r[2], r[1]).x, ept(r[0], r[2], r[1]).y, r[1]] for r in rf_arr])
    rf_secs = []
    for i in range(len(rf_arr)):
        ang, zc, _, hh, ht = rf_arr[i]
        p = Vector(rf_pts[i])
        tang = (Vector(rf_pts[min(len(rf_arr) - 1, i + 1)]) - Vector(rf_pts[max(0, i - 1)])).normalized()
        rad_out = enrm(ang)
        v_up = (Z_AXIS - tang * Z_AXIS.dot(tang))
        v_up = v_up.normalized() if v_up.length > 1e-4 else Z_AXIS
        u_out = (rad_out - tang * rad_out.dot(tang) - v_up * rad_out.dot(v_up))
        u_out = u_out.normalized() if u_out.length > 1e-4 else rad_out
        if u_out.dot(rad_out) < 0:
            u_out = -u_out
        rf_secs.append([p + u_out * (du * ht) + v_up * (dv * hh) for du, dv in prof_uv])
    sj.sweep(bm, rf_secs, loop=False, closed=True, cap=True)

    # 5. Sweeping Elliptical Crown Hood Cowl & Smooth Convex PV Roof Dome (Z = 24.10 .. 25.56 m)
    #    Matches the iconic sculpted white overhanging cowl cradling the domed blue PV canopy!
    segs_c = 64
    # Outer sculptural cowl rim looping 360 deg with graceful side flare (wider on +/-X like clean.png!)
    cowl_secs = []
    cowl_led_secs = []
    for k in range(segs_c):
        ang = 360.0 * k / segs_c
        a_rad = math.radians(ang)
        # Organic saddle/wing flare: sweeps slightly wider & slightly lower on left/right cheeks
        flare = 0.28 * (math.cos(a_rad) ** 2) - 0.14 * math.sin(a_rad)
        r_c = R_CROWN_OUT + flare
        z_drop = -0.26 * (math.cos(a_rad) ** 2) + 0.12 * math.sin(a_rad)
        z_rim = CROWN_EAVE_Z + z_drop
        # Smooth organic hood lip cross-section tapering from dome perimeter (r=6.05) out to flared lip (r_c)
        z_dom_edge = dome_z_at(ept(ang, 6.05).x, ept(ang, 6.05).y)
        cowl_secs.append([
            ept(ang, 5.20, SOFFITS_Z[7] - 0.04),
            ept(ang, 5.20, z_dom_edge - 0.06),
            ept(ang, 6.10, z_dom_edge),
            ept(ang, r_c - 0.35, z_rim + 0.42),
            ept(ang, r_c,        z_rim + 0.16),
            ept(ang, r_c - 0.08, z_rim - 0.14),
            ept(ang, r_c - 0.55, z_rim - 0.22),
            ept(ang, 5.65,       SOFFITS_Z[7] - 0.08),
        ])
        # Iconic glowing warm golden LED rim running 360 deg inside the cantilevered crown hood lip!
        cowl_led_secs.append([
            ept(ang, r_c - 0.42, z_rim - 0.23),
            ept(ang, r_c - 0.28, z_rim - 0.23),
            ept(ang, r_c - 0.28, z_rim - 0.17),
            ept(ang, r_c - 0.42, z_rim - 0.17),
        ])
    sj.sweep(bm, cowl_secs, loop=True, closed=True)
    sj.sweep(bm_led_ribbon, cowl_led_secs, loop=True, closed=True)

    # Smooth convex closed roof dome (R = 0 .. 6.22 m) for spotless `roof_laminate.py` 5-LOD fitting!
    # Built as clean concentric rings from center apex to R=6.22 m + underside soffit ceiling at SOFFITS_Z[7]
    n_rings = 14
    r_dome_max = 6.22
    apex_top = bm.verts.new(Vector((0.0, 0.0, dome_z_at(0.0, 0.0))))
    apex_bot = bm.verts.new(Vector((0.0, 0.0, SOFFITS_Z[7] + 0.05)))
    prev_top = None
    prev_bot = None
    for ri in range(1, n_rings + 1):
        rr = r_dome_max * (ri / n_rings)
        ring_top = []
        ring_bot = []
        for k in range(segs_c):
            ang = 360.0 * k / segs_c
            p_xy = ept(ang, rr)
            zt = dome_z_at(p_xy.x, p_xy.y)
            # Gentle concave ceiling vault inside L8 sky lounge
            zb = SOFFITS_Z[7] + 0.05 - 0.05 * (rr / r_dome_max) ** 2
            ring_top.append(bm.verts.new(Vector((p_xy.x, p_xy.y, zt))))
            ring_bot.append(bm.verts.new(Vector((p_xy.x, p_xy.y, zb))))
        if ri == 1:
            for k in range(segs_c):
                kn = (k + 1) % segs_c
                bm.faces.new((apex_top, ring_top[k], ring_top[kn]))
                bm.faces.new((apex_bot, ring_bot[kn], ring_bot[k]))
        else:
            for k in range(segs_c):
                kn = (k + 1) % segs_c
                bm.faces.new((prev_top[k], ring_top[k], ring_top[kn], prev_top[kn]))
                bm.faces.new((prev_bot[k], prev_bot[kn], ring_bot[kn], ring_bot[k]))
        prev_top, prev_bot = ring_top, ring_bot
    # Close dome outer perimeter edge down to bottom ring (outward normal: (+theta) x (-Z) = +r)
    for k in range(segs_c):
        kn = (k + 1) % segs_c
        bm.faces.new((prev_top[k], prev_top[kn], prev_bot[kn], prev_bot[k]))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    enforce_outward_closed_components(bm)
    enforce_outward_closed_components(bm_led_ribbon)

    shell_obj = hst.link_mesh('Ribbon_Lantern_Shell', bm, mats['shell'], smooth=True, sharp_deg=42.0, uv_scale=0.32)

    # Apply Class-A fairing & smooth tangent normal fitting on ceramic shell (zero specular creases!)
    mesh = shell_obj.data
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype='i4')
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype='i4')
    p = np.array([v.co[:] for v in mesh.vertices])
    base_n = np.array([v.normal[:] for v in mesh.vertices])
    repaired = shell_finish.fair_isolated_tips(p, base_n, edges, faces)
    tips = int(np.sum(np.linalg.norm(repaired - p, axis=1) > 1e-6))
    mesh.vertices.foreach_set('co', repaired.astype('f4').ravel())
    mesh.update()
    cur_n = np.array([v.normal[:] for v in mesh.vertices])
    fitted_n = shell_finish.fit_normals(repaired, cur_n, edges, faces)
    mesh.normals_split_custom_set_from_vertices(fitted_n.tolist())
    mesh.update()
    finish_report = dict(
        isolated_tips=tips,
        normals_changed=int((np.linalg.norm(cur_n - fitted_n, axis=1) > 1e-4).sum()),
        max_normal_change_deg=float(np.degrees(np.arccos(
            np.clip((cur_n * fitted_n).sum(axis=1), -1.0, 1.0))).max()),
    )
    print(f'Class-A Ribbon_Lantern_Shell: {len(mesh.loop_triangles)} tris, finish={finish_report}', flush=True)

    ribbon_led_obj = hst.link_mesh('ribbon_lantern_led_bands', bm_led_ribbon, mats['led'], smooth=False, uv_scale=1.0)
    return shell_obj, ribbon_led_obj, finish_report


# ---------------------------------------------------------------------------
# Stage 2: Coupled Domed Photovoltaic Crown (`roof_laminate.py`) + 5-LOD Preflight
# ---------------------------------------------------------------------------
def build_pv_crown(shell_obj, mats):
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    # Sample smooth convex crown dome inside R <= 5.65 m (leaves crisp white ceramic halo border!)
    pts = []
    step = 0.095
    z_band = (DOME_BASE_Z - 0.10, DOME_APEX_Z + 0.30)
    for x in np.arange(-5.8, 5.8 + 1e-4, step):
        for y in np.arange(-5.7, 5.7 + 1e-4, step):
            if math.hypot(x / (5.58 * EX), y / (5.58 * EY)) > 1.0:
                continue
            p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), z_band[1] + 5.0)), -Z_AXIS, 12.0)
            if p is not None and z_band[0] < p.z < z_band[1] and n.z > 0.78:
                pts.append([p.x, p.y, p.z])
    points = np.asarray(pts, dtype=float)
    print(f'  PV [pv_crown]: {len(points)} sampled roof dome points', flush=True)

    field = roof_laminate.fit(points, tree, z_band, inset=0.18, segments=72, rings=10)
    panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
    field['contact'] = report
    print(f'  ROOF pv_crown LOD0: {report}', flush=True)
    if report['clearance_guaranteed_m'] < 0.013:
        raise ValueError(f'PV crown LOD0 clearance below 13 mm: {report["clearance_guaranteed_m"]*1000:.2f} mm')

    preflight_lods = [{'field': 'pv_crown', 'lod': 0, 'clearance_m': float(report['clearance_guaranteed_m'])}]
    parts = [bmesh.new(), bmesh.new()]
    u = np.asarray(field['u'])
    axes = np.column_stack((u, [-u[1], u[0]]))
    uv = ((panel[:, :2] - field['origin']) @ axes) / (8 * 0.166)
    for mesh_bm, triangles in zip(parts, (glass, rim)):
        layer = mesh_bm.loops.layers.uv.get('UVMap') or mesh_bm.loops.layers.uv.new('UVMap')
        verts = {k: mesh_bm.verts.new(panel[k]) for k in np.unique(triangles)}
        for tri in triangles:
            face = mesh_bm.faces.new(tuple(verts[k] for k in tri))
            for loop, k in zip(face.loops, tri):
                loop[layer].uv = uv[k]

    # Inline 5-LOD preflight verification simulating cook.py decimation ratios!
    for level, ratio in ((1, 0.55), (2, 0.30), (3, 0.14), (4, 0.06)):
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
        bpy.context.collection.objects.link(dup)
        bpy.context.view_layer.objects.active = dup
        dec = dup.modifiers.new('LodCheck', 'DECIMATE')
        dec.ratio = ratio
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)
        dup.data.calc_loop_triangles()
        d_xyz = np.asarray([v.co[:] for v in dup.data.vertices])
        d_faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles])
        raw_lod = d_xyz[d_faces].reshape(-1, 3)
        lod_tree = roof_laminate.roof_surface(raw_lod)
        lod_roof = surface_contacts.upward_triangles(raw_lod)
        _, _, _, rep = roof_laminate.construct(field, level, lod_tree, lod_roof)
        clr = float(rep['clearance_guaranteed_m'])
        print(f'  ROOF preflight pv_crown LOD{level}: clr={clr*1000:.1f}mm corr={rep["correction_m"]*1000:.1f}mm', flush=True)
        if clr < 0.013:
            raise ValueError(f'PV crown LOD{level} clearance below 13 mm: {clr*1000:.2f} mm')
        preflight_lods.append({'field': 'pv_crown', 'lod': level, 'clearance_m': clr})
        bpy.data.objects.remove(dup, do_unlink=True)

    cells = hst.link_mesh('solar_pv_arrays', parts[0], mats['solar'], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh('solar_pv_frames', parts[1], mats['frame'], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError('Photovoltaic surface intersects crown dome')
    laminate = dict(support=shell_obj.name, cells=cells.name, edging=edging.name,
                    fields=[field], preflight_lods=preflight_lods)
    return [cells, edging], laminate


# ---------------------------------------------------------------------------
# Stage 3: 8-Storey Glazing, Fluted Cedar Piers, Balustrades, Planters & Interactive Doors
# ---------------------------------------------------------------------------
def build_exterior_millwork_and_doors(mats, out_dir: Path):
    bm_frame = bmesh.new()
    bm_teal = bmesh.new()
    bm_glass = bmesh.new()
    bm_rail_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_oak_ext = bmesh.new()
    bm_steel = bmesh.new()
    bm_bal_stone = bmesh.new()
    bm_soil = bmesh.new()
    bm_sconce_led = bmesh.new()
    bm_base_stone = bmesh.new()
    door_records = []

    def add_vertical_box(bm, p_xy: Vector, z0: float, z1: float, half_w: float, half_d: float, out_n: Vector):
        n = Vector((out_n.x, out_n.y, 0.0)).normalized()
        t = Z_AXIS.cross(n).normalized()
        ring = [Vector((p_xy.x, p_xy.y, z0)) + t * dt + n * dn for dt, dn in (
            (-half_w, -half_d), (half_w, -half_d), (half_w, half_d), (-half_w, half_d)
        )]
        sj.prism(bm, ring, Z_AXIS * (z1 - z0))

    def add_arc_beam(bm, ang0: float, ang1: float, r: float, z0: float, z1: float, half_d: float, segs: int = 12):
        angs = np.linspace(ang0, ang1, segs + 1)
        secs = []
        for a in angs:
            p = ept(a, r)
            n = enrm(a)
            secs.append([
                p - n * half_d + Z_AXIS * z0,
                p + n * half_d + Z_AXIS * z0,
                p + n * half_d + Z_AXIS * z1,
                p - n * half_d + Z_AXIS * z1,
            ])
        sj.sweep(bm, secs, loop=False, closed=True, cap=True)

    # 1. Ground Floor (L1) Dressed Stone Masonry Flank Piers + Warm Sconces (matching clean.png!)
    for sign in (-1.0, 1.0):
        a0, a1 = (-129.0, -114.0) if sign < 0 else (-66.0, -51.0)
        add_arc_beam(bm_base_stone, a0, a1, R_GLASS + 0.34, 0.0, FLOOR_2_Z - SLAB_THICK + 0.02, 0.38, segs=6)
        # Warm glowing vertical architectural stone sconce on front-facing flank pier
        a_sc = -121.5 if sign < 0 else -58.5
        p_sc = ept(a_sc, R_GLASS + 0.74)
        n_sc = enrm(a_sc)
        add_vertical_box(bm_frame, p_sc + n_sc * 0.04, 1.88, 2.34, 0.055, 0.045, n_sc)
        add_vertical_box(bm_sconce_led, p_sc + n_sc * 0.08, 1.94, 2.28, 0.036, 0.026, n_sc)

    # 2. 6 Rhythmic Fluted Vertical Warm Cedar Structural Piers + Deep-Teal Shadow Grooves (L1..L7)
    #    Exterior shows rich closely-spaced honey-cedar vertical fins (matching clean.png!);
    #    Interior face is lined with warm architectural honey oak (never mint green inside rooms!).
    for lvl in range(7):
        z_bot = FLOORS_Z[lvl] - 0.01
        z_top = SOFFITS_Z[lvl] + 0.02
        for p_deg in PIER_CENTERS_DEG:
            a0 = p_deg - PIER_HALF_DEG
            a1 = p_deg + PIER_HALF_DEG
            # Deep dark-teal shadow groove backing strictly on the exterior side behind the cedar fins
            add_arc_beam(bm_teal, a0 - 0.4, a1 + 0.4, R_GLASS + 0.09, z_bot, z_top, 0.055, segs=4)
            # Warm honey-oak interior pilaster lining inside the room (facing inward!)
            add_arc_beam(bm_oak_ext, a0 - 0.3, a1 + 0.3, R_GLASS - 0.01, z_bot, z_top, 0.050, segs=4)
            # 8 tightly-spaced warm vertical honey-cedar ribs proud of the deep-teal shadow reveal!
            for a_rib in np.linspace(a0 + 0.8, a1 - 0.8, 8):
                p_r = ept(a_rib, R_GLASS + 0.21)
                add_vertical_box(bm_cedar, p_r, z_bot + 0.01, z_top - 0.01, 0.062, 0.068, enrm(a_rib))
            # Slim bronze vertical edge channels cleanly framing the timber pier against adjacent glass
            for a_edge in (a0, a1):
                add_vertical_box(bm_frame, ept(a_edge, R_GLASS + 0.05), z_bot, z_top, 0.030, 0.092, enrm(a_edge))

    # 3. 8-Storey Planar-Per-Bay Architectural Glazing + Bronze Frames + Interactive Exterior Doors!
    #    - L1 front bay (-113..-67 deg): center opening = Interactive Hinged `main_entry` door!
    #    - L2 front bay (-113..-67 deg) center pane = Interactive Sliding `l2_balcony_south_slide`!
    #    - L2 front-east bay (-53..-7 deg) center pane = Interactive Sliding `l2_balcony_east_slide`!
    #    - L3..L7: 6 panoramic 3-pane glazed bays per floor (18 panes/floor).
    #    - L8 (Sky Lantern Penthouse): uninterrupted 360-deg 24-pane panoramic crystal drum!
    for lvl in range(7):
        z_fl = FLOORS_Z[lvl]
        z_top = SOFFITS_Z[lvl]
        for bay_i, (a_start, a_end) in enumerate(GLASS_BAY_ARCS):
            # Top & bottom bronze transoms
            add_arc_beam(bm_frame, a_start, a_end, R_GLASS, z_top - 0.048, z_top + 0.020, 0.055, segs=6)
            # Skip sill across L1 main_entry and L2 sliding door bays (flush threshold!)
            n_panes = 3
            angs = np.linspace(a_start, a_end, n_panes + 1)
            for k in range(1, n_panes):
                # Mullion between panes
                add_vertical_box(bm_frame, ept(angs[k], R_GLASS), z_fl - 0.01, z_top + 0.01, 0.028, 0.052, enrm(angs[k]))

            for k in range(n_panes):
                a0, a1 = float(angs[k]), float(angs[k + 1])
                p0 = ept(a0, R_GLASS)
                p1 = ept(a1, R_GLASS)
                chord = p1 - p0
                u_bay = chord.normalized()
                out_n = Vector((u_bay.y, -u_bay.x, 0.0)).normalized()
                if out_n.dot(enrm(0.5 * (a0 + a1))) < 0:
                    out_n = -out_n

                # Interactive Door #1: L1 Main Hinged Slatted-Oak + LED Lobby Entrance Door
                if lvl == 0 and bay_i == 0 and k == 1:
                    dw = 1.44
                    dh = 2.32
                    mid = 0.5 * (p0 + p1)
                    # Transom above the 2.32 m tall door up to 3.12 m lobby ceiling (glazed fanlight!)
                    add_arc_beam(bm_frame, a0, a1, R_GLASS, z_fl + dh, z_fl + dh + 0.055, 0.055, segs=2)
                    bm_glass.faces.new((
                        bm_glass.verts.new(p0 + Z_AXIS * (z_fl + dh + 0.055)),
                        bm_glass.verts.new(p1 + Z_AXIS * (z_fl + dh + 0.055)),
                        bm_glass.verts.new(p1 + Z_AXIS * (z_top - 0.045)),
                        bm_glass.verts.new(p0 + Z_AXIS * (z_top - 0.045)),
                    ))
                    # Narrow fixed sidelights if bay chord > dw
                    d_left = mid - u_bay * (dw * 0.5)
                    d_right = mid + u_bay * (dw * 0.5)
                    for jp in (d_left, d_right):
                        add_vertical_box(bm_frame, jp, z_fl - 0.01, z_fl + dh + 0.04, 0.032, 0.065, out_n)
                    # Satin stainless threshold plate flush with floor
                    hst.add_beam(bm_steel, d_left + Z_AXIS * (FLOOR_1_Z + 0.008),
                                 d_right + Z_AXIS * (FLOOR_1_Z + 0.008), 0.13, 0.008)
                    # Build movable hinged slatted-oak + glowing LED leaf & export via interactive_doors!
                    bm_d_wood = bmesh.new()
                    bm_d_frame = bmesh.new()
                    bm_d_led = bmesh.new()
                    bm_d_steel = bmesh.new()
                    bm_d_glass = bmesh.new()

                    def dpt(lx, ld, lz):
                        return mid + u_bay * lx + out_n * ld + Z_AXIS * (z_fl + lz)

                    # Sculpted oak door stiles & top/bottom rails framing a tall clear vision glass + slatted oak side!
                    # Left slatted oak body (lx = -0.70 .. -0.02) + right vertical clear glass vision lite (lx = +0.02 .. +0.66)
                    sj.prism(bm_d_wood, [
                        dpt(-dw * 0.485, 0.036, 0.010), dpt(0.02, 0.036, 0.010),
                        dpt(0.02, 0.036, dh - 0.015), dpt(-dw * 0.485, 0.036, dh - 0.015),
                    ], -out_n * 0.072)
                    # Right bronze perimeter stile + rails around glass vision panel
                    sj.prism(bm_d_wood, [
                        dpt(dw * 0.485 - 0.11, 0.036, 0.010), dpt(dw * 0.485, 0.036, 0.010),
                        dpt(dw * 0.485, 0.036, dh - 0.015), dpt(dw * 0.485 - 0.11, 0.036, dh - 0.015),
                    ], -out_n * 0.072)
                    for rz0, rz1 in ((0.010, 0.22), (dh - 0.16, dh - 0.015)):
                        sj.prism(bm_d_wood, [
                            dpt(0.02, 0.036, rz0), dpt(dw * 0.485 - 0.11, 0.036, rz0),
                            dpt(dw * 0.485 - 0.11, 0.036, rz1), dpt(0.02, 0.036, rz1),
                        ], -out_n * 0.072)
                    bm_d_glass.faces.new((
                        bm_d_glass.verts.new(dpt(0.02, 0.0, 0.22)),
                        bm_d_glass.verts.new(dpt(dw * 0.485 - 0.11, 0.0, 0.22)),
                        bm_d_glass.verts.new(dpt(dw * 0.485 - 0.11, 0.0, dh - 0.16)),
                        bm_d_glass.verts.new(dpt(0.02, 0.0, dh - 0.16)),
                    ))
                    # Vertical slatted bronze accent grooves + vertical warm LED lantern bar + ergonomic 1.05 m pull bar!
                    for sign_f, fd in ((1.0, 0.038), (-1.0, -0.038)):
                        for sx in np.linspace(-dw * 0.42, -0.08, 6):
                            hst.add_beam(bm_d_frame, dpt(sx, fd, 0.03), dpt(sx, fd, dh - 0.03), 0.004, 0.003, up=out_n)
                        hst.add_beam(bm_d_led, dpt(-0.02, fd + sign_f * 0.008, 0.08),
                                     dpt(-0.02, fd + sign_f * 0.008, dh - 0.08), 0.014, 0.004, up=out_n)
                        # Ergonomic brushed-steel pull handle on latch side (left, away from right hinge pivot!)
                        hx = -0.34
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
                        out_dir, 'main_entry',
                        [
                            ('wood', bm_d_wood, mats['cedar'], True, 35.0, 0.55),
                            ('frame', bm_d_frame, mats['frame'], False, 35.0, 1.0),
                            ('led', bm_d_led, mats['led'], False, 35.0, 1.0),
                            ('steel', bm_d_steel, mats['steel'], True, 35.0, 1.0),
                            ('glass', bm_d_glass, mats['glass'], False, 35.0, 0.5),
                        ],
                        pivot=e_piv, closed_yaw_rad=e_yaw, link_mesh_fn=hst.link_mesh,
                    )
                    door_records.append({
                        'id': 'main_entry', 'glb': str(e_glb), 'glb_sha256': e_sha,
                        'kind': 'hinged', 'initial_open': False,
                        'pivot': [round(e_piv.x, 4), round(e_piv.y, 4), round(e_piv.z, 4)],
                        'closed_yaw_deg': round(math.degrees(e_yaw), 3),
                        'swing_deg': -94.0,
                        'slide': [0.0, 0.0, 0.0],
                        'barrier': [[round(d_left.x, 4), round(d_left.y, 4)],
                                    [round(d_right.x, 4), round(d_right.y, 4)]],
                        'z_range': [round(FLOOR_1_Z, 3), round(z_fl + dh, 3)],
                        'interact_radius': 2.6, 'sky_vis': 0.76, 'warm_lamp': 0.35, 'ao': 0.88,
                    })
                    continue

                # Interactive Doors #3 & #4: L2 Wrap-Around Balcony Sliding Glass Bays (South & Front-East!)
                if lvl == 1 and k == 1 and bay_i in (0, 1):
                    door_id = 'l2_balcony_south_slide' if bay_i == 0 else 'l2_balcony_east_slide'
                    dh_sl = 2.30
                    # Transom above sliding bay (from 2.30 m up to 2.72 m soffit)
                    add_arc_beam(bm_frame, a0, a1, R_GLASS, z_fl + dh_sl, z_fl + dh_sl + 0.048, 0.055, segs=2)
                    bm_glass.faces.new((
                        bm_glass.verts.new(p0 + Z_AXIS * (z_fl + dh_sl + 0.048)),
                        bm_glass.verts.new(p1 + Z_AXIS * (z_fl + dh_sl + 0.048)),
                        bm_glass.verts.new(p1 + Z_AXIS * (z_top - 0.045)),
                        bm_glass.verts.new(p0 + Z_AXIS * (z_top - 0.045)),
                    ))
                    # Flush brushed-steel sliding floor tracks
                    for d_tr in (-0.055, 0.055):
                        hst.add_beam(bm_steel, p0 + out_n * d_tr + Z_AXIS * (z_fl + 0.003),
                                     p1 + out_n * d_tr + Z_AXIS * (z_fl + 0.003), 0.012, 0.004)
                    bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
                        p0, p1, z_fl, z_fl + dh_sl, out_n,
                        track_offset=-0.055, handle_height=DOOR_HANDLE_CENTER_Z, handle_side=0.22,
                    )
                    s_piv = Vector((p0.x, p0.y, z_fl))
                    s_yaw = math.atan2(u_bay.y, u_bay.x)
                    s_slide = -(p1 - p0) * 0.94
                    s_glb, s_sha = interactive_doors.export_door_glb(
                        out_dir, door_id,
                        [
                            ('frame', bm_sf, mats['frame'], False, 35.0, 1.0),
                            ('glass', bm_sg, mats['glass'], False, 35.0, 0.5),
                            ('steel', bm_ss, mats['steel'], True, 35.0, 1.0),
                        ],
                        pivot=s_piv, closed_yaw_rad=s_yaw, link_mesh_fn=hst.link_mesh,
                    )
                    door_records.append({
                        'id': door_id, 'glb': str(s_glb), 'glb_sha256': s_sha,
                        'kind': 'sliding', 'initial_open': False,
                        'pivot': [round(s_piv.x, 4), round(s_piv.y, 4), round(s_piv.z, 4)],
                        'closed_yaw_deg': round(math.degrees(s_yaw), 3),
                        'swing_deg': 0.0,
                        'slide': [round(s_slide.x, 4), round(s_slide.y, 4), 0.0],
                        'barrier': [[round(p0.x, 4), round(p0.y, 4)], [round(p1.x, 4), round(p1.y, 4)]],
                        'z_range': [round(z_fl, 3), round(z_fl + dh_sl, 3)],
                        'interact_radius': 2.6, 'sky_vis': 0.80, 'warm_lamp': 0.30, 'ao': 0.90,
                    })
                    continue

                # Standard fixed sill + clear architectural glass pane
                add_arc_beam(bm_frame, a0, a1, R_GLASS, z_fl - 0.015, z_fl + 0.032, 0.055, segs=2)
                bm_glass.faces.new((
                    bm_glass.verts.new(p0 + Z_AXIS * (z_fl + 0.025)),
                    bm_glass.verts.new(p1 + Z_AXIS * (z_fl + 0.025)),
                    bm_glass.verts.new(p1 + Z_AXIS * (z_top - 0.042)),
                    bm_glass.verts.new(p0 + Z_AXIS * (z_top - 0.042)),
                ))

    # L8 Sky Lantern Penthouse: uninterrupted 360-deg 24-pane panoramic crystal lantern!
    z8_bot, z8_top = FLOORS_Z[7], SOFFITS_Z[7]
    n8_bays = 24
    angs8 = np.linspace(0.0, 360.0, n8_bays + 1)
    add_arc_beam(bm_frame, 0.0, 360.0, R_GLASS, z8_bot - 0.015, z8_bot + 0.040, 0.055, segs=48)
    add_arc_beam(bm_frame, 0.0, 360.0, R_GLASS, z8_top - 0.055, z8_top + 0.025, 0.055, segs=48)
    for k in range(n8_bays):
        a0, a1 = float(angs8[k]), float(angs8[k + 1])
        add_vertical_box(bm_frame, ept(a0, R_GLASS), z8_bot, z8_top, 0.024, 0.046, enrm(a0))
        p0, p1 = ept(a0, R_GLASS), ept(a1, R_GLASS)
        bm_glass.faces.new((
            bm_glass.verts.new(p0 + Z_AXIS * (z8_bot + 0.035)),
            bm_glass.verts.new(p1 + Z_AXIS * (z8_bot + 0.035)),
            bm_glass.verts.new(p1 + Z_AXIS * (z8_top - 0.050)),
            bm_glass.verts.new(p0 + Z_AXIS * (z8_top - 0.050)),
        ))

    # 4. 7 Tiers of Balcony Walking Decks, Warm Oak Soffits, Glass Balustrades, Handrails & Planters!
    #    Plus grand ribbed warm cedar soffit vault lining the underside of the L8 overhanging crown hood!
    hand_sec = [(0.026 * math.cos(i * math.tau / 6), 0.022 * math.sin(i * math.tau / 6)) for i in range(6)]
    for lvl_idx, r_bal in enumerate(R_BAL_LEVELS):
        lvl = lvl_idx + 1   # 1..7 (L2..L8)
        z_fl = FLOORS_Z[lvl]
        z_deck = z_fl - 0.008  # 8 mm flush exterior drainage drop
        z_sof = z_fl - SLAB_THICK + 0.018
        r_rail = r_bal - 0.16
        segs_b = 48 if lvl == 1 else 36  # Extra-smooth L2 walkable balcony

        # Balcony paved stone top walking deck ring (from R_GLASS to r_bal - 0.09)
        ring_in = [bm_bal_stone.verts.new(ept(360.0 * k / segs_b, R_GLASS - 0.02, z_deck)) for k in range(segs_b)]
        ring_out = [bm_bal_stone.verts.new(ept(360.0 * k / segs_b, r_bal - 0.08, z_deck)) for k in range(segs_b)]
        for k in range(segs_b):
            kn = (k + 1) % segs_b
            bm_bal_stone.faces.new((ring_in[k], ring_out[k], ring_out[kn], ring_in[kn]))

        # Warm recessed honey-oak balcony ceiling soffit (underside of slab, 18 mm below ceramic recess, facing -Z!)
        sof_in = [bm_oak_ext.verts.new(ept(360.0 * k / segs_b, R_GLASS - 0.02, z_sof)) for k in range(segs_b)]
        sof_out = [bm_oak_ext.verts.new(ept(360.0 * k / segs_b, r_bal - 0.22, z_sof)) for k in range(segs_b)]
        for k in range(segs_b):
            kn = (k + 1) % segs_b
            f_sof = bm_oak_ext.faces.new((sof_in[k], sof_in[kn], sof_out[kn], sof_out[k]))
            f_sof.normal_update()
            if f_sof.normal.z > 0:
                f_sof.normal_flip()

        # Sleek brushed-steel base shoe + clear architectural glass balustrade + warm oak top handrail
        shoe_secs = []
        rail_secs = []
        g_cols = []
        for k in range(segs_b):
            ang = 360.0 * k / segs_b
            p = ept(ang, r_rail)
            n = enrm(ang)
            shoe_secs.append([
                p - n * 0.028 + Z_AXIS * (z_deck - 0.005),
                p + n * 0.028 + Z_AXIS * (z_deck - 0.005),
                p + n * 0.028 + Z_AXIS * (z_deck + 0.060),
                p - n * 0.028 + Z_AXIS * (z_deck + 0.060),
            ])
            rail_secs.append([p + n * dx + Z_AXIS * (z_deck + BAL_RAIL_H + dz) for dx, dz in hand_sec])
            g_cols.append([p + Z_AXIS * (z_deck + 0.055), p + Z_AXIS * (z_deck + BAL_RAIL_H - 0.015)])
        sj.sweep(bm_steel, shoe_secs, loop=True, closed=True)
        sj.sweep(bm_oak_ext, rail_secs, loop=True, closed=True)
        sj.sweep(bm_rail_glass, g_cols, loop=True, closed=False)

        # Perimeter Architectural Balcony Planter Troughs + Dark 2K `farm_soil` Beds!
        # Tucked neatly just inside the glass balustrade (r_p_in .. r_p_out) so walk lane stays >= 0.90 m!
        r_p_out = r_rail - 0.05
        r_p_in = r_rail - 0.46
        h_p = 0.44
        for a0, a1 in PLANTER_ARCS.get(lvl, []):
            p_segs = 6
            angs_p = np.linspace(a0, a1, p_segs + 1)
            trough_secs = []
            soil_in_v, soil_out_v = [], []
            for a in angs_p:
                trough_secs.append([
                    ept(a, r_p_in,  z_deck - 0.004),
                    ept(a, r_p_out, z_deck - 0.004),
                    ept(a, r_p_out, z_deck + h_p),
                    ept(a, r_p_out - 0.045, z_deck + h_p),
                    ept(a, r_p_out - 0.045, z_deck + h_p - 0.07),
                    ept(a, r_p_in + 0.045,  z_deck + h_p - 0.07),
                    ept(a, r_p_in + 0.045,  z_deck + h_p),
                    ept(a, r_p_in,  z_deck + h_p),
                ])
                soil_in_v.append(bm_soil.verts.new(ept(a, r_p_in + 0.04, z_deck + h_p - 0.055)))
                soil_out_v.append(bm_soil.verts.new(ept(a, r_p_out - 0.04, z_deck + h_p - 0.055)))
            sj.sweep(bm_bal_stone, trough_secs, loop=False, closed=True, cap=True)
            for k in range(p_segs):
                bm_soil.faces.new((soil_in_v[k], soil_out_v[k], soil_out_v[k + 1], soil_in_v[k + 1]))

    # 5. Grand Ribbed Warm Oak Soffit Underside of the L8 Crown Overhang (signature detail in clean.png!)
    n_c_ribs = 56
    for k in range(n_c_ribs):
        ang = 360.0 * k / n_c_ribs
        a_rad = math.radians(ang)
        flare = 0.28 * (math.cos(a_rad) ** 2) - 0.14 * math.sin(a_rad)
        z_drop = -0.26 * (math.cos(a_rad) ** 2) + 0.12 * math.sin(a_rad)
        p_in = ept(ang, R_GLASS + 0.05, SOFFITS_Z[7] - 0.04)
        p_out = ept(ang, R_CROWN_OUT + flare - 0.56, CROWN_EAVE_Z + z_drop - 0.18)
        hst.add_beam(bm_cedar, p_in, p_out, 0.036, 0.042)

    for bm in (bm_frame, bm_teal, bm_cedar, bm_oak_ext, bm_steel, bm_bal_stone, bm_soil, bm_sconce_led, bm_base_stone):
        enforce_outward_closed_components(bm)

    # Guarantee open horizontal balcony oak soffit sheets strictly face DOWNWARD (-Z),
    # balcony walking deck sheets strictly face UPWARD (+Z), and planter soil sheets face UPWARD (+Z)!
    for f in bm_oak_ext.faces:
        if all(len(e.link_faces) <= 2 for e in f.edges) and any(len(e.link_faces) == 1 for e in f.edges):
            if abs(f.normal.z) > 0.9 and f.normal.z > 0:
                f.normal_flip()
    for bm_up in (bm_bal_stone, bm_soil):
        for f in bm_up.faces:
            if any(len(e.link_faces) == 1 for e in f.edges) and abs(f.normal.z) > 0.9 and f.normal.z < 0:
                f.normal_flip()

    # Orient single-sided glass quads consistently radially outward!
    for bm_g in (bm_glass, bm_rail_glass):
        bm_g.normal_update()
        for f in bm_g.faces:
            c = f.calc_center_median()
            out_dir = Vector((c.x, c.y, 0.0))
            if out_dir.length > 1e-4 and f.normal.dot(out_dir) < 0:
                f.normal_flip()

    objs = [
        hst.link_mesh('glazing_frames', bm_frame, mats['frame'], smooth=False, uv_scale=1.0),
        hst.link_mesh('teal_reveals', bm_teal, mats['teal'], smooth=True, sharp_deg=42.0, uv_scale=0.50),
        hst.link_mesh('architectural_glass', bm_glass, mats['glass'], smooth=False, uv_scale=0.50),
        hst.link_mesh('balcony_glass_rails', bm_rail_glass, mats['glass'], smooth=True, sharp_deg=55.0, uv_scale=0.50),
        hst.link_mesh('cedar_facade_piers', bm_cedar, mats['cedar'], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        hst.link_mesh('balcony_oak_soffits', bm_oak_ext, mats['oak'], smooth=True, sharp_deg=40.0, uv_scale=0.50),
        hst.link_mesh('arch_steel_hardware', bm_steel, mats['steel'], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh('balcony_decks_planters', bm_bal_stone, mats['balcony_stone'], smooth=True, sharp_deg=38.0, uv_scale=0.45),
        hst.link_mesh('balcony_planter_soil', bm_soil, mats['soil'], smooth=False, uv_scale=0.80),
        hst.link_mesh('entry_stone_piers', bm_base_stone, mats['stone'], smooth=True, sharp_deg=38.0, uv_scale=0.45),
        hst.link_mesh('entry_sconce_leds', bm_sconce_led, mats['led'], smooth=False, uv_scale=1.0),
    ]
    return objs, door_records


# ---------------------------------------------------------------------------
# Stage 4: 3-Step Curved Travertine Arrival Plinth & Buried Hillside Retaining Skirt
# ---------------------------------------------------------------------------
def build_plinth_and_foundation(mats):
    bm_plinth = bmesh.new()
    bm_skirt = bmesh.new()
    bm_pled = bmesh.new()

    def make_apron_poly(r_outer: float, r_inner: float, ang0: float, ang1: float, segs: int = 16):
        pts = [ept(a, r_outer) for a in np.linspace(ang0, ang1, segs + 1)]
        pts += [ept(a, r_inner) for a in np.linspace(ang1, ang0, segs + 1)]
        return pts

    # Wide sweeping curved travertine arrival apron & 3 non-overlapping gentle steps facing -Y
    # Step 0 (Z=0.155 m) sits +5 mm proud of Exolune PATH_LIFT=0.15 m; risers = 0.052, 0.061, 0.062 m!
    sj.top_slab(bm_plinth, make_apron_poly(7.68, 7.03, -118.0, -62.0, 16), Z_STEP_0, -0.02, bevel=0.010)
    sj.top_slab(bm_plinth, make_apron_poly(7.05, 6.46, -118.0, -62.0, 16), Z_STEP_1, -0.02, bevel=0.010)
    sj.top_slab(bm_plinth, make_apron_poly(6.48, 5.94, -118.0, -62.0, 16), Z_STEP_2, -0.02, bevel=0.010)
    sj.top_slab(bm_plinth, make_apron_poly(5.96, 5.05, -122.0, -58.0, 16), FLOOR_1_Z, -0.02, bevel=0.010)

    # Subtle recessed warm step nosing LED strip along front step 1 edge
    for k in range(10):
        a0 = -108.0 + k * 3.6
        a1 = a0 + 3.6
        hst.add_beam(bm_pled, ept(a0, 7.06, Z_STEP_1 - 0.018), ept(a1, 7.06, Z_STEP_1 - 0.018), 0.010, 0.008)

    # Buried hillside retaining foundation plinth (`foundation_plinth`, strictly down to SKIRT_BOTTOM_Z = -1.80 m!)
    segs_s = 56
    sk_top, sk_bot = [], []
    for k in range(segs_s):
        ang = 360.0 * k / segs_s
        # Follows outer base footprint cleanly; tucked under front step 0 at -Y so zero overlap!
        in_front = (-120.0 <= ang - 360.0 <= -60.0) or (-120.0 <= ang <= -60.0)
        r_s = 7.45 if in_front else 6.72
        z_t = 0.08 if in_front else 0.16
        sk_top.append(bm_skirt.verts.new(ept(ang, r_s, z_t)))
        sk_bot.append(bm_skirt.verts.new(ept(ang, r_s * 0.99, SKIRT_BOTTOM_Z)))
    for k in range(segs_s):
        kn = (k + 1) % segs_s
        bm_skirt.faces.new((sk_top[k], sk_top[kn], sk_bot[kn], sk_bot[k]))
    bm_skirt.faces.new(list(reversed(sk_bot)))

    for bm in (bm_plinth, bm_skirt, bm_pled):
        enforce_outward_closed_components(bm)

    return [
        hst.link_mesh('entry_steps_plinth', bm_plinth, mats['stone'], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh('entry_step_led', bm_pled, mats['led'], smooth=False, uv_scale=1.0),
        hst.link_mesh('foundation_plinth', bm_skirt, mats['dark_stone'], smooth=True, sharp_deg=45.0, uv_scale=0.40),
    ]


# ---------------------------------------------------------------------------
# Stage 5: 8-Storey Interiors, Curved Staircase, L2 Apartment Door & Glowing Ceiling Halos
# ---------------------------------------------------------------------------
def build_interiors_stair_and_apt_door(mats, out_dir: Path, door_records: list):
    bm_f1 = bmesh.new()
    bm_f2 = bmesh.new()
    bm_upper_fl = bmesh.new()
    bm_wood_walls = bmesh.new()
    bm_ceil_oak = bmesh.new()
    bm_ceil_led = bmesh.new()
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    bm_counter = bmesh.new()
    bm_curt = bmesh.new()

    def add_disk_with_hole(bm_top, bm_bot, z_top: float, z_bot: float | None, r_out: float, hole_pts=None, segs: int = 48):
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

    # 1. L1 Continuous Warm Oak Lobby Floor (Z = FLOOR_1_OAK = 0.340 m)
    add_disk_with_hole(bm_f1, None, FLOOR_1_OAK, None, R_FLOOR_IN + 0.04, segs=48)

    # 2. L2 Walkable Oak Floor with Exact Open Curved Stairwell Cutout (`205 -> 10 deg` clockwise around CORE_C)
    def stair_well_hole(z_val: float):
        angs = np.linspace(STAIR_END_DEG, STAIR_START_DEG, 32)
        pts = [CORE_C + polar(a) * STAIR_R_WELL + Z_AXIS * z_val for a in angs]
        pts += [CORE_C + polar(a) * (CORE_R + 0.02) + Z_AXIS * z_val for a in reversed(angs)]
        return list(reversed(pts))

    add_disk_with_hole(bm_f2, bm_ceil_oak, FLOOR_2_Z, SOFFITS_Z[0], R_FLOOR_IN + 0.04,
                       hole_pts=stair_well_hole(FLOOR_2_Z), segs=48)

    # 3. Upper Floors L3 .. L8 Warm Oak Floor Slabs & Ceiling Soffits (visible & warm lit behind ALL glazing!)
    for lvl in range(2, 8):
        z_fl = FLOORS_Z[lvl]
        z_sof_below = SOFFITS_Z[lvl - 1]
        add_disk_with_hole(bm_upper_fl, bm_ceil_oak, z_fl, z_sof_below, R_FLOOR_IN + 0.04, segs=36)

    # 4. Central Curved Warm-Oak Lift/Service Core Drum (L1..L7) + Lift Door Frame Cue
    #    Rises cleanly from L1 floor (0.34 m) to L7 ceiling soffit (21.21 m, strictly below L8 slab)
    #    so L8 is a breathtaking open-plan panoramic sky lantern lounge matching `ribbon_lantern-clean.png`!
    segs_core = 24
    core_bot = [CORE_C + polar(360.0 * k / segs_core) * CORE_R + Z_AXIS * FLOOR_1_OAK for k in range(segs_core)]
    sj.prism(bm_wood_walls, core_bot, Z_AXIS * (SOFFITS_Z[6] - FLOOR_1_OAK))
    # Brushed steel elevator surround + split bronze double-door panels & glowing call indicator on SE core face!
    for z_el in (FLOOR_1_OAK, FLOOR_2_Z):
        d_el = polar(-50.0)
        t_el = Z_AXIS.cross(d_el).normalized()
        c_el = CORE_C + d_el * (CORE_R + 0.02)
        for sign_e in (-1.0, 1.0):
            hst.add_beam(bm_st_steel, c_el + t_el * (sign_e * 0.48) + Z_AXIS * z_el,
                         c_el + t_el * (sign_e * 0.48) + Z_AXIS * (z_el + 2.18), 0.034, 0.030)
            # Brushed satin double elevator leaf panels (subtle center shadow reveal!)
            p_leaf = c_el + t_el * (sign_e * 0.23) + d_el * 0.008
            sj.prism(bm_st_steel, [
                p_leaf - t_el * 0.215 - d_el * 0.014 + Z_AXIS * (z_el + 0.005),
                p_leaf + t_el * 0.215 - d_el * 0.014 + Z_AXIS * (z_el + 0.005),
                p_leaf + t_el * 0.215 + d_el * 0.014 + Z_AXIS * (z_el + 0.005),
                p_leaf - t_el * 0.215 + d_el * 0.014 + Z_AXIS * (z_el + 0.005),
            ], Z_AXIS * 2.14)
        hst.add_beam(bm_st_steel, c_el - t_el * 0.51 + Z_AXIS * (z_el + 2.18),
                     c_el + t_el * 0.51 + Z_AXIS * (z_el + 2.18), 0.036, 0.032)
        # Glowing warm floor-indicator LED bar above the elevator transom!
        hst.add_beam(bm_ceil_led, c_el - t_el * 0.14 + d_el * 0.03 + Z_AXIS * (z_el + 2.26),
                     c_el + t_el * 0.14 + d_el * 0.03 + Z_AXIS * (z_el + 2.26), 0.016, 0.012)

    # 5. L2 Vestibule Partition Wall + Interactive Hinged Apartment Entry Door (`l2_apt_door`, Door #2!)
    #    Cleanly separates the L2 stair landing (Y > 0.45) from the visitable L2 show apartment (Y < 0.45)!
    wall_y = 0.45
    apt_d_x0, apt_d_x1 = 2.08, 3.18    # 1.10 m clear doorway centered at X = 2.63 m
    apt_dh = 2.24
    z2_top = SOFFITS_Z[1]

    def add_box(bm, x0, x1, y0, y1, z0, z1):
        res = bmesh.ops.create_cube(bm, size=1.0)
        M = (Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)))
             @ Matrix.Diagonal((abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1.0)))
        bmesh.ops.transform(bm, matrix=M, verts=res['verts'])

    # East partition segments flanking `l2_apt_door` + transom header above door
    add_box(bm_wood_walls, 0.85, apt_d_x0, wall_y - 0.075, wall_y + 0.075, FLOOR_2_Z, z2_top)
    add_box(bm_wood_walls, apt_d_x1, 5.26, wall_y - 0.075, wall_y + 0.075, FLOOR_2_Z, z2_top)
    add_box(bm_wood_walls, apt_d_x0, apt_d_x1, wall_y - 0.075, wall_y + 0.075, FLOOR_2_Z + apt_dh, z2_top)
    # West privacy partition closing west flank of L2 stair landing (from stairwell edge to west glazing pier!)
    add_box(bm_wood_walls, -5.26, -2.42, 0.55 - 0.075, 0.55 + 0.075, FLOOR_2_Z, z2_top)
    # Slim oak credenza/kitchenette counter tucked neatly against the apartment face of the west partition!
    add_box(bm_wood_walls, -4.65, -2.55, -0.05, 0.48, FLOOR_2_Z, FLOOR_2_Z + 0.86)
    add_box(bm_counter, -4.68, -2.52, -0.08, 0.49, FLOOR_2_Z + 0.86, FLOOR_2_Z + 0.91)
    # Warm under-cabinet LED glow strip along the L2 kitchenette wall
    hst.add_beam(bm_ceil_led, (-4.55, 0.44, FLOOR_2_Z + 1.52), (-2.65, 0.44, FLOOR_2_Z + 1.52), 0.012, 0.006)
    add_box(bm_wood_walls, -4.60, -2.60, 0.14, 0.48, FLOOR_2_Z + 1.54, FLOOR_2_Z + 2.38)

    # Export Interactive Hinged Door #2 (`l2_apt_door`) via `interactive_doors.py`
    bm_ad_wood = bmesh.new()
    bm_ad_steel = bmesh.new()
    bm_ad_frame = bmesh.new()
    add_box(bm_ad_wood, apt_d_x0 + 0.015, apt_d_x1 - 0.015, wall_y - 0.026, wall_y + 0.026,
            FLOOR_2_Z + 0.010, FLOOR_2_Z + apt_dh - 0.012)
    # Subtle architectural vertical groove & brushed-steel pull handle at true 1:1 height (1.05 m)
    hx_ad = apt_d_x0 + 0.14
    for sign_y in (-1.0, 1.0):
        hst.add_beam(bm_ad_steel, (hx_ad, wall_y + sign_y * 0.068, FLOOR_2_Z + DOOR_HANDLE_CENTER_Z - 0.24),
                     (hx_ad, wall_y + sign_y * 0.068, FLOOR_2_Z + DOOR_HANDLE_CENTER_Z + 0.24), 0.013, 0.013)
        for dz_h in (-0.17, 0.17):
            hst.add_beam(bm_ad_steel, (hx_ad, wall_y + sign_y * 0.024, FLOOR_2_Z + DOOR_HANDLE_CENTER_Z + dz_h),
                         (hx_ad, wall_y + sign_y * 0.068, FLOOR_2_Z + DOOR_HANDLE_CENTER_Z + dz_h), 0.010, 0.010)
    # Bronze door frame jambs on static wall
    for jx in (apt_d_x0, apt_d_x1):
        add_box(bm_ad_frame, jx - 0.02, jx + 0.02, wall_y - 0.085, wall_y + 0.085, FLOOR_2_Z, FLOOR_2_Z + apt_dh)
    # Put frame jambs in static wood/steel wall? Better: export leaf only (wood + steel) and put static jambs in bm_st_steel!
    bm_ad_frame.free()
    for jx in (apt_d_x0, apt_d_x1):
        add_box(bm_st_steel, jx - 0.018, jx + 0.018, wall_y - 0.085, wall_y + 0.085, FLOOR_2_Z, FLOOR_2_Z + apt_dh)

    ad_piv = Vector((apt_d_x1, wall_y, FLOOR_2_Z))
    ad_glb, ad_sha = interactive_doors.export_door_glb(
        out_dir, 'l2_apt_door',
        [
            ('wood', bm_ad_wood, mats['oak'], True, 35.0, 0.55),
            ('steel', bm_ad_steel, mats['steel'], True, 35.0, 1.0),
        ],
        pivot=ad_piv, closed_yaw_rad=math.pi, link_mesh_fn=hst.link_mesh,
    )
    door_records.append({
        'id': 'l2_apt_door', 'glb': str(ad_glb), 'glb_sha256': ad_sha,
        'kind': 'hinged', 'initial_open': False,
        'pivot': [round(ad_piv.x, 4), round(ad_piv.y, 4), round(ad_piv.z, 4)],
        'closed_yaw_deg': 180.0,
        'swing_deg': 95.0,   # swings smoothly southward into the L2 show apartment (clear east entry!)
        'slide': [0.0, 0.0, 0.0],
        'barrier': [[round(apt_d_x0, 4), round(wall_y, 4)], [round(apt_d_x1, 4), round(wall_y, 4)]],
        'z_range': [round(FLOOR_2_Z, 3), round(FLOOR_2_Z + apt_dh, 3)],
        'interact_radius': 2.5, 'sky_vis': 0.55, 'warm_lamp': 0.65, 'ao': 0.85,
    })

    # 6. Warm Inhabited Interior Partitions & Architectural Dividers on L3 .. L7
    #    Gives authentic lived-in apartment depth and warm oak bounce visible through ALL upper glazing!
    for lvl in range(2, 7):
        z0 = FLOORS_Z[lvl]
        z1 = SOFFITS_Z[lvl]
        # Clean radial warm oak apartment divider fins along 90 deg (+Y), 195 deg (WSW), -15 deg (ESE)
        for d_ang in (-18.0, 90.0, 198.0):
            d = polar(d_ang)
            t = Z_AXIS.cross(d).normalized()
            p_a = CORE_C + d * (CORE_R + 0.02)
            p_b = CORE_C + d * 3.10
            if math.hypot(p_b.x, p_b.y) > R_GLASS - 0.65:
                p_b = p_b.normalized() * (R_GLASS - 0.65)
            ring = [p_a - t * 0.07, p_b - t * 0.07, p_b + t * 0.07, p_a + t * 0.07]
            sj.prism(bm_wood_walls, [Vector((p.x, p.y, z0)) for p in ring], Z_AXIS * (z1 - z0))

    # 7. Iconic Glowing Circular Ceiling Ring Chandeliers on ALL 8 Storeys!
    #    Look at `ribbon_lantern-clean.png`: glowing warm circular ceiling halos shine out of EVERY floor,
    #    with dramatic twin glowing rings crowning the L8 panoramic sky lounge!
    def add_ceiling_led_ring(cx: float, cy: float, z_ceil: float, radius: float, band_w: float = 0.11, segs: int = 36):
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

    # L1 Grand Lobby ceiling ring (centered in sunlit front atrium!)
    add_ceiling_led_ring(0.0, -2.05, SOFFITS_Z[0], radius=2.15, band_w=0.12, segs=40)
    # L2 Show Apartment ceiling ring (centered over living/dining zone, clear of stairwell!)
    add_ceiling_led_ring(0.0, -2.15, SOFFITS_Z[1], radius=1.95, band_w=0.11, segs=36)
    # L3..L7 Warm glowing front & rear rings visible through EVERY glazing bay at dusk!
    for lvl in range(2, 7):
        add_ceiling_led_ring(0.0, -2.10, SOFFITS_Z[lvl], radius=1.80, band_w=0.11, segs=32)
        add_ceiling_led_ring(0.0, +2.65, SOFFITS_Z[lvl], radius=1.35, band_w=0.10, segs=24)
    # L8 Grand Sky Lantern Penthouse: dramatic outer circular halo + twin inner chandelier rings (clean.png!)
    add_ceiling_led_ring(0.0,  0.00, SOFFITS_Z[7], radius=4.15, band_w=0.14, segs=48)
    add_ceiling_led_ring(-1.65, -0.55, SOFFITS_Z[7] - 0.04, radius=1.35, band_w=0.12, segs=32)
    add_ceiling_led_ring(+1.65, -0.55, SOFFITS_Z[7] - 0.04, radius=1.35, band_w=0.12, segs=32)

    # 8. Sculptural Curved 20-Riser Oak/Steel/Glass Staircase (L1 -> L2, 0.170 m rise, 1.02 m guard!)
    def tread_at(idx: float):
        t = idx / STAIR_RISERS
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_1_OAK + (FLOOR_2_Z - FLOOR_1_OAK) * t
        return a, z

    r_stringer = 0.5 * (STAIR_R_IN + STAIR_R_OUT)
    hand_sec = [(0.028 * math.cos(i * math.tau / 8), 0.024 * math.sin(i * math.tau / 8)) for i in range(8)]
    shoe_sec = [(-0.018, -0.024), (0.018, -0.024), (0.018, 0.024), (-0.018, 0.024)]
    stringer_sec = [(-0.055, -0.055), (0.055, -0.055), (0.055, 0.055), (-0.055, 0.055)]

    for j in range(STAIR_RISERS):
        a0, _ = tread_at(j)
        a1, zt = tread_at(j + 1)
        fp = [CORE_C + polar(t) * STAIR_R_OUT for t in np.linspace(a1 - 0.5, a0 + 0.5, 4)]
        fp.extend((CORE_C + polar(a0 + 0.5) * STAIR_R_IN, CORE_C + polar(a1 - 0.5) * STAIR_R_IN))
        sj.top_slab(bm_st_oak, fp, zt, zt - 0.048, 0.007)
        ctr = CORE_C + polar(0.5 * (a0 + a1)) * r_stringer
        sj.prism(bm_st_steel, [ctr + polar(t) * 0.042 + Z_AXIS * (zt - 0.140) for t in range(0, 360, 45)],
                 Z_AXIS * 0.095)

    def helix(bm_t, r_h: float, z_off: float, sec):
        sj.sweep(bm_t, [[CORE_C + polar(a) * (r_h + dx) + Z_AXIS * (h + z_off + dz) for dx, dz in sec]
                        for a, h in (tread_at(k * 0.5) for k in range(2 * STAIR_RISERS + 1))])

    helix(bm_st_steel, r_stringer, -0.070, stringer_sec)
    helix(bm_st_oak, STAIR_R_OUT, STAIR_HANDRAIL_H, hand_sec)
    helix(bm_st_oak, STAIR_R_IN + 0.02, STAIR_HANDRAIL_H, hand_sec)
    helix(bm_st_steel, STAIR_R_OUT, 0.040, shoe_sec)
    g_cols = [[CORE_C + polar(a) * (STAIR_R_OUT + 0.004) + Z_AXIS * (h + dz) for dz in (0.01, STAIR_HANDRAIL_H - 0.01)]
              for a, h in (tread_at(k * 0.5) for k in range(2 * STAIR_RISERS + 1))]
    sj.sweep(bm_st_glass, g_cols, closed=False)

    # L2 Open Stairwell Curved Glass Guardrail + Brushed Steel Fascia
    guard_angs = np.linspace(STAIR_END_DEG + 4.0, STAIR_START_DEG, 36)
    rim = [CORE_C + polar(a) * (STAIR_R_WELL + 0.01) + Z_AXIS * FLOOR_2_Z for a in guard_angs]
    sj.sweep(bm_st_glass, [[p, p + Z_AXIS * (STAIR_HANDRAIL_H - 0.01)] for p in rim], closed=False)
    for bm_t, h_off, shape in ((bm_st_oak, STAIR_HANDRAIL_H, hand_sec), (bm_st_steel, 0.022, shoe_sec)):
        sj.sweep(bm_t, [[p + polar(a) * dx + Z_AXIS * (h_off + dz) for dx, dz in shape]
                        for p, a in zip(rim, guard_angs)])
    # Steel rim fascia closing the L2 stairwell edge cleanly
    sj.sweep(bm_st_steel, [[CORE_C + polar(a) * r + Z_AXIS * h for r, h in (
        (STAIR_R_WELL - 0.03, FLOOR_2_Z - 0.005), (STAIR_R_WELL + 0.04, FLOOR_2_Z - 0.005),
        (STAIR_R_WELL + 0.04, SOFFITS_Z[0]), (STAIR_R_WELL - 0.03, SOFFITS_Z[0])
    )] for a in guard_angs], loop=False, closed=True, cap=True)
    # Close the SW radial return end at STAIR_START_DEG (205 deg) with a glass guard panel so nobody falls into well!
    d_sw = polar(STAIR_START_DEG)
    p_sw0 = CORE_C + d_sw * CORE_R + Z_AXIS * FLOOR_2_Z
    p_sw1 = CORE_C + d_sw * (STAIR_R_WELL + 0.01) + Z_AXIS * FLOOR_2_Z
    sj.sweep(bm_st_glass, [[p_sw0, p_sw0 + Z_AXIS * (STAIR_HANDRAIL_H - 0.01)],
                           [p_sw1, p_sw1 + Z_AXIS * (STAIR_HANDRAIL_H - 0.01)]], closed=False)
    hst.add_beam(bm_st_oak, p_sw0 + Z_AXIS * STAIR_HANDRAIL_H, p_sw1 + Z_AXIS * STAIR_HANDRAIL_H, 0.028, 0.024)

    bm_st_glass.normal_update()
    for f in bm_st_glass.faces:
        c = f.calc_center_median()
        out_r = Vector((c.x - CORE_C.x, c.y - CORE_C.y, 0.0))
        if out_r.length > 1e-4 and f.normal.dot(out_r) < 0:
            f.normal_flip()

    # 9. Soft Wave-Fold Linen Sheer Curtains Framing L1 & L2 Jambs (tucked well clear of doors!)
    for lvl, ang_c in ((0, -110.5), (0, -69.5), (1, -110.5), (1, -69.5)):
        z_fl, z_top = FLOORS_Z[lvl], SOFFITS_Z[lvl]
        base_p = ept(ang_c, R_GLASS - 0.24)
        out_n = enrm(ang_c)
        tang = Z_AXIS.cross(out_n).normalized()
        nu, nz = 12, 8
        cgrid = []
        for iz in range(nz):
            fz = iz / (nz - 1)
            zv = (z_fl + 0.02) + fz * (z_top - 0.06 - (z_fl + 0.02))
            row = []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = (fu - 0.5) * 0.44
                ln = 0.045 * math.sin(fu * math.tau * 3.0) * (0.65 + 0.35 * (1.0 - fz))
                row.append(bm_curt.verts.new(Vector((base_p.x, base_p.y, zv)) + tang * lx + out_n * ln))
            cgrid.append(row)
        for iz in range(nz - 1):
            for iu in range(nu - 1):
                bm_curt.faces.new((cgrid[iz][iu], cgrid[iz][iu + 1], cgrid[iz + 1][iu + 1], cgrid[iz + 1][iu]))

    for bm in (bm_wood_walls, bm_st_oak, bm_st_steel, bm_counter, bm_curt, bm_ceil_led):
        enforce_outward_closed_components(bm)
    # Keep open horizontal ceiling LED ring faces strictly facing downward (-Z)!
    for f in bm_ceil_led.faces:
        if any(len(e.link_faces) == 1 for e in f.edges) and abs(f.normal.z) > 0.9 and f.normal.z > 0:
            f.normal_flip()

    return [
        hst.link_mesh('interior_lobby_floor', bm_f1, mats['oak'], smooth=False, uv_scale=0.45),
        hst.link_mesh('interior_l2_floor', bm_f2, mats['oak'], smooth=False, uv_scale=0.45),
        hst.link_mesh('interior_upper_floors', bm_upper_fl, mats['oak'], smooth=False, uv_scale=0.45),
        hst.link_mesh('interior_wood_walls', bm_wood_walls, mats['oak'], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh('ceiling_oak_soffits', bm_ceil_oak, mats['oak'], smooth=False, uv_scale=0.45),
        hst.link_mesh('ceiling_led_halos', bm_ceil_led, mats['led'], smooth=False, uv_scale=1.0),
        hst.link_mesh('staircase_oak', bm_st_oak, mats['oak'], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh('staircase_steel', bm_st_steel, mats['steel'], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh('staircase_glass', bm_st_glass, mats['glass'], smooth=True, sharp_deg=60.0, uv_scale=0.50),
        hst.link_mesh('interior_stone_counter', bm_counter, mats['counter'], smooth=False, uv_scale=0.50),
        hst.link_mesh('interior_linen_curtains', bm_curt, mats['linen'], smooth=True, sharp_deg=65.0, uv_scale=1.20),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Walkable Collision (`collision.json`), `walk_spec.json` & Cycles UV1 Lightmap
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

    # Walkable floor surfaces: front steps, L1 lobby, L2 apartment, L2 balcony deck (z <= 4.5 m!)
    for name, zlim in (
        ('entry_steps_plinth', 2.0),
        ('interior_lobby_floor', 2.0),
        ('interior_l2_floor', 5.0),
        ('balcony_decks_planters', 4.05),   # Includes ONLY L2 balcony deck (Z=3.732 m), excludes planters & L3+
    ):
        o = bpy.data.objects.get(name)
        if o:
            # For balcony_decks_planters, filter out planter tops (z > 3.90 m) so only flat L2 deck walks!
            if name == 'balcony_decks_planters':
                mesh = o.data
                mesh.calc_loop_triangles()
                M = o.matrix_world
                for tri in mesh.loop_triangles:
                    pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
                    zs = [p.z for p in pts]
                    if max(zs) > 3.85 or min(zs) < 3.60:
                        continue
                    n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                    if n.length * 0.5 < 1e-4:
                        continue
                    if n.normalized().z >= 0.85:
                        walk_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])
            else:
                add_mesh_tris(o, walk_tris, nz_min=0.75, z_max_filter=zlim)

    # Smooth continuous curved walk ramp for the 20-riser L1 -> L2 staircase + top landing fan!
    def add_strip(rows):
        for (a, b), (c, d) in zip(rows, rows[1:]):
            for tri in ((a, b, d), (a, d, c)):
                if (b - a).cross(c - a).z < 0:
                    tri = tri[::-1]
                walk_tris.append([[round(v, 3) for v in p] for p in tri])

    rows = []
    for k in range(2 * STAIR_RISERS + 1):
        t = (k * 0.5) / STAIR_RISERS
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_1_OAK + (FLOOR_2_Z - FLOOR_1_OAK) * t
        rows.append([CORE_C + polar(a) * r + Z_AXIS * z for r in (STAIR_R_IN + 0.02, STAIR_R_OUT + 0.02)])
    add_strip(rows)
    # Seamless landing bridge fan at top of stair (10 deg -> -25 deg) onto L2 floor
    fan_rows = [[CORE_C + polar(a) * r + Z_AXIS * FLOOR_2_Z for r in (CORE_R + 0.04, STAIR_R_WELL + 0.06)]
                for a in np.linspace(-25.0, STAIR_END_DEG + 2.0, 10)]
    add_strip(fan_rows)

    # Wall collision triangles (strictly walkable storeys Z <= 6.6 m, keeping collision lean & fast!)
    # Includes fixed glazing, L2 glass balustrades, stair glass guards, wood walls, stone piers, cedar piers!
    # Excludes movable interactive door leaves (enforced dynamically by CITYDOR1 doors.bin!).
    for name in ('architectural_glass', 'balcony_glass_rails', 'staircase_glass',
                 'interior_wood_walls', 'entry_stone_piers', 'cedar_facade_piers'):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max_filter=6.60)

    col_path = out_dir / 'collision.json'
    col_path.write_text(json.dumps({'walk_triangles': walk_tris, 'wall_triangles': wall_tris}), encoding='utf8')
    print(f'COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris', flush=True)

    # Build bidirectional `walk_spec.json` traversing ALL 4 interactive doors, L1 lobby, L1->L2 stair,
    # L2 show apartment, AND wrap-around L2 balcony loop!
    r_walk_st = 0.5 * (STAIR_R_IN + STAIR_R_OUT)
    pts_full = [
        [0.0, -7.25, Z_STEP_0],
        [0.0, -6.70, Z_STEP_1],
        [0.0, -6.15, Z_STEP_2],
        [0.0, -5.60, FLOOR_1_Z],
        [0.0, -4.60, FLOOR_1_OAK],         # straight through opened `main_entry` door!
        [0.0, -2.50, FLOOR_1_OAK],         # center of L1 collective lobby atrium
        [-1.35, -0.75, FLOOR_1_OAK],       # walk around toward SW stair foot
        [-1.95,  0.30, FLOOR_1_OAK],
    ]
    # Climb 20-riser curved staircase L1 -> L2
    for k in range(41):
        t = k / 40.0
        a = STAIR_START_DEG + (STAIR_END_DEG - STAIR_START_DEG) * t
        z = FLOOR_1_OAK + (FLOOR_2_Z - FLOOR_1_OAK) * t
        p = CORE_C + polar(a) * r_walk_st
        pts_full.append([round(p.x, 3), round(p.y, 3), round(z, 3)])
    # L2 vestibule landing -> straight through opened `l2_apt_door` (centered at X=2.63, Y=0.45)!
    pts_full.extend([
        [2.63,  1.50, FLOOR_2_Z],
        [2.63,  0.95, FLOOR_2_Z],
        [2.63, -0.35, FLOOR_2_Z],          # inside L2 show apartment!
        [2.75, -2.10, FLOOR_2_Z],          # spacious east-south panoramic corridor (clear of dining!)
        [1.35, -3.60, FLOOR_2_Z],
        [0.00, -4.05, FLOOR_2_Z],          # approach south balcony sliding door
        [0.00, -4.65, FLOOR_2_Z],
        [0.00, -5.85, FLOOR_2_BAL],        # step out through opened `l2_balcony_south_slide` onto L2 balcony!
    ])
    # Walk scenic wrap-around L2 balcony arc from south (-90 deg) to front-east (-30 deg)!
    for a_b in np.linspace(-90.0, -30.0, 11):
        pb = ept(float(a_b), 6.02, FLOOR_2_BAL)
        pts_full.append([round(pb.x, 3), round(pb.y, 3), round(FLOOR_2_BAL, 3)])
    # Re-enter apartment through opened `l2_balcony_east_slide` (-30 deg)!
    p_e_in = ept(-30.0, 4.30, FLOOR_2_Z)
    pts_full.append([round(p_e_in.x, 3), round(p_e_in.y, 3), round(FLOOR_2_Z, 3)])
    pts_full.append([2.75, -2.10, FLOOR_2_Z])

    # Door check vectors (all within 2.5 m interact_radius looking directly across door barrier!)
    p_s_in = ept(-90.0, 4.45, FLOOR_2_Z)
    p_s_out = ept(-90.0, 6.00, FLOOR_2_BAL)
    p_e_in_d = ept(-30.0, 4.45, FLOOR_2_Z)
    p_e_out_d = ept(-30.0, 6.00, FLOOR_2_BAL)

    walk_spec = {
        'id': 'ribbon_lantern',
        'routes': [
            {'name': 'lobby_stair_l2_apt_and_balcony', 'points': pts_full},
        ],
        'door_checks': [
            {'name': 'main_entry',
             'from': [0.0, -6.10, FLOOR_1_Z], 'to': [0.0, -4.35, FLOOR_1_OAK]},
            {'name': 'l2_apt_door',
             'from': [2.63, 1.35, FLOOR_2_Z], 'to': [2.63, -0.45, FLOOR_2_Z]},
            {'name': 'l2_balcony_south_slide',
             'from': [round(p_s_in.x, 3), round(p_s_in.y, 3), FLOOR_2_Z],
             'to': [round(p_s_out.x, 3), round(p_s_out.y, 3), FLOOR_2_BAL]},
            {'name': 'l2_balcony_east_slide',
             'from': [round(p_e_in_d.x, 3), round(p_e_in_d.y, 3), FLOOR_2_Z],
             'to': [round(p_e_out_d.x, 3), round(p_e_out_d.y, 3), FLOOR_2_BAL]},
        ],
        'barriers': [
            {'name': 'l1_closed_front_glass_left',
             'from': [-1.75, -6.10, FLOOR_1_Z], 'to': [-1.75, -4.10, FLOOR_1_OAK]},
            {'name': 'l1_closed_stone_pier_right',
             'from': [3.35, -5.80, FLOOR_1_Z], 'to': [2.20, -3.90, FLOOR_1_OAK]},
            {'name': 'l2_vestibule_partition',
             'from': [4.10, 1.35, FLOOR_2_Z], 'to': [4.10, -0.45, FLOOR_2_Z]},
            {'name': 'l2_balcony_south_rail',
             'from': [0.0, -5.95, FLOOR_2_BAL], 'to': [0.0, -7.35, FLOOR_2_BAL]},
            {'name': 'l2_stairwell_guard',
             'from': [-3.05, 1.55, FLOOR_2_Z], 'to': [-1.85, 1.55, FLOOR_2_Z]},
        ],
    }
    (out_dir / 'walk_spec.json').write_text(json.dumps(walk_spec, indent=2) + '\n', encoding='utf8')
    return col_path


def bake_lightmap(all_objs, out_dir: Path, size: int = 1024, samples: int = 144):
    """Pack overlap-free 1024x1024 UV1 + bake Cycles OPTIX GI (AO + SkyGI + 8-storey LampGI)."""
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get('UVMap'):
            hst.box_project_uv(o, scale=0.5, layer_name='UVMap')
        lm_uv = o.data.uv_layers.get('UVLightmap') or o.data.uv_layers.new(name='UVLightmap')
        lm_uv.active = True
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get('city_material', '')) if mat0 else ''
        if cm not in ('arch_glass', 'arch_water'):
            bake_objs.append(o)

    bpy.ops.object.select_all(action='DESELECT')
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers['UVLightmap']
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.uv.smart_project(angle_limit=math.radians(40.0), margin_method='FRACTION',
                             island_margin=0.0006, area_weight=0.5, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode='OBJECT')

    from furnished_contacts import receivers, mesh_arrays

    def split_conflicting_polys(obj, grid_size):
        mesh = obj.data
        layer = mesh.uv_layers.get('UVLightmap')
        p, faces = mesh_arrays(obj)
        uv = np.empty((len(mesh.loops), 2), 'f4')
        layer.data.foreach_get('uv', uv.ravel())
        uv[:, 1] = 1.0 - uv[:, 1]
        uv = uv * grid_size - 0.5
        loops = np.empty_like(faces)
        mesh.loop_triangles.foreach_get('loops', loops.ravel())
        poly_idx = np.empty(len(mesh.loop_triangles), 'i4')
        mesh.loop_triangles.foreach_get('polygon_index', poly_idx)
        tri_uv = uv[loops]
        first = np.maximum(0, np.ceil(tri_uv.min(axis=1)).astype(int))
        last = np.minimum(grid_size - 1, np.floor(tri_uv.max(axis=1)).astype(int))
        xyz = np.zeros((grid_size, grid_size, 3), 'f4')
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

    for shape, margin in [('CONCAVE', 0.0022), ('CONCAVE', 0.0028),
                          ('CONVEX', 0.0026), ('AABB', 0.0030), ('AABB', 0.0038)]:
        bpy.ops.object.select_all(action='DESELECT')
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers['UVLightmap']
        bpy.context.view_layer.objects.active = bake_objs[0]
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.select_all(action='SELECT')
        bpy.ops.uv.average_islands_scale()
        bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION',
                                margin=margin, shape_method=shape)
        bpy.ops.object.mode_set(mode='OBJECT')
        conflicts = receivers(bake_objs, size)[3]
        print('UV1 packing', shape, margin, 'overlapping texels', conflicts, flush=True)
        if not conflicts:
            break
        fixed_any = sum(split_conflicting_polys(o, size) for o in bake_objs)
        if fixed_any:
            print(f'  Detached {fixed_any} self-overlapping UV1 polygons -> repacking...', flush=True)
            bpy.ops.object.select_all(action='DESELECT')
            for o in bake_objs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = bake_objs[0]
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.select_all(action='SELECT')
            bpy.ops.uv.average_islands_scale()
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION',
                                    margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode='OBJECT')
            conflicts = receivers(bake_objs, size)[3]
            print('UV1 repacked', shape, margin, 'overlapping texels', conflicts, flush=True)
            if not conflicts:
                break
    else:
        raise ValueError('UV1 charts still overlap on the 1024x1024 lighting grid')
    bpy.context.scene['lighting_pack'] = f'{shape} {margin}'

    with _shared_gpu_lock(GPU_LOCK_PATH, owner='c2a-ribbon-lantern'):
        scene = bpy.context.scene
        scene.render.engine = 'CYCLES'
        prefs = bpy.context.preferences.addons['cycles'].preferences
        try:
            prefs.compute_device_type = 'OPTIX'
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == 'OPTIX')
            scene.cycles.device = 'GPU'
        except Exception:
            scene.cycles.device = 'CPU'
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=80.0)
        g_mat = bpy.data.materials.new('_BakeGround')
        g_mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.16, 0.20, 0.10, 1.0)
        g_mat.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.95
        ground = hst.link_mesh('_BakeGround', bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ('architectural_glass', 'balcony_glass_rails', 'staircase_glass'):
            go = bpy.data.objects.get(gname)
            if go:
                go.hide_render = True
                hidden.append(go)

        def setup_bake_image(img_name):
            img = bpy.data.images.new(img_name, width=size, height=size, alpha=True, float_buffer=True)
            img.colorspace_settings.name = 'Non-Color'
            seen = set()
            for o in bake_objs:
                for slot in o.material_slots:
                    m = slot.material
                    if not m or m in seen:
                        continue
                    seen.add(m)
                    nt = m.node_tree
                    old = nt.nodes.get('_BakeTarget')
                    if old:
                        nt.nodes.remove(old)
                    node = nt.nodes.new('ShaderNodeTexImage')
                    node.name = '_BakeTarget'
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

        bpy.ops.object.select_all(action='DESELECT')
        for o in bake_objs:
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers['UVLightmap']
        bpy.context.view_layer.objects.active = bake_objs[0]

        world = bpy.data.worlds.new('_BakeWorld')
        scene.world = world
        nt_w = world.node_tree
        nt_w.nodes.clear()
        bg_w = nt_w.nodes.new('ShaderNodeBackground')
        out_w = nt_w.nodes.new('ShaderNodeOutputWorld')
        nt_w.links.new(bg_w.outputs['Background'], out_w.inputs['Surface'])
        bg_w.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
        bg_w.inputs['Strength'].default_value = 1.0

        print('BAKE 1/3: Cycles AO...', flush=True)
        img_ao = setup_bake_image('_BakeAO')
        bpy.ops.object.bake(type='AO')
        ao_raw, bake_mask = read_bake(img_ao)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask,
                                    sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

        print('BAKE 2/3: Cycles Sky Daylight GI...', flush=True)
        saved_emit = []
        for m in bpy.data.materials:
            if m.node_tree:
                bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                if bsdf and bsdf.inputs['Emission Strength'].default_value > 0:
                    saved_emit.append((bsdf, bsdf.inputs['Emission Strength'].default_value))
                    bsdf.inputs['Emission Strength'].default_value = 0.0
        img_sky = setup_bake_image('_BakeSky')
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type='DIFFUSE')
        sky_raw, sky_mask = read_bake(img_sky)
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask,
                                     sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

        print('BAKE 3/3: Cycles 8-Storey Warm Lantern Interior + Balcony Rim GI...', flush=True)
        bg_w.inputs['Strength'].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs['Emission Strength'].default_value = val * 1.55

        bake_lights = []
        # Warm golden lantern interior lighting across ALL 8 storeys so dusk glows floor-to-crown!
        for lvl in range(8):
            z_l = SOFFITS_Z[lvl] - 0.45
            e_lvl = 680.0 if lvl in (0, 1, 7) else 540.0
            spots = [(0.0, -2.20), (-2.65, 0.40), (2.65, 0.40), (0.0, 3.20)] if lvl < 7 else [
                (-1.75, -0.80), (1.75, -0.80), (0.0, 1.80)
            ]
            for si, (lx, ly) in enumerate(spots):
                ld = bpy.data.lights.new(f'_BL_L{lvl+1}_{si}', 'POINT')
                ld.energy = e_lvl
                ld.color = (1.0, 0.74, 0.42)
                ld.shadow_soft_size = 0.85
                lo = bpy.data.objects.new(f'_BL_L{lvl+1}_{si}', ld)
                lo.location = (lx, ly, z_l)
                bpy.context.collection.objects.link(lo)
                bake_lights.append(lo)

        img_lamp = setup_bake_image('_BakeLamp')
        scene.render.bake.use_pass_direct = True
        scene.render.bake.use_pass_indirect = True
        scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type='DIFFUSE')
        lamp_raw, lamp_mask = read_bake(img_lamp)
        lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask,
                                      sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.06)

        for bsdf, val in saved_emit:
            bsdf.inputs['Emission Strength'].default_value = val
        for m in bpy.data.materials:
            if m.node_tree:
                old = m.node_tree.nodes.get('_BakeTarget')
                if old:
                    m.node_tree.nodes.remove(old)
        for o in [ground, *bake_lights]:
            bpy.data.objects.remove(o, do_unlink=True)
        for go in hidden:
            go.hide_render = False
        for o in all_objs:
            o.data.uv_layers.active = o.data.uv_layers['UVMap']
            o.data.uv_layers['UVMap'].active_render = True

    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 0] = np.rint(ao_map * 255.0).astype(np.uint8)
    rgba[:, :, 1] = np.rint(sky_map * 255.0).astype(np.uint8)
    rgba[:, :, 2] = np.rint(lamp_map * 255.0).astype(np.uint8)
    rgba[:, :, 3] = 255
    lm_path = out_dir / 'lightmap.png'
    hst.write_png(lm_path, rgba)
    r2 = rgba.reshape(size // 2, 2, size // 2, 2, 4).mean(axis=(1, 3)).astype(np.uint8)
    prev_rgb = np.hstack([np.repeat(r2[:, :, k:k + 1], 3, axis=2) for k in range(3)])
    prev = np.concatenate([prev_rgb, np.full((*prev_rgb.shape[:2], 1), 255, dtype=np.uint8)], axis=2)
    hst.write_png(out_dir / 'lightmap_preview.png', prev)
    print(f'BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})', flush=True)
    return lm_path


def measure_human_scale():
    """Record live BVH ceiling clearances and 1:1 datums across all 8 storeys."""
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = []
    for name in ('Ribbon_Lantern_Shell', 'ceiling_oak_soffits', 'interior_l2_floor', 'interior_upper_floors'):
        o = bpy.data.objects.get(name)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def measure_clear(xy_list, z_floor):
        vals = []
        for x, y in xy_list:
            ray = Vector((x, y, z_floor + 0.30))
            hits = [t.ray_cast(ray, Z_AXIS, 5.0)[0] for t in ceil_trees]
            zs = [h.z for h in hits if h is not None and h.z > z_floor + 0.60]
            if zs:
                vals.append(min(zs) - z_floor)
        return round(min(vals), 4) if vals else 0.0

    probes = [(0.0, -2.2), (-2.4, -1.2), (2.4, -1.2)]
    ceilings = {f'l{i+1}': measure_clear(probes, FLOORS_Z[i]) for i in range(8)}
    skirt = bpy.data.objects.get('foundation_plinth')
    skirt_z_min = round(min(v.co.z for v in skirt.data.vertices), 4) if skirt else None
    report = {
        'ceilings_clear_m': ceilings,
        'storey_floors_z': {f'l{i+1}': FLOORS_Z[i] for i in range(8)},
        'balcony_l2_z': FLOOR_2_BAL,
        'stair_risers_m': {
            'flight_l1_l2': round((FLOOR_2_Z - FLOOR_1_OAK) / STAIR_RISERS, 4),
            'treads': STAIR_RISERS,
        },
        'threshold_risers_m': {
            'ground_to_step0': round(Z_STEP_0, 4),
            'step0_to_step1': round(Z_STEP_1 - Z_STEP_0, 4),
            'step1_to_step2': round(Z_STEP_2 - Z_STEP_1, 4),
            'step2_to_apron': round(FLOOR_1_Z - Z_STEP_2, 4),
            'apron_to_lobby': round(FLOOR_1_OAK - FLOOR_1_Z, 4),
        },
        'stair_guard_height_m': STAIR_HANDRAIL_H,
        'balcony_guard_height_m': BAL_RAIL_H,
        'door_handle_center_above_floor_m': DOOR_HANDLE_CENTER_Z,
        'skirt_bottom_z_m': skirt_z_min,
    }
    print('HUMAN-SCALE AUDIT:', json.dumps(report), flush=True)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--tripo', type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument('--scans', type=Path, default=SCANS_DEFAULT)
    p.add_argument('--bake', action='store_true')
    p.add_argument('--bake-samples', type=int, default=144)
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])

    tripo_sha = hst.sha256_file(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f'Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}')

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_materials(a.scans)

    shell, ribbon_led_obj, finish_report = build_ceramic_shell(mats)
    pv_objs, laminate = build_pv_crown(shell, mats)
    ext_objs, door_records = build_exterior_millwork_and_doors(mats, a.out)
    plinth_objs = build_plinth_and_foundation(mats)
    int_objs = build_interiors_stair_and_apt_door(mats, a.out, door_records)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)

    # CRITICAL: Keep Ribbon_Lantern_Shell first, and solar_pv_arrays immediately followed by solar_pv_frames!
    all_objs = [shell, *pv_objs, ribbon_led_obj, *ext_objs, *plinth_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o['asset_id'] = 'ribbon_lantern'
        print(f'  PART {o.name:28s}: {t:6d} tris', flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f'RIBBON-LANTERN ARCH: {len(all_objs)} parts, {total_tris} tris, '
          f'bounds={np.round(lo,3).tolist()}..{np.round(hi,3).tolist()} '
          f'size={np.round(hi - lo, 3).tolist()}', flush=True)
    if total_tris > 59000:
        raise ValueError(f'Architecture exceeds the <= 59,000 LOD0 triangle budget ({total_tris})')

    human_scale = measure_human_scale()
    col_path = export_walkable_collision_and_spec(a.out)
    lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples) if a.bake else None

    bpy.ops.wm.save_as_mainfile(filepath=str(a.out / 'master.blend'))
    bpy.ops.object.select_all(action='DESELECT')
    for o in all_objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(a.out / 'master.glb'), export_format='GLB', use_selection=True,
        export_extras=True, export_tangents=False, export_yup=True, export_cameras=False,
        export_lights=False, export_image_format='NONE')

    mat_profiles = {}
    for m in bpy.data.materials:
        if 'city_material' in m:
            mat_profiles[m.name] = {
                'city_material': str(m['city_material']),
                'scan': str(m.get('city_scan', '')),
                'tint': list(m.get('city_tint', [1.0, 1.0, 1.0])),
                'rough': float(m.get('city_rough', 0.5)),
                'metal': float(m.get('city_metal', 0.0)),
                'normal_scale': float(m.get('city_normal_scale', 0.3)),
                'tex_mix': float(m.get('city_tex_mix', 1.0)),
                'emission': list(m.get('city_emission', [0.0, 0.0, 0.0])),
                'emission_strength': float(m.get('city_emission_strength', 0.0)),
            }

    source = {
        'id': 'ribbon_lantern',
        'kind': 'ribbon_habitat',
        'floors': 8,
        'backend': 'Class-A sculpted 8-storey lantern-ribbon ceramic exoskeleton + CAD millwork + roof_laminate PV crown + CC0 instanced prop bank',
        'neural_mesh': False,
        'tripo_source': str(a.tripo),
        'tripo_source_sha256': tripo_sha,
        'triangles': total_tris,
        'bounds_z_up': [lo.tolist(), hi.tolist()],
        'fittings': {
            'primary_entries': [PRIMARY_ENTRY],
            'approach_clear': True,
            'parts': {'door': len(door_records), 'threshold': 1, 'handle': len(door_records)},
            'assemblies': {'primary_entry': ['door', 'threshold', 'handle']},
        },
        'lightmap': str(lm_path) if lm_path else None,
        'lightmap_sha256': hst.sha256_file(lm_path) if lm_path else None,
        'collision': str(col_path),
        'collision_sha256': hst.sha256_file(col_path),
        'doors': str(doors_path),
        'doors_sha256': doors_sha,
        'props': None,
        'props_sha256': None,
        'scans_dir': str(a.scans),
        'material_profiles': mat_profiles,
        'master_sha256': hst.sha256_file(a.out / 'master.glb'),
        'roof_laminate': laminate,
        'shell_finish': finish_report,
        'human_scale': human_scale,
        'bake_samples': a.bake_samples if a.bake else None,
        'lightmap_packing': bpy.context.scene.get('lighting_pack'),
        'tools': {
            Path(__file__).name: hst.sha256_file(Path(__file__)),
            'interactive_doors.py': hst.sha256_file(Path(interactive_doors.__file__)),
            'hero_shell_tripo.py': hst.sha256_file(Path(hst.__file__)),
            'shell_finish.py': hst.sha256_file(Path(shell_finish.__file__)),
            'shell_joinery.py': hst.sha256_file(Path(sj.__file__)),
            'surface_contacts.py': hst.sha256_file(Path(surface_contacts.__file__)),
            'roof_laminate.py': hst.sha256_file(Path(roof_laminate.__file__)),
            'furnished_contacts.py': hst.sha256_file(HERE / 'furnished_contacts.py'),
            'lightmap_seams.py': hst.sha256_file(HERE / 'lightmap_seams.py'),
        },
        'art_accepted': False,
        'performance_accepted': False,
    }
    (a.out / 'source.json').write_text(json.dumps(source, indent=2) + '\n', encoding='utf8')
    print('WROTE', a.out / 'master.glb', flush=True)


if __name__ == '__main__':
    main()
