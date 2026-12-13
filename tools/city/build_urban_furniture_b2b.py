"""AAA Lot B2b Urban Furniture Generator (Remaining 6 solarpunk pieces — 18/18 complete!).

Generates museum-grade, Class-A manufactured architectural furniture matching the
approved `*-clean.png` concepts and preserving legacy cooked orientation & bounds
within +/-5%, with Z=0.000 grounding (`settlement.py` subtracts `bounds_z_up[0][2]`),
strictly <= 12,000 triangles at LOD0, authored metric UVs, real 2K Poly Haven PBR
`material_profiles` (no Tripo atlas), native DX12 glass/water/solar/screen roles,
and Exolune 3D wetland ground flora via `props.json`:

  1. irrigation_node   (2.83 x 2.39 x 1.30 m, kind=irrigation, 19 inst.)
  2. kiosk             (4.80 x 4.63 x 3.21 m, kind=kiosk,      14 inst.)
  3. wayfinding_leaf   (0.92 x 0.71 x 2.40 m, kind=wayfinding, 12 inst.)
  4. rain_garden_long  (5.78 x 1.07 x 0.89 m, kind=planter,     8 inst.)
  5. solar_canopy      (9.84 x 4.14 x 5.00 m, kind=canopy,      6 inst.)
  6. service_cabinet   (3.25 x 1.27 x 2.10 m, kind=cabinet,     3 inst.)

Usage (Blender 5.2 CLI):
  blender --background --factory-startup -t 4 --python tools/city/build_urban_furniture_b2b.py --
      --out G:/ExoluneAssets/vague2-aaa-2026-12-13/b2 [--only kiosk] [--proof]
"""
from pathlib import Path
import argparse
from contextlib import contextmanager
import ctypes
import hashlib
import json
import math
import os
import random
import subprocess
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import hero_shell_tripo as v10

try:
    import review_batch_native as _rbn
except ImportError:
    _rbn = None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    kernel32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SYNCHRONIZE = 0x00100000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, int(pid))
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == 0x00000102
    finally:
        kernel32.CloseHandle(handle)


@contextmanager
def acquire_gpu_lock(lock_path: Path, owner: str = "furniture-b2-b"):
    if _rbn is not None:
        with _rbn.gpu_lock(lock_path, owner=owner):
            yield
        return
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
                parts = lock_path.read_text(encoding="utf8", errors="replace").strip().split()
                holder_pid = int(parts[0]) if parts else -1
                if holder_pid > 0 and not _pid_alive(holder_pid):
                    stale = True
                    print(f"[gpu_lock] Clearing stale lock held by dead PID {holder_pid}", flush=True)
                    lock_path.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass
            if not stale:
                if not waited:
                    print(f"[gpu_lock] Waiting for GPU lock {lock_path} ...", flush=True)
                    waited = True
                time.sleep(3.0)
    print(f"[gpu_lock] Acquired by {owner} (pid={os.getpid()})", flush=True)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
            print(f"[gpu_lock] Released by {owner} (pid={os.getpid()})", flush=True)
        except OSError:
            pass


SCANS_DEFAULT = Path(r"G:/ExoluneAssets/arch-scans")
PROP_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
OUT_DEFAULT = Path(r"G:/ExoluneAssets/vague2-aaa-2026-12-13/b2")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock")

TRI_BUDGET = 12000

