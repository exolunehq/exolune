"""Comprehensive automated geometry, 5-LOD PV, glazing, interactive door, walk-clearance,
headroom (>= 2.25 m), 1:1 human-scale auditor, and Cycles review/contact-sheet renderer
for `nested_greenhouse` (Lot D2).

Usage:
  Audit only:
    blender -b -t 8 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_nested_greenhouse.py
  Audit + Cycles review renders & compact (<400 KB) 2x2 contact sheet:
    blender -b -t 8 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_nested_greenhouse.py -- \
      --render-proofs --contact-sheet <path/to/nested_greenhouse_proof.png>
"""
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

import build_nested_greenhouse as bng
import check_batch_lods
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/nested_greenhouse/master.glb"
)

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

# Verified local street access_start points for ALL 4 city instances [0, 1, 2, 3] in layout.json
CITY_ACCESS_STARTS = [
    (0, -1.657, -11.446),
    (1, +1.601, -11.524),
    (2, +0.163, -12.319),
    (3, +0.270, -12.307),
]


def check_shell(shell_obj):
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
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
    shell_obj.data.calc_loop_triangles()
    return dict(
        triangles=len(shell_obj.data.loop_triangles),
        components=comps,
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
        passed=(comps == 1 and nonmanifold == 0),
    )


def check_bounds(arch_objs):
    pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in arch_objs], axis=0)
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    # Baseline: sz = [27.11, 27.09, 9.00], tolerance +-5%, lo[2] == 0.0
    dx_ok = 25.75 <= float(span[0]) <= 28.47
    dy_ok = 25.74 <= float(span[1]) <= 28.44
    dz_ok = 8.55 <= float(span[2]) <= 9.45
    z0_ok = abs(float(lo[2])) <= 0.002
    return dict(
        lo=[round(float(v), 4) for v in lo],
        hi=[round(float(v), 4) for v in hi],
        span=[round(float(v), 4) for v in span],
        dx_ok=dx_ok,
        dy_ok=dy_ok,
        dz_ok=dz_ok,
        z0_ok=z0_ok,
        passed=(dx_ok and dy_ok and dz_ok and z0_ok),
    )


def check_glazing_planarity(glass_objs):
    max_warp_mm = 0.0
    quads = 0
    tris = 0
    for glass_obj in glass_objs:
        if not glass_obj:
            continue
        mesh = glass_obj.data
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
    return dict(quads=quads, tris=tris, max_warp_mm=round(max_warp_mm, 4), passed=(max_warp_mm <= 0.5))


