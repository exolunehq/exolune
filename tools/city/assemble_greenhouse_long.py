"""Fit curated 1:1 AAA greenhouse botanical specimens, hydro-pump room shelving, harvest tables
& exterior garden accents onto `greenhouse_long`, matching `greenhouse_long-clean.png`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
All primary furniture stays strictly 1:1 human scale (`0.94..1.04`), all walkable aisles
(`West Promenade`, `East Service Aisle`, `Mid-Front & Center Crosses`, `Rear Turnaround`,
`Hydro-Pump Room` & all 3 `CITYDOR1` glass doors) stay 100% clear.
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
import build_greenhouse_long as bgl

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 1:1 greenhouse botanical specimens, pump-room rack & harvest-bay styling."""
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

    fz = bgl.FLOOR_Z
    sz = bgl.PLANTER_SOIL_Z

    # =========================================================================
    # 1. TECHNICAL HYDRO-PUMP ROOM STORAGE RACK & CONTROL DESK STYLING
    #    Central walkway `X in [+0.62, +1.72]` kept 100% unobstructed!
    # =========================================================================
    # Industrial steel storage rack tucked neatly against rear-right matte teal wall of pump room
    place("steel_frame_shelves_03", (3.25, -14.52, fz), 0.0, 0.96)
    # Control terminal worktop accents (`ct_x = +0.14, ct_y = -17.50, worktop Z = fz + 0.94`)
    place("custom_lantern",  (-0.08, -17.64, fz + 0.94), 15.0, 0.88)
    place("potted_plant_04", (+0.34, -17.64, fz + 0.94), 40.0, 0.84)

    # =========================================================================
    # 2. LUSH 3D BOTANICAL SPECIMENS NESTLED IN RAISED HYDROPONIC GROWING BEDS
    #    Seated flush on dark `farm_soil` substrate (`Z = PLANTER_SOIL_Z = 0.780 m`)!
    # =========================================================================
    bed_specimens = [
        # Front-left hero bed (`west_01`, visible right inside `-Y` open arch!)
        ("calathea_a",               -5.25, -18.25, sz,  25.0, 0.92),
        ("fern_a",                   -5.35, -14.70, sz, -40.0, 0.94),
        # West outer beds (`west_03`, `west_05`, `west_07`)
        ("garden_sorrel_wood_round", -5.45,  -7.80, sz,  18.0, 0.78),
        ("fern_b",                   -5.85,  -4.35, sz,  65.0, 0.85),
        ("calathea_b",               -5.35,  +5.05, sz, 110.0, 0.95),
        ("fern_a",                   -5.70,  +8.15, sz, -25.0, 0.92),
        ("calathea_a",               -5.40, +14.85, sz,  48.0, 0.90),
        # Right outer beds (`east_00`..`east_06`, visible right behind `+X` curved glass!)
        ("calathea_b",               +5.85, -15.65, sz, -42.0, 0.92),
        ("calathea_a",               +5.55, -11.95, sz, -35.0, 0.92),
        ("fern_a",                   +5.45,  -8.45, sz,  52.0, 0.95),
        ("fern_b",                   +5.60,  -6.55, sz, 140.0, 0.84),
        ("garden_sorrel_wood_round", +5.55,  -3.20, sz, -18.0, 0.80),
        ("calathea_b",               +5.55,  -1.45, sz,  75.0, 0.94),
        ("fern_a",                   +5.50,  +5.05, sz, -62.0, 0.95),
        ("calathea_a",               +5.65,  +9.90, sz,  28.0, 0.90),
        ("fern_b",                   +5.55, +14.75, sz, 115.0, 0.84),
        # Central spine double-bed end caps (framing the cross-aisles!)
        ("calathea_b",               +0.25, -10.80, sz,  12.0, 0.94),
        ("fern_a",                   +0.25,  +1.60, sz, 175.0, 0.90),
        ("calathea_b",               +0.25,  +4.75, sz, -20.0, 0.94),
        ("fern_a",                   +0.25, +17.75, sz, 160.0, 0.90),
    ]
    for pid, px, py, pz, yaw, sc in bed_specimens:
        place(pid, (px, py, pz), yaw, sc)

    # =========================================================================
    # 3. ENTRY, CROSS-PASSAGE & REAR TURNAROUND BOTANICAL PLANTERS & HARVEST TABLES
    #    All walkways (`X=-3.05`, `X=+3.10`, `Y=-12.45`, `Y=+3.20`, `Y=+19.70`, `X=0.0`) >= 2.0 m clear!
    # =========================================================================
    # Potted specimen planters tucked cleanly into outer arch & cross-aisle bays
    for pid, px, py, yaw, sc in [
        ("potted_plant_01", -6.55, -19.85,  28.0, 0.98),
        ("potted_plant_02", -5.85,  +3.20,  82.0, 0.96),
        ("potted_plant_02", +5.95,  +3.20, -82.0, 0.96),
        ("potted_plant_01", -6.15, +19.75, 135.0, 0.98),
        ("potted_plant_01", +6.15, +19.75, -135.0, 0.98),
        ("potted_plant_02", +5.85, -17.10,  -45.0, 0.94),
    ]:
        place(pid, (px, py, fz), yaw, sc)

    # Rear-left harvest sorting table (`side_table_01`, 1:1 scale 0.98!)
    st_l = frame(-4.95, +19.85, fz, 15.0)
    place("side_table_01",   st_l(), 15.0, 0.98)
    place("wooden_bowl_01",  st_l(-0.08,  0.04, 0.55066 * 0.98), 25.0, 0.90)
    place("ceramic_vase_01", st_l(+0.14, -0.06, 0.55066 * 0.98), 10.0, 0.84)

    # Rear-right botanical logbook & specimen table (`side_table_01`, 1:1 scale 0.98!)
    st_r = frame(+4.95, +19.85, fz, -15.0)
    place("side_table_01",   st_r(), -15.0, 0.98)
    place("book_set_01",     st_r(-0.06,  0.02, 0.55066 * 0.98), 80.0, 0.84)
    place("ceramic_vase_02", st_r(+0.15, -0.06, 0.55066 * 0.98), 35.0, 0.82)

    # Warm floor lanterns flanking the rear turnaround & front-left arch entry
    for lx, ly, yaw in [
        (-5.65, -20.15,  20.0),
        (-2.10, +20.45, -15.0),
        (+2.10, +20.45,  15.0),
    ]:
        place("custom_lantern", (lx, ly, fz), yaw, 1.02)

    # =========================================================================
    # 4. EXTERIOR COMMUTER BICYCLE & FLANK BOTANICAL ACCENTS (`Z = 0.000`, off forecourt!)
    # =========================================================================
    place("custom_solarpunk_bicycle", (-7.65, -22.25, 0.0), -26.0, 1.00)
    for pid, gx, gy, gz, yaw, sc in [
        ("moss_rock_b",                -8.65, -20.10, 0.0,   42.0, 0.24),
        ("garden_fern_wood_arching",   -8.75, -19.20, 0.0,   15.0, 0.72),
        ("garden_flower_wood_anemone", -8.35, -20.95, 0.0,   68.0, 0.54),
        ("moss_rock_a",                +8.35, -19.65, 0.0,  120.0, 0.22),
        ("garden_fern_wood_arching",   +8.65, -18.85, 0.0,  160.0, 0.70),
        ("garden_flower_wood_violet",  +7.85, -20.45, 0.0,  -30.0, 0.52),
    ]:
        place(pid, (gx, gy, gz), yaw, sc)

    # =========================================================================
    # 5. Directional Sky Visibility, AO & Warm Greenhouse Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector(( 1.20, -17.50, bgl.PUMP_CEIL_Z - 0.35)), 4.6),
        (Vector(( 3.60, -17.00, bgl.PUMP_CEIL_Z - 0.35)), 4.2),
        (Vector((-3.60, -20.00, 4.80)), 4.0),
    ]
    for y_l in (-14.0, -6.5, +1.0, +8.5, +16.0):
        lamps.append((Vector((-3.05, y_l, 4.90)), 3.8))
        lamps.append((Vector((+3.05, y_l, 4.90)), 3.8))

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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 18.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.4) ** 0.5)
        sky_vis = max(0.32, min(1.0, 0.24 + 0.76 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.62, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 11.0:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.35 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.32 * dist * dist)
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
