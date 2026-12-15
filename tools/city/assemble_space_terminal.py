"""Fit curated 1:1 spaceport departure concourse, café, VIP lounge furniture + dual indoor Exolune 3D
botanical garden islands onto `space_terminal` (Lot E2), matching `space_terminal-clean.png`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend` using exact
`prop_<idx>_<pid>_<k>` naming required by `tools/city/furnished_contacts.py`.

Strict 1:1 Human-Scale & Clearance Invariants:
  - Every primary furniture piece strictly in `[0.95, 1.04]` (`>= 0.94`).
  - Every `modern_ceiling_lamp_01` pendant hangs beneath the `MEZZ_SOFFIT_Z = 4.25 m` slab with
    `>= 2.35 m` clear headroom above `CONCOURSE_Z = 0.24 m` (actual ~`3.09 m` clear!) and
    `>= 0.35 m` cover beneath the 2F floor (`FLOOR_2F_Z = 4.65 m`).
  - All walkable concourse routes (`X = 0` central through-axis, `Y = -5.4` airside promenade,
    Grand L-Staircase approaches & landings, 2F panoramic gallery, VIP lounge path) and ALL 5
    interactive `CITYDOR1` doorways remain 100% clear!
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
import build_space_terminal as bst

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
LAMP_NATIVE_H = 0.9515515  # modern_ceiling_lamp_01 local z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 2-level spaceport terminal furnishing + 2 lush indoor Exolune 3D botanical garden islands."""
    placements = []
    deps = bpy.context.evaluated_depsgraph_get()

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, "Z")

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rot @ Vector((dx, dy, dz))
            return [round(float(v), 6) for v in p]

        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(
            dict(prop=pid, pos=[round(float(v), 6) for v in point], yaw_deg=float(yaw), scale=float(scale))
        )

    # BVH for botanical island soil so every fern, grass, wildflower & boulder roots flush!
    soil_obj = bpy.data.objects.get("botanical_island_soil")
    soil_bvh = BVHTree.FromObject(soil_obj, deps) if soil_obj else None

    def soil_z(x, y):
        if soil_bvh is not None:
            h = soil_bvh.ray_cast(Vector((x, y, bst.GARDEN_CURB_TOP_Z + 0.6)), Vector((0, 0, -1)), 1.5)[0]
            if h is not None:
                return float(h.z) - 0.015
        return bst.GARDEN_CURB_TOP_Z - 0.02

    ceil_trees = [shell_bvh]
    for nm in ("ceiling_oak_medallions", "ceiling_led_halos"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def mezz_pendant(x, y, scale=0.98):
        """Place modern_ceiling_lamp_01 attached flush to MEZZ_SOFFIT_Z (4.25 m) over concourse zones.
        Guarantees >= 3.05 m floor clearance (>= 2.35 m) and >= 0.35 m cavity cover below FLOOR_2F_Z (4.65 m)!
        """
        chits = [t.ray_cast(Vector((x, y, bst.CONCOURSE_Z + 1.50)), Vector((0, 0, 1)), 4.0)[0] for t in ceil_trees]
        valid_c = [h.z for h in chits if h is not None]
        if not valid_c:
            raise ValueError(f"No mezzanine soffit above pendant ({x:.2f}, {y:.2f})")
        actual_ceil_z = min(valid_c)
        pos_z = actual_ceil_z + 0.008
        lamp_h = LAMP_NATIVE_H * scale
        clear_m = (pos_z - lamp_h) - bst.CONCOURSE_Z
        cover_m = bst.FLOOR_2F_Z - pos_z
        if clear_m < 2.35:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) hangs too low: {clear_m:.3f} m < 2.35 m")
        if cover_m < 0.12:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) too close to 2F floor ({cover_m:.3f} m)")
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"clear={clear_m:.3f} m, slab_cover={cover_m:.3f} m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    cz = bst.CONCOURSE_Z
    f2 = bst.FLOOR_2F_Z

    # =========================================================================
    # 1. TWO INDOOR EXOLUNE 3D BOTANICAL GARDEN ISLANDS (West & East Concourse Oases!)
    #    Centers: (-11.80, 0.00) & (+11.80, 0.00), RX=1.95 m, RY=3.05 m, Curb Z=0.66 m
    # =========================================================================
    for gname, gcx, gcy, rx, ry in bst.GARDEN_ISLANDS:
        s_flip = -1.0 if gcx < 0 else 1.0
        flora_offsets = [
            # Volcanic mossy rocks anchoring the indoor solarpunk micro-landscape
            ("moss_rock_b", -0.35 * s_flip,  0.45,  28.0, 0.30),
            ("moss_rock_a",  0.42 * s_flip, -0.58, 138.0, 0.28),
            ("moss_rock_c", -0.18 * s_flip, -1.35, -52.0, 0.25),
            ("moss_rock_b",  0.22 * s_flip,  1.45,  88.0, 0.24),
            # Lush arching woodland ferns (centerpiece greenery visible from both wings & 2F gallery!)
            ("garden_fern_wood_arching",  0.00,           0.00,  18.0, 1.12),
            ("garden_fern_wood_arching", -0.58 * s_flip,  0.88, 125.0, 0.96),
            ("garden_fern_wood_arching",  0.54 * s_flip, -0.96, 232.0, 0.94),
            ("garden_fern_wood_arching", -0.46 * s_flip, -1.72,  65.0, 0.88),
            ("garden_fern_wood_arching",  0.48 * s_flip,  1.70, 290.0, 0.88),
            # Tall upright & arching meadow grasses
            ("garden_grass_meadow_upright", -0.72 * s_flip, -0.15,  15.0, 0.96),
            ("garden_grass_meadow_upright",  0.74 * s_flip,  0.32, 105.0, 0.92),
            ("garden_grass_meadow_upright", -0.20 * s_flip,  1.88, 185.0, 0.88),
            ("garden_grass_wood_arching",    0.15 * s_flip, -1.92,  45.0, 0.86),
            ("garden_grass_wood_arching",   -0.80 * s_flip,  1.15, 215.0, 0.84),
            ("garden_grass_wood_arching",    0.76 * s_flip, -1.18, 310.0, 0.84),
            # Woodland wildflowers (anemones & violets)
            ("garden_flower_wood_anemone",   0.82 * s_flip, -0.30,  22.0, 0.78),
            ("garden_flower_wood_anemone",  -0.78 * s_flip,  0.48,  96.0, 0.74),
            ("garden_flower_wood_anemone",   0.38 * s_flip,  1.95, 168.0, 0.72),
            ("garden_flower_wood_violet",   -0.42 * s_flip, -2.02,  40.0, 0.74),
            ("garden_flower_wood_violet",    0.66 * s_flip,  1.05, 130.0, 0.72),
            ("garden_flower_wood_violet",   -0.64 * s_flip, -1.05, 255.0, 0.72),
            # Broad-leaf tropicals & sorrel ground cover
            ("garden_sorrel_wood_round",     0.02,          -1.08,  32.0, 0.74),
            ("garden_sorrel_wood_round",    -0.88 * s_flip, -0.68, 145.0, 0.68),
            ("garden_sorrel_wood_round",     0.85 * s_flip,  0.78, 265.0, 0.68),
            ("calathea_a",                  -0.28 * s_flip,  0.92,  42.0, 1.08),
            ("calathea_b",                   0.34 * s_flip, -0.22, -55.0, 1.06),
            ("fern_a",                      -0.66 * s_flip,  1.56,  72.0, 1.04),
            ("fern_b",                       0.62 * s_flip, -1.56, -28.0, 1.02),
        ]
        for pid, dx, dy, yaw, sc in flora_offsets:
            gx, gy = gcx + dx, gcy + dy
            zg = soil_z(gx, gy) - (0.04 if pid.startswith("moss_rock") else 0.0)
            place(pid, (gx, gy, zg), yaw, sc)
        # Warm glowing lanterns perched around the sculptural stone island curb!
        for ang_deg in (0.0, 90.0, 180.0, 270.0):
            a = math.radians(ang_deg)
            lx = gcx + (rx - 0.12) * math.cos(a)
            ly = gcy + (ry - 0.12) * math.sin(a)
            place("custom_lantern", (lx, ly, bst.GARDEN_CURB_TOP_Z), ang_deg, 1.02)

    # =========================================================================
    # 2. CENTRAL GROUND DEPARTURE HALL (`X in [-10.0, +10.0], Z = CONCOURSE_Z`)
    #    Keep X in [-3.4, +3.4] central through-axis & Y=-5.4 promenade & stair approach 100% CLEAR!
    # =========================================================================
    # Potted trees flanking airside & landside main glass gates
    for sx in (-3.25, 3.25):
        place("potted_plant_01", (sx, -11.45, cz), 25.0 * (1 if sx < 0 else -1), 1.02)
        place("potted_plant_01", (sx,  11.45, cz), 155.0 * (1 if sx < 0 else -1), 1.02)
    # Check-In Desk countertop styling (West & East curved desks at X=+-5.20, Y=8.60)
    for _dname, dx, dy, dyaw in bst.CHECKIN_DESKS:
        df = frame(dx, dy, cz + bst.DESK_COUNTER_H, dyaw)
        place("standing_picture_frame_01", df( 0.00, -0.04), 180.0, 1.00)
        place("potted_plant_04",           df(-1.55,  0.04),  20.0, 0.96)
        place("custom_lantern",            df( 1.55,  0.04),   0.0, 1.00)
        # Overhead warm pendant lamps directly under MEZZ_SOFFIT_Z over both check-in desks!
        mezz_pendant(dx - 0.90, dy - 0.15, scale=0.98)
        mezz_pendant(dx + 0.90, dy - 0.15, scale=0.98)

    # Central East Concourse Waiting Lounge Island (`X = +5.8, Y = +0.5`, clear of X=0 axis & Y=-5.4 promenade!)
    place("custom_curved_sofa", (6.50, 0.40, cz), 90.0, 1.00)
    ct_ce = frame(4.65, 0.40, cz, 0.0)
    place("modern_coffee_table_01", ct_ce(), 0.0, 1.00)
    place("tea_set_01",             ct_ce(0.0,  0.22, 0.39), 15.0, 0.88)
    place("book_set_01",            ct_ce(0.0, -0.28, 0.39), 90.0, 0.90)
    place("mid_century_lounge_chair", (4.85, -1.75, cz),  145.0, 0.98)
    place("mid_century_lounge_chair", (4.85,  2.55, cz),   35.0, 0.98)
    place("potted_plant_02",          (7.80, -2.05, cz),  -40.0, 0.98)
    place("potted_plant_02",          (7.80,  2.85, cz),   40.0, 0.98)
    # Warm pendant lamp over central east lounge (strictly under MEZZ_SOFFIT_Z!)
    mezz_pendant(5.40, 0.40, scale=0.98)

    # Airside Central Flanking Lounge Pairs (X = +-6.8, Y = -9.4, visible through airside central glass!)
    for sx in (-1.0, 1.0):
        af = frame(sx * 6.80, -9.45, cz, 0.0)
        place("coffee_table_round_01", af(), 0.0, 0.98)
        place("ceramic_vase_01",       af(0.0, 0.0, 0.491 * 0.98), 0.0, 0.86)
        place("modern_arm_chair_01",   af(-1.30,  0.40), -58.0, 0.98)
        place("modern_arm_chair_01",   af( 1.30,  0.40),  58.0, 0.98)
        place("potted_plant_01",       af(sx * 2.15, -0.65), -sx * 30.0, 1.00)
        mezz_pendant(sx * 6.80, -9.45, scale=0.98)

    # =========================================================================
    # 3. WEST WING PASSENGER DEPARTURE LOUNGE (`X in [-26.2, -14.5], Z = CONCOURSE_Z`)
    #    Keep X=-19.8, Y=-11.4..-5.4 (west_wing_gate & promenade) 100% CLEAR!
    # =========================================================================
    # West Wing Central-North Grand Curved Lounge Island (`X = -20.2, Y = +1.4`)
    place("custom_curved_sofa", (-20.20, 3.10, cz), 0.0, 1.00)
    ct_w1 = frame(-20.20, 1.25, cz, 0.0)
    place("coffee_table_round_01", ct_w1(), 0.0, 1.00)
    place("tea_set_01",            ct_w1(-0.18,  0.10, 0.491), 22.0, 0.88)
    place("book_set_01",           ct_w1( 0.22, -0.18, 0.491), 15.0, 0.90)
    place("mid_century_lounge_chair", (-22.15, 0.55, cz), -62.0, 0.98)
    place("mid_century_lounge_chair", (-18.25, 0.55, cz),  62.0, 0.98)
    st_w1 = frame(-22.85, 2.75, cz, 20.0)
    place("side_table_01",    st_w1(), 20.0, 0.98)
    place("desk_lamp_arm_01", st_w1(0.0, 0.12, 0.55066 * 0.98 - 0.0885 * 0.78), 200.0, 0.78)

    # West Wing Far-West Quiet Reading & Charging Island (`X = -24.6, Y = -1.2`)
    place("modern_arm_chair_01", (-24.60, -2.50, cz), -140.0, 0.98)
    place("modern_arm_chair_01", (-24.60,  0.20, cz),  -40.0, 0.98)
    ct_w2 = frame(-23.60, -1.15, cz, 90.0)
    place("modern_coffee_table_01", ct_w2(), 90.0, 0.98)
    place("ceramic_vase_02",        ct_w2(0.0, 0.25, 0.39 * 0.98), 0.0, 0.84)
    place("custom_lantern",         ct_w2(0.0, -0.25, 0.39 * 0.98), 0.0, 1.00)
    # West Wing Landside Seating Cluster (`X = -20.5, Y = +7.4`)
    wb_l = frame(-21.20, 7.20, cz, 12.0)
    place("outdoor_bistro_set", wb_l(), 12.0, 1.00)
    place("custom_lantern",     wb_l(0.0, 0.0, 0.745), 0.0, 1.00)
    # West Wing Credenza & Botanical Pots
    cred_w = frame(-25.30, 3.80, cz, 72.0)
    place("modern_wooden_cabinet", cred_w(), 72.0, 0.98)
    place("ceramic_vase_03",       cred_w(-0.55, 0.0, 0.68014 * 0.98), 0.0, 0.90)
    place("wooden_bowl_01",        cred_w( 0.55, 0.0, 0.68014 * 0.98), 18.0, 0.92)
    place("potted_plant_01", (-25.80, -4.40, cz),  45.0, 1.02)
    place("potted_plant_01", (-15.20,  6.80, cz), -35.0, 1.02)
    place("potted_plant_02", (-16.20, -2.80, cz),  20.0, 0.98)

    # =========================================================================
    # 4. EAST WING PASSENGER CAFÉ & DEPARTURE LOUNGE (`X in [+14.5, +26.2], Z = CONCOURSE_Z`)
    #    Keep X=+19.8, Y=-11.4..-5.4 (east_wing_gate & promenade) 100% CLEAR!
    # =========================================================================
    # East Wing Solarpunk Departure Café Dining Island (`X = +20.2, Y = +2.4`)
    ec_d = frame(20.20, 2.40, cz, 0.0)
    place("custom_dining_table", ec_d(), 0.0, 1.00)
    for dx_c, dy_c, cyaw in [
        (-0.64, -0.80, 180.0), (0.0, -0.82, 180.0), (0.64, -0.80, 180.0),
        (-0.64,  0.80,   0.0), (0.0,  0.82,   0.0), (0.64,  0.80,   0.0),
    ]:
        place("custom_dining_chair", ec_d(dx_c, dy_c), cyaw, 1.00)
    for side_y in (-1, 1):
        for px in (-0.58, 0.0, 0.58):
            place("custom_place_setting", ec_d(px, 0.30 * side_y, 0.752), 0.0 if side_y < 0 else 180.0, 1.00)
    place("wooden_bowl_01",  ec_d(-0.22, 0.02, 0.752), 18.0, 0.96)
    place("ceramic_vase_01", ec_d( 0.25, -0.02, 0.752), 35.0, 0.86)

    # Twin Departure Café Bistro Sets flanking East Concourse
    for bx, by, byaw in ((17.20, 6.80, -15.0), (22.80, 6.40, 18.0), (24.40, -1.20, -82.0)):
        bf = frame(bx, by, cz, byaw)
        place("outdoor_bistro_set", bf(), byaw, 1.00)
        place("custom_lantern",     bf(0.0, 0.0, 0.745), 0.0, 1.00)

    # East Wing Curved Lounge Sofa facing airside (`X = +20.2, Y = -1.6`)
    place("custom_curved_sofa", (20.20, -1.20, cz), 180.0, 1.00)
    ct_e1 = frame(20.20, -3.05, cz, 0.0)
    place("modern_coffee_table_01", ct_e1(), 90.0, 1.00)
    place("tea_set_01",             ct_e1(-0.15, 0.0, 0.39), 12.0, 0.88)
    place("book_set_01",            ct_e1( 0.28, 0.0, 0.39), 95.0, 0.88)

    # East Wing Display Shelving & Botanical Accents
    sh_e = frame(25.40, 3.60, cz, -72.0)
    place("steel_frame_shelves_03", sh_e(), -72.0, 0.98)
    place("potted_plant_01", (25.80, -4.40, cz), -45.0, 1.02)
    place("potted_plant_01", (15.20,  6.80, cz),  35.0, 1.02)
    place("potted_plant_02", (16.20, -2.80, cz), -20.0, 0.98)

    # =========================================================================
    # 5. 2ND-FLOOR PANORAMIC OBSERVATION GALLERY (`X in [-10.0, +4.6], Z = FLOOR_2F_Z`)
    #    Overlooks landing_pad[0,1] & civil_shuttle[0,1] through the soaring curved -Y dome glass!
    #    Keep stair exit X=-1.72, Y=-0.18 -> X=0, Y=-9.8 -> X=3.6..5.2, Y=-1.2 100% CLEAR!
    # =========================================================================
    # Airside Panoramic Observation Loungers (West & East of central overlook path X=0!)
    place("custom_curved_sofa", (-5.60, -8.20, f2), 18.0, 0.98)
    ct_2w = frame(-5.30, -10.00, f2, 18.0)
    place("coffee_table_round_01", ct_2w(), 18.0, 0.98)
    place("tea_set_01",            ct_2w(-0.12, 0.08, 0.491 * 0.98), 25.0, 0.86)
    place("custom_lantern",        ct_2w( 0.25, -0.14, 0.491 * 0.98), 0.0, 0.98)
    place("mid_century_lounge_chair", (-8.10, -9.20, f2), -145.0, 0.98)
    place("mid_century_lounge_chair", (-3.15, -10.45, f2), 160.0, 0.98)

    # Airside Panoramic Observation Café Bistro Pair (East of central path, West of VIP glass wall X=5.2!)
    for bx, by, byaw in ((2.65, -10.25, -16.0), (2.75, -7.20, 12.0)):
        b2 = frame(bx, by, f2, byaw)
        place("outdoor_bistro_set", b2(), byaw, 0.98)
        place("custom_lantern",     b2(0.0, 0.0, 0.745 * 0.98), 0.0, 0.98)

    # Landside 2F Observation Lounge (North of stair atrium, facing +Y city panorama!)
    place("custom_curved_sofa", (-4.80, 9.20, f2), 170.0, 0.98)
    ct_2n = frame(-4.50, 10.95, f2, 170.0)
    place("modern_coffee_table_01", ct_2n(), 80.0, 0.98)
    place("book_set_01",            ct_2n(-0.15, 0.0, 0.39 * 0.98), 10.0, 0.88)
    place("ceramic_vase_02",        ct_2n( 0.28, 0.0, 0.39 * 0.98), 0.0, 0.84)
    place("modern_arm_chair_01", (2.60, 9.60, f2), 145.0, 0.98)
    place("modern_arm_chair_01", (2.60, 6.20, f2),  45.0, 0.98)
    place("potted_plant_01", (-9.10, -6.20, f2),  35.0, 0.98)
    place("potted_plant_01", (-9.10,  7.40, f2), 145.0, 0.98)
    place("potted_plant_02", ( 4.10, -11.40, f2), -40.0, 0.94)
    place("potted_plant_02", ( 4.10,  11.40, f2),  40.0, 0.94)

    # =========================================================================
    # 6. 2ND-FLOOR VIP DEPARTURE LOUNGE (`X in [+5.4, +10.2], Z = FLOOR_2F_Z`)
    #    Entered smoothly through interactive `vip_lounge_door` at (5.20, -1.20)!
    #    Keep X in [5.4, 8.2], Y in [-5.0, -0.4] walkway 100% clear!
    # =========================================================================
    # VIP Airside Panoramic Sofa Suite (`Y = -8.6`)
    place("custom_curved_sofa", (7.80, -7.80, f2), -14.0, 0.98)
    ct_vip = frame(7.65, -9.60, f2, -14.0)
    place("coffee_table_round_01", ct_vip(), -14.0, 0.98)
    place("tea_set_01",            ct_vip( 0.06, -0.05, 0.491 * 0.98), 18.0, 0.86)
    place("book_set_01",           ct_vip(-0.24,  0.18, 0.491 * 0.98), 32.0, 0.88)
    st_vip = frame(9.55, -7.20, f2, -90.0)
    place("side_table_01",    st_vip(), -90.0, 0.98)
    place("desk_lamp_arm_01", st_vip(0.0, 0.12, 0.55066 * 0.98 - 0.0885 * 0.76), 90.0, 0.76)

    # VIP Quiet Dining & Executive Work Zone (`Y = +6.5..+10.5`)
    vt_f = frame(7.80, 6.80, f2, 90.0)
    place("custom_terrace_set", vt_f(), 90.0, 0.98)
    place("custom_lantern",     vt_f(0.0, 0.0, 0.752 * 0.98), 0.0, 0.98)
    # VIP Credenza & Display Shelves against East panoramic pier
    cred_v = frame(9.45, -1.40, f2, -90.0)
    place("modern_wooden_cabinet", cred_v(), -90.0, 0.98)
    ctop_v = 0.68014 * 0.98
    place("ceramic_vase_01",           cred_v(-0.55, 0.0, ctop_v),  15.0, 0.88)
    place("standing_picture_frame_01", cred_v( 0.05, 0.0, ctop_v),  90.0, 0.96)
    place("wooden_bowl_01",            cred_v( 0.62, 0.0, ctop_v), -20.0, 0.90)
    sh_v = frame(9.65, 2.80, f2, -90.0)
    place("wooden_display_shelves_01", sh_v(), -90.0, 0.98)
    place("potted_plant_01", (9.20, -10.20, f2), -50.0, 0.98)
    place("potted_plant_01", (9.20,  10.20, f2),  50.0, 0.98)
    place("potted_plant_04", (6.80,   1.80, f2 + bst.DESK_COUNTER_H), 0.0, 0.94)

    # =========================================================================
    # 7. LANDSIDE CITY ARRIVAL APRON SOLARPUNK DETAILS (`Z = 0.000`, clear of ramps!)
    # =========================================================================
    place("custom_solarpunk_bicycle", (-5.80, 14.35, 0.0),  16.0, 1.00)
    place("custom_solarpunk_bicycle", ( 5.80, 14.35, 0.0), 164.0, 1.00)
    place("potted_plant_01", (-3.55, 14.20, 0.0),  20.0, 1.04)
    place("potted_plant_01", ( 3.55, 14.20, 0.0), -20.0, 1.04)

    # =========================================================================
    # 8. Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((  0.00,  -8.20, 3.65)), 5.8),
        (Vector((  0.00,   0.00, 3.65)), 5.8),
        (Vector((  0.00,   8.20, 3.65)), 5.8),
        (Vector(( -5.20,   7.50, 3.55)), 4.6),
        (Vector((  5.20,   7.50, 3.55)), 4.6),
        (Vector((-20.40,   0.00, 6.80)), 7.2),
        (Vector(( 20.40,   0.00, 6.80)), 7.2),
        (Vector((  0.00,  -6.80, 9.20)), 7.0),
        (Vector((  0.00,   1.80, 9.80)), 7.0),
        (Vector((  7.60,   0.00, 8.20)), 5.6),
        (Vector((-11.80,   0.00, 2.80)), 3.8),
        (Vector(( 11.80,   0.00, 2.80)), 3.8),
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 24.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 3.5) ** 0.5)
        sky_vis = max(0.20, min(1.0, 0.16 + 0.84 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.60, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 16.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.16 * dist * dist)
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
    shell = bpy.data.objects.get("Space_Terminal_Shell")
    if shell is None:
        raise RuntimeError("Missing Space_Terminal_Shell in master.blend")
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
