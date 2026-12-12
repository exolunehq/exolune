"""Curate the shared CC0 prop bank and fit bespoke
furnishings to Exolune's generated shell house.

Runs in background Blender 5.2.
Reads raw Poly Haven CC0 glTF downloads from G:/ExoluneAssets/prop-bank-cc0/
and outputs clean, centered, bounded, PBR-embedded GLBs into:
  G:/ExoluneAssets/prop-bank-cc0/prepared/<prop_id>/master.glb (+ source.json)
"""
import argparse
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

RAW_BANK_DEFAULT = Path(r'G:/ExoluneAssets/prop-bank-cc0')
SCANS_DEFAULT = Path(r'G:/ExoluneAssets/arch-scans')


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def box_project_uv(obj, scale=0.8):
    mesh = obj.data
    uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name='UVMap')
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


def link_mesh(name, bm, mat, smooth=True, sharp_deg=38.0, uv_scale=0.8, subsurf=0):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if mat is not None:
        mesh.materials.append(mat)
    if subsurf > 0:
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new('Subsurf', 'SUBSURF')
        mod.levels = subsurf
        mod.render_levels = subsurf
        bpy.ops.object.modifier_apply(modifier=mod.name)
    box_project_uv(obj, scale=uv_scale)
    if smooth:
        set_smooth_weighted(obj, sharp_deg=sharp_deg)
    return obj


def load_image(path: Path, colorspace='sRGB'):
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def make_prop_material(name, city_mat, tint=(1, 1, 1), rough=0.5, metal=0.0,
                       scan_dir=None, scan_prefix=None, normal_strength=0.35, tex_mix=0.7):
    mat = bpy.data.materials.new(name)
    mat['city_material'] = city_mat
    mat['city_scan'] = scan_prefix or ''
    mat['city_tint'] = [float(c) for c in tint]
    mat['city_rough'] = float(rough)
    mat['city_metal'] = float(metal)
    mat['city_normal_scale'] = float(normal_strength)
    mat['city_tex_mix'] = float(tex_mix)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    bsdf.inputs['Base Color'].default_value = (*tint, 1.0)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal

    if scan_dir and scan_prefix and (scan_dir / scan_prefix).is_dir():
        folder = scan_dir / scan_prefix
        diff_c = list(folder.glob('*diff_2k.*')) + list(folder.glob('*col_2k.*'))
        nor_c = list(folder.glob('*nor_gl_2k.*'))
        tc = nt.nodes.new('ShaderNodeTexCoord')
        if diff_c:
            tex = nt.nodes.new('ShaderNodeTexImage')
            tex.image = load_image(diff_c[0], 'sRGB')
            nt.links.new(tc.outputs['UV'], tex.inputs['Vector'])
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
        if nor_c and normal_strength > 0:
            tn = nt.nodes.new('ShaderNodeTexImage')
            tn.image = load_image(nor_c[0], 'Non-Color')
            nt.links.new(tc.outputs['UV'], tn.inputs['Vector'])
            nm = nt.nodes.new('ShaderNodeNormalMap')
            nm.inputs['Strength'].default_value = normal_strength
            nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
            nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def export_prepared_prop(prop_id: str, objs, out_root: Path, pivot='bottom', max_tris=None,
                         raw_source='', embed_images=True, scans_dir=None):
    """Center X/Y, place pivot at z_min (or z_max for ceiling lamps), optionally decimate, export GLB + source.json."""
    out_dir = out_root / prop_id
    out_dir.mkdir(parents=True, exist_ok=True)

    # Apply transforms cleanly
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Compute world bounds across all meshes
    pts = np.concatenate([
        np.array([v.co for v in o.data.vertices], dtype='f4')
        for o in objs if len(o.data.vertices)
    ], axis=0)
    lo, hi = pts.min(0), pts.max(0)
    cx, cy = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1])
    cz = float(hi[2]) if pivot == 'top' else float(lo[2])
    shift = Vector((-cx, -cy, -cz))

    total_tris = 0
    for o in objs:
        for v in o.data.vertices:
            v.co += shift
        o.data.update()
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    # Reduce the most complex pieces first. Preserve fine hardware.
    if max_tris is not None and total_tris > max_tris:
        ratio = max(0.04, max_tris / float(total_tris))
        new_total = 0
        for o in objs:
            o.data.calc_loop_triangles()
            ot = len(o.data.loop_triangles)
            if ot > 300:
                bpy.ops.object.select_all(action='DESELECT')
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                dec = o.modifiers.new('Dec', 'DECIMATE')
                dec.ratio = ratio
                dec.use_collapse_triangulate = True
                bpy.ops.object.modifier_apply(modifier=dec.name)
            o.data.calc_loop_triangles()
            new_total += len(o.data.loop_triangles)
        total_tris = new_total

    # Recompute exact centered bounds
    pts = np.concatenate([
        np.array([v.co for v in o.data.vertices], dtype='f4')
        for o in objs if len(o.data.vertices)
    ], axis=0)
    lo, hi = pts.min(0), pts.max(0)

    # Tag materials for cook.py / materials.py (prop_pbr -> compact BC1/BC5 CITYATL1!)
    mat_profiles = {}
    seen_mats = set()
    for o in objs:
        o['prop_id'] = prop_id
        for m in o.data.materials:
            if not m or m in seen_mats:
                continue
            seen_mats.add(m)
            if 'city_material' in m and str(m['city_material']) != 'prop_pbr':
                mat_profiles[m.name] = {
                    'city_material': str(m['city_material']),
                    'scan': str(m.get('city_scan', '')),
                    'tint': list(m.get('city_tint', [1.0, 1.0, 1.0])),
                    'rough': float(m.get('city_rough', 0.5)),
                    'metal': float(m.get('city_metal', 0.0)),
                    'normal_scale': float(m.get('city_normal_scale', 0.3)),
                    'tex_mix': float(m.get('city_tex_mix', 0.7)),
                    'emission': list(m.get('city_emission', [0.0, 0.0, 0.0])),
                    'emission_strength': float(m.get('city_emission_strength', 0.0)),
                }
            else:
                # Poly Haven CC0 glTF PBR material: mark as prop_pbr so materials.py packs its embedded maps into CITYATL1!
                m['city_material'] = 'prop_pbr'

    glb_path = out_dir / 'master.glb'
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format='GLB',
        use_selection=True,
        export_extras=True,
        export_tangents=False,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_image_format='JPEG' if embed_images else 'NONE',
        export_image_quality=88,
    )

    meta = {
        'id': prop_id,
        'kind': 'interior_prop',
        'pivot': pivot,
        'source': raw_source,
        'triangles': int(total_tris),
        'bounds_z_up': [lo.tolist(), hi.tolist()],
        'size_m': (hi - lo).tolist(),
        'scans_dir': str(scans_dir) if scans_dir and mat_profiles else None,
        'material_profiles': mat_profiles if mat_profiles else None,
        'master_sha256': sha256_file(glb_path),
        'recipe_sha256': sha256_file(Path(__file__)),
    }
    (out_dir / 'source.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf8')
    print(f'  PREPARED {prop_id:28s}: {total_tris:6d} tris  size={np.round(hi - lo, 2).tolist()}  pivot={pivot}', flush=True)
    return meta


