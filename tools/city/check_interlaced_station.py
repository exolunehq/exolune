"""Comprehensive automated geometry, suspended-rail corridor clearance, 5-LOD PV, glazing,
interactive door, stair riser, walk-clearance, UV1, 1:1 human-scale auditor, and GPU-locked
Cycles BEFORE/AFTER 4-panel proof sheet renderer for `interlaced_station`.

Usage:
  Audit only:
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_interlaced_station.py
  Audit + 4-panel Cycles BEFORE/AFTER proof sheet (acquires shared .gpu.lock):
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_interlaced_station.py -- \
      --render-proofs --contact-sheet <path/to/interlaced_station_proof.png>
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import build_interlaced_station as bis
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/interlaced_station/master.glb"
)
LEGACY_SIZE_XY = (54.602, 43.306)

PRIMARY_FURNITURE = {
    "custom_dining_table",
    "custom_dining_chair",
    "custom_curved_sofa",
    "custom_platform_bed",
    "modern_arm_chair_01",
    "mid_century_lounge_chair",
    "coffee_table_round_01",
    "wooden_display_shelves_01",
    "modern_wooden_cabinet",
    "modern_coffee_table_01",
    "side_table_01",
}


# ---------------------------------------------------------------------------
# Exact 3D Triangle-vs-AABB Intersection (Akenine-Moller SAT) for Rail Corridor Audit!
# ---------------------------------------------------------------------------
def _tri_intersects_aabb(v0: np.ndarray, v1: np.ndarray, v2: np.ndarray,
                         bmin: np.ndarray, bmax: np.ndarray) -> bool:
    """Exact 3D triangle vs axis-aligned box intersection test (zero false negatives!)."""
    # Fast AABB rejection
    tmin = np.minimum(np.minimum(v0, v1), v2)
    tmax = np.maximum(np.maximum(v0, v1), v2)
    if np.any(tmax < bmin) or np.any(tmin > bmax):
        return False

    c = 0.5 * (bmin + bmax)
    e = 0.5 * (bmax - bmin)
    p0, p1, p2 = v0 - c, v1 - c, v2 - c
    f0, f1, f2 = p1 - p0, p2 - p1, p0 - p2

    # 9 edge-cross-axis tests
    for edge in (f0, f1, f2):
        ex, ey, ez = edge[0], edge[1], edge[2]
        for ax in (
            np.array([0.0, -ez, ey]),
            np.array([ez, 0.0, -ex]),
            np.array([-ey, ex, 0.0]),
        ):
            if np.dot(ax, ax) < 1e-12:
                continue
            q0, q1, q2 = float(np.dot(p0, ax)), float(np.dot(p1, ax)), float(np.dot(p2, ax))
            r = float(e[0] * abs(ax[0]) + e[1] * abs(ax[1]) + e[2] * abs(ax[2]))
            if min(q0, q1, q2) > r or max(q0, q1, q2) < -r:
                return False

    # Triangle normal plane test
    n = np.cross(f0, f1)
    if np.dot(n, n) > 1e-12:
        r = float(e[0] * abs(n[0]) + e[1] * abs(n[1]) + e[2] * abs(n[2]))
        d = float(np.dot(n, p0))
        if abs(d) > r:
            return False
    return True


def check_rail_corridor_clearance(arch_objs, prop_objs):
    """STRICT CONTRACT: ZERO mesh triangles and ZERO prop bounding boxes inside
    `|Y| <= 4.40 m, Z in [17.20, 23.85 m]` (all X)!
    """
    bmin = np.array([-1000.0, -bis.RAIL_Y_LIMIT, bis.RAIL_Z_LO], dtype="f8")
    bmax = np.array([ 1000.0,  bis.RAIL_Y_LIMIT, bis.RAIL_Z_HI], dtype="f8")

    mesh_hits = {}
    total_tri_hits = 0
    min_clearance_m = 999.0

    for obj in arch_objs:
        mesh = obj.data
        mesh.calc_loop_triangles()
        M = np.asarray(obj.matrix_world, dtype="f8")
        verts = np.empty((len(mesh.vertices), 3), dtype="f8")
        mesh.vertices.foreach_get("co", verts.ravel())
        wverts = verts @ M[:3, :3].T + M[:3, 3]
        tris = np.empty((len(mesh.loop_triangles), 3), dtype="i4")
        mesh.loop_triangles.foreach_get("vertices", tris.ravel())
        tpts = wverts[tris]  # (T, 3, 3)

        # Compute signed distance from vertices to rail corridor box (for margin diagnostics)
        dy = np.maximum(0.0, np.abs(wverts[:, 1]) - bis.RAIL_Y_LIMIT)
        dz = np.maximum(0.0, np.maximum(bis.RAIL_Z_LO - wverts[:, 2], wverts[:, 2] - bis.RAIL_Z_HI))
        dbox = np.hypot(dy, dz)
        if len(dbox):
            min_clearance_m = min(min_clearance_m, float(dbox.min()))

        # Vectorized AABB pre-filter in Y and Z
        ymin = tpts[:, :, 1].min(axis=1)
        ymax = tpts[:, :, 1].max(axis=1)
        zmin = tpts[:, :, 2].min(axis=1)
        zmax = tpts[:, :, 2].max(axis=1)
        cand = np.flatnonzero((ymax >= -bis.RAIL_Y_LIMIT) & (ymin <= bis.RAIL_Y_LIMIT)
                              & (zmax >= bis.RAIL_Z_LO) & (zmin <= bis.RAIL_Z_HI))
        hits = 0
        for idx in cand:
            if _tri_intersects_aabb(tpts[idx, 0], tpts[idx, 1], tpts[idx, 2], bmin, bmax):
                hits += 1
        if hits:
            mesh_hits[obj.name] = hits
            total_tri_hits += hits

    prop_hits = []
    for obj in prop_objs:
        M = obj.matrix_world
        corners = np.array([M @ Vector(c) for c in obj.bound_box], dtype="f8")
        pmin, pmax = corners.min(axis=0), corners.max(axis=0)
        if (pmax[1] >= -bis.RAIL_Y_LIMIT and pmin[1] <= bis.RAIL_Y_LIMIT
                and pmax[2] >= bis.RAIL_Z_LO and pmin[2] <= bis.RAIL_Z_HI):
            prop_hits.append(dict(name=obj.name, min=np.round(pmin, 3).tolist(), max=np.round(pmax, 3).tolist()))

    return dict(
        corridor_y=[-bis.RAIL_Y_LIMIT, bis.RAIL_Y_LIMIT],
        corridor_z=[bis.RAIL_Z_LO, bis.RAIL_Z_HI],
        mesh_triangle_intersections=total_tri_hits,
        mesh_hits_by_object=mesh_hits,
        prop_aabb_intersections=len(prop_hits),
        prop_hits=prop_hits[:10],
        min_vertex_margin_m=round(min_clearance_m, 3),
        passed=(total_tri_hits == 0 and len(prop_hits) == 0),
    )


def check_bounds_and_datum(arch_objs):
    pts = np.concatenate([
        np.array([o.matrix_world @ v.co for v in o.data.vertices], dtype="f8")
        for o in arch_objs if len(o.data.vertices) > 0
    ], axis=0)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    dx, dy, dz = float(hi[0] - lo[0]), float(hi[1] - lo[1]), float(hi[2] - lo[2])
    dx_pct = 100.0 * (dx - LEGACY_SIZE_XY[0]) / LEGACY_SIZE_XY[0]
    dy_pct = 100.0 * (dy - LEGACY_SIZE_XY[1]) / LEGACY_SIZE_XY[1]
    ok = bool(
        abs(lo[2]) <= 0.005
        and (29.70 <= hi[2] <= 30.30)
        and abs(dx_pct) <= 4.0
        and abs(dy_pct) <= 4.0
    )
    return dict(
        bounds_min=np.round(lo, 4).tolist(),
        bounds_max=np.round(hi, 4).tolist(),
        size_m=[round(dx, 3), round(dy, 3), round(dz, 3)],
        dx_vs_legacy_pct=round(dx_pct, 2),
        dy_vs_legacy_pct=round(dy_pct, 2),
        lo_z_exact_zero=bool(abs(lo[2]) <= 0.005),
        hi_z_in_range=bool(29.70 <= hi[2] <= 30.30),
        passed=ok,
    )


def check_shell(shell_obj, arch_objs):
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()
    shell_obj.data.calc_loop_triangles()

    shell_mat_names = {m.name for m in shell_obj.data.materials if m}
    sharing = [
        o.name for o in arch_objs
        if o != shell_obj and any(m and m.name in shell_mat_names for m in o.data.materials)
    ]
    return dict(
        triangles=len(shell_obj.data.loop_triangles),
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
        exclusive_material_slot=(len(sharing) == 0),
        material_sharers=sharing,
        passed=(nonmanifold == 0 and boundary == 0 and len(sharing) == 0),
    )


def check_glazing_planarity(glass_objs):
    max_warp_mm = 0.0
    quads = 0
    for glass_obj in glass_objs:
        mesh = glass_obj.data
        for poly in mesh.polygons:
            if len(poly.vertices) == 4:
                quads += 1
                pts = [mesh.vertices[vi].co for vi in poly.vertices]
                n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                if n.length > 1e-8:
                    n.normalize()
                    max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4), passed=(quads > 0 and max_warp_mm < 0.5))


def check_pv_5_lods(shell_obj, laminate_spec):
    ratios = [1.0, 0.60, 0.30, 0.12, 0.045]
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
        lod_errors = []
        for field in laminate_spec["fields"]:
            try:
                _, _, _, rep = roof_laminate.construct(field, level, tree, roof)
                field_reps.append(rep)
            except Exception as exc:
                lod_errors.append(f"{field.get('name', '?')}: {exc}")
        bpy.data.objects.remove(dup, do_unlink=True)
        lod_results.append(dict(
            lod=level,
            fields=len(field_reps),
            errors=lod_errors,
            min_clearance_mm=round(min(r["clearance_guaranteed_m"] for r in field_reps) * 1000.0, 2) if field_reps else 0.0,
            max_correction_mm=round(max(r["correction_m"] for r in field_reps) * 1000.0, 2) if field_reps else 999.0,
            total_pv_tris=sum(r["triangles"] for r in field_reps),
        ))
    return lod_results


def check_doors(folder: Path):
    dp = folder / "doors.json"
    if not dp.is_file():
        return dict(count=0, passed=False, error="Missing doors.json")
    doc = json.loads(dp.read_text(encoding="utf8"))
    doors = doc.get("doors", [])
    issues = []
    for d in doors:
        glb = Path(d["glb"])
        if not glb.is_file():
            issues.append(f"{d['id']}: missing GLB")
            continue
        if d.get("glb_sha256") != hst.sha256_file(glb):
            issues.append(f"{d['id']}: GLB sha256 mismatch")
        zr = d.get("z_range", [0, 0])
        h = zr[1] - zr[0]
        if not (2.15 <= h <= 2.40):
            issues.append(f"{d['id']}: height {h:.3f} m outside [2.15, 2.40]")
    return dict(
        count=len(doors),
        ids=[d["id"] for d in doors],
        issues=issues,
        passed=(len(doors) >= 4 and not issues),
    )


def check_stairs():
    ext_riser = round((bis.FLOOR_L2_Z - bis.PLAZA_Z) / bis.EXT_STAIR_RISERS, 4)
    int_riser = round((bis.OVERLOOK_Z - bis.FLOOR_L2_Z) / bis.INT_STAIR_RISERS, 4)
    plaza_curb = round(bis.PLAZA_Z - bis.GROUND_Z, 4)
    max_r = max(ext_riser, int_riser, plaza_curb)
    return dict(
        plaza_curb_m=plaza_curb,
        exterior_stair_riser_m=ext_riser,
        mezzanine_stair_riser_m=int_riser,
        max_step_m=max_r,
        passed=(max_r <= 0.165),
    )


def check_walk_spec_clearance(folder: Path):
    col_p = folder / "collision.json"
    spec_p = folder / "walk_spec.json"
    if not col_p.is_file() or not spec_p.is_file():
        return dict(checked=False, passed=False, error="Missing collision.json or walk_spec.json")
    col = json.loads(col_p.read_text(encoding="utf8"))
    spec = json.loads(spec_p.read_text(encoding="utf8"))
    wall_tris = col.get("wall_triangles", [])
    walk_tris = col.get("walk_triangles", [])
    if not wall_tris or not walk_tris:
        return dict(checked=True, passed=False, error="Empty collision triangles")

    spec_contract_ok = (
        spec.get("instances") == [0]
        and all(rt.get("prepend_access") is False for rt in spec.get("routes", []))
        and len(spec.get("door_checks", [])) >= 4
    )

    def build_bvh(tris):
        verts, faces = [], []
        for tri in tris:
            base = len(verts)
            verts.extend(tri)
            faces.append((base, base + 1, base + 2))
        return BVHTree.FromPolygons(verts, faces, all_triangles=True)

    wall_bvh = build_bvh(wall_tris)
    walk_bvh = build_bvh(walk_tris)

    min_clear = 999.0
    worst_pt = None
    tight_spots = []
    missing_floor = []
    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            steps = max(2, int(math.ceil(seg_len / 0.25)))
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.45)), Vector((0, 0, -1)), 0.90)[0]
                if fh is None:
                    missing_floor.append([round(p.x, 2), round(p.y, 2), round(p.z, 2)])
                pt_min = 999.0
                for dz in (0.45, 0.95, 1.45):
                    probe = Vector((p.x, p.y, p.z + dz))
                    hit = wall_bvh.find_nearest(probe, 2.0)[0]
                    if hit is not None:
                        d_xy = math.hypot(hit.x - p.x, hit.y - p.y)
                        if abs(hit.z - probe.z) < 0.28 and d_xy < pt_min:
                            pt_min = d_xy
                if pt_min < min_clear:
                    min_clear = pt_min
                    worst_pt = [round(p.x, 3), round(p.y, 3), round(p.z, 3)]
                if pt_min < 0.42 and len(tight_spots) < 12:
                    tight_spots.append(dict(route=rt["name"], pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)], clear_m=round(pt_min, 3)))

    barriers_ok, failed_barriers = 0, []
    for bar in spec.get("barriers", []):
        f, t = Vector(bar["from"]), Vector(bar["to"])
        d = t - f
        blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.45, 0.85, 1.35)
        )
        if blocked:
            barriers_ok += 1
        else:
            failed_barriers.append(bar.get("name", "?"))

    return dict(
        checked=True,
        spec_contract_ok=spec_contract_ok,
        walk_triangles=len(walk_tris),
        wall_triangles=len(wall_tris),
        min_wall_clearance_m=round(min_clear, 3),
        worst_point=worst_pt,
        tight_spots=tight_spots,
        missing_floor_samples=len(missing_floor),
        missing_floor_examples=missing_floor[:6],
        barriers_blocked=barriers_ok,
        barriers_total=len(spec.get("barriers", [])),
        failed_barriers=failed_barriers,
        passed=(spec_contract_ok and min_clear >= 0.35 and not missing_floor and barriers_ok == len(spec.get("barriers", []))),
    )


def check_human_scale(folder: Path):
    deps = bpy.context.evaluated_depsgraph_get()
    slabs = bpy.data.objects.get("concourse_structural_slabs")
    slabs_bvh = BVHTree.FromObject(slabs, deps) if slabs else None

    ceiling_probes = {}
    for label, x, y, fz in [
        ("west_wing_center", -12.0, 0.0, bis.FLOOR_L2_Z),
        ("east_wing_west",     6.8, 0.0, bis.FLOOR_L2_Z),
        ("east_wing_east",    14.6, 0.0, bis.FLOOR_L2_Z),
        ("central_bridge",    -2.0, 0.0, bis.FLOOR_L2_Z),
    ]:
        h = slabs_bvh.ray_cast(Vector((x, y, fz + 1.2)), Vector((0, 0, 1)), 6.0)[0] if slabs_bvh else None
        clear_h = round(h.z - fz, 3) if h is not None else None
        ceiling_probes[label] = dict(xy=[x, y], floor_z=fz, ceil_z=round(h.z, 3) if h else None, clear_height_m=clear_h)
    ceilings_ok = all(r["clear_height_m"] is not None and r["clear_height_m"] >= 3.20 for r in ceiling_probes.values())

    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(ceilings_ok=ceilings_ok, ceiling_probes=ceiling_probes, props_checked=False, passed=ceilings_ok)

    placements = json.loads(props_path.read_text(encoding="utf8")).get("placements", [])
    inst_objs = {}
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and o.name.startswith("prop_"):
            idx = int(o.name.split("_")[1])
            inst_objs.setdefault(idx, []).append(o)

    primary_scales, primary_violations = [], []
    lamp_reports, lamp_violations = [], []
    for idx, item in enumerate(placements):
        pid, sc = item["prop"], float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if not (0.94 <= sc <= 1.08):
                primary_violations.append(dict(index=idx, prop=pid, scale=sc))
        if pid == "modern_ceiling_lamp_01":
            x, y, z_pos = map(float, item["pos"])
            if idx in inst_objs:
                pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in inst_objs[idx]], axis=0)
                z_bot, z_top = float(pts[:, 2].min()), float(pts[:, 2].max())
            else:
                z_bot, z_top = z_pos - 0.9515515 * sc, z_pos
            clear_m = z_bot - bis.FLOOR_L2_Z
            top_out = slabs_bvh.ray_cast(Vector((x, y, bis.ROOF_L2_TOP_Z + 1.5)), Vector((0, 0, -1)), 3.0)[0] if slabs_bvh else None
            cover = (top_out.z - z_top) if top_out is not None else -1.0
            ok = (clear_m >= 2.35) and (cover >= 0.10) and (0.94 <= sc <= 1.04)
            rec = dict(index=idx, xy=[round(x, 2), round(y, 2)], scale=round(sc, 3),
                       bottom_above_floor_m=round(clear_m, 3), roof_cover_m=round(cover, 3), passed=ok)
            lamp_reports.append(rec)
            if not ok:
                lamp_violations.append(rec)

    return dict(
        ceilings_ok=ceilings_ok,
        ceiling_probes=ceiling_probes,
        props_checked=True,
        total_props=len(placements),
        primary_furniture_count=len(primary_scales),
        primary_furniture_violations=primary_violations,
        pendant_lamps=lamp_reports,
        pendant_violations=lamp_violations,
        passed=(ceilings_ok and bool(primary_scales) and not primary_violations and bool(lamp_reports) and not lamp_violations),
    )


# ---------------------------------------------------------------------------
# Cycles OPTIX 4-Panel BEFORE vs AFTER Proof Renderer (acquires shared .gpu.lock!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=960, height=540, samples=48):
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
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_world_and_ground(scene):
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=240.0)
    gm = bpy.data.meshes.new("_ProofGround")
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new("_ProofGround", gm)
    ground.location = (0.0, 0.0, -0.015)
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_ProofLawn")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.5
    noise.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.055, 0.095, 0.036, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.145, 0.205, 0.070, 1.0)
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
    sky.sun_rotation = math.radians(144.0)
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
    return sky, bg


def setup_after_shaders_and_lights(scene):
    solar = bpy.data.materials.get("solar")
    if solar and solar.node_tree:
        nt = solar.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs and not any(n.type == "TEX_IMAGE" for n in nt.nodes):
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = rf.pv_cells()
            nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
            bs.inputs["Metallic"].default_value = 0.38
            bs.inputs["Roughness"].default_value = 0.18
            if "Coat Weight" in bs.inputs:
                bs.inputs["Coat Weight"].default_value = 0.30
                bs.inputs["Coat Roughness"].default_value = 0.10

    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.85, 0.95, 0.96, 1.0)
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.0
            bs.inputs["Roughness"].default_value = 0.03
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.90, 0.96, 0.97, 1.0)
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.18
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.05
            mr.inputs["To Max"].default_value = 0.36
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Cycles-only crisp glowing cyan FIDS departure board texture (matching native CityPixel role=20!)
    fids = bpy.data.materials.get("fids_screen")
    if fids and fids.node_tree:
        nt = fids.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs and not any(n.type == "TEX_IMAGE" for n in nt.nodes):
            fw, fh = 512, 256
            img = bpy.data.images.new("_FidsHUD", width=fw, height=fh, alpha=True)
            arr = np.zeros((fh, fw, 4), dtype=np.float32)
            arr[:, :, 0] = 0.015
            arr[:, :, 1] = 0.085
            arr[:, :, 2] = 0.110
            arr[:, :, 3] = 1.0
            # Top glowing cyan station header bar
            arr[fh - 42:fh - 12, 16:fw - 16, :3] = (0.14, 0.85, 0.80)
            # 6 clean transit departure schedule rows with status pill dots
            for r in range(6):
                y0 = 24 + r * 30
                arr[y0:y0 + 2, 18:fw - 18, :3] = (0.06, 0.36, 0.40)
                arr[y0 + 7:y0 + 18, 22:52, :3] = (0.20, 0.95, 0.86) if r % 2 == 0 else (0.95, 0.72, 0.28)
                arr[y0 + 9:y0 + 16, 66:245, :3] = (0.55, 0.96, 0.94)
                arr[y0 + 9:y0 + 16, 275:365, :3] = (0.25, 0.84, 0.82)
                arr[y0 + 9:y0 + 16, 395:485, :3] = (0.98, 0.82, 0.44)
            img.pixels.foreach_set(arr.ravel())
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = img
            nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
            nt.links.new(tex.outputs["Color"], bs.inputs["Emission Color"])
            bs.inputs["Emission Strength"].default_value = 3.2

    # Warm practical station lighting inside both glazed wings, elevator tower & bathing golden slatted wing soffits!
    for title, pos, watts, rad in [
        ("Elev_G",   (bis.ELEV_CX, bis.ELEV_CY, 2.60), 1600, 0.90),
        ("Elev_L2",  (bis.ELEV_CX, bis.ELEV_CY, bis.FLOOR_L2_Z + 2.80), 1600, 0.90),
        ("West_L2",  (-12.20, 0.00, bis.CEIL_L2_Z - 0.90), 5500, 1.80),
        ("East1_L2", (  6.80, 0.00, bis.CEIL_L2_Z - 0.90), 6200, 1.80),
        ("East2_L2", ( 14.80, 0.00, bis.CEIL_L2_Z - 0.90), 6200, 1.80),
        ("Bridge",   ( -2.00, 0.00, bis.CEIL_L2_Z - 0.90), 3200, 1.40),
        ("Wing_W",   (-16.20, -3.50, 22.60), 7500, 2.60),
        ("Wing_E1",  ( 11.80, -3.50, 24.00), 8500, 2.80),
        ("Wing_E2",  ( 20.00, -1.80, 25.00), 7000, 2.40),
        ("Vor_Glow", (  0.20, -7.80, 20.00), 3800, 1.60),
        ("Plaza_E",  ( 11.80,  0.00,  5.60), 1800, 1.60),
    ]:
        ld = bpy.data.lights.new(title, "POINT")
        ld.energy = watts
        ld.shadow_soft_size = rad
        ld.color = (1.0, 0.66, 0.30)
        lo = bpy.data.objects.new(title, ld)
        lo.location = pos
        lo.visible_glossy = False
        lo.visible_transmission = False
        scene.collection.objects.link(lo)


def shoot_cam(scene, cam, sky, bg, pos, target, lens, sun_el, sun_rot, exposure, out_path: Path):
    cam.location = Vector(pos)
    direction = Vector(target) - Vector(pos)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    sky.sun_elevation = math.radians(sun_el)
    sky.sun_rotation = math.radians(sun_rot)
    bg.inputs["Strength"].default_value = 0.28 if sun_el < 6.0 else 0.75
    scene.view_settings.exposure = exposure
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_proof_contact_sheet(blend_path: Path, legacy_glb: Path, sheet_path: Path, width=960, height=540, samples=48):
    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    eye_l2 = round(bis.FLOOR_L2_Z + 1.68, 3)

    with bis.gpu_lock(bis.GPU_LOCK_PATH, owner="e2-interlaced-station"):
        # 1. AFTER shots from furnished maison.blend (3 hero views for the 4-panel sheet!)
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        sky, bg = setup_world_and_ground(scene)
        setup_after_shaders_and_lights(scene)
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Temporarily import the 4 interactive doors (closed) so exterior & interior shots show them cleanly!
        doors_doc = json.loads((blend_path.parent / "doors.json").read_text(encoding="utf8"))
        for d in doors_doc.get("doors", []):
            before = set(scene.objects)
            bpy.ops.import_scene.gltf(filepath=d["glb"])
            new_objs = [o for o in scene.objects if o not in before]
            piv = Vector(d["pivot"])
            yaw = math.radians(d["closed_yaw_deg"])
            for o in new_objs:
                o.location = piv
                o.rotation_euler = (0.0, 0.0, yaw)
                for slot in o.material_slots:
                    if slot.material and slot.material.name.startswith("arch_glass"):
                        slot.material = bpy.data.materials.get("arch_glass", slot.material)

        after_shots = [
            ("02_after_hero_3q",   "AFTER AAA · Hero Front 3/4 (Twin PV Wings, Voronoi & Glazed Pods)",
             (-14.5, -66.0, 17.5), (1.0, 0.0, 14.2), 34, 18.0, 148.0, -1.15),
            ("03_after_aerial_rail", "AFTER AAA · Aerial 3/4 & Open Suspended-Rail Tunnel Clearance",
             (48.0, -48.0, 34.0), (0.0, 0.0, 15.0), 30, 22.0, 138.0, -1.25),
            ("04_after_interior_l2", "AFTER AAA · East Glazed Concourse Interior (FIDS, Lounge & Balcony)",
             (2.8, -1.8, eye_l2), (14.5, -1.5, eye_l2 - 0.30), 22, 16.0, 142.0, -0.45),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, rot, exp in after_shots:
            p_out = proofs_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

        # 2. BEFORE shot from legacy delivery-04 master.glb (matching exact Hero Front 3/4 angle!)
        hst.clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=32)
        sky, bg = setup_world_and_ground(scene)
        cam_data = bpy.data.cameras.new("_BeforeCam")
        cam = bpy.data.objects.new("_BeforeCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        p_bef = proofs_dir / "01_before_hero_3q.png"
        shoot_cam(
            scene, cam, sky, bg,
            (-14.5, -66.0, 17.5), (1.0, 0.0, 14.2), 34, 18.0, 148.0, -1.15, p_bef,
        )
        rendered["01_before_hero_3q"] = (p_bef, "BEFORE (Legacy Tripo) · Solid Blob, Rail Corridor Collision, No Interior")

    # Compose crisp 2x2 4-panel labeled contact sheet via system Python PIL
    order = [
        "01_before_hero_3q", "02_after_hero_3q",
        "03_after_aerial_rail", "04_after_interior_l2",
    ]
    manifest = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order]
    stitch_code = (
        "import json, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, tw, th = json.loads(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])\n"
        "bh, cols, rows = 38, 2, 2\n"
        "canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (18, 22, 26))\n"
        "draw = ImageDraw.Draw(canvas)\n"
        "for idx, it in enumerate(items):\n"
        "    r_i, c_i = divmod(idx, cols)\n"
        "    x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "    im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "    canvas.paste(im, (x0, y0 + bh))\n"
        "    bg = (120, 36, 36) if 'BEFORE' in it['label'] else (20, 96, 86)\n"
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=bg)\n"
        "    draw.text((x0 + 14, y0 + 12), it['label'], fill=(246, 249, 250))\n"
        "canvas.save(out_p)\n"
    )
    subprocess.run(
        ["python", "-c", stitch_code, json.dumps(manifest), str(sheet_path), str(width), str(height)],
        check=True,
    )
    print(f"SAVED 4-PANEL PROOF SHEET -> {sheet_path}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-proofs", action="store_true")
    p.add_argument("--contact-sheet", type=Path, default=None)
    p.add_argument("--legacy-glb", type=Path, default=LEGACY_MASTER_DEFAULT)
    p.add_argument("--samples", type=int, default=48)
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    prop_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.name.startswith("prop_")]

    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Tripo_Carved_Shell"]
    glass_objs = [
        bpy.data.objects[nm] for nm in ("architectural_glass", "balustrade_glass", "exterior_stair_glass", "mezzanine_stair_glass")
        if nm in bpy.data.objects
    ]

    bounds_rep = check_bounds_and_datum(arch_objs)
    rail_rep = check_rail_corridor_clearance(arch_objs, prop_objs)
    shell_rep = check_shell(shell, arch_objs)
    glass_rep = check_glazing_planarity(glass_objs)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    door_rep = check_doors(folder)
    stair_rep = check_stairs()
    walk_rep = check_walk_spec_clearance(folder)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    human_scale_rep = check_human_scale(folder)

    passed = (
        total_tris <= 59000
        and bounds_rep["passed"]
        and rail_rep["passed"]
        and shell_rep["passed"]
        and glass_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and all(not r.get("errors") and r["min_clearance_mm"] >= 13.0 for r in pv_rep)
        and door_rep["passed"]
        and stair_rep["passed"]
        and walk_rep["passed"]
        and human_scale_rep["passed"]
    )

    report = dict(
        passed=passed,
        arch_triangles=total_tris,
        budget_limit=59000,
        tripo_source_sha256_ok=(meta.get("tripo_source_sha256") == bis.REQUIRED_TRIPO_SHA256),
        bounds_and_datum=bounds_rep,
        rail_corridor_clearance=rail_rep,
        shell=shell_rep,
        glazing=glass_rep,
        pv_5_lods=pv_rep,
        doors=door_rep,
        stairs=stair_rep,
        walk_clearance=walk_rep,
        human_scale=human_scale_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
    )
    def _jdef(o):
        if isinstance(o, np.bool_):
            return bool(o)
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return float(o)
        raise TypeError(f"Not JSON serializable: {type(o)}")

    (folder / "station-audit.json").write_text(json.dumps(report, indent=2, default=_jdef) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2, default=_jdef), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "interlaced_station_proof.png")
        render_proof_contact_sheet(blend_path, args.legacy_glb, sheet, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
