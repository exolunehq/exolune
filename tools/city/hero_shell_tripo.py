"""AAA Tripo-guided architectural shell & CAD millwork generator for `shell_house`
("01 — Maison à coques habitées").

Architecture Layer (Layer 1 of 3):
  - Carves the Class-A hollow 2-storey monolithic shell directly from the 1.94M-poly
    Tripo H3.1 HD sculpture via Blender 5.2 OpenVDB SDF (safe inward offset + texture-
    guided exact window/door apertures).
  - Builds CAD-precision architectural millwork ONLY (conforming solar PV arrays,
    recessed dark-teal reveals, curtain walls with open walk-in terrace sliding bay,
    beveled cedar louvers, conformed slatted cedar porch vault + arched LED door,
    flush timber terrace deck, rainwater spout/waterfall/stone pond, travertine steps,
    buried hillside stone plinth, oak floors, circular recessed LED ceiling ring,
    curved open-riser oak/steel staircase with glass balustrade, built-in kitchen
    island with sink & faucet, and upper slatted oak headboard wall).
  - Contains ZERO primitive-box furniture! All furnishings, lamps, tableware, books,
    botanical plants, mossy boulders, and bicycle live in the shared AAA CC0 Prop Bank
    (`props.json`, instanced at near range by Exolune's City engine).

Outputs stay outside Git (e.g. G:/ExoluneAssets/maison-aaa-2026-12-06/tripo-arch-v01).
"""
import argparse
import hashlib
import json
import math
import struct
import sys
import zlib
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shell_joinery as fitted
import shell_finish
import roof_laminate
import surface_contacts

RAW_TRIPO_DEFAULT = Path(r'E:/ExoluneAssets/tripo-pilot-2026-11-10/h31-edit/tripo-out/house-h31-edit-a4cb17a1/model.glb')
SCANS_DEFAULT = Path(r'G:/ExoluneAssets/arch-scans')

FLOOR_GROUND_Z = 0.585
CEIL_GROUND_Z = 3.43
FLOOR_UPPER_Z = 3.845
SKIRT_BOTTOM_Z = -1.80
SHELL_WALL_M = 0.34
SDF_VOXEL_M = 0.042
SHELL_TRI_TARGET = 31000


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_png(path: Path, rgba_uint8: np.ndarray):
    h, w, c = rgba_uint8.shape
    assert c == 4
    raw = b''.join(b'\x00' + rgba_uint8[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')
    path.write_bytes(png)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_smooth_weighted(obj, sharp_deg=38.0):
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
    mod = obj.modifiers.new('WN', 'WEIGHTED_NORMAL')
    mod.keep_sharp = True
    bpy.ops.object.modifier_apply(modifier=mod.name)


def box_project_uv(obj, scale=0.5, layer_name='UVMap'):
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


def link_mesh(name, bm, mat, smooth=True, sharp_deg=40.0, uv_scale=0.5, tags=None, subsurf=0, auto_uv=True):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if isinstance(mat, (list, tuple)):
        for m in mat:
            mesh.materials.append(m)
    elif mat is not None:
        mesh.materials.append(mat)
    if subsurf > 0:
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new('Subsurf', 'SUBSURF')
        mod.levels = subsurf
        mod.render_levels = subsurf
        bpy.ops.object.modifier_apply(modifier=mod.name)
    if auto_uv:
        box_project_uv(obj, scale=uv_scale)
    if smooth:
        set_smooth_weighted(obj, sharp_deg=sharp_deg)
    else:
        for p in mesh.polygons:
            p.use_smooth = False
    if tags:
        for k, v in tags.items():
            obj[k] = v
    return obj


# ---------------------------------------------------------------------------
# PBR Materials (2K Poly Haven CC0 architectural scans)
# ---------------------------------------------------------------------------
def load_image(path: Path, colorspace='sRGB'):
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def make_pbr_material(name, city_mat, tint=(1, 1, 1), rough=0.5, metal=0.0,
                      scan_dir=None, scan_prefix=None, normal_strength=0.4,
                      tex_mix=1.0, emission=None, emission_strength=0.0, alpha=1.0, ior=1.52):
    mat = bpy.data.materials.new(name)
    mat['city_material'] = city_mat
    mat['city_scan'] = scan_prefix or ''
    mat['city_tint'] = [float(c) for c in tint]
    mat['city_rough'] = float(rough)
    mat['city_metal'] = float(metal)
    mat['city_normal_scale'] = float(normal_strength)
    mat['city_tex_mix'] = float(tex_mix)
    mat['city_emission'] = [float(c) for c in emission] if emission else [0.0, 0.0, 0.0]
    mat['city_emission_strength'] = float(emission_strength)

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    bsdf.inputs['Base Color'].default_value = (*tint, 1.0)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    bsdf.inputs['IOR'].default_value = ior
    if alpha < 0.99:
        bsdf.inputs['Alpha'].default_value = alpha
        if 'Transmission Weight' in bsdf.inputs:
            bsdf.inputs['Transmission Weight'].default_value = max(0.0, 1.0 - alpha)
    if emission is not None and emission_strength > 0:
        bsdf.inputs['Emission Color'].default_value = (*emission, 1.0)
        bsdf.inputs['Emission Strength'].default_value = emission_strength

    if scan_dir and scan_prefix and (scan_dir / scan_prefix).is_dir():
        folder = scan_dir / scan_prefix
        diff_c = list(folder.glob('*diff_2k.*')) + list(folder.glob('*col_2k.*'))
        nor_c = list(folder.glob('*nor_gl_2k.*'))
        rough_c = list(folder.glob('*rough_2k.*'))

        tc = nt.nodes.new('ShaderNodeTexCoord')
        mp = nt.nodes.new('ShaderNodeMapping')
        nt.links.new(tc.outputs['UV'], mp.inputs['Vector'])

        if diff_c:
            tex = nt.nodes.new('ShaderNodeTexImage')
            tex.image = load_image(diff_c[0], 'sRGB')
            nt.links.new(mp.outputs['Vector'], tex.inputs['Vector'])
            mul = nt.nodes.new('ShaderNodeMix')
            mul.data_type = 'RGBA'
            mul.blend_type = 'MULTIPLY'
            mul.inputs['Factor'].default_value = 1.0
            mul.inputs['B'].default_value = (*tint, 1.0)
            nt.links.new(tex.outputs['Color'], mul.inputs['A'])
            if tex_mix < 0.99:
                bl = nt.nodes.new('ShaderNodeMix')
                bl.data_type = 'RGBA'
                bl.blend_type = 'MIX'
                bl.inputs['Factor'].default_value = tex_mix
                bl.inputs['A'].default_value = (*tint, 1.0)
                nt.links.new(mul.outputs['Result'], bl.inputs['B'])
                nt.links.new(bl.outputs['Result'], bsdf.inputs['Base Color'])
            else:
                nt.links.new(mul.outputs['Result'], bsdf.inputs['Base Color'])

        if rough_c:
            tr = nt.nodes.new('ShaderNodeTexImage')
            tr.image = load_image(rough_c[0], 'Non-Color')
            nt.links.new(mp.outputs['Vector'], tr.inputs['Vector'])
            rm = nt.nodes.new('ShaderNodeMapRange')
            rm.inputs['To Min'].default_value = max(0.06, rough - 0.12)
            rm.inputs['To Max'].default_value = min(0.98, rough + 0.12)
            nt.links.new(tr.outputs['Color'], rm.inputs['Value'])
            nt.links.new(rm.outputs['Result'], bsdf.inputs['Roughness'])

        if nor_c and normal_strength > 0:
            tn = nt.nodes.new('ShaderNodeTexImage')
            tn.image = load_image(nor_c[0], 'Non-Color')
            nt.links.new(mp.outputs['Vector'], tn.inputs['Vector'])
            nm = nt.nodes.new('ShaderNodeNormalMap')
            nm.inputs['Strength'].default_value = normal_strength
            nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
            nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])

    mat.diffuse_color = (*tint, alpha)
    return mat


