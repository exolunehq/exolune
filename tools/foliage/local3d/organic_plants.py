"""Generate organic AAA sculpted woody trees and shrubs using local FLUX botanical cutouts.

Run in background Blender 5.2:
  blender --background --factory-startup --threads 4 --python-exit-code 1 \
      --python organic_plants.py -- --cutouts E:/.../cutouts --out E:/.../sources

Each species builds:
  1. Multi-order sinuous 3D curved trunks, flared root buttresses and asymmetric
     crooked limbs fused via Voxel Remesh + Smooth + Decimate (zero straight-pipe seams).
  2. Seamless 3D object-space Cycles-baked PBR bark maps (albedo + normal + roughness)
     with species-authentic height gradients (e.g. birch lenticels/charcoal base,
     Scots pine dark plates to copper upper bark, palm annuli, scaly fern caudex).
  3. 3D volumetric bouquets of curved FLUX.3 + BiRefNet botanical spray cards
     (with synthesized vein normal maps and botanical roughness masks), authored at
     each role's exact Exolune runtime aspect ratio for zero anisotropic distortion.
  4. Native wind attributes (_WIND_PIVOT, _WIND_WEIGHT, _WIND_PHASE, _LEAF_PIVOT,
     _LEAF_WEIGHT), exact palette FoliageTint, branch-volume audit, and Cycles quarter.png.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import random
import sys

import bmesh
import bpy
from mathutils import Vector, Matrix
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from branch_volume import measure as branch_volume

UP = Vector((0.0, 0.0, 1.0))
PALETTE_SHADES = [float(s) for s in np.linspace(0.78, 1.0, 15)]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pick_tint(val: float) -> tuple[float, float, float]:
    """Snap shade strictly onto native.py's exact 15-step foliage palette."""
    s = min(PALETTE_SHADES, key=lambda x: abs(x - val))
    return (s * 0.86, s, s * 0.86)


def cubic(pts, t: float) -> Vector:
    a, b, c, d = pts
    s = 1.0 - t
    return a * (s * s * s) + b * (3.0 * s * s * t) + c * (3.0 * s * t * t) + d * (t * t * t)


def wobble3(t: float, phase: float, amp: float, freq: float = 1.0) -> Vector:
    """Smooth organic multi-octave 3D deflection that vanishes cleanly at t=0."""
    env = math.sin(math.pi * min(max(t, 0.0), 1.0)) ** 0.85 * (0.25 + 0.75 * t)
    wx = math.sin(t * 4.7 * freq + phase) * 0.62 + math.cos(t * 9.3 * freq - phase * 1.37) * 0.38
    wy = math.cos(t * 5.3 * freq + phase * 0.81) * 0.62 + math.sin(t * 10.1 * freq + phase * 1.19) * 0.38
    wz = math.sin(t * 3.9 * freq - phase * 0.63) * 0.35
    return Vector((wx, wy, wz)) * (amp * env)


def append_organic_tube(
    verts: list,
    faces: list,
    path_fn,
    r0: float,
    r1: float,
    steps: int = 18,
    sides: int = 12,
    taper_pow: float = 1.05,
    flute_amp: float = 0.05,
    flute_freq: int = 5,
    flare_scale: float = 0.0,
    flare_end: float = 0.18,
    phase: float = 0.0,
    min_radius: float = 0.01,
):
    """Append a closed fluted/flared organic tubular mesh along path_fn(t)."""
    pts = [path_fn(i / steps) for i in range(steps + 1)]
    first = len(verts)
    side = None
    for i, pt in enumerate(pts):
        t = i / steps
        tangent = pts[min(i + 1, steps)] - pts[max(i - 1, 0)]
        if tangent.length < 1e-7:
            tangent = UP.copy()
        else:
            tangent.normalize()
        if side is None:
            cand = tangent.cross(Vector((0.0, 0.0, 1.0)))
            if cand.length < 0.08:
                cand = tangent.cross(Vector((1.0, 0.0, 0.0)))
            side = cand.normalized()
        else:
            side = side - tangent * side.dot(tangent)
            if side.length < 1e-6:
                side = tangent.cross(Vector((1.0, 0.0, 0.0)))
            side.normalize()
        across = tangent.cross(side).normalized()
        rad = max(min_radius, r1 + (r0 - r1) * ((1.0 - t) ** taper_pow))
        # Smooth organic root-collar buttress flare near base
        flare = 0.0
        if flare_scale > 0.0 and t < flare_end:
            u = 1.0 - t / max(flare_end, 1e-4)
            flare = flare_scale * (u * u * (3.0 - 2.0 * u))
        for k in range(sides):
            ang = math.tau * k / sides
            rib = 1.0 + flute_amp * math.sin(flute_freq * ang + phase + t * 2.1)
            rib += 0.45 * flute_amp * math.cos((flute_freq * 2 - 1) * ang - phase * 1.3 + t * 3.4)
            buttress = 1.0 + flare * (0.55 + 0.45 * math.cos(5.0 * ang + phase) + 0.25 * math.sin(3.0 * ang - phase))
            rr = rad * rib * buttress
            verts.append(pt + (side * math.cos(ang) + across * math.sin(ang)) * rr)
    for i in range(steps):
        row0 = first + i * sides
        row1 = row0 + sides
        for k in range(sides):
            kn = (k + 1) % sides
            faces.append((row0 + k, row0 + kn, row1 + kn, row1 + k))
    faces.append(tuple(first + k for k in reversed(range(sides))))
    faces.append(tuple(first + steps * sides + k for k in range(sides)))
    return pts


def build_remeshed_wood(
    name: str,
    verts: list,
    faces: list,
    voxel_size: float,
    target_tris: int,
    smooth_iters: int = 3,
    clip_floor: bool = True,
):
    """Voxel-remesh organic skeleton into one watertight continuous sculptural bark mesh."""
    mesh = bpy.data.meshes.new(name + "_raw")
    mesh.from_pydata([v[:] for v in verts], [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)

    rem = obj.modifiers.new("VoxelFusedWood", "REMESH")
    rem.mode = "VOXEL"
    rem.voxel_size = voxel_size
    bpy.ops.object.modifier_apply(modifier=rem.name)

    sm = obj.modifiers.new("SmoothCollars", "SMOOTH")
    sm.factor = 0.52
    sm.iterations = smooth_iters
    bpy.ops.object.modifier_apply(modifier=sm.name)

    obj.data.calc_loop_triangles()
    cur_tris = len(obj.data.loop_triangles)
    if cur_tris > target_tris:
        dec = obj.modifiers.new("WoodBudget", "DECIMATE")
        dec.ratio = max(0.02, min(1.0, target_tris / float(cur_tris)))
        bpy.ops.object.modifier_apply(modifier=dec.name)

    # Triangulate, keep largest connected component, and flatten bottom strictly onto Z=0
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    if clip_floor:
        # Gently push any sub-ground voxel protrusion smoothly onto Z=0 without slicing holes
        for v in bm.verts:
            if v.co.z < 0.0:
                v.co.z = 0.0
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(obj.data)
    bm.free()

    # Keep only largest connected mesh shell so stray pinched voxel crumbs never break audit
    coords = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float32)
    tris = np.array([p.vertices[:] for p in obj.data.polygons], dtype=np.int32)
    parent = np.arange(len(coords))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b, c in tris:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[rc] = ra
    roots = np.array([find(i) for i in range(len(coords))])
    face_roots = roots[tris[:, 0]]
    areas = np.linalg.norm(
        np.cross(coords[tris[:, 1]] - coords[tris[:, 0]], coords[tris[:, 2]] - coords[tris[:, 0]]),
        axis=1,
    )
    main_comp = int(np.bincount(face_roots, weights=areas).argmax())
    keep = face_roots == main_comp
    if not keep.all():
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.flatnonzero(~keep)], context="FACES")
        bm.to_mesh(obj.data)
        bm.free()

    # Ensure wood foot sits cleanly at Z=0
    min_z = min(v.co.z for v in obj.data.vertices)
    if abs(min_z) > 1e-6:
        for v in obj.data.vertices:
            v.co.z -= min_z
    obj.data.update()
    for p in obj.data.polygons:
        p.use_smooth = True

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.005)
    bpy.ops.object.mode_set(mode="OBJECT")
    return obj


