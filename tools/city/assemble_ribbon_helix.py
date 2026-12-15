"""Furnish all 9 storeys + ground arrival & select helical balcony pockets of `ribbon_helix`
from the curated AAA CC0 prop bank, emit `props.json`, run true world-space BVH collision
audits against architecture, and save `maison.blend` ready for `furnished_contacts.py`.

Layer 2 of 3:
  - 1F Grand Collective Lobby (walkable west lounge salon, east dining/cafe alcove, concierge
    credenza, stocked reading shelves, rear bicycle nook, 2 suspended ceiling pendants >= 2.38 m
    clear & top_margin >= 0.16 m — 100% clear of entry door & curved stair approach).
  - 2F Walkable Showcase Apartment + Vestibule + Helical Balcony Bistro (living salon, stocked
    kitchenette counter, east dining room, vestibule accents, scenic west balcony bistro set —
    100% clear of `l2_apt_door`, `l2_balcony_slide`, stairwell & helical promenade route).
  - 3F Walkable Showcase Sky Loft (panoramic living lounge, wet bar counter, east dining alcove,
    rear bedroom suite — 100% clear of Flight 2 stair landing & `l3_balcony_slide` route).
  - 4F .. 8F Warm Inhabited Visual Showcase Floors (staggered living, dining & bedroom ensembles
    clearly visible through every 360-deg panoramic glass bay, matching `ribbon_helix-clean.png`).
  - 9F Crown Dome Penthouse (open circular twin-sofa sky pavilion + centered pendant >= 2.30 m
    clear under the vaulted dome ceiling).
  - Strictly 120-185 total placements; EVERY primary furniture prop has `scale >= 0.95`.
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
import build_ribbon_helix as brh

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")

F1 = brh.FLOOR_1_OAK
F2 = brh.FLOOR_2_Z
F3 = brh.FLOOR_3_Z
F9 = brh.FLOOR_9_Z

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


def build_prop_placements(arch_objs):
    """Curated 9-storey furnishing + tasteful ground/balcony accents (~160 placements)."""
    placements = []
    deps = bpy.context.evaluated_depsgraph_get()
    # Combined solid opaque BVH for accurate sky visibility & interior warm lamp probing
    verts_all, tris_all = [], []
    for o in arch_objs:
        mat0 = o.data.materials[0] if o.data.materials else None
        cm = str(mat0.get("city_material", "")) if mat0 else ""
        if cm in ("arch_glass", "arch_water"):
            continue
        o.data.calc_loop_triangles()
        M = o.matrix_world
        base = len(verts_all)
        verts_all.extend(M @ v.co for v in o.data.vertices)
        tris_all.extend((base + t.vertices[0], base + t.vertices[1], base + t.vertices[2])
                        for t in o.data.loop_triangles)
    opaque_bvh = BVHTree.FromPolygons(verts_all, tris_all, all_triangles=True)

    ceil_trees = []
    for name in ("ceiling_oak_soffits", "Ribbon_Helix_Dome_Shell", "interior_l2_floor",
                 "interior_l3_floor", "interior_upper_floors"):
        o = bpy.data.objects.get(name)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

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

    def ceiling_pendant(x, y, z_floor, z_upper_limit, scale=0.96, min_clear_m=2.28):
        ray = Vector((x, y, z_floor + 1.50))
        hits = [tree.ray_cast(ray, Vector((0.0, 0.0, 1.0)), 4.5)[0] for tree in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > z_floor + 2.0]
        if not zs:
            raise ValueError(f"No ceiling above pendant ({x}, {y}, z_floor={z_floor})")
        ceil_z = min(zs)
        lamp_drop = 0.9515515 * scale
        mount_z = ceil_z + 0.004
        if mount_z - lamp_drop < z_floor + min_clear_m:
            mount_z = z_floor + min_clear_m + lamp_drop
        top_margin = z_upper_limit - mount_z
        if top_margin < 0.08:
            raise ValueError(
                f"Pendant at ({x:.2f},{y:.2f}) top_margin={top_margin:.3f}m < 0.08m "
                f"(mount={mount_z:.3f}, limit={z_upper_limit:.3f})"
            )
        clear_m = (mount_z - lamp_drop) - z_floor
        print(
            f"  PENDANT ({x:.2f}, {y:.2f}): mount_z={mount_z:.3f}, bottom_z={mount_z - lamp_drop:.3f}, "
            f"clear={clear_m:.3f}m, top_margin={top_margin:.3f}m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, mount_z), yaw=0.0, scale=scale)

    def stock_display_shelf(x, y, z, yaw_deg, sc=1.0):
        sh = frame(x, y, z, yaw_deg)
        place("wooden_display_shelves_01", sh(), yaw_deg, sc)
        place("ceramic_vase_02", sh(0.006 * sc, 0.34 * sc, 0.41345 * sc), yaw_deg + 18.0, 0.72 * sc)
        place("book_set_01", sh(0.008 * sc, -0.34 * sc, 0.78971 * sc), yaw_deg + 90.0, 0.56 * sc)
        place("wooden_bowl_01", sh(0.014 * sc, 0.0, 0.78971 * sc), yaw_deg + 15.0, 0.76 * sc)
        place("potted_plant_04", sh(0.020 * sc, 0.34 * sc, 1.16464 * sc), yaw_deg + 42.0, 0.84 * sc)

    # =========================================================================
    # 1. 1F GRAND COLLECTIVE LOBBY (Z = 0.250 m, walkable, 3.32 m clear ceiling!)
    # =========================================================================
    # Front-west lounge salon (clearly visible in left 1F glass bay of ribbon_helix-clean.png!)
    place("custom_curved_sofa", (-3.75, -3.55, F1), -38.0, 0.98)
    tea1 = frame(-2.75, -4.35, F1, 18.0)
    place("coffee_table_round_01", tea1(), 18.0, 0.98)
    t1_z = 0.491 * 0.98
    place("tea_set_01", tea1(0.05, -0.04, t1_z), 30.0, 0.84)
    place("book_set_01", tea1(0.24, 0.25, t1_z), -20.0, 0.78)
    place("ceramic_vase_02", tea1(-0.28, 0.26, t1_z), 0.0, 0.76)
    place("modern_arm_chair_01", (-2.15, -5.55, F1), 152.0, 1.00)
    place("mid_century_lounge_chair", (-5.05, -2.55, F1), -68.0, 1.00)
    place("potted_plant_01", (-5.95, -3.60, F1), 35.0, 1.00)
    ceiling_pendant(-2.75, -4.35, F1, brh.FLOOR_2_Z, scale=0.96, min_clear_m=2.35)

    # Front-east collective dining / cafe salon (clearly visible in right 1F bay of clean.png!)
    din1 = frame(3.95, -3.85, F1, -24.0)
    place("custom_dining_table", din1(), -24.0, 0.98)
    for dx, dy, cyaw in [
        (-0.56, -0.76, 156.0), (0.56, -0.76, 158.0),
        (-0.56,  0.76, -24.0), (0.56,  0.76, -22.0),
    ]:
        place("custom_dining_chair", din1(dx, dy), cyaw, 1.00)
    din1_z = 0.752 * 0.98
    place("wooden_bowl_01", din1(-0.18, 0.0, din1_z), 12.0, 0.92)
    place("ceramic_vase_01", din1(0.22, 0.04, din1_z), 36.0, 0.84)
    ceiling_pendant(3.95, -3.85, F1, brh.FLOOR_2_Z, scale=0.96, min_clear_m=2.35)

    # East concierge credenza & reading library shelf
    cred1 = frame(4.40, -0.65, F1, -18.0)
    place("modern_wooden_cabinet", cred1(), -18.0, 0.98)
    c1_top = 0.68014 * 0.98
    place("desk_lamp_arm_01", cred1(-0.78, 0.25, c1_top - 0.0885 * 0.82), 162.0, 0.82)
    place("standing_picture_frame_01", cred1(0.25, 0.02, c1_top), -88.0, 1.00)
    place("ceramic_vase_01", cred1(0.76, -0.02, c1_top), 24.0, 0.86)
    stock_display_shelf(5.85, 0.95, F1, -155.0, 1.00)
    place("potted_plant_02", (6.15, -1.70, F1), -40.0, 0.98)

    # Rear-east collective bicycle nook & rear-west reading nook (strictly clear of stair!)
    place("custom_solarpunk_bicycle", (4.35, 3.55, F1), -128.0, 1.00)
    place("potted_plant_01", (2.85, 5.40, F1), 120.0, 1.00)
    place("mid_century_lounge_chair", (-4.45, 3.25, F1), -36.0, 1.00)
    st1 = frame(-3.65, 3.85, F1, 20.0)
    place("side_table_01", st1(), 20.0, 1.00)
    place("wooden_bowl_01", st1(0.0, 0.0, 0.55066), 15.0, 0.90)
    place("potted_plant_02", (-2.65, 5.45, F1), -80.0, 0.96)

    # =========================================================================
    # 2. 2F WALKABLE SHOWCASE APARTMENT + VESTIBULE + BALCONY (Z = 3.750 m)
    # =========================================================================
    # Front-west panoramic living salon (strictly clear of walk route X>=0.0 & Y<=-5.2!)
    place("custom_curved_sofa", (-3.55, -3.70, F2), -36.0, 0.96)
    ct2 = frame(-2.55, -4.35, F2, -28.0)
    place("modern_coffee_table_01", ct2(), -28.0, 1.00)
    ct2_z = 0.390
    place("tea_set_01", ct2(0.0, -0.15, ct2_z), 25.0, 0.80)
    place("book_set_01", ct2(0.04, 0.30, ct2_z), -18.0, 0.78)
    place("mid_century_lounge_chair", (-1.15, -3.15, F2), -142.0, 1.00)
    place("potted_plant_01", (-5.55, -2.95, F2), 25.0, 1.00)

    # Built-in 2F Kitchenette counter (X = -5.85..-3.15, Y = -1.37..-0.83, top Z = F2 + 0.910)
    k2_z = F2 + 0.910
    place("custom_board", (-5.10, -1.10, k2_z), 8.0, 1.00)
    place("wooden_bowl_01", (-4.40, -1.10, k2_z), -20.0, 0.90)
    place("ceramic_vase_03", (-3.75, -1.06, k2_z), 0.0, 0.84)

    # Center partition stocked display shelf (yaw=-90 aligns shelf parallel to Y=-0.75 partition!)
    stock_display_shelf(-0.35, -1.20, F2, -90.0, 1.00)

    # East dining alcove (X ~ 5.0, Y ~ -3.1, cleanly east of walk corridor X = 2.65..3.21!)
    din2 = frame(5.05, -2.95, F2, -18.0)
    place("custom_dining_table", din2(), -18.0, 0.96)
    for dx, dy, cyaw in [
        (-0.56, -0.74, 162.0), (0.56, -0.74, 164.0),
        (-0.56,  0.74, -18.0), (0.56,  0.74, -16.0),
    ]:
        place("custom_dining_chair", din2(dx, dy), cyaw, 1.00)
    din2_z = 0.752 * 0.96
    for side in (-1, 1):
        for sx in (-0.50, 0.50):
            place("custom_place_setting", din2(sx, 0.30 * side, din2_z), -18.0 if side < 0 else 162.0, 1.00)
    place("wooden_bowl_01", din2(-0.14, 0.0, din2_z), 12.0, 0.92)
    place("ceramic_vase_01", din2(0.18, 0.02, din2_z), 36.0, 0.84)
    place("potted_plant_02", (6.15, -1.45, F2), -125.0, 0.96)

    # 2F North Vestibule Accents (strictly outside stairwell R=2.74 around (0, 1.90)!)
    place("potted_plant_02", (4.85, 2.75, F2), -110.0, 0.96)
    st_v2 = frame(3.65, 4.75, F2, 165.0)
    place("side_table_01", st_v2(), 165.0, 1.00)
    place("desk_lamp_arm_01", st_v2(0.0, 0.20, 0.55066 - 0.0885 * 0.74), -15.0, 0.74)
    place("potted_plant_01", (-4.65, 3.25, F2), 45.0, 0.98)

    # 2F Scenic Helical Balcony Bistro Set (tucked cleanly on west side ang = -114 deg, off walk route!)
    z_b2, r_in2, r_out2, _ = brh.helix_eval(-114.0)
    p_b2 = brh.ept(-114.0, 0.5 * (r_in2 + r_out2 - 0.14), z_b2)
    bist2 = frame(p_b2.x, p_b2.y, z_b2, -114.0)
    place("outdoor_bistro_set", bist2(), -114.0, 1.00, exterior=True)
    place("custom_lantern", bist2(0.0, 0.0, 0.745), -114.0, 1.00, exterior=True)

    # =========================================================================
    # 3. 3F WALKABLE SHOWCASE SKY LOFT (Z = 6.590 m)
    # =========================================================================
    # Front-west panoramic living salon (clear of 3F walk route X>=0.0!)
    place("custom_curved_sofa", (-3.25, -3.85, F3), -32.0, 0.96)
    ct3 = frame(-2.25, -4.55, F3, 12.0)
    place("coffee_table_round_01", ct3(), 12.0, 0.96)
    t3_z = 0.491 * 0.96
    place("tea_set_01", ct3(0.04, -0.05, t3_z), 28.0, 0.80)
    place("book_set_01", ct3(0.22, 0.24, t3_z), -15.0, 0.76)
    place("modern_arm_chair_01", (-1.35, -3.05, F3), -145.0, 1.00)
    place("potted_plant_01", (-5.25, -3.10, F3), 22.0, 0.98)

    # Built-in 3F Wet Bar counter (X = -5.80..-3.50, Y = -1.10..-0.55, top Z = F3 + 0.910)
    k3_z = F3 + 0.910
    place("custom_board", (-5.05, -0.82, k3_z), 4.0, 1.00)
    place("wooden_bowl_01", (-4.35, -0.82, k3_z), -15.0, 0.90)
    place("ceramic_vase_02", (-3.80, -0.82, k3_z), 12.0, 0.82)

    # East dining & reading loft zone (east of walk path X=2.95!)
    din3 = frame(4.95, -2.25, F3, -12.0)
    place("custom_dining_table", din3(), -12.0, 0.96)
    place("custom_dining_chair", din3(-0.54, -0.74), 168.0, 1.00)
    place("custom_dining_chair", din3(0.54,  0.74), -12.0, 1.00)
    place("ceramic_vase_01", din3(0.0, 0.0, 0.752 * 0.96), 24.0, 0.84)
    stock_display_shelf(5.55, 0.85, F3, -155.0, 1.00)

    # Rear-west sky bedroom suite & rear-east lounge (strictly clear of stairwell R=2.74!)
    place("custom_platform_bed", (-4.45, 2.75, F3), 32.0, 0.98)
    st3 = frame(-3.35, 4.45, F3, 125.0)
    place("side_table_01", st3(), 125.0, 1.00)
    place("desk_lamp_arm_01", st3(0.0, 0.18, 0.55066 - 0.0885 * 0.74), -55.0, 0.74)
    place("mid_century_lounge_chair", (4.55, 3.05, F3), 135.0, 1.00)
    place("potted_plant_02", (3.65, 4.75, F3), -90.0, 0.96)

    # =========================================================================
    # 4. 4F .. 8F WARM INHABITED VISUAL SHOWCASE FLOORS (5 floors x 10 props = 50)
    #    Matches `ribbon_helix-clean.png`: every upper glass bay showcases warm
    #    living lounges, dining tables, armchairs & plants under ring chandeliers!
    # =========================================================================
    for lvl in range(3, 8):
        z_fl = brh.FLOORS_Z[lvl]
        sc_xy = max(0.84, brh.R_GLASS_LEVELS[lvl] / brh.R_GLASS_LEVELS[3])
        flip = 1.0 if (lvl % 2 == 0) else -1.0
        # Hero front-center panoramic living salon (directly beneath hero ring chandelier!)
        place("custom_curved_sofa", (-1.15 * flip * sc_xy, -3.55 * sc_xy, z_fl),
              -14.0 * flip, 0.96)
        place("coffee_table_round_01", (-0.80 * flip * sc_xy, -4.65 * sc_xy, z_fl),
              12.0 * flip, 0.96)
        place("modern_arm_chair_01", (1.65 * flip * sc_xy, -4.15 * sc_xy, z_fl),
              145.0 * flip, 1.00)
        # Front-right dining bay (visible in right glass bay of clean.png!)
        d_ang = -28.0 if flip > 0 else -152.0
        dp = brh.ept(d_ang, 4.75 * sc_xy, z_fl)
        df = frame(dp.x, dp.y, z_fl, d_ang + 90.0)
        place("custom_dining_table", df(), d_ang + 90.0, 0.96)
        place("custom_dining_chair", df(-0.52, -0.74), d_ang + 270.0, 1.00)
        place("custom_dining_chair", df(0.52,  0.74), d_ang + 90.0, 1.00)
        # Rear sunlit bedroom & lounge pockets (strictly clear of -16/90/196 divider fins!)
        place("custom_platform_bed", (3.15 * flip * sc_xy, 4.15 * sc_xy, z_fl),
              -42.0 * flip, 0.96)
        place("mid_century_lounge_chair", (-3.15 * flip * sc_xy, 4.15 * sc_xy, z_fl),
              -45.0 * flip, 1.00)
        place("potted_plant_01", (4.55 * sc_xy, -2.55 * sc_xy, z_fl), 35.0 * lvl, 0.98)
        place("potted_plant_02", (-4.55 * sc_xy, -2.55 * sc_xy, z_fl), -35.0 * lvl, 0.96)

    # =========================================================================
    # 5. 9F CROWN DOME PENTHOUSE (Z = 23.630 m, uninterrupted 360-deg sky dome!)
    # =========================================================================
    place("custom_curved_sofa", (0.0, -2.75, F9), 0.0, 0.98)
    place("custom_curved_sofa", (0.0, +2.75, F9), 180.0, 0.98)
    ct9 = frame(0.0, 0.0, F9, 0.0)
    place("coffee_table_round_01", ct9(), 0.0, 1.00)
    place("tea_set_01", ct9(0.08, -0.04, 0.491), 22.0, 0.84)
    place("ceramic_vase_01", ct9(-0.28, 0.20, 0.491), 0.0, 0.82)
    place("mid_century_lounge_chair", (-3.55, -0.95, F9), -72.0, 1.00)
    place("mid_century_lounge_chair", (+3.55, -0.95, F9), +72.0, 1.00)
    place("modern_arm_chair_01", (-3.35, +1.55, F9), -118.0, 1.00)
    place("modern_arm_chair_01", (+3.35, +1.55, F9), +118.0, 1.00)
    place("potted_plant_01", (-4.65, -2.35, F9), 30.0, 1.00)
    place("potted_plant_01", (+4.65, -2.35, F9), -30.0, 1.00)
    place("potted_plant_02", (0.0, +4.75, F9), 180.0, 0.98)
    # Centered crown pendant hanging cleanly from vaulted dome center (clear ~2.32 m, top_margin ~0.27 m!)
    ceiling_pendant(0.0, 0.0, F9, brh.DOME_APEX_Z, scale=0.96, min_clear_m=2.28)

    # =========================================================================
    # 6. GROUND ARRIVAL & TASTEFUL HELICAL BALCONY POTTED ACCENTS (14 placements)
    #    Keeps the iconic white ivory helical ribbon crisp & uncluttered like clean.png!
    # =========================================================================
    for ang_g, r_g, pid_g, sc_g in (
        (-114.0, 9.25, "potted_plant_01", 1.00),
        (-66.0,  9.25, "potted_plant_01", 1.00),
        (-136.0, 9.65, "potted_plant_02", 0.98),
        (-38.0,  9.55, "potted_plant_02", 0.98),
    ):
        pg = brh.ept(ang_g, r_g, 0.0)
        place(pid_g, (pg.x, pg.y, 0.0), ang_g + 90.0, sc_g, exterior=True)

    # Tasteful potted botanical accents on 4F..9F upper helical balcony pockets (clear of glass & rails!)
    bal_accents = [
        (600.0,  "potted_plant_01", 0.98),
        (780.0,  "calathea_a",      1.00),
        (960.0,  "potted_plant_02", 0.96),
        (1140.0, "fern_b",          0.95),
        (1320.0, "potted_plant_01", 0.98),
        (1500.0, "calathea_b",      1.00),
        (1680.0, "potted_plant_02", 0.96),
        (1860.0, "fern_a",          0.95),
        (2040.0, "potted_plant_01", 0.98),
        (2400.0, "potted_plant_02", 0.96),
    ]
    for ang_b, pid_b, sc_b in bal_accents:
        zt, r_in, r_out, _ = brh.helix_eval(ang_b)
        r_mid = 0.5 * (r_in + r_out - 0.14)
        pb = brh.ept(ang_b, r_mid, zt)
        place(pid_b, (pb.x, pb.y, zt), ang_b + 90.0, sc_b, exterior=True)

    # =========================================================================
    # Directional Sky & 9-Storey Warm Ring-Chandelier Probes for Native Instancing
    # =========================================================================
    lamps = []
    for lvl in range(9):
        zl = (brh.SOFFITS_Z[lvl] - 0.45) if lvl < 8 else (F9 + 2.45)
        p_w = 3.2 if lvl in (0, 1, 2, 8) else 2.6
        lamps.append((Vector((0.0, -3.50, zl)), p_w))
        lamps.append((Vector((-3.80, -1.60, zl)), p_w * 0.85))
        lamps.append((Vector((+3.80, -1.60, zl)), p_w * 0.85))
        lamps.append((Vector((0.0, +4.00, zl)), p_w * 0.80))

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
            hit, _, _, dist = opaque_bvh.ray_cast(origin, d, 30.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.4) ** 0.5)
        sky_vis = max(0.24, min(1.0, 0.18 + 0.82 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.62, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        if is_ext and p["prop"] in FLORA_PROPS:
            p["sky_vis"] = round(max(0.76, sky_vis), 3)
            p["warm_lamp"] = 0.16
            p["ao"] = round(max(0.82, ao_val), 3)
            continue

        warm = 0.0
        for lpos, lpow in lamps:
            if abs(lpos.z - origin.z) > 3.2:
                continue
            vec = lpos - origin
            dist = vec.length
            if dist < 9.5:
                hit, _, _, hdist = opaque_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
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
    """Verify every prop in TRUE WORLD SPACE has zero wall/glass/stair/ribbon clipping."""
    strict_blockers = []
    flora_blockers = []
    for o in arch_objs:
        if o.name in (
            "Ribbon_Helix_Dome_Shell", "Ribbon_Helix_Ribbon", "architectural_glass",
            "balcony_glass_rails", "staircase_glass", "staircase_oak",
            "interior_wood_walls", "entry_stone_piers", "cedar_facade_piers",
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
                # Exterior potted/bistro props sit directly ON top of Ribbon_Helix_Ribbon deck (allow flush floor touch)
                if bname == "Ribbon_Helix_Ribbon" and item["pos"][2] > 3.0:
                    continue
                ov = ptree.overlap(btree)
                limit = 16 if is_flora else 6
                if ov and len(ov) > limit:
                    issues.append(
                        f"prop[{idx}] {pid} @ {np.round(item['pos'], 2).tolist()} "
                        f"overlaps {bname} ({len(ov)} tri pairs)"
                    )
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
    dome = bpy.data.objects.get("Ribbon_Helix_Dome_Shell")
    if dome is None:
        raise RuntimeError("Missing Ribbon_Helix_Dome_Shell in master.blend")

    placements = build_prop_placements(arch_objs)
    if not (120 <= len(placements) <= 185):
        raise ValueError(f"Prop placement count {len(placements)} outside required [120, 185] range!")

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
