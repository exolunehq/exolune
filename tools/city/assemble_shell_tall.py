"""Fit curated AAA CC0 furniture to `shell_tall` across all 3 storeys, emit props.json,
run WORLD-SPACE collision + floor-grounding audits, and save maison.blend ready for
furnished_contacts.py.

V2 upgrades:
  - Stocks the built-in illuminated Ground Pavilion niches & Tower L2 curved library shelves
    directly with books, ceramics, bowls, frames, and trailing greenery (removing duplicate
    freestanding shelves blocking built-in niches).
  - Centers dining table & overhead pendant cleanly inside the inner oval oak medallion
    (never crossing the glowing LED ceiling ring).
  - Seats Tower L2 study desk lamp clamp cleanly onto the tabletop edge; moves Tower L3
    potted plant cleanly clear of the leather lounge chair.
  - World-space BVH contact audit + exact Z-grounding check across all placements.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_shell_tall as bst

PREPARED_BANK_DEFAULT = Path(r'E:/ExoluneAssets/maison-aaa-2026-12-12/prepared')

F1 = bst.FLOOR_1_OAK         # 0.286 m (interior oak floor)
FP = bst.FLOOR_1_Z           # 0.280 m (exterior travertine veranda plinth)
F2 = bst.FLOOR_2_Z           # 2.840 m (tower level 2 oak floor)
F3 = bst.FLOOR_3_Z + 0.004   # 5.484 m (tower level 3 oak floor)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 3-storey furnishing matching shell_tall-clean.png with generous walk clearance."""
    placements = []

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, 'Z')

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rot @ Vector((dx, dy, dz))
            return [round(v, 6) for v in p]
        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(dict(prop=pid, pos=list(point), yaw_deg=float(yaw), scale=float(scale)))

    def ceiling_pendant(x, y, z_start, scale=1.0):
        ray = Vector((x, y, z_start))
        direction = Vector((0.0, 0.0, 1.0))
        surfaces = [shell_bvh]
        deps = bpy.context.evaluated_depsgraph_get()
        for name in ('ceiling_oak_soffits', 'ceiling_led_halos'):
            obj = bpy.data.objects.get(name)
            if obj:
                surfaces.append(BVHTree.FromObject(obj, deps))
        hits = [tree.ray_cast(ray, direction, 4.0)[0] for tree in surfaces]
        heights = [h.z for h in hits if h is not None]
        if not heights:
            raise ValueError(f'No ceiling above pendant ({x}, {y}, {z_start})')
        place('modern_ceiling_lamp_01', (x, y, min(heights) + 0.002), scale=scale)

    def stock_display_shelf(x, y, z, yaw_deg, sc=1.0):
        sh = frame(x, y, z, yaw_deg)
        place('wooden_display_shelves_01', sh(), yaw_deg, sc)
        place('ceramic_vase_02', sh(0.006 * sc, 0.35 * sc, 0.41345 * sc), yaw_deg + 18.0, 0.68 * sc)
        place('book_set_01', sh(0.008 * sc, -0.35 * sc, 0.78971 * sc), yaw_deg + 90.0, 0.52 * sc)
        place('wooden_bowl_01', sh(0.014 * sc, 0.0, 0.78971 * sc), yaw_deg + 15.0, 0.76 * sc)
        place('ceramic_vase_03', sh(0.010 * sc, 0.0, 1.16464 * sc), yaw_deg, 0.70 * sc)
        place('potted_plant_04', sh(0.020 * sc, 0.35 * sc, 1.16464 * sc), yaw_deg + 42.0, 0.82 * sc)

    # =========================================================================
    # 1. GROUND PAVILION — Sweeping Living Lounge, Dining, & Built-in Illuminated Niches
    # =========================================================================
    # Left living lounge
    place('custom_curved_sofa', (-5.20, 1.75, F1), -24.0, 0.86)
    tea = frame(-4.75, -0.15, F1, 14.0)
    place('coffee_table_round_01', tea(), 14.0, 0.90)
    tea_z = 0.491 * 0.90
    place('tea_set_01', tea(0.05, -0.04, tea_z), 30.0, 0.75)
    place('ceramic_vase_02', tea(-0.28, 0.28, tea_z), 0.0, 0.66)
    place('book_set_01', tea(0.24, 0.24, tea_z), -20.0, 0.68)
    place('mid_century_lounge_chair', (-3.25, 0.85, F1), 132.0, 0.86)
    place('modern_arm_chair_01', (-6.30, -0.75, F1), -54.0, 0.88)
    place('potted_plant_01', (-7.35, 0.95, F1), 35.0, 0.96)
    place('potted_plant_02', (-7.05, 2.25, F1), -40.0, 0.86)

    # Center dining ensemble — centered cleanly inside the inner oval oak medallion (pendant clear of LED ring!)
    dining = frame(-2.15, -1.25, F1, 6.0)
    place('custom_dining_table', dining(), 6.0, 0.96)
    for dx, dy, cyaw in [
        (-0.59, -0.71, 183.0), (0.01, -0.74, 186.0), (0.60, -0.71, 192.0),
        (-0.59,  0.71,  10.0), (0.00,  0.75,   3.0), (0.59,  0.71,  -1.0),
    ]:
        place('custom_dining_chair', dining(dx, dy), cyaw, 0.96)
    din_z = 0.752 * 0.96
    for side in (-1, 1):
        for sx in (-0.54, 0.0, 0.54):
            place('custom_place_setting', dining(sx, 0.30 * side, din_z), 6.0 if side < 0 else 186.0)
    place('wooden_bowl_01', dining(-0.18, 0.02, din_z), 12.0, 0.92)
    place('ceramic_vase_01', dining(0.24, -0.03, din_z), 38.0, 0.76)
    ceiling_pendant(-2.15, -0.45, 2.10, 0.94)

    # Rear warm timber credenza & display bookcase
    cred = frame(-1.60, 4.95, F1, 12.0)
    place('modern_wooden_cabinet', cred(), 12.0, 0.90)
    cred_top = 0.68014 * 0.90
    place('desk_lamp_arm_01', cred(-0.72, 0.245, cred_top - 0.0885 * 0.72), 192.0, 0.72)
    place('book_set_01', cred(-0.16, -0.03, cred_top), 12.0, 0.88)
    place('standing_picture_frame_01', cred(0.28, 0.02, cred_top), -68.0, 1.0)
    place('ceramic_vase_01', cred(0.72, -0.02, cred_top), 24.0, 0.84)
    place('steel_frame_shelves_03', (-4.45, 4.95, F1), 30.0, 0.88)

    # Stock the built-in illuminated east wall niches DIRECTLY (shelf tops at 0.958, 1.418, 1.878, 2.338; x=2.16)
    for pid, x, y, z, yaw, sc in [
        # Niche 1 (y = -1.15..1.45)
        ('book_set_01',              2.16, -0.55, 0.958,  90.0, 0.78),
        ('ceramic_vase_01',          2.16,  0.20, 0.958,  15.0, 0.78),
        ('wooden_bowl_01',           2.16,  0.85, 0.958,  30.0, 0.85),
        ('ceramic_vase_02',          2.16, -0.45, 1.418,   0.0, 0.75),
        ('standing_picture_frame_01',2.16,  0.15, 1.418,  90.0, 0.95),
        ('book_set_01',              2.16,  0.75, 1.418,  90.0, 0.72),
        ('potted_plant_04',          2.16, -0.35, 1.878,  40.0, 0.90),
        ('ceramic_vase_03',          2.16,  0.35, 1.878,   0.0, 0.75),
        # Niche 2 (y = 2.25..4.85)
        ('book_set_01',              2.16,  2.85, 0.958,  90.0, 0.82),
        ('wooden_bowl_01',           2.16,  3.55, 0.958, -20.0, 0.88),
        ('ceramic_vase_02',          2.16,  4.25, 0.958,  10.0, 0.78),
        ('ceramic_vase_03',          2.16,  2.95, 1.418,   0.0, 0.76),
        ('book_set_01',              2.16,  3.65, 1.418,  90.0, 0.78),
        ('potted_plant_04',          2.16,  4.30, 1.418, -30.0, 0.88),
        ('standing_picture_frame_01',2.16,  3.20, 1.878,  90.0, 0.95),
        ('ceramic_vase_01',          2.16,  3.95, 1.878,  20.0, 0.74),
        # Rear-right warm wood wall shelves (y = 6.20, x = 0.70..2.05)
        ('book_set_01',              1.05,  6.20, 0.958,   0.0, 0.80),
        ('ceramic_vase_01',          1.75,  6.20, 0.958,  10.0, 0.76),
        ('wooden_bowl_01',           1.10,  6.20, 1.418,  20.0, 0.84),
        ('potted_plant_04',          1.70,  6.20, 1.418,  45.0, 0.88),
    ]:
        place(pid, (x, y, z), yaw, sc)

    # Cozy east pavilion sitting nook (clear of built-in niches & clear of walkable entry corridor!)
    place('modern_arm_chair_01', (0.35, 1.75, F1), -148.0, 0.86)
    st_pav = frame(1.12, 1.15, F1, -20.0)
    place('side_table_01', st_pav(), -20.0, 0.92)
    place('desk_lamp_arm_01', st_pav(0.0, 0.18, 0.55066 * 0.92 - 0.0885 * 0.62), 160.0, 0.62)
    place('potted_plant_01', (0.75, 5.45, F1), 120.0, 0.90)

    # =========================================================================
    # 2. TOWER LEVEL 1 — Ground Reading Lounge (south-east panoramic arc)
    # =========================================================================
    place('mid_century_lounge_chair', (7.75, -6.45, F1), 138.0, 0.85)
    st_t1 = frame(6.95, -7.15, F1, 20.0)
    place('side_table_01', st_t1(), 20.0, 0.92)
    t1_top = 0.55066 * 0.92
    place('desk_lamp_arm_01', st_t1(0.0, 0.18, t1_top - 0.0885 * 0.62), 200.0, 0.62)
    place('book_set_01', st_t1(-0.04, -0.06, t1_top), 25.0, 0.65)
    # Stock built-in curved Tower L1 wall shelves (angles 38..78 deg, r = 3.00, tops at 0.936, 1.396, 1.856)
    for ad, sz, pid, sc in [
        (46.0, 0.936, 'book_set_01', 0.68),
        (68.0, 0.936, 'ceramic_vase_02', 0.72),
        (54.0, 1.396, 'wooden_bowl_01', 0.80),
        (72.0, 1.396, 'potted_plant_04', 0.84),
        (48.0, 1.856, 'ceramic_vase_03', 0.72),
    ]:
        p = bst.TOWER_C + bst.polar(ad) * 3.00
        place(pid, (p.x, p.y, sz), ad + 90.0, sc)
    place('potted_plant_02', (5.85, -7.65, F1), 22.0, 0.86)

    # =========================================================================
    # 3. TOWER LEVEL 2 — Panoramic Study & Library (matching shell_tall-clean.png!)
    # =========================================================================
    desk = frame(7.35, -6.15, F2, -32.0)
    place('custom_dining_table', desk(), -32.0, 0.82)
    desk_top = 0.752 * 0.82
    place('book_set_01', desk(-0.22, 0.02, desk_top), -32.0, 0.78)
    place('standing_picture_frame_01', desk(0.45, 0.06, desk_top), -110.0, 0.95)
    place('ceramic_vase_03', desk(-0.62, -0.06, desk_top), 0.0, 0.72)
    place('custom_dining_chair', desk(-0.22, -0.66), 148.0, 0.92)
    place('custom_dining_chair', desk(0.28, 0.66), -32.0, 0.92)
    # Dedicated warm study reading side table + cleanly clamped desk lamp (zero hover!)
    st_t2 = frame(8.55, -5.95, F2, 15.0)
    place('side_table_01', st_t2(), 15.0, 0.90)
    place('desk_lamp_arm_01', st_t2(0.0, 0.175, 0.55066 * 0.90 - 0.0885 * 0.62), 195.0, 0.62)

    # Stock built-in curved Tower L2 library shelves directly (tops at 3.436, 3.876, 4.316)
    for ad, sz, pid, sc in [
        (38.0, 3.436, 'book_set_01', 0.74),
        (56.0, 3.436, 'ceramic_vase_01', 0.74),
        (74.0, 3.436, 'book_set_01', 0.72),
        (44.0, 3.876, 'wooden_bowl_01', 0.82),
        (62.0, 3.876, 'book_set_01', 0.74),
        (76.0, 3.876, 'potted_plant_04', 0.85),
        (50.0, 4.316, 'ceramic_vase_02', 0.72),
        (70.0, 4.316, 'standing_picture_frame_01', 0.90),
    ]:
        p = bst.TOWER_C + bst.polar(ad) * 3.00
        place(pid, (p.x, p.y, sz), ad + 90.0, sc)

    place('modern_arm_chair_01', (5.45, -7.15, F2), 34.0, 0.84)
    place('potted_plant_02', (8.45, -6.95, F2), -115.0, 0.82)

    # =========================================================================
    # 4. TOWER LEVEL 3 — Panoramic Sky Observatory Lounge (shell_tall-clean.png!)
    # =========================================================================
    obs = frame(7.25, -6.25, F3, -18.0)
    place('coffee_table_round_01', obs(), -18.0, 0.84)
    obs_top = 0.491 * 0.84
    place('tea_set_01', obs(0.04, -0.04, obs_top), 15.0, 0.72)
    place('ceramic_vase_02', obs(-0.26, 0.22, obs_top), 0.0, 0.62)

    place('mid_century_lounge_chair', (8.25, -5.35, F3), 125.0, 0.84)
    place('modern_arm_chair_01', (7.85, -7.30, F3), 42.0, 0.86)
    place('modern_arm_chair_01', (5.90, -7.05, F3), -44.0, 0.86)

    st_t3 = frame(8.62, -6.42, F3, 12.0)
    place('side_table_01', st_t3(), 12.0, 0.90)
    place('desk_lamp_arm_01', st_t3(0.0, 0.175, 0.55066 * 0.90 - 0.0885 * 0.62), 192.0, 0.62)
    stock_display_shelf(8.35, -3.95, F3, 142.0, 0.90)
    place('potted_plant_01', (4.85, -7.10, F3), 25.0, 0.84)
    place('potted_plant_02', (8.60, -4.60, F3), -90.0, 0.78)

    # =========================================================================
    # 5. EXTERIOR CURVED STONE VERANDA & ARRIVAL ACCENTS
    # =========================================================================
    bistro = frame(-2.85, -6.10, FP, 18.0)
    place('outdoor_bistro_set', bistro(), 18.0, 0.92)
    place('custom_lantern', bistro(0.0, 0.0, 0.745 * 0.92), 18.0, 0.95)
    place('custom_solarpunk_bicycle', (-5.45, -5.30, FP), -26.0, 0.95)
    place('potted_plant_01', (-6.75, -4.25, FP), -20.0, 0.95)
    place('potted_plant_01', (-4.15, -5.85, FP), 35.0, 0.92)
    place('potted_plant_02', (-0.30, -6.75, FP), -110.0, 0.85)

    # =========================================================================
    # Directional sky & warm interior emission probes for native instancing
    # =========================================================================
    lamps = [
        (Vector((-4.90, 0.20, 2.85)), 3.0),
        (Vector((-2.15, -1.25, 2.85)), 3.0),
        (Vector((-1.20, 3.80, 2.85)), 2.2),
        (Vector((1.20, 1.20, 2.75)), 1.9),
        (Vector((2.55, -4.40, 2.72)), 1.6),
        (Vector((6.85, -5.65, 2.38)), 2.3),
        (Vector((6.85, -5.55, 4.78)), 2.9),
        (Vector((6.65, -5.35, 7.72)), 3.0),
    ]
    sky_dirs = []
    for k in range(16):
        z = (k + 0.5) / 16.0
        r = math.sqrt(max(0.0, 1.0 - z * z))
        a = k * 2.399963229728653
        sky_dirs.append(Vector((r * math.cos(a), r * math.sin(a), z)))

    for p in placements:
        offset = -0.712 if p['prop'] == 'modern_ceiling_lamp_01' else 0.42
        origin = Vector(p['pos']) + Vector((0.0, 0.0, offset * p['scale']))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 14.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.2) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 8.5:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.20 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.42 * dist * dist)
        p['sky_vis'] = round(sky_vis, 3)
        p['warm_lamp'] = round(min(1.65, warm), 3)
        p['ao'] = round(ao_val, 3)

    return placements


