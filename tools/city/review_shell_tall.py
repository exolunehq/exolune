"""Light, photograph (11 Cycles beauty/inspection angles), and export standalone GLB for `shell_tall`.

Holds the shared .gpu.lock before any Cycles OPTIX render!
Exports standalone `shell_tall.glb` (stripping foundation_plinth, packing textures, tangents)
and runs immutable `check_furnished_export.py --repair`.

Usage:
  blender -b <arch>/maison.blend -t 4 --python-exit-code 1 \
      -P tools/city/review_shell_tall.py -- \
      --out G:/ExoluneAssets/batiments-aaa-2026-12-12/shell_tall/v1/rendus \
      --width 1280 --samples 48 --export
"""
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
import build_shell_tall as bst
import check_furnished_export as cfe
import review_furnished as rf


def setup_accents():
    """Apply crisp 8x8 monocrystalline PV cell pattern and clean transparent Fresnel glass."""
    solar = bpy.data.materials.get('solar')
    if solar and solar.node_tree:
        nt = solar.node_tree
        bs = nt.nodes.get('Principled BSDF')
        if bs:
            tex = nt.nodes.new('ShaderNodeTexImage')
            tex.image = rf.pv_cells()
            nt.links.new(tex.outputs['Color'], bs.inputs['Base Color'])
            bs.inputs['Metallic'].default_value = 0.35
            bs.inputs['Roughness'].default_value = 0.20
            bs.inputs['Coat Weight'].default_value = 0.26
            bs.inputs['Coat Roughness'].default_value = 0.12

    glass = bpy.data.materials.get('arch_glass')
    if glass and glass.node_tree:
        bs = glass.node_tree.nodes.get('Principled BSDF')
        if bs:
            bs.inputs['Base Color'].default_value = (0.89, 0.96, 0.96, 1.0)
            bs.inputs['Transmission Weight'].default_value = 0.91
            bs.inputs['Alpha'].default_value = 0.26
            bs.inputs['Roughness'].default_value = 0.035
        glass.use_backface_culling = False
        glass.surface_render_method = 'BLENDED'


