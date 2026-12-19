"""AAA Direction B ("steel and armour") Lunar Spaceport Terminal generator for `lunar_terminal`
("Terminal lunaire", 1 hero flagship instance at the heart of the Moon 1 pressurized colony).

Architecture Layer (Layer 1 of 3 — Lunar Colony AAA v2):
  - Exact shipped Moon 1 street bounds:
      X [-17.895, +17.894] (35.789 m), Y [-11.462, +11.456] (22.918 m), Z [0.000, +10.800],
      1 storey, `z_floor = 0.640 m`, grounded strictly at `lo[2] = 0.000`.
  - THREE active pressurized `lunar_tube` cylindrical steel docking collars (`Z_center = 2.500 m`,
    `Z_floor = 0.760 m`, 100% enclosed dark-steel cylinder, `R_flange = 2.30 m / R_sleeve = 2.20 m /
    R_pocket = 2.02 m / R_bore = 1.72 m`, clear passage `2.26 x 2.32 m`, smooth 7-8% steel ramp
    down to concourse `Z = 0.640 m`):
      * West (`-X`, mating face `X = -16.255 m`) & East (`+X`, mating face `X = +16.254 m`) at
        `Y = -4.580 m` (`COLLAR['lunar_terminal'] = (-4.58, 1.64)`, E-W pressurized street spine).
      * South (`-Y`, mating face `Y = -9.820 m`) at `X = +0.200 m` (covered boarding pier connecting
        directly via 5x `lunar_tube` at `yaw = 90 deg` to pressurized Domed Landing Pad 0!).
      * Paired sealed north expansion docking collars at `Y = +4.580 m` (`-X` and `+X`).
  - Showcase North (`+Y`, centered at `X = +0.200 m`, `z_floor = 0.640 m`) 2-Door Pressurized EVA
    Surface Airlock (SAS) opening onto the sunlit lunar regolith:
      * `pad_airlock_inner` (`Y = +6.900 m`, glazed sliding pressure bulkhead) ->
      * `2.50 m` deep grated dust-trap EVA SAS chamber (recessed EVA suit lockers with gold-visor
        helmets & PLSS packs, O2/N2 equalization manifold + purge wheel, glowing cyan/amber pressure
        cycle display, overhead air-shower decontamination ring) ->
      * `pad_airlock_outer` (`Y = +9.400 m`, hinged heavy bolted spoked vault hatch swinging inward!)
      * 4 crisp armored EVA surface steps (`4 x 0.160 m <= 0.165 m`) descending to `Z = 0.000 m`.
      * 5 interactive `CITYDOR1` doors total (`west_collar_door`, `east_collar_door`,
        `south_boarding_collar_door`, `pad_airlock_inner`, `pad_airlock_outer`).
  - Iconic Direction B silhouette + AAA micro-detail:
      * Watertight manifold 3-dome titanium-steel armored hull (`Lunar_Terminal_Armor_Shell`,
        0 non-manifold edges, 0 boundary edges), deep-set recessed pressurized viewports with strictly
        planar `arch_glass` (`max_warp_mm == 0.000 mm`), sintered lunar regolith roof radiation
        blankets with basalt rock bosses, bolted rib gussets, gold-MLI thermal blanket couplings,
        sweeping diagonal box-girder spine arch, and twin wing rooftop comms micro-antennas.
  - Walkable pressurized departure/arrival concourse (`Z = 0.640 m`):
      * Clear unobstructed E-W street promenade (`Y = -4.58 m`) and N-S North EVA SAS <-> South
        Boarding Pier concourse axis (`X = +0.20 m`).
      * Twin curved titanium-and-oak check-in & flight-control desks flanking the North EVA Portal,
        hero overhead Moon-1 FIDS departure board (`control_screen`, `role=20`), 4 illuminated
        `farm_soil` biosphere planter troughs, 2 aerospace EVA/baggage trolleys, deck expansion seams
        & 6 recessed ventilation grates, luggage/cargo staging bays, and warm ceiling LED halos.
  - Exports `collision.json`, `walk_spec.json` (OMITTING `"instances"`), `doors.json`, `doors/*.glb`,
    0-overlap UV1 Cycles OPTIX 128-spp lightmap (`lightmap.png`, serialized via `gpu_shared.lock`),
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
import shell_joinery as sj

# ---------------------------------------------------------------------------
# Provenance & Exact Lunar Spaceport Constants
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"G:/ExoluneAssets/spatioport-lunaire-2026-11-14/drafts/lunar_terminal/tripo-out/lunar-terminal-dcc0fb40/model.glb"
)
EXPECTED_TRIPO_SHA = "5a57e24290b43ac839e692949f3d14b08e3382e329c3dec4825a541e6aba96cf"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/gpu_shared.lock")
TMP_DEFAULT = Path(r"G:/ExoluneAssets/lune-aaa-2026-12-19/tmp")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact shipped bounds (lunar_spaceport.py + delivery-04 source.json)
TARGET_X_MIN = -17.895
TARGET_X_MAX = 17.894
TARGET_Y_MIN = -11.462
TARGET_Y_MAX = 11.456
PLATFORM_Z = 0.000
TARGET_Z_MAX = 10.800

# Floor & human-scale datums (Walker::Eye = 1.68 m)
CONCOURSE_Z = 0.640          # Exact z_floor = 0.64 m
COLLAR_FLOOR_Z = 0.760       # Exact lunar_tube floor Z = 0.76 m
DOOR_HEIGHT_M = 2.300        # Strict [2.15, 2.40] m and >= 2.20 m
DOOR_HANDLE_H = 1.050

# Pressurized tube docking collar contract (lunar_spaceport.py COLLAR['lunar_terminal'] = (-4.58, 1.64))
COLLAR_Y = -4.580
COLLAR_Y_NORTH = 4.580
COLLAR_DEPTH = 1.640
COLLAR_X_WEST = TARGET_X_MIN + COLLAR_DEPTH   # -16.255
COLLAR_X_EAST = TARGET_X_MAX - COLLAR_DEPTH   # +16.254
COLLAR_Z_CENTER = 2.500                       # Matches lunar_tube & lunar_habitat #193/#183
COLLAR_R_FLANGE = 2.300
COLLAR_R_SLEEVE = 2.120
COLLAR_R_POCKET = 2.020
COLLAR_R_BORE = 1.720
COLLAR_PASS_W = 2.260                         # >= 2.20 m clear open walkthrough
COLLAR_PASS_H = 2.320
COLLAR_DOOR_X = 15.350                        # 0.855 m clear inside tube tip (|X|=16.205)
COLLAR_RAMP_X0 = 13.450                       # Concourse 0.640 m -> ramp -> 0.760 m at 15.050 m
COLLAR_RAMP_X1 = 15.050

# South (`-Y`) pressurized boarding pier collar (connecting directly to Domed Pad 0 via `lunar_tube` yaw=90!)
ENTRY_X = 0.200
SOUTH_COLLAR_Y = -9.820                       # Exact mating face (`PRESS_M = 0.05` -> tube tip at Y = -9.770)
SOUTH_COLLAR_DOOR_Y = -7.350                  # Interactive sliding `south_boarding_collar_door` inside dome
SOUTH_RAMP_Y1 = -7.150                        # Flat collar deck Z = 0.760 m (`Y = -9.80 .. -7.15`)
SOUTH_RAMP_Y0 = -5.650                        # Gentle 8% steel ramp (`Y = -7.15 .. -5.65` -> Z = 0.640 m!)

# Showcase North (`+Y`) 2-door pressurized EVA surface airlock (SAS, centered at X = +0.200 m, Z = 0.640 m)
ENTRY_W = 2.160                               # >= 2.10 m clear
ENTRY_OUTER_Y = 9.400                         # Outer hinged bolted vault hatch facing North lunar surface (+Y)
ENTRY_INNER_Y = 6.900                         # Inner sliding pressurized glazed pocket door
AIRLOCK_CHAMBER_X0 = ENTRY_X - 1.400          # -1.200 (2.80 m wide EVA SAS chamber)
AIRLOCK_CHAMBER_X1 = ENTRY_X + 1.400          # +1.600
ENTRY_STEP_Y_TOP = 9.780                      # Top landing Z = 0.640 m
ENTRY_STEP_Y_OUT = 11.300                     # Foot of 4 x 0.160 m EVA steps (strictly < +11.456)

# Triple-dome analytical planform parameters
CENTRAL_RX = 10.600
CENTRAL_RY = 9.200
WING_CX = 9.800
WING_RX_WEST = abs(TARGET_X_MIN) - WING_CX    # 8.095 -> exact -17.895 at Y=0
WING_RX_EAST = TARGET_X_MAX - WING_CX         # 8.094 -> exact +17.894 at Y=0
WING_RY = 7.500                               # At Y=-4.58 -> |x_hull| = 16.09 m (clean collar dock!)
HULL_WALL_T = 0.600

# Interior concourse fixtures (shared with assemble_lunar_terminal.py)
CONSOLE_Y = 3.950
CONSOLE_TOP_Z = CONCOURSE_Z + 0.980           # 1.620 m counter top
CARGO_WEST_BOX = (-13.60, -9.20, 2.50, 5.10)
CARGO_EAST_BOX = (9.20, 13.60, 2.50, 5.10)


# ---------------------------------------------------------------------------
# Blocking GPU Lock (`G:\ExoluneAssets\gpu_shared.lock`) & SHA Helper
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
def gpu_lock(lock_path: Path = None, owner: str = "lunar-terminal", poll_s: float = 3.0):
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
        ca, sa = math.cos(a), math.sin(a)
        dir_r = v * ca + w * sa
        ring0.append(bm.verts.new(p0 + dir_r * r0))
        ring1.append(bm.verts.new(p1 + dir_r * r1))
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))
    if cap:
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)


def add_ring_tube(bm: bmesh.types.BMesh, center: Vector, axis: Vector, r_in: float, r_out: float, x_len: float, segs: int = 32):
    """Watertight hollow cylindrical ring centered at `center`, extending +-x_len/2 along `axis`."""
    ax = axis.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = ax.cross(up).normalized()
    v = ax.cross(u).normalized()
    half = 0.5 * x_len
    p_a = center - ax * half
    p_b = center + ax * half
    oa, ob, ia, ib = [], [], [], []
    for k in range(segs):
        ang = math.tau * k / segs
        d = u * math.cos(ang) + v * math.sin(ang)
        oa.append(bm.verts.new(p_a + d * r_out))
        ob.append(bm.verts.new(p_b + d * r_out))
        ia.append(bm.verts.new(p_a + d * r_in))
        ib.append(bm.verts.new(p_b + d * r_in))
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((oa[k], oa[kn], ob[kn], ob[k]))
        bm.faces.new((ia[k], ib[k], ib[kn], ia[kn]))
        bm.faces.new((oa[k], ia[k], ia[kn], oa[kn]))
        bm.faces.new((ob[k], ob[kn], ib[kn], ib[k]))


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


def add_swept_beam(bm: bmesh.types.BMesh, pts: list[Vector], widths: list[float], thicks: list[float], up_hints=None, bevel: float = 0.14):
    n = len(pts)
    secs = []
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
        bf = bevel
        prof = [
            (-hw,             -ht * (1 - bf)),
            (-hw * (1 - bf),   ht),
            ( hw * (1 - bf),   ht),
            ( hw,             -ht * (1 - bf)),
            ( hw * (1 - bf),  -ht),
            (-hw * (1 - bf),  -ht),
        ]
        p = pts[i]
        ring = []
        for su, sv in prof:
            v = p + side * su + up * sv
            if (i == 0 or i == n - 1) and p.z <= 0.12:
                v = Vector((v.x, v.y, PLATFORM_Z))
            ring.append(v)
        secs.append(ring)
    sj.sweep(bm, secs, loop=False, closed=True, cap=True)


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
# Analytical Triple-Dome Planform & Surface Functions
# ---------------------------------------------------------------------------
def _ray_ellipse_r(phi: float, cx: float, rx: float, ry: float) -> float:
    c, s = math.cos(phi), math.sin(phi)
    a = (c / rx) ** 2 + (s / ry) ** 2
    b = -2.0 * c * cx / (rx * rx)
    cc = (cx / rx) ** 2 - 1.0
    disc = b * b - 4.0 * a * cc
    if disc < 0.0:
        return 0.0
    r = (-b + math.sqrt(disc)) / (2.0 * a)
    return r if r > 0.0 else 0.0


def hull_plan_r(phi: float) -> float:
    """Exact triple-dome outer perimeter radius along polar angle `phi` around (0, 0).
    Hits exact X = -17.895 at phi=pi, X = +17.894 at phi=0, Y = +-9.20 at phi=+-pi/2,
    and naturally passes right behind COLLAR_X = +-16.255 at Y = -4.58 m!
    """
    rc = _ray_ellipse_r(phi, 0.0, CENTRAL_RX, CENTRAL_RY)
    rw = _ray_ellipse_r(phi, -WING_CX, WING_RX_WEST, WING_RY) if math.cos(phi) < 0.0 else 0.0
    re = _ray_ellipse_r(phi,  WING_CX, WING_RX_EAST, WING_RY) if math.cos(phi) > 0.0 else 0.0
    r_wing = max(rw, re)
    if r_wing <= 0.0:
        return rc
    # Tight smooth-max blend ONLY near the valley crease (preserves exact tips at phi=0, pi!)
    m = max(rc, r_wing)
    diff = abs(rc - r_wing)
    k = 0.55
    if diff < k:
        blend = 0.14 * (1.0 - diff / k) ** 2
        return m + blend
    return m


def hull_eave_z(x: float, y: float) -> float:
    """Sculpted armored eave cornice height separating lower titanium hull from regolith roof caps."""
    ax = abs(x)
    # Central dome eave arches high (~6.50 m) above the upper panoramic viewport;
    # wing dome eaves sweep gracefully down (~4.55 m) above the wing lounges & collars.
    t = max(0.0, min(1.0, (ax - 5.20) / 4.40))
    smooth_t = t * t * (3.0 - 2.0 * t)
    base = 6.55 * (1.0 - smooth_t) + 4.60 * smooth_t
    # Gentle drop near extreme wing tips (|x| > 14.5) matching side.png
    tip = max(0.0, (ax - 13.8) / 4.1)
    return base - 0.55 * (tip ** 1.6)


def dome_crown_z_outer(x: float, y: float) -> float:
    """Smooth 3-dome outer structural steel crown surface (under regolith cap)."""
    # Central dome crown (apex 10.22 m)
    uc2 = (x / 10.4) ** 2 + (y / 9.0) ** 2
    zc = 10.22 - 4.10 * (min(1.2, uc2) ** 0.92)
    # West & East wing dome crowns (apex 7.62 m at x=+-10.8)
    dx_w = abs(x) - 10.60
    uw2 = (dx_w / 7.20) ** 2 + (y / 7.25) ** 2
    zw = 7.62 - 3.65 * (min(1.2, uw2) ** 0.92)
    # Smooth-max join between central & wing domes
    k = 0.70
    m = max(zc, zw)
    return m + k * math.log(math.exp((zc - m) / k) + math.exp((zw - m) / k)) - k * math.log(2.0) * 0.42


def dome_crown_z_inner(x: float, y: float) -> float:
    """Spacious vaulted pressurized interior ceiling across central concourse & both wing lounges."""
    return max(3.65, dome_crown_z_outer(x, y) - 1.35)


def wall_radial_factor(s: float) -> float:
    """Barrelling inward titanium armor hull profile for normalized height `s = z / z_eave` in [0, 1]."""
    if s <= 0.14:
        return 1.000
    u = (s - 0.14) / 0.86
    return 1.000 - 0.135 * (u ** 1.75)


def hull_point_outer(phi: float, z: float) -> Vector:
    r0 = hull_plan_r(phi)
    x0, y0 = r0 * math.cos(phi), r0 * math.sin(phi)
    ze = hull_eave_z(x0, y0)
    s = max(0.0, min(1.0, z / max(0.5, ze)))
    rf = wall_radial_factor(s)
    return Vector((x0 * rf, y0 * rf, z))


def hull_point_inner(phi: float, z: float) -> Vector:
    p_out = hull_point_outer(phi, z)
    r = math.hypot(p_out.x, p_out.y)
    if r < 1e-4:
        return Vector((0.0, 0.0, z))
    scale = max(0.2, (r - HULL_WALL_T) / r)
    return Vector((p_out.x * scale, p_out.y * scale, z))


# ---------------------------------------------------------------------------
# Materials (2K Poly Haven Scans in G:\ExoluneAssets\arch-scans + Native Roles)
# ---------------------------------------------------------------------------
def make_lunar_telemetry_image(name: str = "Lunar_Terminal_Telemetry", w: int = 1024, h: int = 512):
    """Generate crisp amber/cyan lunar spaceport orbital flight-control display for Cycles proofs."""
    existing = bpy.data.images.get(name)
    if existing is not None:
        return existing
    img = bpy.data.images.new(name, width=w, height=h, alpha=True)
    arr = np.zeros((h, w, 4), dtype=np.float32)
    arr[:, :, :3] = (0.012, 0.028, 0.042)
    arr[:, :, 3] = 1.0

    # Crisp amber-cyan dual outer bezel
    arr[:10, :, :3] = (0.95, 0.62, 0.16)
    arr[-10:, :, :3] = (0.95, 0.62, 0.16)
    arr[:, :10, :3] = (0.95, 0.62, 0.16)
    arr[:, -10:, :3] = (0.95, 0.62, 0.16)

    # Header bar (MOON-1 ORBITAL TERMINAL / EXOLUNE TRANSFER TELEMETRY)
    arr[428:486, 20:w - 20, :3] = (0.10, 0.24, 0.34)
    arr[448:466, 42:290, :3] = (1.00, 0.78, 0.32)
    arr[448:466, 330:610, :3] = (0.36, 0.88, 0.96)
    arr[448:466, 650:960, :3] = (0.28, 0.96, 0.70)

    # Left panel: 6 shuttle departure & airlock pressure rows
    rng = np.random.default_rng(2061)
    for r in range(6):
        y0 = 32 + r * 62
        y1 = y0 + 48
        bg = (0.022, 0.068, 0.105) if (r % 2 == 0) else (0.016, 0.048, 0.078)
        arr[y0:y1, 24:640, :3] = bg
        arr[y0:y0 + 2, 24:640, :3] = (0.14, 0.42, 0.56)
        cy0, cy1 = y0 + 16, y0 + 32
        for bx in range(42, 165, 16):
            if rng.random() > 0.15:
                arr[cy0:cy1, bx:bx + 10, :3] = (1.00, 0.74, 0.26)
        for bx in range(195, int(rng.integers(360, 485)), 15):
            if rng.random() > 0.18:
                arr[cy0:cy1, bx:bx + 10, :3] = (0.42, 0.92, 0.98)
        badge = (1.00, 0.72, 0.22) if r >= 4 else (0.22, 0.95, 0.68)
        arr[y0 + 10:y1 - 10, 515:622, :3] = badge

    # Right panel: Lunar-Exolune transfer orbit diagram & pad status
    arr[32:404, 664:w - 24, :3] = (0.018, 0.052, 0.082)
    yy, xx = np.mgrid[0:h, 0:w]
    cx_o, cy_o = 832, 220
    rr = np.hypot(xx - cx_o, yy - cy_o)
    arr[(rr > 94) & (rr < 100), :3] = (0.28, 0.85, 0.96)
    arr[(rr > 52) & (rr < 56), :3] = (0.98, 0.68, 0.22)
    arr[rr < 22, :3] = (0.42, 0.78, 0.95)
    # Moon-1 marker on orbit ring
    rm = np.hypot(xx - (cx_o + 97), yy - cy_o)
    arr[rm < 9, :3] = (1.00, 0.86, 0.48)

    img.pixels.foreach_set(arr.ravel())
    img.pack()
    return img


def build_lunar_materials(scans: Path):
    mats = hst.build_materials(scans)
    # 1. Primary exterior Direction B brushed titanium-steel armor plating (SOLE user of role=0 ceramic!)
    mats["armor_shell"] = hst.make_pbr_material(
        "lunar_titanium_armor", "ceramic", tint=(0.56, 0.58, 0.62), rough=0.36, metal=0.48,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.24, tex_mix=0.58,
    )
    # 2. Gunmetal-steel structural ribs, diagonal spine arch, collar flanges & window shrouds (role=5 bronze)
    mats["armor_rib"] = hst.make_pbr_material(
        "lunar_armor_rib", "bronze", tint=(0.30, 0.32, 0.36), rough=0.34, metal=0.56,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.22, tex_mix=0.50,
    )
    # 3. Brushed aerospace stainless/titanium trim, airlock wheel, handrails, thresholds & pipes (role=19 satin_metal)
    mats["satin_steel"] = hst.make_pbr_material(
        "lunar_satin_steel", "satin_metal", tint=(0.74, 0.77, 0.80), rough=0.24, metal=0.78,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.36,
    )
    # 4. Sintered lunar regolith radiation-shielding dome blankets (role=9 soil -> pure matte cratered regolith!)
    mats["regolith"] = hst.make_pbr_material(
        "lunar_regolith_shield", "soil", tint=(0.35, 0.36, 0.37), rough=0.92, metal=0.0,
        scan_dir=scans, scan_prefix="stone_tile_wall", normal_strength=0.65, tex_mix=0.80,
    )
    # 5. Industrial yellow-amber hazard chevron paint (role=1 teal slot with amber paint tint)
    mats["hazard_yellow"] = hst.make_pbr_material(
        "lunar_hazard_yellow", "teal", tint=(0.90, 0.60, 0.05), rough=0.40, metal=0.14,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.26,
    )
    # 6. Matte industrial carbon-black chevron stripes & docking seals (role=18 rubber)
    mats["hazard_black"] = hst.make_pbr_material(
        "lunar_hazard_black", "rubber", tint=(0.055, 0.060, 0.068), rough=0.70, metal=0.06,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.16, tex_mix=0.24,
    )
    # 7. Warm pressurized composite interior cabin liner walls & vault panels (role=1 teal, low metal for rich DX12 GI!)
    mats["interior_wall"] = hst.make_pbr_material(
        "lunar_cabin_liner", "teal", tint=(0.86, 0.83, 0.78), rough=0.48, metal=0.04,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.22,
    )
    # 8. Concourse heavy composite aerospace deck flooring (role=7 stone -> crisp subtle panel joints, low metal for Moon 1!)
    mats["deck_floor"] = hst.make_pbr_material(
        "lunar_concourse_deck", "stone", tint=(0.40, 0.42, 0.45), rough=0.42, metal=0.08,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.20, tex_mix=0.46,
    )
    # 9. Light-grey terrazzo/composite central walkway inlay (role=7 stone)
    mats["walkway_inlay"] = hst.make_pbr_material(
        "lunar_walkway_inlay", "stone", tint=(0.64, 0.63, 0.60), rough=0.40, metal=0.04,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.16, tex_mix=0.38,
    )
    # 10. Warm honey-walnut acoustic wall slats & check-in desk trim (role=2 timber)
    mats["oak"] = hst.make_pbr_material(
        "lunar_acoustic_oak", "timber", tint=(0.74, 0.54, 0.33), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.24, tex_mix=0.66,
    )
    # 11. Warm upholstered concourse bench fabric & acoustic wall panels (role=30 linen)
    mats["fabric"] = hst.make_pbr_material(
        "lunar_bench_fabric", "linen", tint=(0.58, 0.44, 0.30), rough=0.82, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.20, tex_mix=0.58,
    )
    # 12. Bolted life-support / avionics service access panels (role=21 service_panel)
    mats["service"] = hst.make_pbr_material(
        "lunar_service_panel", "service_panel", tint=(0.48, 0.52, 0.56), rough=0.38, metal=0.52,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.18, tex_mix=0.36,
    )
    # 13. Rich saturated warm amber-gold exterior airlock, collar, eave cove & beacon LEDs (role=6 light)
    mats["amber_led"] = hst.make_pbr_material(
        "lunar_amber_led", "light", tint=(1.0, 0.58, 0.12), rough=0.18, metal=0.0,
        emission=(1.0, 0.52, 0.08), emission_strength=4.8,
    )
    # 14. Warm-white interior concourse ceiling light rings & corridor coves (role=6 light)
    mats["interior_led"] = hst.make_pbr_material(
        "lunar_interior_led", "light", tint=(1.0, 0.86, 0.60), rough=0.20, metal=0.0,
        emission=(1.0, 0.80, 0.48), emission_strength=4.6,
    )
    # 15. Glowing lunar orbital telemetry & departure boards (role=20 control_screen)
    tel = hst.make_pbr_material(
        "lunar_telemetry_screen", "control_screen", tint=(0.08, 0.36, 0.46), rough=0.14, metal=0.06,
        emission=(0.24, 0.78, 0.88), emission_strength=5.8,
    )
    nt = tel.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tel_img = make_lunar_telemetry_image()
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = tel_img
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 5.2
    mats["telemetry"] = tel

    # 16. Crinkled aerospace gold-MLI thermal blanket foil accents (role=19 satin_metal with warm Kapton gold tint!)
    mats["gold_mli"] = hst.make_pbr_material(
        "lunar_gold_mli", "satin_metal", tint=(0.94, 0.66, 0.14), rough=0.28, metal=0.84,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.42, tex_mix=0.45,
    )
    # 17. Rich dark moist biosphere hydroponic planter soil (`soil`, role=9, farm_soil 2K scan!)
    mats["soil"] = hst.make_pbr_material(
        "lunar_biosphere_soil", "soil", tint=(0.24, 0.18, 0.13), rough=0.94, metal=0.0,
        scan_dir=scans, scan_prefix="farm_soil", normal_strength=0.60, tex_mix=0.84,
    )
    # 18. Pressurized architectural viewport glazing (role=28 arch_glass, strictly planar!)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.88, 0.93, 0.95), rough=0.05, metal=0.0, alpha=0.22,
    )
    return mats


# ---------------------------------------------------------------------------
# Stage 1: Watertight Manifold Triple-Dome Armored Titanium Hull
# (`Lunar_Terminal_Armor_Shell` — 0 non-manifold edges, 0 boundary edges!)
# ---------------------------------------------------------------------------
def build_triple_dome_armor_shell(mats):
    """Build a mathematically guaranteed watertight manifold double-walled 3-dome hull via
    cell-complex extrusion on a structured (phi_i, z_j) grid, opening true deep-set viewports,
    front pad airlock passage, and both active pressurized docking collar portals!
    """
    # Exact polar angles for every architectural feature so openings snap cleanly!
    def phi_of(x, y):
        a = math.atan2(y, x)
        return a if a >= 0.0 else a + math.tau

    # Key feature angles (front -Y is around 3*pi/2 = 270 deg; +X is 0; -X is pi = 180 deg)
    # Build dense uniform ring + exact injected feature angles
    base_angles = [math.tau * k / 112.0 for k in range(112)]

    # Feature angle intervals: (phi_lo, phi_hi, z_lo, z_hi, tag)
    # Helper to compute exact angular bounds for an X-range on front (-Y) or rear (+Y)
    def front_arc(x0, x1):
        # On front (-Y): increasing X means increasing phi (from 180 toward 360)
        def x_to_phi(xt):
            lo, hi = math.pi + 0.08, math.tau - 0.08
            for _ in range(32):
                mid = 0.5 * (lo + hi)
                xm = hull_plan_r(mid) * math.cos(mid)
                if xm < xt:
                    lo = mid
                else:
                    hi = mid
            return 0.5 * (lo + hi)
        return x_to_phi(x0), x_to_phi(x1)

    def rear_arc(x0, x1):
        # On rear (+Y): decreasing X means increasing phi (from 0 toward pi)
        def x_to_phi(xt):
            lo, hi = 0.08, math.pi - 0.08
            for _ in range(32):
                mid = 0.5 * (lo + hi)
                xm = hull_plan_r(mid) * math.cos(mid)
                if xm > xt:
                    lo = mid
                else:
                    hi = mid
            return 0.5 * (lo + hi)
        return x_to_phi(x1), x_to_phi(x0)

    def collar_arc(side: int, y0: float, y1: float):
        # side=-1 (-X end, near pi): increasing Y means DECREASING phi (pi - d is +Y, pi + d is -Y)
        # side=+1 (+X end, near 0/2pi): for Y < 0, phi is near 2*pi (just below 2*pi)
        def y_to_phi(yt):
            if side < 0:
                lo, hi = math.pi - 0.55, math.pi + 0.55
                for _ in range(32):
                    mid = 0.5 * (lo + hi)
                    ym = hull_plan_r(mid) * math.sin(mid)
                    if ym > yt:
                        lo = mid
                    else:
                        hi = mid
                return 0.5 * (lo + hi)
            else:
                lo, hi = math.tau - 0.55, math.tau - 0.001
                for _ in range(32):
                    mid = 0.5 * (lo + hi)
                    ym = hull_plan_r(mid) * math.sin(mid)
                    if ym < yt:
                        lo = mid
                    else:
                        hi = mid
                return 0.5 * (lo + hi)
        a, b = y_to_phi(y0), y_to_phi(y1)
        return (min(a, b), max(a, b))

    apertures = [
        # 1. South -Y pressurized boarding pier collar walk-through portal (to Domed Pad 0!)
        (*front_arc(ENTRY_X - COLLAR_PASS_W * 0.5, ENTRY_X + COLLAR_PASS_W * 0.5),
         COLLAR_FLOOR_Z, COLLAR_FLOOR_Z + COLLAR_PASS_H, "collar_south"),
        # 2. North +Y showcase 2-door pressurized EVA surface airlock (SAS) chamber opening!
        (*rear_arc(AIRLOCK_CHAMBER_X0, AIRLOCK_CHAMBER_X1), CONCOURSE_Z, 3.120, "airlock_north"),
        # 3. Front -Y upper central panoramic viewport (raised strictly above South collar crown Z=4.70!)
        (*front_arc(-4.15, 4.35), 4.880, 6.220, "win_front_upper"),
        # 4. Front -Y flanking accent viewports
        (*front_arc(-6.00, -4.15), 1.550, 2.950, "win_front_flank_w"),
        (*front_arc( 4.35,  6.20), 1.550, 2.950, "win_front_flank_e"),
        # 5. Front -Y West & East wing panoramic lounge viewports
        (*front_arc(-13.30, -8.80), 1.500, 3.350, "win_front_wing_w"),
        (*front_arc(  8.80, 13.30), 1.500, 3.350, "win_front_wing_e"),
        # 6. Rear +Y panoramic viewports (symmetric upper window above North EVA SAS hood!)
        (*rear_arc(-4.15,  4.15), 4.880, 6.220, "win_rear_upper"),
        (*rear_arc(-13.30, -8.80), 1.500, 3.350, "win_rear_wing_w"),
        (*rear_arc(  8.80, 13.30), 1.500, 3.350, "win_rear_wing_e"),
        # 7. West (-X) and East (+X) active pressurized street docking collar walk-through portals!
        (*collar_arc(-1, COLLAR_Y - COLLAR_PASS_W * 0.5, COLLAR_Y + COLLAR_PASS_W * 0.5),
         COLLAR_FLOOR_Z, COLLAR_FLOOR_Z + COLLAR_PASS_H, "collar_west"),
        (*collar_arc(+1, COLLAR_Y - COLLAR_PASS_W * 0.5, COLLAR_Y + COLLAR_PASS_W * 0.5),
         COLLAR_FLOOR_Z, COLLAR_FLOOR_Z + COLLAR_PASS_H, "collar_east"),
    ]

    # Build sorted unique phi station list, merging close angles (< 0.012 rad) onto exact aperture edges
    exact_phis = sorted({a for ap in apertures for a in (ap[0], ap[1])} | {0.0, math.pi})
    phis = list(exact_phis)
    for ang in base_angles:
        if all(min(abs(ang - ep), math.tau - abs(ang - ep)) > 0.022 for ep in exact_phis):
            phis.append(ang)
    phis = sorted(set(phis))
    n_phi = len(phis)

    # Global Z-grid bands along lower armored wall (clamped smoothly to local z_eave(phi)!)
    # Every aperture Z boundary is an exact level in `z_levels`!
    z_levels = [
        0.000,
        CONCOURSE_Z,                   # 0.640 (North EVA SAS floor)
        COLLAR_FLOOR_Z,                # 0.760 (West/East/South collar floor)
        1.500,                         # wing window sill
        1.550,                         # flank window sill
        2.950,                         # flank window head
        3.080,                         # collar passage head (0.76 + 2.32)
        3.120,                         # North EVA SAS opening head
        3.350,                         # wing window head
        4.880,                         # upper central viewport sill (clear above Z=4.70 South collar crown!)
        6.220,                         # upper central viewport head (< 6.55 eave!)
    ]

    def ring_z_profile(phi: float) -> list[float]:
        r0 = hull_plan_r(phi)
        ze = hull_eave_z(r0 * math.cos(phi), r0 * math.sin(phi))
        # Levels 0..8 are fixed constant Z <= 3.350 (always strictly < ze - 0.65!)
        zs = list(z_levels[:9])  # 0.000 .. 3.350 (9 values, indices 0..8)
        if ze >= 6.40:
            zs.extend([4.880, 6.220, ze])
        else:
            # Smooth compression above 3.350 up to ze (strictly monotonically increasing!)
            span = max(0.55, ze - 3.350)
            zs.extend([3.350 + span * 0.36, 3.350 + span * 0.76, ze])
        return zs

    # Precompute 3D outer & inner grid coordinates: shape (n_phi, n_r)
    z_prof_all = [ring_z_profile(p) for p in phis]
    n_r = len(z_prof_all[0])  # 12 z rings -> 11 vertical bands (j = 0..10)

    # Determine which cells (i, j) are OPEN apertures
    is_open = [[False] * (n_r - 1) for _ in range(n_phi)]
    aperture_cells = {ap[4]: [] for ap in apertures}
    for i in range(n_phi):
        p0 = phis[i]
        p1 = phis[(i + 1) % n_phi]
        if p1 < p0:
            p1 += math.tau
        pm = 0.5 * (p0 + p1)
        if pm >= math.tau:
            pm -= math.tau
        for j in range(n_r - 1):
            z0 = 0.5 * (z_prof_all[i][j] + z_prof_all[(i + 1) % n_phi][j])
            z1 = 0.5 * (z_prof_all[i][j + 1] + z_prof_all[(i + 1) % n_phi][j + 1])
            zm = 0.5 * (z0 + z1)
            for ap_lo, ap_hi, az0, az1, tag in apertures:
                if (ap_lo - 1e-4) <= pm <= (ap_hi + 1e-4) and (az0 + 1e-3) < zm < (az1 - 1e-3):
                    is_open[i][j] = True
                    aperture_cells[tag].append((i, j))
                    break

    bm = bmesh.new()
    # Create outer and inner vertices for the lower wall grid
    V_out = [[None] * n_r for _ in range(n_phi)]
    V_in = [[None] * n_r for _ in range(n_phi)]
    for i, phi in enumerate(phis):
        for j, z in enumerate(z_prof_all[i]):
            V_out[i][j] = bm.verts.new(hull_point_outer(phi, z))
            V_in[i][j] = bm.verts.new(hull_point_inner(phi, z))

    # Emit SOLID wall outer & inner faces + watertight stitched aperture reveal faces!
    for i in range(n_phi):
        inext = (i + 1) % n_phi
        for j in range(n_r - 1):
            if is_open[i][j]:
                continue
            # Outer face (outward normal: ccw when viewed from outside -> (i,j), (inext,j), (inext,j+1), (i,j+1))
            bm.faces.new((V_out[i][j], V_out[inext][j], V_out[inext][j + 1], V_out[i][j + 1]))
            # Inner face (inward normal: reversed winding)
            bm.faces.new((V_in[i][j], V_in[i][j + 1], V_in[inext][j + 1], V_in[inext][j]))

            # Stitch bottom reveal if cell below is open (or at bottom edge j==0 -> close plinth!)
            if j == 0:
                bm.faces.new((V_out[i][0], V_in[i][0], V_in[inext][0], V_out[inext][0]))
            elif is_open[i][j - 1]:
                # Header lintel facing downward (-Z) into the opening
                bm.faces.new((V_out[i][j], V_in[i][j], V_in[inext][j], V_out[inext][j]))

            # Stitch top reveal if cell above is open
            if j + 1 < n_r - 1 and is_open[i][j + 1]:
                # Sill facing upward (+Z) into the opening
                bm.faces.new((V_out[i][j + 1], V_out[inext][j + 1], V_in[inext][j + 1], V_in[i][j + 1]))

            # Stitch left jamb if previous phi cell is open
            iprev = (i - 1) % n_phi
            if is_open[iprev][j]:
                bm.faces.new((V_out[i][j], V_out[i][j + 1], V_in[i][j + 1], V_in[i][j]))

            # Stitch right jamb if next phi cell is open
            if is_open[inext][j]:
                bm.faces.new((V_out[inext][j], V_in[inext][j], V_in[inext][j + 1], V_out[inext][j + 1]))

    # Now close the TOP seamlessly from the eave ring (j = n_r - 1) up to the vaulted triple-dome apex!
    # Concentric polar rings shrinking smoothly from eave ring (frac=1.0) to (0, 0) apex (frac=0.0)!
    n_cap_rings = 9
    prev_out = [V_out[i][n_r - 1] for i in range(n_phi)]
    prev_in = [V_in[i][n_r - 1] for i in range(n_phi)]
    eave_out_co = [v.co.copy() for v in prev_out]
    eave_in_co = [v.co.copy() for v in prev_in]

    for rk in range(1, n_cap_rings):
        frac = 1.0 - (rk / float(n_cap_rings))
        cur_out, cur_in = [], []
        for i in range(n_phi):
            xo = eave_out_co[i].x * frac
            yo = eave_out_co[i].y * frac
            xi = eave_in_co[i].x * frac
            yi = eave_in_co[i].y * frac
            # Smooth C2 blend from eave edge height to analytical 3-dome crown height
            w = 1.0 - (frac ** 2.2)
            zo = eave_out_co[i].z * (1.0 - w) + dome_crown_z_outer(xo, yo) * w
            zi = eave_in_co[i].z * (1.0 - w) + dome_crown_z_inner(xi, yi) * w
            zi = min(zi, zo - 0.45)
            cur_out.append(bm.verts.new(Vector((xo, yo, zo))))
            cur_in.append(bm.verts.new(Vector((xi, yi, zi))))
        for i in range(n_phi):
            inext = (i + 1) % n_phi
            bm.faces.new((prev_out[i], prev_out[inext], cur_out[inext], cur_out[i]))
            bm.faces.new((prev_in[i], cur_in[i], cur_in[inext], prev_in[inext]))
        prev_out, prev_in = cur_out, cur_in

    apex_out = bm.verts.new(Vector((0.0, 0.0, dome_crown_z_outer(0.0, 0.0))))
    apex_in = bm.verts.new(Vector((0.0, 0.0, dome_crown_z_inner(0.0, 0.0))))
    for i in range(n_phi):
        inext = (i + 1) % n_phi
        bm.faces.new((prev_out[i], prev_out[inext], apex_out))
        bm.faces.new((prev_in[i], apex_in, prev_in[inext]))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    orphan_verts = [v for v in bm.verts if not v.link_faces]
    if orphan_verts:
        bmesh.ops.delete(bm, geom=orphan_verts, context="VERTS")
    enforce_outward_closed_components(bm)

    # Verify strict manifoldness right here!
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    bd = sum(1 for e in bm.edges if e.is_boundary)
    print(f"SHELL CHECK: verts={len(bm.verts)} faces={len(bm.faces)} nonmanifold={nm} boundary={bd}", flush=True)
    if nm != 0 or bd != 0:
        raise RuntimeError(f"Armor shell is not watertight manifold! nonmanifold={nm}, boundary={bd}")

    shell_obj = hst.link_mesh(
        "Lunar_Terminal_Armor_Shell", bm, mats["armor_shell"],
        smooth=True, sharp_deg=36.0, uv_scale=0.32,
    )
    return shell_obj, phis, z_prof_all, apertures, is_open


# ---------------------------------------------------------------------------
# Stage 2: Sintered Lunar Regolith Shielding Dome Caps + Structural Armor Ribs
#          + Iconic Sweeping Diagonal Spine Arch + Eave Amber Cove LEDs
# ---------------------------------------------------------------------------
def build_regolith_caps_ribs_and_arch(mats, phis):
    bm_reg = bmesh.new()
    bm_rib = bmesh.new()
    bm_steel = bmesh.new()
    bm_led = bmesh.new()
    bm_mli = bmesh.new()

    n_phi = len(phis)
    # 1. Sculpted Sintered Lunar Regolith Radiation Blanket covering the triple-dome roof above the eave!
    n_rings = 8
    ring_top, ring_bot = [], []
    eave_pts = []
    for phi in phis:
        r0 = hull_plan_r(phi)
        x0, y0 = r0 * math.cos(phi), r0 * math.sin(phi)
        ze = hull_eave_z(x0, y0)
        p_eave = hull_point_outer(phi, ze)
        eave_pts.append(p_eave)

    rng = np.random.default_rng(202612)
    for rk in range(n_rings):
        frac = 1.0 - rk / float(n_rings)
        rt, rb = [], []
        for i, p_e in enumerate(eave_pts):
            x = p_e.x * frac
            y = p_e.y * frac
            w = 1.0 - (frac ** 2.2)
            z_base = p_e.z * (1.0 - w) + dome_crown_z_outer(x, y) * w
            # Organic sintered regolith thickness tapering cleanly into the eave cornice lip
            thick = 0.28 * math.sin(math.pi * (0.15 + 0.85 * (1.0 - frac))) + 0.08
            # Subtle cratered lunar regolith macro-undulation (zero spikes!)
            bump = 0.045 * (math.sin(x * 0.85 + y * 0.65) * math.cos(x * 0.42 - y * 0.91))
            if rk == 0:
                # Overhanging armored eave lip edge (extends 0.18 m outward!)
                r_xy = math.hypot(x, y)
                s_out = (r_xy + 0.14) / max(1e-4, r_xy)
                rt.append(bm_reg.verts.new(Vector((x * s_out, y * s_out, z_base + 0.14))))
                rb.append(bm_reg.verts.new(Vector((x * s_out, y * s_out, z_base - 0.04))))
            else:
                rt.append(bm_reg.verts.new(Vector((x, y, z_base + thick + bump))))
                rb.append(bm_reg.verts.new(Vector((x, y, z_base - 0.05))))
        ring_top.append(rt)
        ring_bot.append(rb)

    apex_rt = bm_reg.verts.new(Vector((0.0, 0.0, dome_crown_z_outer(0.0, 0.0) + 0.30)))
    apex_rb = bm_reg.verts.new(Vector((0.0, 0.0, dome_crown_z_outer(0.0, 0.0) - 0.05)))
    for rk in range(n_rings - 1):
        for i in range(n_phi):
            inext = (i + 1) % n_phi
            bm_reg.faces.new((ring_top[rk][i], ring_top[rk][inext], ring_top[rk + 1][inext], ring_top[rk + 1][i]))
            bm_reg.faces.new((ring_bot[rk][i], ring_bot[rk + 1][i], ring_bot[rk + 1][inext], ring_bot[rk][inext]))
    for i in range(n_phi):
        inext = (i + 1) % n_phi
        bm_reg.faces.new((ring_top[-1][i], ring_top[-1][inext], apex_rt))
        bm_reg.faces.new((ring_bot[-1][i], apex_rb, ring_bot[-1][inext]))
        # Close outer eave skirt rim
        bm_reg.faces.new((ring_top[0][i], ring_bot[0][i], ring_bot[0][inext], ring_top[0][inext]))

    # Embedded fused basalt rock nodules seated strictly flush INTO the blended regolith cap (zero floaters!)
    def regolith_cap_z(qx: float, qy: float):
        ang_q = math.atan2(qy, qx)
        if ang_q < 0:
            ang_q += math.tau
        r0_q = hull_plan_r(ang_q)
        x0_q, y0_q = r0_q * math.cos(ang_q), r0_q * math.sin(ang_q)
        ze_q = hull_eave_z(x0_q, y0_q)
        p_e_q = hull_point_outer(ang_q, ze_q)
        r_eave = max(1e-4, math.hypot(p_e_q.x, p_e_q.y))
        frac_q = min(1.0, math.hypot(qx, qy) / r_eave)
        w_q = 1.0 - (frac_q ** 2.2)
        z_base_q = p_e_q.z * (1.0 - w_q) + dome_crown_z_outer(qx, qy) * w_q
        thick_q = 0.28 * math.sin(math.pi * (0.15 + 0.85 * (1.0 - frac_q))) + 0.08
        return z_base_q + thick_q, frac_q

    for _ in range(44):
        rx = float(rng.uniform(-13.8, 13.8))
        ry = float(rng.uniform(-5.6, 5.6))
        zc_surf, frac_q = regolith_cap_z(rx, ry)
        if frac_q > 0.72:
            continue
        rad = float(rng.uniform(0.18, 0.40))
        res = bmesh.ops.create_icosphere(bm_reg, subdivisions=1, radius=rad)
        M = (
            Matrix.Translation(Vector((rx, ry, zc_surf - 0.06)))
            @ Matrix.Rotation(float(rng.uniform(0, math.tau)), 4, "Z")
            @ Matrix.Diagonal((1.0, float(rng.uniform(0.75, 1.25)), float(rng.uniform(0.36, 0.54)), 1.0))
        )
        bmesh.ops.transform(bm_reg, matrix=M, verts=res["verts"])

    # 2. Bold Dark-Titanium Armored Eave Cornice Band + Recessed Warm Amber Eave Cove LED Strip!
    cornice_pts, led_pts = [], []
    for p_e in eave_pts:
        r_xy = math.hypot(p_e.x, p_e.y)
        dir_r = Vector((p_e.x / max(1e-4, r_xy), p_e.y / max(1e-4, r_xy), 0.0))
        cornice_pts.append(p_e + dir_r * 0.20 + Z_AXIS * 0.06)
        led_pts.append(p_e + dir_r * 0.08 - Z_AXIS * 0.10)

    # Sweep closed cornice band around entire 360-degree eave
    def sweep_closed_ring(bm_t, pts, hw, hh):
        secs = []
        n = len(pts)
        for i in range(n):
            p = pts[i]
            t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
            out = t.cross(Z_AXIS).normalized()
            if out.x * p.x + out.y * p.y < 0:
                out = -out
            ring = [
                p - out * hw - Z_AXIS * hh,
                p + out * hw - Z_AXIS * (hh * 0.8),
                p + out * hw + Z_AXIS * (hh * 0.8),
                p - out * hw + Z_AXIS * hh,
            ]
            secs.append(ring)
        sj.sweep(bm_t, secs, loop=True, closed=True, cap=False)

    sweep_closed_ring(bm_rib, cornice_pts, hw=0.28, hh=0.22)
    sweep_closed_ring(bm_led, led_pts, hw=0.06, hh=0.055)

    # 3. Meridional Riveted Titanium Roof Retaining Ribs clamping the regolith caps down (matching top.png!)
    rib_xs = [-13.20, -9.80, -3.40, 3.40, 9.80, 13.20]
    for rx in rib_xs:
        # Trace a smooth arch from front eave (-Y) over dome crown to rear eave (+Y) at x = rx
        # Find front & rear Y extent at x = rx
        y_max = 0.0
        for phi in phis:
            r0 = hull_plan_r(phi)
            px, py = r0 * math.cos(phi), r0 * math.sin(phi)
            if abs(px - rx) < 1.2:
                y_max = max(y_max, abs(py))
        y_span = max(3.5, y_max * 0.86)
        pts_rib = []
        n_s = 18
        for k in range(n_s + 1):
            u = -1.0 + 2.0 * (k / float(n_s))
            yy = u * y_span
            ang_p = math.atan2(yy, rx)
            if ang_p < 0:
                ang_p += math.tau
            r_lim = hull_plan_r(ang_p) * wall_radial_factor(1.0)
            frac = min(1.0, math.hypot(rx, yy) / max(1e-4, r_lim))
            ze = hull_eave_z(rx, yy)
            w = 1.0 - (frac ** 2.2)
            z_surf = ze * (1.0 - w) + dome_crown_z_outer(rx, yy) * w + 0.34
            if k == 0 or k == n_s:
                z_surf = ze + 0.14
            pts_rib.append(Vector((rx, yy, z_surf)))
        add_swept_beam(bm_rib, pts_rib, [0.92] * len(pts_rib), [0.30] * len(pts_rib), bevel=0.18)
        # Rivet bolt bosses along each retaining strap + heavy bolted eave gusset brackets!
        for k in (1, 4, 9, 14, 17):
            p = pts_rib[k]
            for s_off in (-0.28, 0.28):
                add_box(bm_steel, (p.x + s_off, p.y, p.z + 0.16), (0.12, 0.12, 0.07))
        # Triangular bolted structural gusset shoes anchoring each retaining rib onto the eave cornice!
        for end_k, y_dir in ((0, -1.0), (len(pts_rib) - 1, 1.0)):
            pe = pts_rib[end_k]
            for s_off in (-0.36, 0.36):
                add_box(bm_rib, (pe.x + s_off, pe.y - y_dir * 0.26, pe.z + 0.22), (0.14, 0.56, 0.34))
                add_box(bm_steel, (pe.x + s_off, pe.y - y_dir * 0.42, pe.z + 0.34), (0.17, 0.10, 0.10))
                add_box(bm_steel, (pe.x + s_off, pe.y - y_dir * 0.10, pe.z + 0.16), (0.17, 0.10, 0.10))

    # Vertical lower-hull armor seam ribs (crisp machined vertical panel joints on lower steel wall!)
    for deg in (-145, -125, -108, -72, -55, -35, 35, 55, 72, 108, 125, 145):
        ang = math.radians(deg)
        if ang < 0:
            ang += math.tau
        r0 = hull_plan_r(ang)
        ze = hull_eave_z(r0 * math.cos(ang), r0 * math.sin(ang))
        pts_v = [hull_point_outer(ang, ze * (k / 7.0)) for k in range(8)]
        # Push slightly outward so rib stands proud of armor shell
        pts_v = [Vector((p.x * 1.005, p.y * 1.005, p.z)) for p in pts_v]
        add_swept_beam(bm_rib, pts_v, [0.22] * 8, [0.14] * 8, up_hints=[Vector((math.cos(ang), math.sin(ang), 0.0))] * 8)

    # 4. ICONIC SWEEPING DIAGONAL BOX-GIRDER SPINE ARCH (matches b2_terminal-clean.png & top.png!)
    #    Anchors flat at front-left (-6.997, -11.462, 0.000) -> crests exact Z = 10.800 -> rear-right (+5.421, +11.456, 0.000)!
    n_arch = 26
    p_start = Vector((-6.997, TARGET_Y_MIN + 0.86, 0.000))
    p_end = Vector((5.421, TARGET_Y_MAX - 0.86, 0.000))
    arch_center = []
    for k in range(n_arch + 1):
        t = k / float(n_arch)
        # Gentle S-curve sweep in XY matching top.png
        x = p_start.x * (1.0 - t) + p_end.x * t - 1.15 * math.sin(math.pi * t)
        y = p_start.y * (1.0 - t) + p_end.y * t
        # Arch height profile rising steeply above the central dome crown to exact Z_peak = 10.800!
        z_arch = 10.50 * (math.sin(math.pi * t) ** 0.78)
        # Keep clear above dome regolith cap everywhere!
        r_cur = math.hypot(x, y)
        ang_cur = math.atan2(y, x)
        if ang_cur < 0:
            ang_cur += math.tau
        r_lim = hull_plan_r(ang_cur)
        if r_cur < r_lim * 0.96:
            z_dom = dome_crown_z_outer(x, y) + 0.56
            z_arch = max(z_arch, z_dom)
        if k == 0 or k == n_arch:
            z_arch = 0.0
        arch_center.append(Vector((x, y, z_arch)))

    # Normalize crest so top of arch & crest bolts hit exact TARGET_Z_MAX = 10.800 m!
    max_cz = max(p.z for p in arch_center)
    scale_z = (TARGET_Z_MAX - 0.275) / max(1.0, max_cz)
    arch_center = [Vector((p.x, p.y, p.z * scale_z)) for p in arch_center]

    # Twin heavy beveled side rails + cross-rungs (bold sculptural ladder arch matching b2_terminal-clean.png!)
    left_rail, right_rail, led_rail = [], [], []
    half_span = 0.98
    for i in range(len(arch_center)):
        p = arch_center[i]
        t_vec = (arch_center[min(len(arch_center) - 1, i + 1)] - arch_center[max(0, i - 1)]).normalized()
        side = t_vec.cross(Z_AXIS)
        if side.length < 1e-4:
            side = Vector((1.0, 0.0, 0.0))
        side.normalize()
        # Keep footing within exact Y bounds TARGET_Y_MIN..TARGET_Y_MAX
        w_mult = 1.04 if (i <= 2 or i >= len(arch_center) - 3) else 1.0
        pl = p - side * (half_span * w_mult)
        pr = p + side * (half_span * w_mult)
        pl.y = max(TARGET_Y_MIN + 0.30, min(TARGET_Y_MAX - 0.30, pl.y))
        pr.y = max(TARGET_Y_MIN + 0.30, min(TARGET_Y_MAX - 0.30, pr.y))
        left_rail.append(pl)
        right_rail.append(pr)
        if 8 <= i <= 18:
            led_rail.append(p - Z_AXIS * 0.26)

    add_swept_beam(bm_rib, left_rail, [0.56] * len(left_rail), [0.46] * len(left_rail), bevel=0.16)
    add_swept_beam(bm_rib, right_rail, [0.56] * len(right_rail), [0.46] * len(right_rail), bevel=0.16)
    add_swept_beam(bm_led, led_rail, [0.34] * len(led_rail), [0.06] * len(led_rail), bevel=0.10)

    # Heavy beveled cross-rungs, gold-MLI thermal blanket pockets & bolted arch foot gussets!
    for k in range(1, len(arch_center) - 1, 2):
        pl, pr = left_rail[k], right_rail[k]
        add_swept_beam(bm_rib, [pl, pr], [0.42, 0.42], [0.28, 0.28], bevel=0.14)
        for pt_b in (pl, pr):
            zb = min(TARGET_Z_MAX - 0.035, pt_b.z + 0.24)
            add_box(bm_steel, (pt_b.x, pt_b.y, zb), (0.14, 0.14, 0.07))
        # Recessed crinkled gold-MLI thermal blanket bay pads tucked beneath mid-span arch rungs!
        if 5 <= k <= len(arch_center) - 6 and k % 4 == 1:
            pm = 0.5 * (pl + pr)
            add_box(bm_mli, (pm.x, pm.y, pm.z - 0.10), (0.84, 0.36, 0.14))

    # Exact footing anchor pads + heavy bolted structural knee gussets at (-6.997, -11.462) and (+5.421, +11.456)
    add_box(bm_rib, (-6.997, TARGET_Y_MIN + 0.42, 0.16), (2.40, 0.84, 0.32))
    add_box(bm_rib, ( 5.421, TARGET_Y_MAX - 0.42, 0.16), (2.40, 0.84, 0.32))
    for fx, fy, sy_g in ((-7.72, TARGET_Y_MIN + 0.56, 1.0), (-6.26, TARGET_Y_MIN + 0.56, 1.0),
                         ( 4.68, TARGET_Y_MAX - 0.56, -1.0), ( 6.16, TARGET_Y_MAX - 0.56, -1.0)):
        add_box(bm_rib, (fx, fy + sy_g * 0.22, 0.56), (0.18, 0.56, 0.68))
        add_box(bm_steel, (fx, fy + sy_g * 0.08, 0.72), (0.22, 0.12, 0.12))
    for fx, fy in ((-7.75, TARGET_Y_MIN + 0.30), (-6.25, TARGET_Y_MIN + 0.30),
                   ( 4.65, TARGET_Y_MAX - 0.30), ( 6.18, TARGET_Y_MAX - 0.30)):
        add_box(bm_steel, (fx, fy, 0.35), (0.18, 0.18, 0.08))

    # 5. Grounded Armored Perimeter Plinth Skirt + Horizontal Amber Base Marker Strips + Lower Utility Pipes!
    #    Matches b2_terminal-clean.png! Exact X bounds hit at phi=0 (+17.894) and phi=pi (-17.895)!
    skirt_pts = []
    for phi in phis:
        r0 = hull_plan_r(phi)
        skirt_pts.append(Vector((r0 * math.cos(phi), r0 * math.sin(phi), 0.14)))
    # Build solid base curb ring strictly staying inside TARGET_X_MIN..TARGET_X_MAX
    # (Inset radially by 0.00 so outer lip sits right on exact hull footprint!)
    for i in range(n_phi):
        p0 = skirt_pts[i]
        p1 = skirt_pts[(i + 1) % n_phi]
        pm = 0.5 * (p0 + p1)
        # Skip across South Boarding Collar (-Y), North EVA SAS (+Y), and West/East collar openings!
        if abs(pm.y) > 8.0 and abs(pm.x - ENTRY_X) < 2.5:
            continue
        if abs(pm.x) > 15.0 and abs(pm.y - COLLAR_Y) < 2.1:
            continue
        d = p1 - p0
        ln = d.length
        if ln < 0.05:
            continue
        u = d / ln
        out = Vector((u.y, -u.x, 0.0)).normalized()
        if out.x * pm.x + out.y * pm.y < 0:
            out = -out
        rot = Matrix(((u.x, out.x, 0, 0), (u.y, out.y, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
        # Base skirt plate (slightly inset by 0.04 m so exact X bounds come strictly from armor shell!)
        add_box(bm_rib, pm - out * 0.16, (ln + 0.02, 0.24, 0.28), rot=rot)
        # Subtle warm amber base marker strips spaced along front/rear/wing skirts
        if i % 5 == 0 and abs(pm.y) > 4.5:
            add_box(bm_led, pm + out * 0.015 + Z_AXIS * 0.04, (min(ln * 0.72, 1.15), 0.04, 0.075), rot=rot)

    # Thick machined brushed-steel pressurized utility pipes wrapping around lower base (Z = 0.88 m)!
    pipe_arcs = [
        (-13.8, -2.7, -1), (3.0, 13.8, -1),   # Front -Y left & right manifolds (clear of South collar!)
        (-13.8, -2.7, +1), (3.0, 13.8, +1),   # Rear +Y left & right manifolds (clear of North EVA SAS!)
    ]
    for x_a, x_b, y_sign in pipe_arcs:
        pts_p = []
        for k in range(13):
            xx = x_a + (x_b - x_a) * (k / 12.0)
            # Find outer hull Y at xx
            best_y = 0.0
            for phi in phis:
                r0 = hull_plan_r(phi)
                px, py = r0 * math.cos(phi), r0 * math.sin(phi)
                if py * y_sign > 0 and abs(px - xx) < 0.9:
                    if abs(py) > abs(best_y):
                        best_y = py
            if abs(best_y) < 2.0:
                best_y = y_sign * 7.2
            pts_p.append(Vector((xx, best_y + y_sign * 0.26, 0.88)))
        for k in range(len(pts_p) - 1):
            add_cylinder_segment(bm_steel, pts_p[k], pts_p[k + 1], 0.22, 0.22, segs=10, cap=True)
        # Heavy bolted pipe saddle clamps grounded on Z = 0.000 + crinkled gold-MLI thermal expansion couplings!
        for k in (0, 4, 8, 12):
            p = pts_p[k]
            add_box(bm_rib, (p.x, p.y, 0.44), (0.38, 0.56, 0.88))
        for k in (2, 6, 10):
            add_cylinder_segment(bm_mli, pts_p[k], pts_p[k + 1], 0.26, 0.26, segs=10, cap=True)

    # 6. Rooftop Amber Warning Beacons (seated strictly flush INTO wing dome regolith caps & North EVA SAS hood!)
    z_wing_l, _ = regolith_cap_z(-14.20, 0.00)
    z_wing_r, _ = regolith_cap_z( 14.20, 0.00)
    for bx, by, bz in (
        (-14.20, 0.00, z_wing_l + 0.10),
        ( 14.20, 0.00, z_wing_r + 0.10),
        (ENTRY_X, 9.25, 4.22),
    ):
        # Deep grounded pedestal rooted 0.45 m into the dome cap/hood (zero gap!) + gold-MLI thermal base collar
        add_box(bm_rib, (bx, by, bz - 0.22), (0.62, 0.62, 0.68))
        add_box(bm_mli, (bx, by, bz + 0.06), (0.50, 0.50, 0.12))
        add_cylinder_segment(bm_steel, Vector((bx, by, bz + 0.12)), Vector((bx, by, bz + 0.20)), 0.24, 0.22, segs=12)
        add_cylinder_segment(bm_led, Vector((bx, by, bz + 0.20)), Vector((bx, by, bz + 0.60)), 0.20, 0.16, segs=12)
        add_cylinder_segment(bm_rib, Vector((bx, by, bz + 0.60)), Vector((bx, by, bz + 0.66)), 0.17, 0.12, segs=12)

    # 7. Rooftop Surface-Comms Micro-Antennas & Telemetry Sensor Arrays (strictly below Z = 9.8 m < 10.800 m!)
    for side_a, ax, ay in ((-1.0, -11.40, 1.85), (1.0, 11.40, 1.85)):
        z_cap_a, _ = regolith_cap_z(ax, ay)
        # Bolted equipment plinth + gold-MLI electronics thermal enclosure rooted into regolith blanket
        add_box(bm_rib, (ax, ay, z_cap_a - 0.08), (1.10, 0.90, 0.56))
        add_box(bm_mli, (ax, ay, z_cap_a + 0.28), (0.76, 0.60, 0.28))
        # Main vertical telemetry mast + dual cross-dipole blades + compact directional lunar relay dish!
        add_cylinder_segment(bm_steel, Vector((ax, ay, z_cap_a + 0.40)), Vector((ax, ay, z_cap_a + 1.95)), 0.055, 0.036, segs=8)
        add_box(bm_steel, (ax, ay, z_cap_a + 1.72), (0.78, 0.04, 0.04))
        add_box(bm_steel, (ax, ay, z_cap_a + 1.50), (0.04, 0.62, 0.04))
        # Compact parabolic comms relay dish angled toward Exolune / landing pads (-Y, up 35 deg)
        dc = Vector((ax + side_a * 0.34, ay - 0.18, z_cap_a + 1.05))
        d_ax = Vector((side_a * 0.25, -0.78, 0.57)).normalized()
        add_cylinder_segment(bm_steel, Vector((ax, ay, z_cap_a + 0.95)), dc, 0.04, 0.04, segs=8)
        add_cylinder_segment(bm_rib, dc - d_ax * 0.08, dc + d_ax * 0.06, 0.22, 0.54, segs=14, cap=True)
        add_cylinder_segment(bm_steel, dc + d_ax * 0.06, dc + d_ax * 0.42, 0.03, 0.06, segs=8)
        add_box(bm_led, (ax, ay, z_cap_a + 2.00), (0.09, 0.09, 0.09))

    for b in (bm_reg, bm_rib, bm_steel, bm_led, bm_mli):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("regolith_shield_caps", bm_reg, mats["regolith"], smooth=True, sharp_deg=42.0, uv_scale=0.35),
        hst.link_mesh("armor_ribs_and_spine", bm_rib, mats["armor_rib"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("exterior_steel_pipes_bolts", bm_steel, mats["satin_steel"], smooth=True, sharp_deg=38.0, uv_scale=0.60),
        hst.link_mesh("exterior_amber_leds", bm_led, mats["amber_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("exterior_gold_mli", bm_mli, mats["gold_mli"], smooth=True, sharp_deg=40.0, uv_scale=0.80),
    ]


# ---------------------------------------------------------------------------
# Stage 3: Pressurized Tube Docking Collars (Active -X/+X at Y=-4.58 + Sealed North)
#          + Front Pad Airlock Vestibule + Rear Bulkhead + 4 Interactive CITYDOR1 Doors!
# ---------------------------------------------------------------------------
def build_collars_airlocks_and_doors(mats, out_dir: Path):
    bm_rib = bmesh.new()
    bm_steel = bmesh.new()
    bm_haz_y = bmesh.new()
    bm_haz_b = bmesh.new()
    bm_soil = bmesh.new()
    bm_mli = bmesh.new()
    bm_led = bmesh.new()
    bm_in_wall = bmesh.new()
    bm_in_led = bmesh.new()
    bm_floor = bmesh.new()
    bm_glass = bmesh.new()
    bm_sas_serv = bmesh.new()
    bm_sas_tel = bmesh.new()
    bm_sas_mli = bmesh.new()

    # =========================================================================
    # A. FOUR CYLINDRICAL STEEL DOCKING COLLARS (2 Active Open at Y=-4.58, 2 Sealed at Y=+4.58)
    # =========================================================================
    def add_docking_collar(side: int, cy: float, active: bool):
        """side=-1 (-X) or +1 (+X). Active collars dock seamlessly with `lunar_tube` at X=+-16.255!"""
        x_face = COLLAR_X_WEST if side < 0 else COLLAR_X_EAST
        if not active:
            # Sealed north expansion collar (`Y = +4.58 m`): oriented strictly along the hull's outward normal
            # so it sits 100% flush on the exterior dome skin with ZERO interior wall penetration!
            ax = Vector((side * 0.86, 0.51, 0.0)).normalized()
            c_base = Vector((side * 16.18, cy + 0.10, COLLAR_Z_CENTER))
            c_face = c_base + ax * 0.38
            r_out_n, r_in_n = 2.05, 1.72
            add_ring_tube(bm_rib, c_base + ax * 0.24, ax, r_in_n, r_out_n, 0.44, segs=28)
            add_ring_tube(bm_haz_b, c_face - ax * 0.06, ax, r_in_n - 0.08, r_in_n + 0.02, 0.14, segs=28)
            add_cylinder_segment(bm_rib, c_base + ax * 0.08, c_face - ax * 0.04, r_in_n, r_in_n - 0.08, segs=24, cap=True)
            add_cylinder_segment(bm_steel, c_face - ax * 0.04, c_face + ax * 0.14, 0.48, 0.42, segs=16, cap=True)
            # 6 perimeter clamping lugs & segmented warm amber standby LEDs around sealed expansion collar
            up = Z_AXIS
            u_t = ax.cross(up).normalized()
            v_t = u_t.cross(ax).normalized()
            for k in range(6):
                ang = math.radians(k * 60.0 + 30.0)
                dir_r = u_t * math.cos(ang) + v_t * math.sin(ang)
                lp = c_base + ax * 0.26 + dir_r * (r_out_n - 0.02)
                if lp.z >= 0.48:
                    add_box(bm_rib, lp, (0.34, 0.34, 0.34))
                ang_l = math.radians(k * 60.0)
                dir_l = u_t * math.cos(ang_l) + v_t * math.sin(ang_l)
                pl = c_face + ax * 0.02 + dir_l * (r_in_n + 0.12)
                if pl.z >= 0.65:
                    add_box(bm_led, pl, (0.14, 0.14, 0.42))
            # Grounded cradle foot strictly under the sealed collar exterior
            add_box(bm_rib, (c_base.x + side * 0.10, cy + 0.25, 0.34), (0.95, 2.40, 0.68))
            return

        x_cuff_out = x_face + side * 0.320          # +-16.575 (sleeves 0.37 m over tube end!)
        # Extend the outer cylindrical dark-steel sleeve deep inward into the sloped titanium dome hull
        # (`|X| = 14.10 m`) so the collar-to-hull transition is 100% enclosed dark steel on all 360 deg!
        x_cuff_in = side * 14.100
        x_stop = x_face - side * 0.050              # +-16.205 exact tube tip stop
        x_mid_out = 0.5 * (x_cuff_out + x_stop)
        len_out = abs(x_cuff_out - x_stop)
        x_mid_in = 0.5 * (x_stop + x_cuff_in)
        len_in = abs(x_stop - x_cuff_in)

        # 1. Grounded armored pedestal cradle beneath the entire collar barrel (`|X| = 14.10 .. 16.45`, Z=0..0.76)
        x_ped_mid = 0.5 * (x_cuff_in + x_face + side * 0.18)
        x_ped_len = abs((x_face + side * 0.18) - x_cuff_in)
        add_box(bm_rib, (x_ped_mid, cy, 0.380), (x_ped_len, 3.20, 0.760))
        add_box(bm_steel, (x_ped_mid, cy, 0.060), (x_ped_len + 0.16, 3.56, 0.120))

        # 2. Outer cylindrical armored steel docking cuff (`R_pocket = 2.02 .. R_sleeve = 2.20` over tube end)
        add_ring_tube(
            bm_rib, Vector((x_mid_out, cy, COLLAR_Z_CENTER)), Vector((1.0, 0.0, 0.0)),
            COLLAR_R_POCKET, COLLAR_R_SLEEVE + 0.08, len_out, segs=32,
        )
        # Continuous dark-steel cylindrical collar barrel penetrating cleanly INTO the sloped titanium dome (`|X|=14.10..16.205`)!
        add_ring_tube(
            bm_rib, Vector((x_mid_in, cy, COLLAR_Z_CENTER)), Vector((1.0, 0.0, 0.0)),
            COLLAR_R_BORE + 0.24, COLLAR_R_SLEEVE + 0.08, len_in, segs=32,
        )
        # Heavy stepped outer flange collar rim (`R_pocket .. R_flange = 2.30`) near mating face
        add_ring_tube(
            bm_rib, Vector((x_face + side * 0.12, cy, COLLAR_Z_CENTER)), Vector((1.0, 0.0, 0.0)),
            COLLAR_R_POCKET, COLLAR_R_FLANGE, 0.42, segs=32,
        )
        # 6 heavy bolted clamping lugs + 6 segmented warm amber LED docking arc bars between lugs!
        for k in range(6):
            ang = math.radians(k * 60.0 + 30.0)
            ly = cy + (COLLAR_R_FLANGE - 0.04) * math.cos(ang)
            lz = COLLAR_Z_CENTER + (COLLAR_R_FLANGE - 0.04) * math.sin(ang)
            if lz >= 0.42:
                rot_x = Matrix.Rotation(ang, 4, "X")
                add_box(bm_rib, (x_face + side * 0.14, ly, lz), (0.58, 0.36, 0.36), rot=rot_x)
                add_box(bm_steel, (x_cuff_out + side * 0.02, ly, lz), (0.08, 0.16, 0.16), rot=rot_x)
            ang_led = math.radians(k * 60.0)
            ly_l = cy + (COLLAR_R_POCKET + 0.11) * math.cos(ang_led)
            lz_l = COLLAR_Z_CENTER + (COLLAR_R_POCKET + 0.11) * math.sin(ang_led)
            if lz_l >= 0.62:
                rot_l = Matrix.Rotation(ang_led, 4, "X")
                add_box(bm_led, (x_cuff_out - side * 0.02, ly_l, lz_l), (0.07, 0.11, 0.92), rot=rot_l)

        # Dark carbon-black pressure gasket ring seated at exact docking face (`|X| = 16.205`)
        add_ring_tube(
            bm_haz_b, Vector((x_stop, cy, COLLAR_Z_CENTER)), Vector((1.0, 0.0, 0.0)),
            COLLAR_R_BORE, COLLAR_R_POCKET + 0.01, 0.16, segs=32,
        )

        # OPEN WALK-THROUGH COLLAR VESTIBULE (`|X| = 14.90 .. 16.24`, flat floor Z = 0.760 m!)
        # All cream interior liner cheeks are trimmed strictly INSIDE the cylindrical barrel (`R <= 2.04 < 2.18 m`)!
        z0, z1 = COLLAR_FLOOR_Z, COLLAR_FLOOR_Z + COLLAR_PASS_H
        x_v_in = side * 14.90
        x_v_out = side * 16.24
        vx_mid = 0.5 * (x_v_in + x_v_out)
        v_len = abs(x_v_out - x_v_in)

        # Solid lower dark-steel keel sealing below Z = 0.760 m inside the circular cuff (matches lunar_tube keel!)
        add_box(bm_rib, (vx_mid, cy, 0.560), (v_len, 2.86, 0.360))
        # Flat steel docking deck at EXACT Z = 0.760 m (meets lunar_tube Z = 0.760 flush!)
        add_box(bm_floor, (vx_mid, cy, COLLAR_FLOOR_Z - 0.10), (v_len + 0.08, COLLAR_PASS_W + 0.24, 0.20))
        # Brushed steel threshold sill plate across collar entry & door track
        add_box(bm_steel, (side * COLLAR_DOOR_X, cy, COLLAR_FLOOR_Z - 0.004), (0.34, COLLAR_PASS_W, 0.016))

        # Slim pressurized inner collar tunnel liner strictly INSIDE the dark-steel barrel (0.08 m thick -> R <= 2.09 m < 2.20 m!)
        for ys in (-1.0, 1.0):
            wy = cy + ys * (COLLAR_PASS_W * 0.5 + 0.04)
            add_box(bm_in_wall, (vx_mid, wy, 0.5 * (z0 + 0.04 + z1)), (v_len - 0.08, 0.08, COLLAR_PASS_H - 0.04))
            # Subtle amber floor guide strips along both sides of collar tunnel
            add_box(bm_led, (vx_mid, cy + ys * (COLLAR_PASS_W * 0.5 - 0.06), COLLAR_FLOOR_Z + 0.03), (v_len - 0.12, 0.04, 0.04))
            # Brushed stainless handrail along collar walls (Z = 0.76 + 0.96 = 1.72 m)
            add_box(bm_steel, (vx_mid, cy + ys * (COLLAR_PASS_W * 0.5 - 0.05), COLLAR_FLOOR_Z + 0.96), (v_len - 0.30, 0.04, 0.04))
        # Collar ceiling bulkhead (strictly inside barrel!) & warm overhead corridor light strip
        add_box(bm_in_wall, (vx_mid, cy, z1 + 0.10), (v_len - 0.08, COLLAR_PASS_W + 0.16, 0.20))
        add_box(bm_in_led, (vx_mid, cy, z1 - 0.02), (v_len - 0.20, 0.36, 0.04))

        # Yellow/black industrial airlock door surround frame at `|X| = COLLAR_DOOR_X`
        xd = side * COLLAR_DOOR_X
        for k in range(7):
            zz = z0 + 0.16 + k * 0.31
            mat_bm = bm_haz_y if (k % 2 == 0) else bm_haz_b
            for ys in (-1.0, 1.0):
                add_box(mat_bm, (xd - side * 0.18, cy + ys * (COLLAR_PASS_W * 0.5 + 0.06), zz), (0.14, 0.12, 0.29))
        # Armored titanium pocket bulkhead housing north of collar door (strictly interior to wing dome!)
        py_pk = cy + COLLAR_PASS_W * 0.5 + 1.35
        add_box(bm_rib, (xd, py_pk, 0.5 * (z0 + z1) + 0.06), (0.46, 2.68, COLLAR_PASS_H + 0.34))
        add_box(bm_in_wall, (xd - side * 0.22, py_pk, 0.5 * (z0 + z1) + 0.06), (0.06, 2.28, COLLAR_PASS_H - 0.10))
        add_box(bm_steel, (xd - side * 0.25, py_pk, z0 + 1.15), (0.04, 2.40, 0.10))
        add_box(bm_led, (xd - side * 0.25, py_pk, z1 + 0.04), (0.04, 2.10, 0.06))

        # Smooth gentle 7% interior steel ramp connecting concourse (`Z=0.640` at `|X|=13.45`) to collar (`Z=0.760` at `|X|=15.05`)!
        rx0 = side * COLLAR_RAMP_X0
        rx1 = side * COLLAR_RAMP_X1
        ry0, ry1 = cy - COLLAR_PASS_W * 0.5 - 0.12, cy + COLLAR_PASS_W * 0.5 + 0.12
        v_b00 = bm_floor.verts.new(Vector((rx0, ry0, 0.40)))
        v_b10 = bm_floor.verts.new(Vector((rx1, ry0, 0.40)))
        v_b11 = bm_floor.verts.new(Vector((rx1, ry1, 0.40)))
        v_b01 = bm_floor.verts.new(Vector((rx0, ry1, 0.40)))
        v_t00 = bm_floor.verts.new(Vector((rx0, ry0, CONCOURSE_Z)))
        v_t10 = bm_floor.verts.new(Vector((rx1, ry0, COLLAR_FLOOR_Z)))
        v_t11 = bm_floor.verts.new(Vector((rx1, ry1, COLLAR_FLOOR_Z)))
        v_t01 = bm_floor.verts.new(Vector((rx0, ry1, CONCOURSE_Z)))
        if side > 0:
            bm_floor.faces.new((v_t00, v_t10, v_t11, v_t01))
            bm_floor.faces.new((v_b00, v_b01, v_b11, v_b10))
            bm_floor.faces.new((v_b00, v_b10, v_t10, v_t00))
            bm_floor.faces.new((v_b11, v_b01, v_t01, v_t11))
            bm_floor.faces.new((v_b00, v_t00, v_t01, v_b01))
            bm_floor.faces.new((v_b10, v_b11, v_t11, v_t10))
        else:
            bm_floor.faces.new((v_t00, v_t01, v_t11, v_t10))
            bm_floor.faces.new((v_b00, v_b10, v_b11, v_b01))
            bm_floor.faces.new((v_b00, v_t00, v_t10, v_b10))
            bm_floor.faces.new((v_b11, v_t11, v_t01, v_b01))
            bm_floor.faces.new((v_b00, v_b01, v_t01, v_t00))
            bm_floor.faces.new((v_b10, v_t10, v_t11, v_b11))

    add_docking_collar(-1, COLLAR_Y, active=True)
    add_docking_collar(+1, COLLAR_Y, active=True)
    add_docking_collar(-1, COLLAR_Y_NORTH, active=False)
    add_docking_collar(+1, COLLAR_Y_NORTH, active=False)

    # =========================================================================
    # A2. THIRD ACTIVE PRESSURIZED DOCKING COLLAR ON SOUTH (`-Y`, X = +0.200 m)
    #     Covered Boarding Pier mating directly to 5x `lunar_tube` (yaw=90) -> Domed Pad 0!
    #     100% enclosed dark-steel cylinder (`R_sleeve=2.20 / R_flange=2.30 / R_pocket=2.02 /
    #     R_bore=1.72`), mating face `Y = -9.820 m`, tube tip `Y = -9.770 m`, flat deck Z=0.760 m,
    #     interactive `south_boarding_collar_door` at `Y = -7.350 m`, smooth 8% steel ramp down to 0.640 m!
    # =========================================================================
    cx_s = ENTRY_X
    y_face_s = SOUTH_COLLAR_Y                        # -9.820 exact mating face
    y_cuff_out_s = y_face_s - 0.360                  # -10.180 (wraps 0.41 m over tube tip!)
    y_stop_s = y_face_s + 0.050                      # -9.770 exact tube tip stop (PRESS_M=0.05)
    y_cuff_in_s = -7.550                             # Deep inside sloped dome hull (100% dark steel outside!)
    y_mid_out_s = 0.5 * (y_cuff_out_s + y_stop_s)
    len_out_s = abs(y_cuff_out_s - y_stop_s)
    y_mid_in_s = 0.5 * (y_stop_s + y_cuff_in_s)
    len_in_s = abs(y_stop_s - y_cuff_in_s)

    # 1. Grounded armored pedestal cradle beneath entire South boarding collar (`Y = -10.02..-7.55`, Z=0..0.76)
    y_ped_mid_s = 0.5 * (y_cuff_in_s + (y_face_s - 0.20))
    y_ped_len_s = abs((y_face_s - 0.20) - y_cuff_in_s)
    add_box(bm_rib, (cx_s, y_ped_mid_s, 0.380), (3.20, y_ped_len_s, 0.760))
    add_box(bm_steel, (cx_s, y_ped_mid_s, 0.060), (3.56, y_ped_len_s + 0.16, 0.120))

    # 2. Outer dark-steel cylindrical cuff (`R_pocket=2.02..R_sleeve=2.20`) & continuous hull-penetrating barrel
    add_ring_tube(
        bm_rib, Vector((cx_s, y_mid_out_s, COLLAR_Z_CENTER)), Vector((0.0, 1.0, 0.0)),
        COLLAR_R_POCKET, COLLAR_R_SLEEVE + 0.08, len_out_s, segs=32,
    )
    add_ring_tube(
        bm_rib, Vector((cx_s, y_mid_in_s, COLLAR_Z_CENTER)), Vector((0.0, 1.0, 0.0)),
        COLLAR_R_BORE + 0.24, COLLAR_R_SLEEVE + 0.08, len_in_s, segs=32,
    )
    add_ring_tube(
        bm_rib, Vector((cx_s, y_face_s - 0.14, COLLAR_Z_CENTER)), Vector((0.0, 1.0, 0.0)),
        COLLAR_R_POCKET, COLLAR_R_FLANGE, 0.44, segs=32,
    )
    # 6 bolted clamping lugs + 6 segmented warm amber LED docking arc bars around South collar rim!
    for k in range(6):
        ang = math.radians(k * 60.0 + 30.0)
        lx = cx_s + (COLLAR_R_FLANGE - 0.04) * math.cos(ang)
        lz = COLLAR_Z_CENTER + (COLLAR_R_FLANGE - 0.04) * math.sin(ang)
        if lz >= 0.42:
            rot_y = Matrix.Rotation(-ang, 4, "Y")
            add_box(bm_rib, (lx, y_face_s - 0.16, lz), (0.36, 0.58, 0.36), rot=rot_y)
            add_box(bm_steel, (lx, y_cuff_out_s - 0.02, lz), (0.16, 0.08, 0.16), rot=rot_y)
        ang_led = math.radians(k * 60.0)
        lx_l = cx_s + (COLLAR_R_POCKET + 0.11) * math.cos(ang_led)
        lz_l = COLLAR_Z_CENTER + (COLLAR_R_POCKET + 0.11) * math.sin(ang_led)
        if lz_l >= 0.62:
            rot_l = Matrix.Rotation(-ang_led, 4, "Y")
            add_box(bm_led, (lx_l, y_cuff_out_s + 0.02, lz_l), (0.11, 0.07, 0.92), rot=rot_l)

    # Dark carbon-black pressure gasket ring seated at exact tube tip stop (`Y = -9.770`)
    add_ring_tube(
        bm_haz_b, Vector((cx_s, y_stop_s, COLLAR_Z_CENTER)), Vector((0.0, 1.0, 0.0)),
        COLLAR_R_BORE, COLLAR_R_POCKET + 0.01, 0.16, segs=32,
    )

    # 3. Open walk-through South Boarding Gallery (`Y = -9.80 .. -7.15`, flat deck Z = 0.760 m!)
    z0_s, z1_s = COLLAR_FLOOR_Z, COLLAR_FLOOR_Z + COLLAR_PASS_H
    y_vs_out, y_vs_in = -9.800, SOUTH_RAMP_Y1
    vy_mid_s = 0.5 * (y_vs_out + y_vs_in)
    v_len_s = abs(y_vs_in - y_vs_out)

    add_box(bm_rib, (cx_s, vy_mid_s, 0.560), (2.86, v_len_s, 0.360))
    add_box(bm_floor, (cx_s, vy_mid_s, COLLAR_FLOOR_Z - 0.10), (COLLAR_PASS_W + 0.24, v_len_s + 0.08, 0.20))
    add_box(bm_steel, (cx_s, SOUTH_COLLAR_DOOR_Y, COLLAR_FLOOR_Z - 0.004), (COLLAR_PASS_W, 0.34, 0.016))

    # Slim pressurized cream interior collar liner strictly INSIDE the dark-steel cylinder (`R <= 2.09 < 2.20 m`)!
    y_lin_out, y_lin_in = -9.760, -7.450
    y_lin_mid = 0.5 * (y_lin_out + y_lin_in)
    y_lin_len = abs(y_lin_in - y_lin_out)
    for xs in (-1.0, 1.0):
        wx_s = cx_s + xs * (COLLAR_PASS_W * 0.5 + 0.04)
        add_box(bm_in_wall, (wx_s, y_lin_mid, 0.5 * (z0_s + 0.04 + z1_s)), (0.08, y_lin_len, COLLAR_PASS_H - 0.04))
        add_box(bm_led, (cx_s + xs * (COLLAR_PASS_W * 0.5 - 0.06), y_lin_mid, COLLAR_FLOOR_Z + 0.03), (0.04, y_lin_len - 0.10, 0.04))
        add_box(bm_steel, (cx_s + xs * (COLLAR_PASS_W * 0.5 - 0.05), y_lin_mid, COLLAR_FLOOR_Z + 0.96), (0.04, y_lin_len - 0.24, 0.04))
    add_box(bm_in_wall, (cx_s, y_lin_mid, z1_s + 0.10), (COLLAR_PASS_W + 0.16, y_lin_len, 0.20))
    add_box(bm_in_led, (cx_s, y_lin_mid, z1_s - 0.02), (0.36, y_lin_len - 0.20, 0.04))

    # Yellow/black industrial boarding collar frame & enclosed interior pocket bulkhead at `Y = SOUTH_COLLAR_DOOR_Y`!
    for k in range(7):
        zz = z0_s + 0.16 + k * 0.31
        mat_bm = bm_haz_y if (k % 2 == 0) else bm_haz_b
        for xs in (-1.0, 1.0):
            add_box(mat_bm, (cx_s + xs * (COLLAR_PASS_W * 0.5 + 0.06), SOUTH_COLLAR_DOOR_Y + 0.18, zz), (0.12, 0.14, 0.29))
    # Armored titanium + cream pocket bulkhead housing east of `south_boarding_collar_door` (slides +2.32 m along +X!)
    px_pk_s = cx_s + COLLAR_PASS_W * 0.5 + 1.32
    add_box(bm_rib, (px_pk_s, SOUTH_COLLAR_DOOR_Y, 0.5 * (z0_s + z1_s) + 0.06), (2.56, 0.42, COLLAR_PASS_H + 0.34))
    add_box(bm_in_wall, (px_pk_s, SOUTH_COLLAR_DOOR_Y + 0.20, 0.5 * (z0_s + z1_s) + 0.06), (2.28, 0.06, COLLAR_PASS_H - 0.10))
    add_box(bm_steel, (px_pk_s, SOUTH_COLLAR_DOOR_Y + 0.23, z0_s + 1.15), (2.36, 0.04, 0.10))
    add_box(bm_led, (px_pk_s, SOUTH_COLLAR_DOOR_Y + 0.23, z1_s + 0.04), (2.10, 0.04, 0.06))
    # Matching left jamb cheek & header lintel on concourse side of South Boarding Portal
    add_box(bm_rib, (cx_s - COLLAR_PASS_W * 0.5 - 0.42, SOUTH_COLLAR_DOOR_Y, 0.5 * (z0_s + z1_s) + 0.06), (0.76, 0.42, COLLAR_PASS_H + 0.34))
    add_box(bm_rib, (cx_s + 0.45, SOUTH_COLLAR_DOOR_Y, z1_s + 0.18), (4.60, 0.42, 0.38))
    add_box(bm_led, (cx_s, SOUTH_COLLAR_DOOR_Y + 0.23, z1_s + 0.10), (COLLAR_PASS_W * 0.88, 0.04, 0.06))

    # 4. Smooth gentle 8% interior steel ramp connecting South collar (`Z=0.760` at `Y=-7.15`) to concourse (`Z=0.640` at `Y=-5.65`)!
    sx0 = cx_s - COLLAR_PASS_W * 0.5 - 0.12
    sx1 = cx_s + COLLAR_PASS_W * 0.5 + 0.12
    sy_lo, sy_hi = SOUTH_RAMP_Y1, SOUTH_RAMP_Y0
    sb00 = bm_floor.verts.new(Vector((sx0, sy_lo, 0.40)))
    sb10 = bm_floor.verts.new(Vector((sx1, sy_lo, 0.40)))
    sb11 = bm_floor.verts.new(Vector((sx1, sy_hi, 0.40)))
    sb01 = bm_floor.verts.new(Vector((sx0, sy_hi, 0.40)))
    st00 = bm_floor.verts.new(Vector((sx0, sy_lo, COLLAR_FLOOR_Z)))
    st10 = bm_floor.verts.new(Vector((sx1, sy_lo, COLLAR_FLOOR_Z)))
    st11 = bm_floor.verts.new(Vector((sx1, sy_hi, CONCOURSE_Z)))
    st01 = bm_floor.verts.new(Vector((sx0, sy_hi, CONCOURSE_Z)))
    bm_floor.faces.new((st00, st10, st11, st01))
    bm_floor.faces.new((sb00, sb01, sb11, sb10))
    bm_floor.faces.new((sb00, sb10, st10, st00))
    bm_floor.faces.new((sb11, sb01, st01, st11))
    bm_floor.faces.new((sb00, st00, st01, sb01))
    bm_floor.faces.new((sb10, sb11, st11, st10))

    # =========================================================================
    # B. SHOWCASE NORTH (`+Y`) 2-DOOR PRESSURIZED EVA SURFACE AIRLOCK (SAS)
    #    Centered at X = +0.200 m, Z_floor = 0.640 m, opening onto the sunlit lunar regolith!
    #    `pad_airlock_inner` (`Y = +6.90`) -> 2.50 m grated EVA SAS -> `pad_airlock_outer` (`Y = +9.40`) -> 4 steps!
    # =========================================================================
    cx_a = ENTRY_X
    y_out = ENTRY_OUTER_Y + 0.34   # +9.740 North exterior bezel face (+Y)
    y_in = ENTRY_INNER_Y           # +6.900 Inner concourse bulkhead

    # Solid grounded foundation block beneath North EVA SAS chamber (Z = 0.000 .. CONCOURSE_Z)
    add_box(bm_rib, (cx_a, 0.5 * (y_out + y_in), CONCOURSE_Z * 0.5), (4.40, abs(y_out - y_in), CONCOURSE_Z))
    # Left & right thick armored barrel-cheek walls enclosing the North EVA SAS chamber
    for sx in (-1.0, 1.0):
        wx = cx_a + sx * 1.80
        add_box(bm_rib, (wx, 0.5 * (y_out + y_in), 1.95), (0.80, abs(y_out - y_in), 2.85))
        for yr in (9.60, 8.85, 8.10):
            add_box(bm_rib, (cx_a + sx * 2.22, yr, 1.85), (0.18, 0.24, 2.75))
    # Smooth continuous 12-segment vaulted barrel armor hood over the North EVA SAS chamber
    hood_secs = []
    for y_h in (y_in - 0.04, y_out + 0.04):
        ring_h = []
        n_ha = 12
        for k in range(n_ha + 1):
            ang = math.pi * (1.0 - k / float(n_ha))
            ring_h.append(Vector((cx_a + 2.26 * math.cos(ang), y_h, 2.98 + 1.24 * math.sin(ang))))
        for k in range(n_ha + 1):
            ang = math.pi * (k / float(n_ha))
            ring_h.append(Vector((cx_a + 1.56 * math.cos(ang), y_h, 2.96 + 0.44 * math.sin(ang))))
        hood_secs.append(ring_h)
    sj.sweep(bm_rib, hood_secs, loop=False, closed=True, cap=True)

    # =========================================================================
    # B2. SHOWCASE 2-DOOR PRESSURIZED EVA AIRLOCK CHAMBER (SAS) INTERIOR
    #     (`X in [-1.20, +1.60]`, `Y in [+6.90, +9.40]`, `Z in [0.640, 3.060]`)
    #     Grated dust-trap floor, recessed EVA suit lockers, O2 equalization manifold,
    #     glowing cyan/amber pressure cycle display & overhead decontamination air-shower ring!
    # =========================================================================
    y_sas_mid = 0.5 * (ENTRY_OUTER_Y + y_in)  # +8.150
    sas_len = abs(ENTRY_OUTER_Y - y_in)       # 2.500 m

    add_box(bm_floor, (cx_a, y_sas_mid, CONCOURSE_Z - 0.06), (2.80, sas_len + 0.80, 0.12))
    add_box(bm_in_wall, (cx_a, y_sas_mid, 3.12), (2.88, sas_len + 0.10, 0.14))
    add_box(bm_in_led, (cx_a, y_sas_mid, 3.03), (0.95, 1.60, 0.04))
    for sx in (-1.0, 1.0):
        add_box(bm_in_wall, (cx_a + sx * 1.38, y_sas_mid, 1.88), (0.08, sas_len, 2.48))

    # 1. Grated Lunar-Dust Trap Floor Deck (`X in [-0.72, +1.12]`, `Y in [+7.18, +9.12]`, flush 5 mm anti-slip steel bars!)
    add_box(bm_haz_b, (cx_a, y_sas_mid, CONCOURSE_Z + 0.002), (1.88, 1.94, 0.005))
    for k in range(13):
        yg = 7.25 + k * 0.15
        add_box(bm_steel, (cx_a, yg, CONCOURSE_Z + 0.006), (1.76, 0.045, 0.006))
    for sx in (-1.0, 1.0):
        add_box(bm_haz_y, (cx_a + sx * 0.96, y_sas_mid, CONCOURSE_Z + 0.005), (0.06, 1.94, 0.006))
        add_box(bm_led, (cx_a + sx * 1.06, y_sas_mid, CONCOURSE_Z + 0.025), (0.04, 1.88, 0.035))

    # 2. Twin TRUE Hollow Recessed EVA Suit Lockers on West SAS Wall (`X = -1.18..-0.94`, `Y = +8.72` & `+7.88`, clear of East swing!)
    for ly in (8.72, 7.88):
        # 4-sided hollow dark-titanium locker frame + rear cream backplate at X=-1.16 -> TRUE 0.20 m open illuminated alcove!
        add_box(bm_in_wall, (-1.16, ly, CONCOURSE_Z + 1.08), (0.04, 0.66, 2.02))
        for sy_l in (-1.0, 1.0):
            add_box(bm_rib, (-1.06, ly + sy_l * 0.35, CONCOURSE_Z + 1.08), (0.24, 0.08, 2.16))
        add_box(bm_rib, (-1.06, ly, CONCOURSE_Z + 0.05), (0.24, 0.78, 0.10))
        add_box(bm_rib, (-1.06, ly, CONCOURSE_Z + 2.11), (0.24, 0.78, 0.10))
        # Upper helmet stowage shelf + white pressurized EVA helmet dome + gleaming gold-MLI sun visor!
        add_box(bm_steel, (-1.04, ly, CONCOURSE_Z + 1.62), (0.18, 0.62, 0.035))
        add_cylinder_segment(bm_in_wall, Vector((-1.03, ly, CONCOURSE_Z + 1.64)), Vector((-1.03, ly, CONCOURSE_Z + 1.88)), 0.11, 0.095, segs=12)
        add_box(bm_sas_mli, (-0.94, ly, CONCOURSE_Z + 1.77), (0.05, 0.15, 0.11))  # Gold-reflective EVA sun visor!
        # Visibly stowed PLSS life-support backpack + dark harness straps + titanium boot cradle inside open alcove!
        add_box(bm_steel, (-1.06, ly, CONCOURSE_Z + 1.08), (0.12, 0.38, 0.56))
        add_box(bm_sas_mli, (-0.99, ly, CONCOURSE_Z + 1.10), (0.035, 0.24, 0.34))
        for sy_s in (-0.11, 0.11):
            add_box(bm_haz_b, (-0.98, ly + sy_s, CONCOURSE_Z + 1.08), (0.025, 0.04, 0.54))
        add_box(bm_rib, (-1.04, ly, CONCOURSE_Z + 0.20), (0.18, 0.54, 0.12))
        add_box(bm_led, (-0.97, ly, CONCOURSE_Z + 2.04), (0.03, 0.54, 0.03))

    # 3. O2 / N2 Equalization Pipe Manifold & Valve Assembly (West Wall + High East Wall strictly above door swing!)
    for py_r in (9.18, 7.30):
        add_cylinder_segment(bm_steel, Vector((-1.10, py_r, CONCOURSE_Z + 0.12)), Vector((-1.10, py_r, 2.86)), 0.048, 0.048, segs=10)
        add_cylinder_segment(bm_sas_mli, Vector((-1.10, py_r, 1.55)), Vector((-1.10, py_r, 1.95)), 0.062, 0.062, segs=10)
    add_cylinder_segment(bm_steel, Vector((-1.10, 7.25, 2.74)), Vector((-1.10, 9.20, 2.74)), 0.050, 0.050, segs=10)
    add_cylinder_segment(bm_steel, Vector(( 1.50, 7.25, 2.74)), Vector(( 1.50, 9.20, 2.74)), 0.050, 0.050, segs=10)
    # Compact O2 pressure equalization manifold block + service panel + purge handwheel at (-1.06, +7.24, 1.20)
    add_box(bm_rib, (-1.08, 7.24, CONCOURSE_Z + 0.56), (0.18, 0.44, 0.68))
    add_box(bm_sas_serv, (-0.98, 7.24, CONCOURSE_Z + 0.56), (0.04, 0.36, 0.54))
    add_ring_tube(bm_haz_y, Vector((-0.93, 7.24, CONCOURSE_Z + 0.56)), Vector((1.0, 0.0, 0.0)), 0.09, 0.12, 0.025, segs=12)

    # 4. Glowing Cyan/Amber Pressure Cycle Telemetry Display (`control_screen`, role=20!)
    # Mounted cleanly on West SAS wall beside inner door (`X = -1.04, Y = +7.24, Z = 1.88 m`, facing +X!)
    add_box(bm_rib, (-1.08, 7.24, CONCOURSE_Z + 1.24), (0.12, 0.54, 0.40))
    add_box(bm_led, (-1.01, 7.24, CONCOURSE_Z + 1.46), (0.03, 0.46, 0.035))
    add_uv_quad(
        bm_sas_tel,
        Vector((-1.01, 7.01, CONCOURSE_Z + 1.08)),
        Vector((-1.01, 7.47, CONCOURSE_Z + 1.08)),
        Vector((-1.01, 7.47, CONCOURSE_Z + 1.40)),
        Vector((-1.01, 7.01, CONCOURSE_Z + 1.40)),
    )
    # Mirror pressurized SAS cycle status monitor on interior concourse bulkhead cheek (`X = -1.28, Y = +6.68`, facing -Y!)
    add_box(bm_rib, (-1.28, y_in - 0.22, CONCOURSE_Z + 1.38), (0.54, 0.10, 0.40))
    add_uv_quad(
        bm_sas_tel,
        Vector((-1.51, y_in - 0.28, CONCOURSE_Z + 1.22)),
        Vector((-1.05, y_in - 0.28, CONCOURSE_Z + 1.22)),
        Vector((-1.05, y_in - 0.28, CONCOURSE_Z + 1.54)),
        Vector((-1.51, y_in - 0.28, CONCOURSE_Z + 1.54)),
    )

    # 5. Overhead Pressurized Air-Shower Decontamination Ring (`Z = 2.97 m`, >= 2.30 m clear headroom!)
    as_z = 2.97
    for sx in (-1.0, 1.0):
        add_box(bm_rib, (cx_a + sx * 0.78, y_sas_mid, as_z), (0.14, 1.92, 0.10))
        add_box(bm_in_led, (cx_a + sx * 0.78, y_sas_mid, as_z - 0.055), (0.06, 1.78, 0.02))
        for k in range(4):
            yn = 7.45 + k * 0.46
            add_cylinder_segment(bm_steel, Vector((cx_a + sx * 0.72, yn, as_z - 0.02)), Vector((cx_a + sx * 0.64, yn, as_z - 0.07)), 0.032, 0.022, segs=8)
    for sy in (-1.0, 1.0):
        add_box(bm_rib, (cx_a, y_sas_mid + sy * 0.90, as_z), (1.70, 0.14, 0.10))
        add_box(bm_led, (cx_a, y_sas_mid + sy * 0.90, as_z - 0.055), (1.42, 0.05, 0.02))

    # Brushed steel handrail along East SAS wall (tucked strictly flush at X = +1.48 behind open outer door leaf!)
    add_box(bm_steel, (cx_a + 1.28, y_sas_mid, CONCOURSE_Z + 0.96), (0.04, 1.80, 0.04))

    # North `+Y` Outer EVA Airlock Portal Jambs, Threshold, Industrial Yellow/Black Hazard Frame & Vertical Amber LEDs!
    for sx in (-1.0, 1.0):
        add_box(bm_rib, (cx_a + sx * 1.24, ENTRY_OUTER_Y + 0.14, 1.79), (0.32, 0.44, 2.34))
        for k in range(8):
            zz = CONCOURSE_Z + 0.15 + k * 0.285
            mat_bm = bm_haz_y if (k % 2 == 0) else bm_haz_b
            add_box(mat_bm, (cx_a + sx * 1.26, y_out + 0.04, zz), (0.26, 0.09, 0.27))
        add_box(bm_rib, (cx_a + sx * 1.72, y_out + 0.04, 1.82), (0.28, 0.14, 2.02))
        add_box(bm_led, (cx_a + sx * 1.72, y_out + 0.09, 1.82), (0.14, 0.06, 1.84))
    add_box(bm_rib, (cx_a, ENTRY_OUTER_Y + 0.14, CONCOURSE_Z + DOOR_HEIGHT_M + 0.16), (2.82, 0.44, 0.32))
    for k in range(9):
        xx = cx_a - 1.12 + k * 0.28
        mat_bm = bm_haz_y if (k % 2 == 0) else bm_haz_b
        add_box(mat_bm, (xx, y_out + 0.04, CONCOURSE_Z + DOOR_HEIGHT_M + 0.14), (0.26, 0.09, 0.24))

    # Brushed steel North EVA airlock threshold plates (outer & inner)
    add_box(bm_steel, (cx_a, ENTRY_OUTER_Y, CONCOURSE_Z - 0.003), (ENTRY_W, 0.34, 0.016))
    add_box(bm_steel, (cx_a, ENTRY_INNER_Y, CONCOURSE_Z - 0.003), (ENTRY_W, 0.34, 0.016))

    # Inner Airlock Bulkhead Wall (`Y = ENTRY_INNER_Y = +6.90`) with enclosed pocket for `pad_airlock_inner` sliding +2.20 m along +X!
    add_box(bm_in_wall, (cx_a - 1.50, y_in, 1.88), (0.84, 0.34, 2.48))
    add_box(bm_in_wall, (cx_a + 2.38, y_in, 1.88), (2.60, 0.34, 2.48))  # Enclosed sliding door pocket!
    add_box(bm_in_wall, (cx_a + 0.45, y_in, CONCOURSE_Z + DOOR_HEIGHT_M + 0.28), (4.80, 0.36, 0.56))
    add_box(bm_rib, (cx_a, y_in, CONCOURSE_Z + DOOR_HEIGHT_M + 0.05), (ENTRY_W + 0.24, 0.38, 0.10))
    add_box(bm_led, (cx_a, y_in - 0.19, CONCOURSE_Z + DOOR_HEIGHT_M + 0.14), (ENTRY_W * 0.85, 0.04, 0.06))

    # 4 Crisp Armored North EVA Surface Steps (`4 x 0.160 m = 0.640 m`, each `<= 0.165 m`!) + Apron + Amber LED Strip!
    # Top landing: Y in [+9.40, +9.78], Z = 0.640; Steps 1..4 descending north from +9.78 to +11.30 (strictly < +11.456!)
    add_box(bm_floor, (cx_a, 9.59, 0.320), (3.80, 0.42, 0.640))
    for st in range(4):
        z_top = CONCOURSE_Z - (st + 1) * 0.160
        if z_top < 0.02:
            continue
        y_back = ENTRY_STEP_Y_TOP + st * 0.380
        y_front = ENTRY_STEP_Y_TOP + (st + 1) * 0.380
        w_st = 3.80 + st * 0.36
        add_box(bm_rib, (cx_a, 0.5 * (y_back + y_front), 0.5 * z_top), (w_st, 0.39, z_top))
        add_box(bm_steel, (cx_a, y_front - 0.03, z_top - 0.015), (w_st - 0.16, 0.06, 0.03))
    add_box(bm_rib, (cx_a, ENTRY_STEP_Y_OUT - 0.19, 0.080), (4.88, 0.38, 0.160))
    add_box(bm_led, (cx_a, ENTRY_STEP_Y_OUT + 0.01, 0.095), (3.40, 0.05, 0.055))

    # =========================================================================
    # D. FIVE INTERACTIVE `CITYDOR1` ARMORED DOORS via `interactive_doors.py`
    # =========================================================================
    door_records = []

    def export_vault_door(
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
        sky_vis: float = 0.75,
        warm_lamp: float = 0.40,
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
            # Heavy armored perimeter door frame with inset thick planar viewport (`arch_glass`)!
            stile_w = 0.34
            bot_h = 0.92
            top_h = 0.28
            # Left & right armored stiles
            add_box(bm_d_rib, Vector((p0.x, p0.y, z_bot + 0.5 * h)) + u * (stile_w * 0.5), (stile_w, thick, h - 0.02), rot=rot)
            add_box(bm_d_rib, Vector((p1.x, p1.y, z_bot + 0.5 * h)) - u * (stile_w * 0.5), (stile_w, thick, h - 0.02), rot=rot)
            # Bottom armored kick-plate & top lintel rail
            add_box(bm_d_rib, Vector((mid_xy.x, mid_xy.y, z_bot + bot_h * 0.5 + 0.01)), (w - 2 * stile_w + 0.02, thick, bot_h), rot=rot)
            add_box(bm_d_rib, Vector((mid_xy.x, mid_xy.y, z_top - top_h * 0.5 - 0.01)), (w - 2 * stile_w + 0.02, thick, top_h), rot=rot)
            # Subtle industrial safety stripe across lower door kick-panel
            add_box(bm_d_hy, Vector((mid_xy.x, mid_xy.y, z_bot + 0.22)) + n * (thick * 0.5 + 0.008), (w - 0.26, 0.016, 0.10), rot=rot)
            add_box(bm_d_hy, Vector((mid_xy.x, mid_xy.y, z_bot + 0.22)) - n * (thick * 0.5 + 0.008), (w - 0.26, 0.016, 0.10), rot=rot)
            # Strictly planar inset observation glass pane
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
            # Iconic solid bolted titanium pressure vault hatch (`b2_terminal-clean.png`!)
            add_box(bm_d_rib, Vector((mid_xy.x, mid_xy.y, z_bot + 0.5 * h)), (w - 0.02, thick, h - 0.02), rot=rot)
            # Recessed beveled armor reinforcement ribs forming crisp cross-bracing
            add_box(bm_d_st, Vector((mid_xy.x, mid_xy.y, z_bot + 0.5 * h)) + n * (thick * 0.5 + 0.018), (w - 0.24, 0.036, 0.12), rot=rot)
            add_box(bm_d_st, Vector((mid_xy.x, mid_xy.y, z_bot + 0.5 * h)) + n * (thick * 0.5 + 0.018), (0.12, 0.036, h - 0.26), rot=rot)
            # Perimeter beveled pressure seal band
            for zs in (z_bot + 0.14, z_top - 0.14):
                add_box(bm_d_hb, Vector((mid_xy.x, mid_xy.y, zs)) + n * (thick * 0.5 + 0.012), (w - 0.12, 0.024, 0.10), rot=rot)

        # Central submarine/lunar pressure locking wheel on `pad_airlock_outer` (`b2_terminal-clean.png`!)
        if has_wheel:
            wc = Vector((mid_xy.x, mid_xy.y, z_bot + DOOR_HANDLE_H + 0.12))
            for s_n in (-1.0, 1.0):
                p_hub = wc + n * (s_n * (thick * 0.5 + 0.06))
                add_cylinder_segment(bm_d_st, wc + n * (s_n * thick * 0.45), p_hub + n * (s_n * 0.04), 0.12, 0.10, segs=12)
                add_ring_tube(bm_d_st, p_hub, n, 0.26, 0.34, 0.05, segs=16)
                for sp in range(4):
                    ang = sp * math.pi * 0.5 + math.pi * 0.25
                    d_sp = u * math.cos(ang) + Z_AXIS * math.sin(ang)
                    add_cylinder_segment(bm_d_st, p_hub, p_hub + d_sp * 0.29, 0.024, 0.024, segs=8)

        # Brushed stainless vertical ergonomic pull handles on BOTH faces at 1.05 m adult height!
        hp = Vector((p0.x, p0.y, z_bot + DOOR_HANDLE_H)) + u * 0.18
        for s_n in (-1.0, 1.0):
            off = n * (s_n * (thick * 0.5 + 0.055))
            add_box(bm_d_st, hp + off, (0.026, 0.026, 0.52), rot=rot)
            for dz in (-0.20, 0.20):
                add_box(bm_d_st, hp + n * (s_n * (thick * 0.5 + 0.026)) + Z_AXIS * dz, (0.022, 0.056, 0.022), rot=rot)

        for bd in (bm_d_rib, bm_d_st, bm_d_hy, bm_d_hb):
            bmesh.ops.recalc_face_normals(bd, faces=bd.faces)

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
        rec = {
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
        }
        door_records.append(rec)

    # 1. `pad_airlock_outer`: Hinged heavy bolted vault hatch at North EVA SAS (`Y = +9.40, X in [-0.88, +1.28]`)
    #    Pivot at east jamb (+1.28, +9.40, 0.64), swings +90 deg INWARD along east SAS wall (`Y = +9.40 -> +7.24`)!
    export_vault_door(
        "pad_airlock_outer",
        p0=Vector((ENTRY_X - ENTRY_W * 0.5, ENTRY_OUTER_Y, 0.0)),
        p1=Vector((ENTRY_X + ENTRY_W * 0.5, ENTRY_OUTER_Y, 0.0)),
        z_bot=CONCOURSE_Z,
        z_top=CONCOURSE_Z + DOOR_HEIGHT_M,
        out_n=Vector((0.0, 1.0, 0.0)),
        kind="hinged",
        pivot=Vector((ENTRY_X + ENTRY_W * 0.5, ENTRY_OUTER_Y, CONCOURSE_Z)),
        closed_yaw_rad=math.pi,
        swing_deg=90.0,
        has_wheel=True,
        has_glass=False,
        sky_vis=0.90,
        warm_lamp=0.25,
    )

    # 2. `pad_airlock_inner`: Sliding armored glass-panel bulkhead door at North EVA SAS (`Y = +6.90`), slides +2.20 m along +X!
    export_vault_door(
        "pad_airlock_inner",
        p0=Vector((ENTRY_X - ENTRY_W * 0.5, ENTRY_INNER_Y, 0.0)),
        p1=Vector((ENTRY_X + ENTRY_W * 0.5, ENTRY_INNER_Y, 0.0)),
        z_bot=CONCOURSE_Z,
        z_top=CONCOURSE_Z + DOOR_HEIGHT_M,
        out_n=Vector((0.0, 1.0, 0.0)),
        kind="sliding",
        pivot=Vector((ENTRY_X - ENTRY_W * 0.5, ENTRY_INNER_Y, CONCOURSE_Z)),
        closed_yaw_rad=0.0,
        slide_vec=(2.20, 0.0, 0.0),
        has_wheel=False,
        has_glass=True,
        sky_vis=0.35,
        warm_lamp=0.82,
    )

    # 3. `south_boarding_collar_door`: Sliding armored blast door at South Boarding Pier (`Y = -7.35`), slides +2.32 m along +X!
    export_vault_door(
        "south_boarding_collar_door",
        p0=Vector((ENTRY_X - COLLAR_PASS_W * 0.5, SOUTH_COLLAR_DOOR_Y, 0.0)),
        p1=Vector((ENTRY_X + COLLAR_PASS_W * 0.5, SOUTH_COLLAR_DOOR_Y, 0.0)),
        z_bot=COLLAR_FLOOR_Z,
        z_top=COLLAR_FLOOR_Z + DOOR_HEIGHT_M,
        out_n=Vector((0.0, -1.0, 0.0)),
        kind="sliding",
        pivot=Vector((ENTRY_X - COLLAR_PASS_W * 0.5, SOUTH_COLLAR_DOOR_Y, COLLAR_FLOOR_Z)),
        closed_yaw_rad=0.0,
        slide_vec=(2.32, 0.0, 0.0),
        has_wheel=False,
        has_glass=True,
        sky_vis=0.22,
        warm_lamp=0.88,
    )

    # 4. `west_collar_door`: Sliding armored blast door at X = -15.35, Y in [-5.71, -3.45], slides +2.32 m along +Y!
    export_vault_door(
        "west_collar_door",
        p0=Vector((-COLLAR_DOOR_X, COLLAR_Y - COLLAR_PASS_W * 0.5, 0.0)),
        p1=Vector((-COLLAR_DOOR_X, COLLAR_Y + COLLAR_PASS_W * 0.5, 0.0)),
        z_bot=COLLAR_FLOOR_Z,
        z_top=COLLAR_FLOOR_Z + DOOR_HEIGHT_M,
        out_n=Vector((-1.0, 0.0, 0.0)),
        kind="sliding",
        pivot=Vector((-COLLAR_DOOR_X, COLLAR_Y - COLLAR_PASS_W * 0.5, COLLAR_FLOOR_Z)),
        closed_yaw_rad=math.pi * 0.5,
        slide_vec=(0.0, 2.32, 0.0),
        has_wheel=False,
        has_glass=True,
        sky_vis=0.22,
        warm_lamp=0.88,
    )

    # 5. `east_collar_door`: Sliding armored blast door at X = +15.35, Y in [-5.71, -3.45], slides +2.32 m along +Y!
    export_vault_door(
        "east_collar_door",
        p0=Vector((COLLAR_DOOR_X, COLLAR_Y - COLLAR_PASS_W * 0.5, 0.0)),
        p1=Vector((COLLAR_DOOR_X, COLLAR_Y + COLLAR_PASS_W * 0.5, 0.0)),
        z_bot=COLLAR_FLOOR_Z,
        z_top=COLLAR_FLOOR_Z + DOOR_HEIGHT_M,
        out_n=Vector((1.0, 0.0, 0.0)),
        kind="sliding",
        pivot=Vector((COLLAR_DOOR_X, COLLAR_Y - COLLAR_PASS_W * 0.5, COLLAR_FLOOR_Z)),
        closed_yaw_rad=math.pi * 0.5,
        slide_vec=(0.0, 2.32, 0.0),
        has_wheel=False,
        has_glass=True,
        sky_vis=0.22,
        warm_lamp=0.88,
    )

    for b in (bm_rib, bm_steel, bm_haz_y, bm_haz_b, bm_led, bm_in_wall, bm_in_led, bm_floor, bm_glass, bm_sas_serv, bm_sas_mli):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    objs = [
        hst.link_mesh("collars_and_airlock_armor", bm_rib, mats["armor_rib"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("collars_and_airlock_steel", bm_steel, mats["satin_steel"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("airlock_hazard_yellow", bm_haz_y, mats["hazard_yellow"], smooth=False, uv_scale=0.50),
        hst.link_mesh("airlock_hazard_black", bm_haz_b, mats["hazard_black"], smooth=False, uv_scale=0.50),
        hst.link_mesh("collars_and_airlock_leds", bm_led, mats["amber_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("airlock_chamber_liner", bm_in_wall, mats["interior_wall"], smooth=False, uv_scale=0.35),
        hst.link_mesh("airlock_interior_leds", bm_in_led, mats["interior_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("collars_and_airlock_deck", bm_floor, mats["deck_floor"], smooth=False, uv_scale=0.40),
        hst.link_mesh("sas_service_panels", bm_sas_serv, mats["service"], smooth=False, uv_scale=1.0),
        hst.link_mesh("sas_cycle_displays", bm_sas_tel, mats["telemetry"], smooth=False, auto_uv=False),
        hst.link_mesh("sas_gold_mli", bm_sas_mli, mats["gold_mli"], smooth=True, sharp_deg=38.0, uv_scale=0.80),
    ]
    if len(bm_glass.faces) > 0:
        objs.append(hst.link_mesh("airlock_glass", bm_glass, mats["glass"], smooth=False, uv_scale=1.0))
    else:
        bm_glass.free()
    return objs, door_records


# ---------------------------------------------------------------------------
# Stage 4: Deep-Set Planar Pressurized Viewports (`arch_glass`, max_warp = 0.000 mm!)
#          + Heavy Beveled Armored Window Bezels
# ---------------------------------------------------------------------------
def build_pressurized_viewports(mats, apertures):
    bm_glass = bmesh.new()
    bm_frame = bmesh.new()
    bm_steel = bmesh.new()

    for ap_lo, ap_hi, z_lo, z_hi, tag in apertures:
        if not tag.startswith("win_"):
            continue
        # Subdivide wide curved viewports into 2 or 3 strictly planar chord bays with vertical armored mullions!
        arc_span = ap_hi - ap_lo
        n_bays = 3 if "upper" in tag else (2 if "wing" in tag else 1)

        # Build exact planar glass pane + deep armored outer shroud bezel for each bay
        for b in range(n_bays):
            a0 = ap_lo + arc_span * (b / float(n_bays))
            a1 = ap_lo + arc_span * ((b + 1) / float(n_bays))
            # Inset glass plane at mid-wall depth (`0.30 m` inside outer skin -> deep shadow reveal!)
            z_mid = 0.5 * (z_lo + z_hi)
            p_out0 = hull_point_outer(a0, z_mid)
            p_out1 = hull_point_outer(a1, z_mid)
            p_in0 = hull_point_inner(a0, z_mid)
            p_in1 = hull_point_inner(a1, z_mid)

            # Mid-wall horizontal baseline endpoints (strictly vertical planar rectangle -> warp == 0.0000 mm!)
            g0_xy = p_out0.lerp(p_in0, 0.48)
            g1_xy = p_out1.lerp(p_in1, 0.48)
            v0 = Vector((g0_xy.x, g0_xy.y, z_lo + 0.04))
            v1 = Vector((g1_xy.x, g1_xy.y, z_lo + 0.04))
            v2 = Vector((g1_xy.x, g1_xy.y, z_hi - 0.04))
            v3 = Vector((g0_xy.x, g0_xy.y, z_hi - 0.04))
            bm_glass.faces.new((
                bm_glass.verts.new(v0),
                bm_glass.verts.new(v1),
                bm_glass.verts.new(v2),
                bm_glass.verts.new(v3),
            ))

            # Beveled dark-titanium exterior armored window bezel frame (sill, header, mullions!)
            chord = Vector((p_out1.x - p_out0.x, p_out1.y - p_out0.y, 0.0))
            ln = chord.length
            if ln < 0.1:
                continue
            u = chord / ln
            out_n = Vector((u.y, -u.x, 0.0)).normalized()
            mid_out = 0.5 * (p_out0 + p_out1)
            if out_n.x * mid_out.x + out_n.y * mid_out.y < 0:
                out_n = -out_n
            rot = Matrix(((u.x, out_n.x, 0, 0), (u.y, out_n.y, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))

            # Outer armored sill & header shroud lips protruding cleanly 0.14 m proud of armor wall
            p_bot_m = 0.5 * (hull_point_outer(a0, z_lo) + hull_point_outer(a1, z_lo))
            p_top_m = 0.5 * (hull_point_outer(a0, z_hi) + hull_point_outer(a1, z_hi))
            add_box(bm_frame, p_bot_m + out_n * 0.04 - Z_AXIS * 0.06, (ln + 0.24, 0.42, 0.20), rot=rot)
            add_box(bm_frame, p_top_m + out_n * 0.04 + Z_AXIS * 0.06, (ln + 0.24, 0.42, 0.20), rot=rot)
            # Inner machined brushed steel window trim sill
            add_box(bm_steel, 0.5 * (v0 + v1) - out_n * 0.10 - Z_AXIS * 0.04, (ln + 0.06, 0.24, 0.07), rot=rot)
            # Vertical armored pressure mullions at bay edges
            for ang_m in (a0, a1):
                pm_o = hull_point_outer(ang_m, z_mid)
                add_box(bm_frame, pm_o - out_n * 0.12, (0.18, 0.52, (z_hi - z_lo) + 0.26), rot=rot)

    for b in (bm_glass, bm_frame, bm_steel):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)

    return [
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=1.0),
        hst.link_mesh("viewport_armor_frames", bm_frame, mats["armor_rib"], smooth=True, sharp_deg=35.0, uv_scale=0.50),
        hst.link_mesh("viewport_steel_sills", bm_steel, mats["satin_steel"], smooth=False, uv_scale=0.70),
    ]


# ---------------------------------------------------------------------------
# Stage 5: Walkable Pressurized Concourse Floor, Interior Cabin Liner Vault,
#          Flight-Control & Check-In Telemetry Consoles, Seating Benches,
#          Luggage/Cargo Bays, and Concentric Warm Ceiling LED Halos!
# ---------------------------------------------------------------------------
def build_interior_concourse_and_fixtures(mats, phis, z_prof_all, is_open):
    bm_floor = bmesh.new()
    bm_inlay = bmesh.new()
    bm_wall = bmesh.new()
    bm_rib = bmesh.new()
    bm_steel = bmesh.new()
    bm_oak = bmesh.new()
    bm_fab = bmesh.new()
    bm_serv = bmesh.new()
    bm_tel = bmesh.new()
    bm_led_a = bmesh.new()
    bm_led_w = bmesh.new()
    bm_haz_y = bmesh.new()
    bm_haz_b = bmesh.new()
    bm_soil = bmesh.new()
    bm_mli = bmesh.new()

    # 1. Full Interior Pressurized Concourse Slab (`Z = CONCOURSE_Z = 0.640 m`)
    #    Spanning exact inner footprint of the triple-dome armor shell!
    perim = []
    for phi in phis:
        p = hull_point_inner(phi, CONCOURSE_Z)
        # Slightly overlap into armor wall by 0.12 m so zero floor/wall crack ever appears!
        r = math.hypot(p.x, p.y)
        s = (r + 0.12) / max(1e-4, r)
        perim.append(Vector((p.x * s, p.y * s, CONCOURSE_Z)))
    verts_f = [bm_floor.verts.new(p) for p in perim]
    for tri in tessellate_polygon([perim]):
        f = bm_floor.faces.new([verts_f[i] for i in tri])
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()

    # Flush single-sided upward-facing (+Z) terrazzo walkway inlays (ZERO bottom faces, ZERO overlap!)
    z_inl = CONCOURSE_Z + 0.008
    def add_inlay_quad(x0, x1, y0, y1):
        v0 = bm_inlay.verts.new(Vector((x0, y0, z_inl)))
        v1 = bm_inlay.verts.new(Vector((x1, y0, z_inl)))
        v2 = bm_inlay.verts.new(Vector((x1, y1, z_inl)))
        v3 = bm_inlay.verts.new(Vector((x0, y1, z_inl)))
        bm_inlay.faces.new((v0, v1, v2, v3))

    # Disjoint E-W promenade strips (left & right of N-S axis) + South Boarding Pier strip + central hub + North EVA aisle!
    add_inlay_quad(-13.45, ENTRY_X - 1.25, COLLAR_Y - 1.25, COLLAR_Y + 1.25)
    add_inlay_quad(ENTRY_X + 1.25, 13.45,  COLLAR_Y - 1.25, COLLAR_Y + 1.25)
    add_inlay_quad(ENTRY_X - 1.25, ENTRY_X + 1.25, SOUTH_RAMP_Y0, -3.33)
    add_inlay_quad(ENTRY_X - 1.25, ENTRY_X + 1.25, 2.65, ENTRY_INNER_Y - 0.15)
    # Central octagonal concourse hub medallion (X = 0.20, Y = -0.35, Rx = 4.0, Ry = 2.85 -> strictly disjoint!)
    hub_v = [
        bm_inlay.verts.new(Vector((ENTRY_X + 4.0 * math.cos(math.tau * k / 24), -0.35 + 2.85 * math.sin(math.tau * k / 24), z_inl)))
        for k in range(24)
    ]
    bm_inlay.faces.new(hub_v)
    # Recessed glowing amber floor guideway strips + anti-slip titanium deck expansion seams & ventilation grates!
    for sy in (-1.0, 1.0):
        add_box(bm_led_a, (-7.8, COLLAR_Y + sy * 1.28, CONCOURSE_Z + 0.007), (11.2, 0.055, 0.012))
        add_box(bm_led_a, ( 7.8, COLLAR_Y + sy * 1.28, CONCOURSE_Z + 0.007), (11.2, 0.055, 0.012))
    for sx in (-1.0, 1.0):
        add_box(bm_led_a, (ENTRY_X + sx * 1.28, 4.70, CONCOURSE_Z + 0.007), (0.055, 3.80, 0.012))
    # Anti-slip dark-titanium deck expansion joint seams across the E-W promenade & North EVA aisle!
    for x_seam in (-12.0, -9.0, -6.0, -3.0, 3.4, 6.0, 9.0, 12.0):
        add_box(bm_rib, (x_seam, COLLAR_Y, CONCOURSE_Z + 0.009), (0.036, 2.48, 0.004))
    for y_seam in (3.60, 5.20):
        add_box(bm_rib, (ENTRY_X, y_seam, CONCOURSE_Z + 0.009), (2.48, 0.036, 0.004))
    # Recessed brushed-steel environmental ventilation floor grates (6 grates framing collars, SAS & check-in!)
    for gx, gy, gw, gd, rot_g in (
        (-13.15, COLLAR_Y, 0.56, 2.18, 0.0),
        ( 13.15, COLLAR_Y, 0.56, 2.18, 0.0),
        (ENTRY_X, -5.35,   2.08, 0.44, 0.0),
        (ENTRY_X,  6.35,   2.08, 0.44, 0.0),
        (-3.30,    2.25,   1.65, 0.42, 0.0),
        ( 3.70,    2.25,   1.65, 0.42, 0.0),
    ):
        add_box(bm_haz_b, (gx, gy, CONCOURSE_Z + 0.005), (gw, gd, 0.006))
        if gw >= gd:
            n_sl = max(5, int(gw / 0.14))
            for s in range(n_sl):
                xx = gx - 0.5 * gw + (s + 0.5) * (gw / n_sl)
                add_box(bm_steel, (xx, gy, CONCOURSE_Z + 0.009), (0.038, gd - 0.06, 0.005))
        else:
            n_sl = max(5, int(gd / 0.14))
            for s in range(n_sl):
                yy = gy - 0.5 * gd + (s + 0.5) * (gd / n_sl)
                add_box(bm_steel, (gx, yy, CONCOURSE_Z + 0.009), (gw - 0.06, 0.038, 0.005))

    # 2. Warm Champagne-Ivory Interior Cabin Liner Vault + Lower Interior Wall Liner!
    #    CRITICAL FOR DX12 BACKFACE CULLING: ALL ceiling dome faces MUST point DOWNWARD (nz < 0),
    #    and ALL lower interior wall liner panels MUST point INWARD toward (0, 0) (NEVER call recalc_face_normals on bm_wall!)
    n_phi = len(phis)
    n_cap = 9
    eave_in_pts = []
    for phi in phis:
        r0 = hull_plan_r(phi)
        ze = hull_eave_z(r0 * math.cos(phi), r0 * math.sin(phi))
        p = hull_point_inner(phi, ze)
        r = math.hypot(p.x, p.y)
        s = max(0.2, (r - 0.16) / max(1e-4, r))
        eave_in_pts.append(Vector((p.x * s, p.y * s, ze - 0.16)))

    prev_c = [bm_wall.verts.new(p) for p in eave_in_pts]
    dome_faces = []
    for rk in range(1, n_cap):
        frac = 1.0 - rk / float(n_cap)
        cur_c = []
        for i, pe in enumerate(eave_in_pts):
            x, y = pe.x * frac, pe.y * frac
            w = 1.0 - (frac ** 2.2)
            z = pe.z * (1.0 - w) + (dome_crown_z_inner(x, y) - 0.16) * w
            cur_c.append(bm_wall.verts.new(Vector((x, y, z))))
        for i in range(n_phi):
            inext = (i + 1) % n_phi
            dome_faces.append(bm_wall.faces.new((prev_c[i], cur_c[i], cur_c[inext], prev_c[inext])))
        prev_c = cur_c
    apex_c = bm_wall.verts.new(Vector((0.0, 0.0, dome_crown_z_inner(0.0, 0.0) - 0.16)))
    for i in range(n_phi):
        inext = (i + 1) % n_phi
        dome_faces.append(bm_wall.faces.new((prev_c[i], apex_c, prev_c[inext])))
    bm_wall.normal_update()
    for f in dome_faces:
        if f.normal.z > 0.0:
            f.normal_flip()

    # Warm champagne-ivory lower interior cabin wall liner (inset 0.09 m inside hull V_in, skipping all open apertures!)
    n_r = len(z_prof_all[0])
    W_in = [[None] * n_r for _ in range(n_phi)]
    for i, phi in enumerate(phis):
        for j, z in enumerate(z_prof_all[i]):
            if j == 0:
                continue
            p_in = hull_point_inner(phi, z)
            r = math.hypot(p_in.x, p_in.y)
            sc_i = max(0.2, (r - 0.09) / max(1e-4, r))
            W_in[i][j] = bm_wall.verts.new(Vector((p_in.x * sc_i, p_in.y * sc_i, z)))
    wall_faces = []
    for i in range(n_phi):
        inext = (i + 1) % n_phi
        for j in range(1, n_r - 1):
            if is_open[i][j]:
                continue
            wall_faces.append(bm_wall.faces.new((W_in[i][j], W_in[i][j + 1], W_in[inext][j + 1], W_in[inext][j])))
    bm_wall.normal_update()
    for f in wall_faces:
        fc = f.calc_center_median()
        if f.normal.x * fc.x + f.normal.y * fc.y > 0.0:
            f.normal_flip()
    bm_wall_orphans = [v for v in bm_wall.verts if not v.link_faces]
    if bm_wall_orphans:
        bmesh.ops.delete(bm_wall, geom=bm_wall_orphans, context="VERTS")
    bm_wall.normal_update()

    # Crisp dark-titanium interior eave ring trim molding hiding the wall-to-vault transition cleanly!
    secs_in = []
    for i, pe in enumerate(eave_in_pts):
        t = (eave_in_pts[(i + 1) % n_phi] - eave_in_pts[(i - 1) % n_phi]).normalized()
        out = t.cross(Z_AXIS).normalized()
        if out.x * pe.x + out.y * pe.y < 0:
            out = -out
        secs_in.append([
            pe - out * 0.10 - Z_AXIS * 0.12,
            pe + out * 0.22 - Z_AXIS * 0.12,
            pe + out * 0.22 + Z_AXIS * 0.12,
            pe - out * 0.10 + Z_AXIS * 0.12,
        ])
    sj.sweep(bm_rib, secs_in, loop=True, closed=True, cap=False)

    # Interior Structural Archway Ribs framing the grand transitions between Central Hall and West/East Wings!
    # Located at X = +-7.15 m, arching cleanly OVER the Y = -4.58 m promenade and central lounge (clear width > 10 m!)
    for sx in (-1.0, 1.0):
        ax_x = sx * 7.15
        pts_arch = []
        for k in range(15):
            u = -1.0 + 2.0 * (k / 14.0)
            yy = u * 6.35
            zz = CONCOURSE_Z + (dome_crown_z_inner(ax_x, yy) - CONCOURSE_Z - 0.14) * math.sqrt(max(0.0, 1.0 - 0.92 * u * u))
            if k == 0 or k == 14:
                zz = CONCOURSE_Z
            pts_arch.append(Vector((ax_x, yy, zz)))
        add_swept_beam(bm_rib, pts_arch, [0.46] * len(pts_arch), [0.38] * len(pts_arch), bevel=0.14)
        # Warm amber indirect uplight strip + heavy bolted structural base gusset shoes anchoring archway piers!
        add_box(bm_led_a, (ax_x, -6.15, CONCOURSE_Z + 1.55), (0.08, 0.08, 2.40))
        add_box(bm_led_a, (ax_x,  6.15, CONCOURSE_Z + 1.55), (0.08, 0.08, 2.40))
        for sy_p in (-1.0, 1.0):
            add_box(bm_rib, (ax_x, sy_p * 6.32, CONCOURSE_Z + 0.24), (0.76, 0.72, 0.48))
            add_box(bm_steel, (ax_x, sy_p * 6.02, CONCOURSE_Z + 0.44), (0.58, 0.12, 0.08))

    # 3. TWIN CURVED FLIGHT-CONTROL & CHECK-IN TELEMETRY DESKS FLANKING THE GRAND NORTH EVA PORTAL!
    #    Leaves `X in [-1.67, +2.07]` (`3.74 m` wide!) dead open straight from South Boarding Pier to North EVA SAS!
    desk_r = 9.00
    desk_cx = ENTRY_X
    desk_cy = 12.60
    for ang_start, ang_end in ((-122.0, -102.0), (-78.0, -58.0)):
        n_dk = 8
        for k in range(n_dk):
            a0 = math.radians(ang_start + (ang_end - ang_start) * (k / float(n_dk)))
            a1 = math.radians(ang_start + (ang_end - ang_start) * ((k + 1) / float(n_dk)))
            am = 0.5 * (a0 + a1)
            p0 = Vector((desk_cx + desk_r * math.cos(a0), desk_cy + desk_r * math.sin(a0), CONCOURSE_Z))
            p1 = Vector((desk_cx + desk_r * math.cos(a1), desk_cy + desk_r * math.sin(a1), CONCOURSE_Z))
            d = p1 - p0
            ln = d.length
            u = d / ln
            out_n = Vector((math.cos(am), math.sin(am), 0.0)).normalized()
            rot = Matrix(((u.x, out_n.x, 0, 0), (u.y, out_n.y, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
            pm = 0.5 * (p0 + p1)
            add_box(bm_rib, pm + Z_AXIS * 0.08, (ln + 0.02, 0.72, 0.16), rot=rot)
            add_box(bm_led_a, pm + out_n * 0.37 + Z_AXIS * 0.13, (ln, 0.03, 0.035), rot=rot)
            add_box(bm_rib, pm + Z_AXIS * 0.54, (ln + 0.02, 0.84, 0.78), rot=rot)
            add_box(bm_oak, pm + out_n * 0.43 + Z_AXIS * 0.54, (ln * 0.78, 0.04, 0.66), rot=rot)
            add_box(bm_steel, pm + Z_AXIS * 0.96, (ln + 0.03, 0.98, 0.065), rot=rot)
            if k % 3 == 1:
                add_box(bm_serv, pm - out_n * 0.43 + Z_AXIS * 0.52, (ln * 0.82, 0.03, 0.56), rot=rot)

    # 4 Angled Orbital Telemetry Consoles atop the Twin Curved Desks (2 West + 2 East, `control_screen`, role=20!)
    for deg_t in (-117.0, -107.0, -73.0, -63.0):
        ar = math.radians(deg_t)
        tx = desk_cx + desk_r * math.cos(ar)
        ty = desk_cy + desk_r * math.sin(ar)
        tyaw = deg_t + 90.0
        rot_t = Matrix.Rotation(math.radians(tyaw), 4, "Z")
        base_p = Vector((tx, ty, CONSOLE_TOP_Z))
        add_box(bm_steel, base_p + Z_AXIS * 0.14, (0.28, 0.16, 0.28), rot=rot_t)
        add_box(bm_rib, base_p + Z_AXIS * 0.44, (1.10, 0.10, 0.58), rot=rot_t)
        u_t = rot_t @ Vector((1.0, 0.0, 0.0))
        n_t = rot_t @ Vector((0.0, -1.0, 0.0))
        sc_c = base_p + Z_AXIS * 0.44 + n_t * 0.056
        hw, hh = 0.50, 0.245
        add_uv_quad(
            bm_tel,
            sc_c - u_t * hw - Z_AXIS * hh,
            sc_c + u_t * hw - Z_AXIS * hh,
            sc_c + u_t * hw + Z_AXIS * hh,
            sc_c - u_t * hw + Z_AXIS * hh,
        )

    # Grand North Concourse Orbital Departure Wall (`Y = +6.50 m`) FLANKING the Open North EVA SAS Portal!
    # Left Oak Acoustic Wing (`X in [-5.70, -1.70]`) & Right Oak Acoustic Wing (`X in [+2.10, +6.10]`, strictly in front of Y=6.90 pocket!)
    for wx_c, sx_start in ((-3.70, -5.45), (4.10, 2.25)):
        add_box(bm_rib, (wx_c, 6.50, CONCOURSE_Z + 2.30), (4.00, 0.32, 4.60))
        for k in range(11):
            add_box(bm_oak, (sx_start + k * 0.36, 6.31, CONCOURSE_Z + 2.25), (0.14, 0.07, 4.30))
    # Flanking life-support & environmental telemetry racks (`service_panel`, role=21!)
    for sx in (-4.05, 4.45):
        add_box(bm_rib, (sx, 6.18, CONCOURSE_Z + 1.45), (1.45, 0.34, 2.90))
        add_box(bm_serv, (sx, 6.00, CONCOURSE_Z + 2.15), (1.22, 0.04, 0.92))
        add_box(bm_serv, (sx, 6.00, CONCOURSE_Z + 1.05), (1.22, 0.04, 0.92))

    # HERO OVERHEAD MOON-1 FIDS DEPARTURE BOARD SUSPENDED CLEANLY ABOVE THE NORTH EVA SAS PORTAL (`Z = 3.58..5.14 m`)!
    fids_zc = 4.360
    add_box(bm_rib, (ENTRY_X, 6.46, fids_zc), (4.86, 0.24, 1.72))
    add_box(bm_led_a, (ENTRY_X, 6.33, fids_zc + 0.88), (4.76, 0.04, 0.05))
    add_box(bm_led_a, (ENTRY_X, 6.33, fids_zc - 0.88), (4.76, 0.04, 0.05))
    for sx_s in (-1.85, 2.25):
        zc_top = dome_crown_z_inner(sx_s, 6.46) - 0.14
        if zc_top > fids_zc + 0.90:
            add_cylinder_segment(bm_steel, Vector((sx_s, 6.46, fids_zc + 0.86)), Vector((sx_s, 6.46, zc_top)), 0.05, 0.05, segs=8)
    add_uv_quad(
        bm_tel,
        Vector((ENTRY_X - 2.30, 6.32, fids_zc - 0.76)),
        Vector((ENTRY_X + 2.30, 6.32, fids_zc - 0.76)),
        Vector((ENTRY_X + 2.30, 6.32, fids_zc + 0.76)),
        Vector((ENTRY_X - 2.30, 6.32, fids_zc + 0.76)),
    )

    # 4. BUILT-IN CONCOURSE WAITING BENCHES (Flanking central hall, clear of all walk routes!)
    def add_concourse_bench(bx: float, by: float, yaw_deg: float, length: float = 3.00):
        rot_b = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        bp = Vector((bx, by, CONCOURSE_Z))
        # Dark titanium cantilevered pedestal legs + amber toe-kick glow
        for dx in (-length * 0.34, length * 0.34):
            off = rot_b @ Vector((dx, 0.0, 0.0))
            add_box(bm_rib, bp + off + Z_AXIS * 0.20, (0.28, 0.62, 0.40), rot=rot_b)
        add_box(bm_led_a, bp + Z_AXIS * 0.05, (length * 0.64, 0.24, 0.04), rot=rot_b)
        # Warm oak bench deck
        add_box(bm_oak, bp + Z_AXIS * 0.43, (length, 0.78, 0.08), rot=rot_b)
        # Upholstered linen cushion pads
        for dx in (-length * 0.26, 0.0, length * 0.26):
            off = rot_b @ Vector((dx, 0.0, 0.0))
            add_box(bm_fab, bp + off + Z_AXIS * 0.51, (length * 0.24, 0.68, 0.09), rot=rot_b)

    add_concourse_bench(-4.65, -2.05,  22.0, length=2.85)
    add_concourse_bench( 4.65, -2.05, -22.0, length=2.85)
    add_concourse_bench(-4.90,  1.25, -18.0, length=2.60)
    add_concourse_bench( 4.90,  1.25,  18.0, length=2.60)

    # 5. PRESSURIZED LUGGAGE & CARGO STAGING BAYS (North Wing Alcoves: West & East, Y in [+2.4, +5.4]!)
    for side, (x0, x1, y0, y1) in ((-1, CARGO_WEST_BOX), (+1, CARGO_EAST_BOX)):
        cx_c = 0.5 * (x0 + x1)
        cy_c = 0.5 * (y0 + y1)
        wx_c = x1 - x0
        wy_c = y1 - y0
        # Raised heavy steel cargo staging pad (3 cm lip) with yellow/black industrial perimeter frame
        add_box(bm_rib, (cx_c, cy_c, CONCOURSE_Z + 0.015), (wx_c, wy_c, 0.030))
        for k in range(8):
            xx = x0 + 0.28 + k * ((wx_c - 0.56) / 7.0)
            mat_bm = bm_haz_y if (k % 2 == 0) else bm_haz_b
            add_box(mat_bm, (xx, y0 + 0.06, CONCOURSE_Z + 0.032), (0.46, 0.12, 0.014))
        # Pressurized modular lunar cargo containers stacked neatly on the back-outer side of the staging bay!
        for k, (ox, oy, sz_x, sz_y, sz_z) in enumerate([
            (-1.25 * side, 0.65, 1.05, 0.80, 0.72),
            (-1.20 * side, 0.65, 0.90, 0.70, 0.52),  # stacked upper crate (z offset added below)
            ( 1.25 * side, 0.55, 1.15, 0.85, 0.82),
        ]):
            z_base = CONCOURSE_Z + 0.030 + (0.72 if k == 1 else 0.0)
            add_box(bm_rib, (cx_c + ox, cy_c + oy, z_base + sz_z * 0.5), (sz_x, sz_y, sz_z))
            add_box(bm_steel, (cx_c + ox, cy_c + oy - sz_y * 0.5 - 0.01, z_base + sz_z * 0.5), (sz_x * 0.84, 0.03, 0.10))
            add_box(bm_haz_y, (cx_c + ox, cy_c + oy - sz_y * 0.5 - 0.01, z_base + sz_z * 0.82), (sz_x * 0.45, 0.03, 0.06))
        # Rear bulkhead environmental locker bank behind each cargo bay
        add_box(bm_serv, (cx_c, y1 + 0.18, CONCOURSE_Z + 1.15), (2.40, 0.18, 2.20))

    # 5B. FOUR ILLUMINATED BIOSPHERE HYDROPONIC PLANTER TROUGHS (for real 2K CC0 calathea/fern greenery!)
    #     2 framing the North Check-In wings & 2 framing the West/East departure lounge transitions (`Z_soil = 1.00 m`)
    for px_p, py_p, pw_p, pd_p, pyaw in (
        (-6.10, 5.45, 1.75, 0.84,  24.0),
        ( 6.50, 5.45, 1.75, 0.84, -24.0),
        (-8.20, 1.85, 1.75, 0.82, -16.0),
        ( 8.20, 1.85, 1.75, 0.82,  16.0),
    ):
        rot_p = Matrix.Rotation(math.radians(pyaw), 4, "Z")
        pc = Vector((px_p, py_p, CONCOURSE_Z))
        add_box(bm_rib, pc + Z_AXIS * 0.21, (pw_p, pd_p, 0.42), rot=rot_p)
        add_box(bm_oak, pc + Z_AXIS * 0.21, (pw_p + 0.04, pd_p - 0.10, 0.30), rot=rot_p)
        add_box(bm_steel, pc + Z_AXIS * 0.43, (pw_p + 0.05, pd_p + 0.05, 0.04), rot=rot_p)
        add_box(bm_led_a, pc + Z_AXIS * 0.04, (pw_p * 0.86, pd_p * 0.86, 0.04), rot=rot_p)
        add_box(bm_soil, pc + Z_AXIS * 0.36, (pw_p - 0.14, pd_p - 0.14, 0.12), rot=rot_p)

    # 5C. TWO AEROSPACE BAGGAGE & EVA GEAR TROLLEYS (strictly clear of walk routes & lounge furniture!)
    for tx_c, ty_c, tyaw_c in ((-7.20, -1.35, 22.0), (7.20, -1.35, -22.0)):
        rot_c = Matrix.Rotation(math.radians(tyaw_c), 4, "Z")
        tc = Vector((tx_c, ty_c, CONCOURSE_Z))
        # 4 rubberized caster wheels + brushed steel tubular flatbed frame + push bar!
        for wx_w in (-0.48, 0.48):
            for wy_w in (-0.26, 0.26):
                wp = tc + rot_c @ Vector((wx_w, wy_w, 0.08))
                add_cylinder_segment(bm_haz_b, wp - rot_c @ Vector((0, 0.03, 0)), wp + rot_c @ Vector((0, 0.03, 0)), 0.08, 0.08, segs=10)
        add_box(bm_rib, tc + Z_AXIS * 0.19, (1.22, 0.68, 0.07), rot=rot_c)
        add_box(bm_haz_y, tc + Z_AXIS * 0.19, (1.25, 0.71, 0.03), rot=rot_c)
        # Tubular steel push handle at +X end
        for sy_h in (-0.28, 0.28):
            p_b = tc + rot_c @ Vector((0.56, sy_h, 0.22))
            p_t = tc + rot_c @ Vector((0.60, sy_h, 1.02))
            add_cylinder_segment(bm_steel, p_b, p_t, 0.022, 0.022, segs=8)
        add_cylinder_segment(
            bm_steel,
            tc + rot_c @ Vector((0.60, -0.30, 1.02)),
            tc + rot_c @ Vector((0.60,  0.30, 1.02)),
            0.024, 0.024, segs=8,
        )
        # Strapped pressurized titanium cargo/EVA transit cases + gold-MLI thermal gear pouch aboard trolley!
        add_box(bm_steel, tc + rot_c @ Vector((-0.14, 0.0, 0.44)), (0.72, 0.52, 0.42), rot=rot_c)
        add_box(bm_rib, tc + rot_c @ Vector((-0.14, 0.0, 0.44)), (0.74, 0.10, 0.44), rot=rot_c)
        add_box(bm_mli, tc + rot_c @ Vector((-0.12, 0.02, 0.74)), (0.50, 0.38, 0.18), rot=rot_c)
        add_box(bm_rib, tc + rot_c @ Vector((0.36, 0.0, 0.36)), (0.26, 0.48, 0.26), rot=rot_c)

    # 6. SUSPENDED CONCENTRIC WARM CEILING LED HALOS (Matches glowing ceiling rings in b2_terminal-clean.png!)
    def add_ceiling_halo(hx: float, hy: float, hz: float, rx: float, ry: float, tube_w: float, segs: int, bm_emit):
        # Upper dark titanium suspension ring housing + lower glowing LED diffuser ring + 4 suspension rods!
        ring_h = 0.16
        for k in range(segs):
            a0 = math.tau * k / segs
            a1 = math.tau * (k + 1) / segs
            p0 = Vector((hx + rx * math.cos(a0), hy + ry * math.sin(a0), hz))
            p1 = Vector((hx + rx * math.cos(a1), hy + ry * math.sin(a1), hz))
            d = p1 - p0
            ln = d.length
            u = d / ln
            out = Vector((u.y, -u.x, 0.0)).normalized()
            rot = Matrix(((u.x, out.x, 0, 0), (u.y, out.y, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
            pm = 0.5 * (p0 + p1)
            add_box(bm_rib, pm + Z_AXIS * (ring_h * 0.35), (ln + 0.02, tube_w + 0.06, ring_h * 0.70), rot=rot)
            add_box(bm_emit, pm - Z_AXIS * (ring_h * 0.18), (ln + 0.01, tube_w, ring_h * 0.36), rot=rot)
        # 4 sleek vertical brushed-steel suspension rods up into the dome vault!
        for ang_deg in (45.0, 135.0, 225.0, 315.0):
            a = math.radians(ang_deg)
            rx_p = hx + rx * math.cos(a)
            ry_p = hy + ry * math.sin(a)
            zc = dome_crown_z_inner(rx_p, ry_p) - 0.02
            if zc > hz + 0.15:
                add_cylinder_segment(bm_steel, Vector((rx_p, ry_p, hz + 0.08)), Vector((rx_p, ry_p, zc)), 0.032, 0.032, segs=8)

    # Central Dome twin concentric halos (visible straight through the upper panoramic viewport in b2_terminal-clean.png!)
    add_ceiling_halo(0.0, -0.35, 5.85, 3.85, 3.45, 0.24, 32, bm_led_a)
    add_ceiling_halo(0.0, -0.35, 6.25, 1.95, 1.75, 0.20, 24, bm_led_w)
    # West & East Wing Dome suspended halos
    add_ceiling_halo(-11.10, -0.45, 4.65, 2.55, 2.25, 0.22, 24, bm_led_a)
    add_ceiling_halo( 11.10, -0.45, 4.65, 2.55, 2.25, 0.22, 24, bm_led_a)

    # Linear overhead warm-white promenade light bars tracing the East-West street spine (`Y = -4.58 m`)!
    for lx in (-10.80, -4.40, 4.40, 10.80):
        add_box(bm_rib, (lx, COLLAR_Y, 3.85), (3.40, 0.34, 0.12))
        add_box(bm_led_w, (lx, COLLAR_Y, 3.77), (3.24, 0.24, 0.05))

    # NOTE: NEVER call recalc_face_normals on `bm_wall` (open inward ceiling/wall liner), `bm_floor`, or `bm_inlay`!
    for b in (bm_rib, bm_steel, bm_oak, bm_fab, bm_serv, bm_led_a, bm_led_w, bm_haz_y, bm_haz_b, bm_soil, bm_mli):
        bmesh.ops.recalc_face_normals(b, faces=b.faces)
    for b_up in (bm_floor, bm_inlay):
        b_up.normal_update()
        for f in b_up.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
        b_up.normal_update()

    return [
        hst.link_mesh("concourse_floor", bm_floor, mats["deck_floor"], smooth=False, uv_scale=0.35),
        hst.link_mesh("concourse_walkway_inlay", bm_inlay, mats["walkway_inlay"], smooth=False, uv_scale=0.35),
        hst.link_mesh("interior_dome_liner", bm_wall, mats["interior_wall"], smooth=True, sharp_deg=42.0, uv_scale=0.30),
        hst.link_mesh("interior_ribs_and_consoles", bm_rib, mats["armor_rib"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("interior_steel_trim", bm_steel, mats["satin_steel"], smooth=True, sharp_deg=35.0, uv_scale=0.60),
        hst.link_mesh("interior_oak_accents", bm_oak, mats["oak"], smooth=False, uv_scale=0.55),
        hst.link_mesh("interior_bench_fabric", bm_fab, mats["fabric"], smooth=True, sharp_deg=38.0, uv_scale=0.80),
        hst.link_mesh("interior_service_panels", bm_serv, mats["service"], smooth=False, uv_scale=1.0),
        hst.link_mesh("telemetry_departure_screens", bm_tel, mats["telemetry"], smooth=False, auto_uv=False),
        hst.link_mesh("interior_amber_leds", bm_led_a, mats["amber_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_white_leds", bm_led_w, mats["interior_led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("cargo_hazard_yellow", bm_haz_y, mats["hazard_yellow"], smooth=False, uv_scale=0.50),
        hst.link_mesh("cargo_hazard_black", bm_haz_b, mats["hazard_black"], smooth=False, uv_scale=0.50),
        hst.link_mesh("biosphere_planter_soil", bm_soil, mats["soil"], smooth=False, uv_scale=0.80),
        hst.link_mesh("interior_gold_mli", bm_mli, mats["gold_mli"], smooth=True, sharp_deg=38.0, uv_scale=0.80),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Walkable Collision (`collision.json`) + `walk_spec.json` (OMITS "instances"!)
# ---------------------------------------------------------------------------
def add_ramp_quad(tris, x0, x1, y0, y1, z0, z1, axis="y"):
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

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None, z_min=None, z_max=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            if z_max is not None and min(p.z for p in pts) > z_max:
                continue
            if z_min is not None and max(p.z for p in pts) < z_min:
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

    # 1. Walkable decks: main concourse slab + collar decks + interior collar ramps!
    for name in ("concourse_floor", "collars_and_airlock_deck"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.72, z_min=0.45, z_max=1.10)

    # Smooth continuous entry ramp covering the 4 x 0.160 m North EVA airlock steps (zero snag, nz = 0.922!)
    add_ramp_quad(
        walk_tris,
        ENTRY_X - 1.85, ENTRY_X + 1.85,
        ENTRY_STEP_Y_TOP - 0.10, ENTRY_STEP_Y_OUT + 0.08,
        CONCOURSE_Z, PLATFORM_Z, axis="y",
    )
    # Flat landing apron from top of North steps straight through EVA SAS chamber into concourse
    add_ramp_quad(
        walk_tris,
        ENTRY_X - 1.35, ENTRY_X + 1.35,
        ENTRY_INNER_Y - 0.40, ENTRY_STEP_Y_TOP,
        CONCOURSE_Z, CONCOURSE_Z, axis="y",
    )

    # 2. Wall collision: glazing, airlock & collar walls, interior consoles, cargo containers, decimated hull!
    for name in ("architectural_glass", "airlock_chamber_liner", "interior_ribs_and_consoles"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.48, z_min=0.20, z_max=3.60)

    # Decimated shell vertical walls below head height (keeps collision lean while sealing every solid bay!)
    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 2200 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.52, z_min=0.20, z_max=3.60)
    bpy.data.objects.remove(dup, do_unlink=True)

    # Also add vertical exterior walls of airlock & sealed north collars (excluding open doorways!)
    o_col = bpy.data.objects.get("collars_and_airlock_armor")
    if o_col:
        mesh = o_col.data
        mesh.calc_loop_triangles()
        M = o_col.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            c = (pts[0] + pts[1] + pts[2]) / 3.0
            # Keep open portals & North EVA steps clear of wall_tris!
            if c.z < 0.72 and abs(c.x - ENTRY_X) < 2.4 and c.y > 9.3:
                continue
            if abs(c.x - ENTRY_X) < 1.15 and 6.7 < c.y < 9.7 and 0.64 <= c.z <= 2.95:
                continue
            if abs(c.x - ENTRY_X) < 1.15 and -10.2 < c.y < -5.5 and 0.64 <= c.z <= 3.10:
                continue
            if abs(c.y - COLLAR_Y) < 1.15 and abs(c.x) > 13.4 and 0.64 <= c.z <= 3.10:
                continue
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length * 0.5 < 1e-4:
                continue
            n.normalize()
            if abs(n.z) <= 0.48 and 0.25 <= c.z <= 3.50:
                wall_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    def densify(pts, max_seg=2.4):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            d = (vb - va).length
            n = max(1, int(math.ceil(d / max_seg)))
            for k in range(1, n + 1):
                p = va.lerp(vb, k / n)
                out.append([round(p.x, 3), round(p.y, 3), round(p.z, 3)])
        return out

    cz = CONCOURSE_Z
    cfz = COLLAR_FLOOR_Z

    # Route 1: North EVA Surface Airlock (+Y) -> Showcase 2-Door SAS -> Grand Central Concourse ->
    #          South Boarding Ramp -> South Boarding Pier Collar (-Y, X=+0.200, Y=-9.770 -> Pad 0)!
    route_north_to_south = densify([
        [ENTRY_X,  11.20, 0.042],   # Foot of North EVA surface airlock steps
        [ENTRY_X,  10.45, 0.358],   # Mid North EVA entry ramp (smooth climb)
        [ENTRY_X,   9.78, cz],      # Top North EVA landing
        [ENTRY_X,   9.40, cz],      # Through opened pad_airlock_outer (vault hatch)!
        [ENTRY_X,   8.15, cz],      # Center of Showcase Grated EVA SAS Chamber!
        [ENTRY_X,   6.90, cz],      # Through opened pad_airlock_inner!
        [ENTRY_X,   4.10, cz],      # Between Twin Curved Check-In & Flight-Control Desks!
        [ENTRY_X,  -0.35, cz],      # Central concourse octagonal hub
        [ENTRY_X,  -4.58, cz],      # Intersect East-West pressurized street spine
        [ENTRY_X,  -5.65, cz],      # Foot of South Boarding Pier ramp
        [ENTRY_X,  -6.40, 0.700],   # Ramp midpoint (8% slope)
        [ENTRY_X,  -7.15, cfz],     # Top of ramp at exact lunar_tube floor Z = 0.760 m!
        [ENTRY_X,  -7.35, cfz],     # Through opened south_boarding_collar_door!
        [ENTRY_X,  -9.77, cfz],     # Exact South boarding pier docking face meeting lunar_tube!
    ], max_seg=2.4)

    # Route 2: Continuous End-to-End Pressurized Street Spine: West Collar -> Concourse -> East Collar (+X)!
    route_west_to_east = densify([
        [-16.20, COLLAR_Y, cfz],    # West docking collar face
        [-15.35, COLLAR_Y, cfz],    # Through opened west_collar_door
        [-15.05, COLLAR_Y, cfz],    # West collar ramp top
        [-13.45, COLLAR_Y, cz],     # West collar ramp foot
        [ -7.20, COLLAR_Y, cz],     # West archway
        [  0.20, COLLAR_Y, cz],     # Central hub intersection
        [  7.20, COLLAR_Y, cz],     # East archway
        [ 13.45, COLLAR_Y, cz],     # East collar ramp foot
        [ 15.05, COLLAR_Y, cfz],    # East collar ramp top (Z = 0.760 m!)
        [ 15.35, COLLAR_Y, cfz],    # Through opened east_collar_door!
        [ 16.20, COLLAR_Y, cfz],    # Exact east docking collar face meeting lunar_tube!
    ], max_seg=2.4)

    # IMPORTANT: OMIT `"instances"` per lunar spaceport contract!
    walk_spec = {
        "id": "lunar_terminal",
        "routes": [
            {"name": "north_eva_sas_to_south_boarding_pier", "prepend_access": False, "points": route_north_to_south},
            {"name": "west_collar_to_east_collar_spine",     "prepend_access": False, "points": route_west_to_east},
        ],
        "door_checks": [
            {"name": "pad_airlock_outer",          "from": [ENTRY_X,  10.30, 0.420], "to": [ENTRY_X,  8.30, cz]},
            {"name": "pad_airlock_inner",          "from": [ENTRY_X,   7.95, cz],    "to": [ENTRY_X,  5.60, cz]},
            {"name": "south_boarding_collar_door", "from": [ENTRY_X,  -8.50, cfz],   "to": [ENTRY_X, -6.40, 0.700]},
            {"name": "west_collar_door",           "from": [-16.15, COLLAR_Y, cfz],  "to": [-14.40, COLLAR_Y, 0.711]},
            {"name": "east_collar_door",           "from": [ 14.40, COLLAR_Y, 0.711],"to": [ 16.15, COLLAR_Y, cfz]},
        ],
        "barriers": [
            {"name": "front_west_viewport",   "from": [-11.00, -9.20, cz], "to": [-11.00, -5.20, cz]},
            {"name": "front_east_viewport",   "from": [ 11.00, -9.20, cz], "to": [ 11.00, -5.20, cz]},
            {"name": "rear_west_hull",        "from": [-11.00,  9.20, cz], "to": [-11.00,  5.20, cz]},
            {"name": "rear_east_hull",        "from": [ 11.00,  9.20, cz], "to": [ 11.00,  5.20, cz]},
            {"name": "west_checkin_desk",     "from": [ -3.15,  2.80, cz], "to": [ -3.15,  5.40, cz]},
            {"name": "east_checkin_desk",     "from": [  3.55,  2.80, cz], "to": [  3.55,  5.40, cz]},
            {"name": "west_north_sealed_cap", "from": [-13.80,  4.58, cz], "to": [-17.40,  4.58, cz]},
            {"name": "east_north_sealed_cap", "from": [ 13.80,  4.58, cz], "to": [ 17.40,  4.58, cz]},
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
            ("CONCAVE", 0.0024), ("CONCAVE", 0.0032),
            ("CONVEX", 0.0032), ("AABB", 0.0038), ("AABB", 0.0050),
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

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-terminal-bake"):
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
        for gname in ("architectural_glass", "airlock_glass"):
            go = bpy.data.objects.get(gname)
            if go:
                go.hide_render = True
                hidden.append(go)
        # Prevent thin 8 mm flush floor inlay from casting false zero-distance AO/shadow onto concourse_floor below it!
        inlay_obj = bpy.data.objects.get("concourse_walkway_inlay")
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

        print("BAKE 1/3: Cycles Short-Range Architectural AO (2.2 m radius for enclosed pressurized concourse)...", flush=True)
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
                ao_n.inputs["Distance"].default_value = 2.2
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

        print("BAKE 2/3: Cycles Exterior Sky/Hemisphere GI...", flush=True)
        saved_emit = []
        saved_metal = []
        for m in bpy.data.materials:
            if m.node_tree:
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf:
                    if bsdf.inputs["Emission Strength"].default_value > 0:
                        saved_emit.append((bsdf, bsdf.inputs["Emission Strength"].default_value))
                        bsdf.inputs["Emission Strength"].default_value = 0.0
                    # Keep Metallic = 0 across BOTH SkyGI and LampGI passes so Cycles DIFFUSE bake
                    # records true incident GI on all surfaces (CityPixel.hlsl applies (1 - metal) at runtime!).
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

        print("BAKE 3/3: Cycles Warm Pressurized Concourse, Airlock & Collar GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 0.60

        bake_lights = []
        for lname, loc, energy, radius in [
            # Grand central vaulted concourse (bright warm overhead halo + low floor-wash -> floor & ceiling B >= 0.80!)
            ("_BL_Center_Apex",   (  0.00,  -0.35, 6.20), 3400, 2.20),
            ("_BL_Center_Floor",  (  0.00,  -0.50, 2.65), 2400, 1.80),
            ("_BL_Center_FL",     ( -4.20,  -0.50, 2.65), 1600, 1.50),
            ("_BL_Center_FR",     (  4.20,  -0.50, 2.65), 1600, 1.50),
            ("_BL_Center_South",  (  0.20,  -4.58, 2.75), 1800, 1.40),
            ("_BL_Checkin_W",     ( -2.80,   2.80, 3.20), 1600, 1.40),
            ("_BL_Checkin_E",     (  2.80,   2.80, 3.20), 1600, 1.40),
            ("_BL_North_SAS",     (  0.20,   8.15, 2.55),  960, 0.70),
            ("_BL_South_Collar",  (  0.20,  -8.60, 2.65),  740, 0.70),
            # West wing dome vault, lounge, promenade, cargo bay & collar
            ("_BL_West_Dome",     (-11.10,  -0.45, 4.40), 2600, 1.90),
            ("_BL_West_Floor",    (-11.10,  -0.60, 2.55), 2100, 1.50),
            ("_BL_West_Spine",    (-10.80,  -4.58, 2.75), 1600, 1.20),
            ("_BL_West_Cargo",    (-11.40,   3.50, 2.90), 1500, 1.20),
            ("_BL_West_Collar",   (-15.55,  -4.58, 2.65),  680, 0.70),
            # East wing dome vault, lounge, promenade, cargo bay & collar
            ("_BL_East_Dome",     ( 11.10,  -0.45, 4.40), 2600, 1.90),
            ("_BL_East_Floor",    ( 11.10,  -0.60, 2.55), 2100, 1.50),
            ("_BL_East_Spine",    ( 10.80,  -4.58, 2.75), 1600, 1.20),
            ("_BL_East_Cargo",    ( 11.40,   3.50, 2.90), 1500, 1.20),
            ("_BL_East_Collar",   ( 15.55,  -4.58, 2.65),  680, 0.70),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.72, 0.36)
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
            f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, "
            f"Lamp95={np.percentile(lamp_map, 95):.2f})",
            flush=True,
        )
        return lm_path


def measure_human_scale(shell_obj):
    deps = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(shell_obj, deps)]
    for nm in ("interior_dome_liner", "airlock_chamber_liner"):
        o = bpy.data.objects.get(nm)
        if o:
            trees.append(BVHTree.FromObject(o, deps))

    def clear_at(x, y, z_fl):
        hits = [t.ray_cast(Vector((x, y, z_fl + 0.50)), Z_AXIS, 12.0)[0] for t in trees]
        zs = [h.z for h in hits if h is not None and h.z > z_fl + 1.0]
        return round(min(zs) - z_fl, 3) if zs else None

    probes = {
        "central_concourse":     clear_at(  0.00, -1.00, CONCOURSE_Z),
        "west_wing_lounge":      clear_at(-11.00, -0.50, CONCOURSE_Z),
        "east_wing_lounge":      clear_at( 11.00, -0.50, CONCOURSE_Z),
        "north_eva_sas":         clear_at(ENTRY_X, 8.15, CONCOURSE_Z),
        "south_boarding_collar": clear_at(ENTRY_X, -8.55, COLLAR_FLOOR_Z),
        "west_collar_tube":      clear_at(-15.50, COLLAR_Y, COLLAR_FLOOR_Z),
        "east_collar_tube":      clear_at( 15.50, COLLAR_Y, COLLAR_FLOOR_Z),
    }
    report = {
        "ceilings_clear_m": probes,
        "concourse_z": CONCOURSE_Z,
        "collar_floor_z": COLLAR_FLOOR_Z,
        "entry_step_rise_m": 0.160,
        "door_height_m": DOOR_HEIGHT_M,
        "door_handle_h_m": DOOR_HANDLE_H,
        "collar_y_m": COLLAR_Y,
        "collar_x_west_m": COLLAR_X_WEST,
        "collar_x_east_m": COLLAR_X_EAST,
        "south_collar_x_m": ENTRY_X,
        "south_collar_y_m": SOUTH_COLLAR_Y,
        "north_sas_outer_y_m": ENTRY_OUTER_Y,
        "north_sas_inner_y_m": ENTRY_INNER_Y,
        "collar_pass_width_m": COLLAR_PASS_W,
        "platform_datum_z": PLATFORM_Z,
    }
    print("HUMAN-SCALE AUDIT:", json.dumps(report), flush=True)
    return report


def main():
    os.environ["TMP"] = str(TMP_DEFAULT)
    os.environ["TEMP"] = str(TMP_DEFAULT)
    TMP_DEFAULT.mkdir(parents=True, exist_ok=True)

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

    shell, phis, z_prof_all, apertures, is_open = build_triple_dome_armor_shell(mats)
    ext_cap_objs = build_regolith_caps_ribs_and_arch(mats, phis)
    collar_objs, door_records = build_collars_airlocks_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    viewport_objs = build_pressurized_viewports(mats, apertures)
    interior_objs = build_interior_concourse_and_fixtures(mats, phis, z_prof_all, is_open)

    all_objs = [shell, *ext_cap_objs, *collar_objs, *viewport_objs, *interior_objs]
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
        o["asset_id"] = "lunar_terminal"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    print(
        f"LUNAR-TERMINAL ARCH: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 4).tolist()}..{np.round(hi, 4).tolist()} "
        f"size=[{dx:.3f}, {dy:.3f}, {dz:.3f}]",
        flush=True,
    )
    if total_tris > 56000:
        raise ValueError(f"Architecture exceeds <= 56,000 LOD0 triangle budget ({total_tris})")
    if abs(lo[2]) > 0.005:
        raise ValueError(f"Platform datum violated: lo[2]={lo[2]:.4f} != 0.000")
    if not (
        abs(lo[0] - TARGET_X_MIN) <= 0.05
        and abs(hi[0] - TARGET_X_MAX) <= 0.05
        and abs(lo[1] - TARGET_Y_MIN) <= 0.08
        and abs(hi[1] - TARGET_Y_MAX) <= 0.08
        and abs(hi[2] - TARGET_Z_MAX) <= 0.08
    ):
        raise ValueError(
            f"Exact shipped bounds violated: got X=[{lo[0]:.4f},{hi[0]:.4f}], "
            f"Y=[{lo[1]:.4f},{hi[1]:.4f}], Z=[{lo[2]:.4f},{hi[2]:.4f}]"
        )

    human_scale = measure_human_scale(shell)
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
        "id": "lunar_terminal",
        "kind": "terminal",
        "floors": 1,
        "backend": "AAA Direction B triple-dome titanium-steel armor shell + sintered regolith roof caps + pressurized tube collars + walkable concourse & CC0 prop bank",
        "neural_mesh": False,
        "tripo_source": str(a.tripo),
        "tripo_source_sha256": tripo_sha,
        "triangles": total_tris,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "fittings": {
            "primary_entries": [[ENTRY_X, ENTRY_OUTER_Y, CONCOURSE_Z]],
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
    print("WROTE", a.out / "master.glb", flush=True)


if __name__ == "__main__":
    main()
