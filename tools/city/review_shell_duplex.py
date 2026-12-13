"""Light, export standalone GLB/blend, and render >= 10 Cycles inspection views of `shell_duplex`."""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_shell_duplex as bsd
import review_furnished as rf


def setup_accents():
    """Attach monocrystalline PV 8x8 shader and physical architectural glass shader."""
    solar = bpy.data.materials.get('solar')
    if solar and solar.node_tree:
        nt = solar.node_tree
        bs = nt.nodes.get('Principled BSDF')
        if bs and not any(n.type == 'TEX_IMAGE' for n in nt.nodes):
            tex = nt.nodes.new('ShaderNodeTexImage')
            tex.image = rf.pv_cells()
            nt.links.new(tex.outputs['Color'], bs.inputs['Base Color'])
            bs.inputs['Metallic'].default_value = 0.35
            bs.inputs['Roughness'].default_value = 0.20
            if 'Coat Weight' in bs.inputs:
                bs.inputs['Coat Weight'].default_value = 0.26
                bs.inputs['Coat Roughness'].default_value = 0.12

    glass = bpy.data.materials.get('arch_glass')
    if glass and glass.node_tree:
        bs = glass.node_tree.nodes.get('Principled BSDF')
        if bs:
            bs.inputs['Base Color'].default_value = (0.86, 0.95, 0.95, 1.0)
            if 'Transmission Weight' in bs.inputs:
                bs.inputs['Transmission Weight'].default_value = 0.90
            bs.inputs['Alpha'].default_value = 0.28
            bs.inputs['Roughness'].default_value = 0.035
        glass.use_backface_culling = False
        if hasattr(glass, 'surface_render_method'):
            glass.surface_render_method = 'BLENDED'


def export_standalone_glb(out: Path, profiles: dict):
    """Export Khronos-clean standalone `ShellDuplex.glb` (strips below-grade retaining plinth!)."""
    bpy.ops.object.select_all(action='SELECT')
    plinth = bpy.data.objects.get('foundation_plinth')
    if plinth:
        plinth.select_set(False)

    original = []
    for obj in list(bpy.context.selected_objects):
        if obj.type != 'MESH' or not any(p.loop_total > 4 for p in obj.data.polygons):
            continue
        original.append((obj, obj.data))
        obj.data = obj.data.copy()
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new('GLB triangulation', 'TRIANGULATE')
        mod.min_vertices = 5
        if hasattr(mod, 'keep_custom_normals'):
            mod.keep_custom_normals = True
        bpy.ops.object.modifier_apply(modifier=mod.name)

    active_profiles = {k: v for k, v in profiles.items() if k in bpy.data.materials}
    restore = rf.pack_materials(active_profiles)
    glb_path = out / 'ShellDuplex.glb'
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path), export_format='GLB', use_selection=True,
        export_yup=True, export_animations=False, export_lights=False,
        export_cameras=False, export_tangents=True, export_extras=False,
        export_image_format='JPEG', export_image_quality=95,
    )
    for nt, node, image, target, old_socket in restore:
        baked = node.image
        node.image = image
        nt.links.new(old_socket, target)
        bpy.data.images.remove(baked)
    for obj, mesh in original:
        copy = obj.data
        obj.data = mesh
        bpy.data.meshes.remove(copy)
    print(f"EXPORTED STANDALONE GLB -> {glb_path} ({glb_path.stat().st_size / (1024*1024):.1f} MB)", flush=True)


