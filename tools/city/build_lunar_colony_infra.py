"""Deterministic Blender 5.2 AAA Direction B ("steel and armour") exterior builder for
the Lunar Colony Vertical & Ground Operations Infrastructure Pack:

  1. lunar_reactor      (14.5 x 14.5 x 15.0 m, lo[2]=0.000, <= 22,000 tris LOD0)
  2. lunar_cargo_gantry (18.0 x 12.0 x 15.5 m, lo[2]=0.000, <= 22,000 tris LOD0)
  3. lunar_rover        ( 6.8 x  3.2 x  3.0 m, lo[2]=0.000, <= 16,000 tris LOD0)

Outputs under G:/ExoluneAssets/lune-aaa-2026-12-19/models/<id>/:
  master.blend, master.glb, source.json, collision.json, lightmap.png
Plus combined 3x2 Cycles OPTIX studio review sheet:
  G:/ExoluneAssets/lune-aaa-2026-12-19/models/review_colony_infra.png

All GPU Cycles OPTIX baking and studio rendering is strictly serialized through
G:/ExoluneAssets/gpu_shared.lock. TEMP/TMP are routed to G:/ExoluneAssets/lune-aaa-2026-12-19/tmp.

Usage (Blender 5.2 CLI):
  $env:TMP = $env:TEMP = 'G:/ExoluneAssets/lune-aaa-2026-12-19/tmp'
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_colony_infra.py --
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_colony_infra.py -- --only lunar_rover
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_colony_infra.py -- --geometry-only
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_colony_infra.py -- --render-only
"""
from __future__ import annotations

import argparse
import contextlib
import ctypes
import hashlib
import json
import math
import os
import struct
import sys
import time
import zlib
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import furnished_contacts
import lightmap_seams

DEFAULT_OUT = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\models")
DEFAULT_SCANS = Path(r"G:\ExoluneAssets\arch-scans")
DEFAULT_TMP = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\tmp")
GPU_LOCK_PATH = Path(r"G:\ExoluneAssets\gpu_shared.lock")
PALETTE_REF = Path(r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\inputs-b\b_terminal-clean.png")

ASSET_SPECS = {
    "lunar_reactor": {
        "kind": "power_reactor",
        "label": "Armored Kilopower Nuclear Core & Transformer Substation",
        "target_size": (14.5, 14.5, 15.0),
        "tri_max": 22000,
        "orientation_notes": (
            "Octagonal radiation blast skirt and maintenance portal/stair face local -Y; "
            "transformer substation faces +Y; twin insulated heavy coolant pipe headers "
            "extend along +-X (X = +-7.25 m) to align with flanking radiator_array banks; "
            "grounded flush at Z = 0.000 m, twin red warning strobes reach Z = 15.000 m."
        ),
    },
    "lunar_cargo_gantry": {
        "kind": "logistics_gantry",
        "label": "Straddle Launch-Logistics Bridge Crane & Pressurized Cargo Staging Platform",
        "target_size": (18.0, 12.0, 15.5),
        "tri_max": 22000,
        "orientation_notes": (
            "A-frame portal legs stand at X = +-8.2 m with overhead bridge girder spanning "
            "X = -9.0..+9.0 m (Z = 13.8..15.5 m); unobstructed 7.20 m clear rover drive-through "
            "aisle runs along local Y (X in [-3.6, +3.6], Y in [-6.0, +6.0]) flanked by "
            "pressurized cargo pods (west) and cryo gas racks (east); grounded flush at Z = 0.000 m."
        ),
    },
    "lunar_rover": {
        "kind": "lunar_rover",
        "label": "6-Wheel Pressurized Lunar Exploration & Crew Transport Rover",
        "target_size": (6.8, 3.2, 3.0),
        "tri_max": 16000,
        "orientation_notes": (
            "Forward-sloping planar cockpit canopy (arch_glass) and warm-white LED headlights "
            "face local +X; rear pressurized EVA airlock docking hatch and gold-MLI aft battery "
            "pack face local -X; 6 articulated lunar mesh-ribbed wheels at X=(+2.10, +0.05, -2.05) "
            "and Y=+-1.36 m sit flush on Z = 0.000 m; rooftop dish & sample mast reach Z = 3.000 m."
        ),
    },
}


# ---------------------------------------------------------------------------
# Exclusive Atomic Shared GPU Lock (G:\ExoluneAssets\gpu_shared.lock)
# ---------------------------------------------------------------------------
def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        SYNCHRONIZE = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, int(pid)
        )
        if not handle:
            return False
        try:
            WAIT_TIMEOUT = 0x00000102
            return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def gpu_lock(lock_path: Path = GPU_LOCK_PATH, owner: str = "lunar-colony-infra", poll_s: float = 2.5):
    """Acquire shared exclusive atomic GPU lock file before any Cycles OPTIX GPU job."""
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
                holder_pid = int(parts[0]) if parts else -1
                if holder_pid > 0 and not _pid_alive(holder_pid):
                    stale = True
                    print(f"[gpu_lock] Clearing stale lock from dead PID {holder_pid}", flush=True)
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


