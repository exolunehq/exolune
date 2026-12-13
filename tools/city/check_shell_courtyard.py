"""Comprehensive automated geometry, 5-LOD PV, louver, glazing, interactive door, UV1,
walk-clearance, 1:1 human-scale auditor, and Cycles BEFORE/AFTER proof renderer for `shell_courtyard`.

Usage:
  Audit only:
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_shell_courtyard.py
  Audit + Cycles BEFORE/AFTER proof contact sheet (acquires shared .gpu.lock):
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_shell_courtyard.py -- \
      --render-proofs --contact-sheet <path/to/sheet.png>
"""
import argparse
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
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import build_shell_courtyard as bsc
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/shell_courtyard/master.glb"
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


def check_glazing_planarity(glass_obj):
    mesh = glass_obj.data
    max_warp_mm = 0.0
    quads = 0
    for poly in mesh.polygons:
        if len(poly.vertices) == 4:
            quads += 1
            pts = [mesh.vertices[vi].co for vi in poly.vertices]
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length > 1e-8:
                n.normalize()
                max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4))


def check_louvers(louver_obj, shell_obj):
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell_obj, deps)
    bm = bmesh.new()
    bm.from_mesh(louver_obj.data)
    bm.verts.ensure_lookup_table()
    visited, blades = set(), []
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
        z_hi = float(pts[:, 2].max())
        top_out = shell_bvh.ray_cast(Vector((cx, cy, 12.0)), Vector((0.0, 0.0, -1.0)), 12.0)[0]
        if top_out is not None and z_hi >= top_out.z - 0.06:
            issues.append(f"blade {i} near outer roof (z_hi={z_hi:.3f} vs outer={top_out.z:.3f})")
    return dict(blades=len(blades), issues=issues, passed=(len(blades) >= 20 and not issues))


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
                lod_errors.append(f"{field.get('name','?')}: {exc}")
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
        passed=(3 <= len(doors) <= 6 and not issues),
    )


def check_step_risers(steps_obj, deck_z: float):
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
    levels = sorted({0.0, *[round(z, 4) for z in clusters], round(deck_z, 4)})
    merged = [levels[0]]
    for z in levels[1:]:
        if z - merged[-1] > 0.015:
            merged.append(z)
        else:
            merged[-1] = max(merged[-1], z)
    risers = [round(merged[i + 1] - merged[i], 4) for i in range(len(merged) - 1)]
    max_riser = max(risers) if risers else 9.9
    first_step_z = merged[1] if len(merged) > 1 else 0.0
    stair_rise = round((bsc.FLOOR_L2_Z - bsc.FLOOR_L1_Z) / bsc.STAIR_RISERS, 4)
    return dict(
        levels_m=[round(z, 3) for z in merged],
        risers_m=risers,
        max_approach_riser_m=max_riser,
        first_step_above_street_ok=(first_step_z >= 0.150),
        stair_riser_m=stair_rise,
        passed=(bool(risers) and max_riser <= 0.17 and first_step_z >= 0.150 and stair_rise <= 0.19),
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
            steps = max(2, int(math.ceil(seg_len / 0.15)))
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                # Verify walkable floor directly beneath point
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

    barriers_ok, failed_barriers = 0, []
    for bar in spec.get("barriers", []):
        f, t = Vector(bar["from"]), Vector(bar["to"])
        d = t - f
        blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.50, 1.00, 1.40)
        )
        if blocked:
            barriers_ok += 1
        else:
            failed_barriers.append(bar.get("name", "?"))

    return dict(
        checked=True,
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
        passed=(min_clear >= 0.30 and not missing_floor and barriers_ok == len(spec.get("barriers", []))),
    )