def setup_review_lighting(scene):
    """Setup thin-pane Schlick Fresnel glass (zero backface TIR!), fabric sheen, lawn ground, lights & Nishita sky."""
    glass = bpy.data.materials.get('arch_glass')
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get('Principled BSDF')
        if bs:
            # Thin architectural glass: use LayerWeight Facing (symmetric front/back, ZERO backface TIR!)
            bs.inputs['Base Color'].default_value = (0.86, 0.95, 0.96, 1.0)
            bs.inputs['Alpha'].default_value = 1.0
            bs.inputs['Metallic'].default_value = 0.0
            if 'Transmission Weight' in bs.inputs:
                bs.inputs['Transmission Weight'].default_value = 0.0
            bs.inputs['Roughness'].default_value = 0.03
            transparent = nt.nodes.new('ShaderNodeBsdfTransparent')
            transparent.inputs[0].default_value = (0.91, 0.965, 0.972, 1.0)
            lw = nt.nodes.new('ShaderNodeLayerWeight')
            lw.inputs['Blend'].default_value = 0.20
            mr = nt.nodes.new('ShaderNodeMapRange')
            mr.inputs['From Min'].default_value = 0.0
            mr.inputs['From Max'].default_value = 1.0
            mr.inputs['To Min'].default_value = 0.05
            mr.inputs['To Max'].default_value = 0.42
            nt.links.new(lw.outputs['Facing'], mr.inputs['Value'])
            mix = nt.nodes.new('ShaderNodeMixShader')
            nt.links.new(mr.outputs['Result'], mix.inputs[0])
            nt.links.new(transparent.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes['Material Output'].inputs['Surface'])

    for m in bpy.data.materials:
        if not m.users or not m.node_tree:
            continue
        bs = next((b for b in m.node_tree.nodes if b.type == 'BSDF_PRINCIPLED'), None)
        if not bs:
            continue
        if any(s in m.name.lower() for s in ('linen', 'pillow', 'bedding', 'throw', 'duvet', 'fabric')):
            if 'Sheen Weight' in bs.inputs:
                bs.inputs['Sheen Weight'].default_value = 0.24
                bs.inputs['Sheen Roughness'].default_value = 0.58

    # Natural garden ground plane (expanded for 12.50 m V6 footprint)
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=100.0)
    gm = bpy.data.meshes.new('_ReviewGround')
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new('_ReviewGround', gm)
    bpy.context.collection.objects.link(ground)
    gmat = bpy.data.materials.new('_GardenGround')
    nt = gmat.node_tree
    bs = nt.nodes['Principled BSDF']
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 2.4
    noise.inputs['Detail'].default_value = 6
    tc = nt.nodes.new('ShaderNodeTexCoord')
    nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.045, 0.085, 0.025, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.14, 0.20, 0.06, 1.0)
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bs.inputs['Base Color'])
    bs.inputs['Roughness'].default_value = 0.94
    ground.data.materials.append(gmat)

    # Photometric warm architectural lights scaled for V6 1.25x rooms & ceilings
    S = bsd.SCALE
    e_sc = S * S
    for title, pos, watts, radius in [
        ('L1_Left', (-5.45 * S, -0.25 * S, bsd.CEIL_L1_Z - 0.36), 140, 0.55),
        ('L1_Dining', (-1.15 * S, -0.85 * S, bsd.CEIL_L1_Z - 0.50), 145, 0.35),
        ('L1_Center', (1.50 * S, -0.35 * S, bsd.CEIL_L1_Z - 0.34), 220, 0.75),
        ('L1_Kitchen', (2.60 * S, 3.65 * S, bsd.CEIL_L1_Z - 0.45), 145, 0.35),
        ('L1_Entry', (5.40 * S, -2.85 * S, bsd.CEIL_L1_Z - 0.58), 110, 0.30),
        ('L2_Lounge', (0.35, 0.35, bsd.CEIL_L2_Z - 0.34), 210, 0.65),
        ('L2_Left', (-3.25 * S, 0.65 * S, bsd.CEIL_L2_Z - 0.40), 110, 0.40),
        ('L2_Door', (4.45 * S, -0.45 * S, bsd.CEIL_L2_Z - 0.55), 95, 0.30),
        ('L3_Penthouse', (3.85 * S, 2.95 * S, bsd.CEIL_L3_Z - 0.40), 195, 0.55),
        ('L3_BedL', (4.95 * S, 4.75 * S, bsd.FLOOR_L3_Z + 1.15), 35, 0.16),
        ('L3_BedR', (6.05 * S, 3.85 * S, bsd.FLOOR_L3_Z + 1.15), 35, 0.16),
    ]:
        light = bpy.data.lights.new(title, 'POINT')
        light.energy = watts * e_sc
        light.shadow_soft_size = radius * 1.20
        light.color = (1.0, 0.68, 0.36)
        obj = bpy.data.objects.new(title, light)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = pos
        obj.visible_glossy = False
        obj.visible_transmission = False

    world = bpy.data.worlds.new('DuplexSky')
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new('ShaderNodeBackground')
    sky = nt.nodes.new('ShaderNodeTexSky')
    sky.sky_type = 'MULTIPLE_SCATTERING'
    sky.sun_size = math.radians(1.6)
    sky.sun_rotation = math.radians(148.0)
    out_w = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(sky.outputs['Color'], bg.inputs['Color'])
    nt.links.new(bg.outputs['Background'], out_w.inputs['Surface'])
    return sky, bg


# (pos, target, lens_mm, sun_elev_deg, sun_rot_deg, exposure)
# Mandatory eye-level interior views at exact Exolune Walker::Eye = floor + 1.68 m!
EYE_L1 = round(bsd.FLOOR_L1_Z + 1.68, 3)   # 2.305 m
EYE_L2 = round(bsd.FLOOR_L2_Z + 1.68, 3)   # 6.080 m
EYE_D2 = round(bsd.DECK_L2_Z + 1.68, 3)    # 6.055 m
EYE_L3 = round(bsd.FLOOR_L3_Z + 1.68, 3)   # 9.330 m

