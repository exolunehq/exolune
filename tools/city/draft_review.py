"""Review renders of a generated draft or source, for the written defect inventory (docs/principes.md).

Fast Workbench renders in background Blender: textured and clay views all around, top, and close-ups in clay with
the mesh's own edges drawn over it. The draft's facade is the one Tripo turns towards +X; pass --front to change it.

usage: blender --background --factory-startup --python tools/city/draft_review.py -- <model.glb> --out <folder>
       [--front x|-y] [--close x,y,z ...] [--size 1280]
"""
import argparse
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('model', type=Path)
p.add_argument('--out', type=Path, required=True)
p.add_argument('--front', default='x', choices=['x', '-y'])
p.add_argument('--close', nargs='*', default=[], help='close-up targets as fractions of the bounding box, e.g. .5,0,.3')
p.add_argument('--size', type=int, default=1280)
a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
a.out.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(a.model))
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
points = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector([min(q[i] for q in points) for i in range(3)])
hi = Vector([max(q[i] for q in points) for i in range(3)])
centre, size = (lo + hi) / 2, hi - lo
span = max(size)
# The facade direction and its side, in model space.
f = Vector((1, 0, 0)) if a.front == 'x' else Vector((0, -1, 0))
s = Vector((0, 1, 0)) if a.front == 'x' else Vector((1, 0, 0))
up = Vector((0, 0, 1))

scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.render.resolution_x, scene.render.resolution_y = a.size, int(a.size * .5625)
scene.render.film_transparent = False
scene.display.shading.light = 'STUDIO'
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = 'BOTH'
scene.display.shading.show_shadows = True
scene.display.shading.background_type = 'VIEWPORT'
scene.display.shading.background_color = (.62, .64, .66)
scene.view_settings.view_transform = 'Standard'
cam_data = bpy.data.cameras.new('review')
cam = bpy.data.objects.new('review', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam


def shoot(name, eye, target, lens=40, color='TEXTURE'):
    scene.display.shading.color_type = color
    if color == 'SINGLE':
        scene.display.shading.single_color = (.55, .55, .53)
    cam.location = eye
    cam.rotation_euler = (target - eye).to_track_quat('-Z', 'Y').to_euler()
    cam_data.lens = lens
    cam_data.clip_start, cam_data.clip_end = span * .002, span * 20
    scene.render.filepath = str(a.out / f'{name}.png')
    bpy.ops.render.render(write_still=True)


d = span * 1.55
views = {'front': f, 'quarter': (f - s * .9).normalized(), 'quarter_other': (f + s * .9).normalized(),
         'back': -f, 'back_quarter': (-f + s * .9).normalized(), 'side': s}
for name, direction in views.items():
    eye = centre + direction * d + up * span * .32
    shoot(name, eye, centre, 40)
    if name in ('quarter', 'back_quarter'):
        shoot(name + '_clay', eye, centre, 40, 'SINGLE')
shoot('top', centre + up * d * 1.2 + f * span * .25, centre, 40)

# Close-ups: the clay surface with its own edges drawn over it, within a few metres of each target.
edges = bpy.data.materials.new('edges')
for i, spec in enumerate(a.close):
    fx, fy, fz = map(float, spec.split(','))
    target = Vector((lo.x + size.x * fx, lo.y + size.y * fy, lo.z + size.z * fz))
    radius = span * .09
    bm = bmesh.new()
    for o in meshes:
        tmp = bmesh.new()
        tmp.from_mesh(o.data)
        tmp.transform(o.matrix_world)
        doomed = [face for face in tmp.faces if (face.calc_center_median() - target).length > radius]
        bmesh.ops.delete(tmp, geom=doomed, context='FACES')
        mesh = bpy.data.meshes.new('crop')
        tmp.to_mesh(mesh)
        tmp.free()
        bm.from_mesh(mesh)
    wire = bpy.data.meshes.new('wire')
    bm.to_mesh(wire)
    bm.free()
    obj = bpy.data.objects.new('wire', wire)
    scene.collection.objects.link(obj)
    mod = obj.modifiers.new('wire', 'WIREFRAME')
    mod.thickness = span * .00035
    mod.use_replace = True
    eye = target + (f * .85 - s * .35 + up * .35).normalized() * radius * 1.6
    shoot(f'close{i}_clay', eye, target, 50, 'SINGLE')
    obj.hide_render = True
    shoot(f'close{i}', eye, target, 50, 'TEXTURE')
    obj.hide_render = False
    scene.display.shading.color_type = 'OBJECT'
    for o in meshes:
        o.color = (.55, .55, .53, 1)
    obj.color = (.05, .05, .05, 1)
    scene.render.filepath = str(a.out / f'close{i}_wire.png')
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(obj, do_unlink=True)
print('REVIEW', a.out, [round(v, 3) for v in size], sum(len(o.data.polygons) for o in meshes), 'faces', flush=True)