def export_standalone_glb(out: Path, profiles: dict):
    """Export standalone shell_tall.glb without below-grade foundation_plinth and repair tangents."""
    bpy.ops.object.select_all(action='SELECT')
    skirt = bpy.data.objects.get('foundation_plinth')
    if skirt:
        skirt.select_set(False)
    original = []
    for obj in bpy.context.selected_objects:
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
    glb_path = out / 'shell_tall.glb'
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path), export_format='GLB', use_selection=True,
        export_yup=True, export_animations=False, export_lights=False,
        export_cameras=False, export_tangents=True, export_extras=False,
        export_image_format='JPEG', export_image_quality=92,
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

    report = cfe.check(glb_path, repair=True)
    print(f'STANDALONE GLB {glb_path}: {json.dumps(report)}', flush=True)
    (out / 'export_check.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    return glb_path


def setup_studio_and_lighting(scene):
    """Prepare Fresnel transparent glass, natural grassy ground plane, and warm interior lights."""
    glass = bpy.data.materials.get('arch_glass')
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes['Principled BSDF']
        bs.inputs['Base Color'].default_value = (0.86, 0.94, 0.95, 1.0)
        bs.inputs['Alpha'].default_value = 1.0
        bs.inputs['Metallic'].default_value = 0.0
        bs.inputs['Transmission Weight'].default_value = 0.0
        bs.inputs['Roughness'].default_value = 0.025
        transparent = nt.nodes.new('ShaderNodeBsdfTransparent')
        transparent.inputs[0].default_value = (0.94, 0.978, 0.985, 1.0)
        # Backface-safe thin-pane architectural glass reflection (LayerWeight avoids TIR opaque white mirror!)
        lw = nt.nodes.new('ShaderNodeLayerWeight')
        lw.inputs['Blend'].default_value = 0.14
        mr = nt.nodes.new('ShaderNodeMapRange')
        mr.clamp = True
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
        if any(s in m.name.lower() for s in ('linen', 'pillow', 'fabric')):
            bs.inputs['Sheen Weight'].default_value = 0.24
            bs.inputs['Sheen Roughness'].default_value = 0.58

    # Natural textured garden lawn plane at Z = 0.0
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=120.0)
    gm = bpy.data.meshes.new('_ReviewGround')
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new('_ReviewGround', gm)
    bpy.context.collection.objects.link(ground)
    gmat = bpy.data.materials.new('_GardenGround')
    nt_g = gmat.node_tree
    bs_g = nt_g.nodes['Principled BSDF']
    noise = nt_g.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 2.4
    noise.inputs['Detail'].default_value = 6
    tc = nt_g.nodes.new('ShaderNodeTexCoord')
    nt_g.links.new(tc.outputs['Object'], noise.inputs['Vector'])
    ramp = nt_g.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.045, 0.075, 0.024, 1.0)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.145, 0.195, 0.055, 1.0)
    nt_g.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    nt_g.links.new(ramp.outputs['Color'], bs_g.inputs['Base Color'])
    bs_g.inputs['Roughness'].default_value = 0.94
    ground.data.materials.append(gmat)

    # Warm photometric interior lighting scaled cleanly to V8 1.22x dimensions
    S = bst.SCALE
    e_sc = S * S
    for title, pos, watts, radius in [
        ('PavSofa',   (-4.90 * S,  0.20 * S, 2.85 * S), 240 * e_sc, 0.70 * S),
        ('PavDining', (-2.15 * S, -1.25 * S, 2.65 * S), 240 * e_sc, 0.55 * S),
        ('PavRear',   (-1.20 * S,  3.80 * S, 2.75 * S), 180 * e_sc, 0.55 * S),
        ('PavEast',   ( 1.20 * S,  1.20 * S, 2.65 * S), 150 * e_sc, 0.45 * S),
        ('Entry',     ( 2.55 * S, -4.20 * S, 2.65 * S), 140 * e_sc, 0.35 * S),
        ('TowerL1',   ( 6.75 * S, -5.65 * S, 2.35 * S), 190 * e_sc, 0.55 * S),
        ('TowerL2',   ( 6.75 * S, -5.50 * S, 4.75 * S), 260 * e_sc, 0.60 * S),
        ('TowerL3',   ( 6.75 * S, -5.50 * S, 7.70 * S), 290 * e_sc, 0.65 * S),
    ]:
        ld = bpy.data.lights.new(title, 'POINT')
        ld.energy = watts
        ld.shadow_soft_size = radius
        ld.color = (1.0, 0.66, 0.35)
        lo = bpy.data.objects.new(title, ld)
        lo.location = pos
        lo.visible_glossy = False
        lo.visible_transmission = False
        scene.collection.objects.link(lo)

    world = bpy.data.worlds.new('ReviewSky')
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    sky = nt.nodes.new('ShaderNodeTexSky')
    sky.sky_type = 'MULTIPLE_SCATTERING'
    sky.sun_size = math.radians(1.6)
    bg = nt.nodes.new('ShaderNodeBackground')
    out_w = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(sky.outputs[0], bg.inputs['Color'])
    nt.links.new(bg.outputs['Background'], out_w.inputs['Surface'])
    return sky, bg


# V8 1.22x exterior hero cameras + MANDATORY Exolune Walk Mode eye-level (Z = floor + 1.68 m) interior views!
_S = bst.SCALE
_EYE_F1 = round(bst.FLOOR_1_OAK + 1.68, 3)   # 2.029 m (Ground Pavilion & Tower L1 eye height)
_EYE_F2 = round(bst.FLOOR_2_Z + 1.68, 3)     # 5.145 m (Tower L2 study eye height)
_EYE_F3 = round(bst.FLOOR_3_OAK + 1.68, 3)   # 8.370 m (Tower L3 observatory eye height)