# ---------------------------------------------------------------------------
# Part 1: Prepare Curated Poly Haven CC0 3D Props
# ---------------------------------------------------------------------------
POLYHAVEN_CURATED = [
    # (output_id, raw_folder, object_filter_or_None, max_tris, pivot)
    ('mid_century_lounge_chair', 'mid_century_lounge_chair', None, 7500, 'bottom'),
    ('modern_arm_chair_01', 'modern_arm_chair_01', None, 9500, 'bottom'),
    ('coffee_table_round_01', 'coffee_table_round_01', None, 5000, 'bottom'),
    ('modern_coffee_table_01', 'modern_coffee_table_01', None, 5000, 'bottom'),
    ('modern_wooden_cabinet', 'modern_wooden_cabinet', None, 11000, 'bottom'),
    ('outdoor_bistro_set', 'outdoor_table_chair_set_01', None, 10000, 'bottom'),
    ('wooden_display_shelves_01', 'wooden_display_shelves_01', None, 4000, 'bottom'),
    ('steel_frame_shelves_03', 'steel_frame_shelves_03', None, 9000, 'bottom'),
    ('side_table_01', 'side_table_01', None, 3500, 'bottom'),
    ('book_set_01', 'book_encyclopedia_set_01', None, 7500, 'bottom'),
    ('ceramic_vase_01', 'ceramic_vase_01', None, 4500, 'bottom'),
    ('ceramic_vase_02', 'ceramic_vase_02', None, 4500, 'bottom'),
    ('ceramic_vase_03', 'ceramic_vase_03', None, 4500, 'bottom'),
    ('wooden_bowl_01', 'wooden_bowl_01', None, 4500, 'bottom'),
    ('tea_set_01', 'tea_set_01', None, 9500, 'bottom'),
    ('standing_picture_frame_01', 'standing_picture_frame_01', None, 2000, 'bottom'),
    ('modern_ceiling_lamp_01', 'modern_ceiling_lamp_01', None, 6000, 'top'),
    ('desk_lamp_arm_01', 'desk_lamp_arm_01', None, 8000, 'bottom'),
    ('potted_plant_01', 'potted_plant_01', None, 11000, 'bottom'),
    ('potted_plant_02', 'potted_plant_02', None, 9000, 'bottom'),
    ('potted_plant_04', 'potted_plant_04', None, 6000, 'bottom'),
    # Split multi-variant botanical packs & photogrammetry mossy boulders into crisp individual props!
    ('calathea_a', 'calathea_orbifolia_01', ['calathea_orbifolia_01_a'], 4500, 'bottom'),
    ('calathea_b', 'calathea_orbifolia_01', ['calathea_orbifolia_01_c'], 4500, 'bottom'),
    ('fern_a', 'fern_02', ['fern_02_a'], 2500, 'bottom'),
    ('fern_b', 'fern_02', ['fern_02_b'], 2500, 'bottom'),
    ('moss_rock_a', 'rock_moss_set_01', ['rock_moss_set_01_rock01'], 4500, 'bottom'),
    ('moss_rock_b', 'rock_moss_set_01', ['rock_moss_set_01_rock03'], 4500, 'bottom'),
    ('moss_rock_c', 'rock_moss_set_01', ['rock_moss_set_01_rock05'], 4500, 'bottom'),
]


def prepare_polyhaven_props(raw_root: Path, out_root: Path):
    catalog = {}
    for prop_id, folder_name, keep_names, max_tris, pivot in POLYHAVEN_CURATED:
        src_dir = raw_root / folder_name
        gltfs = list(src_dir.glob('*.gltf')) + list(src_dir.glob('*.glb'))
        if not gltfs:
            print(f'  SKIP missing {folder_name}', flush=True)
            continue
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(gltfs[0]))
        meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        if keep_names:
            chosen = [o for o in meshes if any(k in o.name for k in keep_names)]
            if not chosen:
                chosen = [meshes[0]]
            for o in meshes:
                if o not in chosen:
                    bpy.data.objects.remove(o, do_unlink=True)
            meshes = chosen
        # Ensure all external texture files are loaded & packed AND bypass Mix(AO*Diffuse) nodes
        # so Blender's glTF exporter preserves every Poly Haven 2K diffuse texture cleanly!
        for m in bpy.data.materials:
            if not m or not m.node_tree:
                continue
            nt = m.node_tree
            bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if not bsdf:
                continue
            bc = bsdf.inputs['Base Color']
            if bc.is_linked and bc.links[0].from_node.type != 'TEX_IMAGE':
                # Walk upstream to find the sRGB diffuse TEX_IMAGE (skip Non-Color AO/roughness maps)
                visited, stack, diff_node = set(), [bc.links[0].from_node], None
                while stack:
                    nd = stack.pop()
                    if nd in visited:
                        continue
                    visited.add(nd)
                    if nd.type == 'TEX_IMAGE' and nd.image:
                        nm = nd.image.name.lower()
                        if ('diff' in nm or 'col' in nm or 'albedo' in nm or nd.image.colorspace_settings.name == 'sRGB') and 'ao' not in nm and 'arm' not in nm:
                            diff_node = nd
                            break
                        if diff_node is None and 'ao' not in nm and 'arm' not in nm:
                            diff_node = nd
                    for inp in nd.inputs:
                        for lk in inp.links:
                            stack.append(lk.from_node)
                if diff_node is not None:
                    for lk in list(bc.links):
                        nt.links.remove(lk)
                    nt.links.new(diff_node.outputs['Color'], bc)
        for img in bpy.data.images:
            if img.filepath and not img.packed_file:
                try:
                    img.pack()
                except Exception:
                    pass
        meta = export_prepared_prop(
            prop_id, meshes, out_root, pivot=pivot, max_tris=max_tris,
            raw_source=f'polyhaven:{folder_name}', embed_images=True)
        catalog[prop_id] = meta
    return catalog


# ---------------------------------------------------------------------------
# Part 2: Fitted furniture and soft goods
# ---------------------------------------------------------------------------
def add_tube(bm, pts, radius, segs=12, cap=True):
    rings = []
    n = len(pts)
    u = None
    for i, p in enumerate(pts):
        p = Vector(p)
        if i == 0:
            t = (Vector(pts[1]) - p).normalized()
        elif i == n - 1:
            t = (p - Vector(pts[-2])).normalized()
        else:
            t = (Vector(pts[i + 1]) - Vector(pts[i - 1])).normalized()
        # Parallel transport avoids a 90 degree flip in nearly vertical chair bows.
        if u is None:
            up = Vector((0, 0, 1)) if abs(t.z) < 0.92 else Vector((1, 0, 0))
            u = t.cross(up).normalized()
        else:
            u = (u - t * u.dot(t)).normalized()
        v = t.cross(u).normalized()
        r = radius[i] if isinstance(radius, (list, tuple)) else radius
        rings.append([bm.verts.new(p + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * r) for k in range(segs)])
    for i in range(n - 1):
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][kn], rings[i + 1][kn], rings[i + 1][k]))
    if cap:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def make_plump_cushion(name, size_xyz, loc, rot_deg, mat, subsurf=2, puff=0.055, crease_dimple=0.014, seed=1):
    """Build a SubD sculpted plump cushion with pinched piping edge seam & subtle organic cloth ripples."""
    sx, sy, sz = size_xyz
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=4, use_grid_fill=True)
    for v in bm.verts:
        x, y, z = v.co.x * 2.0, v.co.y * 2.0, v.co.z * 2.0  # [-1, 1]
        # Plump pillow dome + subtle corner tuck + organic fabric creases
        r2 = min(1.0, (x * x + y * y) * 0.55)
        dome = (1.0 - r2) * puff
        seam_pinch = math.exp(-((abs(z) / 0.18) ** 2)) * 0.025
        wrinkle = crease_dimple * (math.sin(x * 4.5 + seed) * math.cos(y * 3.8 - seed) * (1.0 - 0.5 * r2))
        px = v.co.x * sx * (1.0 + seam_pinch)
        py = v.co.y * sy * (1.0 + seam_pinch)
        pz = v.co.z * sz + math.copysign(dome, z) + wrinkle * (1.0 if z > 0 else -0.3)
        v.co = Vector((px, py, pz))
    M = Matrix.Translation(loc) @ Euler([math.radians(a) for a in rot_deg], 'XYZ').to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link_mesh(name, bm, mat, smooth=True, sharp_deg=65.0, uv_scale=1.6, subsurf=subsurf)


