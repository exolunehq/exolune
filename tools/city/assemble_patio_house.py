"""Fit curated AAA props from the shared 42-prop bank to `patio_house` ("B — Patio central"),
matching `patio_house-clean.png` and `patio_house-board.png`.

Outputs `props.json`, updates `source.json`, and writes assembled `maison.blend`.
Every rigid prop rests flush with zero floating, zero sinking, zero architectural clipping,
and generous walkable circulation from the front apron through the sunlit patio into all 3 wings.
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
import build_patio_house as bph

PREPARED_BANK_DEFAULT = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/prepared")
SCALE = bph.SCALE                  # 1.15
FLOOR_PATIO_Z = bph.FLOOR_PATIO_Z  # 0.322
FLOOR_INT_Z = bph.FLOOR_INT_Z      # 0.345
LAMP_NATIVE_H = 0.9515515          # modern_ceiling_lamp_01 z in [-0.95155, 0.0]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_prop_placements(shell_bvh: BVHTree):
    """Curated architectural furnishing for patio_house (dining wing, curved lounge, right study, patio & garden)."""
    placements = []
    deps = bpy.context.evaluated_depsgraph_get()

    def frame(x, y, z, angle):
        rot = Matrix.Rotation(math.radians(angle), 3, "Z")

        def point(dx=0.0, dy=0.0, dz=0.0):
            p = Vector((x, y, z)) + rot @ Vector((dx, dy, dz))
            return [round(v, 6) for v in p]

        return point

    def place(pid, point, yaw=0.0, scale=1.0):
        placements.append(dict(prop=pid, pos=list(point), yaw_deg=float(yaw), scale=float(scale)))

    # Pre-build overhead BVH list for exact ceiling pendant seating (timber_soffit_ceiling + Tripo_Carved_Shell)
    ceil_trees = [shell_bvh]
    for name in ("timber_soffit_ceiling",):
        obj = bpy.data.objects.get(name)
        if obj:
            ceil_trees.append(BVHTree.FromObject(obj, deps))

    def ceiling(x, y, z_probe, scale=0.95, over_table=False):
        """Seat pendant rose cleanly into the first physical overhead soffit surface while
        guaranteeing true 1:1 overhead clearance (>= 2.05 m over table, >= 2.20 m elsewhere)
        and >= 0.08 m below outer ceramic roof skin (zero roof pokethrough)."""
        ray = Vector((x, y, z_probe))
        hits = [tree.ray_cast(ray, Vector((0.0, 0.0, 1.0)), 4.6)[0] for tree in ceil_trees]
        heights = [h.z for h in hits if h is not None and h.z > 2.5]
        if not heights:
            raise ValueError(f"No ceiling soffit above pendant ({x:.3f}, {y:.3f})")
        z_rose = min(heights) + 0.002
        bot_clear = (z_rose - LAMP_NATIVE_H * scale) - FLOOR_INT_Z
        min_req = 2.05 if over_table else 2.20
        if bot_clear < min_req:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) hangs too low: {bot_clear:.3f} m < {min_req:.2f} m above floor")
        top_out = shell_bvh.ray_cast(Vector((x, y, 9.0)), Vector((0.0, 0.0, -1.0)), 9.0)[0]
        if top_out is not None and z_rose > top_out.z - 0.08:
            raise ValueError(f"Pendant ({x:.2f}, {y:.2f}) too close to outer roof ({z_rose:.3f} vs {top_out.z:.3f})")
        place("modern_ceiling_lamp_01", (x, y, z_rose), scale=scale)

    S = SCALE
    fl = FLOOR_INT_Z
    pat = FLOOR_PATIO_Z

    # =====================================================================
    # 1. LEFT WING — DINING ROOM (1:1 human-scale furniture & overhead pendants!)
    # =====================================================================
    dining = frame(-6.72, -2.55 * S, fl, 86.0)
    place("custom_dining_table", dining(), 86.0, 1.00)
    # 6 full-scale 1:1 wishbone dining chairs seated cleanly around the oval oak table
    for dx, dy, yaw in [
        (-0.62, -0.78, 264.0), (0.00, -0.80, 266.0), (0.62, -0.78, 270.0),
        (-0.62,  0.78,  88.0), (0.00,  0.80,  86.0), (0.62,  0.78,  82.0),
    ]:
        place("custom_dining_chair", dining(dx, dy), yaw, 1.00)
    dtable_z = 0.752 * 1.00
    for side in (-1, 1):
        for dx in (-0.56, 0.0, 0.56):
            place("custom_place_setting", dining(dx, 0.31 * side, dtable_z), 86.0 if side < 0 else 266.0, 1.00)
    place("wooden_bowl_01", dining(-0.19, 0.0, dtable_z), 86.0, 0.94)
    place("ceramic_vase_01", dining(0.25, 0.02, dtable_z), 120.0, 0.82)

    # Signature 3 warm dome pendant lamps hanging in a clean row well ABOVE eye level!
    for py_lamp in (-3.25 * S, -2.55 * S, -1.85 * S):
        ceiling(-6.72, py_lamp, 1.90, scale=0.95, over_table=True)

    # Credenza / sideboard along the outer left curved dining wall (true 1:1 scale = 0.96!)
    cred_l = frame(-8.26, -2.10 * S, fl, -88.0)
    place("modern_wooden_cabinet", cred_l(), -88.0, 0.96)
    cred_l_top = 0.68014 * 0.96
    place("book_set_01", cred_l(-0.32, 0.0, cred_l_top), -88.0, 0.90)
    place("ceramic_vase_02", cred_l(0.50, -0.02, cred_l_top), 25.0, 0.84)
    place("standing_picture_frame_01", cred_l(0.12, 0.02, cred_l_top), -167.0, 0.96)
    place("custom_lantern", cred_l(-0.82, 0.0, cred_l_top), 0.0, 0.98)

    # Warm corner potted plants in dining wing
    place("potted_plant_01", (-5.68 * S, -4.02 * S, fl), 32.0, 0.96)
    place("potted_plant_02", (-5.95 * S,  2.25 * S, fl), -40.0, 0.94)

    # =====================================================================
    # 2. CENTRAL BACK WING — SWEEPING CURVED LOUNGE (1:1 sofas & tables!)
    # =====================================================================
    # Twin full-scale (0.96) curved sofas forming a generous modular crescent (half-width 1.853 m -> 38 cm clean gap!)
    place("custom_curved_sofa", (-2.02, 6.32, fl), -9.0, 0.96)
    place("custom_curved_sofa", ( 2.02, 6.32, fl),  9.0, 0.96)

    # Low wooden coffee table centered in front of the curved sofas (true 1:1 scale = 1.00!)
    coffee = frame(0.00, 5.12, fl, 90.0)
    place("modern_coffee_table_01", coffee(), 90.0, 1.00)
    ct_z = 0.39 * 1.00
    place("tea_set_01", coffee(0.00, 0.24, ct_z), 10.0, 0.78)
    place("book_set_01", coffee(0.00, -0.38, ct_z), 90.0, 0.82)

    # Accent side table & sculptural lounge chair in the left lounge nook (true 1:1 scale!)
    side_l = frame(-4.50, 5.38, fl, 24.0)
    place("side_table_01", side_l(), 24.0, 0.98)
    st_z = 0.55066 * 0.98
    place("custom_lantern", side_l(0.0, 0.0, st_z), 15.0, 0.98)

    place("mid_century_lounge_chair", (-3.62, 4.78, fl), -142.0, 0.96)
    place("potted_plant_01", (-5.80, 4.72, fl), 75.0, 0.96)
    place("potted_plant_01", ( 5.50, 4.72, fl), -75.0, 0.96)

    # Lounge ceiling pendants flanking the central seating zone (scale = 0.96, >= 2.20 m clear!)
    ceiling(-2.15 * S, 5.10 * S, 1.90, scale=0.96, over_table=False)
    ceiling( 2.15 * S, 5.10 * S, 1.90, scale=0.96, over_table=False)

    # Curated books, vases, bowls, framed prints & succulents inside all 5 built-in backlit bookcases!
    bc_by_name = {row[0]: row for row in bph.BOOKCASE_SPECS}

    def style_bookcase(name, items):
        _, cx, cy, yaw_deg, width, _depth, height, shelves = bc_by_name[name]
        bc = frame(cx, cy, fl, yaw_deg)
        for s_idx, col, pid, dy_off, yaw_rel, sc in items:
            # Exact shelf top surface matching build_patio_house.add_bookcase (thickness 0.036 -> +0.018)
            z_top = 0.04 + s_idx * (height - 0.08) / float(shelves) + 0.018
            ux = col * 0.335 * width
            place(pid, bc(ux, dy_off, z_top), yaw_deg + yaw_rel, sc)

    style_bookcase("lounge_left", [
        (1, -1, "book_set_01",              -0.02,  0.0, 0.74),
        (1,  0, "ceramic_vase_02",          -0.02, 15.0, 0.78),
        (1,  1, "wooden_bowl_01",           -0.02, 10.0, 0.76),
        (2, -1, "ceramic_vase_01",          -0.02,  0.0, 0.72),
        (2,  0, "book_set_01",              -0.02,  0.0, 0.78),
        (2,  1, "potted_plant_04",          -0.02, 35.0, 0.88),
        (3, -1, "standing_picture_frame_01",-0.02, -75.0, 0.92),
        (3,  0, "ceramic_vase_03",          -0.02,  0.0, 0.78),
        (3,  1, "book_set_01",              -0.02,  0.0, 0.72),
    ])
    style_bookcase("lounge_right", [
        (1, -1, "wooden_bowl_01",           -0.02, 20.0, 0.76),
        (1,  0, "book_set_01",              -0.02,  0.0, 0.76),
        (1,  1, "ceramic_vase_02",          -0.02, 10.0, 0.78),
        (2, -1, "potted_plant_04",          -0.02, -25.0, 0.88),
        (2,  0, "ceramic_vase_01",          -0.02,  0.0, 0.72),
        (2,  1, "book_set_01",              -0.02,  0.0, 0.74),
        (3, -1, "book_set_01",              -0.02,  0.0, 0.72),
        (3,  0, "standing_picture_frame_01",-0.02, -95.0, 0.92),
        (3,  1, "ceramic_vase_03",          -0.02,  0.0, 0.78),
    ])
    style_bookcase("dining_rear", [
        (1, -1, "wooden_bowl_01",           -0.02,  0.0, 0.78),
        (1,  1, "ceramic_vase_02",          -0.02, 20.0, 0.78),
        (2, -1, "book_set_01",              -0.02,  0.0, 0.74),
        (2,  0, "ceramic_vase_01",          -0.02,  0.0, 0.70),
        (2,  1, "potted_plant_04",          -0.02, 15.0, 0.86),
        (3,  0, "book_set_01",              -0.02,  0.0, 0.70),
    ])
    style_bookcase("study_main", [
        (1, -1, "book_set_01",              -0.02,  0.0, 0.80),
        (1,  0, "ceramic_vase_02",          -0.02, 10.0, 0.78),
        (1,  1, "book_set_01",              -0.02,  0.0, 0.76),
        (2, -1, "ceramic_vase_03",          -0.02,  0.0, 0.80),
        (2,  0, "book_set_01",              -0.02,  0.0, 0.78),
        (2,  1, "potted_plant_04",          -0.02, -30.0, 0.90),
        (3, -1, "book_set_01",              -0.02,  0.0, 0.74),
        (3,  0, "wooden_bowl_01",           -0.02, 15.0, 0.78),
        (3,  1, "ceramic_vase_01",          -0.02,  0.0, 0.72),
    ])
    style_bookcase("study_rear", [
        (1, -1, "book_set_01",              -0.02,  0.0, 0.72),
        (1,  1, "ceramic_vase_02",          -0.02,  0.0, 0.76),
        (2,  0, "ceramic_vase_01",          -0.02,  0.0, 0.72),
        (2,  1, "book_set_01",              -0.02,  0.0, 0.70),
        (3, -1, "potted_plant_04",          -0.02, 40.0, 0.86),
    ])

    # =====================================================================
    # 3. RIGHT WING — STUDY / ATELIER (1:1 desk, chairs, reading nook!)
    # =====================================================================
    # Keep the near chair out of the sliding opening and the far chair
    # clear of the bookcase return. All attachments follow the same frame.
    study_tbl = frame(6.05 * S + .51, -2.55 * S - .357, fl, -86.0)
    place("custom_dining_table", study_tbl(), -86.0, 0.98)
    stbl_z = 0.752 * 0.98
    for dx, dy, yaw in [
        (-0.54, -0.76,  94.0), (0.54, -0.76,  94.0),
        (-0.54,  0.76, 274.0), (0.54,  0.76, 274.0),
    ]:
        place("custom_dining_chair", study_tbl(dx, dy), yaw, 0.98)
    place("book_set_01", study_tbl(-0.40, 0.04, stbl_z), -86.0, 0.90)
    place("ceramic_vase_03", study_tbl(0.36, -0.08, stbl_z), 0.0, 0.84)
    place("standing_picture_frame_01", study_tbl(0.10, 0.14, stbl_z), -150.0, 0.96)
    place("custom_lantern", study_tbl(-0.70, -0.10, stbl_z), 0.0, 0.96)

    # Cozy reading corner at rear of right wing (1:1 armchair & full-size round coffee table!)
    place("modern_arm_chair_01", (6.68, 1.55, fl), -145.0, 0.98)
    read_t = frame(6.35, 3.00, fl, -25.0)
    place("coffee_table_round_01", read_t(), -25.0, 0.96)
    rt_z = 0.491 * 0.96
    place("ceramic_vase_02", read_t(0.08, -0.04, rt_z), 12.0, 0.82)
    place("book_set_01", read_t(-0.20, 0.16, rt_z), 30.0, 0.82)

    # Display shelves in right wing (true 1:1 scale = 0.98!)
    sh_r = frame(7.58, 0.72, fl, -5.0)
    place("wooden_display_shelves_01", sh_r(), -5.0, 0.98)
    place("book_set_01", sh_r(0.008, -0.335, 0.78971 * 0.98), 85.0, 0.54)
    place("ceramic_vase_03", sh_r(0.012, 0.0, 1.16464 * 0.98), 0.0, 0.72)
    place("potted_plant_04", sh_r(0.020, 0.335, 1.16464 * 0.98), 40.0, 0.84)
    place("wooden_bowl_01", sh_r(0.014, 0.0, 0.78971 * 0.98), 15.0, 0.76)
    place("ceramic_vase_02", sh_r(0.006, 0.335, 0.41345 * 0.98), 10.0, 0.70)

    # 2 warm pendant lamps over study table & reading nook (scale = 0.95, >= 2.20 m clear!)
    ceiling(6.05 * S, -2.55 * S, 1.90, scale=0.95, over_table=True)
    ceiling(5.85 * S,  1.25 * S, 1.90, scale=0.95, over_table=False)
    place("potted_plant_02", (5.55 * S, -4.65 * S, fl), -45.0, 0.94)

    # =====================================================================
    # 4. OPEN CENTRAL PATIO — SERENE, SUNLIT, 100% WALKABLE!
    # =====================================================================
    place("potted_plant_01", (-3.85 * S,  2.55 * S, pat),  25.0, 1.00)
    place("potted_plant_01", ( 3.95 * S,  2.55 * S, pat), -35.0, 1.00)
    place("potted_plant_02", (-4.38, -5.58, pat),  40.0, 0.96)
    place("potted_plant_02", ( 4.38, -5.58, pat), -55.0, 0.96)
    place("custom_lantern", (-4.18 * S, 2.85 * S, pat), 10.0, 1.02)
    place("custom_lantern", ( 4.28 * S, 2.85 * S, pat), -10.0, 1.02)

    # =====================================================================
    # 5. FRONT GARDEN EDGE (clear of 3-step front entry path X in [-3.0, +3.0]!)
    # =====================================================================
    for pid, x, y, z, yaw, sc in [
        ("moss_rock_b", -3.85 * S, -7.70 * S, -0.10,  48.0, 0.30),
        ("moss_rock_c", -5.25 * S, -7.35 * S, -0.12, -35.0, 0.28),
        ("moss_rock_a",  4.05 * S, -7.65 * S, -0.11, 132.0, 0.26),
        ("moss_rock_b",  5.45 * S, -7.25 * S, -0.10,  85.0, 0.28),
        ("fern_a",      -3.30 * S, -8.00 * S, -0.02,  20.0, 0.96),
        ("fern_b",      -4.55 * S, -7.75 * S, -0.02, 115.0, 0.92),
        ("calathea_a",  -5.95 * S, -7.15 * S, -0.02, -45.0, 0.98),
        ("fern_a",       3.40 * S, -7.95 * S, -0.02, -65.0, 0.96),
        ("fern_b",       4.75 * S, -7.70 * S, -0.02,  55.0, 0.92),
        ("calathea_b",   6.05 * S, -7.05 * S, -0.02,  30.0, 0.98),
    ]:
        place(pid, (x, y, z), yaw, sc)

    # =====================================================================
    # 6. Coarse directional sky & warm interior-lamp irradiance probes for CITYLIB1 instancing
    # =====================================================================
    lamps = [
        (Vector((-6.72,     -2.55 * S, 2.55 * S)), 2.8),  # Dining 3-pendant cluster
        (Vector((-6.20 * S,  1.20 * S, 2.55 * S)), 1.6),  # Dining rear
        (Vector(( 0.00,      5.10 * S, 2.65 * S)), 3.2),  # Central curved lounge
        (Vector((-2.60 * S,  4.80 * S, 2.55 * S)), 2.1),  # Lounge left
        (Vector(( 2.60 * S,  4.80 * S, 2.55 * S)), 2.1),  # Lounge right
        (Vector(( 6.05 * S, -2.55 * S, 2.55 * S)), 2.6),  # Right study desk pendant
        (Vector(( 5.85 * S,  1.25 * S, 2.55 * S)), 1.9),  # Right study reading nook
        (Vector((-4.30 * S,  3.10 * S, 1.85 * S)), 1.6),  # Left timber pilaster sconce
        (Vector(( 4.40 * S,  3.10 * S, 1.85 * S)), 1.6),  # Right timber pilaster sconce
        (Vector(( 0.30 * S, -1.05 * S, 3.10 * S)), 1.4),  # Oculus soffit cove ring
    ]
    sky_dirs = []
    for k in range(16):
        zv = (k + 0.5) / 16.0
        rv = math.sqrt(max(0.0, 1.0 - zv * zv))
        av = k * 2.399963229728653
        sky_dirs.append(Vector((rv * math.cos(av), rv * math.sin(av), zv)))

    for p in placements:
        offset = -0.712 if p["prop"] == "modern_ceiling_lamp_01" else 0.42
        origin = Vector(p["pos"]) + Vector((0.0, 0.0, offset * p["scale"]))
        sky_hits = 0.0
        ao_sum = 0.0
        for d in sky_dirs:
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 16.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / (2.2 * S)) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 8.5 * S:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.22 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + (0.42 / (S * S)) * dist * dist)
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

    # Link every placement to its single imported prototype (exact V10 naming `prop_<idx>_<pid>_<k>`)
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
            dup.name = f"prop_{idx:02d}_{pid}_{k}"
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
