"""Fitted garden assemblies from Exolune's generated, cooked ground-flora roles.

The roots share a local datum with the graded terrace. No imported garden
models or new vegetation roles. The same geometry is linked in all three views.
"""
from pathlib import Path
import hashlib
import json
import math
import random
import struct

import bpy
import numpy as np
from mathutils import Vector

BANK = Path(__file__).resolve().parents[2] / 'assets/banks/vegetation'
SEED = 401
PLANTS = ('grass_wood_arching', 'grass_meadow_upright', 'sorrel_wood_round',
          'flower_wood_anemone', 'flower_wood_violet', 'fern_wood_arching')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def foliage(name):
    """Reuse the production positions, bands, UVs and diffuse texture, Y-up to Z-up."""
    path = BANK / name / 'mesh.bin'
    data = path.read_bytes()
    magic, nv, ni, width, side, count = struct.unpack_from('<8s5I', data)
    if magic != b'FOLMESH1' or ni % 3 or width != side * count:
        raise ValueError(f'Unsupported foliage source {path}')
    v = np.frombuffer(data, '<f4', nv * 9, 52).reshape((-1, 9))
    faces = np.frombuffer(data, '<u4', ni, 52 + nv * 36).reshape((-1, 3))
    atlas = np.frombuffer(data, 'u1', offset=52 + nv * 36 + ni * 4).reshape(side, width, 4)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata((v[:, [0, 2, 1]] * [1, -1, 1]).tolist(), [], faces.tolist())
    mesh.update()
    uv = mesh.uv_layers.new(name='UVMap')
    uvs = v[faces.ravel(), 6:8].copy()
    uvs[:, 1] = 1 - uvs[:, 1]
    uv.data.foreach_set('uv', uvs.ravel())
    mesh.polygons.foreach_set('use_smooth', np.ones(len(faces), dtype=bool))
    mesh.polygons.foreach_set('material_index', v[faces[:, 0], 8].astype('i4'))
    for i in range(count):
        a = atlas[::-1, i*side:(i+1)*side, :].astype('f4') / 255
        image = bpy.data.images.new(f'{name}_colour_{i}', side, side, alpha=True)
        # A byte-backed Blender colour image takes sRGB values here.
        image.pixels.foreach_set(a.ravel())
        image.pack()
        mat = bpy.data.materials.new(f'garden_{name}_{i}')
        mat['city_material'] = 'flower' if name.startswith('flower') else 'leaf'
        nt = mat.node_tree
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = image
        shader = nt.nodes['Principled BSDF']
        nt.links.new(tex.outputs['Color'], shader.inputs['Base Color'])
        if np.any(a[:, :, 3] < .99):
            nt.links.new(tex.outputs['Alpha'], shader.inputs['Alpha'])
        shader.inputs['Roughness'].default_value = .73
        mesh.materials.append(mat)
    return mesh


def hanging_tray(mesh):
    """A woven support carrying decreasing clusters along the outside of the parapet."""
    verts, tris, uv = [], [], []
    coords = np.array([v.co[:] for v in mesh.vertices])
    faces = np.array([p.vertices[:] for p in mesh.polygons])
    uvs = [loop.uv[:] for loop in mesh.uv_layers[0].data]
    # The rail turns down over the lip and terminates inside the last crown.
    spine = [(0, .35, -.055), (0, .28, .075), (.01, .11, .075),
             (.015, -.04, .02), (-.015, -.075, -.09), (.01, -.09, -.20),
             (.03, -.098, -.31), (0, -.096, -.43), (.01, -.102, -.54)]
    for i, p in enumerate(spine):
        tangent = (Vector(spine[min(i+1, len(spine)-1)]) - Vector(spine[max(i-1, 0)])).normalized()
        cross = tangent.cross(Vector((1, 0, 0))).normalized()
        for k in range(5):
            a = math.tau * k / 5
            verts.append(tuple(Vector(p) + .007 * (Vector((math.cos(a), 0, 0)) + cross * math.sin(a))))
            if not i:
                continue
            j, l = (i-1)*5+k, (i-1)*5+(k+1)%5
            tris.extend([(j, l, l+5), (j, l+5, j+5)])
            uv.extend([(.125, .38)]*6)
    for i, p in enumerate(spine[1:]):
        a, t = i * 2.39996, min(2.6, max(0, i-1) * .54)
        c, s, u, v = math.cos(a), math.sin(a), math.cos(t), math.sin(t)
        rot = np.array([[c,-s,0], [s*u,c*u,-v], [s*v,c*v,u]])
        tris.extend((faces + len(verts)).tolist())
        verts.extend((coords @ rot.T * (.177 - .012*i) + p).tolist())
        uv.extend(uvs)
    out = bpy.data.meshes.new('hanging_sorrel')
    out.from_pydata(verts, [], tris)
    out.materials.append(mesh.materials[0])
    out.update()
    out.uv_layers.new(name='UVMap').data.foreach_set('uv', np.array(uv, dtype='f4').ravel())
    out.polygons.foreach_set('use_smooth', np.ones(len(tris), dtype=bool))
    return out


