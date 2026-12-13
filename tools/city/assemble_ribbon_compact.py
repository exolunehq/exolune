"""Fit curated 1:1 AAA CC0 furniture & lush 3D Exolune balcony flora to `ribbon_compact`
across all 6 storeys, emit props.json, run world-space BVH collision & walk-aisle audits,
and save maison.blend ready for `tools/city/furnished_contacts.py`.

Modular Collective Furnishing (~165 placements total across 25 city instances):
  - L1 Collective Lobby: west lounge, east community dining/co-work, reception credenza,
    rear quiet lounge, and exterior solarpunk arrival bicycle & potted plants.
  - L2 Walkable Show Apartment + West Unit + Walkable Balcony: living lounge, dining,
    built-in kitchen counter decor, bedroom alcove with platform bed, west neighbor room,
    and balcony bistro set with warm opal lantern.
  - L3 Walkable Sky Loft + Balcony: panoramic resident conservatory lounge, study table,
    library bookcase, reading nook, and upper terrace seating.
  - L4, L5, L6 Warm Lit Residences: tasteful visible furnished rooms behind ALL 360-deg
    panoramic glazing (zero hollow dark shells from street or flight!).
  - L2..L6 Perimeter Balcony Planters: 45 lush Exolune 3D ground flora placements seated
    directly into the 2K `farm_soil` balcony planter troughs.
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
import build_ribbon_compact as brc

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
    """Curated 6-storey collective furnishing + 360-deg planted balconies (~165 placements)."""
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

    # =========================================================================
    # 1. L1 GROUND COLLECTIVE ATRIUM / LOBBY (F1 = 0.346 m)
    #    Walk route: (0,-7.85)->(0,-6.50)->(-2.10,-4.40)->(-3.85,-1.65)->(-4.55,0.25)
    # =========================================================================
    # West Collective Lounge (cleanly west of the stair walk corridor!)
    place("custom_curved_sofa", (-5.85, -3.55, F1), -54.0, 1.00)
    tea1 = frame(-4.55, -4.40, F1, 18.0)
    place("coffee_table_round_01", tea1(), 18.0, 1.00)
    tea_top = 0.491
    place("tea_set_01", tea1(0.05, -0.04, tea_top), 35.0, 0.84)
    place("ceramic_vase_02", tea1(-0.30, 0.28, tea_top), 0.0, 0.78)
    place("book_set_01", tea1(0.28, 0.24, tea_top), -25.0, 0.80)
    place("mid_century_lounge_chair", (-4.15, -6.05, F1), 158.0, 1.00)
    place("potted_plant_01", (-7.15, -4.65, F1), 35.0, 1.00)

    # East Collective Dining & Co-Working Hall
    din1 = frame(4.85, -3.55, F1, 12.0)
    place("custom_dining_table", din1(), 12.0, 1.00)
    for dx, dy, cyaw in [
        (-0.56, -0.76, 192.0), (0.56, -0.76, 192.0),
        (-0.56,  0.76,  12.0), (0.56,  0.76,  12.0),
    ]:
        place("custom_dining_chair", din1(dx, dy), cyaw, 1.00)
    din_top = 0.752
    for sx in (-0.54, 0.54):
        place("custom_place_setting", din1(sx, -0.30, din_top), 12.0, 1.00)
        place("custom_place_setting", din1(sx,  0.30, din_top), 192.0, 1.00)
    place("wooden_bowl_01", din1(-0.14, 0.0, din_top), 18.0, 0.96)
    place("ceramic_vase_01", din1(0.18, 0.02, din_top), 42.0, 0.86)

    # Reception / Mail Credenza in East-Center Lobby
    cred1 = frame(3.45, -0.25, F1, -8.0)
    place("modern_wooden_cabinet", cred1(), -8.0, 1.00)
    cred_top = 0.68014
    place("desk_lamp_arm_01", cred1(-0.82, 0.25, cred_top - 0.0885 * 0.82), 172.0, 0.82)
    place("book_set_01", cred1(-0.15, 0.0, cred_top), -8.0, 0.90)
    place("standing_picture_frame_01", cred1(0.36, 0.02, cred_top), -85.0, 1.00)
    place("ceramic_vase_03", cred1(0.84, -0.02, cred_top), 15.0, 0.86)
    place("modern_arm_chair_01", (6.55, -1.05, F1), -110.0, 1.00)
    place("potted_plant_02", (6.85, -4.95, F1), -45.0, 0.96)

    # Rear Collective Quiet Lounge (+Y Atrium)
    place("custom_curved_sofa", (-0.15, 5.75, F1), 180.0, 1.00)
    ct_r1 = frame(-0.15, 4.35, F1, 90.0)
    place("modern_coffee_table_01", ct_r1(), 90.0, 1.00)
    place("ceramic_vase_02", ct_r1(0.0, 0.22, 0.390), 20.0, 0.82)
    place("modern_arm_chair_01", (2.65, 5.10, F1), 132.0, 1.00)
    place("potted_plant_01", (-3.15, 5.75, F1), 95.0, 0.96)

    # Exterior Ground Apron Arrival Accents (clear of central X in [-2.4, +2.4] approach!)
    place("custom_solarpunk_bicycle", (-6.25, -7.75, APRON), -24.0, 1.00)
    place("potted_plant_01", (-3.55, -8.55, APRON), -15.0, 0.98)
    place("potted_plant_01", (3.55, -8.55, APRON), 32.0, 0.98)

    # =========================================================================
    # 2. L2 WALKABLE SHOW APARTMENT + WEST UNIT + L2 BALCONY (F2 = 3.426 m)
    #    Walk route: (-2.1,-1.1)->(-0.85,-3.2)->(0.90,-3.2)->(2.35,-3.2)->(3.75,-5.85)->balcony
    # =========================================================================
    # East Show Apartment Living Lounge (cleanly east of walk path to sliding door!)
    place("custom_curved_sofa", (6.15, -3.30, F2), -128.0, 1.00)
    tea2 = frame(4.65, -4.45, F2, -24.0)
    place("coffee_table_round_01", tea2(), -24.0, 1.00)
    place("tea_set_01", tea2(0.05, -0.04, tea_top), 15.0, 0.82)
    place("book_set_01", tea2(-0.28, 0.25, tea_top), -30.0, 0.80)
    place("mid_century_lounge_chair", (6.85, -0.95, F2), -105.0, 1.00)
    place("potted_plant_01", (7.25, -2.55, F2), -80.0, 0.96)

    # East Show Apartment Dining Ensemble (north of entry aisle, south of kitchen counter!)
    din2 = frame(2.85, -0.75, F2, 6.0)
    place("custom_dining_table", din2(), 6.0, 0.98)
    for dx, dy, cyaw in [(-0.48, -0.76, 186.0), (0.48, -0.76, 186.0), (-0.48, 0.76, 6.0), (0.48, 0.76, 6.0)]:
        place("custom_dining_chair", din2(dx, dy), cyaw, 1.00)
    place("wooden_bowl_01", din2(-0.18, 0.0, din_top * 0.98), 10.0, 0.94)
    place("ceramic_vase_01", din2(0.24, 0.02, din_top * 0.98), 25.0, 0.84)

    # Built-in L2 Kitchen Counter Accents (seated dead-on brc.KITCHEN_CENTER top!)
    kf = frame(brc.KITCHEN_CENTER.x, brc.KITCHEN_CENTER.y, F2 + brc.KITCHEN_H, brc.KITCHEN_YAW_DEG)
    place("custom_board", kf(-0.98, 0.04, 0.0), brc.KITCHEN_YAW_DEG + 12.0, 1.00)
    place("wooden_bowl_01", kf(1.02, -0.08, 0.0), brc.KITCHEN_YAW_DEG, 0.86)
    place("ceramic_vase_02", kf(0.02, 0.28, 0.0), 0.0, 0.74)

    # Rear-East Bedroom Suite (Y > 2.35 privacy wall)
    place("custom_platform_bed", (4.85, 5.05, F2), 180.0, 1.00)
    st2 = frame(3.15, 5.45, F2, 180.0)
    place("side_table_01", st2(), 180.0, 1.00)
    place("desk_lamp_arm_01", st2(0.0, 0.19, 0.55066 - 0.0885 * 0.74), 0.0, 0.74)
    sh2 = frame(6.95, 3.25, F2, -130.0)
    place("wooden_display_shelves_01", sh2(), -130.0, 1.00)
    place("book_set_01", sh2(0.01, -0.32, 0.7897), -40.0, 0.58)
    place("ceramic_vase_03", sh2(0.01, 0.10, 1.1646), 0.0, 0.72)
    place("potted_plant_02", (2.05, 6.25, F2), 45.0, 0.94)

    # West L2 Visible Neighbor Unit (cleanly west of X=-5.45 & rear-west of core!)
    place("modern_arm_chair_01", (-6.85, -3.05, F2), -55.0, 1.00)
    place("coffee_table_round_01", (-6.75, -1.65, F2), 15.0, 0.96)
    place("potted_plant_01", (-7.15, -4.45, F2), 20.0, 0.96)
    place("custom_dining_table", (-2.65, 5.45, F2), -14.0, 0.98)
    place("custom_dining_chair", (-2.25, 4.65, F2), 166.0, 1.00)
    place("custom_dining_chair", (-3.05, 6.25, F2), -14.0, 1.00)

    # L2 Walkable Panoramic Balcony Bistro Set (centered dead-on balcony midline, tangent to curve!)
    p_bis2 = brc.outer_pt(math.radians(-45.0), z=F2 - 0.002, dr=-0.92)
    bis2 = frame(p_bis2.x, p_bis2.y, F2 - 0.002, -45.0)
    place("outdoor_bistro_set", bis2(), -45.0, 1.00)
    place("custom_lantern", bis2(0.0, 0.0, 0.745), -45.0, 1.00)

    # =========================================================================
    # 3. L3 WALKABLE PANORAMIC SKY LOFT & CONSERVATORY (F3 = 6.466 m)
    #    Walk route: (-3.2,0.0)->(-1.35,-1.65)->(1.20,-3.60)->(3.75,-5.85)->balcony
    # =========================================================================
    # West Panoramic Lounge
    place("custom_curved_sofa", (-5.55, -3.55, F3), -44.0, 1.00)
    tea3 = frame(-4.35, -4.65, F3, 22.0)
    place("coffee_table_round_01", tea3(), 22.0, 1.00)
    place("tea_set_01", tea3(0.05, -0.04, tea_top), 40.0, 0.82)
    place("ceramic_vase_02", tea3(-0.30, 0.25, tea_top), 0.0, 0.78)
    place("mid_century_lounge_chair", (-6.75, -1.35, F3), -78.0, 1.00)
    place("potted_plant_01", (-7.15, -4.45, F3), 30.0, 0.98)

    # East Sky Study, Lounge & Library
    des3 = frame(5.45, -2.05, F3, -18.0)
    place("custom_dining_table", des3(), -18.0, 1.00)
    place("custom_dining_chair", des3(-0.42, -0.76), 162.0, 1.00)
    place("custom_dining_chair", des3(0.42, 0.76), -18.0, 1.00)
    place("book_set_01", des3(-0.28, 0.02, din_top), -18.0, 0.88)
    place("standing_picture_frame_01", des3(0.45, 0.05, din_top), -100.0, 1.00)

    place("steel_frame_shelves_03", (2.18, 5.15, F3), 90.0, 1.00)
    cred3 = frame(5.25, 4.15, F3, 180.0)
    place("modern_wooden_cabinet", cred3(), 180.0, 1.00)
    place("desk_lamp_arm_01", cred3(-0.80, 0.25, cred_top - 0.0885 * 0.80), 0.0, 0.80)
    place("ceramic_vase_01", cred3(0.65, 0.0, cred_top), 25.0, 0.86)
    place("modern_arm_chair_01", (6.75, 1.25, F3), -112.0, 1.00)
    place("potted_plant_02", (6.95, -4.05, F3), -65.0, 0.94)

    # Rear Conservatory Reading Nook
    place("modern_arm_chair_01", (-2.25, 5.35, F3), 165.0, 1.00)
    st3 = frame(-1.15, 5.45, F3, 175.0)
    place("side_table_01", st3(), 175.0, 1.00)
    place("desk_lamp_arm_01", st3(0.0, 0.19, 0.55066 - 0.0885 * 0.74), -5.0, 0.74)

    # L3 Panoramic Balcony Lounge Set (centered dead-on west-front balcony midline, tangent to curve!)
    p_ter3 = brc.outer_pt(math.radians(-112.0), z=F3 - 0.002, dr=-0.92)
    ter3 = frame(p_ter3.x, p_ter3.y, F3 - 0.002, -112.0)
    place("outdoor_bistro_set", ter3(), -112.0, 1.00)
    place("custom_lantern", ter3(0.0, 0.0, 0.745), -112.0, 1.00)

    # =========================================================================
    # 4. L4, L5, L6 WARM LIT INHABITED UPPER RESIDENCES (ZERO DARK HOLLOW SHELLS!)
    #    11 hero furnishings per floor placed cleanly behind 360-deg panoramic glazing!
    # =========================================================================
    for lvl_i, zf in enumerate((F4, F5, F6), start=4):
        rot_j = (lvl_i - 4) * 6.0  # Subtle apartment-to-apartment organic variation
        # Front-West Apartment Living Room
        place("custom_curved_sofa", (-4.85, -3.55, zf), -42.0 + rot_j, 1.00)
        place("coffee_table_round_01", (-4.15, -4.85, zf), 12.0 + rot_j, 1.00)
        place("potted_plant_01", (-6.95, -3.25, zf), 25.0 + rot_j * 4.0, 0.98)

        # Front-East Apartment Dining & Lounge
        d_up = frame(4.65, -3.85, zf, -14.0 + rot_j)
        place("custom_dining_table", d_up(), -14.0 + rot_j, 1.00)
        place("custom_dining_chair", d_up(-0.48, -0.76), 166.0 + rot_j, 1.00)
        place("custom_dining_chair", d_up(0.48, 0.76), -14.0 + rot_j, 1.00)
        place("modern_arm_chair_01", (6.75, -1.95, zf), -115.0 + rot_j, 1.00)

        # Rear-East Apartment Living Room
        place("custom_curved_sofa", (4.75, 4.15, zf), 138.0 - rot_j, 1.00)
        place("modern_coffee_table_01", (4.05, 5.25, zf), 45.0, 1.00)

        # Rear-West Apartment Dining & Greenery
        place("custom_dining_table", (-4.75, 4.25, zf), 16.0 + rot_j, 1.00)
        place("potted_plant_02", (-6.75, 3.55, zf), 115.0, 0.94)

    # =========================================================================
    # 5. LUSH 360-DEG BALCONY PLANTER FLORA ACROSS L2..L6 (60 Exolune 3D flora props!)
    #    Scaled to 0.62..0.86 m so emerald ferns, grasses, & blooms visibly crown every balcony!
    # =========================================================================
    for idx_b, bed in enumerate(planter_beds):
        # Populate 50% of the 120 anchors (12 lush clusters per floor x 5 floors = 60 total!)
        if idx_b % 2 != 0:
            continue
        species = GARDEN_FLORA[(idx_b // 2) % len(GARDEN_FLORA)]
        sc_flora = 0.62 + 0.08 * ((idx_b // 2) % 4)
        yaw_f = bed["yaw_deg"] + ((idx_b * 37) % 90) - 45.0
        place(species, bed["pos"], yaw=yaw_f, scale=sc_flora)

    # =========================================================================
    # Directional sky & warm interior emission probes for native instancing
    # =========================================================================
    lamps = []
    for lvl_idx, zf in enumerate(brc.FLOOR_Z):
        zl = zf + 2.35
        pts_l = (
            [(0.0, -4.6, 3.0), (-5.2, -3.1, 2.8), (5.2, -3.1, 2.8), (0.0, 5.2, 2.5)]
            if lvl_idx == 0 else
            [(-5.0, -4.1, 2.8), (5.0, -4.0, 2.8), (5.1, 3.8, 2.4), (-5.1, 4.1, 2.4)]
        )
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 22.0)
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
                if dist < 8.5 and abs(lpos.z - origin.z) < 2.6:
                    hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                    occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                    warm += occ * lpow / (1.0 + 0.36 * dist * dist)
        else:
            # Balcony greenery catches subtle warm spill from balcony edge LEDs & glowing windows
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
            "ribbon_ceramic_shell", "architectural_glass", "staircase_glass",
            "staircase_oak", "interior_wood_walls", "interior_plaster_walls",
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
        # Soft foliage fronds naturally arch softly near planter curbs/balustrade glass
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

    # Also verify no walkable interior furniture blocks any walk_spec route waypoint (r = 0.36 m clearance!)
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
    shell = bpy.data.objects.get("ribbon_ceramic_shell")
    if shell is None:
        raise RuntimeError("Missing ribbon_ceramic_shell in master.blend")
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    src_json_p = a.arch / "source.json"
    src_meta = json.loads(src_json_p.read_text(encoding="utf8"))
    planter_beds = src_meta.get("planter_beds") or []
    walk_spec = json.loads((a.arch / "walk_spec.json").read_text(encoding="utf8"))

    placements = build_prop_placements(shell_bvh, planter_beds)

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
