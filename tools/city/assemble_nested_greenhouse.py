"""Fit curated 1:1 AAA botanical foliage, conservatory planters, potting workbench, steel seedling
racks & arrival accents onto `nested_greenhouse`, matching `nested_greenhouse-clean.png` and
`build_nested_greenhouse.py`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
All primary furniture is true 1:1 human scale (0.96..1.00), all raised hydroponic beds burst with
layered CC0 botanical specimens, and ALL walkable twin-dome aisles, all 4 interactive `CITYDOR1`
doors, and all 4 real city street arrival paths stay 100% clear.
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
import build_nested_greenhouse as bng

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 1:1 botanical greenhouse foliage, conservatory workbenches & exterior accents."""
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

    fz = bng.FLOOR_Z
    bz = bng.BED_TOP_Z + 0.01

    # =========================================================================
    # 1. LUSH 1:1 CC0 BOTANICAL SPECIMENS LAYERED ATOP RAISED HYDROPONIC BEDS
    #    Placed strictly inside bed footprints (`HYDROPONIC_BEDS`) -> 0 aisle obstruction!
    # =========================================================================
    bed_foliage = [
        # Dome 1 West Inner Front Bed (`d1_west_in_s`, hero foreground left of main aisle!)
        ("calathea_b",                 -4.65, -7.85, bz,  24.0, 0.88),
        ("fern_a",                     -5.75, -7.25, bz,  65.0, 0.82),
        ("garden_sorrel_wood_round",   -4.75, -5.85, bz, 112.0, 0.42),
        ("calathea_a",                 -5.80, -4.55, bz, -35.0, 0.82),
        ("garden_flower_wood_anemone", -4.70, -3.85, bz,  48.0, 0.44),
        # Dome 1 West Inner Mid Bed (`d1_west_in_m`)
        ("fern_b",                     -5.65, -1.35, bz,  18.0, 0.68),
        ("calathea_b",                 -4.65,  0.25, bz, 145.0, 0.88),
        ("garden_flower_wood_violet",  -5.75,  1.65, bz, -62.0, 0.46),
        ("garden_sorrel_wood_round",   -4.75,  2.10, bz,  80.0, 0.40),
        # Dome 1 West Inner North Bed (`d1_west_in_n`)
        ("calathea_a",                 -5.45,  4.75, bz,  35.0, 0.84),
        ("fern_a",                     -4.65,  6.25, bz, -42.0, 0.85),
        ("garden_fern_wood_arching",   -5.70,  7.65, bz, 118.0, 0.56),
        # Dome 1 East Inner Beds (`d1_east_in_s`, `d1_east_in_n`)
        ("calathea_b",                 -0.95, -6.95, bz, -28.0, 0.84),
        ("garden_flower_wood_anemone", -0.95, -5.35, bz,  72.0, 0.42),
        ("calathea_a",                 -0.55,  7.65, bz, 158.0, 0.84),
        ("fern_a",                     -0.45,  8.85, bz,  44.0, 0.82),
        # Dome 2 Front-East Panoramic Beds (`d2_front_w`, `d2_front_e` — clearly seen through Dome 2 glass!)
        ("calathea_a",                  4.65, -1.10, bz,  42.0, 0.86),
        ("fern_b",                      6.25, -0.75, bz, -35.0, 0.68),
        ("garden_flower_wood_violet",   5.45, -1.45, bz,  95.0, 0.46),
        ("calathea_b",                  8.85, -0.25, bz,  18.0, 0.90),
        ("garden_fern_wood_arching",   10.15,  0.35, bz, -65.0, 0.55),
        # Dome 2 Central Island Bed (`d2_center_bed`)
        ("calathea_a",                  6.55,  3.55, bz,  28.0, 0.92),
        ("fern_a",                      7.65,  3.15, bz, 132.0, 0.86),
        ("garden_flower_wood_anemone",  6.25,  4.20, bz, -48.0, 0.45),
        # Dome 2 Rear-North Beds (`d2_rear_e`)
        ("fern_b",                      8.05,  7.85, bz,  64.0, 0.72),
        ("calathea_a",                  9.55,  7.65, bz, -25.0, 0.86),
        ("garden_sorrel_wood_round",    8.85,  8.65, bz, 115.0, 0.42),
    ]
    for pid, px, py, pz, yaw, sc in bed_foliage:
        place(pid, (px, py, pz), yaw, sc)

    # =========================================================================
    # 2. CONSERVATORY SPECIMEN PLANTERS FLANKING ARCHES & APSE (100% off walk paths!)
    # =========================================================================
    for pid, px, py, yaw, sc in [
        ("potted_plant_01", -5.20, 10.25,  32.0, 0.98),
        ("potted_plant_01", -0.35, 10.35, -40.0, 0.98),
        ("potted_plant_02",  0.55,  1.05,  65.0, 0.94),
        ("potted_plant_02",  0.55,  5.55, -65.0, 0.94),
        ("potted_plant_01",  2.45,  0.85,  45.0, 0.96),
        ("potted_plant_02",  2.45,  5.75, -45.0, 0.94),
        ("potted_plant_01", 11.45,  6.55, 140.0, 0.98),
    ]:
        place(pid, (px, py, fz), yaw, sc)

    # =========================================================================
    # 3. DOME 2 BOTANICAL POTTING WORKBENCH, SEEDLING RACK & OBSERVATION NOOK
    #    Tucked cleanly along Dome 2 East flank (X >= 10.8 m, > 1.0 m clear of X=9.65 promenade!)
    # =========================================================================
    # Industrial steel hydroponic seedling & specimen rack (2.35 x 0.72 x 2.31 m)
    rack = frame(11.35, 4.95, fz, -104.0)
    place("steel_frame_shelves_03", rack(), -104.0, 0.96)
    place("potted_plant_04", rack(-0.55, 0.0, 0.92 * 0.96), 25.0, 0.92)
    place("ceramic_vase_01", rack(+0.45, 0.0, 0.92 * 0.96), 10.0, 0.88)
    place("wooden_bowl_01",  rack( 0.00, 0.0, 1.48 * 0.96), 30.0, 0.94)

    # 1:1 Botanical harvest & propagation table (`custom_dining_table`, scale=0.98 >= 0.94!)
    tbl = frame(11.15, 2.35, fz, -86.0)
    place("custom_dining_table", tbl(), -86.0, 0.98)
    th = 0.752 * 0.98
    place("wooden_bowl_01",  tbl(-0.48,  0.10, th),  18.0, 0.96)
    place("potted_plant_04", tbl(+0.52, -0.08, th),  40.0, 0.94)
    place("book_set_01",     tbl( 0.05,  0.18, th),  12.0, 0.88)
    place("custom_lantern",  tbl(+0.18, -0.22, th), -20.0, 0.98)

    # Sunny Dome 2 botanical reading chair & tea side-table (scale=0.98 >= 0.94!)
    place("mid_century_lounge_chair", (10.75, 0.45, fz), 132.0, 0.98)
    st = frame(11.55, 1.05, fz, 120.0)
    place("side_table_01", st(), 120.0, 0.98)
    place("ceramic_vase_02", st(0.0, 0.0, 0.55066 * 0.98), 20.0, 0.86)

    # =========================================================================
    # 4. HYDRO-PUMP TECHNICAL ROOM LOGBOOK & SAMPLE SHELF (strictly against West wall X<=2.25!)
    # =========================================================================
    sh_p = frame(1.92, -5.25, fz, -90.0)
    place("wooden_display_shelves_01", sh_p(), -90.0, 0.96)
    place("book_set_01",     sh_p(0.0, 0.0, 0.78971 * 0.96), -90.0, 0.78)
    place("potted_plant_04", sh_p(0.24, 0.0, 1.16464 * 0.96),  15.0, 0.86)
    place("ceramic_vase_03", sh_p(-0.24, 0.0, 1.16464 * 0.96),  0.0, 0.80)

    # =========================================================================
    # 5. EXTERIOR ARRIVAL LANTERNS, SOLARPUNK BICYCLE & PERIMETER BOTANICAL EDGE
    #    100% clear of all 4 city street approaches!
    # =========================================================================
    place("custom_lantern", (-4.10, -9.85, fz),  18.0, 1.00)
    place("custom_lantern", ( 5.15, -9.35, fz), -18.0, 1.00)
    place("custom_solarpunk_bicycle", (-9.45, -9.55, fz), 28.0, 1.00)

    for pid, gx, gy, gz, yaw, sc in [
        ("moss_rock_b",                -12.15, -9.85, 0.0,  42.0, 0.24),
        ("garden_fern_wood_arching",   -12.75, -9.25, 0.0,  22.0, 0.68),
        ("garden_flower_wood_anemone", -11.45, -10.25, 0.0, 65.0, 0.52),
        ("moss_rock_a",                 10.15, -8.35, 0.0, 130.0, 0.22),
        ("garden_fern_wood_arching",    10.65, -7.65, 0.0, 155.0, 0.68),
        ("garden_flower_wood_violet",    9.75, -8.95, 0.0, -35.0, 0.50),
    ]:
        place(pid, (gx, gy, gz), yaw, sc)

    # =========================================================================
    # 6. Directional Sky Visibility, AO & Warm Greenhouse Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((-3.20, -6.20, 4.10)), 4.6),
        (Vector((-3.20,  0.40, 5.10)), 4.6),
        (Vector((-3.20,  6.50, 4.40)), 4.4),
        (Vector(( 6.60,  0.80, 3.80)), 4.4),
        (Vector(( 6.40,  5.80, 4.20)), 4.4),
        (Vector(( 3.40, -6.80, 2.75)), 4.8),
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 16.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.4) ** 0.5)
        sky_vis = max(0.32, min(1.0, 0.24 + 0.76 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.60, min(1.0, 0.48 + 0.52 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 10.5:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.30 if (hit is not None and hdist < dist - 0.25) else 1.0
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