def build_materials(scans: Path):
    return {
        'shell': make_pbr_material(
            'ceramic', 'ceramic', tint=(0.94, 0.91, 0.86), rough=0.40, metal=0.0,
            scan_dir=scans, scan_prefix='white_plaster_02', normal_strength=0.032, tex_mix=0.08),
        'teal': make_pbr_material(
            'teal', 'teal', tint=(0.062, 0.215, 0.215), rough=0.42, metal=0.06,
            scan_dir=scans, scan_prefix='white_plaster_02', normal_strength=0.14, tex_mix=0.30),
        'deck': make_pbr_material(
            'timber', 'timber', tint=(0.94, 0.78, 0.58), rough=0.58, metal=0.0,
            scan_dir=scans, scan_prefix='plank_flooring_04', normal_strength=0.45, tex_mix=0.84),
        'cedar': make_pbr_material(
            'slatted_timber', 'slatted_timber', tint=(0.90, 0.67, 0.43), rough=0.48, metal=0.0,
            scan_dir=scans, scan_prefix='fine_grained_wood', normal_strength=0.35, tex_mix=0.80),
        'oak': make_pbr_material(
            'oak_wood', 'timber', tint=(0.86, 0.68, 0.48), rough=0.44, metal=0.0,
            scan_dir=scans, scan_prefix='oak_veneer_01', normal_strength=0.28, tex_mix=0.65),
        'frame': make_pbr_material(
            'bronze', 'bronze', tint=(0.075, 0.085, 0.090), rough=0.28, metal=0.92,
            scan_dir=scans, scan_prefix='metal_plate_02', normal_strength=0.09, tex_mix=0.45),
        'steel': make_pbr_material(
            'satin_metal', 'satin_metal', tint=(0.76, 0.78, 0.79), rough=0.22, metal=0.96,
            scan_dir=scans, scan_prefix='metal_plate_02', normal_strength=0.06, tex_mix=0.35),
        'stone': make_pbr_material(
            'stone', 'stone', tint=(0.79, 0.76, 0.70), rough=0.72, metal=0.0,
            scan_dir=scans, scan_prefix='smooth_concrete_floor', normal_strength=0.32, tex_mix=0.50),
        'dark_stone': make_pbr_material(
            'dark_stone', 'stone', tint=(0.24, 0.25, 0.24), rough=0.68, metal=0.0,
            scan_dir=scans, scan_prefix='smooth_concrete_floor', normal_strength=0.46, tex_mix=0.68),
        'counter': make_pbr_material(
            'stone_counter', 'stone', tint=(0.88, 0.86, 0.82), rough=0.24, metal=0.0,
            scan_dir=scans, scan_prefix='smooth_concrete_floor', normal_strength=0.10, tex_mix=0.25),
        'cooktop': make_pbr_material(
            'cooktop_glass', 'bronze', tint=(0.03, 0.035, 0.04), rough=0.08, metal=0.10),
        'solar': make_pbr_material(
            'solar', 'solar', tint=(0.014, 0.060, 0.152), rough=0.20, metal=0.35),
        'glass': make_pbr_material(
            'arch_glass', 'arch_glass', tint=(0.78, 0.90, 0.89), rough=0.025, metal=0.0,
            alpha=0.16, ior=1.52),
        'water': make_pbr_material(
            'arch_water', 'arch_water', tint=(0.10, 0.36, 0.38), rough=0.02, metal=0.0,
            alpha=0.56, ior=1.333),
        'led': make_pbr_material(
            'light', 'light', tint=(1.0, 0.84, 0.56), rough=0.22, metal=0.0,
            emission=(1.0, 0.66, 0.28), emission_strength=9.5),
        'linen': make_pbr_material(
            'linen', 'linen', tint=(0.90, 0.86, 0.80), rough=0.88, metal=0.0,
            scan_dir=scans, scan_prefix='rough_linen', normal_strength=0.38, tex_mix=0.55),
    }


# ---------------------------------------------------------------------------
# Stage 1: Import & Segment Tripo H3.1 HD Sculpture -> Safe-Inner OpenVDB Shell
# ---------------------------------------------------------------------------
def import_normalized_tripo(path: Path):
    bpy.ops.import_scene.gltf(filepath=str(path))
    objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = 'Tripo_HD_Raw'
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    mesh = obj.data
    verts = np.empty((len(mesh.vertices), 3), dtype='f4')
    mesh.vertices.foreach_get('co', verts.ravel())
    R = np.array(Matrix.Rotation(math.radians(-135.0), 4, 'Z').to_3x3(), dtype='f4')
    vr = verts @ R.T
    lo, hi = vr.min(0), vr.max(0)
    vr *= 8.10 / float(hi[2] - lo[2])
    lo, hi = vr.min(0), vr.max(0)
    vr[:, 0] -= 0.5 * (lo[0] + hi[0])
    vr[:, 1] -= 0.5 * (lo[1] + hi[1])
    vr[:, 2] -= lo[2]
    mesh.vertices.foreach_set('co', vr.ravel())
    mesh.update()
    return obj


def sample_tripo_face_colors(obj):
    mesh = obj.data
    npoly = len(mesh.polygons)
    centers = np.empty((npoly, 3), dtype='f4')
    normals = np.empty((npoly, 3), dtype='f4')
    mesh.polygons.foreach_get('center', centers.ravel())
    mesh.polygons.foreach_get('normal', normals.ravel())

    img = None
    for mat in mesh.materials:
        if mat and mat.node_tree:
            for node in mat.node_tree.nodes:
                if node.type == 'TEX_IMAGE' and node.image:
                    for out in node.outputs:
                        for lk in out.links:
                            if 'Base Color' in lk.to_socket.name:
                                img = node.image
                                break
                    if img is None:
                        img = node.image
    if img is None:
        raise RuntimeError('No base color image found on Tripo sculpture')
    w, h = img.size
    pix = np.empty(w * h * 4, dtype='f4')
    img.pixels.foreach_get(pix)
    pix = pix.reshape((h, w, 4))[:, :, :3]

    uv_layer = mesh.uv_layers.active.data
    loop_starts = np.empty(npoly, dtype='i4')
    mesh.polygons.foreach_get('loop_start', loop_starts)
    all_uv = np.empty((len(uv_layer), 2), dtype='f4')
    uv_layer.foreach_get('uv', all_uv.ravel())
    poly_uv = all_uv[loop_starts]
    ux = np.clip((poly_uv[:, 0] % 1.0) * (w - 1), 0, w - 1).astype('i4')
    uy = np.clip((poly_uv[:, 1] % 1.0) * (h - 1), 0, h - 1).astype('i4')
    rgb = pix[uy, ux]
    return centers, normals, rgb


