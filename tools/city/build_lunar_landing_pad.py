"""Deterministic Blender 5.2 AAA v2 builder for `lunar_landing_pad` ("Aire d'atterrissage lunaire pressurisable a verriere").

Direction B ("steel and armour") Moon 1 pressurized domed landing pad synced 100% with
`@dome-engine-aaa` (#238) and `@lunar-integrator` (#239) so passengers walk in shirtsleeves
from `lunar_terminal` -> covered `lunar_tube` boarding pier -> `+X` docking collar ->
2-door pressure bulkhead SAS (`pad_sas_pier_door` + `pad_sas_dome_door`) -> twin curved
pressurized boarding ramps -> flat `Z = 2.4823 m` shuttle deck under the closed glass dome
WITHOUT ever entering vacuum!

Exact v2 contracts:
  - Shipped bounds: X [-20.000, +20.000], Y [-18.912, +18.912], Z [0.000, +4.563].
  - Flat circular shuttle deck at exact `Z = 2.4823 m` (`DECK_FRACTION = 0.544`), 100%
    unobstructed inside `R <= 12.60 m` (`max |z - 2.4823| <= 0.005 m`, 0 vertices above
    `Z = 2.488 m` inside `R <= 12.60 m`) so `civil_shuttle` and player shuttle sit flush
    at any yaw.
  - Continuous 360-deg heavy bolted titanium circular dome parapet crown at `Z = 4.563 m`,
    `R = 13.50..15.65 m` (flush with `@dome-engine-aaa`'s `R_dome = 14.35 m`,
    `DOME_RING = [13.90..15.50 m], Z = 4.48..5.14 m`; front gallery soffit `Z = 4.40 m` ->
    8 cm tight embed, 0.00 m gap, 0 poke-through!), plus twin armored hydraulic bearing
    drum trunnion cradles on `+-Y` flanks (`X in [-3.02, +3.02]`, `|Y| in [13.50, 15.68]`,
    recessed saddle floor `Z = 4.45 m`, framed by bolted cheeks to `Z = 4.563 m`).
  - Synchronized `+X` pressurized `lunar_tube` docking collar (`#193`, `COLLAR = (0.0, 1.04)`):
    `Y = 0.000 m, Z_center = 2.500 m, Z_floor = 0.760 m`, mating face `x = +18.960 m`,
    outer dark-steel collar flange reaching `x = +20.000 m` (`R_sleeve = 2.15 m`,
    `R_flange = 2.30 m`, armored flat top crown clamped strictly `<= 4.563 m`, pocket
    `R = 2.02 m`, inner walk bore `R = 1.70 m`, flat deck width `2.24 m`).
  - Enclosed 2-door pressurized boarding airlock SAS (`CITYDOR1` doors: `pad_sas_pier_door`
    at `x = +18.30 m` + `pad_sas_dome_door` at `x = +15.70 m`, 2.60 m deep grated SAS
    chamber, pressure gauges, glowing cyan/amber interlock ring, planar side slit windows)
    -> twin curved pressurized interior boarding ramps (`R = 12.72..15.08 m`, width `2.36 m`,
    slope `<= 12.90%` inner / `11.83%` mid) rising inside the airtight dome pressure cylinder
    from `Z = 0.760 m` to `Z = 2.4823 m` and emerging onto the shuttle deck inside `R < 13.4 m`.
  - Exterior EVA maintenance ramps (`R = 16.00..18.25 m`, `theta = +-20..+-74 deg`, slope
    `<= 12.9%`) and Exterior EVA Pad-Ops Dome Control Kiosk at local `(+16.60, -4.20, 1.45)`.
  - 100% verified DX12 inward/downward normals inside SAS & boarding gallery, low-metallic
    interior (`<= 0.10`), 128-spp Cycles OPTIX short-range 2.0 m AO + bright LampGI
    (`lightmap.png`, 0 UV1 overlaps, interior SAS `B_med >= 0.82`), `<= 38,000` tris LOD0,
    ONLY 2K scans from `G:/ExoluneAssets/arch-scans`, 6-panel Cycles OPTIX `review.png`.

Usage (Blender 5.2 CLI):
  $env:TMP = $env:TEMP = 'G:\\ExoluneAssets\\lune-aaa-2026-12-19\\tmp'
  blender -b --factory-startup -t 6 --python-exit-code 1 -P tools/city/build_lunar_landing_pad.py -- \\
    --bake --render-review --copy-brain <path/to/review.png>
"""
from __future__ import annotations

import argparse
import contextlib
import ctypes
import hashlib
import json
import math
import os
import shutil
import struct
import sys
import time
import zlib
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import interactive_doors

ASSET_ID = "lunar_landing_pad"
ASSET_KIND = "landing_pad"
TRIPO_SOURCE = Path(
    r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\drafts\lunar_landing_pad"
    r"\tripo-out\lunar-landing-pad-9598a88b\model.glb"
)
TRIPO_SOURCE_SHA256 = "469c1c8a4eaee4227841ca59603aa54f38c4751c99150df86ec5a257801c97dc"

DEFAULT_OUT = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\models\lunar_landing_pad")
DEFAULT_SCANS = Path(r"G:\ExoluneAssets\arch-scans")
DEFAULT_TMP = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\tmp")
GPU_LOCK_PATH = Path(r"G:\ExoluneAssets\gpu_shared.lock")

Z_AXIS = Vector((0.0, 0.0, 1.0))

# Exact shipped bounds & shuttle deck contract
BOUNDS_LO = (-20.000, -18.912, 0.000)
BOUNDS_HI = (+20.000, +18.912, 4.563)
H_TOTAL = 4.563
DECK_FRACTION = 0.544
DECK_Z = round(H_TOTAL * DECK_FRACTION, 4)  # 2.4823 m exact!
DECK_RADIUS_CLEAR = 12.60
DECK_RADIUS_FRONT = 12.68                   # Strictly outside R <= 12.60 m!

# Clamshell glass dome parapet ring seat (#238 synced!)
DOME_R = 14.35
DOME_PARAPET_IN = 13.50
DOME_PARAPET_OUT = 15.65
DOME_CROWN_Z = H_TOTAL                      # 4.563 m
DOME_SOFFIT_Z = 4.400                       # 8 cm below DOME_RING bottom (4.48 m) -> zero poke-through!
PRESSURE_WALL_IN = 15.10                    # Inside of airtight 360-deg dome pressure cylinder
PRESSURE_WALL_OUT = 15.65

# Twin bearing drum trunnion cradle contract (#238: X in [-2.95,+2.95], |Y| in [13.43,15.65], Z >= 4.46 m)
DRUM_SADDLE_X = 3.02
DRUM_CHEEK_X = 3.55
DRUM_SADDLE_Z = 4.450                       # 1 cm flush bed below Z = 4.46 m bearing drum!
DRUM_OUTER_Y = 16.55

# Synchronized +X pressurized lunar_tube docking collar & 2-door SAS contract (#193, #239)
COLLAR_Y = 0.000
COLLAR_Z_CENTER = 2.500
COLLAR_FLOOR_Z = 0.760
COLLAR_MATING_X = 18.960                    # COLLAR_DEPTH = 20.000 - 18.960 = 1.040 m!
COLLAR_R_FLANGE = 2.300
COLLAR_R_SLEEVE = 2.150
COLLAR_R_POCKET = 2.020
COLLAR_R_BORE = 1.700
COLLAR_DECK_HALF_W = 1.120                  # 2.240 m flat walkable deck width

SAS_PIER_DOOR_X = 18.300                    # First pressure bulkhead sealing covered street!
SAS_DOME_DOOR_X = 15.700                    # Second pressure bulkhead sealing dome interior!
SAS_DOOR_W = 2.240                          # Y in [-1.12, +1.12]
SAS_DOOR_H = 2.300                          # Z in [0.760, 3.060]
SAS_DOOR_SLIDE_Y = 2.300                    # Slides into +Y armored pocket [1.14..3.58]
SAS_CHAMBER_HALF_W = 1.500                  # 3.00 m clear vestibule width
SAS_CEIL_Z = 3.560                          # 2.80 m generous headroom
SAS_HANDLE_H = 1.050

# Pressurized interior curved boarding ramps (inside airtight dome cylinder R = 12.72..15.08 m!)
R_PRESS_IN = 12.72
R_PRESS_OUT = 15.08
R_PRESS_MID = 13.90
THETA_PRESS_START = 7.0                     # Flat arrival foyer [-7..+7] deg at Z = 0.760 m
THETA_PRESS_TOP = 67.0                      # Curved climb [7..67] deg: 11.83% mid, 12.90% inner <= 13.5%!
THETA_PRESS_END = 76.0                      # Flat emergence landing onto deck [67..76] deg at Z = 2.4823 m!

# Exterior EVA maintenance ramps & outer masonry drum (strictly outside dome parapet R >= 15.65 m!)
R_EVA_IN = 16.00
R_EVA_OUT = 18.25
R_EVA_MID = 17.125
R_OUTER_DRUM = 18.912                       # Exact Y bounds [-18.912, +18.912]!
X_FRONT_TIP = 20.000
X_REAR_TIP = -20.000
EVA_PLAZA_Z = 0.200
EVA_TOP_Z = 1.850                           # dZ = 1.65 m over 46 deg at R=16.0 -> 12.84% inner <= 13.5%!
THETA_EVA_START = 20.0
THETA_EVA_TOP = 66.0
THETA_EVA_END = 74.0

# Exact Exterior EVA Pad-Ops Dome Control Kiosk coordinates (#242 synced with @dome-engine-aaa & @lunar-integrator!)
PAD_OPS_CONSOLE_LOCAL = (16.60, -4.20, 1.45)

TRI_BUDGET_MAX = 38000


