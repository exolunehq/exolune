"""Comprehensive automated geometry, bounds, launch portal, gantry crane, glazing planarity,
interactive door, UV1, walk-clearance, 1:1 human-scale auditor, and 3x2 Cycles OPTIX
BEFORE/AFTER lunar studio proof renderer for `lunar_hangar`.

Usage:
  Audit only:
    blender -b -t 6 <out>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_hangar.py
  Audit + 3x2 Cycles OPTIX review.png (acquires G:/ExoluneAssets/gpu_shared.lock):
    blender -b -t 6 <out>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_hangar.py -- \
      --render-proofs --contact-sheet <out>/review.png
"""
import argparse
import json
import math
import os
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

import build_lunar_hangar as blh
import furnished_contacts
import hero_shell_tripo as hst

LEGACY_MASTER_DEFAULT = Path(
    r"G:/ExoluneAssets/spatioport-lunaire-2026-11-14/delivery-03/models/lunar_hangar/master.glb"
)
SHIPPED_LO = np.array([-13.572, -12.349, 0.000])
SHIPPED_HI = np.array([ 13.570,  12.355, 11.750])

PRIMARY_FURNITURE = {
    "custom_dining_table",
    "custom_dining_chair",
    "custom_curved_sofa",
    "modern_arm_chair_01",
    "mid_century_lounge_chair",
    "coffee_table_round_01",
    "modern_coffee_table_01",
    "wooden_display_shelves_01",
    "steel_frame_shelves_03",
    "modern_wooden_cabinet",
    "side_table_01",
}


def check_shell(shell_obj):
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()
    shell_obj.data.calc_loop_triangles()
    return dict(
        triangles=len(shell_obj.data.loop_triangles),
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
        passed=(nonmanifold == 0 and boundary == 0),
    )


def check_glazing_planarity(glass_obj):
    if glass_obj is None:
        return dict(quads=0, max_warp_mm=999.0, passed=False)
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
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4), passed=(quads > 0 and max_warp_mm <= 1.0))


def check_doors(folder: Path):
    dp = folder / "doors.json"
    if not dp.is_file():
        return dict(count=0, passed=False, error="Missing doors.json")
    doc = json.loads(dp.read_text(encoding="utf8"))
    doors = doc.get("doors", [])
    issues = []
    by_id = {}
    for d in doors:
        by_id[d["id"]] = d
        glb = Path(d["glb"])
        if not glb.is_file():
            issues.append(f"{d['id']}: missing GLB")
            continue
        if d.get("glb_sha256") != hst.sha256_file(glb):
            issues.append(f"{d['id']}: GLB sha256 mismatch")
        zr = d.get("z_range", [0, 0])
        h = zr[1] - zr[0]
        if not (2.15 <= h <= 2.45):
            issues.append(f"{d['id']}: height {h:.3f} m outside [2.15, 2.45]")
    # Verify exact shipped personnel_airlock_outer entry contract (X ~ 6.67, width >= 1.9, height >= 2.4)
    al = by_id.get("personnel_airlock_outer")
    if al:
        (ax, ay), (bx, by) = al["barrier"]
        w = math.hypot(bx - ax, by - ay)
        cx = 0.5 * (ax + bx)
        h = al["z_range"][1] - al["z_range"][0]
        if abs(cx - 6.67) > 0.15 or w < 1.90 or h < 2.395:
            issues.append(f"personnel_airlock_outer contract mismatch: cx={cx:.2f}, w={w:.2f}, h={h:.2f}")
    else:
        issues.append("Missing required door: personnel_airlock_outer")
    for req in ("personnel_airlock_inner", "control_bay_door", "rear_service_hatch"):
        if req not in by_id:
            issues.append(f"Missing required door: {req}")
    return dict(
        count=len(doors),
        ids=[d["id"] for d in doors],
        issues=issues,
        passed=(len(doors) >= 4 and not issues),
    )


