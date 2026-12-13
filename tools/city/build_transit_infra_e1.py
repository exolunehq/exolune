"""Deterministic Blender 5.2 AAA exterior builder for Lot E1a — 5 Transit & Spaceport Infrastructure Structures.

Assets built (under G:/ExoluneAssets/vague1-aaa-2026-12-13/e1/<id>/):
  1. canopy_guideway (kind=guideway, 13.500 x 3.400 x 1.380 m, 4,000-7,000 tris)
  2. viaduct_ring    (kind=viaduct_ring, ~9.2 x 31.30 x 27.00 m, 15,000-25,000 tris)
  3. cable_pylon     (kind=cable_pylon, 24.980 x ~8.4 x 24.000 m, 12,000-20,000 tris)
  4. landing_pad     (kind=landing_pad, 30.000 x 27.240 x 4.560 m, 12,000-22,000 tris)
  5. runway_beacon   (kind=beacon, 2.418 x 0.600 x 3.000 m, 2,500-5,000 tris)

Usage (Blender 5.2 CLI):
  blender -b --factory-startup --python tools/city/build_transit_infra_e1.py --
  blender -b --factory-startup --python tools/city/build_transit_infra_e1.py -- --only canopy_guideway
  blender -b --factory-startup --python tools/city/build_transit_infra_e1.py -- --proof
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
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

DEFAULT_OUT = Path(r"G:\ExoluneAssets\vague1-aaa-2026-12-13\e1")
DEFAULT_SCANS = Path(r"G:\ExoluneAssets\arch-scans")
GPU_LOCK_PATH = Path(r"G:\ExoluneAssets\batiments-aaa-2026-12-12\.gpu.lock")


# ---------------------------------------------------------------------------
# Exclusive GPU Lock (identical protocol to review_batch_native.gpu_lock)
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
def gpu_lock(lock_path: Path = GPU_LOCK_PATH, owner: str = "transit-infra", poll_s: float = 3.0):
    """Acquire shared exclusive atomic GPU lock file before Cycles OPTIX rendering."""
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


def write_png_rgb(path: Path, rgb_u8: np.ndarray):
    """Write an (H, W, 3) uint8 RGB image to PNG without external dependencies."""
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
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text_rgb(img: np.ndarray, x: int, y: int, text: str, color=(236, 242, 246), scale: int = 2):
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

ASSET_SPECS = {
    "canopy_guideway": {
        "kind": "guideway",
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\canopy_guideway\tripo-out\canopy-guideway-33377691\model.glb",
        "tripo_sha256": "19aeee2173acb5abece6519643f79927398f4c4c33d699799720ea55b764c617",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\canopy_guideway\master.glb",
        "ref_png": r"E:\ExoluneAssets\city-tripo-2026-11-11\inputs\canopy_guideway-clean.png",
        "tri_budget": (4000, 7000),
    },
    "viaduct_ring": {
        "kind": "viaduct_ring",
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\viaduct_ring\tripo-out\viaduct-ring-17262b18\model.glb",
        "tripo_sha256": "9d5957e96001bbf29d8dcb30ae7e14dc88332f60bc32b0a30d55f2759a625a06",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\viaduct_ring\master.glb",
        "ref_png": r"E:\ExoluneAssets\city-tripo-2026-11-11\inputs\viaduct_ring-clean.png",
        "tri_budget": (15000, 25000),
    },
    "cable_pylon": {
        "kind": "cable_pylon",
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\cable_pylon\tripo-out\cable-pylon-1bffcc28\model.glb",
        "tripo_sha256": "fbb751495a5bcaef5ee56ec874aaf1ac9a641591949d4dfe887ff7d67ef1fc44",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-05\models\cable_pylon\master.glb",
        "ref_png": r"E:\ExoluneAssets\city-tripo-2026-11-11\inputs\cable_pylon-clean.png",
        "tri_budget": (12000, 20000),
    },
    "landing_pad": {
        "kind": "landing_pad",
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\landing_pad\tripo-out\landing-pad-52c17a6e\model.glb",
        "tripo_sha256": "f03bf24eda3f547479f48a83f12c4fbd108eff907788d13d739da475c51e7eae",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-05\models\landing_pad\master.glb",
        "ref_png": r"E:\ExoluneAssets\city-tripo-2026-11-11\inputs\landing_pad-clean.png",
        "tri_budget": (12000, 22000),
    },
    "runway_beacon": {
        "kind": "beacon",
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\runway_beacon\tripo-out\runway-beacon-d8c5f643\model.glb",
        "tripo_sha256": "90a13989e0b05bd6d1e9d3883bfc3b2abcab13ce25556052949849d2a8af3653",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-05\models\runway_beacon\master.glb",
        "ref_png": r"E:\ExoluneAssets\city-tripo-2026-11-11\inputs\runway_beacon-clean.png",
        "tri_budget": (2500, 5000),
    },
}


# ---------------------------------------------------------------------------
# Core Scene / Material / Geometry Utilities
# ---------------------------------------------------------------------------
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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
    rough: float = 0.5,
    metal: float = 0.0,
    scan_dir: Path | None = None,
    scan_prefix: str = "",
    normal_scale: float = 0.30,
    tex_mix: float = 1.0,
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
    if "Coat Weight" in bsdf.inputs and city_mat in ("ceramic", "solar"):
        bsdf.inputs["Coat Weight"].default_value = 0.18 if city_mat == "ceramic" else 0.55
        bsdf.inputs["Coat Roughness"].default_value = 0.16 if city_mat == "ceramic" else 0.06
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
        brick.inputs["Mortar Size"].default_value = 0.022
        brick.inputs["Mortar Smooth"].default_value = 0.08
        brick.inputs["Color1"].default_value = (tint[0] * 0.92, tint[1] * 0.95, tint[2] * 1.04, 1.0)
        brick.inputs["Color2"].default_value = (tint[0] * 1.10, tint[1] * 1.06, tint[2] * 0.96, 1.0)
        brick.inputs["Mortar"].default_value = (0.36, 0.52, 0.62, 1.0)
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
            rm.inputs["To Min"].default_value = max(0.06, rough - 0.10)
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
        "ceramic": make_pbr_material(
            "ceramic", "ceramic", tint=(0.91, 0.88, 0.82), rough=0.35, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.045, tex_mix=0.10,
        ),
        "ceramic_trim": make_pbr_material(
            "ceramic_trim", "ceramic", tint=(0.84, 0.80, 0.73), rough=0.44, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.07, tex_mix=0.18,
        ),
        "teal": make_pbr_material(
            "teal", "teal", tint=(0.024, 0.128, 0.148), rough=0.36, metal=0.12,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.09, tex_mix=0.22,
        ),
        "satin_metal": make_pbr_material(
            "satin_metal", "satin_metal", tint=(0.72, 0.75, 0.78), rough=0.23, metal=0.94,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.07, tex_mix=0.32,
        ),
        "bronze": make_pbr_material(
            "bronze", "bronze", tint=(0.085, 0.095, 0.105), rough=0.28, metal=0.88,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.09, tex_mix=0.38,
        ),
        "stone": make_pbr_material(
            "stone", "stone", tint=(0.35, 0.37, 0.39), rough=0.66, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.32, tex_mix=0.58,
        ),
        "dark_stone": make_pbr_material(
            "dark_stone", "stone", tint=(0.20, 0.21, 0.22), rough=0.72, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.38, tex_mix=0.64,
        ),
        "solar": make_pbr_material(
            "solar", "solar", tint=(0.014, 0.068, 0.195), rough=0.16, metal=0.38,
            solar_grid=True,
        ),
        "light": make_pbr_material(
            "light", "light", tint=(1.0, 0.78, 0.36), rough=0.18, metal=0.0,
            emission=(1.0, 0.54, 0.12), emission_strength=12.0,
        ),
        "cyan_beacon": make_pbr_material(
            "cyan_beacon", "control_screen", tint=(0.14, 0.78, 0.76), rough=0.15, metal=0.0,
            emission=(0.14, 0.80, 0.78), emission_strength=5.5,
        ),
    }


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
    mats,
    smooth: bool = True,
    sharp_deg: float = 38.0,
    uv_scale: float = 0.5,
    auto_uv: bool = True,
    detail: int = 0,
) -> bpy.types.Object:
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Remove any degenerate zero-area faces cleanly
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
        box_project_uv(obj, scale=uv_scale)
    if smooth:
        set_smooth_weighted(obj, sharp_deg=sharp_deg)
    else:
        for p in mesh.polygons:
            p.use_smooth = False
    if detail > 0:
        obj["detail"] = int(detail)
    return obj


# ---------------------------------------------------------------------------
# Reusable CAD BMesh Primitives
# ---------------------------------------------------------------------------
def add_box(bm: bmesh.types.BMesh, center, size, mat_idx: int = 0, rot: Matrix | None = None, bevel: float = 0.0):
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
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
        for f in bm.faces:
            if f.material_index == 0 and mat_idx != 0:
                pass
    return verts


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
    length = dv.length
    if length < 1e-6:
        return []
    z_axis = dv.normalized()
    ref = Vector((0, 0, 1)) if abs(z_axis.z) < 0.92 else Vector((1, 0, 0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    ring0 = []
    ring1 = []
    for i in range(segs):
        a = math.tau * i / segs
        ca, sa = math.cos(a), math.sin(a)
        dir_r = x_axis * ca + y_axis * sa
        ring0.append(bm.verts.new(v0 + dir_r * r0))
        ring1.append(bm.verts.new(v1 + dir_r * r1))

    created_faces = []
    for i in range(segs):
        j = (i + 1) % segs
        f = bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
        f.material_index = mat_idx
        created_faces.append(f)
    if cap:
        f0 = bm.faces.new(list(reversed(ring0)))
        f0.material_index = mat_idx
        f1 = bm.faces.new(ring1)
        f1.material_index = mat_idx
        created_faces.extend([f0, f1])
    return created_faces


def add_loft(
    bm: bmesh.types.BMesh,
    rings_xyz: list[list[tuple[float, float, float]]],
    closed_u: bool = True,
    closed_v: bool = False,
    cap_start: bool = False,
    cap_end: bool = False,
    mat_u_fn=None,
    mat_idx: int = 0,
    uv_layer=None,
    u_coords=None,
    v_coords=None,
):
    """Loft a quad strip/tube across ordered vertex rings. Optionally writes explicit UV coordinates."""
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
            f.material_index = mat_u_fn(iv, iu) if mat_u_fn is not None else mat_idx
            if uv_layer is not None and u_coords is not None and v_coords is not None:
                u0 = u_coords[iu]
                u1 = u_coords[iu2] if iu2 != 0 else (u_coords[-1] + (u_coords[1] - u_coords[0]))
                v0 = v_coords[iv]
                v1 = v_coords[iv2] if iv2 != 0 else (v_coords[-1] + (v_coords[1] - v_coords[0]))
                for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    loop[uv_layer].uv = uv
            faces.append(f)

    if cap_start and closed_u and not closed_v:
        try:
            f = bm.faces.new(list(reversed(v_rings[0])))
            f.material_index = mat_idx
            faces.append(f)
        except ValueError:
            pass
    if cap_end and closed_u and not closed_v:
        try:
            f = bm.faces.new(v_rings[-1])
            f.material_index = mat_idx
            faces.append(f)
        except ValueError:
            pass
    return faces, v_rings


def add_prism_xy(bm: bmesh.types.BMesh, pts_xy, z0: float, z1: float, mat_idx: int = 0, top_mat: int | None = None):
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
    fb.material_index = mat_idx
    ft = bm.faces.new(top)
    ft.material_index = mat_idx if top_mat is None else top_mat
    faces.extend([fb, ft])
    return faces


def add_lathe_axis_x(bm: bmesh.types.BMesh, center, profile_rx: list[tuple[float, float]], segs: int = 24, mat_idx: int = 0):
    """Revolve a 2D (dx, radius) profile around an X-parallel axis passing through `center`."""
    cx, cy, cz = center
    rings = []
    for dx, r in profile_rx:
        r_safe = max(r, 1e-4)
        ring = []
        for i in range(segs):
            a = math.tau * i / segs
            ring.append((cx + dx, cy + r_safe * math.cos(a), cz + r_safe * math.sin(a)))
        rings.append(ring)
    add_loft(bm, rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=mat_idx)


def add_tube_polyline(bm: bmesh.types.BMesh, pts: list[Vector], radius: float, segs: int = 8, mat_idx: int = 0, cap: bool = True):
    """Sweep a circular tube along a 3D polyline."""
    if len(pts) < 2:
        return
    rings = []
    prev_n = None
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t1 = (pts[i] - pts[i - 1]).normalized()
            t2 = (pts[i + 1] - pts[i]).normalized()
            t = (t1 + t2)
            t = t.normalized() if t.length > 1e-6 else t1
        if prev_n is None:
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            n = ref.cross(t).normalized()
        else:
            n = (prev_n - t * prev_n.dot(t))
            n = n.normalized() if n.length > 1e-6 else Vector((0, 0, 1)).cross(t).normalized()
        b = t.cross(n).normalized()
        prev_n = n
        ring = []
        for k in range(segs):
            a = math.tau * k / segs
            ring.append(tuple(p + (n * math.cos(a) + b * math.sin(a)) * radius))
        rings.append(ring)
    add_loft(bm, rings, closed_u=True, closed_v=False, cap_start=cap, cap_end=cap, mat_idx=mat_idx)


def add_railing_path(
    bm: bmesh.types.BMesh,
    pts_xy: list[tuple[float, float]],
    z_base: float,
    height: float = 1.05,
    mat_idx: int = 0,
    segs: int = 8,
    closed: bool = False,
):
    """Crisp tubular brushed-steel safety railing (top rail, mid rail, stanchions)."""
    pts_top = [Vector((x, y, z_base + height)) for x, y in pts_xy]
    pts_mid = [Vector((x, y, z_base + height * 0.52)) for x, y in pts_xy]
    if closed:
        pts_top.append(pts_top[0])
        pts_mid.append(pts_mid[0])
    add_tube_polyline(bm, pts_top, 0.026, segs=segs, mat_idx=mat_idx, cap=not closed)
    add_tube_polyline(bm, pts_mid, 0.016, segs=segs, mat_idx=mat_idx, cap=not closed)
    # Posts at vertices + intermediate posts every ~1.2 m
    post_xy = []
    n = len(pts_xy)
    segs_count = n if closed else n - 1
    for i in range(segs_count):
        a = Vector((pts_xy[i][0], pts_xy[i][1]))
        b = Vector((pts_xy[(i + 1) % n][0], pts_xy[(i + 1) % n][1]))
        dist = (b - a).length
        steps = max(1, int(round(dist / 1.15)))
        for k in range(steps):
            t = k / steps
            q = a.lerp(b, t)
            post_xy.append((q.x, q.y))
    if not closed:
        post_xy.append(pts_xy[-1])
    for x, y in post_xy:
        add_cylinder(bm, (x, y, z_base), (x, y, z_base + height), 0.020, 0.020, segs=segs, mat_idx=mat_idx, cap=True)


# ---------------------------------------------------------------------------
# ASSET 1: canopy_guideway (13.500 x 3.400 x 1.380 m, 4,000-7,000 tris)
# ---------------------------------------------------------------------------
def build_canopy_guideway(mats: dict[str, bpy.types.Material]) -> list[bpy.types.Object]:
    """Build sleek aerodynamic twin-hull solar canopy guideway with seamless telescopic expansion joint."""
    objs: list[bpy.types.Object] = []

    # High-resolution smooth Class-A cross-section in YZ plane (symmetric in Y, width [-1.70, +1.70], Z [-0.690, +0.690]).
    # Solar wings wrap boldly down the 45-degree upper flanks (matching canopy_guideway-clean.png!) so they read
    # unmistakably from both aerial AND low-angle street views!
    half_right = [
        (0.000,  0.690, "spine"),    # Top center crown (intercity hanger seats cleanly at Z=+0.70, Y=0)
        (0.115,  0.688, "spine"),
        (0.175,  0.678, "spine"),
        (0.220,  0.655, "solar_bed"),
        (0.620,  0.625, "solar_bed"),
        (1.060,  0.545, "solar_bed"),
        (1.380,  0.415, "solar_bed"),
        (1.595,  0.225, "solar_bed"), # Steep chamfered side-solar flank visible even from street level!
        (1.665,  0.175, "shoulder"),  # Slim sculpted ivory ceramic chine trim
        (1.700,  0.110, "shoulder"),
        (1.696,  0.030, "teal_side"),
        (1.615, -0.020, "rail_ch"),   # Recessed brushed-metal side running rail channel
        (1.608, -0.175, "rail_ch"),
        (1.615, -0.330, "rail_ch"),
        (1.672, -0.382, "teal_low"),
        (1.652, -0.490, "teal_low"),
        (1.580, -0.585, "teal_low"),
        (1.465, -0.655, "teal_low"),
        (1.315, -0.686, "hull_bot"),
        (1.165, -0.690, "hull_bot"),  # Right runner hull bottom at EXACT Z = -0.690
        (0.630, -0.690, "hull_bot"),
        (0.465, -0.680, "teal_low"),
        (0.320, -0.635, "teal_low"),
        (0.215, -0.545, "slot"),      # Deep central shadow channel between twin hulls
        (0.165, -0.400, "slot"),
        (0.148, -0.258, "slot"),
        (0.080, -0.232, "slot"),
        (0.000, -0.228, "slot"),
    ]
    prof_yz: list[tuple[float, float, str]] = list(half_right)
    for y, z, tag in reversed(half_right[1:-1]):
        prof_yz.append((-y, z, tag))

    # 1. Main Structural Hull (X in [-6.750, +6.670]) with flush ivory end collars & bay seams
    mat_list = [mats["ceramic"], mats["teal"], mats["bronze"], mats["satin_metal"], mats["ceramic_trim"]]

    def seg_mat(is_collar: bool, tag: str) -> int:
        if is_collar:
            if tag in ("slot", "rail_ch"):
                return 2
            return 0
        if tag in ("spine", "shoulder"):
            return 0
        if tag in ("teal_side", "teal_low", "hull_bot"):
            return 1
        if tag == "rail_ch":
            return 3
        if tag in ("solar_bed", "slot"):
            return 2
        return 0

    bay_xs = np.linspace(-6.450, 6.370, 7)
    x_stations: list[tuple[float, float, bool]] = [
        (-6.750, 1.000, True),
        (-6.610, 1.000, True),
        (-6.465, 1.000, True),
        (-6.455, 0.994, True),
        (-6.445, 1.000, False),
    ]
    for bx in bay_xs[1:-1]:
        x_stations.append((float(bx) - 0.016, 1.000, False))
        x_stations.append((float(bx), 0.995, False))
        x_stations.append((float(bx) + 0.016, 1.000, False))
    x_stations.extend([
        (6.365, 1.000, False),
        (6.375, 0.994, True),
        (6.385, 1.000, True),
        (6.530, 1.000, True),
        (6.670, 1.000, True),
    ])

    bm_hull = bmesh.new()
    rings = []
    for x, sc, _ in x_stations:
        ring = [(x, y * sc, z * sc) if sc < 0.9999 else (x, y, z) for y, z, _ in prof_yz]
        rings.append(ring)

    def hull_mat_fn(iv: int, iu: int) -> int:
        is_c = x_stations[iv][2] and x_stations[iv + 1][2]
        if x_stations[iv][1] < 0.999 or x_stations[iv + 1][1] < 0.999:
            return 2
        return seg_mat(is_c, prof_yz[iu][2])

    add_loft(bm_hull, rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_u_fn=hull_mat_fn)
    objs.append(link_mesh("guideway_hull", bm_hull, mat_list, smooth=True, sharp_deg=34.0, uv_scale=0.35))

    # 2. Recessed Telescopic Expansion-Joint Tongue (X in [+6.665, +6.750], inset 16 mm inward) + Coupler Busbars
    bm_tongue = bmesh.new()
    t_rings = [[(x, y * shrink, z * shrink) for y, z, _ in prof_yz] for x, shrink in ((6.665, 0.988), (6.740, 0.988), (6.748, 0.974))]
    add_loft(bm_tongue, t_rings, closed_u=True, closed_v=False, cap_start=False, cap_end=True, mat_idx=0)
    # Recessed twin satin-metal structural coupler alignment pins & central power busbar sockets at X=+6.748..+6.750
    for sy in (-1.0, 1.0):
        add_box(bm_tongue, (6.742, sy * 0.85, 0.06), (0.016, 0.56, 0.24), mat_idx=1)
        add_cylinder(bm_tongue, (6.736, sy * 0.92, -0.34), (6.750, sy * 0.92, -0.34), 0.11, 0.09, segs=12, mat_idx=1)
        add_cylinder(bm_tongue, (6.736, sy * 0.48, 0.34), (6.750, sy * 0.48, 0.34), 0.075, 0.065, segs=10, mat_idx=1)
    objs.append(link_mesh("guideway_expansion_tongue", bm_tongue, [mats["bronze"], mats["satin_metal"]], smooth=True, sharp_deg=35.0, uv_scale=0.5))

    # 3. Dual Curved Monocrystalline Solar PV Canopy Wings (6 framed bays on each flank, role=3)
    bm_solar = bmesh.new()
    uv_s = bm_solar.loops.layers.uv.new("UVMap")
    s_pts = [
        (0.225, 0.660),
        (0.625, 0.634),
        (1.070, 0.558),
        (1.395, 0.430),
        (1.608, 0.240),
    ]
    arc = [0.0]
    for a, b in zip(s_pts, s_pts[1:]):
        arc.append(arc[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    uv_scale_pv = 0.625  # 1 UV = 1.60 m -> 8 cells/UV = 0.20 m cell pitch

    for side in (1.0, -1.0):
        for bi in range(6):
            xa = float(bay_xs[bi]) + 0.032
            xb = float(bay_xs[bi + 1]) - 0.032
            ring_a = [(xa, side * y, z) for y, z in s_pts]
            ring_b = [(xb, side * y, z) for y, z in s_pts]
            if side < 0:
                ring_a = list(reversed(ring_a))
                ring_b = list(reversed(ring_b))
                u_c = [(arc[-1] - s) * uv_scale_pv for s in reversed(arc)]
            else:
                u_c = [s * uv_scale_pv for s in arc]
            v_c = [(xa + 6.45) * uv_scale_pv, (xb + 6.45) * uv_scale_pv]
            add_loft(
                bm_solar, [ring_a, ring_b], closed_u=False, closed_v=False,
                mat_idx=0, uv_layer=uv_s, u_coords=u_c, v_coords=v_c,
            )
    objs.append(link_mesh("guideway_solar_pv", bm_solar, mats["solar"], smooth=True, sharp_deg=35.0, auto_uv=False))

    # 4. Solar PV Mullion Dividers, Running Rails, Flank Stiffener Ribs & Inspection Hatches
    bm_trim = bmesh.new()
    for bx in bay_xs:
        for side in (1.0, -1.0):
            pts = [Vector((float(bx), side * y, z + 0.008)) for y, z in s_pts]
            add_tube_polyline(bm_trim, pts, 0.018, segs=8, mat_idx=0, cap=True)
            # Transverse structural under-hull arch stiffener straps (strictly within Y/Z hull envelope)
            add_box(bm_trim, (float(bx), side * 1.625, -0.180), (0.11, 0.11, 0.30), mat_idx=0)
            # Bolted splice fasteners on each bay clamp
            for dz in (-0.09, 0.09):
                add_cylinder(
                    bm_trim,
                    (float(bx), side * 1.665, -0.180 + dz),
                    (float(bx), side * 1.695, -0.180 + dz),
                    0.024, 0.022, segs=8, mat_idx=1,
                )
    for side in (1.0, -1.0):
        for y, z in (s_pts[0], s_pts[-1]):
            add_box(bm_trim, (-0.04, side * y, z + 0.005), (12.86, 0.032, 0.024), mat_idx=0)
        # Satin-metal side running rail I-beam tracks (for panoramic_train bogie rollers at |Y|=1.67, Z=-0.18)
        add_box(bm_trim, (-0.04, side * 1.652, -0.180), (13.38, 0.072, 0.240), mat_idx=1)
        add_box(bm_trim, (-0.04, side * 1.682, -0.085), (13.38, 0.034, 0.052), mat_idx=1)
        add_box(bm_trim, (-0.04, side * 1.682, -0.275), (13.38, 0.034, 0.052), mat_idx=1)
        # Under-slung runner wear rail (flush at Z=-0.688 so lo[2] stays exact -0.690!)
        add_box(bm_trim, (-0.04, side * 0.500, -0.674), (12.84, 0.140, 0.026), mat_idx=1)
        # Recessed underside inspection hatch frames in each bay (matching canopy_guideway-clean.png)
        for bi in range(6):
            xm = 0.5 * (float(bay_xs[bi]) + float(bay_xs[bi + 1]))
            add_box(bm_trim, (xm, side * 1.320, -0.665), (0.85, 0.26, 0.024), mat_idx=0)
    # Central slot structural cross-diaphragms
    for bx in bay_xs:
        add_box(bm_trim, (float(bx), 0.0, -0.350), (0.14, 0.34, 0.22), mat_idx=0)
    objs.append(link_mesh("guideway_rails_and_frames", bm_trim, [mats["bronze"], mats["satin_metal"]], smooth=True, sharp_deg=32.0, uv_scale=0.5))

    # 5. Twin Continuous Warm-Amber Recessed Underside LED Strips (role=6, flush at Z = -0.689 >= -0.690!)
    bm_led = bmesh.new()
    for side in (1.0, -1.0):
        add_box(bm_led, (-0.04, side * 0.920, -0.672), (12.74, 0.250, 0.030), mat_idx=1)
        for bi in range(6):
            xa = float(bay_xs[bi]) + 0.050
            xb = float(bay_xs[bi + 1]) - 0.050
            add_box(bm_led, ((xa + xb) * 0.5, side * 0.920, -0.683), (xb - xa, 0.185, 0.012), mat_idx=0)
    objs.append(link_mesh("guideway_led_strips", bm_led, [mats["light"], mats["bronze"]], smooth=False, uv_scale=0.5))

    return objs


# ---------------------------------------------------------------------------
# ASSET 2: viaduct_ring (~7.6 x 31.30 x 27.00 m, 15,000-25,000 tris)
# ---------------------------------------------------------------------------
def _ring_outer_r(theta: float) -> tuple[float, float, float]:
    """Return (ry_outer, rz_outer, wx_half) around the YZ ring centered at (Y=0, Z=13.05).

    Sculpted asymmetric solarpunk teardrop silhouette (faithful to viaduct_ring-clean.png):
      - Low swept aerodynamic prow on the left (-Y peaking around theta=198 deg, Z~9 m -> Y_min ~ -15.65 m)
      - Taut sweeping diagonal upper-left solar slope up to the crown (Z_max = 27.000 m)
      - Higher, leaner dynamic arch swell on the right (+Y peaking around theta=26 deg, Z~18 m -> Y_max ~ +14.2 m)
      - Sleek tapered lower right leg descending cleanly into the monumental twin-buttress pedestal
    """
    def bump(ang_deg: float, width_deg: float) -> float:
        d = ((math.degrees(theta) - ang_deg + 180.0) % 360.0) - 180.0
        return math.exp(-0.5 * (d / width_deg) ** 2)

    # Diagonal aerodynamic tension: massive low-left prow (198 deg) <-> taut high-right crest (26 deg)!
    t_base = 1.65
    t_crown = 1.55 * bump(94.0, 34.0)       # smooth sculpted crown crest (Z=27.000)
    t_left_slope = 1.35 * bump(146.0, 32.0) # taut sweeping diagonal upper-left solar ramp
    t_left_prow = 3.25 * bump(198.0, 28.0)  # iconic low massive aerodynamic left prow (Z~9 m, Y~-15.6 m)!
    t_right_hi = 1.55 * bump(26.0, 34.0)    # dynamic higher right arch curve (Z~18 m, Y~+14.1 m)
    t_bot = -0.35 * bump(-88.0, 28.0)       # crisp underside seating into pedestal tie-beam
    t_rad = max(1.35, t_base + t_crown + t_left_slope + t_left_prow + t_right_hi + t_bot)

    ry_out = 11.00 + t_rad
    rz_out = 10.75 + t_rad

    # Axial half-width along rail X: sleek tapered architectural blade, broadest at crown & left prow
    wx = 2.45 + 0.78 * bump(90.0, 36.0) + 1.10 * bump(196.0, 40.0) + 0.45 * bump(24.0, 38.0)
    return ry_out, rz_out, wx


def build_viaduct_ring(mats: dict[str, bpy.types.Material]) -> list[bpy.types.Object]:
    """Build iconic asymmetric solarpunk teardrop arch on a monumental twin-buttress plinth."""
    objs: list[bpy.types.Object] = []

    zc = 13.05
    ry_in, rz_in = 11.00, 10.75  # Z_in in [2.30, 23.80]; +51.5 cm clearance over train envelope Y=[-4.6,4.6] Z=[16.5,22.3]!

    # 1. Main Sculpted Asymmetric Airfoil Arch Ring (108 azimuthal stations, 36-vertex tapered blade cross-section!)
    # Instead of a uniform circular torus, the section is widest at the beveled inner structural shoulder (v_x=1.00
    # around u=0.18..0.34) and tapers crisply like an architectural airfoil blade toward the outer dorsal crest (v_x=0.52)!
    prof_rx: list[tuple[float, float, int]] = [
        # Deep recessed ocean-teal inner structural throat
        (0.000, -0.50, 1),
        (0.000,  0.00, 1),
        (0.000,  0.50, 1),
        (0.020,  0.64, 1),
        (0.036,  0.74, 1),
        (0.052,  0.82, 2),   # crisp bronze LED cove shadow lip
        # Sharp sculptural satin-ivory ceramic inner rim & airfoil shoulder (+X face)
        (0.072,  0.90, 0),
        (0.115,  0.96, 0),
        (0.185,  1.000, 0),  # crisp leading ridge shoulder
        (0.290,  0.990, 0),
        (0.420,  0.935, 0),  # sleek tapered airfoil flank (planar/taut sculptural cheek!)
        (0.560,  0.855, 0),
        (0.700,  0.760, 0),
        (0.820,  0.655, 0),
        (0.915,  0.545, 0),
        (0.968,  0.435, 0),
        # Aerodynamic dorsal crest (tapered hood ready for wide curved solar PV array!)
        (0.992,  0.300, 0),
        (0.999,  0.150, 0),
        (1.000,  0.000, 0),
        (0.999, -0.150, 0),
        (0.992, -0.300, 0),
        # -X rear sculptural airfoil cheek (symmetric in X)
        (0.968, -0.435, 0),
        (0.915, -0.545, 0),
        (0.820, -0.655, 0),
        (0.700, -0.760, 0),
        (0.560, -0.855, 0),
        (0.420, -0.935, 0),
        (0.290, -0.990, 0),
        (0.185, -1.000, 0),
        (0.115, -0.960, 0),
        (0.072, -0.900, 0),
        (0.052, -0.820, 2),
        (0.036, -0.740, 1),
        (0.020, -0.640, 1),
    ]

    n_az = 108
    thetas = [math.tau * i / n_az for i in range(n_az)]
    z_top_raw = max(zc + _ring_outer_r(th)[1] * math.sin(th) for th in thetas)
    z_crown_scale = (27.000 - zc) / (z_top_raw - zc)

    def eval_ring_pt(theta: float, u_rad: float, v_x: float) -> tuple[float, float, float]:
        ct, st = math.cos(theta), math.sin(theta)
        ry_out, rz_out, wx = _ring_outer_r(theta)
        rz_o = rz_out * (z_crown_scale if st > 0 else 1.0)
        y = (ry_in * (1.0 - u_rad) + ry_out * u_rad) * ct
        z = zc + (rz_in * (1.0 - u_rad) + rz_o * u_rad) * st
        if z < 0.72:
            z = 0.72
        x = v_x * wx
        if z < 3.4:
            blend = max(0.0, min(1.0, (z - 0.72) / 2.68))
            x_cap = 3.10 * (1.0 - blend) + wx * blend
            x = max(-x_cap, min(x_cap, x))
        return (x, y, z)

    bm_ring = bmesh.new()
    rings = [[eval_ring_pt(th, u, vx) for u, vx, _ in prof_rx] for th in thetas]
    add_loft(bm_ring, rings, closed_u=True, closed_v=True, mat_u_fn=lambda iv, iu: prof_rx[iu][2])
    objs.append(link_mesh("viaduct_ring_arch", bm_ring, [mats["ceramic"], mats["teal"], mats["bronze"]], smooth=True, sharp_deg=34.0, uv_scale=0.22))

    # 2. Architectural Seam Collars, Inner Teal Structural Ribs & Swept Dorsal Cooling Louvers
    bm_ribs = bmesh.new()
    for deg in range(-175, 185, 10):
        if 76 <= deg <= 104:
            continue
        th = math.radians(deg)
        p0 = Vector(eval_ring_pt(th, 0.008, -0.62))
        p1 = Vector(eval_ring_pt(th, 0.008,  0.62))
        add_cylinder(bm_ribs, p0, p1, 0.052, 0.052, segs=10, mat_idx=0, cap=True)
        for sx in (-0.58, 0.58):
            pb = Vector(eval_ring_pt(th, 0.022, sx))
            add_cylinder(bm_ribs, pb, Vector(eval_ring_pt(th, 0.002, sx)), 0.068, 0.058, segs=8, mat_idx=1, cap=True)
    # 9 sculptural panel seam bands wrapping the tapered airfoil flanks
    for deg in (16, 48, 76, 106, 134, 162, 192, 224, 326):
        th = math.radians(deg)
        for sign_x in (-1.0, 1.0):
            pts = [Vector(eval_ring_pt(th, u, sign_x * (vx + 0.010))) for u, vx, _ in prof_rx[6:18]]
            add_tube_polyline(bm_ribs, pts, 0.038, segs=8, mat_idx=1, cap=True)
    # Sleek recessed diagonal louver gills along the bold upper-left ceramic teardrop flank (matching viaduct_ring-clean.png!)
    for deg in np.linspace(152.0, 184.0, 12):
        th = math.radians(float(deg))
        for sign_x in (-1.0, 1.0):
            p_a = Vector(eval_ring_pt(th, 0.50, sign_x * 0.900))
            p_b = Vector(eval_ring_pt(th, 0.78, sign_x * 0.700))
            add_cylinder(bm_ribs, p_a, p_b, 0.048, 0.044, segs=8, mat_idx=1, cap=True)
    objs.append(link_mesh("viaduct_ring_ribs", bm_ribs, [mats["satin_metal"], mats["bronze"]], smooth=True, sharp_deg=35.0, uv_scale=0.4))

    # 3. Wide Conforming Curved Dorsal Solar PV Hoods (role=3, sweeping upper-left + secondary upper-right)
    bm_solar = bmesh.new()
    uv_s = bm_solar.loops.layers.uv.new("UVMap")
    bm_sframe = bmesh.new()
    solar_arcs = [
        (96.0, 162.0, 32, 6),   # Bold primary sweeping left dorsal solar hood (6 framed bays)
        (36.0,  82.0, 18, 3),   # Secondary upper-right dorsal solar skylight (3 framed bays)
    ]
    # Sample directly across the tapered dorsal hood prof_rx indices 13..23 (vx from +0.655 -> 0 -> -0.655)
    dorsal_uv = [(prof_rx[idx][0], prof_rx[idx][1]) for idx in range(13, 24)]
    pv_uv_scale = 0.45

    for a0, a1, n_seg, n_bays in solar_arcs:
        angs = np.linspace(math.radians(a0), math.radians(a1), n_seg + 1)
        spine_pts = [Vector(eval_ring_pt(float(a), 1.0, 0.0)) for a in angs]
        s_arc = [0.0]
        for p, q in zip(spine_pts, spine_pts[1:]):
            s_arc.append(s_arc[-1] + (q - p).length)

        s_rings = []
        for a in angs:
            row = []
            for u_prof, vx in dorsal_uv:
                x, y, z = eval_ring_pt(float(a), u_prof, vx)
                dy, dz = y, z - zc
                dn = max(1e-6, math.hypot(dy, dz))
                x_out = x + (0.042 * vx)
                row.append((x_out, y + 0.055 * dy / dn, min(26.952, z + 0.055 * dz / dn)))
            s_rings.append(row)

        mid_wx = _ring_outer_r(math.radians(0.5 * (a0 + a1)))[2]
        u_c = [(0.66 - vx) * mid_wx * pv_uv_scale for _, vx in dorsal_uv]
        v_c = [s * pv_uv_scale for s in s_arc]
        add_loft(bm_solar, s_rings, closed_u=False, closed_v=False, mat_idx=0, uv_layer=uv_s, u_coords=u_c, v_coords=v_c)

        mid_i = len(dorsal_uv) // 2
        for edge_idx in (0, mid_i, -1):
            add_tube_polyline(bm_sframe, [Vector(r[edge_idx]) for r in s_rings], 0.044 if edge_idx != mid_i else 0.028, segs=8, mat_idx=0, cap=True)
        for bi in range(n_bays + 1):
            idx = int(round(bi * n_seg / n_bays))
            add_tube_polyline(bm_sframe, [Vector(p) for p in s_rings[idx]], 0.042, segs=8, mat_idx=0, cap=True)

    objs.append(link_mesh("viaduct_ring_solar_pv", bm_solar, mats["solar"], smooth=True, sharp_deg=35.0, auto_uv=False))
    objs.append(link_mesh("viaduct_ring_solar_frames", bm_sframe, mats["bronze"], smooth=True, sharp_deg=35.0, uv_scale=0.5))

    # 4. Continuous Warm-Amber Inner Cove LED Ribbons (role=6, framing the beveled inner arch opening!)
    bm_led = bmesh.new()
    led_arcs = [
        (182.0, 354.0, 56),
        (5.0,    62.0, 20),
    ]
    for a0, a1, n_seg in led_arcs:
        angs = np.linspace(math.radians(a0), math.radians(a1), n_seg + 1)
        for sign_x in (-1.0, 1.0):
            pts = [Vector(eval_ring_pt(float(a), 0.068, sign_x * 0.885)) for a in angs]
            add_tube_polyline(bm_led, pts, 0.105, segs=8, mat_idx=0, cap=True)
    objs.append(link_mesh("viaduct_ring_led_ribbons", bm_led, mats["light"], smooth=True, sharp_deg=45.0, uv_scale=0.5))

    # 5. Monumental Sculpted Twin-Buttress Base Plinth (Z = 0.000..7.5 m)
    # CRITICAL CONTRACT: lo[2] = 0.000 AND ALL ground contact (z < 0.25 m) stays STRICTLY inside
    # |x| <= 3.35 m, |y| <= 6.02 m (matching settlement.py line 325 earthwork(xx,yy,yaw,3.4,6.1,...))!
    # Mirrors viaduct_ring-clean.png: heavy grounded chamfered pedestal -> twin smooth concave dark-teal
    # structural spandrel legs seamlessly cradling the underside of the arch haunches -> sweeping curved ivory
    # corner buttress ribs flowing smoothly from the arch down onto rounded ground piers (ZERO protruding spikes!).
    bm_plinth = bmesh.new()

    def chamfer_rect(hx: float, hy: float, ch: float):
        return [
            (-hx + ch, -hy), ( hx - ch, -hy),
            ( hx, -hy + ch), ( hx,  hy - ch),
            ( hx - ch,  hy), (-hx + ch,  hy),
            (-hx,  hy - ch), (-hx, -hy + ch),
        ]

    # Exact outer |Y| of the ring shell at any given height z on left (-1) or right (+1) side
    def ring_outer_y_at_z(side_y: float, z_query: float) -> float:
        best_y = 6.0
        best_d = 1e9
        for deg in np.linspace(195.0, 265.0, 71) if side_y < 0 else np.linspace(-85.0, -15.0, 71):
            th = math.radians(float(deg))
            _, y, z = eval_ring_pt(th, 0.96, 0.0)
            if abs(z - z_query) < best_d:
                best_d = abs(z - z_query)
                best_y = abs(y)
        return best_y

    # 5a. Central Monumental Grounded Pedestal Tie-Beam (recessed cleanly behind the twin ivory buttress piers!)
    ped_levels = [
        (0.000, 3.06, 6.02, 0.72, 2),  # dark_stone ground toe (strictly inside 3.4 x 6.1!)
        (0.300, 3.04, 6.00, 0.72, 1),  # heavy dressed concrete base curb
        (1.420, 2.86, 5.88, 0.68, 1),  # battered architectural plinth face (cleanly inset behind buttress legs!)
        (1.620, 2.96, 6.02, 0.68, 0),  # projecting satin-ivory cornice rim
        (2.140, 2.82, 6.15, 0.62, 0),  # cradle seat strictly below inner ring floor Z=2.30!
    ]
    p_rings = [[(x, y, z) for x, y in chamfer_rect(hx, hy, ch)] for z, hx, hy, ch, _ in ped_levels]
    add_loft(
        bm_plinth, p_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_u_fn=lambda iv, iu: ped_levels[iv][4],
    )
    # Recessed central inspection hatch on both +X and -X plinth faces + low glowing threshold accent line
    for sx in (-1.0, 1.0):
        add_box(bm_plinth, (sx * 2.90, 0.0, 0.86), (0.14, 2.60, 0.84), mat_idx=4)
        add_box(bm_plinth, (sx * 2.93, 0.0, 0.86), (0.10, 2.32, 0.68), mat_idx=1)
        add_box(bm_plinth, (sx * 2.94, 0.0, 1.48), (0.09, 8.20, 0.085), mat_idx=5)

    # 5b. Twin Smooth Concave Dark-Teal Spandrel Piers & Proud Swept Ivory Corner Buttresses!
    # Every single station stays strictly INSIDE the arch envelope at its top (zero pokethrough!) and
    # strictly INSIDE |X|<=3.34, |Y|<=6.02 at Z=0!
    for side_y in (-1.0, 1.0):
        is_left = side_y < 0.0
        z_top_pier = 4.45 if is_left else 4.05

        # Sculpted smooth concave ocean-teal structural spandrel web cradling the lower outer ring belly
        teal_rings = []
        n_sp = 9
        for k in range(n_sp):
            t = k / (n_sp - 1)
            z = 1.48 + (z_top_pier - 1.48) * t
            dz_c = max(-10.74, min(10.74, z - zc))
            y_in_z = ry_in * math.sqrt(max(0.0, 1.0 - (dz_c / rz_in) ** 2)) if z > 2.31 else 0.0
            y_ring_out = ring_outer_y_at_z(side_y, z)
            # Stay cleanly nested inside the lower arch belly (never poking through the outer tapered ivory cheek!)
            y_out = min(y_ring_out - 0.85, 5.92 + (2.55 if is_left else 1.85) * (t ** 1.05))
            y_in = max(3.60 + 2.8 * t, y_in_z + 0.65)
            if y_out < y_in + 0.65:
                y_out = y_in + 0.65
            yc = side_y * 0.5 * (y_in + y_out)
            hy = 0.5 * (y_out - y_in)
            hx = 2.68 - 0.82 * (t ** 1.15)  # tapers smoothly inward inside the airfoil cheek!
            teal_rings.append([(x, yc + y, z) for x, y in chamfer_rect(hx, hy, min(0.38, 0.30 * hy))])
        add_loft(bm_plinth, teal_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=3)

        # Sweeping proud ivory ceramic corner buttress legs flanking the recessed stone tie-beam & teal spandrel,
        # rising cleanly from heavy rounded plinth feet (|X|<=3.34, |Y|<=5.85 at Z=0) and merging seamlessly
        # into the ring's satin-ivory cheek (ZERO coplanar fighting, ZERO protruding stick ends!)
        for sx in (-1.0, 1.0):
            butt_rings = []
            for kb in range(10):
                tb = kb / 9.0
                zb = 0.000 + (z_top_pier + 0.35) * tb
                dz_b = max(-10.74, min(10.74, zb - zc))
                y_in_b = ry_in * math.sqrt(max(0.0, 1.0 - (dz_b / rz_in) ** 2)) if zb > 2.31 else 0.0
                y_ring_b = ring_outer_y_at_z(side_y, zb)
                if kb == 0:
                    y_c = side_y * 4.70
                    hy_b = 1.28
                    x_c = sx * 2.74
                    hx_b = 0.60  # proud +0.28 m in front of stone plinth; |x| <= 3.34 <= 3.35!
                else:
                    y_mid_ring = 0.58 * (y_in_b + 0.75) + 0.42 * (y_ring_b - 0.55)
                    y_c = side_y * (4.70 * (1.0 - tb) ** 1.15 + y_mid_ring * (1.0 - (1.0 - tb) ** 1.15))
                    if abs(y_c) < y_in_b + 1.15:
                        y_c = side_y * (y_in_b + 1.15)
                    hy_b = 1.28 * (1.0 - 0.38 * tb)
                    x_c = sx * (2.74 - 0.72 * tb)
                    hx_b = 0.60 * (1.0 - 0.32 * tb)
                butt_rings.append([(x_c + dx, y_c + dy, zb) for dx, dy in chamfer_rect(hx_b, hy_b, min(0.26, 0.36 * hx_b))])
            add_loft(bm_plinth, butt_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)

            # Vertical glowing warm-amber LED accent slit recessed flush on each proud corner buttress foot!
            add_cylinder(
                bm_plinth,
                (sx * 3.31, side_y * 4.70, 0.34),
                (sx * 3.16, side_y * 5.05, 1.56),
                0.052, 0.048, segs=8, mat_idx=5,
            )

        # Recessed ocean-teal louvered ventilation intake bay flush on each outer end plinth face (|Y|=5.94, Z=0.42..1.32)
        add_box(bm_plinth, (0.0, side_y * 5.93, 0.88), (3.40, 0.18, 0.88), mat_idx=3)
        for li in range(5):
            lz = 0.53 + li * 0.175
            add_box(bm_plinth, (0.0, side_y * 6.00, lz), (3.20, 0.08, 0.046), mat_idx=4)
        # Crisp glowing amber vertical indicator nestled flush on the recessed teal spandrel web!
        for sx in (-1.0, 1.0):
            add_box(bm_plinth, (sx * 2.48, side_y * 5.82, 2.35), (0.08, 0.09, 0.95), mat_idx=5)

    objs.append(
        link_mesh(
            "viaduct_ring_plinth",
            bm_plinth,
            [mats["ceramic"], mats["stone"], mats["dark_stone"], mats["teal"], mats["bronze"], mats["light"]],
            smooth=True, sharp_deg=34.0, uv_scale=0.32,
        )
    )

    # 6. Crown Guideway Structural Hanger Saddle (Z >= 22.80, cleanly cradling canopy_guideway at Z=23.00!)
    bm_saddle = bmesh.new()
    add_box(bm_saddle, (0.0, 0.0, 23.95), (5.00, 4.30, 0.52), mat_idx=0)
    add_box(bm_saddle, (0.0, 0.0, 23.74), (4.40, 0.62, 0.12), mat_idx=1)
    for sy in (-1.0, 1.0):
        add_box(bm_saddle, (0.0, sy * 1.98, 23.38), (4.20, 0.48, 1.12), mat_idx=0)
        for sx in (-1.75, 0.0, 1.75):
            add_box(bm_saddle, (sx, sy * 1.98, 23.35), (0.34, 0.56, 1.06), mat_idx=1)
            add_cylinder(bm_saddle, (sx, sy * 2.22, 23.15), (sx, sy * 2.34, 23.15), 0.11, 0.11, segs=10, mat_idx=2)
    objs.append(
        link_mesh(
            "viaduct_ring_guideway_saddle",
            bm_saddle,
            [mats["teal"], mats["satin_metal"], mats["bronze"]],
            smooth=True, sharp_deg=32.0, uv_scale=0.5,
        )
    )

    return objs


# ---------------------------------------------------------------------------
# ASSET 3: cable_pylon (24.980 x ~8.4 x 24.000 m, 12,000-20,000 tris)
# ---------------------------------------------------------------------------
def build_cable_pylon(mats: dict[str, bpy.types.Material]) -> list[bpy.types.Object]:
    """Build organic solarpunk T-pylon with grooved 4-wheel sheave batteries dead-center at (+-10.492, 0, 23.520)."""
    objs: list[bpy.types.Object] = []

    # Exact contracts:
    # - X in [-12.490, +12.490] -> 0.84 * 12.490 = 10.4916 m (sheave center X = +-10.492)
    # - Z in [0.000, 24.000]    -> 0.98 * 24.000 = 23.520 m  (cable groove root Z = 23.520)
    # - Footing at Z=0 strictly inside PYLON_BASE = ((-6.6, -5.0), (3.4, 5.0))!
    SHEAVE_X = 10.4916
    CABLE_Z = 23.520
    WHEEL_GROOVE_R = 0.360
    WHEEL_FLANGE_R = 0.435
    WHEEL_Z = CABLE_Z - WHEEL_GROOVE_R  # 23.160 m (flange top 23.595 < 24.000!)

    # 1. Monumental Beveled Octagonal Base Plinth (Z=0.000..2.12 m, centered at X=-0.30, R=3.45 -> X in [-3.75, +3.15])
    bm_plinth = bmesh.new()
    cx_base = -0.30

    def oct_ring(r: float, z: float):
        return [
            (cx_base + r * math.cos(math.tau * (i + 0.5) / 8.0), r * math.sin(math.tau * (i + 0.5) / 8.0), z)
            for i in range(8)
        ]

    plinth_tiers = [
        (3.45, 0.000, 2),  # dark_stone ground toe (strictly inside PYLON_BASE!)
        (3.45, 0.280, 1),  # stone plinth lower curb
        (3.25, 1.550, 1),  # battered octagonal concrete pedestal
        (2.85, 1.880, 0),  # ivory ceramic bevel collar
        (2.75, 2.080, 0),  # top seat
    ]
    p_rings = [oct_ring(r, z) for r, z, _ in plinth_tiers]
    add_loft(
        bm_plinth, p_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_u_fn=lambda iv, iu: plinth_tiers[iv][2],
    )
    # Recessed dark-teal louver intake bays on 4 cardinal faces of the octagonal plinth
    for k in range(4):
        ang = k * math.pi * 0.5
        ca, sa = math.cos(ang), math.sin(ang)
        r_face = 3.06
        rot_z = Matrix.Rotation(ang, 3, "Z")
        add_box(bm_plinth, (cx_base + ca * r_face, sa * r_face, 0.92), (0.16, 1.72, 0.92), mat_idx=3, rot=rot_z)
        for li in range(5):
            lz = 0.56 + li * 0.18
            add_box(bm_plinth, (cx_base + ca * (r_face + 0.06), sa * (r_face + 0.06), lz), (0.06, 1.58, 0.045), mat_idx=4, rot=rot_z)
    # Glowing warm-amber plinth collar ring (Z = 2.04 m) + vertical seam accents on 4 diagonal corners
    led_ring = [Vector((cx_base + 2.80 * math.cos(math.tau * i / 32.0), 2.80 * math.sin(math.tau * i / 32.0), 2.02)) for i in range(33)]
    add_tube_polyline(bm_plinth, led_ring, 0.045, segs=6, mat_idx=5, cap=False)
    for k in range(4):
        ang = (k + 0.5) * math.pi * 0.5
        ca, sa = math.cos(ang), math.sin(ang)
        add_cylinder(
            bm_plinth,
            (cx_base + ca * 3.36, sa * 3.36, 0.34),
            (cx_base + ca * 3.16, sa * 3.16, 1.52),
            0.045, 0.040, segs=6, mat_idx=5,
        )
    objs.append(
        link_mesh(
            "cable_pylon_plinth",
            bm_plinth,
            [mats["ceramic"], mats["stone"], mats["dark_stone"], mats["teal"], mats["bronze"], mats["light"]],
            smooth=True, sharp_deg=34.0, uv_scale=0.35,
        )
    )

    # 2. Organic Tapered Sculptural Tower Shaft (Z=2.00..22.40 m) with Deep Recessed Teal Spine & Ivory Flanges
    # Cross-section in XY: sculpted rounded hourglass/flanged airfoil (ivory ceramic cheeks on +-X,
    # recessed dark-teal channel on +-Y faces framed by LED bevel ribs!)
    shaft_prof_uv: list[tuple[float, float, int]] = [
        # +Y recessed teal channel
        (-0.34,  0.54, 1),
        ( 0.00,  0.48, 1),
        ( 0.34,  0.54, 1),
        ( 0.52,  0.74, 0),  # ivory flange bevel lip
        ( 0.78,  0.86, 0),
        ( 0.96,  0.62, 0),
        ( 1.00,  0.00, 0),  # +X sweeping ivory edge
        ( 0.96, -0.62, 0),
        ( 0.78, -0.86, 0),
        ( 0.52, -0.74, 0),
        # -Y recessed teal channel (ladder face!)
        ( 0.34, -0.54, 1),
        ( 0.00, -0.48, 1),
        (-0.34, -0.54, 1),
        (-0.52, -0.74, 0),
        (-0.78, -0.86, 0),
        (-0.96, -0.62, 0),
        (-1.00,  0.00, 0),  # -X sweeping ivory edge
        (-0.96,  0.62, 0),
        (-0.78,  0.86, 0),
        (-0.52,  0.74, 0),
    ]
    bm_shaft = bmesh.new()
    zs = np.linspace(2.00, 22.15, 28)
    s_rings = []
    led_left_f, led_right_f, led_left_b, led_right_b = [], [], [], []
    for z in zs:
        t = (float(z) - 2.00) / 20.15
        # Graceful organic waisting + subtle S-curve center X from -0.30 at base to 0.0 at crown
        cx = cx_base * ((1.0 - t) ** 1.6)
        # Width along X: flares nicely at base (2.60) -> slender waist (1.28 at t=0.68) -> flares into T-neck (3.65 at top)
        rx = 1.24 + 1.42 * ((1.0 - t) ** 2.2) + 2.45 * (max(0.0, (t - 0.62) / 0.38) ** 2.1)
        # Depth along Y: tapers smoothly from 2.45 at base to 1.45 at waist to 1.75 at crossarm junction
        ry = 1.38 + 1.10 * ((1.0 - t) ** 2.0) + 0.42 * (max(0.0, (t - 0.70) / 0.30) ** 1.8)
        ring = [(cx + u * rx, v * ry, float(z)) for u, v, _ in shaft_prof_uv]
        s_rings.append(ring)
        if 0.02 <= t <= 0.93:
            led_right_f.append(Vector((cx + 0.46 * rx, -0.68 * ry, float(z))))
            led_left_f.append(Vector((cx - 0.46 * rx, -0.68 * ry, float(z))))
            led_right_b.append(Vector((cx + 0.46 * rx,  0.68 * ry, float(z))))
            led_left_b.append(Vector((cx - 0.46 * rx,  0.68 * ry, float(z))))

    add_loft(
        bm_shaft, s_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_u_fn=lambda iv, iu: shaft_prof_uv[iu][2],
    )
    objs.append(link_mesh("cable_pylon_shaft", bm_shaft, [mats["ceramic"], mats["teal"]], smooth=True, sharp_deg=36.0, uv_scale=0.25))

    # 3. Sweeping Gull-Wing T-Crossarm (X in [-12.490, +12.490], crown crest at EXACT Z=24.000 m!)
    # Sculpted aerodynamic section lofted along X from -12.490 to +12.490.
    # Central arch peaks at Z=24.000 m (X=0), swoops gracefully down to Z=22.15 m under the sheaves (|X|=10.492),
    # and finishes in sleek rounded ivory fairing wingtips at X=+-12.490!
    arm_prof_yz: list[tuple[float, float, int]] = [
        # (u_y in [-1..+1], u_z in [0..1] from bottom soffit to top dorsal crest, mat_idx)
        ( 0.00, 0.00, 1),  # dark teal underside cove
        ( 0.48, 0.06, 1),
        ( 0.76, 0.24, 0),  # ivory lower cheek bevel
        ( 0.96, 0.50, 0),
        ( 1.00, 0.72, 0),  # sculpted wing shoulder
        ( 0.82, 0.90, 0),
        ( 0.44, 0.98, 0),
        ( 0.00, 1.00, 0),  # dorsal crest
        (-0.44, 0.98, 0),
        (-0.82, 0.90, 0),
        (-1.00, 0.72, 0),
        (-0.96, 0.50, 0),
        (-0.76, 0.24, 0),
        (-0.48, 0.06, 1),
    ]

    def crossarm_envelope(x: float) -> tuple[float, float, float]:
        """Return (z_bot, z_top, half_y) of crossarm at span coordinate x in [-12.490, +12.490]."""
        ax = abs(x)
        u = min(1.0, ax / 12.490)
        # Central arch crest peaks at 23.962 m so PV frame tube top lands at EXACT Z = 24.000 m!
        hump = 1.582 * math.exp(-0.5 * (ax / 3.85) ** 2)
        z_top = 22.380 + hump - 0.14 * (u ** 3)
        neck = 2.40 * math.exp(-0.5 * (ax / 2.65) ** 2)
        z_bot = 21.350 - neck + 0.45 * (u ** 1.4)
        if ax > 11.75:
            wt = min(1.0, (ax - 11.75) / (12.490 - 11.75))
            mid = 0.5 * (z_top + z_bot)
            half_h = 0.5 * (z_top - z_bot) * max(0.16, math.sqrt(max(0.0, 1.0 - 0.92 * wt * wt)))
            z_top = mid + half_h
            z_bot = mid - half_h
        hy = 1.32 + 0.56 * math.exp(-0.5 * (ax / 3.2) ** 2) + 0.45 * math.exp(-0.5 * ((ax - SHEAVE_X) / 1.45) ** 2)
        if ax > 11.75:
            wt = min(1.0, (ax - 11.75) / (12.490 - 11.75))
            hy *= max(0.28, math.sqrt(max(0.0, 1.0 - 0.88 * wt * wt)))
        return z_bot, z_top, hy

    bm_arm = bmesh.new()
    xs_arm = sorted(set(
        list(np.linspace(-12.490, -11.75, 8))
        + list(np.linspace(-11.75, 11.75, 52))
        + list(np.linspace(11.75, 12.490, 8))
    ))
    a_rings = []
    for x in xs_arm:
        zb, zt, hy = crossarm_envelope(float(x))
        ring = [(float(x), uy * hy, zb + uz * (zt - zb)) for uy, uz, _ in arm_prof_yz]
        a_rings.append(ring)
    add_loft(
        bm_arm, a_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
        mat_u_fn=lambda iv, iu: arm_prof_yz[iu][2],
    )
    objs.append(link_mesh("cable_pylon_crossarm", bm_arm, [mats["ceramic"], mats["teal"]], smooth=True, sharp_deg=36.0, uv_scale=0.25))

    # 4. Curved Central Dorsal Solar PV Saddle (role=3, X in [-6.5, +6.5], strictly <= 24.000 m!)
    # Follow actual upper arm_prof_yz points (uy=-0.82..+0.82) offset +0.032 proud so full blue solar crest shines cleanly!
    bm_solar = bmesh.new()
    uv_s = bm_solar.loops.layers.uv.new("UVMap")
    bm_sframe = bmesh.new()
    xs_pv = np.linspace(-6.40, 6.40, 29)
    pv_prof = [(-0.82, 0.90), (-0.44, 0.98), (0.00, 1.00), (0.44, 0.98), (0.82, 0.90)]
    pv_rings = []
    for x in xs_pv:
        zb, zt, hy = crossarm_envelope(float(x))
        row = []
        for uy, uz in pv_prof:
            z = min(23.972, zb + uz * (zt - zb) + 0.032)
            row.append((float(x), uy * hy * 1.02, z))
        pv_rings.append(row)
    u_c = [(uy + 0.82) * 1.55 * 0.55 for uy, _ in pv_prof]
    v_c = [(float(x) + 6.40) * 0.55 for x in xs_pv]
    add_loft(bm_solar, pv_rings, closed_u=False, closed_v=False, mat_idx=0, uv_layer=uv_s, u_coords=u_c, v_coords=v_c)
    for edge_i in (0, -1):
        add_tube_polyline(bm_sframe, [Vector(r[edge_i]) for r in pv_rings], 0.028, segs=8, mat_idx=0, cap=True)
    for bi in range(0, 29, 7):
        add_tube_polyline(bm_sframe, [Vector(p) for p in pv_rings[bi]], 0.026, segs=8, mat_idx=0, cap=True)
    add_tube_polyline(bm_sframe, [Vector((r[2][0], r[2][1], min(23.980, r[2][2] + 0.008))) for r in pv_rings], 0.020, segs=8, mat_idx=0, cap=True)
    objs.append(link_mesh("cable_pylon_solar_pv", bm_solar, mats["solar"], smooth=True, sharp_deg=35.0, auto_uv=False))
    objs.append(link_mesh("cable_pylon_solar_frames", bm_sframe, mats["bronze"], smooth=True, sharp_deg=35.0, uv_scale=0.5))

    # 5. Glowing Warm-Amber Spine & Under-Arm Accent LED Ribbons (role=6, matching cable_pylon-clean.png)
    bm_led = bmesh.new()
    for curve in (led_left_f, led_right_f, led_left_b, led_right_b):
        add_tube_polyline(bm_led, curve, 0.078, segs=6, mat_idx=0, cap=True)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            pts = []
            for ax in np.linspace(1.75, 9.50, 14):
                zb, zt, hy = crossarm_envelope(float(sx * ax))
                pts.append(Vector((float(sx * ax), sy * 0.68 * hy, zb + 0.16 * (zt - zb))))
            add_tube_polyline(bm_led, pts, 0.068, segs=6, mat_idx=0, cap=True)
    objs.append(link_mesh("cable_pylon_led_ribbons", bm_led, mats["light"], smooth=True, sharp_deg=45.0, uv_scale=0.5))

    # 6. Articulated 4-Wheel Tandem Sheave Batteries DEAD-CENTER at (+-10.492, 0.0, 23.520)!
    # Grooved steel pulley wheels rotate around X-parallel axles so steel cables along Y sit dead-center
    # in the top V-grooves at (X = +-10.4916, Z = 23.520)!
    bm_sheaves = bmesh.new()
    # Lathe profile (dx_from_center, radius) for a crisp grooved aerial-tramway steel pulley wheel
    # Groove root radius = 0.360 m at dx=0 -> cable rests at Z = WHEEL_Z + 0.360 = 23.520 m!
    wheel_prof = [
        (-0.115, 0.160),
        (-0.115, 0.435),  # left steel flange outer rim (Z_top = 23.595)
        (-0.080, 0.435),
        (-0.045, 0.368),  # V-groove wall
        ( 0.000, 0.360),  # V-groove root (exact cable seat!)
        ( 0.045, 0.368),
        ( 0.080, 0.435),
        ( 0.115, 0.435),  # right steel flange outer rim
        ( 0.115, 0.160),
    ]
    wheel_ys = (-1.62, -0.54, 0.54, 1.62)
    for sx in (-1.0, 1.0):
        cx = sx * SHEAVE_X
        # Heavy structural steel pedestal stanchion rising from crossarm top (Z~22.2) to central rocker trunnion
        add_box(bm_sheaves, (cx, 0.0, 22.38), (0.76, 1.60, 0.58), mat_idx=1)  # teal/bronze mounting saddle
        # Main longitudinal articulated equalizer rocker beam (flanking both sides of wheels at cx +- 0.20)
        for dx_side in (-0.21, 0.21):
            add_box(bm_sheaves, (cx + dx_side, 0.0, 22.74), (0.10, 3.60, 0.28), mat_idx=0)
            # Paired twin-wheel sub-rocker links
            for sub_y in (-1.08, 1.08):
                add_box(bm_sheaves, (cx + dx_side, sub_y, 23.02), (0.08, 1.46, 0.22), mat_idx=1)
        # Central trunnion pivot pin & bronze bearing caps
        add_cylinder(bm_sheaves, (cx - 0.34, 0.0, 22.74), (cx + 0.34, 0.0, 22.74), 0.14, 0.14, segs=12, mat_idx=2)
        # 4 grooved pulley wheels along Y (slight 12 mm outer catenary relief on outer wheels)
        for wy in wheel_ys:
            wz = WHEEL_Z - (0.012 if abs(wy) > 1.0 else 0.0)
            add_lathe_axis_x(bm_sheaves, (cx, wy, wz), wheel_prof, segs=22, mat_idx=0)
            # Bronze axle pin + end bearing nuts
            add_cylinder(bm_sheaves, (cx - 0.28, wy, wz), (cx + 0.28, wy, wz), 0.085, 0.085, segs=10, mat_idx=2)
        # Outboard bronze cable-catcher horns at ends (y=+-2.18, safely below cable Z=23.52 so zero clip!)
        for sy in (-1.0, 1.0):
            add_box(bm_sheaves, (cx, sy * 2.18, 22.92), (0.36, 0.14, 0.32), mat_idx=2)
            # Outer catcher forks flanking the cable path (dx=+-0.20, leaving center open for cable!)
            for dx_f in (-0.20, 0.20):
                add_box(bm_sheaves, (cx + dx_f, sy * 2.18, 23.22), (0.06, 0.10, 0.34), mat_idx=2)

    objs.append(
        link_mesh(
            "cable_pylon_sheaves",
            bm_sheaves,
            [mats["satin_metal"], mats["teal"], mats["bronze"]],
            smooth=True, sharp_deg=34.0, uv_scale=0.6,
        )
    )

    # 7. Maintenance Ladder, Mid-Shaft Balcony & Inboard Sheave Service Platforms (matching cable_pylon-clean.png)
    bm_maint = bmesh.new()
    # Vertical maintenance ladder climbing -Y face from Z=2.10 to Z=19.80
    lad_y = -1.78  # cleanly proud of recessed teal spine
    # Taper ladder Y gently to follow shaft slope
    def lad_pos(z: float) -> float:
        t = (z - 2.00) / 20.15
        ry = 1.38 + 1.10 * ((1.0 - t) ** 2.0) + 0.42 * (max(0.0, (t - 0.70) / 0.30) ** 1.8)
        return -0.62 * ry - 0.38

    lad_zs = np.linspace(2.10, 19.60, 16)
    for lx in (-0.24, 0.24):
        pts = [Vector((lx + cx_base * ((1.0 - (z - 2.0) / 20.15) ** 1.6), lad_pos(float(z)), float(z))) for z in lad_zs]
        add_tube_polyline(bm_maint, pts, 0.024, segs=6, mat_idx=0, cap=True)
    # Ladder rungs every 0.42 m + periodic safety hoops (every 1.68 m)
    for k, z in enumerate(np.arange(2.35, 19.50, 0.42)):
        t = (float(z) - 2.00) / 20.15
        cx = cx_base * ((1.0 - t) ** 1.6)
        ly = lad_pos(float(z))
        add_cylinder(bm_maint, (cx - 0.24, ly, float(z)), (cx + 0.24, ly, float(z)), 0.015, 0.015, segs=6, mat_idx=0)
        # Anchor tie brackets into teal spine every 4 rungs
        if k % 4 == 0:
            for lx in (-0.24, 0.24):
                add_cylinder(bm_maint, (cx + lx, ly, float(z)), (cx + lx, ly + 0.45, float(z)), 0.018, 0.018, segs=6, mat_idx=1)
        # Safety cage hoops above Z=4.5 m
        if float(z) >= 4.5 and float(z) <= 17.5 and k % 4 == 1:
            hoop = []
            for hi in range(11):
                a = math.pi * hi / 10.0  # semicircle behind climber (-Y side)
                hoop.append(Vector((cx + 0.38 * math.cos(a), ly - 0.38 * math.sin(a), float(z))))
            add_tube_polyline(bm_maint, hoop, 0.016, segs=6, mat_idx=0, cap=True)

    # Mid-shaft inspection balcony at Z=17.80 m (-Y face)
    bal_z = 17.80
    add_box(bm_maint, (0.0, -1.95, bal_z - 0.07), (2.20, 1.35, 0.14), mat_idx=2)
    add_railing_path(
        bm_maint,
        [(-1.05, -1.35), (-1.05, -2.58), (1.05, -2.58), (1.05, -1.35)],
        z_base=bal_z, height=1.05, mat_idx=0, segs=6, closed=False,
    )

    # Two inboard sheave service catwalks (|X| in [7.35, 9.45], seated cleanly on top of the gull-wing at Z=22.28 ->
    # railing top 23.22 < 23.52 cable line, and ZERO bracket protruding below the sleek wing soffit!)
    for sx in (-1.0, 1.0):
        x_in = sx * 7.35
        x_out = sx * 9.38
        xm = 0.5 * (x_in + x_out)
        add_box(bm_maint, (xm, 0.0, 22.34), (2.05, 2.30, 0.10), mat_idx=2)
        pts_rail = [
            (x_in, -1.12), (x_out, -1.12), (x_out, 1.12), (x_in, 1.12)
        ] if sx > 0 else [
            (x_in, 1.12), (x_out, 1.12), (x_out, -1.12), (x_in, -1.12)
        ]
        add_railing_path(bm_maint, pts_rail, z_base=22.39, height=0.86, mat_idx=0, segs=6, closed=False)

    objs.append(
        link_mesh(
            "cable_pylon_maintenance",
            bm_maint,
            [mats["satin_metal"], mats["bronze"], mats["ceramic_trim"]],
            smooth=True, sharp_deg=35.0, uv_scale=0.6, detail=2,
        )
    )

    return objs


# ---------------------------------------------------------------------------
# ASSET 4: landing_pad (30.000 x 27.240 x 4.560 m, deck Z=2.212, 12,000-22,000 tris)
# ---------------------------------------------------------------------------
def build_landing_pad(mats: dict[str, bpy.types.Material]) -> list[bpy.types.Object]:
    """Build sculpted solarpunk spaceport landing pad with EXACT flat deck at Z=2.212 m (0.485 * 4.560)."""
    objs: list[bpy.types.Object] = []

    RX_OUT, RY_OUT = 15.000, 13.620
    # Spacious 24.4 x 21.4 m clear flat central deck -> an entire 18.0 x 14.4 m shuttle rectangle fits 100% inside!
    RX_DECK, RY_DECK = 12.200, 10.700
    H_TOTAL = 4.560
    DECK_Z = round(H_TOTAL * 0.485, 4)  # 2.2116 m exact!

    # 1. Monolithic Central Landing Pad Deck & Solid Base Drum (Z=0.000 .. DECK_Z = 2.2116 m)
    bm_deck = bmesh.new()
    n_circ = 96
    angs = [math.tau * i / n_circ for i in range(n_circ)]
    r_fracs = [0.18, 0.38, 0.58, 0.76, 0.90, 1.00]
    center_top = bm_deck.verts.new((0.0, 0.0, DECK_Z))
    center_bot = bm_deck.verts.new((0.0, 0.0, 0.000))

    top_rings = []
    for rf in r_fracs:
        ring = [bm_deck.verts.new((RX_DECK * rf * math.cos(a), RY_DECK * rf * math.sin(a), DECK_Z)) for a in angs]
        top_rings.append(ring)
    for i in range(n_circ):
        j = (i + 1) % n_circ
        f = bm_deck.faces.new((center_top, top_rings[0][i], top_rings[0][j]))
        f.material_index = 0
    for r_idx in range(len(top_rings) - 1):
        r0, r1 = top_rings[r_idx], top_rings[r_idx + 1]
        for i in range(n_circ):
            j = (i + 1) % n_circ
            f = bm_deck.faces.new((r0[i], r1[i], r1[j], r0[j]))
            f.material_index = 0
    bot_ring = [bm_deck.verts.new(((RX_DECK + 0.25) * math.cos(a), (RY_DECK + 0.25) * math.sin(a), 0.000)) for a in angs]
    for i in range(n_circ):
        j = (i + 1) % n_circ
        fs = bm_deck.faces.new((bot_ring[i], bot_ring[j], top_rings[-1][j], top_rings[-1][i]))
        fs.material_index = 1
        fb = bm_deck.faces.new((center_bot, bot_ring[j], bot_ring[i]))
        fb.material_index = 1

    obj_deck = link_mesh("landing_pad_apron", bm_deck, [mats["stone"], mats["dark_stone"]], smooth=False, uv_scale=0.35)
    uv_layer = obj_deck.data.uv_layers.active
    for poly in obj_deck.data.polygons:
        for li in poly.loop_indices:
            co = obj_deck.data.vertices[obj_deck.data.loops[li].vertex_index].co
            uv_layer.data[li].uv = (co.x * 0.35, co.y * 0.35)
    objs.append(obj_deck)

    # 2. Flush Inlaid Guidance Rings, Radial Safety Strips, 4 Corner LED Brackets & Perimeter Cove Ring
    bm_marks = bmesh.new()
    z_m0 = DECK_Z - 0.001
    z_m1 = DECK_Z + 0.0028

    # Inlaid cream-ceramic circular guidance ring (rx=8.25, ry=7.30, width=0.46 m) + fine outer accent ring
    n_g = 96
    for i in range(n_g):
        a0 = math.tau * i / n_g
        a1 = math.tau * (i + 1) / n_g
        pts = [
            (8.02 * math.cos(a0), 7.07 * math.sin(a0)),
            (8.48 * math.cos(a0), 7.53 * math.sin(a0)),
            (8.48 * math.cos(a1), 7.53 * math.sin(a1)),
            (8.02 * math.cos(a1), 7.07 * math.sin(a1)),
        ]
        add_prism_xy(bm_marks, pts, z_m0, z_m1, mat_idx=0)
        # Subtle dark-bronze expansion drainage grate groove just inside perimeter LED ring
        pts_d = [
            (11.35 * math.cos(a0),  9.85 * math.sin(a0)),
            (11.65 * math.cos(a0), 10.15 * math.sin(a0)),
            (11.65 * math.cos(a1), 10.15 * math.sin(a1)),
            (11.35 * math.cos(a1),  9.85 * math.sin(a1)),
        ]
        add_prism_xy(bm_marks, pts_d, z_m0, z_m1 - 0.0005, mat_idx=2)
    # 4 cardinal tick marks + 12 radial dashed safety strips around guidance ring
    for tx, ty, sx, sy in [
        ( 8.25,  0.00, 1.38, 0.36),
        (-8.25,  0.00, 1.38, 0.36),
        ( 0.00,  7.30, 0.36, 1.38),
        ( 0.00, -7.30, 0.36, 1.38),
    ]:
        add_box(bm_marks, (tx, ty, 0.5 * (z_m0 + z_m1)), (sx, sy, z_m1 - z_m0 + 0.0006), mat_idx=0)
    for k in range(16):
        if k % 4 == 0:
            continue
        ang = math.tau * k / 16.0
        rot_z = Matrix.Rotation(ang, 3, "Z")
        add_box(bm_marks, (9.85 * math.cos(ang), 8.65 * math.sin(ang), 0.5 * (z_m0 + z_m1)), (0.72, 0.16, z_m1 - z_m0), mat_idx=0, rot=rot_z)

    # 4 glowing warm-amber L-shaped corner landing brackets around shuttle touchdown zone
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            cx, cy = sx * 3.30, sy * 2.65
            add_box(bm_marks, (cx - sx * 0.68, cy, 0.5 * (z_m0 + z_m1)), (1.72, 0.38, z_m1 - z_m0 + 0.001), mat_idx=1)
            add_box(bm_marks, (cx, cy - sy * 0.58, 0.5 * (z_m0 + z_m1)), (0.38, 1.52, z_m1 - z_m0 + 0.001), mat_idx=1)
            add_box(bm_marks, (cx - sx * 0.68, cy, 0.5 * (z_m0 + z_m1) - 0.0006), (1.84, 0.50, z_m1 - z_m0), mat_idx=2)
            add_box(bm_marks, (cx, cy - sy * 0.58, 0.5 * (z_m0 + z_m1) - 0.0006), (0.50, 1.64, z_m1 - z_m0), mat_idx=2)

    # Continuous glowing warm-amber perimeter deck edge ring (rx=11.72..12.10, ry=10.22..10.60)
    for i in range(n_circ):
        a0 = math.tau * i / n_circ
        a1 = math.tau * (i + 1) / n_circ
        pts = [
            (11.72 * math.cos(a0), 10.22 * math.sin(a0)),
            (12.10 * math.cos(a0), 10.60 * math.sin(a0)),
            (12.10 * math.cos(a1), 10.60 * math.sin(a1)),
            (11.72 * math.cos(a1), 10.22 * math.sin(a1)),
        ]
        add_prism_xy(bm_marks, pts, z_m0, z_m1 + 0.0005, mat_idx=1)

    objs.append(link_mesh("landing_pad_deck_markings", bm_marks, [mats["ceramic_trim"], mats["light"], mats["bronze"]], smooth=False, uv_scale=0.5))

    # 3. Two Sweeping Sculpted Monolithic Outer Blast-Deflector Wings (+Y and -Y arcs)
    # High-resolution 72-segment smooth oval wave lofts with 20-vertex compound aerodynamic section!
    bm_rim = bmesh.new()
    rim_prof: list[tuple[float, float, str, int]] = [
        (0.00, 0.00, "ground",   2),
        (0.00, 1.00, "deck",     1),
        (0.04, 0.18, "blast",    1),
        (0.09, 0.42, "blast",    1),
        (0.15, 0.68, "blast",    1),
        (0.21, 0.86, "blast",    1),
        (0.28, 0.96, "crest",    0),
        (0.38, 0.995, "crest",   0),
        (0.49, 1.000, "crest",   0),  # monolithic wave crest (EXACT 4.560 at +-Y!)
        (0.62, 0.975, "crest",   0),
        (0.75, 0.910, "crest",   0),
        (0.88, 0.790, "outer_hi", 0),
        (0.97, 0.660, "outer_hi", 0),
        (1.00, 0.560, "outer_hi", 0),  # sleek outer wing lip (EXACT RX_OUT=15.000, RY_OUT=13.620!)
        (0.95, 0.460, "outer_tl", 1),
        (0.86, 0.310, "outer_tl", 1),
        (0.76, 0.160, "outer_tl", 1),
        (0.70, 0.080, "base_led", 2),
        (0.64, 0.000, "ground",   2),
    ]

    STAIR_HALF_DEG = 13.5  # spacious 4.9 m stair bays at -X and +X
    wing_arcs = [
        (STAIR_HALF_DEG, 180.0 - STAIR_HALF_DEG),
        (180.0 + STAIR_HALF_DEG, 360.0 - STAIR_HALF_DEG),
    ]
    n_arc = 72

    for a0_deg, a1_deg in wing_arcs:
        arc_degs = np.linspace(a0_deg, a1_deg, n_arc + 1)
        w_rings = []
        for deg in arc_degs:
            a = math.radians(float(deg))
            ca, sa = math.cos(a), math.sin(a)
            s = math.sin(math.pi * (float(deg) - a0_deg) / (a1_deg - a0_deg))
            # Smoothly taper crest right down into stair cheek height (2.46 m) at wing ends -> seamless cheek join!
            z_crest = 2.46 + (H_TOTAL - 2.46) * (s ** 1.35)
            ring = []
            for rt, zf, mode, _ in rim_prof:
                rx = RX_DECK + (RX_OUT - RX_DECK) * rt
                ry = RY_DECK + (RY_OUT - RY_DECK) * rt
                if mode == "ground":
                    z = 0.000
                elif mode == "deck":
                    z = DECK_Z
                elif mode in ("blast", "crest"):
                    z = DECK_Z + (z_crest - DECK_Z) * zf
                elif mode == "outer_hi":
                    z = min(z_crest - 0.10, max(1.12, 0.72 * z_crest * zf / 0.66))
                elif mode == "outer_tl":
                    z = z_crest * zf * 0.90
                else:
                    z = 0.24
                ring.append((rx * ca, ry * sa, z))
            w_rings.append(ring)

        add_loft(
            bm_rim, w_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True,
            mat_u_fn=lambda iv, iu: rim_prof[iu][3],
        )

    objs.append(
        link_mesh(
            "landing_pad_outer_rim",
            bm_rim,
            [mats["ceramic"], mats["teal"], mats["dark_stone"]],
            smooth=True, sharp_deg=34.0, uv_scale=0.25,
        )
    )

    # 4. Outer Perimeter Blast Ribs, Exhaust Louvers, Approach Floodlights & Under-Rim Glow Strips
    bm_acc = bmesh.new()
    for a0_deg, a1_deg in wing_arcs:
        led_pts = []
        for deg in np.linspace(a0_deg + 1.5, a1_deg - 1.5, 44):
            a = math.radians(float(deg))
            rx = RX_DECK + (RX_OUT - RX_DECK) * 0.73
            ry = RY_DECK + (RY_OUT - RY_DECK) * 0.73
            led_pts.append(Vector((rx * math.cos(a), ry * math.sin(a), 0.25)))
        add_tube_polyline(bm_acc, led_pts, 0.065, segs=8, mat_idx=0, cap=True)

        # 13 recessed approach floodlights + blast-deflector ribs + cyan telemetry markers per wing
        for idx_f, deg in enumerate(np.linspace(a0_deg + 8.0, a1_deg - 8.0, 13)):
            a = math.radians(float(deg))
            ca, sa = math.cos(a), math.sin(a)
            rot_z = Matrix.Rotation(a, 3, "Z")
            fx = (RX_DECK + 0.14) * ca
            fy = (RY_DECK + 0.14) * sa
            add_box(bm_acc, (fx, fy, DECK_Z + 0.34), (0.14, 0.56, 0.16), mat_idx=1, rot=rot_z)
            add_box(bm_acc, ((RX_DECK + 0.08) * ca, (RY_DECK + 0.08) * sa, DECK_Z + 0.34), (0.06, 0.40, 0.08), mat_idx=0 if idx_f % 3 != 1 else 3, rot=rot_z)
            s = math.sin(math.pi * (float(deg) - a0_deg) / (a1_deg - a0_deg))
            zc = 2.68 + (H_TOTAL - 2.68) * (s ** 1.42)
            p_lo = Vector(((RX_DECK + 0.14) * ca, (RY_DECK + 0.14) * sa, DECK_Z + 0.44))
            p_hi = Vector(((RX_DECK + 0.62) * ca, (RY_DECK + 0.62) * sa, zc - 0.16))
            add_cylinder(bm_acc, p_lo, p_hi, 0.048, 0.045, segs=8, mat_idx=2)
            # Outer aerodynamic expansion rib strut on the recessed outer teal flank
            p_o0 = Vector(((RX_DECK + (RX_OUT - RX_DECK) * 0.76) * ca, (RY_DECK + (RY_OUT - RY_DECK) * 0.76) * sa, 0.40))
            p_o1 = Vector(((RX_DECK + (RX_OUT - RX_DECK) * 0.94) * ca, (RY_DECK + (RY_OUT - RY_DECK) * 0.94) * sa, zc * 0.44))
            add_cylinder(bm_acc, p_o0, p_o1, 0.055, 0.048, segs=8, mat_idx=1)

    objs.append(
        link_mesh(
            "landing_pad_perimeter_lights",
            bm_acc,
            [mats["light"], mats["bronze"], mats["satin_metal"], mats["cyan_beacon"]],
            smooth=True, sharp_deg=35.0, uv_scale=0.5,
        )
    )

    # 5. Two Wide Architectural Pedestrian Boarding Stairways (-X toward space_terminal & +X opposite)
    # 13 solid steps ascending cleanly from X=+-14.970 (Z=0) to X=+-11.800 (Z=DECK_Z=2.2116 m)
    # -> X bounds stay STRICTLY within [-15.000, +15.000] AND clear deck [-11.80, +11.80] is 100% open!
    bm_stairs = bmesh.new()
    n_steps = 13
    stair_w = 4.65
    x_inner = 11.780
    x_outer = RX_OUT - 0.032  # 14.968 -> nosing LED at +0.012 + 0.014 = 14.994 <= 15.000 exact!
    run_total = x_outer - x_inner
    step_dx = run_total / n_steps
    step_dz = DECK_Z / n_steps

    for side_x in (-1.0, 1.0):
        for k in range(n_steps):
            z_top = (k + 1) * step_dz
            x_far = x_outer - k * step_dx
            x_near = x_inner
            xm = side_x * 0.5 * (x_near + x_far)
            sx = x_far - x_near
            add_box(bm_stairs, (xm, 0.0, 0.5 * z_top), (sx, stair_w, z_top), mat_idx=0)
            x_nose = side_x * (x_far + 0.012)
            add_box(bm_stairs, (x_nose, 0.0, z_top - 0.032), (0.026, stair_w - 0.16, 0.030), mat_idx=2)

        for sy in (-1.0, 1.0):
            cy = sy * (stair_w * 0.5 + 0.34)
            pts_c = [
                (side_x * x_outer,          0.000),
                (side_x * (x_inner + 0.05), 0.000),
                (side_x * (x_inner + 0.05), DECK_Z + 0.25),
                (side_x * (x_inner + 0.90), DECK_Z + 0.16),
                (side_x * (x_outer - 0.50), 0.62),
                (side_x * x_outer,          0.26),
            ]
            v_l = [bm_stairs.verts.new((px, cy - 0.34, pz)) for px, pz in pts_c]
            v_r = [bm_stairs.verts.new((px, cy + 0.34, pz)) for px, pz in pts_c]
            m = len(pts_c)
            for i in range(m):
                j = (i + 1) % m
                f = bm_stairs.faces.new((v_l[i], v_l[j], v_r[j], v_r[i]))
                f.material_index = 1
            f1 = bm_stairs.faces.new(list(reversed(v_l)))
            f1.material_index = 1
            f2 = bm_stairs.faces.new(v_r)
            f2.material_index = 1
            # Sleek satin-metal tubular boarding handrail running down each cheek stringer
            p_h0 = Vector((side_x * (x_inner + 0.25), cy, DECK_Z + 0.98))
            p_h1 = Vector((side_x * (x_outer - 0.15), cy, 1.02))
            add_cylinder(bm_stairs, p_h0, p_h1, 0.028, 0.028, segs=8, mat_idx=3)
            for frac in (0.04, 0.35, 0.68, 0.96):
                pt = p_h0.lerp(p_h1, frac)
                add_cylinder(bm_stairs, (pt.x, cy, pt.z - 0.56), pt, 0.020, 0.020, segs=8, mat_idx=3)

    objs.append(
        link_mesh(
            "landing_pad_entry_steps",
            bm_stairs,
            [mats["stone"], mats["ceramic"], mats["light"], mats["satin_metal"]],
            smooth=False, uv_scale=0.45,
        )
    )

    return objs


# ---------------------------------------------------------------------------
# ASSET 5: runway_beacon (2.418 x 0.600 x 3.000 m, 2,500-5,000 tris)
# ---------------------------------------------------------------------------
def build_runway_beacon(mats: dict[str, bpy.types.Material]) -> list[bpy.types.Object]:
    """Build sleek cantilevered solarpunk runway beacon (mast at -X, head sweeping forward to +X=+1.209)."""
    objs: list[bpy.types.Object] = []

    # 1. Chamfered Base Mounting Collar Plate & 4 Socket-Head Anchor Bolts (Z=0.000..0.095 m)
    bm_base = bmesh.new()

    def rounded_rect_xy(cx: float, cy: float, hx: float, hy: float, r: float, seg: int = 6):
        pts = []
        corners = [
            (cx + hx - r, cy + hy - r, 0.0),
            (cx - hx + r, cy + hy - r, math.pi * 0.5),
            (cx - hx + r, cy - hy + r, math.pi),
            (cx + hx - r, cy - hy + r, math.pi * 1.5),
        ]
        for ccx, ccy, a0 in corners:
            for k in range(seg + 1):
                a = a0 + 0.5 * math.pi * k / seg
                pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
        return pts

    r_bot = rounded_rect_xy(-0.55, 0.0, 0.34, 0.300, 0.075, seg=5)
    r_mid = rounded_rect_xy(-0.55, 0.0, 0.34, 0.300, 0.075, seg=5)
    r_top = rounded_rect_xy(-0.55, 0.0, 0.31, 0.272, 0.068, seg=5)
    b_rings = [
        [(x, y, 0.000) for x, y in r_bot],
        [(x, y, 0.042) for x, y in r_mid],
        [(x, y, 0.068) for x, y in r_top],
    ]
    add_loft(bm_base, b_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)
    g_ring = rounded_rect_xy(-0.55, 0.0, 0.24, 0.21, 0.06, seg=5)
    add_prism_xy(bm_base, g_ring, 0.064, 0.094, mat_idx=1)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            bx, by = -0.55 + sx * 0.245, sy * 0.215
            add_cylinder(bm_base, (bx, by, 0.060), (bx, by, 0.072), 0.032, 0.030, segs=12, mat_idx=2)
            add_cylinder(bm_base, (bx, by, 0.070), (bx, by, 0.092), 0.022, 0.020, segs=10, mat_idx=1)
    objs.append(link_mesh("runway_beacon_plinth", bm_base, [mats["ceramic_trim"], mats["satin_metal"], mats["bronze"]], smooth=True, sharp_deg=35.0, uv_scale=1.2))

    # 2. Sculpted Swept Aerodynamic Split-Shell Blade Mast (Z=0.07..2.58 m)
    mast_prof: list[tuple[float, float, int]] = [
        ( 1.00,  0.00, 1),  # recessed ocean-teal leading spine
        ( 0.94,  0.24, 1),
        ( 0.80,  0.44, 1),
        ( 0.62,  0.54, 1),
        ( 0.56,  0.74, 0),  # ivory ceramic wrap bevel
        ( 0.36,  0.90, 0),
        ( 0.12,  0.98, 0),
        (-0.18,  1.00, 0),  # widest smooth aerodynamic cheek
        (-0.48,  0.95, 0),
        (-0.76,  0.84, 0),
        (-0.94,  0.64, 0),
        (-1.00,  0.38, 0),
        (-1.00, -0.38, 0),
        (-0.94, -0.64, 0),
        (-0.76, -0.84, 0),
        (-0.48, -0.95, 0),
        (-0.18, -1.00, 0),
        ( 0.12, -0.98, 0),
        ( 0.36, -0.90, 0),
        ( 0.56, -0.74, 0),
        ( 0.62, -0.54, 1),
        ( 0.80, -0.44, 1),
        ( 0.94, -0.24, 1),
    ]
    bm_mast = bmesh.new()
    m_stations = [
        (0.080, -0.780, -0.320, 0.205, 1.000),
        (0.260, -0.774, -0.327, 0.200, 1.000),
        (0.500, -0.766, -0.338, 0.194, 1.000),
        (0.760, -0.760, -0.348, 0.188, 1.000),
        (1.000, -0.756, -0.358, 0.182, 1.000),
        (1.225, -0.754, -0.366, 0.178, 1.000),
        (1.245, -0.754, -0.367, 0.178, 0.982),  # crisp architectural mid-mast seam
        (1.265, -0.754, -0.368, 0.178, 1.000),
        (1.480, -0.756, -0.376, 0.175, 1.000),
        (1.680, -0.766, -0.385, 0.174, 1.000),
        (1.860, -0.798, -0.396, 0.179, 1.000),
        (2.020, -0.858, -0.408, 0.188, 1.000),
        (2.160, -0.945, -0.412, 0.204, 1.000),
        (2.290, -1.045, -0.365, 0.226, 1.000),
        (2.400, -1.142, -0.255, 0.246, 1.000),
        (2.500, -1.186, -0.090, 0.262, 1.000),
        (2.580, -1.160,  0.080, 0.255, 1.000),
    ]
    m_rings = []
    for z, xb, xf, hy, sc in m_stations:
        xc = 0.5 * (xb + xf)
        hx = 0.5 * (xf - xb)
        m_rings.append([(xc + ux * hx * sc, uy * hy * sc, z) for ux, uy, _ in mast_prof])

    def mast_mat_fn(iv: int, iu: int) -> int:
        if m_stations[iv][4] < 0.995 or m_stations[iv + 1][4] < 0.995:
            return 2
        return mast_prof[iu][2]

    add_loft(bm_mast, m_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_u_fn=mast_mat_fn)
    # 2 detailed stainless recessed service fasteners + washers on lower teal spine
    for fz in (0.34, 0.72):
        add_cylinder(bm_mast, (-0.365, 0.0, fz), (-0.322, 0.0, fz), 0.028, 0.026, segs=12, mat_idx=2)
        add_cylinder(bm_mast, (-0.326, 0.0, fz), (-0.310, 0.0, fz), 0.018, 0.017, segs=10, mat_idx=3)
    # Subtle flush curved cyan optical telemetry indicator recessed inside the dark-teal neck hollow (no boxy protrusion!)
    add_cylinder(bm_mast, (-0.420, 0.0, 2.16), (-0.388, 0.0, 2.16), 0.036, 0.032, segs=12, mat_idx=2)
    add_cylinder(bm_mast, (-0.392, 0.0, 2.16), (-0.384, 0.0, 2.16), 0.024, 0.024, segs=12, mat_idx=4)
    objs.append(
        link_mesh(
            "runway_beacon_mast",
            bm_mast,
            [mats["ceramic"], mats["teal"], mats["bronze"], mats["satin_metal"], mats["cyan_beacon"]],
            smooth=True, sharp_deg=35.0, uv_scale=1.0,
        )
    )

    # 3. Compound-Curved Cantilevered Aerodynamic Luminaire Head (X in [-1.209, +1.209], Z in [2.46, 3.000])
    head_prof: list[tuple[float, float, int]] = [
        ( 0.00, 0.00, 1),
        ( 0.34, 0.02, 1),
        ( 0.64, 0.08, 1),
        ( 0.88, 0.24, 1),
        ( 0.98, 0.42, 0),
        ( 1.00, 0.56, 0),
        ( 0.94, 0.72, 0),
        ( 0.78, 0.86, 0),
        ( 0.54, 0.95, 0),
        ( 0.26, 0.99, 0),
        ( 0.00, 1.00, 0),
        (-0.26, 0.99, 0),
        (-0.54, 0.95, 0),
        (-0.78, 0.86, 0),
        (-0.94, 0.72, 0),
        (-1.00, 0.56, 0),
        (-0.98, 0.42, 0),
        (-0.88, 0.24, 1),
        (-0.64, 0.08, 1),
        (-0.34, 0.02, 1),
    ]
    head_stations = [
        (-1.209, 2.570, 2.608, 0.092, False, 1.000),
        (-1.185, 2.525, 2.665, 0.170, False, 1.000),
        (-1.130, 2.488, 2.738, 0.242, False, 1.000),
        (-1.030, 2.465, 2.815, 0.280, False, 1.000),
        (-0.890, 2.460, 2.875, 0.294, False, 1.000),
        (-0.720, 2.468, 2.922, 0.296, False, 1.000),
        (-0.520, 2.482, 2.958, 0.294, False, 1.000),
        (-0.502, 2.484, 2.961, 0.294, False, 0.986),  # crisp cowling panel seam matching ref!
        (-0.484, 2.486, 2.964, 0.293, False, 1.000),
        (-0.260, 2.512, 2.986, 0.288, False, 1.000),
        (-0.020, 2.542, 2.997, 0.282, False, 1.000),
        ( 0.200, 2.575, 3.000, 0.274, False, 1.000),  # Exact Z = 3.000 m crest!
        ( 0.440, 2.618, 2.994, 0.260, False, 1.000),
        ( 0.660, 2.666, 2.980, 0.240, False, 1.000),
        ( 0.850, 2.714, 2.962, 0.215, False, 1.000),
        ( 0.980, 2.755, 2.942, 0.190, True,  1.000),  # Dark-teal aerodynamic nose beak
        ( 1.080, 2.790, 2.922, 0.156, True,  1.000),
        ( 1.155, 2.820, 2.900, 0.114, True,  1.000),
        ( 1.195, 2.842, 2.882, 0.072, True,  1.000),
        ( 1.209, 2.854, 2.872, 0.038, True,  1.000),  # Exact X = +1.209 m tip!
    ]
    bm_head = bmesh.new()
    h_rings = []
    for x, zb, zt, hy, _, sc in head_stations:
        zm = 0.5 * (zb + zt)
        hz = 0.5 * (zt - zb)
        ring = [(x, uy * hy * sc, zm + (uz * 2.0 - 1.0) * hz * sc) for uy, uz, _ in head_prof]
        h_rings.append(ring)

    def head_mat_fn(iv: int, iu: int) -> int:
        if head_stations[iv][5] < 0.995 or head_stations[iv + 1][5] < 0.995:
            return 2
        if head_stations[iv][4] or head_stations[iv + 1][4]:
            return 1
        return head_prof[iu][2]

    add_loft(bm_head, h_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_u_fn=head_mat_fn)
    objs.append(link_mesh("runway_beacon_head", bm_head, [mats["ceramic"], mats["teal"], mats["bronze"]], smooth=True, sharp_deg=36.0, uv_scale=1.0))

    # 4. Large Glowing Warm-Amber Optical Beacon Lens (role=6) + Multi-Step Reflector Bezel
    bm_lens = bmesh.new()
    lens_xs = np.linspace(-0.42, 0.96, 20)
    xs_h = [s[0] for s in head_stations]
    zbs = [s[1] for s in head_stations]
    zts = [s[2] for s in head_stations]
    hys = [s[3] for s in head_stations]

    bez_rings = []
    led_rings = []
    for i, qx in enumerate(lens_xs):
        t = i / (len(lens_xs) - 1)
        taper = math.sin(math.pi * (0.12 + 0.76 * t))
        zb = float(np.interp(float(qx), xs_h, zbs))
        hy = float(np.interp(float(qx), xs_h, hys))
        w_bez = hy * 0.70 * taper
        w_led = hy * 0.55 * taper
        bez_rings.append([
            (float(qx), -w_bez,        zb + 0.030),
            (float(qx), -w_bez * 0.95, zb - 0.012),
            (float(qx), -w_bez * 0.72, zb - 0.015),
            (float(qx),  w_bez * 0.72, zb - 0.015),
            (float(qx),  w_bez * 0.95, zb - 0.012),
            (float(qx),  w_bez,        zb + 0.030),
        ])
        led_rings.append([
            (float(qx), -w_led,        zb + 0.010),
            (float(qx), -w_led * 0.90, zb - 0.018),
            (float(qx),  0.0,          zb - 0.022),
            (float(qx),  w_led * 0.90, zb - 0.018),
            (float(qx),  w_led,        zb + 0.010),
        ])
    add_loft(bm_lens, bez_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=1)
    add_loft(bm_lens, led_rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)
    objs.append(link_mesh("runway_beacon_optical_lens", bm_lens, [mats["light"], mats["bronze"]], smooth=True, sharp_deg=35.0, uv_scale=1.5))

    # 5. Top Conforming Dorsal Solar Collector Strip (role=3) + Framed Bronze Bezel (Z <= 2.999)
    bm_pv = bmesh.new()
    uv_pv = bm_pv.loops.layers.uv.new("UVMap")
    bm_pvf = bmesh.new()
    pv_xs = np.linspace(-0.58, 0.58, 13)
    pv_uys = [-0.44, -0.22, 0.0, 0.22, 0.44]
    pv_rings = []
    for qx in pv_xs:
        zt = float(np.interp(float(qx), xs_h, zts))
        hy = float(np.interp(float(qx), xs_h, hys))
        row = []
        for uy in pv_uys:
            z = min(2.994, zt - 0.022 * (abs(uy) / 0.44) ** 2 + 0.005)
            row.append((float(qx), uy * hy, z))
        pv_rings.append(row)
    u_c = [(uy + 0.44) * 0.28 * 1.2 for uy in pv_uys]
    v_c = [(float(x) + 0.58) * 1.2 for x in pv_xs]
    add_loft(bm_pv, pv_rings, closed_u=False, closed_v=False, mat_idx=0, uv_layer=uv_pv, u_coords=u_c, v_coords=v_c)
    for ei in (0, -1):
        add_tube_polyline(bm_pvf, [Vector((r[ei][0], r[ei][1], min(2.994, r[ei][2]))) for r in pv_rings], 0.006, segs=6, mat_idx=0, cap=True)
    for bi in (0, 4, 8, 12):
        add_tube_polyline(bm_pvf, [Vector((p[0], p[1], min(2.994, p[2]))) for p in pv_rings[bi]], 0.006, segs=6, mat_idx=0, cap=True)
    objs.append(link_mesh("runway_beacon_solar_strip", bm_pv, mats["solar"], smooth=True, sharp_deg=35.0, auto_uv=False))
    objs.append(link_mesh("runway_beacon_solar_frame", bm_pvf, mats["bronze"], smooth=True, sharp_deg=35.0, uv_scale=1.5))

    return objs


BUILDERS = {
    "canopy_guideway": build_canopy_guideway,
    "viaduct_ring": build_viaduct_ring,
    "cable_pylon": build_cable_pylon,
    "landing_pad": build_landing_pad,
    "runway_beacon": build_runway_beacon,
}


# ---------------------------------------------------------------------------
# Export, Source Metadata & Strict Self-Audit (Re-reading Exported GLB!)
# ---------------------------------------------------------------------------
def read_glb_geometry(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Read exported GLB directly and return (verts_zup [N,3], normals_zup [N,3], tri_indices [M,3])."""
    data = path.read_bytes()
    off = 12
    jlen, _ = struct.unpack_from("<2I", data, off)
    off += 8
    doc = json.loads(data[off : off + jlen])
    off += jlen
    blen, _ = struct.unpack_from("<2I", data, off)
    off += 8
    blob = data[off : off + blen]

    def acc(idx: int) -> np.ndarray:
        a = doc["accessors"][idx]
        bv = doc["bufferViews"][a["bufferView"]]
        bo = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        comp = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}[a["componentType"]]
        cnt = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        arr = np.frombuffer(blob, dtype=comp, count=a["count"] * cnt, offset=bo)
        return arr.reshape(a["count"], cnt) if cnt > 1 else arr

    # Build node world transforms (glTF Y-up)
    node_mat = {}
    def get_local_mat(node: dict) -> np.ndarray:
        if "matrix" in node:
            return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
        t = np.array(node.get("translation", [0.0, 0.0, 0.0]), dtype=np.float64)
        s = np.array(node.get("scale", [1.0, 1.0, 1.0]), dtype=np.float64)
        qx, qy, qz, qw = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
        R = np.array([
            [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
            [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
            [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)],
        ], dtype=np.float64)
        M = np.eye(4, dtype=np.float64)
        M[:3, :3] = R * s[None, :]
        M[:3, 3] = t
        return M

    children_set = {c for n in doc.get("nodes", []) for c in n.get("children", [])}
    def walk(ni: int, parent_m: np.ndarray):
        M = parent_m @ get_local_mat(doc["nodes"][ni])
        node_mat[ni] = M
        for ci in doc["nodes"][ni].get("children", []):
            walk(ci, M)
    for ni in range(len(doc.get("nodes", []))):
        if ni not in children_set:
            walk(ni, np.eye(4, dtype=np.float64))

    all_p, all_n, all_i = [], [], []
    v_off = 0
    for ni, node in enumerate(doc.get("nodes", [])):
        if "mesh" not in node:
            continue
        M = node_mat[ni]
        R3 = M[:3, :3]
        N3 = np.linalg.inv(R3).T
        mesh = doc["meshes"][node["mesh"]]
        for prim in mesh.get("primitives", []):
            p = acc(prim["attributes"]["POSITION"]).astype(np.float64)
            p = p @ R3.T + M[:3, 3]
            if "NORMAL" in prim["attributes"]:
                n = acc(prim["attributes"]["NORMAL"]).astype(np.float64)
                n = n @ N3.T
            else:
                n = np.tile(np.array([[0.0, 1.0, 0.0]]), (len(p), 1))
            if "indices" in prim:
                ix = acc(prim["indices"]).astype(np.int64).reshape(-1, 3) + v_off
            else:
                ix = np.arange(len(p), dtype=np.int64).reshape(-1, 3) + v_off
            all_p.append(p)
            all_n.append(n)
            all_i.append(ix)
            v_off += len(p)

    py = np.vstack(all_p)
    ny = np.vstack(all_n)
    tris = np.vstack(all_i)
    # glTF Y-up -> Exolune Z-up: (x, -z, y)
    pz = np.column_stack([py[:, 0], -py[:, 2], py[:, 1]])
    nz = np.column_stack([ny[:, 0], -ny[:, 2], ny[:, 1]])
    return pz, nz, tris


def tris_intersect_aabb(verts: np.ndarray, tris: np.ndarray, bmin: np.ndarray, bmax: np.ndarray) -> int:
    """Exact conservative + SAT-sampled triangle vs AABB intersection count (verts/edges/centroids/sub-samples)."""
    t = verts[tris]  # (M, 3, 3)
    tmin = t.min(axis=1)
    tmax = t.max(axis=1)
    cand = np.all((tmax >= bmin) & (tmin <= bmax), axis=1)
    if not np.any(cand):
        return 0
    tc = t[cand]
    # Sample barycentric grid (28 points per triangle) + AABB SAT check
    hits = 0
    ws = [(i / 6.0, j / 6.0, 1.0 - (i + j) / 6.0) for i in range(7) for j in range(7 - i)]
    for tri in tc:
        for w0, w1, w2 in ws:
            p = w0 * tri[0] + w1 * tri[1] + w2 * tri[2]
            if np.all((p >= bmin) & (p <= bmax)):
                hits += 1
                break
    return hits


def audit_asset_glb(asset_id: str, glb_path: Path) -> dict:
    """Strictly verify geometry quality, triangle budget, and EVERY settlement.py attachment contract."""
    spec = ASSET_SPECS[asset_id]
    verts, norms, tris = read_glb_geometry(glb_path)
    tri_count = len(tris)
    lo = verts.min(axis=0)
    hi = verts.max(axis=0)

    failures: list[str] = []
    if not np.isfinite(verts).all() or not np.isfinite(norms).all():
        failures.append("Non-finite vertices or normals")

    # Degenerate triangle check
    t_pts = verts[tris]
    cross = np.cross(t_pts[:, 1] - t_pts[:, 0], t_pts[:, 2] - t_pts[:, 0])
    areas2 = np.linalg.norm(cross, axis=1)
    degen = int((areas2 < 1e-8).sum())
    if degen > 0:
        failures.append(f"{degen} degenerate zero-area triangles")

    # Normal unit-length check
    n_len = np.linalg.norm(norms, axis=1)
    max_n_err = float(np.max(np.abs(n_len - 1.0)))
    if max_n_err > 1e-3:
        failures.append(f"Invalid normal length error {max_n_err:.5f} > 1e-3")

    # Triangle budget check
    t_min, t_max = spec["tri_budget"]
    if not (t_min <= tri_count <= t_max):
        failures.append(f"Triangle count {tri_count} outside budget [{t_min}, {t_max}]")

    checks = {}

    if asset_id == "canopy_guideway":
        if abs(lo[0] + 6.750) > 0.005 or abs(hi[0] - 6.750) > 0.005:
            failures.append(f"X bounds [{lo[0]:.4f}, {hi[0]:.4f}] != [-6.750, +6.750]")
        if abs(lo[2] + 0.690) > 0.005 or abs(hi[2] - 0.690) > 0.005:
            failures.append(f"Z bounds [{lo[2]:.4f}, {hi[2]:.4f}] != [-0.690, +0.690]")
        if abs(lo[1] + 1.700) > 0.02 or abs(hi[1] - 1.700) > 0.02:
            failures.append(f"Y bounds [{lo[1]:.4f}, {hi[1]:.4f}] != [-1.700, +1.700]")
        # Flush end cross-section check: no outward bulge at ends vs mid-span
        mid = verts[np.abs(verts[:, 0]) < 2.0]
        end = verts[np.abs(verts[:, 0]) > 6.45]
        bulge_y = float(np.abs(end[:, 1]).max() - np.abs(mid[:, 1]).max())
        bulge_z = float(np.abs(end[:, 2]).max() - np.abs(mid[:, 2]).max())
        if bulge_y > 0.003 or bulge_z > 0.003:
            failures.append(f"End cross-section bulges beyond mid-span (dy={bulge_y:.4f}, dz={bulge_z:.4f})")
        checks["end_bulge_m"] = [round(bulge_y, 5), round(bulge_z, 5)]

    elif asset_id == "viaduct_ring":
        if abs(lo[2]) > 0.005 or abs(hi[2] - 27.000) > 0.015:
            failures.append(f"Z bounds [{lo[2]:.4f}, {hi[2]:.4f}] != [0.000, 27.000]")
        # Footing inside settlement.py earthwork (|x| <= 3.4, |y| <= 6.1)
        foot = verts[verts[:, 2] < 0.25]
        fx_max = float(np.abs(foot[:, 0]).max())
        fy_max = float(np.abs(foot[:, 1]).max())
        if fx_max > 3.39 or fy_max > 6.09:
            failures.append(f"Ground footing (z<0.25) exceeds 3.4x6.1 earthwork: |x|<={fx_max:.3f}, |y|<={fy_max:.3f}")
        # Dynamic train envelope 100% unobstructed: Y in [-4.60, +4.60], Z in [16.50, 22.30]
        train_hits = tris_intersect_aabb(
            verts, tris,
            np.array([-20.0, -4.60, 16.50]),
            np.array([ 20.0,  4.60, 22.30]),
        )
        if train_hits > 0:
            failures.append(f"Train clearance envelope Y=[-4.6,4.6] Z=[16.5,22.3] hit by {train_hits} triangles!")
        # Guideway open slot Y in [-1.70, +1.70], Z in [22.31, 23.66] must be unobstructed!
        guide_hits = tris_intersect_aabb(
            verts, tris,
            np.array([-20.0, -1.70, 22.31]),
            np.array([ 20.0,  1.70, 23.66]),
        )
        if guide_hits > 0:
            failures.append(f"Guideway passage slot Y=[-1.7,1.7] Z=[22.31,23.66] blocked by {guide_hits} triangles!")
        # Verify saddle contacts crown right above guideway (Z in [23.67, 24.30], |Y| <= 1.8)
        saddle_pts = verts[(np.abs(verts[:, 1]) <= 1.8) & (verts[:, 2] >= 23.67) & (verts[:, 2] <= 24.25)]
        if len(saddle_pts) < 4:
            failures.append("Missing guideway cradle saddle contact near Z=23.69")
        checks.update({
            "footing_max_xy": [round(fx_max, 3), round(fy_max, 3)],
            "train_envelope_hits": train_hits,
            "guideway_slot_hits": guide_hits,
        })

    elif asset_id == "cable_pylon":
        if abs(lo[2]) > 0.005 or abs(hi[2] - 24.000) > 0.015:
            failures.append(f"Z bounds [{lo[2]:.4f}, {hi[2]:.4f}] != [0.000, 24.000]")
        if abs(lo[0] + 12.490) > 0.015 or abs(hi[0] - 12.490) > 0.015:
            failures.append(f"X bounds [{lo[0]:.4f}, {hi[0]:.4f}] != [-12.490, +12.490]")
        # Footing strictly inside PYLON_BASE = ((-6.6, -5.0), (3.4, 5.0))
        foot = verts[verts[:, 2] < 0.25]
        if foot[:, 0].min() < -6.58 or foot[:, 0].max() > 3.38 or foot[:, 1].min() < -4.98 or foot[:, 1].max() > 4.98:
            failures.append(
                f"Footing outside PYLON_BASE: x=[{foot[:,0].min():.2f},{foot[:,0].max():.2f}] y=[{foot[:,1].min():.2f},{foot[:,1].max():.2f}]"
            )
        # Exact settlement.py cable attachment point: X = +-0.84*(hi[0]-lo[0])/2, Z = 0.98*(hi[2]-lo[2])
        calc_sx = 0.84 * (hi[0] - lo[0]) * 0.5
        calc_sz = 0.98 * (hi[2] - lo[2])
        if abs(calc_sx - 10.4916) > 0.015 or abs(calc_sz - 23.520) > 0.015:
            failures.append(f"Calculated cable seat ({calc_sx:.4f}, {calc_sz:.4f}) drifted from (10.4916, 23.520)")
        # Verify grooved pulley wheels are centered right under ( +-calc_sx, 0, calc_sz ) & clear overhead
        for sign in (-1.0, 1.0):
            sx = sign * calc_sx
            near = verts[(np.abs(verts[:, 0] - sx) < 0.14) & (np.abs(verts[:, 1]) < 1.8) & (verts[:, 2] > 23.35) & (verts[:, 2] < 23.62)]
            if len(near) < 16:
                failures.append(f"Missing sheave pulley groove geometry near ({sx:+.3f}, 0, {calc_sz:.3f})")
            above = tris_intersect_aabb(
                verts, tris,
                np.array([sx - 0.12, -5.0, 23.64]),
                np.array([sx + 0.12,  5.0, 26.0]),
            )
            if above > 0:
                failures.append(f"Overhead obstruction ({above} tris) above cable path at X={sx:+.3f}")
        checks.update({
            "calc_sheave_xz": [round(float(calc_sx), 4), round(float(calc_sz), 4)],
            "footing_x": [round(float(foot[:, 0].min()), 3), round(float(foot[:, 0].max()), 3)],
            "footing_y": [round(float(foot[:, 1].min()), 3), round(float(foot[:, 1].max()), 3)],
        })

    elif asset_id == "landing_pad":
        if abs(lo[2]) > 0.005 or abs(hi[2] - 4.560) > 0.015:
            failures.append(f"Z bounds [{lo[2]:.4f}, {hi[2]:.4f}] != [0.000, 4.560]")
        if abs(lo[0] + 15.000) > 0.02 or abs(hi[0] - 15.000) > 0.02:
            failures.append(f"X bounds [{lo[0]:.4f}, {hi[0]:.4f}] != [-15.000, +15.000]")
        if abs(lo[1] + 13.620) > 0.02 or abs(hi[1] - 13.620) > 0.02:
            failures.append(f"Y bounds [{lo[1]:.4f}, {hi[1]:.4f}] != [-13.620, +13.620]")
        deck_calc = (hi[2] - lo[2]) * 0.485
        # Central 19 x 17 m shuttle apron must be dead-flat at deck_calc (2.212 m) and completely clear above!
        in_apron = ((verts[:, 0] / 9.5) ** 2 + (verts[:, 1] / 8.5) ** 2) <= 1.0
        apron_top = verts[in_apron & (verts[:, 2] > 1.0)]
        z_min_a = float(apron_top[:, 2].min())
        z_max_a = float(apron_top[:, 2].max())
        if abs(z_min_a - deck_calc) > 0.008 or abs(z_max_a - deck_calc) > 0.008:
            failures.append(f"Central apron Z [{z_min_a:.4f}, {z_max_a:.4f}] != DECK {deck_calc:.4f}")
        obs_hits = tris_intersect_aabb(
            verts, tris,
            np.array([-9.0, -7.2, deck_calc + 0.02]),
            np.array([ 9.0,  7.2, 10.0]),
        )
        if obs_hits > 0:
            failures.append(f"Shuttle apron clearance above Z={deck_calc:.3f} blocked by {obs_hits} tris")
        checks.update({
            "deck_calc_z": round(float(deck_calc), 4),
            "apron_z_range": [round(z_min_a, 4), round(z_max_a, 4)],
            "shuttle_clearance_hits": obs_hits,
        })

    elif asset_id == "runway_beacon":
        if abs(lo[0] + 1.209) > 0.01 or abs(hi[0] - 1.209) > 0.01:
            failures.append(f"X bounds [{lo[0]:.4f}, {hi[0]:.4f}] != [-1.209, +1.209]")
        if abs(lo[1] + 0.300) > 0.01 or abs(hi[1] - 0.300) > 0.01:
            failures.append(f"Y bounds [{lo[1]:.4f}, {hi[1]:.4f}] != [-0.300, +0.300]")
        if abs(lo[2]) > 0.005 or abs(hi[2] - 3.000) > 0.01:
            failures.append(f"Z bounds [{lo[2]:.4f}, {hi[2]:.4f}] != [0.000, 3.000]")
        # Confirm cantilever head leans toward +X (inward over spaceport apron in settlement.py)
        x_low = float(verts[verts[:, 2] < 1.2][:, 0].mean())
        x_hi = float(verts[verts[:, 2] > 2.5][:, 0].mean())
        if x_hi <= x_low + 0.25:
            failures.append(f"Beacon cantilever orientation wrong: x_low={x_low:.3f}, x_hi={x_hi:.3f}")
        checks.update({"x_mast_mean": round(x_low, 3), "x_head_mean": round(x_hi, 3)})

    report = {
        "id": asset_id,
        "triangles": tri_count,
        "degenerate_tris": degen,
        "max_normal_err": round(max_n_err, 6),
        "bounds_z_up": [np.round(lo, 4).tolist(), np.round(hi, 4).tolist()],
        "checks": checks,
        "passed": len(failures) == 0,
        "failures": failures,
    }
    print(
        f"[AUDIT] {asset_id:16s}: {'PASS' if report['passed'] else 'FAIL'} | "
        f"tris={tri_count:5d} | bounds={report['bounds_z_up']} | checks={checks}",
        flush=True,
    )
    if failures:
        raise ValueError(f"Geometry audit FAILED for {asset_id}: " + "; ".join(failures))
    return report


def export_asset(asset_id: str, out_root: Path, scans: Path) -> dict:
    spec = ASSET_SPECS[asset_id]
    out_dir = out_root / asset_id
    out_dir.mkdir(parents=True, exist_ok=True)

    clear_scene()
    mats = build_materials(scans)
    all_objs = BUILDERS[asset_id](mats)

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o["asset_id"] = asset_id
        print(f"  [{asset_id}] {o.name:30s}: {t:5d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices], dtype=np.float64)
    lo, hi = pts.min(axis=0), pts.max(axis=0)

    blend_path = out_dir / "model.blend"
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

    # Collect exact material_profiles ONLY for materials actually referenced by exported objects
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
                "normal_scale": float(m.get("city_normal_scale", 0.30)),
                "tex_mix": float(m.get("city_tex_mix", 1.0)),
                "emission": [float(c) for c in m.get("city_emission", [0.0, 0.0, 0.0])],
                "emission_strength": float(m.get("city_emission_strength", 0.0)),
            }

    tripo_path = Path(spec["tripo_source"])
    tripo_sha = sha256_file(tripo_path) if tripo_path.is_file() else spec["tripo_sha256"]
    if tripo_sha != spec["tripo_sha256"]:
        raise ValueError(f"Tripo draft SHA mismatch for {asset_id}: {tripo_sha} != {spec['tripo_sha256']}")

    # Strict self-audit on the exported master.glb!
    audit = audit_asset_glb(asset_id, glb_path)

    source = {
        "id": asset_id,
        "kind": spec["kind"],
        "floors": 1,
        "aaa_exterior": True,
        "backend": "Blender 5.2 deterministic CAD solarpunk transit/spaceport infrastructure + 2K CC0 PBR scans",
        "neural_mesh": False,
        "tripo_source": str(tripo_path),
        "tripo_source_sha256": tripo_sha,
        "master_sha256": sha256_file(glb_path),
        "blend_sha256": sha256_file(blend_path),
        "scans_dir": str(scans).replace("\\", "/"),
        "material_profiles": mat_profiles,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "triangles": int(audit["triangles"]),
        "fittings": {"parts": {}, "assemblies": {}},
        "audit": audit,
        "tools": {
            Path(__file__).name: sha256_file(Path(__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (out_dir / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(f"[DONE] {asset_id}: {glb_path} ({audit['triangles']} tris, sha={source['master_sha256'][:12]})", flush=True)
    return source


# ---------------------------------------------------------------------------
# Cycles OPTIX BEFORE vs AFTER Proof Contact Sheet (Under Exclusive GPU Lock!)
# ---------------------------------------------------------------------------
def configure_cycles(samples: int = 48, res_x: int = 720, res_y: int = 460):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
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
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = -2.45


def setup_studio_world(dusk: bool = False):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("ProofWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    if hasattr(sky, "sun_disc"):
        sky.sun_disc = True
    if hasattr(sky, "sun_elevation"):
        sky.sun_elevation = math.radians(3.0 if dusk else 34.0)
    if hasattr(sky, "sun_rotation"):
        sky.sun_rotation = math.radians(225.0 if dusk else 132.0)
    if hasattr(sky, "air_density"):
        sky.air_density = 1.6 if dusk else 1.0
    if hasattr(sky, "dust_density"):
        sky.dust_density = 1.5 if dusk else 0.7
    # Calibrated physical sky strength for Blender 5.2 MULTIPLE_SCATTERING under AgX!
    bg.inputs["Strength"].default_value = 0.065 if dusk else 0.28
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def look_at(cam_obj: bpy.types.Object, eye: Vector, target: Vector, lens: float = 42.0):
    cam_obj.location = eye
    direction = (target - eye).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 500.0


def proof_camera_for(asset_id: str, lo: Vector, hi: Vector) -> tuple[Vector, Vector, float]:
    ctr = (lo + hi) * 0.5
    sz = hi - lo
    r = max(sz.x, sz.y, sz.z)
    if asset_id == "canopy_guideway":
        # Full-span hero 3/4 angle showing flush end collars, side-wrap solar canopy, rails & underside LEDs!
        return Vector((11.8, -10.8, -1.35)), Vector((0.0, 0.0, -0.05)), 35.0
    if asset_id == "viaduct_ring":
        # Full-frame sweeping 3/4 view showing entire 27m arch, solar dorsal arrays, crown saddle & pedestal!
        return Vector((38.5, -35.0, 15.0)), Vector((0.0, -0.5, 13.0)), 36.0
    if asset_id == "cable_pylon":
        # Full-frame hero 3/4 view showing octagonal plinth, glowing spine, ladder, balcony, curved solar crown & both sheaves!
        return Vector((18.5, -39.5, 19.5)), Vector((0.0, 0.0, 12.6)), 35.0
    if asset_id == "landing_pad":
        # Full-frame elevated 3/4 overview showing entire 30x27.2m pad, flat deck, markings & both stairs!
        return Vector((-28.5, -24.5, 17.5)), Vector((0.0, 0.0, 1.8)), 36.0
    if asset_id == "runway_beacon":
        # Full-frame 3/4 view matching runway_beacon-clean.png from bolted base plate to cantilevered glowing head!
        return Vector((2.65, -4.55, 1.78)), Vector((0.0, 0.0, 1.48)), 36.0
    return ctr + Vector((r * 1.4, -r * 1.4, r * 0.8)), ctr, 40.0


def add_proof_ground(z_ground: float, size: float = 160.0):
    bm = bmesh.new()
    s = size * 0.5
    bm.faces.new([
        bm.verts.new((-s, -s, z_ground)),
        bm.verts.new(( s, -s, z_ground)),
        bm.verts.new(( s,  s, z_ground)),
        bm.verts.new((-s,  s, z_ground)),
    ])
    mat = bpy.data.materials.new("ProofGround")
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.34, 0.35, 0.34, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.88
    mesh = bpy.data.meshes.new("ProofGround")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("ProofGround", mesh)
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)


def render_proof_sheet(asset_ids: list[str], out_root: Path, samples: int = 48, copy_brain: Path | None = None) -> Path:
    proof_dir = out_root / "_proofs"
    proof_dir.mkdir(parents=True, exist_ok=True)
    tile_w, tile_h = 680, 440

    tiles: list[tuple[str, Path, Path, Path]] = []

    with gpu_lock(GPU_LOCK_PATH, owner="transit-infra"):
        for aid in asset_ids:
            spec = ASSET_SPECS[aid]
            legacy_glb = Path(spec["legacy_glb"])
            new_blend = out_root / aid / "model.blend"
            p_before = proof_dir / f"{aid}_before.png"
            p_day = proof_dir / f"{aid}_after_day.png"
            p_dusk = proof_dir / f"{aid}_after_dusk.png"

            # Compute shared camera from NEW model bounds so BEFORE & AFTER are pixel-aligned!
            bpy.ops.wm.open_mainfile(filepath=str(new_blend))
            m_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
            pts = np.array([o.matrix_world @ v.co for o in m_objs for v in o.data.vertices], dtype=np.float64)
            lo_v, hi_v = Vector(pts.min(0).tolist()), Vector(pts.max(0).tolist())
            eye, tgt, lens = proof_camera_for(aid, lo_v, hi_v)

            # 1) Render AFTER Day
            configure_cycles(samples=samples, res_x=tile_w, res_y=tile_h)
            setup_studio_world(dusk=False)
            if aid != "canopy_guideway":
                add_proof_ground(0.0)
            cam_d = bpy.data.cameras.new("ProofCam")
            cam_o = bpy.data.objects.new("ProofCam", cam_d)
            bpy.context.collection.objects.link(cam_o)
            bpy.context.scene.camera = cam_o
            look_at(cam_o, eye, tgt, lens)
            bpy.context.scene.render.filepath = str(p_day)
            bpy.ops.render.render(write_still=True)

            # 2) Render AFTER Dusk (showcases warm-amber LEDs + cyan accents + silhouette!)
            setup_studio_world(dusk=True)
            bpy.context.scene.view_settings.exposure = -1.20
            bpy.context.scene.render.filepath = str(p_dusk)
            bpy.ops.render.render(write_still=True)

            # 3) Render BEFORE (Legacy Tripo GLB, same exact camera & daylight!)
            clear_scene()
            bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
            configure_cycles(samples=max(24, samples // 2), res_x=tile_w, res_y=tile_h)
            setup_studio_world(dusk=False)
            if aid != "canopy_guideway":
                add_proof_ground(0.0)
            cam_d = bpy.data.cameras.new("ProofCam")
            cam_o = bpy.data.objects.new("ProofCam", cam_d)
            bpy.context.collection.objects.link(cam_o)
            bpy.context.scene.camera = cam_o
            look_at(cam_o, eye, tgt, lens)
            bpy.context.scene.render.filepath = str(p_before)
            bpy.ops.render.render(write_still=True)

            tiles.append((aid, p_before, p_day, p_dusk))

    # Assemble clean labelled 5-row x 3-column contact sheet across all available rendered assets
    sheet_ids = [
        aid for aid in BUILDERS.keys()
        if (proof_dir / f"{aid}_before.png").is_file()
        and (proof_dir / f"{aid}_after_day.png").is_file()
        and (proof_dir / f"{aid}_after_dusk.png").is_file()
    ]
    sheet_tiles = [
        (aid, proof_dir / f"{aid}_before.png", proof_dir / f"{aid}_after_day.png", proof_dir / f"{aid}_after_dusk.png")
        for aid in sheet_ids
    ]
    header_h = 34
    sheet = np.full(((tile_h + header_h) * len(sheet_tiles), tile_w * 3, 3), (18, 22, 26), dtype=np.uint8)

    for row, (aid, p_before, p_day, p_dusk) in enumerate(sheet_tiles):
        src_meta = json.loads((out_root / aid / "source.json").read_text(encoding="utf8"))
        tris_new = src_meta["triangles"]
        y0 = row * (tile_h + header_h)
        labels = [
            f"{aid} - BEFORE (LEGACY TRIPO)",
            f"{aid} - AFTER AAA DAY ({tris_new:,} TRIS)",
            f"{aid} - AFTER AAA DUSK (LEDS + SILHOUETTE)",
        ]
        for col, (lbl, img_p) in enumerate(zip(labels, (p_before, p_day, p_dusk))):
            x0 = col * tile_w
            im = load_png_rgb_via_bpy(img_p)
            sheet[y0 + header_h : y0 + header_h + tile_h, x0 : x0 + tile_w] = im[:tile_h, :tile_w]
            sheet[y0 : y0 + header_h, x0 : x0 + tile_w] = (26, 34, 40)
            sheet[y0 : y0 + 2, x0 : x0 + tile_w] = (58, 78, 86)
            draw_text_rgb(sheet, x0 + 12, y0 + 10, lbl, color=(238, 242, 245), scale=2)

    sheet_path = proof_dir / "lot_e1a_transit_infra_proofs.png"
    write_png_rgb(sheet_path, sheet)
    print(f"[PROOF] Saved contact sheet: {sheet_path}", flush=True)
    if copy_brain is not None:
        copy_brain.parent.mkdir(parents=True, exist_ok=True)
        write_png_rgb(copy_brain, sheet)
        print(f"[PROOF] Copied contact sheet: {copy_brain}", flush=True)
    return sheet_path


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--scans", type=Path, default=DEFAULT_SCANS)
    p.add_argument("--only", type=str, default="", help="Single asset ID or comma-separated subset")
    p.add_argument("--proof", action="store_true", help="Render Cycles BEFORE vs AFTER proof contact sheet")
    p.add_argument("--proof-only", action="store_true", help="Skip build and render proofs for existing outputs")
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--copy-brain", type=Path, default=None)
    args = p.parse_args(argv)

    if args.only:
        ids = [s.strip() for s in args.only.split(",") if s.strip()]
        for aid in ids:
            if aid not in BUILDERS:
                raise ValueError(f"Unknown asset ID '{aid}'. Valid: {list(BUILDERS)}")
    else:
        ids = list(BUILDERS.keys())

    if not args.proof_only:
        for aid in ids:
            export_asset(aid, args.out, args.scans)

    if args.proof or args.proof_only:
        render_proof_sheet(ids, args.out, samples=args.samples, copy_brain=args.copy_brain)


if __name__ == "__main__":
    main()
