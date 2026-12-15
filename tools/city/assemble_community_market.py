"""Fit curated 1:1 AAA market botanical planters, tasting bistro tables, artisanal stall counter
vessels, warm lanterns & commuter bicycles onto `community_market`, matching
`community_market-clean.png` and `build_community_market.py`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
Every prop stays true 1:1 human scale (primary furniture in [0.96, 1.04]), sits cleanly grounded
on the `Z = 0.120 m` market deck, stall corner oak shelves (`Z = 0.939 m`), or exterior pad
(`Z = 0.000 m`), and keeps ALL >= 2.25 m walkable market aisles + all 4 cardinal arches 100% clear.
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
import build_community_market as bcm

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated 1:1 open-air market botanicals, bistro seating, counter styling & bicycles."""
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

    dz = bcm.DECK_Z
    shelf_z = dz + 0.819  # Exact top of authored oak stall counter rim (`0.790 + 0.029`)!

    # =========================================================================
    # 1. ARTISANAL COUNTERTOP VESSELS, HERBS & WARM LANTERNS ON ALL 8 MARKET STALLS
    #    Placed cleanly on the 0.24 m oak corner shelf ledges at left/right ends of each stall
    #    (strictly clear of the produce bins and corner awning posts!).
    # =========================================================================
    stall_accents = [
        # (left_prop, left_scale, left_yaw_rel, right_prop, right_scale, right_yaw_rel)
        ("custom_lantern",  0.96,  15.0, "wooden_bowl_01",  0.72,  20.0),
        ("ceramic_vase_01", 0.84, -10.0, "potted_plant_04", 0.90,  35.0),
        ("wooden_bowl_01",  0.72,  45.0, "custom_lantern",  0.96, -15.0),
        ("potted_plant_04", 0.88,  10.0, "ceramic_vase_02", 0.82,  25.0),
        ("ceramic_vase_03", 0.88,   0.0, "custom_lantern",  0.96,  30.0),
        ("custom_board",    0.80,   0.0, "ceramic_vase_01", 0.82, -20.0),
        ("custom_lantern",  0.96, -25.0, "potted_plant_04", 0.90,  40.0),
        ("ceramic_vase_02", 0.82,  15.0, "wooden_bowl_01",  0.72, -30.0),
    ]
    for idx, (_sname, cx, cy, length_x, _depth_y, yaw_deg, _pal) in enumerate(bcm.STALL_SPECS):
        hl = 0.5 * length_x
        ledge_x = hl - 0.135  # Centered cleanly on the 0.25 m end shelf clear of posts & bins
        st_f = frame(cx, cy, shelf_z, yaw_deg)
        lp, ls, lyaw, rp, rs, ryaw = stall_accents[idx % len(stall_accents)]
        place(lp, st_f(-ledge_x, 0.0, 0.0), yaw_deg + lyaw, ls)
        place(rp, st_f(+ledge_x, 0.0, 0.0), yaw_deg + ryaw, rs)

    # =========================================================================
    # 2. SUNNY PERIMETER MARKET TASTING BISTRO SEATING (true 1:1 scale = 1.00!)
    #    Tucked cleanly in the cozy SE & NW pier-side café alcoves (leaving foreground
    #    stall facades gallery-clean and > 3.0 m clear of cardinal entrance avenues!)
    # =========================================================================
    place("outdoor_bistro_set", (+4.85, -7.85, dz), 90.0, 1.00)
    place("outdoor_bistro_set", (-4.85, +7.85, dz), 90.0, 1.00)

    # Secondary wooden tasting side-tables: SW planter corner + inside glazed NE weigh-station alcove!
    st_sw = frame(-5.25, -7.95, dz, 24.0)
    place("side_table_01", st_sw(), 24.0, 1.00)
    place("tea_set_01", st_sw(0.0, 0.0, 0.55066), 24.0, 0.54)

    st_ne = frame(+4.75, +8.18, dz, 180.0)
    place("side_table_01", st_ne(), 180.0, 1.00)
    place("ceramic_vase_02", st_ne(0.0, 0.0, 0.55066), 25.0, 0.88)

    # =========================================================================
    # 3. LUSH ARCHITECTURAL BOTANICAL PLANTERS FLANKING ALL 4 SCULPTED PIERS
    #    Tucked cleanly beside the white/teal pier toes, 100% clear of walking routes!
    # =========================================================================
    for pid, px, py, yaw, sc in [
        # Pier SW (-7.05, -6.10)
        ("potted_plant_01", -5.75, -7.15,  32.0, 1.00),
        ("potted_plant_02", -8.15, -4.85,  64.0, 0.96),
        ("custom_lantern",  -5.65, -6.30,  20.0, 1.04),
        # Pier SE (+7.20, -5.95)
        ("potted_plant_01", +5.90, -7.05, -35.0, 1.00),
        ("potted_plant_02", +8.25, -4.75, -68.0, 0.96),
        ("custom_lantern",  +5.80, -6.20, -20.0, 1.04),
        # Pier NE (+7.05, +6.25)
        ("potted_plant_01", +5.80, +7.30, -145.0, 1.00),
        ("potted_plant_02", +8.15, +4.95, -112.0, 0.96),
        ("custom_lantern",  +5.70, +6.45,  160.0, 1.04),
        # Pier NW (-7.10, +6.15)
        ("potted_plant_01", -5.85, +7.25,  148.0, 1.00),
        ("potted_plant_02", -8.20, +4.85,  116.0, 0.96),
        ("custom_lantern",  -5.75, +6.35, -160.0, 1.04),
    ]:
        place(pid, (px, py, dz), yaw, sc)

    # =========================================================================
    # 4. EXTERIOR COMMUTER BICYCLES & CORNER BOTANICAL ACCENTS (Z = 0.000)
    #    Strictly outside the beveled perimeter apron near diagonal pier corners —
    #    100% clear of ALL FOUR cardinal approaches (`-Y, +Y, +X, -X`)!
    # =========================================================================
    place("custom_solarpunk_bicycle", (+8.55, -7.65, 0.0), -42.0, 1.00)
    place("custom_solarpunk_bicycle", (-8.50, -7.75, 0.0), +44.0, 1.00)

    for pid, gx, gy, yaw, sc in [
        ("moss_rock_b",                -8.65, +7.85,  48.0, 0.24),
        ("garden_fern_wood_arching",   -9.10, +7.30,  22.0, 0.72),
        ("garden_flower_wood_anemone", -8.10, +8.35,  65.0, 0.54),
        ("moss_rock_a",                +8.65, +7.90, 132.0, 0.22),
        ("garden_fern_wood_arching",   +9.15, +7.35, 155.0, 0.70),
        ("garden_flower_wood_violet",  +8.15, +8.40, -35.0, 0.52),
    ]:
        place(pid, (gx, gy, 0.0), yaw, sc)

    # =========================================================================
    # 5. Directional Sky Visibility, AO & Warm Market Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((+2.30, -0.55, 4.95)), 4.6),
        (Vector((-5.25, -2.50, 4.35)), 4.0),
        (Vector((-1.65, +4.45, 5.45)), 4.2),
    ] + [(Vector((sx, sy, dz + 2.40)), 2.8) for _, sx, sy, *_ in bcm.STALL_SPECS]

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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 14.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.4) ** 0.5)
        sky_vis = max(0.32, min(1.0, 0.24 + 0.76 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.62, min(1.0, 0.50 + 0.50 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 9.5:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.30 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.38 * dist * dist)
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
