"""Verify the assembled furniture against its source, support and architectural clearances.

blender -b <arch>/maison.blend --python-exit-code 1 --python tools/city/check_furnished_house.py

Checks rigid props against one another and the fitted architecture in the loaded
scene. Soft landscape planting and embedded shoreline rocks are excluded.
"""

import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from furnished_contacts import mesh_arrays


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def surface(objects):
    points, indices = [], []
    offset = 0
    for obj in objects:
        xyz, faces = mesh_arrays(obj)
        points.append(xyz)
        indices.append(faces + offset)
        offset += len(xyz)
    p, f = np.concatenate(points), np.concatenate(indices)
    tree = BVHTree.FromPolygons(p.tolist(), f.tolist(), all_triangles=True)
    heights = p[f, 2]
    return tree, p, heights.min(1), heights.max(1)


def contact_zone(pid, points, scale):
    # The lamp shade hangs below the support. Its shallow rose is embedded
    # in the curved ceiling. The screw of the reading lamp sits below its jaw.
    if pid == 'modern_ceiling_lamp_01':
        return float(points[:, 2].max()), .026
    if pid == 'desk_lamp_arm_01':
        return float(points[:, 2].min()) + .0885 * scale, .003
    return float(points[:, 2].min()), .003


def main():
    folder = Path(bpy.data.filepath).parent
    manifest = folder / 'props.json'
    data = json.loads(manifest.read_text(encoding='utf8'))
    bank = Path(data['prop_bank'])
    instances = {}
    geometry = {}
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH':
            continue
        if obj.name.startswith('prop_'):
            idx = int(obj.name.split('_')[1])
            instances.setdefault(idx, []).append(obj)
        elif not obj.name.startswith('_'):
            geometry[obj.name] = surface([obj])

    contacts, report, hashes = {}, [], {}
    for i, placement in enumerate(data['placements']):
        pid = placement['prop']
        if pid.startswith(('calathea_', 'fern_', 'moss_rock_', 'garden_')):
            continue
        if pid not in hashes:
            meta = json.loads((bank / pid / 'source.json').read_text(encoding='utf8'))
            hashes[pid] = sha(bank / pid / 'master.glb')
            if hashes[pid] != meta['master_sha256']:
                raise ValueError(f'Prop source changed: {pid}')
        key = f'{i:02d}/{pid}'
        geometry[key] = surface(instances[i])
        contacts[key] = contact_zone(pid, geometry[key][1], placement['scale'])

    violations = []
    for key, (level, zone) in contacts.items():
        tree, p, lo, hi = geometry[key]
        samples = p[np.abs(p[:, 2] - level) <= .002]
        best = (.01, None)
        for name, (other, xyz, other_lo, other_hi) in geometry.items():
            if name == key:
                continue
            if (np.any(p.max(0) + .01 < xyz.min(0)) or np.any(p.min(0) - .01 > xyz.max(0))):
                continue
            for sample in samples:
                distance = other.find_nearest(sample, best[0])[3]
                if distance is not None and distance < best[0]:
                    best = distance, name
                    if distance < 1e-6:
                        break
            if name in contacts and name < key:
                continue
            overlap = tree.overlap(other)
            if not overlap:
                continue
            # Bound each crossing by the vertical ranges of *both* triangles.
            # Ignore contacts at the support of either part, in either order.
            a, b = np.asarray(overlap).T
            lower = np.maximum(lo[a], other_lo[b])
            upper = np.minimum(hi[a], other_hi[b])
            issue = (lower > level + zone) | (upper < level - zone)
            if name in contacts:
                other_level, tol = contacts[name]
                issue &= (lower > other_level + tol) | (upper < other_level - tol)
            if issue.any():
                violations.append(dict(instance=key, obstruction=name, pairs=int(issue.sum())))
        if best[0] > .003:
            violations.append(dict(instance=key, unsupported=True))
        report.append(dict(instance=key, support=best[1], closest_mm=round(best[0] * 1000, 4)))

    results = dict(placements_sha256=sha(manifest), prop_hashes=hashes, checked=len(report),
                   contacts=report, violations=violations, passed=bool(contacts) and not violations)
    (folder / 'furniture-audit.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf8')
    print(f'Checked {len(report)} placements of {len(hashes)} rigid models.')
    if not results['passed']:
        raise ValueError(f'Furniture support or clearance failure: {violations}')


if __name__ == '__main__':
    main()