ASSET_SPECS = {
    "irrigation_node": {
        "kind": "irrigation",
        "legacy_bounds": [[-1.415, -1.194, 0.000], [1.417, 1.194, 1.299]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\irrigation_node\tripo-out\irrigation-node-58b5546d\model.glb",
        "tripo_sha": "0234d5037b148d9ef6d2e566b81643a6d38ef61d29ad603b66d7ff6e6fc7d0cc",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\irrigation_node\master.glb",
    },
    "kiosk": {
        "kind": "kiosk",
        "legacy_bounds": [[-2.401, -2.314, 0.000], [2.401, 2.316, 3.206]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\kiosk\tripo-out\kiosk-b0931c73\model.glb",
        "tripo_sha": "3112757affef5e71a6b987cc69470fac221b43f87f423c44721c96c9d02e6ae5",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-07\models\kiosk\master.glb",
    },
    "wayfinding_leaf": {
        "kind": "wayfinding",
        "legacy_bounds": [[-0.458, -0.355, 0.000], [0.458, 0.355, 2.400]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\wayfinding_leaf\tripo-out\wayfinding-leaf-9a06e6de\model.glb",
        "tripo_sha": "10258c4fb88949cf767734b12c1fb90b555f2cd038650b68adba6a226b0c65ac",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\wayfinding_leaf\master.glb",
    },
    "rain_garden_long": {
        "kind": "planter",
        "legacy_bounds": [[-2.889, -0.532, 0.000], [2.887, 0.542, 0.894]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\rain_garden_long\tripo-out\rain-garden-long-f75788e2\model.glb",
        "tripo_sha": "906c609a9d493f2f0b3a5cb2c3e4b94739bc9d052e789ce089f8089ca031523b",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\rain_garden_long\master.glb",
    },
    "solar_canopy": {
        "kind": "canopy",
        "legacy_bounds": [[-4.924, -2.070, 0.001], [4.919, 2.067, 5.001]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\solar_canopy\tripo-out\solar-canopy-20921ce2\model.glb",
        "tripo_sha": "ef3f817495364861f18943e15edcdb70ccc548095238e2fbbc6335bcbc7a87c5",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\solar_canopy\master.glb",
    },
    "service_cabinet": {
        "kind": "cabinet",
        "legacy_bounds": [[-1.625, -0.635, 0.000], [1.623, 0.635, 2.100]],
        "tripo_source": r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\service_cabinet\tripo-out\service-cabinet-4daa4364\model.glb",
        "tripo_sha": "36e533da80110799a3c6e38426a8f9e1ff39d6b3c2f6a396c1bb7c577ad2b63c",
        "legacy_glb": r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\service_cabinet\master.glb",
    },
}

ASSET_ORDER = [
    "irrigation_node",
    "kiosk",
    "wayfinding_leaf",
    "rain_garden_long",
    "solar_canopy",
    "service_cabinet",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Cycles-Only Crisp Procedural Telemetry HUD Images (Never exported in GLB!)
# ---------------------------------------------------------------------------
def _make_hud_image(name: str, kind: str, res: int = 512):
    """Generate crisp Cycles-only telemetry display graphics matching concept art.
    In native DX12, `control_screen` (role=20) & `control_panel` (role=22) use
    CityPixel.hlsl procedural cyan scanline/telemetry shaders (GLB exports no images).
    """
    if name in bpy.data.images:
        return bpy.data.images[name]
    y, x = np.mgrid[0:res, 0:res].astype("f4") / (res - 1)
    rgba = np.zeros((res, res, 4), dtype="f4")
    rgba[..., 3] = 1.0

    if kind == "droplet":
        # Deep dark cyan-teal glass backdrop with subtle telemetry grid & droplet icon
        rgba[..., 0] = 0.015
        rgba[..., 1] = 0.095
        rgba[..., 2] = 0.135
        # Subtle scanlines
        scan = 0.018 * (0.5 + 0.5 * np.sin(y * math.tau * 28.0))
        rgba[..., 1] += scan
        rgba[..., 2] += scan * 1.1
        # Crisp glowing corner bracket frame
        bx = np.minimum(x, 1.0 - x)
        by = np.minimum(y, 1.0 - y)
        border = ((np.abs(bx - 0.09) < 0.014) & (by > 0.09)) | ((np.abs(by - 0.09) < 0.014) & (bx > 0.09))
        # Water droplet silhouette centered at (0.50, 0.56)
        dx = (x - 0.50) * 1.15
        dy = (y - 0.52) * 1.05
        # Teardrop implicit curve
        r_drop = np.hypot(dx / np.clip(0.88 - 0.65 * dy, 0.20, 1.35), dy - 0.02)
        drop_ring = (np.abs(r_drop - 0.19) < 0.024) & (dy > -0.22) & (dy < 0.30)
        drop_core = (r_drop < 0.10) & (dy > -0.10) & (dy < 0.14)
        # Dual chevron flow bars beneath droplet
        chev1 = (np.abs((y - 0.29) - 0.55 * np.abs(x - 0.50)) < 0.020) & (np.abs(x - 0.50) < 0.19)
        chev2 = (np.abs((y - 0.21) - 0.55 * np.abs(x - 0.50)) < 0.018) & (np.abs(x - 0.50) < 0.14)
        glow = border | drop_ring | drop_core | chev1 | chev2
        rgba[glow, 0] = 0.12
        rgba[glow, 1] = 0.86
        rgba[glow, 2] = 0.96

    elif kind == "map":
        # Stylized eco-city radial transit map with glowing cyan avenues & warm amber hub
        rgba[..., 0] = 0.025
        rgba[..., 1] = 0.115
        rgba[..., 2] = 0.150
        # Winding river ribbon diagonally across lower map
        river_y = 0.34 - 0.14 * np.sin((x - 0.15) * math.pi * 1.1) - 0.20 * (x - 0.5)
        river = np.abs(y - river_y) < 0.065
        rgba[river, 0] = 0.06
        rgba[river, 1] = 0.42
        rgba[river, 2] = 0.56
        # Radial plaza hub at (0.48, 0.54)
        dx, dy = x - 0.48, y - 0.54
        rr = np.hypot(dx, dy)
        ang = np.arctan2(dy, dx)
        rings = (np.abs(rr - 0.10) < 0.014) | (np.abs(rr - 0.26) < 0.013) | (np.abs(rr - 0.42) < 0.013)
        spokes = (np.abs(np.sin(ang * 3.0 + 0.35)) < 0.045) & (rr > 0.09)
        frame = (x < 0.06) | (x > 0.94) | (y < 0.06) | (y > 0.94)
        hub = rr < 0.072
        roads = rings | spokes
        rgba[roads, 0] = 0.18
        rgba[roads, 1] = 0.82
        rgba[roads, 2] = 0.88
        rgba[hub | frame, 0] = 0.98
        rgba[hub | frame, 1] = 0.72
        rgba[hub | frame, 2] = 0.26

    elif kind == "globe":
        # Hydro-grid telemetry HUD monitor (world globe + radar rings + side bar charts)
        rgba[..., 0] = 0.014
        rgba[..., 1] = 0.088
        rgba[..., 2] = 0.135
        dx, dy = (x - 0.48) * 1.35, (y - 0.54)
        rr = np.hypot(dx, dy)
        radar = (np.abs(rr - 0.31) < 0.010) | (np.abs(rr - 0.21) < 0.014) | (np.abs(rr - 0.11) < 0.008)
        cross = ((np.abs(dx) < 0.006) | (np.abs(dy) < 0.006)) & (rr < 0.33) & (rr > 0.20)
        # Stylized continents inside inner circle
        cont = (rr < 0.20) & ((np.sin(dx * 16.0 + 0.6) * np.cos(dy * 14.0 - 0.4) + 0.25 * np.sin(dx * 31.0)) > 0.15)
        # Bottom-left and bottom-right bar charts
        bars_l = (x > 0.08) & (x < 0.25) & (y > 0.10) & (y < 0.10 + 0.22 * (0.4 + 0.6 * np.sin(np.floor(x * 36.0) * 1.7) ** 2)) & ((x * 36.0 % 1.0) < 0.65)
        bars_r = (x > 0.76) & (x < 0.92) & (y > 0.14) & (y < 0.82) & ((y * 20.0 % 1.0) < 0.42)
        border = (np.abs(x - 0.04) < 0.008) | (np.abs(x - 0.96) < 0.008) | (np.abs(y - 0.05) < 0.008) | (np.abs(y - 0.95) < 0.008)
        glow = radar | cross | cont | bars_l | bars_r | border
        rgba[glow, 0] = 0.16
        rgba[glow, 1] = 0.85
        rgba[glow, 2] = 0.98

    img = bpy.data.images.new(name, width=res, height=res, alpha=True, float_buffer=False)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img


# ---------------------------------------------------------------------------
# Shared AAA Solarpunk PBR Material Palette (2K Poly Haven CC0 Scans)
# ---------------------------------------------------------------------------
def build_b2b_materials(scans: Path):
    """Consistent, physically calibrated LINEAR-RGB 2K PBR material profiles shared across all 6 Lot B2b models."""
    mk = v10.make_pbr_material
    has_soil = (scans / "farm_soil").is_dir()
    has_gravel = (scans / "gravel_floor").is_dir()
    has_rock = (scans / "rustic_stone_wall_02").is_dir()
    has_sand = (scans / "sandstone_blocks_08").is_dir()
    has_linen = (scans / "rough_linen").is_dir()

    mats = {
        "ceramic": mk(
            "b2b_ceramic", "ceramic", tint=(0.82, 0.77, 0.70), rough=0.39, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.05, tex_mix=0.18),
        "ceramic_warm": mk(
            "b2b_ceramic_warm", "ceramic", tint=(0.74, 0.68, 0.60), rough=0.44, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.07, tex_mix=0.22),
        "ceramic_seam": mk(
            "b2b_ceramic_seam", "ceramic", tint=(0.50, 0.46, 0.41), rough=0.55, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.09, tex_mix=0.28),
        "concrete": mk(
            "b2b_concrete", "stone", tint=(0.56, 0.53, 0.49), rough=0.78, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.24, tex_mix=0.72),
        "paving": mk(
            "b2b_paving", "stone", tint=(0.72, 0.67, 0.60), rough=0.68, metal=0.0,
            scan_dir=scans,
            scan_prefix="sandstone_blocks_08" if has_sand else "smooth_concrete_floor",
            normal_strength=0.18, tex_mix=0.52),
        "teal": mk(
            "b2b_teal", "teal", tint=(0.022, 0.155, 0.165), rough=0.32, metal=0.16,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_strength=0.10, tex_mix=0.22),
        "oak": mk(
            "b2b_timber_oak", "timber", tint=(0.76, 0.46, 0.19), rough=0.42, metal=0.0,
            scan_dir=scans, scan_prefix="oak_veneer_01", normal_strength=0.28, tex_mix=0.72),
        "cedar": mk(
            "b2b_timber_cedar", "slatted_timber", tint=(0.70, 0.39, 0.16), rough=0.46, metal=0.0,
            scan_dir=scans, scan_prefix="fine_grained_wood", normal_strength=0.34, tex_mix=0.80),
        "steel": mk(
            "b2b_steel", "satin_metal", tint=(0.68, 0.71, 0.74), rough=0.22, metal=0.94,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.07, tex_mix=0.35),
        "brass": mk(
            "b2b_brass", "satin_metal", tint=(0.74, 0.56, 0.25), rough=0.24, metal=0.92,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.08, tex_mix=0.32),
        "bronze": mk(
            "b2b_bronze", "bronze", tint=(0.075, 0.082, 0.088), rough=0.30, metal=0.88,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.09, tex_mix=0.42),
        "service_door": mk(
            "b2b_service_door", "service_panel", tint=(0.58, 0.60, 0.62), rough=0.32, metal=0.78,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.14, tex_mix=0.45),
        "control_panel": mk(
            "b2b_control_panel", "control_panel", tint=(0.14, 0.18, 0.20), rough=0.34, metal=0.48,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_strength=0.10, tex_mix=0.35),
        "screen_droplet": mk(
            "b2b_screen_droplet", "control_screen", tint=(0.03, 0.14, 0.18), rough=0.14, metal=0.05),
        "screen_map": mk(
            "b2b_screen_map", "control_screen", tint=(0.04, 0.16, 0.20), rough=0.14, metal=0.05),
        "screen_globe": mk(
            "b2b_screen_globe", "control_screen", tint=(0.03, 0.14, 0.18), rough=0.14, metal=0.05),
        "solar": mk(
            "b2b_solar", "solar", tint=(0.014, 0.068, 0.195), rough=0.19, metal=0.36),
        "led": mk(
            "b2b_led_amber", "light", tint=(1.0, 0.80, 0.42), rough=0.22, metal=0.0,
            emission=(1.0, 0.54, 0.12), emission_strength=14.0),
        "glass": mk(
            "b2b_glass", "arch_glass", tint=(0.86, 0.94, 0.95), rough=0.03, metal=0.0,
            alpha=0.16, ior=1.52),
        "water": mk(
            "b2b_water", "arch_water", tint=(0.055, 0.26, 0.32), rough=0.025, metal=0.0,
            alpha=0.58, ior=1.333),
        "cushion": mk(
            "b2b_cushion", "linen", tint=(0.56, 0.27, 0.075), rough=0.74, metal=0.0,
            scan_dir=scans,
            scan_prefix="rough_linen" if has_linen else "white_plaster_02",
            normal_strength=0.22, tex_mix=0.55),
        "hose_yellow": mk(
            "b2b_hose_yellow", "rubber", tint=(0.84, 0.54, 0.025), rough=0.38, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.05, tex_mix=0.15),
        "pastry": mk(
            "b2b_pastry", "ceramic", tint=(0.76, 0.44, 0.11), rough=0.52, metal=0.0),
        "soil": mk(
            "b2b_soil", "soil",
            tint=(0.72, 0.68, 0.62) if has_soil else (0.09, 0.065, 0.042),
            rough=0.92, metal=0.0,
            scan_dir=scans,
            scan_prefix="farm_soil" if has_soil else "smooth_concrete_floor",
            normal_strength=0.46,
            tex_mix=0.95 if has_soil else 0.75),
        "pebble_bed": mk(
            "b2b_pebble_bed", "stone",
            tint=(0.28, 0.34, 0.36) if has_gravel else (0.14, 0.18, 0.20),
            rough=0.36, metal=0.0,
            scan_dir=scans,
            scan_prefix="gravel_floor" if has_gravel else "smooth_concrete_floor",
            normal_strength=0.45,
            tex_mix=0.90 if has_gravel else 0.70),
        "stone": mk(
            "b2b_stone", "stone",
            tint=(0.48, 0.45, 0.41) if has_rock else (0.24, 0.22, 0.20),
            rough=0.64, metal=0.0,
            scan_dir=scans,
            scan_prefix="rustic_stone_wall_02" if has_rock else "smooth_concrete_floor",
            normal_strength=0.45,
            tex_mix=0.82 if has_rock else 0.70),
        "leaf": mk(
            "b2b_foliage_leaf", "leaf", tint=(0.075, 0.225, 0.032), rough=0.66, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.22, tex_mix=0.32),
        "leaf_bright": mk(
            "b2b_foliage_bright", "leaf", tint=(0.175, 0.365, 0.045), rough=0.64, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_strength=0.18, tex_mix=0.28),
        "moss": mk(
            "b2b_moss", "leaf", tint=(0.11, 0.24, 0.042), rough=0.82, metal=0.0,
            scan_dir=scans,
            scan_prefix="farm_soil" if has_soil else "smooth_concrete_floor",
            normal_strength=0.38, tex_mix=0.50),
    }

    # Cycles-only photorealistic PV cell grid (matches CityPixel.hlsl role=3!)
    try:
        import review_furnished as _rf
        snt = mats["solar"].node_tree
        sbsdf = next(n for n in snt.nodes if n.type == "BSDF_PRINCIPLED")
        tex = snt.nodes.new("ShaderNodeTexImage")
        tex.image = _rf.pv_cells()
        snt.links.new(tex.outputs["Color"], sbsdf.inputs["Base Color"])
        sbsdf.inputs["Coat Weight"].default_value = 0.28
        sbsdf.inputs["Coat Roughness"].default_value = 0.10
    except Exception:
        pass

    # Cycles-only glowing HUD textures on `control_screen` (role=20) & `control_panel` (role=22)
    for key, hud_kind, emit_val in (
        ("screen_droplet", "droplet", 5.5),
        ("screen_map", "map", 5.0),
        ("screen_globe", "globe", 5.5),
    ):
        nt = mats[key].node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        img = _make_hud_image(f"b2b_hud_{hud_kind}", hud_kind)
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_val
        bsdf.inputs["Coat Weight"].default_value = 0.45
        bsdf.inputs["Coat Roughness"].default_value = 0.06

    # Cycles-only subtle capillary ripple normal on water (`b2b_water`, matches CityGlass.hlsl role=29!)
    wnt = mats["water"].node_tree
    wbsdf = next(n for n in wnt.nodes if n.type == "BSDF_PRINCIPLED")
    wn = wnt.nodes.new("ShaderNodeTexNoise")
    wn.inputs["Scale"].default_value = 26.0
    wn.inputs["Detail"].default_value = 4.0
    wbump = wnt.nodes.new("ShaderNodeBump")
    wbump.inputs["Strength"].default_value = 0.14
    wbump.inputs["Distance"].default_value = 0.008
    wnt.links.new(wn.outputs["Fac"], wbump.inputs["Height"])
    wnt.links.new(wbump.outputs["Normal"], wbsdf.inputs["Normal"])
    wbsdf.inputs["Transmission Weight"].default_value = 0.72
    wbsdf.inputs["Alpha"].default_value = 0.76

    # Cycles-only crystal clear architectural glazing (`b2b_glass`, matches CityGlass.hlsl role=28!)
    gnt = mats["glass"].node_tree
    gbsdf = next(n for n in gnt.nodes if n.type == "BSDF_PRINCIPLED")
    gbsdf.inputs["Transmission Weight"].default_value = 0.88
    gbsdf.inputs["Alpha"].default_value = 0.24
    gbsdf.inputs["Roughness"].default_value = 0.03
    gbsdf.inputs["Coat Weight"].default_value = 0.35
    gbsdf.inputs["Coat Roughness"].default_value = 0.02

    return mats


def collect_material_profiles(objs):
    """Extract `materials.py`-compatible `material_profiles` for materials used by `objs`."""
    used = set()
    for o in objs:
        for m in o.data.materials:
            if m is not None:
                used.add(m.name)
    profiles = {}
    for m in bpy.data.materials:
        if m.name in used and "city_material" in m:
            profiles[m.name] = {
                "city_material": str(m["city_material"]),
                "scan": str(m.get("city_scan", "")),
                "tint": [round(float(c), 4) for c in m.get("city_tint", [1.0, 1.0, 1.0])],
                "rough": round(float(m.get("city_rough", 0.5)), 4),
                "metal": round(float(m.get("city_metal", 0.0)), 4),
                "normal_scale": round(float(m.get("city_normal_scale", 0.3)), 4),
                "tex_mix": round(float(m.get("city_tex_mix", 1.0)), 4),
                "emission": [round(float(c), 4) for c in m.get("city_emission", [0.0, 0.0, 0.0])],
                "emission_strength": round(float(m.get("city_emission_strength", 0.0)), 4),
            }
    return profiles


# ---------------------------------------------------------------------------
# Clean BMesh Geometry Primitives & Sculptural Helpers
# ---------------------------------------------------------------------------
def finalize_part(name, bm, mat, smooth=True, sharp_deg=40.0, uv_scale=0.5,
                  subsurf=0, detail=0, planar_uv=False, uv_rot_deg=0.0, preserve_uv=False):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    degen = [f for f in bm.faces if f.calc_area() < 1e-8]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")
    obj = v10.link_mesh(
        name, bm, mat, smooth=smooth, sharp_deg=sharp_deg,
        uv_scale=uv_scale, subsurf=subsurf, auto_uv=(not planar_uv and not preserve_uv),
        tags={"detail": int(detail)} if detail > 0 else None,
    )
    if planar_uv:
        mesh = obj.data
        uv_layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
        c, s = math.cos(math.radians(uv_rot_deg)), math.sin(math.radians(uv_rot_deg))
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                p = mesh.vertices[mesh.loops[li].vertex_index].co
                u = (p.x * c - p.y * s) * uv_scale
                v = (p.x * s + p.y * c) * uv_scale
                uv_layer.data[li].uv = (u, v)
    return obj


def add_uv_quad(bm, p00, p10, p11, p01):
    """Create a quad with explicit [0,1]x[0,1] UV coordinates (ideal for role=20/22 screens!)."""
    uv_lay = bm.loops.layers.uv.verify()
    v0 = bm.verts.new(p00)
    v1 = bm.verts.new(p10)
    v2 = bm.verts.new(p11)
    v3 = bm.verts.new(p01)
    f = bm.faces.new((v0, v1, v2, v3))
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_lay].uv = uv
    return f


def add_box(bm, center, size, rot=None, bevel=0.0, bevel_segs=2):
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=verts)
    if bevel > 0.0:
        vset = set(verts)
        edges = [e for e in bm.edges if e.verts[0] in vset and e.verts[1] in vset]
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=bevel_segs,
                        affect="EDGES", clamp_overlap=True)
    return verts


def add_cylinder(bm, p0, p1, r0, r1=None, segs=12, cap_ends=True):
    if r1 is None:
        r1 = r0
    p0, p1 = Vector(p0), Vector(p1)
    dv = p1 - p0
    length = dv.length
    if length < 1e-6:
        return []
    z_ax = dv / length
    ref = Vector((0, 0, 1)) if abs(z_ax.z) < 0.92 else Vector((1, 0, 0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    ring0 = [bm.verts.new(p0 + (x_ax * math.cos(math.tau * k / segs) + y_ax * math.sin(math.tau * k / segs)) * r0)
             for k in range(segs)]
    ring1 = [bm.verts.new(p1 + (x_ax * math.cos(math.tau * k / segs) + y_ax * math.sin(math.tau * k / segs)) * r1)
             for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))
    if cap_ends:
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)
    return ring0 + ring1


def add_tube_along_path(bm, pts, radii, segs=10, cap_start=True, cap_end=True, closed_loop=False):
    """Sweep a smooth circular tube along a 3D polyline with minimal twist (Bishop frame)."""
    pts = [Vector(p) for p in pts]
    if isinstance(radii, (int, float)):
        radii = [float(radii)] * len(pts)
    n = len(pts)
    assert n >= 2
    tangents = []
    for i in range(n):
        if closed_loop:
            t = pts[(i + 1) % n] - pts[(i - 1) % n]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tangents.append(t.normalized())

    t0 = tangents[0]
    ref = Vector((0, 0, 1)) if abs(t0.z) < 0.9 else Vector((1, 0, 0))
    u = ref.cross(t0).normalized()
    v = t0.cross(u).normalized()
    frames = [(u, v)]
    for i in range(1, n):
        ti = tangents[i]
        rot_axis = tangents[i - 1].cross(ti)
        if rot_axis.length > 1e-6:
            ang = math.acos(max(-1.0, min(1.0, tangents[i - 1].dot(ti))))
            R = Matrix.Rotation(ang, 3, rot_axis.normalized())
            u = (R @ u).normalized()
            v = ti.cross(u).normalized()
        frames.append((u, v))

    rings = []
    for p, r, (ux, vx) in zip(pts, radii, frames):
        ring = [bm.verts.new(p + (ux * math.cos(math.tau * k / segs) + vx * math.sin(math.tau * k / segs)) * r)
                for k in range(segs)]
        rings.append(ring)
    count = n if closed_loop else n - 1
    for i in range(count):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    if not closed_loop:
        if cap_start:
            bm.faces.new(list(reversed(rings[0])))
        if cap_end:
            bm.faces.new(rings[-1])
    return rings


def add_rounded_rect_loop(cx, cy, hx, hy, r, corner_segs=4):
    """CCW 2D points of a rounded rectangle centered at (cx, cy)."""
    r = min(r, hx - 1e-3, hy - 1e-3)
    pts = []
    corners = [
        (cx + hx - r, cy + hy - r, 0.0),
        (cx - hx + r, cy + hy - r, math.pi * 0.5),
        (cx - hx + r, cy - hy + r, math.pi),
        (cx + hx - r, cy - hy + r, math.pi * 1.5),
    ]
    for ccx, ccy, a0 in corners:
        for k in range(corner_segs + 1):
            a = a0 + (math.pi * 0.5) * k / corner_segs
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    return pts


def add_extruded_profile_loop(bm, xy_pts, profile_dn_z, close_bottom=True, close_top=False):
    """Sweep a 2D (outward_offset, z) cross-section along a closed CCW 2D loop."""
    n = len(xy_pts)
    normals = []
    for i in range(n):
        p_prev = Vector((xy_pts[(i - 1) % n][0], xy_pts[(i - 1) % n][1], 0.0))
        p_curr = Vector((xy_pts[i][0], xy_pts[i][1], 0.0))
        p_next = Vector((xy_pts[(i + 1) % n][0], xy_pts[(i + 1) % n][1], 0.0))
        t1 = (p_curr - p_prev)
        t2 = (p_next - p_curr)
        t1 = t1.normalized() if t1.length > 1e-6 else Vector((1, 0, 0))
        t2 = t2.normalized() if t2.length > 1e-6 else t1
        n1 = Vector((t1.y, -t1.x, 0.0))
        n2 = Vector((t2.y, -t2.x, 0.0))
        nm = n1 + n2
        if nm.length < 1e-6:
            nm = n1
        else:
            nm.normalize()
            miter = max(0.55, nm.dot(n1))
            nm /= miter
        normals.append(nm)

    rings = []
    for dn, z in profile_dn_z:
        ring = []
        for i, (x, y) in enumerate(xy_pts):
            nm = normals[i]
            ring.append(bm.verts.new((x + nm.x * dn, y + nm.y * dn, z)))
        rings.append(ring)

    m = len(rings)
    for j in range(m - 1):
        r0, r1 = rings[j], rings[j + 1]
        for i in range(n):
            inext = (i + 1) % n
            bm.faces.new((r0[i], r0[inext], r1[inext], r1[i]))
    if close_bottom:
        bm.faces.new(list(reversed(rings[0])))
    if close_top:
        bm.faces.new(rings[-1])
    return rings


def bezier3(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (Vector(p0) * (u**3) + Vector(p1) * (3 * u**2 * t)
            + Vector(p2) * (3 * u * t**2) + Vector(p3) * (t**3))


def add_moss_pillow(bm, center, rx, ry, rz, seed=1):
    """Smooth organic moss / sedum cushion hugging a soil bed."""
    rng = random.Random(seed)
    res = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    cx, cy, cz = center
    p1, p2 = rng.uniform(0, math.tau), rng.uniform(0, math.tau)
    for v in res["verts"]:
        x, y, z = v.co.x, v.co.y, v.co.z
        bump = 1.0 + 0.12 * math.sin(2.8 * x + p1) * math.cos(2.6 * y + p2)
        zf = max(-0.25, z) * (1.0 if z >= 0 else 0.5)
        v.co = Vector((cx + x * rx * bump, cy + y * ry * bump, cz + zf * rz * bump))


def add_grass_tuft(bm, center, radius, height, blades=7, yaw=0.0, lean=0.45):
    """Slender graceful arching wetland sedge / reed blades (thin botanical ribbons)."""
    cx, cy, cz = center
    for k in range(blades):
        ang = yaw + math.tau * k / blades + (k % 2) * 0.25
        c, s = math.cos(ang), math.sin(ang)
        tx, ty = -s, c
        h = height * (0.76 + 0.28 * ((k * 37) % 10) / 10.0)
        r = radius * (0.72 + 0.34 * ((k * 53) % 10) / 10.0)
        bw = max(0.010, min(0.018, radius * 0.055))
        pts = [
            (0.0, 0.0, bw),
            (r * 0.22 * lean, h * 0.44, bw * 0.82),
            (r * 0.65 * lean, h * 0.84, bw * 0.45),
            (r * 1.08 * lean, h * 0.94, bw * 0.08),
        ]
        rows = []
        for dr, dz, w in pts:
            pL = (cx + c * dr - tx * w, cy + s * dr - ty * w, cz + dz)
            pR = (cx + c * dr + tx * w, cy + s * dr + ty * w, cz + dz)
            rows.append((bm.verts.new(pL), bm.verts.new(pR)))
        for a, b in zip(rows, rows[1:]):
            bm.faces.new((a[0], a[1], b[1], b[0]))


def add_organic_boulder(bm, center, radii, seed=1, subdivs=1):
    """Smooth organic river boulder / cobble using displaced icosphere."""
    rng = random.Random(seed)
    res = bmesh.ops.create_icosphere(bm, subdivisions=subdivs, radius=1.0)
    verts = res["verts"]
    cx, cy, cz = center
    rx, ry, rz = radii
    p1 = rng.uniform(0, math.tau)
    p2 = rng.uniform(0, math.tau)
    for v in verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        bump = (1.0
                + 0.13 * math.sin(2.4 * x + p1) * math.cos(2.1 * y + p2)
                + 0.08 * math.cos(3.3 * z + p1 - p2))
        zf = z * 0.72 if z < 0 else z
        v.co = Vector((cx + x * rx * bump, cy + y * ry * bump, cz + zf * rz * bump))
    return verts


def make_props_manifest(prop_bank: Path, placements: list):
    """Build exact `props.json` document with verified SHA-256 hashes from prepared prop bank."""
    models = {}
    for item in placements:
        pid = item["prop"]
        if pid not in models:
            pdir = prop_bank / pid
            glb = pdir / "master.glb"
            src = pdir / "source.json"
            if not glb.is_file() or not src.is_file():
                raise FileNotFoundError(f"Missing prepared flora prop: {pdir}")
            models[pid] = {
                "master_sha256": sha256_file(glb),
                "source_sha256": sha256_file(src),
            }
    return {
        "schema": 1,
        "prop_bank": str(prop_bank),
        "count": len(placements),
        "models": dict(sorted(models.items())),
        "placements": placements,
    }


def flora_item(prop, x, y, z, scale, yaw_deg, sky_vis=0.88, warm_lamp=0.0, ao=0.88):
    return {
        "prop": prop,
        "pos": [round(float(x), 4), round(float(y), 4), round(float(z), 4)],
        "yaw_deg": round(float(yaw_deg), 2),
        "scale": round(float(scale), 4),
        "sky_vis": round(float(sky_vis), 3),
        "warm_lamp": round(float(warm_lamp), 3),
        "ao": round(float(ao), 3),
    }


# ===========================================================================
# 1. IRRIGATION_NODE  (2.83 x 2.39 x 1.30 m, kind=irrigation, 19 inst.)
# ===========================================================================
def build_irrigation_node(mats):
    """Sculpted ceramic/teal hydro-telemetry manifold node with twin brushed-stainless
    & champagne-brass pipe couplings, dark-teal arched wheel-wells with amber LED arcs,
    angled glowing cyan water-droplet screen (role=20), domed sapphire solar micro-cap
    (role=3), rear brass wheel valves & pressure gauges, on a chamfered concrete plinth."""
    objs = []

    # 1. Chamfered Rounded Concrete Foundation Plinth (Z=0.000..0.068 m, X=[-1.16, +1.16], Y=[-1.18, +1.18])
    bm_plinth = bmesh.new()
    plinth_loop = add_rounded_rect_loop(0.0, 0.0, hx=1.16, hy=1.18, r=0.34, corner_segs=5)
    add_extruded_profile_loop(
        bm_plinth, plinth_loop,
        [(-0.08, 0.000), (0.00, 0.000), (0.00, 0.048), (-0.032, 0.068)],
        close_bottom=True, close_top=True,
    )
    objs.append(finalize_part("plinth_concrete", bm_plinth, mats["concrete"], smooth=True, sharp_deg=34.0, uv_scale=0.65))

    # 2. Sculpted Chamfered-Trapezoid Ceramic Carapace Body (X=[-0.86, +0.86], Y=[-0.98, +0.86], Z=[0.062, 1.140])
    bm_cer = bmesh.new()
    # Sleek architectural trapezoid-arch carapace tapering from sturdy flared base up to wide circular solar crown
    hull_tiers = [
        (0.062, 0.88, 0.96, 0.84, 0.11),
        (0.280, 0.87, 0.90, 0.80, 0.13),
        (0.580, 0.84, 0.78, 0.74, 0.17),
        (0.860, 0.77, 0.67, 0.66, 0.25),
        (1.050, 0.69, 0.62, 0.61, 0.42),
        (1.138, 0.62, 0.59, 0.58, 0.54),
    ]
    n_seg = 40
    hull_rings = []
    for z, hx, hyf, hyb, cr in hull_tiers:
        cy = 0.5 * (hyb - hyf)
        hy = 0.5 * (hyb + hyf)
        ring = []
        p_exp = 2.0 + 4.4 * max(0.0, 1.0 - cr / max(min(hx, hy), 0.1))
        for k in range(n_seg):
            a = math.tau * k / n_seg
            ca, sa = math.cos(a), math.sin(a)
            sx = math.copysign(abs(ca) ** (2.0 / p_exp), ca)
            sy = math.copysign(abs(sa) ** (2.0 / p_exp), sa)
            ring.append(bm_cer.verts.new((sx * hx, cy + sy * hy, z)))
        hull_rings.append(ring)
    for r0, r1 in zip(hull_rings, hull_rings[1:]):
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm_cer.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_cer.faces.new(list(reversed(hull_rings[0])))
    bm_cer.faces.new(hull_rings[-1])

    # Sculpted outer ceramic arch-fender shrouds framing the left (-X) and right (+X) manifold wheel-wells
    for side in (-1.0, 1.0):
        n_arc = 18
        arc_rings = []
        for k in range(n_arc):
            ang = math.radians(-8.0 + 196.0 * k / (n_arc - 1))
            py = -0.04 + math.cos(ang) * 0.52
            pz = max(0.062, 0.35 + math.sin(ang) * 0.47)
            ny = math.cos(ang)
            nz = math.sin(ang)
            x_in = side * 0.72
            x_out = side * 0.91
            sec = [
                (x_in,  py - ny * 0.04, max(0.062, pz - nz * 0.04)),
                (x_out, py - ny * 0.03, max(0.062, pz - nz * 0.03)),
                (x_out, py + ny * 0.07, max(0.062, pz + nz * 0.07)),
                (x_in,  py + ny * 0.09, max(0.062, pz + nz * 0.09)),
            ]
            arc_rings.append([bm_cer.verts.new(p) for p in sec])
        for r0, r1 in zip(arc_rings, arc_rings[1:]):
            for j in range(4):
                jn = (j + 1) % 4
                if side > 0:
                    bm_cer.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
                else:
                    bm_cer.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
        bm_cer.faces.new(list(reversed(arc_rings[0])) if side > 0 else arc_rings[0])
        bm_cer.faces.new(arc_rings[-1] if side > 0 else list(reversed(arc_rings[-1])))

    # Wide circular chamfered ceramic bezel ring cradling the proud domed solar micro-cap
    top_r_pts = [(0.62 * math.cos(math.tau * k / 36), -0.03 + 0.59 * math.sin(math.tau * k / 36)) for k in range(36)]
    add_extruded_profile_loop(
        bm_cer, top_r_pts,
        [(-0.10, 1.115), (0.015, 1.115), (0.015, 1.168), (-0.025, 1.186), (-0.080, 1.186), (-0.095, 1.148)],
        close_bottom=False, close_top=False,
    )

    # Front sculpted ceramic apron housing below telemetry screen (-Y)
    add_box(bm_cer, (0.0, -0.90, 0.22), (0.68, 0.16, 0.30), bevel=0.024, bevel_segs=2)
    objs.append(finalize_part("node_ceramic_hull", bm_cer, mats["ceramic"], smooth=True, sharp_deg=38.0, uv_scale=0.65))

    # Crisp panel seam accents & recessed front maintenance hatch trim
    bm_seam = bmesh.new()
    add_box(bm_seam, (0.0, -0.980, 0.215), (0.48, 0.014, 0.21), bevel=0.008, bevel_segs=1)
    for sx in (-0.42, 0.42):
        pts_s = [(sx, -0.92 + 0.34 * t, 0.10 + 1.02 * t) for t in np.linspace(0.0, 1.0, 8)]
        add_tube_along_path(bm_seam, pts_s, 0.009, segs=5)
    objs.append(finalize_part("node_seam_trim", bm_seam, mats["ceramic_seam"], smooth=True, sharp_deg=35.0, detail=3))

    # 3. Recessed Anodized Dark-Teal Side Wheel-Wells + Front Screen Surround + Rear Manifold Alcove
    bm_teal = bmesh.new()
    for side in (-1.0, 1.0):
        w_verts = add_cylinder(bm_teal, (side * 0.72, -0.04, 0.35), (side * 0.865, -0.04, 0.35), 0.46, 0.45, segs=24)
        for v in w_verts:
            if v.co.z < 0.062:
                v.co.z = 0.062
        add_box(bm_teal, (side * 0.79, -0.04, 0.21), (0.145, 0.88, 0.29), bevel=0.014, bevel_segs=1)
    # Front dark-teal recessed bay cleanly BEHIND the proud beveled screen bezel!
    tilt_front = Matrix.Rotation(math.radians(-26.0), 4, "X")
    n_front = tilt_front @ Vector((0.0, -1.0, 0.0))  # outward normal (0, -0.899, +0.438)
    bay_base = Vector((0.0, -0.77, 0.72))
    add_box(bm_teal, bay_base + n_front * 0.01, (0.78, 0.14, 0.62), rot=tilt_front, bevel=0.022, bevel_segs=2)
    # Rear dark-teal manifold recess (+Y)
    add_box(bm_teal, (0.0, 0.78, 0.56), (0.86, 0.16, 0.72), bevel=0.025, bevel_segs=2)
    objs.append(finalize_part("node_teal_recesses", bm_teal, mats["teal"], smooth=True, sharp_deg=38.0, uv_scale=0.8))

    # 4. Glowing Warm-Amber LED Arches + Front Indicator Bar + Solar Dome Accent Arcs (role=6)
    bm_led = bmesh.new()
    for side in (-1.0, 1.0):
        led_arc = []
        for k in range(18):
            ang = math.radians(10.0 + 160.0 * k / 17.0)
            led_arc.append((side * 0.895, -0.04 + math.cos(ang) * 0.485, 0.35 + math.sin(ang) * 0.445))
        add_tube_along_path(bm_led, led_arc, 0.015, segs=6)
        for a_deg in (28.0, 152.0):
            ca, sa = math.cos(math.radians(a_deg)), math.sin(math.radians(a_deg))
            add_box(bm_led, (side * 1.02, -0.04 + ca * 0.238, 0.35 + sa * 0.238), (0.085, 0.024, 0.024), bevel=0.006, bevel_segs=1)
    # Front horizontal glowing amber indicator slit PROUD above the screen bezel!
    M_bay = Matrix.Translation(bay_base) @ tilt_front
    add_box(bm_led, M_bay @ Vector((0.0, -0.095, 0.255)), (0.24, 0.028, 0.030), rot=tilt_front, bevel=0.008, bevel_segs=1)
    # Glowing golden accent arcs across top solar micro-cap (echoing irrigation_node-clean.png!)
    for y_off in (-0.17, 0.17):
        s_arc = []
        for k in range(14):
            u = -1.0 + 2.0 * k / 13.0
            sx = u * 0.45
            sy = -0.03 + y_off + 0.06 * (1.0 - u * u) * (1.0 if y_off > 0 else -1.0)
            r2 = (sx / 0.55) ** 2 + ((sy + 0.03) / 0.52) ** 2
            sz = 1.158 + 0.145 * max(0.0, 1.0 - r2)
            s_arc.append((sx, sy, sz))
        add_tube_along_path(bm_led, s_arc, 0.013, segs=5)
    objs.append(finalize_part("node_led_accents", bm_led, mats["led"], smooth=True, sharp_deg=50.0))

    # 5. Wide Domed Sapphire Solar Micro-Cap (role=3, Z=1.148..1.298 m)
    bm_pv = bmesh.new()
    n_ang_pv = 36
    r_steps = [0.25, 0.52, 0.78, 1.00]
    pv_rings = []
    for rf in r_steps:
        ring = []
        for k in range(n_ang_pv):
            a = math.tau * k / n_ang_pv
            px = 0.545 * rf * math.cos(a)
            py = -0.03 + 0.515 * rf * math.sin(a)
            pz = 1.148 + 0.150 * (1.0 - rf * rf)
            ring.append(bm_pv.verts.new((px, py, pz)))
        pv_rings.append(ring)
    pv_top = bm_pv.verts.new((0.0, -0.03, 1.298))
    for k in range(n_ang_pv):
        kn = (k + 1) % n_ang_pv
        bm_pv.faces.new((pv_top, pv_rings[0][k], pv_rings[0][kn]))
    for r0, r1 in zip(pv_rings, pv_rings[1:]):
        for k in range(n_ang_pv):
            kn = (k + 1) % n_ang_pv
            bm_pv.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    objs.append(finalize_part("node_solar_dome", bm_pv, mats["solar"], smooth=True, sharp_deg=50.0,
                              uv_scale=1.05, planar_uv=True))

    # 6. Angled Glowing Cyan Water-Droplet Telemetry Screen (role=20) + Beveled Bronze Bezel (Cleanly Proud!)
    bm_bez = bmesh.new()
    scr_c = M_bay @ Vector((0.0, -0.100, -0.045))
    add_box(bm_bez, scr_c, (0.64, 0.068, 0.46), rot=tilt_front, bevel=0.022, bevel_segs=2)
    for bx in (-0.98, 0.98):
        for by in (-0.98, 0.98):
            add_cylinder(bm_bez, (bx, by, 0.062), (bx, by, 0.095), 0.036, 0.032, segs=6)
    for hx in (-0.18, 0.18):
        add_cylinder(bm_bez, (hx, -0.990, 0.155), (hx, -0.968, 0.155), 0.016, 0.016, segs=8)
    objs.append(finalize_part("node_screen_bezel_bolts", bm_bez, mats["bronze"], smooth=True, sharp_deg=35.0))

    # Crisp [0,1]x[0,1] UV telemetry screen quad cleanly +4 mm proud of bezel front face!
    bm_scr = bmesh.new()
    M_scr = Matrix.Translation(scr_c) @ tilt_front
    hw_s, hh_s = 0.275, 0.192
    y_s = -0.038
    add_uv_quad(
        bm_scr,
        M_scr @ Vector((-hw_s, y_s, -hh_s)),
        M_scr @ Vector(( hw_s, y_s, -hh_s)),
        M_scr @ Vector(( hw_s, y_s,  hh_s)),
        M_scr @ Vector((-hw_s, y_s,  hh_s)),
    )
    # Rear pressure gauge cyan dial faces cleanly +5 mm proud of brass dial housings (y=1.073)
    for gx in (-0.24, 0.24):
        gc = Vector((gx, 1.073, 0.78))
        add_uv_quad(
            bm_scr,
            gc + Vector(( 0.052, 0.0, -0.052)),
            gc + Vector((-0.052, 0.0, -0.052)),
            gc + Vector((-0.052, 0.0,  0.052)),
            gc + Vector(( 0.052, 0.0,  0.052)),
        )
    objs.append(finalize_part("node_telemetry_screen", bm_scr, mats["screen_droplet"],
                              smooth=False, preserve_uv=True))

    # 7. Twin Heavy Concentric Brushed-Stainless & Champagne-Brass Manifold Pipe Couplings (X = +/-1.412 m)
    bm_steel = bmesh.new()
    bm_brass = bmesh.new()
    for side in (-1.0, 1.0):
        yc, zc = -0.04, 0.35
        # Dark-teal/brass inner bulkhead collar -> stepped champagne-brass locking collar -> stainless barrel!
        add_cylinder(bm_brass, (side * 0.85, yc, zc), (side * 0.96, yc, zc), 0.268, 0.258, segs=22)
        add_cylinder(bm_brass, (side * 0.96, yc, zc), (side * 1.09, yc, zc), 0.240, 0.232, segs=22)
        add_cylinder(bm_steel, (side * 1.09, yc, zc), (side * 1.15, yc, zc), 0.205, 0.185, segs=22)
        add_cylinder(bm_steel, (side * 1.15, yc, zc), (side * 1.385, yc, zc), 0.146, 0.146, segs=22)
        # End chamfered machined nozzle cap reaching exact +/-1.412 m
        add_cylinder(bm_steel, (side * 1.385, yc, zc), (side * 1.412, yc, zc), 0.146, 0.130, segs=22)
        # Raised circumferential machined clamp ribs on brass collar
        for rx in (0.91, 1.03):
            add_cylinder(bm_steel, (side * (rx - 0.012), yc, zc), (side * (rx + 0.012), yc, zc), 0.262, 0.262, segs=22)
        # Pipe support saddle resting solidly on concrete plinth
        add_box(bm_brass, (side * 0.98, yc, 0.115), (0.18, 0.32, 0.12), bevel=0.015, bevel_segs=1)

    # 8. Rear (+Y) Distribution Manifold: Twin Brushed-Stainless Riser Pipes, Brass Wheel Valves & Pressure Gauges
    for px in (-0.24, 0.24):
        # Vertical stainless feeder pipe rising from concrete plinth (Z=0.06..0.72) & turning into housing
        add_tube_along_path(
            bm_steel,
            [(px, 0.98, 0.062), (px, 0.98, 0.56), (px, 0.92, 0.62), (px, 0.76, 0.62)],
            0.044, segs=12,
        )
        # Bolted plinth floor flange + brass valve body
        add_cylinder(bm_brass, (px, 0.98, 0.062), (px, 0.98, 0.115), 0.095, 0.085, segs=12)
        add_cylinder(bm_brass, (px, 0.98, 0.30), (px, 0.98, 0.44), 0.068, 0.068, segs=12)
        # Champagne-brass valve handwheel protruding to Y = +1.155 m
        add_cylinder(bm_brass, (px, 1.03, 0.37), (px, 1.135, 0.37), 0.020, 0.020, segs=8)
        wheel_pts = [(px + 0.105 * math.cos(math.tau * k / 16), 1.140, 0.37 + 0.105 * math.sin(math.tau * k / 16))
                     for k in range(16)]
        add_tube_along_path(bm_brass, wheel_pts, 0.015, segs=6, closed_loop=True)
        for sa in (0.0, math.pi * 0.5):
            c, s = math.cos(sa), math.sin(sa)
            add_cylinder(bm_brass, (px - c * 0.10, 1.140, 0.37 - s * 0.10),
                         (px + c * 0.10, 1.140, 0.37 + s * 0.10), 0.010, 0.010, segs=6)
        # Pressure gauge stem + brass dial housing above elbow
        add_cylinder(bm_brass, (px, 0.98, 0.58), (px, 0.98, 0.72), 0.018, 0.018, segs=8)
        add_cylinder(bm_brass, (px, 0.94, 0.78), (px, 1.068, 0.78), 0.072, 0.072, segs=16)
    # Cross-header stainless manifold bar linking both risers
    add_cylinder(bm_steel, (-0.34, 0.98, 0.22), (0.34, 0.98, 0.22), 0.036, 0.036, segs=12)

    objs.append(finalize_part("node_manifold_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=40.0, uv_scale=1.0))
    objs.append(finalize_part("node_manifold_brass", bm_brass, mats["brass"], smooth=True, sharp_deg=38.0, uv_scale=1.0))
    return objs, []


# ===========================================================================
# 2. KIOSK  (4.80 x 4.63 x 3.21 m, kind=kiosk, 14 inst.)
# ===========================================================================
def build_kiosk(mats):
    """Inviting organic solarpunk street café pavilion/kiosk with curved ivory shell roof
    + sapphire solar PV crown (role=3), sculpted dark-teal piers with warm LED outlines,
    warm slatted-oak soffit & propped open slatted shutter awning with brass stay struts,
    curved transparent arch_glass side windows (role=28), slatted timber service counter,
    2 café bar stools, and furnished espresso/pastry back-bar inside."""
    objs = []

    # 1. Rounded-Rectangle Honed Stone Pavilion Platform Plinth (Z=0.000..0.110, X=[-2.39, +2.39], Y=[-2.30, +2.30])
    bm_plat = bmesh.new()
    plat_loop = add_rounded_rect_loop(0.0, 0.0, hx=2.39, hy=2.30, r=0.56, corner_segs=5)
    add_extruded_profile_loop(
        bm_plat, plat_loop,
        [(-0.12, 0.000), (0.00, 0.000), (0.00, 0.088), (-0.035, 0.110)],
        close_bottom=True, close_top=True,
    )
    objs.append(finalize_part("plinth_platform_paving", bm_plat, mats["paving"], smooth=True, sharp_deg=34.0, uv_scale=0.45))

    # 2. Sweeping Sculpted Ivory Ceramic Canopy Dome Roof (Z=2.05..3.165 m, X=[-2.36, +2.36], Y=[-2.16, +2.10])
    bm_shell = bmesh.new()
    n_ang = 40

    def roof_pt(rf, ang, surf="top", dz=0.0):
        # Asymmetric organic egg-dome sweeping higher and cantilevered forward over -Y counter!
        ca, sa = math.cos(ang), math.sin(ang)
        # Slightly wider across X (2.36 m), deep along Y (2.13 m)
        rx = 2.36 * (1.0 - 0.05 * sa)
        ry = 2.13
        lx = rx * rf * ca
        ly = -0.04 + ry * rf * sa
        # Pitch smoothly upward toward front (-Y) so rear eaves sit at ~2.22 m and front brow soars to 2.75 m, dome peak 3.16 m!
        slope_y = -0.24 * (ly / ry)
        dome = 0.68 * (1.0 - rf * rf) ** 0.85
        z_base = 2.48 + slope_y + dome
        if surf == "top":
            return Vector((lx, ly, z_base + dz))
        elif surf == "rim":
            return Vector((lx, ly, z_base - 0.11 + dz))
        else:
            # Concave wooden soffit cavity underside
            thick = 0.25 * (1.0 - 0.55 * rf * rf) + 0.09
            return Vector((lx, ly, z_base - thick + dz))

    r_top_vals = [0.36, 0.68, 0.90, 0.99]
    r_bot_vals = [0.97, 0.86, 0.62, 0.34]
    roof_rings = []
    for rf in r_top_vals:
        roof_rings.append([bm_shell.verts.new(roof_pt(rf, math.tau * k / n_ang, "top")) for k in range(n_ang)])
    roof_rings.append([bm_shell.verts.new(roof_pt(1.00, math.tau * k / n_ang, "top", -0.035)) for k in range(n_ang)])
    roof_rings.append([bm_shell.verts.new(roof_pt(1.00, math.tau * k / n_ang, "rim", -0.02)) for k in range(n_ang)])
    for rf in r_bot_vals:
        roof_rings.append([bm_shell.verts.new(roof_pt(rf, math.tau * k / n_ang, "bot")) for k in range(n_ang)])
    hub_t = bm_shell.verts.new(roof_pt(0.0, 0.0, "top"))
    hub_b = bm_shell.verts.new(roof_pt(0.0, 0.0, "bot"))
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        bm_shell.faces.new((hub_t, roof_rings[0][k], roof_rings[0][kn]))
        bm_shell.faces.new((hub_b, roof_rings[-1][kn], roof_rings[-1][k]))
    for r0, r1 in zip(roof_rings, roof_rings[1:]):
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_shell.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    # Four Sculpted Organic Hourglass Ceramic Structural Piers (Smooth 12-pt oval sections — ZERO boxy edges!)
    bm_teal = bmesh.new()
    bm_led = bmesh.new()

    def build_organic_pier(side_x, base_y, is_front=True):
        """Smooth sculpted teardrop-oval ceramic arch pier flaring gracefully into canopy eaves."""
        steps = 14
        n_p = 12
        rings = []
        teal_rings = []
        led_front, led_side = [], []
        for i in range(steps):
            t = i / (steps - 1)
            z = 0.10 + t * (2.36 if is_front else 2.08)
            # Dramatic sculptural hourglass waist around t=0.45, flaring wide at base and into roof soffit!
            flare_base = 0.68 * ((1.0 - t) ** 2.3)
            flare_top = (0.48 if is_front else 0.34) * (t ** 2.4)
            flare = 1.0 + flare_base + flare_top
            inward = (0.24 if is_front else 0.16) * math.sin(math.pi * t)
            cx = side_x * ((1.72 if is_front else 1.56) - inward)
            cy = base_y + (0.14 * math.sin(math.pi * t) if is_front else -0.08 * math.sin(math.pi * t))
            wx = (0.18 if is_front else 0.16) * flare
            wy = (0.26 if is_front else 0.22) * flare
            sec = []
            for k in range(n_p):
                a = math.tau * k / n_p
                ca, sa = math.cos(a), math.sin(a)
                # Slightly sculpted aerodynamic pinch toward inner opening
                px = cx + wx * ca
                py = cy + wy * sa
                sec.append(bm_shell.verts.new((px, py, z)))
            rings.append(sec)
            if is_front:
                # Iconic curved dark-teal inner arch cheek hugging the sculpted pier (matching kiosk-clean.png!)
                tx_mid = cx - side_x * (wx * 0.72)
                ty_span = wy * 0.66
                t_sec = []
                for k in range(8):
                    a = math.tau * k / 8
                    t_sec.append(bm_teal.verts.new((tx_mid + wx * 0.38 * math.cos(a),
                                                    cy + ty_span * math.sin(a), z)))
                teal_rings.append(t_sec)
                led_front.append((cx - side_x * (wx * 0.92), cy - wy * 0.56, z))
                led_side.append((cx + side_x * (wx * 0.85), cy - wy * 0.44, z))
        for r0, r1 in zip(rings, rings[1:]):
            for k in range(n_p):
                kn = (k + 1) % n_p
                bm_shell.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_shell.faces.new(list(reversed(rings[0])))
        bm_shell.faces.new(rings[-1])
        if is_front:
            for r0, r1 in zip(teal_rings, teal_rings[1:]):
                for k in range(8):
                    kn = (k + 1) % 8
                    bm_teal.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            bm_teal.faces.new(list(reversed(teal_rings[0])))
            bm_teal.faces.new(teal_rings[-1])
            add_tube_along_path(bm_led, led_front, 0.017, segs=6)
            add_tube_along_path(bm_led, led_side, 0.014, segs=6)

    build_organic_pier(-1.0, -0.74, is_front=True)
    build_organic_pier(+1.0, -0.74, is_front=True)
    build_organic_pier(-1.0, +1.18, is_front=False)
    build_organic_pier(+1.0, +1.18, is_front=False)

    # Smooth Curved Rear Ceramic Wall Shell cleanly tucked INSIDE roof eaves (+Y = +1.30..+1.58 m)
    n_rw = 20
    rw_bot_in, rw_bot_out, rw_top_in, rw_top_out = [], [], [], []
    for k in range(n_rw):
        u = -1.0 + 2.0 * k / (n_rw - 1)
        wx = u * 1.56
        arch_y = 1.38 + 0.16 * (1.0 - u * u)
        z_t = 2.24 + 0.08 * (1.0 - u * u)
        rw_bot_in.append(bm_shell.verts.new((wx, arch_y - 0.14, 0.10)))
        rw_bot_out.append(bm_shell.verts.new((wx, arch_y + 0.06, 0.10)))
        rw_top_in.append(bm_shell.verts.new((wx, arch_y - 0.14, z_t)))
        rw_top_out.append(bm_shell.verts.new((wx, arch_y + 0.06, z_t)))
    for k in range(n_rw - 1):
        bm_shell.faces.new((rw_bot_out[k], rw_top_out[k], rw_top_out[k + 1], rw_bot_out[k + 1]))
        bm_shell.faces.new((rw_bot_in[k + 1], rw_top_in[k + 1], rw_top_in[k], rw_bot_in[k]))
        bm_shell.faces.new((rw_top_in[k], rw_top_out[k], rw_top_out[k + 1], rw_top_in[k + 1]))
    objs.append(finalize_part("kiosk_ceramic_shell", bm_shell, mats["ceramic"], smooth=True, sharp_deg=48.0, uv_scale=0.45))

    # Rear recessed staff access door (role=21 service_panel) cleanly PROUD on outer rear wall (Y = +1.635 m!)
    bm_sdoor = bmesh.new()
    add_box(bm_teal, (0.0, 1.59, 1.08), (1.00, 0.10, 1.94), bevel=0.018, bevel_segs=1)
    add_box(bm_sdoor, (0.0, 1.635, 1.07), (0.86, 0.045, 1.84), bevel=0.014, bevel_segs=1)
    add_box(bm_sdoor, (0.31, 1.668, 1.02), (0.032, 0.028, 0.22), bevel=0.006, bevel_segs=1)
    # Rear dark-teal architectural waist band & louver detail
    for sx_p in (-0.98, 0.98):
        add_box(bm_teal, (sx_p, 1.50, 1.15), (0.52, 0.08, 0.10), bevel=0.012, bevel_segs=1)
    objs.append(finalize_part("kiosk_rear_service_door", bm_sdoor, mats["service_door"], smooth=True, sharp_deg=35.0, uv_scale=0.8))
    objs.append(finalize_part("kiosk_teal_reveals", bm_teal, mats["teal"], smooth=True, sharp_deg=46.0, uv_scale=0.7))

    # 3. Sweeping Double-Curved Sapphire Solar PV Roof Crown (role=3, Z=2.55..3.200 m)
    bm_pv = bmesh.new()
    bm_pv_frame = bmesh.new()
    pv_rings = []
    for rf in (0.28, 0.56, 0.80):
        pv_rings.append([bm_pv.verts.new(roof_pt(rf, math.tau * k / n_ang, "top", 0.028)) for k in range(n_ang)])
    pv_hub = bm_pv.verts.new(roof_pt(0.0, 0.0, "top", 0.032))
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        bm_pv.faces.new((pv_hub, pv_rings[0][k], pv_rings[0][kn]))
    for r0, r1 in zip(pv_rings, pv_rings[1:]):
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_pv.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    fi_t = [bm_pv_frame.verts.new(roof_pt(0.795, math.tau * k / n_ang, "top", 0.034)) for k in range(n_ang)]
    fo_t = [bm_pv_frame.verts.new(roof_pt(0.845, math.tau * k / n_ang, "top", 0.026)) for k in range(n_ang)]
    fo_b = [bm_pv_frame.verts.new(roof_pt(0.850, math.tau * k / n_ang, "top", -0.002)) for k in range(n_ang)]
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        bm_pv_frame.faces.new((fi_t[k], fo_t[k], fo_t[kn], fi_t[kn]))
        bm_pv_frame.faces.new((fo_t[k], fo_b[k], fo_b[kn], fo_t[kn]))
    objs.append(finalize_part("kiosk_roof_solar", bm_pv, mats["solar"], smooth=True, sharp_deg=48.0,
                              uv_scale=0.45, planar_uv=True))

    # 4. Warm Slatted-Cedar Concave Roof Soffit + Glowing Elliptical LED Cove Loop (role=6)
    bm_cedar = bmesh.new()
    sof_rings = []
    for rf in (0.32, 0.64, 0.86):
        sof_rings.append([bm_cedar.verts.new(roof_pt(rf, math.tau * k / n_ang, "bot", -0.010)) for k in range(n_ang)])
    sof_hub = bm_cedar.verts.new(roof_pt(0.0, 0.0, "bot", -0.010))
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        bm_cedar.faces.new((sof_hub, sof_rings[0][kn], sof_rings[0][k]))
    for r0, r1 in zip(sof_rings, sof_rings[1:]):
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_cedar.faces.new((r0[kn], r1[kn], r1[k], r0[k]))
    cove_pts = [roof_pt(0.865, math.tau * k / 36, "bot", -0.024) for k in range(36)]
    add_tube_along_path(bm_led, cove_pts, 0.020, segs=6, closed_loop=True)

    # 5. Propped-Open Tilted Slatted-Oak Service Awning Shutter (+18 deg DOWNWARD over counter!) + Brass Stay Struts
    bm_oak = bmesh.new()
    bm_brass = bmesh.new()
    bm_bronze = bmesh.new()
    awn_hinge = Vector((0.0, -0.76, 2.22))
    # Positive +18 deg around +X tilts local (0, -1, 0) downward (-Z) over the service counter just like kiosk-clean.png!
    awn_rot = Matrix.Rotation(math.radians(+18.0), 4, "X")
    awn_len_y = 1.08
    awn_w = 2.66
    add_box(bm_oak, awn_hinge + awn_rot @ Vector((0.0, -0.04, 0.0)), (awn_w, 0.065, 0.055), rot=awn_rot)
    add_box(bm_oak, awn_hinge + awn_rot @ Vector((0.0, -awn_len_y, 0.0)), (awn_w + 0.06, 0.075, 0.062), rot=awn_rot, bevel=0.012, bevel_segs=1)
    for sx in (-awn_w * 0.49, awn_w * 0.49):
        add_box(bm_oak, awn_hinge + awn_rot @ Vector((sx, -awn_len_y * 0.5, 0.0)), (0.065, awn_len_y, 0.055), rot=awn_rot)
    for i in range(11):
        fy = -0.10 - i * (awn_len_y - 0.18) / 10.0
        add_box(bm_cedar, awn_hinge + awn_rot @ Vector((0.0, fy, 0.0)), (awn_w - 0.10, 0.065, 0.022), rot=awn_rot, bevel=0.005, bevel_segs=1)
    # Twin champagne-brass angled telescoping stay struts propping open the slatted awning!
    for sx in (-1.28, 1.28):
        p_wall = Vector((sx * 1.05, -0.76, 1.56))
        p_awn = awn_hinge + awn_rot @ Vector((sx, -awn_len_y * 0.72, -0.025))
        add_cylinder(bm_brass, p_wall, p_awn, 0.018, 0.016, segs=8)
        add_cylinder(bm_brass, p_wall + Vector((0, -0.025, 0)), p_wall + Vector((0, 0.025, 0)), 0.036, 0.036, segs=8)
        add_cylinder(bm_brass, p_awn + Vector((0, -0.025, 0)), p_awn + Vector((0, 0.025, 0)), 0.030, 0.030, segs=8)

    # 6. U-Curved Vertical-Slatted Warm Timber Service Counter + Ceramic Countertop + Under-Glow LED
    bm_cnt_top = bmesh.new()
    # Curved U-shape centerline spanning sides (X=+/-1.44, Y=+0.40 -> -0.78) & front (X=[-1.38, +1.38], Y=-0.84)
    u_pts = []
    # Right side back -> front
    for t in np.linspace(0.0, 1.0, 5):
        u_pts.append((1.44, 0.45 - 1.05 * t))
    # Front-right corner curve
    for k in range(1, 5):
        a = -math.pi * 0.5 * k / 4.0
        u_pts.append((1.14 + 0.30 * math.cos(a), -0.60 + 0.30 * math.sin(a)))
    # Front straight bar
    for t in np.linspace(0.15, 0.85, 6):
        u_pts.append((1.14 - 2.28 * t, -0.90))
    # Front-left corner curve
    for k in range(1, 5):
        a = -math.pi * 0.5 - math.pi * 0.5 * k / 4.0
        u_pts.append((-1.14 + 0.30 * math.cos(a), -0.60 + 0.30 * math.sin(a)))
    # Left side front -> back
    for t in np.linspace(0.0, 1.0, 5):
        u_pts.append((-1.44, -0.60 + 1.05 * t))

    def sweep_u_wall(bm_target, z0, z1, thick_in, thick_out):
        n = len(u_pts)
        r_bi, r_bo, r_ti, r_to = [], [], [], []
        for i, (x, y) in enumerate(u_pts):
            p0 = Vector((u_pts[max(0, i - 1)][0], u_pts[max(0, i - 1)][1], 0.0))
            p1 = Vector((u_pts[min(n - 1, i + 1)][0], u_pts[min(n - 1, i + 1)][1], 0.0))
            tang = (p1 - p0).normalized()
            out_n = Vector((-tang.y, tang.x, 0.0))
            r_bi.append(bm_target.verts.new((x - out_n.x * thick_in, y - out_n.y * thick_in, z0)))
            r_bo.append(bm_target.verts.new((x + out_n.x * thick_out, y + out_n.y * thick_out, z0)))
            r_ti.append(bm_target.verts.new((x - out_n.x * thick_in, y - out_n.y * thick_in, z1)))
            r_to.append(bm_target.verts.new((x + out_n.x * thick_out, y + out_n.y * thick_out, z1)))
        for i in range(n - 1):
            bm_target.faces.new((r_bo[i], r_bo[i + 1], r_to[i + 1], r_to[i]))
            bm_target.faces.new((r_bi[i + 1], r_bi[i], r_ti[i], r_ti[i + 1]))
            bm_target.faces.new((r_to[i], r_to[i + 1], r_ti[i + 1], r_ti[i]))
            bm_target.faces.new((r_bi[i], r_bi[i + 1], r_bo[i + 1], r_bo[i]))
        bm_target.faces.new((r_bi[0], r_bo[0], r_to[0], r_ti[0]))
        bm_target.faces.new((r_bo[-1], r_bi[-1], r_ti[-1], r_to[-1]))

    # Slatted cedar counter body (Z=0.14..0.92), crisp vertical 3D fluted cedar slats, bronze kick plinth, ceramic countertop
    sweep_u_wall(bm_bronze, 0.10, 0.15, 0.36, 0.02)
    sweep_u_wall(bm_cedar, 0.15, 0.92, 0.42, 0.04)
    # 30 crisp vertical architectural cedar slat flutes along the front counter curve (echoing kiosk-clean.png!)
    for rx_s in np.linspace(-1.20, 1.20, 30):
        add_box(bm_oak, (float(rx_s), -0.952, 0.535), (0.036, 0.024, 0.74))
    sweep_u_wall(bm_cnt_top, 0.92, 0.985, 0.48, 0.16)
    # Recessed warm amber under-counter lip LED strip + kick-plate glow strip!
    led_bar_top = [(x, y - 0.075, 0.905) for x, y in u_pts[4:-4]]
    led_bar_bot = [(x, y - 0.055, 0.135) for x, y in u_pts[4:-4]]
    add_tube_along_path(bm_led, led_bar_top, 0.015, segs=5)
    add_tube_along_path(bm_led, led_bar_bot, 0.013, segs=5)
    objs.append(finalize_part("kiosk_countertop_ceramic", bm_cnt_top, mats["ceramic"], smooth=True, sharp_deg=34.0, uv_scale=0.65))

    # 7. Curved Transparent Side Display Windows (`arch_glass` role=28) + Bronze Mullions
    bm_glass = bmesh.new()
    for side in (-1.0, 1.0):
        # Curved side bay glazing spanning Y = -0.35..+1.10, Z = 0.98..2.18
        n_g = 10
        g_bot, g_top = [], []
        for k in range(n_g):
            t = k / (n_g - 1)
            gy = -0.32 + 1.38 * t
            gx = side * (1.46 + 0.10 * math.sin(math.pi * t))
            g_bot.append(bm_glass.verts.new((gx, gy, 0.985)))
            g_top.append(bm_glass.verts.new((gx, gy, 2.16)))
        for k in range(n_g - 1):
            if side > 0:
                bm_glass.faces.new((g_bot[k], g_bot[k + 1], g_top[k + 1], g_top[k]))
            else:
                bm_glass.faces.new((g_bot[k + 1], g_bot[k], g_top[k], g_top[k + 1]))
        # Slim bronze window framing posts & top/bottom sills
        add_box(bm_bronze, (side * 1.46, -0.34, 1.57), (0.045, 0.045, 1.18))
        add_box(bm_bronze, (side * 1.46,  1.08, 1.57), (0.045, 0.045, 1.18))
        add_box(bm_bronze, (side * 1.50,  0.37, 2.16), (0.05, 1.44, 0.045))
    # Narrow glazed side-cheeks flanking the wide open front service window
    for sx in (-1.34, 1.34):
        add_box(bm_bronze, (sx, -0.78, 1.60), (0.045, 0.045, 1.24))

    # 8. Two Stylish Café Bar Stools in front of counter (Y = -1.42, Z = 0.108..1.04 m)
    bm_cush = bmesh.new()
    for sx in (-0.46, 0.48):
        sy = -1.42
        # 4 slender tapered legs resting cleanly on stone platform Z=0.108
        leg_offs = [(-0.18, -0.17), (0.18, -0.17), (-0.17, 0.17), (0.17, 0.17)]
        for lx, ly in leg_offs:
            add_cylinder(bm_bronze, (sx + lx * 1.15, sy + ly * 1.15, 0.108),
                         (sx + lx * 0.92, sy + ly * 0.92, 0.72), 0.015, 0.014, segs=6)
        # Footrest cross-ring at Z=0.31
        for k in range(4):
            a0, a1 = leg_offs[k], leg_offs[(k + 1) % 4]
            add_cylinder(bm_bronze, (sx + a0[0] * 1.08, sy + a0[1] * 1.08, 0.31),
                         (sx + a1[0] * 1.08, sy + a1[1] * 1.08, 0.31), 0.011, 0.011, segs=6)
        # Rounded timber seat base + upholstered cushion pad (Z=0.72..0.78)
        add_box(bm_oak, (sx, sy, 0.735), (0.42, 0.38, 0.035), bevel=0.012, bevel_segs=1)
        add_box(bm_cush, (sx, sy + 0.01, 0.768), (0.39, 0.35, 0.042), bevel=0.016, bevel_segs=2)
        # Curved slatted low wooden backrest leaning subtly back (-Y away from counter)
        rot_bk = Matrix.Rotation(math.radians(-12.0), 4, "X")
        add_box(bm_oak, (sx, sy - 0.20, 0.955), (0.42, 0.036, 0.18), rot=rot_bk, bevel=0.014, bevel_segs=1)
        for bx in (-0.18, 0.18):
            add_cylinder(bm_oak, (sx + bx, sy - 0.17, 0.74), (sx + bx, sy - 0.21, 0.96), 0.014, 0.014, segs=6)
    objs.append(finalize_part("kiosk_stool_cushions", bm_cush, mats["cushion"], smooth=True, sharp_deg=45.0, uv_scale=1.2))

    # 9. Furnished Warmly-Lit Café Interior Back-Bar (Directly matching kiosk-clean.png!)
    # Oak interior back wall paneling + 3 glowing floating timber shelves + worktop counter
    add_box(bm_oak, (0.0, 1.24, 1.18), (2.74, 0.06, 2.16))
    add_box(bm_oak, (0.0, 0.96, 0.49), (2.68, 0.56, 0.78))  # Back lower cabinet
    bm_steel = bmesh.new()
    add_box(bm_steel, (0.0, 0.95, 0.895), (2.68, 0.58, 0.035), bevel=0.008, bevel_segs=1)  # Stainless worktop
    for sz in (1.36, 1.66, 1.94):
        add_box(bm_oak, (0.0, 1.07, sz), (2.56, 0.28, 0.032), bevel=0.006, bevel_segs=1)
        add_box(bm_led, (0.0, 1.18, sz - 0.022), (2.36, 0.020, 0.014))  # Warm under-shelf LED glow!

    # Dual-group brushed-stainless espresso machine (center-left back counter) + grinder!
    add_box(bm_steel, (-0.18, 0.92, 1.07), (0.52, 0.34, 0.32), bevel=0.018, bevel_segs=1)
    add_box(bm_bronze, (-0.18, 0.74, 1.06), (0.46, 0.04, 0.22), bevel=0.008, bevel_segs=1)
    for gx in (-0.30, -0.06):
        add_cylinder(bm_steel, (gx, 0.75, 1.07), (gx, 0.68, 1.07), 0.028, 0.024, segs=8)
    # Espresso grinder
    add_box(bm_bronze, (-0.70, 0.90, 1.03), (0.16, 0.20, 0.24), bevel=0.012, bevel_segs=1)
    add_cylinder(bm_glass, (-0.70, 0.90, 1.15), (-0.70, 0.90, 1.32), 0.045, 0.085, segs=10)

    # Curved `arch_glass` countertop pastry display vitrine on front-right counter (X=+0.66, Y=-0.74)
    vit_x, vit_y, vit_z = 0.64, -0.74, 0.985
    add_box(bm_steel, (vit_x, vit_y, vit_z + 0.025), (0.84, 0.42, 0.05), bevel=0.008, bevel_segs=1)
    add_box(bm_steel, (vit_x, vit_y + 0.03, vit_z + 0.20), (0.78, 0.30, 0.016))  # Mid pastry tray
    # Curved glass display hood (`arch_glass` role=28)
    v_prof = [(vit_y - 0.20, vit_z + 0.05), (vit_y - 0.20, vit_z + 0.22), (vit_y - 0.12, vit_z + 0.35),
              (vit_y + 0.02, vit_z + 0.40), (vit_y + 0.19, vit_z + 0.40), (vit_y + 0.19, vit_z + 0.05)]
    for i in range(len(v_prof) - 1):
        y0, z0 = v_prof[i]
        y1, z1 = v_prof[i + 1]
        v00 = bm_glass.verts.new((vit_x - 0.41, y0, z0))
        v10 = bm_glass.verts.new((vit_x + 0.41, y0, z0))
        v11 = bm_glass.verts.new((vit_x + 0.41, y1, z1))
        v01 = bm_glass.verts.new((vit_x - 0.41, y1, z1))
        bm_glass.faces.new((v00, v10, v11, v01))
    # Golden pastries & jars (`b2b_pastry`) inside vitrine and on warm shelves!
    bm_pastry = bmesh.new()
    for px in (-0.24, 0.0, 0.24):
        add_box(bm_pastry, (vit_x + px, vit_y - 0.02, vit_z + 0.085), (0.14, 0.10, 0.065), bevel=0.024, bevel_segs=1)
        add_box(bm_pastry, (vit_x + px, vit_y + 0.02, vit_z + 0.245), (0.13, 0.10, 0.065), bevel=0.024, bevel_segs=1)
    # Ceramic jars, stacked cups & kraft packs on back shelves
    bm_cups = bmesh.new()
    for ix, sx_j in enumerate((-0.92, -0.72, -0.52, 0.56, 0.78, 0.98)):
        add_cylinder(bm_pastry if ix < 3 else bm_cups, (sx_j, 1.05, 1.38), (sx_j, 1.05, 1.54), 0.055, 0.052, segs=10)
    for sx_c in (-0.32, -0.20, -0.08, 0.04, 0.62, 0.76, 0.90):
        add_cylinder(bm_cups, (sx_c, 1.04, 1.68), (sx_c, 1.04, 1.78), 0.042, 0.046, segs=8)
    # Ceramic vase with graceful botanical green sprig on front-left counter (matching kiosk-clean.png!)
    add_cylinder(bm_cups, (-1.04, -0.74, 0.985), (-1.04, -0.74, 1.18), 0.062, 0.082, segs=12)
    add_cylinder(bm_cups, (-1.04, -0.74, 1.18), (-1.04, -0.74, 1.24), 0.082, 0.048, segs=12)
    bm_sprig = bmesh.new()
    add_grass_tuft(bm_sprig, (-1.04, -0.74, 1.22), radius=0.22, height=0.34, blades=9, yaw=0.4, lean=0.62)

    objs.append(finalize_part("kiosk_cedar_soffit_counter", bm_cedar, mats["cedar"], smooth=True, sharp_deg=38.0, uv_scale=0.85))
    objs.append(finalize_part("kiosk_oak_millwork", bm_oak, mats["oak"], smooth=True, sharp_deg=36.0, uv_scale=0.75))
    objs.append(finalize_part("kiosk_pv_frame_steel", bm_pv_frame, mats["steel"], smooth=True, sharp_deg=36.0, uv_scale=0.8))
    objs.append(finalize_part("kiosk_espresso_steel", bm_steel, mats["steel"], smooth=True, sharp_deg=36.0, uv_scale=1.0))
    objs.append(finalize_part("kiosk_brass_struts", bm_brass, mats["brass"], smooth=True, sharp_deg=38.0, detail=2))
    objs.append(finalize_part("kiosk_bronze_frames", bm_bronze, mats["bronze"], smooth=True, sharp_deg=36.0, uv_scale=0.9))
    objs.append(finalize_part("kiosk_led_coves", bm_led, mats["led"], smooth=True, sharp_deg=50.0))
    objs.append(finalize_part("kiosk_glazing", bm_glass, mats["glass"], smooth=True, sharp_deg=50.0, uv_scale=0.8))
    objs.append(finalize_part("kiosk_pastries_jars", bm_pastry, mats["pastry"], smooth=True, sharp_deg=45.0, detail=2))
    objs.append(finalize_part("kiosk_cups_vase", bm_cups, mats["ceramic_warm"], smooth=True, sharp_deg=45.0, detail=2))
    objs.append(finalize_part("kiosk_counter_plant", bm_sprig, mats["leaf"], smooth=True, sharp_deg=55.0, detail=2))
    return objs, []


# ===========================================================================
# 3. WAYFINDING_LEAF  (0.92 x 0.71 x 2.40 m, kind=wayfinding, 12 inst.)
# ===========================================================================
def build_wayfinding_leaf(mats):
    """Graceful slender S-curved leaf-blade ceramic/teal totem matching `wayfinding_leaf-clean.png`:
    slender sculpted waist, arching overhanging leaf tip, carved warm-oak teardrop bezel,
    unobstructed glowing cyan transit map screen (role=20), warm-amber arching brow LED
    ribbon (role=6), and contoured upper sapphire solar accent (role=3)."""
    objs = []

    # Legacy bounds: X=[-0.458, +0.458] (0.915 m), Y=[-0.355, +0.355] (0.709 m), Z=[0.000, 2.400]
    # Slender blade body (~0.38 m wide) sweeping across an iconic S-curve so total span hits 0.90 x 0.70 x 2.40 m cleanly!
    n_z = 40
    n_sec = 28

    def spine_params(t):
        """Return (cx, cy, rx, ry, twist_rad, cup_depth) along height fraction t in [0, 1]."""
        # Graceful slender S-hook: grounded at (-0.05, +0.05), bows left at hood (t=0.62), hooks cleanly right+forward to Z=2.40!
        cx = -0.05 - 0.20 * math.sin(math.pi * (t ** 0.95)) + 0.44 * (t ** 2.65)
        cy = 0.05 + 0.11 * math.sin(math.pi * t * 1.10) - 0.30 * (t ** 2.25)
        # Sculpted hourglass blade: 0.25 base -> slender 0.16 waist -> graceful 0.25 map hood -> slender pointed tip!
        rx = (0.245 * ((1.0 - t) ** 1.65)
              + 0.240 * (math.sin(math.pi * min(1.0, max(0.0, (t - 0.22) / 0.78))) ** 0.90)
              + 0.016)
        if t > 0.86:
            tip_f = (t - 0.86) / 0.14
            rx *= (1.0 - 0.66 * (tip_f ** 1.4))
        ry = (0.220 * ((1.0 - t) ** 1.65)
              + 0.185 * (math.sin(math.pi * min(1.0, max(0.0, (t - 0.18) / 0.82))) ** 0.95)
              + 0.014)
        if t > 0.86:
            tip_f = (t - 0.86) / 0.14
            ry *= (1.0 - 0.66 * (tip_f ** 1.4))
        twist = math.radians(-8.0 * math.sin(math.pi * t))
        cup = 0.042 * (math.sin(math.pi * max(0.0, min(1.0, (t - 0.35) / 0.50))) ** 1.2)
        return cx, cy, rx, ry, twist, cup

    # 1. Grounded Dark-Bronze Shadow Plinth Ring at exact Z=0.000..0.026 m
    bm_bronze = bmesh.new()
    cx0, cy0, rx0, ry0, _, _ = spine_params(0.0)
    base_pts = [(cx0 + (rx0 + 0.016) * math.cos(math.tau * k / 28),
                 cy0 + (ry0 + 0.016) * math.sin(math.tau * k / 28)) for k in range(28)]
    add_extruded_profile_loop(bm_bronze, base_pts, [(-0.04, 0.000), (0.00, 0.000), (0.00, 0.026)],
                              close_bottom=True, close_top=True)

    # 2. Monolithic Slender S-Curved Ivory Ceramic Leaf Shell (Z=0.018..2.400 m)
    bm_cer = bmesh.new()
    cer_rings = []
    for i in range(n_z):
        t = i / (n_z - 1)
        z = 0.018 + t * (2.400 - 0.018)
        cx, cy, rx, ry, tw, cup = spine_params(t)
        ct, st = math.cos(tw), math.sin(tw)
        ring = []
        for k in range(n_sec):
            a = math.tau * k / n_sec
            ca, sa = math.cos(a), math.sin(a)
            pocket = cup * (max(0.0, -sa) ** 1.6)
            lx = rx * ca
            ly = ry * sa + pocket
            if sa > 0.2:
                ly += 0.035 * (sa ** 2.0) * math.sin(math.pi * t)
            px = cx + lx * ct - ly * st
            py = cy + lx * st + ly * ct
            ring.append(bm_cer.verts.new((px, py, z)))
        cer_rings.append(ring)
    for r0, r1 in zip(cer_rings, cer_rings[1:]):
        for k in range(n_sec):
            kn = (k + 1) % n_sec
            bm_cer.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm_cer.faces.new(list(reversed(cer_rings[0])))
    bm_cer.faces.new(cer_rings[-1])

    # Fit gently inside legacy [0.915, 0.709, 2.400] while preserving slender proportions!
    xs = [v.co.x for v in bm_cer.verts]
    ys = [v.co.y for v in bm_cer.verts]
    cur_w, cur_d = max(xs) - min(xs), max(ys) - min(ys)
    sx_fit = 0.895 / max(cur_w, 0.1)
    sy_fit = 0.630 / max(cur_d, 0.1)
    cx_m = 0.5 * (max(xs) + min(xs))
    cy_m = 0.5 * (max(ys) + min(ys))
    for v in bm_cer.verts:
        v.co.x = (v.co.x - cx_m) * sx_fit
        v.co.y = (v.co.y - cy_m) * sy_fit
    for v in bm_bronze.verts:
        v.co.x = (v.co.x - cx_m) * sx_fit
        v.co.y = (v.co.y - cy_m) * sy_fit

    def to_fitted(px, py):
        return (px - cx_m) * sx_fit, (py - cy_m) * sy_fit

    def front_surface_pt(t, ang_rel=0.0, proud=0.0):
        """Exact point on the front (-Y) concave leaf surface at height fraction t."""
        z = 0.018 + t * (2.400 - 0.018)
        cx, cy, rx, ry, tw, cup = spine_params(t)
        ct, st = math.cos(tw), math.sin(tw)
        a = -math.pi * 0.5 + ang_rel
        ca, sa = math.cos(a), math.sin(a)
        pocket = cup * (max(0.0, -sa) ** 1.6)
        lx = rx * ca
        ly = ry * sa + pocket - proud
        px, py = to_fitted(cx + lx * ct - ly * st, cy + lx * st + ly * ct)
        return Vector((px, py, z))

    objs.append(finalize_part("leaf_ceramic_shell", bm_cer, mats["ceramic"], smooth=True, sharp_deg=48.0, uv_scale=0.8))

    # 3. Sculpted Anodized Dark-Teal Concave Inner Leaf Liner (Clean beveled solid proud ribbon — ZERO sawtooth!)
    bm_teal = bmesh.new()
    t_slices = np.linspace(0.05, 0.91, 32)
    teal_rows = []
    # Cross-section across width u in [-1, 1]: outer edges tuck -16 mm INSIDE ceramic shell, inner face sits +12 mm PROUD!
    u_prof = [(-1.00, -0.016), (-0.82, 0.010), (-0.42, 0.014), (0.00, 0.015), (0.42, 0.014), (0.82, 0.010), (1.00, -0.016)]
    for t in t_slices:
        # Smooth organic width envelope (narrower at waist, generously wide at map hood, tapering smoothly to tip!)
        ang_w = 0.24 + 0.11 * math.sin(math.pi * max(0.0, min(1.0, (float(t) - 0.22) / 0.72)))
        end_fade = math.sin(math.pi * max(0.0, min(1.0, (float(t) - 0.04) / 0.88))) ** 0.35
        row = []
        for u, pr in u_prof:
            proud = pr * end_fade if pr > 0 else pr
            p = front_surface_pt(float(t), ang_rel=u * math.pi * ang_w * end_fade, proud=proud)
            row.append(bm_teal.verts.new(p))
        teal_rows.append(row)
    for r0, r1 in zip(teal_rows, teal_rows[1:]):
        for j in range(len(r0) - 1):
            bm_teal.faces.new((r0[j], r0[j + 1], r1[j + 1], r1[j]))
    # Rear subtle dark-teal accent flute (similarly cleanly tucked at edges — zero coplanar seams!)
    rear_rows = []
    for t in np.linspace(0.10, 0.72, 16):
        z = 0.018 + float(t) * (2.400 - 0.018)
        cx, cy, rx, ry, tw, _ = spine_params(float(t))
        ct, st = math.cos(tw), math.sin(tw)
        row = []
        for u, pr in ((-1.0, -0.012), (-0.55, 0.010), (0.0, 0.014), (0.55, 0.010), (1.0, -0.012)):
            a = math.pi * 0.5 + u * 0.42
            lx = rx * 0.54 * math.cos(a)
            ly = ry * 1.00 * math.sin(a) + 0.035 * math.sin(math.pi * float(t)) + pr
            px, py = to_fitted(cx + lx * ct - ly * st, cy + lx * st + ly * ct)
            row.append(bm_teal.verts.new((px, py, z)))
        rear_rows.append(row)
    for r0, r1 in zip(rear_rows, rear_rows[1:]):
        for j in range(len(r0) - 1):
            bm_teal.faces.new((r0[j + 1], r0[j], r1[j], r1[j + 1]))
    objs.append(finalize_part("leaf_teal_liner", bm_teal, mats["teal"], smooth=True, sharp_deg=48.0, uv_scale=1.0))

    # 4. Warm Honey-Oak Sculpted Inlay Frame + UNOBSTRUCTED Glowing Transit Map Screen (role=20, Z=1.24..1.78 m)
    bm_oak = bmesh.new()
    bm_led = bmesh.new()
    bm_scr = bmesh.new()

    # Center snugly inside the broad mid-upper teal belly (t=0.50..0.72) so 100% of frame stays cleanly inside silhouette!
    p_bot = front_surface_pt(0.49, -0.04, proud=0.036)
    p_mid = front_surface_pt(0.605, -0.04, proud=0.042)
    p_top = front_surface_pt(0.72, -0.04, proud=0.036)
    up_ax = (p_top - p_bot).normalized()
    right_ax = Vector((1.0, 0.0, 0.0))
    out_ax = right_ax.cross(up_ax).normalized()
    if out_ax.y > 0:
        out_ax = -out_ax
    right_ax = up_ax.cross(out_ax).normalized()
    if right_ax.x < 0:
        right_ax = -right_ax
    scr_c = Vector((p_mid.x, min(p_bot.y, p_mid.y, p_top.y) - 0.022, p_mid.z))
    R_scr = Matrix((
        (right_ax.x, -out_ax.x, up_ax.x, 0.0),
        (right_ax.y, -out_ax.y, up_ax.y, 0.0),
        (right_ax.z, -out_ax.z, up_ax.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    M_scr = Matrix.Translation(scr_c) @ R_scr

    # Carved warm-oak bezel housing nestled snugly inside the leaf hood
    add_box(bm_oak, M_scr @ Vector((0.0, 0.026, 0.0)), (0.285, 0.072, 0.505), rot=R_scr, bevel=0.026, bevel_segs=2)
    # Matching warm-oak sculpted dorsal spine inlay along the back (+Y) of the totem!
    oak_back_pts = []
    for t in np.linspace(0.24, 0.78, 12):
        z = 0.018 + float(t) * (2.400 - 0.018)
        cx, cy, rx, ry, tw, _ = spine_params(float(t))
        ct, st = math.cos(tw), math.sin(tw)
        ly = ry * 1.03 + 0.042 * math.sin(math.pi * float(t))
        px, py = to_fitted(cx - ly * st, cy + ly * ct)
        oak_back_pts.append((px, py, z))
    add_tube_along_path(bm_oak, oak_back_pts, 0.026, segs=6)
    objs.append(finalize_part("leaf_oak_inlay", bm_oak, mats["oak"], smooth=True, sharp_deg=38.0, uv_scale=1.1))

    # Glowing amber perimeter ring framing the map display + sweeping iconic upper brow LED arc (role=6)!
    map_hw, map_hh = 0.112, 0.210
    ring_pts = [
        M_scr @ Vector((-map_hw - 0.008, -0.014, -map_hh - 0.008)),
        M_scr @ Vector(( map_hw + 0.008, -0.014, -map_hh - 0.008)),
        M_scr @ Vector(( map_hw + 0.008, -0.014,  map_hh + 0.008)),
        M_scr @ Vector((-map_hw - 0.008, -0.014,  map_hh + 0.008)),
    ]
    add_tube_along_path(bm_led, ring_pts, 0.010, segs=6, closed_loop=True)

    # Sweeping curved warm-amber brow LED arc gleaming cleanly PROUD under the overarching leaf lip (Z=1.42..2.22 m)!
    brow_pts = []
    for k in range(20):
        u = k / 19.0
        t = 0.56 + 0.35 * u
        ang_rel = -math.pi * (0.34 - 0.36 * u)
        brow_pts.append(front_surface_pt(t, ang_rel=ang_rel, proud=0.024))
    add_tube_along_path(bm_led, brow_pts, 0.015, segs=6)
    objs.append(finalize_part("leaf_led_accents", bm_led, mats["led"], smooth=True, sharp_deg=50.0))

    # Crisp [0,1]x[0,1] UV glowing transit map quad cleanly proud of oak bezel (ZERO clipping!)
    add_uv_quad(
        bm_scr,
        M_scr @ Vector((-map_hw, -0.016, -map_hh)),
        M_scr @ Vector(( map_hw, -0.016, -map_hh)),
        M_scr @ Vector(( map_hw, -0.016,  map_hh)),
        M_scr @ Vector((-map_hw, -0.016,  map_hh)),
    )
    objs.append(finalize_part("leaf_transit_map_screen", bm_scr, mats["screen_map"],
                              smooth=False, preserve_uv=True))

    # 5. Subtle Contoured Top Sapphire Solar PV Crest Strip (role=3) along sunlit dorsal crown (Z=1.78..2.32 m)
    bm_pv = bmesh.new()
    pv_rows = []
    for k in range(12):
        t = 0.72 + 0.24 * k / 11.0
        z = 0.018 + t * (2.400 - 0.018)
        cx, cy, rx, ry, tw, _ = spine_params(t)
        ct, st = math.cos(tw), math.sin(tw)
        row = []
        for j in range(5):
            a = math.pi * 0.5 + (-1.0 + 2.0 * j / 4.0) * 0.62
            lx = rx * 0.82 * math.cos(a)
            ly = ry * 1.05 * math.sin(a) + 0.045 * math.sin(math.pi * t) + 0.012
            px, py = to_fitted(cx + lx * ct - ly * st, cy + lx * st + ly * ct)
            row.append(bm_pv.verts.new((px, py, z + 0.008)))
        pv_rows.append(row)
    for r0, r1 in zip(pv_rows, pv_rows[1:]):
        for j in range(len(r0) - 1):
            bm_pv.faces.new((r0[j + 1], r0[j], r1[j], r1[j + 1]))
    objs.append(finalize_part("leaf_solar_crest", bm_pv, mats["solar"], smooth=True, sharp_deg=50.0,
                              uv_scale=1.35, planar_uv=True))
    objs.append(finalize_part("leaf_plinth_ring", bm_bronze, mats["bronze"], smooth=True, sharp_deg=35.0))
    return objs, []


# ===========================================================================
# 4. RAIN_GARDEN_LONG  (5.78 x 1.07 x 0.89 m, kind=planter, 8 inst.)
# ===========================================================================
def build_rain_garden_long(mats):
    """Elongated sinuous monolithic ceramic bio-retention swale (visual sibling to
    `rain_garden` in Lot B1!) with recessed dark-teal & continuous amber LED inlays,
    crystal-clear transparent `arch_water` channel (role=29), dark wet `gravel_floor`
    streambed, sculpted river boulders & cobbles, raised `farm_soil` planting ends &
    wetland berms, delicate arching sedge reeds, and 16 lush Exolune 3D wetland props."""
    objs = []

    # Legacy bounds: X=[-2.889, +2.887] (5.776 m), Y=[-0.532, +0.542] (1.074 m), Z=[0.000, 0.894]
    half_len = 2.880

    def center_y(x):
        u = max(-1.0, min(1.0, x / half_len))
        # Subtle graceful organic S-inflection keeping total Y strictly inside [-0.530, +0.530]
        return -0.036 * math.sin(math.pi * u)

    def half_w(x):
        u = max(-1.0, min(1.0, x / half_len))
        return 0.462 + 0.008 * math.cos(math.pi * u)

    def rim_z(x):
        u = max(-1.0, min(1.0, x / half_len))
        # Higher rounded ceramic shoulders at ends (0.37 m), sweeping gracefully down to 0.305 m along central channel!
        return 0.305 + 0.068 * (u * u) ** 1.2

    # Build smooth CCW perimeter loop with semi-circular ends
    n_side = 32
    n_end = 10
    r_end = 0.455
    xs_fwd = np.linspace(-half_len + r_end, half_len - r_end, n_side)
    loop_pts = []
    for x in xs_fwd:
        loop_pts.append((float(x), center_y(x) - half_w(x)))
    xr_c, yr_c, rr = half_len - r_end, center_y(half_len - r_end), half_w(half_len - r_end)
    for k in range(1, n_end):
        a = -math.pi * 0.5 + math.pi * k / n_end
        loop_pts.append((xr_c + rr * math.cos(a), yr_c + rr * math.sin(a)))
    for x in reversed(xs_fwd):
        loop_pts.append((float(x), center_y(x) + half_w(x)))
    xl_c, yl_c, rl = -half_len + r_end, center_y(-half_len + r_end), half_w(-half_len + r_end)
    for k in range(1, n_end):
        a = math.pi * 0.5 + math.pi * k / n_end
        loop_pts.append((xl_c + rl * math.cos(a), yl_c + rl * math.sin(a)))

    # 1. Monolithic Ivory Ceramic Basin Shell (exact z_min = 0.000, smooth rounded coping!)
    bm_basin = bmesh.new()
    n = len(loop_pts)
    normals = []
    for i in range(n):
        p0 = Vector((loop_pts[(i - 1) % n][0], loop_pts[(i - 1) % n][1], 0.0))
        p1 = Vector((loop_pts[i][0], loop_pts[i][1], 0.0))
        p2 = Vector((loop_pts[(i + 1) % n][0], loop_pts[(i + 1) % n][1], 0.0))
        t1 = (p1 - p0).normalized()
        t2 = (p2 - p1).normalized()
        n1, n2 = Vector((t1.y, -t1.x, 0.0)), Vector((t2.y, -t2.x, 0.0))
        nm = (n1 + n2).normalized()
        nm /= max(0.6, nm.dot(n1))
        normals.append(nm)

    prof_spec = [
        (-0.12, 0.000, 0.0),
        ( 0.00, 0.000, 0.0),
        ( 0.00, -0.035, 1.0),
        (-0.025, 0.000, 1.0),
        (-0.095, 0.000, 1.0),
        (-0.120, -0.035, 1.0),
        (-0.120, 0.105, 0.0),
    ]
    rings = []
    for dn, z_off, use_rim in prof_spec:
        ring = []
        for i, (x, y) in enumerate(loop_pts):
            nm = normals[i]
            z = (rim_z(x) + z_off) if use_rim > 0.5 else z_off
            ring.append(bm_basin.verts.new((x + nm.x * dn, y + nm.y * dn, z)))
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(n):
            inext = (i + 1) % n
            bm_basin.faces.new((r0[i], r0[inext], r1[inext], r1[i]))
    bm_basin.faces.new(list(reversed(rings[0])))
    bm_basin.faces.new(rings[-1])
    objs.append(finalize_part("rainlong_basin_ceramic", bm_basin, mats["ceramic"], smooth=True, sharp_deg=42.0, uv_scale=0.55))

    # 2. Sleek Conforming Dark-Teal Side Fascia Inlays + Continuous Warm-Amber LED Bars (-Y & +Y)
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    for side in (-1.0, 1.0):
        n_f = 24
        xs_f = np.linspace(-2.08, 2.08, n_f)
        outer_top, outer_bot, inner_top, inner_bot = [], [], [], []
        led_pts = []
        for k, fx in enumerate(xs_f):
            u = -1.0 + 2.0 * k / (n_f - 1)
            eps = 0.03
            y0 = center_y(fx - eps) + side * half_w(fx - eps)
            y1 = center_y(fx + eps) + side * half_w(fx + eps)
            tang = Vector((2 * eps, y1 - y0, 0.0)).normalized()
            out_n = Vector((tang.y, -tang.x, 0.0)) if side < 0 else Vector((-tang.y, tang.x, 0.0))
            base_p = Vector((float(fx), center_y(fx) + side * half_w(fx), 0.0))
            h_top = 0.045 + 0.195 * (1.0 - (u * u) ** 1.15 * 0.90)
            h_bot = 0.022
            outer_top.append(bm_teal.verts.new(base_p + out_n * 0.014 + Vector((0, 0, h_top))))
            outer_bot.append(bm_teal.verts.new(base_p + out_n * 0.014 + Vector((0, 0, h_bot))))
            inner_top.append(bm_teal.verts.new(base_p - out_n * 0.010 + Vector((0, 0, h_top))))
            inner_bot.append(bm_teal.verts.new(base_p - out_n * 0.010 + Vector((0, 0, h_bot))))
            if abs(u) <= 0.88:
                led_pts.append(base_p + out_n * 0.022 + Vector((0, 0, 0.140 + 0.035 * math.cos(math.pi * u * 0.55))))
        for k in range(n_f - 1):
            if side < 0:
                bm_teal.faces.new((outer_bot[k], outer_bot[k + 1], outer_top[k + 1], outer_top[k]))
                bm_teal.faces.new((outer_top[k], outer_top[k + 1], inner_top[k + 1], inner_top[k]))
            else:
                bm_teal.faces.new((outer_bot[k + 1], outer_bot[k], outer_top[k], outer_top[k + 1]))
                bm_teal.faces.new((outer_top[k + 1], outer_top[k], inner_top[k], inner_top[k + 1]))
        add_tube_along_path(bm_led, led_pts, 0.012, segs=6)
    objs.append(finalize_part("rainlong_teal_inlays", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.8))
    objs.append(finalize_part("rainlong_led_bars", bm_led, mats["led"], smooth=True, sharp_deg=50.0))

    # 3. Contoured Interior Bed (Raised Wetland Farm-Soil Ends & Back Bank + Depressed Front/Center Stream Channel)
    bm_soil = bmesh.new()
    nx, ny = 36, 9
    grid = []
    for ix in range(nx):
        u = -1.0 + 2.0 * ix / (nx - 1)
        px = u * (half_len - 0.13)
        cy = center_y(px)
        end_taper = math.sqrt(max(0.08, 1.0 - max(0.0, (abs(px) - (half_len - 0.48)) / 0.38) ** 2))
        hw = max(0.08, (half_w(px) - 0.105) * end_taper)
        row = []
        for iy in range(ny):
            v = -1.0 + 2.0 * iy / (ny - 1)
            py = cy + v * hw
            # Ends (|px| > 1.85) rise to lush soil berms (0.31 m); along center, +Y bank rises to 0.29 m while -Y/center channel dips to 0.13 m!
            end_rise = 0.0 if abs(px) < 1.80 else min(1.0, (abs(px) - 1.80) / 0.42)
            end_rise = end_rise * end_rise * (3.0 - 2.0 * end_rise)
            bank_rise = max(0.0, (v - 0.12) / 0.88) ** 1.3 * (0.72 + 0.28 * math.sin(px * 2.1 + 0.6))
            soil_h = max(end_rise, bank_rise * 0.85)
            z_bed = 0.135 + 0.175 * soil_h + 0.028 * (1.0 - v * v) * end_rise
            row.append(bm_soil.verts.new((px, py, z_bed)))
        grid.append(row)
    for ix in range(nx - 1):
        for iy in range(ny - 1):
            bm_soil.faces.new((grid[ix][iy], grid[ix + 1][iy], grid[ix + 1][iy + 1], grid[ix][iy + 1]))
    objs.append(finalize_part("rainlong_soil_berms", bm_soil, mats["soil"], smooth=True, sharp_deg=50.0, uv_scale=1.1))

    # 4. Dark Wet Gravel Streambed (`gravel_floor`) + Crystal-Clear Transparent `arch_water` Channel (role=29, Z=0.238 m)
    bm_pbed = bmesh.new()
    bm_water = bmesh.new()
    wx_vals = np.linspace(-2.12, 2.12, 26)
    wy_n = 7
    wgrid, pgrid = [], []
    for wx in wx_vals:
        cy = center_y(float(wx))
        hw = half_w(float(wx)) - 0.11
        wrow, prow = [], []
        for j in range(wy_n):
            v = -1.0 + 2.0 * j / (wy_n - 1)
            # Channel favors front/center (v in [-1.0, +0.62]) tucked cleanly below the back planting bank!
            py = cy + (-0.98 + 1.56 * (j / (wy_n - 1))) * hw
            wrow.append(bm_water.verts.new((float(wx), py, 0.238)))
            prow.append(bm_pbed.verts.new((float(wx), py, 0.145 + 0.025 * (v * v))))
        wgrid.append(wrow)
        pgrid.append(prow)
    for i in range(len(wx_vals) - 1):
        for j in range(wy_n - 1):
            bm_water.faces.new((wgrid[i][j], wgrid[i + 1][j], wgrid[i + 1][j + 1], wgrid[i][j + 1]))
            bm_pbed.faces.new((pgrid[i][j], pgrid[i + 1][j], pgrid[i + 1][j + 1], pgrid[i][j + 1]))
    objs.append(finalize_part("rainlong_gravel_bed", bm_pbed, mats["pebble_bed"], smooth=True, sharp_deg=50.0, uv_scale=1.2))
    objs.append(finalize_part("rainlong_water_channel", bm_water, mats["water"], smooth=True, sharp_deg=60.0,
                              uv_scale=1.0, planar_uv=True))

    # 5. Sculpted Organic River Boulders & Wet Stream Cobbles (`rustic_stone_wall_02`)
    bm_stone = bmesh.new()
    boulders = [
        (-1.68, center_y(-1.68) + 0.04, 0.255, (0.20, 0.16, 0.13), 21),
        (-0.88, center_y(-0.88) + 0.08, 0.245, (0.19, 0.15, 0.12), 22),
        (-0.14, center_y(-0.14) - 0.10, 0.235, (0.17, 0.13, 0.11), 23),
        ( 0.56, center_y( 0.56) + 0.07, 0.250, (0.20, 0.15, 0.13), 24),
        ( 1.24, center_y( 1.24) - 0.08, 0.240, (0.18, 0.14, 0.11), 25),
        ( 1.82, center_y( 1.82) + 0.05, 0.255, (0.17, 0.14, 0.12), 26),
    ]
    for bx, by, bz, rads, sd in boulders:
        add_organic_boulder(bm_stone, (bx, by, bz), rads, seed=sd, subdivs=2)
    rng = random.Random(808)
    for k in range(30):
        cx = rng.uniform(-2.02, 2.02)
        cy = center_y(cx) + rng.uniform(-0.30, 0.16)
        cz = 0.15 + rng.uniform(0.0, 0.065)
        r = rng.uniform(0.045, 0.082)
        add_organic_boulder(bm_stone, (cx, cy, cz), (r * 1.25, r * 0.90, r * 0.52), seed=200 + k, subdivs=1)
    objs.append(finalize_part("rainlong_river_boulders", bm_stone, mats["stone"], smooth=True, sharp_deg=48.0, uv_scale=1.4))

    # 6. Organic Moss Cushions & Graceful Arching Wetland Sedge Reeds (reaching Z = 0.890 m!)
    bm_moss = bmesh.new()
    bm_leaf = bmesh.new()
    bm_bright = bmesh.new()
    moss_spots = [
        (-2.48,  0.02), (-2.12,  0.06), (-1.42,  0.18), (-0.54,  0.20),
        ( 0.18,  0.18), ( 0.96,  0.19), ( 1.66,  0.15), ( 2.22,  0.04), ( 2.52, -0.02),
    ]
    for idx_m, (mx, my) in enumerate(moss_spots):
        add_moss_pillow(bm_moss, (mx, center_y(mx) + my, 0.295), rx=0.23, ry=0.16, rz=0.065, seed=820 + idx_m)

    # 6 lush arching wetland sedge tufts distributed organically along the 5.76 m swale!
    add_grass_tuft(bm_leaf,   (-2.02, center_y(-2.02) + 0.08, 0.305), radius=0.34, height=0.610, blades=10, yaw=0.2, lean=0.48)
    add_grass_tuft(bm_bright, (-1.18, center_y(-1.18) + 0.16, 0.285), radius=0.30, height=0.54,  blades=8,  yaw=1.3, lean=0.45)
    add_grass_tuft(bm_leaf,   (-0.34, center_y(-0.34) + 0.16, 0.285), radius=0.34, height=0.625, blades=10, yaw=0.8, lean=0.46)
    add_grass_tuft(bm_bright, ( 0.84, center_y( 0.84) + 0.16, 0.285), radius=0.30, height=0.53,  blades=9,  yaw=2.2, lean=0.44)
    add_grass_tuft(bm_leaf,   ( 1.72, center_y( 1.72) + 0.14, 0.295), radius=0.32, height=0.56,  blades=9,  yaw=1.7, lean=0.46)
    add_grass_tuft(bm_bright, ( 2.34, center_y( 2.34) + 0.04, 0.310), radius=0.28, height=0.48,  blades=8,  yaw=0.5, lean=0.42)

    objs.append(finalize_part("rainlong_wetland_moss", bm_moss, mats["moss"], smooth=True, sharp_deg=55.0, uv_scale=1.4))
    objs.append(finalize_part("rainlong_wetland_sedge", bm_leaf, mats["leaf"], smooth=True, sharp_deg=55.0))
    objs.append(finalize_part("rainlong_wetland_bright", bm_bright, mats["leaf_bright"], smooth=True, sharp_deg=55.0))

    # 7. 16 Lush Overlapping Exolune 3D Wetland Flora Props (`props.json`, sky_vis=0.88, warm_lamp=0.0, ao=0.88)
    prop_specs = [
        ("garden_flower_wood_anemone",  -2.56, -0.02, 0.44),
        ("garden_sorrel_wood_round",    -2.36,  0.08, 0.40),
        ("garden_grass_meadow_upright", -2.06,  0.04, 0.56),
        ("garden_flower_wood_violet",   -1.46,  0.14, 0.54),
        ("garden_flower_wood_violet",   -1.32,  0.18, 0.50),
        ("garden_fern_wood_arching",    -0.96,  0.16, 0.46),
        ("garden_grass_meadow_upright", -0.36,  0.16, 0.58),
        ("garden_flower_wood_anemone",   0.04,  0.16, 0.46),
        ("garden_sorrel_wood_round",     0.28,  0.18, 0.42),
        ("garden_flower_wood_violet",    0.66,  0.16, 0.54),
        ("garden_grass_wood_arching",    1.04,  0.14, 0.52),
        ("garden_fern_wood_arching",     1.38,  0.16, 0.48),
        ("garden_flower_wood_violet",    1.76,  0.12, 0.54),
        ("garden_flower_wood_violet",    1.94,  0.08, 0.48),
        ("garden_flower_wood_anemone",   2.32, -0.02, 0.46),
        ("garden_sorrel_wood_round",     2.54,  0.02, 0.42),
    ]
    placements = [flora_item(pid, px, center_y(px) + dy, 0.30, sc, rng.uniform(-180, 180),
                             sky_vis=0.88, warm_lamp=0.0, ao=0.88)
                  for pid, px, dy, sc in prop_specs]
    return objs, placements


# ===========================================================================
# 5. SOLAR_CANOPY  (9.84 x 4.14 x 5.00 m, kind=canopy, 6 inst.)
# ===========================================================================
def build_solar_canopy(mats):
    """Sweeping curved architectural shade & solar-charging plaza pavilion matching
    `solar_canopy-clean.png` and exact legacy orientation (pedestal on +X, curved
    lounge bench opening toward -Y sweeping to -X, soaring aerodynamic elliptical
    sapphire-PV wing canopy cantilevering high over the bench to Z=5.00 m!)."""
    objs = []

    # Legacy bounds: X=[-4.924, +4.919] (9.842 m), Y=[-2.070, +2.067] (4.137 m), Z=[0.001, 5.001]
    # 1. Continuous Sculpted Monolithic Ivory Ceramic C-Arch Pedestal + Dark-Teal Inner Arch + LED Spine
    bm_cer = bmesh.new()
    bm_teal = bmesh.new()
    bm_led = bmesh.new()

    # Main sculptural sweeping C-column spine rising from grounded flared oval foot (+X=+2.65, Y=+0.45, Z=0.000)
    # curving gracefully back/inward then sweeping boldly forward into the canopy wing belly!
    def build_arch_trunk(p0, p1, p2, p3, w0, w1, d0, d1, steps=20, with_teal=True, with_led=True):
        pts = [bezier3(p0, p1, p2, p3, i / (steps - 1)) for i in range(steps)]
        cer_rings = []
        teal_rings = []
        led_front, led_rear = [], []
        for i, p in enumerate(pts):
            t = i / (steps - 1)
            tang = (pts[min(steps - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
            side = Vector((0, 1, 0))
            norm = side.cross(tang).normalized()  # roughly points toward -X / -Z (inner concave curve!)
            flare = 1.0 + 0.45 * ((1.0 - t) ** 2.6) + 0.35 * (t ** 3.0)
            wh = 0.5 * (w0 * (1 - t) + w1 * t) * flare
            dh = 0.5 * (d0 * (1 - t) + d1 * t) * (1.0 + 0.30 * ((1.0 - t) ** 2.5))

            # Smooth 10-point aerodynamic faceted-free oval cross-section
            sec = []
            for k in range(10):
                a = math.tau * k / 10
                ca, sa = math.cos(a), math.sin(a)
                # Slightly pinch the concave inner edge (ca > 0) for dramatic sculpted fin profile
                r_y = wh * (0.92 if ca > 0 else 1.0)
                pt_v = p + side * (sa * r_y) + norm * (ca * dh)
                if pt_v.z < 0.0:
                    pt_v.z = 0.0
                sec.append(bm_cer.verts.new(pt_v))
            cer_rings.append(sec)

            if with_teal:
                # Deep recessed dark-teal channel hugging the concave inner face (+norm side!)
                t_sec = [
                    p + side * (-wh * 0.62) + norm * (dh * 0.45),
                    p + side * ( wh * 0.62) + norm * (dh * 0.45),
                    p + side * ( wh * 0.48) + norm * (dh * 1.12),
                    p + side * (-wh * 0.48) + norm * (dh * 1.12),
                ]
                for v_i in range(4):
                    if t_sec[v_i].z < 0.0:
                        t_sec[v_i].z = 0.0
                teal_rings.append([bm_teal.verts.new(q) for q in t_sec])

            if with_led and 0.08 <= t <= 0.95:
                led_front.append(p + side * (-wh * 0.72) + norm * (dh * 0.78))
                led_rear.append(p + side * ( wh * 0.72) + norm * (dh * 0.78))

        for r0, r1 in zip(cer_rings, cer_rings[1:]):
            for k in range(10):
                kn = (k + 1) % 10
                bm_cer.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
        bm_cer.faces.new(list(reversed(cer_rings[0])))
        bm_cer.faces.new(cer_rings[-1])

        if with_teal:
            for r0, r1 in zip(teal_rings, teal_rings[1:]):
                for k in range(4):
                    kn = (k + 1) % 4
                    bm_teal.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            bm_teal.faces.new(list(reversed(teal_rings[0])))
            bm_teal.faces.new(teal_rings[-1])

        if with_led and len(led_front) >= 2:
            add_tube_along_path(bm_led, led_front, 0.024, segs=6)
            add_tube_along_path(bm_led, led_rear, 0.024, segs=6)

    # Primary sweeping C-arch column anchored solidly at +X=+2.95, curving to +1.85, sweeping into canopy at (-0.65, 0, 4.35)
    build_arch_trunk(
        p0=(2.85, 0.35, 0.00), p1=(3.45, 0.45, 1.60), p2=(2.25, 0.25, 3.65), p3=(-0.65, -0.05, 4.38),
        w0=1.65, w1=1.20, d0=1.18, d1=0.46, steps=22, with_teal=True, with_led=True,
    )
    # Rear structural tail rib sweeping back from upper neck into the +X canopy tail!
    build_arch_trunk(
        p0=(2.15, 0.22, 3.28), p1=(2.75, 0.15, 3.68), p2=(3.45, 0.08, 3.82), p3=(4.10, 0.04, 3.86),
        w0=1.15, w1=0.72, d0=0.44, d1=0.22, steps=10, with_teal=False, with_led=False,
    )
    # Glowing amber accent eye nestled inside the upper twin-rib crotch (echoing solar_canopy-clean.png!)
    add_box(bm_led, (2.25, -0.15, 3.55), (0.58, 0.24, 0.14), bevel=0.06, bevel_segs=2)

    # 2. Continuous Sculpted Curved Ceramic Bench Cradle & Segmented Caramel-Linen Lounge Seating
    # Sweeps seamlessly from pedestal (+2.65, +0.10) around a graceful C-arc toward (-2.35, -0.58), opening toward -Y!
    n_b = 26
    bench_spine = []
    for i in range(n_b):
        t = i / (n_b - 1)
        # Smooth sweeping C-curve in XY: starts tucked into pedestal foot, bows gently toward +Y behind sitters, curls forward at -X tip!
        bx = 2.55 - 4.95 * t
        by = 0.10 + 0.65 * math.sin(math.pi * (t ** 0.92)) - 0.65 * (t ** 1.6)
        bench_spine.append(Vector((bx, by, 0.0)))

    # Sculpted rounded-bullnose ceramic bench cradle grounded flat at Z=0.000
    cradle_rings = []
    teal_b_rings = []
    for i, p in enumerate(bench_spine):
        t = i / (n_b - 1)
        p0 = bench_spine[max(0, i - 1)]
        p1 = bench_spine[min(n_b - 1, i + 1)]
        tang = (p1 - p0).normalized()
        # Outward front normal faces roughly -Y (sitting side)
        front_n = Vector((-tang.y, tang.x, 0.0))
        if front_n.y > 0:
            front_n = -front_n
        # Smooth rounded organic bullnose ceramic cradle cross-section grounded at Z=0.000!
        end_taper = math.sin(math.pi * (0.04 + 0.92 * t)) ** 0.30
        d_f = 0.62 * end_taper
        d_b = 0.56 * end_taper
        sec_pts = [
            (-d_b * 0.70, 0.000),
            ( d_f * 0.72, 0.000),
            ( d_f * 1.02, 0.130),
            ( d_f * 1.00, 0.340),
            ( d_f * 0.80, 0.435),
            (-d_b * 0.66, 0.435),
            (-d_b * 0.96, 0.620),
            (-d_b * 1.06, 0.360),
            (-d_b * 0.96, 0.130),
        ]
        cradle_rings.append([bm_cer.verts.new(p + front_n * dn + Vector((0, 0, z))) for dn, z in sec_pts])
        if 0.05 < t < 0.70:
            t_pts = [
                ( d_f * 0.76, 0.020),
                ( d_f * 0.94, 0.130),
                ( d_f * 0.92, 0.220),
                ( d_f * 0.74, 0.160),
            ]
            teal_b_rings.append([bm_teal.verts.new(p + front_n * dn + Vector((0, 0, z))) for dn, z in t_pts])
    # Smooth rounded bullnose end-cap dome closing the -X tip organically (no sliced flat end!)
    p_tip = bench_spine[-1]
    t_tip = (bench_spine[-1] - bench_spine[-2]).normalized()
    tip_center = bm_cer.verts.new(p_tip + t_tip * 0.28 + Vector((0, 0, 0.26)))
    for r0, r1 in zip(cradle_rings, cradle_rings[1:]):
        m = len(r0)
        for k in range(m):
            kn = (k + 1) % m
            bm_cer.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bm_cer.faces.new(list(reversed(cradle_rings[0])))
    m_end = len(cradle_rings[-1])
    for k in range(m_end):
        kn = (k + 1) % m_end
        bm_cer.faces.new((cradle_rings[-1][k], tip_center, cradle_rings[-1][kn]))
    for r0, r1 in zip(teal_b_rings, teal_b_rings[1:]):
        for k in range(4):
            kn = (k + 1) % 4
            bm_teal.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    # 8 Tailored Plush Warm-Caramel Cushioned Seat & Ergonomic Backrest Blocks (tight seamless lounge C-curve!)
    bm_cush = bmesh.new()
    n_cush = 8
    for i in range(n_cush):
        u0 = 0.06 + 0.84 * (i / n_cush)
        u1 = 0.06 + 0.84 * ((i + 1) / n_cush)
        um = 0.5 * (u0 + u1)
        idx = int(um * (n_b - 1))
        pm = bench_spine[idx]
        p_prev = bench_spine[max(0, idx - 1)]
        p_next = bench_spine[min(n_b - 1, idx + 1)]
        tang = (p_next - p_prev).normalized()
        yaw_c = math.atan2(tang.y, tang.x)
        front_n = Vector((-tang.y, tang.x, 0.0))
        if front_n.y > 0:
            front_n = -front_n
        R_c = Matrix.Rotation(yaw_c, 4, "Z")
        seg_len = (bench_spine[min(n_b - 1, int(u1 * (n_b - 1)))] - bench_spine[int(u0 * (n_b - 1))]).length - 0.012
        seg_len = max(0.42, seg_len)
        add_box(bm_cush, pm + front_n * 0.12 + Vector((0, 0, 0.465)),
                (seg_len, 0.66, 0.185), rot=R_c, bevel=0.052, bevel_segs=2)
        R_bk = R_c @ Matrix.Rotation(math.radians(-14.0), 4, "X")
        add_box(bm_cush, pm - front_n * 0.26 + Vector((0, 0, 0.76)),
                (seg_len, 0.22, 0.48), rot=R_bk, bevel=0.055, bevel_segs=2)
    objs.append(finalize_part("canopy_bench_cushions", bm_cush, mats["cushion"], smooth=True, sharp_deg=50.0, uv_scale=1.0))

    # 3. Soaring Aerodynamic Elliptical Solar-Wing Canopy (9.82 x 4.12 m, peak Z = 5.000 m!)
    bm_wing_cer = bmesh.new()
    bm_wing_pv = bmesh.new()
    bm_wing_frame = bmesh.new()
    bm_wing_wood = bmesh.new()

    n_ang = 44
    rx_w, ry_w = 4.91, 2.06
    # Center tilted ~6.2 deg so +X tail is lower (3.85 m) and sweeping -X cantilever nose rises cleanly to Z=5.00 m!
    T_wing = (Matrix.Translation((0.0, 0.0, 4.26))
              @ Euler((math.radians(-2.0), math.radians(6.2), 0.0), "XYZ").to_matrix().to_4x4())

    def wing_pt(rf, ang, surf="top", dz=0.0):
        ca, sa = math.cos(ang), math.sin(ang)
        # Subtle aerodynamic teardrop taper narrowing slightly toward +X rear tail
        y_mod = 1.0 - 0.12 * ca * (rf ** 1.15)
        lx = rx_w * rf * ca
        ly = ry_w * rf * sa * y_mod
        # Smooth convex airfoil camber rising 0.46 m at center
        camber = 0.46 * (1.0 - rf * rf) ** 0.90
        if surf == "top":
            lz = camber + dz
        elif surf == "rim":
            lz = camber - 0.055 + dz
        else:
            # Recessed flat/gently-concave wooden soffit pocket
            thick = 0.24 * (1.0 - 0.58 * rf * rf) + 0.075
            lz = camber - thick + dz
        return T_wing @ Vector((lx, ly, lz))

    # Monolithic closed ivory ceramic wing airfoil shell
    w_rings = []
    for rf in (0.34, 0.66, 0.88, 0.985):
        w_rings.append([bm_wing_cer.verts.new(wing_pt(rf, math.tau * k / n_ang, "top")) for k in range(n_ang)])
    w_rings.append([bm_wing_cer.verts.new(wing_pt(1.00, math.tau * k / n_ang, "top", -0.025)) for k in range(n_ang)])
    w_rings.append([bm_wing_cer.verts.new(wing_pt(1.00, math.tau * k / n_ang, "rim", -0.035)) for k in range(n_ang)])
    for rf in (0.95, 0.84, 0.58, 0.30):
        w_rings.append([bm_wing_cer.verts.new(wing_pt(rf, math.tau * k / n_ang, "bot")) for k in range(n_ang)])
    hub_t = bm_wing_cer.verts.new(wing_pt(0.0, 0.0, "top"))
    hub_b = bm_wing_cer.verts.new(wing_pt(0.0, 0.0, "bot"))
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        bm_wing_cer.faces.new((hub_t, w_rings[0][k], w_rings[0][kn]))
        bm_wing_cer.faces.new((hub_b, w_rings[-1][kn], w_rings[-1][k]))
    for r0, r1 in zip(w_rings, w_rings[1:]):
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_wing_cer.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    # Conforming Sapphire Solar PV Array (`role=3`) + Brushed Steel Retaining Bezel Frame
    pv_rings = []
    for rf in (0.28, 0.56, 0.84):
        pv_rings.append([bm_wing_pv.verts.new(wing_pt(rf, math.tau * k / n_ang, "top", 0.022)) for k in range(n_ang)])
    pv_hub = bm_wing_pv.verts.new(wing_pt(0.0, 0.0, "top", 0.024))
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        bm_wing_pv.faces.new((pv_hub, pv_rings[0][k], pv_rings[0][kn]))
    for r0, r1 in zip(pv_rings, pv_rings[1:]):
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_wing_pv.faces.new((r0[k], r1[k], r1[kn], r0[kn]))

    fi_t = [bm_wing_frame.verts.new(wing_pt(0.835, math.tau * k / n_ang, "top", 0.028)) for k in range(n_ang)]
    fo_t = [bm_wing_frame.verts.new(wing_pt(0.885, math.tau * k / n_ang, "top", 0.022)) for k in range(n_ang)]
    fo_b = [bm_wing_frame.verts.new(wing_pt(0.890, math.tau * k / n_ang, "top", -0.002)) for k in range(n_ang)]
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        bm_wing_frame.faces.new((fi_t[k], fo_t[k], fo_t[kn], fi_t[kn]))
        bm_wing_frame.faces.new((fo_t[k], fo_b[k], fo_b[kn], fo_t[kn]))

    # Warm Honey-Oak Slatted Concave Soffit Panel lining wing underside (rf <= 0.86)
    wd_rings = []
    for rf in (0.30, 0.60, 0.86):
        wd_rings.append([bm_wing_wood.verts.new(wing_pt(rf, math.tau * k / n_ang, "bot", -0.010)) for k in range(n_ang)])
    wd_hub = bm_wing_wood.verts.new(wing_pt(0.0, 0.0, "bot", -0.010))
    for k in range(n_ang):
        kn = (k + 1) % n_ang
        bm_wing_wood.faces.new((wd_hub, wd_rings[0][kn], wd_rings[0][k]))
    for r0, r1 in zip(wd_rings, wd_rings[1:]):
        for k in range(n_ang):
            kn = (k + 1) % n_ang
            bm_wing_wood.faces.new((r0[kn], r1[kn], r1[k], r0[k]))

    # Iconic Interlocking Double Glowing Golden-Amber Elliptical LED Rings recessed in the oak soffit!
    # Plus subtle perimeter soffit cove trace!
    def soffit_ring(cx_l, cy_l, rxl, ryl, n_pts=36):
        pts = []
        for k in range(n_pts):
            a = math.tau * k / n_pts
            lx = cx_l + rxl * math.cos(a)
            ly = cy_l + ryl * math.sin(a)
            rf2 = (lx / rx_w) ** 2 + (ly / ry_w) ** 2
            camber = 0.46 * max(0.0, 1.0 - rf2) ** 0.90
            thick = 0.24 * (1.0 - 0.58 * min(1.0, rf2)) + 0.075
            pts.append(T_wing @ Vector((lx, ly, camber - thick - 0.022)))
        return pts

    add_tube_along_path(bm_led, soffit_ring(-1.35, -0.08, 1.72, 0.86, 36), 0.038, segs=6, closed_loop=True)
    add_tube_along_path(bm_led, soffit_ring(-2.45,  0.10, 1.38, 0.66, 32), 0.034, segs=6, closed_loop=True)
    add_tube_along_path(bm_led, [wing_pt(0.84, math.tau * k / 40, "bot", -0.026) for k in range(40)],
                        0.024, segs=5, closed_loop=True)

    # Calibrate peak Z to exact 5.000 m so bounds stay within 0.2% of legacy 5.000 m!
    max_z_w = max(v.co.z for bm_w in (bm_wing_cer, bm_wing_pv, bm_wing_frame) for v in bm_w.verts)
    dz_fit = 5.000 - max_z_w
    if abs(dz_fit) > 0.005:
        for bm_w in (bm_wing_cer, bm_wing_pv, bm_wing_frame, bm_wing_wood):
            for v in bm_w.verts:
                v.co.z += dz_fit
        for v in bm_led.verts:
            if v.co.z > 3.6:
                v.co.z += dz_fit

    objs.append(finalize_part("canopy_ceramic_arch_bench", bm_cer, mats["ceramic"], smooth=True, sharp_deg=44.0, uv_scale=0.38))
    objs.append(finalize_part("canopy_teal_channel", bm_teal, mats["teal"], smooth=True, sharp_deg=42.0, uv_scale=0.50))
    objs.append(finalize_part("canopy_wing_ceramic", bm_wing_cer, mats["ceramic"], smooth=True, sharp_deg=44.0, uv_scale=0.35))
    objs.append(finalize_part("canopy_wing_solar", bm_wing_pv, mats["solar"], smooth=True, sharp_deg=46.0,
                              uv_scale=0.38, planar_uv=True))
    objs.append(finalize_part("canopy_wing_pv_frame", bm_wing_frame, mats["steel"], smooth=True, sharp_deg=36.0, uv_scale=0.8))
    objs.append(finalize_part("canopy_oak_soffit", bm_wing_wood, mats["cedar"], smooth=True, sharp_deg=42.0, uv_scale=0.65))
    objs.append(finalize_part("canopy_led_rings_spine", bm_led, mats["led"], smooth=True, sharp_deg=50.0))
    return objs, []


# ===========================================================================
# 6. SERVICE_CABINET  (3.25 x 1.27 x 2.10 m, kind=cabinet, 3 inst.)
# ===========================================================================
def build_service_cabinet(mats):
    """Sleek architectural monolithic ceramic/teal street utility enclosure matching
    `service_cabinet-clean.png`: bolted concrete plinth + leveling feet, left vertical
    LED status column & locker door (`service_panel` role=21), recessed open diagnostic
    workstation bay with cyan telemetry monitor (role=20) & status panel (role=22),
    4 teal + 3 steel drawers, right coiled golden utility hose reel bay, and rear
    louvered brushed-stainless service access doors (role=21)."""
    objs = []

    # Legacy bounds: X=[-1.625, +1.623] (3.248 m), Y=[-0.635, +0.635] (1.270 m), Z=[0.000, 2.100]
    # 1. Grounded Bolted Concrete Plinth Curb + 6 Heavy Chamfered Leveling Feet (Z = 0.000..0.115 m)
    bm_plinth = bmesh.new()
    pl_loop = add_rounded_rect_loop(0.0, 0.0, hx=1.58, hy=0.60, r=0.14, corner_segs=4)
    add_extruded_profile_loop(
        bm_plinth, pl_loop,
        [(-0.06, 0.000), (0.00, 0.000), (0.00, 0.036), (-0.025, 0.050)],
        close_bottom=True, close_top=True,
    )
    objs.append(finalize_part("plinth_concrete_curb", bm_plinth, mats["concrete"], smooth=True, sharp_deg=34.0, uv_scale=0.75))

    bm_bronze = bmesh.new()
    for fx in (-1.42, 0.46, 0.84, 1.44):
        for fy in (-0.46, 0.46):
            add_box(bm_bronze, (fx, fy, 0.062), (0.18, 0.16, 0.124), bevel=0.016, bevel_segs=1)
    # Recessed coupler shadow spine joining main left module & right hose-reel module
    add_box(bm_bronze, (0.68, 0.0, 1.08), (0.08, 1.12, 1.88))

    # 2. Twin Monolithic Rounded-Chamfer Architectural Ceramic Enclosures (Z = 0.112..2.100 m)
    # Built as TRUE seamless rounded-corner XZ frame extrusions along Y + solid recessed bay backs!
    bm_cer = bmesh.new()

    def build_hollow_bay_shell(x0, x1, y0, y1, z0, z1, wall_t, bay_x0, bay_x1, bay_z0, bay_z1, bay_depth):
        """Seamless rounded-corner monolithic cabinet shell with deeply-recessed front (-Y) bay."""
        cx = 0.5 * (x0 + x1)
        cz = 0.5 * (z0 + z1)
        hx = 0.5 * (x1 - x0)
        hz = 0.5 * (z1 - z0)
        # CCW loop in XZ plane, then map (px, pz) -> (px, y, pz) with outward miter normal in XZ!
        xz_pts = add_rounded_rect_loop(cx, cz, hx, hz, r=0.105, corner_segs=4)
        n = len(xz_pts)
        norms = []
        for i in range(n):
            p_prev = Vector((xz_pts[(i - 1) % n][0], xz_pts[(i - 1) % n][1], 0.0))
            p_curr = Vector((xz_pts[i][0], xz_pts[i][1], 0.0))
            p_next = Vector((xz_pts[(i + 1) % n][0], xz_pts[(i + 1) % n][1], 0.0))
            t1 = (p_curr - p_prev).normalized()
            t2 = (p_next - p_curr).normalized()
            n1, n2 = Vector((t1.y, -t1.x, 0.0)), Vector((t2.y, -t2.x, 0.0))
            nm = (n1 + n2).normalized()
            nm /= max(0.6, nm.dot(n1))
            norms.append(nm)
        # Profile (dn_outward, y): front inner cavity -> front lip -> outer bevel -> back outer -> back inner
        y_back_front = y0 + bay_depth
        prof = [
            (-wall_t,        y_back_front),
            (-wall_t,        y0 + 0.025),
            (-wall_t * 0.65, y0),
            (-0.026,         y0),
            ( 0.000,         y0 + 0.028),
            ( 0.000,         y1 - 0.028),
            (-0.026,         y1),
            (-wall_t,        y1),
        ]
        rings = []
        for dn, yy in prof:
            rings.append([bm_cer.verts.new((px + norms[i].x * dn, yy, pz + norms[i].y * dn))
                          for i, (px, pz) in enumerate(xz_pts)])
        m = len(rings)
        for j in range(m - 1):
            r0, r1 = rings[j], rings[j + 1]
            for i in range(n):
                inext = (i + 1) % n
                bm_cer.faces.new((r0[i], r1[i], r1[inext], r0[inext]))
        # Close back plate & inner recessed bay backing plate
        bm_cer.faces.new(rings[-1])
        bm_cer.faces.new(list(reversed(rings[0])))

        # Inner partition blocks tucked strictly inside the seamless outer rounded shell
        inner_y_mid = 0.5 * (y0 + 0.025 + y_back_front)
        inner_dy = max(0.06, y_back_front - (y0 + 0.025))
        if bay_x0 > x0 + wall_t + 0.02:
            ix0 = x0 + wall_t - 0.015
            add_box(bm_cer, (0.5 * (ix0 + bay_x0), inner_y_mid, cz),
                    (bay_x0 - ix0, inner_dy, (z1 - z0) - 2 * wall_t + 0.03), bevel=0.012, bevel_segs=1)
        # Lower apron block beneath open bay (supports front drawers/access hatch cleanly)
        iz0 = z0 + wall_t - 0.015
        add_box(bm_cer, (0.5 * (bay_x0 + bay_x1), inner_y_mid, 0.5 * (iz0 + bay_z0)),
                (bay_x1 - bay_x0 + 0.03, inner_dy, max(0.06, bay_z0 - iz0)), bevel=0.012, bevel_segs=1)

    # Main Left+Center Module: X=[-1.622, +0.66], Y=[-0.597, +0.597], Z=[0.112, 2.100]
    # Open upper diagnostic bay spans X=[-0.88, +0.58], Z=[0.96, 1.97], depth=0.74 m
    build_hollow_bay_shell(-1.622, 0.66, -0.597, 0.597, 0.112, 2.100, 0.075,
                           bay_x0=-0.88, bay_x1=0.585, bay_z0=0.96, bay_z1=1.97, bay_depth=0.74)

    # Right Utility Hose-Reel Module: X=[+0.70, +1.622], Y=[-0.597, +0.597], Z=[0.112, 2.100]
    # Open upper hose bay spans X=[+0.78, +1.54], Z=[0.86, 1.97], depth=0.74 m
    build_hollow_bay_shell(0.70, 1.622, -0.597, 0.597, 0.112, 2.100, 0.075,
                           bay_x0=0.775, bay_x1=1.547, bay_z0=0.86, bay_z1=1.97, bay_depth=0.74)
    objs.append(finalize_part("cabinet_ceramic_body", bm_cer, mats["ceramic_warm"], smooth=True, sharp_deg=38.0, uv_scale=0.65))

    # Crisp architectural seam trims
    bm_seam = bmesh.new()
    for sx in (-1.22, -0.88, 0.58):
        add_box(bm_seam, (sx, 0.0, 2.100), (0.014, 1.10, 0.008))
    objs.append(finalize_part("cabinet_seam_trim", bm_seam, mats["ceramic_seam"], smooth=False, detail=3))

    # 3. Left Accent Strip + Vertical Amber LED Bar (role=6) + Tall Locker Door (role=21) + Side Louver Vent
    bm_teal = bmesh.new()
    bm_led = bmesh.new()
    bm_sdoor = bmesh.new()
    bm_steel = bmesh.new()

    # Left dark recessed vertical channel housing tall glowing amber LED status bar (proud & vivid!)
    add_box(bm_bronze, (-1.43, -0.586, 1.09), (0.16, 0.042, 1.76), bevel=0.016, bevel_segs=1)
    add_box(bm_led, (-1.43, -0.614, 1.46), (0.056, 0.032, 0.82), bevel=0.014, bevel_segs=1)
    # Tall vertical satin-metal locker door (role=21 service_panel) with recessed oval pull handle
    add_box(bm_sdoor, (-1.12, -0.584, 1.09), (0.40, 0.045, 1.74), bevel=0.018, bevel_segs=1)
    add_box(bm_bronze, (-1.23, -0.606, 0.92), (0.048, 0.020, 0.18), bevel=0.016, bevel_segs=1)
    # Left side wall (-X) recessed ventilation louver grille (role=21) with physical 3D slanted louver blades!
    add_box(bm_bronze, (-1.622, 0.04, 0.96), (0.036, 0.44, 0.52), bevel=0.012, bevel_segs=1)
    rot_louv = Matrix.Rotation(math.radians(28.0), 4, "Y")
    for lz in np.linspace(0.75, 1.17, 7):
        add_box(bm_sdoor, (-1.630, 0.04, float(lz)), (0.045, 0.36, 0.018), rot=rot_louv)

    # 4. Center Open Diagnostic Workstation Bay: Teal Wall Liner, Overhead LED, Telemetry Monitor (role=20),
    #    Auxiliary Status Panel (role=22), Stainless Workbench, Golden Trim Lip & Hydro Instruments!
    # Interior teal acoustic/shield liner on diagnostic back wall & shelf
    add_box(bm_teal, (-0.15, 0.135, 1.46), (1.42, 0.035, 0.96))
    add_box(bm_teal, (-0.62, -0.10, 1.38), (0.46, 0.44, 0.028))  # Left instrument shelf
    # Overhead warm-amber LED work light bars inside BOTH open bays!
    add_box(bm_led, (-0.08, -0.32, 1.945), (0.68, 0.065, 0.030), bevel=0.010, bevel_segs=1)
    add_box(bm_led, ( 1.16, -0.28, 1.945), (0.36, 0.065, 0.030), bevel=0.010, bevel_segs=1)
    # Brushed stainless workbench counter + iconic golden-yellow safety front trim bar + amber status pips!
    bm_yel = bmesh.new()
    add_box(bm_steel, (-0.15, -0.20, 0.975), (1.44, 0.68, 0.040), bevel=0.008, bevel_segs=1)
    add_box(bm_yel, (-0.15, -0.567, 0.972), (1.44, 0.075, 0.056), bevel=0.014, bevel_segs=1)
    for lx in (-0.54, 0.32):
        add_box(bm_led, (lx, -0.604, 0.972), (0.14, 0.016, 0.020), bevel=0.006, bevel_segs=1)

    # Mounted Wide Tilted Cyan Telemetry Monitor (`role=20` b2b_screen_globe) on right of diagnostic bay
    mon_c = Vector((0.20, -0.10, 1.48))
    mon_rot = Matrix.Rotation(math.radians(-8.0), 4, "Z") @ Matrix.Rotation(math.radians(-4.0), 4, "X")
    add_box(bm_bronze, mon_c + Vector((0, 0.035, 0)), (0.66, 0.065, 0.44), rot=mon_rot, bevel=0.020, bevel_segs=2)
    add_cylinder(bm_steel, (0.20, 0.14, 1.48), (0.20, -0.04, 1.48), 0.035, 0.035, segs=8)
    add_box(bm_steel, (0.20, -0.10, 1.02), (0.42, 0.24, 0.06), bevel=0.012, bevel_segs=1)  # Bench dock console

    bm_scr = bmesh.new()
    M_mon = Matrix.Translation(mon_c) @ mon_rot
    add_uv_quad(
        bm_scr,
        M_mon @ Vector((-0.295, -0.004, -0.185)),
        M_mon @ Vector(( 0.295, -0.004, -0.185)),
        M_mon @ Vector(( 0.295, -0.004,  0.185)),
        M_mon @ Vector((-0.295, -0.004,  0.185)),
    )
    objs.append(finalize_part("cabinet_telemetry_monitor", bm_scr, mats["screen_globe"],
                              smooth=False, preserve_uv=True))

    # Auxiliary Vertical Telemetry Status Panel (`role=22` control_panel, explicit [0,1]x[0,1] UV!)
    bm_cpanel = bmesh.new()
    cp_c = Vector((-0.26, 0.112, 1.52))
    add_box(bm_bronze, cp_c + Vector((0, 0.018, 0)), (0.19, 0.032, 0.34), bevel=0.010, bevel_segs=1)
    add_uv_quad(
        bm_cpanel,
        cp_c + Vector((-0.078, -0.002, -0.145)),
        cp_c + Vector(( 0.078, -0.002, -0.145)),
        cp_c + Vector(( 0.078, -0.002,  0.145)),
        cp_c + Vector((-0.078, -0.002,  0.145)),
    )
    objs.append(finalize_part("cabinet_control_panel", bm_cpanel, mats["control_panel"],
                              smooth=False, preserve_uv=True))

    # Left Diagnostic Shelf Canisters & Brass Sampling Tap (matching service_cabinet-clean.png!)
    bm_brass = bmesh.new()
    for cx, cz_h in ((-0.74, 0.18), (-0.56, 0.22)):
        add_box(bm_teal, (cx, -0.06, 1.40 + cz_h * 0.5), (0.13, 0.14, cz_h), bevel=0.014, bevel_segs=1)
        add_box(bm_yel, (cx, -0.132, 1.44), (0.09, 0.010, 0.045))
    # Brass gooseneck hydro-sampling tap & stainless test cylinders on bench
    add_tube_along_path(bm_brass, [(-0.46, -0.12, 0.99), (-0.46, -0.12, 1.24), (-0.38, -0.12, 1.26), (-0.34, -0.12, 1.18)],
                        0.014, segs=8)
    add_cylinder(bm_steel, (-0.74, -0.18, 0.99), (-0.74, -0.18, 1.16), 0.055, 0.052, segs=12)
    add_cylinder(bm_brass, (-0.60, -0.22, 0.99), (-0.60, -0.22, 1.07), 0.036, 0.036, segs=10)
    objs.append(finalize_part("cabinet_brass_fittings", bm_brass, mats["brass"], smooth=True, sharp_deg=38.0, detail=2))

    # 5. Center Lower Modular Drawer Bank (4 Dark-Teal Drawers left + 3 Satin-Metal Drawers right!)
    # Left column X=[-0.86, -0.12]: 3 thin + 1 deep teal drawer
    left_drw = [(0.86, 0.115), (0.725, 0.115), (0.59, 0.115), (0.355, 0.315)]
    for dz, dh in left_drw:
        add_box(bm_teal, (-0.49, -0.587, dz), (0.71, 0.045, dh), bevel=0.012, bevel_segs=1)
        add_box(bm_steel, (-0.49, -0.616, dz + dh * 0.34), (0.64, 0.026, 0.026), bevel=0.008, bevel_segs=1)
    # Right column X=[-0.06, +0.56]: 2 thin + 1 tall brushed-satin drawer (role=21 service_panel)
    right_drw = [(0.86, 0.115), (0.725, 0.115), (0.425, 0.445)]
    for dz, dh in right_drw:
        add_box(bm_sdoor, (0.25, -0.587, dz), (0.60, 0.045, dh), bevel=0.012, bevel_segs=1)
        add_box(bm_steel, (0.25, -0.616, dz + dh * 0.32), (0.42, 0.024, 0.024), bevel=0.008, bevel_segs=1)

    # 6. Right Utility Hose-Reel Bay: Coiled Golden-Yellow Hose + Dark-Teal Cradle + Lower Access Hatch!
    # Back liner of hose bay
    add_box(bm_bronze, (1.16, 0.135, 1.42), (0.74, 0.035, 1.06))
    # Drum core & sculpted dark-teal tubular side cradle hoops (positioned boldly forward in sunlit bay!)
    add_cylinder(bm_bronze, (0.94, -0.32, 1.42), (1.38, -0.32, 1.42), 0.19, 0.19, segs=16)
    for hx in (0.90, 1.42):
        cradle_pts = [(hx, -0.32 + 0.34 * math.cos(math.tau * k / 20), 1.42 + 0.34 * math.sin(math.tau * k / 20))
                      for k in range(20)]
        add_tube_along_path(bm_teal, cradle_pts, 0.024, segs=8, closed_loop=True)
    # 6 crisp sculpted golden-yellow utility hose coils wound tightly onto the drum!
    for idx_c in range(6):
        hx = 0.96 + idx_c * 0.078
        coil_pts = [(hx, -0.32 + 0.275 * math.cos(math.tau * k / 22), 1.42 + 0.275 * math.sin(math.tau * k / 22))
                    for k in range(22)]
        add_tube_along_path(bm_yel, coil_pts, 0.038, segs=8, closed_loop=True)
    # Lower right recessed dark-teal access hatch + stainless bar handle + amber pip
    add_box(bm_teal, (1.16, -0.587, 0.48), (0.68, 0.045, 0.58), bevel=0.016, bevel_segs=1)
    add_box(bm_steel, (1.16, -0.616, 0.70), (0.34, 0.024, 0.026), bevel=0.008, bevel_segs=1)
    add_box(bm_led, (1.16, -0.604, 0.82), (0.09, 0.016, 0.018), bevel=0.006, bevel_segs=1)

    # 7. Rear (+Y) 360-deg Recessed Louvered Brushed-Stainless Service Doors (`role=21 service_panel`)!
    rot_rlouv = Matrix.Rotation(math.radians(-26.0), 4, "X")
    for dx_door, dw_door in ((-1.10, 0.84), (-0.06, 1.04), (1.16, 0.76)):
        # Dark-bronze perimeter recess reveal + brushed stainless door leaf
        add_box(bm_bronze, (dx_door, 0.588, 1.09), (dw_door + 0.06, 0.030, 1.74), bevel=0.012, bevel_segs=1)
        add_box(bm_sdoor, (dx_door, 0.597, 1.09), (dw_door, 0.034, 1.68), bevel=0.014, bevel_segs=1)
        # Upper physical 3D louver ventilation slats on every rear service door
        for lz in np.linspace(1.46, 1.78, 5):
            add_box(bm_sdoor, (dx_door, 0.616, float(lz)), (dw_door - 0.16, 0.028, 0.018), rot=rot_rlouv)
        # Brushed steel vertical latch bar
        add_box(bm_steel, (dx_door + dw_door * 0.38, 0.620, 1.02), (0.028, 0.024, 0.22), bevel=0.006, bevel_segs=1)

    objs.append(finalize_part("cabinet_teal_drawers_cradle", bm_teal, mats["teal"], smooth=True, sharp_deg=38.0, uv_scale=0.85))
    objs.append(finalize_part("cabinet_service_doors", bm_sdoor, mats["service_door"], smooth=True, sharp_deg=35.0, uv_scale=0.8))
    objs.append(finalize_part("cabinet_steel_handles_bench", bm_steel, mats["steel"], smooth=True, sharp_deg=36.0, uv_scale=1.0))
    objs.append(finalize_part("cabinet_bronze_feet_frames", bm_bronze, mats["bronze"], smooth=True, sharp_deg=35.0, uv_scale=0.9))
    objs.append(finalize_part("cabinet_yellow_hose_trim", bm_yel, mats["hose_yellow"], smooth=True, sharp_deg=44.0, uv_scale=1.0))
    objs.append(finalize_part("cabinet_led_accents", bm_led, mats["led"], smooth=True, sharp_deg=50.0))
    return objs, []


BUILDERS = {
    "irrigation_node": build_irrigation_node,
    "kiosk": build_kiosk,
    "wayfinding_leaf": build_wayfinding_leaf,
    "rain_garden_long": build_rain_garden_long,
    "solar_canopy": build_solar_canopy,
    "service_cabinet": build_service_cabinet,
}


# ---------------------------------------------------------------------------
# Self-Audit & Export Pipeline
# ---------------------------------------------------------------------------
def audit_exported_glb(asset_id: str, glb_path: Path, expected_profiles: dict):
    """Re-import exported GLB in fresh scene and verify geometry, bounds, normals & budget."""
    v10.clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs:
        raise ValueError(f"{asset_id}: exported GLB contains no meshes")

    total_tris = 0
    degen_count = 0
    all_pts = []
    missing_mats = []
    max_norm_err = 0.0

    for o in objs:
        mesh = o.data
        mesh.calc_loop_triangles()
        M = np.array(o.matrix_world)
        verts = np.empty((len(mesh.vertices), 3), dtype="f4")
        mesh.vertices.foreach_get("co", verts.ravel())
        if not np.isfinite(verts).all():
            raise ValueError(f"{asset_id}/{o.name}: non-finite vertex positions")
        wverts = verts @ M[:3, :3].T + M[:3, 3]
        all_pts.append(wverts)

        loops_v = np.empty(len(mesh.loops), dtype="i4")
        mesh.loops.foreach_get("vertex_index", loops_v)
        tris_l = np.empty((len(mesh.loop_triangles), 3), dtype="i4")
        mesh.loop_triangles.foreach_get("loops", tris_l.ravel())
        total_tris += len(tris_l)

        p = wverts[loops_v[tris_l]]
        cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        areas = 0.5 * np.linalg.norm(cross, axis=1)
        degen_count += int((areas < 1e-8).sum())

        cn = np.empty((len(mesh.loops), 3), dtype="f4")
        mesh.corner_normals.foreach_get("vector", cn.ravel())
        nlen = np.linalg.norm(cn, axis=1)
        max_norm_err = max(max_norm_err, float(np.max(np.abs(nlen - 1.0))))

        for m in mesh.materials:
            if m is None:
                continue
            bname = m.name.split(".")[0]
            if m.name not in expected_profiles and bname not in expected_profiles:
                missing_mats.append(m.name)

    pts = np.vstack(all_pts)
    lo, hi = pts.min(0), pts.max(0)
    size = hi - lo
    leg_lo, leg_hi = np.array(ASSET_SPECS[asset_id]["legacy_bounds"], dtype="f8")
    leg_size = leg_hi - leg_lo
    rel_err = np.abs(size - leg_size) / np.maximum(leg_size, 1e-3)

    errors = []
    if total_tris > TRI_BUDGET:
        errors.append(f"triangles {total_tris} > budget {TRI_BUDGET}")
    if degen_count > 0:
        errors.append(f"degenerate tris = {degen_count}")
    if max_norm_err > 1e-3:
        errors.append(f"invalid normal length err = {max_norm_err:.5f}")
    if abs(float(lo[2])) > 0.005:
        errors.append(f"z_min={lo[2]:.4f} != 0.000")
    if float(rel_err.max()) > 0.050:
        errors.append(
            f"bounds size drift {np.round(rel_err * 100, 2).tolist()}% > 5% "
            f"(got {np.round(size, 3).tolist()} vs legacy {np.round(leg_size, 3).tolist()})"
        )
    if missing_mats:
        errors.append(f"unprofiled materials: {missing_mats}")

    report = {
        "triangles": int(total_tris),
        "degenerate": int(degen_count),
        "max_normal_err": round(float(max_norm_err), 6),
        "bounds_z_up": [np.round(lo, 4).tolist(), np.round(hi, 4).tolist()],
        "size_m": np.round(size, 4).tolist(),
        "legacy_size_m": np.round(leg_size, 4).tolist(),
        "size_drift_pct": np.round(rel_err * 100.0, 2).tolist(),
        "errors": errors,
    }
    if errors:
        raise ValueError(f"AUDIT FAILED for {asset_id}: " + "; ".join(errors))
    return report


def build_asset(asset_id: str, out_root: Path, scans: Path, prop_bank: Path):
    spec = ASSET_SPECS[asset_id]
    tripo_path = Path(spec["tripo_source"])
    if not tripo_path.is_file():
        raise FileNotFoundError(f"Missing Tripo draft for {asset_id}: {tripo_path}")
    actual_tripo_sha = sha256_file(tripo_path)
    if actual_tripo_sha != spec["tripo_sha"]:
        raise ValueError(f"Tripo SHA mismatch for {asset_id}: {actual_tripo_sha} != {spec['tripo_sha']}")

    v10.clear_scene()
    mats = build_b2b_materials(scans)
    objs, prop_placements = BUILDERS[asset_id](mats)

    for o in objs:
        o["asset_id"] = asset_id

    out_dir = out_root / asset_id
    out_dir.mkdir(parents=True, exist_ok=True)
    blend_path = out_dir / "model.blend"
    glb_path = out_dir / "master.glb"

    mat_profiles = collect_material_profiles(objs)

    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_extras=True,
        export_animations=False,
        export_tangents=False,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_image_format="NONE",
    )

    props_path = None
    props_sha = None
    if prop_placements:
        props_path = out_dir / "props.json"
        pdoc = make_props_manifest(prop_bank, prop_placements)
        props_path.write_text(json.dumps(pdoc, indent=2) + "\n", encoding="utf8")
        props_sha = sha256_file(props_path)

    audit_report = audit_exported_glb(asset_id, glb_path, mat_profiles)

    source = {
        "id": asset_id,
        "kind": spec["kind"],
        "aaa_exterior": True,
        "backend": "AAA Class-A parametric Blender 5.2 sculpture + 2K Poly Haven PBR + Exolune 3D ground flora",
        "neural_mesh": False,
        "tripo_source": str(tripo_path),
        "tripo_source_sha256": actual_tripo_sha,
        "master_sha256": sha256_file(glb_path),
        "blend_sha256": sha256_file(blend_path),
        "scans_dir": str(scans).replace("\\", "/"),
        "material_profiles": mat_profiles,
        "bounds_z_up": audit_report["bounds_z_up"],
        "triangles": audit_report["triangles"],
        "tools": {
            "build_urban_furniture_b2b.py": sha256_file(Path(__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    if props_path is not None:
        source["props"] = str(props_path)
        source["props_sha256"] = props_sha

    (out_dir / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(
        f"[OK] {asset_id:20s} tris={audit_report['triangles']:5d}/{TRI_BUDGET} "
        f"props={len(prop_placements):2d} size={audit_report['size_m']} "
        f"drift={audit_report['size_drift_pct']}% z0={audit_report['bounds_z_up'][0][2]:.4f}",
        flush=True,
    )
    return audit_report


# ---------------------------------------------------------------------------
# Cycles OPTIX BEFORE vs AFTER Proof Contact Sheet (with GPU Lock!)
# ---------------------------------------------------------------------------
def setup_proof_studio(scene, target_center, radius, span_z, scans: Path, samples=64):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "OPTIX")
    scene.cycles.device = "GPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 7
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 8
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -1.35

    world = bpy.data.worlds.new("ProofWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(24.0)
    sky.sun_rotation = math.radians(-136.0)
    sky.air_density = 1.0
    bg.inputs["Strength"].default_value = 0.22
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    bm_g = bmesh.new()
    bmesh.ops.create_circle(bm_g, cap_ends=True, radius=max(16.0, radius * 5.0), segments=48)
    g_mesh = bpy.data.meshes.new("ProofGround")
    bm_g.to_mesh(g_mesh)
    bm_g.free()
    g_obj = bpy.data.objects.new("ProofGround", g_mesh)
    g_obj.location = (target_center.x, target_center.y, -0.002)
    bpy.context.collection.objects.link(g_obj)
    v10.box_project_uv(g_obj, scale=0.35)
    g_scan = "sandstone_blocks_08" if (scans / "sandstone_blocks_08").is_dir() else "smooth_concrete_floor"
    g_mat = v10.make_pbr_material(
        "ProofGroundMat", "stone", tint=(0.48, 0.45, 0.41), rough=0.80, metal=0.0,
        scan_dir=scans, scan_prefix=g_scan, normal_strength=0.22, tex_mix=0.55)
    g_mesh.materials.append(g_mat)

    cam_data = bpy.data.cameras.new("ProofCam")
    cam_data.lens = 50.0
    cam = bpy.data.objects.new("ProofCam", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    dist = max(radius * 2.55, span_z * 2.40)
    az = math.radians(-128.0)   # front-left 3/4 view looking toward +Y/+X
    el = math.radians(17.5)
    cam_pos = Vector((
        target_center.x + dist * math.cos(el) * math.cos(az),
        target_center.y + dist * math.cos(el) * math.sin(az),
        target_center.z + dist * math.sin(el) + span_z * 0.06,
    ))
    cam.location = cam_pos
    direction = target_center - cam_pos
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return cam, dist


def render_proof_sheet(asset_ids: list, out_root: Path, scans: Path, prop_bank: Path,
                       samples: int = 64, extra_copy: Path | None = None):
    """Render BEFORE (legacy cooked Tripo GLB) vs AFTER (AAA GLB + 3D flora props) contact sheet."""
    proof_dir = out_root / "_proof_b2b"
    proof_dir.mkdir(parents=True, exist_ok=True)
    tile_w, tile_h = 840, 560

    with acquire_gpu_lock(GPU_LOCK_PATH, owner="furniture-b2-b"):
        tiles = []
        for aid in asset_ids:
            spec = ASSET_SPECS[aid]
            leg_lo, leg_hi = np.array(spec["legacy_bounds"])
            center = Vector(0.5 * (leg_lo + leg_hi))
            radius = float(np.linalg.norm(leg_hi - leg_lo)) * 0.52
            span_z = float(leg_hi[2] - leg_lo[2])

            # --- BEFORE: Legacy cooked GLB ---
            v10.clear_scene()
            bpy.ops.import_scene.gltf(filepath=spec["legacy_glb"])
            scene = bpy.context.scene
            scene.render.resolution_x = tile_w
            scene.render.resolution_y = tile_h
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "PNG"
            setup_proof_studio(scene, center, radius, span_z, scans, samples=samples)
            before_p = proof_dir / f"{aid}_before.png"
            scene.render.filepath = str(before_p)
            bpy.ops.render.render(write_still=True)

            # --- AFTER: Exported AAA master.glb + real 2K PBR profiles + 3D flora props.json ---
            v10.clear_scene()
            fresh_mats = build_b2b_materials(scans)
            by_name = {m.name.split(".")[0]: m for m in fresh_mats.values()}

            after_dir = out_root / aid
            bpy.ops.import_scene.gltf(filepath=str(after_dir / "master.glb"))
            for o in bpy.context.scene.objects:
                if o.type == "MESH":
                    for i, m in enumerate(o.data.materials):
                        if m is not None:
                            base = m.name.split(".")[0]
                            if base in by_name:
                                o.data.materials[i] = by_name[base]

            pjson = after_dir / "props.json"
            if pjson.is_file():
                pdoc = json.loads(pjson.read_text(encoding="utf8"))
                pbank = Path(pdoc["prop_bank"])
                proto_cache = {}
                for item in pdoc.get("placements", []):
                    pid = item["prop"]
                    if pid not in proto_cache:
                        before_objs = set(bpy.context.scene.objects)
                        bpy.ops.import_scene.gltf(filepath=str(pbank / pid / "master.glb"))
                        imported = [o for o in bpy.context.scene.objects if o not in before_objs and o.type == "MESH"]
                        proto_cache[pid] = imported
                        for po in imported:
                            po.hide_render = True
                            po.hide_viewport = True
                    px, py, pz = item["pos"]
                    yaw_rad = math.radians(float(item["yaw_deg"]))
                    sc = float(item["scale"])
                    for po in proto_cache[pid]:
                        inst = po.copy()
                        inst.data = po.data
                        inst.hide_render = False
                        inst.hide_viewport = False
                        inst.location = (px, py, pz)
                        inst.rotation_euler = (0.0, 0.0, yaw_rad)
                        inst.scale = (sc, sc, sc)
                        bpy.context.collection.objects.link(inst)

            scene = bpy.context.scene
            scene.render.resolution_x = tile_w
            scene.render.resolution_y = tile_h
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "PNG"
            cam, dist = setup_proof_studio(scene, center, radius, span_z, scans, samples=samples)
            after_p = proof_dir / f"{aid}_after.png"
            scene.render.filepath = str(after_p)
            bpy.ops.render.render(write_still=True)

            # Rear/opposite 3/4 view for 360-degree craftsmanship audit
            az = math.radians(48.0)
            el = math.radians(20.0)
            cam_pos = Vector((
                center.x + dist * math.cos(el) * math.cos(az),
                center.y + dist * math.cos(el) * math.sin(az),
                center.z + dist * math.sin(el) + span_z * 0.06,
            ))
            cam.location = cam_pos
            cam.rotation_euler = (center - cam_pos).to_track_quat("-Z", "Y").to_euler()
            rear_p = proof_dir / f"{aid}_after_rear.png"
            scene.render.filepath = str(rear_p)
            bpy.ops.render.render(write_still=True)

            smeta = json.loads((after_dir / "source.json").read_text(encoding="utf8"))
            pcount = 0
            if smeta.get("props") and Path(smeta["props"]).is_file():
                pcount = json.loads(Path(smeta["props"]).read_text(encoding="utf8"))["count"]
            sz = (np.array(smeta["bounds_z_up"][1]) - np.array(smeta["bounds_z_up"][0])).tolist()
            tiles.append({
                "id": aid, "before": str(before_p), "after": str(after_p), "rear": str(rear_p),
                "triangles": smeta["triangles"], "props": pcount, "size": sz,
            })

    sheet_path = proof_dir / "lot_b2b_before_after_proof.png"
    manifest_p = proof_dir / "_tiles.json"
    manifest_p.write_text(json.dumps({"tile_w": tile_w, "tile_h": tile_h, "tiles": tiles,
                                      "sheet": str(sheet_path),
                                      "extra": str(extra_copy) if extra_copy else None}, indent=2), encoding="utf8")
    stitch_code = (
        "import json, sys; from pathlib import Path; from PIL import Image, ImageDraw\n"
        "cfg = json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))\n"
        "W, H, hdr = cfg['tile_w'], cfg['tile_h'], 36\n"
        "rows = cfg['tiles']\n"
        "sheet = Image.new('RGB', (W * 3, (H + hdr) * len(rows)), (24, 27, 31))\n"
        "draw = ImageDraw.Draw(sheet)\n"
        "for r, t in enumerate(rows):\n"
        "    y0 = r * (H + hdr)\n"
        "    sz = t['size']\n"
        "    lbls = [\n"
        "        f\"BEFORE (Legacy Tripo): {t['id']}\",\n"
        "        f\"AFTER AAA Front 3/4: {t['id']} | {t['triangles']} tris | {t['props']} 3D flora | {sz[0]:.2f}x{sz[1]:.2f}x{sz[2]:.2f}m\",\n"
        "        f\"AFTER AAA Rear 3/4: {t['id']} (360-deg audit)\",\n"
        "    ]\n"
        "    for c, (k, lbl) in enumerate(zip(('before', 'after', 'rear'), lbls)):\n"
        "        im = Image.open(t[k]).convert('RGB')\n"
        "        sheet.paste(im, (c * W, y0 + hdr))\n"
        "        draw.rectangle([c * W, y0, (c + 1) * W - 1, y0 + hdr - 1], fill=(32, 37, 43))\n"
        "        draw.text((c * W + 12, y0 + 11), lbl, fill=(235, 238, 240))\n"
        "sheet.save(cfg['sheet'])\n"
        "if cfg['extra']:\n"
        "    Path(cfg['extra']).parent.mkdir(parents=True, exist_ok=True)\n"
        "    sheet.save(cfg['extra'])\n"
        "print('[PROOF] Stitched contact sheet:', cfg['sheet'], flush=True)\n"
    )
    py_exe = Path(r"C:\Python313\python.exe")
    subprocess.run([str(py_exe), "-c", stitch_code, str(manifest_p)], check=True)
    return sheet_path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT_DEFAULT)
    p.add_argument("--scans", type=Path, default=SCANS_DEFAULT)
    p.add_argument("--prop-bank", type=Path, default=PROP_BANK_DEFAULT)
    p.add_argument("--only", type=str, default=None, help="Comma-separated asset IDs to build")
    p.add_argument("--proof", action="store_true", help="Render Cycles BEFORE vs AFTER proof contact sheet")
    p.add_argument("--proof-only", action="store_true", help="Skip building and only render proof contact sheet")
    p.add_argument("--proof-out", type=Path, default=None, help="Optional extra path for contact sheet copy")
    p.add_argument("--samples", type=int, default=64, help="Cycles OPTIX samples for proof renders")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = p.parse_args(argv)

    ids = ASSET_ORDER if not a.only else [x.strip() for x in a.only.split(",") if x.strip()]
    for aid in ids:
        if aid not in ASSET_SPECS:
            raise ValueError(f"Unknown Lot B2b asset: {aid}. Expected one of {ASSET_ORDER}")

    reports = {}
    if not a.proof_only:
        for aid in ids:
            reports[aid] = build_asset(aid, a.out, a.scans, a.prop_bank)
        summary_path = a.out / "b2b_audit.json"
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf8")
        print(f"[DONE] Built & audited {len(reports)} Lot B2b assets -> {summary_path}", flush=True)

    if a.proof or a.proof_only:
        render_proof_sheet(ids, a.out, a.scans, a.prop_bank, samples=a.samples, extra_copy=a.proof_out)


if __name__ == "__main__":
    main()
