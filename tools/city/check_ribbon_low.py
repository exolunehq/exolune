"""Automated geometric, 1:1 human-scale, 5-LOD PV, door, prop-contact, walkability & BEFORE/AFTER Cycles proof audit for `ribbon_low`.

Run in Blender:
  blender -b -t 6 --factory-startup --python-exit-code 1 -P tools/city/check_ribbon_low.py -- --arch <dir> [--out audit.json] [--render-proof proof.png]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_ribbon_low as brl
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts
from furnished_contacts import receivers

LEGACY_GLB_DEFAULT = Path(r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/ribbon_low/master.glb")

PRIMARY_FURNITURE_PROPS = {
    "custom_curved_sofa",
    "custom_dining_table",
    "custom_dining_chair",
    "custom_platform_bed",
    "modern_arm_chair_01",
    "mid_century_lounge_chair",
    "coffee_table_round_01",
    "wooden_display_shelves_01",
    "custom_terrace_set",
    "outdoor_bistro_set",
    "modern_coffee_table_01",
    "modern_wooden_cabinet",
}

TABLE_FOOTPRINT_PROPS = {
    "custom_dining_table",
    "coffee_table_round_01",
    "modern_coffee_table_01",
}

RECIPE_LOD_RATIOS = [1.0, 0.6, 0.3, 0.12, 0.045]


def mesh_tris_world(obj):
    m = obj.data
    m.calc_loop_triangles()
    M = np.asarray(obj.matrix_world)
    v = np.empty((len(m.vertices), 3), dtype="f4")
    m.vertices.foreach_get("co", v.ravel())
    v = v @ M[:3, :3].T + M[:3, 3]
    f = np.empty((len(m.loop_triangles), 3), dtype="i4")
    m.loop_triangles.foreach_get("vertices", f.ravel())
    return v[f]


def world_bvh(obj):
    t = mesh_tris_world(obj)
    verts = t.reshape(-1, 3).tolist()
    faces = np.arange(len(verts)).reshape(-1, 3).tolist()
    return BVHTree.FromPolygons(verts, faces, all_triangles=True)


def check_shell_and_pv(shell, pv_cells, meta):
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)

    bm = bmesh.new()
    bm.from_mesh(shell.data)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()

    pv_bvh = BVHTree.FromObject(pv_cells, deps)
    pv_overlap = len(pv_bvh.overlap(shell_bvh))

    laminate = meta["roof_laminate"]
    lod_reports = []
    for level, ratio in enumerate(RECIPE_LOD_RATIOS):
        if level == 0:
            s_tris = mesh_tris_world(shell).reshape(-1, 3)
        else:
            dup = shell.copy()
            dup.data = shell.data.copy()
            bpy.context.collection.objects.link(dup)
            bpy.context.view_layer.objects.active = dup
            mod = dup.modifiers.new("Dec", "DECIMATE")
            mod.ratio = ratio
            mod.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=mod.name)
            s_tris = mesh_tris_world(dup).reshape(-1, 3)
            bpy.data.objects.remove(dup, do_unlink=True)
        roof = surface_contacts.upward_triangles(s_tris)
        tree = roof_laminate.roof_surface(s_tris)
        for fi, field in enumerate(laminate["fields"]):
            panel, glass, rim, rep = roof_laminate.construct(field, level, tree, roof)
            rep["field_index"] = fi
            lod_reports.append(rep)

    return {
        "shell_non_manifold_edges": non_manifold,
        "shell_boundary_edges": boundary,
        "pv_fields": len(laminate["fields"]),
        "pv_lod0_shell_overlaps": pv_overlap,
        "pv_5lod_min_clearance_mm": round(min(r["clearance_guaranteed_m"] for r in lod_reports) * 1000.0, 2),
        "pv_5lod_max_correction_mm": round(max(r["correction_m"] for r in lod_reports) * 1000.0, 2),
        "pv_5lod_reports": lod_reports,
    }


def check_props(arch_objs, prop_objs):
    shell = bpy.data.objects["Tripo_Carved_Shell"]
    shell_bvh = world_bvh(shell)
    glazing_bvhs = [
        (nm, world_bvh(bpy.data.objects[nm]))
        for nm in ("architectural_glass", "balustrade_glass", "staircase_glass", "interior_partitions_oak")
        if bpy.data.objects.get(nm)
    ]

    sup_v, sup_f = [], []
    for o in arch_objs:
        if o.name in ("architectural_glass", "balustrade_glass", "staircase_glass", "interior_linen_curtains"):
            continue
        t = mesh_tris_world(o)
        n = len(t)
        base = len(sup_v)
        sup_v.extend(t.reshape(-1, 3).tolist())
        sup_f.extend((np.arange(n * 3).reshape(-1, 3) + base).tolist())
    support_bvh = BVHTree.FromPolygons(sup_v, sup_f, all_triangles=True)

    by_idx = {}
    for o in prop_objs:
        idx = int(o.name.split("_")[1])
        by_idx.setdefault(idx, []).append(o)

    shell_clips, glass_clips, floaters = [], [], []
    for idx, objs in sorted(by_idx.items()):
        pid = "_".join(objs[0].name.split("_")[2:-1])
        is_botanical = any(k in pid for k in ("fern", "calathea", "moss_rock", "garden_"))
        is_pendant = pid == "modern_ceiling_lamp_01"
        is_tabletop = any(k in pid for k in (
            "vase", "bowl", "tea_set", "book_set", "frame", "lantern", "board",
            "place_setting", "desk_lamp", "potted_plant_04",
        ))
        pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in objs])
        lo, hi = pts.min(0), pts.max(0)
        cx, cy = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1])

        if not is_botanical:
            for o in objs:
                obvh = world_bvh(o)
                if not is_pendant:
                    ov_sh = obvh.overlap(shell_bvh)
                    if len(ov_sh) > 8 and not (
                        abs(lo[2] - brl.DECK_2_Z) < 0.045 or abs(lo[2] - brl.DECK_3_Z) < 0.045
                    ):
                        shell_clips.append({
                            "idx": idx, "prop": pid, "part": o.name,
                            "overlaps": len(ov_sh),
                            "pos": [round(float(cx), 2), round(float(cy), 2), round(float(lo[2]), 3)],
                        })
                for gnm, gbvh in glazing_bvhs:
                    ov_g = obvh.overlap(gbvh)
                    if len(ov_g) > 0:
                        glass_clips.append({"idx": idx, "prop": pid, "vs": gnm, "overlaps": len(ov_g)})

        if not is_tabletop and not is_pendant and not is_botanical and lo[2] > 0.15:
            hit = support_bvh.ray_cast((cx, cy, lo[2] + 0.25), (0.0, 0.0, -1.0), 0.65)[0]
            if hit is None or abs(lo[2] - hit.z) > 0.04:
                floaters.append({
                    "idx": idx, "prop": pid, "pos": [round(float(cx), 2), round(float(cy), 2)],
                    "lo_z": round(float(lo[2]), 3),
                    "support_z": None if hit is None else round(float(hit.z), 3),
                })

    return {
        "prop_instances": len(by_idx),
        "shell_clips": shell_clips,
        "glass_clips": glass_clips,
        "floor_floaters": floaters,
    }


def check_walkability(arch_dir: Path):
    """Exact City.cpp ResolveMovement capsule clearance check (r=0.28 m, body z+[0.35,1.68]) + floor/barriers."""
    col_p = arch_dir / "collision.json"
    ws_p = arch_dir / "walk_spec.json"
    if not col_p.exists() or not ws_p.exists():
        return None
    col = json.loads(col_p.read_text(encoding="utf8"))
    ws = json.loads(ws_p.read_text(encoding="utf8"))
    walk_tris = col["walk_triangles"]
    wall_tris = col["wall_triangles"]

    def pt_seg_d2(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

    def pt_tri_d2(px, py, a, b, c):
        c1 = (b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])
        c2 = (c[0] - b[0]) * (py - b[1]) - (c[1] - b[1]) * (px - b[0])
        c3 = (a[0] - c[0]) * (py - c[1]) - (a[1] - c[1]) * (px - c[0])
        if (c1 >= 0 and c2 >= 0 and c3 >= 0) or (c1 <= 0 and c2 <= 0 and c3 <= 0):
            return 0.0
        return min(
            pt_seg_d2(px, py, a[0], a[1], b[0], b[1]),
            pt_seg_d2(px, py, b[0], b[1], c[0], c[1]),
            pt_seg_d2(px, py, c[0], c[1], a[0], a[1]),
        )

    def min_clear(x, y, z):
        zlo, zhi = z + 0.35, z + 1.68
        best = 99.0
        for tri in wall_tris:
            if max(tri[0][2], tri[1][2], tri[2][2]) < zlo or min(tri[0][2], tri[1][2], tri[2][2]) > zhi:
                continue
            if max(tri[0][0], tri[1][0], tri[2][0]) < x - best or min(tri[0][0], tri[1][0], tri[2][0]) > x + best:
                continue
            if max(tri[0][1], tri[1][1], tri[2][1]) < y - best or min(tri[0][1], tri[1][1], tri[2][1]) > y + best:
                continue
            d = pt_tri_d2(x, y, tri[0], tri[1], tri[2])
            if d < best:
                best = d
        return best

    def ray_tri(orig, d, a, b, c):
        e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        h = (d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0])
        det = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2]
        if abs(det) < 1e-7:
            return None
        f = 1.0 / det
        s = (orig[0] - a[0], orig[1] - a[1], orig[2] - a[2])
        u = f * (s[0] * h[0] + s[1] * h[1] + s[2] * h[2])
        if u < -1e-4 or u > 1.0 + 1e-4:
            return None
        q = (s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0])
        v = f * (d[0] * q[0] + d[1] * q[1] + d[2] * q[2])
        if v < -1e-4 or u + v > 1.0 + 1e-4:
            return None
        return f * (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2])

    min_clearance = 99.0
    worst_sample = None
    missing_floor = []
    for r in ws["routes"]:
        pts = r["points"]
        for i in range(len(pts)):
            p0 = pts[i]
            ok_f = False
            for tri in walk_tris:
                t = ray_tri((p0[0], p0[1], p0[2] + 0.55), (0.0, 0.0, -1.0), tri[0], tri[1], tri[2])
                if t is not None and 0.0 <= t <= 1.15 and abs((p0[2] + 0.55 - t) - p0[2]) <= 0.25:
                    ok_f = True
                    break
            if not ok_f:
                missing_floor.append({"route": r["name"], "idx": i, "pos": p0})
            samples = [(i, p0)]
            if i + 1 < len(pts):
                p1 = pts[i + 1]
                L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                nstep = max(1, int(L / 0.06))
                for s in range(1, nstep):
                    t = s / nstep
                    samples.append((i + t, [p0[k] + (p1[k] - p0[k]) * t for k in range(3)]))
            for tag, q in samples:
                c = min_clear(*q)
                if c < min_clearance:
                    min_clearance = c
                    worst_sample = {"route": r["name"], "idx": round(tag, 2), "pos": [round(v, 3) for v in q], "clear_m": round(c, 3)}

    barriers_ok = {}
    for b in ws["barriers"]:
        p0, p1 = b["from"], b["to"]
        d = [p1[k] - p0[k] for k in range(3)]
        L = math.sqrt(sum(v * v for v in d))
        dn = [v / L for v in d]
        hit = False
        for zoff in (0.5, 0.9, 1.4):
            orig = (p0[0], p0[1], p0[2] + zoff)
            for tri in wall_tris:
                t = ray_tri(orig, dn, tri[0], tri[1], tri[2])
                if t is not None and 0.0 <= t <= L:
                    hit = True
                    break
            if hit:
                break
        barriers_ok[b["name"]] = hit

    return {
        "min_wall_clearance_m": round(min_clearance, 3),
        "worst_sample": worst_sample,
        "missing_floor_pts": len(missing_floor),
        "missing_floor_detail": missing_floor[:5],
        "barriers_blocked": barriers_ok,
    }


def check_human_scale(arch_dir: Path, prop_objs):
    """Hard 1:1 human-scale audit (Walker::Eye = 1.68 m) for ceilings, lamps, furniture, doors, stairs & skirt."""
    shell = bpy.data.objects["Tripo_Carved_Shell"]
    shell_bvh = world_bvh(shell)
    ceil_bvhs = [shell_bvh]
    for nm in ("ceiling_oak_medallions", "ceiling_led_halos"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_bvhs.append(world_bvh(o))

    floor_bvhs = {}
    for st, nm in (("L1", "interior_l1_floor"), ("L2", "interior_l2_floor"), ("L3", "interior_l3_floor")):
        o = bpy.data.objects.get(nm)
        if o:
            floor_bvhs[st] = world_bvh(o)

    storey_probes = {
        "L1": (brl.FLOOR_1_Z, [(-7.40, -3.50), (0.65, -0.60), (7.60, 0.20), (7.40, 4.80)]),
        "L2": (brl.FLOOR_2_Z, [(-7.20, -3.40), (0.70, -0.45), (7.40, 1.20)]),
        "L3": (brl.FLOOR_3_Z, [(-7.10, -3.35), (0.65, -0.40), (brl.CROWN_B_C[0], brl.CROWN_B_C[1])]),
    }
    ceilings = {}
    for st, (fz_nom, pts_xy) in storey_probes.items():
        clears = []
        for x, y in pts_xy:
            fhit = floor_bvhs[st].ray_cast((x, y, fz_nom + 0.50), (0.0, 0.0, -1.0), 1.0)[0]
            fz = fhit.z if fhit is not None else fz_nom
            chits = [t.ray_cast((x, y, fz + 0.50), (0.0, 0.0, 1.0), 6.0)[0] for t in ceil_bvhs]
            cz = min(h.z for h in chits if h is not None)
            clears.append(round(float(cz - fz), 3))
        ceilings[st] = {"samples_m": clears, "min_m": min(clears)}

    stair_12_riser = (brl.FLOOR_2_Z - brl.FLOOR_1_Z) / brl.RISERS_12
    stair_23_riser = (brl.FLOOR_3_Z - brl.FLOOR_2_Z) / brl.RISERS_23

    bal_pts = mesh_tris_world(bpy.data.objects["balustrade_handrail"]).reshape(-1, 3)
    l2_bal_h = round(float(bal_pts[bal_pts[:, 2] < 5.5, 2].max()) - brl.DECK_2_Z, 3)
    l3_bal_h = round(float(bal_pts[bal_pts[:, 2] >= 5.5, 2].max()) - brl.DECK_3_Z, 3)

    ki_pts = mesh_tris_world(bpy.data.objects["kitchen_island_stone"]).reshape(-1, 3)
    ki_l1_h = round(float(ki_pts[ki_pts[:, 2] < 3.0, 2].max()) - brl.FLOOR_1_Z, 3)
    ki_l2_h = round(float(ki_pts[ki_pts[:, 2] >= 3.0, 2].max()) - brl.FLOOR_2_Z, 3)

    skirt_pts = mesh_tris_world(bpy.data.objects["foundation_plinth"]).reshape(-1, 3)
    skirt_min_z = round(float(skirt_pts[:, 2].min()), 3)

    # Doors audit
    doors_p = arch_dir / "doors.json"
    doors_doc = json.loads(doors_p.read_text(encoding="utf8")) if doors_p.exists() else {"doors": []}
    door_summary = []
    for d in doors_doc["doors"]:
        glb = Path(d["glb"])
        h = d["z_range"][1] - d["z_range"][0]
        door_summary.append({
            "id": d["id"], "kind": d["kind"],
            "height_m": round(h, 3),
            "glb_exists": glb.is_file(),
            "sha_ok": glb.is_file() and hst.sha256_file(glb) == d["glb_sha256"],
        })

    # Furniture scale & pendant clearance audit
    props_p = arch_dir / "props.json"
    primary_min_scale = None
    undersized_primary = []
    pendant_reports = []
    if props_p.exists() and prop_objs:
        placements = json.loads(props_p.read_text(encoding="utf8"))["placements"]
        by_idx = {}
        for o in prop_objs:
            idx = int(o.name.split("_")[1])
            by_idx.setdefault(idx, []).append(o)

        up_check_bvhs = [
            (nm, world_bvh(bpy.data.objects[nm]))
            for nm in ("interior_l2_floor", "interior_l3_floor", "solar_pv_arrays")
            if bpy.data.objects.get(nm)
        ]

        for idx, item in enumerate(placements):
            pid = item["prop"]
            sc = float(item["scale"])
            if pid in PRIMARY_FURNITURE_PROPS:
                primary_min_scale = sc if primary_min_scale is None else min(primary_min_scale, sc)
                if sc < 0.94:
                    undersized_primary.append({"idx": idx, "prop": pid, "scale": sc})
            if pid != "modern_ceiling_lamp_01":
                continue
            pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in by_idx[idx]])
            lo_z, hi_z = float(pts[:, 2].min()), float(pts[:, 2].max())
            x, y = float(item["pos"][0]), float(item["pos"][1])
            if lo_z < brl.FLOOR_2_Z:
                st, fz = "L1", brl.FLOOR_1_Z
            elif lo_z < brl.FLOOR_3_Z:
                st, fz = "L2", brl.FLOOR_2_Z
            else:
                st, fz = "L3", brl.FLOOR_3_Z

            clear_m = lo_z - fz
            chits = [t.ray_cast((x, y, fz + 1.50), (0.0, 0.0, 1.0), 5.0)[0] for t in ceil_bvhs]
            actual_ceil = min(h.z for h in chits if h is not None)
            uhits = [shell_bvh.ray_cast((x, y, actual_ceil + 0.12), (0.0, 0.0, 1.0), 10.0)[0]]
            for _, tbvh in up_check_bvhs:
                uhits.append(tbvh.ray_cast((x, y, actual_ceil + 0.12), (0.0, 0.0, 1.0), 10.0)[0])
            outer_hit = shell_bvh.ray_cast((x, y, 25.0), (0.0, 0.0, -1.0), 30.0)[0]
            outer_z = float(outer_hit.z) if outer_hit is not None else 99.0
            valid_u = [h.z for h in uhits if h is not None]
            cavity_top = min(valid_u) if valid_u else outer_z
            margin = min(cavity_top, outer_z) - hi_z

            pendant_reports.append({
                "idx": idx, "storey": st, "pos_xy": [round(x, 2), round(y, 2)],
                "scale": round(sc, 3), "clear_m": round(clear_m, 3),
                "cavity_margin_m": round(margin, 3),
                "ok": (clear_m >= 2.345) and (margin >= 0.04) and (hi_z >= actual_ceil - 0.05),
            })

    passed = (
        all(v["min_m"] >= 2.75 for v in ceilings.values())
        and stair_12_riser <= 0.19
        and stair_23_riser <= 0.19
        and 1.00 <= l2_bal_h <= 1.08
        and 1.00 <= l3_bal_h <= 1.08
        and 0.88 <= ki_l1_h <= 0.94
        and 0.88 <= ki_l2_h <= 0.94
        and skirt_min_z <= -1.79
        and len(door_summary) >= 3
        and all(d["glb_exists"] and d["sha_ok"] and 2.15 <= d["height_m"] <= 2.45 for d in door_summary)
        and not undersized_primary
        and all(pr["ok"] for pr in pendant_reports)
    )
    return {
        "passed": passed,
        "ceilings": ceilings,
        "stair_12_riser_m": round(stair_12_riser, 4),
        "stair_23_riser_m": round(stair_23_riser, 4),
        "balustrade_heights_m": {"L2": l2_bal_h, "L3": l3_bal_h},
        "kitchen_island_heights_m": {"L1": ki_l1_h, "L2": ki_l2_h},
        "skirt_min_z": skirt_min_z,
        "doors": door_summary,
        "primary_furniture_min_scale": primary_min_scale,
        "undersized_primary_furniture": undersized_primary,
        "pendants": pendant_reports,
    }


# ---------------------------------------------------------------------------
# Cycles BEFORE / AFTER Contact-Sheet Proof Renderer (GPU-locked OPTIX!)
# ---------------------------------------------------------------------------
def configure_cycles_gpu(scene, width=960, height=540, samples=48):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = (dev.type == "OPTIX")
        scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
    except Exception:
        scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 7
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.sample_clamp_indirect = 7.0
    scene.cycles.adaptive_threshold = 0.02
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_nishita_sky_and_ground(scene):
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=140.0)
    gm = bpy.data.meshes.new("_ProofGround")
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new("_ProofGround", gm)
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_ProofLawn")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.0
    noise.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.05, 0.09, 0.03, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.14, 0.21, 0.07, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.94
    ground.data.materials.append(gmat)

    world = bpy.data.worlds.new("_ProofSky")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_size = math.radians(1.6)
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
    return sky, bg


def aim_camera(cam, pos, target, lens_mm):
    cam.location = Vector(pos)
    direction = Vector(target) - Vector(pos)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens_mm
    cam.data.clip_start = 0.08
    cam.data.clip_end = 500.0


def load_png_rgba(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    arr = np.flipud(buf.reshape(h, w, 4))
    return np.rint(np.clip(arr, 0.0, 1.0) * 255.0).astype(np.uint8)


def render_before_after_proof(arch_dir: Path, proof_out: Path, legacy_glb: Path, width=960, height=540, samples=48):
    frames_dir = arch_dir / "_proof_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    eye1 = round(brl.FLOOR_1_Z + 1.68, 3)
    eye2 = round(brl.FLOOR_2_Z + 1.68, 3)
    eye3 = round(brl.FLOOR_3_Z + 1.68, 3)

    # 8-tile 4x2 contact sheet:
    # Row 0: [BEFORE Hero 3/4, AFTER Hero 3/4, AFTER Dusk Front, AFTER Rear 3/4]
    # Row 1: [AFTER Terrace & Planters, AFTER L1 Lobby Eye-Level, AFTER L1 Apt #1 Eye-Level, AFTER L3 Penthouse Eye-Level]
    hero_cam = ((-15.8, -35.2, 8.2), (0.0, -0.4, 5.5), 38, 25.0, 144.0, -1.55)
    after_views = [
        ("02_after_hero_3q",       *hero_cam),
        ("03_after_dusk_front",    (-3.2, -37.2, 6.8), (0.0, -0.4, 5.5), 38, 1.0, 228.0, 0.35),
        ("04_after_rear_3q",       (18.0, 33.5, 8.4), (0.5,  0.5, 5.5), 38, 26.0, 28.0, -1.50),
        ("05_after_terrace",       (-14.2, -16.8, 7.6), (-5.8, -6.2, 5.1), 34, 24.0, 142.0, -1.40),
        ("06_after_lobby_eye",     (1.8, -3.2, eye1), (-0.8, 1.8, eye1 - 0.15), 22, 24.0, 148.0, -0.35),
        ("07_after_apt1_eye",      (5.2, -1.6, eye1), (8.2, 3.5, eye1 - 0.18), 22, 24.0, 148.0, -0.35),
        ("08_after_penthouse_eye", (2.6, -1.8, eye3), (6.8, 2.8, eye3 - 0.15), 22, 24.0, 148.0, -0.35),
    ]

    with brl.gpu_lock(brl.GPU_LOCK_PATH, owner="c2a-ribbon-low"):
        # --- Pass 1: BEFORE (Legacy delivery-04/models/ribbon_low/master.glb) ---
        hst.clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
        scene = bpy.context.scene
        configure_cycles_gpu(scene, width=width, height=height, samples=max(32, samples - 16))
        sky, bg = setup_nishita_sky_and_ground(scene)
        cam_data = bpy.data.cameras.new("_BeforeCam")
        cam = bpy.data.objects.new("_BeforeCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        pos, tgt, lens, elev, srot, exp = hero_cam
        aim_camera(cam, pos, tgt, lens)
        sky.sun_elevation = math.radians(elev)
        sky.sun_rotation = math.radians(srot)
        scene.view_settings.exposure = exp
        p_before = frames_dir / "01_before_hero_3q.png"
        scene.render.filepath = str(p_before)
        bpy.ops.render.render(write_still=True)

        # --- Pass 2: AFTER (Furnished maison.blend + interactive doors closed + physical shaders + interior lights) ---
        bpy.ops.wm.open_mainfile(filepath=str(arch_dir / "maison.blend"))
        meta = json.loads((arch_dir / "source.json").read_text(encoding="utf8"))

        # Import interactive door leaves in closed state so hero/interior views show real doors in place!
        if meta.get("doors") and Path(meta["doors"]).is_file():
            ddoc = json.loads(Path(meta["doors"]).read_text(encoding="utf8"))
            for d in ddoc.get("doors", []):
                before_o = set(bpy.context.scene.objects)
                bpy.ops.import_scene.gltf(filepath=str(d["glb"]))
                piv = Vector(d["pivot"])
                yaw = math.radians(float(d["closed_yaw_deg"]))
                M = Matrix.Translation(piv) @ Matrix.Rotation(yaw, 4, "Z")
                for o in bpy.context.scene.objects:
                    if o not in before_o and o.type == "MESH":
                        o.matrix_world = M @ o.matrix_world

        # Setup monocrystalline PV cell shader & thin-pane Fresnel architectural glass (zero backface TIR!)
        solar = bpy.data.materials.get("solar")
        if solar and solar.node_tree:
            nt = solar.node_tree
            bs = nt.nodes.get("Principled BSDF")
            if bs and not any(n.type == "TEX_IMAGE" for n in nt.nodes):
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.image = rf.pv_cells()
                nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
                bs.inputs["Metallic"].default_value = 0.35
                bs.inputs["Roughness"].default_value = 0.20

        for m in bpy.data.materials:
            if m.get("city_material") == "arch_glass" and m.node_tree:
                nt = m.node_tree
                bs = nt.nodes.get("Principled BSDF")
                if bs:
                    bs.inputs["Base Color"].default_value = (0.86, 0.95, 0.96, 1.0)
                    bs.inputs["Alpha"].default_value = 1.0
                    bs.inputs["Metallic"].default_value = 0.0
                    if "Transmission Weight" in bs.inputs:
                        bs.inputs["Transmission Weight"].default_value = 0.0
                    bs.inputs["Roughness"].default_value = 0.03
                    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
                    transp.inputs[0].default_value = (0.91, 0.965, 0.972, 1.0)
                    lw = nt.nodes.new("ShaderNodeLayerWeight")
                    lw.inputs["Blend"].default_value = 0.20
                    mr = nt.nodes.new("ShaderNodeMapRange")
                    mr.inputs["To Min"].default_value = 0.05
                    mr.inputs["To Max"].default_value = 0.42
                    nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
                    mix = nt.nodes.new("ShaderNodeMixShader")
                    nt.links.new(mr.outputs["Result"], mix.inputs[0])
                    nt.links.new(transp.outputs[0], mix.inputs[1])
                    nt.links.new(bs.outputs[0], mix.inputs[2])
                    nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

        scene = bpy.context.scene
        configure_cycles_gpu(scene, width=width, height=height, samples=samples)
        sky, bg = setup_nishita_sky_and_ground(scene)

        # Warm photometric 3-storey interior lights
        for title, lpos, watts, rad in [
            ("P_L1_W", (-7.40, -3.50, brl.CEIL_1_Z - 0.38), 380, 0.75),
            ("P_L1_C", ( 0.65, -0.60, brl.CEIL_1_Z - 0.36), 410, 0.80),
            ("P_L1_E1", (7.60,  0.20, brl.CEIL_1_Z - 0.38), 380, 0.75),
            ("P_L1_E2", (7.40,  4.80, brl.CEIL_1_Z - 0.40), 340, 0.70),
            ("P_L2_W", (-7.20, -3.40, brl.CEIL_2_Z - 0.38), 390, 0.75),
            ("P_L2_C", ( 0.70, -0.45, brl.CEIL_2_Z - 0.36), 340, 0.70),
            ("P_L2_E", ( 7.40,  1.20, brl.CEIL_2_Z - 0.38), 390, 0.75),
            ("P_L3_W", (-7.10, -3.35, brl.CEIL_3_Z - 0.38), 380, 0.75),
            ("P_L3_E", (brl.CROWN_B_C[0], brl.CROWN_B_C[1], brl.WING_B_CLERESTORY_TOP_Z - 0.45), 440, 0.85),
        ]:
            ld = bpy.data.lights.new(title, "POINT")
            ld.energy = watts
            ld.shadow_soft_size = rad
            ld.color = (1.0, 0.70, 0.38)
            lo = bpy.data.objects.new(title, ld)
            scene.collection.objects.link(lo)
            lo.location = lpos
            lo.visible_glossy = False
            lo.visible_transmission = False

        cam_data = bpy.data.cameras.new("_AfterCam")
        cam = bpy.data.objects.new("_AfterCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        rendered_paths = [p_before]
        for vname, vpos, vtgt, vlens, velev, vrot, vexp in after_views:
            aim_camera(cam, vpos, vtgt, vlens)
            sky.sun_elevation = math.radians(velev)
            sky.sun_rotation = math.radians(vrot)
            scene.view_settings.exposure = vexp
            vp = frames_dir / f"{vname}.png"
            scene.render.filepath = str(vp)
            bpy.ops.render.render(write_still=True)
            rendered_paths.append(vp)

    # Assemble clean 4x2 contact sheet (with subtle dark divider borders)
    pad = 8
    sheet_w = 4 * width + 5 * pad
    sheet_h = 2 * height + 3 * pad
    sheet = np.full((sheet_h, sheet_w, 4), 255, dtype=np.uint8)
    sheet[:, :, :3] = 18
    for idx, fp in enumerate(rendered_paths):
        r, c = divmod(idx, 4)
        tile = load_png_rgba(fp)
        y0 = pad + r * (height + pad)
        x0 = pad + c * (width + pad)
        sheet[y0:y0 + height, x0:x0 + width] = tile

    proof_out.parent.mkdir(parents=True, exist_ok=True)
    hst.write_png(proof_out, sheet)
    print(f"WROTE PROOF CONTACT SHEET -> {proof_out} ({sheet_w}x{sheet_h})", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, required=True)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--render-proof", type=Path, default=None)
    p.add_argument("--legacy-glb", type=Path, default=LEGACY_GLB_DEFAULT)
    p.add_argument("--proof-samples", type=int, default=48)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])

    blend = a.arch / "maison.blend"
    if not blend.exists():
        blend = a.arch / "master.blend"
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    meta = json.loads((a.arch / "source.json").read_text(encoding="utf8"))

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    arch_objs = [o for o in meshes if not o.name.startswith("prop_")]
    prop_objs = [o for o in meshes if o.name.startswith("prop_")]

    shell = bpy.data.objects["Tripo_Carved_Shell"]
    pv_cells = bpy.data.objects["solar_pv_arrays"]

    total_arch_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_arch_tris += len(o.data.loop_triangles)

    pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in arch_objs])
    lo, hi = pts.min(0), pts.max(0)
    width_m = float(hi[0] - lo[0])
    depth_m = float(hi[1] - lo[1])
    height_above_0 = float(hi[2])
    drift_pct = [
        round(100.0 * (width_m - 29.384) / 29.384, 2),
        round(100.0 * (depth_m - 22.746) / 22.746, 2),
        round(100.0 * (height_above_0 - 11.401) / 11.401, 2),
    ]

    pv_rep = check_shell_and_pv(shell, pv_cells, meta)
    prop_rep = check_props(arch_objs, prop_objs) if prop_objs else None
    walk_rep = check_walkability(a.arch)
    scale_rep = check_human_scale(a.arch, prop_objs)

    bake_objs = [
        o for o in arch_objs
        if o.data.uv_layers.get("UVLightmap")
        and not any(m and m.get("city_material") in ("arch_glass", "arch_water") for m in o.data.materials)
    ]
    uv_conflicts = receivers(bake_objs, 1024)[3]

    passed = (
        total_arch_tris <= 59000
        and abs(drift_pct[0]) <= 6.0
        and abs(drift_pct[1]) <= 6.0
        and 11.30 <= height_above_0 <= 11.85
        and pv_rep["shell_non_manifold_edges"] == 0
        and pv_rep["shell_boundary_edges"] == 0
        and pv_rep["pv_lod0_shell_overlaps"] == 0
        and pv_rep["pv_5lod_min_clearance_mm"] >= 10.0
        and uv_conflicts == 0
        and (prop_rep is None or (len(prop_rep["shell_clips"]) == 0 and len(prop_rep["glass_clips"]) == 0 and len(prop_rep["floor_floaters"]) == 0))
        and (walk_rep is None or (walk_rep["min_wall_clearance_m"] >= 0.30 and walk_rep["missing_floor_pts"] == 0 and all(walk_rep["barriers_blocked"].values())))
        and scale_rep["passed"]
    )

    report = {
        "id": "ribbon_low",
        "passed": passed,
        "arch_triangles": total_arch_tris,
        "size_m": [round(width_m, 3), round(depth_m, 3), round(height_above_0, 3)],
        "drift_vs_legacy_pct": drift_pct,
        "bounds_z_up": [np.round(lo, 3).tolist(), np.round(hi, 3).tolist()],
        "uv1_overlapping_texels": uv_conflicts,
        "shell_and_pv": pv_rep,
        "props": prop_rep,
        "walkability": walk_rep,
        "human_scale": scale_rep,
    }
    print(json.dumps(report, indent=2), flush=True)
    if a.out:
        a.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")

    if a.render_proof:
        render_before_after_proof(a.arch, a.render_proof, a.legacy_glb, samples=a.proof_samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