def tailored_pillow(name, span, loc, rot_deg, mat, seed, upright=True):
    """Two filled panels pinched into a welt, with deterministic creases at the seam."""
    width, length, depth = span
    bm = bmesh.new()
    segs = 40
    transform = Matrix.Translation(loc) @ Euler([math.radians(a) for a in rot_deg], 'XYZ').to_matrix().to_4x4()
    rings = []
    # Concentric superellipses leave soft ears at each corner.
    profiles = [(.15, .99), (.38, .94), (.62, .83), (.78, .68),
                (.90, .49), (.96, .29), (.987, .12), (.99, .047),
                (1.001, .037), (1.007, .005)]
    for radius, lift in profiles + [(r, -h) for r, h in reversed(profiles[:-1])]:
        ring = []
        for k in range(segs):
            a = math.tau * k / segs
            x, y = math.cos(a), math.sin(a)
            x, y = [math.copysign(abs(q)**.30, q) for q in (x, y)]
            diagonal = (abs(x * y) ** 4)
            fold = math.sin(13*a + seed + 3*radius) + .43*math.sin(18*a - .4*seed)
            crease = .075 * max(0., fold) ** 2 * math.exp(-((radius - .87) / .16)**2)
            pillow = lift * (1.0 - crease - .20 * diagonal)
            # Corners crumple rather than forming flat, even rectangles.
            wrinkle = .006 * math.sin(5*a + seed) * radius**3
            xx = .5 * width * x * radius * (1.0 + .03 * diagonal) + wrinkle
            yy = .5 * length * y * radius * (1.0 + .04 * diagonal) + .5 * wrinkle
            zz = .5 * depth * pillow + .009 * math.sin(3*a + seed) * radius**2
            pt = (xx, -zz, yy) if upright else (xx, yy, zz)
            ring.append(bm.verts.new(transform @ Vector(pt)))
        if rings:
            prev = rings[-1]
            for k in range(segs):
                bm.faces.new((prev[k-1], ring[k-1], ring[k], prev[k]))
        rings.append(ring)
    bm.faces.new(rings[0])
    bm.faces.new(list(reversed(rings[-1])))
    obj = link_mesh(name, bm, mat, smooth=False, uv_scale=1.6)
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


def radial_cushion(name, mat, angle_deg, half_deg, radius, depth, z, height, back=False):
    """Steam-formed upholstery follows the oak arc. Rounded shoulders meet at a piped edge."""
    bm = bmesh.new()
    around, perimeter = 9, []
    # Rounded rectangle in plan. UV coordinates follow the seat sweep.
    for q in range(4):
        for i in range(around):
            a = math.tau * (q + i / around) / 4.
            c, s = math.cos(a), math.sin(a)
            t = max(abs(c), abs(s), 1.e-6)
            norm = (abs(c / t)**7 + abs(s / t)**7)**(-1 / 7) / t
            perimeter.append((c * norm, s * norm))
    bands = [(.38, -.505), (.90, -.498), (.975, -.43), (1., -.26), (1., .23),
             (.995, .315), (1.006, .345), (1.004, .37), (.986, .385),
             (.952, .445), (.86, .49), (.55, .54), (.22, .555)]
    rings = []
    for r, h in bands:
        ring = []
        for x, y in perimeter:
            a = math.radians(angle_deg + half_deg * x * r)
            # The back slopes away from the sitter.
            rr = radius + .5 * depth * y * r + (.095 * h if back else 0.)
            p = (rr * math.sin(a), rr * math.cos(a), z + h * height)
            ring.append(bm.verts.new(p))
        if rings:
            prev = rings[-1]
            for k in range(len(ring)):
                bm.faces.new((prev[k-1], prev[k], ring[k], ring[k-1]))
        rings.append(ring)
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = link_mesh(name, bm, mat, smooth=False, uv_scale=1.5)
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


def build_custom_curved_sofa(scans: Path, out_root: Path):
    """Sculpted cream-linen curved L-sectional solarpunk sofa with solid oak plinth & teal throw pillows."""
    clear_scene()
    m_oak = make_prop_material('sofa_oak', 'timber', (0.76, 0.58, 0.40), 0.44, 0.0, scans, 'oak_veneer_01', 0.30)
    m_cream = make_prop_material('sofa_linen', 'linen', (0.90, 0.86, 0.79), 0.88, 0.0, scans, 'rough_linen', 0.45, 0.65)
    m_teal = make_prop_material('sofa_teal_pillow', 'teal', (0.11, 0.33, 0.32), 0.86, 0.0, scans, 'rough_linen', 0.48, 0.65)
    m_ochre = make_prop_material('sofa_ochre_pillow', 'linen', (0.76, 0.55, 0.30), 0.86, 0.0, scans, 'rough_linen', 0.48, 0.65)

    objs = []
    # Curved oak base platform + 6 tapered solid-oak legs (arc R = 2.65 m, 68 deg sweep, ~3.1 m span!)
    bm_oak = bmesh.new()
    n_arc = 24
    r_in, r_out = 2.05, 3.05
    ang0, ang1 = math.radians(-38.0), math.radians(38.0)
    base_b, base_t = [], []
    for i in range(n_arc + 1):
        a = ang0 + (ang1 - ang0) * (i / n_arc)
        ca, sa = math.cos(a), math.sin(a)
        base_b.append((bm_oak.verts.new((r_in * sa, r_in * ca, 0.14)), bm_oak.verts.new((r_out * sa, r_out * ca, 0.14))))
        base_t.append((bm_oak.verts.new((r_in * sa, r_in * ca, 0.24)), bm_oak.verts.new((r_out * sa, r_out * ca, 0.24))))
    for i in range(n_arc):
        bm_oak.faces.new((base_t[i][0], base_t[i][1], base_t[i + 1][1], base_t[i + 1][0]))
        bm_oak.faces.new((base_b[i][1], base_b[i][0], base_b[i + 1][0], base_b[i + 1][1]))
        bm_oak.faces.new((base_b[i][0], base_t[i][0], base_t[i + 1][0], base_b[i + 1][0]))
        bm_oak.faces.new((base_t[i][1], base_b[i][1], base_b[i + 1][1], base_t[i + 1][1]))
    bm_oak.faces.new((base_b[0][0], base_b[0][1], base_t[0][1], base_t[0][0]))
    bm_oak.faces.new((base_b[-1][1], base_b[-1][0], base_t[-1][0], base_t[-1][1]))
    # 8 tapered solid-oak feet
    for a_deg in (-34, -12, 12, 34):
        a = math.radians(a_deg)
        for rr in (r_in + 0.12, r_out - 0.12):
            res = bmesh.ops.create_cone(bm_oak, cap_ends=True, cap_tris=False, segments=12, radius1=0.022, radius2=0.036, depth=0.16)
            bmesh.ops.transform(bm_oak, matrix=Matrix.Translation((rr * math.sin(a), rr * math.cos(a), 0.08)), verts=res['verts'])
    bmesh.ops.recalc_face_normals(bm_oak, faces=bm_oak.faces)
    objs.append(link_mesh('sofa_oak_frame', bm_oak, m_oak, smooth=True, sharp_deg=35.0))

    # Four fitted arc modules share the same angle boundaries along the back and the seat.
    for i, a in enumerate((-27.0, -9.0, 9.0, 27.0)):
        objs.append(radial_cushion(f'sofa_seat_{i}', m_cream, a, 8.98, 2.45, .815, .357, .235))
        objs.append(radial_cushion(f'sofa_back_{i}', m_cream, a, 8.98, 2.94, .236, .553, .64, True))
    for side in (-1, 1):
        objs.append(radial_cushion(f'sofa_arm_{side}', m_cream, side * 37.85, 2.12,
                                    2.56, .968, .445, .404))

    for idx, (a_deg, p_mat, tilt) in enumerate([
        (-29., m_teal, (-19, 9, 20)), (-15., m_ochre, (-17, -11, 17)),
        (17., m_teal, (-20, 8, -14)), (29., m_ochre, (-15, -12, -38)),
    ]):
        a = math.radians(a_deg)
        rp = 2.658
        objs.append(tailored_pillow(
            f'sofa_pillow_{idx}', (.435, .420, .206), (rp * math.sin(a), rp * math.cos(a), .66),
            tilt, p_mat, seed=idx + 40))

    return export_prepared_prop('custom_curved_sofa', objs, out_root, pivot='bottom', max_tris=18000,
                                raw_source='bespoke:radial_linen_sofa', embed_images=False, scans_dir=scans)


