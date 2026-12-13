"""Comprehensive automated geometry, 5-LOD PV, louver, glazing, UV1, walk-clearance,
and 1:1 human-scale calibration auditor for `patio_house` V6 (`SCALE = 1.15`, 5.75 m).

Usage:
  blender -b -t 4 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_patio_house.py
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_patio_house as bph
import furnished_contacts
import roof_laminate
import surface_contacts

PRIMARY_FURNITURE = {
    "custom_dining_table",
    "custom_dining_chair",
    "custom_curved_sofa",
    "modern_arm_chair_01",
    "mid_century_lounge_chair",
    "coffee_table_round_01",
    "wooden_display_shelves_01",
    "modern_wooden_cabinet",
    "modern_coffee_table_01",
    "side_table_01",
}
TABLE_PROPS = {"custom_dining_table", "modern_coffee_table_01", "coffee_table_round_01"}


def check_shell(shell_obj):
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.verts.ensure_lookup_table()
    visited = set()
    comps = 0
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
    shell_obj.data.calc_loop_triangles()
    tris = len(shell_obj.data.loop_triangles)
    return dict(triangles=tris, components=comps, nonmanifold_edges=nonmanifold, boundary_edges=boundary)


def check_glazing_planarity(glass_obj):
    mesh = glass_obj.data
    max_warp_mm = 0.0
    for poly in mesh.polygons:
        if len(poly.vertices) == 4:
            pts = [mesh.vertices[vi].co for vi in poly.vertices]
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length > 1e-8:
                n.normalize()
                warp = abs((pts[3] - pts[0]).dot(n)) * 1000.0
                max_warp_mm = max(max_warp_mm, warp)
    return dict(quads=sum(1 for p in mesh.polygons if len(p.vertices) == 4), max_warp_mm=round(max_warp_mm, 4))


def check_louvers(louver_obj, shell_obj):
    """Verify every cedar louver is seated cleanly at both ends without poking through the outer shell."""
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell_obj, deps)
    mesh = louver_obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    visited = set()
    blades = []
    for v in bm.verts:
        if v.index in visited:
            continue
        stack, comp = [v], []
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp.append(cur.co.copy())
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    stack.append(ov)
        blades.append(np.array([[p.x, p.y, p.z] for p in comp]))
    bm.free()

    issues = []
    for i, pts in enumerate(blades):
        cx, cy = float(pts[:, 0].mean()), float(pts[:, 1].mean())
        z_lo, z_hi = float(pts[:, 2].min()), float(pts[:, 2].max())
        top_out = shell_bvh.ray_cast(Vector((cx, cy, 9.0)), Vector((0.0, 0.0, -1.0)), 9.0)[0]
        if top_out is not None and z_hi >= top_out.z - 0.06:
            issues.append(f"blade {i} pokes near outer roof (z_hi={z_hi:.3f} vs outer={top_out.z:.3f})")
        bot_in = shell_bvh.ray_cast(Vector((cx, cy, 1.8)), Vector((0.0, 0.0, -1.0)), 2.2)[0]
        if bot_in is not None and z_lo > bot_in.z + 0.025:
            issues.append(f"blade {i} floats above bottom sill (z_lo={z_lo:.3f} vs sill={bot_in.z:.3f})")
    return dict(blades=len(blades), issues=issues, passed=len(blades) >= 6 and not issues)


def check_pv_5_lods(shell_obj, laminate_spec):
    """Simulate cook.py's 5-LOD decimation on Tripo_Carved_Shell and verify roof_laminate.construct passes all 5 LODs."""
    ratios = [1.0, 0.55, 0.28, 0.14, 0.07]
    lod_results = []
    for level, ratio in enumerate(ratios):
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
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
        xyz = np.asarray([v.co[:] for v in dup.data.vertices])
        faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles])
        roof = surface_contacts.upward_triangles(xyz[faces].reshape(-1, 3))
        tree = BVHTree.FromObject(dup, bpy.context.evaluated_depsgraph_get())
        field_reps = []
        for field in laminate_spec["fields"]:
            _, _, _, rep = roof_laminate.construct(field, level, tree, roof)
            field_reps.append(rep)
        bpy.data.objects.remove(dup, do_unlink=True)
        lod_results.append(dict(
            lod=level,
            min_clearance_mm=round(min(r["clearance_guaranteed_m"] for r in field_reps) * 1000.0, 2),
            max_correction_mm=round(max(r["correction_m"] for r in field_reps) * 1000.0, 2),
            total_pv_tris=sum(r["triangles"] for r in field_reps),
        ))
    return lod_results


