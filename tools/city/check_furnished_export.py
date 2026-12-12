"""Verify the standalone Blender GLB and optionally repair undefined shading tangents."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import numpy as np


def check(path, repair=False):
    data = bytearray(path.read_bytes())
    magic, version, size, n, typ = struct.unpack_from('<4s3I4s', data)
    if (magic, version, size, typ) != (b'glTF', 2, len(data), b'JSON'):
        raise ValueError('Expected a complete binary glTF 2.0')
    doc = json.loads(data[20:20+n])
    length, typ = struct.unpack_from('<I4s', data, 20+n)
    start = n+28
    if typ != b'BIN\0' or length+start != size or len(doc['buffers']) != 1:
        raise ValueError('Expected a single embedded binary chunk')
    if not all('bufferView' in img for img in doc['images']):
        raise ValueError('A texture depends on an external file')

    def array(index):
        accessor = doc['accessors'][index]
        view = doc['bufferViews'][accessor['bufferView']]
        cols = {'VEC4': 4, 'VEC3': 3, 'SCALAR': 1}[accessor['type']]
        dtype = np.dtype({5126: '<f4', 5125: '<u4', 5123: '<u2', 5121: 'u1'}[accessor['componentType']])
        offset = view.get('byteOffset', 0) + accessor.get('byteOffset', 0)
        stride = view.get('byteStride', cols*dtype.itemsize)
        return np.ndarray((accessor['count'], cols), dtype, data, start+offset,
                          strides=(stride, dtype.itemsize))

    repairs = {}
    counts = []
    for mesh in doc['meshes']:
        total = 0
        for prim in mesh['primitives']:
            if prim.get('mode', 4) != 4:
                raise ValueError('Expected triangles')
            attrs = prim['attributes']
            tri = array(prim['indices']).reshape(-1, 3)
            total += len(tri)
            xyz, normal, tangent = (array(attrs[k]) for k in ('POSITION', 'NORMAL', 'TANGENT'))
            if not np.all(np.isfinite(xyz)) or tri.max() >= len(xyz):
                raise ValueError('Invalid geometry')
            if not np.allclose(np.linalg.norm(normal, axis=1), 1., atol=1e-4):
                raise ValueError('Invalid unit normals')
            if not np.all(np.isin(tangent[:, 3], [-1, 1])):
                raise ValueError('Invalid tangent handedness')
            # MikkTSpace can return a null vector at a collapsed UV edge.
            # Continue the closest compatible tangent in the same one-ring.
            # Keep the exported handedness, positions, UVs and indices.
            lengths = np.linalg.norm(tangent[:, :3], axis=1)
            for i in np.flatnonzero(lengths < 1e-6):
                if not repair:
                    raise ValueError(f'Undefined tangent in {mesh["name"]} at {i}')
                neighbours = np.unique(tri[np.any(tri == i, axis=1)])
                usable = neighbours[(lengths[neighbours] > .99) &
                                    (tangent[neighbours, 3] == tangent[i, 3])]
                axis = np.eye(3)[np.argmin(np.abs(normal[i]))]
                if len(usable):
                    best = usable[np.argmax(normal[usable] @ normal[i])]
                    axis = tangent[best, :3]
                t = axis - normal[i]*np.dot(axis, normal[i])
                if np.linalg.norm(t) < 1e-5:
                    t = np.cross(normal[i], np.eye(3)[np.argmin(np.abs(normal[i]))])
                tangent[i, :3] = t/np.linalg.norm(t)
                repairs.setdefault(mesh['name'], []).append(int(i))
            if not np.allclose(np.linalg.norm(tangent[:, :3], axis=1), 1., atol=1e-4):
                raise ValueError('Invalid unit tangents')
        counts.append(total)
    if repairs:
        tmp = path.with_suffix('.glb.tmp')
        tmp.write_bytes(data)
        tmp.replace(path)
    return dict(sha256=hashlib.sha256(data).hexdigest(), meshes=len(counts),
                images=len(doc['images']), materials=len(doc['materials']),
                triangles=sum(counts[node['mesh']] for node in doc['nodes'] if 'mesh' in node),
                repaired=repairs)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('glb', type=Path)
    parser.add_argument('--repair', action='store_true')
    args = parser.parse_args()
    print(json.dumps(check(args.glb, args.repair), indent=2))
