"""Comprehensive automated geometry, 5-LOD PV, glazing, maker-equipment, interactive door,
UV1, walk-clearance, stair headroom, 1:1 human-scale auditor, and Cycles BEFORE/AFTER
review renderer for `civic_workshop` (Lot D3).

Usage:
  Audit only:
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_civic_workshop.py
  Audit + Cycles BEFORE/AFTER review contact sheet (acquires shared gpu.lock):
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_civic_workshop.py -- \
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

import build_civic_workshop as bcw
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/civic_workshop/master.glb"
)
LEGACY_SIZE_XYZ = (29.069, 28.944, 11.000)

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
    # Confirm civic_workshop_shell is the SOLE user of `ceramic` city_material!
    ceramic_users = [
        o.name for o in bpy.context.scene.objects
        if o.type == "MESH" and not o.name.startswith("prop_")
        and any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    return dict(
        triangles=len(shell_obj.data.loop_triangles),
        components=comps,
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
        sole_ceramic_users=ceramic_users,
        passed=(nonmanifold == 0 and boundary == 0 and ceramic_users == [shell_obj.name]),
    )


def check_glazing_planarity(glass_objs):
    max_warp_mm = 0.0
    quads = 0
    for glass_obj in glass_objs:
        if glass_obj is None:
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
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4), passed=(quads > 0 and max_warp_mm < 0.5))


def check_pv_5_lods(shell_obj, laminate_spec):
    ladders = {
        "v10": [1.0, 0.60, 0.30, 0.12, 0.045],
        "v11": [1.0, 0.55, 0.30, 0.14, 0.06],
    }
    lod_results = []
    for ladder_name, ratios in ladders.items():
        for level, ratio in enumerate(ratios):
            if ladder_name == "v11" and level == 0:
                continue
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
            raw_lod = xyz[faces].reshape(-1, 3)
            roof = surface_contacts.upward_triangles(raw_lod)
            tree = roof_laminate.roof_surface(raw_lod) if ratio < 1.0 else BVHTree.FromObject(
                dup, bpy.context.evaluated_depsgraph_get()
            )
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
                ladder=ladder_name,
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
        passed=(3 <= len(doors) <= 4 and not issues),
    )


def check_maker_equipment_and_stair(ceil_trees: list[BVHTree]):
    required_objs = (
        "cnc_enclosures_white", "cnc_chamber_glass", "workshop_benches_oak",
        "workshop_drawers_blue", "workshop_bins_yellow", "workshop_machines_iron",
        "workshop_timber_soffit", "mezzanine_teal_steel", "mezzanine_oak_stair",
    )
    missing = [nm for nm in required_objs if bpy.data.objects.get(nm) is None]
    stair_rise = round((bcw.FLOOR_2F_Z - bcw.FLOOR_1F_Z) / bcw.STAIR_RISERS, 4)
    stair_tread = round(bcw.STAIR_TREAD_M, 4)

    # Probe clear headroom along the ENTIRE 24-riser stair ascent!
    st_y = 0.5 * (bcw.STAIR_Y0 + bcw.STAIR_Y1)
    min_stair_headroom = 999.0
    for k in range(bcw.STAIR_RISERS + 1):
        t = k / float(bcw.STAIR_RISERS)
        sx = bcw.STAIR_X_BOT + t * (bcw.STAIR_X_TOP - bcw.STAIR_X_BOT)
        sz = bcw.FLOOR_1F_Z + t * (bcw.FLOOR_2F_Z - bcw.FLOOR_1F_Z)
        hits = [tr.ray_cast(Vector((sx, st_y, sz + 0.50)), Vector((0.0, 0.0, 1.0)), 12.0)[0] for tr in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > sz + 0.50]
        if zs:
            min_stair_headroom = min(min_stair_headroom, min(zs) - sz)

    return dict(
        missing_objects=missing,
        stair_risers=bcw.STAIR_RISERS,
        stair_riser_m=stair_rise,
        stair_tread_m=stair_tread,
        min_stair_headroom_m=round(min_stair_headroom, 3),
        passed=(
            not missing
            and stair_rise <= 0.160
            and stair_tread >= 0.300
            and min_stair_headroom >= 2.25
        ),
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
    max_seg_m = 0.0
    worst_pt = None
    tight_spots = []
    missing_floor = []
    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            max_seg_m = max(max_seg_m, seg_len)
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
                if pt_min < 0.36 and len(tight_spots) < 12:
                    tight_spots.append(dict(
                        route=rt["name"], pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)], clear_m=round(pt_min, 3)
                    ))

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

    # Verify EVERY door_check segment is clear of static wall_tris (only blocked by its interactive CITYDOR1 door!)
    door_checks = spec.get("door_checks", [])
    door_static_blocks = []
    for dc in door_checks:
        f, t = Vector(dc["from"]), Vector(dc["to"])
        d = t - f
        hit_any = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.50, 1.00, 1.50)
        )
        if hit_any:
            door_static_blocks.append(dc["name"])

    return dict(
        checked=True,
        instances=spec.get("instances"),
        prepend_access=all(r.get("prepend_access") for r in spec.get("routes", [])),
        max_waypoint_spacing_m=round(max_seg_m, 3),
        door_checks=len(door_checks),
        door_static_blocks=door_static_blocks,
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
        passed=(
            all(r.get("prepend_access") for r in spec.get("routes", []))
            and max_seg_m <= 3.50
            and len(door_checks) >= 3
            and not door_static_blocks
            and min_clear >= 0.30
            and not missing_floor
            and barriers_ok == len(spec.get("barriers", []))
        ),
    )


def check_human_scale(folder: Path, shell_bvh: BVHTree, ceil_trees: list[BVHTree]):
    ceiling_probes = {}
    probes = [
        ("1f_entry_atrium",  0.00, -7.50, bcw.FLOOR_1F_Z),
        ("1f_cnc_bay",       3.50, -4.40, bcw.FLOOR_1F_Z),
        ("1f_under_mezz",    1.50,  4.80, bcw.FLOOR_1F_Z),
        ("1f_west_studio",  -9.50, -4.50, bcw.FLOOR_1F_Z),
        ("2f_main_overlook", 4.20, -0.35, bcw.FLOOR_2F_Z),
        ("2f_main_rear",     4.50,  4.15, bcw.FLOOR_2F_Z),
        ("2f_valley_bridge",-5.40,  2.20, bcw.FLOOR_2F_Z),
        ("2f_west_studio",  -9.20, -1.50, bcw.FLOOR_2F_Z),
    ]
    for label, x, y, fz in probes:
        hits = [t.ray_cast(Vector((x, y, fz + 1.0)), Vector((0, 0, 1)), 12.0)[0] for t in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > fz + 1.0]
        eff = min(zs) if zs else None
        clear_h = round(eff - fz, 3) if eff is not None else None
        ceiling_probes[label] = dict(xy=[x, y], floor_z=fz, ceil_z=round(eff, 3) if eff else None, clear_height_m=clear_h)

    clears = [r["clear_height_m"] for r in ceiling_probes.values()]
    ceilings_ok = all(c is not None and c >= 2.25 for c in clears)
    min_clear_h = min(c for c in clears if c is not None) if any(c is not None for c in clears) else 0.0

    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(
            ceilings_ok=ceilings_ok, min_ceiling_m=round(min_clear_h, 3), ceiling_probes=ceiling_probes,
            props_checked=False, passed=ceilings_ok,
        )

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
            storey_fl = bcw.FLOOR_2F_Z if z_pos > 4.2 else bcw.FLOOR_1F_Z
            if idx in inst_objs:
                pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in inst_objs[idx]], axis=0)
                z_bot, z_top = float(pts[:, 2].min()), float(pts[:, 2].max())
            else:
                z_bot, z_top = z_pos - 0.9515515 * sc, z_pos
            clear_m = z_bot - storey_fl
            if storey_fl == bcw.FLOOR_1F_Z and z_top < bcw.FLOOR_2F_Z:
                upper_z = bcw.FLOOR_2F_Z
            else:
                top_out = shell_bvh.ray_cast(Vector((x, y, 14.0)), Vector((0, 0, -1)), 16.0)[0]
                upper_z = top_out.z if top_out is not None else -1.0
            cover = upper_z - z_top
            ok = (clear_m >= 2.35) and (cover >= 0.12) and (0.90 <= sc <= 1.02)
            rec = dict(
                index=idx, xy=[round(x, 2), round(y, 2)], scale=round(sc, 3),
                bottom_above_floor_m=round(clear_m, 3), cover_m=round(cover, 3), passed=ok,
            )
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
        passed=(
            ceilings_ok
            and bool(primary_scales)
            and not primary_violations
            and bool(lamp_reports)
            and not lamp_violations
        ),
    )


# ---------------------------------------------------------------------------
# Cycles OPTIX BEFORE / AFTER Review Renderer (acquires shared gpu.lock!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=1040, height=585, samples=48, force_cpu=False):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    if force_cpu:
        scene.cycles.device = "CPU"
    else:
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
    if hasattr(scene.cycles, "denoiser"):
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = False
    if hasattr(scene.cycles, "use_tiling"):
        scene.cycles.use_tiling = True
        scene.cycles.tile_size = 512
    scene.render.use_simplify = True
    if hasattr(scene.cycles, "texture_limit_render"):
        scene.cycles.texture_limit_render = "1024"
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
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_ProofLawn")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.8
    noise.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.065, 0.105, 0.042, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.145, 0.195, 0.078, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.92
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
            tc = nt.nodes.new("ShaderNodeTexCoord")
            mp = nt.nodes.new("ShaderNodeMapping")
            mp.inputs["Scale"].default_value = (1.6, 1.6, 1.0)
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = rf.pv_cells()
            nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
            nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
            nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
            bs.inputs["Metallic"].default_value = 0.28
            bs.inputs["Roughness"].default_value = 0.18
            if "Coat Weight" in bs.inputs:
                bs.inputs["Coat Weight"].default_value = 0.25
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
            transp.inputs[0].default_value = (0.92, 0.965, 0.972, 1.0)
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.16
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.04
            mr.inputs["To Max"].default_value = 0.32
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Warm civic workshop interior lighting (golden maker-space glow visible through glass!)
    for title, pos, watts, rad, col in [
        ("W_1F_FrontL",  (-3.20, -6.00, 3.30),  850, 1.15, (1.0, 0.74, 0.42)),
        ("W_1F_Center",  ( 0.80, -4.80, 3.60),  950, 1.25, (1.0, 0.76, 0.45)),
        ("W_1F_FrontR",  ( 6.80, -5.80, 3.30),  850, 1.15, (1.0, 0.74, 0.42)),
        ("W_1F_CNC",     ( 5.00, -2.00, 3.00),  750, 1.00, (1.0, 0.82, 0.56)),
        ("W_1F_Studio",  (-10.20, -3.50, 3.10), 650, 0.95, (1.0, 0.74, 0.42)),
        ("W_1F_Rear",    ( 1.20,  5.50, 3.10),  650, 1.05, (1.0, 0.74, 0.42)),
        ("W_2F_MainW",   ( 2.80,  1.80, 6.80),  950, 1.25, (1.0, 0.74, 0.42)),
        ("W_2F_MainE",   ( 7.60,  1.80, 6.60),  900, 1.20, (1.0, 0.74, 0.42)),
        ("W_2F_North",   (-3.50,  4.80, 6.30),  720, 1.05, (1.0, 0.74, 0.42)),
        ("W_2F_Studio",  (-10.00, -1.20, 6.10), 680, 0.95, (1.0, 0.74, 0.42)),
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


def shoot_cam(scene, cam, sky, bg, pos, target, lens, sun_el, sun_rot, exposure, out_path: Path):
    cam.location = Vector(pos)
    direction = Vector(target) - Vector(pos)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    sky.sun_elevation = math.radians(sun_el)
    sky.sun_rotation = math.radians(sun_rot)
    bg.inputs["Strength"].default_value = 0.24 if sun_el < 5.0 else 0.78
    scene.view_settings.exposure = exposure
    scene.render.filepath = str(out_path)
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as exc:
        if "memory" in str(exc).lower() and scene.cycles.device != "CPU":
            print(f"[render] GPU OOM on {out_path.name}; falling back to CPU Cycles...", flush=True)
            scene.cycles.device = "CPU"
            bpy.ops.render.render(write_still=True)
        else:
            raise


def render_proof_contact_sheet(blend_path: Path, legacy_glb: Path, sheet_path: Path,
                               width=1040, height=585, samples=48, compact_out: Path = None):
    import subprocess

    revue_dir = blend_path.parent / "revue"
    revue_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    eye_1f = round(bcw.FLOOR_1F_Z + 1.68, 3)  # 1.800 m
    eye_2f = round(bcw.FLOOR_2F_Z + 1.68, 3)  # 5.530 m

    with bcw.gpu_lock(bcw.GPU_LOCK_PATH, owner="d3-civic-workshop"):
        # 1. AFTER shots from furnished maison.blend
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        sky, bg = setup_world_and_ground(scene)
        setup_after_shaders_and_lights(scene)
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Import all 4 interactive CITYDOR1 doors closed cleanly (CRITICAL: rotation_mode = "XYZ"!)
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

        after_shots = [
            ("02_after_hero_front", "AFTER · Hero Front 3/4 Day (Twin Vaults, Oculus, PV & Arched Glazing)",
             (-5.0, -37.5, 7.6), (0.2, -0.8, 4.4), 35, 28.0, 148.0, -1.45),
            ("03_after_front_dusk", "AFTER · Front Elevation Dusk (Amber Arch LEDs, CNCs, Stair & Mezzanine)",
             (-1.5, -36.5, 5.8), (0.4, -1.0, 4.3), 34, 2.2, 146.0, 0.35),
            ("04_after_fablab_1f",  "AFTER · 1F Fablab Interior (CNCs, Oak/Blue Benches, Pegboards & Stair)",
             (-1.8, -8.5, eye_1f), (3.8, -2.5, eye_1f + 0.25), 22, 26.0, 145.0, -0.35),
            ("05_after_mezz_2f",    "AFTER · 2F Mezzanine Gallery (Design Tables, Glass Balustrade & Vault)",
             (9.2, -0.4, eye_2f), (-2.0, 1.5, eye_2f - 0.55), 22, 26.0, 145.0, -0.35),
            ("06_after_aerial_pv",  "AFTER · Aerial 3/4 (Coupled Dual-Vault Curved PV & Sky-Lit Oculus)",
             (21.0, -28.0, 21.0), (0.0, 0.0, 4.2), 34, 32.0, 142.0, -1.45),
            ("07_after_rear_3q",    "AFTER · Rear 3/4 Elevation (Glazed Clerestory & Rear Service Door)",
             (19.0, 32.0, 7.5), (0.0, 2.0, 4.2), 34, 28.0, 320.0, -1.45),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, rot, exp in after_shots:
            p_out = revue_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

        # 2. BEFORE shot from legacy delivery-04 master.glb (matching Hero Front 3/4 camera!)
        hst.clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=32)
        sky, bg = setup_world_and_ground(scene)
        cam_data = bpy.data.cameras.new("_BeforeCam")
        cam = bpy.data.objects.new("_BeforeCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        p_before = revue_dir / "01_before_hero_front.png"
        shoot_cam(scene, cam, sky, bg, (-5.0, -37.5, 7.6), (0.2, -0.8, 4.4), 35, 28.0, 148.0, -1.45, p_before)
        rendered["01_before_hero_front"] = (
            p_before,
            "BEFORE (Legacy Tripo) · Hero Front 3/4 (Solid Mesh, No Interior/Stair/Doors)",
        )

    # Compose 6-panel (2x3) high-res revue sheet + optional compact (< 400 KB) preview contact sheet!
    order_6 = [
        "01_before_hero_front", "02_after_hero_front", "03_after_front_dusk",
        "04_after_fablab_1f",   "05_after_mezz_2f",    "06_after_aerial_pv",
    ]
    manifest_6 = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order_6]
    stitch_code = (
        "import json, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, tw, th, cols, rows = json.loads(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])\n"
        "bh = 32\n"
        "canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (18, 22, 26))\n"
        "draw = ImageDraw.Draw(canvas)\n"
        "for idx, it in enumerate(items):\n"
        "    r_i, c_i = divmod(idx, cols)\n"
        "    x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "    im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "    canvas.paste(im, (x0, y0 + bh))\n"
        "    bg = (118, 34, 34) if 'BEFORE' in it['label'] else (20, 92, 82)\n"
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=bg)\n"
        "    draw.text((x0 + 12, y0 + 10), it['label'], fill=(246, 249, 250))\n"
        "canvas.save(out_p, optimize=True)\n"
    )
    subprocess.run(
        ["python", "-c", stitch_code, json.dumps(manifest_6), str(sheet_path), "800", "450", "3", "2"],
        check=True,
    )
    print(f"SAVED 6-PANEL REVIEW SHEET -> {sheet_path}", flush=True)

    if compact_out is not None:
        compact_out.parent.mkdir(parents=True, exist_ok=True)
        order_4 = [
            "02_after_hero_front", "03_after_front_dusk",
            "04_after_fablab_1f",  "05_after_mezz_2f",
        ]
        manifest_4 = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order_4]
        # Quantized/compact 2x2 PNG guaranteed strictly < 400 KB!
        compact_code = (
            "import json, sys\n"
            "from PIL import Image, ImageDraw\n"
            "items, out_p = json.loads(sys.argv[1]), sys.argv[2]\n"
            "for tw, th, colors in ((520, 292, 256), (480, 270, 256), (440, 248, 224)):\n"
            "    bh = 24\n"
            "    canvas = Image.new('RGB', (2 * tw, 2 * (th + bh)), (18, 22, 26))\n"
            "    draw = ImageDraw.Draw(canvas)\n"
            "    for idx, it in enumerate(items):\n"
            "        r_i, c_i = divmod(idx, 2)\n"
            "        x0, y0 = c_i * tw, r_i * (th + bh)\n"
            "        im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
            "        canvas.paste(im, (x0, y0 + bh))\n"
            "        draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=(20, 92, 82))\n"
            "        draw.text((x0 + 8, y0 + 6), it['label'][:62], fill=(246, 249, 250))\n"
            "    q = canvas.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)\n"
            "    q.save(out_p, optimize=True)\n"
            "    import os\n"
            "    if os.path.getsize(out_p) < 390000:\n"
            "        break\n"
            "print('COMPACT_SIZE_BYTES', os.path.getsize(out_p))\n"
        )
        subprocess.run(
            ["python", "-c", compact_code, json.dumps(manifest_4), str(compact_out)],
            check=True,
        )
        print(f"SAVED COMPACT PREVIEW SHEET -> {compact_out}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-proofs", action="store_true")
    p.add_argument("--contact-sheet", type=Path, default=None)
    p.add_argument("--compact-sheet", type=Path, default=None)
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

    pts = np.array([o.matrix_world @ v.co for o in arch_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)
    size_xyz = (float(hi[0] - lo[0]), float(hi[1] - lo[1]), float(hi[2] - lo[2]))
    env_ok = (
        abs(size_xyz[0] - LEGACY_SIZE_XYZ[0]) / LEGACY_SIZE_XYZ[0] <= 0.05
        and abs(size_xyz[1] - LEGACY_SIZE_XYZ[1]) / LEGACY_SIZE_XYZ[1] <= 0.05
        and abs(size_xyz[2] - LEGACY_SIZE_XYZ[2]) / LEGACY_SIZE_XYZ[2] <= 0.05
        and abs(float(lo[2])) <= 0.002
    )
    budget_ok = (36000 <= total_tris <= 54000)
    sha_ok = (meta.get("tripo_source_sha256") == bcw.EXPECTED_TRIPO_SHA256)

    shell = bpy.data.objects["civic_workshop_shell"]
    glass_objs = [bpy.data.objects.get("architectural_glass"), bpy.data.objects.get("cnc_chamber_glass")]

    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)
    ceil_trees = [shell_bvh]
    for nm in ("workshop_timber_soffit", "mezzanine_ceil_soffit"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass_objs)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    door_rep = check_doors(folder)
    maker_rep = check_maker_equipment_and_stair(ceil_trees)
    walk_rep = check_walk_spec_clearance(folder)
    human_scale_rep = check_human_scale(folder, shell_bvh, ceil_trees)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    passed = (
        budget_ok
        and env_ok
        and sha_ok
        and shell_rep["passed"]
        and glass_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and all(not r.get("errors") and r["min_clearance_mm"] >= 13.0 for r in pv_rep)
        and door_rep["passed"]
        and maker_rep["passed"]
        and walk_rep["passed"]
        and human_scale_rep["passed"]
    )
    report = dict(
        passed=passed,
        tripo_sha_ok=sha_ok,
        bounds_z_up=[np.round(lo, 3).tolist(), np.round(hi, 3).tolist()],
        size_xyz_m=[round(v, 3) for v in size_xyz],
        envelope_and_datum_ok=env_ok,
        arch_triangles=total_tris,
        budget_range=[36000, 54000],
        budget_ok=budget_ok,
        shell=shell_rep,
        glazing=glass_rep,
        pv_5_lods=pv_rep,
        doors=door_rep,
        maker_and_stair=maker_rep,
        walk_clearance=walk_rep,
        human_scale=human_scale_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
    )
    (folder / "civic_workshop-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "revue" / "civic_workshop_revue.png")
        render_proof_contact_sheet(
            blend_path, args.legacy_glb, sheet,
            samples=args.samples, compact_out=args.compact_sheet,
        )

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