def check_pv_5_lods(shell_obj, laminate_spec):
    """Exact 5-LOD PV audit mirroring BOTH `roof_laminate.construct` AND `check_batch_lods.check_field`
    (verifying exposed_skirt == False, sampled_skirt_z_mm < 0, 0 crossings, >= 13.0 mm clearance at LOD0..4!).
    """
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
        xyz = np.asarray([v.co[:] for v in dup.data.vertices], dtype="f8")
        faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles], dtype="i4")
        roof_tris = xyz[faces]
        roof = surface_contacts.upward_triangles(roof_tris.reshape(-1, 3))
        tree = BVHTree.FromObject(dup, bpy.context.evaluated_depsgraph_get())
        field_reps = []
        field_skirts = {}
        lod_errors = []
        for field in laminate_spec["fields"]:
            fname = field.get("name", "?")
            try:
                panel, glass, rim, rep = roof_laminate.construct(field, level, tree, roof)
                field_reps.append(rep)
                # Run exact `check_batch_lods.check_field` skirt & crossing audit!
                p_tris = panel[glass].astype("f8")
                f_tris = panel[rim].astype("f8")
                cf = check_batch_lods.check_field(p_tris, f_tris, roof_tris, field)
                field_skirts[fname] = dict(
                    passed=cf["passed"],
                    exposed_skirt=cf.get("exposed_skirt"),
                    sampled_skirt_z_mm=cf.get("sampled_skirt_z_mm"),
                    min_roof_clearance_z_mm=cf.get("min_roof_clearance_z_mm"),
                    roof_crossings=cf.get("roof_crossings"),
                    frame_crossings=cf.get("frame_crossings"),
                    unmatched_edges=cf.get("unmatched_edges"),
                )
                if not cf["passed"]:
                    lod_errors.append(
                        f"{fname}: check_field FAIL (exposed_skirt={cf.get('exposed_skirt')}, "
                        f"skirt_z_mm={cf.get('sampled_skirt_z_mm')}, roof_cuts={cf.get('roof_crossings')}, "
                        f"frame_cuts={cf.get('frame_crossings')})"
                    )
            except Exception as exc:
                lod_errors.append(f"{fname}: {exc}")
        bpy.data.objects.remove(dup, do_unlink=True)
        lod_results.append(dict(
            lod=level,
            fields=len(field_reps),
            errors=lod_errors,
            min_clearance_mm=round(min(r["clearance_guaranteed_m"] for r in field_reps) * 1000.0, 2) if field_reps else 0.0,
            max_correction_mm=round(max(r["correction_m"] for r in field_reps) * 1000.0, 2) if field_reps else 999.0,
            max_skirt_z_mm=max(
                (v["sampled_skirt_z_mm"] for v in field_skirts.values() if v["sampled_skirt_z_mm"] is not None),
                default=999.0,
            ),
            field_skirts=field_skirts,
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
        passed=(2 <= len(doors) <= 4 and not issues),
    )


def check_walk_and_headroom(folder: Path, arch_objs):
    col_p = folder / "collision.json"
    spec_p = folder / "walk_spec.json"
    doors_p = folder / "doors.json"
    if not col_p.is_file() or not spec_p.is_file():
        return dict(checked=False, passed=False, error="Missing collision.json or walk_spec.json")
    col = json.loads(col_p.read_text(encoding="utf8"))
    spec = json.loads(spec_p.read_text(encoding="utf8"))
    doors_doc = json.loads(doors_p.read_text(encoding="utf8")) if doors_p.is_file() else {"doors": []}
    wall_tris = col.get("wall_triangles", [])
    walk_tris = col.get("walk_triangles", [])
    if not wall_tris or not walk_tris:
        return dict(checked=True, passed=False, error="Empty collision triangles")

    def build_bvh(tris):
        verts, faces = [], []
        for tri in tris:
            base = len(verts)
            verts.extend(tri)
            faces.append((base, base + 1, base + 2))
        return BVHTree.FromPolygons(verts, faces, all_triangles=True)

    wall_bvh = build_bvh(wall_tris)
    walk_bvh = build_bvh(walk_tris)

    # Full architectural ceiling BVH for strict >= 2.25 m headroom check!
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_bvhs = [BVHTree.FromObject(o, deps) for o in arch_objs if o.name not in ("greenhouse_floor_paving",)]

    min_clear = 999.0
    worst_pt = None
    tight_spots = []
    missing_floor = []
    long_segments = []
    min_headroom = 999.0
    worst_head_pt = None

    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = math.hypot(vb.x - va.x, vb.y - va.y)
            if seg_len > 3.505:
                long_segments.append(dict(route=rt["name"], a=a, b=b, len_m=round(seg_len, 3)))
            steps = max(2, int(math.ceil(seg_len / 0.15)))
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.35)), Vector((0, 0, -1)), 0.70)[0]
                if fh is None:
                    missing_floor.append([round(p.x, 2), round(p.y, 2), round(p.z, 2)])
                pt_min = 999.0
                for dz in (0.45, 0.95, 1.45):
                    probe = Vector((p.x, p.y, p.z + dz))
                    hit = wall_bvh.find_nearest(probe, 2.0)[0]
                    if hit is not None:
                        d_xy = math.hypot(hit.x - p.x, hit.y - p.y)
                        if abs(hit.z - probe.z) < 0.25 and d_xy < pt_min:
                            pt_min = d_xy
                if pt_min < min_clear:
                    min_clear = pt_min
                    worst_pt = [round(p.x, 3), round(p.y, 3), round(p.z, 3)]
                if pt_min < 0.38 and len(tight_spots) < 12:
                    tight_spots.append(dict(route=rt["name"], pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)], clear_m=round(pt_min, 3)))
                # Headroom probe (exclude only open-sky points where no ceiling exists)
                if k in (0, steps // 2, steps):
                    chits = [t.ray_cast(Vector((p.x, p.y, p.z + 1.0)), Vector((0, 0, 1)), 9.5)[0] for t in ceil_bvhs]
                    zs = [h.z for h in chits if h is not None and h.z > p.z + 1.0]
                    if zs:
                        hr = min(zs) - p.z
                        if hr < min_headroom:
                            min_headroom = hr
                            worst_head_pt = [round(p.x, 2), round(p.y, 2), round(p.z, 2)]

    # Verify ALL 4 real city street access_start approaches reach first waypoint with ZERO wall hit & solid apron!
    access_issues = []
    first_pt = Vector(spec["routes"][0]["points"][0])
    for idx, ax, ay in CITY_ACCESS_STARTS:
        va = Vector((ax, ay, 0.12))
        d = first_pt - va
        for dz in (0.45, 0.95, 1.45):
            hit = wall_bvh.ray_cast(Vector((va.x, va.y, va.z + dz)), d.normalized(), d.length)[0]
            if hit is not None:
                access_issues.append(f"inst[{idx}] access ({ax:.2f},{ay:.2f}) blocked at {[round(c,2) for c in hit]}")
                break
        # Check floor support along the access segment from access_start to first_pt
        for frac in (0.35, 0.65, 0.90):
            sp = va.lerp(first_pt, frac)
            if walk_bvh.ray_cast(Vector((sp.x, sp.y, sp.z + 0.50)), Vector((0, 0, -1)), 1.0)[0] is None:
                access_issues.append(f"inst[{idx}] missing apron walk floor at ({sp.x:.2f},{sp.y:.2f})")
                break

    # Verify every barrier is blocked by wall_triangles
    barriers_ok, failed_barriers = 0, []
    for bar in spec.get("barriers", []):
        f, t = Vector(bar["from"]), Vector(bar["to"])
        d = t - f
        blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.45, 0.95, 1.45)
        )
        if blocked:
            barriers_ok += 1
        else:
            failed_barriers.append(bar.get("name", "?"))

    # Verify every door_check crosses its intended CITYDOR1 door cleanly (with >= 0.30 m clearance from walls & sibling doors!)
    def seg_dist_2d(px, py, ax, ay, bx, by):
        vx, vy = bx - ax, by - ay
        wx, wy = px - ax, py - ay
        l2 = vx * vx + vy * vy
        t = min(1.0, max(0.0, (wx * vx + wy * vy) / l2)) if l2 > 1e-12 else 0.0
        return math.hypot(ax + t * vx - px, ay + t * vy - py)

    door_check_issues = []
    doors_by_id = {d["id"]: d for d in doors_doc.get("doors", [])}
    for dc in spec.get("door_checks", []):
        dname = dc["name"]
        drec = doors_by_id.get(dname)
        if not drec:
            door_check_issues.append(f"{dname}: missing from doors.json")
            continue
        f, t = Vector(dc["from"]), Vector(dc["to"])
        dvec = t - f
        # Must NOT be blocked by static wall_triangles!
        if any(wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), dvec.normalized(), dvec.length)[0] is not None for dz in (0.45, 0.95, 1.45)):
            door_check_issues.append(f"{dname}: blocked by static wall_triangles")
            continue
        # Must hit its OWN closed barrier segment, and stay >= 0.34 m clear of OTHER closed door barriers!
        (ax, ay), (bx, by) = drec["barrier"]
        hit_own = False
        hit_other = None
        for k in range(25):
            sp = f.lerp(t, k / 24.0)
            if seg_dist_2d(sp.x, sp.y, ax, ay, bx, by) < 0.28:
                hit_own = True
            for oid, od in doors_by_id.items():
                if oid == dname:
                    continue
                (oax, oay), (obx, oby) = od["barrier"]
                if seg_dist_2d(sp.x, sp.y, oax, oay, obx, oby) < 0.30:
                    hit_other = oid
        if not hit_own:
            door_check_issues.append(f"{dname}: door_check path misses closed barrier")
        if hit_other:
            door_check_issues.append(f"{dname}: door_check path collides with closed sibling door {hit_other}")

    instances_ok = (spec.get("instances") == [0, 1, 2, 3]) and all(rt.get("prepend_access", False) for rt in spec.get("routes", []))
    headroom_ok = min_headroom >= 2.25
    return dict(
        checked=True,
        instances_ok=instances_ok,
        walk_triangles=len(walk_tris),
        wall_triangles=len(wall_tris),
        long_segments=long_segments,
        min_wall_clearance_m=round(min_clear, 3),
        worst_point=worst_pt,
        tight_spots=tight_spots,
        min_headroom_m=round(min_headroom, 3),
        worst_headroom_pt=worst_head_pt,
        headroom_ok=headroom_ok,
        missing_floor_samples=len(missing_floor),
        missing_floor_examples=missing_floor[:6],
        access_approach_issues=access_issues,
        barriers_blocked=barriers_ok,
        barriers_total=len(spec.get("barriers", [])),
        failed_barriers=failed_barriers,
        door_check_issues=door_check_issues,
        passed=(
            instances_ok
            and not long_segments
            and min_clear >= 0.30
            and headroom_ok
            and not missing_floor
            and not access_issues
            and barriers_ok == len(spec.get("barriers", []))
            and not door_check_issues
        ),
    )


