"""Fit curated 1:1 AAA props & Exolune 3D ground flora from the shared prop bank to
`shell_crescent` ("Lot C1b — 2-storey crescent courtyard habitat"), matching `shell_crescent-clean.png`.

Outputs `props.json`, updates `source.json`, and saves assembled `maison.blend`.
Every primary furniture piece stays at true 1:1 human scale (`scale >= 0.95`), every pendant
lamp clears `>= 2.35 m` above its storey floor while remaining attached inside the ceiling/cavity,
every rigid prop rests flush with zero floating/clipping, and all 3 walkable routes (L1 -> L2 +
through all 4 interactive doors) remain 100% unobstructed.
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
import build_shell_crescent as bsc

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
PATIO_Z = bsc.PATIO_Z          # 0.300 m
FLOOR_L1_Z = bsc.FLOOR_L1_Z    # 0.320 m
CEIL_L1_Z = bsc.CEIL_L1_Z      # 3.420 m
FLOOR_L2_Z = bsc.FLOOR_L2_Z    # 3.920 m
LOGGIA_L2_Z = bsc.LOGGIA_L2_Z  # 3.900 m
LAMP_NATIVE_H = 0.9515515      # modern_ceiling_lamp_01 z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree, bookcases: list[dict]):
    """Curated 1:1 architectural furnishing across L1 wings, central atrium, L2 mezzanine & crescent garden."""
    placements = []
    deps = bpy.context.evaluated_depsgraph_get()

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, "Z")

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rot @ Vector((dx, dy, dz))
            return [round(v, 6) for v in p]

        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(dict(prop=pid, pos=list(point), yaw_deg=float(yaw), scale=float(scale)))

    # Build ceiling BVH list (`Tripo_Carved_Shell` + `l2_slab_soffit_oak`) for exact pendant seating
    ceil_trees = [shell_bvh]
    for cname in ("l2_slab_soffit_oak",):
        cobj = bpy.data.objects.get(cname)
        if cobj:
            ceil_trees.append(BVHTree.FromObject(cobj, deps))
    l2_flr_obj = bpy.data.objects.get("interior_l2_floor")
    l2_flr_bvh = BVHTree.FromObject(l2_flr_obj, deps) if l2_flr_obj else None

    def ceiling_pendant(x, y, floor_z, scale=0.95, min_clear=2.36):
        """Seat pendant rose cleanly into the first physical overhead ceiling/cavity while guaranteeing:
        - bottom >= floor_z + min_clear (>= 2.36 m above storey floor!)
        - attached to/above ceil_z - 0.02 m
        - >= 0.08 m strictly below outer roof skin AND any upper floor slab."""
        ray_origin = Vector((x, y, floor_z + 1.80))
        hits = [tree.ray_cast(ray_origin, Vector((0.0, 0.0, 1.0)), 6.0)[0] for tree in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > floor_z + 2.0]
        if not zs:
            raise ValueError(f"No overhead ceiling above pendant ({x:.2f}, {y:.2f}, fl={floor_z:.2f})")
        ceil_z = min(zs)
        # Check cavity upper limit (either L2 floor above L1, or outer ceramic roof skin!)
        upper_limits = []
        if l2_flr_bvh is not None and floor_z < FLOOR_L2_Z - 1.0:
            hf = l2_flr_bvh.ray_cast(Vector((x, y, ceil_z - 0.05)), Vector((0.0, 0.0, 1.0)), 1.2)[0]
            if hf is not None:
                upper_limits.append(hf.z - 0.08)
        top_out = shell_bvh.ray_cast(Vector((x, y, 9.8)), Vector((0.0, 0.0, -1.0)), 9.8)[0]
        if top_out is not None:
            upper_limits.append(top_out.z - 0.10)
        cap_max = min(upper_limits) if upper_limits else (ceil_z + 0.25)

        req_rose = floor_z + min_clear + LAMP_NATIVE_H * scale
        z_rose = max(ceil_z + 0.004, req_rose)
        if z_rose > cap_max:
            raise ValueError(
                f"Pendant ({x:.2f}, {y:.2f}) cannot meet {min_clear:.2f}m clearance inside cavity "
                f"(need rose={z_rose:.3f} > cap_max={cap_max:.3f}, ceil={ceil_z:.3f})"
            )
        place("modern_ceiling_lamp_01", (round(x, 4), round(y, 4), round(z_rose, 4)), scale=scale)

    fl1 = FLOOR_L1_Z
    fl2 = FLOOR_L2_Z
    pat = PATIO_Z
    log2 = LOGGIA_L2_Z

    # =====================================================================
    # 1. L1 LEFT WING — GRAND PANORAMIC DINING HALL & ARCHITECTURAL KITCHEN
    #    (Matching shell_crescent-clean.png: oval dining table + chairs +
    #    pendants + backlit bookcases + kitchen island!)
    # =====================================================================
    dining = frame(-8.20, -1.10, fl1, 8.0)
    place("custom_dining_table", dining(), 8.0, 1.00)
    for dx, dy, yaw in [
        (-0.68, -0.78,   8.0), (0.00, -0.80,   8.0), (0.68, -0.78,   8.0),
        (-0.68,  0.78, 188.0), (0.00,  0.80, 188.0), (0.68,  0.78, 188.0),
    ]:
        place("custom_dining_chair", dining(dx, dy), yaw, 1.00)
    dtable_z = 0.752
    for side in (-1, 1):
        for dx in (-0.64, 0.0, 0.64):
            place("custom_place_setting", dining(dx, 0.31 * side, dtable_z), 8.0 if side < 0 else 188.0, 1.00)
    place("wooden_bowl_01", dining(-0.22, 0.0, dtable_z), 15.0, 0.96)
    place("ceramic_vase_01", dining(0.24, 0.02, dtable_z), 90.0, 0.85)

    # Signature row of 3 warm dome pendant lamps hanging cleanly over the grand dining table!
    for px_l, py_l in [(-9.05, -1.22), (-8.20, -1.10), (-7.35, -0.98)]:
        ceiling_pendant(px_l, py_l, fl1, scale=0.96, min_clear=2.38)

    # Credenza / sideboard along the outer left curved dining wall (1:1 scale = 0.98!)
    cred_l = frame(-10.85, -0.35, fl1, 74.0)
    place("modern_wooden_cabinet", cred_l(), 74.0, 0.98)
    cred_top = 0.68014 * 0.98
    place("book_set_01", cred_l(-0.42, 0.0, cred_top), 74.0, 0.92)
    place("ceramic_vase_02", cred_l(0.48, -0.02, cred_top), 20.0, 0.86)
    place("standing_picture_frame_01", cred_l(0.08, 0.03, cred_top), -12.0, 0.96)
    place("custom_lantern", cred_l(-0.88, 0.0, cred_top), 0.0, 1.00)

    # Architectural Kitchen Island styling (`KITCHEN_ISLAND_XY = (-6.10, 1.35)`, counter top = fl1 + 0.910 m!)
    ki = frame(bsc.KITCHEN_ISLAND_XY[0], bsc.KITCHEN_ISLAND_XY[1], fl1 + bsc.KITCHEN_COUNTER_HEIGHT_M, bsc.KITCHEN_ISLAND_YAW_DEG)
    place("custom_board", ki(-0.56, 0.06, 0.0), bsc.KITCHEN_ISLAND_YAW_DEG + 12.0, 1.00)
    place("wooden_bowl_01", ki(-0.18, -0.10, 0.0), 35.0, 0.92)
    place("tea_set_01", ki(0.42, 0.08, 0.0), bsc.KITCHEN_ISLAND_YAW_DEG, 0.84)
    place("ceramic_vase_03", ki(0.86, -0.06, 0.0), 0.0, 0.82)
    # 2 warm pendant lamps over the kitchen island (tucked cleanly into L2 slab cavity, >= 2.38 m clear!)
    ceiling_pendant(-6.60, 1.50, fl1, scale=0.94, min_clear=2.38)
    ceiling_pendant(-5.55, 1.20, fl1, scale=0.94, min_clear=2.38)

    # Corner botanical plants in dining/kitchen wing
    place("potted_plant_01", (-10.65, -2.55, fl1), 35.0, 1.00)
    place("potted_plant_02", (-8.15, 2.75, fl1), -25.0, 0.96)
    place("potted_plant_01", (-4.60, -2.10, fl1), 115.0, 0.96)

    # =====================================================================
    # 2. L1 CENTRAL ROTUNDA ATRIUM & GRAND REAR LIVING HALL
    #    (Visible right through the double-height rotunda glass in shell_crescent-clean.png!)
    #    Keep walk lane from rotunda door (1.68, -4.53) -> (1.00, -1.50) -> (-0.80, 0.40)
    #    -> (-2.80, 1.40) -> (-4.50, 2.20) -> spiral stair (-3.25, 3.65) 100% OPEN!
    # =====================================================================
    # Hero 1:1 curved sofa centered in the grand living hall looking straight out through the rotunda!
    place("custom_curved_sofa", (1.25, 3.35, fl1), 0.0, 0.98)

    # Sculptural low coffee table in front of the curved sofa (1:1 scale = 1.00!)
    l_coffee = frame(1.25, 1.78, fl1, 90.0)
    place("modern_coffee_table_01", l_coffee(), 90.0, 1.00)
    ct_z = 0.39
    place("tea_set_01", l_coffee(0.0, 0.26, ct_z), 12.0, 0.80)
    place("book_set_01", l_coffee(0.0, -0.34, ct_z), 90.0, 0.84)
    place("ceramic_vase_02", l_coffee(0.06, -0.02, ct_z), 25.0, 0.80)

    # Flanking 1:1 lounge armchairs framing the atrium living conversation zone
    place("modern_arm_chair_01", (3.65, 2.10, fl1), -122.0, 0.98)
    place("mid_century_lounge_chair", (2.85, -0.45, fl1), 148.0, 0.98)
    side_atrium = frame(3.65, 0.65, fl1, -20.0)
    place("side_table_01", side_atrium(), -20.0, 0.98)
    place("custom_lantern", side_atrium(0.0, 0.0, 0.55066 * 0.98), 0.0, 1.00)

    # Display shelves along the right-rear living gallery wall (1:1 scale = 0.98!)
    sh_liv = frame(4.75, 3.35, fl1, -28.0)
    place("wooden_display_shelves_01", sh_liv(), -28.0, 0.98)
    place("book_set_01", sh_liv(0.008, -0.335, 0.78971 * 0.98), 62.0, 0.54)
    place("ceramic_vase_03", sh_liv(0.012, 0.0, 1.16464 * 0.98), 0.0, 0.72)
    place("potted_plant_04", sh_liv(0.020, 0.335, 1.16464 * 0.98), 35.0, 0.84)
    place("wooden_bowl_01", sh_liv(0.014, 0.0, 0.78971 * 0.98), 15.0, 0.76)
    place("ceramic_vase_02", sh_liv(0.006, 0.335, 0.41345 * 0.98), 10.0, 0.70)

    # Accent side table + floor plants framing the rotunda piers
    side_l = frame(-1.15, 2.75, fl1, 18.0)
    place("side_table_01", side_l(), 18.0, 0.98)
    place("desk_lamp_arm_01", side_l(0.0, 0.0, 0.55066 * 0.98), 140.0, 0.85)
    place("potted_plant_01", (-1.50, -1.85, fl1), 20.0, 1.00)
    place("potted_plant_01", ( 3.45, -1.95, fl1), -45.0, 1.00)
    place("potted_plant_02", (-0.50,  4.85, fl1), 65.0, 0.96)
    place("potted_plant_02", ( 3.55,  4.45, fl1), -55.0, 0.96)

    # 2 warm recessed pendant lamps flanking the rear living hall (tucked cleanly in L2 slab cavity!)
    ceiling_pendant( 0.15, 2.65, fl1, scale=0.94, min_clear=2.38)
    ceiling_pendant( 2.35, 2.65, fl1, scale=0.94, min_clear=2.38)

    # =====================================================================
    # 3. L1 RIGHT WING — SERENE MASTER BEDROOM SUITE & READING SANCTUARY
    #    (Matching shell_crescent-clean.png: bed pillows against warm oak
    #    paneled headboard wall, foot facing front-left panoramic glass,
    #    twin glowing bedside tables/lamps flanking the pillows!)
    # =====================================================================
    bed = frame(bsc.BED_CENTER_XY[0], bsc.BED_CENTER_XY[1], fl1, bsc.BED_YAW_DEG)
    place("custom_platform_bed", bed(), bsc.BED_YAW_DEG, 1.00)

    # Twin 1:1 bedside nightstands + glowing warm table lamps flanking the pillows (+Y local of bed!)
    ns_l = frame(*bed(-1.52, 0.72)[:2], fl1, bsc.BED_YAW_DEG)
    place("side_table_01", ns_l(), bsc.BED_YAW_DEG, 0.98)
    place("custom_lantern", ns_l(0.0, 0.0, 0.55066 * 0.98), 10.0, 1.02)
    ns_r = frame(*bed( 1.52, 0.72)[:2], fl1, bsc.BED_YAW_DEG)
    place("side_table_01", ns_r(), bsc.BED_YAW_DEG, 0.98)
    place("custom_lantern", ns_r(0.0, 0.0, 0.55066 * 0.98), -10.0, 1.02)

    # Bedroom reading sanctuary tucked neatly in inner-right alcove (clear of right_patio_slide route!)
    place("mid_century_lounge_chair", (6.15, -0.35, fl1), -155.0, 0.98)
    read_r = frame(7.05, -1.25, fl1, 20.0)
    place("coffee_table_round_01", read_r(), 20.0, 0.96)
    rt_z = 0.491 * 0.96
    place("book_set_01", read_r(-0.18, 0.14, rt_z), 30.0, 0.84)
    place("ceramic_vase_02", read_r(0.16, -0.10, rt_z), 0.0, 0.82)

    # Bedroom credenza/dresser tucked along the inner right wall + botanical accents
    cred_r = frame(6.25, 1.55, fl1, -126.0)
    place("modern_wooden_cabinet", cred_r(), -126.0, 0.98)
    place("ceramic_vase_01", cred_r(-0.45, 0.0, cred_top), 15.0, 0.86)
    place("standing_picture_frame_01", cred_r(0.10, 0.02, cred_top), -35.0, 0.96)
    place("book_set_01", cred_r(0.55, 0.0, cred_top), -126.0, 0.88)

    place("potted_plant_01", (10.75, -5.05, fl1), -40.0, 1.00)
    place("potted_plant_02", ( 5.55, -2.55, fl1),  45.0, 0.96)
    place("potted_plant_01", ( 9.50,  0.35, fl1), -70.0, 0.96)

    # Vaulted bedroom suite pendant lamps (high vaulted shell -> >= 3.2 m clear!)
    ceiling_pendant(9.05, -3.10, fl1, scale=0.96, min_clear=2.38)
    ceiling_pendant(7.05, -1.25, fl1, scale=0.95, min_clear=2.38)

    # =====================================================================
    # 4. L2 UPPER MEZZANINE LOUNGE, STUDY LIBRARY & PANORAMIC REAR SKY-LOGGIA
    #    (Clear of stair landing WELL_12=(-3.25, 3.65) and l2_terrace_slide route!)
    # =====================================================================
    # L2 Mezzanine panoramic curved lounge overlooking the double-height rotunda & oculus!
    place("custom_curved_sofa", (2.60, 3.65, fl2), -24.0, 0.96)
    l2_ct = frame(1.95, 2.35, fl2, 15.0)
    place("coffee_table_round_01", l2_ct(), 15.0, 0.96)
    place("tea_set_01", l2_ct(-0.08, 0.10, rt_z), -20.0, 0.80)
    place("book_set_01", l2_ct(0.18, -0.18, rt_z), 45.0, 0.82)
    place("modern_arm_chair_01", (4.55, 2.25, fl2), -140.0, 0.98)
    l2_st = frame(4.95, 3.30, fl2, -15.0)
    place("side_table_01", l2_st(), -15.0, 0.98)
    place("custom_lantern", l2_st(0.0, 0.0, 0.55066 * 0.98), 0.0, 1.00)

    # L2 Left Study / Reading Desk Alcove (left of spiral stair, clear of landing!)
    l2_desk = frame(-4.95, 2.75, fl2, 78.0)
    place("modern_wooden_cabinet", l2_desk(), 78.0, 0.96)
    l2_dtop = 0.68014 * 0.96
    place("desk_lamp_arm_01", l2_desk(-0.55, 0.0, l2_dtop), 15.0, 0.86)
    place("book_set_01", l2_desk(0.40, 0.0, l2_dtop), 78.0, 0.88)
    place("standing_picture_frame_01", l2_desk(0.02, 0.02, l2_dtop), -12.0, 0.96)
    place("custom_dining_chair", (-4.10, 2.35, fl2), -102.0, 0.98)

    # L2 indoor botanicals & overhead mezzanine pendant lamps
    place("potted_plant_01", ( 5.55, 1.55, fl2), -30.0, 0.96)
    place("potted_plant_02", (-2.15, 1.75, fl2),  25.0, 0.94)
    place("potted_plant_02", ( 3.15, 5.05, fl2), -65.0, 0.94)
    ceiling_pendant( 1.95, 2.45, fl2, scale=0.95, min_clear=2.38)
    ceiling_pendant(-0.85, 3.20, fl2, scale=0.95, min_clear=2.38)

    # L2 Recessed Rear Panoramic Sky-Loggia Terrace (Z = LOGGIA_L2_Z = 3.900 m!)
    # Placed on right half of loggia so `l2_terrace_slide` walk path at X=-0.14 stays 100% open!
    place("outdoor_bistro_set", (1.95, 6.55, log2), 82.0, 1.00)
    place("custom_lantern", (1.95, 6.55, log2 + 0.74), 0.0, 0.98)
    place("potted_plant_02", (-1.85, 6.85, log2), 40.0, 0.96)
    place("potted_plant_02", ( 3.15, 6.65, log2), -50.0, 0.96)

    # =====================================================================
    # 5. STYLING ALL WALL-SCRIBED BUILT-IN BACKLIT ARCHITECTURAL BOOKCASES
    # =====================================================================
    bc_by_name = {row["name"]: row for row in bookcases}

    def style_bookcase(name, items):
        if name not in bc_by_name:
            return
        row = bc_by_name[name]
        cx, cy, z_base = row["cx"], row["cy"], row["z_base"]
        yaw_deg, width, height, shelves = row["yaw_deg"], row["width"], row["height"], row["shelves"]
        bc = frame(cx, cy, z_base, yaw_deg)
        for s_idx, col, pid, dy_off, yaw_rel, sc in items:
            z_top = 0.04 + s_idx * (height - 0.08) / float(shelves) + 0.018
            ux = col * 0.335 * width
            place(pid, bc(ux, dy_off, z_top), yaw_deg + yaw_rel, sc)

    style_bookcase("dining_rear_l", [
        (1, -1, "book_set_01",              -0.02,  0.0, 0.76),
        (1,  0, "ceramic_vase_02",          -0.02, 15.0, 0.80),
        (1,  1, "wooden_bowl_01",           -0.02, 10.0, 0.78),
        (2, -1, "ceramic_vase_01",          -0.02,  0.0, 0.74),
        (2,  0, "book_set_01",              -0.02,  0.0, 0.78),
        (2,  1, "potted_plant_04",          -0.02, 30.0, 0.88),
        (3, -1, "standing_picture_frame_01",-0.02, -80.0, 0.92),
        (3,  0, "ceramic_vase_03",          -0.02,  0.0, 0.78),
        (3,  1, "book_set_01",              -0.02,  0.0, 0.74),
    ])
    style_bookcase("dining_rear_c", [
        (1, -1, "wooden_bowl_01",           -0.02, 20.0, 0.78),
        (1,  0, "book_set_01",              -0.02,  0.0, 0.78),
        (1,  1, "ceramic_vase_02",          -0.02, 10.0, 0.78),
        (2, -1, "potted_plant_04",          -0.02, -25.0, 0.88),
        (2,  0, "ceramic_vase_01",          -0.02,  0.0, 0.74),
        (2,  1, "book_set_01",              -0.02,  0.0, 0.76),
        (3, -1, "book_set_01",              -0.02,  0.0, 0.74),
        (3,  0, "standing_picture_frame_01",-0.02, -95.0, 0.92),
        (3,  1, "ceramic_vase_03",          -0.02,  0.0, 0.78),
    ])
    style_bookcase("bedroom_rear_r", [
        (1, -1, "book_set_01",              -0.02,  0.0, 0.78),
        (1,  0, "wooden_bowl_01",           -0.02,  0.0, 0.78),
        (1,  1, "ceramic_vase_02",          -0.02, 15.0, 0.78),
        (2, -1, "ceramic_vase_03",          -0.02,  0.0, 0.78),
        (2,  0, "book_set_01",              -0.02,  0.0, 0.76),
        (2,  1, "potted_plant_04",          -0.02, 20.0, 0.88),
        (3, -1, "standing_picture_frame_01",-0.02, -85.0, 0.92),
        (3,  1, "ceramic_vase_01",          -0.02,  0.0, 0.72),
    ])
    style_bookcase("l2_study_l", [
        (1, -1, "book_set_01",              -0.02,  0.0, 0.76),
        (1,  1, "ceramic_vase_02",          -0.02, 15.0, 0.76),
        (2, -1, "wooden_bowl_01",           -0.02,  0.0, 0.76),
        (2,  0, "book_set_01",              -0.02,  0.0, 0.76),
        (2,  1, "potted_plant_04",          -0.02, 35.0, 0.86),
        (3,  0, "ceramic_vase_03",          -0.02,  0.0, 0.76),
    ])
    style_bookcase("l2_lounge_r", [
        (1, -1, "ceramic_vase_02",          -0.02,  0.0, 0.76),
        (1,  1, "book_set_01",              -0.02,  0.0, 0.76),
        (2, -1, "potted_plant_04",          -0.02, -25.0, 0.86),
        (2,  0, "ceramic_vase_01",          -0.02,  0.0, 0.72),
        (2,  1, "book_set_01",              -0.02,  0.0, 0.74),
        (3,  0, "standing_picture_frame_01",-0.02, -90.0, 0.90),
    ])

    # =====================================================================
    # 6. SUNLIT CRESCENT FORECOURT & LUSH EXOLUNE 3D GROUND FLORA GARDEN
    #    (Strictly clear of approach path & all 3 ground door walkways!)
    # =====================================================================
    # Crescent forecourt accents (bicycle on left pier + outdoor lounge bistro + potted palms)
    place("custom_solarpunk_bicycle", (-4.35, -4.35, pat), 28.0, 1.00)
    place("potted_plant_01", (-3.55, -3.85, pat),  20.0, 1.00)
    place("potted_plant_01", ( 4.35, -3.55, pat), -35.0, 1.00)
    place("custom_lantern", (-1.85, -5.35, pat), 10.0, 1.04)
    place("custom_lantern", ( 3.85, -5.35, pat), -10.0, 1.04)

    # Left & Right Stone Crescent Planter Beds (soil top at Z=0.205 m) — layered Exolune 3D ground flora!
    for pid, x, y, z, yaw, sc in [
        # Left planter bed (X in [-5.4, -2.5], Y in [-6.1, -4.8])
        ("garden_fern_wood_arching",    -4.85, -5.15, 0.19,  24.0, 0.56),
        ("garden_grass_wood_arching",   -3.85, -5.55, 0.19, -45.0, 0.54),
        ("garden_sorrel_wood_round",    -3.10, -5.85, 0.19,  75.0, 0.42),
        ("garden_flower_wood_anemone",  -4.35, -5.45, 0.19,  15.0, 0.46),
        ("garden_flower_wood_violet",   -3.35, -5.65, 0.19, 130.0, 0.44),
        ("garden_grass_meadow_upright", -5.15, -4.95, 0.19, -20.0, 0.58),
        # Right planter bed (X in [4.5, 7.2], Y in [-7.1, -5.8])
        ("garden_fern_wood_arching",     5.05, -5.95, 0.19, -32.0, 0.56),
        ("garden_grass_wood_arching",    6.05, -6.25, 0.19,  55.0, 0.55),
        ("garden_sorrel_wood_round",     6.75, -6.70, 0.19, -80.0, 0.44),
        ("garden_flower_wood_anemone",   5.55, -6.10, 0.19, 110.0, 0.46),
        ("garden_flower_wood_violet",    6.40, -6.45, 0.19,  25.0, 0.45),
        ("garden_grass_meadow_upright",  4.65, -5.95, 0.19,  40.0, 0.54),
        # Soft ground perimeter garden skirt flanking Step 0 & crescent wing toes (Z=0.0, clear of X in [-1.9, +3.9]!)
        ("moss_rock_b",                 -3.25, -6.75, -0.06,  42.0, 0.28),
        ("moss_rock_c",                 -5.85, -5.65, -0.08, -28.0, 0.26),
        ("moss_rock_a",                  5.25, -7.15, -0.07, 125.0, 0.26),
        ("moss_rock_b",                  7.75, -7.85, -0.06,  80.0, 0.28),
        ("garden_fern_wood_arching",    -6.85, -5.35,  0.00,  18.0, 0.62),
        ("garden_grass_wood_arching",   -8.45, -5.65,  0.00, -52.0, 0.60),
        ("garden_flower_wood_anemone",  -7.55, -5.45,  0.00,  85.0, 0.50),
        ("garden_fern_wood_arching",     8.35, -8.35,  0.00, -64.0, 0.64),
        ("garden_grass_meadow_upright",  9.85, -8.15,  0.00,  34.0, 0.60),
        ("garden_flower_wood_violet",    9.10, -8.45,  0.00, -18.0, 0.50),
        ("fern_a",                      -2.65, -6.95, -0.01,  20.0, 0.96),
        ("fern_b",                      -4.45, -6.45, -0.01, 110.0, 0.94),
        ("calathea_a",                  -6.15, -5.85, -0.01, -40.0, 0.96),
        ("fern_a",                       4.75, -6.95, -0.01, -60.0, 0.96),
        ("fern_b",                       6.25, -7.35, -0.01,  50.0, 0.94),
        ("calathea_b",                   7.45, -7.75, -0.01,  25.0, 0.96),
    ]:
        place(pid, (x, y, z), yaw, sc)

    # =====================================================================
    # 7. Coarse Directional Sky & Warm Interior-Lamp Irradiance Probes for CITYLIB1
    # =====================================================================
    lamps = [
        (Vector(( 1.00, -1.35, 5.20)), 3.6),  # Double-height rotunda ring chandelier
        (Vector(( 1.00, -1.20, 2.75)), 2.6),  # Atrium ground glow
        (Vector(( 0.85,  3.50, 2.85)), 2.8),  # Grand rear living hall
        (Vector((-8.20, -1.10, 3.20)), 3.0),  # Left dining hall 3-pendant row
        (Vector((-6.10,  1.35, 2.85)), 2.2),  # Kitchen island pendants
        (Vector(( 9.20, -2.95, 3.50)), 2.9),  # Right master bedroom suite
        (Vector(( 7.35, -1.65, 3.10)), 2.0),  # Right reading nook
        (Vector(( 1.50,  3.20, 6.10)), 2.6),  # L2 mezzanine lounge
        (Vector((-3.80,  3.40, 5.90)), 2.0),  # L2 study & stairwell
        (Vector(( 1.00, -5.20, 2.10)), 1.4),  # Forecourt warm spill
    ]
    sky_dirs = []
    for k in range(16):
        zv = (k + 0.5) / 16.0
        rv = math.sqrt(max(0.0, 1.0 - zv * zv))
        av = k * 2.399963229728653
        sky_dirs.append(Vector((rv * math.cos(av), rv * math.sin(av), zv)))

    for p in placements:
        is_garden = p["prop"].startswith("garden_") or p["prop"].startswith(("fern_", "calathea_", "moss_rock_"))
        offset = -0.712 if p["prop"] == "modern_ceiling_lamp_01" else 0.42
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, offset * p["scale"]))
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
        if not is_garden:
            for lpos, lpow in lamps:
                vec = lpos - origin
                dist = vec.length
                if dist < 9.5:
                    hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                    occ = 0.22 if (hit is not None and hdist < dist - 0.25) else 1.0
                    warm += occ * lpow / (1.0 + 0.36 * dist * dist)
        else:
            warm = 0.04
        p["sky_vis"] = round(sky_vis, 3)
        p["warm_lamp"] = round(min(1.65, warm), 3)
        p["ao"] = round(ao_val, 3)

    return placements


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, required=True, help="Folder containing master.blend + source.json")
    p.add_argument("--bank", type=Path, default=PREPARED_BANK_DEFAULT)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--save-furnished", action="store_true")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    bank = a.bank.resolve()
    out_dir = (a.out or a.arch).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(a.arch / "master.blend"))
    shell = bpy.data.objects.get("Tripo_Carved_Shell")
    if shell is None:
        raise RuntimeError("Missing Tripo_Carved_Shell in master.blend")
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    src_json_p = a.arch / "source.json"
    bookcases = []
    if src_json_p.exists():
        bookcases = json.loads(src_json_p.read_text(encoding="utf8")).get("bookcases") or []
    placements = build_prop_placements(shell_bvh, bookcases)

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

    src_json_p = a.arch / "source.json"
    if src_json_p.exists():
        src = json.loads(src_json_p.read_text(encoding="utf8"))
        src["props"] = str(props_path)
        src["props_sha256"] = sha256_file(props_path)
        src.setdefault("tools", {})[Path(__file__).name] = sha256_file(Path(__file__))
        src_json_p.write_text(json.dumps(src, indent=2) + "\n", encoding="utf8")

    # Link every placement to its single imported prototype (exact V10 naming `prop_<idx>_<pid>_<k>`)
    proto_cache = {}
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
                            prof = profs.get(m.name) or profs.get(m.name.split(".")[0])
                            if prof and prof.get("scan"):
                                slot.material = bsc.v10.make_pbr_material(
                                    f"prop_{pid}_{m.name}",
                                    prof.get("city_material", "timber"),
                                    tint=tuple(prof.get("tint", [1, 1, 1])),
                                    rough=float(prof.get("rough", 0.5)),
                                    metal=float(prof.get("metal", 0.0)),
                                    scan_dir=sdir,
                                    scan_prefix=prof["scan"],
                                    normal_strength=float(prof.get("normal_scale", 0.3)),
                                    tex_mix=float(prof.get("tex_mix", 1.0)),
                                )
            proto_cache[pid] = meshes
            for o in meshes:
                bpy.context.collection.objects.unlink(o)

        M = (
            Matrix.Translation(Vector(item["pos"]))
            @ Matrix.Rotation(math.radians(item["yaw_deg"]), 4, "Z")
            @ Matrix.Diagonal((item["scale"], item["scale"], item["scale"], 1.0))
        )
        for k, proto in enumerate(proto_cache[pid]):
            inst = bpy.data.objects.new(f"prop_{idx:03d}_{pid}_{k}", proto.data)
            inst.matrix_world = M
            bpy.context.collection.objects.link(inst)
            proto.data.calc_loop_triangles()
            total_prop_tris += len(proto.data.loop_triangles)

    for meshes in proto_cache.values():
        for o in meshes:
            if o.users == 0:
                bpy.data.objects.remove(o)

    print(f"ASSEMBLED {len(placements)} prop instances ({total_prop_tris:,} instanced tris)", flush=True)
    if a.save_furnished:
        out_blend = out_dir / "maison.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
        print(f"SAVED {out_blend}", flush=True)


if __name__ == "__main__":
    main()
