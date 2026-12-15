"""Comprehensive automated contract, 5-LOD `check_batch_lods.check_field` PV audit,
1:1 human-scale, prop-contact, 4-door walkability verifier, optional real `cook.py`
dry-run check, and Cycles OPTIX `review.png` renderer for `ribbon_apartments` (Lot C2b).

Usage (in Blender 5.2):
  blender -b -t 6 --factory-startup --python-exit-code 1 -P tools/city/check_ribbon_apartments.py -- ^
      --arch G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_apartments ^
      [--out audit.json] [--render-review] [--review-samples 48] [--cook-dry-run]
"""
import argparse
import hashlib
import json
import math
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import build_ribbon_apartments as bra
import check_batch_lods as cbl
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts
from furnished_contacts import receivers

BLENDER_EXE = Path(r"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")
ATLAS_CACHE_DEFAULT = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/cache")
ATLAS_CACHE_FALLBACK = Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/cache")

ALLOWED_SCANS = {
    "",
    "white_plaster_02",
    "fine_grained_wood",
    "oak_veneer_01",
    "plank_flooring_04",
    "metal_plate_02",
    "rustic_stone_wall_02",
    "sandstone_blocks_08",
    "smooth_concrete_floor",
    "stone_tile_wall",
    "rough_linen",
}

PRIMARY_FURNITURE_PROPS = {
    "custom_curved_sofa",
    "custom_dining_table",
    "custom_dining_chair",
    "custom_platform_bed",
    "modern_arm_chair_01",
    "mid_century_lounge_chair",
    "coffee_table_round_01",
    "modern_coffee_table_01",
    "wooden_display_shelves_01",
    "steel_frame_shelves_03",
    "modern_wooden_cabinet",
    "side_table_01",
    "outdoor_bistro_set",
    "custom_terrace_set",
    "custom_solarpunk_bicycle",
}

TABLE_PROPS = {
    "custom_dining_table",
    "coffee_table_round_01",
    "modern_coffee_table_01",
    "custom_terrace_set",
    "outdoor_bistro_set",
    "side_table_01",
}

RECIPE_LOD_RATIOS = [1.0, 0.60, 0.30, 0.12, 0.045]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def mesh_tris_world(obj) -> np.ndarray:
    m = obj.data
    m.calc_loop_triangles()
    M = np.asarray(obj.matrix_world)
    v = np.empty((len(m.vertices), 3), dtype="f4")
    m.vertices.foreach_get("co", v.ravel())
    v = v @ M[:3, :3].T + M[:3, 3]
    f = np.empty((len(m.loop_triangles), 3), dtype="i4")
    m.loop_triangles.foreach_get("vertices", f.ravel())
    return v[f]


def world_bvh(obj) -> BVHTree:
    t = mesh_tris_world(obj)
    verts = t.reshape(-1, 3).tolist()
    faces = np.arange(len(verts)).reshape(-1, 3).tolist()
    return BVHTree.FromPolygons(verts, faces, all_triangles=True)


# ---------------------------------------------------------------------------
# 1. Shell, SOLE `ceramic` User, Glazing Planarity & 5-LOD `check_batch_lods.check_field`
# ---------------------------------------------------------------------------
def check_shell_and_pv_5_lods(arch_objs, roof_caps, pv_cells, meta):
    deps = bpy.context.evaluated_depsgraph_get()
    roof_bvh = BVHTree.FromObject(roof_caps, deps)

    bm = bmesh.new()
    bm.from_mesh(roof_caps.data)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()

    ceramic_users = [
        o.name for o in arch_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    sole_ceramic_ok = (ceramic_users == [roof_caps.name])

    pv_bvh = BVHTree.FromObject(pv_cells, deps)
    pv_overlap = len(pv_bvh.overlap(roof_bvh))

    # Planar glazing check (`architectural_glass` + `balustrade_glass`)
    max_warp_mm = 0.0
    glass_quads = 0
    for gnm in ("architectural_glass", "balustrade_glass"):
        go = bpy.data.objects.get(gnm)
        if not go:
            continue
        mesh = go.data
        for poly in mesh.polygons:
            if len(poly.vertices) == 4:
                glass_quads += 1
                pts = [mesh.vertices[vi].co for vi in poly.vertices]
                n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                if n.length > 1e-8:
                    n.normalize()
                    max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)

    # Run `check_batch_lods.check_field` across ALL 5 LODs (0..4) for EVERY PV field!
    laminate = meta["roof_laminate"]
    fields = laminate["fields"]
    lod_reports = []
    pv_errors = []

    for level, ratio in enumerate(RECIPE_LOD_RATIOS):
        if level == 0:
            s_tris = mesh_tris_world(roof_caps).astype("f8")
        else:
            dup = roof_caps.copy()
            dup.data = roof_caps.data.copy()
            bpy.context.collection.objects.link(dup)
            bpy.context.view_layer.objects.active = dup
            wmod = dup.modifiers.new("W", "WELD")
            wmod.merge_threshold = 1e-6
            bpy.ops.object.modifier_apply(modifier=wmod.name)
            dec = dup.modifiers.new("Dec", "DECIMATE")
            dec.ratio = ratio
            dec.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=dec.name)
            s_tris = mesh_tris_world(dup).astype("f8")
            bpy.data.objects.remove(dup, do_unlink=True)

        raw_lod = s_tris.reshape(-1, 3)
        roof_up = surface_contacts.upward_triangles(raw_lod)
        tree = roof_laminate.roof_surface(raw_lod)

        for fi, field in enumerate(fields):
            fname = field.get("name") or f"field_{fi}"
            panel_v, glass_idx, rim_idx, construct_rep = roof_laminate.construct(field, level, tree, roof_up)
            p_tris = panel_v[glass_idx].astype("f8")
            f_tris = panel_v[rim_idx].astype("f8")
            cbl_rep = cbl.check_field(p_tris, f_tris, s_tris, field)

            skirt_mm = cbl_rep.get("sampled_skirt_z_mm")
            min_dz_mm = cbl_rep.get("min_roof_clearance_z_mm")
            field_ok = (
                bool(cbl_rep["passed"])
                and cbl_rep["exposed_skirt"] is False
                and (skirt_mm is not None and skirt_mm < 0.0)
                and cbl_rep["roof_crossings"] == 0
                and cbl_rep["frame_crossings"] == 0
                and cbl_rep["frame_self_crossings"] == 0
                and cbl_rep["unmatched_edges"] == 0
                and (min_dz_mm is not None and min_dz_mm >= 13.0)
            )
            row = dict(
                lod=level,
                ratio=ratio,
                field=fname,
                passed=field_ok,
                exposed_skirt=cbl_rep["exposed_skirt"],
                sampled_skirt_z_mm=skirt_mm,
                min_roof_clearance_z_mm=min_dz_mm,
                roof_crossings=cbl_rep["roof_crossings"],
                frame_crossings=cbl_rep["frame_crossings"],
                unmatched_edges=cbl_rep["unmatched_edges"],
                correction_mm=round(construct_rep["correction_m"] * 1000.0, 2),
            )
            lod_reports.append(row)
            print(
                f"  PV LOD{level} [{fname:14s}]: pass={field_ok} clr={min_dz_mm}mm "
                f"skirt={skirt_mm}mm exposed={cbl_rep['exposed_skirt']} "
                f"cuts={cbl_rep['roof_crossings']} unmatched={cbl_rep['unmatched_edges']}",
                flush=True,
            )
            if not field_ok:
                pv_errors.append(row)

    passed = (
        non_manifold == 0
        and boundary == 0
        and sole_ceramic_ok
        and pv_overlap == 0
        and glass_quads > 0
        and max_warp_mm < 0.5
        and len(fields) == 3
        and len(pv_errors) == 0
    )
    return {
        "passed": passed,
        "sole_ceramic_users": ceramic_users,
        "sole_ceramic_ok": sole_ceramic_ok,
        "roof_non_manifold_edges": non_manifold,
        "roof_boundary_edges": boundary,
        "glazing_quads": glass_quads,
        "glazing_max_warp_mm": round(max_warp_mm, 4),
        "pv_fields": len(fields),
        "pv_lod0_roof_overlaps": pv_overlap,
        "pv_5lod_errors": pv_errors,
        "pv_5lod_min_clearance_mm": min(r["min_roof_clearance_z_mm"] for r in lod_reports),
        "pv_5lod_max_skirt_z_mm": max(r["sampled_skirt_z_mm"] for r in lod_reports),
        "pv_5lod_lod4_skirts_mm": [r["sampled_skirt_z_mm"] for r in lod_reports if r["lod"] == 4],
        "pv_5lod_reports": lod_reports,
    }