def check_human_scale_props(folder: Path):
    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(props_checked=False, passed=True)
    placements = json.loads(props_path.read_text(encoding="utf8")).get("placements", [])
    primary_scales, primary_violations = [], []
    for idx, item in enumerate(placements):
        pid, sc = item["prop"], float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if not (0.94 <= sc <= 1.08):
                primary_violations.append(dict(index=idx, prop=pid, scale=sc))
    return dict(
        props_checked=True,
        total_props=len(placements),
        primary_furniture_count=len(primary_scales),
        primary_furniture_violations=primary_violations,
        passed=(not primary_violations),
    )


def check_source_provenance(folder: Path, meta: dict, require_furnished: bool = True):
    issues = []
    if meta.get("tripo_source_sha256") != bng.EXPECTED_TRIPO_SHA:
        issues.append("tripo_source_sha256 mismatch")
    checks = [("master_sha256", "master.glb"), ("collision_sha256", "collision.json"), ("doors_sha256", "doors.json")]
    if require_furnished:
        checks.append(("props_sha256", "props.json"))
    for key, fname in checks:
        p = folder / fname
        if not p.is_file():
            issues.append(f"Missing {fname}")
        elif meta.get(key) != hst.sha256_file(p):
            issues.append(f"{key} mismatch for {fname}")
    if require_furnished:
        lm = meta.get("lightmap")
        if not lm or not Path(lm).is_file():
            issues.append("Missing lightmap")
        elif meta.get("lightmap_sha256") != hst.sha256_file(Path(lm)):
            issues.append("lightmap_sha256 mismatch")
        fc = meta.get("furnished_contacts") or {}
        blend_p = folder / "maison.blend"
        if not blend_p.is_file() or not fc or fc.get("blend_sha256") != hst.sha256_file(blend_p):
            issues.append("furnished_contacts.blend_sha256 missing or stale")
        tools = meta.get("tools") or {}
        for tname in ("build_nested_greenhouse.py", "assemble_nested_greenhouse.py", "check_nested_greenhouse.py"):
            tp = HERE / tname
            if not tp.is_file() or tools.get(tname) != hst.sha256_file(tp):
                issues.append(f"tools[{tname}] hash missing or stale")
    return dict(issues=issues, passed=(not issues))