VIEWS = {
    '01_hero_3quarter': ((-9.4, -31.8, 5.2), (0.4, 0.3, 5.75), 36, 28.0, 148.0, -1.55),
    '02_hero_dusk': ((-9.4, -31.8, 5.2), (0.4, 0.3, 5.75), 36, 2.5, 148.0, 0.15),
    '03_front_elevation': ((0.0, -34.4, 6.0), (0.0, 0.0, 6.0), 40, 26.0, 142.0, -1.50),
    '04_l1_eye_level_hall': ((5.1, -2.6, EYE_L1), (-1.5, 0.4, EYE_L1 - 0.18), 24, 24.0, 148.0, -0.35),
    '05_l2_eye_level_lounge': ((-3.6, 0.3, EYE_L2), (1.8, -0.3, EYE_L2 - 0.20), 24, 24.0, 148.0, -0.35),
    '06_l2_terrace_eye_level': ((8.4, -2.8, EYE_D2), (1.8, 0.2, EYE_D2 - 0.40), 28, 26.0, 145.0, -1.30),
    '07_l3_eye_level_penthouse': ((2.3, 2.3, EYE_L3), (5.8, 4.1, EYE_L3 - 0.16), 24, 24.0, 148.0, -0.35),
    '08_l3_penthouse_pv': ((-6.0, -17.8, 13.3), (4.4, 4.0, 9.5), 34, 28.0, 148.0, -1.55),
    '09_louvers_entry_closeup': ((9.8, -13.5, 2.55), (6.9, -2.5, 1.95), 34, 26.0, 140.0, -1.30),
    '10_rear_elevation': ((2.5, 30.6, 6.5), (0.6, 1.9, 5.9), 36, 28.0, 22.0, -1.50),
    '11_grazing_shell_curves': ((-23.0, -16.2, 7.2), (0.6, 1.0, 5.5), 38, 14.0, 118.0, -1.15),
    '12_stairs_eye_level': ((0.8, -1.5, EYE_L1), (-2.19, 4.31, EYE_L1 + 0.45), 24, 24.0, 148.0, -0.25),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blend', type=Path, required=True, help='Path to arch/maison.blend')
    parser.add_argument('--out', type=Path, required=True, help='Output directory for rendus + standalone GLB/blend')
    parser.add_argument('--views', default=','.join(VIEWS))
    parser.add_argument('--width', type=int, default=1440)
    parser.add_argument('--samples', type=int, default=64)
    parser.add_argument('--export', action='store_true')
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])

    args.out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(args.blend))
    bpy.data.orphans_purge(do_recursive=True)

    meta = json.loads((args.blend.parent / 'source.json').read_text(encoding='utf8'))
    for image in bpy.data.images:
        if not image.users or image.source != 'FILE' or image.packed_file:
            continue
        path = Path(bpy.path.abspath(image.filepath))
        if not path.is_file():
            path = Path(meta['scans_dir']) / path.parent.name / path.name
            if not path.is_file():
                raise FileNotFoundError(path)
            image.filepath = str(path)
            image.reload()

    setup_accents()
    if args.export:
        export_standalone_glb(args.out, meta['material_profiles'])

    scene = bpy.context.scene
    sky, bg = setup_review_lighting(scene)

    if args.save:
        bpy.ops.file.pack_all()
        blend_out = args.out / 'ShellDuplex.blend'
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_out), compress=True)
        print(f"SAVED STANDALONE BLEND -> {blend_out}", flush=True)

    shotnames = [s.strip() for s in args.views.split(',') if s.strip()]
    if not shotnames:
        return

    with bsd.gpu_lock('shell-duplex:render'):
        scene.render.engine = 'CYCLES'
        prefs = bpy.context.preferences.addons['cycles'].preferences
        try:
            prefs.compute_device_type = 'OPTIX'
            prefs.get_devices()
            for dev in prefs.devices:
                dev.use = (dev.type == 'OPTIX')
            scene.cycles.device = 'GPU' if any(d.use for d in prefs.devices) else 'CPU'
        except Exception:
            scene.cycles.device = 'CPU'
        scene.cycles.samples = args.samples
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 7
        scene.cycles.transparent_max_bounces = 12
        scene.cycles.sample_clamp_indirect = 7.0
        scene.cycles.adaptive_threshold = 0.015
        scene.render.image_settings.file_format = 'PNG'
        scene.render.resolution_percentage = 100
        scene.render.resolution_x = args.width
        scene.render.resolution_y = round(args.width / 1.78)
        scene.render.use_persistent_data = True
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Medium High Contrast'
        scene.render.film_transparent = False
        scene.render.image_settings.color_mode = 'RGB'

        cam_data = bpy.data.cameras.new('_DuplexReviewCam')
        cam = bpy.data.objects.new('_DuplexReviewCam', cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        for name in shotnames:
            pos, aim, lens, sun_el, sun_rot, exposure = VIEWS[name]
            cam.location = Vector(pos)
            cam.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
            cam_data.lens = lens
            sky.sun_elevation = math.radians(sun_el)
            sky.sun_rotation = math.radians(sun_rot)
            bg.inputs['Strength'].default_value = 0.32 if sun_el > 4.0 else 0.40
            scene.view_settings.exposure = exposure
            scene.render.filepath = str(args.out / f'{name}.png')
            print('RENDER', name, flush=True)
            bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