# (pos, target, lens_mm, sun_elev_deg, sun_rot_deg, exposure)
VIEWS = {
    '01_hero_front':          ((  0.2 * _S, -26.8 * _S,  3.8 * _S), ( 0.4 * _S, -2.0 * _S, 4.1 * _S), 40, 28, 148, -1.55),
    '02_hero_dusk':           (( -1.5 * _S, -26.8 * _S,  3.6 * _S), ( 0.4 * _S, -2.0 * _S, 4.1 * _S), 40,  1.8, 152,  0.15),
    '03_hero_3quarter':       ((-12.5 * _S, -22.8 * _S,  4.2 * _S), ( 0.5 * _S, -1.8 * _S, 4.1 * _S), 35, 26, 142, -1.50),
    '04_rear_elevation':      ((  0.5 * _S,  25.8 * _S,  4.6 * _S), ( 0.2 * _S,  0.5 * _S, 4.1 * _S), 38, 28,  28, -1.45),
    '05_roof_pv_grazing':     (( -9.5 * _S, -21.8 * _S, 16.5 * _S), ( 0.8 * _S, -1.8 * _S, 4.2 * _S), 34, 22, 138, -1.65),
    '06_saddle_louvers':      ((  1.0 * _S, -14.2 * _S,  5.6 * _S), ( 2.4 * _S, -4.3 * _S, 5.7 * _S), 46, 26, 144, -1.45),
    '07_entry_door_bay':      ((  2.0 * _S, -12.4 * _S,  bst.FLOOR_1_Z + 1.68), ( 2.3 * _S, -3.5 * _S, bst.FLOOR_1_Z + 1.45), 32, 24, 152, -1.20),
    '08_interior_pavilion':   (( -6.6 * _S,  -1.8 * _S,  _EYE_F1), (-0.4 * _S,  0.4 * _S, _EYE_F1 - 0.08), 24, 24, 145, -0.45),
    '09_interior_tower_l2':   ((  4.7 * _S,  -6.7 * _S,  _EYE_F2), ( 7.8 * _S, -5.2 * _S, _EYE_F2 - 0.14), 22, 24, 145, -0.35),
    '10_interior_tower_l3':   ((  4.6 * _S,  -6.5 * _S,  _EYE_F3), ( 7.8 * _S, -5.6 * _S, _EYE_F3 - 0.18), 22, 24, 145, -0.35),
    '11_staircase_tower_l1':  ((  7.5 * _S,  -7.0 * _S,  _EYE_F1), ( 5.9 * _S, -3.7 * _S, _EYE_F1 + 0.45), 22, 24, 145, -0.25),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--views', default=','.join(VIEWS))
    parser.add_argument('--width', type=int, default=1280)
    parser.add_argument('--samples', type=int, default=48)
    parser.add_argument('--export', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    bpy.data.orphans_purge(do_recursive=True)

    meta = json.loads((Path(bpy.data.filepath).parent / 'source.json').read_text(encoding='utf8'))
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
        export_standalone_glb(out, meta['material_profiles'])

    sky, bg = setup_studio_and_lighting(scene)
    cam_d = bpy.data.cameras.new('_ReviewCam')
    cam = bpy.data.objects.new('_ReviewCam', cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam

    shotnames = [v.strip() for v in args.views.split(',') if v.strip() and v.strip().lower() != 'none']
    if not shotnames:
        return
    with bst.gpu_lock('shell-tall-render'):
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
        scene.cycles.transmission_bounces = 6
        scene.cycles.transparent_max_bounces = 10
        scene.cycles.sample_clamp_indirect = 7.0
        scene.cycles.adaptive_threshold = 0.015
        scene.render.image_settings.file_format = 'PNG'
        scene.render.image_settings.color_mode = 'RGB'
        scene.render.resolution_percentage = 100
        scene.render.resolution_x = args.width
        scene.render.resolution_y = round(args.width / 1.75)
        scene.render.use_persistent_data = True
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Medium High Contrast'

        for name in shotnames:
            pos, aim, lens, sun_el, sun_rot, exp = VIEWS[name]
            cam.location = Vector(pos)
            cam.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
            cam_d.lens = lens
            sky.sun_elevation = math.radians(sun_el)
            sky.sun_rotation = math.radians(sun_rot)
            bg.inputs['Strength'].default_value = 0.34 if sun_el > 4.0 else 0.40
            scene.view_settings.exposure = exp
            scene.render.filepath = str(out / f'{name}.png')
            print('RENDER', name, flush=True)
            bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