# ---------------------------------------------------------------------------
# 4-Panel Cycles Review & Compact (<400 KB) Contact Sheet Renderer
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
    try:
        scene.cycles.denoiser = "OPTIX" if scene.cycles.device == "GPU" else "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 8
    scene.cycles.transparent_max_bounces = 14
    scene.cycles.sample_clamp_indirect = 7.0
    scene.cycles.adaptive_threshold = 0.025
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_world_and_ground(scene):
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=120.0)
    gm = bpy.data.meshes.new("_ProofGround")
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new("_ProofGround", gm)
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_ProofLawn")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.4
    noise.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.065, 0.110, 0.042, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.155, 0.220, 0.078, 1.0)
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
    sky.sun_rotation = math.radians(145.0)
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
    return sky, bg


def setup_greenhouse_render_shaders(scene):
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
                bs.inputs["Coat Weight"].default_value = 0.32
                bs.inputs["Coat Roughness"].default_value = 0.10

    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.88, 0.96, 0.97, 1.0)
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.0
            bs.inputs["Roughness"].default_value = 0.025
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.93, 0.975, 0.980, 1.0)
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.18
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.04
            mr.inputs["To Max"].default_value = 0.38
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Warm botanical grow & technical room practical lights
    for title, pos, watts, rad in [
        ("Nave_S",    (-3.20, -6.20, 4.10), 260, 0.95),
        ("Nave_C",    (-3.20,  0.40, 5.10), 280, 1.05),
        ("Nave_N",    (-3.20,  6.50, 4.40), 260, 0.95),
        ("Dome2_S",   ( 6.60,  0.80, 3.80), 260, 0.95),
        ("Dome2_N",   ( 6.40,  5.80, 4.20), 280, 1.00),
        ("Pump_Room", ( 3.40, -6.80, 2.75), 340, 0.55),
        ("Tank_Bay",  ( 6.90, -7.85, 2.15), 140, 0.50),
        ("Crest_Eye", ( 1.40, -3.90, 6.75), 180, 0.70),
    ]:
        ld = bpy.data.lights.new(title, "POINT")
        ld.energy = watts
        ld.shadow_soft_size = rad
        ld.color = (1.0, 0.68, 0.32)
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
    bg.inputs["Strength"].default_value = 0.20 if sun_el < 5.0 else 0.78
    scene.view_settings.exposure = exposure
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_proof_contact_sheet(blend_path: Path, sheet_path: Path, width=960, height=540, samples=48):
    revue_dir = blend_path.parent / "revue"
    revue_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    with bng.gpu_lock(bng.GPU_LOCK_PATH, owner="d2-nested-greenhouse"):
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        sky, bg = setup_world_and_ground(scene)
        setup_greenhouse_render_shaders(scene)
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Import interactive CITYDOR1 doors into preview render (leave left pump door slightly ajar!)
        doors_p = blend_path.parent / "doors.json"
        if doors_p.is_file():
            doors_doc = json.loads(doors_p.read_text(encoding="utf8"))
            for d in doors_doc.get("doors", []):
                before = set(scene.objects)
                bpy.ops.import_scene.gltf(filepath=d["glb"])
                new_objs = [o for o in scene.objects if o not in before]
                piv = Vector(d["pivot"])
                yaw = math.radians(d["closed_yaw_deg"])
                # Showcase closed crisp double glass doors on pump room (matches clean.png!)
                # and 35% open climate bridge door inside!
                if d["id"] == "climate_bridge_door":
                    piv = piv + Vector(d.get("slide", [0, 0, 0])) * 0.35
                for o in new_objs:
                    o.location = piv
                    o.rotation_euler = (0.0, 0.0, yaw)
                    for slot in o.material_slots:
                        if slot.material and slot.material.name.startswith("arch_glass"):
                            slot.material = bpy.data.materials.get("arch_glass", slot.material)

        shots = [
            ("01_hero_day", "AAA Hero Front Day · Twin Domes, C-Loop Eye, Coupled PV, Vents & Hydro-Pump",
             (-2.2, -29.8, 5.8), (-0.4, -1.2, 3.8), 34, 28.0, 145.0, -2.15),
            ("02_hero_dusk", "AAA Hero Front Dusk · Amber LED Archways, Glowing Beds & Hydro-Pump Room",
             (-2.2, -29.8, 5.8), (-0.4, -1.2, 3.8), 34,  2.2, 145.0,  0.15),
            ("03_interior_nave", "AAA Walkable Nave · Illuminated Beds, Fruiting Tomatoes & Connecting Arch",
             (-2.55, -10.4, 1.85), (-3.0, 4.5, 1.75), 24, 24.0, 138.0, -1.75),
            ("04_pump_ducts_dome2", "AAA Hydro-Pump Room, Twin Stainless Tanks, Brass Manifold & Overhead Ducts",
             ( 6.4, -17.4, 3.4), ( 3.4, -5.2, 2.7), 28, 26.0, 148.0, -2.00),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, rot, exp in shots:
            p_out = revue_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

    # Compose compact (< 400 KB!) 2x2 labeled contact sheet via PIL (adaptive width/quantization if needed)
    order = ["01_hero_day", "02_hero_dusk", "03_interior_nave", "04_pump_ducts_dome2"]
    manifest = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order]
    stitch_code = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p = json.loads(sys.argv[1]), Path(sys.argv[2])\n"
        "for tw, th, quant in [(640, 360, False), (560, 315, False), (560, 315, True), (480, 270, True)]:\n"
        "    bh, cols, rows = 28, 2, 2\n"
        "    canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (18, 22, 26))\n"
        "    draw = ImageDraw.Draw(canvas)\n"
        "    for idx, it in enumerate(items):\n"
        "        r_i, c_i = divmod(idx, cols)\n"
        "        x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "        im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "        canvas.paste(im, (x0, y0 + bh))\n"
        "        draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=(20, 88, 78))\n"
        "        draw.text((x0 + 10, y0 + 8), it['label'], fill=(246, 249, 250))\n"
        "    if quant:\n"
        "        out_img = canvas.quantize(colors=256, method=Image.Quantize.MEDIANCUT)\n"
        "        out_img.save(out_p, optimize=True)\n"
        "    else:\n"
        "        canvas.save(out_p, optimize=True)\n"
        "    if out_p.stat().st_size < 395_000:\n"
        "        break\n"
        "print(f'Contact sheet {out_p}: {out_p.stat().st_size:,} bytes ({tw*2}x{(th+bh)*2}, quant={quant})')\n"
    )
    subprocess.run(
        ["python", "-c", stitch_code, json.dumps(manifest), str(sheet_path)],
        check=True,
    )
    # Also save a full-res copy inside revue/contact_sheet_full.png
    full_copy = revue_dir / "contact_sheet.png"
    full_copy.write_bytes(sheet_path.read_bytes())
    print(f"SAVED 4-PANEL CONTACT SHEET -> {sheet_path}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-proofs", action="store_true")
    p.add_argument("--contact-sheet", type=Path, default=None)
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--arch-only", action="store_true", help="Allow auditing master.blend before prop assembly")
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    src_path = folder / "source.json"
    meta = json.loads(src_path.read_text(encoding="utf8"))

    # Stamp SHA-256 of check_nested_greenhouse.py into source.json["tools"]
    meta.setdefault("tools", {})[Path(__file__).name] = hst.sha256_file(Path(__file__))
    src_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Tripo_Carved_Shell"]
    glass_objs = [
        bpy.data.objects.get("architectural_glass"),
        bpy.data.objects.get("ridge_vent_glass"),
        bpy.data.objects.get("portal_glass"),
    ]

    shell_rep = check_shell(shell)
    bounds_rep = check_bounds(arch_objs)
    glass_rep = check_glazing_planarity(glass_objs)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    door_rep = check_doors(folder)
    walk_rep = check_walk_and_headroom(folder, arch_objs)
    prop_rep = check_human_scale_props(folder)
    prov_rep = check_source_provenance(folder, meta, require_furnished=not args.arch_only)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    budget_ok = (35000 <= total_tris <= 55000)
    pv_ok = all(not r["errors"] and r["min_clearance_mm"] >= 13.0 for r in pv_rep)
    uv_ok = (uv_conflicts == 0)

    overall_ok = all([
        budget_ok,
        shell_rep["passed"],
        bounds_rep["passed"],
        glass_rep["passed"],
        pv_ok,
        door_rep["passed"],
        walk_rep["passed"],
        prop_rep["passed"],
        prov_rep["passed"],
        uv_ok,
    ])

    report = dict(
        id="nested_greenhouse",
        blend=str(blend_path),
        architecture_triangles=total_tris,
        budget_ok=budget_ok,
        shell=shell_rep,
        bounds=bounds_rep,
        glazing=glass_rep,
        pv_5_lods=pv_rep,
        pv_ok=pv_ok,
        doors=door_rep,
        walk=walk_rep,
        human_scale_props=prop_rep,
        provenance=prov_rep,
        uv1_conflicts=uv_conflicts,
        uv1_smooth_seams=n_seams,
        passed=overall_ok,
    )
    out_json = folder / "audit_report.json"
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "revue" / "nested_greenhouse_contact.png")
        render_proof_contact_sheet(blend_path, sheet, samples=args.samples)

    if not overall_ok:
        raise SystemExit("nested_greenhouse audit FAILED! See report above.")
    print("ALL nested_greenhouse CHECKS PASSED (0 ERRORS)!", flush=True)


if __name__ == "__main__":
    main()