def check_dx12_normals_and_lightmap(folder: Path):
    """Hard DX12 gate: verify inward vault/rear normals, +Z floor stripes, and luminous baked R/B."""
    liner = bpy.data.objects.get("bay_cleanroom_liner")
    stripes = bpy.data.objects.get("floor_safety_markings")
    floor_o = bpy.data.objects.get("hangar_apron_floor")
    if liner is None or stripes is None or floor_o is None:
        return dict(passed=False, error="Missing liner, stripes, or hangar_apron_floor")

    # 1. Normals check
    arch_polys = [p for p in liner.data.polygons if p.center.z > 5.0 and p.center.x > blh.BAY_X_REAR + 0.25]
    arch_down_frac = float(np.mean([p.normal.z < -0.05 for p in arch_polys])) if arch_polys else 0.0
    arch_in_dots = [
        p.normal.dot(Vector((0.0, -p.center.y, 2.50 - p.center.z)).normalized())
        for p in arch_polys
    ]
    arch_in_min = float(min(arch_in_dots)) if arch_in_dots else -1.0

    rear_polys = [p for p in liner.data.polygons if p.center.x <= blh.BAY_X_REAR + 0.15]
    rear_px_frac = float(np.mean([p.normal.x > 0.90 for p in rear_polys])) if rear_polys else 0.0

    stripe_up_frac = float(np.mean([p.normal.z > 0.99 for p in stripes.data.polygons])) if stripes.data.polygons else 0.0

    # 2. Baked lightmap RGB channel check (reads lightmap_furnished.png or lightmap.png)
    lm_p = folder / "lightmap_furnished.png"
    if not lm_p.is_file():
        lm_p = folder / "lightmap.png"
    lm_stats = {}
    lm_ok = True
    if lm_p.is_file():
        img = bpy.data.images.load(str(lm_p), check_existing=False)
        img.colorspace_settings.name = "Non-Color"
        w, h = img.size
        arr = np.empty(w * h * 4, dtype="f4")
        img.pixels.foreach_get(arr)
        lm = arr.reshape(h, w, 4)

        def sample_polys(obj, poly_list):
            uv = obj.data.uv_layers.get("UVLightmap")
            if not uv or not poly_list:
                return (0.0, 0.0, 0.0)
            pts_uv = []
            for poly in poly_list:
                luvs = np.array([uv.data[li].uv[:] for li in poly.loop_indices], dtype="f4")
                c = luvs.mean(axis=0)
                pts_uv.append(c)
                for q in luvs:
                    pts_uv.append(0.5 * q + 0.5 * c)
            uvs = np.asarray(pts_uv, dtype="f4")
            px = np.clip((uvs[:, 0] * w).astype(int), 0, w - 1)
            py = np.clip((uvs[:, 1] * h).astype(int), 0, h - 1)
            vals = lm[py, px, :3]
            return tuple(round(float(v), 3) for v in np.median(vals, axis=0))

        arch_rgb = sample_polys(liner, arch_polys)
        rear_rgb = sample_polys(liner, rear_polys)
        floor_top = [
            p for p in floor_o.data.polygons
            if p.normal.z > 0.85 and (blh.BAY_X_REAR + 0.05) < p.center.x < blh.BAY_X_PORTAL
        ]
        floor_rgb = sample_polys(floor_o, floor_top)
        stripe_rgb = sample_polys(stripes, list(stripes.data.polygons))
        lm_stats = dict(
            file=lm_p.name,
            vault_ceiling_rgb=list(arch_rgb),
            rear_bulkhead_rgb=list(rear_rgb),
            bay_floor_top_rgb=list(floor_rgb),
            floor_stripes_rgb=list(stripe_rgb),
        )
        lm_ok = (
            arch_rgb[0] >= 0.60 and arch_rgb[2] >= 0.78
            and rear_rgb[0] >= 0.55 and rear_rgb[2] >= 0.72
            and floor_rgb[0] >= 0.55 and floor_rgb[2] >= 0.68
            and stripe_rgb[0] >= 0.55 and stripe_rgb[2] >= 0.65
        )
        bpy.data.images.remove(img)

    normals_ok = (arch_down_frac >= 0.90 and arch_in_min >= 0.50 and rear_px_frac >= 0.99 and stripe_up_frac >= 0.99)
    return dict(
        arch_polys=len(arch_polys),
        arch_down_frac=round(arch_down_frac, 3),
        arch_in_min_dot=round(arch_in_min, 3),
        rear_px_frac=round(rear_px_frac, 3),
        stripe_up_frac=round(stripe_up_frac, 3),
        normals_ok=normals_ok,
        lightmap=lm_stats,
        lightmap_ok=lm_ok,
        passed=(normals_ok and lm_ok),
    )


