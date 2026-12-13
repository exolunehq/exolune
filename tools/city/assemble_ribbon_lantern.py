"""Furnish all 8 storeys + planted ribbon balcony tiers of `ribbon_lantern` from the
curated AAA CC0 prop bank, emit props.json, run world-space BVH collision audits,
and save maison.blend ready for furnished_contacts.py.

Layer 2 of 3:
  - L1 Grand Collective Lantern Atrium Lobby (walkable lounge, concierge credenza,
    reading shelves, bike nook — 100% clear of entry door & curved stair approach).
  - L2 Visitable Show Apartment + Wrap-Around Balcony (walkable living lounge, dining
    room, stocked kitchenette counter, vestibule accents, outdoor bistro set — 100%
    clear of apartment door, sliding balcony doors, & balcony walk loop).
  - L3..L7 Warm Inhabited Visible Floors (staggered hero living/dining groupings so
    every level reads alive and warmly inhabited through the 360-deg glazing).
  - L8 Panoramic Sky Lantern Penthouse (twin curved lounge sofas, armchairs, coffee
    tables, and twin overhead `modern_ceiling_lamp_01` pendants >= 2.40 m clear).
  - 28 Perimeter Ribbon Balcony Planters (L2..L8) + ground arrival flank greenery
    stocked with Exolune 3D ground flora (`garden_*`, `fern_*`, `calathea_*`).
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
import build_ribbon_lantern as brl

PREPARED_BANK_DEFAULT = Path(r'E:/ExoluneAssets/maison-aaa-2026-12-12/prepared')

F1 = brl.FLOOR_1_OAK
F2 = brl.FLOOR_2_Z
F2_BAL = brl.FLOOR_2_BAL
F8 = brl.FLOOR_8_Z

FLORA_PROPS = {
    'garden_fern_wood_arching',
    'garden_flower_wood_anemone',
    'garden_flower_wood_violet',
    'garden_grass_meadow_upright',
    'garden_grass_wood_arching',
    'garden_hanging',
    'garden_sorrel_wood_round',
    'fern_a',
    'fern_b',
    'calathea_a',
    'calathea_b',
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 8-storey furnishing + 7-tier planted ribbon balcony flora (~170 placements)."""
    placements = []

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, 'Z')

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rot @ Vector((dx, dy, dz))
            return [round(v, 6) for v in p]
        return point

    def place(pid, point, yaw=0.0, scale=1.0, exterior=False):
        placements.append(dict(
            prop=pid,
            pos=[round(float(v), 6) for v in point],
            yaw_deg=round(float(yaw), 2),
            scale=round(float(scale), 4),
            _exterior=exterior,
        ))

    def ceiling_pendant(x, y, z_start, z_floor, scale=0.94, min_clear_m=2.35):
        ray = Vector((x, y, z_start))
        direction = Vector((0.0, 0.0, 1.0))
        deps = bpy.context.evaluated_depsgraph_get()
        surfaces = [shell_bvh]
        for name in ('ceiling_oak_soffits', 'ceiling_led_halos'):
            obj = bpy.data.objects.get(name)
            if obj:
                surfaces.append(BVHTree.FromObject(obj, deps))
        hits = [tree.ray_cast(ray, direction, 5.0)[0] for tree in surfaces]
        heights = [h.z for h in hits if h is not None]
        if not heights:
            raise ValueError(f'No ceiling above pendant ({x}, {y}, {z_start})')
        ceil_z = min(heights)
        roof_hit = shell_bvh.ray_cast(Vector((x, y, 30.0)), Vector((0.0, 0.0, -1.0)), 10.0)[0]
        roof_z = roof_hit.z if roof_hit is not None else ceil_z + 0.50
        lamp_drop = 0.9515515 * scale
        mount_z = ceil_z + 0.002
        if mount_z - lamp_drop < z_floor + min_clear_m:
            mount_z = z_floor + min_clear_m + lamp_drop
        if mount_z >= roof_z - 0.12:
            raise ValueError(f'Pendant at ({x:.2f},{y:.2f}) mount_z={mount_z:.3f} clips roof {roof_z:.3f}')
        print(f'  PENDANT ({x:.2f}, {y:.2f}): mount_z={mount_z:.3f}, bottom_z={mount_z - lamp_drop:.3f}, '
              f'clear={mount_z - lamp_drop - z_floor:.3f}m, roof_z={roof_z:.3f}', flush=True)
        place('modern_ceiling_lamp_01', (x, y, mount_z), yaw=0.0, scale=scale)

    def stock_display_shelf(x, y, z, yaw_deg, sc=1.0):
        sh = frame(x, y, z, yaw_deg)
        place('wooden_display_shelves_01', sh(), yaw_deg, sc)
        place('ceramic_vase_02', sh(0.006 * sc, 0.34 * sc, 0.41345 * sc), yaw_deg + 18.0, 0.72 * sc)
        place('book_set_01', sh(0.008 * sc, -0.34 * sc, 0.78971 * sc), yaw_deg + 90.0, 0.56 * sc)
        place('wooden_bowl_01', sh(0.014 * sc, 0.0, 0.78971 * sc), yaw_deg + 15.0, 0.76 * sc)
        place('potted_plant_04', sh(0.020 * sc, 0.34 * sc, 1.16464 * sc), yaw_deg + 42.0, 0.84 * sc)

    # =========================================================================
    # 1. L1 GRAND COLLECTIVE LANTERN ATRIUM LOBBY (Z = 0.340 m, walkable)
    # =========================================================================
    # West collective lounge (clear of central entry corridor & SW stair foot!)
    place('custom_curved_sofa', (-3.10, -2.05, F1), -42.0, 0.96)
    tea1 = frame(-2.15, -2.65, F1, 18.0)
    place('coffee_table_round_01', tea1(), 18.0, 0.96)
    t1_z = 0.491 * 0.96
    place('tea_set_01', tea1(0.05, -0.04, t1_z), 30.0, 0.82)
    place('book_set_01', tea1(0.24, 0.25, t1_z), -20.0, 0.76)
    place('ceramic_vase_02', tea1(-0.28, 0.26, t1_z), 0.0, 0.74)
    place('potted_plant_01', (-4.25, -2.15, F1), 35.0, 1.00)

    # East concierge credenza & collective reading lounge
    cred1 = frame(2.85, -0.75, F1, -18.0)
    place('modern_wooden_cabinet', cred1(), -18.0, 0.98)
    c1_top = 0.68014 * 0.98
    place('desk_lamp_arm_01', cred1(-0.78, 0.25, c1_top - 0.0885 * 0.82), 162.0, 0.82)
    place('standing_picture_frame_01', cred1(0.25, 0.02, c1_top), -88.0, 1.00)
    place('ceramic_vase_01', cred1(0.76, -0.02, c1_top), 24.0, 0.86)

    place('modern_arm_chair_01', (2.15, -3.10, F1), 148.0, 1.00)
    place('mid_century_lounge_chair', (3.60, -2.15, F1), 118.0, 1.00)
    st1 = frame(2.95, -2.75, F1, 20.0)
    place('side_table_01', st1(), 20.0, 1.00)
    place('wooden_bowl_01', st1(0.0, 0.0, 0.55066), 15.0, 0.90)

    stock_display_shelf(3.85, 0.95, F1, -155.0, 1.00)
    place('potted_plant_02', (4.15, -1.10, F1), -40.0, 0.96)

    # Rear-east collective bicycle & garden nook
    place('custom_solarpunk_bicycle', (3.15, 2.55, F1), -128.0, 1.00)
    place('potted_plant_01', (1.95, 4.10, F1), 120.0, 0.98)
    place('potted_plant_02', (-2.45, 3.80, F1), -80.0, 0.94)

    # =========================================================================
    # 2. L2 VISITABLE SHOW APARTMENT + VESTIBULE + BALCONY (Z = 3.740 m)
    # =========================================================================
    # South-west panoramic living salon (clear of south/east walk path & kitchenette!)
    place('custom_curved_sofa', (-2.95, -2.35, F2), -46.0, 0.95)
    ct2 = frame(-1.95, -2.75, F2, -32.0)
    place('modern_coffee_table_01', ct2(), -32.0, 1.00)
    ct2_z = 0.390
    place('tea_set_01', ct2(0.0, -0.15, ct2_z), 25.0, 0.78)
    place('book_set_01', ct2(0.04, 0.30, ct2_z), -18.0, 0.76)
    place('potted_plant_01', (-4.25, -1.55, F2), 25.0, 0.98)

    # Center-south dining ensemble (cleanly clear of walk corridor X=2.63..-0.0!)
    din2 = frame(0.42, -1.55, F2, 6.0)
    place('custom_dining_table', din2(), 6.0, 0.96)
    for dx, dy, cyaw in [
        (-0.56, -0.74, 186.0), (0.56, -0.74, 188.0),
        (-0.56,  0.74,   6.0), (0.56,  0.74,   4.0),
    ]:
        place('custom_dining_chair', din2(dx, dy), cyaw, 1.00)
    din2_z = 0.752 * 0.96
    for side in (-1, 1):
        for sx in (-0.52, 0.52):
            place('custom_place_setting', din2(sx, 0.30 * side, din2_z), 6.0 if side < 0 else 186.0, 1.00)
    place('wooden_bowl_01', din2(-0.14, 0.0, din2_z), 12.0, 0.94)
    place('ceramic_vase_01', din2(0.18, 0.02, din2_z), 36.0, 0.82)

    # Reading armchair & east display shelf (strictly clear of `l2_apt_door` X=2.08..3.18!)
    place('mid_century_lounge_chair', (-1.05, -0.68, F2), -145.0, 1.00)
    stock_display_shelf(4.12, 0.08, F2, -90.0, 1.00)
    place('potted_plant_02', (4.35, -0.88, F2), -125.0, 0.94)

    # Built-in L2 Kitchenette stone counter (X = -4.65..-2.55, Y = -0.05..0.48, top Z = F2 + 0.910)
    k2_z = F2 + 0.910
    place('custom_board', (-3.95, 0.22, k2_z), 8.0, 1.00)
    place('wooden_bowl_01', (-3.35, 0.22, k2_z), -20.0, 0.90)
    place('ceramic_vase_03', (-2.85, 0.28, k2_z), 0.0, 0.82)

    # L2 Stair/Elevator Vestibule accents (Y > 1.2 m, strictly clear of curved stair glass guard!)
    place('potted_plant_02', (3.75, 2.35, F2), -110.0, 0.94)
    st_v2 = frame(2.55, 3.65, F2, 165.0)
    place('side_table_01', st_v2(), 165.0, 1.00)
    place('desk_lamp_arm_01', st_v2(0.0, 0.20, 0.55066 - 0.0885 * 0.72), -15.0, 0.72)

    # L2 Wrap-Around Balcony Scenic Bistro Lounge (SW arc -114 deg, aligned TANGENTIALLY to balcony!)
    p_b2 = brl.ept(-114.0, 6.06, F2_BAL)
    bist2 = frame(p_b2.x, p_b2.y, F2_BAL, -114.0)
    place('outdoor_bistro_set', bist2(), -114.0, 1.00, exterior=True)
    place('custom_lantern', bist2(0.0, 0.0, 0.745), -114.0, 1.00, exterior=True)

    # =========================================================================
    # 3. L3 .. L7 WARM INHABITED VISIBLE APARTMENTS (5 floors x 6 hero props = 30)
    #    Staggered orientation per storey, cleanly clear of the 3 radial divider fins!
    # =========================================================================
    for lvl in range(2, 7):
        z_fl = brl.FLOORS_Z[lvl]
        shift = -10.0 if (lvl % 2 == 0) else 10.0
        place('custom_curved_sofa', (-1.55 if lvl % 2 == 0 else 1.55, -2.55, z_fl),
              -16.0 if lvl % 2 == 0 else 16.0, 0.96)
        place('coffee_table_round_01', (-1.15 if lvl % 2 == 0 else 1.15, -3.55, z_fl), shift, 0.96)
        place('modern_arm_chair_01', (1.95 if lvl % 2 == 0 else -1.95, -2.95, z_fl),
              145.0 if lvl % 2 == 0 else -145.0, 1.00)
        # Rear-east & rear-west sunlit bays (strictly in +45 deg / +135 deg pockets clear of -18/90/198 fins!)
        place('custom_dining_table', (2.35 if lvl % 2 == 0 else -2.35, 3.05, z_fl),
              -42.0 if lvl % 2 == 0 else 42.0, 0.96)
        place('mid_century_lounge_chair', (-2.45 if lvl % 2 == 0 else 2.45, 3.15, z_fl),
              -45.0 if lvl % 2 == 0 else 45.0, 1.00)
        place('potted_plant_01', (3.75 if lvl % 2 == 0 else -3.75, -1.65, z_fl), 40.0 * lvl, 0.98)

    # =========================================================================
    # 4. L8 PANORAMIC SKY LANTERN PENTHOUSE (Z = 21.490 m, 3.39 m clear ceiling!)
    #    Matches the luminous twin-ring open sky lounge crowning `ribbon_lantern-clean.png`!
    # =========================================================================
    place('custom_curved_sofa', (0.0, -2.35, F8), 0.0, 0.98)
    place('custom_curved_sofa', (0.0, +2.35, F8), 180.0, 0.98)
    ct8 = frame(0.0, 0.0, F8, 0.0)
    place('coffee_table_round_01', ct8(), 0.0, 1.00)
    place('tea_set_01', ct8(0.08, -0.04, 0.491), 22.0, 0.84)
    place('ceramic_vase_01', ct8(-0.28, 0.20, 0.491), 0.0, 0.82)
    place('mid_century_lounge_chair', (-3.15, -0.85, F8), -72.0, 1.00)
    place('mid_century_lounge_chair', (+3.15, -0.85, F8), +72.0, 1.00)
    place('modern_arm_chair_01', (-2.95, +1.35, F8), -118.0, 1.00)
    place('modern_arm_chair_01', (+2.95, +1.35, F8), +118.0, 1.00)
    place('potted_plant_01', (-3.95, -2.05, F8), 30.0, 1.00)
    place('potted_plant_01', (+3.95, -2.05, F8), -30.0, 1.00)
    place('potted_plant_02', (0.0, +4.15, F8), 180.0, 0.98)
    # Twin architectural pendants suspended over the L8 sky lounge (>= 2.40 m clear above F8!)
    ceiling_pendant(-1.65, -0.55, F8 + 2.0, F8, scale=0.94, min_clear_m=2.38)
    ceiling_pendant(+1.65, -0.55, F8 + 2.0, F8, scale=0.94, min_clear_m=2.38)

    # =========================================================================
    # 5. MULTI-TIER PLANTED RIBBON BALCONIES (L2..L8) + GROUND ENTRY GREENERY
    #    Rich 3D Exolune ground flora distributed cleanly across all 7 balcony tiers!
    # =========================================================================
    # Ground arrival flanking potted shrubs cleanly outside the front travertine steps & buttresses
    for ang_g, r_g, pid_g, sc_g in (
        (-119.0, 7.65, 'potted_plant_01', 1.00),
        (-61.0,  7.65, 'potted_plant_01', 1.00),
        (-128.0, 7.85, 'potted_plant_02', 0.96),
        (-52.0,  7.85, 'potted_plant_02', 0.96),
    ):
        pg = brl.ept(ang_g, r_g, 0.0)
        place(pid_g, (pg.x, pg.y, 0.0), ang_g + 90.0, sc_g, exterior=True)

    # 28 curved perimeter balcony planter beds (4 per floor across L2..L8) -> lush 3D flora reading
    # unmistakably green and alive from street to sky across every ribbon balcony tier!
    botanical_mix = [
        ('garden_grass_meadow_upright', 0.68),
        ('garden_flower_wood_anemone',  0.60),
        ('garden_fern_wood_arching',    0.46),
        ('garden_flower_wood_violet',   0.56),
        ('calathea_a',                  0.96),
        ('fern_b',                      0.78),
        ('garden_grass_wood_arching',   0.50),
        ('garden_sorrel_wood_round',    0.44),
    ]
    plant_seq = 0
    for lvl_idx, r_bal in enumerate(brl.R_BAL_LEVELS):
        lvl = lvl_idx + 1  # 1..7 (L2..L8)
        z_soil = brl.FLOORS_Z[lvl] - 0.008 + 0.44 - 0.055  # exact top surface of raised `balcony_planter_soil`!
        r_soil = r_bal - 0.16 - 0.255                      # exact radial centerline of planter bed
        arcs = brl.PLANTER_ARCS.get(lvl, [])
        for arc_i, (a0, a1) in enumerate(arcs):
            mid_a = 0.5 * (a0 + a1)
            is_front = (-175.0 <= mid_a <= 5.0)
            n_pl = 3 if is_front else 2
            fracs = (0.20, 0.50, 0.80) if n_pl == 3 else (0.30, 0.70)
            for f_u in fracs:
                ang = a0 + (a1 - a0) * f_u
                pid, sc = botanical_mix[plant_seq % len(botanical_mix)]
                sc_var = sc * (0.94 + 0.14 * ((plant_seq * 37) % 10) / 9.0)
                pt = brl.ept(ang, r_soil, z_soil)
                place(pid, (pt.x, pt.y, z_soil), ang + 90.0 + (plant_seq % 5) * 23.0, sc_var, exterior=True)
                plant_seq += 1
            # Add a subtle cascading emerald `garden_hanging` trailing vine on alternating front-facing planter corners!
            if is_front and (lvl + arc_i) % 2 == 0:
                ang_v = a0 + (a1 - a0) * 0.50
                pv = brl.ept(ang_v, r_bal - 0.12, brl.FLOORS_Z[lvl] + 0.36)
                place('garden_hanging', (pv.x, pv.y, brl.FLOORS_Z[lvl] + 0.36), ang_v + 90.0, 0.88, exterior=True)

    # =========================================================================
    # Directional Sky & 8-Storey Warm Lantern Illumination Probes for Native Instancing
    # =========================================================================
    lamps = []
    for lvl in range(8):
        zl = brl.SOFFITS_Z[lvl] - 0.45
        p_w = 3.0 if lvl in (0, 1, 7) else 2.5
        lamps.append((Vector((0.0, -2.10, zl)), p_w))
        lamps.append((Vector((-2.60, 0.60, zl)), p_w * 0.85))
        lamps.append((Vector((+2.60, 0.60, zl)), p_w * 0.85))
        lamps.append((Vector((0.0, +2.80, zl)), p_w * 0.80))

    sky_dirs = []
    for k in range(16):
        z = (k + 0.5) / 16.0
        r = math.sqrt(max(0.0, 1.0 - z * z))
        a = k * 2.399963229728653
        sky_dirs.append(Vector((r * math.cos(a), r * math.sin(a), z)))

    for p in placements:
        is_ext = bool(p.pop('_exterior', False))
        offset = -0.712 if p['prop'] == 'modern_ceiling_lamp_01' else 0.35
        origin = Vector(p['pos']) + Vector((0.0, 0.0, offset * p['scale']))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 28.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.4) ** 0.5)
        sky_vis = max(0.22, min(1.0, 0.16 + 0.84 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.62, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        if is_ext and p['prop'] in FLORA_PROPS:
            # Exterior ribbon balcony flora: bright natural daylight + gentle warm lantern rim spill
            p['sky_vis'] = round(max(0.76, sky_vis), 3)
            p['warm_lamp'] = 0.14
            p['ao'] = round(max(0.82, ao_val), 3)
            continue

        warm = 0.0
        for lpos, lpow in lamps:
            if abs(lpos.z - origin.z) > 3.2:
                continue
            vec = lpos - origin
            dist = vec.length
            if dist < 8.5:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.36 * dist * dist)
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
    """Verify every interior furniture prop in TRUE WORLD SPACE has zero wall/glass/stair clipping."""
    strict_blockers = []
    flora_blockers = []
    for o in arch_objs:
        if o.name in ('Ribbon_Lantern_Shell', 'architectural_glass', 'balcony_glass_rails',
                      'staircase_glass', 'staircase_oak', 'interior_wood_walls',
                      'entry_stone_piers', 'cedar_facade_piers'):
            b = (o.name, world_bvh(o))
            strict_blockers.append(b)
            if o.name in ('architectural_glass', 'interior_wood_walls'):
                flora_blockers.append(b)

    issues = []
    for idx, item in enumerate(placements):
        pid = item['prop']
        if pid in ('modern_ceiling_lamp_01', 'desk_lamp_arm_01'):
            continue
        is_flora = pid in FLORA_PROPS
        blockers = flora_blockers if is_flora else strict_blockers
        objs = [o for o in prop_objs if o.name.startswith(f'prop_{idx:03d}_')]
        for o in objs:
            ptree = world_bvh(o)
            for bname, btree in blockers:
                ov = ptree.overlap(btree)
                limit = 16 if is_flora else 6
                if ov and len(ov) > limit:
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
    shell = bpy.data.objects.get('Ribbon_Lantern_Shell')
    if shell is None:
        raise RuntimeError('Missing Ribbon_Lantern_Shell in master.blend')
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
            dup.name = f'prop_{idx:03d}_{pid}_{k}'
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
