"""Transfer furniture visibility to UV1 alpha and reconcile smooth chart edges.

Run after assembly and before materials.py:
blender -b <arch>/maison.blend --python-exit-code 1 --python tools/city/furnished_contacts.py

The source bake stays intact. Only UV seam footprints and confirmed sky
outliers in thin charts may change RGB.
All rays test the actual prop instances in the assembled file. No camera,
solar direction or current direct shadow is baked.
"""
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lightmap_seams
from hero_shell_tripo import sha256_file, write_png

RANGE_M = 1.05
RAYS = 48


def checked(path, expected):
    if sha256_file(path) != expected:
        raise ValueError(f'Contact source hash changed: {path}')
    return path


def mesh_arrays(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    coords = np.empty((len(mesh.vertices), 3), 'f4')
    mesh.vertices.foreach_get('co', coords.ravel())
    indices = np.empty((len(mesh.loop_triangles), 3), 'i4')
    mesh.loop_triangles.foreach_get('vertices', indices.ravel())
    matrix = np.asarray(obj.matrix_world)
    return coords @ matrix[:3, :3].T + matrix[:3, 3], indices


def prop_tree(instances, placements):
    vertices, triangles, seen = [], [], set()
    for obj in instances:
        index = int(obj.name.split('_')[1])
        item = placements[index]
        scale = item['scale']
        expected = (Matrix.Translation(Vector(item['pos']))
                    @ Matrix.Rotation(math.radians(item['yaw_deg']), 4, 'Z')
                    @ Matrix.Diagonal((scale, scale, scale, 1)))
        if not np.allclose(obj.matrix_world, expected, atol=1e-5, rtol=0):
            raise ValueError(f'Placed transform differs from props.json: {obj.name}')
        seen.add(index)
        p, faces = mesh_arrays(obj)
        triangles.extend((faces + len(vertices)).tolist())
        vertices.extend(p.tolist())
    if not seen or len(seen) != len(placements):
        raise ValueError('The blend does not contain every prop placement')
    return BVHTree.FromPolygons(vertices, triangles, all_triangles=True)


def receivers(meshes, size):
    """Rasterise the same UV1 triangles seen by cook.py at texel centres."""
    xyz = np.zeros((size, size, 3), 'f4')
    normals = np.zeros_like(xyz)
    conflicts = np.zeros((size, size), bool)
    seams = []
    for obj in meshes:
        mesh = obj.data
        layer = mesh.uv_layers.get('UVLightmap')
        if layer is None or any(m and m.get('city_material') in ('arch_glass', 'arch_water')
                                for m in mesh.materials):
            continue
        seams.append(lightmap_seams.smooth_seams(mesh, size))
        p, faces = mesh_arrays(obj)
        uv = np.empty((len(mesh.loops), 2), 'f4')
        layer.data.foreach_get('uv', uv.ravel())
        uv[:, 1] = 1.0 - uv[:, 1]
        uv = uv * size - .5
        loops = np.empty_like(faces)
        mesh.loop_triangles.foreach_get('loops', loops.ravel())
        tri_uv = uv[loops]
        first = np.maximum(0, np.ceil(tri_uv.min(axis=1)).astype(int))
        last = np.minimum(size - 1, np.floor(tri_uv.max(axis=1)).astype(int))
        for i in np.flatnonzero(np.all(last >= first, axis=1)):
            (x0, y0), (x1, y1) = first[i], last[i]
            a, b, c = tri_uv[i]
            u, v = b - a, c - a
            det = u[0] * v[1] - u[1] * v[0]
            if abs(det) < 1e-6:
                continue
            y, x = np.ogrid[y0:y1+1, x0:x1+1]
            s = ((x - a[0]) * v[1] - (y - a[1]) * v[0]) / det
            t = ((y - a[1]) * u[0] - (x - a[0]) * u[1]) / det
            mask = (s >= 0) & (t >= 0) & (s + t <= 1)
            if not mask.any():
                continue
            p0, p1, p2 = p[faces[i]]
            face = np.cross(p1 - p0, p2 - p0)
            norm = np.linalg.norm(face)
            if norm < 1e-9:
                continue
            points = p0 + s[mask, None]*(p1 - p0) + t[mask, None]*(p2 - p0)
            box = np.s_[y0:y1+1, x0:x1+1]
            # A shared edge may rasterise twice at the same physical point.
            # Distant surfaces on the same texel require a new unwrap.
            occupied = np.any(normals[box][mask] != 0, axis=1)
            if occupied.any():
                conflicts[box][mask] |= occupied & (np.sum((xyz[box][mask] - points)**2, axis=1) > .001**2)
            xyz[box][mask] = points
            normals[box][mask] = face / norm
    return xyz, normals, np.concatenate(seams), int(conflicts.sum())


def visibility(xyz, normals, tree):
    # Cosine-weighted hemisphere. Weight each occluder by distance and let
    # grazing contacts darken the foot without stamping a hard outline.
    rays = []
    for i in range(RAYS):
        r = math.sqrt((i + .5) / RAYS)
        angle = i * 2.399963229728653
        rays.append((r * math.cos(angle), r * math.sin(angle), math.sqrt(1 - r*r)))
    valid = np.any(normals != 0, axis=-1)
    result = np.ones(valid.shape, dtype='f4')
    xaxis, zaxis = Vector((1, 0, 0)), Vector((0, 0, 1))
    for y, x in zip(*np.nonzero(valid)):
        n = Vector(normals[y, x])
        origin = Vector(xyz[y, x]) + n * .001
        if tree.find_nearest(origin, RANGE_M)[0] is None:
            continue
        u = n.cross(xaxis if abs(n.z) > .9 else zaxis).normalized()
        v = n.cross(u)
        blocked = 0.
        for dx, dy, dz in rays:
            distance = tree.ray_cast(origin, u*dx + v*dy + n*dz, RANGE_M)[3]
            if distance is not None:
                w = distance / RANGE_M
                blocked += (1 - w)**2 * (1 + 2*w)
        result[y, x] = 1 - blocked / RAYS

    # Reduce sampling noise only between neighbours on the same surface.
    # Fill the UV gutters for bilinear filtering. Never wrap across the image.
    for fill in (False, True, True, True):
        weighted = np.where(valid, result*4., 0.)
        weights = valid.astype('f4') * 4
        for axis in (0, 1):
            for step in (-1, 1):
                neighbours = np.roll(valid, step, axis)
                if axis:
                    neighbours[:, 0 if step == 1 else -1] = False
                else:
                    neighbours[0 if step == 1 else -1, :] = False
                other = np.roll(result, step, axis)
                if not fill:
                    neighbours &= np.sum((xyz - np.roll(xyz, step, axis))**2, axis=-1) < .08**2
                    neighbours &= np.abs(result - other) < .20
                weighted += other * neighbours
                weights += neighbours
        update = (~valid if fill else valid) & (weights > 0)
        result[update] = weighted[update] / weights[update]
        if fill:
            valid |= update
    return np.rint(result * 255).astype('u1')


def repair_thin_charts(rgba, shell, skin, xyz, normals):
    """Check sky loss at the edge of narrow lightmap charts in world space.

    A sliver can cover a texel centre without covering the bake footprint.
    Compare only with the nearby tangent sheet. Trace the same white sky
    and ground as the bake before trusting a reconstructed irradiance.
    """
    from mathutils.kdtree import KDTree
    if not skin:
        return dict(checked=0, repaired=0)
    mask = np.any(receivers(skin,len(rgba))[1] != 0,axis=2)
    if not mask.any():
        return dict(checked=0, repaired=0)
    # A thin island has few samples in a 3x3 neighbourhood. The UV gutter
    # is wider than this test. Never modify a well sampled interior.
    ring = sum(np.roll(mask.astype('i2'),(i,j),(0,1))
               for i in (-1,0,1) for j in (-1,0,1))
    loc = xyz[mask]
    normal = normals[mask]
    values = rgba[mask,:2].astype('f4')
    thin = np.flatnonzero((ring[mask] <= 7) & (values[:,0]<205))
    tree = KDTree(len(loc))
    for k, point in enumerate(loc):
        tree.insert(point,k)
    tree.balance()
    # Candidate irradiance comes from a robust neighbourhood on the same
    # side of the sheet. Two tangent tests prevent bridging a crease.
    estimates = np.zeros_like(values)
    for block in range(0,len(thin),1024):
        ids = thin[block:block+1024]
        nearby = np.array([[j for _,j,_ in tree.find_n(loc[k],64)] for k in ids])
        offset = loc[nearby]-loc[ids,None]
        distance = np.linalg.norm(offset,axis=2)
        n0, n1 = normal[ids,None],normal[nearby]
        ok = (distance<.28)&(distance>.001)&((n0*n1).sum(axis=2)>.78)
        ok &= np.abs((offset*(n0+n1)).sum(axis=2)) < .023+.39*distance
        active = ok.sum(axis=1)>=7
        if not active.any():
            continue
        neighbours = values[nearby[active]]
        neighbours[~ok[active]] = np.nan
        estimates[ids[active]] = np.nanmedian(neighbours,axis=1)
    delta = estimates-values
    candidates = np.flatnonzero((delta[:,0]>10.) & (delta[:,1]>18.))

    verts, tris = [], []
    for obj in shell:
        if any(m and m.get('city_material') in ('arch_glass','arch_water')
               for m in obj.data.materials):
            continue
        p, faces = mesh_arrays(obj)
        tris.extend((faces+len(verts)).tolist())
        verts.extend(p.tolist())
    blockers = BVHTree.FromPolygons(verts,tris,all_triangles=True)
    rays = []
    for k in range(128):
        r = math.sqrt((k+.5)/128)
        phi = k*2.399963229728653
        rays.append((r*math.cos(phi), r*math.sin(phi), math.sqrt(1.-r*r)))
    count = 0
    for k in candidates:
        n = Vector(normal[k])
        u = n.cross(Vector((1,0,0) if abs(n.z)>.9 else (0,0,1))).normalized()
        v = n.cross(u)
        origin = Vector(loc[k])+n*.001
        visible = 0
        for dx,dy,dz in rays:
            ray = u*dx + v*dy + n*dz
            if ray.z>0 and blockers.ray_cast(origin,ray,50.)[0] is None:
                visible += 1
        direct = visible*255./len(rays)
        if direct <= values[k,0]+8:
            continue
        # The sky includes diffuse bounce. Transport the local ratio only
        # up to the directly observed opening, with a sampling tolerance.
        amount = min(1., (direct+6.)/max(1.,estimates[k,0]))
        update = np.maximum(values[k],estimates[k]*amount)
        if update[1]>values[k,1]:
            values[k] = update
            count += 1
    rgba[mask,:2] = np.rint(values).astype('u1')
    return dict(checked=len(candidates),repaired=count,rays=len(rays))


def main():
    blend = Path(bpy.data.filepath)
    folder = blend.parent
    source = folder / 'source.json'
    meta = json.loads(source.read_text(encoding='utf8'))
    checked(folder / 'master.glb', meta['master_sha256'])
    props = checked(Path(meta['props']), meta['props_sha256'])
    placements = json.loads(props.read_text(encoding='utf8'))['placements']
    raw = meta.get('furnished_contacts', meta)
    base = checked(Path(raw['lightmap']), raw['lightmap_sha256'])
    image = bpy.data.images.load(str(base), check_existing=False)
    image.colorspace_settings.name = 'Non-Color'
    width, height = image.size
    if width != height or width != 1024:
        raise ValueError('Expected 1024 x 1024 linear UV1 lightmap for CITYTEX1')
    data = np.empty((height, width, 4), 'f4')
    image.pixels.foreach_get(data.ravel())
    rgba = np.rint(np.flipud(data) * 255).astype('u1')
    if not np.all(rgba[:, :, 3] == 255):
        raise ValueError('The source alpha channel is already in use')

    meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    props_in_scene = [obj for obj in meshes if obj.name.startswith('prop_')]
    shell = [obj for obj in meshes if not obj.name.startswith('prop_')]
    tree = prop_tree(props_in_scene, placements)
    xyz, normals, seams, overlaps = receivers(shell, width)
    print(f'UV1: {len(seams)} smooth seams, {overlaps} conflicting texels', flush=True)
    if overlaps:
        raise ValueError('Overlapping UV1 receivers require a new lighting unwrap')
    print('Tracing furniture contacts on UV1...', flush=True)
    alpha = visibility(xyz, normals, tree)
    coverage = int((alpha < 255).sum())
    if not coverage:
        raise ValueError('Empty contact layer')
    rgba[:, :, 3] = alpha
    skin = [o for o in shell if len(o.data.materials) and
            all(m and m.get('city_material')=='ceramic' for m in o.data.materials)]
    thin = repair_thin_charts(rgba,shell,skin,xyz,normals)
    print(f'Thin chart sky checks: {thin}', flush=True)
    seam_report = lightmap_seams.stitch(rgba, seams, np.any(normals != 0, axis=-1))
    seam_report['conflicting_texels'] = overlaps
    print(f'UV1 stitching: {seam_report}', flush=True)
    output = folder / 'lightmap_furnished.png'
    if output.resolve() == base.resolve():
        raise ValueError('Would overwrite source lightmap')
    write_png(output, rgba)
    meta['furnished_contacts'] = {
        'lightmap': str(base), 'lightmap_sha256': raw['lightmap_sha256'],
        'props_sha256': meta['props_sha256'], 'blend_sha256': sha256_file(blend),
        'master_sha256': meta['master_sha256'], 'range_m': RANGE_M, 'rays': RAYS,
        'covered_texels': coverage, 'placements': len(placements),
        'lightmap_seams': seam_report,
        'thin_chart_visibility': thin,
    }
    meta['lightmap'] = str(output)
    meta['lightmap_sha256'] = sha256_file(output)
    meta.setdefault('tools', {})[Path(__file__).name] = sha256_file(Path(__file__))
    meta['tools']['lightmap_seams.py'] = sha256_file(Path(lightmap_seams.__file__))
    source.write_text(json.dumps(meta, indent=2) + '\n', encoding='utf8')
    print(f'{output} ({coverage} affected texels, {len(placements)} instances)', flush=True)


if __name__ == '__main__':
    main()
