"""Assemble curated 3-storey AAA CC0 furnishing & lush ribbon terrace flora on `ribbon_low` (`props.json` + `maison.blend`).

Reuses the prepared prop bank (`E:/ExoluneAssets/maison-aaa-2026-12-12/prepared`) and
follows the exact V10 `assemble_shell_duplex.py` contract required by `furnished_contacts.py`,
`cook.py`, `materials.py`, and `deliver_furnished_batch.py`.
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
import build_ribbon_low as brl

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree, planter_beds: list[dict]):
    """Curated 3-storey collective lobby, 2 visitable show apartments, lit suites & lush planted ribbon terraces."""
    placements = []
    deps = bpy.context.evaluated_depsgraph_get()

    def frame(x, y, z, angle):
        rotation = Matrix.Rotation(math.radians(angle), 3, "Z")

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rotation @ Vector((dx, dy, dz))
            return [round(v, 6) for v in p]

        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(dict(
            prop=pid,
            pos=[round(float(v), 6) for v in point],
            yaw_deg=float(yaw),
            scale=float(scale),
        ))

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

    def ceiling_pendant(x, y, storey_floor_z, target_clear_m=2.38, scale=0.88, upper_limit_z=None):
        """Place modern_ceiling_lamp_01 (native z in [-0.952, 0.000]) with >= 2.35 m floor clearance
        AND cord cap tucked cleanly >= 0.06 m inside the slab/roof cavity (zero upstairs/roof pokethrough!)."""
        ceil_surfaces = [shell_bvh]
        for nm in ("ceiling_oak_medallions", "ceiling_led_halos"):
            o = bpy.data.objects.get(nm)
            if o:
                ceil_surfaces.append(BVHTree.FromObject(o, deps))
        chits = [t.ray_cast(Vector((x, y, storey_floor_z + 1.50)), (0.0, 0.0, 1.0), 5.0)[0] for t in ceil_surfaces]
        valid_c = [h.z for h in chits if h is not None]
        if not valid_c:
            raise ValueError(f"No ceiling above pendant ({x:.2f}, {y:.2f})")
        actual_ceil_z = min(valid_c)

        up_surfaces = [shell_bvh]
        for nm in ("interior_l2_floor", "interior_l3_floor", "solar_pv_arrays"):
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
        max_safe_z = min(cavity_top - 0.06, outer_z - 0.08)
        if upper_limit_z is not None:
            max_safe_z = min(max_safe_z, upper_limit_z)
        pos_z = max(actual_ceil_z + 0.004, min(desired_pos_z, max_safe_z))
        bottom_z = pos_z - lamp_h
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"bottom={bottom_z:.3f} (+{bottom_z - storey_floor_z:.3f} m above floor), "
            f"cavity_top={cavity_top:.3f} (margin={cavity_top - pos_z:.3f} m)",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    f1, d1 = brl.FLOOR_1_Z, brl.DECK_1_Z
    f2, d2 = brl.FLOOR_2_Z, brl.DECK_2_Z
    f3, d3 = brl.FLOOR_3_Z, brl.DECK_3_Z

    # =========================================================================
    # LEVEL 1 — FRONT ARRIVAL GARDEN & SHELTERED ENTRY APRON
    # =========================================================================
    for pid, px, py, pz, yaw, sc in [
        ("moss_rock_a", -2.55, -8.85, -0.08, 35.0, 0.34),
        ("moss_rock_b",  4.65, -7.85, -0.08, 118.0, 0.32),
        ("moss_rock_c", -11.40, -9.20, -0.08, -42.0, 0.30),
        ("fern_a",      -2.20, -9.45, -0.02, 22.0, 0.95),
        ("calathea_a",  -3.35, -9.85, -0.02, -38.0, 0.92),
        ("fern_b",       4.25, -8.35, -0.02, 64.0, 0.88),
        ("calathea_b",   5.15, -7.65, -0.02, 18.0, 0.96),
        ("garden_grass_meadow_upright", -10.85, -9.85, -0.02, 15.0, 0.65),
        ("garden_flower_wood_anemone",   10.25, -6.55, -0.02, 42.0, 0.58),
    ]:
        place(pid, (px, py, pz), yaw, sc)

    # Full-size 1:1 Solarpunk bicycle parked neatly on the right side of the covered arrival apron (clear of main walk!)
    place("custom_solarpunk_bicycle", (2.82, -5.65, d1), 82.0, 1.00)
    place("potted_plant_01", (-0.95, -6.15, d1), 35.0, 0.98)

    # =========================================================================
    # LEVEL 1 — CENTRAL COLLECTIVE LOBBY & RECEPTION ATRIUM (Z = 0.340 m)
    # =========================================================================
    # Reception desk top props (`L1_RECEPTION_POS = (-1.15, -0.55)`, honed stone top at f1 + 0.960 m)
    rec = frame(brl.L1_RECEPTION_POS[0], brl.L1_RECEPTION_POS[1], f1 + 0.960, brl.L1_RECEPTION_YAW)
    place("desk_lamp_arm_01", rec(-0.78, -0.06, -0.048), brl.L1_RECEPTION_YAW - 22.0, 0.76)
    place("book_set_01", rec(0.05, 0.04, 0.0), brl.L1_RECEPTION_YAW + 8.0, 0.92)
    place("ceramic_vase_01", rec(0.76, -0.04, 0.0), 18.0, 0.84)

    # Collective lobby lounge seating corner (east-front of lobby, clear of main_entry & apt1_entry!)
    lob_t = frame(2.85, -2.05, f1, -18.0)
    place("coffee_table_round_01", lob_t(), -18.0, 0.96)
    place("ceramic_vase_02", lob_t(0.10, -0.08, 0.491 * 0.96), 0.0, 0.80)
    place("mid_century_lounge_chair", (2.75, -0.45, f1), -170.0, 0.96)
    place("modern_arm_chair_01", (1.60, -2.55, f1), 58.0, 0.96)
    place("potted_plant_01", (3.35, -3.20, f1), -32.0, 0.98)
    place("potted_plant_02", (-2.25, 1.55, f1), 54.0, 0.94)
    ceiling_pendant(0.65, -0.60, f1, target_clear_m=2.38, scale=0.86, upper_limit_z=f2 - 0.07)

    # =========================================================================
    # LEVEL 1 — WEST WING COLLECTIVE GARDEN LOUNGE & READING ROOM (Z = 0.340 m)
    # =========================================================================
    place("custom_curved_sofa", (-7.35, -1.75, f1), 16.0, 0.98)
    l1w_t = frame(-7.15, -3.70, f1, 16.0)
    place("modern_coffee_table_01", l1w_t(), 106.0, 1.00)
    place("tea_set_01", l1w_t(0.06, 0.0, 0.39 * 1.00), 16.0, 0.88)
    place("book_set_01", l1w_t(-0.34, 0.02, 0.39 * 1.00), 16.0, 0.90)
    place("mid_century_lounge_chair", (-4.85, -3.55, f1), -74.0, 0.98)
    place("modern_arm_chair_01", (-9.45, -3.95, f1), 72.0, 0.98)

    # Reading credenza & display bookshelf along West Wing inner curve
    cred_w1 = frame(-9.65, -0.65, f1, -48.0)
    place("modern_wooden_cabinet", cred_w1(), -48.0, 0.96)
    ctop_w1 = 0.68014 * 0.96
    place("desk_lamp_arm_01", cred_w1(-0.74, 0.16, ctop_w1 - 0.0885 * 0.74), 132.0, 0.74)
    place("standing_picture_frame_01", cred_w1(0.08, 0.0, ctop_w1), -48.0, 0.96)
    place("ceramic_vase_03", cred_w1(0.74, -0.02, ctop_w1), 0.0, 0.84)

    sh_w1 = frame(-5.15, 0.65, f1, -152.0)
    place("wooden_display_shelves_01", sh_w1(), -152.0, 1.00)
    place("book_set_01", sh_w1(0.01, -0.32, 0.78971), -62.0, 0.56)
    place("ceramic_vase_02", sh_w1(0.01, 0.32, 1.16464), 0.0, 0.74)
    place("potted_plant_04", sh_w1(0.02, 0.0, 1.16464), 25.0, 0.88)

    place("potted_plant_01", (-10.65, -5.25, f1), 45.0, 0.98)
    place("potted_plant_02", (-4.45, -6.15, f1), -65.0, 0.94)
    ceiling_pendant(-7.40, -3.50, f1, target_clear_m=2.38, scale=0.86, upper_limit_z=f2 - 0.07)

    # =========================================================================
    # LEVEL 1 — EAST WING SHOW APARTMENT #1 (LIVING, DINING & KITCHEN, Z = 0.340 m)
    # =========================================================================
    place("custom_curved_sofa", (8.25, 0.95, f1), -24.0, 0.98)
    l1e_t = frame(7.65, -0.95, f1, -24.0)
    place("coffee_table_round_01", l1e_t(), -24.0, 0.98)
    place("tea_set_01", l1e_t(0.05, -0.05, 0.491 * 0.98), 10.0, 0.88)
    place("ceramic_vase_02", l1e_t(-0.28, 0.25, 0.491 * 0.98), 0.0, 0.80)
    place("modern_arm_chair_01", (5.65, -1.55, f1), 54.0, 0.98)
    place("mid_century_lounge_chair", (9.85, -1.25, f1), -92.0, 0.98)

    # Show Apt #1 dining table & 4 chairs (north-east panoramic bay!)
    din1 = frame(6.55, 5.85, f1, -14.0)
    place("custom_dining_table", din1(), -14.0, 1.00)
    for dx, dy, cyaw in [
        (-0.55, -0.76, 166.0), (0.55, -0.76, 166.0),
        (-0.55,  0.76, -14.0), (0.55,  0.76, -14.0),
    ]:
        place("custom_dining_chair", din1(dx, dy), cyaw, 1.00)
    for side in (-1, 1):
        for px in (-0.52, 0.52):
            place("custom_place_setting", din1(px, 0.30 * side, 0.752), -14.0 if side < 0 else 166.0, 1.00)
    place("wooden_bowl_01", din1(-0.14, 0.02, 0.752), 12.0, 0.94)
    place("ceramic_vase_01", din1(0.22, -0.04, 0.752), 35.0, 0.84)

    # Show Apt #1 built-in kitchen island counter props (`L1_KITCHEN_POS`)
    ki1 = frame(brl.L1_KITCHEN_POS[0], brl.L1_KITCHEN_POS[1], f1 + brl.KITCHEN_COUNTER_HEIGHT_M, brl.L1_KITCHEN_YAW)
    place("custom_board", ki1(-0.08, -0.04), brl.L1_KITCHEN_YAW, 1.00)
    place("wooden_bowl_01", ki1(-0.92, -0.06), 14.0, 0.88)
    place("potted_plant_04", ki1(0.98, 0.12), -20.0, 0.92)

    place("potted_plant_01", (10.75, 2.25, f1), -65.0, 0.98)
    place("potted_plant_02", (5.15, 3.65, f1), 40.0, 0.92)
    ceiling_pendant(7.60, 0.20, f1, target_clear_m=2.38, scale=0.86, upper_limit_z=f2 - 0.07)
    ceiling_pendant(7.40, 4.80, f1, target_clear_m=2.38, scale=0.86, upper_limit_z=f2 - 0.07)

    # =========================================================================
    # LEVEL 2 — WEST WING SHOW APARTMENT #2 (LIVING, KITCHEN & BALCONY ACCESS, Z = 3.650 m)
    # =========================================================================
    place("custom_curved_sofa", (-7.30, -2.05, f2), 18.0, 0.98)
    l2w_t = frame(-7.15, -3.95, f2, 18.0)
    place("coffee_table_round_01", l2w_t(), 18.0, 0.96)
    place("tea_set_01", l2w_t(0.04, -0.04, 0.491 * 0.96), 24.0, 0.86)
    place("book_set_01", l2w_t(-0.28, 0.22, 0.491 * 0.96), 30.0, 0.88)
    place("mid_century_lounge_chair", (-4.85, -3.65, f2), -76.0, 0.96)
    place("modern_arm_chair_01", (-9.45, -4.15, f2), 68.0, 0.96)

    cred_w2 = frame(-9.60, -1.00, f2, -52.0)
    place("modern_wooden_cabinet", cred_w2(), -52.0, 0.96)
    ctop_w2 = 0.68014 * 0.96
    place("desk_lamp_arm_01", cred_w2(-0.72, 0.16, ctop_w2 - 0.0885 * 0.74), 128.0, 0.74)
    place("ceramic_vase_03", cred_w2(0.42, 0.0, ctop_w2), 0.0, 0.86)
    place("standing_picture_frame_01", cred_w2(-0.10, 0.02, ctop_w2), -36.0, 0.96)

    # Show Apt #2 built-in kitchen island counter props (`L2_KITCHEN_POS`)
    ki2 = frame(brl.L2_KITCHEN_POS[0], brl.L2_KITCHEN_POS[1], f2 + brl.KITCHEN_COUNTER_HEIGHT_M, brl.L2_KITCHEN_YAW)
    place("custom_board", ki2(-0.05, -0.04), brl.L2_KITCHEN_YAW, 1.00)
    place("wooden_bowl_01", ki2(0.88, -0.06), 20.0, 0.88)
    place("potted_plant_04", ki2(-0.92, 0.10), 15.0, 0.92)

    place("potted_plant_01", (-10.50, -5.10, f2), 38.0, 0.96)
    place("potted_plant_02", (-3.55, -1.80, f2), -45.0, 0.92)
    ceiling_pendant(-7.20, -3.40, f2, target_clear_m=2.38, scale=0.86, upper_limit_z=f3 - 0.07)

    # =========================================================================
    # LEVEL 2 — EAST WING PANORAMIC RESIDENCE (LIT & FURNISHED FOR 360° VIEWS, Z = 3.650 m)
    # =========================================================================
    place("custom_curved_sofa", (8.10, 1.45, f2), -22.0, 0.98)
    l2e_t = frame(7.55, -0.45, f2, -22.0)
    place("modern_coffee_table_01", l2e_t(), 68.0, 0.98)
    place("book_set_01", l2e_t(-0.18, 0.02, 0.39 * 0.98), -22.0, 0.90)
    place("ceramic_vase_01", l2e_t(0.24, -0.02, 0.39 * 0.98), 0.0, 0.84)
    place("modern_arm_chair_01", (5.45, -1.15, f2), 55.0, 0.96)
    place("mid_century_lounge_chair", (9.75, -0.75, f2), -98.0, 0.96)

    din2 = frame(7.85, 5.15, f2, -18.0)
    place("custom_dining_table", din2(), -18.0, 0.98)
    for dx, dy, cyaw in [
        (-0.55, -0.75, 162.0), (0.55, -0.75, 162.0),
        (-0.55,  0.75, -18.0), (0.55,  0.75, -18.0),
    ]:
        place("custom_dining_chair", din2(dx, dy), cyaw, 0.98)
    place("wooden_bowl_01", din2(0.0, 0.0, 0.752 * 0.98), 18.0, 0.92)
    place("potted_plant_01", (10.65, 2.35, f2), -45.0, 0.96)
    ceiling_pendant(7.40, 1.20, f2, target_clear_m=2.38, scale=0.86, upper_limit_z=f3 - 0.07)

    # =========================================================================
    # LEVEL 2 — WRAP-AROUND RIBBON BALCONY TERRACE SEATING (Z = 3.620 m)
    # =========================================================================
    def terrace_pt_yaw(x_hint, y_hint, level=-1.18):
        px, py = brl.project_to_level(x_hint, y_hint, level)
        gx, gy = brl.plan_grad(px, py)
        # Local +Y of outdoor_bistro_set aligns along the terrace tangent (-gy, gx) so chairs never clip glazing or rail!
        tang_deg = math.degrees(math.atan2(gx, -gy)) - 90.0
        return px, py, tang_deg

    for xh, yh in [(-8.95, -9.85), (7.65, -5.55)]:
        tx, ty, yaw = terrace_pt_yaw(xh, yh, level=-1.18)
        tz = ray_surface_z(tx, ty, d2 + 0.55, 1.2)
        place("outdoor_bistro_set", (tx, ty, tz), yaw, 0.98)
        place("custom_lantern", (tx, ty, tz + 0.745 * 0.98), yaw, 0.96)
    for xh, yh, yaw in [(-3.60, -8.85, 18.0), (4.20, -5.65, -40.0)]:
        px, py = brl.project_to_level(xh, yh, -1.18)
        tz = ray_surface_z(px, py, d2 + 0.55, 1.2)
        place("potted_plant_02", (px, py, tz), yaw, 0.92)

    # =========================================================================
    # LEVEL 3 — EAST WING VISITABLE PENTHOUSE TERRACE LOUNGE (Z = 6.950 m)
    # =========================================================================
    place("custom_curved_sofa", (5.55, 1.85, f3), -16.0, 0.98)
    l3e_t = frame(5.15, -0.05, f3, -16.0)
    place("coffee_table_round_01", l3e_t(), -16.0, 0.98)
    place("tea_set_01", l3e_t(0.05, -0.04, 0.491 * 0.98), 18.0, 0.88)
    place("book_set_01", l3e_t(-0.28, 0.22, 0.491 * 0.98), 42.0, 0.90)
    place("mid_century_lounge_chair", (2.95, -0.55, f3), 58.0, 0.98)
    place("modern_arm_chair_01", (7.45, -0.65, f3), -68.0, 0.98)

    cred_e3 = frame(3.65, 1.65, f3, 72.0)
    place("modern_wooden_cabinet", cred_e3(), 72.0, 0.96)
    ctop_e3 = 0.68014 * 0.96
    place("desk_lamp_arm_01", cred_e3(-0.72, 0.16, ctop_e3 - 0.0885 * 0.74), 252.0, 0.74)
    place("standing_picture_frame_01", cred_e3(0.06, 0.0, ctop_e3), 48.0, 0.96)
    place("ceramic_vase_01", cred_e3(0.72, -0.02, ctop_e3), 15.0, 0.84)

    # Penthouse Master Bed Suite in quiet rear-east sweep of Wing B
    bed3 = frame(8.75, 4.35, f3, -42.0)
    place("custom_platform_bed", bed3(), -42.0, 0.98)
    for side in (-1, 1):
        place("side_table_01", bed3(1.42 * side, 0.42), -42.0, 0.96)
        place("desk_lamp_arm_01", bed3(1.42 * side, 0.56, 0.55066 * 0.96 - 0.0885 * 0.70), 138.0, 0.70)
    place("potted_plant_01", (9.95, 1.15, f3), -55.0, 0.96)
    place("potted_plant_02", (6.95, 7.15, f3), 115.0, 0.92)
    # Vaulted clerestory crown pendant (massive vertical clearance under Wing B canopy!)
    ceiling_pendant(brl.CROWN_B_C[0], brl.CROWN_B_C[1], f3, target_clear_m=2.65, scale=0.95)

    # =========================================================================
    # LEVEL 3 — WEST WING SOLAR-DOME PANORAMIC SUITE (LIT FOR 360° VIEWS, Z = 6.950 m)
    # =========================================================================
    place("custom_curved_sofa", (-7.15, -2.00, f3), 16.0, 0.98)
    l3w_t = frame(-7.05, -3.90, f3, 16.0)
    place("modern_coffee_table_01", l3w_t(), 106.0, 0.98)
    place("book_set_01", l3w_t(-0.18, 0.02, 0.39 * 0.98), 16.0, 0.88)
    place("ceramic_vase_02", l3w_t(0.24, -0.04, 0.39 * 0.98), 0.0, 0.82)
    place("modern_arm_chair_01", (-4.80, -3.65, f3), -70.0, 0.96)
    place("mid_century_lounge_chair", (-9.25, -3.95, f3), 68.0, 0.96)
    place("potted_plant_01", (-10.15, -4.95, f3), 32.0, 0.96)
    place("potted_plant_02", (-4.55, -0.25, f3), -40.0, 0.92)
    ceiling_pendant(-7.10, -3.35, f3, target_clear_m=2.38, scale=0.86)

    # =========================================================================
    # LEVEL 3 — SKY TERRACE SEATING (Z = 6.920 m, strictly clear of `l3_terrace_slide`!)
    # =========================================================================
    for xh, yh in [(8.85, -4.95), (-8.85, -9.65)]:
        tx, ty, yaw = terrace_pt_yaw(xh, yh, level=-1.30)
        tz = ray_surface_z(tx, ty, d3 + 0.55, 1.2)
        place("outdoor_bistro_set", (tx, ty, tz), yaw, 0.98)
        place("custom_lantern", (tx, ty, tz + 0.745 * 0.98), yaw, 0.96)
    for xh, yh, yaw in [(3.55, -5.55, 25.0), (11.15, -2.55, -55.0)]:
        px, py = brl.project_to_level(xh, yh, -1.30)
        tz = ray_surface_z(px, py, d3 + 0.55, 1.2)
        place("potted_plant_02", (px, py, tz), yaw, 0.92)

    # =========================================================================
    # LUSH EXOLUNE 3D GROUND FLORA IN ALL 10 CURVED RIBBON BALCONY PLANTERS (L2 + L3)
    # =========================================================================
    flora_cycle = [
        ("garden_fern_wood_arching",    0.66),
        ("garden_grass_meadow_upright", 0.78),
        ("garden_flower_wood_anemone",  0.68),
        ("calathea_a",                  0.82),
        ("garden_grass_wood_arching",   0.70),
        ("garden_flower_wood_violet",   0.70),
        ("fern_a",                      0.92),
        ("garden_sorrel_wood_round",    0.64),
    ]
    f_idx = 0
    for bed in planter_beds:
        for bi, (bx, by, bz) in enumerate(bed["points"]):
            # 4 lush full-scale flora clusters per curved planter trough (40 planter props -> ~171 total!)
            if bi == 2 and (len(bed["points"]) > 4):
                continue
            pid, sc = flora_cycle[f_idx % len(flora_cycle)]
            yaw = (f_idx * 53.0) % 360.0
            place(pid, (bx, by, bz - 0.015), yaw, sc)
            f_idx += 1

    # =========================================================================
    # Directional sky visibility, AO & warm interior lamp probes for CITYLIB1 instancing
    # =========================================================================
    lamps = [
        (Vector((-7.40, -3.50, brl.CEIL_1_Z - 0.36)), 5.4),
        (Vector(( 0.65, -0.60, brl.CEIL_1_Z - 0.34)), 5.6),
        (Vector(( 7.60,  0.20, brl.CEIL_1_Z - 0.36)), 5.4),
        (Vector(( 7.40,  4.80, brl.CEIL_1_Z - 0.38)), 4.8),
        (Vector((-7.20, -3.40, brl.CEIL_2_Z - 0.36)), 5.4),
        (Vector(( 0.70, -0.45, brl.CEIL_2_Z - 0.36)), 4.6),
        (Vector(( 7.40,  1.20, brl.CEIL_2_Z - 0.36)), 5.4),
        (Vector((-7.10, -3.35, brl.CEIL_3_Z - 0.36)), 5.2),
        (Vector((brl.CROWN_B_C[0], brl.CROWN_B_C[1], brl.WING_B_CLERESTORY_TOP_Z - 0.45)), 6.2),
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
            if dist < 12.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.22 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.26 * dist * dist)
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
    a.bank = a.bank.resolve()
    out_dir = (a.out or a.arch).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(a.arch / "master.blend"))
    shell = bpy.data.objects.get("Tripo_Carved_Shell")
    if shell is None:
        raise RuntimeError("Missing Tripo_Carved_Shell in master.blend")
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    src_json_p = a.arch / "source.json"
    src = json.loads(src_json_p.read_text(encoding="utf8")) if src_json_p.exists() else {}
    planter_beds = src.get("planter_beds") or []

    placements = build_prop_placements(shell_bvh, planter_beds)
    sources = {}
    for pid in sorted({item["prop"] for item in placements}):
        model = a.bank / pid
        source_file = model / "source.json"
        meta = json.loads(source_file.read_text(encoding="utf8"))
        digest = sha256_file(model / "master.glb")
        if meta["id"] != pid or digest != meta["master_sha256"]:
            raise ValueError(f"Prepared prop source mismatch: {pid}")
        sources[pid] = dict(master_sha256=digest, source_sha256=sha256_file(source_file))

    props_doc = {
        "models": sources,
        "schema": 1,
        "prop_bank": str(a.bank),
        "count": len(placements),
        "placements": placements,
    }
    props_path = out_dir / "props.json"
    props_path.write_text(json.dumps(props_doc, indent=2) + "\n", encoding="utf8")
    print(f"WROTE {props_path}: {len(placements)} AAA prop placements ({len(sources)} unique models)", flush=True)

    if src_json_p.exists():
        src["props"] = str(props_path)
        src["props_sha256"] = sha256_file(props_path)
        src.setdefault("tools", {})[Path(__file__).name] = sha256_file(Path(__file__))
        src_json_p.write_text(json.dumps(src, indent=2) + "\n", encoding="utf8")

    proto_cache = {}
    total_prop_tris = 0
    for idx, item in enumerate(placements):
        pid = item["prop"]
        if pid not in proto_cache:
            glb = a.bank / pid / "master.glb"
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
            pmeta_p = a.bank / pid / "source.json"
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

    print(f"ASSEMBLED {len(placements)} prop instances ({total_prop_tris} scene tris)", flush=True)
    if a.save_furnished:
        out_blend = out_dir / "maison.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
        print(f"SAVED FURNISHED BLEND -> {out_blend}", flush=True)


if __name__ == "__main__":
    main()