def check_launch_bay_and_gantry():
    crane = bpy.data.objects.get("gantry_crane_yellow")
    marks = bpy.data.objects.get("floor_safety_markings")
    blast = bpy.data.objects.get("blast_door_assembly")
    if crane is None or marks is None or blast is None:
        return dict(passed=False, error="Missing gantry_crane_yellow, floor_safety_markings, or blast_door_assembly")
    pts = np.array([crane.matrix_world @ v.co for v in crane.data.vertices])
    bridge_pts = pts[pts[:, 2] > 8.20]
    bridge_clear_m = float(bridge_pts[:, 2].min()) - blh.FLOOR_Z if len(bridge_pts) else 0.0
    blast_pts = np.array([blast.matrix_world @ v.co for v in blast.data.vertices])
    portal_clear_h = float(blast_pts[:, 2].min()) - blh.FLOOR_Z
    bay_span_m = round(blh.BAY_Y_MAX - blh.BAY_Y_MIN, 3)
    return dict(
        bay_clear_span_m=bay_span_m,
        portal_clear_height_m=round(portal_clear_h, 3),
        gantry_bridge_clear_m=round(bridge_clear_m, 3),
        passed=(bay_span_m >= 16.50 and portal_clear_h >= 8.20 and bridge_clear_m >= 8.20),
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
    max_step = 0.0
    worst_pt = None
    missing_floor = []
    for rt in spec.get("routes", []):
        pts = rt["points"]
        prev_fz = None
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            steps = max(2, int(math.ceil(seg_len / 0.15)))
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.35)), Vector((0, 0, -1)), 0.70)[0]
                if fh is None:
                    missing_floor.append([round(p.x, 2), round(p.y, 2), round(p.z, 2)])
                else:
                    if prev_fz is not None:
                        max_step = max(max_step, abs(fh.z - prev_fz))
                    prev_fz = fh.z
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

    omits_instances = ("instances" not in spec)
    no_prepend = all(not r.get("prepend_access", True) for r in spec.get("routes", []))
    return dict(
        checked=True,
        omits_instances=omits_instances,
        prepend_access_false=no_prepend,
        door_checks=len(spec.get("door_checks", [])),
        walk_triangles=len(walk_tris),
        wall_triangles=len(wall_tris),
        min_wall_clearance_m=round(min_clear, 3),
        max_step_m=round(max_step, 4),
        worst_point=worst_pt,
        missing_floor_samples=len(missing_floor),
        missing_floor_examples=missing_floor[:6],
        barriers_blocked=barriers_ok,
        barriers_total=len(spec.get("barriers", [])),
        failed_barriers=failed_barriers,
        passed=(
            omits_instances
            and no_prepend
            and min_clear >= 0.30
            and max_step <= 0.165
            and not missing_floor
            and barriers_ok == len(spec.get("barriers", []))
            and len(spec.get("door_checks", [])) >= 4
        ),
    )


