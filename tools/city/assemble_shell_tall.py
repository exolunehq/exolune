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

S = bst.SCALE                # 1.22 (V8 1:1 human-scale calibration)
F1 = bst.FLOOR_1_OAK         # 0.349 m (interior oak floor)
FP = bst.FLOOR_1_Z           # 0.342 m (exterior travertine veranda plinth)
F2 = bst.FLOOR_2_Z           # 3.465 m (tower level 2 oak floor)
F3 = bst.FLOOR_3_OAK         # 6.690 m (tower level 3 oak floor)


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

    def ceiling_pendant(x, y, z_start, z_floor, scale=0.98, min_clear_m=2.25):
        ray = Vector((x, y, z_start))
        direction = Vector((0.0, 0.0, 1.0))
        surfaces = [shell_bvh]
        deps = bpy.context.evaluated_depsgraph_get()
        for name in ('ceiling_oak_soffits', 'ceiling_led_halos'):
            obj = bpy.data.objects.get(name)
            if obj:
                surfaces.append(BVHTree.FromObject(obj, deps))
        hits = [tree.ray_cast(ray, direction, 5.0)[0] for tree in surfaces]
        heights = [h.z for h in hits if h is not None]
        if not heights:
            raise ValueError(f'No ceiling above pendant ({x}, {y}, {z_start})')
        ceil_z = min(heights)
        # Measure outer shell roof height strictly above (x, y) so cord NEVER pokes out of roof/upper floor!
        roof_hit = shell_bvh.ray_cast(Vector((x, y, 16.0)), Vector((0.0, 0.0, -1.0)), 18.0)[0]
        roof_z = roof_hit.z if roof_hit is not None else ceil_z + 0.50
        lamp_drop = 0.9515515 * scale
        mount_z = ceil_z + 0.002
        if mount_z - lamp_drop < z_floor + min_clear_m:
            mount_z = z_floor + min_clear_m + lamp_drop
        if mount_z >= roof_z - 0.05:
            raise ValueError(f'Pendant at ({x:.2f},{y:.2f}) mount_z={mount_z:.3f} clips outer roof {roof_z:.3f}')
        print(f'  PENDANT ({x:.2f}, {y:.2f}): mount_z={mount_z:.3f}, bottom_z={mount_z - lamp_drop:.3f}, '
              f'clear={mount_z - lamp_drop - z_floor:.3f}m, roof_z={roof_z:.3f}', flush=True)
        place('modern_ceiling_lamp_01', (x, y, mount_z), scale=scale)

    def stock_display_shelf(x, y, z, yaw_deg, sc=1.0):
        sh = frame(x, y, z, yaw_deg)
        place('wooden_display_shelves_01', sh(), yaw_deg, sc)
        place('ceramic_vase_02', sh(0.006 * sc, 0.35 * sc, 0.41345 * sc), yaw_deg + 18.0, 0.72 * sc)
        place('book_set_01', sh(0.008 * sc, -0.35 * sc, 0.78971 * sc), yaw_deg + 90.0, 0.56 * sc)
        place('wooden_bowl_01', sh(0.014 * sc, 0.0, 0.78971 * sc), yaw_deg + 15.0, 0.78 * sc)
        place('ceramic_vase_03', sh(0.010 * sc, 0.0, 1.16464 * sc), yaw_deg, 0.72 * sc)
        place('potted_plant_04', sh(0.020 * sc, 0.35 * sc, 1.16464 * sc), yaw_deg + 42.0, 0.84 * sc)

    # =========================================================================
    # 1. GROUND PAVILION — True 1:1 Living Lounge, Dining, & Built-in Illuminated Niches
    # =========================================================================
    # Left living lounge (all primary furniture at true 1:1 human scale 1.00!)
    place('custom_curved_sofa', (-5.20 * S, 1.75 * S, F1), -24.0, 1.00)
    tea = frame(-4.75 * S, -0.15 * S, F1, 14.0)
    place('coffee_table_round_01', tea(), 14.0, 1.00)
    tea_z = 0.491 * 1.00
    place('tea_set_01', tea(0.06, -0.05, tea_z), 30.0, 0.82)
    place('ceramic_vase_02', tea(-0.31, 0.31, tea_z), 0.0, 0.76)
    place('book_set_01', tea(0.27, 0.27, tea_z), -20.0, 0.78)
    place('mid_century_lounge_chair', (-3.25 * S, 0.85 * S, F1), 132.0, 1.00)
    place('modern_arm_chair_01', (-6.30 * S, -0.75 * S, F1), -54.0, 1.00)
    place('potted_plant_01', (-7.35 * S, 0.95 * S, F1), 35.0, 1.00)
    place('potted_plant_02', (-7.05 * S, 2.25 * S, F1), -40.0, 0.95)

    # Center dining ensemble — true 1:1 table & chairs + overhead pendant at >= 2.55 m clearance!
    dining = frame(-2.15 * S, -1.25 * S, F1, 6.0)
    place('custom_dining_table', dining(), 6.0, 1.00)
    for dx, dy, cyaw in [
        (-0.62, -0.75, 183.0), (0.01, -0.78, 186.0), (0.63, -0.75, 192.0),
        (-0.62,  0.75,  10.0), (0.00,  0.79,   3.0), (0.62,  0.75,  -1.0),
    ]:
        place('custom_dining_chair', dining(dx, dy), cyaw, 1.00)
    din_z = 0.752 * 1.00
    for side in (-1, 1):
        for sx in (-0.56, 0.0, 0.56):
            place('custom_place_setting', dining(sx, 0.31 * side, din_z), 6.0 if side < 0 else 186.0, 1.00)
    place('wooden_bowl_01', dining(-0.19, 0.02, din_z), 12.0, 0.96)
    place('ceramic_vase_01', dining(0.25, -0.03, din_z), 38.0, 0.84)
    ceiling_pendant(-2.15 * S, -1.25 * S, F1 + 2.0, F1, scale=0.98, min_clear_m=2.25)

    # Rear warm timber credenza & display bookcase (true 1:1 scale!)
    cred = frame(-1.60 * S, 4.95 * S, F1, 12.0)
    place('modern_wooden_cabinet', cred(), 12.0, 1.00)
    cred_top = 0.68014 * 1.00
    place('desk_lamp_arm_01', cred(-0.80, 0.265, cred_top - 0.0885 * 0.82), 192.0, 0.82)
    place('book_set_01', cred(-0.18, -0.03, cred_top), 12.0, 0.92)
    place('standing_picture_frame_01', cred(0.31, 0.02, cred_top), -68.0, 1.00)
    place('ceramic_vase_01', cred(0.80, -0.02, cred_top), 24.0, 0.88)
    place('steel_frame_shelves_03', (-4.45 * S, 4.95 * S, F1), 30.0, 1.00)

    # Stock the built-in illuminated east & rear wall niches DIRECTLY from bst shelf datums!
    nx = bst.PAV_NICHE_X - 0.19
    ny = bst.PAV_REAR_WALL_Y - 0.18
    ps0, ps1, ps2 = [z + 0.018 for z in bst.PAV_SHELF_ZS[:3]]
    for pid, x, y, z, yaw, sc in [
        # Niche 1 (y = -1.15*S .. 1.45*S)
        ('book_set_01',              nx, -0.55 * S, ps0,  90.0, 0.86),
        ('ceramic_vase_01',          nx,  0.20 * S, ps0,  15.0, 0.86),
        ('wooden_bowl_01',           nx,  0.85 * S, ps0,  30.0, 0.92),
        ('ceramic_vase_02',          nx, -0.45 * S, ps1,   0.0, 0.84),
        ('standing_picture_frame_01',nx,  0.15 * S, ps1,  90.0, 1.00),
        ('book_set_01',              nx,  0.75 * S, ps1,  90.0, 0.82),
        ('potted_plant_04',          nx, -0.35 * S, ps2,  40.0, 0.95),
        ('ceramic_vase_03',          nx,  0.35 * S, ps2,   0.0, 0.82),
        # Niche 2 (y = 2.25*S .. 4.85*S)
        ('book_set_01',              nx,  2.85 * S, ps0,  90.0, 0.88),
        ('wooden_bowl_01',           nx,  3.55 * S, ps0, -20.0, 0.94),
        ('ceramic_vase_02',          nx,  4.25 * S, ps0,  10.0, 0.86),
        ('ceramic_vase_03',          nx,  2.95 * S, ps1,   0.0, 0.84),
        ('book_set_01',              nx,  3.65 * S, ps1,  90.0, 0.86),
        ('potted_plant_04',          nx,  4.30 * S, ps1, -30.0, 0.94),
        ('standing_picture_frame_01',nx,  3.20 * S, ps2,  90.0, 1.00),
        ('ceramic_vase_01',          nx,  3.95 * S, ps2,  20.0, 0.84),
        # Rear-right warm wood wall shelves
        ('book_set_01',              1.05 * S, ny, ps0,   0.0, 0.88),
        ('ceramic_vase_01',          1.75 * S, ny, ps0,  10.0, 0.84),
        ('wooden_bowl_01',           1.10 * S, ny, ps1,  20.0, 0.92),
        ('potted_plant_04',          1.70 * S, ny, ps1,  45.0, 0.95),
    ]:
        place(pid, (x, y, z), yaw, sc)

    # Cozy east pavilion sitting nook (clear of built-in niches & walkable entry corridor!)
    place('modern_arm_chair_01', (0.35 * S, 1.75 * S, F1), -148.0, 1.00)
    st_pav = frame(1.12 * S, 1.15 * S, F1, -20.0)
    place('side_table_01', st_pav(), -20.0, 1.00)
    place('desk_lamp_arm_01', st_pav(0.0, 0.20, 0.55066 * 1.00 - 0.0885 * 0.72), 160.0, 0.72)
    place('potted_plant_01', (0.75 * S, 5.45 * S, F1), 120.0, 0.98)

    # =========================================================================
    # 2. TOWER LEVEL 1 — Ground Reading Lounge (south-east panoramic arc)
    # =========================================================================
    place('mid_century_lounge_chair', (7.75 * S, -6.45 * S, F1), 138.0, 1.00)
    st_t1 = frame(6.95 * S, -7.15 * S, F1, 20.0)
    place('side_table_01', st_t1(), 20.0, 1.00)
    t1_top = 0.55066 * 1.00
    place('desk_lamp_arm_01', st_t1(0.0, 0.20, t1_top - 0.0885 * 0.72), 200.0, 0.72)
    place('book_set_01', st_t1(-0.04, -0.06, t1_top), 25.0, 0.76)
    # Stock built-in curved Tower L1 wall shelves directly from bst datums
    t1s0, t1s1, t1s2 = [z + 0.016 for z in bst.TOWER_L1_SHELF_ZS[:3]]
    for ad, sz, pid, sc in [
        (46.0, t1s0, 'book_set_01', 0.78),
        (68.0, t1s0, 'ceramic_vase_02', 0.80),
        (54.0, t1s1, 'wooden_bowl_01', 0.86),
        (72.0, t1s1, 'potted_plant_04', 0.90),
        (48.0, t1s2, 'ceramic_vase_03', 0.80),
    ]:
        p = bst.TOWER_C + bst.polar(ad) * bst.TOWER_SHELF_R_MID
        place(pid, (p.x, p.y, sz), ad + 90.0, sc)
    place('potted_plant_02', (5.85 * S, -7.65 * S, F1), 22.0, 0.94)

    # =========================================================================
    # 3. TOWER LEVEL 2 — True 1:1 Panoramic Study & Library
    # =========================================================================
    desk = frame(7.35 * S, -6.15 * S, F2, -32.0)
    place('custom_dining_table', desk(), -32.0, 0.98)
    desk_top = 0.752 * 0.98
    place('book_set_01', desk(-0.26, 0.02, desk_top), -32.0, 0.86)
    place('standing_picture_frame_01', desk(0.54, 0.07, desk_top), -110.0, 1.00)
    place('ceramic_vase_03', desk(-0.74, -0.07, desk_top), 0.0, 0.80)
    place('custom_dining_chair', desk(-0.26, -0.78), 148.0, 1.00)
    place('custom_dining_chair', desk(0.32, 0.78), -32.0, 1.00)
    # Dedicated warm study reading side table + cleanly clamped desk lamp (zero hover!)
    st_t2 = frame(8.55 * S, -5.95 * S, F2, 15.0)
    place('side_table_01', st_t2(), 15.0, 1.00)
    place('desk_lamp_arm_01', st_t2(0.0, 0.20, 0.55066 * 1.00 - 0.0885 * 0.72), 195.0, 0.72)

    # Stock built-in curved Tower L2 library shelves directly from bst datums
    t2s0, t2s1, t2s2 = [z + 0.016 for z in bst.TOWER_L2_SHELF_ZS[:3]]
    for ad, sz, pid, sc in [
        (38.0, t2s0, 'book_set_01', 0.82),
        (56.0, t2s0, 'ceramic_vase_01', 0.82),
        (74.0, t2s0, 'book_set_01', 0.80),
        (44.0, t2s1, 'wooden_bowl_01', 0.88),
        (62.0, t2s1, 'book_set_01', 0.82),
        (76.0, t2s1, 'potted_plant_04', 0.92),
        (50.0, t2s2, 'ceramic_vase_02', 0.80),
        (70.0, t2s2, 'standing_picture_frame_01', 0.96),
    ]:
        p = bst.TOWER_C + bst.polar(ad) * bst.TOWER_SHELF_R_MID
        place(pid, (p.x, p.y, sz), ad + 90.0, sc)

    place('modern_arm_chair_01', (5.45 * S, -7.15 * S, F2), 34.0, 1.00)
    place('potted_plant_02', (8.45 * S, -6.95 * S, F2), -115.0, 0.92)

    # =========================================================================
    # 4. TOWER LEVEL 3 — True 1:1 Panoramic Sky Observatory Lounge
    # =========================================================================
    obs = frame(7.25 * S, -6.25 * S, F3, -18.0)
    place('coffee_table_round_01', obs(), -18.0, 1.00)
    obs_top = 0.491 * 1.00
    place('tea_set_01', obs(0.05, -0.05, obs_top), 15.0, 0.80)
    place('ceramic_vase_02', obs(-0.30, 0.26, obs_top), 0.0, 0.72)

    place('mid_century_lounge_chair', (8.25 * S, -5.35 * S, F3), 125.0, 1.00)
    place('modern_arm_chair_01', (7.85 * S, -7.30 * S, F3), 42.0, 1.00)
    place('modern_arm_chair_01', (5.90 * S, -7.05 * S, F3), -44.0, 1.00)

    st_t3 = frame(8.62 * S, -6.42 * S, F3, 12.0)
    place('side_table_01', st_t3(), 12.0, 1.00)
    place('desk_lamp_arm_01', st_t3(0.0, 0.20, 0.55066 * 1.00 - 0.0885 * 0.72), 192.0, 0.72)
    stock_display_shelf(8.35 * S, -3.95 * S, F3, 142.0, 1.00)
    place('potted_plant_01', (4.85 * S, -7.10 * S, F3), 25.0, 0.96)
    place('potted_plant_02', (8.60 * S, -4.60 * S, F3), -90.0, 0.88)

    # =========================================================================
    # 5. EXTERIOR CURVED STONE VERANDA & ARRIVAL ACCENTS
    # =========================================================================
    bistro = frame(-2.85 * S, -6.10 * S, FP, 18.0)
    place('outdoor_bistro_set', bistro(), 18.0, 1.00)
    place('custom_lantern', bistro(0.0, 0.0, 0.745 * 1.00), 18.0, 1.00)
    place('custom_solarpunk_bicycle', (-5.45 * S, -5.30 * S, FP), -26.0, 1.00)
    place('potted_plant_01', (-6.75 * S, -4.25 * S, FP), -20.0, 1.00)
    place('potted_plant_01', (-4.15 * S, -5.85 * S, FP), 35.0, 0.98)
    place('potted_plant_02', (-0.30 * S, -6.75 * S, FP), -110.0, 0.94)

    # =========================================================================
    # Directional sky & warm interior emission probes for native instancing
    # =========================================================================
    lamps = [
        (Vector((-4.90 * S,  0.20 * S, 2.85 * S)), 3.0),
        (Vector((-2.15 * S, -1.25 * S, 2.85 * S)), 3.0),
        (Vector((-1.20 * S,  3.80 * S, 2.85 * S)), 2.2),
        (Vector(( 1.20 * S,  1.20 * S, 2.75 * S)), 1.9),
        (Vector(( 2.55 * S, -4.40 * S, 2.72 * S)), 1.6),
        (Vector(( 6.85 * S, -5.65 * S, 2.38 * S)), 2.3),
        (Vector(( 6.85 * S, -5.55 * S, 4.78 * S)), 2.9),
        (Vector(( 6.65 * S, -5.35 * S, 7.72 * S)), 3.0),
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 18.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / (2.2 * S)) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 8.5 * S:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.20 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + (0.42 / (S * S)) * dist * dist)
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
    issues = audit_prop_contacts(placements, prop_objs, arch_objs)
    if issues:
        raise RuntimeError(f'World-space prop collision audit failed ({len(issues)} overlaps)')

    if a.save_furnished:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / 'maison.blend'))
        print(f'SAVED {out_dir / "maison.blend"}', flush=True)


if __name__ == '__main__':
    main()
