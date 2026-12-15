"""Comprehensive automated geometry, rail-tunnel clearance, 5-LOD coupled PV, glazing planarity,
interactive CITYDOR1 doors, stair riser, walk-clearance, 1:1 human-scale auditor, and GPU-locked
4-panel Cycles BEFORE vs AFTER proof sheet renderer for `garden_station` (Lot E2).

Usage:
  Audit only:
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_garden_station.py
  Audit + 4-panel Cycles BEFORE vs AFTER proof sheet (acquires shared .gpu.lock):
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_garden_station.py -- \
      --render-proofs --contact-sheet <path/to/garden_station_proof.png>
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

import build_garden_station as bgs
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/garden_station/master.glb"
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
    bm.free()
    shell_obj.data.calc_loop_triangles()
    return dict(
        triangles=len(shell_obj.data.loop_triangles),
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
    )


def check_bounds_and_datum(arch_objs):
    pts = np.array([o.matrix_world @ v.co for o in arch_objs for v in o.data.vertices], dtype="f8")
    lo, hi = pts.min(0), pts.max(0)
    w, d, h = float(hi[0] - lo[0]), float(hi[1] - lo[1]), float(hi[2] - lo[2])
    w_err = abs(w - bgs.LEGACY_WIDTH_M) / bgs.LEGACY_WIDTH_M
    d_err = abs(d - bgs.LEGACY_DEPTH_M) / bgs.LEGACY_DEPTH_M
    lo_z_ok = abs(float(lo[2])) <= 0.002
    hi_z_ok = abs(float(hi[2]) - bgs.HEIGHT_M) <= 0.30
    xy_ok = (w_err <= 0.04) and (d_err <= 0.04)
    return dict(
        lo=[round(float(x), 4) for x in lo],
        hi=[round(float(x), 4) for x in hi],
        size_m=[round(w, 3), round(d, 3), round(h, 3)],
        width_err_pct=round(w_err * 100.0, 2),
        depth_err_pct=round(d_err * 100.0, 2),
        lo_z_zero_ok=lo_z_ok,
        height_ok=hi_z_ok,
        xy_within_4pct_ok=xy_ok,
        passed=(lo_z_ok and hi_z_ok and xy_ok),
    )


def check_rail_clearance(arch_objs, prop_objs):
    """STRICT audit: ZERO mesh triangles AND ZERO prop AABBs inside |Y| <= 4.40 m, Z in [17.20, 23.85 m]!"""
    arch_viols = bgs.verify_rail_tunnel_clearance(arch_objs)
    prop_viols = {}
    for o in prop_objs:
        mesh = o.data
        M = np.array(o.matrix_world, dtype="f8")
        pts = np.empty((len(mesh.vertices), 3), dtype="f4")
        mesh.vertices.foreach_get("co", pts.ravel())
        wp = pts.astype("f8") @ M[:3, :3].T + M[:3, 3]
        lo, hi = wp.min(0), wp.max(0)
        if hi[1] >= -bgs.RAIL_CLEAR_ABS_Y and lo[1] <= bgs.RAIL_CLEAR_ABS_Y and hi[2] >= bgs.RAIL_CLEAR_Z_MIN and lo[2] <= bgs.RAIL_CLEAR_Z_MAX:
            prop_viols[o.name] = dict(lo=np.round(lo, 3).tolist(), hi=np.round(hi, 3).tolist())
    return dict(
        envelope=dict(abs_y_m=bgs.RAIL_CLEAR_ABS_Y, z_min_m=bgs.RAIL_CLEAR_Z_MIN, z_max_m=bgs.RAIL_CLEAR_Z_MAX),
        arch_mesh_violations=arch_viols,
        prop_bbox_violations=prop_viols,
        triangles_inside=sum(arch_viols.values()),
        props_inside=len(prop_viols),
        passed=(not arch_viols and not prop_viols),
    )


def check_glazing_planarity(glass_objs):
    max_warp_mm = 0.0
    quads = 0
    for obj in glass_objs:
        mesh = obj.data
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
        field_reps, lod_errors = [], []
        for field in laminate_spec["fields"]:
            try:
                _, _, _, rep = roof_laminate.construct(field, level, tree, roof)
                field_reps.append(rep)
            except Exception as exc:
                lod_errors.append(f"{field.get('name', '?')}: {exc}")
        # Also verify reduced shell still clears rail tunnel!
        lod_rail = bgs.verify_rail_tunnel_clearance([dup])
        if lod_rail:
            lod_errors.append(f"LOD{level} shell rail violation: {lod_rail}")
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
        passed=(len(doors) >= 3 and not issues),
    )


def check_stairs():
    ramp_rise = round((bgs.FLOOR_L1_Z - bgs.PLAZA_Z) / bgs.RAMP_RISERS, 4)
    st2_rise = round((bgs.DECK_L2_Z - bgs.FLOOR_L1_Z) / bgs.STAIR2_RISERS, 4)
    return dict(
        helical_ramp_risers=bgs.RAMP_RISERS,
        helical_ramp_riser_m=ramp_rise,
        l1_l2_stair_risers=bgs.STAIR2_RISERS,
        l1_l2_stair_riser_m=st2_rise,
        max_riser_m=max(ramp_rise, st2_rise),
        passed=(ramp_rise <= 0.165 and st2_rise <= 0.165),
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
                if pt_min < 0.35 and len(tight_spots) < 12:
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

    prepend_ok = (spec.get("prepend_access") is False) and all(rt.get("prepend_access") is False for rt in spec.get("routes", []))
    inst_ok = spec.get("instances") == [0, 1, 2]
    return dict(
        checked=True,
        prepend_access_false_ok=prepend_ok,
        instances_ok=inst_ok,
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
        passed=(prepend_ok and inst_ok and min_clear >= 0.35 and not missing_floor and barriers_ok == len(spec.get("barriers", []))),
    )


def check_human_scale(folder: Path):
    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(props_checked=False, passed=False)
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
            clear_m = z_bot - bgs.LOUNGE_L1_Z
            top_margin = bgs.DECK_L2_Z - z_top
            ok = (clear_m >= 2.35) and (top_margin >= 0.15) and (0.90 <= sc <= 1.02)
            rec = dict(index=idx, xy=[round(x, 2), round(y, 2)], scale=round(sc, 3),
                       bottom_above_floor_m=round(clear_m, 3), slab_cover_m=round(top_margin, 3), passed=ok)
            lamp_reports.append(rec)
            if not ok:
                lamp_violations.append(rec)

    return dict(
        props_checked=True,
        total_props=len(placements),
        primary_furniture_count=len(primary_scales),
        primary_furniture_min_scale=round(min(primary_scales), 3) if primary_scales else None,
        primary_furniture_violations=primary_violations,
        pendant_lamps=lamp_reports,
        pendant_violations=lamp_violations,
        passed=(bool(primary_scales) and not primary_violations and bool(lamp_reports) and not lamp_violations),
    )


# ---------------------------------------------------------------------------
# Cycles 4-Panel BEFORE vs AFTER Proof Renderer (acquires shared .gpu.lock!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=960, height=580, samples=48):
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
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=140.0)
    gm = bpy.data.meshes.new("_ProofGround")
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new("_ProofGround", gm)
    ground.location = (0.0, 0.0, -0.008)
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_ProofLawn")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.055, 0.095, 0.032, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.145, 0.215, 0.068, 1.0)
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
            bs.inputs["Metallic"].default_value = 0.36
            bs.inputs["Roughness"].default_value = 0.18
            if "Coat Weight" in bs.inputs:
                bs.inputs["Coat Weight"].default_value = 0.28
                bs.inputs["Coat Roughness"].default_value = 0.10

    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.82, 0.94, 0.95, 1.0)
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.0
            bs.inputs["Roughness"].default_value = 0.03
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.89, 0.96, 0.968, 1.0)
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.22
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.05
            mr.inputs["To Max"].default_value = 0.42
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Warm golden interior concourse, elevator core & canopy soffit practical lights
    for title, pos, watts, rad in [
        ("Lift_Gnd",   (bgs.LIFT_CX, bgs.LIFT_CY, 2.50),  460, 0.80),
        ("Lift_L1",    (bgs.LIFT_CX, bgs.LIFT_CY, 9.80),  380, 0.80),
        ("Lift_L2",    (bgs.LIFT_CX, bgs.LIFT_CY, 14.20), 340, 0.70),
        ("L1_Main_C",  ( 5.20, -0.35, 11.10),             920, 1.60),
        ("L1_SE",      ( 8.20, -3.40, 11.10),             680, 1.30),
        ("L1_NE",      ( 8.20,  3.20, 11.10),             620, 1.30),
        ("L1_WestPod", (-8.20, -3.00, 11.10),             580, 1.10),
        ("L2_Terrace", ( 6.40, -1.50, 15.00),             360, 2.00),
        ("Canopy_Sof", ( 5.20,  0.00, 25.80),            2200, 3.20),
    ]:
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
    bg.inputs["Strength"].default_value = 0.28 if sun_el < 6.0 else 0.78
    scene.view_settings.exposure = exposure
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_proof_contact_sheet(blend_path: Path, legacy_glb: Path, sheet_path: Path, width=960, height=580, samples=48):
    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    eye_l1 = round(bgs.LOUNGE_L1_Z + 1.68, 3)  # 9.300 m

    with bgs.gpu_lock(bgs.GPU_LOCK_PATH, owner="e2-garden-station"):
        # 1. AFTER shots from furnished maison.blend (3 hero panels: Hero 3/4 matching ref, Dusk/Rail Portal, L1 Concourse Interior!)
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        sky, bg = setup_world_and_ground(scene)
        setup_after_shaders_and_lights(scene)
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Import all 4 interactive CITYDOR1 doors into the Cycles proof render (closed!)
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

        # Add crisp cyan timetable bar shader to `fids_screen` in Cycles proof renders (matches DX12 role=20!)
        fids = bpy.data.materials.get("fids_screen")
        if fids and fids.node_tree:
            nt = fids.node_tree
            bs = nt.nodes.get("Principled BSDF")
            if bs:
                tc = nt.nodes.new("ShaderNodeTexCoord")
                sep = nt.nodes.new("ShaderNodeSeparateXYZ")
                nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])
                wave = nt.nodes.new("ShaderNodeTexWave")
                wave.wave_type = "BANDS"
                wave.bands_direction = "Y"
                wave.inputs["Scale"].default_value = 4.2
                nt.links.new(tc.outputs["UV"], wave.inputs["Vector"])
                ramp = nt.nodes.new("ShaderNodeValToRGB")
                ramp.color_ramp.elements[0].position = 0.28
                ramp.color_ramp.elements[0].color = (0.012, 0.085, 0.135, 1.0)
                ramp.color_ramp.elements[1].position = 0.72
                ramp.color_ramp.elements[1].color = (0.04, 0.90, 0.96, 1.0)
                nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
                nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
                nt.links.new(ramp.outputs["Color"], bs.inputs["Emission Color"])
                bs.inputs["Emission Strength"].default_value = 2.6

        after_shots = [
            ("02_after_hero_3q",   "AFTER · Hero 3/4 Day (33.4x30.1x30.0m, Blue PV Dome, Voronoi, Ramp & Lift)",
             (-19.5, -60.5, 19.8), (0.6, 0.0, 14.0), 35, 28.0, 132.0, -1.62),
            ("03_after_portal_dusk", "AFTER · Rail Portal & Dusk Glow (0 tris in |Y|<=4.4m Z=17.2..23.85m)",
             (38.0, -24.5, 18.5), (0.0, 0.0, 15.0), 34, 3.2, 142.0, -0.05),
            ("04_after_l1_interior", "AFTER · L1 Glazed Concourse Interior Eye 1.68m (Ticket Desk, Lounge & FIDS)",
             (-0.55, 0.95, eye_l1), (6.40, -2.55, eye_l1 - 0.35), 22, 22.0, 140.0, -0.45),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, rot, exp in after_shots:
            p_out = proofs_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

        # 2. BEFORE shot from legacy delivery-04 master.glb (matching exact Hero 3/4 camera!)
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
        shoot_cam(scene, cam, sky, bg, (-19.5, -60.5, 19.8), (0.6, 0.0, 14.0), 35, 28.0, 132.0, -1.62, p_bef)
        rendered["01_before_hero_3q"] = (
            p_bef, "BEFORE (Legacy Tripo) · Solid Blob, Rail Tunnel Blocked, Unwalkable",
        )

    # Compose crisp 2x2 (4-panel) labeled proof sheet via system Python PIL
    order = [
        "01_before_hero_3q", "02_after_hero_3q",
        "03_after_portal_dusk", "04_after_l1_interior",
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
        "    bg = (115, 34, 34) if 'BEFORE' in it['label'] else (20, 92, 84)\n"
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
    glass_objs = [bpy.data.objects[nm] for nm in ("architectural_glass", "helical_ramp_glass", "stair_l1_l2_glass") if nm in bpy.data.objects]

    bounds_rep = check_bounds_and_datum(arch_objs)
    rail_rep = check_rail_clearance(arch_objs, prop_objs)
    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass_objs)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    door_rep = check_doors(folder)
    stair_rep = check_stairs()
    walk_rep = check_walk_spec_clearance(folder)
    human_rep = check_human_scale(folder)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    tripo_ok = (meta.get("tripo_source_sha256") == bgs.REQUIRED_TRIPO_SHA256)
    contacts_ok = bool(meta.get("furnished_contacts"))

    passed = (
        tripo_ok
        and total_tris <= 59000
        and bounds_rep["passed"]
        and rail_rep["passed"]
        and shell_rep["nonmanifold_edges"] == 0
        and glass_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and all(not r.get("errors") and r["min_clearance_mm"] >= 13.0 for r in pv_rep)
        and door_rep["passed"]
        and stair_rep["passed"]
        and walk_rep["passed"]
        and human_rep["passed"]
        and contacts_ok
    )
    report = dict(
        passed=passed,
        id="garden_station",
        tripo_source_sha256_ok=tripo_ok,
        furnished_contacts_ok=contacts_ok,
        arch_triangles=total_tris,
        budget_limit=59000,
        bounds=bounds_rep,
        rail_tunnel_clearance=rail_rep,
        shell=shell_rep,
        glazing=glass_rep,
        pv_5_lods=pv_rep,
        doors=door_rep,
        stairs=stair_rep,
        walk_clearance=walk_rep,
        human_scale=human_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
    )
    (folder / "garden-station-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "garden_station_proof.png")
        render_proof_contact_sheet(blend_path, args.legacy_glb, sheet, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