def check_human_scale(folder: Path, shell_bvh: BVHTree):
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = [shell_bvh]
    for nm in ("control_room_walls", "bay_cleanroom_liner"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    ceiling_probes = {}
    for label, x, y in [
        ("bay_center",     0.00,  0.00),
        ("bay_front",      7.00,  0.00),
        ("control_west",  -4.00, -9.80),
        ("control_east",   2.60, -9.80),
        ("vestibule",      6.67, -9.55),
        ("cryo_alcove",    0.00, 10.00),
    ]:
        hits = [t.ray_cast(Vector((x, y, blh.FLOOR_Z + 1.2)), Vector((0, 0, 1)), 12.0)[0] for t in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > blh.FLOOR_Z + 1.2]
        eff = min(zs) if zs else None
        clear_h = round(eff - blh.FLOOR_Z, 3) if eff is not None else None
        ceiling_probes[label] = dict(xy=[x, y], ceil_z=round(eff, 3) if eff else None, clear_height_m=clear_h)

    clears = [r["clear_height_m"] for r in ceiling_probes.values()]
    ceilings_ok = all(c is not None and c >= 2.80 for c in clears)

    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(ceilings_ok=ceilings_ok, ceiling_probes=ceiling_probes, props_checked=False, passed=False)

    placements = json.loads(props_path.read_text(encoding="utf8")).get("placements", [])
    primary_scales, primary_violations = [], []
    lamp_reports, lamp_violations = [], []
    for idx, item in enumerate(placements):
        pid, sc = item["prop"], float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if not (0.95 <= sc <= 1.08):
                primary_violations.append(dict(index=idx, prop=pid, scale=sc))
        if pid == "modern_ceiling_lamp_01":
            x, y, z_pos = map(float, item["pos"])
            z_bot = z_pos - 0.9515515 * sc
            clear_m = z_bot - blh.FLOOR_Z
            top_out = shell_bvh.ray_cast(Vector((x, y, 14.0)), Vector((0, 0, -1)), 16.0)[0]
            cover = (top_out.z - z_pos) if top_out is not None else -1.0
            ok = (clear_m >= 2.35) and (cover >= 0.14)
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
        passed=(
            ceilings_ok
            and bool(primary_scales)
            and not primary_violations
            and not lamp_violations
        ),
    )


