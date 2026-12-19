"""Fit curated 1:1 human-scale aerospace furniture, flight-director chairs, briefing seating,
and real 2K-textured CC0 greenery onto all 4 walkable levels of `lunar_control_tower`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend` using exact
`prop_<idx>_<pid>_<k>` naming required by `tools/city/furnished_contacts.py`.

Strict 1:1 Human-Scale & Multi-Level Clearance Invariants:
  - Every primary furniture piece strictly in `[0.95, 1.05]` (`>= 0.95`).
  - Zero prop overlap with walls, stairwell shafts, interactive `CITYDOR1` doors, or ANY
    walking route waypoint across Levels 1, 2, 3, and 4!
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

TMP_DEFAULT = Path(r"G:/ExoluneAssets/lune-aaa-2026-12-19/tmp")
os.environ["TMP"] = str(TMP_DEFAULT)
os.environ["TEMP"] = str(TMP_DEFAULT)
TMP_DEFAULT.mkdir(parents=True, exist_ok=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_lunar_control_tower as blct

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 1:1 aerospace control tower furnishing & real 2K CC0 greenery across Levels 1..4."""
    placements = []

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(
            dict(
                prop=pid,
                pos=[round(float(v), 6) for v in point],
                yaw_deg=float(yaw),
                scale=float(scale),
            )
        )

    # =========================================================================
    # LEVEL 1 (`Z = 0.760 m`): Ground Operations Lobby
    #   Clear lanes: -Y SAS (0,-6.8)->(0,0), -X Collar (-6.9,0)->(0,0), -> Stair (1.9,1.1)->(2.7,1.5)
    # =========================================================================
    z1 = blct.Z_L1
    # Security Officer Chair behind SE Check-in Console (`(1.65, -1.55)`)
    place("modern_arm_chair_01",      ( 2.38, -2.22, z1), 138.0, 0.96)
    # Desk accessories on oak top of Security Check-in Console (`Z = z1 + 1.045`)
    place("potted_plant_04",          ( 1.24, -1.94, z1 + 1.045),  25.0, 0.96)
    place("custom_lantern",           ( 2.08, -1.16, z1 + 1.045),   0.0, 1.00)
    # Southwest visitor waiting nook (well clear of -Y SAS and -X Collar!)
    place("mid_century_lounge_chair", (-2.45, -2.25, z1), -45.0, 0.96)
    place("side_table_01",            (-1.58, -3.02, z1), -22.0, 0.98)
    place("book_set_01",              (-1.58, -3.02, z1 + 0.55066 * 0.98), -22.0, 0.90)
    # Real 2K CC0 potted greenery framing Lobby Base Map & perimeter bays (`potted_plant_01`, `calathea_a`, `fern_a`)
    place("potted_plant_01",          ( 3.28, -1.78, z1),  22.0, 1.00)
    place("potted_plant_01",          (-1.55,  3.12, z1), -38.0, 1.00)
    place("calathea_a",               (-1.82,  2.15, z1),  40.0, 1.02)
    place("calathea_a",               (-3.08, -1.55, z1),  75.0, 1.02)
    place("fern_a",                   ( 2.95, -2.65, z1), 115.0, 1.05)
    place("fern_a",                   (-2.30, -3.15, z1),  18.0, 1.05)
    place("potted_plant_02",          (-0.75,  3.25, z1),  52.0, 0.98)

    # =========================================================================
    # LEVEL 2 (`Z = 6.200 m`): Telemetry & Server Operations Deck
    #   Diagnostic Console at `(-1.22, -0.65)`; 2 NW core server racks at `(-0.85, 1.65), (-1.62, 1.05)`
    # =========================================================================
    z2 = blct.Z_L2
    # Telemetry Engineer Chair & Assistant Stool at SW Diagnostic Console (`(-1.22, -0.65)`)
    place("modern_arm_chair_01",      (-0.32, -0.35, z2),  62.0, 0.96)
    place("custom_dining_chair",      (-0.55, -1.25, z2),  35.0, 0.98)
    # Desk accessories on oak Diagnostic Console top (`Z = z2 + 0.803`)
    place("desk_lamp_arm_01",         (-1.45, -0.22, z2 + 0.803 - 0.0885 * 0.82),  65.0, 0.82)
    place("book_set_01",              (-1.05, -1.05, z2 + 0.803), -32.0, 0.90)
    # Air-purifying CC0 botanical accents on Level 2 solid SE deck (`theta ~ 315..330 deg`, 100% clear of Flight 2!)
    place("potted_plant_02",          ( 0.52,  1.65, z2),  35.0, 0.98)
    place("calathea_a",               ( 2.88, -2.02, z2), -25.0, 1.02)
    place("fern_a",                   ( 2.38, -2.65, z2),  90.0, 1.04)

    # =========================================================================
    # LEVEL 3 (`Z = 12.000 m`): Mission Planning & Crew Briefing Deck
    #   Briefing Table centered at (-0.55, +0.20), R = 1.06 m; SE Credenza at `(2.68, -2.68)`
    # =========================================================================
    z3 = blct.Z_L3
    # 5 Briefing Chairs seated radially around the Curved Oak Briefing Table (`scale = 1.00 >= 0.95`!)
    for cx, cy, cyaw in [
        (-0.55,  1.54,   0.0),
        (-1.66,  0.98,  58.0),
        (-1.86, -0.16, 108.0),
        (-1.18, -1.04, 152.0),
        ( 0.24, -0.94, 214.0),
    ]:
        place("custom_dining_chair",  (cx, cy, z3), cyaw, 1.00)
    # Mission Briefing Credenza styling along South-East diagonal (`(2.68, -2.68)`, `Z_top = z3 + 0.923`)
    place("tea_set_01",               ( 2.68, -2.68, z3 + 0.923),  45.0, 0.88)
    place("custom_lantern",           ( 2.18, -3.18, z3 + 0.923),   0.0, 1.00)
    place("book_set_01",              ( 3.16, -2.20, z3 + 0.923),  45.0, 0.92)
    # Lush 2K CC0 greenery on Level 3 solid SE/inner deck (100% clear of Flight 3!)
    place("potted_plant_01",          ( 0.55,  1.62, z3), -32.0, 1.00)
    place("calathea_a",               ( 3.22, -1.52, z3),  48.0, 1.02)
    place("fern_a",                   ( 0.30, -2.00, z3), 120.0, 1.02)
    place("potted_plant_04",          (-0.55,  0.20, z3 + 0.778),  15.0, 0.90)

    # =========================================================================
    # LEVEL 4 (`Z = 18.000 m`): 360-DEGREE ARMORED FLIGHT-CONTROL CAB!
    #   Keep walking promenade (`R ~ 4.25 m` on N/W/S, open NE floor, East cab_access_door) 100% CLEAR!
    # =========================================================================
    z4 = blct.Z_L4
    # Chief Flight Director Chair (SE bay `theta = 300 deg`, overlooking Launch Hangar & Pad 2!)
    place("mid_century_lounge_chair", ( 2.38, -4.12, z4),  30.0, 0.96)
    # 4 ATC Station Operator Chairs facing outward toward wrap-around oak/titanium ATC consoles!
    #   Bay ESE (`330 deg`): Pad-Dome Operations Officer
    place("modern_arm_chair_01",      ( 4.14, -2.39, z4),  60.0, 0.96)
    #   Bay NNE (`35 deg`) is left open: the walk route crosses the NE command floor there.
    #   Bay ENE (`65 deg`, open NE sector — overlooking Solar Ridge & Reactor!)
    place("modern_arm_chair_01",      ( 2.08,  4.46, z4), 155.0, 0.96)
    #   Bay SSE (`290 deg`, overlooking Launch Hangar & Pad 2 — well clear of R=4.44 South termination!)
    place("custom_dining_chair",      ( 1.62, -4.55, z4),  20.0, 1.00)

    # Tactical Crew Side Table & Lantern beside Chief Flight Director station
    place("side_table_01",            ( 3.35, -3.45, z4),  45.0, 0.98)
    place("custom_lantern",           ( 3.35, -3.45, z4 + 0.55066 * 0.98), 0.0, 1.00)
    # Botanical greenery bringing warmth & oxygen to the 28 m observatory deck (clear of all walk paths!)
    place("potted_plant_01",          ( 1.98,  1.62, z4),  35.0, 1.00)
    place("potted_plant_02",          (-0.45, -1.72, z4), -40.0, 0.98)
    place("calathea_a",               ( 2.95, -3.52, z4),  72.0, 1.00)
    # Subtle operator desk accents on two oak ATC console tops (`Z = z4 + 0.848`)
    for deg_c, pid_c, sc_c in [(300.0, "custom_lantern", 0.95), (60.0, "potted_plant_04", 0.92)]:
        ac = math.radians(deg_c)
        place(pid_c, (5.42 * math.cos(ac), 5.42 * math.sin(ac), z4 + 0.848), deg_c, sc_c)

    # =========================================================================
    # PHYSICAL SKY_VIS, WARM_LAMP & AO PROBES PER PROP INSTANCE (ALL 4 LEVELS!)
    # =========================================================================
    lamps = [
        (Vector(( 0.00,  0.00,  4.80)), 7.2),
        (Vector(( 0.00,  0.00,  2.60)), 5.8),
        (Vector(( 0.00,  0.00, 10.60)), 7.2),
        (Vector(( 0.00,  0.00,  8.10)), 5.8),
        (Vector(( 0.00,  0.00, 16.60)), 7.5),
        (Vector(( 0.00,  0.00, 14.00)), 6.0),
        (Vector(( 0.00,  0.00, 21.85)), 9.5),
        (Vector(( 4.30,  0.00, 20.60)), 6.5),
        (Vector(( 0.00,  4.30, 20.60)), 6.5),
        (Vector((-4.30,  0.00, 20.60)), 6.5),
        (Vector(( 0.00, -4.30, 20.60)), 6.5),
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 22.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 3.0) ** 0.5)
        sky_vis = max(0.22, min(1.0, 0.16 + 0.84 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.68, min(1.0, 0.54 + 0.46 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 10.0 and abs(lpos.z - origin.z) < 4.8:
                warm += lpow / (1.0 + 0.16 * dist * dist)
        p["sky_vis"] = round(sky_vis, 3)
        p["warm_lamp"] = round(min(1.65, max(0.58, warm)), 3)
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
    shell = bpy.data.objects.get("Tower_Core_Armor_Shell")
    if shell is None:
        raise RuntimeError("Missing Tower_Core_Armor_Shell in master.blend")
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