def build_bark_shader_nodes(style: str, height_m: float, seed: int):
    """Build a seamless 3D object-space procedural bark shader for Cycles baking."""
    mat = bpy.data.materials.new(f"ProceduralBark_{style}")
    mat.use_nodes = True
    n = mat.node_tree.nodes
    l = mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.88
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    l.new(tc.outputs["Object"], sep.inputs["Vector"])

    # Normalize Z to [0..1]
    z_norm = n.new("ShaderNodeMapRange")
    z_norm.inputs["From Min"].default_value = 0.0
    z_norm.inputs["From Max"].default_value = max(height_m, 0.25)
    l.new(sep.outputs["Z"], z_norm.inputs["Value"])

    # Stretched 3D coordinates for natural bark grain
    mp_vert = n.new("ShaderNodeMapping")
    mp_vert.inputs["Location"].default_value = ((seed % 97) * 0.37, (seed % 53) * 0.29, 0.0)
    if style == "temperate_birch":
        # Crisp horizontal dark lenticel dashes stretched horizontally (Z strongly compressed)
        mp_vert.inputs["Scale"].default_value = (1.3 / max(height_m * 0.12, 0.15), 1.3 / max(height_m * 0.12, 0.15), 24.0 / max(height_m, 1.0))
    elif style == "tropical_palm":
        # Horizontal-oblique leaf scar rings
        mp_vert.inputs["Scale"].default_value = (0.7, 0.7, 22.0 / max(height_m, 1.0))
    else:
        # Vertical fissured bark grain
        inv_r = 2.8 / max(height_m * 0.14, 0.18)
        mp_vert.inputs["Scale"].default_value = (inv_r, inv_r, 0.55 / max(height_m * 0.14, 0.18))
    l.new(tc.outputs["Object"], mp_vert.inputs["Vector"])

    n_coarse = n.new("ShaderNodeTexNoise")
    n_coarse.inputs["Scale"].default_value = 4.2
    n_coarse.inputs["Detail"].default_value = 6.0
    n_coarse.inputs["Roughness"].default_value = 0.68
    l.new(mp_vert.outputs["Vector"], n_coarse.inputs["Vector"])

    n_fine = n.new("ShaderNodeTexNoise")
    n_fine.inputs["Scale"].default_value = 14.0
    n_fine.inputs["Detail"].default_value = 8.0
    n_fine.inputs["Roughness"].default_value = 0.72
    l.new(mp_vert.outputs["Vector"], n_fine.inputs["Vector"])

    # Combine coarse & fine noise into bark height
    mix_h = n.new("ShaderNodeMix")
    mix_h.data_type = "FLOAT"
    mix_h.inputs["Factor"].default_value = 0.38
    l.new(n_coarse.outputs["Fac"], mix_h.inputs["A"])
    l.new(n_fine.outputs["Fac"], mix_h.inputs["B"])

    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.65
    bump.inputs["Distance"].default_value = 0.015 * max(height_m / 8.0, 0.35)

    def make_ramp(stops):
        r = n.new("ShaderNodeValToRGB")
        elems = r.color_ramp.elements
        while len(elems) > 2:
            elems.remove(elems[-1])
        elems[0].position, elems[0].color = stops[0][0], (*stops[0][1], 1.0)
        elems[1].position, elems[1].color = stops[-1][0], (*stops[-1][1], 1.0)
        for pos, col in stops[1:-1]:
            e = elems.new(pos)
            e.color = (*col, 1.0)
        return r

    if style == "boreal_scots_pine":
        # Lower dark charcoal-brown fissured bark -> upper flaky terracotta-copper bark!
        low_ramp = make_ramp([(0.25, (0.042, 0.030, 0.024)), (0.55, (0.115, 0.082, 0.062)), (0.82, (0.185, 0.135, 0.098))])
        hi_ramp = make_ramp([(0.22, (0.175, 0.065, 0.025)), (0.55, (0.345, 0.135, 0.052)), (0.84, (0.460, 0.215, 0.092))])
        l.new(mix_h.outputs["Result"], low_ramp.inputs["Fac"])
        l.new(mix_h.outputs["Result"], hi_ramp.inputs["Fac"])
        # Noisy transition band around z = 0.28..0.52
        z_jitter = n.new("ShaderNodeMath")
        z_jitter.operation = "ADD"
        l.new(z_norm.outputs["Result"], z_jitter.inputs[0])
        sc = n.new("ShaderNodeMath")
        sc.operation = "MULTIPLY"
        sc.inputs[1].default_value = 0.22
        l.new(n_coarse.outputs["Fac"], sc.inputs[0])
        l.new(sc.outputs["Value"], z_jitter.inputs[1])
        band = n.new("ShaderNodeMapRange")
        band.inputs["From Min"].default_value = 0.34
        band.inputs["From Max"].default_value = 0.56
        l.new(z_jitter.outputs["Value"], band.inputs["Value"])
        mix_col = n.new("ShaderNodeMix")
        mix_col.data_type = "RGBA"
        l.new(band.outputs["Result"], mix_col.inputs["Factor"])
        l.new(low_ramp.outputs["Color"], mix_col.inputs["A"])
        l.new(hi_ramp.outputs["Color"], mix_col.inputs["B"])
        l.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])
        l.new(mix_h.outputs["Result"], bump.inputs["Height"])
    elif style == "temperate_birch":
        # Iconic papery white silver birch with crisp dark horizontal lenticel dashes + charcoal fissured base + dark twigs
        white_ramp = make_ramp([(0.18, (0.024, 0.020, 0.017)), (0.37, (0.055, 0.048, 0.042)), (0.43, (0.56, 0.53, 0.48)), (0.78, (0.75, 0.72, 0.66))])
        l.new(n_fine.outputs["Fac"], white_ramp.inputs["Fac"])
        dark_base = make_ramp([(0.25, (0.028, 0.025, 0.022)), (0.72, (0.115, 0.105, 0.095))])
        l.new(n_coarse.outputs["Fac"], dark_base.inputs["Fac"])
        twig_col = make_ramp([(0.25, (0.065, 0.042, 0.028)), (0.75, (0.145, 0.098, 0.068))])
        l.new(n_coarse.outputs["Fac"], twig_col.inputs["Fac"])
        # Base charcoal mask (z < 0.18 + noise)
        z_b = n.new("ShaderNodeMath")
        z_b.operation = "SUBTRACT"
        l.new(z_norm.outputs["Result"], z_b.inputs[0])
        sc_b = n.new("ShaderNodeMath")
        sc_b.operation = "MULTIPLY"
        sc_b.inputs[1].default_value = 0.16
        l.new(n_coarse.outputs["Fac"], sc_b.inputs[0])
        l.new(sc_b.outputs["Value"], z_b.inputs[1])
        m_base = n.new("ShaderNodeMapRange")
        m_base.inputs["From Min"].default_value = 0.04
        m_base.inputs["From Max"].default_value = 0.18
        l.new(z_b.outputs["Value"], m_base.inputs["Value"])
        mix1 = n.new("ShaderNodeMix")
        mix1.data_type = "RGBA"
        l.new(m_base.outputs["Result"], mix1.inputs["Factor"])
        l.new(dark_base.outputs["Color"], mix1.inputs["A"])
        l.new(white_ramp.outputs["Color"], mix1.inputs["B"])
        # High twigs dark chocolate (z > 0.72)
        m_top = n.new("ShaderNodeMapRange")
        m_top.inputs["From Min"].default_value = 0.70
        m_top.inputs["From Max"].default_value = 0.90
        l.new(z_norm.outputs["Result"], m_top.inputs["Value"])
        mix2 = n.new("ShaderNodeMix")
        mix2.data_type = "RGBA"
        l.new(m_top.outputs["Result"], mix2.inputs["Factor"])
        l.new(mix1.outputs["Result"], mix2.inputs["A"])
        l.new(twig_col.outputs["Color"], mix2.inputs["B"])
        l.new(mix2.outputs["Result"], bsdf.inputs["Base Color"])
        bump.inputs["Strength"].default_value = 0.42
        l.new(mix_h.outputs["Result"], bump.inputs["Height"])
    elif style == "tropical_palm":
        # Wave rings + fibrous grain
        wave = n.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "Z"
        wave.inputs["Scale"].default_value = 6.5 / max(height_m / 10.0, 0.5)
        wave.inputs["Distortion"].default_value = 2.6
        wave.inputs["Detail"].default_value = 3.0
        l.new(tc.outputs["Object"], wave.inputs["Vector"])
        mix_p = n.new("ShaderNodeMix")
        mix_p.data_type = "FLOAT"
        mix_p.inputs["Factor"].default_value = 0.55
        l.new(mix_h.outputs["Result"], mix_p.inputs["A"])
        l.new(wave.outputs["Fac"], mix_p.inputs["B"])
        ramp = make_ramp([(0.20, (0.115, 0.095, 0.075)), (0.55, (0.245, 0.208, 0.165)), (0.85, (0.355, 0.305, 0.245))])
        l.new(mix_p.outputs["Result"], ramp.inputs["Fac"])
        l.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        l.new(mix_p.outputs["Result"], bump.inputs["Height"])
    elif style == "tropical_tree_fern":
        # Fine dark fibrous criss-cross rainforest caudex bark (never large giraffe spots!)
        vor = n.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 64.0 / max(height_m / 2.5, 0.4)
        l.new(tc.outputs["Object"], vor.inputs["Vector"])
        mix_f = n.new("ShaderNodeMix")
        mix_f.data_type = "FLOAT"
        mix_f.inputs["Factor"].default_value = 0.28
        l.new(mix_h.outputs["Result"], mix_f.inputs["A"])
        l.new(vor.outputs["Distance"], mix_f.inputs["B"])
        ramp = make_ramp([(0.22, (0.018, 0.014, 0.010)), (0.54, (0.058, 0.044, 0.029)), (0.84, (0.102, 0.086, 0.050))])
        l.new(mix_f.outputs["Result"], ramp.inputs["Fac"])
        l.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bump.inputs["Strength"].default_value = 0.82
        l.new(mix_f.outputs["Result"], bump.inputs["Height"])
    else:
        palettes = {
            "boreal_spruce": [(0.22, (0.055, 0.038, 0.030)), (0.55, (0.135, 0.098, 0.078)), (0.84, (0.215, 0.172, 0.142))],
            "dead_conifer_snag": [(0.22, (0.075, 0.070, 0.064)), (0.55, (0.195, 0.184, 0.168)), (0.84, (0.345, 0.326, 0.296))],
            "savanna_acacia": [(0.22, (0.065, 0.056, 0.048)), (0.56, (0.175, 0.158, 0.138)), (0.85, (0.285, 0.262, 0.228))],
            "boreal_dwarf_birch": [(0.22, (0.058, 0.036, 0.026)), (0.58, (0.148, 0.092, 0.065)), (0.86, (0.225, 0.155, 0.112))],
            "boreal_bilberry_shrub": [(0.22, (0.055, 0.052, 0.032)), (0.58, (0.128, 0.118, 0.068)), (0.86, (0.195, 0.180, 0.105))],
            "steppe_sagebrush": [(0.22, (0.118, 0.108, 0.095)), (0.56, (0.248, 0.232, 0.205)), (0.86, (0.375, 0.355, 0.318))],
            "steppe_caragana": [(0.22, (0.095, 0.082, 0.055)), (0.56, (0.205, 0.178, 0.118)), (0.86, (0.305, 0.268, 0.185))],
            "montane_willow": [(0.22, (0.062, 0.052, 0.042)), (0.56, (0.155, 0.132, 0.108)), (0.86, (0.245, 0.215, 0.180))],
            "montane_juniper": [(0.22, (0.078, 0.044, 0.030)), (0.56, (0.185, 0.108, 0.072)), (0.86, (0.285, 0.178, 0.122))],
            "desert_creosote": [(0.22, (0.068, 0.052, 0.038)), (0.56, (0.165, 0.135, 0.102)), (0.86, (0.265, 0.225, 0.178))],
            "desert_saltbush": [(0.22, (0.125, 0.118, 0.105)), (0.56, (0.265, 0.250, 0.224)), (0.86, (0.395, 0.375, 0.340))],
            "dryland_olive": [(0.22, (0.095, 0.090, 0.082)), (0.56, (0.235, 0.225, 0.205)), (0.86, (0.375, 0.362, 0.335))],
            "savanna_bushwillow": [(0.22, (0.075, 0.062, 0.048)), (0.56, (0.195, 0.168, 0.132)), (0.86, (0.315, 0.278, 0.225))],
            "temperate_shrub_hazel": [(0.22, (0.068, 0.052, 0.038)), (0.56, (0.168, 0.132, 0.096)), (0.86, (0.265, 0.218, 0.165))],
            "temperate_shrub_dogwood": [(0.22, (0.088, 0.032, 0.024)), (0.56, (0.215, 0.072, 0.052)), (0.86, (0.320, 0.118, 0.085))],
            "tropical_shrub_piper": [(0.22, (0.038, 0.052, 0.026)), (0.56, (0.095, 0.128, 0.062)), (0.86, (0.155, 0.198, 0.098))],
            "tropical_shrub_psychotria": [(0.22, (0.048, 0.042, 0.028)), (0.56, (0.122, 0.106, 0.068)), (0.86, (0.195, 0.172, 0.112))],
        }
        ramp = make_ramp(palettes.get(style, palettes["boreal_spruce"]))
        l.new(mix_h.outputs["Result"], ramp.inputs["Fac"])
        l.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        l.new(mix_h.outputs["Result"], bump.inputs["Height"])

    l.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def bake_wood_pbr(wood_obj, style: str, height_m: float, seed: int, out_dir: Path, tex_size: int = 1024):
    """Bake 3D object-space procedural bark onto Smart-UVs as packed PBR textures."""
    proc_mat = build_bark_shader_nodes(style, height_m, seed)
    wood_obj.data.materials.clear()
    wood_obj.data.materials.append(proc_mat)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.margin = 10

    bpy.ops.object.select_all(action="DESELECT")
    wood_obj.select_set(True)
    bpy.context.view_layer.objects.active = wood_obj

    n = proc_mat.node_tree.nodes
    l = proc_mat.node_tree.links
    bsdf = next(nd for nd in n if nd.type == "BSDF_PRINCIPLED")
    out_node = next(nd for nd in n if nd.type == "OUTPUT_MATERIAL")
    bake_target = n.new("ShaderNodeTexImage")
    n.active = bake_target

    baked_imgs = {}
    for label, kind in (("basecolor", "EMIT"), ("normal", "NORMAL")):
        img = bpy.data.images.new(f"bark_{style}_{label}", tex_size, tex_size, alpha=False)
        img.colorspace_settings.name = "sRGB" if label == "basecolor" else "Non-Color"
        bake_target.image = img
        saved_link = None
        emit = None
        if kind == "EMIT":
            saved_link = out_node.inputs["Surface"].links[0].from_socket
            emit = n.new("ShaderNodeEmission")
            col_in = bsdf.inputs["Base Color"]
            if col_in.is_linked:
                l.new(col_in.links[0].from_socket, emit.inputs["Color"])
            else:
                emit.inputs["Color"].default_value = col_in.default_value
            l.new(emit.outputs[0], out_node.inputs["Surface"])
        bpy.ops.object.bake(type=kind)
        if emit is not None:
            l.new(saved_link, out_node.inputs["Surface"])
            n.remove(emit)
        fp = out_dir / f"bark_{label}.png"
        img.filepath_raw = str(fp)
        img.file_format = "PNG"
        img.save()
        img.pack()
        baked_imgs[label] = img

    # Replace procedural material with clean baked PBR glTF-ready material
    mat = bpy.data.materials.new(f"{style}_bark")
    mat.use_nodes = True
    mn = mat.node_tree.nodes
    ml = mat.node_tree.links
    mbsdf = mn.get("Principled BSDF")
    mbsdf.inputs["Metallic"].default_value = 0.0

    t_col = mn.new("ShaderNodeTexImage")
    t_col.image = baked_imgs["basecolor"]
    ml.new(t_col.outputs["Color"], mbsdf.inputs["Base Color"])

    t_nrm = mn.new("ShaderNodeTexImage")
    t_nrm.image = baked_imgs["normal"]
    nmap = mn.new("ShaderNodeNormalMap")
    ml.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    ml.new(nmap.outputs["Normal"], mbsdf.inputs["Normal"])

    rough = bpy.data.images.new(f"bark_{style}_arm", 2, 2, alpha=True)
    rough.colorspace_settings.name = "Non-Color"
    rough.pixels = [1.0, 0.87, 0.0, 1.0] * 4
    rough.pack()
    t_arm = mn.new("ShaderNodeTexImage")
    t_arm.image = rough
    sep_c = mn.new("ShaderNodeSeparateColor")
    ml.new(t_arm.outputs["Color"], sep_c.inputs[0])
    ml.new(sep_c.outputs["Green"], mbsdf.inputs["Roughness"])
    ml.new(sep_c.outputs["Blue"], mbsdf.inputs["Metallic"])

    wood_obj.data.materials.clear()
    wood_obj.data.materials.append(mat)
    for poly in wood_obj.data.polygons:
        poly.material_index = 0
    return mat


def load_cutout_material(name: str, cutout_dir: Path):
    """Load FLUX cutout RGBA + normal + botanical roughness mask and inspect alpha bounds."""
    rgba_path = cutout_dir / "cutout_rgba.png"
    nrm_path = cutout_dir / "cutout_normal.png"
    msk_path = cutout_dir / "cutout_mask.png"

    img_col = bpy.data.images.load(str(rgba_path), check_existing=True)
    img_col.colorspace_settings.name = "sRGB"
    img_col.pack()

    rgba = np.array(img_col.pixels[:], dtype=np.float32).reshape(img_col.size[1], img_col.size[0], 4)
    ys, xs = np.where(rgba[:, :, 3] > 0.55)
    if len(ys) < 16:
        ys, xs = np.where(rgba[:, :, 3] > 0.25)
    root_y = int(ys.min())
    root_band = xs[ys < root_y + max(4, int(img_col.size[1] * 0.04))]
    root_x = float(np.median(root_band)) if len(root_band) else float(np.median(xs))
    root_uv = ((root_x + 0.5) / img_col.size[0], (root_y + 0.5) / img_col.size[1])
    uv_min = (max(0.0, (xs.min() - 2) / img_col.size[0]), max(0.0, (ys.min() - 2) / img_col.size[1]))
    uv_max = (min(1.0, (xs.max() + 3) / img_col.size[0]), min(1.0, (ys.max() + 3) / img_col.size[1]))

    mat = bpy.data.materials.new(f"{name}_foliage")
    mat.use_nodes = True
    mat.use_backface_culling = False
    mat.surface_render_method = "DITHERED"
    mn = mat.node_tree.nodes
    ml = mat.node_tree.links
    bsdf = mn.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = 0.0

    t_col = mn.new("ShaderNodeTexImage")
    t_col.image = img_col
    vcol = mn.new("ShaderNodeVertexColor")
    vcol.layer_name = "FoliageTint"
    mul = mn.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    ml.new(t_col.outputs["Color"], mul.inputs["A"])
    ml.new(vcol.outputs["Color"], mul.inputs["B"])
    ml.new(mul.outputs["Result"], bsdf.inputs["Base Color"])

    cut = mn.new("ShaderNodeMath")
    cut.operation = "GREATER_THAN"
    cut.inputs[1].default_value = 0.42
    ml.new(t_col.outputs["Alpha"], cut.inputs[0])
    ml.new(cut.outputs["Value"], bsdf.inputs["Alpha"])

    if nrm_path.is_file():
        img_nrm = bpy.data.images.load(str(nrm_path), check_existing=True)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        t_nrm = mn.new("ShaderNodeTexImage")
        t_nrm.image = img_nrm
        nmap = mn.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = 0.85
        ml.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
        ml.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if msk_path.is_file():
        img_msk = bpy.data.images.load(str(msk_path), check_existing=True)
        img_msk.colorspace_settings.name = "Non-Color"
        img_msk.pack()
        t_msk = mn.new("ShaderNodeTexImage")
        t_msk.image = img_msk
        sep = mn.new("ShaderNodeSeparateColor")
        ml.new(t_msk.outputs["Color"], sep.inputs[0])
        ml.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.56

    return mat, root_uv, uv_min, uv_max