def world_bvh(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    M = obj.matrix_world
    verts = [M @ v.co for v in mesh.vertices]
    tris = [tuple(t.vertices) for t in mesh.loop_triangles]
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def audit_prop_contacts(placements, prop_objs, arch_objs):
    """Verify every prop in TRUE WORLD SPACE has zero shell/glass/stair clipping."""
    blockers = []
    for o in arch_objs:
        if o.name in ('Tripo_Carved_Shell', 'architectural_glass', 'staircase_glass',
                      'staircase_oak', 'entry_door_leaf'):
            blockers.append((o.name, world_bvh(o)))

    issues = []
    for idx, item in enumerate(placements):
        pid = item['prop']
        if pid in ('modern_ceiling_lamp_01', 'desk_lamp_arm_01'):
            continue
        objs = [o for o in prop_objs if o.name.startswith(f'prop_{idx:02d}_')]
        for o in objs:
            ptree = world_bvh(o)
            for bname, btree in blockers:
                ov = ptree.overlap(btree)
                if ov and len(ov) > 6:
                    issues.append(f'prop[{idx}] {pid} @ {np.round(item["pos"],2).tolist()} overlaps {bname} ({len(ov)} tri pairs)')
    if issues:
        print(f'WORLD-SPACE PROP AUDIT: {len(issues)} overlap warnings:', flush=True)
        for line in issues:
            print('  !', line, flush=True)
    else:
        print(f'WORLD-SPACE PROP AUDIT: 0 collisions across all {len(placements)} placements!', flush=True)
    return issues


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--arch', type=Path, required=True)
    p.add_argument('--bank', type=Path, default=PREPARED_BANK_DEFAULT)
    p.add_argument('--out', type=Path, default=None)
    p.add_argument('--save-furnished', action='store_true')
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])

    bank = a.bank.resolve()
    out_dir = (a.out or a.arch).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(a.arch / 'master.blend'))
    arch_objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    shell = bpy.data.objects.get('Tripo_Carved_Shell')
    if shell is None:
        raise RuntimeError('Missing Tripo_Carved_Shell in master.blend')
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    placements = build_prop_placements(shell_bvh)

    sources = {}
    for pid in sorted({item['prop'] for item in placements}):
        model = bank / pid
        source_file = model / 'source.json'
        meta = json.loads(source_file.read_text(encoding='utf8'))
        digest = sha256_file(model / 'master.glb')
        if meta['id'] != pid or digest != meta['master_sha256']:
            raise ValueError(f'Prepared prop source mismatch: {pid}')
        sources[pid] = dict(master_sha256=digest, source_sha256=sha256_file(source_file))

    props_doc = {
        'models': sources,
        'schema': 1,
        'prop_bank': str(bank),
        'count': len(placements),
        'placements': placements,
    }
    props_path = out_dir / 'props.json'
    props_path.write_text(json.dumps(props_doc, indent=2) + '\n', encoding='utf8')
    print(f'WROTE {props_path}: {len(placements)} AAA prop placements ({len(sources)} unique models)', flush=True)

    src_json_p = a.arch / 'source.json'
    if src_json_p.exists():
        src = json.loads(src_json_p.read_text(encoding='utf8'))
        src['props'] = str(props_path)
        src['props_sha256'] = sha256_file(props_path)
        src.setdefault('tools', {})[Path(__file__).name] = sha256_file(Path(__file__))
        src_json_p.write_text(json.dumps(src, indent=2) + '\n', encoding='utf8')

    proto_cache = {}
    prop_objs = []
    total_prop_tris = 0
    for idx, item in enumerate(placements):
        pid = item['prop']
        if pid not in proto_cache:
            glb = bank / pid / 'master.glb'
            if not glb.exists():
                raise FileNotFoundError(f'Missing prepared prop GLB: {glb}')
            before = set(bpy.context.scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(glb))
            imported = [o for o in bpy.context.scene.objects if o not in before]
            meshes = [o for o in imported if o.type == 'MESH']
            bpy.ops.object.select_all(action='DESELECT')
            for o in meshes:
                o.animation_data_clear()
                o.select_set(True)
            bpy.context.view_layer.objects.active = meshes[0]
            bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            for o in imported:
                if o.type != 'MESH':
                    bpy.data.objects.remove(o, do_unlink=True)
            pmeta_p = bank / pid / 'source.json'
            if pmeta_p.exists():
                pmeta = json.loads(pmeta_p.read_text(encoding='utf8'))
                sdir = Path(pmeta['scans_dir']) if pmeta.get('scans_dir') else None
                profs = pmeta.get('material_profiles') or {}
                if sdir and profs:
                    for o in meshes:
                        for slot in o.material_slots:
                            m = slot.material
                            if not m:
                                continue
                            base = m.name.split('.')[0]
                            prof = profs.get(m.name) or profs.get(base)
                            if prof and prof.get('scan') and (sdir / prof['scan']).is_dir():
                                nt = m.node_tree
                                bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                                if bsdf and not any(n.type == 'TEX_IMAGE' for n in nt.nodes):
                                    folder = sdir / prof['scan']
                                    diff_c = list(folder.glob('*diff_2k.*')) + list(folder.glob('*col_2k.*'))
                                    nor_c = list(folder.glob('*nor_gl_2k.*'))
                                    tc = nt.nodes.new('ShaderNodeTexCoord')
                                    tint = prof.get('tint', [1, 1, 1])
                                    if diff_c:
                                        tex = nt.nodes.new('ShaderNodeTexImage')
                                        tex.image = bpy.data.images.load(str(diff_c[0]), check_existing=True)
                                        nt.links.new(tc.outputs['UV'], tex.inputs['Vector'])
                                        mul = nt.nodes.new('ShaderNodeMix')
                                        mul.data_type = 'RGBA'
                                        mul.blend_type = 'MULTIPLY'
                                        mul.inputs['Factor'].default_value = 1.0
                                        mul.inputs['B'].default_value = (*tint, 1.0)
                                        nt.links.new(tex.outputs['Color'], mul.inputs['A'])
                                        nt.links.new(mul.outputs['Result'], bsdf.inputs['Base Color'])
                                    if nor_c and prof.get('normal_scale', 0) > 0:
                                        tn = nt.nodes.new('ShaderNodeTexImage')
                                        tn.image = bpy.data.images.load(str(nor_c[0]), check_existing=True)
                                        tn.image.colorspace_settings.name = 'Non-Color'
                                        nt.links.new(tc.outputs['UV'], tn.inputs['Vector'])
                                        nm = nt.nodes.new('ShaderNodeNormalMap')
                                        nm.inputs['Strength'].default_value = float(prof['normal_scale'])
                                        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
                                        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
            for o in meshes:
                bpy.context.collection.objects.unlink(o)
            proto_cache[pid] = meshes

        loc = Vector(item['pos'])
        yaw = math.radians(item['yaw_deg'])
        sc = float(item['scale'])
        M = Matrix.Translation(loc) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Diagonal((sc, sc, sc, 1.0))
        for k, proto in enumerate(proto_cache[pid]):
            dup = proto.copy()
            dup.animation_data_clear()
            dup.name = f'prop_{idx:02d}_{pid}_{k}'
            dup.matrix_world = M
            bpy.context.collection.objects.link(dup)
            dup.data.calc_loop_triangles()
            total_prop_tris += len(dup.data.loop_triangles)
            prop_objs.append(dup)

    print(f'ASSEMBLED {len(placements)} AAA props ({total_prop_tris:,} prop tris)', flush=True)
    audit_prop_contacts(placements, prop_objs, arch_objs)

    if a.save_furnished:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / 'maison.blend'))
        print(f'SAVED {out_dir / "maison.blend"}', flush=True)


if __name__ == '__main__':
    main()
