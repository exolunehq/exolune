"""Assemble curated 3-storey AAA CC0 furnishing on `shell_duplex` (`props.json` + `maison.blend`).

Reuses the prepared 42-prop bank (`E:/ExoluneAssets/maison-aaa-2026-12-12/prepared`)
and follows the exact V10 `assemble_furnished_house.py` contract required by
`furnished_contacts.py`, `cook.py`, `materials.py`, and `deliver_furnished_batch.py`.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_shell_duplex as bsd

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 3-storey architectural furnishing matching `shell_duplex-clean.png` & `shell_duplex-board.png`."""
    placements = []
    deps = bpy.context.evaluated_depsgraph_get()

    def frame(x, y, z, angle):
        rotation = Matrix.Rotation(math.radians(angle), 3, 'Z')

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rotation @ Vector((dx, dy, dz))
            return [round(v, 6) for v in p]

        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(dict(prop=pid, pos=[round(float(v), 6) for v in point], yaw_deg=float(yaw), scale=float(scale)))

    def ray_surface_z(x, y, z_start, z_dist=1.5, extra_names=()):
        surfaces = [shell_bvh]
        for nm in extra_names:
            o = bpy.data.objects.get(nm)
            if o:
                surfaces.append(BVHTree.FromObject(o, deps))
        hits = [t.ray_cast((x, y, z_start), (0.0, 0.0, -1.0), z_dist)[0] for t in surfaces]
        valid = [h.z for h in hits if h is not None]
        if not valid:
            raise ValueError(f"No supporting surface under ({x:.2f}, {y:.2f}, {z_start:.2f})")
        return max(valid)

    def ceiling_pendant(x, y, storey_floor_z, target_clear_m, scale=0.95, upper_limit_z=None):
        """Place modern_ceiling_lamp_01 (native z in [-0.952, 0.000]) at true 1:1 scale with guaranteed
        head clearance and upper cord tucked strictly inside the floor/roof cavity (zero pokethrough!)."""
        ceil_surfaces = [shell_bvh]
        for nm in ('ceiling_oak_medallions', 'ceiling_led_halos'):
            o = bpy.data.objects.get(nm)
            if o:
                ceil_surfaces.append(BVHTree.FromObject(o, deps))
        chits = [t.ray_cast(Vector((x, y, storey_floor_z + 1.50)), (0.0, 0.0, 1.0), 4.0)[0] for t in ceil_surfaces]
        valid_c = [h.z for h in chits if h is not None]
        if not valid_c:
            raise ValueError(f"No ceiling above pendant ({x:.2f}, {y:.2f})")
        actual_ceil_z = min(valid_c)

        up_surfaces = [shell_bvh]
        for nm in ('interior_l2_floor', 'interior_l3_floor', 'solar_pv_arrays'):
            o = bpy.data.objects.get(nm)
            if o:
                up_surfaces.append(BVHTree.FromObject(o, deps))
        uhits = [t.ray_cast(Vector((x, y, actual_ceil_z + 0.12)), (0.0, 0.0, 1.0), 10.0)[0] for t in up_surfaces]
        valid_u = [h.z for h in uhits if h is not None]
        outer_hit = shell_bvh.ray_cast(Vector((x, y, 25.0)), (0.0, 0.0, -1.0), 30.0)[0]
        outer_z = outer_hit.z if outer_hit is not None else 99.0
        cavity_top = min(valid_u) if valid_u else outer_z

        lamp_h = 0.952 * scale
        desired_pos_z = storey_floor_z + target_clear_m + lamp_h
        # Strictly >= 0.06 m below upper floor/deck AND >= 0.08 m below outer roof skin!
        max_safe_z = min(cavity_top - 0.06, outer_z - 0.08)
        if upper_limit_z is not None:
            max_safe_z = min(max_safe_z, upper_limit_z)
        pos_z = max(actual_ceil_z + 0.002, min(desired_pos_z, max_safe_z))
        bottom_z = pos_z - lamp_h
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"bottom={bottom_z:.3f} (+{bottom_z - storey_floor_z:.3f} m above floor), "
            f"cavity_top={cavity_top:.3f} (margin={cavity_top - pos_z:.3f} m)",
            flush=True,
        )
        place('modern_ceiling_lamp_01', (x, y, pos_z), 0.0, scale)

    S = bsd.SCALE
    f1 = bsd.FLOOR_L1_Z
    d1 = bsd.DECK_L1_Z
    f2 = bsd.FLOOR_L2_Z
    d2 = bsd.DECK_L2_Z
    f3 = bsd.FLOOR_L3_Z
    d3 = bsd.DECK_L3_Z

    # =========================================================================
    # LEVEL 1 — GROUND FLOOR FRONT SWEEPING TIMBER DECK (Z = 0.5625 m)
    # =========================================================================
    t1 = frame(-2.60 * S, -5.05 * S, d1, 14.0)
    place('custom_terrace_set', t1(), 14.0, 1.00)
    place('custom_lantern', t1(0.04, 0.0, 0.752 * 1.00), 14.0, 1.00)
    place('potted_plant_01', (-5.65 * S, -3.95 * S, d1), 28.0, 1.00)
    place('potted_plant_02', (-4.20 * S, -5.25 * S, d1), -42.0, 0.96)
    place('potted_plant_02', (0.85 * S, -6.20 * S, d1), 65.0, 0.92)
    # Full-size 1:1 Solarpunk bicycle parked neatly on flat timber deck beside right louvers
    place('custom_solarpunk_bicycle', (5.15 * S, -3.55 * S, d1), 16.0, 1.00)

    # =========================================================================
    # LEVEL 1 — LEFT OVAL LOUNGE (Z = 0.625 m, X in [-9.5, -4.3])
    # =========================================================================
    place('custom_curved_sofa', (-6.80, 0.85, f1), 16.0, 0.96)
    l1_lt = frame(-6.70, -0.95, f1, 16.0)
    place('modern_coffee_table_01', l1_lt(), 106.0, 1.00)
    place('book_set_01', l1_lt(-0.14, 0.02, 0.39 * 1.00), 16.0, 0.92)
    place('ceramic_vase_02', l1_lt(0.24, -0.04, 0.39 * 1.00), 0.0, 0.82)
    place('potted_plant_01', (-8.75, -0.40, f1), 40.0, 1.00)
    place('side_table_01', (-4.75, 0.60, f1), 15.0, 1.00)
    place('desk_lamp_arm_01', (-4.75, 0.78, f1 + 0.55066 * 1.00 - 0.0885 * 0.78), 195.0, 0.78)
    ceiling_pendant(-5.50 * S, -0.25 * S, f1, target_clear_m=2.28, scale=0.95)

    # =========================================================================
    # LEVEL 1 — CENTRAL GRAND LIVING, DINING & KITCHEN HALL (Z = 0.625 m)
    # =========================================================================
    # Dining area (left-center, true 1:1 dining table & 6 chairs!)
    dining = frame(-1.15 * S, -0.85 * S, f1, 6.0)
    place('custom_dining_table', dining(), 6.0, 1.00)
    for dx, dy, cyaw in [
        (-0.62, -0.75, 184.0), (0.01, -0.78, 186.0), (0.63, -0.75, 190.0),
        (-0.62, 0.75, 8.0), (0.00, 0.79, 4.0), (0.62, 0.75, 2.0),
    ]:
        place('custom_dining_chair', dining(dx, dy), cyaw, 1.00)
    for side in (-1, 1):
        for px in (-0.56, 0.0, 0.56):
            place('custom_place_setting', dining(px, 0.31 * side, 0.752 * 1.00), 6.0 if side < 0 else 186.0, 1.00)
    place('wooden_bowl_01', dining(-0.18, 0.02, 0.752 * 1.00), 12.0, 0.96)
    place('ceramic_vase_01', dining(0.24, -0.04, 0.752 * 1.00), 35.0, 0.84)
    ceiling_pendant(-1.15 * S, -0.85 * S, f1, target_clear_m=2.22, scale=0.95)

    # Grand central curved lounge (true 1:1 sofa, round coffee table, lounge & accent chairs!)
    place('custom_curved_sofa', (2.30, 0.65, f1), -10.0, 0.98)
    ct1 = frame(1.95, -1.25, f1, -10.0)
    place('coffee_table_round_01', ct1(), -10.0, 0.98)
    place('tea_set_01', ct1(0.05, -0.05, 0.491 * 0.98), 18.0, 0.88)
    place('ceramic_vase_02', ct1(-0.28, 0.28, 0.491 * 0.98), 0.0, 0.80)
    place('mid_century_lounge_chair', (5.25, -0.65, f1), -78.0, 0.98)
    place('modern_arm_chair_01', (0.60, -2.35, f1), 135.0, 0.98)

    # Rear credenza & display shelves along the rear curved wall (clear of WELL_12 & kitchen!)
    cred1 = frame(-4.20 * S, 3.65 * S, f1, 24.0)
    place('modern_wooden_cabinet', cred1(), 24.0, 0.98)
    ctop1 = 0.68014 * 0.98
    place('desk_lamp_arm_01', cred1(-0.76, 0.24, ctop1 - 0.0885 * 0.78), 204.0, 0.78)
    place('book_set_01', cred1(-0.18, -0.02, ctop1), 24.0, 0.95)
    place('standing_picture_frame_01', cred1(0.35, 0.02, ctop1), -55.0, 1.00)
    place('ceramic_vase_01', cred1(0.78, -0.02, ctop1), 15.0, 0.90)

    sh1 = frame(0.55 * S, 4.35 * S, f1, -86.0)
    place('wooden_display_shelves_01', sh1(), -86.0, 1.00)
    place('book_set_01', sh1(0.008, -0.35, 0.78971), 4.0, 0.56)
    place('ceramic_vase_03', sh1(0.012, 0.0, 1.16464), 0.0, 0.76)
    place('potted_plant_04', sh1(0.025, 0.35, 1.16464), 40.0, 0.88)
    place('ceramic_vase_02', sh1(0.006, 0.35, 0.41345), 10.0, 0.74)
    place('wooden_bowl_01', sh1(0.016, 0.0, 0.78971), 16.0, 0.80)

    # Kitchen island counter props (island centered at 2.60*S, 3.65*S, yaw=-6, top Z = f1 + 0.910 m!)
    ki = frame(2.60 * S, 3.65 * S, f1 + bsd.KITCHEN_COUNTER_HEIGHT_M, -6.0)
    place('wooden_bowl_01', ki(-0.98, -0.08), 15.0, 0.88)
    place('custom_board', ki(-0.04, -0.05), -4.0, 1.00)
    place('potted_plant_04', ki(1.02, 0.14), -25.0, 0.92)
    ceiling_pendant(2.60 * S, 3.65 * S, f1, target_clear_m=2.24, scale=0.95)

    # Lush interior plants on L1
    place('potted_plant_01', (5.45 * S, 2.35 * S, f1), -45.0, 1.00)
    place('potted_plant_02', (5.65 * S, 0.65 * S, f1), 80.0, 0.94)
    place('potted_plant_01', (-6.35 * S, 2.45 * S, f1), 110.0, 0.98)

    # =========================================================================
    # LEVEL 2 — PANORAMIC LIVING LOUNGE (Z = 4.400 m) + TERRACE (Z = 4.375 m)
    # =========================================================================
    place('custom_curved_sofa', (0.35, 2.15, f2), 4.0, 0.96)
    ct2 = frame(0.35, 0.35, f2, 4.0)
    place('coffee_table_round_01', ct2(), 4.0, 0.96)
    place('tea_set_01', ct2(0.04, -0.04, 0.491 * 0.96), 24.0, 0.86)
    place('book_set_01', ct2(-0.28, 0.24, 0.491 * 0.96), 35.0, 0.88)
    place('mid_century_lounge_chair', (-2.55 * S, -0.45 * S, f2), 58.0, 0.96)
    place('modern_arm_chair_01', (2.40 * S, -0.45 * S, f2), -55.0, 0.96)

    # Rear-left reading sideboard on L2
    cred2 = frame(-3.75 * S, 1.65 * S, f2, 34.0)
    place('modern_wooden_cabinet', cred2(), 34.0, 0.95)
    ctop2 = 0.68014 * 0.95
    place('desk_lamp_arm_01', cred2(-0.68, 0.22, ctop2 - 0.0885 * 0.74), 214.0, 0.74)
    place('ceramic_vase_03', cred2(0.42, 0.0, ctop2), 0.0, 0.88)
    place('standing_picture_frame_01', cred2(-0.08, 0.02, ctop2), -30.0, 0.96)
    place('potted_plant_02', (-4.85, 0.05, f2), 25.0, 0.94)
    place('potted_plant_02', (3.10 * S, 1.30 * S, f2), -75.0, 0.92)
    # L2 chandelier centered dead-on over round coffee table ct2 AND L2 ceiling medallion (cord tucked cleanly inside L2->L3 slab cavity!)
    ceiling_pendant(0.35, 0.35, f2, target_clear_m=2.18, scale=0.90, upper_limit_z=d3 - 0.07)

    # Level 2 Panoramic Outdoor Terrace Seating & Botanical Accents
    for tx, ty, yaw, sc in [
        (-6.75 * S, -0.85 * S, 35.0, 1.00),
        (6.65 * S, -0.35 * S, -40.0, 1.00),
    ]:
        tz = ray_surface_z(tx, ty, d2 + 0.60, 1.2)
        place('outdoor_bistro_set', (tx, ty, tz), yaw, sc)
        place('custom_lantern', (tx, ty, tz + 0.745 * sc), yaw, 0.96)

    for pid, px, py, yaw, sc in [
        ('potted_plant_01', -7.05 * S, 1.35 * S, 20.0, 0.98),
        ('potted_plant_02', -5.45 * S, -2.05 * S, -50.0, 0.92),
        ('potted_plant_02', 5.65 * S, -1.85 * S, 70.0, 0.92),
        ('potted_plant_01', 7.10 * S, 1.55 * S, -110.0, 0.96),
    ]:
        tz = ray_surface_z(px, py, d2 + 0.60, 1.2)
        place(pid, (px, py, tz), yaw, sc)

    # =========================================================================
    # LEVEL 3 — CROWN PENTHOUSE MASTER SUITE (Z = 7.650 m) + UPPER TERRACE (Z = 7.500 m)
    # =========================================================================
    bed_f = frame(6.30, 4.85, f3, -22.0)
    place('custom_platform_bed', bed_f(), -22.0, 0.98)
    for side in (-1, 1):
        place('side_table_01', bed_f(1.42 * side, 0.45), -22.0, 0.96)
        place('desk_lamp_arm_01', bed_f(1.42 * side, 0.62, 0.55066 * 0.96 - 0.0885 * 0.70), 158.0, 0.70)
    place('ceramic_vase_02', bed_f(1.30, 0.38, 0.55066 * 0.96), 0.0, 0.70)
    place('modern_arm_chair_01', (3.75, 2.85, f3), 148.0, 0.96)
    read3 = frame(4.95, 2.85, f3, -18.0)
    place('modern_coffee_table_01', read3(), -18.0, 0.95)
    place('book_set_01', read3(0.0, -0.14, 0.39 * 0.95), 72.0, 0.84)
    place('standing_picture_frame_01', read3(0.02, 0.22, 0.39 * 0.95), -40.0, 0.95)
    place('potted_plant_02', (6.10, 3.05, f3), -105.0, 0.92)
    ceiling_pendant(3.85 * S, 2.90 * S, f3, target_clear_m=2.30, scale=0.95)

    # Level 3 Panoramic Upper Terrace (atop Level 2 roof, Z = 7.500 m; strictly inside L3 glass balustrade!)
    tz3_set = ray_surface_z(-2.15 * S, 1.35 * S, d3 + 0.60, 1.2)
    t3 = frame(-2.15 * S, 1.35 * S, tz3_set, 26.0)
    place('custom_terrace_set', t3(), 26.0, 0.98)
    place('custom_lantern', t3(0.04, 0.0, 0.752 * 0.98), 26.0, 1.00)
    for pid, px, py, yaw, sc in [
        ('potted_plant_01', -3.35 * S, 2.75 * S, 35.0, 0.96),
        ('potted_plant_02', -3.05 * S, -0.45 * S, -55.0, 0.92),
        ('potted_plant_02', -0.95 * S, -1.35 * S, 25.0, 0.90),
    ]:
        tz = ray_surface_z(px, py, d3 + 0.60, 1.2)
        place(pid, (px, py, tz), yaw, sc)

    # =========================================================================
    # GARDEN BASE BOTANICAL ACCENTS (Z = -0.02 m, clear of 4 approach steps!)
    # =========================================================================
    for pid, px, py, pz, yaw, sc in [
        ('moss_rock_a', -8.35 * S, -5.10 * S, -0.10, 48.0, 0.38),
        ('moss_rock_b', -6.85 * S, -6.55 * S, -0.08, 125.0, 0.34),
        ('moss_rock_c', 7.35 * S, -5.65 * S, -0.10, -40.0, 0.32),
        ('fern_a', -7.85 * S, -5.95 * S, -0.02, 22.0, 1.00),
        ('calathea_a', -6.25 * S, -6.95 * S, -0.02, -45.0, 0.98),
        ('fern_b', 6.55 * S, -6.20 * S, -0.02, 70.0, 0.92),
        ('calathea_b', 1.25 * S, -8.35 * S, -0.02, 15.0, 0.96),
        ('fern_a', -1.55 * S, -8.35 * S, -0.02, -80.0, 0.98),
    ]:
        place(pid, (px, py, pz), yaw, sc)

    # =========================================================================
    # Directional sky visibility, AO & warm interior lamp probes for CITYLIB1 instancing
    # =========================================================================
    lamps = [
        (Vector((-5.45 * S, -0.25 * S, bsd.CEIL_L1_Z - 0.36)), 4.2),
        (Vector((1.10 * S, -0.35 * S, bsd.CEIL_L1_Z - 0.34)), 5.2),
        (Vector((-1.15 * S, -0.85 * S, bsd.CEIL_L1_Z - 0.44)), 3.9),
        (Vector((2.60 * S, 3.65 * S, bsd.CEIL_L1_Z - 0.40)), 3.6),
        (Vector((5.40 * S, -2.85 * S, bsd.CEIL_L1_Z - 0.55)), 2.9),
        (Vector((0.35, 0.35, bsd.CEIL_L2_Z - 0.34)), 4.6),
        (Vector((-3.20 * S, 0.55 * S, bsd.CEIL_L2_Z - 0.42)), 3.4),
        (Vector((4.45 * S, -0.35 * S, bsd.CEIL_L2_Z - 0.52)), 2.9),
        (Vector((3.85 * S, 2.95 * S, bsd.CEIL_L3_Z - 0.38)), 4.4),
        (Vector((4.95 * S, 3.85 * S, bsd.CEIL_L3_Z - 0.62)), 3.1),
    ]
    sky_dirs = []
    for k in range(16):
        zz = (k + 0.5) / 16.0
        rr = math.sqrt(max(0.0, 1.0 - zz * zz))
        aa = k * 2.399963229728653
        sky_dirs.append(Vector((rr * math.cos(aa), rr * math.sin(aa), zz)))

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
                ao_sum += min(1.0, (dist / 2.6) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))
        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 11.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.20 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.27 * dist * dist)
        p['sky_vis'] = round(sky_vis, 3)
        p['warm_lamp'] = round(min(1.65, warm), 3)
        p['ao'] = round(ao_val, 3)

    return placements


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--arch', type=Path, required=True, help='Folder containing master.blend + source.json')
    p.add_argument('--bank', type=Path, default=PREPARED_BANK_DEFAULT)
    p.add_argument('--out', type=Path, default=None)
    p.add_argument('--save-furnished', action='store_true')
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
    a.bank = a.bank.resolve()
    out_dir = (a.out or a.arch).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(a.arch / 'master.blend'))
    shell = bpy.data.objects.get('Tripo_Carved_Shell')
    if shell is None:
        raise RuntimeError('Missing Tripo_Carved_Shell in master.blend')
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    placements = build_prop_placements(shell_bvh)
    sources = {}
    for pid in sorted({item['prop'] for item in placements}):
        model = a.bank / pid
        source_file = model / 'source.json'
        meta = json.loads(source_file.read_text(encoding='utf8'))
        digest = sha256_file(model / 'master.glb')
        if meta['id'] != pid or digest != meta['master_sha256']:
            raise ValueError(f'Prepared prop source mismatch: {pid}')
        sources[pid] = dict(master_sha256=digest, source_sha256=sha256_file(source_file))

    props_doc = {
        'models': sources,
        'schema': 1,
        'prop_bank': str(a.bank),
        'count': len(placements),
        'placements': placements,
    }
    props_path = out_dir / 'props.json'
    props_path.write_text(json.dumps(props_doc, indent=2) + '\n', encoding='utf8')
    print(f"WROTE {props_path}: {len(placements)} AAA prop placements ({len(sources)} unique models)", flush=True)

    src_json_p = a.arch / 'source.json'
    if src_json_p.exists():
        src = json.loads(src_json_p.read_text(encoding='utf8'))
        src['props'] = str(props_path)
        src['props_sha256'] = sha256_file(props_path)
        src.setdefault('tools', {})[Path(__file__).name] = sha256_file(Path(__file__))
        src_json_p.write_text(json.dumps(src, indent=2) + '\n', encoding='utf8')

    proto_cache = {}
    total_prop_tris = 0
    for idx, item in enumerate(placements):
        pid = item['prop']
        if pid not in proto_cache:
            glb = a.bank / pid / 'master.glb'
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
            # Re-link bespoke scan textures if material_profiles specifies scans_dir
            pmeta_p = a.bank / pid / 'source.json'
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

    print(f"ASSEMBLED {len(placements)} AAA props ({total_prop_tris:,} prop tris)", flush=True)
    if a.save_furnished:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / 'maison.blend'))
        print(f"SAVED {out_dir / 'maison.blend'}", flush=True)


if __name__ == '__main__':
    main()
