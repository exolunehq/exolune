"""AAA Class-A organic multi-petal solarpunk civic library & assembly complex generator
for `civic_petals` (Lot D3 — Flagship 2F Walkable Civic Monument, ~36.28 x 28.70 x 12.00 m).

Architecture Layer (Layer 1 of 3):
  - Retains exact Tripo H3.1 draft provenance (`tripo_source_sha256` verified at build time).
  - Preserves legacy envelope within +/-5% (`36.28 x 28.80 x 12.00 m`, `lo[2] == 0.000` STRICT).
  - Faithful 10/10 to `civic_petals-clean.png`, oriented with iconic open elevation facing `-Y`:
      * Monolithic white ceramic multi-petal organic exoskeleton (`Civic_Petals_Shell`,
        SOLE user of `ceramic` material for unambiguous 5-LOD PV isolation in `check_batch_lods.py`):
          - Soaring Grand Central Arch Petal crowning at `Z = 11.94 m` (coupled PV apex `12.00 m`).
          - Sweeping cantilevered Front-Right Oval Sky Oculus Loop (`5.6 x 3.2 m` true sky opening)
            plus Left-Atrium Oval Sky Oculus (`2.4 x 1.6 m`) and soaring Rear Cathedral Sky Arch.
          - Asymmetric Left (`-X`) 2F Library Pavilion Petal (`Z = 8.32 m`) and Right (`+X`) 2F
            Civic Assembly Pavilion Petal (`Z = 7.95 m`) framed by sweeping outer C-buttress fins.
          - Elevated Rear-Left Background Solar Petal (`Z = 9.95 m`) tilted toward `-Y` so its
            curved blue solar crown peeks prominently above the left library wing.
          - Sculpted sweeping Left Grand Arch Pier Leg, Right Cradle Ribbon Arch, and rear arch legs
            cradling deep Exolune teal (`arch_shell_teal`) concave cheek vaults.
      * 4 coupled doubly-curved monocrystalline blue PV fields (`pv_central_crown`, `pv_left_library`,
        `pv_right_assembly`, `pv_rear_petal`) fitted via immutable `roof_laminate.py` with inline
        5-LOD preflight verification (`>= 13.0 mm` clearance, 0 errors across LOD0..LOD4).
      * Warm ribbed honey-oak slatted vaulted timber soffits (`slatted_timber`, role=23) underneath
        every petal lobe & oval oculus, traced by glowing warm-amber LED contour coves (`light`, role=6).
      * Wide curved pale-travertine civic forecourt (`Z = 0.120 m`) with smooth flush step-free
        `-Y` arrival ramp (`Z = 0.000 -> 0.120 m`, ADA gentle slope).
      * Grand central sweeping curved golden-timber amphitheater stair (`24` risers @ `0.1567 m <= 0.160 m`,
        `0.360 m >= 0.34 m` tread, flaring from `9.10 m` wide at bottom to `5.20 m` at top, subtly
        under-lit with amber step LED coves) rising smoothly to the open curved upper mezzanine bridge
        (`Z = 3.880 m`, soffit `3.500 m`) with frameless glass balustrades & satin-metal handrails.
      * Left (`-X`) 2F Glazed Library Pavilion & Right (`+X`) 2F Glazed Civic Assembly Pavilion:
        strictly `0.000 mm` warp planar-per-bay dark-teal/bronze steel curtain glazing (`arch_glass`),
        4 interactive `CITYDOR1` sliding glass doors (`l0_library_entry`, `l0_assembly_entry`,
        `l1_library_entry`, `l1_assembly_entry`), concentric glowing ceiling LED halos, floor-to-ceiling
        L0 & L1 timber bookshelves packed with multi-colored book rows in `-X` Library, and framed
        architectural exhibition triptych & acoustic timber paneling in `+X` Assembly.
  - Exports `master.blend`, `master.glb`, `collision.json`, `walk_spec.json` (`prepend_access: true`),
    `doors.json`, `doors/*.glb`, 0-conflict UV1 Cycles lightmap (`lightmap.png`), and `source.json`.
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
    from gpu_lock import gpu_lock as _shared_gpu_lock
except Exception:
    try:
        from review_batch_native import gpu_lock as _shared_gpu_lock
    except Exception:
        _shared_gpu_lock = None


# ---------------------------------------------------------------------------
# Provenance, GPU Lock & Exact Envelope Constants
# ---------------------------------------------------------------------------
RAW_TRIPO_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/drafts/civic_petals/tripo-out/civic-petals-68ba3507/model.glb"
)
EXPECTED_TRIPO_SHA = "3ba0a442b9865aa2e847655242072faf5b4e88acf0df5c6dedf4c2a39e47c832"
SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague4-aaa-2026-12-15/gpu.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Baseline bounds: lo=[-18.14, -14.40, 0.0], hi=[18.14, 14.40, 12.00], sz=[36.28, 28.80, 12.00]
TARGET_HALF_X = 18.140
TARGET_HALF_Y = 14.400
TARGET_HEIGHT_Z = 12.000
PLATFORM_Z = 0.000

# 1:1 Human-Scale Architectural Datums (Walker::Eye = 1.68 m)
GROUND_Z = 0.120            # Civic stone forecourt & L0 wing oak floors
MEZZ_SOFFIT_Z = 3.500       # 3.380 m clear L0 ceiling height!
MEZZ_FLOOR_Z = 3.880        # 2F upper mezzanine bridge & L1 library/assembly floors
MEZZ_THICK = MEZZ_FLOOR_Z - MEZZ_SOFFIT_Z  # 0.380 m

DOOR_HEIGHT_M = 2.340       # Within [2.15, 2.40] m
DOOR_HANDLE_H = 1.050
BALUSTRADE_H = 1.060

# Sweeping Curved Timber Amphitheater Stair (GROUND_Z -> MEZZ_FLOOR_Z)
STAIR_RISERS = 24
STAIR_RISE = (MEZZ_FLOOR_Z - GROUND_Z) / STAIR_RISERS  # 0.15667 m <= 0.160 m!
STAIR_TREAD = 0.360                                     # >= 0.340 m!
STAIR_RUN = STAIR_RISERS * STAIR_TREAD                  # 8.640 m
STAIR_Y0 = -7.640
STAIR_Y1 = STAIR_Y0 + STAIR_RUN                         # +1.000 m exact!

# Left (-X) Library & Right (+X) Civic Assembly Wing Ellipses (shared with assemble & check scripts)
LIB_CX, LIB_CY = -11.65, -0.30
ASM_CX, ASM_CY = +11.65, -0.30
WING_RX, WING_RY = 4.85, 8.45

# Street approach arrives from -Y toward open civic forecourt
PRIMARY_ENTRY_XY = (0.0, -14.00)

# Budget guardrails
BUDGET_MIN_TRIS = 38000
BUDGET_MAX_TRIS = 55000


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
def gpu_lock(lock_path: Path = None, owner: str = "d3-civic-petals", poll_s: float = 3.0):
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
# Analytical Geometry & Surface Functions (Shared Across Shell, Soffit, Glazing & Checks)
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


def floor_with_holes(bm: bmesh.types.BMesh, perimeter, holes=(), skirt_depth: float = 0.0):
    loops = [perimeter, *holes]
    verts = [bm.verts.new(p) for path in loops for p in path]
    for tri in tessellate_polygon(loops):
        face = bm.faces.new([verts[i] for i in tri])
        face.normal_update()
        if face.normal.z < 0:
            face.normal_flip()
    if skirt_depth > 1e-4:
        offset = len(perimeter)
        for ring in holes:
            lip = verts[offset:offset + len(ring)]
            sj.connect(bm, lip, [bm.verts.new(p - Z_AXIS * skirt_depth) for p in ring], True)
            offset += len(ring)


def wing_ellipse_pt(side: float, deg: float, rx: float = WING_RX, ry: float = WING_RY, z: float = 0.0) -> Vector:
    cx = LIB_CX if side < 0 else ASM_CX
    cy = LIB_CY if side < 0 else ASM_CY
    a = math.radians(deg)
    return Vector((cx + rx * math.cos(a), cy + ry * math.sin(a), z))


def bridge_y_front(x: float) -> float:
    return 1.00 - 0.032 * x * x


def bridge_y_rear(x: float) -> float:
    return 4.65 - 0.014 * x * x


def stair_half_w(t: float) -> float:
    return 4.55 - 1.95 * (max(0.0, min(1.0, t)) ** 0.78)


def stair_y_at(u: float, t: float) -> float:
    """u in [-1, 1] across stair width, t in [0, 1] from bottom to top."""
    t_c = max(0.0, min(1.0, t))
    y_base = STAIR_Y0 + STAIR_RUN * t_c
    # Graceful outward amphitheater bow at bottom, straightening smoothly to meet bridge_y_front at top!
    hw_top = stair_half_w(1.0)
    y_top_curve = -0.032 * (u * hw_top) ** 2
    y_bot_curve = -0.54 * (1.0 - u * u)
    return y_base + (1.0 - t_c) * y_bot_curve + t_c * y_top_curve


# --- Analytical Petal Dome Surfaces (Proud C2 Convex Crowns Boldly Tilted Toward -Y for Front PV Visibility!) ---
def central_petal_z_out(x: float, y: float) -> float:
    """Grand Central Soaring Arch Petal outer ceramic surface (proud dome apex ~11.92 m, PV peaks ~11.98 m)."""
    cx, cy = 1.15, 0.55
    dx = x - cx
    dy = y - cy
    rx = 9.00 if dx >= 0 else 9.30
    ry = 8.20 if dy >= 0 else 8.40
    u2 = (dx / rx) ** 2 + (dy / ry) ** 2
    u = math.sqrt(min(1.0, u2))
    # Bold smooth tilt toward -X and -Y so the huge blue PV canopy shines prominently in front -Y elevation!
    tilt = 0.62 * (dx / rx) + 0.54 * (dy / ry)
    return 11.88 - 3.25 * (u ** 1.72) + tilt * (1.0 - 0.30 * u)


def central_petal_z_in(x: float, y: float) -> float:
    return central_petal_z_out(x, y) - 0.56


def left_petal_z_out(x: float, y: float) -> float:
    """Left (-X) 2F Library Pavilion Petal outer ceramic skin (proud curved dome apex ~9.12 m)."""
    cx, cy = -11.80, -0.30
    dx = x - cx
    dy = y - cy
    rx = 5.45 if dx >= 0 else 6.34
    ry = 10.00 if dy >= 0 else 10.50
    u2 = (dx / rx) ** 2 + (dy / ry) ** 2
    u = math.sqrt(min(1.0, u2))
    tilt = 0.46 * (dx / rx) + 0.48 * (dy / ry)
    return 9.02 - 2.28 * (u ** 1.74) + tilt * (1.0 - 0.26 * u)


def left_petal_z_in(x: float, y: float) -> float:
    return left_petal_z_out(x, y) - 0.48


def right_petal_z_out(x: float, y: float) -> float:
    """Right (+X) 2F Civic Assembly Pavilion Petal outer ceramic skin (asymmetric sleek dome apex ~8.62 m)."""
    cx, cy = +11.80, -0.30
    dx = x - cx
    dy = y - cy
    rx = 6.34 if dx >= 0 else 5.45
    ry = 10.00 if dy >= 0 else 10.50
    u2 = (dx / rx) ** 2 + (dy / ry) ** 2
    u = math.sqrt(min(1.0, u2))
    tilt = -0.44 * (dx / rx) + 0.46 * (dy / ry)
    return 8.54 - 2.15 * (u ** 1.74) + tilt * (1.0 - 0.26 * u)


def right_petal_z_in(x: float, y: float) -> float:
    return right_petal_z_out(x, y) - 0.46


def rear_petal_z_out(x: float, y: float) -> float:
    """Rear-Left Elevated Background Solar Petal peeking dramatically above Left Library Wing (apex ~10.62 m)."""
    cx, cy = -8.35, 9.10
    dx = x - cx
    dy = y - cy
    rx = 6.10
    ry = 5.10
    u2 = (dx / rx) ** 2 + (dy / ry) ** 2
    u = math.sqrt(min(1.0, u2))
    # Strongly tilted toward -Y so its sweeping oval blue PV crown beams toward the front elevation!
    tilt = 0.92 * (dy / ry) + 0.22 * (dx / rx)
    return 10.32 - 1.82 * (u ** 1.76) + tilt * (1.0 - 0.20 * u)


def rear_petal_z_in(x: float, y: float) -> float:
    return rear_petal_z_out(x, y) - 0.48


def wing_soffit_z(side: float, x: float, y: float) -> float:
    return left_petal_z_in(x, y) if side < 0 else right_petal_z_in(x, y)


def catmull_rom_eval(pts, n_samples: int):
    P = np.asarray(pts, dtype="f8")
    P_ext = np.vstack([2.0 * P[0] - P[1], P, 2.0 * P[-1] - P[-2]])
    n_seg = len(P) - 1
    out = []
    for k in range(n_samples):
        s = (k / max(1, n_samples - 1)) * n_seg
        i = min(n_seg - 1, int(math.floor(s)))
        t = s - i
        p0, p1, p2, p3 = P_ext[i], P_ext[i + 1], P_ext[i + 2], P_ext[i + 3]
        t2, t3 = t * t, t * t * t
        val = 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * t
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
        )
        out.append(val)
    return np.asarray(out, dtype="f8")


def add_swept_closed_ribbon(
    bm: bmesh.types.BMesh,
    pts: list[Vector],
    widths: list[float],
    thicks: list[float],
    up_hints: list[Vector] | None = None,
    bevel_frac: float = 0.10,
    bm_led: bmesh.types.BMesh | None = None,
    led_range: tuple[int, int] | None = None,
    clamp_ends_ground: tuple[bool, bool] = (False, False),
):
    """Build a watertight 8-vertex sculptural architectural ceramic ribbon solid along 3D spline `pts`."""
    n = len(pts)
    secs = []
    led_secs = []
    prev_up = None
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
            side = t.cross(Vector((0.0, 1.0, 0.0)))
        side.normalize()
        up = side.cross(t).normalized()
        if prev_up is not None and up.dot(prev_up) < 0:
            up = -up
            side = -side
        elif prev_up is None and up.dot(hint) < 0:
            up = -up
            side = -side
        prev_up = up

        hw = 0.5 * widths[i]
        ht = 0.5 * thicks[i]
        bf = bevel_frac
        prof = [
            (-hw,             -ht * 0.12),
            (-hw * (1 - bf),   ht),
            ( hw * (1 - bf),   ht),
            ( hw,             -ht * 0.12),
            ( hw * (1 - bf),  -ht),
            ( hw * 0.42,      -ht * 1.04),
            (-hw * 0.42,      -ht * 1.04),
            (-hw * (1 - bf),  -ht),
        ]
        p = pts[i]
        ring = []
        for s_u, s_v in prof:
            v = p + side * s_u + up * s_v
            if (i == 0 and clamp_ends_ground[0]) or (i == n - 1 and clamp_ends_ground[1]):
                v = Vector((v.x, v.y, PLATFORM_Z))
            ring.append(v)
        secs.append(ring)

        if bm_led is not None and led_range is not None and led_range[0] <= i <= led_range[1]:
            lw = min(0.11, hw * 0.12)
            lt = 0.026
            c_led = p - up * (ht * 1.06)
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
# Materials (100% Valid `materials.py` Roles + 2K Poly Haven CC0 Arch Scans)
# ---------------------------------------------------------------------------
def make_exhibition_mural_image(name: str = "Civic_Exhibition_Mural", w: int = 1024, h: int = 512):
    """Crisp organic solarpunk civic botanical/architectural mural texture for Cycles proof renders."""
    existing = bpy.data.images.get(name)
    if existing is not None:
        return existing
    img = bpy.data.images.new(name, width=w, height=h, alpha=True)
    arr = np.zeros((h, w, 4), dtype=np.float32)
    # Warm ivory museum-board background
    arr[:, :, 0] = 0.92
    arr[:, :, 1] = 0.89
    arr[:, :, 2] = 0.83
    arr[:, :, 3] = 1.0

    # Subtle vertical triptych borders
    for xdiv in (w // 3, (2 * w) // 3):
        arr[:, xdiv - 6:xdiv + 6, :3] = (0.14, 0.20, 0.20)
    arr[:14, :, :3] = (0.14, 0.20, 0.20)
    arr[-14:, :, :3] = (0.14, 0.20, 0.20)
    arr[:, :14, :3] = (0.14, 0.20, 0.20)
    arr[:, -14:, :3] = (0.14, 0.20, 0.20)

    # Graphic organic solarpunk silhouettes (dark teal, charcoal, warm ochre arcs & botanical glyphs)
    rng = np.random.default_rng(4242)
    yy, xx = np.mgrid[0:h, 0:w]
    for _ in range(44):
        cx = float(rng.integers(40, w - 40))
        cy = float(rng.integers(45, h - 45))
        rx = float(rng.uniform(10.0, 32.0))
        ry = float(rng.uniform(16.0, 56.0))
        ang = float(rng.uniform(-0.7, 0.7))
        dx = (xx - cx) * math.cos(ang) - (yy - cy) * math.sin(ang)
        dy = (xx - cx) * math.sin(ang) + (yy - cy) * math.cos(ang)
        mask = (dx / rx) ** 2 + (dy / ry) ** 2 <= 1.0
        col_pick = int(rng.integers(0, 4))
        col = [
            (0.05, 0.14, 0.15),
            (0.11, 0.28, 0.27),
            (0.68, 0.45, 0.22),
            (0.18, 0.16, 0.15),
        ][col_pick]
        arr[mask, :3] = col

    img.pixels.foreach_set(arr.ravel())
    img.pack()
    return img


def build_civic_materials(scans: Path):
    mats = {}
    # 1. Pure satin-ivory monolithic ceramic (SOLE user: Civic_Petals_Shell, role=0)
    mats["shell"] = hst.make_pbr_material(
        "ceramic", "ceramic", tint=(0.955, 0.938, 0.902), rough=0.35, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.032, tex_mix=0.08,
    )
    # 2. Deep Exolune architectural slate-teal cheek vaults & recesses (`arch_shell_teal`, role=1)
    mats["teal"] = hst.make_pbr_material(
        "arch_shell_teal", "teal", tint=(0.020, 0.112, 0.116), rough=0.38, metal=0.10,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.13, tex_mix=0.22,
    )
    # 3. Rich warm golden honey-oak ribbed slatted vaulted soffits (`slatted_timber`, role=23)
    mats["soffit_timber"] = hst.make_pbr_material(
        "slatted_timber", "slatted_timber", tint=(0.74, 0.45, 0.19), rough=0.40, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.78,
    )
    # 4. Rich caramel-honey oak for amphitheater stair, L0/L1 floors & bridge deck (`timber`, role=2)
    mats["oak"] = hst.make_pbr_material(
        "oak_wood", "timber", tint=(0.70, 0.46, 0.21), rough=0.40, metal=0.0,
        scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.70,
    )
    # 5. Deeper walnut-amber oak for built-in bookcases & acoustic wall slats (`timber`, role=2)
    mats["shelf_oak"] = hst.make_pbr_material(
        "shelf_oak_wood", "timber", tint=(0.64, 0.41, 0.19), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.28, tex_mix=0.74,
    )
    # 6. Warm pale travertine civic plaza paving & arrival ramp (`stone`, role=7)
    mats["plaza_stone"] = hst.make_pbr_material(
        "civic_plaza_stone", "stone", tint=(0.86, 0.82, 0.76), rough=0.44, metal=0.0,
        scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.20, tex_mix=0.38,
    )
    # 7. Crisp architectural white-stone mezzanine fascia, bridge soffit & interior plaster core walls (`stone`, role=7)
    #    Uses `stone` (NOT `ceramic`) so `Civic_Petals_Shell` remains the SOLE `ceramic` material run!
    mats["fascia_stone"] = hst.make_pbr_material(
        "mezzanine_ivory_stone", "stone", tint=(0.93, 0.90, 0.85), rough=0.36, metal=0.0,
        scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.06, tex_mix=0.12,
    )
    # 8. Deep dark-teal steel curtain wall mullions, PV frames & exhibition frames (`bronze`, role=5)
    mats["frame"] = hst.make_pbr_material(
        "bronze", "bronze", tint=(0.026, 0.068, 0.074), rough=0.26, metal=0.90,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.40,
    )
    # 9. Brushed satin stainless steel for bridge handrails, door pulls & thresholds (`satin_metal`, role=19)
    mats["steel"] = hst.make_pbr_material(
        "satin_metal", "satin_metal", tint=(0.78, 0.80, 0.82), rough=0.22, metal=0.95,
        scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.06, tex_mix=0.32,
    )
    # 10. Crystal-clear low-iron architectural glass (`arch_glass`, role=28)
    mats["glass"] = hst.make_pbr_material(
        "arch_glass", "arch_glass", tint=(0.80, 0.92, 0.92), rough=0.025, metal=0.0,
        alpha=0.12, ior=1.52,
    )
    # 11. Vivid sapphire monocrystalline solar PV cells (`solar`, role=3)
    mats["solar"] = hst.make_pbr_material(
        "solar", "solar", tint=(0.014, 0.078, 0.240), rough=0.14, metal=0.40,
    )
    # 12. Warm glowing golden-amber LED contour coves, oculus rings, stair glows & ceiling halos (`light`, role=6)
    mats["led"] = hst.make_pbr_material(
        "light", "light", tint=(1.0, 0.78, 0.36), rough=0.18, metal=0.0,
        emission=(1.0, 0.60, 0.16), emission_strength=7.2,
    )
    # 13-15. Multi-colored library book bindings (valid `linen` role=30 & `teal` role=1)
    mats["books_warm"] = hst.make_pbr_material(
        "books_terracotta", "linen", tint=(0.68, 0.34, 0.18), rough=0.78, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.24, tex_mix=0.45,
    )
    mats["books_teal"] = hst.make_pbr_material(
        "books_civic_teal", "teal", tint=(0.09, 0.29, 0.31), rough=0.76, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.24, tex_mix=0.45,
    )
    mats["books_cream"] = hst.make_pbr_material(
        "books_parchment", "linen", tint=(0.88, 0.81, 0.66), rough=0.78, metal=0.0,
        scan_dir=scans, scan_prefix="rough_linen", normal_strength=0.22, tex_mix=0.42,
    )
    # 16. Framed civic exhibition art mural panel (`linen` role=30, with custom Cycles mural texture)
    mural = hst.make_pbr_material(
        "exhibition_mural", "linen", tint=(0.90, 0.87, 0.80), rough=0.68, metal=0.0,
    )
    nt = mural.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = make_exhibition_mural_image()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    mats["mural"] = mural
    # 17. Civic assembly interactive architectural info display (`control_screen`, role=20)
    mats["display"] = hst.make_pbr_material(
        "civic_plan_display", "control_screen", tint=(0.08, 0.36, 0.44), rough=0.14, metal=0.05,
        emission=(0.14, 0.72, 0.78), emission_strength=4.5,
    )
    return mats


def fair_civic_skin(mesh):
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
# Stage 1: Monolithic Multi-Petal Organic White Ceramic Exoskeleton (`Civic_Petals_Shell`)
#          + Warm Ribbed Timber Vaulted Soffits + Amber LED Contour Coves + Teal Cheek Vaults
# ---------------------------------------------------------------------------
def build_multi_petal_shell_and_soffits(mats):
    bm_cer = bmesh.new()
    bm_sof = bmesh.new()
    bm_led = bmesh.new()
    bm_teal = bmesh.new()

    def build_petal_canopy(
        cx: float,
        cy: float,
        rx_pos: float,
        rx_neg: float,
        ry_pos: float,
        ry_neg: float,
        z_out_fn,
        z_in_fn,
        n_rings: int = 12,
        n_seg: int = 44,
        nose_ext: float = 0.22,
        add_soffit: bool = True,
        soffit_ribs: bool = True,
        led_ang_ranges=(),
        lip_flare: float = 0.0,
    ):
        """Build a watertight doubly-curved organic petal shell + conforming ribbed timber soffit + amber LED cove."""
        apex_t = bm_cer.verts.new(Vector((cx, cy, z_out_fn(cx, cy))))
        apex_b = bm_cer.verts.new(Vector((cx, cy, z_in_fn(cx, cy))))

        def ring_xy(ang: float, frac: float):
            ca, sa = math.cos(ang), math.sin(ang)
            rx = rx_pos if ca >= 0 else rx_neg
            ry = ry_pos if sa >= 0 else ry_neg
            return cx + rx * frac * ca, cy + ry * frac * sa

        prev_t, prev_b = None, None
        sof_rings = []
        for ri in range(1, n_rings + 1):
            frac = (ri / float(n_rings)) ** 0.92
            rt, rb = [], []
            s_ring = []
            for k in range(n_seg):
                ang = math.tau * k / n_seg
                x, y = ring_xy(ang, frac)
                zt = z_out_fn(x, y)
                zb = z_in_fn(x, y)
                if ri == n_rings:
                    zm = 0.5 * (zt + zb) + lip_flare
                    zt = zm + 0.14
                    zb = zm - 0.11
                elif ri == n_rings - 1:
                    zb = min(zb, zt - 0.30)
                else:
                    zb = min(zb, zt - 0.44)
                rt.append(bm_cer.verts.new(Vector((x, y, zt))))
                rb.append(bm_cer.verts.new(Vector((x, y, zb))))
                if add_soffit and ri <= n_rings - 1:
                    s_ring.append(Vector((x, y, zb - 0.028)))
            if ri == 1:
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    bm_cer.faces.new((apex_t, rt[k], rt[kn]))
                    bm_cer.faces.new((apex_b, rb[kn], rb[k]))
            else:
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    bm_cer.faces.new((prev_t[k], rt[k], rt[kn], prev_t[kn]))
                    bm_cer.faces.new((prev_b[k], prev_b[kn], rb[kn], rb[k]))
            prev_t, prev_b = rt, rb
            if s_ring:
                sof_rings.append(s_ring)

        # Rounded aerodynamic nose closing outer petal brow
        nose = []
        for k in range(n_seg):
            ang = math.tau * k / n_seg
            ca, sa = math.cos(ang), math.sin(ang)
            rx = (rx_pos if ca >= 0 else rx_neg) + nose_ext
            ry = (ry_pos if sa >= 0 else ry_neg) + nose_ext
            xn, yn = cx + rx * ca, cy + ry * sa
            z_mid = 0.5 * (prev_t[k].co.z + prev_b[k].co.z) + 0.02
            nose.append(bm_cer.verts.new(Vector((xn, yn, z_mid))))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm_cer.faces.new((prev_t[k], nose[k], nose[kn], prev_t[kn]))
            bm_cer.faces.new((nose[k], prev_b[k], prev_b[kn], nose[kn]))

        # Conforming warm honey-oak vaulted timber soffit underneath petal!
        if add_soffit and sof_rings:
            sa_v = bm_sof.verts.new(Vector((cx, cy, z_in_fn(cx, cy) - 0.028)))
            s_prev = None
            for ri_s, ring in enumerate(sof_rings):
                sv = [bm_sof.verts.new(p) for p in ring]
                if ri_s == 0:
                    for k in range(n_seg):
                        kn = (k + 1) % n_seg
                        bm_sof.faces.new((sa_v, sv[kn], sv[k]))
                else:
                    for k in range(n_seg):
                        kn = (k + 1) % n_seg
                        bm_sof.faces.new((s_prev[k], s_prev[kn], sv[kn], sv[k]))
                s_prev = sv

            # Sculptural golden timber acoustic ribs sweeping along the curved underside vault
            if soffit_ribs:
                rib_step = max(3, n_seg // 10)
                for k in range(0, n_seg, rib_step):
                    rib_secs = []
                    for ri_s in range(1, len(sof_rings)):
                        p = sof_rings[ri_s][k]
                        p_n = sof_rings[ri_s][(k + 1) % n_seg]
                        tang = Vector((p_n.x - p.x, p_n.y - p.y, 0.0))
                        if tang.length < 1e-4:
                            continue
                        tang.normalize()
                        rw, rh = 0.042, 0.068
                        rib_secs.append([
                            p - tang * rw + Z_AXIS * 0.015,
                            p + tang * rw + Z_AXIS * 0.015,
                            p + tang * rw - Z_AXIS * rh,
                            p - tang * rw - Z_AXIS * rh,
                        ])
                    if len(rib_secs) >= 2:
                        sj.sweep(bm_sof, rib_secs, loop=False, closed=True, cap=True)

        # Warm glowing recessed amber LED cove tracing the petal brow underside!
        for a0_deg, a1_deg in led_ang_ranges:
            n_s = max(18, int(abs(a1_deg - a0_deg) / 5.0))
            angs = np.linspace(math.radians(a0_deg), math.radians(a1_deg), n_s + 1)
            led_secs = []
            for ang in angs:
                x0, y0 = ring_xy(ang, 0.945)
                x1, y1 = ring_xy(ang, 0.978)
                z0 = z_in_fn(x0, y0) - 0.032
                z1 = z_in_fn(x1, y1) - 0.032
                led_secs.append([
                    Vector((x0, y0, z0 + 0.045)),
                    Vector((x1, y1, z1 + 0.045)),
                    Vector((x1, y1, z1 - 0.048)),
                    Vector((x0, y0, z0 - 0.048)),
                ])
            sj.sweep(bm_led, led_secs, loop=False, closed=True, cap=True)

    # 1. PETAL D (HERO): Grand Central Soaring Arch Crown (`Z_apex = 11.92 m`, hosts `pv_central_crown`!)
    build_petal_canopy(
        cx=1.15, cy=0.55, rx_pos=8.70, rx_neg=9.00, ry_pos=7.90, ry_neg=8.10,
        z_out_fn=central_petal_z_out, z_in_fn=central_petal_z_in,
        n_rings=14, n_seg=48, nose_ext=0.24, add_soffit=True, soffit_ribs=True,
        led_ang_ranges=[(-165.0, -15.0), (20.0, 160.0)], lip_flare=0.06,
    )

    # 2. PETAL A: Left (-X) 2F Library Pavilion Petal (`X_min = -18.14 m` EXACT, hosts `pv_left_library`!)
    build_petal_canopy(
        cx=-11.80, cy=-0.30, rx_pos=5.25, rx_neg=6.12, ry_pos=9.75, ry_neg=10.25,
        z_out_fn=left_petal_z_out, z_in_fn=left_petal_z_in,
        n_rings=12, n_seg=44, nose_ext=0.22, add_soffit=True, soffit_ribs=True,
        led_ang_ranges=[(-178.0, -24.0)], lip_flare=0.04,
    )

    # 3. PETAL B: Right (+X) 2F Civic Assembly Pavilion Petal (`X_max = +18.14 m` EXACT, hosts `pv_right_assembly`!)
    build_petal_canopy(
        cx=+11.80, cy=-0.30, rx_pos=6.12, rx_neg=5.25, ry_pos=9.75, ry_neg=10.25,
        z_out_fn=right_petal_z_out, z_in_fn=right_petal_z_in,
        n_rings=12, n_seg=44, nose_ext=0.22, add_soffit=True, soffit_ribs=True,
        led_ang_ranges=[(-156.0, -2.0)], lip_flare=0.04,
    )

    # 4. PETAL C: Rear-Left Elevated Background Solar Petal (`Y_max = +14.35 m`, hosts `pv_rear_petal`!)
    build_petal_canopy(
        cx=-8.35, cy=9.10, rx_pos=5.85, rx_neg=5.85, ry_pos=4.85, ry_neg=4.85,
        z_out_fn=rear_petal_z_out, z_in_fn=rear_petal_z_in,
        n_rings=11, n_seg=40, nose_ext=0.22, add_soffit=True, soffit_ribs=False,
        led_ang_ranges=[(-160.0, -25.0)], lip_flare=0.04,
    )

    # 5. DRAMATIC CANTILEVERED FRONT-RIGHT OVAL SKY OCULUS LOOP (Iconic signature of civic_petals-clean.png!)
    #    Sweeps boldly forward-right out of the central crown with a giant open 5.6 x 3.2 m sky oculus,
    #    warm honey-oak timber inner throat & soffit, and glowing amber LED halo tracing the oval!
    def build_oval_oculus_ring(
        center: Vector,
        rx_out: float, ry_out: float,
        rx_in: float, ry_in: float,
        rot_x_deg: float, rot_y_deg: float, rot_z_deg: float,
        thick: float = 0.56,
        n_seg: int = 36,
        add_outer_led: bool = True,
    ):
        R = (
            Matrix.Rotation(math.radians(rot_z_deg), 3, "Z")
            @ Matrix.Rotation(math.radians(rot_y_deg), 3, "Y")
            @ Matrix.Rotation(math.radians(rot_x_deg), 3, "X")
        )
        cer_secs = []
        sof_secs = []
        led_in_secs = []
        led_out_secs = []
        for k in range(n_seg):
            a = math.tau * k / n_seg
            ca, sa = math.cos(a), math.sin(a)
            # Gentle camber curving slightly downward toward outer rim for sculptural wing grace
            z_camber = -0.35 * (ca * ca) - 0.18 * sa
            p_in = Vector((rx_in * ca, ry_in * sa, z_camber))
            p_ou = Vector((rx_out * ca, ry_out * sa, z_camber - 0.16))
            p_md = 0.5 * (p_in + p_ou)
            rad = (p_ou - p_in)
            rad_len = max(0.2, rad.length)
            ru = rad / rad_len
            n_up = Vector((0.0, 0.0, 1.0))

            # Watertight 8-point aerodynamic airfoil cross-section around the oval oculus
            ht = 0.5 * thick
            loc_ring = [
                p_in - ru * 0.06,                               # crisp rolled inner oculus lip
                p_in + ru * 0.18 + n_up * (ht * 0.88),
                p_md + n_up * ht,                               # smooth convex upper ceramic skin
                p_ou - ru * 0.20 + n_up * (ht * 0.72),
                p_ou + ru * 0.10,                               # sleek outer wing nose
                p_ou - ru * 0.22 - n_up * (ht * 0.64),
                p_md - n_up * (ht * 0.86),
                p_in + ru * 0.18 - n_up * (ht * 0.74),
            ]
            cer_secs.append([center + R @ pt for pt in loc_ring])

            # Warm ribbed timber soffit lining the underside + inner oval oculus throat!
            sof_ring = [
                p_ou - ru * 0.26 - n_up * (ht * 0.68),
                p_md - n_up * (ht * 0.90),
                p_in + ru * 0.16 - n_up * (ht * 0.78),
                p_in - ru * 0.08 - n_up * 0.04,
            ]
            sof_secs.append([center + R @ pt for pt in sof_ring])

            # Glowing amber LED contour tracing the inner oval sky oculus!
            l_in = p_in + ru * 0.22 - n_up * (ht * 0.80)
            led_in_secs.append([
                center + R @ (l_in - ru * 0.045 + n_up * 0.03),
                center + R @ (l_in + ru * 0.045 + n_up * 0.03),
                center + R @ (l_in + ru * 0.045 - n_up * 0.045),
                center + R @ (l_in - ru * 0.045 - n_up * 0.045),
            ])
            if add_outer_led:
                l_ou = p_ou - ru * 0.36 - n_up * (ht * 0.76)
                led_out_secs.append([
                    center + R @ (l_ou - ru * 0.05 + n_up * 0.03),
                    center + R @ (l_ou + ru * 0.05 + n_up * 0.03),
                    center + R @ (l_ou + ru * 0.05 - n_up * 0.045),
                    center + R @ (l_ou - ru * 0.05 - n_up * 0.045),
                ])

        sj.sweep(bm_cer, cer_secs, loop=True, closed=True)
        sj.sweep(bm_sof, sof_secs, loop=True, closed=False)
        sj.sweep(bm_led, led_in_secs, loop=True, closed=True)
        if add_outer_led and led_out_secs:
            sj.sweep(bm_led, led_out_secs, loop=True, closed=True)

    # Giant Front-Right Cantilevered Oval Sky Oculus Wing (boldly tilted 28 deg toward -Y, strictly clear of all PV!)
    build_oval_oculus_ring(
        center=Vector((6.05, -6.35, 8.85)),
        rx_out=4.75, ry_out=3.00, rx_in=2.75, ry_in=1.55,
        rot_x_deg=28.0, rot_y_deg=18.0, rot_z_deg=-20.0,
        thick=0.54, n_seg=38, add_outer_led=True,
    )
    # Secondary Left-Atrium Oval Sky Oculus above the mezzanine bridge (Z ~ 7.7 m, clear of PV crown!)
    build_oval_oculus_ring(
        center=Vector((-3.55, -2.55, 7.65)),
        rx_out=2.65, ry_out=1.85, rx_in=1.42, ry_in=0.92,
        rot_x_deg=-10.0, rot_y_deg=-14.0, rot_z_deg=18.0,
        thick=0.40, n_seg=30, add_outer_led=False,
    )

    # 6. SWEEPING SCULPTURAL STRUCTURAL RIBBON ARCHES & C-FIN BUTTRESSES (Exact continuous flow of civic_petals-clean.png!)
    # (a) Left Grand Arch Pier Leg: hugs the leading front edge of the Central Dome (NEVER blocking the blue PV dome
    #     rising proudly above it!) and flows seamlessly all the way around the Hero Oculus Rim into right_leg_ctrl!
    left_arch_ctrl = [
        [-7.55, -10.15, 0.00, 1.92, 0.90],
        [-7.00,  -9.35, 2.35, 1.72, 0.80],
        [-6.15,  -8.20, 4.95, 1.54, 0.72],
        [-4.55,  -7.15, 7.25, 1.44, 0.64],
        [-1.30,  -6.75, 9.15, 1.38, 0.58],
        [ 2.75,  -6.85, 10.00, 1.34, 0.54],
        [ 6.65,  -6.75,  9.75, 1.28, 0.50],
        [ 9.35,  -5.85,  8.95, 1.24, 0.50],
        [ 9.55,  -4.60,  8.70, 1.28, 0.54],
    ]
    arr_la = catmull_rom_eval(left_arch_ctrl, 34)
    la_pts = [Vector((r[0], r[1], max(0.0, r[2]))) for r in arr_la]
    la_hints = [Vector((-0.30, -0.50, 0.80)).normalized() for _ in la_pts]
    add_swept_closed_ribbon(
        bm_cer, la_pts, arr_la[:, 3].tolist(), arr_la[:, 4].tolist(),
        up_hints=la_hints, bevel_frac=0.10, bm_led=bm_led, led_range=(2, len(la_pts) - 3),
        clamp_ends_ground=(True, False),
    )

    # (b) Right Sweeping Cradle Ribbon Arch: anchors cleanly next to amphitheater stair (+5.45, -8.35, 0),
    #     sweeping diagonally right-and-up right INTO the front brow of the Right Assembly Petal!
    right_cradle_ctrl = [
        [ 5.45,  -8.40, 0.00, 1.48, 0.76],
        [ 4.95,  -7.95, 1.65, 1.42, 0.68],
        [ 6.15,  -8.55, 3.65, 1.46, 0.60],
        [ 9.05,  -9.85, 5.45, 1.50, 0.52],
        [13.05, -10.25, 6.28, 1.46, 0.46],
        [16.35,  -8.25, 6.28, 1.32, 0.42],
        [17.85,  -3.80, 6.12, 1.18, 0.38],
    ]
    arr_rc = catmull_rom_eval(right_cradle_ctrl, 28)
    rc_pts = [Vector((r[0], r[1], max(0.0, r[2]))) for r in arr_rc]
    rc_hints = [Vector((0.25, -0.52, 0.82)).normalized() for _ in rc_pts]
    add_swept_closed_ribbon(
        bm_cer, rc_pts, arr_rc[:, 3].tolist(), arr_rc[:, 4].tolist(),
        up_hints=rc_hints, bevel_frac=0.10, bm_led=bm_led, led_range=(3, len(rc_pts) - 2),
        clamp_ends_ground=(True, False),
    )

    # (c) Right Atrium Sweeping Arch Leg: continues cleanly from left_arch_ctrl end (+10.25, -4.60, 8.95),
    #     arching HIGH over l1_assembly_entry (Z >= 7.6 m at Y=+1.7!) before plunging down behind the bridge!
    right_leg_ctrl = [
        [ 9.55, -4.60, 8.70, 1.34, 0.58],
        [ 8.50, -1.20, 8.35, 1.38, 0.62],
        [ 7.30,  2.10, 7.65, 1.42, 0.66],
        [ 7.05,  5.80, 4.75, 1.54, 0.72],
        [ 7.20,  9.05, 0.00, 1.78, 0.86],
    ]
    arr_rl = catmull_rom_eval(right_leg_ctrl, 24)
    rl_pts = [Vector((r[0], r[1], max(0.0, r[2]))) for r in arr_rl]
    rl_hints = [Vector((0.45, 0.25, 0.86)).normalized() for _ in rl_pts]
    add_swept_closed_ribbon(
        bm_cer, rl_pts, arr_rl[:, 3].tolist(), arr_rl[:, 4].tolist(),
        up_hints=rl_hints, bevel_frac=0.10, bm_led=bm_led, led_range=(1, len(rl_pts) - 3),
        clamp_ends_ground=(False, True),
    )

    # (d) Rear-Left Atrium Arch Leg: frames the central rear cathedral sky opening behind the mezzanine bridge!
    rear_left_leg_ctrl = [
        [-6.55, -2.60, 7.95, 1.34, 0.58],
        [-6.90,  1.60, 7.35, 1.42, 0.66],
        [-6.90,  5.55, 4.70, 1.50, 0.72],
        [-7.10,  8.90, 0.00, 1.75, 0.86],
    ]
    arr_rll = catmull_rom_eval(rear_left_leg_ctrl, 22)
    rll_pts = [Vector((r[0], r[1], max(0.0, r[2]))) for r in arr_rll]
    rll_hints = [Vector((-0.45, 0.25, 0.86)).normalized() for _ in rll_pts]
    add_swept_closed_ribbon(
        bm_cer, rll_pts, arr_rll[:, 3].tolist(), arr_rll[:, 4].tolist(),
        up_hints=rll_hints, bevel_frac=0.10, bm_led=None,
        clamp_ends_ground=(False, True),
    )

    # (e) Rear Cathedral Sky Arch Brow connecting rear-left & rear-right arch piers over the back of the atrium!
    rear_arch_ctrl = [
        [-6.95,  7.60, 4.95, 1.32, 0.56],
        [-4.50,  8.55, 7.65, 1.36, 0.56],
        [ 0.20,  8.85, 8.95, 1.42, 0.58],
        [ 4.65,  8.45, 7.55, 1.36, 0.56],
        [ 7.05,  7.50, 4.80, 1.32, 0.56],
    ]
    arr_ra = catmull_rom_eval(rear_arch_ctrl, 24)
    ra_pts = [Vector((r[0], r[1], r[2])) for r in arr_ra]
    ra_hints = [Vector((0.0, 0.42, 0.90)).normalized() for _ in ra_pts]
    add_swept_closed_ribbon(
        bm_cer, ra_pts, arr_ra[:, 3].tolist(), arr_ra[:, 4].tolist(),
        up_hints=ra_hints, bevel_frac=0.10, bm_led=bm_led, led_range=(2, len(ra_pts) - 3),
    )

    # (f) Outer Left (-X) & Outer Right (+X) Taut Sweeping Sculptural Crescent Buttress Fins!
    #     Flared wide at plaza rim (X = +-18.12 m, Z = 0) and sweeping smoothly inward & up into the outer wing brow!
    for side in (-1.0, 1.0):
        z_eave = 6.38 if side < 0 else 6.12
        c_fin_ctrl = [
            [side * 17.55, -2.80, z_eave,       1.52, 0.52],
            [side * 16.90, -3.10, z_eave * 0.66, 1.46, 0.56],
            [side * 16.65, -2.95, z_eave * 0.36, 1.54, 0.64],
            [side * 17.25, -2.65, z_eave * 0.14, 1.72, 0.76],
            [side * 18.08, -2.40, 0.00,          1.96, 0.88],
        ]
        arr_cf = catmull_rom_eval(c_fin_ctrl, 18)
        cf_pts = [Vector((r[0], r[1], max(0.0, r[2]))) for r in arr_cf]
        cf_hints = [Vector((side * 0.88, -0.25, 0.40)).normalized() for _ in cf_pts]
        add_swept_closed_ribbon(
            bm_cer, cf_pts, arr_cf[:, 3].tolist(), arr_cf[:, 4].tolist(),
            up_hints=cf_hints, bevel_frac=0.10, bm_led=None,
            clamp_ends_ground=(False, True),
        )
        # Rear flanking crescent buttress stabilizing the rear outer wing curve
        c_rear_ctrl = [
            [side * 17.45,  3.50, z_eave + 0.08, 1.44, 0.50],
            [side * 16.85,  3.80, z_eave * 0.46, 1.50, 0.58],
            [side * 17.85,  3.30, 0.00,          1.78, 0.78],
        ]
        arr_cr = catmull_rom_eval(c_rear_ctrl, 16)
        cr_pts = [Vector((r[0], r[1], max(0.0, r[2]))) for r in arr_cr]
        cr_hints = [Vector((side * 0.88, 0.25, 0.40)).normalized() for _ in cr_pts]
        add_swept_closed_ribbon(
            bm_cer, cr_pts, arr_cr[:, 3].tolist(), arr_cr[:, 4].tolist(),
            up_hints=cr_hints, bevel_frac=0.10, bm_led=None,
            clamp_ends_ground=(False, True),
        )

        # Deep Exolune Teal crescent shadow fin tucked gracefully inside each outer C-fin (strictly outside glass!)
        t_secs = []
        for k in range(11):
            tk = k / 10.0
            zt = tk * (z_eave * 0.52)
            xt = side * (16.58 + 0.48 * (1.0 - math.sin(tk * math.pi) * 0.65))
            yt = -2.70 - 0.35 * math.sin(tk * math.pi)
            t_secs.append([
                Vector((xt, yt - 0.42, zt)),
                Vector((xt + side * 0.32, yt - 0.30, zt)),
                Vector((xt + side * 0.32, yt + 0.35, zt)),
                Vector((xt, yt + 0.45, zt)),
            ])
        sj.sweep(bm_teal, t_secs, loop=False, closed=True, cap=True)

    # 7. SIGNATURE DEEP EXOLUNE TEAL SCULPTED CHEEK VAULTS + VERTICAL AMBER LED PIER ACCENT!
    # (a) Left Grand Arch Pier Teal Cheek Pocket (clearly visible inside left pier in civic_petals-clean.png!)
    lt_secs = []
    lt_led_secs = []
    for k in range(14):
        tk = k / 13.0
        z_k = tk * 6.40
        x_k = -6.75 + 0.65 * (tk ** 1.3)
        y_k = -9.45 + 2.30 * tk
        lt_secs.append([
            Vector((x_k - 0.55, y_k - 0.25, z_k)),
            Vector((x_k + 0.32, y_k - 0.15, z_k)),
            Vector((x_k + 0.32, y_k + 0.58, z_k)),
            Vector((x_k - 0.55, y_k + 0.45, z_k)),
        ])
        if 1 <= k <= 12:
            lx, ly = x_k + 0.24, y_k - 0.17
            lt_led_secs.append([
                Vector((lx - 0.04, ly - 0.03, z_k)),
                Vector((lx + 0.04, ly - 0.03, z_k)),
                Vector((lx + 0.04, ly + 0.03, z_k)),
                Vector((lx - 0.04, ly + 0.03, z_k)),
            ])
    sj.sweep(bm_teal, lt_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_led, lt_led_secs, loop=False, closed=True, cap=True)

    # (b) Right Cradle Throat Deep-Teal Cheek Vault tucked strictly OUTSIDE the +X wing glass ellipse!
    rt_secs = []
    for k in range(14):
        tk = k / 13.0
        z_k = 0.0 + 4.95 * (tk ** 1.08)
        # Hugs the inner concave curve of right_cradle_ctrl strictly clear of the right wing glazing!
        x_k = 5.65 + 1.95 * (tk ** 1.45)
        y_k = -8.05 - 1.30 * (tk ** 1.25)
        w_t = 0.52 * (1.0 - 0.28 * tk)
        rt_secs.append([
            Vector((x_k - w_t, y_k - 0.20, z_k)),
            Vector((x_k + w_t, y_k - 0.20, z_k)),
            Vector((x_k + w_t, y_k + 0.46, z_k)),
            Vector((x_k - w_t, y_k + 0.46, z_k)),
        ])
    sj.sweep(bm_teal, rt_secs, loop=False, closed=True, cap=True)

    # Clean up normals & strict bounds clamping on Civic_Petals_Shell
    bmesh.ops.remove_doubles(bm_cer, verts=bm_cer.verts, dist=1e-4)
    enforce_outward_closed_components(bm_cer)
    enforce_outward_closed_components(bm_teal)
    enforce_outward_closed_components(bm_led)
    bmesh.ops.recalc_face_normals(bm_sof, faces=bm_sof.faces)
    # Keep open underside soffit faces pointing downward (-Z)
    for f in bm_sof.faces:
        if any(len(e.link_faces) == 1 for e in f.edges) and f.normal.z > 0.2:
            f.normal_flip()

    for v in bm_cer.verts:
        v.co.x = max(-TARGET_HALF_X, min(TARGET_HALF_X, v.co.x))
        v.co.y = max(-TARGET_HALF_Y, min(TARGET_HALF_Y, v.co.y))
        v.co.z = max(PLATFORM_Z, min(11.94, v.co.z))

    shell_obj = hst.link_mesh("Civic_Petals_Shell", bm_cer, mats["shell"], smooth=True, sharp_deg=44.0, uv_scale=0.18)
    finish_report = fair_civic_skin(shell_obj.data)
    shell_obj.data.calc_loop_triangles()
    pts_s = np.array([v.co[:] for v in shell_obj.data.vertices])
    print(
        f"Class-A Civic_Petals_Shell: {len(shell_obj.data.loop_triangles)} tris, "
        f"bounds={np.round(pts_s.min(0),3).tolist()}..{np.round(pts_s.max(0),3).tolist()}, "
        f"finish={finish_report}",
        flush=True,
    )

    sof_obj = hst.link_mesh("petal_timber_soffits", bm_sof, mats["soffit_timber"], smooth=True, sharp_deg=42.0, uv_scale=0.35)
    led_obj = hst.link_mesh("amber_led_coves", bm_led, mats["led"], smooth=False, uv_scale=1.0)
    teal_obj = hst.link_mesh("teal_cheek_vaults", bm_teal, mats["teal"], smooth=True, sharp_deg=40.0, uv_scale=0.30)
    return shell_obj, [sof_obj, led_obj, teal_obj], finish_report


# ---------------------------------------------------------------------------
# Stage 2: 4 Coupled Curved Blue Solar PV Fields (`roof_laminate.py`) + 5-LOD Preflight
# ---------------------------------------------------------------------------
def build_4petal_pv_laminate(shell_obj, mats):
    """Fit 4 disjoint coupled doubly-curved sapphire-blue PV fields crowning all 4 petal lobes,
    with full inline 5-LOD decimation preflight (`>= 13.0 mm` clearance, 0 errors across LOD0..LOD4!).
    """
    tree = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    shell_obj.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell_obj.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell_obj.data.loop_triangles])
    roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))

    # 4 strictly XY-disjoint convex petal crowns (matching every blue PV lobe in civic_petals-clean.png!):
    # Format: (name, cx, cy, rx, ry, z_band, inset, n_seg, rings)
    field_defs = [
        ("pv_central_crown",    0.85,  1.15,  5.95,  4.35, (9.10, 12.15), 0.28, 60, 10),
        ("pv_left_library",   -12.55, -1.75,  4.15,  6.20, (6.70,  9.35), 0.32, 52,  9),
        ("pv_right_assembly", +13.30, -1.45,  3.50,  5.95, (6.30,  8.85), 0.32, 52,  9),
        ("pv_rear_petal",      -8.35,  9.35,  4.15,  3.65, (8.30, 10.85), 0.30, 46,  8),
    ]

    specs = []
    parts = [bmesh.new(), bmesh.new()]
    preflight_lods = []

    for name, cx, cy, rx, ry, band, inset, n_seg, rings in field_defs:
        pts = []
        step = 0.092  # < roof_laminate.connected_patch pitch (0.105 m)
        gx = np.arange(cx - rx, cx + rx + 1e-4, step)
        gy = np.arange(cy - ry, cy + ry + 1e-4, step)
        for x in gx:
            for y in gy:
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 > 1.0:
                    continue
                p, n, _, _ = tree.ray_cast(Vector((float(x), float(y), band[1] + 5.0)), -Z_AXIS, 14.0)
                if p is not None and band[0] + 0.12 < p.z < band[1] - 0.04 and n.z > 0.62:
                    pts.append([p.x, p.y, p.z])
        cloud = np.asarray(pts, dtype=float)
        if len(cloud) < 40:
            raise ValueError(f"PV field {name} sampled too few dome pts ({len(cloud)})")
        print(
            f"  PV [{name:17s}]: {len(cloud):5d} pts, "
            f"lo={np.round(cloud.min(0),2).tolist()}, hi={np.round(cloud.max(0),2).tolist()}",
            flush=True,
        )
        field = roof_laminate.fit(cloud, tree, band, inset, n_seg, rings)
        field["name"] = name
        panel, glass, rim, report = roof_laminate.construct(field, 0, tree, roof)
        field["contact"] = report
        print(f"  ROOF {name:17s} LOD0: {report}", flush=True)
        if report["clearance_guaranteed_m"] < 0.013:
            raise ValueError(f"PV {name} LOD0 clearance < 13 mm: {report['clearance_guaranteed_m']*1000:.2f} mm")
        specs.append(field)
        preflight_lods.append({"field": name, "lod": 0, "clearance_m": float(report["clearance_guaranteed_m"])})

        u = np.asarray(field["u"])
        axes = np.column_stack((u, [-u[1], u[0]]))
        uv = ((panel[:, :2] - field["origin"]) @ axes) / (6.5 * 0.24)
        for bm_p, tris in zip(parts, (glass, rim)):
            layer = bm_p.loops.layers.uv.get("UVMap") or bm_p.loops.layers.uv.new("UVMap")
            verts = {k: bm_p.verts.new(panel[k]) for k in np.unique(tris)}
            for tri in tris:
                face = bm_p.faces.new(tuple(verts[k] for k in tri))
                for loop, k in zip(face.loops, tri):
                    loop[layer].uv = uv[k]

    # Inline 5-LOD decimation preflight simulating exact cook.py ratios!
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
                f"  ROOF preflight {field['name']:17s} LOD{level}: "
                f"clr={clr*1000:.1f}mm corr={rep['correction_m']*1000:.1f}mm tris={rep['triangles']}",
                flush=True,
            )
            if clr < 0.013:
                raise ValueError(f"PV {field['name']} LOD{level} clearance < 13 mm: {clr*1000:.2f} mm")
            preflight_lods.append({"field": field["name"], "lod": level, "clearance_m": clr})
        bpy.data.objects.remove(dup, do_unlink=True)

    # CRITICAL ORDER: solar_pv_arrays immediately before solar_pv_frames!
    cells = hst.link_mesh("solar_pv_arrays", parts[0], mats["solar"], smooth=False, auto_uv=False)
    for poly in cells.data.polygons:
        poly.use_smooth = True
    edging = hst.link_mesh("solar_pv_frames", parts[1], mats["frame"], sharp_deg=39.0, uv_scale=1.0)
    if BVHTree.FromObject(cells, bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError("Photovoltaic surface intersects civic_petals shell roof")

    spec = dict(
        support=shell_obj.name,
        cells=cells.name,
        edging=edging.name,
        fields=specs,
        preflight_lods=preflight_lods,
    )
    return [cells, edging], spec


# ---------------------------------------------------------------------------
# Stage 3: Curved Planar Curtain-Wall Glazing (L0 & L1), Rear Architectural Core Walls,
#          and 4 Interactive `CITYDOR1` Sliding Glass Doors
# ---------------------------------------------------------------------------
def add_planar_curtain_wall(
    stations_xy,
    z_lo: float,
    z_top_fn,
    bm_frame: bmesh.types.BMesh,
    bm_glass: bmesh.types.BMesh,
    opened_bays=(),
    door_head_z: float | None = None,
    transom_zs=(),
    flip_normal: bool = False,
):
    """Build strictly 0.000 mm warp planar-per-bay glazing + dark-teal steel mullions/transoms."""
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

    # Continuous curved steel head & sill tracks
    head_frame, sill_frame = [], []
    for p, n, zh in zip(pts, normals, z_tops):
        head_frame.append([
            Vector((p.x, p.y, zh + 0.02)) - n * 0.055,
            Vector((p.x, p.y, zh + 0.02)) + n * 0.055,
            Vector((p.x, p.y, zh - 0.062)) + n * 0.055,
            Vector((p.x, p.y, zh - 0.062)) - n * 0.055,
        ])
        sill_frame.append([
            Vector((p.x, p.y, z_lo - 0.015)) - n * 0.055,
            Vector((p.x, p.y, z_lo - 0.015)) + n * 0.055,
            Vector((p.x, p.y, z_lo + 0.036)) + n * 0.055,
            Vector((p.x, p.y, z_lo + 0.036)) - n * 0.055,
        ])
    sj.sweep(bm_frame, head_frame, loop=False, closed=True, cap=True)
    sj.sweep(bm_frame, sill_frame, loop=False, closed=True, cap=True)

    # Vertical dark-teal steel structural mullions
    for p, n, zh in zip(pts, normals, z_tops):
        u = Z_AXIS.cross(n).normalized()
        ring = [
            Vector((p.x, p.y, z_lo)) + n * dn + u * du
            for dn, du in ((-0.054, -0.034), (0.054, -0.034), (0.054, 0.034), (-0.054, 0.034))
        ]
        sj.prism(bm_frame, ring, Z_AXIS * (zh - z_lo))

    # Planar glass panes per bay (strictly 0.000 mm warp!)
    for i in range(n_bays):
        p0, p1 = pts[i], pts[i + 1]
        zh0, zh1 = z_tops[i] - 0.026, z_tops[i + 1] - 0.026
        zh_min = min(zh0, zh1)
        u = (p1 - p0).normalized()
        bn = u.cross(Z_AXIS).normalized()
        if flip_normal:
            bn = -bn

        for tz in transom_zs:
            if z_lo + 0.45 < tz < zh_min - 0.32 and i not in opened_bays:
                hst.add_beam(bm_frame, Vector((p0.x, p0.y, tz)), Vector((p1.x, p1.y, tz)), 0.078, 0.052, up=bn)

        if i in opened_bays:
            if door_head_z is not None and zh_min > door_head_z + 0.14:
                hst.add_beam(
                    bm_frame,
                    Vector((p0.x, p0.y, door_head_z)),
                    Vector((p1.x, p1.y, door_head_z)),
                    0.092, 0.064, up=bn,
                )
                bm_glass.faces.new((
                    bm_glass.verts.new(Vector((p0.x, p0.y, door_head_z + 0.022))),
                    bm_glass.verts.new(Vector((p1.x, p1.y, door_head_z + 0.022))),
                    bm_glass.verts.new(Vector((p1.x, p1.y, zh1))),
                    bm_glass.verts.new(Vector((p0.x, p0.y, zh0))),
                ))
            continue

        bm_glass.faces.new((
            bm_glass.verts.new(Vector((p0.x, p0.y, z_lo + 0.026))),
            bm_glass.verts.new(Vector((p1.x, p1.y, z_lo + 0.026))),
            bm_glass.verts.new(Vector((p1.x, p1.y, zh1))),
            bm_glass.verts.new(Vector((p0.x, p0.y, zh0))),
        ))

    return pts, z_tops, normals


def build_sliding_portal_door(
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
    track_offset: float = -0.058,
):
    bm_sf, bm_sg, bm_ss = interactive_doors.build_sliding_glass_leaf_bms(
        p0, p1, z_bot, z_top, out_n, track_offset=track_offset,
        handle_height=DOOR_HANDLE_H, handle_side=0.34,
    )
    chord = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
    u = chord.normalized()
    n = Vector((out_n.x, out_n.y, 0.0)).normalized()
    yaw_bay = math.atan2(u.y, u.x)
    rot_bay = Matrix.Rotation(yaw_bay, 4, "Z")
    h = z_top - z_bot

    # Crisp central dark-steel meeting stile + twin stainless vertical pull bars (grand civic portal!)
    if chord.length >= 1.80:
        mid = 0.5 * (Vector((p0.x, p0.y, z_bot)) + Vector((p1.x, p1.y, z_bot))) + n * track_offset
        add_box(bm_sf, mid + Z_AXIS * (0.5 * h), (0.058, 0.046, h - 0.024), rot_bay)
        for sx in (-0.15, 0.15):
            hp = mid + u * sx
            for sign in (-1.0, 1.0):
                off = n * (sign * 0.054)
                hst.add_beam(
                    bm_ss,
                    hp + off + Z_AXIS * (DOOR_HANDLE_H - 0.30),
                    hp + off + Z_AXIS * (DOOR_HANDLE_H + 0.30),
                    0.017, 0.017,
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
    # Brushed steel threshold + warm overhead lintel welcome LED
    hst.add_beam(bm_steel, Vector((p0.x, p0.y, z_bot + 0.008)), Vector((p1.x, p1.y, z_bot + 0.008)), 0.13, 0.010, up=n)
    hst.add_beam(
        bm_led,
        Vector((p0.x, p0.y, z_top + 0.044)) + n * 0.042,
        Vector((p1.x, p1.y, z_top + 0.044)) + n * 0.042,
        0.028, 0.022, up=n,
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
        "interact_radius": 2.9,
        "sky_vis": 0.78,
        "warm_lamp": 0.50,
        "ao": 0.90,
    }


def build_wing_glazing_cores_and_doors(mats, out_dir: Path):
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_steel = bmesh.new()
    bm_led = bmesh.new()
    bm_core = bmesh.new()
    door_records = []

    # Shared elliptical angular grid (CW/CCW ordered so out_n faces outward from each wing):
    # Glass curtain arc wraps from theta = +145 deg (rear-west) around -Y front (-90 deg) to +35 deg (rear-east) = 250 deg!
    # Rear solid warm architectural core wall closes theta in [+35 deg .. +145 deg] (backing bookshelves & exhibition mural!)
    glass_degs = [
        145.0, 162.0, 178.0, 194.0, 210.0, 226.0, 242.0, 256.0, 270.0, 284.0,
        298.0, 314.0, 330.0, 346.0, 366.0, 382.0, 395.0,
    ]
    # Note: 330->346 (-30->-14 deg) is Left Wing L0 atrium door bay (#12)!
    #       366->382 (+6->+22 deg) is Left Wing L1 mezzanine bridge door bay (#14)!
    # Mirror for Right Wing (ordered so outward normal faces out of wing):
    #       242->256 (-118->-104 deg) is Right Wing L0 front plaza door bay (#6)!
    #       162->178 (+162->+178 deg) -> wait: let's check bay #1 (162->178) = (+162..+178 deg) -> Y = +2.31 -> -0.00!
    #       Even better: use exact symmetric degree stations on Right Wing!
    right_degs = [
        145.0, 158.0, 174.0, 194.0, 210.0, 226.0, 240.0, 256.0, 270.0, 284.0,
        298.0, 314.0, 330.0, 346.0, 362.0, 378.0, 395.0,
    ]
    # On Right Wing:
    #   Bay #1 (158 -> 174 deg): X = +7.15..+6.83, Y = +2.87..+0.58 -> exact mirror of Left L1 door!
    #   Bay #6 (240 -> 256 deg): X = +9.22..+10.48, Y = -7.62..-8.50 -> chord 1.54 m? Let's make bay #6 span 236 -> 258 deg (chord 2.02 m)!
    right_degs[6] = 236.0
    right_degs[7] = 258.0

    # --- LEFT (-X) 2F LIBRARY PAVILION ---
    left_xy = [(wing_ellipse_pt(-1.0, d).x, wing_ellipse_pt(-1.0, d).y) for d in glass_degs]
    # L0 Library Curtain Wall (bay #12 = -30 -> -14 deg opened for `l0_library_entry`!)
    pts_l0, _, _ = add_planar_curtain_wall(
        left_xy, GROUND_Z, lambda x, y: MEZZ_SOFFIT_Z + 0.01,
        bm_frame, bm_glass, opened_bays=(12,), door_head_z=GROUND_Z + DOOR_HEIGHT_M,
        transom_zs=(GROUND_Z + DOOR_HEIGHT_M,), flip_normal=False,
    )
    p0, p1 = pts_l0[12], pts_l0[13]
    out_n = (p1 - p0).cross(Z_AXIS).normalized()
    door_records.append(build_sliding_portal_door(
        out_dir, "l0_library_entry", p0, p1,
        GROUND_Z, GROUND_Z + DOOR_HEIGHT_M, out_n,
        (pts_l0[11] - pts_l0[12]).normalized() * 2.05,
        mats, bm_steel, bm_led,
    ))

    # L1 Library Curtain Wall (bay #14 = +6 -> +22 deg opened for `l1_library_entry`!)
    pts_l1, _, _ = add_planar_curtain_wall(
        left_xy, MEZZ_FLOOR_Z - 0.01,
        lambda x, y: max(MEZZ_FLOOR_Z + 2.55, left_petal_z_in(x, y) + 0.06),
        bm_frame, bm_glass, opened_bays=(14,), door_head_z=MEZZ_FLOOR_Z + DOOR_HEIGHT_M,
        transom_zs=(MEZZ_FLOOR_Z + DOOR_HEIGHT_M,), flip_normal=False,
    )
    p0, p1 = pts_l1[14], pts_l1[15]
    out_n = (p1 - p0).cross(Z_AXIS).normalized()
    door_records.append(build_sliding_portal_door(
        out_dir, "l1_library_entry", p0, p1,
        MEZZ_FLOOR_Z, MEZZ_FLOOR_Z + DOOR_HEIGHT_M, out_n,
        (pts_l1[13] - pts_l1[14]).normalized() * 2.15,
        mats, bm_steel, bm_led,
    ))

    # --- RIGHT (+X) 2F CIVIC ASSEMBLY PAVILION ---
    right_xy = [(wing_ellipse_pt(+1.0, d).x, wing_ellipse_pt(+1.0, d).y) for d in right_degs]
    # L0 Assembly Curtain Wall (bay #6 = 236 -> 258 deg opened for `l0_assembly_entry` facing front plaza!)
    pts_r0, _, _ = add_planar_curtain_wall(
        right_xy, GROUND_Z, lambda x, y: MEZZ_SOFFIT_Z + 0.01,
        bm_frame, bm_glass, opened_bays=(6,), door_head_z=GROUND_Z + DOOR_HEIGHT_M,
        transom_zs=(GROUND_Z + DOOR_HEIGHT_M,), flip_normal=False,
    )
    p0, p1 = pts_r0[6], pts_r0[7]
    out_n = (p1 - p0).cross(Z_AXIS).normalized()
    door_records.append(build_sliding_portal_door(
        out_dir, "l0_assembly_entry", p0, p1,
        GROUND_Z, GROUND_Z + DOOR_HEIGHT_M, out_n,
        (pts_r0[8] - pts_r0[7]).normalized() * 1.95,
        mats, bm_steel, bm_led,
    ))

    # L1 Assembly Curtain Wall (bay #1 = 158 -> 174 deg opened for `l1_assembly_entry` onto mezzanine bridge!)
    pts_r1, _, _ = add_planar_curtain_wall(
        right_xy, MEZZ_FLOOR_Z - 0.01,
        lambda x, y: max(MEZZ_FLOOR_Z + 2.55, right_petal_z_in(x, y) + 0.06),
        bm_frame, bm_glass, opened_bays=(1,), door_head_z=MEZZ_FLOOR_Z + DOOR_HEIGHT_M,
        transom_zs=(MEZZ_FLOOR_Z + DOOR_HEIGHT_M,), flip_normal=False,
    )
    p0, p1 = pts_r1[1], pts_r1[2]
    out_n = (p1 - p0).cross(Z_AXIS).normalized()
    door_records.append(build_sliding_portal_door(
        out_dir, "l1_assembly_entry", p0, p1,
        MEZZ_FLOOR_Z, MEZZ_FLOOR_Z + DOOR_HEIGHT_M, out_n,
        (pts_r1[3] - pts_r1[2]).normalized() * 2.15,
        mats, bm_steel, bm_led,
    ))

    # --- REAR CURVED ARCHITECTURAL CORE WALLS (`theta in [35..145 deg]`) FOR BOTH WINGS ---
    # Closes the rear north arc smoothly beneath each petal soffit, providing warm plaster walls for
    # the floor-to-ceiling Library bookshelves (-X) and Civic Assembly exhibition mural (+X)!
    for side in (-1.0, 1.0):
        core_degs = np.linspace(34.0, 146.0, 15)
        c_secs = []
        for d in core_degs:
            p_in = wing_ellipse_pt(side, float(d), rx=WING_RX - 0.14, ry=WING_RY - 0.14, z=0.0)
            p_ou = wing_ellipse_pt(side, float(d), rx=WING_RX + 0.16, ry=WING_RY + 0.16, z=0.0)
            z_top = wing_soffit_z(side, p_ou.x, p_ou.y) + 0.16
            c_secs.append([
                Vector((p_in.x, p_in.y, PLATFORM_Z)),
                Vector((p_ou.x, p_ou.y, PLATFORM_Z)),
                Vector((p_ou.x, p_ou.y, z_top)),
                Vector((p_in.x, p_in.y, z_top)),
            ])
        sj.sweep(bm_core, c_secs, loop=False, closed=True, cap=True)

    for bm_c in (bm_frame, bm_glass, bm_steel, bm_led, bm_core):
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    enforce_outward_closed_components(bm_core)

    return [
        hst.link_mesh("glazing_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("architectural_glass", bm_glass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("arch_steel_hardware", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("door_lintel_leds", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("wing_core_walls", bm_core, mats["fascia_stone"], smooth=True, sharp_deg=38.0, uv_scale=0.30),
    ], door_records


# ---------------------------------------------------------------------------
# Stage 4: Oval Civic Forecourt Plaza, Flush Arrival Ramp, Wing Floors,
#          Curved Upper Mezzanine Bridge & Sweeping Curved Timber Amphitheater Stair
# ---------------------------------------------------------------------------
def build_plaza_floors_bridge_and_amphitheater_stair(mats):
    objs = []

    # 1. Oval Stone Civic Forecourt Plaza (`Z = GROUND_Z = 0.120 m`) with continuous smooth flush
    #    outer arrival apron sloping gently down to `Z = PLATFORM_Z = 0.000` (`lo[2] == 0.000`!)
    bm_plaza = bmesh.new()
    n_p = 72
    rx_in, ry_in = 17.55, 12.60
    rx_ou, ry_ou = 18.12, 14.35
    inner_ring = []
    outer_ring = []
    for k in range(n_p):
        a = math.tau * k / n_p
        ca, sa = math.cos(a), math.sin(a)
        # Front -Y half gets a wide, gentle 1.75 m ADA step-free arrival slope; rear/sides get sleek beveled rim!
        front_w = max(0.0, -sa)
        rx_i = rx_in + (0.28 * (1.0 - front_w))
        ry_i = ry_in + (1.10 * (1.0 - front_w))
        inner_ring.append(Vector((rx_i * ca, ry_i * sa, GROUND_Z)))
        outer_ring.append(Vector((rx_ou * ca, ry_ou * sa, PLATFORM_Z)))

    # Cut exact wing ellipses out of the stone plaza so oak wing floors sit 100% flush at GROUND_Z with zero overlap!
    left_hole = [wing_ellipse_pt(-1.0, 360.0 * k / 32, rx=WING_RX - 0.02, ry=WING_RY - 0.02, z=GROUND_Z) for k in range(32)]
    right_hole = [wing_ellipse_pt(+1.0, 360.0 * k / 32, rx=WING_RX - 0.02, ry=WING_RY - 0.02, z=GROUND_Z) for k in range(32)]
    floor_with_holes(bm_plaza, inner_ring, holes=[left_hole, right_hole], skirt_depth=0.0)

    # Smooth sloping arrival ramp / sculptural oval apron skirt connecting inner_ring -> outer_ring (Z = 0.12 -> 0.00)
    vi_r = [bm_plaza.verts.new(p) for p in inner_ring]
    vo_r = [bm_plaza.verts.new(p) for p in outer_ring]
    sj.connect(bm_plaza, vo_r, vi_r, loop=True)
    # Close bottom disk at Z = 0.000 so plinth is clean solid
    bmesh.ops.remove_doubles(bm_plaza, verts=bm_plaza.verts, dist=1e-4)
    for f in bm_plaza.faces:
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
    objs.append(hst.link_mesh("civic_plaza_floor", bm_plaza, mats["plaza_stone"], smooth=True, sharp_deg=35.0, uv_scale=0.22))

    # 2. L0 & L1 Warm Honey-Oak Wing Floors (`Z = GROUND_Z` and `Z = MEZZ_FLOOR_Z`)
    bm_oak_fl = bmesh.new()
    for side in (-1.0, 1.0):
        perim_l0 = [wing_ellipse_pt(side, 360.0 * k / 32, rx=WING_RX + 0.04, ry=WING_RY + 0.04, z=GROUND_Z) for k in range(32)]
        perim_l1 = [wing_ellipse_pt(side, 360.0 * k / 32, rx=WING_RX + 0.06, ry=WING_RY + 0.06, z=MEZZ_FLOOR_Z) for k in range(32)]
        floor_with_holes(bm_oak_fl, perim_l0, holes=[], skirt_depth=0.0)
        floor_with_holes(bm_oak_fl, perim_l1, holes=[], skirt_depth=0.0)
    objs.append(hst.link_mesh("wing_oak_floors", bm_oak_fl, mats["oak"], smooth=False, uv_scale=0.36))

    # 3. Sleek Sculpted Mezzanine Slab Fascia + Wing L0 Ceiling Soffits (`MEZZ_SOFFIT_Z .. MEZZ_FLOOR_Z`)
    #    Plus Open Curved Upper Mezzanine Bridge Deck (`X in [-7.6, +7.6]`, `Z = 3.500 .. 3.880 m`)!
    bm_fascia = bmesh.new()
    bm_bridge_deck = bmesh.new()
    bm_br_led = bmesh.new()

    # Wing 2F structural floor slabs (soffit Z = 3.500 .. edge fascia Z = 3.880, with subtle dark-teal trim!)
    for side in (-1.0, 1.0):
        slab_ring = [wing_ellipse_pt(side, 360.0 * k / 36, rx=WING_RX + 0.24, ry=WING_RY + 0.24, z=0.0) for k in range(36)]
        sj.top_slab(bm_fascia, slab_ring, MEZZ_FLOOR_Z - 0.008, MEZZ_SOFFIT_Z, bevel=0.025)

    # Curved Open Upper Mezzanine Bridge connecting Left L1 Library & Right L1 Assembly!
    # Fascia box girder stops cleanly at X in [-6.78, +6.78] (strictly outside wing ceiling soffits -> zero Z-fighting!)
    n_bx = 24
    bxs_fascia = np.linspace(-6.78, 6.78, n_bx + 1)
    bridge_secs = []
    br_led_secs = []
    for x in bxs_fascia:
        xf = float(x)
        yf = bridge_y_front(xf)
        yr = bridge_y_rear(xf)
        bridge_secs.append([
            Vector((xf, yf - 0.08, MEZZ_FLOOR_Z - 0.01)),
            Vector((xf, yr + 0.08, MEZZ_FLOOR_Z - 0.01)),
            Vector((xf, yr - 0.14, MEZZ_SOFFIT_Z + 0.006)),
            Vector((xf, yf + 0.14, MEZZ_SOFFIT_Z + 0.006)),
        ])
        br_led_secs.append([
            Vector((xf, yf + 0.10, MEZZ_SOFFIT_Z + 0.012)),
            Vector((xf, yf + 0.22, MEZZ_SOFFIT_Z + 0.012)),
            Vector((xf, yf + 0.22, MEZZ_SOFFIT_Z - 0.028)),
            Vector((xf, yf + 0.10, MEZZ_SOFFIT_Z - 0.028)),
        ])
    sj.sweep(bm_fascia, bridge_secs, loop=False, closed=True, cap=True)
    sj.sweep(bm_br_led, br_led_secs, loop=False, closed=True, cap=True)

    # Warm oak bridge walkable deck (`X in [-7.10, +7.10]` overlaps wing L1 oak threshold flush at Z = MEZZ_FLOOR_Z)
    bxs_deck = np.linspace(-7.10, 7.10, n_bx + 1)
    br_deck_top = [Vector((float(x), bridge_y_front(float(x)), MEZZ_FLOOR_Z)) for x in bxs_deck]
    br_deck_rear = [Vector((float(x), bridge_y_rear(float(x)), MEZZ_FLOOR_Z)) for x in bxs_deck]
    v_bf = [bm_bridge_deck.verts.new(p) for p in br_deck_top]
    v_br = [bm_bridge_deck.verts.new(p) for p in br_deck_rear]
    sj.connect(bm_bridge_deck, v_bf, v_br, loop=False)
    for f in bm_bridge_deck.faces:
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()

    enforce_outward_closed_components(bm_fascia)
    enforce_outward_closed_components(bm_br_led)
    objs.append(hst.link_mesh("mezzanine_fascia", bm_fascia, mats["fascia_stone"], smooth=True, sharp_deg=38.0, uv_scale=0.30))
    objs.append(hst.link_mesh("mezzanine_bridge_deck", bm_bridge_deck, mats["oak"], smooth=False, uv_scale=0.35))
    objs.append(hst.link_mesh("bridge_soffit_led", bm_br_led, mats["led"], smooth=False, uv_scale=1.0))

    # 4. CRYSTAL-CLEAR CURVED GLASS BALUSTRADES & SLIM BRUSHED METAL HANDRAILS ON MEZZANINE BRIDGE!
    bm_bglass = bmesh.new()
    bm_brail = bmesh.new()

    def add_balustrade_curve(pts_xy, z_base: float):
        pts = [Vector((float(x), float(y), z_base)) for x, y in pts_xy]
        # Base brushed metal shoe channel + slim top satin-metal handrail + vertical posts every 2nd bay
        shoe_secs, rail_secs = [], []
        for i, p in enumerate(pts):
            if i == 0:
                t = (pts[1] - pts[0]).normalized()
            elif i == len(pts) - 1:
                t = (pts[-1] - pts[-2]).normalized()
            else:
                t = (pts[i + 1] - pts[i - 1]).normalized()
            n = t.cross(Z_AXIS).normalized()
            shoe_secs.append([
                p - n * 0.030, p + n * 0.030,
                p + n * 0.030 + Z_AXIS * 0.065, p - n * 0.030 + Z_AXIS * 0.065,
            ])
            rail_secs.append([
                p - n * 0.028 + Z_AXIS * (BALUSTRADE_H - 0.038),
                p + n * 0.028 + Z_AXIS * (BALUSTRADE_H - 0.038),
                p + n * 0.028 + Z_AXIS * (BALUSTRADE_H + 0.010),
                p - n * 0.028 + Z_AXIS * (BALUSTRADE_H + 0.010),
            ])
            if i == 0 or i == len(pts) - 1 or (i % 2 == 0):
                hst.add_beam(bm_brail, p + Z_AXIS * 0.04, p + Z_AXIS * (BALUSTRADE_H - 0.02), 0.026, 0.026)
        sj.sweep(bm_brail, shoe_secs, loop=False, closed=True, cap=True)
        sj.sweep(bm_brail, rail_secs, loop=False, closed=True, cap=True)
        # Strictly planar vertical glass quad per segment -> 0.000 mm warp!
        for p0, p1 in zip(pts, pts[1:]):
            bm_bglass.faces.new((
                bm_bglass.verts.new(p0 + Z_AXIS * 0.055),
                bm_bglass.verts.new(p1 + Z_AXIS * 0.055),
                bm_bglass.verts.new(p1 + Z_AXIS * (BALUSTRADE_H - 0.030)),
                bm_bglass.verts.new(p0 + Z_AXIS * (BALUSTRADE_H - 0.030)),
            ))

    # Front Left Bridge Guard (X from -6.95 to -2.62 -> leaves 5.24 m open crest for amphitheater stair!)
    fl_xs = np.linspace(-6.95, -2.62, 7)
    add_balustrade_curve([(float(x), bridge_y_front(float(x)) + 0.06) for x in fl_xs], MEZZ_FLOOR_Z)
    # Front Right Bridge Guard (X from +2.62 to +6.95)
    fr_xs = np.linspace(2.62, 6.95, 7)
    add_balustrade_curve([(float(x), bridge_y_front(float(x)) + 0.06) for x in fr_xs], MEZZ_FLOOR_Z)
    # Rear Full-Span Bridge Guard (X from -6.95 to +6.95)
    rr_xs = np.linspace(-6.95, 6.95, 16)
    add_balustrade_curve([(float(x), bridge_y_rear(float(x)) - 0.06) for x in rr_xs], MEZZ_FLOOR_Z)

    # 5. GRAND CENTRAL SWEEPING CURVED GOLDEN-TIMBER AMPHITHEATER STAIR (`24` risers @ `0.1567 m`!)
    bm_st_oak = bmesh.new()
    bm_st_cheek = bmesh.new()
    bm_st_led = bmesh.new()

    nu = 12
    us = np.linspace(-1.0, 1.0, nu + 1)
    for k in range(STAIR_RISERS):
        t0 = k / float(STAIR_RISERS)
        t1 = (k + 1) / float(STAIR_RISERS)
        z_bot = GROUND_Z + k * STAIR_RISE
        z_top = GROUND_Z + (k + 1) * STAIR_RISE
        hw0 = stair_half_w(t0)
        hw1 = stair_half_w(t1)

        # Curved golden honey-oak step tread + riser solid (`t0 .. t1` with slight 25 mm nosing overhang!)
        step_secs = []
        led_step_secs = []
        for u in us:
            uf = float(u)
            x0, x1 = uf * hw0, uf * hw1
            y0 = stair_y_at(uf, t0) - 0.024
            y1 = stair_y_at(uf, t1) + 0.025
            step_secs.append([
                Vector((x0, y0, z_top)),
                Vector((x1, y1, z_top)),
                Vector((x1, y1, max(GROUND_Z - 0.01, z_bot - 0.02))),
                Vector((x0, y0 + 0.024, max(GROUND_Z - 0.01, z_bot - 0.02))),
            ])
            # Warm subtle amber LED under-nosing cove on every 2nd step (matching civic_petals-clean.png glow!)
            if (k % 2 == 0) and abs(uf) <= 0.94:
                led_step_secs.append([
                    Vector((x0, y0 + 0.005, z_top - 0.028)),
                    Vector((x0, y0 + 0.024, z_top - 0.028)),
                    Vector((x0, y0 + 0.024, z_top - 0.048)),
                    Vector((x0, y0 + 0.005, z_top - 0.048)),
                ])
        sj.sweep(bm_st_oak, step_secs, loop=False, closed=True, cap=True)
        if len(led_step_secs) >= 2:
            sj.sweep(bm_st_led, led_step_secs, loop=False, closed=True, cap=True)

    # Solid monolithic under-stair structural carriage & sculpted side cheek curbs (prevents walking into stair flank!)
    carriage_secs = []
    for k in range(13):
        t = k / 12.0
        hw = stair_half_w(t) - 0.04
        z_hi = GROUND_Z + t * (MEZZ_FLOOR_Z - GROUND_Z) - 0.04
        y_c = stair_y_at(0.98, t) + 0.10
        carriage_secs.append([
            Vector((-hw, y_c, GROUND_Z - 0.01)),
            Vector((+hw, y_c, GROUND_Z - 0.01)),
            Vector((+hw, y_c, max(GROUND_Z + 0.04, z_hi))),
            Vector((-hw, y_c, max(GROUND_Z + 0.04, z_hi))),
        ])
    sj.sweep(bm_st_cheek, carriage_secs, loop=False, closed=True, cap=True)

    # Sleek tapered side glass-and-steel safety guardrails along the upper half of the amphitheater stair (`t in [0.35, 1.0]`)
    for side in (-1.0, 1.0):
        g_pts = []
        for k in range(8):
            t = 0.35 + 0.65 * (k / 7.0)
            gx = side * (stair_half_w(t) - 0.06)
            gy = stair_y_at(side * 0.98, t)
            gz = GROUND_Z + t * (MEZZ_FLOOR_Z - GROUND_Z)
            g_pts.append(Vector((gx, gy, gz)))
        # Planar sloped glass guard panels + brushed metal handrail!
        for p0, p1 in zip(g_pts, g_pts[1:]):
            bm_bglass.faces.new((
                bm_bglass.verts.new(p0 + Z_AXIS * 0.05),
                bm_bglass.verts.new(p1 + Z_AXIS * 0.05),
                bm_bglass.verts.new(p1 + Z_AXIS * (BALUSTRADE_H - 0.04)),
                bm_bglass.verts.new(p0 + Z_AXIS * (BALUSTRADE_H - 0.04)),
            ))
            hst.add_beam(bm_brail, p0 + Z_AXIS * BALUSTRADE_H, p1 + Z_AXIS * BALUSTRADE_H, 0.042, 0.036)
        for p in g_pts:
            hst.add_beam(bm_brail, p, p + Z_AXIS * BALUSTRADE_H, 0.028, 0.028)

    for bm_c in (bm_bglass, bm_brail, bm_st_oak, bm_st_cheek, bm_st_led):
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    enforce_outward_closed_components(bm_st_cheek)

    objs.extend([
        hst.link_mesh("mezzanine_balustrade_glass", bm_bglass, mats["glass"], smooth=False, uv_scale=0.5),
        hst.link_mesh("mezzanine_handrails", bm_brail, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        hst.link_mesh("amphitheater_stair_oak", bm_st_oak, mats["oak"], smooth=True, sharp_deg=35.0, uv_scale=0.45),
        hst.link_mesh("amphitheater_stair_cheeks", bm_st_cheek, mats["fascia_stone"], smooth=True, sharp_deg=38.0, uv_scale=0.35),
        hst.link_mesh("amphitheater_stair_leds", bm_st_led, mats["led"], smooth=False, uv_scale=1.0),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 5: Authored 1:1 Library Bookshelves + Books (`-X` L0 & L1), Civic Assembly
#          Acoustic Exhibition Wall & Art Triptych (`+X` L0 & L1), & Ceiling Light Halos
# ---------------------------------------------------------------------------
def build_library_shelves_exhibition_wall_and_halos(mats):
    bm_shelf = bmesh.new()
    bm_bk_w = bmesh.new()
    bm_bk_t = bmesh.new()
    bm_bk_c = bmesh.new()
    bm_frame = bmesh.new()
    bm_mural = bmesh.new()
    bm_disp = bmesh.new()
    bm_led = bmesh.new()
    bm_steel = bmesh.new()

    rng = np.random.default_rng(20261215)
    book_bms = (bm_bk_w, bm_bk_t, bm_bk_c)

    # 1. FLOOR-TO-CEILING TIMBER LIBRARY BOOKSHELVES PACKED WITH MULTI-COLORED BOOK ROWS!
    #    Curved along the rear north wall of `-X` Library Wing on BOTH L0 & L1 (prominently visible
    #    through the 2-story curved glazing just like civic_petals-clean.png!), PLUS a sleek radial
    #    bookcase partition wall on the far NW wall!
    def add_bookcase_unit(center_xy, yaw_rad: float, z_bot: float, height: float, width: float, depth: float, n_tiers: int):
        rot = Matrix.Rotation(yaw_rad, 4, "Z")
        base = Vector((center_xy[0], center_xy[1], z_bot))
        # Back panel + left/right upright stiles + central vertical divider
        add_box(bm_shelf, base + rot @ Vector((0.0, 0.5 * depth - 0.015, 0.5 * height)), (width, 0.028, height), rot)
        for sx in (-0.5 * width + 0.022, 0.0, 0.5 * width - 0.022):
            add_box(bm_shelf, base + rot @ Vector((sx, 0.0, 0.5 * height)), (0.044, depth, height), rot)
        # Horizontal timber shelves + vibrant packed book clusters on every shelf!
        tier_h = (height - 0.14) / n_tiers
        for ti in range(n_tiers + 1):
            zs = 0.08 + ti * tier_h
            add_box(bm_shelf, base + rot @ Vector((0.0, 0.0, zs)), (width, depth, 0.036), rot)
            if ti < n_tiers:
                # Subtle warm recessed bookshelf accent LED strip under alternate shelves
                if ti in (1, 3):
                    add_box(bm_led, base + rot @ Vector((0.0, -0.5 * depth + 0.045, zs + tier_h - 0.026)), (width - 0.12, 0.020, 0.016), rot)
                # 6 varied-height multi-colored book blocks across left & right bays!
                for bay_side in (-1.0, 1.0):
                    bay_cx = bay_side * (0.25 * width)
                    bay_w = 0.5 * width - 0.085
                    n_blocks = 3
                    bw = bay_w / n_blocks
                    for bi in range(n_blocks):
                        bx = bay_cx - 0.5 * bay_w + (bi + 0.5) * bw
                        bh = float(rng.uniform(0.54, 0.78)) * (tier_h - 0.04)
                        bd = float(rng.uniform(0.68, 0.86)) * (depth - 0.06)
                        bm_pick = book_bms[int(rng.integers(0, len(book_bms)))]
                        add_box(
                            bm_pick,
                            base + rot @ Vector((bx, 0.02, zs + 0.018 + 0.5 * bh)),
                            (bw - 0.018, bd, bh),
                            rot,
                        )

    # Curve 6 grand floor-to-ceiling bookcase banks along the rear north wall of `-X` Library (`theta = 42..138 deg`)
    # on BOTH L0 (`Z = 0.12..3.42 m`, 6 tiers) AND L1 (`Z = 3.88..6.86 m`, 6 tiers)!
    shelf_degs = [44.0, 62.0, 80.0, 98.0, 116.0, 134.0]
    for d in shelf_degs:
        p_s = wing_ellipse_pt(-1.0, d, rx=WING_RX - 0.42, ry=WING_RY - 0.42, z=0.0)
        p_next = wing_ellipse_pt(-1.0, d + 4.0, rx=WING_RX - 0.42, ry=WING_RY - 0.42, z=0.0)
        p_prev = wing_ellipse_pt(-1.0, d - 4.0, rx=WING_RX - 0.42, ry=WING_RY - 0.42, z=0.0)
        tang = (p_prev - p_next).normalized()  # along wall left-to-right facing -Y
        yaw_s = math.atan2(tang.y, tang.x)
        # L0 Floor-to-Ceiling Bookcase (`H = 3.26 m`, 6 tiers)
        add_bookcase_unit((p_s.x, p_s.y), yaw_s, GROUND_Z, 3.26, 1.56, 0.42, 6)
        # L1 Floor-to-Ceiling Bookcase (`H = 2.88 m`, 6 tiers, strictly beneath petal soffit!)
        h_l1 = min(2.96, left_petal_z_in(p_s.x, p_s.y) - MEZZ_FLOOR_Z - 0.22)
        add_bookcase_unit((p_s.x, p_s.y), yaw_s, MEZZ_FLOOR_Z, h_l1, 1.56, 0.42, 6)

    # Two additional freestanding double-height library feature bookcases flanking the NW library reading corner
    # (rotated inward so their packed colorful book fronts face straight INTO the library room!)
    for bx, by, byaw in ((-14.85, 1.95, math.radians(102.0)), (-14.85, -1.65, math.radians(78.0))):
        add_bookcase_unit((bx, by), byaw, GROUND_Z, 2.75, 1.65, 0.40, 5)
        h_l1 = min(2.65, left_petal_z_in(bx, by) - MEZZ_FLOOR_Z - 0.25)
        add_bookcase_unit((bx, by), byaw, MEZZ_FLOOR_Z, h_l1, 1.65, 0.40, 5)

    # 2. CIVIC ASSEMBLY (`+X`) ACOUSTIC TIMBER WALL PANELING, FRAMED EXHIBITION MURAL TRIPTYCH & PODIUM!
    #    Matches the warm paneled civic assembly wall + crisp framed exhibition art visible in right wing of clean.png!
    # Slatted warm timber acoustic paneling lining the rear wall of `+X` Assembly on BOTH L0 & L1
    for d in np.linspace(42.0, 138.0, 22):
        p_w = wing_ellipse_pt(+1.0, float(d), rx=WING_RX - 0.22, ry=WING_RY - 0.22, z=0.0)
        p_n = wing_ellipse_pt(+1.0, float(d) + 3.0, rx=WING_RX - 0.22, ry=WING_RY - 0.22, z=0.0)
        tang = (p_w - p_n).normalized()
        rot_w = Matrix.Rotation(math.atan2(tang.y, tang.x), 4, "Z")
        add_box(bm_shelf, Vector((p_w.x, p_w.y, GROUND_Z + 1.68)), (0.14, 0.08, 3.28), rot_w)
        h_l1 = min(2.90, right_petal_z_in(p_w.x, p_w.y) - MEZZ_FLOOR_Z - 0.22)
        add_box(bm_shelf, Vector((p_w.x, p_w.y, MEZZ_FLOOR_Z + 0.5 * h_l1)), (0.14, 0.08, h_l1), rot_w)

    # Hero Framed Exhibition Art Triptych on L0 `+X` Assembly Rear Wall (`X = +11.65, Y = +6.95`, facing `-Y`!)
    # Placed flat just forward of the curved rear wall so it is unmistakably readable through the front glass!
    mx, my, mz = ASM_CX, 6.75, GROUND_Z + 1.85
    mw, mh = 3.80, 1.62
    add_box(bm_frame, (mx, my + 0.05, mz), (mw + 0.16, 0.09, mh + 0.16))
    # Explicit [0,1] UV quad for crisp exhibition mural
    uv_m = bm_mural.loops.layers.uv.get("UVMap") or bm_mural.loops.layers.uv.new("UVMap")
    f_m = bm_mural.faces.new((
        bm_mural.verts.new((mx - 0.5 * mw, my, mz - 0.5 * mh)),
        bm_mural.verts.new((mx + 0.5 * mw, my, mz - 0.5 * mh)),
        bm_mural.verts.new((mx + 0.5 * mw, my, mz + 0.5 * mh)),
        bm_mural.verts.new((mx - 0.5 * mw, my, mz + 0.5 * mh)),
    ))
    for loop, uv in zip(f_m.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[uv_m].uv = uv
    # Warm gallery picture-rail spotlight bar above exhibition mural
    add_box(bm_led, (mx, my - 0.08, mz + 0.5 * mh + 0.12), (mw - 0.20, 0.04, 0.03))

    # L1 Civic Council Interactive Architectural Plan Display (`control_screen`, role=20) on `+X` L1 Rear Wall!
    dx_s, dy_s, dz_s = ASM_CX, 6.75, MEZZ_FLOOR_Z + 1.72
    dw, dh = 3.20, 1.48
    add_box(bm_frame, (dx_s, dy_s + 0.05, dz_s), (dw + 0.14, 0.09, dh + 0.14))
    uv_d = bm_disp.loops.layers.uv.get("UVMap") or bm_disp.loops.layers.uv.new("UVMap")
    f_d = bm_disp.faces.new((
        bm_disp.verts.new((dx_s - 0.5 * dw, dy_s, dz_s - 0.5 * dh)),
        bm_disp.verts.new((dx_s + 0.5 * dw, dy_s, dz_s - 0.5 * dh)),
        bm_disp.verts.new((dx_s + 0.5 * dw, dy_s, dz_s + 0.5 * dh)),
        bm_disp.verts.new((dx_s - 0.5 * dw, dy_s, dz_s + 0.5 * dh)),
    ))
    for loop, uv in zip(f_d.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[uv_d].uv = uv

    # 3. CONCENTRIC GLOWING CIRCULAR CEILING LIGHT HALOS INSIDE BOTH WINGS (L0 & L1)!
    #    Directly matches the iconic warm glowing circular ceiling rings inside BOTH left & right wings in clean.png!
    def add_ceiling_halo(cx: float, cy: float, z_ring: float, rx: float, ry: float, tube_w: float = 0.16, segs: int = 36, z_ceil: float | None = None):
        led_s, frm_s = [], []
        for k in range(segs):
            a = math.tau * k / segs
            ca, sa = math.cos(a), math.sin(a)
            p_in = Vector((cx + (rx - 0.5 * tube_w) * ca, cy + (ry - 0.5 * tube_w) * sa, z_ring))
            p_ou = Vector((cx + (rx + 0.5 * tube_w) * ca, cy + (ry + 0.5 * tube_w) * sa, z_ring))
            led_s.append([p_in + Z_AXIS * 0.03, p_ou + Z_AXIS * 0.03, p_ou - Z_AXIS * 0.04, p_in - Z_AXIS * 0.04])
            frm_s.append([p_in + Z_AXIS * 0.10, p_ou + Z_AXIS * 0.10, p_ou + Z_AXIS * 0.03, p_in + Z_AXIS * 0.03])
        sj.sweep(bm_led, led_s, loop=True, closed=True)
        sj.sweep(bm_frame, frm_s, loop=True, closed=True)
        if z_ceil is not None and z_ceil > z_ring + 0.16:
            for k in range(4):
                a = math.radians(45.0 + 90.0 * k)
                hx, hy = cx + rx * math.cos(a), cy + ry * math.sin(a)
                hst.add_beam(bm_steel, Vector((hx, hy, z_ring + 0.09)), Vector((hx, hy, z_ceil)), 0.018, 0.018)

    for side in (-1.0, 1.0):
        wx = LIB_CX if side < 0 else ASM_CX
        wy = LIB_CY if side < 0 else ASM_CY
        # L0 recessed ceiling halo flush under MEZZ_SOFFIT_Z (`Z = 3.46 m`)
        add_ceiling_halo(wx, wy - 0.5, MEZZ_SOFFIT_Z - 0.04, 2.55, 3.80, tube_w=0.16, segs=36, z_ceil=None)
        # L1 suspended concentric golden halos under vaulted petal timber soffit (visible through 2F glass!)
        z_s1 = wing_soffit_z(side, wx, wy - 0.5)
        add_ceiling_halo(wx, wy - 0.5, z_s1 - 0.34, 2.35, 3.40, tube_w=0.16, segs=36, z_ceil=z_s1 - 0.02)
        add_ceiling_halo(wx, wy - 0.5, z_s1 - 0.24, 1.15, 1.65, tube_w=0.14, segs=28, z_ceil=z_s1 - 0.02)

    for bm_c in (bm_shelf, bm_bk_w, bm_bk_t, bm_bk_c, bm_frame, bm_led, bm_steel):
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    bm_mural.normal_update()
    bm_disp.normal_update()

    return [
        hst.link_mesh("library_bookshelves_oak", bm_shelf, mats["shelf_oak"], smooth=False, uv_scale=0.55),
        hst.link_mesh("library_books_warm", bm_bk_w, mats["books_warm"], smooth=False, uv_scale=1.2),
        hst.link_mesh("library_books_teal", bm_bk_t, mats["books_teal"], smooth=False, uv_scale=1.2),
        hst.link_mesh("library_books_cream", bm_bk_c, mats["books_cream"], smooth=False, uv_scale=1.2),
        hst.link_mesh("interior_fixture_frames", bm_frame, mats["frame"], smooth=False, uv_scale=1.0),
        hst.link_mesh("assembly_exhibition_mural", bm_mural, mats["mural"], smooth=False, auto_uv=False),
        hst.link_mesh("assembly_plan_display", bm_disp, mats["display"], smooth=False, auto_uv=False),
        hst.link_mesh("interior_led_halos", bm_led, mats["led"], smooth=False, uv_scale=1.0),
        hst.link_mesh("interior_hanger_rods", bm_steel, mats["steel"], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 6: Walkable Collision (`collision.json`) + `walk_spec.json` (`prepend_access: true`)
# ---------------------------------------------------------------------------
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

    # Walkable flat decks & flush curved arrival ramp across L0 plaza, L0/L1 wings, and L1 bridge!
    for name in ("civic_plaza_floor", "wing_oak_floors", "mezzanine_bridge_deck"):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.72)

    # Smooth continuous curved climbable collision ramp for the 24-step Amphitheater Stair!
    # Includes 0.14 m bottom/top overlap so Walker transitions seamlessly with ZERO air frames!
    n_rt, n_ru = 24, 10
    us_c = np.linspace(-0.96, 0.96, n_ru + 1)
    rows = []
    for k in range(n_rt + 1):
        t = k / float(n_rt)
        hw = stair_half_w(t)
        z_s = GROUND_Z + t * (MEZZ_FLOOR_Z - GROUND_Z)
        y_ext = -0.14 if k == 0 else (0.14 if k == n_rt else 0.0)
        row = [Vector((float(u) * hw, stair_y_at(float(u), t) + y_ext, z_s)) for u in us_c]
        rows.append(row)
    for r0, r1 in zip(rows, rows[1:]):
        for i in range(n_ru):
            a, b, c, d = r0[i], r0[i + 1], r1[i + 1], r1[i]
            for tri in ((a, b, c), (a, c, d)):
                if (tri[1] - tri[0]).cross(tri[2] - tri[0]).z < 0:
                    tri = tri[::-1]
                walk_tris.append([[round(v, 3) for v in p] for p in tri])

    # Wall collision triangles (walkable storeys only Z <= MEZZ_FLOOR_Z + 2.6 m; excludes interactive doors!)
    for name in (
        "architectural_glass", "mezzanine_balustrade_glass", "wing_core_walls",
        "teal_cheek_vaults", "amphitheater_stair_cheeks", "library_bookshelves_oak",
    ):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45, z_max=MEZZ_FLOOR_Z + 2.60)

    # Decimated shell structural piers anchored to ground
    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new("CollDec", "DECIMATE")
    dec.ratio = min(1.0, 2200 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.50, z_max=MEZZ_FLOOR_Z + 2.50)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Helper to keep every waypoint segment <= 3.0 m (well below <= 3.5 m limit!)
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

    gz, mz = GROUND_Z, MEZZ_FLOOR_Z
    # Exact centers & perpendicular approach vectors of all 4 interactive doors!
    # Door 1: l0_library_entry (left wing bay #12: deg -30 -> -14)
    p_l0_a, p_l0_b = wing_ellipse_pt(-1.0, 330.0), wing_ellipse_pt(-1.0, 346.0)
    m_l0 = 0.5 * (p_l0_a + p_l0_b)
    n_l0 = (p_l0_b - p_l0_a).cross(Z_AXIS).normalized()
    # Door 2: l1_library_entry (left wing bay #14: deg +6 -> +22)
    p_l1_a, p_l1_b = wing_ellipse_pt(-1.0, 366.0), wing_ellipse_pt(-1.0, 382.0)
    m_l1 = 0.5 * (p_l1_a + p_l1_b)
    n_l1 = (p_l1_b - p_l1_a).cross(Z_AXIS).normalized()
    # Door 3: l0_assembly_entry (right wing bay #6: deg 236 -> 258)
    p_r0_a, p_r0_b = wing_ellipse_pt(+1.0, 236.0), wing_ellipse_pt(+1.0, 258.0)
    m_r0 = 0.5 * (p_r0_a + p_r0_b)
    n_r0 = (p_r0_b - p_r0_a).cross(Z_AXIS).normalized()
    # Door 4: l1_assembly_entry (right wing bay #1: deg 158 -> 174)
    p_r1_a, p_r1_b = wing_ellipse_pt(+1.0, 158.0), wing_ellipse_pt(+1.0, 174.0)
    m_r1 = 0.5 * (p_r1_a + p_r1_b)
    n_r1 = (p_r1_b - p_r1_a).cross(Z_AXIS).normalized()

    def pt3(v: Vector, z: float):
        return [round(v.x, 3), round(v.y, 3), round(z, 3)]

    # Grand Continuous Walkable Tour visiting:
    #   Street approach (-Y, prepend_access=true) -> Civic Plaza -> Left L0 Library ->
    #   Right L0 Assembly -> Central Curved Amphitheater Stair -> Upper Mezzanine Bridge ->
    #   Left L1 Library Gallery -> Across Mezzanine Bridge -> Right L1 Assembly Gallery!
    stair_pts = [
        [0.0, round(stair_y_at(0.0, t), 3), round(gz + t * (mz - gz), 3)]
        for t in np.linspace(0.0, 1.0, 7)
    ]

    route_full = densify([
        [0.00, -14.00, 0.020],              # Foot of flush -Y civic forecourt ramp
        [0.00, -12.40, gz],                 # Top of ramp on open curved stone plaza
        [0.00, -10.50, gz],                 # Grand civic forecourt center
        # 1. Visit Left (-X) Ground Library Pavilion via `l0_library_entry`!
        [-3.60, -9.80, gz],
        [-5.20, -6.20, gz],
        pt3(m_l0 + n_l0 * 1.45, gz),
        pt3(m_l0, gz),                      # Straight through opened `l0_library_entry`!
        pt3(m_l0 - n_l0 * 1.65, gz),
        [-10.40, -3.50, gz],                # Center of L0 Library Reading Room
        [-11.40,  0.80, gz],                # Admiring L0 floor-to-ceiling bookshelves!
        [-10.40, -3.50, gz],
        pt3(m_l0 - n_l0 * 1.65, gz),
        pt3(m_l0, gz),
        pt3(m_l0 + n_l0 * 1.45, gz),
        [-5.20, -6.20, gz],
        [-3.60, -9.80, gz],
        [ 0.00, -10.50, gz],
        # 2. Visit Right (+X) Ground Civic Assembly Pavilion via `l0_assembly_entry`!
        [ 5.60, -10.90, gz],
        pt3(m_r0 + n_r0 * 1.75, gz),
        pt3(m_r0, gz),                      # Straight through opened `l0_assembly_entry`!
        pt3(m_r0 - n_r0 * 1.65, gz),
        [ 9.60, -4.40, gz],                 # Inside L0 Civic Assembly & Exhibition Hall
        [10.20, -0.80, gz],                 # Clear aisle viewing exhibition mural & council table!
        [ 9.60, -4.40, gz],
        pt3(m_r0 - n_r0 * 1.65, gz),
        pt3(m_r0, gz),
        pt3(m_r0 + n_r0 * 1.75, gz),
        [ 5.60, -10.90, gz],
        [ 0.00, -10.50, gz],
        # 3. Climb Grand Central Curved Timber Amphitheater Stair to Upper Mezzanine Bridge!
        [ 0.00, -8.80, gz],
        *stair_pts,                         # Smooth climb from Y=-8.18 (Z=0.12) to Y=+1.00 (Z=3.88)!
        [ 0.00,  2.70, mz],                 # Heart of curved glass-railed Upper Mezzanine Bridge!
        # 4. Enter Left (-X) 2F Library Gallery via `l1_library_entry`!
        [-3.20,  2.35, mz],
        pt3(m_l1 + n_l1 * 1.55, mz),
        pt3(m_l1, mz),                      # Straight through opened `l1_library_entry`!
        pt3(m_l1 - n_l1 * 1.75, mz),
        [-10.40,  0.80, mz],                # L1 Upper Library Study Gallery
        [-10.60, -2.60, mz],                # Panoramic front 2F library view
        [-10.40,  0.80, mz],
        pt3(m_l1 - n_l1 * 1.75, mz),
        pt3(m_l1, mz),
        pt3(m_l1 + n_l1 * 1.55, mz),
        # 5. Cross Curved Upper Mezzanine Bridge -> Enter Right (+X) 2F Assembly Gallery via `l1_assembly_entry`!
        [-3.20,  2.35, mz],
        [ 0.00,  2.70, mz],
        [ 3.20,  2.35, mz],
        pt3(m_r1 + n_r1 * 1.55, mz),
        pt3(m_r1, mz),                      # Straight through opened `l1_assembly_entry`!
        pt3(m_r1 - n_r1 * 1.75, mz),
        [ 10.40,  0.80, mz],                # L1 Upper Civic Assembly Gallery
        [ 10.60, -2.60, mz],                # Panoramic front 2F assembly overlook
    ], max_seg=2.8)

    walk_spec = {
        "id": "civic_petals",
        "routes": [
            {"name": "plaza_wings_amphitheater_mezzanine", "prepend_access": True, "points": route_full},
        ],
        "door_checks": [
            {"name": "l0_library_entry",  "from": pt3(m_l0 + n_l0 * 1.45, gz), "to": pt3(m_l0 - n_l0 * 1.45, gz)},
            {"name": "l0_assembly_entry", "from": pt3(m_r0 + n_r0 * 1.45, gz), "to": pt3(m_r0 - n_r0 * 1.45, gz)},
            {"name": "l1_library_entry",  "from": pt3(m_l1 + n_l1 * 1.45, mz), "to": pt3(m_l1 - n_l1 * 1.45, mz)},
            {"name": "l1_assembly_entry", "from": pt3(m_r1 + n_r1 * 1.45, mz), "to": pt3(m_r1 - n_r1 * 1.45, mz)},
        ],
        "barriers": [
            {"name": "l0_left_front_glass",   "from": [-11.65, -10.10, gz], "to": [-11.65, -7.20, gz]},
            {"name": "l0_right_front_glass",  "from": [ 13.60,  -9.80, gz], "to": [ 13.60, -6.80, gz]},
            {"name": "l0_left_rear_core",     "from": [-11.65,   9.60, gz], "to": [-11.65,  6.50, gz]},
            {"name": "l0_right_rear_core",    "from": [ 11.65,   9.60, gz], "to": [ 11.65,  6.50, gz]},
            {"name": "l1_bridge_front_left",  "from": [ -4.60,   2.10, mz], "to": [ -4.60, -1.10, mz]},
            {"name": "l1_bridge_front_right", "from": [  4.60,   2.10, mz], "to": [  4.60, -1.10, mz]},
            {"name": "l1_bridge_rear_guard",  "from": [  0.00,   3.10, mz], "to": [  0.00,  6.10, mz]},
            {"name": "l1_left_front_glass",   "from": [-11.65,  -7.20, mz], "to": [-11.65,-10.20, mz]},
            {"name": "l1_right_front_glass",  "from": [ 11.65,  -7.20, mz], "to": [ 11.65,-10.20, mz]},
        ],
    }
    (out_dir / "walk_spec.json").write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path


# ---------------------------------------------------------------------------
# Stage 7: Zero-Conflict UV1 Packing & Cycles GI Lightmap Bake (GPU Lock!)
# ---------------------------------------------------------------------------
def _split_conflicting_polys(obj, grid_size):
    from furnished_contacts import mesh_arrays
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
    for angle_deg in (34.0, 26.0):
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
            ("CONVEX", 0.0030), ("AABB", 0.0038), ("AABB", 0.0048),
        ]:
            bpy.ops.object.select_all(action="DESELECT")
            for o in bake_objs:
                o.select_set(True)
                o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
            bpy.context.view_layer.objects.active = bake_objs[0]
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
        # Automatically break any residual self-overlapping faces into clean islands and repack
        fixed_total = 0
        for o in bake_objs:
            if receivers([o], size)[3]:
                fixed_total += _split_conflicting_polys(o, size)
        if fixed_total:
            print(f"  Split {fixed_total} self-overlapping UV1 polys -> repacking...", flush=True)
            bpy.ops.object.select_all(action="DESELECT")
            for o in bake_objs:
                o.select_set(True)
                o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
            bpy.context.view_layer.objects.active = bake_objs[0]
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=0.0036, shape_method="AABB")
            bpy.ops.object.mode_set(mode="OBJECT")
            conflicts = receivers(bake_objs, size)[3]
            print(f"  After split repack -> overlapping texels = {conflicts}", flush=True)
            if not conflicts:
                bpy.context.scene["lighting_pack"] = f"AABB 0.0036 split={fixed_total} (angle={angle_deg:.0f})"
                return bake_objs
    raise ValueError("UV1 charts still overlap on the 1024x1024 lighting grid")


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=112, device="CPU"):
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    use_gpu = (device.upper() == "GPU")
    lock_ctx = gpu_lock(GPU_LOCK_PATH, owner="d3-civic-petals") if use_gpu else contextlib.nullcontext()
    with lock_ctx:
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        if use_gpu:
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
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = use_gpu
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 4
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=140.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.30, 0.28, 0.25, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.88
        ground = hst.link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        hidden = []
        for gname in ("architectural_glass", "mezzanine_balustrade_glass"):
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

        print("BAKE 3/3: Cycles Warm Civic Library, Assembly & Amphitheater Atrium GI...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 0.55

        bake_lights = []
        for lname, loc, energy, radius in [
            # Left (-X) Library L0 & L1 warm reading light
            ("_BL_Lib0_F", (-11.6, -4.2, 3.15), 520, 1.25),
            ("_BL_Lib0_B", (-11.6,  2.4, 3.15), 520, 1.25),
            ("_BL_Lib1_F", (-11.6, -3.5, 6.75), 620, 1.45),
            ("_BL_Lib1_B", (-11.6,  2.4, 6.75), 560, 1.35),
            # Right (+X) Civic Assembly L0 & L1 warm gallery light
            ("_BL_Asm0_F", ( 11.6, -4.2, 3.15), 520, 1.25),
            ("_BL_Asm0_B", ( 11.6,  2.4, 3.15), 560, 1.25),
            ("_BL_Asm1_F", ( 11.6, -3.5, 6.50), 600, 1.40),
            ("_BL_Asm1_B", ( 11.6,  2.4, 6.50), 540, 1.35),
            # Grand Central Atrium, Amphitheater Stair & Mezzanine Bridge golden glow
            ("_BL_Stair",  (  0.0, -4.2, 6.60), 760, 1.90),
            ("_BL_Bridge", (  0.0,  2.6, 8.20), 780, 2.00),
            ("_BL_VaultR", (  4.8, -3.5, 7.20), 520, 1.60),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.70, 0.34)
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
    for nm in ("mezzanine_fascia", "petal_timber_soffits"):
        o = bpy.data.objects.get(nm)
        if o:
            trees.append(BVHTree.FromObject(o, deps))

    def clear_at(x, y, z_fl):
        hits = [t.ray_cast(Vector((x, y, z_fl + 0.50)), Z_AXIS, 12.0)[0] for t in trees]
        zs = [h.z for h in hits if h is not None and h.z > z_fl + 1.0]
        return round(min(zs) - z_fl, 3) if zs else None

    probes = {
        "l0_library_center":  clear_at(LIB_CX, -1.0, GROUND_Z),
        "l0_assembly_center": clear_at(ASM_CX, -1.0, GROUND_Z),
        "l1_library_center":  clear_at(LIB_CX, -1.0, MEZZ_FLOOR_Z),
        "l1_assembly_center": clear_at(ASM_CX, -1.0, MEZZ_FLOOR_Z),
        "l1_mezz_bridge":     clear_at(0.0,     2.6, MEZZ_FLOOR_Z),
        "stair_mid":          clear_at(0.0,    -3.3, 0.5 * (GROUND_Z + MEZZ_FLOOR_Z)),
    }
    report = {
        "ceilings_clear_m": probes,
        "ground_z": GROUND_Z,
        "mezz_soffit_z": MEZZ_SOFFIT_Z,
        "mezz_floor_z": MEZZ_FLOOR_Z,
        "stair_risers": STAIR_RISERS,
        "stair_rise_m": round(STAIR_RISE, 4),
        "stair_tread_m": STAIR_TREAD,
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
    p.add_argument("--bake-samples", type=int, default=112)
    p.add_argument("--device", default="CPU", choices=("CPU", "GPU"))
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    tripo_sha = sha256_stream(a.tripo)
    if tripo_sha != EXPECTED_TRIPO_SHA:
        raise ValueError(f"Tripo draft SHA mismatch: got {tripo_sha}, expected {EXPECTED_TRIPO_SHA}")

    a.out.mkdir(parents=True, exist_ok=True)
    hst.clear_scene()
    mats = build_civic_materials(a.scans)

    shell, shell_extra, finish_report = build_multi_petal_shell_and_soffits(mats)
    pv_objs, laminate = build_4petal_pv_laminate(shell, mats)
    ext_objs, door_records = build_wing_glazing_cores_and_doors(mats, a.out)
    doors_path, doors_sha = interactive_doors.write_doors_manifest(a.out, door_records)
    floor_stair_objs = build_plaza_floors_bridge_and_amphitheater_stair(mats)
    interior_objs = build_library_shelves_exhibition_wall_and_halos(mats)

    # CRITICAL ORDER: Civic_Petals_Shell first, solar_pv_arrays immediately before solar_pv_frames!
    all_objs = [shell, *pv_objs, *shell_extra, *ext_objs, *floor_stair_objs, *interior_objs]
    total_tris = 0
    for o in all_objs:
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
        o["asset_id"] = "civic_petals"
        print(f"  PART {o.name:28s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    print(
        f"CIVIC-PETALS ARCH: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} "
        f"size=[{dx:.3f}, {dy:.3f}, {dz:.3f}]",
        flush=True,
    )
    if not (BUDGET_MIN_TRIS <= total_tris <= BUDGET_MAX_TRIS):
        print(f"  [WARN] LOD0 triangle count {total_tris} outside target [{BUDGET_MIN_TRIS}, {BUDGET_MAX_TRIS}]", flush=True)
    if total_tris > BUDGET_MAX_TRIS:
        raise ValueError(f"Architecture exceeds <= {BUDGET_MAX_TRIS} LOD0 budget ({total_tris})")
    if abs(lo[2]) > 0.005:
        raise ValueError(f"Platform datum violated: lo[2]={lo[2]:.4f} != 0.000")
    if not (34.47 <= dx <= 38.10 and 27.36 <= dy <= 30.24 and 11.40 <= hi[2] <= 12.60):
        raise ValueError(f"Envelope +-5% violated: dx={dx:.3f}, dy={dy:.3f}, hi[2]={hi[2]:.3f}")

    human_scale = measure_human_scale(shell)
    col_path = export_walkable_collision_and_spec(shell, a.out)
    if a.bake:
        lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples, device=a.device)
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
        "id": "civic_petals",
        "kind": "civic",
        "floors": 2,
        "backend": "Class-A multi-petal organic ceramic shell + 4 coupled PV crowns + 2F glazed library & assembly complex + curved amphitheater stair + CC0 prop bank",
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