# ---------------------------------------------------------------------------
# 3x2 Cycles OPTIX Lunar Proof Renderer (Serializes G:/ExoluneAssets/gpu_shared.lock!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=960, height=540, samples=40):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    chosen = "CPU"
    for dev_type in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dev_type
            prefs.get_devices()
            gpu_devs = [d for d in prefs.devices if d.type == dev_type]
            if gpu_devs:
                for d in prefs.devices:
                    d.use = (d.type == dev_type)
                scene.cycles.device = "GPU"
                chosen = dev_type
                break
        except Exception:
            pass
    if chosen == "CPU":
        scene.cycles.device = "CPU"
    print(f"[cycles] device={scene.cycles.device} ({chosen}), samples={samples}", flush=True)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    if chosen == "OPTIX":
        try:
            scene.cycles.denoiser = "OPTIX"
        except Exception:
            pass
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 7
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.sample_clamp_indirect = 7.0
    scene.cycles.adaptive_threshold = 0.025
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_lunar_world_and_ground(scene):
    """Airless Moon 1 regolith ground plane at Z = 0.0 + crisp directional lunar sun & deep-space sky."""
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=8, y_segments=8, size=140.0)
    gm = bpy.data.meshes.new("_LunarGround")
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new("_LunarGround", gm)
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_LunarRegolith")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.45
    noise.inputs["Detail"].default_value = 8
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.11, 0.115, 0.125, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (0.20, 0.205, 0.22, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.94
    ground.data.materials.append(gmat)

    # Deep space lunar sky with subtle Exolune planetshine ambient fill
    world = bpy.data.worlds.new("_LunarSky")
    scene.world = world
    nt_w = world.node_tree
    nt_w.nodes.clear()
    bg = nt_w.nodes.new("ShaderNodeBackground")
    out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
    bg.inputs["Color"].default_value = (0.015, 0.020, 0.032, 1.0)
    bg.inputs["Strength"].default_value = 0.35
    nt_w.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Harsh airless lunar sun lamp
    sun_d = bpy.data.lights.new("_LunarSun", "SUN")
    sun_d.energy = 6.5
    sun_d.angle = math.radians(0.55)
    sun_d.color = (1.0, 0.98, 0.95)
    sun_o = bpy.data.objects.new("_LunarSun", sun_d)
    scene.collection.objects.link(sun_o)
    return sun_o, bg


def setup_after_shaders_and_lights(scene):
    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.86, 0.94, 0.96, 1.0)
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.0
            bs.inputs["Roughness"].default_value = 0.03
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.91, 0.96, 0.97, 1.0)
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.16
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.03
            mr.inputs["To Max"].default_value = 0.20
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Clean aerospace bay + warm Control Room interior lights
    for title, pos, watts, rad, col in [
        ("Bay_Rear",   (-7.20,  0.00, 8.20), 1800, 1.50, (0.94, 0.97, 1.00)),
        ("Bay_Mid",    ( 0.00,  0.00, 8.20), 2100, 1.60, (0.94, 0.97, 1.00)),
        ("Bay_Front",  ( 7.20,  0.00, 8.20), 1800, 1.50, (1.00, 0.80, 0.48)),
        ("Bay_WallS",  ( 0.00, -6.40, 3.60),  650, 1.00, (1.00, 0.72, 0.34)),
        ("Bay_WallN",  ( 0.00,  6.40, 3.60),  650, 1.00, (1.00, 0.72, 0.34)),
        ("Alcove_W",   (-4.50, 10.00, 3.10),  460, 0.75, (0.92, 0.96, 1.00)),
        ("Alcove_E",   ( 2.20, 10.00, 3.10),  460, 0.75, (0.92, 0.96, 1.00)),
        ("Ctrl_W",     (-5.40, -10.05, 3.05), 360, 0.75, (0.94, 0.96, 1.00)),
        ("Ctrl_M",     (-1.20, -10.05, 3.05), 360, 0.75, (0.94, 0.96, 1.00)),
        ("Ctrl_E",     ( 3.00, -10.05, 3.05), 360, 0.75, (0.94, 0.96, 1.00)),
        ("SAS_Chamber",( 6.55,  -9.82, 2.95), 320, 0.65, (0.88, 0.95, 1.00)),
    ]:
        ld = bpy.data.lights.new(title, "POINT")
        ld.energy = watts
        ld.shadow_soft_size = rad
        ld.color = col
        lo = bpy.data.objects.new(title, ld)
        lo.location = pos
        lo.visible_glossy = False
        lo.visible_transmission = False
        scene.collection.objects.link(lo)


