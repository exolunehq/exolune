"""Fit prepared furniture to the generated house, then export its shared placement manifest.

The master, linked preview instances and CITYLIB1 all use the same metre-scale frames.
Use --no-render for assembly alone, --save-furnished to keep the assembled Blender file.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

PREPARED_BANK_DEFAULT = Path(r'G:/ExoluneAssets/prop-bank-cc0/prepared')
FLOOR_GROUND_Z = 0.600
FLOOR_UPPER_Z = 3.935


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Attach floor, tabletop, shelf, clamp and pendant props in their host frames."""
    placements = []

    def frame(x, y, z, angle):
        rotation = Matrix.Rotation(math.radians(angle), 3, 'Z')

        def point(dx=0., dy=0., dz=0.):
            p = Vector((x, y, z)) + rotation @ Vector((dx, dy, dz))
            return [round(v, 6) for v in p]
        return point

    def place(pid, point, yaw=0., scale=1.):
        placements.append(dict(prop=pid, pos=list(point), yaw_deg=yaw, scale=scale))

    def ceiling(x, y, z, scale):
        # The pendant's authored pivot is its top. Seat its rose into the first
        # physical overhead surface, including the recessed oak medallion.
        ray = Vector((x, y, z))
        direction = Vector((0, 0, 1))
        surfaces = [shell_bvh]
        deps = bpy.context.evaluated_depsgraph_get()
        for name in ('ceiling_oak_medallion', 'ceiling_led_halo'):
            obj = bpy.data.objects.get(name)
            if obj:
                surfaces.append(BVHTree.FromObject(obj, deps))
        hits = [tree.ray_cast(ray, direction, 4.)[0] for tree in surfaces]
        heights = [h.z for h in hits if h is not None]
        if not heights:
            raise ValueError(f'No ceiling above pendant ({x}, {y})')
        place('modern_ceiling_lamp_01', (x, y, min(heights) + .002), scale=scale)

    def porch(x, y):
        # The edge of the porch transitions from solid shell to the inset paving.
        # Read both surfaces so the tyres and pot actually touch the finish.
        surfaces = [shell_bvh]
        for name in ('entry_steps', 'terrace_deck'):
            obj = bpy.data.objects.get(name)
            if obj:
                surfaces.append(BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get()))
        hits = [tree.ray_cast((x, y, .94), (0., 0., -1.), .58)[0] for tree in surfaces]
        return x, y, max(pt.z for pt in hits if pt is not None)

    floor, upper = FLOOR_GROUND_Z, FLOOR_UPPER_Z
    # Leave the route through the open sliding bay and the stair landing clear.
    place('custom_curved_sofa', (-2.21, 1.965, floor), 16., .8)
    tea = frame(-1.85, .59, floor, 12.)
    place('coffee_table_round_01', tea(), 12., .90)
    tea_z = .491 * .9
    place('tea_set_01', tea(.04, -.04, tea_z), 28., .75)
    place('ceramic_vase_02', tea(-.29, .306, tea_z), 0., .68)
    place('mid_century_lounge_chair', (-.52, 1.04, floor), -62., .855)
    place('modern_arm_chair_01', (-3.35, -.05, floor), 132., .90)

    credenza = frame(-5.19, 3.80, floor, 31.)
    place('modern_wooden_cabinet', credenza(), 31., .85)
    shelf_top = .68014 * .85
    # The task lamp has a screw clamp. Slip the upper jaw over the outer edge.
    place('desk_lamp_arm_01', credenza(-.68, .237, shelf_top - .0885*.72), 211., .72)
    place('book_set_01', credenza(-.18, -.03, shelf_top), 31., .88)
    place('standing_picture_frame_01', credenza(.28, .02, shelf_top), -49., 1.)
    place('ceramic_vase_01', credenza(.68, -.02, shelf_top), 15., .85)

    # Local +Y spans the three cubbies. Shelf surfaces and 325 mm clear widths
    # are measured on the prepared mesh. No furnishing blocks the stair exit.
    shelves = frame(-6.835, 2.06, floor, -36.)
    place('wooden_display_shelves_01', shelves(), -36.)
    place('book_set_01', shelves(.008, -.35, .78971), 54., .54)
    place('ceramic_vase_03', shelves(.012, 0., 1.16464), 0., .72)
    place('potted_plant_04', shelves(.025, .35, 1.16464), 40., .85)
    place('ceramic_vase_02', shelves(.006, .35, .41345), 10., .71)
    place('wooden_bowl_01', shelves(.016, 0., .78971), 16., .79)

    dining = frame(-5.15, 1.35, floor, 18.)
    place('custom_dining_table', dining(), 18., .96)
    for x, y, yaw in [(-.59, -.711, 195.), (.015, -.742, 198.), (.608, -.713, 204.),
                      (-.59, .713, 22.), (0., .752, 15.), (.596, .715, 11.)]:
        place('custom_dining_chair', dining(x, y), yaw, .98)
    place('wooden_bowl_01', dining(-.18, .02, .752*.96), 18., .95)
    place('ceramic_vase_01', dining(.24, -.04, .752*.96), 42., .78)
    ceiling(-4.99, 1.40, 2.36, 1.05)
    ceiling(-1.55, 4.15, 2.36, .92)
    kitchen = frame(-1.55, 4.15, floor + .930, 5.)
    place('wooden_bowl_01', kitchen(-1., -.08), 20., .82)
    place('custom_board', kitchen(-.034, -.05), 2.)
    place('potted_plant_04', kitchen(1.035, .14), -30., .88)

    place('potted_plant_01', (-6.85, .45, floor), 35., .96)
    place('potted_plant_02', (-6.84, 1.17, floor), -45., .86)
    place('potted_plant_01', (-3.65, 5.10, floor), 115., .86)

    terrace = frame(-3.89, -3.52, floor, 15.)
    place('custom_terrace_set', terrace(), 15.)
    place('custom_lantern', terrace(.055, .0, .752), 12.)
    place('potted_plant_01', (-6.55, -3.25, floor), -25., .95)
    place('potted_plant_01', porch(.96, -1.42), 25., .94)
    place('potted_plant_02', (.345, -1.75, floor), -120., .85)
    place('custom_solarpunk_bicycle', porch(3.865, -3.08), 11., .955)

    # Cluster the rocks on the shoreline, clear of the runoff and step lights.
    for pid, x, y, z, yaw, size in [
        ('moss_rock_a', -8.64, -5.39, -.13, 61., .35),
        ('moss_rock_b', -5.31, -7.52, -.092, 112., .33),
        ('moss_rock_c', -4.46, -7.305, -.125, -53., .285),
        ('moss_rock_a', -3.25, -6.73, -.126, 163., .225),
        ('moss_rock_b', -7.79, -4.85, -.116, 65., .32),
        ('moss_rock_c', -4.08, -6.36, -.116, -110., .24),
        ('fern_a', -9.306, -5.793, -.02, 15., .95),
        ('fern_b', -4.879, -8.18, -.02, 140., 1.05),
        ('fern_a', -2.985, -7.24, -.018, -75., .92),
        ('fern_b', -3.531, -6.177, -.021, -20., .43),
        ('calathea_a', -8.25, -4.702, -.025, 55., 1.),
        ('calathea_b', -3.723, -6.863, -.018, -30., .92),
        ('fern_b', 3.49, -7.33, -.025, 40., .96),
        ('calathea_a', 4.25, -7.14, -.02, -110., .94),
    ]:
        place(pid, (x, y, z), yaw, size)

    # Only the sunlit lip of the valley receives planting.
    for pid, x, y, yaw, size in [
        ('calathea_a', -2.372, -2.114, 12., .94),
        ('fern_a', -2.06, -2.535, -35., 1.06),
        ('calathea_b', -1.78, -2.885, 45., .95),
        ('fern_b', -2.69, -2.504, -70., .63),
    ]:
        hit = shell_bvh.ray_cast((x, y, 4.42), (0., 0., -1.), 1.25)[0]
        if hit is None:
            raise ValueError(f'No roof under plant ({x}, {y})')
        place(pid, (x, y, hit.z - .028), yaw, size)

    # Each plate and its cutlery share the same local datum on the oval table.
    for side in (-1, 1):
        for x in (-.545, 0., .545):
            place('custom_place_setting', dining(x, .30 * side, .752*.96), 18. if side < 0 else 198.)

    head = frame(3.25, 1.05, upper, -22.)
    place('custom_platform_bed', head(0., -1.205), -22., .94)
    for side in (-1, 1):
        place('side_table_01', head(1.415 * side, -.776), -22., .96)
        place('desk_lamp_arm_01', head(1.446 * side, -.545, .55066*.96 - .0885*.62), 158., .62)
    place('ceramic_vase_02', head(1.282, -.843, .55066*.96), 0., .55)
    place('mid_century_lounge_chair', (5.35, -2.45, upper), 142., .86)
    reading = frame(4.35, -3.15, upper, -22.)
    place('modern_coffee_table_01', reading(), -22., .72)
    place('book_set_01', reading(.02, -.127, .39*.72), 68., .74)
    place('standing_picture_frame_01', reading(.002, .209, .39*.72), -32., .95)
    place('potted_plant_02', (2.61, -2.66, upper), 40., .88)
    place('potted_plant_02', (6.2, -1.35, upper), -110., .86)
    ceiling(3.15, -.85, 5.22, 1.05)

    # Coarse directional sky and interior-emission probes for the instanced meshes.
    lamps = [
        (Vector((-3.40, 1.65, 3.10)), 3.2),   # Living-room circular LED halo
        (Vector((-4.99, 1.40, 2.75)), 2.2),   # Dining pendant
        (Vector((-1.55, 4.15, 2.80)), 1.9),   # Kitchen island pendant
        (Vector((2.50, -1.65, 2.95)), 1.8),   # Covered porch LED arch
        (Vector((3.25, -0.45, 5.85)), 2.6),   # Upper bedroom pendant + headboard halo
        (Vector((1.90, 0.20, 4.55)), 1.2),    # Bed left lamp
        (Vector((4.60, -0.85, 4.55)), 1.2),   # Bed right lamp
        (Vector((5.95, -2.55, 2.15)), 1.6),   # Bicycle alcove LED cove
    ]
    # 16 Fibonacci upper-hemisphere sky probe directions
    sky_dirs = []
    for k in range(16):
        z = (k + 0.5) / 16.0
        r = math.sqrt(max(0.0, 1.0 - z * z))
        a = k * 2.399963229728653
        sky_dirs.append(Vector((r * math.cos(a), r * math.sin(a), z)))

    for p in placements:
        offset = -.712 if p['prop'] == 'modern_ceiling_lamp_01' else .42
        origin = Vector(p['pos']) + Vector((0., 0., offset * p['scale']))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 14.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.2) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 8.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.20 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.42 * dist * dist)
        p['sky_vis'] = round(sky_vis, 3)
        p['warm_lamp'] = round(min(1.65, warm), 3)
        p['ao'] = round(ao_val, 3)

    return placements


