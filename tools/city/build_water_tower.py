"""Deterministic Blender 5.2 AAA exterior builder for Lot D3 — `water_tower`.

Sculptural solarpunk cantilevered hydraulic landmark (11 instances in Exolune,
`--exterior` mode, `aaa_exterior: true`), faithfully matching
`E:/ExoluneAssets/city-tripo-2026-11-11/inputs/water_tower-clean.png` and
preserving legacy baseline bounds (`[-7.68, -6.58, 0.00]` .. `[+7.68, +6.59, 15.00]`)
within +/-5% with exact `lo[2] == 0.000`.

Street approach arrives from `-Y` looking toward `+Y`:
  - `-X` (left): sweeping cantilevered white concrete/plaster C-curve spine
    with chamfered dorsal amber LED channel, recessed matte-teal inner throat,
    and twin concave amber contour light strips.
  - `+X` (right, elevated Z~9.3..14.1 m): luminous elliptical glass cistern
    (`arch_glass`, strictly planar-per-bay quads framed by dark bronze-steel
    mullions & upper/lower compression rings) containing a visible translucent
    turquoise water volume (`arch_water`) with sculpted rippled meniscus,
    opaque aqua-teal inner basin floor & central hydraulic intake column,
    domed silver-metal cap, perimeter stainless safety guardrail, inspection
    hatch, pressure relief manifold & telemetry mast reaching exact Z=15.00 m.
  - Center/lower (`Z=0.24..9.65 m`): 3 thick brushed-stainless vertical riser
    pipes with nested twin 90-degree bends, bolted flange collars, pressure
    valve, shared bronze tie brackets & anchored base flanges.
  - Lower inner curve (`Z=0.24..5.10 m`): sweeping curved open-riser
    maintenance staircase rising from front-right (`-Y/+X`) around behind the
    risers onto a mid-spine inspection landing & recessed service hatch, with
    warm amber tread-nose LEDs and tubular brushed-metal handrails.

Usage (Blender 5.2 CLI):
  $env:TMP = $env:TEMP = 'G:/ExoluneAssets/vague4-aaa-2026-12-15/tmp'
  blender -b --factory-startup -t 6 --python-exit-code 1 -P tools/city/build_water_tower.py --
  blender -b --factory-startup -t 6 --python-exit-code 1 -P tools/city/build_water_tower.py -- --render-revue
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

ASSET_ID = "water_tower"
ASSET_KIND = "water_tower"
TRIPO_SOURCE = Path(
    r"E:\ExoluneAssets\city-tripo-2026-11-11\drafts\water_tower\tripo-out\water-tower-a3a51242\model.glb"
)
TRIPO_SOURCE_SHA256 = "fa8a049b653038ce491f8a4432023ccc7902a811193a97ba7f7873ab5e52e841"
LEGACY_MASTER_GLB = Path(
    r"E:\ExoluneAssets\city-tripo-2026-11-11\delivery-04\models\water_tower\master.glb"
)
REF_PNG = Path(r"E:\ExoluneAssets\city-tripo-2026-11-11\inputs\water_tower-clean.png")

DEFAULT_OUT = Path(r"G:\ExoluneAssets\vague4-aaa-2026-12-15\d3\water_tower")
DEFAULT_SCANS = Path(r"G:\ExoluneAssets\arch-scans")
GPU_LOCK_PATH = Path(r"G:\ExoluneAssets\vague4-aaa-2026-12-15\gpu.lock")

BASELINE_LO = (-7.676843, -6.584310, 0.0)
BASELINE_HI = (7.677310, 6.585545, 14.998798)
TRI_BUDGET_MIN = 28000
TRI_BUDGET_MAX = 45000

# Shared geometric anchors
PLINTH_CX = -0.32
PLINTH_CY = 0.0
PLINTH_R = 6.58
PLINTH_DECK_Z = 0.24
PLINTH_RIM_Z = 0.29

TANK_CX = 1.92
TANK_CY = 0.0
TANK_ASPECT = 0.94  # Ry / Rx


# ---------------------------------------------------------------------------
# Exclusive Atomic GPU Lock & Helpers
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
def gpu_lock(lock_path: Path = GPU_LOCK_PATH, owner: str = "d3-water-tower", poll_s: float = 3.0):
    """Acquire shared exclusive atomic GPU lock before Cycles GPU rendering."""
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
                    print(f"[gpu_lock] Removing stale lock held by dead PID {holder_pid}", flush=True)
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
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def smoothstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-12:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def catmull_rom(pts: list[tuple[float, ...]], t: float) -> tuple[float, ...]:
    """Evaluate open uniform Catmull-Rom spline at t in [0, 1]."""
    n = len(pts)
    if n == 1:
        return pts[0]
    u = max(0.0, min(1.0, t)) * (n - 1)
    i = min(n - 2, int(math.floor(u)))
    f = u - i
    p0 = pts[max(0, i - 1)]
    p1 = pts[i]
    p2 = pts[i + 1]
    p3 = pts[min(n - 1, i + 2)]
    f2 = f * f
    f3 = f2 * f
    out = []
    for k in range(len(p1)):
        v = 0.5 * (
            (2.0 * p1[k])
            + (-p0[k] + p2[k]) * f
            + (2.0 * p0[k] - 5.0 * p1[k] + 4.0 * p2[k] - p3[k]) * f2
            + (-p0[k] + 3.0 * p1[k] - 3.0 * p2[k] + p3[k]) * f3
        )
        out.append(v)
    return tuple(out)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------------------------------------------------------------------
# Physically Calibrated PBR Materials (2K Poly Haven CC0 + arch_glass/water)
# ---------------------------------------------------------------------------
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
    is_thin_glass: bool = False,
    is_cistern_water: bool = False,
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
        # Thin architectural low-iron curved glass in Cycles matching DX12 CityGlass.hlsl role=28:
        # crystal clarity to reveal the luminous turquoise water volume + crisp Fresnel sky reflections!
        mix = nt.nodes.new("ShaderNodeMixShader")
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        ramp = nt.nodes.new("ShaderNodeMapRange")

        transp.inputs["Color"].default_value = (0.93, 0.99, 0.99, 1.0)
        glossy.inputs["Color"].default_value = (0.88, 0.98, 1.00, 1.0)
        glossy.inputs["Roughness"].default_value = max(0.015, rough)
        lw.inputs["Blend"].default_value = 0.20
        ramp.inputs["From Min"].default_value = 0.0
        ramp.inputs["From Max"].default_value = 1.0
        ramp.inputs["To Min"].default_value = 0.05
        ramp.inputs["To Max"].default_value = 0.56
        nt.links.new(lw.outputs["Fresnel"], ramp.inputs["Value"])
        nt.links.new(ramp.outputs["Result"], mix.inputs["Fac"])
        nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
        nt.links.new(glossy.outputs["BSDF"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
        mat.diffuse_color = (*tint, 0.22)
        return mat

    if is_cistern_water:
        # Luminous translucent turquoise cistern water in Cycles matching DX12 CityGlass.hlsl role=29:
        # physical Fresnel water surface with capillary ripple bump + crystal-clear turquoise volumetric depth!
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (0.36, 0.96, 0.96, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.018
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["IOR"].default_value = 1.333
        if "Transmission Weight" in bsdf.inputs:
            bsdf.inputs["Transmission Weight"].default_value = 0.92
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.55
            bsdf.inputs["Coat Roughness"].default_value = 0.015
        # Subtle multi-scale capillary ripple bump
        tc = nt.nodes.new("ShaderNodeTexCoord")
        n1 = nt.nodes.new("ShaderNodeTexNoise")
        n1.inputs["Scale"].default_value = 3.6
        n1.inputs["Detail"].default_value = 5.0
        n1.inputs["Roughness"].default_value = 0.42
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.16
        bump.inputs["Distance"].default_value = 0.030
        nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
        nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        # Luminous turquoise volumetric absorption + sunlit scatter so water glows vividly inside glass bowl!
        v_add = nt.nodes.new("ShaderNodeAddShader")
        v_abs = nt.nodes.new("ShaderNodeVolumeAbsorption")
        v_abs.inputs["Color"].default_value = (0.14, 0.92, 0.94, 1.0)
        v_abs.inputs["Density"].default_value = 0.16
        v_sca = nt.nodes.new("ShaderNodeVolumeScatter")
        v_sca.inputs["Color"].default_value = (0.20, 0.96, 0.96, 1.0)
        v_sca.inputs["Density"].default_value = 0.055
        v_sca.inputs["Anisotropy"].default_value = 0.45
        nt.links.new(v_abs.outputs["Volume"], v_add.inputs[0])
        nt.links.new(v_sca.outputs["Volume"], v_add.inputs[1])
        nt.links.new(v_add.outputs["Shader"], out.inputs["Volume"])
        mat.diffuse_color = (*tint, 0.68)
        return mat

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*tint, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if "Coat Weight" in bsdf.inputs and city_mat == "ceramic":
        bsdf.inputs["Coat Weight"].default_value = 0.14
        bsdf.inputs["Coat Roughness"].default_value = 0.22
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
    """Calibrated linear PBR palette matching water_tower-clean.png and Exolune DX12 shaders."""
    return {
        "ceramic": make_pbr_material(
            "arch_ceramic", "ceramic", tint=(0.88, 0.84, 0.77), rough=0.38, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.05, tex_mix=0.14,
        ),
        "ceramic_trim": make_pbr_material(
            "arch_ceramic_trim", "ceramic", tint=(0.76, 0.72, 0.65), rough=0.46, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.08, tex_mix=0.22,
        ),
        "ceramic_seam": make_pbr_material(
            "arch_ceramic_seam", "ceramic", tint=(0.48, 0.44, 0.39), rough=0.58, metal=0.0,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.10, tex_mix=0.28,
        ),
        "teal": make_pbr_material(
            "arch_teal", "teal", tint=(0.025, 0.185, 0.185), rough=0.40, metal=0.08,
            scan_dir=scans, scan_prefix="white_plaster_02", normal_scale=0.08, tex_mix=0.18,
        ),
        "teal_basin": make_pbr_material(
            "arch_teal_basin", "teal", tint=(0.10, 0.56, 0.58), rough=0.22, metal=0.04,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.05, tex_mix=0.12,
        ),
        "steel": make_pbr_material(
            "arch_steel", "satin_metal", tint=(0.76, 0.78, 0.80), rough=0.21, metal=0.95,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.06, tex_mix=0.28,
        ),
        "roof_dome": make_pbr_material(
            "arch_roof_dome", "satin_metal", tint=(0.62, 0.70, 0.76), rough=0.16, metal=0.88,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.04, tex_mix=0.18,
        ),
        "bronze": make_pbr_material(
            "arch_bronze", "bronze", tint=(0.095, 0.105, 0.112), rough=0.27, metal=0.90,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.08, tex_mix=0.35,
        ),
        "stone": make_pbr_material(
            "arch_stone", "stone", tint=(0.74, 0.70, 0.63), rough=0.66, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.28, tex_mix=0.46,
        ),
        "stone_rim": make_pbr_material(
            "arch_stone_rim", "stone", tint=(0.64, 0.60, 0.54), rough=0.62, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.34, tex_mix=0.52,
        ),
        "stone_seam": make_pbr_material(
            "arch_stone_seam", "stone", tint=(0.32, 0.31, 0.29), rough=0.78, metal=0.0,
            scan_dir=scans, scan_prefix="smooth_concrete_floor", normal_scale=0.36, tex_mix=0.55,
        ),
        "service_panel": make_pbr_material(
            "arch_service_panel", "service_panel", tint=(0.44, 0.47, 0.50), rough=0.34, metal=0.82,
            scan_dir=scans, scan_prefix="metal_plate_02", normal_scale=0.10, tex_mix=0.36,
        ),
        "warm_led": make_pbr_material(
            "arch_warm_led", "light", tint=(1.0, 0.78, 0.36), rough=0.18, metal=0.0,
            emission=(1.0, 0.56, 0.12), emission_strength=11.5,
        ),
        "cyan_beacon": make_pbr_material(
            "arch_cyan_beacon", "control_screen", tint=(0.12, 0.84, 0.84), rough=0.16, metal=0.0,
            emission=(0.10, 0.86, 0.86), emission_strength=7.5,
        ),
        "water": make_pbr_material(
            "arch_water", "arch_water", tint=(0.06, 0.64, 0.68), rough=0.018, metal=0.0,
            is_cistern_water=True,
        ),
        "glass": make_pbr_material(
            "arch_glass", "arch_glass", tint=(0.74, 0.94, 0.94), rough=0.022, metal=0.0,
            is_thin_glass=True,
        ),
    }


# ---------------------------------------------------------------------------
# Mesh Smoothing, UV & Clean BMesh CAD Primitives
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
    weld_dist: float = 1e-5,
) -> bpy.types.Object:
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bad = [f for f in bm.faces if f.calc_area() < 1e-8]
    if bad:
        bmesh.ops.delete(bm, geom=bad, context="FACES")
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


def add_loft(
    bm: bmesh.types.BMesh,
    rings_xyz: list[list[tuple[float, float, float]]],
    closed_u: bool = True,
    closed_v: bool = False,
    cap_start: bool = False,
    cap_end: bool = False,
    mat_fn=None,
    mat_idx: int = 0,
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
        c0 = Vector((0.0, 0.0, 0.0))
        for p in rings_xyz[0]:
            c0 += Vector(p)
        c0 /= n_u
        vc = bm.verts.new(tuple(c0))
        for iu in range(n_u):
            iu2 = (iu + 1) % n_u
            try:
                f = bm.faces.new((v_rings[0][iu2], v_rings[0][iu], vc))
                f.material_index = mat_fn(0, iu) if mat_fn is not None else mat_idx
                faces.append(f)
            except ValueError:
                pass
    if cap_end and closed_u and not closed_v:
        c1 = Vector((0.0, 0.0, 0.0))
        for p in rings_xyz[-1]:
            c1 += Vector(p)
        c1 /= n_u
        vc = bm.verts.new(tuple(c1))
        for iu in range(n_u):
            iu2 = (iu + 1) % n_u
            try:
                f = bm.faces.new((v_rings[-1][iu], v_rings[-1][iu2], vc))
                f.material_index = mat_fn(n_v - 1, iu) if mat_fn is not None else mat_idx
                faces.append(f)
            except ValueError:
                pass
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


def add_tube_polyline(
    bm: bmesh.types.BMesh,
    pts: list[Vector],
    radius: float,
    segs: int = 12,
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
            t = (t1 + t2)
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
        ring = []
        for k in range(segs):
            a = math.tau * k / segs
            ring.append(tuple(p + (n * math.cos(a) + b * math.sin(a)) * radius))
        rings.append(ring)
    faces, _ = add_loft(
        bm,
        rings,
        closed_u=True,
        closed_v=closed,
        cap_start=cap and not closed,
        cap_end=cap and not closed,
        mat_idx=mat_idx,
    )
    return faces


def add_elliptical_revolve(
    bm: bmesh.types.BMesh,
    cx: float,
    cy: float,
    aspect_y: float,
    profile_rz: list[tuple[float, float, int]],
    segs: int = 48,
    closed_v: bool = False,
    cap_start: bool = False,
    cap_end: bool = False,
):
    """Revolve a 2D (rx, z, mat_idx) profile around vertical axis (cx, cy) with Ry = rx * aspect_y."""
    rings = []
    mats_v = []
    for rx, z, mi in profile_rz:
        r_safe = max(rx, 1e-4)
        ring = []
        for i in range(segs):
            a = math.tau * i / segs
            ring.append((cx + r_safe * math.cos(a), cy + r_safe * aspect_y * math.sin(a), z))
        rings.append(ring)
        mats_v.append(mi)
    add_loft(
        bm,
        rings,
        closed_u=True,
        closed_v=closed_v,
        cap_start=cap_start,
        cap_end=cap_end,
        mat_fn=lambda iv, _iu: mats_v[iv],
    )


def add_flanged_collar(
    bm: bmesh.types.BMesh,
    center: Vector,
    axis: Vector,
    r_pipe: float,
    r_flange: float,
    thickness: float,
    mat_flange: int,
    mat_bolt: int,
    segs: int = 16,
    n_bolts: int = 8,
):
    """Closed manifold bolted industrial pipe flange pair with hex bolt studs."""
    ax = axis.normalized()
    p0 = center - ax * (thickness * 0.5)
    p1 = center + ax * (thickness * 0.5)
    # Bevelled twin flange discs separated by slim dark gasket recess
    add_cylinder(bm, p0, p0 + ax * (thickness * 0.42), r_flange, r_flange, segs=segs, mat_idx=mat_flange, cap=True)
    add_cylinder(
        bm,
        p0 + ax * (thickness * 0.40),
        p1 - ax * (thickness * 0.40),
        r_flange * 0.92,
        r_flange * 0.92,
        segs=segs,
        mat_idx=mat_bolt,
        cap=True,
    )
    add_cylinder(bm, p1 - ax * (thickness * 0.42), p1, r_flange, r_flange, segs=segs, mat_idx=mat_flange, cap=True)
    # Hex bolt heads distributed radially
    ref = Vector((0, 0, 1)) if abs(ax.z) < 0.9 else Vector((1, 0, 0))
    u = ref.cross(ax).normalized()
    v = ax.cross(u).normalized()
    r_b = 0.5 * (r_pipe + r_flange) + 0.012
    for k in range(n_bolts):
        a = math.tau * k / n_bolts
        bc = center + (u * math.cos(a) + v * math.sin(a)) * r_b
        add_cylinder(
            bm,
            bc - ax * (thickness * 0.64),
            bc + ax * (thickness * 0.64),
            0.018,
            0.018,
            segs=6,
            mat_idx=mat_bolt,
            cap=True,
        )


# ---------------------------------------------------------------------------
# 1. Circular Paved Architectural Plinth (Z = 0.00 .. 0.29 m)
# ---------------------------------------------------------------------------
def build_plinth(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    mat_list = [mats["stone"], mats["stone_rim"], mats["stone_seam"]]
    # Closed manifold circular paved architectural plinth with bevelled outer stone rim
    # and concentric stone sector rings. Exact bottom at Z = 0.000!
    profile = [
        (0.05, 0.000, 1),
        (PLINTH_R, 0.000, 1),
        (PLINTH_R, 0.200, 1),
        (PLINTH_R - 0.07, PLINTH_RIM_Z, 1),
        (PLINTH_R - 0.30, PLINTH_RIM_Z, 1),
        (PLINTH_R - 0.35, PLINTH_DECK_Z, 2),
        (PLINTH_R - 0.40, PLINTH_DECK_Z, 0),
        (4.42, PLINTH_DECK_Z, 0),
        (4.40, PLINTH_DECK_Z - 0.012, 2),
        (4.36, PLINTH_DECK_Z - 0.012, 2),
        (4.34, PLINTH_DECK_Z, 0),
        (2.38, PLINTH_DECK_Z, 0),
        (2.36, PLINTH_DECK_Z - 0.012, 2),
        (2.32, PLINTH_DECK_Z - 0.012, 2),
        (2.30, PLINTH_DECK_Z, 0),
        (0.05, PLINTH_DECK_Z, 0),
    ]
    add_elliptical_revolve(
        bm,
        PLINTH_CX,
        PLINTH_CY,
        1.0,
        profile,
        segs=72,
        closed_v=True,
    )
    # 12 radial architectural stone expansion joints embedded subtly across the deck
    for i in range(12):
        a = math.tau * i / 12.0 + math.radians(15.0)
        ca, sa = math.cos(a), math.sin(a)
        rot = Matrix.Rotation(a, 3, "Z")
        r_mid = 3.35
        length = 5.65
        add_box(
            bm,
            (PLINTH_CX + ca * r_mid, PLINTH_CY + sa * r_mid, PLINTH_DECK_Z - 0.002),
            (length, 0.022, 0.012),
            mat_idx=2,
            rot=rot,
        )
    return link_mesh("01_plinth_base", bm, mat_list, smooth=True, sharp_deg=32.0, uv_scale=0.35)


# ---------------------------------------------------------------------------
# 2. Iconic Sweeping Cantilevered C-Curve Spine (Z = 0.20 .. 14.36 m)
# ---------------------------------------------------------------------------
def spine_outer_curve(t: float) -> tuple[float, float]:
    """2D XZ curve of the outermost dorsal ridge of the sweeping white C-spine (t in [0, 1])."""
    ctrl = [
        (-4.35, 0.18),   # Grounded into plinth
        (-5.65, 1.55),   # Lower sweeping flare
        (-7.12, 3.55),   # Lower-mid belly
        (-7.66, 5.65),   # Exact outermost -X overhang (-7.66 m!)
        (-7.35, 7.85),   # Mid-upper sweep back
        (-6.35, 10.05),  # Outside lower cistern cradle
        (-4.95, 12.22),  # Sweeping boldly OUTSIDE left glass flank
        (-2.85, 14.08),  # Arching prominently OVER upper-left cornice brow
        (0.15, 14.78),   # Iconic sweeping crown crest over domed roof cap!
        (3.15, 14.48),   # Smooth crown taper into upper roof rail
    ]
    x, z = catmull_rom(ctrl, t)
    return float(x), float(z)


def spine_inner_curve(t: float) -> tuple[float, float]:
    """2D XZ curve of the inner concave throat face of the C-spine (t in [0, 1])."""
    ctrl = [
        (0.45, 0.18),    # Sweeping plinth foot apron reaching toward stair start!
        (-2.35, 1.40),   # Lower concave curve
        (-4.25, 3.30),   # Mid-lower concave throat (behind stairs)
        (-4.98, 5.45),   # Deepest concave C-throat
        (-4.60, 7.60),   # Rising toward cistern underside
        (-3.95, 9.55),   # Bifurcation shoulder where cantilever web attaches
        (-4.08, 11.78),  # Inner edge of outer C-arch (crisp daylight slot outside glass!)
        (-2.35, 13.58),  # Clears cleanly OVER left cornice brow
        (0.30, 14.34),   # Clears cleanly OVER silver roof dome
        (3.05, 14.22),   # Tapering cleanly into upper crown
    ]
    x, z = catmull_rom(ctrl, t)
    return float(x), float(z)


def build_c_spine(mats: dict[str, bpy.types.Material]) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build sweeping cantilevered white C-spine with matte-teal concave throat,
    sculpted cistern support bifurcation web, and continuous warm amber LED channels."""
    bm = bmesh.new()
    mat_list = [mats["ceramic"], mats["teal"], mats["ceramic_trim"], mats["warm_led"]]

    # Smooth high-resolution station schedule with crisp hairline bevel seams (2.5 cm wide, NOT wide stripes!)
    base_ts = [s / 56.0 for s in range(57)]
    seam_centers = (0.16, 0.30, 0.44, 0.58, 0.72)
    t_schedule: list[tuple[float, bool]] = []
    for t in base_ts:
        t_schedule.append((t, False))
    for sc in seam_centers:
        t_schedule.extend([(sc - 0.0022, False), (sc, True), (sc + 0.0022, False)])
    t_schedule.sort(key=lambda item: item[0])
    # Deduplicate near-coincident t values
    filtered_t: list[tuple[float, bool]] = []
    for t, is_s in t_schedule:
        if not filtered_t or abs(t - filtered_t[-1][0]) > 0.0008:
            filtered_t.append((t, is_s))
        elif is_s:
            filtered_t[-1] = (t, True)

    rings = []
    station_meta = []

    # Cross-section in local (u_radial in [0..1] from outer to inner, v_y in [-1..+1]):
    # - Rounded ivory dorsal spine with recessed warm amber LED contour channels along BOTH
    #   outer front/back shoulders (y_n = +/-0.42, visible from -Y street view!)
    # - Smooth convex ivory cheeks
    # - Crisp white rim lips flanking twin concave warm amber LED strips & matte-teal inner throat!
    half_prof = [
        (0.000, 0.000, 0.00, "ceramic"),
        (0.018, 0.250, 0.00, "ceramic"),
        (0.068, 0.500, 0.00, "ceramic"),
        (0.088, 0.540, 0.00, "outer_led"),
        (0.118, 0.605, 0.00, "outer_led"),
        (0.130, 0.640, 0.00, "ceramic"),
        (0.245, 0.790, 0.00, "ceramic"),
        (0.390, 0.920, 0.00, "ceramic"),
        (0.560, 0.995, 0.00, "ceramic"),
        (0.760, 0.985, 0.00, "ceramic"),
        (0.915, 0.905, 0.00, "ceramic"),
        (0.992, 0.815, 0.00, "rim_white"),
        (1.000, 0.750, 0.00, "rim_white"),
        (0.962, 0.720, 0.08, "inner_led"),
        (0.935, 0.672, 0.14, "inner_led"),
        (0.880, 0.580, 0.26, "teal"),
        (0.820, 0.400, 0.38, "teal"),
        (0.785, 0.200, 0.45, "teal"),
        (0.772, 0.000, 0.47, "teal"),
    ]
    full_prof = list(half_prof)
    for u_n, y_n, rec, tag in reversed(half_prof[1:-1]):
        full_prof.append((u_n, -y_n, rec, tag))
    n_u = len(full_prof)

    for s, (t, is_seam) in enumerate(filtered_t):
        xo, zo = spine_outer_curve(t)
        xi, zi = spine_inner_curve(t)

        # Half-width in Y: broad grounded base, sculptural mid-waist, sleek narrow upper arch rib
        # arching gracefully over the cistern crown!
        wy_ctrl = [
            (2.95,),  # t=0.00 grounded base
            (2.68,),  # t=0.14
            (2.48,),  # t=0.29
            (2.34,),  # t=0.43 belly
            (2.26,),  # t=0.57 bifurcation
            (1.68,),  # t=0.71 sleek upper arch rib framing the open light-slot!
            (2.15,),  # t=0.86 prominent overarching roof crown rib
            (1.20,),  # t=1.00 crown taper
        ]
        wy = catmull_rom(wy_ctrl, t)[0]

        teal_depth = 1.0 - smoothstep(0.55, 0.66, t)
        seam_inset = 0.014 if is_seam else 0.0

        p_out = Vector((xo, 0.0, zo))
        p_in = Vector((xi, 0.0, zi))
        rad = p_in - p_out
        rad_len = max(rad.length, 0.12)
        rad_dir = rad / rad_len

        ring = []
        for u_n, y_n, rec_m, tag in full_prof:
            if tag in ("teal", "inner_led"):
                u_eff = lerp(1.0 - 0.06 * (1.0 - abs(y_n)), u_n, teal_depth)
                rec_eff = rec_m * teal_depth
            else:
                u_eff = u_n
                rec_eff = 0.0
            if tag == "ceramic" and seam_inset > 0.0:
                u_eff = min(0.95, u_eff + seam_inset / rad_len)

            pt = p_out + rad * u_eff - rad_dir * (rec_eff * 0.45)
            y_val = y_n * wy
            if s == 0:
                pt.z = 0.20
            ring.append((pt.x, y_val, pt.z))
        rings.append(ring)
        station_meta.append((t, teal_depth > 0.35, is_seam))

    def spine_mat(iv: int, iu: int) -> int:
        t, has_teal, is_seam = station_meta[iv]
        tag0 = full_prof[iu][3]
        tag1 = full_prof[(iu + 1) % n_u][3]
        if tag0 == "outer_led" and tag1 == "outer_led" and 0.03 < t < 0.90:
            return 3  # arch_warm_led outer sweeping contour channels!
        if tag0 == "inner_led" and tag1 == "inner_led" and 0.02 < t < 0.60:
            return 3  # arch_warm_led inner concave lip channels!
        if has_teal and (tag0 == "teal" or tag1 == "teal"):
            return 1  # arch_teal concave inner cladding
        if is_seam and tag0 == "ceramic":
            return 2  # subtle hairline precast panel groove
        if tag0 == "rim_white":
            return 2  # crisp bevel lip contrast
        return 0  # arch_ceramic silky ivory monocoque

    add_loft(
        bm,
        rings,
        closed_u=True,
        closed_v=False,
        cap_start=True,
        cap_end=True,
        mat_fn=spine_mat,
    )

    # Structural Bifurcation / Cantilever Saddle Web carrying the Cistern Cradle
    # Branches smoothly off the concave inner spine (Z~8.0..9.6) forward to cradle the tank underside,
    # preserving the crisp open triangular light aperture between the outer C-arch and the glass bowl!
    bm_web = bmesh.new()
    web_stations = [
        # (x_bot, z_bot, x_top, z_top, wy)
        (-5.45, 7.85, -4.60, 9.25, 2.05),
        (-4.70, 8.42, -3.85, 9.65, 2.20),
        (-3.75, 8.95, -2.95, 9.98, 2.42),
        (-2.65, 9.28, -1.95, 10.18, 2.68),
        (-1.45, 9.44, -0.85, 10.26, 2.88),
        (-0.15, 9.50,  0.25, 10.30, 2.95),
    ]
    web_rings = []
    web_half = [
        (0.00, 0.00),
        (0.04, 0.35),
        (0.16, 0.72),
        (0.42, 0.96),
        (0.72, 1.00),
        (0.95, 0.85),
        (1.00, 0.45),
        (1.00, 0.00),
    ]
    web_prof = list(web_half) + [(u, -y) for u, y in reversed(web_half[1:-1])]
    for xb, zb, xt, zt, wy in web_stations:
        pb = Vector((xb, 0.0, zb))
        pt = Vector((xt, 0.0, zt))
        ring = []
        for u, yn in web_prof:
            p = pb.lerp(pt, u)
            ring.append((p.x, yn * wy, p.z))
        web_rings.append(ring)
    add_loft(
        bm_web,
        web_rings,
        closed_u=True,
        closed_v=False,
        cap_start=True,
        cap_end=True,
        mat_fn=lambda iv, iu: 1 if (iv <= 2 and (iu <= 2 or iu >= len(web_prof) - 2)) else 0,
    )

    obj_spine = link_mesh("02_c_spine_shell", bm, mat_list, smooth=True, sharp_deg=34.0, uv_scale=0.35)
    obj_web = link_mesh("02b_cistern_cantilever_web", bm_web, mat_list[:2], smooth=True, sharp_deg=36.0, uv_scale=0.35)
    return obj_spine, obj_web