# ---------------------------------------------------------------------------
# Exclusive Atomic Shared GPU Lock (`G:\ExoluneAssets\gpu_shared.lock`)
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
def gpu_lock(lock_path: Path = GPU_LOCK_PATH, owner: str = "lunar-landing-pad-v2", poll_s: float = 3.0):
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    waited = False
    while not acquired:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"{os.getpid()} {time.time():.1f} {owner}\n".encode("utf8"))
            finally:
                os.close(fd)
            acquired = True
        except FileExistsError:
            stale = False
            try:
                text = lock_path.read_text(encoding="utf8", errors="replace").strip()
                parts = text.split()
                holder_pid = int(parts[0]) if parts and parts[0].isdigit() else -1
                if holder_pid > 0 and not _pid_alive(holder_pid):
                    stale = True
                    print(f"[gpu_lock] Removing stale lock held by dead PID {holder_pid} ({text})", flush=True)
                    lock_path.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass
            if not stale:
                if not waited:
                    print(f"[gpu_lock] Waiting for {lock_path} ...", flush=True)
                    waited = True
                time.sleep(poll_s)
    print(f"[gpu_lock] Acquired by {owner} (pid={os.getpid()})", flush=True)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass
        print(f"[gpu_lock] Released by {owner}", flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_png_rgba(path: Path, rgba_u8: np.ndarray):
    h, w, c = rgba_u8.shape
    assert c == 4
    raw = b"".join(b"\x00" + rgba_u8[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def write_png_rgb(path: Path, rgb_u8: np.ndarray):
    h, w, c = rgb_u8.shape
    assert c == 3
    raw = b"".join(b"\x00" + rgb_u8[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def load_png_rgb_via_bpy(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    rgba = buf.reshape(h, w, 4)[::-1, :, :3]
    return np.rint(np.clip(rgba, 0.0, 1.0) * 255.0).astype(np.uint8)


_FONT_5X7 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    ",": ["00000", "00000", "00000", "00000", "00110", "00100", "01000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "%": ["11001", "11010", "00010", "00100", "01000", "01011", "10011"],
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    "=": ["00000", "00000", "11111", "00000", "11111", "00000", "00000"],
    "<": ["00010", "00100", "01000", "10000", "01000", "00100", "00010"],
    ">": ["01000", "00100", "00010", "00001", "00010", "00100", "01000"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text_rgb(img: np.ndarray, x: int, y: int, text: str, color=(236, 240, 244), scale: int = 2):
    H, W, _ = img.shape
    cx = x
    for ch in text.upper():
        rows = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1":
                    y0 = y + ry * scale
                    x0 = cx + rx * scale
                    if 0 <= y0 and y0 + scale <= H and 0 <= x0 and x0 + scale <= W:
                        img[y0 : y0 + scale, x0 : x0 + scale] = color
        cx += 6 * scale


# ---------------------------------------------------------------------------
# Analytical Profile Functions (Shared Between Geometry & Walkable Collision!)
# ---------------------------------------------------------------------------
def press_ramp_z_for_deg(abs_deg: float) -> float:
    """Exact height of interior pressurized boarding ramp for |theta| in [0, 76] deg.
    Linear rise from Z = 0.760 m to exact DECK_Z = 2.4823 m (11.83% mid / 12.90% inner <= 13.5%).
    """
    if abs_deg <= THETA_PRESS_START:
        return COLLAR_FLOOR_Z
    if abs_deg >= THETA_PRESS_TOP:
        return DECK_Z
    t = (abs_deg - THETA_PRESS_START) / (THETA_PRESS_TOP - THETA_PRESS_START)
    return COLLAR_FLOOR_Z + (DECK_Z - COLLAR_FLOOR_Z) * t


def eva_ramp_z_for_deg(abs_deg: float) -> float:
    """Exact height of exterior EVA maintenance ramp for |theta| in [20, 74] deg.
    Linear rise from EVA_PLAZA_Z = 0.200 m to EVA_TOP_Z = 1.850 m (12.84% inner <= 13.5%).
    """
    if abs_deg <= THETA_EVA_START:
        return EVA_PLAZA_Z
    if abs_deg >= THETA_EVA_TOP:
        return EVA_TOP_Z
    t = (abs_deg - THETA_EVA_START) / (THETA_EVA_TOP - THETA_EVA_START)
    return EVA_PLAZA_Z + (EVA_TOP_Z - EVA_PLAZA_Z) * t


def rear_berm_crest_z(deg: float) -> float:
    """Sweeping armored sintered-regolith outer blast mound height over rear arc [104..256] deg."""
    u = max(0.0, min(1.0, (deg - 104.0) / (256.0 - 104.0)))
    s = math.sin(math.pi * u)
    wave = 0.05 * math.sin(math.radians(deg * 5.0 + 18.0)) + 0.025 * math.cos(math.radians(deg * 9.0))
    return 3.40 + (3.88 - 3.40) * (s ** 0.75) + wave * s


# ---------------------------------------------------------------------------
# Scene & Calibrated PBR Materials (Direction B + Low-Metallic Luminous SAS!)
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load_image(path: Path, colorspace: str = "sRGB"):
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def make_pbr_material(
    name: str,
    city_mat: str,
    tint=(1.0, 1.0, 1.0),
    rough: float = 0.45,
    metal: float = 0.0,
    scan_dir: Path | None = None,
    scan_prefix: str = "",
    normal_scale: float = 0.25,
    tex_mix: float = 1.0,
    emission=None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
):
    mat = bpy.data.materials.new(name)
    mat["city_material"] = city_mat
    mat["city_scan"] = scan_prefix
    mat["city_tint"] = [float(c) for c in tint]
    mat["city_rough"] = float(rough)
    mat["city_metal"] = float(metal)
    mat["city_normal_scale"] = float(normal_scale)
    mat["city_tex_mix"] = float(tex_mix)
    mat["city_emission"] = [float(c) for c in emission] if emission else [0.0, 0.0, 0.0]
    mat["city_emission_strength"] = float(emission_strength)

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = (*tint, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if alpha < 0.999 and "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    if scan_dir and scan_prefix and (scan_dir / scan_prefix).is_dir():
        folder = scan_dir / scan_prefix
        diff_c = sorted(folder.glob("*diff_2k.*")) + sorted(folder.glob("*col_2k.*"))
        nor_c = sorted(folder.glob("*nor_gl_2k.*"))
        rough_c = sorted(folder.glob("*rough_2k.*"))

        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

        if diff_c:
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = load_image(diff_c[0], "sRGB")
            nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
            mul = nt.nodes.new("ShaderNodeMix")
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            mul.inputs["Factor"].default_value = 1.0
            mul.inputs["B"].default_value = (*tint, 1.0)
            nt.links.new(tex.outputs["Color"], mul.inputs["A"])
            if tex_mix < 0.99:
                bl = nt.nodes.new("ShaderNodeMix")
                bl.data_type = "RGBA"
                bl.blend_type = "MIX"
                bl.inputs["Factor"].default_value = tex_mix
                bl.inputs["A"].default_value = (*tint, 1.0)
                nt.links.new(mul.outputs["Result"], bl.inputs["B"])
                nt.links.new(bl.outputs["Result"], bsdf.inputs["Base Color"])
            else:
                nt.links.new(mul.outputs["Result"], bsdf.inputs["Base Color"])

        if rough_c:
            tr = nt.nodes.new("ShaderNodeTexImage")
            tr.image = load_image(rough_c[0], "Non-Color")
            nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
            rm = nt.nodes.new("ShaderNodeMapRange")
            rm.inputs["To Min"].default_value = max(0.08, rough - 0.10)
            rm.inputs["To Max"].default_value = min(0.96, rough + 0.10)
            nt.links.new(tr.outputs["Color"], rm.inputs["Value"])
            nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])

        if nor_c and normal_scale > 0.0:
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = load_image(nor_c[0], "Non-Color")
            nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = normal_scale
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    mat.diffuse_color = (*tint, alpha)
    return mat


def build_materials(scans: Path) -> dict[str, bpy.types.Material]:
    """Calibrated Direction B ('steel and armour') + luminous low-metallic pressurized SAS palette
    using ONLY 2K CC0 scans from G:/ExoluneAssets/arch-scans.
    """
    return {
        # Exterior bolted dark-steel landing deck & EVA ramp tread
        "steel_deck": make_pbr_material(
            "lunar_steel_deck", "bronze", tint=(0.18, 0.19, 0.205), rough=0.46, metal=0.68,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.24, tex_mix=0.62,
        ),
        # Brushed titanium-steel armor collar, dome parapet crown, bearing cradles & straps
        "steel_armor": make_pbr_material(
            "lunar_steel_armor", "satin_metal", tint=(0.40, 0.425, 0.46), rough=0.33, metal=0.86,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.16, tex_mix=0.45,
        ),
        # Deep gunmetal structural trim, collar dark-steel outer sleeve, hazard black
        "steel_dark": make_pbr_material(
            "lunar_steel_dark", "bronze", tint=(0.075, 0.082, 0.094), rough=0.38, metal=0.84,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.14, tex_mix=0.40,
        ),
        # Machined forged titanium hex bolts, rivets & handrails
        "steel_bolts": make_pbr_material(
            "lunar_steel_bolts", "satin_metal", tint=(0.64, 0.67, 0.71), rough=0.22, metal=0.95,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.06, tex_mix=0.24,
        ),
        # Coursed dark basaltic sintered-regolith masonry outer retaining drum
        "regolith_masonry": make_pbr_material(
            "lunar_regolith_masonry", "ceramic", tint=(0.42, 0.43, 0.45), rough=0.86, metal=0.0,
            scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_scale=1.35, tex_mix=0.92,
        ),
        # Compacted rocky sintered-regolith earthen blast shield mound under steel straps
        "regolith_berm": make_pbr_material(
            "lunar_regolith_berm", "ceramic", tint=(0.38, 0.39, 0.41), rough=0.93, metal=0.0,
            scan_dir=scans, scan_prefix="gravel_floor", normal_scale=1.30, tex_mix=0.94,
        ),
        # Pale-titanium industrial guidance markings
        "marking_white": make_pbr_material(
            "lunar_marking_white", "ceramic", tint=(0.80, 0.78, 0.73), rough=0.48, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.06, tex_mix=0.14,
        ),
        # Crisp aerospace hazard yellow-amber paint
        "marking_yellow": make_pbr_material(
            "lunar_marking_yellow", "ceramic", tint=(0.88, 0.56, 0.03), rough=0.42, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.08, tex_mix=0.18,
        ),
        # Luminous low-metallic pressurized SAS & boarding gallery champagne-ivory composite liner (DX12 bright!)
        "sas_wall_ivory": make_pbr_material(
            "lunar_sas_wall_ivory", "ceramic", tint=(0.82, 0.80, 0.76), rough=0.42, metal=0.04,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.08, tex_mix=0.24,
        ),
        # Low-metallic warm-lit pressurized boarding ramp & SAS walkway deck (metal = 0.06 -> bright LampGI!)
        "sas_deck_light": make_pbr_material(
            "lunar_sas_deck_light", "ceramic", tint=(0.46, 0.48, 0.51), rough=0.46, metal=0.06,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.14, tex_mix=0.45,
        ),
        # Low-metallic recessed airlock dust-trap steel floor grate (metal = 0.08 -> never dark in DX12!)
        "sas_grate": make_pbr_material(
            "lunar_sas_grate", "ceramic", tint=(0.28, 0.30, 0.33), rough=0.50, metal=0.08,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.30, tex_mix=0.65,
        ),
        # Low-metallic warm slate interior rib trim & airlock door surround frame
        "sas_trim": make_pbr_material(
            "lunar_sas_trim", "ceramic", tint=(0.36, 0.39, 0.43), rough=0.38, metal=0.09,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.14, tex_mix=0.38,
        ),
        # Warm-white aerospace interior ceiling & gallery strip lights
        "sas_warm_led": make_pbr_material(
            "lunar_sas_warm_led", "light", tint=(1.0, 0.90, 0.72), rough=0.15, metal=0.0,
            emission=(1.0, 0.86, 0.64), emission_strength=9.5,
        ),
        # Warm luminous aerospace amber beacons, deck L-brackets, perimeter cove & interlock ring
        "amber_beacon": make_pbr_material(
            "lunar_amber_beacon", "light", tint=(1.0, 0.68, 0.16), rough=0.16, metal=0.0,
            emission=(1.0, 0.54, 0.08), emission_strength=11.0,
        ),
        # Cool cyan aerospace telemetry screens, pressure status gauges & docking guides
        "cyan_telemetry": make_pbr_material(
            "lunar_cyan_telemetry", "control_screen", tint=(0.14, 0.84, 0.82), rough=0.15, metal=0.08,
            emission=(0.14, 0.86, 0.84), emission_strength=7.2,
        ),
        # Strictly planar architectural glass (`arch_glass`, role=28, max_warp == 0.0 mm!)
        "glass": make_pbr_material(
            "arch_glass", "arch_glass", tint=(0.86, 0.93, 0.96), rough=0.05, metal=0.0, alpha=0.24,
        ),
    }


# ---------------------------------------------------------------------------
# Clean BMesh CAD Primitives & Mesh Utilities
# ---------------------------------------------------------------------------
def set_smooth_weighted(obj: bpy.types.Object, sharp_deg: float = 36.0):
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    limit = math.radians(sharp_deg)
    for e in bm.edges:
        e.smooth = len(e.link_faces) == 2 and e.calc_face_angle(0.0) < limit
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    bpy.context.view_layer.objects.active = obj
    mod = obj.modifiers.new("WN", "WEIGHTED_NORMAL")
    mod.keep_sharp = True
    bpy.ops.object.modifier_apply(modifier=mod.name)


def box_project_uv(obj: bpy.types.Object, scale: float = 0.35, layer_name: str = "UVMap"):
    mesh = obj.data
    uv_layer = mesh.uv_layers.get(layer_name) or mesh.uv_layers.new(name=layer_name)
    for poly in mesh.polygons:
        n = poly.normal
        ax = max(range(3), key=lambda k: abs(n[k]))
        for li in poly.loop_indices:
            p = mesh.vertices[mesh.loops[li].vertex_index].co
            if ax == 2:
                uv = (p.x * scale, p.y * scale)
            elif ax == 1:
                uv = (p.x * scale, p.z * scale)
            else:
                uv = (p.y * scale, p.z * scale)
            uv_layer.data[li].uv = uv


def cyl_project_uv(obj: bpy.types.Object, r_ref: float = 18.8, scale: float = 0.35, layer_name: str = "UVMap"):
    mesh = obj.data
    uv_layer = mesh.uv_layers.get(layer_name) or mesh.uv_layers.new(name=layer_name)
    for poly in mesh.polygons:
        n = poly.normal
        if abs(n.z) > 0.65:
            for li in poly.loop_indices:
                p = mesh.vertices[mesh.loops[li].vertex_index].co
                uv_layer.data[li].uv = (p.x * scale, p.y * scale)
        else:
            c = poly.center
            a_ref = math.atan2(c.y, c.x)
            for li in poly.loop_indices:
                p = mesh.vertices[mesh.loops[li].vertex_index].co
                a = math.atan2(p.y, p.x)
                da = (a - a_ref + math.pi) % math.tau - math.pi
                arc = (a_ref + da) * r_ref
                uv_layer.data[li].uv = (arc * scale, p.z * scale)


def link_mesh(
    name: str,
    bm: bmesh.types.BMesh,
    mats,
    smooth: bool = True,
    sharp_deg: float = 36.0,
    uv_scale: float = 0.35,
    uv_mode: str = "box",
    detail: int = 0,
    weld_dist: float = 1e-5,
    recalc_normals: bool = True,
) -> bpy.types.Object:
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bad = [f for f in bm.faces if f.calc_area() < 1e-8]
    if bad:
        bmesh.ops.delete(bm, geom=bad, context="FACES")
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if isinstance(mats, (list, tuple)):
        for m in mats:
            mesh.materials.append(m)
    elif mats is not None:
        mesh.materials.append(mats)
    if uv_mode == "cyl":
        cyl_project_uv(obj, scale=uv_scale)
    else:
        box_project_uv(obj, scale=uv_scale)
    if smooth:
        set_smooth_weighted(obj, sharp_deg=sharp_deg)
    else:
        for p in mesh.polygons:
            p.use_smooth = False
    if detail > 0:
        obj["detail"] = int(detail)
    return obj


def add_loft(
    bm: bmesh.types.BMesh,
    rings_xyz: list[list[tuple[float, float, float]]],
    closed_u: bool = True,
    closed_v: bool = False,
    cap_start: bool = False,
    cap_end: bool = False,
    mat_fn=None,
    mat_idx: int = 0,
    cap_mat_idx: int | None = None,
):
    n_v = len(rings_xyz)
    n_u = len(rings_xyz[0])
    v_rings = [[bm.verts.new(p) for p in ring] for ring in rings_xyz]
    seg_v = n_v if closed_v else n_v - 1
    seg_u = n_u if closed_u else n_u - 1
    faces = []
    for iv in range(seg_v):
        iv2 = (iv + 1) % n_v
        r0 = v_rings[iv]
        r1 = v_rings[iv2]
        for iu in range(seg_u):
            iu2 = (iu + 1) % n_u
            try:
                f = bm.faces.new((r0[iu], r0[iu2], r1[iu2], r1[iu]))
                f.material_index = mat_fn(iv, iu) if mat_fn is not None else mat_idx
                faces.append(f)
            except ValueError:
                pass
    cmi = mat_idx if cap_mat_idx is None else cap_mat_idx
    if cap_start and closed_u and not closed_v:
        try:
            f = bm.faces.new(list(reversed(v_rings[0])))
            f.material_index = cmi
            faces.append(f)
        except ValueError:
            pass
    if cap_end and closed_u and not closed_v:
        try:
            f = bm.faces.new(list(v_rings[-1]))
            f.material_index = cmi
            faces.append(f)
        except ValueError:
            pass
    return faces, v_rings


def add_box(bm: bmesh.types.BMesh, center, size, mat_idx: int = 0, rot: Matrix | None = None):
    mat = Matrix.Translation(Vector(center))
    if rot is not None:
        mat = mat @ rot.to_4x4()
    mat = mat @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    faces = list({f for v in res["verts"] for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
    return faces


def add_prism_xy(bm: bmesh.types.BMesh, pts_xy: list[tuple[float, float]], z0: float, z1: float, mat_idx: int = 0):
    vb = [bm.verts.new((x, y, z0)) for x, y in pts_xy]
    vt = [bm.verts.new((x, y, z1)) for x, y in pts_xy]
    n = len(pts_xy)
    faces = []
    for i in range(n):
        j = (i + 1) % n
        try:
            f = bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
            f.material_index = mat_idx
            faces.append(f)
        except ValueError:
            pass
    try:
        fb = bm.faces.new(list(reversed(vb)))
        fb.material_index = mat_idx
        ft = bm.faces.new(vt)
        ft.material_index = mat_idx
        faces.extend([fb, ft])
    except ValueError:
        pass
    return faces


def add_cylinder(
    bm: bmesh.types.BMesh,
    p0,
    p1,
    r0: float,
    r1: float | None = None,
    segs: int = 12,
    mat_idx: int = 0,
    cap: bool = True,
):
    if r1 is None:
        r1 = r0
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    if dv.length < 1e-6:
        return []
    z_ax = dv.normalized()
    ref = Vector((0, 0, 1)) if abs(z_ax.z) < 0.92 else Vector((1, 0, 0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    ring0, ring1 = [], []
    for i in range(segs):
        a = math.tau * i / segs
        d = x_ax * math.cos(a) + y_ax * math.sin(a)
        ring0.append(tuple(v0 + d * r0))
        ring1.append(tuple(v1 + d * r1))
    faces, _ = add_loft(bm, [ring0, ring1], closed_u=True, closed_v=False, cap_start=cap, cap_end=cap, mat_idx=mat_idx)
    return faces


def add_ring_tube(
    bm: bmesh.types.BMesh,
    center: Vector,
    axis: Vector,
    r_in: float,
    r_out: float,
    length: float,
    segs: int = 16,
    mat_idx: int = 0,
):
    ax = axis.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = ax.cross(up).normalized()
    v = ax.cross(u).normalized()
    half = 0.5 * length
    pa, pb = center - ax * half, center + ax * half
    oa, ob, ia, ib = [], [], [], []
    for k in range(segs):
        a = math.tau * k / segs
        d = u * math.cos(a) + v * math.sin(a)
        oa.append(bm.verts.new(pa + d * r_out))
        ob.append(bm.verts.new(pb + d * r_out))
        ia.append(bm.verts.new(pa + d * r_in))
        ib.append(bm.verts.new(pb + d * r_in))
    for k in range(segs):
        kn = (k + 1) % segs
        for quad in (
            (oa[k], oa[kn], ob[kn], ob[k]),
            (ia[k], ib[k], ib[kn], ia[kn]),
            (oa[k], ia[k], ia[kn], oa[kn]),
            (ob[k], ob[kn], ib[kn], ib[k]),
        ):
            f = bm.faces.new(quad)
            f.material_index = mat_idx


def add_tube_polyline(
    bm: bmesh.types.BMesh,
    pts: list[Vector],
    radius: float,
    segs: int = 8,
    mat_idx: int = 0,
    cap: bool = True,
    closed: bool = False,
):
    if len(pts) < 2:
        return []
    rings = []
    prev_n = None
    n_pts = len(pts)
    for i, p in enumerate(pts):
        if closed:
            t1 = (p - pts[(i - 1) % n_pts]).normalized()
            t2 = (pts[(i + 1) % n_pts] - p).normalized()
            t = (t1 + t2).normalized() if (t1 + t2).length > 1e-6 else t1
        elif i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t1 = (p - pts[i - 1]).normalized()
            t2 = (pts[i + 1] - p).normalized()
            t = (t1 + t2).normalized() if (t1 + t2).length > 1e-6 else t1
        if prev_n is None:
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            n = ref.cross(t).normalized()
        else:
            n = prev_n - t * prev_n.dot(t)
            n = n.normalized() if n.length > 1e-6 else Vector((0, 0, 1)).cross(t).normalized()
        b = t.cross(n).normalized()
        prev_n = n
        rings.append([tuple(p + (n * math.cos(math.tau * k / segs) + b * math.sin(math.tau * k / segs)) * radius) for k in range(segs)])
    faces, _ = add_loft(bm, rings, closed_u=True, closed_v=closed, cap_start=cap and not closed, cap_end=cap and not closed, mat_idx=mat_idx)
    return faces


def add_bolted_rivet(bm: bmesh.types.BMesh, center, normal, radius: float = 0.080, height: float = 0.048, segs: int = 6, mat_idx: int = 1):
    c = Vector(center)
    n = Vector(normal).normalized()
    add_cylinder(bm, c - n * 0.015, c + n * height, radius, radius * 0.82, segs=segs, mat_idx=mat_idx, cap=True)


def add_clamped_collar_ring(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    r_in: float,
    r_out: float,
    z_max_in: float,
    z_max_out: float,
    z_bot_in: float = COLLAR_FLOOR_Z,
    segs: int = 32,
    mat_out: int = 1,
    mat_in: int = 1,
):
    """Watertight hollow dark-steel docking collar barrel along X in [x0, x1], centered at (Y=0, Z=2.500 m).
    Clamps upper outer crown smoothly to `z_max_out` (<= 4.563 m) and inner floor to flat `z_bot_in`
    while keeping full circular `r_out` around sides and grounded cradle skirt below!
    """
    angs = [math.tau * i / segs for i in range(segs)]
    oa, ob, ia, ib = [], [], [], []
    for a in angs:
        cy, cz = math.cos(a), math.sin(a)
        yo = r_out * cy
        zo = min(z_max_out, max(0.000, COLLAR_Z_CENTER + r_out * cz))
        yi = r_in * cy
        zi = min(z_max_in, max(z_bot_in, COLLAR_Z_CENTER + r_in * cz))
        oa.append(bm.verts.new((x0, yo, zo)))
        ob.append(bm.verts.new((x1, yo, zo)))
        ia.append(bm.verts.new((x0, yi, zi)))
        ib.append(bm.verts.new((x1, yi, zi)))
    for i in range(segs):
        j = (i + 1) % segs
        for quad, mi in (
            ((oa[i], oa[j], ob[j], ob[i]), mat_out),
            ((ia[i], ib[i], ib[j], ia[j]), mat_in),
            ((oa[i], ia[i], ia[j], oa[j]), mat_out),
            ((ob[i], ob[j], ib[j], ib[i]), mat_out),
        ):
            try:
                f = bm.faces.new(quad)
                f.material_index = mi
            except ValueError:
                pass


# ---------------------------------------------------------------------------
# Stage 1: Watertight Armored Dome Parapet Crown, Bearing Cradles, +X Collar,
#          2-Door SAS Housing & Outer Retaining Berm (`lunar_pad_armor_shell`)
# ---------------------------------------------------------------------------
def build_armor_shell(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Watertight manifold structural hull (0 non-manifold edges, 0 boundary edges!).

    Material indices:
      0: steel_armor (brushed titanium parapet crown, bearing cradles, straps)
      1: steel_dark  (dark-steel collar sleeve/flange, airtight cylinder trim, pockets)
      2: regolith_masonry (coursed dark basaltic sintered-regolith outer retaining drum)
      3: regolith_berm    (compacted rocky sintered-regolith rear blast mound)
    """
    bm = bmesh.new()

    # 1A. Continuous 360-deg Heavy Bolted Titanium Circular Dome Parapet Ring Crown!
    #     Spans R = 13.50..15.65 m, top EXACT Z = 4.563 m (except recessed Z = 4.45 m
    #     bearing drum saddle beds at +-Y flanks, X in [-3.02,+3.02]!).
    #     Bottom soffit at Z = 4.40 m -> DOME_RING (Z = 4.48..5.14 m, R = 13.90..15.50 m)
    #     embeds 8 cm flush into solid titanium with ZERO gap & ZERO poke-through!
    n_crown = 96
    crown_rings = []
    for i in range(n_crown):
        a = math.tau * i / n_crown
        ca, sa = math.cos(a), math.sin(a)
        # Check if inside +-Y bearing drum saddle pocket (X in [-3.02, +3.02], |Y| > 10)
        x_ref = DOME_R * ca
        in_drum_bed = abs(x_ref) <= DRUM_SADDLE_X and abs(sa) > 0.70
        z_top = DRUM_SADDLE_Z if in_drum_bed else DOME_CROWN_Z
        z_bot = DOME_SOFFIT_Z if not in_drum_bed else 4.220
        prof = [
            (DOME_PARAPET_IN,        z_bot),
            (DOME_PARAPET_IN,        z_top - 0.045),
            (DOME_PARAPET_IN + 0.06, z_top),
            (DOME_PARAPET_OUT - 0.06, z_top),
            (DOME_PARAPET_OUT,       z_top - 0.045),
            (DOME_PARAPET_OUT,       z_bot),
        ]
        crown_rings.append([(r * ca, r * sa, z) for r, z in prof])
    crown_mats = [1, 0, 0, 0, 0, 1]
    add_loft(bm, crown_rings, closed_u=True, closed_v=True, mat_fn=lambda iv, iu: crown_mats[iu])

    # 1B. Airtight Cylindrical Dome Pressure Wall (R = 15.10..15.65 m, Z = 0.000..4.400 m)
    #     Continuous all around EXCEPT the exact pad_sas_dome_door opening at +X (|theta| <= 4.35 deg)!
    #     Rear arc [76..284] deg also integrates the solid inner blast wall back to R = 13.50 m!
    def build_pressure_wall_arc(deg0: float, deg1: float, n_seg: int, r_in: float, r_out: float, z0: float, z1: float):
        degs = np.linspace(deg0, deg1, n_seg + 1)
        rings = []
        for d in degs:
            a = math.radians(float(d))
            ca, sa = math.cos(a), math.sin(a)
            rings.append([
                (r_in * ca,  r_in * sa,  z0),
                (r_in * ca,  r_in * sa,  z1),
                (r_out * ca, r_out * sa, z1),
                (r_out * ca, r_out * sa, z0),
            ])
        p_mats = [1, 0, 0, 1]
        add_loft(bm, rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_fn=lambda iv, iu: p_mats[iu], cap_mat_idx=1)

    # Doorway angular half-angle at R = 15.10 m for 2.24 m clear opening: asin(1.13 / 15.10) = 4.29 deg
    door_half_deg = 4.35
    # Front-North & Front-South airtight pressure cylinder walls (theta = +4.35..+76 and -76..-4.35 deg)
    build_pressure_wall_arc(door_half_deg, THETA_PRESS_END, 28, PRESSURE_WALL_IN, PRESSURE_WALL_OUT, 0.000, DOME_SOFFIT_Z + 0.02)
    build_pressure_wall_arc(-THETA_PRESS_END, -door_half_deg, 28, PRESSURE_WALL_IN, PRESSURE_WALL_OUT, 0.000, DOME_SOFFIT_Z + 0.02)
    # Portal lintel & sill spanning across [-4.50..+4.50] deg -> 100% airtight above Z = 3.06 m and below Z = 0.76 m!
    build_pressure_wall_arc(-door_half_deg - 0.25, door_half_deg + 0.25, 6, PRESSURE_WALL_IN, PRESSURE_WALL_OUT, COLLAR_FLOOR_Z + SAS_DOOR_H, DOME_SOFFIT_Z + 0.02)
    build_pressure_wall_arc(-door_half_deg - 0.25, door_half_deg + 0.25, 6, PRESSURE_WALL_IN, PRESSURE_WALL_OUT, 0.000, COLLAR_FLOOR_Z + 0.002)

    # Rear solid inner blast wall (theta = 76..284 deg, R = 13.50..15.65 m, Z = 0.000..4.42 m)
    build_pressure_wall_arc(THETA_PRESS_END - 0.2, 360.0 - THETA_PRESS_END + 0.2, 56, DOME_PARAPET_IN, PRESSURE_WALL_OUT, 0.000, DOME_SOFFIT_Z + 0.02)

    # 1C. Twin Armored Hydraulic Bearing Drum Trunnion Cradles on +-Y Flanks!
    #     Frames the recessed Z = 4.45 m saddle pocket (X in [-3.02,+3.02], |Y| in [13.50,15.68])
    #     with outer heavy bolted steel cheek flanges (|X| = 3.05..3.55, |Y| = 15.70..16.55) up to Z = 4.563 m
    #     and vertical structural buttresses grounded down to Z = 0.000 m!
    for sy in (1.0, -1.0):
        # Outer trunnion cradle apron shelf outside |Y| = 15.68..16.55, Z = 0.000..4.563 m
        y_mid_out = sy * 0.5 * (15.70 + DRUM_OUTER_Y)
        y_th_out = DRUM_OUTER_Y - 15.70
        add_box(bm, (0.0, y_mid_out, 0.5 * DOME_CROWN_Z), (2.0 * DRUM_CHEEK_X, y_th_out, DOME_CROWN_Z), mat_idx=0)
        # Twin side cheek flanges framing the drum saddle ends at X = +-3.28 m, |Y| = 13.52..15.72 m
        for sx in (-1.0, 1.0):
            x_ch = sx * 0.5 * (DRUM_SADDLE_X + 0.04 + DRUM_CHEEK_X)
            w_ch = DRUM_CHEEK_X - (DRUM_SADDLE_X + 0.04)
            add_box(bm, (x_ch, sy * 14.62, 4.485), (w_ch, 2.20, 0.156), mat_idx=0)
        # 3 heavy stepped external buttress legs supporting the trunnion cradle down to lunar ground Z = 0.000!
        for bx in (-2.55, 0.00, 2.55):
            butt_rings = [
                [(bx - 0.42, sy * 15.55, 0.000), (bx - 0.42, sy * 15.55, 4.46),
                 (bx - 0.42, sy * 16.62, 4.46),  (bx - 0.42, sy * 17.55, 2.95),
                 (bx - 0.42, sy * 18.65, 0.25),  (bx - 0.42, sy * 18.65, 0.000)],
                [(bx + 0.42, sy * 15.55, 0.000), (bx + 0.42, sy * 15.55, 4.46),
                 (bx + 0.42, sy * 16.62, 4.46),  (bx + 0.42, sy * 17.55, 2.95),
                 (bx + 0.42, sy * 18.65, 0.25),  (bx + 0.42, sy * 18.65, 0.000)],
            ]
            if sy < 0:
                butt_rings = [list(reversed(r)) for r in butt_rings]
            add_loft(bm, butt_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)

    # 1D. Rear Sintered-Regolith Armored Blast Berm & Coursed Basaltic Masonry Outer Drum (theta = 104..256 deg)
    n_rear = 48
    rear_degs = np.linspace(104.0, 256.0, n_rear + 1)
    rear_edge_mats = [1, 3, 3, 3, 0, 0, 0, 0, 2, 2, 1, 1, 0, 1]
    rear_rings = []
    for deg in rear_degs:
        a = math.radians(float(deg))
        ca, sa = math.cos(a), math.sin(a)
        zc = rear_berm_crest_z(float(deg))
        prof = [
            (PRESSURE_WALL_OUT - 0.06, 0.000),   # 0
            (PRESSURE_WALL_OUT - 0.06, 3.55),    # 1
            (16.65,                    zc),      # 2 regolith blast mound crest
            (17.70,                    min(zc - 0.08, 3.24 + 0.65 * (zc - 3.24))),  # 3
            (18.22,                    3.26),    # 4 outer steel collar lip
            (18.70,                    3.26),    # 5
            (R_OUTER_DRUM,             3.08),    # 6 hits exact Y = +-18.912 m!
            (R_OUTER_DRUM,             2.46),    # 7
            (R_OUTER_DRUM - 0.16,      2.36),    # 8 masonry upper setback
            (R_OUTER_DRUM - 0.12,      1.30),    # 9 masonry mid wall
            (R_OUTER_DRUM - 0.04,      0.28),    # 10 ground toe cove top
            (R_OUTER_DRUM - 0.22,      0.22),    # 11 cove back
            (R_OUTER_DRUM - 0.22,      0.10),    # 12
            (R_OUTER_DRUM,             0.000),   # 13 grounded base
        ]
        rear_rings.append([(r * ca, r * sa, z) for r, z in prof])
    add_loft(
        bm, rear_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_fn=lambda iv, iu: rear_edge_mats[iu], cap_mat_idx=0,
    )

    # Side retaining walls closing the rear masonry drum seamlessly into the +-Y trunnion zone (theta = 74..105 & 255..286)
    for sign in (1.0, -1.0):
        s_degs = np.linspace(74.0, 105.0, 12)
        if sign < 0:
            s_degs = s_degs[::-1]
        s_rings = []
        for deg in s_degs:
            a = math.radians(sign * float(deg))
            ca, sa = math.cos(a), math.sin(a)
            prof = [
                (17.50,               0.000),
                (17.50,               2.95),
                (18.30,               3.24),
                (18.70,               3.24),
                (R_OUTER_DRUM,        3.08),
                (R_OUTER_DRUM,        2.46),
                (R_OUTER_DRUM - 0.16, 2.36),
                (R_OUTER_DRUM - 0.12, 1.30),
                (R_OUTER_DRUM - 0.04, 0.28),
                (R_OUTER_DRUM - 0.22, 0.22),
                (R_OUTER_DRUM - 0.22, 0.10),
                (R_OUTER_DRUM,        0.000),
            ]
            s_rings.append([(r * ca, r * sa, z) for r, z in prof])
        s_mats = [1, 0, 0, 0, 0, 0, 2, 2, 1, 1, 0, 1]
        add_loft(bm, s_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_fn=lambda iv, iu: s_mats[iu], cap_mat_idx=0)

    # 1E. Rear Heavy Bolted-Steel Blast Buttress at -X reaching EXACT X = -20.000!
    buttress_rings = []
    for y_st, x_out, z_hi in [
        (-3.10, -18.70, 2.95),
        (-2.25, -19.72, 3.42),
        ( 0.00, X_REAR_TIP, 3.58),   # exact X = -20.000!
        (+2.25, -19.72, 3.42),
        (+3.10, -18.70, 2.95),
    ]:
        x_in = -18.10
        buttress_rings.append([
            (x_in,         y_st, 0.000),
            (x_in,         y_st, z_hi),
            (x_out + 0.55, y_st, z_hi),
            (x_out + 0.12, y_st, z_hi - 0.42),
            (x_out,        y_st, 0.34),
            (x_out,        y_st, 0.000),
        ])
    add_loft(bm, buttress_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_fn=lambda iv, iu: [1, 0, 0, 0, 0, 1][iu], cap_mat_idx=0)

    # 1F. Synchronized +X Pressurized `lunar_tube` Docking Collar (#193, #239) — 100% Enclosed Dark-Steel!
    #     Axis: Y = 0.000, Z_center = 2.500 m, Z_floor = 0.760 m
    #     Outer flange: x = 19.65..20.000 m, R_flange = 2.30 m (top flat crown clamped strictly to Z = 4.563 m!)
    #     Outer sleeve: x = 18.40..19.65 m, R_sleeve = 2.15 m (top clamped to Z = 4.563 m)
    #     Tube receiving socket (x = 18.96..20.00 m): R_pocket = 2.02 m (top clamped to Z = 4.50 m -> 63 mm solid steel cap!)
    #     Inner pressure bulkhead bore (x = 18.40..18.96 m): R_bore = 1.70 m (Z_apex = 4.20 m)
    add_clamped_collar_ring(
        bm, 19.650, X_FRONT_TIP, COLLAR_R_POCKET, COLLAR_R_FLANGE,
        z_max_in=4.500, z_max_out=DOME_CROWN_Z, z_bot_in=COLLAR_FLOOR_Z, segs=32, mat_out=1, mat_in=1,
    )
    add_clamped_collar_ring(
        bm, COLLAR_MATING_X, 19.650, COLLAR_R_POCKET, COLLAR_R_SLEEVE,
        z_max_in=4.500, z_max_out=DOME_CROWN_Z, z_bot_in=COLLAR_FLOOR_Z, segs=32, mat_out=1, mat_in=1,
    )
    add_clamped_collar_ring(
        bm, 18.440, COLLAR_MATING_X, COLLAR_R_BORE, COLLAR_R_SLEEVE,
        z_max_in=4.200, z_max_out=DOME_CROWN_Z, z_bot_in=COLLAR_FLOOR_Z, segs=32, mat_out=1, mat_in=1,
    )
    # Grounded heavy bolted steel collar cradle legs under the docking barrel (Z = 0.000..0.760 m, zero floating!)
    add_box(bm, (19.22, 0.0, 0.380), (1.42, 3.20, 0.760), mat_idx=1)
    for sy in (-1.0, 1.0):
        add_box(bm, (19.45, sy * 1.98, 0.65), (0.85, 0.44, 1.30), mat_idx=0)
    # Collar top fairing bridge tying collar crown smoothly into the SAS bulkhead
    add_box(bm, (18.68, 0.0, 4.38), (0.56, 1.80, 0.36), mat_idx=0)

    # 1G. Enclosed 2-Door Pressurized SAS Armored Exterior Shell (x = 15.50..18.46 m, Y in [-2.15, +2.15])
    #     Watertight wall segments leaving crisp openings for:
    #       - pad_sas_pier_door (x = 18.30, Y in [-1.12,+1.12], Z in [0.76,3.06])
    #       - pad_sas_dome_door (x = 15.70, Y in [-1.12,+1.12], Z in [0.76,3.06])
    #       - Twin panoramic armored side slit viewports (x = 16.25..17.75, Y = +-1.50..+-2.15, Z = 1.92..2.64)
    #     Plus slim armored lateral door-pocket housings on +Y (Y = +1.14..+3.58 m) so sliding doors NEVER poke out!
    # Solid SAS foundation plinth (Z = 0.000..0.760 m)
    add_box(bm, (17.00, 0.0, 0.380), (3.10, 4.30, 0.760), mat_idx=1)
    # Solid SAS armored roof deck (Z = 3.58..4.34 m) with chamfered side coping up to Z = 4.54 m into parapet!
    add_box(bm, (17.00, 0.0, 3.96), (3.10, 4.30, 0.76), mat_idx=0)
    add_box(bm, (16.40, 0.0, 4.44), (1.85, 3.20, 0.24), mat_idx=0)
    # SAS Side armored flank walls (|Y| = 1.56..2.15 m -> 0.59 m thick Direction B armor!)
    for sy in (-1.0, 1.0):
        wy = sy * 1.855
        wt = 0.590
        # Below viewport slit (Z = 0.76..1.92 m)
        add_box(bm, (17.00, wy, 1.340), (3.00, wt, 1.160), mat_idx=0)
        # Above viewport slit (Z = 2.64..3.58 m)
        add_box(bm, (17.00, wy, 3.110), (3.00, wt, 0.940), mat_idx=0)
        # Aft pier framing dome door & viewport (x = 15.50..16.25 m, Z = 1.92..2.64 m)
        add_box(bm, (15.875, wy, 2.280), (0.750, wt, 0.720), mat_idx=0)
        # Fore pier framing pier door & viewport (x = 17.75..18.50 m, Z = 1.92..2.64 m)
        add_box(bm, (18.125, wy, 2.280), (0.750, wt, 0.720), mat_idx=0)
        # Bulkhead door cheek jambs narrowing 3.00 m SAS cavity cleanly to 2.24 m clear doors at x=18.30 & x=15.70!
        add_box(bm, (SAS_PIER_DOOR_X, sy * 1.36, 1.910), (0.36, 0.48, 2.30), mat_idx=1)
        add_box(bm, (SAS_DOME_DOOR_X, sy * 1.36, 1.910), (0.36, 0.48, 2.30), mat_idx=1)
    # Door lintels at x = 18.30 and x = 15.70 (Z = 3.06..3.60 m)
    add_box(bm, (SAS_PIER_DOOR_X, 0.0, 3.330), (0.36, 3.20, 0.540), mat_idx=1)
    add_box(bm, (SAS_DOME_DOOR_X, 0.0, 3.330), (0.36, 3.20, 0.540), mat_idx=1)

    # Twin Slim Armored Lateral Door-Pocket Actuator Fins on +Y (100% encloses open sliding doors Y in [1.18..3.42]!)
    for px_door in (SAS_PIER_DOOR_X, SAS_DOME_DOOR_X):
        add_box(bm, (px_door, 2.38, 1.72), (0.34, 2.48, 3.44), mat_idx=1)
        add_box(bm, (px_door, 3.60, 1.72), (0.42, 0.14, 3.48), mat_idx=0)

    # 1H. Twin Exterior EVA Retaining Drums & Climbing Parapets (theta = +-20..+-74 deg, R = 18.25..18.912 m)
    n_eva_p = 26
    for sign in (1.0, -1.0):
        degs = np.linspace(THETA_EVA_START - 0.5, THETA_EVA_END + 0.5, n_eva_p + 1)
        if sign < 0:
            degs = degs[::-1]
        p_rings = []
        for deg in degs:
            a = math.radians(sign * float(deg))
            ca, sa = math.cos(a), math.sin(a)
            zr = eva_ramp_z_for_deg(abs(float(deg)))
            z_top = zr + 0.96
            z_collar_bot = max(0.46, z_top - 0.62)
            z_mid_mas = 0.5 * (max(0.36, z_collar_bot - 0.06) + 0.28)
            prof = [
                (R_EVA_OUT,           0.000),
                (R_EVA_OUT,           z_top - 0.10),
                (R_EVA_OUT + 0.14,    z_top),
                (R_OUTER_DRUM - 0.12, z_top),
                (R_OUTER_DRUM,        z_top - 0.14),
                (R_OUTER_DRUM,        z_collar_bot),
                (R_OUTER_DRUM - 0.14, max(0.36, z_collar_bot - 0.06)),
                (R_OUTER_DRUM - 0.09, z_mid_mas),
                (R_OUTER_DRUM - 0.04, 0.28),
                (R_OUTER_DRUM - 0.22, 0.22),
                (R_OUTER_DRUM - 0.22, 0.10),
                (R_OUTER_DRUM,        0.000),
            ]
            p_rings.append([(r * ca, r * sa, z) for r, z in prof])
        par_mats = [1, 0, 0, 0, 0, 0, 2, 2, 1, 1, 0, 1]
        add_loft(bm, p_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_fn=lambda iv, iu: par_mats[iu], cap_mat_idx=0)

    return link_mesh(
        "lunar_pad_armor_shell",
        bm,
        [mats["steel_armor"], mats["steel_dark"], mats["regolith_masonry"], mats["regolith_berm"]],
        smooth=True, sharp_deg=34.0, uv_scale=0.48, uv_mode="cyl", weld_dist=0.0,
    )


# ---------------------------------------------------------------------------
# Stage 2: Monolithic Flat Circular Shuttle Deck & Exterior EVA Aprons
# ---------------------------------------------------------------------------
def build_deck_and_aprons(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Dead-flat circular bolted-steel shuttle deck at EXACT Z = 2.4823 m across ALL of
    R <= 12.68 m (plus rear extension to R = 13.55 m and twin upper arrival thresholds at
    theta = +-67..+-76 deg), solid down to Z = 0.000 m, plus exterior EVA entry aprons.
    """
    bm = bmesh.new()

    # 2A. Complete solid circular landing deck disc (R <= 12.68 m, Z = DECK_Z exact, 64 segs)
    n_circ = 64
    angs = [math.tau * i / n_circ for i in range(n_circ)]
    radii = [2.20, 4.80, 7.60, 10.20, DECK_RADIUS_CLEAR, DECK_RADIUS_FRONT]

    c_top = bm.verts.new((0.0, 0.0, DECK_Z))
    c_bot = bm.verts.new((0.0, 0.0, 0.000))
    rings = [[bm.verts.new((r * math.cos(a), r * math.sin(a), DECK_Z)) for a in angs] for r in radii]
    bot_ring = [bm.verts.new((DECK_RADIUS_FRONT * math.cos(a), DECK_RADIUS_FRONT * math.sin(a), 0.000)) for a in angs]

    for i in range(n_circ):
        j = (i + 1) % n_circ
        f = bm.faces.new((c_top, rings[0][i], rings[0][j]))
        f.material_index = 0
    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        for i in range(n_circ):
            j = (i + 1) % n_circ
            f = bm.faces.new((r0[i], r1[i], r1[j], r0[j]))
            f.material_index = 0
    for i in range(n_circ):
        j = (i + 1) % n_circ
        fs = bm.faces.new((bot_ring[i], bot_ring[j], rings[-1][j], rings[-1][i]))
        fs.material_index = 1
        fb = bm.faces.new((c_bot, bot_ring[j], bot_ring[i]))
        fb.material_index = 1

    # 2B. Rear deck perimeter collar slab (theta = 67..293 deg, R = 12.64..13.55 m, Z = DECK_Z exact)
    #     Includes the rear arc AND seamless overlap with twin upper arrival landings!
    rear_degs = np.linspace(THETA_PRESS_TOP, 360.0 - THETA_PRESS_TOP, 44)
    rd_rings = []
    for deg in rear_degs:
        a = math.radians(float(deg))
        ca, sa = math.cos(a), math.sin(a)
        rd_rings.append([
            (12.64 * ca, 12.64 * sa, 0.000),
            (12.64 * ca, 12.64 * sa, DECK_Z),
            (13.54 * ca, 13.54 * sa, DECK_Z),
            (13.54 * ca, 13.54 * sa, 0.000),
        ])
    add_loft(bm, rd_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_fn=lambda iv, iu: 0 if iu == 1 else 1, cap_mat_idx=1)

    # 2C. Twin Exterior EVA Ground Apron Plazas (flanking +X collar, clear of lunar_tube |Y|<=2.30!)
    #     -Y side: grounded EVA Pad-Ops Dome Control Plaza (X in [16.0..19.2], Y in [-6.1..-3.0])
    #     +Y side: grounded EVA Ramp Arrival Plaza (X in [16.0..18.9], Y in [+3.8..+6.1])
    for sy, y_in, y_out, x_in, x_out in [
        (-1.0, -3.00, -6.10, 15.80, 18.85),
        (+1.0,  3.75,  6.10, 15.80, 18.70),
    ]:
        # Flat EVA arrival plaza slab (Z = 0.000..EVA_PLAZA_Z)
        pts_p = [(x_in, y_in), (x_out, y_in), (x_out, y_out), (x_in, y_out)]
        if sy < 0:
            pts_p = pts_p[::-1]
        add_prism_xy(bm, pts_p, 0.000, EVA_PLAZA_Z, mat_idx=0)
        # Gentle 11% exterior approach apron from ground (Z = 0.004) up to EVA_PLAZA_Z (0.200) over 1.75 m!
        x_lip = min(19.90, x_out + 1.65)
        ap_rings = [
            [(x_out - 0.02, y_in, 0.000), (x_out - 0.02, y_in, EVA_PLAZA_Z - 0.001),
             (x_lip, y_in, 0.004), (x_lip, y_in, 0.000)],
            [(x_out - 0.02, y_out, 0.000), (x_out - 0.02, y_out, EVA_PLAZA_Z - 0.001),
             (x_lip, y_out, 0.004), (x_lip, y_out, 0.000)],
        ]
        if sy < 0:
            ap_rings = ap_rings[::-1]
        add_loft(bm, ap_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_fn=lambda iv, iu: 0 if iu == 1 else 1, cap_mat_idx=1)

    return link_mesh(
        "lunar_pad_deck_apron",
        bm,
        [mats["steel_deck"], mats["steel_dark"]],
        smooth=False, uv_scale=0.30, uv_mode="box", weld_dist=0.0,
    )


# ---------------------------------------------------------------------------
# Stage 3: Pressurized Boarding Ramps (Interior!) + Exterior EVA Ramps
# ---------------------------------------------------------------------------
def build_walkable_ramps(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Watertight walkable slabs (0 non-manifold, 0 boundary edges):
      - Pressurized +X collar deck + 2-door SAS vestibule floor (Z = 0.760 m, low-metallic!)
      - Pressurized arrival foyer + twin curved interior boarding ramps (R = 12.72..15.08 m,
        Z = 0.760 -> 2.4823 m, <= 12.90% inner slope, emerging onto shuttle deck inside R < 13.4 m!)
      - Twin exterior EVA maintenance ramps (R = 16.00..18.25 m, Z = 0.200 -> 1.850 m, <= 12.84%!)

    Material indices:
      0: sas_deck_light (bright warm-lit low-metallic pressurized interior walkway deck)
      1: steel_deck     (exterior dark-steel EVA ramp tread)
      2: steel_dark     (solid grounded foundation undersides & curbs)
    """
    bm = bmesh.new()

    # 3A. Pressurized +X Collar Floor & 2-Door SAS Vestibule Floor Slab (Z = 0.760 m exact!)
    #     Collar throat (x = 18.30..19.98, Y in [-1.14, +1.14])
    add_box(bm, (19.14, 0.0, 0.5 * COLLAR_FLOOR_Z), (1.68, 2.28, COLLAR_FLOOR_Z), mat_idx=0)
    #     SAS vestibule floor (x = 15.08..18.30, Y in [-1.54, +1.54]) -> seamlessly meets foyer!
    add_box(bm, (16.69, 0.0, 0.5 * COLLAR_FLOOR_Z), (3.22, 3.08, COLLAR_FLOOR_Z), mat_idx=0)

    # 3B. Continuous Pressurized Arrival Foyer + Twin Curved Interior Boarding Ramps!
    #     Spans theta = -76..+76 deg, R = 12.72..15.08 m (width = 2.36 m >= 2.20 m!).
    #     Solid grounded slab underneath every station down to Z = 0.000 m!
    p_degs = list(np.linspace(-THETA_PRESS_END, -THETA_PRESS_TOP, 7, endpoint=False))
    p_degs += list(np.linspace(-THETA_PRESS_TOP, -THETA_PRESS_START, 28, endpoint=False))
    p_degs += list(np.linspace(-THETA_PRESS_START, THETA_PRESS_START, 8, endpoint=False))
    p_degs += list(np.linspace(THETA_PRESS_START, THETA_PRESS_TOP, 28, endpoint=False))
    p_degs += list(np.linspace(THETA_PRESS_TOP, THETA_PRESS_END, 8))
    p_rings = []
    for deg in p_degs:
        a = math.radians(float(deg))
        ca, sa = math.cos(a), math.sin(a)
        zr = press_ramp_z_for_deg(abs(float(deg)))
        p_rings.append([
            (R_PRESS_IN * ca,  R_PRESS_IN * sa,  0.000),
            (R_PRESS_IN * ca,  R_PRESS_IN * sa,  zr),
            (R_PRESS_OUT * ca, R_PRESS_OUT * sa, zr),
            (R_PRESS_OUT * ca, R_PRESS_OUT * sa, 0.000),
        ])
    add_loft(bm, p_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_fn=lambda iv, iu: 0 if iu == 1 else 2, cap_mat_idx=2)

    # 3C. Twin Exterior EVA Maintenance Ramps (theta = +-20..+-74 deg, R = 16.00..18.25 m)
    for sign in (1.0, -1.0):
        e_degs = list(np.linspace(THETA_EVA_START, THETA_EVA_TOP, 24, endpoint=False))
        e_degs += list(np.linspace(THETA_EVA_TOP, THETA_EVA_END, 6))
        if sign < 0:
            e_degs = e_degs[::-1]
        e_rings = []
        for deg in e_degs:
            a = math.radians(sign * float(deg))
            ca, sa = math.cos(a), math.sin(a)
            zr = eva_ramp_z_for_deg(abs(float(deg)))
            e_rings.append([
                (R_EVA_IN * ca,  R_EVA_IN * sa,  0.000),
                (R_EVA_IN * ca,  R_EVA_IN * sa,  zr),
                (R_EVA_OUT * ca, R_EVA_OUT * sa, zr),
                (R_EVA_OUT * ca, R_EVA_OUT * sa, 0.000),
            ])
        add_loft(bm, e_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_fn=lambda iv, iu: 1 if iu == 1 else 2, cap_mat_idx=2)

    return link_mesh(
        "lunar_pad_ramps",
        bm,
        [mats["sas_deck_light"], mats["steel_deck"], mats["steel_dark"]],
        smooth=False, uv_scale=0.30, uv_mode="box", weld_dist=0.0,
    )


# ---------------------------------------------------------------------------
# Stage 4: Pressurized 2-Door SAS Interior, Gauges, Boarding Gallery Liner & Overlook Rail
# ---------------------------------------------------------------------------
def build_sas_and_gallery_interior(mats: dict[str, bpy.types.Material]) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Bright warm low-metallic Direction B pressurized SAS vestibule & curved boarding gallery
    liner, pressure gauges, interlock LED ring, overhead soffit & handrails, plus strictly
    planar `arch_glass` panes (0.000 mm warp!).

    Every ceiling/wall slab is closed solid geometry with verified inward/downward normals
    (zero single-sided flipped normals in DX12!).

    Material indices on `lunar_pad_sas_interior`:
      0: sas_wall_ivory (warm aerospace champagne-ivory composite walls & soffits, metal=0.04)
      1: sas_trim       (medium slate rib trim, door frames, console bezels, metal=0.09)
      2: sas_grate      (recessed airlock dust-trap steel floor grating, metal=0.08)
      3: sas_warm_led   (warm-white interior ceiling & gallery light bars)
      4: amber_beacon   (amber pressure interlock ring & safety chevrons)
      5: cyan_telemetry (glowing cyan pressure gauges & atmosphere status panels)
      6: marking_yellow (yellow hazard stripes framing airlock bulkheads)
      7: steel_bolts    (brushed stainless handrails, O2 equalization pipes & gauge rims)
    """
    bm = bmesh.new()
    bm_glass = bmesh.new()

    # 4A. SAS Vestibule Warm Champagne-Ivory Interior Walls & Ceiling (x = 15.86..18.14, Y in [-1.50,+1.50])
    #     Closed solid 5 cm interior composite liner panels inset cleanly inside armor shell -> 100% inward normals!
    # Ceiling liner slab (bottom face exact Z = SAS_CEIL_Z = 3.56 m, nz = -1.0!)
    add_box(bm, (17.00, 0.0, SAS_CEIL_Z + 0.03), (2.46, 3.06, 0.06), mat_idx=0)
    # Chamfered upper ceiling cove ribs & warm-white linear ceiling light bars
    for sy in (-1.0, 1.0):
        add_box(bm, (17.00, sy * 1.18, SAS_CEIL_Z - 0.035), (2.18, 0.16, 0.05), mat_idx=3)
        # Side interior composite walls (below and above the panoramic slit window x = 16.25..17.75, Z = 1.92..2.64)
        wy_in = sy * (SAS_CHAMBER_HALF_W + 0.03)
        add_box(bm, (17.00, wy_in, 1.34), (2.36, 0.06, 1.14), mat_idx=0)
        add_box(bm, (17.00, wy_in, 3.10), (2.36, 0.06, 0.90), mat_idx=0)
        add_box(bm, (16.05, wy_in, 2.28), (0.42, 0.06, 0.72), mat_idx=0)
        add_box(bm, (17.95, wy_in, 2.28), (0.42, 0.06, 0.72), mat_idx=0)
        # Panoramic slit window deep beveled bezel frame (dark trim!)
        add_box(bm, (17.00, sy * 1.72, 1.92), (1.56, 0.46, 0.07), mat_idx=1)
        add_box(bm, (17.00, sy * 1.72, 2.64), (1.56, 0.46, 0.07), mat_idx=1)
        add_box(bm, (16.25, sy * 1.72, 2.28), (0.07, 0.46, 0.74), mat_idx=1)
        add_box(bm, (17.75, sy * 1.72, 2.28), (0.07, 0.46, 0.74), mat_idx=1)

        # Strictly planar SAS panoramic side slit viewport glass (`arch_glass`, 0.000 mm warp!)
        gy = sy * 1.78
        pts_g = [
            Vector((16.28, gy, 1.95)),
            Vector((17.72, gy, 1.95)),
            Vector((17.72, gy, 2.61)),
            Vector((16.28, gy, 2.61)),
        ]
        if sy < 0:
            pts_g = pts_g[::-1]
        bm_glass.faces.new([bm_glass.verts.new(p) for p in pts_g])

        # Recessed Pressure Status Gauges & Equalization Manifold Console on BOTH SAS walls!
        # Lower telemetry panel below window (x = 17.00, Z = 1.38 m)
        add_box(bm, (17.00, sy * 1.46, 1.42), (1.16, 0.08, 0.62), mat_idx=1)
        add_box(bm, (17.00, sy * 1.415, 1.46), (0.86, 0.025, 0.34), mat_idx=5)  # Glowing cyan pressure schematic!
        add_box(bm, (17.00, sy * 1.415, 1.20), (0.94, 0.025, 0.05), mat_idx=4)  # Amber interlock status strip!
        # Twin analog dial pressure gauges flanking the screen + vertical O2 equalization pipes
        for gx in (16.22, 17.78):
            add_cylinder(bm, (gx, sy * 1.48, 1.54), (gx, sy * 1.40, 1.54), 0.11, 0.10, segs=12, mat_idx=7)
            add_cylinder(bm, (gx, sy * 1.41, 1.54), (gx, sy * 1.39, 1.54), 0.08, 0.08, segs=12, mat_idx=5)
            add_cylinder(bm, (gx, sy * 1.44, 0.86), (gx, sy * 1.44, 3.44), 0.036, 0.036, segs=8, mat_idx=7)
            add_box(bm, (gx, sy * 1.43, 1.15), (0.14, 0.09, 0.09), mat_idx=4)  # valve handle

    # Overhead Illuminated Cyan + Amber Pressure Interlock Ring inside SAS ceiling (Z = 3.48 m!)
    add_ring_tube(bm, Vector((17.00, 0.0, SAS_CEIL_Z - 0.05)), Z_AXIS, 0.72, 0.86, 0.06, segs=24, mat_idx=1)
    add_ring_tube(bm, Vector((17.00, 0.0, SAS_CEIL_Z - 0.09)), Z_AXIS, 0.75, 0.83, 0.04, segs=24, mat_idx=4)
    add_ring_tube(bm, Vector((17.00, 0.0, SAS_CEIL_Z - 0.09)), Z_AXIS, 0.62, 0.68, 0.04, segs=24, mat_idx=5)

    # Airlock Grated Steel Dust-Trap Floor Pad & Ribbed Bezel inside SAS (`Z = 0.764 m`, 4 mm flush!)
    add_box(bm, (17.00, 0.0, COLLAR_FLOOR_Z + 0.002), (1.96, 2.24, 0.004), mat_idx=2)
    for gx in np.linspace(16.12, 17.88, 9):
        add_box(bm, (float(gx), 0.0, COLLAR_FLOOR_Z + 0.0045), (0.045, 2.18, 0.004), mat_idx=1)

    # Bold Direction B Yellow/Black Pressure Bulkhead Portal Surrounds on BOTH SAS doors!
    for dx_door in (SAS_PIER_DOOR_X, SAS_DOME_DOOR_X):
        for side_x in (-0.21, 0.21):
            px = dx_door + side_x
            # Overhead portal lintel beam + glowing cyan/amber door status bar
            add_box(bm, (px, 0.0, COLLAR_FLOOR_Z + SAS_DOOR_H + 0.10), (0.06, SAS_DOOR_W + 0.36, 0.20), mat_idx=1)
            add_box(bm, (px + (0.025 if side_x > 0 else -0.025), 0.0, COLLAR_FLOOR_Z + SAS_DOOR_H + 0.10), (0.02, 1.40, 0.06), mat_idx=5)
            # Side hazard pillars
            for sy in (-1.0, 1.0):
                py = sy * (SAS_DOOR_W * 0.5 + 0.11)
                add_box(bm, (px, py, COLLAR_FLOOR_Z + 0.5 * SAS_DOOR_H), (0.06, 0.22, SAS_DOOR_H), mat_idx=1)
                for k in range(6):
                    zk = COLLAR_FLOOR_Z + 0.24 + k * 0.36
                    add_box(bm, (px + (0.025 if side_x > 0 else -0.025), py, zk), (0.02, 0.16, 0.16), mat_idx=6 if k % 2 == 0 else 1)

    # Collar Interior Warm Champagne-Ivory Liner (x = 18.46..18.95 m, strictly INSIDE dark-steel barrel R <= 1.69 m!)
    for sy in (-1.0, 1.0):
        add_box(bm, (18.70, sy * 1.24, 1.92), (0.46, 0.06, 2.28), mat_idx=0)
    add_box(bm, (18.70, 0.0, 3.22), (0.46, 2.48, 0.06), mat_idx=0)
    add_box(bm, (18.70, 0.0, 3.16), (0.40, 0.44, 0.04), mat_idx=3)

    # 4B. Curved Pressurized Boarding Gallery Interior Liner, Overhead Soffit & Handrails (theta = -76..+76 deg!)
    #     Warm champagne-ivory solid panels lining the inside of the airtight cylinder (R = 15.04..15.10 m)
    #     and solid ceiling soffit panels beneath the dome parapet crown (R = 13.52..15.08 m, Z = 4.35..4.40 m)!
    def build_gallery_wall_arc(deg0: float, deg1: float, n_seg: int):
        degs = np.linspace(deg0, deg1, n_seg + 1)
        w_rings = []
        for deg in degs:
            a = math.radians(float(deg))
            ca, sa = math.cos(a), math.sin(a)
            zb = press_ramp_z_for_deg(abs(float(deg)))
            w_rings.append([
                (15.03 * ca, 15.03 * sa, zb),
                (15.03 * ca, 15.03 * sa, 4.35),
                (15.10 * ca, 15.10 * sa, 4.35),
                (15.10 * ca, 15.10 * sa, zb),
            ])
        add_loft(bm, w_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)

    build_gallery_wall_arc(4.5, THETA_PRESS_END, 26)
    build_gallery_wall_arc(-THETA_PRESS_END, -4.5, 26)

    # Continuous downward-facing warm champagne-ivory gallery ceiling soffit slab (Z = 4.35..4.40 m, R = 13.52..15.08 m)
    sof_degs = np.linspace(-THETA_PRESS_END, THETA_PRESS_END, 44)
    sof_rings = []
    for deg in sof_degs:
        a = math.radians(float(deg))
        ca, sa = math.cos(a), math.sin(a)
        sof_rings.append([
            (13.52 * ca, 13.52 * sa, 4.35),
            (13.52 * ca, 13.52 * sa, 4.40),
            (15.08 * ca, 15.08 * sa, 4.40),
            (15.08 * ca, 15.08 * sa, 4.35),
        ])
    add_loft(bm, sof_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)

    # Continuous warm-white linear overhead gallery light strip under the soffit (R = 14.30 m, Z = 4.33 m!)
    led_pts = [
        Vector((14.30 * math.cos(math.radians(d)), 14.30 * math.sin(math.radians(d)), 4.335))
        for d in np.linspace(-THETA_PRESS_END + 2.0, THETA_PRESS_END - 2.0, 42)
    ]
    add_tube_polyline(bm, led_pts, 0.055, segs=6, mat_idx=3, cap=True)

    # Vertical structural slate ribs & brushed-stainless wall handrails along the pressurized boarding gallery!
    for sign in (1.0, -1.0):
        for deg in np.linspace(10.0, 70.0, 6):
            a = math.radians(sign * float(deg))
            ca, sa = math.cos(a), math.sin(a)
            rot_z = Matrix.Rotation(a, 3, "Z")
            zb = press_ramp_z_for_deg(float(deg))
            add_box(bm, (15.00 * ca, 15.00 * sa, 0.5 * (zb + 4.35)), (0.09, 0.14, 4.35 - zb), mat_idx=1, rot=rot_z)
        # Continuous stainless wall handrail along outer ramp wall (R = 14.92 m, Z = ramp_z + 0.94 m)
        hr_pts = [
            Vector((14.92 * math.cos(math.radians(sign * d)), 14.92 * math.sin(math.radians(sign * d)), press_ramp_z_for_deg(d) + 0.94))
            for d in np.linspace(8.0, THETA_PRESS_END - 2.0, 22)
        ]
        add_tube_polyline(bm, hr_pts, 0.032, segs=6, mat_idx=7, cap=True)
        # Warm-amber low-level ramp edge LED ribbon on outer ramp wall (Z = ramp_z + 0.14 m)
        amb_pts = [
            Vector((14.98 * math.cos(math.radians(sign * d)), 14.98 * math.sin(math.radians(sign * d)), press_ramp_z_for_deg(d) + 0.14))
            for d in np.linspace(7.0, THETA_PRESS_END - 1.5, 22)
        ]
        add_tube_polyline(bm, amb_pts, 0.036, segs=6, mat_idx=4, cap=True)

    # 4C. Pressurized Deck Overlook Armored Glass & Titanium Balustrade (`R = 12.69 m`, `theta in [-66, +66] deg`)
    #     Strictly OUTSIDE `R <= 12.60 m` shuttle clearance! Protects deck rim while giving passengers on
    #     the boarding ramp a panoramic view of the parked shuttle & glass clamshell dome!
    n_bal = 12
    bal_degs = np.linspace(-66.0, 66.0, n_bal + 1)
    r_bal = 12.71
    z_rail_bot = DECK_Z + 0.08
    z_rail_top = DECK_Z + 0.94
    # Low brushed-titanium curb base (R = 12.68..12.75 m, Z = DECK_Z..DECK_Z+0.12)
    curb_rings = []
    for d in bal_degs:
        a = math.radians(float(d))
        ca, sa = math.cos(a), math.sin(a)
        curb_rings.append([
            (12.68 * ca, 12.68 * sa, DECK_Z),
            (12.68 * ca, 12.68 * sa, DECK_Z + 0.12),
            (12.76 * ca, 12.76 * sa, DECK_Z + 0.12),
            (12.76 * ca, 12.76 * sa, DECK_Z),
        ])
    add_loft(bm, curb_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=1)

    # Stanchion posts, top brushed-titanium handrail, and 12 STRICTLY PLANAR `arch_glass` chord quads!
    for i, d in enumerate(bal_degs):
        a = math.radians(float(d))
        ca, sa = math.cos(a), math.sin(a)
        rot_z = Matrix.Rotation(a, 3, "Z")
        add_box(bm, (r_bal * ca, r_bal * sa, 0.5 * (DECK_Z + z_rail_top)), (0.075, 0.075, z_rail_top - DECK_Z), mat_idx=1, rot=rot_z)
        if i < n_bal:
            a1 = math.radians(float(bal_degs[i + 1]))
            p0 = Vector((r_bal * math.cos(a), r_bal * math.sin(a), z_rail_top))
            p1 = Vector((r_bal * math.cos(a1), r_bal * math.sin(a1), z_rail_top))
            add_cylinder(bm, p0, p1, 0.036, 0.036, segs=8, mat_idx=7, cap=True)
            # Strictly planar balustrade glass chord quad (`max_warp == 0.0000 mm`!)
            g0 = Vector((r_bal * math.cos(a), r_bal * math.sin(a), z_rail_bot + 0.04))
            g1 = Vector((r_bal * math.cos(a1), r_bal * math.sin(a1), z_rail_bot + 0.04))
            g2 = Vector((r_bal * math.cos(a1), r_bal * math.sin(a1), z_rail_top - 0.04))
            g3 = Vector((r_bal * math.cos(a), r_bal * math.sin(a), z_rail_top - 0.04))
            bm_glass.faces.new([bm_glass.verts.new(p) for p in (g0, g1, g2, g3)])

    # Interior inner-wall composite cladding under the deck curb facing the ramp (R = 12.68..12.73 m)
    in_clad_rings = []
    for d in np.linspace(-66.0, 66.0, 32):
        a = math.radians(float(d))
        ca, sa = math.cos(a), math.sin(a)
        zr = press_ramp_z_for_deg(abs(float(d)))
        z_hi = max(zr + 0.06, DECK_Z)
        in_clad_rings.append([
            (12.68 * ca, 12.68 * sa, zr),
            (12.68 * ca, 12.68 * sa, z_hi),
            (12.73 * ca, 12.73 * sa, z_hi),
            (12.73 * ca, 12.73 * sa, zr),
        ])
    add_loft(bm, in_clad_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)

    # Inner-wall brushed-stainless handrail on the ramp side (`R = 12.82 m`)
    for sign in (1.0, -1.0):
        in_hr = [
            Vector((12.82 * math.cos(math.radians(sign * d)), 12.82 * math.sin(math.radians(sign * d)), press_ramp_z_for_deg(d) + 0.92))
            for d in np.linspace(8.0, 64.0, 18)
        ]
        add_tube_polyline(bm, in_hr, 0.030, segs=6, mat_idx=7, cap=True)

    sas_obj = link_mesh(
        "lunar_pad_sas_interior",
        bm,
        [
            mats["sas_wall_ivory"], mats["sas_trim"], mats["sas_grate"], mats["sas_warm_led"],
            mats["amber_beacon"], mats["cyan_telemetry"], mats["marking_yellow"], mats["steel_bolts"],
        ],
        smooth=True, sharp_deg=35.0, uv_scale=0.5, uv_mode="box", weld_dist=0.0,
    )
    glass_obj = link_mesh(
        "lunar_pad_glass",
        bm_glass,
        [mats["glass"]],
        smooth=False, uv_scale=0.5, uv_mode="box", weld_dist=0.0, recalc_normals=False,
    )
    return sas_obj, glass_obj


# ---------------------------------------------------------------------------
# Stage 5: Flush Deck Target Markings, Chevrons, Hazard Stripes & Plate Seams
# ---------------------------------------------------------------------------
def build_deck_markings(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Crisp geometric deck markings strictly within Z <= 2.4846 m inside R <= 12.60 m!"""
    bm = bmesh.new()
    z0 = DECK_Z - 0.0010
    z1 = DECK_Z + 0.0022  # 2.4845 m -> within 2.5 mm of 2.4823 m!

    # 5A. Pale-titanium circular guidance ring (R = 7.48 .. 7.96 m, 64 segs)
    n_ring = 64
    for i in range(n_ring):
        a0 = math.tau * i / n_ring
        a1 = math.tau * (i + 1) / n_ring
        pts = [
            (7.48 * math.cos(a0), 7.48 * math.sin(a0)),
            (7.96 * math.cos(a0), 7.96 * math.sin(a0)),
            (7.96 * math.cos(a1), 7.96 * math.sin(a1)),
            (7.48 * math.cos(a1), 7.48 * math.sin(a1)),
        ]
        add_prism_xy(bm, pts, z0, z1, mat_idx=0)

    # 4 cardinal cross-tick notches
    for tx, ty, sx, sy in [
        ( 7.72,  0.00, 1.85, 0.36),
        (-7.72,  0.00, 1.85, 0.36),
        ( 0.00,  7.72, 0.36, 1.85),
        ( 0.00, -7.72, 0.36, 1.85),
    ]:
        add_box(bm, (tx, ty, 0.5 * (z0 + z1)), (sx, sy, (z1 - z0) + 0.0003), mat_idx=0)

    # 5B. Four glowing warm-amber L-shaped shuttle touchdown corner brackets
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            cx, cy = sx * 3.85, sy * 3.15
            add_box(bm, (cx - sx * 0.92, cy, 0.5 * (z0 + z1) - 0.0003), (2.40, 0.62, z1 - z0), mat_idx=2)
            add_box(bm, (cx, cy - sy * 0.80, 0.5 * (z0 + z1) - 0.0003), (0.62, 2.16, z1 - z0), mat_idx=2)
            add_box(bm, (cx - sx * 0.92, cy, 0.5 * (z0 + z1) + 0.0002), (2.24, 0.44, z1 - z0), mat_idx=1)
            add_box(bm, (cx, cy - sy * 0.80, 0.5 * (z0 + z1) + 0.0002), (0.44, 2.00, z1 - z0), mat_idx=1)

    # 5C. Interlocking deck plate expansion seam channels (R = 5.35, 10.45 m + 8 radial spokes)
    z_seam1 = DECK_Z + 0.0014
    for r_s in (5.35, 10.45):
        for i in range(48):
            a0 = math.tau * i / 48
            a1 = math.tau * (i + 1) / 48
            pts = [
                ((r_s - 0.03) * math.cos(a0), (r_s - 0.03) * math.sin(a0)),
                ((r_s + 0.03) * math.cos(a0), (r_s + 0.03) * math.sin(a0)),
                ((r_s + 0.03) * math.cos(a1), (r_s + 0.03) * math.sin(a1)),
                ((r_s - 0.03) * math.cos(a1), (r_s - 0.03) * math.sin(a1)),
            ]
            add_prism_xy(bm, pts, z0, z_seam1, mat_idx=2)
    for k in range(8):
        ang = math.radians(22.5 + k * 45.0)
        rot_z = Matrix.Rotation(ang, 3, "Z")
        r_mid = 0.5 * (5.35 + 12.40)
        add_box(bm, (r_mid * math.cos(ang), r_mid * math.sin(ang), 0.5 * (z0 + z_seam1)), (7.00, 0.055, z_seam1 - z0), mat_idx=2, rot=rot_z)

    # 5D. 4 Ultra-Flush Amber Touchdown Marker Discs along Front Rim (R = 12.25 m, Z <= 2.4845 m!)
    for deg in (-48.0, -16.0, 16.0, 48.0):
        a = math.radians(deg)
        px, py = 12.25 * math.cos(a), 12.25 * math.sin(a)
        add_cylinder(bm, (px, py, z0), (px, py, z1 - 0.0003), 0.24, 0.24, segs=12, mat_idx=2)
        add_cylinder(bm, (px, py, z0), (px, py, z1), 0.17, 0.17, segs=12, mat_idx=1)

    # 5E. Yellow/Black Hazard Thresholds at Twin Pressurized Deck Emergence Portals (theta = +-67..+-76 deg, R = 12.75..13.35)
    for sign in (1.0, -1.0):
        n_hz = 8
        d0, d1 = THETA_PRESS_TOP + 0.5, THETA_PRESS_END - 0.5
        for k in range(n_hz):
            a0 = math.radians(sign * (d0 + (d1 - d0) * k / n_hz))
            a1 = math.radians(sign * (d0 + (d1 - d0) * (k + 1) / n_hz))
            pts = [
                (12.76 * math.cos(a0), 12.76 * math.sin(a0)),
                (13.32 * math.cos(a0), 13.32 * math.sin(a0)),
                (13.32 * math.cos(a1), 13.32 * math.sin(a1)),
                (12.76 * math.cos(a1), 12.76 * math.sin(a1)),
            ]
            if sign < 0:
                pts = pts[::-1]
            add_prism_xy(bm, pts, z0, DECK_Z + 0.004, mat_idx=3 if k % 2 == 0 else 2)

    # 5F. Pressurized Boarding Ramp Directional Chevrons (R = 13.90 m, theta = +-26, +-48 deg)
    def add_sloped_patch(pts_xy, z_fn, thickness: float, mat_idx: int):
        vb = [bm.verts.new((x, y, z_fn(x, y) - 0.002)) for x, y in pts_xy]
        vt = [bm.verts.new((x, y, z_fn(x, y) + thickness)) for x, y in pts_xy]
        n = len(pts_xy)
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
            f.material_index = mat_idx
        fb = bm.faces.new(list(reversed(vb)))
        fb.material_index = mat_idx
        ft = bm.faces.new(vt)
        ft.material_index = mat_idx

    for sign in (1.0, -1.0):
        for deg_c in (24.0, 46.0):
            a = math.radians(sign * deg_c)
            tx, ty = -sign * math.sin(a), sign * math.cos(a)
            rx, ry = math.cos(a), math.sin(a)
            cx, cy = R_PRESS_MID * rx, R_PRESS_MID * ry
            z_fn = lambda x, y: press_ramp_z_for_deg(abs(math.degrees(math.atan2(y, x))))
            for side_r in (-1.0, 1.0):
                pts = [
                    (cx + tx * 0.36, cy + ty * 0.36),
                    (cx - tx * 0.18 + side_r * rx * 0.64, cy - ty * 0.18 + side_r * ry * 0.64),
                    (cx - tx * 0.42 + side_r * rx * 0.64, cy - ty * 0.42 + side_r * ry * 0.64),
                    (cx + tx * 0.12, cy + ty * 0.12),
                ]
                area = sum((pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1]) for i in range(4))
                if area < 0:
                    pts = pts[::-1]
                add_sloped_patch(pts, z_fn, 0.004, mat_idx=0)

        # Exterior EVA ramp directional chevrons (R = 17.12 m, theta = +-34, +-54 deg)
        for deg_c in (34.0, 54.0):
            a = math.radians(sign * deg_c)
            tx, ty = -sign * math.sin(a), sign * math.cos(a)
            rx, ry = math.cos(a), math.sin(a)
            cx, cy = R_EVA_MID * rx, R_EVA_MID * ry
            z_fn = lambda x, y: eva_ramp_z_for_deg(abs(math.degrees(math.atan2(y, x))))
            for side_r in (-1.0, 1.0):
                pts = [
                    (cx + tx * 0.36, cy + ty * 0.36),
                    (cx - tx * 0.18 + side_r * rx * 0.62, cy - ty * 0.18 + side_r * ry * 0.62),
                    (cx - tx * 0.42 + side_r * rx * 0.62, cy - ty * 0.42 + side_r * ry * 0.62),
                    (cx + tx * 0.12, cy + ty * 0.12),
                ]
                area = sum((pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1]) for i in range(4))
                if area < 0:
                    pts = pts[::-1]
                add_sloped_patch(pts, z_fn, 0.005, mat_idx=3)

    return link_mesh(
        "lunar_pad_deck_markings",
        bm,
        [mats["marking_white"], mats["amber_beacon"], mats["steel_dark"], mats["marking_yellow"]],
        smooth=False, uv_scale=0.5, uv_mode="box",
    )


# ---------------------------------------------------------------------------
# Stage 6: Dome Parapet Crown Bolts, Rear Berm Straps, Trunnion Gussets & Boulders
# ---------------------------------------------------------------------------
def build_armor_ribs_and_bolts(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Bolted titanium dome parapet flange detail (strictly outside DOME_RING [13.90..15.50]!),
    7 arched rear berm straps, bearing cradle bolts, collar flange rivets & basalt boulders.
    """
    bm = bmesh.new()

    # 6A. 360-deg Forged Titanium Splice Bolts on Dome Parapet Crown Lip (strictly clear of DOME_RING [13.90..15.50]!)
    #     Placed on inner lip R = 13.70 m and outer lip R = 15.57 m (top <= Z = 4.563 m exact!)
    for k in range(48):
        deg = k * 7.5
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        if abs(DOME_R * ca) <= DRUM_CHEEK_X + 0.1 and abs(sa) > 0.70:
            continue  # keep bearing drum saddle clear!
        for rb in (13.68, 15.57):
            add_bolted_rivet(bm, (rb * ca, rb * sa, DOME_CROWN_Z - 0.042), (0.0, 0.0, 1.0), radius=0.055, height=0.040, segs=6, mat_idx=1)

    # 6B. Bearing Drum Trunnion Cradle Anchor Bolts & Hydraulic Manifold Pipes on +-Y Flanks
    for sy in (1.0, -1.0):
        for bx in (-3.25, -1.90, 0.0, 1.90, 3.25):
            add_bolted_rivet(bm, (bx, sy * 16.12, DOME_CROWN_Z - 0.042), (0.0, 0.0, 1.0), radius=0.075, height=0.042, segs=6, mat_idx=1)
        # Heavy hydraulic coolant lines flanking the trunnion cradle
        for sx in (-1.0, 1.0):
            add_cylinder(bm, (sx * 3.45, sy * 16.20, 0.30), (sx * 3.45, sy * 16.20, 4.30), 0.085, 0.085, segs=8, mat_idx=1)

    # 6C. 7 Heavy Arched Bolted Steel Berm Straps across Rear Sintered-Regolith Mound (theta = 112..248 deg)
    strap_degs = [112.0, 134.0, 157.0, 180.0, 203.0, 226.0, 248.0]
    for deg in strap_degs:
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        tx, ty = -sa, ca
        zc = rear_berm_crest_z(deg)
        path_rz = [
            (15.62, 3.48, 3.74),
            (16.65, zc - 0.05, zc + 0.19),
            (17.70, min(zc - 0.10, 3.24 + 0.65 * (zc - 3.24)) - 0.04, min(zc - 0.02, 3.24 + 0.65 * (zc - 3.24)) + 0.18),
            (18.25, 3.20, 3.44),
            (18.82, 3.06, 3.32),
            (18.90, 2.46, 3.10),
        ]
        hw = 0.52
        b_rings = []
        for r, zb, zt in path_rz:
            cx, cy = r * ca, r * sa
            b_rings.append([
                (cx - tx * hw,          cy - ty * hw,          zb),
                (cx - tx * hw,          cy - ty * hw,          zt - 0.05),
                (cx - tx * (hw - 0.12), cy - ty * (hw - 0.12), zt),
                (cx + tx * (hw - 0.12), cy + ty * (hw - 0.12), zt),
                (cx + tx * hw,          cy + ty * hw,          zt - 0.05),
                (cx + tx * hw,          cy + ty * hw,          zb),
            ])
        add_loft(bm, b_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)
        for idx_s in (1, 2, 3, 4):
            r, _, zt = path_rz[idx_s]
            for side_b in (-0.30, 0.30):
                add_bolted_rivet(bm, (r * ca + tx * side_b, r * sa + ty * side_b, zt - 0.005), (0.0, 0.0, 1.0), radius=0.068, height=0.042, segs=6, mat_idx=1)

    # 6D. Forged Titanium Rim Bolts on Exterior EVA Ramp Parapets & +X Docking Collar Flange
    for sign in (1.0, -1.0):
        for deg in np.linspace(22.0, 72.0, 8):
            ang = math.radians(sign * float(deg))
            ca, sa = math.cos(ang), math.sin(ang)
            zt = eva_ramp_z_for_deg(float(deg)) + 0.96
            add_bolted_rivet(bm, (18.58 * ca, 18.58 * sa, zt), (0.0, 0.0, 1.0), radius=0.058, height=0.036, segs=6, mat_idx=1)
        # Exterior EVA ramp inner safety railing (R = 16.06 m, keeping astronauts clear of dome cylinder!)
        eva_hr = [
            Vector((16.06 * math.cos(math.radians(sign * d)), 16.06 * math.sin(math.radians(sign * d)), eva_ramp_z_for_deg(d) + 0.92))
            for d in np.linspace(THETA_EVA_START, THETA_EVA_END - 1.0, 14)
        ]
        add_tube_polyline(bm, eva_hr, 0.032, segs=6, mat_idx=1, cap=True)

    # Collar flange forged perimeter bolts around x = +19.99 m (strictly <= X = 20.000 & Z <= 4.563!)
    for k in range(16):
        ang = math.radians(-65.0 + k * (310.0 / 15.0))
        by = 2.18 * math.cos(ang)
        bz = COLLAR_Z_CENTER + 2.18 * math.sin(ang)
        if 0.85 <= bz <= 4.46:
            add_bolted_rivet(bm, (19.96, by, bz), (1.0, 0.0, 0.0), radius=0.055, height=0.035, segs=6, mat_idx=1)

    # 6E. Sculpted Angular Lunar Basalt Regolith Boulders embedded along rear regolith blast berm
    rng = np.random.default_rng(20261219)
    for k in range(24):
        bay = k % 6
        deg = float(rng.uniform(strap_degs[bay] + 4.5, strap_degs[bay + 1] - 4.5))
        if min(abs(deg - 132.0), abs(deg - 180.0), abs(deg - 228.0)) < 6.0:
            continue
        r_rock = float(rng.uniform(16.10, 17.75))
        a = math.radians(deg)
        zc = rear_berm_crest_z(deg)
        z_surf = zc - 0.24 * ((r_rock - 16.65) ** 2)
        rad = float(rng.uniform(0.18, 0.36))
        res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rad)
        rot_m = Matrix.Rotation(float(rng.uniform(0, math.tau)), 3, "Z") @ Matrix.Rotation(float(rng.uniform(-0.6, 0.6)), 3, "X")
        sx, sy, sz = float(rng.uniform(0.9, 1.4)), float(rng.uniform(0.8, 1.3)), float(rng.uniform(0.45, 0.72))
        pos = Vector((r_rock * math.cos(a), r_rock * math.sin(a), z_surf - rad * sz * 0.25))
        for v in res["verts"]:
            v.co = pos + rot_m @ Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))
        for f in {f for v in res["verts"] for f in v.link_faces}:
            f.material_index = 3

    return link_mesh(
        "lunar_pad_armor_ribs_and_bolts",
        bm,
        [mats["steel_armor"], mats["steel_bolts"], mats["steel_dark"], mats["regolith_berm"]],
        smooth=True, sharp_deg=35.0, uv_scale=0.5, uv_mode="box",
    )


# ---------------------------------------------------------------------------
# Stage 7: Rear Inner Blast-Deflector Louvers (theta = 78..282 deg, R >= 13.45 m)
# ---------------------------------------------------------------------------
def build_blast_louvers(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """3-tier angled aerospace steel exhaust blast-deflector louvers lining the rear inner
    dome blast wall (theta = 78..282 deg, strictly outside R <= 12.60 m and below Z = 4.35 m).
    """
    bm = bmesh.new()
    n_seg = 42
    r_degs = np.linspace(78.0, 282.0, n_seg + 1)
    tiers = [
        (13.38, DECK_Z + 0.34, 0.34, 0.055),
        (13.42, DECK_Z + 0.80, 0.34, 0.055),
        (13.46, DECK_Z + 1.26, 0.34, 0.055),
    ]
    for r_base, z_base, blade_w, thick in tiers:
        rings = []
        dx_b = blade_w * math.cos(math.radians(36.0))
        dz_b = blade_w * math.sin(math.radians(36.0))
        nx_b = -math.sin(math.radians(36.0)) * thick
        nz_b = math.cos(math.radians(36.0)) * thick
        for deg in r_degs:
            a = math.radians(float(deg))
            ca, sa = math.cos(a), math.sin(a)
            r0, z0 = r_base, z_base
            r1, z1 = r_base + dx_b, z_base + dz_b
            rings.append([
                (r0 * ca,          r0 * sa,          z0),
                (r1 * ca,          r1 * sa,          z1),
                ((r1 + nx_b) * ca, (r1 + nx_b) * sa, z1 + nz_b),
                ((r0 + nx_b) * ca, (r0 + nx_b) * sa, z0 + nz_b),
            ])
        add_loft(bm, rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)

    # Radial structural gusset fins bracing the blast louvers
    for deg in np.linspace(82.0, 278.0, 15):
        a = math.radians(float(deg))
        ca, sa = math.cos(a), math.sin(a)
        rot_z = Matrix.Rotation(a, 3, "Z")
        add_box(bm, (13.44 * ca, 13.44 * sa, DECK_Z + 0.92), (0.28, 0.09, 1.50), mat_idx=1, rot=rot_z)

    return link_mesh(
        "lunar_pad_blast_louvers",
        bm,
        [mats["steel_armor"], mats["steel_dark"]],
        smooth=True, sharp_deg=35.0, uv_scale=0.5, uv_mode="box",
    )


# ---------------------------------------------------------------------------
# Stage 8: 3 Crest Beacons, Flush Deck Pucks, Cove Rings, Collar Lights & Pad-Ops Kiosk
# ---------------------------------------------------------------------------
def build_beacons_and_lights(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """3 rear armored amber Fresnel beacons (clear of dome parapet & drums, Z <= 4.560 m),
    flush deck pucks, warm-amber perimeter deck cove & outer base halo, +X collar status ring,
    and Exterior EVA Pad-Ops Dome Control Kiosk at EXACT (+16.60, -4.20, 1.45)!
    """
    bm = bmesh.new()

    # 8A. 3 Prominent Armored Amber Fresnel Beacon Turrets on Rear Berm Crest (R = 17.25 m!)
    for deg in (180.0, 132.0, 228.0):
        a = math.radians(deg)
        r_b = 17.25
        bx, by = r_b * math.cos(a), r_b * math.sin(a)
        zb = rear_berm_crest_z(deg) - 0.16
        z_top = 4.560 if abs(deg - 180.0) < 1.0 else 4.480
        z_lens_lo = z_top - 0.60
        z_lens_hi = z_top - 0.14
        add_cylinder(bm, (bx, by, zb - 0.25), (bx, by, z_lens_lo - 0.08), 0.68, 0.56, segs=8, mat_idx=2)
        add_cylinder(bm, (bx, by, z_lens_lo - 0.08), (bx, by, z_lens_lo), 0.50, 0.46, segs=12, mat_idx=1)
        add_cylinder(bm, (bx, by, z_lens_lo - 0.18), (bx, by, z_lens_lo - 0.10), 0.56, 0.56, segs=12, mat_idx=3)
        add_cylinder(bm, (bx, by, z_lens_lo), (bx, by, z_lens_hi), 0.38, 0.32, segs=14, mat_idx=0)
        add_cylinder(bm, (bx, by, z_lens_hi), (bx, by, z_top - 0.06), 0.40, 0.32, segs=12, mat_idx=1)
        add_cylinder(bm, (bx, by, z_top - 0.06), (bx, by, z_top), 0.30, 0.18, segs=12, mat_idx=2)
        for gi in range(4):
            ga = a + math.radians(45.0 + gi * 90.0)
            gx, gy = bx + 0.40 * math.cos(ga), by + 0.40 * math.sin(ga)
            add_cylinder(bm, (gx, gy, z_lens_lo - 0.02), (gx, gy, z_lens_hi + 0.04), 0.028, 0.024, segs=6, mat_idx=1)

    # 8B. Continuous Recessed Warm-Amber Perimeter Deck Cove Ring (strictly OUTSIDE R <= 12.60 m!)
    for a0_d, a1_d, r_c, n_p in [(76.5, 283.5, 13.38, 48), (-65.5, 65.5, 12.70, 36)]:
        pts = [
            Vector((r_c * math.cos(math.radians(d)), r_c * math.sin(math.radians(d)), DECK_Z + 0.085))
            for d in np.linspace(a0_d, a1_d, n_p)
        ]
        add_tube_polyline(bm, pts, 0.056, segs=6, mat_idx=0, cap=True)

    # 8C. 11 Recessed Flush Rear-Arc Deck Perimeter Touchdown Light Pucks (R = 12.95 m, strictly OUTSIDE R <= 12.60!)
    for deg in np.linspace(80.0, 280.0, 11):
        a = math.radians(float(deg))
        px, py = 12.95 * math.cos(a), 12.95 * math.sin(a)
        add_cylinder(bm, (px, py, DECK_Z - 0.002), (px, py, DECK_Z + 0.020), 0.26, 0.22, segs=12, mat_idx=1)
        add_cylinder(bm, (px, py, DECK_Z + 0.016), (px, py, DECK_Z + 0.024), 0.18, 0.17, segs=12, mat_idx=0)

    # 8D. Continuous Glowing Warm-Amber Outer Base Perimeter Halo Strip (Z = 0.16 m, R = 18.78 m)
    halo_degs = np.linspace(21.0, 339.0, 96)
    halo_pts = [Vector((18.78 * math.cos(math.radians(float(d))), 18.78 * math.sin(math.radians(float(d))), 0.16)) for d in halo_degs]
    add_tube_polyline(bm, halo_pts, 0.060, segs=6, mat_idx=0, cap=True)

    # 8E. Exterior EVA Ramp Edge Guidance Strips + Bearing Cradle Cyan Telemetry Strips
    for sign in (1.0, -1.0):
        eva_pts = [
            Vector(((R_EVA_OUT - 0.05) * math.cos(math.radians(sign * d)), (R_EVA_OUT - 0.05) * math.sin(math.radians(sign * d)), eva_ramp_z_for_deg(d) + 0.14))
            for d in np.linspace(THETA_EVA_START + 1.0, THETA_EVA_END - 1.0, 20)
        ]
        add_tube_polyline(bm, eva_pts, 0.044, segs=6, mat_idx=0, cap=True)
        # Cyan hydraulic status strip on +-Y trunnion cradle front face
        add_box(bm, (0.0, sign * (DRUM_OUTER_Y + 0.03), 3.72), (3.60, 0.06, 0.14), mat_idx=3)
        add_box(bm, (0.0, sign * (DRUM_OUTER_Y + 0.03), 3.38), (4.20, 0.06, 0.08), mat_idx=0)

    # 8F. +X Pressurized Docking Collar Alignment Amber & Cyan Guide Arcs (at x = +19.86 m)
    for ang_lo, ang_hi, mi in [(-55.0, 55.0, 0), (125.0, 235.0, 0), (65.0, 115.0, 3)]:
        c_pts = []
        for d in np.linspace(ang_lo, ang_hi, 10):
            a = math.radians(float(d))
            cy = 2.31 * math.cos(a)
            cz = min(4.52, max(0.85, COLLAR_Z_CENTER + 2.31 * math.sin(a)))
            c_pts.append(Vector((19.84, cy, cz)))
        add_tube_polyline(bm, c_pts, 0.038, segs=6, mat_idx=mi, cap=True)

    # 8G. HERO EXTERIOR EVA PAD-OPS DOME CONTROL KIOSK AT EXACT (+16.60, -4.20, 1.45)!
    #     Synced with @dome-engine-aaa (#238/#242) for `E`-key dome open/close toggle!
    #     Grounded solidly on the Z = 0.20 m EVA plaza, facing outward toward (+X, -Y), 1.90 m clear of +X tube!
    cx, cy, cz = PAD_OPS_CONSOLE_LOCAL
    kiosk_yaw = math.radians(-18.0)
    rot_k = Matrix.Rotation(kiosk_yaw, 3, "Z")
    # Heavy grounded bolted armored pedestal base (Z = 0.20..1.05) + angled console housing (Z = 1.05..2.18)
    add_box(bm, (cx, cy, 0.625), (0.64, 1.48, 0.85), mat_idx=1, rot=rot_k)
    add_box(bm, (cx, cy, 1.56), (0.48, 1.62, 1.24), mat_idx=2, rot=rot_k)
    # Protective overhead angled steel glare-shield visor hood
    add_box(bm, (cx + 0.14, cy - 0.05, 2.22), (0.62, 1.72, 0.10), mat_idx=2, rot=rot_k @ Matrix.Rotation(math.radians(14.0), 3, "Y"))
    # Glowing cyan Dome Status & Pressure Telemetry Screen (centered at EXACT cz = 1.45 m!)
    fwd = Vector((math.cos(kiosk_yaw), math.sin(kiosk_yaw), 0.0))
    add_box(bm, Vector((cx, cy, cz)) + fwd * 0.255, (0.04, 1.24, 0.64), mat_idx=3, rot=rot_k)
    # Twin warm-amber dome interlock accent bars above & below screen
    add_box(bm, Vector((cx, cy, cz + 0.44)) + fwd * 0.255, (0.05, 1.38, 0.07), mat_idx=0, rot=rot_k)
    add_box(bm, Vector((cx, cy, cz - 0.42)) + fwd * 0.255, (0.05, 1.38, 0.07), mat_idx=0, rot=rot_k)
    # Compact rooftop amber dome-ops strobe beacon on kiosk crown
    add_cylinder(bm, (cx, cy, 2.26), (cx, cy, 2.48), 0.12, 0.10, segs=10, mat_idx=1)
    add_cylinder(bm, (cx, cy, 2.48), (cx, cy, 2.66), 0.10, 0.08, segs=10, mat_idx=0)

    # 2 Compact Armored EVA Plaza Guidance Bollards flanking the EVA ramp mouths
    for bx, by in [(18.45, -5.80), (18.30, +5.80)]:
        add_cylinder(bm, (bx, by, EVA_PLAZA_Z - 0.02), (bx, by, EVA_PLAZA_Z + 0.62), 0.15, 0.13, segs=8, mat_idx=1)
        add_cylinder(bm, (bx, by, EVA_PLAZA_Z + 0.36), (bx, by, EVA_PLAZA_Z + 0.50), 0.145, 0.145, segs=8, mat_idx=3)
        add_cylinder(bm, (bx, by, EVA_PLAZA_Z + 0.62), (bx, by, EVA_PLAZA_Z + 0.70), 0.13, 0.08, segs=8, mat_idx=0)

    return link_mesh(
        "lunar_pad_beacons_and_lights",
        bm,
        [mats["amber_beacon"], mats["steel_dark"], mats["steel_armor"], mats["cyan_telemetry"]],
        smooth=True, sharp_deg=35.0, uv_scale=0.6, uv_mode="box",
    )


# ---------------------------------------------------------------------------
# Stage 9: 2 Interactive `CITYDOR1` Pressure Bulkhead Doors (`doors.json`)
# ---------------------------------------------------------------------------
def build_and_export_doors(out_dir: Path, mats: dict[str, bpy.types.Material]) -> tuple[Path, str, list[dict]]:
    """Export both interactive `CITYDOR1` sliding pressure bulkhead doors:
      1. `pad_sas_pier_door` (x = +18.30 m): heavy armored pressure bulkhead with spoked wheel & check slit!
      2. `pad_sas_dome_door` (x = +15.70 m): armored glazed sliding pressure bulkhead facing dome gallery!
    """
    door_records: list[dict] = []

    def link_door_part(name, bm, mat, smooth=True, sharp_deg=35.0, uv_scale=0.5):
        return link_mesh(name, bm, [mat], smooth=smooth, sharp_deg=sharp_deg, uv_scale=uv_scale, weld_dist=1e-5)

    def export_pressure_door(
        door_id: str,
        x_plane: float,
        has_wheel: bool,
        wide_glass: bool,
        sky_vis: float,
        warm_lamp: float,
    ):
        bm_armor = bmesh.new()
        bm_bolts = bmesh.new()
        bm_hy = bmesh.new()
        bm_dark = bmesh.new()
        bm_gl = bmesh.new()

        p0 = Vector((x_plane, -0.5 * SAS_DOOR_W, COLLAR_FLOOR_Z))
        p1 = Vector((x_plane, +0.5 * SAS_DOOR_W, COLLAR_FLOOR_Z))
        z_bot = COLLAR_FLOOR_Z
        z_top = COLLAR_FLOOR_Z + SAS_DOOR_H
        w = SAS_DOOR_W
        h = SAS_DOOR_H
        u = Vector((0.0, 1.0, 0.0))      # +Y along leaf width
        n = Vector((1.0, 0.0, 0.0))      # +X outward normal
        mid_xy = Vector((x_plane, 0.0, 0.0))
        rot = Matrix(((u.x, n.x, 0, 0), (u.y, n.y, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
        thick = 0.14 if has_wheel else 0.10

        if wide_glass:
            stile_w = 0.34
            bot_h = 0.92
            top_h = 0.28
            add_box(bm_armor, Vector((p0.x, p0.y, z_bot + 0.5 * h)) + u * (stile_w * 0.5), (stile_w, thick, h - 0.02), rot=rot)
            add_box(bm_armor, Vector((p1.x, p1.y, z_bot + 0.5 * h)) - u * (stile_w * 0.5), (stile_w, thick, h - 0.02), rot=rot)
            add_box(bm_armor, Vector((mid_xy.x, mid_xy.y, z_bot + bot_h * 0.5 + 0.01)), (w - 2 * stile_w + 0.02, thick, bot_h), rot=rot)
            add_box(bm_armor, Vector((mid_xy.x, mid_xy.y, z_top - top_h * 0.5 - 0.01)), (w - 2 * stile_w + 0.02, thick, top_h), rot=rot)
            for s_n in (-1.0, 1.0):
                add_box(bm_hy, Vector((mid_xy.x, mid_xy.y, z_bot + 0.22)) + n * (s_n * (thick * 0.5 + 0.008)), (w - 0.26, 0.016, 0.11), rot=rot)
            g0 = Vector((p0.x, p0.y, z_bot + bot_h)) + u * (stile_w - 0.01)
            g1 = Vector((p1.x, p1.y, z_bot + bot_h)) - u * (stile_w - 0.01)
            gh = h - bot_h - top_h
            bm_gl.faces.new((
                bm_gl.verts.new(g0),
                bm_gl.verts.new(g1),
                bm_gl.verts.new(g1 + Z_AXIS * gh),
                bm_gl.verts.new(g0 + Z_AXIS * gh),
            ))
        else:
            # Heavy armored pressure bulkhead door sealing the covered street when dome depressurizes!
            # Solid perimeter with recessed horizontal check-vision slit at eye level (`Z = 2.02..2.46 m`)
            stile_w = 0.54
            bot_h = 1.24
            top_h = 0.58
            add_box(bm_armor, Vector((p0.x, p0.y, z_bot + 0.5 * h)) + u * (stile_w * 0.5), (stile_w, thick, h - 0.02), rot=rot)
            add_box(bm_armor, Vector((p1.x, p1.y, z_bot + 0.5 * h)) - u * (stile_w * 0.5), (stile_w, thick, h - 0.02), rot=rot)
            add_box(bm_armor, Vector((mid_xy.x, mid_xy.y, z_bot + bot_h * 0.5 + 0.01)), (w - 2 * stile_w + 0.02, thick, bot_h), rot=rot)
            add_box(bm_armor, Vector((mid_xy.x, mid_xy.y, z_top - top_h * 0.5 - 0.01)), (w - 2 * stile_w + 0.02, thick, top_h), rot=rot)
            for s_n in (-1.0, 1.0):
                add_box(bm_dark, Vector((mid_xy.x, mid_xy.y, z_bot + 0.14)) + n * (s_n * (thick * 0.5 + 0.012)), (w - 0.14, 0.024, 0.10), rot=rot)
                add_box(bm_hy, Vector((mid_xy.x, mid_xy.y, z_bot + 0.28)) + n * (s_n * (thick * 0.5 + 0.012)), (w - 0.22, 0.020, 0.10), rot=rot)
                add_box(bm_dark, Vector((mid_xy.x, mid_xy.y, z_top - 0.14)) + n * (s_n * (thick * 0.5 + 0.012)), (w - 0.14, 0.024, 0.10), rot=rot)
            g0 = Vector((p0.x, p0.y, z_bot + bot_h)) + u * (stile_w - 0.01)
            g1 = Vector((p1.x, p1.y, z_bot + bot_h)) - u * (stile_w - 0.01)
            gh = h - bot_h - top_h
            bm_gl.faces.new((
                bm_gl.verts.new(g0),
                bm_gl.verts.new(g1),
                bm_gl.verts.new(g1 + Z_AXIS * gh),
                bm_gl.verts.new(g0 + Z_AXIS * gh),
            ))

        if has_wheel:
            wc = Vector((mid_xy.x, mid_xy.y, z_bot + 0.86))
            for s_n in (-1.0, 1.0):
                p_hub = wc + n * (s_n * (thick * 0.5 + 0.055))
                add_cylinder(bm_bolts, wc + n * (s_n * thick * 0.45), p_hub + n * (s_n * 0.035), 0.11, 0.09, segs=12)
                add_ring_tube(bm_bolts, p_hub, n, 0.24, 0.31, 0.045, segs=16)
                for sp in range(4):
                    ang = sp * math.pi * 0.5 + math.pi * 0.25
                    d_sp = u * math.cos(ang) + Z_AXIS * math.sin(ang)
                    add_cylinder(bm_bolts, p_hub, p_hub + d_sp * 0.27, 0.022, 0.022, segs=8)

        # Brushed stainless vertical ergonomic pull handles on BOTH faces at 1.05 m adult height
        hp = Vector((p0.x, p0.y, z_bot + SAS_HANDLE_H)) + u * 0.20
        for s_n in (-1.0, 1.0):
            off = n * (s_n * (thick * 0.5 + 0.052))
            add_box(bm_bolts, hp + off, (0.026, 0.026, 0.52), rot=rot)
            for dz in (-0.20, 0.20):
                add_box(bm_bolts, hp + n * (s_n * (thick * 0.5 + 0.024)) + Z_AXIS * dz, (0.022, 0.054, 0.022), rot=rot)

        parts = [
            ("armor", bm_armor, mats["steel_armor"], True, 35.0, 0.5),
            ("bolts", bm_bolts, mats["steel_bolts"], True, 35.0, 0.8),
            ("haz_y", bm_hy, mats["marking_yellow"], False, 35.0, 0.5),
            ("dark",  bm_dark, mats["steel_dark"], False, 35.0, 0.5),
            ("glass", bm_gl, mats["glass"], False, 35.0, 1.0),
        ]
        pivot = Vector((x_plane, -0.5 * SAS_DOOR_W, COLLAR_FLOOR_Z))
        closed_yaw_rad = math.radians(90.0)
        glb_path, glb_sha = interactive_doors.export_door_glb(
            out_dir, door_id, parts, pivot, closed_yaw_rad, link_door_part,
        )
        door_records.append({
            "id": door_id,
            "kind": "sliding",
            "glb": str(glb_path),
            "glb_sha256": glb_sha,
            "pivot": [round(float(v), 4) for v in pivot],
            "closed_yaw_deg": 90.0,
            "swing_deg": 0.0,
            "slide": [0.0, round(float(SAS_DOOR_SLIDE_Y), 4), 0.0],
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

    export_pressure_door("pad_sas_pier_door", SAS_PIER_DOOR_X, has_wheel=True, wide_glass=False, sky_vis=0.25, warm_lamp=0.90)
    export_pressure_door("pad_sas_dome_door", SAS_DOME_DOOR_X, has_wheel=False, wide_glass=True, sky_vis=0.35, warm_lamp=0.92)

    doors_path, doors_sha = interactive_doors.write_doors_manifest(out_dir, door_records)
    print(f"DOORS {doors_path}: {len(door_records)} CITYDOR1 doors exported", flush=True)
    return doors_path, doors_sha, door_records


# ---------------------------------------------------------------------------
# Stage 10: Analytical Walkable Collision (`collision.json`) & `walk_spec.json`
# ---------------------------------------------------------------------------
def export_collision_and_walk_spec(out_dir: Path) -> tuple[Path, Path]:
    walk_tris: list[list[list[float]]] = []
    wall_tris: list[list[list[float]]] = []

    def push_walk_quad(p0, p1, p2, p3):
        for tri in ((p0, p1, p2), (p0, p2, p3)):
            v0, v1, v2 = Vector(tri[0]), Vector(tri[1]), Vector(tri[2])
            n = (v1 - v0).cross(v2 - v0)
            if n.length < 1e-6:
                continue
            if n.z < 0.0:
                tri = tri[::-1]
            walk_tris.append([[round(float(c), 4) for c in p] for p in tri])

    def push_wall_quad(p0, p1, p2, p3):
        for tri in ((p0, p1, p2), (p0, p2, p3)):
            v0, v1, v2 = Vector(tri[0]), Vector(tri[1]), Vector(tri[2])
            if (v1 - v0).cross(v2 - v0).length < 1e-6:
                continue
            wall_tris.append([[round(float(c), 4) for c in p] for p in tri])

    # 1. WALKABLE: Complete flat circular pressurized shuttle deck (R = 12.72 m, Z = DECK_Z exact, 64-gon)
    n_c = 64
    for i in range(n_c):
        a0 = math.tau * i / n_c
        a1 = math.tau * (i + 1) / n_c
        p0 = (0.0, 0.0, DECK_Z)
        p1 = (12.72 * math.cos(a0), 12.72 * math.sin(a0), DECK_Z)
        p2 = (12.72 * math.cos(a1), 12.72 * math.sin(a1), DECK_Z)
        walk_tris.append([[round(c, 4) for c in p] for p in (p0, p1, p2)])

    # 2. WALKABLE: Rear perimeter deck annulus (theta = 67..293 deg, R = 12.60..13.50 m, Z = DECK_Z)
    rear_w = np.linspace(THETA_PRESS_TOP, 360.0 - THETA_PRESS_TOP, 36)
    for d0, d1 in zip(rear_w, rear_w[1:]):
        a0, a1 = math.radians(float(d0)), math.radians(float(d1))
        push_walk_quad(
            (12.60 * math.cos(a0), 12.60 * math.sin(a0), DECK_Z),
            (13.50 * math.cos(a0), 13.50 * math.sin(a0), DECK_Z),
            (13.50 * math.cos(a1), 13.50 * math.sin(a1), DECK_Z),
            (12.60 * math.cos(a1), 12.60 * math.sin(a1), DECK_Z),
        )

    # 3. WALKABLE: Pressurized +X Collar Floor + 2-Door SAS Vestibule Floor (Z = 0.760 m exact!)
    #    Extends to x = +20.06 m to meet docked lunar_tube with 0.00 m gap!
    push_walk_quad((18.25, -1.14, COLLAR_FLOOR_Z), (20.06, -1.14, COLLAR_FLOOR_Z), (20.06, +1.14, COLLAR_FLOOR_Z), (18.25, +1.14, COLLAR_FLOOR_Z))
    push_walk_quad((15.02, -1.50, COLLAR_FLOOR_Z), (18.35, -1.50, COLLAR_FLOOR_Z), (18.35, +1.50, COLLAR_FLOOR_Z), (15.02, +1.50, COLLAR_FLOOR_Z))

    # 4. WALKABLE: Pressurized Arrival Foyer + Twin Curved Interior Boarding Ramps (theta = -76..+76 deg, R = 12.72..15.08 m)
    p_degs = list(np.linspace(-THETA_PRESS_END, -THETA_PRESS_TOP, 6, endpoint=False))
    p_degs += list(np.linspace(-THETA_PRESS_TOP, -THETA_PRESS_START, 24, endpoint=False))
    p_degs += list(np.linspace(-THETA_PRESS_START, THETA_PRESS_START, 6, endpoint=False))
    p_degs += list(np.linspace(THETA_PRESS_START, THETA_PRESS_TOP, 24, endpoint=False))
    p_degs += list(np.linspace(THETA_PRESS_TOP, THETA_PRESS_END, 7))
    for d0, d1 in zip(p_degs, p_degs[1:]):
        a0, a1 = math.radians(float(d0)), math.radians(float(d1))
        z0, z1 = press_ramp_z_for_deg(abs(float(d0))), press_ramp_z_for_deg(abs(float(d1)))
        r_in = 12.50 if abs(float(d0)) >= THETA_PRESS_TOP - 0.1 and abs(float(d1)) >= THETA_PRESS_TOP - 0.1 else R_PRESS_IN
        push_walk_quad(
            (r_in * math.cos(a0),        r_in * math.sin(a0),        z0),
            (R_PRESS_OUT * math.cos(a0), R_PRESS_OUT * math.sin(a0), z0),
            (R_PRESS_OUT * math.cos(a1), R_PRESS_OUT * math.sin(a1), z1),
            (r_in * math.cos(a1),        r_in * math.sin(a1),        z1),
        )

    # 5. WALKABLE: Twin Exterior EVA Plazas, Aprons & Maintenance Ramps (Z = 0.000 -> 0.200 -> 1.850 m)
    for sy, y_in, y_out, x_in, x_out in [
        (-1.0, -3.00, -6.10, 15.80, 18.85),
        (+1.0,  3.75,  6.10, 15.80, 18.70),
    ]:
        x_lip = min(19.95, x_out + 1.65)
        push_walk_quad((x_in, y_in, EVA_PLAZA_Z), (x_out, y_in, EVA_PLAZA_Z), (x_out, y_out, EVA_PLAZA_Z), (x_in, y_out, EVA_PLAZA_Z))
        push_walk_quad((x_out, y_in, EVA_PLAZA_Z), (x_lip, y_in, -0.01), (x_lip, y_out, -0.01), (x_out, y_out, EVA_PLAZA_Z))

    for sign in (1.0, -1.0):
        e_degs = list(np.linspace(THETA_EVA_START - 2.0, THETA_EVA_TOP, 22, endpoint=False))
        e_degs += list(np.linspace(THETA_EVA_TOP, THETA_EVA_END, 5))
        for d0, d1 in zip(e_degs, e_degs[1:]):
            a0, a1 = math.radians(sign * float(d0)), math.radians(sign * float(d1))
            z0, z1 = eva_ramp_z_for_deg(abs(float(d0))), eva_ramp_z_for_deg(abs(float(d1)))
            push_walk_quad(
                (R_EVA_IN * math.cos(a0),  R_EVA_IN * math.sin(a0),  z0),
                (R_EVA_OUT * math.cos(a0), R_EVA_OUT * math.sin(a0), z0),
                (R_EVA_OUT * math.cos(a1), R_EVA_OUT * math.sin(a1), z1),
                (R_EVA_IN * math.cos(a1),  R_EVA_IN * math.sin(a1),  z1),
            )

    # 6. WALLS: Airtight Circular Dome Pressure Cylinder Wall (R = 15.10 & 15.65, OPEN ONLY at pad_sas_dome_door!)
    for d_start, d_end, n_s in [(4.4, 76.0, 24), (-76.0, -4.4, 24), (76.0, 284.0, 36)]:
        degs = np.linspace(d_start, d_end, n_s + 1)
        for d0, d1 in zip(degs, degs[1:]):
            a0, a1 = math.radians(float(d0)), math.radians(float(d1))
            for rw in (PRESSURE_WALL_IN, PRESSURE_WALL_OUT):
                push_wall_quad(
                    (rw * math.cos(a0), rw * math.sin(a0), 0.00),
                    (rw * math.cos(a1), rw * math.sin(a1), 0.00),
                    (rw * math.cos(a1), rw * math.sin(a1), DOME_CROWN_Z),
                    (rw * math.cos(a0), rw * math.sin(a0), DOME_CROWN_Z),
                )
    # Rear inner blast wall at R = 13.50 m (theta = 76..284 deg) & radial end caps at theta = +-76 deg
    rear_b = np.linspace(THETA_PRESS_END, 360.0 - THETA_PRESS_END, 36)
    for d0, d1 in zip(rear_b, rear_b[1:]):
        a0, a1 = math.radians(float(d0)), math.radians(float(d1))
        push_wall_quad(
            (13.50 * math.cos(a0), 13.50 * math.sin(a0), DECK_Z - 0.10),
            (13.50 * math.cos(a1), 13.50 * math.sin(a1), DECK_Z - 0.10),
            (13.50 * math.cos(a1), 13.50 * math.sin(a1), DOME_CROWN_Z),
            (13.50 * math.cos(a0), 13.50 * math.sin(a0), DOME_CROWN_Z),
        )
    for sign in (1.0, -1.0):
        a = math.radians(sign * THETA_PRESS_END)
        push_wall_quad(
            (13.50 * math.cos(a), 13.50 * math.sin(a), 0.00),
            (PRESSURE_WALL_IN * math.cos(a), PRESSURE_WALL_IN * math.sin(a), 0.00),
            (PRESSURE_WALL_IN * math.cos(a), PRESSURE_WALL_IN * math.sin(a), DOME_CROWN_Z),
            (13.50 * math.cos(a), 13.50 * math.sin(a), DOME_CROWN_Z),
        )

    # 7. WALLS: Pressurized Deck Overlook Balustrade Barrier (R = 12.71 m, theta in [-67, +67] deg!)
    bal_w = np.linspace(-THETA_PRESS_TOP, THETA_PRESS_TOP, 28)
    for d0, d1 in zip(bal_w, bal_w[1:]):
        a0, a1 = math.radians(float(d0)), math.radians(float(d1))
        push_wall_quad(
            (12.71 * math.cos(a0), 12.71 * math.sin(a0), 0.70),
            (12.71 * math.cos(a1), 12.71 * math.sin(a1), 0.70),
            (12.71 * math.cos(a1), 12.71 * math.sin(a1), DECK_Z + 1.05),
            (12.71 * math.cos(a0), 12.71 * math.sin(a0), DECK_Z + 1.05),
        )

    # 8. WALLS: Enclosed 2-Door SAS Chamber & +X Collar Side Walls (leaving Y in [-1.12,+1.12] 100% OPEN for CITYDOR1!)
    for sy in (-1.0, 1.0):
        # Inner SAS walls (Y = +-1.50, x = 15.70..18.30) & outer SAS flank walls (Y = +-2.15, x = 15.50..18.96)
        push_wall_quad((15.70, sy * 1.50, 0.00), (18.30, sy * 1.50, 0.00), (18.30, sy * 1.50, 3.60), (15.70, sy * 1.50, 3.60))
        push_wall_quad((15.50, sy * 2.15, 0.00), (18.96, sy * 2.15, 0.00), (18.96, sy * 2.15, 4.20), (15.50, sy * 2.15, 4.20))
        # Collar walk throat side walls (Y = +-1.14, x = 18.30..20.00)
        push_wall_quad((18.30, sy * 1.14, 0.70), (20.00, sy * 1.14, 0.70), (20.00, sy * 1.14, 3.60), (18.30, sy * 1.14, 3.60))
        # Doorway cheek jamb walls at x = 18.30 and x = 15.70 (|Y| = 1.12..2.15 -> NEVER blocks |Y| < 1.12!)
        for dx_d in (SAS_PIER_DOOR_X, SAS_DOME_DOOR_X):
            push_wall_quad((dx_d, sy * 1.12, 0.00), (dx_d, sy * 2.15, 0.00), (dx_d, sy * 2.15, 3.60), (dx_d, sy * 1.12, 3.60))

    # 9. WALLS: Outer Retaining Drum (R = 18.88 m, rear + EVA ramp outer parapets R = 18.25 m)
    outer_w = np.linspace(THETA_EVA_END, 360.0 - THETA_EVA_END, 40)
    for d0, d1 in zip(outer_w, outer_w[1:]):
        a0, a1 = math.radians(float(d0)), math.radians(float(d1))
        push_wall_quad(
            (18.88 * math.cos(a0), 18.88 * math.sin(a0), 0.00),
            (18.88 * math.cos(a1), 18.88 * math.sin(a1), 0.00),
            (18.88 * math.cos(a1), 18.88 * math.sin(a1), 3.60),
            (18.88 * math.cos(a0), 18.88 * math.sin(a0), 3.60),
        )
    for sign in (1.0, -1.0):
        e_w = np.linspace(THETA_EVA_START, THETA_EVA_END, 18)
        for d0, d1 in zip(e_w, e_w[1:]):
            a0, a1 = math.radians(sign * float(d0)), math.radians(sign * float(d1))
            z0 = eva_ramp_z_for_deg(float(d0)) + 1.05
            z1 = eva_ramp_z_for_deg(float(d1)) + 1.05
            for rw in (R_EVA_OUT, 18.88):
                push_wall_quad(
                    (rw * math.cos(a0), rw * math.sin(a0), 0.00),
                    (rw * math.cos(a1), rw * math.sin(a1), 0.00),
                    (rw * math.cos(a1), rw * math.sin(a1), z1),
                    (rw * math.cos(a0), rw * math.sin(a0), z0),
                )
        # End railing wall at top of EVA overlook balcony (theta = +-74 deg)
        a_end = math.radians(sign * THETA_EVA_END)
        push_wall_quad(
            (R_EVA_IN * math.cos(a_end), R_EVA_IN * math.sin(a_end), 0.00),
            (18.88 * math.cos(a_end),    18.88 * math.sin(a_end),    0.00),
            (18.88 * math.cos(a_end),    18.88 * math.sin(a_end),    3.20),
            (R_EVA_IN * math.cos(a_end), R_EVA_IN * math.sin(a_end), 3.20),
        )

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": walk_tris, "wall_triangles": wall_tris}), encoding="utf8")
    print(f"COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris", flush=True)

    # Densified `walk_spec.json` (OMITTING `"instances"`!)
    def densify(pts: list[list[float]], max_seg: float = 2.0) -> list[list[float]]:
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            d = (vb - va).length
            n = max(1, int(math.ceil(d / max_seg)))
            for k in range(1, n + 1):
                p = va.lerp(vb, k / n)
                out.append([round(float(p.x), 3), round(float(p.y), 3), round(float(p.z), 3)])
        return out

    # Route 1: Pressurized covered-street collar (+X) -> pad_sas_pier_door -> SAS -> pad_sas_dome_door
    #          -> +Y interior boarding ramp -> pressurized shuttle deck (R = 10.6 m around civil_shuttle!)
    #          -> -Y interior boarding ramp -> SAS -> +X collar!
    pts_press = [
        [19.80, 0.00, COLLAR_FLOOR_Z],
        [18.96, 0.00, COLLAR_FLOOR_Z],
        [18.30, 0.00, COLLAR_FLOOR_Z],  # through pad_sas_pier_door
        [17.00, 0.00, COLLAR_FLOOR_Z],  # inside 2-door SAS vestibule
        [15.70, 0.00, COLLAR_FLOOR_Z],  # through pad_sas_dome_door
        [13.90, 0.00, COLLAR_FLOOR_Z],  # arrival foyer inside dome drum
    ]
    for deg in np.linspace(8.0, 71.0, 12):
        a = math.radians(float(deg))
        pts_press.append([round(R_PRESS_MID * math.cos(a), 3), round(R_PRESS_MID * math.sin(a), 3), round(press_ramp_z_for_deg(float(deg)), 3)])
    # Emerge cleanly onto pressurized shuttle deck inside R < 13.4 m and walk around shuttle perimeter (R = 10.6 m)
    pts_press.append([round(12.20 * math.cos(math.radians(71.0)), 3), round(12.20 * math.sin(math.radians(71.0)), 3), DECK_Z])
    for deg in [64.0, 42.0, 20.0, 0.0, -20.0, -42.0, -64.0]:
        a = math.radians(deg)
        pts_press.append([round(10.60 * math.cos(a), 3), round(10.60 * math.sin(a), 3), DECK_Z])
    pts_press.append([round(12.20 * math.cos(math.radians(-71.0)), 3), round(12.20 * math.sin(math.radians(-71.0)), 3), DECK_Z])
    for deg in np.linspace(71.0, 8.0, 12):
        a = math.radians(-float(deg))
        pts_press.append([round(R_PRESS_MID * math.cos(a), 3), round(R_PRESS_MID * math.sin(a), 3), round(press_ramp_z_for_deg(float(deg)), 3)])
    pts_press += [
        [13.90, 0.00, COLLAR_FLOOR_Z],
        [15.70, 0.00, COLLAR_FLOOR_Z],
        [17.00, 0.00, COLLAR_FLOOR_Z],
        [18.30, 0.00, COLLAR_FLOOR_Z],
        [19.80, 0.00, COLLAR_FLOOR_Z],
    ]

    # Route 2: Exterior EVA Pad-Ops Dome Control Kiosk & Exterior EVA Maintenance Ramp!
    pts_eva = [
        [19.80, -4.60, 0.000],
        [18.70, -4.60, EVA_PLAZA_Z],
        [17.65, -4.55, EVA_PLAZA_Z],    # standing right in front of Pad-Ops Dome Console (+16.60, -4.20)!
    ]
    for deg in np.linspace(20.0, 70.0, 10):
        a = math.radians(-float(deg))
        pts_eva.append([round(R_EVA_MID * math.cos(a), 3), round(R_EVA_MID * math.sin(a), 3), round(eva_ramp_z_for_deg(float(deg)), 3)])

    walk_spec = {
        "id": ASSET_ID,
        "routes": [
            {"name": "pressurized_collar_sas_boarding_to_dome_deck", "prepend_access": False, "points": densify(pts_press, 2.0)},
            {"name": "exterior_eva_pad_ops_and_maintenance_ramp",   "prepend_access": False, "points": densify(pts_eva, 2.0)},
        ],
        "door_checks": [
            {"name": "pad_sas_pier_door", "from": [19.20, 0.00, COLLAR_FLOOR_Z], "to": [17.40, 0.00, COLLAR_FLOOR_Z]},
            {"name": "pad_sas_dome_door", "from": [16.60, 0.00, COLLAR_FLOOR_Z], "to": [14.80, 0.00, COLLAR_FLOOR_Z]},
        ],
        "barriers": [
            {"name": "rear_blast_berm",           "from": [-11.50,  0.00, DECK_Z],         "to": [-15.20,  0.00, DECK_Z]},
            {"name": "rear_berm_outer",           "from": [-20.50,  0.00, 0.000],          "to": [-17.50,  0.00, 0.000]},
            {"name": "deck_overlook_balustrade",  "from": [ 11.40,  0.00, DECK_Z],         "to": [ 13.80,  0.00, DECK_Z]},
            {"name": "sas_north_armor_wall",      "from": [ 17.00,  0.00, COLLAR_FLOOR_Z], "to": [ 17.00,  3.20, COLLAR_FLOOR_Z]},
            {"name": "sas_south_armor_wall",      "from": [ 17.00,  0.00, COLLAR_FLOOR_Z], "to": [ 17.00, -3.20, COLLAR_FLOOR_Z]},
            {"name": "dome_pressure_wall_north",  "from": [ 11.60,  7.60, 1.450],          "to": [ 14.50,  9.50, 1.450]},
            {"name": "dome_pressure_wall_south",  "from": [ 11.60, -7.60, 1.450],          "to": [ 14.50, -9.50, 1.450]},
        ],
    }
    spec_path = out_dir / "walk_spec.json"
    spec_path.write_text(json.dumps(walk_spec, indent=2) + "\n", encoding="utf8")
    return col_path, spec_path


# ---------------------------------------------------------------------------
# Stage 11: Zero-Overlap UV1 Packing & 128-spp Cycles OPTIX Moon 1 GI Bake
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs: list[bpy.types.Object], size: int = 1024) -> list[bpy.types.Object]:
    from furnished_contacts import receivers

    bake_objs = []
    for o in all_objs:
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get("city_material", "")) if mat0 else ""
        if cm in ("arch_glass", "arch_water"):
            continue
        bake_objs.append(o)

    for o in bake_objs:
        if not o.data.uv_layers.get("UVMap"):
            box_project_uv(o, scale=0.35, layer_name="UVMap")
        lm_uv = o.data.uv_layers.get("UVLightmap") or o.data.uv_layers.new(name="UVLightmap")
        lm_uv.active = True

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
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=margin, shape_method=shape)
            bpy.ops.object.mode_set(mode="OBJECT")
            conflicts = receivers(bake_objs, size)[3]
            print(f"UV1 pack angle={angle_deg:.0f} {shape} margin={margin} -> overlapping texels = {conflicts}", flush=True)
            if conflicts == 0:
                bpy.context.scene["lighting_pack"] = f"{shape} {margin} (angle={angle_deg:.0f})"
                return bake_objs
    raise ValueError("UV1 charts still overlap on the 1024x1024 lightmap grid")


def configure_optix(scene: bpy.types.Scene, samples: int):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        any_gpu = False
        for d in prefs.devices:
            if d.type == "OPTIX":
                d.use = True
                any_gpu = True
            else:
                d.use = False
        scene.cycles.device = "GPU" if any_gpu else "CPU"
    except Exception:
        scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 3


def bake_lightmap(all_objs: list[bpy.types.Object], out_dir: Path, size: int = 1024, samples: int = 128) -> Path:
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-landing-pad-v2-bake"):
        scene = bpy.context.scene
        configure_optix(scene, samples=samples)
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        # Lunar regolith bake ground plane at Z = 0.000
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=180.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.14, 0.14, 0.145, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.94
        ground = link_mesh("_BakeGround", bm_g, g_mat, smooth=False)

        # Hide glass during bake & prevent 2 mm flush deck markings from shadowing deck slab below!
        glass_obj = bpy.data.objects.get("lunar_pad_glass")
        if glass_obj:
            glass_obj.hide_render = True
        marks_obj = bpy.data.objects.get("lunar_pad_deck_markings")
        if marks_obj:
            marks_obj.visible_diffuse = False
            marks_obj.visible_shadow = False

        def setup_bake_image(img_name: str):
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
                for dy, dx, sw in (
                    (-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
                    (-1, -1, 0.5), (-1, 1, 0.5), (1, -1, 0.5), (1, 1, 0.5),
                ):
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

        # BAKE 1/3: Short-range 1.15 m Architectural AO (matches lunar_tube #223 -> crisp interior contact AO R_med >= 0.68!)
        print(f"BAKE 1/3: Cycles OPTIX Short-Range 1.15 m AO ({samples} spp)...", flush=True)
        saved_surface = []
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
                prev = out_n.inputs["Surface"].links[0].from_socket if out_n.inputs["Surface"].links else None
                saved_surface.append((nt, out_n, prev))
                ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
                ao_n.samples = 16
                ao_n.inputs["Distance"].default_value = 1.15
                em_n = nt.nodes.new("ShaderNodeEmission")
                nt.links.new(ao_n.outputs["AO"], em_n.inputs["Color"])
                nt.links.new(em_n.outputs["Emission"], out_n.inputs["Surface"])
                ao_nodes.append((nt, ao_n, em_n))
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="EMIT")
        ao_raw, bake_mask = read_bake(img_ao)
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.88)
        for nt, out_n, prev in saved_surface:
            if prev is not None:
                nt.links.new(prev, out_n.inputs["Surface"])
        for nt, ao_n, em_n in ao_nodes:
            nt.nodes.remove(ao_n)
            nt.nodes.remove(em_n)

        # BAKE 2/3: Sky Visibility GI (temporarily Metallic=0 so steel surfaces record incident GI!)
        print(f"BAKE 2/3: Cycles OPTIX Sky Visibility GI ({samples} spp)...", flush=True)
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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.72)

        # BAKE 3/3: Luminous Moon 1 Interior SAS, Pressurized Gallery, Deck Cove & Beacon LampGI!
        print(f"BAKE 3/3: Cycles OPTIX Pressurized SAS, Gallery & Beacon LampGI ({samples} spp)...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 0.65

        bake_lights = []
        light_defs = [
            # Bright warm-white interior SAS vestibule & collar throat lighting (guarantees B_med >= 0.85!)
            ("_BL_Collar_Throat", ( 19.05,   0.00, 2.75),  950, 0.65, (1.0, 0.86, 0.64)),
            ("_BL_SAS_High",      ( 17.00,   0.00, 3.05), 1600, 0.70, (1.0, 0.86, 0.64)),
            ("_BL_SAS_Low",       ( 17.00,   0.00, 1.85), 1050, 0.65, (1.0, 0.86, 0.64)),
            ("_BL_Foyer_C",       ( 14.00,   0.00, 3.35), 1600, 0.90, (1.0, 0.86, 0.64)),
            ("_BL_Foyer_Low",     ( 14.00,   0.00, 1.95),  950, 0.80, (1.0, 0.86, 0.64)),
            # Exterior beacons & Pad-Ops kiosk
            ("_BL_Beacon_Rear",   (-17.25,   0.00, 4.35),  260, 0.55, (1.0, 0.62, 0.18)),
            ("_BL_Beacon_L",      (-11.54,  12.82, 4.25),  240, 0.55, (1.0, 0.62, 0.18)),
            ("_BL_Beacon_R",      (-11.54, -12.82, 4.25),  240, 0.55, (1.0, 0.62, 0.18)),
            ("_BL_PadOps",        ( 17.60,  -4.50, 1.90),  260, 0.75, (0.75, 0.92, 1.0)),
        ]
        # Bright warm-white lights along BOTH interior pressurized boarding ramps!
        for sign in (1.0, -1.0):
            for deg in (16.0, 32.0, 48.0, 64.0, 72.0):
                a = math.radians(sign * deg)
                zr = press_ramp_z_for_deg(deg)
                z_l = min(3.85, zr + 1.45)
                light_defs.append((f"_BL_Press_{sign:+.0f}_{deg:.0f}", (R_PRESS_MID * math.cos(a), R_PRESS_MID * math.sin(a), z_l), 1250, 0.90, (1.0, 0.86, 0.64)))
            # Warm amber wash along twin exterior EVA ramps
            for deg in (32.0, 56.0):
                a = math.radians(sign * deg)
                light_defs.append((f"_BL_EVA_{sign:+.0f}_{deg:.0f}", (R_EVA_MID * math.cos(a), R_EVA_MID * math.sin(a), eva_ramp_z_for_deg(deg) + 0.90), 140, 0.85, (1.0, 0.66, 0.24)))
        # Deck perimeter bay flood wash
        for k in range(8):
            ang = math.radians(k * 45.0)
            light_defs.append((f"_BL_Deck_{k}", (11.80 * math.cos(ang), 11.80 * math.sin(ang), DECK_Z + 1.15), 240, 1.10, (1.0, 0.76, 0.42)))

        for lname, loc, energy, rad, col in light_defs:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = col
            ld.shadow_soft_size = rad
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

        # Restore everything cleanly
        if glass_obj:
            glass_obj.hide_render = False
        if marks_obj:
            marks_obj.visible_diffuse = True
            marks_obj.visible_shadow = True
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
        for o in all_objs:
            if "UVMap" in o.data.uv_layers:
                o.data.uv_layers.active = o.data.uv_layers["UVMap"]
                o.data.uv_layers["UVMap"].active_render = True

        rgba = np.zeros((size, size, 4), dtype=np.uint8)
        rgba[:, :, 0] = np.rint(ao_map * 255.0).astype(np.uint8)
        rgba[:, :, 1] = np.rint(sky_map * 255.0).astype(np.uint8)
        rgba[:, :, 2] = np.rint(lamp_map * 255.0).astype(np.uint8)
        rgba[:, :, 3] = 255
        lm_path = out_dir / "lightmap.png"
        write_png_rgba(lm_path, rgba)
        print(
            f"BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})",
            flush=True,
        )
        return lm_path


# ---------------------------------------------------------------------------
# Stage 12: 6-Panel Cycles OPTIX Review Contact Sheet (3x2!)
# ---------------------------------------------------------------------------
def look_at(cam_obj: bpy.types.Object, eye: Vector, target: Vector, lens: float = 36.0):
    cam_obj.location = eye
    direction = (target - eye).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 500.0


def setup_lunar_world(mode: str = "day"):
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        if o.type == "LIGHT" and o.name.startswith("_Rev"):
            bpy.data.objects.remove(o, do_unlink=True)

    world = bpy.data.worlds.new("_LunarWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    if mode == "night":
        bg.inputs["Color"].default_value = (0.012, 0.018, 0.028, 1.0)
        bg.inputs["Strength"].default_value = 0.22
    else:
        bg.inputs["Color"].default_value = (0.024, 0.030, 0.044, 1.0)
        bg.inputs["Strength"].default_value = 0.48
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Always light interior SAS & pressurized boarding gallery softly so they glow warmly through viewports & inside!
    int_scale = 0.28 if mode == "interior" else 0.85
    for lname, loc, energy, rad, col in [
        ("_RevInt_SAS",   (17.00,  0.00, 2.95), 420 * int_scale, 0.65, (1.0, 0.88, 0.68)),
        ("_RevInt_Foy",   (14.00,  0.00, 3.10), 460 * int_scale, 0.85, (1.0, 0.86, 0.64)),
        ("_RevInt_R1",    (13.90 * math.cos(math.radians(32)),  13.90 * math.sin(math.radians(32)), 2.85), 320 * int_scale, 0.80, (1.0, 0.86, 0.64)),
        ("_RevInt_R2",    (13.90 * math.cos(math.radians(-32)), 13.90 * math.sin(math.radians(-32)), 2.85), 320 * int_scale, 0.80, (1.0, 0.86, 0.64)),
        ("_RevInt_R3",    (13.90 * math.cos(math.radians(56)),  13.90 * math.sin(math.radians(56)), 3.45), 320 * int_scale, 0.80, (1.0, 0.86, 0.64)),
    ]:
        ld = bpy.data.lights.new(lname, "POINT")
        ld.energy = energy
        ld.color = col
        ld.shadow_soft_size = rad
        lo = bpy.data.objects.new(lname, ld)
        lo.location = loc
        bpy.context.collection.objects.link(lo)

    if mode != "night":
        sun_d = bpy.data.lights.new("_RevSun", "SUN")
        sun_d.energy = 7.4
        sun_d.color = (1.0, 0.985, 0.95)
        sun_d.angle = math.radians(0.65)
        sun_o = bpy.data.objects.new("_RevSun", sun_d)
        sun_o.rotation_euler = (math.radians(64.0), math.radians(10.0), math.radians(-36.0))
        bpy.context.collection.objects.link(sun_o)

        exo_d = bpy.data.lights.new("_RevExolune", "SUN")
        exo_d.energy = 0.88
        exo_d.color = (0.66, 0.80, 1.0)
        exo_d.angle = math.radians(8.0)
        exo_o = bpy.data.objects.new("_RevExolune", exo_d)
        exo_o.rotation_euler = (math.radians(46.0), math.radians(-12.0), math.radians(144.0))
        bpy.context.collection.objects.link(exo_o)
    else:
        exo_d = bpy.data.lights.new("_RevExoluneNight", "SUN")
        exo_d.energy = 0.28
        exo_d.color = (0.48, 0.68, 1.0)
        exo_d.angle = math.radians(10.0)
        exo_o = bpy.data.objects.new("_RevExoluneNight", exo_d)
        exo_o.rotation_euler = (math.radians(45.0), 0.0, math.radians(135.0))
        bpy.context.collection.objects.link(exo_o)

        for name, loc, energy, rad in [
            ("_RevN_B0", (-17.25,   0.00, 4.35), 420, 0.40),
            ("_RevN_B1", (-11.54,  12.82, 4.25), 380, 0.40),
            ("_RevN_B2", (-11.54, -12.82, 4.25), 380, 0.40),
            ("_RevN_K0", ( 17.50,  -4.50, 1.85), 240, 0.65),
        ]:
            ld = bpy.data.lights.new(name, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.58, 0.14)
            ld.shadow_soft_size = rad
            lo = bpy.data.objects.new(name, ld)
            lo.location = loc
            bpy.context.collection.objects.link(lo)


def add_lunar_ground(scans: Path):
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=240.0)
    mat = make_pbr_material(
        "_LunarRegolithGround", "ceramic", tint=(0.145, 0.148, 0.155), rough=0.95, metal=0.0,
        scan_dir=scans, scan_prefix="gravel_floor", normal_scale=0.65, tex_mix=0.82,
    )
    obj = link_mesh("_LunarRegolithGround", bm, mat, smooth=False, uv_scale=0.14)
    obj.location.z = -0.002
    return obj


def render_review_sheet(
    blend_path: Path,
    out_dir: Path,
    scans: Path,
    samples: int = 64,
    copy_brain: Path | None = None,
) -> Path:
    tile_w, tile_h = 720, 480
    header_h = 32
    tmp_dir = out_dir / "_review_tiles"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    views = [
        (
            "01_day_hero",
            "1. DAY HERO - DOME PARAPET CROWN & +X COLLAR",
            "day",
            -0.10,
            Vector((36.5, -24.5, 19.5)),
            Vector((0.0, 0.0, 2.0)),
            34.0,
            False,
        ),
        (
            "02_night_hero",
            "2. NIGHT HERO - BEACONS, COVE & SAS GLOW",
            "night",
            0.40,
            Vector((36.5, -24.5, 19.5)),
            Vector((0.0, 0.0, 2.0)),
            34.0,
            False,
        ),
        (
            "03_collar_closeup",
            "3. +X TUBE COLLAR (R2.15/2.30) & PAD-OPS KIOSK",
            "day",
            -0.06,
            Vector((27.5, -6.2, 2.75)),
            Vector((17.8, -1.6, 2.05)),
            30.0,
            False,
        ),
        (
            "04_sas_interior_ramp",
            "4. INSIDE 2-DOOR SAS VESTIBULE & BOARDING RAMP",
            "interior",
            -0.38,
            Vector((18.08, -0.55, 2.15)),
            Vector((13.40, 2.10, 1.85)),
            20.0,
            True,
        ),
        (
            "05_aerial_top",
            "5. AERIAL - R13.5..15.65 DOME SEAT & R<=12.6 DECK",
            "day",
            -0.10,
            Vector((0.01, -0.01, 67.0)),
            Vector((0.0, 0.0, 1.5)),
            35.0,
            False,
        ),
        (
            "06_rear_berm_cradle",
            "6. REAR BLAST BERM, STRAPS & BEARING CRADLE",
            "day",
            -0.10,
            Vector((-29.5, -23.0, 14.5)),
            Vector((-4.0, -4.5, 2.2)),
            34.0,
            False,
        ),
    ]

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-landing-pad-v2-review"):
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_optix(scene, samples=samples)
        scene.render.resolution_x = tile_w
        scene.render.resolution_y = tile_h
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.view_settings.view_transform = "AgX"

        add_lunar_ground(scans)

        # Temporarily import the 2 CITYDOR1 doors for preview realism (closed on exteriors, dome door open on panel 4!)
        doors_meta = json.loads((out_dir / "doors.json").read_text(encoding="utf8"))["doors"]
        door_roots: dict[str, tuple[list[bpy.types.Object], Vector]] = {}
        for d in doors_meta:
            before = set(bpy.data.objects)
            bpy.ops.import_scene.gltf(filepath=d["glb"])
            imported = [o for o in bpy.data.objects if o not in before]
            piv = Vector(d["pivot"])
            yaw_r = math.radians(float(d["closed_yaw_deg"]))
            for o in imported:
                if o.parent is None:
                    o.rotation_mode = "XYZ"
                    o.location = piv
                    o.rotation_euler = (0.0, 0.0, yaw_r)
            door_roots[d["id"]] = (imported, piv)

        cam_d = bpy.data.cameras.new("ReviewCam")
        cam_o = bpy.data.objects.new("ReviewCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        scene.camera = cam_o

        tile_paths: list[tuple[str, Path]] = []
        for stem, label, mode, exp, eye, tgt, lens, open_dome_door in views:
            setup_lunar_world(mode=mode)
            scene.view_settings.exposure = exp
            # Position doors: closed for exteriors; pad_sas_dome_door slid 85% open for Panel 4 interior view!
            for did, (objs, piv) in door_roots.items():
                slide_off = Vector((0.0, 1.95, 0.0)) if (open_dome_door and did == "pad_sas_dome_door") else Vector((0.0, 0.0, 0.0))
                for o in objs:
                    if o.parent is None:
                        o.rotation_mode = "XYZ"
                        o.location = piv + slide_off
            look_at(cam_o, eye, tgt, lens=lens)
            tp = tmp_dir / f"{stem}.png"
            scene.render.filepath = str(tp)
            print(f"[REVIEW] Rendering {stem} ({samples} spp OPTIX)...", flush=True)
            bpy.ops.render.render(write_still=True)
            tile_paths.append((label, tp))

    # Assemble 3x2 labelled contact sheet!
    sheet = np.full(((tile_h + header_h) * 2, tile_w * 3, 3), (14, 18, 22), dtype=np.uint8)
    for idx, (label, tp) in enumerate(tile_paths):
        r, c = divmod(idx, 3)
        y0 = r * (tile_h + header_h)
        x0 = c * tile_w
        im = load_png_rgb_via_bpy(tp)
        sheet[y0 + header_h : y0 + header_h + tile_h, x0 : x0 + tile_w] = im[:tile_h, :tile_w]
        sheet[y0 : y0 + header_h, x0 : x0 + tile_w] = (22, 28, 34)
        sheet[y0 : y0 + 2, x0 : x0 + tile_w] = (232, 148, 38)
        draw_text_rgb(sheet, x0 + 10, y0 + 10, label, color=(238, 242, 246), scale=2)

    review_path = out_dir / "review.png"
    write_png_rgb(review_path, sheet)
    print(f"[REVIEW] Saved 3x2 6-panel sheet: {review_path}", flush=True)
    if copy_brain is not None:
        copy_brain.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(review_path, copy_brain)
        print(f"[REVIEW] Copied to brain: {copy_brain}", flush=True)
    return review_path


# ---------------------------------------------------------------------------
# Main Build Entry Point
# ---------------------------------------------------------------------------
def main():
    DEFAULT_TMP.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = str(DEFAULT_TMP)
    os.environ["TEMP"] = str(DEFAULT_TMP)

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--scans", type=Path, default=DEFAULT_SCANS)
    p.add_argument("--tripo", type=Path, default=TRIPO_SOURCE)
    p.add_argument("--bake", action="store_true", help="Bake 128-spp Cycles OPTIX UV1 GI lightmap")
    p.add_argument("--bake-samples", type=int, default=128)
    p.add_argument("--render-review", action="store_true", help="Render 6-panel Cycles OPTIX review.png")
    p.add_argument("--review-samples", type=int, default=64)
    p.add_argument("--copy-brain", type=Path, default=None)
    args = p.parse_args(argv)

    if not args.tripo.is_file():
        raise FileNotFoundError(f"Missing Tripo source draft: {args.tripo}")
    tripo_sha = sha256_file(args.tripo)
    if tripo_sha != TRIPO_SOURCE_SHA256:
        raise ValueError(f"Tripo draft SHA mismatch: {tripo_sha} != {TRIPO_SOURCE_SHA256}")

    args.out.mkdir(parents=True, exist_ok=True)
    clear_scene()
    mats = build_materials(args.scans)

    shell_obj = build_armor_shell(mats)
    deck_obj = build_deck_and_aprons(mats)
    ramps_obj = build_walkable_ramps(mats)
    sas_obj, glass_obj = build_sas_and_gallery_interior(mats)
    marks_obj = build_deck_markings(mats)
    ribs_obj = build_armor_ribs_and_bolts(mats)
    louvers_obj = build_blast_louvers(mats)
    beacons_obj = build_beacons_and_lights(mats)

    all_objs = [shell_obj, deck_obj, ramps_obj, sas_obj, glass_obj, marks_obj, ribs_obj, louvers_obj, beacons_obj]
    total_tris = 0
    for o in all_objs:
        co = np.empty((len(o.data.vertices), 3), dtype="f4")
        o.data.vertices.foreach_get("co", co.ravel())
        if len(co) and float(co[:, 2].min()) < 0.0:
            co[:, 2] = np.maximum(co[:, 2], 0.0)
            o.data.vertices.foreach_set("co", co.ravel())
            o.data.update()
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = ASSET_ID
        print(f"  PART {o.name:32s}: {t:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices], dtype=np.float64)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    print(
        f"[BUILD] {ASSET_ID} v2: {len(all_objs)} parts, {total_tris} tris, "
        f"bounds={np.round(lo, 4).tolist()} .. {np.round(hi, 4).tolist()}",
        flush=True,
    )
    if total_tris > TRI_BUDGET_MAX:
        raise ValueError(f"LOD0 triangle count {total_tris} exceeds <= {TRI_BUDGET_MAX}")

    # Export 2 interactive CITYDOR1 sliding pressure bulkhead doors (temp objects removed cleanly!)
    doors_path, doors_sha, door_records = build_and_export_doors(args.out, mats)

    # Export analytical collision & walk_spec (OMITTING "instances")
    col_path, spec_path = export_collision_and_walk_spec(args.out)

    # Bake 128-spp Cycles OPTIX UV1 GI lightmap (0 overlaps!)
    if args.bake:
        lm_path = bake_lightmap(all_objs, args.out, size=1024, samples=args.bake_samples)
    else:
        pack_uv_lightmap(all_objs, size=1024)
        for o in all_objs:
            if "UVMap" in o.data.uv_layers:
                o.data.uv_layers.active = o.data.uv_layers["UVMap"]
                o.data.uv_layers["UVMap"].active_render = True
        lm_path = None

    blend_path = args.out / "master.blend"
    glb_path = args.out / "master.glb"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    bpy.ops.object.select_all(action="DESELECT")
    for o in all_objs:
        o.select_set(True)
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

    used_mats = {m for o in all_objs for m in o.data.materials if m is not None}
    # Also include door materials in material_profiles (all shared from `mats`)
    for m in mats.values():
        used_mats.add(m)
    mat_profiles = {}
    for m in sorted(used_mats, key=lambda x: x.name):
        if "city_material" in m:
            mat_profiles[m.name] = {
                "city_material": str(m["city_material"]),
                "scan": str(m.get("city_scan", "")),
                "tint": [float(c) for c in m.get("city_tint", [1.0, 1.0, 1.0])],
                "rough": float(m.get("city_rough", 0.5)),
                "metal": float(m.get("city_metal", 0.0)),
                "normal_scale": float(m.get("city_normal_scale", 0.30)),
                "tex_mix": float(m.get("city_tex_mix", 1.0)),
                "emission": [float(c) for c in m.get("city_emission", [0.0, 0.0, 0.0])],
                "emission_strength": float(m.get("city_emission_strength", 0.0)),
            }

    press_inner_slope = (DECK_Z - COLLAR_FLOOR_Z) / (R_PRESS_IN * math.radians(THETA_PRESS_TOP - THETA_PRESS_START)) * 100.0
    eva_inner_slope = (EVA_TOP_Z - EVA_PLAZA_Z) / (R_EVA_IN * math.radians(THETA_EVA_TOP - THETA_EVA_START)) * 100.0

    source = {
        "id": ASSET_ID,
        "kind": ASSET_KIND,
        "floors": 1,
        "aaa_exterior": True,
        "backend": "Blender 5.2 deterministic CAD Direction B v2 pressurized domed lunar landing pad + 2-door SAS + 2K CC0 PBR scans + Cycles OPTIX UV1 GI",
        "neural_mesh": False,
        "tripo_source": str(args.tripo),
        "tripo_source_sha256": tripo_sha,
        "master_sha256": sha256_file(glb_path),
        "blend_sha256": sha256_file(blend_path),
        "collision": str(col_path),
        "collision_sha256": sha256_file(col_path),
        "walk_spec": str(spec_path),
        "doors": str(doors_path),
        "doors_sha256": doors_sha,
        "lightmap": str(lm_path) if lm_path else None,
        "lightmap_sha256": sha256_file(lm_path) if lm_path else None,
        "bake_samples": args.bake_samples if args.bake else None,
        "lightmap_packing": bpy.context.scene.get("lighting_pack"),
        "props": None,
        "props_sha256": None,
        "scans_dir": str(args.scans).replace("\\", "/"),
        "material_profiles": mat_profiles,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "deck_z_m": DECK_Z,
        "deck_clear_radius_m": DECK_RADIUS_CLEAR,
        "dome_parapet_r_m": [DOME_PARAPET_IN, DOME_PARAPET_OUT],
        "dome_crown_z_m": DOME_CROWN_Z,
        "collar_mating_x_m": COLLAR_MATING_X,
        "pad_ops_console_local_m": list(PAD_OPS_CONSOLE_LOCAL),
        "pressurized_ramp_max_inner_slope_pct": round(press_inner_slope, 2),
        "eva_ramp_max_inner_slope_pct": round(eva_inner_slope, 2),
        "triangles": int(total_tris),
        "fittings": {"parts": {}, "assemblies": {}},
        "tools": {
            Path(__file__).name: sha256_file(Path(__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (args.out / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(
        f"[DONE] Wrote {glb_path}, doors.json ({len(door_records)} doors) & source.json "
        f"(tris={total_tris}, sha={source['master_sha256'][:12]})",
        flush=True,
    )

    if args.render_review:
        render_review_sheet(blend_path, args.out, args.scans, samples=args.review_samples, copy_brain=args.copy_brain)


if __name__ == "__main__":
    main()
