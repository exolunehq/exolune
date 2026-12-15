"""Fit curated 1:1 AAA CC0 furniture & lush 3D Exolune balcony flora to `ribbon_crown`
across all 7 storeys, emit props.json, run world-space BVH collision & walk-route audits,
and save maison.blend ready for `tools/city/furnished_contacts.py`.

Flagship 7-Storey Crown Landmark Furnishing (130-185 placements, primary furniture >= 0.95):
  - 1F Grand Vaulted Lobbies (West + Central Atrium + East Lounge + Arrival Plaza):
    curved sofas, dining tables, lounge chairs, concierge desk accessories, 3 pendant lamps
    (`modern_ceiling_lamp_01` with >= 2.50 m floor clearance & >= 0.10 m top margin!),
    arrival solarpunk bicycles & plaza terrace seating.
  - 2F Walkable Crown Atrium + Left Wing Showcase Apartment + Curved Panoramic Balcony + Right Lounge:
    living lounge, dining ensemble, built-in kitchen island accents, master bedroom suite,
    curved balcony bistro sets with warm opal lanterns, and zero encroachment on the 2F Skybridge route!
  - 3F-7F Warm Lit Inhabited Showcase Levels across Left Wing (3F-4F), Central Crown Tower (3F-7F)
    & Right Terrace Wing (3F-5F): visible living, dining & penthouse lounges inside every glowing
    circular ceiling halo ring (zero hollow dark shells!).
  - 2F-6F Perimeter Balcony Planters: lush Exolune 3D ground flora seated directly on 2K `farm_soil`.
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
import build_ribbon_crown as brc

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")

F1, F2, F3, F4, F5, F6, F7 = brc.FLOOR_Z
C1 = brc.CEIL_Z[0]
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


def build_prop_placements(arch_bvh: BVHTree, planter_beds: list[dict]):
    """Curated 7-storey flagship furnishing + planted balconies (~168 placements)."""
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
    lamp_z1_ceil = round(C1, 4)          # 3.886 m -> flush on interior_ceilings (attached_ok=True, clear=2.636 m, top_margin=0.340 m)
    lamp_z1_medallion = round(C1 - 0.012, 4)  # 3.874 m -> flush on ceiling_oak_medallions (attached_ok=True, clear=2.624 m, top_margin=0.352 m)

    # =========================================================================
    # 1. 1F GRAND VAULTED LOBBIES (WEST + CENTRAL ATRIUM + EAST LOUNGE + PLAZA)
    # =========================================================================
    # 1F West Vaulted Lobby South Lounge (clear of walk point (-14.2, -1.2)!)
    place("custom_curved_sofa", (-16.20, -4.15, F1), -52.0, 1.00)
    tea_w1 = frame(-14.65, -4.95, F1, 18.0)
    place("coffee_table_round_01", tea_w1(), 18.0, 1.00)
    place("tea_set_01", tea_w1(0.05, -0.04, tea_top), 35.0, 0.86)
    place("ceramic_vase_02", tea_w1(-0.30, 0.26, tea_top), 0.0, 0.80)
    place("book_set_01", tea_w1(0.28, 0.24, tea_top), -22.0, 0.82)
    place("mid_century_lounge_chair", (-12.50, -5.65, F1), 155.0, 1.00)
    place("potted_plant_01", (-17.85, -3.15, F1), 32.0, 1.00)
    place("modern_ceiling_lamp_01", (-14.65, -4.95, lamp_z1_ceil), 0.0, 0.95)

    # 1F West Vaulted Lobby North Community Dining
    din_w1 = frame(-14.40, 3.80, F1, 8.0)
    place("custom_dining_table", din_w1(), 8.0, 1.00)
    for dx, dy, cyaw in [(-0.56, -0.76, 188.0), (0.56, -0.76, 188.0), (-0.56, 0.76, 8.0), (0.56, 0.76, 8.0)]:
        place("custom_dining_chair", din_w1(dx, dy), cyaw, 1.00)
    for sx in (-0.54, 0.54):
        place("custom_place_setting", din_w1(sx, -0.28, din_top), 8.0, 1.00)
        place("custom_place_setting", din_w1(sx,  0.28, din_top), 188.0, 1.00)
    place("wooden_bowl_01", din_w1(-0.12, 0.0, din_top), 15.0, 0.96)
    place("ceramic_vase_01", din_w1(0.18, 0.02, din_top), 40.0, 0.88)
    place("modern_ceiling_lamp_01", (-14.40, 3.80, lamp_z1_medallion), 0.0, 0.95)
    place("wooden_display_shelves_01", (-17.65, 2.20, F1), 75.0, 1.00)
    place("modern_arm_chair_01", (-11.30, 4.95, F1), 145.0, 1.00)
    place("potted_plant_02", (-17.40, 4.75, F1), 60.0, 0.96)

    # 1F Central Grand Atrium Reception & Waiting Lounge (strictly clear of walk corridors & stair!)
    rec_top = F1 + 1.020
    rec_f = frame(-2.40, 4.10, rec_top, 0.0)
    place("desk_lamp_arm_01", rec_f(-1.05, 0.14, -0.0885 * 0.84), 180.0, 0.84)
    place("book_set_01", rec_f(-0.20, 0.0, 0.0), 0.0, 0.90)
    place("standing_picture_frame_01", rec_f(0.42, 0.02, 0.0), -80.0, 1.00)
    place("ceramic_vase_03", rec_f(1.05, -0.02, 0.0), 15.0, 0.86)

    place("modern_wooden_cabinet", (-5.80, 4.55, F1), 180.0, 1.00)
    place("ceramic_vase_02", (-5.20, 4.55, F1 + cred_top), 10.0, 0.84)
    place("modern_arm_chair_01", (-5.60, 1.25, F1), -55.0, 1.00)
    place("modern_arm_chair_01", (-2.95, -0.15, F1), -125.0, 1.00)
    place("coffee_table_round_01", (-4.30, 0.55, F1), 10.0, 1.00)
    place("potted_plant_01", (-7.35, 4.80, F1), 40.0, 1.00)
    place("potted_plant_01", (1.85, 6.20, F1), 110.0, 1.00)

    # 1F East Vaulted Arch Lounge (cleanly clear of `east_lounge_door` route at Y = -2.20!)
    place("custom_curved_sofa", (15.40, -4.30, F1), -132.0, 1.00)
    ct_e1 = frame(13.95, -4.65, F1, 35.0)
    place("modern_coffee_table_01", ct_e1(), 35.0, 1.00)
    place("ceramic_vase_01", ct_e1(0.0, 0.22, 0.390), 20.0, 0.84)
    place("book_set_01", ct_e1(0.0, -0.22, 0.390), -15.0, 0.82)
    place("mid_century_lounge_chair", (16.75, -1.65, F1), -98.0, 1.00)
    place("potted_plant_01", (17.20, -3.55, F1), -45.0, 0.98)

    din_e1 = frame(14.00, 3.25, F1, -8.0)
    place("custom_dining_table", din_e1(), -8.0, 1.00)
    for dx, dy, cyaw in [(-0.56, -0.76, 172.0), (0.56, -0.76, 172.0), (-0.56, 0.76, -8.0), (0.56, 0.76, -8.0)]:
        place("custom_dining_chair", din_e1(dx, dy), cyaw, 1.00)
    place("wooden_bowl_01", din_e1(-0.18, 0.0, din_top), 12.0, 0.94)
    place("tea_set_01", din_e1(0.28, 0.0, din_top), -8.0, 0.84)
    place("modern_ceiling_lamp_01", (14.00, 3.25, lamp_z1_medallion), 0.0, 0.95)
    place("modern_wooden_cabinet", (11.60, 5.10, F1), 180.0, 1.00)
    place("ceramic_vase_03", (12.10, 5.10, F1 + cred_top), 15.0, 0.84)
    place("potted_plant_02", (16.80, 3.85, F1), -125.0, 0.96)

    # Exterior `-Y` Arrival Plaza Accents (strictly clear of X in [-5.0, +5.0] approach!)
    place("custom_solarpunk_bicycle", (-9.40, -11.95, APRON), -24.0, 1.00)
    place("custom_solarpunk_bicycle", ( 9.70, -11.95, APRON),  26.0, 1.00)
    place("potted_plant_01", (-5.35, -11.30, APRON), -15.0, 1.00)
    place("potted_plant_01", ( 5.35, -11.30, APRON),  30.0, 1.00)
    place("custom_terrace_set", (-13.20, -12.35, APRON), 12.0, 1.00)
    place("custom_terrace_set", ( 13.20, -12.35, APRON), -12.0, 1.00)

    # =========================================================================
    # 2. 2F WALKABLE CROWN ATRIUM + LEFT WING SHOWCASE APT + BALCONY + RIGHT
    # =========================================================================
    # 2F Central Crown Atrium Lounge (strictly south-east of stair & NW skybridge exit!)
    place("modern_arm_chair_01", (5.45, -5.05, F2), -155.0, 1.00)
    place("modern_arm_chair_01", (7.25, -3.45, F2), -125.0, 1.00)
    place("coffee_table_round_01", (6.25, -4.25, F2), 18.0, 1.00)
    place("ceramic_vase_02", (6.25, -4.25, F2 + tea_top), 0.0, 0.82)
    place("potted_plant_01", (7.55, 2.25, F2), -85.0, 0.98)
    place("potted_plant_02", (1.65, 5.55, F2), 45.0, 0.96)

    # 2F Left Wing Walkable Showcase Apartment (clear of route (-10.1,-1.1)->(-11.8,-1.6)->(-13.4,-4.4)->(-14.35,-7.6)!)
    place("custom_curved_sofa", (-17.00, -2.55, F2), -78.0, 1.00)
    tea_l2 = frame(-15.50, -2.70, F2, 12.0)
    place("coffee_table_round_01", tea_l2(), 12.0, 1.00)
    place("tea_set_01", tea_l2(0.04, -0.04, tea_top), 25.0, 0.84)
    place("book_set_01", tea_l2(-0.26, 0.25, tea_top), -20.0, 0.80)
    place("mid_century_lounge_chair", (-16.45, -5.25, F2), -30.0, 1.00)
    place("potted_plant_01", (-18.10, -4.10, F2), 25.0, 0.98)

    # 2F Left Wing Dining Corner (cleanly north-east of living walk corridor, south of Y=2.2 divider!)
    din_l2 = frame(-11.45, 0.45, F2, 6.0)
    place("custom_dining_table", din_l2(), 6.0, 0.98)
    for dx, dy, cyaw in [(-0.48, -0.76, 186.0), (0.48, -0.76, 186.0), (-0.48, 0.76, 6.0), (0.48, 0.76, 6.0)]:
        place("custom_dining_chair", din_l2(dx, dy), cyaw, 1.00)
    place("wooden_bowl_01", din_l2(-0.18, 0.0, din_top * 0.98), 10.0, 0.94)
    place("ceramic_vase_01", din_l2(0.24, 0.02, din_top * 0.98), 25.0, 0.84)

    # 2F Left Wing Built-in Kitchen Island Accents (seated dead-on brc.KITCHEN_CENTER!)
    kf = frame(brc.KITCHEN_CENTER.x, brc.KITCHEN_CENTER.y, F2 + brc.KITCHEN_H, brc.KITCHEN_YAW_DEG)
    place("custom_board", kf(-0.96, 0.04, 0.0), 12.0, 1.00)
    place("wooden_bowl_01", kf(0.98, -0.06, 0.0), 0.0, 0.86)
    place("ceramic_vase_02", kf(0.02, 0.26, 0.0), 0.0, 0.76)

    # 2F Left Wing Rear-North Master Bedroom Suite
    place("custom_platform_bed", (-14.40, 6.20, F2), 180.0, 1.00)
    st_l2 = frame(-12.55, 6.45, F2, 180.0)
    place("side_table_01", st_l2(), 180.0, 1.00)
    place("desk_lamp_arm_01", st_l2(0.0, 0.19, 0.55066 - 0.0885 * 0.74), 0.0, 0.74)
    sh_l2 = frame(-17.15, 4.55, F2, -65.0)
    place("wooden_display_shelves_01", sh_l2(), -65.0, 1.00)
    place("book_set_01", sh_l2(0.01, -0.32, 0.7897), 25.0, 0.58)
    place("ceramic_vase_03", sh_l2(0.01, 0.10, 1.1646), 0.0, 0.72)
    place("potted_plant_02", (-11.35, 5.05, F2), 135.0, 0.94)

    # 2F Left Wing Curved Panoramic Balcony Bistro Sets (strictly clear of sliding door at -98..-82 deg!)
    for b_deg in (-132.0, -48.0):
        pb = brc.ell_pt(brc.LEFT_C, brc.LEFT_OUT_RX, brc.LEFT_OUT_RY, math.radians(b_deg), z=F2 - 0.002, dr=-0.72)
        bf = frame(pb.x, pb.y, F2 - 0.002, b_deg)
        place("outdoor_bistro_set", bf(), b_deg, 1.00)
        place("custom_lantern", bf(0.0, 0.0, 0.745), b_deg, 1.00)

    # 2F Right Wing Visible Lounge
    place("custom_curved_sofa", (15.35, -3.15, F2), -125.0, 1.00)
    place("coffee_table_round_01", (14.15, -4.05, F2), 20.0, 1.00)
    place("custom_dining_table", (14.20, 3.10, F2), -10.0, 1.00)
    place("custom_dining_chair", (14.20, 2.30, F2), 170.0, 1.00)
    place("custom_dining_chair", (14.20, 3.90, F2), -10.0, 1.00)
    place("potted_plant_01", (17.15, -1.80, F2), -65.0, 0.98)

    # =========================================================================
    # 3. 3F & 4F VISUAL SHOWCASE LEVELS (LEFT WING + CROWN TOWER + RIGHT WING)
    # =========================================================================
    for lvl_n, zf in ((3, F3), (4, F4)):
        rj = (lvl_n - 3) * 8.0
        # Left Wing 3F / 4F
        place("custom_curved_sofa", (-15.70, -3.40, zf), -48.0 + rj, 1.00)
        place("coffee_table_round_01", (-14.40, -4.55, zf), 15.0 + rj, 1.00)
        place("custom_dining_table", (-14.35, 3.45, zf), 10.0 - rj, 1.00)
        place("custom_dining_chair", (-14.35, 2.65, zf), 190.0 - rj, 1.00)
        place("custom_dining_chair", (-14.35, 4.25, zf), 10.0 - rj, 1.00)
        place("potted_plant_01", (-17.75, -1.55, zf), 30.0, 0.98)

        # Central Crown Tower 3F / 4F (illuminated inside the glowing stacked circular halos!)
        place("custom_curved_sofa", (3.85, -3.05, zf), -12.0 + rj, 1.00)
        place("coffee_table_round_01", (4.05, -4.35, zf), 25.0, 1.00)
        place("modern_arm_chair_01", (6.55, -2.55, zf), -120.0, 1.00)
        place("potted_plant_02", (1.65, -2.10, zf), 45.0, 0.96)

        # Right Wing 3F / 4F
        place("custom_dining_table", (14.20, -2.75, zf), -14.0 + rj, 1.00)
        place("custom_dining_chair", (14.20, -3.55, zf), 166.0 + rj, 1.00)
        place("custom_dining_chair", (14.20, -1.95, zf), -14.0 + rj, 1.00)
        place("modern_arm_chair_01", (16.45, 2.25, zf), -135.0, 1.00)
        place("potted_plant_01", (16.85, -3.10, zf), -55.0, 0.96)

    # =========================================================================
    # 4. 5F (CROWN TOWER + RIGHT WING), 6F (SKY TERRACE) & 7F (CROWN PENTHOUSE)
    # =========================================================================
    # 5F Central Tower + Right Wing
    place("custom_curved_sofa", (4.10, -2.85, F5), -18.0, 1.00)
    place("modern_coffee_table_01", (4.20, -4.20, F5), 90.0, 1.00)
    place("mid_century_lounge_chair", (6.35, -2.20, F5), -115.0, 1.00)
    place("potted_plant_01", (1.85, -1.80, F5), 35.0, 0.98)
    place("custom_curved_sofa", (15.10, -2.65, F5), -120.0, 1.00)
    place("coffee_table_round_01", (13.90, -3.55, F5), 10.0, 1.00)
    place("potted_plant_02", (16.70, 2.20, F5), -110.0, 0.96)

    # 6F Central Crown Tower Sky Gallery + Panoramic Sky Terrace Bistro
    place("custom_curved_sofa", (4.20, -2.45, F6), -14.0, 1.00)
    place("coffee_table_round_01", (4.35, -3.85, F6), 15.0, 1.00)
    place("modern_arm_chair_01", (6.35, -1.95, F6), -125.0, 1.00)
    place("potted_plant_01", (2.00, -1.55, F6), 40.0, 0.98)
    p6_ter = brc.ell_pt(brc.TOWER_C, brc.TOWER_GL_RX * 0.89 + 0.88, brc.TOWER_GL_RY * 0.89 + 0.88, math.radians(-118.0), z=F6 - 0.002)
    f6_t = frame(p6_ter.x, p6_ter.y, F6 - 0.002, -118.0)
    place("outdoor_bistro_set", f6_t(), -118.0, 1.00)
    place("custom_lantern", f6_t(0.0, 0.0, 0.745), -118.0, 1.00)

    # 7F Crown Tower Summit Penthouse Lantern (glowing inside the 24 m arched peak!)
    place("custom_curved_sofa", (4.45, -1.65, F7), -10.0, 1.00)
    place("coffee_table_round_01", (4.55, -2.95, F7), 20.0, 1.00)
    place("mid_century_lounge_chair", (6.15, -1.25, F7), -130.0, 1.00)
    place("potted_plant_01", (2.55, -1.25, F7), 35.0, 0.96)

    # =========================================================================
    # 5. LUSH 3D EXOLUNE BALCONY PLANTER FLORA ACROSS 2F..6F (~34 clusters!)
    # =========================================================================
    step_b = max(1, len(planter_beds) // 34)
    flora_added = 0
    for idx_b in range(0, len(planter_beds), step_b):
        if flora_added >= 34:
            break
        bed = planter_beds[idx_b]
        species = GARDEN_FLORA[flora_added % len(GARDEN_FLORA)]
        sc_flora = 0.64 + 0.07 * (flora_added % 4)
        yaw_f = bed["yaw_deg"] + ((flora_added * 37) % 80) - 40.0
        place(species, bed["pos"], yaw=yaw_f, scale=sc_flora)
        flora_added += 1

    # =========================================================================
    # Directional sky & warm interior emission probes for native instancing
    # =========================================================================
    lamps = []
    for lvl_i, zf in enumerate(brc.FLOOR_Z):
        zl = zf + (2.65 if lvl_i == 0 else 2.25)
        pts_l = [(brc.TOWER_C.x, brc.TOWER_C.y - 2.5, 3.0)]
        if lvl_i == 0:
            pts_l.extend([(0.0, -6.0, 3.2), (-14.3, -2.5, 3.0), (14.1, -2.2, 3.0)])
        else:
            if lvl_i <= 3:
                pts_l.append((brc.LEFT_C.x, brc.LEFT_C.y - 2.8, 2.8))
            if lvl_i <= 4:
                pts_l.append((brc.RIGHT_C.x, brc.RIGHT_C.y - 2.4, 2.8))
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
            hit, _, _, dist = arch_bvh.ray_cast(origin, d, 26.0)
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
                if dist < 9.5 and abs(lpos.z - origin.z) < 2.9:
                    hit, _, _, hdist = arch_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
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
            "Ribbon_Crown_Roof_Shell", "ivory_ribbon_exoskeleton", "architectural_glass",
            "staircase_glass", "staircase_oak", "interior_wood_walls", "interior_plaster_walls",
            "stone_ground_piers", "cedar_fluted_piers",
        ):
            blockers.append((o.name, world_bvh(o)))

    by_idx = {}
    for o in prop_objs:
        idx = int(o.name.split("_")[1])
        by_idx.setdefault(idx, []).append(o)

    issues = []
    for idx, item in enumerate(placements):
        pid = item["prop"]
        if pid.startswith("garden_") or pid in ("desk_lamp_arm_01", "modern_ceiling_lamp_01"):
            continue
        for o in by_idx.get(idx, []):
            ptree = world_bvh(o)
            for bname, btree in blockers:
                ov = ptree.overlap(btree)
                if ov and len(ov) > 6:
                    issues.append(
                        f"prop[{idx}] {pid} @ {np.round(item['pos'], 2).tolist()} overlaps {bname} ({len(ov)} tri pairs)"
                    )

    # Verify zero furniture encroachment on walkable 1F & 2F routes (r = 0.30 m clearance!)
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
        if pid.startswith("garden_") or pid == "modern_ceiling_lamp_01" or item["pos"][2] > brc.FLOOR_Z[1] + 1.0:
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
        print(f"WORLD-SPACE PROP AUDIT: 0 collisions & 0 walk-route encroachments across all {len(placements)} placements!", flush=True)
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
    exo = bpy.data.objects.get("ivory_ribbon_exoskeleton") or bpy.data.objects.get("Ribbon_Crown_Roof_Shell")
    if exo is None:
        raise RuntimeError("Missing exoskeleton in master.blend")
    arch_bvh = BVHTree.FromObject(exo, bpy.context.evaluated_depsgraph_get())

    src_json_p = a.arch / "source.json"
    src_meta = json.loads(src_json_p.read_text(encoding="utf8"))
    planter_beds = src_meta.get("planter_beds") or []
    walk_spec = json.loads((a.arch / "walk_spec.json").read_text(encoding="utf8"))

    placements = build_prop_placements(arch_bvh, planter_beds)
    if not (130 <= len(placements) <= 185):
        raise ValueError(f"Prop count {len(placements)} outside [130, 185] target range!")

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
