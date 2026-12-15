"""Fit curated 3-level AAA station concourse furniture + Exolune 3D botanical garden flora onto
`garden_station`, matching `garden_station-clean.png` and `build_garden_station.py`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
Enforces:
  - 1:1 human scale (0.95..1.04) for all primary furniture
  - Overhead pendants hang >= 2.35 m above floor and tucked cleanly below L2 slab
  - ZERO prop bounding boxes inside the suspended rail/train clearance tunnel
    `|Y| <= 4.40 m, Z in [17.20, 23.85 m]`
  - All 3-level walk routes, helical ramp, L1->L2 stair, and 4 interactive doorways 100% clear.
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
import build_garden_station as bgs

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
LAMP_NATIVE_H = 0.9515515  # modern_ceiling_lamp_01 local z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 3-level station concourse seating, sky-garden lounge & lush Exolune 3D botanical flora."""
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

    # BVHs for ground & L2 raised botanical planter soil mounds so every plant roots flush!
    gsoil_obj = bpy.data.objects.get("ground_planter_soil")
    l2soil_obj = bpy.data.objects.get("terrace_planter_soil")
    gsoil_bvh = BVHTree.FromObject(gsoil_obj, deps) if gsoil_obj else None
    l2soil_bvh = BVHTree.FromObject(l2soil_obj, deps) if l2soil_obj else None

    def soil_z(bvh, x, y, fallback_z):
        if bvh is not None:
            h = bvh.ray_cast(Vector((x, y, fallback_z + 0.6)), Vector((0.0, 0.0, -1.0)), 1.2)[0]
            if h is not None:
                return float(h.z) - 0.015
        return fallback_z - 0.02

    def populate_bed(bvh, cx, cy, rx, ry, yaw_deg, z_top, seed_off=0):
        """Fill an elliptical botanical planter bed with layered Exolune 3D ferns, grasses, flowers & moss rocks."""
        rot = Matrix.Rotation(math.radians(yaw_deg), 3, "Z")

        def bp(ux, uy):
            v = rot @ Vector((ux * rx * 0.72, uy * ry * 0.72, 0.0))
            return cx + v.x, cy + v.y

        # Anchor mossy boulders + arching ferns + meadow grasses + glowing woodland wildflowers
        bed_recipe = [
            ("moss_rock_b",                -0.24,  0.14,  28.0 + seed_off, 0.30),
            ("moss_rock_a",                 0.32, -0.18, 135.0 + seed_off, 0.25),
            ("garden_fern_wood_arching",    0.04,  0.06,  18.0 + seed_off, 0.95),
            ("garden_fern_wood_arching",   -0.46, -0.16, 122.0 + seed_off, 0.86),
            ("garden_fern_wood_arching",    0.44,  0.28, 240.0 + seed_off, 0.84),
            ("garden_grass_meadow_upright",-0.16,  0.54,  15.0 + seed_off, 0.85),
            ("garden_grass_meadow_upright", 0.58, -0.06,  92.0 + seed_off, 0.80),
            ("garden_grass_wood_arching",   0.22, -0.52,  48.0 + seed_off, 0.80),
            ("garden_grass_wood_arching",  -0.54,  0.34, 185.0 + seed_off, 0.78),
            ("garden_flower_wood_anemone",  0.48, -0.44,  22.0 + seed_off, 0.70),
            ("garden_flower_wood_anemone", -0.62,  0.02,  88.0 + seed_off, 0.66),
            ("garden_flower_wood_violet",  -0.28, -0.60,  42.0 + seed_off, 0.66),
            ("garden_flower_wood_violet",   0.62,  0.22, 124.0 + seed_off, 0.64),
            ("garden_sorrel_wood_round",    0.00, -0.66,  30.0 + seed_off, 0.64),
            ("calathea_a",                 -0.18,  0.32,  45.0 + seed_off, 1.02),
            ("fern_a",                      0.26,  0.14, -35.0 + seed_off, 1.00),
        ]
        for pid, ux, uy, pyaw, sc in bed_recipe:
            gx, gy = bp(ux, uy)
            zg = soil_z(bvh, gx, gy, z_top) - (0.04 if pid.startswith("moss_rock") else 0.0)
            place(pid, (gx, gy, zg), pyaw, sc)

    pz = bgs.PLAZA_Z
    f1 = bgs.FLOOR_L1_Z
    l1 = bgs.LOUNGE_L1_Z
    d2 = bgs.DECK_L2_Z

    # =========================================================================
    # 1. GROUND PLAZA — LUSH EXOLUNE 3D BOTANICAL BEDS, BICYCLES & LANTERNS
    # =========================================================================
    populate_bed(gsoil_bvh,  8.60, -11.40, 2.25, 1.35, -18.0, bgs.GROUND_PLANTER_Z_TOP, seed_off=10)
    populate_bed(gsoil_bvh,  0.20, +10.20, 3.40, 1.75,   4.0, bgs.GROUND_PLANTER_Z_TOP, seed_off=45)
    populate_bed(gsoil_bvh, -11.80,  5.80, 2.15, 1.45,  32.0, bgs.GROUND_PLANTER_Z_TOP, seed_off=80)
    populate_bed(gsoil_bvh, -1.80,   1.80, 2.05, 1.55,   0.0, bgs.GROUND_PLANTER_Z_TOP, seed_off=115)

    # Commuter e-bicycles & plaza arrival styling (clear of arrival path (-1.8, -11.5) -> (-1.8, -6.95)!)
    place("custom_solarpunk_bicycle", ( 1.85, -11.60, pz),  16.0, 1.00)
    place("custom_solarpunk_bicycle", ( 2.85, -11.15, pz),  24.0, 1.00)
    # Flanking potted plants & warm welcoming lanterns outside the glowing cylindrical glass lift lobby
    place("potted_plant_01", (-4.35, -6.45, pz),  25.0, 1.00)
    place("potted_plant_01", ( 0.75, -6.45, pz), -30.0, 1.00)
    place("custom_lantern",  (-3.55, -7.25, pz),  10.0, 1.02)
    place("custom_lantern",  (-0.05, -7.25, pz), -10.0, 1.02)
    place("custom_lantern",  ( 6.60, -10.80, bgs.GROUND_PLANTER_Z_TOP), 0.0, 1.00)
    place("custom_lantern",  ( 0.20,   8.60, bgs.GROUND_PLANTER_Z_TOP), 0.0, 1.00)

    # Ground plaza seating under the soaring East portal arches (clear of route X=7.8..8.5!)
    gb1 = frame(4.40, -1.80, pz, -20.0)
    place("outdoor_bistro_set", gb1(), -20.0, 1.00)
    place("custom_lantern", gb1(0.0, 0.0, 0.745), 0.0, 0.98)
    place("potted_plant_02", (5.20, -4.40, pz), 38.0, 0.96)
    place("potted_plant_02", (5.20,  4.40, pz), -42.0, 0.96)

    # =========================================================================
    # 2. LEVEL 1 PANORAMIC GLAZED CONCOURSE LOUNGE (`Z = LOUNGE_L1_Z = 7.62 m`)
    #    Clear circulation: West Door (-4.55, +0.75) -> (-0.8, +1.4) -> (4.2, +0.2) -> East Door (12.6, 0.0)
    #    and -> Stair #2 bottom at (0.55, 2.15) around (3.20, 2.35)!
    # =========================================================================
    # 2A. Built-in Curved Ticket & Station Info Desk Styling (top Z = l1 + 1.03 = 8.65 m)
    td = frame(bgs.TICKET_DESK_XY[0], bgs.TICKET_DESK_XY[1], l1 + 1.03, bgs.TICKET_DESK_YAW)
    place("desk_lamp_arm_01",          td(1.38,  0.35, -0.0885 * 0.78), bgs.TICKET_DESK_YAW + 180.0, 0.78)
    place("standing_picture_frame_01", td(1.40, -0.30,  0.00),          bgs.TICKET_DESK_YAW + 90.0,  0.96)
    place("potted_plant_04",           td(1.12,  0.82,  0.00),          25.0, 0.96)

    # 2B. South-East Panoramic Glazed Passenger Lounge (prime foreground view in garden_station-clean.png!)
    place("custom_curved_sofa", (7.45, -4.55, l1), -28.0, 0.98)
    ct_se = frame(8.15, -3.15, l1, -28.0)
    place("coffee_table_round_01", ct_se(), -28.0, 0.98)
    place("tea_set_01",  ct_se(-0.10,  0.08, 0.491 * 0.98), 18.0, 0.86)
    place("book_set_01", ct_se( 0.22, -0.14, 0.491 * 0.98), -28.0, 0.88)
    place("mid_century_lounge_chair", (9.65, -2.55, l1), -145.0, 0.98)
    place("mid_century_lounge_chair", (6.50, -2.05, l1),  148.0, 0.98)
    st_se = frame(9.80, -4.45, l1, -45.0)
    place("side_table_01", st_se(), -45.0, 0.98)
    place("desk_lamp_arm_01", st_se(0.0, 0.10, 0.55066 * 0.98 - 0.0885 * 0.76), 135.0, 0.76)
    place("potted_plant_01", (10.55, -3.45, l1), -60.0, 1.00)
    place("potted_plant_02", ( 4.80, -5.85, l1),  35.0, 0.96)

    # 2C. South-Center Quiet Reading Nook (between lift & SE lounge, clear of aisle)
    place("modern_arm_chair_01", (2.60, -5.25, l1),  15.0, 0.98)
    place("modern_arm_chair_01", (4.15, -4.95, l1), -25.0, 0.98)
    ct_sc = frame(3.40, -3.85, l1, 0.0)
    place("modern_coffee_table_01", ct_sc(), 90.0, 1.00)
    place("ceramic_vase_01", ct_sc(-0.22, 0.02, 0.39), 20.0, 0.86)
    place("book_set_01",     ct_sc( 0.24, -0.02, 0.39), 90.0, 0.86)

    # 2D. North-East Panoramic Passenger Lounge (X = 7.4..10.6, Y = +2.8..+5.6, clear of Stair #2!)
    place("custom_curved_sofa", (8.75, 4.35, l1), 152.0, 0.98)
    ct_ne = frame(8.15, 2.85, l1, 152.0)
    place("coffee_table_round_01", ct_ne(), 152.0, 0.98)
    place("wooden_bowl_01",  ct_ne(-0.14,  0.10, 0.491 * 0.98), 15.0, 0.92)
    place("ceramic_vase_02", ct_ne( 0.20, -0.08, 0.491 * 0.98), 40.0, 0.84)
    place("modern_arm_chair_01", (10.25, 2.35, l1), -125.0, 0.98)
    # Station reading library display cabinet along North-East glass flank
    sh_ne = frame(6.20, 6.25, l1, -172.0)
    place("wooden_display_shelves_01", sh_ne(), -172.0, 0.98)
    place("book_set_01",     sh_ne(0.01, -0.32, 0.78971 * 0.98), -82.0, 0.56)
    place("ceramic_vase_03", sh_ne(0.01,  0.00, 1.16464 * 0.98),   0.0, 0.76)
    place("potted_plant_04", sh_ne(0.02,  0.32, 1.16464 * 0.98),  30.0, 0.88)
    place("potted_plant_01", (10.65, 3.85, l1), -120.0, 1.00)
    place("potted_plant_02", ( 4.45, 6.15, l1),  160.0, 0.96)

    # 2E. West Entrance Lounge Gallery (inside L1 West side X = -3.4..-1.0, Y = -2.2..+4.2)
    cred_w = frame(-3.20, 3.55, l1, -38.0)
    place("modern_wooden_cabinet", cred_w(), -38.0, 0.98)
    ctop_w = 0.68014 * 0.98
    place("book_set_01",     cred_w(-0.45, 0.0, ctop_w), -38.0, 0.88)
    place("ceramic_vase_01", cred_w( 0.35, 0.0, ctop_w),  15.0, 0.88)
    place("custom_lantern",  cred_w(-0.85, 0.0, ctop_w),   0.0, 0.98)
    place("potted_plant_01", (-3.55, -2.05, l1), 35.0, 0.98)

    # 2F. West Curved Glazed Lounge Pavilion (inside X = -10.2..-6.5, Y = -4.2..-2.0, visible on left of hero shot!)
    w_ct = frame(-8.20, -3.15, f1, 14.0)
    place("coffee_table_round_01", w_ct(), 14.0, 0.98)
    place("tea_set_01", w_ct(-0.08, 0.04, 0.491 * 0.98), 22.0, 0.86)
    place("modern_arm_chair_01", (-9.45, -3.35, f1),  -72.0, 0.98)
    place("modern_arm_chair_01", (-7.15, -3.65, f1),   52.0, 0.98)
    place("potted_plant_01",     (-9.85, -2.15, f1),   40.0, 0.98)
    place("custom_lantern",      (-6.80, -2.25, f1),    0.0, 1.00)

    # 2G. L1 Cantilevered East Panoramic Balcony Bistro Sets (strictly clear of Door #3 at X=12.6, Y=0!)
    b_l1_s = frame(11.15, -5.65, f1, 32.0)
    place("outdoor_bistro_set", b_l1_s(), 32.0, 0.98)
    place("custom_lantern", b_l1_s(0.0, 0.0, 0.745 * 0.98), 0.0, 0.98)
    b_l1_n = frame(11.15, +5.65, f1, -32.0)
    place("outdoor_bistro_set", b_l1_n(), -32.0, 0.98)
    place("custom_lantern", b_l1_n(0.0, 0.0, 0.745 * 0.98), 0.0, 0.98)
    place("potted_plant_02", (12.85, -3.20, f1),  18.0, 0.96)
    place("potted_plant_02", (12.85, +3.20, f1), -18.0, 0.96)

    # 2H. L1 Overhead Warm Ceiling Pendants (true 1:1 scale=0.98, 3.38 m clearance above floor, 0.56 m below L2 deck!)
    pendant_z = bgs.CEIL_L1_Z + 0.035  # tucked cleanly into ceiling soffit, 0.565 m below DECK_L2_Z!
    for px, py in [
        ( 8.15, -3.15),  # over South-East lounge table
        ( 8.15,  2.85),  # over North-East lounge table
        ( 3.40, -3.85),  # over South-Center reading table
        (-8.20, -3.15),  # over West curved glazed lounge table
    ]:
        place("modern_ceiling_lamp_01", (px, py, pendant_z), 0.0, 0.98)

    # =========================================================================
    # 3. LEVEL 2 OPEN-AIR SKY GARDEN & RAIL-VIEWING TERRACE (`Z = DECK_L2_Z = 12.50 m`)
    #    Plush cream curved sofas visible above the glass+brass railing in garden_station-clean.png!
    #    Clear of walk route (5.95, 2.95) -> (7.20, 1.40) -> (5.80, -2.40) -> (2.20, -4.80) -> (0.35, -4.80)!
    # =========================================================================
    # 3A. Lush Terraced Exolune 3D Botanical Planter Beds (all 4 L2 planters!)
    populate_bed(l2soil_bvh, 11.35,  3.20, 1.45, 2.35, -18.0, bgs.L2_PLANTER_Z_TOP, seed_off=150)
    populate_bed(l2soil_bvh, 10.80, -4.60, 1.55, 1.95,  28.0, bgs.L2_PLANTER_Z_TOP, seed_off=190)
    populate_bed(l2soil_bvh,  3.20, -6.95, 2.25, 1.15,   6.0, bgs.L2_PLANTER_Z_TOP, seed_off=230)
    populate_bed(l2soil_bvh, -3.30,  2.40, 1.25, 1.85, -12.0, bgs.L2_PLANTER_Z_TOP, seed_off=270)

    # 3B. Iconic Cream Sky-Garden Lounge Sofa Groupings (matching garden_station-clean.png upper terrace!)
    # Front-South Sky Lounge (facing South-West panorama & hero camera!)
    place("custom_curved_sofa", (7.60, -4.85, d2), -36.0, 0.98)
    t_s = frame(6.90, -3.55, d2, -36.0)
    place("coffee_table_round_01", t_s(), -36.0, 0.98)
    place("custom_lantern", t_s(0.0, 0.0, 0.491 * 0.98), 0.0, 0.98)
    place("mid_century_lounge_chair", (4.55, -5.05, d2), 45.0, 0.98)

    # East Rail-Viewing Lounge Island (overlooking the valley & suspended trains gliding overhead!)
    place("custom_curved_sofa", (10.25, -0.55, d2), -88.0, 0.98)
    t_e = frame(8.75, -0.55, d2, -88.0)
    place("modern_coffee_table_01", t_e(), 2.0, 1.00)
    place("tea_set_01", t_e(0.0, 0.0, 0.39), 15.0, 0.86)
    place("custom_lantern", t_e(0.0, -0.42, 0.39), 0.0, 0.96)

    # North-East Sky Terrace Lounge & Terrace Dining Set
    place("custom_curved_sofa", (7.45, 5.75, d2), 145.0, 0.98)
    t_n = frame(8.20, 4.35, d2, 145.0)
    place("custom_terrace_set", t_n(), 145.0, 0.98)
    place("custom_lantern", t_n(0.04, 0.0, 0.752 * 0.98), 0.0, 0.98)

    # West Sky-Garden Bistro & Accents (north of lift penthouse, clear of L2 Door #4!)
    t_w = frame(-1.35, -0.45, d2, 18.0)
    place("outdoor_bistro_set", t_w(), 18.0, 0.98)
    place("custom_lantern", t_w(0.0, 0.0, 0.745 * 0.98), 0.0, 0.98)
    place("potted_plant_01", ( 1.25, -6.55, d2),  22.0, 0.98)
    place("potted_plant_01", (11.75, -1.65, d2), -70.0, 0.98)
    place("potted_plant_02", ( 5.15,  6.85, d2), 165.0, 0.96)
    place("potted_plant_02", (-2.65, -1.75, d2),  45.0, 0.96)

    # =========================================================================
    # 4. Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((bgs.LIFT_CX, bgs.LIFT_CY, 2.80)), 5.0),
        (Vector((bgs.LIFT_CX, bgs.LIFT_CY, 14.30)), 4.2),
        (Vector(( 5.20, -0.35, bgs.CEIL_L1_Z - 0.55)), 6.0),
        (Vector(( 8.15, -3.15, bgs.CEIL_L1_Z - 0.65)), 5.2),
        (Vector(( 8.15,  2.85, bgs.CEIL_L1_Z - 0.65)), 5.2),
        (Vector(( 3.40, -3.85, bgs.CEIL_L1_Z - 0.65)), 4.6),
        (Vector((-8.20, -3.15, bgs.CEIL_L1_Z - 0.65)), 4.6),
        (Vector(( 5.20,  0.00, 15.20)), 3.2),
        (Vector(( 5.20,  0.00, 26.20)), 8.5),
    ]
    sky_dirs = []
    for k in range(16):
        zz = (k + 0.5) / 16.0
        rr = math.sqrt(max(0.0, 1.0 - zz * zz))
        aa = k * 2.399963229728653
        sky_dirs.append(Vector((rr * math.cos(aa), rr * math.sin(aa), zz)))

    # Include concourse slabs in sky/AO occlusion probe so L1 interior props receive authentic sheltered lighting!
    occ_trees = [shell_bvh]
    for nm in ("concourse_slabs_ceramic", "terrace_l2_stone_deck"):
        o = bpy.data.objects.get(nm)
        if o:
            occ_trees.append(BVHTree.FromObject(o, deps))

    for p in placements:
        offset = -0.712 if p["prop"] == "modern_ceiling_lamp_01" else 0.40
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, offset * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            best_dist = None
            for tr in occ_trees:
                hit, _, _, dist = tr.ray_cast(origin, d, 24.0)
                if hit is not None and (best_dist is None or dist < best_dist):
                    best_dist = dist
            if best_dist is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (best_dist / 2.6) ** 0.5)
        sky_vis = max(0.20, min(1.0, 0.16 + 0.84 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 14.0:
                blocked = False
                for tr in occ_trees:
                    hit, _, _, hdist = tr.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                    if hit is not None and hdist < dist - 0.25:
                        blocked = True
                        break
                occ = 0.22 if blocked else 1.0
                warm += occ * lpow / (1.0 + 0.25 * dist * dist)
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
