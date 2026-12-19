"""Deterministic Blender 5.2 AAA exterior builder for Lunar Base Power & Communications Pack.

Direction B ("steel and armour") — 3 aerospace-grade lunar infrastructure models under
G:/ExoluneAssets/lune-aaa-2026-12-19/models/<id>/:
  1. solar_tower    (~5.5 x 5.5 x 18.0 m, <= 14,000 tris LOD0)
  2. radiator_array (~12.0 x 3.2 x 6.5 m, <= 12,000 tris LOD0)
  3. comm_mast      (~8.5 x 8.5 x 24.0 m, <= 18,000 tris LOD0)

Outputs per model:
  - master.blend, master.glb, source.json, collision.json, lightmap.png, lightmap_preview.png
Plus combined 3x2 Cycles OPTIX studio review sheet:
  - G:/ExoluneAssets/lune-aaa-2026-12-19/models/review_power_comms.png

Usage (Blender 5.2 CLI):
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_power_comms.py --
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_power_comms.py -- --only solar_tower
  blender -b --factory-startup --python-exit-code 1 -P tools/city/build_lunar_power_comms.py -- --sheet-only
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

DEFAULT_OUT = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\models")
DEFAULT_SCANS = Path(r"G:\ExoluneAssets\arch-scans")
DEFAULT_TMP = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\tmp")
GPU_LOCK_PATH = Path(r"G:\ExoluneAssets\gpu_shared.lock")

STYLE_REF_PNG = Path(r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\inputs-b\b_terminal-clean.png")

ASSET_SPECS = {
    "solar_tower": {
        "kind": "solar_tower",
        "label": "Tour solaire lunaire",
        "ref_png": Path(r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\inputs-b\b_solar_tower-clean.png"),
        "tri_max": 14000,
        "target_size": (5.5, 5.5, 18.0),
        "orientation_notes": (
            "Vertical tracking photovoltaic wing faces local -Y; curved structural mast stands on +Y; "
            "octagonal armored plinth grounded at Z=0.0. Rotate yaw so -Y points toward the low 8 deg polar sun."
        ),
    },
    "radiator_array": {
        "kind": "radiator_array",
        "label": "Batterie de radiateurs lunaires",
        "ref_png": Path(r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\inputs\radiator_array-clean.png"),
        "tri_max": 12000,
        "target_size": (12.0, 3.2, 6.5),
        "orientation_notes": (
            "Multi-span coolant manifold bridge runs along local X (-6..+6 m); 6 vertical swept titanium radiator "
            "fin sails align in the Y-Z plane (broadside to X) with tallest crest on +Y; grounded at Z=0.0."
        ),
    },
    "comm_mast": {
        "kind": "comm_mast",
        "label": "Mat de communication lunaire",
        "ref_png": Path(r"G:\ExoluneAssets\spatioport-lunaire-2026-11-14\inputs\comm_mast-clean.png"),
        "tri_max": 18000,
        "target_size": (8.5, 8.5, 24.0),
        "orientation_notes": (
            "Main 5.4 m deep-space parabolic high-gain dish aims toward local +Y at 45 deg elevation (Exolune "
            "at yaw=0 on Moon 1 site D); secondary 2.75 m telemetry dish aims +Y/+10 deg az at 38 deg elev; "
            "equipment bunker on +Y foot with access hatch on -X and exhaust louvers on +Y; grounded at Z=0.0."
        ),
    },
}


# ---------------------------------------------------------------------------
# Exclusive Shared GPU Lock (G:\ExoluneAssets\gpu_shared.lock)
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
            res = ctypes.windll.kernel32.WaitForSingleObject(handle, 0)
            return res == WAIT_TIMEOUT
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def gpu_lock(lock_path: Path = GPU_LOCK_PATH, owner: str = "lunar-power-comms", poll_s: float = 2.5):
    """Acquire shared exclusive blocking GPU lock file before Cycles OPTIX baking/rendering."""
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


# ---------------------------------------------------------------------------
# Minimal PNG / Bitmap Text Utilities (no external image libs required inside Blender)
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
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text_rgb(img: np.ndarray, x: int, y: int, text: str, color=(238, 240, 242), scale: int = 2):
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
# Direction B ("Steel & Armour") PBR Material Library (G:\ExoluneAssets\arch-scans)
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
    if "Coat Weight" in bsdf.inputs and city_mat == "solar":
        bsdf.inputs["Coat Weight"].default_value = 0.58
        bsdf.inputs["Coat Roughness"].default_value = 0.06
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    if solar_grid:
        # Procedural PV cell grid in Cycles matching DX12 CityPixel.hlsl role==3 (8 cells per UV unit)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.offset = 0.0
        brick.inputs["Scale"].default_value = 8.0
        brick.inputs["Brick Width"].default_value = 1.0
        brick.inputs["Row Height"].default_value = 1.0
        brick.inputs["Mortar Size"].default_value = 0.024
        brick.inputs["Mortar Smooth"].default_value = 0.08
        brick.inputs["Color1"].default_value = (tint[0] * 0.90, tint[1] * 0.96, tint[2] * 1.08, 1.0)
        brick.inputs["Color2"].default_value = (tint[0] * 1.12, tint[1] * 1.06, tint[2] * 0.94, 1.0)
        brick.inputs["Mortar"].default_value = (0.42, 0.58, 0.70, 1.0)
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
            rm.inputs["To Max"].default_value = min(0.95, rough + 0.10)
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
    """Direction B 'steel and armour' cohesive aerospace lunar PBR material palette."""
    return {
        "armor_dark_steel": make_pbr_material(
            "armor_dark_steel", "bronze", tint=(0.14, 0.15, 0.165), rough=0.38, metal=0.86,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.14, tex_mix=0.45,
        ),
        "armor_mid_steel": make_pbr_material(
            "armor_mid_steel", "satin_metal", tint=(0.30, 0.32, 0.35), rough=0.34, metal=0.88,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.11, tex_mix=0.36,
        ),
        "titanium_light": make_pbr_material(
            "titanium_light", "satin_metal", tint=(0.64, 0.67, 0.70), rough=0.26, metal=0.90,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.07, tex_mix=0.25,
        ),
        "titanium_radiator": make_pbr_material(
            "titanium_radiator", "satin_metal", tint=(0.56, 0.59, 0.63), rough=0.28, metal=0.92,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.06, tex_mix=0.20,
        ),
        "dish_reflector": make_pbr_material(
            "dish_reflector", "satin_metal", tint=(0.78, 0.80, 0.83), rough=0.34, metal=0.52,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.05, tex_mix=0.18,
        ),
        "armor_charcoal_trim": make_pbr_material(
            "armor_charcoal_trim", "bronze", tint=(0.065, 0.072, 0.082), rough=0.34, metal=0.82,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.09, tex_mix=0.32,
        ),
        "lunar_plinth_concrete": make_pbr_material(
            "lunar_plinth_concrete", "stone", tint=(0.24, 0.25, 0.26), rough=0.78, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.32, tex_mix=0.60,
        ),
        "titanium_ceramic_matte": make_pbr_material(
            "titanium_ceramic_matte", "ceramic", tint=(0.74, 0.76, 0.78), rough=0.36, metal=0.14,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.05, tex_mix=0.14,
        ),
        "hazard_yellow": make_pbr_material(
            "hazard_yellow", "ceramic", tint=(0.76, 0.54, 0.04), rough=0.38, metal=0.06,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.05, tex_mix=0.14,
        ),
        "solar_pv": make_pbr_material(
            "solar_pv", "solar", tint=(0.015, 0.068, 0.205), rough=0.16, metal=0.40,
            solar_grid=True,
        ),
        "amber_glow": make_pbr_material(
            "amber_glow", "light", tint=(1.0, 0.74, 0.28), rough=0.18, metal=0.0,
            emission=(1.0, 0.56, 0.10), emission_strength=11.0,
        ),
        "red_beacon": make_pbr_material(
            "red_beacon", "light", tint=(1.0, 0.18, 0.12), rough=0.14, metal=0.0,
            emission=(1.0, 0.09, 0.05), emission_strength=14.0,
        ),
    }


# ---------------------------------------------------------------------------
# Manifold CAD Geometry Primitives (Watertight BMesh Solids)
# ---------------------------------------------------------------------------
def set_smooth_weighted(obj: bpy.types.Object, sharp_deg: float = 38.0):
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


def box_project_uv(obj: bpy.types.Object, scale: float = 0.5, layer_name: str = "UVMap"):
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
    mat: bpy.types.Material,
    smooth: bool = True,
    sharp_deg: float = 38.0,
    uv_scale: float = 0.50,
    detail: int = 0,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    box_project_uv(obj, scale=uv_scale, layer_name="UVMap")
    if smooth:
        set_smooth_weighted(obj, sharp_deg=sharp_deg)
    if detail > 0:
        obj["detail"] = int(detail)
    return obj


def add_box(bm: bmesh.types.BMesh, center, size, rot=None, bevel: float = 0.0, segs: int = 1):
    sx, sy, sz = size
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot.to_matrix().to_4x4()
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    S = Matrix.Diagonal((sx, sy, sz, 1.0))
    for v in verts:
        v.co = M @ (S @ v.co)
    if bevel > 0.0:
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=segs, affect="EDGES", clamp_overlap=True)
    return verts


def add_prism_xy(bm: bmesh.types.BMesh, pts_2d, z0: float, z1: float, rot=None, center=(0, 0, 0)):
    """Closed extruded prism from a CCW 2D polygon [(x, y), ...] over [z0, z1]."""
    assert len(pts_2d) >= 3 and z1 > z0
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot.to_matrix().to_4x4()
    bot = [bm.verts.new(M @ Vector((x, y, z0))) for x, y in pts_2d]
    top = [bm.verts.new(M @ Vector((x, y, z1))) for x, y in pts_2d]
    n = len(pts_2d)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bm.faces.new(tuple(reversed(bot)))
    bm.faces.new(tuple(top))
    return bot + top


def add_prism_yz(bm: bmesh.types.BMesh, pts_yz, x0: float, x1: float):
    """Closed extruded prism from a CCW 2D polygon in (y, z) over [x0, x1]."""
    assert len(pts_yz) >= 3 and x1 > x0
    v0 = [bm.verts.new(Vector((x0, y, z))) for y, z in pts_yz]
    v1 = [bm.verts.new(Vector((x1, y, z))) for y, z in pts_yz]
    n = len(pts_yz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v0[i], v0[j], v1[j], v1[i]))
    bm.faces.new(tuple(reversed(v0)))
    bm.faces.new(tuple(v1))
    return v0 + v1


def add_prism_xz(bm: bmesh.types.BMesh, pts_xz, y0: float, y1: float):
    """Closed extruded prism from a 2D polygon in (x, z) over [y0, y1]."""
    assert len(pts_xz) >= 3 and y1 > y0
    v0 = [bm.verts.new(Vector((x, y0, z))) for x, z in pts_xz]
    v1 = [bm.verts.new(Vector((x, y1, z))) for x, z in pts_xz]
    n = len(pts_xz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v0[i], v1[i], v1[j], v0[j]))
    bm.faces.new(tuple(v0))
    bm.faces.new(tuple(reversed(v1)))
    return v0 + v1


def add_cylinder(
    bm: bmesh.types.BMesh,
    p0,
    p1,
    r0: float,
    r1: float | None = None,
    segs: int = 16,
    cap: bool = True,
    phase: float = 0.0,
):
    """Watertight tapered cylinder or frustum along exact vector p0 -> p1."""
    if r1 is None:
        r1 = r0
    a = Vector(p0)
    b = Vector(p1)
    d = b - a
    L = d.length
    if L < 1e-6:
        return []
    z_ax = d / L
    ref = Vector((1, 0, 0)) if abs(z_ax.z) > 0.92 else Vector((0, 0, 1))
    x_ax = z_ax.cross(ref).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    ring0 = []
    ring1 = []
    for k in range(segs):
        ang = phase + math.tau * k / segs
        ca, sa = math.cos(ang), math.sin(ang)
        rad_dir = x_ax * ca + y_ax * sa
        ring0.append(bm.verts.new(a + rad_dir * r0))
        ring1.append(bm.verts.new(b + rad_dir * r1))
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))
    if cap:
        bm.faces.new(tuple(reversed(ring0)))
        bm.faces.new(tuple(ring1))
    return ring0 + ring1


def add_lathe_z(bm: bmesh.types.BMesh, center_xy, profile_rz, segs: int = 24, phase: float = 0.0, closed_ends: bool = True):
    """Watertight solid of revolution around vertical axis (cx, cy, z) from [(r, z), ...]."""
    cx, cy = center_xy
    rings = []
    for r, z in profile_rz:
        ring = []
        for k in range(segs):
            ang = phase + math.tau * k / segs
            ring.append(bm.verts.new(Vector((cx + r * math.cos(ang), cy + r * math.sin(ang), z))))
        rings.append(ring)
    for ri in range(len(rings) - 1):
        rA, rB = rings[ri], rings[ri + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rA[k], rA[kn], rB[kn], rB[k]))
    if closed_ends:
        bm.faces.new(tuple(reversed(rings[0])))
        bm.faces.new(tuple(rings[-1]))
    return [v for r in rings for v in r]


def add_sweep_rings(bm: bmesh.types.BMesh, rings_pts, closed_loop: bool = False, cap_ends: bool = True):
    """Watertight loft/sweep across a list of equal-length 3D rings."""
    rings = [[bm.verts.new(Vector(p)) for p in ring] for ring in rings_pts]
    n_rings = len(rings)
    n_pts = len(rings[0])
    count = n_rings if closed_loop else n_rings - 1
    for i in range(count):
        rA = rings[i]
        rB = rings[(i + 1) % n_rings]
        for k in range(n_pts):
            kn = (k + 1) % n_pts
            bm.faces.new((rA[k], rA[kn], rB[kn], rB[k]))
    if not closed_loop and cap_ends:
        bm.faces.new(tuple(reversed(rings[0])))
        bm.faces.new(tuple(rings[-1]))
    return [v for r in rings for v in r]


def add_pipe_path(bm: bmesh.types.BMesh, path_pts, radius: float, segs: int = 12, cap: bool = True):
    """Watertight circular pipe swept cleanly along a 3D polyline using parallel-transport frames."""
    pts = [Vector(p) for p in path_pts]
    assert len(pts) >= 2
    tangents = []
    for i in range(len(pts)):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t1 = (pts[i] - pts[i - 1]).normalized()
            t2 = (pts[i + 1] - pts[i]).normalized()
            t = (t1 + t2)
            t = t.normalized() if t.length > 1e-6 else t2
        tangents.append(t)

    ref = Vector((1, 0, 0)) if abs(tangents[0].z) > 0.9 else Vector((0, 0, 1))
    n_vec = tangents[0].cross(ref).normalized()
    b_vec = tangents[0].cross(n_vec).normalized()

    rings = []
    for i, p in enumerate(pts):
        t = tangents[i]
        if i > 0:
            # Parallel transport to prevent twist
            rot_axis = tangents[i - 1].cross(t)
            if rot_axis.length > 1e-6:
                ang = math.asin(min(1.0, max(-1.0, rot_axis.length)))
                if tangents[i - 1].dot(t) < 0:
                    ang = math.pi - ang
                R = Matrix.Rotation(ang, 3, rot_axis.normalized())
                n_vec = (R @ n_vec).normalized()
            n_vec = (n_vec - t * n_vec.dot(t)).normalized()
            b_vec = t.cross(n_vec).normalized()
        ring = []
        for k in range(segs):
            ang = math.tau * k / segs
            ring.append(p + (n_vec * math.cos(ang) + b_vec * math.sin(ang)) * radius)
        rings.append(ring)
    return add_sweep_rings(bm, rings, closed_loop=False, cap_ends=cap)


def add_rounded_rect_ring_2d(hw: float, hh: float, r: float, corner_segs: int = 4):
    """CCW 2D points of a rounded rectangle centered at (0, 0)."""
    r = min(r, hw * 0.95, hh * 0.95)
    pts = []
    corners = [
        (hw - r, hh - r, 0.0),
        (-(hw - r), hh - r, math.pi * 0.5),
        (-(hw - r), -(hh - r), math.pi),
        (hw - r, -(hh - r), math.pi * 1.5),
    ]
    for cx, cy, a0 in corners:
        for k in range(corner_segs + 1):
            ang = a0 + (math.pi * 0.5) * k / corner_segs
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def add_hex_bolt(bm: bmesh.types.BMesh, pos, normal, radius: float = 0.06, height: float = 0.045):
    """Compact hexagonal machined bolt head (6-sided prism, 16 tris)."""
    p0 = Vector(pos)
    n = Vector(normal).normalized()
    add_cylinder(bm, p0 - n * 0.015, p0 + n * height, radius, radius * 0.92, segs=6, cap=True)


def add_hollow_rounded_frame_xz(
    bm: bmesh.types.BMesh,
    center_xz,
    outer_hw: float,
    outer_hh: float,
    outer_r: float,
    frame_w: float,
    y0: float,
    y1: float,
    chamfer: float = 0.045,
    corner_segs: int = 4,
):
    """Watertight chamfered hollow rectangular frame in X-Z spanning [y0, y1]."""
    cx, cz = center_xz
    outer_pts = add_rounded_rect_ring_2d(outer_hw, outer_hh, outer_r, corner_segs)
    inner_pts = add_rounded_rect_ring_2d(
        outer_hw - frame_w, outer_hh - frame_w, max(0.08, outer_r - frame_w * 0.8), corner_segs
    )
    outer_ch = add_rounded_rect_ring_2d(
        outer_hw - chamfer, outer_hh - chamfer, max(0.06, outer_r - chamfer), corner_segs
    )
    inner_ch = add_rounded_rect_ring_2d(
        outer_hw - frame_w + chamfer, outer_hh - frame_w + chamfer, max(0.06, outer_r - frame_w * 0.8 + chamfer), corner_segs
    )
    n = len(outer_pts)
    assert len(inner_pts) == n
    # 8-vertex closed cross-section around the frame perimeter -> lofted closed loop (watertight torus topology!)
    rings = []
    ym0 = y0 + chamfer
    ym1 = y1 - chamfer
    for i in range(n):
        ox, oz = outer_pts[i]
        ocx, ocz = outer_ch[i]
        ix, iz = inner_pts[i]
        icx, icz = inner_ch[i]
        rings.append([
            (cx + ox,  ym0, cz + oz),
            (cx + ocx, y0,  cz + ocz),
            (cx + icx, y0,  cz + icz),
            (cx + ix,  ym0, cz + iz),
            (cx + ix,  ym1, cz + iz),
            (cx + icx, y1,  cz + icz),
            (cx + ocx, y1,  cz + ocz),
            (cx + ox,  ym1, cz + oz),
        ])
    return add_sweep_rings(bm, rings, closed_loop=True, cap_ends=False)


def add_parabolic_dish(
    bm_front: bmesh.types.BMesh,
    bm_back: bmesh.types.BMesh,
    bm_rim: bmesh.types.BMesh,
    center: Vector,
    aim_dir: Vector,
    radius: float,
    depth: float,
    thickness: float = 0.09,
    segs_u: int = 28,
    rings_r: int = 6,
    rib_count: int = 8,
):
    """Watertight parabolic dish: front satin reflector shell + rear armored shell + rolled rim + radial back ribs.

    Because front reflector, rear shell, and rim share clean watertight closed solids, each material mesh
    stays 100% manifold on its own (zero boundary edges!).
    """
    z_ax = aim_dir.normalized()
    ref = Vector((1, 0, 0)) if abs(z_ax.z) > 0.92 else Vector((0, 0, 1))
    x_ax = z_ax.cross(ref).normalized()
    y_ax = z_ax.cross(x_ax).normalized()

    def to_world(r_local, ang, z_local):
        return center + (x_ax * math.cos(ang) + y_ax * math.sin(ang)) * r_local + z_ax * z_local

    # 1. Front solid watertight parabolic dish body (satin titanium reflector skin)
    # Build as closed lathe around z_ax: front face from r_hub -> R, outer lip down by thickness*0.48, back return to r_hub.
    r_hub = radius * 0.14
    front_prof = []
    for i in range(rings_r + 1):
        u = i / rings_r
        r = r_hub + (radius - r_hub) * u
        z = depth * (r / radius) ** 2
        front_prof.append((r, z))
    # Return underside of front reflector laminate (thick solid 0.045 m)
    for i in range(rings_r, -1, -1):
        u = i / rings_r
        r = r_hub + (radius - r_hub) * u
        z = depth * (r / radius) ** 2 - thickness * 0.55
        front_prof.append((r, z))

    f_rings = [[to_world(r, math.tau * k / segs_u, z) for k in range(segs_u)] for r, z in front_prof]
    # Close inner hub & sweep closed rings around profile
    v_rings = [[bm_front.verts.new(p) for p in ring] for ring in f_rings]
    n_p = len(v_rings)
    for i in range(n_p):
        rA = v_rings[i]
        rB = v_rings[(i + 1) % n_p]
        for k in range(segs_u):
            kn = (k + 1) % segs_u
            bm_front.faces.new((rA[k], rA[kn], rB[kn], rB[k]))

    # Center reflector cap (closed puck filling r <= r_hub * 1.05)
    add_cylinder(
        bm_front,
        center - z_ax * (thickness * 0.50),
        center + z_ax * (depth * (r_hub / radius) ** 2 + 0.015),
        r_hub * 1.08,
        r_hub * 1.05,
        segs=segs_u // 2,
        cap=True,
    )

    # 2. Rear armored structural dome backing (closed watertight shell slightly behind reflector)
    r_back_out = radius * 0.94
    r_back_in = radius * 0.22
    back_prof = []
    for i in range(rings_r):
        u = i / (rings_r - 1)
        r = r_back_in + (r_back_out - r_back_in) * u
        z = depth * (r / radius) ** 2 - thickness * 0.48
        back_prof.append((r, z))
    for i in range(rings_r - 1, -1, -1):
        u = i / (rings_r - 1)
        r = r_back_in + (r_back_out - r_back_in) * u
        z = depth * (r / radius) ** 2 - thickness * 1.25 - (1.0 - u) * thickness * 0.8
        back_prof.append((r, z))
    b_rings = [[bm_back.verts.new(to_world(r, math.tau * k / segs_u, z)) for k in range(segs_u)] for r, z in back_prof]
    for i in range(len(b_rings)):
        rA = b_rings[i]
        rB = b_rings[(i + 1) % len(b_rings)]
        for k in range(segs_u):
            kn = (k + 1) % segs_u
            bm_back.faces.new((rA[k], rA[kn], rB[kn], rB[k]))

    # Central bolted armored hub drum behind dish
    add_cylinder(
        bm_back,
        center - z_ax * (thickness * 3.8),
        center - z_ax * (thickness * 0.3),
        radius * 0.25,
        radius * 0.28,
        segs=16,
        cap=True,
    )

    # Radial forged stiffening ribs on rear of dish
    rib_half_w = max(0.032, radius * 0.022)
    for rk in range(rib_count):
        ang = math.tau * rk / rib_count
        rad_v = x_ax * math.cos(ang) + y_ax * math.sin(ang)
        tan_v = (-x_ax * math.sin(ang) + y_ax * math.cos(ang))
        rib_rings = []
        for s in range(5):
            u = s / 4.0
            r = radius * (0.20 + 0.74 * u)
            z_top = depth * (r / radius) ** 2 - thickness * 0.65
            rib_h = radius * (0.13 * (1.0 - 0.62 * u))
            p_top = center + rad_v * r + z_ax * z_top
            p_bot = center + rad_v * r + z_ax * (z_top - rib_h)
            rib_rings.append([
                p_top - tan_v * rib_half_w,
                p_top + tan_v * rib_half_w,
                p_bot + tan_v * (rib_half_w * 0.75),
                p_bot - tan_v * (rib_half_w * 0.75),
            ])
        add_sweep_rings(bm_back, rib_rings, closed_loop=False, cap_ends=True)

    # 3. Rolled chamfered outer armored rim ring (watertight torus around dish perimeter!)
    rim_r = max(0.055, radius * 0.028)
    rim_rings = []
    for k in range(segs_u):
        ang = math.tau * k / segs_u
        rad_v = x_ax * math.cos(ang) + y_ax * math.sin(ang)
        rim_c = center + rad_v * radius + z_ax * (depth - thickness * 0.28)
        sect = []
        for j in range(6):
            ja = math.tau * j / 6
            sect.append(rim_c + (rad_v * math.cos(ja) + z_ax * math.sin(ja)) * rim_r)
        rim_rings.append(sect)
    add_sweep_rings(bm_rim, rim_rings, closed_loop=True, cap_ends=False)


# ---------------------------------------------------------------------------
# MODEL 1: solar_tower (~5.5 x 5.5 x 18.0 m, <= 14,000 tris LOD0)
# ---------------------------------------------------------------------------
def build_solar_tower(mats: dict[str, bpy.types.Material]) -> tuple[list[bpy.types.Object], list[tuple]]:
    """Direction B vertical tracking lunar solar power tower (faithful to b_solar_tower-clean.png)."""
    objs: list[bpy.types.Object] = []

    # 1. Grounded Sintered-Concrete Sub-Plinth & Bolted Octagonal Dark-Steel Base Deck (Z = 0.0..0.66 m)
    bm_plinth_conc = bmesh.new()
    add_lathe_z(
        bm_plinth_conc, (0.0, 0.0),
        [(2.75, 0.00), (2.75, 0.14), (2.66, 0.22)],
        segs=16, phase=math.pi / 16.0,
    )
    objs.append(link_mesh("solar_plinth_concrete", bm_plinth_conc, mats["lunar_plinth_concrete"], sharp_deg=34.0))

    bm_plinth_steel = bmesh.new()
    add_lathe_z(
        bm_plinth_steel, (0.0, 0.0),
        [(2.68, 0.18), (2.68, 0.48), (2.56, 0.64), (2.28, 0.66)],
        segs=16, phase=math.pi / 16.0,
    )
    # 16 perimeter flange anchor bolts around the base apron
    bm_bolts = bmesh.new()
    for k in range(16):
        ang = math.tau * k / 16.0 + math.pi / 16.0
        bx, by = 2.44 * math.cos(ang), 2.44 * math.sin(ang)
        add_hex_bolt(bm_bolts, (bx, by, 0.63), (0, 0, 1), radius=0.068, height=0.055)
        # Side skirt rivets on alternating facets
        if k % 2 == 0:
            rx, ry = 2.66 * math.cos(ang), 2.66 * math.sin(ang)
            add_hex_bolt(bm_bolts, (rx, ry, 0.34), (math.cos(ang), math.sin(ang), 0), radius=0.048, height=0.042)
    objs.append(link_mesh("solar_plinth_steel", bm_plinth_steel, mats["armor_dark_steel"], sharp_deg=36.0))

    # 4 recessed warm-amber perimeter status bars on the octagonal base plinth
    bm_amber = bmesh.new()
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        cx, cy = 2.67 * math.cos(ang), 2.67 * math.sin(ang)
        rot = Euler((0.0, 0.0, ang), "XYZ")
        add_box(bm_amber, (cx, cy, 0.34), (0.07, 1.05, 0.13), rot=rot, bevel=0.02, segs=1)

    # 2. Armored Vaulted Power-Conditioning Generator Housing (Z = 0.64..3.15 m, front -Y side)
    bm_gen_shell = bmesh.new()
    bm_dark = bmesh.new()
    bm_mid = bmesh.new()
    bm_charcoal = bmesh.new()
    bm_hazard = bmesh.new()

    # Re-add the 4 base amber bezel surrounds into bm_dark
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        cx, cy = 2.64 * math.cos(ang), 2.64 * math.sin(ang)
        rot = Euler((0.0, 0.0, ang), "XYZ")
        add_box(bm_dark, (cx, cy, 0.34), (0.075, 1.18, 0.22), rot=rot, bevel=0.015, segs=1)

    # Vaulted arch generator drum spanning X in [-1.62, +1.62], centered at Y = -0.78, Z = 0.62..3.05
    # Cross-section in (y, z): flat bottom at 0.62, vertical walls to 1.88, smooth vaulted arch up to 3.02 (no duplicate vertices!)
    gen_y0, gen_y1 = -1.96, 0.42
    gen_yc = 0.5 * (gen_y0 + gen_y1)
    gen_hy = 0.5 * (gen_y1 - gen_y0)  # 1.19 m
    gen_prof = [(gen_y0, 0.62), (gen_y1, 0.62), (gen_y1, 1.88)]
    for s in range(1, 12):
        ang = math.pi * s / 12.0
        gen_prof.append((gen_yc + gen_hy * math.cos(ang), 1.88 + 1.14 * math.sin(ang)))
    gen_prof.append((gen_y0, 1.88))
    add_prism_yz(bm_gen_shell, gen_prof, -1.58, 1.58)

    # Chunky machined transverse structural ribs along the vaulted generator drum (NOT fine corrugation!)
    for ix in range(9):
        rx = -1.36 + ix * 0.34
        rib_prof = [(gen_y0 - 0.04, 1.18), (gen_y1 + 0.04, 1.18), (gen_y1 + 0.04, 1.88)]
        for s in range(1, 12):
            ang = math.pi * s / 12.0
            rib_prof.append((gen_yc + (gen_hy + 0.045) * math.cos(ang), 1.88 + 1.185 * math.sin(ang)))
        rib_prof.append((gen_y0 - 0.04, 1.88))
        add_prism_yz(bm_mid, rib_prof, rx - 0.045, rx + 0.045)

    # 4 heavy bolted dark-steel clamping bands over the generator vault + bolts
    for bx in (-1.54, -0.56, 0.56, 1.54):
        band_prof = [(gen_y0 - 0.09, 0.64), (gen_y1 + 0.09, 0.64), (gen_y1 + 0.09, 1.88)]
        for s in range(1, 12):
            ang = math.pi * s / 12.0
            band_prof.append((gen_yc + (gen_hy + 0.095) * math.cos(ang), 1.88 + 1.235 * math.sin(ang)))
        band_prof.append((gen_y0 - 0.09, 1.88))
        add_prism_yz(bm_dark, band_prof, bx - 0.09, bx + 0.09)
        for s in (1, 3, 6, 9, 11):
            ang = math.pi * s / 12.0
            by = gen_yc + (gen_hy + 0.095) * math.cos(ang)
            bz = 1.88 + 1.235 * math.sin(ang)
            add_hex_bolt(bm_bolts, (bx, by, bz), (0, math.cos(ang), math.sin(ang)), radius=0.046, height=0.042)

    # Recessed front (-Y) and side (-X/+X) thermal exhaust louver bays with warm amber inner glow
    for sx in (-1.62, 1.62):
        sign = 1.0 if sx > 0 else -1.0
        add_box(bm_dark, (sx, gen_yc, 1.82), (0.14, 1.04, 1.08), bevel=0.03, segs=1)
        add_box(bm_charcoal, (sx + sign * 0.03, gen_yc, 1.82), (0.10, 0.84, 0.88))
        for lz in (1.50, 1.71, 1.92, 2.13):
            add_box(bm_amber, (sx + sign * 0.065, gen_yc, lz), (0.06, 0.72, 0.095), bevel=0.015, segs=1)

    # Beveled physical yellow/black diagonal hazard stripe belt along the lower front & side base skirt (Z = 0.66..1.14 m)
    add_box(bm_charcoal, (0.0, gen_yc, 0.90), (3.30, gen_hy * 2.0 + 0.14, 0.48), bevel=0.02, segs=1)
    # Front (-Y) beveled yellow chevron bars
    for k in range(8):
        hx = -1.36 + k * 0.39
        add_box(
            bm_hazard, (hx, gen_y0 - 0.075, 0.90), (0.17, 0.045, 0.42),
            rot=Euler((0.0, math.radians(28.0), 0.0), "XYZ"), bevel=0.008, segs=1,
        )
    # Side (-X / +X) beveled yellow chevron bars
    for sx in (-1.66, 1.66):
        for k in range(5):
            hy = -1.62 + k * 0.42
            add_box(
                bm_hazard, (sx, hy, 0.90), (0.045, 0.17, 0.42),
                rot=Euler((math.radians(28.0), 0.0, 0.0), "XYZ"), bevel=0.008, segs=1,
            )

    # Top armored amber dome beacon on generator vault roof (Z = 3.02..3.92 m)
    add_lathe_z(
        bm_dark, (0.0, gen_yc),
        [(0.44, 2.98), (0.44, 3.16), (0.36, 3.24), (0.34, 3.30)],
        segs=16,
    )
    add_lathe_z(
        bm_amber, (0.0, gen_yc),
        [(0.28, 3.26), (0.29, 3.60), (0.24, 3.78), (0.13, 3.89), (0.03, 3.92)],
        segs=16,
    )
    # 4 protective vertical beacon guard ribs (solid bars, zero mesh)
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        gx, gy = 0.33 * math.cos(ang), gen_yc + 0.33 * math.sin(ang)
        add_cylinder(bm_dark, (gx, gy, 3.16), (gx * 0.84, gen_yc + 0.28 * math.sin(ang), 3.74), 0.025, 0.020, segs=6)

    # 3. Sculptural Sweeping Curved Riveted Structural Mast (Z = 0.60..18.00 m, faithful to b_solar_tower-clean.png!)
    # Spine curve in (y, z) from wide flared base (+Y) up to rotary gimbal hub and arching forward at crest Z = 18.00 m!
    mast_stations = [
        # (z, y_front, y_back, half_x)
        (0.60, -0.10, 2.28, 1.05),
        (1.65,  0.22, 1.98, 0.92),
        (3.10,  0.48, 1.68, 0.80),
        (5.00,  0.60, 1.54, 0.72),
        (7.20,  0.58, 1.48, 0.68),
        (9.40,  0.42, 1.38, 0.66),
        (11.10, 0.14, 1.24, 0.68),
        (12.25, -0.16, 1.14, 0.72),  # Gimbal elbow forward sweep
        (13.50,  0.14, 1.28, 0.66),
        (15.00,  0.42, 1.50, 0.60),
        (16.40,  0.48, 1.52, 0.54),
        (17.40,  0.22, 1.26, 0.46),
        (17.92, -0.26, 0.68, 0.36),
        (18.00, -0.44, 0.24, 0.28),  # Exact Z = 18.000 m crest!
    ]

    # Central machined mid-steel structural web core
    core_rings = []
    for z, yf, yb, hx in mast_stations:
        cx_w = hx * 0.62
        yf_c = yf + 0.10
        yb_c = yb - 0.10
        core_rings.append([
            (-cx_w, yf_c, z),
            ( cx_w, yf_c, z),
            ( cx_w, yb_c, z),
            (-cx_w, yb_c, z),
        ])
    add_sweep_rings(bm_mid, core_rings, closed_loop=False, cap_ends=True)

    # Twin heavy dark-steel outer cheek armor rails flanking -X and +X of the curved mast!
    for side in (-1.0, 1.0):
        rail_rings = []
        for z, yf, yb, hx in mast_stations:
            x_in = side * (hx * 0.56)
            x_out = side * hx
            if side > 0:
                rail_rings.append([
                    (x_in,  yf, z),
                    (x_out, yf + 0.06, z),
                    (x_out, yb - 0.06, z),
                    (x_in,  yb, z),
                ])
            else:
                rail_rings.append([
                    (x_out, yf + 0.06, z),
                    (x_in,  yf, z),
                    (x_in,  yb, z),
                    (x_out, yb - 0.06, z),
                ])
        add_sweep_rings(bm_dark, rail_rings, closed_loop=False, cap_ends=True)

    # Rear forged dorsal armor spine rib running up the +Y back of the curved mast
    dorsal_rings = []
    for z, yf, yb, hx in mast_stations[:-1]:
        dw = hx * 0.34
        dorsal_rings.append([
            (-dw, yb - 0.06, z),
            ( dw, yb - 0.06, z),
            ( dw * 0.72, yb + 0.14, z),
            (-dw * 0.72, yb + 0.14, z),
        ])
    add_sweep_rings(bm_dark, dorsal_rings, closed_loop=False, cap_ends=True)

    # Bolted splice clamping collars along the curved mast (6 elevation stations, matching concept rivets!)
    for st_idx in (1, 3, 5, 7, 9, 11):
        z, yf, yb, hx = mast_stations[st_idx]
        ym = 0.5 * (yf + yb)
        dy = (yb - yf) + 0.14
        add_box(bm_dark, (0.0, ym, z), (hx * 2.0 + 0.14, dy, 0.34), bevel=0.03, segs=1)
        for sx in (-1.0, 1.0):
            for by_off in (-dy * 0.34, 0.0, dy * 0.34):
                add_hex_bolt(bm_bolts, (sx * (hx + 0.07), ym + by_off, z), (sx, 0, 0), radius=0.048, height=0.042)

    # Recessed continuous warm-amber power-bus light channel along lower concave spine (stations 2..6)
    low_amber_rings = []
    for z, yf, yb, hx in mast_stations[2:7]:
        aw = hx * 0.30
        low_amber_rings.append([
            (-aw, yf - 0.03, z),
            ( aw, yf - 0.03, z),
            ( aw, yf + 0.12, z),
            (-aw, yf + 0.12, z),
        ])
    add_sweep_rings(bm_amber, low_amber_rings, closed_loop=False, cap_ends=True)

    # Recessed upper curved crest warm-amber accent strip (stations 9..13)
    hi_amber_rings = []
    for z, yf, yb, hx in mast_stations[9:]:
        aw = hx * 0.28
        hi_amber_rings.append([
            (-aw, yf - 0.03, z),
            ( aw, yf - 0.03, z),
            ( aw, yf + 0.12, z),
            (-aw, yf + 0.12, z),
        ])
    add_sweep_rings(bm_amber, hi_amber_rings, closed_loop=False, cap_ends=True)

    # 4. Precision Rotary Azimuth/Elevation Gimbal Yoke (centered at Z = 12.10 m, coupling mast to PV wing!)
    hub_z = 12.10
    # Heavy horizontal bearing drum along Y (from mast elbow Y=+0.55 forward to wing spine Y=-1.02)
    add_cylinder(bm_dark, (0.0, 0.65, hub_z), (0.0, -0.82, hub_z), 0.92, 0.88, segs=24, cap=True)
    # Stepped machined titanium bearing collar
    add_cylinder(bm_gen_shell, (0.0, -0.25, hub_z), (0.0, -0.98, hub_z), 0.72, 0.66, segs=24, cap=True)
    # Glowing warm-amber rotary telemetry ring around the gimbal drum
    add_cylinder(bm_amber, (0.0, -0.02, hub_z), (0.0, -0.18, hub_z), 0.945, 0.945, segs=24, cap=True)
    # Side horizontal trunnion axle bosses (-X / +X) matching b_solar_tower-clean.png!
    add_cylinder(bm_dark, (-1.04, 0.36, hub_z), (1.04, 0.36, hub_z), 0.42, 0.42, segs=18, cap=True)
    add_cylinder(bm_gen_shell, (-1.12, 0.36, hub_z), (1.12, 0.36, hub_z), 0.26, 0.26, segs=16, cap=True)
    # 8 radial bolts around the rotary gimbal face
    for k in range(8):
        ang = math.tau * k / 8.0
        add_hex_bolt(
            bm_bolts,
            (0.78 * math.cos(ang), -0.82, hub_z + 0.78 * math.sin(ang)),
            (0, -1, 0), radius=0.048, height=0.045,
        )
    # Heavy twin upper/lower forged yoke struts linking the gimbal drum solidly onto the PV wing rear torque spine
    add_box(bm_dark, (0.0, -1.04, hub_z + 1.05), (0.58, 0.56, 2.25), rot=Euler((math.radians(-16.0), 0, 0), "XYZ"), bevel=0.03, segs=1)
    add_box(bm_dark, (0.0, -1.04, hub_z - 1.05), (0.58, 0.56, 2.25), rot=Euler((math.radians( 16.0), 0, 0), "XYZ"), bevel=0.03, segs=1)

    # 5. Tall Vertical High-Efficiency Photovoltaic Wing Array (W = 5.10 m x H = 12.20 m, Z = 5.40..17.60 m)
    wing_cz = 11.50
    wing_hw = 2.55   # total width 5.10 m (fits ~5.5 m footprint cleanly!)
    wing_hh = 6.10   # total height 12.20 m (Z = 5.40..17.60 m)
    wing_y0 = -1.72  # front face (-Y, facing sun!)
    wing_y1 = -1.28  # rear face (+Y)
    frame_w = 0.34

    # Heavy chamfered rounded-corner bolted dark-steel exoskeleton frame (watertight!)
    add_hollow_rounded_frame_xz(
        bm_dark, (0.0, wing_cz),
        outer_hw=wing_hw, outer_hh=wing_hh, outer_r=0.46, frame_w=frame_w,
        y0=wing_y0, y1=wing_y1, chamfer=0.055, corner_segs=4,
    )

    # Perimeter bolts along the front & rear of the PV wing frame (22 bolts each face -> crisp industrial look!)
    bolt_x_vals = [-2.36, -1.55, -0.78, 0.0, 0.78, 1.55, 2.36]
    bolt_z_vals = [wing_cz - 5.92 + k * 1.97 for k in range(7)]
    for bx in bolt_x_vals:
        for bz in (wing_cz - wing_hh + 0.17, wing_cz + wing_hh - 0.17):
            add_hex_bolt(bm_bolts, (bx, wing_y0, bz), (0, -1, 0), radius=0.042, height=0.038)
    for bz in bolt_z_vals[1:-1]:
        for bx in (-wing_hw + 0.17, wing_hw - 0.17):
            add_hex_bolt(bm_bolts, (bx, wing_y0, bz), (0, -1, 0), radius=0.042, height=0.038)

    # Recessed top and bottom horizontal warm-amber status light bars inside the PV wing frame!
    for bz in (wing_cz + wing_hh - 0.17, wing_cz - wing_hh + 0.17):
        add_box(bm_amber, (0.0, wing_y0 - 0.015, bz), (3.55, 0.075, 0.13), bevel=0.018, segs=1)
        add_box(bm_amber, (0.0, wing_y1 + 0.015, bz), (3.10, 0.065, 0.11), bevel=0.015, segs=1)

    # Rear armored backing plate + structural back-rib exoskeleton (full 360 deg aerospace completeness!)
    add_box(bm_mid, (0.0, wing_y1 - 0.10, wing_cz), ((wing_hw - frame_w + 0.08) * 2.0, 0.12, (wing_hh - frame_w + 0.08) * 2.0))
    # Central vertical torque spine + 2 outer vertical stiffeners on rear (+Y)
    add_box(bm_dark, (0.0, wing_y1 + 0.06, wing_cz), (0.44, 0.20, (wing_hh - frame_w) * 1.96), bevel=0.025, segs=1)
    for rx in (-1.38, 1.38):
        add_box(bm_dark, (rx, wing_y1 + 0.03, wing_cz), (0.16, 0.14, (wing_hh - frame_w) * 1.94), bevel=0.015, segs=1)
    # 5 horizontal rear cross-ribs tying into the torque spine
    for rz in (wing_cz - 4.2, wing_cz - 2.1, wing_cz, wing_cz + 2.1, wing_cz + 4.2):
        add_box(bm_dark, (0.0, wing_y1 + 0.04, rz), ((wing_hw - frame_w) * 1.96, 0.15, 0.18), bevel=0.018, segs=1)

    # Front Photovoltaic Panel Assembly (solar_pv with exact planar metric UV0 + crisp module mullions!)
    bm_pv = bmesh.new()
    pv_hw = wing_hw - frame_w + 0.04  # 2.25 m -> 4.50 m wide
    pv_hh = wing_hh - frame_w + 0.04  # 5.80 m -> 11.60 m tall
    add_box(bm_pv, (0.0, wing_y0 + 0.15, wing_cz), (pv_hw * 2.0, 0.14, pv_hh * 2.0))

    # Macro 3 x 6 physical dark-graphite module divider mullions across the front PV glass face
    for mx in (-pv_hw / 3.0, pv_hw / 3.0):
        add_box(bm_charcoal, (mx, wing_y0 + 0.08, wing_cz), (0.048, 0.055, pv_hh * 1.98))
    for k in range(1, 6):
        mz = (wing_cz - pv_hh) + (2.0 * pv_hh) * k / 6.0
        add_box(bm_charcoal, (0.0, wing_y0 + 0.08, mz), (pv_hw * 1.98, 0.055, 0.048))

    # Link all objects cleanly
    objs.append(link_mesh("solar_armor_dark", bm_dark, mats["armor_dark_steel"], sharp_deg=38.0))
    objs.append(link_mesh("solar_armor_mid", bm_mid, mats["armor_mid_steel"], sharp_deg=38.0))
    objs.append(link_mesh("solar_generator_shell", bm_gen_shell, mats["titanium_light"], sharp_deg=38.0))
    objs.append(link_mesh("solar_charcoal_trim", bm_charcoal, mats["armor_charcoal_trim"], sharp_deg=36.0))
    objs.append(link_mesh("solar_hazard_stripes", bm_hazard, mats["hazard_yellow"], sharp_deg=36.0, detail=2))
    objs.append(link_mesh("solar_bolts", bm_bolts, mats["armor_charcoal_trim"], sharp_deg=45.0, detail=3))
    objs.append(link_mesh("solar_amber_lights", bm_amber, mats["amber_glow"], sharp_deg=38.0))

    # Solar PV object with dedicated exact planar metric UV0 for wafer-sharp cell grid in DX12 & Cycles!
    pv_obj = link_mesh("solar_pv_array", bm_pv, mats["solar_pv"], smooth=False, uv_scale=0.5)
    uv_layer = pv_obj.data.uv_layers["UVMap"]
    for poly in pv_obj.data.polygons:
        for li in poly.loop_indices:
            co = pv_obj.data.vertices[pv_obj.data.loops[li].vertex_index].co
            # 0.375 UV/m * 8 cells/UV = 3 cells/m -> crisp 13 x 34 cell array across 4.5 x 11.6 m wing
            uv_layer.data[li].uv = ((co.x + pv_hw) * 0.375, (co.z - (wing_cz - pv_hh)) * 0.375)
    objs.append(pv_obj)

    # Bake helper accent lights right next to glowing amber strips/beacon for subtle warm GI bounce
    bake_lights = [
        ("_BL_Sol_Base",  (0.0, -2.5, 0.6), 45, 0.5),
        ("_BL_Sol_Beac",  (0.0, gen_yc, 4.1), 70, 0.4),
        ("_BL_Sol_Mast",  (0.0,  0.1, 7.2), 65, 0.8),
        ("_BL_Sol_Hub",   (0.0, -0.2, 12.1), 85, 0.7),
        ("_BL_Sol_Crest", (0.0, -0.3, 16.8), 65, 0.6),
    ]
    return objs, bake_lights


# ---------------------------------------------------------------------------
# MODEL 2: radiator_array (~12.0 x 3.2 x 6.5 m, <= 12,000 tris LOD0)
# ---------------------------------------------------------------------------
def build_radiator_array(mats: dict[str, bpy.types.Material]) -> tuple[list[bpy.types.Object], list[tuple]]:
    """Direction B lunar thermal rejection array (faithful to radiator_array-clean.png in steel & titanium)."""
    objs: list[bpy.types.Object] = []

    bm_conc = bmesh.new()
    bm_dark = bmesh.new()
    bm_mid = bmesh.new()
    bm_ti = bmesh.new()
    bm_fins = bmesh.new()
    bm_charcoal = bmesh.new()
    bm_amber = bmesh.new()
    bm_bolts = bmesh.new()

    # 1. Grounded Armored Multi-Span Manifold Plinth Bridge (X in [-6.0, +6.0], Y in [-1.60, +1.60], Z = 0.0..1.16 m)
    # 4 heavy sintered-concrete + bolted dark-steel foundation pier pads resting solidly at Z = 0.000
    pier_xs = [-5.42, -1.82, 1.82, 5.42]
    for i, px in enumerate(pier_xs):
        pw = 1.16 if i in (0, 3) else 0.92
        add_box(bm_conc, (px, 0.0, 0.11), (pw, 3.16, 0.22), bevel=0.04, segs=1)
        add_box(bm_dark, (px, 0.0, 0.34), (pw - 0.10, 2.94, 0.28), bevel=0.04, segs=1)
        # Anchor bolts at all 4 corners of each foundation pier
        for dx in (-pw * 0.40, pw * 0.40):
            for dy in (-1.34, 1.34):
                add_hex_bolt(bm_bolts, (px + dx, dy, 0.48), (0, 0, 1), radius=0.052, height=0.042)

    # Low continuous grounded tie-beam spine connecting piers (Z = 0.00..0.16 m) so the bridge is rock-solid on graded ground
    add_box(bm_conc, (0.0, 0.0, 0.08), (11.72, 1.72, 0.16), bevel=0.03, segs=1)

    # Sculpted triple-arch armored steel manifold bridge beam spanning X in [-6.00, +6.00]
    # Swept cleanly as pure quad stations along X (100% manifold, zero concave N-gons!)
    spans = [(-5.05, -2.24), (-1.40, 1.40), (2.24, 5.05)]

    def bridge_z_top(x_val: float) -> float:
        ax = abs(x_val)
        if ax <= 5.42:
            return 1.12
        t = min(1.0, (ax - 5.42) / 0.58)
        return 0.26 + 0.86 * math.sqrt(max(0.0, 1.0 - t * t))

    def bridge_z_bot(x_val: float) -> float:
        for xl, xr in spans:
            if xl < x_val < xr:
                u = (x_val - xl) / (xr - xl)
                return 0.22 + 0.56 * (math.sin(math.pi * u) ** 0.78)
        return 0.18

    xs_bridge = sorted({
        round(x, 4)
        for x in (
            [-6.00, -5.92, -5.76, -5.58, -5.42, -5.05, 5.05, 5.42, 5.58, 5.76, 5.92, 6.00]
            + [xl + (xr - xl) * k / 10.0 for xl, xr in spans for k in range(11)]
            + [-2.24, -1.82, -1.40, 1.40, 1.82, 2.24]
        )
    })

    # Main armored mid-steel bridge core (chamfered octagonal cross-section in Y-Z!)
    core_b_rings = []
    for xv in xs_bridge:
        zt = bridge_z_top(xv)
        zb = min(bridge_z_bot(xv), zt - 0.10)
        ch = min(0.08, (zt - zb) * 0.28)
        core_b_rings.append([
            (xv, -1.24, zb + ch),
            (xv, -1.14, zb),
            (xv,  1.14, zb),
            (xv,  1.24, zb + ch),
            (xv,  1.24, zt - ch),
            (xv,  1.14, zt),
            (xv, -1.14, zt),
            (xv, -1.24, zt - ch),
        ])
    add_sweep_rings(bm_mid, core_b_rings, closed_loop=False, cap_ends=True)

    # Heavy dark-steel outer armor cheek plates flanking -Y and +Y of the triple-arch bridge!
    for side in (-1.0, 1.0):
        fl_rings = []
        y_in = side * 1.18
        y_out = side * 1.36
        for xv in xs_bridge:
            zt = bridge_z_top(xv) - 0.04
            zb = min(bridge_z_bot(xv), zt - 0.08)
            if side > 0:
                fl_rings.append([(xv, y_in, zb), (xv, y_out, zb + 0.02), (xv, y_out, zt - 0.02), (xv, y_in, zt)])
            else:
                fl_rings.append([(xv, y_out, zb + 0.02), (xv, y_in, zb), (xv, y_in, zt), (xv, y_out, zt - 0.02)])
        add_sweep_rings(bm_dark, fl_rings, closed_loop=False, cap_ends=True)

    # Continuous warm-amber under-arch telemetry light strips tracing all 3 arch soffits on both -Y and +Y faces!
    for x_l, x_r in spans:
        xm = 0.5 * (x_r + x_l)
        hx = 0.5 * (x_r - x_l) * 0.88
        for side_y in (-1.34, 1.34):
            arch_rings = []
            for k in range(9):
                ang = math.pi * k / 8.0
                ax = xm - hx * math.cos(ang)
                az = 0.25 + 0.56 * (math.sin(ang) ** 0.78)
                arch_rings.append([
                    (ax, side_y - 0.032, az - 0.025),
                    (ax, side_y + 0.032, az - 0.025),
                    (ax, side_y + 0.032, az + 0.045),
                    (ax, side_y - 0.032, az + 0.045),
                ])
            add_sweep_rings(bm_amber, arch_rings, closed_loop=False, cap_ends=True)

    # Heavy dark-steel bolted end collector manifold boxes (X = +-5.52 m) with amber flow indicators!
    for sx in (-1.0, 1.0):
        add_box(bm_dark, (sx * 5.45, 0.0, 1.18), (0.76, 1.48, 0.34), bevel=0.04, segs=1)
        add_box(bm_amber, (sx * 5.83, 0.0, 0.72), (0.06, 0.86, 0.11), bevel=0.015, segs=1)
        add_box(bm_amber, (sx * 5.45, -0.75, 1.18), (0.44, 0.05, 0.08), bevel=0.012, segs=1)
        add_box(bm_amber, (sx * 5.45,  0.75, 1.18), (0.44, 0.05, 0.08), bevel=0.012, segs=1)

    # 2. Twin Parallel Insulated Cryo-Coolant Supply/Return Pipes (running X = -5.45..+5.45 m with curved 90 deg elbows!)
    for py in (-0.30, 0.30):
        pipe_pts = [
            (-5.45, py, 1.14),
            (-5.42, py, 1.38),
            (-5.24, py, 1.50),
            (-4.95, py, 1.54),
            ( 4.95, py, 1.54),
            ( 5.24, py, 1.50),
            ( 5.42, py, 1.38),
            ( 5.45, py, 1.14),
        ]
        add_pipe_path(bm_ti, pipe_pts, radius=0.132, segs=12, cap=True)

    # 3. 6 Armored Manifold Distribution Blocks + Saddle Clamps + 6 Swept Vertical Radiator Fin Modules!
    mod_xs = [-4.35, -2.61, -0.87, 0.87, 2.61, 4.35]  # 6 evenly spaced modules (spacing 1.74 m)

    # Intermediate pipe saddle clamp rings halfway between radiator modules
    for i in range(len(mod_xs) - 1):
        mx = 0.5 * (mod_xs[i] + mod_xs[i + 1])
        add_box(bm_dark, (mx, 0.0, 1.34), (0.20, 1.06, 0.46), bevel=0.03, segs=1)
        add_box(bm_charcoal, (mx, 0.0, 1.54), (0.24, 0.96, 0.20), bevel=0.02, segs=1)

    # Helper: smooth swept top curve Z_top(y) of each radiator cowl (rises dramatically from -Y to +Y crest Z = 6.40 m!)
    def cowl_top_z(y_val: float) -> float:
        # y_val in [-1.10, +1.36] -> t in [0, 1]
        t = max(0.0, min(1.0, (y_val + 1.10) / 2.46))
        return 5.34 + 1.06 * (t ** 0.72)

    for mx in mod_xs:
        # A. Heavy bolted dark-steel manifold distribution valve block around twin cryo-pipes
        add_box(bm_dark, (mx, 0.0, 1.44), (0.58, 1.24, 0.64), bevel=0.045, segs=1)
        # Dual warm-amber heat-exchange header indicator strips on -Y and +Y faces of valve block
        for sy in (-0.625, 0.625):
            add_box(bm_amber, (mx, sy, 1.48), (0.34, 0.045, 0.085), bevel=0.012, segs=1)
        for dx in (-0.20, 0.20):
            for dy in (-0.46, 0.46):
                add_hex_bolt(bm_bolts, (mx + dx, dy, 1.76), (0, 0, 1), radius=0.036, height=0.030)

        # B. 3 Curved Insulated Cryo-Feed Riser Tubes emerging from the manifold block into the radiator sail bottom header!
        for rx_off, ry_end in ((-0.12, -0.34), (0.0, 0.02), (0.12, 0.38)):
            riser_pts = [
                (mx + rx_off, ry_end * 0.45, 1.66),
                (mx + rx_off, ry_end * 0.68, 1.88),
                (mx + rx_off, ry_end * 0.94, 2.08),
                (mx + rx_off, ry_end,        2.32),
            ]
            add_pipe_path(bm_ti, riser_pts, radius=0.044, segs=8, cap=True)

        # C. Swept Armored Spine Pylon & Arched Protective Cowl Frame (watertight closed solids!)
        # Flared aerodynamic rear spine column rising on the -Y side (pure quad sweep along Z!)
        spine_st = [
            (1.06, -1.46, -0.66),
            (1.65, -1.32, -0.76),
            (2.40, -1.24, -0.84),
            (5.12, -1.24, -0.84),
            (5.38, -1.20, -0.96),
        ]
        sp_rings = []
        for sz, y0, y1 in spine_st:
            sp_rings.append([
                (mx - 0.16, y0, sz),
                (mx + 0.16, y0, sz),
                (mx + 0.16, y1, sz),
                (mx - 0.16, y1, sz),
            ])
        add_sweep_rings(bm_mid, sp_rings, closed_loop=False, cap_ends=True)
        # Heavy dark-steel armor rib clamping the spine base to the bridge
        add_box(bm_dark, (mx, -1.08, 1.48), (0.42, 0.88, 0.78), bevel=0.04, segs=1)
        # Outer dark-steel spine reinforcement channel along the back edge (-Y)
        add_box(bm_dark, (mx, -1.24, 3.65), (0.24, 0.14, 3.35), bevel=0.025, segs=1)

        # Swept arched top & front (+Y) protective cowl frame + bottom collector header forming a closed U-arch around fins!
        cowl_path = [
            (mx, -0.94, 2.24),
            (mx,  1.16, 2.24),
            (mx,  1.34, 2.40),
            (mx,  1.38, 6.18),
            (mx,  1.26, 6.36),
            (mx,  1.06, 6.40),  # Outer cowl top reaches Z = 6.50 m cleanly!
            (mx,  0.60, 6.28),
            (mx,  0.05, 6.06),
            (mx, -0.52, 5.74),
            (mx, -0.96, 5.38),
            (mx, -1.04, 5.06),
            (mx, -1.04, 2.38),
        ]
        # Build closed cowl frame loop as a watertight lofted frame!
        cowl_rings = []
        n_cp = len(cowl_path)
        for i in range(n_cp):
            p_prev = Vector(cowl_path[(i - 1) % n_cp])
            p_cur = Vector(cowl_path[i])
            p_next = Vector(cowl_path[(i + 1) % n_cp])
            t1 = (p_cur - p_prev).normalized()
            t2 = (p_next - p_cur).normalized()
            tang = (t1 + t2).normalized()
            # Inward normal in Y-Z plane (cross with +X)
            in_n = Vector((1.0, 0.0, 0.0)).cross(tang).normalized()
            # Keep inward normal pointing toward sail interior (0.18, 4.10)
            to_ctr = Vector((0.0, 0.18 - p_cur.y, 4.10 - p_cur.z))
            if in_n.dot(to_ctr) < 0:
                in_n = -in_n
            # Chamfered hexagonal tube cross-section (hw_x = 0.165, thickness along in_n = 0.145)
            hw = 0.165
            th_out = 0.065
            th_in = 0.085
            x_v = Vector((1.0, 0.0, 0.0))
            cowl_rings.append([
                p_cur + x_v * hw - in_n * th_out,
                p_cur + x_v * (hw * 0.72) + in_n * th_in,
                p_cur - x_v * (hw * 0.72) + in_n * th_in,
                p_cur - x_v * hw - in_n * th_out,
                p_cur - x_v * (hw * 0.78) - in_n * (th_out + 0.035),
                p_cur + x_v * (hw * 0.78) - in_n * (th_out + 0.035),
            ])
        add_sweep_rings(bm_mid, cowl_rings, closed_loop=True, cap_ends=False)

        # Warm-amber recessed heat-exchange perimeter strip tucked along the inner cowl arch!
        amber_rings = []
        for i in range(n_cp):
            p_prev = Vector(cowl_path[(i - 1) % n_cp])
            p_cur = Vector(cowl_path[i])
            p_next = Vector(cowl_path[(i + 1) % n_cp])
            tang = ((p_cur - p_prev).normalized() + (p_next - p_cur).normalized()).normalized()
            in_n = Vector((1.0, 0.0, 0.0)).cross(tang).normalized()
            if in_n.dot(Vector((0.0, 0.18 - p_cur.y, 4.10 - p_cur.z))) < 0:
                in_n = -in_n
            c_in = p_cur + in_n * 0.092
            x_v = Vector((1.0, 0.0, 0.0))
            amber_rings.append([
                c_in + x_v * 0.125 - in_n * 0.015,
                c_in + x_v * 0.125 + in_n * 0.022,
                c_in - x_v * 0.125 + in_n * 0.022,
                c_in - x_v * 0.125 - in_n * 0.015,
            ])
        add_sweep_rings(bm_amber, amber_rings, closed_loop=True, cap_ends=False)

        # D. 11 Crisp Vertical Anodized Titanium Radiator Fin Blades inside the cowl aperture!
        # Spans Y in [-0.82, +1.18], Z from bottom header (2.30) cleanly up to the swept top arch!
        n_fins = 11
        y_start, y_end = -0.82, 1.18
        for fk in range(n_fins):
            fy = y_start + (y_end - y_start) * fk / (n_fins - 1)
            z_bot = 2.30
            z_top = cowl_top_z(fy) - 0.14
            if z_top <= z_bot + 0.25:
                continue
            fh = z_top - z_bot
            # Thin closed watertight blade: 0.22 m wide along X, 0.026 m thick along Y!
            add_box(bm_fins, (mx, fy, z_bot + 0.5 * fh), (0.215, 0.026, fh))

        # E. 2 Horizontal Armored Dark-Steel Thermal Stiffening Collector Bars across the vertical fins!
        for bar_z in (3.55, 4.82):
            add_box(bm_dark, (mx, 0.18, bar_z), (0.28, 2.26, 0.075), bevel=0.012, segs=1)

    objs.append(link_mesh("radiator_plinth_concrete", bm_conc, mats["lunar_plinth_concrete"], sharp_deg=36.0))
    objs.append(link_mesh("radiator_armor_dark", bm_dark, mats["armor_dark_steel"], sharp_deg=38.0))
    objs.append(link_mesh("radiator_cowl_steel", bm_mid, mats["armor_mid_steel"], sharp_deg=38.0))
    objs.append(link_mesh("radiator_cryo_pipes", bm_ti, mats["titanium_light"], sharp_deg=42.0))
    objs.append(link_mesh("radiator_titanium_fins", bm_fins, mats["titanium_radiator"], smooth=False, uv_scale=0.6))
    objs.append(link_mesh("radiator_charcoal_trim", bm_charcoal, mats["armor_charcoal_trim"], sharp_deg=38.0))
    objs.append(link_mesh("radiator_bolts", bm_bolts, mats["armor_charcoal_trim"], sharp_deg=45.0, detail=3))
    objs.append(link_mesh("radiator_amber_strips", bm_amber, mats["amber_glow"], sharp_deg=40.0))

    bake_lights = [
        ("_BL_Rad_ArchL", (-3.6, 0.0, 0.45), 55, 0.6),
        ("_BL_Rad_ArchC", ( 0.0, 0.0, 0.45), 60, 0.6),
        ("_BL_Rad_ArchR", ( 3.6, 0.0, 0.45), 55, 0.6),
        ("_BL_Rad_FinL",  (-3.5, 0.2, 4.2),  70, 1.2),
        ("_BL_Rad_FinR",  ( 3.5, 0.2, 4.2),  70, 1.2),
    ]
    return objs, bake_lights


# ---------------------------------------------------------------------------
# MODEL 3: comm_mast (~8.5 x 8.5 x 24.0 m, <= 18,000 tris LOD0)
# ---------------------------------------------------------------------------
def build_comm_mast(mats: dict[str, bpy.types.Material]) -> tuple[list[bpy.types.Object], list[tuple]]:
    """Direction B deep-space & Exolune-pointing high-gain communications mast (faithful to comm_mast-clean.png)."""
    objs: list[bpy.types.Object] = []

    bm_conc = bmesh.new()
    bm_dark = bmesh.new()
    bm_mid = bmesh.new()
    bm_ti = bmesh.new()
    bm_dish = bmesh.new()
    bm_radome = bmesh.new()
    bm_charcoal = bmesh.new()
    bm_hazard = bmesh.new()
    bm_amber = bmesh.new()
    bm_red = bmesh.new()
    bm_bolts = bmesh.new()

    # 1. Grounded Chamfered Octagonal Armored Foundation Plinth (X, Y in [-4.25, +4.25], Z = 0.00..0.46 m)
    # Regular octagon with phase=pi/8 has flat-to-flat = 2 * R * cos(pi/8) -> R = 4.58 gives exact 8.46 x 8.46 m!
    add_lathe_z(
        bm_conc, (0.0, 0.0),
        [(4.58, 0.00), (4.58, 0.18), (4.44, 0.26)],
        segs=8, phase=math.pi / 8.0,
    )
    add_lathe_z(
        bm_dark, (0.0, 0.0),
        [(4.40, 0.22), (4.40, 0.40), (4.24, 0.46)],
        segs=8, phase=math.pi / 8.0,
    )
    # 8 perimeter tie-down bolts + 6 warm-amber corner deck marker bollards around the plinth!
    for k in range(8):
        ang = math.tau * k / 8.0 + math.pi / 8.0
        bx, by = 4.02 * math.cos(ang), 4.02 * math.sin(ang)
        add_hex_bolt(bm_bolts, (bx, by, 0.46), (0, 0, 1), radius=0.075, height=0.06)
        if k in (0, 1, 2, 3, 5, 6):
            mx, my = 3.84 * math.cos(ang), 3.84 * math.sin(ang)
            add_cylinder(bm_dark, (mx, my, 0.45), (mx, my, 0.60), 0.11, 0.095, segs=8)
            add_cylinder(bm_amber, (mx, my, 0.59), (mx, my, 0.72), 0.08, 0.055, segs=8)

    # 2. Armored Equipment Bunker Base (Z = 0.44..3.60 m, X in [-2.15, +2.15], Y in [-0.20, +3.55])
    # Sculpted chamfered aerospace equipment housing on the +Y foot of the pylon (matching comm_mast-clean.png!)
    bunk_yz = [
        (-0.25, 0.44),
        ( 3.55, 0.44),
        ( 3.55, 2.72),
        ( 3.15, 3.38),
        ( 2.45, 3.60),
        (-0.25, 3.60),
    ]
    add_prism_yz(bm_ti, bunk_yz, -2.06, 2.06)
    # Heavy chamfered dark-steel armor ribs banding the bunker roof & corners
    for bx in (-2.04, -0.78, 0.78, 2.04):
        rib_yz = [
            (-0.25, 0.44),
            ( 3.62, 0.44),
            ( 3.62, 2.74),
            ( 3.18, 3.44),
            ( 2.46, 3.67),
            (-0.25, 3.67),
        ]
        add_prism_yz(bm_dark, rib_yz, bx - 0.10, bx + 0.10)

    # Recessed bolted steel pressure hatch door on -X bunker wall (matching comm_mast-clean.png!)
    add_box(bm_dark, (-2.12, 1.55, 1.54), (0.20, 1.66, 2.08), bevel=0.04, segs=1)
    add_box(bm_mid, (-2.20, 1.55, 1.54), (0.10, 1.38, 1.80), bevel=0.03, segs=1)
    # Reinforcement X-bars + rotary locking wheel on pressure hatch
    add_box(bm_dark, (-2.25, 1.55, 1.54), (0.06, 1.18, 0.12), rot=Euler((math.radians(42.0), 0, 0), "XYZ"), bevel=0.01)
    add_box(bm_dark, (-2.25, 1.55, 1.54), (0.06, 1.18, 0.12), rot=Euler((math.radians(-42.0), 0, 0), "XYZ"), bevel=0.01)
    add_cylinder(bm_charcoal, (-2.24, 1.55, 1.54), (-2.34, 1.55, 1.54), 0.24, 0.22, segs=12)
    # Overhead warm-amber hatch light bar + subtle hazard sill stripe
    add_box(bm_amber, (-2.18, 1.55, 2.72), (0.10, 1.24, 0.11), bevel=0.015, segs=1)
    add_box(bm_hazard, (-2.18, 1.55, 0.52), (0.10, 1.48, 0.12), bevel=0.01, segs=1)

    # Diagnostic telemetry service bay panel on opposite +X bunker wall (360 deg detail!)
    add_box(bm_dark, (2.12, 1.55, 1.72), (0.20, 1.60, 1.74), bevel=0.04, segs=1)
    add_box(bm_charcoal, (2.20, 1.55, 1.72), (0.08, 1.32, 1.44))
    add_box(bm_amber, (2.22, 1.55, 2.72), (0.10, 1.20, 0.10), bevel=0.015, segs=1)
    for dy in (-0.36, 0.0, 0.36):
        add_box(bm_mid, (2.23, 1.55 + dy, 1.72), (0.07, 0.24, 1.10), bevel=0.015)

    # Front (+Y) recessed louvered thermal exhaust bay with warm-amber inner glow (matching comm_mast-clean.png!)
    add_box(bm_dark, (0.0, 3.58, 1.74), (1.76, 0.20, 1.66), bevel=0.04, segs=1)
    add_box(bm_amber, (0.0, 3.60, 1.74), (1.42, 0.08, 1.34))
    for k in range(6):
        lz = 1.18 + k * 0.22
        add_box(bm_dark, (0.0, 3.66, lz), (1.48, 0.10, 0.055), rot=Euler((math.radians(-22.0), 0, 0), "XYZ"), bevel=0.008)

    # 3. Lattice-Free Sculptural Flared Monocoque Steel Pylon (Z = 0.44..20.15 m)
    # Station profile: (z, y_back (-Y), y_front (+Y), half_x)
    pylon_stations = [
        ( 0.44, -3.65,  0.35, 1.45),
        ( 1.80, -2.75,  0.15, 1.24),
        ( 3.60, -2.18, -0.08, 1.08),
        ( 5.80, -1.85, -0.24, 0.96),
        ( 8.20, -1.68, -0.32, 0.88),
        (11.00, -1.58, -0.36, 0.82),
        (14.00, -1.50, -0.40, 0.76),
        (17.00, -1.42, -0.44, 0.70),
        (19.60, -1.36, -0.48, 0.64),
        (20.15, -1.28, -0.54, 0.60),
    ]

    # Central dark-steel structural monocoque core web
    core_rings = []
    for z, yb, yf, hx in pylon_stations:
        cw = hx * 0.62
        core_rings.append([
            (-cw, yb + 0.06, z),
            ( cw, yb + 0.06, z),
            ( cw, yf - 0.06, z),
            (-cw, yf - 0.06, z),
        ])
    add_sweep_rings(bm_dark, core_rings, closed_loop=False, cap_ends=True)

    # Sculpted brushed satin-titanium outer monocoque cheek cladding on BOTH -X and +X flanks!
    for side in (-1.0, 1.0):
        cheek_rings = []
        for z, yb, yf, hx in pylon_stations:
            x_in = side * (hx * 0.56)
            x_out = side * hx
            ym = 0.5 * (yb + yf)
            if side > 0:
                cheek_rings.append([
                    (x_in,  yb, z),
                    (x_out, yb + 0.14, z),
                    (x_out, yf - 0.14, z),
                    (x_in,  yf, z),
                ])
            else:
                cheek_rings.append([
                    (x_out, yb + 0.14, z),
                    (x_in,  yb, z),
                    (x_in,  yf, z),
                    (x_out, yf - 0.14, z),
                ])
        add_sweep_rings(bm_ti, cheek_rings, closed_loop=False, cap_ends=True)

    # Horizontal bolted dark-steel structural stiffening collars at 5 heights
    for st_idx in (2, 4, 5, 6, 7):
        z, yb, yf, hx = pylon_stations[st_idx]
        ym = 0.5 * (yb + yf)
        dy = (yf - yb) + 0.14
        add_box(bm_dark, (0.0, ym, z), (hx * 2.0 + 0.16, dy, 0.30), bevel=0.03, segs=1)
        for sx in (-1.0, 1.0):
            add_hex_bolt(bm_bolts, (sx * (hx + 0.08), ym - dy * 0.26, z), (sx, 0, 0), radius=0.044, height=0.038)
            add_hex_bolt(bm_bolts, (sx * (hx + 0.08), ym + dy * 0.26, z), (sx, 0, 0), radius=0.044, height=0.038)

    # Continuous recessed warm-amber vertical spine light channels along front (+Y) & rear (-Y) edges!
    for edge_idx in (1, 2):  # 1 = yb (-Y back), 2 = yf (+Y front)
        sign = -1.0 if edge_idx == 1 else 1.0
        sp_rings = []
        for row in pylon_stations[1:-1]:
            z = row[0]
            ye = row[edge_idx]
            hx = row[3]
            aw = hx * 0.22
            sp_rings.append([
                (-aw, ye - sign * 0.06, z),
                ( aw, ye - sign * 0.06, z),
                ( aw, ye + sign * 0.04, z),
                (-aw, ye + sign * 0.04, z),
            ])
        add_sweep_rings(bm_amber, sp_rings, closed_loop=False, cap_ends=True)

    # Vertical recessed amber indicator portholes along the pylon flanks (matching comm_mast-clean.png!)
    for pz in (4.80, 12.60):
        for sx in (-1.0, 1.0):
            add_box(bm_dark, (sx * 0.94, -0.98, pz), (0.12, 0.28, 0.88), bevel=0.02, segs=1)
            add_box(bm_amber, (sx * 0.98, -0.98, pz), (0.06, 0.16, 0.68), bevel=0.015, segs=1)

    # Mid-mast cantilevered red aviation warning beacons (Z = 8.20 m, -X and +X flanks!)
    for sx in (-1.0, 1.0):
        add_box(bm_dark, (sx * 1.12, -0.98, 8.20), (0.48, 0.26, 0.16), bevel=0.02, segs=1)
        add_cylinder(bm_dark, (sx * 1.28, -0.98, 8.26), (sx * 1.28, -0.98, 8.44), 0.11, 0.095, segs=10)
        add_lathe_z(
            bm_red, (sx * 1.28, -0.98),
            [(0.088, 8.42), (0.092, 8.64), (0.065, 8.76), (0.02, 8.80)],
            segs=10,
        )

    # Helper to build cantilevered circular dish deck + solid tubular handrail + dual-axis gimbal + parabolic dish!
    def add_dish_platform_and_antenna(
        plat_center: Vector,
        plat_r: float,
        bracket_z0: float,
        dish_radius: float,
        dish_depth: float,
        aim_elev_deg: float,
        aim_az_deg: float,
        gimbal_h: float,
        segs_u: int,
        rings_r: int,
        rib_count: int,
    ):
        px, py, pz = plat_center.x, plat_center.y, plat_center.z
        # Swept curved structural cantilever support arm linking pylon front (-0.40) into platform underside!
        arm_rings = []
        for k in range(6):
            t = k / 5.0
            az = bracket_z0 + (pz - 0.14 - bracket_z0) * (t ** 0.72)
            ay_back = -0.55
            ay_front = -0.35 + (py + plat_r * 0.62 - (-0.35)) * (t ** 1.35)
            ahx = 0.56 - 0.14 * t
            arm_rings.append([
                (-ahx, ay_back, az),
                ( ahx, ay_back, az),
                ( ahx, ay_front, az),
                (-ahx, ay_front, az),
            ])
        add_sweep_rings(bm_dark, arm_rings, closed_loop=False, cap_ends=True)

        # Circular armored platform deck + chamfered rim + glowing warm-amber underside ring!
        add_lathe_z(
            bm_dark, (px, py),
            [(plat_r * 0.86, pz - 0.34), (plat_r, pz - 0.16), (plat_r, pz), (plat_r * 0.94, pz + 0.06)],
            segs=24,
        )
        add_lathe_z(
            bm_mid, (px, py),
            [(plat_r * 0.92, pz + 0.04), (plat_r * 0.92, pz + 0.10)],
            segs=24,
        )
        # Underside glowing amber perimeter ring (signature comm_mast detail!)
        add_lathe_z(
            bm_amber, (px, py),
            [(plat_r * 0.94, pz - 0.25), (plat_r * 1.01, pz - 0.21), (plat_r * 1.01, pz - 0.12), (plat_r * 0.94, pz - 0.10)],
            segs=24,
        )

        # Crisp solid tubular aerospace safety handrail around outer platform perimeter (NO wire mesh!)
        rail_r = plat_r - 0.09
        rail_h = 1.00 if plat_r > 1.6 else 0.88
        n_posts = 10
        rail_pts_top = []
        rail_pts_mid = []
        for k in range(n_posts + 1):
            # Sweep 250 degrees around the front +Y / sides of the circular deck (open at pylon junction -Y)
            ang = math.radians(-35.0 + 250.0 * k / n_posts)
            rx = px + rail_r * math.cos(ang)
            ry = py + rail_r * math.sin(ang)
            add_cylinder(bm_dark, (rx, ry, pz + 0.06), (rx, ry, pz + rail_h + 0.02), 0.028, 0.026, segs=6)
            rail_pts_top.append((rx, ry, pz + rail_h))
            rail_pts_mid.append((rx, ry, pz + rail_h * 0.54))
        add_pipe_path(bm_ti, rail_pts_top, radius=0.032, segs=8, cap=True)
        add_pipe_path(bm_dark, rail_pts_mid, radius=0.022, segs=6, cap=True)

        # Heavy Azimuth/Elevation Gimbal Pedestal Turret
        base_r = min(plat_r * 0.44, dish_radius * 0.36)
        add_lathe_z(
            bm_dark, (px, py),
            [(base_r * 1.15, pz + 0.08), (base_r * 1.15, pz + 0.34), (base_r * 0.92, pz + 0.48), (base_r * 0.86, pz + gimbal_h * 0.65)],
            segs=16,
        )
        # Twin forged elevation trunnion yoke arms rising from azimuth turret to dish pivot
        pivot = Vector((px, py + 0.10, pz + gimbal_h))
        yoke_span = base_r * 0.85
        for sx in (-1.0, 1.0):
            add_box(bm_dark, (px + sx * yoke_span, py + 0.04, pz + gimbal_h * 0.72), (0.20, 0.48, gimbal_h * 0.72), bevel=0.03, segs=1)
        # Horizontal elevation trunnion axle through pivot
        add_cylinder(bm_mid, (px - yoke_span - 0.16, pivot.y, pivot.z), (px + yoke_span + 0.16, pivot.y, pivot.z), 0.18, 0.18, segs=12)

        # Aim vector toward Exolune (+Y at aim_elev_deg, slight azimuth rotation around Z)
        el = math.radians(aim_elev_deg)
        az = math.radians(aim_az_deg)
        aim_dir = Vector((math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))).normalized()
        dish_vertex = pivot + aim_dir * (dish_radius * 0.32)

        # Parabolic dish reflector (bright aerospace anodized satin finish!) + rear dome + ribs + rolled armored rim
        add_parabolic_dish(
            bm_dish, bm_dark, bm_mid,
            center=dish_vertex, aim_dir=aim_dir,
            radius=dish_radius, depth=dish_depth,
            thickness=max(0.06, dish_radius * 0.038),
            segs_u=segs_u, rings_r=rings_r, rib_count=rib_count,
        )

        # Central waveguide collar with glowing warm-amber telemetry ring at dish vertex!
        add_cylinder(bm_dark, dish_vertex - aim_dir * 0.08, dish_vertex + aim_dir * (dish_radius * 0.16), dish_radius * 0.16, dish_radius * 0.13, segs=14)
        add_cylinder(bm_amber, dish_vertex + aim_dir * (dish_radius * 0.04), dish_vertex + aim_dir * (dish_radius * 0.12), dish_radius * 0.175, dish_radius * 0.175, segs=14)

        # Focal point Cassegrain sub-reflector & cryogenic feedhorn pod + 3 rigid tripod struts!
        focal_dist = dish_radius * 0.64
        focus_pt = dish_vertex + aim_dir * focal_dist
        add_cylinder(bm_dark, focus_pt - aim_dir * (dish_radius * 0.12), focus_pt + aim_dir * (dish_radius * 0.10), dish_radius * 0.12, dish_radius * 0.095, segs=14)
        add_cylinder(bm_radome, focus_pt + aim_dir * (dish_radius * 0.09), focus_pt + aim_dir * (dish_radius * 0.18), dish_radius * 0.092, dish_radius * 0.045, segs=14)
        add_cylinder(bm_amber, focus_pt + aim_dir * (dish_radius * 0.02), focus_pt + aim_dir * (dish_radius * 0.06), dish_radius * 0.115, dish_radius * 0.115, segs=14)

        ref = Vector((1, 0, 0)) if abs(aim_dir.z) > 0.92 else Vector((0, 0, 1))
        x_ax = aim_dir.cross(ref).normalized()
        y_ax = aim_dir.cross(x_ax).normalized()
        for k in range(3):
            ang = math.radians(30.0 + 120.0 * k)
            rad_v = x_ax * math.cos(ang) + y_ax * math.sin(ang)
            r_anchor = dish_radius * 0.72
            z_anchor = dish_depth * (r_anchor / dish_radius) ** 2 - 0.02
            p_start = dish_vertex + rad_v * r_anchor + aim_dir * z_anchor
            p_end = focus_pt - aim_dir * (dish_radius * 0.05) + rad_v * (dish_radius * 0.09)
            add_cylinder(bm_ti, p_start, p_end, max(0.032, dish_radius * 0.022), max(0.024, dish_radius * 0.016), segs=8)

    # 4. Lower Cantilevered Deck + Hero 5.1 m Exolune High-Gain Parabolic Dish (Z ~ 9.35..15.2 m)
    add_dish_platform_and_antenna(
        plat_center=Vector((0.0, 1.28, 9.35)),
        plat_r=1.98,
        bracket_z0=6.30,
        dish_radius=2.55,   # D = 5.10 m hero deep-space parabolic dish!
        dish_depth=0.88,
        aim_elev_deg=45.0,  # Aimed directly at Exolune (45 deg elevation, +Y)!
        aim_az_deg=0.0,
        gimbal_h=1.98,
        segs_u=28,
        rings_r=6,
        rib_count=8,
    )

    # 5. Upper Cantilevered Deck + Secondary 2.65 m Telemetry Parabolic Dish (Z ~ 16.00..19.5 m)
    add_dish_platform_and_antenna(
        plat_center=Vector((0.0, 0.90, 16.00)),
        plat_r=1.26,
        bracket_z0=14.30,
        dish_radius=1.32,   # D = 2.64 m secondary telemetry dish!
        dish_depth=0.44,
        aim_elev_deg=38.0,
        aim_az_deg=12.0,
        gimbal_h=1.58,      # Clears 0.88 m deck handrail cleanly!
        segs_u=20,
        rings_r=5,
        rib_count=6,
    )

    # 6. Masthead Crown Collar, 4 Red Warning Beacons & Tapered Pinnacle Spire (Z = 19.75..24.000 m!)
    head_y = -0.91
    add_lathe_z(
        bm_dark, (0.0, head_y),
        [(0.72, 19.70), (1.06, 19.95), (1.06, 20.28), (0.86, 20.46), (0.56, 20.62)],
        segs=20,
    )
    add_lathe_z(
        bm_amber, (0.0, head_y),
        [(1.08, 20.04), (1.08, 20.18)],
        segs=20,
    )
    # 4 cardinal masthead red aviation warning beacons around the crown ring
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        bx = 0.84 * math.cos(ang)
        by = head_y + 0.84 * math.sin(ang)
        add_cylinder(bm_dark, (bx, by, 20.26), (bx, by, 20.46), 0.10, 0.085, segs=10)
        add_lathe_z(
            bm_red, (bx, by),
            [(0.08, 20.44), (0.085, 20.66), (0.06, 20.78), (0.02, 20.82)],
            segs=10,
        )

    # Stepped tapered machined titanium & ceramic-ring pinnacle communications spire (Z = 20.55..23.62 m)
    add_lathe_z(
        bm_ti, (0.0, head_y),
        [
            (0.46, 20.55), (0.34, 21.05), (0.20, 21.35),
            (0.16, 22.40), (0.095, 22.65), (0.065, 23.60),
        ],
        segs=16,
    )
    # Dielectric ceramic impedance-matching rings along spire
    for rz, rr in ((21.35, 0.25), (22.42, 0.20)):
        add_lathe_z(bm_radome, (0.0, head_y), [(rr, rz - 0.08), (rr * 1.04, rz), (rr, rz + 0.08)], segs=14)

    # Pinnacle red aviation warning beacon reaching exact Z = 24.000 m!
    add_lathe_z(
        bm_dark, (0.0, head_y),
        [(0.11, 23.54), (0.12, 23.66), (0.10, 23.70)],
        segs=12,
    )
    add_lathe_z(
        bm_red, (0.0, head_y),
        [(0.095, 23.68), (0.11, 23.82), (0.09, 23.94), (0.04, 24.000)],
        segs=12,
    )

    objs.append(link_mesh("comm_plinth_concrete", bm_conc, mats["lunar_plinth_concrete"], sharp_deg=36.0))
    objs.append(link_mesh("comm_armor_dark", bm_dark, mats["armor_dark_steel"], sharp_deg=38.0))
    objs.append(link_mesh("comm_armor_mid", bm_mid, mats["armor_mid_steel"], sharp_deg=38.0))
    objs.append(link_mesh("comm_titanium_skin", bm_ti, mats["titanium_light"], sharp_deg=40.0))
    objs.append(link_mesh("comm_dish_reflector", bm_dish, mats["dish_reflector"], sharp_deg=42.0))
    objs.append(link_mesh("comm_radome_ceramic", bm_radome, mats["titanium_ceramic_matte"], sharp_deg=40.0))
    objs.append(link_mesh("comm_charcoal_trim", bm_charcoal, mats["armor_charcoal_trim"], sharp_deg=38.0))
    objs.append(link_mesh("comm_hazard_trim", bm_hazard, mats["hazard_yellow"], sharp_deg=38.0, detail=2))
    objs.append(link_mesh("comm_bolts", bm_bolts, mats["armor_charcoal_trim"], sharp_deg=45.0, detail=3))
    objs.append(link_mesh("comm_amber_lights", bm_amber, mats["amber_glow"], sharp_deg=38.0))
    objs.append(link_mesh("comm_red_beacons", bm_red, mats["red_beacon"], sharp_deg=38.0))

    bake_lights = [
        ("_BL_Com_BunkF", ( 0.0,  3.9, 1.75), 65, 0.5),
        ("_BL_Com_Hatch", (-2.5,  1.5, 2.50), 50, 0.5),
        ("_BL_Com_Plat1", ( 0.0,  1.6, 8.80), 85, 0.8),
        ("_BL_Com_Dish1", ( 0.0,  2.4, 12.6), 75, 0.8),
        ("_BL_Com_Plat2", ( 0.0,  1.1, 15.6), 60, 0.6),
        ("_BL_Com_Head",  ( 0.0, -0.9, 20.6), 70, 0.6),
    ]
    return objs, bake_lights


BUILDERS = {
    "solar_tower": build_solar_tower,
    "radiator_array": build_radiator_array,
    "comm_mast": build_comm_mast,
}


# ---------------------------------------------------------------------------
# Collision Hull Export (walk_triangles & wall_triangles so player cannot walk through!)
# ---------------------------------------------------------------------------
def build_collision_json(asset_id: str, out_dir: Path) -> Path:
    """Export crisp closed wall-hull collision triangles blocking player traversal through bases & masts."""
    bm = bmesh.new()
    if asset_id == "solar_tower":
        # Octagonal plinth & generator base hull (R = 2.78 m, Z = 0.0..3.6 m) + mast column (Z = 0.0..18.0 m)
        add_lathe_z(bm, (0.0, 0.0), [(2.78, 0.0), (2.78, 3.60)], segs=12)
        add_box(bm, (0.0, 0.90, 9.00), (2.05, 1.95, 18.00))
    elif asset_id == "radiator_array":
        # Full armored manifold bridge + radiator sail envelope (12.05 x 3.20 x 6.50 m)
        add_box(bm, (0.0, 0.0, 3.25), (12.06, 3.20, 6.50))
    elif asset_id == "comm_mast":
        # Octagonal foundation + armored equipment bunker + flared monocoque pylon
        add_lathe_z(bm, (0.0, 0.0), [(4.28, 0.0), (4.28, 0.60)], segs=8, phase=math.pi / 8.0)
        add_box(bm, (0.0, 1.65, 2.05), (4.45, 4.05, 4.10))
        add_box(bm, (0.0, -1.60, 3.50), (3.10, 4.20, 7.00))
        add_box(bm, (0.0, -0.95, 13.50), (2.10, 1.75, 13.50))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    wall_tris = []
    for f in bm.faces:
        if abs(f.normal.z) < 0.72:
            wall_tris.append([[round(float(v.co.x), 4), round(float(v.co.y), 4), round(float(v.co.z), 4)] for v in f.verts])
    bm.free()

    col_path = out_dir / "collision.json"
    col_path.write_text(json.dumps({"walk_triangles": [], "wall_triangles": wall_tris}) + "\n", encoding="utf8")
    print(f"  [COLLISION] {asset_id}: {len(wall_tris)} wall tris -> {col_path.name}", flush=True)
    return col_path


# ---------------------------------------------------------------------------
# Zero-Overlap UV1 (UVLightmap) Packing & Cycles OPTIX GI Lightmap Bake
# ---------------------------------------------------------------------------
def pack_uv_lightmap(all_objs: list[bpy.types.Object], size: int = 1024) -> list[bpy.types.Object]:
    from furnished_contacts import mesh_arrays, receivers

    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get("UVMap"):
            box_project_uv(o, scale=0.5, layer_name="UVMap")
        lm_uv = o.data.uv_layers.get("UVLightmap") or o.data.uv_layers.new(name="UVLightmap")
        lm_uv.active = True
        bake_objs.append(o)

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
            tot += float(
                0.5
                * np.abs(
                    (tuv[:, 1, 0] - tuv[:, 0, 0]) * (tuv[:, 2, 1] - tuv[:, 0, 1])
                    - (tuv[:, 2, 0] - tuv[:, 0, 0]) * (tuv[:, 1, 1] - tuv[:, 0, 1])
                ).sum()
            )
        return tot

    bpy.ops.object.select_all(action="DESELECT")
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers["UVLightmap"]
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(42.0),
        margin_method="FRACTION",
        island_margin=0.0014,
        area_weight=0.5,
        correct_aspect=True,
        scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

    for shape, margin in [
        ("CONCAVE", 0.0024),
        ("CONCAVE", 0.0032),
        ("CONVEX",  0.0030),
        ("AABB",    0.0034),
        ("AABB",    0.0044),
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
        print(f"  [UV1] {shape:7s} margin={margin:.4f} -> conflicts={conflicts}, uv_area={cov:.3f}", flush=True)
        if conflicts == 0 and cov >= 0.22:
            bpy.context.scene["lighting_pack"] = f"{shape} {margin} (area={cov:.3f})"
            return bake_objs
        fixed_any = sum(split_conflicting_polys(o, size) for o in bake_objs)
        if fixed_any:
            print(f"  [UV1] Detached {fixed_any} self-overlapping polygons -> repacking...", flush=True)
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
            print(f"  [UV1] Repacked {shape:7s} margin={margin:.4f} -> conflicts={conflicts}, uv_area={cov:.3f}", flush=True)
            if conflicts == 0 and cov >= 0.22:
                bpy.context.scene["lighting_pack"] = f"{shape} {margin} (area={cov:.3f})"
                return bake_objs
    raise RuntimeError("UV1 packing failed to reach 0 overlapping texels on 1024x1024 grid")


def configure_optix_cycles(samples: int = 128):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 2
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        any_gpu = False
        for d in prefs.devices:
            if d.type in ("OPTIX", "CUDA"):
                d.use = True
                any_gpu = True
        scene.cycles.device = "GPU" if any_gpu else "CPU"
    except Exception:
        scene.cycles.device = "CPU"


def bake_lightmap(
    asset_id: str,
    all_objs: list[bpy.types.Object],
    bake_light_defs: list[tuple],
    out_dir: Path,
    size: int = 1024,
    samples: int = 128,
) -> Path:
    bake_objs = pack_uv_lightmap(all_objs, size=size)

    with gpu_lock(GPU_LOCK_PATH, owner=f"lunar-power-comms-bake-{asset_id}"):
        configure_optix_cycles(samples=samples)
        scene = bpy.context.scene
        scene.render.bake.margin = 4
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.use_clear = True

        # Ground plane at Z = 0.0 simulating dark lunar regolith albedo (0.12)
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=80.0)
        g_mat = bpy.data.materials.new("_BakeRegolith")
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.12, 0.12, 0.125, 1.0)
        g_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.94
        ground = link_mesh("_BakeRegolith", bm_g, g_mat, smooth=False)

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

        print(f"  [BAKE {asset_id}] 1/3 Cycles OPTIX AO ({samples} spp)...", flush=True)
        world.light_settings.distance = 3.2
        img_ao = setup_bake_image("_BakeAO")
        bpy.ops.object.bake(type="AO")
        ao_raw, bake_mask = read_bake(img_ao)
        if bake_mask.mean() < 0.15 or ao_raw[bake_mask].std() < 0.008:
            raise RuntimeError(f"Empty/flat AO bake for {asset_id}: mask={bake_mask.mean():.3f}")
        ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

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
        sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=3, dilate_iters=32, fallback=0.65)

        print(f"  [BAKE {asset_id}] 3/3 Cycles OPTIX Local Amber/Beacon GI ({samples} spp)...", flush=True)
        bg_w.inputs["Strength"].default_value = 0.0
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val * 1.45

        bake_lights = []
        for lname, loc, energy, radius in bake_light_defs:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.62, 0.20)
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
        lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.22, smooth_iters=3, dilate_iters=32, fallback=0.04)

        # Restore scene state cleanly before saving master.blend & exporting master.glb
        for bsdf, val in saved_emit:
            bsdf.inputs["Emission Strength"].default_value = val
        for m in bpy.data.materials:
            if m.node_tree:
                old = m.node_tree.nodes.get("_BakeTarget")
                if old:
                    m.node_tree.nodes.remove(old)
        for o in [ground, *bake_lights]:
            bpy.data.objects.remove(o, do_unlink=True)
        for o in all_objs:
            o.data.uv_layers.active = o.data.uv_layers["UVMap"]
            o.data.uv_layers["UVMap"].active_render = True

        rgba = np.zeros((size, size, 4), dtype=np.uint8)
        rgba[:, :, 0] = np.rint(ao_map * 255.0).astype(np.uint8)
        rgba[:, :, 1] = np.rint(sky_map * 255.0).astype(np.uint8)
        rgba[:, :, 2] = np.rint(lamp_map * 255.0).astype(np.uint8)
        rgba[:, :, 3] = 255
        lm_path = out_dir / "lightmap.png"
        write_png_rgba(lm_path, rgba)

        # Save diagnostic R/G/B strip preview
        r2 = rgba.reshape(size // 2, 2, size // 2, 2, 4).mean(axis=(1, 3)).astype(np.uint8)
        prev_rgb = np.hstack([np.repeat(r2[:, :, k : k + 1], 3, axis=2) for k in range(3)])
        write_png_rgb(out_dir / "lightmap_preview.png", prev_rgb)
        print(
            f"  [BAKED] {lm_path.name} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})",
            flush=True,
        )
        return lm_path


# ---------------------------------------------------------------------------
# Export Single Asset (master.blend, master.glb, collision.json, lightmap.png, source.json)
# ---------------------------------------------------------------------------
def export_asset(asset_id: str, out_root: Path, scans: Path, bake_samples: int = 128) -> dict:
    spec = ASSET_SPECS[asset_id]
    out_dir = out_root / asset_id
    out_dir.mkdir(parents=True, exist_ok=True)

    clear_scene()
    mats = build_materials(scans)
    all_objs, bake_light_defs = BUILDERS[asset_id](mats)

    # Exact grounding check & snap lo[2] = 0.0000
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices], dtype=np.float64)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    if abs(lo[2]) > 1e-6:
        dz = -float(lo[2])
        for o in all_objs:
            for v in o.data.vertices:
                v.co.z += dz
            o.data.update()
        pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices], dtype=np.float64)
        lo, hi = pts.min(axis=0), pts.max(axis=0)

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = asset_id
        print(f"  [{asset_id}] {o.name:28s}: {t:5d} tris", flush=True)
    sz = hi - lo
    print(
        f"  [{asset_id}] TOTAL LOD0 = {total_tris:,} tris (max {spec['tri_max']:,}) | "
        f"bounds = {np.round(lo, 4).tolist()} .. {np.round(hi, 4).tolist()} | size = {np.round(sz, 3).tolist()}",
        flush=True,
    )
    if total_tris > spec["tri_max"]:
        raise ValueError(f"{asset_id} exceeds LOD0 tri budget: {total_tris} > {spec['tri_max']}")

    # Pack zero-overlap UV1 & bake Cycles OPTIX GI lightmap (under shared GPU lock!)
    lm_path = bake_lightmap(asset_id, all_objs, bake_light_defs, out_dir, size=1024, samples=bake_samples)

    # Build clean wall-hull collision.json
    col_path = build_collision_json(asset_id, out_dir)

    # Save master.blend & export master.glb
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
        "label": spec["label"],
        "floors": 1,
        "aaa_exterior": True,
        "direction": "B, steel and armour",
        "backend": "Blender 5.2 deterministic CAD Direction B lunar power/comms infrastructure + 2K CC0 PBR scans + Cycles OPTIX GI lightmap",
        "neural_mesh": False,
        "reference_image": str(ref_png).replace("\\", "/"),
        "reference_image_sha256": sha256_file(ref_png) if ref_png.is_file() else "",
        "style_reference": str(STYLE_REF_PNG).replace("\\", "/"),
        "style_reference_sha256": sha256_file(STYLE_REF_PNG) if STYLE_REF_PNG.is_file() else "",
        "master_sha256": sha256_file(glb_path),
        "blend_sha256": sha256_file(blend_path),
        "lightmap": str(lm_path).replace("\\", "/"),
        "lightmap_sha256": sha256_file(lm_path),
        "collision": str(col_path).replace("\\", "/"),
        "collision_sha256": sha256_file(col_path),
        "scans_dir": str(scans).replace("\\", "/"),
        "material_profiles": mat_profiles,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "triangles": int(total_tris),
        "orientation_notes": spec["orientation_notes"],
        "fittings": {"parts": {}, "assemblies": {}},
        "tools": {
            Path(__file__).name: sha256_file(Path(__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (out_dir / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(f"[DONE] {asset_id}: {glb_path} ({total_tris:,} tris, sha={source['master_sha256'][:12]})", flush=True)
    return source


# ---------------------------------------------------------------------------
# Combined 3x2 Cycles OPTIX Studio Review Contact Sheet (Under GPU Lock!)
# ---------------------------------------------------------------------------
def setup_lunar_studio_lighting(dusk: bool = False):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("LunarStudioWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    if dusk:
        # Deep lunar night / twilight terminator sky with subtle cool Exolune earthshine fill
        bg.inputs["Color"].default_value = (0.012, 0.020, 0.036, 1.0)
        bg.inputs["Strength"].default_value = 0.28
    else:
        # Airless crisp lunar day with dark space zenith + cool studio rim readability
        bg.inputs["Color"].default_value = (0.045, 0.056, 0.072, 1.0)
        bg.inputs["Strength"].default_value = 0.55
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Primary harsh low-angle lunar Sun light (grazing ~14 deg in day, ~5 deg grazing rim in dusk!)
    sun_d = bpy.data.lights.new("LunarSun", "SUN")
    sun_d.energy = 1.6 if dusk else 7.2
    sun_d.angle = math.radians(0.55)
    sun_d.color = (1.0, 0.86, 0.72) if dusk else (1.0, 0.98, 0.95)
    sun_o = bpy.data.objects.new("LunarSun", sun_d)
    if dusk:
        sun_o.rotation_euler = Euler((math.radians(82.0), 0.0, math.radians(-145.0)), "XYZ")
    else:
        sun_o.rotation_euler = Euler((math.radians(66.0), 0.0, math.radians(-38.0)), "XYZ")
    bpy.context.collection.objects.link(sun_o)

    # Cool blue-silver Exolune earthshine key/fill (45 deg elevation from North/+Y!)
    exo_d = bpy.data.lights.new("ExoluneEarthshine", "SUN")
    exo_d.energy = 0.52 if dusk else 1.25
    exo_d.angle = math.radians(6.0)
    exo_d.color = (0.62, 0.78, 1.0)
    exo_o = bpy.data.objects.new("ExoluneEarthshine", exo_d)
    exo_o.rotation_euler = Euler((math.radians(45.0), 0.0, math.radians(165.0)), "XYZ")
    bpy.context.collection.objects.link(exo_o)

    # Dark sintered lunar regolith studio floor at Z = 0.0
    bm_fl = bmesh.new()
    bmesh.ops.create_grid(bm_fl, x_segments=1, y_segments=1, size=140.0)
    fl_mat = bpy.data.materials.new("LunarStudioRegolith")
    fl_bsdf = fl_mat.node_tree.nodes["Principled BSDF"]
    fl_bsdf.inputs["Base Color"].default_value = (0.095, 0.100, 0.108, 1.0)
    fl_bsdf.inputs["Roughness"].default_value = 0.90
    link_mesh("LunarStudioFloor", bm_fl, fl_mat, smooth=False)


def look_at(cam_obj: bpy.types.Object, eye: Vector, target: Vector, lens: float = 38.0):
    cam_obj.location = eye
    direction = (target - eye).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 500.0


def render_studio_sheet(out_root: Path, samples: int = 64) -> Path:
    """Render 3x2 Cycles OPTIX studio sheet: Row 1 = Lunar Day Hero, Row 2 = Rear / Dusk Amber & Beacon Glow."""
    tile_w, tile_h = 840, 560
    tmp_dir = DEFAULT_TMP
    tmp_dir.mkdir(parents=True, exist_ok=True)

    # Camera presets per asset: full-height framing from grounded Z=0.0 plinth to top spire/crest with clean margin!
    cam_presets = {
        "solar_tower": (
            Vector((18.5, -21.5, 9.8)), Vector((0.0, 0.0, 8.9)), 30.0,
            Vector((-18.5, 21.5, 10.2)), Vector((0.0, 0.0, 8.9)), 30.0,
        ),
        "radiator_array": (
            Vector((11.0, -10.2, 5.0)), Vector((0.0, 0.0, 3.0)), 37.0,
            Vector((-11.0, 9.8, 4.7)), Vector((0.0, 0.0, 3.1)), 37.0,
        ),
        "comm_mast": (
            Vector((-24.5, 25.5, 12.8)), Vector((0.0, 0.2, 11.8)), 28.0,
            Vector((24.5, -25.5, 13.4)), Vector((0.0, 0.0, 11.8)), 28.0,
        ),
    }

    order = ["solar_tower", "radiator_array", "comm_mast"]
    tiles: dict[tuple[int, int], np.ndarray] = {}

    with gpu_lock(GPU_LOCK_PATH, owner="lunar-power-comms-review-sheet"):
        for col, asset_id in enumerate(order):
            blend_path = out_root / asset_id / "master.blend"
            if not blend_path.is_file():
                raise FileNotFoundError(f"Missing {blend_path}; build assets before rendering sheet")

            day_eye, day_tgt, day_lens, dusk_eye, dusk_tgt, dusk_lens = cam_presets[asset_id]
            for row, (is_dusk, eye, tgt, lens, tag) in enumerate([
                (False, day_eye,  day_tgt,  day_lens,  "LUNAR DAY HERO"),
                (True,  dusk_eye, dusk_tgt, dusk_lens, "DUSK REAR / GLOW"),
            ]):
                bpy.ops.wm.open_mainfile(filepath=str(blend_path))
                configure_optix_cycles(samples=samples)
                scene = bpy.context.scene
                scene.render.resolution_x = tile_w
                scene.render.resolution_y = tile_h
                scene.render.resolution_percentage = 100
                scene.render.image_settings.file_format = "PNG"
                scene.view_settings.view_transform = "AgX"
                scene.view_settings.exposure = -0.35 if is_dusk else -0.55

                setup_lunar_studio_lighting(dusk=is_dusk)
                cam_d = bpy.data.cameras.new("StudioCam")
                cam_o = bpy.data.objects.new("StudioCam", cam_d)
                bpy.context.collection.objects.link(cam_o)
                scene.camera = cam_o
                look_at(cam_o, eye, tgt, lens=lens)

                tile_path = tmp_dir / f"_tile_{asset_id}_{row}.png"
                scene.render.filepath = str(tile_path)
                print(f"[RENDER] {asset_id:15s} row={row} ({tag}) -> {tile_path.name}", flush=True)
                bpy.ops.render.render(write_still=True)

                img = load_png_rgb_via_bpy(tile_path)
                # Crisp dark header label bar at top of each tile
                bar_h = 34
                img[:bar_h, :, :] = (img[:bar_h, :, :].astype(np.int32) * 35 // 100 + np.array([12, 15, 19])).clip(0, 255).astype(np.uint8)
                src_meta = json.loads((out_root / asset_id / "source.json").read_text(encoding="utf8"))
                tris = src_meta["triangles"]
                lo, hi = src_meta["bounds_z_up"]
                lbl = f"{asset_id} | {tag} | {tris} TRIS | {hi[0]-lo[0]:.1f}X{hi[1]-lo[1]:.1f}X{hi[2]-lo[2]:.1f}M"
                draw_text_rgb(img, 12, 10, lbl, color=(244, 192, 92) if is_dusk else (235, 240, 246), scale=2)
                tiles[(row, col)] = img

    # Assemble 3x2 sheet with thin slate dividers and title banner
    pad = 8
    banner_h = 48
    W = 3 * tile_w + 4 * pad
    H = banner_h + 2 * tile_h + 3 * pad
    sheet = np.full((H, W, 3), (18, 21, 26), dtype=np.uint8)
    draw_text_rgb(
        sheet, 18, 16,
        "EXOLUNE AAA LUNAR POWER + COMMS PACK (DIRECTION B: STEEL + ARMOUR) | CYCLES OPTIX STUDIO SHEET",
        color=(244, 198, 104), scale=2,
    )
    for row in range(2):
        for col in range(3):
            y0 = banner_h + pad + row * (tile_h + pad)
            x0 = pad + col * (tile_w + pad)
            sheet[y0 : y0 + tile_h, x0 : x0 + tile_w] = tiles[(row, col)]

    sheet_path = out_root / "review_power_comms.png"
    write_png_rgb(sheet_path, sheet)
    print(f"[SHEET] Wrote 3x2 studio review sheet: {sheet_path} ({W}x{H})", flush=True)
    return sheet_path


def main():
    os.environ["TMP"] = str(DEFAULT_TMP)
    os.environ["TEMP"] = str(DEFAULT_TMP)
    DEFAULT_TMP.mkdir(parents=True, exist_ok=True)

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--scans", type=Path, default=DEFAULT_SCANS)
    p.add_argument("--only", choices=list(BUILDERS.keys()), default=None)
    p.add_argument("--bake-samples", type=int, default=128)
    p.add_argument("--sheet-samples", type=int, default=64)
    p.add_argument("--no-sheet", action="store_true")
    p.add_argument("--sheet-only", action="store_true")
    a = p.parse_args(argv)

    if not a.sheet_only:
        targets = [a.only] if a.only else list(BUILDERS.keys())
        for aid in targets:
            export_asset(aid, a.out, a.scans, bake_samples=a.bake_samples)

    if not a.no_sheet and (a.only is None or a.sheet_only):
        render_studio_sheet(a.out, samples=a.sheet_samples)


if __name__ == "__main__":
    main()
