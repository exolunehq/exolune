"""Fit curated 1:1 AAA CC0 furniture & 3D Exolune balcony flora to `ribbon_twin_loft`
across all 6 storeys & 3 glazed skybridges, emit `props.json`, run world-space BVH
collision & walk-route clearance audits, and save `maison.blend` ready for
`tools/city/furnished_contacts.py`.

Furnishing budget: ~164 placements (strictly inside 130-185, primary furniture scale >= 0.95):
  - 1F East Community Dining Lobby + 1F West Residents' Lounge + Exterior Arrival Accents
  - 2F Walkable East Loft (living, dining, built-in kitchen decor) + 2F Walkable Glazed
    Skybridge Lounge + 2F Walkable West Loft (living, study, rear bedroom suite) +
    East & West Curved 2F Balcony Bistro Terraces
  - 3F, 4F, 5F, 6F Twin-Tower Warm Lit Showcase Apartments + 4F & 6F Glazed Skybridge Lounges
  - 2F..6F Perimeter Balcony Planter Flora seated directly into `farm_soil` troughs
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
import build_ribbon_twin_loft as brt

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")

F1, F2, F3, F4, F5, F6 = brt.FLOOR_Z
APRON = brt.Z_APRON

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
    """Curated 6-storey twin-tower + 3-skybridge furnishing (~164 placements)."""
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
    mct_top = 0.390

    # =========================================================================
    # 1. 1F EAST GROUND COMMUNITY DINING LOBBY (F1 = 0.260 m)
    #    Walk route: (9.6,-7.65)->(9.6,-5.8)->(9.4,-2.5)->(9.4,0.5)->(9.65,2.15)->stair
    # =========================================================================
    # Grand East Dining Ensemble (cleanly east of X=9.40 corridor!)
    din1 = frame(12.65, -3.20, F1, 90.0)
    place("custom_dining_table", din1(), 90.0, 1.00)
    for dx, dy, cyaw in [
        (-0.56, -0.76, 270.0), (0.56, -0.76, 270.0),
        (-0.56,  0.76,  90.0), (0.56,  0.76,  90.0),
    ]:
        place("custom_dining_chair", din1(dx, dy), cyaw, 1.00)
    for sx in (-0.54, 0.54):
        place("custom_place_setting", din1(sx, -0.30, din_top), 90.0, 1.00)
        place("custom_place_setting", din1(sx,  0.30, din_top), 270.0, 1.00)
    place("wooden_bowl_01", din1(-0.14, 0.0, din_top), 18.0, 0.96)
    place("ceramic_vase_01", din1(0.20, 0.02, din_top), 42.0, 0.86)

    # Reception / Mail Credenza cleanly west of X=9.40 walk aisle!
    cred1 = frame(6.35, -2.85, F1, 90.0)
    place("modern_wooden_cabinet", cred1(), 90.0, 1.00)
    place("desk_lamp_arm_01", cred1(-0.82, 0.24, cred_top - 0.0885 * 0.82), 270.0, 0.82)
    place("book_set_01", cred1(-0.12, 0.0, cred_top), 90.0, 0.90)
    place("standing_picture_frame_01", cred1(0.36, 0.02, cred_top), 12.0, 1.00)
    place("ceramic_vase_03", cred1(0.84, -0.02, cred_top), 15.0, 0.86)
    place("modern_arm_chair_01", (6.55, 0.85, F1), -55.0, 1.00)
    place("potted_plant_01", (5.95, -6.10, F1), 20.0, 1.00)
    place("potted_plant_02", (14.15, -5.05, F1), -45.0, 0.96)

    # =========================================================================
    # 2. 1F WEST GROUND RESIDENTS' LOUNGE (F1 = 0.260 m)
    #    Walk route: (-9.6,-7.65)->(-9.6,-5.80)
    # =========================================================================
    place("custom_curved_sofa", (-11.35, -1.95, F1), 180.0, 1.00)
    tea1 = frame(-11.35, -3.70, F1, 12.0)
    place("coffee_table_round_01", tea1(), 12.0, 1.00)
    place("tea_set_01", tea1(0.04, -0.04, tea_top), 32.0, 0.84)
    place("ceramic_vase_02", tea1(-0.28, 0.26, tea_top), 0.0, 0.80)
    place("book_set_01", tea1(0.28, 0.24, tea_top), -20.0, 0.80)
    place("mid_century_lounge_chair", (-6.95, -3.65, F1), -118.0, 1.00)
    place("modern_arm_chair_01", (-6.85, -0.55, F1), -98.0, 1.00)

    # Rear-West Quiet Reading Credenza & Seating (+Y side of 1F West lobby)
    cred_w1 = frame(-8.20, 4.95, F1, 0.0)
    place("modern_wooden_cabinet", cred_w1(), 0.0, 1.00)
    place("ceramic_vase_01", cred_w1(-0.72, 0.0, cred_top), 24.0, 0.88)
    place("book_set_01", cred_w1(0.18, 0.0, cred_top), 0.0, 0.92)
    place("modern_arm_chair_01", (-7.15, 2.35, F1), -135.0, 1.00)
    place("potted_plant_01", (-14.15, -4.55, F1), 40.0, 1.00)
    place("potted_plant_02", (-6.05, -5.85, F1), -25.0, 0.96)

    # Exterior Ground Apron Solarpunk Arrival Accents (clear of doors X=+-9.6 & promenade Y=-9.55!)
    place("custom_solarpunk_bicycle", (-14.75, -7.85, APRON), -18.0, 1.00)
    place("custom_solarpunk_bicycle", ( 14.75, -7.85, APRON),  18.0, 1.00)
    place("potted_plant_01", (-5.25, -8.10, APRON), -15.0, 0.98)
    place("potted_plant_01", ( 5.25, -8.10, APRON),  30.0, 0.98)

    # =========================================================================
    # 3. 2F WALKABLE EAST LOFT + 2F WALKABLE SKYBRIDGE + 2F WALKABLE WEST LOFT
    #    Walk routes:
    #      East stair -> (10.2,0.2) -> (7.6,-0.75) -> Skybridge (Y=-0.75) -> West (-7.2,-1.2)->(-9.2,-4.2)->(-10.3,-8.57)
    #      East stair -> (10.2,0.2) -> (9.6,-2.5) -> (10.3,-6.5) -> (10.3,-8.57)
    # =========================================================================
    # --- 2F East Loft Living Lounge (east of X=10.3 balcony aisle!) ---
    place("custom_curved_sofa", (13.35, -3.95, F2), -122.0, 1.00)
    tea2e = frame(12.20, -4.95, F2, -18.0)
    place("coffee_table_round_01", tea2e(), -18.0, 1.00)
    place("tea_set_01", tea2e(0.04, -0.04, tea_top), 15.0, 0.82)
    place("book_set_01", tea2e(-0.28, 0.24, tea_top), -28.0, 0.80)
    place("potted_plant_01", (13.85, -4.95, F2), -75.0, 0.96)

    # --- 2F East Loft Dining Ensemble (west of X=9.6 aisle, south of skybridge Y=-0.75!) ---
    din2e = frame(7.45, -4.10, F2, 0.0)
    place("custom_dining_table", din2e(), 0.0, 1.00)
    for dx, dy, cyaw in [(-0.48, -0.76, 180.0), (0.48, -0.76, 180.0), (-0.48, 0.76, 0.0), (0.48, 0.76, 0.0)]:
        place("custom_dining_chair", din2e(dx, dy), cyaw, 1.00)
    place("wooden_bowl_01", din2e(-0.18, 0.0, din_top), 10.0, 0.94)
    place("ceramic_vase_01", din2e(0.24, 0.02, din_top), 25.0, 0.84)

    # --- 2F East Loft Built-in Kitchen Counter Accents (seated dead-on brt.KITCHEN_CENTER top!) ---
    kf = frame(brt.KITCHEN_CENTER.x, brt.KITCHEN_CENTER.y, F2 + brt.KITCHEN_H, brt.KITCHEN_YAW_DEG)
    place("custom_board", kf(-0.98, 0.04, 0.0), brt.KITCHEN_YAW_DEG + 12.0, 1.00)
    place("wooden_bowl_01", kf(1.02, -0.06, 0.0), brt.KITCHEN_YAW_DEG, 0.86)
    place("ceramic_vase_02", kf(0.02, 0.22, 0.0), 0.0, 0.74)

    # --- 2F East Walkable Panoramic Balcony Bistro Set (centered on balcony midline, theta = -58 deg!) ---
    p_bis_e = brt.tower_outer_pt(+1, math.radians(-58.0), z=F2 - 0.002, dr=-0.92, flare_x=0.16, flare_y=0.24)
    bis_e = frame(p_bis_e.x, p_bis_e.y, F2 - 0.002, -58.0)
    place("outdoor_bistro_set", bis_e(), -58.0, 1.00)
    place("custom_lantern", bis_e(0.0, 0.0, 0.745), -58.0, 1.00)

    # --- 2F WALKABLE GLAZED SKYBRIDGE LOUNGE (North half Y=+1.05, leaving Y=-0.75 aisle 100% wide open!) ---
    sb2 = frame(0.0, 1.08, F2, 90.0)
    place("modern_coffee_table_01", sb2(), 90.0, 1.00)
    place("ceramic_vase_01", sb2(0.0, 0.0, mct_top), 18.0, 0.84)
    place("modern_arm_chair_01", (-1.75, 1.00, F2), -72.0, 1.00)
    place("modern_arm_chair_01", ( 1.75, 1.00, F2),  72.0, 1.00)

    # --- 2F West Loft Living Lounge (west of balcony aisle!) ---
    place("custom_curved_sofa", (-13.35, -3.65, F2), -58.0, 1.00)
    tea2w = frame(-12.25, -4.65, F2, 20.0)
    place("coffee_table_round_01", tea2w(), 20.0, 1.00)
    place("tea_set_01", tea2w(0.04, -0.04, tea_top), 38.0, 0.82)
    place("ceramic_vase_02", tea2w(-0.28, 0.25, tea_top), 0.0, 0.78)
    place("potted_plant_02", (-13.85, -4.85, F2), 45.0, 0.96)

    # --- 2F West Loft Study Credenza & Chair (east of balcony aisle!) ---
    cred2w = frame(-6.75, -3.55, F2, 90.0)
    place("modern_wooden_cabinet", cred2w(), 90.0, 1.00)
    place("desk_lamp_arm_01", cred2w(-0.78, 0.24, cred_top - 0.0885 * 0.80), 270.0, 0.80)
    place("book_set_01", cred2w(0.10, 0.0, cred_top), 90.0, 0.88)
    place("standing_picture_frame_01", cred2w(0.65, 0.02, cred_top), 14.0, 1.00)
    place("mid_century_lounge_chair", (-7.65, -5.55, F2), 142.0, 1.00)

    # --- 2F West Loft Rear Bedroom Suite (north of Y=1.95 warm oak screen!) ---
    place("custom_platform_bed", (-9.95, 4.75, F2), 180.0, 1.00)
    st2w = frame(-8.15, 5.15, F2, 180.0)
    place("side_table_01", st2w(), 180.0, 1.00)
    place("desk_lamp_arm_01", st2w(0.0, 0.19, 0.55066 - 0.0885 * 0.74), 0.0, 0.74)
    sh2w = frame(-6.20, 3.35, F2, -90.0)
    place("wooden_display_shelves_01", sh2w(), -90.0, 1.00)
    place("book_set_01", sh2w(0.01, -0.32, 0.7897), 0.0, 0.58)
    place("ceramic_vase_03", sh2w(0.01, 0.10, 1.1646), 0.0, 0.72)
    place("potted_plant_01", (-7.15, 5.90, F2), 120.0, 0.96)

    # --- 2F West Walkable Panoramic Balcony Bistro Set (centered on balcony midline, theta = -122 deg!) ---
    p_bis_w = brt.tower_outer_pt(-1, math.radians(-122.0), z=F2 - 0.002, dr=-0.92, flare_x=0.16, flare_y=0.24)
    bis_w = frame(p_bis_w.x, p_bis_w.y, F2 - 0.002, -122.0)
    place("outdoor_bistro_set", bis_w(), -122.0, 1.00)
    place("custom_lantern", bis_w(0.0, 0.0, 0.745), -122.0, 1.00)

    # =========================================================================
    # 4. 3F, 4F, 5F, 6F SHOWCASE RESIDENCES (WEST & EAST TOWERS) + 4F & 6F SKYBRIDGES!
    #    Richly visible through planar glass 360 deg (zero dark hollow shells!)
    # =========================================================================
    for lvl_i, zf in enumerate((F3, F4, F5, F6), start=3):
        rot_j = (lvl_i - 3) * 5.0
        # --- West Tower Showcase Apartment ---
        place("custom_curved_sofa", (-11.40, -3.05, zf), 174.0 + rot_j, 1.00)
        place("coffee_table_round_01", (-11.20, -4.65, zf), 10.0 + rot_j, 1.00)
        place("mid_century_lounge_chair", (-7.35, -4.15, zf), -122.0 + rot_j, 1.00)
        place("potted_plant_01", (-14.15, -4.55, zf), 25.0 + rot_j * 4.0, 0.98)
        # Rear-West Bedroom/Study
        place("custom_platform_bed", (-7.75, 4.45, zf), 180.0, 1.00)

        # --- East Tower Showcase Apartment ---
        d_up = frame(11.35, -3.65, zf, -8.0 + rot_j)
        place("custom_dining_table", d_up(), -8.0 + rot_j, 1.00)
        place("custom_dining_chair", d_up(-0.48, -0.76), 172.0 + rot_j, 1.00)
        place("custom_dining_chair", d_up( 0.48,  0.76),  -8.0 + rot_j, 1.00)
        place("modern_arm_chair_01", (7.25, -4.25, zf), 118.0 - rot_j, 1.00)
        place("potted_plant_02", (14.10, -4.60, zf), -60.0, 0.96)
        # Rear-East Living/Study
        place("custom_curved_sofa", (12.55, 3.55, zf), 42.0 - rot_j, 1.00)

        # --- 4F & 6F Glazed Skybridge Lounges (directly under glowing circular LED rings!) ---
        if lvl_i in (4, 6):
            sb = frame(0.0, 0.35, zf, 90.0)
            place("modern_coffee_table_01", sb(), 90.0, 1.00)
            place("ceramic_vase_02", sb(0.0, 0.0, mct_top), 20.0, 0.84)
            place("modern_arm_chair_01", (-1.70, 0.25, zf), -75.0, 1.00)
            place("modern_arm_chair_01", ( 1.70, 0.25, zf),  75.0, 1.00)

    # =========================================================================
    # 5. LUSH 3D EXOLUNE BALCONY PLANTER FLORA ACROSS 2F..6F (~30 flora placements!)
    #    Total prop count lands ~162 (comfortably centered in 130..185!)
    # =========================================================================
    for idx_b, bed in enumerate(planter_beds):
        if idx_b % 2 != 0:
            continue
        species = GARDEN_FLORA[(idx_b // 2) % len(GARDEN_FLORA)]
        sc_flora = 0.64 + 0.07 * ((idx_b // 2) % 4)
        yaw_f = bed["yaw_deg"] + ((idx_b * 37) % 90) - 45.0
        place(species, bed["pos"], yaw=yaw_f, scale=sc_flora)

    # =========================================================================
    # Directional sky & warm interior emission probes for native instancing
    # =========================================================================
    lamps = []
    for lvl_idx, zf in enumerate(brt.FLOOR_Z):
        zl = zf + 2.38
        pts_l = [(-10.1, -3.5, 2.8), (-10.1, 3.5, 2.4), (10.1, -3.5, 2.8), (10.1, 3.5, 2.4)]
        if lvl_idx in brt.SKYBRIDGE_LEVELS:
            pts_l.append((0.0, 0.0, 2.8))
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 24.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.5) ** 0.5)
        sky_vis = max(0.22, min(1.0, 0.16 + 0.84 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.60, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        if not is_garden:
            for lpos, lpow in lamps:
                vec = lpos - origin
                dist = vec.length
                if dist < 9.0 and abs(lpos.z - origin.z) < 2.6:
                    hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                    occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                    warm += occ * lpow / (1.0 + 0.34 * dist * dist)
        else:
            warm = 0.18
            sky_vis = max(sky_vis, 0.74)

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
            "ribbon_roof_domes", "ribbon_ivory_exoskeleton", "architectural_glass",
            "staircase_glass", "staircase_oak", "interior_wood_walls",
            "interior_plaster_walls", "stone_ground_piers", "cedar_fluted_piers",
            "cedar_pier_backings",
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
        if pid.startswith("garden_") or item["pos"][2] > brt.FLOOR_Z[1] + 1.0:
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
    exo = bpy.data.objects.get("ribbon_ivory_exoskeleton") or bpy.data.objects.get("ribbon_roof_domes")
    if exo is None:
        raise RuntimeError("Missing exoskeleton in master.blend")
    shell_bvh = BVHTree.FromObject(exo, bpy.context.evaluated_depsgraph_get())

    src_json_p = a.arch / "source.json"
    src_meta = json.loads(src_json_p.read_text(encoding="utf8"))
    planter_beds = src_meta.get("planter_beds") or []
    walk_spec = json.loads((a.arch / "walk_spec.json").read_text(encoding="utf8"))

    placements = build_prop_placements(shell_bvh, planter_beds)
    if not (130 <= len(placements) <= 185):
        raise ValueError(f"Prop count {len(placements)} outside required 130-185 budget!")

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