def table_parts(scans: Path, outdoor=False):
    """Oval top with a continuous bullnose and turned, fluted oak supports."""
    m_oak = make_prop_material('dtable_oak', 'timber', (0.78, 0.60, 0.41), 0.40, 0.0, scans, 'oak_veneer_01', 0.28)
    bm = bmesh.new()

    def lathe(n, sections, sample):
        rings = []
        for z, size in sections:
            ring = [bm.verts.new((*sample(math.tau * k / n, size), z)) for k in range(n)]
            if rings:
                prev = rings[-1]
                for k in range(n):
                    bm.faces.new((prev[k-1], prev[k], ring[k], ring[k-1]))
            rings.append(ring)
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])

    def top(a, size):
        c, s = math.cos(a), math.sin(a)
        rx, ry = (.77, .535) if outdoor else (1.08, .54)
        return (rx * size * math.copysign(abs(c)**.85, c), ry * size * math.copysign(abs(s)**.85, s))

    lathe(64, [(.708, .953), (.719, .99), (.733, 1.), (.745, .995), (.752, .984)], top)
    # Continuous flutes become the pedestal itself. The bevel runs into a recessed foot.
    for sx in ((0.,) if outdoor else (-.56, .56)):
        def support(a, size):
            radius = size * (1.0 - .055 * (.5 + .5 * math.cos(20*a))**2)
            return (sx + (.32 if outdoor else .156) * radius * math.cos(a),
                    .26 * radius * math.sin(a))
        lathe(100, [(0., .86), (.038, .86), (.043, .99), (.056, 1.),
                    (.672, .814), (.700, .87), (.708, .87)], support)
    if not outdoor:
        bar = bmesh.ops.create_cube(bm, size=1.)
        bmesh.ops.transform(bm, matrix=Matrix.Translation((0, 0, .18)) @
                            Matrix.Diagonal((1.12, .065, .045, 1.0)), verts=bar['verts'])
        edges = {e for v in bar['verts'] for e in v.link_edges}
        bmesh.ops.bevel(bm, geom=list(edges), offset=.007, segments=2, affect='EDGES')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return [link_mesh('terrace_table' if outdoor else 'dining_table', bm, m_oak,
                      smooth=True, sharp_deg=42., uv_scale=.68)]


def chair_parts(scans: Path, outdoor=False):
    """The splayed posts end on the axis of the steam-bent bow and on the seat rails."""
    m_oak = make_prop_material('chair_oak', 'timber', (.78, .59, .39), .42, 0., scans, 'oak_veneer_01', .28)
    m_seat = make_prop_material('chair_linen', 'linen', (.89, .85, .78), .88, 0., scans, 'rough_linen', .44, .65)
    bm = bmesh.new()

    def bow(angle):
        a = math.radians(angle)
        return (.255 * math.sin(a), -.003 + .24 * math.cos(a), .674 + .129 * math.cos(a))

    bow_pts = [bow(k) for k in range(-120, 121, 6)]
    add_tube(bm, bow_pts, .022, segs=10)
    for side in (-1, 1):
        for front in (-1, 1):
            joint = bow(side * (114 if front < 0 else 54))
            points = [(side * .23, front * .215, 0), (side * .21, front * .186, .392), joint]
            add_tube(bm, points, [.0145, .020, .0165], segs=10)
        add_tube(bm, [(side * .222, -.20, .176), (side * .222, .20, .176)], .012, segs=8)
        add_tube(bm, [(side * .21, -.186, .39), (side * .21, .186, .39)], .018, segs=8)
        add_tube(bm, [(-.21, side * .186, .39), (.21, side * .186, .39)], .018, segs=8)

    # Level the splayed feet in the same plane as the wear pads.
    for vertex in bm.verts:
        if vertex.co.z < .01:
            vertex.co.z = 0.
    if not outdoor:
        add_tube(bm, [(0., .186, .39), (0., .208, .562), (0., .211, .604)],
                 [.019, .025, .022], segs=10)
        for side in (-1, 1):
            add_tube(bm, [(0., .211, .59), (side*.034, .214, .678), bow(side*24)],
                     [.022, .018, .014], segs=10)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    parts = [link_mesh('chair_frame', bm, m_oak, smooth=True, sharp_deg=48.),
             make_plump_cushion('chair_seat', (.444, .425, .076), (0., -.003, .433), (0, 0, 0),
                                m_seat, subsurf=1, puff=.016, crease_dimple=.003, seed=7)]
    if outdoor:
        # Fitted curved outer sling. Bound top and bottom lips hold the linen in the frame.
        sling = bmesh.new()
        rows = []
        for radial, h in [(.94, 0.), (1.012, 0.), (1.028, .04), (1.04, .52),
                          (1.018, .97), (.996, 1.), (.946, 1.), (.918, .964),
                          (.934, .48), (.914, .06)]:
            row = []
            for angle in range(-114, 115, 6):
                x, y, z = bow(angle)
                row.append(sling.verts.new((x * radial, y * radial, .404 + (z - .419) * h)))
            rows.append(row)
        for i, row in enumerate(rows):
            prev = rows[i-1]
            for k in range(1, len(row)):
                sling.faces.new((prev[k-1], row[k-1], row[k], prev[k]))
        for end in (0,-1):
            sling.faces.new([row[end] for row in rows])
        bmesh.ops.recalc_face_normals(sling, faces=sling.faces)
        parts.append(link_mesh('terrace_sling', sling, m_seat, sharp_deg=50., uv_scale=1.6))
    return parts


