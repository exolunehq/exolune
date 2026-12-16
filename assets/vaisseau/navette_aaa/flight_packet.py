"""Cook the reviewed shuttle GLB into the standalone flight packet. Run with Blender Python."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import bmesh
from mathutils import Matrix, Quaternion
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'chasseur'), str(HERE.parent / 'navette')]
import paquet_moteur as vsx
import finish_exterior as fittings
import hullgrid
from flight_ports import add_ports
from flight_controls import add_controls
from flight_door import add_cabin_door
from thrusters import DUCT_DIR

SOURCE_SHA = '0cf43af7664acc6534002f6c66a991fa10ab32a8f441e99ad4394143ca2c1b31'
CLIPS = ('Ailes', 'Train', 'Aerofrein', 'Trappe_Arriere')
CONTROLS = {'Manche': (0, 0, 1), 'Manette_Gaz': (1, 0, 0)}
ARMREST = 95  # V9Armrest.h, after the two sliding door leaves.
ROLES = {'NAV_Ecran_Nav': 1, 'NAV_Ecran_Vol': 2, 'NAV_Ecran_Systemes': 3, 'NAV_Tuyere_Coeur': 7}
AXES = np.array(((1,0,0,0),(0,0,-1,0),(0,1,0,0),(0,0,0,1)), dtype=float)
FPS = 24


def rigid_key(world):
    rotation = Matrix(world[:3,:3].tolist()).to_quaternion().normalized()
    return (*world[:3,3], rotation.x, rotation.y, rotation.z, rotation.w)


def sample(times, values, t, rotation):
    right = int(np.searchsorted(times, t))
    if right == 0 or right == len(times):
        return values[min(right, len(times)-1)]
    a, b = values[right-1], values[right]
    f = float((t-times[right-1])/(times[right]-times[right-1]))
    if rotation:
        qa = Quaternion((a[3], *a[:3]))
        qb = Quaternion((b[3], *b[:3]))
        q = qa.slerp(qb, f)
        return (q.x, q.y, q.z, q.w)
    return a + (b-a)*f


def animation(gltf, data):
    nodes = gltf['nodes']
    parent = {child:i for i,node in enumerate(nodes) for child in node.get('children', [])}
    def world(i):
        return (world(parent[i]) if i in parent else AXES) @ vsx.matrice(nodes[i])
    animations = {clip['name']:clip for clip in gltf['animations']}
    assert set(animations) == set(CLIPS)
    slots = {name:i+1 for i,name in enumerate(CONTROLS)}
    trailer = bytearray(struct.pack('<4sI', b'ANI1', len(CLIPS)))
    next_slot = 16  # poses 1..15 are shared with the legacy ship packets
    animated = {c['target']['node'] for clip in animations.values() for c in clip['channels']}
    for name in CLIPS:
        clip = animations[name]
        channels = {}
        last = 0.0
        for channel in clip['channels']:
            target = channel['target']
            curve = clip['samplers'][channel['sampler']]
            assert curve.get('interpolation','LINEAR') == 'LINEAR' and target['path'] in ('translation','rotation')
            times = vsx.accesseur(gltf,data,curve['input']).ravel()
            values = vsx.accesseur(gltf,data,curve['output'])
            assert np.all(np.diff(times)>0)
            channels.setdefault(target['node'], {})[target['path']] = (times,values)
            last = max(last, float(times[-1]))
        count = round(last*FPS)+1
        trailer.extend(struct.pack('<3I', len(channels), count, FPS))
        for i, curves in sorted(channels.items()):
            node = nodes[i]
            assert 'mesh' in node and node['name'] not in slots
            p = i
            while p in parent:
                p = parent[p]
                assert p not in animated, 'animated parent needs a hierarchical track'
            space = world(parent[i]) if i in parent else AXES
            rest = world(i)
            slots[node['name']] = next_slot
            trailer.extend(struct.pack('<I7f',next_slot,*rigid_key(rest)))
            next_slot += 1
            for frame in range(count):
                pose = node.copy()
                for path, (times,values) in curves.items():
                    pose[path] = sample(times,values,frame/FPS,path=='rotation')
                key = space @ vsx.matrice(pose)
                assert np.allclose(key[:3,:3].T @ key[:3,:3], np.eye(3), atol=.00001)
                trailer.extend(struct.pack('<7f',*rigid_key(key)))
        print(f'{name}: {len(channels)} moving parts, {count} frames')
    assert next_slot-1 <= 96
    return slots, trailer


def exhausts(grid, images):
    c0,c1 = grid.col['c0'],grid.col['c1']
    rows = grid.points[c0:c1+1]
    edges = [rows[:,hullgrid.B_CAV0], rows[:,hullgrid.B_CAV1]]
    edges += [.5*(rows[:,top]+rows[:,bottom]) for top,bottom in grid.blade_rows]
    stations = np.linspace(0,1,len(rows))
    duct = -DUCT_DIR/np.linalg.norm(DUCT_DIR)
    duct_width = np.array((duct[1], -duct[0], 0))
    points = np.concatenate(edges)
    half_width = .5*np.ptp(points @ duct_width) + fittings.CHART_PADDING[0]
    centre = .5*(points.min(0) + points.max(0))
    half_x, half_y, half_z = .5*np.ptp(points, axis=0)
    half_x, half_z = np.array((half_x, half_z)) + fittings.CHART_PADDING
    mouth = centre - (0,half_y,0)
    stern = grid.points[:,:,1].max()

    # Look back along each discharge vector at the same physical blades. Both
    # sides use identical local coordinates once the width axis is mirrored.
    tiles = []
    # Space the projections by displacement of a blade in tile coordinates.
    # At a grazing discharge angle a small rotation moves the slots farther.
    for weight in np.linspace(0, 1, 33):
        angle = np.arctan2(weight*half_z, (1-weight)*half_y)
        c, s = np.cos(angle), np.sin(angle)
        frame = np.array(((1,0,0), (0,s,c), (0,c,-s)))
        half_depth = c*half_y + s*half_z
        radii = np.array((half_x, s*half_y + c*half_z))
        origin = frame @ centre - (0,0,half_depth)
        _, _, _, pixels = fittings.chart_from_edges(edges, frame, stations, frame @ duct,
                                                    bounds=(origin, radii, 2*half_depth))
        # The renderer filters up through mip 4. Keep its footprint inside each 128-row tile.
        tiles.append(np.pad(pixels, ((16,16),(0,0),(0,0)), mode='edge'))
    image = fittings.packet_image(np.concatenate(tiles), False)
    images.append(image)
    result = bytearray()
    for side in (1,-1):
        result.extend(struct.pack('<16f',*(mouth*(side,1,1)),half_x,0,1,0,half_z,side,0,0,len(tiles),
                                  len(images),2*half_y,half_width,stern-mouth[1]))
    return result


def hull_vertices(points):
    """Every support direction touches an actual vertex of the part's convex hull."""
    points = np.unique(points,axis=0)
    if len(points)<5:
        return points
    mesh = bmesh.new()
    try:
        for point in points:
            mesh.verts.new(point)
        result = bmesh.ops.convex_hull(mesh,input=list(mesh.verts))
        surface = {tuple(v.co) for face in result['geom'] if isinstance(face,bmesh.types.BMFace) for v in face.verts}
        return np.array(sorted(surface),dtype='<f4') if surface else points
    finally:
        mesh.free()