def render_furnished_review(out_dir: Path, samples=40, res=(1200, 800)):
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
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'

    world = bpy.data.worlds.new('FurnishedSky')
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new('ShaderNodeBackground')
    sky = nt.nodes.new('ShaderNodeTexSky')
    sky.sky_type = 'MULTIPLE_SCATTERING'
    sky.sun_elevation = math.radians(28.0)
    sky.sun_rotation = math.radians(135.0)
    bg.inputs['Strength'].default_value = 0.34
    out_w = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(sky.outputs['Color'], bg.inputs['Color'])
    nt.links.new(bg.outputs['Background'], out_w.inputs['Surface'])

    # Natural garden lawn plane
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=60.0)
    gm = bpy.data.meshes.new('_ReviewGround')
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new('_ReviewGround', gm)
    bpy.context.collection.objects.link(ground)
    gmat = bpy.data.materials.new('_GardenGrass')
    gmat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.11, 0.18, 0.06, 1.0)
    gmat.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.92
    ground.data.materials.append(gmat)

    temp_objs = [ground]
    for lname, loc, energy, radius in [
        ('_FL_Living', (-3.2, 1.4, 3.05), 420, 0.8),
        ('_FL_Dining', (-5.15, 1.35, 2.50), 260, 0.35),
        ('_FL_Kitchen', (-1.55, 4.15, 2.60), 220, 0.35),
        ('_FL_Porch', (2.6, -1.7, 2.95), 220, 0.45),
        ('_FL_Bed', (3.2, -0.5, 5.95), 340, 0.6),
        ('_FL_BedL', (1.85, 0.20, 4.55), 90, 0.18),
        ('_FL_BedR', (4.55, -0.85, 4.55), 90, 0.18),
        ('_FL_Alcove', (5.95, -2.55, 2.15), 140, 0.25),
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
        temp_objs.append(lo)

    cam_d = bpy.data.cameras.new('_FCam')
    cam = bpy.data.objects.new('_FCam', cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    temp_objs.append(cam)

    views = [
        ('01_hero_3quarter', (-10.2, -17.5, 3.4), (0.2, -0.4, 3.3), 34),
        ('02_front', (0.0, -20.5, 3.3), (0.0, 0.0, 3.5), 38),
        ('03_side_right', (19.5, -4.5, 3.8), (2.2, -0.6, 3.6), 38),
        ('04_back', (-1.5, 19.0, 3.8), (-0.4, 0.5, 3.4), 36),
        ('05_terrace_pond_closeup', (-8.2, -9.8, 1.80), (-4.0, -4.2, 0.85), 34),
        ('06_porch_bicycle_closeup', (1.4, -7.2, 1.90), (3.8, -1.6, 1.75), 30),
        ('07_living_sofa_tea_closeup', (-0.1, -1.6, 1.75), (-2.4, 1.35, 1.15), 28),
        ('08_dining_kitchen_closeup', (-7.0, -0.4, 1.85), (-2.6, 2.8, 1.45), 26),
        ('09_bedroom_cloth_bed', (0.7, -1.4, 5.15), (3.6, -0.4, 4.55), 26),
        ('10_bedroom_lounge_louvers', (1.9, 0.4, 5.15), (5.5, -2.5, 4.75), 26),
    ]
    for vname, pos, tgt, lens in views:
        cam.location = Vector(pos)
        cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
        cam_d.lens = lens
        scene.render.filepath = str(out_dir / f'{vname}.png')
        bpy.ops.render.render(write_still=True)

    for o in temp_objs:
        bpy.data.objects.remove(o, do_unlink=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--arch', type=Path, required=True, help='Folder containing master.blend + source.json')
    p.add_argument('--bank', type=Path, help='Prepared asset directory, by default beside the architectural source')
    p.add_argument('--out', type=Path, default=None, help='Output dir (defaults to --arch)')
    p.add_argument('--samples', type=int, default=36)
    p.add_argument('--res', default='1200x800')
    p.add_argument('--no-render', action='store_true')
    p.add_argument('--garden', action='store_true')
    p.add_argument('--save-furnished', action='store_true')
    p.add_argument('--no-preview-glb', action='store_true')
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
    sibling_bank = a.arch.resolve().parent / 'prepared'
    a.bank = (a.bank or (sibling_bank if sibling_bank.exists() else PREPARED_BANK_DEFAULT)).resolve()
    out_dir = (a.out or a.arch).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    rw, rh = [int(x) for x in a.res.split('x')]

    bpy.ops.wm.open_mainfile(filepath=str(a.arch / 'master.blend'))
    shell = bpy.data.objects.get('Tripo_Carved_Shell')
    if shell is None:
        raise RuntimeError('Missing Tripo_Carved_Shell in master.blend')
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    placements = build_prop_placements(shell_bvh)
    if a.garden:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import house_garden
        placements.extend(house_garden.prepare(a.bank, shell_bvh))
    # Bind this layout to its exact mesh and material parents. Do this before
    # publishing either manifest, including when a previous bank is reused.
    sources = {}
    for pid in sorted({item['prop'] for item in placements}):
        model = a.bank / pid
        source_file = model / 'source.json'
        meta = json.loads(source_file.read_text(encoding='utf8'))
        digest = sha256_file(model / 'master.glb')
        if meta['id'] != pid or digest != meta['master_sha256']:
            raise ValueError(f'Prepared prop source mismatch: {pid}')
        sources[pid] = dict(master_sha256=digest, source_sha256=sha256_file(source_file))
    props_doc = {
        'models': sources,
        'schema': 1,
        'prop_bank': str(a.bank),
        'count': len(placements),
        'placements': placements,
    }
    props_path = out_dir / 'props.json'
    props_path.write_text(json.dumps(props_doc, indent=2) + '\n', encoding='utf8')
    print(f'WROTE {props_path}: {len(placements)} AAA prop placements ({len({p["prop"] for p in placements})} unique models)', flush=True)

    # Record the layout after its complete source set has been checked.
    src_json_p = a.arch / 'source.json'
    if src_json_p.exists():
        src = json.loads(src_json_p.read_text(encoding='utf8'))
        src['props'] = str(props_path)
        src['props_sha256'] = sha256_file(props_path)
        scripts = [Path(__file__)]
        if a.garden:
            scripts.append(Path(house_garden.__file__))
        src.setdefault('tools', {}).update({script.name: sha256_file(script) for script in scripts})
        src_json_p.write_text(json.dumps(src, indent=2) + '\n', encoding='utf8')

    # Link every placement to its single imported prototype.
    proto_cache = {}
    total_prop_tris = 0
    for idx, item in enumerate(placements):
        pid = item['prop']
        if pid not in proto_cache:
            glb = a.bank / pid / 'master.glb'
            if not glb.exists():
                raise FileNotFoundError(f'Missing prepared prop GLB: {glb}')
            before = set(bpy.context.scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(glb))
            imported = [o for o in bpy.context.scene.objects if o not in before]
            meshes = [o for o in imported if o.type == 'MESH']
            # Flatten transforms & strip parent empties so instancing is clean
            bpy.ops.object.select_all(action='DESELECT')
            # Decorative props have one immutable resting pose in both deliverables.
            for o in meshes:
                o.animation_data_clear()
                o.select_set(True)
            bpy.context.view_layer.objects.active = meshes[0]
            bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            for o in imported:
                if o.type != 'MESH':
                    bpy.data.objects.remove(o, do_unlink=True)
            # Re-link bespoke scan textures if material_profiles specifies scans_dir
            pmeta_p = a.bank / pid / 'source.json'
            if pmeta_p.exists():
                pmeta = json.loads(pmeta_p.read_text(encoding='utf8'))
                sdir = Path(pmeta['scans_dir']) if pmeta.get('scans_dir') else None
                profs = pmeta.get('material_profiles') or {}
                if sdir and profs:
                    for o in meshes:
                        for slot in o.material_slots:
                            m = slot.material
                            if not m:
                                continue
                            base = m.name.split('.')[0]
                            prof = profs.get(m.name) or profs.get(base)
                            if prof and prof.get('scan') and (sdir / prof['scan']).is_dir():
                                nt = m.node_tree
                                bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                                if bsdf and not any(n.type == 'TEX_IMAGE' for n in nt.nodes):
                                    folder = sdir / prof['scan']
                                    diff_c = list(folder.glob('*diff_2k.*')) + list(folder.glob('*col_2k.*'))
                                    nor_c = list(folder.glob('*nor_gl_2k.*'))
                                    tc = nt.nodes.new('ShaderNodeTexCoord')
                                    tint = prof.get('tint', [1, 1, 1])
                                    if diff_c:
                                        tex = nt.nodes.new('ShaderNodeTexImage')
                                        tex.image = bpy.data.images.load(str(diff_c[0]), check_existing=True)
                                        nt.links.new(tc.outputs['UV'], tex.inputs['Vector'])
                                        mul = nt.nodes.new('ShaderNodeMix')
                                        mul.data_type = 'RGBA'
                                        mul.blend_type = 'MULTIPLY'
                                        mul.inputs['Factor'].default_value = 1.0
                                        mul.inputs['B'].default_value = (*tint, 1.0)
                                        nt.links.new(tex.outputs['Color'], mul.inputs['A'])
                                        nt.links.new(mul.outputs['Result'], bsdf.inputs['Base Color'])
                                    if nor_c and prof.get('normal_scale', 0) > 0:
                                        tn = nt.nodes.new('ShaderNodeTexImage')
                                        tn.image = bpy.data.images.load(str(nor_c[0]), check_existing=True)
                                        tn.image.colorspace_settings.name = 'Non-Color'
                                        nt.links.new(tc.outputs['UV'], tn.inputs['Vector'])
                                        nm = nt.nodes.new('ShaderNodeNormalMap')
                                        nm.inputs['Strength'].default_value = float(prof['normal_scale'])
                                        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
                                        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
            # Hide prototype originals out of scene collection (kept in memory for fast instancing)
            for o in meshes:
                bpy.context.collection.objects.unlink(o)
            proto_cache[pid] = meshes

        loc = Vector(item['pos'])
        yaw = math.radians(item['yaw_deg'])
        sc = float(item['scale'])
        M = Matrix.Translation(loc) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Diagonal((sc, sc, sc, 1.0))
        for k, proto in enumerate(proto_cache[pid]):
            dup = proto.copy()
            dup.animation_data_clear()
            dup.name = f'prop_{idx:02d}_{pid}_{k}'
            dup.matrix_world = M
            bpy.context.collection.objects.link(dup)
            dup.data.calc_loop_triangles()
            total_prop_tris += len(dup.data.loop_triangles)

    print(f'ASSEMBLED {len(placements)} AAA props ({total_prop_tris:,} prop tris on top of architectural shell!)', flush=True)

    if a.save_furnished:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / 'maison.blend'))

    if not a.no_render:
        render_furnished_review(out_dir / 'review-furnished', samples=a.samples, res=(rw, rh))

    if not a.no_preview_glb:
        prev_glb = out_dir / 'shell_house_aaa_preview.glb'
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.export_scene.gltf(
            filepath=str(prev_glb),
            export_format='GLB',
            use_selection=True,
            export_extras=False,
            export_animations=False,
            export_tangents=False,
            export_yup=True,
            export_cameras=False,
            export_lights=False,
            export_image_format='JPEG',
            export_image_quality=85,
        )
        print(f'WROTE FULL AAA PREVIEW GLB -> {prev_glb} ({prev_glb.stat().st_size / (1024*1024):.1f} MB)', flush=True)


if __name__ == '__main__':
    main()
