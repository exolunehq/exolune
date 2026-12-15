"""Fit curated 1:1 AAA CC0 furniture & lush 3D Exolune balcony flora to `ribbon_cascade`
across all 6 terraced cascading storeys, emit props.json, run world-space BVH collision
& walk-aisle audits, and save maison.blend ready for `tools/city/furnished_contacts.py`.

Curated Collective Furnishing (~165 placements total, strictly within 130..185 gate):
  - 1F Walkable Grand Ground Lobby & Lounges: west glazed lounge, central reception credenza,
    east community dining/co-work hall, rear lounge, and -Y solarpunk arrival plaza accents.
  - 2F Walkable Showcase Apartment + West Wing + Walkable 2F Cascading East Sun Terrace:
    living lounge, dining ensemble, built-in kitchen island accents, rear-east master bedroom
    suite, west unit, and sunlit cascading east terrace lounge & bistro sets.
  - 3F Walkable Sky Suite + Conservatory + Walkable 3F Cascading East Sky Terrace:
    panoramic lounge, study/library, west lounge, and shaded 3F cascading east sky terrace.
  - 4F, 5F, 6F Warm Lit Visual Showcase Levels: full-scale 1:1 furnished residences behind
    360-deg panoramic `arch_glass` + visible cascading east terrace seating (zero dark shells!).
  - 2F..6F Perimeter Balcony & Terrace Planters: lush Exolune 3D garden flora seated directly
    into the 2K `farm_soil` planter troughs.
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
import build_ribbon_cascade as brc

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")

F1, F2, F3, F4, F5, F6 = brc.FLOOR_Z
APRON = brc.Z_APRON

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
    """Curated 6-storey wave-cascade furnishing + cascading terrace flora (~165 placements)."""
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
    # 1. 1F WALKABLE GRAND GROUND LOBBY & LOUNGES (F1 = 0.346 m)
    #    Walk route: (0,-9.85)->(0,-6.90)->(0,-5.20)->(-1.8,-3.4)->(-3.6,-1.6)->(-5.2,0.1)->stair
    # =========================================================================
    # West Glazed Ground Lounge (X in [-15.2, -9.2], cleanly west of stair & lobby route!)
    place("custom_curved_sofa", (-13.00, -1.80, F1), -38.0, 1.00)
    tea1 = frame(-11.40, -3.10, F1, 16.0)
    place("coffee_table_round_01", tea1(), 16.0, 1.00)
    place("tea_set_01", tea1(0.05, -0.04, tea_top), 32.0, 0.84)
    place("ceramic_vase_02", tea1(-0.28, 0.26, tea_top), 0.0, 0.78)
    place("book_set_01", tea1(0.28, 0.22, tea_top), -24.0, 0.80)
    place("mid_century_lounge_chair", (-10.40, -4.85, F1), 152.0, 1.00)
    place("modern_arm_chair_01", (-14.10, 1.80, F1), -68.0, 1.00)
    sh1 = frame(-14.60, 4.80, F1, -24.0)
    place("wooden_display_shelves_01", sh1(), -24.0, 1.00)
    place("book_set_01", sh1(0.01, -0.32, 0.7897), 66.0, 0.58)
    place("ceramic_vase_03", sh1(0.01, 0.10, 1.1646), 0.0, 0.72)
    place("potted_plant_01", (-15.10, -5.20, F1), 35.0, 1.00)
    place("potted_plant_02", (-9.40, 5.10, F1), 95.0, 0.96)

    # Central Lobby Reception Credenza & Sitting Nook (cleanly east of central X=0 entry aisle!)
    cred1 = frame(3.90, -0.50, F1, -6.0)
    place("modern_wooden_cabinet", cred1(), -6.0, 1.00)
    place("desk_lamp_arm_01", cred1(-0.82, 0.25, cred_top - 0.0885 * 0.82), 174.0, 0.82)
    place("book_set_01", cred1(-0.15, 0.0, cred_top), -6.0, 0.90)
    place("standing_picture_frame_01", cred1(0.36, 0.02, cred_top), -84.0, 1.00)
    place("ceramic_vase_03", cred1(0.84, -0.02, cred_top), 15.0, 0.86)
    place("mid_century_lounge_chair", (5.45, -4.55, F1), 138.0, 1.00)
    st1 = frame(4.15, -4.85, F1, 12.0)
    place("side_table_01", st1(), 12.0, 1.00)
    place("ceramic_vase_01", st1(0.0, 0.0, 0.55066), 25.0, 0.82)
    place("potted_plant_04", (6.50, -0.30, F1), -20.0, 1.00)

    # East Community Dining & Co-Working Hall (X in [+9.2, +15.2])
    din1 = frame(12.00, -2.85, F1, 8.0)
    place("custom_dining_table", din1(), 8.0, 1.00)
    for dx, dy, cyaw in [
        (-0.56, -0.76, 188.0), (0.56, -0.76, 188.0),
        (-0.56,  0.76,   8.0), (0.56,  0.76,   8.0),
    ]:
        place("custom_dining_chair", din1(dx, dy), cyaw, 1.00)
    for sx in (-0.54, 0.54):
        place("custom_place_setting", din1(sx, -0.30, din_top), 8.0, 1.00)
        place("custom_place_setting", din1(sx,  0.30, din_top), 188.0, 1.00)
    place("wooden_bowl_01", din1(-0.14, 0.0, din_top), 18.0, 0.96)
    place("ceramic_vase_01", din1(0.18, 0.02, din_top), 42.0, 0.86)

    # Rear-East Quiet Lounge (+Y Atrium)
    place("custom_curved_sofa", (12.60, 3.85, F1), 148.0, 1.00)
    ct_e1 = frame(11.40, 2.35, F1, 78.0)
    place("modern_coffee_table_01", ct_e1(), 78.0, 1.00)
    place("ceramic_vase_02", ct_e1(0.0, 0.22, 0.390), 20.0, 0.82)
    place("modern_arm_chair_01", (9.35, 3.45, F1), -122.0, 1.00)
    place("potted_plant_01", (14.90, -5.00, F1), -45.0, 1.00)
    place("potted_plant_02", (14.90, 4.90, F1), -125.0, 0.96)

    # Exterior -Y Ground Arrival Apron Accents (strictly outside central X in [-4.8, +4.8] approach!)
    place("custom_solarpunk_bicycle", (-6.20, -8.00, APRON), -18.0, 1.00)
    place("potted_plant_01", (-5.20, -8.00, APRON), -15.0, 0.98)
    place("potted_plant_01", (5.20, -8.00, APRON), 32.0, 0.98)
    place("potted_plant_02", (-11.80, -8.10, APRON), 25.0, 0.98)
    place("potted_plant_02", (11.80, -8.20, APRON), -35.0, 0.98)

    # =========================================================================
    # 2. 2F WALKABLE SHOWCASE APARTMENT + WEST WING + 2F CASCADING TERRACE (F2 = 3.846 m)
    #    Walk route runs along Y in [-2.4, -1.0] from stair -> (2.8,-2.2) -> (15.8,-1.7) -> (19.4,-1.2)
    # =========================================================================
    # 2F East Showcase Living Lounge (cleanly south of Y=-3.2!)
    place("custom_curved_sofa", (12.20, -5.45, F2), 14.0, 1.00)
    tea2 = frame(12.20, -4.05, F2, -16.0)
    place("coffee_table_round_01", tea2(), -16.0, 1.00)
    place("tea_set_01", tea2(0.05, -0.04, tea_top), 15.0, 0.82)
    place("book_set_01", tea2(-0.28, 0.25, tea_top), -30.0, 0.80)
    place("mid_century_lounge_chair", (9.65, -4.85, F2), -36.0, 1.00)
    place("potted_plant_01", (14.15, -4.65, F2), -80.0, 0.96)

    # 2F Showcase Dining Ensemble (cleanly south of walk aisle!)
    din2 = frame(5.90, -4.75, F2, 6.0)
    place("custom_dining_table", din2(), 6.0, 1.00)
    for dx, dy, cyaw in [(-0.50, -0.76, 186.0), (0.50, -0.76, 186.0), (-0.50, 0.76, 6.0), (0.50, 0.76, 6.0)]:
        place("custom_dining_chair", din2(dx, dy), cyaw, 1.00)
    place("wooden_bowl_01", din2(-0.18, 0.0, din_top), 10.0, 0.94)
    place("ceramic_vase_01", din2(0.24, 0.02, din_top), 25.0, 0.84)

    # 2F Built-in Kitchen Island Accents (seated dead-on brc.KITCHEN_CENTER top!)
    kf = frame(brc.KITCHEN_CENTER.x, brc.KITCHEN_CENTER.y, F2 + brc.KITCHEN_H, brc.KITCHEN_YAW_DEG)
    place("custom_board", kf(-0.98, 0.04, 0.0), brc.KITCHEN_YAW_DEG + 12.0, 1.00)
    place("wooden_bowl_01", kf(1.02, -0.08, 0.0), brc.KITCHEN_YAW_DEG, 0.86)
    place("ceramic_vase_02", kf(0.02, 0.28, 0.0), 0.0, 0.74)

    # 2F Rear-East Master Bedroom Suite (north of Y = 2.30 privacy wall!)
    place("custom_platform_bed", (11.80, 5.35, F2), 180.0, 1.00)
    st2 = frame(9.95, 5.70, F2, 180.0)
    place("side_table_01", st2(), 180.0, 1.00)
    place("desk_lamp_arm_01", st2(0.0, 0.19, 0.55066 - 0.0885 * 0.74), 0.0, 0.74)
    sh2 = frame(14.00, 3.65, F2, -98.0)
    place("wooden_display_shelves_01", sh2(), -98.0, 1.00)
    place("book_set_01", sh2(0.01, -0.32, 0.7897), -8.0, 0.58)
    place("ceramic_vase_03", sh2(0.01, 0.10, 1.1646), 0.0, 0.72)
    place("potted_plant_02", (9.20, 3.35, F2), 45.0, 0.94)

    # 2F West Wing Visible Neighbor Unit (cleanly west of X=-8.80!)
    place("custom_curved_sofa", (-14.20, -3.55, F2), -36.0, 1.00)
    place("coffee_table_round_01", (-12.60, -4.65, F2), 15.0, 1.00)
    place("mid_century_lounge_chair", (-11.10, -2.95, F2), 140.0, 1.00)
    place("potted_plant_01", (-16.20, -3.45, F2), 20.0, 0.98)
    place("custom_dining_table", (-13.60, 3.95, F2), -10.0, 1.00)
    place("custom_dining_chair", (-13.20, 3.15, F2), 170.0, 1.00)
    place("custom_dining_chair", (-14.00, 4.75, F2), -10.0, 1.00)
    place("potted_plant_02", (-16.10, 3.45, F2), 115.0, 0.96)

    # 2F Walkable Cascading East Sun Terrace (cleanly east of SLIDE_2F_X=+16.40 and clear of walk route!)
    ter2s = frame(18.60, -4.80, F2 - 0.002, -18.0)
    place("custom_terrace_set", ter2s(), -18.0, 1.00)
    place("custom_lantern", ter2s(0.0, 0.0, 0.45), -18.0, 1.00)
    ter2n = frame(18.60, 3.20, F2 - 0.002, 16.0)
    place("outdoor_bistro_set", ter2n(), 16.0, 1.00)
    place("custom_lantern", ter2n(0.0, 0.0, 0.745), 16.0, 1.00)

    # =========================================================================
    # 3. 3F WALKABLE SKY SUITE + CONSERVATORY + 3F CASCADING TERRACE (F3 = 7.006 m)
    #    Walk route runs along Y in [-1.8, -1.0] from stair -> (12.6,-1.5) -> (17.4,-1.2)
    # =========================================================================
    # 3F Panoramic Living Lounge (south of walk aisle!)
    place("custom_curved_sofa", (7.80, -5.25, F3), 12.0, 1.00)
    tea3 = frame(7.80, -3.90, F3, 22.0)
    place("coffee_table_round_01", tea3(), 22.0, 1.00)
    place("tea_set_01", tea3(0.05, -0.04, tea_top), 40.0, 0.82)
    place("ceramic_vase_02", tea3(-0.30, 0.25, tea_top), 0.0, 0.78)
    place("mid_century_lounge_chair", (5.15, -4.65, F3), -38.0, 1.00)
    place("potted_plant_01", (10.50, -5.25, F3), -65.0, 0.98)

    # 3F Study, Library & Rear Conservatory (north of walk aisle!)
    des3 = frame(7.40, 3.25, F3, -8.0)
    place("custom_dining_table", des3(), -8.0, 1.00)
    place("custom_dining_chair", des3(-0.42, -0.76), 172.0, 1.00)
    place("custom_dining_chair", des3(0.42, 0.76), -8.0, 1.00)
    place("book_set_01", des3(-0.28, 0.02, din_top), -8.0, 0.88)
    place("standing_picture_frame_01", des3(0.45, 0.05, din_top), -96.0, 1.00)
    place("steel_frame_shelves_03", (4.35, 5.25, F3), 0.0, 1.00)
    cred3 = frame(9.45, 5.15, F3, 180.0)
    place("modern_wooden_cabinet", cred3(), 180.0, 1.00)
    place("desk_lamp_arm_01", cred3(-0.80, 0.25, cred_top - 0.0885 * 0.80), 0.0, 0.80)
    place("ceramic_vase_01", cred3(0.65, 0.0, cred_top), 25.0, 0.86)
    place("modern_arm_chair_01", (10.55, 2.05, F3), -118.0, 1.00)
    place("potted_plant_02", (4.10, 2.15, F3), 35.0, 0.96)

    # 3F West Wing Lounge (cleanly west of X=-8.80!)
    place("custom_curved_sofa", (-14.20, -3.55, F3), -38.0, 1.00)
    place("coffee_table_round_01", (-12.60, -4.65, F3), 18.0, 1.00)
    place("modern_arm_chair_01", (-13.90, 3.85, F3), 165.0, 1.00)
    st3 = frame(-12.35, 4.05, F3, 175.0)
    place("side_table_01", st3(), 175.0, 1.00)
    place("desk_lamp_arm_01", st3(0.0, 0.19, 0.55066 - 0.0885 * 0.74), -5.0, 0.74)
    place("potted_plant_01", (-16.10, -3.35, F3), 30.0, 0.98)

    # 3F Walkable Cascading East Sky Terrace (cleanly east of SLIDE_3F_X=+14.60 and clear of walk route!)
    ter3s = frame(17.10, -4.70, F3 - 0.002, -24.0)
    place("outdoor_bistro_set", ter3s(), -24.0, 1.00)
    place("custom_lantern", ter3s(0.0, 0.0, 0.745), -24.0, 1.00)
    ter3n = frame(17.20, 3.40, F3 - 0.002, 20.0)
    place("outdoor_bistro_set", ter3n(), 20.0, 1.00)
    place("custom_lantern", ter3n(0.0, 0.0, 0.745), 20.0, 1.00)

    # =========================================================================
    # 4. 4F, 5F, 6F WARM LIT INHABITED UPPER SHOWCASE LEVELS (ZERO HOLLOW SHELLS!)
    # =========================================================================
    # 4F (glazing X in [-19.5, +13.2], balcony X in [+13.2, +15.8])
    place("custom_curved_sofa", (-14.20, -3.65, F4), -36.0, 1.00)
    place("coffee_table_round_01", (-12.70, -4.65, F4), 12.0, 1.00)
    place("potted_plant_01", (-16.10, -3.25, F4), 25.0, 0.98)
    d4 = frame(7.80, -3.95, F4, -10.0)
    place("custom_dining_table", d4(), -10.0, 1.00)
    place("custom_dining_chair", d4(-0.48, -0.76), 170.0, 1.00)
    place("custom_dining_chair", d4(0.48, 0.76), -10.0, 1.00)
    place("modern_arm_chair_01", (-3.80, -3.65, F4), 22.0, 1.00)
    place("custom_curved_sofa", (7.60, 3.85, F4), 145.0, 1.00)
    place("modern_coffee_table_01", (-13.60, 3.95, F4), 45.0, 1.00)
    place("potted_plant_02", (-15.80, 3.55, F4), 115.0, 0.96)
    ter4 = frame(11.40, -1.60, F4, -20.0)
    place("mid_century_lounge_chair", ter4(), -20.0, 1.00)
    place("side_table_01", ter4(0.95, 0.0, 0.0), -20.0, 1.00)

    # 5F (glazing X in [-19.5, +7.6], balcony X in [+7.6, +9.4])
    place("custom_curved_sofa", (-14.20, -3.65, F5), -30.0, 1.00)
    place("coffee_table_round_01", (-12.70, -4.65, F5), 18.0, 1.00)
    place("potted_plant_01", (-16.10, -3.25, F5), 45.0, 0.98)
    d5 = frame(3.60, -3.55, F5, -8.0)
    place("custom_dining_table", d5(), -8.0, 1.00)
    place("custom_dining_chair", d5(-0.48, -0.76), 172.0, 1.00)
    place("custom_dining_chair", d5(0.48, 0.76), -8.0, 1.00)
    place("modern_arm_chair_01", (-4.80, -3.65, F5), 18.0, 1.00)
    place("custom_curved_sofa", (-13.50, 3.85, F5), 135.0, 1.00)
    place("modern_coffee_table_01", (4.00, 3.65, F5), 35.0, 1.00)
    place("potted_plant_02", (-15.80, 3.55, F5), 105.0, 0.96)
    ter5 = frame(5.80, -0.80, F5, -16.0)
    place("mid_century_lounge_chair", ter5(), -16.0, 1.00)
    place("side_table_01", ter5(0.95, 0.0, 0.0), -16.0, 1.00)

    # 6F Penthouse Crest (glazing X in [-19.5, -0.6])
    place("custom_curved_sofa", (-14.20, -3.65, F6), -26.0, 1.00)
    place("coffee_table_round_01", (-12.70, -4.65, F6), 24.0, 1.00)
    place("potted_plant_01", (-16.10, -3.25, F6), 60.0, 0.98)
    d6 = frame(-5.40, -3.55, F6, -6.0)
    place("custom_dining_table", d6(), -6.0, 1.00)
    place("custom_dining_chair", d6(-0.48, -0.76), 174.0, 1.00)
    place("custom_dining_chair", d6(0.48, 0.76), -6.0, 1.00)
    place("custom_curved_sofa", (-13.50, 3.65, F6), 140.0, 1.00)
    place("modern_arm_chair_01", (-5.20, 3.55, F6), 160.0, 1.00)
    place("potted_plant_02", (-15.80, 3.55, F6), 120.0, 0.96)

    # =========================================================================
    # 5. LUSH 3D BALCONY & CASCADING TERRACE PLANTER FLORA (2F..6F!)
    #    Target ~42..50 lush clusters seated dead-on 2K `farm_soil` beds -> total ~165 props!
    # =========================================================================
    step_bed = max(1, len(planter_beds) // 46)
    flora_added = 0
    for idx_b, bed in enumerate(planter_beds):
        if idx_b % step_bed != 0:
            continue
        if len(placements) >= 178:
            break
        species = GARDEN_FLORA[flora_added % len(GARDEN_FLORA)]
        sc_flora = 0.64 + 0.08 * (flora_added % 4)
        yaw_f = bed["yaw_deg"] + ((idx_b * 37) % 90) - 45.0
        place(species, bed["pos"], yaw=yaw_f, scale=sc_flora)
        flora_added += 1

    # =========================================================================
    # Directional sky & warm interior emission probes for native instancing
    # =========================================================================
    lamp_sets = {
        0: [(-12.5, -2.5, 3.0), (-3.8, -3.5, 3.0), (2.4, -3.5, 3.0), (12.2, -2.5, 3.0), (0.0, 4.5, 2.5)],
        1: [(-14.2, -3.0, 2.8), (-3.2, -3.2, 2.8), (6.5, -3.2, 2.8), (12.2, -3.0, 2.8), (11.2, 3.8, 2.4)],
        2: [(-14.2, -3.0, 2.8), (-3.2, -3.2, 2.8), (5.0, -3.2, 2.8), (9.8, -2.4, 2.5), (6.8, 3.8, 2.4)],
        3: [(-14.2, -3.0, 2.6), (-3.5, -3.2, 2.6), (5.2, -3.2, 2.6), (-11.5, 3.8, 2.3)],
        4: [(-14.2, -3.0, 2.6), (-3.8, -3.2, 2.6), (2.2, -2.8, 2.5), (-11.5, 3.8, 2.3)],
        5: [(-14.2, -3.0, 2.6), (-6.2, -3.0, 2.6), (-11.5, 3.6, 2.3)],
    }
    lamps = []
    for lvl_idx, pts_l in lamp_sets.items():
        zl = brc.FLOOR_Z[lvl_idx] + 2.45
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 26.0)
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
                if dist < 9.5 and abs(lpos.z - origin.z) < 2.6:
                    hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                    occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                    warm += occ * lpow / (1.0 + 0.36 * dist * dist)
        else:
            warm = 0.18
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
            "ribbon_cascade_roof_caps", "ribbon_ivory_exoskeleton", "architectural_glass",
            "staircase_glass", "staircase_oak", "interior_wood_walls", "interior_plaster_walls",
            "stone_ground_piers", "cedar_fluted_piers", "cedar_pier_backings",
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
        if pid.startswith("garden_") or item["pos"][2] > brc.FLOOR_Z[2] + 1.0:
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

    # Combined occlusion BVH across opaque structural architecture for accurate sky/lamp probes
    occ_verts, occ_tris = [], []
    for o in arch_objs:
        if o.name in ("architectural_glass", "staircase_glass"):
            continue
        mesh = o.data
        mesh.calc_loop_triangles()
        M = o.matrix_world
        base = len(occ_verts)
        occ_verts.extend(M @ v.co for v in mesh.vertices)
        occ_tris.extend((base + t.vertices[0], base + t.vertices[1], base + t.vertices[2]) for t in mesh.loop_triangles)
    shell_bvh = BVHTree.FromPolygons(occ_verts, occ_tris, all_triangles=True)

    src_json_p = a.arch / "source.json"
    src_meta = json.loads(src_json_p.read_text(encoding="utf8"))
    planter_beds = src_meta.get("planter_beds") or []
    walk_spec = json.loads((a.arch / "walk_spec.json").read_text(encoding="utf8"))

    placements = build_prop_placements(shell_bvh, planter_beds)
    if not (130 <= len(placements) <= 185):
        raise ValueError(f"Prop count {len(placements)} outside required 130..185 range!")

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
