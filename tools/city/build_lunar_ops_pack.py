"""Deterministic Blender 5.2 AAA Direction B ("steel and armour") exterior builder for
the Lunar Base Operations & Industrial Support pack:

  1. propellant_depot  (~18.0 x 14.0 x 9.5 m, <= 22,000 tris LOD0)
  2. regolith_plant    (~20.0 x 12.0 x 8.5 m, <= 24,000 tris LOD0)
  3. lunar_beacon      (~1.1  x 1.1  x 2.8 m, <=  3,500 tris LOD0)

Outputs under G:/ExoluneAssets/lune-aaa-2026-12-19/models/<id>/:
  master.blend, master.glb, source.json, collision.json, lightmap.png
Plus combined 3x2 Cycles OPTIX studio sheet:
  G:/ExoluneAssets/lune-aaa-2026-12-19/models/review_ops_pack.png

All GPU Cycles OPTIX baking and studio rendering is strictly serialized through
G:/ExoluneAssets/gpu_shared.lock.

Usage (Blender 5.2 CLI):
  $env:TMP = $env:TEMP = 'G:/ExoluneAssets/lune-aaa-2026-12-19/tmp'
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_ops_pack.py --
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_ops_pack.py -- --only lunar_beacon
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_ops_pack.py -- --render-only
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
    "propellant_depot": {
        "kind": "propellant_depot",
        "ref_png": Path(r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\inputs\propellant_depot-clean.png"),
        "target_size": (18.0, 14.0, 9.5),
        "tri_max": 22000,
    },
    "regolith_plant": {
        "kind": "regolith_plant",
        "ref_png": Path(r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\inputs\regolith_plant-clean.png"),
        "target_size": (20.0, 12.0, 8.5),
        "tri_max": 24000,
    },
    "lunar_beacon": {
        "kind": "lunar_beacon",
        "ref_png": Path(r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\inputs\lunar_beacon-v2-clean.png"),
        "target_size": (1.1, 1.1, 2.8),
        "tri_max": 3500,
    },
}


# ---------------------------------------------------------------------------
# Exclusive Atomic Shared GPU Lock (`G:\ExoluneAssets\gpu_shared.lock`)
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
def gpu_lock(lock_path: Path = GPU_LOCK_PATH, owner: str = "lunar-pad-ops", poll_s: float = 2.5):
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
# PNG, Hash & Text Overlay Helpers (Zero external image deps inside Blender)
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
    solar_grid: bool = False,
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
        # crisp dark-space reflection + clear visibility into amber-lit monitoring bay!
        mix = nt.nodes.new("ShaderNodeMixShader")
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        ramp = nt.nodes.new("ShaderNodeMapRange")

        transp.inputs["Color"].default_value = (0.92, 0.96, 0.98, 1.0)
        glossy.inputs["Color"].default_value = (0.86, 0.94, 0.99, 1.0)
        glossy.inputs["Roughness"].default_value = max(0.015, rough)
        lw.inputs["Blend"].default_value = 0.22
        ramp.inputs["From Min"].default_value = 0.0
        ramp.inputs["From Max"].default_value = 1.0
        ramp.inputs["To Min"].default_value = 0.06
        ramp.inputs["To Max"].default_value = 0.52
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
    if "Coat Weight" in bsdf.inputs and city_mat in ("ceramic", "solar"):
        bsdf.inputs["Coat Weight"].default_value = 0.16 if city_mat == "ceramic" else 0.55
        bsdf.inputs["Coat Roughness"].default_value = 0.18 if city_mat == "ceramic" else 0.06
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    if solar_grid:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.offset = 0.0
        brick.inputs["Scale"].default_value = 8.0
        brick.inputs["Brick Width"].default_value = 1.0
        brick.inputs["Row Height"].default_value = 1.0
        brick.inputs["Mortar Size"].default_value = 0.025
        brick.inputs["Mortar Smooth"].default_value = 0.06
        brick.inputs["Color1"].default_value = (tint[0] * 0.90, tint[1] * 0.94, tint[2] * 1.06, 1.0)
        brick.inputs["Color2"].default_value = (tint[0] * 1.12, tint[1] * 1.06, tint[2] * 0.94, 1.0)
        brick.inputs["Mortar"].default_value = (0.38, 0.54, 0.66, 1.0)
        nt.links.new(tc.outputs["UV"], brick.inputs["Vector"])
        nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    elif scan_dir and scan_prefix and (scan_dir / scan_prefix).is_dir():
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
    return {
        "dark_armor": make_pbr_material(
            "dark_armor", "bronze", tint=(0.155, 0.168, 0.184), rough=0.33, metal=0.84,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.14, tex_mix=0.34,
        ),
        "charcoal_steel": make_pbr_material(
            "charcoal_steel", "bronze", tint=(0.068, 0.074, 0.084), rough=0.38, metal=0.82,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.11, tex_mix=0.28,
        ),
        "titanium": make_pbr_material(
            "titanium", "satin_metal", tint=(0.64, 0.67, 0.71), rough=0.26, metal=0.92,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.07, tex_mix=0.22,
        ),
        "cryo_white": make_pbr_material(
            "cryo_white", "ceramic", tint=(0.84, 0.85, 0.84), rough=0.32, metal=0.14,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.04, tex_mix=0.08,
        ),
        "hazard_yellow": make_pbr_material(
            "hazard_yellow", "ceramic", tint=(0.86, 0.58, 0.035), rough=0.36, metal=0.14,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.07, tex_mix=0.15,
        ),
        "lunar_plinth": make_pbr_material(
            "lunar_plinth", "stone", tint=(0.24, 0.25, 0.265), rough=0.72, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.26, tex_mix=0.52,
        ),
        "sintered_regolith": make_pbr_material(
            "sintered_regolith", "stone", tint=(0.175, 0.180, 0.190), rough=0.86, metal=0.0,
            scan_dir=scans, scan_prefix="rustic_stone_wall_02", normal_scale=0.42, tex_mix=0.66,
        ),
        "interior_bay": make_pbr_material(
            "interior_bay", "ceramic", tint=(0.72, 0.68, 0.62), rough=0.46, metal=0.08,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.05, tex_mix=0.12,
        ),
        "arch_glass": make_pbr_material(
            "arch_glass", "arch_glass", tint=(0.78, 0.89, 0.94), rough=0.03, metal=0.0,
            is_thin_glass=True,
        ),
        "solar_pv": make_pbr_material(
            "solar_pv", "solar", tint=(0.016, 0.064, 0.190), rough=0.15, metal=0.40,
            solar_grid=True,
        ),
        "amber_led": make_pbr_material(
            "amber_led", "light", tint=(1.0, 0.60, 0.15), rough=0.14, metal=0.0,
            emission=(1.0, 0.56, 0.12), emission_strength=11.0,
        ),
        "kiln_glow": make_pbr_material(
            "kiln_glow", "light", tint=(1.0, 0.44, 0.08), rough=0.14, metal=0.0,
            emission=(1.0, 0.40, 0.06), emission_strength=14.0,
        ),
        "cyan_led": make_pbr_material(
            "cyan_led", "light", tint=(0.10, 0.84, 0.94), rough=0.14, metal=0.0,
            emission=(0.10, 0.84, 0.96), emission_strength=10.5,
        ),
        "telemetry_screen": make_pbr_material(
            "telemetry_screen", "control_screen", tint=(0.10, 0.42, 0.46), rough=0.16, metal=0.08,
            emission=(0.14, 0.72, 0.68), emission_strength=3.5,
        ),
    }


# ---------------------------------------------------------------------------
# Watertight CAD BMesh Primitives & Mesh Utilities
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
) -> bpy.types.Object:
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bad = [f for f in bm.faces if f.calc_area() < 1e-8]
    if bad:
        bmesh.ops.delete(bm, geom=bad, context="FACES")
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
    if smooth:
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
        a = math.tau * i / segs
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


def add_lathe_x(
    bm: bmesh.types.BMesh,
    center_yz: tuple[float, float],
    profile_rx: list[tuple[float, float]],
    segs: int = 24,
    mat_fn=None,
    mat_idx: int = 0,
    cap_start: bool = True,
    cap_end: bool = True,
):
    cy, cz = center_yz
    rings = []
    for x, r in profile_rx:
        rr = max(r, 1e-4)
        rings.append([
            (x, cy + rr * math.cos(math.tau * i / segs), cz + rr * math.sin(math.tau * i / segs))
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
        ring = [tuple(p + (n * math.cos(math.tau * k / segs) + b * math.sin(math.tau * k / segs)) * radius) for k in range(segs)]
        rings.append(ring)
    add_loft(bm, rings, closed_u=True, closed_v=closed_v, cap_start=cap and not closed_v, cap_end=cap and not closed_v, mat_idx=mat_idx)


def add_smooth_pipe(
    bm: bmesh.types.BMesh,
    waypoints: list[tuple[float, float, float]],
    radius: float,
    bend_r: float = 0.45,
    bend_segs: int = 5,
    tube_segs: int = 12,
    mat_idx: int = 0,
    flange_mat: int | None = None,
    add_end_flanges: bool = True,
):
    """Build a crisp aerospace pipe with miter-filleted circular elbows and bolted coupling flanges."""
    vpts = [Vector(p) for p in waypoints]
    sampled: list[Vector] = [vpts[0]]
    flange_locs: list[tuple[Vector, Vector]] = []

    if add_end_flanges and len(vpts) >= 2:
        d0 = (vpts[1] - vpts[0]).normalized()
        flange_locs.append((vpts[0] + d0 * min(0.14, (vpts[1] - vpts[0]).length * 0.3), d0))
        d1 = (vpts[-1] - vpts[-2]).normalized()
        flange_locs.append((vpts[-1] - d1 * min(0.14, (vpts[-1] - vpts[-2]).length * 0.3), d1))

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
        for k in range(bend_segs + 1):
            t = k / bend_segs
            # Quadratic Bezier corner fillet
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
                bm, center - axis * 0.045, center + axis * 0.045,
                radius * 1.34, radius * 1.34, segs=tube_segs, mat_idx=flange_mat, cap=True,
            )


def add_valve_wheel(
    bm: bmesh.types.BMesh,
    base_pt: Vector,
    axis: Vector,
    wheel_r: float = 0.34,
    mat_body: int = 0,
    mat_wheel: int = 1,
):
    """Crisp solid aerospace cryo handwheel valve (bonnet, stem, solid spoked torus rim — zero wire mesh)."""
    ax = axis.normalized()
    ref = Vector((0, 0, 1)) if abs(ax.z) < 0.9 else Vector((1, 0, 0))
    u = ref.cross(ax).normalized()
    v = ax.cross(u).normalized()

    # Bonnet & stem
    add_cylinder(bm, base_pt - ax * 0.04, base_pt + ax * 0.22, wheel_r * 0.44, wheel_r * 0.34, segs=10, mat_idx=mat_body)
    add_cylinder(bm, base_pt + ax * 0.20, base_pt + ax * 0.44, wheel_r * 0.16, wheel_r * 0.16, segs=8, mat_idx=mat_wheel)
    wc = base_pt + ax * 0.44
    # Solid toroidal rim
    ring_pts = [wc + (u * math.cos(math.tau * k / 12) + v * math.sin(math.tau * k / 12)) * wheel_r for k in range(12)]
    add_tube_polyline(bm, ring_pts, wheel_r * 0.10, segs=6, mat_idx=mat_wheel, closed_v=True)
    # 4 solid spokes + central hub
    add_cylinder(bm, wc - ax * 0.035, wc + ax * 0.055, wheel_r * 0.22, wheel_r * 0.18, segs=8, mat_idx=mat_body)
    for k in range(4):
        ang = math.tau * k / 4.0 + math.pi * 0.25
        dir_s = u * math.cos(ang) + v * math.sin(ang)
        add_cylinder(bm, wc + dir_s * (wheel_r * 0.12), wc + dir_s * (wheel_r * 0.96), wheel_r * 0.075, wheel_r * 0.075, segs=6, mat_idx=mat_wheel)


def add_railing(
    bm: bmesh.types.BMesh,
    pts_xy: list[tuple[float, float]],
    z_base: float,
    height: float = 1.02,
    mat_idx: int = 0,
    closed: bool = False,
    post_step: float = 1.35,
):
    top_pts = [Vector((x, y, z_base + height)) for x, y in pts_xy]
    mid_pts = [Vector((x, y, z_base + height * 0.52)) for x, y in pts_xy]
    add_tube_polyline(bm, top_pts, 0.028, segs=6, mat_idx=mat_idx, cap=not closed, closed_v=closed)
    add_tube_polyline(bm, mid_pts, 0.018, segs=6, mat_idx=mat_idx, cap=not closed, closed_v=closed)
    n = len(pts_xy)
    count = n if closed else n - 1
    post_xy = []
    for i in range(count):
        a = Vector((pts_xy[i][0], pts_xy[i][1]))
        b = Vector((pts_xy[(i + 1) % n][0], pts_xy[(i + 1) % n][1]))
        steps = max(1, int(round((b - a).length / post_step)))
        for k in range(steps):
            q = a.lerp(b, k / steps)
            post_xy.append((q.x, q.y))
    if not closed:
        post_xy.append(pts_xy[-1])
    for x, y in post_xy:
        add_cylinder(bm, (x, y, z_base), (x, y, z_base + height), 0.022, 0.022, segs=6, mat_idx=mat_idx)


def add_hazard_bar(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    normal: Vector,
    width: float,
    depth: float,
    stripes: int,
    mat_yellow: int,
    mat_dark: int,
):
    """Crisp alternating physical yellow/black safety-hazard trim strip along segment p0->p1."""
    dv = p1 - p0
    length = dv.length
    if length < 1e-4 or stripes < 1:
        return
    t = dv.normalized()
    n = normal.normalized()
    b = n.cross(t).normalized()
    rot = Matrix((t, b, n)).transposed()
    seg_l = length / stripes
    for i in range(stripes):
        c = p0 + t * ((i + 0.5) * seg_l) + n * (depth * 0.5)
        add_box(bm, c, (seg_l * 0.995, width, depth), mat_idx=mat_yellow if (i % 2 == 0) else mat_dark, rot=rot)


def add_hex_bolt(bm: bmesh.types.BMesh, center, normal=(0, 0, 1), r: float = 0.032, h: float = 0.028, mat_idx: int = 0):
    n = Vector(normal).normalized()
    c = Vector(center)
    add_cylinder(bm, c, c + n * h, r, r * 0.95, segs=6, mat_idx=mat_idx, cap=True)


# ---------------------------------------------------------------------------
# MODEL 1: `propellant_depot` (~18.0 x 14.0 x 9.5 m, <= 22,000 tris LOD0)
# ---------------------------------------------------------------------------
def build_propellant_depot(mats: dict[str, bpy.types.Material]) -> tuple[list[bpy.types.Object], list[tuple]]:
    """Build Direction B armored lunar cryo-propellant LOX/CH4 tank farm."""
    objs: list[bpy.types.Object] = []
    wall_hulls: list[tuple] = []

    # Shared dimensions (exact 18.00 x 14.00 x 9.50 m envelope!)
    HX, HY = 8.95, 6.95
    CH = 2.15
    Z_DECK = 0.42
    TANK_X = 4.42
    TANK_Y = 0.52
    TANK_Z = 4.68
    TANK_R = 3.26

    # 1. Armored Chamfered Octagonal Foundation Plinth + Perimeter Amber Safety Strips
    m_plinth = [mats["lunar_plinth"], mats["dark_armor"], mats["charcoal_steel"], mats["amber_led"], mats["titanium"]]
    bm = bmesh.new()
    outer_pts = chamfered_rect_xy(HX, HY, CH)
    inner_pts = chamfered_rect_xy(HX - 0.14, HY - 0.14, CH - 0.06)
    deck_pts = chamfered_rect_xy(HX - 0.52, HY - 0.52, CH - 0.22)
    # Single continuous watertight loft for skirt + beveled curb (0 internal cap T-junctions -> 0 non-manifold!)
    plinth_rings = [
        [(x, y, 0.000) for (x, y) in outer_pts],
        [(x, y, 0.340) for (x, y) in outer_pts],
        [(x, y, Z_DECK) for (x, y) in inner_pts],
    ]
    add_loft(bm, plinth_rings, closed_u=True, cap_start=True, cap_end=True, mat_idx=1, start_mat=2, end_mat=1)
    # Sintered concrete deck pad cleanly inset & proud by 8 mm (separate solid slab, zero shared vertices)
    add_prism_xy(bm, deck_pts, 0.390, Z_DECK + 0.008, mat_idx=0, top_mat=0, bot_mat=2)

    # 8 heavy armored corner anchor lugs at chamfer vertices (grounded at Z = 0.000, tucked cleanly inside 18x14!)
    for (x, y) in outer_pts:
        ang = math.atan2(y, x)
        nx, ny = math.cos(ang), math.sin(ang)
        cx, cy = x - nx * 0.42, y - ny * 0.42
        rot = Euler((0.0, 0.0, ang)).to_matrix()
        add_box(bm, (cx, cy, 0.24), (0.62, 0.48, 0.48), mat_idx=1, rot=rot, bevel=0.04)
        add_box(bm, (cx, cy, 0.49), (0.38, 0.32, 0.04), mat_idx=4, rot=rot)

    # Recessed warm amber safety perimeter strips around ALL 8 plinth faces!
    n_p = len(outer_pts)
    for i in range(n_p):
        ax, ay = outer_pts[i]
        bx, by = outer_pts[(i + 1) % n_p]
        edge = Vector((bx - ax, by - ay, 0.0))
        elen = edge.length
        t = edge.normalized()
        n_out = Vector((t.y, -t.x, 0.0))
        mid = Vector(((ax + bx) * 0.5, (ay + by) * 0.5, 0.19))
        rot = Matrix((t, n_out, Vector((0, 0, 1)))).transposed()
        strip_len = min(elen * 0.56, 3.60)
        add_box(bm, mid + n_out * 0.012, (strip_len + 0.16, 0.045, 0.12), mat_idx=2, rot=rot)
        add_box(bm, mid + n_out * 0.028, (strip_len, 0.036, 0.065), mat_idx=3, rot=rot)

    # Twin stepped octagonal steel pedestals beneath LOX & CH4 tanks (single watertight multi-ring loft!)
    for sx in (-1.0, 1.0):
        tcx = sx * TANK_X
        p_oct1 = regular_poly_xy(tcx, TANK_Y, 2.55, 8, math.pi / 8)
        p_oct2 = regular_poly_xy(tcx, TANK_Y, 2.15, 8, math.pi / 8)
        ped_rings = [
            [(x, y, Z_DECK - 0.01) for (x, y) in p_oct1],
            [(x, y, 0.72) for (x, y) in p_oct1],
            [(x, y, 0.76) for (x, y) in p_oct2],
            [(x, y, 1.12) for (x, y) in p_oct2],
        ]
        add_loft(bm, ped_rings, closed_u=True, cap_start=True, cap_end=True, mat_idx=1, start_mat=2, end_mat=1)
        # Glowing amber base ring around each pedestal
        add_lathe_z(
            bm, (tcx, TANK_Y),
            [(2.48, 0.725), (2.54, 0.755), (2.54, 0.825), (2.48, 0.855)],
            segs=16, mat_idx=3,
        )

    objs.append(link_mesh("depot_plinth_foundation", bm, m_plinth, smooth=True, sharp_deg=32.0, detail=0))
    wall_hulls.append((outer_pts, 0.0, 2.6))
    wall_hulls.append((regular_poly_xy(-TANK_X, TANK_Y, 3.45, 8, math.pi / 8), 0.0, 6.5))
    wall_hulls.append((regular_poly_xy( TANK_X, TANK_Y, 3.45, 8, math.pi / 8), 0.0, 6.5))
    wall_hulls.append(([(-2.45, -5.35), (2.45, -5.35), (2.45, -1.55), (-2.45, -1.55)], 0.0, 3.8))

    # 2. Twin Insulated White/Titanium Spherical LOX & CH4 Cryogenic Storage Tanks
    m_tank = [mats["cryo_white"], mats["dark_armor"], mats["titanium"], mats["amber_led"], mats["charcoal_steel"]]
    bm = bmesh.new()
    for sx in (-1.0, 1.0):
        tcx = sx * TANK_X
        # Smooth 28-seg x 22-ring spherical profile with equatorial recessed warm amber ring channel!
        prof = []
        n_lat = 20
        for k in range(n_lat + 1):
            phi = -math.pi * 0.44 + math.pi * 0.88 * (k / n_lat)
            r = TANK_R * math.cos(phi)
            z = TANK_Z + TANK_R * math.sin(phi)
            if abs(phi) < 0.025:
                # Recessed equatorial status band
                prof.append((r * 0.996, z - 0.11, 1))
                prof.append((r * 0.985, z - 0.08, 3))
                prof.append((r * 0.985, z + 0.08, 3))
                prof.append((r * 0.996, z + 0.11, 1))
            else:
                prof.append((r, z, 0))
        rings = []
        ring_mats = []
        segs_u = 28
        for r, z, m_id in prof:
            rr = max(r, 0.05)
            rings.append([(tcx + rr * math.cos(math.tau * i / segs_u), TANK_Y + rr * math.sin(math.tau * i / segs_u), z) for i in range(segs_u)])
            ring_mats.append(m_id)

        def tank_mat(iv, iu, rm=ring_mats):
            # Subtle meridian titanium weld seams every 90 deg? Keep clean white/titanium body + dark bands + glowing equator
            if rm[iv] == 3 and rm[min(iv + 1, len(rm) - 1)] == 3:
                return 3
            if rm[iv] == 1 or rm[min(iv + 1, len(rm) - 1)] == 1:
                return 1
            return 0

        add_loft(bm, rings, closed_u=True, cap_start=True, cap_end=True, mat_fn=tank_mat, start_mat=1, end_mat=1)

        # Lower polar sump collar mating cleanly into pedestal
        add_lathe_z(bm, (tcx, TANK_Y), [(1.45, 1.05), (1.58, 1.48), (1.28, 1.62)], segs=16, mat_idx=1)
        # Upper polar bolted dome collar + circular inspection deck ring
        add_lathe_z(
            bm, (tcx, TANK_Y),
            [(1.58, 7.66), (1.64, 7.86), (1.56, 8.04), (1.25, 8.16), (0.95, 8.22)],
            segs=20, mat_idx=1,
        )
        add_cylinder(bm, (tcx, TANK_Y, 8.14), (tcx, TANK_Y, 8.32), 0.72, 0.64, segs=16, mat_idx=2)
        # Equatorial inner side manifold boss facing central pump house
        boss_p0 = (tcx - sx * (TANK_R - 0.12), TANK_Y - 0.65, TANK_Z)
        boss_p1 = (tcx - sx * (TANK_R + 0.36), TANK_Y - 0.82, TANK_Z)
        add_cylinder(bm, boss_p0, boss_p1, 0.46, 0.40, segs=12, mat_idx=1)
        # Secondary upper rear/inner return boss
        boss2_p0 = (tcx - sx * (TANK_R - 0.25), TANK_Y + 0.95, TANK_Z + 0.55)
        boss2_p1 = (tcx - sx * (TANK_R + 0.28), TANK_Y + 1.05, TANK_Z + 0.55)
        add_cylinder(bm, boss2_p0, boss2_p1, 0.36, 0.30, segs=12, mat_idx=1)

    objs.append(link_mesh("depot_cryo_tanks", bm, m_tank, smooth=True, sharp_deg=34.0, detail=0))

    # 3. Heavy Dark-Steel Blast-Shielded Structural Cradle Frames & Rear Armor Baffles
    m_cradle = [mats["dark_armor"], mats["charcoal_steel"], mats["titanium"], mats["amber_led"]]
    bm = bmesh.new()
    for sx in (-1.0, 1.0):
        tcx = sx * TANK_X
        # 4 sculpted sweeping armored exoskeleton petal-ribs cradling each spherical tank!
        for ang_deg in (40.0, 138.0, 222.0, 320.0):
            ang = math.radians(ang_deg)
            rad_dir = Vector((math.cos(ang), math.sin(ang), 0.0))
            tan_dir = Vector((-math.sin(ang), math.cos(ang), 0.0))
            # Sweep 13 stations from pedestal foot up around tank belly to upper polar flange
            rib_stations = [
                (1.98, 0.62, 0.50, 0.44),
                (2.26, 1.25, 0.46, 0.40),
                (2.88, 2.05, 0.42, 0.38),
                (3.52, 2.95, 0.40, 0.36),
                (3.74, 3.88, 0.38, 0.34),
                (3.72, 4.68, 0.36, 0.34),
                (3.56, 5.55, 0.34, 0.30),
                (3.16, 6.42, 0.32, 0.28),
                (2.50, 7.18, 0.30, 0.26),
                (1.62, 7.78, 0.34, 0.24),
            ]
            rings = []
            for r_s, z_s, w_s, d_s in rib_stations:
                c = Vector((tcx, TANK_Y, z_s)) + rad_dir * r_s
                hw, hd = w_s * 0.5, d_s * 0.5
                ch = 0.06
                # Chamfered octagonal cross-section for aerospace armor look
                prof_2d = [
                    (-hw + ch, -hd), (hw - ch, -hd), (hw, -hd + ch), (hw, hd - ch),
                    (hw - ch, hd), (-hw + ch, hd), (-hw, hd - ch), (-hw, -hd + ch),
                ]
                rings.append([tuple(c + tan_dir * u + rad_dir * v) for u, v in prof_2d])
            add_loft(bm, rings, closed_u=True, cap_start=True, cap_end=True, mat_idx=0, start_mat=1, end_mat=1)

            # Warm amber inset uplight strip nestled on lower outer rib flank
            led_pts = [Vector((tcx, TANK_Y, z_s)) + rad_dir * (r_s + d_s * 0.50) for (r_s, z_s, _, d_s) in rib_stations[1:6]]
            add_tube_polyline(bm, led_pts, 0.042, segs=6, mat_idx=3, cap=True)

            # Heavy bolted gusset collar tying rib base into octagonal plinth
            foot_c = Vector((tcx, TANK_Y, 0.88)) + rad_dir * 2.18
            rot_f = Matrix((rad_dir, tan_dir, Vector((0, 0, 1)))).transposed()
            add_box(bm, foot_c, (0.66, 0.64, 0.92), mat_idx=1, rot=rot_f, bevel=0.05)

        # Heavy armored horizontal blast-collar girder bracing outer flank of each sphere (Z = 3.55 m)
        flank_angs = [math.radians(a) for a in (range(-60, 65, 15) if sx > 0 else range(120, 245, 15))]
        g_pts = [Vector((tcx + 3.82 * math.cos(a), TANK_Y + 3.82 * math.sin(a), 3.65)) for a in flank_angs]
        add_tube_polyline(bm, g_pts, 0.16, segs=8, mat_idx=1, cap=True)

        # Sculpted faceted aerospace plume blast-deflector armor baffles (outer flanks + rear) with titanium stiffening ribs!
        bx = sx * 8.05
        # Trapezoidal faceted baffle profile extruded in X (0.34 m thick, tilted 11 deg outward at top)
        def add_baffle_panel(cx_b, cy_b, w_b, h_b, rot_b, thick=0.34):
            hw, hh = w_b * 0.5, h_b * 0.5
            ch_t = 0.68
            pts_2d = [(-hw, -hh), (hw, -hh), (hw, hh - ch_t), (hw - ch_t, hh), (-hw + ch_t, hh), (-hw, hh - ch_t)]
            c_v = Vector((cx_b, cy_b, Z_DECK + hh))
            r0 = [tuple(c_v + rot_b @ Vector((u, -thick * 0.5, v))) for u, v in pts_2d]
            r1 = [tuple(c_v + rot_b @ Vector((u,  thick * 0.5, v))) for u, v in pts_2d]
            add_loft(bm, [r0, r1], closed_u=True, cap_start=True, cap_end=True, mat_idx=0, start_mat=0, end_mat=0)
            # Twin horizontal brushed-titanium structural armor ribs + corner stiffening brackets on outer face!
            for rz_rel in (-hh * 0.35, hh * 0.28):
                add_box(bm, c_v + rot_b @ Vector((0.0, thick * 0.5 + 0.05, rz_rel)), (w_b * 0.84, 0.11, 0.22), mat_idx=2, rot=rot_b, bevel=0.02)
            add_box(bm, c_v + rot_b @ Vector((0.0, thick * 0.5 + 0.04, -hh * 0.04)), (w_b * 0.62, 0.08, 0.07), mat_idx=3, rot=rot_b)

        rot_side = Euler((math.radians(-10.0), 0.0, math.radians(-90.0 if sx > 0 else 90.0))).to_matrix()
        add_baffle_panel(bx, TANK_Y, 4.75, 3.65, rot_side)
        for by_rib in (-1.65, 0.0, 1.65):
            add_box(bm, (bx - sx * 0.34, TANK_Y + by_rib, 1.48), (0.56, 0.24, 2.10), mat_idx=1, bevel=0.03)
        # Rear blast shield behind each tank (Y = +5.62 m)
        rot_rear = Euler((math.radians(-11.0), 0.0, 0.0)).to_matrix()
        add_baffle_panel(tcx, 5.62, 5.05, 4.05, rot_rear)
        for rx_rib in (-1.75, 0.0, 1.75):
            add_box(bm, (tcx + rx_rib, 5.92, 1.52), (0.28, 0.62, 2.20), mat_idx=1, bevel=0.03)

    objs.append(link_mesh("depot_armor_cradles", bm, m_cradle, smooth=True, sharp_deg=34.0, detail=0))

    # 4. Central Armored Cryo-Manifold Pump House, Hazard Trim Hatch & Recessed Telemetry Console
    m_bunker = [
        mats["dark_armor"], mats["titanium"], mats["charcoal_steel"],
        mats["hazard_yellow"], mats["amber_led"], mats["telemetry_screen"], mats["cyan_led"],
    ]
    bm = bmesh.new()
    # Vaulted Direction B armored bunker hull (X in [-2.35, +2.35], Y in [-5.15, -1.65], Z in [0.42, 3.55])
    bx_prof = [
        (-2.35, 0.42), (-2.35, 1.85), (-2.12, 2.75), (-1.45, 3.36), (-0.55, 3.55),
        ( 0.55, 3.55), ( 1.45, 3.36), ( 2.12, 2.75), ( 2.35, 1.85), ( 2.35, 0.42),
    ]
    bunker_rings = [[(x, y, z) for (x, z) in bx_prof] for y in (-5.15, -4.98, -1.82, -1.65)]
    add_loft(bm, bunker_rings, closed_u=True, cap_start=True, cap_end=True, mat_idx=1, start_mat=0, end_mat=0)

    # 3 raised dark-gunmetal armored structural arch ribs straddling the pump house
    for y_rib in (-4.88, -3.40, -1.92):
        r_rings = []
        for dy in (-0.18, 0.18):
            ring = []
            for x, z in bx_prof:
                s = 1.055 if z > 0.45 else 1.035
                ring.append((x * s, y_rib + dy, 0.42 + (z - 0.42) * (1.045 if z > 0.45 else 1.0)))
            r_rings.append(ring)
        add_loft(bm, r_rings, closed_u=True, cap_start=True, cap_end=True, mat_idx=0)

    # Glowing warm amber contour arch framing front of pump house!
    arch_led_pts = [Vector((x * 0.94, -5.18, z * 0.95 + 0.14)) for (x, z) in bx_prof[1:-1]]
    add_tube_polyline(bm, arch_led_pts, 0.045, segs=6, mat_idx=4, cap=True)

    # Heavy Armored Service Hatch Door on front -Y face (X in [-0.72, +0.72], Z in [0.56, 2.48])
    add_box(bm, (0.0, -5.20, 1.52), (1.76, 0.22, 2.12), mat_idx=0, bevel=0.04)
    add_box(bm, (0.0, -5.27, 1.52), (1.36, 0.16, 1.82), mat_idx=2, bevel=0.03)
    add_box(bm, (0.0, -5.32, 1.52), (1.16, 0.12, 1.62), mat_idx=1, bevel=0.025)
    # Subtle yellow/black geometric hazard chevron trim framing the armored hatch!
    add_hazard_bar(bm, Vector((-0.82, -5.31, 0.56)), Vector((-0.82, -5.31, 2.48)), Vector((0, -1, 0)), 0.11, 0.04, 10, 3, 2)
    add_hazard_bar(bm, Vector(( 0.82, -5.31, 0.56)), Vector(( 0.82, -5.31, 2.48)), Vector((0, -1, 0)), 0.11, 0.04, 10, 3, 2)
    add_hazard_bar(bm, Vector((-0.88, -5.31, 2.52)), Vector(( 0.88, -5.31, 2.52)), Vector((0, -1, 0)), 0.11, 0.04, 9, 3, 2)
    # Door locking wheel, hinges & overhead amber porch light
    add_valve_wheel(bm, Vector((0.0, -5.36, 1.52)), Vector((0.0, -1.0, 0.0)), wheel_r=0.22, mat_body=0, mat_wheel=2)
    for hz in (0.95, 2.05):
        add_box(bm, (-0.64, -5.36, hz), (0.14, 0.08, 0.20), mat_idx=0, bevel=0.015)
    add_box(bm, (0.0, -5.29, 2.74), (0.92, 0.12, 0.10), mat_idx=4)

    # Recessed Telemetry Gauge Console on front-left armored bay (X = -1.62, Y = -5.18, Z = 1.15..2.22)
    add_box(bm, (-1.62, -5.22, 1.68), (1.02, 0.34, 1.08), mat_idx=0, bevel=0.03)
    # Recessed dark steel bay back + angled titanium instrument fascia + protective glare hood!
    add_box(bm, (-1.62, -5.33, 1.68), (0.86, 0.08, 0.88), mat_idx=2)
    add_box(bm, (-1.62, -5.38, 2.18), (1.02, 0.28, 0.08), mat_idx=0, rot=Euler((math.radians(-14.0), 0, 0)).to_matrix(), bevel=0.015)
    # Glowing telemetry screen + dual LOX/CH4 cyan & amber pressure gauge LED strips!
    add_box(bm, (-1.72, -5.39, 1.80), (0.48, 0.05, 0.40), mat_idx=5)
    add_box(bm, (-1.34, -5.39, 1.80), (0.07, 0.05, 0.42), mat_idx=6)  # LOX cyan bar
    add_box(bm, (-1.24, -5.39, 1.74), (0.07, 0.05, 0.30), mat_idx=4)  # CH4 amber bar
    # Physical lower gauge dials & protective grab rail
    for gx in (-1.86, -1.62, -1.38):
        add_cylinder(bm, (gx, -5.36, 1.38), (gx, -5.44, 1.38), 0.065, 0.058, segs=10, mat_idx=1)
        add_cylinder(bm, (gx, -5.43, 1.38), (gx, -5.45, 1.38), 0.042, 0.042, segs=10, mat_idx=6 if gx < -1.5 else 4)
    # Matching right-side intake louver grille (X = +1.62, Y = -5.22, Z = 1.68)
    add_box(bm, (1.62, -5.22, 1.68), (0.96, 0.24, 0.92), mat_idx=0, bevel=0.03)
    for lz in np.linspace(1.36, 2.00, 5):
        add_box(bm, (1.62, -5.34, float(lz)), (0.76, 0.10, 0.06), mat_idx=1, rot=Euler((math.radians(24.0), 0, 0)).to_matrix())

    # Top circular bolted cryo-manifold turret block on bunker roof (Z = 3.45..3.88)
    add_box(bm, (0.0, -2.75, 3.66), (2.25, 1.95, 0.44), mat_idx=0, bevel=0.05)
    for mx in (-0.64, 0.64):
        for my in (-3.22, -2.28):
            add_cylinder(bm, (mx, my, 3.85), (mx, my, 4.18), 0.34, 0.32, segs=12, mat_idx=2)
            add_cylinder(bm, (mx, my, 3.98), (mx, my, 4.08), 0.36, 0.36, segs=12, mat_idx=4)

    objs.append(link_mesh("depot_manifold_bunker", bm, m_bunker, smooth=True, sharp_deg=32.0, detail=0))

    # 5. Precision Cryo-Piping Manifolds, Rear Equalizer Accumulators & Top Relief Vent Masts
    m_pipe = [mats["titanium"], mats["dark_armor"], mats["charcoal_steel"], mats["amber_led"], mats["hazard_yellow"]]
    bm = bmesh.new()
    for sx in (-1.0, 1.0):
        tcx = sx * TANK_X
        # Primary front overhead cryo-transfer trunk (LOX / CH4 -> bunker manifold turret)
        add_smooth_pipe(
            bm,
            [
                (tcx - sx * (TANK_R + 0.20), TANK_Y - 0.78, TANK_Z),
                (sx * 2.05, -2.15, TANK_Z),
                (sx * 0.64, -3.22, TANK_Z),
                (sx * 0.64, -3.22, 4.02),
            ],
            radius=0.22, bend_r=0.48, bend_segs=5, tube_segs=12, mat_idx=0, flange_mat=1,
        )
        # Secondary upper cryo-return / boil-off line
        add_smooth_pipe(
            bm,
            [
                (tcx - sx * (TANK_R + 0.14), TANK_Y + 1.02, TANK_Z + 0.55),
                (sx * 1.48, -1.05, TANK_Z + 0.55),
                (sx * 0.64, -2.28, TANK_Z + 0.55),
                (sx * 0.64, -2.28, 4.02),
            ],
            radius=0.16, bend_r=0.42, bend_segs=5, tube_segs=10, mat_idx=0, flange_mat=1,
        )
        # Top polar relief U-bend piping + slim telemetry/vent mast reaching EXACT Z = 9.500 m!
        add_smooth_pipe(
            bm,
            [
                (tcx - 0.32, TANK_Y, 8.15),
                (tcx - 0.32, TANK_Y, 8.88),
                (tcx + 0.34, TANK_Y, 8.88),
                (tcx + 0.34, TANK_Y, 8.15),
            ],
            radius=0.11, bend_r=0.22, bend_segs=4, tube_segs=10, mat_idx=0, flange_mat=1,
        )
        add_cylinder(bm, (tcx + sx * 0.58, TANK_Y + 0.32, 8.05), (tcx + sx * 0.58, TANK_Y + 0.32, 9.42), 0.048, 0.032, segs=8, mat_idx=0)
        add_cylinder(bm, (tcx + sx * 0.58, TANK_Y + 0.32, 9.40), (tcx + sx * 0.58, TANK_Y + 0.32, 9.500), 0.056, 0.042, segs=8, mat_idx=3)
        add_cylinder(bm, (tcx + sx * 0.42, TANK_Y - 0.40, 8.05), (tcx + sx * 0.42, TANK_Y - 0.40, 9.08), 0.036, 0.026, segs=8, mat_idx=1)

    # Rear Cryo Cross-Tie Equalizer & Twin Vertical Buffer Subcooler Canisters (Y = +3.65 m)
    add_smooth_pipe(
        bm,
        [
            (-TANK_X + 1.85, TANK_Y + 2.55, 3.85),
            (-1.45, 3.65, 3.85),
            ( 1.45, 3.65, 3.85),
            ( TANK_X - 1.85, TANK_Y + 2.55, 3.85),
        ],
        radius=0.17, bend_r=0.38, bend_segs=4, tube_segs=10, mat_idx=0, flange_mat=1,
    )
    add_box(bm, (0.0, 3.65, 0.62), (3.10, 1.55, 0.42), mat_idx=1, bevel=0.04)
    for sx in (-0.82, 0.82):
        add_lathe_z(
            bm, (sx, 3.65),
            [(0.52, 0.80), (0.58, 1.02), (0.58, 3.55), (0.48, 3.88), (0.24, 4.02)],
            segs=16, mat_idx=0,
        )
        add_cylinder(bm, (sx, 3.65, 2.25), (sx, 3.65, 2.42), 0.62, 0.62, segs=16, mat_idx=1)
        add_cylinder(bm, (sx, 3.65, 3.30), (sx, 3.65, 3.40), 0.61, 0.61, segs=16, mat_idx=3)

    objs.append(link_mesh("depot_cryo_piping", bm, m_pipe, smooth=True, sharp_deg=34.0, detail=0))

    # 6. Service Walkways, Industrial Access Stair, Safety Guardrails & Valve Wheels (detail=2)
    m_walk = [mats["dark_armor"], mats["titanium"], mats["hazard_yellow"], mats["amber_led"], mats["charcoal_steel"]]
    bm = bmesh.new()
    # Left & Right inspection walkways flanking the central bunker (Z = 2.06..2.20 m)
    for sx in (-1.0, 1.0):
        wx0, wx1 = (2.28, 4.18) if sx > 0 else (-4.18, -2.28)
        wcx = 0.5 * (wx0 + wx1)
        add_box(bm, (wcx, -3.55, 2.12), (abs(wx1 - wx0), 2.10, 0.14), mat_idx=0, bevel=0.02)
        add_box(bm, (wcx, -4.58, 2.22), (abs(wx1 - wx0), 0.06, 0.10), mat_idx=2)  # yellow safety toe-kick
        # Support steel legs grounded into plinth Z = 0.42
        for lx in (wx0 + 0.18, wx1 - 0.18):
            for ly in (-4.42, -2.68):
                add_cylinder(bm, (lx, ly, Z_DECK), (lx, ly, 2.08), 0.085, 0.075, segs=8, mat_idx=0)
        # Handrails around outer perimeter (leave stair entry open on right -Y front!)
        if sx < 0:
            add_railing(bm, [(wx0, -4.55), (wx1, -4.55), (wx1, -2.55), (wx0, -2.55)], 2.19, height=1.02, mat_idx=1)
        else:
            add_railing(bm, [(wx0, -2.55), (wx1, -2.55), (wx1, -4.55), (wx1 - 0.55, -4.55)], 2.19, height=1.02, mat_idx=1)

    # Solid industrial steel access stair descending from right walkway (X = 2.45..3.52, Y = -4.55..-6.35)
    st_x0, st_x1 = 2.48, 3.56
    st_y0, st_y1 = -4.55, -6.32
    st_z0, st_z1 = 2.14, Z_DECK
    n_steps = 9
    for k in range(n_steps):
        t0 = k / n_steps
        t1 = (k + 1) / n_steps
        yc = st_y0 + (st_y1 - st_y0) * (t0 + t1) * 0.5
        zc = st_z0 + (st_z1 - st_z0) * t1
        add_box(bm, ((st_x0 + st_x1) * 0.5, yc, zc), (st_x1 - st_x0, 0.24, 0.065), mat_idx=0, bevel=0.01)
        add_box(bm, ((st_x0 + st_x1) * 0.5, yc - 0.11, zc + 0.01), (st_x1 - st_x0 - 0.08, 0.03, 0.025), mat_idx=3)
    # Angled stair stringers + twin handrails
    for sx_s in (st_x0 - 0.04, st_x1 + 0.04):
        p_top = Vector((sx_s, st_y0, st_z0))
        p_bot = Vector((sx_s, st_y1, st_z1))
        d_st = p_bot - p_top
        ang_x = math.atan2(d_st.z, -d_st.y)
        add_box(bm, (p_top + p_bot) * 0.5 - Vector((0, 0, 0.08)), (0.08, d_st.length + 0.15, 0.22), mat_idx=0, rot=Euler((-ang_x, 0, 0)).to_matrix())
        add_tube_polyline(bm, [p_top + Vector((0, 0, 1.02)), p_bot + Vector((0, 0, 1.02))], 0.026, segs=6, mat_idx=1)
        add_cylinder(bm, p_top, p_top + Vector((0, 0, 1.02)), 0.022, 0.022, segs=6, mat_idx=1)
        add_cylinder(bm, p_bot, p_bot + Vector((0, 0, 1.02)), 0.022, 0.022, segs=6, mat_idx=1)

    # Top circular safety guardrails around both spherical tank crowns + 4 solid valve handwheels!
    for sx in (-1.0, 1.0):
        tcx = sx * TANK_X
        ring_xy = regular_poly_xy(tcx, TANK_Y, 1.48, 12)
        add_railing(bm, ring_xy, 7.98, height=0.92, mat_idx=1, closed=True, post_step=1.6)
        add_valve_wheel(bm, Vector((sx * 1.45, -2.75, TANK_Z + 0.20)), Vector((0.0, 0.0, 1.0)), wheel_r=0.34, mat_body=0, mat_wheel=2)
        add_valve_wheel(bm, Vector((sx * 1.15, -1.65, TANK_Z + 0.70)), Vector((0.0, 0.0, 1.0)), wheel_r=0.28, mat_body=0, mat_wheel=1)

    objs.append(link_mesh("depot_catwalk_valves", bm, m_walk, smooth=True, sharp_deg=34.0, detail=2))

    # 7. Micro Fasteners & Flange Bolts (detail=3)
    bm = bmesh.new()
    for sx in (-1.0, 1.0):
        tcx = sx * TANK_X
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            add_hex_bolt(bm, (tcx + 2.32 * math.cos(a), TANK_Y + 2.32 * math.sin(a), 0.72), r=0.055, h=0.045, mat_idx=0)
            add_hex_bolt(bm, (tcx + 1.44 * math.cos(a), TANK_Y + 1.44 * math.sin(a), 8.04), r=0.042, h=0.036, mat_idx=0)
    for (x, y) in outer_pts:
        ang = math.atan2(y, x)
        add_hex_bolt(bm, (x - math.cos(ang) * 0.28, y - math.sin(ang) * 0.28, 0.51), r=0.065, h=0.05, mat_idx=0)
    objs.append(link_mesh("depot_bolts", bm, [mats["titanium"]], smooth=False, detail=3))

    return objs, wall_hulls


# ---------------------------------------------------------------------------
# MODEL 2: `regolith_plant` (~20.0 x 12.0 x 8.5 m, <= 24,000 tris LOD0)
# ---------------------------------------------------------------------------
def build_regolith_plant(mats: dict[str, bpy.types.Material]) -> tuple[list[bpy.types.Object], list[tuple]]:
    """Build Direction B compact ISRU regolith sintering & oxygen extraction facility."""
    objs: list[bpy.types.Object] = []
    wall_hulls: list[tuple] = []

    HX, HY = 10.00, 6.00
    Z_DECK = 0.38

    # 1. Heavy Armored Foundation Plinth (exact 20.0 x 12.0 m, Z = 0.000..0.380, single watertight loft!)
    HX, HY = 9.96, 5.96
    m_plinth = [mats["lunar_plinth"], mats["dark_armor"], mats["charcoal_steel"], mats["amber_led"], mats["hazard_yellow"]]
    bm = bmesh.new()
    outer_pts = chamfered_rect_xy(HX, HY, 1.05)
    inner_pts = chamfered_rect_xy(HX - 0.14, HY - 0.14, 0.96)
    deck_pts = chamfered_rect_xy(HX - 0.45, HY - 0.45, 0.80)
    plinth_rings = [
        [(x, y, 0.000) for (x, y) in outer_pts],
        [(x, y, 0.310) for (x, y) in outer_pts],
        [(x, y, Z_DECK) for (x, y) in inner_pts],
    ]
    add_loft(bm, plinth_rings, closed_u=True, cap_start=True, cap_end=True, mat_idx=1, start_mat=2, end_mat=1)
    add_prism_xy(bm, deck_pts, 0.355, Z_DECK + 0.008, mat_idx=0, top_mat=0, bot_mat=2)

    # Flush warm amber perimeter markers along -Y front and +Y rear curbs
    for y_s in (-HY, HY):
        sy = -1.0 if y_s < 0 else 1.0
        for xm in (-6.5, -2.0, 2.5, 6.8):
            add_box(bm, (xm, y_s + sy * 0.015, 0.19), (2.25, 0.05, 0.11), mat_idx=2)
            add_box(bm, (xm, y_s + sy * 0.032, 0.19), (2.05, 0.04, 0.06), mat_idx=3)
    for x_s in (-HX, HX):
        sx = -1.0 if x_s < 0 else 1.0
        for ym in (-2.4, 2.4):
            add_box(bm, (x_s + sx * 0.015, ym, 0.19), (0.05, 2.15, 0.11), mat_idx=2)
            add_box(bm, (x_s + sx * 0.032, ym, 0.19), (0.04, 1.95, 0.06), mat_idx=3)

    objs.append(link_mesh("plant_plinth_foundation", bm, m_plinth, smooth=True, sharp_deg=32.0, detail=0))
    wall_hulls.append((outer_pts, 0.0, 2.8))

    # 2. Heavy Armored Processing Vault Housing (Direction B ribs + sintered regolith crown armor)
    #    Cleanly frames the recessed monitoring bay opening (X in [-3.85, -1.15], Z in [1.15, 2.65])
    #    and the open front-center rotary sintering kiln gallery (X in [-2.35, +2.85], Z in [3.05, 6.95])!
    m_vault = [
        mats["dark_armor"], mats["titanium"], mats["charcoal_steel"],
        mats["sintered_regolith"], mats["amber_led"], mats["hazard_yellow"],
    ]
    bm = bmesh.new()

    # Main Rear Armored Equipment Hall (solid behind kiln gallery & monitoring bay: X in [-4.55, +4.25], Y in [-0.55, +5.25])
    # Vaulted arched profile along Y extruded along X from -4.55 to +4.25 (peak hits EXACT Z = 8.35 m; ribs hit 8.48 m!)
    x_stations = [
        (-4.55, 5.72, 0.00),
        (-3.65, 6.08, 0.00),
        (-2.25, 6.82, 0.00),
        (-0.50, 7.78, 0.00),
        ( 1.25, 8.32, 0.00),
        ( 2.85, 8.26, 0.00),
        ( 4.25, 7.58, 0.00),
    ]
    # Vaulted roof canopy sweeps forward over the kiln gallery to Y = -3.65 m!
    roof_rings = []
    for x_s, z_peak, _ in x_stations:
        y_f, y_b = -3.75, 5.30
        z_f, z_b = 4.95 if x_s < -2.2 else 5.55, 0.38
        outer = [
            (x_s, y_f, z_f),
            (x_s, -2.55, z_f + (z_peak - z_f) * 0.56),
            (x_s, -0.75, z_f + (z_peak - z_f) * 0.90),
            (x_s,  1.20, z_peak),
            (x_s,  3.25, z_peak * 0.92),
            (x_s,  4.65, z_peak * 0.68),
            (x_s,  y_b,  3.20),
            (x_s,  y_b,  z_b),
        ]
        inner = [
            (x_s, -0.55, z_b),
            (x_s, -0.55, 3.15),
            (x_s, -0.55, z_peak - 0.65),
            (x_s, -2.15, z_f + (z_peak - z_f) * 0.52 - 0.42),
            (x_s, y_f + 0.18, z_f - 0.32),
        ]
        roof_rings.append(outer + inner)

    def vault_mat(iv, iu):
        if 1 <= iu <= 4:
            return 3
        if iu in (9, 10, 11):
            return 1
        return 0

    add_loft(bm, roof_rings, closed_u=True, cap_start=True, cap_end=True, mat_fn=vault_mat, start_mat=1, end_mat=0)

    # 5 Heavy Bolted Direction B Structural Arch Ribs straddling the regolith-armored vault (peak Z <= 8.500 m exact!)
    for x_rib, z_peak in ((-4.35, 5.76), (-2.35, 6.72), (-0.15, 7.90), (2.05, 8.36), (4.08, 7.66)):
        y_f = -3.86
        z_f = 4.92 if x_rib < -2.0 else 5.50
        rib_curve = [
            (y_f, z_f),
            (-2.55, z_f + (z_peak - z_f) * 0.58 + 0.08),
            (-0.75, z_f + (z_peak - z_f) * 0.92 + 0.11),
            ( 1.20, z_peak),
            ( 3.25, z_peak * 0.92 + 0.08),
            ( 4.68, z_peak * 0.69 + 0.06),
            ( 5.38, 3.20),
            ( 5.38, Z_DECK),
        ]
        pts_v = [Vector((x_rib, y, z)) for (y, z) in rib_curve]
        r_rings = []
        for idx, p in enumerate(pts_v):
            t = (pts_v[min(idx + 1, len(pts_v) - 1)] - pts_v[max(idx - 1, 0)]).normalized()
            n_out = Vector((0.0, t.z, -t.y)).normalized()
            if n_out.z < 0 and p.z > 4.0:
                n_out = -n_out
            if p.y > 4.8 and n_out.y < 0:
                n_out = -n_out
            hw = 0.21
            d_in, d_out = -0.22, 0.12
            r_rings.append([
                tuple(p + Vector((-hw, 0, 0)) + n_out * d_in),
                tuple(p + Vector(( hw, 0, 0)) + n_out * d_in),
                tuple(p + Vector(( hw, 0, 0)) + n_out * d_out),
                tuple(p + Vector((-hw, 0, 0)) + n_out * d_out),
            ])
        add_loft(bm, r_rings, closed_u=True, cap_start=True, cap_end=True, mat_idx=0, start_mat=2, end_mat=2)

    # Front Left & Lower Armored Bunker Walls enclosing Recessed Monitoring Bay cleanly (with 8mm overlaps so ZERO T-edges!)
    add_box(bm, (-4.17, -2.25, 2.665), (0.78, 3.42, 4.58), mat_idx=0, bevel=0.04)
    add_box(bm, (-2.50, -2.26, 0.800), (2.60, 3.38, 0.85), mat_idx=0, bevel=0.03)
    add_box(bm, (0.24,  -2.24, 2.835), (8.06, 3.44, 0.51), mat_idx=0, bevel=0.03)
    add_box(bm, (1.52,  -2.25, 1.480), (5.48, 3.36, 2.21), mat_idx=1, bevel=0.03)
    # Upper-left intake bulkhead enclosing conveyor entry (leaves upper viewport slit X in [-3.72, -2.18], Z in [4.42, 4.98] open!)
    add_box(bm, (-3.36, -2.26, 3.745), (2.42, 3.38, 1.35), mat_idx=0, bevel=0.03)
    add_box(bm, (-3.36, -2.26, 5.185), (2.42, 3.38, 0.42), mat_idx=0, bevel=0.03)
    add_box(bm, (-4.14, -2.24, 4.700), (0.84, 3.42, 0.60), mat_idx=0, bevel=0.02)
    # Right side structural wing pier supporting right edge of kiln arch
    add_box(bm, (3.85,  -2.18, 4.640), (0.82, 3.26, 3.14), mat_idx=0, bevel=0.04)

    # Direction B Brushed-Titanium Armor Wall Panels & Structural Buttresses on Left (-X) & Front Bulkheads!
    for y_pan in (-2.95, -1.15, 0.95, 3.15):
        add_box(bm, (-4.60, y_pan, 2.65), (0.14, 1.68, 3.45), mat_idx=1, bevel=0.03)
    for y_rib_l in (-3.85, -2.05, -0.10, 2.05, 4.15):
        add_box(bm, (-4.66, y_rib_l, 2.45), (0.24, 0.22, 4.10), mat_idx=0, bevel=0.025)
    # Subtle exterior equipment manifold & junction cabinet on lower-left bunker flank
    add_box(bm, (-4.64, -3.10, 1.45), (0.28, 0.92, 1.25), mat_idx=2, bevel=0.025)
    add_box(bm, (-4.78, -3.10, 1.85), (0.04, 0.68, 0.08), mat_idx=4)

    # Heavy Chamfered Dark-Steel Window Embrasure Frame & Vertical Mullions around Main Monitoring Bay Viewport
    add_box(bm, (-2.50, -3.90, 2.63), (2.78, 0.42, 0.14), mat_idx=2, bevel=0.02)
    add_box(bm, (-2.50, -3.88, 1.18), (2.78, 0.36, 0.12), mat_idx=2, bevel=0.02)
    add_box(bm, (-3.83, -3.88, 1.90), (0.14, 0.36, 1.48), mat_idx=2, bevel=0.02)
    add_box(bm, (-1.17, -3.88, 1.90), (0.14, 0.36, 1.48), mat_idx=2, bevel=0.02)
    for mx in (-2.93, -2.07):
        add_box(bm, (mx, -3.76, 1.90), (0.09, 0.18, 1.38), mat_idx=2, bevel=0.01)
    # Upper observation viewport embrasure (X in [-3.72, -2.18], Z in [4.42, 4.98], glass at Y = -3.84)
    add_box(bm, (-2.95, -3.94, 5.01), (1.70, 0.28, 0.09), mat_idx=2, bevel=0.015)
    add_box(bm, (-2.95, -3.94, 4.39), (1.70, 0.28, 0.09), mat_idx=2, bevel=0.015)
    add_box(bm, (-2.95, -3.88, 4.70), (0.08, 0.14, 0.58), mat_idx=2)

    # Armored Double Maintenance Airlock Door (shifted cleanly to X = -0.82..+0.42 so ZERO overlap with yellow stair!)
    add_box(bm, (-0.20, -3.96, 1.41), (1.44, 0.18, 1.96), mat_idx=0, bevel=0.03)
    add_box(bm, (-0.52, -4.03, 1.41), (0.58, 0.10, 1.72), mat_idx=2, bevel=0.02)
    add_box(bm, ( 0.12, -4.03, 1.41), (0.58, 0.10, 1.72), mat_idx=2, bevel=0.02)
    add_hazard_bar(bm, Vector((-0.92, -4.07, 2.42)), Vector((0.52, -4.07, 2.42)), Vector((0, -1, 0)), 0.10, 0.04, 8, 5, 2)
    add_box(bm, (-0.20, -4.00, 2.54), (0.96, 0.10, 0.08), mat_idx=4)

    # Glowing Amber Arch Soffit Accent Strip lining the front kiln gallery brow!
    brow_pts = [Vector((x_s, -3.72, (4.82 if x_s < -2.2 else 5.42))) for (x_s, _, _) in x_stations]
    add_tube_polyline(bm, brow_pts, 0.055, segs=6, mat_idx=4, cap=True)
    for lx in (-1.20, 0.85, 2.65):
        add_box(bm, (lx, -1.85, 6.25), (1.35, 0.24, 0.08), mat_idx=4)

    objs.append(link_mesh("plant_vault_armor", bm, m_vault, smooth=True, sharp_deg=34.0, detail=0))

    # 3. Recessed Amber-Lit Monitoring Bay Interior (real 3D consoles & glowing ceiling behind arch_glass!)
    m_int = [mats["interior_bay"], mats["dark_armor"], mats["titanium"], mats["amber_led"], mats["cyan_led"], mats["telemetry_screen"]]
    bm = bmesh.new()
    # Main recessed monitoring bay cavity (X in [-3.78, -1.22], Y in [-3.70, -1.95], Z in [1.22, 2.58])
    # Solid interior liner box panels (back wall, floor, ceiling, left/right reveals)
    add_box(bm, (-2.50, -1.90, 1.90), (2.68, 0.14, 1.48), mat_idx=0)  # Back wall
    add_box(bm, (-2.50, -2.82, 1.18), (2.68, 1.88, 0.10), mat_idx=1)  # Floor slab
    add_box(bm, (-2.50, -2.82, 2.61), (2.68, 1.88, 0.10), mat_idx=0)  # Ceiling slab
    add_box(bm, (-3.80, -2.82, 1.90), (0.10, 1.88, 1.48), mat_idx=0)  # Left reveal
    add_box(bm, (-1.20, -2.82, 1.90), (0.10, 1.88, 1.48), mat_idx=0)  # Right reveal
    # Warm amber recessed ceiling cove strips lighting the monitoring bay!
    add_box(bm, (-2.50, -3.28, 2.52), (2.36, 0.22, 0.07), mat_idx=3)
    add_box(bm, (-2.50, -2.35, 2.52), (2.36, 0.22, 0.07), mat_idx=3)
    add_box(bm, (-2.50, -2.02, 2.34), (2.20, 0.08, 0.12), mat_idx=3)  # Rear warm valance strip
    # Angled telemetry control desk + 3 glowing cyan screens + side server rack!
    add_box(bm, (-2.50, -2.85, 1.42), (2.15, 0.72, 0.42), mat_idx=1, bevel=0.02)
    add_box(bm, (-2.50, -2.98, 1.66), (2.10, 0.48, 0.06), mat_idx=2)
    for sx_m in (-3.12, -2.50, -1.88):
        rot_m = Euler((math.radians(-22.0), 0.0, 0.0)).to_matrix()
        add_box(bm, (sx_m, -2.76, 1.92), (0.50, 0.07, 0.34), mat_idx=1, rot=rot_m, bevel=0.01)
        add_box(bm, (sx_m, -2.80, 1.92), (0.44, 0.04, 0.28), mat_idx=5, rot=rot_m)
    # Rear ISRU monitoring cabinet with glowing cyan & amber LED diagnostic bars
    add_box(bm, (-2.50, -2.14, 1.82), (1.85, 0.34, 1.15), mat_idx=1, bevel=0.02)
    for rx in (-3.10, -2.50, -1.90):
        add_box(bm, (rx, -2.32, 2.02), (0.36, 0.04, 0.07), mat_idx=4)
        add_box(bm, (rx, -2.32, 1.88), (0.28, 0.04, 0.06), mat_idx=3)

    # Upper observation bay warm-lit interior backing (X in [-3.72, -2.18], Y in [-3.82, -2.95], Z in [4.42, 4.98])
    add_box(bm, (-2.95, -2.92, 4.70), (1.62, 0.14, 0.64), mat_idx=0)
    add_box(bm, (-2.95, -3.38, 4.99), (1.62, 0.94, 0.08), mat_idx=0)
    add_box(bm, (-2.95, -3.38, 4.41), (1.62, 0.94, 0.08), mat_idx=1)
    add_box(bm, (-2.95, -3.45, 4.92), (1.42, 0.18, 0.06), mat_idx=3)  # Warm amber top glow

    objs.append(link_mesh("plant_monitoring_bay_interior", bm, m_int, smooth=True, sharp_deg=34.0, detail=0))

    # 4. Strictly Planar `arch_glass` Monitoring Bay Viewports (warp = 0.000 mm exact!)
    bm = bmesh.new()
    # Main 3-pane vertical planar viewport at EXACT Y = -3.720
    for (x0, x1) in ((-3.76, -2.97), (-2.89, -2.11), (-2.03, -1.24)):
        v0 = bm.verts.new((x0, -3.720, 1.240))
        v1 = bm.verts.new((x1, -3.720, 1.240))
        v2 = bm.verts.new((x1, -3.720, 2.560))
        v3 = bm.verts.new((x0, -3.720, 2.560))
        f = bm.faces.new((v0, v1, v2, v3))
        f.material_index = 0
    # Upper 2-pane vertical planar viewport at EXACT Y = -3.840
    for (x0, x1) in ((-3.70, -2.99), (-2.91, -2.20)):
        v0 = bm.verts.new((x0, -3.840, 4.435))
        v1 = bm.verts.new((x1, -3.840, 4.435))
        v2 = bm.verts.new((x1, -3.840, 4.965))
        v3 = bm.verts.new((x0, -3.840, 4.965))
        f = bm.faces.new((v0, v1, v2, v3))
        f.material_index = 0
    objs.append(link_mesh("plant_monitoring_glass", bm, [mats["arch_glass"]], smooth=False, uv_scale=0.5, detail=0))

    # 5. Heavy Armored Regolith Intake Hopper (-X) & Rigid Inclined Enclosed Conveyor Chute
    m_hop = [mats["dark_armor"], mats["titanium"], mats["charcoal_steel"], mats["sintered_regolith"], mats["amber_led"]]
    bm = bmesh.new()
    # Faceted flared trapezoidal hopper bin (X in [-9.92, -7.22], Y in [-3.45, -0.45], Z = 1.05..2.75 m)
    h_cx, h_cy = -8.58, -1.95
    bot_h = chamfered_rect_xy(0.88, 0.92, 0.24)
    top_h = chamfered_rect_xy(1.36, 1.48, 0.36)
    bot_h_w = [(h_cx + x, h_cy + y) for (x, y) in bot_h]
    top_h_w = [(h_cx + x, h_cy + y) for (x, y) in top_h]
    add_frustum_xy(bm, bot_h_w, 1.05, top_h_w, 2.58, mat_idx=0, top_mat=2, bot_mat=2)
    # Thick armored top lip collar framing hopper mouth
    lip_out = [(h_cx + x * 1.06, h_cy + y * 1.06) for (x, y) in top_h]
    add_prism_xy(bm, lip_out, 2.56, 2.74, mat_idx=1, top_mat=0, bot_mat=2)
    # Sculpted mound of dark raw lunar regolith ore resting inside hopper mouth (Z = 2.45..3.05 m)
    ore_rings = [
        [(h_cx + x * 0.96, h_cy + y * 0.96, 2.66) for (x, y) in top_h],
        [(h_cx + x * 0.72, h_cy + y * 0.70, 2.92 + 0.06 * math.sin(i * 1.7)) for i, (x, y) in enumerate(top_h)],
        [(h_cx + x * 0.32, h_cy + y * 0.30, 3.06 + 0.04 * math.cos(i * 2.1)) for i, (x, y) in enumerate(top_h)],
    ]
    add_loft(bm, ore_rings, closed_u=True, cap_start=True, cap_end=True, mat_idx=3)

    # 4 heavy splayed armored hopper support legs anchored solidly to Z = Z_DECK (0.38 m) + amber beacon strips!
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            p_foot = Vector((h_cx + sx * 1.18, h_cy + sy * 1.24, Z_DECK))
            p_knee = Vector((h_cx + sx * 0.88, h_cy + sy * 0.94, 1.42))
            add_cylinder(bm, p_foot, p_knee, 0.22, 0.18, segs=8, mat_idx=0)
            add_box(bm, (p_foot.x, p_foot.y, Z_DECK + 0.12), (0.58, 0.58, 0.24), mat_idx=2, bevel=0.03)
            # Corner external armor fin rib + amber strip
            p_top = Vector((h_cx + sx * 1.26, h_cy + sy * 1.34, 2.58))
            add_cylinder(bm, p_knee, p_top, 0.15, 0.13, segs=8, mat_idx=0)
            add_cylinder(bm, p_knee + Vector((sx * 0.10, sy * 0.10, 0.08)), p_top + Vector((sx * 0.10, sy * 0.10, -0.10)), 0.04, 0.04, segs=6, mat_idx=4)

    # Rigid Armored Enclosed Inclined Conveyor Chute feeding hopper -> main processing vault!
    # Runs cleanly from (-7.65, -1.95, 1.55) up to (-3.65, -1.95, 4.18) (angle ~33 deg)
    c_p0 = Vector((-7.75, -1.95, 1.50))
    c_p1 = Vector((-3.60, -1.95, 4.15))
    c_dir = (c_p1 - c_p0).normalized()
    c_len = (c_p1 - c_p0).length
    c_ang = math.atan2(c_dir.z, c_dir.x)
    c_rot = Euler((0.0, -c_ang, 0.0)).to_matrix()
    c_mid = (c_p0 + c_p1) * 0.5
    # Heavy dark-steel conveyor box girder spine + beveled titanium top hood + side amber flow strips!
    add_box(bm, c_mid, (c_len, 1.18, 0.42), mat_idx=0, rot=c_rot, bevel=0.04)
    add_box(bm, c_mid + Vector((-c_dir.z, 0.0, c_dir.x)) * 0.36, (c_len - 0.12, 1.04, 0.46), mat_idx=1, rot=c_rot, bevel=0.06)
    # 5 bolted dark-steel structural shroud ribs + side amber indicator strips along conveyor!
    for k in range(5):
        t = 0.12 + 0.19 * k
        rp = c_p0.lerp(c_p1, t)
        add_box(bm, rp + Vector((-c_dir.z, 0.0, c_dir.x)) * 0.22, (0.20, 1.28, 0.88), mat_idx=0, rot=c_rot, bevel=0.025)
    for sy in (-0.61, 0.61):
        add_box(bm, c_mid + Vector((0.0, sy, 0.06)), (c_len * 0.84, 0.05, 0.075), mat_idx=4, rot=c_rot)
    # 2 sturdy A-frame dark-steel support stanchions grounded on Z_DECK (0.38 m)
    for t_pier in (0.34, 0.68):
        pp = c_p0.lerp(c_p1, t_pier)
        for sy in (-0.50, 0.50):
            add_cylinder(bm, (pp.x, pp.y + sy * 1.18, Z_DECK), (pp.x, pp.y + sy * 0.88, pp.z - 0.10), 0.14, 0.12, segs=8, mat_idx=0)
            add_box(bm, (pp.x, pp.y + sy * 1.18, Z_DECK + 0.10), (0.42, 0.42, 0.20), mat_idx=2, bevel=0.02)
        add_box(bm, (pp.x, pp.y, (Z_DECK + pp.z) * 0.5), (0.16, 1.12, 0.16), mat_idx=2)

    objs.append(link_mesh("plant_hopper_conveyor", bm, m_hop, smooth=True, sharp_deg=34.0, detail=0))

    # 6. Rotary Sintering Kiln Drum, Glowing Induction Rings & Lower Sintered-Brick Press Bay
    m_kiln = [
        mats["titanium"], mats["dark_armor"], mats["charcoal_steel"],
        mats["kiln_glow"], mats["hazard_yellow"], mats["sintered_regolith"], mats["amber_led"],
    ]
    bm = bmesh.new()
    # Horizontal rotary sintering drum in front-center open vault gallery (X in [-2.10, +2.65], Y = -1.75, Z = 4.55 m)
    ky, kz = -1.75, 4.55
    drum_prof = [
        (-2.20, 0.46), (-2.10, 0.68), (-1.75, 0.92),
        (-1.12, 0.92), (-1.08, 1.04), (-0.86, 1.04), (-0.82, 0.92),  # Trunnion ring 1
        (-0.56, 0.92), (-0.52, 0.98), (-0.30, 0.98), (-0.26, 0.92),  # Glowing induction band 1
        ( 0.88, 0.92), ( 0.92, 0.98), ( 1.14, 0.98), ( 1.18, 0.92),  # Glowing induction band 2
        ( 1.50, 0.92), ( 1.54, 1.04), ( 1.76, 1.04), ( 1.80, 0.92),  # Trunnion ring 2
        ( 2.38, 0.92), ( 2.65, 0.68), ( 2.78, 0.48),
    ]

    def drum_mat(iv, iu):
        if iv in (4, 16):
            return 1  # Dark armor trunnion drive rings
        if iv in (8, 12):
            return 3  # Intense glowing orange-amber induction sintering coils!
        if iv in (0, 20):
            return 2
        return 0

    add_lathe_x(bm, (ky, kz), drum_prof, segs=24, mat_fn=drum_mat)
    # Heavy trunnion roller support cradles seated solidly on kiln gallery deck (Z = 3.08 m)
    for tx in (-0.97, 1.65):
        add_box(bm, (tx, ky, 3.36), (0.48, 1.88, 0.56), mat_idx=1, bevel=0.04)
        for sy in (-0.68, 0.68):
            add_cylinder(bm, (tx - 0.16, ky + sy, 3.68), (tx + 0.16, ky + sy, 3.68), 0.24, 0.24, segs=12, mat_idx=2)
    # Drive motor gearbox (-X) & cyclone exhaust collector (+X)
    add_box(bm, (-2.55, ky, kz - 0.20), (0.78, 1.18, 1.25), mat_idx=1, bevel=0.04)
    add_cylinder(bm, (2.78, ky, kz - 0.45), (2.78, ky, kz + 0.72), 0.58, 0.58, segs=16, mat_idx=1)

    # Lower Sintered-Brick / O2 Extraction Press Annex (X in [+2.35, +4.45], Y in [-5.35, -3.65], Z = 0.38..3.35)
    # Sits cleanly right of the kiln stair (zero door/stair overlap!)
    px_prof = [
        (2.35, Z_DECK), (2.35, 2.25), (2.68, 2.98), (3.12, 3.32), (3.72, 3.32),
        (4.16, 2.98), (4.45, 2.25), (4.45, Z_DECK),
        (4.16, Z_DECK), (4.16, 2.20), (3.94, 2.74), (3.64, 3.00), (3.20, 3.00),
        (2.90, 2.74), (2.64, 2.20), (2.64, Z_DECK),
    ]
    p_rings = [[(x, y, z) for (x, z) in px_prof] for y in (-5.32, -3.72)]
    add_loft(bm, p_rings, closed_u=True, cap_start=True, cap_end=True, mat_idx=1, start_mat=1, end_mat=1)
    # Warm amber inner ceiling worklight inside press bay
    add_box(bm, (3.40, -4.48, 2.94), (1.05, 0.24, 0.07), mat_idx=6)
    # Hydraulic sintering press frame (dark armor columns + bright safety-yellow press ram!)
    for px_c in (2.82, 3.98):
        add_box(bm, (px_c, -4.52, 1.65), (0.22, 0.26, 2.52), mat_idx=1, bevel=0.02)
    add_box(bm, (3.40, -4.52, 2.48), (1.40, 0.46, 0.34), mat_idx=2, bevel=0.03)
    add_cylinder(bm, (3.40, -4.52, 1.98), (3.40, -4.52, 2.45), 0.15, 0.15, segs=10, mat_idx=0)
    add_box(bm, (3.40, -4.52, 1.92), (0.94, 0.68, 0.24), mat_idx=4, bevel=0.02)
    # Output roller table + neat stacked sintered lunar regolith construction blocks!
    add_box(bm, (3.40, -4.52, 0.92), (1.38, 1.50, 0.14), mat_idx=1, bevel=0.02)
    add_box(bm, (3.40, -5.25, 0.96), (1.38, 0.06, 0.10), mat_idx=4)
    for lx in (2.82, 3.98):
        for ly in (-5.12, -3.92):
            add_box(bm, (lx, ly, 0.64), (0.14, 0.14, 0.52), mat_idx=2)
    for bz in (1.08, 1.28, 1.48):
        add_box(bm, (3.40, -4.55, bz), (0.82, 0.82, 0.17), mat_idx=5, bevel=0.015)

    objs.append(link_mesh("plant_rotary_kiln_press", bm, m_kiln, smooth=True, sharp_deg=34.0, detail=0))

    # 7. Twin Clean Shielded Storage Silos, Rear Blast Cowling, Extraction Pipes & Industrial LED Status Bars
    m_silo = [
        mats["cryo_white"], mats["dark_armor"], mats["titanium"],
        mats["charcoal_steel"], mats["sintered_regolith"], mats["cyan_led"], mats["amber_led"],
    ]
    bm = bmesh.new()
    silo_specs = [(5.95, -0.75, 1.52, 8.20), (8.32, 0.68, 1.46, 7.95)]
    for scx, scy, sr, stop_z in silo_specs:
        # Clean insulated white/titanium silo barrel + conical hopper + smooth domed crown!
        s_prof = [
            (0.28, 1.18), (0.48, 1.32), (sr, 2.65),
            (sr, 4.15), (sr * 0.985, 4.20), (sr, 4.25),
            (sr, 5.65), (sr * 0.985, 5.70), (sr, 5.75),
            (sr, stop_z - 1.05),
            (sr * 0.92, stop_z - 0.72), (sr * 0.70, stop_z - 0.44), (sr * 0.35, stop_z - 0.24), (0.24, stop_z - 0.18),
        ]

        def silo_mat(iv, iu):
            if iv in (0, 12):
                return 1
            if iv in (3, 4, 6, 7):
                return 3  # recessed panel seams
            return 0

        add_lathe_z(bm, (scx, scy), s_prof, segs=22, mat_fn=silo_mat)
        # Heavy dark-steel bolted structural compression collar rings
        for rz in (2.68, stop_z - 1.08):
            add_lathe_z(bm, (scx, scy), [(sr - 0.02, rz - 0.10), (sr + 0.12, rz - 0.08), (sr + 0.12, rz + 0.08), (sr - 0.02, rz + 0.10)], segs=22, mat_idx=1)
        # 4 heavy dark-steel support legs + cross-bracing grounded solidly onto Z_DECK (0.38 m)
        leg_pts = []
        for k in range(4):
            ang = math.pi * 0.25 + math.tau * k / 4.0
            lx, ly = scx + (sr + 0.04) * math.cos(ang), scy + (sr + 0.04) * math.sin(ang)
            leg_pts.append((lx, ly))
            add_cylinder(bm, (lx, ly, Z_DECK), (lx, ly, 2.75), 0.14, 0.12, segs=8, mat_idx=1)
            add_box(bm, (lx, ly, Z_DECK + 0.10), (0.42, 0.42, 0.20), mat_idx=3, bevel=0.02)
        for k in range(4):
            a = leg_pts[k]
            b = leg_pts[(k + 1) % 4]
            add_cylinder(bm, (a[0], a[1], 1.25), (b[0], b[1], 1.25), 0.065, 0.065, segs=6, mat_idx=1)

        # Crisp Vertical Industrial LED Status Bar Column on the front (-Y) face of each silo!
        bx, by = scx - 0.22, scy - (sr + 0.10)
        add_box(bm, (bx, by, 4.75), (0.36, 0.16, 2.85), mat_idx=1, bevel=0.025)
        add_box(bm, (bx, by - 0.06, 4.75), (0.24, 0.08, 2.62), mat_idx=3)
        # 6 crisp stacked glowing status LED segments (4 cyan nominal + 2 amber thermal/pressure)
        for k in range(6):
            sz_bar = 3.65 + k * 0.43
            add_box(bm, (bx, by - 0.10, sz_bar), (0.18, 0.06, 0.26), mat_idx=5 if k < 4 else 6)

    # Rear Armored Blast-Shield Cowling protecting both silos along +Y (X in [+4.15, +9.75], Y in [+2.45, +5.25])
    add_box(bm, (6.95, 3.85, 4.25), (5.55, 2.55, 7.75), mat_idx=1, bevel=0.22)
    add_box(bm, (6.95, 3.85, 8.18), (5.15, 2.15, 0.42), mat_idx=4, bevel=0.14)  # sintered regolith armor cap
    for rx in (4.85, 6.95, 9.05):
        add_box(bm, (rx, 5.18, 3.85), (0.36, 0.42, 6.95), mat_idx=3, bevel=0.04)

    # Precision Overhead Stainless Extraction Pipes linking Kiln Cyclone -> Both Silos (max Z = 8.500 m!)
    add_smooth_pipe(
        bm,
        [
            (2.78, ky, kz + 0.65),
            (2.78, ky, 7.75),
            (4.55, -0.75, 8.20),
            (5.95, -0.75, 8.20),
            (5.95, -0.75, 7.82),
        ],
        radius=0.20, bend_r=0.42, bend_segs=5, tube_segs=12, mat_idx=2, flange_mat=1,
    )
    add_smooth_pipe(
        bm,
        [
            (5.95, -0.75, 8.16),
            (8.32,  0.68, 8.08),
            (8.32,  0.68, 7.65),
        ],
        radius=0.16, bend_r=0.36, bend_segs=4, tube_segs=10, mat_idx=2, flange_mat=1,
    )
    # Lower refined-O2 manifold return duct connecting silos to main processing hall
    add_smooth_pipe(
        bm,
        [
            (8.32, 0.68, 1.25),
            (8.32, -2.45, 1.25),
            (5.95, -2.45, 1.25),
            (4.10, -2.45, 1.25),
        ],
        radius=0.15, bend_r=0.32, bend_segs=4, tube_segs=10, mat_idx=2, flange_mat=1,
    )
    # Vertical industrial LED status column on front-right main vault pier (X = +3.85, Y = -3.85)
    add_box(bm, (3.85, -3.84, 4.55), (0.36, 0.16, 2.25), mat_idx=1, bevel=0.025)
    for k in range(5):
        add_box(bm, (3.85, -3.93, 3.72 + k * 0.41), (0.18, 0.06, 0.25), mat_idx=5 if k < 3 else 6)

    objs.append(link_mesh("plant_silos_piping", bm, m_silo, smooth=True, sharp_deg=34.0, detail=0))

    # 8. Kiln Gallery Maintenance Catwalk, Industrial Yellow Handrails & Access Stair (detail=2)
    m_cat = [mats["dark_armor"], mats["hazard_yellow"], mats["titanium"], mats["amber_led"]]
    bm = bmesh.new()
    # Catwalk deck in front of rotary kiln (X in [-2.20, +2.85], Y in [-3.82, -2.92], Z = 2.98..3.12)
    add_box(bm, (0.32, -3.38, 3.05), (5.05, 0.90, 0.14), mat_idx=0, bevel=0.02)
    add_box(bm, (0.32, -3.81, 3.16), (5.05, 0.06, 0.10), mat_idx=1)
    # Crisp industrial yellow railing along catwalk front (stair entry opens cleanly at X = +1.70..+2.45!)
    add_railing(bm, [(-2.15, -3.80), (1.65, -3.80)], 3.12, height=1.00, mat_idx=1)
    add_railing(bm, [(2.48, -3.80), (2.82, -3.80)], 3.12, height=1.00, mat_idx=1)
    # Industrial steel access stair rising cleanly LEFT-TO-RIGHT (X = +0.58 bottom -> +2.15 top, clear of door & press!)
    sx0, sx1 = 2.12, 0.58
    sy_c = -4.24
    n_st = 11
    for k in range(n_st):
        t = (k + 0.5) / n_st
        xc = sx0 + (sx1 - sx0) * t
        zc = 3.02 + (Z_DECK - 3.02) * ((k + 1) / n_st)
        add_box(bm, (xc, sy_c, zc), (0.24, 0.78, 0.06), mat_idx=0, bevel=0.01)
    for sy_off in (-0.42, 0.42):
        p_t = Vector((sx0, sy_c + sy_off, 3.05))
        p_b = Vector((sx1, sy_c + sy_off, Z_DECK))
        dv = p_b - p_t
        ang_y = math.atan2(-dv.z, -dv.x)
        add_box(bm, (p_t + p_b) * 0.5 - Vector((0, 0, 0.08)), (dv.length + 0.16, 0.07, 0.20), mat_idx=1, rot=Euler((0, ang_y, 0)).to_matrix())
        add_tube_polyline(bm, [p_t + Vector((0, 0, 1.00)), p_b + Vector((0, 0, 1.00))], 0.025, segs=6, mat_idx=1)
        add_cylinder(bm, p_t, p_t + Vector((0, 0, 1.00)), 0.022, 0.022, segs=6, mat_idx=1)
        add_cylinder(bm, p_b, p_b + Vector((0, 0, 1.00)), 0.022, 0.022, segs=6, mat_idx=1)

    objs.append(link_mesh("plant_catwalk_stairs", bm, m_cat, smooth=True, sharp_deg=34.0, detail=2))

    # Tight inner collision hulls matching the multi-bay silhouette (hopper, main vault, silos)
    wall_hulls.append(([( -9.95, -3.50), (-7.20, -3.50), (-7.20, -0.40), (-9.95, -0.40)], 0.0, 3.2))
    wall_hulls.append(([( -4.60, -5.35), ( 4.30, -5.35), ( 4.30,  5.45), (-4.60,  5.45)], 0.0, 6.2))
    wall_hulls.append(([(  4.30, -2.55), ( 9.85, -2.55), ( 9.85,  5.30), ( 4.30,  5.30)], 0.0, 6.8))

    return objs, wall_hulls


# ---------------------------------------------------------------------------
# MODEL 3: `lunar_beacon` (~1.1 x 1.1 x 2.8 m, <= 3,500 tris LOD0)
# ---------------------------------------------------------------------------
def build_lunar_beacon(mats: dict[str, bpy.types.Material]) -> tuple[list[bpy.types.Object], list[tuple]]:
    """Build sleek Direction B armored lunar perimeter & rover-track guidance beacon."""
    objs: list[bpy.types.Object] = []
    wall_hulls: list[tuple] = []

    # Octagonal base circumradius chosen so flat-to-flat X/Y bounds hit EXACT [-0.550, +0.550] (1.100 x 1.100 m!)
    R_FLAT = 0.550
    R_CORN = R_FLAT / math.cos(math.pi / 8.0)  # ~0.5953 m -> vertex coords hit +/-0.550 on X & Y flats!
    # Wait: let's verify! With phase = pi/8, cos(pi/8) = 0.92388 -> max |x| = R_CORN * cos(pi/8) = R_FLAT = 0.550!
    base_oct = regular_poly_xy(0.0, 0.0, R_CORN, 8, math.pi / 8.0)

    # 1. Low-Center-of-Gravity Bolted Octagonal Steel Base + Sintered Basalt Ballast Wedges
    m_base = [mats["dark_armor"], mats["charcoal_steel"], mats["sintered_regolith"], mats["titanium"], mats["amber_led"]]
    bm = bmesh.new()
    # Heavy chamfered octagonal dark-steel base plate grounded at EXACT Z = 0.000
    add_prism_xy(bm, base_oct, 0.000, 0.075, mat_idx=0, top_mat=0, bot_mat=1)
    # Sloped armored octagonal plinth core (Z = 0.075..0.385)
    top_oct = regular_poly_xy(0.0, 0.0, 0.345 / math.cos(math.pi / 8.0), 8, math.pi / 8.0)
    mid_oct = regular_poly_xy(0.0, 0.0, 0.515 / math.cos(math.pi / 8.0), 8, math.pi / 8.0)
    add_frustum_xy(bm, mid_oct, 0.075, top_oct, 0.385, mat_idx=0, top_mat=0, bot_mat=1)

    # 8 Heavy Sintered-Regolith Counterweight Ballast Wedges framed by 8 Raised Dark-Steel Radial Armor Ribs!
    for i in range(8):
        ang = math.tau * i / 8.0
        ca, sa = math.cos(ang), math.sin(ang)
        rad = Vector((ca, sa, 0.0))
        tan = Vector((-sa, ca, 0.0))
        rot = Matrix((rad, tan, Vector((0, 0, 1)))).transposed()
        # Inset trapezoidal sintered-basalt ballast wedge on each flat face (facing outward along `rad`)
        w_bot, w_top = 0.30, 0.21
        pts_w_bot = [
            tuple(rad * 0.44 + tan * (-w_bot * 0.5) + Vector((0, 0, 0.082))),
            tuple(rad * 0.525 + tan * (-w_bot * 0.5) + Vector((0, 0, 0.082))),
            tuple(rad * 0.525 + tan * ( w_bot * 0.5) + Vector((0, 0, 0.082))),
            tuple(rad * 0.44 + tan * ( w_bot * 0.5) + Vector((0, 0, 0.082))),
        ]
        pts_w_top = [
            tuple(rad * 0.31 + tan * (-w_top * 0.5) + Vector((0, 0, 0.315))),
            tuple(rad * 0.395 + tan * (-w_top * 0.5) + Vector((0, 0, 0.315))),
            tuple(rad * 0.395 + tan * ( w_top * 0.5) + Vector((0, 0, 0.315))),
            tuple(rad * 0.31 + tan * ( w_top * 0.5) + Vector((0, 0, 0.315))),
        ]
        add_loft(bm, [pts_w_bot, pts_w_top], closed_u=True, cap_start=True, cap_end=True, mat_idx=2)

        # Raised radial dark-steel armor rib along each corner vertex (ang + pi/8)
        ang_r = ang + math.pi / 8.0
        rad_r = Vector((math.cos(ang_r), math.sin(ang_r), 0.0))
        tan_r = Vector((-math.sin(ang_r), math.cos(ang_r), 0.0))
        p_b = rad_r * 0.505 + Vector((0, 0, 0.085))
        p_t = rad_r * 0.355 + Vector((0, 0, 0.388))
        dv = p_t - p_b
        pitch = math.atan2((p_b - p_t).xy.length, dv.z)
        rot_r = Matrix((rad_r, tan_r, Vector((0, 0, 1)))).transposed() @ Euler((0.0, -pitch, 0.0)).to_matrix()
        add_box(bm, (p_b + p_t) * 0.5, (0.068, 0.072, dv.length + 0.03), mat_idx=1, rot=rot_r, bevel=0.01)

        # Warm amber perimeter marker LED slot on the 4 cardinal upper facets (i % 2 == 0)
        if i % 2 == 0:
            add_box(bm, rad * 0.372 + Vector((0, 0, 0.352)), (0.055, 0.195, 0.038), mat_idx=4, rot=rot)

    # Heavy Bolted Circular Mast Collar Plate (Z = 0.385..0.455)
    add_lathe_z(bm, (0.0, 0.0), [(0.265, 0.382), (0.265, 0.435), (0.235, 0.455), (0.185, 0.460)], segs=16, mat_idx=3)

    objs.append(link_mesh("beacon_octagonal_base", bm, m_base, smooth=True, sharp_deg=34.0, detail=0))
    wall_hulls.append((base_oct, 0.0, 2.80))

    # 2. Sleek Armored Sculpted Pylon Mast + Cantilevered Head + Twin Hooded Amber/Cyan Lenses + Top Strobe
    m_head = [mats["dark_armor"], mats["titanium"], mats["charcoal_steel"], mats["amber_led"], mats["cyan_led"]]
    bm = bmesh.new()

    # Smooth Direction B sculpted pylon curving gracefully up and forward (matching lunar_beacon-v2-clean.png!)
    # Cross-section: 12-vertex chamfered teardrop/aerodynamic steel-and-titanium column!
    mast_stations = [
        ( 0.000, 0.445, 0.175, 0.165),
        (-0.015, 0.780, 0.158, 0.148),
        (-0.032, 1.160, 0.144, 0.134),
        (-0.048, 1.540, 0.135, 0.122),
        (-0.088, 1.880, 0.145, 0.118),
        (-0.145, 2.160, 0.168, 0.128),
        (-0.100, 2.340, 0.185, 0.138),
    ]
    m_rings = []
    segs_m = 12
    for xc, zc, rx, ry in mast_stations:
        m_rings.append([
            (xc + rx * math.cos(math.tau * i / segs_m), ry * math.sin(math.tau * i / segs_m), zc)
            for i in range(segs_m)
        ])

    def mast_mat(iv, iu):
        # Front (+X: iu in 0,11) & rear (-X: iu in 5,6) dark-armor structural spine channels; brushed titanium flanks!
        if iu in (0, 11, 5, 6):
            return 0
        return 1

    add_loft(bm, m_rings, closed_u=True, cap_start=True, cap_end=True, mat_fn=mast_mat, start_mat=0, end_mat=0)

    # Vertical recessed warm amber guidance accent strip tucked along the front (+X) pylon spine
    spine_pts = [Vector((xc + rx * 0.96, 0.0, zc)) for (xc, zc, rx, _) in mast_stations[1:6]]
    add_tube_polyline(bm, spine_pts, 0.018, segs=6, mat_idx=3, cap=True)

    # Sleek Forward-Cantilevered Armored Head Housing (X in [-0.26, +0.52], Y in [-0.20, +0.20], Z in [2.14, 2.58])
    head_stations = [
        (-0.260, 2.260, 0.115, 0.105),
        (-0.160, 2.340, 0.175, 0.142),
        ( 0.020, 2.390, 0.205, 0.148),
        ( 0.240, 2.395, 0.210, 0.142),
        ( 0.440, 2.385, 0.188, 0.120),
        ( 0.510, 2.375, 0.145, 0.088),
    ]
    h_rings = []
    for xh, zh, wy, hz in head_stations:
        # Chamfered hexagonal armored fairing cross-section in YZ plane
        prof_yz = [
            (-wy * 0.72,  hz), ( wy * 0.72,  hz),
            ( wy,         hz * 0.28), ( wy,        -hz * 0.35),
            ( wy * 0.70, -hz), (-wy * 0.70, -hz),
            (-wy,        -hz * 0.35), (-wy,         hz * 0.28),
        ]
        h_rings.append([(xh, y, zh + z) for (y, z) in prof_yz])

    def head_mat(iv, iu):
        if iu in (0, 2, 6):
            return 1  # Brushed titanium upper/side armor plates
        return 0      # Heavy dark gunmetal steel underside & bevels

    add_loft(bm, h_rings, closed_u=True, cap_start=True, cap_end=True, mat_fn=head_mat, start_mat=0, end_mat=2)

    # Underside Cantilevered Downward Amber Path-Wash Lens (casts warm light along rover trail!)
    add_box(bm, (0.20, 0.0, 2.238), (0.44, 0.175, 0.032), mat_idx=2, bevel=0.008)
    add_box(bm, (0.20, 0.0, 2.222), (0.39, 0.135, 0.024), mat_idx=3)

    # Angled Twin Hooded Amber (left -Y) & Cyan (right +Y) High-Visibility LED Guidance Lenses!
    # Mounted cleanly on forward brow (+X = 0.36..0.548, Y = +-0.108, Z = 2.35) angled downward 15 deg!
    lens_rot = Euler((0.0, math.radians(15.0), 0.0)).to_matrix()
    for sy, mat_lens in ((-1.0, 3), (1.0, 4)):
        lc = Vector((0.432, sy * 0.112, 2.355))
        # Armored beveled lens housing + extended top & side glare visor hood (strictly <= X=+0.550!)
        add_box(bm, lc, (0.14, 0.168, 0.162), mat_idx=0, rot=lens_rot, bevel=0.015)
        add_box(bm, lc + lens_rot @ Vector((0.052, 0.0, 0.074)), (0.130, 0.178, 0.024), mat_idx=0, rot=lens_rot, bevel=0.006)
        add_box(bm, lc + lens_rot @ Vector((0.038, -0.078, 0.014)), (0.108, 0.022, 0.132), mat_idx=0, rot=lens_rot, bevel=0.005)
        add_box(bm, lc + lens_rot @ Vector((0.038,  0.078, 0.014)), (0.108, 0.022, 0.132), mat_idx=0, rot=lens_rot, bevel=0.005)
        # Glowing faceted high-visibility amber (left) & cyan (right) optical LED guidance lenses!
        add_box(bm, lc + lens_rot @ Vector((0.058, 0.0, -0.004)), (0.038, 0.124, 0.110), mat_idx=mat_lens, rot=lens_rot, bevel=0.008)

    # Compact Armored Top Omnidirectional Amber Strobe Cap reaching EXACT Z = 2.800 m!
    st_x = 0.335
    add_lathe_z(bm, (st_x, 0.0), [(0.118, 2.500), (0.118, 2.558), (0.096, 2.572)], segs=14, mat_idx=0)
    # Glowing amber Fresnel strobe core (Z = 2.565..2.755)
    add_lathe_z(bm, (st_x, 0.0), [(0.084, 2.568), (0.086, 2.725), (0.070, 2.758)], segs=14, mat_idx=3)
    # Top armored weather cap reaching EXACT Z = 2.800 m + 4 solid slim protective ribs (zero wire mesh!)
    add_lathe_z(bm, (st_x, 0.0), [(0.092, 2.752), (0.082, 2.785), (0.052, 2.800)], segs=14, mat_idx=0)
    for k in range(4):
        ang = math.pi * 0.25 + math.tau * k / 4.0
        rx, ry = st_x + 0.094 * math.cos(ang), 0.094 * math.sin(ang)
        add_cylinder(bm, (rx, ry, 2.552), (rx, ry, 2.762), 0.011, 0.010, segs=6, mat_idx=1)

    objs.append(link_mesh("beacon_pylon_head", bm, m_head, smooth=True, sharp_deg=34.0, detail=0))

    # 3. Compact Top Solar Cap (`solar_pv` with exact [0..0.5] UV0 so 4x4 PV cells render crisp in Cycles & DX12!)
    bm_s = bmesh.new()
    s_rot = Euler((0.0, math.radians(-14.0), 0.0)).to_matrix()
    s_ctr = Vector((0.00, 0.0, 2.558))
    # Chamfered dark-steel solar bezel frame + thin solid PV panel block
    add_box(bm_s, s_ctr - s_rot @ Vector((0, 0, 0.012)), (0.38, 0.285, 0.032), mat_idx=0, rot=s_rot, bevel=0.008)
    # Top PV active slab (mat_idx=1 -> solar_pv)
    add_box(bm_s, s_ctr + s_rot @ Vector((0, 0, 0.006)), (0.335, 0.242, 0.016), mat_idx=1, rot=s_rot)
    solar_obj = link_mesh("beacon_solar_cap", bm_s, [mats["dark_armor"], mats["solar_pv"]], smooth=True, sharp_deg=30.0, auto_uv=False, detail=0)
    # Assign exact clean [0..0.5] UV0 coordinates on solar_pv faces so CityPixel role==3 draws crisp 4x4 PV cells!
    uv_layer = solar_obj.data.uv_layers.new(name="UVMap")
    inv_s = s_rot.inverted()
    for poly in solar_obj.data.polygons:
        for li in poly.loop_indices:
            p_loc = inv_s @ (solar_obj.data.vertices[solar_obj.data.loops[li].vertex_index].co - s_ctr)
            u = (p_loc.x / 0.335 + 0.5) * 0.50
            v = (p_loc.y / 0.242 + 0.5) * 0.50
            uv_layer.data[li].uv = (u, v)
    objs.append(solar_obj)

    # 4. Crisp Hex Anchor Bolts & Mast Collar Fasteners (detail=3)
    bm = bmesh.new()
    for i in range(8):
        ang = math.pi / 8.0 + math.tau * i / 8.0
        # 8 perimeter anchor bolts seated on octagonal base corners
        add_hex_bolt(bm, (0.515 * math.cos(ang), 0.515 * math.sin(ang), 0.075), r=0.026, h=0.024, mat_idx=0)
        # 8 smaller bolts around circular mast flange
        add_hex_bolt(bm, (0.215 * math.cos(ang), 0.215 * math.sin(ang), 0.435), r=0.015, h=0.016, mat_idx=0)
    # 2 recessed fastener bosses on lower front pylon spine
    for fz in (0.72, 1.02):
        add_hex_bolt(bm, (0.145, 0.0, fz), normal=(1.0, 0.0, 0.0), r=0.018, h=0.018, mat_idx=0)
    objs.append(link_mesh("beacon_bolts", bm, [mats["titanium"]], smooth=False, detail=3))

    return objs, wall_hulls


BUILDERS = {
    "propellant_depot": build_propellant_depot,
    "regolith_plant": build_regolith_plant,
    "lunar_beacon": build_lunar_beacon,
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
    """Guarantee >= 2-texel outer border gutter so lightmap_seams bilinear footprints stay strictly inside [0, size-1]."""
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
        if conflicts == 0 and cov >= 0.18:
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
            if conflicts == 0 and cov >= 0.18:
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

    with gpu_lock(GPU_LOCK_PATH, owner=f"lunar-pad-ops:bake:{asset_id}"):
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
        ground = link_mesh("_BakeGround", bm_g, g_mat, smooth=False, auto_uv=False)

        # Hide arch_glass during baking so light enters recessed monitoring bay!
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
        world.light_settings.distance = 1.2 if asset_id == "lunar_beacon" else 3.0
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="AO")
        ao_raw, bake_mask = read_bake(img_ao)
        if bake_mask.mean() < 0.12:
            raise RuntimeError(f"Empty AO bake for {asset_id}: mask={bake_mask.mean():.3f}")
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, fallback=0.88)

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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=3, fallback=0.60)

        # 3/3: Emissive & Practical Bay/Safety Lamp GI
        print(f"  [BAKE {asset_id}] 3/3 Cycles OPTIX Practical Lamp GI ({samples} spp)...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.6

        bake_lights = []
        light_defs = {
            "propellant_depot": [
                ("_BL_BunkerFront", ( 0.00, -5.65, 2.35), 220, 0.45),
                ("_BL_TankL",       (-4.45, -2.15, 2.50), 260, 0.80),
                ("_BL_TankR",       ( 4.45, -2.15, 2.50), 260, 0.80),
            ],
            "regolith_plant": [
                ("_BL_MonBay",      (-2.50, -2.85, 2.25), 320, 0.35),
                ("_BL_UpperBay",    (-2.95, -3.40, 4.72), 140, 0.25),
                ("_BL_Kiln",        ( 0.25, -2.25, 4.85), 620, 0.85),
                ("_BL_PressBay",    ( 2.88, -4.45, 2.65), 240, 0.40),
            ],
            "lunar_beacon": [
                ("_BL_Wash",        ( 0.24,  0.00, 2.08),  38, 0.16),
                ("_BL_Strobe",      ( 0.34,  0.00, 2.68),  28, 0.12),
            ],
        }.get(asset_id, [])

        for lname, loc, energy, radius in light_defs:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.68, 0.32)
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
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.22, smooth_iters=3, fallback=0.04)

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
def build_and_export_asset(asset_id: str, out_root: Path, scans: Path, bake_samples: int = 128) -> dict:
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
    print(f"  [{asset_id}] TOTAL: {total_tris:,} tris (max {spec['tri_max']:,}) | size={np.round(sz, 3).tolist()} | lo.z={lo[2]:.5f}", flush=True)

    # Bake UV1 0-overlap Cycles OPTIX GI lightmap (writes UVLightmap onto meshes BEFORE saving master.blend & master.glb!)
    lm_path = bake_lightmap(asset_id, all_objs, out_dir, size=1024, samples=bake_samples)

    # Export clean collision.json wall hulls
    col_path = write_collision_json(wall_hulls, out_dir)

    # Save master.blend & export master.glb (including UVMap + UVLightmap!)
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

    ref_png = spec["ref_png"]
    source = {
        "id": asset_id,
        "kind": spec["kind"],
        "floors": 1,
        "aaa_exterior": True,
        "direction": "B (steel and armour)",
        "backend": "Blender 5.2 deterministic CAD Direction B lunar operations infrastructure + 2K CC0 PBR scans + Cycles OPTIX UV1 GI lightmap",
        "neural_mesh": False,
        "reference_image": str(ref_png).replace("\\", "/"),
        "reference_image_sha256": sha256_file(ref_png) if ref_png.is_file() else "",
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
# Combined 3x2 Cycles OPTIX Studio Review Sheet (`review_ops_pack.png`)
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
        bg.inputs["Color"].default_value = (0.010, 0.015, 0.025, 1.0)
        bg.inputs["Strength"].default_value = 0.22
    else:
        bg.inputs["Color"].default_value = (0.024, 0.032, 0.048, 1.0)
        bg.inputs["Strength"].default_value = 0.52
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Remove old studio lights
    for o in list(bpy.context.scene.objects):
        if o.type == "LIGHT":
            bpy.data.objects.remove(o, do_unlink=True)

    # Primary Lunar Sun (crisp 0.53-deg physical solar disc, low polar angle!)
    sun_d = bpy.data.lights.new("LunarSun", "SUN")
    sun_d.angle = math.radians(0.65)
    if night:
        sun_d.energy = 0.85
        sun_d.color = (0.76, 0.86, 1.00)  # Cool Exolune earthshine grazing rim!
        sun_rot = Euler((math.radians(52.0), math.radians(8.0), math.radians(142.0)))
    else:
        sun_d.energy = 6.2
        sun_d.color = (1.0, 0.985, 0.96)
        sun_rot = Euler((math.radians(66.0), math.radians(4.0), math.radians(-42.0)))
    sun_o = bpy.data.objects.new("LunarSun", sun_d)
    sun_o.rotation_euler = sun_rot
    bpy.context.collection.objects.link(sun_o)

    # Subtle Exolune overhead-fill planetshine (prevents dark gunmetal shadow faces from crushing to black!)
    fill_d = bpy.data.lights.new("ExoluneFill", "SUN")
    fill_d.angle = math.radians(24.0)
    fill_d.energy = 0.32 if night else 0.78
    fill_d.color = (0.62, 0.78, 1.0)
    fill_o = bpy.data.objects.new("ExoluneFill", fill_d)
    fill_o.rotation_euler = Euler((math.radians(44.0), math.radians(-12.0), math.radians(128.0)))
    bpy.context.collection.objects.link(fill_o)

    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = -0.35 if night else -0.65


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
        "_StudioLunarGround", "stone", tint=(0.13, 0.135, 0.145), rough=0.90, metal=0.0,
        scan_dir=scans, scan_prefix="gravel_floor", normal_scale=0.35, tex_mix=0.72,
    )
    obj = link_mesh("_StudioLunarGround", bm, g_mat, smooth=False, uv_scale=0.14, auto_uv=True)
    return obj


def look_at(cam_obj: bpy.types.Object, eye: Vector, target: Vector, lens: float = 38.0):
    cam_obj.location = eye
    direction = (target - eye).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 500.0


def studio_cameras_for(asset_id: str) -> tuple[tuple[Vector, Vector, float], tuple[Vector, Vector, float]]:
    if asset_id == "propellant_depot":
        # Col 1: Front-right 3/4 Hero (twin spheres, cradles, bunker hazard hatch, telemetry console, pipes, stair)
        # Col 2: Night Front-left 3/4 (amber rings, perimeter LEDs, telemetry screen, valves, sculpted blast shields)
        return (
            (Vector((16.5, -18.5, 9.2)), Vector((0.0, -0.4, 4.1)), 36.0),
            (Vector((-16.2, -17.4, 8.6)), Vector((0.0, -0.2, 4.1)), 36.0),
        )
    if asset_id == "regolith_plant":
        # Col 1: Front-left 3/4 Hero (hopper, conveyor chute, monitoring bay glass, rotary kiln, press bay, silos)
        # Col 2: Night Front-right 3/4 (amber monitoring bay interior, blazing kiln bands, silo cyan/amber bars!)
        return (
            (Vector((-16.8, -19.2, 7.9)), Vector((0.2, -0.5, 3.7)), 36.0),
            (Vector(( 16.4, -19.8, 7.2)), Vector((0.6, -0.8, 3.7)), 36.0),
        )
    # lunar_beacon: FULL-HEIGHT framing from bolted octagonal base (Z=0.0) to top strobe (Z=2.80) + twin hooded lenses!
    return (
        (Vector((3.25, -4.15, 2.35)), Vector((0.08, 0.0, 1.38)), 28.0),
        (Vector((4.35,  1.65, 2.25)), Vector((0.08, 0.0, 1.44)), 28.0),
    )


def render_review_sheet(
    out_root: Path,
    scans: Path,
    samples: int = 64,
    copy_brain: Path | None = None,
) -> Path:
    tile_w, tile_h = 840, 520
    tmp_dir = out_root / "_review_ops_tiles"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    order = ["propellant_depot", "regolith_plant", "lunar_beacon"]

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-pad-ops:render-sheet"):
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

            add_lunar_regolith_ground(scans, size=24.0 if aid == "lunar_beacon" else 140.0)
            cam_d = bpy.data.cameras.new("StudioCam")
            cam_o = bpy.data.objects.new("StudioCam", cam_d)
            bpy.context.collection.objects.link(cam_o)
            scene.camera = cam_o

            cam_day, cam_night = studio_cameras_for(aid)

            # Col 1: Harsh Lunar Day Hero 3/4
            setup_lunar_studio_lighting(night=False)
            look_at(cam_o, *cam_day)
            p_day = tmp_dir / f"{aid}_day.png"
            scene.render.filepath = str(p_day)
            bpy.ops.render.render(write_still=True)

            # Col 2: Lunar Night / Terminator Emissive 3/4
            setup_lunar_studio_lighting(night=True)
            look_at(cam_o, *cam_night)
            p_night = tmp_dir / f"{aid}_night.png"
            scene.render.filepath = str(p_night)
            bpy.ops.render.render(write_still=True)

    # Stitch labelled 3x2 studio sheet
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

    sheet_path = out_root / "review_ops_pack.png"
    write_png_rgb(sheet_path, sheet)
    print(f"[SHEET] Saved 3x2 Cycles OPTIX studio sheet: {sheet_path}", flush=True)
    if copy_brain is not None:
        copy_brain.parent.mkdir(parents=True, exist_ok=True)
        write_png_rgb(copy_brain, sheet)
        print(f"[SHEET] Copied to brain artifact dir: {copy_brain}", flush=True)
    return sheet_path


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--scans", type=Path, default=DEFAULT_SCANS)
    p.add_argument("--only", type=str, default="", help="Comma-separated subset of asset IDs")
    p.add_argument("--bake-samples", type=int, default=128)
    p.add_argument("--render-samples", type=int, default=64)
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
            build_and_export_asset(aid, args.out, args.scans, bake_samples=args.bake_samples)

    if not args.no_render or args.render_only:
        render_review_sheet(args.out, args.scans, samples=args.render_samples, copy_brain=args.copy_brain)


if __name__ == "__main__":
    main()
