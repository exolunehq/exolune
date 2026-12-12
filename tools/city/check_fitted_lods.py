"""Verify fitted photovoltaic surfaces in the five native CITYLIB1 draw ranges.

python tools/city/check_fitted_lods.py BANK MASTER.glb --out fitted-lods.json
Requires NumPy and Shapely 2. Run after cook.py, without Blender or a GPU.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np

if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")
import shapely as sh


def read_bank(bank, master):
    report = json.loads((bank / 'library.json').read_text(encoding='utf8'))
    raw = master.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    model, = [m for m in report['models'] if m['source_sha256'] == digest]
    if len(model['levels']) != 5:
        raise ValueError('Expected five house levels')
    glb = json.loads(raw[20:20+struct.unpack_from('<I', raw, 12)[0]])
    slots = json.loads((bank / 'materials.json').read_text(encoding='utf8'))['mapping'][model['id']]
    parts = []
    for name in ('solar_pv_arrays', 'solar_pv_frames', 'Tripo_Carved_Shell'):
        obj = next(n for n in glb['nodes'] if n.get('name') == name)
        prim, = glb['meshes'][obj['mesh']]['primitives']
        slot = slots[glb['materials'][prim['material']]['name']]
        parts.append((slot, glb['accessors'][prim['indices']]['count']//3))
    path = bank / 'library.bin'
    with path.open('rb') as f:
        tag, version, _, _, nv, ni = struct.unpack('<8s5I', f.read(28))
        f.seek(0)
        if tag != b'CITYLIB1' or version != 5 or hashlib.file_digest(f, 'sha256').hexdigest() != report['library_sha256']:
            raise ValueError('Incompatible or stale library')
    offset = path.stat().st_size - ni*4 - nv*48
    vertices = np.memmap(path, dtype='<f4', mode='r', offset=offset, shape=(nv, 12))
    indices = np.memmap(path, dtype='<u4', mode='r', offset=offset+nv*48, shape=(ni,))
    levels = []
    for level, lod in enumerate(model['levels']):
        start = lod['first_index']
        tri = indices[start:start+lod['indices']].reshape(-1, 3)
        mat = vertices[tri[:, 0], 8]
        # The bronze frame shares a material with other hardware. The cooker
        # keeps opaque runs in source order. Check the three LOD0 counts too.
        runs = np.split(tri, np.flatnonzero(np.diff(mat))+1)
        ids = [vertices[r[0, 0], 8] for r in runs]
        a, = [i for i in range(len(runs)-1) if ids[i:i+2] == [parts[0][0], parts[1][0]]]
        b, = [i for i, slot in enumerate(ids) if slot == parts[2][0]]
        chosen = [runs[a], runs[a+1], runs[b]]
        if level == 0 and any(len(r) != n for r, (_, n) in zip(chosen, parts)):
            raise ValueError('Unexpected master draw ranges')
        levels.append([vertices[r, :3].astype('f8') for r in chosen])
    return model, report['library_sha256'], levels


def topology(t):
    # Weld exact positions across normal, material and UV splits. Two triangles
    # meeting at a single point are separate sheets.
    vertices, ix = np.unique(t.reshape(-1, 3), axis=0, return_inverse=True)
    f = ix.reshape(-1, 3)
    edges = np.sort(np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]])), axis=1)
    pairs, inverse, counts = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    parent = list(range(len(f)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    first = {}
    for i, edge in enumerate(inverse.ravel()):
        face = i % len(f)
        parent[root(face)] = root(first.setdefault(edge, face))
    border = pairs[counts == 1]
    stats = dict(triangles=len(f), sheets=len({root(i) for i in range(len(f))}),
                 euler=len(vertices)-len(pairs)+len(f), nonmanifold_edges=int((counts > 2).sum()),
                 branched_border=bool(np.any(np.bincount(border.ravel()) > 2)))
    return stats, vertices[pairs], vertices[border]


def dot(u, v):
    return np.sum(u*v, axis=-1)


def normals(t):
    return np.cross(t[:, 1]-t[:, 0], t[:, 2]-t[:, 0])


def sampled_gap(border, frame):
    """Distance to finite triangles at the ends and nine stations per free edge."""
    if not len(border):
        return 0.
    a, b, c = frame.transpose(1, 0, 2)
    u, v, n = b-a, c-a, normals(frame)
    nn = dot(n, n)
    samples = np.linspace(border[:, 0], border[:, 1], 11).reshape(-1, 3)
    gap = 0.
    for i in range(0, len(samples), 64):
        q = samples[i:i+64, None, :]
        x, y = dot(np.cross(q-a, v), n), dot(np.cross(u, q-a), n)
        d2 = np.where((x >= 0) & (y >= 0) & (x+y <= nn), dot(q-a, n)**2/nn, np.inf)
        for start, end in ((a, b), (b, c), (c, a)):
            r, e = q-start, end-start
            delta = r-e*np.clip(dot(r, e)/dot(e, e), 0, 1)[:, :, None]
            d2 = np.minimum(d2, dot(delta, delta))
        gap = max(gap, float(np.sqrt(d2.min(1).max())))
    return gap


def planes(t):
    n = normals(t)
    k = abs(n[:, 2]) > 1e-10
    return t[k], n[k]/n[k, 2, None]


def skirt_reveal(lip, roof):
    # Once the seam matches, only the frame's other open edge should remain.
    # This return must terminate inside the roof, including between its vertices.
    if not len(lip):
        return None
    roof, n = planes(roof)
    p = np.linspace(lip[:, 0], lip[:, 1], 11).reshape(-1, 3)
    tree = sh.STRtree(sh.polygons(roof[:, :, :2]))
    i, j = tree.query(sh.points(p[:, :2]), predicate='intersects')
    top = np.full(len(p), -np.inf)
    q = roof[j, 0]
    np.maximum.at(top, i, q[:, 2]-dot(p[i, :2]-q[:, :2], n[j, :2]))
    return float((p[:, 2]-top).max())


def overlap(a, b):
    # Linear height differences reach their extrema at the vertices of each
    # overlap polygon. A shared edge alone has zero area and is legal.
    same = a is b
    a, na = planes(a)
    b, nb = planes(b)
    pa, pb = sh.polygons(a[:, :, :2]), sh.polygons(b[:, :, :2])
    i, j = sh.STRtree(pb).query(pa, predicate='intersects')
    if same:
        i, j = i[i < j], j[i < j]
    common = sh.intersection(pa[i], pb[j])
    k = sh.area(common) > 1e-10
    if not k.any():
        return None, 0
    p, owner = sh.get_coordinates(common[k], return_index=True)

    def height(t, n, ids):
        index = ids[k][owner]
        q = t[index, 0, :]
        return q[:, 2] - dot(p-q[:, :2], n[index, :2])

    dz = height(a, na, i) - height(b, nb, j)
    starts = np.r_[0, np.flatnonzero(np.diff(owner))+1]
    low, high = np.minimum.reduceat(dz, starts), np.maximum.reduceat(dz, starts)
    return float(dz.min()), int(np.count_nonzero((low < -1e-5) & (high > 1e-5)))


def check(panel, frame, roof):
    if not len(panel) or not len(frame):
        raise ValueError('Missing panel or frame')
    active, _, border = topology(panel)
    bezel, edges, rim = topology(frame)
    keys = {tuple(e.ravel()) for e in edges}
    free = border[[tuple(e.ravel()) not in keys for e in border]]
    dz, cuts = overlap(panel, roof)
    # Shear to an oblique view to include vertical skirt faces in the tests.
    shear = np.array([[1., 0, 0], [0, 1., 0], [.271, .319, 1.]])
    slant = frame @ shear
    _, contacts = overlap(panel @ shear, slant)
    _, self_cuts = overlap(slant, slant)
    seam = {tuple(e.ravel()) for e in border}
    lip = rim[[tuple(e.ravel()) not in seam for e in rim]]
    reveal = skirt_reveal(lip, roof) if not len(free) else None
    exposed = reveal is not None and reveal > 1e-5
    reversed_faces = int((normals(panel)[:, 2] <= 0).sum())
    valid = (len(border) > 0 and not len(free) and not reversed_faces and not contacts
             and not self_cuts and not exposed and dz is not None and dz > 0 and active['euler'] == 1
             and all(m['sheets'] == 1 and not m['nonmanifold_edges'] and not m['branched_border']
                     for m in (active, bezel)))
    return dict(passed=valid, panel=active, frame=bezel, border_edges=len(border),
                unmatched_edges=len(free), sampled_max_gap_mm=round(1000*sampled_gap(free, frame), 3),
                downward_faces=reversed_faces, frame_crossings=contacts, roof_crossings=cuts,
                frame_self_crossings=self_cuts, exposed_skirt=exposed,
                sampled_skirt_z_mm=round(1000*reveal, 3) if reveal is not None and np.isfinite(reveal) else None,
                min_roof_clearance_z_mm=None if dz is None else round(dz*1000, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bank', type=Path)
    parser.add_argument('master', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    model, library_sha, levels = read_bank(args.bank, args.master)
    # Locate the unoccupied height band between both roofs on the master.
    z = np.sort(np.concatenate([t[:, :, 2].ravel() for t in levels[0][:2]]))
    i = np.argmax(np.diff(z))
    split = (z[i]+z[i+1])*.5
    span = np.ptp(model['bounds_z_up'], axis=0)
    result = dict(source_sha256=model['source_sha256'], library_sha256=library_sha, levels=[])
    print('LOD roof   unmatched   gap_mm   clearance_z_mm   frame_cuts  roof_cuts   frame_sheets  status')
    for level, (panels, frames, roof) in enumerate(levels):
        # City::Update starts the dither 20% above the size threshold.
        threshold = (None, 520, 260, 115, 42)[level]
        start = 0 if not level else round(float(span.max()*1080/(1.2*threshold)+.15*np.linalg.norm(span)), 2)
        row = dict(lod=level, first_visible_m_at_1080p=start)
        result['levels'].append(row)
        for name, upper in (('lower', False), ('upper', True)):
            p, f = [t[(t[:, :, 2].mean(1) > split) == upper] for t in (panels, frames)]
            r = row[name] = check(p, f, roof)
            print(f"{level}   {name}  {r['unmatched_edges']:3}/{r['border_edges']:<3}   "
                  f"{r['sampled_max_gap_mm']:8.3f} {str(r['min_roof_clearance_z_mm']):>13}  "
                  f"{r['frame_crossings']:11} {r['roof_crossings']:10} {r['frame']['sheets']:14}  "
                  f"{'pass' if r['passed'] else 'FAIL'}")
    result['passed'] = all(r[k]['passed'] for r in result['levels'] for k in ('lower', 'upper'))
    if args.out:
        args.out.write_text(json.dumps(result, indent=2)+'\n', encoding='utf8')
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