def make_box_cutter(name, pmin, pmax, yaw_deg=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    cx, cy, cz = 0.5 * (pmin[0] + pmax[0]), 0.5 * (pmin[1] + pmax[1]), 0.5 * (pmin[2] + pmax[2])
    sx, sy, sz = pmax[0] - pmin[0], pmax[1] - pmin[1], pmax[2] - pmin[2]
    M = Matrix.Translation((cx, cy, cz)) @ Matrix.Rotation(math.radians(yaw_deg), 4, 'Z') @ Matrix.Diagonal((sx, sy, sz, 1))
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(name)
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(name, m)
    bpy.context.collection.objects.link(o)
    return o


def make_ellipsoid_cutter(name, center, radii, yaw_deg=0.0, segs=32, rings=16):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    M = Matrix.Translation(center) @ Matrix.Rotation(math.radians(yaw_deg), 4, 'Z') @ Matrix.Diagonal((*radii, 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(name)
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(name, m)
    bpy.context.collection.objects.link(o)
    return o


def make_oval_cutter(name, center, rx, rz, depth_y, yaw_deg=0.0, super_p=0.65, flat_bottom=None, segs=48):
    bm = bmesh.new()
    rings = []
    for y_loc in (-depth_y * 0.5, depth_y * 0.5):
        ring = []
        for k in range(segs):
            a = math.tau * k / segs
            ca, sa = math.cos(a), math.sin(a)
            x = rx * (abs(ca) ** super_p) * (1.0 if ca >= 0 else -1.0)
            z = rz * (abs(sa) ** super_p) * (1.0 if sa >= 0 else -1.0)
            if flat_bottom is not None and z < flat_bottom:
                z = flat_bottom
            ring.append(bm.verts.new((x, y_loc, z)))
        rings.append(ring)
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((rings[0][k], rings[0][kn], rings[1][kn], rings[1][k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[1])
    M = Matrix.Translation(center) @ Matrix.Rotation(math.radians(yaw_deg), 4, 'Z')
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(name)
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(name, m)
    bpy.context.collection.objects.link(o)
    return o


def make_profile_prism_from_points(name, pts, axis_u, axis_n, out_ext=0.14, in_ext=0.65,
                                   nbins=28, shrink_u=0.12, shrink_z=0.08, flat_z_min=None,
                                   smooth_passes=4, pinch_ends=True, roof_bvh=None, roof_clearance=0.40):
    u_vec = Vector((axis_u[0], axis_u[1], 0.0)).normalized()
    n_vec = Vector((axis_n[0], axis_n[1], 0.0)).normalized()
    n_vec = (n_vec - u_vec * n_vec.dot(u_vec)).normalized()

    U = pts @ np.array(u_vec, dtype='f4')
    N = pts @ np.array(n_vec, dtype='f4')
    Z = pts[:, 2]

    u0, u1 = float(np.percentile(U, 1.5)) + shrink_u, float(np.percentile(U, 98.5)) - shrink_u
    edges = np.linspace(u0, u1, nbins + 1)
    us, zlo, zhi, n_med, n_out_arr, n_in_arr = [], [], [], [], [], []
    for i in range(nbins):
        m = (U >= edges[i]) & (U <= edges[i + 1])
        if np.count_nonzero(m) < 12:
            continue
        uc = 0.5 * (edges[i] + edges[i + 1])
        zl = float(np.percentile(Z[m], 5.0)) + shrink_z
        zh = float(np.percentile(Z[m], 95.0)) - shrink_z
        if flat_z_min is not None:
            zl = flat_z_min
        n_m = float(np.median(N[m]))
        n_o = float(np.percentile(N[m], 92.0)) + out_ext
        n_i = float(np.percentile(N[m], 12.0)) - in_ext
        # Keep the pocket below the roof at each depth.
        if roof_bvh is not None:
            for n_test in (n_o, n_m, n_i, 0.5 * (n_m + n_i)):
                pt_xy = u_vec * uc + n_vec * n_test
                hit, _, _, _ = roof_bvh.ray_cast(Vector((pt_xy.x, pt_xy.y, 11.0)), Vector((0.0, 0.0, -1.0)), 12.0)
                if hit is not None and hit.z > 4.5:
                    zh = min(zh, hit.z - roof_clearance)
        if zh - zl < 0.16:
            continue
        us.append(uc)
        zlo.append(zl)
        zhi.append(zh)
        n_med.append(n_m)
        n_out_arr.append(n_o)
        n_in_arr.append(n_i)

    us = np.array(us)
    zlo = np.array(zlo)
    zhi = np.array(zhi)
    n_med = np.array(n_med)
    n_out_arr = np.array(n_out_arr)
    n_in_arr = np.array(n_in_arr)

    for _ in range(smooth_passes):
        for arr in (zlo, zhi, n_med, n_out_arr, n_in_arr):
            tmp = arr.copy()
            tmp[1:-1] = 0.25 * arr[:-2] + 0.5 * arr[1:-1] + 0.25 * arr[2:]
            arr[:] = tmp

    if flat_z_min is not None:
        zlo[:] = flat_z_min
    elif pinch_ends and len(us) >= 8:
        # Even sharp ends must leave room for both the seal and continuous bezel.
        # Smooth organic almond rounding over the outer 15% of each end (never sharp jagged kinks!)
        nu_s = len(us)
        for i in range(nu_s):
            t_end = min(i, nu_s - 1 - i) / max(1.0, nu_s * 0.16)
            if t_end < 1.0:
                env = math.sin(0.5 * math.pi * max(0.18, t_end))
                mid = 0.5 * (zlo[i] + zhi[i])
                half = max(0.102, 0.5 * (zhi[i] - zlo[i]) * env)
                zlo[i], zhi[i] = mid - half, mid + half

    # Trim stray generated sun-fins outside the curtain pocket. The housing
    # overlaps the relieved opening on both sides, down to the tapered tips.
    relief = .061 if pinch_ends else 0.
    if pinch_ends:
        n_out_arr += .49
        for arr in (zlo, zhi):
            for _ in range(3):
                arr[1:-1] = .25*arr[:-2]+.5*arr[1:-1]+.25*arr[2:]
    bm = bmesh.new()
    fl, fh, bl, bh = [], [], [], []
    for i in range(len(us)):
        bf = u_vec * us[i] + n_vec * n_out_arr[i]
        bb = u_vec * us[i] + n_vec * n_in_arr[i]
        fl.append(bm.verts.new((bf.x, bf.y, zlo[i]-relief)))
        fh.append(bm.verts.new((bf.x, bf.y, zhi[i]+relief)))
        bl.append(bm.verts.new((bb.x, bb.y, zlo[i]-relief)))
        bh.append(bm.verts.new((bb.x, bb.y, zhi[i]+relief)))
    for i in range(len(us) - 1):
        bm.faces.new((fl[i], fl[i + 1], fh[i + 1], fh[i]))
        bm.faces.new((bh[i], bh[i + 1], bl[i + 1], bl[i]))
        bm.faces.new((fh[i], fh[i + 1], bh[i + 1], bh[i]))
        bm.faces.new((bl[i], bl[i + 1], fl[i + 1], fl[i]))
    bm.faces.new((bl[0], fl[0], fh[0], bh[0]))
    bm.faces.new((fl[-1], bl[-1], bh[-1], fh[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(name)
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(name, m)
    bpy.context.collection.objects.link(o)

    curve = {
        'u_vec': u_vec, 'n_vec': n_vec,
        'u': us, 'zlo': zlo, 'zhi': zhi, 'n_glass': n_med,
    }
    return o, curve


def build_tripo_hollow_shell(tripo_path: Path, mats):
    """Carve the exact Tripo H3.1 sculpture into a spotless hollow 2-storey shell + return extracted feature clouds."""
    tripo = import_normalized_tripo(tripo_path)
    centers, normals, rgb = sample_tripo_face_colors(tripo)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    is_teal = (g > r + 0.03) & (b > r + 0.03) & (lum < 0.45) & (lum > 0.04)
    is_wood = (r > b + 0.11) & (r > 0.22) & (g > 0.12) & (lum < 0.70)
    is_blue = (b > r + 0.12) & (b > g + 0.04) & (normals[:, 2] > 0.30)

    # Save feature point clouds BEFORE deleting Tripo_HD_Raw!
    features = {
        'pv_lower': centers[is_blue & (centers[:, 2] > 2.2) & (centers[:, 2] < 4.55) & (centers[:, 0] < 0.4)],
        'pv_upper': centers[is_blue & (centers[:, 2] > 4.6) & (centers[:, 0] > -1.5)],
        'deck_wood': centers[is_wood & (centers[:, 2] > 0.46) & (centers[:, 2] < 0.70) & (normals[:, 2] > 0.75) & (centers[:, 1] < 0.6)],
        'porch_wood': centers[is_wood & (centers[:, 0] > 0.8) & (centers[:, 0] < 5.6) & (centers[:, 2] > 2.45) & (centers[:, 2] < 3.85) & (normals[:, 2] < -0.25)],
        'spout_pts': centers[is_teal & (centers[:, 2] < 0.68) & (centers[:, 0] < -2.5) & (centers[:, 1] < -3.0)],
    }
    for k, arr in features.items():
        if len(arr):
            print(f'  Feature [{k}]: {len(arr)} pts, lo={np.round(arr.min(0),2).tolist()} hi={np.round(arr.max(0),2).tolist()}', flush=True)

    # Protect the occupied floor over the entrance by adjusting the exposed
    # underside of the scan under the future lining. Preserve the roof outline.
    fitted.level_portal_soffit(tripo.data)
    tripo_bvh = BVHTree.FromObject(tripo, bpy.context.evaluated_depsgraph_get())

    # Roof-clamped openings follow the material boundaries of the parent.
    m_lo_front = is_teal & (centers[:, 2] > 0.62) & (centers[:, 2] < 3.40) & (centers[:, 0] > -7.8) & (centers[:, 0] < 1.05) & (centers[:, 1] < 0.7) & (normals[:, 1] < -0.35)
    c_lower_front, curv_lo = make_profile_prism_from_points(
        'Cut_LowerFront', centers[m_lo_front],
        axis_u=(math.cos(math.radians(16.5)), math.sin(math.radians(16.5)), 0),
        axis_n=(math.sin(math.radians(16.5)), -math.cos(math.radians(16.5)), 0),
        out_ext=0.18, in_ext=1.55, nbins=32, shrink_u=0.14, shrink_z=0.08, flat_z_min=FLOOR_GROUND_Z, smooth_passes=4, pinch_ends=False)

    m_eye_front = (is_teal | is_wood) & (centers[:, 2] > 4.05) & (centers[:, 2] < 6.45) & (centers[:, 0] > -0.6) & (centers[:, 0] < 7.00) & (centers[:, 1] < -2.2) & (normals[:, 1] < -0.38) & (normals[:, 0] < 0.42)
    c_eye_front, curv_ef = make_profile_prism_from_points(
        'Cut_EyeFront', centers[m_eye_front],
        axis_u=(math.cos(math.radians(-22.0)), math.sin(math.radians(-22.0)), 0),
        axis_n=(-math.sin(math.radians(-22.0)), -math.cos(math.radians(-22.0)), 0),
        out_ext=0.38, in_ext=0.91, nbins=28, shrink_u=0.15, shrink_z=0.12, smooth_passes=5, pinch_ends=True,
        roof_bvh=tripo_bvh, roof_clearance=0.50)

    m_eye_right = (is_teal | is_wood) & (centers[:, 2] > 4.05) & (centers[:, 2] < 6.45) & (centers[:, 0] > 4.5) & (centers[:, 1] > -3.5) & (centers[:, 1] < 2.1) & (normals[:, 0] > 0.38)
    c_eye_right, curv_er = make_profile_prism_from_points(
        'Cut_EyeRight', centers[m_eye_right],
        axis_u=(0.32, 0.95, 0),
        axis_n=(0.95, -0.32, 0),
        out_ext=0.38, in_ext=0.91, nbins=24, shrink_u=0.10, shrink_z=0.12, smooth_passes=5, pinch_ends=True,
        roof_bvh=tripo_bvh, roof_clearance=0.50)

    c_entry = fitted.cut_door()
    c_steps = fitted.cut_steps()
    c_rill = fitted.cut_rill(features)
    c_rear_win = make_oval_cutter('Cut_RearWin', center=(-1.85, 6.45, 2.00), rx=2.45, rz=0.98, depth_y=2.8, yaw_deg=4.0, super_p=0.65, flat_bottom=0.88 - 2.00)
    c_ground = make_box_cutter('Cut_Ground', (-12, -10, -3.0), (12, 10, 0.03))

    # Heal valley shadow crease cleanly before hollowing
    heal_valley = make_ellipsoid_cutter('Heal_Valley', center=(-1.05, -2.00, 3.56), radii=(2.70, 1.35, 0.34), yaw_deg=-20.0)

    heal_soffit = make_ellipsoid_cutter('Heal_Soffit', center=(1.03, -1.58, 3.59), radii=(1.81, 1.65, 0.368))

    # Continuous bedding beneath the original roof-garden pinch.
    heal_bed = fitted.valley_bed()
    r_ground = make_box_cutter('Room_Ground', (-9.5, -5.0, FLOOR_GROUND_Z), (4.4, 7.5, CEIL_GROUND_Z))
    r_upper = make_box_cutter('Room_Upper', (-3.0, -7.2, FLOOR_UPPER_Z), (8.8, 5.5, 7.85))
    r_stair = fitted.cut_well()
    # The portal interrupts the depth of the intermediate slab. Allow a thinner
    # floor build-up here, still inside the closed offset of the source surface.
    r_slab = make_box_cutter('Room_Deck', (.82, -4.65, FLOOR_UPPER_Z), (5.0, 0.35, 4.65))

    host_mesh = bpy.data.meshes.new('_Host')
    host = bpy.data.objects.new('_Host', host_mesh)
    bpy.context.collection.objects.link(host)
    mod = host.modifiers.new('SDFShell', 'NODES')
    ng = bpy.data.node_groups.new('TripoSafeSDF', 'GeometryNodeTree')
    mod.node_group = ng
    ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')

    def obj_to_sdf(obj, vox=SDF_VOXEL_M):
        oi = ng.nodes.new('GeometryNodeObjectInfo')
        oi.inputs['Object'].default_value = obj
        oi.transform_space = 'RELATIVE'
        m2s = ng.nodes.new('GeometryNodeMeshToSDFGrid')
        m2s.inputs['Voxel Size'].default_value = vox
        m2s.inputs['Band Width'].default_value = 3
        ng.links.new(oi.outputs['Geometry'], m2s.inputs['Mesh'])
        return m2s.outputs['SDF Grid']

    def sdf_bool(op, g1, g2_list):
        n = ng.nodes.new('GeometryNodeSDFGridBoolean')
        n.operation = op
        if op in ('UNION', 'INTERSECT'):
            ng.links.new(g1, n.inputs[1])
            for g in (g2_list if isinstance(g2_list, list) else [g2_list]):
                ng.links.new(g, n.inputs[1])
        else:
            ng.links.new(g1, n.inputs[0])
            for g in (g2_list if isinstance(g2_list, list) else [g2_list]):
                ng.links.new(g, n.inputs[1])
        return n.outputs['Grid']

    def sdf_mean_curv(g, iters):
        n = ng.nodes.new('GeometryNodeSDFGridMeanCurvature')
        n.inputs['Iterations'].default_value = iters
        ng.links.new(g, n.inputs['Grid'])
        return n.outputs['Grid']

    def sdf_fillet(g, iters):
        n = ng.nodes.new('GeometryNodeSDFGridFillet')
        n.inputs['Iterations'].default_value = iters
        ng.links.new(g, n.inputs['Grid'])
        return n.outputs['Grid']

    def sdf_offset(g, dist):
        n = ng.nodes.new('GeometryNodeSDFGridOffset')
        n.inputs['Distance'].default_value = dist
        ng.links.new(g, n.inputs['Grid'])
        return n.outputs['Grid']

    outer = sdf_bool('UNION', obj_to_sdf(tripo), [obj_to_sdf(heal_valley), obj_to_sdf(heal_soffit), obj_to_sdf(heal_bed)])
    outer = sdf_mean_curv(outer, 4)

    safe_inner = sdf_offset(outer, -SHELL_WALL_M)
    room_union = sdf_bool('UNION', obj_to_sdf(r_ground), [obj_to_sdf(r_upper), obj_to_sdf(r_stair)])
    interior_void = sdf_bool('INTERSECT', safe_inner, room_union)

    slab_void = sdf_bool('INTERSECT', sdf_offset(outer, -0.145), obj_to_sdf(r_slab))
    interior_void = sdf_bool('UNION', interior_void, slab_void)
    hollow = sdf_bool('DIFFERENCE', outer, interior_void)
    result = sdf_bool('DIFFERENCE', hollow, [obj_to_sdf(p) for p in [c_rill, c_steps, c_ground, c_lower_front, c_eye_front, c_eye_right, c_entry, c_rear_win]])
    result = sdf_fillet(result, 2)
    result = sdf_mean_curv(result, 1)

    g2m = ng.nodes.new('GeometryNodeGridToMesh')
    g2m.inputs['Threshold'].default_value = 0.0
    g2m.inputs['Adaptivity'].default_value = 0.030
    ng.links.new(result, g2m.inputs['Grid'])

    out_node = ng.nodes.new('NodeGroupOutput')
    ng.links.new(g2m.outputs['Mesh'], out_node.inputs['Geometry'])

    deps = bpy.context.evaluated_depsgraph_get()
    final_mesh = bpy.data.meshes.new_from_object(host.evaluated_get(deps))
    final_mesh.name = 'Tripo_Carved_Shell_Mesh'
    shell_obj = bpy.data.objects.new('Tripo_Carved_Shell', final_mesh)
    bpy.context.collection.objects.link(shell_obj)

    for o in [host, tripo, heal_valley, heal_soffit, heal_bed, r_slab, c_rill, c_steps, r_ground, r_upper, r_stair, c_ground, c_lower_front, c_eye_front, c_eye_right, c_entry, c_rear_win]:
        bpy.data.objects.remove(o, do_unlink=True)

    # Keep only largest connected shell component
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    bm.verts.ensure_lookup_table()
    visited = set()
    comps = []
    for v in bm.verts:
        if v.index in visited:
            continue
        stack, comp = [v], []
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    stack.append(ov)
        comps.append(comp)
    if len(comps) > 1:
        comps.sort(key=len, reverse=True)
        bmesh.ops.delete(bm, geom=[v for c in comps[1:] for v in c], context='VERTS')
        bm.to_mesh(shell_obj.data)
    bm.free()

    shell_obj.data.calc_loop_triangles()
    cur = len(shell_obj.data.loop_triangles)
    if cur > SHELL_TRI_TARGET:
        bpy.ops.object.select_all(action='DESELECT')
        shell_obj.select_set(True)
        bpy.context.view_layer.objects.active = shell_obj
        dec = shell_obj.modifiers.new('Dec', 'DECIMATE')
        dec.ratio = SHELL_TRI_TARGET / cur
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    fitted.finish_slab(shell_obj.data)
    fitted.fair_scan(shell_obj.data, {'eye_front': curv_ef, 'eye_right': curv_er, 'lower_front': curv_lo})
    shell_obj.data.materials.clear()
    shell_obj.data.materials.append(mats['shell'])
    box_project_uv(shell_obj, scale=0.35)
    for p in shell_obj.data.polygons:
        p.use_smooth = True
    bpy.context.view_layer.objects.active = shell_obj
    finish = shell_finish.fair_skin(shell_obj.data)
    print('Skin fairing:', finish, flush=True)
    features['finish'] = finish
    shell_obj.data.calc_loop_triangles()
    print(f'Class-A Tripo shell: {len(shell_obj.data.loop_triangles)} tris', flush=True)

    apertures = {'lower_front': curv_lo, 'eye_front': curv_ef, 'eye_right': curv_er}
    return shell_obj, apertures, features


# ---------------------------------------------------------------------------
# Stage 2 is the shared roof_laminate fitting and reduction contract.
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Stage 3: Precision Curtain Walls, Dark-Teal Reveals, Cedar Louvers & Porch Vault
# ---------------------------------------------------------------------------
def add_beam(bm, p0, p1, half_w, half_d, up=Vector((0, 0, 1))):
    p0, p1 = Vector(p0), Vector(p1)
    axis = p1 - p0
    if axis.length < 1e-4:
        return
    t = axis.normalized()
    u = up if abs(t.dot(up)) < 0.92 else Vector((1, 0, 0))
    s1 = t.cross(u).normalized() * half_w
    s2 = s1.cross(t).normalized() * half_d
    r0 = [bm.verts.new(p0 + a * s1 + b * s2) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    r1 = [bm.verts.new(p1 + a * s1 + b * s2) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for k in range(4):
        kn = (k + 1) % 4
        bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(list(reversed(r0)))
    bm.faces.new(r1)


def build_exterior_kit_and_glazing(shell_obj, apertures, features, mats):
    bm_teal = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_cedar = bmesh.new()
    bm_led = bmesh.new()
    bm_steel = bmesh.new()

    bm_vault, bm_door = bmesh.new(), bmesh.new()
    kit = bm_frame, bm_teal, bm_glass, bm_cedar, bm_steel
    fitted.curtain(apertures['lower_front'], 7, *kit, opened=(3, 4))
    fitted.curtain(apertures['eye_front'], 6, *kit, shade=(.56, .91, 7), recess=.205)
    fitted.curtain(apertures['eye_right'], 5, *kit, shade=(.10, .48, 6), recess=.205)
    fitted.rear_window(bm_frame, bm_teal, bm_glass, add_beam, shell_obj)
    fitted.door(bm_door, bm_frame, bm_teal, bm_steel, bm_led, add_beam)
    fitted.soffit(shell_obj, bm_vault, bm_frame, bm_led)

    for bm in (bm_teal, bm_frame, bm_glass, bm_cedar, bm_led, bm_steel, bm_door):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # The exposed side of this continuous sheet faces the open arch.
    bm_vault.normal_update()
    for f in bm_vault.faces:
        p = f.calc_center_median()
        if f.normal.dot(Vector((3.42, p.y, 1.80)) - p) < 0:
            f.normal_flip()

    return [
        link_mesh('teal_reveals', bm_teal, mats['teal'], smooth=True, sharp_deg=42.0, uv_scale=0.5),
        link_mesh('glazing_frames', bm_frame, mats['frame'], smooth=False, uv_scale=1.0),
        link_mesh('architectural_glass', bm_glass, mats['glass'], smooth=False, uv_scale=0.5),
        link_mesh('cedar_louvers', bm_cedar, mats['cedar'], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        link_mesh('porch_cedar_vault', bm_vault, mats['cedar'], smooth=True, sharp_deg=55.0, uv_scale=0.55),
        link_mesh('entry_door_leaf', bm_door, mats['cedar'], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        link_mesh('arch_led_coves', bm_led, mats['led'], smooth=False, uv_scale=1.0),
        link_mesh('arch_steel_hardware', bm_steel, mats['steel'], smooth=True, sharp_deg=35.0, uv_scale=1.0),
    ]


# ---------------------------------------------------------------------------
# Stage 4: Timber Terrace Deck, Rainwater Waterfall & Pond, Steps, & Buried Plinth
# ---------------------------------------------------------------------------
def build_terrace_pond_and_foundation(shell_obj, features, mats):
    bvh = BVHTree.FromObject(shell_obj, bpy.context.evaluated_depsgraph_get())
    objs = []

    # 1. Flush wide-plank curved timber terrace deck (strictly left semicircular terrace, NEVER over white entry steps!)
    bm_deck = bmesh.new()
    dpts = features['deck_wood']
    if len(dpts) > 50:
        # Exclude right-side steps/porch wood so timber deck stays cleanly inside the curved white terrace lip!
        dpts = dpts[dpts[:, 0] < 0.65]
        sp_all = features['spout_pts']
        sp_cx = float(np.median(sp_all[:, 0])) if len(sp_all) > 10 else -5.90
        sp_cy = float(np.median(sp_all[:, 1])) if len(sp_all) > 10 else -5.20
        c = np.array([-3.30, -2.80])
        angs = np.linspace(0, math.tau, 72, endpoint=False)
        ring_t, ring_b = [], []
        for a in angs:
            dir2 = np.array([math.cos(a), math.sin(a)])
            rel = dpts[:, :2] - c
            ang_p = np.arctan2(rel[:, 1], rel[:, 0])
            da = np.abs((ang_p - a + math.pi) % math.tau - math.pi)
            m = da < math.radians(6.5)
            if np.count_nonzero(m) > 4:
                rad = float(np.percentile(np.linalg.norm(rel[m], axis=1), 94.0))
                px, py = c + dir2 * rad
                # Indent cleanly around the rainwater spout so planks never bridge over the water channel!
                if math.hypot(px - sp_cx, py - sp_cy) < 0.72:
                    px, py = c + dir2 * max(1.0, rad - 0.55)
                # Form a recessed cove alongside the stone apron instead of
                # carrying a loose strip of decking over its edge.
                px = min(px, .265)
                ring_t.append(bm_deck.verts.new((px, py, FLOOR_GROUND_Z + 0.015)))
                ring_b.append(bm_deck.verts.new((px, py, FLOOR_GROUND_Z - 0.035)))
        if len(ring_t) >= 8:
            for _ in range(4):
                coords = [v.co.copy() for v in ring_t]
                n = len(coords)
                for i in range(n):
                    p = 0.25 * coords[(i - 1) % n] + 0.5 * coords[i] + 0.25 * coords[(i + 1) % n]
                    ring_t[i].co.x, ring_t[i].co.y = p.x, p.y
                    ring_b[i].co.x, ring_b[i].co.y = p.x, p.y
            bm_deck.faces.new(ring_t)
            for i in range(len(ring_t)):
                inext = (i + 1) % len(ring_t)
                bm_deck.faces.new((ring_t[i], ring_b[i], ring_b[inext], ring_t[inext]))
    bmesh.ops.recalc_face_normals(bm_deck, faces=bm_deck.faces)
    objs.append(link_mesh('terrace_deck', bm_deck, mats['deck'], smooth=True, sharp_deg=35.0, uv_scale=0.55))

    # 2. Warm under-lip LED strip along the curved front terrace edge
    bm_tled = bmesh.new()
    lip_pts = []
    center, outwards, across = fitted.spout_basis(features)
    for a in np.linspace(math.radians(-155), math.radians(-52), 34):
        origin = Vector((-3.0 + 6.5 * math.cos(a), -2.5 + 6.5 * math.sin(a), 0.36))
        d = Vector((-math.cos(a), -math.sin(a), 0.0))
        hit, _, _, _ = bvh.ray_cast(origin, d, 5.0)
        if hit is not None:
            if abs((hit-center).dot(across)) < .43:
                lip_pts.append(None)
            else:
                lip_pts.append(hit - d * 0.025)
    for k in range(len(lip_pts) - 1):
        if lip_pts[k] is not None and lip_pts[k+1] is not None and (lip_pts[k + 1] - lip_pts[k]).length < 1.2:
            add_beam(bm_tled, lip_pts[k], lip_pts[k + 1], 0.022, 0.015)
    bmesh.ops.recalc_face_normals(bm_tled, faces=bm_tled.faces)
    objs.append(link_mesh('terrace_lip_led', bm_tled, mats['led'], smooth=False, uv_scale=1.0))

    # 3. Rainwater spout teal channel + curved turquoise waterfall + deep stone garden pond basin
    bm_spout, bm_water, bm_basin = bmesh.new(), bmesh.new(), bmesh.new()
    fitted.rainwater(features, bm_spout, bm_water, bm_basin)

    # 4. Stone flight and illuminated approach to the city path.
    bm_steps = bmesh.new()
    bm_boll_m = bmesh.new()
    bm_boll_l = bmesh.new()
    fitted.approach(bm_steps, bm_boll_m, bm_boll_l)

    # 5. Support the curved belly on an inset, buried stone plinth.
    bm_skirt = bmesh.new()
    sk_top, sk_bot = [], []
    for k in range(80):
        a = math.tau * k / 80
        d = Vector((-math.cos(a), -math.sin(a), 0.0))
        hit, _, _, _ = bvh.ray_cast(Vector((12.0 * math.cos(a), 12.0 * math.sin(a), 0.28)), d, 16.0)
        if hit is not None:
            p = hit + d * 0.355
            # The plinth seats inside the supporting section, not beneath its
            # curved belly. At the portal the stone treads supply their own risers.
            head = 0.28 if p.y > -3.2 or not -1.35 < p.x < 3.2 else 0.062
            sk_top.append(bm_skirt.verts.new((p.x, p.y, head)))
            sk_bot.append(bm_skirt.verts.new((p.x * 0.99, p.y * 0.99, SKIRT_BOTTOM_Z)))
    if len(sk_top) >= 8:
        for k in range(len(sk_top)):
            kn = (k + 1) % len(sk_top)
            bm_skirt.faces.new((sk_top[k], sk_top[kn], sk_bot[kn], sk_bot[k]))
        bm_skirt.faces.new(list(reversed(sk_bot)))

    for bm in (bm_spout, bm_water, bm_basin, bm_steps, bm_boll_m, bm_boll_l, bm_skirt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        link_mesh('rainwater_spout', bm_spout, mats['teal'], smooth=True, sharp_deg=40.0, uv_scale=0.6),
        link_mesh('pond_waterfall_water', bm_water, mats['water'], smooth=True, sharp_deg=60.0, auto_uv=False),
        link_mesh('pond_stone_basin', bm_basin, mats['dark_stone'], smooth=True, sharp_deg=45.0, uv_scale=0.5),
        link_mesh('entry_steps', bm_steps, mats['stone'], smooth=True, sharp_deg=35.0, uv_scale=0.55),
        link_mesh('garden_bollards_body', bm_boll_m, mats['frame'], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        link_mesh('garden_bollards_led', bm_boll_l, mats['led'], smooth=True, sharp_deg=40.0, uv_scale=1.0),
        link_mesh('foundation_plinth', bm_skirt, mats['dark_stone'], smooth=True, sharp_deg=45.0, uv_scale=0.4),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 5: Walkable 2-Storey Interior Architectural Millwork (ZERO box furniture!)
# ---------------------------------------------------------------------------
def build_interior_millwork(shell_obj, mats):
    objs = []

    bm_gf = bmesh.new()
    fitted.ground_deck(bm_gf)
    objs.append(link_mesh('interior_ground_floor', bm_gf, mats['oak'], smooth=False, uv_scale=0.45))

    # 2. Living-room recessed circular warm LED ceiling halo ring + warm oak ceiling medallion (concept signature!)
    bm_ring_led = bmesh.new()
    bm_ring_oak = bmesh.new()
    rc = Vector((-3.35, 1.65, CEIL_GROUND_Z - 0.025))
    r_segs = 48
    for r_in, r_out, bm_t, dz in [(1.82, 1.92, bm_ring_led, -0.015), (0.0, 1.80, bm_ring_oak, 0.0)]:
        if r_in == 0.0:
            ring = [bm_t.verts.new((rc.x + r_out * math.cos(math.tau * k / r_segs),
                                    rc.y + r_out * math.sin(math.tau * k / r_segs), rc.z + dz)) for k in range(r_segs)]
            bm_t.faces.new(list(reversed(ring)))
        else:
            ri = [bm_t.verts.new((rc.x + r_in * math.cos(math.tau * k / r_segs),
                                  rc.y + r_in * math.sin(math.tau * k / r_segs), rc.z + dz)) for k in range(r_segs)]
            ro = [bm_t.verts.new((rc.x + r_out * math.cos(math.tau * k / r_segs),
                                  rc.y + r_out * math.sin(math.tau * k / r_segs), rc.z + dz)) for k in range(r_segs)]
            for k in range(r_segs):
                kn = (k + 1) % r_segs
                bm_t.faces.new((ri[k], ri[kn], ro[kn], ro[k]))
    bm_ring_led.normal_update()
    bm_ring_oak.normal_update()
    for bm_c in (bm_ring_led, bm_ring_oak):
        for f in bm_c.faces:
            if f.normal.z > 0.0:
                f.normal_flip()
    objs.append(link_mesh('ceiling_led_halo', bm_ring_led, mats['led'], smooth=False, uv_scale=1.0))
    objs.append(link_mesh('ceiling_oak_medallion', bm_ring_oak, mats['oak'], smooth=False, uv_scale=0.45))

    bm_uf = bmesh.new()
    fitted.upper_deck(bm_uf, shell_obj)
    objs.append(link_mesh('interior_upper_floor', bm_uf, mats['oak'], smooth=False, uv_scale=0.45))
    bm_st_oak = bmesh.new()
    bm_st_steel = bmesh.new()
    bm_st_glass = bmesh.new()
    fitted.stair(bm_st_oak, bm_st_steel, bm_st_glass)

    # 5. Built-In Architectural Kitchen Island (rear-center living area: slatted oak base, waterfall stone counter, sink, faucet, cooktop)
    bm_ki_oak = bmesh.new()
    bm_ki_st = bmesh.new()
    bm_ki_ch = bmesh.new()
    bm_ki_ck = bmesh.new()
    ki_c = Vector((-1.55, 4.15, FLOOR_GROUND_Z + 0.014))
    ki_rot = Matrix.Rotation(math.radians(5.0), 4, 'Z')
    fitted.worktop(bm_ki_st, bm_ki_oak, bm_ki_ch, bm_ki_ck, ki_c, ki_rot)
    # Vertical oak flute slats across the front face of the island
    for sx in np.linspace(-1.08, 1.08, 22):
        res_s = bmesh.ops.create_cube(bm_ki_oak, size=1.0)
        loc = ki_c + ki_rot @ Vector((sx, -0.425, 0.44))
        bmesh.ops.transform(bm_ki_oak, matrix=Matrix.Translation(loc) @ ki_rot @ Matrix.Diagonal((0.042, 0.025, 0.86, 1.0)), verts=res_s['verts'])
    # Side slabs align to the return of the cut countertop.
    for side in (-1, 1):
        res_w = bmesh.ops.create_cube(bm_ki_st, size=1.0)
        bmesh.ops.transform(bm_ki_st, matrix=Matrix.Translation(ki_c + ki_rot @ Vector((side * 1.172, -0.05, 0.44))) @ ki_rot @ Matrix.Diagonal((0.052, 0.974, 0.88, 1.0)), verts=res_w['verts'])

    # 6. Upper-Bedroom Slatted Oak Feature Headboard Wall + Warm Perimeter LED Halo!
    bm_hb_oak = bmesh.new()
    bm_hb_led = bmesh.new()
    hb_c = Vector((3.25, 1.05, FLOOR_UPPER_Z + 0.090))
    hb_rot = Matrix.Rotation(math.radians(-22.0), 4, 'Z')
    # Dark backing panel
    res_bg = bmesh.ops.create_cube(bm_ki_ck, size=1.0)
    bmesh.ops.transform(bm_ki_ck, matrix=Matrix.Translation(hb_c + Vector((0, 0, 1.15))) @ hb_rot @ Matrix.Diagonal((3.10, 0.06, 2.20, 1.0)), verts=res_bg['verts'])
    # 30 vertical warm oak acoustic slats
    for sx in np.linspace(-1.48, 1.48, 30):
        res_sl = bmesh.ops.create_cube(bm_hb_oak, size=1.0)
        bmesh.ops.transform(bm_hb_oak, matrix=Matrix.Translation(hb_c + hb_rot @ Vector((sx, -0.045, 1.15))) @ hb_rot @ Matrix.Diagonal((0.055, 0.040, 2.18, 1.0)), verts=res_sl['verts'])
    # Warm LED indirect halo strips along left, top & right perimeter of headboard
    p_bl = hb_c + hb_rot @ Vector((-1.56, 0.01, 0.15))
    p_tl = hb_c + hb_rot @ Vector((-1.56, 0.01, 2.24))
    p_tr = hb_c + hb_rot @ Vector((1.56, 0.01, 2.24))
    p_br = hb_c + hb_rot @ Vector((1.56, 0.01, 0.15))
    add_beam(bm_hb_led, p_bl, p_tl, 0.016, 0.016)
    add_beam(bm_hb_led, p_tl, p_tr, 0.016, 0.016)
    add_beam(bm_hb_led, p_tr, p_br, 0.016, 0.016)

    # 7. Soft wave-fold sheer linen curtains neatly tucked beside the panoramic glazing jambs!
    bm_curt = bmesh.new()
    for cx, cy, z0, z1, yaw_d, w_c in [
        (-6.75, -1.65, FLOOR_GROUND_Z + 0.03, 2.85, 18.0, 0.65),
        (0.55, 0.25, FLOOR_GROUND_Z + 0.03, 3.22, 16.0, 0.58),
        (0.85, -2.55, FLOOR_UPPER_Z + 0.03, 5.55, -22.0, 0.52),
    ]:
        c_rot = Matrix.Rotation(math.radians(yaw_d), 4, 'Z')
        nu, nz = 18, 8
        cgrid = []
        for iz in range(nz):
            fz = iz / (nz - 1)
            zv = z0 + fz * (z1 - z0)
            row = []
            for iu in range(nu):
                fu = iu / (nu - 1)
                lx = (fu - 0.5) * w_c
                ly = 0.065 * math.sin(fu * math.tau * 3.5) * (0.65 + 0.35 * (1.0 - fz))
                p = Vector((cx, cy, zv)) + c_rot @ Vector((lx, ly, 0.0))
                row.append(bm_curt.verts.new(p))
            cgrid.append(row)
        for iz in range(nz - 1):
            for iu in range(nu - 1):
                bm_curt.faces.new((cgrid[iz][iu], cgrid[iz][iu + 1], cgrid[iz + 1][iu + 1], cgrid[iz + 1][iu]))

    for bm in (bm_st_oak, bm_st_steel, bm_st_glass, bm_ki_oak, bm_ki_st, bm_ki_ch, bm_ki_ck, bm_hb_oak, bm_hb_led, bm_curt):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    objs.extend([
        link_mesh('staircase_oak', bm_st_oak, mats['oak'], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        link_mesh('staircase_steel', bm_st_steel, mats['steel'], smooth=True, sharp_deg=35.0, uv_scale=1.0),
        link_mesh('staircase_glass', bm_st_glass, mats['glass'], smooth=False, uv_scale=0.5),
        link_mesh('kitchen_island_oak', bm_ki_oak, mats['oak'], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        link_mesh('kitchen_island_stone', bm_ki_st, mats['counter'], smooth=True, sharp_deg=35.0, uv_scale=0.5),
        link_mesh('kitchen_sink_faucet', bm_ki_ch, mats['steel'], smooth=True, sharp_deg=45.0, uv_scale=1.0),
        link_mesh('kitchen_cooktop_backing', bm_ki_ck, mats['cooktop'], smooth=False, uv_scale=1.0),
        link_mesh('bedroom_headboard_oak', bm_hb_oak, mats['oak'], smooth=True, sharp_deg=35.0, uv_scale=0.6),
        link_mesh('bedroom_headboard_led', bm_hb_led, mats['led'], smooth=False, uv_scale=1.0),
        link_mesh('interior_linen_curtains', bm_curt, mats['linen'], smooth=True, sharp_deg=65.0, uv_scale=1.2),
    ])
    return objs


# ---------------------------------------------------------------------------
# Stage 6: Walkable 2-Storey Collision + Cycles UV1 Lightmap + Prop Irradiance Probes
# ---------------------------------------------------------------------------
def export_walkable_collision(shell_obj, out_dir: Path):
    walk_tris, wall_tris = [], []

    def add_mesh_tris(obj, target, nz_min=None, nz_max=None):
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = obj.matrix_world
        for tri in mesh.loop_triangles:
            pts = [M @ mesh.vertices[vi].co for vi in tri.vertices]
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length * 0.5 < 1e-4:
                continue
            n.normalize()
            if nz_min is not None and n.z < nz_min:
                continue
            if nz_max is not None and abs(n.z) > nz_max:
                continue
            target.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    for name in ('terrace_deck', 'entry_steps', 'interior_ground_floor', 'interior_upper_floor'):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, walk_tris, nz_min=0.75)

    fitted.stair_collision(walk_tris)

    # Keep the cast terrace, portal floor and approach available for walking.
    s_mesh = shell_obj.data
    s_mesh.calc_loop_triangles()
    for tri in s_mesh.loop_triangles:
        pts = [s_mesh.vertices[vi].co for vi in tri.vertices]
        c = (pts[0] + pts[1] + pts[2]) / 3.0
        n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
        if n.length > 1e-4:
            n.normalize()
            if n.z > 0.78 and 0.03 < c.z < 0.65 and -5.6 < c.y < 1.2 and -7.5 < c.x < 5.5:
                walk_tris.append([[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in pts])

    for name in ('architectural_glass', 'entry_door_leaf', 'staircase_glass', 'kitchen_island_oak'):
        o = bpy.data.objects.get(name)
        if o:
            add_mesh_tris(o, wall_tris, nz_max=0.45)

    dup = shell_obj.copy()
    dup.data = shell_obj.data.copy()
    bpy.context.collection.objects.link(dup)
    bpy.ops.object.select_all(action='DESELECT')
    dup.select_set(True)
    bpy.context.view_layer.objects.active = dup
    dec = dup.modifiers.new('CollDec', 'DECIMATE')
    dec.ratio = min(1.0, 1500 / max(1, len(dup.data.polygons)))
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    add_mesh_tris(dup, wall_tris, nz_max=0.55)
    bpy.data.objects.remove(dup, do_unlink=True)

    col_path = out_dir / 'collision.json'
    col_path.write_text(json.dumps({'walk_triangles': walk_tris, 'wall_triangles': wall_tris}), encoding='utf8')
    print(f'COLLISION {col_path}: {len(walk_tris)} walk tris, {len(wall_tris)} wall tris', flush=True)
    return col_path


def bake_lightmap(all_objs, out_dir: Path, size=1024, samples=64):
    """Bake denoised + 32px-dilated UV1 linear Cycles lightmap (R=AO, G=SkyGI, B=sqrt(WarmLampGI/2.5))."""
    bake_objs = []
    for o in all_objs:
        if not o.data.uv_layers.get('UVMap'):
            box_project_uv(o, scale=0.5, layer_name='UVMap')
        lm_uv = o.data.uv_layers.get('UVLightmap') or o.data.uv_layers.new(name='UVLightmap')
        lm_uv.active = True
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get('city_material', '')) if mat0 else ''
        if cm not in ('arch_glass', 'arch_water'):
            bake_objs.append(o)

    bpy.ops.object.select_all(action='DESELECT')
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers['UVLightmap']
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.uv.smart_project(angle_limit=math.radians(42.0), margin_method='FRACTION',
                             island_margin=0.0004, area_weight=0.5, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode='OBJECT')
    # Blender's concave packer can put a very narrow island inside another
    # chart. Check the actual filter grid before spending any bake samples.
    from furnished_contacts import receivers
    for shape, margin in [('CONCAVE', .0019), ('CONCAVE', .0021),
                          ('CONVEX', .0021), ('AABB', .002)]:
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.select_all(action='SELECT')
        bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION',
                                margin=margin, shape_method=shape)
        bpy.ops.object.mode_set(mode='OBJECT')
        conflicts = receivers(bake_objs,size)[3]
        print('UV1 packing', shape, margin, 'overlapping texels', conflicts, flush=True)
        if not conflicts:
            break
    else:
        raise ValueError('UV1 charts still overlap on the lighting grid')
    bpy.context.scene['lighting_pack'] = f'{shape} {margin}'

    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == 'OPTIX')
        scene.cycles.device = 'GPU'
    except Exception:
        scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 4
    scene.render.bake.margin = 4
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.use_clear = True

    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=50.0)
    g_mat = bpy.data.materials.new('_BakeGround')
    g_mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.16, 0.20, 0.10, 1.0)
    g_mat.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.95
    ground = link_mesh('_BakeGround', bm_g, g_mat, smooth=False)

    hidden = []
    for gname in ('architectural_glass', 'staircase_glass', 'pond_waterfall_water'):
        go = bpy.data.objects.get(gname)
        if go:
            go.hide_render = True
            hidden.append(go)

    def setup_bake_image(img_name):
        img = bpy.data.images.new(img_name, width=size, height=size, alpha=True, float_buffer=True)
        img.colorspace_settings.name = 'Non-Color'
        seen = set()
        for o in bake_objs:
            for slot in o.material_slots:
                m = slot.material
                if not m or m in seen:
                    continue
                seen.add(m)
                nt = m.node_tree
                old = nt.nodes.get('_BakeTarget')
                if old:
                    nt.nodes.remove(old)
                node = nt.nodes.new('ShaderNodeTexImage')
                node.name = '_BakeTarget'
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

    bpy.ops.object.select_all(action='DESELECT')
    for o in bake_objs:
        o.select_set(True)
        o.data.uv_layers.active = o.data.uv_layers['UVLightmap']
    bpy.context.view_layer.objects.active = bake_objs[0]

    world = bpy.data.worlds.new('_BakeWorld')
    scene.world = world
    nt_w = world.node_tree
    nt_w.nodes.clear()
    bg_w = nt_w.nodes.new('ShaderNodeBackground')
    out_w = nt_w.nodes.new('ShaderNodeOutputWorld')
    nt_w.links.new(bg_w.outputs['Background'], out_w.inputs['Surface'])
    bg_w.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    bg_w.inputs['Strength'].default_value = 1.0

    print('BAKE 1/3: Cycles AO...', flush=True)
    img_ao = setup_bake_image('_BakeAO')
    bpy.ops.object.bake(type='AO')
    ao_raw, bake_mask = read_bake(img_ao)
    ao_map = denoise_and_dilate(np.clip(ao_raw, 0.0, 1.0), bake_mask, sigma_r=0.16, smooth_iters=2, dilate_iters=32, fallback=0.85)

    print('BAKE 2/3: Cycles Sky Daylight GI...', flush=True)
    saved_emit = []
    for m in bpy.data.materials:
        if m.node_tree:
            bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if bsdf and bsdf.inputs['Emission Strength'].default_value > 0:
                saved_emit.append((bsdf, bsdf.inputs['Emission Strength'].default_value))
                bsdf.inputs['Emission Strength'].default_value = 0.0
    img_sky = setup_bake_image('_BakeSky')
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = True
    scene.render.bake.use_pass_color = False
    bpy.ops.object.bake(type='DIFFUSE')
    sky_raw, sky_mask = read_bake(img_sky)
    sky_map = denoise_and_dilate(np.clip(sky_raw, 0.0, 1.0), bake_mask | sky_mask, sigma_r=0.22, smooth_iters=4, dilate_iters=32, fallback=0.50)

    print('BAKE 3/3: Cycles Warm Interior + LED Cove GI...', flush=True)
    bg_w.inputs['Strength'].default_value = 0.0
    for bsdf, val in saved_emit:
        bsdf.inputs['Emission Strength'].default_value = val * 1.35

    bake_lights = []
    for lname, loc, energy, radius in [
        ('_BL_Living', (-3.40, 1.65, 3.10), 340, 0.90),
        ('_BL_Dining', (-5.35, 1.35, 2.85), 200, 0.50),
        ('_BL_Kitchen', (-1.55, 3.85, 2.90), 170, 0.45),
        ('_BL_Porch', (2.60, -1.65, 2.95), 180, 0.45),
        ('_BL_Bed', (3.45, -0.55, 6.05), 280, 0.65),
        ('_BL_BedL', (1.90, 0.55, 4.70), 85, 0.25),
        ('_BL_BedR', (4.85, -0.55, 4.70), 85, 0.25),
        ('_BL_Alcove', (5.95, -2.55, 2.15), 110, 0.28),
        ('_BL_Terrace', (-3.20, -4.60, 0.55), 70, 0.60),
    ]:
        ld = bpy.data.lights.new(lname, 'POINT')
        ld.energy = energy
        ld.color = (1.0, 0.74, 0.44)
        ld.shadow_soft_size = radius
        lo = bpy.data.objects.new(lname, ld)
        lo.location = loc
        bpy.context.collection.objects.link(lo)
        bake_lights.append(lo)

    img_lamp = setup_bake_image('_BakeLamp')
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = True
    scene.render.bake.use_pass_color = False
    bpy.ops.object.bake(type='DIFFUSE')
    lamp_raw, lamp_mask = read_bake(img_lamp)
    lamp_enc = np.clip(np.sqrt(np.clip(lamp_raw / 2.5, 0.0, 1.0)), 0.0, 1.0)
    lamp_map = denoise_and_dilate(lamp_enc, bake_mask | lamp_mask, sigma_r=0.24, smooth_iters=4, dilate_iters=32, fallback=0.05)

    for bsdf, val in saved_emit:
        bsdf.inputs['Emission Strength'].default_value = val
    for m in bpy.data.materials:
        if m.node_tree:
            old = m.node_tree.nodes.get('_BakeTarget')
            if old:
                m.node_tree.nodes.remove(old)
    for o in [ground, *bake_lights]:
        bpy.data.objects.remove(o, do_unlink=True)
    for go in hidden:
        go.hide_render = False
    for o in all_objs:
        o.data.uv_layers.active = o.data.uv_layers['UVMap']
        o.data.uv_layers['UVMap'].active_render = True

    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 0] = np.rint(ao_map * 255.0).astype(np.uint8)
    rgba[:, :, 1] = np.rint(sky_map * 255.0).astype(np.uint8)
    rgba[:, :, 2] = np.rint(lamp_map * 255.0).astype(np.uint8)
    rgba[:, :, 3] = 255
    lm_path = out_dir / 'lightmap.png'
    write_png(lm_path, rgba)
    r2 = rgba.reshape(size // 2, 2, size // 2, 2, 4).mean(axis=(1, 3)).astype(np.uint8)
    prev_rgb = np.hstack([np.repeat(r2[:, :, k:k + 1], 3, axis=2) for k in range(3)])
    prev = np.concatenate([prev_rgb, np.full((*prev_rgb.shape[:2], 1), 255, dtype=np.uint8)], axis=2)
    write_png(out_dir / 'lightmap_preview.png', prev)
    print(f'BAKED {lm_path} (AO={ao_map.mean():.2f}, Sky={sky_map.mean():.2f}, Lamp95={np.percentile(lamp_map, 95):.2f})', flush=True)
    return lm_path


def render_review_views(out_dir: Path, samples=32, res=(1152, 768)):
    out_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == 'OPTIX')
        scene.cycles.device = 'GPU'
    except Exception:
        scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'

    world = bpy.data.worlds.new('ReviewSky')
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new('ShaderNodeBackground')
    sky = nt.nodes.new('ShaderNodeTexSky')
    sky.sky_type = 'MULTIPLE_SCATTERING'
    sky.sun_elevation = math.radians(30.0)
    sky.sun_rotation = math.radians(135.0)
    bg.inputs['Strength'].default_value = 0.35
    out_w = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(sky.outputs['Color'], bg.inputs['Color'])
    nt.links.new(bg.outputs['Background'], out_w.inputs['Surface'])

    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=60.0)
    g_mat = bpy.data.materials.new('ReviewGround')
    g_mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.14, 0.22, 0.08, 1.0)
    g_mat.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.92
    ground_obj = link_mesh('_ReviewGround', bm_g, g_mat, smooth=False)

    lights = [ground_obj]
    for lname, loc, energy, radius in [
        ('_L_Living', (-3.4, 1.6, 3.05), 420, 0.8),
        ('_L_Kitchen', (-1.5, 3.8, 2.85), 240, 0.5),
        ('_L_Porch', (2.6, -1.7, 2.95), 220, 0.45),
        ('_L_Bed', (3.4, -0.5, 6.0), 340, 0.6),
        ('_L_Alcove', (5.9, -2.5, 2.1), 130, 0.25),
    ]:
        ld = bpy.data.lights.new(lname, 'POINT')
        ld.energy = energy
        ld.color = (1.0, 0.72, 0.40)
        ld.shadow_soft_size = radius
        lo = bpy.data.objects.new(lname, ld)
        lo.location = loc
        lo.visible_glossy = False
        lo.visible_transmission = False
        bpy.context.collection.objects.link(lo)
        lights.append(lo)

    cam_d = bpy.data.cameras.new('_ReviewCam')
    cam = bpy.data.objects.new('_ReviewCam', cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    lights.append(cam)

    views = [
        ('01_hero_3quarter', (-10.2, -17.5, 3.4), (0.2, -0.4, 3.3), 34),
        ('02_front', (0.0, -20.5, 3.3), (0.0, 0.0, 3.5), 38),
        ('03_side_right', (19.5, -4.5, 3.8), (2.2, -0.6, 3.6), 38),
        ('04_back', (-1.5, 19.0, 3.8), (-0.4, 0.5, 3.4), 36),
        ('05_entry_porch', (1.2, -6.5, 1.90), (2.65, -0.5, 2.00), 28),
        ('06_terrace_waterfall', (-8.6, -10.4, 1.85), (-4.0, -4.8, 0.85), 34),
        ('07_interior_living', (-6.3, 0.6, 1.95), (-0.4, 3.2, 1.85), 24),
        ('08_interior_bedroom', (1.1, 0.4, 5.15), (4.8, -1.8, 4.95), 24),
    ]
    for vname, pos, tgt, lens in views:
        cam.location = Vector(pos)
        cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
        cam_d.lens = lens
        scene.render.filepath = str(out_dir / f'{vname}.png')
        bpy.ops.render.render(write_still=True)

    for o in lights:
        bpy.data.objects.remove(o, do_unlink=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--tripo', type=Path, default=RAW_TRIPO_DEFAULT)
    p.add_argument('--scans', type=Path, default=SCANS_DEFAULT)
    p.add_argument('--samples', type=int, default=32)
    p.add_argument('--res', default='1152x768')
    p.add_argument('--no-render', action='store_true')
    p.add_argument('--bake', action='store_true')
    p.add_argument('--bake-samples', type=int, default=64)
    p.add_argument('--props', type=Path, default=None, help='Optional props.json to reference in source.json')
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
    rw, rh = [int(x) for x in a.res.split('x')]

    a.out.mkdir(parents=True, exist_ok=True)
    clear_scene()
    mats = build_materials(a.scans)
    shell, apertures, features = build_tripo_hollow_shell(a.tripo, mats)
    pv_objs, laminate = roof_laminate.build(shell, features, mats, link_mesh)
    ext_objs = build_exterior_kit_and_glazing(shell, apertures, features, mats)
    ter_objs = build_terrace_pond_and_foundation(shell, features, mats)
    int_objs = build_interior_millwork(shell, mats)

    all_objs = [shell, *pv_objs, *ext_objs, *ter_objs, *int_objs]
    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total_tris += t
        o['asset_id'] = 'shell_house'
    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    print(f'TRIPO-ARCH shell_house: {len(all_objs)} parts, {total_tris} tris, bounds={np.round(lo,2).tolist()}..{np.round(hi,2).tolist()}', flush=True)

    if total_tris > 60000:
        raise ValueError(f'Fitted architecture exceeds the LOD0 budget ({total_tris})')
    col_path = export_walkable_collision(shell, a.out)
    lm_path = bake_lightmap(all_objs, a.out, size=1024, samples=a.bake_samples) if a.bake else None

    if not a.no_render:
        render_review_views(a.out / 'review', samples=a.samples, res=(rw, rh))

    bpy.ops.wm.save_as_mainfile(filepath=str(a.out / 'master.blend'))
    bpy.ops.object.select_all(action='DESELECT')
    for o in all_objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(a.out / 'master.glb'), export_format='GLB', use_selection=True,
        export_extras=True, export_tangents=False, export_yup=True, export_cameras=False,
        export_lights=False, export_image_format='NONE')

    mat_profiles = {}
    for m in bpy.data.materials:
        if 'city_material' in m:
            mat_profiles[m.name] = {
                'city_material': str(m['city_material']),
                'scan': str(m.get('city_scan', '')),
                'tint': list(m.get('city_tint', [1.0, 1.0, 1.0])),
                'rough': float(m.get('city_rough', 0.5)),
                'metal': float(m.get('city_metal', 0.0)),
                'normal_scale': float(m.get('city_normal_scale', 0.3)),
                'tex_mix': float(m.get('city_tex_mix', 1.0)),
                'emission': list(m.get('city_emission', [0.0, 0.0, 0.0])),
                'emission_strength': float(m.get('city_emission_strength', 0.0)),
            }

    source = {
        'id': 'shell_house',
        'kind': 'house',
        'floors': 2,
        'backend': 'Tripo H3.1 HD OpenVDB hollow shell + CAD architectural millwork + CC0 instanced prop bank',
        'neural_mesh': False,
        'tripo_source': str(a.tripo),
        'tripo_source_sha256': sha256_file(a.tripo),
        'triangles': total_tris,
        'bounds_z_up': [lo.tolist(), hi.tolist()],
        'fittings': {
            'primary_entries': [[1.45, -7.20, 0.0]],
            'approach_clear': True,
            'parts': {'door': 1, 'threshold': 1, 'handle': 1},
            'assemblies': {'primary_entry': ['door', 'threshold', 'handle']},
        },
        'lightmap': str(lm_path) if lm_path else None,
        'lightmap_sha256': sha256_file(lm_path) if lm_path else None,
        'collision': str(col_path),
        'collision_sha256': sha256_file(col_path),
        'props': str(a.props) if a.props and a.props.exists() else None,
        'props_sha256': sha256_file(a.props) if a.props and a.props.exists() else None,
        'scans_dir': str(a.scans),
        'material_profiles': mat_profiles,
        'master_sha256': sha256_file(a.out / 'master.glb'),
        'roof_laminate': laminate,
        'shell_finish': features['finish'],
        'bake_samples': a.bake_samples if a.bake else None,
        'lightmap_packing': bpy.context.scene.get('lighting_pack'),
        'tools': {'hero_shell_tripo.py': sha256_file(Path(__file__)),
                  'shell_finish.py': sha256_file(Path(shell_finish.__file__)),
                  'furnished_contacts.py': sha256_file(Path(__file__).with_name('furnished_contacts.py')),
                  'lightmap_seams.py': sha256_file(Path(__file__).with_name('lightmap_seams.py')),
                  'surface_contacts.py': sha256_file(Path(surface_contacts.__file__)),
                  'roof_laminate.py': sha256_file(Path(roof_laminate.__file__)),
                  'shell_joinery.py': sha256_file(Path(fitted.__file__))},
        'art_accepted': False,
        'performance_accepted': False,
    }
    (a.out / 'source.json').write_text(json.dumps(source, indent=2) + '\n', encoding='utf8')
    print('WROTE', a.out / 'master.glb', flush=True)


if __name__ == '__main__':
    main()
