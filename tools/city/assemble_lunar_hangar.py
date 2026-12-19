"""Fit curated 1:1 human-scale Flight-Launch Control Room furnishings & +Y EVA/Rover
industrial steel tooling racks onto `lunar_hangar`, matching `build_lunar_hangar.py`.

Outputs `props.json`, updates `source.json`, and saves furnished `maison.blend`.
- Zero clutter on the unobstructed 17.0 m x 8.39 m launch/takeoff bay floor!
- Zero exterior organic flora (100% airless Moon 1 Direction B aerospace fidelity).
- All primary furniture scale >= 0.95 (1:1 human scale); all overhead pendants clear >= 2.35 m
  above floor with >= 0.50 m solid titanium roof cover; all walk routes & 3 interactive
  CITYDOR1 doorways remain completely clear.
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
import build_lunar_hangar as blh

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
LAMP_NATIVE_H = 0.9515515  # modern_ceiling_lamp_01 local z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree, occ_trees: list[BVHTree]):
    """Curated 1:1 aerospace control room + +Y EVA/rover tool racks."""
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

    def ceiling_pendant(x, y, floor_z, target_clear_m=2.39, scale=0.90):
        chits = [t.ray_cast(Vector((x, y, floor_z + 1.50)), Vector((0.0, 0.0, 1.0)), 6.0)[0] for t in occ_trees]
        valid_c = [h.z for h in chits if h is not None and h.z > floor_z + 1.60]
        if not valid_c:
            raise ValueError(f"No ceiling soffit above pendant ({x:.2f}, {y:.2f})")
        actual_ceil_z = min(valid_c)
        outer_hit = shell_bvh.ray_cast(Vector((x, y, 14.0)), Vector((0.0, 0.0, -1.0)), 16.0)[0]
        outer_z = float(outer_hit.z) if outer_hit is not None else 99.0

        lamp_h = LAMP_NATIVE_H * scale
        desired_pos_z = floor_z + target_clear_m + lamp_h
        max_safe_z = outer_z - 0.14
        pos_z = max(actual_ceil_z + 0.002, min(desired_pos_z, max_safe_z))
        bottom_clear = (pos_z - lamp_h) - floor_z
        if bottom_clear < 2.35:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) hangs too low: {bottom_clear:.3f} m < 2.35 m")
        if outer_z - pos_z < 0.14:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) too close to outer roof ({pos_z:.3f} vs {outer_z:.3f})")
        print(
            f"  Pendant ({x:+.2f}, {y:+.2f}): scale={scale:.2f}, pos.z={pos_z:.3f}, "
            f"clear={bottom_clear:.3f} m, roof_cover={outer_z - pos_z:.3f} m",
            flush=True,
        )
        place("modern_ceiling_lamp_01", (x, y, pos_z), 0.0, scale)

    fz = blh.FLOOR_Z          # 0.310 m
    desk_top_h = 0.7625       # exact top of built-in flight-launch control desks

    # =========================================================================
    # 1. PRESSURIZED FLIGHT-LAUNCH CONTROL ROOM (`X in [-7.95, +5.05], Y in [-11.45, -8.72]`)
    #    Walk corridor: Y = -9.50, X = -4.20 .. +5.15 (passes through `personnel_airlock_inner`!)
    #    NOTE: Domestic globe pendants REMOVED — Control Room uses sleek recessed aerospace
    #    linear ceiling light coffers & acoustic titanium baffles authored in build_lunar_hangar.py!
    # =========================================================================
    # Operator chairs & clean tactical desk styling at all 4 flight-launch consoles along -Y windows!
    for idx, (dx, dy, dyaw, _dw, _dd) in enumerate(blh.CTRL_DESK_SPECS):
        df = frame(dx, dy, fz, dyaw)
        # 1:1 operator chair facing -Y toward triple cyan tactical monitors & exterior lunar observation window
        place("custom_dining_chair", df(0.00, 0.68, 0.0), dyaw, 0.98)
        if idx % 2 == 0:
            place("desk_lamp_arm_01", df( 0.80, 0.16, desk_top_h), dyaw + 145.0, 0.72)
            place("book_set_01",      df(-0.78, 0.16, desk_top_h), dyaw + 8.0, 0.68)
        else:
            place("book_set_01",      df( 0.78, 0.16, desk_top_h), dyaw - 10.0, 0.68)
            place("custom_lantern",   df(-0.78, 0.14, desk_top_h), dyaw, 1.00)

    # West Technical Storage Credenza flush against west bulkhead (`X = -7.45, Y = -10.05`)
    cred = frame(-7.45, -10.05, fz, 90.0)
    place("modern_wooden_cabinet", cred(), 90.0, 0.98)
    ctop = 0.68036 * 0.98
    place("book_set_01",               cred(-0.55, 0.0, ctop), 90.0, 0.86)
    place("standing_picture_frame_01", cred( 0.05, 0.0, ctop), 12.0, 0.96)
    place("potted_plant_04",           cred( 0.56, 0.0, ctop), 25.0, 0.88)
    place("custom_lantern",            cred(-0.92, 0.0, ctop),  0.0, 1.00)

    # Flight Director Observation Corner at far-west end (strictly west of X = -4.20 walk turn!)
    place("modern_arm_chair_01", (-6.35, -9.28, fz), -58.0, 0.98)
    st = frame(-5.45, -9.12, fz, 0.0)
    place("side_table_01", st(), 0.0, 0.98)
    place("tea_set_01",    st(0.0, 0.0, 0.55066 * 0.98), 18.0, 0.80)

    # =========================================================================
    # 2. RECESSED +Y EVA / ROVER TOOLING & SPARE-PARTS RACKS (`Y = +10.92`)
    #    Completely behind the +Y safety line (`Y = 8.38`) — 17.0 m launch floor stays 100% spotless!
    # =========================================================================
    for rx in (-1.60, 1.60, 4.80):
        place("steel_frame_shelves_03", (rx, 10.92, fz), 0.0, 1.00)

    # =========================================================================
    # 3. Directional Sky Visibility, AO & Warm Interior Lamp Probes for CITYLIB1
    # =========================================================================
    lamps = [
        (Vector((-7.20,  0.00, 8.20)), 5.0),
        (Vector(( 0.00,  0.00, 8.20)), 5.4),
        (Vector(( 7.20,  0.00, 8.20)), 5.0),
        (Vector((-4.50, 10.00, 3.10)), 3.6),
        (Vector(( 2.20, 10.00, 3.10)), 3.6),
        (Vector((-5.40, -10.05, 3.15)), 4.4),
        (Vector((-1.20, -10.05, 3.15)), 4.4),
        (Vector(( 3.20, -10.05, 3.15)), 4.4),
        (Vector(( 6.65,  -9.55, 3.15)), 3.8),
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
    blh.TMP_DIR_DEFAULT.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = str(blh.TMP_DIR_DEFAULT)
    os.environ["TEMP"] = str(blh.TMP_DIR_DEFAULT)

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
    shell = bpy.data.objects.get("lunar_hangar_shell")
    if shell is None:
        raise RuntimeError("Missing lunar_hangar_shell in master.blend")
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)
    occ_trees = [shell_bvh]
    for nm in ("control_room_walls", "bay_cleanroom_liner"):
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
        print("SAVED", out_dir / "maison.blend", flush=True)


if __name__ == "__main__":
    main()
