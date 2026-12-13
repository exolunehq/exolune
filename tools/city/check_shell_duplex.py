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
import build_shell_duplex as bsd
import roof_laminate
import surface_contacts
from furnished_contacts import receivers

PRIMARY_FURNITURE_PROPS = {
    'custom_curved_sofa',
    'custom_dining_table',
    'custom_dining_chair',
    'custom_platform_bed',
    'modern_arm_chair_01',
    'mid_century_lounge_chair',
    'coffee_table_round_01',
    'wooden_display_shelves_01',
    'custom_terrace_set',
    'outdoor_bistro_set',
    'modern_coffee_table_01',
    'modern_wooden_cabinet',
}

TABLE_FOOTPRINT_PROPS = {
    'custom_dining_table',
    'coffee_table_round_01',
    'modern_coffee_table_01',
}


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
        for nm in ('architectural_glass', 'balustrade_glass', 'staircase_glass', 'entry_door_leaf', 'teal_reveals')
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
        is_garden_botanical = any(k in pid for k in ('fern', 'calathea', 'moss_rock'))
        is_pendant = pid == 'modern_ceiling_lamp_01'
        is_tabletop = any(k in pid for k in ('vase', 'bowl', 'tea_set', 'book_set', 'frame', 'lantern', 'board', 'place_setting', 'desk_lamp', 'potted_plant_04'))
        pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in objs])
        lo, hi = pts.min(0), pts.max(0)
        cx, cy = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1])

        if not is_garden_botanical:
            for o in objs:
                obvh = world_bvh(o)
                if not is_pendant:
                    ov_sh = obvh.overlap(shell_bvh)
                    # Ignore minor foot contact on terrace ceramic shell (where legs rest at DECK_L2/L3)
                    if len(ov_sh) > 8 and not (
                        abs(lo[2] - bsd.DECK_L2_Z) < 0.045 or abs(lo[2] - bsd.DECK_L3_Z) < 0.045
                    ):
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