def save(bank, name, mesh, parent):
    dest = bank / name
    dest.mkdir(parents=True, exist_ok=True)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    path = dest / 'master.glb'
    bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                              export_extras=True, export_animations=False, export_image_format='AUTO')
    bounds = np.array(obj.bound_box)
    source = BANK / parent
    meta = dict(id=name, kind='interior_prop', source=str(source), triangles=len(mesh.polygons),
                seed=SEED, master_sha256=sha(path), script_sha256=sha(Path(__file__)),
                source_hashes={p.name:sha(p) for p in sorted(source.glob('*.bin'))},
                bounds_z_up=[bounds.min(0).tolist(), bounds.max(0).tolist()])
    (dest/'source.json').write_text(json.dumps(meta, indent=2)+'\n', encoding='utf8')
    bpy.data.objects.remove(obj, do_unlink=True)


def prepare(bank, shell_bvh):
    species = {}
    for parent in PLANTS:
        species[parent] = foliage(parent)
        save(bank, 'garden_'+parent, species[parent], parent)
    save(bank, 'garden_hanging', hanging_tray(species[PLANTS[2]]), PLANTS[2])
    bpy.data.orphans_purge(do_recursive=True)
    rng = random.Random(SEED)
    result = []

    def scatter(kind, x, y, z, height, angle=None):
        result.append(dict(prop='garden_'+kind, pos=[round(float(t),4) for t in (x,y,z)],
                           yaw_deg=round(rng.uniform(-180,180) if angle is None else angle, 2),
                           scale=round(height,4), sky_vis=.86 if z<1 else .68, warm_lamp=.05, ao=.89))

    # Spiral drifts share the flat graded pad. Preserve the rainwater lip,
    # spillway, full step width and the pedestrian approach.
    basin = bpy.data.objects['pond_stone_basin']
    floor = min(v.co.z for v in basin.data.vertices)
    rim = np.array([v.co[:] for v in basin.data.vertices if floor+.001 < v.co.z < -.02])
    if not len(rim):
        raise ValueError('Missing pond outer edge')
    center = rim[:, :2].mean(0)
    for k in range(11):
        a = 2.89 + .345*k
        way = np.array([math.cos(a), math.sin(a)])
        match = rim[np.argmax((rim[:,:2]-center)@way),:2]
        x, y = match + way*.06
        if y > -5 or y < -7.99:
            continue
        for j in range(7):
            u, v = x + rng.gauss(0,.17), y + rng.gauss(0,.125)
            if np.linalg.norm([u+6.48,v+5.73]) < .79:
                continue
            kind = rng.choice((0,0,1,2,3,4,5))
            h = (.28,.39,.18,.27,.25,.34)[kind] * rng.uniform(.72,1.3)
            scatter(PLANTS[kind],u,v,-.033,h)
    for x, y, radius, count in [(-3.32,-6.6,.65,22),(-1.72,-6.24,.81,26),(-.50,-6.33,.40,13),
                                 (3.40,-6.22,.61,20),(4.36,-5.70,.69,22),(5.43,-5.0,.62,21),
                                 (6.38,-4.56,.60,16),(7.52,-4.22,.74,12),(-8.66,-4.62,.65,17)]:
        for j in range(count):
            angle = j*2.39996
            r = radius*math.sqrt((j+.4)/count)
            u, v = x + math.cos(angle)*r, y + math.sin(angle)*r
            if -1.14 < u < 3.13 or math.hypot(u-x,v-y) < .05:
                continue
            kind = rng.choice((0,0,1,2,2,3,4,4,5))
            h = (.31,.42,.18,.27,.27,.38)[kind] * rng.uniform(.7,1.35)
            scatter(PLANTS[kind],u,v,-.033,h)
    for i in range(21):
        x = -2.59 + i*.133
        hit, normal, _, _ = shell_bvh.ray_cast((x,-8,3.55),(0,1,0),7)
        if hit is None:
            continue
        yaw = math.degrees(math.atan2(normal.x,-normal.y))
        z = 3.74 + .025*math.cos(3*x)
        size = rng.uniform(.53,1.35) * (.78+.28*math.sin(math.pi*i/20.))
        scatter('hanging',x,hit.y-.033,z,size,yaw)
        scatter(PLANTS[4 if i%3 else 3],x,hit.y+.14,z-.04,rng.uniform(.18,.31))
    return result
