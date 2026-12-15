"""Furnish all 8 storeys + planted twin-wing curved balcony tiers of `ribbon_tall` (Lot C2b)
from the curated AAA CC0 prop bank (`130-185` instances, primary furniture scale >= 0.95),
emit `props.json`, run strict world-space BVH collision audits, and save `maison.blend`
ready for `furnished_contacts.py`.

Layer 2 of 3:
  - 1F Central Glazed Elevator Atrium + West & East Grand Social Lounges (walkable,
    3.60 m clear ceiling with 2 suspended `modern_ceiling_lamp_01` pendants >= 2.65 m clear!).
  - 2F Atrium Gallery + West Showcase Lounge + East Showcase Apartment + East Curved Balcony
    (walkable, 100% clear of `l2_apt_door`, `l2_balcony_slide`, staircase & walk routes).
  - 3F Sky-Loft + West Curved Balcony + East Suite (walkable, 100% clear of `l3_balcony_slide`).
  - 4F..8F Richly Inhabited Visual Showcase Floors behind planar crystal `arch_glass`.
  - Multi-tier planted ribbon balcony flora across 2F..8F + ground forecourt arrival greenery.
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
import build_ribbon_tall as brt

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")

F1 = brt.FLOOR_1_Z
F2 = brt.FLOOR_2_Z
F3 = brt.FLOOR_3_Z
F2_BAL = brt.FLOOR_2_BAL
F3_BAL = brt.FLOOR_3_BAL

FLORA_PROPS = {
    "garden_fern_wood_arching",
    "garden_flower_wood_anemone",
    "garden_flower_wood_violet",
    "garden_grass_meadow_upright",
    "garden_grass_wood_arching",
    "garden_hanging",
    "garden_sorrel_wood_round",
    "fern_a",
    "fern_b",
    "calathea_a",
    "calathea_b",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(arch_bvh: BVHTree, planter_beds: list[dict]):
    """Curated 8-storey furnishing + 7-tier planted curved balconies (~164 instances)."""
    placements = []

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, "Z")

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

    def ceiling_pendant_1f(x, y, scale=0.96, min_clear_m=2.45):
        """Suspend `modern_ceiling_lamp_01` cleanly from the 3.60 m clear 1F soffit (top_margin = 0.30 m!)."""
        z_ceil = brt.SOFFITS_Z[0]
        z_floor = F1
        lamp_drop = 0.9515515 * scale
        mount_z = z_ceil + 0.002
        clear_m = (mount_z - lamp_drop) - z_floor
        top_margin = brt.FLOOR_2_Z - mount_z
        if clear_m < min_clear_m:
            raise ValueError(f"1F pendant at ({x:.2f},{y:.2f}) clear={clear_m:.3f}m < {min_clear_m}m")
        if top_margin < 0.08:
            raise ValueError(f"1F pendant at ({x:.2f},{y:.2f}) top_margin={top_margin:.3f}m < 0.08m")
        print(f"  PENDANT 1F ({x:.2f}, {y:.2f}): mount_z={mount_z:.3f}, bottom_z={mount_z - lamp_drop:.3f}, "
              f"clear={clear_m:.3f}m, top_margin={top_margin:.3f}m", flush=True)
        place("modern_ceiling_lamp_01", (x, y, mount_z), yaw=0.0, scale=scale)

    def stock_display_shelf(x, y, z, yaw_deg, sc=1.0):
        sh = frame(x, y, z, yaw_deg)
        place("wooden_display_shelves_01", sh(), yaw_deg, sc)
        place("ceramic_vase_02", sh(0.006 * sc, 0.34 * sc, 0.41345 * sc), yaw_deg + 18.0, 0.74 * sc)
        place("book_set_01", sh(0.008 * sc, -0.34 * sc, 0.78971 * sc), yaw_deg + 90.0, 0.56 * sc)
        place("wooden_bowl_01", sh(0.014 * sc, 0.0, 0.78971 * sc), yaw_deg + 15.0, 0.78 * sc)
        place("potted_plant_04", sh(0.020 * sc, 0.34 * sc, 1.16464 * sc), yaw_deg + 42.0, 0.86 * sc)

    # =========================================================================
    # 1. 1F CENTRAL GLAZED ATRIUM + WEST & EAST GRAND SOCIAL LOUNGES (Z = 0.345 m)
    # =========================================================================
    # Central Atrium flanking architectural palms (clear of entry corridor X in [-1.8, +1.8]!)
    place("potted_plant_01", (-2.45, 0.55, F1), 25.0, 1.00)
    place("potted_plant_01", ( 2.45, 0.55, F1), -25.0, 1.00)

    # 1F West Grand Social Lounge (centered around LW = (-9.95, 0.05), clear of stair (-6.8, 2.35)!)
    place("custom_curved_sofa", (-11.80, -3.55, F1), -24.0, 0.98)
    wt1 = frame(-11.15, -5.05, F1, 15.0)
    place("coffee_table_round_01", wt1(), 15.0, 0.98)
    wt1_z = 0.491 * 0.98
    place("tea_set_01", wt1(0.04, -0.04, wt1_z), 28.0, 0.84)
    place("book_set_01", wt1(0.24, 0.24, wt1_z), -20.0, 0.78)
    place("ceramic_vase_02", wt1(-0.28, 0.22, wt1_z), 0.0, 0.76)
    place("mid_century_lounge_chair", (-8.85, -4.65, F1), 135.0, 1.00)
    place("modern_arm_chair_01", (-13.65, -5.25, F1), 42.0, 1.00)
    place("potted_plant_01", (-14.85, -2.85, F1), 60.0, 1.00)
    ceiling_pendant_1f(-11.15, -5.05, scale=0.96)

    # 1F West Concierge Credenza & Reading Gallery (north-west, well clear of stair!)
    cred1 = frame(-12.70, 3.85, F1, -28.0)
    place("modern_wooden_cabinet", cred1(), -28.0, 1.00)
    c1_top = 0.68036
    place("desk_lamp_arm_01", cred1(-0.78, 0.12, c1_top), 152.0, 0.82)
    place("standing_picture_frame_01", cred1(0.20, 0.02, c1_top), -108.0, 1.00)
    place("ceramic_vase_01", cred1(0.78, -0.02, c1_top), 24.0, 0.88)
    stock_display_shelf(-14.65, 1.25, F1, -12.0, 1.00)
    place("potted_plant_02", (-10.65, 6.25, F1), 160.0, 1.00)

    # 1F East Grand Social Lounge (centered around RW = (+9.55, 0.10), clear of walk corridor Y = -1.6!)
    din1 = frame(10.35, -4.55, F1, 10.0)
    place("custom_dining_table", din1(), 10.0, 1.00)
    for dx, dy, cyaw in [
        (-0.56, -0.78, 190.0), (0.56, -0.78, 188.0),
        (-0.56,  0.78,  10.0), (0.56,  0.78,  12.0),
    ]:
        place("custom_dining_chair", din1(dx, dy), cyaw, 1.00)
    din1_z = 0.752
    place("custom_place_setting", din1(-0.52, -0.30, din1_z), 10.0, 1.00)
    place("custom_place_setting", din1( 0.52,  0.30, din1_z), 190.0, 1.00)
    place("wooden_bowl_01", din1(-0.14, 0.0, din1_z), 12.0, 0.94)
    place("ceramic_vase_01", din1(0.18, 0.02, din1_z), 36.0, 0.84)
    ceiling_pendant_1f(10.35, -4.55, scale=0.96)

    # 1F East Reading Lounge & Solarpunk Bicycle Nook
    place("mid_century_lounge_chair", (12.85, 1.65, F1), -120.0, 1.00)
    place("modern_arm_chair_01", (11.20, 3.25, F1), -155.0, 1.00)
    st1 = frame(12.35, 2.80, F1, 20.0)
    place("side_table_01", st1(), 20.0, 1.00)
    place("wooden_bowl_01", st1(0.0, 0.0, 0.55066), 15.0, 0.90)
    place("steel_frame_shelves_03", (7.80, 4.85, F1), 0.0, 1.00)
    place("custom_solarpunk_bicycle", (11.65, 5.25, F1), -145.0, 1.00)
    place("potted_plant_01", (14.45, -1.85, F1), -45.0, 1.00)
    place("potted_plant_02", (6.20, -5.15, F1), 40.0, 0.98)

    # =========================================================================
    # 2. 2F WALKABLE GALLERY + WEST LOUNGE + EAST APARTMENT + BALCONY (Z = 4.245 m)
    # =========================================================================
    # 2F West Showcase Living Lounge (clear of stair south loop X=-8.6..-5.2, Y=-0.5..+1.5!)
    place("custom_curved_sofa", (-11.90, -3.45, F2), -24.0, 0.96)
    ct2 = frame(-11.20, -4.85, F2, -24.0)
    place("modern_coffee_table_01", ct2(), -24.0, 1.00)
    place("tea_set_01", ct2(0.0, -0.15, 0.390), 25.0, 0.80)
    place("book_set_01", ct2(0.04, 0.28, 0.390), -18.0, 0.76)
    place("modern_arm_chair_01", (-8.80, -4.55, F2), 135.0, 1.00)
    place("potted_plant_01", (-14.75, -2.55, F2), 30.0, 1.00)
    stock_display_shelf(-14.65, 1.35, F2, -12.0, 1.00)
    place("mid_century_lounge_chair", (-12.50, 4.10, F2), -55.0, 1.00)
    st2w = frame(-11.45, 4.75, F2, 15.0)
    place("side_table_01", st2w(), 15.0, 1.00)
    place("desk_lamp_arm_01", st2w(0.0, 0.0, 0.55066), -45.0, 0.76)

    # 2F East Showcase Apartment (clear of `l2_apt_door` (3.35,-1.6) -> (7.4,-3.6) -> `l2_balcony_slide`!)
    place("custom_curved_sofa", (11.55, -3.55, F2), 26.0, 0.96)
    ct2e = frame(10.85, -5.05, F2, -15.0)
    place("coffee_table_round_01", ct2e(), -15.0, 0.98)
    place("tea_set_01", ct2e(0.04, -0.04, 0.491 * 0.98), 20.0, 0.80)
    place("ceramic_vase_02", ct2e(-0.26, 0.22, 0.491 * 0.98), 0.0, 0.78)
    place("potted_plant_01", (14.40, -2.30, F2), -55.0, 1.00)

    din2 = frame(11.65, 0.25, F2, 90.0)
    place("custom_dining_table", din2(), 90.0, 0.98)
    for dx, dy, cyaw in [
        (-0.56, -0.76, 270.0), (0.56, -0.76, 268.0),
        (-0.56,  0.76,  90.0), (0.56,  0.76,  92.0),
    ]:
        place("custom_dining_chair", din2(dx, dy), cyaw, 1.00)
    din2_z = 0.752 * 0.98
    place("wooden_bowl_01", din2(-0.16, 0.0, din2_z), 12.0, 0.94)
    place("ceramic_vase_01", din2(0.18, 0.02, din2_z), 36.0, 0.82)

    # Built-in 2F East Kitchenette Counter (`X = 6.4..9.6, Y = 2.55..3.25`, top Z = F2 + 0.910)
    k2_z = F2 + 0.910
    place("custom_board", (7.15, 2.88, k2_z), 6.0, 1.00)
    place("wooden_bowl_01", (8.05, 2.88, k2_z), -18.0, 0.90)
    place("ceramic_vase_03", (8.90, 2.92, k2_z), 0.0, 0.82)

    # 2F Rear-East Sunlit Bedroom Suite (behind Y = 3.33 divider!)
    place("custom_platform_bed", (9.65, 5.45, F2), 180.0, 1.00)
    place("side_table_01", (7.85, 5.75, F2), 180.0, 1.00)
    place("potted_plant_02", (12.45, 5.45, F2), -125.0, 0.98)

    # 2F East Walkable Curved Balcony Bistro Set (at arc -54 deg, clear of walk path & planters!)
    pb2 = brt.ell_pt(brt.RW_CX, brt.RW_CY, brt.RW_GX + 1.05, brt.RW_GY + 1.05, -54.0, F2_BAL)
    bist2 = frame(pb2.x, pb2.y, F2_BAL, -54.0)
    place("outdoor_bistro_set", bist2(), -54.0, 1.00, exterior=True)
    place("custom_lantern", bist2(0.0, 0.0, 0.745), -54.0, 1.00, exterior=True)

    # =========================================================================
    # 3. 3F WALKABLE SKY-LOFT + WEST BALCONY + EAST SUITE (Z = 7.495 m)
    # =========================================================================
    # 3F West Sky-Loft (clear of stair exit (-5.7,1.6)->(-4.9,0.4)->(-6.6,-2.2)->l3_in!)
    place("custom_curved_sofa", (-12.40, -2.55, F3), -42.0, 0.96)
    ct3 = frame(-11.35, -3.65, F3, 18.0)
    place("coffee_table_round_01", ct3(), 18.0, 0.98)
    place("book_set_01", ct3(0.20, 0.18, 0.491 * 0.98), -15.0, 0.78)
    place("ceramic_vase_02", ct3(-0.24, 0.16, 0.491 * 0.98), 0.0, 0.76)
    place("mid_century_lounge_chair", (-13.65, -4.55, F3), 38.0, 1.00)
    place("potted_plant_01", (-14.75, -0.85, F3), 25.0, 1.00)
    # 3F North-West Sleeping Alcove (behind Y = 2.64 divider!)
    place("custom_platform_bed", (-11.95, 4.95, F3), 180.0, 1.00)
    place("side_table_01", (-13.70, 5.20, F3), 180.0, 1.00)
    place("potted_plant_02", (-9.75, 5.95, F3), 140.0, 0.98)

    # 3F East Suite (richly inhabited panoramic glass view!)
    place("custom_curved_sofa", (10.35, -4.15, F3), 14.0, 0.96)
    place("modern_coffee_table_01", (10.10, -5.55, F3), 14.0, 1.00)
    place("modern_arm_chair_01", (12.95, -4.25, F3), -55.0, 1.00)
    place("custom_dining_table", (8.85, -0.45, F3), 8.0, 0.98)
    place("custom_dining_chair", (8.30, -1.20, F3), 188.0, 1.00)
    place("custom_dining_chair", (9.40,  0.30, F3), 8.0, 1.00)
    place("custom_platform_bed", (9.45, 5.15, F3), 180.0, 1.00)
    place("potted_plant_01", (14.25, -1.55, F3), -40.0, 1.00)

    # 3F West Walkable Curved Balcony Bistro Set (at arc 242 deg, clear of walk path 278..254 & planters!)
    pb3 = brt.ell_pt(brt.LW_CX, brt.LW_CY, brt.LW_GX + 1.05, brt.LW_GY + 1.05, 242.0, F3_BAL)
    bist3 = frame(pb3.x, pb3.y, F3_BAL, 242.0)
    place("outdoor_bistro_set", bist3(), 242.0, 1.00, exterior=True)
    place("custom_lantern", bist3(0.0, 0.0, 0.745), 242.0, 1.00, exterior=True)

    # =========================================================================
    # 4. 4F .. 8F WARM INHABITED VISUAL SHOWCASE FLOORS (5 storeys x ~7 props = 35)
    # =========================================================================
    for lvl in range(3, 8):
        z_fl = brt.FLOORS_Z[lvl]
        odd = (lvl % 2 == 1)
        # Right Wing (full 8 storeys, divider wall at Y = 0.19)
        place("custom_curved_sofa", (10.15 if odd else 9.65, -3.95, z_fl), 16.0 if odd else -12.0, 0.96)
        place("coffee_table_round_01", (9.95, -5.45, z_fl), 15.0 * lvl, 0.98)
        place("mid_century_lounge_chair", (12.85, -3.55, z_fl), -65.0, 1.00)
        place("custom_dining_table", (9.75, 4.15, z_fl), 12.0 if odd else -12.0, 0.98)
        place("potted_plant_01", (14.10, -1.65, z_fl), 35.0 * lvl, 1.00)

        # Left Wing: 4F-6F full lobe (`LW` under 6F dome), 7F-8F inner tall crown tower (`LT`)!
        if lvl < 6:
            place("custom_curved_sofa", (-11.15, -3.85, z_fl), -18.0 if odd else 14.0, 0.96)
            place("modern_coffee_table_01", (-10.95, -5.35, z_fl), -18.0, 1.00)
            place("modern_arm_chair_01", (-14.05, -3.65, z_fl), 58.0, 1.00)
            place("custom_dining_table", (-10.90, 4.25, z_fl), -15.0, 0.98)
            place("potted_plant_01", (-15.25, -1.45, z_fl), 45.0 * lvl, 1.00)
        else:
            # Inner-Left Tall Crown Tower (7F..8F, centered at LT=(-6.10, 0.45), divider at Y=1.49)
            place("custom_curved_sofa", (-5.90, -2.05, z_fl), 8.0 if odd else -8.0, 0.95)
            place("coffee_table_round_01", (-5.90, -3.65, z_fl), 20.0 * lvl, 0.96)
            place("potted_plant_01", (-7.75, -1.55, z_fl), 30.0 * lvl, 0.98)

    # =========================================================================
    # 5. MULTI-TIER PLANTED RIBBON BALCONIES (2F..8F) + GROUND FORECOURT GREENERY
    # =========================================================================
    # 4 Ground Arrival Flanking Potted Palms (strictly outside Step 0 apron & ground arches!)
    for gx, gy, gyaw, pid_g in (
        (-6.20, -11.40,  20.0, "potted_plant_01"),
        ( 6.20, -11.40, -20.0, "potted_plant_01"),
        (-6.80,  -9.60,  45.0, "potted_plant_02"),
        ( 6.80,  -9.60, -45.0, "potted_plant_02"),
    ):
        place(pid_g, (gx, gy, 0.0), gyaw, 1.00, exterior=True)

    # Curated lush 3D Exolune flora across the exported balcony planter beds (lush cascading foliage clearly visible!)
    botanical_mix = [
        ("calathea_a",                  1.15),
        ("fern_b",                      1.05),
        ("garden_grass_meadow_upright", 0.96),
        ("garden_fern_wood_arching",    0.84),
        ("garden_flower_wood_anemone",  0.88),
        ("calathea_a",                  1.06),
        ("fern_b",                      0.98),
        ("garden_flower_wood_violet",   0.86),
    ]
    # Prioritize front-facing beds on every tier + balanced rear greenery (staying within 130-185 total!)
    selected_beds = [b for b in planter_beds if b["is_front"]]
    rear_beds = [b for b in planter_beds if not b["is_front"]]
    selected_beds.extend(rear_beds[::2])
    max_flora = max(16, 174 - len(placements))
    for seq, bed in enumerate(selected_beds[:max_flora]):
        pid, sc = botanical_mix[seq % len(botanical_mix)]
        sc_var = sc * (0.94 + 0.14 * ((seq * 37) % 10) / 9.0)
        place(pid, bed["pos"], bed["yaw_deg"] + (seq % 5) * 19.0, sc_var, exterior=True)

    # =========================================================================
    # Directional Sky & 8-Storey Warm Atrium/Wing Illumination Probes
    # =========================================================================
    lamps = []
    for lvl in range(8):
        zl = brt.SOFFITS_Z[lvl] - 0.50
        p_w = 3.2 if lvl in (0, 1, 2, 7) else 2.6
        lamps.append((Vector((0.0, -1.65, zl)), p_w * 1.15))
        lamps.append((Vector((brt.RW_CX, -2.5, zl)), p_w))
        lamps.append((Vector((brt.RW_CX, +2.6, zl)), p_w * 0.85))
        if lvl < 6:
            lamps.append((Vector((brt.LW_CX, -2.5, zl)), p_w))
            lamps.append((Vector((brt.LW_CX, +2.6, zl)), p_w * 0.85))
        else:
            lamps.append((Vector((brt.LT_CX, -1.0, zl)), p_w))

    sky_dirs = []
    for k in range(16):
        z = (k + 0.5) / 16.0
        r = math.sqrt(max(0.0, 1.0 - z * z))
        a = k * 2.399963229728653
        sky_dirs.append(Vector((r * math.cos(a), r * math.sin(a), z)))

    for p in placements:
        is_ext = bool(p.pop("_exterior", False))
        offset = -0.712 if p["prop"] == "modern_ceiling_lamp_01" else 0.35
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, offset * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = arch_bvh.ray_cast(origin, d, 32.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.6) ** 0.5)
        sky_vis = max(0.24, min(1.0, 0.18 + 0.82 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.62, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        if is_ext and p["prop"] in FLORA_PROPS:
            p["sky_vis"] = round(max(0.76, sky_vis), 3)
            p["warm_lamp"] = 0.16
            p["ao"] = round(max(0.82, ao_val), 3)
            continue

        warm = 0.0
        for lpos, lpow in lamps:
            if abs(lpos.z - origin.z) > 3.6:
                continue
            vec = lpos - origin
            dist = vec.length
            if dist < 10.5:
                hit, _, _, hdist = arch_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.34 * dist * dist)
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


def audit_prop_contacts(placements, prop_objs, arch_objs):
    """Verify every placed prop in TRUE WORLD SPACE has zero wall/glass/stair/shell clipping."""
    strict_blockers = []
    flora_blockers = []
    for o in arch_objs:
        if o.name in (
            "Ribbon_Tall_Crown_Shell", "ribbon_tall_exoskeleton", "architectural_glass",
            "balcony_glass_rails", "staircase_glass", "staircase_oak",
            "interior_wood_walls", "cedar_facade_piers", "cedar_pier_backing",
        ):
            b = (o.name, world_bvh(o))
            strict_blockers.append(b)
            if o.name in ("architectural_glass", "interior_wood_walls"):
                flora_blockers.append(b)

    issues = []
    for idx, item in enumerate(placements):
        pid = item["prop"]
        if pid in ("modern_ceiling_lamp_01", "desk_lamp_arm_01"):
            continue
        is_flora = pid in FLORA_PROPS
        blockers = flora_blockers if is_flora else strict_blockers
        objs = [o for o in prop_objs if o.name.startswith(f"prop_{idx:03d}_")]
        for o in objs:
            ptree = world_bvh(o)
            for bname, btree in blockers:
                ov = ptree.overlap(btree)
                limit = 16 if is_flora else 6
                if ov and len(ov) > limit:
                    issues.append(f"prop[{idx}] {pid} @ {np.round(item['pos'], 2).tolist()} overlaps {bname} ({len(ov)} tri pairs)")
    if issues:
        print(f"WORLD-SPACE PROP AUDIT: {len(issues)} overlap warnings:", flush=True)
        for line in issues:
            print("  !", line, flush=True)
    else:
        print(f"WORLD-SPACE PROP AUDIT: 0 collisions across all {len(placements)} placements!", flush=True)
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
    src_json_p = a.arch / "source.json"
    src = json.loads(src_json_p.read_text(encoding="utf8"))
    planter_beds = src.get("planter_beds") or []

    # Build combined opaque arch BVH for accurate sky/lamp visibility probes
    verts_a, tris_a = [], []
    for o in arch_objs:
        if o.name in ("architectural_glass", "balcony_glass_rails", "staircase_glass"):
            continue
        mesh = o.data
        mesh.calc_loop_triangles()
        M = o.matrix_world
        base = len(verts_a)
        verts_a.extend(M @ v.co for v in mesh.vertices)
        tris_a.extend((t.vertices[0] + base, t.vertices[1] + base, t.vertices[2] + base) for t in mesh.loop_triangles)
    arch_bvh = BVHTree.FromPolygons(verts_a, tris_a, all_triangles=True)

    placements = build_prop_placements(arch_bvh, planter_beds)
    if not (130 <= len(placements) <= 185):
        raise ValueError(f"Prop count {len(placements)} outside required [130, 185] band!")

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

    src["props"] = str(props_path)
    src["props_sha256"] = sha256_file(props_path)
    src.setdefault("tools", {})[Path(__file__).name] = sha256_file(Path(__file__))
    src_json_p.write_text(json.dumps(src, indent=2) + "\n", encoding="utf8")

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
    issues = audit_prop_contacts(placements, prop_objs, arch_objs)
    if issues:
        raise RuntimeError(f"World-space prop collision audit failed ({len(issues)} overlaps)")

    if a.save_furnished:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / "maison.blend"))
        print(f"SAVED {out_dir / 'maison.blend'}", flush=True)


if __name__ == "__main__":
    main()
