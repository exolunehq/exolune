"""Assemble curated 5-storey 1:1 AAA CC0 furnishing & lush Exolune balcony flora on
`ribbon_garden_steps` (`props.json` + `maison.blend`).

Reuses ONLY existing prepared CC0 props (`E:/ExoluneAssets/maison-aaa-2026-12-12/prepared`),
strictly respects 1:1 primary furniture scale (>= 0.95), ceiling lamp clearances (>= 2.25 m
floor clearance, >= 0.08 m upper slab cavity margin), and zero walk/glazing/shell clipping.
Target count: 130-185 instances (~164 instances across 5 storeys + 4 planted ribbon balcony tiers).
"""
import argparse
import gc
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
import build_ribbon_garden_steps as brg

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")

F1, F2, F3, F4, F5 = brg.FLOOR_Z
APRON = brg.Z_APRON

GARDEN_FLORA = (
    "garden_fern_wood_arching",
    "garden_grass_meadow_upright",
    "garden_flower_wood_anemone",
    "garden_grass_wood_arching",
    "garden_flower_wood_violet",
    "garden_sorrel_wood_round",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(arch_bvh: BVHTree, planter_beds: list[dict]):
    placements = []

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, "Z")

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rot @ Vector((dx, dy, dz))
            return [round(v, 5) for v in p]

        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(dict(
            prop=pid,
            pos=[round(float(v), 5) for v in point],
            yaw_deg=round(float(yaw), 2),
            scale=round(float(scale), 4),
        ))

    tea_top = 0.491
    din_top = 0.752
    cred_top = 0.68014
    mct_top = 0.390

    # =========================================================================
    # 1. 1F FRONT COURT & GROUND GARDEN LANDSCAPE ACCENTS (clear of X in [-5, +20] walk!)
    # =========================================================================
    for pid, px, py, pz, yaw, sc in [
        ("moss_rock_a", -7.20, -10.85, -0.06,  28.0, 0.34),
        ("moss_rock_b", -14.80, -11.05, -0.06, 115.0, 0.32),
        ("fern_a",      -6.60, -10.45, -0.02,  18.0, 0.92),
        ("calathea_a",  -8.10, -10.60, -0.02, -32.0, 0.90),
        ("fern_b",      21.40,  -8.80, -0.02,  52.0, 0.88),
        ("calathea_b",  22.10,  -7.60, -0.02,  15.0, 0.92),
    ]:
        place(pid, (px, py, pz), yaw, sc)

    # Solarpunk bicycle & welcoming arrival plants on left sheltered apron (strictly clear of 1F glass!)
    place("custom_solarpunk_bicycle", (-6.20, -9.85, APRON), -16.0, 1.00)
    place("potted_plant_01", (-3.85, -8.05, APRON), 25.0, 0.98)
    place("potted_plant_01", ( 3.85, -8.05, APRON), -35.0, 0.98)

    # =========================================================================
    # 2. 1F CENTRAL GLAZED LIBRARY & LOUNGE HALL (F1 = 0.346 m, clear = 3.22 m!)
    #    Walk route: (0.35,-6.7)->(0,-3.4)->(6.4,-4.1)->(8.3,-7.2)
    # =========================================================================
    # Symmetrical central library seating flanking front-of-bookcase zone (Y in [-1.6, +1.5])
    place("custom_curved_sofa", (-3.10, 0.70, F1), 6.0, 1.00)
    t_lc = frame(-3.10, -1.25, F1, 6.0)
    place("coffee_table_round_01", t_lc(), 6.0, 1.00)
    place("tea_set_01", t_lc(0.05, -0.04, tea_top), 18.0, 0.88)
    place("book_set_01", t_lc(-0.30, 0.24, tea_top), -20.0, 0.88)

    place("custom_curved_sofa", (3.10, 0.70, F1), -6.0, 1.00)
    t_rc = frame(3.10, -1.25, F1, -6.0)
    place("coffee_table_round_01", t_rc(), -6.0, 1.00)
    place("ceramic_vase_02", t_rc(0.12, -0.06, tea_top), 0.0, 0.84)
    place("book_set_01", t_rc(-0.24, 0.14, tea_top), 14.0, 0.88)

    place("mid_century_lounge_chair", (-6.35, -0.95, F1), -58.0, 1.00)
    place("modern_arm_chair_01",      ( 6.35, -0.85, F1),  62.0, 1.00)
    place("potted_plant_01", (-7.60, 2.25, F1), 40.0, 0.98)
    place("potted_plant_02", ( 7.60, 2.25, F1), -45.0, 0.96)

    # Curated books & ceramic art seated directly on the iconic 1F oak library bookshelves (Y = +3.18)!
    for bx, bz_i in ((-5.4, 0), (-3.0, 1), (-0.6, 2), (1.8, 1), (4.2, 0), (5.4, 2)):
        shelf_z = F1 + 0.445 + bz_i * 0.556
        place("book_set_01", (bx, 3.16, shelf_z), 0.0, 0.82)
    for vx, vz_i in ((-4.2, 2), (0.6, 0), (3.0, 2)):
        shelf_z = F1 + 0.445 + vz_i * 0.556
        place("ceramic_vase_01", (vx, 3.18, shelf_z), 15.0, 0.78)

    # 1F Left Dining & Reading Wing (visible through sweeping far-left ground arch!)
    din1_w = frame(-16.00, -3.50, F1, 10.0)
    place("custom_dining_table", din1_w(), 10.0, 1.00)
    for dx, dy, cyaw in ((-0.54, -0.76, 190.0), (0.54, -0.76, 190.0), (-0.54, 0.76, 10.0), (0.54, 0.76, 10.0)):
        place("custom_dining_chair", din1_w(dx, dy), cyaw, 1.00)
    for sx in (-0.50, 0.50):
        place("custom_place_setting", din1_w(sx, -0.28, din_top), 10.0, 1.00)
        place("custom_place_setting", din1_w(sx,  0.28, din_top), 190.0, 1.00)
    place("wooden_bowl_01", din1_w(-0.12, 0.0, din_top), 12.0, 0.94)
    place("ceramic_vase_01", din1_w(0.18, 0.0, din_top), 25.0, 0.84)

    cred1_w = frame(-15.80, 2.20, F1, 180.0)
    place("modern_wooden_cabinet", cred1_w(), 180.0, 1.00)
    place("desk_lamp_arm_01", cred1_w(-0.78, 0.22, cred_top - 0.0885 * 0.78), 0.0, 0.78)
    place("standing_picture_frame_01", cred1_w(0.08, 0.0, cred_top), 165.0, 1.00)
    place("ceramic_vase_03", cred1_w(0.76, 0.0, cred_top), 0.0, 0.84)
    place("potted_plant_01", (-19.60, -2.80, F1), 30.0, 0.98)

    # 1F Right Café & Garden Lounge Wing (strictly behind recessed glass Y > -4.6!)
    din1_e = frame(15.60, -1.20, F1, -12.0)
    place("custom_dining_table", din1_e(), -12.0, 1.00)
    for dx, dy, cyaw in ((-0.54, -0.76, 168.0), (0.54, -0.76, 168.0), (-0.54, 0.76, -12.0), (0.54, 0.76, -12.0)):
        place("custom_dining_chair", din1_e(dx, dy), cyaw, 1.00)
    place("wooden_bowl_01", din1_e(0.0, 0.0, din_top), -12.0, 0.94)
    place("modern_arm_chair_01", (13.40, 2.80, F1), -120.0, 1.00)
    place("potted_plant_02", (19.00, 0.40, F1), -45.0, 0.96)

    # 1F Architectural Ceiling Pendants (scale=0.88 -> h=0.837 m; pos_z=3.840 -> clear=2.657 m >= 2.25 m, top_margin=0.146 m >= 0.08 m!)
    for lx, ly in ((-16.00, -3.50), (-3.10, -1.25), (3.10, -1.25), (15.60, -1.20)):
        place("modern_ceiling_lamp_01", (lx, ly, 3.840), 0.0, 0.88)

    # =========================================================================
    # 3. 2F WALKABLE GARDEN-TERRACE PAVILION, LOUNGE & WEST SHOW APARTMENT (F2 = 3.986 m)
    #    Walk route: (10.0,-8.35)->(8.6,-6.7)->terrace_2f_slide->(7.0,0.5)->(1.5,2.8)->(-6.6,2.6)->ISTAIR(-7.6,4.45)
    # =========================================================================
    # Iconic 2F Circular Glowing Right-Wing Garden Pavilion (`PAVILION_C = (14.80, -4.10, F2)`)!
    pav_f = frame(brg.PAVILION_C.x, brg.PAVILION_C.y, F2 - 0.008, -10.0)
    place("coffee_table_round_01", pav_f(), -10.0, 1.00)
    place("custom_lantern", pav_f(0.0, 0.0, tea_top), 0.0, 1.00)
    place("tea_set_01", pav_f(0.24, -0.18, tea_top), 20.0, 0.84)
    for a_deg in (35.0, 125.0, 215.0, 305.0):
        ar = math.radians(a_deg)
        place("custom_dining_chair", pav_f(1.06 * math.cos(ar), 1.06 * math.sin(ar)), a_deg + 80.0, 1.00)

    # 2F Terrace Outdoor Bistro Ensembles (West Terrace & Central Court Overlook)
    for bx, by, byaw in ((-15.20, -8.85, 16.0), (-1.40, -5.65, 4.0)):
        bf = frame(bx, by, F2 - 0.008, byaw)
        place("outdoor_bistro_set", bf(), byaw, 1.00)
        place("custom_lantern", bf(0.0, 0.0, 0.745), byaw, 0.98)

    # 2F East Garden-Terrace Interior Lounge (cleanly east of X=+11, north of Y=+0.5!)
    place("custom_curved_sofa", (15.40, 3.80, F2), -24.0, 1.00)
    t2_e = frame(15.00, 1.85, F2, -24.0)
    place("modern_coffee_table_01", t2_e(), 66.0, 1.00)
    place("book_set_01", t2_e(-0.18, 0.0, mct_top), -24.0, 0.88)
    place("ceramic_vase_02", t2_e(0.24, 0.0, mct_top), 0.0, 0.82)
    place("mid_century_lounge_chair", (12.60, 1.65, F2), 62.0, 1.00)
    place("potted_plant_01", (18.80, 2.20, F2), -50.0, 0.98)

    # 2F West Showcase Apartment (Living, Built-In Kitchen & Bedroom Suite)
    place("custom_curved_sofa", (-16.20, -2.05, F2), 18.0, 1.00)
    t2_w = frame(-16.00, -4.00, F2, 18.0)
    place("coffee_table_round_01", t2_w(), 18.0, 1.00)
    place("tea_set_01", t2_w(0.04, -0.04, tea_top), 24.0, 0.86)
    place("modern_arm_chair_01", (-13.50, -3.90, F2), -74.0, 1.00)
    place("mid_century_lounge_chair", (-18.60, -3.60, F2), 66.0, 1.00)
    place("potted_plant_01", (-19.60, -0.40, F2), 35.0, 0.96)

    # 2F Built-In Kitchen Counter Props (`L2_KITCHEN_POS`)
    k2 = frame(brg.L2_KITCHEN_POS[0], brg.L2_KITCHEN_POS[1], F2 + brg.KITCHEN_H, brg.L2_KITCHEN_YAW)
    place("custom_board", k2(-0.04, 0.0), brg.L2_KITCHEN_YAW, 1.00)
    place("wooden_bowl_01", k2(-0.88, -0.04), 14.0, 0.88)
    place("potted_plant_04", k2(0.88, 0.14), 25.0, 0.90)

    # 2F Rear-West Master Bed Suite (cleanly inside rear 2F glazing!)
    bed2 = frame(-13.80, 4.95, F2, 172.0)
    place("custom_platform_bed", bed2(), 172.0, 1.00)
    st2 = frame(-11.95, 4.70, F2, 172.0)
    place("side_table_01", st2(), 172.0, 1.00)
    place("desk_lamp_arm_01", st2(0.0, 0.18, 0.55066 - 0.0885 * 0.72), -8.0, 0.72)

    # 2F Architectural Ceiling Pendants (scale=0.86 -> h=0.818 m; pos_z=7.260 -> clear=2.456 m >= 2.25 m, top_margin=0.126 m >= 0.08 m!)
    for lx, ly in ((-16.00, -4.00), (15.00, 1.85)):
        place("modern_ceiling_lamp_01", (lx, ly, 7.260), 0.0, 0.86)

    # =========================================================================
    # 4. 3F WALKABLE SHOWCASE APARTMENTS & PANORAMIC BALCONY (F3 = 7.386 m)
    #    Walk route: (-6.8,1.5)->(-9.2,-1.6)->(-11.5,-4.6)->apt_3f_slide(-14.0,-7.3)->3F Balcony
    # =========================================================================
    # 3F West Showcase Living & Kitchen (cleanly west of walk path to apt_3f_slide!)
    place("custom_curved_sofa", (-18.00, -1.80, F3), 24.0, 1.00)
    t3_w = frame(-17.40, -3.65, F3, 24.0)
    place("coffee_table_round_01", t3_w(), 24.0, 1.00)
    place("tea_set_01", t3_w(0.04, -0.04, tea_top), 30.0, 0.86)
    place("book_set_01", t3_w(-0.26, 0.20, tea_top), 12.0, 0.86)
    place("modern_arm_chair_01", (-19.80, -3.40, F3), 72.0, 1.00)

    k3 = frame(brg.L3_KITCHEN_POS[0], brg.L3_KITCHEN_POS[1], F3 + brg.KITCHEN_H, brg.L3_KITCHEN_YAW)
    place("custom_board", k3(0.0, 0.0), brg.L3_KITCHEN_YAW, 1.00)
    place("ceramic_vase_02", k3(-0.85, 0.05), 0.0, 0.80)

    sh3 = frame(-11.60, 4.40, F3, -100.0)
    place("wooden_display_shelves_01", sh3(), -100.0, 1.00)
    place("book_set_01", sh3(0.01, -0.32, 0.7897), -10.0, 0.58)
    place("ceramic_vase_03", sh3(0.01, 0.25, 1.1646), 0.0, 0.72)

    # 3F Central Gallery Reading Nook & East Showcase Residence
    place("modern_arm_chair_01", (1.20, 4.35, F3), 162.0, 1.00)
    place("coffee_table_round_01", (2.60, 4.10, F3), 0.0, 0.98)
    place("potted_plant_01", (4.20, 4.65, F3), -30.0, 0.96)

    place("custom_curved_sofa", (15.60, -1.20, F3), -18.0, 1.00)
    t3_e = frame(15.20, -3.15, F3, -18.0)
    place("modern_coffee_table_01", t3_e(), 72.0, 1.00)
    place("ceramic_vase_01", t3_e(0.15, 0.0, mct_top), 0.0, 0.84)
    place("mid_century_lounge_chair", (12.80, -3.10, F3), 68.0, 1.00)

    din3_e = frame(15.60, 4.20, F3, -12.0)
    place("custom_dining_table", din3_e(), -12.0, 1.00)
    place("custom_dining_chair", din3_e(-0.50, -0.76), 168.0, 1.00)
    place("custom_dining_chair", din3_e( 0.50,  0.76), -12.0, 1.00)
    place("wooden_bowl_01", din3_e(0.0, 0.0, din_top), 10.0, 0.92)
    place("potted_plant_02", (19.20, 1.60, F3), -60.0, 0.94)

    # 3F Wrap-Around Balcony Bistro Sets (symmetric wide corner wings, clear of glazing & balustrade!)
    for bx, by, byaw in ((-18.80, -7.80, 26.0), (18.60, -7.85, -26.0)):
        bf = frame(bx, by, F3 - 0.008, byaw)
        place("outdoor_bistro_set", bf(), byaw, 1.00)
        place("custom_lantern", bf(0.0, 0.0, 0.745), byaw, 0.98)

    # =========================================================================
    # 5. 4F & 5F FURNISHED VISUAL SHOWCASE LEVELS BEHIND PLANAR `arch_glass`
    #    (Warm lit inhabited apartments across West, Center & East lobes — zero hollow shells!)
    # =========================================================================
    for lvl_i, zf in ((4, F4), (5, F5)):
        ang_off = (lvl_i - 4) * 8.0
        w_x = -16.00 if lvl_i == 4 else -14.80
        e_x =  16.00 if lvl_i == 4 else  15.00
        # West Showcase Living & Dining
        place("custom_curved_sofa", (w_x, -1.60, zf), 18.0 + ang_off, 1.00)
        place("coffee_table_round_01", (w_x + 0.30, -3.55, zf), 18.0, 0.98)
        place("modern_arm_chair_01", (w_x - 2.30, -3.20, zf), 68.0, 0.98)
        place("potted_plant_01", (w_x + 2.80, -3.60, zf), -25.0, 0.96)
        place("custom_dining_table", (w_x + 1.20, 4.20, zf), 12.0, 0.98)
        place("custom_dining_chair", (w_x + 1.20, 3.40, zf), 192.0, 1.00)

        # Central Atrium-View Conservatory Lounge
        place("custom_curved_sofa", (0.00, 4.10, zf), 0.0, 1.00)
        place("modern_coffee_table_01", (0.00, 2.55, zf), 90.0, 0.98)
        place("potted_plant_02", (-3.20, 3.80, zf), 40.0, 0.94)

        # East Showcase Living & Dining
        place("custom_curved_sofa", (e_x, -1.40, zf), -18.0 - ang_off, 1.00)
        place("coffee_table_round_01", (e_x - 0.30, -3.35, zf), -18.0, 0.98)
        place("mid_century_lounge_chair", (e_x + 2.30, -2.90, zf), -75.0, 0.98)
        place("custom_dining_table", (e_x - 1.20, 4.10, zf), -14.0, 0.98)
        place("custom_dining_chair", (e_x - 1.20, 3.30, zf), 166.0, 1.00)
        place("potted_plant_01", (e_x - 3.00, -3.10, zf), 32.0, 0.96)

    # =========================================================================
    # 6. LUSH 3D EXOLUNE BALCONY PLANTER FLORA ACROSS 2F..5F (~44 clusters!)
    # =========================================================================
    f_idx = 0
    for bed in planter_beds:
        pts_b = bed["points"]
        # Pick 2 lush flora clusters per trough (every other slot -> ~56 or ~42 balanced placements!)
        for bi, (bx, by, bz) in enumerate(pts_b):
            if bi == 1:
                continue  # 2 slots per trough -> keep 2 of every 3 (~37 lush balcony clusters -> ~180 total!)
            if f_idx % 3 == 2:
                f_idx += 1
                continue
            pid = GARDEN_FLORA[f_idx % len(GARDEN_FLORA)]
            sc = 0.64 + 0.06 * (f_idx % 4)
            yaw = (f_idx * 47.0) % 360.0
            place(pid, (bx, by, bz - 0.015), yaw, sc)
            f_idx += 1

    # =========================================================================
    # Directional Sky Visibility, AO & Warm Lamp Probes for CITYLIB1 Instancing
    # =========================================================================
    lamps = []
    for lvl in range(5):
        zl = brg.CEIL_Z[lvl] - 0.40
        for lx, ly, lpow in [
            (-16.0, -2.5, 4.6), (-3.0, -1.5 if lvl == 0 else 4.5, 4.8),
            (  3.0, -1.5 if lvl == 0 else 4.5, 4.8), (15.5, -1.5, 4.6),
        ]:
            lamps.append((Vector((lx, ly, zl)), lpow))
    lamps.append((Vector((brg.PAVILION_C.x, brg.PAVILION_C.y, brg.CEIL_Z[1] - 0.40)), 5.4))

    sky_dirs = []
    for k in range(16):
        z = (k + 0.5) / 16.0
        r = math.sqrt(max(0.0, 1.0 - z * z))
        a = k * 2.399963229728653
        sky_dirs.append(Vector((r * math.cos(a), r * math.sin(a), z)))

    for p in placements:
        is_garden = p["prop"].startswith("garden_")
        offset = -0.70 if p["prop"] == "modern_ceiling_lamp_01" else 0.40
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, offset * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = arch_bvh.ray_cast(origin, d, 24.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.6) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.46 + 0.54 * (ao_sum / len(sky_dirs))))
        warm = 0.0
        if not is_garden:
            for lpos, lpow in lamps:
                vec = lpos - origin
                dist = vec.length
                if dist < 11.0 and abs(lpos.z - origin.z) < 3.2:
                    hit, _, _, hdist = arch_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                    occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                    warm += occ * lpow / (1.0 + 0.28 * dist * dist)
        else:
            warm = 0.20
            sky_vis = max(sky_vis, 0.72)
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
    deps = bpy.context.evaluated_depsgraph_get()
    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    # Build combined opaque BVH for accurate sky/lamp probing
    verts, faces = [], []
    for o in arch_objs:
        if any(m and m.get("city_material") in ("arch_glass", "arch_water") for m in o.data.materials):
            continue
        o.data.calc_loop_triangles()
        M = o.matrix_world
        base = len(verts)
        verts.extend(M @ v.co for v in o.data.vertices)
        faces.extend((tri.vertices[0] + base, tri.vertices[1] + base, tri.vertices[2] + base) for tri in o.data.loop_triangles)
    arch_bvh = BVHTree.FromPolygons(verts, faces, all_triangles=True)

    src_json_p = a.arch / "source.json"
    src = json.loads(src_json_p.read_text(encoding="utf8")) if src_json_p.exists() else {}
    planter_beds = src.get("planter_beds") or []

    placements = build_prop_placements(arch_bvh, planter_beds)
    if not (130 <= len(placements) <= 185):
        raise ValueError(f"Prop count {len(placements)} outside [130, 185] gate!")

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

    # Import prepared CC0 props into scene for furnished_contacts.py & Cycles review.png!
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
            gc.collect()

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