# ---------------------------------------------------------------------------
# PNG, Hash & Bitmap Text Helpers (Zero external image deps inside Blender)
# ---------------------------------------------------------------------------
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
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
    "/": ["00001", "00010", "00100", "00100", "01000", "10000", "00000"],
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text_rgb(img: np.ndarray, x: int, y: int, text: str, color=(238, 242, 246), scale: int = 2):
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
# Direction B ("Steel and Armour") Calibrated PBR Materials (2K CC0 Scans)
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
    normal_scale: float = 0.20,
    tex_mix: float = 0.5,
    emission=None,
    emission_strength: float = 0.0,
    is_thin_glass: bool = False,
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

    if is_thin_glass:
        # Thin architectural pressurized viewport glass (matches DX12 CityGlass.hlsl role=28):
        # crisp lunar reflection + clear visibility into illuminated rover cockpit!
        mix = nt.nodes.new("ShaderNodeMixShader")
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        ramp = nt.nodes.new("ShaderNodeMapRange")

        transp.inputs["Color"].default_value = (0.90, 0.96, 0.99, 1.0)
        glossy.inputs["Color"].default_value = (0.84, 0.94, 1.00, 1.0)
        glossy.inputs["Roughness"].default_value = max(0.015, rough)
        lw.inputs["Blend"].default_value = 0.22
        ramp.inputs["From Min"].default_value = 0.0
        ramp.inputs["From Max"].default_value = 1.0
        ramp.inputs["To Min"].default_value = 0.06
        ramp.inputs["To Max"].default_value = 0.48
        nt.links.new(lw.outputs["Fresnel"], ramp.inputs["Value"])
        nt.links.new(ramp.outputs["Result"], mix.inputs["Fac"])
        nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
        nt.links.new(glossy.outputs["BSDF"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
        mat.diffuse_color = (*tint, 0.24)
        return mat

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*tint, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if "Coat Weight" in bsdf.inputs and city_mat == "ceramic":
        bsdf.inputs["Coat Weight"].default_value = 0.14
        bsdf.inputs["Coat Roughness"].default_value = 0.20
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

    mat.diffuse_color = (*tint, 1.0)
    return mat


def build_materials(scans: Path) -> dict[str, bpy.types.Material]:
    """Direction B cohesive aerospace titanium, regolith shielding, gold-MLI & amber/cyan telemetry."""
    return {
        "dark_armor": make_pbr_material(
            "dark_armor", "bronze", tint=(0.150, 0.164, 0.182), rough=0.34, metal=0.80,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.14, tex_mix=0.36,
        ),
        "charcoal_steel": make_pbr_material(
            "charcoal_steel", "bronze", tint=(0.070, 0.078, 0.090), rough=0.38, metal=0.78,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.12, tex_mix=0.30,
        ),
        "titanium_mid": make_pbr_material(
            "titanium_mid", "satin_metal", tint=(0.35, 0.38, 0.42), rough=0.30, metal=0.84,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.10, tex_mix=0.30,
        ),
        "titanium_bright": make_pbr_material(
            "titanium_bright", "satin_metal", tint=(0.64, 0.67, 0.71), rough=0.25, metal=0.90,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.07, tex_mix=0.22,
        ),
        "gold_mli": make_pbr_material(
            "gold_mli", "bronze", tint=(0.94, 0.67, 0.13), rough=0.24, metal=0.90,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.30, tex_mix=0.38,
        ),
        "hazard_yellow": make_pbr_material(
            "hazard_yellow", "ceramic", tint=(0.88, 0.60, 0.035), rough=0.35, metal=0.10,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.07, tex_mix=0.16,
        ),
        "cryo_white": make_pbr_material(
            "cryo_white", "ceramic", tint=(0.84, 0.85, 0.86), rough=0.32, metal=0.12,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.04, tex_mix=0.10,
        ),
        "lunar_plinth": make_pbr_material(
            "lunar_plinth", "stone", tint=(0.24, 0.25, 0.265), rough=0.74, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.28, tex_mix=0.54,
        ),
        "sintered_regolith": make_pbr_material(
            "sintered_regolith", "stone", tint=(0.185, 0.190, 0.200), rough=0.86, metal=0.0,
            scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_scale=0.42, tex_mix=0.66,
        ),
        "rover_tire_mesh": make_pbr_material(
            "rover_tire_mesh", "rubber", tint=(0.11, 0.12, 0.135), rough=0.60, metal=0.28,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.26, tex_mix=0.48,
        ),
        "cockpit_interior": make_pbr_material(
            "cockpit_interior", "ceramic", tint=(0.76, 0.74, 0.70), rough=0.44, metal=0.06,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.04, tex_mix=0.10,
        ),
        "seat_upholstery": make_pbr_material(
            "seat_upholstery", "linen", tint=(0.20, 0.24, 0.29), rough=0.74, metal=0.0,
            scan_dir=scans, scan_prefix="rough_linen", normal_scale=0.18, tex_mix=0.44,
        ),
        "arch_glass": make_pbr_material(
            "arch_glass", "arch_glass", tint=(0.76, 0.90, 0.96), rough=0.025, metal=0.0,
            is_thin_glass=True,
        ),
        "amber_led": make_pbr_material(
            "amber_led", "light", tint=(1.0, 0.66, 0.18), rough=0.14, metal=0.0,
            emission=(1.0, 0.56, 0.10), emission_strength=11.0,
        ),
        "cyan_led": make_pbr_material(
            "cyan_led", "light", tint=(0.14, 0.88, 0.98), rough=0.14, metal=0.0,
            emission=(0.10, 0.84, 0.98), emission_strength=11.5,
        ),
        "red_strobe": make_pbr_material(
            "red_strobe", "light", tint=(1.0, 0.16, 0.10), rough=0.12, metal=0.0,
            emission=(1.0, 0.08, 0.04), emission_strength=14.0,
        ),
        "warm_headlight": make_pbr_material(
            "warm_headlight", "light", tint=(1.0, 0.95, 0.84), rough=0.10, metal=0.0,
            emission=(1.0, 0.92, 0.78), emission_strength=14.0,
        ),
        "bay_floodlight": make_pbr_material(
            "bay_floodlight", "light", tint=(0.98, 0.95, 0.88), rough=0.12, metal=0.0,
            emission=(0.98, 0.92, 0.80), emission_strength=12.0,
        ),
        "telemetry_screen": make_pbr_material(
            "telemetry_screen", "control_screen", tint=(0.10, 0.44, 0.50), rough=0.14, metal=0.06,
            emission=(0.12, 0.78, 0.84), emission_strength=4.2,
        ),
    }


# ---------------------------------------------------------------------------
# Watertight CAD BMesh Primitives & Verified Outward-Normal Mesh Utilities
# ---------------------------------------------------------------------------
def _ensure_outward_components(bm: bmesh.types.BMesh):
    """Guarantee every closed connected component in bm has strictly positive signed volume (outward normals)."""
    bm.faces.ensure_lookup_table()
    visited = set()
    for seed in bm.faces:
        if seed.index in visited:
            continue
        comp = []
        stack = [seed]
        visited.add(seed.index)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                for nf in e.link_faces:
                    if nf.index not in visited:
                        visited.add(nf.index)
                        stack.append(nf)
        # First make component orientation consistent
        bmesh.ops.recalc_face_normals(bm, faces=comp)
        # Measure exact signed volume of this connected shell
        vol6 = 0.0
        for f in comp:
            vs = [v.co for v in f.verts]
            v0 = vs[0]
            for k in range(1, len(vs) - 1):
                vol6 += v0.dot(vs[k].cross(vs[k + 1]))
        if vol6 < 0.0:
            bmesh.ops.reverse_faces(bm, faces=comp)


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


def box_project_uv(obj: bpy.types.Object, scale: float = 0.45, layer_name: str = "UVMap"):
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


def link_mesh(
    name: str,
    bm: bmesh.types.BMesh,
    mats,
    smooth: bool = True,
    sharp_deg: float = 36.0,
    uv_scale: float = 0.45,
    auto_uv: bool = True,
    detail: int = 0,
    weld_dist: float = 1e-5,
    is_open_glass: bool = False,
) -> bpy.types.Object:
    if weld_dist > 0.0 and not is_open_glass:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bad = [f for f in bm.faces if f.calc_area() < 1e-8]
    if bad:
        bmesh.ops.delete(bm, geom=bad, context="FACES")
    if not is_open_glass:
        _ensure_outward_components(bm)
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
    if auto_uv:
        box_project_uv(obj, scale=uv_scale, layer_name="UVMap")
    if smooth and not is_open_glass:
        set_smooth_weighted(obj, sharp_deg=sharp_deg)
    else:
        for p in mesh.polygons:
            p.use_smooth = False
    if detail > 0:
        obj["detail"] = int(detail)
    return obj


def chamfered_rect_xy(hx: float, hy: float, ch: float) -> list[tuple[float, float]]:
    ch = min(ch, hx * 0.48, hy * 0.48)
    return [
        (-hx + ch, -hy),
        ( hx - ch, -hy),
        ( hx, -hy + ch),
        ( hx,  hy - ch),
        ( hx - ch,  hy),
        (-hx + ch,  hy),
        (-hx,  hy - ch),
        (-hx, -hy + ch),
    ]


def regular_poly_xy(cx: float, cy: float, r: float, sides: int, phase: float = 0.0) -> list[tuple[float, float]]:
    return [
        (cx + r * math.cos(phase + math.tau * i / sides), cy + r * math.sin(phase + math.tau * i / sides))
        for i in range(sides)
    ]


def add_box(
    bm: bmesh.types.BMesh,
    center,
    size,
    mat_idx: int = 0,
    rot: Matrix | None = None,
    bevel: float = 0.0,
    bevel_segs: int = 1,
):
    mat = Matrix.Translation(Vector(center))
    if rot is not None:
        mat = mat @ rot.to_4x4()
    mat = mat @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = res["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
    if bevel > 0.0:
        edges = list({e for f in faces for e in f.edges})
        bev = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=bevel_segs, affect="EDGES", clamp_overlap=True)
        for f in bev.get("faces", []):
            f.material_index = mat_idx
    return verts


def add_box_between(
    bm: bmesh.types.BMesh,
    p0,
    p1,
    width: float,
    depth: float,
    mat_idx: int = 0,
    bevel: float = 0.0,
    up_hint=(0.0, 0.0, 1.0),
):
    """Watertight chamfered rectangular structural beam/strut connecting p0 -> p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return []
    z_ax = dv / length
    uh = Vector(up_hint)
    if abs(z_ax.dot(uh.normalized())) > 0.94:
        uh = Vector((1.0, 0.0, 0.0)) if abs(z_ax.x) < 0.9 else Vector((0.0, 1.0, 0.0))
    x_ax = uh.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    rot = Matrix((x_ax, y_ax, z_ax)).transposed()
    return add_box(bm, (v0 + v1) * 0.5, (width, depth, length), mat_idx=mat_idx, rot=rot, bevel=bevel)


def add_prism_xy(
    bm: bmesh.types.BMesh,
    pts_xy: list[tuple[float, float]],
    z0: float,
    z1: float,
    mat_idx: int = 0,
    top_mat: int | None = None,
    bot_mat: int | None = None,
):
    bot = [bm.verts.new((float(x), float(y), float(z0))) for x, y in pts_xy]
    top = [bm.verts.new((float(x), float(y), float(z1))) for x, y in pts_xy]
    n = len(pts_xy)
    faces = []
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((bot[i], bot[j], top[j], top[i]))
        f.material_index = mat_idx
        faces.append(f)
    fb = bm.faces.new(list(reversed(bot)))
    fb.material_index = mat_idx if bot_mat is None else bot_mat
    ft = bm.faces.new(top)
    ft.material_index = mat_idx if top_mat is None else top_mat
    faces.extend([fb, ft])
    return faces


def add_prism_xz(
    bm: bmesh.types.BMesh,
    pts_xz: list[tuple[float, float]],
    y0: float,
    y1: float,
    mat_idx: int = 0,
    side_mat: int | None = None,
):
    """Extrude a closed 2D (x, z) profile along Y from y0 to y1 (watertight solid)."""
    v0 = [bm.verts.new((float(x), float(y0), float(z))) for x, z in pts_xz]
    v1 = [bm.verts.new((float(x), float(y1), float(z))) for x, z in pts_xz]
    n = len(pts_xz)
    faces = []
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((v0[i], v0[j], v1[j], v1[i]))
        f.material_index = mat_idx
        faces.append(f)
    f0 = bm.faces.new(list(reversed(v0)))
    f0.material_index = mat_idx if side_mat is None else side_mat
    f1 = bm.faces.new(v1)
    f1.material_index = mat_idx if side_mat is None else side_mat
    faces.extend([f0, f1])
    return faces


def add_frustum_xy(
    bm: bmesh.types.BMesh,
    pts_bot: list[tuple[float, float]],
    z0: float,
    pts_top: list[tuple[float, float]],
    z1: float,
    mat_idx: int = 0,
    top_mat: int | None = None,
    bot_mat: int | None = None,
    side_mat_fn=None,
):
    assert len(pts_bot) == len(pts_top)
    bot = [bm.verts.new((float(x), float(y), float(z0))) for x, y in pts_bot]
    top = [bm.verts.new((float(x), float(y), float(z1))) for x, y in pts_top]
    n = len(pts_bot)
    faces = []
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((bot[i], bot[j], top[j], top[i]))
        f.material_index = side_mat_fn(i) if side_mat_fn is not None else mat_idx
        faces.append(f)
    fb = bm.faces.new(list(reversed(bot)))
    fb.material_index = mat_idx if bot_mat is None else bot_mat
    ft = bm.faces.new(top)
    ft.material_index = mat_idx if top_mat is None else top_mat
    faces.extend([fb, ft])
    return faces


def add_loft(
    bm: bmesh.types.BMesh,
    rings_xyz: list[list[tuple[float, float, float]]],
    closed_u: bool = True,
    closed_v: bool = False,
    cap_start: bool = False,
    cap_end: bool = False,
    mat_fn=None,
    mat_idx: int = 0,
    start_mat: int | None = None,
    end_mat: int | None = None,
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
            except ValueError:
                continue
            f.material_index = mat_fn(iv, iu) if mat_fn is not None else mat_idx
            faces.append(f)
    if cap_start and closed_u and not closed_v:
        f = bm.faces.new(list(reversed(v_rings[0])))
        f.material_index = mat_idx if start_mat is None else start_mat
        faces.append(f)
    if cap_end and closed_u and not closed_v:
        f = bm.faces.new(v_rings[-1])
        f.material_index = mat_idx if end_mat is None else end_mat
        faces.append(f)
    return faces, v_rings


def add_cylinder(
    bm: bmesh.types.BMesh,
    p0,
    p1,
    r0: float,
    r1: float | None = None,
    segs: int = 16,
    mat_idx: int = 0,
    cap: bool = True,
    phase: float = 0.0,
):
    if r1 is None:
        r1 = r0
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    if dv.length < 1e-6:
        return []
    z_axis = dv.normalized()
    ref = Vector((0, 0, 1)) if abs(z_axis.z) < 0.92 else Vector((1, 0, 0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    ring0, ring1 = [], []
    for i in range(segs):
        a = phase + math.tau * i / segs
        d = x_axis * math.cos(a) + y_axis * math.sin(a)
        ring0.append(bm.verts.new(v0 + d * r0))
        ring1.append(bm.verts.new(v1 + d * r1))

    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        f = bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
        f.material_index = mat_idx
        faces.append(f)
    if cap:
        f0 = bm.faces.new(list(reversed(ring0)))
        f0.material_index = mat_idx
        f1 = bm.faces.new(ring1)
        f1.material_index = mat_idx
        faces.extend([f0, f1])
    return faces


def add_lathe_z(
    bm: bmesh.types.BMesh,
    center_xy: tuple[float, float],
    profile_rz: list[tuple[float, float]],
    segs: int = 24,
    mat_fn=None,
    mat_idx: int = 0,
    cap_start: bool = True,
    cap_end: bool = True,
    phase: float = 0.0,
):
    cx, cy = center_xy
    rings = []
    for r, z in profile_rz:
        rr = max(r, 1e-4)
        rings.append([
            (cx + rr * math.cos(phase + math.tau * i / segs), cy + rr * math.sin(phase + math.tau * i / segs), z)
            for i in range(segs)
        ])
    return add_loft(
        bm, rings, closed_u=True, closed_v=False, cap_start=cap_start, cap_end=cap_end,
        mat_fn=mat_fn, mat_idx=mat_idx,
    )


def add_lathe_y(
    bm: bmesh.types.BMesh,
    center_xz: tuple[float, float],
    profile_ry: list[tuple[float, float]],
    segs: int = 20,
    mat_fn=None,
    mat_idx: int = 0,
    cap_start: bool = True,
    cap_end: bool = True,
    phase: float = 0.0,
):
    """Lathe a profile (radius, y) around a Y-parallel axle passing through (cx, cz)."""
    cx, cz = center_xz
    rings = []
    for r, y in profile_ry:
        rr = max(r, 1e-4)
        rings.append([
            (cx + rr * math.cos(phase + math.tau * i / segs), y, cz + rr * math.sin(phase + math.tau * i / segs))
            for i in range(segs)
        ])
    return add_loft(
        bm, rings, closed_u=True, closed_v=False, cap_start=cap_start, cap_end=cap_end,
        mat_fn=mat_fn, mat_idx=mat_idx,
    )


def add_tube_polyline(
    bm: bmesh.types.BMesh,
    pts: list[Vector],
    radius: float,
    segs: int = 12,
    mat_idx: int = 0,
    cap: bool = True,
    closed_v: bool = False,
):
    if len(pts) < 2:
        return
    rings = []
    prev_n = None
    n_pts = len(pts)
    for i, p in enumerate(pts):
        if closed_v:
            t1 = (p - pts[(i - 1) % n_pts]).normalized()
            t2 = (pts[(i + 1) % n_pts] - p).normalized()
            t = t1 + t2
            t = t.normalized() if t.length > 1e-6 else t1
        elif i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t1 = (pts[i] - pts[i - 1]).normalized()
            t2 = (pts[i + 1] - pts[i]).normalized()
            t = t1 + t2
            t = t.normalized() if t.length > 1e-6 else t1
        if prev_n is None:
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            n = ref.cross(t).normalized()
        else:
            n = prev_n - t * prev_n.dot(t)
            n = n.normalized() if n.length > 1e-6 else Vector((0, 0, 1)).cross(t).normalized()
        b = t.cross(n).normalized()
        prev_n = n
        ring = [
            tuple(p + (n * math.cos(math.tau * k / segs) + b * math.sin(math.tau * k / segs)) * radius)
            for k in range(segs)
        ]
        rings.append(ring)
    add_loft(
        bm, rings, closed_u=True, closed_v=closed_v,
        cap_start=cap and not closed_v, cap_end=cap and not closed_v, mat_idx=mat_idx,
    )


def add_smooth_pipe(
    bm: bmesh.types.BMesh,
    waypoints: list[tuple[float, float, float]],
    radius: float,
    bend_r: float = 0.55,
    bend_segs: int = 5,
    tube_segs: int = 12,
    mat_idx: int = 0,
    flange_mat: int | None = None,
    sleeve_mat: int | None = None,
    add_end_flanges: bool = True,
):
    """Build a crisp aerospace insulated coolant pipe with filleted elbows, bolted flanges & MLI sleeves."""
    vpts = [Vector(p) for p in waypoints]
    sampled: list[Vector] = [vpts[0]]
    flange_locs: list[tuple[Vector, Vector]] = []
    sleeve_spans: list[tuple[Vector, Vector]] = []

    if add_end_flanges and len(vpts) >= 2:
        d0 = (vpts[1] - vpts[0]).normalized()
        flange_locs.append((vpts[0] + d0 * min(0.18, (vpts[1] - vpts[0]).length * 0.28), d0))
        d1 = (vpts[-1] - vpts[-2]).normalized()
        flange_locs.append((vpts[-1] - d1 * min(0.18, (vpts[-1] - vpts[-2]).length * 0.28), d1))

    for i in range(1, len(vpts) - 1):
        p_prev, p_cur, p_next = vpts[i - 1], vpts[i], vpts[i + 1]
        v_in = p_cur - p_prev
        v_out = p_next - p_cur
        l_in, l_out = v_in.length, v_out.length
        if l_in < 1e-4 or l_out < 1e-4:
            continue
        u_in = v_in.normalized()
        u_out = v_out.normalized()
        r_eff = min(bend_r, l_in * 0.42, l_out * 0.42)
        a_pt = p_cur - u_in * r_eff
        b_pt = p_cur + u_out * r_eff
        if sleeve_mat is not None and (a_pt - p_prev).length > 1.0:
            mid = (p_prev + a_pt) * 0.5
            sleeve_spans.append((mid - u_in * 0.36, mid + u_in * 0.36))
        for k in range(bend_segs + 1):
            t = k / bend_segs
            q = (1 - t) * (1 - t) * a_pt + 2 * (1 - t) * t * p_cur + t * t * b_pt
            if (q - sampled[-1]).length > 1e-3:
                sampled.append(q)
        if flange_mat is not None:
            flange_locs.append((a_pt, u_in))
            flange_locs.append((b_pt, u_out))

    if (vpts[-1] - sampled[-1]).length > 1e-3:
        sampled.append(vpts[-1])

    add_tube_polyline(bm, sampled, radius, segs=tube_segs, mat_idx=mat_idx, cap=True)
    if flange_mat is not None:
        for center, axis in flange_locs:
            add_cylinder(
                bm, center - axis * 0.055, center + axis * 0.055,
                radius * 1.32, radius * 1.32, segs=tube_segs, mat_idx=flange_mat, cap=True,
            )
    if sleeve_mat is not None:
        for s0, s1 in sleeve_spans:
            add_cylinder(bm, s0, s1, radius * 1.12, radius * 1.12, segs=tube_segs, mat_idx=sleeve_mat, cap=True)


def add_valve_wheel(
    bm: bmesh.types.BMesh,
    base_pt: Vector,
    axis: Vector,
    wheel_r: float = 0.28,
    mat_body: int = 0,
    mat_wheel: int = 1,
):
    """Crisp solid aerospace pressure handwheel valve (bonnet, stem, solid spoked torus rim)."""
    ax = axis.normalized()
    ref = Vector((0, 0, 1)) if abs(ax.z) < 0.9 else Vector((1, 0, 0))
    u = ref.cross(ax).normalized()
    v = ax.cross(u).normalized()

    add_cylinder(bm, base_pt - ax * 0.04, base_pt + ax * 0.18, wheel_r * 0.44, wheel_r * 0.32, segs=10, mat_idx=mat_body)
    add_cylinder(bm, base_pt + ax * 0.16, base_pt + ax * 0.36, wheel_r * 0.16, wheel_r * 0.16, segs=8, mat_idx=mat_wheel)
    wc = base_pt + ax * 0.36
    ring_pts = [wc + (u * math.cos(math.tau * k / 12) + v * math.sin(math.tau * k / 12)) * wheel_r for k in range(12)]
    add_tube_polyline(bm, ring_pts, wheel_r * 0.11, segs=6, mat_idx=mat_wheel, closed_v=True)
    add_cylinder(bm, wc - ax * (wheel_r * 0.14), wc + ax * (wheel_r * 0.14), wheel_r * 0.22, wheel_r * 0.22, segs=8, mat_idx=mat_body)
    for k in range(4):
        ang = k * math.pi * 0.5
        spoke_dir = u * math.cos(ang) + v * math.sin(ang)
        add_cylinder(
            bm, wc + spoke_dir * (wheel_r * 0.14), wc + spoke_dir * (wheel_r * 0.96),
            wheel_r * 0.08, wheel_r * 0.08, segs=6, mat_idx=mat_wheel,
        )


def add_hex_bolt(
    bm: bmesh.types.BMesh,
    pos,
    r: float = 0.055,
    h: float = 0.045,
    normal=(0.0, 0.0, 1.0),
    mat_idx: int = 0,
):
    n = Vector(normal).normalized()
    p0 = Vector(pos) - n * (h * 0.15)
    p1 = Vector(pos) + n * h
    add_cylinder(bm, p0, p1, r, r * 0.92, segs=6, mat_idx=mat_idx, cap=True)


def add_planar_glass_quad(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    p2: Vector,
    p3: Vector,
    outward_ref: Vector,
    mat_idx: int = 0,
):
    """Add a strictly planar 4-vertex arch_glass quad oriented outward from outward_ref (warp == 0.000 mm)."""
    # Project p3 strictly onto the exact plane defined by (p0, p1, p2) to guarantee 0.0000 mm warp
    n = (p1 - p0).cross(p2 - p0).normalized()
    p3_planar = p3 - n * ((p3 - p0).dot(n))
    center = (p0 + p1 + p2 + p3_planar) * 0.25
    pts = [p0, p1, p2, p3_planar]
    if n.dot(center - outward_ref) < 0.0:
        pts = list(reversed(pts))
    vs = [bm.verts.new(pt) for pt in pts]
    f = bm.faces.new(vs)
    f.material_index = mat_idx
    return f


# ---------------------------------------------------------------------------
# ASSET 1: LUNAR_REACTOR (14.5 x 14.5 x 15.0 m, <= 22,000 tris LOD0)
# Armored Kilopower Nuclear Core & Transformer Substation
# ---------------------------------------------------------------------------
def build_lunar_reactor(mats: dict[str, bpy.types.Material]) -> tuple[list[bpy.types.Object], list[tuple]]:
    objs: list[bpy.types.Object] = []
    wall_hulls: list[tuple] = []

    # Exact octagonal plinth spanning X,Y in [-7.25, +7.25] (apothegm = 7.25 m -> R_corner = 7.25 / cos(pi/8))
    r_plinth = 7.25 / math.cos(math.pi / 8.0)
    oct_plinth = regular_poly_xy(0.0, 0.0, r_plinth, 8, phase=math.pi / 8.0)
    oct_curb_in = regular_poly_xy(0.0, 0.0, r_plinth * 0.955, 8, phase=math.pi / 8.0)

    # 1. Grounded Octagonal Foundation Plinth (`foundation` in name -> preserved across all LODs)
    bm = bmesh.new()
    # mats: 0=lunar_plinth, 1=dark_armor, 2=charcoal_steel, 3=amber_led
    plinth_rings = [
        [(x, y, 0.000) for x, y in oct_plinth],
        [(x, y, 0.360) for x, y in oct_plinth],
        [(x, y, 0.500) for x, y in oct_curb_in],
    ]
    add_loft(
        bm, plinth_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_idx=1, start_mat=0, end_mat=0,
    )
    # 8 corner armored footing pads & perimeter recessed amber guide strips (strictly within +-7.25 m!)
    for i in range(8):
        ang = math.pi / 8.0 + math.tau * i / 8.0
        px, py = (r_plinth - 0.72) * math.cos(ang), (r_plinth - 0.72) * math.sin(ang)
        rot_z = Matrix.Rotation(ang, 3, "Z")
        add_box(bm, (px, py, 0.30), (0.64, 0.84, 0.56), mat_idx=2, rot=rot_z, bevel=0.04)
        # Mid-face footing amber strip on every octagon face
        ang_f = math.tau * i / 8.0
        fx, fy = 7.12 * math.cos(ang_f), 7.12 * math.sin(ang_f)
        rot_f = Matrix.Rotation(ang_f, 3, "Z")
        add_box(bm, (fx, fy, 0.24), (0.14, 2.35, 0.14), mat_idx=2, rot=rot_f, bevel=0.02)
        add_box(bm, (7.19 * math.cos(ang_f), 7.19 * math.sin(ang_f), 0.24), (0.06, 1.98, 0.075), mat_idx=3, rot=rot_f)
    objs.append(
        link_mesh(
            "reactor_foundation_plinth", bm,
            [mats["lunar_plinth"], mats["dark_armor"], mats["charcoal_steel"], mats["amber_led"]],
            smooth=True, sharp_deg=32.0, uv_scale=0.35, detail=0,
        )
    )

    # 2. Octagonal Sintered-Regolith & Bolted Dark-Steel Radiation Blast Skirt (Z = 0.48..4.15 m)
    bm = bmesh.new()
    # mats: 0=sintered_regolith, 1=dark_armor, 2=charcoal_steel, 3=titanium_mid, 4=hazard_yellow
    oct_skirt_b = regular_poly_xy(0.0, 0.0, 5.55, 8, phase=math.pi / 8.0)
    oct_skirt_t = regular_poly_xy(0.0, 0.0, 4.78, 8, phase=math.pi / 8.0)
    add_frustum_xy(bm, oct_skirt_b, 0.46, oct_skirt_t, 3.96, mat_idx=0, top_mat=1, bot_mat=1)

    # Upper octagonal maintenance deck crown & low segmented blast parapet (Z = 3.94..4.35 m)
    oct_crown_b = regular_poly_xy(0.0, 0.0, 5.02, 8, phase=math.pi / 8.0)
    oct_crown_t = regular_poly_xy(0.0, 0.0, 4.92, 8, phase=math.pi / 8.0)
    add_frustum_xy(bm, oct_crown_b, 3.90, oct_crown_t, 4.24, mat_idx=1, top_mat=3, bot_mat=2)

    # 3 heavy horizontal bolted steel compression bands hugging the blast skirt
    for z_band, r_band, h_band in ((0.64, 5.62, 0.30), (2.22, 5.26, 0.26), (3.80, 4.94, 0.28)):
        pts_b = regular_poly_xy(0.0, 0.0, r_band, 8, phase=math.pi / 8.0)
        add_prism_xy(bm, pts_b, z_band - h_band * 0.5, z_band + h_band * 0.5, mat_idx=2, top_mat=1, bot_mat=1)

    # 8 heavy beveled corner buttress pilasters reinforcing the blast skirt corners
    for i in range(8):
        ang = math.pi / 8.0 + math.tau * i / 8.0
        rot_z = Matrix.Rotation(ang, 3, "Z")
        p0 = Vector((5.62 * math.cos(ang), 5.62 * math.sin(ang), 0.46))
        p1 = Vector((4.86 * math.cos(ang), 4.86 * math.sin(ang), 4.22))
        add_box_between(bm, p0, p1, width=0.66, depth=0.62, mat_idx=1, bevel=0.05)
        # Lower flared triangular foot gusset on each corner
        p_foot = Vector((6.25 * math.cos(ang), 6.25 * math.sin(ang), 0.46))
        p_knee = Vector((5.42 * math.cos(ang), 5.42 * math.sin(ang), 1.95))
        add_box_between(bm, p_foot, p_knee, width=0.52, depth=0.46, mat_idx=2, bevel=0.04)
        # Short solid armored crown parapet block per face
        ang_f = math.tau * i / 8.0
        rot_f = Matrix.Rotation(ang_f, 3, "Z")
        add_box(bm, (4.38 * math.cos(ang_f), 4.38 * math.sin(ang_f), 4.46), (0.24, 2.55, 0.46), mat_idx=1, rot=rot_f, bevel=0.03)

    # -Y Maintenance Hazard Portal, Armored Vault Hatch & Service Stair (Y = -4.9..-6.85 m)
    # Recessed portal surround block jutting cleanly out of -Y skirt face
    add_box(bm, (0.0, -5.22, 2.38), (2.72, 1.05, 3.16), mat_idx=1, bevel=0.06)
    add_box(bm, (0.0, -5.66, 2.30), (1.82, 0.28, 2.38), mat_idx=2, bevel=0.03)
    # Recessed vault door slab + titanium frame ribs
    add_box(bm, (0.0, -5.74, 2.26), (1.42, 0.18, 2.08), mat_idx=3, bevel=0.025)
    add_box(bm, (0.0, -5.80, 2.26), (1.12, 0.10, 1.78), mat_idx=2, bevel=0.02)
    # Yellow/black hazard chevron portal jamb pillars flanking the maintenance door
    for sx in (-1.06, 1.06):
        for iz in range(7):
            z_seg = 1.24 + iz * 0.34
            m_seg = 4 if iz % 2 == 0 else 2
            add_box(bm, (sx, -5.72, z_seg), (0.34, 0.22, 0.32), mat_idx=m_seg, bevel=0.015)
    # Top hazard lintel bar across portal
    for ix in range(7):
        x_seg = -1.02 + ix * 0.34
        m_seg = 4 if ix % 2 == 0 else 2
        add_box(bm, (x_seg, -5.72, 3.60), (0.32, 0.24, 0.24), mat_idx=m_seg, bevel=0.015)
    # Solid steel maintenance stair landing & 5 steps descending from Z = 1.20 -> 0.48 m (-Y, strictly >= -7.22 m)
    add_box(bm, (0.0, -5.98, 0.84), (2.06, 0.62, 0.72), mat_idx=2, bevel=0.025)
    for k in range(5):
        zk = 1.12 - k * 0.145
        yk = -6.36 - k * 0.19
        add_box(bm, (0.0, yk, zk * 0.5 + 0.22), (1.70, 0.235, zk - 0.44), mat_idx=3, bevel=0.015)
    # Stair side stringers & solid tubular dark-steel handrails (zero wire!)
    for sx in (-0.92, 0.92):
        add_box_between(bm, (sx, -6.16, 1.14), (sx, -7.14, 0.46), width=0.12, depth=0.22, mat_idx=1, bevel=0.015)
        add_cylinder(bm, (sx, -5.88, 1.18), (sx, -5.88, 2.08), 0.045, 0.045, segs=8, mat_idx=3)
        add_cylinder(bm, (sx, -6.54, 0.82), (sx, -6.54, 1.72), 0.045, 0.045, segs=8, mat_idx=3)
        add_cylinder(bm, (sx, -7.10, 0.46), (sx, -7.10, 1.38), 0.045, 0.045, segs=8, mat_idx=3)
        add_cylinder(bm, (sx, -5.88, 2.08), (sx, -7.10, 1.38), 0.048, 0.048, segs=8, mat_idx=4)
        add_cylinder(bm, (sx, -5.88, 1.68), (sx, -7.10, 0.98), 0.032, 0.032, segs=8, mat_idx=3)

    # +Y Armored Transformer Substation Bay (Y = +4.8..+6.55 m, Z = 0.48..3.85 m)
    add_box(bm, (0.0, 5.52, 2.02), (3.85, 1.65, 3.12), mat_idx=1, bevel=0.06)
    add_box(bm, (0.0, 6.26, 2.02), (3.30, 0.34, 2.65), mat_idx=2, bevel=0.03)
    # 7 vertical transformer radiator cooling fins on +Y face
    for ix in range(-3, 4):
        add_box(bm, (ix * 0.46, 6.46, 2.04), (0.10, 0.34, 2.38), mat_idx=3, bevel=0.015)
    # Twin heavy busbar step-up transformer drums flanking the +Y bay
    for sx in (-2.38, 2.38):
        add_cylinder(bm, (sx, 5.38, 0.48), (sx, 5.38, 3.10), 0.62, 0.58, segs=16, mat_idx=1)
        for zr in (0.95, 1.65, 2.35, 2.95):
            add_cylinder(bm, (sx, 5.38, zr - 0.06), (sx, 5.38, zr + 0.06), 0.68, 0.68, segs=16, mat_idx=2)

    objs.append(
        link_mesh(
            "reactor_blast_skirt", bm,
            [mats["sintered_regolith"], mats["dark_armor"], mats["charcoal_steel"], mats["titanium_mid"], mats["hazard_yellow"]],
            smooth=True, sharp_deg=34.0, uv_scale=0.38, detail=0,
        )
    )

    # 3. Central Ribbed Vertical Titanium Containment Vessel, Gold-MLI Collars & Top Pressure Dome (Z = 4.0..14.70 m)
    bm = bmesh.new()
    # mats: 0=titanium_bright, 1=titanium_mid, 2=dark_armor, 3=gold_mli, 4=charcoal_steel
    # Main sculpted pressure vessel profile (Z = 4.00 -> 13.35 m) with machined ribs & gold-MLI thermal bands
    vessel_profile = [
        (3.15, 4.00),
        (3.15, 4.35),
        (2.68, 4.48),
        (2.68, 5.12),   # Gold-MLI collar 1
        (2.82, 5.22),
        (2.82, 5.45),
        (2.56, 5.56),
        (2.56, 6.80),
        (2.74, 6.88),   # Mid flange ring 1
        (2.74, 7.08),
        (2.56, 7.16),
        (2.56, 8.38),
        (2.66, 8.46),
        (2.66, 9.08),   # Gold-MLI collar 2
        (2.80, 9.18),
        (2.80, 9.40),
        (2.54, 9.50),
        (2.54, 10.72),
        (2.72, 10.80),  # Mid flange ring 2
        (2.72, 11.00),
        (2.52, 11.08),
        (2.52, 12.14),
        (2.62, 12.22),
        (2.62, 12.68),  # Gold-MLI collar 3
        (2.86, 12.82),  # Heavy upper containment flange
        (2.86, 13.32),
        (2.42, 13.42),
    ]
    # Add smooth ellipsoidal pressure dome (Z = 13.42..14.42 m) + relief cap (14.42..14.74 m)
    for k in range(1, 7):
        th = (math.pi * 0.44) * (k / 6.0)
        vessel_profile.append((2.42 * math.cos(th), 13.42 + 0.98 * math.sin(th)))
    vessel_profile.extend([
        (0.92, 14.36),
        (0.92, 14.56),
        (0.76, 14.66),
        (0.62, 14.74),
    ])

    def _vessel_mat(iv: int, _iu: int) -> int:
        z_mid = 0.5 * (vessel_profile[iv][1] + vessel_profile[iv + 1][1])
        if 4.46 <= z_mid <= 5.14 or 8.44 <= z_mid <= 9.10 or 12.20 <= z_mid <= 12.70:
            return 3  # Gold-MLI thermal collar band
        if (4.00 <= z_mid <= 4.44) or (5.18 <= z_mid <= 5.50) or (6.84 <= z_mid <= 7.12) or (9.14 <= z_mid <= 9.45) or (10.76 <= z_mid <= 11.04) or (12.76 <= z_mid <= 13.36):
            return 2  # Dark-armor bolted flange ring
        if z_mid >= 14.32:
            return 4  # Top relief stack cap
        if z_mid >= 13.36:
            return 0  # Bright brushed titanium pressure dome
        return 1  # Brushed mid-titanium containment cylinder

    add_lathe_z(bm, (0.0, 0.0), vessel_profile, segs=24, mat_fn=_vessel_mat, cap_start=True, cap_end=True)

    # Dark-steel clamping straps over each Gold-MLI thermal band (8 vertical straps per band)
    for zb0, zb1, rb in ((4.48, 5.12, 2.74), (8.46, 9.08, 2.72), (12.22, 12.68, 2.68)):
        for i in range(8):
            ang = math.pi / 8.0 + math.tau * i / 8.0
            rot_z = Matrix.Rotation(ang, 3, "Z")
            add_box(bm, (rb * math.cos(ang), rb * math.sin(ang), 0.5 * (zb0 + zb1)), (0.12, 0.16, zb1 - zb0 + 0.08), mat_idx=4, rot=rot_z, bevel=0.015)

    # 8 Dramatic Vertical Armored Heat-Exchanger Fins arrayed radially at 45 deg (Z = 4.10..13.20 m)
    for i in range(8):
        ang = math.pi / 8.0 + math.tau * i / 8.0
        rot_z = Matrix.Rotation(ang, 3, "Z")
        ca, sa = math.cos(ang), math.sin(ang)
        # Tapered aerospace fin blade profile in (r, z) extruded to thickness 0.30 m
        fin_rz = [
            (2.45, 4.10),
            (4.36, 4.10),
            (4.36, 5.35),
            (3.98, 5.80),
            (3.92, 9.15),
            (3.68, 9.65),
            (3.48, 12.55),
            (2.96, 13.18),
            (2.45, 13.18),
        ]
        # Build fin prism in local X-Z then rotate around Z
        v_lo = []
        v_hi = []
        for r, z in fin_rz:
            p_lo = rot_z @ Vector((r, -0.15, z))
            p_hi = rot_z @ Vector((r,  0.15, z))
            v_lo.append(bm.verts.new(p_lo))
            v_hi.append(bm.verts.new(p_hi))
        n = len(fin_rz)
        for k in range(n):
            k2 = (k + 1) % n
            f = bm.faces.new((v_lo[k], v_lo[k2], v_hi[k2], v_hi[k]))
            f.material_index = 0 if k in (1, 2, 3, 4, 5, 6) else 2
        f_l = bm.faces.new(list(reversed(v_lo)))
        f_l.material_index = 2
        f_r = bm.faces.new(v_hi)
        f_r.material_index = 2

        # Outer titanium cooling rib spline along the leading edge of each fin
        add_box_between(
            bm,
            rot_z @ Vector((4.34, 0.0, 4.20)),
            rot_z @ Vector((3.52, 0.0, 12.50)),
            width=0.14, depth=0.38, mat_idx=0, bevel=0.025,
        )
        # 3 horizontal stiffening root gusset ribs straddling each fin
        for zg, rg in ((5.55, 3.45), (9.25, 3.28), (12.10, 3.05)):
            add_box(bm, (rg * ca, rg * sa, zg), (1.10, 0.50, 0.20), mat_idx=4, rot=rot_z, bevel=0.02)

    objs.append(
        link_mesh(
            "reactor_core_vessel", bm,
            [mats["titanium_bright"], mats["titanium_mid"], mats["dark_armor"], mats["gold_mli"], mats["charcoal_steel"]],
            smooth=True, sharp_deg=35.0, uv_scale=0.40, detail=0,
        )
    )

    # 4. Twin Insulated Heavy Coolant Pipe Headers (+-X out to X = +-7.25 m) & Manifold Pedestals
    bm = bmesh.new()
    # mats: 0=titanium_mid, 1=titanium_bright, 2=dark_armor, 3=gold_mli, 4=charcoal_steel, 5=hazard_yellow
    for sx in (-1.0, 1.0):
        # Grounded armored coolant manifold bulkhead pedestal at X = +-6.45..+-7.25 m
        add_box(bm, (sx * 6.55, 0.0, 1.72), (1.40, 3.65, 2.54), mat_idx=2, bevel=0.06)
        add_box(bm, (sx * 7.12, 0.0, 1.72), (0.26, 3.20, 2.18), mat_idx=4, bevel=0.03)
        # Twin parallel insulated coolant pipes per side (Y = -1.08 and Y = +1.08 m)
        for sy in (-1.08, 1.08):
            # Upper primary coolant supply pipe exiting vessel Z = 6.25 -> sweeps out to manifold X = +-7.20
            pts_up = [
                (sx * 2.45, sy * 0.72, 6.25),
                (sx * 4.95, sy * 0.96, 6.25),
                (sx * 5.75, sy * 1.06, 5.45),
                (sx * 5.75, sy * 1.06, 2.38),
                (sx * 7.16, sy * 1.06, 2.38),
            ]
            add_smooth_pipe(
                bm, pts_up, radius=0.33, bend_r=0.58, bend_segs=4, tube_segs=10,
                mat_idx=0, flange_mat=1, sleeve_mat=3,
            )
            # Lower return coolant pipe exiting blast skirt Z = 2.65 -> X = +-7.16
            pts_lo = [
                (sx * 4.55, sy * 1.06, 1.28),
                (sx * 7.16, sy * 1.06, 1.28),
            ]
            add_smooth_pipe(
                bm, pts_lo, radius=0.28, bend_r=0.35, bend_segs=3, tube_segs=10,
                mat_idx=0, flange_mat=1, sleeve_mat=3,
            )
            # Heavy external quick-coupler flange ring facing exact X = +-7.25 m (links visually to radiator_array!)
            add_cylinder(
                bm, (sx * 7.04, sy * 1.06, 2.38), (sx * 7.25, sy * 1.06, 2.38),
                0.46, 0.44, segs=12, mat_idx=1,
            )
            add_cylinder(
                bm, (sx * 7.04, sy * 1.06, 1.28), (sx * 7.25, sy * 1.06, 1.28),
                0.40, 0.38, segs=12, mat_idx=1,
            )
            # Vertical pipe support cradle struts resting on plinth
            add_box(bm, (sx * 5.75, sy * 1.06, 1.40), (0.48, 0.56, 1.88), mat_idx=4, bevel=0.03)
            # Bolted pressure handwheel valve atop each upper elbow!
            add_valve_wheel(
                bm, Vector((sx * 5.75, sy * 1.06, 2.72)), Vector((0.0, 0.0, 1.0)),
                wheel_r=0.30, mat_body=4, mat_wheel=5,
            )
        # Cross-bridge equalizer header linking Y = -1.08 and Y = +1.08 at Z = 3.12 m
        add_cylinder(bm, (sx * 6.55, -1.15, 3.12), (sx * 6.55, 1.15, 3.12), 0.18, 0.18, segs=10, mat_idx=1)
        # Vertical flow-gauge armored housing on front (-Y) face of each manifold pedestal
        add_box(bm, (sx * 6.55, -1.86, 2.10), (0.68, 0.24, 0.96), mat_idx=4, bevel=0.025)

    objs.append(
        link_mesh(
            "reactor_coolant_headers", bm,
            [mats["titanium_mid"], mats["titanium_bright"], mats["dark_armor"], mats["gold_mli"], mats["charcoal_steel"], mats["hazard_yellow"]],
            smooth=True, sharp_deg=34.0, uv_scale=0.50, detail=0,
        )
    )

    # 5. Recessed Glowing Cyan Core-Telemetry Vertical Slits, HV Insulators, Portal Console & Twin Red Strobes (Z = 15.000 m!)
    bm = bmesh.new()
    # mats: 0=charcoal_steel, 1=cyan_led, 2=amber_led, 3=red_strobe, 4=telemetry_screen, 5=cryo_white, 6=titanium_bright
    # 8 vertical cyan core-telemetry slit channels nestled between the 8 fins (at angles 0, 45, 90, ..., 315 deg)
    for i in range(8):
        ang = math.tau * i / 8.0
        rot_z = Matrix.Rotation(ang, 3, "Z")
        ca, sa = math.cos(ang), math.sin(ang)
        # Armored channel frame hugging vessel R = 2.58 m
        add_box(bm, (2.64 * ca, 2.64 * sa, 8.70), (0.28, 0.56, 6.55), mat_idx=0, rot=rot_z, bevel=0.025)
        # 5 segmented recessed cyan flux-gauge LED slits along each channel (Z = 5.7..11.6 m)
        for ks in range(5):
            zs = 6.08 + ks * 1.30
            add_box(bm, (2.75 * ca, 2.75 * sa, zs), (0.10, 0.26, 0.96), mat_idx=1, rot=rot_z)
            # Crisp horizontal titanium divider louver bar
            add_box(bm, (2.78 * ca, 2.78 * sa, zs + 0.65), (0.14, 0.44, 0.09), mat_idx=6, rot=rot_z, bevel=0.01)

    # Twin Red Aviation / Radiation Warning Strobe Masts atop the pressure dome reaching exact Z = 15.000 m
    for sx in (-1.05, 1.05):
        add_cylinder(bm, (sx, 0.0, 14.08), (sx, 0.0, 14.74), 0.11, 0.08, segs=10, mat_idx=0)
        add_cylinder(bm, (sx, 0.0, 14.72), (sx, 0.0, 14.96), 0.13, 0.11, segs=10, mat_idx=3)
        # Exact top strobe dome lens cap at Z = 15.000 m
        add_cylinder(bm, (sx, 0.0, 14.95), (sx, 0.0, 15.000), 0.10, 0.06, segs=10, mat_idx=3)
        # 3 armored guard bars around each strobe
        for k in range(3):
            ga = math.tau * k / 3.0
            gx, gy = sx + 0.145 * math.cos(ga), 0.145 * math.sin(ga)
            add_box(bm, (gx, gy, 14.84), (0.028, 0.028, 0.26), mat_idx=6)

    # -Y Maintenance Portal Lintel Amber Strip, Vault Lock Wheel & Telemetry Diagnostic Screen
    add_box(bm, (0.0, -5.80, 3.36), (1.65, 0.08, 0.10), mat_idx=2)
    add_box(bm, (1.42, -5.70, 2.22), (0.58, 0.18, 0.72), mat_idx=0, bevel=0.02)
    add_box(bm, (1.42, -5.78, 2.26), (0.44, 0.05, 0.46), mat_idx=4)
    add_box(bm, (1.42, -5.78, 1.94), (0.38, 0.05, 0.06), mat_idx=1)
    add_valve_wheel(bm, Vector((0.28, -5.84, 2.20)), Vector((0.0, -1.0, 0.0)), wheel_r=0.22, mat_body=0, mat_wheel=6)

    # +-X Coolant Manifold Cyan Flow Status Gauges
    for sx in (-1.0, 1.0):
        add_box(bm, (sx * 6.55, -1.96, 2.22), (0.46, 0.05, 0.42), mat_idx=4)
        for kz in range(3):
            add_box(bm, (sx * 6.55, -1.96, 1.72 + kz * 0.11), (0.42, 0.05, 0.055), mat_idx=1)

    # +Y Transformer Substation Ribbed Ceramic HV Insulator Bushings & Grid Load Screen
    for ix in (-1.35, -0.45, 0.45, 1.35):
        b_prof = [(0.18, 3.55), (0.14, 3.70)]
        for kr in range(4):
            zr = 3.75 + kr * 0.24
            b_prof.extend([(0.24, zr + 0.05), (0.13, zr + 0.16)])
        b_prof.extend([(0.10, 4.82), (0.06, 4.92)])
        add_lathe_z(bm, (ix, 5.45), b_prof, segs=8, mat_idx=5)
        add_cylinder(bm, (ix, 5.45, 4.85), (ix, 4.20, 4.85), 0.055, 0.055, segs=8, mat_idx=6)
    add_box(bm, (0.0, 6.46, 3.16), (1.15, 0.14, 0.42), mat_idx=4)
    add_box(bm, (0.0, 6.46, 3.44), (2.40, 0.10, 0.09), mat_idx=2)

    objs.append(
        link_mesh(
            "reactor_telemetry_and_beacons", bm,
            [
                mats["charcoal_steel"], mats["cyan_led"], mats["amber_led"],
                mats["red_strobe"], mats["telemetry_screen"], mats["cryo_white"], mats["titanium_bright"],
            ],
            smooth=True, sharp_deg=32.0, uv_scale=0.60, detail=1,
        )
    )

    # 6. High-Detail Hex Bolts & Flange Fasteners (detail=3 -> cleanly retires at LOD3/4)
    bm = bmesh.new()
    for i in range(16):
        ang = math.tau * i / 16.0
        add_hex_bolt(bm, (2.72 * math.cos(ang), 2.72 * math.sin(ang), 13.32), r=0.065, h=0.055, mat_idx=0)
        add_hex_bolt(bm, (3.00 * math.cos(ang), 3.00 * math.sin(ang), 4.35), r=0.070, h=0.055, mat_idx=0)
    for i in range(8):
        ang = math.pi / 8.0 + math.tau * i / 8.0
        add_hex_bolt(bm, ((r_plinth - 0.72) * math.cos(ang), (r_plinth - 0.72) * math.sin(ang), 0.58), r=0.085, h=0.06, mat_idx=0)
    objs.append(link_mesh("reactor_bolts", bm, [mats["titanium_bright"]], smooth=False, detail=3))

    # Collision Wall Hulls: octagonal blast skirt + +-X coolant pedestals + -Y stair/portal + +Y substation
    wall_hulls.append((regular_poly_xy(0.0, 0.0, 5.65, 8, phase=math.pi / 8.0), 0.0, 4.30))
    wall_hulls.append((chamfered_rect_xy(1.50, 1.95, 0.20), 0.0, 3.20))  # center safety fallback
    wall_hulls.append(([(5.20, -2.05), (7.25, -2.05), (7.25, 2.05), (5.20, 2.05)], 0.0, 3.20))
    wall_hulls.append(([(-7.25, -2.05), (-5.20, -2.05), (-5.20, 2.05), (-7.25, 2.05)], 0.0, 3.20))
    wall_hulls.append(([(-1.60, -7.20), (1.60, -7.20), (1.60, -4.60), (-1.60, -4.60)], 0.0, 3.60))
    wall_hulls.append(([(-2.85, 4.60), (2.85, 4.60), (2.85, 6.65), (-2.85, 6.65)], 0.0, 3.80))

    return objs, wall_hulls


# ---------------------------------------------------------------------------
# ASSET 2: LUNAR_CARGO_GANTRY (18.0 x 12.0 x 15.5 m, <= 22,000 tris LOD0)
# 15.5 m Direction B Straddle Bridge Crane & Pressurized Cargo Staging Platform
# ---------------------------------------------------------------------------
def _add_cargo_pod(
    bm: bmesh.types.BMesh,
    center: tuple[float, float, float],
    lx: float,
    ly: float,
    lz: float,
    yaw: float,
    m_ti: int,
    m_dark: int,
    m_gold: int,
    m_amber: int,
    m_cyan: int,
    m_haz: int,
    m_scr: int,
):
    """Build a ribbed chamfered octagonal Direction B pressurized titanium cargo pod."""
    cx, cy, cz = center
    rot = Matrix.Rotation(yaw, 3, "Z")

    def xform(pt):
        return Vector((cx, cy, cz)) + rot @ Vector(pt)

    # Main chamfered octagonal cross-section extruded along local Y (-ly/2 .. +ly/2)
    hx, hz = lx * 0.5, lz * 0.5
    ch = min(hx, hz) * 0.28
    prof_xz = [
        (-hx + ch, -hz), ( hx - ch, -hz), ( hx, -hz + ch), ( hx,  hz - ch),
        ( hx - ch,  hz), (-hx + ch,  hz), (-hx,  hz - ch), (-hx, -hz + ch),
    ]
    # Build 5 longitudinal segments along local Y (end-caps, ribs, central barrel)
    y_stops = [-ly * 0.50, -ly * 0.43, -ly * 0.18, ly * 0.18, ly * 0.43, ly * 0.50]
    scales = [0.88, 1.00, 1.00, 1.00, 1.00, 0.88]
    rings = []
    for ys, sc in zip(y_stops, scales):
        rings.append([tuple(xform((px * sc, ys, pz * sc))) for px, pz in prof_xz])

    def _pod_mat(iv: int, _iu: int) -> int:
        return m_dark if iv in (0, 4) else m_ti

    add_loft(
        bm, rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_fn=_pod_mat, start_mat=m_gold, end_mat=m_gold,
    )

    # 3 raised dark-armor circumferential structural clamping ribs + corner ISO twist-lock blocks
    for ry in (-ly * 0.34, 0.0, ly * 0.34):
        rib_rings = []
        for dy in (-0.075, 0.075):
            rib_rings.append([tuple(xform((px * 1.045, ry + dy, pz * 1.045))) for px, pz in prof_xz])
        add_loft(bm, rib_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=m_dark)

    # 4 heavy corner stacking feet / twist-lock bumper pads
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                p_c = xform((sx * (hx - 0.14), sy * (ly * 0.44), sz * (hz - 0.10)))
                add_box(bm, p_c, (0.28, 0.26, 0.20), mat_idx=m_dark, rot=rot, bevel=0.02)

    # Amber latch handles & glowing cyan manifest plates on both +-X side flanks
    for sx in (-1.0, 1.0):
        # Amber recessed latch handle bar
        add_box(bm, xform((sx * (hx + 0.03), -0.45, 0.05)), (0.07, 0.42, 0.12), mat_idx=m_haz, rot=rot, bevel=0.015)
        add_box(bm, xform((sx * (hx + 0.06), -0.45, 0.05)), (0.04, 0.30, 0.055), mat_idx=m_amber, rot=rot)
        # Cyan manifest data plate
        add_box(bm, xform((sx * (hx + 0.03), 0.36, 0.14)), (0.06, 0.56, 0.38), mat_idx=m_dark, rot=rot, bevel=0.015)
        add_box(bm, xform((sx * (hx + 0.06), 0.36, 0.14)), (0.03, 0.44, 0.24), mat_idx=m_scr, rot=rot)
        add_box(bm, xform((sx * (hx + 0.06), 0.36, -0.05)), (0.03, 0.42, 0.05), mat_idx=m_cyan, rot=rot)


def build_lunar_cargo_gantry(mats: dict[str, bpy.types.Material]) -> tuple[list[bpy.types.Object], list[tuple]]:
    objs: list[bpy.types.Object] = []
    wall_hulls: list[tuple] = []

    # 1. Grounded Bolted Cargo Staging Pad & Apron Plinth (18.0 x 12.0 m, Z = 0.000..0.26 m)
    # Clear 7.20 m rover drive-through aisle: X in [-3.6, +3.6], Y in [-6.0, +6.0]!
    bm = bmesh.new()
    # mats: 0=lunar_plinth, 1=dark_armor, 2=titanium_mid, 3=hazard_yellow, 4=amber_led, 5=charcoal_steel
    pad_poly = chamfered_rect_xy(9.00, 6.00, 0.65)
    pad_top = chamfered_rect_xy(8.88, 5.88, 0.62)
    pad_rings = [
        [(x, y, 0.000) for x, y in pad_poly],
        [(x, y, 0.180) for x, y in pad_poly],
        [(x, y, 0.260) for x, y in pad_top],
    ]
    add_loft(
        bm, pad_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_idx=1, start_mat=0, end_mat=0,
    )

    # Embedded heavy steel crane rail tracks along X = +-8.20 m
    for sx in (-8.20, 8.20):
        add_box(bm, (sx, 0.0, 0.28), (0.68, 10.90, 0.10), mat_idx=5, bevel=0.015)
        add_box(bm, (sx, 0.0, 0.34), (0.24, 10.75, 0.08), mat_idx=2, bevel=0.01)

    # Raised bolted steel cargo staging pallet decks flanking the 7.20 m drive-through aisle
    # West bay: X in [-7.15, -3.95]; East bay: X in [+3.95, +7.15] -> clear aisle width = 7.90 m (> 6.5 m!)
    for sx in (-5.55, 5.55):
        add_box(bm, (sx, 0.0, 0.38), (3.16, 9.50, 0.26), mat_idx=1, bevel=0.03)
        add_box(bm, (sx, 0.0, 0.50), (2.94, 9.20, 0.05), mat_idx=2, bevel=0.01)

    # Crisp drive-through lane guide curbs & flush amber/hazard lane strips flanking X = +-3.65 m
    for sx in (-3.68, 3.68):
        for ky in range(-4, 5):
            y_pos = ky * 1.18
            m_st = 3 if (ky % 2 == 0) else 5
            add_box(bm, (sx, y_pos, 0.275), (0.20, 0.96, 0.04), mat_idx=m_st, bevel=0.008)
        # Recessed continuous glowing amber guide lines right along the aisle threshold
        add_box(bm, (sx * 0.96, 0.0, 0.27), (0.07, 10.40, 0.035), mat_idx=4)

    # Entry/exit threshold chevrons at Y = +-5.55 m inside the drive-through corridor
    for sy in (-5.55, 5.55):
        for kx in range(-3, 4):
            add_box(bm, (kx * 0.96, sy, 0.27), (0.62, 0.24, 0.035), mat_idx=3 if kx % 2 == 0 else 5)

    objs.append(
        link_mesh(
            "gantry_foundation_pad", bm,
            [mats["lunar_plinth"], mats["dark_armor"], mats["titanium_mid"], mats["hazard_yellow"], mats["amber_led"], mats["charcoal_steel"]],
            smooth=True, sharp_deg=32.0, uv_scale=0.35, detail=0,
        )
    )

    # 2. Heavy Chamfered A-Frame Dark-Steel Portal Legs & Diagonal Box Trusses (X = +-8.20 m, Z = 0.24..14.0 m)
    bm = bmesh.new()
    # mats: 0=dark_armor, 1=charcoal_steel, 2=titanium_mid, 3=sintered_regolith, 4=hazard_yellow, 5=amber_led
    for sx in (-1.0, 1.0):
        lx = sx * 8.20
        # Sintered-regolith heavy ballast counterweight block between each pair of leg shoes
        add_box(bm, (lx, 0.0, 1.08), (1.18, 4.65, 1.62), mat_idx=3, bevel=0.08)
        add_box(bm, (lx, 0.0, 1.92), (1.28, 4.82, 0.20), mat_idx=0, bevel=0.03)

        # Twin A-frame chamfered main portal legs sweeping from Y = +-4.72 (Z=0.32) -> Y = +-1.75 (Z=13.90)
        for sy in (-1.0, 1.0):
            # Heavy bolted shoe pedestal + yellow/black safety bumper jacket
            add_box(bm, (lx, sy * 4.72, 0.96), (1.36, 1.48, 1.38), mat_idx=1, bevel=0.05)
            for iz in range(4):
                add_box(
                    bm, (lx, sy * 4.72, 0.56 + iz * 0.30), (1.42, 1.54, 0.24),
                    mat_idx=4 if iz % 2 == 0 else 1, bevel=0.02,
                )
            # Sweeping main A-frame leg column (watertight chamfered box beam)
            p_bot = Vector((lx, sy * 4.65, 1.55))
            p_top = Vector((lx, sy * 1.72, 13.95))
            add_box_between(bm, p_bot, p_top, width=0.82, depth=0.92, mat_idx=0, bevel=0.06, up_hint=(1.0, 0.0, 0.0))
            # Outer machined titanium spine flange rib
            add_box_between(
                bm, p_bot + Vector((sx * 0.38, 0.0, 0.15)), p_top + Vector((sx * 0.38, 0.0, -0.25)),
                width=0.18, depth=0.34, mat_idx=2, bevel=0.02, up_hint=(1.0, 0.0, 0.0),
            )
            # Glowing vertical amber safety strip running down inner & outer chamfered leg flanges!
            add_box_between(
                bm, p_bot + Vector((-sx * 0.44, 0.0, 0.45)), p_top + Vector((-sx * 0.44, 0.0, -0.85)),
                width=0.07, depth=0.14, mat_idx=5, up_hint=(1.0, 0.0, 0.0),
            )
            add_box_between(
                bm, p_bot + Vector((sx * 0.46, 0.0, 0.45)), p_top + Vector((sx * 0.46, 0.0, -0.85)),
                width=0.06, depth=0.12, mat_idx=5, up_hint=(1.0, 0.0, 0.0),
            )

        # Horizontal cross-girts & diagonal solid box trusses bracing the A-frame legs (3 vertical bays!)
        bay_zs = [2.10, 5.85, 9.65, 13.35]
        def _leg_y(z: float) -> float:
            t = (z - 1.55) / (13.95 - 1.55)
            return 4.65 * (1.0 - t) + 1.72 * t

        for zb in bay_zs[1:]:
            yb = _leg_y(zb)
            add_box(bm, (lx, 0.0, zb), (0.64, yb * 2.02, 0.48), mat_idx=1, bevel=0.035)
            # Bolted splice gusset collars where cross-girt meets both legs
            for sy in (-1.0, 1.0):
                add_box(bm, (lx, sy * yb, zb), (0.98, 1.12, 0.68), mat_idx=2, bevel=0.04)

        # Crisp diagonal box-truss X-braces between each cross-girt bay (ZERO wire!)
        for k in range(len(bay_zs) - 1):
            z0, z1 = bay_zs[k], bay_zs[k + 1]
            y0, y1 = _leg_y(z0) * 0.96, _leg_y(z1) * 0.96
            add_box_between(bm, (lx, -y0, z0), (lx,  y1, z1), width=0.28, depth=0.28, mat_idx=0, bevel=0.025, up_hint=(1.0, 0.0, 0.0))
            add_box_between(bm, (lx,  y0, z0), (lx, -y1, z1), width=0.28, depth=0.28, mat_idx=0, bevel=0.025, up_hint=(1.0, 0.0, 0.0))

        # Upper portal saddle cap box supporting the twin overhead bridge girders
        add_box(bm, (lx, 0.0, 13.72), (1.36, 4.45, 0.68), mat_idx=1, bevel=0.05)

        # Heavy knee diagonal braces tying the A-frame legs inward to the overhead bridge girders!
        for sy in (-1.45, 1.45):
            add_box_between(
                bm, (lx, sy, 10.65), (sx * 5.85, sy, 13.85),
                width=0.42, depth=0.42, mat_idx=0, bevel=0.03,
            )

    objs.append(
        link_mesh(
            "gantry_aframe_legs", bm,
            [mats["dark_armor"], mats["charcoal_steel"], mats["titanium_mid"], mats["sintered_regolith"], mats["hazard_yellow"], mats["amber_led"]],
            smooth=True, sharp_deg=34.0, uv_scale=0.38, detail=0,
        )
    )

    # 3. Overhead Yellow/Gunmetal Bridge Girders, Sliding Hoist Trolley, Spreader Bar & Bay Floodlights (Z = 10.5..15.500 m)
    bm = bmesh.new()
    # mats: 0=dark_armor, 1=hazard_yellow, 2=titanium_bright, 3=charcoal_steel, 4=gold_mli, 5=amber_led, 6=cyan_led, 7=red_strobe, 8=bay_floodlight
    # Twin parallel main bridge box girders spanning exact X = -9.00..+9.00 m at Y = +-1.45 m
    for sy in (-1.45, 1.45):
        # Main dark-armor box girder web & flanges (Z = 13.85..15.10 m)
        add_box(bm, (0.0, sy, 14.48), (18.00, 0.72, 1.24), mat_idx=0, bevel=0.05)
        # Signature recessed high-visibility hazard-yellow safety fascia stripe along outer & inner faces!
        add_box(bm, (0.0, sy + (0.37 if sy > 0 else -0.37), 14.48), (17.20, 0.08, 0.52), mat_idx=1, bevel=0.015)
        add_box(bm, (0.0, sy - (0.37 if sy > 0 else -0.37), 14.48), (16.40, 0.06, 0.44), mat_idx=1, bevel=0.015)
        # Top trolley rail bar (Z = 15.10..15.26 m)
        add_box(bm, (0.0, sy, 15.18), (17.60, 0.24, 0.16), mat_idx=2, bevel=0.015)
        # Vertical web stiffener ribs every 2.0 m along girder span
        for ix in range(-4, 5):
            add_box(bm, (ix * 2.0, sy, 14.48), (0.18, 0.86, 1.18), mat_idx=3, bevel=0.02)
        # Cantilever end-buffer bumpers + corner red aviation warning beacons reaching exact Z = 15.500 m!
        for sx in (-8.84, 8.84):
            add_box(bm, (sx, sy, 14.48), (0.32, 0.84, 1.05), mat_idx=1, bevel=0.03)
            add_cylinder(bm, (sx, sy, 15.10), (sx, sy, 15.36), 0.11, 0.09, segs=10, mat_idx=3)
            add_cylinder(bm, (sx, sy, 15.35), (sx, sy, 15.500), 0.10, 0.07, segs=10, mat_idx=7)

    # Cross-tie bridge diaphragms connecting the twin girders at ends and mid-points
    for xt in (-8.20, -4.40, 4.40, 8.20):
        add_box(bm, (xt, 0.0, 14.46), (0.52, 2.25, 0.92), mat_idx=3, bevel=0.03)

    # 6 Downward-Angled Overhead Bay Floodlight Pods under the twin girders (Z = 13.72 m)
    for xf in (-5.20, 0.0, 5.20):
        for sy in (-1.45, 1.45):
            add_box(bm, (xf, sy, 13.76), (1.10, 0.48, 0.22), mat_idx=3, bevel=0.025)
            add_box(bm, (xf, sy, 13.64), (0.92, 0.34, 0.06), mat_idx=8)

    # Sliding Hoist Trolley Carriage positioned at X = +1.15 m for dynamic lived-in realism
    tx = 1.15
    add_box(bm, (tx, 0.0, 14.88), (2.75, 3.25, 0.44), mat_idx=0, bevel=0.04)
    # 4 flanged trolley bogie wheel housings riding the top rails
    for dx in (-1.08, 1.08):
        for dy in (-1.45, 1.45):
            add_box(bm, (tx + dx, dy, 15.18), (0.58, 0.42, 0.34), mat_idx=3, bevel=0.03)
            add_cylinder(bm, (tx + dx, dy - 0.18, 15.22), (tx + dx, dy + 0.18, 15.22), 0.16, 0.16, segs=12, mat_idx=2)
    # Twin horizontal hoist winch drums + Gold-MLI thermal electric drive motor shrouds
    for dy in (-0.68, 0.68):
        add_cylinder(bm, (tx - 0.85, dy, 15.16), (tx + 0.85, dy, 15.16), 0.34, 0.34, segs=16, mat_idx=2)
        add_cylinder(bm, (tx - 1.22, dy, 15.16), (tx - 0.86, dy, 15.16), 0.30, 0.30, segs=12, mat_idx=4)
        add_cylinder(bm, (tx + 0.86, dy, 15.16), (tx + 1.22, dy, 15.16), 0.30, 0.30, segs=12, mat_idx=4)
    # Trolley amber safety beacon bar
    add_box(bm, (tx, -1.66, 14.88), (1.85, 0.08, 0.12), mat_idx=5)
    add_box(bm, (tx,  1.66, 14.88), (1.85, 0.08, 0.12), mat_idx=5)

    # 4 Crisp Solid Rigid Telescoping Titanium Hydraulic Hoist Columns (ZERO wire/hanging cables!)
    # Suspends the armored cargo spreader bar at Z = 10.65..11.42 m (huge 10.6 m rover clearance!)
    for dx in (-1.05, 1.05):
        for dy in (-0.82, 0.82):
            # Upper thick guide sleeve (Z = 14.70..12.80) + lower machined chrome/titanium piston rod (Z = 12.80..11.20)
            add_cylinder(bm, (tx + dx, dy, 14.72), (tx + dx, dy, 12.85), 0.105, 0.105, segs=10, mat_idx=3)
            add_cylinder(bm, (tx + dx, dy, 12.90), (tx + dx, dy, 11.28), 0.072, 0.072, segs=10, mat_idx=2)
            # Collar seal ring
            add_cylinder(bm, (tx + dx, dy, 12.80), (tx + dx, dy, 12.96), 0.135, 0.135, segs=10, mat_idx=4)

    # Armored Launch-Cargo Spreader Bar Frame (Z = 10.62..11.34 m)
    add_box(bm, (tx, 0.0, 11.12), (3.10, 2.15, 0.42), mat_idx=0, bevel=0.04)
    add_box(bm, (tx, 0.0, 11.12), (2.82, 2.22, 0.16), mat_idx=1, bevel=0.015)
    # 4 corner yellow twist-lock grapple jaws + cyan laser alignment emitter bars
    for dx in (-1.38, 1.38):
        for dy in (-0.94, 0.94):
            add_box(bm, (tx + dx, dy, 10.80), (0.34, 0.34, 0.42), mat_idx=1, bevel=0.025)
            add_box(bm, (tx + dx, dy, 10.60), (0.16, 0.16, 0.10), mat_idx=6)
    add_box(bm, (tx, -1.10, 11.12), (1.90, 0.06, 0.08), mat_idx=5)
    add_box(bm, (tx,  1.10, 11.12), (1.90, 0.06, 0.08), mat_idx=5)

    objs.append(
        link_mesh(
            "gantry_bridge_and_hoist", bm,
            [
                mats["dark_armor"], mats["hazard_yellow"], mats["titanium_bright"],
                mats["charcoal_steel"], mats["gold_mli"], mats["amber_led"],
                mats["cyan_led"], mats["red_strobe"], mats["bay_floodlight"],
            ],
            smooth=True, sharp_deg=34.0, uv_scale=0.40, detail=0,
        )
    )

    # 4. Pressurized Direction B Cargo Pods, Cryo Gas Bottle Racks & Ground Telemetry Kiosk (Z = 0.50..4.50 m)
    bm = bmesh.new()
    # mats: 0=titanium_mid, 1=dark_armor, 2=gold_mli, 3=amber_led, 4=cyan_led, 5=hazard_yellow, 6=telemetry_screen, 7=cryo_white, 8=titanium_bright
    # West Staging Bay (X = -5.55 m): 3 Pressurized Cargo Pods (2 stacked on -Y with interlocking twist-lock seat, 1 on +Y)
    _add_cargo_pod(bm, (-5.55, -2.25, 1.40), 2.15, 3.10, 1.78, 0.0, 0, 1, 2, 3, 4, 5, 6)
    _add_cargo_pod(bm, (-5.55, -2.25, 3.165), 2.15, 3.10, 1.78, 0.0, 0, 1, 2, 3, 4, 5, 6)
    _add_cargo_pod(bm, (-5.55,  2.35, 1.40), 2.15, 3.10, 1.78, 0.0, 0, 1, 2, 3, 4, 5, 6)

    # East Staging Bay (X = +5.55 m): 1 Large Pressurized Cargo Pod (+Y) + 2 Modular Cryo Gas Bottle Racks (-Y)
    _add_cargo_pod(bm, (5.55, 2.35, 1.40), 2.15, 3.10, 1.78, 0.0, 0, 1, 2, 3, 4, 5, 6)

    # 2 Modular Cryo Gas Bottle Racks at (X = +5.55, Y = -1.20 and Y = -3.45)
    for ry in (-1.20, -3.45):
        # Heavy bolted steel rack base & top cage manifold frame
        add_box(bm, (5.55, ry, 0.66), (2.30, 1.70, 0.28), mat_idx=1, bevel=0.025)
        add_box(bm, (5.55, ry, 2.66), (2.26, 1.66, 0.16), mat_idx=1, bevel=0.02)
        # 4 corner steel cage posts + mid retention bar
        for dx in (-1.04, 1.04):
            for dy in (-0.74, 0.74):
                add_box(bm, (5.55 + dx, ry + dy, 1.68), (0.14, 0.14, 1.98), mat_idx=1, bevel=0.015)
        for dy in (-0.74, 0.74):
            add_box(bm, (5.55, ry + dy, 1.72), (2.14, 0.09, 0.12), mat_idx=5, bevel=0.01)
        # 6 Vertical Pressurized Cryo Cylinders (3x2 grid) with rounded dome caps & gold-MLI valve collars
        for gx in (-0.64, 0.0, 0.64):
            for gy in (-0.36, 0.36):
                cx_b, cy_b = 5.55 + gx, ry + gy
                cyl_prof = [
                    (0.24, 0.80), (0.24, 2.18), (0.21, 2.32), (0.14, 2.44),
                    (0.08, 2.48), (0.08, 2.60), (0.05, 2.62),
                ]
                add_lathe_z(
                    bm, (cx_b, cy_b), cyl_prof, segs=12,
                    mat_fn=lambda iv, _iu: 2 if iv >= 3 else (7 if (gx == 0.0) else 8),
                )
        # Side manifold pressure gauge panel facing the central aisle (-X side of East bay)
        add_box(bm, (4.42, ry, 1.72), (0.12, 0.62, 0.42), mat_idx=1, bevel=0.015)
        add_box(bm, (4.35, ry, 1.76), (0.04, 0.44, 0.22), mat_idx=6)
        add_box(bm, (4.35, ry, 1.58), (0.04, 0.40, 0.05), mat_idx=4)
        add_valve_wheel(bm, Vector((4.40, ry + 0.46, 1.72)), Vector((-1.0, 0.0, 0.0)), wheel_r=0.14, mat_body=1, mat_wheel=5)

    # Grounded Crane-Ops Telemetry Kiosk tucked beside West-South A-frame leg (X = -7.20, Y = -5.15)
    add_box(bm, (-7.18, -5.05, 1.05), (0.76, 0.56, 1.56), mat_idx=1, bevel=0.03)
    add_box(bm, (-7.18, -5.33, 1.32), (0.58, 0.06, 0.52), mat_idx=6)
    add_box(bm, (-7.18, -5.33, 0.94), (0.52, 0.06, 0.07), mat_idx=4)
    add_box(bm, (-7.18, -5.05, 1.88), (0.48, 0.36, 0.14), mat_idx=3)

    objs.append(
        link_mesh(
            "gantry_cargo_and_cryo", bm,
            [
                mats["titanium_mid"], mats["dark_armor"], mats["gold_mli"],
                mats["amber_led"], mats["cyan_led"], mats["hazard_yellow"],
                mats["telemetry_screen"], mats["cryo_white"], mats["titanium_bright"],
            ],
            smooth=True, sharp_deg=34.0, uv_scale=0.50, detail=0,
        )
    )

    # 5. Anchor Bolts & Splice Fasteners (detail=3)
    bm = bmesh.new()
    for sx in (-8.20, 8.20):
        for sy in (-4.72, 4.72):
            for dx in (-0.54, 0.54):
                for dy in (-0.58, 0.58):
                    add_hex_bolt(bm, (sx + dx, sy + dy, 0.27), r=0.075, h=0.06, mat_idx=0)
    objs.append(link_mesh("gantry_bolts", bm, [mats["titanium_bright"]], smooth=False, detail=3))

    # Collision Wall Hulls: West & East leg + cargo staging zones blocked; central 7.20 m rover aisle 100% OPEN!
    wall_hulls.append(([(-8.95, -5.55), (-3.85, -5.55), (-3.85, 5.55), (-8.95, 5.55)], 0.0, 4.40))
    wall_hulls.append(([( 3.85, -5.55), ( 8.95, -5.55), ( 8.95, 5.55), ( 3.85, 5.55)], 0.0, 4.40))

    return objs, wall_hulls


# ---------------------------------------------------------------------------
# ASSET 3: LUNAR_ROVER (6.8 x 3.2 x 3.0 m, lo[2]=0.000, <= 16,000 tris LOD0)
# Hero 6-Wheel Pressurized Lunar Exploration & Crew Transport Rover
# ---------------------------------------------------------------------------
def build_lunar_rover(mats: dict[str, bpy.types.Material]) -> tuple[list[bpy.types.Object], list[tuple]]:
    objs: list[bpy.types.Object] = []
    wall_hulls: list[tuple] = []

    # 1. Six Articulated Lunar Mesh-Ribbed Wheels Sitting Flush on Z = 0.000 m
    # Centers: X in (+2.10, +0.05, -2.05), Y = +-1.36 m, Z = 0.560 m, outer tire radius = 0.560 m, width = 0.48 m -> Y max = +-1.600 m!
    bm = bmesh.new()
    # mats: 0=rover_tire_mesh, 1=titanium_mid, 2=titanium_bright, 3=dark_armor, 4=gold_mli
    wheel_r = 0.560
    wheel_w = 0.480
    wheel_xs = (2.10, 0.05, -2.05)
    wheel_ys = (-1.360, 1.360)

    for wx in wheel_xs:
        for wy in wheel_ys:
            side = 1.0 if wy > 0 else -1.0
            hw = wheel_w * 0.5
            # Smooth contoured toroidal aerospace tire & recessed deep-dish rim lathe profile along Y
            # Inner flank -> tire tread crown (r = 0.560 exactly -> bottom vertex hits exact Z = 0.000!) -> outer hub recess
            prof_ry = [
                (0.14, wy - side * (hw * 0.88)),
                (0.36, wy - side * (hw * 0.92)),
                (0.49, wy - side * (hw * 0.96)),
                (wheel_r * 0.975, wy - side * (hw * 0.84)),
                (wheel_r,         wy - side * (hw * 0.45)),
                (wheel_r,         wy + side * (hw * 0.45)),
                (wheel_r * 0.975, wy + side * (hw * 0.84)),
                (0.49, wy + side * (hw * 0.96)),
                (0.38, wy + side * (hw * 0.92)),
                (0.34, wy + side * (hw * 0.52)),  # Deep-dish rim well
                (0.18, wy + side * (hw * 0.58)),  # Gold-MLI hub motor ring
                (0.16, wy + side * (hw * 0.90)),  # Bright planetary hub cap
                (0.10, wy + side * (hw * 0.98)),
            ]

            def _wheel_mat(iv: int, _iu: int) -> int:
                if 2 <= iv <= 7:
                    return 0  # Lunar mesh tire tread & sidewall
                if iv in (8, 9):
                    return 1  # Recessed titanium rim drum
                if iv == 10:
                    return 4  # Gold-MLI thermal hub collar
                if iv >= 11:
                    return 2  # Planetary hub cap
                return 3  # Inner backing plate

            # Phase = pi/20 ensures a flat bottom chord is strictly >= 0, wait: let's set phase = 0.0 so angle 3*pi/2 (-pi/2)
            # hits exact (wx, wy, 0.560 - 0.560 = 0.000)! With 20 segs, i=15 has sin(3*pi/2) = -1.0 EXACTLY!
            add_lathe_y(bm, (wx, wheel_r), prof_ry, segs=20, mat_fn=_wheel_mat, cap_start=True, cap_end=True, phase=0.0)

            # 10 Lunar Traction Mesh-Rib Cleats around tire circumference (strictly inside R <= 0.556 m so lo[2] == 0.00000!)
            for ic in range(10):
                ang = (ic + 0.5) * (math.tau / 10.0)
                ca, sa = math.cos(ang), math.sin(ang)
                r_c = wheel_r - 0.020
                cx_t = wx + r_c * ca
                cz_t = wheel_r + r_c * sa
                rot_y = Matrix.Rotation(-ang, 3, "Y")
                add_box(bm, (cx_t, wy, cz_t), (0.024, wheel_w * 0.78, 0.044), mat_idx=3, rot=rot_y, bevel=0.006)

            # 5 Beveled Aerospace Rim Spokes inside the outer wheel well
            for ks in range(5):
                sa_ang = math.tau * ks / 5.0
                p_in = Vector((wx + 0.14 * math.cos(sa_ang), wy + side * (hw * 0.76), wheel_r + 0.14 * math.sin(sa_ang)))
                p_out = Vector((wx + 0.36 * math.cos(sa_ang), wy + side * (hw * 0.80), wheel_r + 0.36 * math.sin(sa_ang)))
                add_box_between(bm, p_in, p_out, width=0.065, depth=0.055, mat_idx=2, bevel=0.008, up_hint=(0.0, 1.0, 0.0))

    objs.append(
        link_mesh(
            "rover_wheels_apron", bm,
            [mats["rover_tire_mesh"], mats["titanium_mid"], mats["titanium_bright"], mats["dark_armor"], mats["gold_mli"]],
            smooth=True, sharp_deg=36.0, uv_scale=1.2, detail=0,
        )
    )

    # 2. Heavy Armored Chassis Frame, Rocker-Bogie Suspension Struts & Wheel Fenders (Z = 0.44..1.32 m)
    bm = bmesh.new()
    # mats: 0=dark_armor, 1=charcoal_steel, 2=titanium_bright, 3=hazard_yellow, 4=amber_led
    # Central armored backbone skid hull & battery belly tray
    add_box(bm, (0.05, 0.0, 0.72), (5.55, 1.66, 0.38), mat_idx=1, bevel=0.06)
    add_box(bm, (0.05, 0.0, 0.54), (4.65, 1.32, 0.18), mat_idx=0, bevel=0.04)

    # Front Heavy Armored Bumper Guard (+X up to X = +3.400 m) & Rear Recovery Bumper (-X to -3.38 m)
    add_box(bm, (3.22, 0.0, 0.82), (0.36, 2.24, 0.28), mat_idx=0, bevel=0.045)
    add_box(bm, (3.34, 0.0, 0.80), (0.12, 1.82, 0.14), mat_idx=3, bevel=0.015)
    for sy in (-0.64, 0.64):
        # Front recovery tow shackles
        add_box(bm, (3.34, sy, 0.72), (0.12, 0.14, 0.18), mat_idx=3, bevel=0.015)
    # Rear bumper & fold-down EVA boarding step plate (cleanly within X >= -3.400 m!)
    add_box(bm, (-3.10, 0.0, 0.76), (0.36, 2.08, 0.24), mat_idx=1, bevel=0.04)
    add_box(bm, (-3.26, 0.0, 0.58), (0.26, 1.18, 0.08), mat_idx=2, bevel=0.015)

    # Articulated Rocker-Bogie Suspension Struts, Hydraulic Dampers & Steering Knuckles (both Y flanks)
    for sy in (-1.0, 1.0):
        y_knuckle = sy * 1.06
        y_frame = sy * 0.84
        # Axle steering knuckle housings on all 3 wheels
        for wx in wheel_xs:
            add_cylinder(bm, (wx, sy * 0.96, 0.56), (wx, sy * 1.18, 0.56), 0.13, 0.11, segs=10, mat_idx=1)
            add_box(bm, (wx, y_knuckle, 0.74), (0.22, 0.18, 0.34), mat_idx=0, bevel=0.025)
            # Machined vertical titanium hydraulic shock damper coil-over
            add_cylinder(bm, (wx, sy * 0.94, 0.62), (wx, sy * 0.86, 1.02), 0.052, 0.052, segs=8, mat_idx=2)
            add_cylinder(bm, (wx, sy * 0.91, 0.72), (wx, sy * 0.88, 0.92), 0.078, 0.078, segs=8, mat_idx=3)

        # Differential main rocker arm: front wheel (+2.10) -> main chassis pivot (+0.95, Z=0.92) -> bogie pivot (-1.00, Z=0.86)
        p_wf = Vector((2.10, y_knuckle, 0.68))
        p_piv = Vector((0.95, y_frame + sy * 0.10, 0.92))
        p_bog = Vector((-1.00, y_frame + sy * 0.14, 0.84))
        p_wm = Vector((0.05, y_knuckle, 0.66))
        p_wr = Vector((-2.05, y_knuckle, 0.66))

        add_box_between(bm, p_wf, p_piv, width=0.13, depth=0.14, mat_idx=0, bevel=0.018)
        add_box_between(bm, p_piv, p_bog, width=0.14, depth=0.15, mat_idx=0, bevel=0.018)
        add_box_between(bm, p_bog, p_wm, width=0.12, depth=0.13, mat_idx=2, bevel=0.015)
        add_box_between(bm, p_bog, p_wr, width=0.12, depth=0.13, mat_idx=2, bevel=0.015)
        # Pivot boss drums
        add_cylinder(bm, (0.95, sy * 0.78, 0.92), (0.95, sy * 1.05, 0.92), 0.14, 0.14, segs=12, mat_idx=2)
        add_cylinder(bm, (-1.00, sy * 0.86, 0.84), (-1.00, sy * 1.12, 0.84), 0.12, 0.12, segs=12, mat_idx=1)

        # Sleek Faceted Armored Wheel Fenders arching over all 6 wheels + Amber Side Marker Strips (strictly within +-1.600 m!)
        for wx in wheel_xs:
            # 3-segment faceted mudguard arch over each wheel
            add_box(bm, (wx, sy * 1.32, 1.24), (0.86, 0.50, 0.085), mat_idx=0, bevel=0.018)
            add_box(bm, (wx + 0.50, sy * 1.32, 1.10), (0.36, 0.48, 0.08), mat_idx=0, rot=Matrix.Rotation(math.radians(36.0), 3, "Y"), bevel=0.015)
            add_box(bm, (wx - 0.50, sy * 1.32, 1.10), (0.36, 0.48, 0.08), mat_idx=0, rot=Matrix.Rotation(math.radians(-36.0), 3, "Y"), bevel=0.015)
            # Fender side amber marker strip facing outward +-Y
            add_box(bm, (wx, sy * 1.572, 1.24), (0.52, 0.032, 0.055), mat_idx=4)

    objs.append(
        link_mesh(
            "rover_chassis_suspension", bm,
            [mats["dark_armor"], mats["charcoal_steel"], mats["titanium_bright"], mats["hazard_yellow"], mats["amber_led"]],
            smooth=True, sharp_deg=34.0, uv_scale=0.80, detail=0,
        )
    )

    # 3. Faceted Armored Direction B Titanium Pressurized Cabin, Gold-MLI Aft Battery & Rear EVA Hatch
    # Cabin spans X = -2.85..+3.18 m, Y = -1.10..+1.10 m, Z = 0.90..2.38 m
    # Forward cockpit bay X = +1.05..+3.10 m is framed cleanly so planar arch_glass canopy reveals seats & cyan dashboard!
    bm = bmesh.new()
    # mats: 0=titanium_mid, 1=dark_armor, 2=charcoal_steel, 3=titanium_bright, 4=gold_mli, 5=hazard_yellow
    # A. Solid Aft Pressurized Crew Compartment (X = -2.65..+1.12 m, faceted chamfered aerospace hull profile!)
    hull_stations = [
        (-2.65, 0.88, 1.00, 2.26),
        (-2.45, 1.04, 0.94, 2.38),
        (-1.10, 1.12, 0.90, 2.40),
        ( 0.45, 1.12, 0.90, 2.40),
        ( 1.12, 1.08, 0.92, 2.36),
    ]
    hull_rings = []
    for xs, wy, z0, z1 in hull_stations:
        ch_b = 0.22
        ch_t = 0.28
        hull_rings.append([
            (xs, -wy + ch_b, z0),
            (xs,  wy - ch_b, z0),
            (xs,  wy,        z0 + ch_b),
            (xs,  wy,        z1 - ch_t),
            (xs,  wy - ch_t, z1),
            (xs, -wy + ch_t, z1),
            (xs, -wy,        z1 - ch_t),
            (xs, -wy,        z0 + ch_b),
        ])
    add_loft(
        bm, hull_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_fn=lambda iv, iu: 1 if iu in (0, 2, 6) else 0, start_mat=1, end_mat=1,
    )

    # External bolted structural hull frame ribs wrapping the aft pressurized cabin
    for xr in (-2.05, -0.95, 0.15, 1.06):
        rib_r = []
        for dx in (-0.085, 0.085):
            wy, z0, z1 = 1.155, 0.89, 2.435
            rib_r.append([
                (xr + dx, -wy + 0.22, z0), (xr + dx,  wy - 0.22, z0),
                (xr + dx,  wy,        z0 + 0.22), (xr + dx,  wy,        z1 - 0.28),
                (xr + dx,  wy - 0.28, z1), (xr + dx, -wy + 0.28, z1),
                (xr + dx, -wy,        z1 - 0.28), (xr + dx, -wy,        z0 + 0.22),
            ])
        add_loft(bm, rib_r, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=1)

    # B. Forward Cockpit Lower Nose Prow & Armored Sill Tub (X = +1.05..+3.18 m, Z = 0.90..1.38 m)
    prow_stations = [
        (1.06, 1.08, 0.92, 1.38),
        (2.15, 1.06, 0.92, 1.38),
        (2.88, 0.96, 0.94, 1.35),
        (3.18, 0.76, 0.98, 1.24),
    ]
    prow_rings = []
    for xs, wy, z0, z1 in prow_stations:
        prow_rings.append([
            (xs, -wy + 0.18, z0), (xs,  wy - 0.18, z0),
            (xs,  wy,        z0 + 0.14), (xs,  wy - 0.04, z1),
            (xs, -wy + 0.04, z1), (xs, -wy,        z0 + 0.14),
        ])
    add_loft(
        bm, prow_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_fn=lambda iv, iu: 1 if iu in (0, 2, 5) else 0, start_mat=1, end_mat=1,
    )

    # C. Forward Armored Cockpit Roof Canopy Cap (X = +1.05..+2.08 m, Z = 2.22..2.38 m)
    roof_stations = [
        (1.06, 0.88, 2.24, 2.38),
        (1.96, 0.82, 2.22, 2.34),
        (2.12, 0.74, 2.18, 2.28),
    ]
    roof_rings = []
    for xs, wy, z0, z1 in roof_stations:
        roof_rings.append([
            (xs, -wy, z0), (xs, wy, z0), (xs, wy - 0.12, z1), (xs, -wy + 0.12, z1),
        ])
    add_loft(bm, roof_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=1, start_mat=1, end_mat=1)

    # D. Crisp Beveled Dark-Armor Canopy A-Pillars & Side Window Mullions framing the 3 Planar Glass Panes!
    # Exact corner anchor coordinates shared with the 3 planar arch_glass quads:
    # Front windshield corners:
    #   bottom-L/R: (2.94, +-0.78, 1.34)   top-L/R: (2.02, +-0.74, 2.22)
    # Side cheek viewport corners:
    #   front-bot:  (2.94, +-0.78, 1.34)   front-top: (2.02, +-0.74, 2.22)
    #   rear-bot:   (1.12, +-1.04, 1.38)   rear-top:  (1.12, +-0.86, 2.24)
    for sy in (-1.0, 1.0):
        # Sloped forward A-pillar
        add_box_between(bm, (2.94, sy * 0.79, 1.33), (2.01, sy * 0.75, 2.24), width=0.11, depth=0.11, mat_idx=2, bevel=0.015)
        # Side upper roof-edge rail above cheek glass
        add_box_between(bm, (2.02, sy * 0.76, 2.24), (1.08, sy * 0.88, 2.27), width=0.12, depth=0.12, mat_idx=2, bevel=0.015)
        # Side lower sill rail below cheek glass
        add_box_between(bm, (2.94, sy * 0.80, 1.34), (1.08, sy * 1.05, 1.38), width=0.12, depth=0.12, mat_idx=2, bevel=0.015)
        # Rear cockpit B-pillar
        add_box_between(bm, (1.10, sy * 1.05, 1.36), (1.10, sy * 0.88, 2.28), width=0.14, depth=0.14, mat_idx=1, bevel=0.02)
    # Front brow header beam & lower windshield cowl sill
    add_box(bm, (2.02, 0.0, 2.24), (0.14, 1.56, 0.11), mat_idx=2, bevel=0.015)
    add_box(bm, (2.94, 0.0, 1.34), (0.14, 1.62, 0.11), mat_idx=2, bevel=0.015)
    # Slim center nose wiper/frame divider strut outside the cockpit
    add_box_between(bm, (2.96, 0.0, 1.34), (2.04, 0.0, 2.24), width=0.045, depth=0.055, mat_idx=2, bevel=0.008)

    # E. Gold-MLI Thermal Foil Aft Battery & Fuel-Cell Packs flanking the rear hull (X = -3.05..-2.18 m)
    for sy in (-1.0, 1.0):
        # Gold-MLI armored cassette blocks on rear flanks
        add_box(bm, (-2.64, sy * 0.84, 1.64), (0.84, 0.42, 0.94), mat_idx=4, bevel=0.04)
        # Dark-steel thermal retention frame straps over the gold-MLI pack
        for kz in (-0.32, 0.0, 0.32):
            add_box(bm, (-2.64, sy * 0.86, 1.64 + kz), (0.88, 0.44, 0.08), mat_idx=2, bevel=0.01)
        # Side shoulder Gold-MLI thermal blanket pockets along mid-cabin flank
        add_box(bm, (-0.42, sy * 1.13, 1.88), (1.02, 0.08, 0.46), mat_idx=4, bevel=0.018)
        # Side radiator cooling louver ribs aft of the shoulder MLI
        for kl in range(5):
            add_box(bm, (-1.68 + kl * 0.14, sy * 1.14, 1.72), (0.045, 0.08, 0.56), mat_idx=3, bevel=0.006)
        # Exterior EVA grab handrails along roof & side beltline
        add_cylinder(bm, (-1.85, sy * 0.96, 2.46), (0.85, sy * 0.96, 2.46), 0.026, 0.026, segs=8, mat_idx=3)
        for xr in (-1.75, -0.45, 0.78):
            add_cylinder(bm, (xr, sy * 0.94, 2.34), (xr, sy * 0.96, 2.46), 0.024, 0.024, segs=8, mat_idx=2)

    # F. Rear Pressurized EVA Airlock Docking Hatch (X = -2.55..-3.18 m + lock wheel to exact -3.400 m!)
    dock_ring_o = []
    for xs, r_d in ((-2.55, 0.68), (-2.94, 0.64), (-2.96, 0.70), (-3.10, 0.70), (-3.12, 0.58), (-3.18, 0.56)):
        dock_ring_o.append([
            (xs, r_d * math.cos(math.pi / 8.0 + math.tau * i / 8.0), 1.62 + r_d * math.sin(math.pi / 8.0 + math.tau * i / 8.0))
            for i in range(8)
        ])
    add_loft(
        bm, dock_ring_o, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_fn=lambda iv, _iu: 3 if iv in (2, 4) else 1, start_mat=2, end_mat=2,
    )
    # Hatch central pressure door plate + compact spoked locking handwheel cleanly ending at X = -3.400 m
    add_cylinder(bm, (-3.14, 0.0, 1.62), (-3.19, 0.0, 1.62), 0.42, 0.40, segs=12, mat_idx=0)
    add_valve_wheel(bm, Vector((-3.04, 0.0, 1.62)), Vector((-1.0, 0.0, 0.0)), wheel_r=0.14, mat_body=2, mat_wheel=5)

    # G. Twin Armored Front Headlight Pods & Brow Guards (+X prow)
    for sy in (-0.72, 0.72):
        add_box(bm, (3.12, sy, 1.12), (0.34, 0.38, 0.24), mat_idx=2, bevel=0.025)
        add_box(bm, (3.24, sy, 1.24), (0.20, 0.40, 0.045), mat_idx=1, bevel=0.01)

    objs.append(
        link_mesh(
            "rover_cabin_hull", bm,
            [mats["titanium_mid"], mats["dark_armor"], mats["charcoal_steel"], mats["titanium_bright"], mats["gold_mli"], mats["hazard_yellow"]],
            smooth=True, sharp_deg=34.0, uv_scale=0.65, detail=0,
        )
    )

    # 4. Modeled Cockpit Interior Visible Through Planar Arch-Glass Canopy (Low-Metallic for Bright DX12 GI!)
    # Two ergonomic crew seats + glowing cyan 3-display avionics dashboard + dual flight sticks + bright cabin liner
    bm = bmesh.new()
    # mats: 0=cockpit_interior, 1=seat_upholstery, 2=dark_armor, 3=titanium_bright, 4=telemetry_screen, 5=cyan_led, 6=amber_led
    # Bright low-metallic cockpit floor, aft bulkhead wall, side sill liners & ceiling liner
    add_box(bm, (1.92, 0.0, 1.06), (1.72, 1.72, 0.08), mat_idx=0, bevel=0.01)
    add_box(bm, (1.12, 0.0, 1.64), (0.10, 1.76, 1.16), mat_idx=0, bevel=0.015)
    add_box(bm, (1.56, 0.0, 2.20), (0.86, 1.44, 0.06), mat_idx=0, bevel=0.01)
    for sy in (-0.86, 0.86):
        add_box(bm, (1.88, sy, 1.22), (1.55, 0.08, 0.30), mat_idx=0, bevel=0.01)

    # Wrap-around sculpted avionics dashboard binnacle (X = +2.15..+2.76 m, Z = 1.24..1.58 m)
    add_box(bm, (2.46, 0.0, 1.36), (0.52, 1.46, 0.32), mat_idx=2, bevel=0.03)
    # Glare hood lip above dashboard displays
    add_box(bm, (2.52, 0.0, 1.54), (0.44, 1.42, 0.06), mat_idx=2, bevel=0.015)
    # 3 Angled Glowing Cyan Cockpit Telemetry Displays facing back & slightly up toward viewer/pilots!
    dash_rot = Matrix.Rotation(math.radians(-28.0), 3, "Y")
    for dy, dw in ((-0.44, 0.38), (0.0, 0.44), (0.44, 0.38)):
        add_box(bm, (2.22, dy, 1.42), (0.04, dw, 0.22), mat_idx=4, rot=dash_rot)
        add_box(bm, (2.20, dy, 1.29), (0.035, dw * 0.85, 0.032), mat_idx=5, rot=dash_rot)
    # Central divider console & amber master-caution annunciator strip
    add_box(bm, (1.82, 0.0, 1.22), (0.84, 0.28, 0.24), mat_idx=2, bevel=0.02)
    add_box(bm, (1.96, 0.0, 1.35), (0.28, 0.18, 0.03), mat_idx=6)

    # 2 Modeled Ergonomic Lunar Crew Seats (at Y = +-0.44 m, X = +1.48 m) + Dual Flight Control Joysticks!
    for sy in (-0.44, 0.44):
        # Titanium mounting pedestal
        add_cylinder(bm, (1.52, sy, 1.08), (1.52, sy, 1.28), 0.09, 0.08, segs=10, mat_idx=3)
        # Contoured seat cushion & side thigh bolsters
        add_box(bm, (1.58, sy, 1.31), (0.48, 0.46, 0.11), mat_idx=1, bevel=0.03)
        for by in (-0.21, 0.21):
            add_box(bm, (1.56, sy + by, 1.36), (0.42, 0.08, 0.10), mat_idx=1, bevel=0.02)
        # Reclined sculpted backrest + upper headrest + titanium spine frame
        back_rot = Matrix.Rotation(math.radians(-16.0), 3, "Y")
        add_box(bm, (1.36, sy, 1.62), (0.11, 0.46, 0.56), mat_idx=1, rot=back_rot, bevel=0.03)
        add_box(bm, (1.31, sy, 1.62), (0.05, 0.30, 0.48), mat_idx=3, rot=back_rot, bevel=0.01)
        add_box(bm, (1.28, sy, 1.97), (0.10, 0.28, 0.18), mat_idx=1, rot=back_rot, bevel=0.025)
        # Dual pilot armrests & right-hand flight stick controller
        add_box(bm, (1.64, sy + (0.22 if sy > 0 else -0.22), 1.44), (0.34, 0.07, 0.06), mat_idx=2, bevel=0.01)
        add_cylinder(bm, (1.98, sy, 1.28), (1.94, sy, 1.48), 0.024, 0.028, segs=8, mat_idx=3)
        add_box(bm, (1.94, sy, 1.50), (0.05, 0.045, 0.08), mat_idx=2, bevel=0.01)

    objs.append(
        link_mesh(
            "rover_cockpit_interior", bm,
            [
                mats["cockpit_interior"], mats["seat_upholstery"], mats["dark_armor"],
                mats["titanium_bright"], mats["telemetry_screen"], mats["cyan_led"], mats["amber_led"],
            ],
            smooth=True, sharp_deg=34.0, uv_scale=0.90, detail=1,
        )
    )

    # 5. Sleek Forward-Sloping Planar Cockpit Canopy (`arch_glass`, EXACT 0.0000 mm warp, 100% outward normals!)
    bm = bmesh.new()
    cockpit_center = Vector((1.85, 0.0, 1.65))
    # Front forward-sloping panoramic windshield (strictly coplanar quad!)
    p_fl_b = Vector((2.93,  0.76, 1.35))
    p_fr_b = Vector((2.93, -0.76, 1.35))
    p_fr_t = Vector((2.02, -0.73, 2.22))
    p_fl_t = Vector((2.02,  0.73, 2.22))
    add_planar_glass_quad(bm, p_fr_b, p_fl_b, p_fl_t, p_fr_t, cockpit_center, mat_idx=0)
    # Left (+Y) & Right (-Y) angled cheek cockpit viewports (strictly coplanar quads!)
    for sy in (-1.0, 1.0):
        q0 = Vector((2.93, sy * 0.76, 1.35))
        q1 = Vector((1.12, sy * 1.02, 1.38))
        q2 = Vector((1.12, sy * 0.86, 2.23))
        q3 = Vector((2.02, sy * 0.73, 2.22))
        add_planar_glass_quad(bm, q0, q1, q2, q3, cockpit_center, mat_idx=0)

    objs.append(
        link_mesh(
            "rover_cockpit_glass", bm, [mats["arch_glass"]],
            smooth=False, auto_uv=True, uv_scale=0.60, detail=0, is_open_glass=True,
        )
    )

    # 6. Rooftop Steerable Parabolic High-Gain Dish, Sample Mast (Z = 3.000 m!), Cargo Box & Exterior Lights
    bm = bmesh.new()
    # mats: 0=dark_armor, 1=titanium_bright, 2=titanium_mid, 3=hazard_yellow, 4=warm_headlight, 5=amber_led, 6=cyan_led, 7=red_strobe, 8=gold_mli
    # Rooftop equipment rack frame (X = -2.25..+0.85 m, Z = 2.40..2.52 m)
    for sy in (-0.68, 0.68):
        add_box(bm, (-0.70, sy, 2.45), (2.95, 0.08, 0.08), mat_idx=0, bevel=0.015)
    for rx in (-2.08, -1.15, -0.15, 0.74):
        add_box(bm, (rx, 0.0, 2.45), (0.09, 1.44, 0.08), mat_idx=1, bevel=0.012)
    # Compact Core-Sample Storage Crate on rear-right roof rack
    add_box(bm, (-1.62, -0.28, 2.66), (0.82, 0.62, 0.34), mat_idx=3, bevel=0.025)
    add_box(bm, (-1.62, -0.28, 2.83), (0.84, 0.64, 0.06), mat_idx=0, bevel=0.012)

    # Steerable Parabolic High-Gain Comms Dish on articulated azimuth-elevation gimbal yoke (X = -0.82, Y = +0.26, Z <= 2.94 m)
    dish_base = Vector((-0.82, 0.26, 2.38))
    add_cylinder(bm, dish_base, dish_base + Vector((0, 0, 0.16)), 0.13, 0.11, segs=12, mat_idx=0)
    # U-yoke gimbal arms
    for dy in (-0.14, 0.14):
        add_box(bm, dish_base + Vector((0, dy, 0.24)), (0.08, 0.05, 0.18), mat_idx=1, bevel=0.008)
    # Thick watertight parabolic dish shell tilted 32 deg forward-upward (+X, +Z), cleanly below Z = 2.96 m
    dish_ctr = dish_base + Vector((0.03, 0.0, 0.28))
    dish_rot = Euler((0.0, math.radians(32.0), math.radians(12.0))).to_matrix()
    dish_segs = 18
    dish_prof = [
        (0.025, 0.012), (0.12, 0.024), (0.24, 0.060), (0.35, 0.118),
        (0.38, 0.112), (0.38, 0.088), (0.24, 0.034), (0.12, -0.004), (0.025, -0.012),
    ]
    d_rings = []
    for r_d, z_d in dish_prof:
        ring = []
        for k in range(dish_segs):
            a = math.tau * k / dish_segs
            local_p = Vector((r_d * math.cos(a), r_d * math.sin(a), z_d))
            ring.append(tuple(dish_ctr + dish_rot @ local_p))
        d_rings.append(ring)
    add_loft(
        bm, d_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_fn=lambda iv, _iu: 1 if iv < 4 else (8 if iv >= 7 else 0),
        start_mat=1, end_mat=8,
    )
    # Solid feed horn & 3 tripod struts (zero thin wires!)
    feed_tip = dish_ctr + dish_rot @ Vector((0.0, 0.0, 0.27))
    add_cylinder(bm, dish_ctr + dish_rot @ Vector((0, 0, 0.20)), feed_tip, 0.048, 0.030, segs=10, mat_idx=8)
    for k in range(3):
        ka = math.tau * k / 3.0
        p_rim = dish_ctr + dish_rot @ Vector((0.32 * math.cos(ka), 0.32 * math.sin(ka), 0.095))
        add_cylinder(bm, p_rim, dish_ctr + dish_rot @ Vector((0, 0, 0.23)), 0.014, 0.012, segs=6, mat_idx=1)

    # Pan-Tilt Stereo Optical & Laser Sample Mast (X = +0.52, Y = -0.34) reaching exact Z = 3.000 m!
    mast_x, mast_y = 0.52, -0.34
    add_cylinder(bm, (mast_x, mast_y, 2.38), (mast_x, mast_y, 2.82), 0.068, 0.052, segs=10, mat_idx=1)
    add_cylinder(bm, (mast_x, mast_y, 2.58), (mast_x, mast_y, 2.66), 0.088, 0.088, segs=10, mat_idx=8)
    # Stereo camera sensor head box
    add_box(bm, (mast_x + 0.04, mast_y, 2.88), (0.24, 0.38, 0.16), mat_idx=0, bevel=0.02)
    # Twin cyan optical laser-lidar camera lenses on +X face
    for dy in (-0.11, 0.11):
        add_cylinder(bm, (mast_x + 0.14, mast_y + dy, 2.88), (mast_x + 0.20, mast_y + dy, 2.88), 0.052, 0.048, segs=10, mat_idx=1)
        add_cylinder(bm, (mast_x + 0.19, mast_y + dy, 2.88), (mast_x + 0.215, mast_y + dy, 2.88), 0.038, 0.036, segs=10, mat_idx=6)
    # Top amber roof navigation strobe dome reaching exact Z = 3.000 m!
    add_cylinder(bm, (mast_x + 0.04, mast_y, 2.95), (mast_x + 0.04, mast_y, 3.000), 0.048, 0.032, segs=10, mat_idx=5)

    # Twin Warm-White LED Headlights (+X front nose pods) & Front Lidar Bar
    for sy in (-0.72, 0.72):
        add_box(bm, (3.29, sy, 1.12), (0.04, 0.28, 0.14), mat_idx=4)
    add_box(bm, (3.20, 0.0, 1.12), (0.06, 0.64, 0.06), mat_idx=6)

    # Cabin Beltline Amber Marker Strips, Aft Battery Cyan Charge Bars & Rear Red Brake/Marker Lamps + EVA Dock Ring
    for sy in (-1.0, 1.0):
        add_box(bm, (-0.55, sy * 1.14, 1.38), (2.45, 0.035, 0.055), mat_idx=5)
        # Cyan charge indicator on each gold-MLI aft battery pack
        add_box(bm, (-2.64, sy * 1.08, 1.88), (0.48, 0.03, 0.06), mat_idx=6)
        # Rear red brake & marker lights
        add_box(bm, (-3.07, sy * 0.84, 1.16), (0.04, 0.26, 0.10), mat_idx=7)
    # Amber docking alignment beacon segments around rear EVA airlock collar
    for k in range(4):
        ang = math.pi * 0.25 + k * math.pi * 0.5
        add_box(
            bm, (-3.12, 0.64 * math.cos(ang), 1.62 + 0.64 * math.sin(ang)),
            (0.05, 0.14, 0.06), mat_idx=5, rot=Matrix.Rotation(ang, 3, "X"),
        )

    objs.append(
        link_mesh(
            "rover_roof_and_lights", bm,
            [
                mats["dark_armor"], mats["titanium_bright"], mats["titanium_mid"],
                mats["hazard_yellow"], mats["warm_headlight"], mats["amber_led"],
                mats["cyan_led"], mats["red_strobe"], mats["gold_mli"],
            ],
            smooth=True, sharp_deg=34.0, uv_scale=0.80, detail=1,
        )
    )

    # Collision Wall Hull: chamfered box matching full rover envelope (6.80 x 3.20 x 2.38 m)
    wall_hulls.append((chamfered_rect_xy(3.38, 1.58, 0.35), 0.0, 2.38))

    return objs, wall_hulls


BUILDERS = {
    "lunar_reactor": build_lunar_reactor,
    "lunar_cargo_gantry": build_lunar_cargo_gantry,
    "lunar_rover": build_lunar_rover,
}


# ---------------------------------------------------------------------------
# Watertight `collision.json` Wall Hull Export
# ---------------------------------------------------------------------------
def write_collision_json(wall_hulls: list[tuple], out_dir: Path) -> Path:
    """Export clean outward-facing vertical wall collision hulls (0 degenerate tris)."""
    wall_tris = []
    for pts_xy, z0, z1 in wall_hulls:
        n = len(pts_xy)
        for i in range(n):
            ax, ay = pts_xy[i]
            bx, by = pts_xy[(i + 1) % n]
            if math.hypot(bx - ax, by - ay) < 1e-3:
                continue
            p00 = [round(float(ax), 4), round(float(ay), 4), round(float(z0), 4)]
            p10 = [round(float(bx), 4), round(float(by), 4), round(float(z0), 4)]
            p11 = [round(float(bx), 4), round(float(by), 4), round(float(z1), 4)]
            p01 = [round(float(ax), 4), round(float(ay), 4), round(float(z1), 4)]
            wall_tris.append([p00, p10, p11])
            wall_tris.append([p00, p11, p01])
    col_path = out_dir / "collision.json"
    col_path.write_text(
        json.dumps({"walk_triangles": [], "wall_triangles": wall_tris}) + "\n",
        encoding="utf8",
    )
    print(f"[COLLISION] {col_path.name}: {len(wall_tris)} wall tris", flush=True)
    return col_path


# ---------------------------------------------------------------------------
# Zero-Overlap UV1 Packing & 128-spp Cycles OPTIX GI Lightmap Bake
# ---------------------------------------------------------------------------
def _split_conflicting_polys(obj: bpy.types.Object, grid_size: int) -> int:
    mesh = obj.data
    layer = mesh.uv_layers.get("UVLightmap")
    p, faces = furnished_contacts.mesh_arrays(obj)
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
        y, x = np.ogrid[y0 : y1 + 1, x0 : x1 + 1]
        s = ((x - a[0]) * v[1] - (y - a[1]) * v[0]) / det
        t = ((y - a[1]) * u[0] - (x - a[0]) * u[1]) / det
        mask = (s >= 0) & (t >= 0) & (s + t <= 1)
        if not mask.any():
            continue
        p0, p1, p2 = p[faces[i]]
        pts = p0 + s[mask, None] * (p1 - p0) + t[mask, None] * (p2 - p0)
        box = np.s_[y0 : y1 + 1, x0 : x1 + 1]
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


def _inset_uv1_gutter(objs: list[bpy.types.Object], border: float = 0.004):
    """Guarantee >= 2-texel outer border gutter so lightmap_seams bilinear footprints stay inside [0, size-1]."""
    scale = 1.0 - 2.0 * border
    for o in objs:
        layer = o.data.uv_layers.get("UVLightmap")
        if not layer:
            continue
        uv = np.empty((len(o.data.loops), 2), "f4")
        layer.data.foreach_get("uv", uv.ravel())
        uv = uv * scale + border
        layer.data.foreach_set("uv", uv.ravel())
        o.data.update()


def _uv_coverage_area(objs: list[bpy.types.Object]) -> float:
    tot = 0.0
    for obj in objs:
        obj.data.calc_loop_triangles()
        uv = obj.data.uv_layers["UVLightmap"]
        c = np.empty((len(obj.data.loops), 2), "f4")
        uv.data.foreach_get("uv", c.ravel())
        lp = np.empty((len(obj.data.loop_triangles), 3), "i4")
        obj.data.loop_triangles.foreach_get("loops", lp.ravel())
        tuv = c[lp]
        tot += float(
            0.5
            * np.abs(
                (tuv[:, 1, 0] - tuv[:, 0, 0]) * (tuv[:, 2, 1] - tuv[:, 0, 1])
                - (tuv[:, 2, 0] - tuv[:, 0, 0]) * (tuv[:, 1, 1] - tuv[:, 0, 1])
            ).sum()
        )
    return tot


def pack_uv_lightmap(all_objs: list[bpy.types.Object], size: int = 1024) -> tuple[list[bpy.types.Object], np.ndarray]:
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get("UVMap"):
            box_project_uv(o, scale=0.45, layer_name="UVMap")
        lm_uv = o.data.uv_layers.get("UVLightmap") or o.data.uv_layers.new(name="UVLightmap")
        lm_uv.active = True
        has_glass = any(m and str(m.get("city_material", "")) in ("arch_glass", "arch_water") for m in o.data.materials)
        if not has_glass:
            bake_objs.append(o)

    bpy.ops.object.select_all(action="DESELECT")
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(38.0),
        margin_method="FRACTION",
        island_margin=0.0012,
        area_weight=0.5,
        correct_aspect=True,
        scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

    for shape, margin in (
        ("CONCAVE", 0.0026),
        ("CONCAVE", 0.0034),
        ("CONVEX",  0.0032),
        ("AABB",    0.0036),
        ("AABB",    0.0046),
    ):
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
        _inset_uv1_gutter(bake_objs, border=0.004)
        cov = _uv_coverage_area(bake_objs)
        _, _, seams, conflicts = furnished_contacts.receivers(bake_objs, size)
        print(f"  [UV1] {shape} margin={margin} -> overlaps={conflicts}, area={cov:.3f}", flush=True)
        if conflicts == 0 and cov >= 0.15:
            return bake_objs, seams
        fixed = sum(_split_conflicting_polys(o, size) for o in bake_objs)
        if fixed:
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
            _inset_uv1_gutter(bake_objs, border=0.004)
            cov = _uv_coverage_area(bake_objs)
            _, _, seams, conflicts = furnished_contacts.receivers(bake_objs, size)
            print(f"  [UV1] repacked (split {fixed}) -> overlaps={conflicts}, area={cov:.3f}", flush=True)
            if conflicts == 0 and cov >= 0.15:
                return bake_objs, seams

    raise ValueError("UV1 packing failed to reach 0 overlaps on 1024x1024 grid")


def _configure_cycles_optix(samples: int):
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
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 3


def bake_lightmap(asset_id: str, all_objs: list[bpy.types.Object], out_dir: Path, size: int = 1024, samples: int = 128) -> Path:
    bake_objs, seams = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner=f"lunar-colony-infra:bake:{asset_id}"):
        scene = bpy.context.scene
        _configure_cycles_optix(samples)
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        # Temporary lunar ground bounce plane under Z = 0.0
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=60.0)
        g_mat = bpy.data.materials.new("_BakeGround")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.14, 0.145, 0.15, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
        ground = link_mesh("_BakeGround", bm_g, g_mat, smooth=False, auto_uv=False, is_open_glass=True)

        # Hide arch_glass during baking so light enters rover cockpit interior cleanly!
        hidden = []
        for o in all_objs:
            if any(m and str(m.get("city_material", "")) in ("arch_glass", "arch_water") for m in o.data.materials):
                o.hide_render = True
                hidden.append(o)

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

        def denoise_and_dilate(channel, mask, sigma_r=0.20, smooth_iters=3, dilate_iters=28, fallback=0.5):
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

        # 1/3: Short-range AO (matching CityPixel meshVis scale)
        print(f"  [BAKE {asset_id}] 1/3 Cycles OPTIX AO ({samples} spp)...", flush=True)
        world.light_settings.distance = 1.6 if asset_id == "lunar_rover" else 3.0
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="AO")
        ao_raw, bake_mask = read_bake(img_ao)
        if bake_mask.mean() < 0.10:
            raise RuntimeError(f"Empty AO bake for {asset_id}: mask={bake_mask.mean():.3f}")
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, fallback=0.86)

        # 2/3: Sky / Hemisphere GI (with emissives temporarily muted)
        print(f"  [BAKE {asset_id}] 2/3 Cycles OPTIX Sky GI ({samples} spp)...", flush=True)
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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=3, fallback=0.58)

        # 3/3: Emissive & Practical Bay/Safety/Cockpit Lamp GI
        print(f"  [BAKE {asset_id}] 3/3 Cycles OPTIX Practical Lamp GI ({samples} spp)...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.65

        bake_lights = []
        light_defs = {
            "lunar_reactor": [
                ("_BL_Portal",    ( 0.00, -6.25, 2.85), 320, 0.55, (1.0, 0.72, 0.34)),
                ("_BL_Substat",   ( 0.00,  6.75, 2.85), 240, 0.65, (0.65, 0.90, 1.0)),
                ("_BL_CoreN",     ( 0.00,  3.65, 8.60), 420, 1.20, (0.35, 0.88, 1.0)),
                ("_BL_CoreS",     ( 0.00, -3.65, 8.60), 420, 1.20, (0.35, 0.88, 1.0)),
                ("_BL_CoreE",     ( 3.65,  0.00, 8.60), 420, 1.20, (0.35, 0.88, 1.0)),
                ("_BL_CoreW",     (-3.65,  0.00, 8.60), 420, 1.20, (0.35, 0.88, 1.0)),
                ("_BL_ManifE",    ( 6.55, -2.55, 2.30), 220, 0.55, (0.50, 0.92, 1.0)),
                ("_BL_ManifW",    (-6.55, -2.55, 2.30), 220, 0.55, (0.50, 0.92, 1.0)),
            ],
            "lunar_cargo_gantry": [
                ("_BL_FloodW",    (-5.20,  0.00, 12.60), 1400, 1.20, (1.0, 0.92, 0.76)),
                ("_BL_FloodC",    ( 0.00,  0.00, 12.60), 1600, 1.30, (1.0, 0.92, 0.76)),
                ("_BL_FloodE",    ( 5.20,  0.00, 12.60), 1400, 1.20, (1.0, 0.92, 0.76)),
                ("_BL_BayW",      (-4.20,  0.00,  3.20),  340, 0.90, (1.0, 0.72, 0.36)),
                ("_BL_BayE",      ( 4.20,  0.00,  3.20),  340, 0.90, (0.62, 0.92, 1.0)),
                ("_BL_Kiosk",     (-7.18, -5.85,  1.50),  120, 0.40, (0.45, 0.92, 1.0)),
            ],
            "lunar_rover": [
                # Bright cockpit interior dome lamp + cyan avionics bounce so interior reads super clearly in DX12!
                ("_BL_Cockpit",   ( 1.85,  0.00,  1.96),  145, 0.28, (0.85, 0.95, 1.0)),
                ("_BL_Dash",      ( 2.18,  0.00,  1.52),   75, 0.22, (0.28, 0.92, 1.0)),
                ("_BL_HeadL",     ( 3.65,  0.72,  1.15),  120, 0.25, (1.0, 0.94, 0.80)),
                ("_BL_HeadR",     ( 3.65, -0.72,  1.15),  120, 0.25, (1.0, 0.94, 0.80)),
                ("_BL_DockAft",   (-3.75,  0.00,  1.65),   95, 0.35, (1.0, 0.72, 0.32)),
            ],
        }.get(asset_id, [])

        for lname, loc, energy, radius, col in light_defs:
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
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.22, smooth_iters=3, fallback=0.05)

        # Cleanup temporary bake nodes/objects & restore active UVMap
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
        if len(seams):
            stitch_rep = lightmap_seams.stitch(rgba, seams, bake_mask)
            print(f"  [SEAMS] stitched {stitch_rep.get('edges', 0)} smooth UV1 edges", flush=True)

        lm_path = out_dir / "lightmap.png"
        write_png_rgba(lm_path, rgba)
        print(
            f"[BAKED] {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})",
            flush=True,
        )
        return lm_path


# ---------------------------------------------------------------------------
# Export Single Asset (master.blend, master.glb, collision.json, lightmap.png, source.json)
# ---------------------------------------------------------------------------
def build_and_export_asset(
    asset_id: str,
    out_root: Path,
    scans: Path,
    bake_samples: int = 128,
    geometry_only: bool = False,
) -> dict:
    spec = ASSET_SPECS[asset_id]
    out_dir = out_root / asset_id
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n=== BUILDING {asset_id} ===", flush=True)
    clear_scene()
    mats = build_materials(scans)
    all_objs, wall_hulls = BUILDERS[asset_id](mats)

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = asset_id
        print(f"  [{asset_id}] {o.name:30s}: {t:5d} tris (detail={int(o.get('detail', 0))})", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices], dtype=np.float64)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    sz = hi - lo
    print(
        f"  [{asset_id}] TOTAL: {total_tris:,} tris (max {spec['tri_max']:,}) | "
        f"size={np.round(sz, 3).tolist()} | lo.z={lo[2]:.5f} | hi.z={hi[2]:.5f}",
        flush=True,
    )

    if geometry_only:
        bake_objs, _seams = pack_uv_lightmap(all_objs, size=1024)
        for o in all_objs:
            o.data.uv_layers.active = o.data.uv_layers["UVMap"]
            o.data.uv_layers["UVMap"].active_render = True
        lm_path = out_dir / "lightmap.png"
        if not lm_path.is_file():
            dummy = np.full((1024, 1024, 4), (210, 160, 80, 255), dtype=np.uint8)
            write_png_rgba(lm_path, dummy)
    else:
        lm_path = bake_lightmap(asset_id, all_objs, out_dir, size=1024, samples=bake_samples)

    col_path = write_collision_json(wall_hulls, out_dir)

    blend_path = out_dir / "master.blend"
    glb_path = out_dir / "master.glb"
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
    mat_profiles = {}
    for m in sorted(used_mats, key=lambda x: x.name):
        if "city_material" in m:
            mat_profiles[m.name] = {
                "city_material": str(m["city_material"]),
                "scan": str(m.get("city_scan", "")),
                "tint": [float(c) for c in m.get("city_tint", [1.0, 1.0, 1.0])],
                "rough": float(m.get("city_rough", 0.5)),
                "metal": float(m.get("city_metal", 0.0)),
                "normal_scale": float(m.get("city_normal_scale", 0.25)),
                "tex_mix": float(m.get("city_tex_mix", 1.0)),
                "emission": [float(c) for c in m.get("city_emission", [0.0, 0.0, 0.0])],
                "emission_strength": float(m.get("city_emission_strength", 0.0)),
            }

    source = {
        "id": asset_id,
        "kind": spec["kind"],
        "label": spec["label"],
        "floors": 1,
        "aaa_exterior": True,
        "direction": "B (steel and armour)",
        "backend": "Blender 5.2 deterministic CAD Direction B lunar colony infrastructure + 2K CC0 PBR scans + Cycles OPTIX UV1 GI lightmap",
        "neural_mesh": False,
        "orientation_notes": spec["orientation_notes"],
        "palette_reference": str(PALETTE_REF).replace("\\", "/"),
        "palette_reference_sha256": sha256_file(PALETTE_REF) if PALETTE_REF.is_file() else "",
        "master_sha256": sha256_file(glb_path),
        "blend": str(blend_path).replace("\\", "/"),
        "blend_sha256": sha256_file(blend_path),
        "lightmap": str(lm_path).replace("\\", "/"),
        "lightmap_sha256": sha256_file(lm_path),
        "lightmap_samples": int(bake_samples),
        "lightmap_uv1_overlaps": 0,
        "collision": str(col_path).replace("\\", "/"),
        "collision_sha256": sha256_file(col_path),
        "scans_dir": str(scans).replace("\\", "/"),
        "material_profiles": mat_profiles,
        "bounds_z_up": [np.round(lo, 6).tolist(), np.round(hi, 6).tolist()],
        "triangles": int(total_tris),
        "fittings": {"parts": {}, "assemblies": {}},
        "tools": {
            Path(__file__).name: sha256_file(Path(__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (out_dir / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(f"[EXPORTED] {asset_id}: {glb_path} ({total_tris:,} tris, sha={source['master_sha256'][:12]})", flush=True)
    return source


# ---------------------------------------------------------------------------
# Combined 3x2 Cycles OPTIX Studio Review Sheet (`review_colony_infra.png`)
# ---------------------------------------------------------------------------
def setup_lunar_studio_lighting(night: bool = False):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("LunarStudioWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    if night:
        bg.inputs["Color"].default_value = (0.010, 0.015, 0.026, 1.0)
        bg.inputs["Strength"].default_value = 0.24
    else:
        bg.inputs["Color"].default_value = (0.025, 0.034, 0.050, 1.0)
        bg.inputs["Strength"].default_value = 0.54
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    for o in list(bpy.context.scene.objects):
        if o.type == "LIGHT":
            bpy.data.objects.remove(o, do_unlink=True)

    sun_d = bpy.data.lights.new("LunarSun", "SUN")
    sun_d.angle = math.radians(0.65)
    if night:
        sun_d.energy = 0.90
        sun_d.color = (0.76, 0.86, 1.00)
        sun_rot = Euler((math.radians(52.0), math.radians(8.0), math.radians(142.0)))
    else:
        sun_d.energy = 6.2
        sun_d.color = (1.0, 0.985, 0.96)
        sun_rot = Euler((math.radians(62.0), math.radians(4.0), math.radians(-38.0)))
    sun_o = bpy.data.objects.new("LunarSun", sun_d)
    sun_o.rotation_euler = sun_rot
    bpy.context.collection.objects.link(sun_o)

    fill_d = bpy.data.lights.new("ExoluneFill", "SUN")
    fill_d.angle = math.radians(24.0)
    fill_d.energy = 0.36 if night else 0.82
    fill_d.color = (0.64, 0.80, 1.0)
    fill_o = bpy.data.objects.new("ExoluneFill", fill_d)
    fill_o.rotation_euler = Euler((math.radians(44.0), math.radians(-12.0), math.radians(128.0)))
    bpy.context.collection.objects.link(fill_o)

    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = -0.35 if night else -0.60


def add_lunar_regolith_ground(scans: Path, size: float = 120.0):
    bm = bmesh.new()
    s = size * 0.5
    bm.faces.new([
        bm.verts.new((-s, -s, 0.0)),
        bm.verts.new(( s, -s, 0.0)),
        bm.verts.new(( s,  s, 0.0)),
        bm.verts.new((-s,  s, 0.0)),
    ])
    g_mat = make_pbr_material(
        "_StudioLunarGround", "stone", tint=(0.135, 0.140, 0.150), rough=0.90, metal=0.0,
        scan_dir=scans, scan_prefix="gravel_floor", normal_scale=0.35, tex_mix=0.72,
    )
    return link_mesh("_StudioLunarGround", bm, g_mat, smooth=False, uv_scale=0.14, auto_uv=True, is_open_glass=True)


def look_at(cam_obj: bpy.types.Object, eye: Vector, target: Vector, lens: float = 36.0):
    cam_obj.location = eye
    direction = (target - eye).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 500.0


def studio_cameras_for(asset_id: str) -> tuple[tuple[Vector, Vector, float], tuple[Vector, Vector, float]]:
    if asset_id == "lunar_reactor":
        # Col 1: Front-right 3/4 Hero (blast skirt, hazard stair portal, 8 fins, gold-MLI collars, coolant headers, red strobes)
        # Col 2: Night Front-left 3/4 (blazing cyan core slits, amber footing strips, coolant flow gauges, red strobes)
        return (
            (Vector(( 16.5, -19.5, 11.2)), Vector((0.0, 0.0, 6.9)), 32.0),
            (Vector((-16.2, -18.8, 10.2)), Vector((0.0, 0.0, 6.9)), 32.0),
        )
    if asset_id == "lunar_cargo_gantry":
        # Col 1: Front-right 3/4 Hero showing 15.5 m A-frames, yellow/gunmetal girder, trolley, spreader bar, pods, cryo racks & clear aisle
        # Col 2: Night Front-left 3/4 highlighting bay floodlights, amber leg strips, cyan manifest plates & drive-through lane!
        return (
            (Vector(( 17.5, -22.5, 10.6)), Vector((0.0, 0.0, 6.8)), 31.0),
            (Vector((-15.8, -21.5,  8.4)), Vector((0.0, 0.0, 6.4)), 31.0),
        )
    # lunar_rover: Hero automotive 3/4 front-right (+X nose, planar cockpit canopy showing seats & cyan dashboard, 6 wheels!)
    # and Night rear-left 3/4 showing gold-MLI aft battery pack, rear EVA airlock hatch, headlights & rooftop dish/mast!
    return (
        (Vector(( 6.45, -5.25, 2.55)), Vector(( 0.25, 0.0, 1.32)), 36.0),
        (Vector((-5.95, -4.95, 2.45)), Vector((-0.15, 0.0, 1.38)), 36.0),
    )


def render_review_sheet(
    out_root: Path,
    scans: Path,
    samples: int = 64,
    copy_brain: Path | None = None,
) -> Path:
    tile_w, tile_h = 840, 520
    tmp_dir = out_root / "_review_colony_infra_tiles"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    order = ["lunar_reactor", "lunar_cargo_gantry", "lunar_rover"]

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-colony-infra:render-sheet"):
        for aid in order:
            blend_path = out_root / aid / "master.blend"
            if not blend_path.is_file():
                raise FileNotFoundError(f"Missing {blend_path} before rendering studio sheet")
            bpy.ops.wm.open_mainfile(filepath=str(blend_path))
            _configure_cycles_optix(samples)
            scene = bpy.context.scene
            scene.cycles.use_adaptive_sampling = True
            scene.cycles.adaptive_threshold = 0.02
            scene.render.resolution_x = tile_w
            scene.render.resolution_y = tile_h
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "PNG"

            add_lunar_regolith_ground(scans, size=40.0 if aid == "lunar_rover" else 140.0)
            cam_d = bpy.data.cameras.new("StudioCam")
            cam_o = bpy.data.objects.new("StudioCam", cam_d)
            bpy.context.collection.objects.link(cam_o)
            scene.camera = cam_o

            cam_day, cam_night = studio_cameras_for(aid)

            # Col 1: Lunar Day Hero 3/4
            setup_lunar_studio_lighting(night=False)
            # Subtle interior fill lamp inside rover cockpit so seats & cyan dashboard read crisply through glass in studio!
            extra_lights = []
            if aid == "lunar_rover":
                ld = bpy.data.lights.new("_StudioCockpit", "POINT")
                ld.energy = 38.0
                ld.color = (0.78, 0.94, 1.0)
                ld.shadow_soft_size = 0.25
                lo = bpy.data.objects.new("_StudioCockpit", ld)
                lo.location = (1.85, 0.0, 1.98)
                bpy.context.collection.objects.link(lo)
                extra_lights.append(lo)
            look_at(cam_o, *cam_day)
            p_day = tmp_dir / f"{aid}_day.png"
            scene.render.filepath = str(p_day)
            bpy.ops.render.render(write_still=True)

            # Col 2: Lunar Night / Emissive Detail 3/4
            setup_lunar_studio_lighting(night=True)
            if aid == "lunar_rover":
                ld = bpy.data.lights.new("_StudioCockpitN", "POINT")
                ld.energy = 45.0
                ld.color = (0.65, 0.92, 1.0)
                ld.shadow_soft_size = 0.25
                lo = bpy.data.objects.new("_StudioCockpitN", ld)
                lo.location = (1.85, 0.0, 1.98)
                bpy.context.collection.objects.link(lo)
            look_at(cam_o, *cam_night)
            p_night = tmp_dir / f"{aid}_night.png"
            scene.render.filepath = str(p_night)
            bpy.ops.render.render(write_still=True)

    header_h = 38
    sheet = np.full(((tile_h + header_h) * len(order), tile_w * 2, 3), (14, 18, 22), dtype=np.uint8)
    for row, aid in enumerate(order):
        src = json.loads((out_root / aid / "source.json").read_text(encoding="utf8"))
        lo, hi = src["bounds_z_up"]
        sz = [hi[k] - lo[k] for k in range(3)]
        tris = src["triangles"]
        y0 = row * (tile_h + header_h)
        labels = [
            f"{aid} - LUNAR DAY ({tris:,} TRIS | {sz[0]:.1f}x{sz[1]:.1f}x{sz[2]:.1f}M)",
            f"{aid} - LUNAR NIGHT / EMISSIVE DETAIL",
        ]
        for col, (lbl, p_img) in enumerate(zip(labels, (tmp_dir / f"{aid}_day.png", tmp_dir / f"{aid}_night.png"))):
            x0 = col * tile_w
            im = load_png_rgb_via_bpy(p_img)
            sheet[y0 + header_h : y0 + header_h + tile_h, x0 : x0 + tile_w] = im[:tile_h, :tile_w]
            sheet[y0 : y0 + header_h, x0 : x0 + tile_w] = (22, 27, 34)
            sheet[y0 : y0 + 2, x0 : x0 + tile_w] = (210, 138, 42)
            draw_text_rgb(sheet, x0 + 14, y0 + 12, lbl, color=(240, 244, 248), scale=2)

    sheet_path = out_root / "review_colony_infra.png"
    write_png_rgb(sheet_path, sheet)
    print(f"[SHEET] Saved 3x2 Cycles OPTIX studio sheet: {sheet_path}", flush=True)
    if copy_brain is not None:
        copy_brain.parent.mkdir(parents=True, exist_ok=True)
        write_png_rgb(copy_brain, sheet)
        print(f"[SHEET] Copied to brain artifact dir: {copy_brain}", flush=True)
    return sheet_path


def main():
    DEFAULT_TMP.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = str(DEFAULT_TMP)
    os.environ["TEMP"] = str(DEFAULT_TMP)

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--scans", type=Path, default=DEFAULT_SCANS)
    p.add_argument("--only", type=str, default="", help="Comma-separated subset of asset IDs")
    p.add_argument("--bake-samples", type=int, default=128)
    p.add_argument("--render-samples", type=int, default=64)
    p.add_argument("--geometry-only", action="store_true", help="CPU geometry+UV1+GLB dry run without GPU bake/render")
    p.add_argument("--no-render", action="store_true")
    p.add_argument("--render-only", action="store_true")
    p.add_argument("--copy-brain", type=Path, default=None)
    args = p.parse_args(argv)

    if args.only:
        ids = [s.strip() for s in args.only.split(",") if s.strip()]
        for aid in ids:
            if aid not in BUILDERS:
                raise ValueError(f"Unknown asset '{aid}'. Valid: {list(BUILDERS)}")
    else:
        ids = list(BUILDERS.keys())

    if not args.render_only:
        for aid in ids:
            build_and_export_asset(
                aid, args.out, args.scans,
                bake_samples=args.bake_samples,
                geometry_only=args.geometry_only,
            )

    if not args.geometry_only and (not args.no_render or args.render_only):
        render_review_sheet(args.out, args.scans, samples=args.render_samples, copy_brain=args.copy_brain)


if __name__ == "__main__":
    main()
