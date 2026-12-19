"""Fit curated 1:1 lunar habitat atrium living-wall 2K botanical flora, Level 2 Science Lab
racks & accessories, and Level 3 Panoramic Sky-Lounge furniture onto `lunar_hab_tower`
from the shared CC0 Prop Bank (`E:/ExoluneAssets/maison-aaa-2026-12-12/prepared`).

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend` using exact
`prop_<idx>_<pid>_<k>` naming required by `tools/city/furnished_contacts.py`.

Strict 1:1 Human-Scale & Clearance Invariants:
  - Every primary furniture piece strictly in `[0.95, 1.04]`.
  - ZERO geometric primitive plants: all greenery comes from real 2K-textured CC0 flora
    (`calathea_a/b`, `fern_a/b`, `garden_fern_wood_arching`, `garden_hanging`,
    `potted_plant_01/02/04`).
  - Every walkable route across ALL 3 levels, the 2-door `-Y` EVA SAS, BOTH `-X`/`+X`
    docking collars, and the switchback staircase remain 100% clear!
"""
import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_lunar_hab_tower as bht

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    placements = []
    z1, z2, z3 = bht.FLOOR_L1_Z, bht.FLOOR_L2_Z, bht.FLOOR_L3_Z
    lt1_y, lt1_z = bht.LIVING_TRAY1_Y, bht.LIVING_TRAY1_Z
    lt2_y, lt2_z = bht.LIVING_TRAY2_Y, bht.LIVING_TRAY2_Z
    l3p_z = bht.L3_PLANTER_Z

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
    # 1. LEVEL 1 (`Z = 0.760 m`): HERO 2-TIER BOTANICAL LIVING WALL (REAL 2K FLORA!)
    #    + Atrium Waiting Nook & EVA Gear Shelving
    # =========================================================================
    # Tier 1 Lower Hydroponic Planter Bed (`Y = 5.180, Z = 1.480 m`, X in [-5.6, +0.6])
    for pid, px, py, yaw, sc in [
        ("calathea_a",               -5.20, lt1_y,  24.0, 0.94),
        ("fern_a",                   -4.35, lt1_y, -35.0, 0.95),
        ("garden_fern_wood_arching", -3.40, lt1_y, 175.0, 0.56),
        ("calathea_b",               -2.40, lt1_y,  78.0, 0.96),
        ("fern_b",                   -1.45, lt1_y, -28.0, 0.72),
        ("garden_fern_wood_arching", -0.45, lt1_y, 195.0, 0.54),
        ("calathea_a",                0.35, lt1_y, -48.0, 0.92),
    ]:
        place(pid, (px, py, lt1_z), yaw, sc)

    # Tier 2 Upper Hydroponic Planter Bed (`Y = 5.560, Z = 2.740 m`, X in [-5.3, +0.3])
    for pid, px, py, yaw, sc in [
        ("calathea_b", -4.95, lt2_y, -18.0, 0.96),
        ("fern_a",     -3.95, lt2_y,  52.0, 0.96),
        ("calathea_a", -2.95, lt2_y, -64.0, 0.90),
        ("fern_a",     -1.90, lt2_y, 125.0, 0.96),
        ("calathea_b", -0.90, lt2_y,  34.0, 0.96),
        ("calathea_a",  0.05, lt2_y, -40.0, 0.88),
    ]:
        place(pid, (px, py, lt2_z), yaw, sc)

    # Cascading real 2K trailing foliage (`garden_hanging`, drapes Z in [-0.66, +0.25]) over Tier 2 lip!
    for gx, yaw in ((-4.55, 180.0), (-2.45, 172.0), (-0.40, 188.0)):
        place("garden_hanging", (gx, lt2_y - 0.30, lt2_z + 0.02), yaw, 0.95)

    # Level 1 Atrium Floor Botanical Statement Planters (100% clear of street spine & SAS!)
    place("potted_plant_01", (-6.35,  4.95, z1),  32.0, 1.00)
    place("potted_plant_01", ( 1.18,  5.25, z1), -28.0, 1.00)
    place("potted_plant_02", (-7.10, -3.85, z1),  40.0, 0.98)
    place("potted_plant_02", ( 7.25, -3.85, z1), -40.0, 0.98)
    place("potted_plant_01", (-2.65, -3.85, z1),  18.0, 0.98)

    # Level 1 South-East Atrium Transit Lounge Nook (all primary furniture scale >= 0.95!)
    place("mid_century_lounge_chair", (4.55, -3.55, z1),   32.0, 0.98)
    place("mid_century_lounge_chair", (6.50, -2.55, z1), -118.0, 0.98)
    st_l1 = frame(5.65, -3.45, z1, -15.0)
    place("side_table_01",   st_l1(), -15.0, 0.98)
    place("custom_lantern",  st_l1(-0.10,  0.04, 0.55066 * 0.98),  0.0, 0.95)
    place("potted_plant_04", st_l1( 0.14, -0.04, 0.55066 * 0.98), 25.0, 0.92)

    # Level 1 South-West EVA Equipment Storage Rack (strictly clear of walk routes & windows)
    place("steel_frame_shelves_03", (-5.85, -4.15, z1), 0.0, 0.96)

    # =========================================================================
    # 2. LEVEL 2 (`Z = 5.400 m`): LUNAR GEOLOGY & ASTROBIOLOGY SCIENCE LAB
    # =========================================================================
    # Specimen shelving racks against West central pier & South-East wall
    place("steel_frame_shelves_03", (-8.85,  0.00, z2), 90.0, 0.98)
    place("steel_frame_shelves_03", ( 5.15, -5.50, z2),  0.0, 0.98)

    # Lab sample preparation side tables (`scale = 0.98`) + task lamps & reference manuals
    st_l2n = frame(-5.45, 5.35, z2, -12.0)
    place("side_table_01",    st_l2n(), -12.0, 0.98)
    place("desk_lamp_arm_01", st_l2n( 0.12,  0.06, 0.55066 * 0.98), 160.0, 0.80)
    place("book_set_01",      st_l2n(-0.10, -0.04, 0.55066 * 0.98),  12.0, 0.86)

    st_l2s = frame(-4.75, -5.15, z2, 18.0)
    place("side_table_01",    st_l2s(), 18.0, 0.98)
    place("desk_lamp_arm_01", st_l2s(-0.12,  0.04, 0.55066 * 0.98), -30.0, 0.80)
    place("ceramic_vase_01",  st_l2s( 0.14, -0.02, 0.55066 * 0.98),   0.0, 0.85)

    # Countertop instruments/botanical specimens on South Lab Workbench & North Spectrometer Counter (`Z = 6.34 m`)
    bench_top = z2 + 0.940
    place("potted_plant_04", ( 0.00, -5.05, bench_top),  20.0, 0.92)
    place("book_set_01",     (-0.78, -5.00, bench_top),   8.0, 0.88)
    place("custom_lantern",  ( 0.65, -5.02, bench_top),   0.0, 0.92)
    place("potted_plant_04", (-3.25,  5.68, bench_top), -32.0, 0.90)
    place("desk_lamp_arm_01",(-0.35,  5.68, bench_top), 185.0, 0.80)
    place("book_set_01",     (-1.80,  5.68, bench_top),   0.0, 0.88)

    # Astrobiology test planters flanking the lab perimeter
    place("potted_plant_02", ( 8.45,  0.85, z2), -45.0, 0.96)
    place("potted_plant_02", (-6.25, -5.35, z2),  35.0, 0.96)

    # =========================================================================
    # 3. LEVEL 3 (`Z = 10.200 m`): PANORAMIC CREW SKY-LOUNGE & OBSERVATORY DECK
    # =========================================================================
    # A. West Panoramic Curved Crew Lounge (honey-oak + warm linen sofa, round coffee table, lounge chairs)
    place("custom_curved_sofa", (-6.60, 0.00, z3), -90.0, 0.98)
    ct_l3 = frame(-4.95, 0.00, z3, 0.0)
    place("coffee_table_round_01", ct_l3(), 0.0, 0.98)
    place("tea_set_01",            ct_l3(-0.16,  0.14, 0.491 * 0.98), 18.0, 0.88)
    place("book_set_01",           ct_l3( 0.22, -0.14, 0.491 * 0.98), 75.0, 0.88)
    place("custom_lantern",        ct_l3( 0.04,  0.28, 0.491 * 0.98),  0.0, 0.98)
    place("mid_century_lounge_chair", (-4.80,  2.15, z3), -138.0, 0.98)
    place("mid_century_lounge_chair", (-4.80, -2.15, z3),  -42.0, 0.98)
    st_l3 = frame(-6.70, -2.65, z3, 22.0)
    place("side_table_01",    st_l3(), 22.0, 0.98)
    place("desk_lamp_arm_01", st_l3(0.0, 0.06, 0.55066 * 0.98), -55.0, 0.80)

    # B. South-East Crew Dining & Mission Meeting Table (`scale = 1.00 >= 0.95`!)
    dt_l3 = frame(4.45, -3.10, z3, 0.0)
    place("custom_dining_table", dt_l3(), 0.0, 1.00)
    place("custom_dining_chair", (3.85, -2.28, z3), 180.0, 0.98)
    place("custom_dining_chair", (5.05, -2.28, z3), 180.0, 0.98)
    place("custom_dining_chair", (3.85, -3.92, z3),   0.0, 0.98)
    place("custom_dining_chair", (5.05, -3.92, z3),   0.0, 0.98)
    dtop = 0.752 * 1.00
    place("custom_lantern",       dt_l3( 0.00,  0.00, dtop),   0.0, 0.98)
    place("custom_place_setting", dt_l3(-0.60,  0.22, dtop), 180.0, 0.96)
    place("custom_place_setting", dt_l3( 0.60, -0.22, dtop),   0.0, 0.96)
    place("wooden_bowl_01",       dt_l3( 0.52,  0.14, dtop),  25.0, 0.90)

    # C. East Panoramic Credenza Cabinet (`X = +7.82, Y = -0.55`)
    cb_l3 = frame(7.82, -0.55, z3, 90.0)
    place("modern_wooden_cabinet", cb_l3(), 90.0, 0.98)
    ctop = 0.68014 * 0.98
    place("custom_lantern",            cb_l3(-0.72, 0.0, ctop),   0.0, 0.98)
    place("standing_picture_frame_01", cb_l3( 0.00, 0.0, ctop), 180.0, 0.98)
    place("ceramic_vase_02",           cb_l3( 0.70, 0.0, ctop),  12.0, 0.94)

    # D. Level 3 Real 2K-Textured Botanical Planter Troughs (`Z_soil = 10.820 m`) & Corner Planters!
    for pid, px, py, yaw, sc in [
        # SW panoramic window planter (`Y = -4.92`)
        ("calathea_a", -5.85, -4.92,  35.0, 0.92),
        ("fern_a",     -5.05, -4.92, -40.0, 0.94),
        ("calathea_b", -4.25, -4.92, 110.0, 0.95),
        # SE panoramic window planter (`Y = -4.92`)
        ("calathea_b",  4.25, -4.92, -30.0, 0.95),
        ("fern_a",      5.05, -4.92,  45.0, 0.94),
        ("calathea_a",  5.85, -4.92, -85.0, 0.92),
        # NW panoramic window planter (`Y = +5.38`)
        ("calathea_a", -5.50,  5.38,  20.0, 0.92),
        ("fern_b",     -4.50,  5.38, 130.0, 0.70),
        ("calathea_b", -3.50,  5.38, -55.0, 0.95),
    ]:
        place(pid, (px, py, l3p_z), yaw, sc)

    place("potted_plant_01", (-7.40,  4.20, z3),  28.0, 1.00)
    place("potted_plant_01", (-7.40, -3.95, z3), -34.0, 1.00)
    place("potted_plant_01", ( 7.45, -4.15, z3), 145.0, 1.00)
    place("potted_plant_02", ( 1.60, -4.55, z3),  15.0, 0.98)

    # =========================================================================
    # 4. Directional Sky Visibility, AO & Warm Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector(( 0.00,  0.00,  3.15)), 5.8),
        (Vector((-2.60,  3.20,  3.10)), 5.4),
        (Vector(( 4.20, -2.80,  3.10)), 4.6),
        (Vector((-4.20, -2.80,  3.10)), 4.6),
        (Vector((-1.00,  0.20,  7.80)), 6.2),
        (Vector((-5.60,  2.80,  7.75)), 5.0),
        (Vector((-5.60, -2.80,  7.75)), 5.0),
        (Vector(( 4.80, -2.40,  7.75)), 5.2),
        (Vector((-1.50, -0.30, 13.00)), 6.8),
        (Vector((-5.40,  0.20, 12.60)), 5.2),
        (Vector(( 4.40, -2.20, 12.60)), 5.4),
        (Vector((-1.20,  3.50, 12.60)), 5.0),
    ]
    sky_dirs = []
    for k in range(16):
        zz = (k + 0.5) / 16.0
        rr = math.sqrt(max(0.0, 1.0 - zz * zz))
        aa = k * 2.399963229728653
        sky_dirs.append(Vector((rr * math.cos(aa), rr * math.sin(aa), zz)))

    for p in placements:
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, 0.36 * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 22.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 3.2) ** 0.5)
        sky_vis = max(0.22, min(1.0, 0.16 + 0.84 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.64, min(1.0, 0.52 + 0.48 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            if abs(lpos.z - origin.z) > 4.2:
                continue
            vec = lpos - origin
            dist = vec.length
            if dist < 12.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.32 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.18 * dist * dist)
        p["sky_vis"] = round(sky_vis, 3)
        p["warm_lamp"] = round(min(1.75, max(0.55, warm)), 3)
        p["ao"] = round(ao_val, 3)

    return placements


def audit_route_clearance(placements, walk_spec: dict):
    """Confirm zero floor prop infringes within 0.80 m horizontally of any walk_spec waypoint on its storey."""
    issues = []
    route_pts = [Vector(pt) for rt in walk_spec.get("routes", []) for pt in rt.get("points", [])]
    floor_zs = (bht.FLOOR_L1_Z, bht.FLOOR_L2_Z, bht.FLOOR_L3_Z)
    for idx, item in enumerate(placements):
        px, py, pz = item["pos"]
        # Skip elevated planter/tabletop accents (`> 0.30 m` above nearest floor slab)
        if min(abs(pz - fz) for fz in floor_zs) > 0.30:
            continue
        for rp in route_pts:
            if abs(rp.z - pz) < 0.75 and math.hypot(rp.x - px, rp.y - py) < 0.82:
                issues.append(
                    f"prop_{idx:03d}_{item['prop']} at ({px:.2f},{py:.2f},{pz:.2f}) too close to route ({rp.x:.2f},{rp.y:.2f},{rp.z:.2f})"
                )
                break
    return issues


def main():
    os.environ["TMP"] = str(bht.TMP_DEFAULT)
    os.environ["TEMP"] = str(bht.TMP_DEFAULT)
    bht.TMP_DEFAULT.mkdir(parents=True, exist_ok=True)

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
    shell = bpy.data.objects.get("Lunar_Hab_Tower_Armor_Shell")
    if shell is None:
        raise RuntimeError("Missing Lunar_Hab_Tower_Armor_Shell in master.blend")
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    placements = build_prop_placements(shell_bvh)

    walk_spec_p = a.arch / "walk_spec.json"
    if walk_spec_p.is_file():
        issues = audit_route_clearance(placements, json.loads(walk_spec_p.read_text(encoding="utf8")))
        if issues:
            raise ValueError("Prop route-clearance violation(s): " + "; ".join(issues))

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

    # Link every placement using exact naming `prop_<idx>_<pid>_<k>` required by furnished_contacts.py!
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
            inst = proto.copy()
            inst.name = f"prop_{idx:03d}_{pid}_{k}"
            inst.matrix_world = M
            bpy.context.collection.objects.link(inst)
            proto.data.calc_loop_triangles()
            total_prop_tris += len(proto.data.loop_triangles)

    if a.save_furnished:
        out_blend = out_dir / "maison.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
        print(f"SAVED {out_blend} (+{total_prop_tris} instanced prop tris across {len(placements)} placements)", flush=True)


if __name__ == "__main__":
    main()