def build_custom_dining_table(scans: Path, out_root: Path):
    clear_scene()
    return export_prepared_prop('custom_dining_table', table_parts(scans), out_root, max_tris=5300,
                                raw_source='bespoke:fluted_oval_table', embed_images=False, scans_dir=scans)


def build_custom_dining_chair(scans: Path, out_root: Path):
    clear_scene()
    return export_prepared_prop('custom_dining_chair', chair_parts(scans), out_root, max_tris=3850,
                                raw_source='bespoke:wishbone_dining_chair', embed_images=False, scans_dir=scans)


def build_custom_terrace_set(scans: Path, out_root: Path):
    """Four open-air linen chairs flank a smaller oak pedestal table."""
    clear_scene()
    parts = table_parts(scans, outdoor=True)
    chair = chair_parts(scans, outdoor=True)
    for x, y in [(-1., -1.), (1., -1.), (-1., 1.), (1., 1.)]:
        placement = Matrix.Translation((.473 * x, .718 * y, 0.)) @ Matrix.Rotation(-math.atan2(.32*x, y), 4, 'Z')
        for piece in chair:
            inst = piece.copy()
            inst.data = piece.data.copy()
            inst.matrix_world = placement
            bpy.context.collection.objects.link(inst)
            parts.append(inst)
    for proto in chair:
        bpy.data.objects.remove(proto, do_unlink=True)
    return export_prepared_prop('custom_terrace_set', parts, out_root, max_tris=18500,
                                raw_source='bespoke:terrace_linen_sling_set', embed_images=False, scans_dir=scans)