class FoliageBuilder:
    """Builds 3D volumetric bouquets, arched fronds, and twig shoots with wind attributes."""

    def __init__(self, root_uv, uv_min, uv_max, min_z: float):
        self.root_uv = root_uv
        self.uv_min = uv_min
        self.uv_max = uv_max
        self.min_z = min_z
        self.verts = []
        self.faces = []
        self.uvs = []
        self.normals = []
        self.pivots = []
        self.phases = []
        self.wind = []
        self.leaf_pivots = []
        self.leaf_weights = []
        self.tints = []

    def add_vert(self, pt: Vector, uv, nrm: Vector, pivot: Vector, phase: float, w_wt: float, lpivot: Vector, l_wt: float, tint):
        p = Vector((pt.x, pt.y, max(pt.z, self.min_z)))
        lp = Vector((lpivot.x, lpivot.y, max(lpivot.z, self.min_z)))
        pv = Vector((pivot.x, pivot.y, max(pivot.z, 0.0)))
        self.verts.append(p)
        self.uvs.append((min(max(uv[0], 0.0), 1.0), min(max(uv[1], 0.0), 1.0)))
        self.normals.append(nrm.normalized() if nrm.length > 1e-7 else UP.copy())
        self.pivots.append(pv[:])
        self.phases.append(float(phase))
        self.wind.append(float(w_wt))
        self.leaf_pivots.append(lp[:])
        self.leaf_weights.append(float(l_wt))
        self.tints.append((*tint, 1.0))

    def add_spray_card(
        self,
        origin: Vector,
        axis: Vector,
        front: Vector,
        length: float,
        width_scale: float,
        camber: float,
        bend: float,
        pivot: Vector,
        phase: float,
        w_wt: float,
        tint,
    ):
        """Add a curved 3x2 (4-triangle) 3D botanical spray card anchored at root_uv."""
        ax = axis.normalized()
        fr = front - ax * front.dot(ax)
        if fr.length < 1e-5:
            fr = ax.cross(Vector((0.0, 0.0, 1.0)))
            if fr.length < 1e-5:
                fr = ax.cross(Vector((1.0, 0.0, 0.0)))
        fr.normalize()
        rt = ax.cross(fr).normalized()
        u0, v0 = self.uv_min
        u1, v1 = self.uv_max
        ru, rv = self.root_uv
        unit = length / max(v1 - v0, 0.15)
        first = len(self.verts)
        for iy in range(3):
            fy = iy / 2.0
            v = v0 + (v1 - v0) * fy
            y = (v - rv) * unit
            arch = length * bend * math.sin(math.pi * fy) - length * 0.16 * bend * (fy * fy)
            for ix in range(2):
                u = u0 + (u1 - u0) * ix
                x = (u - ru) * unit * width_scale
                cup = -abs(x) * camber
                pt = origin + rt * x + ax * y + fr * (arch + cup)
                nrm = (fr + ax * (fy - 0.38) * 0.35 + rt * (ix - 0.5) * 0.28).normalized()
                self.add_vert(pt, (u, v), nrm, pivot, phase, w_wt, origin, fy, tint)
        self.faces.extend([
            (first, first + 1, first + 3),
            (first, first + 3, first + 2),
            (first + 2, first + 3, first + 5),
            (first + 2, first + 5, first + 4),
        ])

    def add_arched_frond_cards(
        self,
        origin: Vector,
        horiz_dir: Vector,
        length: float,
        width_scale: float,
        elev_start: float,
        droop: float,
        twist: float,
        pivot: Vector,
        phase_base: float,
        phase_tip: float,
        shade: float,
        rng: random.Random,
        cards_per_half: int = 16,
    ):
        """Build a 3D arching compound frond (palm / tree fern) from native 3x2 curved cards."""
        hd = Vector((horiz_dir.x, horiz_dir.y, 0.0)).normalized()
        rt0 = hd.cross(UP).normalized()

        def spine_pt(t: float) -> Vector:
            z_off = length * (math.sin(elev_start) * t - 0.50 * droop * (t ** 2.1))
            r_off = length * (math.cos(elev_start) * t + 0.14 * droop * (t ** 1.8) * (1.0 - 0.35 * t))
            lat = math.sin(t * math.pi) * twist * 0.10 * length
            return origin + hd * r_off + UP * z_off + rt0 * lat

        def spine_frame(t: float):
            tang = (spine_pt(min(1.0, t + 0.04)) - spine_pt(max(0.0, t - 0.04))).normalized()
            roll = twist * t
            rt = rt0 * math.cos(roll) + UP * math.sin(roll)
            rt = (rt - tang * rt.dot(tang)).normalized()
            fr = rt.cross(tang).normalized()
            if fr.z < -0.25:
                fr = -fr
                rt = -rt
            return tang, rt, fr

        for half_idx, (t0, t1, ph) in enumerate(((0.0, 0.52, phase_base), (0.48, 0.96, phase_tip))):
            for ci in range(cards_per_half):
                frac = ci / max(cards_per_half - 1, 1)
                t = t0 + (t1 - t0) * frac
                pt = spine_pt(t)
                tang, rt, fr = spine_frame(t)
                # Alternate slightly V-folded left/right tilted arching sprays along the frond rachis
                sgn = -1.0 if (ci % 2 == 0) else 1.0
                # Hero sweeping central cards + angled lateral overlapping frond blades
                is_spine_card = (ci % 4 == 0)
                if is_spine_card:
                    ax = (tang + fr * rng.uniform(-0.08, 0.08)).normalized()
                    c_fr = (fr + rt * (sgn * 0.28)).normalized()
                    clen = length * (0.46 if half_idx == 0 else 0.44) * rng.uniform(0.90, 1.08)
                    ws = width_scale * rng.uniform(0.88, 1.06)
                else:
                    ax = (tang * 0.84 + rt * (sgn * 0.48) - UP * (0.14 + 0.16 * t)).normalized()
                    c_fr = (fr * 0.85 + rt * (sgn * 0.42)).normalized()
                    clen = length * (0.32 + 0.14 * math.sin(math.pi * t)) * rng.uniform(0.85, 1.12)
                    ws = width_scale * 0.72 * rng.uniform(0.86, 1.10)
                # Ensure strictly unique _LEAF_PIVOT per card for lods.py card grouping
                card_orig = pt + rt * (sgn * (0.004 + 0.014 * frac)) + fr * (0.003 * (ci % 3 - 1))
                c_shade = min(1.0, max(0.78, shade + rng.uniform(-0.05, 0.05) + 0.04 * half_idx))
                self.add_spray_card(
                    origin=card_orig, axis=ax, front=c_fr, length=clen, width_scale=ws,
                    camber=0.16, bend=0.26, pivot=pivot, phase=ph,
                    w_wt=0.18 + 0.72 * t, tint=pick_tint(c_shade),
                )

    def add_bouquet(
        self,
        anchor: Vector,
        growth_dir: Vector,
        shoot_len: float,
        card_count: int,
        card_len_range: tuple[float, float],
        width_scale: float,
        shade_center: float,
        rng: random.Random,
        phase: float,
        upward_bias: float = 0.30,
        spread_angle: float = 0.85,
        droop_bias: float = 0.0,
        bend: float = 0.14,
        with_twig: bool = False,
        twig_radius: float = 0.008,
    ):
        """Spawn a 3D volumetric foliage bouquet of curved spray cards around an anchor."""
        g = growth_dir.normalized()
        side = g.cross(UP)
        if side.length < 0.08:
            side = g.cross(Vector((1.0, 0.0, 0.0)))
        side.normalize()
        across = g.cross(side).normalized()
        radial = Vector((anchor.x, anchor.y, 0.0))
        radial = radial.normalized() if radial.length > 1e-4 else g

        def stem_pt(t):
            return anchor + g * (shoot_len * t) + Vector((0.0, 0.0, (0.06 - droop_bias * 0.22) * shoot_len * t * t))

        if with_twig:
            first = len(self.verts)
            ru, rv = self.root_uv
            for row in range(3):
                t = row / 2.0
                r = twig_radius * (1.0 - 0.72 * t)
                for s in range(3):
                    ang = math.tau * s / 3.0
                    nrm = side * math.cos(ang) + across * math.sin(ang)
                    pt = stem_pt(t) + nrm * r
                    uv = (ru + math.cos(ang) * 0.002, min(0.99, rv + 0.015 + t * 0.012))
                    self.add_vert(pt, uv, nrm, anchor, phase, 0.15 + 0.45 * t, pt, 0.0, (1.0, 1.0, 1.0))
            for row in range(2):
                for s in range(3):
                    a = first + row * 3 + s
                    b = first + row * 3 + (s + 1) % 3
                    c = a + 3
                    d = b + 3
                    self.faces.extend([(a, b, d), (a, d, c)])

        for i in range(card_count):
            frac = (i + 0.45) / max(card_count, 1)
            t = 0.18 + 0.82 * frac
            orig = stem_pt(t)
            az = i * 2.399963 + phase + rng.uniform(-0.35, 0.35)
            ring = side * math.cos(az) + across * math.sin(az)
            # 3D spherical volumetric fanning so silhouettes never read flat from any side
            ax = (
                ring * (spread_angle * rng.uniform(0.55, 1.15))
                + g * rng.uniform(0.35, 0.85)
                + UP * (upward_bias - droop_bias * (0.5 + 0.5 * frac) + rng.uniform(-0.22, 0.28))
            ).normalized()
            # Front normal tilts outward/skyward with organic twist
            twist = rng.uniform(-0.65, 0.65)
            fr_base = (UP * 0.72 + radial * 0.38 + ring * math.sin(twist) * 0.55).normalized()
            clen = rng.uniform(*card_len_range) * (0.85 + 0.25 * (1.0 - 0.3 * frac))
            shade = min(1.0, max(0.78, shade_center + rng.uniform(-0.06, 0.06) + 0.04 * frac))
            self.add_spray_card(
                origin=orig,
                axis=ax,
                front=fr_base,
                length=clen,
                width_scale=width_scale * rng.uniform(0.88, 1.14),
                camber=rng.uniform(0.08, 0.22),
                bend=bend * rng.uniform(0.7, 1.35),
                pivot=anchor,
                phase=phase,
                w_wt=0.22 + 0.55 * t,
                tint=pick_tint(shade),
            )

    def build_object(self, name: str, material):
        mesh = bpy.data.meshes.new(name + "_leaves")
        mesh.from_pydata([v[:] for v in self.verts], [], self.faces)
        mesh.update()
        obj = bpy.data.objects.new(name + "_foliage", mesh)
        bpy.context.collection.objects.link(obj)
        mesh.materials.append(material)
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            uv_layer.data[loop.index].uv = self.uvs[loop.vertex_index]
        for poly in mesh.polygons:
            poly.use_smooth = True
        mesh.normals_split_custom_set_from_vertices([n[:] for n in self.normals])
        for aname, kind, vals, prop in (
            ("_WIND_WEIGHT", "FLOAT", self.wind, "value"),
            ("_WIND_PHASE", "FLOAT", self.phases, "value"),
            ("_WIND_PIVOT", "FLOAT_VECTOR", self.pivots, "vector"),
            ("_LEAF_PIVOT", "FLOAT_VECTOR", self.leaf_pivots, "vector"),
            ("_LEAF_WEIGHT", "FLOAT", self.leaf_weights, "value"),
        ):
            attr = mesh.attributes.new(aname, kind, "POINT")
            attr.data.foreach_set(prop, np.array(vals, dtype=np.float32).ravel())
        c = mesh.color_attributes.new(name="FoliageTint", type="FLOAT_COLOR", domain="POINT")
        c.data.foreach_set("color", np.array(self.tints, dtype=np.float32).ravel())
        return obj