def check_step_risers(steps_obj, patio_z: float):
    """Measure all approach tread elevations and verify every riser <= 0.17 m."""
    mesh = steps_obj.data
    M = steps_obj.matrix_world
    zs = []
    for poly in mesh.polygons:
        if poly.area < 0.15:
            continue
        n = (M.to_3x3() @ poly.normal).normalized()
        if n.z > 0.95:
            c = M @ poly.center
            if c.z > 0.02:
                zs.append(float(c.z))
    clusters = []
    for z in sorted(zs):
        if not clusters or abs(z - clusters[-1]) > 0.015:
            clusters.append(z)
    levels = sorted({0.0, *[round(z, 4) for z in clusters], round(patio_z, 4)})
    # Merge near-identical levels within 15 mm (e.g. top step flush with patio_z)
    merged = [levels[0]]
    for z in levels[1:]:
        if z - merged[-1] > 0.015:
            merged.append(z)
        else:
            merged[-1] = max(merged[-1], z)
    risers = [round(merged[i + 1] - merged[i], 4) for i in range(len(merged) - 1)]
    max_riser = max(risers) if risers else 9.9
    first_step_z = merged[1] if len(merged) > 1 else 0.0
    return dict(
        levels_m=[round(z, 3) for z in merged],
        risers_m=risers,
        max_riser_m=max_riser,
        first_step_above_street_ok=(first_step_z >= 0.150),
        passed=bool(risers) and max_riser <= 0.17 and first_step_z >= 0.150,
    )


def check_door_handle(steel_obj, patio_z: float):
    """Verify entry door pull handle is centered near 1.05 m above patio slab."""
    pts = [steel_obj.matrix_world @ v.co for v in steel_obj.data.vertices]
    # Pull handles sit vertically above patio_z + 0.45 m along the lounge entry door (y > 2.0)
    hz = [p.z for p in pts if p.y > 2.0 and p.z > patio_z + 0.45]
    if not hz:
        return dict(found=False, passed=False)
    z_lo, z_hi = min(hz), max(hz)
    center_above_patio = 0.5 * (z_lo + z_hi) - patio_z
    return dict(
        found=True,
        z_range_m=[round(z_lo, 3), round(z_hi, 3)],
        center_above_patio_m=round(center_above_patio, 3),
        passed=(0.95 <= center_above_patio <= 1.15),
    )


def check_walk_spec_clearance(folder: Path):
    """Verify walk_spec.json route clearance >= 0.38 m from wall_triangles and 5/5 barriers blocked."""
    col_p = folder / "collision.json"
    spec_p = folder / "walk_spec.json"
    if not col_p.is_file() or not spec_p.is_file():
        return dict(checked=False, passed=False, error="Missing collision.json or walk_spec.json")
    col = json.loads(col_p.read_text(encoding="utf8"))
    spec = json.loads(spec_p.read_text(encoding="utf8"))
    wall_tris = col.get("wall_triangles", [])
    if not wall_tris:
        return dict(checked=True, passed=False, error="Empty wall_triangles")

    verts = []
    faces = []
    for tri in wall_tris:
        base = len(verts)
        verts.extend(tri)
        faces.append((base, base + 1, base + 2))
    wall_bvh = BVHTree.FromPolygons(verts, faces, all_triangles=True)

    # Check horizontal clearance along every route segment in walker body band [z+0.35, z+1.68]
    min_clear = 999.0
    worst_pt = None
    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            steps = max(2, int(math.ceil(seg_len / 0.15)))
            for k in range(steps + 1):
                t = k / steps
                p = va.lerp(vb, t)
                for dz in (0.45, 0.95, 1.45):
                    probe = Vector((p.x, p.y, p.z + dz))
                    hit, _, _, dist = wall_bvh.find_nearest(probe, 2.0)
                    if hit is not None:
                        # Measure horizontal XY clearance for walker cylinder
                        d_xy = math.hypot(hit.x - p.x, hit.y - p.y)
                        if abs(hit.z - probe.z) < 0.25 and d_xy < min_clear:
                            min_clear = d_xy
                            worst_pt = [round(p.x, 3), round(p.y, 3), round(p.z, 3)]

    barriers_ok = 0
    barriers_total = len(spec.get("barriers", []))
    failed_barriers = []
    for bar in spec.get("barriers", []):
        f = Vector(bar["from"])
        t = Vector(bar["to"])
        d = t - f
        dist = d.length
        blocked = False
        for dz in (0.50, 1.00, 1.40):
            hit = wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), dist)[0]
            if hit is not None:
                blocked = True
                break
        if blocked:
            barriers_ok += 1
        else:
            failed_barriers.append(bar.get("name", "?"))

    return dict(
        checked=True,
        min_wall_clearance_m=round(min_clear, 3),
        worst_point=worst_pt,
        barriers_blocked=barriers_ok,
        barriers_total=barriers_total,
        failed_barriers=failed_barriers,
        passed=(min_clear >= 0.38 and barriers_ok == barriers_total and barriers_total >= 5),
    )


