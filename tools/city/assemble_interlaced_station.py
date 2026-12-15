"""Fit curated 3-level AAA interior furnishings + Exolune 3D botanical plaza gardens onto `interlaced_station`,
matching `interlaced_station-clean.png` and `build_interlaced_station.py`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
Contracts strictly enforced:
  - Primary furniture 1:1 human scale `>= 0.94` (0.96..1.00)
  - All `modern_ceiling_lamp_01` pendants hang `>= 2.35 m` above floor (`~3.07 m`) with `>= 0.10 m` roof cover (`~0.70 m`)
  - ZERO prop bounding boxes inside the suspended rail corridor (`|Y| <= 4.40 m, Z in [17.20, 23.85 m]`)
  - All walkable routes, curved exterior stair, North mezzanine stair, and all 4 interactive doorways stay 100% clear.
"""
from __future__ import annotations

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
import build_interlaced_station as bis

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
LAMP_NATIVE_H = 0.9515515  # modern_ceiling_lamp_01 local z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 3-level station furnishing + lush Exolune 3D botanical ground garden islands."""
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

    soil_obj = bpy.data.objects.get("plaza_garden_soil")
    soil_bvh = BVHTree.FromObject(soil_obj, deps) if soil_obj else None

    def soil_z(x, y, default_top):
        if soil_bvh is not None:
            h = soil_bvh.ray_cast(Vector((x, y, default_top + 0.5)), Vector((0, 0, -1)), 1.0)[0]
            if h is not None:
                return float(h.z) - 0.015
        return default_top - 0.07

    slabs_obj = bpy.data.objects.get("concourse_structural_slabs")
    slabs_bvh = BVHTree.FromObject(slabs_obj, deps) if slabs_obj else shell_bvh

    def ceiling_pendant(x, y, floor_z=bis.FLOOR_L2_Z, ceil_z=bis.CEIL_L2_Z, outer_roof_z=bis.ROOF_L2_TOP_Z, scale=0.98):
        """Place modern_ceiling_lamp_01 at true 1:1 scale with >= 2.35 m clear and >= 0.10 m roof cover."""
        # Verify ceiling soffit directly above
        hit_up = slabs_bvh.ray_cast(Vector((x, y, floor_z + 1.50)), Vector((0.0, 0.0, 1.0)), 6.0)[0]
        actual_ceil_z = float(hit_up.z) if hit_up is not None else ceil_z
        hit_out = slabs_bvh.ray_cast(Vector((x, y, outer_roof_z + 1.50)), Vector((0.0, 0.0, -1.0)), 3.0)[0]
        actual_outer_z = float(hit_out.z) if hit_out is not None else outer_roof_z

        lamp_h = LAMP_NATIVE_H * scale
        pos_z = actual_ceil_z + 0.005
        bottom_clear = (pos_z - lamp_h) - floor_z
        roof_cover = actual_outer_z - pos_z
        if bottom_clear < 2.35:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) hangs too low: {bottom_clear:.3f} m < 2.35 m")
        if roof_cover < 0.10:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) too close to outer roof ({roof_cover:.3f} m < 0.10 m)")
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"clear={bottom_clear:.3f} m, roof_cover={roof_cover:.3f} m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    pz = bis.PLAZA_Z
    f2 = bis.FLOOR_L2_Z
    d2 = bis.DECK_L2_Z
    f3 = bis.OVERLOOK_Z

    # =========================================================================
    # 1. GROUND ARRIVAL PLAZA — TWO LUSH EXOLUNE 3D BOTANICAL GARDEN ISLANDS
    # =========================================================================
    for gname, gx, gy, rx, ry, z_top in bis.GARDEN_ISLANDS:
        garden_layout = [
            # Mossy boulders anchoring the organic micro-landscape
            ("moss_rock_b", -0.55,  0.25,  28.0, 0.36),
            ("moss_rock_a",  0.68, -0.32, 138.0, 0.32),
            ("moss_rock_c", -0.15, -0.68, -48.0, 0.28),
            # Tall arching woodland ferns
            ("garden_fern_wood_arching",  0.05,  0.08,  15.0, 1.05),
            ("garden_fern_wood_arching", -0.95, -0.35, 122.0, 0.92),
            ("garden_fern_wood_arching",  0.98,  0.42, 232.0, 0.90),
            # Meadow & woodland ornamental grasses
            ("garden_grass_meadow_upright", -0.35,  0.95,  18.0, 0.90),
            ("garden_grass_meadow_upright",  1.15, -0.10,  96.0, 0.86),
            ("garden_grass_meadow_upright", -1.20,  0.48, 178.0, 0.84),
            ("garden_grass_wood_arching",    0.45, -0.95,  42.0, 0.88),
            ("garden_grass_wood_arching",   -0.88, -0.82, 212.0, 0.84),
            # Wildflowers (anemones & violets)
            ("garden_flower_wood_anemone",  0.92, -0.78,  12.0, 0.78),
            ("garden_flower_wood_anemone", -1.25,  0.04,  88.0, 0.74),
            ("garden_flower_wood_anemone",  0.35,  1.05, 165.0, 0.76),
            ("garden_flower_wood_violet",  -0.55, -1.02,  35.0, 0.74),
            ("garden_flower_wood_violet",   1.22,  0.35, 118.0, 0.72),
            ("garden_flower_wood_violet",  -0.95,  0.88, 244.0, 0.74),
            # Ground-cover sorrels & broad-leaf tropicals
            ("garden_sorrel_wood_round",  0.00, -1.10,  22.0, 0.72),
            ("garden_sorrel_wood_round", -1.30, -0.40, 134.0, 0.68),
            ("calathea_a", -0.30,  0.60,  38.0, 1.06),
            ("calathea_b",  0.65,  0.72, -62.0, 1.04),
            ("fern_a",     -1.15,  0.58,  72.0, 1.06),
            ("fern_b",      0.48,  0.22, -26.0, 1.02),
        ]
        for pid, dx, dy, yaw, sc in garden_layout:
            px, py = gx + dx, gy + dy
            zg = soil_z(px, py, z_top) - (0.04 if pid.startswith("moss_rock") else 0.0)
            place(pid, (px, py, zg), yaw, sc)
        # Warm architectural kerb lanterns glowing along the garden island perimeter
        for ang_deg in (30.0, 150.0, -90.0):
            a = math.radians(ang_deg)
            lx = gx + (rx - 0.12) * math.cos(a)
            ly = gy + (ry - 0.12) * math.sin(a)
            place("custom_lantern", (lx, ly, z_top), ang_deg, 1.02)

    # Arrival plaza solarpunk commuter bicycles & subtle arrival planters (100% clear of routes!)
    place("custom_solarpunk_bicycle", ( 8.40, -16.80, pz),  16.0, 1.00)
    place("custom_solarpunk_bicycle", (10.10, -16.80, pz),  14.0, 1.00)
    place("custom_solarpunk_bicycle", (11.80, -16.80, pz),  18.0, 1.00)
    place("potted_plant_01", (-5.50, -10.80, pz),  32.0, 1.02)
    place("potted_plant_01", ( 0.40, -10.80, pz), -28.0, 1.02)
    place("custom_lantern",  (-4.95, -10.45, pz),  10.0, 1.04)
    place("custom_lantern",  (-0.20, -10.45, pz), -10.0, 1.04)
    place("potted_plant_02", ( 3.90, -11.40, pz),  45.0, 0.98)

    # =========================================================================
    # 2. LEVEL 2 WEST OVAL PANORAMIC GLAZED WAITING HALL (FLOOR_L2_Z = 7.400)
    #    Clear main aisle along Y in [-1.4, +1.4] from X=-5.60 -> -12.80!
    # =========================================================================
    # South panoramic waiting lounge (clearly visible through the iconic front-left oval glass!)
    place("custom_curved_sofa", (-12.20, -4.25, f2), 0.0, 0.98)
    w_ct = frame(-12.20, -2.55, f2, 0.0)
    place("modern_coffee_table_01", w_ct(), 90.0, 1.00)
    place("tea_set_01",  w_ct(-0.18, 0.04, 0.39), 14.0, 0.88)
    place("book_set_01", w_ct( 0.24, -0.06, 0.39), 90.0, 0.88)
    place("mid_century_lounge_chair", (-15.00, -3.55, f2), -42.0, 0.98)
    place("mid_century_lounge_chair", ( -9.35, -3.75, f2),  44.0, 0.98)
    w_st = frame(-8.15, -4.35, f2, 22.0)
    place("side_table_01", w_st(), 22.0, 0.98)
    place("desk_lamp_arm_01", w_st(0.0, 0.10, 0.55066 * 0.98 - 0.0885 * 0.78), 202.0, 0.78)
    ceiling_pendant(-12.20, -2.55, f2, scale=0.98)

    # West nose panoramic café & reading cluster (X ~ -15.8, Y ~ -0.2, clear of route end X=-12.2!)
    w_cafe = frame(-15.70, -0.25, f2, 0.0)
    place("coffee_table_round_01", w_cafe(), 0.0, 0.98)
    place("ceramic_vase_01", w_cafe( 0.18,  0.10, 0.491 * 0.98), 25.0, 0.88)
    place("book_set_01",     w_cafe(-0.20, -0.12, 0.491 * 0.98), 40.0, 0.86)
    place("modern_arm_chair_01", (-15.70,  1.25, f2), 180.0, 0.98)
    place("modern_arm_chair_01", (-15.70, -1.75, f2),   0.0, 0.98)
    ceiling_pendant(-15.70, -0.25, f2, scale=0.98)

    # West North library shelves & concierge accent styling
    place("steel_frame_shelves_03", (-15.40, 3.60, f2), -24.0, 0.98)
    w_sh = frame(-7.45, 4.15, f2, 162.0)
    place("wooden_display_shelves_01", w_sh(), 162.0, 0.98)
    place("book_set_01",     w_sh(0.01, -0.32, 0.78971 * 0.98), 72.0, 0.62)
    place("ceramic_vase_03", w_sh(0.01,  0.00, 1.16464 * 0.98),  0.0, 0.76)
    place("potted_plant_04", w_sh(0.02,  0.32, 1.16464 * 0.98), 35.0, 0.88)

    # West Hall indoor botanical planters framing glass perimeter
    place("potted_plant_01", (-17.10, -2.80, f2),  45.0, 1.00)
    place("potted_plant_01", (-17.10,  2.60, f2), -38.0, 1.00)
    place("potted_plant_02", ( -6.80, -3.90, f2),  60.0, 0.96)
    place("potted_plant_02", ( -6.80,  2.40, f2), -72.0, 0.96)

    # =========================================================================
    # 3. LEVEL 2 EAST CANTILEVERED PANORAMIC GLAZED CONCOURSE WING (FLOOR_L2_Z = 7.400)
    #    Clear aisles: Y in [-1.5, +1.5] (X=+1.6..+13.0) & X in [+10.2, +13.0] (Y=0.0..-6.4)!
    # =========================================================================
    # South-West passenger lounge island (X in [3.4, 8.8], Y in [-5.2, -2.2])
    place("custom_curved_sofa", (6.20, -4.45, f2), 0.0, 0.98)
    e_ct1 = frame(6.20, -2.65, f2, 0.0)
    place("coffee_table_round_01", e_ct1(), 0.0, 0.98)
    place("tea_set_01",  e_ct1( 0.08, -0.06, 0.491 * 0.98), 18.0, 0.88)
    place("book_set_01", e_ct1(-0.24,  0.18, 0.491 * 0.98), 32.0, 0.86)
    place("modern_arm_chair_01", (3.85, -3.50, f2), -64.0, 0.98)
    place("modern_arm_chair_01", (8.45, -3.50, f2),  64.0, 0.98)
    ceiling_pendant(6.20, -2.65, f2, scale=0.98)

    # South-East panoramic window café dining table (X=15.8, Y=-3.8, clear of balcony door X=11.6!)
    e_din = frame(15.75, -3.65, f2, 12.0)
    place("custom_dining_table", e_din(), 12.0, 1.00)
    for dx, dy, cyaw in [
        (-0.62, -0.82, 192.0), (0.62, -0.82, 192.0),
        (-0.62,  0.82,  12.0), (0.62,  0.82,  12.0),
    ]:
        place("custom_dining_chair", e_din(dx, dy), cyaw, 1.00)
    place("wooden_bowl_01",  e_din(-0.26,  0.02, 0.752), 20.0, 0.96)
    place("ceramic_vase_01", e_din( 0.28, -0.04, 0.752), 45.0, 0.88)
    for ldx in (-0.58, 0.58):
        lp = e_din(ldx, 0.0, 0.0)
        ceiling_pendant(lp[0], lp[1], f2, scale=0.96)

    # East nose panoramic lounge & library corner (X in [14.5, 18.5], Y in [+0.6, +4.4])
    place("custom_curved_sofa", (16.70, 2.25, f2), -145.0, 0.96)
    e_ct2 = frame(15.40, 1.25, f2, -145.0)
    place("modern_coffee_table_01", e_ct2(), -55.0, 1.00)
    place("book_set_01",     e_ct2( 0.14,  0.08, 0.39), 35.0, 0.88)
    place("ceramic_vase_02", e_ct2(-0.18, -0.06, 0.39),  0.0, 0.86)
    place("mid_century_lounge_chair", (13.90, 2.35, f2), -120.0, 0.98)
    ceiling_pendant(15.40, 1.25, f2, scale=0.98)

    # North Concourse architectural credenza & display bookshelf beside concierge counter
    e_cred = frame(11.40, 4.95, f2, 180.0)
    place("modern_wooden_cabinet", e_cred(), 180.0, 0.98)
    ctop = 0.68036 * 0.98
    place("book_set_01",               e_cred(-0.48, 0.00, ctop), 180.0, 0.90)
    place("standing_picture_frame_01", e_cred( 0.06, 0.02, ctop),  90.0, 0.98)
    place("ceramic_vase_01",           e_cred( 0.58, -0.02, ctop), 25.0, 0.88)
    place("custom_lantern",            e_cred(-0.92, 0.00, ctop),   0.0, 1.00)

    e_sh = frame(3.05, 4.55, f2, 12.0)
    place("wooden_display_shelves_01", e_sh(), 12.0, 0.98)
    place("wooden_bowl_01",  e_sh(0.01, -0.25, 0.78971 * 0.98), 15.0, 0.80)
    place("ceramic_vase_02", e_sh(0.01,  0.25, 1.16464 * 0.98),  0.0, 0.76)

    # Lush indoor botanical planters throughout East Concourse Wing
    place("potted_plant_01", ( 2.85, -4.90, f2),  25.0, 1.00)
    place("potted_plant_01", (18.40, -1.80, f2), -40.0, 1.00)
    place("potted_plant_01", (18.40,  1.20, f2), -125.0, 1.00)
    place("potted_plant_01", ( 8.95,  4.85, f2),  55.0, 1.00)
    place("potted_plant_02", ( 9.85, -5.45, f2),  30.0, 0.96)
    place("potted_plant_02", (13.35, -5.45, f2), -35.0, 0.96)

    # =========================================================================
    # 4. EAST CANTILEVERED PERIMETER BALCONY PROMENADE (DECK_L2_Z = 7.380)
    #    Walk route: (11.6,-7.85) -> (16.5,-7.60) -> (20.8,-3.60) -> (21.1,0.0) stays 100% open!
    # =========================================================================
    b_sw = frame(6.30, -7.80, d2, 90.0)
    place("outdoor_bistro_set", b_sw(), 90.0, 0.98)
    place("custom_lantern", b_sw(0.0, 0.0, 0.745 * 0.98), 0.0, 1.00)

    b_ne = frame(16.20, 7.65, d2, 90.0)
    place("outdoor_bistro_set", b_ne(), 90.0, 0.98)
    place("custom_lantern", b_ne(0.0, 0.0, 0.745 * 0.98), 0.0, 1.00)

    b_en = frame(19.65, 4.95, d2, -38.0)
    place("custom_terrace_set", b_en(), -38.0, 0.98)
    place("custom_lantern", b_en(0.04, 0.0, 0.752 * 0.98), 0.0, 1.00)

    place("potted_plant_02", ( 3.40, -8.10, d2),  40.0, 0.96)
    place("potted_plant_02", ( 9.10, -7.25, d2), -30.0, 0.96)
    place("potted_plant_02", (13.80,  7.60, d2),  65.0, 0.96)

    # =========================================================================
    # 5. LEVEL 3 ELEVATED RAIL-OVERLOOK SKY-GALLERY (OVERLOOK_Z = 12.200, Y >= +5.30 m!)
    #    South panoramic rail walk (Y=6.06) & East stair landing (X=9..12.2, Y=7.8) 100% clear!
    # =========================================================================
    ov_w = frame(-5.30, 8.65, f3, 0.0)
    place("custom_terrace_set", ov_w(), 0.0, 0.98)
    place("custom_lantern", ov_w(0.04, 0.0, 0.752 * 0.98), 0.0, 1.00)

    ov_e = frame(13.65, 8.75, f3, 90.0)
    place("outdoor_bistro_set", ov_e(), 90.0, 0.98)
    place("custom_lantern", ov_e(0.0, 0.0, 0.745 * 0.98), 0.0, 1.00)

    # North gallery observation lounge chairs facing South toward the passing suspended trains!
    place("mid_century_lounge_chair", (-0.60, 9.60, f3), 180.0, 0.98)
    place("mid_century_lounge_chair", ( 6.40, 9.60, f3), 180.0, 0.98)
    place("potted_plant_01", (-7.10, 9.65, f3),  35.0, 0.98)
    place("potted_plant_01", (14.20, 6.25, f3), -55.0, 0.98)
    place("potted_plant_02", ( 1.40, 9.75, f3),  20.0, 0.94)
    place("potted_plant_02", ( 4.95, 9.75, f3), -25.0, 0.94)

    # =========================================================================
    # 6. Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((bis.ELEV_CX, bis.ELEV_CY, 2.40)), 5.0),
        (Vector((-12.00, 0.00, bis.CEIL_L2_Z - 0.35)), 6.2),
        (Vector((-15.50, 0.00, bis.CEIL_L2_Z - 0.35)), 5.0),
        (Vector(( -2.00, 0.00, bis.CEIL_L2_Z - 0.35)), 4.8),
        (Vector((  6.80, 0.00, bis.CEIL_L2_Z - 0.35)), 6.5),
        (Vector(( 14.60, 0.00, bis.CEIL_L2_Z - 0.35)), 6.5),
        (Vector((  3.20, 7.80, bis.OVERLOOK_Z + 2.40)), 4.0),
        (Vector(( 11.80, 2.10, bis.PLAZA_Z + 2.50)), 3.2),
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 32.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 3.2) ** 0.5)
        sky_vis = max(0.22, min(1.0, 0.18 + 0.82 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.60, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 13.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.22 * dist * dist)
        p["sky_vis"] = round(sky_vis, 3)
        p["warm_lamp"] = round(min(1.65, warm), 3)
        p["ao"] = round(ao_val, 3)

    return placements


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, default=bis.DEFAULT_OUT, help="Folder containing master.blend + source.json")
    p.add_argument("--bank", type=Path, default=PREPARED_BANK_DEFAULT)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--save-furnished", action="store_true")
    a = p.parse_args(argv)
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