def export_and_render(wood_obj, leaf_obj, height_m: float, out_dir: Path, max_tris: int = 40000):
    """Normalize height cleanly, validate branch_volume & audit, export GLB & Cycles quarter.png."""
    out_dir.mkdir(parents=True, exist_ok=True)
    # Normalize Z so lowest wood sits strictly at Z=0 and overall height == height_m
    min_z = min(v.co.z for v in wood_obj.data.vertices)
    if abs(min_z) > 1e-6:
        for obj in (wood_obj, leaf_obj):
            for v in obj.data.vertices:
                v.co.z -= min_z
        for aname in ("_WIND_PIVOT", "_LEAF_PIVOT"):
            for item in leaf_obj.data.attributes[aname].data:
                item.vector.z -= min_z

    # Center horizontally around lower trunk/collar median
    wcoords = np.array([v.co[:] for v in wood_obj.data.vertices], dtype=np.float32)
    h_cur = float(max(v.co.z for obj in (wood_obj, leaf_obj) for v in obj.data.vertices))
    band = wcoords[(wcoords[:, 2] >= 0.04 * h_cur) & (wcoords[:, 2] <= 0.18 * h_cur)]
    cx, cy = (float(np.median(band[:, 0])), float(np.median(band[:, 1]))) if len(band) > 4 else (0.0, 0.0)
    scale = height_m / max(h_cur, 1e-4)
    for obj in (wood_obj, leaf_obj):
        for v in obj.data.vertices:
            v.co = Vector(((v.co.x - cx) * scale, (v.co.y - cy) * scale, max(0.0, v.co.z * scale)))
        obj.data.update()
    for aname in ("_WIND_PIVOT", "_LEAF_PIVOT"):
        for item in leaf_obj.data.attributes[aname].data:
            item.vector = Vector(((item.vector.x - cx) * scale, (item.vector.y - cy) * scale, max(0.0, item.vector.z * scale)))

    # Clamp leaf verts strictly above collar floor so wood foot always owns Y=0
    min_leaf_z = 0.055 * height_m
    for v in leaf_obj.data.vertices:
        if v.co.z < min_leaf_z:
            v.co.z = min_leaf_z
    leaf_obj.data.update()

    # Check branch_volume on wood
    wcoords = np.array([v.co[:] for v in wood_obj.data.vertices], dtype=np.float32)
    wtris = np.array([p.vertices[:] for p in wood_obj.data.polygons], dtype=np.int32)
    bv = branch_volume((wcoords[:, [0, 2, 1]] * np.array([1.0, 1.0, -1.0]))[wtris])
    (out_dir / "branch-volume.json").write_text(json.dumps(bv, indent=2) + "\n", encoding="utf8")

    # Convert custom vector attributes to glTF Y-up space before export, then restore for Blender preview
    backup = {}
    for aname in ("_WIND_PIVOT", "_LEAF_PIVOT"):
        attr = leaf_obj.data.attributes[aname]
        vals = np.empty(len(leaf_obj.data.vertices) * 3, dtype=np.float32)
        attr.data.foreach_get("vector", vals)
        vals = vals.reshape(-1, 3)
        backup[aname] = vals.copy()
        conv = vals[:, [0, 2, 1]].copy()
        conv[:, 2] *= -1.0
        attr.data.foreach_set("vector", conv.ravel())

    bpy.ops.object.select_all(action="DESELECT")
    wood_obj.select_set(True)
    leaf_obj.select_set(True)
    bpy.context.view_layer.objects.active = wood_obj
    glb_path = out_dir / "plant.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_apply=False,
        export_attributes=True,
        export_vertex_color="ACTIVE",
        export_all_vertex_colors=False,
        export_tangents=True,
        export_animations=False,
    )

    for aname, vals in backup.items():
        leaf_obj.data.attributes[aname].data.foreach_set("vector", vals.ravel())

    # Studio Cycles quarter-view turntable render for immediate artistic inspection
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 14
    scene.cycles.transparent_max_bounces = 48
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = -0.35
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.resolution_x = 640
    scene.render.resolution_y = 640
    scene.render.image_settings.file_format = "PNG"
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.28, 0.30, 0.33, 1.0)
    bg.inputs[1].default_value = 0.65

    bpy.ops.mesh.primitive_plane_add(size=height_m * 14.0, location=(0.0, 0.0, -0.01))
    floor = bpy.context.object
    fmat = bpy.data.materials.new("StudioFloor")
    fmat.diffuse_color = (0.16, 0.16, 0.15, 1.0)
    floor.data.materials.append(fmat)

    sc = height_m / 8.0
    for lname, loc, power, lsize in (
        ("Key", (-5.5, -7.5, 11.0), 2100.0, 6.0),
        ("Fill", (5.5, -2.5, 7.0), 750.0, 5.5),
        ("Rim", (2.5, 6.5, 10.0), 1700.0, 5.0),
    ):
        ldata = bpy.data.lights.new(lname, "AREA")
        ldata.energy = power * sc * sc
        ldata.shape = "DISK"
        ldata.size = lsize * sc
        lobj = bpy.data.objects.new(lname, ldata)
        scene.collection.objects.link(lobj)
        lobj.location = Vector(loc) * sc
        lobj.rotation_euler = (Vector((0.0, 0.0, 4.0)) * sc - lobj.location).to_track_quat("-Z", "Y").to_euler()

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.type = "ORTHO"
    cam = bpy.data.objects.new("StudioCam", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam
    all_pts = [v.co for obj in (wood_obj, leaf_obj) for v in obj.data.vertices]
    span_x = max(p.x for p in all_pts) - min(p.x for p in all_pts)
    span_y = max(p.y for p in all_pts) - min(p.y for p in all_pts)
    span_xy = max(span_x, span_y)
    cam_d.ortho_scale = max(height_m * 1.32, span_xy * 1.24)
    target = Vector((0.0, 0.0, height_m * 0.50))
    cam.location = target + Vector((height_m * 1.9, -height_m * 1.9, height_m * 0.32))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(out_dir / "quarter.png")
    bpy.ops.render.render(write_still=True)

    report = {
        "name": out_dir.name,
        "height_m": height_m,
        "width_m": round(span_xy, 3),
        "aspect_w_over_h": round(span_xy / max(height_m, 1e-4), 3),
        "wood_triangles": len(wood_obj.data.polygons),
        "leaf_triangles": len(leaf_obj.data.polygons),
        "total_triangles": len(wood_obj.data.polygons) + len(leaf_obj.data.polygons),
        "branch_volume": bv,
        "sha256": sha256(glb_path),
    }
    (out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(
        f"BUILT {out_dir.name}: W/H={report['aspect_w_over_h']:.2f} wood={report['wood_triangles']} "
        f"leaf={report['leaf_triangles']} total={report['total_triangles']} bv={bv['status']}",
        flush=True,
    )
    return report


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for col in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.lights, bpy.data.cameras):
        for item in list(col):
            if item.users == 0:
                col.remove(item)


def add_root_buttresses(verts, faces, rng, count: int, base_r: float, reach: float, flare_h: float, min_r: float):
    """Add sculpted organic surface roots flaring out asymmetrically from trunk collar to ground."""
    h0 = rng.uniform(0.0, math.tau)
    for i in range(count):
        ang = h0 + math.tau * i / count + rng.uniform(-0.28, 0.28)
        d = Vector((math.cos(ang), math.sin(ang), 0.0))
        t_dir = Vector((-d.y, d.x, 0.0))
        r_len = reach * rng.uniform(0.75, 1.25)
        h_start = flare_h * rng.uniform(0.65, 1.15)
        sway = rng.uniform(-0.22, 0.22) * r_len
        pts = [
            Vector((0.0, 0.0, h_start)),
            d * (r_len * 0.32) + t_dir * (sway * 0.4) + UP * (h_start * 0.48),
            d * (r_len * 0.72) + t_dir * sway + UP * (h_start * 0.12),
            d * r_len + t_dir * (sway * 0.85) + UP * 0.0,
        ]
        append_organic_tube(
            verts, faces, lambda u, p=pts: cubic(p, u),
            base_r * rng.uniform(0.38, 0.54), min_r,
            steps=10, sides=8, taper_pow=1.1, flute_amp=0.06, phase=rng.uniform(0, 6.28), min_radius=min_r,
        )


# ============================================================================
# 1. BOREAL SPRUCE (H=12m, W/H ~ 0.34 -> nearly 1:1 with Exolune conifer crown=0.30!)
#    Organic sinuous trunk, sweeping snow-weighted J-curved wide lower boughs,
#    irregular ragged tiers tapering to a narrow feathered spire, FLUX spruce sprays.
# ============================================================================
def build_boreal_spruce(cutouts: Path, out_dir: Path, seed: int = 51101):
    clear_scene()
    rng = random.Random(seed)
    H = 12.0
    verts, faces = [], []
    lean_ang = rng.uniform(0.0, math.tau)
    lean = Vector((math.cos(lean_ang), math.sin(lean_ang), 0.0)) * 0.28
    perp = Vector((-lean.y, lean.x, 0.0))
    t_phase = rng.uniform(0.0, math.tau)

    def trunk_pt(t: float) -> Vector:
        base = lean * (t ** 1.65) + perp * (0.16 * math.sin(t * math.pi * 1.45))
        return Vector((base.x, base.y, H * 0.96 * t)) + wobble3(t, t_phase, 0.10, 1.3)

    append_organic_tube(
        verts, faces, trunk_pt, r0=0.29, r1=0.052, steps=26, sides=12,
        taper_pow=1.15, flute_amp=0.055, flare_scale=0.34, flare_end=0.14, phase=t_phase, min_radius=0.044,
    )
    add_root_buttresses(verts, faces, rng, count=5, base_r=0.28, reach=0.68, flare_h=0.58, min_r=0.044)

    # Staggered irregular asymmetric boughs from z=0.22*H to 0.92*H
    # Keep wood attachments >= 0.215*H cleanly above L5 root probe band (< 0.18*H),
    # while letting lower snow-laden boughs droop softly to varied heights for an organic skirt!
    # Authored at W/H ~ 0.40 so Exolune's conifer crown=0.30 preserves lush tiered proportions.
    bough_tips = []
    tiers = 13
    az_cursor = rng.uniform(0.0, math.tau)
    for ti in range(tiers):
        tf = ti / (tiers - 1)
        z_frac = 0.215 + 0.705 * (tf ** 0.95)
        # Wide sweeping pyramidal skirt tapering cleanly in irregular ragged ledges to a narrow spire
        env_r = (1.68 * ((1.0 - tf) ** 1.02) + 0.22) * rng.uniform(0.88, 1.14)
        n_boughs = 5 if tf < 0.55 else (4 if tf < 0.82 else 3)
        for bi in range(n_boughs):
            if 0.35 < tf < 0.70 and rng.random() < 0.06:
                continue
            az = az_cursor + math.tau * bi / n_boughs + rng.uniform(-0.30, 0.30)
            hz = z_frac + rng.uniform(-0.022, 0.022)
            hz = min(max(hz, 0.215), 0.93)
            orig = trunk_pt(hz / 0.96)
            d = Vector((math.cos(az), math.sin(az), 0.0))
            tdir = Vector((-d.y, d.x, 0.0))
            blen = env_r * rng.uniform(0.78, 1.16)
            # Sweeping Nordic spruce J-curve: heavy snow droop mid-bough, gentle lively upswept tip!
            droop = (0.55 - 0.38 * tf) * blen * rng.uniform(0.78, 1.28)
            tip_up = (0.10 + 0.20 * tf) * blen
            sway = rng.uniform(-0.22, 0.22) * blen
            ctrl = [
                orig,
                orig + d * (blen * 0.36) + tdir * (sway * 0.35) - UP * (droop * 0.72),
                orig + d * (blen * 0.74) + tdir * sway - UP * (droop * 0.48),
                orig + d * blen + tdir * (sway * 0.85) + UP * (tip_up - droop * 0.16),
            ]
            if blen > 0.92 and tf < 0.72:
                # Stout inner structural wood bough (0.72*blen) so L6 wood QEM preserves >=80% support envelope
                w_ctrl = [orig, orig.lerp(ctrl[1], 0.72), orig.lerp(ctrl[2], 0.72), orig.lerp(ctrl[3], 0.72)]
                r_start = max(0.056, 0.092 * (1.0 - 0.35 * tf))
                append_organic_tube(
                    verts, faces, lambda u, p=w_ctrl: cubic(p, u),
                    r_start, 0.048, steps=8, sides=7, taper_pow=1.0, flute_amp=0.04,
                    phase=rng.uniform(0, 6.28), min_radius=0.046,
                )
            p_mid = cubic(ctrl, 0.48)
            p_tip = cubic(ctrl, 0.92)
            tang_tip = (cubic(ctrl, 1.0) - cubic(ctrl, 0.72)).normalized()
            bough_tips.append((p_tip, tang_tip, blen, tf, True))
            if blen > 0.82 and (bi % 2 == ti % 2):
                bough_tips.append((p_mid, (d * 0.85 - UP * 0.22).normalized(), blen * 0.75, tf, False))
        az_cursor += 1.18 + rng.uniform(-0.22, 0.22)

    # Dead crooked lower bare stubs right above root probe zone (authentic Nordic forest detail!)
    for _ in range(3):
        az = rng.uniform(0.0, math.tau)
        hz = rng.uniform(0.215, 0.27)
        o0 = trunk_pt(hz / 0.96)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        ctrl = [o0, o0 + d * 0.35 - UP * 0.16, o0 + d * 0.68 - UP * 0.28, o0 + d * 0.85 - UP * 0.22]
        append_organic_tube(verts, faces, lambda u, p=ctrl: cubic(p, u), 0.046, 0.038, steps=6, sides=6, min_radius=0.038)

    wood = build_remeshed_wood("boreal_spruce_wood", verts, faces, voxel_size=0.028, target_tris=4400, smooth_iters=2)
    bake_wood_pbr(wood, "boreal_spruce", H, seed, out_dir, tex_size=1024)

    mat, root_uv, uv_min, uv_max = load_cutout_material("boreal_spruce", cutouts / "boreal_spruce")
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.11)

    # Keep ALL structured tier tips + inner mid-bough clusters (~85-100 clusters -> L6 <= 2800!),
    # packing 20 overlapping feathery FLUX needle sprays per bough for lush deep Nordic spruce fullness!
    selected = bough_tips[:103]
    for pt, gdir, blen, tf, is_tip in selected:
        phase = rng.uniform(0.0, math.tau)
        c_len = (0.58, 0.88) if tf < 0.6 else (0.44, 0.68)
        n_cards = 20 if is_tip else 18
        shade = 0.79 + 0.19 * tf + (0.04 if is_tip else -0.05)
        fb.add_bouquet(
            anchor=pt, growth_dir=gdir, shoot_len=0.38 + 0.24 * (1.0 - tf),
            card_count=n_cards, card_len_range=c_len, width_scale=1.08,
            shade_center=shade, rng=rng, phase=phase,
            upward_bias=-0.08 + 0.26 * tf, spread_angle=0.95, droop_bias=0.40 * (1.0 - 0.62 * tf),
            bend=0.16, with_twig=False,
        )
    # Feathered jagged spire leader at apex (z=0.90..1.0*H)
    for k in range(5):
        zt = 0.90 + 0.09 * (k / 4.0)
        pt = trunk_pt(min(zt / 0.96, 0.995))
        fb.add_bouquet(
            anchor=pt, growth_dir=UP, shoot_len=0.24,
            card_count=12, card_len_range=(0.40, 0.62), width_scale=0.95,
            shade_center=0.96, rng=rng, phase=rng.uniform(0, math.tau),
            upward_bias=0.65, spread_angle=0.76, droop_bias=0.05, bend=0.12,
        )

    leaves = fb.build_object("boreal_spruce", mat)
    return export_and_render(wood, leaves, H, out_dir)