def check_human_scale(folder: Path, shell_bvh: BVHTree):
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = [shell_bvh]
    for nm in ("ceiling_oak_medallions", "ceiling_led_halos"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    ceiling_probes = {}
    probes = [
        ("l1_foyer",   0.0, -5.18, bsc.COURTYARD_Z),
        ("l1_lounge", -5.65, -5.35, bsc.FLOOR_L1_Z),
        ("l1_dining",  5.65, -5.35, bsc.FLOOR_L1_Z),
        ("l1_kitchen", 5.05, -0.55, bsc.FLOOR_L1_Z),
        ("l1_study",   0.00,  4.45, bsc.FLOOR_L1_Z),
        ("l2_master", -5.80, -0.35, bsc.FLOOR_L2_Z),
        ("l2_lounge",  5.80, -0.35, bsc.FLOOR_L2_Z),
        ("l2_bridge",  0.00,  2.15, bsc.FLOOR_L2_Z),
    ]
    for label, x, y, fz in probes:
        hits = [t.ray_cast(Vector((x, y, fz + 1.2)), Vector((0, 0, 1)), 5.0)[0] for t in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > fz + 1.2]
        eff = min(zs) if zs else None
        clear_h = round(eff - fz, 3) if eff is not None else None
        ceiling_probes[label] = dict(xy=[x, y], floor_z=fz, ceil_z=round(eff, 3) if eff else None, clear_height_m=clear_h)

    clears = [r["clear_height_m"] for r in ceiling_probes.values()]
    ceilings_ok = all(c is not None and c >= 2.75 for c in clears)
    min_clear_h = min(c for c in clears if c is not None) if any(c is not None for c in clears) else 0.0

    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(ceilings_ok=ceilings_ok, min_ceiling_m=round(min_clear_h, 3), ceiling_probes=ceiling_probes,
                    props_checked=False, passed=ceilings_ok)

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
            storey_fl = bsc.FLOOR_L2_Z if z_pos > 4.5 else bsc.FLOOR_L1_Z
            if idx in inst_objs:
                pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in inst_objs[idx]], axis=0)
                z_bot, z_top = float(pts[:, 2].min()), float(pts[:, 2].max())
            else:
                z_bot, z_top = z_pos - 0.9515515 * sc, z_pos
            clear_m = z_bot - storey_fl
            top_out = shell_bvh.ray_cast(Vector((x, y, 14.0)), Vector((0, 0, -1)), 15.0)[0]
            cover = (top_out.z - z_top) if top_out is not None else -1.0
            ok = (clear_m >= 2.35) and (cover >= 0.08) and (0.90 <= sc <= 1.02)
            rec = dict(index=idx, xy=[round(x, 2), round(y, 2)], scale=round(sc, 3),
                       bottom_above_floor_m=round(clear_m, 3), roof_cover_m=round(cover, 3), passed=ok)
            lamp_reports.append(rec)
            if not ok:
                lamp_violations.append(rec)

    return dict(
        ceilings_ok=ceilings_ok,
        min_ceiling_m=round(min_clear_h, 3),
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
# Cycles BEFORE / AFTER Proof Renderer (acquires shared .gpu.lock!)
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
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=90.0)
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
    ramp.color_ramp.elements[0].color = (0.048, 0.088, 0.028, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.145, 0.210, 0.065, 1.0)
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
    sky.sun_rotation = math.radians(146.0)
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
            bs.inputs["Metallic"].default_value = 0.35
            bs.inputs["Roughness"].default_value = 0.20
            if "Coat Weight" in bs.inputs:
                bs.inputs["Coat Weight"].default_value = 0.28
                bs.inputs["Coat Roughness"].default_value = 0.12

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
            mr.inputs["To Max"].default_value = 0.40
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    for title, pos, watts, rad in [
        ("L1_Foyer",   ( 0.00, -5.18, bsc.CEIL_L1_Z - 0.32), 200, 0.65),
        ("L1_Lounge",  (-5.85, -5.20, bsc.CEIL_L1_Z - 0.38), 210, 0.65),
        ("L1_Dining",  ( 5.85, -5.20, bsc.CEIL_L1_Z - 0.38), 230, 0.65),
        ("L1_Kitchen", ( 5.05, -0.55, bsc.CEIL_L1_Z - 0.40), 170, 0.55),
        ("L1_Study",   ( 0.00,  4.45, bsc.CEIL_L1_Z - 0.38), 190, 0.60),
        ("L2_Master",  (-5.90, -0.35, bsc.CEIL_L2_Z - 0.40), 220, 0.70),
        ("L2_Lounge",  ( 5.90, -0.35, bsc.CEIL_L2_Z - 0.40), 220, 0.70),
        ("L2_Bridge",  ( 0.00,  2.15, bsc.CEIL_L2_BRIDGE_Z - 0.36), 175, 0.55),
    ]:
        ld = bpy.data.lights.new(title, "POINT")
        ld.energy = watts
        ld.shadow_soft_size = rad
        ld.color = (1.0, 0.68, 0.36)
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
    bg.inputs["Strength"].default_value = 0.25 if sun_el < 5.0 else 0.75
    scene.view_settings.exposure = exposure
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_proof_contact_sheet(blend_path: Path, legacy_glb: Path, sheet_path: Path, width=960, height=540, samples=48):
    import subprocess

    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    eye_l1 = round(bsc.FLOOR_L1_Z + 1.68, 3)  # 2.020 m
    eye_l2 = round(bsc.FLOOR_L2_Z + 1.68, 3)  # 5.330 m
    eye_cz = round(bsc.COURTYARD_Z + 1.68, 3) # 2.000 m

    with bsc.gpu_lock(bsc.GPU_LOCK_PATH, owner="c1-courtyard"):
        # 1. AFTER shots from furnished maison.blend (6 views!)
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        # Hide buried plinth above grade? It's below Z=0.24 so sits cleanly inside ground plane
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        sky, bg = setup_world_and_ground(scene)
        setup_after_shaders_and_lights(scene)
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Also temporarily import the 4 interactive doors (closed/half-open) so the hero shots show them!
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
            ("02_after_hero_3q",   "AFTER · Hero 3/4 Day (19.7x16.5x8.3m, 4 PV Domes)",
             (-10.5, -26.5, 4.4), (0.0, -0.8, 3.6), 34, 28.0, 146.0, -1.45),
            ("03_after_front_dusk","AFTER · Front Elevation Dusk (Glowing Rings & Doors)",
             (0.0, -28.0, 4.1), (0.0, -1.0, 3.7), 36, 2.2, 146.0, 0.25),
            ("04_after_courtyard", "AFTER · Open-Sky Planted Courtyard & Oculus (Eye 1.68m)",
             (-0.15, -3.12, eye_cz + 0.05), (0.05, -0.85, 1.25), 21, 34.0, 140.0, -0.95),
            ("05_after_l1_interior","AFTER · L1 Interior Eye 1.68m (Dining, Kitchen & Lounge)",
             (2.85, -3.55, eye_l1), (6.00, -5.40, eye_l1 - 0.12), 22, 26.0, 146.0, -0.30),
            ("06_after_l2_interior","AFTER · L2 Interior Eye 1.68m (Master Bedroom Suite)",
             (-3.45, -1.85, eye_l2), (-7.35, -0.45, eye_l2 - 0.45), 22, 26.0, 146.0, -0.30),
            ("07_after_aerial_pv", "AFTER · Aerial 3/4 (4 Coupled PV Domes, Oculus & Rear Terrace)",
             (14.5, -21.0, 16.5), (0.0, 0.0, 3.8), 34, 30.0, 142.0, -1.45),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, rot, exp in after_shots:
            p_out = proofs_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

        # 2. BEFORE shots from legacy delivery-04 master.glb (2 matching exterior angles!)
        hst.clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=32)
        sky, bg = setup_world_and_ground(scene)
        cam_data = bpy.data.cameras.new("_BeforeCam")
        cam = bpy.data.objects.new("_BeforeCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        before_shots = [
            ("01_before_hero_3q", "BEFORE (Legacy Tripo) · Hero 3/4 (Solid Blob, No Interior)",
             (-10.5, -26.5, 4.4), (0.0, -0.8, 3.5), 34, 28.0, 146.0, -1.45),
            ("00_before_front",   "BEFORE (Legacy Tripo) · Front Elevation (No Glazing/PV/Courtyard)",
             (0.0, -28.0, 4.1), (0.0, -1.0, 3.5), 36, 28.0, 146.0, -1.45),
        ]
        for fname, label, pos, aim, lens, el, rot, exp in before_shots:
            p_out = proofs_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

    # Compose 4x2 labeled contact sheet via system Python PIL (Blender's embedded Python lacks Pillow)
    order = [
        "01_before_hero_3q", "02_after_hero_3q",
        "00_before_front",   "03_after_front_dusk",
        "04_after_courtyard","07_after_aerial_pv",
        "05_after_l1_interior", "06_after_l2_interior",
    ]
    manifest = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order]
    stitch_code = (
        "import json, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, tw, th = json.loads(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])\n"
        "bh, cols, rows = 36, 2, 4\n"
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
        "canvas.save(out_p)\n"
    )
    subprocess.run(
        ["python", "-c", stitch_code, json.dumps(manifest), str(sheet_path), str(width), str(height)],
        check=True,
    )
    print(f"SAVED CONTACT SHEET -> {sheet_path}", flush=True)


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
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Tripo_Carved_Shell"]
    glass = bpy.data.objects["architectural_glass"]
    louvers = bpy.data.objects["cedar_louvers"]
    steps = bpy.data.objects["entry_steps"]

    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass)
    louver_rep = check_louvers(louvers, shell)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    door_rep = check_doors(folder)
    step_rep = check_step_risers(steps, bsc.COURTYARD_Z)
    walk_rep = check_walk_spec_clearance(folder)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())
    human_scale_rep = check_human_scale(folder, shell_bvh)

    passed = (
        total_tris <= 58000
        and shell_rep["components"] == 1
        and shell_rep["nonmanifold_edges"] == 0
        and glass_rep["max_warp_mm"] < 0.5
        and louver_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and all(not r.get("errors") and r["min_clearance_mm"] >= 13.0 for r in pv_rep)
        and door_rep["passed"]
        and step_rep["passed"]
        and walk_rep["passed"]
        and human_scale_rep["passed"]
    )
    report = dict(
        passed=passed,
        height_m=bsc.HEIGHT_M,
        floor_l1_z=bsc.FLOOR_L1_Z,
        floor_l2_z=bsc.FLOOR_L2_Z,
        arch_triangles=total_tris,
        budget_limit=58000,
        shell=shell_rep,
        glazing=glass_rep,
        louvers=louver_rep,
        pv_5_lods=pv_rep,
        doors=door_rep,
        approach_and_stairs=step_rep,
        walk_clearance=walk_rep,
        human_scale=human_scale_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
    )
    (folder / "courtyard-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "shell_courtyard_proofs.png")
        render_proof_contact_sheet(blend_path, args.legacy_glb, sheet, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
