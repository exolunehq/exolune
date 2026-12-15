"""Comprehensive automated geometry, 5-LOD PV, glazing, gantry crane, interactive door, UV1,
walk-clearance, 1:1 human-scale auditor, and Cycles BEFORE/AFTER proof renderer for
`asymmetric_hangar` (Lot E2).

Usage:
  Audit only:
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_asymmetric_hangar.py
  Audit + Cycles BEFORE/AFTER proof contact sheet (acquires shared .gpu.lock):
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_asymmetric_hangar.py -- \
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

import build_asymmetric_hangar as bah
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/asymmetric_hangar/master.glb"
)
LEGACY_FOOTPRINT_XY = (31.33, 31.18)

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
    return dict(
        triangles=len(shell_obj.data.loop_triangles),
        components=comps,
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
        passed=(nonmanifold == 0 and boundary == 0),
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
        passed=(len(doors) >= 3 and not issues),
    )


def check_shuttle_bay_and_crane():
    crane = bpy.data.objects.get("gantry_crane_yellow")
    rails = bpy.data.objects.get("catwalk_yellow_rails")
    marks = bpy.data.objects.get("floor_safety_markings")
    if crane is None or rails is None or marks is None:
        return dict(passed=False, error="Missing crane, catwalk rails, or floor safety markings")
    pts = np.array([crane.matrix_world @ v.co for v in crane.data.vertices])
    # Measure main bridge girder underside (excluding suspended hook hanging below hoist!)
    bridge_pts = pts[pts[:, 2] > 8.20]
    bridge_clear_m = float(bridge_pts[:, 2].min()) - bah.FLOOR_DECK_Z if len(bridge_pts) else 0.0
    bay_span_m = round(bah.BAY_X_MAX - bah.BAY_X_MIN, 3)
    return dict(
        bay_clear_span_m=bay_span_m,
        crane_bridge_clear_m=round(bridge_clear_m, 3),
        crane_x_range=[round(float(pts[:, 0].min()), 2), round(float(pts[:, 0].max()), 2)],
        crane_z_range=[round(float(pts[:, 2].min()), 2), round(float(pts[:, 2].max()), 2)],
        passed=(bay_span_m >= 17.50 and bridge_clear_m >= 8.30),
    )


def check_stairs_and_apron():
    stair_rise = round((bah.FLOOR_2F_Z - bah.FLOOR_DECK_Z) / bah.STAIR_RISERS, 4)
    apron_slope_pct = round(100.0 * (bah.FLOOR_DECK_Z - bah.APRON_LIP_Z) / (abs(bah.APRON_Y_FRONT) - 13.00), 2)
    return dict(
        stair_risers=bah.STAIR_RISERS,
        stair_riser_m=stair_rise,
        apron_lip_z=bah.APRON_LIP_Z,
        floor_deck_z=bah.FLOOR_DECK_Z,
        apron_slope_pct=apron_slope_pct,
        passed=(stair_rise <= 0.165 and apron_slope_pct <= 6.0 and bah.APRON_LIP_Z >= 0.140),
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
                if pt_min < 0.38 and len(tight_spots) < 12:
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

    return dict(
        checked=True,
        instances=spec.get("instances"),
        prepend_access=all(r.get("prepend_access") for r in spec.get("routes", [])),
        door_checks=len(spec.get("door_checks", [])),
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
            spec.get("instances") == [0, 1]
            and all(r.get("prepend_access") for r in spec.get("routes", []))
            and min_clear >= 0.30
            and not missing_floor
            and barriers_ok == len(spec.get("barriers", []))
        ),
    )


def check_human_scale(folder: Path, shell_bvh: BVHTree):
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = [shell_bvh]
    for nm in ("bay_office_dividing_wall", "office_oak_floors_stair"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    ceiling_probes = {}
    probes = [
        ("bay_center",    6.20,  0.50, bah.FLOOR_DECK_Z),
        ("bay_front",     6.20, -6.50, bah.FLOOR_DECK_Z),
        ("office_1f_mid", -6.50, -3.50, bah.FLOOR_DECK_Z),
        ("office_1f_rear",-5.40,  5.00, bah.FLOOR_DECK_Z),
        ("mezz_2f_front", -7.00, -4.00, bah.FLOOR_2F_Z),
        ("mezz_2f_mid",   -5.20,  1.50, bah.FLOOR_2F_Z),
        ("catwalk_side",  -1.48,  3.00, bah.FLOOR_2F_Z),
        ("catwalk_rear",   4.50, 10.50, bah.FLOOR_2F_Z),
    ]
    for label, x, y, fz in probes:
        hits = [t.ray_cast(Vector((x, y, fz + 1.2)), Vector((0, 0, 1)), 13.0)[0] for t in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > fz + 1.2]
        eff = min(zs) if zs else None
        clear_h = round(eff - fz, 3) if eff is not None else None
        ceiling_probes[label] = dict(xy=[x, y], floor_z=fz, ceil_z=round(eff, 3) if eff else None, clear_height_m=clear_h)

    clears = [r["clear_height_m"] for r in ceiling_probes.values()]
    ceilings_ok = all(c is not None and c >= 2.75 for c in clears)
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
            storey_fl = bah.FLOOR_2F_Z if z_pos > 4.8 else bah.FLOOR_DECK_Z
            if idx in inst_objs:
                pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in inst_objs[idx]], axis=0)
                z_bot, z_top = float(pts[:, 2].min()), float(pts[:, 2].max())
            else:
                z_bot, z_top = z_pos - 0.9515515 * sc, z_pos
            clear_m = z_bot - storey_fl
            top_out = shell_bvh.ray_cast(Vector((x, y, 16.0)), Vector((0, 0, -1)), 18.0)[0]
            cover = (top_out.z - z_top) if top_out is not None else -1.0
            ok = (clear_m >= 2.35) and (cover >= 0.12) and (0.90 <= sc <= 1.02)
            rec = dict(
                index=idx, xy=[round(x, 2), round(y, 2)], scale=round(sc, 3),
                bottom_above_floor_m=round(clear_m, 3), roof_cover_m=round(cover, 3), passed=ok,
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
# Cycles OPTIX BEFORE / AFTER Proof Renderer (acquires shared .gpu.lock!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=1120, height=630, samples=56):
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
    # Exolune spaceport meadow + warm concrete apron transition ground at Z = 0.0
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
    ramp.color_ramp.elements[0].color = (0.055, 0.095, 0.036, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.140, 0.195, 0.072, 1.0)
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
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = rf.pv_cells()
            nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
            bs.inputs["Metallic"].default_value = 0.35
            bs.inputs["Roughness"].default_value = 0.20
            if "Coat Weight" in bs.inputs:
                bs.inputs["Coat Weight"].default_value = 0.30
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
            lw.inputs["Blend"].default_value = 0.18
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.04
            mr.inputs["To Max"].default_value = 0.36
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Warm interior hangar + flight-control illumination
    for title, pos, watts, rad, col in [
        ("Bay_Front",   ( 6.20, -6.00, 8.20), 1500, 1.60, (1.0, 0.74, 0.44)),
        ("Bay_Mid",     ( 6.20,  0.50, 8.20), 1700, 1.60, (1.0, 0.76, 0.48)),
        ("Bay_Rear",    ( 6.20,  7.50, 7.60), 1500, 1.50, (1.0, 0.74, 0.44)),
        ("Bay_Catwalk", ( 1.00,  9.50, 6.40),  650, 1.10, (1.0, 0.72, 0.40)),
        ("Off1_Front",  (-8.40, -6.20, bah.CEIL_1F_Z - 0.35), 480, 0.85, (1.0, 0.72, 0.38)),
        ("Off1_Mid",    (-6.00, -1.50, bah.CEIL_1F_Z - 0.35), 420, 0.85, (1.0, 0.72, 0.38)),
        ("Off1_Rear",   (-6.50,  5.50, bah.CEIL_1F_Z - 0.35), 420, 0.85, (1.0, 0.72, 0.38)),
        ("Off2_Front",  (-6.80, -3.50, 6.40), 480, 0.85, (1.0, 0.72, 0.38)),
        ("Off2_Mid",    (-5.50,  1.80, 6.50), 460, 0.85, (1.0, 0.72, 0.38)),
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
    bpy.ops.render.render(write_still=True)


def render_proof_contact_sheet(blend_path: Path, legacy_glb: Path, sheet_path: Path, width=1120, height=630, samples=56):
    import subprocess

    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    eye_1f = round(bah.FLOOR_DECK_Z + 1.68, 3)  # 1.860 m
    eye_2f = round(bah.FLOOR_2F_Z + 1.68, 3)    # 5.700 m

    with bah.gpu_lock(bah.GPU_LOCK_PATH, owner="e2-asymmetric-hangar"):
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

        # Import the 4 interactive CITYDOR1 doors closed cleanly (CRITICAL: rotation_mode = "XYZ"!)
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

        # 4-panel primary sheet shots + 3 extra QA inspection shots saved to proofs/
        after_shots = [
            ("02_after_hero_3q",   "AFTER · Hero 3/4 Day (31.2x31.0x14.0m Vault, PV, Crane & 2F Office)",
             (-16.0, -40.0, 6.2), (0.8, -1.0, 5.2), 34, 28.0, 146.0, -1.45),
            ("03_after_front_dusk","AFTER · Front Elevation Dusk (Glowing Arch LEDs, Cyan Consoles & Bay)",
             (-1.5, -42.0, 5.0), (0.5, -1.0, 5.4), 35, 2.2, 146.0, 0.30),
            ("04_after_bay_crane", "AFTER · Shuttle Bay Interior (Yellow Gantry Crane, Skylights & 2F Overlook)",
             (10.8, -15.2, 2.55), (1.8, 4.2, 5.45), 22, 28.0, 142.0, -0.55),
            # Extra detailed QA shots (saved in proofs/ for thorough visual verification)
            ("05_after_aerial_pv", "AFTER · Aerial 3/4 (Coupled PV Wing, Skylights & Ribbon Loops)",
             (24.0, -32.0, 24.0), (0.0, 0.0, 5.0), 34, 32.0, 142.0, -1.45),
            ("06_after_office_2f", "AFTER · 2F Flight-Control Observation Mezzanine (Eye 1.68m)",
             (-6.6, 0.4, eye_2f), (3.5, -2.5, 5.6), 22, 26.0, 146.0, -0.35),
            ("07_after_office_1f", "AFTER · 1F Flight-Control Wing & Cyan Consoles (Eye 1.68m)",
             (-4.2, -0.8, eye_1f), (-9.2, -6.5, eye_1f - 0.15), 22, 26.0, 146.0, -0.25),
            ("08_after_rear_3q",   "AFTER · Rear 3/4 Elevation (Contoured Bulkhead, Clerestory & Rear Door)",
             (22.0, 34.0, 10.0), (-0.5, 4.0, 5.2), 34, 28.0, 320.0, -1.45),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, rot, exp in after_shots:
            p_out = proofs_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

        # 2. BEFORE shot from legacy delivery-04 master.glb (exact matching Hero 3/4 camera!)
        hst.clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=36)
        sky, bg = setup_world_and_ground(scene)
        cam_data = bpy.data.cameras.new("_BeforeCam")
        cam = bpy.data.objects.new("_BeforeCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        p_before = proofs_dir / "01_before_hero_3q.png"
        shoot_cam(scene, cam, sky, bg, (-16.0, -40.0, 6.2), (0.8, -1.0, 5.2), 34, 28.0, 146.0, -1.45, p_before)
        rendered["01_before_hero_3q"] = (
            p_before,
            "BEFORE (Legacy Tripo) · Hero 3/4 Day (Solid Blob, No Interior/Crane/PV/Doors)",
        )

    # Compose crisp 4-panel (2x2) BEFORE vs AFTER proof contact sheet via system Python PIL!
    order = [
        "01_before_hero_3q", "02_after_hero_3q",
        "03_after_front_dusk", "04_after_bay_crane",
    ]
    manifest = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order]
    stitch_code = (
        "import json, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, tw, th = json.loads(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])\n"
        "bh, cols, rows = 40, 2, 2\n"
        "canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (18, 22, 26))\n"
        "draw = ImageDraw.Draw(canvas)\n"
        "for idx, it in enumerate(items):\n"
        "    r_i, c_i = divmod(idx, cols)\n"
        "    x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "    im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "    canvas.paste(im, (x0, y0 + bh))\n"
        "    bg = (118, 34, 34) if 'BEFORE' in it['label'] else (20, 92, 82)\n"
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=bg)\n"
        "    draw.text((x0 + 16, y0 + 13), it['label'], fill=(246, 249, 250))\n"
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
    size_xy = (float(hi[0] - lo[0]), float(hi[1] - lo[1]))
    xy_ok = (
        abs(size_xy[0] - LEGACY_FOOTPRINT_XY[0]) / LEGACY_FOOTPRINT_XY[0] <= 0.04
        and abs(size_xy[1] - LEGACY_FOOTPRINT_XY[1]) / LEGACY_FOOTPRINT_XY[1] <= 0.04
    )
    height_ok = (abs(float(hi[2]) - 14.0) <= 0.30 and float(lo[2]) <= -1.75)
    sha_ok = (meta.get("tripo_source_sha256") == bah.EXPECTED_TRIPO_SHA256)

    shell = bpy.data.objects["asymmetric_hangar_shell"]
    glass_objs = [bpy.data.objects.get("architectural_glass"), bpy.data.objects.get("skylight_glass")]

    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass_objs)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    door_rep = check_doors(folder)
    bay_rep = check_shuttle_bay_and_crane()
    stair_rep = check_stairs_and_apron()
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
        total_tris <= 59000
        and xy_ok
        and height_ok
        and sha_ok
        and shell_rep["passed"]
        and glass_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and all(not r.get("errors") and r["min_clearance_mm"] >= 13.0 for r in pv_rep)
        and door_rep["passed"]
        and bay_rep["passed"]
        and stair_rep["passed"]
        and walk_rep["passed"]
        and human_scale_rep["passed"]
    )
    report = dict(
        passed=passed,
        tripo_sha_ok=sha_ok,
        bounds_z_up=[np.round(lo, 3).tolist(), np.round(hi, 3).tolist()],
        footprint_xy_m=[round(size_xy[0], 3), round(size_xy[1], 3)],
        footprint_xy_ok=xy_ok,
        height_ok=height_ok,
        arch_triangles=total_tris,
        budget_limit=59000,
        shell=shell_rep,
        glazing=glass_rep,
        pv_5_lods=pv_rep,
        doors=door_rep,
        shuttle_bay_and_crane=bay_rep,
        stairs_and_apron=stair_rep,
        walk_clearance=walk_rep,
        human_scale=human_scale_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
    )
    (folder / "hangar-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "asymmetric_hangar_proof.png")
        render_proof_contact_sheet(blend_path, args.legacy_glb, sheet, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