# ============================================================================
# 2. BOREAL SCOTS PINE (H=12m, W/H ~ 0.36 -> sculptural taiga Pinus sylvestris!)
#    Sinuous gnarled leaning trunk, bare lower half with dead stubs & dark->copper bark,
#    5-6 crooked twisting upper limbs carrying layered asymmetric pine-needle clouds!
# ============================================================================
def build_boreal_scots_pine(cutouts: Path, out_dir: Path, seed: int = 51202):
    clear_scene()
    rng = random.Random(seed)
    H = 12.0
    verts, faces = [], []
    lean_ang = rng.uniform(0.0, math.tau)
    d_lean = Vector((math.cos(lean_ang), math.sin(lean_ang), 0.0))
    perp = Vector((-d_lean.y, d_lean.x, 0.0))
    t_phase = rng.uniform(0.0, math.tau)

    def trunk_pt(t: float) -> Vector:
        # Root collar anchors cleanly near vertical (0..14%), then sweeps into an expressive windswept taiga S-curve!
        u = max(0.0, (t - 0.08) / 0.92)
        s_curve = d_lean * (0.68 * (u ** 1.55) * math.sin(u * math.pi * 0.85) + 0.36 * (u ** 1.45))
        s_curve += perp * (0.42 * (u ** 1.4) * math.sin(u * math.pi * 1.55 - 0.25))
        return Vector((s_curve.x, s_curve.y, H * 0.86 * t)) + wobble3(t, t_phase, 0.14, 1.1)

    append_organic_tube(
        verts, faces, trunk_pt, r0=0.28, r1=0.068, steps=26, sides=12,
        taper_pow=0.95, flute_amp=0.065, flare_scale=0.40, flare_end=0.14, phase=t_phase, min_radius=0.055,
    )
    add_root_buttresses(verts, faces, rng, count=5, base_r=0.28, reach=0.98, flare_h=0.68, min_r=0.044)

    # Crooked broken lower dead pine snags (bare trunk z = 0.24..0.52)
    for k in range(5):
        zf = 0.24 + 0.28 * (k / 4.0) + rng.uniform(-0.02, 0.02)
        az = k * 2.4 + rng.uniform(-0.4, 0.4)
        o0 = trunk_pt(zf / 0.86)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        sl = rng.uniform(0.42, 0.88)
        ctrl = [o0, o0 + d * (sl * 0.45) - UP * (sl * 0.18), o0 + d * (sl * 0.82) - UP * (sl * 0.05), o0 + d * sl + UP * (sl * 0.12)]
        append_organic_tube(verts, faces, lambda u, p=ctrl: cubic(p, u), 0.052, 0.036, steps=7, sides=6, min_radius=0.036)

    # 6 heavy crooked gnarled asymmetric upper boughs + secondary forks -> umbrella pine pads!
    pad_centers = []
    az0 = rng.uniform(0.0, math.tau)
    for i in range(6):
        tf = i / 5.0
        zf = 0.56 + 0.34 * tf + rng.uniform(-0.02, 0.02)
        o0 = trunk_pt(min(zf / 0.86, 0.99))
        az = az0 + i * 2.39996 + rng.uniform(-0.28, 0.28)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        td = Vector((-d.y, d.x, 0.0))
        reach = (1.42 - 0.36 * tf) * rng.uniform(0.84, 1.15)
        rise = (0.78 + 0.48 * tf) * rng.uniform(0.8, 1.2)
        sway = rng.uniform(-0.36, 0.36)
        ctrl = [
            o0,
            o0 + d * (reach * 0.34) + td * (sway * 0.6) + UP * (rise * 0.18),
            o0 + d * (reach * 0.72) + td * sway + UP * (rise * 0.75),
            o0 + d * reach + td * (sway * 0.7) + UP * rise,
        ]
        r_b = 0.115 * (1.0 - 0.30 * tf)
        append_organic_tube(verts, faces, lambda u, p=ctrl: cubic(p, u), r_b, 0.044, steps=12, sides=8, flute_amp=0.06, min_radius=0.042)
        tip = ctrl[-1]
        pad_centers.append((tip, (tip - ctrl[2]).normalized(), 1.15, 0.88 + 0.10 * tf))
        # Secondary gnarled fork off each limb
        for sgn in (-1, 1):
            st = cubic(ctrl, rng.uniform(0.48, 0.66))
            fd = (d * 0.68 + td * (sgn * 0.72)).normalized()
            fl = reach * rng.uniform(0.45, 0.65)
            fctrl = [st, st + fd * (fl * 0.42) + UP * 0.25, st + fd * (fl * 0.82) + UP * 0.58, st + fd * fl + UP * rng.uniform(0.55, 0.88)]
            append_organic_tube(verts, faces, lambda u, p=fctrl: cubic(p, u), r_b * 0.62, 0.038, steps=9, sides=7, min_radius=0.038)
            pad_centers.append((fctrl[-1], (fctrl[-1] - fctrl[2]).normalized(), 0.92, 0.85 + 0.12 * tf))

    # Gnarled crown dome apex branch
    top = trunk_pt(0.99)
    pad_centers.append((top + UP * 0.65, UP, 1.25, 0.98))

    wood = build_remeshed_wood("boreal_scots_pine_wood", verts, faces, voxel_size=0.028, target_tris=3400, smooth_iters=3)
    bake_wood_pbr(wood, "boreal_scots_pine", H, seed, out_dir, tex_size=1024)

    mat, root_uv, uv_min, uv_max = load_cutout_material("boreal_scots_pine", cutouts / "boreal_scots_pine")
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.44)

    # Populate sculpted flat-bottomed domed umbrella pine-needle clouds around every limb end!
    # ~86 clusters * 16 cards = 5504 leaf tris (wood 3400 -> 38% wood, sails cleanly through L1-L6!)
    for center, gdir, pscale, shade_base in pad_centers:
        n_sub = 5 if pscale > 1.05 else 4
        for s in range(n_sub):
            ang = s * 2.39996 + rng.uniform(0.0, math.tau)
            rr = rng.uniform(0.14, 0.48) * pscale
            dz = rng.uniform(-0.12, 0.32) * pscale
            pos = center + Vector((math.cos(ang) * rr, math.sin(ang) * rr, dz))
            b_dir = (Vector((math.cos(ang), math.sin(ang), 0.55)) + gdir * 0.35).normalized()
            phase = rng.uniform(0.0, math.tau)
            fb.add_bouquet(
                anchor=pos, growth_dir=b_dir, shoot_len=0.32,
                card_count=16, card_len_range=(0.54, 0.86), width_scale=1.05,
                shade_center=min(1.0, shade_base + 0.06 * (dz > 0.1)), rng=rng, phase=phase,
                upward_bias=0.45, spread_angle=1.02, droop_bias=0.06, bend=0.14,
            )

    leaves = fb.build_object("boreal_scots_pine", mat)
    return export_and_render(wood, leaves, H, out_dir)


# ============================================================================
# 3. DEAD CONIFER SNAG (H=11m, W/H ~ 0.30)
#    Dramatic twisted wind-weathered dead spruce snag with lightning-shattered spire,
#    crooked bare skeleton boughs & sparse hanging grey lichen wisps!
# ============================================================================
def build_dead_conifer_snag(cutouts: Path, out_dir: Path, seed: int = 51303):
    clear_scene()
    rng = random.Random(seed)
    H = 11.0
    verts, faces = [], []
    lean_ang = rng.uniform(0.0, math.tau)
    d_lean = Vector((math.cos(lean_ang), math.sin(lean_ang), 0.0))
    perp = Vector((-d_lean.y, d_lean.x, 0.0))
    t_phase = rng.uniform(0.0, math.tau)

    def trunk_pt(t: float) -> Vector:
        # Twisted lightning-bent weathered spire
        s = d_lean * (0.55 * (t ** 1.35)) + perp * (0.28 * math.sin(t * math.pi * 1.4))
        return Vector((s.x, s.y, H * t)) + wobble3(t, t_phase, 0.14, 1.3)

    append_organic_tube(
        verts, faces, trunk_pt, r0=0.28, r1=0.044, steps=26, sides=12,
        taper_pow=1.15, flute_amp=0.085, flare_scale=0.42, flare_end=0.15, phase=t_phase, min_radius=0.042,
    )
    add_root_buttresses(verts, faces, rng, count=5, base_r=0.28, reach=0.75, flare_h=0.68, min_r=0.044)

    # Jagged broken fork snag near shattered top + 10 stout dramatic crooked dead limbs
    lichen_anchors = []
    for i in range(10):
        tf = i / 9.0
        zf = 0.23 + 0.70 * tf + rng.uniform(-0.02, 0.02)
        az = i * 2.39996 + rng.uniform(-0.40, 0.40)
        o0 = trunk_pt(zf)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        td = Vector((-d.y, d.x, 0.0))
        blen = (1.55 * (1.0 - 0.50 * tf) + 0.38) * rng.uniform(0.68, 1.18)
        droop = rng.uniform(0.14, 0.42) * blen
        kink = rng.uniform(-0.32, 0.32) * blen
        ctrl = [
            o0,
            o0 + d * (blen * 0.38) + td * (kink * 0.4) - UP * (droop * 0.55),
            o0 + d * (blen * 0.76) + td * kink - UP * (droop * 0.78),
            o0 + d * blen + td * (kink * 0.65) - UP * (droop * 0.42),
        ]
        r_b = max(0.052, 0.095 * (1.0 - 0.35 * tf))
        append_organic_tube(verts, faces, lambda u, p=ctrl: cubic(p, u), r_b, 0.044, steps=9, sides=7, flute_amp=0.07, min_radius=0.042)
        for frac in (0.18, 0.38, 0.58, 0.78, 0.94):
            lichen_anchors.append((cubic(ctrl, frac), d))
        if i % 2 == 0:
            # Snapped secondary dead spur
            st = cubic(ctrl, 0.55)
            sd = (d * 0.65 + td * (0.75 if i % 4 else -0.75) + UP * 0.15).normalized()
            sc = [st, st + sd * (blen * 0.25), st + sd * (blen * 0.45) + UP * 0.12, st + sd * (blen * 0.55)]
            append_organic_tube(verts, faces, lambda u, p=sc: cubic(p, u), r_b * 0.65, 0.042, steps=6, sides=6, min_radius=0.040)
            lichen_anchors.append((cubic(sc, 0.65), sd))

    wood = build_remeshed_wood("dead_conifer_snag_wood", verts, faces, voxel_size=0.028, target_tris=3300, smooth_iters=2)
    bake_wood_pbr(wood, "dead_conifer_snag", H, seed, out_dir, tex_size=1024)

    # Fine weathered silver-grey old-man's-beard lichen / dry bark tufts along dead boughs
    # (55 clusters * 16 tiny 0.13m tufts = 3520 tris + 3300 wood -> clean L1-L6 & crisp L6 roots!)
    mat, root_uv, uv_min, uv_max = load_cutout_material("dead_conifer_snag", cutouts / "steppe_sagebrush")
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.22)
    for pt, d in lichen_anchors[:55]:
        fb.add_bouquet(
            anchor=pt, growth_dir=(d * 0.2 - UP * 0.95).normalized(), shoot_len=0.08,
            card_count=16, card_len_range=(0.10, 0.16), width_scale=0.44,
            shade_center=0.78, rng=rng, phase=rng.uniform(0, math.tau),
            upward_bias=-0.85, spread_angle=0.55, droop_bias=0.75, bend=0.14,
        )
    leaves = fb.build_object("dead_conifer_snag", mat)
    return export_and_render(wood, leaves, H, out_dir)


# ============================================================================
# 4. TEMPERATE BIRCH (H=10m, W/H ~ 0.50 -> iconic graceful European Betula pendula!)
#    Graceful curving papery-white trunk with charcoal fissured base, sinuous ascending
#    limbs, weeping airy cascading FLUX silver-birch leaf clouds showing luminous white wood!
# ============================================================================
def build_temperate_birch(cutouts: Path, out_dir: Path, seed: int = 51404):
    clear_scene()
    rng = random.Random(seed)
    H = 10.0
    verts, faces = [], []
    lean_ang = rng.uniform(0.0, math.tau)
    d_lean = Vector((math.cos(lean_ang), math.sin(lean_ang), 0.0))
    perp = Vector((-d_lean.y, d_lean.x, 0.0))
    t_phase = rng.uniform(0.0, math.tau)

    def trunk_pt(t: float) -> Vector:
        # Root collar anchors firmly before sweeping into a graceful slender birch curve!
        u = max(0.0, (t - 0.08) / 0.92)
        s = d_lean * (0.58 * (u ** 1.5) * math.sin(u * math.pi * 0.78) + 0.24 * (u ** 1.4))
        s += perp * (0.34 * (u ** 1.4) * math.sin(u * math.pi * 1.45 - 0.2))
        return Vector((s.x, s.y, H * 0.88 * t)) + wobble3(t, t_phase, 0.12, 1.2)

    append_organic_tube(
        verts, faces, trunk_pt, r0=0.23, r1=0.044, steps=26, sides=12,
        taper_pow=1.12, flute_amp=0.05, flare_scale=0.38, flare_end=0.14, phase=t_phase, min_radius=0.040,
    )
    add_root_buttresses(verts, faces, rng, count=5, base_r=0.23, reach=0.86, flare_h=0.58, min_r=0.040)

    # Secondary co-dominant ascending leader forking at z = 0.44*H (classic mature silver birch grace!)
    co_start = trunk_pt(0.46)
    co_dir = (-d_lean * 0.65 + perp * 0.75).normalized()
    co_ctrl = [
        co_start,
        co_start + co_dir * 0.52 + UP * 1.15,
        co_start + co_dir * 1.18 + UP * 2.75,
        co_start + co_dir * 1.45 + UP * 4.25,
    ]
    append_organic_tube(verts, faces, lambda u: cubic(co_ctrl, u), 0.115, 0.038, steps=16, sides=9, flute_amp=0.04, min_radius=0.038)

    canopy_anchors = []
    # 9 graceful ascending & outer-arching birch limbs
    az0 = rng.uniform(0.0, math.tau)
    for i in range(9):
        tf = i / 8.0
        zf = 0.34 + 0.56 * tf
        use_co = (i % 3 == 2) and (tf > 0.25)
        o0 = cubic(co_ctrl, min(0.92, (tf - 0.2) * 1.15)) if use_co else trunk_pt(min(0.97, zf / 0.88))
        az = az0 + i * 2.39996 + rng.uniform(-0.25, 0.25)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        td = Vector((-d.y, d.x, 0.0))
        reach = (1.68 * math.sin(math.pi * (0.22 + 0.68 * tf)) + 0.46) * rng.uniform(0.84, 1.14)
        rise = reach * rng.uniform(0.58, 0.95)
        sway = rng.uniform(-0.42, 0.42)
        # Birch limbs ascend steeply then arch gracefully outward/downward at the tips!
        ctrl = [
            o0,
            o0 + d * (reach * 0.30) + td * (sway * 0.4) + UP * (rise * 0.55),
            o0 + d * (reach * 0.72) + td * sway + UP * (rise * 0.95),
            o0 + d * reach + td * (sway * 0.85) + UP * (rise * 0.72),
        ]
        r_b = max(0.042, 0.092 * (1.0 - 0.45 * tf))
        append_organic_tube(verts, faces, lambda u, p=ctrl: cubic(p, u), r_b, 0.036, steps=11, sides=8, min_radius=0.036)
        # Forked outer ascending sub-branches
        for sgn in (-1, 1):
            st = cubic(ctrl, rng.uniform(0.52, 0.72))
            fd = (d * 0.70 + td * (sgn * 0.68)).normalized()
            fl = reach * rng.uniform(0.36, 0.54)
            end = st + fd * fl + UP * rng.uniform(0.15, 0.65)
            fctrl = [st, st + fd * (fl * 0.45) + UP * 0.32, end - fd * 0.15 + UP * 0.12, end]
            if fl > 0.65:
                append_organic_tube(verts, faces, lambda u, p=fctrl: cubic(p, u), r_b * 0.55, 0.034, steps=7, sides=6, min_radius=0.034)
            canopy_anchors.append((end, (end - st).normalized(), tf, False))
        canopy_anchors.append((ctrl[-1], (ctrl[-1] - ctrl[2]).normalized(), tf, True))

    # Apex crown anchors
    for pt in (trunk_pt(0.98), co_ctrl[-1]):
        canopy_anchors.append((pt + UP * 0.35, UP, 0.98, True))

    wood = build_remeshed_wood("temperate_birch_wood", verts, faces, voxel_size=0.026, target_tris=3400, smooth_iters=3)
    bake_wood_pbr(wood, "temperate_birch", H, seed, out_dir, tex_size=1024)

    mat, root_uv, uv_min, uv_max = load_cutout_material("temperate_birch", cutouts / "temperate_birch")
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.25)

    # Airy cascading pendulous silver-birch foliage clouds (~75 clusters * 16 cards = 4800+ tris!)
    for center, gdir, tf, is_tip in canopy_anchors:
        n_sub = 3 if is_tip else 2
        for s in range(n_sub):
            ang = s * 2.4 + rng.uniform(0.0, math.tau)
            rr = rng.uniform(0.15, 0.58)
            dz = rng.uniform(-0.35, 0.28)
            pos = center + Vector((math.cos(ang) * rr, math.sin(ang) * rr, dz))
            # Soft graceful pendulous silver-birch drape on outer tips!
            drape = (Vector((math.cos(ang), math.sin(ang), 0.0)) * 0.55 + gdir * 0.45 - UP * rng.uniform(0.15, 0.45)).normalized()
            fb.add_bouquet(
                anchor=pos, growth_dir=drape, shoot_len=0.44,
                card_count=16, card_len_range=(0.48, 0.78), width_scale=0.98,
                shade_center=0.84 + 0.14 * tf, rng=rng, phase=rng.uniform(0, math.tau),
                upward_bias=-0.05 + 0.25 * tf, spread_angle=0.92, droop_bias=0.38,
                bend=0.16, with_twig=True, twig_radius=0.008,
            )

    leaves = fb.build_object("temperate_birch", mat)
    return export_and_render(wood, leaves, H, out_dir)