def supports(vertex):
    hulls = []
    for slot in np.unique(vertex[:,14]):
        selected = vertex[:,14] == slot
        # Keep the original static chunk boundaries. The internal armrest
        # contributes no outer support and has its own articulated hull.
        if slot == 0:
            selected |= vertex[:,14] == ARMREST
        pts = vertex[selected,:3]
        # Hulls of chunks have the same union support as their source points.
        pieces = [hull_vertices(block) for block in np.array_split(pts, max(1,(len(pts)+11999)//12000))]
        hull = hull_vertices(np.concatenate(pieces)).astype('<f4')
        hulls.append(struct.pack('<II',int(slot),len(hull))+hull.tobytes())
    print('Contact hulls',len(hulls),'support vertices',sum((len(h)-8)//12 for h in hulls))
    return struct.pack('<4sI',b'SUP2',len(hulls))+b''.join(hulls)


def bind_armrest(vertex, indices):
    """Keep the original port beam, pad, throttle pod and slot on their common hinge."""
    faces = indices.reshape(-1, 3)
    seat = vertex[:, 14] == ARMREST
    ids, local = np.unique(faces[seat[faces[:, 0]]], return_inverse=True)
    # The reviewed seat is a single node. Trace whole parts through UV and
    # material seams without welding any render vertices. The outboard strip
    # above the bearing intersects the four moving parts and no seat shell.
    points, group = np.unique(vertex[ids, :3], axis=0, return_inverse=True)
    triangles = group.ravel()[local.ravel()].reshape(-1, 3)
    moving = (points[:, 0] > .27) & (points[:, 2] > -.80)
    while True:
        picked = moving[triangles]
        boundary = picked.any(axis=1) & ~picked.all(axis=1)
        if not boundary.any():
            break
        moving[triangles[boundary]] = True
    arm = ids[moving[group.ravel()]]
    if len(arm) != 847 or picked[:, 0].sum() != 1344:
        raise ValueError('Unexpected V9 armrest topology')
    vertex[seat, 14] = 0
    vertex[arm, 14] = ARMREST


def cook(source, destination):
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError('Expected the reviewed v9 GLB')
    gltf, data = vsx.lire_glb(source)
    slots, clips = animation(gltf,data)
    if max(slots.values()) + 2 >= ARMREST:  # Both elevons follow the rigid clips.
        raise ValueError('V9 armrest pose slot is already occupied')
    # Write atomically. A failed cook must leave the installed transport playable.
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        scratch = Path(tmp)
        core = scratch/'base.vsx'
        # Leave the index and middle fingers on the continuous rubber grip.
        # The approved GLB has a separate decorative tab on the stick.
        vertex, indices = vsx.cuire(source,core,roles=ROLES,pivot_names=tuple(CONTROLS),
                                     control_axes=CONTROLS,rigid_poses={**slots, 'Siege_Pilote': ARMREST},
                                     omit_primitives={('Manche', 'NAV_Metal_Sombre')})
        assert np.isfinite(vertex).all() and set(slots.values()) <= set(np.unique(vertex[:,14]))
        bind_armrest(vertex, indices)
        raw = core.read_bytes()
        _,nv,ni,nd,nm,nimg = struct.unpack_from('<6I',raw,4)
        start = 28+nv*60+ni*4
        draws = np.frombuffer(raw,'<u4',3*nd,start).reshape(-1,3)
        merged = []
        for first,count,material in draws.tolist():
            if merged and material==merged[-1][2]:
                assert first == merged[-1][0]+merged[-1][1]
                merged[-1][1] += count
            else:
                merged.append([first,count,material])
        material = raw[start+nd*12:start+nd*12+nm*96]
        at = start+nd*12+len(material)
        images = []
        for _ in range(nimg):
            size = struct.unpack_from('<I',raw,at+4)[0]+8
            images.append(raw[at:at+size])
            at += size
        controls = raw[at:]
        assert len(controls)==52
        subprocess.run(['python',str(HERE/'flight_displays.py'),str(scratch)],check=True)
        for i,mat in enumerate(gltf['materials']):
            if ROLES.get(mat['name']) in (1,2,3):
                image_id = struct.unpack_from('<i',material,i*96+52)[0]
                png = (scratch/(mat['name']+'.png')).read_bytes()
                images[image_id] = struct.pack('<II',1,len(png))+png
        grid = hullgrid.HullGrid()
        jets = exhausts(grid, images)
        names = [m['name'] for m in gltf['materials']]
        vertex, indices, ports = add_ports(grid, vertex, indices, merged, names)
        vertex, indices, helm = add_controls(grid, vertex, indices, merged, names, slots)
        vertex, indices = add_cabin_door(vertex, indices, merged, names)
        nv, ni = len(vertex), len(indices)
        canopy = fittings.cook_glass(vertex,indices,merged,material,transport=True)
        assert len(images)<=16
        output = scratch/'transport.vsx'
        with output.open('wb') as file:
            file.write(struct.pack('<4s6I',b'VSX1',4,nv,ni,len(merged),nm,len(images)))
            file.write(vertex.astype('<f4',copy=False).tobytes())
            file.write(indices.astype('<u4',copy=False).tobytes())
            file.write(np.asarray(merged,'<u4').tobytes())
            file.write(material)
            file.writelines(images)
            file.write(controls)
            file.write(clips)
            file.write(jets)
            file.write(ports)
            file.write(helm)
            file.write(supports(vertex))
            file.write(canopy)
        print('V9 packet',nv,'vertices',ni//3,'triangles',len(merged),'draws',
              hashlib.sha256(output.read_bytes()).hexdigest())
        output.replace(destination)


if __name__=='__main__':
    source, target = sys.argv[sys.argv.index('--')+1:]
    cook(Path(source),Path(target))