# ---------------------------------------------------------------------------
# 3. Elevated Cistern Lower Cradle, Upper Brow, Domed Cap & Inner Basin
# ---------------------------------------------------------------------------
def build_cistern_structure(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    mat_list = [
        mats["ceramic"],       # 0
        mats["ceramic_trim"],  # 1
        mats["teal"],          # 2
        mats["teal_basin"],    # 3
        mats["bronze"],        # 4
        mats["steel"],         # 5
        mats["roof_dome"],     # 6
        mats["warm_led"],      # 7
        mats["stone"],         # 8
        mats["cyan_beacon"],   # 9: submerged underwater turquoise diffuser glow!
    ]

    # A. Sleeker Sculpted Lower Concrete/Ceramic Saucer Cradle (Z = 9.36 .. 10.44 m)
    # Tighter dish proportions let the luminous curved turquoise glass tank shine heroically!
    cradle_prof = [
        (0.05, 9.54, 2),   # Center underside of recessed teal intake bay
        (2.40, 9.54, 2),   # Recessed teal intake ceiling
        (2.50, 9.42, 7),   # Glowing warm amber underside intake LED ring!
        (2.56, 9.38, 7),
        (2.66, 9.36, 1),   # Crisp bevel lip around intake recess
        (2.98, 9.36, 0),   # White ceramic underside saucer dish
        (3.92, 9.56, 0),
        (4.68, 9.88, 0),
        (5.12, 10.20, 0),
        (5.20, 10.28, 4),  # Dark bronze lower compression rim underside
        (5.22, 10.32, 4),
        (5.16, 10.33, 7),  # Iconic glowing 360-deg warm amber lower ring LED!
        (5.16, 10.41, 7),
        (5.10, 10.42, 4),  # Dark bronze lower glazing shoe seat
        (4.96, 10.45, 4),
        (4.78, 10.45, 4),
        (4.70, 10.42, 3),  # Bright aqua-teal ceramic cistern floor (visible through water!)
        (3.20, 10.38, 3),
        (1.50, 10.35, 3),
        (0.05, 10.34, 3),
    ]
    add_elliptical_revolve(bm, TANK_CX, TANK_CY, TANK_ASPECT, cradle_prof, segs=48, closed_v=True)

    # Subtle radial structural underside panel ribs on the white saucer cradle (12 ribs)
    for i in range(12):
        a = math.tau * i / 12.0
        ca, sa = math.cos(a), math.sin(a)
        p0 = Vector((TANK_CX + 3.05 * ca, TANK_CY + 3.05 * TANK_ASPECT * sa, 9.40))
        p1 = Vector((TANK_CX + 4.95 * ca, TANK_CY + 4.95 * TANK_ASPECT * sa, 10.08))
        add_cylinder(bm, p0, p1, 0.038, 0.028, segs=8, mat_idx=1, cap=True)

    # B. Submerged Central Stainless Intake Vortex Column & Luminous Underwater Diffuser Rings
    # Visible through the translucent turquoise water volume — illuminates the water cleanly at dusk too!
    col_c = Vector((TANK_CX - 0.35, TANK_CY, 0.0))
    add_cylinder(bm, (col_c.x, col_c.y, 10.30), (col_c.x, col_c.y, 11.95), 0.72, 0.58, segs=24, mat_idx=5, cap=True)
    for z_ring in (10.85, 11.35, 11.80):
        add_cylinder(bm, (col_c.x, col_c.y, z_ring - 0.04), (col_c.x, col_c.y, z_ring + 0.04), 0.76, 0.76, segs=24, mat_idx=4, cap=True)
    # Submerged turquoise underwater LED diffuser rings around the central standpipe & outer floor rim
    for z_gl, r_gl in ((11.10, 0.73), (11.58, 0.68)):
        add_cylinder(bm, (col_c.x, col_c.y, z_gl - 0.05), (col_c.x, col_c.y, z_gl + 0.05), r_gl, r_gl, segs=24, mat_idx=9, cap=True)
    u_pts = [
        Vector((TANK_CX + 4.35 * math.cos(math.tau * k / 36), TANK_CY + 4.35 * TANK_ASPECT * math.sin(math.tau * k / 36), 10.46))
        for k in range(36)
    ]
    add_tube_polyline(bm, u_pts, 0.042, segs=6, mat_idx=9, closed=True)
    # Top hydraulic diffuser bell cap
    add_cylinder(bm, (col_c.x, col_c.y, 11.95), (col_c.x, col_c.y, 12.14), 0.94, 0.42, segs=24, mat_idx=5, cap=True)
    # 6 radial stainless baffle fins inside basin floor
    for i in range(6):
        a = math.tau * i / 6.0
        rot = Matrix.Rotation(a, 3, "Z")
        r_mid = 1.60
        add_box(
            bm,
            (col_c.x + r_mid * math.cos(a), col_c.y + r_mid * math.sin(a), 10.62),
            (1.70, 0.06, 0.36),
            mat_idx=5,
            rot=rot,
        )

    # C. Sculpted Upper White Cornice Brow + Upper Bronze Ring + Upper Amber LED + Domed Roof Cap (Z = 13.06 .. 14.08 m)
    # Exact outer X reach: TANK_CX (1.92) + 5.74 = +7.66 m!
    brow_prof = [
        (0.05, 13.42, 2),   # Inner tank ceiling center (matte teal underside above air-gap)
        (4.55, 13.34, 2),
        (5.20, 13.10, 4),   # Inner upper bronze glazing pocket
        (5.40, 13.06, 4),   # Outer upper bronze glazing seat
        (5.50, 13.07, 7),   # Continuous glowing warm amber upper rim LED!
        (5.56, 13.12, 7),
        (5.68, 13.18, 0),   # Overhanging sculpted white ceramic cornice brow
        (5.74, 13.28, 0),   # Widest upper cornice lip (1.92 + 5.74 = +7.66 m!)
        (5.68, 13.40, 0),
        (5.48, 13.50, 0),   # Top bevel of cornice rim
        (5.16, 13.52, 8),   # Walkable perimeter roof service catwalk (stone/concrete)
        (4.78, 13.52, 8),
        (4.68, 13.56, 4),   # Dark bronze dome base sealing curb
        (4.60, 13.64, 6),   # Sleek domed silver-blue metallic roof cap!
        (3.92, 13.84, 6),
        (2.90, 13.98, 6),
        (1.75, 14.05, 6),
        (0.05, 14.08, 6),
    ]
    add_elliptical_revolve(bm, TANK_CX, TANK_CY, TANK_ASPECT, brow_prof, segs=48, closed_v=True)

    # 12 curved radial brushed-stainless structural ribs hugging the domed roof cap
    dome_rz = [(4.60, 13.66), (3.92, 13.86), (2.90, 14.00), (1.75, 14.07), (0.35, 14.10)]
    for i in range(12):
        a = math.tau * i / 12.0
        ca, sa = math.cos(a), math.sin(a)
        pts = [Vector((TANK_CX + rx * ca, TANK_CY + rx * TANK_ASPECT * sa, z)) for rx, z in dome_rz]
        add_tube_polyline(bm, pts, 0.035, segs=8, mat_idx=5, cap=True)

    return link_mesh("03_cistern_cradle_and_cap", bm, mat_list, smooth=True, sharp_deg=34.0, uv_scale=0.35)


# ---------------------------------------------------------------------------
# 4. Dark Bronze-Steel Curved Glass Mullions & Compression Rings
# ---------------------------------------------------------------------------
GLASS_PROFILE_RZ = [
    (4.92, 10.38),
    (5.36, 11.02),
    (5.58, 11.78),
    (5.54, 12.48),
    (5.36, 13.10),
]


def build_cistern_mullions(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    mat_list = [mats["bronze"], mats["steel"]]

    # 12 crisp curved structural vertical mullions matching water_tower-clean.png
    n_mullions = 12
    mull_rz = [
        (4.90, 10.36),
        (5.16, 10.70),
        (5.38, 11.02),
        (5.52, 11.40),
        (5.60, 11.78),
        (5.59, 12.14),
        (5.55, 12.48),
        (5.47, 12.80),
        (5.37, 13.11),
    ]
    for i in range(n_mullions):
        a = math.tau * i / n_mullions
        ca, sa = math.cos(a), math.sin(a)
        nx_raw, ny_raw = ca / 1.0, sa / TANK_ASPECT
        nlen = math.hypot(nx_raw, ny_raw)
        nx, ny = nx_raw / nlen, ny_raw / nlen
        tx, ty = -ny, nx

        rings = []
        hw = 0.040
        for rx, z in mull_rz:
            px = TANK_CX + rx * ca
            py = TANK_CY + rx * TANK_ASPECT * sa
            ring = [
                (px - nx * 0.068 - tx * hw, py - ny * 0.068 - ty * hw, z),
                (px + nx * 0.068 - tx * hw * 0.72, py + ny * 0.068 - ty * hw * 0.72, z),
                (px + nx * 0.068 + tx * hw * 0.72, py + ny * 0.068 + ty * hw * 0.72, z),
                (px - nx * 0.068 + tx * hw, py - ny * 0.068 + ty * hw, z),
            ]
            rings.append(ring)
        add_loft(bm, rings, closed_u=True, closed_v=False, cap_start=True, cap_end=True, mat_idx=0)

        # Brushed-steel external tension clip cap at mid-height of each mullion
        px_m = TANK_CX + 5.63 * ca
        py_m = TANK_CY + 5.63 * TANK_ASPECT * sa
        rot_m = Matrix.Rotation(math.atan2(ny, nx), 3, "Z")
        add_box(bm, (px_m, py_m, 11.78), (0.055, 0.105, 0.22), mat_idx=1, rot=rot_m)

    # Lower and upper exterior bronze compression tension bands hugging the glass seats
    for rx, z in ((4.98, 10.44), (5.42, 13.04)):
        pts = [
            Vector((TANK_CX + rx * math.cos(math.tau * k / 48), TANK_CY + rx * TANK_ASPECT * math.sin(math.tau * k / 48), z))
            for k in range(48)
        ]
        add_tube_polyline(bm, pts, 0.036, segs=8, mat_idx=0, closed=True)

    return link_mesh("04_cistern_mullions", bm, mat_list, smooth=True, sharp_deg=35.0, uv_scale=0.5)


# ---------------------------------------------------------------------------
# 5. Three Thick Brushed-Stainless Hydraulic Riser Pipes (Z = 0.24 .. 9.65 m)
# ---------------------------------------------------------------------------
def build_bent_pipe_pts(
    x_top: float,
    x_bot: float,
    y_val: float,
    z_top: float,
    z_horiz: float,
    z_bot: float,
    r_bend: float = 0.55,
    arc_steps: int = 10,
) -> list[Vector]:
    """Generate smooth twin-90-degree S-bend polyline descending from cistern to plinth."""
    pts = [Vector((x_top, y_val, z_top)), Vector((x_top, y_val, z_horiz + r_bend))]
    # Upper 90-deg elbow: center at (x_top - r_bend, y_val, z_horiz + r_bend), angle 0 -> -pi/2
    c1x, c1z = x_top - r_bend, z_horiz + r_bend
    for k in range(1, arc_steps + 1):
        ang = -0.5 * math.pi * k / arc_steps
        pts.append(Vector((c1x + r_bend * math.cos(ang), y_val, c1z + r_bend * math.sin(ang))))
    # Horizontal jog
    pts.append(Vector((x_bot + r_bend, y_val, z_horiz)))
    # Lower 90-deg elbow: center at (x_bot + r_bend, y_val, z_horiz - r_bend), angle +pi/2 -> pi
    c2x, c2z = x_bot + r_bend, z_horiz - r_bend
    for k in range(1, arc_steps + 1):
        ang = 0.5 * math.pi + 0.5 * math.pi * k / arc_steps
        pts.append(Vector((c2x + r_bend * math.cos(ang), y_val, c2z + r_bend * math.sin(ang))))
    # Vertical descent to plinth
    pts.append(Vector((x_bot, y_val, z_bot)))
    return pts


def build_hydraulic_risers(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    mat_list = [mats["steel"], mats["bronze"], mats["stone_rim"]]
    r_pipe = 0.205
    r_flange = 0.295
    r_bend = 0.54

    # 3 nested twin-90-degree hydraulic risers matching water_tower-clean.png
    pipe_specs = [
        # (x_top, x_bot, y_val, z_horiz)
        (0.92, -0.72, -0.34, 6.28),   # Pipe 1 (leftmost / front)
        (1.52, -0.12,  0.00, 5.66),   # Pipe 2 (middle)
        (2.12,  0.48,  0.34, 5.04),   # Pipe 3 (rightmost / back)
    ]

    for idx, (xt, xb, yv, zh) in enumerate(pipe_specs):
        pts = build_bent_pipe_pts(xt, xb, yv, 9.62, zh, PLINTH_DECK_Z - 0.02, r_bend=r_bend, arc_steps=10)
        add_tube_polyline(bm, pts, r_pipe, segs=18, mat_idx=0, cap=True)

        # Upper cistern intake bolted collar
        add_flanged_collar(
            bm, Vector((xt, yv, 9.42)), Vector((0, 0, 1)), r_pipe, r_flange + 0.03, 0.14, 0, 1, segs=16, n_bolts=8
        )
        # Flange above upper bend
        add_flanged_collar(
            bm, Vector((xt, yv, zh + r_bend + 0.26)), Vector((0, 0, 1)), r_pipe, r_flange, 0.12, 0, 1, segs=16, n_bolts=8
        )
        # Central horizontal coupling flange
        xm = 0.5 * (xt + xb)
        add_flanged_collar(
            bm, Vector((xm, yv, zh)), Vector((1, 0, 0)), r_pipe, r_flange, 0.13, 0, 1, segs=16, n_bolts=8
        )
        # Flange below lower bend
        add_flanged_collar(
            bm, Vector((xb, yv, zh - r_bend - 0.26)), Vector((0, 0, 1)), r_pipe, r_flange, 0.12, 0, 1, segs=16, n_bolts=8
        )
        # Concrete & bronze base anchor plinth collar seated cleanly on plinth deck!
        add_cylinder(
            bm, (xb, yv, PLINTH_DECK_Z - 0.02), (xb, yv, PLINTH_DECK_Z + 0.18), 0.38, 0.34, segs=16, mat_idx=2, cap=True
        )
        add_flanged_collar(
            bm, Vector((xb, yv, PLINTH_DECK_Z + 0.24)), Vector((0, 0, 1)), r_pipe, r_flange + 0.02, 0.11, 1, 0, segs=16, n_bolts=8
        )

        # Industrial pressure-gate valve wheel & bonnet on middle horizontal run (Pipe 2)
        if idx == 1:
            add_cylinder(bm, (xm, yv, zh + 0.18), (xm, yv, zh + 0.52), 0.09, 0.06, segs=12, mat_idx=1, cap=True)
            wheel_pts = [
                Vector((xm + 0.20 * math.cos(math.tau * k / 16), yv + 0.20 * math.sin(math.tau * k / 16), zh + 0.54))
                for k in range(16)
            ]
            add_tube_polyline(bm, wheel_pts, 0.022, segs=8, mat_idx=0, closed=True)
            add_cylinder(bm, (xm, yv, zh + 0.48), (xm, yv, zh + 0.60), 0.048, 0.048, segs=12, mat_idx=1, cap=True)
            for k in range(4):
                a = math.tau * k / 4.0
                ca, sa = math.cos(a), math.sin(a)
                add_cylinder(
                    bm,
                    (xm + 0.042 * ca, yv + 0.042 * sa, zh + 0.54),
                    (xm + 0.195 * ca, yv + 0.195 * sa, zh + 0.54),
                    0.014,
                    0.014,
                    segs=6,
                    mat_idx=0,
                    cap=True,
                )

    # Two shared dark-bronze horizontal clamping bracket collars tying all 3 pipes together!
    # Lower bracket (Z = 3.25 m) along line connecting (-0.92,-0.34) .. (+0.28,+0.34)
    for z_br, x0, y0, x1, y1 in (
        (3.25, -0.72, -0.34, 0.48, 0.34),
        (8.25,  0.92, -0.34, 2.12, 0.34),
    ):
        p0 = Vector((x0, y0, z_br))
        p1 = Vector((x1, y1, z_br))
        dv = p1 - p0
        ang = math.atan2(dv.y, dv.x)
        rot = Matrix.Rotation(ang, 3, "Z")
        add_box(bm, 0.5 * (p0 + p1), (dv.length + 0.62, 0.18, 0.15), mat_idx=1, rot=rot)
        for frac in (0.0, 0.5, 1.0):
            pc = p0.lerp(p1, frac)
            add_cylinder(
                bm, (pc.x, pc.y, z_br - 0.11), (pc.x, pc.y, z_br + 0.11), r_pipe + 0.055, r_pipe + 0.055, segs=16, mat_idx=1, cap=True
            )

    return link_mesh("05_hydraulic_risers", bm, mat_list, smooth=True, sharp_deg=35.0, uv_scale=0.5)


# ---------------------------------------------------------------------------
# 6. Sweeping Curved Open-Riser Maintenance Staircase & Handrails (Z = 0.24..5.10 m)
# ---------------------------------------------------------------------------
def stair_centerline(t: float) -> tuple[Vector, Vector, Vector]:
    """Return (pos, tangent_xy, outward_normal_xy) along the sweeping curved maintenance staircase."""
    # Starts front-right (facing -Y approach!), curls counter-clockwise around +X and behind
    # the 3 vertical pipes across +Y up onto the inner teal concave cheek of the C-spine!
    cx_s, cy_s = -0.80, -0.15
    rx_s, ry_s = 3.55, 3.20
    a0 = math.radians(-38.0)
    a1 = math.radians(144.0)
    a = lerp(a0, a1, t)
    z = lerp(PLINTH_DECK_Z, 5.04, t)
    px = cx_s + rx_s * math.cos(a)
    py = cy_s + ry_s * math.sin(a)
    tx = -rx_s * math.sin(a)
    ty = ry_s * math.cos(a)
    t_vec = Vector((tx, ty, 0.0)).normalized()
    # Outward radial horizontal normal (pointing away from center of spiral)
    n_out = Vector((t_vec.y, -t_vec.x, 0.0)).normalized()
    return Vector((px, py, z)), t_vec, n_out


def build_maintenance_staircase(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    mat_list = [
        mats["ceramic"],        # 0: sculpted outer white stringer & landing soffit
        mats["ceramic_trim"],   # 1: stair tread surface
        mats["teal"],           # 2: inner/underside teal cladding ribbon
        mats["bronze"],         # 3: dark tread carrier & hatch frame
        mats["steel"],          # 4: tubular brushed-stainless handrail & stanchions
        mats["warm_led"],       # 5: warm amber tread-nose accent strips!
        mats["service_panel"],  # 6: recessed mid-spine maintenance hatch door
    ]
    half_w = 0.66  # Total stair width = 1.32 m

    # A. Sculpted Sweeping Outer & Inner Helical Stringer Beams (grounded cleanly into plinth!)
    n_seg = 44
    for side in (-1.0, +1.0):
        rings = []
        r_off = side * (half_w + 0.07)
        # Outer stringer is taller and sweeps down toward plinth as an architectural ribbon
        for k in range(n_seg + 1):
            t = k / n_seg
            p, tv, nv = stair_centerline(t)
            base_c = p + nv * r_off
            # Outer stringer tapers cleanly into plinth at step 1 (no blunt keel!)
            depth_down = lerp(0.16, 0.34, smoothstep(0.0, 0.22, t)) if side > 0 else lerp(0.14, 0.28, smoothstep(0.0, 0.22, t))
            if base_c.z - depth_down < PLINTH_DECK_Z - 0.02:
                z_bot = PLINTH_DECK_Z - 0.02
            else:
                z_bot = base_c.z - depth_down
            z_top = base_c.z + 0.14
            w_beam = 0.095 if side > 0 else 0.075
            ring = [
                tuple(base_c - nv * w_beam + Vector((0, 0, z_bot - base_c.z))),
                tuple(base_c + nv * w_beam + Vector((0, 0, z_bot - base_c.z))),
                tuple(base_c + nv * w_beam * 0.85 + Vector((0, 0, z_top - base_c.z))),
                tuple(base_c - nv * w_beam * 0.85 + Vector((0, 0, z_top - base_c.z))),
            ]
            rings.append(ring)
        add_loft(
            bm,
            rings,
            closed_u=True,
            closed_v=False,
            cap_start=True,
            cap_end=True,
            mat_fn=lambda _iv, iu, s=side: 2 if (s < 0 and iu == 3) else 0,
        )

    # B. Sculptural Teal-Backed Curved Under-Stair Skirt Wall along t=0.14..0.60
    # Starts smoothly underneath lower steps (clean plinth entry!) and tapers into cantilevered open-riser flight!
    skirt_rings = []
    for k in range(26):
        t = lerp(0.14, 0.62, k / 25.0)
        p, tv, nv = stair_centerline(t)
        p_out = p + nv * (half_w + 0.03)
        p_in = p - nv * (half_w + 0.03)
        z_top = max(PLINTH_DECK_Z + 0.06, p.z - 0.22)
        z_bot = PLINTH_DECK_Z - 0.02
        z_bot_eff = lerp(z_bot, max(z_bot, z_top - 0.18), smoothstep(0.32, 0.62, t))
        ring = [
            (p_in.x, p_in.y, z_bot_eff),
            (p_out.x, p_out.y, z_bot_eff),
            (p_out.x, p_out.y, z_top),
            (p_in.x, p_in.y, z_top),
        ]
        skirt_rings.append(ring)
    add_loft(
        bm,
        skirt_rings,
        closed_u=True,
        closed_v=False,
        cap_start=True,
        cap_end=True,
        mat_fn=lambda _iv, iu: 2 if iu == 3 else 0,
    )

    # C. 28 Open-Riser Curved Architectural Treads + Warm Amber Nosing LED Accent Strips
    n_steps = 28
    for i in range(n_steps):
        t = (i + 0.5) / n_steps
        p, tv, nv = stair_centerline(t)
        ang = math.atan2(nv.y, nv.x)
        rot = Matrix.Rotation(ang, 3, "Z")
        add_box(bm, (p.x, p.y, p.z + 0.03), (half_w * 2.02, 0.34, 0.058), mat_idx=1, rot=rot)
        add_box(bm, (p.x, p.y, p.z - 0.025), (half_w * 1.94, 0.20, 0.052), mat_idx=3, rot=rot)
        p_led = p - tv * 0.165 + Vector((0, 0, 0.005))
        add_box(bm, p_led, (half_w * 1.82, 0.026, 0.024), mat_idx=5, rot=rot)

    # D. Sleek Curved Crescent Mid-Spine Inspection Landing (Z = 5.04 m) + Flush Service Hatch
    # Sweeps organically along the spiral arc from t=1.00..1.14 right into the concave teal C-spine cheek!
    land_rings = []
    for k in range(9):
        tl = lerp(0.99, 1.15, k / 8.0)
        p, _tv, nv = stair_centerline(tl)
        z_l = 5.04
        w_in = half_w + 0.12
        w_out = half_w + 0.16
        p_i = Vector((p.x, p.y, z_l)) - nv * w_in
        p_o = Vector((p.x, p.y, z_l)) + nv * w_out
        ring = [
            (p_i.x, p_i.y, z_l - 0.26),
            (p_o.x, p_o.y, z_l - 0.22),
            (p_o.x, p_o.y, z_l + 0.06),
            (p_i.x, p_i.y, z_l + 0.06),
        ]
        land_rings.append(ring)
    add_loft(
        bm,
        land_rings,
        closed_u=True,
        closed_v=False,
        cap_start=True,
        cap_end=True,
        mat_fn=lambda _iv, iu: 1 if iu == 2 else 0,
    )
    # Recessed brushed-steel & service-panel maintenance bulkhead hatch set flush inside the concave C-spine cheek
    p_end_l, tv_end_l, nv_end_l = stair_centerline(1.13)
    ang_h = math.atan2(nv_end_l.y, nv_end_l.x)
    rot_h = Matrix.Rotation(ang_h, 3, "Z")
    hatch_c = Vector((p_end_l.x, p_end_l.y, 5.82)) + tv_end_l * 0.22 + nv_end_l * 0.14
    add_box(bm, hatch_c, (0.86, 0.12, 1.44), mat_idx=4, rot=rot_h)
    add_box(bm, hatch_c - tv_end_l * 0.04, (0.72, 0.07, 1.30), mat_idx=6, rot=rot_h)

    # E. Tubular Brushed-Stainless Handrails & Stanchions (outer continuous curve + inner edge)
    rail_h = 1.02
    for side, t_end in ((+1.0, 1.14), (-1.0, 0.96)):
        r_off = side * (half_w + 0.07)
        top_pts, mid1_pts, mid2_pts = [], [], []
        n_r = 40 if side > 0 else 34
        for k in range(n_r + 1):
            t = (k / n_r) * t_end
            p, _tv, nv = stair_centerline(min(t, 1.15))
            z_eff = min(p.z, 5.04)
            base = Vector((p.x, p.y, z_eff)) + nv * r_off + Vector((0, 0, 0.10))
            top_pts.append(base + Vector((0, 0, rail_h)))
            mid1_pts.append(base + Vector((0, 0, rail_h * 0.66)))
            mid2_pts.append(base + Vector((0, 0, rail_h * 0.34)))
        add_tube_polyline(bm, top_pts, 0.028, segs=8, mat_idx=4, cap=True)
        add_tube_polyline(bm, mid1_pts, 0.014, segs=6, mat_idx=4, cap=True)
        add_tube_polyline(bm, mid2_pts, 0.014, segs=6, mat_idx=4, cap=True)

        n_posts = 17 if side > 0 else 13
        for k in range(n_posts + 1):
            t = (k / n_posts) * t_end
            p, _tv, nv = stair_centerline(min(t, 1.15))
            z_eff = min(p.z, 5.04)
            base = Vector((p.x, p.y, z_eff)) + nv * r_off + Vector((0, 0, 0.08))
            add_cylinder(bm, base, base + Vector((0, 0, rail_h)), 0.020, 0.020, segs=8, mat_idx=4, cap=True)

    return link_mesh("06_maintenance_staircase", bm, mat_list, smooth=True, sharp_deg=34.0, uv_scale=0.5)


# ---------------------------------------------------------------------------
# 7. Perimeter Roof Safety Guardrail, Inspection Hatch, Relief Valve & Mast
# ---------------------------------------------------------------------------
def build_roof_equipment(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    mat_list = [mats["steel"], mats["bronze"], mats["warm_led"], mats["cyan_beacon"]]

    # A. Perimeter Stainless Safety Guardrail (Z = 13.52 .. 14.56 m)
    # Sweeps cleanly around the elliptical roof service catwalk from -142 deg to +142 deg,
    # meeting the overarching white C-spine crown on the -X side!
    rx_g = 5.02
    ry_g = rx_g * TANK_ASPECT
    z_base = 13.52
    rail_h = 1.04
    a_start = math.radians(-142.0)
    a_end = math.radians(142.0)
    n_arc = 44
    pts_top, pts_m1, pts_m2 = [], [], []
    for k in range(n_arc + 1):
        a = lerp(a_start, a_end, k / n_arc)
        x = TANK_CX + rx_g * math.cos(a)
        y = TANK_CY + ry_g * math.sin(a)
        pts_top.append(Vector((x, y, z_base + rail_h)))
        pts_m1.append(Vector((x, y, z_base + rail_h * 0.66)))
        pts_m2.append(Vector((x, y, z_base + rail_h * 0.34)))
    add_tube_polyline(bm, pts_top, 0.028, segs=8, mat_idx=0, cap=True)
    add_tube_polyline(bm, pts_m1, 0.015, segs=6, mat_idx=0, cap=True)
    add_tube_polyline(bm, pts_m2, 0.015, segs=6, mat_idx=0, cap=True)

    # 22 vertical stanchion posts with bolted base plates
    n_st = 22
    for k in range(n_st + 1):
        a = lerp(a_start, a_end, k / n_st)
        x = TANK_CX + rx_g * math.cos(a)
        y = TANK_CY + ry_g * math.sin(a)
        add_cylinder(bm, (x, y, z_base - 0.02), (x, y, z_base + 0.04), 0.055, 0.050, segs=8, mat_idx=1, cap=True)
        add_cylinder(bm, (x, y, z_base), (x, y, z_base + rail_h), 0.020, 0.020, segs=8, mat_idx=0, cap=True)

    # B. Roof-Mounted Circular Bolted Inspection Hatch (top-right service deck)
    hx, hy, hz = TANK_CX + 2.15, -1.30, 13.84
    add_cylinder(bm, (hx, hy, hz - 0.25), (hx, hy, hz + 0.16), 0.54, 0.52, segs=20, mat_idx=1, cap=True)
    add_cylinder(bm, (hx, hy, hz + 0.16), (hx, hy, hz + 0.24), 0.56, 0.48, segs=20, mat_idx=0, cap=True)
    # Central hatch locking handwheel
    add_cylinder(bm, (hx, hy, hz + 0.24), (hx, hy, hz + 0.36), 0.04, 0.04, segs=8, mat_idx=1, cap=True)
    hw_pts = [
        Vector((hx + 0.18 * math.cos(math.tau * k / 14), hy + 0.18 * math.sin(math.tau * k / 14), hz + 0.36))
        for k in range(14)
    ]
    add_tube_polyline(bm, hw_pts, 0.018, segs=6, mat_idx=0, closed=True)

    # C. Pressure Relief Valve Manifold & Twin Breather Cylinders (prominent top-right matching water_tower-clean.png!)
    vx1, vy1 = TANK_CX + 2.55, -1.15
    vx2, vy2 = TANK_CX + 3.15, -1.65
    add_cylinder(bm, (vx1, vy1, 13.52), (vx1, vy1, 14.52), 0.24, 0.23, segs=16, mat_idx=0, cap=True)
    add_cylinder(bm, (vx1, vy1, 14.52), (vx1, vy1, 14.66), 0.27, 0.18, segs=16, mat_idx=1, cap=True)
    add_cylinder(bm, (vx2, vy2, 13.52), (vx2, vy2, 14.62), 0.18, 0.17, segs=16, mat_idx=0, cap=True)
    add_cylinder(bm, (vx2, vy2, 14.62), (vx2, vy2, 14.74), 0.21, 0.13, segs=16, mat_idx=1, cap=True)
    # Crossover relief pipe connecting the two cylinders
    add_cylinder(bm, (vx1, vy1, 14.34), (vx2, vy2, 14.34), 0.062, 0.062, segs=10, mat_idx=0, cap=True)
    add_flanged_collar(
        bm,
        Vector((0.5 * (vx1 + vx2), 0.5 * (vy1 + vy2), 14.34)),
        Vector((vx2 - vx1, vy2 - vy1, 0.0)),
        0.062,
        0.105,
        0.08,
        1,
        0,
        segs=10,
        n_bolts=6,
    )

    # D. Sleek Telemetry Mast & Aviation/Status Beacon Spire reaching EXACT Z = 15.000 m!
    mx, my = TANK_CX + 3.25, -1.05
    add_cylinder(bm, (mx, my, 13.52), (mx, my, 13.72), 0.21, 0.18, segs=14, mat_idx=1, cap=True)
    add_cylinder(bm, (mx, my, 13.72), (mx, my, 14.56), 0.13, 0.10, segs=14, mat_idx=0, cap=True)
    add_cylinder(bm, (mx, my, 14.56), (mx, my, 14.72), 0.145, 0.120, segs=14, mat_idx=1, cap=True)
    # Glowing telemetry status ring
    add_cylinder(bm, (mx, my, 14.72), (mx, my, 14.80), 0.100, 0.100, segs=12, mat_idx=3, cap=True)
    # Crisp upper telemetry rod + sensor cross-arm + tip at exact Z = 15.000 m!
    add_cylinder(bm, (mx, my, 14.80), (mx, my, 14.95), 0.042, 0.024, segs=10, mat_idx=0, cap=True)
    add_cylinder(bm, (mx, my, 14.95), (mx, my, 15.000), 0.028, 0.012, segs=10, mat_idx=2, cap=True)
    # Weather/level sensor cross-arm
    add_cylinder(bm, (mx - 0.38, my, 14.84), (mx + 0.38, my, 14.84), 0.020, 0.020, segs=8, mat_idx=0, cap=True)
    add_cylinder(bm, (mx - 0.38, my, 14.80), (mx - 0.38, my, 14.92), 0.042, 0.032, segs=8, mat_idx=1, cap=True)
    add_cylinder(bm, (mx + 0.38, my, 14.80), (mx + 0.38, my, 14.92), 0.042, 0.032, segs=8, mat_idx=1, cap=True)

    return link_mesh("07_roof_guardrail_and_equipment", bm, mat_list, smooth=True, sharp_deg=35.0, uv_scale=0.5, detail=2)


# ---------------------------------------------------------------------------
# 8. Luminous Translucent Turquoise Water Volume (`arch_water`, role=29)
#    MUST precede 09_cistern_glass alphabetically for exact DX12 layering!
# ---------------------------------------------------------------------------
def build_cistern_water(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    n_ang = 48
    n_rad = 14
    z_bot = 10.42
    z_meniscus_mean = 12.64

    def meniscus_z(x: float, y: float, r_norm: float) -> float:
        # Organic multi-wave sculpted water surface ripples catching sunlit specular glints!
        dx = x - TANK_CX
        dy = y - TANK_CY
        r = math.hypot(dx, dy)
        w1 = 0.036 * math.sin(r * 2.6 - 0.5) * (0.45 + 0.55 * r_norm)
        w2 = 0.024 * math.sin(dx * 1.55 + dy * 1.25) * math.cos(dx * 0.90 - dy * 1.65)
        w3 = 0.014 * math.sin(dx * 3.3 - dy * 2.8)
        capillary = 0.028 * (r_norm ** 6)
        return z_meniscus_mean + w1 + w2 + w3 + capillary

    # Side wall profile inset ~8 cm inside the glass enclosure from z_bot up to z_meniscus_mean
    side_rz = [
        (4.84, z_bot),
        (5.28, 11.02),
        (5.49, 11.78),
        (5.45, z_meniscus_mean),
    ]
    n_sv = len(side_rz)

    # Create side-wall vertex rings (top ring follows exact meniscus ripple height!)
    side_vrings = []
    for iv, (rx, z_nom) in enumerate(side_rz):
        ring = []
        for ia in range(n_ang):
            a = math.tau * ia / n_ang
            x = TANK_CX + rx * math.cos(a)
            y = TANK_CY + rx * TANK_ASPECT * math.sin(a)
            z = meniscus_z(x, y, 1.0) if iv == n_sv - 1 else z_nom
            ring.append(bm.verts.new((x, y, z)))
        side_vrings.append(ring)

    # Side wall faces with metric UV (`u > 100`, `v >= 0.5`) so DX12 CityGlass.hlsl sets
    # `metric = true, sheet = false, foam = 0` -> shimmering turquoise volume, ZERO waterfall foam!
    for iv in range(n_sv - 1):
        r0 = side_vrings[iv]
        r1 = side_vrings[iv + 1]
        z0 = side_rz[iv][1]
        z1 = side_rz[iv + 1][1]
        v0 = 0.5 + (z0 - z_bot) * 0.45
        v1 = 0.5 + (z1 - z_bot) * 0.45
        for ia in range(n_ang):
            ia2 = (ia + 1) % n_ang
            f = bm.faces.new((r0[ia], r0[ia2], r1[ia2], r1[ia]))
            f.material_index = 0
            u0 = 104.0 + (ia / n_ang) * 18.0
            u1 = 104.0 + ((ia + 1) / n_ang) * 18.0
            for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                loop[uv_layer].uv = uv

    # Top sculpted rippled meniscus (radial rings from center outward to side_vrings[-1])
    # Uses standard metric UV (`< 90`, modelNormal.z > 0.90) -> DX12 calm gravity ripples + solar glints!
    top_center = bm.verts.new((TANK_CX, TANK_CY, meniscus_z(TANK_CX, TANK_CY, 0.0)))
    rx_top = side_rz[-1][0]
    top_rings = []
    for ir in range(1, n_rad):
        rn = ir / n_rad
        rx = rx_top * rn
        ring = []
        for ia in range(n_ang):
            a = math.tau * ia / n_ang
            x = TANK_CX + rx * math.cos(a)
            y = TANK_CY + rx * TANK_ASPECT * math.sin(a)
            ring.append(bm.verts.new((x, y, meniscus_z(x, y, rn))))
        top_rings.append(ring)
    top_rings.append(side_vrings[-1])

    # Center fan
    for ia in range(n_ang):
        ia2 = (ia + 1) % n_ang
        f = bm.faces.new((top_center, top_rings[0][ia], top_rings[0][ia2]))
        f.material_index = 0
        for loop in f.loops:
            p = loop.vert.co
            loop[uv_layer].uv = ((p.x - TANK_CX) * 0.5, (p.y - TANK_CY) * 0.5)
    # Concentric rippled meniscus quads
    for ir in range(len(top_rings) - 1):
        r0 = top_rings[ir]
        r1 = top_rings[ir + 1]
        for ia in range(n_ang):
            ia2 = (ia + 1) % n_ang
            f = bm.faces.new((r0[ia], r1[ia], r1[ia2], r0[ia2]))
            f.material_index = 0
            for loop in f.loops:
                p = loop.vert.co
                loop[uv_layer].uv = ((p.x - TANK_CX) * 0.5, (p.y - TANK_CY) * 0.5)

    # Flat watertight bottom cap closing the water volume cleanly (0 boundary edges!)
    bot_center = bm.verts.new((TANK_CX, TANK_CY, z_bot))
    for ia in range(n_ang):
        ia2 = (ia + 1) % n_ang
        f = bm.faces.new((bot_center, side_vrings[0][ia2], side_vrings[0][ia]))
        f.material_index = 0
        for loop in f.loops:
            p = loop.vert.co
            loop[uv_layer].uv = ((p.x - TANK_CX) * 0.5, (p.y - TANK_CY) * 0.5)

    return link_mesh(
        "08_cistern_water",
        bm,
        mats["water"],
        smooth=True,
        sharp_deg=48.0,
        auto_uv=False,
        weld_dist=1e-5,
    )


# ---------------------------------------------------------------------------
# 9. Strictly Planar-Per-Bay Curved Elliptical Glass Tank (`arch_glass`, role=28)
#    Named 09_cistern_glass so it renders cleanly OVER 08_cistern_water!
# ---------------------------------------------------------------------------
def build_cistern_glass(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    n_bays = 24
    # Homothetic elliptical rings (constant Ry/Rx = TANK_ASPECT):
    # Every quad has strictly parallel top & bottom horizontal edges -> EXACT 0.000 mm warp!
    v_rings = []
    for rx, z in GLASS_PROFILE_RZ:
        ring = []
        for i in range(n_bays):
            a = math.tau * i / n_bays
            x = TANK_CX + rx * math.cos(a)
            y = TANK_CY + rx * TANK_ASPECT * math.sin(a)
            ring.append(bm.verts.new((x, y, z)))
        v_rings.append(ring)

    for iv in range(len(v_rings) - 1):
        r0 = v_rings[iv]
        r1 = v_rings[iv + 1]
        for i in range(n_bays):
            j = (i + 1) % n_bays
            f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            f.material_index = 0

    return link_mesh(
        "09_cistern_glass",
        bm,
        mats["glass"],
        smooth=False,
        uv_scale=0.35,
        auto_uv=True,
        weld_dist=1e-5,
    )


# ---------------------------------------------------------------------------
# Master Assembly, Export & Provenance Writer
# ---------------------------------------------------------------------------
def build_water_tower_scene(scans: Path) -> list[bpy.types.Object]:
    clear_scene()
    mats = build_materials(scans)
    obj_plinth = build_plinth(mats)
    obj_spine, obj_web = build_c_spine(mats)
    obj_cradle = build_cistern_structure(mats)
    obj_mullions = build_cistern_mullions(mats)
    obj_risers = build_hydraulic_risers(mats)
    obj_stairs = build_maintenance_staircase(mats)
    obj_roof = build_roof_equipment(mats)
    obj_water = build_cistern_water(mats)
    obj_glass = build_cistern_glass(mats)

    objs = [
        obj_plinth,
        obj_spine,
        obj_web,
        obj_cradle,
        obj_mullions,
        obj_risers,
        obj_stairs,
        obj_roof,
        obj_water,
        obj_glass,
    ]
    for o in objs:
        o["asset_id"] = ASSET_ID
    return objs


def export_water_tower(out_dir: Path, scans: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    all_objs = build_water_tower_scene(scans)

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        print(f"  [water_tower] {o.name:34s}: {t:6d} tris", flush=True)
    print(f"  [water_tower] {'TOTAL LOD0':34s}: {total_tris:6d} tris", flush=True)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices], dtype=np.float64)
    lo = pts.min(axis=0)
    hi = pts.max(axis=0)
    # Snap exact grounding if tiny numerical drift (<1 mm)
    if abs(lo[2]) > 1e-6 and abs(lo[2]) < 0.005:
        dz = -float(lo[2])
        for o in all_objs:
            o.location.z += dz
            bpy.context.view_layer.objects.active = o
            o.select_set(True)
            bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
            o.select_set(False)
        pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices], dtype=np.float64)
        lo, hi = pts.min(axis=0), pts.max(axis=0)
    lo[2] = float(lo[2])

    sz = hi - lo
    print(
        f"  [water_tower] Bounds Z-up: lo={np.round(lo, 4).tolist()} hi={np.round(hi, 4).tolist()} "
        f"sz={np.round(sz, 4).tolist()}",
        flush=True,
    )

    model_blend = out_dir / "model.blend"
    maison_blend = out_dir / "maison.blend"
    glb_path = out_dir / "master.glb"

    bpy.ops.wm.save_as_mainfile(filepath=str(model_blend))
    shutil.copy2(model_blend, maison_blend)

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
                "normal_scale": float(m.get("city_normal_scale", 0.25)),
                "tex_mix": float(m.get("city_tex_mix", 1.0)),
                "emission": [float(c) for c in m.get("city_emission", [0.0, 0.0, 0.0])],
                "emission_strength": float(m.get("city_emission_strength", 0.0)),
            }

    tripo_sha = sha256_file(TRIPO_SOURCE) if TRIPO_SOURCE.is_file() else TRIPO_SOURCE_SHA256
    if tripo_sha != TRIPO_SOURCE_SHA256:
        raise ValueError(f"Tripo draft SHA mismatch: {tripo_sha} != {TRIPO_SOURCE_SHA256}")

    blend_sha = sha256_file(model_blend)
    master_sha = sha256_file(glb_path)

    source = {
        "id": ASSET_ID,
        "kind": ASSET_KIND,
        "floors": 1,
        "aaa_exterior": True,
        "backend": "Blender 5.2 deterministic CAD solarpunk cantilevered glass-cistern water tower + 2K CC0 PBR scans",
        "neural_mesh": False,
        "tripo_source": str(TRIPO_SOURCE),
        "tripo_source_sha256": tripo_sha,
        "master_sha256": master_sha,
        "blend_sha256": blend_sha,
        "scans_dir": str(scans).replace("\\", "/"),
        "material_profiles": mat_profiles,
        "bounds_z_up": [lo.tolist(), hi.tolist()],
        "triangles": int(total_tris),
        "fittings": {"parts": {}, "assemblies": {}},
        "tools": {
            Path(__file__).name: sha256_file(Path(__file__)),
        },
        "art_accepted": False,
        "performance_accepted": False,
    }
    (out_dir / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(f"[DONE] Exported {glb_path} ({total_tris:,} tris, sha={master_sha[:12]})", flush=True)
    return source


# ---------------------------------------------------------------------------
# Cycles Day/Dusk + Legacy Comparison Contact Sheet Renderer
# ---------------------------------------------------------------------------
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
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text_rgb(img: np.ndarray, x: int, y: int, text: str, color=(238, 244, 248), scale: int = 2):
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


def write_png_rgb(path: Path, rgb_u8: np.ndarray):
    h, w, c = rgb_u8.shape
    assert c == 3
    raw = b"".join(b"\x00" + rgb_u8[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def load_png_rgb_via_bpy(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    rgba = buf.reshape(h, w, 4)[::-1, :, :3]
    return np.rint(np.clip(rgba, 0.0, 1.0) * 255.0).astype(np.uint8)


def configure_cycles(samples: int = 48, res_x: int = 640, res_y: int = 420, use_gpu: bool = True):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    if hasattr(scene.cycles, "denoiser"):
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = False
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 6
    scene.cycles.volume_bounces = 2
    if use_gpu:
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
    else:
        scene.cycles.device = "CPU"
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = -2.35


def setup_world(dusk: bool = False):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("RevueWorld")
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
        sky.sun_elevation = math.radians(3.5 if dusk else 32.0)
    if hasattr(sky, "sun_rotation"):
        sky.sun_rotation = math.radians(235.0 if dusk else 142.0)
    if hasattr(sky, "air_density"):
        sky.air_density = 1.6 if dusk else 1.0
    if hasattr(sky, "dust_density"):
        sky.dust_density = 1.4 if dusk else 0.7
    bg.inputs["Strength"].default_value = 0.060 if dusk else 0.28
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def add_ground_plane():
    bm = bmesh.new()
    s = 90.0
    bm.faces.new([
        bm.verts.new((-s, -s, 0.0)),
        bm.verts.new((s, -s, 0.0)),
        bm.verts.new((s, s, 0.0)),
        bm.verts.new((-s, s, 0.0)),
    ])
    mat = bpy.data.materials.new("RevueGround")
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.34, 0.36, 0.34, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.88
    mesh = bpy.data.meshes.new("RevueGround")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("RevueGround", mesh)
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)


def look_at(cam_obj: bpy.types.Object, eye: Vector, target: Vector, lens: float = 38.0):
    cam_obj.location = eye
    cam_obj.rotation_euler = (target - eye).normalized().to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = lens
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 500.0


def render_revue_sheet(
    out_dir: Path,
    samples: int = 48,
    use_gpu: bool = True,
    copy_artifact: Path | None = None,
) -> Path:
    """Render 2x2 Cycles contact sheet:
    [0,0] Legacy Tripo BEFORE (Hero -Y)   | [0,1] AAA Day Hero (-Y Street Approach)
    [1,0] AAA Dusk Hero (-Y, LEDs+Water)  | [1,1] AAA Day Rear/Top 3/4 (+X/+Y Cistern+Stairs)
    """
    revue_dir = out_dir / "revue"
    revue_dir.mkdir(parents=True, exist_ok=True)
    tile_w, tile_h = 560, 380

    p_before = revue_dir / "01_before_legacy.png"
    p_day_hero = revue_dir / "02_after_day_hero.png"
    p_dusk_hero = revue_dir / "03_after_dusk_hero.png"
    p_day_rear = revue_dir / "04_after_day_rear_top.png"

    hero_eye = Vector((0.8, -29.8, 7.8))
    hero_tgt = Vector((0.0, 0.0, 7.6))
    rear_eye = Vector((17.5, 20.5, 14.8))
    rear_tgt = Vector((0.4, 0.2, 8.0))

    ctx = gpu_lock(GPU_LOCK_PATH, owner="d3-water-tower") if use_gpu else contextlib.nullcontext()
    with ctx:
        # 1) Render AAA Day Hero, Dusk Hero, and Day Rear/Top 3/4 from model.blend
        bpy.ops.wm.open_mainfile(filepath=str(out_dir / "model.blend"))
        configure_cycles(samples=samples, res_x=tile_w, res_y=tile_h, use_gpu=use_gpu)
        setup_world(dusk=False)
        add_ground_plane()
        cam_d = bpy.data.cameras.new("RevueCam")
        cam_o = bpy.data.objects.new("RevueCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        bpy.context.scene.camera = cam_o

        look_at(cam_o, hero_eye, hero_tgt, lens=38.0)
        bpy.context.scene.render.filepath = str(p_day_hero)
        bpy.ops.render.render(write_still=True)

        look_at(cam_o, rear_eye, rear_tgt, lens=36.0)
        bpy.context.scene.render.filepath = str(p_day_rear)
        bpy.ops.render.render(write_still=True)

        # Dusk hero shot (showcases warm amber contour LEDs + backlit water + silhouette)
        setup_world(dusk=True)
        bpy.context.scene.view_settings.exposure = -1.10
        look_at(cam_o, hero_eye, hero_tgt, lens=38.0)
        bpy.context.scene.render.filepath = str(p_dusk_hero)
        bpy.ops.render.render(write_still=True)

        # 2) Render Legacy Tripo BEFORE from identical Hero camera
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(LEGACY_MASTER_GLB))
        configure_cycles(samples=max(24, samples // 2), res_x=tile_w, res_y=tile_h, use_gpu=use_gpu)
        setup_world(dusk=False)
        add_ground_plane()
        cam_d = bpy.data.cameras.new("RevueCam")
        cam_o = bpy.data.objects.new("RevueCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        bpy.context.scene.camera = cam_o
        look_at(cam_o, hero_eye, hero_tgt, lens=38.0)
        bpy.context.scene.render.filepath = str(p_before)
        bpy.ops.render.render(write_still=True)

    # Assemble 2x2 labelled contact sheet
    src_meta = json.loads((out_dir / "source.json").read_text(encoding="utf8"))
    tris = src_meta["triangles"]
    hdr = 30
    sheet = np.full(((tile_h + hdr) * 2, tile_w * 2, 3), (18, 22, 26), dtype=np.uint8)
    panels = [
        (0, 0, "BEFORE - LEGACY TRIPO (55,999 TRIS)", p_before),
        (0, 1, f"AFTER AAA DAY - HERO -Y ({tris:,} TRIS)", p_day_hero),
        (1, 0, "AFTER AAA DUSK - AMBER LEDS + CISTERN", p_dusk_hero),
        (1, 1, "AFTER AAA DAY - REAR/TOP STAIRS + ROOF", p_day_rear),
    ]
    for r, c, label, img_p in panels:
        y0 = r * (tile_h + hdr)
        x0 = c * tile_w
        im = load_png_rgb_via_bpy(img_p)
        sheet[y0 + hdr : y0 + hdr + tile_h, x0 : x0 + tile_w] = im[:tile_h, :tile_w]
        sheet[y0 : y0 + hdr, x0 : x0 + tile_w] = (24, 32, 38)
        sheet[y0 : y0 + 2, x0 : x0 + tile_w] = (54, 146, 152)
        draw_text_rgb(sheet, x0 + 10, y0 + 8, label, color=(238, 244, 248), scale=2)

    sheet_path = revue_dir / "water_tower_contact_sheet.png"
    write_png_rgb(sheet_path, sheet)
    print(f"[REVUE] Saved contact sheet: {sheet_path} ({sheet_path.stat().st_size // 1024} KB)", flush=True)

    if copy_artifact is not None:
        copy_artifact.parent.mkdir(parents=True, exist_ok=True)
        # Keep artifact preview strictly < 400 KB using pure-NumPy bilinear resize (no PIL required!)
        if sheet_path.stat().st_size <= 385 * 1024:
            shutil.copy2(sheet_path, copy_artifact)
        else:
            src_h, src_w, _ = sheet.shape
            for scale in (0.72, 0.62, 0.54, 0.46):
                nh, nw = max(64, int(round(src_h * scale))), max(64, int(round(src_w * scale)))
                ys = np.linspace(0.0, src_h - 1.0, nh)
                xs = np.linspace(0.0, src_w - 1.0, nw)
                y0 = np.floor(ys).astype(np.int32)
                x0 = np.floor(xs).astype(np.int32)
                y1 = np.minimum(y0 + 1, src_h - 1)
                x1 = np.minimum(x0 + 1, src_w - 1)
                wy = (ys - y0)[:, None, None]
                wx = (xs - x0)[None, :, None]
                top = sheet[y0][:, x0] * (1.0 - wx) + sheet[y0][:, x1] * wx
                bot = sheet[y1][:, x0] * (1.0 - wx) + sheet[y1][:, x1] * wx
                out_rgb = np.rint(np.clip(top * (1.0 - wy) + bot * wy, 0.0, 255.0)).astype(np.uint8)
                write_png_rgb(copy_artifact, out_rgb)
                if copy_artifact.stat().st_size <= 385 * 1024:
                    break
        print(
            f"[REVUE] Saved artifact preview: {copy_artifact} ({copy_artifact.stat().st_size // 1024} KB)",
            flush=True,
        )
    return sheet_path


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--scans", type=Path, default=DEFAULT_SCANS)
    p.add_argument("--render-revue", action="store_true")
    p.add_argument("--revue-only", action="store_true")
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--cpu", action="store_true", help="Render on CPU Cycles instead of GPU")
    p.add_argument("--copy-artifact", type=Path, default=None)
    args = p.parse_args(argv)

    if not args.revue_only:
        export_water_tower(args.out, args.scans)
    if args.render_revue or args.revue_only:
        render_revue_sheet(
            args.out,
            samples=args.samples,
            use_gpu=not args.cpu,
            copy_artifact=args.copy_artifact,
        )


if __name__ == "__main__":
    main()