def check_human_scale(folder: Path, shell_bvh: BVHTree, soffit_bvh: BVHTree | None):
    """Hard human-scale calibration audit (ceilings, 1:1 furniture, pendant clearance & zero roof pokethrough)."""
    S = bph.SCALE
    fl = bph.FLOOR_INT_Z

    # 1. Habitable ceiling clearances >= 2.65 m at dining, lounge, and study centers (and rear/flank probes)
    ceiling_probes = {}
    habitable_keys = ("dining_ctr", "dining_rear", "lounge_ctr", "lounge_l", "lounge_r", "study_ctr", "study_rear")
    for label, vx, vy in [
        ("patio_ctr",   0.0, -1.0),
        ("dining_ctr", -6.0, -2.0),
        ("dining_rear",-6.0,  1.5),
        ("lounge_ctr",  0.0,  5.2),
        ("lounge_l",   -3.0,  5.0),
        ("lounge_r",    3.0,  5.0),
        ("study_ctr",   6.0, -2.0),
        ("study_rear",  6.0,  1.5),
    ]:
        x, y = vx * S, vy * S
        flr = shell_bvh.ray_cast(Vector((x, y, 1.6 * S)), Vector((0, 0, -1)), 2.5 * S)[0]
        cel_sh = shell_bvh.ray_cast(Vector((x, y, 1.6 * S)), Vector((0, 0, 1)), 5.0 * S)[0]
        cel_sf = soffit_bvh.ray_cast(Vector((x, y, 1.6 * S)), Vector((0, 0, 1)), 5.0 * S)[0] if soffit_bvh else None
        zs = [h.z for h in (cel_sh, cel_sf) if h is not None and h.z > fl + 1.0]
        eff_ceil = min(zs) if zs else None
        clear_h = round(eff_ceil - fl, 3) if eff_ceil is not None else None
        ceiling_probes[label] = dict(
            xy=[round(x, 2), round(y, 2)],
            shell_flr_z=round(flr.z, 3) if flr else None,
            shell_ceil_z=round(cel_sh.z, 3) if cel_sh else None,
            soffit_ceil_z=round(cel_sf.z, 3) if cel_sf else None,
            clear_height_m=clear_h,
        )

    hab_clears = [ceiling_probes[k]["clear_height_m"] for k in habitable_keys]
    ceilings_ok = all(c is not None and c >= 2.65 for c in hab_clears)
    min_hab_clear = round(min(c for c in hab_clears if c is not None), 3) if any(c is not None for c in hab_clears) else 0.0

    # 2. Props & pendant lamp checks (requires props.json / furnished maison.blend)
    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(
            ceilings_ok=ceilings_ok,
            min_habitable_ceiling_m=min_hab_clear,
            ceiling_probes=ceiling_probes,
            props_checked=False,
            passed=ceilings_ok,
        )

    placements = json.loads(props_path.read_text(encoding="utf8")).get("placements", [])
    # Map placement index -> Blender prop mesh objects for exact world-space AABB
    inst_objs = {}
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and o.name.startswith("prop_"):
            idx = int(o.name.split("_")[1])
            inst_objs.setdefault(idx, []).append(o)

    def world_bounds(idx, item):
        objs = inst_objs.get(idx)
        if objs:
            pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in objs], axis=0)
            return pts.min(0), pts.max(0)
        p = np.asarray(item["pos"], dtype=float)
        return p, p

    # Collect XY table footprints
    table_boxes = []
    for idx, item in enumerate(placements):
        if item["prop"] in TABLE_PROPS:
            lo, hi = world_bounds(idx, item)
            table_boxes.append((float(lo[0]), float(hi[0]), float(lo[1]), float(hi[1]), item["prop"]))

    primary_scales = []
    primary_violations = []
    lamp_reports = []
    lamp_violations = []

    for idx, item in enumerate(placements):
        pid = item["prop"]
        sc = float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if sc < 0.94 or sc > 1.08:
                primary_violations.append(dict(index=idx, prop=pid, scale=sc))

        if pid == "modern_ceiling_lamp_01":
            lo, hi = world_bounds(idx, item)
            x, y, z_pos = float(item["pos"][0]), float(item["pos"][1]), float(item["pos"][2])
            z_bot = float(lo[2]) if idx in inst_objs else (z_pos - 0.9515515 * sc)
            z_top = float(hi[2]) if idx in inst_objs else z_pos
            bot_above_fl = z_bot - fl
            over_table = any(x0 <= x <= x1 and y0 <= y <= y1 for (x0, x1, y0, y1, _) in table_boxes)
            req_clear = 2.05 if over_table else 2.20
            top_out = shell_bvh.ray_cast(Vector((x, y, 9.5)), Vector((0.0, 0.0, -1.0)), 9.5)[0]
            roof_cover = (top_out.z - z_top) if top_out is not None else -1.0
            ok = (bot_above_fl >= req_clear) and (roof_cover >= 0.08) and (0.90 <= sc <= 1.02)
            rec = dict(
                index=idx,
                xy=[round(x, 2), round(y, 2)],
                scale=round(sc, 3),
                over_table=over_table,
                bottom_above_floor_m=round(bot_above_fl, 3),
                required_min_m=req_clear,
                top_z=round(z_top, 3),
                outer_roof_z=round(top_out.z, 3) if top_out is not None else None,
                roof_cover_m=round(roof_cover, 3),
                passed=ok,
            )
            lamp_reports.append(rec)
            if not ok:
                lamp_violations.append(rec)

    primary_ok = bool(primary_scales) and not primary_violations
    lamps_ok = bool(lamp_reports) and not lamp_violations
    return dict(
        ceilings_ok=ceilings_ok,
        min_habitable_ceiling_m=min_hab_clear,
        ceiling_probes=ceiling_probes,
        props_checked=True,
        primary_furniture_count=len(primary_scales),
        primary_furniture_min_scale=round(min(primary_scales), 3) if primary_scales else None,
        primary_furniture_violations=primary_violations,
        primary_furniture_ok=primary_ok,
        pendant_lamps=lamp_reports,
        pendant_min_clear_m=round(min(r["bottom_above_floor_m"] for r in lamp_reports), 3) if lamp_reports else None,
        pendant_min_roof_cover_m=round(min(r["roof_cover_m"] for r in lamp_reports), 3) if lamp_reports else None,
        pendant_violations=lamp_violations,
        pendants_ok=lamps_ok,
        passed=(ceilings_ok and primary_ok and lamps_ok),
    )


