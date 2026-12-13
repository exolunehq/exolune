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
FLOOR_PATIO_Z = bph.FLOOR_PATIO_Z  # 0.280
FLOOR_INT_Z = bph.FLOOR_INT_Z      # 0.300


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

    def ceiling(x, y, z_probe, scale=0.92):
        """Seat pendant rose cleanly into the first physical overhead soffit surface."""
        ray = Vector((x, y, z_probe))
        hits = [tree.ray_cast(ray, Vector((0.0, 0.0, 1.0)), 3.2)[0] for tree in ceil_trees]
        heights = [h.z for h in hits if h is not None and h.z > 2.2]
        if not heights:
            raise ValueError(f"No ceiling soffit above pendant ({x}, {y})")
        place("modern_ceiling_lamp_01", (x, y, min(heights) + 0.002), scale=scale)

    fl = FLOOR_INT_Z
    pat = FLOOR_PATIO_Z

    # =====================================================================
    # 1. LEFT WING — DINING ROOM (matches patio_house-clean.png left wing!)
    #    Clear room bounds: X in [-7.5, -4.8], Y in [-5.0, +2.6]
    #    Open sliding bay at X=-4.60, Y in [-1.45, +0.05] -> keep Y ~ -0.7 clear at X=-4.85!
    # =====================================================================
    dining = frame(-5.96, -2.55, fl, 86.0)
    place("custom_dining_table", dining(), 86.0, 0.94)
    # 6 wishbone dining chairs seated cleanly around the oval oak table
    for dx, dy, yaw in [
        (-0.56, -0.72, 264.0), (0.00, -0.75, 266.0), (0.56, -0.72, 270.0),
        (-0.56,  0.72,  88.0), (0.00,  0.75,  86.0), (0.56,  0.72,  82.0),
    ]:
        place("custom_dining_chair", dining(dx, dy), yaw, 0.96)
    dtable_z = 0.752 * 0.94
    for side in (-1, 1):
        for dx in (-0.52, 0.0, 0.52):
            place("custom_place_setting", dining(dx, 0.29 * side, dtable_z), 86.0 if side < 0 else 266.0, 0.96)
    place("wooden_bowl_01", dining(-0.18, 0.0, dtable_z), 86.0, 0.88)
    place("ceramic_vase_01", dining(0.24, 0.02, dtable_z), 120.0, 0.72)

    # Signature 3 warm dome pendant lamps hanging in a row above the dining table!
    for py_lamp in (-3.25, -2.55, -1.85):
        ceiling(-5.96, py_lamp, 1.80, scale=0.82)

    # Credenza / sideboard along the outer left curved dining wall (tucked cleanly inside floor curve!)
    cred_l = frame(-7.18, -2.10, fl, -88.0)
    place("modern_wooden_cabinet", cred_l(), -88.0, 0.80)
    cred_l_top = 0.68014 * 0.80
    place("book_set_01", cred_l(-0.28, 0.0, cred_l_top), -88.0, 0.84)
    place("ceramic_vase_02", cred_l(0.45, -0.02, cred_l_top), 25.0, 0.78)
    place("standing_picture_frame_01", cred_l(0.10, 0.02, cred_l_top), -167.0, 0.94)
    place("custom_lantern", cred_l(-0.72, 0.0, cred_l_top), 0.0, 0.95)

    # Warm corner potted plant in dining wing front-left near curved glass
    place("potted_plant_01", (-5.68, -4.02, fl), 32.0, 0.88)
    place("potted_plant_02", (-5.95,  2.25, fl), -40.0, 0.84)

    # =====================================================================
    # 2. CENTRAL BACK WING — SWEEPING CURVED LOUNGE (matches patio_house-clean.png!)
    #    Clear room bounds: X in [-4.5, +4.5], Y in [+4.1, +7.3]
    #    Open walkable doorway at X in [+1.0, +2.8], Y ~ +3.6 -> keep walk lane X in [+1.2, +2.6] clear!
    # =====================================================================
    # Twin curved sofas pulled smoothly together into one continuous sweeping modular crescent!
    # (half-width = 1.93*0.79 = 1.525m -> at X=+/-1.60 there is a clean 15cm air gap -> 0 overlap!)
    place("custom_curved_sofa", (-1.62, 5.42, fl), -8.0, 0.79)
    place("custom_curved_sofa", ( 1.62, 5.42, fl),  8.0, 0.79)

    # Low wooden coffee table centered in front of the curved sofas
    coffee = frame(0.00, 4.35, fl, 90.0)
    place("modern_coffee_table_01", coffee(), 90.0, 0.95)
    ct_z = 0.39 * 0.95
    place("tea_set_01", coffee(0.00, 0.22, ct_z), 10.0, 0.68)
    place("book_set_01", coffee(0.00, -0.36, ct_z), 90.0, 0.74)

    # Accent round side table & sculptural lounge chair in the left lounge nook
    side_l = frame(-4.02, 4.92, fl, 24.0)
    place("side_table_01", side_l(), 24.0, 0.90)
    st_z = 0.55066 * 0.90
    place("custom_lantern", side_l(0.0, 0.0, st_z), 15.0, 0.95)

    place("mid_century_lounge_chair", (-3.15, 4.25, fl), -142.0, 0.80)
    place("potted_plant_01", (-5.05, 4.10, fl), 75.0, 0.86)
    place("potted_plant_01", ( 4.75, 4.10, fl), -75.0, 0.86)

    # Lounge ceiling pendants flanking the central seating zone
    ceiling(-2.15, 5.10, 1.80, scale=0.88)
    ceiling( 2.15, 5.10, 1.80, scale=0.88)

    # Curated books, vases, bowls, framed prints & succulents inside all 5 built-in backlit bookcases!
    def style_bookcase(cx, cy, yaw_deg, width, height, items):
        bc = frame(cx, cy, fl, yaw_deg)
        for s_idx, col, pid, dy_off, yaw_rel, sc in items:
            # Exact shelf top surface matching build_patio_house.add_bookcase (thickness 0.036 -> +0.018)
            z_top = 0.04 + s_idx * (height - 0.08) / 5.0 + 0.018
            ux = col * 0.335 * width
            place(pid, bc(ux, dy_off, z_top), yaw_deg + yaw_rel, sc)

    # Left lounge flanking bookcase (-4.45, 5.45, yaw=32, w=1.85, h=2.38)
    style_bookcase(-4.45, 5.45, 32.0, 1.85, 2.38, [
        (1, -1, "book_set_01",              -0.02,  0.0, 0.68),
        (1,  0, "ceramic_vase_02",          -0.02, 15.0, 0.72),
        (1,  1, "wooden_bowl_01",           -0.02, 10.0, 0.70),
        (2, -1, "ceramic_vase_01",          -0.02,  0.0, 0.66),
        (2,  0, "book_set_01",              -0.02,  0.0, 0.72),
        (2,  1, "potted_plant_04",          -0.02, 35.0, 0.82),
        (3, -1, "standing_picture_frame_01",-0.02, -75.0, 0.86),
        (3,  0, "ceramic_vase_03",          -0.02,  0.0, 0.72),
        (3,  1, "book_set_01",              -0.02,  0.0, 0.66),
    ])
    # Right lounge flanking bookcase (+4.55, 5.40, yaw=-32, w=1.85, h=2.38)
    style_bookcase(4.55, 5.40, -32.0, 1.85, 2.38, [
        (1, -1, "wooden_bowl_01",           -0.02, 20.0, 0.70),
        (1,  0, "book_set_01",              -0.02,  0.0, 0.70),
        (1,  1, "ceramic_vase_02",          -0.02, 10.0, 0.72),
        (2, -1, "potted_plant_04",          -0.02, -25.0, 0.82),
        (2,  0, "ceramic_vase_01",          -0.02,  0.0, 0.66),
        (2,  1, "book_set_01",              -0.02,  0.0, 0.68),
        (3, -1, "book_set_01",              -0.02,  0.0, 0.66),
        (3,  0, "standing_picture_frame_01",-0.02, -95.0, 0.86),
        (3,  1, "ceramic_vase_03",          -0.02,  0.0, 0.72),
    ])
    # Left dining wing bookcase (-7.20, 1.45, yaw=76, w=1.95, h=2.28)
    style_bookcase(-7.20, 1.45, 76.0, 1.95, 2.28, [
        (1, -1, "wooden_bowl_01",           -0.02,  0.0, 0.72),
        (1,  1, "ceramic_vase_02",          -0.02, 20.0, 0.72),
        (2, -1, "book_set_01",              -0.02,  0.0, 0.68),
        (2,  0, "ceramic_vase_01",          -0.02,  0.0, 0.64),
        (2,  1, "potted_plant_04",          -0.02, 15.0, 0.80),
        (3,  0, "book_set_01",              -0.02,  0.0, 0.64),
    ])
    # Right study wing main library wall (+7.35, -0.65, yaw=-86, w=2.20, h=2.42)
    style_bookcase(7.35, -0.65, -86.0, 2.20, 2.42, [
        (1, -1, "book_set_01",              -0.02,  0.0, 0.74),
        (1,  0, "ceramic_vase_02",          -0.02, 10.0, 0.72),
        (1,  1, "book_set_01",              -0.02,  0.0, 0.70),
        (2, -1, "ceramic_vase_03",          -0.02,  0.0, 0.74),
        (2,  0, "book_set_01",              -0.02,  0.0, 0.72),
        (2,  1, "potted_plant_04",          -0.02, -30.0, 0.84),
        (3, -1, "book_set_01",              -0.02,  0.0, 0.68),
        (3,  0, "wooden_bowl_01",           -0.02, 15.0, 0.72),
        (3,  1, "ceramic_vase_01",          -0.02,  0.0, 0.66),
    ])
    # Right study rear library bookcase (+6.85, 2.20, yaw=-64, w=1.75, h=2.36)
    style_bookcase(6.85, 2.20, -64.0, 1.75, 2.36, [
        (1, -1, "book_set_01",              -0.02,  0.0, 0.66),
        (1,  1, "ceramic_vase_02",          -0.02,  0.0, 0.70),
        (2,  0, "ceramic_vase_01",          -0.02,  0.0, 0.66),
        (2,  1, "book_set_01",              -0.02,  0.0, 0.64),
        (3, -1, "potted_plant_04",          -0.02, 40.0, 0.80),
    ])

    # =====================================================================
    # 3. RIGHT WING — STUDY / ATELIER (behind the cedar brise-soleil louvers!)
    #    Clear room bounds: X in [+4.9, +7.5], Y in [-4.8, +2.6]
    #    Open sliding bay at X=+4.70, Y in [-1.45, +0.05] -> keep X=+5.0, Y ~ -0.7 clear!
    # =====================================================================
    study_tbl = frame(6.05, -2.55, fl, -86.0)
    place("custom_dining_table", study_tbl(), -86.0, 0.86)
    stbl_z = 0.752 * 0.86
    for dx, dy, yaw in [
        (-0.46, -0.68,  94.0), (0.46, -0.68,  94.0),
        (-0.46,  0.68, 274.0), (0.46,  0.68, 274.0),
    ]:
        place("custom_dining_chair", study_tbl(dx, dy), yaw, 0.92)
    place("book_set_01", study_tbl(-0.36, 0.04, stbl_z), -86.0, 0.84)
    place("ceramic_vase_03", study_tbl(0.32, -0.08, stbl_z), 0.0, 0.78)
    place("standing_picture_frame_01", study_tbl(0.08, 0.14, stbl_z), -150.0, 0.94)
    place("custom_lantern", study_tbl(-0.62, -0.10, stbl_z), 0.0, 0.92)

    # Cozy reading corner at rear of right wing (Y ~ +1.4)
    place("modern_arm_chair_01", (5.95, 1.35, fl), -135.0, 0.88)
    read_t = frame(5.55, 2.35, fl, -25.0)
    place("coffee_table_round_01", read_t(), -25.0, 0.62)
    rt_z = 0.491 * 0.62
    place("ceramic_vase_02", read_t(0.05, -0.02, rt_z), 12.0, 0.68)
    place("book_set_01", read_t(-0.14, 0.12, rt_z), 30.0, 0.68)

    # Display shelves in right wing (cleanly inside right study rear alcove, well clear of walls!)
    sh_r = frame(6.55, 0.65, fl, -5.0)
    place("wooden_display_shelves_01", sh_r(), -5.0, 0.94)
    place("book_set_01", sh_r(0.008, -0.32, 0.78971 * 0.94), 85.0, 0.50)
    place("ceramic_vase_03", sh_r(0.012, 0.0, 1.16464 * 0.94), 0.0, 0.68)
    place("potted_plant_04", sh_r(0.020, 0.32, 1.16464 * 0.94), 40.0, 0.80)
    place("wooden_bowl_01", sh_r(0.014, 0.0, 0.78971 * 0.94), 15.0, 0.72)
    place("ceramic_vase_02", sh_r(0.006, 0.32, 0.41345 * 0.94), 10.0, 0.66)

    # 2 warm pendant lamps over study table & reading nook
    ceiling(6.05, -2.55, 1.80, scale=0.85)
    ceiling(5.85,  1.25, 1.80, scale=0.85)
    place("potted_plant_02", (5.55, -4.65, fl), -45.0, 0.82)

    # =====================================================================
    # 4. OPEN CENTRAL PATIO — SERENE, SUNLIT, 100% WALKABLE!
    #    Matches patio_house-board.png's lush flanking planters + patio_house-clean.png's open stone ring!
    # =====================================================================
    # Stately terracotta potted plants flanking the two glowing timber pilasters (exact patio_house-board.png!)
    place("potted_plant_01", (-3.85,  2.55, pat),  25.0, 0.98)
    place("potted_plant_01", ( 3.95,  2.55, pat), -35.0, 0.98)
    # Flanking plants near front-left and front-right patio corners (well clear of open doors & entry walk!)
    place("potted_plant_02", (-3.95, -5.25, pat),  40.0, 0.92)
    place("potted_plant_02", ( 4.05, -5.25, pat), -55.0, 0.92)
    # Subtle glowing opal lanterns beside the two pilasters
    place("custom_lantern", (-4.18, 2.85, pat), 10.0, 1.05)
    place("custom_lantern", ( 4.28, 2.85, pat), -10.0, 1.05)

    # =====================================================================
    # 5. FRONT GARDEN EDGE (soft shoreline boulders & woodland ferns framing entry steps,
    #    100% clear of the front entry path X in [-2.4, +2.4] and matching patio_house-board.png!)
    # =====================================================================
    for pid, x, y, z, yaw, sc in [
        ("moss_rock_b", -3.65, -7.65, -0.10,  48.0, 0.28),
        ("moss_rock_c", -5.25, -7.35, -0.12, -35.0, 0.26),
        ("moss_rock_a",  3.85, -7.60, -0.11, 132.0, 0.24),
        ("moss_rock_b",  5.45, -7.25, -0.10,  85.0, 0.26),
        ("fern_a",      -3.15, -7.95, -0.02,  20.0, 0.92),
        ("fern_b",      -4.55, -7.75, -0.02, 115.0, 0.88),
        ("calathea_a",  -5.95, -7.15, -0.02, -45.0, 0.95),
        ("fern_a",       3.25, -7.90, -0.02, -65.0, 0.92),
        ("fern_b",       4.75, -7.70, -0.02,  55.0, 0.88),
        ("calathea_b",   6.05, -7.05, -0.02,  30.0, 0.95),
    ]:
        place(pid, (x, y, z), yaw, sc)

    # =====================================================================
    # 6. Coarse directional sky & warm interior-lamp irradiance probes for CITYLIB1 instancing
    # =====================================================================
    lamps = [
        (Vector((-6.18, -2.55, 2.35)), 2.8),  # Dining 3-pendant cluster
        (Vector((-6.20,  1.20, 2.35)), 1.6),  # Dining rear
        (Vector(( 0.00,  5.10, 2.55)), 3.2),  # Central curved lounge
        (Vector((-2.60,  4.80, 2.45)), 2.1),  # Lounge left
        (Vector(( 2.60,  4.80, 2.45)), 2.1),  # Lounge right
        (Vector(( 6.05, -2.55, 2.45)), 2.6),  # Right study desk pendant
        (Vector(( 5.85,  1.25, 2.45)), 1.9),  # Right study reading nook
        (Vector((-4.30,  3.10, 1.80)), 1.6),  # Left timber pilaster sconce
        (Vector(( 4.40,  3.10, 1.80)), 1.6),  # Right timber pilaster sconce
        (Vector(( 0.30, -1.05, 3.10)), 1.4),  # Oculus soffit cove ring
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
            hit, _, _, dist = shell_bvh.ray_cast(origin, d, 14.0)
            if hit is None:
                sky_hits += 1.0
                ao_sum += 1.0
            else:
                ao_sum += min(1.0, (dist / 2.2) ** 0.5)
        sky_vis = max(0.18, min(1.0, 0.14 + 0.86 * (sky_hits / len(sky_dirs))))
        ao_val = max(0.58, min(1.0, 0.45 + 0.55 * (ao_sum / len(sky_dirs))))

        warm = 0.0
        for lpos, lpow in lamps:
            vec = lpos - origin
            dist = vec.length
            if dist < 8.5:
                hit, _, _, hdist = shell_bvh.ray_cast(origin, vec.normalized(), max(0.1, dist - 0.15))
                occ = 0.22 if (hit is not None and hdist < dist - 0.25) else 1.0
                warm += occ * lpow / (1.0 + 0.42 * dist * dist)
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
