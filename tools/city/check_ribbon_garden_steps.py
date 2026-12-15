"""Automated contract, 1:1 human-scale, 5-LOD PV (`check_batch_lods.check_field`),
glazing planarity, 4-door bidirectional walkability, prop-contact, dry-cook, and
Cycles OPTIX `review.png` proof auditor for `ribbon_garden_steps` (Lot C2b).

Usage:
  Full Blender audit (+ optional Cycles OPTIX review.png & optional real 5-LOD cook dry-run):
    blender -b -t 6 --factory-startup --python-exit-code 1 -P tools/city/check_ribbon_garden_steps.py -- \
      --arch G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_garden_steps \
      [--cook-dry-run] [--render-review] [--samples 48]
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
sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import build_ribbon_garden_steps as brg
import check_batch_lods
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

BLENDER_EXE = Path(r"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")

PRIMARY_FURNITURE = {
    "custom_curved_sofa",
    "custom_dining_table",
    "custom_dining_chair",
    "custom_platform_bed",
    "modern_arm_chair_01",
    "mid_century_lounge_chair",
    "coffee_table_round_01",
    "modern_coffee_table_01",
    "wooden_display_shelves_01",
    "modern_wooden_cabinet",
    "steel_frame_shelves_03",
    "side_table_01",
    "outdoor_bistro_set",
    "custom_terrace_set",
    "custom_solarpunk_bicycle",
}

TABLE_PROPS = {
    "custom_dining_table",
    "coffee_table_round_01",
    "modern_coffee_table_01",
    "outdoor_bistro_set",
    "custom_terrace_set",
    "side_table_01",
}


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
# 1. Shell Watertightness & SOLE `ceramic` User Gate
# ---------------------------------------------------------------------------
def check_shell(roof_shell, arch_objs):
    bm = bmesh.new()
    bm.from_mesh(roof_shell.data)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.verts.ensure_lookup_table()
    visited, comps = set(), 0
    for v in bm.verts:
        if v.index in visited:
            continue
        comps += 1
        stack = [v]
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    stack.append(ov)
    bm.free()
    roof_shell.data.calc_loop_triangles()
    ceramic_users = [
        o.name for o in arch_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    sole_ok = (ceramic_users == [roof_shell.name])
    return dict(
        triangles=len(roof_shell.data.loop_triangles),
        components=comps,
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
        ceramic_users=ceramic_users,
        sole_ceramic_user=sole_ok,
        passed=(nonmanifold == 0 and boundary == 0 and comps == 1 and sole_ok),
    )


# ---------------------------------------------------------------------------
# 2. Exact 5-LOD PV Audit via `check_batch_lods.check_field`
# ---------------------------------------------------------------------------
def check_pv_5_lods(roof_shell, laminate_spec):
    ladders = {
        "v10": [1.0, 0.60, 0.30, 0.12, 0.045],
        "v11": [1.0, 0.55, 0.30, 0.14, 0.06],
    }
    lod_results = []
    for ladder_name, ratios in ladders.items():
        for level, ratio in enumerate(ratios):
            if ladder_name == "v11" and level == 0:
                continue
            dup = roof_shell.copy()
            dup.data = roof_shell.data.copy()
            bpy.context.collection.objects.link(dup)
            if ratio < 1.0:
                bpy.context.view_layer.objects.active = dup
                mod = dup.modifiers.new("W", "WELD")
                mod.merge_threshold = 1e-6
                bpy.ops.object.modifier_apply(modifier=mod.name)
                dec = dup.modifiers.new("D", "DECIMATE")
                dec.ratio = ratio
                dec.use_collapse_triangulate = True
                bpy.ops.object.modifier_apply(modifier=dec.name)
            dup.data.calc_loop_triangles()
            xyz = np.asarray([v.co[:] for v in dup.data.vertices], dtype="f8")
            faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles], dtype="i4")
            roof_tris = xyz[faces]
            roof = surface_contacts.upward_triangles(roof_tris.reshape(-1, 3))
            tree = BVHTree.FromObject(dup, bpy.context.evaluated_depsgraph_get())
            field_details = {}
            errors = []
            min_clr = 999.0
            max_skirt = -999.0
            for fi, field in enumerate(laminate_spec["fields"]):
                fname = field.get("name", f"field_{fi}")
                try:
                    panel, glass, rim, _ = roof_laminate.construct(field, level, tree, roof)
                    cf = check_batch_lods.check_field(
                        panel[glass].astype("f8"), panel[rim].astype("f8"), roof_tris, field
                    )
                    clr = cf.get("min_roof_clearance_z_mm")
                    sk = cf.get("sampled_skirt_z_mm")
                    if clr is not None:
                        min_clr = min(min_clr, float(clr))
                    if sk is not None:
                        max_skirt = max(max_skirt, float(sk))
                    field_details[fname] = dict(
                        passed=cf["passed"],
                        exposed_skirt=cf.get("exposed_skirt"),
                        sampled_skirt_z_mm=sk,
                        min_roof_clearance_z_mm=clr,
                        roof_crossings=cf.get("roof_crossings"),
                        frame_crossings=cf.get("frame_crossings"),
                        frame_self_crossings=cf.get("frame_self_crossings"),
                        unmatched_edges=cf.get("unmatched_edges"),
                    )
                    if (
                        not cf["passed"]
                        or cf.get("exposed_skirt")
                        or (sk is None or sk >= 0.0)
                        or (clr is None or clr < 13.0)
                        or cf.get("roof_crossings", 1) != 0
                        or cf.get("frame_crossings", 1) != 0
                        or cf.get("unmatched_edges", 1) != 0
                    ):
                        errors.append(f"{fname}: {field_details[fname]}")
                except Exception as exc:
                    errors.append(f"{fname}: {exc}")
            bpy.data.objects.remove(dup, do_unlink=True)
            lod_results.append(dict(
                ladder=ladder_name,
                lod=level,
                fields=field_details,
                min_clearance_mm=round(min_clr, 3),
                max_skirt_z_mm=round(max_skirt, 3),
                errors=errors,
                passed=(not errors),
            ))
    return dict(
        field_count=len(laminate_spec["fields"]),
        results=lod_results,
        min_clearance_all_mm=round(min(r["min_clearance_mm"] for r in lod_results), 3),
        max_skirt_all_mm=round(max(r["max_skirt_z_mm"] for r in lod_results), 3),
        passed=all(r["passed"] for r in lod_results) and len(laminate_spec["fields"]) == 3,
    )


# ---------------------------------------------------------------------------
# 3. Glazing Planarity Audit
# ---------------------------------------------------------------------------
def check_glazing_planarity(arch_objs):
    max_warp_mm = 0.0
    quads = 0
    tris = 0
    for o in arch_objs:
        if not any(m and m.get("city_material") == "arch_glass" for m in o.data.materials):
            continue
        mesh = o.data
        for poly in mesh.polygons:
            if len(poly.vertices) == 3:
                tris += 1
            elif len(poly.vertices) == 4:
                quads += 1
                pts = [mesh.vertices[vi].co for vi in poly.vertices]
                n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                if n.length > 1e-8:
                    n.normalize()
                    max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)
    return dict(quads=quads, tris=tris, max_warp_mm=round(max_warp_mm, 4), passed=(quads > 0 and max_warp_mm <= 0.5))


# ---------------------------------------------------------------------------
# 4. Exact Bidirectional Walkability, Headroom, Barriers & 4-Door Audit
# ---------------------------------------------------------------------------
def _tri_height_at(tris, x, y, ceiling):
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


def _seg_dist2(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    l2 = vx * vx + vy * vy
    t = min(1.0, max(0.0, (wx * vx + wy * vy) / l2)) if l2 > 1e-12 else 0.0
    cx, cy = ax + t * vx - px, ay + t * vy - py
    return cx * cx + cy * cy


def _clip_poly_z(poly, z_lim, above):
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


def _point_dist2_poly(px, py, poly):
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
            _seg_dist2(px, py, a[0], a[1], b[0], b[1]),
            _seg_dist2(px, py, b[0], b[1], c[0], c[1]),
            _seg_dist2(px, py, c[0], c[1], a[0], a[1]),
        )
    return best


def _wall_blocked(wall_tris, px, py, z, r=0.28):
    z0, z1 = z + 0.35, z + 1.68
    r2 = r * r
    for t in wall_tris:
        if max(t[0][2], t[1][2], t[2][2]) < z0 or min(t[0][2], t[1][2], t[2][2]) > z1:
            continue
        if (px + r < min(t[0][0], t[1][0], t[2][0]) or px - r > max(t[0][0], t[1][0], t[2][0]) or
                py + r < min(t[0][1], t[1][1], t[2][1]) or py - r > max(t[0][1], t[1][1], t[2][1])):
            continue
        poly = _clip_poly_z(_clip_poly_z(list(t), z0, True), z1, False)
        if _point_dist2_poly(px, py, poly) < r2:
            return True
    return False


def check_walk_and_doors(folder: Path, arch_objs):
    col = json.loads((folder / "collision.json").read_text(encoding="utf8"))
    spec = json.loads((folder / "walk_spec.json").read_text(encoding="utf8"))
    doors_doc = json.loads((folder / "doors.json").read_text(encoding="utf8"))
    doors = doors_doc["doors"]
    walk_tris = col["walk_triangles"]
    wall_tris = col["wall_triangles"]

    has_instances_key = "instances" in spec
    prepend_ok = all(rt.get("prepend_access") is True for rt in spec.get("routes", []))

    deps = bpy.context.evaluated_depsgraph_get()
    head_trees = [
        BVHTree.FromObject(o, deps) for o in arch_objs
        if o.name in ("ribbon_roof_shell", "ribbon_ivory_body", "ceiling_oak_medallions",
                      "ceiling_led_halos", "interior_l2_floor", "interior_l3_floor", "pavilion_2f_frame")
    ]

    route_reports = []
    max_step_all = 0.0
    max_seg_all = 0.0
    min_headroom = 999.0
    all_routes_ok = True
    for rt in spec["routes"]:
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            max_seg_all = max(max_seg_all, math.hypot(b[0] - a[0], b[1] - a[1]))
        for direction in ("up", "down"):
            seq = pts if direction == "up" else list(reversed(pts))
            z_cur = seq[0][2]
            max_step = 0.0
            missing, hits = 0, 0
            for idx in range(len(seq) - 1):
                p0, p1 = seq[idx], seq[idx + 1]
                dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                steps = max(1, int(math.ceil(dist / 0.10)))
                for s in range(1, steps + 1):
                    f = s / steps
                    x = p0[0] + (p1[0] - p0[0]) * f
                    y = p0[1] + (p1[1] - p0[1]) * f
                    zs = _tri_height_at(walk_tris, x, y, z_cur + 0.30)
                    if zs is None:
                        missing += 1
                        continue
                    max_step = max(max_step, abs(zs - z_cur))
                    z_cur = zs
                    if _wall_blocked(wall_tris, x, y, z_cur, r=0.28):
                        hits += 1
                    if direction == "up" and s == steps:
                        uh = [t.ray_cast(Vector((x, y, z_cur + 0.55)), Vector((0, 0, 1)), 12.0)[0] for t in head_trees]
                        zs_up = [h.z - z_cur for h in uh if h is not None and h.z > z_cur + 0.55]
                        if zs_up:
                            min_headroom = min(min_headroom, min(zs_up))
            max_step_all = max(max_step_all, max_step)
            ok = (missing == 0 and hits == 0 and max_step <= 0.165)
            if not ok:
                all_routes_ok = False
            route_reports.append(dict(
                route=rt["name"], direction=direction, points=len(seq),
                end_z=round(z_cur, 3), max_step_m=round(max_step, 4),
                missing=missing, wall_hits=hits, passed=ok,
            ))

    barrier_reports = {}
    for b in spec["barriers"]:
        p0, p1 = b["from"], b["to"]
        blk = any(
            _wall_blocked(wall_tris, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                          p0[1] + (p1[1] - p0[1]) * s / 20.0, p0[2], r=0.28)
            for s in range(1, 21)
        )
        barrier_reports[b["name"]] = blk

    door_reports = []
    for dc in spec["door_checks"]:
        d = next(x for x in doors if x["id"] == dc["name"])
        p0, p1 = dc["from"], dc["to"]
        open_hits = sum(
            1 for s in range(1, 21)
            if _wall_blocked(wall_tris, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                             p0[1] + (p1[1] - p0[1]) * s / 20.0,
                             p0[2] + (p1[2] - p0[2]) * s / 20.0, r=0.28)
        )
        ba, bb = d["barrier"]
        z0, z1 = d["z_range"]
        bt = [
            [[ba[0], ba[1], z0], [bb[0], bb[1], z0], [bb[0], bb[1], z1]],
            [[ba[0], ba[1], z0], [bb[0], bb[1], z1], [ba[0], ba[1], z1]],
        ]
        closed_blk = any(
            _wall_blocked(bt, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                          p0[1] + (p1[1] - p0[1]) * s / 20.0,
                          p0[2] + (p1[2] - p0[2]) * s / 20.0, r=0.28)
            for s in range(1, 21)
        )
        glb = Path(d["glb"])
        sha_ok = glb.is_file() and sha256_file(glb) == d["glb_sha256"]
        h = z1 - z0
        dist = math.hypot(0.5 * (ba[0] + bb[0]) - p0[0], 0.5 * (ba[1] + bb[1]) - p0[1])
        ok = (open_hits == 0 and closed_blk and sha_ok and 2.15 <= h <= 2.45 and dist <= d["interact_radius"])
        door_reports.append(dict(
            id=d["id"], kind=d["kind"], height_m=round(h, 3), sha_ok=sha_ok,
            open_hits=open_hits, closed_blk=closed_blk, dist_m=round(dist, 2), passed=ok,
        ))

    passed = (
        not has_instances_key
        and prepend_ok
        and max_seg_all <= 3.5
        and min_headroom >= 2.25
        and all_routes_ok
        and all(barrier_reports.values())
        and len(door_reports) == 4
        and all(dr["passed"] for dr in door_reports)
    )
    return dict(
        instances_omitted=(not has_instances_key),
        prepend_access_all_true=prepend_ok,
        max_segment_xy_m=round(max_seg_all, 3),
        max_step_m=round(max_step_all, 4),
        min_headroom_m=round(min_headroom, 3),
        routes=route_reports,
        barriers=barrier_reports,
        doors=door_reports,
        passed=passed,
    )


# ---------------------------------------------------------------------------
# 5. Prop Contacts, Primary Furniture >= 0.95 & Ceiling Lamp Clearance/Margin Audit
# ---------------------------------------------------------------------------
def check_props_and_lamps(folder: Path, arch_objs, prop_objs):
    props_doc = json.loads((folder / "props.json").read_text(encoding="utf8"))
    placements = props_doc["placements"]
    pbank = Path(props_doc["prop_bank"])

    by_idx = {}
    for o in prop_objs:
        idx = int(o.name.split("_")[1])
        by_idx.setdefault(idx, []).append(o)

    blocker_bvhs = [
        (o.name, world_bvh(o)) for o in arch_objs
        if o.name in (
            "architectural_glass", "balustrade_glass", "grand_stair_glass", "staircase_glass",
            "cedar_louvers", "interior_partitions_plaster", "staircase_oak",
        )
    ]

    # Combined opaque arch mesh triangles for exact 5-point ceiling lamp top_margin audit (mirroring check_batch_walk.py!)
    opaque_tris = np.concatenate(
        [mesh_tris_world(o).astype("f8") for o in arch_objs
         if not any(m and m.get("city_material") in ("arch_glass", "arch_water") for m in o.data.materials)],
        axis=0,
    )
    col = json.loads((folder / "collision.json").read_text(encoding="utf8"))
    wtris = np.asarray(col["walk_triangles"], dtype="f8")

    def vert_hits(tris, rx, ry):
        xmin = tris[:, :, 0].min(axis=1)
        xmax = tris[:, :, 0].max(axis=1)
        ymin = tris[:, :, 1].min(axis=1)
        ymax = tris[:, :, 1].max(axis=1)
        cand = tris[(xmin <= rx) & (rx <= xmax) & (ymin <= ry) & (ry <= ymax)]
        out = []
        for t in cand:
            ax, ay, az = t[0]
            bx, by, bz = t[1]
            cx, cy, cz = t[2]
            v0x, v0y = bx - ax, by - ay
            v1x, v1y = cx - ax, cy - ay
            det = v0x * v1y - v1x * v0y
            if abs(det) < 1e-8:
                continue
            dx, dy = rx - ax, ry - ay
            u = (dx * v1y - v1x * dy) / det
            v = (v0x * dy - dx * v0y) / det
            w = 1.0 - u - v
            if u >= -1e-5 and v >= -1e-5 and w >= -1e-5:
                z = w * az + u * bz + v * cz
                n = np.cross(t[1] - t[0], t[2] - t[0])
                nl = float(np.linalg.norm(n))
                nz = float(n[2] / nl) if nl > 1e-12 else 0.0
                out.append((float(z), nz))
        return sorted(out, key=lambda h: h[0])

    primary_scales = []
    undersized = []
    clips = []
    lamp_reports = []

    for idx, item in enumerate(placements):
        pid = item["prop"]
        sc = float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if sc < 0.95 - 1e-6:
                undersized.append(dict(idx=idx, prop=pid, scale=sc))

        is_botanical = any(k in pid for k in ("fern", "calathea", "moss_rock", "garden_"))
        is_pendant = pid == "modern_ceiling_lamp_01"
        if not is_botanical and not is_pendant:
            for o in by_idx.get(idx, []):
                obvh = world_bvh(o)
                for bnm, bbvh in blocker_bvhs:
                    ov = obvh.overlap(bbvh)
                    if len(ov) > 4:
                        clips.append(dict(idx=idx, prop=pid, vs=bnm, overlaps=len(ov), pos=item["pos"]))

        if is_pendant:
            x, y, z_top = [float(v) for v in item["pos"]]
            pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in by_idx[idx]])
            z_bot, z_cap = float(pts[:, 2].min()), float(pts[:, 2].max())
            whits = [z for z, _ in vert_hits(wtris, x, y) if z < z_cap - 1.0]
            mhits = vert_hits(opaque_tris, x, y)
            fl_z = max(whits) if whits else max((z for z, nz in mhits if nz > 0.5 and z < z_cap - 1.0), default=0.0)
            clear_m = z_bot - fl_z
            above_head = [z for z, _ in mhits if z > fl_z + 1.80]
            ceil_z = min(above_head) if above_head else None
            upper_samples = []
            for ox, oy in ((0.0, 0.0), (0.08, 0.0), (-0.08, 0.0), (0.0, 0.08), (0.0, -0.08)):
                ref_c = ceil_z if ceil_z is not None else (z_cap - 0.10)
                wf_a = [z for z, _ in vert_hits(wtris, x + ox, y + oy) if z > ref_c + 0.05]
                if wf_a:
                    upper_samples.append(min(wf_a))
            top_margin = (min(upper_samples) - z_cap) if upper_samples else -1.0
            attached_ok = (ceil_z is None) or (z_cap >= ceil_z - 0.05)
            lp_ok = (clear_m >= 2.25) and (top_margin >= 0.08) and attached_ok
            lamp_reports.append(dict(
                idx=idx, pos=[round(x, 2), round(y, 2), round(z_top, 3)], scale=sc,
                clearance_m=round(clear_m, 3), top_margin_m=round(top_margin, 3),
                attached_ok=attached_ok, passed=lp_ok,
            ))

    count_ok = (130 <= len(placements) <= 185)
    passed = count_ok and not undersized and not clips and all(l["passed"] for l in lamp_reports)
    return dict(
        count=len(placements),
        count_ok=count_ok,
        primary_count=len(primary_scales),
        primary_min_scale=round(min(primary_scales), 4) if primary_scales else None,
        undersized_primary=undersized,
        clips=clips,
        ceiling_lamps=lamp_reports,
        passed=passed,
    )


# ---------------------------------------------------------------------------
# 6. Contract & Provenance Verification
# ---------------------------------------------------------------------------
def check_contract(folder: Path, meta: dict):
    issues = []
    if meta.get("id") != "ribbon_garden_steps" or meta.get("floors") != 5:
        issues.append("Wrong id or floors")
    if meta.get("tripo_source_sha256") != brg.EXPECTED_TRIPO_SHA:
        issues.append("Tripo draft SHA mismatch")
    fit = meta.get("fittings") or {}
    entries = fit.get("primary_entries") or []
    if not entries or float(entries[0][1]) >= 0.0:
        issues.append(f"primary_entries must be on -Y front court, got {entries}")
    if not fit.get("approach_clear"):
        issues.append("fittings.approach_clear != True")
    for req in ("door", "threshold", "handle"):
        if fit.get("parts", {}).get(req, 0) < 1:
            issues.append(f"Missing fitting part: {req}")
    if "primary_entry" not in (fit.get("assemblies") or {}):
        issues.append("Missing fittings.assemblies.primary_entry")

    if sha256_file(folder / "master.glb") != meta.get("master_sha256"):
        issues.append("master.glb SHA mismatch")
    for role in ("tripo_source", "props", "collision", "doors", "lightmap"):
        p_str = meta.get(role)
        if not p_str or not Path(p_str).is_file():
            issues.append(f"Missing file for role {role}: {p_str}")
        elif sha256_file(Path(p_str)) != meta.get(role + "_sha256"):
            issues.append(f"SHA mismatch for role {role}")

    fc = meta.get("furnished_contacts")
    if not fc:
        issues.append("Missing furnished_contacts (run furnished_contacts.py!)")
    else:
        if Path(meta["lightmap"]).name != "lightmap_furnished.png":
            issues.append(f"lightmap should point to lightmap_furnished.png, got {meta['lightmap']}")
        if fc.get("lightmap_seams", {}).get("conflicting_texels", -1) != 0:
            issues.append("Non-zero UV1 conflicts in furnished_contacts")
        if sha256_file(folder / "maison.blend") != fc.get("blend_sha256"):
            issues.append("maison.blend SHA mismatch vs furnished_contacts")

    for fname, digest in (meta.get("tools") or {}).items():
        tp = HERE / fname
        if not tp.is_file() or sha256_file(tp) != digest:
            issues.append(f"Stale tool hash for {fname}")

    return dict(issues=issues, passed=(not issues))


# ---------------------------------------------------------------------------
# 7. Real 5-LOD `materials.py` -> `cook.py` -> `check_batch_lods.py` Dry-Run
# ---------------------------------------------------------------------------
def run_cook_dry_run(arch: Path):
    dry_dir = arch / "_dry_cook"
    if dry_dir.exists():
        shutil.rmtree(dry_dir)
    bank_dir = dry_dir / "bank"
    bank_dir.mkdir(parents=True, exist_ok=True)
    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    lo, hi = meta["bounds_z_up"]
    recipe_path = dry_dir / "recipe.json"
    overrides_path = bank_dir / "overrides.json"
    recipe = {
        "lod_ratios": [1.0, 0.60, 0.30, 0.12, 0.045],
        "assets": [{
            "id": "ribbon_garden_steps",
            "kind": "ribbon_habitat",
            "floors": 5,
            "width": hi[0] - lo[0],
            "depth": hi[1] - lo[1],
            "height": hi[2] - lo[2],
            "generated_source_sha256": meta["master_sha256"],
        }],
    }
    recipe_path.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf8")
    overrides_path.write_text(json.dumps({"ribbon_garden_steps": str(arch / "master.glb")}, indent=2) + "\n", encoding="utf8")

    print("=== DRY COOK 1/3: materials.py ===", flush=True)
    mat_cmd = [
        "python", str(HERE / "materials.py"),
        "--recipe", str(recipe_path), "--sources", str(arch.parent),
        "--out", str(bank_dir), "--overrides", str(overrides_path),
    ]
    atlas_cache = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/cache")
    atlas_cache.mkdir(parents=True, exist_ok=True)
    mat_cmd.extend(["--atlas-cache", str(atlas_cache)])
    subprocess.run(mat_cmd, check=True)

    print("=== DRY COOK 2/3: cook.py ===", flush=True)
    subprocess.run(
        [str(BLENDER_EXE), "-b", "-t", "6", "--factory-startup", "--python-exit-code", "1",
         "-P", str(HERE / "cook.py"), "--",
         "--recipe", str(recipe_path), "--sources", str(arch.parent), "--out", str(bank_dir)],
        check=True,
    )
    lib = json.loads((bank_dir / "library.json").read_text(encoding="utf8"))
    m = next(x for x in lib["models"] if x["id"] == "ribbon_garden_steps")
    lods = [lv["triangles"] for lv in m["levels"]]
    fbs = [lv.get("fallback") for lv in m["levels"] if lv.get("fallback")]
    print(f"DRY COOK LODS: {lods}, fallbacks={len(fbs)}, doors_bin={(bank_dir / 'doors.bin').exists()}", flush=True)
    if len(lods) != 5 or fbs:
        raise ValueError(f"Dry cook failed: lods={lods}, fallbacks={fbs}")

    print("=== DRY COOK 3/3: check_batch_lods.py ===", flush=True)
    subprocess.run(
        ["python", str(HERE / "check_batch_lods.py"), str(bank_dir), "--no-shell-regression"],
        check=True,
    )
    shutil.rmtree(dry_dir, ignore_errors=True)
    return dict(lods=lods, fallbacks=len(fbs), passed=True)


# ---------------------------------------------------------------------------
# 8. Cycles OPTIX 6-Panel `review.png` Renderer (GPU-locked!)
# ---------------------------------------------------------------------------
def render_review_sheet(arch: Path, out_png: Path, samples: int = 48, pw: int = 960, ph: int = 540):
    frames_dir = arch / "_review_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    def setup_cycles(scene, w, h, smp):
        scene.render.engine = "CYCLES"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = "OPTIX"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == "OPTIX")
            scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
        except Exception:
            scene.cycles.device = "CPU"
        scene.cycles.samples = smp
        scene.cycles.use_denoising = True
        try:
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception:
            pass
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 8
        scene.cycles.transparent_max_bounces = 10
        scene.cycles.sample_clamp_indirect = 7.0
        scene.cycles.adaptive_threshold = 0.025
        scene.render.use_simplify = True
        scene.cycles.texture_limit_render = "1024"
        scene.render.resolution_x = w
        scene.render.resolution_y = h
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.use_persistent_data = False
        scene.view_settings.view_transform = "AgX"
        try:
            scene.view_settings.look = "AgX - Medium High Contrast"
        except Exception:
            pass

    with brg.gpu_lock(brg.GPU_LOCK_PATH, owner="c2b-ribbon-garden-steps"):
        bpy.ops.wm.open_mainfile(filepath=str(arch / "maison.blend"))
        scene = bpy.context.scene
        setup_cycles(scene, pw, ph, samples)

        # Import interactive doors into preview render
        doors_doc = json.loads((arch / "doors.json").read_text(encoding="utf8"))
        for d in doors_doc["doors"]:
            before_o = set(scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(d["glb"]))
            new_m = [o for o in scene.objects if o not in before_o and o.type == "MESH"]
            piv = Vector(d["pivot"])
            if d["kind"] == "hinged":
                yaw = math.radians(d["closed_yaw_deg"] + 0.14 * d["swing_deg"])
                M = Matrix.Translation(piv) @ Matrix.Rotation(yaw, 4, "Z")
            else:
                yaw = math.radians(d["closed_yaw_deg"])
                M = Matrix.Translation(piv + Vector(d["slide"]) * 0.22) @ Matrix.Rotation(yaw, 4, "Z")
            for o in new_m:
                o.matrix_world = M @ o.matrix_world

        # Monocrystalline PV cell texture + thin-pane Fresnel glass (zero backface TIR!)
        solar = bpy.data.materials.get("solar")
        if solar and solar.node_tree:
            nt = solar.node_tree
            bs = nt.nodes.get("Principled BSDF")
            if bs and not any(n.type == "TEX_IMAGE" for n in nt.nodes):
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.image = rf.pv_cells()
                nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
                bs.inputs["Metallic"].default_value = 0.36
                bs.inputs["Roughness"].default_value = 0.19
                if "Coat Weight" in bs.inputs:
                    bs.inputs["Coat Weight"].default_value = 0.30
                    bs.inputs["Coat Roughness"].default_value = 0.10

        for m in bpy.data.materials:
            if not m.node_tree:
                continue
            if m.name.startswith("arch_glass") or m.get("city_material") == "arch_glass":
                nt = m.node_tree
                bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
                out_n = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if bs and out_n:
                    bs.inputs["Base Color"].default_value = (0.86, 0.95, 0.96, 1.0)
                    bs.inputs["Alpha"].default_value = 1.0
                    if "Transmission Weight" in bs.inputs:
                        bs.inputs["Transmission Weight"].default_value = 0.0
                    bs.inputs["Roughness"].default_value = 0.025
                    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
                    tr.inputs[0].default_value = (0.93, 0.975, 0.982, 1.0)
                    lw = nt.nodes.new("ShaderNodeLayerWeight")
                    lw.inputs["Blend"].default_value = 0.16
                    mr = nt.nodes.new("ShaderNodeMapRange")
                    mr.clamp = True
                    mr.inputs["To Min"].default_value = 0.05
                    mr.inputs["To Max"].default_value = 0.40
                    nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
                    mix = nt.nodes.new("ShaderNodeMixShader")
                    nt.links.new(mr.outputs["Result"], mix.inputs[0])
                    nt.links.new(tr.outputs[0], mix.inputs[1])
                    nt.links.new(bs.outputs[0], mix.inputs[2])
                    nt.links.new(mix.outputs[0], out_n.inputs["Surface"])

        # Lush garden ground plane + Nishita sky
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=2, y_segments=2, size=180.0)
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
        ramp.color_ramp.elements[0].position = 0.28
        ramp.color_ramp.elements[0].color = (0.052, 0.090, 0.030, 1.0)
        ramp.color_ramp.elements[1].position = 0.74
        ramp.color_ramp.elements[1].color = (0.145, 0.205, 0.062, 1.0)
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
        bs.inputs["Roughness"].default_value = 0.94
        ground.data.materials.append(gmat)

        world = bpy.data.worlds.new("_RevSky")
        scene.world = world
        nt_w = world.node_tree
        nt_w.nodes.clear()
        sky = nt_w.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "MULTIPLE_SCATTERING"
        sky.sun_size = math.radians(1.6)
        bg = nt_w.nodes.new("ShaderNodeBackground")
        out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
        nt_w.links.new(sky.outputs[0], bg.inputs["Color"])
        nt_w.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

        # Warm photometric 5-storey interior + central atrium + 2F pavilion lighting!
        for lvl in range(5):
            zl = brg.CEIL_Z[lvl] - 0.38
            pts_l = (
                [(-16.0, -3.5, 420), (-3.5, -1.6, 440), (3.5, -1.6, 440), (15.5, -1.5, 420), (14.0, -8.2, 320)]
                if lvl == 0 else
                [(-16.0, -2.5, 400), (-14.0, 4.5, 340), (0.0, 5.2, 380), (15.5, -2.0, 400), (14.0, 4.5, 340)]
            )
            for pi, (lx, ly, watts) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_RL_L{lvl+1}_{pi}", "POINT")
                ld.energy = watts
                ld.shadow_soft_size = 0.85
                ld.color = (1.0, 0.69, 0.36)
                lo = bpy.data.objects.new(ld.name, ld)
                lo.location = (lx, ly, zl)
                lo.visible_glossy = False
                lo.visible_transmission = False
                scene.collection.objects.link(lo)
        for lname, loc, watts in (
            ("_RL_Atrium_Hi", (0.0, -2.8, 13.8), 460),
            ("_RL_Atrium_Lo", (0.0, -3.0,  8.6), 420),
            ("_RL_Pavilion",  (brg.PAVILION_C.x, brg.PAVILION_C.y, brg.CEIL_Z[1] - 0.42), 460),
        ):
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = watts
            ld.shadow_soft_size = 0.80
            ld.color = (1.0, 0.68, 0.34)
            lo = bpy.data.objects.new(lname, ld)
            lo.location = loc
            lo.visible_glossy = False
            lo.visible_transmission = False
            scene.collection.objects.link(lo)

        cam_data = bpy.data.cameras.new("_RevCam")
        cam_data.clip_start = 0.08
        cam_data.clip_end = 500.0
        cam = bpy.data.objects.new("_RevCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        eye1 = round(brg.FLOOR_Z[0] + 1.68, 3)
        eye2 = round(brg.FLOOR_Z[1] + 1.68, 3)
        views = [
            ("01_hero_day.png",      "Hero Front Day (-Y Court, Left S-Arch, Skylight, Grand Steps, 3 PV Crests)",
             (  0.0, -57.0, 14.8), ( 0.0,  0.0, 9.0), 34, 26.0, 142.0, -1.55),
            ("02_hero_dusk.png",     "Hero Front Dusk (Warm Balcony LEDs, Atrium Rings, Illuminated Steps, Pavilion)",
             (  0.0, -57.0, 14.8), ( 0.0,  0.0, 9.0), 34,  1.4, 220.0,  0.20),
            ("03_aerial_rear_pv.png","360 Rear + Aerial PV Crown (3 Coupled PV Crests + Oval Gridded Skylight)",
             ( 24.0,  46.0, 32.0), ( 0.0,  0.5, 11.5), 34, 28.0,  34.0, -1.55),
            ("04_grand_steps_2f.png","Right Wing Iconic Grand Steps (24 LED Treads) & 2F Glowing Circular Pavilion",
             ( 16.5, -24.5,  4.8), (13.6, -6.5, 4.4), 30, 22.0, 148.0, -1.35),
            ("05_interior_1f.png",   "Interior 1F Central Glazed Library & Lounge Hall (Eye = 1.68 m)",
             (  0.2,  -6.2, eye1), ( 0.0,  3.0, eye1 - 0.10), 22, 24.0, 145.0, -0.35),
            ("06_interior_2f.png",   "Interior 2F Garden-Terrace Pavilion & Showcase Lounge (Eye = 1.68 m)",
             (  9.2,  -7.8, eye2), (14.8, -3.5, eye2 - 0.12), 24, 24.0, 145.0, -0.45),
        ]

        rendered = []
        for fname, label, pos, tgt, lens, elev, rot, exp in views:
            cam.location = Vector(pos)
            cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            cam.data.lens = lens
            sky.sun_elevation = math.radians(elev)
            sky.sun_rotation = math.radians(rot)
            bg.inputs["Strength"].default_value = 0.28 if elev < 5.0 else 0.92
            scene.view_settings.exposure = exp
            vp = frames_dir / fname
            scene.render.filepath = str(vp)
            try:
                bpy.ops.render.render(write_still=True)
            except RuntimeError as exc:
                if "Out of memory" in str(exc) and scene.cycles.device != "CPU":
                    print(f"[render] GPU OOM on {fname}, falling back to CPU ({samples} smp)...", flush=True)
                    scene.cycles.device = "CPU"
                    bpy.ops.render.render(write_still=True)
                else:
                    raise
            rendered.append({"path": str(vp), "label": label})

    # Stitch labeled 3x2 contact sheet via system Python (Pillow)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    spec_p = frames_dir / "compose_spec.json"
    spec_p.write_text(json.dumps({"items": rendered, "out": str(out_png), "pw": pw, "ph": ph}, indent=2), encoding="utf8")
    stitch_py = (
        "import json, sys; from pathlib import Path; from PIL import Image, ImageDraw, ImageFont\n"
        "d = json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))\n"
        "pw, ph, bh = d['pw'], d['ph'], 34\n"
        "sheet = Image.new('RGB', (pw * 3, (ph + bh) * 2), (18, 22, 26))\n"
        "draw = ImageDraw.Draw(sheet)\n"
        "try:\n"
        "    font = ImageFont.truetype('C:/Windows/Fonts/seguisb.ttf', 16)\n"
        "except Exception:\n"
        "    font = ImageFont.load_default()\n"
        "for idx, it in enumerate(d['items']):\n"
        "    im = Image.open(it['path']).convert('RGB').resize((pw, ph), Image.Resampling.LANCZOS)\n"
        "    x0, y0 = (idx % 3) * pw, (idx // 3) * (ph + bh)\n"
        "    draw.rectangle([x0, y0, x0 + pw, y0 + bh], fill=(22, 34, 40))\n"
        "    draw.text((x0 + 12, y0 + 8), it['label'], fill=(244, 238, 224), font=font)\n"
        "    sheet.paste(im, (x0, y0 + bh))\n"
        "sheet.save(d['out'], optimize=True)\n"
        "print('WROTE REVIEW SHEET:', d['out'], sheet.size, Path(d['out']).stat().st_size, flush=True)\n"
    )
    subprocess.run(["python", "-c", stitch_py, str(spec_p)], check=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, required=True)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--cook-dry-run", action="store_true")
    p.add_argument("--render-review", action="store_true")
    p.add_argument("--samples", type=int, default=48)
    a = p.parse_args(argv)
    arch = a.arch.resolve()

    blend = arch / "maison.blend"
    if not blend.exists():
        blend = arch / "master.blend"
    bpy.ops.wm.open_mainfile(filepath=str(blend))

    src_path = arch / "source.json"
    meta = json.loads(src_path.read_text(encoding="utf8"))
    meta.setdefault("tools", {})[Path(__file__).name] = sha256_file(Path(__file__))
    src_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    arch_objs = [o for o in meshes if not o.name.startswith("prop_")]
    prop_objs = [o for o in meshes if o.name.startswith("prop_")]

    total_arch_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_arch_tris += len(o.data.loop_triangles)

    pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in arch_objs])
    lo, hi = pts.min(0), pts.max(0)
    bounds_ok = (
        abs(float(lo[0]) - (-25.00)) <= 0.60
        and abs(float(hi[0]) - 24.99) <= 0.60
        and abs(float(lo[1]) - (-11.32)) <= 0.40
        and abs(float(hi[1]) - 11.33) <= 0.40
        and (-1.82 <= float(lo[2]) <= -1.78)
        and (18.50 <= float(hi[2]) <= 19.15)
    )

    roof_shell = bpy.data.objects["ribbon_roof_shell"]
    shell_rep = check_shell(roof_shell, arch_objs)
    pv_rep = check_pv_5_lods(roof_shell, meta["roof_laminate"])
    glass_rep = check_glazing_planarity(arch_objs)
    walk_rep = check_walk_and_doors(arch, arch_objs)
    prop_rep = check_props_and_lamps(arch, arch_objs, prop_objs) if prop_objs else dict(passed=False, error="No props")
    contract_rep = check_contract(arch, meta)

    uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)[3]
    dry_cook_rep = run_cook_dry_run(arch) if a.cook_dry_run else None

    passed = all([
        total_arch_tris <= 56000,
        bounds_ok,
        shell_rep["passed"],
        pv_rep["passed"],
        glass_rep["passed"],
        walk_rep["passed"],
        prop_rep["passed"],
        contract_rep["passed"],
        uv_conflicts == 0,
        (dry_cook_rep is None or dry_cook_rep["passed"]),
    ])

    report = dict(
        id="ribbon_garden_steps",
        passed=passed,
        arch_triangles=total_arch_tris,
        bounds_z_up=[np.round(lo, 3).tolist(), np.round(hi, 3).tolist()],
        size_m=[round(float(hi[0] - lo[0]), 3), round(float(hi[1] - lo[1]), 3), round(float(hi[2]), 3)],
        bounds_ok=bounds_ok,
        uv1_conflicts=uv_conflicts,
        shell=shell_rep,
        pv_5_lods=pv_rep,
        glazing=glass_rep,
        walk_and_doors=walk_rep,
        props_and_lamps=prop_rep,
        contract=contract_rep,
        dry_cook=dry_cook_rep,
        master_sha256=meta.get("master_sha256"),
    )
    out_json = a.out or (arch / "audit_report.json")
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if a.render_review:
        render_review_sheet(arch, arch / "review.png", samples=a.samples)

    if not passed:
        raise SystemExit("ribbon_garden_steps audit FAILED! See report above.")
    print("ALL ribbon_garden_steps ENGINEERING GATES PASSED (0 ERRORS)!", flush=True)


if __name__ == "__main__":
    main()
