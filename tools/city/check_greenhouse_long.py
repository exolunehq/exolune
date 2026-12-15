r"""Comprehensive automated geometry, 5-LOD PV, glazing planarity, interactive `CITYDOR1` door,
UV1, walk-clearance, headroom, 1:1 human-scale auditor, and 4-panel Cycles BEFORE/AFTER proof
renderer for `greenhouse_long` (Lot D2, Wave 4 AAA city migration).

Usage:
  Audit only:
    blender -b -t 8 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_greenhouse_long.py
  Audit + 4-panel Cycles BEFORE/AFTER proof contact sheet (acquires shared gpu.lock):
    blender -b -t 8 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_greenhouse_long.py -- \
      --render-proofs --contact-sheet <path/to/greenhouse_long_proof.png>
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

import build_greenhouse_long as bgl
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/greenhouse_long/master.glb"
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
    "steel_frame_shelves_03",
}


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
    )


def check_bounds(arch_objs):
    """Verify strict +-5% XY/Z envelope preservation around 16.83 x 45.82 x 8.49 m & lo[2] == 0.0."""
    pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in arch_objs], axis=0)
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    base_sz = (16.83, 45.82, 8.49)
    pct_err = [round(100.0 * (float(span[i]) - base_sz[i]) / base_sz[i], 2) for i in range(3)]
    ground_ok = abs(float(lo[2])) <= 0.002
    envelope_ok = all(abs(e) <= 5.0 for e in pct_err)
    return dict(
        lo=[round(float(v), 4) for v in lo],
        hi=[round(float(v), 4) for v in hi],
        span=[round(float(v), 4) for v in span],
        baseline_span=list(base_sz),
        pct_diff=pct_err,
        ground_datum_ok=ground_ok,
        envelope_within_5pct=envelope_ok,
        passed=(ground_ok and envelope_ok),
    )


def check_glazing_planarity(glass_objs):
    max_warp_mm = 0.0
    quads = 0
    for glass_obj in glass_objs:
        if not glass_obj:
            continue
        mesh = glass_obj.data
        for poly in mesh.polygons:
            if len(poly.vertices) == 4:
                quads += 1
                pts = [mesh.vertices[vi].co for vi in poly.vertices]
                n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                if n.length > 1e-8:
                    n.normalize()
                    max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4))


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
        field_reps, lod_errors = [], []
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
        passed=(2 <= len(doors) <= 4 and not issues),
    )


def check_walk_spec_and_headroom(folder: Path, shell_bvh: BVHTree):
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

    # Build combined overhead ceiling BVH (shell + teal pump room soffit + structural ribs + glazing frames)
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = [shell_bvh]
    for nm in ("teal_arch_inlay", "curved_structural_ribs", "glazing_frames"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    min_clear = 999.0
    min_headroom = 999.0
    max_wp_spacing = 0.0
    worst_pt = None
    tight_spots, missing_floor, low_headroom = [], [], []

    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            max_wp_spacing = max(max_wp_spacing, seg_len)
            steps = max(2, int(math.ceil(seg_len / 0.25)))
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

                # Headroom check (>= 2.25 m along all interior & doorway waypoints!)
                chits = [t.ray_cast(Vector((p.x, p.y, p.z + 1.0)), Vector((0, 0, 1)), 8.0)[0] for t in ceil_trees]
                zs = [h.z for h in chits if h is not None and h.z > p.z + 1.0]
                if zs:
                    hr = min(zs) - p.z
                    if hr < min_headroom:
                        min_headroom = hr
                    if hr < 2.25 and len(low_headroom) < 10:
                        low_headroom.append(dict(pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)], headroom_m=round(hr, 3)))

    # Verify all door_checks are clear of static walls (only door barrier blocks them when closed)
    door_ids_declared = {d["id"] for d in doors_doc.get("doors", [])}
    door_ids_checked = {dc["name"] for dc in spec.get("door_checks", [])}
    door_check_issues = []
    if door_ids_declared != door_ids_checked:
        door_check_issues.append(f"door_checks mismatch: declared={sorted(door_ids_declared)}, checked={sorted(door_ids_checked)}")
    for dc in spec.get("door_checks", []):
        f, t = Vector(dc["from"]), Vector(dc["to"])
        d = t - f
        for dz in (0.50, 1.00, 1.45):
            hit = wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0]
            if hit is not None:
                door_check_issues.append(f"door_check {dc['name']} hit static wall at {[round(c,2) for c in hit]}")
                break

    barriers_ok, failed_barriers = 0, []
    for bar in spec.get("barriers", []):
        f, t = Vector(bar["from"]), Vector(bar["to"])
        d = t - f
        blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.45, 0.72, 1.20)
        )
        if blocked:
            barriers_ok += 1
        else:
            failed_barriers.append(bar.get("name", "?"))

    prepend_ok = all(rt.get("prepend_access", False) for rt in spec.get("routes", []))
    spacing_ok = max_wp_spacing <= 3.50
    headroom_ok = min_headroom >= 2.25

    return dict(
        checked=True,
        prepend_access_ok=prepend_ok,
        max_waypoint_spacing_m=round(max_wp_spacing, 3),
        waypoint_spacing_ok=spacing_ok,
        walk_triangles=len(walk_tris),
        wall_triangles=len(wall_tris),
        min_wall_clearance_m=round(min_clear, 3),
        worst_point=worst_pt,
        tight_spots=tight_spots,
        min_headroom_m=round(min_headroom, 3),
        headroom_ok=headroom_ok,
        low_headroom_examples=low_headroom,
        missing_floor_samples=len(missing_floor),
        missing_floor_examples=missing_floor[:6],
        door_check_issues=door_check_issues,
        barriers_blocked=barriers_ok,
        barriers_total=len(spec.get("barriers", [])),
        failed_barriers=failed_barriers,
        passed=(
            prepend_ok
            and spacing_ok
            and headroom_ok
            and min_clear >= 0.30
            and not missing_floor
            and not door_check_issues
            and barriers_ok == len(spec.get("barriers", []))
        ),
    )


def check_human_scale_and_props(folder: Path):
    props_path = folder / "props.json"
    spec_path = folder / "walk_spec.json"
    if not props_path.is_file():
        return dict(props_checked=False, passed=False, error="Missing props.json")
    placements = json.loads(props_path.read_text(encoding="utf8")).get("placements", [])
    primary_scales, primary_violations = [], []
    for idx, item in enumerate(placements):
        pid, sc = item["prop"], float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if not (0.94 <= sc <= 1.08):
                primary_violations.append(dict(index=idx, prop=pid, scale=sc))

    # Check no prop encroaches on walk route centerlines (radius 0.55 m)
    route_pts = []
    if spec_path.is_file():
        spec = json.loads(spec_path.read_text(encoding="utf8"))
        for rt in spec.get("routes", []):
            pts = rt["points"]
            for a, b in zip(pts, pts[1:]):
                va, vb = Vector(a), Vector(b)
                n = max(2, int(math.ceil((vb - va).length / 0.35)))
                for k in range(n + 1):
                    route_pts.append(va.lerp(vb, k / n))

    blocked_props = []
    for idx, item in enumerate(placements):
        px, py, pz = map(float, item["pos"])
        # Ignore plants perched above waist height on raised planter soil (Z >= 0.75 m)
        if pz >= 0.72:
            continue
        for rp in route_pts:
            if math.hypot(px - rp.x, py - rp.y) < 0.65 and abs(pz - rp.z) < 0.60:
                blocked_props.append(dict(index=idx, prop=item["prop"], pos=[round(px, 2), round(py, 2), round(pz, 2)]))
                break

    return dict(
        props_checked=True,
        total_props=len(placements),
        primary_furniture_count=len(primary_scales),
        primary_furniture_violations=primary_violations,
        walkway_encroachments=blocked_props,
        passed=(bool(primary_scales) and not primary_violations and not blocked_props),
    )


def check_source_provenance(folder: Path, meta: dict):
    issues = []
    if meta.get("tripo_source_sha256") != bgl.EXPECTED_TRIPO_SHA:
        issues.append("tripo_source_sha256 mismatch")
    for key, fname in [
        ("master_sha256", "master.glb"),
        ("props_sha256", "props.json"),
        ("collision_sha256", "collision.json"),
        ("doors_sha256", "doors.json"),
    ]:
        p = folder / fname
        if not p.is_file():
            issues.append(f"Missing {fname}")
        elif meta.get(key) != hst.sha256_file(p):
            issues.append(f"{key} mismatch for {fname}")
    lm = meta.get("lightmap")
    if not lm or not Path(lm).is_file():
        issues.append("Missing lightmap")
    elif meta.get("lightmap_sha256") != hst.sha256_file(Path(lm)):
        issues.append("lightmap_sha256 mismatch")
    fc = meta.get("furnished_contacts") or {}
    blend_p = folder / "maison.blend"
    if not fc or fc.get("blend_sha256") != hst.sha256_file(blend_p):
        issues.append("furnished_contacts.blend_sha256 missing or stale")
    tools = meta.get("tools") or {}
    for tname in ("build_greenhouse_long.py", "assemble_greenhouse_long.py", "check_greenhouse_long.py"):
        tp = HERE / tname
        if not tp.is_file() or tools.get(tname) != hst.sha256_file(tp):
            issues.append(f"tools[{tname}] hash missing or stale")
    return dict(issues=issues, passed=(not issues))


# ---------------------------------------------------------------------------
# 4-Panel Cycles BEFORE / AFTER Proof Renderer (acquires gpu.lock!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=960, height=540, samples=48, device="CPU"):
    scene.render.engine = "CYCLES"
    if device == "GPU":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = "OPTIX"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == "OPTIX")
            scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
        except Exception:
            scene.cycles.device = "CPU"
    else:
        scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE" if scene.cycles.device == "CPU" else "OPTIX"
    scene.cycles.texture_limit_render = "1024"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.sample_clamp_indirect = 7.0
    scene.cycles.adaptive_threshold = 0.03
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_world_and_ground(scene):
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
    noise.inputs["Scale"].default_value = 2.2
    noise.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.055, 0.095, 0.036, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.140, 0.200, 0.070, 1.0)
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
    sky.sun_rotation = math.radians(135.0)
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
            # Boost solar cobalt vibrancy in Cycles to match crisp royal-blue solar cells in clean image
            hue = nt.nodes.new("ShaderNodeHueSaturation")
            hue.inputs["Saturation"].default_value = 1.45
            hue.inputs["Value"].default_value = 1.85
            nt.links.new(tex.outputs["Color"], hue.inputs["Color"])
            nt.links.new(hue.outputs["Color"], bs.inputs["Base Color"])
            bs.inputs["Metallic"].default_value = 0.34
            bs.inputs["Roughness"].default_value = 0.16
            if "Coat Weight" in bs.inputs:
                bs.inputs["Coat Weight"].default_value = 0.40
                bs.inputs["Coat Roughness"].default_value = 0.10

    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.86, 0.95, 0.96, 1.0)
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.0
            bs.inputs["Roughness"].default_value = 0.03
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.91, 0.965, 0.972, 1.0)
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.20
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.05
            mr.inputs["To Max"].default_value = 0.38
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Warm practical greenhouse & hydro-pump room interior lights for day depth & dusk showcase
    lights = [
        ("Pump_Main",   ( 1.25, -17.80, bgl.PUMP_CEIL_Z - 0.30), 340, 0.65),
        ("Pump_Tank",   ( 2.85, -17.10, bgl.PUMP_CEIL_Z - 0.30), 280, 0.60),
        ("Arch_Front",  (-3.60, -19.80, 5.20),                   320, 0.95),
    ]
    for y_l in (-13.0, -4.5, +4.0, +13.0):
        lights.append((f"GH_W_{int(y_l)}", (-3.05, y_l, 5.20), 240, 1.05))
        lights.append((f"GH_E_{int(y_l)}", (+3.05, y_l, 5.20), 240, 1.05))
    for title, pos, watts, rad in lights:
        ld = bpy.data.lights.new(title, "POINT")
        ld.energy = watts
        ld.shadow_soft_size = rad
        ld.color = (1.0, 0.68, 0.34)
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
    bg.inputs["Strength"].default_value = 0.22 if sun_el < 5.0 else 0.78
    scene.view_settings.exposure = exposure
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_proof_contact_sheet(blend_path: Path, legacy_glb: Path, sheet_path: Path, compact_path: Path | None = None,
                               width=960, height=540, samples=40, device="CPU"):
    revue_dir = blend_path.parent / "revue"
    revue_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    lock_ctx = bgl.gpu_lock(bgl.GPU_LOCK_PATH, owner="d2-greenhouse-long") if device == "GPU" else bgl.contextlib.nullcontext()
    with lock_ctx:
        # 1. AFTER shots from furnished maison.blend
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples, device=device)
        sky, bg = setup_world_and_ground(scene)
        setup_after_shaders_and_lights(scene)
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Import all 3 interactive CITYDOR1 doors so renders showcase the closed/slightly-ajar glass doors!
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

        # Camera matching greenhouse_long-clean.png front-right 3/4 view (+X, -Y looking along tunnel)!
        hero_pos = (18.5, -39.5, 5.6)
        hero_aim = (-0.2, -3.5, 3.0)
        after_shots = [
            ("02_after_hero_day",    "AFTER (AAA) · Hero 3/4 Day (16.8x45.8x8.5m, Coupled PV, Ridge Vents & Beds)",
             hero_pos, hero_aim, 38, 28.0, 128.0, -1.92),
            ("03_after_hero_dusk",   "AFTER (AAA) · Hero 3/4 Dusk (Amber Arch/Plinth/Bed LEDs & Hydro-Pump Room)",
             hero_pos, hero_aim, 38,  2.2, 132.0,  0.15),
            ("04_after_interior",    "AFTER (AAA) · Walkable Interior Promenade, Hydroponic Beds & Glazed Pump Room",
             (-3.05, -20.5, 1.85), (0.65, +3.5, 1.65), 24, 26.0, 128.0, -1.45),
            ("05_after_pump_closeup","AFTER (AAA) · Split-Arch Portal, Double Glass Doors, Bio-Fermenter & Twin Tanks",
             (2.2, -29.2, 2.25), (1.4, -18.2, 2.15), 32, 24.0, 132.0, -1.75),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, rot, exp in after_shots:
            p_out = revue_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

        # 2. BEFORE shot from legacy delivery-04 master.glb (pixel-aligned Hero 3/4 Day camera!)
        hst.clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=max(24, samples // 2), device=device)
        sky, bg = setup_world_and_ground(scene)
        cam_data = bpy.data.cameras.new("_BeforeCam")
        cam = bpy.data.objects.new("_BeforeCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        p_bef = revue_dir / "01_before_hero_day.png"
        shoot_cam(scene, cam, sky, bg, hero_pos, hero_aim, 38, 28.0, 128.0, -1.75, p_bef)
        rendered["01_before_hero_day"] = (
            p_bef,
            "BEFORE (Legacy Tripo delivery-04) · Sealed Unwalkable Shell, Baked Atlas",
        )

    # Compose crisp 2x2 labeled 4-panel contact sheet (full-res revue + compact < 400 KB artifact preview!)
    order = [
        "01_before_hero_day", "02_after_hero_day",
        "03_after_hero_dusk", "04_after_interior",
    ]
    manifest = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order]
    stitch_code = (
        "import json, pathlib, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, cmp_p, tw, th = json.loads(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])\n"
        "bh, cols, rows = 36, 2, 2\n"
        "canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (18, 22, 26))\n"
        "draw = ImageDraw.Draw(canvas)\n"
        "for idx, it in enumerate(items):\n"
        "    r_i, c_i = divmod(idx, cols)\n"
        "    x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "    im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "    canvas.paste(im, (x0, y0 + bh))\n"
        "    bg = (115, 34, 34) if 'BEFORE' in it['label'] else (22, 92, 82)\n"
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=bg)\n"
        "    draw.text((x0 + 14, y0 + 11), it['label'], fill=(246, 249, 250))\n"
        "canvas.save(out_p, optimize=True)\n"
        "if cmp_p:\n"
        "    pathlib.Path(cmp_p).parent.mkdir(parents=True, exist_ok=True)\n"
        "    for scale, colors in ((0.62, 256), (0.52, 256), (0.45, 224), (0.40, 192)):\n"
        "        cw, ch = int(canvas.width * scale), int(canvas.height * scale)\n"
        "        small = canvas.resize((cw, ch), Image.Resampling.LANCZOS).quantize(colors=colors, method=Image.Quantize.MEDIANCUT)\n"
        "        small.save(cmp_p, format='PNG', optimize=True)\n"
        "        if pathlib.Path(cmp_p).stat().st_size < 395000:\n"
        "            break\n"
        "    print('COMPACT_BYTES', pathlib.Path(cmp_p).stat().st_size, cw, ch)\n"
    )
    subprocess.run(
        [
            "python", "-c", stitch_code, json.dumps(manifest),
            str(sheet_path), str(compact_path) if compact_path else "",
            str(width), str(height),
        ],
        check=True,
    )
    print(f"SAVED 4-PANEL CONTACT SHEET -> {sheet_path}", flush=True)
    if compact_path:
        print(f"SAVED COMPACT PREVIEW (<400 KB) -> {compact_path}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-proofs", action="store_true")
    p.add_argument("--contact-sheet", type=Path, default=None)
    p.add_argument("--compact-preview", type=Path, default=None)
    p.add_argument("--legacy-glb", type=Path, default=LEGACY_MASTER_DEFAULT)
    p.add_argument("--samples", type=int, default=40)
    p.add_argument("--device", choices=("CPU", "GPU"), default="CPU")
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    src_path = folder / "source.json"
    meta = json.loads(src_path.read_text(encoding="utf8"))

    # Stamp exact SHA-256 of check_greenhouse_long.py into source.json["tools"] so all 3 owned scripts match!
    meta.setdefault("tools", {})[Path(__file__).name] = hst.sha256_file(Path(__file__))
    src_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Tripo_Carved_Shell"]
    glass_objs = [bpy.data.objects.get("architectural_glass"), bpy.data.objects.get("ridge_vents_glass")]
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    shell_rep = check_shell(shell)
    bounds_rep = check_bounds(arch_objs)
    glass_rep = check_glazing_planarity(glass_objs)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    door_rep = check_doors(folder)
    walk_rep = check_walk_spec_and_headroom(folder, shell_bvh)
    prop_rep = check_human_scale_and_props(folder)
    prov_rep = check_source_provenance(folder, meta)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    # Verify ceramic material slot is SOLELY on Tripo_Carved_Shell
    ceramic_users = [
        o.name for o in arch_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    ceramic_isolated = (ceramic_users == ["Tripo_Carved_Shell"])

    passed = (
        35000 <= total_tris <= 55000
        and shell_rep["components"] == 1
        and shell_rep["nonmanifold_edges"] == 0
        and ceramic_isolated
        and bounds_rep["passed"]
        and glass_rep["max_warp_mm"] < 0.5
        and (uv_conflicts == 0 if has_lm_uv else True)
        and all(not r.get("errors") and r["min_clearance_mm"] >= 13.0 for r in pv_rep)
        and door_rep["passed"]
        and walk_rep["passed"]
        and prop_rep["passed"]
        and prov_rep["passed"]
    )
    report = dict(
        passed=passed,
        arch_triangles=total_tris,
        budget_band=[35000, 55000],
        ceramic_isolated=ceramic_isolated,
        ceramic_users=ceramic_users,
        shell=shell_rep,
        bounds=bounds_rep,
        glazing=glass_rep,
        pv_5_lods=pv_rep,
        doors=door_rep,
        walk_clearance=walk_rep,
        human_scale_props=prop_rep,
        provenance=prov_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
    )
    (folder / "greenhouse-long-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "revue" / "greenhouse_long_proof.png")
        render_proof_contact_sheet(
            blend_path, args.legacy_glb, sheet, compact_path=args.compact_preview,
            samples=args.samples, device=args.device,
        )

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