def main():
    folder = Path(bpy.data.filepath).parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))
    S = bph.SCALE

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Tripo_Carved_Shell"]
    glass = bpy.data.objects["architectural_glass"]
    louvers = bpy.data.objects["cedar_louvers"]
    steps = bpy.data.objects["entry_steps"]
    steel = bpy.data.objects["arch_steel_hardware"]

    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass)
    louver_rep = check_louvers(louvers, shell)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    step_rep = check_step_risers(steps, bph.FLOOR_PATIO_Z)
    handle_rep = check_door_handle(steel, bph.FLOOR_PATIO_Z)
    walk_rep = check_walk_spec_clearance(folder)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)
    soffit_obj = bpy.data.objects.get("timber_soffit_ceiling")
    soffit_bvh = BVHTree.FromObject(soffit_obj, deps) if soffit_obj is not None else None

    human_scale_rep = check_human_scale(folder, shell_bvh, soffit_bvh)

    # Wall probes at Z=1.0*S
    wall_probes = {}
    for vy in (-3.5, -1.5, 0.5, 2.5):
        y = vy * S
        lh = shell_bvh.ray_cast(Vector((-5.2 * S, y, 1.0 * S)), Vector((-1, 0, 0)), 6.0 * S)[0]
        rh = shell_bvh.ray_cast(Vector(( 5.2 * S, y, 1.0 * S)), Vector(( 1, 0, 0)), 6.0 * S)[0]
        wall_probes[f"y={round(y, 2)}"] = [round(lh.x, 2) if lh else None, round(rh.x, 2) if rh else None]

    # Verify ZERO vertices of interior_oak_floor OR interior_builtin_oak protrude outside Tripo_Carved_Shell!
    ocx, ocy = bph.OCULUS_CX, bph.OCULUS_CY

    def count_shell_protrusions(obj):
        if obj is None:
            return 0
        hits = 0
        for v in obj.data.vertices:
            p = obj.matrix_world @ v.co
            dx, dy = p.x - ocx, p.y - ocy
            rad = (dx * dx + dy * dy) ** 0.5
            if rad > 4.8 * S and p.y > -5.5 * S:
                d_out = Vector((dx / rad, dy / rad, 0.0))
                h_o = shell_bvh.ray_cast(Vector((ocx + 14.0 * S * d_out.x, ocy + 14.0 * S * d_out.y, p.z)), -d_out, 14.0 * S)[0]
                if h_o is not None:
                    r_shell = ((h_o.x - ocx) ** 2 + (h_o.y - ocy) ** 2) ** 0.5
                    if rad > r_shell - 0.02:
                        hits += 1
        return hits

    oak_protrusions = count_shell_protrusions(bpy.data.objects.get("interior_oak_floor"))
    builtin_oak_protrusions = count_shell_protrusions(bpy.data.objects.get("interior_builtin_oak"))

    # Verify ZERO points (centroid + edge midpoints) of timber_soffit_ceiling have Tripo_Carved_Shell hanging below them!
    soffit_bleeds = 0
    if soffit_obj is not None:
        sm = soffit_obj.data
        for poly in sm.polygons:
            if poly.normal.z < -0.2:
                pts_check = [poly.center]
                vs = [sm.vertices[vi].co for vi in poly.vertices]
                for a, b in zip(vs, vs[1:] + vs[:1]):
                    pts_check.append(0.5 * (a + b))
                for pt in pts_check:
                    h = shell_bvh.ray_cast(Vector((pt.x, pt.y, 1.45 * S)), Vector((0.0, 0.0, 1.0)), 4.8 * S)[0]
                    if h is not None and h.z > 2.0 * S and h.z < pt.z + 0.002:
                        soffit_bleeds += 1
                        break

    # Verify rear panoramic teal reveal has sleek uniform depth (<= 0.78 m at 1.15x scale)
    teal_obj = bpy.data.objects.get("teal_reveals")
    rear_teal_max_span_m = 0.0
    if teal_obj is not None:
        tv = np.array([v.co[:] for v in teal_obj.data.vertices])
        mr = tv[:, 1] > 4.0 * S
        for x0 in np.linspace(-3.9 * S, 3.7 * S, 24):
            m = mr & (tv[:, 0] >= x0) & (tv[:, 0] <= x0 + 0.20 * S)
            if m.any():
                rear_teal_max_span_m = max(rear_teal_max_span_m, float(tv[m, 1].max() - tv[m, 1].min()))
    rear_teal_max_span_m = round(rear_teal_max_span_m, 3)

    passed = (
        total_tris < 60000
        and shell_rep["components"] == 1
        and shell_rep["nonmanifold_edges"] == 0
        and oak_protrusions == 0
        and builtin_oak_protrusions == 0
        and soffit_bleeds == 0
        and rear_teal_max_span_m <= 0.78
        and glass_rep["max_warp_mm"] < 0.5
        and louver_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and all(r["min_clearance_mm"] >= 13.0 for r in pv_rep)
        and step_rep["passed"]
        and handle_rep["passed"]
        and walk_rep["passed"]
        and human_scale_rep["passed"]
    )
    report = dict(
        passed=passed,
        scale=S,
        height_m=bph.HEIGHT_M,
        floor_patio_z=bph.FLOOR_PATIO_Z,
        floor_int_z=bph.FLOOR_INT_Z,
        arch_triangles=total_tris,
        budget_limit=60000,
        shell=shell_rep,
        oak_floor_protrusions=oak_protrusions,
        builtin_oak_protrusions=builtin_oak_protrusions,
        soffit_bleed_faces=soffit_bleeds,
        rear_teal_max_span_m=rear_teal_max_span_m,
        glazing=glass_rep,
        louvers=louver_rep,
        pv_5_lods=pv_rep,
        approach_steps=step_rep,
        door_handle=handle_rep,
        walk_clearance=walk_rep,
        human_scale=human_scale_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
        wall_probes=wall_probes,
    )
    (folder / "patio-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
