"""Fit curated 2-storey fablab & maker workshop furnishings, worktable styling,
storage racks, dome ceiling pendants, indoor greenery & exterior solarpunk bicycle onto
`civic_workshop`, matching `civic_workshop-clean.png` and `build_civic_workshop.py`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
All primary furniture is 1:1 human scale (0.95..1.02), all overhead pendants hang >= 2.35 m
above floor with >= 0.12 m roof/slab cavity cover, and all walkable routes + straight stair +
all 4 interactive CITYDOR1 doorways remain completely clear.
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
import build_civic_workshop as bcw

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
LAMP_NATIVE_H = 0.9515515  # modern_ceiling_lamp_01 local z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree, occ_trees: list[BVHTree]):
    """Curated 2-storey maker workshop & mezzanine furniture + exterior plaza accents."""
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

    def ceiling_pendant(x, y, storey_floor_z, target_clear_m=2.50, scale=0.94, under_mezz=False):
        """Mount modern_ceiling_lamp_01 flush to ceiling soffit with >= 2.35 m floor clearance
        and >= 0.12 m solid slab or outer roof cover."""
        chits = [t.ray_cast(Vector((x, y, storey_floor_z + 1.50)), Vector((0.0, 0.0, 1.0)), 8.0)[0] for t in occ_trees]
        valid_c = [h.z for h in chits if h is not None and h.z > storey_floor_z + 1.60]
        if not valid_c:
            raise ValueError(f"No ceiling soffit above pendant ({x:.2f}, {y:.2f})")
        actual_ceil_z = min(valid_c)
        if under_mezz:
            upper_limit_z = bcw.FLOOR_2F_Z
        else:
            outer_hit = shell_bvh.ray_cast(Vector((x, y, 14.0)), Vector((0.0, 0.0, -1.0)), 16.0)[0]
            upper_limit_z = float(outer_hit.z) if outer_hit is not None else 99.0

        lamp_h = LAMP_NATIVE_H * scale
        desired_pos_z = storey_floor_z + target_clear_m + lamp_h
        max_safe_z = upper_limit_z - 0.125
        pos_z = max(actual_ceil_z + 0.004, min(desired_pos_z, max_safe_z))
        # Ensure attachment flush to soffit when vault is higher than desired_pos_z
        if actual_ceil_z <= max_safe_z:
            pos_z = max(actual_ceil_z + 0.004, pos_z)
        bottom_clear = (pos_z - lamp_h) - storey_floor_z
        if bottom_clear < 2.35:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) hangs too low: {bottom_clear:.3f} m < 2.35 m")
        if upper_limit_z - pos_z < 0.12:
            raise ValueError(
                f"Pendant ({x:.2f}, {y:.2f}) too close to upper limit ({pos_z:.3f} vs {upper_limit_z:.3f})"
            )
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"clear={bottom_clear:.3f} m, cover={upper_limit_z - pos_z:.3f} m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    f1 = bcw.FLOOR_1F_Z  # 0.120 m
    f2 = bcw.FLOOR_2F_Z  # 3.850 m

    # =========================================================================
    # 1. 1F GROUND WORKSHOP STYLING (Benchtop task lamps, manuals, parts bowls,
    #    rear collaboration project table, industrial storage racks & greenery)
    # =========================================================================
    for idx, (_name, fz, cx, cy, yaw_deg, w, _d, h) in enumerate(bcw.WORKBENCH_SPECS):
        bf = frame(cx, cy, fz, yaw_deg)
        # Articulated task lamp + workshop reference manuals + turned wooden parts bowl
        if idx in (0, 2, 3):
            place("desk_lamp_arm_01", bf(-0.34 * w, -0.22, h), yaw_deg + 145.0, 0.78)
        place("book_set_01",    bf( 0.24 * w,  0.22, h), yaw_deg + 10.0, 0.76)
        place("wooden_bowl_01", bf(-0.12 * w,  0.20, h), yaw_deg + 25.0, 0.80)

    # 1F Maker Critique & Project Collaboration Table (`(-4.20, +1.85)`, well clear of aisles!)
    proj_tbl = frame(-4.20, 1.85, f1, 0.0)
    place("custom_dining_table", proj_tbl(), 0.0, 0.98)
    for lx, ly, cyaw in [
        (-0.55, -0.76,   0.0), (0.55, -0.76,   0.0),
        (-0.55,  0.76, 180.0), (0.55,  0.76, 180.0),
    ]:
        place("custom_dining_chair", proj_tbl(lx, ly), cyaw, 0.98)
    ttop = 0.752 * 0.98
    place("book_set_01",    proj_tbl(-0.46,  0.08, ttop),  12.0, 0.84)
    place("tea_set_01",     proj_tbl( 0.44, -0.06, ttop), -15.0, 0.82)
    place("custom_lantern", proj_tbl( 0.00,  0.12, ttop),   0.0, 1.00)

    # 1F East Fablab Technical Credenza & Industrial Shelving Racks
    cred_1f = frame(9.75, 2.85, f1, -90.0)
    place("modern_wooden_cabinet", cred_1f(), -90.0, 0.98)
    ctop = 0.68036 * 0.98
    place("book_set_01",               cred_1f(-0.55, 0.00, ctop), -90.0, 0.84)
    place("standing_picture_frame_01", cred_1f( 0.08, 0.02, ctop), -10.0, 0.96)
    place("ceramic_vase_01",           cred_1f( 0.62, 0.00, ctop),  24.0, 0.88)
    place("custom_lantern",            cred_1f(-0.95, 0.00, ctop),   0.0, 1.00)

    place("steel_frame_shelves_03", ( 8.35, 7.70, f1), 0.0, 0.98)
    place("steel_frame_shelves_03", (-7.45, 7.65, f1), 0.0, 0.98)

    # 1F Living Indoor Greenery visible right through the wide arched glazing!
    place("potted_plant_01", (-5.75, -8.25, f1),  28.0, 0.98)
    place("potted_plant_01", (10.55, -7.20, f1), -42.0, 0.98)
    place("potted_plant_01", (-12.15, -6.30, f1), 45.0, 0.96)
    place("potted_plant_01", ( 3.15,  8.15, f1), -135.0, 0.96)
    place("potted_plant_02", (-2.28, -8.45, f1),  18.0, 0.94)
    place("potted_plant_02", ( 2.28, -8.45, f1), -18.0, 0.94)

    # 1F Dome Ceiling Pendants under Mezzanine Soffit (`CEIL_1F_Z = 3.570 m`, clear = 2.56 m >= 2.35 m!)
    ceiling_pendant(-4.20,  1.85, f1, target_clear_m=2.55, scale=0.94, under_mezz=True)
    ceiling_pendant( 1.50,  4.80, f1, target_clear_m=2.55, scale=0.94, under_mezz=True)
    ceiling_pendant( 6.80,  3.60, f1, target_clear_m=2.55, scale=0.94, under_mezz=True)
    ceiling_pendant(-10.10, 3.40, f1, target_clear_m=2.55, scale=0.94, under_mezz=True)

    # =========================================================================
    # 2. 2F MEZZANINE GALLERY (Design & Electronics Worktables, Lounge Cluster,
    #    Studio Storage Racks & Vaulted Ceiling Dome Pendants)
    # =========================================================================
    for idx, (_name, fz, cx, cy, yaw_deg, w, _d, h) in enumerate(bcw.MEZZ_TABLE_SPECS):
        tf = frame(cx, cy, fz, yaw_deg)
        if idx in (0, 1):
            # 4 maker chairs seated cleanly around each long 2F design worktable!
            for lx, ly, cyaw in [
                (-0.62, -0.78,   0.0), (0.62, -0.78,   0.0),
                (-0.62,  0.78, 180.0), (0.62,  0.78, 180.0),
            ]:
                place("custom_dining_chair", tf(lx, ly), yaw_deg + cyaw, 0.98)
            place("desk_lamp_arm_01", tf( 0.02, -0.26, h), yaw_deg + 150.0, 0.76)
            place("book_set_01",      tf(-0.08,  0.24, h), yaw_deg + 8.0, 0.76)
            place("potted_plant_04",  tf( 0.42 * w, -0.22, h), yaw_deg + 30.0, 0.86)
        else:
            # 3 maker chairs around the north electronics worktable
            for lx, ly, cyaw in [
                (-0.55, -0.76,   0.0), (0.55, -0.76,   0.0), (0.00, 0.76, 180.0),
            ]:
                place("custom_dining_chair", tf(lx, ly), yaw_deg + cyaw, 0.98)
            place("desk_lamp_arm_01", tf(0.00,  0.18, h), yaw_deg + 35.0, 0.76)
            place("book_set_01",      tf(-0.34 * w, -0.18, h), yaw_deg - 10.0, 0.76)
            place("custom_lantern",   tf( 0.34 * w, -0.18, h), yaw_deg, 1.00)

    # 2F East-Rear Design Critique Lounge Cluster (`(7.80, 6.35)`, clear of route at Y = 4.15!)
    ct_2f = frame(7.80, 6.35, f2, 0.0)
    place("coffee_table_round_01", ct_2f(), 0.0, 0.96)
    place("tea_set_01",  ct_2f( 0.06, -0.05, 0.491 * 0.96), 22.0, 0.82)
    place("book_set_01", ct_2f(-0.26,  0.22, 0.491 * 0.96), 34.0, 0.82)
    place("modern_arm_chair_01", (6.45, 6.20, f2), -80.0, 0.96)
    place("modern_arm_chair_01", (9.15, 6.20, f2),  80.0, 0.96)

    # 2F Industrial Storage Racks & Display Shelves
    place("steel_frame_shelves_03", ( 2.20, 8.15, f2), 0.0, 0.98)
    place("steel_frame_shelves_03", (-6.80, 7.60, f2), 0.0, 0.98)

    sh_2f = frame(-11.35, -1.30, f2, 90.0)
    place("wooden_display_shelves_01", sh_2f(), 90.0, 0.98)
    place("book_set_01",     sh_2f(0.01, -0.30, 0.78971 * 0.98),  0.0, 0.56)
    place("ceramic_vase_02", sh_2f(0.01,  0.00, 1.16464 * 0.98),  0.0, 0.74)
    place("potted_plant_04", sh_2f(0.02,  0.30, 1.16464 * 0.98), 35.0, 0.84)

    # 2F Indoor Greenery & Accent Lanterns
    place("potted_plant_01", (10.95, -0.80, f2), -145.0, 0.96)
    place("potted_plant_01", (-6.40,  0.90, f2),   40.0, 0.96)
    place("potted_plant_01", ( 0.65,  7.50, f2), -125.0, 0.96)
    place("potted_plant_02", (-10.10, 6.75, f2),   55.0, 0.92)
    place("potted_plant_02", (10.95,  5.60, f2), -105.0, 0.92)

    # 2F Vaulted Timber Ceiling Dome Pendants (`>= 2.55 m` clear, `>= 0.45 m` roof cover!)
    ceiling_pendant( 7.80,  6.35, f2, target_clear_m=2.60, scale=0.94, under_mezz=False)
    ceiling_pendant(-9.40, -0.40, f2, target_clear_m=2.55, scale=0.94, under_mezz=False)

    # =========================================================================
    # 3. EXTERIOR FRONT PLAZA COMMUNITY BICYCLE & ENTRY PLANTERS
    #    Strictly clear of `-Y` main approach & `-X` studio door path!
    # =========================================================================
    place("custom_solarpunk_bicycle", ( 5.45, -10.30, f1), -22.0, 1.00)
    place("potted_plant_01",          ( 3.55, -10.05, f1), -25.0, 1.00)
    place("potted_plant_01",          (-3.55, -10.05, f1),  25.0, 1.00)
    place("custom_lantern",           ( 3.25, -10.25, f1),   0.0, 1.02)
    place("custom_lantern",           (-3.25, -10.25, f1),   0.0, 1.02)

    # =========================================================================
    # 4. Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((-3.20, -6.00, 3.30)), 4.6),
        (Vector(( 0.80, -4.80, 3.50)), 4.8),
        (Vector(( 6.80, -5.80, 3.30)), 4.6),
        (Vector(( 5.00, -1.80, 3.10)), 4.4),
        (Vector((-10.20, -3.50, 3.10)), 4.0),
        (Vector(( 1.20,  5.50, 3.10)), 4.0),
        (Vector(( 3.20,  1.80, 6.60)), 4.8),
        (Vector(( 7.50,  1.80, 6.50)), 4.6),
        (Vector((-3.60,  4.80, 6.20)), 4.2),
        (Vector((-10.00, -1.20, 6.00)), 4.0),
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
    shell = bpy.data.objects.get("civic_workshop_shell")
    if shell is None:
        raise RuntimeError("Missing civic_workshop_shell in master.blend")
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)
    occ_trees = [shell_bvh]
    for nm in ("workshop_timber_soffit", "mezzanine_ceil_soffit", "mezzanine_oak_stair"):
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
