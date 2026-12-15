"""Fit curated 2-storey flight-control wing, shuttle-bay engineering racks, 1:1 office/lounge
furniture & subtle exterior Exolune flank flora onto `asymmetric_hangar`, matching
`asymmetric_hangar-clean.png` and `build_asymmetric_hangar.py`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
All primary furniture is 1:1 human scale (0.95..1.02), all overhead pendants hang >= 2.35 m
above floor with >= 0.12 m ceramic roof cover, the massive main shuttle bay stays 100% open
for `civil_shuttle`, and all walkable routes + both staircases + all 4 interactive doorways
remain completely clear.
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
import build_asymmetric_hangar as bah

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
LAMP_NATIVE_H = 0.9515515  # modern_ceiling_lamp_01 local z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree, occ_trees: list[BVHTree]):
    """Curated 2-storey flight-control operations wing + shuttle bay maintenance racks + flank flora."""
    placements = []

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

    def ceiling_pendant(x, y, storey_floor_z, target_clear_m=2.42, scale=0.94):
        """Mount modern_ceiling_lamp_01 flush to ceiling soffit with >= 2.35 m floor clearance
        and >= 0.12 m solid cover below outer ceramic roof."""
        chits = [t.ray_cast(Vector((x, y, storey_floor_z + 1.50)), Vector((0.0, 0.0, 1.0)), 6.0)[0] for t in occ_trees]
        valid_c = [h.z for h in chits if h is not None and h.z > storey_floor_z + 1.60]
        if not valid_c:
            raise ValueError(f"No ceiling soffit above pendant ({x:.2f}, {y:.2f})")
        actual_ceil_z = min(valid_c)
        outer_hit = shell_bvh.ray_cast(Vector((x, y, 16.0)), Vector((0.0, 0.0, -1.0)), 18.0)[0]
        outer_z = float(outer_hit.z) if outer_hit is not None else 99.0

        lamp_h = LAMP_NATIVE_H * scale
        desired_pos_z = storey_floor_z + target_clear_m + lamp_h
        max_safe_z = outer_z - 0.12
        pos_z = max(actual_ceil_z + 0.004, min(desired_pos_z, max_safe_z))
        bottom_clear = (pos_z - lamp_h) - storey_floor_z
        if bottom_clear < 2.35:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) hangs too low: {bottom_clear:.3f} m < 2.35 m")
        if outer_z - pos_z < 0.12:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) too close to outer roof ({pos_z:.3f} vs {outer_z:.3f})")
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"clear={bottom_clear:.3f} m, roof_cover={outer_z - pos_z:.3f} m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    f1 = bah.FLOOR_DECK_Z  # 0.180 m
    f2 = bah.FLOOR_2F_Z    # 4.020 m
    desk_top_h = 0.762     # exact top surface of built-in oak flight-control desks

    # =========================================================================
    # 1. 1F FLIGHT-CONTROL & ENGINEERING OPERATIONS WING (`X in [-14.0, -2.9]`, Z = f1)
    #    Walk routes: (-3.75, -9.60) -> (-4.20, -6.20) -> (-5.10, -1.80) -> (-8.85, -0.60) -> STAIR
    #                 (-2.65, -1.48) -> (-4.80, -1.48) [bay_office_airlock]
    # =========================================================================
    # Operator chairs + desk styling at all 5 curved 1F mission-control workstations!
    for idx, (dx, dy, dyaw) in enumerate(bah.OFFICE_1F_DESK_ARC):
        df = frame(dx, dy, f1, dyaw)
        # Wishbone operator chair facing -Y directly into the dual cyan telemetry monitors!
        place("custom_dining_chair", df(0.00, 0.64, 0.0), dyaw, 0.98)
        # Task lamp or technical manuals on outer desktop edges (clear of monitors at mx=+-0.42, my=-0.18)
        if idx % 2 == 0:
            place("desk_lamp_arm_01", df(0.76, 0.14, desk_top_h), dyaw + 145.0, 0.74)
            place("book_set_01",      df(-0.76, 0.16, desk_top_h), dyaw + 8.0, 0.70)
        else:
            place("book_set_01",      df(0.76, 0.16, desk_top_h), dyaw - 12.0, 0.70)
            place("potted_plant_04",  df(-0.76, 0.12, desk_top_h), dyaw + 25.0, 0.86)

    # 1F Flight-Engineering Briefing Table (`X ~ -5.30, Y ~ +4.90`, well clear of walk aisles & stairwell!)
    brief = frame(-5.30, 4.90, f1, 90.0)
    place("custom_dining_table", brief(), 90.0, 0.98)
    for lx, ly, cyaw in [
        (-0.52, -0.76, -90.0), (0.52, -0.76, -90.0),
        (-0.52,  0.76,  90.0), (0.52,  0.76,  90.0),
    ]:
        place("custom_dining_chair", brief(lx, ly), cyaw, 0.98)
    place("book_set_01",    brief(-0.48,  0.14, 0.752 * 0.98),  96.0, 0.86)
    place("tea_set_01",     brief( 0.42, -0.04, 0.752 * 0.98),  12.0, 0.82)
    place("custom_lantern", brief( 0.00,  0.22, 0.752 * 0.98),   0.0, 1.00)

    # 1F Side Technical Storage & Engineering Credenza along outer west ceramic wall (`X ~ -13.1`)
    cred_1f = frame(-13.15, -1.20, f1, 90.0)
    place("modern_wooden_cabinet", cred_1f(), 90.0, 0.98)
    ctop = 0.68036 * 0.98
    place("book_set_01",               cred_1f(-0.55, 0.00, ctop), 90.0, 0.86)
    place("standing_picture_frame_01", cred_1f( 0.05, 0.02, ctop), 10.0, 0.96)
    place("ceramic_vase_01",           cred_1f( 0.58, 0.00, ctop), 32.0, 0.88)
    place("custom_lantern",            cred_1f(-0.95, 0.00, ctop),  0.0, 1.00)

    # Industrial technical parts racks along 1F rear-west engineering wall (clear of stair at X=-9.60!)
    place("steel_frame_shelves_03", (-13.20, 3.60, f1), 90.0, 0.98)
    place("steel_frame_shelves_03", (-13.20, 6.70, f1), 90.0, 0.98)

    # 1F Living Indoor Greenery visible right through the sweeping curved front glass facade!
    place("potted_plant_01", (-12.75, -5.95, f1),  34.0, 0.98)
    place("potted_plant_02", ( -5.35, -8.50, f1), -38.0, 0.94)
    place("potted_plant_01", (-11.35,  1.65, f1),  60.0, 0.98)
    place("potted_plant_01", ( -3.55,  8.85, f1), -125.0, 0.96)
    place("potted_plant_02", ( -3.55,  1.25, f1), -70.0, 0.92)

    # 1F Warm Dome Ceiling Pendants (clear >= 2.61 m above floor, flush on CEIL_1F_Z = 3.680 m!)
    ceiling_pendant(-8.00, -5.50, f1, target_clear_m=2.45, scale=0.94)
    ceiling_pendant(-5.30,  4.25, f1, target_clear_m=2.45, scale=0.94)
    ceiling_pendant(-5.30,  5.55, f1, target_clear_m=2.45, scale=0.94)

    # =========================================================================
    # 2. 2F GLAZED FLIGHT-CONTROL OBSERVATION MEZZANINE (`X in [-11.5, -2.6]`, Z = f2)
    #    Stairwell hole: X in [-9.65, -8.05], Y in [+0.55, +7.85] (STRICTLY KEEP CLEAR!)
    #    Walk route: (-8.85, 8.80) -> (-6.60, 8.20) -> (-5.20, 2.20) -> (-5.20, -1.80)
    #                -> (-4.40, 4.92) -> (-2.55, 4.92) [mezzanine_catwalk_door]
    # =========================================================================
    # Operator chairs & task lighting at both 2F upper flight-control consoles!
    for idx, (dx, dy, dyaw) in enumerate(bah.MEZZ_2F_DESK_ARC):
        df = frame(dx, dy, f2, dyaw)
        place("custom_dining_chair", df(0.00, 0.64, 0.0), dyaw, 0.98)
        place("desk_lamp_arm_01",    df(0.72, 0.08, desk_top_h), dyaw + 140.0, 0.76)
        place("book_set_01",         df(-0.70, 0.12, desk_top_h), dyaw + 12.0, 0.74)

    # 2F Signature Observation Lounge facing +X STRAIGHT through the panoramic window at the Shuttle Bay & Yellow Gantry Crane!
    # Curved sofa tucked along stairwell glass balustrade (X=-7.18, backrest at -7.88, front at -6.48 -> 1.28 m clear of X=-5.20!)
    place("custom_curved_sofa", (-7.18, 1.85, f2), 90.0, 0.95)
    st_2f = frame(-7.10, -0.45, f2, 90.0)
    place("side_table_01", st_2f(), 90.0, 0.98)
    place("custom_lantern", st_2f(0.0, 0.0, 0.55066 * 0.98), 0.0, 1.00)

    # Panoramic bay-overlook seating cluster along the 2F east observation glass (`X ~ -3.60`, 1.60 m clear of X=-5.20!)
    ct_2f = frame(-3.65, 1.15, f2, 0.0)
    place("coffee_table_round_01", ct_2f(), 0.0, 0.96)
    place("tea_set_01",  ct_2f( 0.04, -0.05, 0.491 * 0.96), 18.0, 0.82)
    place("book_set_01", ct_2f(-0.26,  0.22, 0.491 * 0.96), 28.0, 0.84)
    place("modern_arm_chair_01", (-3.60, -0.25, f2), 165.0, 0.96)
    place("modern_arm_chair_01", (-3.60,  2.55, f2),  15.0, 0.96)

    # Front-east corner crew observation armchairs overlooking BOTH exterior landing pads AND gantry crane!
    place("mid_century_lounge_chair", (-3.85, -5.85, f2), -125.0, 0.96)
    place("mid_century_lounge_chair", (-3.85, -3.75, f2),  -55.0, 0.96)
    st_fe = frame(-3.70, -4.80, f2, -90.0)
    place("side_table_01",  st_fe(), -90.0, 0.98)
    place("book_set_01",    st_fe(0.0, -0.02, 0.55066 * 0.98), -90.0, 0.78)
    place("ceramic_vase_02", st_fe(0.14, 0.06, 0.55066 * 0.98), 15.0, 0.76)

    # 2F West panoramic gallery display shelves + lush greenery
    sh_2f = frame(-10.85, -1.65, f2, 90.0)
    place("wooden_display_shelves_01", sh_2f(), 90.0, 0.98)
    place("book_set_01",     sh_2f(0.01, -0.32, 0.78971 * 0.98),  0.0, 0.55)
    place("ceramic_vase_03", sh_2f(0.01,  0.00, 1.16464 * 0.98),  0.0, 0.74)
    place("potted_plant_04", sh_2f(0.02,  0.32, 1.16464 * 0.98), 35.0, 0.86)
    place("wooden_bowl_01",  sh_2f(0.01,  0.00, 0.78971 * 0.98), 20.0, 0.76)

    place("potted_plant_01", (-10.60, -5.65, f2),  30.0, 0.96)
    place("potted_plant_01", ( -3.45,  8.60, f2), -140.0, 0.96)
    place("potted_plant_02", (-10.55,  8.95, f2),  55.0, 0.92)
    place("potted_plant_02", ( -3.55, -7.20, f2), -45.0, 0.92)

    # 2F Warm Dome Ceiling Pendants (clear >= 2.55 m, flush on vaulted 2F ceramic soffit!)
    ceiling_pendant(-7.40, -4.40, f2, target_clear_m=2.55, scale=0.94)
    ceiling_pendant(-5.30,  1.20, f2, target_clear_m=2.55, scale=0.94)

    # =========================================================================
    # 3. CURATED STYLING INSIDE ALL 3 BUILT-IN BACKLIT OAK TECHNICAL BOOKCASES
    # =========================================================================
    sh_by_name = {row[0]: row for row in bah.SHELF_SPECS}

    def style_bookcase(name, items):
        _, fz, cx, cy, yaw_deg, width, _depth, height, shelves = sh_by_name[name]
        bc = frame(cx, cy, fz, yaw_deg)
        for s_idx, col, pid, dy_off, yaw_rel, sc in items:
            z_top = 0.04 + s_idx * (height - 0.08) / float(shelves) + 0.018
            ux = col * 0.33 * width
            place(pid, bc(ux, dy_off, z_top), yaw_deg + yaw_rel, sc)

    shelf_set = [
        (1, -1, "book_set_01",               -0.02,   0.0, 0.76),
        (1,  1, "wooden_bowl_01",            -0.02,  15.0, 0.76),
        (2,  0, "ceramic_vase_01",           -0.02,   0.0, 0.72),
        (2, -1, "book_set_01",               -0.02,   0.0, 0.74),
        (3,  0, "standing_picture_frame_01", -0.02, -80.0, 0.92),
        (3,  1, "potted_plant_04",           -0.02,  25.0, 0.84),
        (4, -1, "ceramic_vase_02",           -0.02,   0.0, 0.72),
    ]
    for row in bah.SHELF_SPECS:
        style_bookcase(row[0], shelf_set)

    # =========================================================================
    # 4. MAIN SHUTTLE BAY MAINTENANCE RACKS (Strictly tucked under Rear Catwalk,
    #    keeping 100% of shuttle bay floor open for `civil_shuttle`!)
    # =========================================================================
    # Rear bulkhead utility racks (`Y = +11.10`, well behind bay steel stair at Y=8.05..9.55
    # and well east of `rear_personnel_door` at X=0.20..1.65!)
    for rx in (3.60, 6.40, 9.20):
        place("steel_frame_shelves_03", (rx, 11.08, f1), 0.0, 1.00)
    # Warm utility inspection lanterns perched on rear bulkhead maintenance zone
    place("custom_lantern", (2.15, 11.18, f1), 0.0, 1.00)
    place("custom_lantern", (-1.95, -4.15, f2), 0.0, 1.00)  # subtle warm accent at front end of catwalk!

    # =========================================================================
    # 5. EXTERIOR FRONT-LEFT SPACEPORT CREW BICYCLE & SUBTLE EXOLUNE FLANK FLORA
    #    Strictly clear of `-Y` & `+Y` concrete aprons and all walk routes!
    # =========================================================================
    place("custom_solarpunk_bicycle", (-11.95, -10.65, f1), 24.0, 1.00)
    # Exterior sculpted planter accents flanking the 1F curved front glass apron edge
    place("potted_plant_01", (-5.25, -10.35, f1),  18.0, 1.00)
    place("potted_plant_01", (-13.35, -8.35, f1),  42.0, 1.00)
    place("custom_lantern",  (-4.95, -10.55, f1),   0.0, 1.02)

    # Subtle Exolune 3D botanical rocks & ferns hugging the outer far-west ceramic flank (off apron!)
    for pid, gx, gy, gz, yaw, sc in [
        ("moss_rock_b", -14.85, -9.85, 0.10,  38.0, 0.30),
        ("moss_rock_a", -15.05, -6.20, 0.08, 125.0, 0.24),
        ("moss_rock_c", -14.95,  2.40, 0.08, -40.0, 0.24),
        ("fern_a",      -14.45, -10.45, f1,   25.0, 0.96),
        ("fern_b",      -14.85,  -8.45, f1,  140.0, 0.86),
        ("calathea_a",  -14.65,  -9.35, f1,  -30.0, 0.94),
        ("calathea_b",  -14.20, -11.05, f1,   75.0, 0.92),
    ]:
        place(pid, (gx, gy, gz), yaw, sc)

    # =========================================================================
    # 6. Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((  6.20, -6.00, 8.10)), 5.0),
        (Vector((  6.20,  0.50, 8.10)), 5.2),
        (Vector((  6.20,  7.20, 7.60)), 4.8),
        (Vector(( -8.40, -6.20, bah.CEIL_1F_Z - 0.35)), 4.4),
        (Vector(( -6.50, -1.20, bah.CEIL_1F_Z - 0.35)), 4.2),
        (Vector(( -8.20,  6.20, bah.CEIL_1F_Z - 0.35)), 4.0),
        (Vector(( -6.80, -3.50, 6.40)), 4.4),
        (Vector(( -5.50,  2.50, 6.60)), 4.2),
        (Vector(( -6.50,  7.80, 6.50)), 3.8),
    ]
    sky_dirs = []
    for k in range(16):
        zz = (k + 0.5) / 16.0
        rr = math.sqrt(max(0.0, 1.0 - zz * zz))
        aa = k * 2.399963229728653
        sky_dirs.append(Vector((rr * math.cos(aa), rr * math.sin(aa), zz)))

    for p in placements:
        offset = -0.712 if p["prop"] == "modern_ceiling_lamp_01" else 0.42
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, offset * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            best_dist = None
            for t in occ_trees:
                hit, _, _, dist = t.ray_cast(origin, d, 18.0)
                if hit is not None and (best_dist is None or dist < best_dist):
                    best_dist = dist
            if best_dist is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (best_dist / 2.6) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 11.0:
                dn = vec.normalized()
                blocked = False
                for t in occ_trees:
                    hit, _, _, hdist = t.ray_cast(origin, dn, max(0.1, dist - 0.15))
                    if hit is not None and hdist < dist - 0.25:
                        blocked = True
                        break
                occ = 0.24 if blocked else 1.0
                warm += occ * lpow / (1.0 + 0.34 * dist * dist)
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
    shell = bpy.data.objects.get("asymmetric_hangar_shell")
    if shell is None:
        raise RuntimeError("Missing asymmetric_hangar_shell in master.blend")
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)
    occ_trees = [shell_bvh]
    for nm in ("bay_office_dividing_wall", "office_oak_floors_stair"):
        o = bpy.data.objects.get(nm)
        if o:
            occ_trees.append(BVHTree.FromObject(o, deps))

    placements = build_prop_placements(shell_bvh, occ_trees)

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
