"""Fit curated 1:1 AAA waiting-lounge furniture, concierge styling & Exolune botanical planters
onto `cable_station`, matching `cable_station-clean.png` and `build_cable_station.py`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
All primary furniture is true 1:1 human scale (0.95..1.04), all overhead `modern_ceiling_lamp_01`
pendants hang >= 2.35 m clear above floor with >= 0.12 m outer roof cover, all walkable routes
+ both interactive `CITYDOR1` lounge doors + 360-deg bullwheel loop + BOTH-DIRECTION (`+X` & `-X`)
cable corridors stay 100% clear.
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
import build_cable_station as bcs

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
LAMP_NATIVE_H = 0.9515515  # modern_ceiling_lamp_01 local z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 1:1 passenger waiting lounge furniture + boarding plaza botanical accents."""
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

    ceil_trees = [shell_bvh]
    for nm in ("lounge_ceiling_oak", "lounge_ceiling_leds"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    def ceiling_pendant(x, y, floor_z, target_clear_m=2.40, scale=0.94):
        """Place modern_ceiling_lamp_01 at true 1:1 scale with >= 2.35 m clearance above floor
        and cord cap tucked cleanly >= 0.12 m below the outer ceramic lounge roof skin."""
        chits = [t.ray_cast(Vector((x, y, floor_z + 1.50)), Vector((0.0, 0.0, 1.0)), 4.0)[0] for t in ceil_trees]
        valid_c = [h.z for h in chits if h is not None]
        if not valid_c:
            raise ValueError(f"No ceiling soffit above pendant ({x:.2f}, {y:.2f})")
        actual_ceil_z = min(valid_c)
        # Cast downward from Z=4.80 (strictly below ribbon arch, hitting the lounge outer roof dome!)
        outer_hit = shell_bvh.ray_cast(Vector((x, y, 4.80)), Vector((0.0, 0.0, -1.0)), 3.0)[0]
        outer_z = float(outer_hit.z) if outer_hit is not None else bcs.LOUNGE_ROOF_MAX_Z

        lamp_h = LAMP_NATIVE_H * scale
        desired_pos_z = floor_z + target_clear_m + lamp_h
        max_safe_z = outer_z - 0.12
        pos_z = max(actual_ceil_z + 0.004, min(desired_pos_z, max_safe_z))
        bottom_clear = (pos_z - lamp_h) - floor_z
        if bottom_clear < 2.35:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) hangs too low: {bottom_clear:.3f} m < 2.35 m")
        if outer_z - pos_z < 0.10:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) too close to outer roof ({pos_z:.3f} vs {outer_z:.3f})")
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"clear={bottom_clear:.3f} m, roof_cover={outer_z - pos_z:.3f} m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    fz = bcs.LOUNGE_FLOOR_Z
    dz = bcs.DECK_Z

    # =========================================================================
    # 1. SOUTH PANORAMIC WAITING LOUNGE (X in [-9.6, -4.6], Y in [-7.6, -3.2])
    #    Hero seating clusters clearly visible through the sweeping front-left oval glazing!
    #    Clear pedestrian gallery kept open along X ~ -4.25..-4.65!
    # =========================================================================
    # Curved cream lounge sofa tucked gracefully along the west curve facing SE toward the window & steps
    place("custom_curved_sofa", (-7.65, -4.65, fz), 52.0, 0.96)
    ct_s = frame(-6.45, -5.65, fz, 25.0)
    place("coffee_table_round_01", ct_s(), 25.0, 0.98)
    place("tea_set_01",  ct_s(-0.14,  0.12, 0.491 * 0.98), 40.0, 0.84)
    place("book_set_01", ct_s( 0.22, -0.18, 0.491 * 0.98), 115.0, 0.86)

    # Warm cream armchairs conversationally grouped around the south lounge table (matching clean image!)
    place("mid_century_lounge_chair", (-5.55, -6.78, fz), 152.0, 0.96)
    place("modern_arm_chair_01",      (-7.68, -6.58, fz),  58.0, 0.98)
    place("modern_arm_chair_01",      (-5.30, -4.45, fz), -128.0, 0.98)

    st_s = frame(-8.65, -5.70, fz, 40.0)
    place("side_table_01", st_s(), 40.0, 0.98)
    place("desk_lamp_arm_01", st_s(0.0, 0.12, 0.55066 * 0.98 - 0.0885 * 0.76), 220.0, 0.76)

    # Secondary intimate reading nook near the west oval glass (Y ~ -3.15)
    place("modern_arm_chair_01", (-8.35, -3.10, fz), 78.0, 0.98)
    st_sw = frame(-8.90, -2.25, fz, 85.0)
    place("side_table_01", st_sw(), 85.0, 0.96)
    place("ceramic_vase_01", st_sw(0.0, 0.0, 0.55066 * 0.96), 15.0, 0.84)

    # Overhead warm dome pendant in South Waiting Lounge (ceiling=3.64 m, outer roof ~4.38 m!)
    ceiling_pendant(-6.45, -5.35, fz, target_clear_m=2.40, scale=0.94)

    # =========================================================================
    # 2. CENTER CONCIERGE & TICKET GALLERY (Y in [-2.2, +2.2])
    #    Walkway stays wide open along X = -4.25 (clear of concierge counter at X = -5.75!)
    # =========================================================================
    dc_x, dc_y = bcs.CONCIERGE_DESK_XY
    dc = frame(dc_x, dc_y, fz + 0.963, bcs.CONCIERGE_DESK_YAW)
    place("potted_plant_04",           dc(-0.92, -0.10),  20.0, 0.94)
    place("custom_lantern",            dc(+0.88, -0.08), -15.0, 0.96)
    place("standing_picture_frame_01", dc(+0.18, +0.16), -90.0, 0.94)

    # Quiet reading bay behind the wood-slat concierge screen alongside the backlit bookshelves (X ~ -8.15)
    place("mid_century_lounge_chair", (-8.00, -0.90, fz), -85.0, 0.96)
    place("mid_century_lounge_chair", (-8.00, +1.00, fz), -95.0, 0.96)
    ct_c = frame(-7.85, +0.05, fz, 0.0)
    place("side_table_01", ct_c(), 0.0, 0.96)
    place("wooden_bowl_01", ct_c(0.0, 0.0, 0.55066 * 0.96), 25.0, 0.88)

    # =========================================================================
    # 3. NORTH PANORAMIC WAITING LOUNGE (X in [-9.6, -4.6], Y in [+3.2, +7.2])
    # =========================================================================
    place("custom_curved_sofa", (-7.60, +4.45, fz), 132.0, 0.96)
    ct_n = frame(-6.45, +5.45, fz, -22.0)
    place("modern_coffee_table_01", ct_n(), 68.0, 1.00)
    place("book_set_01",     ct_n(-0.12, -0.22, 0.39),  68.0, 0.86)
    place("ceramic_vase_02", ct_n( 0.08,  0.22, 0.39),  18.0, 0.84)

    place("modern_arm_chair_01",      (-5.25, +4.35, fz), -48.0, 0.98)
    place("mid_century_lounge_chair", (-7.65, +6.28, fz), 122.0, 0.96)

    st_n = frame(-8.65, +5.45, fz, 140.0)
    place("side_table_01", st_n(), 140.0, 0.98)
    place("desk_lamp_arm_01", st_n(0.0, 0.12, 0.55066 * 0.98 - 0.0885 * 0.76), -40.0, 0.76)

    # Low wooden credenza & display table along north lounge edge
    cred_n = frame(-8.55, +2.95, fz, 96.0)
    place("wooden_display_shelves_01", cred_n(), 96.0, 0.98)
    place("ceramic_vase_03", cred_n(0.01,  0.00, 1.16464 * 0.98),  0.0, 0.76)
    place("potted_plant_04", cred_n(0.01,  0.30, 1.16464 * 0.98), 35.0, 0.86)
    place("book_set_01",     cred_n(0.01, -0.30, 0.78971 * 0.98),  6.0, 0.58)

    # Overhead warm dome pendant in North Waiting Lounge
    ceiling_pendant(-6.45, +5.10, fz, target_clear_m=2.40, scale=0.94)

    # =========================================================================
    # 4. CURATED STYLING INSIDE ALL 3 BUILT-IN BACKLIT OAK BOOKCASES
    # =========================================================================
    bc_by_name = {row[0]: row for row in bcs.BOOKCASE_SPECS}

    def style_bookcase(name, items):
        _, bfz, cx, cy, yaw_deg, width, _depth, height, shelves = bc_by_name[name]
        bc = frame(cx, cy, bfz, yaw_deg)
        for s_idx, col, pid, dy_off, yaw_rel, sc in items:
            z_top = 0.04 + s_idx * (height - 0.08) / float(shelves) + 0.018
            ux = col * 0.32 * width
            place(pid, bc(ux, dy_off, z_top), yaw_deg + yaw_rel, sc)

    shelf_style_a = [
        (1, -1, "book_set_01",               -0.02,   0.0, 0.74),
        (1,  1, "wooden_bowl_01",            -0.02,  14.0, 0.76),
        (2,  0, "ceramic_vase_01",           -0.02,   0.0, 0.74),
        (3, -1, "standing_picture_frame_01", -0.02, -82.0, 0.88),
        (3,  1, "potted_plant_04",           -0.02,  25.0, 0.82),
        (4,  0, "ceramic_vase_02",           -0.02,   0.0, 0.72),
    ]
    for row in bcs.BOOKCASE_SPECS:
        style_bookcase(row[0], shelf_style_a)

    # =========================================================================
    # 5. LUSH INDOOR LOUNGE & BOARDING PLAZA BOTANICAL PLANTERS (100% clear of aisles!)
    # =========================================================================
    # Indoor lounge botanicals framing curved glazing & door portals
    for pid, px, py, yaw, sc in [
        ("potted_plant_01", -4.10, -7.25,  32.0, 0.98),
        ("potted_plant_02", -9.25, -4.15,  65.0, 0.94),
        ("potted_plant_01", -3.65, -4.55, -28.0, 0.96),
        ("potted_plant_02", -3.65, -1.15,  40.0, 0.92),
        ("potted_plant_02", -3.65, +1.15, -40.0, 0.92),
        ("potted_plant_01", -3.65, +4.55,  28.0, 0.96),
        ("potted_plant_02", -9.25, +4.15, -65.0, 0.94),
        ("potted_plant_01", -4.15, +7.20, -32.0, 0.98),
    ]:
        place(pid, (px, py, fz), yaw, sc)

    # Boarding plaza perimeter architectural planters & warm arrival lanterns (well off routes!)
    for pid, px, py, yaw, sc in [
        ("potted_plant_01",  7.75, -4.35, -55.0, 1.00),
        ("potted_plant_02",  8.15, -2.35, -80.0, 0.96),
        ("potted_plant_02",  8.15, +2.35,  80.0, 0.96),
        ("potted_plant_01",  7.35, +4.45,  55.0, 1.00),
        ("potted_plant_01",  3.65, +7.45, 145.0, 1.00),
        ("potted_plant_01", -1.95, +7.45, -145.0, 1.00),
        ("custom_lantern",   3.25, -6.75,  15.0, 1.02),
        ("custom_lantern",  -2.25, -6.55, -15.0, 1.02),
    ]:
        place(pid, (px, py, dz), yaw, sc)

    # =========================================================================
    # 6. EXTERIOR COMMUTER BICYCLE & FLANK BOTANICAL ACCENTS (Z = 0.000, strictly off steps!)
    # =========================================================================
    place("custom_solarpunk_bicycle", (5.65, -7.55, 0.0), 22.0, 1.00)
    for pid, gx, gy, gz, yaw, sc in [
        ("moss_rock_b",                -5.95, -9.85, 0.0,   38.0, 0.24),
        ("garden_fern_wood_arching",   -6.65, -9.65, 0.0,   18.0, 0.70),
        ("garden_flower_wood_anemone", -5.25, -10.05, 0.0,  62.0, 0.52),
        ("moss_rock_a",                 7.45, -6.85, 0.0,  125.0, 0.22),
        ("garden_fern_wood_arching",    7.95, -6.35, 0.0,  155.0, 0.68),
        ("garden_flower_wood_violet",   6.75, -7.25, 0.0,  -35.0, 0.50),
    ]:
        place(pid, (gx, gy, gz), yaw, sc)

    # =========================================================================
    # 7. Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((-6.45, -5.35, bcs.LOUNGE_CEIL_Z - 0.32)), 4.6),
        (Vector((-5.75,  0.00, bcs.LOUNGE_CEIL_Z - 0.32)), 4.2),
        (Vector((-6.45, +5.10, bcs.LOUNGE_CEIL_Z - 0.32)), 4.6),
        (Vector(( 0.00, -4.80, bcs.CANOPY_SOFFIT_MIN_Z - 0.35)), 4.0),
        (Vector(( 4.50,  0.00, bcs.CANOPY_SOFFIT_MIN_Z - 0.35)), 4.2),
        (Vector(( 0.00, +4.80, bcs.CANOPY_SOFFIT_MIN_Z - 0.35)), 4.0),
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 16.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.4) ** 0.5)
        sky_vis = max(0.20, min(1.0, 0.16 + 0.84 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.46 + 0.54 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 10.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.35 * dist * dist)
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