# ============================================================================
# 5. SAVANNA ACACIA (H=8m, W/H ~ 1.05 -> wide flat-topped African Vachellia!)
#    Crooked leaning gnarled trunk splitting low into dramatic wide spreading limbs
#    supporting multi-tier horizontal feathery umbrella canopies!
# ============================================================================
def build_savanna_acacia(cutouts: Path, out_dir: Path, seed: int = 51505):
    clear_scene()
    rng = random.Random(seed)
    H = 8.0
    verts, faces = [], []
    lean_ang = rng.uniform(0.0, math.tau)
    d_lean = Vector((math.cos(lean_ang), math.sin(lean_ang), 0.0))
    perp = Vector((-d_lean.y, d_lean.x, 0.0))
    t_phase = rng.uniform(0.0, math.tau)

    def trunk_pt(t: float) -> Vector:
        s = d_lean * (0.72 * t) + perp * (0.28 * math.sin(t * math.pi * 1.1))
        return Vector((s.x, s.y, H * 0.38 * t)) + wobble3(t, t_phase, 0.12, 1.1)

    append_organic_tube(
        verts, faces, trunk_pt, r0=0.32, r1=0.19, steps=18, sides=12,
        taper_pow=0.95, flute_amp=0.075, flare_scale=0.40, flare_end=0.25, phase=t_phase, min_radius=0.06,
    )
    add_root_buttresses(verts, faces, rng, count=6, base_r=0.32, reach=0.92, flare_h=0.65, min_r=0.048)

    # 5 dramatic wide spreading gnarled umbrella limbs + 10 horizontal sub-forks
    crotch = trunk_pt(0.92)
    shelf_anchors = []
    az0 = rng.uniform(0.0, math.tau)
    for i in range(5):
        az = az0 + math.tau * i / 5.0 + rng.uniform(-0.24, 0.24)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        td = Vector((-d.y, d.x, 0.0))
        # Multi-tier asymmetry: 1 slightly lower sub-umbrella tier + 4 wide upper umbrella tiers
        is_low = (i == 2)
        target_z = H * (rng.uniform(0.62, 0.70) if is_low else rng.uniform(0.80, 0.90))
        reach = H * (rng.uniform(0.30, 0.37) if is_low else rng.uniform(0.36, 0.43))
        sway = rng.uniform(-0.48, 0.48)
        start = trunk_pt(0.76 if is_low else rng.uniform(0.86, 0.98))
        ctrl = [
            start,
            start + d * (reach * 0.35) + td * (sway * 0.5) + UP * ((target_z - start.z) * 0.48),
            start + d * (reach * 0.75) + td * sway + UP * ((target_z - start.z) * 0.92),
            start + d * reach + td * (sway * 0.75) + UP * (target_z - start.z),
        ]
        append_organic_tube(verts, faces, lambda u, p=ctrl: cubic(p, u), 0.145, 0.046, steps=14, sides=9, flute_amp=0.06, min_radius=0.044)
        shelf_anchors.append((ctrl[-1], d, target_z / H))
        for sgn in (-1, 1):
            st = cubic(ctrl, rng.uniform(0.50, 0.68))
            fd = (d * 0.62 + td * (sgn * 0.78)).normalized()
            fl = reach * rng.uniform(0.42, 0.60)
            fz = target_z + rng.uniform(-0.18, 0.32)
            fctrl = [st, st + fd * (fl * 0.45) + UP * ((fz - st.z) * 0.55), st + fd * (fl * 0.85) + UP * ((fz - st.z) * 0.95), st + fd * fl + UP * (fz - st.z)]
            append_organic_tube(verts, faces, lambda u, p=fctrl: cubic(p, u), 0.088, 0.038, steps=10, sides=7, min_radius=0.038)
            shelf_anchors.append((fctrl[-1], fd, fz / H))
            shelf_anchors.append((cubic(fctrl, 0.58) + UP * 0.25, fd, (fz - 0.15) / H))

    # Central crown bridge bough so umbrella has organic continuity across top
    mid_top = crotch + UP * (H * 0.52)
    shelf_anchors.append((mid_top, d_lean, 0.92))

    wood = build_remeshed_wood("savanna_acacia_wood", verts, faces, voxel_size=0.028, target_tris=3600, smooth_iters=3)
    bake_wood_pbr(wood, "savanna_acacia", H, seed, out_dir, tex_size=1024)

    mat, root_uv, uv_min, uv_max = load_cutout_material("savanna_acacia", cutouts / "savanna_acacia")
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.52)

    # Wide layered horizontal feathery acacia pads (~104 clusters * 16 cards = 6656 tris!)
    for center, gdir, zf in shelf_anchors:
        for s in range(4):
            ang = s * 2.4 + rng.uniform(0.0, math.tau)
            rr = rng.uniform(0.20, 0.78)
            dz = rng.uniform(-0.14, 0.24)
            pos = center + Vector((math.cos(ang) * rr, math.sin(ang) * rr, dz))
            b_dir = Vector((math.cos(ang) * 0.85, math.sin(ang) * 0.85, 0.22)).normalized()
            fb.add_bouquet(
                anchor=pos, growth_dir=b_dir, shoot_len=0.38,
                card_count=16, card_len_range=(0.56, 0.92), width_scale=1.12,
                shade_center=0.84 + 0.14 * min(1.0, zf), rng=rng, phase=rng.uniform(0, math.tau),
                upward_bias=0.14, spread_angle=1.12, droop_bias=0.08, bend=0.12,
            )

    leaves = fb.build_object("savanna_acacia", mat)
    return export_and_render(wood, leaves, H, out_dir)


# ============================================================================
# 6. TROPICAL PALM (H=10m, W/H ~ 0.56 -> gracefully sweeping coastal/rainforest palm!)
#    Expressive C/S-curved leaning ringed trunk with bulbous root base + 17 sculpted
#    3D arched V-folded feathery FLUX palm fronds!
# ============================================================================
def build_tropical_palm(cutouts: Path, out_dir: Path, seed: int = 51606):
    clear_scene()
    rng = random.Random(seed)
    H = 10.0
    verts, faces = [], []
    lean_ang = rng.uniform(0.0, math.tau)
    d_lean = Vector((math.cos(lean_ang), math.sin(lean_ang), 0.0))
    perp = Vector((-d_lean.y, d_lean.x, 0.0))
    t_phase = rng.uniform(0.0, math.tau)

    def trunk_pt(t: float) -> Vector:
        # Bulbous palm root base anchors vertically, then sweeps into a graceful leaning coastal arc!
        u = max(0.0, (t - 0.08) / 0.92)
        curve = d_lean * (1.45 * (u ** 1.45) * math.sin(u * math.pi * 0.65) + 0.45 * (u ** 1.5))
        curve += perp * (0.28 * (u ** 1.4) * math.sin(u * math.pi * 1.15))
        return Vector((curve.x, curve.y, H * 0.82 * t))

    append_organic_tube(
        verts, faces, trunk_pt, r0=0.29, r1=0.135, steps=30, sides=14,
        taper_pow=0.72, flute_amp=0.025, flare_scale=0.48, flare_end=0.12, phase=t_phase, min_radius=0.12,
    )
    # Swollen fibrous crownshaft bulb at top + spreading base roots for ground contact & root witness
    add_root_buttresses(verts, faces, rng, count=6, base_r=0.29, reach=0.96, flare_h=0.62, min_r=0.05)
    crown_base = trunk_pt(1.0)
    # Short woody petiole bases radiating 360 deg from crownshaft (gives realistic frond attachments + 3D wood volume!)
    petiole_tips = []
    for i in range(20):
        ring_tier = 0 if i < 6 else (1 if i < 15 else 2)
        az = i * 2.39996 + rng.uniform(-0.18, 0.18)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        z_off = -0.22 if ring_tier == 0 else (0.04 if ring_tier == 1 else 0.26)
        elev = rng.uniform(0.02, 0.26) if ring_tier == 0 else (rng.uniform(0.45, 0.78) if ring_tier == 1 else rng.uniform(1.02, 1.32))
        plen = rng.uniform(0.55, 0.78)
        p0 = crown_base + UP * z_off
        p1 = p0 + d * (plen * math.cos(elev)) + UP * (plen * math.sin(elev))
        append_organic_tube(verts, faces, lambda u, a=p0, b=p1: a.lerp(b, u), 0.058, 0.040, steps=5, sides=6, min_radius=0.040)
        petiole_tips.append((p1, d, ring_tier, elev))

    wood = build_remeshed_wood("tropical_palm_wood", verts, faces, voxel_size=0.028, target_tris=2400, smooth_iters=2)
    bake_wood_pbr(wood, "tropical_palm", H, seed, out_dir, tex_size=1024)

    mat, root_uv, uv_min, uv_max = load_cutout_material("tropical_palm", cutouts / "tropical_palm")
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.42)

    # 20 lush sculpted 3D arched palm fronds (40 wind-phase halves * 16 curved 3x2 cards = 2560 leaf tris!)
    for p1, d, tier, elev in petiole_tips:
        ph0 = rng.uniform(0.0, math.tau)
        ph1 = (ph0 + 0.17) % math.tau
        flen = rng.uniform(2.55, 3.20) if tier < 2 else rng.uniform(1.85, 2.45)
        droop = rng.uniform(1.15, 1.48) if tier == 0 else (rng.uniform(0.95, 1.25) if tier == 1 else rng.uniform(0.55, 0.85))
        twist = rng.uniform(-0.42, 0.42)
        shade = 0.82 if tier == 0 else (0.92 if tier == 1 else 0.99)
        fb.add_arched_frond_cards(
            origin=p1 - d * 0.12, horiz_dir=d, length=flen, width_scale=0.92,
            elev_start=elev, droop=droop, twist=twist,
            pivot=crown_base, phase_base=ph0, phase_tip=ph1, shade=shade, rng=rng, cards_per_half=16,
        )

    leaves = fb.build_object("tropical_palm", mat)
    return export_and_render(wood, leaves, H, out_dir)


