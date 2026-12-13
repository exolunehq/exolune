"""Comprehensive automated geometry, 5-LOD PV, louver, glazing, UV1, and contract auditor for `patio_house`.

Usage:
  blender -b -t 4 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_patio_house.py
"""
import json
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import furnished_contacts
import roof_laminate
import surface_contacts


def check_shell(shell_obj):
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    # Count connected components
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
    # Separate connected components (individual louver blades)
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
        # Check outer shell top above louver: louver top must stay well below roof outer skin!
        top_out = shell_bvh.ray_cast(Vector((cx, cy, 6.0)), Vector((0.0, 0.0, -1.0)), 6.0)[0]
        if top_out is not None and z_hi >= top_out.z - 0.06:
            issues.append(f"blade {i} pokes near outer roof (z_hi={z_hi:.3f} vs outer={top_out.z:.3f})")
        # Check bottom clearance: must sit near shell floor / patio sill (no floating > 25mm)
        bot_in = shell_bvh.ray_cast(Vector((cx, cy, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)[0]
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
        for idx, field in enumerate(laminate_spec["fields"]):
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


def main():
    folder = Path(bpy.data.filepath).parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Tripo_Carved_Shell"]
    glass = bpy.data.objects["architectural_glass"]
    louvers = bpy.data.objects["cedar_louvers"]

    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass)
    louver_rep = check_louvers(louvers, shell)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    # Also measure interior clear bounds of Tripo_Carved_Shell for furnishing precision
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())
    room_probes = {}
    for label, x, y in [
        ("patio_ctr", 0.0, -1.0), ("dining_ctr", -6.0, -2.0), ("dining_rear", -6.0, 1.5),
        ("lounge_ctr", 0.0, 5.2), ("lounge_l", -3.0, 5.0), ("lounge_r", 3.0, 5.0),
        ("study_ctr", 6.0, -2.0), ("study_rear", 6.0, 1.5),
    ]:
        flr = shell_bvh.ray_cast(Vector((x, y, 1.5)), Vector((0, 0, -1)), 2.0)[0]
        cel = shell_bvh.ray_cast(Vector((x, y, 1.5)), Vector((0, 0, 1)), 4.0)[0]
        room_probes[label] = dict(
            shell_flr_z=round(flr.z, 3) if flr else None,
            shell_ceil_z=round(cel.z, 3) if cel else None,
        )
    # Wall probes at Z=0.75 & Z=1.50
    wall_probes = {}
    for y in (-3.5, -1.5, 0.5, 2.5):
        lh = shell_bvh.ray_cast(Vector((-5.2, y, 1.0)), Vector((-1, 0, 0)), 5.0)[0]
        rh = shell_bvh.ray_cast(Vector(( 5.2, y, 1.0)), Vector(( 1, 0, 0)), 5.0)[0]
        wall_probes[f"y={y}"] = [round(lh.x, 2) if lh else None, round(rh.x, 2) if rh else None]
    for x in (-3.5, -2.0, 0.0, 2.0, 3.5):
        bh = shell_bvh.ray_cast(Vector((x, 4.2, 1.0)), Vector((0, 1, 0)), 5.0)[0]
        wall_probes[f"x={x}_back_y"] = round(bh.y, 2) if bh else None

    # Verify ZERO vertices of interior_oak_floor protrude outside Tripo_Carved_Shell!
    oak_obj = bpy.data.objects.get("interior_oak_floor")
    oak_protrusions = 0
    if oak_obj is not None:
        for v in oak_obj.data.vertices:
            p = oak_obj.matrix_world @ v.co
            dx, dy = p.x - 0.30, p.y + 1.18
            rad = (dx * dx + dy * dy) ** 0.5
            if rad > 4.8 and p.y > -5.5:
                d_out = Vector((dx / rad, dy / rad, 0.0))
                # Ray from outside inward at Z = p.z must hit outer shell OUTSIDE p!
                h_o = shell_bvh.ray_cast(Vector((0.30 + 12.0 * d_out.x, -1.18 + 12.0 * d_out.y, p.z)), -d_out, 12.0)[0]
                if h_o is not None:
                    r_shell = ((h_o.x - 0.30) ** 2 + (h_o.y + 1.18) ** 2) ** 0.5
                    if rad > r_shell - 0.02:
                        oak_protrusions += 1

    # Verify ZERO faces of timber_soffit_ceiling have Tripo_Carved_Shell hanging below them!
    soffit_obj = bpy.data.objects.get("timber_soffit_ceiling")
    soffit_bleeds = 0
    if soffit_obj is not None:
        for poly in soffit_obj.data.polygons:
            if poly.normal.z < -0.2:
                c = poly.center
                h = shell_bvh.ray_cast(Vector((c.x, c.y, 1.45)), Vector((0.0, 0.0, 1.0)), 3.6)[0]
                if h is not None and h.z > 2.0 and h.z < c.z + 0.002:
                    soffit_bleeds += 1

    # Verify rear panoramic teal reveal has sleek uniform depth (local 0.20m bins <= 0.68m, no >1m inner flaps!)
    teal_obj = bpy.data.objects.get("teal_reveals")
    rear_teal_max_span_m = 0.0
    if teal_obj is not None:
        tv = np.array([v.co[:] for v in teal_obj.data.vertices])
        mr = tv[:, 1] > 4.0
        for x0 in np.linspace(-3.9, 3.7, 24):
            m = mr & (tv[:, 0] >= x0) & (tv[:, 0] <= x0 + 0.20)
            if m.any():
                rear_teal_max_span_m = max(rear_teal_max_span_m, float(tv[m, 1].max() - tv[m, 1].min()))
    rear_teal_max_span_m = round(rear_teal_max_span_m, 3)

    passed = (
        total_tris < 60000
        and shell_rep["components"] == 1
        and shell_rep["nonmanifold_edges"] == 0
        and oak_protrusions == 0
        and soffit_bleeds == 0
        and rear_teal_max_span_m <= 0.68
        and glass_rep["max_warp_mm"] < 0.5
        and louver_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and all(r["min_clearance_mm"] >= 10.0 for r in pv_rep)
    )
    report = dict(
        passed=passed,
        arch_triangles=total_tris,
        budget_limit=60000,
        shell=shell_rep,
        oak_floor_protrusions=oak_protrusions,
        soffit_bleed_faces=soffit_bleeds,
        rear_teal_max_span_m=rear_teal_max_span_m,
        glazing=glass_rep,
        louvers=louver_rep,
        pv_5_lods=pv_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
        room_probes=room_probes,
        wall_probes=wall_probes,
    )
    (folder / "patio-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
