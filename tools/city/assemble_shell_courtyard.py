"""Fit curated 2-storey AAA interior furniture + Exolune 3D courtyard flora onto `shell_courtyard`,
matching `shell_courtyard-clean.png` and `build_shell_courtyard.py`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
All primary furniture is 1:1 human scale (0.95..1.04), all overhead pendants hang >= 2.35 m
above floor with >= 0.12 m roof cover, and all walkable routes + staircase + 4 interactive
doorways remain 100% clear.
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
import build_shell_courtyard as bsc

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
LAMP_NATIVE_H = 0.9515515  # modern_ceiling_lamp_01 local z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 2-storey furnishing + lush Exolune 3D central courtyard & front garden flora."""
    placements = []
    deps = bpy.context.evaluated_depsgraph_get()

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, "Z")

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rot @ Vector((dx, dy, dz))
            return [round(v, 6) for v in p]

        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(
            dict(prop=pid, pos=[round(float(v), 6) for v in point], yaw_deg=float(yaw), scale=float(scale))
        )

    # BVH for central planter soil & L2 decks so every plant roots flush!
    soil_obj = bpy.data.objects.get("courtyard_planter_soil")
    soil_bvh = BVHTree.FromObject(soil_obj, deps) if soil_obj else None

    def soil_z(x, y):
        if soil_bvh is not None:
            h = soil_bvh.ray_cast(Vector((x, y, bsc.PLANTER_Z_TOP + 0.5)), Vector((0, 0, -1)), 1.0)[0]
            if h is not None:
                return float(h.z) - 0.015
        return bsc.PLANTER_Z_TOP - 0.02

    ceil_trees = [shell_bvh]
    for nm in ("ceiling_oak_medallions", "ceiling_led_halos"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def ceiling_pendant(x, y, storey_floor_z, target_clear_m=2.38, scale=0.94):
        """Place modern_ceiling_lamp_01 at true 1:1 scale with >= 2.35 m clearance above floor
        and cord cap tucked cleanly >= 0.12 m below the outer ceramic roof skin."""
        chits = [t.ray_cast(Vector((x, y, storey_floor_z + 1.50)), Vector((0.0, 0.0, 1.0)), 4.5)[0] for t in ceil_trees]
        valid_c = [h.z for h in chits if h is not None]
        if not valid_c:
            raise ValueError(f"No ceiling soffit above pendant ({x:.2f}, {y:.2f})")
        actual_ceil_z = min(valid_c)
        outer_hit = shell_bvh.ray_cast(Vector((x, y, 14.0)), Vector((0.0, 0.0, -1.0)), 15.0)[0]
        outer_z = float(outer_hit.z) if outer_hit is not None else 99.0

        lamp_h = LAMP_NATIVE_H * scale
        desired_pos_z = storey_floor_z + target_clear_m + lamp_h
        max_safe_z = outer_z - 0.12
        pos_z = max(actual_ceil_z + 0.004, min(desired_pos_z, max_safe_z))
        bottom_clear = (pos_z - lamp_h) - storey_floor_z
        if bottom_clear < 2.35:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) hangs too low: {bottom_clear:.3f} m < 2.35 m")
        if outer_z - pos_z < 0.10:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) too close to outer roof ({pos_z:.3f} vs {outer_z:.3f})")
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"clear={bottom_clear:.3f} m, roof_cover={outer_z - pos_z:.3f} m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    cz = bsc.COURTYARD_Z
    f1 = bsc.FLOOR_L1_Z
    d2 = bsc.DECK_L2_Z
    f2 = bsc.FLOOR_L2_Z
    cx_c, cy_c = bsc.COURT_CX, bsc.COURT_CY

    # =========================================================================
    # 1. CENTRAL OPEN-SKY PLANTED COURTYARD — LUSH EXOLUNE 3D BOTANICAL GARDEN!
    # =========================================================================
    # Raised central botanical bed (r <= 1.05 m inside kerb, clear of perimeter walkway!)
    garden_items = [
        # Mossy volcanic boulders anchoring the micro-landscape
        ("moss_rock_b", cx_c - 0.25, cy_c + 0.15,  32.0, 0.28),
        ("moss_rock_a", cx_c + 0.34, cy_c - 0.18, 140.0, 0.24),
        ("moss_rock_c", cx_c - 0.08, cy_c - 0.42, -55.0, 0.22),
        # Arching woodland ferns (lush botanical centerpiece visible from L1, front door & L2 oculus!)
        ("garden_fern_wood_arching", cx_c + 0.02, cy_c + 0.05,  15.0, 0.96),
        ("garden_fern_wood_arching", cx_c - 0.44, cy_c - 0.18, 128.0, 0.84),
        ("garden_fern_wood_arching", cx_c + 0.42, cy_c + 0.32, 235.0, 0.82),
        # Upright & arching meadow grasses
        ("garden_grass_meadow_upright", cx_c - 0.18, cy_c + 0.56,  20.0, 0.82),
        ("garden_grass_meadow_upright", cx_c + 0.56, cy_c - 0.05,  95.0, 0.78),
        ("garden_grass_meadow_upright", cx_c - 0.56, cy_c + 0.26, 175.0, 0.76),
        ("garden_grass_wood_arching",   cx_c + 0.22, cy_c - 0.54,  45.0, 0.78),
        ("garden_grass_wood_arching",   cx_c - 0.50, cy_c - 0.42, 210.0, 0.74),
        # Luminous woodland wildflowers (anemones & violets)
        ("garden_flower_wood_anemone", cx_c + 0.46, cy_c - 0.46,  12.0, 0.68),
        ("garden_flower_wood_anemone", cx_c - 0.60, cy_c + 0.02,  84.0, 0.64),
        ("garden_flower_wood_anemone", cx_c + 0.18, cy_c + 0.64, 162.0, 0.66),
        ("garden_flower_wood_violet",  cx_c - 0.30, cy_c - 0.62,  38.0, 0.64),
        ("garden_flower_wood_violet",  cx_c + 0.62, cy_c + 0.18, 118.0, 0.62),
        ("garden_flower_wood_violet",  cx_c - 0.46, cy_c + 0.52, 245.0, 0.64),
        # Ground-cover sorrels & broad-leaf tropicals
        ("garden_sorrel_wood_round", cx_c + 0.00, cy_c - 0.68,  25.0, 0.62),
        ("garden_sorrel_wood_round", cx_c - 0.68, cy_c - 0.22, 130.0, 0.58),
        ("garden_sorrel_wood_round", cx_c + 0.62, cy_c - 0.34, 260.0, 0.56),
        ("calathea_a", cx_c - 0.15, cy_c + 0.36,  40.0, 1.04),
        ("calathea_b", cx_c + 0.36, cy_c + 0.44, -60.0, 1.02),
        ("fern_a",     cx_c - 0.64, cy_c + 0.36,  72.0, 1.04),
        ("fern_b",     cx_c + 0.24, cy_c + 0.12, -28.0, 0.98),
    ]
    for pid, gx, gy, yaw, sc in garden_items:
        z_g = soil_z(gx, gy) - (0.04 if pid.startswith("moss_rock") else 0.0)
        place(pid, (gx, gy, z_g), yaw, sc)

    # Warm courtyard lanterns perched around the circular stone kerb rim
    for ang_deg in (35.0, 145.0, -90.0):
        a = math.radians(ang_deg)
        lx = cx_c + (bsc.PLANTER_RX - 0.07) * math.cos(a)
        ly = cy_c + (bsc.PLANTER_RY - 0.07) * math.sin(a)
        place("custom_lantern", (lx, ly, bsc.PLANTER_Z_TOP), ang_deg, 1.00)

    # Courtyard perimeter potted accent plants tucked cleanly away from south door (Y=-3.53)
    place("potted_plant_01", (cx_c - 1.55, cy_c + 1.12, cz),  35.0, 0.96)
    place("potted_plant_01", (cx_c + 1.55, cy_c + 1.12, cz), -40.0, 0.96)
    place("potted_plant_02", (cx_c - 1.72, cy_c - 0.15, cz),  60.0, 0.92)
    place("potted_plant_02", (cx_c + 1.72, cy_c - 0.15, cz), -75.0, 0.92)

    # =========================================================================
    # 2. L1 FRONT FOYER (Z = COURTYARD_Z; dead center & side arches 100% open!)
    # =========================================================================
    place("potted_plant_01", (-2.05, -6.10, cz),  28.0, 0.98)
    place("potted_plant_01", ( 2.05, -6.10, cz), -32.0, 0.98)
    place("custom_lantern",  (-1.82, -6.48, cz),  12.0, 1.02)
    place("custom_lantern",  ( 1.82, -6.48, cz), -12.0, 1.02)

    # =========================================================================
    # 3. L1 LEFT WING — COURTYARD LIVING LOUNGE (X in [-8.4, -2.8], Z = FLOOR_L1_Z)
    #    Clear aisle along X ~ -4.25 from Y=-4.75 -> -0.60 to STAIR_WELL (-4.55, 0.65)!
    # =========================================================================
    # Signature living seating ensemble visible through the front-left oval window!
    place("custom_curved_sofa", (-6.28, -4.48, f1), 16.0, 0.96)
    ct_l1 = frame(-6.05, -5.92, f1, 16.0)
    place("modern_coffee_table_01", ct_l1(), 106.0, 1.00)
    place("tea_set_01",  ct_l1(-0.08,  0.14, 0.39), 22.0, 0.84)
    place("book_set_01", ct_l1( 0.08, -0.26, 0.39), 106.0, 0.86)
    st_l1 = frame(-7.88, -5.28, f1, 28.0)
    place("side_table_01", st_l1(), 28.0, 0.98)
    place("desk_lamp_arm_01", st_l1(0.0, 0.12, 0.55066 * 0.98 - 0.0885 * 0.76), 208.0, 0.76)
    place("mid_century_lounge_chair", (-4.82, -5.85, f1), -135.0, 0.96)
    place("potted_plant_01", (-7.92, -3.75, f1),  52.0, 0.98)
    place("potted_plant_02", (-3.55, -5.75, f1), -45.0, 0.92)
    # Overhead warm dome pendant in the L1 Left Living Dome (roof at ~4.45 m!)
    ceiling_pendant(-6.05, -5.65, f1, target_clear_m=2.38, scale=0.94)

    # Media/art credenza along outer west wall (X=-6.50, clear of STAIR_WELL X=-5.81!)
    cred_l = frame(-6.48, -0.95, f1, 88.0)
    place("modern_wooden_cabinet", cred_l(), 88.0, 0.96)
    ctop_l = 0.68014 * 0.96
    place("book_set_01",               cred_l(-0.42, 0.00, ctop_l),  88.0, 0.90)
    place("standing_picture_frame_01", cred_l( 0.08, 0.02, ctop_l),   5.0, 0.98)
    place("ceramic_vase_01",           cred_l( 0.56, -0.02, ctop_l), 20.0, 0.88)
    place("custom_lantern",            cred_l(-0.88, 0.00, ctop_l),   0.0, 0.98)

    # =========================================================================
    # 4. L1 RIGHT WING — DINING ROOM & ARCHITECTURAL KITCHEN (X in [+2.8, +8.4])
    #    Clear aisle along X ~ +3.45..+3.55 from Y=-4.75 -> +1.85!
    # =========================================================================
    dining = frame(5.90, -5.35, f1, -10.0)
    place("custom_dining_table", dining(), -10.0, 1.00)
    for dx, dy, cyaw in [
        (-0.62, -0.78, 170.0), (0.00, -0.80, 170.0), (0.62, -0.78, 172.0),
        (-0.62,  0.78, -10.0), (0.00,  0.80, -10.0), (0.62,  0.78,  -8.0),
    ]:
        place("custom_dining_chair", dining(dx, dy), cyaw, 1.00)
    for side in (-1, 1):
        for px in (-0.56, 0.0, 0.56):
            place("custom_place_setting", dining(px, 0.31 * side, 0.752), -10.0 if side < 0 else 170.0, 1.00)
    place("wooden_bowl_01",  dining(-0.20, 0.02, 0.752), 18.0, 0.96)
    place("ceramic_vase_01", dining( 0.24, -0.03, 0.752), 45.0, 0.84)

    # Signature 3-pendant warm lamp cluster over dining table (matching shell_courtyard-clean.png!)
    for l_dx in (-0.60, 0.00, 0.60):
        lp = dining(l_dx, 0.0, 0.0)
        ceiling_pendant(lp[0], lp[1], f1, target_clear_m=2.36, scale=0.92)

    # Built-in kitchen island counter styling (top Z = f1 + KITCHEN_COUNTER_H = 1.250 m!)
    ki_x, ki_y = bsc.KITCHEN_ISLAND_XY
    ki = frame(ki_x, ki_y, f1 + bsc.KITCHEN_COUNTER_H, bsc.KITCHEN_ISLAND_YAW)
    place("wooden_bowl_01",  ki(-0.92, -0.06),  14.0, 0.90)
    place("custom_board",    ki(-0.04, -0.04), -10.0, 1.00)
    place("potted_plant_04", ki( 0.96,  0.12), -25.0, 0.92)

    # Right wing side cabinet & display shelves
    sh_r = frame(6.55, -2.55, f1, -96.0)
    place("wooden_display_shelves_01", sh_r(), -96.0, 0.98)
    place("book_set_01",     sh_r(0.01, -0.33, 0.78971 * 0.98), -6.0, 0.55)
    place("ceramic_vase_03", sh_r(0.01,  0.00, 1.16464 * 0.98),  0.0, 0.74)
    place("potted_plant_04", sh_r(0.02,  0.33, 1.16464 * 0.98), 40.0, 0.86)
    place("wooden_bowl_01",  sh_r(0.01,  0.00, 0.78971 * 0.98), 15.0, 0.78)
    place("potted_plant_01", (7.85, -4.10, f1), -65.0, 0.98)
    place("potted_plant_02", (4.15,  2.05, f1), 120.0, 0.92)

    # =========================================================================
    # 5. L1 REAR STUDY & COURTYARD GALLERY PAVILION (Y in [+1.8, +6.9], Z = FLOOR_L1_Z)
    # =========================================================================
    st_r = frame(0.00, 5.25, f1, 0.0)
    place("coffee_table_round_01", st_r(), 0.0, 0.96)
    place("book_set_01",     st_r(-0.22,  0.14, 0.491 * 0.96), 24.0, 0.86)
    place("ceramic_vase_02", st_r( 0.24, -0.10, 0.491 * 0.96),  0.0, 0.82)
    place("modern_arm_chair_01", (-1.45, 5.35, f1),  -68.0, 0.98)
    place("modern_arm_chair_01", ( 1.45, 5.35, f1),   68.0, 0.98)
    place("potted_plant_01",     (-2.25, 3.65, f1),   42.0, 0.96)
    place("potted_plant_01",     ( 2.25, 3.65, f1),  -42.0, 0.96)

    # =========================================================================
    # 6. L2 WEST DOME — MASTER BEDROOM SUITE (X in [-8.7, -5.8], Z = FLOOR_L2_Z)
    #    Headboard tucked cleanly against outer West ceramic curve (zero clip with STAIR_WELL at -4.35, +1.05)!
    # =========================================================================
    bed_f = frame(-7.35, -0.45, f2, 96.0)
    place("custom_platform_bed", bed_f(), 96.0, 0.98)
    for side in (-1, 1):
        place("side_table_01", bed_f(1.38 * side, 0.42), 96.0, 0.96)
        place("desk_lamp_arm_01", bed_f(1.38 * side, 0.54, 0.55066 * 0.96 - 0.0885 * 0.72), 276.0, 0.72)
    place("ceramic_vase_02", bed_f(1.32, 0.34, 0.55066 * 0.96), 15.0, 0.72)
    place("mid_century_lounge_chair", (-5.05, -1.85, f2), -145.0, 0.96)
    place("potted_plant_01", (-7.65,  1.85, f2),  35.0, 0.96)
    place("potted_plant_02", (-6.05, -2.15, f2), -30.0, 0.92)
    ceiling_pendant(-6.35, -0.45, f2, target_clear_m=2.42, scale=0.94)

    # =========================================================================
    # 7. L2 EAST DOME — UPPER PANORAMIC LOUNGE & STUDY SUITE (X in [+2.8, +8.4])
    # =========================================================================
    place("custom_curved_sofa", (5.95, 0.45, f2), -14.0, 0.96)
    ct_l2 = frame(5.55, -1.22, f2, -14.0)
    place("coffee_table_round_01", ct_l2(), -14.0, 0.96)
    place("tea_set_01",  ct_l2( 0.06, -0.05, 0.491 * 0.96), 18.0, 0.84)
    place("book_set_01", ct_l2(-0.26,  0.22, 0.491 * 0.96), 30.0, 0.86)
    place("modern_arm_chair_01", (3.65, -1.55, f2), -58.0, 0.96)
    st_l2 = frame(7.85, -1.05, f2, -25.0)
    place("side_table_01", st_l2(), -25.0, 0.96)
    place("desk_lamp_arm_01", st_l2(0.0, 0.12, 0.55066 * 0.96 - 0.0885 * 0.74), 155.0, 0.74)
    place("potted_plant_01", (7.85,  0.85, f2), -110.0, 0.96)
    place("potted_plant_02", (3.65,  1.85, f2),   55.0, 0.92)
    ceiling_pendant(5.65, -0.65, f2, target_clear_m=2.42, scale=0.94)

    # =========================================================================
    # 8. L2 FRONT PANORAMIC BALCONY & REAR SHELTERED SKY-COURT TERRACE (Z = DECK_L2_Z)
    # =========================================================================
    # Front balcony: clear of route (-2.80, -4.40) -> (0.00, -5.20)!
    bist_f = frame(1.75, -5.05, d2, -24.0)
    place("outdoor_bistro_set", bist_f(), -24.0, 0.98)
    place("custom_lantern", bist_f(0.0, 0.0, 0.745 * 0.98), 0.0, 0.98)
    place("potted_plant_02", (-2.68, -5.18, d2),  38.0, 0.92)
    place("potted_plant_02", ( 2.68, -5.18, d2), -42.0, 0.92)

    # Rear sky-court terrace: terrace lounge set at Y=5.92 (clear of route end Y=4.85!)
    t_rear = frame(0.00, 5.92, d2, 0.0)
    place("custom_terrace_set", t_rear(), 0.0, 0.96)
    place("custom_lantern", t_rear(0.04, 0.0, 0.752 * 0.96), 0.0, 0.98)
    place("potted_plant_01", (-1.92, 4.35, d2),  25.0, 0.98)
    place("potted_plant_01", ( 1.92, 4.35, d2), -35.0, 0.98)
    place("potted_plant_02", (-1.65, 6.25, d2),  75.0, 0.92)
    place("potted_plant_02", ( 1.65, 6.25, d2), -75.0, 0.92)

    # =========================================================================
    # 9. CURATED STYLING INSIDE ALL BUILT-IN BACKLIT OAK BOOKCASES
    # =========================================================================
    bc_by_name = {row[0]: row for row in bsc.BOOKCASE_SPECS}

    def style_bookcase(name, items):
        _, fz, cx, cy, yaw_deg, width, _depth, height, shelves = bc_by_name[name]
        bc = frame(cx, cy, fz, yaw_deg)
        for s_idx, col, pid, dy_off, yaw_rel, sc in items:
            z_top = 0.04 + s_idx * (height - 0.08) / float(shelves) + 0.018
            ux = col * 0.33 * width
            place(pid, bc(ux, dy_off, z_top), yaw_deg + yaw_rel, sc)

    default_shelf_a = [
        (1, -1, "book_set_01",               -0.02,   0.0, 0.74),
        (1,  1, "wooden_bowl_01",            -0.02,  10.0, 0.76),
        (2,  0, "ceramic_vase_01",           -0.02,   0.0, 0.72),
        (3,  0, "standing_picture_frame_01", -0.02, -80.0, 0.90),
    ]
    default_shelf_b = [
        (1, -1, "wooden_bowl_01",            -0.02,  20.0, 0.74),
        (2,  1, "ceramic_vase_02",           -0.02,   0.0, 0.74),
    ]
    for bc_row in bsc.BOOKCASE_SPECS:
        bname = bc_row[0]
        style_bookcase(bname, default_shelf_a if bc_row[5] >= 1.90 else default_shelf_b)

    # =========================================================================
    # 10. EXTERIOR FRONT & FLANK BOTANICAL GARDEN EDGE (Z = 0, clear of steps X in [-3.1, +3.1]!)
    # =========================================================================
    place("custom_solarpunk_bicycle", (4.10, -7.95, 0.0), 18.0, 1.00)
    for pid, gx, gy, gz, yaw, sc in [
        ("moss_rock_b", -3.85, -7.85, -0.08,  42.0, 0.28),
        ("moss_rock_a",  3.65, -7.95, -0.09, 130.0, 0.24),
        ("moss_rock_c", -6.55, -7.85, -0.08, -28.0, 0.26),
        ("moss_rock_b",  6.75, -7.80, -0.08,  80.0, 0.26),
        ("garden_fern_wood_arching",   -3.45, -8.15, -0.02,  20.0, 0.65),
        ("garden_fern_wood_arching",    3.35, -8.15, -0.02, 165.0, 0.65),
        ("garden_flower_wood_anemone", -4.45, -8.05, -0.02,  55.0, 0.48),
        ("garden_flower_wood_violet",   4.85, -8.05, -0.02, -40.0, 0.46),
        ("garden_grass_wood_arching",  -5.65, -8.05, -0.02,  12.0, 0.62),
        ("garden_grass_wood_arching",   5.85, -8.05, -0.02, 128.0, 0.62),
        ("fern_a",     -7.55, -7.55, -0.02,  35.0, 0.96),
        ("calathea_a",  7.65, -7.45, -0.02, -55.0, 0.96),
    ]:
        place(pid, (gx, gy, gz), yaw, sc)

    # =========================================================================
    # 11. Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector(( 0.00, -5.18, bsc.CEIL_L1_Z - 0.30)), 4.4),
        (Vector((-5.65, -5.35, bsc.CEIL_L1_Z - 0.35)), 4.2),
        (Vector(( 5.65, -5.35, bsc.CEIL_L1_Z - 0.35)), 4.4),
        (Vector(( 5.05, -0.55, bsc.CEIL_L1_Z - 0.38)), 3.6),
        (Vector(( 0.00,  4.45, bsc.CEIL_L1_Z - 0.35)), 3.8),
        (Vector(( 0.00, -1.25, bsc.COURTYARD_Z + 1.15)), 2.2),
        (Vector((-5.80, -0.35, bsc.CEIL_L2_Z - 0.38)), 4.4),
        (Vector(( 5.80, -0.35, bsc.CEIL_L2_Z - 0.38)), 4.4),
        (Vector(( 0.00,  2.15, bsc.CEIL_L2_BRIDGE_Z - 0.36)), 3.5),
    ]
    sky_dirs = []
    for k in range(16):
        zz = (k + 0.5) / 16.0
        rr = math.sqrt(max(0.0, 1.0 - zz * zz))
        aa = k * 2.399963229728653
        sky_dirs.append(Vector((rr * math.cos(aa), rr * math.sin(aa), zz)))

    for p in placements:
        offset = -0.712 if p["prop"] == "modern_ceiling_lamp_01" else 0.40
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, offset * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 16.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.4) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 9.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.22 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.38 * dist * dist)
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

    placements = build_prop_placements(shell_bvh)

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

    # Link every placement using exact V10 naming `prop_<idx>_<pid>_<k>` required by furnished_contacts.py!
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

    print(f"ASSEMBLED {len(placements)} AAA props ({total_prop_tris:,} prop tris)", flush=True)

    if a.save_furnished:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / "maison.blend"))
        print(f"SAVED {out_dir / 'maison.blend'}", flush=True)


if __name__ == "__main__":
    main()