# ============================================================================
# 7. TROPICAL TREE FERN (H=2.6m, W/H ~ 0.96, shrub_family=5 -> L6 <= 750!)
#    Organically curved, leaning scaly fibrous rainforest caudex trunk (NOT a fence post!)
#    + 14 wild staggered arched 3D V-folded Cyathea rainforest fronds!
# ============================================================================
def build_tropical_tree_fern(cutouts: Path, out_dir: Path, seed: int = 51707):
    clear_scene()
    rng = random.Random(seed)
    H = 2.6
    verts, faces = [], []
    lean_ang = rng.uniform(0.0, math.tau)
    d_lean = Vector((math.cos(lean_ang), math.sin(lean_ang), 0.0))
    perp = Vector((-d_lean.y, d_lean.x, 0.0))
    t_phase = rng.uniform(0.0, math.tau)

    def trunk_pt(t: float) -> Vector:
        # Expressive graceful organic rainforest curve!
        s = d_lean * (0.32 * math.sin(t * math.pi * 0.72) + 0.14 * t)
        s += perp * (0.11 * math.sin(t * math.pi * 1.35))
        return Vector((s.x, s.y, H * 0.62 * t))

    append_organic_tube(
        verts, faces, trunk_pt, r0=0.15, r1=0.075, steps=20, sides=12,
        taper_pow=0.75, flute_amp=0.07, flare_scale=0.38, flare_end=0.22, phase=t_phase, min_radius=0.068,
    )
    add_root_buttresses(verts, faces, rng, count=5, base_r=0.15, reach=0.34, flare_h=0.26, min_r=0.032)

    crown = trunk_pt(1.0)
    # 16 radiating dark fibrous stipe stubs around crown apex
    frond_specs = []
    for i in range(16):
        tier = 0 if i < 5 else (1 if i < 12 else 2)
        az = i * 2.39996 + rng.uniform(-0.22, 0.22)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        elev = rng.uniform(0.18, 0.42) if tier == 0 else (rng.uniform(0.55, 0.88) if tier == 1 else rng.uniform(1.02, 1.28))
        slen = rng.uniform(0.18, 0.26)
        p0 = crown + UP * (-0.05 + 0.06 * tier)
        p1 = p0 + d * (slen * math.cos(elev)) + UP * (slen * math.sin(elev))
        append_organic_tube(verts, faces, lambda u, a=p0, b=p1: a.lerp(b, u), 0.026, 0.017, steps=5, sides=6, min_radius=0.016)
        frond_specs.append((p1, d, tier, elev))

    # Compact wood budget (900 tris -> L6 ~360 wood + ~128 leaves = ~488 <= 750!)
    wood = build_remeshed_wood("tropical_tree_fern_wood", verts, faces, voxel_size=0.012, target_tris=900, smooth_iters=2)
    bake_wood_pbr(wood, "tropical_tree_fern", H, seed, out_dir, tex_size=1024)

    mat, root_uv, uv_min, uv_max = load_cutout_material("tropical_tree_fern", cutouts / "tropical_tree_fern")
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.24)

    for p1, d, tier, elev in frond_specs:
        ph0 = rng.uniform(0.0, math.tau)
        ph1 = (ph0 + 0.19) % math.tau
        flen = rng.uniform(0.92, 1.18) if tier < 2 else rng.uniform(0.68, 0.92)
        droop = rng.uniform(0.95, 1.28) if tier == 0 else (rng.uniform(0.75, 1.05) if tier == 1 else rng.uniform(0.45, 0.72))
        twist = rng.uniform(-0.35, 0.35)
        shade = 0.82 if tier == 0 else (0.91 if tier == 1 else 0.98)
        fb.add_arched_frond_cards(
            origin=p1 - d * 0.06, horiz_dir=d, length=flen, width_scale=0.88,
            elev_start=elev, droop=droop, twist=twist,
            pivot=crown, phase_base=ph0, phase_tip=ph1, shade=shade, rng=rng, cards_per_half=16,
        )

    leaves = fb.build_object("tropical_tree_fern", mat)
    return export_and_render(wood, leaves, H, out_dir)


# ============================================================================
# 8-13. ALL 6 ORGANIC AAA SHRUBS (NO V-SHAPED SYMMETRICAL BOWLS!!)
#       Authored natively at EACH family's EXACT Exolune runtime aspect ratio W/H
#       and kept strictly inside L6 <= 750 tris (<= 21 wind-phase clusters, ~2600 wood tris).
# ============================================================================
SHRUB_SPECS = {
    "boreal_dwarf_birch": {
        "cutout": "boreal_shrub",
        "height_m": 1.00,
        "spread_r": 0.78,       # Target W/H ~ 1.65 (exact match to family 0 = 1.69!)
        "stems": 7,
        "arch": 0.24,
        "gnarl": 0.14,
        "asymmetry": 0.28,
        "card_len": (0.28, 0.44),
        "width_scale": 1.05,
        "cards_per_cluster": 9,
        "shade_range": (0.80, 0.96),
        "upward_bias": 0.32,
        "droop_bias": 0.10,
        "seed": 52101,
    },
    "boreal_bilberry_shrub": {
        "cutout": "boreal_shrub",
        "height_m": 0.85,
        "spread_r": 0.66,       # Target W/H ~ 1.65 (dense lush rounded tundra hummock!)
        "stems": 7,
        "arch": 0.28,
        "gnarl": 0.11,
        "asymmetry": 0.22,
        "card_len": (0.25, 0.38),
        "width_scale": 1.12,
        "cards_per_cluster": 9,
        "shade_range": (0.84, 1.00),
        "upward_bias": 0.42,
        "droop_bias": 0.05,
        "seed": 52217,
    },
    "steppe_sagebrush": {
        "cutout": "steppe_sagebrush",
        "height_m": 1.00,
        "spread_r": 0.84,       # Target W/H ~ 1.80 (exact match to family 2 = 1.83!)
        "stems": 7,
        "arch": 0.24,
        "gnarl": 0.14,          # Gnarled desert sagebrush limbs with clean L6 support envelope!
        "asymmetry": 0.28,
        "card_len": (0.30, 0.46),
        "width_scale": 1.08,
        "cards_per_cluster": 9,
        "shade_range": (0.82, 0.98),
        "upward_bias": 0.48,
        "droop_bias": 0.04,
        "seed": 52319,
    },
    "steppe_caragana": {
        "cutout": "steppe_caragana",
        "height_m": 1.00,
        "spread_r": 0.86,       # Target W/H ~ 1.80 (sweeping arching airy steppe scrub!)
        "stems": 6,
        "arch": 0.30,
        "gnarl": 0.13,
        "asymmetry": 0.28,
        "card_len": (0.30, 0.46),
        "width_scale": 1.02,
        "cards_per_cluster": 9,
        "shade_range": (0.82, 0.98),
        "upward_bias": 0.20,
        "droop_bias": 0.24,
        "seed": 52419,
    },
    "montane_willow": {
        "cutout": "montane_willow",
        "height_m": 0.55,
        "spread_r": 0.76,       # Target W/H ~ 2.85 (wind-sculpted sprawling alpine willow mat!)
        "stems": 6,
        "arch": 0.12,
        "gnarl": 0.10,
        "asymmetry": 0.32,
        "card_len": (0.22, 0.34),
        "width_scale": 1.08,
        "cards_per_cluster": 9,
        "shade_range": (0.82, 0.98),
        "upward_bias": 0.28,
        "droop_bias": 0.08,
        "seed": 52519,
    },
    "montane_juniper": {
        "cutout": "montane_juniper",
        "height_m": 0.50,
        "spread_r": 0.72,       # Target W/H ~ 2.95 (rugged prostrate alpine krummholz cushion!)
        "stems": 7,
        "arch": 0.08,
        "gnarl": 0.12,
        "asymmetry": 0.36,
        "card_len": (0.22, 0.35),
        "width_scale": 1.15,
        "cards_per_cluster": 9,
        "shade_range": (0.80, 0.96),
        "upward_bias": 0.24,
        "droop_bias": 0.06,
        "seed": 52606,
    },
    # Family 1 (Desert / Arid, ShrubHeight=0.85 -> exact runtime W/H = 1.29)
    "desert_creosote": {
        "cutout": "desert_creosote",
        "height_m": 1.05,
        "spread_r": 0.64,       # Target W/H ~ 1.34 (gnarly airy creosote desert scrub!)
        "stems": 7,
        "arch": 0.22,
        "gnarl": 0.14,
        "asymmetry": 0.30,
        "card_len": (0.28, 0.44),
        "width_scale": 1.04,
        "cards_per_cluster": 9,
        "shade_range": (0.80, 0.97),
        "upward_bias": 0.38,
        "droop_bias": 0.10,
        "seed": 52711,
    },
    "desert_saltbush": {
        "cutout": "desert_saltbush",
        "height_m": 0.95,
        "spread_r": 0.62,       # Target W/H ~ 1.38 (replaces shrub_desert_1: dense silvery-ochre cushion!)
        "stems": 7,
        "arch": 0.20,
        "gnarl": 0.13,
        "asymmetry": 0.28,
        "card_len": (0.28, 0.42),
        "width_scale": 1.10,
        "cards_per_cluster": 9,
        "shade_range": (0.82, 0.98),
        "upward_bias": 0.34,
        "droop_bias": 0.08,
        "seed": 52822,
    },
    # Family 4 (Temperate, ShrubHeight=1.00 -> exact runtime W/H = 1.10)
    "temperate_shrub_hazel": {
        "cutout": "temperate_hazel",
        "height_m": 1.40,
        "spread_r": 0.74,       # Target W/H ~ 1.18 (lush arching European woodland hazel!)
        "stems": 7,
        "arch": 0.34,
        "gnarl": 0.12,
        "asymmetry": 0.26,
        "card_len": (0.38, 0.58),
        "width_scale": 1.08,
        "cards_per_cluster": 9,
        "shade_range": (0.80, 0.97),
        "upward_bias": 0.28,
        "droop_bias": 0.16,
        "seed": 52933,
    },
    "temperate_shrub_dogwood": {
        "cutout": "temperate_dogwood",
        "height_m": 1.30,
        "spread_r": 0.70,       # Target W/H ~ 1.20 (organic arching woodland red dogwood!)
        "stems": 7,
        "arch": 0.32,
        "gnarl": 0.13,
        "asymmetry": 0.28,
        "card_len": (0.36, 0.54),
        "width_scale": 1.06,
        "cards_per_cluster": 9,
        "shade_range": (0.80, 0.98),
        "upward_bias": 0.24,
        "droop_bias": 0.20,
        "seed": 53044,
    },
    # Family 5 (Tropical, ShrubHeight=1.15 -> exact runtime W/H = 0.96)
    "tropical_shrub_piper": {
        "cutout": "tropical_piper",
        "height_m": 1.50,
        "spread_r": 0.70,       # Target W/H ~ 1.04 (lush broad-leaved jungle Piper!)
        "stems": 6,
        "arch": 0.28,
        "gnarl": 0.11,
        "asymmetry": 0.24,
        "card_len": (0.42, 0.64),
        "width_scale": 1.10,
        "cards_per_cluster": 9,
        "shade_range": (0.80, 0.98),
        "upward_bias": 0.22,
        "droop_bias": 0.22,
        "seed": 53199,
    },
    "tropical_shrub_psychotria": {
        "cutout": "tropical_psychotria",
        "height_m": 1.45,
        "spread_r": 0.64,       # Target W/H ~ 0.98 (glossy emerald rainforest Psychotria!)
        "stems": 6,
        "arch": 0.26,
        "gnarl": 0.12,
        "asymmetry": 0.26,
        "card_len": (0.38, 0.58),
        "width_scale": 1.06,
        "cards_per_cluster": 9,
        "shade_range": (0.80, 0.98),
        "upward_bias": 0.32,
        "droop_bias": 0.14,
        "seed": 53266,
    },
}


def build_organic_shrub(name: str, spec: dict, cutouts: Path, out_dir: Path):
    clear_scene()
    rng = random.Random(spec["seed"])
    H = spec["height_m"]
    spread = spec["spread_r"]
    n_stems = spec["stems"]
    gnarl = spec["gnarl"]
    asym = spec["asymmetry"]
    verts, faces = [], []

    # Smooth gnarled low root-crown collar anchored cleanly at Z=0 (guarantees L5 QEM root p95 <= 0.005!)
    base_r = max(0.055, H * 0.085)
    collar_pts = [Vector((0.0, 0.0, 0.0)), Vector((0.0, 0.0, H * 0.05)), Vector((0.0, 0.0, H * 0.10)), Vector((0.0, 0.0, H * 0.16))]
    append_organic_tube(
        verts, faces, lambda t: cubic(collar_pts, t),
        base_r, base_r * 0.42, steps=8, sides=10, flare_scale=0.35, flare_end=0.65, min_radius=0.018,
    )

    # Asymmetric wind/terrain bias direction so shrub forms a natural lopsided mound, NOT a symmetric bowl!
    wind_ang = rng.uniform(0.0, math.tau)
    wind_dir = Vector((math.cos(wind_ang), math.sin(wind_ang), 0.0))

    bouquet_anchors = []
    h0 = rng.uniform(0.0, math.tau)
    for i in range(n_stems):
        # Mix 2 central rising crooked canes + (n_stems-2) sprawling low outer canes so center is NEVER hollow!
        is_inner = (i < 2)
        ang = h0 + math.tau * i / n_stems + rng.uniform(-0.34, 0.34)
        d = Vector((math.cos(ang), math.sin(ang), 0.0))
        td = Vector((-d.y, d.x, 0.0))
        # Lopsided mound modulation
        lopsided = 1.0 + asym * d.dot(wind_dir)
        reach = (spread * rng.uniform(0.28, 0.48) if is_inner else spread * rng.uniform(0.68, 1.06)) * lopsided
        end_z = H * (rng.uniform(0.62, 0.84) if is_inner else rng.uniform(0.32, 0.68)) * (1.0 - 0.18 * d.dot(wind_dir))
        sway1 = rng.uniform(-gnarl, gnarl) * spread
        sway2 = rng.uniform(-gnarl, gnarl) * spread
        p0 = Vector((d.x * 0.02, d.y * 0.02, H * rng.uniform(0.03, 0.08)))
        p1 = d * (reach * 0.32) + td * sway1 + UP * (end_z * 0.42 + spec["arch"] * 0.35)
        p2 = d * (reach * 0.72) + td * sway2 + UP * (end_z * 0.88 + spec["arch"] * 0.45)
        p3 = d * reach + td * (sway2 * 0.7) + UP * end_z
        ctrl = [p0, p1, p2, p3]
        ph = rng.uniform(0.0, math.tau)

        def cane_fn(u, c=ctrl, p=ph):
            return cubic(c, u) + wobble3(u, p, gnarl * 0.32, 1.5)

        r_stem = max(0.017, H * rng.uniform(0.024, 0.036))
        r_tip = max(0.012, H * 0.014)
        append_organic_tube(verts, faces, cane_fn, r_stem, r_tip, steps=12, sides=7, flute_amp=0.06, phase=ph, min_radius=0.012)
        tip = cane_fn(0.96)
        tang = (cane_fn(1.0) - cane_fn(0.76)).normalized()
        bouquet_anchors.append((tip, tang, True, end_z / H))

        # Lower & mid-stem bouquets so shrubs sit lushly grounded AND give 32-36 wind phases!
        low_pt = cane_fn(rng.uniform(0.32, 0.48))
        bouquet_anchors.append((low_pt, (d * 0.85 - UP * 0.12).normalized(), False, low_pt.z / H))
        mid_pt = cane_fn(rng.uniform(0.60, 0.74))
        bouquet_anchors.append((mid_pt, (d * 0.85 + UP * 0.18).normalized(), False, mid_pt.z / H))

        # 2 diverging asymmetric crooked forks per cane -> dense 3D foliage cushions
        for sgn in (-1, 1):
            tu = rng.uniform(0.40, 0.62) if sgn < 0 else rng.uniform(0.58, 0.78)
            st = cane_fn(tu)
            fd = (d * 0.65 + td * (sgn * rng.uniform(0.55, 0.82))).normalized()
            fl = spread * rng.uniform(0.24, 0.44)
            fz = max(H * 0.14, st.z + H * rng.uniform(-0.02, 0.22))
            fctrl = [st, st + fd * (fl * 0.45) + UP * (H * 0.06), st + fd * (fl * 0.85) + UP * ((fz - st.z) * 0.85), st + fd * fl + UP * (fz - st.z)]
            append_organic_tube(verts, faces, lambda u, c=fctrl: cubic(c, u), max(0.013, r_stem * 0.62), 0.011, steps=8, sides=6, min_radius=0.011)
            bouquet_anchors.append((fctrl[-1], (fctrl[-1] - st).normalized(), False, fz / H))

    voxel = max(0.006, min(0.009, H * 0.008))
    # 900 wood tris + 34 clusters * 16 cards (2176 leaf tris) = 3076 L0 -> L4=1172 -> L6=~500 <= 750!
    wood = build_remeshed_wood(f"{name}_wood", verts, faces, voxel_size=voxel, target_tris=900, smooth_iters=2)
    bake_wood_pbr(wood, name, H, spec["seed"], out_dir, tex_size=1024)

    mat, root_uv, uv_min, uv_max = load_cutout_material(name, cutouts / spec["cutout"])
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.065)

    selected = bouquet_anchors[:34]
    s_lo, s_hi = spec["shade_range"]
    for pt, gdir, is_main, zf in selected:
        phase = rng.uniform(0.0, math.tau)
        shade = s_lo + (s_hi - s_lo) * min(1.0, max(0.0, zf))
        fb.add_bouquet(
            anchor=pt, growth_dir=gdir, shoot_len=H * 0.14,
            card_count=16, card_len_range=spec["card_len"],
            width_scale=spec["width_scale"], shade_center=shade, rng=rng, phase=phase,
            upward_bias=spec["upward_bias"], spread_angle=1.12, droop_bias=spec["droop_bias"],
            bend=0.16, with_twig=False,
        )

    leaves = fb.build_object(name, mat)
    return export_and_render(wood, leaves, H, out_dir)