def build_custom_platform_bed(scans: Path, out_root: Path):
    """Designer oak platform bed with Blender Cloth-simulated draped duvet, plump pillows & teal throw."""
    clear_scene()
    m_oak = make_prop_material('bed_oak', 'timber', (0.76, 0.58, 0.40), 0.42, 0.0, scans, 'oak_veneer_01', 0.28)
    m_sheet = make_prop_material('bed_sheet', 'linen', (0.94, 0.92, 0.88), 0.86, 0.0, scans, 'rough_linen', 0.32, 0.50)
    m_duvet = make_prop_material('bed_duvet', 'linen', (0.89, 0.85, 0.78), 0.90, 0.0, scans, 'rough_linen', 0.45, 0.62)
    m_teal = make_prop_material('bed_teal', 'teal', (0.11, 0.33, 0.32), 0.88, 0.0, scans, 'rough_linen', 0.48, 0.65)

    objs = []
    # Solid oak cantilevered platform base (2.06 x 2.22 m)
    bm_oak = bmesh.new()
    res = bmesh.ops.create_cube(bm_oak, size=1.0)
    bmesh.ops.transform(bm_oak, matrix=Matrix.Translation((0, 0, 0.21)) @ Matrix.Diagonal((2.06, 2.22, 0.16, 1.0)), verts=res['verts'])
    edges = list({e for v in res['verts'] for e in v.link_edges})
    bmesh.ops.bevel(bm_oak, geom=edges, offset=0.022, segments=3, affect='EDGES')
    # Recessed dark-oak floating plinth underneath
    res_p = bmesh.ops.create_cube(bm_oak, size=1.0)
    bmesh.ops.transform(bm_oak, matrix=Matrix.Translation((0, 0, 0.065)) @ Matrix.Diagonal((1.62, 1.82, 0.13, 1.0)), verts=res_p['verts'])
    bmesh.ops.recalc_face_normals(bm_oak, faces=bm_oak.faces)
    o_base = link_mesh('bed_oak_platform', bm_oak, m_oak, smooth=True, sharp_deg=35.0)
    objs.append(o_base)

    # Plump mattress (1.84 x 2.04 x 0.26 m)
    o_matt = make_plump_cushion('bed_mattress', (1.84, 2.04, 0.24), (0.0, 0.0, 0.40), (0, 0, 0),
                                m_sheet, subsurf=2, puff=0.024, crease_dimple=0.005, seed=3)
    objs.append(o_matt)

    # REAL Blender Cloth-simulated draped duvet across lower 2/3 of bed!
    # Add temporary collision modifier to mattress & platform so cloth drapes naturally over the edges!
    for col_o in (o_base, o_matt):
        col_mod = col_o.modifiers.new('Col', 'COLLISION')
        col_o.collision.thickness_outer = 0.012
        col_o.collision.cloth_friction = 18.0

    # Keep the flat pattern coordinates through the solve. All bedding panels are
    # cut on the same bias so both overhangs follow the actual mattress collision.
    nx, ny = 54, 38
    bm_duv = bmesh.new()
    rows = []
    for j in range(ny + 1):
        row = []
        for i in range(nx + 1):
            u, v = 2 * i / nx - 1., j / ny
            x, y = 1.22 * u, -1.265 + 1.725 * v
            # Rounded foot corners and broad pre-folds give the cloth slack to settle.
            corner = abs(u)**10 * (1.-v)**10
            x *= 1. - .09 * corner
            y += .105 * corner + .009 * math.sin(4.5*x + 1.4*v)
            z = .613 + .022 * math.sin(6*x + 3*y) * math.cos(8*y) + .008 * math.cos(15*x - 4*y)
            row.append(bm_duv.verts.new((x,y,z)))
            if i and j:
                bm_duv.faces.new((rows[-1][i-1], rows[-1][i], row[-1], row[-2]))
        rows.append(row)
    o_duv = link_mesh('_duvet_pattern', bm_duv, m_duvet, smooth=False)
    cl = o_duv.modifiers.new('Cloth', 'CLOTH')
    cl.settings.quality = 6
    cl.settings.mass = 0.45
    cl.settings.tension_stiffness = 12.0
    cl.settings.bending_stiffness = 1.2
    cl.collision_settings.use_collision = True
    cl.collision_settings.distance_min = 0.010

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 26
    for f in range(1, 27):
        scene.frame_set(f)

    # Bake cloth drape to mesh + add plush duvet thickness via Solidify + Subsurf!
    bpy.ops.object.select_all(action='DESELECT')
    o_duv.select_set(True)
    bpy.context.view_layer.objects.active = o_duv
    bpy.ops.object.modifier_apply(modifier=cl.name)
    pattern = o_duv.data
    surface = np.array([v.co[:] for v in pattern.vertices]).reshape(ny+1,nx+1,3)
    normals = np.array([v.normal[:] for v in pattern.vertices]).reshape(ny+1,nx+1,3)
    if normals[ny//2, nx//2, 2] < .95 or np.min(surface[...,2]) < .12:
        raise ValueError('Unstable bedding solve')
    bpy.data.objects.remove(o_duv, do_unlink=True)
    for collider in (o_base, o_matt):
        collider.modifiers.remove(collider.modifiers['Col'])

    def bedding_panel(name, xs, ys, material, fit, stripes=()):
        """Join upper and lower panels through a tapered hem. UVs follow the flat pattern."""
        bm = bmesh.new()
        flat_uv = {}
        panels = []
        uv = bm.loops.layers.uv.new('UVMap')
        for side in (-1,1):
            grid = []
            for j, v in enumerate(ys):
                row = []
                for i, u in enumerate(xs):
                    s = 2 * u - 1.
                    t = (v - ys[0]) / (ys[-1] - ys[0])
                    border = min(u * 2.44, (1.-u) * 2.44, v * 1.725 - ys[0]*1.725, (ys[-1]-v)*1.725)
                    col, line, height = fit(s, t, u, v, side, border)
                    xx = min(nx-1, int(col * nx))
                    yy = min(ny-1, int(line * ny))
                    fx, fy = col * nx - xx, line * ny - yy
                    def sample(data):
                        a = (1-fx)*data[yy, xx] + fx*data[yy, xx+1]
                        b = (1-fx)*data[yy+1, xx] + fx*data[yy+1, xx+1]
                        return (1-fy)*a + fy*b
                    n = sample(normals)
                    p = sample(surface) + n * (height / max(.3, np.linalg.norm(n)))
                    vertex = bm.verts.new(p)
                    row.append(vertex)
                    flat_uv[vertex] = (2.44 * u * 1.38, 1.725 * v * 1.38)
                    if i and j:
                        quad = (grid[-1][i-1], grid[-1][i], row[-1], row[-2])
                        face = bm.faces.new(quad if side>0 else tuple(reversed(quad)))
                        if (j-1) in stripes:
                            face.material_index = 1
                grid.append(row)
            panels.append(grid[0][:-1] + [r[-1] for r in grid[:-1]] +
                          list(reversed(grid[-1][1:])) + [r[0] for r in reversed(grid[1:])])
        for k in range(len(panels[0])):
            bm.faces.new((panels[0][k-1], panels[0][k], panels[1][k], panels[1][k-1]))
        for face in bm.faces:
            face.smooth = True
            for loop in face.loops:
                loop[uv].uv = flat_uv[loop.vert]
        bm.normal_update()
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        mesh.materials.append(material)
        if stripes:
            mesh.materials.append(m_sheet)
        return obj

    def cover(s, t, u, v, side, edge):
        taper = 1. - math.exp(-edge / .025)
        # Discreet quilting seams and slow cross-grain puckering.
        quilt = math.cos(5*math.pi*s)**16 + math.cos(7*math.pi*v)**14
        fold = .0038 * math.sin(12*s + 9*v) * math.cos(23*v - 3*s)
        loft = .002 + taper * (.024 + fold - .0032*quilt)
        return u, v, .016 + side * loft

    def cuff(s, t, u, v, side, edge):
        h = .046 + .012 * math.sin(math.pi * t) + .004 * math.sin(8*s + 4*t)
        return u, v + (1.-t) * .007 * math.sin(6*s), h + side * (.003 + .009*math.sin(math.pi*t))

    def throw(s, t, u, v, side, edge):
        # The blanket rests on the padded duvet and turns down its sides. The
        # edge slants gently across the foot, broken by two woven linen stripes.
        line = v + .018*s + .007*math.cos(5*s) + .005*math.sin(9*s+2*t)
        crease = .008 * (1. + math.sin(20*t + 1.8*math.cos(8*s)))
        crease += .006 * math.sin(11*s + 9*t) * math.cos(17*t)
        return u, line, .054 + crease + side * (.004 + .007 * min(1., edge / .035))

    span = np.linspace(0., 1., nx + 1)
    objs.append(bedding_panel('bed_cloth_duvet', span, np.linspace(0., 1., ny+1), m_duvet, cover))
    objs.append(bedding_panel('bed_turn_back', np.linspace(.009, .991, nx+1),
                               np.linspace(.853, .996, 8), m_sheet, cuff))
    throw_rows = [.066, .078, .088, .094, .098, .111, .13, .15, .17, .19, .21, .23,
                  .25, .27, .29, .31, .33, .349, .361, .365, .371, .381, .393]
    objs.append(bedding_panel('bed_teal_throw', np.linspace(.012,.988,nx+1), throw_rows,
                               m_teal, throw, stripes=(1,3,18,20)))
    for index, direction in enumerate((-1,1)):
        objs.append(tailored_pillow(f'bed_pillow_{index}', (.804, .486, .22),
                                    (direction*.443, .744, .689), (23, -3*direction, 3*direction),
                                    m_sheet, seed=index+11, upright=False))
        objs.append(tailored_pillow(f'bed_accent_{index}', (.494, .395, .208),
                                    (direction*.332, .398, .744), (-15, -7*direction, 7*direction),
                                    m_teal, seed=index+13))

    return export_prepared_prop('custom_platform_bed', objs, out_root, pivot='bottom', max_tris=32000,
                                raw_source='bespoke:cloth_platform_bed', embed_images=False, scans_dir=scans)


def build_custom_solarpunk_bicycle(scans: Path, out_root: Path):
    """High-detail solarpunk commuter bicycle (spoked 700c wheels, diamond frame, fork, drivetrain, saddle, handlebars)."""
    clear_scene()
    m_frame = make_prop_material('bike_frame_teal', 'teal', (0.07, 0.26, 0.26), 0.24, 0.75, scans, 'metal_plate_02', 0.08, 0.3)
    m_tire = make_prop_material('bike_rubber', 'rubber', (0.05, 0.055, 0.058), 0.78, 0.0)
    m_steel = make_prop_material('bike_chrome', 'satin_metal', (0.78, 0.80, 0.82), 0.20, 0.96)
    m_leather = make_prop_material('bike_leather', 'timber', (0.42, 0.23, 0.11), 0.45, 0.0, scans, 'fine_grained_wood', 0.20, 0.4)

    bm_fr = bmesh.new()
    bm_ti = bmesh.new()
    bm_st = bmesh.new()
    bm_le = bmesh.new()

    r_wheel = 0.345
    x_rear, x_front = -0.53, 0.53
    z_hub = r_wheel

    def add_wheel(cx):
        # Pneumatic tire torus + alloy rim
        segs_u, segs_v = 36, 12
        for bm_t, r_maj, r_min in [(bm_ti, r_wheel - 0.022, 0.022), (bm_st, r_wheel - 0.042, 0.012)]:
            rings = []
            for iu in range(segs_u):
                au = math.tau * iu / segs_u
                cu, su = math.cos(au), math.sin(au)
                ring = []
                for iv in range(segs_v):
                    av = math.tau * iv / segs_v
                    cv, sv = math.cos(av), math.sin(av)
                    x = cx + (r_maj + r_min * cv) * cu
                    y = r_min * sv
                    z = z_hub + (r_maj + r_min * cv) * su
                    ring.append(bm_t.verts.new((x, y, z)))
                rings.append(ring)
            for iu in range(segs_u):
                iun = (iu + 1) % segs_u
                for iv in range(segs_v):
                    ivn = (iv + 1) % segs_v
                    bm_t.faces.new((rings[iu][iv], rings[iun][iv], rings[iun][ivn], rings[iu][ivn]))
        # Hub cylinder + brake rotor
        res_h = bmesh.ops.create_cone(bm_st, cap_ends=True, cap_tris=False, segments=14, radius1=0.022, radius2=0.022, depth=0.10)
        bmesh.ops.transform(bm_st, matrix=Matrix.Translation((cx, 0, z_hub)) @ Matrix.Rotation(math.radians(90), 4, 'X'), verts=res_h['verts'])
        # 20 crisp tensioned steel spokes
        for sk in range(20):
            a = math.tau * sk / 20
            sy = 0.028 if (sk % 2 == 0) else -0.028
            p0 = (cx, sy, z_hub)
            p1 = (cx + (r_wheel - 0.044) * math.cos(a), 0.0, z_hub + (r_wheel - 0.044) * math.sin(a))
            add_tube(bm_st, [p0, p1], 0.0022, segs=4, cap=False)

    add_wheel(x_rear)
    add_wheel(x_front)

    # Classic diamond commuter frame geometry
    bb = Vector((-0.08, 0.0, 0.30))
    st_top = Vector((-0.24, 0.0, 0.80))
    ht_bot = Vector((0.36, 0.0, 0.72))
    ht_top = Vector((0.32, 0.0, 0.86))
    add_tube(bm_fr, [bb, st_top], 0.017, segs=10)        # Seat tube
    add_tube(bm_fr, [bb, ht_bot], 0.019, segs=10)        # Down tube
    add_tube(bm_fr, [st_top, ht_top], 0.016, segs=10)    # Top tube
    add_tube(bm_fr, [ht_bot, ht_top], 0.021, segs=10)    # Head tube
    for side in (-1, 1):
        # Rear triangle stays
        add_tube(bm_fr, [bb + Vector((0, side * 0.025, 0)), (x_rear, side * 0.055, z_hub)], 0.010, segs=8)
        add_tube(bm_fr, [st_top + Vector((0, side * 0.016, -0.03)), (x_rear, side * 0.055, z_hub)], 0.009, segs=8)
        # Curved front fork blades
        add_tube(bm_fr, [ht_bot + Vector((0, side * 0.025, 0)), (0.46, side * 0.052, 0.54), (x_front, side * 0.052, z_hub)], 0.012, segs=8)

    # Stem, curved swept handlebars & leather grips
    stem_top = Vector((0.28, 0.0, 1.00))
    add_tube(bm_st, [ht_top, stem_top, stem_top + Vector((0.06, 0, 0.02))], 0.013, segs=8)
    hbar = stem_top + Vector((0.06, 0, 0.02))
    for side in (-1, 1):
        add_tube(bm_st, [hbar, hbar + Vector((0.0, side * 0.16, 0.01)), hbar + Vector((-0.05, side * 0.24, 0.0))], 0.011, segs=8)
        add_tube(bm_le, [hbar + Vector((-0.05, side * 0.24, 0.0)), hbar + Vector((-0.11, side * 0.29, -0.01))], 0.016, segs=10)

    # Seatpost & contoured leather saddle
    add_tube(bm_st, [st_top, (-0.28, 0.0, 0.95)], 0.013, segs=8)
    o_sad = make_plump_cushion('bike_saddle', (0.26, 0.14, 0.045), (-0.29, 0.0, 0.97), (0, -3, 0),
                               m_leather, subsurf=1, puff=0.014, crease_dimple=0.002, seed=9)

    # Chainring, crank arms, pedals & chain!
    res_cr = bmesh.ops.create_cone(bm_st, cap_ends=True, cap_tris=False, segments=22, radius1=0.095, radius2=0.095, depth=0.008)
    bmesh.ops.transform(bm_st, matrix=Matrix.Translation((bb.x, 0.045, bb.z)) @ Matrix.Rotation(math.radians(90), 4, 'X'), verts=res_cr['verts'])
    add_tube(bm_st, [(bb.x, 0.045, bb.z + 0.090), (x_rear, 0.045, z_hub + 0.032)], 0.004, segs=6)
    add_tube(bm_st, [(bb.x, 0.045, bb.z - 0.090), (x_rear, 0.045, z_hub - 0.032)], 0.004, segs=6)
    add_tube(bm_st, [(bb.x, 0.055, bb.z), (bb.x + 0.14, 0.065, bb.z - 0.09)], 0.009, segs=8)
    add_tube(bm_st, [(bb.x, -0.055, bb.z), (bb.x - 0.14, -0.065, bb.z + 0.09)], 0.009, segs=8)

    # Axles, platform pedals and double parking stand transfer weight to the porch.
    add_tube(bm_st, [(bb.x, -.065, bb.z), (bb.x, .065, bb.z)], .014, segs=10)
    add_tube(bm_st, [(x_rear, .041, z_hub), (x_rear, .055, z_hub)], .034, segs=20)
    for side in (-1, 1):
        cx, cz = bb.x + side * .14, bb.z - side * .09
        add_tube(bm_st, [(cx, side*.061, cz), (cx, side*.17, cz)], .007, segs=8)
        pedal = bmesh.ops.create_cube(bm_ti, size=1.)
        bmesh.ops.transform(bm_ti, matrix=Matrix.Translation((cx, side*.126, cz)) @
                            Matrix.Diagonal((.088, .09, .022, 1.)), verts=pedal['verts'])
        edges = {e for v in pedal['verts'] for e in v.link_edges}
        bmesh.ops.bevel(bm_ti, geom=list(edges), offset=.004, segments=2, affect='EDGES')
        add_tube(bm_fr, [(-.19, side*.034, .309), (-.235, side*.075, .184), (-.275, side*.126, .008)],
                 [.012, .009, .008], segs=8)
        pad = bmesh.ops.create_cone(bm_ti, cap_ends=True, segments=10, radius1=.016, radius2=.012, depth=.015)
        bmesh.ops.transform(bm_ti, matrix=Matrix.Translation((-.275, side*.126, .0075)), verts=pad['verts'])
        # Brake lever and flexible line follow the stem into the nearest frame joint.
        add_tube(bm_st, [(.308, side*.193, 1.024), (.34, side*.207, .987),
                         (.308, side*.268, .978)], [.01,.006,.004], segs=8)
        route = [(.33, side*.202, 1.), (.403, side*.145, .984),
                 (.412, side*.067, .928), (.373, side*.034, .838),
                 (.37, side*.025, .742), (.45, side*.055, .581)]
        add_tube(bm_ti, route, .0038, segs=6)
    for bm in (bm_fr, bm_ti, bm_st, bm_le):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs = [
        link_mesh('bike_frame', bm_fr, m_frame, smooth=True, sharp_deg=50.0),
        link_mesh('bike_tires', bm_ti, m_tire, smooth=True, sharp_deg=60.0),
        link_mesh('bike_steel', bm_st, m_steel, smooth=True, sharp_deg=50.0),
        link_mesh('bike_grips', bm_le, m_leather, smooth=True, sharp_deg=50.0),
        o_sad,
    ]
    return export_prepared_prop('custom_solarpunk_bicycle', objs, out_root, pivot='bottom', max_tris=8200,
                                raw_source='bespoke:solarpunk_bicycle', embed_images=False, scans_dir=scans)


def turned_piece(bm, profile, segments=32, offset=(0., 0.)):
    """Revolve one lathe section, including the foot and the interior return."""
    rings = []
    for z, radius in profile:
        ring = [bm.verts.new((offset[0] + radius*math.cos(a), offset[1] + radius*math.sin(a), z))
                for a in np.linspace(0., math.tau, segments, endpoint=False)]
        if rings:
            prev = rings[-1]
            for k in range(segments):
                bm.faces.new((prev[k-1], prev[k], ring[k], ring[k-1]))
        rings.append(ring)
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def build_custom_lantern(scans: Path, out_root: Path):
    """Portable terrace lantern with a opal diffuser and a bent metal bail."""
    clear_scene()
    brass = make_prop_material('lantern_brass', 'bronze', (.39, .219, .087), .26, .86,
                               scans, 'metal_plate_02', .09, .45)
    opal = make_prop_material('lantern_opal', 'light', (1., .79, .53), .32)
    opal['city_emission'] = [1., .56, .215]
    opal['city_emission_strength'] = 4.
    bsdf = next(n for n in opal.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Emission Color'].default_value = (1., .56, .215, 1.)
    bsdf.inputs['Emission Strength'].default_value = 2.
    body, shade = bmesh.new(), bmesh.new()
    turned_piece(body, [(0., .064), (.004, .068), (.009, .068), (.013, .063), (.022, .063), (.026, .056)])
    turned_piece(shade, [(.025, .049), (.03, .052), (.049, .055), (.145, .055), (.173, .049), (.177, .045)])
    turned_piece(body, [(.172, .054), (.177, .058), (.182, .057), (.194, .039),
                         (.197, .026), (.211, .021), (.215, .015)])
    for a in np.linspace(0., math.tau, 6, endpoint=False):
        add_tube(body, [(r*math.cos(a), r*math.sin(a), z) for z,r in
                        [(.021,.058),(.085,.062),(.151,.059),(.178,.054)]], .0024, segs=6)
    arch = [(.064*math.cos(a), .0, .214 + .064*math.sin(a)) for a in np.linspace(0., math.pi, 16)]
    add_tube(body, [(.055,0.,.179), *arch, (-.055,0.,.179)], .003, segs=8)
    parts = [link_mesh('lantern_brass',body,brass), link_mesh('lantern_light',shade,opal)]
    return export_prepared_prop('custom_lantern', parts, out_root, raw_source='bespoke:opal_lantern',
                                embed_images=False, scans_dir=scans)


def build_custom_board(scans: Path, out_root: Path):
    """Routed oak prep board with a juice channel and rolled edges."""
    clear_scene()
    oak = make_prop_material('dtable_oak', 'timber', (.78,.60,.41), .40, 0., scans, 'oak_veneer_01', .28)
    bm = bmesh.new()
    rings = []
    for inset, z in [(.004,0.), (.001,.001), (0.,.004), (0.,.022), (.001,.025), (.004,.026),
                     (.011,.026), (.014,.024), (.017,.023), (.020,.024), (.023,.026)]:
        row = []
        for cx, cy, angle in [(1,1,0), (-1,1,90), (-1,-1,180), (1,-1,270)]:
            for a in np.linspace(math.radians(angle), math.radians(angle+90), 7):
                row.append(bm.verts.new((cx*.092 + (.03-inset)*math.cos(a),
                                         cy*.176 + (.03-inset)*math.sin(a), z)))
        if rings:
            for k in range(len(row)):
                bm.faces.new((rings[-1][k-1], rings[-1][k], row[k], row[k-1]))
        rings.append(row)
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    return export_prepared_prop('custom_board', [link_mesh('kitchen_board', bm, oak, uv_scale=1.5)],
                                out_root, raw_source='bespoke:routed_oak', embed_images=False, scans_dir=scans)


def build_custom_place_setting(scans: Path, out_root: Path):
    """A footed celadon plate and satin steel cutlery, origin at table level."""
    clear_scene()
    ceramic = make_prop_material('celadon', 'ceramic', (.55, .696, .628), .20)
    metal = make_prop_material('flatware', 'satin_metal', (.81,.82,.78), .265, .94)
    stone, cutlery = bmesh.new(), bmesh.new()
    turned_piece(stone, [(0., .076), (.003,.079), (.005,.079), (.006,.091),
                         (.011,.111), (.019,.124), (.021,.124), (.022,.120),
                         (.014,.104), (.010,.091), (.010,.080)], segments=40)
    # A shallow forged cross section gives both handles a clean reflected edge.
    def utensil(x, profile, fac=1.):
        rings = []
        for y, width, mid, depth, offset in profile:
            ring = [cutlery.verts.new((x+fac*offset + width*math.cos(a), y, mid-depth*math.sin(a)))
                    for a in np.linspace(0., math.tau, 8, endpoint=False)]
            if rings:
                for k in range(8):
                    cutlery.faces.new((rings[-1][k-1], rings[-1][k], ring[k], ring[k-1]))
            rings.append(ring)
        cutlery.faces.new(list(reversed(rings[0])))
        cutlery.faces.new(rings[-1])

    handle = [(-.103,.004,.004,.003,0.), (-.099,.009,.004,.004,0.),
              (-.066,.008,.004,.004,0.), (.006,.004,.008,.003,0.)]
    utensil(-.153, handle + [(.024,.005,.009,.002,0.), (.038,.012,.006,.002,0.), (.046,.013,.002,.002,0.)])
    for offset in (-.0105, -.0035, .0035, .0105):
        utensil(-.153, [(.045,.0024,.002,.0016,offset), (.062,.0021,.003,.0015,offset),
                         (.091,.0013,.007,.0008,offset)])
    utensil(.153, handle + [(.016,.006,.007,.002,0.), (.022,.010,.004,.002,-.004),
                            (.073,.010,.002,.002,-.004), (.097,.007,.002,.001,0.), (.106,.001,.002,.001,.003)])
    parts = [link_mesh('celadon', stone, ceramic, sharp_deg=50.),
             link_mesh('knife_fork', cutlery, metal, sharp_deg=65.)]
    return export_prepared_prop('custom_place_setting', parts, out_root,
                                raw_source='bespoke:celadon_service', embed_images=False, scans_dir=scans)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw', type=Path, default=RAW_BANK_DEFAULT)
    p.add_argument('--scans', type=Path, default=SCANS_DEFAULT)
    p.add_argument('--out', type=Path, default=RAW_BANK_DEFAULT / 'prepared')
    p.add_argument('--reuse-cc0', type=Path, help='Copy the original prepared scan GLBs after verifying their hashes')
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    a.out.mkdir(parents=True, exist_ok=True)

    if a.reuse_cc0:
        catalog = {}
        for pid, *_ in POLYHAVEN_CURATED:
            src = a.reuse_cc0 / pid
            dst = a.out / pid
            meta = json.loads((src / 'source.json').read_text(encoding='utf8'))
            if meta['id'] != pid or sha256_file(src / 'master.glb') != meta['master_sha256']:
                raise ValueError(f'Prepared prop source mismatch: {src}')
            if src.resolve() != dst.resolve():
                dst.mkdir(parents=True, exist_ok=True)
                for name in ('master.glb', 'source.json'):
                    shutil.copy2(src / name, dst / name)
            catalog[pid] = meta
    else:
        catalog = prepare_polyhaven_props(a.raw, a.out)

    print('=== Fitting furniture ===', flush=True)
    catalog['custom_curved_sofa'] = build_custom_curved_sofa(a.scans, a.out)
    catalog['custom_dining_table'] = build_custom_dining_table(a.scans, a.out)
    catalog['custom_dining_chair'] = build_custom_dining_chair(a.scans, a.out)
    catalog['custom_terrace_set'] = build_custom_terrace_set(a.scans, a.out)
    catalog['custom_platform_bed'] = build_custom_platform_bed(a.scans, a.out)
    catalog['custom_solarpunk_bicycle'] = build_custom_solarpunk_bicycle(a.scans, a.out)

    catalog['custom_lantern'] = build_custom_lantern(a.scans, a.out)
    catalog['custom_board'] = build_custom_board(a.scans, a.out)
    catalog['custom_place_setting'] = build_custom_place_setting(a.scans, a.out)
    (a.out / 'catalog.json').write_text(json.dumps(catalog, indent=2) + '\n', encoding='utf8')
    print(f'DONE: {len(catalog)} AAA props prepared -> {a.out}', flush=True)


if __name__ == '__main__':
    main()