def check_human_scale(arch_dir: Path, prop_objs):
    """Hard 1:1 human-scale audit (Walker::Eye = 1.68 m) for ceilings, lamps, furniture, stairs, rails & island."""
    shell = bpy.data.objects['Tripo_Carved_Shell']
    shell_bvh = world_bvh(shell)

    ceil_bvhs = [shell_bvh]
    for nm in ('ceiling_oak_medallions', 'ceiling_led_halos'):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_bvhs.append(world_bvh(o))

    floor_bvhs = {}
    for st, nm in (('L1', 'interior_ground_floor'), ('L2', 'interior_l2_floor'), ('L3', 'interior_l3_floor')):
        o = bpy.data.objects.get(nm)
        if o:
            floor_bvhs[st] = world_bvh(o)

    S = bsd.SCALE
    # 1. Habitable ceiling clearance >= 2.65 m on L1, L2, L3
    storey_probes = {
        'L1': (bsd.FLOOR_L1_Z, [(-5.50 * S, -0.25 * S), (-1.15 * S, -0.85 * S), (1.45 * S, -0.30 * S), (2.60 * S, 3.65 * S)]),
        'L2': (bsd.FLOOR_L2_Z, [(0.35, 0.35), (-2.55 * S, -0.45 * S), (2.40 * S, -0.45 * S)]),
        'L3': (bsd.FLOOR_L3_Z, [(3.85 * S, 2.90 * S), (4.95 * S, 3.85 * S), (2.95 * S, 1.95 * S)]),
    }
    ceilings = {}
    for st, (fz_nom, pts_xy) in storey_probes.items():
        clears = []
        for x, y in pts_xy:
            fhit = floor_bvhs[st].ray_cast((x, y, fz_nom + 0.50), (0.0, 0.0, -1.0), 1.0)[0]
            fz = fhit.z if fhit is not None else fz_nom
            chits = [t.ray_cast((x, y, fz + 0.50), (0.0, 0.0, 1.0), 6.0)[0] for t in ceil_bvhs]
            cz = min(h.z for h in chits if h is not None)
            clears.append(round(float(cz - fz), 3))
        ceilings[st] = {'samples_m': clears, 'min_m': min(clears)}

    # 2. Architectural 1:1 sub-assemblies (stairs, approach steps, balustrades, kitchen island, entry handle, skirt)
    stair_12_riser = (bsd.FLOOR_L2_Z - bsd.FLOOR_L1_Z) / bsd.RISERS_12
    stair_23_riser = (bsd.FLOOR_L3_Z - bsd.FLOOR_L2_Z) / bsd.RISERS_23

    # Actual approach step top elevations from entry_steps mesh
    steps_obj = bpy.data.objects['entry_steps']
    st_tris = mesh_tris_world(steps_obj)
    normals = np.cross(st_tris[:, 1] - st_tris[:, 0], st_tris[:, 2] - st_tris[:, 0])
    nlen = np.linalg.norm(normals, axis=1)
    up_mask = (nlen > 1e-6) & ((normals[:, 2] / np.maximum(nlen, 1e-9)) > 0.95)
    top_zs = st_tris[up_mask, :, 2].mean(axis=1)
    step_levels = sorted({round(float(z), 3) for z in top_zs if z > 0.05})
    step_chain = [0.0, *step_levels, round(bsd.DECK_L1_Z, 4), round(bsd.FLOOR_L1_Z, 4)]
    step_risers = [round(b - a, 4) for a, b in zip(step_chain, step_chain[1:]) if b - a > 0.008]

    # Balustrade top heights above finished terrace decks
    bal_pts = mesh_tris_world(bpy.data.objects['balustrade_frame']).reshape(-1, 3)
    l2_bal_top = float(bal_pts[bal_pts[:, 2] < 6.5, 2].max())
    l3_bal_top = float(bal_pts[bal_pts[:, 2] >= 6.5, 2].max())
    l2_bal_h = round(l2_bal_top - bsd.DECK_L2_Z, 3)
    l3_bal_h = round(l3_bal_top - bsd.DECK_L3_Z, 3)

    # Spiral stair upper landing guard top heights (from staircase_oak handrails above FLOOR_L2_Z / FLOOR_L3_Z)
    st_oak_pts = mesh_tris_world(bpy.data.objects['staircase_oak']).reshape(-1, 3)
    l2_st_guard_h = round(float(st_oak_pts[(st_oak_pts[:, 0] < 0.0) & (st_oak_pts[:, 2] > bsd.FLOOR_L2_Z), 2].max()) - bsd.FLOOR_L2_Z, 3)
    l3_st_guard_h = round(float(st_oak_pts[(st_oak_pts[:, 0] > 0.0) & (st_oak_pts[:, 2] > bsd.FLOOR_L3_Z), 2].max()) - bsd.FLOOR_L3_Z, 3)

    # Kitchen island stone countertop height above FLOOR_L1_Z
    ki_pts = mesh_tris_world(bpy.data.objects['kitchen_island_stone']).reshape(-1, 3)
    ki_height = round(float(ki_pts[:, 2].max()) - bsd.FLOOR_L1_Z, 3)

    # Entry door pull bar center above DECK_L1_Z
    hw_pts = mesh_tris_world(bpy.data.objects['arch_steel_hardware']).reshape(-1, 3)
    pull_mask = (hw_pts[:, 0] > 5.0 * S) & (hw_pts[:, 1] < -2.0 * S) & (hw_pts[:, 2] > bsd.DECK_L1_Z + 0.25) & (hw_pts[:, 2] < bsd.CEIL_L1_Z)
    pull_pts = hw_pts[pull_mask]
    entry_handle_above_deck = round(0.5 * float(pull_pts[:, 2].min() + pull_pts[:, 2].max()) - bsd.DECK_L1_Z, 3)

    # Buried retaining skirt bottom Z
    skirt_pts = mesh_tris_world(bpy.data.objects['foundation_plinth']).reshape(-1, 3)
    skirt_min_z = round(float(skirt_pts[:, 2].min()), 3)

    # 3. Primary furniture scale >= 0.94 & Pendant lamp clearance + zero upstairs/roof pokethrough
    props_p = arch_dir / 'props.json'
    primary_min_scale = None
    undersized_primary = []
    pendant_reports = []
    if props_p.exists() and prop_objs:
        placements = json.loads(props_p.read_text(encoding='utf8'))['placements']
        by_idx = {}
        for o in prop_objs:
            idx = int(o.name.split('_')[1])
            by_idx.setdefault(idx, []).append(o)

        # Collect 2D footprints of tables & kitchen island per storey
        table_boxes = {'L1': [], 'L2': [], 'L3': []}
        ki_lo, ki_hi = ki_pts.min(0), ki_pts.max(0)
        table_boxes['L1'].append((float(ki_lo[0]) - 0.05, float(ki_lo[1]) - 0.05, float(ki_hi[0]) + 0.05, float(ki_hi[1]) + 0.05))
        for idx, item in enumerate(placements):
            pid = item['prop']
            sc = float(item['scale'])
            if pid in PRIMARY_FURNITURE_PROPS:
                primary_min_scale = sc if primary_min_scale is None else min(primary_min_scale, sc)
                if sc < 0.94:
                    undersized_primary.append({'idx': idx, 'prop': pid, 'scale': sc})
            if pid in TABLE_FOOTPRINT_PROPS and idx in by_idx:
                pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in by_idx[idx]])
                lo, hi = pts.min(0), pts.max(0)
                st = 'L1' if lo[2] < 3.0 else ('L2' if lo[2] < 6.5 else 'L3')
                table_boxes[st].append((float(lo[0]) - 0.05, float(lo[1]) - 0.05, float(hi[0]) + 0.05, float(hi[1]) + 0.05))

        up_check_bvhs = [
            (nm, world_bvh(bpy.data.objects[nm]))
            for nm in ('interior_l2_floor', 'interior_l3_floor', 'solar_pv_arrays')
            if bpy.data.objects.get(nm)
        ]

        for idx, item in enumerate(placements):
            if item['prop'] != 'modern_ceiling_lamp_01':
                continue
            objs = by_idx[idx]
            pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in objs])
            lo_z, hi_z = float(pts[:, 2].min()), float(pts[:, 2].max())
            x, y = float(item['pos'][0]), float(item['pos'][1])
            if lo_z < bsd.FLOOR_L2_Z:
                st, fz, world_min = 'L1', bsd.FLOOR_L1_Z, 2.68
            elif lo_z < bsd.FLOOR_L3_Z:
                st, fz, world_min = 'L2', bsd.FLOOR_L2_Z, 6.45
            else:
                st, fz, world_min = 'L3', bsd.FLOOR_L3_Z, 9.70

            over_table = any(bx0 <= x <= bx1 and by0 <= y <= by1 for bx0, by0, bx1, by1 in table_boxes[st])
            req_clear = 2.05 if over_table else 2.20
            clear_m = lo_z - fz

            # Measure actual inner ceiling, cavity top (upper floor/deck), and outer roof skin at (x, y)
            chits = [t.ray_cast((x, y, fz + 1.50), (0.0, 0.0, 1.0), 4.0)[0] for t in ceil_bvhs]
            actual_ceil = min(h.z for h in chits if h is not None)
            uhits = [shell_bvh.ray_cast((x, y, actual_ceil + 0.12), (0.0, 0.0, 1.0), 10.0)[0]]
            for _, tbvh in up_check_bvhs:
                uhits.append(tbvh.ray_cast((x, y, actual_ceil + 0.12), (0.0, 0.0, 1.0), 10.0)[0])
            outer_hit = shell_bvh.ray_cast((x, y, 25.0), (0.0, 0.0, -1.0), 30.0)[0]
            outer_z = float(outer_hit.z) if outer_hit is not None else 99.0
            valid_u = [float(h.z) for h in uhits if h is not None]
            cavity_top = min(valid_u) if valid_u else outer_z

            poke_overlaps = 0
            for o in objs:
                obvh = world_bvh(o)
                for _, tbvh in up_check_bvhs:
                    poke_overlaps += len(obvh.overlap(tbvh))

            pendant_reports.append({
                'idx': idx,
                'storey': st,
                'xy': [round(x, 3), round(y, 3)],
                'scale': float(item['scale']),
                'over_table': over_table,
                'bottom_world_z': round(lo_z, 3),
                'world_min_req': world_min,
                'clear_above_floor_m': round(clear_m, 3),
                'clear_req_m': req_clear,
                'top_world_z': round(hi_z, 3),
                'cavity_top_z': round(cavity_top, 3),
                'cavity_margin_m': round(cavity_top - hi_z, 3),
                'outer_roof_z': round(outer_z, 3),
                'outer_roof_margin_m': round(outer_z - hi_z, 3),
                'upper_mesh_overlaps': poke_overlaps,
            })

    return {
        'scale_factor': bsd.SCALE,
        'target_height_m': bsd.HEIGHT_M,
        'ceilings': ceilings,
        'spiral_stairs': {
            'l1_l2_risers': bsd.RISERS_12,
            'l1_l2_riser_m': round(stair_12_riser, 4),
            'l2_l3_risers': bsd.RISERS_23,
            'l2_l3_riser_m': round(stair_23_riser, 4),
            'l2_landing_guard_h_m': l2_st_guard_h,
            'l3_landing_guard_h_m': l3_st_guard_h,
        },
        'exterior_steps': {
            'levels_z': step_levels,
            'risers_m': step_risers,
            'max_riser_m': max(step_risers) if step_risers else 0.0,
        },
        'balustrades': {
            'l2_height_m': l2_bal_h,
            'l3_height_m': l3_bal_h,
        },
        'kitchen_island_height_m': ki_height,
        'entry_handle_above_deck_m': entry_handle_above_deck,
        'skirt_min_z_m': skirt_min_z,
        'primary_furniture_min_scale': primary_min_scale,
        'undersized_primary_furniture': undersized_primary,
        'pendants': pendant_reports,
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

    hs = check_human_scale(a.arch, prop_objs)
    report['human_scale'] = hs

    out_p = a.arch / 'audit_report.json'
    out_p.write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    print(json.dumps(report, indent=2), flush=True)

    # Hard geometry, PV, UV1, contact & walkability gates
    assert report['under_60k_budget'], f"Arch tris {arch_tris} >= 60000"
    assert report['shell_and_pv']['shell_non_manifold_edges'] == 0, "Shell has non-manifold edges!"
    assert report['shell_and_pv']['shell_boundary_edges'] == 0, "Shell has boundary edges!"
    assert report['louvers']['louver_shell_overlaps'] == 0, "Louvers overlap shell!"
    assert report['shell_and_pv']['pv_lod0_shell_overlaps'] == 0, "PV overlaps shell!"
    assert report['shell_and_pv']['pv_5lod_min_clearance_mm'] >= 13.0, f"PV clearance < 13 mm: {report['shell_and_pv']['pv_5lod_min_clearance_mm']}"
    assert report['uv1_conflicting_texels'] == 0, f"UV1 conflicts: {report['uv1_conflicting_texels']}"
    if prop_objs:
        assert not report['props']['shell_clips'], f"Prop shell clips: {report['props']['shell_clips']}"
        assert not report['props']['glass_clips'], f"Prop glass clips: {report['props']['glass_clips']}"
        assert not report['props']['floor_floaters'], f"Prop floaters: {report['props']['floor_floaters']}"
    if walk_rep is not None:
        assert walk_rep['missing_floor_pts'] == 0, f"Walk route missing floor: {walk_rep['missing_floor_pts']}"
        assert walk_rep['min_wall_clearance_m'] >= 0.38, f"Walk capsule clearance too tight: {walk_rep['worst_sample']}"
        assert all(walk_rep['barriers_blocked'].values()), f"Barrier leak: {walk_rep['barriers_blocked']}"

    # Hard 1:1 Human-Scale Calibration Gates (Walker::Eye = 1.68 m)
    for st in ('L1', 'L2', 'L3'):
        assert hs['ceilings'][st]['min_m'] >= 2.65, f"{st} ceiling clearance < 2.65 m: {hs['ceilings'][st]}"
    assert hs['spiral_stairs']['l1_l2_riser_m'] <= 0.175, f"L1->L2 riser > 0.175 m: {hs['spiral_stairs']}"
    assert hs['spiral_stairs']['l2_l3_riser_m'] <= 0.175, f"L2->L3 riser > 0.175 m: {hs['spiral_stairs']}"
    assert hs['exterior_steps']['max_riser_m'] <= 0.175, f"Exterior step riser > 0.175 m: {hs['exterior_steps']}"
    assert 0.98 <= hs['balustrades']['l2_height_m'] <= 1.12, f"L2 balustrade height out of [0.98, 1.12] m: {hs['balustrades']}"
    assert 0.98 <= hs['balustrades']['l3_height_m'] <= 1.12, f"L3 balustrade height out of [0.98, 1.12] m: {hs['balustrades']}"
    assert 0.98 <= hs['spiral_stairs']['l2_landing_guard_h_m'] <= 1.12, f"L2 stair guard out of [0.98, 1.12] m: {hs['spiral_stairs']}"
    assert 0.98 <= hs['spiral_stairs']['l3_landing_guard_h_m'] <= 1.12, f"L3 stair guard out of [0.98, 1.12] m: {hs['spiral_stairs']}"
    assert 0.86 <= hs['kitchen_island_height_m'] <= 0.95, f"Kitchen island height out of [0.86, 0.95] m: {hs['kitchen_island_height_m']}"
    assert 0.95 <= hs['entry_handle_above_deck_m'] <= 1.15, f"Entry door handle out of [0.95, 1.15] m: {hs['entry_handle_above_deck_m']}"
    assert abs(hs['skirt_min_z_m'] - bsd.SKIRT_BOTTOM_Z) < 0.02, f"Skirt bottom != {bsd.SKIRT_BOTTOM_Z}: {hs['skirt_min_z_m']}"
    if prop_objs:
        assert not hs['undersized_primary_furniture'], f"Undersized primary furniture (<0.94): {hs['undersized_primary_furniture']}"
        assert hs['primary_furniture_min_scale'] >= 0.94, f"Primary min scale < 0.94: {hs['primary_furniture_min_scale']}"
        assert len(hs['pendants']) >= 5, f"Expected >=5 pendants, got {len(hs['pendants'])}"
        for lp in hs['pendants']:
            assert 0.90 <= lp['scale'] <= 1.02, f"Pendant scale out of [0.90, 1.02]: {lp}"
            assert lp['clear_above_floor_m'] >= lp['clear_req_m'], f"Low pendant clearance: {lp}"
            assert lp['bottom_world_z'] >= lp['world_min_req'], f"Low pendant world Z: {lp}"
            assert lp['cavity_margin_m'] >= 0.05, f"Pendant too close to upper floor/deck: {lp}"
            assert lp['outer_roof_margin_m'] >= 0.075, f"Pendant too close to outer roof skin: {lp}"
            assert lp['upper_mesh_overlaps'] == 0, f"Pendant overlaps upper floor/PV: {lp}"
    print("ALL GEOMETRY, WALKABILITY & 1:1 HUMAN-SCALE GATES PASSED!", flush=True)


if __name__ == '__main__':
    main()
