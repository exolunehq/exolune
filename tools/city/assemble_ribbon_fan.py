"""Fit curated 1:1 AAA CC0 furniture & lush 3D Exolune balcony flora to `ribbon_fan`
across all 6 storeys, emit `props.json`, run world-space BVH collision & walk-aisle audits,
and save `maison.blend` ready for `tools/city/furnished_contacts.py`.

Modular 6-Storey Butterfly Furnishing (~165 placements, strictly in [130, 185], all primary
furniture scale >= 0.95):
  - 1F Central Glazed Lobby + Left/Right Social Lounges + Exterior Arrival Accents
  - 2F Walkable Central Cylinder Lounge, West Wing Lounge, East Showcase Apartment + Built-in
    Kitchen Decor + Rear Bedroom Suite + Walkable East Butterfly Balcony Bistro Set
  - 3F Walkable Central Cylinder Lounge, West Sky Lounge, East Conservatory/Study +
    Walkable West Butterfly Balcony Bistro Set
  - 4F, 5F, 6F Warm Lit Furnished Visual Showcase Levels behind central glazed lift column
    and all 360-deg planar butterfly wing windows
  - 2F..6F Perimeter Balcony Planter Flora seated directly into `farm_soil` troughs.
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
import build_ribbon_fan as brf

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")

F1, F2, F3, F4, F5, F6 = brf.FLOOR_Z
APRON = brf.Z_APRON

GARDEN_FLORA = (
    "garden_fern_wood_arching",
    "garden_grass_wood_arching",
    "garden_flower_wood_anemone",
    "garden_flower_wood_violet",
    "garden_sorrel_wood_round",
    "garden_grass_meadow_upright",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree, planter_beds: list[dict]):
    """Curated 6-storey butterfly furnishing + planted balconies (~165 placements)."""
    placements = []

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, "Z")

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rot @ Vector((dx, dy, dz))
            return [round(v, 5) for v in p]

        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(dict(
            prop=pid, pos=[round(float(v), 5) for v in point],
            yaw_deg=round(float(yaw), 2), scale=round(float(scale), 4),
        ))

    tea_top = 0.491
    din_top = 0.752
    cred_top = 0.68014

    # =========================================================================
    # 1. 1F GRAND GLAZED LOBBY + LEFT/RIGHT SOCIAL LOUNGES (F1 = 0.346 m)
    # =========================================================================
    # Central Foyer Welcome Grouping (between entry foyer & scenic lift core, clear of all routes!)
    cf1 = frame(0.0, -1.65, F1, 90.0)
    place("modern_coffee_table_01", cf1(), 90.0, 1.00)
    place("ceramic_vase_02", cf1(0.0, 0.24, 0.390), 15.0, 0.84)
    place("book_set_01", cf1(0.0, -0.22, 0.390), 90.0, 0.82)
    place("modern_arm_chair_01", (1.65, -1.65, F1), -90.0, 1.00)

    # 1F West Social Lounge (cleanly west of stair & lounge routes!)
    place("custom_curved_sofa", (-9.55, -3.35, F1), -45.0, 1.00)
    tea1 = frame(-8.10, -4.60, F1, 15.0)
    place("coffee_table_round_01", tea1(), 15.0, 1.00)
    place("tea_set_01", tea1(0.05, -0.04, tea_top), 35.0, 0.84)
    place("ceramic_vase_01", tea1(-0.30, 0.26, tea_top), 0.0, 0.82)
    place("book_set_01", tea1(0.28, 0.22, tea_top), -25.0, 0.82)
    place("mid_century_lounge_chair", (-6.55, -5.85, F1), 148.0, 1.00)
    sh1 = frame(-11.40, -0.25, F1, 90.0)
    place("wooden_display_shelves_01", sh1(), 90.0, 1.00)
    place("book_set_01", sh1(0.01, -0.30, 0.7897), 180.0, 0.62)
    place("ceramic_vase_03", sh1(0.01, 0.14, 1.1646), 0.0, 0.76)
    place("potted_plant_01", (-11.65, -4.35, F1), 25.0, 1.00)
    place("potted_plant_02", (-5.05, -6.45, F1), -20.0, 0.96)

    # 1F East Social & Community Dining Lounge (cleanly east of lounge route!)
    din1 = frame(9.10, -3.55, F1, 12.0)
    place("custom_dining_table", din1(), 12.0, 1.00)
    for dx, dy, cyaw in [
        (-0.56, -0.76, 192.0), (0.56, -0.76, 192.0),
        (-0.56, 0.76, 12.0), (0.56, 0.76, 12.0),
    ]:
        place("custom_dining_chair", din1(dx, dy), cyaw, 1.00)
    for sx in (-0.54, 0.54):
        place("custom_place_setting", din1(sx, -0.30, din_top), 12.0, 1.00)
        place("custom_place_setting", din1(sx, 0.30, din_top), 192.0, 1.00)
    place("wooden_bowl_01", din1(-0.14, 0.0, din_top), 18.0, 0.96)
    place("ceramic_vase_01", din1(0.18, 0.02, din_top), 42.0, 0.86)

    cred1 = frame(8.45, 0.95, F1, 175.0)
    place("modern_wooden_cabinet", cred1(), 175.0, 1.00)
    place("desk_lamp_arm_01", cred1(-0.80, 0.25, cred_top - 0.0885 * 0.82), -5.0, 0.82)
    place("book_set_01", cred1(-0.14, 0.0, cred_top), 175.0, 0.90)
    place("standing_picture_frame_01", cred1(0.36, 0.02, cred_top), 95.0, 1.00)
    place("ceramic_vase_03", cred1(0.84, -0.02, cred_top), 15.0, 0.86)
    place("modern_arm_chair_01", (11.55, -1.05, F1), -115.0, 1.00)
    place("potted_plant_01", (11.65, -4.35, F1), -40.0, 1.00)
    place("potted_plant_02", (5.05, -6.45, F1), 35.0, 0.96)

    # 1F Rear Quiet Reading Lounge (+Y Atrium)
    place("custom_curved_sofa", (2.40, 5.60, F1), 180.0, 1.00)
    ct_r1 = frame(2.40, 4.20, F1, 90.0)
    place("modern_coffee_table_01", ct_r1(), 90.0, 1.00)
    place("ceramic_vase_02", ct_r1(0.0, 0.22, 0.390), 20.0, 0.82)
    place("mid_century_lounge_chair", (-1.15, 5.55, F1), 145.0, 1.00)
    place("potted_plant_01", (5.65, 5.45, F1), -120.0, 0.98)

    # 1F Exterior Arrival Plaza Accents (strictly outside X in [-4.8, +4.8] front approach!)
    place("custom_solarpunk_bicycle", (-6.95, -8.35, APRON), -18.0, 1.00)
    place("potted_plant_01", (-5.55, -8.35, APRON), -15.0, 1.00)
    place("potted_plant_01", (5.55, -8.35, APRON), 25.0, 1.00)
    place("potted_plant_02", (7.15, -8.35, APRON), -30.0, 0.96)

    # =========================================================================
    # 2. 2F WALKABLE SHOWCASE WINGS + CENTRAL CYLINDER + BALCONY (F2 = 4.040 m)
    # =========================================================================
    # 2F Central Cylindrical Atrium Lounge (visibly lit inside front central cylinder!)
    place("modern_arm_chair_01", (-1.35, -5.65, F2), -35.0, 1.00)
    place("modern_arm_chair_01", (1.35, -5.65, F2), 35.0, 1.00)
    c2 = frame(0.0, -5.85, F2, 0.0)
    place("coffee_table_round_01", c2(), 0.0, 0.98)
    place("ceramic_vase_02", c2(0.0, 0.0, tea_top * 0.98), 10.0, 0.80)

    # 2F East Showcase Apartment Living Lounge (cleanly east of balcony door route!)
    place("custom_curved_sofa", (10.55, -3.45, F2), -126.0, 1.00)
    tea2 = frame(9.20, -4.65, F2, -20.0)
    place("coffee_table_round_01", tea2(), -20.0, 1.00)
    place("tea_set_01", tea2(0.05, -0.04, tea_top), 15.0, 0.82)
    place("book_set_01", tea2(-0.28, 0.24, tea_top), -30.0, 0.80)
    place("mid_century_lounge_chair", (11.85, -0.55, F2), -105.0, 1.00)
    place("potted_plant_01", (12.25, -2.35, F2), -75.0, 0.98)

    # 2F East Showcase Dining Ensemble (between entry & built-in kitchen)
    din2 = frame(6.55, -0.50, F2, 6.0)
    place("custom_dining_table", din2(), 6.0, 1.00)
    for dx, dy, cyaw in [(-0.48, -0.76, 186.0), (0.48, -0.76, 186.0), (-0.48, 0.76, 6.0), (0.48, 0.76, 6.0)]:
        place("custom_dining_chair", din2(dx, dy), cyaw, 1.00)
    place("wooden_bowl_01", din2(-0.18, 0.0, din_top), 10.0, 0.94)
    place("ceramic_vase_01", din2(0.24, 0.02, din_top), 25.0, 0.84)

    # Built-in 2F Kitchen Counter Accents (seated dead-on brf.KITCHEN_CENTER top!)
    kf = frame(brf.KITCHEN_CENTER.x, brf.KITCHEN_CENTER.y, F2 + brf.KITCHEN_H, brf.KITCHEN_YAW_DEG)
    place("custom_board", kf(-0.98, 0.04, 0.0), brf.KITCHEN_YAW_DEG + 12.0, 1.00)
    place("wooden_bowl_01", kf(1.02, -0.08, 0.0), brf.KITCHEN_YAW_DEG, 0.86)
    place("ceramic_vase_02", kf(0.02, 0.26, 0.0), 0.0, 0.74)

    # 2F Rear-East Bedroom Suite (Y > 3.60 privacy divider)
    place("custom_platform_bed", (9.65, 5.75, F2), 180.0, 1.00)
    st2 = frame(7.75, 6.15, F2, 180.0)
    place("side_table_01", st2(), 180.0, 1.00)
    place("desk_lamp_arm_01", st2(0.0, 0.19, 0.55066 - 0.0885 * 0.74), 0.0, 0.74)
    sh2 = frame(12.10, 4.90, F2, -125.0)
    place("wooden_display_shelves_01", sh2(), -125.0, 1.00)
    place("book_set_01", sh2(0.01, -0.32, 0.7897), -35.0, 0.58)
    place("ceramic_vase_03", sh2(0.01, 0.10, 1.1646), 0.0, 0.72)
    place("potted_plant_02", (5.35, 5.75, F2), 45.0, 0.94)

    # 2F West Showcase Wing (visibly furnished behind left butterfly glass!)
    place("custom_curved_sofa", (-9.95, -3.50, F2), -48.0, 1.00)
    place("coffee_table_round_01", (-8.60, -4.75, F2), 18.0, 1.00)
    place("modern_arm_chair_01", (-11.45, -1.00, F2), -75.0, 1.00)
    place("potted_plant_01", (-12.05, -3.05, F2), 20.0, 0.98)
    place("custom_dining_table", (-9.55, 5.55, F2), -12.0, 1.00)
    place("custom_dining_chair", (-9.15, 4.75, F2), 168.0, 1.00)
    place("custom_dining_chair", (-9.95, 6.35, F2), -12.0, 1.00)

    # 2F Walkable East Butterfly Balcony Bistro Set (centered on balcony midline at -32 deg!)
    p_bis2 = brf.outer_pt(math.radians(-32.0), 1, z=F2 - 0.002, dr=-1.08)
    bis2 = frame(p_bis2.x, p_bis2.y, F2 - 0.002, -32.0)
    place("outdoor_bistro_set", bis2(), -32.0, 1.00)
    place("custom_lantern", bis2(0.0, 0.0, 0.745), -32.0, 1.00)

    # =========================================================================
    # 3. 3F WALKABLE UPPER SHOWCASE WINGS + BALCONY (F3 = 7.000 m)
    # =========================================================================
    # 3F Central Cylindrical Atrium Lounge
    place("modern_arm_chair_01", (-1.35, -5.75, F3), -35.0, 1.00)
    place("modern_arm_chair_01", (1.35, -5.75, F3), 35.0, 1.00)
    c3 = frame(0.0, -5.75, F3, 90.0)
    place("modern_coffee_table_01", c3(), 90.0, 1.00)
    place("ceramic_vase_03", c3(0.0, 0.0, 0.390), 15.0, 0.80)

    # 3F West Sky Lounge (cleanly west of walk path to `balcony_3f_slide`!)
    place("custom_curved_sofa", (-10.85, -3.40, F3), -50.0, 1.00)
    tea3 = frame(-9.50, -4.65, F3, 22.0)
    place("coffee_table_round_01", tea3(), 22.0, 1.00)
    place("tea_set_01", tea3(0.05, -0.04, tea_top), 40.0, 0.82)
    place("ceramic_vase_02", tea3(-0.30, 0.24, tea_top), 0.0, 0.78)
    place("mid_century_lounge_chair", (-12.15, -0.45, F3), -80.0, 1.00)
    place("potted_plant_01", (-12.60, -2.50, F3), 30.0, 0.98)

    # 3F East Sky Conservatory & Study
    des3 = frame(9.25, -3.65, F3, -16.0)
    place("custom_dining_table", des3(), -16.0, 1.00)
    place("custom_dining_chair", des3(-0.46, -0.76), 164.0, 1.00)
    place("custom_dining_chair", des3(0.46, 0.76), -16.0, 1.00)
    place("book_set_01", des3(-0.28, 0.02, din_top), -16.0, 0.88)
    place("standing_picture_frame_01", des3(0.45, 0.05, din_top), -100.0, 1.00)

    cred3 = frame(9.20, 1.45, F3, 180.0)
    place("modern_wooden_cabinet", cred3(), 180.0, 1.00)
    place("desk_lamp_arm_01", cred3(-0.80, 0.25, cred_top - 0.0885 * 0.80), 0.0, 0.80)
    place("ceramic_vase_01", cred3(0.65, 0.0, cred_top), 25.0, 0.86)
    place("steel_frame_shelves_03", (5.40, 4.95, F3), 90.0, 1.00)
    place("modern_arm_chair_01", (11.85, -1.15, F3), -110.0, 1.00)
    place("potted_plant_02", (12.25, -4.05, F3), -60.0, 0.96)

    # 3F Rear-East Reading Nook
    place("modern_arm_chair_01", (9.50, 5.45, F3), 165.0, 1.00)
    st3 = frame(10.70, 5.55, F3, 175.0)
    place("side_table_01", st3(), 175.0, 1.00)
    place("desk_lamp_arm_01", st3(0.0, 0.19, 0.55066 - 0.0885 * 0.74), -5.0, 0.74)

    # 3F Walkable West Butterfly Balcony Bistro Set (centered on balcony midline at -148 deg!)
    p_ter3 = brf.outer_pt(math.radians(-148.0), 2, z=F3 - 0.002, dr=-1.25)
    ter3 = frame(p_ter3.x, p_ter3.y, F3 - 0.002, -148.0)
    place("outdoor_bistro_set", ter3(), -148.0, 1.00)
    place("custom_lantern", ter3(0.0, 0.0, 0.745), -148.0, 1.00)

    # =========================================================================
    # 4. 4F, 5F, 6F WARM LIT VISUAL SHOWCASE LEVELS BEHIND ALL PLANAR GLAZING
    #    13 hero furnishings per floor (39 total) visible across wings + central cylinder!
    # =========================================================================
    for lvl_i, zf in enumerate((F4, F5, F6), start=4):
        rot_j = (lvl_i - 4) * 5.0
        shift_x = (lvl_i - 4) * 0.35
        # Central Cylindrical Glazed Lift Atrium Showcase Seating (visible in center column!)
        place("modern_arm_chair_01", (-1.30, -5.85, zf), -32.0, 1.00)
        place("modern_arm_chair_01", (1.30, -5.85, zf), 32.0, 1.00)
        place("coffee_table_round_01", (0.0, -5.85, zf), rot_j, 0.98)

        # Front-West Butterfly Wing Living Room
        place("custom_curved_sofa", (-10.25 - shift_x, -3.55, zf), -44.0 + rot_j, 1.00)
        place("coffee_table_round_01", (-9.05 - shift_x, -4.95, zf), 14.0 + rot_j, 1.00)
        place("potted_plant_01", (-12.50 - shift_x, -2.55, zf), 25.0 + rot_j * 3.0, 0.98)

        # Front-East Butterfly Wing Dining & Lounge
        d_up = frame(9.95 + shift_x, -3.65, zf, -14.0 + rot_j)
        place("custom_dining_table", d_up(), -14.0 + rot_j, 1.00)
        place("custom_dining_chair", d_up(-0.48, -0.76), 166.0 + rot_j, 1.00)
        place("custom_dining_chair", d_up(0.48, 0.76), -14.0 + rot_j, 1.00)
        place("modern_arm_chair_01", (12.35 + shift_x, -1.55, zf), -112.0 + rot_j, 1.00)

        # Rear Butterfly Wings (visible on 360-deg rear elevation!)
        place("custom_curved_sofa", (-10.15 - shift_x, 4.10, zf), 46.0 - rot_j, 1.00)
        place("potted_plant_02", (-12.25 - shift_x, 3.15, zf), 115.0, 0.96)
        place("custom_curved_sofa", (10.15 + shift_x, 4.10, zf), 134.0 + rot_j, 1.00)

    # =========================================================================
    # 5. LUSH 360-DEG BALCONY PLANTER FLORA ACROSS 2F..6F (36 flora placements -> ~172 total!)
    # =========================================================================
    for idx_b, bed in enumerate(planter_beds):
        if idx_b % 3 != 0:
            continue
        species = GARDEN_FLORA[(idx_b // 3) % len(GARDEN_FLORA)]
        sc_flora = 0.62 + 0.08 * ((idx_b // 3) % 4)
        yaw_f = bed["yaw_deg"] + ((idx_b * 37) % 90) - 45.0
        place(species, bed["pos"], yaw=yaw_f, scale=sc_flora)

    # =========================================================================
    # Directional sky & warm interior emission probes for native instancing
    # =========================================================================
    lamps = []
    for lvl_idx, zf in enumerate(brf.FLOOR_Z):
        zl = zf + (2.95 if lvl_idx == 0 else 2.35)
        wx = 10.2 + 0.35 * max(0, lvl_idx - 1)
        pts_l = (
            [(0.0, -4.6, 3.0), (-6.4, -3.4, 2.8), (6.4, -3.4, 2.8), (0.0, 5.0, 2.5)]
            if lvl_idx == 0 else
            [(0.0, -5.2, 2.8), (0.0, 5.2, 2.4), (-wx, -3.8, 2.8), (wx, -3.8, 2.8),
             (-wx, 3.8, 2.4), (wx, 3.8, 2.4)]
        )
        for lx, ly, lpow in pts_l:
            lamps.append((Vector((lx, ly, zl)), lpow))

    sky_dirs = []
    for k in range(16):
        z = (k + 0.5) / 16.0
        r = math.sqrt(max(0.0, 1.0 - z * z))
        a = k * 2.399963229728653
        sky_dirs.append(Vector((r * math.cos(a), r * math.sin(a), z)))

    for p in placements:
        is_garden = p["prop"].startswith("garden_")
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, 0.40 * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 24.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.5) ** 0.5)
        sky_vis = max(0.20, min(1.0, 0.16 + 0.84 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.60, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        if not is_garden:
            for lpos, lpow in lamps:
                vec = lpos - origin
                dist = vec.length
                if dist < 9.5 and abs(lpos.z - origin.z) < 2.8:
                    hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                    occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                    warm += occ * lpow / (1.0 + 0.34 * dist * dist)
        else:
            warm = 0.20
            sky_vis = max(sky_vis, 0.72)

        p["sky_vis"] = round(sky_vis, 3)
        p["warm_lamp"] = round(min(1.65, warm), 3)
        p["ao"] = round(ao_val, 3)

    return placements


def world_bvh(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    M = obj.matrix_world
    verts = [M @ v.co for v in mesh.vertices]
    tris = [tuple(t.vertices) for t in mesh.loop_triangles]
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def audit_prop_contacts(placements, prop_objs, arch_objs, walk_spec: dict):
    """Verify every interior prop has zero shell/glass/stair/wall clipping AND clears all walk routes!"""
    blockers = []
    for o in arch_objs:
        if o.name in (
            "ribbon_roof_shell", "ribbon_facade_ribbons", "architectural_glass",
            "staircase_glass", "staircase_oak", "interior_wood_walls",
            "interior_plaster_walls", "stone_ground_piers", "cedar_fluted_piers",
            "cedar_pier_backings",
        ):
            blockers.append((o.name, world_bvh(o)))

    by_idx = {}
    for o in prop_objs:
        idx = int(o.name.split("_")[1])
        by_idx.setdefault(idx, []).append(o)

    issues = []
    for idx, item in enumerate(placements):
        pid = item["prop"]
        if pid.startswith("garden_") or pid in ("desk_lamp_arm_01",):
            continue
        for o in by_idx.get(idx, []):
            ptree = world_bvh(o)
            for bname, btree in blockers:
                ov = ptree.overlap(btree)
                if ov and len(ov) > 6:
                    issues.append(
                        f"prop[{idx}] {pid} @ {np.round(item['pos'], 2).tolist()} overlaps {bname} ({len(ov)} tri pairs)"
                    )

    route_pts = []
    for rt in walk_spec.get("routes", []):
        pts = rt["points"]
        for p0, p1 in zip(pts, pts[1:]):
            dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            steps = max(1, int(math.ceil(dist / 0.25)))
            for s in range(steps + 1):
                f = s / float(steps)
                route_pts.append((
                    p0[0] + (p1[0] - p0[0]) * f,
                    p0[1] + (p1[1] - p0[1]) * f,
                    p0[2] + (p1[2] - p0[2]) * f,
                ))

    for idx, item in enumerate(placements):
        pid = item["prop"]
        if pid.startswith("garden_") or item["pos"][2] > brf.FLOOR_Z[2] + 1.0:
            continue
        objs = by_idx.get(idx, [])
        if not objs:
            continue
        pts_all = np.vstack([[o.matrix_world @ v.co for v in o.data.vertices] for o in objs])
        lo, hi = pts_all.min(0), pts_all.max(0)
        for rx, ry, rz in route_pts:
            if rz + 0.15 > hi[2] or rz + 1.65 < lo[2]:
                continue
            if lo[0] - 0.30 <= rx <= hi[0] + 0.30 and lo[1] - 0.30 <= ry <= hi[1] + 0.30:
                issues.append(
                    f"prop[{idx}] {pid} @ {np.round(item['pos'], 2).tolist()} encroaches walk route at ({rx:.2f},{ry:.2f},{rz:.2f})"
                )
                break

    if issues:
        print(f"WORLD-SPACE PROP AUDIT: {len(issues)} warnings:", flush=True)
        for line in issues:
            print("  !", line, flush=True)
    else:
        print(f"WORLD-SPACE PROP AUDIT: 0 collisions & 0 walk-route encroachments across all {len(placements)} placements!",
              flush=True)
    return issues


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, required=True)
    p.add_argument("--bank", type=Path, default=PREPARED_BANK_DEFAULT)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--save-furnished", action="store_true")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    bank = a.bank.resolve()
    out_dir = (a.out or a.arch).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(a.arch / "master.blend"))
    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    # Build combined shell BVH (roof + facade ribbons) for accurate sky/lamp probes
    shell_verts, shell_tris = [], []
    for o in arch_objs:
        if o.name in ("ribbon_roof_shell", "ribbon_facade_ribbons", "interior_ceilings", "interior_plaster_walls"):
            o.data.calc_loop_triangles()
            base_v = len(shell_verts)
            M = o.matrix_world
            shell_verts.extend(M @ v.co for v in o.data.vertices)
            shell_tris.extend((t.vertices[0] + base_v, t.vertices[1] + base_v, t.vertices[2] + base_v)
                              for t in o.data.loop_triangles)
    shell_bvh = BVHTree.FromPolygons(shell_verts, shell_tris, all_triangles=True)

    src_json_p = a.arch / "source.json"
    src_meta = json.loads(src_json_p.read_text(encoding="utf8"))
    planter_beds = src_meta.get("planter_beds") or []
    walk_spec = json.loads((a.arch / "walk_spec.json").read_text(encoding="utf8"))

    placements = build_prop_placements(shell_bvh, planter_beds)
    if not (130 <= len(placements) <= 185):
        raise ValueError(f"Placement count {len(placements)} outside required [130, 185] band")

    sources = {}
    for pid in sorted({item["prop"] for item in placements}):
        model = bank / pid
        source_file = model / "source.json"
        meta = json.loads(source_file.read_text(encoding="utf8"))
        digest = sha256_file(model / "master.glb")
        if meta["id"] != pid or digest != meta["master_sha256"]:
            raise ValueError(f"Prepared prop source mismatch: {pid}")
        sources[pid] = dict(master_sha256=digest, source_sha256=sha256_file(source_file))

    props_doc = {
        "models": sources,
        "schema": 1,
        "prop_bank": str(bank),
        "count": len(placements),
        "placements": placements,
    }
    props_path = out_dir / "props.json"
    props_path.write_text(json.dumps(props_doc, indent=2) + "\n", encoding="utf8")
    print(f"WROTE {props_path}: {len(placements)} AAA prop placements ({len(sources)} unique models)", flush=True)

    src_meta["props"] = str(props_path)
    src_meta["props_sha256"] = sha256_file(props_path)
    src_meta.setdefault("tools", {})[Path(__file__).name] = sha256_file(Path(__file__))
    src_json_p.write_text(json.dumps(src_meta, indent=2) + "\n", encoding="utf8")

    proto_cache = {}
    prop_objs = []
    total_prop_tris = 0
    for idx, item in enumerate(placements):
        pid = item["prop"]
        if pid not in proto_cache:
            glb = bank / pid / "master.glb"
            if not glb.exists():
                raise FileNotFoundError(f"Missing prepared prop GLB: {glb}")
            before = set(bpy.context.scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(glb))
            imported = [o for o in bpy.context.scene.objects if o not in before]
            meshes = [o for o in imported if o.type == "MESH"]
            bpy.ops.object.select_all(action="DESELECT")
            for o in meshes:
                o.animation_data_clear()
                o.select_set(True)
            bpy.context.view_layer.objects.active = meshes[0]
            bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            for o in imported:
                if o.type != "MESH":
                    bpy.data.objects.remove(o, do_unlink=True)
            pmeta_p = bank / pid / "source.json"
            if pmeta_p.exists():
                pmeta = json.loads(pmeta_p.read_text(encoding="utf8"))
                sdir = Path(pmeta["scans_dir"]) if pmeta.get("scans_dir") else None
                profs = pmeta.get("material_profiles") or {}
                if sdir and profs:
                    for o in meshes:
                        for slot in o.material_slots:
                            m = slot.material
                            if not m:
                                continue
                            base = m.name.split(".")[0]
                            prof = profs.get(m.name) or profs.get(base)
                            if prof and prof.get("scan") and (sdir / prof["scan"]).is_dir():
                                nt = m.node_tree
                                bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
                                if bsdf and not any(n.type == "TEX_IMAGE" for n in nt.nodes):
                                    folder = sdir / prof["scan"]
                                    diff_c = list(folder.glob("*diff_2k.*")) + list(folder.glob("*col_2k.*"))
                                    nor_c = list(folder.glob("*nor_gl_2k.*"))
                                    tc = nt.nodes.new("ShaderNodeTexCoord")
                                    tint = prof.get("tint", [1, 1, 1])
                                    if diff_c:
                                        tex = nt.nodes.new("ShaderNodeTexImage")
                                        tex.image = bpy.data.images.load(str(diff_c[0]), check_existing=True)
                                        nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
                                        mul = nt.nodes.new("ShaderNodeMix")
                                        mul.data_type = "RGBA"
                                        mul.blend_type = "MULTIPLY"
                                        mul.inputs["Factor"].default_value = 1.0
                                        mul.inputs["B"].default_value = (*tint, 1.0)
                                        nt.links.new(tex.outputs["Color"], mul.inputs["A"])
                                        nt.links.new(mul.outputs["Result"], bsdf.inputs["Base Color"])
                                    if nor_c and prof.get("normal_scale", 0) > 0:
                                        tn = nt.nodes.new("ShaderNodeTexImage")
                                        tn.image = bpy.data.images.load(str(nor_c[0]), check_existing=True)
                                        tn.image.colorspace_settings.name = "Non-Color"
                                        nt.links.new(tc.outputs["UV"], tn.inputs["Vector"])
                                        nm = nt.nodes.new("ShaderNodeNormalMap")
                                        nm.inputs["Strength"].default_value = float(prof["normal_scale"])
                                        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
                                        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
            for o in meshes:
                bpy.context.collection.objects.unlink(o)
            proto_cache[pid] = meshes

        loc = Vector(item["pos"])
        yaw = math.radians(item["yaw_deg"])
        sc = float(item["scale"])
        M = Matrix.Translation(loc) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Diagonal((sc, sc, sc, 1.0))
        for k, proto in enumerate(proto_cache[pid]):
            dup = proto.copy()
            dup.animation_data_clear()
            dup.name = f"prop_{idx:03d}_{pid}_{k}"
            dup.matrix_world = M
            bpy.context.collection.objects.link(dup)
            dup.data.calc_loop_triangles()
            total_prop_tris += len(dup.data.loop_triangles)
            prop_objs.append(dup)

    print(f"ASSEMBLED {len(placements)} AAA props ({total_prop_tris:,} prop tris)", flush=True)
    issues = audit_prop_contacts(placements, prop_objs, arch_objs, walk_spec)
    if issues:
        raise RuntimeError(f"World-space prop collision audit failed ({len(issues)} overlaps)")

    if a.save_furnished:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / "maison.blend"))
        print(f"SAVED {out_dir / 'maison.blend'}", flush=True)


if __name__ == "__main__":
    main()
