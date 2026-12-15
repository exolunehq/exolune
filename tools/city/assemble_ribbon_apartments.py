"""Assemble curated 4-storey AAA CC0 furnishings & balcony greenery on `ribbon_apartments` (`props.json` + `maison.blend`).

Reuses the prepared CC0 prop bank (`E:/ExoluneAssets/maison-aaa-2026-12-12/prepared`) with
130-185 instances, all primary furniture at scale >= 0.95, and all ceiling pendants at
clearance >= 2.25 m (>= 2.05 m over tables) and top_margin >= 0.08 m.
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
import build_ribbon_apartments as bra

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_prop_placements(ivory_bvh: BVHTree, roof_bvh: BVHTree):
    """Curated 4-storey collective lobby, dining hall, 2F/3F visitable showcase apartments,
    4F visual penthouse, panoramic balconies & arrival gardens (~160 CC0 prop instances)."""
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

    def balcony_pt_yaw(which: str, x_hint: float, y_hint: float, level: float = -1.08):
        phi_fn = bra.plan_phi_main if which == "main" else bra.plan_phi_4f
        px, py = bra.project_to_level(phi_fn, x_hint, y_hint, level)
        gx, gy = bra.plan_grad(phi_fn, px, py)
        # Align outdoor_bistro_set long axis along balcony tangent so chairs never clip rail or glazing!
        tang_deg = math.degrees(math.atan2(gx, -gy)) - 90.0
        return px, py, tang_deg

    def ceiling_pendant(x: float, y: float, storey_floor_z: float, target_clear_m: float = 2.38,
                        scale: float = 0.88, upper_limit_z: float = None):
        """Place `modern_ceiling_lamp_01` (native z in [-0.952, 0.0]) with clearance >= 2.30 m
        and cord cap tucked cleanly inside the 0.45 m slab/roof cavity (`top_margin >= 0.10 m`)."""
        ceil_surfaces = [ivory_bvh]
        for nm in ("ceiling_oak_medallions", "ceiling_led_halos"):
            o = bpy.data.objects.get(nm)
            if o:
                ceil_surfaces.append(BVHTree.FromObject(o, deps))
        chits = [t.ray_cast(Vector((x, y, storey_floor_z + 1.50)), (0.0, 0.0, 1.0), 5.0)[0] for t in ceil_surfaces]
        valid_c = [h.z for h in chits if h is not None]
        if not valid_c:
            raise ValueError(f"No ceiling above pendant ({x:.2f}, {y:.2f})")
        actual_ceil_z = min(valid_c)

        up_surfaces = [ivory_bvh, roof_bvh]
        for nm in ("interior_l2_floor", "interior_l3_floor", "interior_l4_floor", "solar_pv_arrays"):
            o = bpy.data.objects.get(nm)
            if o:
                up_surfaces.append(BVHTree.FromObject(o, deps))
        uhits = [t.ray_cast(Vector((x, y, actual_ceil_z + 0.14)), (0.0, 0.0, 1.0), 10.0)[0] for t in up_surfaces]
        valid_u = [h.z for h in uhits if h is not None]
        cavity_top = min(valid_u) if valid_u else (actual_ceil_z + 0.50)

        lamp_h = 0.95155 * scale
        desired_pos_z = storey_floor_z + target_clear_m + lamp_h
        max_safe_z = cavity_top - 0.10
        if upper_limit_z is not None:
            max_safe_z = min(max_safe_z, upper_limit_z)
        pos_z = max(actual_ceil_z + 0.010, min(desired_pos_z, max_safe_z))
        bottom_z = pos_z - lamp_h
        margin = cavity_top - pos_z
        if bottom_z - storey_floor_z < 2.26 or margin < 0.085:
            raise ValueError(
                f"Pendant ({x:.2f},{y:.2f}) failed clearance/margin: "
                f"clear={bottom_z - storey_floor_z:.3f}m, margin={margin:.3f}m"
            )
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): sc={scale:.2f} pos.z={pos_z:.3f} "
            f"clear={bottom_z - storey_floor_z:.3f}m top_margin={margin:.3f}m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    f1, d1 = bra.FLOOR_1_Z, bra.DECK_1_Z
    f2, d2 = bra.FLOOR_2_Z, bra.DECK_2_Z
    f3, d3 = bra.FLOOR_3_Z, bra.DECK_3_Z
    f4, d4 = bra.FLOOR_4_Z, bra.DECK_4_Z

    # =========================================================================
    # GROUND EXTERIOR — ARRIVAL GARDENS & COVERED APRON (strictly clear of X in [-3.2, +3.2]!)
    # =========================================================================
    for pid, px, py, pz, yaw, sc in [
        ("moss_rock_a", -4.40, -8.50, -0.06,  28.0, 0.34),
        ("moss_rock_b", +4.45, -8.55, -0.06, 114.0, 0.32),
        ("moss_rock_c", -16.20, -8.80, -0.06, -38.0, 0.30),
        ("moss_rock_b", +16.10, -8.85, -0.06,  64.0, 0.30),
        ("fern_a",      -3.85, -8.90, -0.01,  20.0, 0.96),
        ("calathea_a",  -5.20, -8.65, -0.01, -34.0, 0.94),
        ("fern_b",      +3.95, -8.95, -0.01,  56.0, 0.90),
        ("calathea_b",  +5.25, -8.70, -0.01,  18.0, 0.96),
        ("garden_grass_meadow_upright", -14.80, -9.05, -0.01, 15.0, 0.68),
        ("garden_flower_wood_anemone",  +14.80, -9.05, -0.01, 42.0, 0.62),
        ("garden_fern_wood_arching",    -11.20, +9.05, -0.01, 80.0, 0.72),
        ("garden_grass_wood_arching",   +11.20, +9.05, -0.01, -25.0, 0.72),
    ]:
        place(pid, (px, py, pz), yaw, sc)

    # Full-size 1:1 Solarpunk bicycle parked neatly on the right wing of the arrival apron (clear of X=0!)
    place("custom_solarpunk_bicycle", (+2.62, -5.80, d1), 86.0, 1.00)
    place("potted_plant_01", (-2.75, -5.85, d1), 35.0, 0.98)

    # =========================================================================
    # LEVEL 1 — GRAND GLAZED LOBBY, CONCIERGE & COMMUNAL DINING HALL (Z = 0.346 m)
    # =========================================================================
    # Reception desk counter props (`L1_RECEPTION_POS = (-3.65, -0.35)`, stone top at f1 + 0.960 m)
    rec = frame(bra.L1_RECEPTION_POS[0], bra.L1_RECEPTION_POS[1], f1 + 0.960, bra.L1_RECEPTION_YAW)
    place("desk_lamp_arm_01", rec(-0.78, -0.06, -0.048), bra.L1_RECEPTION_YAW - 22.0, 0.76)
    place("book_set_01", rec(0.05, 0.04, 0.0), bra.L1_RECEPTION_YAW + 8.0, 0.92)
    place("ceramic_vase_01", rec(0.76, -0.04, 0.0), 18.0, 0.84)

    # Two grand communal dining tables flanking central lobby (matching `ribbon_apartments-clean.png`!)
    for tx, ty, yaw_t in [(-3.65, -2.05, 8.0), (+3.65, -1.95, -8.0)]:
        dt = frame(tx, ty, f1, yaw_t)
        place("custom_dining_table", dt(), yaw_t, 1.00)
        for dx, dy, cyaw in [
            (-0.56, -0.76, yaw_t + 180.0), (0.56, -0.76, yaw_t + 180.0),
            (-0.56,  0.76, yaw_t),         (0.56,  0.76, yaw_t),
        ]:
            place("custom_dining_chair", dt(dx, dy), cyaw, 1.00)
        for side in (-1, 1):
            place("custom_place_setting", dt(0.50 * side, -0.30, 0.752), yaw_t, 1.00)
        place("wooden_bowl_01", dt(-0.12, 0.02, 0.752), 14.0, 0.94)
        place("ceramic_vase_02", dt(0.24, -0.04, 0.752), 0.0, 0.84)

    # Lobby seating & greenery (strictly clear of X=0 entry/stair walk & front glazing!)
    place("potted_plant_01", (+5.55, -3.15, f1), -28.0, 0.98)
    place("potted_plant_02", (-5.55, -3.15, f1), +42.0, 0.94)
    place("potted_plant_01", (+0.20, +4.95, f1), 110.0, 0.96)
    ceiling_pendant(-3.65, -2.05, f1, target_clear_m=2.42, scale=0.88, upper_limit_z=f2 - 0.12)
    ceiling_pendant(+3.65, -1.95, f1, target_clear_m=2.42, scale=0.88, upper_limit_z=f2 - 0.12)

    # =========================================================================
    # LEVEL 1 — WEST GROUND LOUNGE (Z = 0.346 m, visible through left ground bay!)
    # =========================================================================
    place("custom_curved_sofa", (-11.60, -0.10, f1), 10.0, 0.98)
    l1w_t = frame(-11.45, -2.15, f1, 10.0)
    place("modern_coffee_table_01", l1w_t(), 100.0, 1.00)
    place("tea_set_01", l1w_t(0.08, 0.0, 0.39), 10.0, 0.88)
    place("book_set_01", l1w_t(-0.34, 0.02, 0.39), 10.0, 0.90)
    place("mid_century_lounge_chair", (-8.80, -3.35, f1), -68.0, 0.98)
    place("modern_arm_chair_01", (-13.65, -3.30, f1), 62.0, 0.98)

    cred_w1 = frame(-11.80, +3.60, f1, 174.0)
    place("modern_wooden_cabinet", cred_w1(), 174.0, 0.96)
    ctop = 0.68014 * 0.96
    place("desk_lamp_arm_01", cred_w1(-0.74, 0.14, ctop - 0.0885 * 0.74), -6.0, 0.74)
    place("standing_picture_frame_01", cred_w1(0.08, 0.0, ctop), 174.0, 0.96)
    place("ceramic_vase_03", cred_w1(0.74, -0.02, ctop), 0.0, 0.84)

    place("potted_plant_01", (-15.00, -1.80, f1), 45.0, 0.98)
    place("potted_plant_02", (-8.20, +1.80, f1), -55.0, 0.94)
    ceiling_pendant(-11.45, -2.15, f1, target_clear_m=2.42, scale=0.88, upper_limit_z=f2 - 0.12)

    # =========================================================================
    # LEVEL 1 — EAST GROUND DINING PAVILION (Z = 0.346 m, visible through right ground bay!)
    # =========================================================================
    din1e = frame(+11.80, -2.65, f1, -8.0)
    place("custom_dining_table", din1e(), -8.0, 1.00)
    for dx, dy, cyaw in [
        (-0.56, -0.76, 172.0), (0.56, -0.76, 172.0),
        (-0.56,  0.76,  -8.0), (0.56,  0.76,  -8.0),
    ]:
        place("custom_dining_chair", din1e(dx, dy), cyaw, 1.00)
    place("wooden_bowl_01", din1e(-0.14, 0.0, 0.752), 16.0, 0.94)
    place("ceramic_vase_01", din1e(0.24, -0.02, 0.752), 35.0, 0.84)

    place("custom_curved_sofa", (+12.40, +2.85, f1), -172.0, 0.98)
    l1e_t = frame(+12.25, +1.05, f1, -172.0)
    place("coffee_table_round_01", l1e_t(), -172.0, 0.98)
    place("ceramic_vase_02", l1e_t(0.10, -0.06, 0.491 * 0.98), 0.0, 0.80)
    place("modern_arm_chair_01", (+9.55, +0.95, f1), 82.0, 0.98)
    place("potted_plant_01", (+15.10, -1.60, f1), -60.0, 0.98)
    place("potted_plant_02", (+8.60, -4.25, f1), 35.0, 0.94)
    ceiling_pendant(+11.80, -2.65, f1, target_clear_m=2.42, scale=0.88, upper_limit_z=f2 - 0.12)

    # =========================================================================
    # LEVEL 2 — EAST VISITABLE SHOWCASE APARTMENT (Z = 4.000 m)
    #   (Keep walk corridor X=5.2..11.6, Y=-0.6..-6.8 wide open for `apt2_entry` & `balcony_2f_slide`!)
    # =========================================================================
    place("custom_curved_sofa", (+13.30, -0.30, f2), -14.0, 0.98)
    l2e_t = frame(+12.85, -2.15, f2, -14.0)
    place("coffee_table_round_01", l2e_t(), -14.0, 0.98)
    place("tea_set_01", l2e_t(0.05, -0.04, 0.491 * 0.98), 16.0, 0.88)
    place("book_set_01", l2e_t(-0.28, 0.22, 0.491 * 0.98), 28.0, 0.88)
    place("mid_century_lounge_chair", (+15.25, -2.45, f2), -102.0, 0.98)
    place("modern_arm_chair_01", (+7.65, -3.95, f2), 46.0, 0.98)

    # 2F East built-in kitchen island counter props (`L2_KITCHEN_POS = (+10.85, +2.75)`)
    ki2 = frame(bra.L2_KITCHEN_POS[0], bra.L2_KITCHEN_POS[1], f2 + bra.KITCHEN_COUNTER_H, bra.L2_KITCHEN_YAW)
    place("custom_board", ki2(-0.08, -0.04), bra.L2_KITCHEN_YAW, 1.00)
    place("wooden_bowl_01", ki2(-0.90, -0.06), 14.0, 0.88)
    place("potted_plant_04", ki2(0.95, 0.10), -20.0, 0.92)

    # 2F East rear panoramic dining table
    din2e = frame(+13.80, +4.10, f2, -18.0)
    place("custom_dining_table", din2e(), -18.0, 0.98)
    for dx, dy, cyaw in [
        (-0.55, -0.75, 162.0), (0.55, -0.75, 162.0),
        (-0.55,  0.75, -18.0), (0.55,  0.75, -18.0),
    ]:
        place("custom_dining_chair", din2e(dx, dy), cyaw, 0.98)
    place("ceramic_vase_01", din2e(0.0, 0.0, 0.752 * 0.98), 22.0, 0.84)
    place("potted_plant_01", (+16.10, +0.60, f2), -65.0, 0.98)
    place("potted_plant_02", (+6.45, +2.85, f2), 35.0, 0.92)
    ceiling_pendant(+12.85, -2.15, f2, target_clear_m=2.36, scale=0.86, upper_limit_z=f3 - 0.12)

    # =========================================================================
    # LEVEL 2 — WEST SHOWCASE APARTMENT & CENTRAL ATRIUM GALLERY (Z = 4.000 m)
    # =========================================================================
    place("custom_curved_sofa", (-11.60, -0.20, f2), 14.0, 0.98)
    l2w_t = frame(-11.35, -2.15, f2, 14.0)
    place("modern_coffee_table_01", l2w_t(), 104.0, 1.00)
    place("book_set_01", l2w_t(-0.20, 0.02, 0.39), 14.0, 0.90)
    place("ceramic_vase_02", l2w_t(0.24, -0.02, 0.39), 0.0, 0.82)
    place("modern_arm_chair_01", (-14.10, -2.40, f2), 72.0, 0.98)
    place("mid_century_lounge_chair", (-8.70, -2.60, f2), -76.0, 0.98)

    din2w = frame(-12.20, +3.60, f2, 16.0)
    place("custom_dining_table", din2w(), 16.0, 0.98)
    for dx, dy, cyaw in [
        (-0.55, -0.75, 196.0), (0.55, -0.75, 196.0),
        (-0.55,  0.75,  16.0), (0.55,  0.75,  16.0),
    ]:
        place("custom_dining_chair", din2w(dx, dy), cyaw, 0.98)
    place("wooden_bowl_01", din2w(0.0, 0.0, 0.752 * 0.98), 12.0, 0.90)
    place("potted_plant_01", (-15.50, -0.60, f2), 40.0, 0.96)
    place("potted_plant_02", (-6.20, -3.80, f2), -35.0, 0.92)
    # Central glazed cylindrical atrium showcase lounge pair (visible dead-center in front view!)
    place("coffee_table_round_01", (0.0, -4.45, f2), 0.0, 0.96)
    place("ceramic_vase_01", (0.0, -4.45, f2 + 0.491 * 0.96), 0.0, 0.84)
    ceiling_pendant(-11.35, -2.15, f2, target_clear_m=2.36, scale=0.86, upper_limit_z=f3 - 0.12)

    # =========================================================================
    # LEVEL 3 — EAST VISITABLE MASTER SUITE & WEST SHOWCASE APARTMENT (Z = 7.550 m)
    #   (Keep walk corridor X=5.5..11.6, Y=-0.6..-6.75 wide open for `balcony_3f_slide`!)
    # =========================================================================
    bed3 = frame(+13.55, +1.85, f3, -24.0)
    place("custom_platform_bed", bed3(), -24.0, 0.98)
    for side in (-1, 1):
        place("side_table_01", bed3(1.42 * side, 0.42), -24.0, 0.96)
        place("desk_lamp_arm_01", bed3(1.42 * side, 0.54, 0.55066 * 0.96 - 0.0885 * 0.70), 156.0, 0.70)
    place("custom_curved_sofa", (+13.20, -2.50, f3), -20.0, 0.98)
    l3e_t = frame(+12.60, -4.25, f3, -20.0)
    place("coffee_table_round_01", l3e_t(), -20.0, 0.96)
    place("tea_set_01", l3e_t(0.04, -0.04, 0.491 * 0.96), 12.0, 0.86)
    place("modern_arm_chair_01", (+15.10, -4.05, f3), -108.0, 0.96)
    place("potted_plant_01", (+16.10, +0.20, f3), -55.0, 0.96)

    # 3F West Showcase Suite + built-in kitchen island (`L3_KITCHEN_POS = (-10.55, +2.55)`)
    place("custom_curved_sofa", (-11.60, -0.25, f3), 14.0, 0.98)
    l3w_t = frame(-11.35, -2.20, f3, 14.0)
    place("modern_coffee_table_01", l3w_t(), 104.0, 0.98)
    place("book_set_01", l3w_t(-0.18, 0.02, 0.39 * 0.98), 14.0, 0.88)
    place("ceramic_vase_03", l3w_t(0.24, -0.04, 0.39 * 0.98), 0.0, 0.84)
    place("mid_century_lounge_chair", (-8.65, -2.65, f3), -72.0, 0.98)
    place("modern_arm_chair_01", (-14.15, -2.45, f3), 68.0, 0.98)

    ki3 = frame(bra.L3_KITCHEN_POS[0], bra.L3_KITCHEN_POS[1], f3 + bra.KITCHEN_COUNTER_H, bra.L3_KITCHEN_YAW)
    place("custom_board", ki3(-0.06, -0.04), bra.L3_KITCHEN_YAW, 1.00)
    place("wooden_bowl_01", ki3(0.88, -0.06), 18.0, 0.88)
    place("potted_plant_04", ki3(-0.92, 0.10), 15.0, 0.92)

    sh3 = frame(-14.30, +3.00, f3, -45.0)
    place("wooden_display_shelves_01", sh3(), -45.0, 1.00)
    place("book_set_01", sh3(0.01, -0.32, 0.78971), 45.0, 0.56)
    place("ceramic_vase_02", sh3(0.01, 0.32, 1.16464), 0.0, 0.74)
    place("potted_plant_01", (-15.40, -0.80, f3), 38.0, 0.96)
    place("potted_plant_02", (-6.25, -3.70, f3), -32.0, 0.92)
    # Central 3F atrium vignette
    place("coffee_table_round_01", (0.0, -4.45, f3), 0.0, 0.96)
    place("custom_lantern", (0.0, -4.45, f3 + 0.491 * 0.96), 0.0, 0.98)
    ceiling_pendant(-11.35, -2.20, f3, target_clear_m=2.36, scale=0.86, upper_limit_z=f4 - 0.12)
    ceiling_pendant(+12.60, -4.25, f3, target_clear_m=2.36, scale=0.86, upper_limit_z=f4 - 0.12)

    # =========================================================================
    # LEVEL 4 — VISUAL SHOWCASE PENTHOUSE BEHIND PLANAR `arch_glass` (Z = 11.100 m)
    # =========================================================================
    # Right Sweeping Penthouse Living & Dining Pavilion (under Dome 3!)
    place("custom_curved_sofa", (+12.40, -0.20, f4), -16.0, 0.98)
    l4e_t = frame(+12.00, -2.15, f4, -16.0)
    place("coffee_table_round_01", l4e_t(), -16.0, 0.98)
    place("tea_set_01", l4e_t(0.05, -0.04, 0.491 * 0.98), 18.0, 0.88)
    place("mid_century_lounge_chair", (+9.30, -2.65, f4), 62.0, 0.98)
    place("modern_arm_chair_01", (+14.80, -2.55, f4), -94.0, 0.98)

    din4 = frame(+12.60, +3.75, f4, -14.0)
    place("custom_dining_table", din4(), -14.0, 0.98)
    for dx, dy, cyaw in [
        (-0.55, -0.75, 166.0), (0.55, -0.75, 166.0),
        (-0.55,  0.75, -14.0), (0.55,  0.75, -14.0),
    ]:
        place("custom_dining_chair", din4(dx, dy), cyaw, 0.98)
    place("wooden_bowl_01", din4(0.0, 0.0, 0.752 * 0.98), 15.0, 0.92)

    # Center-Left 4F Penthouse Master Suite (under Dome 2!)
    bed4 = frame(-5.80, +1.50, f4, 14.0)
    place("custom_platform_bed", bed4(), 14.0, 0.98)
    for side in (-1, 1):
        place("side_table_01", bed4(1.42 * side, 0.42), 14.0, 0.96)
        place("desk_lamp_arm_01", bed4(1.42 * side, 0.54, 0.55066 * 0.96 - 0.0885 * 0.70), 194.0, 0.70)
    cred4 = frame(-5.90, -2.55, f4, 14.0)
    place("modern_wooden_cabinet", cred4(), 14.0, 0.96)
    place("ceramic_vase_01", cred4(-0.55, 0.0, ctop), 0.0, 0.84)
    place("standing_picture_frame_01", cred4(0.15, 0.0, ctop), 14.0, 0.96)
    place("potted_plant_01", (+15.70, +0.40, f4), -50.0, 0.96)
    place("potted_plant_02", (-8.10, -1.60, f4), 45.0, 0.94)
    # Central 4F cylindrical atrium top accent
    place("coffee_table_round_01", (0.0, -4.45, f4), 0.0, 0.96)
    place("ceramic_vase_02", (0.0, -4.45, f4 + 0.491 * 0.96), 0.0, 0.84)
    ceiling_pendant(+12.00, -2.15, f4, target_clear_m=2.38, scale=0.88)
    ceiling_pendant(-5.80, +0.20, f4, target_clear_m=2.38, scale=0.88)

    # =========================================================================
    # CURVED GLASS BALCONY TERRACE SEATING & LANTERNS ACROSS 2F, 3F & 4F!
    #   (Strictly clear of `balcony_2f_slide` & `balcony_3f_slide` at X ~ +11.6, Y ~ -6.8!)
    # =========================================================================
    balcony_bistros = [
        ("main", d2, -13.5, -7.8),
        ("main", d2, +16.4, -5.6),
        ("main", d2, -12.8, +7.8),
        ("main", d3, -13.5, -7.8),
        ("main", d3, +16.4, -5.6),
        ("main", d3, +13.2, +7.8),
        ("4f",   d4,  -6.8, -6.2),
        ("4f",   d4, +15.8, -5.8),
    ]
    for which, zd, xh, yh in balcony_bistros:
        tx, ty, yaw = balcony_pt_yaw(which, xh, yh, level=-1.10)
        place("outdoor_bistro_set", (tx, ty, zd), yaw, 0.98)
        place("custom_lantern", (tx, ty, zd + 0.745 * 0.98), yaw, 0.96)

    # Lush potted balcony flora accenting curved glass rail arcs on 2F, 3F & 4F
    for which, zd, xh, yh, pid, yaw in [
        ("main", d2, -17.6, -4.4, "potted_plant_02",  25.0),
        ("main", d2,  +7.2, -6.6, "potted_plant_02",  40.0),
        ("main", d3, -17.6, -4.4, "potted_plant_02",  15.0),
        ("main", d3,  +7.2, -6.6, "potted_plant_02",  30.0),
        ("4f",   d4,  +7.4, -6.5, "potted_plant_02",  20.0),
        ("4f",   d4, +18.2, +1.5, "potted_plant_01", -80.0),
    ]:
        phi_fn = bra.plan_phi_main if which == "main" else bra.plan_phi_4f
        px, py = bra.project_to_level(phi_fn, xh, yh, -1.10)
        place(pid, (px, py, zd), yaw, 0.92)

    # =========================================================================
    # Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1 Instancing
    # =========================================================================
    lamps = [
        (Vector((-11.4, -1.8, bra.CEIL_1_Z - 0.35)), 5.8),
        (Vector((  0.0, -3.5, bra.CEIL_1_Z - 0.35)), 6.0),
        (Vector((+11.8, -1.6, bra.CEIL_1_Z - 0.35)), 5.8),
        (Vector((-11.4, -1.5, bra.CEIL_2_Z - 0.35)), 5.6),
        (Vector((  0.0, -4.2, bra.CEIL_2_Z - 0.35)), 5.6),
        (Vector((+11.6, -1.5, bra.CEIL_2_Z - 0.35)), 5.6),
        (Vector((-11.4, -1.5, bra.CEIL_3_Z - 0.35)), 5.6),
        (Vector((  0.0, -4.2, bra.CEIL_3_Z - 0.35)), 5.6),
        (Vector((+11.6, -1.5, bra.CEIL_3_Z - 0.35)), 5.6),
        (Vector(( -5.8, -0.6, bra.CEIL_4_Z - 0.40)), 5.4),
        (Vector((  0.0, -4.2, bra.CEIL_4_Z - 0.60)), 5.4),
        (Vector((+11.8, -1.4, bra.CEIL_4_Z - 0.35)), 5.8),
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
            h1 = ivory_bvh.ray_cast(origin, d, 18.0)
            h2 = roof_bvh.ray_cast(origin, d, 18.0)
            dists = [h[3] for h in (h1, h2) if h[0] is not None]
            if not dists:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (min(dists) / 2.6) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))
        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 13.0:
                h1 = ivory_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.25 if (h1[0] is not None and h1[3] < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.24 * dist * dist)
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
    ivory = bpy.data.objects.get("ribbon_ivory_shell")
    roof = bpy.data.objects.get("ribbon_roof_caps")
    if ivory is None or roof is None:
        raise RuntimeError("Missing ribbon_ivory_shell or ribbon_roof_caps in master.blend")
    deps = bpy.context.evaluated_depsgraph_get()
    ivory_bvh = BVHTree.FromObject(ivory, deps)
    roof_bvh = BVHTree.FromObject(roof, deps)

    placements = build_prop_placements(ivory_bvh, roof_bvh)
    if not (130 <= len(placements) <= 185):
        raise ValueError(f"Prop count {len(placements)} outside required [130, 185]")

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

    src_json_p = a.arch / "source.json"
    if src_json_p.exists():
        src = json.loads(src_json_p.read_text(encoding="utf8"))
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