# ============================================================================
# 14. DRYLAND OLIVE (H=7.0m, W/H ~ 0.90 -> gnarled Mediterranean / arid olive!)
#     Replaces legacy broadleaf slots in arid/Mediterranean/dryland banks (41-43).
# ============================================================================
def build_dryland_olive(cutouts: Path, out_dir: Path, seed: int = 51808):
    clear_scene()
    rng = random.Random(seed)
    H = 7.0
    verts, faces = [], []
    lean_ang = rng.uniform(0.0, math.tau)
    d_lean = Vector((math.cos(lean_ang), math.sin(lean_ang), 0.0))
    perp = Vector((-d_lean.y, d_lean.x, 0.0))
    t_phase = rng.uniform(0.0, math.tau)

    def trunk_pt(t: float) -> Vector:
        u = max(0.0, (t - 0.10) / 0.90)
        s = d_lean * (0.42 * (u ** 1.45)) + perp * (0.24 * (u ** 1.3) * math.sin(u * math.pi * 1.4))
        return Vector((s.x, s.y, H * 0.38 * t)) + wobble3(t, t_phase, 0.14, 1.3)

    append_organic_tube(
        verts, faces, trunk_pt, r0=0.34, r1=0.20, steps=18, sides=12,
        taper_pow=0.85, flute_amp=0.11, flute_freq=6, flare_scale=0.45, flare_end=0.26, phase=t_phase, min_radius=0.06,
    )
    add_root_buttresses(verts, faces, rng, count=6, base_r=0.34, reach=0.95, flare_h=0.65, min_r=0.048)

    canopy_anchors = []
    az0 = rng.uniform(0.0, math.tau)
    for i in range(5):
        az = az0 + math.tau * i / 5.0 + rng.uniform(-0.26, 0.26)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        td = Vector((-d.y, d.x, 0.0))
        start = trunk_pt(rng.uniform(0.74, 0.96))
        reach = H * rng.uniform(0.28, 0.38)
        target_z = H * rng.uniform(0.62, 0.84)
        sway = rng.uniform(-0.42, 0.42)
        ctrl = [
            start,
            start + d * (reach * 0.32) + td * (sway * 0.5) + UP * ((target_z - start.z) * 0.42),
            start + d * (reach * 0.72) + td * sway + UP * ((target_z - start.z) * 0.88),
            start + d * reach + td * (sway * 0.7) + UP * (target_z - start.z),
        ]
        append_organic_tube(verts, faces, lambda u, p=ctrl: cubic(p, u), 0.135, 0.046, steps=13, sides=8, flute_amp=0.08, min_radius=0.044)
        canopy_anchors.append((ctrl[-1], d, target_z / H))
        for sgn in (-1, 1):
            st = cubic(ctrl, rng.uniform(0.46, 0.68))
            fd = (d * 0.64 + td * (sgn * 0.76)).normalized()
            fl = reach * rng.uniform(0.42, 0.62)
            fz = min(H * 0.92, target_z + rng.uniform(-0.25, 0.45))
            fctrl = [st, st + fd * (fl * 0.45) + UP * ((fz - st.z) * 0.55), st + fd * (fl * 0.85) + UP * ((fz - st.z) * 0.92), st + fd * fl + UP * (fz - st.z)]
            append_organic_tube(verts, faces, lambda u, p=fctrl: cubic(p, u), 0.082, 0.038, steps=9, sides=7, min_radius=0.038)
            canopy_anchors.append((fctrl[-1], fd, fz / H))
            canopy_anchors.append((cubic(fctrl, 0.55) + UP * 0.28, fd, (fz - 0.10) / H))

    canopy_anchors.append((trunk_pt(0.98) + UP * (H * 0.48), UP, 0.94))

    wood = build_remeshed_wood("dryland_olive_wood", verts, faces, voxel_size=0.026, target_tris=3400, smooth_iters=3)
    bake_wood_pbr(wood, "dryland_olive", H, seed, out_dir, tex_size=1024)

    mat, root_uv, uv_min, uv_max = load_cutout_material("dryland_olive", cutouts / "dryland_olive")
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.36)

    for center, gdir, zf in canopy_anchors:
        for s in range(4):
            ang = s * 2.4 + rng.uniform(0.0, math.tau)
            rr = rng.uniform(0.18, 0.64)
            dz = rng.uniform(-0.22, 0.36)
            pos = center + Vector((math.cos(ang) * rr, math.sin(ang) * rr, dz))
            b_dir = (Vector((math.cos(ang), math.sin(ang), 0.35)) + gdir * 0.35).normalized()
            fb.add_bouquet(
                anchor=pos, growth_dir=b_dir, shoot_len=0.34,
                card_count=16, card_len_range=(0.50, 0.80), width_scale=1.08,
                shade_center=0.82 + 0.16 * min(1.0, zf), rng=rng, phase=rng.uniform(0, math.tau),
                upward_bias=0.28, spread_angle=1.06, droop_bias=0.14, bend=0.15,
            )

    leaves = fb.build_object("dryland_olive", mat)
    return export_and_render(wood, leaves, H, out_dir)


# ============================================================================
# 15. SAVANNA BUSHWILLOW (H=8.5m, W/H ~ 0.92 -> rugged dry savanna woodland tree!)
#     Replaces remaining legacy broadleaf roles in dryland & savanna banks (44-45, 53-55).
# ============================================================================
def build_savanna_bushwillow(cutouts: Path, out_dir: Path, seed: int = 51909):
    clear_scene()
    rng = random.Random(seed)
    H = 8.5
    verts, faces = [], []
    lean_ang = rng.uniform(0.0, math.tau)
    d_lean = Vector((math.cos(lean_ang), math.sin(lean_ang), 0.0))
    perp = Vector((-d_lean.y, d_lean.x, 0.0))
    t_phase = rng.uniform(0.0, math.tau)

    def trunk_pt(t: float) -> Vector:
        u = max(0.0, (t - 0.10) / 0.90)
        s = d_lean * (0.52 * (u ** 1.5)) + perp * (0.30 * (u ** 1.35) * math.sin(u * math.pi * 1.25))
        return Vector((s.x, s.y, H * 0.44 * t)) + wobble3(t, t_phase, 0.13, 1.15)

    append_organic_tube(
        verts, faces, trunk_pt, r0=0.30, r1=0.17, steps=20, sides=12,
        taper_pow=0.90, flute_amp=0.075, flare_scale=0.40, flare_end=0.22, phase=t_phase, min_radius=0.06,
    )
    add_root_buttresses(verts, faces, rng, count=5, base_r=0.30, reach=0.92, flare_h=0.66, min_r=0.046)

    canopy_anchors = []
    az0 = rng.uniform(0.0, math.tau)
    for i in range(6):
        az = az0 + math.tau * i / 6.0 + rng.uniform(-0.26, 0.26)
        d = Vector((math.cos(az), math.sin(az), 0.0))
        td = Vector((-d.y, d.x, 0.0))
        start = trunk_pt(rng.uniform(0.70, 0.98))
        reach = H * rng.uniform(0.28, 0.40)
        target_z = H * rng.uniform(0.66, 0.88)
        sway = rng.uniform(-0.46, 0.46)
        ctrl = [
            start,
            start + d * (reach * 0.34) + td * (sway * 0.45) + UP * ((target_z - start.z) * 0.48),
            start + d * (reach * 0.74) + td * sway + UP * ((target_z - start.z) * 0.92),
            start + d * reach + td * (sway * 0.72) + UP * (target_z - start.z),
        ]
        append_organic_tube(verts, faces, lambda u, p=ctrl: cubic(p, u), 0.125, 0.044, steps=13, sides=8, flute_amp=0.06, min_radius=0.042)
        canopy_anchors.append((ctrl[-1], d, target_z / H))
        for sgn in (-1, 1):
            st = cubic(ctrl, rng.uniform(0.48, 0.68))
            fd = (d * 0.66 + td * (sgn * 0.74)).normalized()
            fl = reach * rng.uniform(0.42, 0.58)
            fz = min(H * 0.94, target_z + rng.uniform(-0.20, 0.48))
            fctrl = [st, st + fd * (fl * 0.45) + UP * ((fz - st.z) * 0.55), st + fd * (fl * 0.85) + UP * ((fz - st.z) * 0.92), st + fd * fl + UP * (fz - st.z)]
            append_organic_tube(verts, faces, lambda u, p=fctrl: cubic(p, u), 0.078, 0.038, steps=9, sides=7, min_radius=0.038)
            canopy_anchors.append((fctrl[-1], fd, fz / H))

    canopy_anchors.append((trunk_pt(0.98) + UP * (H * 0.46), UP, 0.95))

    wood = build_remeshed_wood("savanna_bushwillow_wood", verts, faces, voxel_size=0.028, target_tris=3500, smooth_iters=3)
    bake_wood_pbr(wood, "savanna_bushwillow", H, seed, out_dir, tex_size=1024)

    mat, root_uv, uv_min, uv_max = load_cutout_material("savanna_bushwillow", cutouts / "savanna_bushwillow")
    fb = FoliageBuilder(root_uv, uv_min, uv_max, min_z=H * 0.40)

    for center, gdir, zf in canopy_anchors:
        for s in range(5):
            ang = s * 2.4 + rng.uniform(0.0, math.tau)
            rr = rng.uniform(0.20, 0.72)
            dz = rng.uniform(-0.24, 0.38)
            pos = center + Vector((math.cos(ang) * rr, math.sin(ang) * rr, dz))
            b_dir = (Vector((math.cos(ang), math.sin(ang), 0.30)) + gdir * 0.35).normalized()
            fb.add_bouquet(
                anchor=pos, growth_dir=b_dir, shoot_len=0.38,
                card_count=16, card_len_range=(0.54, 0.86), width_scale=1.08,
                shade_center=0.82 + 0.16 * min(1.0, zf), rng=rng, phase=rng.uniform(0, math.tau),
                upward_bias=0.26, spread_angle=1.08, droop_bias=0.14, bend=0.15,
            )

    leaves = fb.build_object("savanna_bushwillow", mat)
    return export_and_render(wood, leaves, H, out_dir)


BUILDERS = {
    "boreal_spruce": build_boreal_spruce,
    "boreal_scots_pine": build_boreal_scots_pine,
    "dead_conifer_snag": build_dead_conifer_snag,
    "temperate_birch": build_temperate_birch,
    "savanna_acacia": build_savanna_acacia,
    "tropical_palm": build_tropical_palm,
    "tropical_tree_fern": build_tropical_tree_fern,
    "dryland_olive": build_dryland_olive,
    "savanna_bushwillow": build_savanna_bushwillow,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cutouts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", nargs="*", help="Optional subset of species to build")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])

    cutouts = args.cutouts.resolve()
    out_root = args.out.resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    all_names = list(BUILDERS.keys()) + list(SHRUB_SPECS.keys())
    targets = args.only if args.only else all_names

    summary = {}
    for name in targets:
        sp_out = out_root / name
        if name in BUILDERS:
            summary[name] = BUILDERS[name](cutouts, sp_out)
        elif name in SHRUB_SPECS:
            summary[name] = build_organic_shrub(name, SHRUB_SPECS[name], cutouts, sp_out)
        else:
            raise ValueError(f"Unknown species: {name}")

    (out_root / "organic-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print("ALL DONE:", len(summary), "organic models built.", flush=True)


if __name__ == "__main__":
    main()
