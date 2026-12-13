"""Automated geometric, louver, balustrade, 5-LOD PV, prop contact, and UV1 audit for `shell_duplex`.

Run in Blender:
  blender -b -t 4 --factory-startup --python-exit-code 1 -P tools/city/check_shell_duplex.py -- --arch <dir>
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
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import roof_laminate
import surface_contacts
from furnished_contacts import receivers


def mesh_tris_world(obj):
    m = obj.data
    m.calc_loop_triangles()
    M = np.asarray(obj.matrix_world)
    v = np.empty((len(m.vertices), 3), dtype='f4')
    m.vertices.foreach_get('co', v.ravel())
    v = v @ M[:3, :3].T + M[:3, 3]
    f = np.empty((len(m.loop_triangles), 3), dtype='i4')
    m.loop_triangles.foreach_get('vertices', f.ravel())
    return v[f]


def check_shell_and_pv(shell, pv_cells, pv_frames, meta):
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)

    # Check shell connected components & manifoldness
    bm = bmesh.new()
    bm.from_mesh(shell.data)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()

    # Check PV LOD0 overlap
    pv_bvh = BVHTree.FromObject(pv_cells, deps)
    pv_overlap = len(pv_bvh.overlap(shell_bvh))

    # Simulate 5-LOD PV refit (exact ratios from solarpunk.json: 1.0, 0.55, 0.28, 0.14, 0.06)
    ratios = [1.0, 0.55, 0.28, 0.14, 0.06]
    laminate = meta['roof_laminate']
    lod_reports = []
    for level, ratio in enumerate(ratios):
        if level == 0:
            s_tris = mesh_tris_world(shell).reshape(-1, 3)
        else:
            dup = shell.copy()
            dup.data = shell.data.copy()
            bpy.context.collection.objects.link(dup)
            bpy.context.view_layer.objects.active = dup
            mod = dup.modifiers.new('Dec', 'DECIMATE')
            mod.ratio = ratio
            mod.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=mod.name)
            s_tris = mesh_tris_world(dup).reshape(-1, 3)
            bpy.data.objects.remove(dup, do_unlink=True)
        roof = surface_contacts.upward_triangles(s_tris)
        tree = roof_laminate.roof_surface(s_tris)
        for field in laminate['fields']:
            panel, glass, rim, rep = roof_laminate.construct(field, level, tree, roof)
            lod_reports.append(rep)

    return {
        'shell_non_manifold_edges': non_manifold,
        'shell_boundary_edges': boundary,
        'pv_lod0_shell_overlaps': pv_overlap,
        'pv_5lod_min_clearance_mm': round(min(r['clearance_guaranteed_m'] for r in lod_reports) * 1000.0, 2),
        'pv_5lod_max_correction_mm': round(max(r['correction_m'] for r in lod_reports) * 1000.0, 2),
        'pv_5lod_reports': lod_reports,
    }


def check_louvers(shell, louvers):
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)
    louver_bvh = BVHTree.FromObject(louvers, deps)
    overlaps = louver_bvh.overlap(shell_bvh)
    return {'louver_shell_overlaps': len(overlaps)}


def world_bvh(obj):
    t = mesh_tris_world(obj)
    verts = t.reshape(-1, 3).tolist()
    faces = np.arange(len(verts)).reshape(-1, 3).tolist()
    return BVHTree.FromPolygons(verts, faces, all_triangles=True)


def check_props(arch_objs, prop_objs):
    # Build world-space BVHs so transformed prop instances are tested in exact world coordinates!
    shell = bpy.data.objects['Tripo_Carved_Shell']
    shell_bvh = world_bvh(shell)
    glazing_bvhs = [
        (nm, world_bvh(bpy.data.objects[nm]))
        for nm in ('architectural_glass', 'balustrade_glass', 'staircase_glass', 'entry_door_leaf')
        if bpy.data.objects.get(nm)
    ]

    # Build combined support BVH (arch floors/decks/shell/kitchen + floor-standing tables/cabinets/shelves)
    sup_v, sup_f = [], []
    for o in arch_objs:
        if o.name in ('architectural_glass', 'balustrade_glass', 'staircase_glass', 'interior_linen_curtains'):
            continue
        t = mesh_tris_world(o)
        n = len(t)
        base = len(sup_v)
        sup_v.extend(t.reshape(-1, 3).tolist())
        sup_f.extend((np.arange(n * 3).reshape(-1, 3) + base).tolist())
    support_bvh = BVHTree.FromPolygons(sup_v, sup_f, all_triangles=True)

    by_idx = {}
    for o in prop_objs:
        idx = int(o.name.split('_')[1])
        by_idx.setdefault(idx, []).append(o)

    shell_clips = []
    glass_clips = []
    floaters = []
    for idx, objs in sorted(by_idx.items()):
        pid = '_'.join(objs[0].name.split('_')[2:-1])
        is_botanical = any(k in pid for k in ('fern', 'calathea', 'moss_rock', 'potted_plant'))
        is_pendant = pid == 'modern_ceiling_lamp_01'
        is_tabletop = any(k in pid for k in ('vase', 'bowl', 'tea_set', 'book_set', 'frame', 'lantern', 'board', 'place_setting', 'desk_lamp', 'potted_plant_04'))
        pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in objs])
        lo, hi = pts.min(0), pts.max(0)
        cx, cy = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1])

        if not is_botanical:
            for o in objs:
                obvh = world_bvh(o)
                if not is_pendant:
                    ov_sh = obvh.overlap(shell_bvh)
                    # Ignore minor foot contact on terrace ceramic shell (where legs rest at DECK_L2/L3)
                    if len(ov_sh) > 8 and not (abs(lo[2] - 3.50) < 0.04 or abs(lo[2] - 6.00) < 0.04):
                        shell_clips.append({'idx': idx, 'prop': pid, 'part': o.name, 'overlaps': len(ov_sh), 'pos': [round(float(cx), 2), round(float(cy), 2), round(float(lo[2]), 3)]})
                for gnm, gbvh in glazing_bvhs:
                    ov_g = obvh.overlap(gbvh)
                    if len(ov_g) > 0:
                        glass_clips.append({'idx': idx, 'prop': pid, 'vs': gnm, 'overlaps': len(ov_g)})

        if not is_tabletop and not is_pendant and lo[2] > 0.15:
            hit = support_bvh.ray_cast((cx, cy, lo[2] + 0.25), (0.0, 0.0, -1.0), 0.65)[0]
            if hit is None or abs(lo[2] - hit.z) > 0.035:
                floaters.append({
                    'idx': idx, 'prop': pid, 'pos': [round(float(cx), 2), round(float(cy), 2)],
                    'lo_z': round(float(lo[2]), 3),
                    'support_z': None if hit is None else round(float(hit.z), 3),
                })

    return {
        'prop_instances': len(by_idx),
        'shell_clips': shell_clips,
        'glass_clips': glass_clips,
        'floor_floaters': floaters,
    }


def check_walkability(arch_dir: Path):
    """Exact City.cpp ResolveMovement capsule clearance check (r=0.28 m, body z+[0.35,1.68]) + floor/headroom/barriers."""
    col_p = arch_dir / 'collision.json'
    ws_p = arch_dir / 'walk_spec.json'
    if not col_p.exists() or not ws_p.exists():
        return None
    col = json.loads(col_p.read_text(encoding='utf8'))
    ws = json.loads(ws_p.read_text(encoding='utf8'))
    walk_tris = col['walk_triangles']
    wall_tris = col['wall_triangles']

    def pt_seg_d2(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

    def pt_tri_d2(px, py, a, b, c):
        c1 = (b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])
        c2 = (c[0] - b[0]) * (py - b[1]) - (c[1] - b[1]) * (px - b[0])
        c3 = (a[0] - c[0]) * (py - c[1]) - (a[1] - c[1]) * (px - c[0])
        if (c1 >= 0 and c2 >= 0 and c3 >= 0) or (c1 <= 0 and c2 <= 0 and c3 <= 0):
            return 0.0
        return min(
            pt_seg_d2(px, py, a[0], a[1], b[0], b[1]),
            pt_seg_d2(px, py, b[0], b[1], c[0], c[1]),
            pt_seg_d2(px, py, c[0], c[1], a[0], a[1]),
        )

    def min_clear(x, y, z):
        zlo, zhi = z + 0.35, z + 1.68
        best = 99.0
        for tri in wall_tris:
            if max(tri[0][2], tri[1][2], tri[2][2]) < zlo or min(tri[0][2], tri[1][2], tri[2][2]) > zhi:
                continue
            if max(tri[0][0], tri[1][0], tri[2][0]) < x - best or min(tri[0][0], tri[1][0], tri[2][0]) > x + best:
                continue
            if max(tri[0][1], tri[1][1], tri[2][1]) < y - best or min(tri[0][1], tri[1][1], tri[2][1]) > y + best:
                continue
            d = pt_tri_d2(x, y, tri[0], tri[1], tri[2])
            if d < best:
                best = d
        return best

    def ray_tri(orig, d, a, b, c):
        e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        h = (d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0])
        det = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2]
        if abs(det) < 1e-7:
            return None
        f = 1.0 / det
        s = (orig[0] - a[0], orig[1] - a[1], orig[2] - a[2])
        u = f * (s[0] * h[0] + s[1] * h[1] + s[2] * h[2])
        if u < -1e-4 or u > 1.0 + 1e-4:
            return None
        q = (s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0])
        v = f * (d[0] * q[0] + d[1] * q[1] + d[2] * q[2])
        if v < -1e-4 or u + v > 1.0 + 1e-4:
            return None
        return f * (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2])

    min_clearance = 99.0
    worst_sample = None
    missing_floor = 0
    for r in ws['routes']:
        pts = r['points']
        for i in range(len(pts)):
            p0 = pts[i]
            # Floor check
            ok_f = False
            for tri in walk_tris:
                t = ray_tri((p0[0], p0[1], p0[2] + 0.55), (0.0, 0.0, -1.0), tri[0], tri[1], tri[2])
                if t is not None and 0.0 <= t <= 1.15 and abs((p0[2] + 0.55 - t) - p0[2]) <= 0.25:
                    ok_f = True
                    break
            if not ok_f:
                missing_floor += 1
            samples = [(i, p0)]
            if i + 1 < len(pts):
                p1 = pts[i + 1]
                L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                nstep = max(1, int(L / 0.05))
                for s in range(1, nstep):
                    t = s / nstep
                    samples.append((i + t, [p0[k] + (p1[k] - p0[k]) * t for k in range(3)]))
            for tag, q in samples:
                c = min_clear(*q)
                if c < min_clearance:
                    min_clearance = c
                    worst_sample = {'idx': round(tag, 2), 'pos': [round(v, 3) for v in q], 'clear_m': round(c, 3)}

    barriers_ok = {}
    for b in ws['barriers']:
        p0, p1 = b['from'], b['to']
        d = [p1[k] - p0[k] for k in range(3)]
        L = math.sqrt(sum(v * v for v in d))
        dn = [v / L for v in d]
        hit = False
        for zoff in (0.5, 0.9, 1.4):
            orig = (p0[0], p0[1], p0[2] + zoff)
            for tri in wall_tris:
                t = ray_tri(orig, dn, tri[0], tri[1], tri[2])
                if t is not None and 0.0 <= t <= L:
                    hit = True
                    break
            if hit:
                break
        barriers_ok[b['name']] = hit

    return {
        'min_wall_clearance_m': round(min_clearance, 3),
        'worst_sample': worst_sample,
        'missing_floor_pts': missing_floor,
        'barriers_blocked': barriers_ok,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--arch', type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])

    blend = a.arch / 'maison.blend'
    if not blend.exists():
        blend = a.arch / 'master.blend'
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    meta = json.loads((a.arch / 'source.json').read_text(encoding='utf8'))

    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    prop_objs = [o for o in meshes if o.name.startswith('prop_')]
    arch_objs = [o for o in meshes if not o.name.startswith('prop_')]

    arch_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        arch_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects['Tripo_Carved_Shell']
    pv_cells = bpy.data.objects['solar_pv_arrays']
    pv_frames = bpy.data.objects['solar_pv_frames']
    louvers = bpy.data.objects['cedar_louvers']

    report = {
        'blend': str(blend),
        'arch_parts': len(arch_objs),
        'arch_tris': arch_tris,
        'under_60k_budget': arch_tris < 60000,
        'shell_and_pv': check_shell_and_pv(shell, pv_cells, pv_frames, meta),
        'louvers': check_louvers(shell, louvers),
    }

    # Check UV1 receiver conflicts
    _, _, seams, conflicts = receivers(arch_objs, 1024)
    report['uv1_smooth_seams'] = int(len(seams))
    report['uv1_conflicting_texels'] = int(conflicts)

    if prop_objs:
        report['props'] = check_props(arch_objs, prop_objs)

    walk_rep = check_walkability(a.arch)
    if walk_rep is not None:
        report['walkability'] = walk_rep

    out_p = a.arch / 'audit_report.json'
    out_p.write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    print(json.dumps(report, indent=2), flush=True)

    # Hard gates
    assert report['under_60k_budget'], f"Arch tris {arch_tris} >= 60000"
    assert report['shell_and_pv']['pv_lod0_shell_overlaps'] == 0, "PV overlaps shell!"
    assert report['shell_and_pv']['pv_5lod_min_clearance_mm'] >= 10.0, "PV clearance < 10 mm!"
    assert report['uv1_conflicting_texels'] == 0, f"UV1 conflicts: {report['uv1_conflicting_texels']}"
    if walk_rep is not None:
        assert walk_rep['missing_floor_pts'] == 0, f"Walk route missing floor: {walk_rep['missing_floor_pts']}"
        assert walk_rep['min_wall_clearance_m'] >= 0.36, f"Walk capsule clearance too tight: {walk_rep['worst_sample']}"
        assert all(walk_rep['barriers_blocked'].values()), f"Barrier leak: {walk_rep['barriers_blocked']}"


if __name__ == '__main__':
    main()