# ---------------------------------------------------------------------------
# 2. Prop Contacts, Primary Furniture Scale >= 0.95 & Ceiling Lamp Clearance
# ---------------------------------------------------------------------------
def check_props_and_scale(arch_dir: Path, arch_objs, prop_objs, meta):
    ivory_bvh = world_bvh(bpy.data.objects["ribbon_ivory_shell"])
    roof_bvh = world_bvh(bpy.data.objects["ribbon_roof_caps"])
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

    ceil_bvhs = [ivory_bvh]
    for nm in ("ceiling_oak_medallions", "ceiling_led_halos"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_bvhs.append(world_bvh(o))
    up_bvhs = [ivory_bvh, roof_bvh]
    for nm in ("interior_l2_floor", "interior_l3_floor", "interior_l4_floor", "solar_pv_arrays"):
        o = bpy.data.objects.get(nm)
        if o:
            up_bvhs.append(world_bvh(o))

    props_doc = json.loads((arch_dir / "props.json").read_text(encoding="utf8"))
    placements = props_doc["placements"]
    by_idx = {}
    for o in prop_objs:
        idx = int(o.name.split("_")[1])
        by_idx.setdefault(idx, []).append(o)

    shell_clips, glass_clips, floaters = [], [], []
    undersized_primary = []
    primary_min_scale = None
    pendant_reports = []

    for idx, item in enumerate(placements):
        pid = item["prop"]
        sc = float(item["scale"])
        objs = by_idx[idx]
        if pid in PRIMARY_FURNITURE_PROPS:
            primary_min_scale = sc if primary_min_scale is None else min(primary_min_scale, sc)
            if sc < 0.95 - 1e-6:
                undersized_primary.append({"idx": idx, "prop": pid, "scale": sc})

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
                    ov_sh = obvh.overlap(ivory_bvh)
                    if len(ov_sh) > 8 and not (
                        abs(lo[2] - bra.DECK_2_Z) < 0.045
                        or abs(lo[2] - bra.DECK_3_Z) < 0.045
                        or abs(lo[2] - bra.DECK_4_Z) < 0.045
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

        if is_pendant:
            x, y = float(item["pos"][0]), float(item["pos"][1])
            lo_z, hi_z = float(lo[2]), float(hi[2])
            if lo_z < bra.FLOOR_2_Z:
                st, fz = "1F", bra.FLOOR_1_Z
            elif lo_z < bra.FLOOR_3_Z:
                st, fz = "2F", bra.FLOOR_2_Z
            elif lo_z < bra.FLOOR_4_Z:
                st, fz = "3F", bra.FLOOR_3_Z
            else:
                st, fz = "4F", bra.FLOOR_4_Z

            clear_m = lo_z - fz
            chits = [t.ray_cast((x, y, fz + 1.50), (0.0, 0.0, 1.0), 5.0)[0] for t in ceil_bvhs]
            actual_ceil = min(h.z for h in chits if h is not None)
            uhits = [t.ray_cast((x, y, actual_ceil + 0.12), (0.0, 0.0, 1.0), 10.0)[0] for t in up_bvhs]
            valid_u = [h.z for h in uhits if h is not None]
            cavity_top = min(valid_u) if valid_u else 99.0
            top_margin = cavity_top - hi_z
            ok = (clear_m >= 2.25) and (top_margin >= 0.08) and (hi_z >= actual_ceil - 0.05)
            pendant_reports.append({
                "idx": idx, "storey": st, "pos_xy": [round(x, 2), round(y, 2)],
                "scale": round(sc, 3), "clear_m": round(clear_m, 3),
                "top_margin_m": round(top_margin, 3), "ok": ok,
            })

    count_ok = 130 <= len(placements) <= 185
    passed = (
        count_ok
        and len(shell_clips) == 0
        and len(glass_clips) == 0
        and len(floaters) == 0
        and len(undersized_primary) == 0
        and all(pr["ok"] for pr in pendant_reports)
    )
    return {
        "passed": passed,
        "prop_instances": len(placements),
        "primary_min_scale": primary_min_scale,
        "undersized_primary": undersized_primary,
        "shell_clips": shell_clips,
        "glass_clips": glass_clips,
        "floor_floaters": floaters,
        "pendants": pendant_reports,
    }


# ---------------------------------------------------------------------------
# 3. Exact Bidirectional Walkability, Barriers, `walk_spec.json` & 4 Doors Audit
# ---------------------------------------------------------------------------
def tri_height_at(tris, x, y, ceiling):
    best = -1e12
    for t in tris:
        a, b, c = t[0], t[1], t[2]
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-10:
            continue
        u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
        v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
        if u >= -1e-4 and v >= -1e-4 and u + v <= 1.0001:
            z = u * a[2] + v * b[2] + (1.0 - u - v) * c[2]
            if z <= ceiling and z > best:
                best = z
    return best if best > -1e11 else None


def seg_dist2(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    l2 = vx * vx + vy * vy
    t = min(1.0, max(0.0, (wx * vx + wy * vy) / l2)) if l2 > 1e-12 else 0.0
    cx, cy = ax + t * vx - px, ay + t * vy - py
    return cx * cx + cy * cy


def clip_poly_z(poly, z_lim, above):
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ka = (a[2] >= z_lim) if above else (a[2] <= z_lim)
        kb = (b[2] >= z_lim) if above else (b[2] <= z_lim)
        if ka:
            out.append(a)
        if ka != kb:
            t = (z_lim - a[2]) / (b[2] - a[2])
            out.append([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, z_lim])
    return out


def point_in_or_dist2_poly(px, py, poly):
    if len(poly) < 3:
        return 1e12
    best = 1e12
    for i in range(2, len(poly)):
        a, b, c = poly[0], poly[i - 1], poly[i]
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) > 1e-10:
            u = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / d
            v = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / d
            if u >= 0 and v >= 0 and u + v <= 1:
                return 0.0
        best = min(
            best,
            seg_dist2(px, py, a[0], a[1], b[0], b[1]),
            seg_dist2(px, py, b[0], b[1], c[0], c[1]),
            seg_dist2(px, py, c[0], c[1], a[0], a[1]),
        )
    return best


def wall_blocked(wall_tris, px, py, z, r=0.28):
    z0, z1 = z + 0.35, z + 1.68
    r2 = r * r
    for t in wall_tris:
        if max(t[0][2], t[1][2], t[2][2]) < z0 or min(t[0][2], t[1][2], t[2][2]) > z1:
            continue
        if (px + r < min(t[0][0], t[1][0], t[2][0]) or px - r > max(t[0][0], t[1][0], t[2][0]) or
                py + r < min(t[0][1], t[1][1], t[2][1]) or py - r > max(t[0][1], t[1][1], t[2][1])):
            continue
        poly = clip_poly_z(clip_poly_z(list(t), z0, True), z1, False)
        if point_in_or_dist2_poly(px, py, poly) < r2:
            return True, t
    return False, None


def check_walk_and_doors(arch_dir: Path):
    col = json.loads((arch_dir / "collision.json").read_text(encoding="utf8"))
    spec = json.loads((arch_dir / "walk_spec.json").read_text(encoding="utf8"))
    doors = json.loads((arch_dir / "doors.json").read_text(encoding="utf8"))["doors"]
    walk_tris = col["walk_triangles"]
    wall_tris = col["wall_triangles"]

    instances_omitted = ("instances" not in spec)
    prepend_all_true = all(rt.get("prepend_access") is True for rt in spec["routes"])

    # Vectorized exact City::BuildingSurface + 120 Hz Walker::Advance air_frames check!
    wt_arr = np.asarray(walk_tris, dtype=np.float64)
    wt_a, wt_b, wt_c = wt_arr[:, 0], wt_arr[:, 1], wt_arr[:, 2]
    wt_det = (wt_b[:, 1] - wt_c[:, 1]) * (wt_a[:, 0] - wt_c[:, 0]) + (wt_c[:, 0] - wt_b[:, 0]) * (wt_a[:, 1] - wt_c[:, 1])
    wt_valid = np.abs(wt_det) >= 1e-10
    wt_a, wt_b, wt_c, wt_det = wt_a[wt_valid], wt_b[wt_valid], wt_c[wt_valid], wt_det[wt_valid]

    def bldg_surface_exact(lx: float, ly: float, ceiling: float):
        u = ((wt_b[:, 1] - wt_c[:, 1]) * (lx - wt_c[:, 0]) + (wt_c[:, 0] - wt_b[:, 0]) * (ly - wt_c[:, 1])) / wt_det
        v = ((wt_c[:, 1] - wt_a[:, 1]) * (lx - wt_c[:, 0]) + (wt_a[:, 0] - wt_c[:, 0]) * (ly - wt_c[:, 1])) / wt_det
        m = (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1.0001)
        if not m.any():
            return False, 0.0
        zs = u[m] * wt_a[m, 2] + v[m] * wt_b[m, 2] + (1.0 - u[m] - v[m]) * wt_c[m, 2]
        ok_z = zs <= ceiling
        if not ok_z.any():
            return False, 0.0
        return True, float(zs[ok_z].max())

    def sim_walker_air_frames(seq):
        px, py, pz = seq[0]
        vx = vy = vertical = 0.0
        grounded = True
        air = 0
        target = 1
        frames = 0
        while target < len(seq):
            gx, gy, _ = seq[target]
            dx, dy = gx - px, gy - py
            dist = math.hypot(dx, dy)
            if dist < 0.10:
                target += 1
                frames = 0
                continue
            frames += 1
            if frames > 240:
                break
            mx, my = dx / dist, dy / dist
            for _ in range(2):
                step = 1.0 / 120.0
                on_deck, h = bldg_surface_exact(px, py, pz + 0.30)
                if not on_deck:
                    h = 0.0
                if pz < h:
                    pz, vertical, grounded = h, 0.0, True
                resp = 1.0 - math.exp(-step / (0.1 if grounded else 0.6))
                vx += (mx * 1.5 - vx) * resp
                vy += (my * 1.5 - vy) * resp
                old_x, old_y = px, py
                nx, ny = px + vx * step, py + vy * step
                od_n, hn = bldg_surface_exact(nx, ny, pz + 0.30)
                if not od_n:
                    hn = 0.0
                ok_edge = True
                for rx, ry in ((0.25, 0.0), (-0.25, 0.0), (0.0, 0.25), (0.0, -0.25)):
                    od_e, he = bldg_surface_exact(nx + rx, ny + ry, pz + 0.30)
                    if not od_e:
                        he = 0.0
                    if he > max(pz, hn) + 0.30:
                        ok_edge = False
                        break
                if ok_edge:
                    px, py = nx, ny
                else:
                    vx = vy = 0.0
                on_deck, h = bldg_surface_exact(px, py, pz + 0.30)
                if not on_deck:
                    h = 0.0
                travel = math.hypot(px - old_x, py - old_y)
                thresh = 0.30 if on_deck else (0.04 + 1.2 * travel)
                if grounded and h >= pz - thresh:
                    pz, vertical = h, 0.0
                else:
                    grounded = False
                    vertical -= 9.81 * step
                    pz += vertical * step
                    if pz <= h and vertical <= 0.0:
                        pz, vertical, grounded = h, 0.0, True
            if not grounded:
                air += 1
        return air

    route_reports = []
    max_step_overall = 0.0
    all_routes_ok = True
    for route in spec["routes"]:
        pts = route["points"]
        for direction in ("up", "down"):
            seq = pts if direction == "up" else list(reversed(pts))
            z_cur = seq[0][2]
            max_step = 0.0
            hits = []
            missing = []
            for idx in range(len(seq) - 1):
                p0, p1 = seq[idx], seq[idx + 1]
                dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                steps = max(1, int(math.ceil(dist / 0.02)))
                for s in range(1, steps + 1):
                    f = s / steps
                    x = p0[0] + (p1[0] - p0[0]) * f
                    y = p0[1] + (p1[1] - p0[1]) * f
                    ok_s, z_surf = bldg_surface_exact(x, y, z_cur + 0.30)
                    if not ok_s:
                        missing.append((idx, round(x, 2), round(y, 2), round(z_cur, 2)))
                        continue
                    max_step = max(max_step, abs(z_surf - z_cur))
                    z_cur = z_surf
                    blk, _ = wall_blocked(wall_tris, x, y, z_cur, r=0.28)
                    if blk:
                        hits.append((idx, round(x, 2), round(y, 2), round(z_cur, 2)))
            air_frames = sim_walker_air_frames(seq)
            max_step_overall = max(max_step_overall, max_step)
            ok = (not missing) and (not hits) and (air_frames == 0) and (max_step <= 0.165) and (pts[0][2] <= 0.160)
            if not ok:
                all_routes_ok = False
            route_reports.append({
                "route": route["name"], "dir": direction, "pts": len(seq),
                "end_z": round(z_cur, 3), "max_step_m": round(max_step, 4),
                "air_frames": air_frames,
                "missing": missing[:3], "wall_hits": hits[:3], "passed": ok,
            })
            print(
                f"  WALK [{route['name']} {direction:4s}]: end_z={z_cur:.3f} "
                f"max_step={max_step:.4f}m air={air_frames} missing={len(missing)} hits={len(hits)} {'PASS' if ok else 'FAIL'}",
                flush=True,
            )

    barriers_ok = {}
    for b in spec["barriers"]:
        p0, p1 = b["from"], b["to"]
        blocked = any(
            wall_blocked(wall_tris, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                         p0[1] + (p1[1] - p0[1]) * s / 20.0, p0[2], r=0.28)[0]
            for s in range(1, 21)
        )
        barriers_ok[b["name"]] = blocked

    door_reports = []
    for dc in spec["door_checks"]:
        d = next(x for x in doors if x["id"] == dc["name"])
        glb = Path(d["glb"])
        sha_ok = glb.is_file() and sha256_file(glb) == d["glb_sha256"]
        p0, p1 = dc["from"], dc["to"]
        open_hits = sum(
            1 for s in range(1, 21)
            if wall_blocked(wall_tris, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                            p0[1] + (p1[1] - p0[1]) * s / 20.0,
                            p0[2] + (p1[2] - p0[2]) * s / 20.0, r=0.28)[0]
        )
        ba, bb = d["barrier"]
        z0, z1 = d["z_range"]
        bt = [
            [[ba[0], ba[1], z0], [bb[0], bb[1], z0], [bb[0], bb[1], z1]],
            [[ba[0], ba[1], z0], [bb[0], bb[1], z1], [ba[0], ba[1], z1]],
        ]
        closed_blk = any(
            wall_blocked(bt, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                         p0[1] + (p1[1] - p0[1]) * s / 20.0,
                         p0[2] + (p1[2] - p0[2]) * s / 20.0, r=0.28)[0]
            for s in range(1, 21)
        )
        mx, my = 0.5 * (ba[0] + bb[0]), 0.5 * (ba[1] + bb[1])
        dist = math.hypot(mx - p0[0], my - p0[1])
        h = z1 - z0
        ok = sha_ok and open_hits == 0 and closed_blk and dist <= d["interact_radius"] and (2.15 <= h <= 2.45)
        door_reports.append({
            "id": d["id"], "kind": d["kind"], "height_m": round(h, 3),
            "sha_ok": sha_ok, "open_hits": open_hits, "closed_blk": closed_blk,
            "dist_m": round(dist, 2), "passed": ok,
        })

    passed = (
        instances_omitted
        and prepend_all_true
        and all_routes_ok
        and all(barriers_ok.values())
        and len(doors) == 4
        and len(door_reports) == 4
        and all(dr["passed"] for dr in door_reports)
    )
    return {
        "passed": passed,
        "instances_omitted": instances_omitted,
        "prepend_access_all_true": prepend_all_true,
        "max_step_m": round(max_step_overall, 4),
        "routes": route_reports,
        "barriers": barriers_ok,
        "doors": door_reports,
    }


# ---------------------------------------------------------------------------
# 4. Contract, Scans Whitelist, `-Y` Primary Entry & File Hashes Audit
# ---------------------------------------------------------------------------
def check_contract(arch_dir: Path, meta: dict):
    issues = []
    if meta.get("id") != "ribbon_apartments":
        issues.append(f"Wrong id: {meta.get('id')}")
    if meta.get("kind") != "ribbon_habitat" or meta.get("floors") != 4:
        issues.append(f"Wrong kind/floors: {meta.get('kind')} / {meta.get('floors')}")
    if meta.get("tripo_source_sha256") != bra.EXPECTED_TRIPO_SHA:
        issues.append("Tripo draft SHA256 mismatch")
    if meta.get("triangles", 999999) > bra.BUDGET_MAX_TRIS:
        issues.append(f"Triangles {meta.get('triangles')} > {bra.BUDGET_MAX_TRIS}")

    fit = meta.get("fittings") or {}
    entries = fit.get("primary_entries") or []
    if not entries or entries[0][1] >= -4.0:
        issues.append(f"primary_entries must be on -Y front facade: {entries}")
    parts = fit.get("parts") or {}
    for req in ("door", "threshold", "handle"):
        if parts.get(req, 0) < 1:
            issues.append(f"Missing fittings.parts.{req}")
    if "primary_entry" not in (fit.get("assemblies") or {}):
        issues.append("Missing fittings.assemblies.primary_entry")

    # Verify scans strictly belong to approved 10 scans!
    bad_scans = []
    for mname, prof in (meta.get("material_profiles") or {}).items():
        sc = prof.get("scan", "")
        if sc not in ALLOWED_SCANS:
            bad_scans.append((mname, sc))
    if bad_scans:
        issues.append(f"Unapproved scans used: {bad_scans}")

    if sha256_file(arch_dir / "master.glb") != meta.get("master_sha256"):
        issues.append("master.glb SHA256 mismatch")
    for role in ("tripo_source", "props", "collision", "doors", "lightmap"):
        p_str = meta.get(role)
        if not p_str or not Path(p_str).is_file():
            issues.append(f"Missing {role}")
        elif sha256_file(Path(p_str)) != meta.get(role + "_sha256"):
            issues.append(f"{role} SHA256 mismatch")

    fc = meta.get("furnished_contacts")
    if not fc:
        issues.append("Missing furnished_contacts (run furnished_contacts.py!)")
    else:
        if not (arch_dir / "lightmap_furnished.png").is_file():
            issues.append("Missing lightmap_furnished.png")
        if sha256_file(arch_dir / "maison.blend") != fc.get("blend_sha256"):
            issues.append("maison.blend SHA256 mismatch")
        if fc.get("lightmap_seams", {}).get("conflicting_texels", -1) != 0:
            issues.append("Non-zero lightmap_seams conflicting_texels")

    for fname, digest in (meta.get("tools") or {}).items():
        fp = HERE / fname
        if not fp.is_file() or sha256_file(fp) != digest:
            issues.append(f"Stale tool hash for {fname}")

    lo, hi = meta["bounds_z_up"]
    wx, wy, hz = hi[0] - lo[0], hi[1] - lo[1], hi[2]
    if not (39.2 <= wx <= 43.4 and 17.8 <= wy <= 19.7 and 16.5 <= hz <= 17.25 and lo[2] <= -1.79):
        issues.append(f"Bounds out of target: lo={lo}, hi={hi}")

    return {"passed": len(issues) == 0, "issues": issues}


# ---------------------------------------------------------------------------
# 5. Real 5-LOD `materials.py` -> `cook.py` -> `check_batch_lods.py` Dry-Run
# ---------------------------------------------------------------------------
def run_cook_dry_run(arch_dir: Path):
    dry_dir = arch_dir / "_dry_cook"
    if dry_dir.exists():
        shutil.rmtree(dry_dir)
    bank_dir = dry_dir / "bank"
    bank_dir.mkdir(parents=True, exist_ok=True)
    recipe_path = dry_dir / "recipe.json"
    overrides_path = bank_dir / "overrides.json"

    meta = json.loads((arch_dir / "source.json").read_text(encoding="utf8"))
    lo, hi = meta["bounds_z_up"]
    recipe = {
        "lod_ratios": RECIPE_LOD_RATIOS,
        "assets": [{
            "id": "ribbon_apartments",
            "kind": "ribbon_habitat",
            "floors": 4,
            "width": hi[0] - lo[0],
            "depth": hi[1] - lo[1],
            "height": hi[2] - lo[2],
            "generated_source_sha256": meta["master_sha256"],
        }],
    }
    recipe_path.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf8")
    overrides_path.write_text(json.dumps({"ribbon_apartments": str(arch_dir / "master.glb")}, indent=2) + "\n", encoding="utf8")

    print("=== DRY COOK 1/3: materials.py ===", flush=True)
    mat_cmd = [
        "python", str(HERE / "materials.py"),
        "--recipe", str(recipe_path), "--sources", str(arch_dir.parent),
        "--out", str(bank_dir), "--overrides", str(overrides_path),
    ]
    atlas_cache = ATLAS_CACHE_DEFAULT if ATLAS_CACHE_DEFAULT.is_dir() else ATLAS_CACHE_FALLBACK
    if atlas_cache.is_dir():
        mat_cmd.extend(["--atlas-cache", str(atlas_cache)])
    subprocess.run(mat_cmd, check=True)

    print("=== DRY COOK 2/3: cook.py (5 CITYLIB1 LODs + PV refit + 4 doors + props) ===", flush=True)
    subprocess.run(
        [str(BLENDER_EXE), "-b", "-t", "6", "--python-exit-code", "1",
         "-P", str(HERE / "cook.py"), "--",
         "--recipe", str(recipe_path), "--sources", str(arch_dir.parent), "--out", str(bank_dir)],
        check=True,
    )

    print("=== DRY COOK 3/3: check_batch_lods (15/15 FIELDxLOD CITYLIB1 audit) ===", flush=True)
    lib = json.loads((bank_dir / "library.json").read_text(encoding="utf8"))
    m = next(x for x in lib["models"] if x["id"] == "ribbon_apartments")
    lods = [lv["triangles"] for lv in m["levels"]]
    fbs = [lv.get("fallback") for lv in m["levels"] if lv.get("fallback")]
    if len(lods) != 5 or fbs:
        raise ValueError(f"Dry cook LOD/fallback error: lods={lods}, fallbacks={fbs}")

    mats = json.loads((bank_dir / "materials.json").read_text(encoding="utf8"))
    lib_path = bank_dir / "library.bin"
    with lib_path.open("rb") as f:
        tag, ver, _, _, nv, ni = struct.unpack("<8s5I", f.read(28))
        if tag != b"CITYLIB1" or ver != 5:
            raise ValueError("Invalid CITYLIB1 header")
    off = lib_path.stat().st_size - ni * 4 - nv * 48
    verts = np.memmap(lib_path, dtype="<f4", mode="r", offset=off, shape=(nv, 12))
    inds = np.memmap(lib_path, dtype="<u4", mode="r", offset=off + nv * 48, shape=(ni,))
    spec = meta["roof_laminate"]
    _, levels = cbl.read_model_levels(bank_dir, lib, mats, verts, inds, arch_dir / "master.glb", spec)
    pv_errs = 0
    for lvl_i, (panels, frames, roof) in enumerate(levels):
        for fi, p_arr, f_arr in cbl.assign_fields(panels, frames, spec["fields"]):
            rep = cbl.check_field(p_arr, f_arr, roof, spec["fields"][fi])
            ok = (
                bool(rep["passed"])
                and rep["exposed_skirt"] is False
                and (rep["sampled_skirt_z_mm"] is not None and rep["sampled_skirt_z_mm"] < 0.0)
                and (rep["min_roof_clearance_z_mm"] is not None and rep["min_roof_clearance_z_mm"] >= 13.0)
            )
            if not ok:
                pv_errs += 1
            print(
                f"  CITYLIB1 LOD{lvl_i} field={fi}: pass={ok} clr={rep.get('min_roof_clearance_z_mm')}mm "
                f"skirt={rep.get('sampled_skirt_z_mm')}mm cuts={rep.get('roof_crossings')} "
                f"unmatched={rep.get('unmatched_edges')}",
                flush=True,
            )
    if pv_errs:
        raise ValueError(f"Dry cook CITYLIB1 PV audit failed with {pv_errs} errors!")
    shutil.rmtree(dry_dir)
    print(f"DRY COOK PASS: LODs={lods}, 15/15 CITYLIB1 FIELDxLOD PV PASS, 0 fallbacks!", flush=True)
    return {"passed": True, "lods": lods}


# ---------------------------------------------------------------------------
# 6. Cycles OPTIX `review.png` 3x2 Contact-Sheet Renderer (GPU-Locked!)
# ---------------------------------------------------------------------------
def configure_cycles_gpu(scene, width=800, height=450, samples=40):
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
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 7
    scene.cycles.transparent_max_bounces = 10
    scene.cycles.sample_clamp_indirect = 7.0
    scene.cycles.adaptive_threshold = 0.025
    scene.render.use_simplify = True
    scene.cycles.texture_limit_render = "512"
    scene.cycles.use_auto_tile = True
    scene.cycles.tile_size = 512
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.use_persistent_data = False
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass


def setup_sky_and_ground(scene):
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=180.0)
    gm = bpy.data.meshes.new("_RevGround")
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new("_RevGround", gm)
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_RevLawn")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.0
    noise.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.055, 0.092, 0.032, 1.0)
    ramp.color_ramp.elements[1].position = 0.74
    ramp.color_ramp.elements[1].color = (0.145, 0.208, 0.065, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.94
    ground.data.materials.append(gmat)

    world = bpy.data.worlds.new("_RevSky")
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


def render_review_sheet(arch_dir: Path, out_path: Path, width: int = 800, height: int = 450, samples: int = 40):
    frames_dir = arch_dir / "_review_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    # Purge prior audit scene from RAM before acquiring GPU lock & reopening maison.blend
    bpy.ops.wm.read_factory_settings(use_empty=True)

    eye1 = round(bra.FLOOR_1_Z + 1.68, 3)
    eye2 = round(bra.FLOOR_2_Z + 1.68, 3)
    eye3 = round(bra.FLOOR_3_Z + 1.68, 3)

    views = [
        ("01_front_day",    ( -4.0, -49.5,  8.6), ( 0.0,  0.0, 8.2), 36, 26.0, 148.0, -1.45),
        ("02_front_dusk",   ( -4.0, -49.5,  8.6), ( 0.0,  0.0, 8.2), 36,  1.2, 224.0,  0.25),
        ("03_rear_pv_3q",   ( 24.0,  42.0, 22.5), ( 0.0,  0.0, 8.8), 34, 28.0,  30.0, -1.45),
        ("04_1f_lobby_eye", ( -0.4,  -1.6, eye1), ( 4.4, -1.6, eye1 - 0.14), 22, 24.0, 148.0, -0.78),
        ("05_2f_apt_eye",   (  7.8,  -1.8, eye2), (13.2, -1.8, eye2 - 0.14), 22, 24.0, 148.0, -0.78),
        ("06_3f_suite_eye", (  7.5,  -1.4, eye3), (13.4,  0.5, eye3 - 0.14), 22, 24.0, 148.0, -0.78),
    ]

    with bra.gpu_lock(bra.GPU_LOCK_PATH, owner="c2b-ribbon-apartments"):
        blend = arch_dir / "maison.blend"
        if not blend.is_file():
            blend = arch_dir / "master.blend"
        bpy.ops.wm.open_mainfile(filepath=str(blend))
        scene = bpy.context.scene
        configure_cycles_gpu(scene, width=width, height=height, samples=samples)

        # Import all 4 interactive door leaves (slightly welcoming/ajar) so they render in place!
        doors_p = arch_dir / "doors.json"
        if doors_p.is_file():
            ddoc = json.loads(doors_p.read_text(encoding="utf8"))
            for d in ddoc.get("doors", []):
                before_o = set(bpy.context.scene.objects)
                bpy.ops.import_scene.gltf(filepath=str(d["glb"]))
                piv = Vector(d["pivot"])
                if d["kind"] == "hinged":
                    yaw = math.radians(d["closed_yaw_deg"] + (0.12 * d["swing_deg"] if d["id"] == "main_entry" else 0.0))
                    M = Matrix.Translation(piv) @ Matrix.Rotation(yaw, 4, "Z")
                else:
                    yaw = math.radians(d["closed_yaw_deg"])
                    slide = Vector(d["slide"]) * 0.25
                    M = Matrix.Translation(piv + slide) @ Matrix.Rotation(yaw, 4, "Z")
                for o in bpy.context.scene.objects:
                    if o not in before_o and o.type == "MESH":
                        o.matrix_world = M @ o.matrix_world

        # Apply crisp 8x8 monocrystalline PV cell grid & thin-pane Fresnel architectural glass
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
                out_n = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if bs and out_n:
                    bs.inputs["Base Color"].default_value = (0.86, 0.95, 0.96, 1.0)
                    bs.inputs["Alpha"].default_value = 1.0
                    bs.inputs["Metallic"].default_value = 0.0
                    if "Transmission Weight" in bs.inputs:
                        bs.inputs["Transmission Weight"].default_value = 0.0
                    bs.inputs["Roughness"].default_value = 0.028
                    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
                    transp.inputs[0].default_value = (0.92, 0.97, 0.98, 1.0)
                    lw = nt.nodes.new("ShaderNodeLayerWeight")
                    lw.inputs["Blend"].default_value = 0.16
                    mr = nt.nodes.new("ShaderNodeMapRange")
                    mr.clamp = True
                    mr.inputs["To Min"].default_value = 0.05
                    mr.inputs["To Max"].default_value = 0.38
                    nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
                    mix = nt.nodes.new("ShaderNodeMixShader")
                    nt.links.new(mr.outputs["Result"], mix.inputs[0])
                    nt.links.new(transp.outputs[0], mix.inputs[1])
                    nt.links.new(bs.outputs[0], mix.inputs[2])
                    nt.links.new(mix.outputs[0], out_n.inputs["Surface"])

        sky, bg = setup_sky_and_ground(scene)

        # Warm 4-storey interior photometric lights + stone pier sconce accents
        for title, lpos, watts, rad in [
            ("R_1F_W",   (-11.4, -1.8, bra.CEIL_1_Z - 0.38), 460, 0.85),
            ("R_1F_CL",  ( -3.5, -2.8, bra.CEIL_1_Z - 0.38), 440, 0.80),
            ("R_1F_ATR", (  0.0, -4.1, bra.CEIL_1_Z - 0.36), 440, 0.80),
            ("R_1F_CR",  ( +3.5, -2.8, bra.CEIL_1_Z - 0.38), 440, 0.80),
            ("R_1F_E",   (+11.8, -1.8, bra.CEIL_1_Z - 0.38), 460, 0.85),
            ("R_2F_W",   (-11.4, -1.5, bra.CEIL_2_Z - 0.38), 450, 0.85),
            ("R_2F_ATR", (  0.0, -4.2, bra.CEIL_2_Z - 0.36), 420, 0.80),
            ("R_2F_E",   (+11.8, -1.5, bra.CEIL_2_Z - 0.38), 450, 0.85),
            ("R_3F_W",   (-11.4, -1.5, bra.CEIL_3_Z - 0.38), 450, 0.85),
            ("R_3F_ATR", (  0.0, -4.2, bra.CEIL_3_Z - 0.36), 420, 0.80),
            ("R_3F_E",   (+11.8, -1.5, bra.CEIL_3_Z - 0.38), 450, 0.85),
            ("R_4F_CL",  ( -5.8, -0.6, bra.CEIL_4_Z - 0.42), 440, 0.85),
            ("R_4F_ATR", (  0.0, -4.2, bra.CEIL_4_Z - 0.65), 420, 0.80),
            ("R_4F_E",   (+11.8, -1.4, bra.CEIL_4_Z - 0.38), 480, 0.85),
            ("R_SC_L",   ( -6.8, -7.2, 1.80), 115, 0.24),
            ("R_SC_R",   ( +6.8, -7.2, 1.80), 115, 0.24),
        ]:
            ld = bpy.data.lights.new(title, "POINT")
            ld.energy = watts
            ld.shadow_soft_size = rad
            ld.color = (1.0, 0.70, 0.36)
            lo = bpy.data.objects.new(title, ld)
            scene.collection.objects.link(lo)
            lo.location = lpos
            lo.visible_glossy = False
            lo.visible_transmission = False

        cam_data = bpy.data.cameras.new("_RevCam")
        cam = bpy.data.objects.new("_RevCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        rendered = []
        for vname, vpos, vtgt, vlens, velev, vrot, vexp in views:
            aim_camera(cam, vpos, vtgt, vlens)
            sky.sun_elevation = math.radians(velev)
            sky.sun_rotation = math.radians(vrot)
            bg.inputs["Strength"].default_value = 0.36 if velev < 5.0 else 0.95
            scene.view_settings.exposure = vexp
            vp = frames_dir / f"{vname}.png"
            scene.render.filepath = str(vp)
            try:
                bpy.ops.render.render(write_still=True)
            except RuntimeError as exc:
                if "GPU" in str(exc) or "memory" in str(exc).lower():
                    print(f"[render] GPU OOM on {vname}, switching to CPU Cycles fallback...", flush=True)
                    scene.cycles.device = "CPU"
                    scene.cycles.samples = max(24, samples // 2)
                    bpy.ops.render.render(write_still=True)
                else:
                    raise
            rendered.append(vp)

    # Assemble clean 3x2 contact sheet PNG
    pad = 8
    sheet_w = 3 * width + 4 * pad
    sheet_h = 2 * height + 3 * pad
    sheet = np.full((sheet_h, sheet_w, 4), 255, dtype=np.uint8)
    sheet[:, :, :3] = 18
    for idx, fp in enumerate(rendered):
        r, c = divmod(idx, 3)
        tile = load_png_rgba(fp)
        y0 = pad + r * (height + pad)
        x0 = pad + c * (width + pad)
        sheet[y0:y0 + height, x0:x0 + width] = tile

    out_path.parent.mkdir(parents=True, exist_ok=True)
    hst.write_png(out_path, sheet)
    print(f"WROTE REVIEW SHEET -> {out_path} ({sheet_w}x{sheet_h})", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, required=True)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--render-review", action="store_true")
    p.add_argument("--review-out", type=Path, default=None)
    p.add_argument("--review-samples", type=int, default=48)
    p.add_argument("--cook-dry-run", action="store_true")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    arch_dir = a.arch.resolve()

    blend = arch_dir / "maison.blend"
    if not blend.exists():
        blend = arch_dir / "master.blend"
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    meta = json.loads((arch_dir / "source.json").read_text(encoding="utf8"))

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    arch_objs = [o for o in meshes if not o.name.startswith("prop_")]
    prop_objs = [o for o in meshes if o.name.startswith("prop_")]

    roof_caps = bpy.data.objects["ribbon_roof_caps"]
    pv_cells = bpy.data.objects["solar_pv_arrays"]

    total_arch_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_arch_tris += len(o.data.loop_triangles)

    pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in arch_objs])
    lo, hi = pts.min(0), pts.max(0)

    print("=== 1/4: Contract & Provenance Audit ===", flush=True)
    contract_rep = check_contract(arch_dir, meta)

    print("=== 2/4: Shell, SOLE ceramic, Glazing & 5-LOD check_batch_lods.check_field PV Audit ===", flush=True)
    pv_rep = check_shell_and_pv_5_lods(arch_objs, roof_caps, pv_cells, meta)

    print("=== 3/4: Props, 1:1 Scale & Ceiling Pendant Audit ===", flush=True)
    prop_rep = check_props_and_scale(arch_dir, arch_objs, prop_objs, meta) if prop_objs else None

    print("=== 4/4: Bidirectional Walkability, Barriers & 4 CITYDOR1 Doors Audit ===", flush=True)
    walk_rep = check_walk_and_doors(arch_dir)

    bake_objs = [
        o for o in arch_objs
        if o.data.uv_layers.get("UVLightmap")
        and not any(m and m.get("city_material") in ("arch_glass", "arch_water") for m in o.data.materials)
    ]
    uv_conflicts = receivers(bake_objs, 1024)[3]

    dry_rep = run_cook_dry_run(arch_dir) if a.cook_dry_run else None

    passed = (
        total_arch_tris <= bra.BUDGET_MAX_TRIS
        and uv_conflicts == 0
        and contract_rep["passed"]
        and pv_rep["passed"]
        and (prop_rep is not None and prop_rep["passed"])
        and walk_rep["passed"]
        and (dry_rep is None or dry_rep["passed"])
    )

    report = {
        "id": "ribbon_apartments",
        "passed": passed,
        "arch_triangles": total_arch_tris,
        "bounds_z_up": [np.round(lo, 3).tolist(), np.round(hi, 3).tolist()],
        "size_m": [round(float(hi[0] - lo[0]), 3), round(float(hi[1] - lo[1]), 3), round(float(hi[2]), 3)],
        "uv1_overlapping_texels": uv_conflicts,
        "contract": contract_rep,
        "shell_and_pv_5lod": pv_rep,
        "props_and_scale": prop_rep,
        "walk_and_doors": walk_rep,
        "cook_dry_run": dry_rep,
    }
    print(json.dumps(report, indent=2), flush=True)
    if a.out:
        a.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")

    if a.render_review:
        rev_out = (a.review_out or (arch_dir / "review.png")).resolve()
        render_review_sheet(arch_dir, rev_out, samples=a.review_samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