def shoot_cam(scene, cam, sun_o, bg, pos, target, lens, sun_el, sun_az, sun_energy, bg_str, exposure, out_path: Path):
    cam.location = Vector(pos)
    direction = Vector(target) - Vector(pos)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    # Orient directional sun lamp
    sun_dir = Vector((
        math.cos(math.radians(sun_el)) * math.cos(math.radians(sun_az)),
        math.cos(math.radians(sun_el)) * math.sin(math.radians(sun_az)),
        math.sin(math.radians(sun_el)),
    ))
    sun_o.rotation_euler = (-sun_dir).to_track_quat("-Z", "Y").to_euler()
    sun_o.data.energy = sun_energy
    bg.inputs["Strength"].default_value = bg_str
    scene.view_settings.exposure = exposure
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_proof_contact_sheet(blend_path: Path, legacy_glb: Path, sheet_path: Path, width=960, height=540, samples=56):
    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    eye_z = round(blh.FLOOR_Z + 1.68, 3)  # 1.990 m

    with blh.gpu_lock(blh.GPU_LOCK_PATH, owner="lunar-hangar"):
        # 1. AFTER shots from furnished maison.blend
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        sun_o, bg = setup_lunar_world_and_ground(scene)
        setup_after_shaders_and_lights(scene)
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Import all 3 interactive CITYDOR1 doors closed cleanly!
        doors_doc = json.loads((blend_path.parent / "doors.json").read_text(encoding="utf8"))
        for d in doors_doc.get("doors", []):
            before = set(scene.objects)
            bpy.ops.import_scene.gltf(filepath=d["glb"])
            new_objs = [o for o in scene.objects if o not in before]
            piv = Vector(d["pivot"])
            yaw = math.radians(d["closed_yaw_deg"])
            for o in new_objs:
                o.rotation_mode = "XYZ"
                o.location = piv
                o.rotation_euler = (0.0, 0.0, yaw)
                for slot in o.material_slots:
                    if slot.material and slot.material.name.startswith("arch_glass"):
                        slot.material = bpy.data.materials.get("arch_glass", slot.material)

        # 5 AFTER panels matching the 3x2 sheet layout (+ 1 BEFORE panel = 6 panels total!)
        after_shots = [
            ("02_after_hero_day",   "AFTER · Hero 3/4 Lunar Day (Laser Beacons, Gussets, SAS Airlock & 17m Portal)",
             (24.5, -28.0, 6.2), (1.0, -1.5, 4.4), 32, 22.0, -38.0, 7.2, 0.48, -0.35),
            ("03_after_launch_bay", "AFTER · Ultra-Clean Launch Bay (Blast Trench, Umbilical Reels, Gussets & Gantry)",
             (18.5,  -2.2, 2.55), (-4.0, 0.6, 4.2), 21, 18.0, -25.0, 5.5, 0.35, -0.15),
            ("04_after_ctrl_room",  "AFTER · Flight-Launch Control Room (Aerospace Linear Lights & Tactical Consoles)",
             ( 4.4,  -9.50, eye_z), (-4.5, -10.35, eye_z - 0.18), 21, 20.0, -35.0, 5.0, 0.35, -0.25),
            ("05_after_eva_sas",    "AFTER · 2-Door Pressurized EVA SAS Chamber (Grate, Suit Lockers & Cycle Panel)",
             ( 5.72, -8.90, eye_z - 0.10), ( 6.80, -10.48, eye_z - 0.48), 14.5, 20.0, -35.0, 5.0, 0.35, -0.25),
            ("06_after_rear_aerial","AFTER · Rear/Aerial 3/4 (3 Armored Regolith Domes, Buttresses & Rear Hatch)",
             (-27.5, -24.0, 19.5), (-0.5, 0.0, 4.5), 32, 26.0, -140.0, 7.2, 0.48, -0.35),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, az, sen, bgs, exp in after_shots:
            p_out = proofs_dir / f"{fname}.png"
            shoot_cam(scene, cam, sun_o, bg, pos, aim, lens, el, az, sen, bgs, exp, p_out)
            rendered[fname] = (p_out, label)

        # 2. BEFORE shot from legacy delivery-03 master.glb (reuse if already cached!)
        p_before = proofs_dir / "01_before_hero_day.png"
        if not p_before.is_file():
            hst.clear_scene()
            bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
            scene = bpy.context.scene
            configure_cycles(scene, width=width, height=height, samples=32)
            sun_o, bg = setup_lunar_world_and_ground(scene)
            cam_data = bpy.data.cameras.new("_BeforeCam")
            cam = bpy.data.objects.new("_BeforeCam", cam_data)
            scene.collection.objects.link(cam)
            scene.camera = cam
            shoot_cam(scene, cam, sun_o, bg, (24.5, -28.0, 6.2), (1.0, -1.5, 4.4), 32, 22.0, -38.0, 7.2, 0.48, -0.35, p_before)
        rendered["01_before_hero_day"] = (
            p_before,
            "BEFORE (Legacy Tripo) · Hero 3/4 Lunar Day (Solid Blob, No Interior/Gantry/Doors)",
        )

    # Stitch crisp 3x2 contact sheet (`review.png`) via system Python PIL!
    order = [
        "01_before_hero_day", "02_after_hero_day", "03_after_launch_bay",
        "04_after_ctrl_room", "05_after_eva_sas",  "06_after_rear_aerial",
    ]
    manifest = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order]
    stitch_code = (
        "import json, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, tw, th = json.loads(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])\n"
        "bh, cols, rows = 38, 3, 2\n"
        "canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (16, 20, 24))\n"
        "draw = ImageDraw.Draw(canvas)\n"
        "for idx, it in enumerate(items):\n"
        "    r_i, c_i = divmod(idx, cols)\n"
        "    x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "    im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "    canvas.paste(im, (x0, y0 + bh))\n"
        "    bg = (120, 36, 36) if 'BEFORE' in it['label'] else (24, 72, 92)\n"
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=bg)\n"
        "    draw.text((x0 + 14, y0 + 12), it['label'], fill=(246, 249, 252))\n"
        "canvas.save(out_p)\n"
    )
    subprocess.run(
        ["python", "-c", stitch_code, json.dumps(manifest), str(sheet_path), str(width), str(height)],
        check=True,
    )
    print(f"SAVED 3x2 REVIEW CONTACT SHEET -> {sheet_path}", flush=True)


