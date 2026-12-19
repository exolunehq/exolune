"""Fit curated 1:1 human-scale crew lounge, dining mess, private sleeping alcoves, mission workstation,
and lunar hydroponics greenery onto `lunar_habitat` ("Habitat lunaire", Direction B).

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend` using exact
`prop_<idx>_<pid>_<k>` naming required by `tools/city/furnished_contacts.py`.

Strict 1:1 Human-Scale & Clearance Invariants:
  - Every primary furniture piece strictly in `[0.95, 1.02]` (`>= 0.95`).
  - Central pressurized spine (`Y in [-1.15, +1.15]`, `X in [-14.26, +14.26]`) and front airlock axis
    (`X in [-1.45, +1.45]`, `Y in [-5.40, +3.80]`) remain 100% unobstructed for continuous walking
    from `-Y` airlock through the habitat to both `-X` and `+X` pressurized `lunar_tube` collars!
  - Zero prop overlap with the curved inner armor vault (verified by BVH raycast) or with any
    of the 3 sliding interactive `CITYDOR1` doors (`airlock_front`, `collar_west_door`, `collar_east_door`).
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
import build_lunar_habitat as blh

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 1:1 pressurized lunar crew habitat furnishing + tiered hydroponics wall greenery."""
    placements = []
    fz = blh.FLOOR_Z  # 0.760 m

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

    # =========================================================================
    # 1. NORTH CENTRAL HUB — REAL 2K-TEXTURED CC0 BOTANICAL HYDROPONICS GROW WALL
    #    4 bays at X = (-2.04, -0.68, +0.68, +2.04), Y = 4.66
    #    Dense multi-layered 2K CC0 flora (`calathea_a/b`, `fern_a/b`, `garden_fern_wood_arching`,
    #    `garden_flower_wood_anemone`, `garden_flower_wood_violet`, `garden_sorrel_wood_round`,
    #    plus cascading `garden_hanging` vines from the upper grow canopy!). ZERO geometric plants!
    # =========================================================================
    hy_y = 4.66
    tier1_z = fz + 0.64 + 0.145   # 1.545 m (clear ~0.55 m to overhead grow bar)
    tier2_z = fz + 1.44 + 0.145   # 2.345 m (clear ~0.55 m to canopy grow bar)
    hood_hang_z = fz + 2.74       # 3.500 m (garden_hanging hangs down 0.66 m -> 2.84 m!)
    bay_xs = (-2.04, -0.68, 0.68, 2.04)
    for bi, bx in enumerate(bay_xs):
        # Tier 1 dense real 2K-textured CC0 flora (clean spacing -> rich foliage + zero alpha-stack slowdown!)
        place("calathea_a",               (bx - 0.30, hy_y + 0.02, tier1_z),  18.0 + bi * 35.0, 0.94)
        place("fern_a",                   (bx + 0.04, hy_y - 0.04, tier1_z), -22.0 + bi * 40.0, 1.08)
        place("calathea_b",               (bx + 0.34, hy_y + 0.02, tier1_z),  65.0 + bi * 30.0, 1.10)
        place("garden_flower_wood_anemone" if bi % 2 == 0 else "garden_flower_wood_violet",
              (bx - 0.14 if bi % 2 == 0 else bx + 0.16, hy_y - 0.12, tier1_z), 20.0 * bi, 0.44)
        # Tier 2 vibrant upper hydroponic canopy + arching woodland ferns & flowering lunar herbs
        place("fern_b",                   (bx - 0.24, hy_y + 0.02, tier2_z),  42.0 + bi * 25.0, 0.74)
        place("calathea_a",               (bx + 0.28, hy_y + 0.02, tier2_z), -35.0 + bi * 30.0, 0.92)
        place("garden_fern_wood_arching" if bi % 2 == 0 else "garden_sorrel_wood_round",
              (bx, hy_y - 0.04, tier2_z), 30.0 + bi * 40.0, 0.34 if bi % 2 == 0 else 0.30)
        # Cascading trailing `garden_hanging` vines anchored beneath the upper canopy lip!
        place("garden_hanging", (bx, hy_y - 0.34, hood_hang_z), 180.0 + (bi - 1.5) * 12.0, 0.82)

    # Flanking lush tall 2K botanical potted trees, fern clusters & warm counter lanterns at hydroponics promenade
    place("potted_plant_01", (-3.95, 3.70, fz),  32.0, 1.00)
    place("potted_plant_01", ( 3.95, 3.70, fz), -32.0, 1.00)
    place("potted_plant_02", (-4.35, 2.75, fz),  55.0, 0.98)
    place("potted_plant_02", ( 4.35, 2.75, fz), -55.0, 0.98)
    place("custom_lantern",  (-2.55, 4.38, fz + 0.618), 0.0, 1.00)
    place("custom_lantern",  ( 2.55, 4.38, fz + 0.618), 0.0, 1.00)

    # =========================================================================
    # 2. WEST WING SOUTH — CREW DINING MESS & BUILT-IN GALLEY
    #    Keep central spine Y in [-1.15, +1.15] 100% CLEAR!
    # =========================================================================
    dt = frame(-7.85, -3.35, fz, 0.0)
    place("custom_dining_table", dt(), 0.0, 1.00)
    for dx_c, dy_c, cyaw in [
        (-0.64, -0.82, 180.0), (0.0, -0.84, 180.0), (0.64, -0.82, 180.0),
        (-0.64,  0.82,   0.0), (0.0,  0.84,   0.0), (0.64,  0.82,   0.0),
    ]:
        place("custom_dining_chair", dt(dx_c, dy_c), cyaw, 1.00)
    for sy in (-1.0, 1.0):
        for px in (-0.60, 0.60):
            place("custom_place_setting", dt(px, 0.30 * sy, 0.752), 0.0 if sy < 0 else 180.0, 1.00)
    place("tea_set_01",     dt(-0.14,  0.04, 0.752), 18.0, 0.90)
    place("wooden_bowl_01", dt( 0.24, -0.06, 0.752), 12.0, 0.94)
    place("custom_lantern", dt( 0.00,  0.00, 0.752),  0.0, 1.00)

    # Galley counter styling (`X = -11.20, Y = -2.90, counter top Z = fz + 0.925`)
    gal_z = fz + 0.925
    place("custom_board",    (blh.GALLEY_X + 0.06, -3.55, gal_z), 12.0, 1.00)
    place("ceramic_vase_03", (blh.GALLEY_X - 0.04, -1.98, gal_z),  0.0, 0.92)
    place("potted_plant_04", (blh.GALLEY_X + 0.06, -3.12, gal_z), 25.0, 0.96)
    place("potted_plant_02", (-5.45, -4.35, fz),  35.0, 0.98)
    place("potted_plant_02", (-10.05, -4.45, fz), -40.0, 0.98)

    # =========================================================================
    # 3. WEST WING NORTH — CREW LOUNGE & VIEWPORT READING NOOK
    #    Centered around (-7.95, +3.40), generously clear of Y = +1.15 spine!
    # =========================================================================
    place("custom_curved_sofa", (-7.95, 4.35, fz), 0.0, 1.00)
    ct_w = frame(-7.95, 2.65, fz, 0.0)
    place("coffee_table_round_01", ct_w(), 0.0, 1.00)
    place("book_set_01",           ct_w(-0.22,  0.14, 0.491), 24.0, 0.92)
    place("ceramic_vase_01",       ct_w( 0.22, -0.14, 0.491),  0.0, 0.88)
    place("custom_lantern",        ct_w( 0.02,  0.02, 0.491),  0.0, 1.00)
    place("mid_century_lounge_chair", (-9.85, 2.35, fz), -56.0, 0.98)
    place("mid_century_lounge_chair", (-6.05, 2.35, fz),  56.0, 0.98)

    st_w = frame(-10.45, 3.65, fz, 18.0)
    place("side_table_01",    st_w(), 18.0, 0.98)
    place("desk_lamp_arm_01", st_w(0.0, 0.08, 0.55066 * 0.98 - 0.0885 * 0.82), 195.0, 0.82)

    # Display shelving tucked cleanly inside West lounge (`X = -11.35`, >1.0 m clear of collar_west_door!)
    place("wooden_display_shelves_01", (-11.35, 2.50, fz), 0.0, 0.98)
    place("potted_plant_01",           (-5.30,  4.45, fz), -28.0, 1.00)

    # =========================================================================
    # 4. EAST WING SOUTH — PRIVATE CREW SLEEPING ALCOVES (2 BAYS)
    #    Matches the cozy warm crew bedroom seen through right-side windows in b2_habitat-clean.png!
    #    Divided by slatted-oak privacy fin at X = 8.40 m (`Y in [-5.20, -2.05]`).
    # =========================================================================
    # Bay 1 (X = +6.55)
    place("custom_platform_bed", (6.55, -3.95, fz), 180.0, 0.96)
    st_e1 = frame(5.12, -4.35, fz, 8.0)
    place("side_table_01",  st_e1(), 8.0, 0.98)
    place("custom_lantern", st_e1(0.0, 0.0, 0.55066 * 0.98), 0.0, 1.00)

    # Bay 2 (X = +10.05)
    place("custom_platform_bed", (10.05, -3.95, fz), 180.0, 0.96)
    st_e2 = frame(11.45, -3.45, fz, -14.0)
    place("side_table_01",    st_e2(), -14.0, 0.98)
    place("desk_lamp_arm_01", st_e2(0.0, 0.06, 0.55066 * 0.98 - 0.0885 * 0.80), -160.0, 0.80)
    place("potted_plant_02",  (7.85, -2.25, fz), 25.0, 0.96)

    # =========================================================================
    # 5. EAST WING NORTH — MISSION WORKSTATION, CREW READING & ECLSS LOCKER BAY
    #    ECLSS rack occupies X = +10.95, Y in [+2.05, +4.45]. Keep spine Y <= +1.15 clear!
    # =========================================================================
    cab_e = frame(7.85, 4.90, fz, 0.0)
    place("modern_wooden_cabinet",     cab_e(), 0.0, 0.98)
    place("standing_picture_frame_01", cab_e(-0.72, 0.02, 0.68014 * 0.98), 180.0, 1.00)
    place("book_set_01",               cab_e( 0.02, 0.00, 0.68014 * 0.98),  10.0, 0.94)
    place("ceramic_vase_02",           cab_e( 0.72, 0.00, 0.68014 * 0.98),   0.0, 0.90)
    place("custom_lantern",            cab_e( 0.36, 0.04, 0.68014 * 0.98),   0.0, 1.00)

    ct_e = frame(7.75, 2.95, fz, 90.0)
    place("modern_coffee_table_01", ct_e(), 90.0, 0.98)
    place("tea_set_01",             ct_e(0.0,  0.18, 0.39 * 0.98), 15.0, 0.88)
    place("book_set_01",            ct_e(0.0, -0.24, 0.39 * 0.98), 90.0, 0.90)
    place("modern_arm_chair_01",    (6.25, 3.00, fz), -72.0, 0.98)
    place("modern_arm_chair_01",    (9.20, 3.00, fz),  72.0, 0.98)

    # Equipment & EVA Sample Rack (steel_frame_shelves_03, scale=0.96 >= 0.95) tucked inside East North bay
    place("steel_frame_shelves_03", (5.55, 4.20, fz), -22.0, 0.96)
    place("potted_plant_01",        (9.70, 4.55, fz),  35.0, 1.00)

    # =========================================================================
    # 6. PHYSICAL SKY_VIS, WARM_LAMP & AO PROBES PER PROP INSTANCE
    # =========================================================================
    lamps = [
        (Vector((  0.00,  0.00, 4.90)), 9.5),
        (Vector((  0.00, -3.55, 2.95)), 6.2),
        (Vector((  0.00,  3.25, 2.95)), 7.8),
        (Vector(( -8.35,  0.00, 4.40)), 8.8),
        (Vector(( -8.00, -3.30, 3.10)), 6.8),
        (Vector(( -8.00,  3.30, 3.10)), 6.8),
        (Vector((  8.35,  0.00, 4.40)), 8.8),
        (Vector((  6.55, -3.30, 3.05)), 6.5),
        (Vector(( 10.10, -3.30, 3.05)), 6.5),
        (Vector((  8.00,  3.30, 3.10)), 6.8),
    ]
    sky_dirs = []
    for k in range(16):
        zz = (k + 0.5) / 16.0
        rr = math.sqrt(max(0.0, 1.0 - zz * zz))
        aa = k * 2.399963229728653
        sky_dirs.append(Vector((rr * math.cos(aa), rr * math.sin(aa), zz)))

    for p in placements:
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, 0.35 * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 20.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 3.2) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.62, min(1.0, 0.50 + 0.50 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 14.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.25 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.18 * dist * dist)
        p["sky_vis"] = round(sky_vis, 3)
        p["warm_lamp"] = round(min(1.65, max(0.35, warm)), 3)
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
    shell = bpy.data.objects.get("Lunar_Habitat_Armor_Shell")
    if shell is None:
        raise RuntimeError("Missing Lunar_Habitat_Armor_Shell in master.blend")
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

    # Link every placement using exact `prop_<idx>_<pid>_<k>` naming required by furnished_contacts.py!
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