def main():
    blh.TMP_DIR_DEFAULT.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = str(blh.TMP_DIR_DEFAULT)
    os.environ["TEMP"] = str(blh.TMP_DIR_DEFAULT)

    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-proofs", action="store_true")
    p.add_argument("--contact-sheet", type=Path, default=None)
    p.add_argument("--legacy-glb", type=Path, default=LEGACY_MASTER_DEFAULT)
    p.add_argument("--samples", type=int, default=56)
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    pts = np.array([o.matrix_world @ v.co for o in arch_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    bounds_err = float(max(np.max(np.abs(lo - SHIPPED_LO)), np.max(np.abs(hi - SHIPPED_HI))))
    bounds_ok = (bounds_err <= 0.10 and abs(float(lo[2])) <= 0.005)
    sha_ok = (meta.get("tripo_source_sha256") == blh.EXPECTED_TRIPO_SHA256)

    shell = bpy.data.objects["lunar_hangar_shell"]
    glass = bpy.data.objects.get("architectural_glass")

    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass)
    door_rep = check_doors(folder)
    bay_rep = check_launch_bay_and_gantry()
    dx12_rep = check_dx12_normals_and_lightmap(folder)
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
        total_tris <= 56000
        and bounds_ok
        and sha_ok
        and shell_rep["passed"]
        and glass_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and door_rep["passed"]
        and bay_rep["passed"]
        and dx12_rep["passed"]
        and walk_rep["passed"]
        and human_scale_rep["passed"]
    )
    report = dict(
        passed=passed,
        tripo_sha_ok=sha_ok,
        bounds_z_up=[np.round(lo, 3).tolist(), np.round(hi, 3).tolist()],
        bounds_max_err_m=round(bounds_err, 4),
        bounds_ok=bounds_ok,
        arch_triangles=total_tris,
        budget_limit=56000,
        shell=shell_rep,
        glazing=glass_rep,
        doors=door_rep,
        launch_bay_and_gantry=bay_rep,
        dx12_normals_and_lightmap=dx12_rep,
        walk_clearance=walk_rep,
        human_scale=human_scale_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
    )
    (folder / "hangar-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "review.png")
        render_proof_contact_sheet(blend_path, args.legacy_glb, sheet, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
